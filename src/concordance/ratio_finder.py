"""Find the simple whole-number ratios in the sky's measurements, and ask whether there are more than chance gives.

The data is data/sky_tones.json (src/concordance/music.py): NIST's persistent lines of neutral atoms, the
periods of Jupiter's moons (JPL) and of the planets (NASA). Within each group (one element's lines, the four
Galilean moons, the nine planets) every pair of tones is a ratio of two measured frequencies. A pair is a HIT
when its ratio lies within a tolerance of a simple ratio p : q (p > q, lowest terms, p no larger than a
chosen whole number), e.g. 2 : 1, 3 : 2, 5 : 4.

Chance is measured, not assumed (the null, as recurring_form.assay does it): each group's tones are replaced by
the same number of random tones spread evenly (on the log scale, which is how ratios add) over the same span,
the hits are counted the same way, many times over. p is the share of those random skies with at least as many
hits as the real one (with the usual +1 so it is never zero).

Unison (1 : 1) is left out on purpose: an atom's lines come in close pairs (sodium's two yellow lines are 0.1%
apart) from the fine structure of its levels, which says nothing about simple ratios and would swamp the count.

Hydrogen is the one place where whole numbers are exact and known: every Balmer line is 1/4 - 1/n^2 of one
constant (Rydberg), so any two lines are an exact ratio. A few come out small (H-delta : H-alpha = 8 : 5, which
the finder does count), most do not (H-beta : H-alpha = 27 : 20); all are checked separately, measured against
predicted.

Two levels of the table are left out on purpose. The Sun's ringing is one evenly spaced row of overtones
(134.9 uHz apart), so its ratios are n : m by construction, and random tones over its narrow span (about a
minor third) almost never reach a simple ratio, which would read as "more than chance" for no reason; the
levels tour reads it instead. The Milky Way's bar is known only to 149 cents, wider than any window here.

What this does not show: why a ratio is there, or that it means anything. A survived chance test says the
count is unusual for random tones over the same span; it does not say the ratio is a law, and with several
settings tried, one small p is roughly what chance alone would give.

Served by GET /music?scope=ratios and shown on site/sky.html (Listen, "Simple ratios").
"""
from __future__ import annotations

import bisect
import math
import random
from fractions import Fraction
from typing import Any, Dict, List, Sequence, Tuple

from . import music

HEADLINE = (6, 17)        # whole numbers up to 6 (the first six harmonics), within 17 cents (about 1%)
GRID = [(4, 10), (4, 17), (6, 10), (6, 17), (9, 10), (9, 17)]
TRIALS = 2000
SEED = 1

_CACHE: Dict[Tuple[int, int, int, int], Dict[str, Any]] = {}


def cents(r: float) -> float:
    return 1200.0 * math.log2(r)


def simple_ratios(max_term: int) -> List[Fraction]:
    """Every p : q in lowest terms with max_term >= p > q >= 1 (unison left out)."""
    return sorted({Fraction(p, q) for p in range(2, max_term + 1) for q in range(1, p)})


LEVELS = ("atoms", "moons", "planets")


def _groups() -> List[Dict[str, Any]]:
    """Every group of the counted levels as (level, group, tones), each tone with a label and its frequency."""
    out = []
    for lv in music._data()["levels"]:
        if lv["key"] not in LEVELS:
            continue
        for g in lv["groups"]:
            tones = []
            for t in g["tones"]:
                f = music.measured_hz(t)
                if "wl_A" in t:
                    label = f"{g['key']} {round(t['wl_A'] / 10, 1)} nm"
                else:
                    label = t.get("name") or g["label"]
                tones.append({"label": label, "hz": f, "c": cents(f)})
            k = music.shift(lv)
            for t in tones:
                t["play_hz"] = round(t["hz"] * 2.0 ** k, 3)
            out.append({"level": lv["key"], "level_label": lv["label"], "group": g["key"], "tones": tones})
    return out


class _Matcher:
    def __init__(self, max_term: int, tol_cents: float):
        self.ratios = simple_ratios(max_term)
        self.at = [cents(float(r)) for r in self.ratios]
        self.tol = tol_cents

    def nearest(self, c: float) -> Tuple[int, float]:
        k = bisect.bisect_left(self.at, c)
        best = (-1, float("inf"))
        for x in (k - 1, k):
            if 0 <= x < len(self.at) and abs(c - self.at[x]) < best[1]:
                best = (x, abs(c - self.at[x]))
        return best

    def count(self, cs: Sequence[float]) -> int:
        n = 0
        for i in range(len(cs)):
            for j in range(i + 1, len(cs)):
                if self.nearest(abs(cs[i] - cs[j]))[1] <= self.tol:
                    n += 1
        return n


def _test(groups: List[Dict[str, Any]], m: _Matcher, trials: int, seed: int) -> Dict[str, Any]:
    """Observed hits per level and in all, beside the same count over random tones on the same spans."""
    levels = sorted({g["level"] for g in groups}, key=[g["level"] for g in groups].index)
    obs = {lv: 0 for lv in levels}
    for g in groups:
        obs[g["level"]] += m.count([t["c"] for t in g["tones"]])
    obs_all = sum(obs.values())
    rng = random.Random(seed)
    sums = {lv: 0 for lv in levels}
    ge = {lv: 0 for lv in levels}
    le = {lv: 0 for lv in levels}
    sum_all = ge_all = le_all = 0
    for _ in range(trials):
        got = {lv: 0 for lv in levels}
        for g in groups:
            cs = [t["c"] for t in g["tones"]]
            lo, hi = min(cs), max(cs)
            got[g["level"]] += m.count([rng.uniform(lo, hi) for _ in cs])
        for lv in levels:
            sums[lv] += got[lv]
            ge[lv] += got[lv] >= obs[lv]
            le[lv] += got[lv] <= obs[lv]
        t = sum(got.values())
        sum_all += t
        ge_all += t >= obs_all
        le_all += t <= obs_all

    def row(o, s, g_, l_):
        p_more, p_fewer = (g_ + 1) / (trials + 1), (l_ + 1) / (trials + 1)
        if p_more < 0.05:
            reading = "more than chance"
        elif p_fewer < 0.05:
            reading = "fewer than chance"
        else:
            reading = "about what chance gives"
        return {"hits": o, "expected_by_chance": round(s / trials, 1), "p_more": round(p_more, 4),
                "p_fewer": round(p_fewer, 4), "reading": reading}

    out = {lv: row(obs[lv], sums[lv], ge[lv], le[lv]) for lv in levels}
    out["all"] = row(obs_all, sum_all, ge_all, le_all)
    return out


def _hits(groups: List[Dict[str, Any]], m: _Matcher) -> List[Dict[str, Any]]:
    out = []
    for g in groups:
        ts = g["tones"]
        for i in range(len(ts)):
            for j in range(i + 1, len(ts)):
                hi, lo = (ts[i], ts[j]) if ts[i]["hz"] >= ts[j]["hz"] else (ts[j], ts[i])
                c = hi["c"] - lo["c"]
                k, off = m.nearest(c)
                if off <= m.tol:
                    r = m.ratios[k]
                    out.append({"level": g["level"], "group": g["group"], "pair": f"{hi['label']} : {lo['label']}",
                                "ratio": round(hi["hz"] / lo["hz"], 5), "near": f"{r.numerator} : {r.denominator}",
                                "cents_off": round(c - m.at[k], 1),
                                "play_hz": [lo["play_hz"], hi["play_hz"]]})
    out.sort(key=lambda h: abs(h["cents_off"]))
    return out


def hydrogen() -> Dict[str, Any]:
    """Each Balmer line against hydrogen-alpha: measured ratio beside Rydberg's exact one, (1/4 - 1/n^2) over 5/36."""
    h = next((g for g in _groups() if g["group"] == "H"), None)
    if not h:
        return {"lines": []}
    ts = sorted(h["tones"], key=lambda t: t["hz"])          # alpha (n = 3) is the lowest frequency
    base = Fraction(1, 4) - Fraction(1, 9)
    lines = []
    for n, t in enumerate(ts, start=3):
        exact = (Fraction(1, 4) - Fraction(1, n * n)) / base
        measured = t["hz"] / ts[0]["hz"]
        lines.append({"line": t["label"], "n": n, "exact": f"{exact.numerator} : {exact.denominator}",
                      "measured": round(measured, 6), "cents_off": round(cents(measured / float(exact)), 3)})
    return {"lines": lines,
            "means": "Every visible hydrogen line is one constant times (1/4 - 1/n^2), n = 3, 4, 5 ...; so any two "
                     "lines stand in an exact whole-number ratio. The measured lines meet it to within a "
                     "hundredth of a cent. A few of the numbers are small (8 : 5); most are not (27 : 20, "
                     "189 : 125), so the simple-ratio count catches only some of them."}


def find(max_term: int = HEADLINE[0], tol_cents: int = HEADLINE[1], trials: int = TRIALS,
         seed: int = SEED, grid: bool = True) -> Dict[str, Any]:
    key = (max_term, tol_cents, trials, seed, grid)
    if key in _CACHE:
        return _CACHE[key]
    groups = _groups()
    m = _Matcher(max_term, tol_cents)
    levels = []
    seen = []
    for g in groups:
        if g["level"] not in seen:
            seen.append(g["level"])
            gs = [x for x in groups if x["level"] == g["level"]]
            levels.append({"key": g["level"], "label": g["level_label"], "groups": len(gs),
                           "tones": sum(len(x["tones"]) for x in gs),
                           "pairs": sum(len(x["tones"]) * (len(x["tones"]) - 1) // 2 for x in gs)})
    test = _test(groups, m, trials, seed)
    for lv in levels:
        lv.update(test[lv["key"]])
    out = {
        "setting": {"max_term": max_term, "within_cents": tol_cents, "trials": trials, "seed": seed},
        "ratios_sought": [f"{r.numerator} : {r.denominator}" for r in m.ratios],
        "levels": levels, "all": test["all"], "hits": _hits(groups, m), "hydrogen": hydrogen(),
        "how": "Within each group (one element's lines, Jupiter's four big moons, the nine planets), every pair "
               "of tones is a ratio of two measured frequencies. A hit is a ratio within the tolerance of a "
               "simple p : q. Chance: the same number of random tones spread over the same span, counted the "
               "same way, " + f"{trials:,} times. Unison (1 : 1) is left out: an atom's close pairs of lines "
               "would swamp it.",
        "atoms_note": "At the looser settings atoms come out a little under chance. An atom's lines bunch in close "
                      "pairs (fine structure), which never count because unison is left out, and random tones rarely "
                      "bunch; so the null is slightly generous to chance there. It does not change the reading: no "
                      "setting puts the atoms above chance.",
        "not_shown": "Why a ratio is there, or that it means anything. Beating chance says the count is unusual "
                     "for random tones over the same span, not that the ratio is a law. Several settings are "
                     "tried below; with that many tries, one small p is about what chance alone would give.",
    }
    if grid:
        out["grid"] = []
        for mt, tc in GRID:
            t = _test(groups, _Matcher(mt, tc), trials, seed)
            out["grid"].append({"max_term": mt, "within_cents": tc,
                                **{k: {"hits": v["hits"], "expected_by_chance": v["expected_by_chance"],
                                       "p_more": v["p_more"], "reading": v["reading"]} for k, v in t.items()}})
    _CACHE[key] = out
    return out
