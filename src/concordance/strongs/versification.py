"""English <-> Hebrew verse numbers for the Old Testament.

The tagged original words (concordance.db) come from the Westminster Leningrad Codex, which numbers
verses the Hebrew way. The English text (t_web, the WEB) and every reference a person types number
them the English way. In most of the Old Testament the two agree. Where they do not, the same number
names two different verses:

- A psalm's title is verse 1 in Hebrew (verses 1-2 in Psalms 51, 52, 54, 60) and has no number in
  English (the house shows it as verse 0). So Hebrew Psalm 19:1 is the title "For the choir director.
  A psalm by David." and English Psalm 19:1 is "The heavens declare the glory of God" (Hebrew 19:2).
- About thirty chapter edges sit elsewhere: English Malachi 4:1-6 is Hebrew 3:19-24, English Joel 3
  is Hebrew Joel 4, and so on.

Found 2026-12-19: original_words("Psalms 19:1") returned the title's three words and cross_references
ranked verses by the title's words, so it answered with twenty other psalm titles. Malachi 4:1 had no
words at all. Every lookup between the two numberings goes through this module.

The table is the standard English/Masoretic alignment. tools/check_versification.py checks it
against both databases where they are provisioned: every English Old Testament verse must land on a
Hebrew verse that has words, and every Hebrew verse on an English verse or a psalm title.
The New Testament (SBLGNT and the WEB) is left as it is.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

_OPEN = 999  # "to the end of the chapter"

# Psalms whose Hebrew title takes verse 1 (and verses 1-2 for the second set).
_TITLE_ONE = (3, 4, 5, 6, 7, 8, 9, 12, 18, 19, 20, 21, 22, 30, 31, 34, 36, 38, 39, 40, 41, 42, 44,
              45, 46, 47, 48, 49, 53, 55, 56, 57, 58, 59, 61, 62, 63, 64, 65, 67, 68, 69, 70, 75,
              76, 77, 80, 81, 83, 84, 85, 88, 89, 92, 102, 108, 140, 142)
_TITLE_TWO = (51, 52, 54, 60)

# (book, en_chapter, en_first, en_last, heb_chapter, heb_first): English en_first..en_last is
# Hebrew heb_first.. in heb_chapter, verse for verse. Anything not listed is numbered the same.
_SEGMENTS: List[Tuple[int, int, int, int, int, int]] = [
    (1, 31, 55, 55, 32, 1), (1, 32, 1, _OPEN, 32, 2),                        # Genesis
    (2, 8, 1, 4, 7, 26), (2, 8, 5, _OPEN, 8, 1),                             # Exodus
    (2, 22, 1, 1, 21, 37), (2, 22, 2, _OPEN, 22, 1),
    (3, 6, 1, 7, 5, 20), (3, 6, 8, _OPEN, 6, 1),                             # Leviticus
    (4, 16, 36, 50, 17, 1), (4, 17, 1, _OPEN, 17, 16),                       # Numbers
    (4, 29, 40, 40, 30, 1), (4, 30, 1, _OPEN, 30, 2),
    (5, 12, 32, 32, 13, 1), (5, 13, 1, _OPEN, 13, 2),                        # Deuteronomy
    (5, 22, 30, 30, 23, 1), (5, 23, 1, _OPEN, 23, 2),
    (5, 29, 1, 1, 28, 69), (5, 29, 2, _OPEN, 29, 1),
    (9, 21, 1, _OPEN, 21, 2), (9, 23, 29, 29, 24, 1), (9, 24, 1, _OPEN, 24, 2),   # 1 Samuel
    (10, 18, 33, 33, 19, 1), (10, 19, 1, _OPEN, 19, 2),                      # 2 Samuel
    (11, 4, 21, 34, 5, 1), (11, 5, 1, _OPEN, 5, 15),                         # 1 Kings
    (11, 22, 44, _OPEN, 22, 45),
    (12, 11, 21, 21, 12, 1), (12, 12, 1, _OPEN, 12, 2),                      # 2 Kings
    (13, 6, 1, 15, 5, 27), (13, 6, 16, _OPEN, 6, 1),                         # 1 Chronicles
    (13, 12, 5, _OPEN, 12, 6),                                               # English 12:4 is Hebrew 12:4-5
    (14, 2, 1, 1, 1, 18), (14, 2, 2, _OPEN, 2, 1),                           # 2 Chronicles
    (14, 14, 1, 1, 13, 23), (14, 14, 2, _OPEN, 14, 1),
    (16, 4, 1, 6, 3, 33), (16, 4, 7, _OPEN, 4, 1),                           # Nehemiah
    (16, 7, 72, 72, 7, 72), (16, 7, 73, 73, 7, 72),                          # Hebrew 7:72 holds English 7:72-73
    (16, 9, 38, 38, 10, 1), (16, 10, 1, _OPEN, 10, 2),
    (18, 41, 1, 8, 40, 25), (18, 41, 9, _OPEN, 41, 1),                       # Job
    (19, 13, 1, 4, 13, 2), (19, 13, 5, 5, 13, 6), (19, 13, 6, 6, 13, 6),     # Psalm 13: 5-6 are one verse
    (21, 5, 1, 1, 4, 17), (21, 5, 2, _OPEN, 5, 1),                           # Ecclesiastes
    (22, 6, 13, 13, 7, 1), (22, 7, 1, _OPEN, 7, 2),                          # Song of Solomon
    (23, 9, 1, 1, 8, 23), (23, 9, 2, _OPEN, 9, 1),                           # Isaiah
    (23, 64, 1, 1, 63, 19), (23, 64, 2, _OPEN, 64, 1),
    (24, 9, 1, 1, 8, 23), (24, 9, 2, _OPEN, 9, 1),                           # Jeremiah
    (26, 20, 45, 49, 21, 1), (26, 21, 1, _OPEN, 21, 6),                      # Ezekiel
    (27, 4, 1, 3, 3, 31), (27, 4, 4, _OPEN, 4, 1),                           # Daniel
    (27, 5, 31, 31, 6, 1), (27, 6, 1, _OPEN, 6, 2),
    (28, 1, 10, 11, 2, 1), (28, 2, 1, _OPEN, 2, 3),                          # Hosea
    (28, 11, 12, 12, 12, 1), (28, 12, 1, _OPEN, 12, 2),
    (28, 13, 16, 16, 14, 1), (28, 14, 1, _OPEN, 14, 2),
    (29, 2, 28, 32, 3, 1), (29, 3, 1, _OPEN, 4, 1),                          # Joel
    (32, 1, 17, 17, 2, 1), (32, 2, 1, _OPEN, 2, 2),                          # Jonah
    (33, 5, 1, 1, 4, 14), (33, 5, 2, _OPEN, 5, 1),                           # Micah
    (34, 1, 15, 15, 2, 1), (34, 2, 1, _OPEN, 2, 2),                          # Nahum
    (38, 1, 18, 21, 2, 1), (38, 2, 1, _OPEN, 2, 5),                          # Zechariah
    (39, 4, 1, _OPEN, 3, 19),                                                # Malachi
]
_SEGMENTS += [(19, p, 1, _OPEN, p, 2) for p in _TITLE_ONE]
_SEGMENTS += [(19, p, 1, _OPEN, p, 3) for p in _TITLE_TWO]

_BY_EN: Dict[Tuple[int, int], List[Tuple[int, int, int, int]]] = {}
_BY_HEB: Dict[Tuple[int, int], List[Tuple[int, int, int, int]]] = {}
for _b, _ec, _ef, _el, _hc, _hf in _SEGMENTS:
    _BY_EN.setdefault((_b, _ec), []).append((_ef, _el, _hc, _hf))
    _BY_HEB.setdefault((_b, _hc), []).append((_hf, _hf + (_el - _ef), _ec, _ef))
# Hebrew verses that are the first part of an English verse in the next chapter.
_HEB_ONLY = {(4, 25, 19): (4, 26, 1)}
_TITLE_VERSES = {p: 1 for p in _TITLE_ONE + (13,)} | {p: 2 for p in _TITLE_TWO}


def to_hebrew(b: int, c: int, v: int) -> Tuple[int, int, int]:
    """An English (b, c, v) as the Hebrew text numbers it. New Testament and unlisted verses unchanged.
    Verse 0 of a titled psalm (the house's number for the title) is its first Hebrew verse."""
    if b == 19 and v == 0 and c in _TITLE_VERSES:
        return b, c, 1
    for first, last, hc, hf in _BY_EN.get((b, c), ()):
        if first <= v <= last:
            return b, hc, hf + (v - first)
    return b, c, v


def to_english(b: int, c: int, v: int) -> Tuple[int, int, int]:
    """A Hebrew (b, c, v) as the English text numbers it. A psalm title comes back as verse 0."""
    if b == 19 and c in _TITLE_VERSES and v <= _TITLE_VERSES[c]:
        return b, c, 0
    if (b, c, v) in _HEB_ONLY:
        return _HEB_ONLY[(b, c, v)]
    for first, last, ec, ef in _BY_HEB.get((b, c), ()):
        if first <= v <= last:
            return b, ec, ef + (v - first)
    return b, c, v


def is_title(b: int, c: int, v: int) -> bool:
    """True when a Hebrew (b, c, v) is a psalm title rather than a verse of the psalm."""
    return b == 19 and c in _TITLE_VERSES and 1 <= v <= _TITLE_VERSES[c]


def describe(b: int, c: int, v: int) -> Optional[str]:
    """How an English verse is numbered in the Hebrew text, when that differs; else None."""
    hb, hc, hv = to_hebrew(b, c, v)
    if (hc, hv) == (c, v):
        return None
    return f"{hc}:{hv} in the Hebrew numbering"
