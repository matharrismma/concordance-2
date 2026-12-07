"""THE VOICE'S ANCHOR — which card a face may name as FOUND (plan A7, 2026-12-07).

The `found` frame says "<source> says: <card>": that the keeping holds something on what was asked. It named the
page's first card whatever it was. On the box, the Counselor answered "my marriage is in conflict and I'm
overwhelmed with grief" with Dorothy Parker's "Men I'm Not Married To": the page held not one of the person's
words, only `i'm`. Now a card may be named only if it holds a word that was asked (either number, words that carry
a subject only), and when no card on the page does, the face says its gap. The page itself never changes.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from concordance import faces  # noqa: E402
from concordance.corpus_db import carries_subject  # noqa: E402

DATA = json.loads((ROOT / "data" / "face_frames.json").read_text(encoding="utf-8"))

PARKER = {"id": "card_gut_parker", "title": "Men I'm Not Married To; Women I'm Not Married To — Dorothy Parker",
          "body": "Men I'm Not Married To; Women I'm Not Married To, by Dorothy Parker. Subjects: Women -- Humor.",
          "shelf": "gutenberg", "source": {"label": "Project Gutenberg (public domain)"}}
PRON = {"id": "card_pron_im", "title": "i'm", "body": "i'm: pronounced (ARPABET) AY1 M; also AH0 M.",
        "shelf": "pronunciation", "source": {"label": "CMU Pronouncing Dictionary"}}
PROWORDS = {"id": "card_comms_prowords", "title": "Prowords — the words that carry meaning on the air",
            "body": "Plain words with fixed meaning keep a channel clear: OVER (I'm done, your turn), OUT (done, closing).",
            "shelf": "communications", "source": {"label": "FCC Part 97 — Amateur Radio Service"}}
LAWHELP = {"id": "card_tool_lawhelp", "title": "LawHelp — free help",
           "body": "LawHelp: Find free legal aid and self-help for civil problems — housing, family, benefits — "
                   "for people who cannot afford a lawyer.",
           "shelf": "access", "source": {"label": "LawHelp"}}


def _serve(face_id, text, hits):
    return faces.compose(face_id, text, crisis_fn=lambda t: False,
                         search_fn=lambda q, shelves=None, limit=6, **kw: list(hits),
                         discern_fn=lambda t, **kw: None, verify_fn=lambda t, **kw: None,
                         faculty_fn=lambda f, t: None)


def test_a_stopword_wearing_an_apostrophe_carries_no_subject():
    for t in ("i'm", "can't", "don't", "isn't", "won't", "you're", "we've", "they'll", "i'd", "that's", "he's"):
        assert not carries_subject(t), t
    for t in ("doctor", "grief", "shepherd's", "god's", "o'clock", "d'artagnan"):
        assert carries_subject(t), t


def test_a_page_that_holds_none_of_the_words_is_a_gap_not_a_found_answer():
    text = "my marriage is in conflict and I'm overwhelmed with grief"
    out = _serve("face_counselor", text, [PARKER, PRON])
    voice = out["voice"]
    assert "found" not in voice, voice["found"]
    assert voice.get("gap") in DATA["face_counselor"]["gap"]
    assert [c["id"] for c in out["gathered"]] == ["card_gut_parker", "card_pron_im"]     # the page is not touched


def test_the_first_card_that_holds_a_word_is_named_and_the_page_keeps_its_order():
    text = "I lost my job, I can't afford rent, and I'm losing my faith"
    out = _serve("face_social_worker", text, [PROWORDS, LAWHELP])
    assert "LawHelp — free help" in out["voice"]["found"] and "gap" not in out["voice"]
    assert [c["id"] for c in out["gathered"]] == ["card_comms_prowords", "card_tool_lawhelp"]


def test_a_card_that_holds_the_words_is_named_as_before():
    hit = {"id": "card_x", "title": "Photosynthesis", "body": "", "source": {"label": "OpenStax Biology"}}
    out = _serve("face_tutor", "explain how photosynthesis works", [hit])
    assert "Photosynthesis" in out["voice"]["found"] and "OpenStax Biology" in out["voice"]["found"]


def test_either_number_holds_the_word_as_the_subject_partition_reads_it():
    hit = {"id": "card_c", "title": "John Gill on Acts 9:25", "shelf": "commentary",
           "body": "Then the disciples took him by night, and let him down by the wall in a basket.",
           "source": {"label": "John Gill's Exposition"}}
    out = _serve("face_shepherd", "what is a disciple", [hit])
    assert "John Gill on Acts 9:25" in out["voice"]["found"]


def test_it_is_judged_against_what_was_asked_not_the_frame_held_home():
    # "my pastor said that ..." is a frame the strip holds home; a card holding only `pastor` is not named
    hit = {"id": "card_p", "title": "Pastor — topical index", "body": "Pastor — where Scripture speaks to it.",
           "source": {"label": "Nave's Topical Bible"}}
    out = _serve("face_shepherd", "my pastor said that the nicene creed came from a council", [hit])
    assert out["context"]["asked"] == "the nicene creed came from a council"
    assert "found" not in out["voice"] and out["voice"].get("gap") in DATA["face_shepherd"]["gap"]


def test_a_question_with_no_word_to_judge_by_names_the_first_card_as_before():
    out = _serve("face_tutor", "what is it", [PRON])
    assert "i'm" in out["voice"]["found"]


def test_a_card_of_any_shape_is_read_without_a_crash():
    odd = {"id": "card_odd", "title": None, "body": None, "bands": ["grief", None],
           "source": "a bare string source"}
    out = _serve("face_counselor", "how do I cope with grief", [odd])
    assert "card_odd" in out["voice"]["found"] and "a bare string source" in out["voice"]["found"]
    assert faces._anchor("how do I cope with grief", [odd]) is odd                     # `grief` is in its bands


def test_the_anchor_never_names_a_card_that_is_not_on_the_page():
    assert faces._anchor("anything at all about grief", []) is None
    assert faces._anchor("grief", [PARKER, PRON]) is None
    assert faces._anchor("grief", [None, PARKER]) is None


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
    print("ALL PASS")
