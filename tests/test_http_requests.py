"""How a request travels, asked over a real socket: a body that cannot be read, the wrong method, a page the reader
already has, and what the headers say (2026-12-10)."""
from __future__ import annotations

import json
import socket
import threading
from pathlib import Path

import pytest

from concordance.web import api

SITE = Path(__file__).resolve().parent.parent / "site"


@pytest.fixture(scope="module")
def ask():
    httpd = api.build_server(port=0, site_dir=SITE, warm=False)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    def send(head: str, body: bytes = b""):
        with socket.create_connection(("127.0.0.1", httpd.server_address[1]), timeout=20) as s:
            s.sendall(head.replace("\n", "\r\n").encode() + b"\r\n\r\n" + body)
            got = b""
            while chunk := s.recv(65536):
                got += chunk
        top, _, rest = got.partition(b"\r\n\r\n")
        lines = top.decode("latin-1").split("\r\n")
        return int(lines[0].split()[1]), {k.lower(): v for k, v in (ln.split(": ", 1) for ln in lines[1:])}, rest
    yield send
    httpd.shutdown()


@pytest.mark.parametrize("length, status", [("-1", 400), ("abc", 400), ("1e3", 400), ("99999999", 413)])
def test_a_length_that_cannot_be_read_is_refused_at_once(ask, length, status):
    """-1 used to wait on the socket until the caller hung up."""
    got, _, body = ask(f"POST /redact HTTP/1.1\nHost: x\nContent-Length: {length}")
    assert got == status and json.loads(body)["code"]


def test_a_chunked_body_is_refused_rather_than_read_as_empty(ask):
    assert ask("POST /redact HTTP/1.1\nHost: x\nTransfer-Encoding: chunked", b"2\r\n{}\r\n0\r\n\r\n")[0] == 411


@pytest.mark.parametrize("line, allow", [("GET /verify", "POST"), ("POST /health", "GET"), ("DELETE /commons", "GET")])
def test_the_wrong_method_is_told_the_right_one(ask, line, allow):
    got, headers, body = ask(f"{line} HTTP/1.1\nHost: x\nContent-Length: 0")
    assert got == 405 and headers["allow"] == allow and json.loads(body)["allow"] == allow.split(", ")


def test_a_page_the_reader_has_is_not_sent_again(ask):
    got, first, body = ask("GET /desk.html HTTP/1.1\nHost: x")
    assert got == 200 and body and first["cache-control"] == "no-cache"
    got, again, body = ask(f"GET /desk.html HTTP/1.1\nHost: x\nIf-None-Match: \"other\", {first['etag']}")
    assert got == 304 and body == b"" and again["etag"] == first["etag"]
    assert ask('GET /desk.html HTTP/1.1\nHost: x\nIf-None-Match: "other"')[0] == 200


def test_an_answer_is_never_cached(ask):
    """In 2026-07 the Commons showed a card its member had already withdrawn."""
    assert ask("GET /health HTTP/1.1\nHost: x")[1]["cache-control"] == "no-store"


def test_the_server_names_itself_and_not_its_python(ask):
    assert ask("GET /health HTTP/1.1\nHost: x")[1]["server"].strip() == "NarrowHighway"


def test_a_browser_gets_a_page_for_a_miss_and_a_program_gets_json(ask):
    got, headers, _ = ask("GET /no-such-page HTTP/1.1\nHost: x\nAccept: text/html")
    assert got == 404 and headers["content-type"].startswith("text/html")
    got, headers, body = ask("GET /no-such-page HTTP/1.1\nHost: x\nAccept: application/json")
    assert got == 404 and json.loads(body)["error"]
