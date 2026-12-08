"""Clean URLs — "2 paths on everything" (Matt, 2026-08-22).

Every page must answer to BOTH its clean address (`/golf`) and its old `.html` address
(`/golf.html`), with no forced redirect — whichever a visitor types is served. And the clean-URL
fallback must never become a traversal or content-type hole: an escaping path returns nothing, and
a missing *extensioned* asset (a stray `.css`) is not retried as `.html`.

Tests resolve_site_file() directly — the pure resolver the static handler delegates to — so the
behaviour is proven in milliseconds without warming the whole corpus-backed server.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from concordance.web.api import resolve_site_file, home_for, redirect_for, MOVED_TO_ORG  # noqa: E402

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
    assert home_for("witness", SITE, "/") == "/console.html"
    assert home_for("witness", SITE, "/index.html") == "/console.html"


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
    # the old address must keep working — two paths, both served, no redirect
    for name in ("golf", "grappling", "music", "provision", "wisdom", "workshop", "halls"):
        assert resolve_site_file(SITE, "/" + name + ".html") == (SITE / (name + ".html")).resolve()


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
