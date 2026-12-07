"""What each face gathers is read at the box's shape before a change is put to anyone.

On 2026-12-01 a change to what the faces gather was measured on a laptop keeping, shipped, and measured again
on the box: 5 of 42 of one face's questions had changed on the laptop, 16 of 42 changed on the box, and a
question about doubt was led by the wrong card. It was rolled back the same night. tools/face_gathers.py is the
reading that would have shown it first, and tools/compare_ship.sh runs it on the box for two source trees —
the engine's own, and the same with the candidate files laid over — without deploying anything.

What these tests hold:
  * the reading RECORDS and never grades: every search a face made, the page it served, a raise as a raise;
  * the comparison counts a changed page to its face, refuses to compare what was not asked alike, and names
    the hash seed's own share so a seed's flip is not read as the change's;
  * it is READ-ONLY: the trail, the load tally and the keeping's load cache are off before the engine is
    imported, it imports no module that can write, and the box's half writes only inside its own temporary
    directory and restarts nothing;
  * the laptop's half makes ONE call, sends only what it named, and refuses everything else before any call.
"""
from __future__ import annotations

import ast
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

TOOL = ROOT / "tools" / "face_gathers.py"
SHIP = ROOT / "tools" / "compare_ship.sh"
BOX = ROOT / "tools" / "compare_box.sh"

_spec = importlib.util.spec_from_file_location("face_gathers", TOOL)
fg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fg)


# ------------------------------------------------------------------------------------------------ stand-ins
def _card(cid: str, shelf: str = "law", via: str = "") -> dict:
    c = {"id": cid, "title": f"card {cid}", "shelf": shelf}
    if via:
        c["via"] = via
    return c


def _compose(fid, text, search_fn=None, discern_fn=None, faculty_fn=None, **_kw):
    """A face, as faces.compose behaves: its own shelves first, the whole keeping when those come back empty."""
    if text == "a cry":
        return {"kind": "crisis", "gathered": []}
    if text == "boom":
        raise RuntimeError("fell over")
    hits = search_fn(text, shelves={"law"}, limit=6) or search_fn(text, shelves=None, limit=6)
    return {"kind": "served", "gathered": hits}


def _search(table, seen=None):
    def search(q, shelves=None, limit=6):               # the old signature: no walked cards
        if seen is not None:
            seen.append((q, shelves is not None, limit))
        return list(table.get((q, shelves is not None), []))
    return search


def _arm(name, seed, pages):
    """One GATHERS line's content: pages = [(face, question, [card ids])]."""
    return {"arm": name, "seed": seed, "asks": [
        {"face": f, "q": q, "kind": "served", "ms": 1.0,
         "calls": [{"scoped": True, "also": 0, "ms": 1.0, "hits": [[c, "law", f"card {c}", None] for c in ids]}]}
        for f, q, ids in pages]}


# ------------------------------------------------------------------------------------------- the questions
def test_the_questions_are_read_from_the_villages_file_and_from_a_plain_plan(tmp_path):
    routes = tmp_path / "routes.json"
    routes.write_text(json.dumps({"about": "ours", "routes": [
        {"text": "one", "faces": ["face_a", "face_b"]}, {"text": "  ", "faces": ["face_a"]},
        {"text": "two", "faces": ["face_b"]}]}), encoding="utf-8")
    assert fg.asks(routes) == [("face_a", "one"), ("face_b", "one"), ("face_b", "two")]
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"about": "a note, not a face", "face_a": ["one", ""], "face_b": ["two"]}),
                    encoding="utf-8")
    assert fg.asks(plan) == [("face_a", "one"), ("face_b", "two")]


def test_a_file_with_no_question_is_refused(tmp_path):
    for doc in ({"routes": []}, {"about": "nothing else"}, []):
        p = tmp_path / "empty.json"
        p.write_text(json.dumps(doc), encoding="utf-8")
        with pytest.raises(fg.Refusal):
            fg.asks(p)


def test_both_question_files_name_only_faces_that_exist():
    from concordance import faces
    known = set(faces.faces())
    for name in ("face_routes.json", "face_gather_asks.json"):
        pairs = fg.asks(ROOT / "eval" / name)
        assert pairs and {f for f, _t in pairs} <= known, name
    assert len(fg.asks(ROOT / "eval" / "face_gather_asks.json")) == 96


# ------------------------------------------------------------------------------------------------ the walk
def test_the_walk_records_every_search_in_order_and_the_page_that_was_served():
    table = {("own", True): [_card("a"), _card("b", via="meaning")],
             ("far", False): [_card("z", shelf="history")]}
    seen: list = []
    recs = fg.walk([("face_x", "own"), ("face_x", "far"), ("face_x", "none")], _compose, _search(table, seen))
    own, far, none = recs
    assert [c["scoped"] for c in own["calls"]] == [True]
    assert fg.served(own) == [["a", "law", "card a", None], ["b", "law", "card b", "meaning"]]
    assert [c["scoped"] for c in far["calls"]] == [True, False]         # its own shelves, then the whole keeping
    assert [h[0] for h in fg.served(far)] == ["z"]
    assert [c["scoped"] for c in none["calls"]] == [True, False] and fg.served(none) == []
    assert all(r["kind"] == "served" and "raised" not in r for r in recs)
    assert seen[0] == ("own", True, 6)                                  # asked as the face asked it


def test_a_cry_is_recorded_as_the_gates_and_a_raise_as_a_raise():
    recs = fg.walk([("face_x", "a cry"), ("face_x", "boom")], _compose, _search({}))
    assert recs[0]["kind"] == "crisis" and recs[0]["calls"] == []
    assert recs[1]["raised"] == "RuntimeError: fell over" and "kind" not in recs[1]


def test_walked_cards_are_handed_on_only_when_there_are_some():
    got = []

    def compose(fid, text, search_fn=None, walk_fn=None, **_kw):
        search_fn(text, shelves={"law"}, limit=6, also=frozenset(walk_fn("a.box")))
        return {"kind": "served", "walked": [{"path": "a.box", "cards": 2, "gathered": 1}],
                "context": {"asked": "the stripped words"}}

    def search(q, shelves=None, limit=6, also=None):
        got.append(also)
        return [_card("a")]

    rec = fg.walk([("face_x", "my pastor said the words")], compose, search, walk_fn=lambda p: ["a", "b"])[0]
    assert got == [frozenset({"a", "b"})] and rec["calls"][0]["also"] == 2
    assert rec["walked"] == [{"path": "a.box", "cards": 2, "gathered": 1}] and rec["asked"] == "the stripped words"


# ------------------------------------------------------------------------------------------ the comparison
PAGES = [("face_a", "one", ["a", "b"]), ("face_a", "two", ["c"]), ("face_b", "one", ["d"])]


def test_two_trees_that_gather_alike_change_nothing():
    rep = fg.compare([_arm("old", "0", PAGES), _arm("new", "0", PAGES)])
    assert rep["old"] == "old" and rep["new"] == "new"
    assert [(s["seed"], s["asks"], s["changed"]) for s in rep["seeds"]] == [("0", 3, [])]


def test_a_changed_page_is_counted_to_its_face_and_order_is_a_change():
    after = [("face_a", "one", ["b", "a"]), ("face_a", "two", ["c"]), ("face_b", "one", ["d", "e"])]
    s = fg.compare([_arm("old", "0", PAGES), _arm("new", "0", after)])["seeds"][0]
    assert [(c["face"], c["q"]) for c in s["changed"]] == [("face_a", "one"), ("face_b", "one")]
    assert s["faces"] == {"face_a": {"asks": 2, "changed": 1}, "face_b": {"asks": 1, "changed": 1}}


def test_a_tree_that_raised_where_the_other_served_is_a_change():
    new = _arm("new", "0", PAGES)
    new["asks"][1] = {"face": "face_a", "q": "two", "calls": [], "raised": "KeyError: 'x'", "ms": 0.1}
    s = fg.compare([_arm("old", "0", PAGES), new])["seeds"][0]
    assert [(c["face"], c["q"]) for c in s["changed"]] == [("face_a", "two")]
    assert s["raised"] == {"old": 0, "new": 1}


def test_what_cannot_be_compared_is_refused():
    with pytest.raises(fg.Refusal):                               # one tree
        fg.compare([_arm("old", "0", PAGES), _arm("old", "1", PAGES)])
    with pytest.raises(fg.Refusal):                               # three
        fg.compare([_arm("old", "0", PAGES), _arm("new", "0", PAGES), _arm("other", "0", PAGES)])
    with pytest.raises(fg.Refusal):                               # no seed run on both
        fg.compare([_arm("old", "0", PAGES), _arm("new", "1", PAGES)])
    with pytest.raises(fg.Refusal):                               # not asked the same questions
        fg.compare([_arm("old", "0", PAGES), _arm("new", "0", PAGES[:2])])


def test_the_seeds_own_share_is_named_tree_by_tree():
    flipped = [("face_a", "one", ["a", "b"]), ("face_a", "two", ["x"]), ("face_b", "one", ["d"])]
    rep = fg.compare([_arm("old", "0", PAGES), _arm("new", "0", PAGES),
                      _arm("old", "1", flipped), _arm("new", "1", PAGES)])
    assert rep["varies"] == {"old": 1, "new": 0}
    assert [len(s["changed"]) for s in rep["seeds"]] == [0, 1]    # at seed 1 the trees differ: read with the line above
    assert fg.compare([_arm("old", "0", PAGES), _arm("new", "0", PAGES)])["varies"] == {}    # one seed says nothing


def test_only_its_own_lines_are_read_from_a_stream():
    line = fg.MARK + json.dumps(_arm("old", "0", PAGES))
    arms = fg.read(["compare_box: 01:02:03Z", line, "", "Running as unit: x.service", "GATHERS_JSON-not-ours"])
    assert len(arms) == 1 and arms[0]["arm"] == "old"


def test_the_report_says_it_grades_nothing(capsys):
    after = [("face_a", "one", ["b"]), ("face_a", "two", ["c"]), ("face_b", "one", ["d"])]
    fg.show(fg.compare([_arm("old", "0", PAGES), _arm("new", "0", after)]))
    out = capsys.readouterr().out
    assert "1 changed" in out and "face_a" in out and "1 of 2" in out
    assert "nothing here grades an answer" in out and "a person's reading" in out
    assert "old: law: card a | law: card b" in out and "new: law: card b" in out


def test_what_the_face_names_as_found_is_recorded_and_so_is_its_gap():
    def compose(fid, text, search_fn=None, **_kw):
        hits = search_fn(text, shelves={"law"}, limit=6)
        voice = {"found": "From X: card a"} if text == "named" else {"gap": "I do not have this."}
        return {"kind": "served", "gathered": hits, "voice": voice}

    table = {("named", True): [_card("a")], ("silent", True): [_card("a")]}
    named, silent = fg.walk([("face_x", "named"), ("face_x", "silent")], compose, _search(table))
    assert named["says"] == "From X: card a" and silent["says"] == fg.GAP
    assert "says" not in fg.walk([("face_x", "own")], _compose, _search({}))[0]     # a face with no voice says nothing


def test_a_change_in_what_the_face_names_alone_is_a_change(capsys):
    # 2026-12-07 (plan A7): which card the voice names can change while every page stays as it was
    old, new = _arm("old", "0", PAGES), _arm("new", "0", PAGES)
    old["asks"][0]["says"], new["asks"][0]["says"] = "From X: card a", fg.GAP
    rep = fg.compare([old, new])
    assert [(c["face"], c["q"]) for c in rep["seeds"][0]["changed"]] == [("face_a", "one")]
    fg.show(rep)
    out = capsys.readouterr().out
    assert "old says: From X: card a" in out and f"new says: {fg.GAP}" in out
    assert "or the card the face names as found" in out


# ------------------------------------------------------------------------------------------------ read-only
def test_the_trail_the_load_and_the_cache_are_switched_off(monkeypatch):
    for k in ("CONCORDANCE_STIGMERGY", "CONCORDANCE_ALLOCATION", "CONCORDANCE_CORPUS_CACHE"):
        monkeypatch.setenv(k, "1")
    fg.lay_no_trail()
    assert [os.environ[k] for k in ("CONCORDANCE_STIGMERGY", "CONCORDANCE_ALLOCATION", "CONCORDANCE_CORPUS_CACHE")] == ["0"] * 3


def test_they_are_off_before_the_engine_is_imported_and_nothing_that_writes_is_called():
    tree = ast.parse(TOOL.read_text(encoding="utf-8"))
    top = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    assert not [n for n in top if (getattr(n, "module", "") or "").startswith("concordance")
                or any(a.name.startswith("concordance") for a in n.names)], "the engine is imported at the top"
    main = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "main")
    line = {name: min(c.lineno for c in ast.walk(main) if isinstance(c, ast.Call)
                      and isinstance(c.func, ast.Name) and c.func.id == name)
            for name in ("lay_no_trail", "_live")}
    assert line["lay_no_trail"] < line["_live"]
    from_engine = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "concordance":
            from_engine |= {a.name for a in node.names} if node.module == "concordance" else {node.module}
        if isinstance(node, ast.Import):
            from_engine |= {a.name for a in node.names if a.name.split(".")[0] == "concordance"}
    assert from_engine == {"faces", "corpus"}, from_engine
    called = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    assert not called & {"open_want", "add_card", "add_to_default", "close_want", "deposit", "seal", "mint"}


def test_the_search_it_makes_is_the_one_the_engine_makes_with_the_trail_on(monkeypatch):
    """With the trail on the engine's search hands the question to the ranker at the asked limit, cache stood
    down. This tool calls the ranker the same way, so the page it reads is the page a person is served."""
    from concordance import corpus, stigmergy
    seen = []
    keeping = type("Keeping", (), {"_search_cache": {}, "_search_lock": None})()
    monkeypatch.setattr(corpus, "default_corpus", lambda: keeping)
    monkeypatch.setattr(corpus, "_search_impl", lambda *a, **k: seen.append((a, k)) or [])
    monkeypatch.setattr(stigmergy, "enabled", lambda: True)
    _compose_fn, search, _walk, known, how, _tree = fg._live(ROOT / "src")
    assert how == "ranker" and "face_shepherd" in known
    search("is it so", shelves={"law"}, limit=6)
    corpus.search("is it so", limit=6, shelves={"law"})
    assert len(seen) == 2 and seen[0] == seen[1], seen


# ---------------------------------------------------------------------------------------- the box's half
BOX_TEXT = BOX.read_text(encoding="utf-8")
SHIP_TEXT = SHIP.read_text(encoding="utf-8")


def test_the_boxs_half_restarts_nothing_and_writes_only_inside_its_own_directory():
    verbs = set(re.findall(r"systemctl\s+([a-z-]+)", BOX_TEXT))
    assert verbs == {"is-active", "show"}, verbs
    code = [l for l in BOX_TEXT.splitlines() if l.strip() and not l.lstrip().startswith("#")]
    for l in code:
        made = re.match(r"\s*mkdir(?: -p)?\s+(\S+)", l)
        copied = re.match(r"\s*cp(?: -r)?\s+\S+\s+(\S+)$", l)
        for m in (made, copied):
            if m:
                assert m.group(1).startswith('"$B/'), l                  # every copy and directory lands in the bundle
        assert not l.lstrip().startswith("cp ") or copied, l
        assert not re.search(r"\b(rm|mv|tee|install|chmod|chown)\b", l) or "__pycache__" in l, l
        assert not re.search(r'>>?\s*"?\$DEST', l) and not re.search(r"\b(scp|pip|curl|wget|git)\b", l), l
    assert "sudo -n systemd-run" in BOX_TEXT and BOX_TEXT.count("sudo ") == 1      # the one raised call: the unit


def test_each_arm_runs_at_a_fixed_seed_inside_the_hives_limits():
    for piece in ('-E PYTHONHASHSEED="$seed"', "MemoryMax=3G", "MemorySwapMax=0", "Nice=15",
                  '-p EnvironmentFile="$envfile"', '--src "$B/$arm/src"', '-E PYTHONPATH="$B/$arm/src"',
                  "PYTHONDONTWRITEBYTECODE=1"):
        assert piece in BOX_TEXT, piece
    assert "the hive is running" in BOX_TEXT
    # the floor: 3.5 G available, lowered from 4 G on 2026-12-02 by the owner's word; the 3 G cap did not move
    assert '[ "$avail" -ge 3584 ] || refuse' in BOX_TEXT and "-ge 4096" not in BOX_TEXT


def test_no_new_file_names_a_machine():
    for text in (BOX_TEXT, SHIP_TEXT, TOOL.read_text(encoding="utf-8")):
        assert not re.search(r"(\d{1,3}\.){3}\d{1,3}", text)
        assert not re.search(r"/home/|[A-Za-z0-9_.-]+@[A-Za-z0-9-]+\.[a-z]{2,}|id_ed25519|id_rsa", text)


# ------------------------------------------------------------------------------------- the laptop's half
HOST, KEY, DEST = "nobody@standin.invalid", "/standin/no-such-key", "/standin/dest"
STUB = ("#!/bin/sh\n# ssh's stand-in: it records the call and its stdin, never connects, runs nothing, and prints\n"
        "# what the test left for it.\n"
        'us=$(printf \'\\037\'); rec=; for a in "$@"; do rec="$rec$a$us"; done\n'
        'printf \'%s\\n\' "$rec" >> "$STUB_DIR/ssh.log"\n'
        'cat > "$STUB_DIR/ssh.stdin"\n'
        '[ -f "$STUB_DIR/ssh.out" ] && cat "$STUB_DIR/ssh.out"\n'
        'exit "$(cat "$STUB_DIR/ssh.rc" 2>/dev/null || echo 0)"\n')
WRAP = ('case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) STUBS=$(cygpath -u "$STUBS"); STUB_DIR=$(cygpath -u "$STUB_DIR") ;; esac; '
        'export STUB_DIR; PATH="$STUBS:$PATH"; export PATH; exec sh "$0" "$@"')
needs_sh = pytest.mark.skipif(shutil.which("sh") is None or shutil.which("tar") is None, reason="needs sh and tar")
CANDIDATE = "src/concordance/faces.py"


def _ship(tmp_path, *args, out="", rc=0, script=SHIP, env=None, cwd=ROOT):
    stubs = tmp_path / "stubs"
    stubs.mkdir(exist_ok=True)
    (stubs / "ssh").write_text(STUB, encoding="utf-8", newline="\n")
    (stubs / "ssh").chmod(0o755)
    for name in ("ssh.log", "ssh.stdin"):
        (tmp_path / name).unlink(missing_ok=True)
    (tmp_path / "ssh.out").write_text(out, encoding="utf-8", newline="\n")
    (tmp_path / "ssh.rc").write_text(str(rc), encoding="utf-8")
    e = dict(os.environ, STUBS=str(stubs), STUB_DIR=str(tmp_path), COMPARE_PYTHON=sys.executable,
             COMPARE_HOST=HOST, COMPARE_KEY=KEY, COMPARE_DEST=DEST, PYTHONIOENCODING="utf-8")
    e.update(env or {})
    for k in [k for k, v in e.items() if v is None]:
        del e[k]
    run = subprocess.run(["sh", "-c", WRAP, str(script), *args], cwd=str(cwd), env=e, capture_output=True,
                         text=True, encoding="utf-8", errors="replace", timeout=120)
    log = tmp_path / "ssh.log"
    calls = [l.split("\x1f")[:-1] for l in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []
    return run, calls


@needs_sh
@pytest.mark.parametrize("args, why", [
    ((), "at least one candidate"),
    (("tools/village_round.py",), "under src/concordance/"),
    (("src/concordance/../../tools/deploy.sh",), "under src/concordance/"),
    (("src/concordance/web/../../../tools/deploy.sh",), "never a way out"),
    (("src/concordance/no_such_module.py",), "no such file"),
    (("--seeds", "0;id", CANDIDATE), "--seeds is one to four whole numbers"),
    (("--seeds", "0,1,2,3,4", CANDIDATE), "--seeds is one to four whole numbers"),
    (("--asks", "eval/no_such.json", CANDIDATE), "no such questions file"),
    (("--asks", "../outside.json", CANDIDATE), "--asks is a .json file"),
    (("--restart", CANDIDATE), "not a switch this path takes"),
])
def test_everything_else_is_refused_before_any_call(tmp_path, args, why):
    run, calls = _ship(tmp_path, *args)
    assert run.returncode == 2 and why in run.stderr, run.stderr
    assert calls == []


@needs_sh
def test_it_makes_one_call_and_sends_only_what_it_named(tmp_path):
    run, calls = _ship(tmp_path, "--asks", "eval/face_gather_asks.json", "--seeds", "0", CANDIDATE)
    assert len(calls) == 1, run.stderr
    call = calls[0]
    assert HOST in call and call[call.index("-i") + 1] == KEY
    command = call[-1]
    assert command.count("mktemp -d /tmp/") == 1 and "rm -rf" in command and DEST in command
    assert not re.search(r"systemctl|restart|scp|sudo", command)
    with tarfile.open(fileobj=io.BytesIO((tmp_path / "ssh.stdin").read_bytes())) as tar:
        assert sorted(tar.getnames()) == sorted([CANDIDATE, "tools/face_gathers.py", "tools/compare_box.sh",
                                                 "eval/face_gather_asks.json"])
    assert run.returncode == 2 and "no walk came back" in run.stderr       # the stand-in ran nothing


@needs_sh
def test_a_box_that_failed_is_not_compared(tmp_path):
    line = fg.MARK + json.dumps(_arm("old", "0", PAGES))
    run, _calls = _ship(tmp_path, CANDIDATE, out=line + "\n", rc=3)
    assert run.returncode == 2 and "ended with exit 3" in run.stderr and "WHAT EACH FACE GATHERS" not in run.stdout


@needs_sh
def test_the_lines_that_come_back_are_compared(tmp_path):
    after = [("face_a", "one", ["b", "a"]), ("face_a", "two", ["c"]), ("face_b", "one", ["d"])]
    out = "\n".join(["compare_box: 2 file(s) differ", fg.MARK + json.dumps(_arm("old", "0", PAGES)),
                     fg.MARK + json.dumps(_arm("new", "0", after))]) + "\n"
    run, _calls = _ship(tmp_path, CANDIDATE, out=out)
    assert run.returncode == 0, run.stderr
    assert "old against new" in run.stdout and "3 questions, 1 changed" in run.stdout
    assert "compare_box: 2 file(s) differ" in run.stderr              # the box's own words are shown, not swallowed


@needs_sh
def test_the_box_is_read_from_the_one_file_that_names_it(tmp_path):
    repo = tmp_path / "repo"
    for rel in ("tools/compare_ship.sh", "tools/compare_box.sh", "tools/face_gathers.py", "eval/face_routes.json",
                CANDIDATE):
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, repo / rel)
    (repo / "tools" / "deploy.sh").write_text(
        '#!/bin/sh\nHOST="somebody@elsewhere.invalid"\nKEY="$HOME/.ssh/a-key"\nDEST="/srv/engine"\n',
        encoding="utf-8", newline="\n")
    home = tmp_path / "home"
    home.mkdir()
    run, calls = _ship(tmp_path, CANDIDATE, script=repo / "tools" / "compare_ship.sh", cwd=repo,
                       env={"COMPARE_HOST": None, "COMPARE_KEY": None, "COMPARE_DEST": None, "HOME": str(home)})
    assert len(calls) == 1, run.stderr
    call = calls[0]
    assert "somebody@elsewhere.invalid" in call and "/srv/engine" in call[-1]
    assert call[call.index("-i") + 1].replace("\\", "/").endswith("/.ssh/a-key")
    assert "$HOME" not in call[call.index("-i") + 1]
