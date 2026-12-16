"""NOVELS — one of Matt's books as a bank of statements and a vocabulary, read off his own episode scripts.

Matt, 2026-12-16, of Apokalypsis: "The goal is to create a bank of statements and a vocabulary. It should be able to
read a book to you or have a discussion." This is the bank and the vocabulary. Reading aloud and discussion are read
off the same records, so every sentence spoken or quoted is one of these statements, cited by where it stands.

FOUND, NOT GENERATED. A statement is one sentence of the book, verbatim, with its episode, chapter and paragraph. The
vocabulary is every word the book uses, how often, and in which statements. Nothing is paraphrased or summarised.

THE SOURCE FORMAT is the episode script Matt prepared for his voice (one .txt per episode):

    APOKALYPSIS
    Episode 1 of 12: The Exile
    ... PRODUCTION NOTES (direction for the reader; never part of the book) ...
    [CHAPTER]                 a chapter starts; its heading line ("Chapter 3", "Prologue") and title line follow
    [BREAK]                   a scene break
    [HOLD 6]                  an explicit silence of that many seconds, where the direction asks for one
    [END OF EPISODE]
    > quoted letter text      a dictated letter; the "> " is layout, not words

PRIVATE BY CONSTRUCTION. The book is Matt's unpublished writing and both repositories are public, so the text never
enters git: tools/seed_novel.py writes the bank to data/novels/<id>/ on the box (gitignored, like voice_book_lines.jsonl)
and this module only reads it. On the box a book answers the operator alone until it is seeded with --public, because
a door that hands out every statement publishes the book. The tests use an invented two-chapter fixture.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

# Seconds of silence each marker asks for (the scripts say 2-3 s for a break, 4-5 s for a chapter).
PAUSES = {"BREAK": 2.5, "CHAPTER": 4.5}

_EPISODE = re.compile(r"^Episode\s+(\d+)\s+of\s+(\d+)\s*:\s*(.+?)\s*$", re.I)
_HEADING = re.compile(r"^(Prologue|Epilogue|Chapter\s+\d+)$", re.I)
_MARK = re.compile(r"^\[(BREAK|CHAPTER|END OF EPISODE|HOLD\s+(\d+(?:\.\d+)?))\]$", re.I)
# A sentence ends at . ! ? (or an ellipsis), with any closing quotes or brackets, before space and the next start.
_SENT_END = re.compile(r"(?<=[.!?…])[\"'’”)\]]*\s+(?=[\"'‘“(\[]*[A-Z0-9])")
_WORD = re.compile(r"[a-z0-9]+(?:'[a-z]+)*")
_QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"'})


def _paragraphs(lines: List[str]) -> List[str]:
    """Hard-wrapped lines joined into paragraphs; a blank line (or a bare ">" inside a letter) ends one."""
    out, cur = [], []
    for raw in lines:
        line = raw.strip()
        if line.startswith(">"):
            line = line[1:].strip()
        if not line:
            if cur:
                out.append(" ".join(cur))
                cur = []
            continue
        cur.append(line)
    if cur:
        out.append(" ".join(cur))
    return out


def parse_script(text: str) -> Dict[str, Any]:
    """One episode script -> its book title, number, title and chapters, plus the reading flow.

    `chapters` is [{heading, title, paragraphs}]. `flow` is the order a reader meets the episode in: each item is
    {"say": text, "chapter": i} or {"pause": seconds, "mark": name}. The production notes are dropped: they are
    direction for the reader, not the book."""
    lines = text.replace("\r\n", "\n").split("\n")
    book, number, of, ep_title = "", 0, 0, ""
    for line in lines[:12]:
        s = line.strip()
        m = _EPISODE.match(s)
        if m:
            number, of, ep_title = int(m.group(1)), int(m.group(2)), m.group(3)
            break
        if s and not set(s) <= set("=-") and not book:
            book = s
    start = next((i for i, line in enumerate(lines) if line.strip().upper() == "[CHAPTER]"), None)
    if start is None:
        raise ValueError("no [CHAPTER] marker: not an episode script")
    chapters: List[Dict[str, Any]] = []
    flow: List[Dict[str, Any]] = []
    block: List[str] = []
    expect: List[str] = []          # after [CHAPTER]: the heading line, then the title line

    def flush() -> None:
        if block and chapters:
            for p in _paragraphs(block):
                chapters[-1]["paragraphs"].append(p)
                flow.append({"say": p, "chapter": len(chapters) - 1})
        block.clear()

    for raw in lines[start:]:
        s = raw.strip()
        m = _MARK.match(s)
        if m:
            flush()
            name = m.group(1).upper()
            if name == "CHAPTER":
                chapters.append({"heading": "", "title": "", "paragraphs": []})
                expect = ["heading", "title"]
                flow.append({"pause": PAUSES["CHAPTER"], "mark": "CHAPTER"})
            elif name == "BREAK":
                flow.append({"pause": PAUSES["BREAK"], "mark": "BREAK"})
            elif m.group(2):
                flow.append({"pause": float(m.group(2)), "mark": "HOLD"})
            continue
        if expect and s:
            chapters[-1][expect.pop(0)] = s
            if not expect:
                c = chapters[-1]
                flow.append({"say": f"{c['heading']}. {c['title']}.", "chapter": len(chapters) - 1, "heading": True})
            continue
        block.append(raw)
    flush()
    return {"book": book, "episode": number, "of": of, "title": ep_title, "chapters": chapters, "flow": flow}


def sentences(paragraph: str) -> List[str]:
    return [s.strip() for s in _SENT_END.split(paragraph) if s.strip()]


def words(text: str) -> List[str]:
    return _WORD.findall(text.translate(_QUOTES).lower())


def build(book_id: str, episodes: List[Dict[str, Any]], by: str = "", public: bool = False) -> Dict[str, Any]:
    """Parsed episodes -> {book, statements, vocabulary}. Statement n counts from 1 through the whole book, so a
    citation is stable as long as the text is."""
    episodes = sorted(episodes, key=lambda e: e["episode"])
    statements: List[Dict[str, Any]] = []
    vocab: Dict[str, Dict[str, Any]] = {}
    chapters_meta = []
    for ep in episodes:
        for ci, ch in enumerate(ep["chapters"]):
            chapters_meta.append({"episode": ep["episode"], "chapter": ci + 1, "heading": ch["heading"],
                                  "title": ch["title"]})
            for pi, para in enumerate(ch["paragraphs"]):
                for s in sentences(para):
                    n = len(statements) + 1
                    statements.append({"n": n, "id": f"{book_id}:{n}", "episode": ep["episode"],
                                       "chapter": ci + 1, "heading": ch["heading"], "chapter_title": ch["title"],
                                       "paragraph": pi + 1, "text": s})
                    for w in words(s):
                        v = vocab.setdefault(w, {"count": 0, "in": []})
                        v["count"] += 1
                        if not v["in"] or v["in"][-1] != n:
                            v["in"].append(n)
    title = next((e["book"] for e in episodes if e["book"]), book_id)
    meta = {"id": book_id, "title": title.title() if title.isupper() else title, "by": by, "public": bool(public),
            "episodes": [{"episode": e["episode"], "title": e["title"],
                          "chapters": [f"{c['heading']}: {c['title']}" for c in e["chapters"]]} for e in episodes],
            "chapters": chapters_meta, "statements": len(statements),
            "words": sum(v["count"] for v in vocab.values()), "distinct_words": len(vocab)}
    return {"book": meta, "statements": statements, "vocabulary": vocab,
            "reading": {str(e["episode"]): e["flow"] for e in episodes}}


def write(out_dir: Path, built: Dict[str, Any]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "book.json").write_text(json.dumps(built["book"], ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / "statements.jsonl").write_text(
        "".join(json.dumps(s, ensure_ascii=False) + "\n" for s in built["statements"]), encoding="utf-8")
    (out_dir / "vocabulary.json").write_text(json.dumps(built["vocabulary"], ensure_ascii=False), encoding="utf-8")
    (out_dir / "reading.json").write_text(json.dumps(built["reading"], ensure_ascii=False), encoding="utf-8")


# ── Reading the bank back (the box side) ─────────────────────────────────────────────────────────────────────────
_SLUG = re.compile(r"^[a-z0-9][a-z0-9_-]{0,40}$")
_LOADED: Dict[str, Any] = {}


def root() -> Path:
    return Path(os.environ.get("CONCORDANCE_DATA_DIR", "").strip() or "data") / "novels"


def held(operator: bool = True) -> List[str]:
    """The books this node holds, as this reader may see them: the private ones only for the operator."""
    try:
        ids = sorted(p.name for p in root().iterdir() if (p / "book.json").is_file())
    except OSError:
        return []
    return [b for b in ids if operator or (load(b) or {}).get("book", {}).get("public")]


def readable(book_id: str, operator: bool) -> Optional[Dict[str, Any]]:
    """The bank if this reader may have it. A private book is not held as far as anyone else can tell."""
    bank = load(book_id)
    return bank if bank and (operator or bank["book"].get("public")) else None


def load(book_id: str) -> Optional[Dict[str, Any]]:
    """The bank for one book, re-read when the seed rewrites it; None when this node does not hold it."""
    if not _SLUG.match(book_id or ""):
        return None
    d = root() / book_id
    try:
        stamp = max((d / f).stat().st_mtime for f in ("book.json", "statements.jsonl", "vocabulary.json"))
    except OSError:
        return None
    hit = _LOADED.get(book_id)
    if hit and hit["stamp"] == stamp:
        return hit
    statements = [json.loads(line) for line in (d / "statements.jsonl").read_text(encoding="utf-8").splitlines()
                  if line.strip()]
    reading_path = d / "reading.json"
    hit = {"stamp": stamp, "book": json.loads((d / "book.json").read_text(encoding="utf-8")),
           "statements": statements,
           "vocabulary": json.loads((d / "vocabulary.json").read_text(encoding="utf-8")),
           "reading": json.loads(reading_path.read_text(encoding="utf-8")) if reading_path.is_file() else {}}
    _LOADED[book_id] = hit
    return hit


def cite(s: Dict[str, Any], title: str) -> str:
    return f"{title}, episode {s['episode']}, {s['heading']} ({s['chapter_title']}), statement {s['n']}"


def statements(book_id: str, *, operator: bool = True, episode: int = 0, chapter: int = 0, start: int = 1, limit: int = 50) -> Dict[str, Any]:
    bank = readable(book_id, operator)
    if not bank:
        return {"held": False, "book": book_id, "novels": held(operator)}
    rows = [s for s in bank["statements"] if s["n"] >= start and (not episode or s["episode"] == episode)
            and (not chapter or s["chapter"] == chapter)]
    limit = max(1, min(int(limit), 200))
    title = bank["book"]["title"]
    return {"held": True, "book": book_id, "title": title, "total": len(rows),
            "statements": [dict(s, cite=cite(s, title)) for s in rows[:limit]],
            "next": rows[limit]["n"] if len(rows) > limit else None}


def word(book_id: str, w: str, *, operator: bool = True, limit: int = 25) -> Dict[str, Any]:
    """Where the book uses a word: its count, the number of statements, and those statements, cited."""
    bank = readable(book_id, operator)
    if not bank:
        return {"held": False, "book": book_id, "novels": held(operator)}
    key = " ".join(words(w or ""))
    entry = bank["vocabulary"].get(key)
    if not entry:
        return {"held": True, "book": book_id, "word": key, "count": 0, "statements": [],
                "note": "the book does not use this word"}
    by_n = bank["statements"]
    title = bank["book"]["title"]
    limit = max(1, min(int(limit), 200))
    return {"held": True, "book": book_id, "word": key, "count": entry["count"], "in_statements": len(entry["in"]),
            "statements": [dict(by_n[n - 1], cite=cite(by_n[n - 1], title)) for n in entry["in"][:limit]]}


def vocabulary(book_id: str, *, operator: bool = True, limit: int = 100, min_len: int = 1) -> Dict[str, Any]:
    """The book's words, most used first, with counts."""
    bank = readable(book_id, operator)
    if not bank:
        return {"held": False, "book": book_id, "novels": held(operator)}
    ranked = sorted(((w, v["count"]) for w, v in bank["vocabulary"].items() if len(w) >= min_len),
                    key=lambda x: (-x[1], x[0]))
    limit = max(1, min(int(limit), 5000))
    return {"held": True, "book": book_id, "distinct_words": len(bank["vocabulary"]),
            "words": [{"word": w, "count": c} for w, c in ranked[:limit]]}


# ── Reading aloud ─────────────────────────────────────────────────────────────────────────────────────────────────
# One spoken piece is at most what /speak will voice in one call (voice._MAX_CHARS), split only between sentences, so
# each piece is content-addressed and cached on its own: paid for once by the operator, replayed free for anyone.
SPOKEN_MAX = 1200


def _pieces(text: str, cap: int = SPOKEN_MAX) -> List[str]:
    out, cur = [], ""
    for s in sentences(text) or [text]:
        while len(s) > cap:                      # a sentence longer than a call (none in Apokalypsis): cut at a space
            cut = s.rfind(" ", 0, cap)
            cut = cut if cut > 0 else cap
            if cur:
                out.append(cur)
                cur = ""
            out.append(s[:cut].strip())
            s = s[cut:].strip()
        if cur and len(cur) + 1 + len(s) > cap:
            out.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        out.append(cur)
    return out


def reading(book_id: str, episode: int, *, operator: bool = True) -> Dict[str, Any]:
    """One episode in the order it is heard: [{"say": text, "chapter": i}] and [{"pause": seconds, "mark": m}]. The
    site plays each `say` through /speak and waits out each pause, so the markers in the script become silence."""
    bank = readable(book_id, operator)
    if not bank:
        return {"held": False, "book": book_id, "novels": held(operator)}
    flow = bank["reading"].get(str(int(episode)))
    if flow is None:
        return {"held": True, "book": book_id, "episode": episode, "found": False,
                "episodes": sorted(int(k) for k in bank["reading"])}
    items: List[Dict[str, Any]] = []
    for x in flow:
        if "say" in x:
            items += [dict(x, say=p) for p in _pieces(x["say"])]
        else:
            items.append(x)
    meta = next((e for e in bank["book"]["episodes"] if e["episode"] == int(episode)), {})
    spoken = sum(len(x["say"]) for x in items if "say" in x)
    return {"held": True, "found": True, "book": book_id, "title": bank["book"]["title"], "episode": int(episode),
            "episode_title": meta.get("title", ""), "items": items, "characters": spoken,
            "silence_seconds": round(sum(x.get("pause", 0) for x in items), 1),
            "note": "each piece is voiced once and cached; until then a listener hears the browser's own voice"}


# ── Discussion ───────────────────────────────────────────────────────────────────────────────────────────────────
# A question in, the book's own statements out, cited, then questions back built only from the book's words. Ranked by
# shared words weighted by rarity in the book, so "lampstands" counts for more than "said". Nothing is composed: when
# the book does not reach the question, the answer says so.
_STOP = frozenset((
    "a an and are as at be but by do does did for from had has have he her him his i if in into is it its me my no not "
    "of on or our she so than that the their them then there these they this those to us was we were what when where "
    "which who why will with would you your about how can could should all any one tell mean means explain happen "
    "happens".split()))


def _terms(text: str) -> List[str]:
    return [w for w in words(text) if w not in _STOP and len(w) > 1]


def _stem(w: str) -> str:
    """Enough folding that "weep" finds "weeping" and "scroll" finds "scrolls"; nothing cleverer."""
    w = w[:-2] if w.endswith("'s") else w
    for suf in ("ing", "ed", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)]
    return w


def ask(book_id: str, question: str, *, operator: bool = True, k: int = 5) -> Dict[str, Any]:
    import math
    bank = readable(book_id, operator)
    if not bank:
        return {"held": False, "book": book_id, "novels": held(operator)}
    vocab, st, title = bank["vocabulary"], bank["statements"], bank["book"]["title"]
    forms: Dict[str, List[str]] = {}
    for w in vocab:
        forms.setdefault(_stem(w), []).append(w)
    asked = list(dict.fromkeys(_terms(question)))
    terms = [t for t in asked if _stem(t) in forms]
    missing = [t for t in asked if _stem(t) not in forms]
    total = len(st) or 1
    where = {t: sorted({n for f in forms[_stem(t)] for n in vocab[f]["in"]}) for t in terms}
    weight = {t: math.log(1 + total / len(where[t])) for t in terms}
    hits: Dict[int, List[str]] = {}
    for t in terms:
        for n in where[t]:
            hits.setdefault(n, []).append(t)
    # more of the question's words first, then the rarer ones: a statement that holds "weep" and "scroll" outranks
    # one that only names the narrator
    k = max(1, min(int(k), 20))
    ranked = sorted(hits, key=lambda n: (-len(hits[n]), -sum(weight[t] for t in hits[n]), n))[:k]
    found = [dict(st[n - 1], cite=cite(st[n - 1], title), matched=hits[n]) for n in ranked]
    questions: List[Dict[str, Any]] = []
    if found:
        top = found[0]
        again = [t for t in top["matched"] if len(where[t]) > 1]
        if again:
            rare = max(again, key=lambda t: weight[t])
            first = where[rare][0] if where[rare][0] != top["n"] else where[rare][1]
            questions.append({"ask": f"The book says \u201c{rare}\u201d in {len(where[rare])} statements. Statement "
                                     f"{first} is another: \u201c{st[first - 1]['text']}\u201d Does it mean the "
                                     f"same thing there?", "follow": {"word": rare, "statement": first}})
        if top["n"] > 1:
            before = st[top["n"] - 2]
            questions.append({"ask": f"Just before it, the book says \u201c{before['text']}\u201d "
                                     f"What does that change about \u201c{top['text']}\u201d?",
                              "follow": {"statement": before["n"]}})
    return {"held": True, "book": book_id, "question": question, "terms": terms, "not_in_book": missing,
            "statements": found, "questions": questions,
            "note": ("the book's own sentences, ranked by the words they share with the question" if found else
                     "the book does not use the words of this question")}


__all__ = ["parse_script", "sentences", "words", "build", "write", "load", "held", "readable", "statements", "word", "vocabulary", "reading", "ask"]
