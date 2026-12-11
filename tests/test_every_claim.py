"""A packet holds only when every claim in it was checked (verifiers.base.claims_not_read).

A check that lacks an input does not run, and it said nothing of the claim it would have tested. Beside another check's
confirmation the packet read HOLDS with that claim unread: `{"word": "table", "claimed_letters": 5, "claimed_syllables": 9}`
was the one that was noticed. The sweep here makes one claim of every known-true packet false and takes one other field
out: none may hold. Concordance-V3 carries the same rule and the same test, over more packets.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

DATA = Path(__file__).resolve().parent.parent / "data"
sys.path.insert(0, str(DATA.parent / "src"))

from concordance import derivation as D  # noqa: E402
from concordance import verifiers as V  # noqa: E402
from concordance.config import EngineConfig  # noqa: E402
from concordance.engine import validate_packet  # noqa: E402
from concordance.verifiers import base as B  # noqa: E402

# Still true with the number changed: a wider error bound, and a higher wage beside "it meets the minimum".
NAN = float("nan")
STILL_TRUE = {("approximation", "claimed_error"), ("labor", "claimed_hourly_rate")}


# Strong's numbers need the library, which no test holds; a math form is read by derivation.verify_math.
ELSEWHERE = {"linguistics", "mathematics"}


def _true_packets():
    for domain, g in json.loads((DATA / "domain_goldens.json").read_text(encoding="utf-8")).items():
        if domain not in ELSEWHERE:
            yield domain, g["packet_key"], g["true"]


@pytest.fixture(autouse=True)
def _the_repo_s_own_data(monkeypatch):
    """Some checks read a table from CONCORDANCE_DATA_DIR, which other tests point elsewhere."""
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(DATA))


def _false(v):
    """The same claim, wrong by far more than any window. Not the engine's own swap: that one is what is being tested."""
    if isinstance(v, bool):
        return not v
    if isinstance(v, (int, float)):
        return v * 3 + 11 if v >= 0 else v * 3 - 11
    if isinstance(v, str):
        try:
            return str(float(v) * 3 + 11)
        except ValueError:
            return "zzz not this"
    if isinstance(v, list):
        return [_false(x) for x in v] or ["x"]
    return {k: _false(x) for k, x in v.items()} if isinstance(v, dict) else "zzz not this"


def _status(domain, packet):
    return D._reduce_domain_results(V.run_for_domain(domain, packet))["status"]


def test_no_packet_holds_with_a_false_claim_in_it_whatever_field_is_missing():
    tried, held = 0, []
    for domain, key, true in _true_packets():
        assert _status(domain, {key: true}) == "CONFIRMED", (domain, true)
        for claim in [f for f in true if B.is_claim(f) and (domain, f) not in STILL_TRUE]:
            wrong = {**true, claim: _false(true[claim])}
            for gone in [None, *(f for f in true if f != claim)]:
                tried += 1
                if _status(domain, {key: {f: v for f, v in wrong.items() if f != gone}}) == "CONFIRMED":
                    held.append((domain, claim, gone))
    assert held == []
    assert tried > 2000                                         # the sweep swept


@pytest.mark.parametrize("domain, packet, unread", [
    ("acoustics", {"ACOUS_VERIFY": {"value": 1.0, "reference": 1e-12, "claimed_db": 120, "fundamental_hz": 110,
                                    "claimed_harmonic_hz": 999}}, ["claimed_harmonic_hz"]),
    ("atomic", {"ATOM_VERIFY": {"atomic_number": 24, "claimed_configuration": "zzz", "shell_n": 3,
                                "claimed_shell_capacity": 18}}, ["claimed_configuration"]),
    # read for its kind, and turned away before its value is looked at: a wrong number shows it, a word does not
    ("optics", {"OPT_VERIFY": {"velocity_m_s": 1e6, "claimed_de_broglie_m": 11.0, "object_distance_for_M": 0.2,
                               "image_distance_for_M": 0.2, "claimed_magnification": -1.0}}, ["claimed_de_broglie_m"]),
])
def test_the_step_stays_open_and_names_the_claim_nobody_read(domain, packet, unread):
    out = D.verify_derivation([{"id": "a", "domain": domain, "spec": packet}])
    assert out["verdict"] == "INCOMPLETE" and unread[0] in out["trail"][0]["detail"]
    assert V.run_for_domain(domain, packet)[-1].data["claims_not_read"] == unread


def test_a_math_form_that_does_not_read_a_claim_stays_open_too():
    def verdict(**params):
        return D.verify_derivation([{"id": "a", "domain": "mathematics", "spec": {"mode": "equality", "params": params}}])["verdict"]
    assert verdict(expr_a="2+2", expr_b="4") == "HOLDS"
    assert verdict(expr_a="2+2", expr_b="4", claimed_value=9) == "INCOMPLETE"
    assert verdict(expr_a="2+2", expr_b="5", claimed_value=9) == "BROKEN"          # a refutation still outranks it


def test_the_gates_do_not_pass_a_packet_with_a_claim_nobody_read():
    def gates(**more):
        packet = {"domain": "acoustics", "created_epoch": 1, "ACOUS_VERIFY": {"value": 1.0, "reference": 1e-12, "claimed_db": 120, **more}}
        out = validate_packet(packet, now_epoch=10**6, config=EngineConfig())
        return out.overall, next(g.status for g in reversed(out.gate_results) if g.gate == "RED")
    assert gates() == ("PASS", "PASS")
    assert gates(fundamental_hz=110, claimed_harmonic_hz=999) == ("QUARANTINE", "QUARANTINE")
    assert gates(claimed_db=90, claimed_harmonic_hz=999) == ("REJECT", "REJECT")


def _claims_not_read(check, packet):
    return [r.data["claims_not_read"] for r in B.claims_not_read("x", lambda p: [check(p)], packet, [check(packet)])]


def test_a_check_that_confirms_its_law_with_no_claim_beside_it_still_read_the_one_it_was_given():
    """Robin's inequality holds to 100,000 whether or not a closest approach is claimed, so taking the claim out would
    change nothing; a wrong one is refuted, so it was read."""
    def law(p):
        c = p["A"].get("claimed_closest")
        return B.confirm("law") if c in (None, 10080) else B.mismatch("law", "another n comes closer")
    assert _claims_not_read(law, {"A": {"claimed_closest": 10080}}) == []
    assert _claims_not_read(lambda p: B.confirm("law"), {"A": {"claimed_closest": 10080}}) == [["claimed_closest"]]


def test_a_claim_is_read_when_any_number_put_in_its_place_would_change_the_answer():
    """Below the minimum, $5 an hour; so is what is no number, the way a comparison reads it, and more than any wage is not."""
    wage = {"LABOR_VERIFY": {"claimed_hourly_rate": 5.0, "claimed_compliant": False}}
    assert _status("labor", wage) == "CONFIRMED"
    wage["LABOR_VERIFY"]["claimed_compliant"] = True
    assert _status("labor", wage) == "MISMATCH"


def test_a_claim_in_words_is_read_though_the_check_strips_what_is_no_word():
    said = {"WORD_VERIFY": {"word": "muscle", "claimed_language": "latin", "etymology": "L. musculus a muscle, a little mouse",
                            "claimed_gloss": "little mouse"}}
    assert _status("wordcraft", said) == "CONFIRMED"
    said["WORD_VERIFY"]["claimed_gloss"] = "great cat"
    assert _status("wordcraft", said) == "NOT_APPLICABLE"


def test_what_is_not_a_claim_and_what_is_already_settled_are_left_alone():
    holds = lambda p: B.confirm("law")                                                       # noqa: E731 - reads nothing
    assert _claims_not_read(holds, {"A": {"claimed_literal": "9.8", "claimed_mass_as_written": "2.0", "claim": "in words",
                                          "claim_requires_observation": True, "claimed_gone": None}}) == []
    assert _claims_not_read(lambda p: B.mismatch("law", "no"), {"A": {"claimed_x": 1}}) == []
    assert _claims_not_read(lambda p: B.na("law"), {"A": {"claimed_x": 1}}) == []
    assert _claims_not_read(holds, {"A": {"claimed_roots": []}}) == [["claimed_roots"]]      # no roots is a claim too
    assert _claims_not_read(holds, {"claimed_solution": {"x": 2}}) == [["claimed_solution"]]


def test_a_claim_is_found_however_deep_it_sits_and_the_packet_is_not_touched():
    packet = {"A": {"molarity": {"claimed_molarity": 1.0}, "steps": [{"n": 1}, {"claimed_next": 2}]}}
    before = json.dumps(packet)
    assert _claims_not_read(lambda p: B.confirm("law"), packet) == [["molarity.claimed_molarity", "steps.1.claimed_next"]]
    assert json.dumps(packet) == before


def test_both_capacities_of_an_atom_are_checked_when_both_are_claimed():
    def status(shell, subshell):
        return _status("atomic", {"ATOM_VERIFY": {"shell_n": 3, "claimed_shell_capacity": shell, "subshell_l": 2,
                                                  "claimed_subshell_capacity": subshell}})
    assert status(18, 10) == "CONFIRMED" and status(18, 12) == "MISMATCH" and status(20, 10) == "MISMATCH"


@pytest.mark.parametrize("domain, packet", [
    ("spectral", {"SPECTRAL_VERIFY": {"matrix": [[2, 0], [0, 3]], "claimed_eigenvalues": [NAN, NAN]}}),
    ("geometry", {"GEOM_VERIFY": {"circle_radius": 5.0, "claimed_circle_area": NAN}}),
    ("medicine", {"MED_VERIFY": {"weight_kg": 70.0, "height_m": 1.75, "claimed_bmi": NAN}}),
    ("physics", {"PHYS_VERIFY": {"claimed_planck_length_m": NAN}}),
    ("trajectory", {"STAT_VERIFY": {"trajectory": {"successes": 9, "trials": 10, "confidence": 0.95, "claimed_floor": NAN}}}),
])
def test_not_a_number_is_never_the_right_answer(domain, packet):
    """Each asked whether the claim was too far off, and nothing is too far from what is not a number."""
    assert _status(domain, packet) == "MISMATCH"


def test_a_claimed_atomic_number_that_is_no_whole_number_is_not_passed_over():
    assert _status("periodic_table", {"PT_VERIFY": {"symbol": "Fe", "claimed_atomic_number": "many"}}) == "ERROR"


@pytest.mark.parametrize("domain, key, spec, claim", [
    ("agriculture", "AG_VERIFY", {"rotation": ["corn", "soybean"]}, "claimed_rotation_compatible"),
    ("sound_law", "SOUNDLAW_VERIFY", {"pairs": [["pater", "father"], ["pisces", "fish"]], "source_onset": "p",
                                       "target_onset": "f"}, "claimed_regular"),
])
def test_a_claimed_no_is_read_as_no(domain, key, spec, claim):
    """Both confirmed what they found whichever way it was claimed. With nothing claimed the claim is yes."""
    assert _status(domain, {key: spec}) == _status(domain, {key: {**spec, claim: True}}) == "CONFIRMED"
    assert _status(domain, {key: {**spec, claim: False}}) == "MISMATCH"


def test_a_rotation_claimed_not_compatible_that_is_not_holds():
    spec = {"rotation": ["corn", "wheat"], "claimed_rotation_compatible": False}
    assert _status("agriculture", {"AG_VERIFY": spec}) == "CONFIRMED"
    assert _status("agriculture", {"AG_VERIFY": {**spec, "claimed_rotation_compatible": True}}) == "MISMATCH"
