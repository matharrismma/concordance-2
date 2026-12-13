"""THE ONBOARD BIBLE: one pinned edition, every word numbered, the Words in Red first.

The owner, 2026-12-12: "We need an onboard copy of the Bible with a word numbering tool to allow our language
to be built from a source." And: "First rule is Words in Red. The words of Jesus are primary. Everything else
is below that; if he doesn't speak on a topic we go down the chain."

What this is
  * ONE SOURCE, PINNED BY ITS BYTES. The World English Bible, Updated edition, American spelling (eBible.org's
    `engwebp_usfm.zip`, public domain). `build` reads the zip only when its sha256 is the pinned one, reads it in
    memory, never extracts it, and never edits a word of it.
  * EVERY WORD HAS AN ADDRESS: BOOK.chapter.verse.n, where n counts the words of that verse from 1 in the order
    the source prints them (JHN.3.16.2 is "God"). Footnotes, cross references, headings and book introductions
    are not Scripture text and are not numbered. A Psalm's title is numbered as verse 0 of its chapter.
  * THE WORDS IN RED are the source's own `\\wj` spans (the words of Jesus). Each word carries the flag.
  * THE FIRST RULE as a read: `first_rule(word)` says the highest place in the chain where the source uses the
    word, the Words in Red first and then the rest of Scripture. It reports USE OF A WORD. Whether Jesus spoke
    on a TOPIC is a judgment this module does not make: a topic can be spoken of without the word, and a word
    can be used without the topic. The chain below Scripture (the apostles' writings outside it, the Didache,
    the fathers, the owner's writing) is not in this source and is not read here.

What it is not
  * NOT A CHECKED WORD-TO-NUMBER LINK. The source's `strong=` tags are a machine alignment and many are wrong
    (Genesis 1:1 tags "God" with H8064, the number for "heavens"; John 3:16 leaves "loved" with no tag). They
    are kept exactly as the source gives them and every read of them says `alignment: machine, unreviewed`.
    A count by Strong's number is therefore a count of TAGS, not of the word.
  * NOT the text shown to people. User-facing Scripture still comes from `read_passage`.

Standard library only. The built index (sqlite) is derived data: it lives under data/onboard/ and is not
committed; anyone can rebuild it from the pinned zip and get the same rows.
"""
from __future__ import annotations

import hashlib
import io
import re
import sqlite3
import zipfile
from pathlib import Path
from types import MappingProxyType
from typing import Any, Dict, Iterator, List, NamedTuple, Optional, Tuple

# The pinned source. A zip with any other hash is refused.
EDITION = MappingProxyType({
    "id": "engwebp",
    "name": "World English Bible (WEB), Updated edition, American spelling",
    "file": "engwebp_usfm.zip",
    "sha256": "97241a139e4ef0f0e8e544b28eb56e2cf2f3ccfdb7f40856851eb333e5065c1a",
    "from": "https://ebible.org/Scriptures/engwebp_usfm.zip",
    "license": "public domain",
})
# What the pinned zip holds, measured from it. `check` refuses an index that says otherwise.
# The zip has 31,103 verse markers. Five hold a footnote and no text in this edition (Luke 17:36, Acts 8:37,
# Acts 15:34, Acts 24:7, Romans 16:25), so 31,098 verses hold words.
EXPECTED = MappingProxyType({"books": 66, "chapters": 1189, "verses": 31098, "red_spans": 2290})

SCHEMA = 1
ALIGNMENT = "machine, unreviewed"
DEFAULT_DB = Path("data") / "onboard" / "web_words.db"

BOOKS: Tuple[str, ...] = (
    "GEN", "EXO", "LEV", "NUM", "DEU", "JOS", "JDG", "RUT", "1SA", "2SA", "1KI", "2KI", "1CH", "2CH", "EZR", "NEH",
    "EST", "JOB", "PSA", "PRO", "ECC", "SNG", "ISA", "JER", "LAM", "EZK", "DAN", "HOS", "JOL", "AMO", "OBA", "JON",
    "MIC", "NAM", "HAB", "ZEP", "HAG", "ZEC", "MAL",
    "MAT", "MRK", "LUK", "JHN", "ACT", "ROM", "1CO", "2CO", "GAL", "EPH", "PHP", "COL", "1TH", "2TH", "1TI", "2TI",
    "TIT", "PHM", "HEB", "JAS", "1PE", "2PE", "1JN", "2JN", "3JN", "JUD", "REV",
)
_BOOK_NO = {b: i + 1 for i, b in enumerate(BOOKS)}

# A whole line under one of these markers is not Scripture text (identification, titles, headings, speaker labels,
# introductions). Anything else before the first chapter of a book is dropped too.
_SKIP_LINE = frozenset({"id", "ide", "h", "toc1", "toc2", "toc3", "mt1", "mt2", "mt3", "ms1", "cl", "sp",
                        "ip", "is1", "ili", "rem", "s1", "s2", "r"})
_NOTE = re.compile(r"\\f .*?\\f\*|\\x .*?\\x\*", re.S)
# A marker, with the one space that follows an opening marker (so "didn\u2019\\+w t|..\\+w*" stays one word);
# an attribute block; or text.
_TOKEN = re.compile(r"\\(\+?)([a-z]+\d*)(?:(\*)| )?|\|([^\\]*)|([^\\|]+)", re.S)
_WORD = re.compile(r"[^\W\d_]+(?:['\u2019][^\W\d_]+)*")
_STRONG = re.compile(r'strong="([^"]*)"')
_NUM = re.compile(r"^[GH]\d{1,5}$")


class Word(NamedTuple):
    book: str
    chapter: int
    verse: int
    n: int
    word: str
    strongs: Tuple[str, ...]
    red: bool

    @property
    def address(self) -> str:
        return f"{self.book}.{self.chapter}.{self.verse}.{self.n}"


class SourceRefused(ValueError):
    """The zip is not the pinned edition, or does not hold what the pinned edition holds."""


def normalize(word: str) -> str:
    """The form a word is looked up by: lower case, a curly apostrophe read as a straight one."""
    return word.replace("\u2019", "'").casefold()


def parse_book(text: str) -> Iterator[Word]:
    """Every Scripture word of one USFM book, in order, numbered within its verse.

    Raises SourceRefused on a book id outside the 66, a verse number that is not a whole number, or an unbalanced
    Words in Red span. A word split across two tagged pieces (didn'|t) is one word carrying both pieces' numbers.
    """
    text = text.lstrip("\ufeff")
    m = re.match(r"\\id (\w+)", text)
    if not m or m.group(1) not in _BOOK_NO:
        raise SourceRefused(f"not one of the 66 books: {text[:20]!r}")
    book = m.group(1)
    text = _NOTE.sub("", text)

    chapter = 0
    verse = 0
    n = 0
    red = False
    # the plain text of the verse so far, with a parallel list saying, per character, its Strong's tags and red flag
    chars: List[str] = []
    tags: List[Tuple[str, ...]] = []
    reds: List[bool] = []
    out: List[Word] = []

    def flush() -> None:
        nonlocal n
        if chapter:
            plain = "".join(chars)
            for wm in _WORD.finditer(plain):
                seen: List[str] = []
                for i in range(wm.start(), wm.end()):
                    for s in tags[i]:
                        if s not in seen:
                            seen.append(s)
                n += 1
                out.append(Word(book, chapter, verse, n, wm.group(0), tuple(seen), reds[wm.start()]))
        chars.clear()
        tags.clear()
        reds.clear()

    for line in text.split("\n"):
        line = line.rstrip("\r")
        lm = re.match(r"\\([a-z]+\d*)(?: |$)", line)
        marker = lm.group(1) if lm else ""
        if marker in _SKIP_LINE:
            continue
        if marker == "c":
            flush()
            cm = re.match(r"\\c (\d+)\s*$", line)
            if not cm:
                raise SourceRefused(f"{book}: a chapter line that is not a number: {line!r}")
            chapter, verse, n = int(cm.group(1)), 0, 0
            continue
        if not chapter:
            continue
        # walk the line: markers, attribute blocks, text
        pending: List[int] = []          # where each open \w span began in `chars`
        pos = 0
        vm = re.match(r"\\v (\S+) ", line)
        if marker == "v":
            if not vm or not vm.group(1).isdigit():
                raise SourceRefused(f"{book} {chapter}: a verse number that is not a whole number: {line[:30]!r}")
            flush()
            verse, n = int(vm.group(1)), 0
            pos = vm.end()
        for tm in _TOKEN.finditer(line, pos):
            plus, name, close, attrs, chunk = tm.groups()
            if chunk is not None:
                chars.extend(chunk)
                tags.extend([()] * len(chunk))
                reds.extend([red] * len(chunk))
            elif attrs is not None:
                if pending:
                    start = pending[-1]
                    nums = tuple(s for raw in _STRONG.findall(attrs) for s in re.split(r"[,\s]+", raw.strip()) if s)
                    for i in range(start, len(chars)):
                        tags[i] = tags[i] + nums
            elif name == "w":
                if close:
                    if pending:
                        pending.pop()
                else:
                    pending.append(len(chars))
            elif name == "wj":
                if close and not red or not close and red:
                    raise SourceRefused(f"{book} {chapter}:{verse}: a Words in Red span that does not balance")
                red = not close
            # every other marker (paragraph, poetry, \qs, \k, \bk, \+wh ...) changes no word
        chars.append(" ")                # a line break separates words
        tags.append(())
        reds.append(red)
    flush()
    if red:
        raise SourceRefused(f"{book}: a Words in Red span left open at the end of the book")
    return iter(out)


def read_source(zip_bytes: bytes, *, sha256: str = EDITION["sha256"]) -> Iterator[Word]:
    """Every word of the pinned zip, book by book in canon order. Refuses bytes whose sha256 is not `sha256`."""
    got = hashlib.sha256(zip_bytes).hexdigest()
    if got != sha256:
        raise SourceRefused(f"this is not the pinned edition: sha256 {got}, the pin is {sha256}")
    books: Dict[str, str] = {}
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        for name in z.namelist():
            if not name.lower().endswith((".usfm", ".sfm")):
                continue
            text = z.read(name).decode("utf-8-sig")
            m = re.match(r"\\id (\w+)", text)
            if m and m.group(1) in _BOOK_NO:
                if m.group(1) in books:
                    raise SourceRefused(f"the book {m.group(1)} is in the zip twice")
                books[m.group(1)] = text
    for b in BOOKS:
        if b in books:
            yield from parse_book(books[b])


def count_red_spans(zip_bytes: bytes) -> int:
    """How many `\\wj` spans the source opens, in the 66 books."""
    total = 0
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        for name in z.namelist():
            if name.lower().endswith((".usfm", ".sfm")):
                text = z.read(name).decode("utf-8-sig")
                m = re.match(r"\\id (\w+)", text)
                if m and m.group(1) in _BOOK_NO:
                    total += len(re.findall(r"\\wj(?= |$)", text, re.M))
    return total


def build(zip_path: Path, db_path: Path = DEFAULT_DB, *, sha256: str = EDITION["sha256"],
          expected: Optional[Dict[str, int]] = None) -> Dict[str, Any]:
    """Build the word index from the pinned zip. Writes a new file and swaps it in, so a refused build changes nothing.

    `expected` (default: what the pinned edition holds) is compared before the swap; a mismatch raises SourceRefused.
    """
    expected = dict(EXPECTED) if expected is None else dict(expected)
    zip_bytes = Path(zip_path).read_bytes()
    words = list(read_source(zip_bytes, sha256=sha256))
    counts = _counts(words)
    counts["red_spans"] = count_red_spans(zip_bytes)
    for k, want in expected.items():
        if counts.get(k) != want:
            raise SourceRefused(f"the source holds {counts.get(k)} {k}; the pinned edition holds {want}")

    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = db_path.with_name(db_path.name + ".tmp")
    if tmp.exists():
        tmp.unlink()
    con = sqlite3.connect(tmp)
    try:
        con.executescript(
            "CREATE TABLE edition (key TEXT PRIMARY KEY, value TEXT NOT NULL);"
            "CREATE TABLE words (book_no INTEGER NOT NULL, book TEXT NOT NULL, chapter INTEGER NOT NULL,"
            " verse INTEGER NOT NULL, n INTEGER NOT NULL, word TEXT NOT NULL, norm TEXT NOT NULL,"
            " strongs TEXT NOT NULL, red INTEGER NOT NULL, PRIMARY KEY (book_no, chapter, verse, n)) WITHOUT ROWID;"
            "CREATE TABLE tags (strongs TEXT NOT NULL, book_no INTEGER NOT NULL, chapter INTEGER NOT NULL,"
            " verse INTEGER NOT NULL, n INTEGER NOT NULL, PRIMARY KEY (strongs, book_no, chapter, verse, n)) WITHOUT ROWID;"
        )
        con.executemany(
            "INSERT INTO words VALUES (?,?,?,?,?,?,?,?,?)",
            ((_BOOK_NO[w.book], w.book, w.chapter, w.verse, w.n, w.word, normalize(w.word), " ".join(w.strongs),
              int(w.red)) for w in words))
        con.executemany(
            "INSERT OR IGNORE INTO tags VALUES (?,?,?,?,?)",
            ((s, _BOOK_NO[w.book], w.chapter, w.verse, w.n) for w in words for s in w.strongs))
        con.execute("CREATE INDEX words_norm ON words (norm, red)")
        meta = {"schema": SCHEMA, "edition": EDITION["id"], "name": EDITION["name"], "sha256": sha256,
                "alignment": ALIGNMENT, **counts}
        con.executemany("INSERT INTO edition VALUES (?,?)", ((k, str(v)) for k, v in meta.items()))
        con.commit()
    finally:
        con.close()
    tmp.replace(db_path)
    return meta


def _counts(words: List[Word]) -> Dict[str, int]:
    return {
        "books": len({w.book for w in words}),
        "chapters": len({(w.book, w.chapter) for w in words}),
        "verses": len({(w.book, w.chapter, w.verse) for w in words if w.verse > 0}),
        "words": len(words),
        "red_words": sum(1 for w in words if w.red),
        "red_verses": len({(w.book, w.chapter, w.verse) for w in words if w.red}),
        "tagged_words": sum(1 for w in words if w.strongs),
    }


class Onboard:
    """A read-only view of a built index."""

    def __init__(self, db_path: Path = DEFAULT_DB):
        p = Path(db_path)
        if not p.is_file():
            raise FileNotFoundError(f"no onboard index at {p}: build it with tools/onboard_bible.py build <zip>")
        self.path = p
        self._con = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True)

    def close(self) -> None:
        self._con.close()

    def __enter__(self) -> "Onboard":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    def edition(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        for k, v in self._con.execute("SELECT key, value FROM edition"):
            out[k] = int(v) if v.isdigit() else v
        return out

    def check(self, *, sha256: str = EDITION["sha256"], expected: Optional[Dict[str, int]] = None) -> List[str]:
        """The referee's structural rules. Returns the list of things wrong (empty when the index is whole)."""
        expected = dict(EXPECTED) if expected is None else dict(expected)
        wrong: List[str] = []
        ed = self.edition()
        if ed.get("schema") != SCHEMA:
            wrong.append(f"schema {ed.get('schema')!r}, this code reads {SCHEMA}")
        if ed.get("sha256") != sha256:
            wrong.append(f"built from sha256 {ed.get('sha256')}, the pin is {sha256}")
        q = self._con.execute
        live = {
            "books": q("SELECT COUNT(DISTINCT book_no) FROM words").fetchone()[0],
            "chapters": q("SELECT COUNT(*) FROM (SELECT DISTINCT book_no, chapter FROM words)").fetchone()[0],
            "verses": q("SELECT COUNT(*) FROM (SELECT DISTINCT book_no, chapter, verse FROM words WHERE verse > 0)").fetchone()[0],
            "words": q("SELECT COUNT(*) FROM words").fetchone()[0],
            "red_words": q("SELECT COUNT(*) FROM words WHERE red = 1").fetchone()[0],
            "tagged_words": q("SELECT COUNT(*) FROM words WHERE strongs != ''").fetchone()[0],
        }
        for k, v in live.items():
            if k in expected and v != expected[k]:
                wrong.append(f"{v} {k} in the index; the pinned edition holds {expected[k]}")
            if k in ed and ed[k] != v:
                wrong.append(f"{v} {k} in the index; its own record says {ed[k]}")
        # every verse's words are numbered 1..k with no gap
        gaps = q("SELECT COUNT(*) FROM (SELECT book_no, chapter, verse FROM words GROUP BY book_no, chapter, verse"
                 " HAVING MIN(n) != 1 OR MAX(n) != COUNT(*))").fetchone()[0]
        if gaps:
            wrong.append(f"{gaps} verses whose words are not numbered 1..k without a gap")
        # every tag row points at a word that carries that tag
        stray = q("SELECT COUNT(*) FROM tags t LEFT JOIN words w ON w.book_no = t.book_no AND w.chapter = t.chapter"
                  " AND w.verse = t.verse AND w.n = t.n WHERE w.n IS NULL"
                  " OR instr(' ' || w.strongs || ' ', ' ' || t.strongs || ' ') = 0").fetchone()[0]
        if stray:
            wrong.append(f"{stray} tag rows that point at no word carrying that tag")
        bad = [s for (s,) in q("SELECT DISTINCT strongs FROM tags") if not _NUM.match(s)]
        if bad:
            wrong.append(f"{len(bad)} tags that are not a Strong's number, e.g. {bad[:3]}")
        return wrong

    # ---- reads -------------------------------------------------------------------------------------------------

    @staticmethod
    def _row(r: Tuple[Any, ...]) -> Dict[str, Any]:
        book, chapter, verse, n, word, strongs, red = r
        return {"address": f"{book}.{chapter}.{verse}.{n}", "ref": f"{book} {chapter}:{verse}", "word": word,
                "strongs": strongs.split() if strongs else [], "red": bool(red)}

    def at(self, address: str) -> Optional[Dict[str, Any]]:
        """The word at BOOK.chapter.verse.n, or None."""
        m = re.match(r"^([1-3A-Z]{3})\.(\d+)\.(\d+)\.(\d+)$", address.strip().upper())
        if not m or m.group(1) not in _BOOK_NO:
            raise ValueError(f"an address is BOOK.chapter.verse.n, like JHN.3.16.2; got {address!r}")
        r = self._con.execute(
            "SELECT book, chapter, verse, n, word, strongs, red FROM words WHERE book_no=? AND chapter=? AND verse=?"
            " AND n=?", (_BOOK_NO[m.group(1)], int(m.group(2)), int(m.group(3)), int(m.group(4)))).fetchone()
        return self._row(r) if r else None

    def verse(self, book: str, chapter: int, verse: int) -> List[Dict[str, Any]]:
        """The numbered words of one verse, in order."""
        b = book.strip().upper()
        if b not in _BOOK_NO:
            raise ValueError(f"not one of the 66 book codes: {book!r}")
        rows = self._con.execute(
            "SELECT book, chapter, verse, n, word, strongs, red FROM words WHERE book_no=? AND chapter=? AND verse=?"
            " ORDER BY n", (_BOOK_NO[b], int(chapter), int(verse))).fetchall()
        return [self._row(r) for r in rows]

    def occurrences(self, word: str, *, limit: int = 50) -> Dict[str, Any]:
        """Every place the source prints this word, the Words in Red first, then the rest in canon order.

        The match is the whole word in its looked-up form (`normalize`): "love" does not find "loved". The counts
        are whole; `limit` bounds only the rows returned for each tier.
        """
        norm = normalize(word.strip())
        if not norm or not _WORD.fullmatch(norm):
            raise ValueError(f"one word, letters only: {word!r}")
        lim = max(0, int(limit))
        tiers = []
        for name, flag in (("words_in_red", 1), ("rest_of_scripture", 0)):
            count, verses = self._con.execute(
                "SELECT COUNT(*), COUNT(DISTINCT book_no * 1000000 + chapter * 1000 + verse) FROM words"
                " WHERE norm=? AND red=?", (norm, flag)).fetchone()
            rows = self._con.execute(
                "SELECT book, chapter, verse, n, word, strongs, red FROM words WHERE norm=? AND red=?"
                " ORDER BY book_no, chapter, verse, n LIMIT ?", (norm, flag, lim)).fetchall()
            tiers.append({"tier": name, "count": count, "verses": verses, "shown": len(rows),
                          "words": [self._row(r) for r in rows]})
        return {"word": norm, "edition": EDITION["id"], "total": sum(t["count"] for t in tiers), "tiers": tiers}

    def first_rule(self, word: str) -> Dict[str, Any]:
        """Where the chain first uses this word: the Words in Red, else the rest of Scripture, else nowhere here.

        This reads the USE OF A WORD in the pinned source. It does not rule on whether a topic is spoken of.
        """
        occ = self.occurrences(word, limit=0)
        red, rest = (t["count"] for t in occ["tiers"])
        if red:
            stands = "words_in_red"
        elif rest:
            stands = "rest_of_scripture"
        else:
            stands = None
        return {"word": occ["word"], "edition": EDITION["id"], "stands_on": stands,
                "words_in_red": red, "rest_of_scripture": rest,
                "reads": "the use of this word in the pinned source, not a ruling on a topic",
                "below_scripture": "not in this source"}

    def tagged(self, strongs: str, *, limit: int = 50) -> Dict[str, Any]:
        """The words the SOURCE'S MACHINE ALIGNMENT tags with this Strong's number, the Words in Red first.

        A count of tags, not of the word: the alignment is unreviewed and many tags are wrong.
        """
        num = strongs.strip().upper()
        if not _NUM.match(num):
            raise ValueError(f"a Strong's number is G or H and digits, like G26; got {strongs!r}")
        lim = max(0, int(limit))
        tiers = []
        base = ("FROM tags t JOIN words w ON w.book_no=t.book_no AND w.chapter=t.chapter AND w.verse=t.verse AND w.n=t.n"
                " WHERE t.strongs=? AND w.red=?")
        for name, flag in (("words_in_red", 1), ("rest_of_scripture", 0)):
            count = self._con.execute("SELECT COUNT(*) " + base, (num, flag)).fetchone()[0]
            rows = self._con.execute(
                "SELECT w.book, w.chapter, w.verse, w.n, w.word, w.strongs, w.red " + base +
                " ORDER BY w.book_no, w.chapter, w.verse, w.n LIMIT ?", (num, flag, lim)).fetchall()
            english: Dict[str, int] = {}
            for (norm, c) in self._con.execute(
                    "SELECT w.norm, COUNT(*) " + base + " GROUP BY w.norm ORDER BY COUNT(*) DESC, w.norm LIMIT 12",
                    (num, flag)):
                english[norm] = c
            tiers.append({"tier": name, "count": count, "shown": len(rows), "english": english,
                          "words": [self._row(r) for r in rows]})
        return {"strongs": num, "edition": EDITION["id"], "alignment": ALIGNMENT,
                "counts": "tags in the source's alignment, not occurrences of the word",
                "total": sum(t["count"] for t in tiers), "tiers": tiers}
