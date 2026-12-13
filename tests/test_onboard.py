"""The onboard Bible: one pinned edition, every word numbered, the Words in Red first.

The source here is a small stand-in zip in the pinned source's own USFM form (World English Bible text, public
domain), so every rule is tested without the 3 MB download. The pin on the real edition's hash is tested by value.
"""
from __future__ import annotations

import hashlib
import io
import sqlite3
import zipfile

import pytest

from concordance import onboard

GEN = (
    "\\id GEN World English Bible (WEB)\n\\ide UTF-8\n\\h Genesis\n\\toc1 The First Book of Moses\n\\mt1 Genesis\n"
    "\\c 1\n\\p\n"
    '\\v 1 \\w In|strong="H8064"\\w* \\w the|strong="H1254"\\w* \\w beginning|strong="H7225"\\w*, '
    '\\w God|strong="H8064"\\w*\\f + \\fr 1:1 \\ft The Hebrew word rendered “God” is “Elohim”.\\f* '
    '\\w created|strong="H1254"\\w* the heavens and the earth.\n'
)
PSA = (
    "\\id PSA World English Bible (WEB)\n\\mt1 The Psalms\n\\cl Psalm\n\\c 3\n\\ms1 BOOK 1\n"
    "\\d A Psalm by David, when he fled.\n"
    "\\q1\n\\v 1 LORD, how my adversaries have increased!\n"
    "\\q2 Many rise up against me. \\qs Selah.\\qs*\n"
)
JHN = (
    "\\id JHN 43-JHN-web.sfm World English Bible (WEB)\n\\mt1 John\n\\c 3\n\\p\n"
    '\\v 16 \\wj \\+w For|strong="G1063"\\+w* \\+w God|strong="G2316"\\+w* so loved \\+w the|strong="G1519"\\+w* '
    '\\+w world|strong="G2889"\\+w*, that he gave his only born\\wj*\\f + \\fr 3:16 \\ft The phrase “only born” is '
    'from the Greek.\\f* \\wj \\+w Son|strong="G5207"\\+w*.\\wj*\n'
    '\\v 17 \\wj For God didn’\\+w t|strong="G3588"\\+w* send his Son to judge the world.\\wj*\n'
    "\\v 18 \\f + \\fr 3:18 \\ft Some manuscripts add a line here.\\f*\n"
    '\\v 22 After these things, Jesus came with his disciples into the \\w land|strong="G1093,G5561"\\w* of Judea. '
    "He loved the world.\n"
)
FRONT = "\\id FRT front matter\n\\mt1 World English Bible\n\\c 1\n\\p\n\\v 1 Not a book of the 66.\n"


def make_zip(**books: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for i, (name, text) in enumerate(books.items()):
            z.writestr(f"{i:02d}-{name}.usfm", text.encode("utf-8"))
        z.writestr("copr.htm", "<p>public domain</p>")
    return buf.getvalue()


ZIP = make_zip(FRT=FRONT, GEN=GEN, PSA=PSA, JHN=JHN)
SHA = hashlib.sha256(ZIP).hexdigest()
EXPECT = {"books": 3, "chapters": 3, "verses": 5, "red_spans": 3}


@pytest.fixture()
def db(tmp_path):
    src = tmp_path / "src.zip"
    src.write_bytes(ZIP)
    out = tmp_path / "onboard" / "web_words.db"
    onboard.build(src, out, sha256=SHA, expected=EXPECT)
    return out


def words(text: str):
    return list(onboard.parse_book(text))


# ---- the pin ---------------------------------------------------------------------------------------------------

def test_the_pinned_edition_is_the_downloaded_web_by_its_hash():
    assert onboard.EDITION["sha256"] == "97241a139e4ef0f0e8e544b28eb56e2cf2f3ccfdb7f40856851eb333e5065c1a"
    assert onboard.EDITION["id"] == "engwebp"
    assert dict(onboard.EXPECTED) == {"books": 66, "chapters": 1189, "verses": 31098, "red_spans": 2290}
    assert len(onboard.BOOKS) == 66 and len(set(onboard.BOOKS)) == 66


def test_the_pin_cannot_be_changed_at_runtime():
    with pytest.raises(TypeError):
        onboard.EDITION["sha256"] = "0" * 64  # type: ignore[index]


def test_bytes_that_are_not_the_pinned_edition_are_refused(tmp_path):
    src = tmp_path / "src.zip"
    src.write_bytes(ZIP)
    with pytest.raises(onboard.SourceRefused, match="not the pinned edition"):
        onboard.build(src, tmp_path / "x.db")                       # the real pin, the stand-in's bytes
    assert not (tmp_path / "x.db").exists()


def test_one_changed_byte_is_refused(tmp_path):
    changed = make_zip(FRT=FRONT, GEN=GEN.replace("created", "made"), PSA=PSA, JHN=JHN)
    src = tmp_path / "src.zip"
    src.write_bytes(changed)
    with pytest.raises(onboard.SourceRefused):
        onboard.build(src, tmp_path / "x.db", sha256=SHA, expected=EXPECT)


def test_a_refused_build_leaves_the_standing_index_as_it_was(db, tmp_path):
    before = db.read_bytes()
    src = tmp_path / "src.zip"
    with pytest.raises(onboard.SourceRefused, match="5 verses"):
        onboard.build(src, db, sha256=SHA, expected={**EXPECT, "verses": 6})
    assert db.read_bytes() == before


# ---- numbering -------------------------------------------------------------------------------------------------

def test_every_word_is_numbered_from_one_in_the_order_printed():
    ws = [w for w in words(GEN) if w.verse == 1]
    assert [w.word for w in ws] == ["In", "the", "beginning", "God", "created", "the", "heavens", "and", "the", "earth"]
    assert [w.n for w in ws] == list(range(1, 11))
    assert ws[3].address == "GEN.1.1.4"


def test_a_footnote_is_not_scripture_and_takes_no_number():
    assert "Elohim" not in [w.word for w in words(GEN)]
    assert "phrase" not in [w.word for w in words(JHN)]


def test_titles_and_headings_take_no_number_and_a_psalm_title_is_verse_zero():
    ws = words(PSA)
    assert [w.word for w in ws if w.verse == 0] == ["A", "Psalm", "by", "David", "when", "he", "fled"]
    assert "BOOK" not in [w.word for w in ws] and "Psalms" not in [w.word for w in ws]
    assert [w.word for w in ws if w.verse == 1][-3:] == ["against", "me", "Selah"]


def test_a_word_split_across_a_tag_is_one_word_and_keeps_the_tag():
    v17 = [w for w in words(JHN) if w.verse == 17]
    didnt = v17[2]
    assert didnt.word == "didn’t" and didnt.strongs == ("G3588",) and didnt.n == 3
    assert onboard.normalize(didnt.word) == "didn't"


def test_the_sources_tags_are_kept_as_given_and_an_untagged_word_has_none():
    v16 = {w.word: w for w in words(JHN) if w.verse == 16}
    assert v16["God"].strongs == ("G2316",)
    assert v16["loved"].strongs == ()
    land = [w for w in words(JHN) if w.word == "land"][0]
    assert land.strongs == ("G1093", "G5561")


def test_a_verse_holding_only_a_footnote_holds_no_words():
    assert not [w for w in words(JHN) if w.verse == 18]


# ---- the Words in Red ------------------------------------------------------------------------------------------

def test_the_red_flag_follows_the_sources_spans_across_a_footnote():
    ws = words(JHN)
    assert all(w.red for w in ws if w.verse in (16, 17))
    assert [w.word for w in ws if w.verse == 16][-1] == "Son"
    assert not any(w.red for w in ws if w.verse == 22)
    assert not any(w.red for w in words(GEN))


def test_an_unbalanced_red_span_is_refused():
    with pytest.raises(onboard.SourceRefused, match="left open"):
        words("\\id JHN x\n\\c 1\n\\v 1 \\wj I am.\n")
    with pytest.raises(onboard.SourceRefused, match="does not balance"):
        words("\\id JHN x\n\\c 1\n\\v 1 I am.\\wj*\n")
    with pytest.raises(onboard.SourceRefused, match="does not balance"):
        words("\\id JHN x\n\\c 1\n\\v 1 \\wj I \\wj am.\\wj*\n")


def test_a_book_outside_the_66_and_a_verse_range_are_refused():
    with pytest.raises(onboard.SourceRefused, match="not one of the 66"):
        words(FRONT)
    with pytest.raises(onboard.SourceRefused, match="not a whole number"):
        words("\\id JHN x\n\\c 1\n\\v 1-2 In the beginning.\n")


def test_front_matter_in_the_zip_is_left_out_and_books_come_in_canon_order():
    ws = list(onboard.read_source(ZIP, sha256=SHA))
    seen = []
    for w in ws:
        if w.book not in seen:
            seen.append(w.book)
    assert seen == ["GEN", "PSA", "JHN"]


def test_a_book_twice_in_the_zip_is_refused():
    twice = make_zip(GEN=GEN, GEN2=GEN)
    with pytest.raises(onboard.SourceRefused, match="twice"):
        list(onboard.read_source(twice, sha256=hashlib.sha256(twice).hexdigest()))


# ---- the built index and its referee ---------------------------------------------------------------------------

def test_the_build_records_whole_counts(db):
    with onboard.Onboard(db) as ob:
        ed = ob.edition()
    assert (ed["books"], ed["chapters"], ed["verses"]) == (3, 3, 5)
    assert ed["sha256"] == SHA and ed["alignment"] == "machine, unreviewed"
    assert ed["red_words"] == 23 and ed["red_verses"] == 2 and ed["red_spans"] == 3
    assert ed["words"] == 10 + 7 + 12 + 13 + 10 + 17


def test_the_referee_passes_a_whole_index_and_names_what_is_wrong(db):
    with onboard.Onboard(db) as ob:
        assert ob.check(sha256=SHA, expected=EXPECT) == []
        assert any("the pin is" in w for w in ob.check(expected=EXPECT))          # against the real pin
        assert any("verses" in w for w in ob.check(sha256=SHA, expected={**EXPECT, "verses": 6}))


def test_the_referee_catches_a_missing_word_and_a_stray_tag(db):
    con = sqlite3.connect(db)
    con.execute("DELETE FROM words WHERE book='GEN' AND verse=1 AND n=4")
    con.commit()
    con.close()
    with onboard.Onboard(db) as ob:
        wrong = ob.check(sha256=SHA, expected=EXPECT)
    assert any("not numbered 1..k" in w for w in wrong)
    assert any("point at no word" in w for w in wrong)
    assert any("its own record says" in w for w in wrong)


def test_an_index_is_opened_read_only_and_a_missing_one_says_how_to_build_it(db, tmp_path):
    with onboard.Onboard(db) as ob:
        with pytest.raises(sqlite3.OperationalError):
            ob._con.execute("DELETE FROM words")
    with pytest.raises(FileNotFoundError, match="build it"):
        onboard.Onboard(tmp_path / "none.db")


# ---- the reads -------------------------------------------------------------------------------------------------

def test_an_address_reads_one_word_and_a_bad_address_is_refused(db):
    with onboard.Onboard(db) as ob:
        assert ob.at("JHN.3.16.2") == {"address": "JHN.3.16.2", "ref": "JHN 3:16", "word": "God",
                                       "strongs": ["G2316"], "red": True}
        assert ob.at("jhn.3.16.2")["word"] == "God"
        assert ob.at("JHN.3.16.99") is None
        for bad in ("JHN 3:16", "XXX.1.1.1", "JHN.3.16"):
            with pytest.raises(ValueError):
                ob.at(bad)
        assert [w["address"] for w in ob.verse("gen", 1, 1)][:2] == ["GEN.1.1.1", "GEN.1.1.2"]


def test_a_word_is_found_with_the_words_in_red_first_and_whole_counts(db):
    with onboard.Onboard(db) as ob:
        occ = ob.occurrences("World", limit=1)
    red, rest = occ["tiers"]
    assert [t["tier"] for t in occ["tiers"]] == ["words_in_red", "rest_of_scripture"]
    assert (red["count"], rest["count"], occ["total"]) == (2, 1, 3)
    assert red["shown"] == 1 and red["words"][0]["address"] == "JHN.3.16.6"
    assert rest["words"][0]["address"] == "JHN.3.22.17"
    assert red["verses"] == 2


def test_the_match_is_the_whole_word(db):
    with onboard.Onboard(db) as ob:
        assert ob.occurrences("love")["total"] == 0
        assert ob.occurrences("loved")["total"] == 2
        assert ob.occurrences("didn't")["total"] == 1
        for bad in ("", "two words", "G26", "lov%"):
            with pytest.raises(ValueError):
                ob.occurrences(bad)


def test_the_first_rule_reads_down_the_chain(db):
    with onboard.Onboard(db) as ob:
        assert ob.first_rule("loved")["stands_on"] == "words_in_red"            # in red and below it
        assert ob.first_rule("Son")["stands_on"] == "words_in_red"
        assert ob.first_rule("beginning")["stands_on"] == "rest_of_scripture"   # not in red: down the chain
        nowhere = ob.first_rule("tithe")
        assert nowhere["stands_on"] is None and nowhere["below_scripture"] == "not in this source"
        assert "not a ruling on a topic" in nowhere["reads"]


def test_a_read_by_strongs_number_says_it_counts_machine_tags(db):
    with onboard.Onboard(db) as ob:
        got = ob.tagged("g2889")
        assert got["alignment"] == "machine, unreviewed" and "not occurrences of the word" in got["counts"]
        assert got["total"] == 1 and got["tiers"][0]["english"] == {"world": 1}
        assert ob.tagged("H8064")["tiers"][1]["english"] == {"god": 1, "in": 1}  # the source's own wrong tags, kept
        assert ob.tagged("G5561")["total"] == 1                                    # a word with two numbers
        assert ob.tagged("G25")["total"] == 0
        with pytest.raises(ValueError):
            ob.tagged("love")
