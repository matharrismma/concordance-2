"""The village round is a map, and it marks nothing it walks over.

Matt, 2026-12-01: "look at hive and village. How do we integrate the two?" — and, to the proposal that
the first joint be a read-only round in the hive: "Yes, build it." tools/village_round.py walks the
village's own given questions through the faces and writes down which face's shelves came up short.

Two things here matter more than the arithmetic.

IT IS READ-ONLY, AND THE TESTS SAY HOW. The want list takes an explicit human ask and nothing else; a
worker that filed a want for a battery would be a machine speaking for a person. A search lays trail when
stigmergy is on, and the hive hands its workers the box's switches, ON. So: no module that can write the
keeping is imported, the trail is off before the first question is asked, and a run over a directory of
sentinels leaves every one of them byte for byte and adds only its own report.

IT DOES NOT GRADE AN ANSWER, AND IT SAYS SO. "own" means a card came back from the face's shelves. On
2026-11-23 the faces routed right three times in three and said the wrong thing each time; a count of
returned cards cannot see that. The caveat is printed with the table, and a test holds it there.
"""
from __future__ import annotations

import ast
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import pytest  # noqa: E402

from concordance import faces, physiology, stigmergy  # noqa: E402

_spec = importlib.util.spec_from_file_location("village_round", ROOT / "tools" / "village_round.py")
vr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(vr)

REG = faces.faces()
COUNSEL, BUILDER, SHEPHERD = "face_counsel", "face_builder", "face_shepherd"
SHELVES_OF = {frozenset(f["shelves"]): fid for fid, f in REG.items()}
assert len(SHELVES_OF) == len(REG), "two faces share one shelf set; the fixture search could not tell them apart"

NEVER_A_CRY = lambda _t: False  # noqa: E731


def _card(cid: str, shelf: str = "law", via: str = "") -> dict:
    c = {"id": cid, "title": f"card {cid}", "shelf": shelf, "body": "a body", "lifecycle_stage": "public"}
    if via:
        c["via"] = via
    return c


def _search(own=None, whole=None, seen=None):
    """A search that answers from two tables: what each face's OWN shelves hold, and the whole keeping."""
    own, whole = own or {}, whole or []

    def search(q, shelves=None, limit=6):
        if seen is not None:
            seen.append((q, None if shelves is None else frozenset(shelves)))
        if shelves is None:
            return list(whole)[:limit]
        return list(own.get(SHELVES_OF.get(frozenset(shelves)), []))[:limit]
    return search


# ── how one gathering is named ───────────────────────────────────────────────────────────────────

def test_a_card_from_its_own_shelves_is_own():
    assert vr.gather(COUNSEL, "a lease", _search(own={COUNSEL: [_card("a")]}), NEVER_A_CRY) == vr.OWN


def test_cards_reached_only_by_meaning_are_not_called_own():
    """The supplement appends what shares meaning, not words. A shelf that answered ONLY that way did
    not hold the question's words, and the ledger keeps the difference."""
    only_meaning = _search(own={COUNSEL: [_card("a", via="meaning"), _card("b", via="meaning")]})
    assert vr.gather(COUNSEL, "a lease", only_meaning, NEVER_A_CRY) == vr.MEANING
    mixed = _search(own={COUNSEL: [_card("a"), _card("b", via="meaning")]})
    assert vr.gather(COUNSEL, "a lease", mixed, NEVER_A_CRY) == vr.OWN


def test_empty_shelves_and_a_full_keeping_is_a_fall_back():
    assert vr.gather(COUNSEL, "a lease", _search(whole=[_card("w", "gutenberg")]), NEVER_A_CRY) == vr.FELL_BACK


def test_nothing_anywhere_is_nothing():
    assert vr.gather(COUNSEL, "a lease", _search(), NEVER_A_CRY) == vr.NOTHING


def test_a_cry_is_handed_on_and_the_face_never_gathers():
    seen = []
    out = vr.gather(COUNSEL, "a cry", _search(own={COUNSEL: [_card("a")]}, seen=seen), lambda _t: True)
    assert out == vr.CRISIS and seen == [], "a cry outranks the servant: no search may be made for it"


def test_the_gathering_is_the_faces_own_called_not_copied(monkeypatch):
    """The rule "own shelves first, then the whole keeping" lives in faces.compose. If the round restated
    it, the two would drift the first time one changed (the crisis gate taught that: CALLED, not copied)."""
    real, calls = faces.compose, []

    def spy(face_id, text, config=None, **kw):
        calls.append((face_id, text, sorted(kw)))
        assert kw["discern_fn"]("x") is None and kw["faculty_fn"]({}, "x") is None, "stood down, not run"
        return real(face_id, text, config, **kw)
    monkeypatch.setattr(faces, "compose", spy)
    seen = []
    assert vr.gather(COUNSEL, "a lease", _search(whole=[_card("w")], seen=seen), NEVER_A_CRY) == vr.FELL_BACK
    assert [c[:2] for c in calls] == [(COUNSEL, "a lease")]
    assert seen == [("a lease", frozenset(REG[COUNSEL]["shelves"])), ("a lease", None)], (
        "the face's own shelves first, then the whole keeping — as compose asks, not as this test says")


def test_a_face_that_stops_gathering_the_way_the_round_reads_it_is_refused(monkeypatch):
    monkeypatch.setattr(faces, "compose", lambda *a, **k: {"kind": "served"})     # served, and searched nothing
    with pytest.raises(vr.Refusal):
        vr.gather(COUNSEL, "a lease", _search(), NEVER_A_CRY)


# ── card paths: walked by the face, counted here, and a dead one said out loud ──────────────────────────

CREEDS = "codex.creeds"
assert REG[SHEPHERD].get("paths") == [CREEDS], "the fixture below reads the Shepherd's one path"


def _path_search(seen=None):
    """A search that returns a creed only when the walked cards ride it — as the library's own does."""
    def search(q, shelves=None, limit=6, also=None):
        if seen is not None:
            seen.append(also)
        hits = [_card("comm", "commentary")]
        return ([_card("creed_nicene", "codex")] + hits) if also and "creed_nicene" in also else hits
    return search


TITLES = {"creed_nicene": "The Nicene Creed", "creed_apostles": "The Apostles' Creed"}


def test_the_walk_is_handed_to_the_face_and_the_card_the_question_names_rides_its_search():
    seen = []
    how, by_path = vr.gathering(SHEPHERD, "what does the nicene creed say", _path_search(seen), NEVER_A_CRY,
                                walk_fn=lambda p: ["creed_nicene", "creed_apostles"], title_fn=TITLES.get)
    assert (how, by_path) == (vr.OWN, 1)
    assert seen == [frozenset({"creed_nicene"})]                 # the one it names, not the box


def test_a_question_that_names_no_card_on_the_path_gathers_none_by_it():
    seen = []
    how, by_path = vr.gathering(SHEPHERD, "how do i forgive", _path_search(seen), NEVER_A_CRY,
                                walk_fn=lambda p: ["creed_nicene", "creed_apostles"], title_fn=TITLES.get)
    assert (how, by_path) == (vr.OWN, 0) and seen == [None]


def test_without_a_walk_the_face_is_searched_as_it_always_was():
    """A search written before paths existed takes no `also`; with no walk handed in it is never given one."""
    assert vr.gathering(SHEPHERD, "what does the nicene creed say", _search(own={SHEPHERD: [_card("a")]}),
                        NEVER_A_CRY) == (vr.OWN, 0)


def _shepherd_round(walk_fn):
    rows = [{"text": "what does the nicene creed say", "faces": [SHEPHERD]},
            {"text": "how do i forgive", "faces": [SHEPHERD]}]
    return vr.walk(rows, REG, BY_SHELF, _path_search(), NEVER_A_CRY, walk_fn=walk_fn, title_fn=TITLES.get)


def test_the_ledger_says_what_each_path_holds_and_how_often_it_gave():
    rep = _shepherd_round(lambda p: ["creed_nicene", "creed_apostles"])
    line = _line(rep, SHEPHERD)
    assert line["paths"] == {CREEDS: 2} and line["dead_paths"] == []
    assert line["by_path"] == 1 and line["asked"] == 2          # one of the two questions names a card on the path
    assert rep["dead_paths"] == []


def test_a_path_that_holds_no_card_is_a_dead_path_and_is_said(capsys):
    """The eight shelf names rotted in silence for a month. A path can rot the same way; this is what says so."""
    rep = _shepherd_round(lambda p: [])
    assert _line(rep, SHEPHERD)["dead_paths"] == [CREEDS] and CREEDS in rep["dead_paths"]
    assert rep["dead_paths"] == sorted(p for f in REG.values() for p in (f.get("paths") or [])), (
        "this walk finds nothing on any path, so every path a face names is dead — and every one is listed")
    assert _line(rep, SHEPHERD)["by_path"] == 0
    vr.show(rep)
    out = capsys.readouterr().out
    assert "card path(s) the faces use hold no card: " + ", ".join(rep["dead_paths"]) in out


def test_a_path_nobody_walked_is_unread_not_dead():
    """Three states: a path with no walk handed in is NOT reported as empty."""
    rep = _shepherd_round(None)
    assert _line(rep, SHEPHERD)["paths"] == {CREEDS: None} and rep["dead_paths"] == []

    def broken(p):
        raise RuntimeError("no tree")
    rep = _shepherd_round(broken)
    assert _line(rep, SHEPHERD)["paths"] == {CREEDS: None} and rep["dead_paths"] == []


def test_the_history_line_carries_the_dead_paths(tmp_path):
    rep = _shepherd_round(lambda p: [])
    vr.record(rep, tmp_path)
    last = json.loads((tmp_path / "village_history.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert CREEDS in last["dead_paths"] and last["dead_paths"] == rep["dead_paths"]


# ── the ledger ───────────────────────────────────────────────────────────────────────────────────

ROWS = [
    {"text": "is this contract binding under the law", "faces": [COUNSEL]},         # own
    {"text": "my landlord and the lease, my legal rights", "faces": [COUNSEL]},     # fell back
    {"text": "how do I frame a wall and pour a foundation", "faces": [BUILDER]},    # nothing
    {"text": "is it a sin to doubt, and how do I pray", "faces": [SHEPHERD]},       # a cry, in this fixture
    {"text": "zzz qqq", "faces": [COUNSEL]},                                        # own; its scope never fires
]
BY_SHELF = {"law": 3, "construction": 2, "scripture": 40, "gutenberg": 900, "taxonomy": 5000}


def _walked():
    answers = {ROWS[0]["text"]: [_card("a")], ROWS[4]["text"]: [_card("z")]}

    def search(q, shelves=None, limit=6):
        if shelves is None:
            return [_card("w", "gutenberg")] if q == ROWS[1]["text"] else []
        return answers.get(q, []) if SHELVES_OF.get(frozenset(shelves)) == COUNSEL else []
    return vr.walk(ROWS, REG, BY_SHELF, search, crisis_fn=lambda t: t == ROWS[3]["text"])


def _line(rep, fid):
    return next(ln for ln in rep["faces"] if ln["id"] == fid)


def test_the_ledger_counts_each_face_by_what_it_was_asked():
    rep = _walked()
    c, b, s = _line(rep, COUNSEL), _line(rep, BUILDER), _line(rep, SHEPHERD)
    assert (c["asked"], c[vr.OWN], c[vr.FELL_BACK], c[vr.NOTHING], c[vr.CRISIS]) == (3, 2, 1, 0, 0)
    assert (b["asked"], b[vr.NOTHING]) == (1, 1) and (s["asked"], s[vr.CRISIS]) == (1, 1)
    assert c["cards"] == 3 and c["shelves"] == {"document_validation": 0, "law": 3}
    assert c["dead_shelf_names"] == ["document_validation"]
    assert rep["questions"] == 5 and rep["asked"] == 5
    assert sum(rep["totals"].values()) == rep["asked"], "every asking lands in exactly one outcome"
    assert rep["keeping"] == {"cards": 5945, "shelves": 5}


def test_seated_is_whether_the_scope_fired_at_all_and_led_is_whether_it_would_lead():
    rep = _walked()
    c = _line(rep, COUNSEL)
    assert c["seated"] == 2 and c["led"] == 2, "the nonsense row fired no scope word of the Counsel's"
    assert rep["walked"][4]["top_tier"] == [], "nothing fits: no face is in a tier of zero"
    # "law" is a word of the Theorist's scope too: a tie at the top, and both are listed, sorted
    assert COUNSEL in rep["walked"][0]["top_tier"] and rep["walked"][1]["top_tier"] == [COUNSEL]
    assert rep["walked"][0]["top_tier"] == sorted(rep["walked"][0]["top_tier"])


def test_the_hungriest_is_the_face_whose_own_shelves_met_the_smallest_share():
    rep = _walked()
    assert rep["hungriest"] == BUILDER, "1 of 1 unmet outranks the Counsel's 1 of 3"
    assert [ln["id"] for ln in rep["faces"]][:2] == [BUILDER, COUNSEL]
    assert _line(rep, BUILDER)["unfed_share"] == 1.0 and _line(rep, COUNSEL)["unfed_share"] == 0.3333


def test_a_face_that_never_gathered_is_unmeasured_never_fed_and_never_hungry():
    """THREE STATES. The Shepherd's one question went to the crisis gate; fifteen faces had none. To
    list them as fed would be a pass over nothing, and as hungry a slander."""
    rep = _walked()
    s = _line(rep, SHEPHERD)
    assert s["measured"] is False and s["unfed"] is None and s["unfed_share"] is None
    assert len(rep["unmeasured"]) == len(REG) - 2 and SHEPHERD in rep["unmeasured"]
    measured = [ln["measured"] for ln in rep["faces"]]
    assert measured == sorted(measured, reverse=True), "the unmeasured are listed after every measured face"
    assert rep["hungriest"] not in rep["unmeasured"]


def test_the_dead_shelf_names_come_from_the_decks_own_rule():
    """One rule for "a name no card carries", kept in tools/check_deck_coverage.py since 2026-09-24."""
    from check_deck_coverage import coverage
    rep = _walked()
    every = {s for f in REG.values() for s in f["shelves"]}
    assert rep["dead_shelf_names"] == coverage(BY_SHELF, every)["dead_deck_shelves"]
    assert "document_validation" in rep["dead_shelf_names"] and "law" not in rep["dead_shelf_names"]
    assert rep["shelves_no_face_names"] == {"shelves": 1, "cards": 5000}, "taxonomy; gutenberg is the Professor's"


# ── it refuses rather than print a tidy table ───────────────────────────────────────────────────

def test_no_questions_is_refused():
    with pytest.raises(vr.Refusal):
        vr.walk([], REG, BY_SHELF, _search(), NEVER_A_CRY)


def test_an_empty_keeping_is_refused():
    """On a clean clone every shelf is empty. Eighteen starving faces would be a confident lie."""
    with pytest.raises(vr.Refusal):
        vr.walk(ROWS, REG, {}, _search(), NEVER_A_CRY)
    with pytest.raises(vr.Refusal):
        vr.walk(ROWS, REG, {"law": 0}, _search(), NEVER_A_CRY)


def test_a_question_labelled_for_a_face_that_does_not_exist_is_refused():
    with pytest.raises(vr.Refusal) as e:
        vr.walk([{"text": "x", "faces": ["face_nobody"]}], REG, BY_SHELF, _search(), NEVER_A_CRY)
    assert "face_nobody" in str(e.value)


def test_the_given_questions_name_only_faces_that_exist():
    """The real battery, as tracked. The round would refuse on the box otherwise."""
    rows = vr.questions()
    assert len(rows) >= 30 and all(r["faces"] for r in rows)
    assert {f for r in rows for f in r["faces"]} <= set(REG)


# ── the line the hive keeps ──────────────────────────────────────────────────────────────────────

def test_the_summary_sums_to_what_was_asked_and_names_the_hungriest():
    rep = _walked()
    line = vr.summary(rep)
    assert line == "hungriest the Builder · 5 asked: own 2, meaning 0, fell back 1, nothing 1, crisis 1"


def test_the_summary_fits_the_hives_log_at_its_longest():
    """The hive cuts a worker's last line at 110 characters. The first draft ended with the hungriest
    face and lost its name there at three-digit counts ("...hungriest the Social Work"). The name leads
    now, and at twenty times today's battery the whole line still fits, counts and all."""
    longest = max((f["name"] for f in REG.values()), key=len)
    fid = next(k for k, f in REG.items() if f["name"] == longest)
    rep = {"asked": 9999, "totals": {o: 999 for o in vr.OUTCOMES}, "hungriest": fid,
           "faces": [{"id": fid, "name": longest}]}
    line = vr.summary(rep)
    assert line.startswith(f"hungriest {longest} · 9999 asked") and line.endswith("crisis 999")
    assert len("  " + line) <= 110
    nobody = dict(rep, hungriest=None)
    assert vr.summary(nobody).startswith("hungriest none · "), "a fed village says so; it does not name a face"


def test_the_caveat_is_printed_with_the_table(capsys):
    vr.show(_walked())
    out = capsys.readouterr().out
    assert "does NOT mean the card answers" in out and "nothing here grades an answer" in out
    assert "read-only: no want opened, nothing sealed, no trail laid" in out
    assert [ln for ln in out.splitlines() if ln.strip()][-1].strip() == vr.summary(_walked())


# ── read-only ────────────────────────────────────────────────────────────────────────────────────

def _fixture_live(monkeypatch, check=None):
    def live():
        def search(q, shelves=None, limit=6):
            if check:
                check()
            return [_card("a")] if shelves is not None else []
        return search, dict(BY_SHELF), (lambda path: [])
    monkeypatch.setattr(vr, "_live", live)


def test_the_trail_is_off_before_the_first_question_is_asked(monkeypatch, tmp_path):
    """The hive hands its workers the box's switches, and on the box they are ON."""
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("CONCORDANCE_STIGMERGY", "1")
    monkeypatch.setenv("CONCORDANCE_ALLOCATION", "1")
    assert stigmergy.enabled() and physiology.enabled(), "the premise: this process starts with both on"
    asked = []

    def check():
        asked.append((stigmergy.enabled(), physiology.enabled()))
    _fixture_live(monkeypatch, check)
    assert vr.main([]) == 0
    assert asked and set(asked) == {(False, False)}, "a search ran while the trail could still be laid"
    assert not (tmp_path / "stigmergy.json").exists()


SENTINELS = {
    "cards.jsonl": '{"id": "c1", "title": "kept"}\n',
    "wants.jsonl": '{"id": "want_1", "state": "open"}\n',
    "stigmergy.json": '{"trails": {"c1": 3.0}}',
    "ledger.jsonl": '{"seq": 1}\n',
    "activity.jsonl": '{"event": "ask"}\n',
}


def _seed(tmp_path):
    for name, text in SENTINELS.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    (tmp_path / "cas").mkdir()
    (tmp_path / "cas" / "ab12").write_text("sealed", encoding="utf-8")
    return {p.relative_to(tmp_path).as_posix(): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}


def _now(tmp_path):
    return {p.relative_to(tmp_path).as_posix(): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}


def test_a_walk_without_record_writes_nothing_at_all(monkeypatch, tmp_path):
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    before = _seed(tmp_path)
    _fixture_live(monkeypatch)
    assert vr.main([]) == 0
    assert _now(tmp_path) == before


def test_a_recorded_walk_adds_its_report_and_touches_nothing_else(monkeypatch, tmp_path):
    """The want list, the trail, the ledger, the seals and the cards, byte for byte."""
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    before = _seed(tmp_path)
    _fixture_live(monkeypatch)
    assert vr.main(["--record"]) == 0
    after = _now(tmp_path)
    assert {k: after[k] for k in before} == before, "something the round did not own was changed"
    assert set(after) - set(before) == {"village.json", "village_history.jsonl"}
    rep = json.loads(after["village.json"].decode("utf-8"))
    assert rep["asked"] == sum(rep["totals"].values()) and len(rep["faces"]) == len(REG)
    line = json.loads(after["village_history.jsonl"].decode("utf-8"))
    assert set(line) == {"at", "cards", "asked", "hungriest", "dead_shelf_names", "dead_paths", *vr.OUTCOMES}
    assert vr.main(["--record"]) == 0
    assert len((tmp_path / "village_history.jsonl").read_text(encoding="utf-8").splitlines()) == 2, (
        "one line a walk: the history is how drift is seen")


def test_the_report_is_not_part_of_what_a_node_replicates():
    from concordance import replicate
    assert not replicate.allowed("village.json") and not replicate.allowed("village_history.jsonl")


def test_the_tool_imports_nothing_that_can_write_the_keeping():
    """By construction: it can open no want, mint no card and seal nothing, because the modules that do
    are not in it. Only the faces and the read side of the corpus."""
    tree = ast.parse((ROOT / "tools" / "village_round.py").read_text(encoding="utf-8"))
    from_concordance = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "concordance":
            from_concordance |= {a.name for a in node.names} if node.module == "concordance" else {node.module}
        if isinstance(node, ast.Import):
            from_concordance |= {a.name for a in node.names if a.name.split(".")[0] == "concordance"}
    assert from_concordance == {"faces", "corpus"}, from_concordance
    called = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    assert not called & {"open_want", "add_card", "add_to_default", "close_want", "deposit", "seal", "mint"}


def test_a_round_that_falls_over_refuses_and_never_prints_a_table(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))

    def live():
        def search(q, shelves=None, limit=6):
            raise RuntimeError("the shard would not open")
        return search, dict(BY_SHELF), (lambda path: [])
    monkeypatch.setattr(vr, "_live", live)
    assert vr.main(["--record"]) == 2
    out = capsys.readouterr().out
    assert "REFUSING TO REPORT" in out and "RuntimeError" in out and "hungriest" not in out
    assert not (tmp_path / "village.json").exists(), "a round that did not finish leaves no report behind"


def test_an_empty_keeping_refuses_at_the_door(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(vr, "_live", lambda: (_search(), {}))
    assert vr.main([]) == 2 and "REFUSING TO REPORT" in capsys.readouterr().out


# ── the step in the hive ─────────────────────────────────────────────────────────────────────────

def _hive():
    from tools import hive_cycle
    return hive_cycle


def test_the_hive_walks_the_village_as_a_step_of_demand():
    hc = _hive()
    step = next(s for s in hc.STEPS if s["key"] == "village")
    assert step["part"] == "DEMAND" and step["estimate"] == 0.0, "deterministic: it costs nothing and always runs"
    assert step["argv"][1:] == ["tools/village_round.py"]
    assert step["apply_argv"][1:] == ["tools/village_round.py", "--record"]


def test_the_village_is_walked_last_so_nothing_is_behind_it_to_lose():
    """The hive's steps run cheapest-and-safest first, so a cycle that dies has done the rest. This step
    was placed second, beside the want list, and walked on the box the same day (2026-12-01): warm, about
    1 G; meeting a stale load cache, 2.8 G under a 3 G ceiling whose breach stops the whole run. Second,
    that would have cost the day's connections, theory map and growth. Last, it can cost only itself.

    ONE STEP STANDS BEHIND IT SINCE 2026-12-12, and the reason above is why that one may: `decompose` loads no
    keeping and runs no search (tests/test_decomposer.py), and it judges from the report this step writes. Lost
    with the village, it loses only a round that would have read a stale walk. The village stays the last step
    that loads the library, and nothing else may follow it."""
    hc = _hive()
    keys = [s["key"] for s in hc.STEPS]
    assert keys[-2:] == ["village", "decompose"], f"only the decomposer may follow the village: {keys}"
    assert keys.count("village") == 1 and keys.index("shepherd") < keys.index("village")
    assert set(keys[:-2]) == {"watch", "shepherd", "connections", "theorymap", "grow"}, (
        "the five that were there keep their places ahead of it")
    assert keys[:-2] == ["watch", "shepherd", "connections", "theorymap", "grow"]


def test_every_hive_step_runs_a_tool_that_is_in_the_repo():
    for step in _hive().STEPS:
        for form in ("argv", "apply_argv"):
            if form in step:
                assert (ROOT / step[form][1]).is_file(), f"{step['key']}: {step[form][1]} is not here"


def test_the_hive_keeps_the_report_only_when_it_applies(monkeypatch):
    hc = _hive()
    seen = []

    class _Proc:
        returncode = 0
        stdout = "  48 asked · own 30 · hungriest the Counsel\n"
        stderr = ""

    monkeypatch.setattr(hc.subprocess, "run", lambda argv, **kw: seen.append(argv) or _Proc())
    step = next(s for s in hc.STEPS if s["key"] == "village")
    assert hc.run_step(step, apply_it=True)["status"] == "ok" and seen[-1][-1] == "--record"
    seen.clear()
    assert hc.run_step(step, apply_it=False)["status"] == "planned" and seen == []


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
