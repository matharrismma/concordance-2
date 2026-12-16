#!/usr/bin/env python3
"""Seed one of Matt's books as a statement bank + vocabulary + reading flow (src/concordance/novel.py).

    python tools/seed_novel.py apokalypsis "<folder of ep01_*.txt ... ep12_*.txt>"           # writes data/novels/apokalypsis/
    python tools/seed_novel.py apokalypsis "<folder>" --check                                # parse and count, write nothing
    python tools/seed_novel.py apokalypsis "<folder>" --public                               # anyone may read and hear it

Without --public the book answers the operator alone (the Helm token): every statement served is the book published.

The folder holds the episode scripts prepared for his voice (one .txt per episode). The output is his unpublished
writing: it stays on the box under data/novels/ (gitignored) and is never committed. Run it where the scripts are.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from concordance import novel  # noqa: E402


def main(argv) -> int:
    args = [a for a in argv if a not in ("--check", "--public")]
    if len(args) != 2:
        print(__doc__)
        return 2
    book_id, folder = args[0].strip().lower(), Path(args[1])
    files = sorted(folder.glob("*.txt"))
    if not files:
        print("no .txt episode scripts in", folder)
        return 2
    episodes = []
    for f in files:
        try:
            episodes.append(novel.parse_script(f.read_text(encoding="utf-8")))
        except ValueError as e:
            print(f"  skipped {f.name}: {e}")
    built = novel.build(book_id, episodes, by="M.R. Harris", public="--public" in argv)
    meta = built["book"]
    print(f"{meta['title']}: {len(meta['episodes'])} episodes, {len(meta['chapters'])} chapters, "
          f"{meta['statements']} statements, {meta['words']} words ({meta['distinct_words']} distinct), "
          f"{'public' if meta['public'] else 'private to the operator'}")
    if "--check" in argv:
        return 0
    out = Path(os.environ.get("CONCORDANCE_DATA_DIR", "").strip() or str(ROOT / "data")) / "novels" / book_id
    novel.write(out, built)
    print("wrote", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
