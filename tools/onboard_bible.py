#!/usr/bin/env python3
"""THE ONBOARD BIBLE, from the command line (src/concordance/onboard.py does the work).

    python tools/onboard_bible.py build D:\\concordance-source\\engwebp\\engwebp_usfm.zip   # refuses any other bytes
    python tools/onboard_bible.py check                 # the referee's structural rules; exit 1 if anything is wrong
    python tools/onboard_bible.py word love             # every place the word is printed, the Words in Red first
    python tools/onboard_bible.py rule sabbath          # the first rule: where the chain first uses the word
    python tools/onboard_bible.py verse JHN 3 16        # one verse, each word with its address
    python tools/onboard_bible.py at JHN.3.16.2         # the word at one address
    python tools/onboard_bible.py tagged G26            # the source's machine tags for a Strong's number (unreviewed)

Every command but `build` only reads. `--db PATH` names another index (default data/onboard/web_words.db, under
CONCORDANCE_DATA_DIR when that is set). `--json` prints the whole answer as JSON; `--limit N` bounds the rows shown.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass

from concordance import onboard  # noqa: E402


def default_db() -> Path:
    base = os.environ.get("CONCORDANCE_DATA_DIR", "").strip()
    return (Path(base) if base else ROOT / "data") / "onboard" / "web_words.db"


def _show_tiers(ans: dict) -> None:
    for t in ans["tiers"]:
        label = "Words in Red" if t["tier"] == "words_in_red" else "Rest of Scripture"
        extra = f" in {t['verses']} verses" if "verses" in t else ""
        print(f"{label}: {t['count']}{extra}")
        if t.get("english"):
            print("  printed as: " + ", ".join(f"{k} {v}" for k, v in t["english"].items()))
        for w in t["words"]:
            tags = (" [" + " ".join(w["strongs"]) + "]") if w["strongs"] else ""
            print(f"  {w['address']:<16} {w['word']}{tags}")
        if t["count"] > t["shown"]:
            print(f"  ... {t['count'] - t['shown']} more")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="The onboard Bible: one pinned edition, every word numbered.")
    ap.add_argument("--db", type=Path, default=None)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--limit", type=int, default=20)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build").add_argument("zip", type=Path)
    sub.add_parser("check")
    sub.add_parser("word").add_argument("word")
    sub.add_parser("rule").add_argument("word")
    v = sub.add_parser("verse")
    v.add_argument("book")
    v.add_argument("chapter", type=int)
    v.add_argument("verse", type=int)
    sub.add_parser("at").add_argument("address")
    sub.add_parser("tagged").add_argument("strongs")
    a = ap.parse_args(argv)
    db = a.db or default_db()

    try:
        if a.cmd == "build":
            meta = onboard.build(a.zip, db)
            print(json.dumps(meta, indent=2) if a.json else
                  f"built {db}: {meta['books']} books, {meta['verses']} verses, {meta['words']} words; "
                  f"Words in Red {meta['red_words']} words in {meta['red_verses']} verses; "
                  f"{meta['tagged_words']} words carry a machine tag")
            return 0
        with onboard.Onboard(db) as ob:
            if a.cmd == "check":
                wrong = ob.check()
                ed = ob.edition()
                if a.json:
                    print(json.dumps({"ok": not wrong, "wrong": wrong, "edition": ed}, indent=2))
                elif wrong:
                    print("ONBOARD BIBLE WRONG:")
                    for w in wrong:
                        print("  " + w)
                else:
                    print(f"ONBOARD BIBLE OK: {ed['name']}, sha256 {ed['sha256'][:12]}; {ed['books']} books, "
                          f"{ed['verses']} verses, {ed['words']} words, every verse numbered 1..k")
                return 1 if wrong else 0
            if a.cmd == "word":
                ans = ob.occurrences(a.word, limit=a.limit)
            elif a.cmd == "rule":
                ans = ob.first_rule(a.word)
            elif a.cmd == "verse":
                ans = {"words": ob.verse(a.book, a.chapter, a.verse)}
            elif a.cmd == "at":
                ans = {"word": ob.at(a.address)}
            else:
                ans = ob.tagged(a.strongs, limit=a.limit)
            if a.json:
                print(json.dumps(ans, indent=2, ensure_ascii=False))
            elif a.cmd in ("word", "tagged"):
                if a.cmd == "tagged":
                    print(f"{ans['strongs']}: {ans['total']} tags. Alignment: {ans['alignment']}; "
                          "a count of tags, not of the word.")
                else:
                    print(f"\"{ans['word']}\": printed {ans['total']} times")
                _show_tiers(ans)
            elif a.cmd == "rule":
                where = {"words_in_red": "the Words in Red", "rest_of_scripture": "the rest of Scripture",
                         None: "nowhere in this source"}[ans["stands_on"]]
                print(f"\"{ans['word']}\" first stands on: {where} "
                      f"(Words in Red {ans['words_in_red']}, rest of Scripture {ans['rest_of_scripture']}). "
                      "This reads the use of the word, not a ruling on a topic.")
            elif a.cmd == "verse":
                for w in ans["words"]:
                    tags = (" [" + " ".join(w["strongs"]) + "]") if w["strongs"] else ""
                    print(f"  {w['address']:<16} {'red ' if w['red'] else '    '}{w['word']}{tags}")
                if not ans["words"]:
                    print("no such verse in this source")
            else:
                print(json.dumps(ans["word"], ensure_ascii=False) if ans["word"] else "no word at that address")
            return 0
    except (onboard.SourceRefused, FileNotFoundError, ValueError) as e:
        print(f"onboard_bible: refused: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
