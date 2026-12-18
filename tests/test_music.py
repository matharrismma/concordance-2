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
    assert [lv["key"] for lv in L["levels"]] == ["atoms", "moons", "planets"]
    for lv in L["levels"]:
        hz = [t["hz"] for t in lv["tones"]]
        centre = math.exp(sum(math.log(h) for h in hz) / len(hz))
        assert abs(math.log2(centre / 440)) <= 0.5, lv["key"]          # the level's centre sits within half an octave of A4
        assert isinstance(lv["shift_octaves"], int)
    moons = {t["label"]: t for t in L["levels"][1]["tones"]}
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
            assert [lv["key"] for lv in body["levels"]] == ["atoms", "moons", "planets"]
        else:
            assert len(body["moons"] if "moons" in body else body["tones"]) == 4


def test_air_lines_use_the_air_index():
    from concordance import music

    air = music.measured_hz({"wl_A": 5889.95})
    assert abs(air / (music.C / (1.000277 * 5889.95e-10)) - 1) < 1e-12
    vac = music.measured_hz({"wl_A": 1215.67})
    assert abs(vac / (music.C / 1215.67e-10) - 1) < 1e-12
