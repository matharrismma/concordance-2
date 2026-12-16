"""THE STATEMENT BANK — language as found statements and the words they use, fed by any text, read aloud, talked through.

Matt, 2026-12-16: "The goal is to create a bank of statements and a vocabulary. It should be able to read a book to you
or have a discussion." And then: "I meant for language overall." So this is one bank for every text the node holds,
not a feature of one book. A SOURCE feeds it (the WEB Bible, a public-domain book, a plain text, one of Matt's episode
scripts); each source becomes numbered STATEMENTS, verbatim, each knowing where it stands; the VOCABULARY is every
word across the bank, how often each source uses it, and which statements hold it.

FOUND, NOT GENERATED. A statement is a sentence (a verse, for the Bible) exactly as its source has it. Reading aloud
plays statements in their source's order, with the source's own pauses. Discussion answers with statements, cited,
and asks back only in the source's own words. Nothing is paraphrased or summarised; a question the bank does not reach
is told so.

FEEDERS (each returns sections; a section is what one Listen plays: a Bible chapter, an episode, a text's chapter):
    feed_bible(path)            bible_en.jsonl rows {book, chapter, verse, text}; one statement per verse
    feed_script(texts)          episode scripts prepared for a voice: [CHAPTER] [BREAK] [HOLD n], notes dropped
    feed_text(text)             plain text: blank lines end paragraphs, "Chapter N" / "# Heading" lines start sections

PUBLIC OR PRIVATE, PER SOURCE. Each source is written to data/bank/<id>/ (gitignored; both repositories are public)
with a `public` flag. A private source answers the operator alone, because a door that serves every statement
publishes the text; to anyone else it is not held. The WEB is public domain and is seeded public.
"""
from __future__ import annotations

import json
import math
import os
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

# Seconds of silence each marker asks for (the scripts say 2-3 s for a break, 4-5 s for a chapter).
PAUSES = {"BREAK": 2.5, "CHAPTER": 4.5}
# One spoken piece is at most what /speak voices in one call (voice._MAX_CHARS), split between sentences, so each
# piece is content-addressed and cached on its own: paid for once by the operator, replayed free for anyone.
SPOKEN_MAX = 1200

_EPISODE = re.compile(r"^Episode\s+(\d+)\s+of\s+(\d+)\s*:\s*(.+?)\s*$", re.I)
_MARK = re.compile(r"^\[(BREAK|CHAPTER|END OF EPISODE|HOLD\s+(\d+(?:\.\d+)?))\]$", re.I)
_TEXT_HEADING = re.compile(r"^(?:#+\s+(.+)|((?:CHAPTER|Chapter|BOOK|Book|PART|Part)\s+[\dIVXLC]+\.?(?:\s*[:.\-]\s*.+)?))$")
# A sentence ends at . ! ? (or an ellipsis), with any closing quotes or brackets, before space and the next start.
_SENT_END = re.compile(r"(?<=[.!?…])[\"'’”)\]]*\s+(?=[\"'‘“(\[]*[A-Z0-9])")
_WORD = re.compile(r"[a-z0-9]+(?:'[a-z]+)*")
_QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"'})
_SLUG = re.compile(r"^[a-z0-9][a-z0-9_-]{0,40}$")


def sentences(paragraph: str) -> List[str]:
    return [s.strip() for s in _SENT_END.split(paragraph) if s.strip()]


def words(text: str) -> List[str]:
    return _WORD.findall(text.translate(_QUOTES).lower())


def _paragraphs(lines: Iterable[str]) -> List[str]:
    """Hard-wrapped lines joined into paragraphs; a blank line (or a bare ">" inside a quoted letter) ends one."""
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


# ── Feeders: a source -> {title, by, sections:[{key, title, flow}]} ──────────────────────────────────────────────
# A flow item is {"say": text, "place": where} (a heading also carries "heading": True and makes no statement;
# "whole": True keeps a verse as one statement) or {"pause": seconds, "mark": name}.

def parse_script(text: str) -> Dict[str, Any]:
    """One episode script -> {book, episode, of, title, chapters:[{heading, title, paragraphs}], flow}."""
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

    def place(c: Dict[str, Any], p: int) -> str:
        return f"episode {number}, {c['heading']} ({c['title']}), paragraph {p}"

    def flush() -> None:
        if block and chapters:
            c = chapters[-1]
            for p in _paragraphs(block):
                c["paragraphs"].append(p)
                flow.append({"say": p, "place": place(c, len(c["paragraphs"]))})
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
                flow.append({"say": f"{c['heading']}. {c['title']}.", "place": f"episode {number}, {c['heading']}",
                             "heading": True})
            continue
        block.append(raw)
    flush()
    return {"book": book, "episode": number, "of": of, "title": ep_title, "chapters": chapters, "flow": flow}


def feed_script(texts: Iterable[str]) -> Dict[str, Any]:
    eps = sorted((parse_script(t) for t in texts), key=lambda e: e["episode"])
    title = next((e["book"] for e in eps if e["book"]), "")
    return {"title": title.title() if title.isupper() else title,
            "sections": [{"key": str(e["episode"]), "title": f"Episode {e['episode']}: {e['title']}",
                          "contents": [f"{c['heading']}: {c['title']}" for c in e["chapters"]], "flow": e["flow"]}
                         for e in eps]}


def feed_bible(rows: Iterable[Dict[str, Any]], title: str = "World English Bible") -> Dict[str, Any]:
    """Rows in canonical order -> one section per chapter, one statement per verse (a verse is never split)."""
    sections: List[Dict[str, Any]] = []
    for r in rows:
        book, ch, v, text = r.get("book"), r.get("chapter"), r.get("verse"), str(r.get("text") or "").strip()
        if not (book and ch is not None and v is not None and text):
            continue
        key = f"{book} {int(ch)}"
        if not sections or sections[-1]["key"] != key:
            sections.append({"key": key, "title": key, "contents": [],
                             "flow": [{"pause": PAUSES["CHAPTER"], "mark": "CHAPTER"},
                                      {"say": f"{book}, chapter {int(ch)}.", "place": key, "heading": True}]})
        sections[-1]["flow"].append({"say": text, "place": f"{book} {int(ch)}:{int(v)}", "whole": True})
    return {"title": title, "sections": sections}


def feed_text(text: str, title: str = "") -> Dict[str, Any]:
    """Plain text -> sections at "Chapter N" / "# Heading" lines (or one section), paragraphs at blank lines."""
    sections: List[Dict[str, Any]] = []
    block: List[str] = []

    def flush() -> None:
        if not block:
            return
        if not sections:
            sections.append({"key": "1", "title": title or "Text", "contents": [], "flow": []})
        s = sections[-1]
        n = sum(1 for x in s["flow"] if "say" in x and not x.get("heading"))
        for i, p in enumerate(_paragraphs(block), start=n + 1):
            s["flow"].append({"say": p, "place": f"{s['title']}, paragraph {i}"})
        block.clear()

    for raw in text.replace("\r\n", "\n").split("\n"):
        m = _TEXT_HEADING.match(raw.strip())
        if m:
            flush()
            head = (m.group(1) or m.group(2)).strip()
            sections.append({"key": str(len(sections) + 1), "title": head, "contents": [],
                             "flow": [{"pause": PAUSES["CHAPTER"], "mark": "CHAPTER"},
                                      {"say": head.rstrip(".") + ".", "place": head, "heading": True}]})
            continue
        block.append(raw)
    flush()
    return {"title": title, "sections": sections}


# ── Build and write one source ───────────────────────────────────────────────────────────────────────────────────
def build(source_id: str, fed: Dict[str, Any], *, by: str = "", kind: str = "text", public: bool = False,
          license: str = "") -> Dict[str, Any]:
    """A fed source -> {source, statements, vocabulary, reading}. Statement n counts from 1 through the source, so a
    citation is stable as long as the text is."""
    if not _SLUG.match(source_id):
        raise ValueError(f"source id {source_id!r}: lowercase letters, digits, - and _ only")
    statements: List[Dict[str, Any]] = []
    vocab: Dict[str, Dict[str, Any]] = {}
    for sec in fed["sections"]:
        for x in sec["flow"]:
            if "say" not in x or x.get("heading"):
                continue
            for s in ([x["say"]] if x.get("whole") else sentences(x["say"])):
                n = len(statements) + 1
                statements.append({"n": n, "id": f"{source_id}:{n}", "source": source_id, "section": sec["key"],
                                   "place": x["place"], "text": s})
                for w in words(s):
                    v = vocab.setdefault(w, {"count": 0, "in": []})
                    v["count"] += 1
                    if not v["in"] or v["in"][-1] != n:
                        v["in"].append(n)
    meta = {"id": source_id, "title": fed.get("title") or source_id, "by": by, "kind": kind, "public": bool(public),
            "license": license,
            "sections": [{"key": s["key"], "title": s["title"], "contents": s.get("contents", [])}
                         for s in fed["sections"]],
            "statements": len(statements), "words": sum(v["count"] for v in vocab.values()),
            "distinct_words": len(vocab)}
    return {"source": meta, "statements": statements, "vocabulary": vocab,
            "reading": {s["key"]: s["flow"] for s in fed["sections"]}}


def write(out_dir: Path, built: Dict[str, Any]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "source.json").write_text(json.dumps(built["source"], ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / "statements.jsonl").write_text(
        "".join(json.dumps(s, ensure_ascii=False) + "\n" for s in built["statements"]), encoding="utf-8")
    (out_dir / "vocabulary.json").write_text(json.dumps(built["vocabulary"], ensure_ascii=False), encoding="utf-8")
    (out_dir / "reading.json").write_text(json.dumps(built["reading"], ensure_ascii=False), encoding="utf-8")


# ── Reading the bank back (the box side) ─────────────────────────────────────────────────────────────────────────
_LOADED: Dict[str, Any] = {}


def root() -> Path:
    return Path(os.environ.get("CONCORDANCE_DATA_DIR", "").strip() or "data") / "bank"


def load(source_id: str) -> Optional[Dict[str, Any]]:
    """One source, re-read when the seed rewrites it; None when this node does not hold it."""
    if not _SLUG.match(source_id or ""):
        return None
    d = root() / source_id
    try:
        stamp = max((d / f).stat().st_mtime for f in ("source.json", "statements.jsonl", "vocabulary.json"))
    except OSError:
        return None
    hit = _LOADED.get(source_id)
    if hit and hit["stamp"] == stamp:
        return hit
    rpath = d / "reading.json"
    hit = {"stamp": stamp, "source": json.loads((d / "source.json").read_text(encoding="utf-8")),
           "statements": [json.loads(line) for line in
                          (d / "statements.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()],
           "vocabulary": json.loads((d / "vocabulary.json").read_text(encoding="utf-8")),
           "reading": json.loads(rpath.read_text(encoding="utf-8")) if rpath.is_file() else {}}
    _LOADED[source_id] = hit
    return hit


def held(operator: bool = True) -> List[str]:
    """The sources this reader may see: the private ones only for the operator."""
    try:
        ids = sorted(p.name for p in root().iterdir() if (p / "source.json").is_file())
    except OSError:
        return []
    return [s for s in ids if operator or (load(s) or {}).get("source", {}).get("public")]


def readable(source_id: str, operator: bool) -> Optional[Dict[str, Any]]:
    """The source if this reader may have it. A private source is not held as far as anyone else can tell."""
    src = load(source_id)
    return src if src and (operator or src["source"].get("public")) else None


def _visible(operator: bool, source: str = "") -> List[Dict[str, Any]]:
    ids = [source] if source else held(operator)
    return [s for s in (readable(i, operator) for i in ids) if s]


def cite(s: Dict[str, Any], title: str) -> str:
    return f"{title}, {s['place']}, statement {s['n']}"


def _cited(src: Dict[str, Any], s: Dict[str, Any], **more: Any) -> Dict[str, Any]:
    return dict(s, cite=cite(s, src["source"]["title"]), **more)


def sources(operator: bool = True) -> Dict[str, Any]:
    out = [{k: s["source"][k] for k in ("id", "title", "by", "kind", "public", "statements", "distinct_words")}
           for s in _visible(operator)]
    return {"sources": out, "statements": sum(s["statements"] for s in out)}


def statements(source_id: str, *, operator: bool = True, section: str = "", start: int = 1,
               limit: int = 50) -> Dict[str, Any]:
    src = readable(source_id, operator)
    if not src:
        return {"held": False, "source": source_id}
    rows = [s for s in src["statements"] if s["n"] >= start and (not section or s["section"] == section)]
    limit = max(1, min(int(limit), 200))
    return {"held": True, "source": source_id, "title": src["source"]["title"], "total": len(rows),
            "statements": [_cited(src, s) for s in rows[:limit]], "next": rows[limit]["n"] if len(rows) > limit else None}


def _meaning(w: str) -> List[str]:
    """What the node's dictionary says, when it has one; the bank never needs it to answer."""
    try:
        from . import dictionary
        return dictionary.definitions(w)[:3] if dictionary.available() else []
    except Exception:  # noqa: BLE001 — a missing dictionary is an honest silence
        return []


def word(w: str, *, operator: bool = True, source: str = "", limit: int = 25) -> Dict[str, Any]:
    """Where the bank uses a word: its count in each source, and the statements that hold it, cited."""
    key = " ".join(words(w or ""))
    by_source, found = [], []
    limit = max(1, min(int(limit), 200))
    for src in _visible(operator, source):
        e = src["vocabulary"].get(key)
        if not e:
            continue
        by_source.append({"source": src["source"]["id"], "title": src["source"]["title"], "count": e["count"],
                          "statements": len(e["in"])})
        found += [_cited(src, src["statements"][n - 1]) for n in e["in"][: max(0, limit - len(found))]]
    return {"word": key, "count": sum(b["count"] for b in by_source), "by_source": by_source,
            "statements": found, "meaning": _meaning(key) if key else [],
            "note": "" if by_source else "the bank does not use this word"}


def vocabulary(*, operator: bool = True, source: str = "", limit: int = 100, min_len: int = 1) -> Dict[str, Any]:
    """The bank's words, most used first, with counts across the sources this reader may see."""
    total: Dict[str, int] = {}
    for src in _visible(operator, source):
        for w, v in src["vocabulary"].items():
            if len(w) >= min_len:
                total[w] = total.get(w, 0) + v["count"]
    ranked = sorted(total.items(), key=lambda x: (-x[1], x[0]))[: max(1, min(int(limit), 5000))]
    return {"distinct_words": len(total), "words": [{"word": w, "count": c} for w, c in ranked]}


# ── Reading aloud ─────────────────────────────────────────────────────────────────────────────────────────────────
def _pieces(text: str, cap: int = SPOKEN_MAX) -> List[str]:
    out, cur = [], ""
    for s in sentences(text) or [text]:
        while len(s) > cap:                      # a sentence longer than one call: cut at a space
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


def reading(source_id: str, section: str, *, operator: bool = True) -> Dict[str, Any]:
    """One section in the order it is heard: [{"say": text, "place": p}] and [{"pause": seconds, "mark": m}]. The site
    plays each `say` through /speak and waits out each pause, so the source's markers become silence."""
    src = readable(source_id, operator)
    if not src:
        return {"held": False, "source": source_id}
    flow = src["reading"].get(section)
    if flow is None:
        return {"held": True, "found": False, "source": source_id}
    items: List[Dict[str, Any]] = []
    for x in flow:
        items += [dict(x, say=p) for p in _pieces(x["say"])] if "say" in x else [x]
    meta = next((s for s in src["source"]["sections"] if s["key"] == section), {})
    return {"held": True, "found": True, "source": source_id, "title": src["source"]["title"], "section": section,
            "section_title": meta.get("title", section), "items": items,
            "characters": sum(len(x["say"]) for x in items if "say" in x),
            "silence_seconds": round(sum(x.get("pause", 0) for x in items), 1),
            "note": "each piece is voiced once and cached; until then a listener hears the browser's own voice"}


# ── Discussion ───────────────────────────────────────────────────────────────────────────────────────────────────
# A question in, the bank's own statements out, cited, then questions back built only from those statements. Ranked
# by how many of the question's words a statement holds, then by their rarity in the bank. Nothing is composed.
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


def ask(question: str, *, operator: bool = True, source: str = "", k: int = 5) -> Dict[str, Any]:
    srcs = _visible(operator, source)
    if source and not srcs:
        return {"held": False, "source": source}
    asked = list(dict.fromkeys(_terms(question)))
    where: Dict[str, List[tuple]] = {t: [] for t in asked}
    for si, src in enumerate(srcs):
        forms: Dict[str, List[str]] = {}
        for w in src["vocabulary"]:
            forms.setdefault(_stem(w), []).append(w)
        for t in asked:
            ns = {n for f in forms.get(_stem(t), []) for n in src["vocabulary"][f]["in"]}
            where[t] += [(si, n) for n in sorted(ns)]
    terms = [t for t in asked if where[t]]
    total = sum(len(s["statements"]) for s in srcs) or 1
    weight = {t: math.log(1 + total / len(where[t])) for t in terms}
    hits: Dict[tuple, List[str]] = {}
    for t in terms:
        for at in where[t]:
            hits.setdefault(at, []).append(t)
    k = max(1, min(int(k), 20))
    ranked = sorted(hits, key=lambda a: (-len(hits[a]), -sum(weight[t] for t in hits[a]), a))[:k]
    found = [_cited(srcs[si], srcs[si]["statements"][n - 1], matched=hits[(si, n)]) for si, n in ranked]
    questions: List[Dict[str, Any]] = []
    if found:
        (si, n), top = ranked[0], found[0]
        again = [t for t in top["matched"] if len(where[t]) > 1]
        if again:
            rare = max(again, key=lambda t: weight[t])
            other = next(a for a in where[rare] if a != (si, n))
            o = _cited(srcs[other[0]], srcs[other[0]]["statements"][other[1] - 1])
            questions.append({"ask": f"“{rare}” is in {len(where[rare])} statements. Here is another: "
                                     f"“{o['text']}” ({o['cite']}). Does it mean the same thing there?",
                              "follow": {"word": rare, "statement": o["id"]}})
        if n > 1:
            before = srcs[si]["statements"][n - 2]
            questions.append({"ask": f"Just before it, the source says “{before['text']}” "
                                     f"What does that change about “{top['text']}”?",
                              "follow": {"statement": before["id"]}})
    return {"held": True, "question": question, "sources": [s["source"]["id"] for s in srcs], "terms": terms,
            "not_in_bank": [t for t in asked if not where[t]], "statements": found, "questions": questions,
            "note": ("the bank's own statements, ranked by the words they share with the question" if found else
                     "the bank does not use the words of this question")}


__all__ = ["sentences", "words", "parse_script", "feed_script", "feed_bible", "feed_text", "build", "write", "load",
           "held", "readable", "sources", "statements", "word", "vocabulary", "reading", "ask"]
