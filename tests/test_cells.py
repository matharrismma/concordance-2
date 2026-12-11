"""A check runs in a process of its own (concordance_core/cells.py, whose tests hold how). Here is what is this engine's:
the server turns that on before it does anything else, a check that needs the library still reaches it though only the
front process holds it, and the front never loads the algebra library the cells hold."""
from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from concordance import corpus, derivation as D  # noqa: E402
from concordance.web import api  # noqa: E402
from concordance_core import cells  # noqa: E402
from concordance_core.verifiers import wordcraft  # noqa: E402


def _card(shelf, prefix, word, body):
    return f"{prefix}{word}", {"id": f"{prefix}{word}", "shelf": shelf, "title": word, "body": f"{word}: {body}"}


SHELF_CARDS = dict(
    [_card("pronunciation", "card_src_pron_", word, f"pronounced (ARPABET) {sound}. From the CMU Pronouncing Dictionary.")
     for word, sound in {"cat": "K AE1 T", "hat": "HH AE1 T", "knight": "N AY1 T", "night": "N AY1 T",
                         "begin": "B IH0 G IH1 N", "play": "P L EY1"}.items()]
    + [_card("etymology", "card_src_etym_", "salary", "etymology [L. salarium salt money, fr. sal salt.] From Webster 1913.")])
# Each check that asks the library, by its function's name, with a claim the cards above confirm.
SHELF_READS = {
    "verify_syllables": {"word": "begin", "claimed_syllables": 2},
    "verify_morphology": {"word": "player", "claimed_root": "play", "claimed_suffix": "er"},
    "verify_rhyme": {"word_a": "cat", "word_b": "hat", "claimed_rhyme": True},
    "verify_homophone": {"word_a": "knight", "word_b": "night", "claimed_homophone": True},
    "verify_stress": {"word": "begin", "claimed_stress_syllable": 2},
    "verify_silent_letter": {"word": "knight", "letter": "k", "claimed_silent": True},
    "verify_vowel_sound": {"word": "play", "claimed_vowel_sound": "long a"},
    "verify_edge_sound": {"word": "cat", "claimed_edge_sound": "k", "position": "first"},
    "verify_origin": {"word": "salary", "claimed_language": "latin"},
}


def _asks_the_library() -> set:
    """Every verify_ function of the core's wordcraft that reaches the library, by the calls in its own source."""
    tree = ast.parse(Path(wordcraft.__file__).read_text(encoding="utf-8"))
    calls = {f.name: {n.id if isinstance(n, ast.Name) else n.attr for n in ast.walk(f) if isinstance(n, (ast.Name, ast.Attribute))}
             for f in tree.body if isinstance(f, ast.FunctionDef)}
    reaching = {"current"}
    while more := {name for name, called in calls.items() if called & reaching} - reaching:
        reaching |= more
    return {name for name in reaching if name.startswith("verify_")}


def _read(name: str) -> dict:
    out = D.verify_derivation([{"id": "w", "domain": "wordcraft", "spec": {"WORD_VERIFY": SHELF_READS[name]}}])
    return {"verdict": out["verdict"], "status": out["trail"][0]["status"], "detail": out["trail"][0]["detail"]}


@pytest.fixture
def one_cell():
    yield lambda: cells.enable(1, preload=("concordance_core.cells", "concordance_core.verifiers.wordcraft"))
    cells.disable()


def test_every_check_that_asks_the_library_reads_the_same_with_cells_on(one_cell, corpus_left_as_found):
    assert _asks_the_library() == set(SHELF_READS), "a check asks the library: give it a claim here"
    corpus._DEFAULT = corpus.Corpus(dict(SHELF_CARDS))
    here = {name: _read(name) for name in SHELF_READS}
    assert {name: out["verdict"] for name, out in here.items()} == dict.fromkeys(SHELF_READS, "HOLDS"), here
    pool = one_cell()
    assert {name: _read(name) for name in SHELF_READS} == here
    assert pool.status()["started"] == 1


def test_a_library_not_loaded_yet_is_our_failure_and_loads_nothing(one_cell, corpus_left_as_found):
    """Never "no such word": the word may well be held. And the 18 s load never starts inside a check."""
    corpus._DEFAULT = None
    here = _read("verify_rhyme")
    one_cell()
    assert _read("verify_rhyme") == here
    assert here["verdict"] == "SYSTEM_ERROR" and "not loaded" in here["detail"]
    assert corpus._DEFAULT is None


def test_the_server_turns_cells_on_first_and_importing_does_not(monkeypatch):
    assert cells.active() is None
    order = []

    class Server:
        def serve_forever(self):
            order.append("serve")

        def shutdown(self):
            pass

    monkeypatch.setattr(api, "use_cells", lambda: order.append("cells"))
    monkeypatch.setattr(api, "build_server", lambda *_a, **_k: order.append("build") or Server())
    api.serve("127.0.0.1", 0, "secular")
    assert order == ["cells", "build", "serve"]
    order.clear()
    api.serve_many("127.0.0.1", [(0, "witness"), (0, "secular")])
    assert order[:3] == ["cells", "build", "build"] and order.count("cells") == 1


FRONT = """
import json, sys
from concordance.config import EngineConfig
from concordance.derivation import use_cells, warm
from concordance.web import api
if __name__ == "__main__":
    use_cells()
    warm()
    body = {"mode": "equality", "params": {"expr_a": "(x+1)**2", "expr_b": "x**2+2*x+1"}}
    out = api.dispatch("POST", "/verify", {"seal": "0"}, body, EngineConfig("secular"))[1]
    print(json.dumps([out["verdict"], "sympy" in sys.modules]))
"""


def test_the_front_answers_and_never_loads_sympy(tmp_path):
    (tmp_path / "front.py").write_text(FRONT, encoding="utf-8")      # a file, since a spawned cell imports the main module
    env = {**os.environ, "CONCORDANCE_DATA_DIR": str(tmp_path), "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}
    run = subprocess.run([sys.executable, str(tmp_path / "front.py")], env=env, capture_output=True, encoding="utf-8",
                         errors="replace", timeout=300)
    assert run.returncode == 0, run.stderr[-4000:]
    assert json.loads(run.stdout.strip().splitlines()[-1]) == ["HOLDS", False]


def test_the_wire_gate_has_a_shelf_read_and_a_strongs_read_that_mint_no_seal():
    import live_assay
    probes = {row["id"]: row for row in live_assay.load_probes(ROOT / "eval" / "live_probes.jsonl")}
    for name, domain in (("verify.shelf.rhyme.holds", "wordcraft"), ("verify.strongs.word.holds", "linguistics")):
        row = probes[name]
        assert row["path"] == "/verify" and row["query"] == {"seal": "0"}
        assert row["body"]["steps"][0]["domain"] == domain and not row.get("known_miss")
        assert {"at": "verdict", "eq": "HOLDS"} in row["expect"] and {"at": "seal", "absent": True} in row["expect"]
