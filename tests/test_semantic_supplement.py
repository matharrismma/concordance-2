"""The semantic supplement expands what the question is ABOUT, and nothing else.

FOUND BY THE WATCHMAN, and unread for eight weeks. From 2026-10-06 11:49 UTC every hourly walk of
narrowhighway.com reported "a miss stays a miss" BROKEN:

    /search?q=zzqx-vorpal-thrimble           -> nothing_found.                          CORRECT.
    /search?q=what is zzqx-vorpal-thrimble   -> 20 results, the first 'good-natured'.

THE CAUSE. The supplement (corpus._search_impl, added 2026-10-06 11:45 UTC) widens a thin result by
expanding the query with meaning-neighbours from the sealed index and searching again. It handed the
index every word of the query as typed. The index was built with its own, shorter stop list, so
"what" is a word in its table with neighbours of its own — `how know mind good any can`. The matcher
had already dropped "what" as a stopword; the supplement put it back as six content words, and every
card holding one of them came back as an answer.

WHY THE SUBJECT PARTITION DID NOT STOP IT. Its comment said the ranker's partition "keeps it honest".
The partition excludes only when some card HOLDS the subject word. A word no card holds seats nobody,
so nothing is excluded and every card matching an expansion term is served.

It is the 2026-08-01 defect ("what is Mahavira" answered with Marcus Aurelius; test_search_precision)
through a third door, after the first two were closed. Three matchers, and one list for two of them.

EACH MISS HERE HAS BEEN SEEN RED: test_without_the_filter_the_same_question_is_answered_with_junk
runs the same corpus and the same index with the filter taken out, and gets the junk back.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import pytest  # noqa: E402

from concordance import corpus as C  # noqa: E402
from concordance import semantic  # noqa: E402
from concordance.corpus_db import _STOP  # noqa: E402

NONSENSE = "zzqx-vorpal-thrimble"          # the watchman's own term (tools/watch.py)

# A small index in the sealed artifact's shape. "what", "how" and "about" are stopwords to the
# matcher and words to the index, as in the sealed one; "doe" is what the index's stemmer makes of
# "does". "usury" and "harbor" are content words, and their neighbours are the supplement's purpose.
NEIGHBOURS = {
    "what": ["know", "mind", "good"],
    "how": ["know", "good"],
    "about": ["parsec"],
    "doe": ["righteous"],
    "usury": ["interest"],
    "harbor": ["anchor"],
}


def _card(cid: str, title: str, body: str) -> dict:
    return {"id": cid, "title": title, "body": body, "shelf": "fixture", "kind": "note",
            "surface": "secular", "lifecycle_stage": "public"}


def _cards() -> dict:
    cards = {}
    filler = ["river", "granite", "lantern", "compass", "orchard", "anvil", "meadow", "timber"]
    for i in range(48):
        w = filler[i % len(filler)]
        cards[f"fx_fill_{i:02d}"] = _card(f"fx_fill_{i:02d}", f"On the {w}, note {i}",
                                          f"A plain note concerning the {w} and its seasons.")
    for cid, title, body in [
            ("fx_good", "good-natured", "Of a kindly temper; a good disposition toward others."),
            ("fx_mind", "The mind at rest", "A settled mind is quiet and keeps what it attends to."),
            ("fx_know", "To know a trade", "To know a craft is to have done it with the hands."),
            ("fx_parsec", "The parsec", "A parsec is a unit of distance used for the stars."),
            ("fx_righteous", "The righteous", "The righteous shall flourish like the palm tree."),
            ("fx_interest", "Lending at interest", "Interest charged on a loan to a neighbour."),
            ("fx_anchor", "The anchor", "An anchor holds a vessel against wind and tide."),
            ("fx_harbor_1", "The harbor at dawn", "The harbor lay still before the fleet woke."),
            ("fx_harbor_2", "Harbor lights", "A harbor light is kept burning through the night."),
            ("fx_harbor_3", "The old harbor wall", "The harbor wall was laid in dressed stone.")]:
        cards[cid] = _card(cid, title, body)
    return cards


@pytest.fixture()
def keeping(monkeypatch, tmp_path):
    """A fixture corpus and a fixture index, with every gate that could move a ranking switched off."""
    (tmp_path / "semantic_index.json").write_text(
        json.dumps({"words": sorted(NEIGHBOURS), "neighbors": NEIGHBOURS}), encoding="utf-8")
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    for name in ("CONCORDANCE_FREEZE_SHELVES", "CONCORDANCE_STIGMERGY", "CONCORDANCE_ALIGNMENT",
                 "CONCORDANCE_REPELLENT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(semantic, "_CACHE", {})      # the index is read from THIS directory
    assert semantic.available(), "the fixture index did not load — every test below would be vacuous"
    return C.Corpus(_cards())


def _ids(hits) -> list:
    return [h.get("id") for h in hits]


QUESTIONS_ABOUT_NOTHING = [
    f"what is {NONSENSE}",            # the watchman's probe, word for word
    f"how is {NONSENSE}",
    f"what about {NONSENSE}",
    f"what does {NONSENSE}",          # "does" is dropped as itself; its stem "doe" is never read
    f"what's {NONSENSE}",             # a word the matcher keeps, whose stem is the stopword "what"
    "what is mahavira",               # the 2026-08-01 question: a real word this keeping lacks
]


@pytest.mark.parametrize("question", QUESTIONS_ABOUT_NOTHING)
def test_a_question_about_nothing_stays_a_miss(keeping, question):
    assert C._search_impl(keeping, question, 25) == []


@pytest.mark.parametrize("question", QUESTIONS_ABOUT_NOTHING[:3])
def test_without_the_filter_the_same_question_is_answered_with_junk(keeping, monkeypatch, question):
    """The guard, seen red. Same corpus, same index, the filter taken out: the defect returns, and
    every hit it serves is the supplement's own (via="meaning") — the matcher alone still finds
    nothing. A miss test that could not fail this way would prove nothing about the filter."""
    monkeypatch.setattr(C, "_meaning_words", lambda q: str(q).split())
    hits = C._search_impl(keeping, question, 25)
    assert hits, "with every word expanded, the stopword's neighbours must come back"
    assert {h.get("via") for h in hits} == {"meaning"}
    assert keeping.search(question, 25) == []


def test_the_bare_nonsense_word_is_a_miss(keeping):
    assert C._search_impl(keeping, NONSENSE, 25) == []


@pytest.mark.parametrize("query", ["what is it", "how about what", "what does it"])
def test_a_query_made_only_of_stopwords_returns_nothing(keeping, query):
    """A question that names no subject asks about nothing (corpus.Corpus.search says so of itself).
    The supplement used to answer it: on real cards "what is it" returned 25."""
    assert C._search_impl(keeping, query, 25) == []


def test_the_search_door_itself_reports_the_miss(keeping, monkeypatch):
    """The route the watchman walks: GET /search calls corpus.search_question, which strips the
    question frame and searches the subject AND the raw text. The raw text is where the stopword
    came back in, so the miss has to hold at this function and not only one layer down."""
    monkeypatch.setattr(C, "_DEFAULT", keeping)
    assert C.search_question(f"what is {NONSENSE}", limit=20) == []
    assert C.search_question(NONSENSE, limit=20) == []
    # and the door is not simply deaf: a subject the keeping holds still answers through it
    assert set(_ids(C.search_question("what is the harbor", limit=20))[:3]) == {
        "fx_harbor_1", "fx_harbor_2", "fx_harbor_3"}


def test_a_content_word_still_reaches_by_meaning(keeping):
    """What the supplement is FOR must survive the fix: a word the keeping never uses reaches the
    card that answers it, and says how it got there."""
    assert keeping.search("usury", 25) == [], "the fixture must not hold the word, or this is lexical"
    hits = C._search_impl(keeping, "usury", 25)
    assert _ids(hits) == ["fx_interest"]
    assert hits[0].get("via") == "meaning"


def test_a_framed_question_expands_its_subject_and_not_its_frame(keeping):
    """"what is usury" reaches the same one card as "usury". Before the fix it also brought back the
    three cards holding a neighbour of "what"."""
    hits = C._search_impl(keeping, "what is usury", 25)
    assert _ids(hits) == ["fx_interest"]
    assert hits[0].get("via") == "meaning"


def test_lexical_hits_lead_unchanged_and_meaning_is_appended_below(keeping):
    lexical = keeping.search("the harbor", 25)
    assert set(_ids(lexical)) == {"fx_harbor_1", "fx_harbor_2", "fx_harbor_3"}
    hits = C._search_impl(keeping, "the harbor", 25)
    assert _ids(hits)[:3] == _ids(lexical), "the trusted lexical hits keep their places and order"
    assert all("via" not in h for h in hits[:3])
    assert [(h.get("id"), h.get("via")) for h in hits[3:]] == [("fx_anchor", "meaning")]


def test_a_full_lexical_result_gets_no_supplement(keeping):
    """The supplement runs only when there is room. Re-measured 2026-11-30 on 11,599 real cards:
    0 via="meaning" across the 27 of 60 ordinary queries whose lexical result was already full."""
    hits = C._search_impl(keeping, "harbor", 3)
    assert len(hits) == 3 and all("via" not in h for h in hits)


def test_meaning_words_keeps_content_words_exactly_as_typed():
    assert C._meaning_words("Philippians 4:13") == ["Philippians"]
    assert C._meaning_words("charging interest on a loan") == ["charging", "interest", "loan"]
    assert C._meaning_words(NONSENSE) == [NONSENSE]
    assert C._meaning_words("") == [] and C._meaning_words(None) == []


# ── against the SEALED index the box serves from (data/semantic_index.json, tracked) ─────────────

@pytest.fixture()
def sealed(monkeypatch):
    path = ROOT / "data" / "semantic_index.json"
    assert path.exists(), "data/semantic_index.json is tracked; without it this guard checks nothing"
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(ROOT / "data"))
    monkeypatch.setattr(semantic, "_CACHE", {})
    art = semantic._load()
    assert art and art["neighbors"], "the sealed index did not load"
    return art["neighbors"]


def test_the_sealed_index_holds_stopwords_and_none_of_them_is_expanded(sealed):
    """The premise and the guard together. The sealed table really does key neighbours under words
    the matcher refuses as a subject (31 of 8,351 when this was written, "what" among them) — if a
    rebuilt index ever holds none, this premise fails and says so, instead of passing over nothing."""
    held = sorted(w for w in sealed if w in _STOP)
    assert "what" in held and len(held) >= 5, f"the premise changed: stopword keys are now {held}"
    for w in held:
        assert sealed[w], f"{w!r} has no neighbours, so it could never have leaked"
        assert C._meaning_words(w) == [], f"the stopword {w!r} would be expanded"
        assert C._meaning_words(f"{w} {NONSENSE}") == [NONSENSE]
        assert semantic.expand(C._meaning_words(f"{w} is {NONSENSE}")) == []


def test_the_watchmans_probe_expands_to_nothing_on_the_sealed_index(sealed):
    probe = f"what is {NONSENSE}"
    assert semantic.expand(probe.split()), (
        "the premise: as typed, the probe DID expand on the sealed index — that was the defect")
    assert semantic.expand(C._meaning_words(probe)) == []


def test_a_stopword_is_refused_by_its_stem_too(sealed):
    """"does" is a stopword whose stem, "doe", is a key in the sealed table with neighbours of its
    own; "what's" is kept by the matcher and stems to "what". Neither may be looked up."""
    assert sealed.get("doe"), "the premise: the sealed index keys neighbours under the stem of 'does'"
    assert C._meaning_words("does") == []
    assert semantic.stem("what's") == "what"
    assert C._meaning_words("what's") == []


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
