"""Check the English/Hebrew verse table (src/concordance/strongs/versification.py) against the data.

Runs where web.db and concordance.db are provisioned (the box). Every English Old Testament verse in the WEB
must map to a Hebrew verse that has tagged words, and every Hebrew verse must map back to an English verse
in the WEB or to a psalm title. Prints what fails and exits 1 if anything does.

    PYTHONPATH=src python tools/check_versification.py
"""
from __future__ import annotations

import sqlite3
import sys

from concordance.strongs.concordance import CONC_DB, WEB_DB, BOOK_NAMES
from concordance.strongs.versification import is_title, to_english, to_hebrew


def main() -> int:
    if not (WEB_DB.exists() and CONC_DB.exists()):
        print(f"not provisioned: {WEB_DB} / {CONC_DB}")
        return 2
    web = sqlite3.connect(f"file:{WEB_DB}?mode=ro", uri=True)
    conc = sqlite3.connect(f"file:{CONC_DB}?mode=ro", uri=True)
    en = {tuple(r) for r in web.execute("SELECT b,c,v FROM t_web WHERE b<40")}
    heb = {tuple(r) for r in conc.execute("SELECT DISTINCT b,c,v FROM concordance WHERE b<40")}
    no_heb = sorted(x for x in en if to_hebrew(*x) not in heb)
    no_en = sorted(x for x in heb if not is_title(*x) and to_english(*x) not in en)

    def name(x):
        return f"{BOOK_NAMES.get(x[0], x[0])} {x[1]}:{x[2]}"
    print(f"English OT verses: {len(en)}; Hebrew OT verses with words: {len(heb)}")
    print(f"English verses with no Hebrew words after mapping: {len(no_heb)}")
    for x in no_heb[:80]:
        print("  EN", name(x), "->", name(to_hebrew(*x)))
    print(f"Hebrew verses with no English verse after mapping: {len(no_en)}")
    for x in no_en[:80]:
        print("  HE", name(x), "->", name(to_english(*x)))
    return 1 if (no_heb or no_en) else 0


if __name__ == "__main__":
    sys.exit(main())
