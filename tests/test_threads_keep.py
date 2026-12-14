"""How long a deck is kept: age forgets a deck bound to nobody's key, and never one that is somebody's.

The owner, 2026-12-14: unowned threads expire after 90 days. A thread tied to a person's identity key is theirs.
"""
from __future__ import annotations

import time

import pytest

from concordance import binding, threads

DAY = 86400.0
OWNER = "a1b2c3d4e5f60718"


@pytest.fixture()
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("CONCORDANCE_THREADS_DIR", str(tmp_path / "threads"))
    monkeypatch.setenv("CONCORDANCE_BINDINGS_DIR", str(tmp_path / "bindings"))
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    return tmp_path


def deck(days_old: float, *, owner: str = "") -> str:
    """A deck last added to `days_old` days ago, bound to `owner` when one is named."""
    rec = threads.new_thread("secular")
    rec["updated_at"] = round(time.time() - days_old * DAY, 3)
    threads._write(rec)
    if owner:
        assert binding.attach(owner, rec["thread_id"])
    return rec["thread_id"]


def test_age_forgets_an_unowned_deck_and_keeps_a_newer_one(store):
    old, new = deck(91), deck(89)
    assert threads.prune(max_age_days=90) == 1
    assert threads.get(old) is None and threads.get(new) is not None


def test_age_never_forgets_a_deck_that_is_somebodys(store):
    mine, nobodys = deck(400, owner=OWNER), deck(400)
    assert threads.prune(max_age_days=90) == 1
    assert threads.get(mine) is not None and threads.get(nobodys) is None
    assert binding.owner_of(mine) == OWNER


def test_the_count_can_be_read_before_anything_is_forgotten(store):
    old, mine, new = deck(120), deck(120, owner=OWNER), deck(1)
    would = threads.expirable(90)
    assert [t["thread_id"] for t in would] == [old]
    assert all(threads.get(t) is not None for t in (old, mine, new))          # reading forgot nothing
    assert threads.expirable(90, now=time.time() + 100 * DAY) and len(threads.expirable(90, now=time.time() + 100 * DAY)) == 2


def test_a_deck_whose_owner_cannot_be_read_is_kept(store, monkeypatch):
    old = deck(200)

    def broken(_tid):
        raise OSError("the bindings store is unreadable")

    monkeypatch.setattr(binding, "owner_of", broken)
    assert threads.expirable(90) == []
    assert threads.prune(max_age_days=90) == 0 and threads.get(old) is not None


def test_the_owner_can_still_forget_their_own_deck(store):
    mine = deck(400, owner=OWNER)
    assert threads.delete(mine) is True and threads.get(mine) is None


def test_with_no_setting_nothing_is_forgotten_by_age(store, monkeypatch):
    old = deck(1000)
    monkeypatch.delenv("CONCORDANCE_THREADS_KEEP_DAYS", raising=False)
    monkeypatch.setattr(threads, "_retained_at", 0.0)
    started = []
    monkeypatch.setattr(threads.threading, "Thread", lambda **kw: started.append(kw) or (_ for _ in ()).throw(AssertionError))
    threads._retain()
    assert started == [] and threads.get(old) is not None


def test_the_setting_starts_the_daily_look_with_its_days(store, monkeypatch):
    monkeypatch.setenv("CONCORDANCE_THREADS_KEEP_DAYS", "90")
    monkeypatch.setattr(threads, "_retained_at", 0.0)
    started = []

    class Once:
        def __init__(self, **kw):
            started.append(kw)

        def start(self):
            pass

    monkeypatch.setattr(threads.threading, "Thread", Once)
    threads._retain()
    threads._retain()                                                          # looked for once a day, not twice
    assert len(started) == 1 and started[0]["target"] is threads.prune
    assert started[0]["kwargs"] == {"max_age_days": 90.0}
