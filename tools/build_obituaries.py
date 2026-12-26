"""Build data/obituaries.db from the City of Chattanooga's obituary index (a CSV, plain or .gz).

    python tools/build_obituaries.py Chattanooga_Obituaries.csv.gz

Download the CSV from the source page named in concordance/obituaries.py. The new file replaces the old one only when it
is whole, so a running server never reads half an index.
"""
from __future__ import annotations

import csv
import gzip
import re
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from concordance import kin_rules, obituaries  # noqa: E402

WANTED = ("Last_Name", "First_Middle_Name", "Title", "Spouse_Partner", "Date_of_Publication", "Source", "Publication_Info")


def rows(src: Path):
    opener = gzip.open if src.suffix == ".gz" else open
    with opener(src, "rt", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        lacking = [c for c in WANTED if c not in (reader.fieldnames or [])]
        if lacking:
            raise SystemExit(f"{src.name} is not the obituary index: it has no column {', '.join(lacking)}")
        for r in reader:
            key = obituaries.letters(r["Last_Name"])
            if not key:
                continue
            first = r["First_Middle_Name"].strip() + (f" ({r['Title'].strip()})" if r["Title"].strip() else "")
            page = re.search(r"page (.+?)\.?$", r["Publication_Info"])
            yield (key, kin_rules.soundex(key), r["Last_Name"].strip(), first.strip(), r["Spouse_Partner"].strip(),
                   r["Date_of_Publication"].strip(), r["Source"].strip(), page.group(1) if page else "")


def build(src: Path) -> int:
    out = obituaries.path()
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".building")
    tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp)
    try:
        db.execute("CREATE TABLE obituaries (k TEXT, sx TEXT, last TEXT, first TEXT, spouse TEXT, day TEXT, paper TEXT, page TEXT)")
        db.executemany("INSERT INTO obituaries VALUES (?,?,?,?,?,?,?,?)", rows(src))
        db.execute("CREATE INDEX by_name ON obituaries (k, day)")
        db.execute("CREATE INDEX by_sound ON obituaries (sx, day)")
        db.commit()
        n = db.execute("SELECT count(*) FROM obituaries").fetchone()[0]
    finally:
        db.close()
    tmp.replace(out)
    return n


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    print(f"{build(Path(sys.argv[1])):,} entries in {obituaries.path()}")
