"""A seal's file is there whole or not at all, a damaged one is not taken for the seal, and a ledger whose newest entry was
deleted says so. Until 2026-12-10 a crash part way through a write left half a record at its permanent address; sealing the
same check again found "a file there" and handed out that address; and a chain with its end cut off still verified."""
from __future__ import annotations

import json
import os
import threading

import pytest

from concordance import cas, ledger
from concordance.gates import ok
from concordance.packet import EngineResult
from concordance.record import build_record
REC = {"overall": "PASS", "verifier_results": [{"name": "a", "detail": "2+2 = 4"}]}


def path_of(base, h):
    return base / h[:2] / f"{h[2:]}.json"


def test_a_write_cut_short_leaves_nothing_at_the_address(tmp_path, monkeypatch):
    def power_cut(_fd):
        raise OSError("the disk went away")
    monkeypatch.setattr(cas.os, "fsync", power_cut)
    with pytest.raises(OSError):
        cas.store(REC, base_dir=tmp_path, card=False)
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == []


def test_a_damaged_file_is_written_again(tmp_path):
    h = cas.store(REC, base_dir=tmp_path, card=False)
    whole = path_of(tmp_path, h).read_bytes()
    for damage in (whole[: len(whole) // 2], b"", whole.replace(b"2+2 = 4", b"2+2 = 5")):
        path_of(tmp_path, h).write_bytes(damage)
        assert cas.store(REC, base_dir=tmp_path, card=False) == h
        assert path_of(tmp_path, h).read_bytes() == whole


def test_a_whole_file_is_left_alone(tmp_path):
    h = cas.store(REC, base_dir=tmp_path, card=False)
    os.utime(path_of(tmp_path, h), (1, 1))
    cas.store(REC, base_dir=tmp_path, card=False)
    assert path_of(tmp_path, h).stat().st_mtime == 1


def test_many_writers_and_readers_of_one_seal_never_meet_half_of_it(tmp_path):
    wrong = []
    h = cas.store(REC, base_dir=tmp_path, card=False)
    whole = path_of(tmp_path, h).read_bytes()

    def write():
        try:
            [cas.store(REC, base_dir=tmp_path, overwrite=True, card=False) for _ in range(25)]
        except Exception as e:  # noqa: BLE001 - a failure in a thread is this test's to report
            wrong.append(repr(e))

    def read():
        for _ in range(200):
            try:
                if path_of(tmp_path, h).read_bytes() != whole:
                    wrong.append("half")
            except PermissionError:                       # Windows, in the instant of the rename: nothing was read
                pass
    threads = [threading.Thread(target=f) for f in (write, write, read, read)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert wrong == []
    assert [p.name for p in tmp_path.rglob("*.tmp")] == []


def seal(n, d):
    for i in range(n):
        rec = build_record(engine_result=EngineResult("PASS", [ok("RED"), ok("FLOOR")]), packet_id=f"p{i}")
        ledger.seal_record(rec, summary=f"entry {i}", ledger_dir=d / "ledger", cas_base=d / "cas")
    return sorted((d / "ledger").glob("*.json"), key=lambda p: json.loads(p.read_text(encoding="utf-8"))["sealed_at"])


def test_the_newest_entry_deleted_is_reported(tmp_path):
    files = seal(4, tmp_path)
    good = ledger.verify_chain(tmp_path / "ledger", cas_base=tmp_path / "cas")
    assert good["ok"] and good["cut"] is None and good["total"] == 4
    assert good["head"] == json.loads(files[-1].read_text(encoding="utf-8"))["content_hash"]
    files[-1].unlink()
    cut = ledger.verify_chain(tmp_path / "ledger", cas_base=tmp_path / "cas")
    assert not cut["ok"] and cut["cut"]["file"] == files[-1].name and cut["cut"]["content_hash"] == good["head"]


def test_an_empty_or_unpointed_ledger_is_not_called_cut(tmp_path):
    none = ledger.verify_chain(tmp_path / "ledger", cas_base=tmp_path / "cas")
    assert none["ok"] and none["head"] is None
    seal(2, tmp_path)
    (tmp_path / "ledger" / ".chain.head").unlink()        # a ledger from before the pointer was kept
    assert ledger.verify_chain(tmp_path / "ledger", cas_base=tmp_path / "cas")["ok"]
