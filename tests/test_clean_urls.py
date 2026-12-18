"""Clean URLs — "2 paths on everything" (Matt, 2026-08-22).
And ONE ADDRESS PER PAGE (2026-12-08).

Every page must answer to BOTH its clean address (`/golf`) and its `.html` address (`/golf.html`):
whichever a visitor types arrives. Since 2026-12-08 (the owner, agreeing to the UX review's decision 4)
the clean one arrives by a 301 to the `.html` one, so each page has one address that is shared, cached
and counted (see one_address in web/addresses.py for why `.html` is the one kept). And the clean-URL
fallback must never become a traversal or content-type hole: an escaping path returns nothing, and
a missing *extensioned* asset (a stray `.css`) is not retried as `.html`.

Tests resolve_site_file() directly — the pure resolver the static handler delegates to — so the
behaviour is proven in milliseconds without warming the whole corpus-backed server.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from concordance.web.api import resolve_site_file, home_for, redirect_for, MOVED_TO_ORG, one_address  # noqa: E402

SITE = (ROOT / "site").resolve()


# ---- Domain Sort Part 2: family/teaching pages 301 to .org on the .com surface ----

def test_family_pages_redirect_to_org_on_secular():
    assert redirect_for("secular", "/bible") == "https://narrowhighway.org/bible"
    assert redirect_for("secular", "/bible.html") == "https://narrowhighway.org/bible.html"
    assert redirect_for("secular", "/read") == "https://narrowhighway.org/read"
    assert redirect_for("secular", "/encyclopedia") == "https://narrowhighway.org/encyclopedia"


def test_verification_pages_stay_on_com():
    for p in ("/checkit", "/", "/proof", "/about", "/connect", "/identity"):
        assert redirect_for("secular", p) is None, p


def test_witness_surface_never_redirects():
    for p in ("/bible", "/read", "/encyclopedia", "/"):
        assert redirect_for("witness", p) is None, p


def test_agent_endpoints_and_ambiguous_pages_do_not_move():
    # JSON agent endpoints (characters/prophecy/... answer application/json) must NOT move; nor the
    # crisis-first page, nor 404-on-org names.
    for p in ("characters", "prophecy", "harmony", "timeline", "backmatter", "places", "narratives",
              "teachings", "seeds", "journal", "steward", "situations", "voices", "corpus",
              "community", "map", "profile", "almanac"):
        assert p not in MOVED_TO_ORG, p


# ---- the bare homepage: SORTED BY SURFACE (Matt, 2026-09-01) ----

def test_the_reach_face_lands_on_the_desk_and_the_witness_in_the_console():
    # THE ONE DESK (the owner, 2026-12-07: "Yes, make it home"): the reach face lands on the desk, which
    # reaches every door and names the MCP endpoint on the page. The witness face is untouched.
    assert home_for("secular", SITE, "/") == "/desk.html"
    assert home_for("secular", SITE, "/index.html") == "/desk.html"
    # THE HEAVENS DECLARE (the owner, 2026-12-18): the witness face lands on the sky, opened on the levels tour.
    assert home_for("witness", SITE, "/") == "/sky.html"
    assert home_for("witness", SITE, "/index.html") == "/sky.html"


def test_the_reach_face_falls_back_to_the_verifier_without_the_desk(tmp_path):
    # The rollback path, pinned: with no desk.html the reach face lands on the verifier, exactly the
    # landing of 2026-11-19, so deleting one file is a complete revert.
    (tmp_path / "verifier.html").write_text("x", encoding="utf-8")
    (tmp_path / "console.html").write_text("x", encoding="utf-8")
    assert home_for("secular", tmp_path, "/") == "/verifier.html"
    assert home_for("witness", tmp_path, "/") == "/console.html"


def test_the_verifier_landing_of_2026_11_19_without_the_desk(tmp_path):
    # THE MVP FRONT DOOR (Matt, 2026-11-19: "the verifier core needs to be all that we have on the
    # landing"). The REACH face lands on the verifier, because the agent builder is the buyer who
    # actually arrived — measured 2026-11-18: 77,981 /mcp calls from 2,950 distinct clients in 30
    # days, against TWENTY /ask requests. The WITNESS face is untouched and still lands in THE
    # UNIFIED HERO (Matt, 2026-10-11), so the family library keeps its front door.
    # Since 2026-12-07 this is the landing the desk falls back to: read here with the desk absent.
    for name in ("verifier.html", "console.html"):
        (tmp_path / name).write_text("x", encoding="utf-8")
    assert home_for("secular", tmp_path, "/") == "/verifier.html"
    assert home_for("secular", tmp_path, "/index.html") == "/verifier.html"
    assert home_for("witness", tmp_path, "/") == "/console.html"
    assert home_for("witness", tmp_path, "/index.html") == "/console.html"


def test_the_reach_face_falls_back_to_the_console_without_the_verifier(tmp_path):
    # The rollback path, pinned: with no verifier.html the secular face returns to EXACTLY the prior
    # behaviour, so deleting one file is a complete revert and can never leave a 500 behind.
    (tmp_path / "console.html").write_text("x", encoding="utf-8")
    assert home_for("secular", tmp_path, "/") == "/console.html"
    assert home_for("witness", tmp_path, "/") == "/console.html"


def test_the_org_home_is_a_setting_and_falls_back_to_the_console(monkeypatch, tmp_path):
    monkeypatch.setenv("NH_ORG_HOME", "console")
    assert home_for("witness", SITE, "/") == "/console.html"
    monkeypatch.delenv("NH_ORG_HOME")
    (tmp_path / "console.html").write_text("x", encoding="utf-8")
    assert home_for("witness", tmp_path, "/") == "/console.html"      # no sky.html: the Console, never a 500
    assert home_for("secular", SITE, "/") == "/desk.html"             # .com is untouched


def test_home_leaves_every_other_path_untouched():
    assert home_for("secular", SITE, "/checkit") == "/checkit"     # the checker is still reachable
    assert home_for("secular", SITE, "/golf") == "/golf"
    assert home_for("secular", SITE, "/about") == "/about"


def test_home_falls_back_when_the_console_is_absent(tmp_path):
    # Reversible and guarded: with no console.html, the secular face falls back to its front door and the
    # witness face to its desk — never a 500.
    (tmp_path / "concordance.html").write_text("x", encoding="utf-8")
    (tmp_path / "index.html").write_text("x", encoding="utf-8")
    assert home_for("secular", tmp_path, "/") == "/concordance.html"
    assert home_for("witness", tmp_path, "/") == "/"


def test_clean_path_serves_the_html_twin():
    for name in ("golf", "grappling", "music", "provision", "wisdom", "workshop", "halls"):
        assert resolve_site_file(SITE, "/" + name) == (SITE / (name + ".html")).resolve(), name


def test_explicit_html_still_resolves():
    # the .html address is the page's one address: it is served as it is
    for name in ("golf", "grappling", "music", "provision", "wisdom", "workshop", "halls"):
        assert resolve_site_file(SITE, "/" + name + ".html") == (SITE / (name + ".html")).resolve()


# ---- one address per page (2026-12-08) ----

def test_a_clean_address_is_sent_to_its_page_with_its_query():
    for name in ("golf", "grappling", "music", "provision", "wisdom", "halls"):
        assert one_address(SITE, "/" + name) == "/" + name + ".html", name
    assert one_address(SITE, "/golf", "hole=3&club=7i") == "/golf.html?hole=3&club=7i"


def test_what_keeps_its_address():
    """/, a directory, an extension, a missing page, an escape, and /tv: tv.html is retired to narrowhighway.tv/,
    which serves /tv by a Caddy rewrite, so sending /tv to /tv.html would loop."""
    assert resolve_site_file(SITE, "/tv") is not None, "the /tv case needs tv.html to mean anything"
    for path in ("/", "", "/golf.html", "/definitely-missing.css", "/library/", "/no-such-hall",
                 "/../secret", "/tv"):
        assert one_address(SITE, path) is None, path


def test_no_link_on_the_site_takes_a_hop():
    """Every link to a bare /x is either an API route or served as it is; a page is linked by its one address."""
    import re
    from concordance.web.api import API_GET_PATHS
    hops = []
    for f in sorted(list(SITE.glob("*.html")) + list(SITE.glob("*.js"))):
        for path in re.findall(r'href="(/[a-z0-9_-]+)["#?]', f.read_text(encoding="utf-8")):
            if path not in API_GET_PATHS and one_address(SITE, path) is not None:
                hops.append(f"{f.name}: {path}")
    assert not hops, hops


@pytest.fixture(scope="module")
def server():
    import os
    import tempfile
    import threading
    from concordance.web import api
    os.environ.setdefault("CONCORDANCE_DATA_DIR", tempfile.mkdtemp())
    httpd = api.build_server(host="127.0.0.1", port=0, surface="secular", site_dir=str(SITE), warm=False)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield ("127.0.0.1", httpd.server_address[1])
    httpd.shutdown()


def _raw_get(addr, path):
    import http.client
    conn = http.client.HTTPConnection(addr[0], addr[1], timeout=30)
    try:
        conn.request("GET", path)
        r = conn.getresponse()
        r.read()
        return r.status, {k.lower(): v for k, v in r.getheaders()}
    finally:
        conn.close()


def test_the_handler_sends_a_clean_address_to_its_page(server):
    """Over a real socket: the redirect is the handler's, so the wire is what is checked."""
    status, h = _raw_get(server, "/golf")
    assert status == 301 and h["location"] == "/golf.html"
    status, h = _raw_get(server, "/golf?hole=3")
    assert status == 301 and h["location"] == "/golf.html?hole=3"
    assert _raw_get(server, "/golf.html")[0] == 200
    assert _raw_get(server, "/tv")[0] == 200                 # served, not looped
    assert _raw_get(server, "/")[0] == 200
    assert _raw_get(server, "/capabilities")[0] == 200       # an API route is never moved


def test_a_page_moved_to_org_is_sent_there_in_one_hop(server):
    """2026-12-08, read live: .com/bible answered 301 to .org/bible, which answered 301 to .org/bible.html. A bare
    address of a page moved to .org now goes straight to the .org page's own address, query kept."""
    status, h = _raw_get(server, "/bible")
    assert status == 301 and h["location"] == "https://narrowhighway.org/bible.html"
    status, h = _raw_get(server, "/read?book=John")
    assert status == 301 and h["location"] == "https://narrowhighway.org/read.html?book=John"
    status, h = _raw_get(server, "/bible.html")
    assert status == 301 and h["location"] == "https://narrowhighway.org/bible.html"
    status, h = _raw_get(server, "/encyclopedia")                # no page of that name here: the path is kept
    assert status == 301 and h["location"] == "https://narrowhighway.org/encyclopedia"


def test_root_is_index():
    assert resolve_site_file(SITE, "/") == (SITE / "index.html").resolve()


def test_missing_returns_none():
    assert resolve_site_file(SITE, "/no-such-hall") is None
    assert resolve_site_file(SITE, "/no-such-hall.html") is None


def test_extensioned_miss_is_not_retried_as_html():
    # a stray /x.css must 404, never resolve to x.css.html (content-type safety)
    assert resolve_site_file(SITE, "/definitely-missing.css") is None


def test_traversal_is_blocked():
    for attack in ("/../secret", "/golf/../../api.py", "/../../etc/passwd", "/..%2f..%2fapi.py"):
        assert resolve_site_file(SITE, attack) is None, attack


if __name__ == "__main__":
    import pytest
    sys.exit(int(pytest.main([__file__, "-q"])))
