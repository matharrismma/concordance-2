#!/usr/bin/env python3
"""Feed one source into the statement bank (src/concordance/bank.py), written to data/bank/<id>/ on this node.

    python tools/seed_bank.py bible [bible_en.jsonl]                        # the WEB, public domain: seeded public
    python tools/seed_bank.py script <id> "<folder of episode .txt>" [--public] [--by NAME]
    python tools/seed_bank.py text <id> <file.txt> [--title T] [--by NAME] [--public]
    ... add --check to parse and count without writing

A source is private to the operator (the Helm token) unless seeded --public: a door that serves every statement
publishes the text. data/bank/ is gitignored; a source's text never enters this public repository.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from concordance import bank  # noqa: E402

DATA = Path(os.environ.get("CONCORDANCE_DATA_DIR", "").strip() or str(ROOT / "data"))


def _opt(argv, name: str, default: str = "") -> str:
    return argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else default


def main(argv) -> int:
    flags = {"--check", "--public"}
    pos = [a for i, a in enumerate(argv) if a not in flags and not a.startswith("--")
           and not (i and argv[i - 1] in ("--title", "--by"))]
    if not pos or pos[0] not in ("bible", "script", "text"):
        print(__doc__)
        return 2
    kind, public = pos[0], "--public" in argv
    if kind == "bible":
        path = Path(pos[1]) if len(pos) > 1 else DATA / "bible_en.jsonl"
        rows = (json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip())
        sid, built = "web", bank.build("web", bank.feed_bible(rows), kind="bible", public=True,
                                       license="public domain")
    elif len(pos) < 3:
        print(__doc__)
        return 2
    elif kind == "script":
        sid, folder = pos[1].lower(), Path(pos[2])
        texts = [f.read_text(encoding="utf-8") for f in sorted(folder.glob("*.txt"))]
        built = bank.build(sid, bank.feed_script(texts), by=_opt(argv, "--by"), kind="script", public=public)
    else:
        sid, f = pos[1].lower(), Path(pos[2])
        built = bank.build(sid, bank.feed_text(f.read_text(encoding="utf-8"), _opt(argv, "--title", f.stem)),
                           by=_opt(argv, "--by"), kind="text", public=public)
    m = built["source"]
    print(f"{m['title']}: {len(m['sections'])} sections, {m['statements']} statements, {m['words']} words "
          f"({m['distinct_words']} distinct), {'public' if m['public'] else 'private to the operator'}")
    if "--check" in argv:
        return 0
    out = DATA / "bank" / sid
    bank.write(out, built)
    print("wrote", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
