"""The decomposer judges by fit, proposes, and never cuts.

The owner, 2026-12-12: "we need a decomposer. Something that breaks down the old and dead and provides the
substrate for new to grow in its place" — and the same day, the correction that is the method: "It must be
about fit. Not use." — and: "Referee and judges. ... The referee is the conductor. The conductor can be rule
based." tools/decomposer.py judges each part of the village by a referee that is not the part, runs every
proposal through the Conductor's gates (conductor/reference.py), and stops at "ready for the owner's yes".

Four things here matter more than the arithmetic:

THE RULES ARE FROZEN. Their hash is pinned below. A rule changed in place fails here, and the message says what
an amendment takes: a new version, a CHANGELOG line, a full re-run, both results kept.

UNKNOWN IS NEVER A CUT. A part the referee cannot see stays, and becomes a question. The gates fail closed: no
evidence halts, one kind of evidence halts, one judge waits, a split goes up, a fresh agreement holds.

THE BENCH IS MEASURED, NOT BELIEVED. A model judge counts only once its agreement with people has been measured
from the ballots themselves; a judge counts once on a part however often it rules, and never on its own draft.

IT IS READ-ONLY. No search, no keeping, no want opened, nothing masked. A run over a directory of sentinels
leaves every one byte for byte and adds only its own report and one line of a hash-chained history.
"""
from __future__ import annotations

import ast
import importlib.util
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

import pytest  # noqa: E402

from concordance import faces  # noqa: E402

_spec = importlib.util.spec_from_file_location("decomposer", ROOT / "tools" / "decomposer.py")
dec = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dec)

NOW = 1_800_000_000.0
NEVER_A_CRY = lambda _w: False  # noqa: E731

# ── the frozen rules ─────────────────────────────────────────────────────────────────────────────────────

# version -> the sha-256 of the rules, canonical JSON. An amendment adds a line here; it never edits one.
PINS = {
    "1.0": "df01a560bf212ec758aa49c797666fb28629f85702910c06abd7a323aec7c8bb",
}


def test_the_rules_are_frozen_and_their_hash_is_pinned():
    v = dec.RULES["version"]
    assert v in PINS, f"rules version {v} is not pinned: an amendment adds its own line to PINS"
    assert dec.rules_hash() == PINS[v], (
        "A RULE CHANGED IN PLACE. An amendment takes a new RULES['version'], a CHANGELOG line, a full re-run "
        "with both results kept, and its own line in PINS (docs/SOP/DECOMPOSER.md)")


def test_the_rules_cannot_be_changed_while_the_process_runs():
    with pytest.raises(TypeError):
        dec.RULES["floor_min_kinds"] = 1
    with pytest.raises(TypeError):
        dec.RULES["wait_seconds"]["scope"] = 0


def test_the_rules_say_two_kinds_two_judges_and_a_window():
    r = dec.RULES
    assert r["floor_min_kinds"] == 2 and r["witness_min_judges"] == 2
    assert r["wait_seconds"]["scope"] == 3600 and r["wait_seconds"]["shelf"] == 86400
    assert r["wait_seconds"]["canon"] == 7 * 86400
    assert set(r["protected"]["kinds"]) == set(dec.ticket.PROTECTED), "the never-units are the ticket's, called"
    assert "scripture" in r["protected"]["shelves"]


def test_nothing_reads_use():
    """Fit, not use: no traffic, no trail, no firing window is opened."""
    src = (ROOT / "tools" / "decomposer.py").read_text(encoding="utf-8")
    for used in ("activity.jsonl", "stigmergy", "scope_fires(texts", "window_days", "live_probes"):
        assert used not in src, used


# ── a small village to judge ─────────────────────────────────────────────────────────────────────────────

REG = {
    "face_a": {"name": "the A", "scope": ["budget", "debt", "pray"],
               "shelves": ["economics", "empty_shelf", "scripture"], "paths": ["codex.creeds"]},
    "face_b": {"name": "the B", "scope": ["prayer", "faith", "budget planning"], "shelves": ["sermons"], "paths": []},
    "face_c": {"name": "the C", "scope": ["soil", "debt", "help"], "shelves": ["soil_science"], "paths": []},
}
ROWS = [
    {"text": "how do I budget and pay debt", "faces": ["face_a"]},
    {"text": "help me pray and keep my faith", "faces": ["face_b"]},
    {"text": "my soil is poor", "faces": ["face_c"]},
    {"text": "my debt to the soil bank", "faces": ["face_c"]},
    {"text": "help with my budget", "faces": ["face_a"]},
]


def _fires_for(registry):
    """The faces' match, restated for the fixture: a phrase as a substring, a word as a token."""
    import re

    def fires(texts):
        out = {}
        for fid, f in registry.items():
            for s in f["scope"]:
                n = 0
                for t in texts:
                    low = " " + t.lower() + " "
                    toks = set(re.findall(r"[a-z0-9]+", t.lower()))
                    n += 1 if ((s in low) if " " in s else (s in toks)) else 0
                out[f"{fid}|{s}"] = {"fires": n}
        return out
    return fires


VILLAGE = {"at": NOW - 3600, "faces": [
    {"id": "face_a", "shelves": {"economics": 120, "empty_shelf": 0, "scripture": 0},
     "paths": {"codex.creeds": 6}, "unfed": 1},
    {"id": "face_b", "shelves": {"sermons": 40}, "paths": {}, "unfed": 0},
    {"id": "face_c", "shelves": {"soil_science": 0}, "paths": {}, "unfed": 0},
]}
WANTS = {
    "want_1": {"state": "open", "options": [], "query": "an old want", "plane": "human",
               "opened_at": NOW - 400 * 86400},
    "want_2": {"state": "options_ready", "options": [{}, {}], "query": "a bread recipe", "plane": "human"},
    "want_3": {"state": "closed"},
    "want_4": {"state": "dropped"},
}


def _judge(rows=None, registry=None, village=VILLAGE, wants=None, judges=None, ballots=None, now=NOW,
           crisis_fn=NEVER_A_CRY, previous=None, masked_fn=lambda _u: False):
    registry = REG if registry is None else registry
    return dec.judge(ROWS if rows is None else rows, registry, _fires_for(registry), village,
                     WANTS if wants is None else wants, judges or {}, ballots or [], now, crisis_fn,
                     masked_fn, previous=previous)


def _unit(rep, uid):
    return next(u for u in rep["units"] if u["id"] == uid)


def _proposal(rep, uid):
    return next((p for p in rep["proposals"] if p["unit"] == uid), None)


def _ballot(unit, judge, ruling, at=NOW - 10 * 86400, to=None):
    return {"unit": unit, "judge": judge, "ruling": ruling, "to": to, "at": float(at)}


# ── the referee: scope words ─────────────────────────────────────────────────────────────────────────────

def test_a_word_that_fires_only_on_its_own_faces_questions_fits():
    u = _unit(_judge(), "scope:face_a|budget")
    assert u["outcome"] == dec.FITS and u["kinds"] == [dec.LABELS] and len(u["evidence"]["own"]) == 2


def test_a_word_no_labelled_question_says_is_unknown_and_feeds_the_battery():
    u = _unit(_judge(), "scope:face_b|prayer")
    assert u["outcome"] == dec.UNKNOWN and u["kinds"] == [] and "untested" in u["reason"]
    assert [s["feeds"] for s in u["substrate"]] == ["battery"]


def test_a_word_that_fires_on_its_own_and_anothers_is_contested_and_goes_to_the_bench():
    u = _unit(_judge(), "scope:face_a|debt")
    assert u["outcome"] == dec.UNKNOWN and "contested" in u["reason"] and u["kinds"] == [dec.LABELS]
    assert [s["feeds"] for s in u["substrate"]] == ["bench"]


def test_a_word_that_fires_only_on_one_other_faces_questions_fits_elsewhere():
    rep = _judge()
    u = _unit(rep, "scope:face_a|pray")
    assert u["outcome"] == dec.ELSEWHERE and u["to"] == ["face_b"]
    assert [s["feeds"] for s in u["substrate"]] == ["face:face_b"]
    p = _proposal(rep, "scope:face_a|pray")
    assert p["ruling"] == dec.ELSEWHERE and p["to"] == "face_b" and p["from"] == "referee"


def test_a_word_that_fires_only_where_it_is_wrong_and_on_no_shared_face_fits_nowhere():
    u = _unit(_judge(), "scope:face_c|help")
    assert u["outcome"] == dec.NOWHERE and u["to"] == []
    assert [s["feeds"] for s in u["substrate"]] == ["ticket"]


def test_every_scope_word_is_judged_exactly_once():
    rep = _judge()
    ids = [u["id"] for u in rep["units"] if u["kind"] == dec.SCOPE]
    assert len(ids) == len(set(ids)) == sum(len(f["scope"]) for f in REG.values())


def test_the_real_village_is_judged_word_for_word_by_the_faces_own_match():
    """The live registry and the live battery: every scope word judged once, and the match called, not copied."""
    reg = faces.faces()
    rows = dec.questions()
    seen = []

    def counting(texts):
        seen.append(tuple(texts))
        return faces.scope_fires(texts)
    rep = dec.judge(rows, reg, counting, None, {}, {}, [], NOW, NEVER_A_CRY)
    assert len(seen) == len(rows) and all(len(t) == 1 for t in seen)
    scope = rep["health"]["by_kind"][dec.SCOPE]
    assert scope["units"] == sum(len(f["scope"]) for f in reg.values())
    assert scope["units"] == sum(scope[o] for o in dec.OUTCOMES)


# ── the referee: shelf names and card paths ──────────────────────────────────────────────────────────────

def test_a_shelf_name_that_holds_cards_fits():
    u = _unit(_judge(), "shelf:face_a|economics")
    assert u["outcome"] == dec.FITS and u["evidence"] == {"cards": 120}


def test_a_shelf_name_that_holds_none_fits_nowhere_and_its_need_goes_to_forage():
    u = _unit(_judge(), "shelf:face_a|empty_shelf")
    assert u["outcome"] == dec.NOWHERE and set(u["kinds"]) == {dec.STRUCTURE, dec.LABELS}
    assert {s["feeds"] for s in u["substrate"]} == {"forage", "face:face_a"}


def test_an_empty_shelf_whose_face_was_fed_has_one_kind_of_evidence_only():
    u = _unit(_judge(), "shelf:face_c|soil_science")
    assert u["outcome"] == dec.NOWHERE and u["kinds"] == [dec.STRUCTURE]


def test_without_a_village_walk_every_shelf_and_path_is_unknown_never_a_misfit():
    rep = _judge(village=None)
    for u in rep["units"]:
        if u["kind"] in (dec.SHELF, dec.PATH):
            assert u["outcome"] == dec.UNKNOWN and "no village walk" in u["reason"]
    assert not [p for p in rep["proposals"] if p["kind"] in (dec.SHELF, dec.PATH)]


def test_a_walk_too_old_to_read_is_not_read():
    old = dict(VILLAGE, at=NOW - 3 * 86400)
    u = _unit(_judge(village=old), "shelf:face_a|empty_shelf")
    assert u["outcome"] == dec.UNKNOWN and "not read" in u["reason"]


def test_a_name_the_walk_did_not_count_is_unknown_not_empty():
    v = {"at": NOW - 60, "faces": [{"id": "face_b", "shelves": {}, "paths": {}}]}
    u = _unit(_judge(village=v), "shelf:face_b|sermons")
    assert u["outcome"] == dec.UNKNOWN and "did not count" in u["reason"]


def test_a_path_nobody_could_walk_is_unknown_and_a_held_path_fits():
    v = json.loads(json.dumps(VILLAGE))
    assert _unit(_judge(village=v), "path:face_a|codex.creeds")["outcome"] == dec.FITS
    v["faces"][0]["paths"]["codex.creeds"] = None
    assert _unit(_judge(village=v), "path:face_a|codex.creeds")["outcome"] == dec.UNKNOWN


# ── RED: what is never a unit ────────────────────────────────────────────────────────────────────────────

def test_scriptures_shelf_is_never_proposed_even_when_it_reads_empty():
    rep = _judge()
    assert _proposal(rep, "shelf:face_a|scripture") is None
    held = next(p for p in rep["held_back"] if p["unit"] == "shelf:face_a|scripture")
    assert held["tripped"] == "RED" and _unit(rep, "shelf:face_a|scripture")["substrate"] == []


def test_a_word_the_crisis_gate_takes_is_never_proposed():
    rep = _judge(crisis_fn=lambda w: w == "help")
    assert _proposal(rep, "scope:face_c|help") is None
    assert any(p["unit"] == "scope:face_c|help" for p in rep["held_back"])


def test_a_crisis_gate_that_cannot_be_asked_holds_every_word_back():
    def broken(_w):
        raise RuntimeError("the backstop would not load")
    rep = _judge(crisis_fn=broken)
    assert not [p for p in rep["proposals"] if p["kind"] == dec.SCOPE]
    assert all("fail closed" in u["protected"] for u in rep["units"] if u["kind"] == dec.SCOPE)


# ── the gates, failing closed ────────────────────────────────────────────────────────────────────────────

def test_one_kind_of_evidence_halts_at_the_floor():
    p = _proposal(_judge(), "scope:face_a|pray")
    assert p["tripped"] == "FLOOR" and p["verdicts"]["FLOOR"]["verdict"] == "HALT"
    assert p["status"] == "needs a second kind of evidence"


def test_two_kinds_and_no_judges_waits_on_the_judges():
    p = _proposal(_judge(), "shelf:face_a|empty_shelf")
    assert p["tripped"] == "WITNESS" and p["verdicts"]["WITNESS"]["verdict"] == "WAIT"


def test_with_no_bench_nothing_is_ever_ready():
    rep = _judge()
    assert rep["proposals"] and all(p["status"] != "ready for the owner's yes" for p in rep["proposals"])


PEOPLE = {"p1": dec.PERSON, "p2": dec.PERSON}


def test_two_people_agreeing_past_the_window_make_it_ready_for_the_owners_yes_and_no_more():
    uid = "scope:face_a|pray"
    ballots = [_ballot(uid, "p1", dec.ELSEWHERE, to="face_b"), _ballot(uid, "p2", dec.ELSEWHERE, to="face_b")]
    p = _proposal(_judge(judges=PEOPLE, ballots=ballots), uid)
    assert p["tripped"] is None and p["status"] == "ready for the owner's yes"
    assert all(v["verdict"] == "PASS" for v in p["verdicts"].values())


def test_a_fresh_agreement_holds_for_its_window():
    uid = "scope:face_a|pray"
    ballots = [_ballot(uid, "p1", dec.ELSEWHERE, to="face_b", at=NOW - 600),
               _ballot(uid, "p2", dec.ELSEWHERE, to="face_b", at=NOW - 60)]
    p = _proposal(_judge(judges=PEOPLE, ballots=ballots), uid)
    assert p["tripped"] == "WAIT" and p["verdicts"]["WAIT"]["verdict"] == "HOLD"
    shelf = "shelf:face_a|empty_shelf"
    two_hours = [_ballot(shelf, "p1", dec.NOWHERE, at=NOW - 7200), _ballot(shelf, "p2", dec.NOWHERE, at=NOW - 7200)]
    assert _proposal(_judge(judges=PEOPLE, ballots=two_hours), shelf)["tripped"] == "WAIT", "a shelf waits a day"


def test_judges_who_split_send_it_up():
    uid = "shelf:face_a|empty_shelf"
    ballots = [_ballot(uid, "p1", dec.NOWHERE), _ballot(uid, "p2", dec.FITS)]
    p = _proposal(_judge(judges=PEOPLE, ballots=ballots), uid)
    assert p["tripped"] == "WITNESS" and "goes up" in p["verdicts"]["WITNESS"]["reason"]


def test_one_judge_counts_once_however_often_it_rules():
    uid = "shelf:face_a|empty_shelf"
    ballots = [_ballot(uid, "p1", dec.NOWHERE, at=NOW - 9 * 86400 + i) for i in range(5)]
    p = _proposal(_judge(judges=PEOPLE, ballots=ballots), uid)
    assert p["tripped"] == "WITNESS" and "1 of 2" in p["verdicts"]["WITNESS"]["reason"]


def test_a_judge_not_on_the_bench_is_set_aside():
    uid = "shelf:face_a|empty_shelf"
    ballots = [_ballot(uid, "p1", dec.NOWHERE), _ballot(uid, "stranger", dec.NOWHERE)]
    rep = _judge(judges=PEOPLE, ballots=ballots)
    assert _proposal(rep, uid)["tripped"] == "WITNESS"
    assert any("not on the bench" in s for s in _unit(rep, uid)["bench"]["set_aside"])


def test_a_judge_never_judges_its_own_draft():
    uid = "shelf:face_a|empty_shelf"
    ballots = [_ballot(uid, "p1", dec.DRAFT, at=NOW - 20 * 86400), _ballot(uid, "p1", dec.NOWHERE),
               _ballot(uid, "p2", dec.NOWHERE)]
    rep = _judge(judges=PEOPLE, ballots=ballots)
    assert _proposal(rep, uid)["tripped"] == "WITNESS"
    assert any("its own draft" in s for s in _unit(rep, uid)["bench"]["set_aside"])


def test_the_bench_alone_is_one_kind_of_evidence():
    """Two judges agree a word the referee never saw fits nowhere. That is a case for the rulebook and a
    proposal, and it halts at the floor: a ruling is one kind, and the referee has not seen the word."""
    uid = "scope:face_b|prayer"
    rep = _judge(judges=PEOPLE, ballots=[_ballot(uid, "p1", dec.NOWHERE), _ballot(uid, "p2", dec.NOWHERE)])
    p = _proposal(rep, uid)
    assert p["from"] == "bench" and p["tripped"] == "FLOOR"
    assert any(c["unit"] == uid and c["referee"] == dec.UNKNOWN for c in rep["cases"])


def test_the_bench_can_keep_what_the_referee_would_break_and_that_is_a_case():
    uid = "scope:face_c|help"
    rep = _judge(judges=PEOPLE, ballots=[_ballot(uid, "p1", dec.FITS), _ballot(uid, "p2", dec.FITS)])
    assert _proposal(rep, uid) is None
    assert any(c["unit"] == uid and c["bench"] == dec.FITS for c in rep["cases"])


def test_no_evidence_and_no_ruling_halts_at_the_input():
    u = {"id": "scope:x|y", "kind": dec.SCOPE, "outcome": dec.NOWHERE, "to": [], "evidence": {}, "kinds": [],
         "protected": None}
    g = dec.run_gates(u, {"ruling": dec.NOWHERE, "to": None}, [], NOW)
    assert g["tripped"] == "INPUT" and g["verdicts"]["INPUT"]["verdict"] == "HALT"


# ── a model on the bench ─────────────────────────────────────────────────────────────────────────────────

def _calibrating(n, agree, model="m1"):
    out = []
    for i in range(n):
        out.append(_ballot(f"scope:cal|{i}", "p1", dec.FITS))
        out.append(_ballot(f"scope:cal|{i}", model, dec.FITS if i < agree else dec.NOWHERE))
    return out


def test_a_model_counts_only_once_its_agreement_with_people_is_measured():
    bench = {"p1": dec.PERSON, "m1": dec.MODEL}
    uid = "shelf:face_a|empty_shelf"
    case = [_ballot(uid, "p1", dec.NOWHERE), _ballot(uid, "m1", dec.NOWHERE)]
    raw = _proposal(_judge(judges=bench, ballots=case), uid)
    assert raw["tripped"] == "WITNESS", "an unmeasured model is kept, and does not count"
    few = _proposal(_judge(judges=bench, ballots=_calibrating(19, 19) + case), uid)
    assert few["tripped"] == "WITNESS", "19 shared rulings is fewer than the rule's 20"
    wrong = _proposal(_judge(judges=bench, ballots=_calibrating(20, 17) + case), uid)
    assert wrong["tripped"] == "WITNESS", "85% agreement is under the rule's 90%"
    good = _proposal(_judge(judges=bench, ballots=_calibrating(20, 18) + case), uid)
    assert good["tripped"] is None, "20 shared at 90%: the model now counts as a witness"


def test_a_models_agreement_on_the_part_being_judged_never_calibrates_it_for_that_part():
    """Nineteen measured parts and this one: on every OTHER part it is measured on 19, short of 20, so here it
    does not count, though on the whole bench it has agreed 20 times."""
    bench = {"p1": dec.PERSON, "m1": dec.MODEL}
    uid = "shelf:face_a|empty_shelf"
    ballots = _calibrating(19, 19) + [_ballot(uid, "p1", dec.NOWHERE), _ballot(uid, "m1", dec.NOWHERE)]
    assert dec.calibration(ballots, bench)["m1"]["shared"] == 20
    assert dec.calibration(ballots, bench, exclude=uid)["m1"]["shared"] == 19
    rulings, set_aside = dec.counted(uid, ballots, bench)
    assert [r["judge"] for r in rulings] == ["p1"] and "not yet measured" in set_aside[0]


def test_a_model_that_says_it_is_calibrated_is_not_thereby_calibrated(tmp_path):
    (tmp_path / "decomposer").mkdir()
    (tmp_path / "decomposer" / "bench.json").write_text(json.dumps(
        {"judges": [{"id": "m1", "kind": "model", "calibrated": True, "counts": True}]}), encoding="utf-8")
    judges, problems = dec.read_bench(tmp_path)
    assert judges == {"m1": dec.MODEL} and not problems
    assert dec.calibration([], judges)["m1"]["counts"] is False


def test_the_people_splitting_teaches_a_model_nothing():
    bench = {"p1": dec.PERSON, "p2": dec.PERSON, "m1": dec.MODEL}
    ballots = [_ballot("scope:cal|0", "p1", dec.FITS), _ballot("scope:cal|0", "p2", dec.NOWHERE),
               _ballot("scope:cal|0", "m1", dec.FITS)]
    assert dec.calibration(ballots, bench)["m1"]["shared"] == 0


# ── wants: a person is the referee ───────────────────────────────────────────────────────────────────────

def test_a_live_want_is_unknown_however_old_it_is():
    rep = _judge()
    old, ready = _unit(rep, "want:want_1"), _unit(rep, "want:want_2")
    assert old["outcome"] == ready["outcome"] == dec.UNKNOWN
    young = dict(WANTS, want_1=dict(WANTS["want_1"], opened_at=NOW - 60))
    assert _unit(_judge(wants=young), "want:want_1")["outcome"] == old["outcome"], "age decides nothing"


def test_a_want_with_options_asks_a_person_to_choose_or_drop():
    u = _unit(_judge(), "want:want_2")
    assert [s["feeds"] for s in u["substrate"]] == ["bench"] and "choose" in u["substrate"][0]["what"]


def test_returned_wants_are_counted_and_never_judged_again():
    rep = _judge()
    assert rep["inputs"]["wants_returned"] == {"closed": 1, "dropped": 1}
    assert not [u for u in rep["units"] if u["id"] in ("want:want_3", "want:want_4")]


def test_a_ballot_cannot_return_a_want():
    uid = "want:want_2"
    rep = _judge(judges=PEOPLE, ballots=[_ballot(uid, "p1", dec.NOWHERE), _ballot(uid, "p2", dec.NOWHERE)])
    assert _proposal(rep, uid) is None and not rep["cases"]
    assert "want list" in _unit(rep, uid)["bench"]["set_aside"][0]


# ── health ───────────────────────────────────────────────────────────────────────────────────────────────

def test_health_gives_the_fit_share_with_its_denominator_and_what_the_referee_can_see():
    h = _judge()["health"]
    measured = sum(1 for k in dec.KINDS for _ in range(h["by_kind"][k]["measured"]))
    assert h["measured"] == measured and h["units"] == sum(b["units"] for b in h["by_kind"].values())
    assert h["fit_share"] == round(h["fits"] / h["measured"], 4)
    assert h["seen_share"] == round(h["measured"] / h["units"], 4)


def test_the_trend_is_read_against_the_last_round():
    h = _judge(previous={"fit_share": 0.5, "seen_share": 0.9})["health"]
    assert h["trend"]["fit_share"] == round(h["fit_share"] - 0.5, 4)
    assert h["trend"]["seen_share"] == round(h["seen_share"] - 0.9, 4)
    assert _judge()["health"]["trend"] == {"fit_share": None, "seen_share": None}


def test_a_face_with_one_labelled_question_is_a_thin_referee():
    rows = ROWS + [{"text": "faith", "faces": ["face_b"]}]
    assert _judge()["health"]["thin_referee"] == ["face_b"]
    assert _judge(rows=rows)["health"]["thin_referee"] == []


# ── refusals ─────────────────────────────────────────────────────────────────────────────────────────────

def test_no_questions_is_refused():
    with pytest.raises(dec.Refusal):
        _judge(rows=[])


def test_a_question_labelled_for_a_face_that_does_not_exist_is_refused():
    with pytest.raises(dec.Refusal):
        _judge(rows=ROWS + [{"text": "x", "faces": ["face_nobody"]}])


def test_a_battery_that_cannot_be_read_refuses_at_the_door(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    assert dec.main(["--battery", str(tmp_path / "missing.json")], now=NOW) == 2
    assert "REFUSING TO REPORT" in capsys.readouterr().out


def test_a_ballot_that_is_not_a_ruling_is_skipped_and_named(tmp_path):
    (tmp_path / "decomposer").mkdir()
    (tmp_path / "decomposer" / "ballots.jsonl").write_text("\n".join([
        json.dumps(_ballot("scope:face_a|pray", "p1", dec.FITS)),
        "not json",
        json.dumps({"unit": "scope:face_a|pray", "judge": "p2", "ruling": "delete it", "at": NOW}),
        json.dumps({"unit": "scope:face_a|pray", "judge": "p2", "ruling": dec.ELSEWHERE, "at": NOW}),
    ]) + "\n", encoding="utf-8")
    ballots, problems = dec.read_ballots(tmp_path)
    assert len(ballots) == 1 and len(problems) == 3


# ── the line the hive keeps ──────────────────────────────────────────────────────────────────────────────

def test_the_summary_leads_with_the_fit_and_its_denominator_and_fits_the_hives_log():
    rep = _judge()
    line = dec.summary(rep)
    h = rep["health"]
    assert line.startswith(f"fit {h['fits']}/{h['measured']} ")
    big = json.loads(json.dumps(rep))
    big["health"].update(units=9_999_999, measured=9_999_999, fits=9_999_999)
    big["proposals"] = [{}] * 99_999
    big["proposal_status"] = {"ready for the owner's yes": 99_999}
    assert len(dec.summary(big)) <= dec.SUMMARY_WIDTH


def test_unknown_is_said_not_to_be_a_reason_to_cut(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    assert dec.main([], now=NOW) == 0
    out = capsys.readouterr().out
    assert "never a reason to cut" in out and "it proposes and never cuts" in out
    assert out.strip().splitlines()[-1].strip().startswith("fit "), "the summary is the last line"


# ── read-only ────────────────────────────────────────────────────────────────────────────────────────────

def _sentinels(tmp_path):
    face, word = next((fid, f["scope"][0]) for fid, f in faces.faces().items() if f["scope"])
    files = {
        "cards.jsonl": '{"id": "c1", "title": "kept"}\n',
        "wants.jsonl": json.dumps({"ev": "open", "id": "want_s", "kind": "missing", "query": "how to bake bread",
                                   "at": 1_700_000_000, "plane": "human"}) + "\n",
        "stigmergy.json": '{"trails": {"c1": 3.0}}',
        "ledger.jsonl": '{"seq": 1}\n',
        "activity.jsonl": '{"event": "ask"}\n',
        "village.json": json.dumps({"at": NOW - 60, "faces": [{"id": face, "shelves": {}, "paths": {}}]}),
        "decomposer/bench.json": json.dumps({"judges": [{"id": "p1", "kind": "person"}]}),
        "decomposer/ballots.jsonl": json.dumps(_ballot(f"scope:{face}|{word}", "p1", dec.FITS)) + "\n",
        "ticket/mask.json": json.dumps({"version": 1, "masked": {"scope": [f"{face}|{word}"]}}),
        "cas/ab12": "sealed",
    }
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    return _now(tmp_path), f"scope:{face}|{word}"


def _now(tmp_path):
    return {p.relative_to(tmp_path).as_posix(): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}


def test_a_round_without_record_writes_nothing_at_all(monkeypatch, tmp_path):
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    before, _uid = _sentinels(tmp_path)
    assert dec.main([], now=NOW) == 0
    assert _now(tmp_path) == before


def test_a_recorded_round_adds_its_report_and_one_chained_line_and_touches_nothing_else(monkeypatch, tmp_path):
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    before, uid = _sentinels(tmp_path)
    assert dec.main(["--record"], now=NOW) == 0
    after = _now(tmp_path)
    assert {k: after[k] for k in before} == before, "something the round did not own was changed"
    assert set(after) - set(before) == {"decomposer.json", "decomposer_history.jsonl"}
    rep = json.loads(after["decomposer.json"].decode("utf-8"))
    assert rep["inputs"]["wants_live"] == 1 and rep["inputs"]["bench"]["ballots"] == 1
    assert _unit(rep, uid)["masked"] is True, "the ticket in force was read from this round's data"
    assert dec.main(["--record"], now=NOW + 60) == 0
    lines = (tmp_path / "decomposer_history.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2 and json.loads(lines[1])["prev"] == json.loads(lines[0])["hash"]
    assert dec.history(tmp_path).verify_chain()


def test_a_history_someone_changed_is_refused_and_nothing_is_written(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    _sentinels(tmp_path)
    assert dec.main(["--record"], now=NOW) == 0 and dec.main(["--record"], now=NOW + 60) == 0
    hist = tmp_path / "decomposer_history.jsonl"
    lines = hist.read_text(encoding="utf-8").splitlines()
    first = json.loads(lines[0])
    first["body"]["fits"] += 1
    hist.write_text("\n".join([json.dumps(first, sort_keys=True)] + lines[1:]) + "\n", encoding="utf-8")
    before = _now(tmp_path)
    capsys.readouterr()
    assert dec.main(["--record"], now=NOW + 120) == 2
    assert "REFUSING TO RECORD" in capsys.readouterr().out
    assert _now(tmp_path) == before, "a refused record writes nothing, the report included"


def test_the_environment_is_left_as_it_was_found(monkeypatch, tmp_path):
    monkeypatch.delenv("CONCORDANCE_DATA_DIR", raising=False)
    monkeypatch.setattr(dec, "_data_dir", lambda: tmp_path)
    assert dec.main([], now=NOW) == 0
    assert "CONCORDANCE_DATA_DIR" not in os.environ


def test_the_round_runs_no_search(monkeypatch, tmp_path):
    from concordance import corpus

    def no(*_a, **_k):
        raise AssertionError("the decomposer searched the keeping")
    monkeypatch.setattr(corpus, "search", no)
    monkeypatch.setattr(corpus, "stats", no)
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    assert dec.main([], now=NOW) == 0


def test_the_tool_imports_nothing_that_can_write_or_search_the_keeping():
    tree = ast.parse((ROOT / "tools" / "decomposer.py").read_text(encoding="utf-8"))
    from_concordance, from_elsewhere = set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root == "concordance":
                from_concordance |= {a.name for a in node.names} if node.module == "concordance" else {node.module}
            elif node.module == "conductor.reference":
                from_elsewhere |= {a.name for a in node.names}
        if isinstance(node, ast.Import):
            from_concordance |= {a.name for a in node.names if a.name.split(".")[0] == "concordance"}
    assert from_concordance == {"ticket", "faces", "wants", "ask"}, from_concordance
    assert from_elsewhere == {"Ledger", "Verdict"}, "the referee's verdicts and record are the Conductor's"
    called = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    assert not called & {"open_want", "add_option", "close_want", "drop_want", "save", "add_card", "add_to_default",
                         "deposit", "seal", "mint", "search", "stats", "_append", "apply"}


def test_the_report_is_not_part_of_what_a_node_replicates():
    from concordance import replicate
    assert not replicate.allowed("decomposer.json") and not replicate.allowed("decomposer_history.jsonl")


# ── the step in the hive ─────────────────────────────────────────────────────────────────────────────────

def _hive():
    from tools import hive_cycle
    return hive_cycle


def test_the_hive_judges_fit_as_a_step_of_refinement_right_after_the_village():
    hc = _hive()
    step = next(s for s in hc.STEPS if s["key"] == "decompose")
    assert step["part"] == "REFINE" and step["estimate"] == 0.0, "deterministic: it costs nothing and always runs"
    assert step["argv"][1:] == ["tools/decomposer.py"]
    assert step["apply_argv"][1:] == ["tools/decomposer.py", "--record"]
    keys = [s["key"] for s in hc.STEPS]
    assert keys.index("decompose") == keys.index("village") + 1


def test_the_hive_keeps_the_round_only_when_it_applies(monkeypatch):
    hc = _hive()
    seen = []

    class _Proc:
        returncode = 0
        stdout = "  fit 89/89 of what the referee sees\n"
        stderr = ""

    monkeypatch.setattr(hc.subprocess, "run", lambda argv, **kw: seen.append(argv) or _Proc())
    step = next(s for s in hc.STEPS if s["key"] == "decompose")
    assert hc.run_step(step, apply_it=True)["status"] == "ok" and seen[-1][-1] == "--record"
    seen.clear()
    assert hc.run_step(step, apply_it=False)["status"] == "planned" and seen == []


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
