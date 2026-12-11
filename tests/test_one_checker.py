"""One checker (2026-12-11). Every claim this engine checks is worked out by concordance-core, so both doors give the
core's verdict; and a request that uses a name no check reads is told the right one, where it used to be told only that
nothing had been checked (392 of 876 checks on the live MCP door had ended so)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import concordance
from concordance import receipts
from concordance.config import EngineConfig
from concordance.domain_resolver import find
from concordance.mcp import server
from concordance.web import api
from concordance_core import derivation as core

C = EngineConfig("secular")


def _web(body, **query):
    status, out = api.dispatch("POST", "/verify", query, body, C)[:2]
    assert status == 200, out
    return out


def _mcp(body, **more):
    return server._call_tool("verify", {**body, **more}, C)


def _both(body):
    web, mcp = _web(body, seal="0"), _mcp(body, seal=False)
    assert web["verdict"] == mcp["verdict"]
    return web


def _step(domain, key, spec):
    return {"steps": [{"id": "a", "domain": domain, "spec": {key: spec}}]}


def test_this_package_holds_no_checker_of_its_own():
    ours = {p.stem for p in (Path(concordance.__file__).parent / "verifiers").glob("*.py")}
    assert ours == {"__init__", "scripture", "theology_doctrine", "witness"}


@pytest.mark.parametrize("body", [
    _step("number_theory", "NUM_VERIFY", {"gcd_a": 48, "gcd_b": 18, "claimed_gcd": 6}),
    _step("number_theory", "NUM_VERIFY", {"gcd_a": 48, "gcd_b": 18, "claimed_gcd": 6.9}),       # 6.9 was read as 6
    _step("medicine", "MED_VERIFY", {"weight_kg": 70, "height_m": 1.75, "claimed_bmi": 30}),
    {"mode": "equality", "params": {"expr_a": "(x+1)**2", "expr_b": "x**2+2*x+1"}},
])
def test_both_doors_give_the_core_s_verdict(body):
    steps = body.get("steps") or [{"id": "b", "domain": "mathematics", "spec": body}]
    assert _both(body)["verdict"] == core.verify_derivation(steps)["verdict"]


# What callers really sent: a mode nobody has, the right mode with its words guessed, no mode, a spec with no key, a key
# of another domain, and fields of no check.
@pytest.mark.parametrize("body, named", [
    ({"mode": "sum", "params": {"values": [1, 2]}}, "equality"),
    ({"mode": "compound_interest", "params": {"principal": 100}}, "numeric"),
    ({"mode": "equality", "params": {"lhs": "1", "rhs": "2"}}, "expr_a"),
    ({"steps": [{"id": "a", "domain": "mathematics", "spec": {"expr_a": "1", "expr_b": "1"}}]}, "equality"),
    ({"steps": [{"id": "a", "domain": "nutrition", "spec": {"calories": 230}}]}, "calories_claimed"),
    (_step("medicine", "BMI", {"weight": 70}), "weight_kg"),
    (_step("medicine", "MED_VERIFY", {"weight": 70, "height": 1.75, "bmi": 22.9}), "claimed_bmi"),
])
def test_a_wrong_name_is_answered_with_the_right_ones_and_seals_nothing(body, named):
    sealed_before = api.dispatch("GET", "/seals", {}, None, C)[1]
    for out in (_web(body), _mcp(body)):
        assert out["verdict"] == "SCHEMA_ERROR" and named in json.dumps(out["problems"]), out
        assert not out.get("seal") and "nothing was verified" in out["means"]
    assert api.dispatch("GET", "/seals", {}, None, C)[1] == sealed_before


def test_a_name_never_withholds_a_verdict():
    said = _step("medicine", "MED_VERIFY", {"weight_kg": 70, "height_m": 1.75, "claimed_bmi": 30, "patient": "A"})
    assert _both(said)["verdict"] == "BROKEN"


def test_find_verifier_gives_the_names_verify_reads():
    out = find("a 70 kg person 1.75 m tall has a bmi of 22.9")
    assert {"weight_kg", "height_m", "claimed_bmi"} <= set(out["packets"]["medicine"]["MED_VERIFY"])
    assert out["packets"].keys() == {c["domain"] for c in out["candidates"]}
    assert "equality" in find("is 2 + 2 = 4")["packets"]["mathematics"]["mode"]
    assert find("i want to end my life")["packets"] == {}
    assert server._call_tool("find_verifier", {"query": "bmi"}, C)["packets"] == find("bmi")["packets"]
    assert api.dispatch("GET", "/find_verifier", {"q": "bmi"}, None, C)[1]["packets"] == find("bmi")["packets"]


def test_a_check_read_only_in_part_is_sealed_as_unjudged_and_names_its_step():
    """PARTIAL is new here with the core. Left out of the table it would be sealed as a rejection."""
    part = {"verdict": "PARTIAL", "partial_at": "b", "steps": 2, "confirmed_steps": 2,
            "trail": [{"id": "a", "domain": "mathematics", "status": "CONFIRMED", "detail": ""}]}
    record = receipts.record_from_derivation(part)
    assert record.overall == "QUARANTINE" and record.gate_results[0].details["partial_at"] == "b"
    whole = receipts.record_from_derivation({**part, "verdict": "HOLDS", "partial_at": None})
    assert whole.overall == "PASS" and "partial_at" not in whole.gate_results[0].details


def test_the_call_record_says_the_names_were_wrong():
    rec = server.call_record("verify", {"mode": "sum", "params": {}}, None, "ok", _mcp({"mode": "sum", "params": {}}), 1)
    assert rec["verdict"] == "SCHEMA_ERROR" and rec["gap"] == "names" and "mode" not in rec
