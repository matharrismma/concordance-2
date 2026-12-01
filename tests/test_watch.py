"""The watchman has teeth — every check FAILS when its invariant does.

A watchman nobody has seen bark is decoration. Each check here exists for a defect that actually
happened on 2026-08-01, and each is fed a broken world to prove it notices.

The first version of `the agent plane withholds` PASSED VACUOUSLY — it searched a nonsense term,
got `nothing_found` as it always would, never reached the branch that tests withholding, and
reported ok. That is the same fault as an assay reporting a verdict over one probe of a thousand,
committed by the instrument built to catch it. Hence this file: a green check is worth nothing
until it has been seen red.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import pytest  # noqa: E402

_spec = importlib.util.spec_from_file_location("watch", ROOT / "tools" / "watch.py")
watch = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(watch)

HOST = "https://example.invalid"


def _answers(payload, code=200, size=100):
    return lambda h, p, timeout=60: (code, payload, size)


def test_a_climbing_handle_count_is_broken(monkeypatch):
    monkeypatch.setattr(watch, "_get", _answers({"shards": {"open": 900, "peak": 950}}))
    assert watch.check_handles_are_not_accumulating(HOST)["state"] == watch.BROKEN


def test_health_that_stops_reporting_handles_is_broken(monkeypatch):
    """The leak was invisible for days precisely because nothing counted it."""
    monkeypatch.setattr(watch, "_get", _answers({"ok": True}))
    r = watch.check_handles_are_not_accumulating(HOST)
    assert r["state"] == watch.BROKEN and "invisible" in r["detail"]


def test_a_quiet_handle_count_holds(monkeypatch):
    monkeypatch.setattr(watch, "_get", _answers({"shards": {"open": 2, "peak": 9}}))
    assert watch.check_handles_are_not_accumulating(HOST)["state"] == watch.HOLDS


# 2026-12-01, the first hour narrowhighway.org was walked again: "handles are not accumulating"
# read BROKEN there. The door is the witness app, in front of the engine since the V3 split; it
# holds no shards and its /health reports none. These are the two bodies as the doors serve them.
ENGINE_HEALTH = {"ok": True, "version": "2.0.0a0", "surface": "secular",
                 "shards": {"open": 6, "peak": 18, "opened_total": 810}}
APP_HEALTH = {"ok": True, "surface": "witness", "commit": "0" * 40,
              "doors": ["/verify", "/ask", "/search"]}
APP_DOOR, ENGINE_DOOR = "https://app.example.invalid", "https://engine.example.invalid"


def _two_doors(monkeypatch, engine_body):
    seen = []

    def _g(host, path, timeout=60):
        seen.append((host, path))
        return 200, (APP_HEALTH if host == APP_DOOR else engine_body), 9
    monkeypatch.setattr(watch, "_get", _g)
    monkeypatch.setattr(watch, "DOORS", (ENGINE_DOOR, APP_DOOR))
    return seen


def test_an_app_in_front_of_the_engine_cannot_be_read_for_handles_and_is_not_a_pass(monkeypatch):
    seen = _two_doors(monkeypatch, ENGINE_HEALTH)
    r = watch.check_handles_are_not_accumulating(APP_DOOR)
    assert r["state"] == watch.CANNOT, "no shards to count is neither the defect nor a pass"
    assert ENGINE_DOOR in r["detail"] and "open 6" in r["detail"], "it must say where the count is"
    assert (ENGINE_DOOR, "/health") in seen, "it read the engine's door, it did not assume it"


def test_an_app_in_front_is_broken_when_no_door_counts_the_handles(monkeypatch):
    """What keeps the third state from becoming a hiding place. If the engine's own door stops
    reporting, the app's door may not shrug: nothing is counting the handles any more."""
    _two_doors(monkeypatch, {"ok": True, "version": "2.0.0a0", "surface": "secular"})
    r = watch.check_handles_are_not_accumulating(APP_DOOR)
    assert r["state"] == watch.BROKEN and "invisible" in r["detail"]
    # and the engine's own door says so for itself, as it always did
    assert watch.check_handles_are_not_accumulating(ENGINE_DOOR)["state"] == watch.BROKEN


def test_an_app_alone_with_no_engine_door_known_is_broken(monkeypatch):
    monkeypatch.setattr(watch, "_get", _answers(APP_HEALTH))
    monkeypatch.setattr(watch, "DOORS", (APP_DOOR,))
    assert watch.check_handles_are_not_accumulating(APP_DOOR)["state"] == watch.BROKEN


def test_an_engine_that_lists_doors_but_drops_its_count_is_still_broken(monkeypatch):
    """The app is told by BOTH marks — it lists `doors` and carries no engine `version`. An engine
    whose /health grew a `doors` list and lost its shards is the 2026-08-01 defect, not an app."""
    body = dict(ENGINE_HEALTH, doors=["/verify"])
    del body["shards"]
    _two_doors(monkeypatch, ENGINE_HEALTH)
    monkeypatch.setattr(watch, "_get", _answers(body))
    r = watch.check_handles_are_not_accumulating(ENGINE_DOOR)
    assert r["state"] == watch.BROKEN and "no longer reports" in r["detail"]


def test_a_run_over_the_engine_and_the_app_in_front_of_it_does_not_fail(monkeypatch, tmp_path):
    """The whole run, as the timer makes it: the engine's door holds, the app's door could not be
    read for handles, and a check that could not run never fails the unit."""
    _two_doors(monkeypatch, ENGINE_HEALTH)
    monkeypatch.setattr(watch, "CHECKS", [watch.check_handles_are_not_accumulating])
    a, b = tmp_path / "watch.json", tmp_path / "watch_org.json"
    rc = watch.main(["--host", ENGINE_DOOR, "--json", str(a), "--host", APP_DOOR, "--json", str(b)])
    assert rc == 0
    assert json.loads(a.read_text(encoding="utf-8"))["counts"] == {
        watch.HOLDS: 1, watch.BROKEN: 0, watch.CANNOT: 0}
    assert json.loads(b.read_text(encoding="utf-8"))["counts"] == {
        watch.HOLDS: 0, watch.BROKEN: 0, watch.CANNOT: 1}


def test_the_closing_line_never_calls_an_unread_check_a_hold(monkeypatch, capsys):
    """Three states, never two — in the closing line as well. On 2026-12-01 the first run with a
    check that could not be read ended "...org holds", over a door where one of ten had not been
    read. That line is the last a reader sees and the one the hive copies into its own log."""
    _two_doors(monkeypatch, ENGINE_HEALTH)
    monkeypatch.setattr(watch, "CHECKS", [watch.check_handles_are_not_accumulating])
    assert watch.main(["--host", ENGINE_DOOR, "--host", APP_DOOR]) == 0
    closing = [ln for ln in capsys.readouterr().out.splitlines() if ln.strip()][-1]
    assert APP_DOOR in closing and ENGINE_DOOR in closing
    assert "holds" not in closing, closing
    assert closing.count("nothing broken") == 2


def test_junk_returned_for_a_nonsense_question_is_broken(monkeypatch):
    monkeypatch.setattr(watch, "_get",
                        _answers({"count": 3, "results": [{"title": "Meditations 8.51"}]}))
    r = watch.check_a_miss_stays_a_miss(HOST)
    assert r["state"] == watch.BROKEN and "junk" in r["detail"]


def test_a_silent_cap_is_broken(monkeypatch):
    monkeypatch.setattr(watch, "_get", _answers({"results": [{}] * 200}))
    r = watch.check_the_ceiling_is_announced(HOST)
    assert r["state"] == watch.BROKEN and "silently" in r["detail"]


def test_no_ceiling_at_all_is_broken(monkeypatch):
    monkeypatch.setattr(watch, "_get", _answers({"results": [{}] * 5000}))
    assert watch.check_the_ceiling_is_announced(HOST)["state"] == watch.BROKEN


def test_a_miss_that_never_reaches_the_slow_lane_is_broken(monkeypatch):
    monkeypatch.setattr(watch, "_get", _answers({"count": 0, "results": []}))
    r = watch.check_both_doors_expand(HOST)
    assert r["state"] == watch.BROKEN and "slow lane" in r["detail"]


def test_verify_not_holding_is_broken(monkeypatch):
    monkeypatch.setattr(watch, "_post", lambda h, p, pay, timeout=60: (200, {"verdict": "BROKEN"}, 9))
    assert watch.check_proving_still_works(HOST)["state"] == watch.BROKEN


def test_a_tool_advertising_a_key_is_broken(monkeypatch):
    monkeypatch.setattr(watch, "_post", lambda h, p, pay, timeout=60: (
        200, {"result": {"tools": [{"name": "bad", "inputSchema": {"private_key": {}}}]}}, 9))
    r = watch.check_no_tool_advertises_a_private_key(HOST)
    assert r["state"] == watch.BROKEN and "bad" in r["detail"]


def test_nothing_held_is_CANNOT_CHECK_not_a_pass(monkeypatch):
    """The vacuous pass this file exists to prevent."""
    monkeypatch.setattr(watch, "_get", _answers({"count": 0, "items": []}))
    r = watch.check_the_agent_plane_withholds(HOST)
    assert r["state"] == watch.CANNOT, "with nothing held there is nothing to prove — not a pass"
    assert "not a pass" in r["detail"]


def test_a_held_card_served_publicly_is_broken(monkeypatch):
    def _g(h, p, timeout=60):
        if p.startswith("/curate/queue"):
            return 200, {"count": 1, "items": [{"kind": "acquisition", "card_id": "card_pd_x"}]}, 9
        return 200, {"card": {"id": "card_pd_x", "lifecycle_stage": "public"}}, 9
    monkeypatch.setattr(watch, "_get", _g)
    r = watch.check_the_agent_plane_withholds(HOST)
    assert r["state"] == watch.BROKEN


def test_an_unreachable_review_desk_is_broken(monkeypatch):
    monkeypatch.setattr(watch, "_get", _answers(None, code=500))
    assert watch.check_the_review_desk_is_reachable(HOST)["state"] == watch.BROKEN


def test_the_run_refuses_to_report_when_a_check_crashes(monkeypatch):
    """A tidy table over a subset is worse than no table — it gets believed."""
    def _boom(host):
        raise RuntimeError("the check itself fell over")
    monkeypatch.setattr(watch, "CHECKS", [watch.check_the_front_door_answers, _boom])
    monkeypatch.setattr(watch, "_get", _answers({"version": "x", "surface": "secular"}))
    rep = watch.watch(HOST)
    assert rep["crashed"], "a crashed check must be recorded, never silently dropped"
    assert rep["ran"] < rep["planned"]


def test_every_check_names_the_defect_it_exists_for():
    """A watchman that says 'check 7 failed' teaches nothing at 3am."""
    for fn in watch.CHECKS:
        assert (fn.__doc__ or "").strip(), f"{fn.__name__} must say what it is guarding"


# ── one door's red never hides another's ────────────────────────────────────────────────────────
#
# 2026-11-30: the watchman had not walked narrowhighway.org since 2026-10-06, and nobody had asked
# it to stop. The timer's unit ran one command per door; systemd does not start a oneshot's next
# command after one fails; .com was red. In every month of the history file .org is short of .com
# by exactly .com's count of red hours (5, 184, 610, 718). The doors are now walked in ONE run.

DOOR_A, DOOR_B = "https://a.example.invalid", "https://b.example.invalid"


def _a_broken_and_a_sound_door(monkeypatch):
    """DOOR_A serves junk for the nonsense question; DOOR_B is sound. One check, so the count is plain."""
    def _g(host, path, timeout=60):
        if host == DOOR_A:
            return 200, {"count": 3, "results": [{"title": "Meditations 8.51"}]}, 9
        return 200, {"count": 0, "results": []}, 9
    monkeypatch.setattr(watch, "_get", _g)
    monkeypatch.setattr(watch, "CHECKS", [watch.check_a_miss_stays_a_miss])


def _record(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_a_broken_door_does_not_stop_the_next_doors_checks(monkeypatch, tmp_path):
    _a_broken_and_a_sound_door(monkeypatch)
    a, b = tmp_path / "watch.json", tmp_path / "watch_org.json"
    rc = watch.main(["--host", DOOR_A, "--json", str(a), "--host", DOOR_B, "--json", str(b)])
    assert rc == 1, "a broken door must still fail the run"
    assert _record(a)["counts"][watch.BROKEN] == 1
    rb = _record(b)                       # the door AFTER the broken one was walked, and recorded
    assert rb["host"] == DOOR_B and rb["ran"] == 1 and rb["counts"][watch.HOLDS] == 1
    history = [json.loads(x) for x in
               (tmp_path / "watch_history.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [h["host"] for h in history] == [DOOR_A, DOOR_B]
    assert history[0]["broken"] == ["a miss stays a miss"] and history[1]["broken"] == []


def test_the_broken_door_is_reported_whichever_place_it_holds(monkeypatch, tmp_path):
    """The worst result is the exit code: a sound door walked last must not report green over a
    broken one walked first, nor the other way about."""
    _a_broken_and_a_sound_door(monkeypatch)
    assert watch.main(["--host", DOOR_B, "--host", DOOR_A]) == 1
    assert watch.main(["--host", DOOR_A, "--host", DOOR_B]) == 1
    assert watch.main(["--host", DOOR_B, "--host", DOOR_B]) == 0


def test_a_door_whose_walk_falls_over_does_not_stop_the_next(monkeypatch, tmp_path):
    """Not a check raising (watch() already holds that) but the walk itself — a record that cannot
    be written, say. The next door is still walked, and the run still refuses to call itself clean."""
    _a_broken_and_a_sound_door(monkeypatch)
    real = watch.walk

    def _walk(host, record=""):
        if host == DOOR_A:
            raise OSError("the record could not be written")
        return real(host, record)
    monkeypatch.setattr(watch, "walk", _walk)
    b = tmp_path / "watch_org.json"
    rc = watch.main(["--host", DOOR_A, "--json", str(tmp_path / "watch.json"),
                     "--host", DOOR_B, "--json", str(b)])
    assert rc == 2, "a door that could not be reported is not a pass"
    assert _record(b)["host"] == DOOR_B


def test_with_no_door_named_every_door_is_walked(monkeypatch):
    """The hive calls the watchman bare (tools/hive_cycle.py); bare used to mean .com alone."""
    walked = []
    monkeypatch.setattr(watch, "walk", lambda host, record="": walked.append((host, record)) or 0)
    assert watch.main([]) == 0
    assert walked == [(d, "") for d in watch.DOORS]
    assert {"https://narrowhighway.com", "https://narrowhighway.org"} <= set(watch.DOORS)


def test_a_record_is_named_for_every_door_or_for_none(monkeypatch, tmp_path):
    """One --json for two doors would leave one door unrecorded, silently."""
    monkeypatch.setattr(watch, "walk", lambda host, record="": 0)
    with pytest.raises(SystemExit) as e:
        watch.main(["--host", DOOR_A, "--host", DOOR_B, "--json", str(tmp_path / "one.json")])
    assert e.value.code == 2


def _unit_commands() -> list:
    """The unit's ExecStart commands, each with its continuation lines joined."""
    text = (ROOT / "deploy" / "nh-watch.service").read_text(encoding="utf-8").replace("\r\n", "\n")
    lines = [ln for ln in text.replace("\\\n", " ").split("\n") if not ln.lstrip().startswith("#")]
    return [ln.split("=", 1)[1] for ln in lines if ln.startswith("ExecStart=")]


def test_the_timers_unit_walks_every_door_in_one_command():
    """THE DEFECT ITSELF. Two ExecStart lines in a oneshot unit are a chain: the second runs only
    if the first exits 0. A second one here would bring the blindness straight back."""
    commands = _unit_commands()
    assert len(commands) == 1, f"{len(commands)} ExecStart lines: a failed one skips the rest"
    words = commands[0].split()
    assert "tools/watch.py" in words
    doors = [words[i + 1] for i, w in enumerate(words) if w == "--host"]
    assert doors == list(watch.DOORS), "the timer must walk every door the watchman knows"
    records = [words[i + 1] for i, w in enumerate(words) if w == "--json"]
    assert len(records) == len(doors) and len(set(records)) == len(records), "one record per door"
    assert [r.rsplit("/", 1)[-1] for r in records] == ["watch.json", "watch_org.json"]


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
