"""The Listen button on the Bible reader: a map from every chapter of the 66 to its place in one recording.

The recording's files each hold a run of chapters, so a wrong second would open the wrong chapter without any error.
What can be held here is the map's shape: every chapter present, in order, inside its file, and long enough to be read.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAP = json.loads((ROOT / "site" / "bible-audio.json").read_text(encoding="utf-8"))

CHAPTERS = {
    "Genesis": 50, "Exodus": 40, "Leviticus": 27, "Numbers": 36, "Deuteronomy": 34, "Joshua": 24, "Judges": 21,
    "Ruth": 4, "1 Samuel": 31, "2 Samuel": 24, "1 Kings": 22, "2 Kings": 25, "1 Chronicles": 29, "2 Chronicles": 36,
    "Ezra": 10, "Nehemiah": 13, "Esther": 10, "Job": 42, "Psalms": 150, "Proverbs": 31, "Ecclesiastes": 12,
    "Song of Solomon": 8, "Isaiah": 66, "Jeremiah": 52, "Lamentations": 5, "Ezekiel": 48, "Daniel": 12, "Hosea": 14,
    "Joel": 3, "Amos": 9, "Obadiah": 1, "Jonah": 4, "Micah": 7, "Nahum": 3, "Habakkuk": 3, "Zephaniah": 3, "Haggai": 2,
    "Zechariah": 14, "Malachi": 4, "Matthew": 28, "Mark": 16, "Luke": 24, "John": 21, "Acts": 28, "Romans": 16,
    "1 Corinthians": 16, "2 Corinthians": 13, "Galatians": 6, "Ephesians": 6, "Philippians": 4, "Colossians": 4,
    "1 Thessalonians": 5, "2 Thessalonians": 3, "1 Timothy": 6, "2 Timothy": 4, "Titus": 3, "Philemon": 1,
    "Hebrews": 13, "James": 5, "1 Peter": 5, "2 Peter": 3, "1 John": 5, "2 John": 1, "3 John": 1, "Jude": 1,
    "Revelation": 22,
}


def test_every_chapter_of_the_66_has_its_place():
    assert {b: len(rows) for b, rows in MAP["books"].items()} == CHAPTERS
    assert sum(CHAPTERS.values()) == 1189


def test_chapters_run_forward_and_never_overlap():
    last_track, last_end = 0, 0.0
    for book, n in CHAPTERS.items():
        for ch, (track, start, end) in enumerate(MAP["books"][book], 1):
            where = f"{book} {ch}"
            assert 1 <= track <= 124 and track in (last_track, last_track + 1), where
            assert end - start >= 10, where                       # Psalm 117 is two verses, and still over ten seconds
            assert start >= (last_end if track == last_track else 0), where
            last_track, last_end = track, end
    assert last_track == 124


def test_the_reader_names_the_recording_and_asks_before_it_reaches_out():
    page = (ROOT / "site" / "bible.html").read_text(encoding="utf-8")
    js = (ROOT / "site" / "bible-audio.js").read_text(encoding="utf-8")
    assert '<script src="/bible-audio.js"></script>' in page and "NHBibleAudio.attach(" in page
    assert "Ron Altman" in js and "LibriVox" in js and "public domain" in js and "Plays from archive.org" in js
    assert MAP["base"].startswith("https://archive.org/download/") and MAP["source"].startswith("https://librivox.org/")
    # the player is made inside open(), which only the button's click calls
    assert len(re.findall(r"new Audio\(", js)) == 1 and js.count("open();") == 1
