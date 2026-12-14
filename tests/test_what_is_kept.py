"""What the engine keeps of a person's own words, as README "What is kept" states it (2026-12-10). One word nobody else
would write goes in by each door, and every file under the data directory is searched for it afterwards."""
from __future__ import annotations

import re
import time
from pathlib import Path

import pytest

from concordance import expand, find, pins, threads
from concordance.config import EngineConfig
from concordance.mcp import server
from concordance.web import api

C = EngineConfig("secular")
SITE = Path(__file__).resolve().parent.parent / "site"
WORD = "zebrafinchquux"


@pytest.fixture
def holding(tmp_path, monkeypatch):
    """The files under the data directory that hold the word."""
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("CONCORDANCE_THREADS_DIR", raising=False)
    return lambda: sorted(p.relative_to(tmp_path).parts[0] for p in tmp_path.rglob("*")
                          if p.is_file() and WORD.encode() in p.read_bytes())


def post(path, **body):
    status, out = api.dispatch("POST", path, {}, body, C)[:2]
    assert status == 200, out
    return out


@pytest.mark.parametrize("tool,args", [("ask", {"text": f"{WORD} is sad today"}), ("discern", {"text": f"{WORD} has 5 moons"}),
                                       ("search", {"query": WORD}), ("verify", {"claim": f"{WORD} has 5 moons", "seal": False}),
                                       ("audit", {"text": f"{WORD}: 12 * 4 = 48", "seal": False})])
def test_the_desk_and_the_agents_door_keep_nothing(holding, monkeypatch, tool, args):
    monkeypatch.setattr(expand, "offline", lambda: False)
    monkeypatch.setattr(find, "find_and_check", lambda *a, **k: None)      # the archives were asked and had nothing
    server._call_tool(tool, args, C)
    assert holding() == []


def test_a_search_that_could_not_ask_the_archives_is_written_on_the_list_of_wants(holding, monkeypatch):
    monkeypatch.setattr(expand, "offline", lambda: True)
    server._call_tool("search", {"query": WORD}, C)
    assert holding() == ["wants.jsonl"]


@pytest.mark.parametrize("path", ["/ask", "/console"])
def test_a_conversation_is_kept_until_it_is_forgotten(holding, path):
    tid = post(path, text=f"remind me to call {WORD} on Friday")["thread_id"]
    assert "threads" in holding()
    assert api.dispatch("DELETE", "/thread", {"id": tid}, None, C)[1] == {"deleted": True}
    assert holding() == []                                   # the reminder pinned from it used to stay behind


@pytest.mark.parametrize("path", ["/ask", "/console"])
def test_an_answer_on_its_way_does_not_bring_a_forgotten_conversation_back(holding, monkeypatch, path):
    """A message still being answered when the person pressed Forget wrote the conversation down again, under the id the
    browser had just let go."""
    tid = post(path, text="good morning")["thread_id"]
    real = threads.append

    def forgotten_meanwhile(*a, **k):
        assert api.dispatch("DELETE", "/thread", {"id": tid}, None, C)[1] == {"deleted": True}
        return real(*a, **k)
    monkeypatch.setattr(threads, "append", forgotten_meanwhile)
    out = post(path, text=f"remind me to call {WORD} on Friday", thread_id=tid)
    assert "thread_id" not in out and holding() == [] and threads.get(tid) is None
    assert not pins.add(tid, "list", WORD)["ok"] and holding() == []


@pytest.mark.parametrize("path", ["/ask", "/console"])
def test_a_page_that_holds_no_conversation_asks_for_none(holding, path):
    out = post(path, text=f"remind me to call {WORD} on Friday", keep=False)
    assert "thread_id" not in out and holding() == []


def test_the_offline_worker_keeps_no_conversation_and_answers_for_no_address_it_does_not_name():
    """It answered every GET it had no rule for from its own last copy, so a conversation just forgotten was still shown."""
    sw = (SITE / "sw.js").read_text(encoding="utf-8")
    never = re.search(r"const NEVER = \[(.*?)\];", sw).group(1)
    assert "/^\\/thread/" in never and "'/threads'" not in sw
    assert sw.index("if (!STATIC.test(url.pathname)) return;") < sw.index("// STATIC — stale-while-revalidate.")


def test_every_page_that_talks_to_the_coach_holds_the_conversation_or_asks_for_none():
    for page in ("coach.html", "console.html", "parable.html"):
        html = (SITE / page).read_text(encoding="utf-8")
        holds = "nh_tid" in html and "method:'DELETE'" in html and "Forget it" in html
        bodies = re.findall(r"/console'.*?body:JSON\.stringify\((.*?)\)\}?", html)
        assert bodies, page
        if not holds:
            assert all("keep:false" in b for b in bodies), (page, bodies)


def test_a_page_that_sends_text_to_be_sealed_does_not_say_nothing_is_stored():
    for page in ("checkit.html", "gateway.html", "verifier.html", "desk.html"):
        html = (SITE / page).read_text(encoding="utf-8").lower()
        assert not re.search("stored nowhere|(nothing is|store)[ -](stored|nothing)", html), page


def test_a_deck_nobody_adds_to_is_shelved_when_the_operator_sets_a_term_and_never_deleted(holding, monkeypatch, tmp_path_factory):
    shelf = tmp_path_factory.mktemp("shelf")
    old = threads.new_thread("secular")["thread_id"]
    threads.append(old, f"remember {WORD}", {"kind": "note"}, surface="secular")
    pins.add(old, "list", WORD)
    rec = threads.get(old)
    rec["updated_at"] = time.time() - 91 * 86400
    threads._write(rec)
    monkeypatch.setattr(threads, "_retained_at", 0.0)
    threads.new_thread("secular")                            # no term set: nothing is forgotten
    time.sleep(0.2)
    assert threads.get(old)
    monkeypatch.setenv("CONCORDANCE_THREADS_KEEP_DAYS", "90")
    threads.new_thread("secular")                            # a term and no shelf: age cannot delete, so nothing moves
    time.sleep(0.2)
    assert threads.get(old)
    monkeypatch.setattr(threads, "_retained_at", 0.0)
    monkeypatch.setenv("CONCORDANCE_THREADS_ARCHIVE_DIR", str(shelf))
    kept = threads.new_thread("secular")["thread_id"]
    on_shelf = lambda: sorted(p.relative_to(shelf).parts[0] for p in shelf.rglob("*.json")   # noqa: E731
                              if WORD.encode() in p.read_bytes())
    until = time.time() + 5
    while on_shelf() != ["pins", "threads"] and time.time() < until:
        time.sleep(0.02)
    assert threads.get(old) is None and threads.get(kept) and holding() == []
    assert on_shelf() == ["pins", "threads"]                 # moved with what was pinned from it, not deleted
    assert api.dispatch("DELETE", "/thread", {"id": old}, None, C)[1] == {"deleted": True}
    assert on_shelf() == []                                  # the person's own "forget it" reaches the shelf
