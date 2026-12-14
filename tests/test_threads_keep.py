"""How long a deck stays on the live path: age moves a deck bound to nobody's key to a shelf, and never deletes one.

The owner, 2026-12-14: unowned threads after 90 days, and, shown the count, "Archive them". A thread tied to a
person's identity key is theirs and stays where it is.
"""
from __future__ import annotations

import hashlib
import time

import pytest

from concordance import binding, pins, threads

DAY = 86400.0
OWNER = "a1b2c3d4e5f60718"


@pytest.fixture()
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("CONCORDANCE_THREADS_DIR", str(tmp_path / "threads"))
    monkeypatch.setenv("CONCORDANCE_BINDINGS_DIR", str(tmp_path / "bindings"))
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("CONCORDANCE_THREADS_ARCHIVE_DIR", str(tmp_path / "shelf"))
    return tmp_path


def deck(days_old: float, *, owner: str = "") -> str:
    """A deck last added to `days_old` days ago, bound to `owner` when one is named."""
    rec = threads.new_thread("secular")
    rec["updated_at"] = round(time.time() - days_old * DAY, 3)
    threads._write(rec)
    if owner:
        assert binding.attach(owner, rec["thread_id"])
    return rec["thread_id"]


def shelved(store, tid: str):
    return store / "shelf" / "threads" / tid[:2] / f"{tid[2:]}.json"


def live(tid: str):
    return threads._path(threads._threads_dir(), tid)


def every_file(root) -> dict:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


# ---- age moves, and never deletes --------------------------------------------------------------------------------

def test_age_moves_an_unowned_deck_to_the_shelf_byte_for_byte(store):
    old, new = deck(91), deck(89)
    before = live(old).read_bytes()
    assert threads.prune(max_age_days=90) == 1
    assert threads.get(old) is None and threads.get(new) is not None
    assert shelved(store, old).read_bytes() == before                         # the same bytes, on the shelf


def test_no_byte_is_lost_whatever_age_does(store):
    """Across the live path and the shelf together, every deck's bytes are still somewhere after a prune."""
    ids = [deck(d) for d in (500, 200, 91, 30)] + [deck(300, owner=OWNER)]
    before = {live(t).read_bytes() for t in ids}
    threads.prune(max_age_days=90)
    after = {b for name, b in every_file(store).items() if "/threads/" in "/" + name and "bindings" not in name}
    assert before <= after


def test_the_shelf_lists_what_it_took(store):
    old = deck(120)
    data = live(old).read_bytes()
    threads.prune(max_age_days=90)
    lines = (store / "shelf" / "archived.tsv").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    path, tid, digest, size, at = lines[0].split("\t")
    assert path == f"threads/{old[:2]}/{old[2:]}.json" and tid == old
    assert digest == hashlib.sha256(data).hexdigest() and int(size) == len(data)
    assert abs(int(at) - time.time()) < 60


def test_what_was_pinned_from_a_deck_goes_to_the_shelf_with_it(store):
    old = deck(120)
    pin = pins._path(old)
    pin.parent.mkdir(parents=True, exist_ok=True)
    pin.write_text('[{"id": "p1", "text": "their own words"}]', encoding="utf-8")
    threads.prune(max_age_days=90)
    assert not pin.exists()
    assert (store / "shelf" / "pins" / f"{old}.json").read_text(encoding="utf-8").count("their own words") == 1


def test_a_shelved_deck_moved_back_is_whole_again(store):
    old = deck(120)
    threads.append(old, "what is grace", {"kind": "found"})
    rec = threads.get(old)
    rec["updated_at"] = round(time.time() - 120 * DAY, 3)
    threads._write(rec)
    threads.prune(max_age_days=90)
    live(old).parent.mkdir(parents=True, exist_ok=True)
    shelved(store, old).rename(live(old))
    assert threads.verify_thread(old)[0] is True


def test_a_second_deck_of_the_same_id_is_kept_beside_the_first(store):
    old = deck(120)
    first = live(old).read_bytes()
    assert threads.archive(old) is True
    rec = threads._new_record(old)                                             # its holder came back and began again
    rec["title"] = "begun again"
    threads._write(rec)
    second = live(old).read_bytes()
    assert threads.archive(old) is True
    kept = sorted(p.read_bytes() for p in shelved(store, old).parent.glob("*.json"))
    assert kept == sorted([first, second]) and first != second


# ---- what age never touches --------------------------------------------------------------------------------------

def test_age_never_moves_a_deck_that_is_somebodys(store):
    mine, nobodys = deck(400, owner=OWNER), deck(400)
    assert threads.prune(max_age_days=90) == 1
    assert threads.get(mine) is not None and threads.get(nobodys) is None
    assert binding.owner_of(mine) == OWNER and not shelved(store, mine).exists()


def test_with_no_shelf_named_age_moves_nothing_and_deletes_nothing(store, monkeypatch):
    monkeypatch.delenv("CONCORDANCE_THREADS_ARCHIVE_DIR")
    old = deck(1000)
    before = every_file(store)
    assert threads.prune(max_age_days=90) == 0
    assert threads.archive(old) is False
    assert every_file(store) == before


def test_a_shelf_that_cannot_take_a_deck_leaves_it_where_it_is(store, monkeypatch):
    old = deck(200)

    def refuse(_src, _dst):
        raise OSError("the shelf is on another disk")

    with monkeypatch.context() as m:
        m.setattr(threads.os, "replace", refuse)
        assert threads.prune(max_age_days=90) == 0
    assert threads.get(old) is not None and not (store / "shelf" / "archived.tsv").exists()


def test_a_deck_whose_owner_cannot_be_read_is_kept(store, monkeypatch):
    old = deck(200)

    def broken(_tid):
        raise OSError("the bindings store is unreadable")

    monkeypatch.setattr(binding, "owner_of", broken)
    assert threads.expirable(90) == []
    assert threads.prune(max_age_days=90) == 0 and threads.get(old) is not None


def test_the_count_can_be_read_before_anything_moves(store):
    old, mine, new = deck(120), deck(120, owner=OWNER), deck(1)
    before = every_file(store)
    assert [t["thread_id"] for t in threads.expirable(90)] == [old]
    later = {t["thread_id"] for t in threads.expirable(90, now=time.time() + 100 * DAY)}
    assert later == {old, new} and mine not in later                             # `new` too, by then; never `mine`
    assert every_file(store) == before


def test_a_person_can_still_forget_their_own_deck_for_good(store):
    mine = deck(400, owner=OWNER)
    assert threads.delete(mine) is True and threads.get(mine) is None
    assert not shelved(store, mine).exists()                                     # forgotten is not shelved


def test_forget_it_reaches_a_deck_age_already_shelved(store):
    """The page says "That conversation is forgotten". It must be true of a deck that moved to the shelf."""
    old, other = deck(120), deck(120)
    pin = pins._path(old)
    pin.parent.mkdir(parents=True, exist_ok=True)
    pin.write_text("[]", encoding="utf-8")
    threads.archive(old)
    threads._write(threads._new_record(old))                                     # began again, shelved again
    threads.archive(old)
    threads.archive(other)
    assert threads.delete(old) is True
    left = [n for n in every_file(store / "shelf") if n != "archived.tsv"]
    assert left == [f"threads/{other[:2]}/{other[2:]}.json"]                     # every copy of theirs, nobody else's
    assert threads.delete(old) is False


# ---- the daily look ----------------------------------------------------------------------------------------------

class Once:
    started: list = []

    def __init__(self, **kw):
        Once.started.append(kw)

    def start(self):
        pass


@pytest.fixture()
def look(store, monkeypatch):
    Once.started = []
    monkeypatch.setattr(threads, "_retained_at", 0.0)
    monkeypatch.setattr(threads.threading, "Thread", Once)
    return Once.started


def test_both_settings_start_the_daily_look_once(look, monkeypatch):
    monkeypatch.setenv("CONCORDANCE_THREADS_KEEP_DAYS", "90")
    threads._retain()
    threads._retain()                                                            # once a day, not twice
    assert len(look) == 1 and look[0]["target"] is threads.prune
    assert look[0]["kwargs"] == {"max_age_days": 90.0}


@pytest.mark.parametrize("days, shelf", [(None, True), ("90", False), ("0", True), ("ninety", True)])
def test_without_both_settings_the_look_never_starts(look, monkeypatch, days, shelf):
    if days is None:
        monkeypatch.delenv("CONCORDANCE_THREADS_KEEP_DAYS", raising=False)
    else:
        monkeypatch.setenv("CONCORDANCE_THREADS_KEEP_DAYS", days)
    if not shelf:
        monkeypatch.delenv("CONCORDANCE_THREADS_ARCHIVE_DIR")
    threads._retain()
    assert look == []
