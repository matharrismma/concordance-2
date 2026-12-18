"""The land under the sky: the places of the Bible in Google Earth, the journeys between them, and the land every
expert meets when a question names a place (bible_places.journey/land_for, GET /places, faces.compose).

Needs no corpus: the coordinates are in the table, so these run on a clean clone."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from concordance import bible_places  # noqa: E402

def test_a_journey_measures_only_what_the_table_holds():
    for j in bible_places.JOURNEYS:
        r = bible_places.journey(j["id"])
        held = [s for s in r["stops"] if s["lat"] is not None]
        assert len(held) >= 2, j["id"]
        assert r["missing"] == [s["name"] for s in r["stops"] if s["lat"] is None], "a missing stop is named"
        assert all(bible_places.get(s["name"]) is None or "lat" not in bible_places.get(s["name"])
                   for s in r["stops"] if s["lat"] is None), "a stop with no coordinates is never guessed"
        assert abs(sum(l["km"] for l in r["legs"]) - r["km"]) < 0.2
        if r["missing"] or not j["on_foot"]:
            assert "walk_days" not in r, "walking days only for a walk measured end to end"


def test_nazareth_to_bethlehem_is_about_111_km():
    # an independent check: the WGS84 geodesic between the same two points is 110.9 km (the core's
    # geography.geodesic_distance, Vincenty on the ellipsoid); the sphere is 0.3% over it,
    # inside the half percent a sphere can cost
    d = bible_places.km_between(bible_places.get("Nazareth"), bible_places.get("Bethlehem"))
    assert 110.5 < d < 111.8
    r = bible_places.journey("nativity")
    assert r["walk_days"] == round(r["km"] / bible_places.WALK_KM_PER_DAY, 1)
    assert "longer" in r["walk_means"], "the assumption is stated where it is used"


def test_a_sentence_names_places_as_whole_words():
    got = [p["name"] for p in bible_places.named_in(
        "From Dan to Beersheba; Daniel danced by the Jordan, at Bethany beyond the Jordan, near Calvary")]
    assert got == ["Dan", "Beersheba", "Jordan River", "Bethany beyond the Jordan", "Golgotha (Calvary)"]
    assert bible_places.named_in("help me plan a budget") == []
    assert bible_places.land_for("help me plan a budget") == {}, "the land stays silent when no place is named"


def test_earth_links_open_only_where_a_place_is_pinned():
    for p in bible_places.PLACES:
        u = bible_places.earth_url(p)
        if "lat" in p:
            assert u.startswith(f"https://earth.google.com/web/@{p['lat']},{p['lon']},")
        else:
            assert u is None


def test_the_route_serves_journeys_and_sentences():
    from concordance.web.api import dispatch
    from concordance.config import EngineConfig
    wit = EngineConfig("witness")
    st, body = dispatch("GET", "/places", {"journey": "paul2"}, None, wit)
    assert st == 200 and "Troas" in body["missing"]
    st, _ = dispatch("GET", "/places", {"journey": "atlantis"}, None, wit)
    assert st == 404
    st, body = dispatch("GET", "/places", {"journeys": "1"}, None, wit)
    assert st == 200 and body["count"] == len(bible_places.JOURNEYS)
    st, body = dispatch("GET", "/places", {"q": "Nazareth to Bethlehem"}, None, wit)
    assert st == 200 and body["between"][0]["from"] == "Nazareth"


def test_every_expert_meets_the_land_and_the_planner_takes_journeys():
    from concordance import faces
    r = faces.direct("How far was the journey from Nazareth to Bethlehem?")
    assert r["routed"] == "face_planner"
    land = r["served"]["land"]
    assert [p["name"] for p in land["places"]] == ["Nazareth", "Bethlehem"]
    assert land["places"][0]["earth"].startswith("https://earth.google.com/web/@")
    assert faces.compose("face_steward", "help me budget for rent")["land"] == {}

