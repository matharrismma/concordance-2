"""The sky (site/sky.html) — lights are public cards, lines are links the keeping holds, books come
from the card's own reference or are marked as taken from its links. Hermetic fixture corpus."""
from concordance import corpus, sky


def _card(cid, shelf, conns=(), stage="public", **kw):
    c = {"id": cid, "kind": kw.pop("kind", "note"), "shelf": shelf, "title": kw.pop("title", cid),
         "body": cid + " body", "lifecycle_stage": stage,
         "connections": [{"to_card_id": t, "relationship": r} for t, r in conns]}
    c.update(kw)
    return c


def _conn(cid, left, right, rel="see_also"):
    return {"id": cid, "kind": "connection", "shelf": "connections", "title": cid, "body": "",
            "lifecycle_stage": "public",
            "extra": {"left_card_id": left, "right_card_id": right, "relationship_kind": rel}}


def _fixture():
    return [
        _card("card_src_greek_nt_hebrews_7_15", "greek_nt"),
        _card("card_src_hebrew_ot_genesis_14_18", "hebrew_ot"),
        _card("gill_heb_7_15", "commentary",
              conns=[("card_src_greek_nt_hebrews_7_15", "comments_on"), ("spine", "member_of")],
              extra={"book": "HEB", "chapter": 7, "verse": 15}),
        _card("melchizedek", "reference", title="Melchizedek",
              conns=[("card_src_hebrew_ot_genesis_14_18", "appears_in"),
                     ("card_src_greek_nt_hebrews_7_15", "appears_in")]),
        _card("ps110", "codex", subject="Psalm 110"),
        _card("salem", "geography", source={"ref": "Genesis 14:18"}),
        _card("hidden", "reference", stage="private", conns=[("ps110", "cites")]),
        _card("spine", "spine"),
        _conn("c1", "ps110", "melchizedek", "cites"),
        _conn("c2", "salem", "card_src_hebrew_ot_genesis_14_18", "named_in"),
    ]


def _setup():
    corpus._DEFAULT = corpus.Corpus({c["id"]: c for c in _fixture()})
    sky.reset()


def teardown_function(_fn):
    corpus._DEFAULT = None
    sky.reset()


def _by_id(sk):
    return {l[0]: l for l in sk["lights"]}


def test_lights_are_public_linked_cards_and_the_skeleton_is_not_drawn():
    _setup()
    sk = sky.sky()
    ids = set(_by_id(sk))
    assert "hidden" not in ids                  # private
    assert "spine" not in ids                   # only reached by member_of — the skeleton is not a line
    assert ids == {"card_src_greek_nt_hebrews_7_15", "card_src_hebrew_ot_genesis_14_18",
                   "gill_heb_7_15", "melchizedek", "ps110", "salem"}
    kinds = set(sk["line_kinds"])
    assert "member_of" not in kinds and {"comments_on", "cites", "appears_in", "named_in"} <= kinds
    assert len(sk["lines"]) == 5


def test_books_come_from_the_cards_own_reference_or_say_they_came_from_links():
    _setup()
    L = _by_id(sky.sky())
    assert L["gill_heb_7_15"][3:6] + [L["gill_heb_7_15"][7]] == [58, 7, 15, "own"]          # extra.book
    assert L["card_src_hebrew_ot_genesis_14_18"][3:6] == [1, 14, 18]                          # verse id
    assert L["ps110"][3:6] == [19, 110, 0]                                                    # subject
    assert L["salem"][3:6] == [1, 14, 18]                                                     # source.ref
    # Melchizedek carries no reference: he takes the book his lines point at most (Genesis and Hebrews
    # tie at one each; the tie goes to the earlier book) and is marked as such
    assert L["melchizedek"][3] == 1 and L["melchizedek"][7] == "links"


def test_layers_follow_the_shelf():
    _setup()
    L = _by_id(sky.sky())
    assert L["gill_heb_7_15"][2] == "commentary"
    assert L["ps110"][2] == "scripture"
    assert L["salem"][2] == "places"
    assert L["melchizedek"][2] == "teaching"


def test_the_cap_is_honoured_and_reported():
    _setup()
    sk = sky.sky(cap=2)
    assert sk["shown"] == 2 and sk["cap"] == 2 and sk["linked_total"] == 6
    # one from each layer in turn, scripture first
    assert sk["lights"][0][2] == "scripture" and sk["lights"][1][2] == "commentary"


def test_connect_finds_the_shortest_chain():
    _setup()
    p = sky.path("gill_heb_7_15", "salem")
    assert p["found"] and [c["id"] for c in p["chain"]] == [
        "gill_heb_7_15", "card_src_greek_nt_hebrews_7_15", "melchizedek",
        "card_src_hebrew_ot_genesis_14_18", "salem"]
    assert p["hops"] == 4
    assert not sky.path("gill_heb_7_15", "hidden")["found"]


def test_a_light_lists_its_lines_with_their_seals():
    _setup()
    sky.sky()
    g = sky.light("gill_heb_7_15")
    assert g["ref"] == "Hebrews 7:15" and g["layer"] == "commentary"
    assert [(l["id"], l["kind"], l["seal"]) for l in g["links"]] == [
        ("card_src_greek_nt_hebrews_7_15", "comments_on", "gill_heb_7_15")]
    v = sky.light("card_src_greek_nt_hebrews_7_15")      # holds no links itself; found through the sky
    assert {l["id"] for l in v["links"]} == {"gill_heb_7_15", "melchizedek"}
    assert sky.light("hidden") is None


def test_reference_parsing():
    assert sky.parse_ref("Song of Solomon 2:1") == (22, 2, 1)
    assert sky.parse_ref("1 Samuel 3:4-6") == (9, 3, 4)
    assert sky.parse_ref("John 3") == (43, 3, 0)
    assert sky.parse_ref("The Lamb of God 3") is None
    assert sky.parse_ref("Melchizedek") is None


def test_the_title_sits_below_the_site_bar_however_tall():
    """On .org the site bar carries a second row (the door's rooms), which covered a title fixed at 68px: the landing's
    "The heavens declare" was hidden. The page measures the bar and places the title, the count and the panel below it."""
    from pathlib import Path
    page = (Path(__file__).resolve().parents[1] / "site" / "sky.html").read_text(encoding="utf-8")
    fit = page[page.index("function fitTop("):page.index('window.addEventListener("resize",fitTop)')]
    assert 'querySelector(".nhs")' in fit and "getBoundingClientRect().bottom" in fit
    assert 'querySelector(".top")' in fit and '$("count")' in fit and 'querySelector("aside")' in fit
    assert 'window.addEventListener("resize",fitTop); fitTop();' in page
