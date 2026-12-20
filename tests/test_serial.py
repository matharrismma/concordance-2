"""The serial: the owner's novels voiced a month's credits at a time (src/concordance/serial.py)."""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from concordance import serial
from concordance.web.handler import _byte_range

_PARA = "She danced in the square until the bells rang. " * 12


def _epub(path: Path) -> None:
    def page(title, n):
        return (f"<html><head><title>x</title></head><body><h1>{title}</h1>"
                + "".join(f"<p>{_PARA}{i}</p>" for i in range(n)) + "</body></html>")
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("META-INF/container.xml",
                   '<container><rootfiles><rootfile full-path="OEBPS/content.opf"/></rootfiles></container>')
        z.writestr("OEBPS/content.opf",
                   '<package><manifest>'
                   '<item id="c" href="copyright.xhtml"/><item id="a" href="ch1.xhtml"/><item id="b" href="ch2.xhtml"/>'
                   '</manifest><spine><itemref idref="c"/><itemref idref="a"/><itemref idref="b"/></spine></package>')
        z.writestr("OEBPS/copyright.xhtml", page("Copyright", 2))
        z.writestr("OEBPS/ch1.xhtml", page("One", 3))
        z.writestr("OEBPS/ch2.xhtml", page("Two", 2))


@pytest.fixture
def shelf(tmp_path, monkeypatch):
    site, data = tmp_path / "site", tmp_path / "data"
    (site / "library").mkdir(parents=True)
    _epub(site / "library" / "mine.epub")
    _epub(site / "library" / "the-dancing-plague.epub")
    (site / "library" / "index.json").write_text(json.dumps({"books": [
        {"title": "Mine", "author": "M.R. Harris", "file": "mine.epub"},
        {"title": "The Dancing Plague", "author": "M.R. Harris", "file": "the-dancing-plague.epub"}]}))
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "owner-voice")
    calls = []

    def fake(voice_id, text, before="", after=""):
        if voice_id == "owner-voice" and getattr(fake, "refuse_owner", False):
            raise serial.Refused("HTTP 403: Professional voices require a Creator tier")
        calls.append((voice_id, len(text)))
        return b"ID3" + text[:8].encode()
    monkeypatch.setattr(serial, "synthesize", fake)
    return site, data, calls, fake


def test_front_matter_is_left_out_and_chapters_keep_their_order(shelf):
    site, _, _, _ = shelf
    chs = serial.chapters(site / "library" / "mine.epub")
    assert [c["title"] for c in chs] == ["One", "Two"]


def test_no_piece_is_longer_than_one_call_allows():
    text = "\n\n".join([_PARA * 5, "Short.", _PARA])
    ps = serial.pieces(text)
    assert all(len(p) <= serial.PIECE_MAX for p in ps)
    assert "".join(ps).replace("\n", "").replace(" ", "") == text.replace("\n", "").replace(" ", "")


def test_the_dancing_plague_is_read_by_a_woman_and_the_rest_by_the_owner(shelf):
    _, data, _, _ = shelf
    assert serial.narrator("the-dancing-plague", data)[1] == "Lily"
    assert serial.narrator("mine", data) == ("owner-voice", "the author")


def test_a_run_spends_no_more_than_the_budget_and_the_next_resumes(shelf):
    site, data, calls, _ = shelf
    total = sum(len(p) for b in serial.plan(site, data) for c in b["chapters"] for p in c["pieces"])
    first = serial.run(site, data, budget=total // 2, reserve=0, log=lambda *_: None)
    assert first["spent"] <= total // 2 and first["spent"] == sum(n for _, n in calls)
    assert first["stopped"] == "this cycle's characters are spent"
    calls.clear()
    second = serial.run(site, data, budget=total, reserve=0, log=lambda *_: None)
    assert first["spent"] + second["spent"] == total     # nothing voiced twice
    index = json.loads((site / "serial" / "index.json").read_text())
    assert all(len(s["episodes"]) == s["chapters"] == 2 for s in index["shows"])
    ep = index["shows"][0]["episodes"][0]
    assert (site / ep["file"].lstrip("/")).read_bytes().startswith(b"ID3")


def test_a_narrator_the_account_refuses_is_skipped_and_the_next_book_is_voiced(shelf):
    site, data, calls, fake = shelf
    fake.refuse_owner = True
    r = serial.run(site, data, budget=10 ** 6, reserve=0, log=lambda *_: None)
    assert "Creator tier" in r["notes"]["mine"]
    assert calls and all(v == "pFZP5JQG7iQjIQuC4Bku" for v, _ in calls)
    shows = {s["slug"]: s for s in json.loads((site / "serial" / "index.json").read_text())["shows"]}
    assert shows["the-dancing-plague"]["episodes"] and not shows["mine"]["episodes"]


def test_the_reserve_is_left_unspent(shelf):
    site, data, _, _ = shelf
    r = serial.run(site, data, budget=1000, reserve=1000, log=lambda *_: None)
    assert r["spent"] == 0


@pytest.mark.parametrize("header,want", [
    ("bytes=0-1", (0, 1)), ("bytes=10-", (10, 99)), ("bytes=-5", (95, 99)), ("bytes=90-500", (90, 99)),
    ("", None), ("bytes=100-", None), ("bytes=0-1,5-6", None), ("items=0-1", None), ("bytes=x-", None)])
def test_an_audio_file_answers_one_byte_range(header, want):
    assert _byte_range(header, 100) == want
