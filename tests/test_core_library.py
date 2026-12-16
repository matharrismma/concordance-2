"""What this engine's library answers when a checker asks it (core_library.py), and what the checks that read it say.

The wrong answers below were live here until 2026-12-10: they turned up when the library was about to be handed to the
core. Each is pinned on a small lexicon whose entries are the real ones, shortened.
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src")]

from concordance import corpus  # noqa: E402
from concordance.core_library import TheLibrary  # noqa: E402
from concordance.derivation import verify_derivation  # noqa: E402
from concordance.strongs import concordance as lexicon  # noqa: E402

HEBREW = {
    "H430": ("אֱלֹהִים", "ʼĕlôhîym", "gods in the ordinary sense; of the supreme God", "plural of H433;", "God, judges"),
    "H433": ("אֱלוֹהַּ", "ʼĕlôwahh", "a deity or the Deity", "probably prolonged from H410;", "God, god."),
    "H2617": ("חֵסֵד", "chêçêd", "kindness; by implication, piety", "from H2616;", "mercy, pity."),
}
GREEK = {
    "G25": ("ἀγαπάω", "agapáō", "to love (in a social or moral sense)", "perhaps from (much);", "(be-)love(-ed)"),
    "G26": ("ἀγάπη", "agápē", "love, i.e. affection or benevolence", "from G25;", "charity, dear, love"),
    "G2564": ("καλέω", "kaléō", "to call", "akin to the base of G2753;", "bid, call"),
    "G2821": ("κλῆσις", "klēsis", "an invitation", "from a shorter form of G2564;", "calling."),
    "G3850": ("παραβολή", "parabolḗ", "a similitude", "from G3846;", "parable"),
    "G3875": ("παράκλητος", "paráklētos", "an intercessor", "a root word;", "advocate"),
}


def _file(entries):
    keys = ("lemma", "translit", "strongs_def", "derivation", "kjv_def")
    return json.dumps({n: dict(zip(keys, e)) for n, e in entries.items()}, ensure_ascii=False)


@pytest.fixture(autouse=True)
def a_small_library(monkeypatch, tmp_path, corpus_left_as_found):
    import sqlite3
    for name, text in (("STRONGS_H", _file(HEBREW)), ("STRONGS_G", _file(GREEK))):
        (tmp_path / name).write_text(text, encoding="utf-8")
        monkeypatch.setattr(lexicon, name, tmp_path / name)
    for name, table, rows in (
            ("WEB_DB", "t_web (b, c, v, t)", [(1, 1, v, "a verse") for v in range(1, 251)]),
            ("CONC_DB", "concordance (b, c, v, word_pos, word, strongs)",
             [(1, 1, v, 1, "w", "H430") for v in range(1, 251)] + [(43, 3, v, 1, "w", "G26") for v in range(1, 37)])):
        db = sqlite3.connect(tmp_path / name)
        db.execute(f"create table {table}")
        db.executemany(f"insert into {table.split()[0]} values ({','.join('?' * len(rows[0]))})", rows)
        db.commit()
        db.close()
        monkeypatch.setattr(lexicon, name, tmp_path / name)
    corpus._DEFAULT = corpus.Corpus(json.loads((ROOT / "tests/fixtures/word_cards.json").read_text(encoding="utf-8")))


def _verdict(domain, key, spec):
    return verify_derivation([{"id": "a", "domain": domain, "spec": {key: spec}}])["verdict"]


@pytest.mark.parametrize("spec, verdict", [
    ({"strongs": "H430", "gloss_claim": "the horse"}, "BROKEN"),             # held on the word "the"
    ({"strongs": "G26", "gloss_claim": "hatred or love"}, "INCOMPLETE"),     # held on half of it
    ({"strongs": "G25", "gloss_claim": "love"}, "HOLDS"),                    # was called wrong
    ({"cognate_pair": ["G25", "G2821"]}, "INCOMPLETE"),                      # held: "G25" was found inside "G2564"
    ({"cognate_pair": ["G3850", "G3875"]}, "INCOMPLETE"),                    # held: both begin with para-
    ({"cognate_pair": ["G25", "G26"]}, "HOLDS"),
    ({"strongs": "H430", "claimed_count": 200}, "BROKEN"),                   # held: the query read no more than 200
    ({"strongs": "H430", "claimed_count": 250}, "HOLDS"),
    ({"strongs": "G26", "claimed_count": 36}, "INCOMPLETE"),                 # held: only what is tagged was counted
    ({"strongs": "H430", "transliteration_claim": "elohim"}, "INCOMPLETE"),  # was called wrong
    ({"strongs": "H2617", "transliteration_claim": "hesed"}, "INCOMPLETE"),  # was called wrong
    ({"strongs": "G26", "transliteration_claim": "agape"}, "HOLDS"),
    ({"strongs": "G26", "transliteration_claim": "philia"}, "BROKEN"),
])
def test_the_strongs_checks_say_what_the_lexicon_proves(spec, verdict):
    assert _verdict("linguistics", "LING_VERIFY", spec) == verdict


@pytest.mark.parametrize("spec, verdict", [
    ({"word": "table", "claimed_letters": 5}, "HOLDS"),
    ({"word": "table", "claimed_letters": 5, "claimed_syllables": 9}, "INCOMPLETE"),     # held: nobody read the syllables
    ({"word": "table", "claimed_letters": 6, "claimed_syllables": 9}, "BROKEN"),
    ({"word": "banana", "claimed_letters": 6, "claimed_syllables": 3}, "HOLDS"),
    ({"word": "flower", "claimed_edge_sound": "r", "position": "last"}, "HOLDS"),             # was called wrong: ER is one sound
    ({"word": "flower", "claimed_edge_sound": "r", "position": "first"}, "BROKEN"),
])
def test_a_word_claim_nobody_could_settle_keeps_its_step_open(spec, verdict):
    assert _verdict("wordcraft", "WORD_VERIFY", spec) == verdict


def test_the_library_answers_in_the_shapes_the_core_reads():
    held = TheLibrary()
    sounds, source = held.pronunciations("Castle")
    assert sounds == ["K AE1 S AH0 L"] and "CMU" in source
    origins, source = held.etymologies("salary")
    assert "salarium" in " ".join(origins) and "Webster" in source
    entry = held.strongs("H430")
    assert entry["occurrence_count"] == 250 and "Hebrew Old Testament" in entry["counted_in"]
    assert "supreme God" in entry["definition"] and "judges" in entry["definition"]
    assert "occurrence_count" not in held.strongs("G26")
    assert held.pronunciations("zyzzyva") is held.etymologies("zyzzyva") is held.strongs("G9999") is None


def test_a_library_that_is_not_loaded_says_so_and_is_never_read_as_a_word_nobody_holds():
    corpus._DEFAULT = None
    with pytest.raises(LookupError):
        TheLibrary().pronunciations("castle")


def test_a_lexicon_that_cannot_be_read_says_so(monkeypatch):
    monkeypatch.setattr(lexicon.Concordance, "word_study", lambda *_a, **_k: 1 / 0)
    with pytest.raises(LookupError):
        TheLibrary().strongs("H430")


# ── the words of a cited passage, for the checker's quotation check (Concordance-V3 #32) ─────────────────────
VERSES = [{"book": "John", "chapter": 1, "verse": 1,
           "text": "In the beginning was the Word, and the Word was with God, and the Word was God."},
          {"book": "John", "chapter": 1, "verse": 2, "text": "The same was in the beginning with God."}]


@pytest.fixture
def a_small_bible(monkeypatch):
    from concordance.verifiers import scripture
    monkeypatch.setattr(scripture, "_DEFAULT", scripture.Bible(VERSES))
    monkeypatch.setattr(scripture, "_LANGUAGES", [{"lang": "en", "translation": "the test edition"}])


def test_a_passage_is_its_verses_and_the_translation_named(a_small_bible):
    words, edition = TheLibrary().passage("John 1:1-2")
    assert words.startswith("In the beginning was the Word") and words.endswith("in the beginning with God.")
    assert edition == "the test edition"
    assert TheLibrary().passage("John 9:9") is None and TheLibrary().passage("Nowhere 1:1") is None


def test_a_bible_that_is_not_there_is_a_failure_of_ours(monkeypatch):
    from concordance.verifiers import scripture
    monkeypatch.setattr(scripture, "_DEFAULT", scripture.Bible([]))
    with pytest.raises(LookupError):
        TheLibrary().passage("John 1:1")


def test_the_checker_holds_a_quotation_to_the_passage(a_small_bible):
    from concordance_core.audit import audit
    from concordance_core.config import EngineConfig as CoreConfig
    library_api = pytest.importorskip("concordance_core.library")
    if not hasattr(library_api, "passage"):
        pytest.skip("the pinned checker reads no passages")
    cfg = CoreConfig(skip_schema_validation=True)
    held = audit('"In the beginning was the Word" (John 1:1)', cfg, seal=False)
    assert held["verdict"] == "HOLDS", held
    other = audit('"In the beginning was the Logos" (John 1:1)', cfg, seal=False)
    assert other["verdict"] == "INCOMPLETE" and other["broken"] == 0, other
