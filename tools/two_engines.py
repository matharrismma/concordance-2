#!/usr/bin/env python3
"""THE TWO ENGINES, SIDE BY SIDE (docs/THE_PATH.md, runs 4 and 5). This repository's checker and concordance-core (V3)
answer the same derivations in one process, and every difference is named. The checker here retires when there is none
left to explain, so this is the measure of how far that is.

    goldens     data/domain_goldens.json: one true and one false packet for each domain, through the router
    moat        tools/benchmark.py: true and false claims in three math modes
    front door  data/frontdoor_claims.json: what the plain-text reader makes of each claim
    recall      data/recall_phrasings.json: the same, over many ways of saying one thing
    sticks      data/sticks/*.json: every seal in the catalog, as its seal path builds it

A case is AGREED when both decide it, HOLDS or BROKEN, the same way, and OPPOSED when they decide it differently. It is
LOST when this engine decides and the core does not, GAINED the other way round, and UNDECIDED when neither does. Exit 1 on an OPPOSED case, a LOST one, or a
core that confirms what a case is labelled false; a difference in KNOWN is printed with its reason and passes.

Nothing is sealed and nothing is written: the seal path's steps are read, not run, and the core's memo is off.

    python tools/two_engines.py                  # every set
    python tools/two_engines.py goldens moat     # only these
    python tools/two_engines.py --keeping        # with the library loaded, which is how this engine runs when it serves

Without --keeping, or on a machine that has no library, a question about a word's sound, its origin or its Strong's number
is UNDECIDED here: this engine reads those off the library's shelves. With it, this engine decides them and the core, which has no library, cannot.

It needs concordance-core installed (pip install -e ".[core]"), or its src/ on PYTHONPATH.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, NamedTuple, Optional

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]
os.environ.setdefault("CONCORDANCE_DATA_DIR", str(ROOT / "data"))
os.environ["CONCORDANCE_MEMO"] = "0"        # the core keeps a memo beside the seals; a measurement writes nothing there

DECIDED = ("HOLDS", "BROKEN")
Steps = List[Dict[str, Any]]


class Case(NamedTuple):
    name: str
    steps: Steps
    label: Optional[bool]       # what the case is known to be, where it says; None where only the two verdicts speak


# The differences that are understood and not yet settled, by case name without its number. The checker here cannot retire
# while a line is left.
_NO_LIBRARY = "read off this engine's library shelves, which the core has no way to be handed yet"
KNOWN: Dict[str, str] = {family: _NO_LIBRARY for family in
                         ("syllables", "rhyme", "homophone", "stress", "silent_letter", "vowel_sound", "edge_sound", "etymology",
                          "linguistics (true)", "linguistics (false)")}


def known(case: str) -> Optional[str]:
    head, _, number = case.rpartition(" ")
    return KNOWN.get(head if number.isdigit() else case)


@contextlib.contextmanager
def _steps_asked_for(stand_in: Optional[Callable[[Steps], Dict[str, Any]]] = None) -> Iterator[List[Steps]]:
    """Every derivation the code inside asks this engine for, in order. `stand_in` answers instead of the engine, which is
    how the seal path is read without sealing. Callers import verify_derivation when they run, so one name covers them."""
    from concordance import derivation
    real, asked = derivation.verify_derivation, []

    def record(steps: Steps) -> Dict[str, Any]:
        asked.append(json.loads(json.dumps(steps, default=str)))
        return (stand_in or real)(steps)

    derivation.verify_derivation = record
    try:
        yield asked
    finally:
        derivation.verify_derivation = real


def goldens() -> List[Case]:
    held = json.loads((ROOT / "data" / "domain_goldens.json").read_text(encoding="utf-8"))
    held = held.get("domains") or held
    return [Case(f"{domain} ({side})", [{"id": "g", "domain": domain, "spec": {g["packet_key"]: g[side]}}], side == "true")
            for domain, g in sorted(held.items()) if g.get("packet_key") for side in ("true", "false") if side in g]


def moat() -> List[Case]:
    import benchmark
    return [Case(name, [{"id": "b", "domain": "mathematics", "spec": spec}], bool(label))
            for label, spec, name in benchmark.CLAIMS]


def _read_aloud(texts: Dict[str, str]) -> List[Case]:
    """What the plain-text reader asks the checker for, for each text. A text it finds no claim in asks for nothing."""
    from concordance import audit
    from concordance.config import EngineConfig
    out = []
    for name, text in texts.items():
        with _steps_asked_for(lambda steps: {"verdict": "INCOMPLETE", "trail": []}) as asked:
            audit.audit(text, EngineConfig("secular"), seal=False, index=False, card=False)
        out += [Case(name, steps, None) for steps in asked]
    return out


def front_door() -> List[Case]:
    claims = json.loads((ROOT / "data" / "frontdoor_claims.json").read_text(encoding="utf-8"))["claims"]
    return _read_aloud({f"front door {c.get('id')}": str(c["text"]) for c in claims})


def recall() -> List[Case]:
    families = json.loads((ROOT / "data" / "recall_phrasings.json").read_text(encoding="utf-8"))["families"]
    return _read_aloud({f"{family} {i}": str(it["text"]) for family, items in families.items()
                        for i, it in enumerate(items, 1)})


def sticks() -> List[Case]:
    from concordance import sticks as S
    out = []
    for name, entry in S.load_catalog().entries.items():
        for seal in entry.get("seals") or []:
            with contextlib.redirect_stdout(io.StringIO()), \
                    _steps_asked_for(lambda steps: {"verdict": "not asked", "trail": []}) as asked:
                S.seal(seal)
            out += [Case(f"{name}: {seal['key']}", steps, None) for steps in asked]
    return out


SETS: Dict[str, Callable[[], List[Case]]] = {"goldens": goldens, "moat": moat, "front door": front_door,
                                            "recall": recall, "sticks": sticks}


def _verdict(engine: Callable[[Steps], Dict[str, Any]], steps: Steps) -> Dict[str, Any]:
    try:
        r = engine(json.loads(json.dumps(steps)))
    except Exception as e:  # noqa: BLE001 - a crash is a finding, named like any other
        return {"verdict": f"RAISED {type(e).__name__}", "detail": str(e)[:200]}
    said = [t for t in r.get("trail") or [] if t.get("detail")]
    return {"verdict": str(r.get("verdict")), "detail": str(said[0]["detail"])[:200] if said else ""}


def compare(cases: List[Case]) -> List[Dict[str, Any]]:
    """One row for each case: both verdicts, and what the pair comes to."""
    from concordance.derivation import verify_derivation as here
    from concordance_core.derivation import verify_derivation as core
    rows = []
    for c in cases:
        a, b = _verdict(here, c.steps), _verdict(core, c.steps)
        mine, theirs = a["verdict"], b["verdict"]
        if c.label is False and theirs == "HOLDS":
            kind = "FALSE"
        elif mine in DECIDED and theirs in DECIDED:
            kind = "AGREED" if mine == theirs else "OPPOSED"
        elif mine in DECIDED:
            kind = "LOST"
        elif theirs in DECIDED:
            kind = "GAINED"
        else:
            kind = "UNDECIDED"
        rows.append({"case": c.name, "label": c.label, "kind": kind, "here": mine, "core": theirs,
                     "here_detail": a["detail"], "core_detail": b["detail"], "known": known(c.name)})
    return rows


def faults(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The rows that stand between this and one checker."""
    return [r for r in rows if r["kind"] in ("FALSE", "OPPOSED", "LOST") and not r["known"]]


def main(argv: Optional[List[str]] = None) -> int:
    args = list(argv if argv is not None else sys.argv[1:])
    keeping = "--keeping" in args
    names = [a for a in args if a != "--keeping"] or list(SETS)
    unknown = [n for n in names if n not in SETS]
    if unknown:
        print(f"no such set: {unknown}; the sets are {list(SETS)}")
        return 2
    if keeping:
        from concordance import corpus
        print(f"the library: {len(corpus.default_corpus().cards)} cards loaded")
    bad = waiting = 0
    for name in names:
        started = time.time()
        rows = compare(SETS[name]())
        count: Dict[str, int] = {}
        for r in rows:
            count[r["kind"]] = count.get(r["kind"], 0) + 1
        bad += len(faults(rows))
        waiting += sum(r["kind"] in ("FALSE", "OPPOSED", "LOST") and bool(r["known"]) for r in rows)
        print(f"{name:11s} {len(rows):5d} cases  " + "  ".join(f"{k.lower()} {v}" for k, v in sorted(count.items()))
              + f"  ({time.time() - started:.0f}s)")
        for r in rows:
            if r["kind"] != "AGREED":
                print(f"   {r['kind']:14s} {r['case'][:70]}: here {r['here']} | core {r['core']}"
                      + (f"  KNOWN: {r['known']}" if r["known"] else "")
                      + f"\n        here: {r['here_detail'][:150]}\n        core: {r['core_detail'][:150]}")
    print(f"{bad} difference(s) not accounted for; {waiting} known and still to settle")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
