"""The floor, made visible — the structure behind /floor.html.

Guards: the rooted design walks DOWN from the Floor of Discovery via the nesting's directional
edges (bounded, with real child-counts); the two-tree grafts are labelled correctly (science vs.
Scripture); and the payload carries the crown verse (Proverbs 9:10) — so seeing the design turns
the eye upward.

Hermetic BY SWAP, and the swap is given back. The tiny floor below stands up as the WHOLE corpus
for the length of one test, then the real singleton returns. It used to be pushed INTO the live
corpus and left there, which cost twice: "el2" carries no relation on purpose, so every test that
ran afterwards in the same process saw an isolated node — the exact thing
tests/test_reachable_from_the_floor.py and tests/test_nothing_is_isolated.py forbid — and this file
also redirected CONCORDANCE_DATA_DIR process-wide at import, emptying the corpus out from under
whoever loaded it next. Neither cost is paid for anything: the floor tests want these five cards and
nothing else, so swapping the singleton is both the smaller act and the honest one.
"""
from __future__ import annotations

import contextlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from concordance import corpus, floor  # noqa: E402

# a tiny floor: the root, a spine that contains it, and members hanging off the spine
_CARDS = {
    floor.ROOT: {"id": floor.ROOT, "title": "The Floor of Discovery", "shelf": "codex",
                 "connections": [{"to_card_id": "sp", "relationship": "contains"}]},
    "sp": {"id": "sp", "title": "The created order — the science of the floor", "shelf": "science",
           "connections": [{"to_card_id": floor.ROOT, "relationship": "nested_in"},
                           {"to_card_id": "el1", "relationship": "has_member"},
                           {"to_card_id": "el2", "relationship": "has_member"}]},
    "el1": {"id": "el1", "title": "Hydrogen (H) — element 1", "shelf": "chemistry",
            "connections": [{"to_card_id": "sp", "relationship": "member_of"},
                            {"to_card_id": "eas", "relationship": "names_the_created_thing"}]},
    "el2": {"id": "el2", "title": "Gold (Au) — element 79", "shelf": "chemistry", "connections": []},
    "eas": {"id": "eas", "title": "Easton: Hydrogen", "shelf": "dictionary",
            "connections": [{"to_card_id": "el1", "relationship": "names_the_created_thing"}]},
}


@contextlib.contextmanager
def _pin(monkey_cards):
    """The tiny floor IS the corpus, for the length of the block — then the real one comes back.

    Whole-object swap rather than `cor.cards.update(...)`: an update leaves the fixture behind in a
    process-wide singleton that has no way to un-remember it, and a borrowed thing is returned in
    the state it was lent in. The `finally` is the point — a failing assertion inside the block must
    not strand the fixture in the corpus the next file will read.
    """
    prior = corpus._DEFAULT
    corpus._DEFAULT = corpus.Corpus(dict(monkey_cards))
    try:
        yield corpus._DEFAULT
    finally:
        corpus._DEFAULT = prior


def test_the_tree_roots_in_the_floor_and_walks_down():
    with _pin(_CARDS):
        t = floor.tree(max_depth=4, max_children=10)
        assert t and t["id"] == floor.ROOT
        spine = t["children"][0]
        assert "created order" in spine["title"]
        assert spine["child_count"] == 2                 # two elements hang from it
        titles = {c["title"] for c in spine["children"]}
        assert any("Hydrogen" in x for x in titles)
        # the parent is never re-descended into from a child (no cycles)
        assert all(c["id"] != floor.ROOT for c in spine["children"])


def test_grafts_label_science_and_scripture_correctly():
    with _pin(_CARDS):
        g = floor.grafts()
        hit = next((x for x in g if "Hydrogen" in x["science"]), None)
        assert hit and "element" in hit["science"].lower()      # the element is the SCIENCE side
        assert "Easton" in hit["scripture"]                     # the dictionary card is the SCRIPTURE side


def test_payload_carries_the_crown_verse_and_stays_a_conduit():
    with _pin(_CARDS):
        p = floor.payload()
        assert p["verse"]["ref"] == "Proverbs 9:10"
        assert "fear of the LORD" in p["verse"]["text"]
        assert "does not generate" in p["note"] and p["root"]["id"] == floor.ROOT


def test_the_pinned_floor_is_handed_back():
    """The leak this file used to be. Whatever the corpus was before the block, it is after —
    otherwise `el2` (relation-less on purpose) reads as an isolated node in every test that runs
    later in this process, and the failure lands in a file that never heard of the floor."""
    before = corpus._DEFAULT
    with _pin(_CARDS) as pinned:
        assert corpus.default_corpus() is pinned
        assert floor.ROOT in pinned.cards
    assert corpus._DEFAULT is before
    if corpus._DEFAULT is not None:
        assert "el2" not in corpus._DEFAULT.cards, "the fixture stayed behind in the live corpus"


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print(f"  ok  {fn.__name__}")
    print(f"\n{len(fns)} floor tests passed — the design is visible, rooted, and turns the eye upward.")
