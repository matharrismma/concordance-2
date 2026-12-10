"""This repository's checker and concordance-core (V3), side by side in one process: tools/two_engines.py, run as a test.

The checker here retires into the core (docs/THE_PATH.md, run 5), so until it does, a change to either engine that would
move an answer fails here first. The core may know more. It may never lose an answer, give the opposite one, or confirm
what a case is labelled false.

Continuous integration installs the core (`.[core]`), and there a missing core is a failure: a skipped file reports green.
"""
import importlib.util
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]

if importlib.util.find_spec("concordance_core") is None:
    if os.environ.get("CI"):
        raise RuntimeError('concordance-core is not installed: pip install -e ".[core]"')
    pytest.skip('concordance-core is not installed: pip install -e ".[core]"', allow_module_level=True)
pytest.importorskip("sympy")

import two_engines as T  # noqa: E402

# What each set holds today, rounded down: a set that came back nearly empty would agree about nothing.
AT_LEAST = {"goldens": 160, "moat": 60, "front door": 30, "recall": 290, "sticks": 750}
# False packets both engines turn away as unreadable, which is right: neither is a value the field can take.
TURNED_AWAY = {"agriculture (false)", "oceanography (false)"}


@pytest.fixture(autouse=True)
def the_tracked_data(monkeypatch):
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(ROOT / "data"))
    monkeypatch.setenv("CONCORDANCE_MEMO", "0")


@pytest.mark.parametrize("name", list(T.SETS))
def test_the_core_answers_everything_this_engine_answers_and_answers_it_alike(name):
    cases = T.SETS[name]()
    assert len(cases) >= AT_LEAST[name]
    rows = T.compare(cases)
    assert not T.faults(rows), [(r["case"], r["kind"], r["here"], r["core"], r["core_detail"]) for r in T.faults(rows)]
    # Two engines that both know nothing also give the same verdict, and that is no agreement: every such case is named,
    # here or in KNOWN, whose questions need the library and are undecided on a machine without one.
    nothing = [r["case"] for r in rows if r["kind"] == "UNDECIDED" and not r["known"] and r["case"] not in TURNED_AWAY]
    assert not nothing, nothing


@pytest.mark.parametrize("says, kind", [("BROKEN", "OPPOSED"), ("INCOMPLETE", "LOST"), ("HOLDS", "AGREED")])
def test_a_core_that_answers_differently_is_named(monkeypatch, says, kind):
    from concordance_core import derivation as core
    monkeypatch.setattr(core, "verify_derivation", lambda steps: {"verdict": says, "trail": []})
    true = [c for c in T.moat() if c.label][:1]
    assert [r["kind"] for r in T.compare(true)] == [kind]
    assert bool(T.faults(T.compare(true))) == (kind != "AGREED")


def test_a_core_that_confirms_a_falsehood_is_named_even_where_this_engine_does_too(monkeypatch):
    from concordance import derivation as here
    from concordance_core import derivation as core
    for engine in (here, core):
        monkeypatch.setattr(engine, "verify_derivation", lambda steps: {"verdict": "HOLDS", "trail": []})
    false = [c for c in T.moat() if c.label is False][:1]
    assert [r["kind"] for r in T.faults(T.compare(false))] == ["FALSE"]


def test_reading_the_sets_seals_nothing_and_puts_the_engine_back(monkeypatch):
    from concordance import derivation, receipts
    real = derivation.verify_derivation
    monkeypatch.setattr(receipts, "attach", lambda *a, **k: pytest.fail("a seal was asked for"))
    assert T.sticks() and T.front_door()
    assert derivation.verify_derivation is real


def test_both_engines_are_really_here_and_are_two():
    import concordance
    import concordance_core
    from concordance.verifiers.base import VerifierResult as mine
    from concordance_core.verifiers.base import VerifierResult as theirs
    assert Path(concordance.__file__).resolve().is_relative_to(ROOT / "src")
    assert mine is not theirs and concordance_core.__version__ != concordance.__version__
