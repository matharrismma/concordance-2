"""THE CALL RECORD (2026-11-30, Matt: "Yes. MCP door.") — every tools/call on the MCP door leaves ONE line in the
activity log, and nothing in it is anything the caller wrote.

Proves: a check that holds is recorded with its verdict, form and domains; a claim nothing could check says WHY
(the gap) and never WHAT; every ending (ok, business_error, tool_error, invalid, refused) is recorded once; the
streaming HTTP door the box serves writes it too; a failure to record never costs the caller the answer; and a
sentinel placed in every argument a caller controls never reaches the log. Runnable with `pytest`.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from concordance import telemetry  # noqa: E402
from concordance.config import EngineConfig  # noqa: E402
from concordance.derivation import _MATH_MODES  # noqa: E402
from concordance.mcp import handle, server  # noqa: E402
from concordance.verifiers import VERIFIERS, WITNESS_VERIFIERS  # noqa: E402

SEC = EngineConfig("secular")
SENTINEL = "zq-sentinel-7c1e"          # a caller's words; the log must never hold them
KNOWN_DOMAINS = set(VERIFIERS) | set(WITNESS_VERIFIERS)


@pytest.fixture
def log(tmp_path, monkeypatch):
    """The activity log, moved to a temp file for this test only (the engine's data dir is left alone)."""
    path = tmp_path / "activity.jsonl"
    monkeypatch.setattr(telemetry, "_path", lambda: path)
    return path


def events(path: Path, action: str = "mcp_call") -> list:
    if not path.exists():
        return []
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [r for r in rows if r.get("action") == action]


def call(name, arguments=None, profile=None, rid=1):
    return handle({"jsonrpc": "2.0", "id": rid, "method": "tools/call",
                   "params": {"name": name, "arguments": arguments if arguments is not None else {}}},
                  SEC, profile=profile)


def payload(resp) -> dict:
    return json.loads(resp["result"]["content"][0]["text"])


# ── what one check leaves ────────────────────────────────────────────────────────────────────────────────────────
def test_a_check_that_holds_leaves_one_line_with_its_verdict_and_domain(log):
    resp = call("verify", {"claim": "$32 an hour, which is $66,560 per year", "seal": False})
    assert payload(resp)["verdict"] == "HOLDS"
    [rec] = events(log)
    assert rec["tool"] == "verify" and rec["outcome"] == "ok" and rec["profile"] == "full"
    assert rec["verdict"] == "HOLDS" and rec["form"] == "plain" and rec["sealed"] is False
    assert rec["domains"] and set(rec["domains"]) <= KNOWN_DOMAINS
    assert rec["claims_found"] >= 1 and rec["held"] >= 1 and "gap" not in rec
    assert isinstance(rec["ms"], int) and rec["ms"] >= 0
    assert "66,560" not in log.read_text(encoding="utf-8")            # the numbers checked are the caller's


def test_a_claim_nothing_could_check_says_why_and_never_what(log):
    resp = call("verify", {"claim": f"the {SENTINEL} is a kind of cheese", "seal": False})
    assert payload(resp)["verdict"] == "INCOMPLETE"
    [rec] = events(log)
    assert rec["verdict"] == "INCOMPLETE" and rec["gap"] in server.GAP_REASONS
    assert rec["gap"] not in ("airlock", "no_verifier")                 # a plain claim's gap is about the words
    assert rec["sealed"] is False and "domains" not in rec
    assert SENTINEL not in log.read_text(encoding="utf-8")


def test_the_math_form_records_its_mode(log):
    resp = call("verify", {"mode": "equality", "seal": False,
                           "params": {"expr_a": "x + x", "expr_b": "2*x", "variables": ["x"]}})
    assert payload(resp)["verdict"] == "HOLDS"
    [rec] = events(log)
    assert rec["form"] == "math" and rec["mode"] == "equality" and rec["verdict"] == "HOLDS"
    assert rec["domains"] == ["mathematics"]


# ── every ending, once ────────────────────────────────────────────────────────────────────────────────────────────
def test_an_unknown_tool_is_invalid_and_its_name_is_not_kept(log):
    resp = call(f"steal_{SENTINEL}")
    assert resp["error"]["code"] == -32602
    [rec] = events(log)
    assert rec["tool"] == "(unknown)" and rec["outcome"] == "invalid"
    assert SENTINEL not in log.read_text(encoding="utf-8")


def test_a_call_across_planes_is_refused_and_recorded(log):
    assert "verify" not in server.PROFILES["library"]["tools"]          # the premise
    resp = call("verify", {"claim": "2 + 2 = 4"}, profile="library")
    assert "not in the mounted profile" in resp["error"]["message"]
    [rec] = events(log)
    assert rec == {**rec, "tool": "verify", "profile": "library", "outcome": "refused"}
    assert "verdict" not in rec                                          # no tool ran


def test_a_tool_that_crashes_is_recorded_beside_its_error(log, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError(f"inside {SENTINEL}")
    monkeypatch.setattr(server, "_call_tool", boom)
    resp = call("search", {"query": SENTINEL})
    assert resp["result"]["isError"] is True
    [rec] = events(log)
    assert rec["tool"] == "search" and rec["outcome"] == "tool_error"
    assert len(events(log, "mcp_error")) == 1                          # the existing error line still lands


def test_a_business_error_is_its_own_ending(log, monkeypatch):
    monkeypatch.setattr(server, "_call_tool", lambda *a, **k: {"error": "card not found"})
    resp = call("card_get", {"id": SENTINEL})
    assert resp["result"]["isError"] is True
    [rec] = events(log)
    assert rec["tool"] == "card_get" and rec["outcome"] == "business_error"
    assert SENTINEL not in log.read_text(encoding="utf-8")


def test_a_count_is_kept_and_nothing_beside_it(log, monkeypatch):
    monkeypatch.setattr(server, "_call_tool",
                        lambda *a, **k: {"count": 0, "results": [], "note": SENTINEL})
    call("search", {"query": SENTINEL})
    [rec] = events(log)
    assert rec["count"] == 0 and rec["outcome"] == "ok"
    assert set(rec) == {"t", "action", "surface", "tool", "profile", "outcome", "ms", "count"}


def test_each_call_leaves_exactly_one_line(log):
    for i in range(3):
        call("verify", {"mode": "equality", "seal": False,
                        "params": {"expr_a": "1 + 1", "expr_b": "2", "variables": []}}, rid=i)
    assert len(events(log)) == 3


# ── the door the box serves ──────────────────────────────────────────────────────────────────────────────────────
def test_the_streaming_http_door_writes_it_too(log):
    from concordance.mcp.http import handle_http
    body = {"jsonrpc": "2.0", "id": 7, "method": "tools/call",
            "params": {"name": "verify", "arguments": {"mode": "equality", "seal": False,
                                                       "params": {"expr_a": "3*2", "expr_b": "6", "variables": []}}}}
    status, _headers, _raw = handle_http("POST", {"Accept": "application/json"},
                                         json.dumps(body).encode("utf-8"), SEC)
    assert status == 200
    [rec] = events(log)
    assert rec["tool"] == "verify" and rec["verdict"] == "HOLDS"


def test_the_handshake_and_the_catalog_are_not_calls(log):
    for method in ("initialize", "tools/list", "notifications/initialized"):
        handle({"jsonrpc": "2.0", "id": 1, "method": method, "params": {}}, SEC)
    assert events(log) == []


# ── a record never costs the answer ─────────────────────────────────────────────────────────────────────────────
def test_a_record_that_fails_to_build_never_costs_the_answer(log, monkeypatch):
    def broken(*a, **k):
        raise ValueError("the record broke")
    monkeypatch.setattr(server, "call_record", broken)
    resp = call("verify", {"mode": "equality", "seal": False,
                           "params": {"expr_a": "2*3", "expr_b": "6", "variables": []}})
    assert payload(resp)["verdict"] == "HOLDS" and events(log) == []


def test_a_log_that_cannot_be_written_never_costs_the_answer(monkeypatch, tmp_path):
    blocked = tmp_path / "a-file-not-a-dir"
    blocked.write_text("x", encoding="utf-8")
    monkeypatch.setattr(telemetry, "_path", lambda: blocked / "activity.jsonl")
    resp = call("verify", {"mode": "equality", "seal": False,
                           "params": {"expr_a": "2*3", "expr_b": "6", "variables": []}})
    assert payload(resp)["verdict"] == "HOLDS"


# ── nothing the caller wrote ─────────────────────────────────────────────────────────────────────────────────────
def test_no_argument_a_caller_controls_ever_reaches_the_log(log):
    s = SENTINEL
    call("verify", {"claim": f"{s} costs $5 and $7 so $12 in all", "domain": s, "seal": False})
    call("verify", {"steps": [{"id": s, "domain": s, "spec": {s: s}}], "seal": False})
    call("verify", {"mode": s, "params": {s: s}, "seal": False})
    call("audit", {"text": f"{s}: 3 + 4 = 7, and 2025 is not a leap year.", "seal": False})
    call(s, {s: s})
    call("card_get", {"id": s})
    call("verify", {"mode": ["not", "a", "string"], "seal": False})    # an unhashable mode cannot break it
    text = log.read_text(encoding="utf-8")
    assert len(events(log)) == 7
    assert s not in text
    for rec in events(log):
        assert rec["tool"] in server._registry.BY_NAME or rec["tool"] == "(unknown)"
        for d in rec.get("domains", []):
            assert d in KNOWN_DOMAINS or d == "(other)"
        assert rec.get("mode") is None or rec["mode"] in _MATH_MODES


# ── the gap, read from the answer's own fields ───────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("result, form, gap", [
    ({"verdict": "QUARANTINE"}, "plain", "airlock"),
    ({"verdict": "INCOMPLETE", "coverage": {"governed": [{"claim": "x"}]}}, "plain", "governed"),
    ({"verdict": "INCOMPLETE", "found_fact": {"property": "atomic_number"}}, "plain", "found_fact"),
    ({"verdict": "INCOMPLETE", "status": {"stick": "rh"}, "found": []}, "plain", "stick"),
    ({"verdict": "INCOMPLETE", "found": [{"id": "c1"}]}, "plain", "cards"),
    ({"verdict": "INCOMPLETE", "structured": {"mode": "equality"}, "found": []}, "plain", "structured"),
    ({"verdict": "INCOMPLETE", "found": [], "want": {"query": "q"}}, "plain", "want"),
    ({"verdict": "INCOMPLETE"}, "plain", "no_extractor"),
    ({"verdict": "NOTHING_TO_CHECK"}, "text", "no_extractor"),
    ({"verdict": "INCOMPLETE"}, "steps", "no_verifier"),
    ({"verdict": "SCHEMA_ERROR"}, "math", "names"),
    ({"verdict": "HOLDS", "found": [{"id": "c1"}]}, "plain", None),
    ({"verdict": "BROKEN"}, "math", None),
])
def test_the_gap_follows_the_answer(result, form, gap):
    assert server._check_gap(form, result["verdict"], result) == gap
    assert gap is None or gap in server.GAP_REASONS


def test_a_sealed_check_says_so_and_a_strange_verdict_is_not_copied():
    rec = server.call_record("audit", {"text": SENTINEL}, None, "ok",
                             {"verdict": "HOLDS", "seal": {"content_hash": "ab" * 32},
                              "results": [{"domain": "labor"}, {"domain": SENTINEL}]}, 12.6)
    assert rec["sealed"] is True and rec["form"] == "text" and rec["ms"] == 13
    assert rec["domains"] == ["(other)", "labor"]
    odd = server.call_record("verify", {}, None, "ok", {"verdict": SENTINEL}, 1)
    assert odd["verdict"] == "(other)"
    assert server.call_record("verify", {}, None, SENTINEL, None, 1)["outcome"] == "(other)"
