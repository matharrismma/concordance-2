"""One HTTP request, from the socket to the answer.

What the engine says is decided in routes/. This decides how it travels: the size ceiling, the rate limits, which
addresses are pages, redirects, headers, caching, and what a failure may say to the caller.
"""
from __future__ import annotations

import json
import mimetypes
import os
import sys
import traceback
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, quote, urlparse

from .. import cas, corpus, corpus_db
from .addresses import (API_GET_PATHS, CANONICAL_WITNESS, RETIRED, head_is_a_page, home_for, not_found, one_address,
                        public_base, rate_bucket, redirect_for, resolve_mcp_profile, resolve_site_file, retire_to,
                        wants_a_page)
from .keep import request_is_operator
from .pages import build_sitemap, render_badge_html, render_card_html, render_missing_html, render_seal_html
from .routing import methods_for

# Correct types for the self-hosted assets: a browser refuses an .mjs served as octet-stream, and .wasm must say so.
for _type, _ext in (("text/javascript", ".mjs"), ("text/javascript", ".js"), ("application/wasm", ".wasm"),
                    ("application/json", ".json"), ("font/woff2", ".woff2")):
    mimetypes.add_type(_type, _ext)

# Readers and AI agents: welcome, explicitly; the card permalink is the intended use. SEO backlink crawlers are refused by
# name (SemrushBot alone was 34.5% of .tv, measured 2026-08-01): this is a free library on one small box, and that capacity
# belongs to readers and to agents that cite us. Named one by one, never a blanket rule, so a reader is never caught by it.
_ROBOTS = ("# Narrow Highway — a public verification engine.\n"
           "# Agents: read /llms.txt, then use /search and /card. No login, and\n"
           "# nothing here records who read what.\n"
           "User-agent: *\nAllow: /\n"
           + "".join(f"Disallow: {p}\n" for p in ("/helm", "/keep", "/bridge"))            # each covers what begins with it
           + "\n# SEO backlink crawlers — this capacity belongs to readers.\n"
           + "".join(f"User-agent: {n}\nDisallow: /\n" for n in ("SemrushBot", "AhrefsBot", "MJ12bot", "DotBot", "BLEXBot")))

FAMILY_BODY = 4 * 1024 * 1024

# The Helm's old names (/keep, /bridge) stay as doors, so no bookmark breaks.
_HELM_PAGES = frozenset(f"/{n}{ext}" for n in ("helm", "keep", "bridge") for ext in ("", ".html", ".json"))


class _HeadersOnly:
    """What HEAD writes through: the status line and headers pass, and everything after the blank line is dropped."""

    def __init__(self, raw):
        self._raw, self._done = raw, False

    def write(self, data) -> int:
        if not self._done:
            head, blank, _ = bytes(data).partition(b"\r\n\r\n")
            self._raw.write(head + blank)
            self._done = bool(blank)
        return len(data)

    def __getattr__(self, name):
        return getattr(self._raw, name)


def _byte_range(header: str, size: int) -> Optional[tuple]:
    """(start, end) inclusive for one "bytes=a-b", "bytes=a-" or "bytes=-n" range inside a file of `size` bytes; None for
    no header, several ranges, or one that does not fit, which then gets the whole file."""
    h = header.strip()
    if not h.startswith("bytes=") or "," in h or size <= 0:
        return None
    a, _, b = h[6:].partition("-")
    try:
        if a == "":
            n = int(b)
            return (max(0, size - n), size - 1) if n > 0 else None
        start, end = int(a), (int(b) if b else size - 1)
    except ValueError:
        return None
    if start >= size or end < start:
        return None
    return start, min(end, size - 1)


def raw_house_header(path: str, status: int, payload: Any, query: Any) -> Optional[Dict[str, str]]:
    """The house ending for a RAW route (doors.RAW_ROUTES), as a response header instead of a key.

    The body of GET /seal is the sealed record byte for byte, so tools/verify_seal.py can re-check it
    unchanged; the door's one next step travels beside it as X-NH-House (ASCII JSON — header-safe)."""
    from .. import doors
    tool = doors.DOOR_ROUTES.get(path)
    if not tool or path not in doors.RAW_ROUTES or status != 200 or not isinstance(payload, dict) or "error" in payload:
        return None
    house = doors.house(tool, payload, query if isinstance(query, dict) else None)
    return {"X-NH-House": json.dumps(house, ensure_ascii=True, separators=(",", ":"))}


class Handler(BaseHTTPRequestHandler):
    """Bound to one surface by api.build_server, which sets the attributes below on a subclass."""

    config: Any
    surface: str
    site: Optional[Path]
    dispatch: Any
    limiter: Any
    read_limiter: Any
    max_body: int

    server_version = "NarrowHighway"     # never the Python version, which aids a targeted attack
    sys_version = ""
    timeout = 60                         # seconds a silent socket may hold its thread; work in progress is not timed by this

    def handle(self) -> None:
        """A thread returns what it borrowed: the shard connections it opened close with it. Without this, a burst of 250
        reads held 1,023 of 1,024 file descriptors (2026-08-01) and every POST /verify answered 500."""
        try:
            super().handle()
        except ConnectionError:           # a browser closing a connection it kept open: no request, and no fault to log
            self.close_connection = True
        finally:
            try:
                corpus_db.close_this_thread()
            except Exception:  # noqa: BLE001 — cleanup must never raise into the socket loop
                pass

    # ── what came in ──

    def _query(self, u) -> Dict[str, str]:
        return {k: v[0] for k, v in parse_qs(u.query).items()}

    def _length(self) -> Optional[int]:
        """The body's stated length; None when it is not a whole number (read() of a negative one would wait for ever)."""
        stated = (self.headers.get("content-length") or "0").strip()
        return int(stated) if stated.isascii() and stated.isdigit() else None

    def _body(self) -> bytes:
        n = self._length()
        return self.rfile.read(n) if n else b""

    def _json_body(self) -> Any:
        """The parsed JSON body; {} when it is empty or not JSON. A deeply nested one ([[[[…]]]]) raises RecursionError
        and is treated the same, so the door answers a clean 400 and never a 500 (red-team #5)."""
        try:
            return json.loads(self._body() or b"{}")
        except (ValueError, TypeError, RecursionError):
            return {}

    def _is_operator(self, query: Dict[str, str]) -> bool:
        """The keep's decision, from the REAL socket peer and the token; X-Forwarded-For is never asked. A gate that errors
        is closed."""
        try:
            return bool(request_is_operator(self.client_address[0] if self.client_address else "", self.headers, query))
        except Exception:  # noqa: BLE001
            return False

    def _rl_key(self) -> str:
        """Rate-limit key: the real client. Caddy (the one trusted proxy, same host) APPENDS the peer to X-Forwarded-For, so
        behind it the client is the LAST hop. The header is believed only when the socket peer is that proxy; a request
        straight to this port is keyed on its own address, so a rotating header mints no fresh bucket (red-team #3).
        Name other proxies in CONCORDANCE_TRUSTED_PROXY, comma-separated."""
        peer = self.client_address[0] if self.client_address else "?"
        named = (p.strip() for p in os.environ.get("CONCORDANCE_TRUSTED_PROXY", "").split(","))
        if peer in {"127.0.0.1", "::1", "localhost", *filter(None, named)}:
            hops = [p.strip() for p in (self.headers.get("x-forwarded-for") or "").split(",") if p.strip()]
            if hops:
                return hops[-1]
        return peer

    # ── what goes out ──

    def _send(self, status: int, body: bytes, ctype: str, headers: Optional[Dict[str, str]] = None) -> None:
        self.send_response(status)
        self.send_header("content-type", ctype)
        self.send_header("x-content-type-options", "nosniff")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, payload: dict, extra: Optional[Dict[str, str]] = None) -> None:
        """Every JSON answer is computed fresh, and says so. A response with no directive may be cached by guesswork: in
        2026-07 the Commons showed a card its member had already withdrawn. `extra` wins, so a route that wants to be
        cached can say so."""
        headers = {"cache-control": "no-store", **{k.lower(): v for k, v in (extra or {}).items()}}
        if status == 405 and payload.get("allow"):
            headers["allow"] = ", ".join(payload["allow"])
        self._send(status, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8", headers)

    def _html(self, status: int, html: str) -> None:
        self._send(status, html.encode("utf-8"), "text/html; charset=utf-8")

    def _redirect(self, status: int, location: str) -> None:
        self.send_response(status)
        self.send_header("location", location)
        self.send_header("content-length", "0")
        if status != 301:                # a 302's destination is computed per request
            self.send_header("cache-control", "no-store")
        self.end_headers()

    def _sse(self, status: int, chunks: list) -> None:
        """The whole reply as server-sent events in one piece, for clients that insist on `stream: true`."""
        self._send(status, "".join(chunks).encode("utf-8"), "text/event-stream; charset=utf-8", {"cache-control": "no-store"})

    def _static(self, path: str) -> None:
        """A file of the site. `no-cache` means keep it and ask first: a browser that has it sends back the ETag and gets a
        304 with no body, so a page is never stale and is sent whole only when it changed. The ETag is weak because Caddy
        compresses on the way out."""
        fp = resolve_site_file(self.site, home_for(self.surface, self.site, path))
        if fp is None:
            if methods_for(path):        # a real door, asked with the wrong method: say which it takes
                return self._json(*self.dispatch("GET", path, {}, None, self.config))
            if wants_a_page(path, self.headers.get("accept") or ""):
                return self._html(404, render_missing_html(self.site, path))
            return self._json(404, not_found(path))
        st = fp.stat()
        tag = f'W/"{st.st_mtime_ns:x}-{st.st_size:x}"'
        fresh = {"etag": tag, "cache-control": "no-cache"}
        if tag in [t.strip() for t in (self.headers.get("if-none-match") or "").split(",")]:
            self.send_response(304)
            for k, v in fresh.items():
                self.send_header(k, v)
            return self.end_headers()
        kind = mimetypes.guess_type(str(fp))[0] or "application/octet-stream"
        span = _byte_range(self.headers.get("range") or "", st.st_size) if kind.startswith("audio/") else None
        if span is not None:
            # Safari will not play an <audio> file whose server ignores Range (the serial's chapters, 2026-12-19)
            start, end = span
            with fp.open("rb") as f:
                f.seek(start)
                part = f.read(end - start + 1)
            return self._send(206, part, kind, dict(fresh, **{"accept-ranges": "bytes",
                                                             "content-range": f"bytes {start}-{end}/{st.st_size}"}))
        if kind.startswith("audio/"):
            fresh["accept-ranges"] = "bytes"
        self._send(200, fp.read_bytes(), kind, fresh)

    def end_headers(self) -> None:
        """THE OPEN DOOR (CORS), on every response. This is a read/verify API with no ambient credential: the one cookie,
        nh_gate, is never sent cross-origin because we allow no credentials, and a write needs an Ed25519 signature, not a
        session. So `*` leaks nothing and lets any web page call it."""
        self.send_header("access-control-allow-origin", "*")
        self.send_header("access-control-expose-headers", "*")
        super().end_headers()

    def log_message(self, *args) -> None:
        """Caddy keeps the access log."""

    # ── the methods ──

    def do_GET(self) -> None:
        self._do("GET")

    def do_POST(self) -> None:
        self._do("POST")

    def do_DELETE(self) -> None:
        self._do("DELETE")

    def do_HEAD(self) -> None:
        """A page, a file, a card or a receipt answers as its GET would, without the body (link checkers and uptime monitors
        read a 501 as a dead site). An engine route refuses: its GET computes, and some keep what they find. A mount of the
        MCP answers 204."""
        path = urlparse(self.path).path
        if path == "/mcp" or path.startswith("/mcp/"):
            self.send_response(204)
            self.send_header("Allow", "POST, GET, DELETE")
            return self.end_headers()
        if not head_is_a_page(path):
            self.send_response(501)
            return self.end_headers()
        out, self.wfile = self.wfile, _HeadersOnly(self.wfile)
        try:
            self._do("GET")
        finally:
            self.wfile = out

    def do_OPTIONS(self) -> None:
        """The browser's CORS preflight; the Mcp-* headers let a page mount the MCP. Cached a day."""
        self.send_response(204)
        self.send_header("access-control-allow-methods", "GET, POST, DELETE, OPTIONS")
        self.send_header("access-control-allow-headers", "content-type, mcp-session-id, mcp-protocol-version, last-event-id")
        self.send_header("access-control-max-age", "86400")
        self.send_header("content-length", "0")
        self.end_headers()

    def _do(self, method: str) -> None:
        """Any unhandled exception is a clean JSON 500 for the caller, who learns nothing more, and a logged traceback for
        the operator: in 2026-08 one process answered 500 on /wants, the log said nothing, and a restart took the evidence."""
        try:
            self._answer(method)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True        # the caller hung up: nobody to answer, and no fault of ours to log
        except Exception:  # noqa: BLE001
            print(f"[500] {method} {self.path}\n{traceback.format_exc()}", file=sys.stderr, flush=True)
            try:
                self._json(500, {"error": "internal error", "code": "SERVER_ERROR"})
            except OSError:
                self.close_connection = True

    def _answer(self, method: str) -> None:
        """The order matters: size, then the pages that cost little, then the rate limit, then what computes."""
        u = urlparse(self.path)
        if self.headers.get("transfer-encoding"):
            return self._json(411, {"error": "send a Content-Length; a chunked body is not read", "code": "LENGTH_REQUIRED"})
        length = self._length()
        if length is None:
            return self._json(400, {"error": "Content-Length is not a whole number", "code": "BAD_REQUEST"})
        most = max(self.max_body, FAMILY_BODY) if u.path == "/family/do" else self.max_body     # a tree's own file comes this way
        if length > most:
            return self._json(413, {"error": f"request body too large (> {most} bytes)", "code": "TOO_LARGE"})
        if method == "GET":
            if u.path in ("/robots.txt", "/sitemap.xml"):
                return self._for_crawlers(u.path)
            if u.path in _HELM_PAGES:
                return self._helm(u)
            drawn = self._drawn(u)
            if drawn:
                return self._html(*drawn)
        if u.path in ("/helm/probe", "/helm/push", "/helm/discern") and method in ("GET", "POST"):
            return self._helm_action(u, method)
        bucket = rate_bucket(method, u.path)
        if bucket:
            limiter, key = (self.read_limiter if bucket == "read" else self.limiter), self._rl_key()
            if not limiter.allow(key):
                return self._json(429, {"error": "rate limit exceeded", "code": "RATE_LIMITED"},
                                  {"retry-after": str(limiter.retry_after(key))})
        if u.path == "/mcp" or u.path.startswith("/mcp/"):
            return self._mcp(u.path, method)
        if u.path == "/speak":
            return self._speak(u, method)
        if method == "GET":
            if u.path == "/sync/file":
                return self._sync_file(u)
            if u.path == "/daily.html":
                # 302, never 301: today's card is a different card tomorrow
                card = corpus.daily(None) or {}
                if card.get("id"):
                    return self._redirect(302, "/card/" + quote(str(card["id"]), safe=""))
                return self._json(404, {"error": "the library is empty"})
            if u.path in RETIRED:
                return self._redirect(301, retire_to(u.path, u.query))
            if self.site is not None and u.path not in API_GET_PATHS:
                return self._page(u)
        self._engine(u, method)

    # ── the answers ──

    def _for_crawlers(self, path: str) -> None:
        """Each host names its own sitemap, and its own addresses in it. site/ holds neither file: both are made here."""
        base = public_base(self.headers.get("host") or "", self.surface)
        if path == "/robots.txt":
            return self._send(200, f"{_ROBOTS}\nSitemap: {base}/sitemap.xml\n".encode("utf-8"), "text/plain; charset=utf-8")
        self._send(200, build_sitemap(base, self.surface).encode("utf-8"), "application/xml; charset=utf-8")

    def _drawn(self, u):
        """(status, html) for a receipt, badge or card, which the engine draws itself; None for any other address.
        /card/connections and a bare /card are JSON, and answered further on."""
        if u.path.startswith("/s/"):
            h = u.path[3:].split("/")[0].strip()
            return render_seal_html(h, cas.fetch_anywhere(h))
        if u.path.startswith("/b/"):
            from .. import badges
            h = u.path[3:].split("/")[0].strip()
            return render_badge_html(h, badges.verify_badge(h))
        if u.path == "/card.html":
            cid = self._query(u).get("id", "").strip()
        elif u.path.startswith("/card/") and u.path != "/card/connections":
            cid = u.path[len("/card/"):].split("/")[0].strip()
        else:
            return None
        return render_card_html(cid, corpus.get_card(cid) if cid else None)

    def _page(self, u) -> None:
        """A page, at its one address. Family and teaching pages live on .org, and a bare /x whose page is x.html is sent to
        it, each in a single hop."""
        elsewhere = redirect_for(self.surface, u.path)
        kept = one_address(self.site, u.path, u.query)
        if elsewhere is not None:
            return self._redirect(301, CANONICAL_WITNESS + kept if kept is not None
                                  else elsewhere + (f"?{u.query}" if u.query else ""))
        if kept is not None:
            return self._redirect(301, kept)
        self._static(u.path)

    def _engine(self, u, method: str) -> None:
        query = self._query(u)
        body = self._json_body() if method == "POST" else None
        # Once /ask has opened the Gate (Ask/Seek/Knock) this cookie carries it through the conversation. Not a secret:
        # the gate opens on seeking, and this only remembers it.
        gate_open = "nh_gate=open" in (self.headers.get("cookie") or "")
        # a bank source is the operator's alone until it is seeded public (bank.py)
        operator = (u.path in ("/workshop", "/workshop/status") or u.path.startswith("/bank")) and self._is_operator(query)
        status, payload = self.dispatch(method, u.path, query, body, self.config, gate_open, operator)
        if isinstance(payload, dict) and isinstance(payload.get("_sse"), list):
            return self._sse(status, payload["_sse"])
        extra = raw_house_header(u.path, status, payload, query) or {}
        if u.path == "/ask" and not gate_open and isinstance(payload, dict) and payload.get("gate_open"):
            extra["Set-Cookie"] = "nh_gate=open; Path=/; Max-Age=31536000; SameSite=Lax"
        self._json(status, payload, extra)

    def _mcp(self, path: str, method: str) -> None:
        """The full catalog on /mcp; one plane of it on /mcp/<name>, whose caller sees and may call only that plane."""
        from ..mcp.http import handle_http
        profile, refusal = resolve_mcp_profile(path)
        if refusal is not None:
            return self._json(*refusal)
        status, headers, body = handle_http(method, self.headers, self._body() if method == "POST" else b"", self.config,
                                            profile=profile)
        self.send_response(status)
        for k, v in headers.items():
            self.send_header(k, v)
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _sync_file(self, u) -> None:
        """One allow-listed keeping file, raw, with its sha256: a node re-hashes before it writes. "bytes=N-" resumes."""
        from .. import replicate
        name = self._query(u).get("name", "")
        rng = (self.headers.get("range") or "").strip()
        offset = int(rng[6:-1]) if rng.startswith("bytes=") and rng.endswith("-") and rng[6:-1].isdigit() else 0
        blob = replicate.file_bytes(name, offset=offset)
        if blob is None:
            if offset:
                return self._json(416, {"error": "range not satisfiable", "code": "RANGE"})
            return self._json(404, not_found(u.path))
        data, sha, total = blob
        headers = {"accept-ranges": "bytes", "x-sha256": sha, "cache-control": "no-store"}
        if offset:
            headers["content-range"] = f"bytes {offset}-{total - 1}/{total}"
        self._send(206 if offset else 200, data,
                   "application/x-ndjson; charset=utf-8" if name.endswith(".jsonl") else "application/json; charset=utf-8", headers)

    def _speak(self, u, method: str) -> None:
        """Audio for a line, or a 503 that site/speak.js answers with the browser's own free voice. THE PAID DOOR
        (2026-11-19): a line already paid for replays free for anyone; a new one costs money, so only the operator may ask
        for it, by the same rule as the Helm."""
        from .. import voice
        query = self._query(u)
        text = query.get("text", "")
        if method == "POST":
            body = self._json_body()
            text = body.get("text", text) if isinstance(body, dict) else text
        spoken = voice.speak(text) if voice.may_synthesize(text, self._is_operator(query)) else None
        if not spoken:
            return self._json(503, {"audio": False, "reason": "voice ceiling unavailable — use the browser floor"})
        audio, state = spoken
        self._send(200, audio, "audio/mpeg", {"cache-control": "public, max-age=31536000, immutable", "x-voice-cache": state})

    def _helm(self, u) -> None:
        """THE HELM, the operator's panel. Its data is the operator's; its sign-in shell is public, so the operator can sign
        in from any device, and shows nothing until /helm.json knows them."""
        if u.path.endswith(".json"):
            if not self._is_operator(self._query(u)):
                return self._json(404, {"error": "not found"})
            from .keep import dashboard
            return self._json(200, dashboard(self.config))
        if self.site is not None:
            return self._static("helm.html")
        self._json(404, {"error": "not found"})

    def _helm_action(self, u, method: str) -> None:
        """The Helm's three action doors: /probe runs one allow-listed probe, /discern runs several and returns ONE verdict,
        /push is the operator's own phone. 404 to everyone else. GET lists and executes nothing.

        The status code is about the REQUEST, never the verdict: a probe that ran and found a broken chain is a 200 with
        ok=false, and only an unknown id is a 400. No value from a request reaches an argv (helm_probes.py). The push
        key is a server-side secret, never accepted from a request (helm_push.py)."""
        query = self._query(u)
        if not self._is_operator(query):
            return self._json(404, {"error": "not found"})
        body = self._json_body() if method == "POST" else {}
        body = body if isinstance(body, dict) else {}
        if u.path == "/helm/push":
            from . import helm_push
            if method == "GET":
                return self._json(200, helm_push.status())
            if body.get("forget"):
                return self._json(200, helm_push.forget())
            if body.get("test"):
                return self._json(200, helm_push.test())
            if isinstance(body.get("subscription"), dict):
                return self._json(200, helm_push.subscribe(body["subscription"]))
            return self._json(400, {"ok": False, "error": "one of subscription, test or forget is required"})
        if u.path == "/helm/probe":
            from . import helm_probes as tool
            listed, key = "probes", "probe"
        else:
            from . import helm_discern as tool
            listed, key = "discernments", "discernment"
        if method == "GET":
            return self._json(200, {listed: tool.catalog()})
        res = tool.run(body.get(key) or query.get(key) or "")
        self._json(400 if res.get("verdict") == f"no such {key}" else 200, res)
