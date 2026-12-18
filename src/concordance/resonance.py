"""The word that rang: verses on creation by speech, each beside a measurement of the world ringing.

A READING, NOT A FINDING. The verses are Scripture; the numbers are recomputed here, every time,
from published constants (each names its source); the PAIRING of a verse with a measurement is this
project's own (the owner's question, 2026-12-17: "there really is a connection between music and the
universe"). The pairing is never offered as proof of the verse or of the physics, and every stop says
what the measurement does NOT show. Two stops are the places where the picture breaks, and they are
kept in, not trimmed.

Served by GET /resonance and walked as a guide on site/sky.html.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List

# constants, with their sources
H = 6.62607015e-34          # Planck constant, J s (SI exact, 2019)
C = 299792458.0             # speed of light, m/s (SI exact)
ME = 9.1093837015e-31       # electron mass, kg (CODATA 2018)
MP = 1.67262192369e-27      # proton mass, kg (CODATA 2018)
R_H = 10967758.3            # Rydberg constant for hydrogen (reduced mass), 1/m (CODATA 2018 R_inf * mu/me)
N_AIR = 1.000277            # refractive index of standard air at the Balmer lines
A4 = 440.0                  # the tuning A, Hz
PLANCK_100_THETA = 1.04109  # 100 * theta_* (Planck 2018 TT,TE,EE+lowE+lensing)
PLANCK_PEAKS = (220.0, 537.5, 810.8)  # first three TT acoustic peak multipoles (Planck 2018)
NS, NS_ERR = 0.9649, 0.0042           # scalar spectral index (Planck 2018)
Z_STAR, T0 = 1089.92, 2.7255          # redshift of last scattering (Planck 2018); CMB temperature today (Fixsen 2009)
WIEN = 2.897771955e-3                 # Wien displacement constant, m K (CODATA 2018)
P_IO, P_EU, P_GA = 1.769137786, 3.551181041, 7.15455296   # orbital periods, days (JPL)
GW_DELAY_S, GW_DIST_LY = 1.7, 130e6   # GW170817 / GRB 170817A: gamma rays 1.7 s after, ~130 Mly (LIGO/Virgo/Fermi 2017)
YEAR_S = 3.15576e7
CMB_DIPOLE_KMS = 369.82               # our speed relative to the CMB rest frame (Planck 2018)
BALMER_AIR_NM = {3: 656.28, 4: 486.13, 5: 434.05, 6: 410.17}   # measured, in air (NIST ASD)


def _octaves(f: float) -> float:
    return math.log2(f / A4)


def stops() -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []

    # 1. every thing has a note
    fe, fp = ME * C * C / H, MP * C * C / H
    out.append({
        "ref": "Colossians 1:17", "theme": "Every thing has a note",
        "measured": [
            f"The electron's own frequency (its Compton frequency, mc\u00b2/h) is {fe:.4e} Hz: "
            f"{_octaves(fe):.2f} octaves above the A at 440 Hz.",
            f"The proton's is {fp:.4e} Hz: {_octaves(fp):.2f} octaves above it.",
            f"Visible light spans {math.log2(790 / 400):.2f} of an octave (400 to 790 THz); hearing spans "
            f"{math.log2(1000):.2f} octaves (20 Hz to 20 kHz).",
        ],
        "not_shown": "A frequency is how quantum mechanics describes a particle; it does not show that matter "
                     "is music, only that it can be counted in octaves.",
        "sources": ["CODATA 2018 (h, c, electron and proton mass)"],
    })

    # 2. bound modes: hydrogen's lines are standing waves, predicted to a hundredth of a nanometre
    rows, worst = [], 0.0
    for n in range(3, 7):
        lam = 1e9 / (R_H * (0.25 - 1 / n ** 2)) / N_AIR
        d = lam - BALMER_AIR_NM[n]
        worst = max(worst, abs(d))
        rows.append(f"n={n}: predicted {lam:.2f} nm, measured {BALMER_AIR_NM[n]:.2f} nm")
    out.append({
        "ref": "Hebrews 11:3", "theme": "Things seen, made of what does not appear",
        "measured": ["Hydrogen shines only at the wavelengths where its electron's wave closes on itself, "
                     "as a string sounds only its harmonics. 1/\u03bb = R(1/4 \u2212 1/n\u00b2):"] + rows +
                    [f"Largest difference: {worst:.3f} nm."],
        "within": round(worst, 3),
        "play": {"element": "H"},
        "not_shown": "The formula is a hundred years old and exact for hydrogen alone; it shows that bound "
                     "waves have fixed notes, not where the notes came from.",
        "sources": ["CODATA 2018 (Rydberg constant)", "NIST Atomic Spectra Database (measured lines in air)"],
    })

    # 3. the universe rang
    ell_a = math.pi / (PLANCK_100_THETA / 100)
    ratios = [p / PLANCK_PEAKS[0] for p in PLANCK_PEAKS]
    out.append({
        "ref": "Psalm 33:6", "theme": "By the word the heavens were made",
        "measured": [
            "The early universe was a plasma that carried sound. The light left from it, everywhere in the "
            f"sky, still shows the sound's harmonics: peaks at multipoles {', '.join(f'{p:g}' for p in PLANCK_PEAKS)}.",
            f"The fundamental spacing they ride on is \u2113_A = \u03c0/\u03b8* = {ell_a:.1f}.",
            "The peaks fall at " + " : ".join(f"{r:.2f}" for r in ratios) + ", not a plain 1 : 2 : 3; matter "
            "loading the plasma and the start of the ringing shift them.",
            f"The speed of that sound was the speed of light over \u221a3: {C / math.sqrt(3) / 1e3:,.0f} km/s.",
        ],
        "not_shown": "This is a ringing after the beginning, in a hot plasma that had already begun. "
                     "It does not reach behind the beginning.",
        "sources": ["Planck 2018 results VI (\u03b8*, peak positions)"],
    })

    # 4. where the picture breaks: a perfect strike rings every scale equally
    sigma = (1 - NS) / NS_ERR
    out.append({
        "ref": "Genesis 1:3", "theme": "Let there be light",
        "measured": [
            "A perfectly instant strike puts equal power into every scale (a flat spectrum, n\u209b = 1).",
            f"The sky measures n\u209b = {NS} \u00b1 {NS_ERR}: {sigma:.1f} standard deviations from flat. "
            "The large scales carry slightly more than the small.",
        ],
        "breaks": True,
        "not_shown": "Here the picture breaks. Read as sound, what began the ringing was not an instant "
                     "click; it had a shape in time. The measurement does not say what that was.",
        "sources": ["Planck 2018 results X (n\u209b)"],
    })

    # 5. stretched heavens
    t_then = T0 * (1 + Z_STAR)
    out.append({
        "ref": "Isaiah 40:22", "theme": "He stretches out the heavens",
        "measured": [
            f"The light was released at about {t_then:,.0f} K, glowing near {WIEN / t_then * 1e6:.2f} \u00b5m "
            "(near-infrared, just past red).",
            f"Space has stretched by {1 + Z_STAR:,.0f} times since; the same light now peaks at "
            f"{WIEN / T0 * 1e3:.2f} mm, at {T0} K.",
        ],
        "not_shown": "Stretching is what the measurement shows; the verse's tent and the cosmologist's scale "
                     "factor are set side by side here, not shown to be the same thing.",
        "sources": ["Planck 2018 (z*)", "Fixsen 2009 (T0)", "CODATA 2018 (Wien constant)"],
    })

    # 6. the morning stars sang together: orbital resonance
    lap = 1 / P_IO - 3 / P_EU + 2 / P_GA
    out.append({
        "ref": "Job 38:7", "theme": "The morning stars sang together",
        "measured": [
            f"Jupiter's moons Io, Europa and Ganymede keep time 1 : 2 : 4: Europa's year is {P_EU / P_IO:.4f} "
            f"of Io's, Ganymede's {P_GA / P_EU:.4f} of Europa's.",
            f"Their three rhythms cancel (1/P_Io \u2212 3/P_Eu + 2/P_Ga) to {lap:.2e} per day: locked.",
            f"Pluto goes round twice for Neptune's three: {247.94 / 164.79:.4f}.",
        ],
        "not_shown": "Resonance is gravity settling orbits into whole-number ratios over long ages; "
                     "it is a chord in time, not a sound anyone hears.",
        "sources": ["JPL Solar System Dynamics (orbital periods)"],
        "play": {"planets": True},
    })

    # 7. where the picture breaks: no medium to move through
    bound = GW_DELAY_S / (GW_DIST_LY * YEAR_S)
    out.append({
        "ref": "Psalm 139:7", "theme": "Where could I go from your presence",
        "measured": [
            "Sound needs air, and you can feel yourself move through air. Light and gravity need nothing: "
            f"gravitational waves and light from one collision arrived within 1.7 s after 130 million years, "
            f"so their speeds agree to about {bound:.0e}.",
            f"There is one frame the old light is even in, and we move through it at {CMB_DIPOLE_KMS:.0f} km/s; "
            "but it is a frame, not a substance.",
        ],
        "breaks": True,
        "not_shown": "Here the picture breaks too: a medium you could measure yourself moving through has "
                     "been looked for and ruled out. If the heavens ring, it is not in a medium like air.",
        "sources": ["LIGO/Virgo and Fermi, GW170817 (2017)", "Planck 2018 (CMB dipole)"],
    })
    return out


def guide() -> Dict[str, Any]:
    return {
        "id": "the_word_that_rang",
        "name": "The word that rang",
        "meaning": "Verses on creation by speech, each beside a measurement of the world ringing, and two places "
                   "where the picture breaks",
        "stops": stops(),
        "framing": "A reading, not a finding. The verses are Scripture and the numbers are recomputed from the "
                   "sources named; setting each verse beside a measurement is this project's own pairing. It is "
                   "a pattern to think with, never a proof of the verse or of the physics.",
    }
