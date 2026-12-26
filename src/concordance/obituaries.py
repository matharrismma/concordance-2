"""The obituary index: who was in the Chattanooga papers, 1873 to 2024, by name and date.

An obituary is often the one record that lists a whole family, so the family tree page looks here first. This is the
public library's own index, released by the City of Chattanooga as open data: a name, a husband or wife, a date, a paper
and a page. It points to the notice; it is not the notice, and kin_rules never takes an index entry as proof alone.

tools/build_obituaries.py makes data/obituaries.db from the city's CSV. With no file there, a search says so.
Stdlib only. Read-only.
"""
from __future__ import annotations

import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any, Dict

from . import kin_rules

SOURCE = {"name": "Chattanooga Public Library obituary index, City of Chattanooga open data",
          "url": "https://data.chattanooga.gov/datasets/c39d009d151c479ab70671c5ddfe890f/about"}
MOST = 200


def path() -> Path:
    return Path(os.environ.get("CONCORDANCE_DATA_DIR", "").strip() or "data") / "obituaries.db"


def letters(s: str) -> str:
    return re.sub("[^A-Z]", "", str(s).upper())


def search(last: str, first: str = "", y1: int = 0, y2: int = 9999, near: bool = False) -> Dict[str, Any]:
    """People with this last name (or, with `near`, one that sounds like it) whose notice ran in these years. Every word of
    `first` must be in the first names or the husband's or wife's."""
    p = path()
    if not p.is_file():
        return {"available": False, "count": 0, "rows": [], "source": SOURCE}
    key = letters(last)
    where, args = ("sx = ?", [kin_rules.soundex(key)]) if near else ("k = ?", [key])
    where += " AND day >= ? AND day < ?"
    args += [f"{y1:04d}", f"{y2 + 1:04d}"]
    for w in str(first).upper().split()[:6]:
        where += " AND instr(upper(first || ' ' || spouse), ?) > 0"
        args.append(w)
    with closing(sqlite3.connect(f"{p.resolve().as_uri()}?mode=ro", uri=True)) as db:
        n = db.execute(f"SELECT count(*) FROM obituaries WHERE {where}", args).fetchone()[0]
        rows = db.execute(f"SELECT last, first, spouse, day, paper, page FROM obituaries WHERE {where} "
                          f"ORDER BY last, first, day LIMIT {MOST}", args).fetchall()
    cols = ("last", "first", "spouse", "date", "paper", "page")
    return {"available": True, "count": n, "rows": [dict(zip(cols, r)) for r in rows], "source": SOURCE}
