"""CARD PATHS — a face reaches a BOX by its call number, on the one ranking, with the context stripped first.

Matt, 2026-12-01: "We want to build those paths. We have tools. ... We should be able to strip context. Apply
card paths and then reapply context. All of the different subsystems should fire and we should be within the
truth and able to calibrate for drift."

The tools were already here, and nothing new ranks anything:
  * the STRIP and the REATTACH are context.py's (strip -> hold locally -> reattach, exact by lookup);
  * a CARD PATH is a call number (`codex.creeds`), and the WALK is Corpus.cids_for_call;
  * a walked card is offered only when the question NAMES it (every content word of its title is in what
    was asked), and it JOINS the page the face's own shelves made, scored by the same ranker on one scale
    (`also`): it leads only when the keeping's own ranking puts it first, it never starts a page, and it
    never empties the page below it.

The first form (2026-12-01) offered every card in the box to every question. Shipped, and measured on the box
where the large shelves are frozen, it led "is it a sin to doubt" with a creed whose "without doubt he shall
perish" had matched the word, cut both parable cards from under a literary figure, and replaced six cards on
the Nicene Creed with one. It was withdrawn the next day. The three rules above are those three faults.

These pin: the default search is untouched; a walked card is admitted and never favoured; nothing private
reaches the keeping's search; the person's own words come back exactly; every subsystem fires in order and a
cry still outranks all of it; and a path that leads nowhere is reported, never hidden.
Runs with pytest OR directly; fixture corpora only — the live keeping is never loaded.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from concordance import corpus, faces  # noqa: E402
from concordance.corpus import Corpus  # noqa: E402


def _card(cid, title, body, shelf, box="", **kw):
    c = {"id": cid, "title": title, "body": body, "shelf": shelf, "box": box, "surface": "witness",
         "kind": "note", "connections": []}
    c.update(kw)
    return c


def _filler(n: int = 60):
    """Enough other cards that a word in two or three of them is RARE — the ranker scores by rarity, and in a
    keeping of five cards every word is common."""
    things = ["wheat", "barley", "rivers", "bronze", "sparrows", "vineyards", "anvils", "harbours", "lanterns", "looms"]
    return [_card("fill_%02d" % i, "On %s, part %d" % (things[i % 10], i),
                  "A plain note about %s and the seasons, number %d." % (things[i % 10], i), "commentary", "source")
            for i in range(n)]


def _keeping():
    """A small keeping shaped like the real fault: a creed in a BOX of a mixed shelf, beside cards of that
    shelf the face must not be handed, and the face's own shelf."""
    cards = [
        _card("creed_nicene", "The Nicene Creed", "We believe in one God, the Father almighty, maker of heaven "
              "and earth. The Nicene Creed confesses one Lord Jesus Christ.", "codex", "creeds"),
        _card("creed_apostles", "The Apostles' Creed", "I believe in God, the Father almighty, creator of "
              "heaven and earth.", "codex", "creeds"),
        _card("chart_nicene", "A chart that mentions the Nicene Creed", "The Nicene Creed appears on this "
              "chart of the councils, with the Nicene Creed again.", "codex", "chart"),
        _card("comm_creed", "A commentary on the faith once delivered", "Jude speaks of the faith; the Nicene "
              "Creed came later.", "commentary", "source"),
        _card("comm_pray", "A commentary on prayer", "Teach us to pray, as John taught his disciples.",
              "commentary", "source"),
    ] + _filler()
    return Corpus({c["id"]: c for c in cards})


# ── the search: `also` admits, on one scale, and changes nothing when it is not given ──────────────────────

def test_without_also_the_search_is_exactly_what_it_was():
    cp = _keeping()
    plain = [c["id"] for c in cp.search("the nicene creed", limit=6, shelves={"commentary"})]
    assert plain == ["comm_creed"]
    assert [c["id"] for c in cp.search("the nicene creed", limit=6, shelves={"commentary"}, also=None)] == plain
    assert [c["id"] for c in cp.search("the nicene creed", limit=6, shelves={"commentary"},
                                       also=frozenset())] == plain


def test_a_walked_card_joins_the_shelves_and_only_the_walked_card():
    """The path admits the cards ON it. The rest of the shelf around the box stays out — which is the whole
    difference between a path and naming the shelf."""
    cp = _keeping()
    walked = frozenset(cp.cids_for_call("codex.creeds"))
    assert walked == {"creed_nicene", "creed_apostles"}
    got = [c["id"] for c in cp.search("the nicene creed", limit=6, shelves={"commentary"}, also=walked)]
    assert "creed_nicene" in got and "comm_creed" in got
    assert "chart_nicene" not in got                    # same shelf, another box: not on the path


def test_a_walked_card_is_ranked_not_placed():
    """One scale: the creed leads here because the keeping's own ranking says so (its title is the question),
    and on a question it does not hold it does not appear at all."""
    cp = _keeping()
    walked = frozenset(cp.cids_for_call("codex.creeds"))
    assert cp.search("the nicene creed", limit=6, shelves={"commentary"}, also=walked)[0]["id"] == "creed_nicene"
    got = [c["id"] for c in cp.search("teach us to pray", limit=6, shelves={"commentary"}, also=walked)]
    assert got == ["comm_pray"]                         # no creed holds it: the path adds nothing, quietly


def test_a_walked_card_that_is_not_public_stays_out():
    cards = {"open": _card("open", "The Nicene Creed", "the nicene creed", "codex", "creeds"),
             "held": _card("held", "The Nicene Creed, a draft", "the nicene creed", "codex", "creeds",
                           lifecycle_stage="private"),
             "comm": _card("comm", "On the creed of Nicaea", "The nicene creed was confessed.", "commentary", "source")}
    cards.update({c["id"]: c for c in _filler()})
    cp = Corpus(cards)
    got = [c["id"] for c in cp.search("nicene creed", limit=6, shelves={"commentary"},
                                      also=frozenset({"open", "held"}))]
    assert sorted(got) == ["comm", "open"]


# ── the three rules the withdrawn form broke ───────────────────────────────────────────────────────────────

def _thin():
    """The face's own shelf holds a card on creeds in general and nothing on the Nicene one; the box holds it."""
    cards = [
        _card("creed_nicene", "The Nicene Creed", "We believe in one God. The Nicene Creed confesses one Lord.",
              "codex", "creeds"),
        _card("comm_general", "On a creed and its use", "A creed is a confession; a creed is recited together.",
              "commentary", "source"),
        _card("comm_second", "Why a creed is said aloud", "The creed binds a people who say the creed.",
              "commentary", "source"),
    ] + _filler()
    return Corpus({c["id"]: c for c in cards})


def test_a_walked_card_never_starts_a_page():
    """Where the face's own shelves find nothing there is no page to join, and the search still finds nothing —
    so the caller's fallback to the whole keeping runs as it always did. The withdrawn form answered here with
    the one walked card, and "what is the nicene creed" lost five of its six cards."""
    cp = _thin()
    assert cp.search("the nicene creed", limit=6, shelves={"sermons"}) == []
    assert cp.search("the nicene creed", limit=6, shelves={"sermons"}, also=frozenset({"creed_nicene"})) == []


def test_a_walked_card_never_empties_the_page_below_it():
    """The walked card holds the question's subject and the page's own cards do not. It leads, and they stay.
    The withdrawn form put the walked card into the ranking itself, where a card in the subject tier cuts every
    card below the tier: "which parable is about forgiveness" came back as one literary figure, the parables
    gone."""
    cp = _thin()
    plain = [c["id"] for c in cp.search("the nicene creed", limit=6, shelves={"commentary"})]
    assert plain == ["comm_general", "comm_second"] or plain == ["comm_second", "comm_general"]
    got = [c["id"] for c in cp.search("the nicene creed", limit=6, shelves={"commentary"},
                                      also=frozenset({"creed_nicene"}))]
    assert got == ["creed_nicene"] + plain


def test_the_pages_own_cards_keep_their_order_and_leave_only_from_the_end():
    cp = _thin()
    plain = [c["id"] for c in cp.search("the nicene creed", limit=2, shelves={"commentary"})]
    assert len(plain) == 2
    got = [c["id"] for c in cp.search("the nicene creed", limit=2, shelves={"commentary"},
                                      also=frozenset({"creed_nicene"}))]
    assert got == ["creed_nicene", plain[0]]            # one joined, so one left: the last


def test_on_a_page_that_holds_the_subject_a_walked_card_must_hold_it_too():
    """The page's cards hold "nicene". The Apostles' Creed matches "creed" and does not hold the subject; the
    rule against padding a count with cards that miss the subject is not waived for a walked card."""
    cp = _keeping()
    got = [c["id"] for c in cp.search("the nicene creed", limit=6, shelves={"commentary"},
                                      also=frozenset({"creed_nicene", "creed_apostles"}))]
    assert "creed_nicene" in got and "comm_creed" in got and "creed_apostles" not in got


def test_the_meaning_supplement_never_carries_the_walked_cards(monkeypatch):
    """The supplement asks a wider question than the person did. A walked card is let in by the person's own
    words only."""
    from concordance import semantic
    calls = []

    class _Keeping:
        _froze = False

        def search(self, query, limit, include_witness, shelves, also=None):
            calls.append((query, also))
            return []

    monkeypatch.setattr(semantic, "available", lambda: True)
    monkeypatch.setattr(semantic, "expand", lambda words: ["confession"])
    corpus._search_impl(_Keeping(), "the nicene creed", 6, True, {"commentary"}, also=frozenset({"creed_nicene"}))
    assert calls[0] == ("the nicene creed", frozenset({"creed_nicene"}))
    assert len(calls) == 2 and calls[1][1] is None and "confession" in calls[1][0]


TITLES = {"creed_nicene": "The Nicene Creed", "creed_apostles": "The Apostles' Creed",
          "prayer_lords": "The Lord's Prayer", "what_is_it": "What Is It", "broken": None}


def _title(cid):
    if cid == "broken":
        raise KeyError(cid)
    return TITLES[cid]


def test_a_card_is_named_only_when_the_question_says_its_whole_title():
    ids = list(TITLES)
    assert faces._named("what does the Apostles' Creed say", ids, _title) == {"creed_apostles"}
    assert faces._named("my pastor said the nicene creed came from a council", ids, _title) == {"creed_nicene"}
    assert faces._named("what is the lord's prayer", ids, _title) == {"prayer_lords"}
    assert faces._named("what is prayer", ids, _title) == frozenset()            # a word of the title is not its name
    assert faces._named("I'm struggling in my faith — is it a sin to doubt, and how do I pray", ids,
                        _title) == frozenset()
    assert faces._content_words("What Is It") == frozenset()
    assert faces._named("what is it", ids, _title) == frozenset()                # a title of stop words names nothing
    assert faces._named("", ids, _title) == frozenset()


def test_the_module_search_keeps_two_walks_apart_in_its_cache(monkeypatch):
    """The radix cache is keyed on the walk too: the same words and shelves under a different path are a
    different search."""
    cp = _keeping()
    monkeypatch.setattr(corpus, "default_corpus", lambda: cp)
    monkeypatch.setenv("CONCORDANCE_STIGMERGY", "0")
    with_path = [c["id"] for c in corpus.search("the nicene creed", limit=6, shelves={"commentary"},
                                                also=frozenset({"creed_nicene"}))]
    without = [c["id"] for c in corpus.search("the nicene creed", limit=6, shelves={"commentary"})]
    assert "creed_nicene" in with_path and "creed_nicene" not in without


def test_a_search_with_no_path_calls_the_ranker_exactly_as_it_always_did(monkeypatch):
    """Code written before paths existed stands in for the ranker with the old signature (the stigmergy cache
    test does). With no path, nothing new is handed to it — first seen red on 2026-12-01, when it was."""
    import threading

    class _Keeping:
        _search_cache: dict = {}
        _search_lock = threading.Lock()

    seen = []

    def old_impl(corpus_, query, limit, include_witness=True, shelves=None):       # no `also`: the old shape
        seen.append((query, shelves))
        return [{"id": "a"}]

    monkeypatch.setattr(corpus, "default_corpus", lambda: _Keeping())
    monkeypatch.setattr(corpus, "_search_impl", old_impl)
    monkeypatch.setenv("CONCORDANCE_STIGMERGY", "0")
    assert corpus.search("light", limit=5) == [{"id": "a"}]
    assert corpus.search("light", limit=5, shelves={"commentary"}, also=None) == [{"id": "a"}]
    assert corpus.search("light", limit=5, shelves={"commentary"}, also=frozenset()) == [{"id": "a"}]
    assert corpus.search("light", limit=5, shelves=None, also=frozenset({"x"})) == [{"id": "a"}], (
        "with no shelves the whole keeping is searched already: a path changes nothing and is not passed")
    # two searches were made, not four: the third is the second's kept answer, and the fourth is the first's —
    # a path with no shelves is no path, so it is the same question and is not asked again
    assert seen == [("light", None), ("light", {"commentary"})]


# ── the faces: which paths, and that a path is a call number and never a shelf ─────────────────────────────

def test_the_two_boxes_the_old_names_pointed_at_are_now_paths():
    reg = faces.faces()
    assert reg["face_shepherd"]["paths"] == ["codex.creeds"]
    assert reg["face_bard"]["paths"] == ["reference.archetypes"]


def test_a_path_names_a_box_and_its_shelf_is_not_among_the_faces_shelves():
    """A path exists to reach a box WITHOUT taking the shelf around it. A face that also listed that shelf
    would be handed everything on it, and the path would mean nothing."""
    for fid, f in faces.faces().items():
        for p in f.get("paths") or []:
            assert p == p.strip().lower() and p.count(".") >= 1, (fid, p)
            assert p.split(".")[0] not in f["shelves"], (fid, p)
            assert p not in faces.NOT_SHELVES, (fid, p)


# ── compose: strip -> card paths -> shelves -> reattach, every subsystem in its place ───────────────────────

def _compose(fid, text, **kw):
    seen = {"searches": [], "walks": []}

    def search(q, shelves=None, limit=6, also=None):
        seen["searches"].append({"q": q, "shelves": shelves, "also": also})
        return [{"id": "creed_nicene", "title": "The Nicene Creed", "shelf": "codex", "box": "creeds"}]

    def walk(path):
        seen["walks"].append(path)
        return ["creed_nicene", "creed_apostles"]

    kw.setdefault("crisis_fn", lambda t: False)
    kw.setdefault("discern_fn", lambda t: None)
    kw.setdefault("faculty_fn", lambda f, t: None)
    kw.setdefault("title_fn", _title)
    out = faces.compose(fid, text, search_fn=search, walk_fn=walk, **kw)
    return out, seen


def test_the_card_the_question_names_rides_the_faces_own_search():
    out, seen = _compose("face_shepherd", "what does the nicene creed say")
    assert seen["walks"] == ["codex.creeds"]
    first = seen["searches"][0]
    assert first["shelves"] == set(faces.faces()["face_shepherd"]["shelves"])
    assert first["also"] == frozenset({"creed_nicene"})          # the card it names, never the box
    assert out["walked"] == [{"path": "codex.creeds", "cards": 2, "named": 1, "gathered": 1}]
    assert out["paths"] == ["codex.creeds"]


def test_a_question_that_names_no_walked_card_is_searched_exactly_as_it_always_was():
    """A person who asks about doubt has not asked for a creed. The search is called with the old arguments —
    a stand-in written before paths existed still works — and the answer says the path was walked and gave none."""
    calls = []
    out = faces.compose("face_shepherd", "is it a sin to doubt my faith", crisis_fn=lambda t: False,
                        search_fn=lambda q, shelves=None, limit=6: calls.append((q, limit)) or [{"id": "c", "title": "t"}],
                        walk_fn=lambda p: ["creed_nicene", "creed_apostles"], title_fn=_title,
                        discern_fn=lambda t: None, faculty_fn=lambda f, t: None)
    assert calls == [("is it a sin to doubt my faith", 6)]
    assert out["walked"] == [{"path": "codex.creeds", "cards": 2, "named": 0, "gathered": 0}]


def test_a_card_the_fallback_found_did_not_come_by_the_path():
    """The face's own shelves find nothing, the whole keeping finds the creed by itself. That is the fallback's
    card: the path is not credited with it."""
    def search(q, shelves=None, limit=6, also=None):
        return [] if shelves is not None else [{"id": "creed_nicene", "title": "The Nicene Creed"}]
    out = faces.compose("face_shepherd", "what is the nicene creed", crisis_fn=lambda t: False, search_fn=search,
                        walk_fn=lambda p: ["creed_nicene"], title_fn=_title,
                        discern_fn=lambda t: None, faculty_fn=lambda f, t: None)
    assert [g["id"] for g in out["gathered"]] == ["creed_nicene"]
    assert out["walked"] == [{"path": "codex.creeds", "cards": 1, "named": 1, "gathered": 0}]


def test_titles_are_read_from_the_live_keeping_only_beside_the_live_walk(monkeypatch):
    """A walk that was stood in has no keeping behind it. With no titles handed in, nothing is named, and the
    live keeping is never opened to find out."""
    read = []
    monkeypatch.setattr(faces, "_title", lambda cid: read.append(cid) or "The Nicene Creed")
    seen = []
    out = faces.compose("face_shepherd", "what does the nicene creed say", crisis_fn=lambda t: False,
                        search_fn=lambda q, shelves=None, limit=6, also=None: seen.append(also) or [{"id": "c", "title": "t"}],
                        walk_fn=lambda p: ["creed_nicene"], discern_fn=lambda t: None, faculty_fn=lambda f, t: None)
    assert read == [], "the live keeping was read behind a stood-in walk"
    assert seen == [None] and out["walked"] == [{"path": "codex.creeds", "cards": 1, "named": 0, "gathered": 0}]


def test_a_face_with_no_path_searches_exactly_as_before():
    """No path, no `also`: a search function written before paths existed is called the way it always was."""
    calls = []
    out = faces.compose("face_tutor", "explain how photosynthesis works", crisis_fn=lambda t: False,
                        search_fn=lambda q, shelves=None, limit=6: calls.append((q, shelves, limit)) or [],
                        discern_fn=lambda t: None)
    assert calls[0] == ("explain how photosynthesis works", set(faces.faces()["face_tutor"]["shelves"]), 6)
    assert calls[1] == ("explain how photosynthesis works", None, 6)        # the fallback, unchanged
    assert out["walked"] == [] and out["paths"] == []


def test_a_search_given_without_a_walk_is_not_handed_one():
    """An injected search with no injected walk gets no path — a test or a tool that stands the search in must
    never have the live keeping walked behind its back."""
    calls = []
    faces.compose("face_shepherd", "what does the nicene creed say", crisis_fn=lambda t: False,
                  search_fn=lambda q, shelves=None, limit=6: calls.append(shelves) or [{"id": "c", "title": "t"}],
                  discern_fn=lambda t: None, faculty_fn=lambda f, t: None)
    assert len(calls) == 1


def test_the_frame_stays_home_and_the_claim_travels():
    out, seen = _compose("face_shepherd", "my pastor said that the nicene creed came from a council")
    assert seen["searches"][0]["q"] == "the nicene creed came from a council"
    assert out["context"] == {"stripped": True, "asked": "the nicene creed came from a council",
                              "held": {"framing": True, "pii": 0}}


def test_nothing_private_reaches_the_search_and_the_persons_words_come_back_whole():
    said = "write to me at someone@example.com about the nicene creed"
    out, seen = _compose("face_shepherd", said)
    for s in seen["searches"]:
        assert "example.com" not in s["q"] and "@" not in s["q"] and "EMAIL" not in s["q"]
    assert out["context"]["held"]["pii"] == 1
    assert "example.com" not in out["context"]["asked"]


def test_words_that_are_all_private_are_not_searched_at_all():
    """When nothing is left to ask the keeping, nothing is asked — the raw words are never the fallback."""
    out, seen = _compose("face_shepherd", "someone@example.com")
    assert seen["searches"] == [] and out["gathered"] == []
    assert out["kind"] == "served" and out["context"]["asked"] == ""


def test_a_cry_still_outranks_the_strip_the_walk_and_the_search():
    out, seen = _compose("face_shepherd", "i cannot go on", crisis_fn=lambda t: True)
    assert out["kind"] == "crisis" and seen == {"searches": [], "walks": []}


def test_a_path_that_leads_nowhere_is_said_not_hidden():
    out = faces.compose("face_shepherd", "what does the nicene creed say", crisis_fn=lambda t: False,
                        search_fn=lambda q, shelves=None, limit=6, also=None: [],
                        walk_fn=lambda path: [], discern_fn=lambda t: None, faculty_fn=lambda f, t: None)
    assert out["walked"] == [{"path": "codex.creeds", "cards": 0, "gathered": 0}]


def test_a_walk_that_raises_is_a_gap_never_a_crash():
    def broken(path):
        raise RuntimeError("the tree is not there")
    out = faces.compose("face_shepherd", "what does the nicene creed say", crisis_fn=lambda t: False,
                        search_fn=lambda q, shelves=None, limit=6, also=None: [{"id": "c", "title": "t"}],
                        walk_fn=broken, discern_fn=lambda t: None, faculty_fn=lambda f, t: None)
    assert out["kind"] == "served" and out["walked"] == [{"path": "codex.creeds", "cards": None, "gathered": 0}]


def test_a_path_too_wide_to_be_a_box_is_refused():
    """A path is a box. A walk that comes back with a whole shelf is the flood the path exists to prevent."""
    seen = []
    out = faces.compose("face_shepherd", "what does the nicene creed say", crisis_fn=lambda t: False,
                        search_fn=lambda q, shelves=None, limit=6, **kw: seen.append(kw) or [{"id": "c", "title": "t"}],
                        walk_fn=lambda path: ["c%d" % i for i in range(faces.PATH_MAX + 1)],
                        discern_fn=lambda t: None, faculty_fn=lambda f, t: None)
    assert seen[0] == {}                                # nothing walked rides the search
    assert out["walked"] == [{"path": "codex.creeds", "cards": faces.PATH_MAX + 1, "gathered": 0,
                              "refused": "wider than a box"}]


def test_every_subsystem_fires_in_its_order():
    """crisis -> strip -> walk -> gather -> discern -> faculty -> voice. The order is the design: a cry is read
    on the person's own words, and nothing is gathered before the context is held home."""
    order = []

    def search(q, shelves=None, limit=6, also=None):
        order.append("gather")
        return [{"id": "creed_nicene", "title": "The Nicene Creed", "shelf": "codex", "box": "creeds"}]

    out = faces.compose(
        "face_shepherd", "my pastor said that the nicene creed came from a council",
        crisis_fn=lambda t: order.append("crisis") or False,
        walk_fn=lambda p: order.append("walk") or ["creed_nicene"], title_fn=_title,
        search_fn=search,
        discern_fn=lambda t: order.append("discern") or None,
        faculty_fn=lambda f, t: order.append("faculty") or None)
    assert order == ["crisis", "walk", "gather", "discern", "faculty"]
    assert out["fired"] == ["crisis", "strip", "paths", "gather", "discern", "faculty", "voice"]


def test_the_live_walk_is_the_call_number_walk(monkeypatch):
    cp = _keeping()
    monkeypatch.setattr(corpus, "default_corpus", lambda: cp)
    faces._WALKS.clear()
    assert sorted(faces._walk("codex.creeds")) == ["creed_apostles", "creed_nicene"]
    assert faces._walk("codex.nosuchbox") == []
    faces._WALKS.clear()


if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main([__file__, "-q"]))
