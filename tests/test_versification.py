"""English and Hebrew verse numbers (strongs/versification.py) and the tools that read concordance.db.

Found 2026-12-19: original_words and cross_references refused "Psalm 19:1" (only "Psalms" parsed), and given
"Psalms 19:1" they read the Hebrew 19:1, which is the psalm's title, so the cross-references were twenty
other psalm titles. Malachi 4 had no original words at all (it is Hebrew Malachi 3:19-24).
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from concordance.strongs import Concordance  # noqa: E402
from concordance.strongs.versification import _SEGMENTS, is_title, to_english, to_hebrew  # noqa: E402


def test_a_titled_psalm_moves_by_its_title():
    assert to_hebrew(19, 19, 1) == (19, 19, 2)
    assert to_hebrew(19, 51, 1) == (19, 51, 3)          # a two-verse title
    assert to_english(19, 19, 2) == (19, 19, 1)
    assert to_english(19, 19, 1) == (19, 19, 0) and is_title(19, 19, 1)
    assert to_english(19, 51, 2) == (19, 51, 0) and is_title(19, 51, 2)
    assert to_hebrew(19, 23, 1) == (19, 23, 1) and not is_title(19, 23, 1)   # Psalm 23's title is inside v1


def test_chapter_edges_that_sit_elsewhere():
    assert to_hebrew(39, 4, 1) == (39, 3, 19) and to_hebrew(39, 4, 6) == (39, 3, 24)
    assert to_hebrew(29, 2, 28) == (29, 3, 1) and to_hebrew(29, 3, 21) == (29, 4, 21)
    assert to_hebrew(2, 8, 1) == (2, 7, 26) and to_hebrew(2, 8, 5) == (2, 8, 1)
    assert to_hebrew(1, 31, 55) == (1, 32, 1) and to_hebrew(1, 32, 32) == (1, 32, 33)
    assert to_hebrew(43, 3, 16) == (43, 3, 16)          # the New Testament is left as it is


def test_every_segment_goes_there_and_back():
    for b, ec, ef, el, _hc, _hf in _SEGMENTS:
        for v in range(ef, min(el, ef + 40) + 1):
            if (b, ec, v) in {(19, 13, 6), (16, 7, 73)}:   # two English verses in one Hebrew verse
                continue
            assert to_english(*to_hebrew(b, ec, v)) == (b, ec, v), (b, ec, v)


def _fixture() -> Concordance:
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE concordance (b INTEGER,c INTEGER,v INTEGER,word_pos INTEGER,word TEXT,strongs TEXT)")
    conn.executemany("INSERT INTO concordance VALUES (?,?,?,?,?,?)", [
        # Hebrew Psalm 19:1 is the title, 19:2 "the heavens declare the glory of God"
        (19, 19, 1, 0, "lamnatseach", "H5329"), (19, 19, 1, 1, "mizmor", "H4210"), (19, 19, 1, 2, "ledavid", "H1732"),
        (19, 19, 2, 0, "hashamayim", "H8064"), (19, 19, 2, 1, "mesapperim", "H5608"), (19, 19, 2, 2, "kevod", "H3519"),
        (19, 20, 1, 0, "lamnatseach", "H5329"), (19, 20, 1, 1, "mizmor", "H4210"), (19, 20, 1, 2, "ledavid", "H1732"),
        (1, 1, 1, 0, "hashamayim", "H8064"),
        (19, 8, 4, 0, "shameka", "H8064"),              # English Psalm 8:3 "your heavens"
        (39, 3, 19, 0, "yom", "H3117"),
    ])
    web = sqlite3.connect(":memory:")
    web.execute("CREATE TABLE t_web (b INTEGER,c INTEGER,v INTEGER,t TEXT)")
    web.executemany("INSERT INTO t_web VALUES (?,?,?,?)", [
        (19, 19, 1, "The heavens declare the glory of God."), (19, 19, 2, "Day after day they pour out speech,"),
        (1, 1, 1, "In the beginning, God created the heavens and the earth."),
        (19, 8, 3, "When I consider your heavens,"), (19, 8, 4, "what is man,"),
    ])
    c = Concordance()
    c._conc, c._web = conn, web
    return c


def test_psalm_and_psalms_both_read():
    c = _fixture()
    assert c._ref_to_bcv("Psalm 19:1") == c._ref_to_bcv("Psalms 19:1") == c._ref_to_bcv("Ps 19:1") == (19, 19, 2)


def test_cross_references_of_psalm_19_1_are_verses_not_titles():
    r = _fixture().cross_references("Psalm 19:1")
    assert r["status"] == "ok" and r["ref"] == "Psalms 19:1"
    assert r["source_strongs"] == ["H8064", "H5608", "H3519"]
    refs = [x["ref"] for x in r["cross_references"]]
    assert refs == ["Genesis 1:1", "Psalms 8:3"]        # English numbers, no psalm titles
    by = {x["ref"]: x["web_text"] for x in r["cross_references"]}
    assert by["Psalms 8:3"] == "When I consider your heavens,"


def test_word_places_are_english_numbered_and_name_a_title():
    c = _fixture()
    refs = [x["ref"] for x in c.word_occurrences("H8064")["verses"]]
    assert refs == ["Genesis 1:1", "Psalms 8:3", "Psalms 19:1"]
    titles = [x for x in c.word_occurrences("H5329")["verses"]]
    assert [x["ref"] for x in titles] == ["Psalms 19 (title)", "Psalms 20 (title)"]
    assert all(x["web_text"] == "" for x in titles)


def test_malachi_4_reads_hebrew_3():
    c = _fixture()
    assert c._ref_to_bcv("Malachi 4:1") == (39, 3, 19)
    assert c._en_ref(39, 3, 19) == "Malachi 4:1"
