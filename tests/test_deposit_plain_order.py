"""THE TRAIL IS DRIVEN BY ITS INPUT — a search lays its pheromone on the PLAIN order, never on its own lift.

WHY. The trail's lift helps choose which cards a search returns. While the deposit was laid on the cards
returned, a card returned only because it was lifted was strengthened for having been lifted: the trail fed
itself. Read on the live keeping 2026-11-24 (400 real questions, the trail frozen, lift on against lift off):
four in ten returned cards were returned only because of the lift, and every one of them already carried a
trail.

WHAT IS PINNED HERE.
  * what a search RETURNS is untouched: the lifted card still leads the page;
  * what it DEPOSITS on is exactly what the same search returns with the trail off — the same order rule,
    the same subject-tier rule, the same limit;
  * a card returned only for its trail gains nothing from being returned, however often;
  * where the trail lifted nobody, the deposit is the page, as it always was.

WHAT IS NOT CLAIMED. That the plain order is the better order. Nothing here grades an answer.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import pytest  # noqa: E402
from concordance import corpus, stigmergy  # noqa: E402

LOW = "card_low"            # holds the subject once in a long body: last of the holders on the plain order
PAD = " ".join(["meadow river stone ember quiet window harbor garden"] * 6)


def _card(cid: str, body: str) -> dict:
    return {"id": cid, "title": cid.replace("card_", "note "), "shelf": "notes", "surface": "secular",
            "lifecycle_stage": "public", "body": body}


def _keeping() -> corpus.Corpus:
    cards = {}
    for i, n in enumerate((6, 5, 4, 3, 2), 1):                      # five holders, strongest first
        cards[f"card_h{i}"] = _card(f"card_h{i}", ("lantern " * n) + PAD)
    cards["card_twin_a"] = _card("card_twin_a", "lantern lantern wick " + PAD)   # two holders that tie on
    cards["card_twin_b"] = _card("card_twin_b", "lantern lantern wick " + PAD)   # "lantern": the id decides
    cards["card_wick"] = _card("card_wick", "wick wick trimmed " + PAD)
    cards[LOW] = _card(LOW, "lantern " + PAD + " " + PAD)
    for i in range(40):                                             # the rest of the library
        cards[f"card_f{i:02d}"] = _card(f"card_f{i:02d}", f"filler{i} " + PAD)
    return corpus.Corpus(cards, min_idf=0.0)


def _reset() -> None:
    stigmergy._TRAILS.clear()
    stigmergy._PENDING.clear()
    stigmergy._LOADED[0] = False
    stigmergy._LOADED_MTIME[0] = 0.0
    stigmergy._LAST_EVAP[0] = 0.0
    stigmergy._LAST_SYNC[0] = 0.0
    stigmergy._DIRTY[0] = 0


@pytest.fixture()
def trail(monkeypatch, tmp_path):
    """The trail on, in a store of this test's own, with one worn trail on the weakest holder."""
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("CONCORDANCE_STIGMERGY", "1")
    monkeypatch.delenv("CONCORDANCE_REPELLENT", raising=False)
    monkeypatch.delenv("CONCORDANCE_ALIGNMENT", raising=False)
    _reset()
    stigmergy.deposit([LOW], amount=500.0)
    assert stigmergy.boost_factor(LOW) == stigmergy._CAP           # the premise: it is lifted all the way
    yield
    _reset()


def _ids(hits) -> list:
    return [h.get("id") for h in hits]


def _laid(monkeypatch) -> list:
    """Record what a search hands to `deposit`, one list per search, and lay nothing."""
    calls: list = []
    monkeypatch.setattr(stigmergy, "deposit", lambda ids, amount=1.0: calls.append(list(ids)))
    return calls


def _plain(monkeypatch, cp: corpus.Corpus, q: str, limit: int) -> list:
    """What the same search returns with the trail off: the independent reading of 'the plain order'."""
    monkeypatch.setenv("CONCORDANCE_STIGMERGY", "0")
    try:
        return _ids(cp.search(q, limit=limit))
    finally:
        monkeypatch.setenv("CONCORDANCE_STIGMERGY", "1")


def test_the_lift_still_decides_what_is_returned(trail, monkeypatch):
    cp = _keeping()
    plain = _plain(monkeypatch, cp, "lantern", 3)
    assert LOW not in plain, "the premise: with no trail this card is not on the page"
    _laid(monkeypatch)
    page = _ids(cp.search("lantern", limit=3))
    assert page[0] == LOW, "the lifted card leads the page, as it did before this change"
    assert page[1:] == plain[:2], "and the rest of the page is the plain order, moved down one"


def test_the_deposit_falls_on_the_plain_order(trail, monkeypatch):
    cp = _keeping()
    for limit in (1, 3, 6, 25):
        plain = _plain(monkeypatch, cp, "lantern", limit)
        laid = _laid(monkeypatch)
        page = _ids(cp.search("lantern", limit=limit))
        assert laid == [plain], f"limit {limit}: the deposit is what the search returns with the trail off"
        if limit < 8:                                               # eight cards hold the word
            assert LOW in page and LOW not in laid[0], f"limit {limit}: returned for its trail, not deposited on"


def test_equal_scores_break_by_id_on_the_plain_order_too(trail, monkeypatch):
    cp = _keeping()
    plain = _plain(monkeypatch, cp, "lantern", 25)
    assert plain.index("card_twin_a") + 1 == plain.index("card_twin_b"), "the premise: the twins tie and sit together"
    laid = _laid(monkeypatch)
    cp.search("lantern", limit=plain.index("card_twin_a") + 1)       # a limit that falls between the twins
    assert laid[0][-1] == "card_twin_a" and "card_twin_b" not in laid[0]


def test_the_tier_rule_holds_on_the_plain_order(trail, monkeypatch):
    """`wick` is the rarer word, so it holds the seat: only its three cards are served, whatever the limit.
    The lifted card does not hold it. The deposit must not pad itself with cards the tier rule keeps out."""
    cp = _keeping()
    plain = _plain(monkeypatch, cp, "lantern wick", 6)
    assert sorted(plain) == ["card_twin_a", "card_twin_b", "card_wick"], "the premise: the seat narrows the page"
    laid = _laid(monkeypatch)
    page = _ids(cp.search("lantern wick", limit=6))
    assert page == plain, "a lift never crosses the tier"
    assert laid == [plain]


def test_a_card_returned_only_for_its_trail_gains_nothing(trail, monkeypatch):
    """The loop, cut: twenty searches return the lifted card twenty times and leave its trail where it was."""
    cp = _keeping()
    plain = _plain(monkeypatch, cp, "lantern", 3)
    before = stigmergy.strength(LOW)
    for _ in range(20):
        assert _ids(cp.search("lantern", limit=3))[0] == LOW
    assert stigmergy.strength(LOW) == pytest.approx(before), "returned twenty times, strengthened not once"
    for cid in plain:
        assert stigmergy.strength(cid) == pytest.approx(20.0), "the plain order's cards took every deposit"


def test_where_no_card_is_lifted_the_deposit_is_the_page(monkeypatch, tmp_path):
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("CONCORDANCE_STIGMERGY", "1")
    _reset()
    try:
        cp = _keeping()
        laid = _laid(monkeypatch)
        page = _ids(cp.search("lantern", limit=3))
        assert page and laid == [page]
    finally:
        _reset()


def test_the_trail_off_lays_nothing_and_returns_the_plain_order(monkeypatch, tmp_path):
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("CONCORDANCE_STIGMERGY", raising=False)
    _reset()
    try:
        cp = _keeping()
        page = _ids(cp.search("lantern", limit=3))
        assert page == ["card_h1", "card_h2", "card_h3"]
        assert not (tmp_path / "stigmergy.json").exists() and not stigmergy._PENDING
    finally:
        _reset()


def test_plain_top_reads_the_order_the_way_search_does():
    """The helper alone, on scores written out by hand: lifted cards are read at their plain score, ties
    break by id, and when the best plain score holds the subject only subject-holders are named."""
    T = corpus.SUBJECT_TIER
    ranked = [(1.6 * (T + 1.0), {"id": "lifted"}), (T + 5.0, {"id": "b"}), (T + 5.0, {"id": "a"}),
              (T + 2.0, {"id": "c"}), (40.0, {"id": "below"})]
    unlifted = {"lifted": T + 1.0}
    assert corpus._plain_top(ranked, unlifted, 2) == ["a", "b"]
    assert corpus._plain_top(ranked, unlifted, 4) == ["a", "b", "c", "lifted"]
    assert corpus._plain_top(ranked, unlifted, 9) == ["a", "b", "c", "lifted"], "never padded from below the tier"
    assert corpus._plain_top([(1.6 * 30.0, {"id": "x"}), (40.0, {"id": "y"})], {"x": 30.0}, 5) == ["y", "x"]
    assert corpus._plain_top(ranked, unlifted, 0) == ["a"], "a limit under one serves one, as search does"


if __name__ == "__main__":
    sys.exit(int(pytest.main([__file__, "-q"])))
