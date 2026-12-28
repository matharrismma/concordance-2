"""THE WAY IN (site/way.html, docs/PATTERN.md; Matt, 2026-12-28: "go to the visual and 3d render then incorporate",
"Establish the village around it"). The picture is a door, so what it names must be real: every servant is one the
village has, once each and by its own name; every address ships; and what is left empty stays empty."""
from __future__ import annotations

import re
from pathlib import Path

from concordance import faces

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
PAGE = (SITE / "way.html").read_text(encoding="utf-8")
DRAW = (SITE / "way.js").read_text(encoding="utf-8")
PATTERN = (ROOT / "docs" / "PATTERN.md").read_text(encoding="utf-8")
TENTS = re.findall(r'\["(face_\w+)","([^"]+)",(-?\d+),(-?\d+)\]', PAGE)


def test_every_servant_camps_once_under_its_own_name():
    assert sorted((i, n) for i, n, _, _ in TENTS) == sorted((f["id"], f["name"]) for f in faces.roster())


def test_the_village_camps_outside_the_court():
    for i, _, x, y in TENTS:
        assert int(x) < -20 or int(x) > 80 or abs(int(y)) > 25, i


def test_every_address_ships():
    hrefs = re.findall(r'href:"(/[^"]+)"', PAGE)
    assert len(hrefs) >= 7
    for h in hrefs:
        assert (SITE / re.split(r"[?#]", h)[0].lstrip("/")).is_file(), h
    for f in re.findall(r'"(/three/[^"]+|/way\.js)"', PAGE + DRAW):
        assert (SITE / f.lstrip("/")).is_file(), f


def test_the_places_left_empty_hold_no_tool():
    empty = [ln for ln in PAGE.split("{id:") if "empty:1" in ln]
    assert len(empty) == 2                                       # the altar and the incense altar
    assert not any("href:" in e for e in empty)
    assert "nothing here speaks for Him" in PAGE and "does not claim to be a tabernacle" in PAGE


def test_the_pattern_page_names_every_servant_the_picture_draws():
    for _, name, _, _ in TENTS:
        assert name.replace("the ", "") in PATTERN, name
