"""The statement bank and vocabulary for Matt's books (novel.py), on an INVENTED two-chapter script: his own text is
unpublished and stays on the box, so none of it is in this repository."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import pytest  # noqa: E402

from concordance import novel  # noqa: E402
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


def test_the_production_notes_are_not_the_book():
    ep = novel.parse_script(SCRIPT)
    assert (ep["book"], ep["episode"], ep["of"], ep["title"]) == ("THE LANTERN", 1, 2, "The Shore")
    text = " ".join(p for c in ep["chapters"] for p in c["paragraphs"])
    assert "VOICE" not in text and "Remove this header" not in text


def test_chapters_paragraphs_and_letters():
    ep = novel.parse_script(SCRIPT)
    assert [(c["heading"], c["title"]) for c in ep["chapters"]] == [("Prologue", "The Keeper"), ("Chapter 1", "The Letter")]
    assert ep["chapters"][0]["paragraphs"][0] == "The keeper climbed the stairs at dusk. He counted them, as always: forty-one."
    # the "> " of a dictated letter is layout; a bare ">" ends a paragraph inside it
    assert ep["chapters"][1]["paragraphs"][:2] == ["To the keeper of the lamp:",
                                                   "Keep the light burning. The ships are late."]


def test_the_reading_flow_keeps_the_markers_as_silences():
    flow = novel.parse_script(SCRIPT)["flow"]
    pauses = [(x["mark"], x["pause"]) for x in flow if "pause" in x]
    assert pauses == [("CHAPTER", 4.5), ("BREAK", 2.5), ("CHAPTER", 4.5), ("BREAK", 2.5), ("HOLD", 6.0)]
    assert flow[1] == {"say": "Prologue. The Keeper.", "chapter": 0, "heading": True}


def test_sentences_end_after_closing_quotes():
    assert novel.sentences("‘Is the lamp lit?’ the boy asked. It was not.") == [
        "‘Is the lamp lit?’ the boy asked.", "It was not."]


def test_statements_are_verbatim_numbered_and_located():
    built = novel.build("lantern", [novel.parse_script(SECOND), novel.parse_script(SCRIPT)])
    st = built["statements"]
    assert [s["n"] for s in st] == list(range(1, len(st) + 1))
    assert st[0] == {"n": 1, "id": "lantern:1", "episode": 1, "chapter": 1, "heading": "Prologue",
                     "chapter_title": "The Keeper", "paragraph": 1, "text": "The keeper climbed the stairs at dusk."}
    assert st[-1]["episode"] == 2 and st[-1]["text"] == "The ships came home."
    assert built["book"]["title"] == "The Lantern"


def test_the_vocabulary_counts_words_and_where_they_are():
    built = novel.build("lantern", [novel.parse_script(SCRIPT)])
    v = built["vocabulary"]
    assert v["keeper"]["count"] == 2 and v["keeper"]["in"] == [1, 5]
    assert "forty" in v and "is" in v    # curly quotes and hyphens do not hide a word


@pytest.fixture()
def held(tmp_path, monkeypatch):
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    novel.write(tmp_path / "novels" / "lantern",
                novel.build("lantern", [novel.parse_script(SCRIPT), novel.parse_script(SECOND)], by="A. Writer"))
    return tmp_path


def test_the_doors_answer_from_the_bank(held):
    cfg = EngineConfig()
    s, p = api.dispatch("GET", "/novel", {}, None, cfg, operator=True)
    assert s == 200 and p["novels"] == ["lantern"]
    s, p = api.dispatch("GET", "/novel", {"book": "lantern"}, None, cfg, operator=True)
    assert s == 200 and p["episodes"][1]["title"] == "The Return"
    s, p = api.dispatch("GET", "/novel/word", {"book": "lantern", "w": "Ships"}, None, cfg, operator=True)
    assert s == 200 and p["count"] == 3 and p["in_statements"] == 3
    assert p["statements"][0]["cite"] == "The Lantern, episode 1, Chapter 1 (The Letter), statement 7"
    s, p = api.dispatch("GET", "/novel/statements", {"book": "lantern", "episode": "2", "limit": "2"}, None, cfg, operator=True)
    assert s == 200 and [x["episode"] for x in p["statements"]] == [2, 2] and p["next"]
    s, p = api.dispatch("GET", "/novel/word", {"book": "lantern"}, None, cfg, operator=True)
    assert p["words"][0] == {"word": "the", "count": p["words"][0]["count"]}


def test_a_book_this_node_does_not_hold_says_so(held):
    s, p = api.dispatch("GET", "/novel/statements", {"book": "elsewhere"}, None, EngineConfig(), operator=True)
    assert s == 404 and p["code"] == "NOT_HELD"
    s, p = api.dispatch("GET", "/novel/word", {"book": "../etc", "w": "x"}, None, EngineConfig(), operator=True)
    assert s == 404


def test_the_book_text_is_never_committed():
    assert "data/novels/" in (ROOT / ".gitignore").read_text(encoding="utf-8")


def test_reading_an_episode_is_pieces_and_silences(held):
    s, p = api.dispatch("GET", "/novel/read", {"book": "lantern", "episode": "1"}, None, EngineConfig(), operator=True)
    assert s == 200 and p["episode_title"] == "The Shore"
    kinds = ["say" if "say" in x else x["mark"] for x in p["items"]]
    assert kinds == ["CHAPTER", "say", "BREAK", "say", "say", "CHAPTER", "say", "BREAK", "say", "say", "HOLD", "say"]
    assert p["silence_seconds"] == 20.0
    s, p = api.dispatch("GET", "/novel/read", {"book": "lantern", "episode": "9"}, None, EngineConfig(), operator=True)
    assert s == 404


def test_a_long_paragraph_is_cut_between_sentences_within_one_call():
    para = " ".join(f"Sentence number {i} is here and it is not short at all." for i in range(60))
    pieces = novel._pieces(para)
    assert len(pieces) > 1 and all(len(x) <= novel.SPOKEN_MAX for x in pieces)
    assert " ".join(pieces) == para and all(x.endswith(".") for x in pieces)


def test_discussion_answers_with_the_books_own_statements(held):
    s, p = api.dispatch("GET", "/novel/ask", {"book": "lantern", "q": "Why were the ships late?"}, None, EngineConfig(), operator=True)
    assert s == 200 and p["terms"] == ["ships", "late"]
    assert p["statements"][0]["text"] == "The ships are late."
    assert p["statements"][0]["cite"].startswith("The Lantern, episode 1, Chapter 1 (The Letter)")
    asks = [q["ask"] for q in p["questions"]]
    assert asks[0].startswith("The book says “late” in 2 statements")
    assert "Keep the light burning." in asks[1]


def test_discussion_says_when_the_book_does_not_reach_the_question(held):
    s, p = api.dispatch("GET", "/novel/ask", {"book": "lantern", "q": "submarines and radar"}, None, EngineConfig(), operator=True)
    assert s == 200 and p["statements"] == [] and p["questions"] == []
    assert p["not_in_book"] == ["submarines", "radar"] and "does not use" in p["note"]


def test_a_question_word_finds_its_other_forms(held):
    s, p = api.dispatch("GET", "/novel/ask", {"book": "lantern", "q": "the keeper's stair"}, None, EngineConfig(), operator=True)
    assert p["statements"][0]["text"] == "The keeper climbed the stairs at dusk."
    assert p["terms"] == ["keeper's", "stair"] and p["not_in_book"] == []


def test_a_private_book_is_not_there_for_anyone_but_the_operator(held):
    cfg = EngineConfig()
    assert api.dispatch("GET", "/novel", {}, None, cfg)[1]["novels"] == []
    for path, q in (("/novel", {"book": "lantern"}), ("/novel/statements", {"book": "lantern"}),
                    ("/novel/word", {"book": "lantern", "w": "ships"}), ("/novel/read", {"book": "lantern"}),
                    ("/novel/ask", {"book": "lantern", "q": "ships"})):
        s, p = api.dispatch("GET", path, q, None, cfg)
        assert s == 404 and p["code"] == "NOT_HELD", path


def test_a_book_seeded_public_is_there_for_everyone(tmp_path, monkeypatch):
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    novel.write(tmp_path / "novels" / "lantern", novel.build("lantern", [novel.parse_script(SCRIPT)], public=True))
    s, p = api.dispatch("GET", "/novel/ask", {"book": "lantern", "q": "ships"}, None, EngineConfig())
    assert s == 200 and p["statements"]
    assert api.dispatch("GET", "/novel", {}, None, EngineConfig())[1]["novels"] == ["lantern"]
