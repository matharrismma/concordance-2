"""The statement bank (bank.py) on INVENTED texts: a two-episode script, three Bible-shaped verses and a plain text.
No real source is in this repository; a node seeds its own bank under data/bank/."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import pytest  # noqa: E402

from concordance import bank  # noqa: E402
from concordance.config import EngineConfig  # noqa: E402
from concordance.web import api  # noqa: E402

SCRIPT = """============================================================
THE LANTERN
Episode 1 of 2: The Shore
Prologue and Chapter 1
============================================================

PRODUCTION NOTES
(Remove this header before uploading)
----------------------------------------
  VOICE: Calm. The keeper's line should land.
----------------------------------------

MARKERS IN TEXT:
  [BREAK] = Scene break.

============================================================
[CHAPTER]

Prologue

The Keeper

[BREAK]

The keeper climbed the stairs at dusk. He counted
them, as always: forty-one.

‘Is the lamp lit?’ the boy asked. It was not.

[CHAPTER]

Chapter 1

The Letter

[BREAK]

> To the keeper of the lamp:
>
> Keep the light burning. The ships are late.

[HOLD 6]

He read it twice.

[END OF EPISODE]
"""

SECOND = SCRIPT.replace("Episode 1 of 2: The Shore", "Episode 2 of 2: The Return").replace(
    "He read it twice.", "The ships came home.")


VERSES = [{"book": "Psalms", "chapter": 1, "verse": 1, "text": "Blessed is the man who keeps the light."},
          {"book": "Psalms", "chapter": 1, "verse": 2, "text": "He waits for ships. He is not late."},
          {"book": "Psalms", "chapter": 2, "verse": 1, "text": "Why do the nations rage?"}]

PLAIN = """A short essay on lamps.

Chapter 1: Oil

Lamps burn oil. Oil comes from olives.

Chapter 2: Wicks

A wick draws the oil up.
"""


def op(path, q):
    return api.dispatch("GET", path, q, None, EngineConfig(), operator=True)


def anyone(path, q):
    return api.dispatch("GET", path, q, None, EngineConfig())


def test_the_production_notes_are_not_the_text():
    ep = bank.parse_script(SCRIPT)
    assert (ep["book"], ep["episode"], ep["of"], ep["title"]) == ("THE LANTERN", 1, 2, "The Shore")
    text = " ".join(p for c in ep["chapters"] for p in c["paragraphs"])
    assert "VOICE" not in text and "Remove this header" not in text


def test_script_chapters_paragraphs_and_letters():
    ep = bank.parse_script(SCRIPT)
    assert [(c["heading"], c["title"]) for c in ep["chapters"]] == [("Prologue", "The Keeper"), ("Chapter 1", "The Letter")]
    assert ep["chapters"][0]["paragraphs"][0] == "The keeper climbed the stairs at dusk. He counted them, as always: forty-one."
    assert ep["chapters"][1]["paragraphs"][:2] == ["To the keeper of the lamp:",
                                                   "Keep the light burning. The ships are late."]


def test_the_markers_become_silences():
    flow = bank.parse_script(SCRIPT)["flow"]
    assert [(x["mark"], x["pause"]) for x in flow if "pause" in x] == [
        ("CHAPTER", 4.5), ("BREAK", 2.5), ("CHAPTER", 4.5), ("BREAK", 2.5), ("HOLD", 6.0)]


def test_sentences_end_after_closing_quotes():
    assert bank.sentences("\u2018Is the lamp lit?\u2019 the boy asked. It was not.") == [
        "\u2018Is the lamp lit?\u2019 the boy asked.", "It was not."]


def test_statements_are_verbatim_numbered_and_placed():
    built = bank.build("lantern", bank.feed_script([SECOND, SCRIPT]), kind="script")
    st = built["statements"]
    assert [s["n"] for s in st] == list(range(1, len(st) + 1))
    assert st[0] == {"n": 1, "id": "lantern:1", "source": "lantern", "section": "1",
                     "place": "episode 1, Prologue (The Keeper), paragraph 1",
                     "text": "The keeper climbed the stairs at dusk."}
    assert st[-1]["section"] == "2" and st[-1]["text"] == "The ships came home."
    assert built["source"]["title"] == "The Lantern"


def test_a_verse_is_one_statement_and_a_chapter_one_section():
    built = bank.build("web", bank.feed_bible(VERSES), kind="bible", public=True)
    assert [s["text"] for s in built["statements"]][1] == "He waits for ships. He is not late."
    assert [s["place"] for s in built["statements"]] == ["Psalms 1:1", "Psalms 1:2", "Psalms 2:1"]
    assert [s["key"] for s in built["source"]["sections"]] == ["Psalms 1", "Psalms 2"]


def test_plain_text_sections_at_chapter_lines():
    built = bank.build("lamps", bank.feed_text(PLAIN, "Lamps"))
    assert [s["title"] for s in built["source"]["sections"]] == ["Lamps", "Chapter 1: Oil", "Chapter 2: Wicks"]
    assert [s["text"] for s in built["statements"]][1:3] == ["Lamps burn oil.", "Oil comes from olives."]
    assert built["statements"][2]["place"] == "Chapter 1: Oil, paragraph 1"


def test_the_vocabulary_counts_words_and_where_they_are():
    v = bank.build("lantern", bank.feed_script([SCRIPT]))["vocabulary"]
    assert v["keeper"]["count"] == 2 and v["keeper"]["in"] == [1, 5]
    assert "forty" in v and "is" in v


def test_a_long_paragraph_is_cut_between_sentences_within_one_call():
    para = " ".join(f"Sentence number {i} is here and it is not short at all." for i in range(60))
    pieces = bank._pieces(para)
    assert len(pieces) > 1 and all(len(x) <= bank.SPOKEN_MAX for x in pieces)
    assert " ".join(pieces) == para


@pytest.fixture()
def held(tmp_path, monkeypatch):
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    bank.write(tmp_path / "bank" / "lantern",
               bank.build("lantern", bank.feed_script([SCRIPT, SECOND]), by="A. Writer", kind="script"))
    bank.write(tmp_path / "bank" / "web", bank.build("web", bank.feed_bible(VERSES), kind="bible", public=True))
    return tmp_path


def test_the_bank_lists_what_this_reader_may_see(held):
    assert [s["id"] for s in op("/bank", {})[1]["sources"]] == ["lantern", "web"]
    assert [s["id"] for s in anyone("/bank", {})[1]["sources"]] == ["web"]


def test_a_word_across_the_whole_bank(held):
    s, p = op("/bank/word", {"w": "Ships"})
    assert s == 200 and p["count"] == 4
    assert [(b["source"], b["count"]) for b in p["by_source"]] == [("lantern", 3), ("web", 1)]
    assert p["statements"][0]["cite"] == "The Lantern, episode 1, Chapter 1 (The Letter), paragraph 2, statement 7"
    s, p = anyone("/bank/word", {"w": "ships"})
    assert p["count"] == 1 and p["statements"][0]["cite"] == "World English Bible, Psalms 1:2, statement 2"


def test_reading_a_section_is_pieces_and_silences(held):
    s, p = op("/bank/read", {"source": "lantern", "section": "1"})
    assert s == 200 and p["section_title"] == "Episode 1: The Shore" and p["silence_seconds"] == 20.0
    assert ["say" if "say" in x else x["mark"] for x in p["items"]][:4] == ["CHAPTER", "say", "BREAK", "say"]
    s, p = anyone("/bank/read", {"source": "web", "section": "Psalms 1"})
    assert s == 200 and [x["say"] for x in p["items"] if "say" in x][0] == "Psalms, chapter 1."
    assert op("/bank/read", {"source": "lantern", "section": "9"})[0] == 404


def test_discussion_answers_from_every_source_it_may_see(held):
    s, p = op("/bank/ask", {"q": "Why were the ships late?"})
    assert s == 200 and p["terms"] == ["ships", "late"] and p["sources"] == ["lantern", "web"]
    assert p["statements"][0]["text"] == "The ships are late."
    assert any(x["source"] == "web" for x in p["statements"])
    assert p["questions"][0]["ask"].startswith("\u201clate\u201d is in 3 statements. Here is another: ")
    s, p = op("/bank/ask", {"q": "ships", "source": "web"})
    assert [x["source"] for x in p["statements"]] == ["web"]


def test_discussion_says_when_the_bank_does_not_reach_the_question(held):
    s, p = op("/bank/ask", {"q": "submarines and radar"})
    assert s == 200 and p["statements"] == [] and p["questions"] == []
    assert p["not_in_bank"] == ["submarines", "radar"] and "does not use" in p["note"]


def test_a_question_word_finds_its_other_forms(held):
    s, p = op("/bank/ask", {"q": "the keeper's stair", "source": "lantern"})
    assert p["statements"][0]["text"] == "The keeper climbed the stairs at dusk."


def test_a_private_source_is_not_there_for_anyone_but_the_operator(held):
    for path, q in (("/bank", {"source": "lantern"}), ("/bank/statements", {"source": "lantern"}),
                    ("/bank/word", {"source": "lantern", "w": "ships"}),
                    ("/bank/read", {"source": "lantern", "section": "1"}),
                    ("/bank/ask", {"source": "lantern", "q": "ships"})):
        s, p = anyone(path, q)
        assert s == 404 and p["code"] == "NOT_HELD", path
    assert anyone("/bank/statements", {"source": "../etc"})[0] == 404


def test_the_bank_is_never_committed():
    assert "data/bank/" in (ROOT / ".gitignore").read_text(encoding="utf-8")
