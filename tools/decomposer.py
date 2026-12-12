#!/usr/bin/env python3
"""THE DECOMPOSER — judge each part of the village by its fit, and say what a part that does not fit would feed.

    PYTHONPATH=src python tools/decomposer.py             # judge, print, write nothing
    PYTHONPATH=src python tools/decomposer.py --record    # also write data/decomposer.json + one history line

WHY THIS EXISTS. The owner, 2026-12-12: "We have the components of an ecosystem in our system but we need a
decomposer. Something that breaks down the old and dead and provides the substrate for new to grow in its
place. The village is the main place we would see it." The system could cut (SOP-14's mask, the stages that
withhold a card, the trail that evaporates), and nothing turned what was cut into food for what grows next.

And the correction the same day, which is the whole of the method: "It must be about fit. Not use. We are
continuously improving the fit of each subsystem as well as the health of that subsystem." So nothing here
reads age, traffic or how often a part fired. SOP-14 asks whether a scope word was USED in a window; this asks
whether it FITS, by a referee that is not the part: the village's own labelled questions, the counts the village
walk took, and people.

THE FOUR OUTCOMES. Every part is judged into one:

    fits            it does its subsystem's job. It stays, used or not.
    fits elsewhere  it does another face's job. Proposed: move it (cut and regrow, SOP-14's growth half).
    fits nowhere    it does no job the referee can see. Proposed: break it down; each piece goes to what
                    grows from it (the substrate below).
    unknown         the referee cannot see it. It is UNTOUCHED, and becomes a question. Unknown is never
                    a reason to cut: no evidence is not evidence of a misfit.

THE REFEREE AND THE JUDGES. The owner: "Referee and judges." — "The referee is the conductor. The conductor
can be rule based." The referee is rule-based: the labelled battery (eval/face_routes.json) for scope words,
the village walk's counts for shelf names and card paths. Every proposal then passes the Conductor's own gates
(conductor/reference.py), as a decomposer profile, in its order, failing closed:

    INPUT    the evidence is present. A gate cannot vouch for what it never saw.
    RED      the part is not a protected one: the crisis gate's words, Scripture's shelves, and every kind
             ticket.PROTECTED names. A protected part is never proposed at all.
    FLOOR    two kinds of evidence, not one (labels, structure, a judge's ruling). One kind is a proposal;
             two are decision-grade.
    WITNESS  two judges, independently, agree (Deuteronomy 19:15). The judges sit on a bench kept in a file.
    WAIT     the agreement has stood its window: a scope word an hour, a shelf name or a card path a day.

A proposal that passes every gate is READY FOR THE OWNER'S YES. That is the most this tool ever says. It never
moves, masks, removes or seals anything; there is no apply. A cut is a person's act, each time.

THE BENCH. data/decomposer/bench.json names the judges ({"judges": [{"id", "kind": "person" | "model"}]});
data/decomposer/ballots.jsonl holds their rulings, one a line ({"unit", "judge", "ruling", "to"?, "at"}). Both
are written where the judges are and carried here as files: the protocol is the file, and nothing on the
server calls a model. A person's ruling counts. A model's ruling is kept and counts only once its agreement
with people's rulings has been measured (RULES["model_judge"]); a judge's ruling never counts on a part it
drafted ("ruling": "draft"). With no bench, every proposal waits, and the report says so.

A RULING THE REFEREE DID NOT MAKE IS A CASE. When the bench rules otherwise than the referee, or rules where
the referee is blind, the ruling is listed as a case for the rulebook. This tool never writes the rulebook: a
person adds the labelled question, and the next round's referee sees it. That is how the judges grow the
referee.

HEALTH is three numbers, never one: the share of the parts the referee can see that fit; the share it can
see at all; and the change in both since the last round. A rising fit share over a falling seen share is a
blinder referee, not a healthier village, and the line says both.

THE RULES ARE FROZEN (RULES below). Their hash is pinned by tests/test_decomposer.py. Changing a rule takes a
new version, a CHANGELOG line, and a full re-run, with both results kept (docs/SOP/DECOMPOSER.md). They were
written on 2026-12-12 after the scope-word fit of the battery had already been counted by hand that day (89
fit, 3 contested, 0 misfit, 216 untested), so the first version is not blind to that count, and says so.

IT IS READ-ONLY. It runs no search and loads no keeping: its inputs are the battery, the faces' registry, the
village walk's last report (data/village.json), the want list folded, and the bench's files. Its only write is
its own report and one line of a hash-chained history, and only with --record. Exit 0 the round was judged ·
2 it refused. A misfit is not a failure; it never exits 1.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from types import MappingProxyType
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))                 # the Conductor's reference lives at the top of the repo

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass

from conductor.reference import Ledger, Verdict  # noqa: E402  (the referee's verdicts and record are the Conductor's)
from concordance import ticket  # noqa: E402  (ticket.PROTECTED: the kinds that are never units)

BATTERY = ROOT / "eval" / "face_routes.json"
SUMMARY_WIDTH = 108          # the hive copies a worker's last line into its log and cuts it at 110

FITS, ELSEWHERE, NOWHERE, UNKNOWN = "fits", "fits_elsewhere", "fits_nowhere", "unknown"
OUTCOMES = (FITS, ELSEWHERE, NOWHERE, UNKNOWN)
MISFITS = (ELSEWHERE, NOWHERE)
SCOPE, SHELF, PATH, WANT = "scope", "shelf", "path", "want"
KINDS = (SCOPE, SHELF, PATH, WANT)
LABELS, STRUCTURE, RULING = "labels", "structure", "ruling"
DRAFT = "draft"
PERSON, MODEL = "person", "model"


def _freeze(value: Any) -> Any:
    if isinstance(value, dict):
        return MappingProxyType({k: _freeze(v) for k, v in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(v) for v in value)
    return value


def _thaw(value: Any) -> Any:
    if isinstance(value, MappingProxyType) or isinstance(value, dict):
        return {k: _thaw(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return [_thaw(v) for v in value]
    return value


# ── THE RULES, FROZEN (version 1.0, 2026-12-12) ──────────────────────────────────────────────────────────
# A change here is an amendment: bump "version", add a CHANGELOG line, re-run, keep both results. The test that
# pins the hash says so when it fails. See docs/SOP/DECOMPOSER.md.
RULES = _freeze({
    "version": "1.0",
    "frozen": "2026-12-12",
    "outcomes": list(OUTCOMES),
    "scope": {
        "referee": "eval/face_routes.json, the village's labelled questions, matched by faces.scope_fires",
        FITS: "fires on at least one question labelled for its own face, and on none that is not",
        ELSEWHERE: "fires on no question labelled for its own face; every question it fires on is labelled "
                   "for one same other face",
        NOWHERE: "fires on no question labelled for its own face; the questions it fires on share no face",
        UNKNOWN: "fires on no labelled question (untested), or on its own face's and another's (contested)",
    },
    "shelf": {
        "referee": "the village walk's count of the cards each shelf name holds (data/village.json)",
        FITS: "holds at least one card",
        NOWHERE: "holds no card",
        UNKNOWN: "no walk to read, a walk older than village_max_age_seconds, or a name the walk did not count",
    },
    "path": {
        "referee": "the village walk's count of the cards each card path holds (data/village.json)",
        FITS: "holds at least one card",
        NOWHERE: "holds no card",
        UNKNOWN: "no walk to read, a walk too old, or a path the walk could not walk",
    },
    "want": {
        "referee": "a person",
        "rule": "age never decomposes a want. Whether its gap is still open needs a reader of answers, which "
                "the keeping does not have; a person returns a want through the want list (close or drop). "
                "Until then its fit is unknown.",
    },
    "village_max_age_seconds": 2 * 24 * 3600,
    "thin_referee_max_questions": 1,
    "evidence_kinds": [LABELS, STRUCTURE, RULING],
    "floor_min_kinds": 2,
    "witness_min_judges": 2,
    "model_judge": {"min_shared_rulings": 20, "min_agreement": 0.9},
    "wait_seconds": {SCOPE: 3600, SHELF: 24 * 3600, PATH: 24 * 3600, "canon": 7 * 24 * 3600},
    "protected": {
        "kinds": list(ticket.PROTECTED),
        "shelves": ["scripture", "greek_nt", "hebrew_ot"],
        "scope_words": "every word the crisis gate (ask.is_crisis) takes as a cry",
    },
})


def rules_hash(rules: Any = RULES) -> str:
    body = json.dumps(_thaw(rules), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


class Refusal(Exception):
    """The round cannot be judged truthfully. Said out loud, and the exit code says so."""


FiresFn = Callable[[List[str]], Dict[str, Dict[str, Any]]]
CrisisFn = Callable[[str], bool]


# ── the inputs ───────────────────────────────────────────────────────────────────────────────────────────

def questions(path: Path = BATTERY) -> List[Dict[str, Any]]:
    """The village's labelled questions: [{"text", "faces": [face ids]}]. Ours, never a visitor's."""
    try:
        with open(path, encoding="utf-8") as fh:
            rows = json.load(fh).get("routes") or []
    except (OSError, ValueError) as e:
        raise Refusal(f"the labelled questions could not be read ({path.name}): {e}")
    return [{"text": str(r.get("text") or ""), "faces": [str(f) for f in (r.get("faces") or [])]}
            for r in rows if isinstance(r, dict) and str(r.get("text") or "").strip()]


def read_village(path: Path) -> Optional[Dict[str, Any]]:
    """The village walk's last report, or None when there is none to read. A torn file is None too:
    the shelf names it would have judged become unknown, never misfits."""
    try:
        with open(path, encoding="utf-8") as fh:
            rep = json.load(fh)
    except (OSError, ValueError):
        return None
    return rep if isinstance(rep, dict) and isinstance(rep.get("faces"), list) else None


def read_bench(data_dir: Path) -> Tuple[Dict[str, str], List[str]]:
    """The judges: id -> "person" | "model". A bench that is absent is empty; a line that cannot be read is
    named, and its judge does not sit."""
    path = data_dir / "decomposer" / "bench.json"
    problems: List[str] = []
    if not path.exists():
        return {}, problems
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return {}, [f"bench.json could not be read: {e}"]
    judges: Dict[str, str] = {}
    for j in (data.get("judges") or []) if isinstance(data, dict) else []:
        jid = str((j or {}).get("id") or "").strip() if isinstance(j, dict) else ""
        kind = (j or {}).get("kind") if isinstance(j, dict) else None
        if not jid or kind not in (PERSON, MODEL):
            problems.append(f"a judge without an id or a kind of person or model: {j!r}"[:160])
            continue
        if jid in judges:
            problems.append(f"judge {jid} is named twice; the first stands")
            continue
        judges[jid] = kind
    return judges, problems


def read_ballots(data_dir: Path) -> Tuple[List[Dict[str, Any]], List[str]]:
    """The rulings, one a line. A line that is not a ruling is skipped and counted, never fatal."""
    path = data_dir / "decomposer" / "ballots.jsonl"
    out: List[Dict[str, Any]] = []
    problems: List[str] = []
    if not path.exists():
        return out, problems
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                b = json.loads(line)
            except ValueError:
                problems.append(f"ballots line {n} is not JSON")
                continue
            ok = (isinstance(b, dict) and str(b.get("unit") or "").strip() and str(b.get("judge") or "").strip()
                  and b.get("ruling") in (FITS, ELSEWHERE, NOWHERE, DRAFT)
                  and isinstance(b.get("at"), (int, float)) and not isinstance(b.get("at"), bool)
                  and (b.get("ruling") != ELSEWHERE or str(b.get("to") or "").strip()))
            if not ok:
                problems.append(f"ballots line {n} is not a ruling (unit, judge, ruling, at; `to` for {ELSEWHERE})")
                continue
            out.append({"unit": str(b["unit"]), "judge": str(b["judge"]), "ruling": b["ruling"],
                        "to": str(b.get("to") or "") or None, "at": float(b["at"])})
    return out, problems


# ── the referee: scope words, by the labelled questions ──────────────────────────────────────────────────

def _crisis_default() -> CrisisFn:
    from concordance import ask              # the one crisis test, called and never copied
    return ask.is_crisis


def _protected_word(word: str, crisis_fn: CrisisFn) -> Optional[str]:
    try:
        return "the crisis gate takes it as a cry" if crisis_fn(word) else None
    except Exception as e:  # noqa: BLE001 — a gate that cannot be asked holds the part back: fail closed
        return f"the crisis gate could not be asked ({type(e).__name__}); held back, fail closed"


def judge_scope(rows: List[Dict[str, Any]], registry: Dict[str, Dict[str, Any]], fires_fn: FiresFn,
                crisis_fn: CrisisFn, masked_fn: Callable[[str], bool] = lambda _u: False) -> List[Dict[str, Any]]:
    """Every scope word of every face, judged by the questions the village labelled. The match is the faces' own
    (`fires_fn` is faces.scope_fires), called on one question at a time."""
    fired_on: List[set] = []
    for r in rows:
        fired_on.append({uid for uid, v in (fires_fn([r["text"]]) or {}).items() if int(v.get("fires") or 0) > 0})
    units: List[Dict[str, Any]] = []
    for fid, f in registry.items():
        for word in f.get("scope") or []:
            uid = f"{fid}|{word}"
            own = [rows[i]["text"] for i, s in enumerate(fired_on) if uid in s and fid in rows[i]["faces"]]
            other = [rows[i] for i, s in enumerate(fired_on) if uid in s and fid not in rows[i]["faces"]]
            to: List[str] = []
            if own and not other:
                outcome, reason = FITS, f"fires on {len(own)} of its own face's questions and on no other"
            elif not own and not other:
                outcome, reason = UNKNOWN, "untested: no labelled question says it"
            elif own and other:
                outcome, reason = UNKNOWN, (f"contested: it fires on {len(own)} of its own face's questions and on "
                                            f"{len(other)} labelled for another")
            else:
                common = set(other[0]["faces"])
                for r in other[1:]:
                    common &= set(r["faces"])
                common.discard(fid)
                if common:
                    to = sorted(common)
                    outcome, reason = ELSEWHERE, (f"fires on none of its own face's questions; all {len(other)} it "
                                                  f"fires on are labelled for {', '.join(to)}")
                else:
                    outcome, reason = NOWHERE, (f"fires on none of its own face's questions; the {len(other)} it "
                                                f"fires on share no face")
            units.append({
                "id": f"{SCOPE}:{uid}", "kind": SCOPE, "face": fid, "name": word,
                "outcome": outcome, "reason": reason, "to": to,
                "evidence": ({"own": own, "other": [{"text": r["text"], "faces": r["faces"]} for r in other]}
                             if (own or other) else {}),
                "kinds": [LABELS] if (own or other) else [],
                "protected": _protected_word(word, crisis_fn),
                "masked": bool(masked_fn(uid)),
            })
    return units


# ── the referee: shelf names and card paths, by the village walk's counts ────────────────────────────────

def _village_age(village: Optional[Dict[str, Any]], now: float) -> Optional[float]:
    if not village:
        return None
    try:
        return max(0.0, float(now) - float(village.get("at")))
    except (TypeError, ValueError):
        return None


def judge_structure(registry: Dict[str, Dict[str, Any]], village: Optional[Dict[str, Any]],
                    now: float) -> List[Dict[str, Any]]:
    """Every shelf name and card path the faces name, judged by the cards the village walk counted under it.
    The registry says what the parts ARE; the walk is only the evidence. No walk, or an old one: unknown."""
    age = _village_age(village, now)
    max_age = RULES["village_max_age_seconds"]
    blind: Optional[str] = None
    if village is None:
        blind = "no village walk to read (data/village.json)"
    elif age is None:
        blind = "the village walk carries no time"
    elif age > max_age:
        blind = f"the village walk is {age / 3600:.0f} h old; past {max_age // 3600} h it is not read"
    lines = {ln.get("id"): ln for ln in (village or {}).get("faces") or [] if isinstance(ln, dict)}
    protected_shelves = set(RULES["protected"]["shelves"])
    units: List[Dict[str, Any]] = []
    for fid, f in registry.items():
        line = lines.get(fid) or {}
        unfed = line.get("unfed")
        for kind, names, counts in ((SHELF, f.get("shelves") or [], line.get("shelves") or {}),
                                    (PATH, f.get("paths") or [], line.get("paths") or {})):
            for name in sorted(names):
                n = counts.get(name) if isinstance(counts, dict) else None
                kinds: List[str] = []
                evidence: Dict[str, Any] = {}
                if blind:
                    outcome, reason = UNKNOWN, blind
                elif not isinstance(n, int) or isinstance(n, bool):
                    outcome, reason = UNKNOWN, ("the walk did not count it" if kind == SHELF
                                                else "the walk could not walk it")
                elif n > 0:
                    outcome, reason = FITS, f"holds {n:,} cards"
                    kinds, evidence = [STRUCTURE], {"cards": n}
                else:
                    outcome, reason = NOWHERE, "holds no card"
                    kinds, evidence = [STRUCTURE], {"cards": 0}
                    if isinstance(unfed, int) and unfed > 0:
                        # the face's own labelled questions came up short as well: a second kind of evidence
                        kinds.append(LABELS)
                        evidence["questions_unfed"] = unfed
                units.append({
                    "id": f"{kind}:{fid}|{name}", "kind": kind, "face": fid, "name": name,
                    "outcome": outcome, "reason": reason, "to": [], "evidence": evidence, "kinds": kinds,
                    "protected": ("Scripture's shelf" if kind == SHELF and name in protected_shelves else None),
                    "masked": False,
                })
    return units


# ── wants: a person is the referee ───────────────────────────────────────────────────────────────────────

def judge_wants(folded: Dict[str, Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """Every live want is unknown, by rule: nothing here can read whether a card now answers it, and age decides
    nothing. A want with options waits on a person; that is the question it raises."""
    units: List[Dict[str, Any]] = []
    returned = {"closed": 0, "dropped": 0}
    for wid in sorted(folded):
        w = folded[wid] or {}
        state = w.get("state")
        if state in returned:
            returned[state] += 1
            continue
        if state not in ("open", "options_ready"):
            continue
        n = len(w.get("options") or [])
        if state == "options_ready":
            reason = f"{n} option(s) wait for a person to choose one, or to drop the want"
        else:
            reason = "the hive is still digging; nothing to choose yet"
        if w.get("plane") == "agent":
            reason += "; opened by an agent, it waits for a person to second it"
        units.append({"id": f"{WANT}:{wid}", "kind": WANT, "face": None, "name": str(w.get("query") or ""),
                      "outcome": UNKNOWN, "reason": reason, "to": [], "evidence": {"options": n},
                      "kinds": [], "protected": None, "masked": False, "state": state})
    return units, returned


# ── the bench ────────────────────────────────────────────────────────────────────────────────────────────

def _latest(ballots: Iterable[Dict[str, Any]]) -> Dict[Tuple[str, str], Dict[str, Any]]:
    """(unit, judge) -> that judge's latest ballot on that unit. A judge counts once on a part, however often
    it rules: independence is two judges, not two lines."""
    out: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for b in sorted(ballots, key=lambda b: b["at"]):
        out[(b["unit"], b["judge"])] = b
    return out


def calibration(ballots: List[Dict[str, Any]], judges: Dict[str, str],
                exclude: Optional[str] = None) -> Dict[str, Dict[str, Any]]:
    """For each model judge: on how many parts it and the people both ruled, and how often it said what the people
    said. Measured from the ballots, never declared: a judge that says it is calibrated is not thereby calibrated.
    `exclude` leaves one part out: a model's agreement on the part being judged never calibrates it for that part,
    or it would vouch for itself."""
    latest = _latest(b for b in ballots if b["ruling"] != DRAFT and b["unit"] != exclude)
    people: Dict[str, set] = {}
    for (unit, jid), b in latest.items():
        if judges.get(jid) == PERSON:
            people.setdefault(unit, set()).add((b["ruling"], b["to"]))
    need = RULES["model_judge"]
    out: Dict[str, Dict[str, Any]] = {}
    for jid, kind in judges.items():
        if kind != MODEL:
            continue
        shared = agree = 0
        for (unit, j), b in latest.items():
            if j != jid or unit not in people or len(people[unit]) != 1:
                continue                     # the people split on it: no answer to agree with
            shared += 1
            agree += 1 if (b["ruling"], b["to"]) in people[unit] else 0
        share = (agree / shared) if shared else None
        out[jid] = {"shared": shared, "agree": agree, "agreement": round(share, 4) if share is not None else None,
                    "counts": bool(shared >= need["min_shared_rulings"] and share is not None
                                   and share >= need["min_agreement"])}
    return out


def counted(unit_id: str, ballots: List[Dict[str, Any]],
            judges: Dict[str, str]) -> Tuple[List[Dict[str, Any]], List[str]]:
    """The rulings on one part that count, and why each of the others does not. A model is measured on every
    part but this one."""
    drafted = {b["judge"] for b in ballots if b["unit"] == unit_id and b["ruling"] == DRAFT}
    rulings: List[Dict[str, Any]] = []
    set_aside: List[str] = []
    for (unit, jid), b in sorted(_latest(b for b in ballots if b["ruling"] != DRAFT).items()):
        if unit != unit_id:
            continue
        if jid not in judges:
            set_aside.append(f"{jid}: not on the bench")
        elif jid in drafted:
            set_aside.append(f"{jid}: drafted this part, and a judge never judges its own draft")
        elif judges[jid] == MODEL and not (calibration(ballots, judges, exclude=unit_id).get(jid) or {}).get("counts"):
            set_aside.append(f"{jid}: a model whose agreement with people is not yet measured enough")
        else:
            rulings.append(b)
    return rulings, set_aside


def _agreed(rulings: List[Dict[str, Any]]) -> Optional[Tuple[str, Optional[str]]]:
    """The bench's ruling: the one ruling every counted judge gave, when at least witness_min gave it."""
    said = {(r["ruling"], r["to"]) for r in rulings}
    if len(rulings) >= RULES["witness_min_judges"] and len(said) == 1:
        return next(iter(said))
    return None


# ── the referee's gates: the Conductor's, as a decomposer profile ────────────────────────────────────────

def run_gates(unit: Dict[str, Any], proposal: Dict[str, Any], rulings: List[Dict[str, Any]],
              now: float) -> Dict[str, Any]:
    """INPUT -> RED -> FLOOR -> WITNESS -> WAIT, halting at the first that does not pass (conductor/reference.py).
    Every gate fails closed. PASS through all five means ready for the owner's yes, and nothing more."""
    agree = [r for r in rulings if (r["ruling"], r["to"]) == (proposal["ruling"], proposal.get("to"))]
    differ = [r for r in rulings if r not in agree]
    # the referee's evidence counts for the proposal only when the referee said the same thing: the same outcome,
    # and for a move, a face it named (a move it left open between faces is the bench's to name)
    referee_backs = (unit["outcome"] == proposal["ruling"]
                     and (proposal["ruling"] != ELSEWHERE or proposal.get("to") is None
                          or proposal.get("to") in unit["to"]))
    kinds = set(unit["kinds"] if referee_backs else []) | ({RULING} if agree else set())

    def input_gate() -> Tuple[Verdict, str]:
        if not unit["evidence"] and not agree:
            return Verdict.HALT, "INPUT: no evidence for it; it cannot be judged, fail closed"
        return Verdict.PASS, "evidence present"

    def red_gate() -> Tuple[Verdict, str]:
        if unit["protected"]:
            return Verdict.HALT, f"RED: never a unit ({unit['protected']})"
        return Verdict.PASS, "RED holds"

    def floor_gate() -> Tuple[Verdict, str]:
        need = RULES["floor_min_kinds"]
        if len(kinds) < need:
            have = ", ".join(sorted(kinds)) or "none"
            return Verdict.HALT, f"FLOOR: {len(kinds)} kind of evidence ({have}); decision-grade needs {need}"
        return Verdict.PASS, f"FLOOR holds ({', '.join(sorted(kinds))})"

    def witness_gate() -> Tuple[Verdict, str]:
        need = RULES["witness_min_judges"]
        if differ:
            return Verdict.WAIT, (f"WITNESS: the judges split ({len(agree)} for, {len(differ)} otherwise); "
                                  f"it goes up to the owner")
        if len(agree) < need:
            return Verdict.WAIT, f"WITNESS: {len(agree)} of {need} judges"
        return Verdict.PASS, f"WITNESS holds ({len(agree)} judges)"

    def wait_gate() -> Tuple[Verdict, str]:
        window = RULES["wait_seconds"][unit["kind"]]
        since = now - max(r["at"] for r in agree)
        if since < window:
            return Verdict.HOLD, f"WAIT: {(window - since) / 3600:.1f} h of its {window // 3600} h window left"
        return Verdict.PASS, "WAIT holds"

    verdicts: Dict[str, Dict[str, str]] = {}
    tripped = None
    for name, gate in (("INPUT", input_gate), ("RED", red_gate), ("FLOOR", floor_gate),
                       ("WITNESS", witness_gate), ("WAIT", wait_gate)):
        verdict, reason = gate()
        verdicts[name] = {"verdict": verdict.value, "reason": reason}
        if verdict is not Verdict.PASS:
            tripped = name
            break
    status = {None: "ready for the owner's yes", "INPUT": "no evidence: untouched", "RED": "protected: never a unit",
              "FLOOR": "needs a second kind of evidence", "WITNESS": "waits on the judges",
              "WAIT": "waiting out its window"}[tripped]
    return {"verdicts": verdicts, "tripped": tripped, "status": status}


# ── what each part feeds ─────────────────────────────────────────────────────────────────────────────────

def _face_name(registry: Dict[str, Dict[str, Any]], fid: Optional[str]) -> str:
    return str((registry.get(fid) or {}).get("name") or fid or "")


def substrate(unit: Dict[str, Any], registry: Dict[str, Dict[str, Any]]) -> List[Dict[str, str]]:
    """Where a part that does not fit, or that the referee cannot see, becomes food. Nothing here is done; each
    item names who grows from it and what it is given."""
    face, name, uid = _face_name(registry, unit.get("face")), unit["name"], unit["id"]
    out: List[Dict[str, str]] = []
    kind, outcome = unit["kind"], unit["outcome"]
    if kind == SCOPE and outcome == UNKNOWN and unit["kinds"]:
        out.append({"feeds": "bench", "from": uid,
                    "what": f"does '{name}' belong to {face}? It fires on another face's questions too"})
    elif kind == SCOPE and outcome == UNKNOWN:
        out.append({"feeds": "battery", "from": uid,
                    "what": f"a labelled question for {face} that says '{name}'"})
    elif kind == SCOPE and outcome == ELSEWHERE:
        for to in unit["to"]:
            out.append({"feeds": f"face:{to}", "from": uid,
                        "what": f"'{name}' fires only on {_face_name(registry, to)}'s questions"})
    elif kind == SCOPE and outcome == NOWHERE:
        out.append({"feeds": "ticket", "from": uid,
                    "what": f"'{name}' fires only where it is wrong: a mask candidate by fit (SOP-14)"})
    elif kind in (SHELF, PATH) and outcome == NOWHERE:
        what = "shelf" if kind == SHELF else "card path"
        out.append({"feeds": "forage", "from": uid,
                    "what": f"{face} looks for the {what} '{name}', and nothing holds it"})
        out.append({"feeds": f"face:{unit['face']}", "from": uid,
                    "what": f"{face}'s {what} '{name}' frees its slot"})
    elif kind == WANT and unit.get("state") == "options_ready":
        out.append({"feeds": "bench", "from": uid,
                    "what": f"choose among the options for '{name[:80]}', or drop the want"})
    return out


# ── the round ────────────────────────────────────────────────────────────────────────────────────────────

def judge(rows: List[Dict[str, Any]], registry: Dict[str, Dict[str, Any]], fires_fn: FiresFn,
          village: Optional[Dict[str, Any]], folded_wants: Dict[str, Dict[str, Any]],
          judges: Dict[str, str], ballots: List[Dict[str, Any]], now: float,
          crisis_fn: CrisisFn, masked_fn: Callable[[str], bool] = lambda _u: False,
          previous: Optional[Dict[str, Any]] = None, problems: Iterable[str] = ()) -> Dict[str, Any]:
    """The round itself, pure but for the functions it is handed. Raises Refusal when it cannot be true."""
    if not rows:
        raise Refusal("no labelled questions were given: the referee would be blind to every word")
    if not registry:
        raise Refusal("the village has no faces to judge")
    strangers = sorted({f for r in rows for f in r["faces"]} - set(registry))
    if strangers:
        raise Refusal(f"the questions are labelled for faces that do not exist: {strangers}")

    units = judge_scope(rows, registry, fires_fn, crisis_fn, masked_fn)
    units += judge_structure(registry, village, now)
    want_units, returned = judge_wants(folded_wants)
    units += want_units

    calib = calibration(ballots, judges)
    known = {u["id"] for u in units}
    proposals: List[Dict[str, Any]] = []
    held_back: List[Dict[str, Any]] = []
    cases: List[Dict[str, Any]] = []
    for u in units:
        if u["kind"] == WANT:
            # a want is returned through the want list (close or drop), by a named person; a ballot is not that
            ruled = any(b["unit"] == u["id"] for b in ballots)
            u["bench"] = {"rulings": 0, "agreed": None,
                          "set_aside": ["a want is returned through the want list (close or drop), not by ballot"]
                          if ruled else []}
            continue
        rulings, set_aside = counted(u["id"], ballots, judges)
        bench = _agreed(rulings)
        u["bench"] = {"rulings": len(rulings), "set_aside": set_aside,
                      "agreed": ({"ruling": bench[0], "to": bench[1]} if bench else None)}
        if bench and (bench[0] != u["outcome"] or (bench[0] == ELSEWHERE and bench[1] not in u["to"])):
            cases.append({"unit": u["id"], "referee": u["outcome"], "bench": bench[0], "to": bench[1],
                          "what": "the bench ruled otherwise than the referee: a labelled question would teach it"})
        wanted: Optional[Tuple[str, Optional[str]]] = None
        if bench and bench[0] in MISFITS:
            wanted = bench
        elif not bench and u["outcome"] in MISFITS:
            wanted = (u["outcome"], u["to"][0] if len(u["to"]) == 1 else None)
        if wanted is None:
            continue
        proposal = {"unit": u["id"], "kind": u["kind"], "face": u["face"], "name": u["name"],
                    "ruling": wanted[0], "to": wanted[1], "from": "bench" if bench else "referee",
                    "candidates": list(u["to"])}
        proposal.update(run_gates(u, proposal, rulings, now))
        (held_back if proposal["tripped"] == "RED" else proposals).append(proposal)
    stray = sorted({b["unit"] for b in ballots} - known)

    for u in units:
        u["substrate"] = [] if u["protected"] else substrate(u, registry)

    by_kind: Dict[str, Dict[str, int]] = {}
    for k in KINDS:
        ks = [u for u in units if u["kind"] == k]
        by_kind[k] = {"units": len(ks), **{o: sum(1 for u in ks if u["outcome"] == o) for o in OUTCOMES}}
        by_kind[k]["measured"] = by_kind[k]["units"] - by_kind[k][UNKNOWN]
    total = len(units)
    measured = sum(1 for u in units if u["outcome"] != UNKNOWN)
    fits = sum(1 for u in units if u["outcome"] == FITS)
    fit_share = round(fits / measured, 4) if measured else None
    seen_share = round(measured / total, 4) if total else None

    labelled: Dict[str, int] = {fid: 0 for fid in registry}
    for r in rows:
        for fid in r["faces"]:
            labelled[fid] += 1
    thin = sorted(fid for fid, n in labelled.items() if n <= RULES["thin_referee_max_questions"])

    def delta(key: str) -> Optional[float]:
        prev = (previous or {}).get(key)
        cur = {"fit_share": fit_share, "seen_share": seen_share}[key]
        return round(cur - prev, 4) if isinstance(prev, (int, float)) and cur is not None else None

    feeds: Dict[str, int] = {}
    for u in units:
        for s in u["substrate"]:
            head = s["feeds"].split(":")[0]
            feeds[head] = feeds.get(head, 0) + 1
    for fid in thin:
        feeds["battery"] = feeds.get("battery", 0) + 1

    status_count: Dict[str, int] = {}
    for p in proposals:
        status_count[p["status"]] = status_count.get(p["status"], 0) + 1
    age = _village_age(village, now)
    return {
        "at": int(now),
        "rules": {"version": RULES["version"], "sha256": rules_hash()},
        "inputs": {
            "labelled_questions": len(rows),
            "faces": len(registry),
            "village": ({"at": village.get("at"), "age_hours": round(age / 3600, 1) if age is not None else None}
                        if village else None),
            "wants_live": len(want_units), "wants_returned": returned,
            "bench": {"judges": dict(sorted(judges.items())), "ballots": len(ballots),
                      "calibration": calib, "stray_ballots": stray},
            "problems": list(problems),
        },
        "health": {
            "units": total, "measured": measured, "fits": fits,
            "fit_share": fit_share, "seen_share": seen_share,
            "trend": {"fit_share": delta("fit_share"), "seen_share": delta("seen_share")},
            "by_kind": by_kind,
            "labelled_by_face": labelled, "thin_referee": thin,
        },
        "proposals": proposals,
        "proposal_status": status_count,
        "held_back": held_back,
        "cases": cases,
        "feeds": dict(sorted(feeds.items())),
        "units": units,
    }


def summary(rep: Dict[str, Any]) -> str:
    """One line: the fit share with its denominator FIRST, then how much the referee can see, then what waits.
    It is what the hive keeps, and the hive cuts at 110."""
    h = rep["health"]
    ready = rep["proposal_status"].get("ready for the owner's yes", 0)
    return (f"fit {h['fits']}/{h['measured']} of what the referee sees · sees {h['measured']} of {h['units']} parts"
            f" · {len(rep['proposals'])} proposed, {ready} ready for a yes")[:SUMMARY_WIDTH]


def _pct(x: Optional[float]) -> str:
    return "—" if x is None else f"{100 * x:.0f}%"


def show(rep: Dict[str, Any], registry: Dict[str, Dict[str, Any]]) -> None:
    i, h = rep["inputs"], rep["health"]
    v = i["village"]
    print("THE DECOMPOSER — what fits, what fits elsewhere, what fits nowhere")
    print("  read-only: it proposes and never cuts; nothing is moved, masked, removed or sealed")
    print(f"  rules v{rep['rules']['version']} ({rep['rules']['sha256'][:12]}) · {i['labelled_questions']} labelled "
          f"questions · village walk {('%s h old' % v['age_hours']) if v else 'absent'} · bench: "
          f"{len(i['bench']['judges'])} judges, {i['bench']['ballots']} ballots\n")
    print(f"  {'part':<7} {'parts':>6} {'seen':>6} {'fits':>6} {'elsewhere':>10} {'nowhere':>8} {'unknown':>8}")
    for k in KINDS:
        b = h["by_kind"][k]
        print(f"  {k:<7} {b['units']:>6} {b['measured']:>6} {b[FITS]:>6} {b[ELSEWHERE]:>10} {b[NOWHERE]:>8} "
              f"{b[UNKNOWN]:>8}")
    t = h["trend"]
    trend = ("" if t["fit_share"] is None else
             f" · since the last round: fit {t['fit_share']:+.1%}, seen {t['seen_share']:+.1%}")
    print(f"\n  health: {h['fits']} of the {h['measured']} parts the referee can see fit ({_pct(h['fit_share'])}); "
          f"it sees {h['measured']} of {h['units']} ({_pct(h['seen_share'])}){trend}")
    if h["thin_referee"]:
        thin = ", ".join(f"{_face_name(registry, f)} ({h['labelled_by_face'][f]})" for f in h["thin_referee"])
        print(f"  a thin referee: {thin} labelled question(s)")
    if rep["proposals"]:
        print(f"\n  {len(rep['proposals'])} proposal(s):")
        for p in rep["proposals"]:
            to = f" → {p['to']}" if p.get("to") else ""
            print(f"    {p['unit']}: {p['ruling']}{to} — {p['status']}")
    else:
        print("\n  no proposals: no part the referee can see is a misfit")
    for p in rep["held_back"]:
        print(f"  held back: {p['unit']} — {p['verdicts']['RED']['reason']}")
    if rep["cases"]:
        print(f"  {len(rep['cases'])} case(s) for the rulebook, where the bench ruled otherwise than the referee")
    if i["bench"]["stray_ballots"]:
        print(f"  {len(i['bench']['stray_ballots'])} ballot(s) name parts that do not exist")
    for msg in i["problems"]:
        print(f"  ! {msg}")
    feeds = " · ".join(f"{k} {n}" for k, n in rep["feeds"].items()) or "nothing"
    print(f"\n  what the parts would feed: {feeds}")
    print("  'unknown' is never a reason to cut: it is a part the referee cannot see, and a question.")


# ── the record ───────────────────────────────────────────────────────────────────────────────────────────

def _data_dir() -> Path:
    d = os.environ.get("CONCORDANCE_DATA_DIR", "").strip()
    return Path(d) if d else ROOT / "data"


def history(data_dir: Path) -> Ledger:
    """The rounds so far, as the Conductor's hash chain. A chain that does not verify is refused, never extended:
    a trend read off a history someone changed is a trend someone chose."""
    ledger = Ledger()
    path = data_dir / "decomposer_history.jsonl"
    if path.exists():
        with open(path, encoding="utf-8") as fh:
            for n, line in enumerate(fh, 1):
                if not line.strip():
                    continue
                try:
                    ledger.entries.append(json.loads(line))
                except ValueError:
                    raise Refusal(f"the decomposer's history is torn at line {n}")
        if not ledger.verify_chain():
            raise Refusal("the decomposer's history does not verify: its hash chain is broken")
    return ledger


def previous(data_dir: Path) -> Optional[Dict[str, Any]]:
    """The last round's health, for the trend; None when there is none, or none that verifies."""
    try:
        ledger = history(data_dir)
    except Refusal:
        return None
    return (ledger.entries[-1].get("body") or {}) if ledger.entries else None


def record(rep: Dict[str, Any], data_dir: Path) -> Path:
    """The report, whole; and one line of hash-chained history. Nothing else is written."""
    ledger = history(data_dir)                 # refuses before anything is written
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / "decomposer.json"
    tmp = data_dir / "decomposer.json.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(rep, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)
    h = rep["health"]
    ledger.append("ROUND", {
        "at": rep["at"], "rules": rep["rules"]["version"], "rules_sha256": rep["rules"]["sha256"],
        "units": h["units"], "measured": h["measured"], "fits": h["fits"],
        "fit_share": h["fit_share"], "seen_share": h["seen_share"],
        "by_kind": {k: {o: v[o] for o in OUTCOMES} for k, v in h["by_kind"].items()},
        "proposals": len(rep["proposals"]), "ready": rep["proposal_status"].get("ready for the owner's yes", 0),
        "cases": len(rep["cases"]), "thin_referee": h["thin_referee"],
    })
    with open(data_dir / "decomposer_history.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(ledger.entries[-1], ensure_ascii=False, sort_keys=True) + "\n")
    return path


# ── the live inputs ──────────────────────────────────────────────────────────────────────────────────────

def _live(data_dir: Path) -> Tuple[Dict[str, Dict[str, Any]], FiresFn, Dict[str, Dict[str, Any]], CrisisFn,
                                   Callable[[str], bool]]:
    """The registry, the faces' own scope match, the want list folded, the crisis test and the ticket in force.
    No search and no keeping: none of these loads a card. The want list and the ticket find their files by the
    data directory in the environment; it is pointed at this round's for the two reads and put back after, so the
    process is left as it was found."""
    from concordance import faces, wants
    before = os.environ.get("CONCORDANCE_DATA_DIR")
    os.environ["CONCORDANCE_DATA_DIR"] = str(data_dir)
    try:
        folded = wants.fold()
        ticket.reset_cache()
        masked = set(((ticket.current() or {}).get("masked") or {}).get("scope") or [])
    finally:
        if before is None:
            os.environ.pop("CONCORDANCE_DATA_DIR", None)
        else:
            os.environ["CONCORDANCE_DATA_DIR"] = before
        ticket.reset_cache()
    return faces.faces(), faces.scope_fires, folded, _crisis_default(), (lambda uid: uid in masked)


def main(argv: Optional[List[str]] = None, now: Optional[float] = None) -> int:
    ap = argparse.ArgumentParser(description="Judge each part of the village by its fit; propose, never cut.")
    ap.add_argument("--record", action="store_true",
                    help="write data/decomposer.json and append one line to data/decomposer_history.jsonl")
    ap.add_argument("--battery", default=str(BATTERY), help="the labelled questions (default: eval/face_routes.json)")
    ap.add_argument("--village", default="", help="the village walk's report (default: <data>/village.json)")
    args = ap.parse_args(argv)

    data_dir = _data_dir()
    now = time.time() if now is None else float(now)
    try:
        rows = questions(Path(args.battery))
        registry, fires_fn, folded, crisis_fn, masked_fn = _live(data_dir)
        village = read_village(Path(args.village) if args.village else data_dir / "village.json")
        judges, bench_problems = read_bench(data_dir)
        ballots, ballot_problems = read_ballots(data_dir)
        rep = judge(rows, registry, fires_fn, village, folded, judges, ballots, now, crisis_fn, masked_fn,
                    previous=previous(data_dir), problems=bench_problems + ballot_problems)
    except Refusal as e:
        print(f"REFUSING TO REPORT — {e}")
        return 2
    except Exception as e:  # noqa: BLE001 — a round that fell over is a hole, never a tidy table
        print(f"REFUSING TO REPORT — the round fell over: {type(e).__name__}: {e}")
        return 2

    show(rep, registry)
    if args.record:
        try:
            path = record(rep, data_dir)
        except Refusal as e:
            print(f"REFUSING TO RECORD — {e}")
            return 2
        print(f"  record -> {path}")
    print("  " + summary(rep))                 # the summary stays the LAST line: it is the one the hive copies
    return 0


if __name__ == "__main__":
    sys.exit(main())
