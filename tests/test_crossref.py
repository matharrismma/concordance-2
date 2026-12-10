"""Arc 2 (the Bible) B3 — cross-references by shared original words + word occurrences.

Proves the Concordance logic (deterministic, ranked by shared Strong's) via an injected in-memory
fixture (no dependency on the 360k-row real DB), the witness-gated endpoints, and the new MCP tools.
Runnable with pytest OR directly.
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
os.environ["CONCORDANCE_DATA_DIR"] = tempfile.mkdtemp(prefix="nh-xref-")

from concordance.strongs import Concordance  # noqa: E402
from concordance.config import EngineConfig  # noqa: E402
from concordance.web.api import dispatch  # noqa: E402
from concordance import mcp  # noqa: E402

WIT = EngineConfig("witness")
SEC = EngineConfig("secular")


def _conc_with_fixture() -> Concordance:
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE concordance (b INTEGER,c INTEGER,v INTEGER,word_pos INTEGER,word TEXT,strongs TEXT)")
    conn.executemany("INSERT INTO concordance VALUES (?,?,?,?,?,?)", [
        (43, 3, 16, 1, "loved", "G26"), (43, 3, 16, 2, "God", "G2316"), (43, 3, 16, 3, "world", "G2889"),
        (43, 3, 17, 1, "God", "G2316"), (43, 3, 17, 2, "world", "G2889"),
        (62, 4, 8, 1, "love", "G26"), (62, 4, 8, 2, "God", "G2316"),
    ])
    conn.commit()
    web = sqlite3.connect(":memory:")
    web.execute("CREATE TABLE t_web (b INTEGER,c INTEGER,v INTEGER,t TEXT)")
    c = Concordance()
    c._conc = conn  # inject — bypass ROOT/real DB for a hermetic, deterministic test
    c._web = web
    return c


def test_verse_strongs_in_word_order():
    assert _conc_with_fixture().verse_strongs(43, 3, 16) == ["G26", "G2316", "G2889"]


def test_word_occurrences_counts_all_verses():
    r = _conc_with_fixture().word_occurrences("G2316")
    assert r["status"] == "ok" and r["tagged"] == len(r["verses"]) == 3


def test_a_hebrew_count_is_the_words_and_a_greek_one_is_only_what_is_tagged():
    """H430 was said to occur 200 times, which was the most the query would read; it occurs 2,600 times. The Greek is
    tagged only where a word stands in its dictionary form, so a count of it is no count of the word."""
    c = _conc_with_fixture()
    c._conc.executemany("INSERT INTO concordance VALUES (?,?,?,?,?,?)", [(1, 1, v, 1, "God", "H430") for v in range(1, 251)])
    hebrew, greek = c.word_occurrences("H430"), c.word_occurrences("G2316")
    assert hebrew["occurrence_count"] == hebrew["tagged"] == 250 and len(hebrew["verses"]) == 200
    assert "occurs 250 times in the Hebrew Old Testament" in hebrew["drift_note"] and "first 200 are listed" in hebrew["drift_note"]
    assert "occurrence_count" not in greek and "may have places that are not listed" in greek["drift_note"]
    c._conc.execute("INSERT INTO concordance VALUES (1,1,1,1,'cover','H5526')")          # one place short of its source
    assert "occurrence_count" not in c.word_occurrences("H5526") and "Job 10:11" in c.word_occurrences("H5526")["drift_note"]
    assert c.word_occurrences("G1")["status"] == "not_found" and "43.5%" in c.word_occurrences("G1")["drift_note"]


def test_a_definition_is_text_whether_or_not_the_word_is_tagged():
    """It was the whole entry where the word had places and a string where it had none, so each page that shows it read one
    of the two and showed nothing, or "[object Object]", for the other."""
    c = _conc_with_fixture()
    both, kjv = {"strongs_def": " to love ", "kjv_def": "(be-)love(-ed)"}, {"kjv_def": "love"}
    for entry, says, renders in ((both, "to love", "(be-)love(-ed)"), (kjv, "love", "love"), (None, "", "")):
        c._lex_entry = lambda _number, entry=entry: entry
        for number in ("G26", "G1"):                   # one with places, one with none
            study = c.word_study(number)
            assert (study["definition"], study["kjv_def"]) == (says, renders)


def test_cross_references_ranks_by_shared_words():
    r = _conc_with_fixture().cross_references("John 3:16")
    assert r["status"] == "ok" and r["source_strongs"] == ["G26", "G2316", "G2889"]
    xr = r["cross_references"]
    assert xr[0]["ref"] == "John 3:17" and xr[0]["shared_count"] == 2   # most shared words first
    assert "1 John 4:8" in [x["ref"] for x in xr]
    assert all(x["ref"] != "John 3:16" for x in xr)                     # source verse excluded


def test_cross_references_bad_ref():
    assert _conc_with_fixture().cross_references("nonsense")["status"] == "not_found"


def test_endpoints_witness_gated():
    # SEEING, not understanding. Matt, 2026-07-31: "seeing them is fine — understanding
    # the deeper meaning comes after the gate" and "we don't need to refuse use, we refuse
    # abuse". The text and its reference apparatus answer on both surfaces now, and so does the exposition.
    assert dispatch("GET", "/cross_refs", {"ref": "John 3:16"}, None, SEC)[0] == 200
    assert dispatch("GET", "/cross_refs", {}, None, WIT)[0] == 400
    st, p = dispatch("GET", "/cross_refs", {"ref": "John 3:16"}, None, WIT)
    assert st == 200 and "status" in p
    assert dispatch("GET", "/word_occurrences", {"strongs": "G26"}, None, SEC)[0] == 200
    assert dispatch("GET", "/word_occurrences", {}, None, WIT)[0] == 400


def test_mcp_lists_and_calls_new_tools():
    def names(cfg):
        r = mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, cfg)
        return {t["name"] for t in r["result"]["tools"]}
    wit = names(WIT)
    # word_occurrences was FOLDED into word_study (2026-10-01): word_study already returns every
    # occurrence, so there is one word tool, not two. The paginated /word_occurrences WEB route stays.
    assert {"read_passage", "cross_references", "word_study", "pronounce"} <= wit
    assert "word_occurrences" not in wit, "folded into word_study; should not be a separate tool"
    sec = names(SEC)
    # 2026-07-31: knowledge is open on BOTH doors — "we don't hide knowledge, we aren't a
    # secret society". This asserted the tool was hidden from the secular surface; it now
    # asserts the parity that replaced it.
    assert "pronounce" in sec and "cross_references" in sec
    r = mcp.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                    "params": {"name": "pronounce", "arguments": {"text": "agape"}}}, SEC)
    payload = json.loads(r["result"]["content"][0]["text"])
    assert payload["respelling"] == "a-ga-pe" and payload["synthesized"] is True


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print(f"  ok  {fn.__name__}")
    print(f"\n{len(fns)} cross-reference B3 tests passed — the dots connect through the original words.")
