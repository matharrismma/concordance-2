"""Hear the elements, the moons and the planets: measured frequencies moved by whole octaves into hearing.

Nothing here is composed. One table, data/sky_tones.json (shared with the sky-synth plugin), holds the
measurements in LEVELS, from the atom to the solar system: the persistent spectral lines of neutral
atoms (NIST), the periods of Jupiter's moons (JPL) and of the planets (NASA). The rule is the same at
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

Served by GET /music (scope=levels|elements|element|moons|planets; ratios is ratio_finder.py) and played on site/sky.html.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, Optional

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


def measured_hz(t: Dict[str, Any]) -> float:
    # The frequency is what does not change between air and vacuum: f = c / (n * lambda).
    if "wl_A" in t:
        n = N_AIR if t["wl_A"] > AIR_ABOVE_A else 1.0
        return C / (n * t["wl_A"] * 1e-10)
    return 1 / (t["period_days"] * DAY_S)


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
                          "pc": round(pitch_class(f), 3)})
                tones.append(x)
        out.append({"key": lv["key"], "label": lv["label"], "what": lv["what"], "shift_octaves": k,
                    "tones": tones, "sources": lv.get("sources", {})})
    shared = []
    for i in range(len(out)):
        for j in range(i + 1, len(out)):
            pairs = []
            for a in out[i]["tones"]:
                for b in out[j]["tones"]:
                    dpc = abs(a["pc"] - b["pc"])
                    dpc = min(dpc, 12 - dpc)
                    if dpc * 100 <= SHARED_CENTS:
                        pairs.append({"a": a["label"], "b": b["label"], "cents": round(dpc * 100)})
            pairs.sort(key=lambda x: x["cents"])
            # by chance alone, a pair of tones lands within SHARED_CENTS of each other with probability
            # 2 * SHARED_CENTS / 1200: the count is only worth noting where it beats that
            chance = len(out[i]["tones"]) * len(out[j]["tones"]) * 2 * SHARED_CENTS / 1200
            shared.append({"levels": [out[i]["key"], out[j]["key"]], "count": len(pairs),
                           "expected_by_chance": round(chance, 1), "closest": pairs[:12]})
    return {"rule": d.get("rule", {}).get("text", ""), "a4_hz": A4, "levels": out, "shared": shared,
            "shared_within_cents": SHARED_CENTS,
            "not_shown": "A shared pitch class is counted, not interpreted: with dozens of tones per level some "
                         "will fall close by chance. The rule makes the levels comparable; it does not make "
                         "them a song."}
