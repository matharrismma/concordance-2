"""An address that came from outside never opens a connection to the inside (2026-12-10). The name of a dropped link was
checked, then looked up again by the connection: its owner could answer the check with a public address and the
connection with 127.0.0.1, and the page that came back was read."""
from __future__ import annotations

import http.server
import socket
import threading
import urllib.error
import urllib.request

import pytest

from concordance import byom, linkdrop, outbound, push

PUBLIC = "93.184.216.34"          # example.com; secret-scan: allow


@pytest.fixture
def inside():
    """A server on this machine that counts who reaches it."""
    seen = []

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.path)
            self.send_response(302 if self.path == "/away" else 200)
            self.send_header("location", "http://127.0.0.1:1/")
            self.send_header("content-length", "2")
            self.end_headers()
            self.wfile.write(b"in")
        do_POST = do_GET

        def log_message(self, *a):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_address[1], seen
    srv.shutdown()


def resolver(monkeypatch, *answers):
    """The name's owner answers each lookup in turn, the last one from then on."""
    left = list(answers)

    def getaddrinfo(host, port, *a, **k):
        ip = left.pop(0) if len(left) > 1 else left[0]
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port or 0))]
    monkeypatch.setattr(outbound.socket, "getaddrinfo", getaddrinfo)


def test_a_name_that_changes_its_answer_does_not_get_in(monkeypatch, inside):
    port, seen = inside
    resolver(monkeypatch, PUBLIC, "127.0.0.1")
    r = linkdrop.waybill(f"http://rebind.example:{port}/keep")
    assert not r["ok"] and "not on the public internet" in r["error"] and seen == []


def test_a_models_address_and_a_push_endpoint_do_not_get_in(monkeypatch, inside):
    port, seen = inside
    resolver(monkeypatch, PUBLIC, "127.0.0.1")
    with pytest.raises(OSError):
        byom.openai_adapter({"base_url": f"http://rebind.example:{port}", "model": "m"})("hello")
    with pytest.raises(OSError):
        outbound.opener().open(urllib.request.Request(f"http://rebind.example:{port}/push", data=b"x"), timeout=5)
    assert seen == [] and "outbound.opener()" in open(push.__file__, encoding="utf-8").read()


@pytest.mark.parametrize("ip", ["127.0.0.1", "10.0.0.5", "192.168.1.1", "169.254.169.254", "0.0.0.0",
                                "100.64.0.1", "224.0.0.1",          # carrier-grade and multicast; secret-scan: allow
                                "::1", "fe80::1%eth0", "fc00::1", "::ffff:127.0.0.1"])
def test_only_the_public_internet_is_public(monkeypatch, ip):
    resolver(monkeypatch, ip)
    assert outbound.public_addresses("x.example")[0] == []


def test_the_checked_address_is_the_one_connected_to(monkeypatch, inside):
    port, seen = inside
    monkeypatch.setattr(outbound, "public_addresses", lambda host: (["127.0.0.1"], ""))
    with outbound.opener().open(f"http://anything.example:{port}/page", timeout=5) as r:
        assert r.read() == b"in"
    assert seen == ["/page"]
    with pytest.raises(urllib.error.HTTPError) as e:                    # a redirect is another address from outside
        outbound.opener().open(f"http://anything.example:{port}/away", timeout=5)
    assert e.value.code == 302 and seen == ["/page", "/away"]


@pytest.mark.parametrize("url", ["file:///etc/passwd", "ftp://example.com/x", "data:text/plain,hi"])
def test_nothing_but_http_is_spoken(url):
    with pytest.raises(urllib.error.URLError):
        outbound.opener().open(url, timeout=5)
