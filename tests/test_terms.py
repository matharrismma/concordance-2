"""The locked terms (docs/TERMS.md): a retired name may not spread.

Counts each retired phrase in what people read (site pages and scripts, and the source that builds
replies and tool descriptions) and compares with tests/fixtures/terms_baseline.json. A count may fall, never
rise, and a file that had none may not gain one. After a rename sweep, lower the baseline with
    python tests/test_terms.py --write
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASELINE = ROOT / "tests" / "fixtures" / "terms_baseline.json"
RETIRED = {
    "the keeping": "Library (the public cards) or Keep (a person's own)",
    "community plane": "Fellowship",
    "keep.html": "Helm",
    "the house engine": "Engine",
    "steward budget": "budget (Steward is the person who reviews the queue)",
}
GLOBS = ("site/**/*.html", "site/**/*.js", "src/**/*.py")


def counts():
    found = {}
    for g in GLOBS:
        for path in sorted(ROOT.glob(g)):
            text = path.read_text(encoding="utf-8", errors="ignore").lower()
            for phrase in RETIRED:
                n = len(re.findall(re.escape(phrase), text))
                if n:
                    found.setdefault(phrase, {})[path.relative_to(ROOT).as_posix()] = n
    return found


def test_retired_terms_do_not_spread():
    base = json.loads(BASELINE.read_text(encoding="utf-8"))
    grown = []
    for phrase, files in counts().items():
        for f, n in files.items():
            was = base.get(phrase, {}).get(f, 0)
            if n > was:
                grown.append(f"{f}: '{phrase}' {was} -> {n}; say {RETIRED[phrase]}")
    assert not grown, "retired terms spread (docs/TERMS.md):\n" + "\n".join(grown)


def test_glossary_names_every_retired_phrase():
    terms = (ROOT / "docs" / "TERMS.md").read_text(encoding="utf-8").lower()
    for phrase in RETIRED:
        assert phrase in terms, phrase


if __name__ == "__main__" and "--write" in sys.argv:
    BASELINE.write_text(json.dumps(counts(), indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print("wrote", BASELINE)
