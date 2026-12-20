#!/usr/bin/env python3
"""Voice the next chapters of the owner's novels with whatever ElevenLabs characters are left this cycle
(src/concordance/serial.py), full cast where tools/serial_cast has written a script, then refresh site/serial/index.json for /serial.html.

    python tools/serial_render.py              # spend this cycle's credits, down to the reserve
    python tools/serial_render.py --dry-run    # read the books and print what is left to voice; calls nothing
    python tools/serial_render.py --budget N   # spend at most N characters this run
    python tools/serial_render.py --reserve N  # leave N characters unspent (default 300)

Runs daily from deploy/nh-serial.timer, so credits are used soon after each monthly reset. A piece already voiced
is never paid for again; a stopped run resumes where it stopped.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from concordance import serial  # noqa: E402

DATA = Path(os.environ.get("CONCORDANCE_DATA_DIR", "").strip() or str(ROOT / "data"))
SITE = ROOT / "site"


def _opt(argv, name: str):
    return int(argv[argv.index(name) + 1]) if name in argv and argv.index(name) + 1 < len(argv) else None


def main(argv) -> int:
    if "-h" in argv or "--help" in argv:
        print(__doc__)
        return 0
    dry = "--dry-run" in argv
    made = serial.build_scripts(SITE, DATA)        # free: the cast scripts for any book that has none yet
    if made:
        print("cast scripts written:", ", ".join(made))
    if dry:
        for b in serial.plan(SITE, DATA):
            total = sum(len(p) for c in b["chapters"] for p in c["pieces"])
            done = sum(len(p) for c in b["chapters"] for p, d in zip(c["pieces"], c["done"]) if d)
            print(json.dumps({"book": b["slug"], "narrator": b["narrator"], "full_cast": b["full_cast"],
                              "episodes": len(b["chapters"]),
                              "characters": total, "voiced": done}))
        return 0
    reserve = _opt(argv, "--reserve")
    budget = _opt(argv, "--budget")
    if budget is None:
        budget = serial.remaining()
        if budget is None:
            print("could not read the ElevenLabs account; nothing spent")
            return 1
    else:
        left = serial.remaining()
        budget = min(budget, left) if left is not None else budget
    serial.run(SITE, DATA, budget=budget, reserve=serial.RESERVE if reserve is None else reserve)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
