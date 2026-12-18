"""The ratio finder: simple whole-number ratios in the sky's measurements, against a measured chance."""
from concordance import ratio_finder as rf


def test_simple_ratios_leave_out_unison_and_stay_in_lowest_terms():
    rs = [f"{r.numerator}:{r.denominator}" for r in rf.simple_ratios(4)]
    assert rs == ["4:3", "3:2", "2:1", "3:1", "4:1"]


def test_the_known_resonances_are_found():
    d = rf.find(trials=50, grid=False)
    near = {h["pair"]: h["near"] for h in d["hits"]}
    assert near["Neptune : Pluto"] == "3 : 2"           # Pluto twice round for Neptune's three
    assert near["Io : Europa"] == "2 : 1"               # the Laplace lock
    assert near["Jupiter : Saturn"] == "5 : 2"
    for h in d["hits"]:
        assert abs(h["cents_off"]) <= d["setting"]["within_cents"]
        assert h["play_hz"][0] <= h["play_hz"][1]


def test_every_level_is_read_beside_chance():
    d = rf.find(trials=200, grid=False)
    assert [lv["key"] for lv in d["levels"]] == ["atoms", "moons", "planets"]
    for row in d["levels"] + [d["all"]]:
        assert row["expected_by_chance"] >= 0 and 0 < row["p_more"] <= 1
        assert row["reading"] in ("more than chance", "fewer than chance", "about what chance gives")
    assert d["all"]["hits"] == sum(lv["hits"] for lv in d["levels"])
    assert "means anything" in d["not_shown"]


def test_the_null_is_reproducible():
    a = rf.find(trials=100, seed=7, grid=False)
    rf._CACHE.clear()
    b = rf.find(trials=100, seed=7, grid=False)
    assert a["levels"] == b["levels"]


def test_hydrogen_meets_rydberg():
    h = rf.hydrogen()["lines"]
    assert [x["n"] for x in h] == [3, 4, 5, 6, 7, 8]
    assert h[1]["exact"] == "27 : 20" and h[3]["exact"] == "8 : 5"
    assert all(abs(x["cents_off"]) < 0.05 for x in h)


def test_the_route_serves_ratios():
    from concordance.web.routes import word

    class R:
        query = {"scope": "ratios"}

    rf._CACHE[(rf.HEADLINE[0], rf.HEADLINE[1], rf.TRIALS, rf.SEED, True)] = rf.find(trials=20)
    status, body = word.get_music(R())
    assert status == 200 and "hydrogen" in body and len(body["grid"]) == len(rf.GRID)
