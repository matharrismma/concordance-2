"""THE CARD BUILDS ON THE SHELF (run 2026-11-12-aether-floor, step shelf): the corpus loader reads cards and edges
from pinned card builds.

A card build is a directory the box built through the gated build path (tools/box_build.py), holding two files in
the map's own format named for the build in snake case: <name>_cards.jsonl and <name>_bridges.jsonl. The builds are
named in one tuple, corpus.CARD_BUILDS, and read only through concordance.builds.built_dir at the hash
src/concordance/build_pins.json pins, inside corpus.py's own load: the one path the boot warm (default_corpus) and
a first request's lazy load (get_card) share. Pinned here on fixture data folders, never the real keeping:

  * a pinned, present build is read: get_card returns its cards, floor_map reads its floor, and the two doors that
    read them, MCP card_get and GET /chains, see the same;
  * its two files join source_files, so the corpus cache keys on them: the cache file for the folder with the
    build differs from the one without it, and a cache hit restores the built cards;
  * a missing or unpinned build, or one on disk under another hash, adds no file and the corpus loads as without
    it; so does every name in the real tuple while its pin names another hash;
  * a build is all or nothing: one built card whose id is already loaded (resident, frozen, or earlier in the same
    build) refuses the whole build, none of its cards and none of its edge rows, counted in LOAD_PHASES and logged,
    so the loaded card is never replaced and never gains an edge from the refused card's rows;
  * a build whose file name a keeping file or an overlay already has is refused whole, counted and logged;
  * built cards stay resident with their bodies, even on a frozen shelf, and even when the frozen cache was warmed
    by a load without the build;
  * a built edge to a frozen card attaches on the frozen side, and the loader adds each declared inverse;
  * an existing floor's map reads byte-identical with the build, and each card a built pillar links to gains that
    one edge and nothing else.

The fixture's words are test data about nothing; they stand for no source. Runnable with pytest.
"""
from __future__ import annotations

import copy
import hashlib
import json
import logging
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import pytest  # noqa: E402

from concordance import builds, chains, corpus, corpus_db  # noqa: E402

BUILD = "fixture-floor"
CARDS_FILE, BRIDGES_FILE = "fixture_floor_cards.jsonl", "fixture_floor_bridges.jsonl"
PIN = hashlib.sha256(b"tests/test_card_builds.py: the fixture build").hexdigest()
OTHER = hashlib.sha256(b"tests/test_card_builds.py: another build of the same name").hexdigest()

ROOT_CARD = "card_k_fixture_root"
OLD_FLOOR, OLD_A, OLD_B, OLD_END = ("card_floor_fixture_old", "card_fixture_old_a", "card_fixture_old_b",
                                    "card_fixture_old_end")
HUB = "card_fixture_hub"
BOOK, BOOK_TWO = "card_src_book_fixture", "card_src_book_fixture_two"        # on the frozen shelf
NEW_FLOOR, NEW_A, NEW_B, NEW_C = ("card_floor_fixture_built", "card_fixture_built_a", "card_fixture_built_b",
                                  "card_fixture_built_c")
FROZEN_SHELF = "gutenberg"

_DDL = ("pragma journal_mode=off; pragma synchronous=off;"
        "create table cards (id text primary key, shelf text, surface text, title text, json text);"
        "create virtual table fts using fts5(id unindexed, text, tokenize='porter unicode61');")


def _card(cid: str, title: str, body: str, shelf: str = "codex", **kw) -> dict:
    c = {"id": cid, "kind": "note", "title": title, "body": body, "shelf": shelf, "box": "fixture",
         "surface": "secular", "visibility": "public", "lifecycle_stage": "public", "generated": False,
         "source": {"label": "test fixture (tests/test_card_builds.py)", "authority_tier": "engine_derived"},
         "connections": []}
    c.update(kw)
    return c


def _edge(a: str, b: str, rel: str, ev: str) -> dict:
    return {"a": a, "b": b, "relationship": rel, "evidence": ev}


# THE KEEPING: a root, an existing floor with two parts and an open end, a hub, and two cards on a frozen shelf
# (one in cards.jsonl, so the frozen cache records that file's resident-line offsets; one in its own extra source)
KEEPING_MAIN = [_card(ROOT_CARD, "Fixture root", "the root every fixture floor hangs from"),
                _card(BOOK_TWO, "Fixture book two", "a second fixture card on the frozen shelf", shelf=FROZEN_SHELF)]
KEEPING_CHAIN = [_card(OLD_FLOOR, "Fixture old floor", "an existing fixture floor"),
                 _card(OLD_A, "Fixture old part a", "the first part of the old floor"),
                 _card(OLD_B, "Fixture old part b", "the second part of the old floor"),
                 _card(OLD_END, "Fixture old open end", "an open question on the old floor"),
                 _card(HUB, "Fixture hub", "a resident card the parts link to")]
KEEPING_BOOK = [_card(BOOK, "Fixture book", "a fixture card on the frozen shelf", shelf=FROZEN_SHELF)]
KEEPING_BRIDGES = [_edge(OLD_FLOOR, ROOT_CARD, "part_of", "the old floor on the fixture map"),
                   _edge(OLD_A, OLD_FLOOR, "part_of", "a part of the old floor"),
                   _edge(OLD_B, OLD_FLOOR, "part_of", "a part of the old floor"),
                   _edge(OLD_END, OLD_FLOOR, "open_end_of", "an open end of the old floor"),
                   _edge(OLD_A, HUB, "connects_at", "the old part a meets the hub")]

# THE BUILD: a floor and three parts, one on the frozen shelf; one link from each part, to the old floor, to the
# frozen book and to the hub; one row per pair and no inverse row (the loader adds the inverse)
BUILT_CARDS = [_card(NEW_FLOOR, "Fixture built floor", "a floor the fixture build carries"),
               _card(NEW_A, "Fixture built part a", "the built part linked to the old floor"),
               _card(NEW_B, "Fixture built part b", "the built part linked to the frozen book"),
               _card(NEW_C, "Fixture built part c", "a built part whose shelf is frozen", shelf=FROZEN_SHELF)]
BUILT_BRIDGES = [_edge(NEW_FLOOR, ROOT_CARD, "part_of", "the built floor on the fixture map"),
                 _edge(NEW_A, NEW_FLOOR, "part_of", "a part of the built floor"),
                 _edge(NEW_B, NEW_FLOOR, "part_of", "a part of the built floor"),
                 _edge(NEW_C, NEW_FLOOR, "part_of", "a part of the built floor"),
                 _edge(NEW_A, OLD_FLOOR, "connects_at", "built part a meets the old floor"),
                 _edge(NEW_B, BOOK, "connects_at", "built part b meets the frozen book"),
                 _edge(NEW_C, HUB, "connects_at", "built part c meets the hub")]


def _rows(p: Path, rows) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def _shard(data: Path) -> None:
    sh = data / "shards"
    sh.mkdir(parents=True)
    shard = corpus_db.shard_of(FROZEN_SHELF)
    db = sqlite3.connect(str(sh / f"{shard}.db"))
    db.executescript(_DDL)
    for c in (KEEPING_BOOK[0], KEEPING_MAIN[1]):
        db.execute("insert into cards values (?,?,?,?,?)",
                   (c["id"], c["shelf"], c["surface"], c["title"], json.dumps(c, ensure_ascii=False)))
        db.execute("insert into fts values (?,?)", (c["id"], f"{c['title']} {c['body']}"))
    db.commit()
    db.close()
    (sh / "manifest.json").write_text(json.dumps({"shards": {shard: {"file": f"{shard}.db", "cards": 2}}}),
                                      encoding="utf-8")


def _keeping(data: Path) -> None:
    _rows(data / "cards.jsonl", KEEPING_MAIN)
    _rows(data / "chain_cards.jsonl", KEEPING_CHAIN)
    _rows(data / "gutenberg_cards.jsonl", KEEPING_BOOK)
    _rows(data / "chain_bridges.jsonl", KEEPING_BRIDGES)
    _shard(data)


def _lay(data: Path, cards=None, bridges=None, name: str = BUILD, digest: str = PIN) -> Path:
    """A build on this machine, as the box lays one out: data/<builds>/<name>/<content hash>/ with its two files."""
    snake = name.replace("-", "_")
    where = data / "builds" / name / digest
    _rows(where / f"{snake}_cards.jsonl", BUILT_CARDS if cards is None else cards)
    _rows(where / f"{snake}_bridges.jsonl", BUILT_BRIDGES if bridges is None else bridges)
    return where


def _pin(tmp: Path, monkeypatch, held: dict) -> None:
    p = tmp / "build_pins.json"
    p.write_text(json.dumps(held, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    monkeypatch.setattr(builds, "PINS", p)


def _reset_corpus_db() -> None:
    for c in list(corpus_db._OPEN.values()):
        try:
            c.close()
        except Exception:  # noqa: BLE001
            pass
    corpus_db._OPEN.clear()
    corpus_db._MANIFEST = None
    corpus_db._USE.clear()


@pytest.fixture()
def keeping(tmp_path, monkeypatch):
    """A fresh fixture keeping with the gutenberg shelf FROZEN (and its shard), both caches off unless a test turns
    one on, and all module state restored. The tuple and the pins are the ones that ship."""
    data = tmp_path / "data"
    _keeping(data)
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(data))
    monkeypatch.setenv("CONCORDANCE_CORPUS_SHARDS", str(data / "shards"))
    monkeypatch.setenv("CONCORDANCE_FREEZE_SHELVES", FROZEN_SHELF)
    monkeypatch.setenv("CONCORDANCE_CORPUS_CACHE", "0")
    monkeypatch.setenv("CONCORDANCE_CORPUS_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("CONCORDANCE_FROZEN_CACHE", "0")
    for k in ("CONCORDANCE_CARDS_JSONL", "CONCORDANCE_CORPUS_DB", "CONCORDANCE_PROPHECY_DIR",
              "CONCORDANCE_FROZEN_CACHE_MIN"):
        monkeypatch.delenv(k, raising=False)
    prior = corpus._DEFAULT
    corpus._DEFAULT = None
    _reset_corpus_db()
    yield data
    corpus._DEFAULT = prior
    _reset_corpus_db()


@pytest.fixture()
def world(keeping, tmp_path, monkeypatch):
    """The fixture keeping with the fixture build named in the tuple and pinned; a test lays it on disk when it
    wants it there."""
    monkeypatch.setattr(corpus, "CARD_BUILDS", (BUILD,), raising=False)
    _pin(tmp_path, monkeypatch, {BUILD: PIN})
    return keeping


def _boot():
    """The boot warm's call: build_server warms corpus.default_corpus()."""
    corpus._DEFAULT = None
    _reset_corpus_db()
    return corpus.default_corpus(), dict(corpus.LOAD_PHASES)


def _edges(card, to=None):
    return sorted((e["to_card_id"], e["relationship"]) for e in (card or {}).get("connections", [])
                  if to is None or e.get("to_card_id") == to)


def _state(cp) -> str:
    """Everything the load produced, as bytes: the resident cards, the frozen index and the frozen side."""
    return json.dumps({"cards": cp.cards, "frozen": {k: list(v) for k, v in cp._frozen.items()},
                       "frozen_edges": cp._frozen_edges}, sort_keys=True, default=str)


def _map(floor: str) -> str:
    return json.dumps(chains.floor_map(floor), sort_keys=True)


# ------------------------------------------------------------------------------------------------ read

def test_a_pinned_build_is_read_by_card_get_and_floor_map(world):
    _lay(world)
    cp, ph = _boot()
    for c in BUILT_CARDS:
        got = corpus.get_card(c["id"])
        assert got is not None, c["id"]
        assert (got["title"], got["body"], got["shelf"]) == (c["title"], c["body"], c["shelf"])
    assert _edges(corpus.get_card(NEW_FLOOR)) == sorted([(ROOT_CARD, "part_of"), (NEW_A, "has_part"),
                                                         (NEW_B, "has_part"), (NEW_C, "has_part")])
    assert (NEW_FLOOR, "has_part") in _edges(corpus.get_card(ROOT_CARD)), "the loader adds the declared inverse"
    m = chains.floor_map(NEW_FLOOR)
    assert [p["id"] for p in m["parts"]] == [NEW_A, NEW_B, NEW_C]
    assert [(s["from"], s["at"]) for s in m["serves"]] == [(NEW_A, OLD_FLOOR), (NEW_B, BOOK), (NEW_C, HUB)]
    assert m["ends"] == [] and m["joints"] == [] and len(m["misses"]) == 3, m
    assert ph["built_cards"] == 4 and ph["built_cards_refused"] == 0 and ph["card_builds"] == [BUILD], ph
    assert ph["bridge_unresolved_by_overlay"] == {} and ph["bridge_rows"] == len(KEEPING_BRIDGES) + len(BUILT_BRIDGES)


def test_the_doors_read_built_cards_as_they_read_the_maps(world):
    """MCP card_get and GET /chains both read corpus.get_card, so a built card reaches both doors."""
    from concordance.config import EngineConfig
    from concordance.mcp.server import handle
    from concordance.web.api import dispatch
    _lay(world)
    _boot()
    sec = EngineConfig("secular")
    r = handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                "params": {"name": "card_get", "arguments": {"id": NEW_FLOOR}}}, sec)
    got = json.loads(r["result"]["content"][0]["text"])
    assert got.get("id") == NEW_FLOOR and got.get("body") == BUILT_CARDS[0]["body"], got
    status, m = dispatch("GET", "/chains", {"floor": NEW_FLOOR}, None, sec)
    assert status == 200 and [p["id"] for p in m["parts"]] == [NEW_A, NEW_B, NEW_C], m
    assert [s["at"] for s in m["serves"]] == [OLD_FLOOR, BOOK, HUB], m


def test_the_first_request_without_a_warm_reads_the_built_cards(world):
    """No warm: the first read builds the corpus lazily, on the same load, and the build is in it."""
    _lay(world)
    corpus._DEFAULT = None
    _reset_corpus_db()
    got = corpus.get_card(NEW_B)
    assert got is not None and got["body"] == BUILT_CARDS[2]["body"]
    corpus._DEFAULT = None
    _reset_corpus_db()
    assert [p["id"] for p in chains.floor_map(NEW_FLOOR)["parts"]] == [NEW_A, NEW_B, NEW_C]


# ------------------------------------------------------------------------------------------------ the cache key

def test_the_build_joins_source_files_and_the_cache_keys_on_it(world, monkeypatch):
    monkeypatch.setenv("CONCORDANCE_CORPUS_CACHE", "1")
    without = [str(p) for p in corpus.source_files()]
    _, ph1 = _boot()
    assert ph1["corpus_cache"] == "miss" and ph1["corpus_cache_saved"] is True, ph1
    where = _lay(world)
    files = [str(p) for p in corpus.source_files()]
    assert files[:len(without)] == without
    assert files[len(without):] == [str(where / CARDS_FILE), str(where / BRIDGES_FILE)]
    _, ph2 = _boot()
    assert ph2["corpus_cache"] == "miss", "the folder with the build is another key, never the cache without it"
    assert ph2["corpus_cache_file"] != ph1["corpus_cache_file"] and ph2["built_cards"] == 4, ph2
    cp3, ph3 = _boot()
    assert ph3["corpus_cache"] == "hit" and ph3["corpus_cache_file"] == ph2["corpus_cache_file"], ph3
    assert NEW_FLOOR in cp3.cards and corpus.get_card(NEW_C)["body"] == BUILT_CARDS[3]["body"]
    assert BOOK in cp3._frozen_edges and (NEW_B, "connects_at") in _edges(corpus.get_card(BOOK))


# ------------------------------------------------------------------------------------------------ absent, unpinned

def test_an_absent_or_unpinned_build_adds_no_file_and_loads_as_without_it(world, tmp_path, monkeypatch):
    """Missing (pinned, nothing on disk), unpinned (on disk, no pin) and another hash (on disk under a hash the pin
    does not name): each lists no build file and loads the same corpus, byte for byte, as the folder never touched."""
    want_files = [str(p) for p in corpus.source_files()]
    cp, _ = _boot()
    want_state, want_map = _state(cp), _map(OLD_FLOOR)

    def same(label):
        assert [str(p) for p in corpus.source_files()] == want_files, label
        cp, ph = _boot()
        assert _state(cp) == want_state and _map(OLD_FLOOR) == want_map, label
        assert ph.get("built_cards", 0) == 0 and NEW_FLOOR not in cp.cards, label

    same("pinned, but not on this machine")
    _lay(world, digest=OTHER)
    same("on disk under a hash the pin does not name")
    _lay(world)
    _pin(tmp_path, monkeypatch, {})
    same("on disk, but not pinned")


def test_the_real_tuple_loads_nothing_while_its_pins_name_another_hash(keeping):
    """The tuple as it ships, with the pins as they ship: a build laid under a hash no pin names loads nothing."""
    want_files = [str(p) for p in corpus.source_files()]
    cp, _ = _boot()
    want_state = _state(cp)
    names = getattr(corpus, "CARD_BUILDS", ("aether-floor",))
    assert "aether-floor" in names
    unpinned = "0" * 64
    for name in names:
        assert builds.pinned_hash(name) != unpinned
        _lay(keeping, name=name, digest=unpinned)
    assert [str(p) for p in corpus.source_files()] == want_files
    cp, ph = _boot()
    assert _state(cp) == want_state and ph.get("built_cards", 0) == 0


# ------------------------------------------------------------------------------------------------ refusals

@pytest.mark.parametrize("dupe", [
    _card(HUB, "An impostor hub", "a built card that takes a resident keeping card's id"),
    _card(BOOK, "An impostor book", "a built card that takes a frozen keeping card's id"),
    _card(NEW_A, "A second built part a", "a built card whose id the same build already carries"),
], ids=["resident", "frozen", "same-build"])
def test_a_build_with_an_id_already_loaded_is_refused_whole_counted_and_logged(world, caplog, dupe):
    """All or nothing: one built card whose id is already loaded (resident, frozen, or earlier in the same build)
    refuses the whole build. The colliding card comes last in the file, so the cards before it are refused too: none
    of the build's cards and none of its edge rows load, the corpus reads byte for byte as the folder without the
    build, and the refusal is counted in LOAD_PHASES and logged with the build's name and the first colliding id."""
    cp, _ = _boot()
    want_state, want_map = _state(cp), _map(OLD_FLOOR)
    _lay(world, cards=BUILT_CARDS + [dupe])
    with caplog.at_level(logging.WARNING, logger="concordance.corpus"):
        cp, ph = _boot()
    assert _state(cp) == want_state and _map(OLD_FLOOR) == want_map, "nothing of the build, cards or edges"
    assert all(corpus.get_card(c["id"]) is None for c in BUILT_CARDS)
    assert ph.get("card_builds_refused") == {BUILD: {"duplicate_ids": 1, "first": dupe["id"]}}, ph
    assert ph.get("built_cards") == 0 and ph.get("built_cards_refused") == 1 and ph.get("card_builds") == [], ph
    assert corpus.get_card(HUB)["title"] == "Fixture hub", "the loaded resident card is never replaced"
    assert BOOK not in cp.cards and BOOK in cp._frozen, "the frozen card stays frozen; no resident copy is added"
    assert corpus.get_card(BOOK)["title"] == "Fixture book"
    msgs = [r.getMessage() for r in caplog.records if repr(BUILD) in r.getMessage()]
    assert any("refused whole" in m and dupe["id"] in m for m in msgs), msgs


def test_a_refused_cards_rows_never_become_edges_on_the_card_that_holds_its_id(world, caplog):
    """checker-101's input (run 2026-11-12-aether-floor, ledger line 20): a build carries a card with the keeping
    hub's id and a row making it part_of the built floor. Were the impostor alone refused, its row would land on the
    keeping's hub and the built floor's map would list the hub among its parts: an edge no source made. The whole
    build is refused instead: the hub keeps its title and gains no edge, and the built floor does not load at all."""
    _boot()
    hub_before = copy.deepcopy(corpus.get_card(HUB))
    impostor = _card(HUB, "An impostor hub", "a built card that reuses the keeping's hub id")
    rows = BUILT_BRIDGES + [_edge(HUB, NEW_FLOOR, "part_of", "the build's own hub, a part of its floor")]
    _lay(world, cards=BUILT_CARDS + [impostor], bridges=rows)
    with caplog.at_level(logging.WARNING, logger="concordance.corpus"):
        _cp, ph = _boot()
    assert corpus.get_card(HUB) == hub_before, "the hub keeps its title and gains no edge"
    assert corpus.get_card(NEW_FLOOR) is None and chains.floor_map(NEW_FLOOR) is None, "the built floor is not loaded"
    assert ph.get("card_builds_refused") == {BUILD: {"duplicate_ids": 1, "first": HUB}}, ph
    assert ph.get("built_cards") == 0 and ph.get("built_cards_refused") == 1, ph
    msgs = [r.getMessage() for r in caplog.records if repr(BUILD) in r.getMessage()]
    assert any("refused whole" in m and HUB in m for m in msgs), msgs


@pytest.mark.parametrize("name,clash", [("chain", ["chain_cards.jsonl", "chain_bridges.jsonl"]),
                                        ("receipt", ["receipt_cards.jsonl"])])
def test_a_build_named_like_a_keeping_file_is_refused(world, tmp_path, monkeypatch, caplog, name, clash):
    """The frozen cache keys its line positions by bare file name, so a built file never carries a keeping file's or
    an overlay's name: such a build is refused whole, counted and logged, and the keeping's own file reads as before."""
    monkeypatch.setattr(corpus, "CARD_BUILDS", (name,), raising=False)
    _pin(tmp_path, monkeypatch, {name: PIN})
    want_files = [str(p) for p in corpus.source_files()]
    cp, _ = _boot()
    want_state = _state(cp)
    stray = _card("card_fixture_named_like_a_keeping_file", "A stray built card", "a card in a refused build")
    _lay(world, name=name, cards=[stray], bridges=[_edge(stray["id"], HUB, "connects_at", "a refused edge")])
    assert [str(p) for p in corpus.source_files()] == want_files
    with caplog.at_level(logging.WARNING, logger="concordance.corpus"):
        cp, ph = _boot()
    assert _state(cp) == want_state and stray["id"] not in cp.cards
    assert ph.get("card_builds_refused") == {name: {"file_names": clash}} and ph.get("card_builds") == [], ph
    assert any(name in r.getMessage() and clash[0] in r.getMessage() for r in caplog.records)


# ------------------------------------------------------------------------------------------------ the freeze

def test_a_built_card_on_a_frozen_shelf_stays_resident_with_its_body(world):
    _lay(world)
    cp, ph = _boot()
    assert BOOK in cp._frozen and BOOK not in cp.cards, "the shelf is frozen for the keeping's own cards"
    assert NEW_C in cp.cards and NEW_C not in cp._frozen
    got = corpus.get_card(NEW_C)
    assert got["shelf"] == FROZEN_SHELF and got["body"] == BUILT_CARDS[3]["body"] and not got.get("frozen")
    assert _edges(got) == sorted([(NEW_FLOOR, "part_of"), (HUB, "connects_at")])


def test_a_frozen_cache_warmed_without_the_build_still_loads_the_build_whole(world, monkeypatch):
    monkeypatch.setenv("CONCORDANCE_FROZEN_CACHE", "1")
    monkeypatch.setenv("CONCORDANCE_FROZEN_CACHE_MIN", "1")
    _, ph1 = _boot()
    assert ph1["frozen_cache"] == "miss" and "cards.jsonl" in ph1["cached_contributors"], ph1
    _lay(world)
    cp, ph2 = _boot()
    assert ph2["frozen_cache"] == "hit", ph2
    for c in BUILT_CARDS:
        assert c["id"] in cp.cards and cp.cards[c["id"]]["body"] == c["body"], c["id"]
    assert ROOT_CARD in cp.cards and {BOOK, BOOK_TWO} <= set(cp._frozen)
    assert ph2["built_cards"] == 4, ph2


def test_an_edge_from_a_built_card_to_a_frozen_card_attaches_on_the_frozen_side(world):
    _lay(world)
    cp, ph = _boot()
    assert BOOK not in cp.cards and BOOK in cp._frozen
    assert (BOOK, "connects_at") in _edges(cp.cards[NEW_B])
    assert {"to_card_id": NEW_B, "relationship": "connects_at",
            "evidence": "built part b meets the frozen book"} in cp._frozen_edges.get(BOOK, [])
    book = corpus.get_card(BOOK)
    assert book["body"] == KEEPING_BOOK[0]["body"], "the full card, rehydrated from the shard"
    assert _edges(book, NEW_B) == [(NEW_B, "connects_at")]
    assert ph["bridge_edges_frozen_side"] == 1 and ph["bridge_rows_unresolved"] == 0, ph


# ------------------------------------------------------------------------------------------------ the map

def test_an_existing_floor_reads_byte_identical_with_the_build(world):
    _, _ = _boot()
    before = _map(OLD_FLOOR)
    _lay(world)
    _boot()
    assert _map(OLD_FLOOR) == before


def test_each_linked_card_gains_the_one_edge_to_its_pillar_and_nothing_else(world):
    _boot()
    before = {cid: copy.deepcopy(corpus.get_card(cid)) for cid in (OLD_FLOOR, HUB, BOOK, ROOT_CARD)}
    _lay(world)
    _boot()
    gained = {OLD_FLOOR: {"to_card_id": NEW_A, "relationship": "connects_at",
                          "evidence": "built part a meets the old floor"},
              HUB: {"to_card_id": NEW_C, "relationship": "connects_at", "evidence": "built part c meets the hub"},
              BOOK: {"to_card_id": NEW_B, "relationship": "connects_at",
                     "evidence": "built part b meets the frozen book"},
              ROOT_CARD: {"to_card_id": NEW_FLOOR, "relationship": "has_part",
                          "evidence": "the built floor on the fixture map"}}
    for cid, edge in gained.items():
        now = corpus.get_card(cid)
        want = dict(before[cid], connections=before[cid]["connections"] + [edge])
        assert now == want, cid


if __name__ == "__main__":
    sys.exit(int(pytest.main([__file__, "-q"])))
