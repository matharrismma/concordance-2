"""EVERY SEAL IN THE CATALOG STILL HOLDS ITS OWN CLAIM, and none accepts zero unless it is zero.

A claim is compared within a window relative to the quantity, with no floor under it, and a claim of zero is settled
exactly (PEP 485; concordance-core's tests/test_near_zero_window.py hold the rule). This holds what the rule costs this
engine's own keeping: 2026-11-27, a flat floor of 1e-9 let the Planck constant be zero, and the first fix for it moved
ten minted seals.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from concordance_core.verifiers import mathematics as M

ROOT = Path(__file__).resolve().parents[1]


def numeric(expr, claimed, rel_tol=1e-9):
    return M.verify_numeric({"numeric_expr": expr, "claimed_value": claimed, "rel_tol": rel_tol}).status


def test_the_one_live_seal_that_a_pure_relative_window_would_have_broken():
    """THE COST, named. change_of_domain.markov_detailed_balance_lambda_1_eigenvector is a MINTED seal whose
    stored claim is 0.0 and whose expression recomputes to 1.39e-17 as a float. PEP 485's window alone calls
    that BROKEN - a false negative on a live seal, and a minted one, which is why the zero branch settles the
    question exactly instead. If this test ever fails, the exact path has been lost and a minted seal is being
    called false."""
    entry = json.loads((ROOT / "data" / "sticks" / "change_of_domain.json").read_text(encoding="utf-8"))
    seal = next(s for s in entry["seals"]
                if s["key"] == "markov_detailed_balance_lambda_1_eigenvector")
    assert seal["value"] == 0.0 and seal["expr"] == "0.1*(5/6) - 0.5*(1/6)"
    assert float(M._parse(seal["expr"], []).evalf()) == 1.3877787807814457e-17, "the float is still the float"
    assert not math.isclose(0.0, 1.3877787807814457e-17, rel_tol=seal["tol"], abs_tol=0.0), \
        "a pure relative window really does refuse it - that is the cost this branch pays"
    assert numeric(seal["expr"], 0.0, rel_tol=seal["tol"]) == "CONFIRMED", "and the seal still holds"


def _numeric_seals():
    out = []
    for p in sorted((ROOT / "data" / "sticks").glob("*.json")):
        entry = json.loads(p.read_text(encoding="utf-8"))
        for s in entry.get("seals", []):
            if s.get("domain") != "mathematics" or "expr" not in s:
                continue
            v = s.get("value")
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                out.append(pytest.param(p.stem, s.get("key"), s["expr"], float(v),
                                        float(s.get("tol") or 1e-9), s.get("variables") or [],
                                        id=f"{p.stem}.{s.get('key')}"))
    return out


SEALS = _numeric_seals()


@pytest.mark.parametrize("name,key,expr,claim,tol,variables", SEALS)
def test_every_seal_still_holds_its_own_claim(name, key, expr, claim, tol, variables):
    """The cost, measured the only way that CAN fail: the seal's STORED claim against a FRESH recompute of its
    expression. Comparing a value with itself cannot fail and proves nothing
    (feedback_a_metric_that_cannot_tell_my_hypothesis_from_something_else)."""
    spec = {"numeric_expr": expr, "claimed_value": claim, "rel_tol": tol}
    if variables:
        spec["variables"] = variables
    assert M.verify_numeric(spec).status == "CONFIRMED", f"{name}.{key} stopped holding its own claim"


@pytest.mark.parametrize("name,key,expr,claim,tol,variables", SEALS)
def test_no_seal_accepts_zero_unless_it_is_exactly_zero(name, key, expr, claim, tol, variables):
    spec = {"numeric_expr": expr, "claimed_value": 0.0, "rel_tol": tol}
    if variables:
        spec["variables"] = variables
    status = M.verify_numeric(spec).status
    if claim == 0.0:
        assert status == "CONFIRMED", f"{name}.{key} is zero and must accept zero"
    else:
        assert status == "MISMATCH", f"{name}.{key} = {claim!r} must refuse a claim of zero"


# The provably zero seals, read from the catalog itself and every one of them minted. A seal's hash is over the verdict, so
# these are the ones a change to how zero is reported would move.
PROVABLY_ZERO_SEALS = [
    ("bombelli.bombelli_real_root", "4**3 - 15*4 - 4"),
    ("change_of_domain.markov_detailed_balance_lambda_1_eigenvector", "0.1*(5/6) - 0.5*(1/6)"),
    ("dirichlet.roots_of_unity_sum_zero", "1 + (-0.5) + (-0.5)"),
    ("fourier.test_note_cancels", "1 + 0 + (-1) + 0"),
    ("game_theory.matching", "0.5*1 + 0.5*(-1)"),
    ("imaginary_numbers.imaginary_parts_cancel_on_return", "2 + (-2)"),
    ("lebesgue.lebesgue_dirichlet_integral", "1*0 + 0*1"),
    ("navier_stokes.ns_energy_critical_2d", "2 - 2"),
    ("smith_chart.smith_matched", "(1 - 1) / (1 + 1)"),
    ("tesseract.euler4d", "16 - 32 + 24 - 8"),
]


def test_the_minted_zero_list_is_still_what_the_catalog_says():
    """Read from the entries, so this guard cannot drift away from the seals it protects."""
    found = []
    for path in sorted((ROOT / "data" / "sticks").glob("*.json")):
        for s in json.loads(path.read_text(encoding="utf-8")).get("seals", []):
            if s.get("domain") == "mathematics" and "expr" in s and s.get("value") == 0.0:
                found.append((f"{path.stem}.{s['key']}", s["expr"]))
    assert found == PROVABLY_ZERO_SEALS, "the catalog's provably-zero seals have changed: re-read them and update"


PROVABLY_ZERO = [e for _, e in PROVABLY_ZERO_SEALS]


def _data(r):
    return getattr(r, "data", {}) or {}


def _ordinary_keys():
    """The keys the ORDINARY confirm path produces, read from the engine itself rather than written down here:
    the two engines carry different sets (V3 adds band/actual_value/claimed_value) and either may grow more."""
    r = M.verify_numeric({"numeric_expr": "1e-20", "claimed_value": 1e-20, "rel_tol": 1e-12})
    assert r.status == "CONFIRMED"
    return set(_data(r))


@pytest.mark.parametrize("expr", PROVABLY_ZERO)
def test_a_provably_zero_claim_is_reported_by_the_ordinary_path(expr):
    """THE INVARIANT: the zero finding only widens the window and lets the ordinary path speak. It adds no key
    the ordinary path would not add and writes no sentence of its own, so the bytes a seal hashes are the bytes
    it hashed before. Measured 2026-11-27: a first attempt returned its own confirm() with an extra field, and
    all ten of the keeping's provably-zero MINTED seals stopped reproducing their goldens."""
    r = M.verify_numeric({"numeric_expr": expr, "claimed_value": 0.0, "rel_tol": 1e-12})
    assert r.status == "CONFIRMED", expr
    extra = set(_data(r)) - _ordinary_keys()
    assert not extra, f"the zero path added {extra} to a result a seal's content hash is computed over"
    assert _data(r).get("exact") is True
    detail = getattr(r, "detail", "") or ""
    assert detail.endswith("is exact."), detail
    assert "exactly zero" not in detail, "a wording of its own would change every minted zero seal's hash"
    assert "settled_exactly" not in _data(r)
