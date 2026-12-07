"""The subject seat does not move with a restart.

FOUND WHILE MEASURING THE WATCHMAN FIX (2026-12-01). The same question, on the same cards, was
answered differently by two processes. It first looked like a fault of the semantic supplement,
because only its appended hits (via="meaning") were seen to move, across two hash seeds. Eight
seeds on 11,599 real cards said otherwise: 6 of 69 answers changed with the seed, and one of them
was LEXICAL. "how do I forgive someone who hurt me" holds `forgive` and `someone` in 14 cards each;
six seeds served 16 cards on forgiving, two served 14 cards that merely say "someone".

THE CAUSE. Corpus._subject_of chose the seat with max() over a SET. Among words equally rare it
returned whichever the set yielded first, and a set of strings yields in hash order, which Python
re-rolls for every process. The supplement only made the tie common: the sealed index stores stems
the matcher cannot read ("longsuffer", "meeknes", "tempt"), a word no card holds reads as maximally
rare, and an expanded query usually carries several of them, tied.

THE RULE NOW. A tie is settled by the keeping, then by the spelling, in the order _candidates
already walks its tokens: the rarest form the keeping HOLDS first, a word it does not hold last,
then the alphabet. A word that is strictly the rarest wins exactly as it did.

SEEN RED on the old rule: the order test below fails under EVERY seed (it hands the words over as a
list, so the test chooses the arrival order instead of the hash seed), and the restart test fails
because the eight processes disagree. The restart test also runs the old expression inside each
process and requires it to have disagreed — a set of seeds that never shuffled the tied words would
prove nothing by agreeing.
"""
from __future__ import annotations

import itertools
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import pytest  # noqa: E402

from concordance import corpus as C  # noqa: E402
from concordance import semantic  # noqa: E402
from concordance.corpus_db import _STOP  # noqa: E402

# The sealed index's own shape for these words: three stems, none of them a word as a card spells it.
NEIGHBOURS = {"patience": ["longsuffer", "meeknes"], "trial": ["tempt"]}

ABSENT_TIE = ("longsuffer", "meeknes", "tempt")   # df 0 each: "meekness" x2, "tempts" x1, no "longsuffer(s)"
HELD_TIE = ("alder", "birch")                      # one card each
SEEDS = ("0", "1", "2", "3", "4", "5", "6", "7")

# What every process must answer, whatever its seed.
EXPECTED = {
    "patience in trials": {"lexical": ["fx_patience"],
                           "whole": [["fx_patience", None], ["fx_tempts", "meaning"]]},
    "alder birch": {"lexical": ["fx_alder"], "whole": [["fx_alder", None]]},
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
            ("fx_patience", "Patience in trials", "Patience is proved in trials and not before them."),
            ("fx_meekness_1", "Meekness", "Meekness is strength that keeps a bridle on itself."),
            ("fx_meekness_2", "The meekness of Moses", "His meekness was never mistaken for fear."),
            ("fx_tempts", "Whoever tempts another", "Whoever tempts another sets a snare for two."),
            ("fx_longsuffering", "Longsuffering", "Longsuffering waits out a wrong and does not return it."),
            ("fx_alder", "The alder", "The alder grows beside slow water."),
            ("fx_birch", "The birch", "The birch sheds its bark in paper curls.")]:
        cards[cid] = _card(cid, title, body)
    return cards


def _asked(text: str) -> set:
    """The asked words, built the way Corpus.search builds them — same comprehension, same set."""
    return {t for t in C._tokens(text) if t not in _STOP}


def _expanded(query: str) -> str:
    """The query the supplement searches: the question plus its sealed meaning-neighbours."""
    extra = semantic.expand(C._meaning_words(query))
    return query + " " + " ".join(extra) if extra else query


def _answers(corp: "C.Corpus") -> dict:
    """Both questions, through the matcher alone and through the whole search, with the seat the
    expanded query was given and the seat the OLD rule would have given it in this same process."""
    out = {}
    for q in EXPECTED:
        asked = _asked(_expanded(q))
        idf = corp._idf(asked)
        out[q] = {
            "expanded": _expanded(q),
            "lexical": [h.get("id") for h in corp.search(q, 25)],
            "whole": [[h.get("id"), h.get("via")] for h in C._search_impl(corp, q, 25)],
            "seat": corp._subject_of(asked, idf),
            "old_rule": corp._present_form(max(asked, key=lambda t: idf.get(t, 0.0))),
        }
    return out


@pytest.fixture()
def index_dir(monkeypatch, tmp_path):
    (tmp_path / "semantic_index.json").write_text(
        json.dumps({"words": sorted(NEIGHBOURS), "neighbors": NEIGHBOURS}), encoding="utf-8")
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    for name in ("CONCORDANCE_FREEZE_SHELVES", "CONCORDANCE_STIGMERGY", "CONCORDANCE_ALIGNMENT",
                 "CONCORDANCE_REPELLENT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(semantic, "_CACHE", {})      # the index is read from THIS directory
    assert semantic.available(), "the fixture index did not load — every test below would be vacuous"
    return tmp_path


@pytest.fixture()
def keeping(index_dir):
    return C.Corpus(_cards())


def _tied_at_the_top(corp, words) -> list:
    idf = corp._idf(set(words))
    top = max(idf.values())
    return sorted(t for t in words if idf[t] == top)


def test_the_fixture_really_ties(keeping):
    """The premise. Without two or more words tied for the seat, nothing below is being tested."""
    assert [keeping._df(t) for t in ABSENT_TIE] == [0, 0, 0]
    assert (keeping._df("meekness"), keeping._df("tempts"), keeping._df("longsuffers")) == (2, 1, 0)
    assert [keeping._df(t) for t in HELD_TIE] == [1, 1]
    assert _expanded("patience in trials") == "patience in trials longsuffer meeknes tempt"
    assert _tied_at_the_top(keeping, _asked(_expanded("patience in trials"))) == sorted(ABSENT_TIE)
    assert _tied_at_the_top(keeping, _asked("alder birch")) == sorted(HELD_TIE)


@pytest.mark.parametrize("words", [ABSENT_TIE + ("patience", "trials"), HELD_TIE])
def test_the_seat_does_not_depend_on_the_order_the_words_arrive_in(keeping, words):
    """A set's iteration order IS an arrival order — one the hash seed chooses. Handing the words
    over as a list lets the test choose it instead, so the old rule (first of the equally rare)
    fails here under every seed, not only under some."""
    idf = keeping._idf(set(words))
    seats = {keeping._subject_of(list(order), idf) for order in itertools.permutations(words)}
    assert len(seats) == 1, f"the seat followed the order the words arrived in: {sorted(seats)}"
    assert seats == {keeping._subject_of(set(words), idf)}


def test_a_tie_is_settled_by_the_keeping_then_by_the_spelling(keeping):
    def seat(*words):
        return keeping._subject_of(set(words), keeping._idf(set(words)))

    # the rarest form the keeping holds: "tempts" is in one card, "meekness" in two
    assert seat("longsuffer", "meeknes", "tempt", "patience", "trials") == "tempts"
    # a word some card holds before a word no card holds, though "longsuffer" spells first
    assert seat("longsuffer", "meeknes") == "meekness"
    # equally rare and both held: the spelling, which no restart can change
    assert seat("alder", "birch") == "alder"
    # a seat nobody holds is taken only when every tied word is such — and then it seats nobody
    lost = seat("longsuffer", "zzqx")
    assert lost == "longsuffer" and keeping._df(lost) == 0


def test_a_word_that_is_strictly_the_rarest_wins_exactly_as_before(keeping):
    """The tie-break touches ties and nothing else. Every set of one, two or three words from this
    vocabulary whose rarest word is UNIQUE must seat what the old expression seats — including a
    lone absent word, which still takes the seat as it did (that question is not decided here)."""
    vocab = ["patience", "trials", "meekness", "tempts", "strength", "river", "granite", "note",
             "plain", "alder", "birch", "longsuffer", "meeknes", "tempt", "zzqx", "harbor"]
    untied = tied = 0
    for n in (1, 2, 3):
        for combo in itertools.combinations(vocab, n):
            words = set(combo)
            idf = keeping._idf(words)
            top = max(idf.values())
            if sum(1 for t in words if idf[t] == top) > 1:
                tied += 1
                continue
            untied += 1
            old = keeping._present_form(max(words, key=lambda t: idf.get(t, 0.0)))
            assert keeping._subject_of(words, idf) == old, f"an untied seat moved: {sorted(words)}"
    assert untied >= 300 and tied >= 100, f"the sweep thinned out: {untied} untied, {tied} tied"


def test_this_process_gives_the_pinned_answers(keeping):
    """Whatever seed pytest itself was started with."""
    got = _answers(keeping)
    for q, want in EXPECTED.items():
        assert got[q]["lexical"] == want["lexical"], q
        assert got[q]["whole"] == want["whole"], q


def test_the_same_question_gets_the_same_answer_under_every_hash_seed(index_dir):
    """The restart itself: eight processes, eight hash seeds, one fixture, one answer.

    Each process also evaluates the OLD rule on the same set it handed the new one. The old rule
    must have disagreed with itself across these seeds, for both ties, or the seeds never shuffled
    the tied words and their agreement would show nothing."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("CONCORDANCE_")}
    env["CONCORDANCE_DATA_DIR"] = str(index_dir)
    runs = {}
    for seed in SEEDS:
        env["PYTHONHASHSEED"] = seed
        p = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--child"],
                           env=env, capture_output=True, text=True, timeout=300)
        assert p.returncode == 0, f"seed {seed}: the child failed\n{p.stderr[-2000:]}"
        runs[seed] = json.loads(p.stdout.strip().splitlines()[-1])
        assert runs[seed]["hash_seed"] == seed and runs[seed]["cards"] == len(_cards())
        assert runs[seed]["answers"]["patience in trials"]["expanded"] == (
            "patience in trials longsuffer meeknes tempt"), "the child read some other index"

    for q, want in EXPECTED.items():
        old = {seed: runs[seed]["answers"][q]["old_rule"] for seed in SEEDS}
        assert len(set(old.values())) >= 2, (
            f"the premise failed for {q!r}: the old rule seated {set(old.values())} under every "
            f"seed tried, so these seeds do not shuffle the tie — choose other seeds")
        for seed in SEEDS:
            got = runs[seed]["answers"][q]
            assert got["lexical"] == want["lexical"], f"{q!r} under seed {seed}: {got['lexical']}"
            assert got["whole"] == want["whole"], f"{q!r} under seed {seed}: {got['whole']}"
        assert len({runs[seed]["answers"][q]["seat"] for seed in SEEDS}) == 1


def _child() -> None:
    """One process under the seed its parent set: build the fixture, answer, print one JSON line."""
    semantic._CACHE.clear()
    art = semantic._load()          # with no CONCORDANCE_DATA_DIR this would be the repo's sealed index
    assert art and art["neighbors"] == NEIGHBOURS, "the child is not reading the fixture index"
    corp = C.Corpus(_cards())
    print(json.dumps({"hash_seed": os.environ.get("PYTHONHASHSEED"), "cards": len(corp.cards),
                      "answers": _answers(corp)}))


if __name__ == "__main__":
    if "--child" in sys.argv:
        _child()
        sys.exit(0)
    sys.exit(pytest.main([__file__, "-q"]))
