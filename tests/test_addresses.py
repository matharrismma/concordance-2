"""Every address handed out arrives (the gaps review, 2026-12-10).

The review found addresses that answered 200 and were still wrong: "Read the whole passage" opened the reading
lessons, herb cautions linked the home page, .org's sitemap named https://127.0.0.1 for every page it has, and a
mistyped page met a person with raw JSON. Nothing reported any of it, since nothing was a 404. These hold each one:
what a page or an answer links is never a retired address, a crawler is told a public address, and a page that is not
there says so as a page.

Runnable with pytest OR directly.
"""
from __future__ import annotations

import ast
import http.client
import json
import os
import re
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import pytest  # noqa: E402

from concordance import doors  # noqa: E402
from concordance.web import api  # noqa: E402

SITE = ROOT / "site"


@pytest.fixture(scope="module", params=["secular", "witness"])
def face(request, tmp_path_factory):
    with pytest.MonkeyPatch.context() as m:          # put back after, or a later test reads its data here
        if not os.environ.get("CONCORDANCE_DATA_DIR"):
            m.setenv("CONCORDANCE_DATA_DIR", str(tmp_path_factory.mktemp("face")))
        httpd = api.build_server(host="127.0.0.1", port=0, surface=request.param, site_dir=str(SITE), warm=False)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        yield request.param, httpd.server_address[1]
        httpd.shutdown()


def _ask(port, path, method="GET", **headers):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    try:
        conn.request(method, path, headers={k.replace("_", "-"): v for k, v in headers.items()})
        r = conn.getresponse()
        return r.status, {k.lower(): v for k, v in r.getheaders()}, r.read()
    finally:
        conn.close()


# ── what a crawler is told ────────────────────────────────────────────────────────────────────────────────────
PUBLIC = {"secular": "https://narrowhighway.com", "witness": "https://narrowhighway.org"}


def test_a_crawler_is_never_told_a_loopback_address(face):
    """.org's app calls this engine over loopback, so the Host header said 127.0.0.1 there."""
    surface, port = face
    _, _, robots = _ask(port, "/robots.txt", host="127.0.0.1:8001")
    _, _, sitemap = _ask(port, "/sitemap.xml", host="127.0.0.1:8001")
    assert f"Sitemap: {PUBLIC[surface]}/sitemap.xml" in robots.decode()
    locs = re.findall(r"<loc>([^<]+)</loc>", sitemap.decode())
    assert locs and all(u.startswith(PUBLIC[surface] + "/") for u in locs), locs[:3]


def test_a_named_host_is_kept():
    assert api.public_base("narrowhighway.com", "secular") == "https://narrowhighway.com"
    assert api.public_base("my-node.example:8443", "secular") == "https://my-node.example"
    for loop in ("", "localhost:8002", "127.0.0.1", "[::1]:8001"):
        assert api.public_base(loop, "witness") == PUBLIC["witness"], loop


def test_the_sitemap_names_the_pages_the_face_serves(face):
    """It was a list kept by hand: the operator's steward was on it, most door pages were not, and .com named two
    pages it sends on to .org. Every page on it now answers for itself, and every room of a door is on it."""
    surface, port = face
    pages = api.sitemap_pages(surface)
    assert "/steward.html" not in pages and "/helm.html" not in pages
    for p in pages:
        assert _ask(port, p)[0] == 200, f"{p} on the {surface} face is not a page of its own"
    for d in doors.doors().values():
        for v in d["views"]:
            p = v["href"].split("?")[0].split("#")[0]
            assert p in pages or p in api.RETIRED or api.redirect_for(surface, p), p


# ── a page that is not there ──────────────────────────────────────────────────────────────────────────────────
BROWSER = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"


def test_a_person_at_a_missing_page_meets_a_page(face):
    """It was the agents' JSON, whatever was asked for, and what it offered were retired addresses."""
    _, port = face
    status, h, body = _ask(port, "/bibel.html", accept=BROWSER)
    text = body.decode("utf-8")
    assert status == 404 and h["content-type"].startswith("text/html")
    assert "There is no page here" in text and 'href="/bible.html"' in text and "noindex" in text
    assert _ask(port, "/no-such-place", accept=BROWSER)[1]["content-type"].startswith("text/html")


def test_a_program_at_a_missing_address_still_meets_json(face):
    _, port = face
    for path, accept in (("/no-such-route", "application/json"), ("/no-such-route", "*/*"), ("/gone.js", BROWSER)):
        status, h, body = _ask(port, path, accept=accept)
        assert status == 404 and h["content-type"].startswith("application/json"), (path, accept)
        json.loads(body)


def test_the_missing_page_writes_nothing_back_unescaped():
    html = api.render_missing_html(SITE, '/<img src=x onerror="alert(1)">')
    assert "<img" not in html and "&lt;img" in html


# ── HEAD ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_head_answers_a_page_as_get_does_without_the_body(face):
    """Link checkers and uptime monitors ask with HEAD; every page answered 501, which reads as a dead site."""
    _, port = face
    for path in ("/", "/desk.html", "/look.css", "/robots.txt", "/no-such-page.html", "/hymns.html"):
        gs, gh, _ = _ask(port, path)
        hs, hh, body = _ask(port, path, method="HEAD")
        assert (hs, hh.get("content-type"), hh.get("content-length"), hh.get("location")) == \
            (gs, gh.get("content-type"), gh.get("content-length"), gh.get("location")), path
        assert body == b"", path


def test_an_uptime_monitor_may_ask_health_with_head(face):
    _, port = face
    gs, gh, _ = _ask(port, "/health")
    hs, hh, body = _ask(port, "/health", method="HEAD")
    assert (gs, hs, body) == (200, 200, b"") and hh.get("content-type") == gh.get("content-type")


def test_head_never_runs_an_engine_route(face):
    _, port = face
    for path in ("/search?q=water", "/speak?text=x", "/card?id=x"):
        assert _ask(port, path, method="HEAD")[0] == 501, path


# ── no address we hand out is a retired one ───────────────────────────────────────────────────────────────────
# Kept on purpose, each with why.
STILL_NAMED = {
    "/tv.html": "the guide's own page: on .com and .org it goes on to narrowhighway.tv, the face it names",
    "/spiral.html": "goes on to the Atlas's own spiral view, which is the spiral",
}


def _bare(address: str) -> str:
    return address.split("?")[0].split("#")[0]


def test_no_page_links_a_retired_address():
    """A retired address answers, so a link to one is never reported: the proof badge, the gate and the audit links all
    landed somewhere other than what they said. theories.html is the box's own file, written daily by
    tools/theory_map.py, so the generator is read in its place."""
    files = [p for p in [*SITE.glob("*.html"), *SITE.glob("*.js")] if p.name != "theories.html"]
    files += [ROOT / "tools" / "theory_map.py"]
    bad = []
    for p in files:
        text = p.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r"""(?:href=\\?["']?|href: ?["'])(/[A-Za-z0-9_.-]+\.html)""", text):
            if m.group(1) in api.RETIRED and m.group(1) not in STILL_NAMED:
                bad.append((p.name, text.count("\n", 0, m.start()) + 1, m.group(1), api.RETIRED[m.group(1)]))
    assert not bad, f"links to retired addresses (name the page itself): {bad}"


def test_no_answer_hands_out_a_retired_address():
    """The engine's replies carry links too. Herb cautions and almanac entries linked pages retired in August, which
    are the home page now; the coach's whole floor opened the agents' JSON."""
    bad = []
    for p in sorted((ROOT / "src" / "concordance").rglob("*.py")):
        if p.name in ("addresses.py", "assay.py"):          # the retired list itself, and the measure of dead ends
            continue
        tree = ast.parse(p.read_text(encoding="utf-8"))
        docs = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)}
        for n in ast.walk(tree):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value.startswith("/") and id(n) not in docs:
                a = _bare(n.value)
                if a in api.RETIRED and a not in STILL_NAMED:
                    bad.append((p.name, n.lineno, a))
    assert not bad, f"answers that hand out retired addresses: {bad}"


def test_a_passage_opens_the_passage():
    """/read.html is the reading lessons. A Scripture source in the Shepherd's reply, and "Read the whole passage" under
    a parable, opened them in place of the passage."""
    console = (ROOT / "src" / "concordance" / "console.py").read_text(encoding="utf-8")
    parable = (SITE / "parable.html").read_text(encoding="utf-8")
    assert "read.html?ref=" not in console and "read.html?ref=" not in parable
    assert 'f"/bible.html?ref={ref}"' in console and 'href="/bible.html?ref=' in parable


def test_every_study_hit_opens_what_it_names():
    """Each hit names where to open it. Archetypes, storyboards, tables and places named pages that are gone, and the
    harmony and timeline pages ignored the event they were sent."""
    from concordance import study_index
    from concordance.config import EngineConfig
    seen = {}
    for word in ("david", "flood", "jerusalem", "peace", "shepherd", "cubit", "wilderness", "supper", "exile"):
        for hit in study_index.find(word)["hits"]:
            seen.setdefault(hit["kind"].split(":")[0], hit["open"])
    assert {"archetype", "storyboard", "movement", "table", "place", "harmony", "timeline"} <= set(seen), sorted(seen)
    cfg = EngineConfig(surface="witness")
    for kind, where in seen.items():
        path, _, query = where.partition("?")
        if path.endswith(".html"):
            assert (SITE / path.lstrip("/")).is_file(), where
            if "id=" in query:
                page = (SITE / path.lstrip("/")).read_text(encoding="utf-8")
                assert "URLSearchParams(location.search).get('id')" in page and "'ev-'+want" in page, where
        else:
            status, _ = api.dispatch("GET", path, dict(kv.split("=", 1) for kv in query.split("&") if kv), None, cfg)[:2]
            assert status == 200, where


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
