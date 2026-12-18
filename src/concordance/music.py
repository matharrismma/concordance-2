"""Hear the elements, the moons and the planets: measured frequencies moved by whole octaves into hearing.

Nothing here is composed. One table, data/sky_tones.json (shared with the sky-synth plugin), holds the
measurements in LEVELS, from the atom to the galaxy: the persistent spectral lines of neutral atoms
(NIST), the Sun's ringing (Kjeldsen & Bedding), the periods of Jupiter's moons (JPL) and of the planets
(NASA), and the turning of the Milky Way (Reid & Brunthaler; Portail et al.). The rule is the same at
every level, which is what lets the levels fit together (the owner, 2026-12-17: "it should be fractal so
each level should have tones or notes that fit"):

    a tone is a measured frequency times 2^k, k a whole number, ONE k per level: the whole number that
    puts the level's geometric-mean frequency nearest A4 = 440 Hz.

So pitch class is exact, every interval inside a level is exact, and every level sits in the same
register. Loudness for an atom's line follows NIST's transition probability A (square root of A over
the element's strongest line). A note name is only the nearest piano key with its offset in cents;
nature is not tuned to a piano. Where two levels land on the same pitch class, that is counted, never
interpreted.

What this does not show: that atoms, moons or planets make sound. Light and orbits are not sound;
whole-octave shifts keep their ratios and make them hearable, nothing more.

Served by GET /music (scope=levels|tour|elements|element|moons|planets; ratios is ratio_finder.py) and played on site/sky.html.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional

C = 299792458.0
A4 = 440.0
HEARING = (20.0, 20000.0)
DAY_S = 86400.0
SHARED_CENTS = 25   # two levels "share" a pitch class when their tones fall within this many cents of each other
_NOTES = ["A", "A\u266f", "B", "C", "C\u266f", "D", "D\u266f", "E", "F", "F\u266f", "G", "G\u266f"]

_DATA: Optional[Dict[str, Any]] = None


def _data() -> Dict[str, Any]:
    global _DATA
    if _DATA is None:
        here = Path(__file__).resolve()
        for p in (here.parents[2] / "data" / "sky_tones.json", here.parent / "data" / "sky_tones.json"):
            if p.exists():
                _DATA = json.loads(p.read_text(encoding="utf-8"))
                break
        else:
            _DATA = {"levels": [], "rule": {}, "about": "sky_tones.json not found"}
    return _DATA


def note(f: float) -> Dict[str, Any]:
    """The nearest piano key (A4 = 440 Hz, equal temperament) and the offset from it in cents."""
    semis = 12 * math.log2(f / A4)
    n = round(semis)
    octave = 4 + (n + 9) // 12
    return {"name": f"{_NOTES[n % 12]}{octave}", "cents": round((semis - n) * 100)}


def pitch_class(f: float) -> float:
    """Position in the octave, 0 to 12 semitones above A (A = 0), whatever the octave."""
    return (12 * math.log2(f / A4)) % 12


N_AIR = 1.000277   # standard air; the table's lines above 2000 A are air wavelengths (as resonance.py)
AIR_ABOVE_A = 2000.0


KPC_KM = 3.0856775814913673e16   # one kiloparsec in km (IAU 2015)


def measured_hz(t: Dict[str, Any]) -> float:
    # The frequency is what does not change between air and vacuum: f = c / (n * lambda).
    if "wl_A" in t:
        n = N_AIR if t["wl_A"] > AIR_ABOVE_A else 1.0
        return C / (n * t["wl_A"] * 1e-10)
    if "freq_uHz" in t:
        return t["freq_uHz"] * 1e-6
    if "omega_km_s_kpc" in t:   # an angular speed: one turn is 2 pi radians
        return t["omega_km_s_kpc"] / KPC_KM / (2 * math.pi)
    return 1 / (t["period_days"] * DAY_S)


def uncertain_cents(t: Dict[str, Any]) -> float:
    """How far the measurement's published one-sigma error could move its tone, in cents (0 when none is given)."""
    for key in ("omega_km_s_kpc", "freq_uHz", "period_days", "wl_A"):
        if key in t and t.get("err"):
            return 1200 * math.log2(1 + t["err"] / t[key])
    return 0.0


def _level(key: str) -> Optional[Dict[str, Any]]:
    for lv in _data()["levels"]:
        if lv["key"] == key:
            return lv
    return None


def shift(level: Dict[str, Any]) -> int:
    """The level's one whole-octave shift: puts its geometric-mean frequency nearest A4."""
    fs = [measured_hz(t) for g in level["groups"] for t in g["tones"]]
    mean = math.exp(sum(math.log(f) for f in fs) / len(fs))
    return round(math.log2(A4 / mean))


def _tone(f_true: float, k: int) -> Dict[str, Any]:
    f = f_true * 2.0 ** k
    return {"hz": round(f, 3), "note": note(f), "audible": HEARING[0] <= f <= HEARING[1]}


def element(symbol: str) -> Optional[Dict[str, Any]]:
    lv = _level("atoms")
    if not lv:
        return None
    k = shift(lv)
    for e in lv["groups"]:
        if e["key"].lower() == (symbol or "").strip().lower():
            amax = max(l["A_1e8_per_s"] for l in e["tones"])
            tones = []
            for l in sorted(e["tones"], key=lambda x: -x["wl_A"]):
                f_true = measured_hz(l)
                t = _tone(f_true, k)
                t.update({"wl_nm": round(l["wl_A"] / 10, 2), "light_thz": round(f_true / 1e12, 1),
                          "loud": round(math.sqrt(l["A_1e8_per_s"] / amax), 3),
                          "resonance": l["resonance"], "accuracy": l["accuracy"]})
                tones.append(t)
            return {"symbol": e["key"], "name": e["label"], "Z": e["Z"], "tones": tones,
                    "shift_octaves": k, "source": e["source"]}
    return None


def elements() -> Dict[str, Any]:
    d, lv = _data(), _level("atoms") or {"groups": [], "sources": {}}
    k = shift(lv) if lv["groups"] else 0
    return {"elements": [element(e["key"]) for e in lv["groups"]],
            "shift_octaves": k, "sources": lv.get("sources", {}),
            "license": d.get("license", ""), "read": d.get("read", ""), "rule": d.get("rule", {}).get("text", ""),
            "means": "Each tone is one persistent spectral line of the neutral atom, its light frequency times "
                     f"2^{k}; loud is the square root of its transition probability over the strongest line's. "
                     "The elements NIST's persistent-line table lists, and hydrogen's visible lines.",
            "not_shown": "Atoms do not make sound. Moving every line by the same whole number of octaves keeps every "
                         "ratio, so what you hear is the shape of the light, not a sound the atom makes."}


def _orbit_level(key: str) -> Dict[str, Any]:
    lv = _level(key) or {"groups": [], "sources": {}, "label": key}
    k = shift(lv) if lv["groups"] else 0
    out = []
    for g in lv["groups"]:
        for t in g["tones"]:
            x = _tone(measured_hz(t), k)
            x.update({"name": t["name"], "period_days": t["period_days"]})
            out.append(x)
    return {"label": lv.get("label", key), "tones": out, "shift_octaves": k, "sources": lv.get("sources", {})}


def moons() -> Dict[str, Any]:
    m = _orbit_level("moons")
    by = {t["name"]: t["period_days"] for t in m["tones"]}
    m["ratios"] = [{"pair": "Europa : Io", "ratio": round(by["Europa"] / by["Io"], 4), "near": "2 : 1",
                    "why": "locked: an octave"},
                   {"pair": "Ganymede : Europa", "ratio": round(by["Ganymede"] / by["Europa"], 4), "near": "2 : 1",
                    "why": "locked: another octave, so Io, Europa and Ganymede sound 1 : 2 : 4"}]
    m["not_shown"] = "Moons make no sound. The shift keeps every ratio between their years."
    return m


def planets() -> Dict[str, Any]:
    p = _orbit_level("planets")
    by = {t["name"]: t["period_days"] for t in p["tones"]}
    ratios = [
        {"pair": "Neptune : Pluto", "ratio": round(by["Pluto"] / by["Neptune"], 4), "near": "3 : 2",
         "why": "a true resonance: Pluto goes round twice for Neptune's three, and it keeps them from meeting"},
        {"pair": "Saturn : Jupiter", "ratio": round(by["Saturn"] / by["Jupiter"], 4), "near": "5 : 2",
         "why": "near, not locked: the 'great inequality' that slowly tugs both orbits"},
        {"pair": "Earth : Venus", "ratio": round(by["Earth"] / by["Venus"], 4), "near": "13 : 8",
         "why": "near: eight Earth years are almost exactly thirteen of Venus's"},
    ]
    return {"planets": p["tones"], "shift_octaves": p["shift_octaves"], "ratios": ratios,
            "source": "NASA Planetary Fact Sheet (sidereal orbit periods)",
            "means": f"Each tone is a planet's orbital frequency, 1 over its year, times 2^{p['shift_octaves']}.",
            "not_shown": "Orbits make no sound. The shift keeps every ratio between the planets' years; the "
                         "nearness of some ratios to small whole numbers is measured, its meaning is not."}


def levels() -> Dict[str, Any]:
    """Every level under the one rule, each tone's pitch class, and where levels land on the same pitch class."""
    d = _data()
    out = []
    for lv in d["levels"]:
        k = shift(lv)
        tones = []
        for g in lv["groups"]:
            for t in g["tones"]:
                f = measured_hz(t)
                x = _tone(f, k)
                x.update({"group": g["key"], "label": t.get("name") or g["label"],
                          "pc": round(pitch_class(f), 3), "uncertain_cents": round(uncertain_cents(t))})
                tones.append(x)
        out.append({"key": lv["key"], "label": lv["label"], "what": lv["what"], "shift_octaves": k,
                    "tones": tones, "sources": lv.get("sources", {})})
    shared = []
    for i in range(len(out)):
        for j in range(i + 1, len(out)):
            pairs = []
            # a tone whose own error is wider than the window can land anywhere in it: it is left out of the count
            ta = [t for t in out[i]["tones"] if t["uncertain_cents"] <= SHARED_CENTS]
            tb = [t for t in out[j]["tones"] if t["uncertain_cents"] <= SHARED_CENTS]
            for a in ta:
                for b in tb:
                    dpc = abs(a["pc"] - b["pc"])
                    dpc = min(dpc, 12 - dpc)
                    if dpc * 100 <= SHARED_CENTS:
                        pairs.append({"a": a["label"], "b": b["label"], "cents": round(dpc * 100)})
            pairs.sort(key=lambda x: x["cents"])
            # by chance alone, a pair of tones lands within SHARED_CENTS of each other with probability
            # 2 * SHARED_CENTS / 1200: the count is only worth noting where it beats that
            chance = len(ta) * len(tb) * 2 * SHARED_CENTS / 1200
            shared.append({"levels": [out[i]["key"], out[j]["key"]], "count": len(pairs),
                           "expected_by_chance": round(chance, 1), "closest": pairs[:12]})
    return {"rule": d.get("rule", {}).get("text", ""), "a4_hz": A4, "levels": out, "shared": shared,
            "shared_within_cents": SHARED_CENTS,
            "not_shown": "A shared pitch class is counted, not interpreted: with dozens of tones per level some "
                         "will fall close by chance. The rule makes the levels comparable; it does not make "
                         "them a song."}


# ── The levels tour: atom to galaxy, the same simple ratios looked for at every level ─────────────────
#
# Every ratio below is recomputed from data/sky_tones.json each time. What this module adds is only the
# choice of pairs to look at, the fraction each is compared with, and what (if anything) is known to hold
# the pair there. Each "near" pair carries its chance: how often a ratio drawn at random from the same
# octave would land at least as close to SOME fraction as simple. Nothing here says a ratio means anything.

INTERVALS = {   # plain words for the intervals the tour meets (ratios of frequencies)
    (2, 1): "an octave: the same note, higher",
    (3, 2): "a fifth: the steadiest chord there is after the octave",
    (4, 3): "a fourth: a fifth turned upside down",
    (5, 4): "a major third: the bright note in a happy chord",
    (5, 2): "an octave and a major third",
    (7, 3): "an octave and a slightly narrow minor third, a chord a piano cannot play",
    (13, 8): "not a chord at all: thirteen against eight",
    (27, 20): "a fourth stretched a little (27 : 20, not 4 : 3)",
    (32, 27): "a small minor third (32 : 27, the one old Greek tuning gives)",
    (189, 125): "not a fifth: 189 : 125, a hair wide of 3 : 2",
}


def cents(r: float) -> float:
    return 1200 * math.log2(r)


def chance_as_close(r: float, max_den: int, off_cents: float) -> float:
    """The share of the octave holding r (from 2^m to 2^(m+1)) that lies within off_cents of some fraction p/q
    with q <= max_den: the chance a random ratio, uniform on the log scale, lands that close to one so simple."""
    lo = 2.0 ** math.floor(math.log2(r))
    hi = 2 * lo
    d = abs(off_cents)
    spans = []
    for q in range(1, max_den + 1):
        for p in range(math.ceil(lo * q), math.floor(hi * q) + 1):
            c = cents(p / q / lo)
            spans.append((max(0.0, c - d), min(1200.0, c + d)))
    spans.sort()
    covered, end = 0.0, -1.0
    for a, b in spans:
        if b <= end:
            continue
        covered += b - max(a, end)
        end = b
    return covered / 1200


def _tone_hz(level: str, name: str) -> float:
    lv = _level(level) or {"groups": []}
    for g in lv["groups"]:
        for t in g["tones"]:
            if t.get("name") == name or (level == "atoms" and g["key"] == "H" and str(t.get("wl_A")) == name):
                return measured_hz(t)
    raise KeyError(f"{level}/{name} not in sky_tones.json")


def _pair_hz(fa: float, fb: float) -> List[float]:
    """Both tones moved by ONE whole number of octaves, the one that centres the pair on A4: the ratio is exact."""
    k = round(math.log2(A4 / math.sqrt(fa * fb)))
    return [round(fa * 2.0 ** k, 3), round(fb * 2.0 ** k, 3)]


def _ratio(a: str, b: str, fa: float, fb: float, frac: Any, held_by: str, why: str,
           law: Any = None, uncertain_cents: float = 0.0) -> Dict[str, Any]:
    """b over a (b the higher frequency), against the fraction frac = (p, q)."""
    r = fb / fa
    p, q = frac
    off = cents(r / (p / q))
    out = {"pair": f"{a} to {b}", "ratio": round(r, 5), "near": f"{p} : {q}", "off_cents": round(off, 1) + 0.0,
           "sounds_like": INTERVALS.get((p, q), ""), "held_by": held_by, "why": why,
           "play_hz": _pair_hz(fa, fb)}
    if law:
        lp, lq = law
        out["law"] = f"{lp} : {lq}"
        out["law_off_cents"] = round(cents(r / (lp / lq)), 2) + 0.0   # + 0.0: never "-0.0"
        out["law_sounds_like"] = INTERVALS.get((lp, lq), "")
    if uncertain_cents:
        out["uncertain_cents"] = round(uncertain_cents)
    elif not (law and (p, q) == tuple(law)):   # a pair a law fixes exactly is not a chance question
        ch = chance_as_close(r, q, off)
        out["chance"] = round(ch, 4)
        out["chance_words"] = (f"about 1 in {round(1 / ch):,}" if ch < 0.5 else f"{ch:.0%}") if ch > 0 else "none"
    return out


def tour() -> Dict[str, Any]:
    """Five levels, atom to galaxy: at each, the ratios between measured frequencies, set beside the simplest
    fraction near them, with what holds them there (a law, gravity, or nothing known) and the chance odds."""
    # 1. the atom: hydrogen's visible lines (wavelengths in air; their ratio is the ratio of frequencies)
    ha, hb, hg, hd = (_tone_hz("atoms", w) for w in ("6562.79", "4861.35", "4340.472", "4101.734"))
    atom = [
        _ratio("H-alpha (red)", "H-beta (blue-green)", ha, hb, (27, 20), "law",
               "Hydrogen's law, 1/4 - 1/n\u00b2, gives these two lines exactly 27 : 20.", law=(27, 20)),
        _ratio("H-beta", "H-delta (violet)", hb, hd, (32, 27), "law",
               "The same law gives exactly 32 : 27.", law=(32, 27)),
        _ratio("H-alpha", "H-gamma (blue)", ha, hg, (3, 2), "law",
               "This one sits near a fifth, and the law says why it misses: it is 189 : 125, not 3 : 2. "
               "Near is not the same as on.", law=(189, 125)),
    ]
    # 2. the Sun: evenly spaced overtones
    st = _level("star") or {}
    m = st.get("measured", {"nu_max_uHz": 3090.0, "large_separation_uHz": 134.9})
    n = m["nu_max_uHz"] / m["large_separation_uHz"]
    nn = round(n)
    f0, f1 = _tone_hz("star", "the loudest (nu_max)"), _tone_hz("star", "1 step above the loudest")
    sun = [_ratio("one overtone", "the next", f0, f1, (nn + 1, nn), "law",
                  f"Sound trapped in a ball of gas rings in evenly spaced overtones, like a pipe. The loudest sit "
                  f"about {n:.1f} steps up, so neighbours are about {nn + 1} : {nn} apart, under a semitone.")]
    sun[0]["sounds_like"] = "two neighbouring overtones, high in the series where the steps are small"
    sun[0].pop("chance", None)
    sun[0].pop("chance_words", None)
    # 3. Jupiter's moons
    io, eu, ga, ca = (_tone_hz("moons", x) for x in ("Io", "Europa", "Ganymede", "Callisto"))
    lap = io - 3 * eu + 2 * ga   # in Hz; times one day gives turns per day
    moons_r = [
        _ratio("Europa", "Io", eu, io, (2, 1), "gravity",
               "Locked: their pulls on each other keep them there. They sit 0.4% off 2 : 1 because their orbits "
               "slowly turn, and the lock is in how their meetings line up."),
        _ratio("Ganymede", "Europa", ga, eu, (2, 1), "gravity",
               f"Locked the same way. Io, Europa and Ganymede together: their three rhythms cancel "
               f"(Io \u2212 3 \u00d7 Europa + 2 \u00d7 Ganymede) to {lap * DAY_S:.1e} turns a day."),
        _ratio("Callisto", "Ganymede", ca, ga, (7, 3), "nothing known",
               "Very close to 7 : 3, but astronomers do not count Callisto as locked: nothing is known to hold it."),
    ]
    # 4. the planets
    pl = {x: _tone_hz("planets", x) for x in ("Venus", "Earth", "Jupiter", "Saturn", "Uranus", "Neptune", "Pluto")}
    planets_r = [
        _ratio("Pluto", "Neptune", pl["Pluto"], pl["Neptune"], (3, 2), "gravity",
               "Locked: Pluto goes round twice for Neptune's three, and the lock keeps them from ever meeting."),
        _ratio("Earth", "Venus", pl["Earth"], pl["Venus"], (13, 8), "nothing known",
               "Eight Earth years are almost exactly thirteen of Venus's, but no force is known to hold it."),
        _ratio("Saturn", "Jupiter", pl["Saturn"], pl["Jupiter"], (5, 2), "nothing known",
               "Near, not locked: it is the 'great inequality' that slowly tugs both orbits."),
        _ratio("Neptune", "Uranus", pl["Neptune"], pl["Uranus"], (2, 1), "nothing known",
               "Near an octave, not locked."),
    ]
    # 5. the galaxy: two angular speeds, one known to 1%, one to 9%
    g = _level("galaxy") or {"groups": [{"tones": []}]}
    gt = {t["name"]: t for t in g["groups"][0]["tones"]}
    sun_t, bar_t = gt["Sun's orbit"], gt["Central bar"]
    fs, fb = measured_hz(sun_t), measured_hz(bar_t)
    rel = math.hypot(sun_t["err"] / sun_t["omega_km_s_kpc"], bar_t["err"] / bar_t["omega_km_s_kpc"])
    r = fb / fs
    lo, hi = r * (1 - rel), r * (1 + rel)
    inside = sorted({(p // math.gcd(p, q), q // math.gcd(p, q)) for q in range(1, 8)
                     for p in range(math.ceil(lo * q), math.floor(hi * q) + 1)}, key=lambda x: x[0] / x[1])
    gal = [_ratio("the Sun's orbit", "the bar's turning", fs, fb, (4, 3), "unknown",
                  f"The ratio is {r:.2f} give or take {r * rel:.2f}, so anywhere from {lo:.2f} to {hi:.2f}. That band "
                  f"holds {len(inside)} simple fractions ({', '.join(f'{p}:{q}' for p, q in inside)}). "
                  "The measurement cannot tell which, if any.", uncertain_cents=cents(1 + rel))]
    galactic_year_myr = 1 / fs / 3.15576e13

    def stop(key: str, ref: str, theme: str, size: str, ratios: List[Dict[str, Any]], measured: List[str],
             not_shown: str, sources: List[str], breaks: bool = False) -> Dict[str, Any]:
        lv = _level(key) or {}
        return {"level": key, "label": lv.get("label", key), "ref": ref, "theme": theme, "size": size,
                "ratios": ratios, "measured": measured, "not_shown": not_shown, "sources": sources,
                "breaks": breaks, "shift_octaves": shift(lv) if lv.get("groups") else 0}

    stops = [
        stop("atoms", "Hebrews 11:3", "The atom", "a hydrogen atom: about a tenth of a billionth of a metre",
             atom, ["Hydrogen shines only at certain colours. Their frequencies stand in fixed ratios that one "
                    "short law gives exactly."],
             "The law is exact for hydrogen; it does not make the ratios simple ones. Two are odd fractions, and "
             "the one that looks like a fifth is not.", ["NIST Atomic Spectra Database (Balmer lines, in air)"]),
        stop("star", "Psalm 19:4-6", "The star", "the Sun: 1.4 million km across", sun,
             [f"The Sun rings every five minutes or so. Its overtones are {m['large_separation_uHz']} \u00b5Hz apart, "
              f"loudest near {m['nu_max_uHz']:.0f} \u00b5Hz."],
             "The steps are even, but the series is shifted a little from a plain 1, 2, 3, so the overtones are "
             "not exact whole-number multiples of one note.", ["Kjeldsen & Bedding 1995"]),
        stop("moons", "Job 38:33", "The moons", "Io to Ganymede: about 2 million km across", moons_r,
             ["Three of Jupiter's moons keep time 1 : 2 : 4. Here the octave turns up, held by gravity."],
             "Moons make no sound. A lock is gravity settling orbits over long ages; it is a rhythm, "
             "not something anyone hears.", ["JPL Solar System Dynamics (orbital periods)"]),
        stop("planets", "Psalm 19:1-3", "The planets", "out to Neptune: about 9 billion km across", planets_r,
             ["The fifth turns up again: Neptune and Pluto, held by gravity. The other near-misses are counted "
              "with their chance odds."],
             "With nine planets there are 36 pairs, and some will land near a simple fraction by chance alone. "
             "Only Neptune and Pluto are known to be held.", ["NASA Planetary Fact Sheet (sidereal periods)"]),
        stop("galaxy", "Isaiah 40:26", "The galaxy", "the Milky Way: about 100,000 light-years across", gal,
             [f"The Sun goes round the galaxy once in about {galactic_year_myr:.0f} million years. The galaxy's "
              "central bar turns faster."],
             "Here the picture breaks: the measurements are too loose to say whether any ratio is simple. "
             "The tour stops where the data stops.", ["Reid & Brunthaler 2020", "Portail et al. 2017"],
             breaks=True),
    ]

    # what repeats: each simple ratio, the levels it turns up at, and whether something holds it there
    seen: Dict[str, List[Dict[str, Any]]] = {}
    for s in stops:
        for x in s["ratios"]:
            if x["near"] in ("2 : 1", "3 : 2"):
                seen.setdefault(x["near"], []).append({"level": s["label"], "pair": x["pair"],
                                                       "off_cents": x["off_cents"], "held_by": x["held_by"],
                                                       "law": x.get("law")})
    repeats = [{"near": k, "sounds_like": INTERVALS[tuple(int(v) for v in k.split(" : "))], "where": v}
               for k, v in seen.items()]
    return {
        "id": "levels",
        "name": "Levels: atom to galaxy",
        "stops": stops,
        "closing_ref": "Job 38:7",
        "repeats": repeats,
        "summary": "The octave (2 : 1) and the fifth (3 : 2) do turn up at more than one level. Where one is on "
                   "the mark, something known holds it there: gravity, over long ages. Where one is only near, "
                   "chance lands that close often enough that it shows nothing. And closeness alone is not a lock: two of the "
                   "closest pairs on the tour (Callisto and Ganymede at 7 : 3, Earth and Venus at 13 : 8) have "
                   "nothing known holding them. Hydrogen's ratios are exact but "
                   "not simple, and at the galaxy the measurements are too loose to tell.",
        "framing": "A reading, not a finding. Every ratio is recomputed from the one table of measurements "
                   "(data/sky_tones.json); the verses are set beside them by this project, never offered as proof.",
        "chance_means": "For a near pair, the chance is the share of its octave that lies as close as it does to "
                        "some fraction at least as simple (no larger bottom number). Small means the closeness is "
                        "unusual; it still does not say why.",
    }
