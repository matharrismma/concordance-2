"""Verifier framework — the deterministic computational checks.

A verifier is a PURE function: it takes a spec and returns a VerifierResult.
No I/O, no LLM, no network. It either confirms the artifact's math/logic,
finds a mismatch, errors on malformed input, or declares itself not-applicable.

    CONFIRMED      — the artifact ran and agreed with the claim
    MISMATCH       — the artifact ran and contradicted the claim
    NOT_APPLICABLE — the relevant artifact was absent (verifier could not run)
    ERROR          — the artifact was present but malformed

Ported as-is from 1.0 — domain-neutral.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Literal, Optional, Sequence, Tuple, Union

VerifierStatus = Literal["CONFIRMED", "MISMATCH", "NOT_APPLICABLE", "ERROR"]


class PowerFloorRefused(BaseException):
    """A power past the bound, refused where sympy computes it, or sympy itself, refused in a process whose
    reads run in cells. A BaseException, so no `except Exception` in a verifier or in sympy can catch it and
    read it as an answer. Only what runs the verifiers for a caller catches it: derivation._call_with_timeout,
    on its thread and across a cell's wall, and engine._run_validation. Each reads the claim as not checkable:
    never HOLDS, never BROKEN. Anywhere else it passes every handler and the connection closes with no answer,
    which is the wall failing closed."""


class NeedsTheKeeping(BaseException):
    """A read in a cell reached for the keeping, which only the front holds. A BaseException beside
    PowerFloorRefused, so a verifier's `except Exception` cannot read it as a miss: the cell answers with it
    and the front runs the read again on its own thread path, where the keeping is."""


@dataclass(frozen=True)
class VerifierResult:
    name: str
    status: VerifierStatus
    detail: str = ""
    data: Optional[Dict[str, Any]] = None

    @property
    def passed(self) -> bool:
        return self.status == "CONFIRMED"

    @property
    def failed(self) -> bool:
        return self.status in ("MISMATCH", "ERROR")

    @property
    def applicable(self) -> bool:
        return self.status != "NOT_APPLICABLE"


def na(name: str, reason: str = "no artifact provided",
       data: Optional[Dict[str, Any]] = None) -> VerifierResult:
    return VerifierResult(name=name, status="NOT_APPLICABLE", detail=reason, data=data)


def not_settled(name: str, why: str, data: Optional[Dict[str, Any]] = None) -> VerifierResult:
    """NO VERDICT ON A CLAIM THAT WAS READ AND COULD NOT BE SETTLED: nothing here holds the answer, or what holds it does
    not say it plainly. The step stays open beside another check's confirmation (derivation._reduce_domain_results): the
    right count of a word's letters does not confirm a count of its syllables nobody could look up. Pure."""
    return na(name, f"{why}: declined, not judged", dict(data or {}, not_settled={"why": why}))


def confirm(name: str, detail: str = "", data: Optional[Dict[str, Any]] = None) -> VerifierResult:
    return VerifierResult(name=name, status="CONFIRMED", detail=detail, data=data)


def mismatch(name: str, detail: str, data: Optional[Dict[str, Any]] = None) -> VerifierResult:
    return VerifierResult(name=name, status="MISMATCH", detail=detail, data=data)


def error(name: str, detail: str, data: Optional[Dict[str, Any]] = None) -> VerifierResult:
    return VerifierResult(name=name, status="ERROR", detail=detail, data=data)


def clamp_tol(spec: Dict[str, Any], key: str, default: float) -> float:
    """Caller-supplied tolerance, clamped: a caller may TIGHTEN a tolerance but never LOOSEN
    it past the verifier's default — otherwise an adversarial caller could widen the window to
    force a CONFIRMED on a value that is actually wrong. Missing/malformed -> the default."""
    try:
        v = spec.get(key)
        if v is None:
            return default
        return min(abs(float(v)), abs(default))
    except (TypeError, ValueError):
        return default


_LITERAL = re.compile(r"[-+]?(\d*)(?:\.(\d*))?(?:[eE]([-+]?\d+))?")


_SCALE_WORDS = {"thousand": 1e3, "million": 1e6, "billion": 1e9, "trillion": 1e12,
                "k": 1e3, "m": 1e6, "mn": 1e6, "b": 1e9, "bn": 1e9}


def literal_scale(literal: Any) -> Tuple[str, float]:
    """The number AS WRITTEN and its scale: "$29.3 million" -> ("29.3", 1e6); "$5k" -> ("5", 1e3);
    "41,600" -> ("41,600", 1.0). The literal keeps its own digits so stated_precision reads the figures the
    person gave, and the scale word becomes a factor (the failure report's H5: "$29.3 million" was read as 29.3).
    A one-letter scale (k, M, B, bn) counts only when attached to a $-number ("$29.3M"); a spaced "m" is metres."""
    import re
    s = str(literal or "").strip()
    m = re.match(r"^\$?\s*(-?\d[\d,]*(?:\.\d+)?)\s*(thousand|million|billion|trillion)\b", s, re.I)
    if m:
        return m.group(1), _SCALE_WORDS[m.group(2).lower()]
    m = re.match(r"^\$\s*(-?\d[\d,]*(?:\.\d+)?)(k|m|mn|b|bn)\b", s, re.I)
    if m:
        return m.group(1), _SCALE_WORDS[m.group(2).lower()]
    m = re.match(r"^\$?\s*(-?\d[\d,]*(?:\.\d+)?)", s)
    return (m.group(1) if m else s), 1.0


def stated_precision(literal: Any) -> Optional[Tuple[int, float]]:
    """(significant figures, half a unit in the last stated place) of a number AS THE PERSON WROTE IT.

    "9.81" -> (3, 0.005)   "5730" -> (3, 5.0)   "3.0e8" -> (2, 5e6)   "3e8" -> (1, 5e7)   "0.0025" -> (2, 5e-5)
    A bare integer's trailing zeros are NOT counted significant ("300000000" is one figure) — the
    conservative reading, so a round number never claims more precision than it shows. None when the
    literal is not a number. Pure."""
    s = str(literal if literal is not None else "").strip().replace(",", "").replace(" ", "").replace("$", "")
    m = _LITERAL.fullmatch(s)
    if not m or not (m.group(1) or m.group(2)):
        return None
    ip, fp, ex = m.group(1) or "", m.group(2), int(m.group(3) or 0)
    if fp is not None:                       # a decimal point was written: every written decimal counts
        digits = (ip + fp).lstrip("0")
        return (len(digits) if digits else 1, 0.5 * 10.0 ** (ex - len(fp)))
    core = ip.lstrip("0")
    if not core:
        return (1, 0.5 * 10.0 ** ex)
    stripped = core.rstrip("0")
    trailing = len(core) - len(stripped)
    return (len(stripped), 0.5 * 10.0 ** (ex + trailing))


_HEDGE_RE = None


def hedged_before(before: Any) -> bool:
    """True when the text just before a claimed number ends in a hedge word: about, approximately, roughly,
    around, nearly, almost, close to, circa, an estimated, ~ or ≈. Pure."""
    global _HEDGE_RE
    import re
    if _HEDGE_RE is None:
        _HEDGE_RE = re.compile(r"(?:\b(?:about|approximately|approx|roughly|around|nearly|almost|close\s+to|circa|"
                               r"ca|an?\s+estimated|on\s+the\s+order\s+of)\.?|[~≈])\s*$", re.I)
    return bool(_HEDGE_RE.search(str(before or "")[-32:]))


def stated_window(literal: Any, hedged: bool = False, unit_factor: float = 1.0) -> Optional[float]:
    """THE ONE TOLERANCE RULE for a claim stated in words (2026-10-08, the failure report H6: "about 10 years"
    passed for 10.29, a one-year miss passed, "approximately 300,000 km/s" and "1 mile is 1.6 km" were BROKEN —
    four windows, four rules). Now one:
      * two or more significant figures -> half a unit in the last stated place ("9.81" -> ±0.005);
      * a hedge word doubles that to a full unit ("about 9.81" -> ±0.01) and GRANTS the half-unit window to a
        one-figure claim that otherwise earns none ("about 10" -> ±5; "approximately 300,000 km/s" -> ±50,000);
      * nothing else widens it: a one-figure claim with no hedge ("10", "3e8") is judged exactly.
    `unit_factor` scales the window into the computed unit (km/s judged in m/s: 1000). None = no window."""
    sp = stated_precision(literal)
    if sp is None:
        return None
    try:
        f = abs(float(unit_factor)) or 1.0
    except (TypeError, ValueError):
        f = 1.0
    sig, half = sp
    if sig >= 2:
        return (2.0 * half if hedged else half) * f
    return half * f if hedged else None


def window_for(spec: Dict[str, Any], literal_key: str, default: float, unit_factor: float = 1.0,
               actual: Optional[float] = None) -> Tuple[float, Dict[str, Any]]:
    """The threshold a verifier compares against, and what to record about it. No literal in the spec (the
    structured door): the verifier's own `default`, and nothing recorded. A literal (the prose door): the stated
    window — or EXACT (float noise only) when a one-figure claim carries no hedge, because nothing but the
    figures and a hedge may widen a prose claim's window. `hedged` rides in the spec beside the literal
    (audit.extract sets it when a hedge word precedes the number in the quote)."""
    lit = spec.get(literal_key)
    if lit in (None, ""):
        return default, {}
    hedged = bool(spec.get("hedged"))
    w = stated_window(lit, hedged, unit_factor)
    sp = stated_precision(lit)
    # THE WINDOW IS THE SCALE OF THE QUANTITY, NEVER A FLAT FLOOR (2026-11-27). This was
    # `1e-9 * max(1.0, abs(actual))`, a flat ABSOLUTE 1e-9 for anything below 1, and TEN verifiers take
    # their default from here - physical_constants and units among them, whose quantities live far below 1
    # in SI. So "the elementary charge is 0 coulombs" HELD on the live public door: a one-figure literal
    # earns no stated window and fell onto a floor eleven orders wider than the charge itself.
    exact = 1e-9 * abs(float(actual)) if actual is not None else 1e-9
    info = {"stated_literal": str(lit), "stated_sigfigs": sp[0] if sp else None, "hedged": hedged,
            "stated_window": w if w is not None else 0.0,
            "rule": ("half a unit in the last stated place (two or more figures); a hedge word doubles it and "
                     "grants it to a one-figure claim; nothing else widens it")}
    return (w if w is not None else exact), info


def stated_tolerance_abs(literal: Any, unit_factor: float = 1.0) -> Optional[float]:
    """The absolute tolerance a claim EARNS from its own stated precision — half a unit in its last stated
    place, scaled to the verifier's unit by `unit_factor` (a claim in km/s judged in m/s: 1000) — or None
    when it earns none: an unreadable literal, or a single significant figure, so "3e8" or "300000000"
    never passes as the exact value. The claim's own literal is the ONLY thing that can widen a window;
    a caller never hands in a tolerance (cf. clamp_tol, which only ever tightens). (2026-10-07: "earth
    gravity is 9.81 m/s^2" was refused by a flat 1e-4 — right to every figure stated, called false.)"""
    sp = stated_precision(literal)
    if sp is None or sp[0] < 2:
        return None
    try:
        f = abs(float(unit_factor)) or 1.0
    except (TypeError, ValueError):
        f = 1.0
    return sp[1] * f


def leaves_a_claim_open(r: VerifierResult) -> bool:
    """Whether a claim was read and nothing here could settle it. Another check's confirmation does not confirm it."""
    return not r.applicable and bool((r.data or {}).get("not_settled"))


def is_claim(field: Any) -> bool:
    """Whether a packet's field states something to be checked, by its name (claimed_mass, gloss_claim, calories_claimed).
    How a claimed number was written (claimed_literal, claimed_mass_as_written) is not one: it only sets a window."""
    f = str(field).lower()
    return (f.startswith("claimed") or f.endswith(("_claim", "_claimed"))) and not f.endswith(("_literal", "_as_written"))


def _is_a_number(text: str) -> bool:
    try:
        return math.isfinite(float(text.replace(",", "").replace("$", "")))
    except ValueError:
        return False


# What a claim is swapped for, one after another: a number, and a text. No number at all, then more than any and less than
# any; no word at all (some checks strip it away, and are left with no claim), a word there is not, and a figure.
_SWAPS = ((math.nan, "\ufffd"), (math.inf, "qxzvk"), (-math.inf, "7"))


def _swapped(claim: Any, number: float, text: str) -> Any:
    """The same claim in kind, and not the one that was made: a yes for a no, `number` for a number, `text` for a text,
    and the like inside a list or an object. Its kind is kept because a check may turn away a word where a number belongs
    and still have nothing to say of a wrong number."""
    if isinstance(claim, bool):
        return not claim
    if isinstance(claim, (int, float)) or (isinstance(claim, str) and _is_a_number(claim)):
        return number
    if isinstance(claim, (list, tuple)):
        return [_swapped(x, number, text) for x in claim] or [text]
    if isinstance(claim, dict):
        return {k: _swapped(x, number, text) for k, x in claim.items()} or {text: text}
    return text


def _claims_in(node: Any, at: Tuple[Any, ...] = ()) -> Iterable[Tuple[Tuple[Any, ...], Any]]:
    """Every claim a packet makes, at whatever depth, as (where it sits, what is claimed)."""
    for k, v in node.items() if isinstance(node, dict) else enumerate(node):
        if isinstance(node, dict) and is_claim(k):
            if v is not None:
                yield (*at, k), v
        elif isinstance(v, (dict, list)):
            yield from _claims_in(v, (*at, k))


def _put(node: Any, at: Tuple[Any, ...], value: Any) -> Any:
    """The same packet with one thing in it replaced; what it was made from is untouched."""
    if not at:
        return value
    copied = dict(node) if isinstance(node, dict) else list(node)
    copied[at[0]] = _put(node[at[0]], at[1:], value)
    return copied


def claims_not_read(name: str, read: Callable[[Dict[str, Any]], Sequence[VerifierResult]], packet: Dict[str, Any],
                    found: Sequence[VerifierResult]) -> List[VerifierResult]:
    """A CLAIM IS CHECKED ONLY IF THE VERDICT RESTS ON IT (2026-12-10). A check that lacks an input does not run, and it
    said nothing of the claim it would have tested; beside another check's confirmation the packet held with that claim
    unread. Measured on every known-true packet with one claim made false and one other field taken out: 302 of 2,958 held, in 37 domains.

    So where everything that was decided is a confirmation, each claim is swapped for another and the packet is read
    again. Where the same checks still confirm whatever it was swapped for (_SWAPS), none of them read it. One swap would
    not do: "$5 is below the minimum wage" stands when $5 becomes what is no number, and falls when it becomes more.
    (Nor would taking the claim out: a check may confirm its law with no claim beside it, and still judge the one it is
    given.) Returns one not_settled naming those claims, or nothing."""
    decided = [(r.name, r.status) for r in found if r.applicable]
    if not decided or any(status != "CONFIRMED" for _, status in decided):
        return []

    def holds_anyway(swapped: Dict[str, Any]) -> bool:
        try:
            return [(r.name, r.status) for r in read(swapped) if r.applicable] == decided
        except Exception:  # noqa: BLE001 - it raises on the swapped claim, so it was read
            return False

    unread = [".".join(map(str, at[1:] or at)) for at, claim in _claims_in(packet)
              if all(holds_anyway(_put(packet, at, _swapped(claim, *swap))) for swap in _SWAPS)]
    if not unread:
        return []
    return [not_settled(name, f"{', '.join(map(str, unread))}: no check here could read "
                              f"{'it' if len(unread) == 1 else 'them'} with the fields given",
                        {"claims_not_read": unread})]


# A rule is (requirement, verify_fn). requirement is EITHER a sequence of keys that must ALL
# be present in the artifact, OR a callable(artifact)->bool for irregular conditions (or/
# is-not-None/non-empty). verify_fn is callable(artifact)->VerifierResult.
Requirement = Union[Sequence[str], Callable[[Dict[str, Any]], bool]]
Rule = Tuple[Requirement, Callable[[Dict[str, Any]], "VerifierResult"]]


def dispatch(packet: Dict[str, Any], artifact_key: str, rules: Iterable[Rule], *,
             domain: str, none_reason: str = "") -> List["VerifierResult"]:
    """Declarative run() driver — read ONE artifact, fire each matching rule, and apply
    UNIFORM present-vs-null handling: an absent artifact OR no rule firing yields exactly one
    na(domain, ...). This is behaviour-identical to the hand-written pattern

        art = packet.get(KEY) or {}
        if <keys present>: results.append(fn(art))   # for each rule
        if not results: results.append(na(domain, ...))

    but declarative and consistent, so every verifier reports "nothing applicable" the same
    way and a new check is one line in a rules table. A requirement is a tuple of required
    keys (ALL must be present) or a callable(artifact)->bool for or/is-not-None conditions."""
    art = packet.get(artifact_key) or {}
    out: List["VerifierResult"] = []
    for req, fn in rules:
        fires = req(art) if callable(req) else all(k in art for k in req)
        if fires:
            out.append(fn(art))
    if not out:
        out.append(na(domain, none_reason or f"no {artifact_key} artifacts present"))
    return out
