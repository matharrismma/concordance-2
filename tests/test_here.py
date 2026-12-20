"""GET /here: every layer at one passage. The passage reader is injected, so this runs in a clean clone."""
from __future__ import annotations

from concordance import here as H


def _reader(text, ref="Mark 1:21"):
    return lambda r: {"status": "ok", "ref": ref, "verses": [{"ref": ref, "verse": 21, "text": text}]}


def test_a_place_named_in_the_words_is_on_the_land_with_an_earth_link_only_when_located():
    d = H.here("Mark 1:21", read=_reader("They went into Capernaum, and he taught in the synagogue."))
    names = {p["name"]: p for p in d["land"]}
    assert "Capernaum" in names and names["Capernaum"]["why"] == "named in the passage"
    cap = names["Capernaum"]
    assert cap["status"] == "located" and cap["earth"].startswith("https://earth.google.com/web/@")
    for p in d["land"]:
        assert ("earth" in p) == (p.get("lat") is not None)


def test_a_disputed_place_stays_disputed_and_an_unlocated_one_gets_no_pin():
    d = H.here("Exodus 19:20", read=_reader("Yahweh came down on Mount Sinai", "Exodus 19:20"))
    si = [p for p in d["land"] if p["name"].startswith("Mount Sinai")]
    assert si and si[0]["status"] == "disputed" and si[0]["candidates"]
    d = H.here("Luke 24:13", read=_reader("two of them were going to a village named Emmaus", "Luke 24:13"))
    em = [p for p in d["land"] if p["name"] == "Emmaus"]
    assert em and em[0]["status"] == "unlocated" and "earth" not in em[0]


def test_the_sky_stops_at_its_verses_and_the_village_names_a_face_or_none():
    d = H.here("Hebrews 11:3", read=_reader("By faith we understand that the universe has been framed by the word "
                                             "of God", "Hebrews 11:3"))
    assert any(s["ref"] == "Hebrews 11:3" for s in d["sky"])
    assert d["village"] is None or {"id", "name", "words"} <= set(d["village"])
    assert d["check"]["text"].startswith("By faith")


def test_a_passage_that_cannot_be_read_says_so():
    d = H.here("Nowhere 9:9", read=lambda r: {"status": "not_found", "detail": "no such book"})
    assert d["status"] == "not_found" and "land" not in d


def test_book_chapter_reads_numbered_books():
    assert H.book_chapter("1 Samuel 17:4") == ("1 samuel", 17)
    assert H.book_chapter("Psalm 23") == ("psalm", 23)
    assert H.book_chapter("nonsense") is None


def test_the_village_names_the_matched_words_not_the_face_scope_list():
    d = H.here("Psalm 19:1", read=_reader("The heavens declare the glory of God. The expanse shows his handiwork.",
                                          "Psalm 19:1"))
    v = d["village"]
    assert v and v["name"] == "the Shepherd" and "scope" not in v
    assert v["words"] == ["god"]
