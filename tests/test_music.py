"""Hear the elements and the planets: measured frequencies moved by whole octaves, ratios kept."""
import math

from concordance import music


def test_the_lines_are_nists_and_every_element_has_a_chord():
    d = music.elements()
    syms = [e["symbol"] for e in d["elements"]]
    assert len(syms) == 51 and syms[0] == "H" and "Fe" in syms and "U" in syms
    assert all(len(e["tones"]) >= 2 for e in d["elements"])
    assert "nist.gov" in d["sources"]["persistent_lines"] and "public domain" in d["license"]
    assert "do not make sound" in d["not_shown"]


def test_sodium_d_lines_land_near_a_sharp_and_keep_their_ratio():
    na = {round(t["wl_nm"], 1): t for t in music.element("Na")["tones"]}
    d2, d1 = na[589.0], na[589.6]
    assert d2["note"]["name"] == d1["note"]["name"] == "A\u266f3"   # the atoms' one shift is 41 octaves down
    # the shift is a whole number of octaves, so the ratio between two tones is the ratio of the light
    assert math.isclose(d2["hz"] / d1["hz"], 5895.9 / 5890.0, rel_tol=1e-4)
    assert d2["loud"] == 1.0


def test_hydrogen_is_its_balmer_lines():
    h = music.element("h")
    assert [t["wl_nm"] for t in h["tones"]][:2] == [656.28, 486.14]
    assert all(t["audible"] for t in h["tones"])


def test_the_planets_keep_their_years_ratios_and_say_which_are_out_of_hearing():
    p = music.planets()
    by = {x["name"]: x for x in p["planets"]}
    assert p["shift_octaves"] == 37
    assert math.isclose(by["Earth"]["hz"], 2 ** 37 / (365.256 * 86400), rel_tol=1e-6)
    assert by["Neptune"]["audible"] and not by["Pluto"]["audible"]
    r = {x["pair"]: x["ratio"] for x in p["ratios"]}
    assert abs(r["Neptune : Pluto"] - 1.5) < 0.01
    assert "make no sound" in p["not_shown"]


def test_note_names():
    assert music.note(440.0) == {"name": "A4", "cents": 0}
    assert music.note(261.6256)["name"] == "C4"


def test_one_rule_at_every_level_whole_octaves_centred_on_a4():
    L = music.levels()
    assert [lv["key"] for lv in L["levels"]] == ["atoms", "star", "moons", "planets", "galaxy"]
    for lv in L["levels"]:
        hz = [t["hz"] for t in lv["tones"]]
        centre = math.exp(sum(math.log(h) for h in hz) / len(hz))
        assert abs(math.log2(centre / 440)) <= 0.5, lv["key"]          # the level's centre sits within half an octave of A4
        assert isinstance(lv["shift_octaves"], int)
    moons = {t["label"]: t for t in L["levels"][2]["tones"]}
    # Io, Europa, Ganymede are locked 1 : 2 : 4, so at any whole-octave shift they share one pitch class
    assert abs(moons["Io"]["pc"] - moons["Europa"]["pc"]) < 0.2 and abs(moons["Europa"]["pc"] - moons["Ganymede"]["pc"]) < 0.2


def test_shared_pitch_classes_are_reported_beside_what_chance_gives():
    for s in music.levels()["shared"]:
        assert "expected_by_chance" in s and s["count"] >= 0
    assert "chance" in music.levels()["not_shown"]


def test_music_route_serves_levels_and_moons():
    from concordance.web.routes import word

    class R:
        def __init__(self, q):
            self.query = q

    for scope in ("levels", "moons"):
        status, body = word.get_music(R({"scope": scope}))
        assert status == 200
        if scope == "levels":
            assert [lv["key"] for lv in body["levels"]] == ["atoms", "star", "moons", "planets", "galaxy"]
        else:
            assert len(body["moons"] if "moons" in body else body["tones"]) == 4


def test_air_lines_use_the_air_index():
    from concordance import music

    air = music.measured_hz({"wl_A": 5889.95})
    assert abs(air / (music.C / (1.000277 * 5889.95e-10)) - 1) < 1e-12
    vac = music.measured_hz({"wl_A": 1215.67})
    assert abs(vac / (music.C / 1215.67e-10) - 1) < 1e-12


def test_a_tone_looser_than_the_window_is_left_out_of_the_shared_count():
    gal = {t["label"]: t for t in music.levels()["levels"][4]["tones"]}
    assert gal["Sun's orbit"]["uncertain_cents"] == 15 and gal["Central bar"]["uncertain_cents"] == 149
    sh = {tuple(s["levels"]): s for s in music.levels()["shared"]}
    # the bar's tone could sit anywhere across three piano keys: only the Sun's orbit is compared
    assert sh[("planets", "galaxy")]["expected_by_chance"] == round(9 * 1 * 2 * music.SHARED_CENTS / 1200, 1)


def test_angular_speed_and_microhertz_are_frequencies():
    assert math.isclose(music.measured_hz({"freq_uHz": 3090.0}), 3.09e-3)
    f = music.measured_hz({"omega_km_s_kpc": 30.32})
    assert 200 < 1 / f / 3.15576e13 < 206          # the Sun's galactic year, in millions of years


def test_chance_is_the_share_of_the_octave_near_a_fraction_as_simple():
    # q <= 1 in the octave 1..2: the fractions 1 and 2, each covered on one side only
    assert math.isclose(music.chance_as_close(1.96, 1, 30.0), 60 / 1200)
    assert music.chance_as_close(1.5, 2, 5.0) == music.chance_as_close(1.51, 2, 5.0)
    assert music.chance_as_close(1.5, 8, 1.0) > music.chance_as_close(1.5, 2, 1.0)


def test_the_tour_walks_atom_to_galaxy_and_is_honest_about_each_ratio():
    t = music.tour()
    assert [s["level"] for s in t["stops"]] == ["atoms", "star", "moons", "planets", "galaxy"]
    assert all(s["ref"] and s["not_shown"] and s["sources"] for s in t["stops"])
    r = {x["pair"]: x for s in t["stops"] for x in s["ratios"]}
    # hydrogen: the law's fractions to a hundredth of a cent, and the near-fifth that the law says is not one
    assert abs(r["H-alpha (red) to H-beta (blue-green)"]["law_off_cents"]) < 0.05
    hg = r["H-alpha to H-gamma (blue)"]
    assert hg["near"] == "3 : 2" and hg["law"] == "189 : 125" and abs(hg["law_off_cents"]) < 0.05 and hg["off_cents"] > 10
    assert "chance" not in r["H-alpha (red) to H-beta (blue-green)"]     # a law's exact fraction is not a chance question
    # gravity's locks, and the close pairs nothing holds, each with its chance
    assert r["Europa to Io"]["held_by"] == r["Pluto to Neptune"]["held_by"] == "gravity"
    assert r["Callisto to Ganymede"]["held_by"] == r["Earth to Venus"]["held_by"] == "nothing known"
    assert all(0 < r[k]["chance"] < 0.1 for k in ("Europa to Io", "Earth to Venus", "Neptune to Uranus"))
    # the galaxy: too loose to tell, said so
    g = t["stops"][4]
    assert g["breaks"] and g["ratios"][0]["held_by"] == "unknown" and g["ratios"][0]["uncertain_cents"] > 100
    # every pair is played at one whole-octave shift, so the heard ratio is the measured one
    for x in r.values():
        a, b = x["play_hz"]
        assert math.isclose(b / a, x["ratio"], rel_tol=1e-4)
    near = {rp["near"] for rp in t["repeats"]}
    assert near == {"2 : 1", "3 : 2"} and "chance" in t["summary"]


def test_music_route_serves_the_tour():
    from concordance.web.routes import word

    class R:
        query = {"scope": "tour"}

    status, body = word.get_music(R())
    assert status == 200 and body["id"] == "levels" and body["closing_ref"]
