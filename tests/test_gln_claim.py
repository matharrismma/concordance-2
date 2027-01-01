"""THE GLN CLAIM (2026-12-29): an anonymous Lean library claims Langlands reciprocity and the grand Riemann hypothesis.
Each stick gets one dated note that says what is claimed and what is not yet checked; neither stick is closed by it."""
from __future__ import annotations

import json
from pathlib import Path

from concordance import status, tickstick as TS

STICKS = Path(__file__).resolve().parent.parent / "data" / "sticks"


def _entry(name):
    return json.loads((STICKS / f"{name}.json").read_text(encoding="utf-8"))


def test_the_notes_land_on_the_two_sticks_the_status_door_reads():
    ids = {"stick_" + TS._slug(s["question"]) for s in _entry("gln_claim_2026_12_29")["sticks"]}
    assert ids == {status.match("the Langlands program"), status.match("the grand Riemann hypothesis")}


def test_each_note_is_a_dated_claim_and_closes_nothing():
    e = _entry("gln_claim_2026_12_29")
    assert e["seals"] == []
    for s in e["sticks"]:
        (m,) = s["marks"]
        assert m["kind"] == "note" and m["source"]
        for words in ("2026-12-29", "claims", "none rejected it", "not yet been reviewed", "OPEN here"):
            assert words in m["claim"], (s["question"], words)


def test_both_questions_still_read_open_after_the_notes(tmp_path):
    for s in _entry("gln_claim_2026_12_29")["sticks"]:
        sid = TS.create(s["question"], s["statement"], s["field"], data_dir=tmp_path)["id"]
        for m in s["marks"]:
            assert TS.tick(sid, m["kind"], m["claim"], source=m["source"], data_dir=tmp_path)["ok"]
        st = status.status_of(s["question"], tmp_path)
        assert st["status"] == "OPEN" and st["held"]["notes"] == 1 and "closed_by" not in st


def test_the_source_notes_carry_the_addresses_in_their_text_and_close_nothing(tmp_path):
    """A plain note does not keep a `source` field, so the 2027-01-01 notes say the addresses in the claim itself."""
    e, first = _entry("gln_sources_2027_01_01"), _entry("gln_claim_2026_12_29")
    assert e["seals"] == []
    assert [s["question"] for s in e["sticks"]] == [s["question"] for s in first["sticks"]]
    for s in e["sticks"]:
        (m,) = s["marks"]
        assert m["kind"] == "note" and "source" not in m
        sid = TS.create(s["question"], s["statement"], s["field"], data_dir=tmp_path)["id"]
        assert TS.tick(sid, m["kind"], m["claim"], data_dir=tmp_path)["ok"]
        (kept,) = TS.fold(tmp_path)[sid]["ticks"]
        assert "github.com/constantterm/gln" in kept["claim"] and "math.mit.edu/~drew/gln" in kept["claim"]
        assert status.status_of(s["question"], tmp_path)["status"] == "OPEN"
