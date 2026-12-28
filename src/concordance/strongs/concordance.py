"""
triangulation/concordance.py — Strong's Concordance

The concordance maps Strong's number → every verse where that word appears.
This is the full-corpus word study tool — the mechanism that prevents drift
by constraining interpretation to the word's actual range of use across all
of scripture, not just a single cited verse.

Two layers:
  1. English word index  — built from WEB text (available now)
  2. Strong's concordance — built from morphhb / MorphGNT (run after git clone)

Usage:
    from triangulation.concordance import Concordance
    c = Concordance()

    # Find every WEB verse containing a word
    c.english_search("lovingkindness")

    # After running build_concordance.py:
    c.strongs_verses("G142")    # every NT verse using airo
    c.strongs_verses("H2617")   # every OT verse using chesed

    # Full word study
    c.word_study("G26")         # agape — definition + all verses

CLI:
    python -m triangulation.concordance --word G26
    python -m triangulation.concordance --english lovingkindness
    python -m triangulation.concordance --study H430
"""

from __future__ import annotations

import json
import re
import sqlite3
import argparse
from pathlib import Path
from typing import Optional
import os

from .versification import is_title, to_english, to_hebrew

# Data root: env override, else <repo>/data/strongs (data is gitignored; tools/migrate_strongs.py).
ROOT = Path(os.environ.get("CONCORDANCE_STRONGS_DIR")
            or (Path(__file__).resolve().parents[3] / "data" / "strongs"))

WEB_DB       = ROOT / "web" / "web.db"
STRONGS_H    = ROOT / "original" / "lexicon" / "strongs_hebrew.json"
STRONGS_G    = ROOT / "original" / "lexicon" / "strongs_greek.json"
CONC_DB      = ROOT / "web" / "concordance.db"   # built by build_concordance.py

BOOK_NAMES = {
    1:"Genesis",2:"Exodus",3:"Leviticus",4:"Numbers",5:"Deuteronomy",
    6:"Joshua",7:"Judges",8:"Ruth",9:"1 Samuel",10:"2 Samuel",
    11:"1 Kings",12:"2 Kings",13:"1 Chronicles",14:"2 Chronicles",
    15:"Ezra",16:"Nehemiah",17:"Esther",18:"Job",19:"Psalms",
    20:"Proverbs",21:"Ecclesiastes",22:"Song of Solomon",23:"Isaiah",
    24:"Jeremiah",25:"Lamentations",26:"Ezekiel",27:"Daniel",
    28:"Hosea",29:"Joel",30:"Amos",31:"Obadiah",32:"Jonah",
    33:"Micah",34:"Nahum",35:"Habakkuk",36:"Zephaniah",37:"Haggai",
    38:"Zechariah",39:"Malachi",
    40:"Matthew",41:"Mark",42:"Luke",43:"John",44:"Acts",
    45:"Romans",46:"1 Corinthians",47:"2 Corinthians",48:"Galatians",
    49:"Ephesians",50:"Philippians",51:"Colossians",
    52:"1 Thessalonians",53:"2 Thessalonians",54:"1 Timothy",
    55:"2 Timothy",56:"Titus",57:"Philemon",58:"Hebrews",
    59:"James",60:"1 Peter",61:"2 Peter",
    62:"1 John",63:"2 John",64:"3 John",65:"Jude",66:"Revelation",
}

# Reverse lookup (normalized book name -> number) + a reference parser, for cross-references.
_NAME_TO_NUM = {re.sub(r"[^a-z0-9]", "", n.lower()): b for b, n in BOOK_NAMES.items()}
_CROSSREF_RE = re.compile(r"^\s*([1-3]?\s*[A-Za-z. ]+?)\s+(\d+):(\d+)\s*$")


# Whether the places listed for a number are all of them, so that a count of them is the word's. The Hebrew is tagged word
# for word: the 5,977 words of 306,785 left without a number are bare prefixes (to him, in it), which have none, and the
# list agrees with its source on 8,639 of 8,640 numbers (recounted 2026-12-10). The Greek is tagged only where a word
# stands in its dictionary form, 59,845 of 137,554 words (2026-10-04, docs/archive/OPERATIONS_LOG.md).
_COUNTED_IN = "the Hebrew Old Testament (the Westminster Leningrad Codex, as Open Scriptures tags it)"
_GREEK_IN_PART = ("the Greek New Testament is tagged here only where a word stands in its dictionary form, 43.5% of its "
                  "words, so this word may have places that are not listed")
_ONE_MISSING = {"H5526": "Job 10:11 has this word too, and was left out when the list was built"}


def _what_is_missing(number: str) -> str:
    """Why the places listed for a number may not be all of them, or "" where they are."""
    return _GREEK_IN_PART if number.startswith("G") else _ONE_MISSING.get(number, "")


def _definition(entry: Optional[dict]) -> dict:
    """A lexicon entry's definition as text, and the words the King James renders it by: one shape, whatever else is held."""
    entry = entry or {}
    strongs, kjv = ((entry.get(k) or "").strip() for k in ("strongs_def", "kjv_def"))
    return {"definition": strongs or kjv, "kjv_def": kjv}


class Concordance:
    """
    Strong's Concordance — word → all verses.

    The core anti-drift tool. A word's meaning is not determined by one verse
    in isolation — it is constrained by every verse where that word appears.
    """

    def __init__(self):
        self._web: Optional[sqlite3.Connection] = None
        self._conc: Optional[sqlite3.Connection] = None
        self._h: Optional[dict] = None
        self._g: Optional[dict] = None

    def _get_web(self):
        if self._web is None and WEB_DB.exists():
            # check_same_thread=False: this Concordance is cached and read from
            # whatever worker thread the MCP server dispatches on. Read-only, so safe.
            self._web = sqlite3.connect(str(WEB_DB), check_same_thread=False)
        return self._web

    def _get_conc(self):
        if self._conc is None and CONC_DB.exists():
            self._conc = sqlite3.connect(str(CONC_DB), check_same_thread=False)
        return self._conc

    def _get_lex(self, prefix: str) -> Optional[dict]:
        if prefix == "H":
            if self._h is None and STRONGS_H.exists():
                with open(STRONGS_H, encoding="utf-8") as f:
                    self._h = json.load(f)
            return self._h
        if self._g is None and STRONGS_G.exists():
            with open(STRONGS_G, encoding="utf-8") as f:
                self._g = json.load(f)
        return self._g

    def _lex_entry(self, strongs_num: str) -> Optional[dict]:
        prefix = strongs_num[0].upper()
        key = strongs_num[1:].lstrip("0") or "0"
        lex = self._get_lex(prefix)
        if lex is None:
            return None
        for pad in (key, key.zfill(4), key.zfill(5)):
            entry = lex.get(prefix + pad)
            if entry:
                return entry
        return None

    def _row_to_ref(self, b: int, c: int, v: int, t: str) -> dict:
        return {
            "ref": f"{BOOK_NAMES.get(b, str(b))} {c}:{v}",
            "book_num": b,
            "chapter": c,
            "verse": v,
            "text": t,
        }

    # ------------------------------------------------------------------
    # English word search (WEB full-text, available immediately)
    # ------------------------------------------------------------------

    def english_search(self, word: str, whole_word: bool = True, limit: int = 50) -> dict:
        """
        Find all WEB verses containing an English word or phrase.

        whole_word=True uses word-boundary matching (slower but precise).
        """
        db = self._get_web()
        if db is None:
            return {"status": "source_missing", "detail": "Run fetch_sources.py first"}

        if whole_word:
            rows = db.execute(
                "SELECT b,c,v,t FROM t_web WHERE ' '||lower(t)||' ' LIKE ?  LIMIT ?",
                (f"% {word.lower()} %", limit)
            ).fetchall()
        else:
            rows = db.execute(
                "SELECT b,c,v,t FROM t_web WHERE lower(t) LIKE ? LIMIT ?",
                (f"%{word.lower()}%", limit)
            ).fetchall()

        return {
            "query": word,
            "count": len(rows),
            "results": [self._row_to_ref(b, c, v, t) for b, c, v, t in rows],
            "layer": "WEB English",
            "note": "For original-language word studies, use strongs_verses() after running build_concordance.py",
        }

    # ------------------------------------------------------------------
    # Strong's concordance (requires concordance.db from build_concordance.py)
    # ------------------------------------------------------------------

    def strongs_verses(self, strongs_num: str, limit: int = 200) -> dict:
        """
        The places this Strong's word is tagged, the first `limit` of them, and how many there are. `occurrence_count`
        is given only where the whole text is tagged, so the count is the word's (_COUNTED_IN); `tagged` always is.

        Requires build_concordance.py to have been run after cloning
        morphhb (Hebrew) and MorphGNT (Greek) into original/hebrew and original/greek.
        """
        strongs_num = strongs_num.strip().upper()
        conc = self._get_conc()

        if conc is None:
            # Concordance DB not built yet — explain what to do
            entry = self._lex_entry(strongs_num)
            return {
                "strongs": strongs_num,
                "status": "concordance_not_built",
                **_definition(entry),
                "detail": (
                    "The Strong's concordance (word → verses) requires the "
                    "morphologically-tagged original language texts. "
                    "Run these two commands to clone them, then run build_concordance.py:\n"
                    "  git clone https://github.com/openscriptures/morphhb "
                    "lw/00_source/original/hebrew\n"
                    "  git clone https://github.com/morphgnt/sblgnt "
                    "lw/00_source/original/greek\n"
                    "  cd lw/00_source && python build_concordance.py"
                ),
            }

        rows = conc.execute(
            "SELECT b, c, v, word_pos, word FROM concordance WHERE strongs=? ORDER BY b,c,v LIMIT ?",
            (strongs_num, limit)
        ).fetchall()

        missing = _what_is_missing(strongs_num)
        if not rows:
            return {"strongs": strongs_num, "status": "not_found", "tagged": 0,
                    **({"drift_note": f"No place is listed for {strongs_num}: {missing}."} if missing else {})}
        tagged = conc.execute("SELECT COUNT(*) FROM concordance WHERE strongs=?", (strongs_num,)).fetchone()[0]

        web = self._get_web()
        from ..verifiers.scripture import whole_words     # lazy: scripture imports this package
        results = []
        for b, c, v, pos, word in rows:
            word = whole_words(b, c, v, [{"word_pos": pos, "word": word}])[0]["word"]
            verse_text = self._web_text(web, b, c, v)
            results.append({
                "ref": self._en_ref(b, c, v),
                "word_position": pos,
                "original_word": word,
                "web_text": verse_text,
            })

        entry = self._lex_entry(strongs_num)
        return {
            "strongs": strongs_num,
            **_definition(entry),
            "tagged": tagged,
            **({} if missing else {"occurrence_count": tagged, "counted_in": _COUNTED_IN}),
            "verses": results,
            "status": "ok",
            "drift_note": (
                (f"Places listed for this word ({strongs_num}): {tagged}; {missing}. " if missing else
                 f"This word ({strongs_num}) occurs {tagged} time{'' if tagged == 1 else 's'} in {_COUNTED_IN}"
                 + (f"; the first {len(results)} are listed. " if tagged > len(results) else ". "))
                + "Any interpretation must be consistent with how the word is used everywhere, not just in one verse."
            ),
        }

    # ------------------------------------------------------------------
    # Full word study — definition + all verses
    # ------------------------------------------------------------------

    def word_study(self, strongs_num: str) -> dict:
        """
        Word study: definition, the places the word is tagged, and how whole that list is.

        This is the primary anti-drift tool. Run this before accepting
        any interpretation of a verse that hinges on a specific word.
        """
        strongs_num = strongs_num.strip().upper()
        entry = self._lex_entry(strongs_num)

        translit = entry.get("translit", entry.get("xlit", "")) if entry else ""
        result = {
            "strongs": strongs_num,
            "word": entry.get("lemma", entry.get("word", "")) if entry else "",
            "transliteration": translit,
            # The live path returned no pronunciation at all (the tapped-word reader was left mute).
            # This lexicon carries no separate Greek pron field — the transliteration IS the phonetic
            # guide — so use the native pron when present (Hebrew), else fall back to the translit.
            # B2 upgrades this into a clearly-labeled respelling + IPA guide.
            "pronunciation": (entry.get("pron", entry.get("pronunciation", "")) or translit) if entry else "",
            **_definition(entry),
            "derivation": entry.get("derivation", "") if entry else "",
        }

        if entry is None:
            result["status"] = "not_in_lexicon"
            return result

        # Add verse occurrences
        conc_result = self.strongs_verses(strongs_num)
        result.update(conc_result)
        result["study_complete"] = "occurrence_count" in conc_result

        return result

    # ------------------------------------------------------------------
    # Cross-references — the dots, connected (by shared original words)
    # ------------------------------------------------------------------

    def _ref_to_bcv(self, ref: str):
        """A typed (English-numbered) reference as the (b, c, v) concordance.db holds, which is the
        Hebrew numbering in the Old Testament (see versification). The book goes through the one
        book resolver (xrefs._resolve_book), so 'Psalm' and 'Psalms', 'Ps', 'Jn' all resolve: this
        parser alone refused 'Psalm 19:1' until 2026-12-19."""
        m = _CROSSREF_RE.match(ref or "")
        if not m:
            return None
        from .. import xrefs as _xrefs
        b = _xrefs._resolve_book(m.group(1))
        if not b:
            return None
        return to_hebrew(b, int(m.group(2)), int(m.group(3)))

    @staticmethod
    def _en_ref(b: int, c: int, v: int) -> str:
        """A concordance.db (b, c, v) as a reader's reference: English numbering, a psalm title named."""
        if is_title(b, c, v):
            return f"{BOOK_NAMES.get(b, b)} {c} (title)"
        eb, ec, ev = to_english(b, c, v)
        return f"{BOOK_NAMES.get(eb, eb)} {ec}:{ev}"

    def _web_text(self, web, b: int, c: int, v: int) -> str:
        """The English text of a concordance.db (Hebrew-numbered) verse; '' for a psalm title."""
        if not web or is_title(b, c, v):
            return ""
        eb, ec, ev = to_english(b, c, v)
        row = web.execute("SELECT t FROM t_web WHERE b=? AND c=? AND v=?", (eb, ec, ev)).fetchone()
        return row[0] if row else ""

    def verse_strongs(self, b: int, c: int, v: int) -> list:
        """The Strong's numbers tagged in a verse, in word order."""
        conc = self._get_conc()
        if conc is None:
            return []
        rows = conc.execute(
            "SELECT strongs FROM concordance WHERE b=? AND c=? AND v=? ORDER BY word_pos",
            (b, c, v)).fetchall()
        return [r[0] for r in rows if r[0]]

    def word_occurrences(self, strongs_num: str, limit: int = 200) -> dict:
        """Every verse where a Strong's word occurs (the concordance) — alias of strongs_verses."""
        return self.strongs_verses(strongs_num, limit=limit)

    def verse_words(self, b: int, c: int, v: int) -> list:
        """The TAGGED original words of a verse, in order: [{word_pos, word, strongs}].
        This is what makes a word tappable in the reader — the original word, not the gloss.

        Not the whole verse. concordance.db holds only words that carry a Strong's number (Greek
        43.5% of the SBLGNT's words, Hebrew 98.1% of the WLC's — measured 2026-10-04 against the full
        word tables). word_pos is a GREEK word's line index in its book file (cumulative across the
        book) and a HEBREW word's 0-based position within the verse. verifiers.scripture.original_words
        places these inside the verse's full word list and reports the coverage; use it where a
        reader could mistake the tagged words for the verse."""
        conc = self._get_conc()
        if conc is None:
            return []
        rows = conc.execute(
            "SELECT word_pos, word, strongs FROM concordance WHERE b=? AND c=? AND v=? ORDER BY word_pos",
            (b, c, v)).fetchall()
        return [{"word_pos": p, "word": w, "strongs": s} for (p, w, s) in rows]

    def cross_references(self, ref: str, limit: int = 20, per_word_cap: int = 500) -> dict:
        """Verses connected to a verse by SHARED original words (Strong's) — the dots, connected.
        Deterministic and FOUND (never generated): ranks other verses by how many of this verse's
        original words they share. Requires concordance.db; degrades gracefully without it."""
        conc = self._get_conc()
        if conc is None:
            return {"ref": ref, "status": "concordance_not_built", "cross_references": [],
                    "detail": "the Strong's concordance (concordance.db) is not built"}
        bcv = self._ref_to_bcv(ref)
        if not bcv:
            return {"ref": ref, "status": "not_found", "cross_references": [],
                    "detail": "could not parse/resolve reference"}
        b, c, v = bcv
        source = self.verse_strongs(b, c, v)
        if not source:
            return {"ref": self._en_ref(b, c, v), "status": "no_words",
                    "cross_references": [], "detail": "no tagged original words for this verse"}
        uniq = list(dict.fromkeys(source))  # unique, in word order
        shared: dict = {}
        for s in uniq:
            for (bb, cc, vv) in conc.execute(
                    "SELECT b,c,v FROM concordance WHERE strongs=? LIMIT ?", (s, per_word_cap)).fetchall():
                if (bb, cc, vv) == (b, c, v) or is_title(bb, cc, vv):
                    continue                          # a psalm title is not a verse beside this one
                shared.setdefault((bb, cc, vv), set()).add(s)
        web = self._get_web()
        ranked = sorted(shared.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:max(1, int(limit))]
        out = []
        for (bb, cc, vv), sset in ranked:
            out.append({"ref": self._en_ref(bb, cc, vv), "shared_count": len(sset),
                        "shared_strongs": sorted(sset), "web_text": self._web_text(web, bb, cc, vv)})
        return {"ref": self._en_ref(b, c, v), "status": "ok", "source_strongs": uniq,
                "count": len(out), "cross_references": out}

    def ready(self) -> dict:
        return {
            "web_sqlite": WEB_DB.exists(),
            "concordance_db": CONC_DB.exists(),
            "strongs_hebrew": STRONGS_H.exists(),
            "strongs_greek": STRONGS_G.exists(),
        }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Strong's Concordance — word → all verses")
    parser.add_argument("--word", help="Strong's number, e.g. G26 or H430")
    parser.add_argument("--english", help="English word to search in WEB text")
    parser.add_argument("--study", help="Full word study (definition + all verses)")
    parser.add_argument("--status", action="store_true")
    args = parser.parse_args()

    c = Concordance()

    if args.status:
        print(json.dumps(c.ready(), indent=2))
    elif args.word:
        print(json.dumps(c.strongs_verses(args.word), indent=2, ensure_ascii=False))
    elif args.english:
        print(json.dumps(c.english_search(args.english), indent=2, ensure_ascii=False))
    elif args.study:
        print(json.dumps(c.word_study(args.study), indent=2, ensure_ascii=False))
    else:
        parser.print_help()
        print("\nExamples:")
        print("  python -m triangulation.concordance --english lovingkindness")
        print("  python -m triangulation.concordance --word G26      # agape")
        print("  python -m triangulation.concordance --word H2617    # chesed")
        print("  python -m triangulation.concordance --study G142    # airo — lift/take away")
        print("  python -m triangulation.concordance --status")


if __name__ == "__main__":
    main()
