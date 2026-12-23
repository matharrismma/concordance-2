"""THE DESK'S REVIEW (2026-12-08). An outside review of the desk that became the narrowhighway.com home found that a
person could be told "not sealed" beside a public receipt the engine had just minted, that a page could not ask
without minting one, that two booleans the engine defaults to true were left undeclared (so a form that sends what
it shows sent false), and that the test pinning ask's new links never ran on a clean checkout. These are the
engine's halves of those fixes, pinned where CI runs them: nothing here needs the provisioned library.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from concordance import ask  # noqa: E402
from concordance.config import EngineConfig  # noqa: E402
from concordance.mcp import server  # noqa: E402
from concordance.web.api import home_for  # noqa: E402

CFG = EngineConfig()
SITE = ROOT / "site"


def _call(name: str, arguments: dict) -> dict:
    r = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                       "params": {"name": name, "arguments": arguments}}, CFG, {})
    return json.loads(r["result"]["content"][0]["text"])


def _listing() -> list:
    r = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}, CFG, {})
    return r["result"]["tools"]


# ── ask keeps a receipt only when asked to, and names the one it keeps ─────────────────────────────────────────

def test_ask_declares_its_seal_and_its_default():
    ask_tool = next(t for t in _listing() if t["name"] == "ask")
    seal = ask_tool["inputSchema"]["properties"]["seal"]
    assert seal["type"] == "boolean" and seal["default"] is True


def test_ask_with_seal_false_answers_the_same_and_mints_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    for text, verdict in (("Is 17 prime?", "HOLDS"), ("2+2=5", "BROKEN")):
        sealed = _call("ask", {"text": text})
        bare = _call("ask", {"text": text, "seal": False})
        assert sealed["verify"]["verdict"] == bare["verify"]["verdict"] == verdict, text
        assert isinstance(sealed["verify"].get("seal"), dict) and sealed["verify"]["seal"].get("content_hash"), text
        assert "seal" not in bare["verify"], text


def test_a_computed_answer_says_whether_it_kept_a_receipt(tmp_path, monkeypatch):
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    sealed = ask.respond("what is 8 times 7", CFG, gate_open=True)
    bare = ask.respond("what is 8 times 7", CFG, gate_open=True, seal=False)
    assert sealed.get("kind") == bare.get("kind") == "compute"
    assert sealed["verify"].get("seal") and "sealed" in sealed["note"]
    assert "seal" not in bare["verify"] and "No receipt was kept" in bare["note"]


def test_a_checked_answer_names_the_receipt_it_minted(tmp_path, monkeypatch):
    """The narrowing of a prose claim was sealed and its address dropped: the answer said "with its receipt" over
    `audit.seal: null`. Sealed, the receipt is named; unsealed, neither the seal nor the words claim one."""
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    sealed = _call("ask", {"text": "15% of 62,400 is 9,360"})
    bare = _call("ask", {"text": "15% of 62,400 is 9,360", "seal": False})
    assert sealed.get("kind") == bare.get("kind") == "checked"
    seal = sealed["audit"].get("seal")
    assert isinstance(seal, dict) and re.fullmatch(r"[0-9a-f]{64}", seal["content_hash"]), sealed["audit"]
    assert seal["cite_url"].endswith("/s/" + seal["content_hash"])
    assert "with its receipt" in sealed["message"]
    assert bare["audit"].get("seal") is None and "receipt" not in bare["message"]


# ── a boolean the engine defaults to true says so ─────────────────────────────────────────────────────────────

def test_every_boolean_a_handler_defaults_to_true_declares_it():
    """A page draws each tool's form from its schema and sends what it shows. playbook_signable.affirms and
    kernel_gate.wait_satisfied were read as `args.get(name, True)` but declared no default, so an untouched form
    sent false: a witness against the entry, a decision sent to quarantine. Every such name, wherever a tool
    declares it as a boolean, now carries its default."""
    src = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "src" / "concordance" / "mcp" / "tools").glob("*.py"))
    true_by_default = set(re.findall(r'args\.get\("([a-z_]+)", True\)', src))
    assert {"seal", "affirms", "wait_satisfied"} <= true_by_default
    missing = []
    for tool in _listing():
        for name, prop in ((tool.get("inputSchema") or {}).get("properties") or {}).items():
            if name in true_by_default and prop.get("type") == "boolean" and prop.get("default") is not True:
                missing.append(f"{tool['name']}.{name}")
    assert not missing, missing


# ── the home is a setting; the desk stays where ask's links point ─────────────────────────────────────────────

def test_the_desk_home_is_a_setting_and_the_desk_stays(monkeypatch):
    monkeypatch.delenv("NH_DESK_HOME", raising=False)
    assert home_for("secular", SITE, "/") == "/desk.html"
    for off in ("0", "false", "off", "no", " OFF "):
        monkeypatch.setenv("NH_DESK_HOME", off)
        assert home_for("secular", SITE, "/") == "/verifier.html", off
        assert home_for("witness", SITE, "/") == "/sky.html"
    assert (SITE / "desk.html").is_file()          # what ask's links open is still served


# ── ask's pointers, pinned where CI runs ──────────────────────────────────────────────────────────────────────

def test_ask_points_to_the_desks_doors_without_the_library():
    """test_understanding pins this too, but that whole file is skipped where data/cards.jsonl is absent, which
    is every clean checkout, CI's included. A question nothing verified answers points to the desk's doors."""
    d = ask.respond("is xqzptn wibbleforp glorptastic", CFG, gate_open=True)
    refs = [r.get("ref") for r in (d.get("resources") or [])]
    assert "/desk.html#find" in refs and "/desk.html#check" in refs, refs
    assert not {"/corpus.html", "/check.html"} & set(refs)


# ── the desk's own rules, read from its source (behaviour was walked in a browser against a local engine) ─────

DESK = (SITE / "desk.html").read_text(encoding="utf-8")


def test_every_tool_the_desk_runs_goes_through_one_gate():
    """A next step once called a `preserve` tool (want_open) at a click, because only the generated form checked
    what a tool does. Every call now goes through run(), which asks first for anything that is not read/derive."""
    calls = re.findall(r"(?<!function )\bcall\((\"?[a-z_]+\"?)", DESK)
    assert sorted(calls) == ['"identity_fingerprint"', "tool"], calls      # run()'s own call, and the key's fingerprint
    assert "function run(tool, args, opt)" in DESK and "confirmRun(tool, a, eff, opt)" in DESK
    assert 'if (args && args.seal === true) return "seal";' in DESK            # a seal is a write wherever it is asked
    assert "if (takesSeal(tool) && !(\"seal\" in a)) a.seal = false;" in DESK  # and is never asked for by default


def test_the_desk_says_what_leaves_the_page_and_filters_it_first():
    assert '<script src="/redact.js"></script>' in DESK
    assert "Personal details are held on your side" not in DESK
    assert "names are not\n      caught" in DESK or "names are not caught" in DESK
    assert 'run("ask", {text: safe.clean, seal: false}' in DESK
    assert (SITE / "redact.js").is_file()


def test_the_desk_opens_its_doors_in_place_and_parses_every_link():
    assert 'window.addEventListener("hashchange"' in DESK
    assert "new URL(raw, location.href)" in DESK
    assert r"/^(\/|https:)/" not in DESK and r"/^(\/|https:|tel:|sms:)/" not in DESK   # no prefix tests on a link


def test_the_desk_draws_the_word_study_ask_finds():
    """Asked for "G26", ask answers with the study inside it and the desk drew only the next step."""
    page = (SITE / "desk.html").read_text(encoding="utf-8")
    assert "obj(b.word_study) || b" in page and "strongs_def" not in page
    for p in ("bible.html", "index.html"):
        assert "w.tagged" in (SITE / p).read_text(encoding="utf-8") and "strongs_def" not in (SITE / p).read_text(encoding="utf-8")


def test_a_failed_catalog_is_not_kept():
    assert "CATALOG.catch(function () { CATALOG = null; });" in DESK
    assert '"the engine listed no tools"' in DESK                              # an error is never an empty catalog


# ── the .com desk asks the full set, not the eight-tool engine at narrowhighway.com/mcp ───────────────────────────

def test_com_desk_asks_the_full_mcp():
    """2026-12-20 outside review: narrowhighway.com/mcp is the eight-tool engine, so the desk's own example answered
    "unknown tool: ask". On .com every MCP call goes to api.narrowhighway.com; no call is left same-origin."""
    page = (SITE / "desk.html").read_text(encoding="utf-8")
    assert 'narrowhighway\\.com$/.test(location.hostname) ? "https://api.narrowhighway.com"' in page
    assert not re.search(r'fetch\(ENGINE \+ (\(path \|\| )?"/mcp"', page)
    assert page.count('fetch(MCP + ') == 2


def test_every_agent_page_names_the_same_endpoints():
    """One table of public MCP addresses (capabilities.ENDPOINTS), said the same way wherever an agent or a person
    reads it, so a listing never pairs the eight-tool address with the whole house's copy."""
    from concordance.capabilities import ENDPOINTS, statement
    assert statement()["endpoints"] == ENDPOINTS
    light, full, scripture = ("https://narrowhighway.com/mcp", "https://api.narrowhighway.com/mcp",
                              "https://narrowhighway.org/mcp/witness")
    assert {light, full, scripture} <= set(ENDPOINTS)
    for name in ("llms.txt", "connect.html", ".well-known/mcp.json"):
        text = (SITE / name).read_text(encoding="utf-8")
        for url in (light, full, scripture):
            assert url in text, (name, url)
    door = (ROOT / "docs" / "DOOR.md").read_text(encoding="utf-8")
    assert "| Remote URL | `https://api.narrowhighway.com/mcp` |" in door
    assert json.loads((SITE / ".well-known" / "mcp.json").read_text(encoding="utf-8"))["remotes"][0]["url"] == full
