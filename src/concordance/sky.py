"""The sky — the library drawn as lights you can fly through, sort by the canon, and join.

FOUND data only, like graph.py: a light is a public card, a line is a link the library already holds
(a connection card, or a card's own non-structural link such as `comments_on`). Nothing is placed by
meaning or by a model. Where a light sits is decided by fields the card carries:

  layer   — from its shelf (the table _LAYERS below; "the wider library" for every other shelf)
  book    — from the card's own reference: extra.book/chapter/verse, source.ref, a subject that is a
            plain reference, or a verse card's id. A light with no reference of its own takes the book
            its sampled links point at most, and says so (`by: "links"`), so it is never mistaken for
            a reference the card makes.

The sky is a SAMPLE (the whole keeping is ~900k cards): the most-linked lights of each layer in turn,
up to `cap`, and the lines among them. The sample and its size are reported, never hidden.
Built once per process and cached; the box's memory is the limit (see HANDOFF: the corpus is ~1 GB
warm), so only the sample's lines are ever held, not the whole keeping's adjacency.

Views:  sky(cap)      → the sampled lights and lines
        light(id)     → one card's own lines (with the seal of each) and its reference, if any
        path(a, b)    → the shortest chain of lines joining two lights inside the sky (Connect)
"""
from __future__ import annotations

import re
import threading
from collections import Counter, defaultdict, deque
from typing import Any, Dict, List, Optional, Tuple

from . import corpus

# the structural skeleton is not drawn as lines: every card is member_of its spine, so it would join
# everything to everything. These are the same names graph.py keeps out of its semantic plane.
_NESTING = {"member_of", "part_of", "nested_in", "figure_of",
            "has_member", "has_part", "contains", "has_figure"}

# layer -> the shelves it holds. Order is the legend's order.
_LAYERS: List[Tuple[str, str, Tuple[str, ...]]] = [
    ("scripture", "Scripture", ("hebrew_ot", "greek_nt", "scripture", "codex")),
    ("commentary", "Commentary", ("commentary", "patristics", "sermons")),
    ("words", "Words", ("lexicon", "dictionary", "etymology", "pronunciation", "languages")),
    ("places", "Places", ("geography", "atlas", "countries")),
    ("history", "History and Events", ("history", "history_chronology", "millennium",
                                       "calendar_time", "timekeeping", "foreshadows")),
    ("teaching", "Themes and Teaching", ("topical", "doctrine", "encyclopedia", "reference",
                                         "hymns", "churches", "signposts")),
    ("wider", "The Wider Keeping", ()),
]
_SHELF_LAYER = {sh: key for key, _label, shelves in _LAYERS for sh in shelves}
LAYER_KEYS = [k for k, _l, _s in _LAYERS]

DEFAULT_CAP = 9000
MAX_CAP = 20000
_LIGHT_LINK_CAP = 120

# ── the canon: book number from a name or code ─────────────────────────────────────────────────
BOOK_NAMES = {
    1: "Genesis", 2: "Exodus", 3: "Leviticus", 4: "Numbers", 5: "Deuteronomy",
    6: "Joshua", 7: "Judges", 8: "Ruth", 9: "1 Samuel", 10: "2 Samuel",
    11: "1 Kings", 12: "2 Kings", 13: "1 Chronicles", 14: "2 Chronicles",
    15: "Ezra", 16: "Nehemiah", 17: "Esther", 18: "Job", 19: "Psalms",
    20: "Proverbs", 21: "Ecclesiastes", 22: "Song of Solomon", 23: "Isaiah",
    24: "Jeremiah", 25: "Lamentations", 26: "Ezekiel", 27: "Daniel",
    28: "Hosea", 29: "Joel", 30: "Amos", 31: "Obadiah", 32: "Jonah",
    33: "Micah", 34: "Nahum", 35: "Habakkuk", 36: "Zephaniah", 37: "Haggai",
    38: "Zechariah", 39: "Malachi",
    40: "Matthew", 41: "Mark", 42: "Luke", 43: "John", 44: "Acts",
    45: "Romans", 46: "1 Corinthians", 47: "2 Corinthians", 48: "Galatians",
    49: "Ephesians", 50: "Philippians", 51: "Colossians",
    52: "1 Thessalonians", 53: "2 Thessalonians", 54: "1 Timothy",
    55: "2 Timothy", 56: "Titus", 57: "Philemon", 58: "Hebrews",
    59: "James", 60: "1 Peter", 61: "2 Peter",
    62: "1 John", 63: "2 John", 64: "3 John", 65: "Jude", 66: "Revelation",
}

# the canon's parts, in order: (key, label, first book, last book)
PARTS = [
    ("torah", "Torah", 1, 5), ("history", "History", 6, 17), ("wisdom", "Poetry and Wisdom", 18, 22),
    ("major", "Major Prophets", 23, 27), ("minor", "Minor Prophets", 28, 39),
    ("gospels", "Gospels", 40, 43), ("acts", "Acts", 44, 44), ("pauline", "Pauline Letters", 45, 57),
    ("general", "General Letters", 58, 65), ("apocalypse", "Revelation", 66, 66),
]

_BOOK_KEYS: Dict[str, int] = {}


def _norm(s: str) -> str:
    return re.sub(r"[^0-9a-z]", "", (s or "").lower())


def _book_keys() -> Dict[str, int]:
    if _BOOK_KEYS:
        return _BOOK_KEYS
    keys: Dict[str, int] = {}
    try:  # the reader's own abbreviation table (gen, jhn, 1co, sng, …)
        from .strongs.lookup import BOOK_MAP
        for k, (n, _t) in BOOK_MAP.items():
            keys[_norm(k)] = n
    except Exception:  # pragma: no cover - the table ships with the package
        pass
    for n, name in BOOK_NAMES.items():
        keys[_norm(name)] = n
    keys.update({"songofsongs": 22, "canticles": 22, "psalm": 19, "nam": 34, "jol": 29,
                 "ezk": 26, "jhn": 43, "mrk": 41})
    _BOOK_KEYS.update(keys)
    return _BOOK_KEYS


def book_number(name: Any) -> int:
    """1..66 for a book name or code, 0 when it names none."""
    if not isinstance(name, str) or not name.strip():
        return 0
    return _book_keys().get(_norm(name), 0)


# "1 Samuel 3:4", "John 3", "Song of Solomon 2:1-3" — a whole string that IS a reference, nothing more
_REF = re.compile(r"^\s*((?:[1-3]\s*)?[A-Za-z][A-Za-z .]*?)\s+(\d{1,3})(?::(\d{1,3}))?(?:\s*[-–]\s*\d{1,3})?\s*$")
# verse cards: card_src_greek_nt_hebrews_7_15, card_src_hebrew_ot_1_samuel_3_4
_VERSE_ID = re.compile(r"^card_src_(?:greek_nt|hebrew_ot)_([a-z0-9_]+?)_(\d{1,3})_(\d{1,3})$")


def parse_ref(s: Any) -> Optional[Tuple[int, int, int]]:
    """(book, chapter, verse) for a string that is exactly a reference, else None. verse 0 = whole chapter."""
    if not isinstance(s, str):
        return None
    m = _REF.match(s)
    if not m:
        return None
    b = book_number(m.group(1))
    if not b:
        return None
    return b, int(m.group(2)), int(m.group(3) or 0)


def ref_of(card: Dict[str, Any]) -> Optional[Tuple[int, int, int]]:
    """The reference a card itself carries, from its own fields only. Never from free text."""
    ex = card.get("extra") or {}
    if isinstance(ex, dict) and ex.get("book"):
        b = book_number(str(ex.get("book")))
        if b:
            try:
                return b, int(ex.get("chapter") or 0), int(ex.get("verse") or 0)
            except (TypeError, ValueError):
                return b, 0, 0
    src = card.get("source") or {}
    if isinstance(src, dict):
        r = parse_ref(src.get("ref"))
        if r:
            return r
    r = parse_ref(card.get("subject"))
    if r:
        return r
    m = _VERSE_ID.match(card.get("id") or "")
    if m:
        b = book_number(m.group(1))
        if b:
            return b, int(m.group(2)), int(m.group(3))
    return None


def layer_of(card: Dict[str, Any]) -> str:
    return _SHELF_LAYER.get(card.get("shelf") or "", "wider")


def ref_text(book: int, chapter: int, verse: int) -> str:
    if not book:
        return ""
    s = BOOK_NAMES[book]
    if chapter:
        s += f" {chapter}"
        if verse:
            s += f":{verse}"
    return s


# ── the build ──────────────────────────────────────────────────────────────────────────────────
_CACHE: Dict[int, Dict[str, Any]] = {}
_LOCK = threading.Lock()


def _links_of(cid: str, c: Dict[str, Any]):
    """Yield (a, b, kind, seal) for every drawable line a card holds."""
    if c.get("kind") == "connection":
        ex = c.get("extra") or {}
        a, b = ex.get("left_card_id"), ex.get("right_card_id")
        if a and b and a != b:
            yield a, b, ex.get("relationship_kind") or "see_also", cid
        return
    for l in c.get("connections") or []:
        if not isinstance(l, dict):
            continue
        rel = l.get("relationship")
        to = l.get("to_card_id")
        if not to or to == cid or rel in _NESTING:
            continue
        yield cid, to, rel or "see_also", cid


def _drawable(cards: Dict[str, Any], cid: str) -> bool:
    c = cards.get(cid)
    return bool(c) and c.get("kind") != "connection" and corpus.is_public(c)


def _build(cap: int) -> Dict[str, Any]:
    cards = corpus.default_corpus().cards
    # pass 1: links per light on the drawable plane. Not deduped (a link held on both cards counts
    # twice): it only ranks the sample, and a pair set over the whole keeping would cost the box
    # hundreds of MB. The lines themselves (pass 2) are deduped.
    degree: Counter = Counter()
    for cid, c in cards.items():
        if not corpus.is_public(c):
            continue
        for a, b, _k, _s in _links_of(cid, c):
            if _drawable(cards, a) and _drawable(cards, b):
                degree[a] += 1
                degree[b] += 1

    # the sample: each layer in turn gives its next most-linked light, until the cap
    by_layer: Dict[str, List[str]] = defaultdict(list)
    for cid in degree:
        by_layer[layer_of(cards[cid])].append(cid)
    layer_totals = {k: len(v) for k, v in by_layer.items()}
    for v in by_layer.values():
        v.sort(key=lambda x: (-degree[x], x))
    chosen: List[str] = []
    idx = {k: 0 for k in by_layer}
    while len(chosen) < cap and any(idx[k] < len(by_layer[k]) for k in by_layer):
        for k in LAYER_KEYS:
            if k in by_layer and idx[k] < len(by_layer[k]) and len(chosen) < cap:
                chosen.append(by_layer[k][idx[k]])
                idx[k] += 1
    pos = {cid: i for i, cid in enumerate(chosen)}

    # pass 2: the lines among the sample only
    lines: List[List[Any]] = []
    kinds: List[str] = []
    kind_ix: Dict[str, int] = {}
    seen2 = set()
    for cid, c in cards.items():
        if not corpus.is_public(c):
            continue
        for a, b, k, _s in _links_of(cid, c):
            ia, ib = pos.get(a), pos.get(b)
            if ia is None or ib is None:
                continue
            key = (ia, ib) if ia < ib else (ib, ia)
            if key in seen2:
                continue
            seen2.add(key)
            if k not in kind_ix:
                kind_ix[k] = len(kinds)
                kinds.append(k)
            lines.append([ia, ib, kind_ix[k]])

    # lights: [id, title, layer, book, chapter, verse, degree, by]   by: "own" | "links" | ""
    refs = [ref_of(cards[cid]) for cid in chosen]
    nbr_books: Dict[int, Counter] = defaultdict(Counter)
    for ia, ib, _k in lines:
        if refs[ib]:
            nbr_books[ia][refs[ib][0]] += 1
        if refs[ia]:
            nbr_books[ib][refs[ia][0]] += 1
    lights = []
    for i, cid in enumerate(chosen):
        c = cards[cid]
        r = refs[i]
        if r:
            b, ch, vs, by = r[0], r[1], r[2], "own"
        elif nbr_books.get(i):
            # the most-linked book; ties go to the earlier book, so the answer is the same every build
            b = min(nbr_books[i].items(), key=lambda kv: (-kv[1], kv[0]))[0]
            ch, vs, by = 0, 0, "links"
        else:
            b, ch, vs, by = 0, 0, 0, ""
        lights.append([cid, (c.get("title") or cid)[:120], layer_of(c), b, ch, vs, degree[cid], by])

    return {
        "scope": "sky",
        "lights": lights,
        "lines": lines,
        "line_kinds": kinds,
        "layers": [{"key": k, "label": label, "shown": sum(1 for l in lights if l[2] == k),
                    "linked": layer_totals.get(k, 0)} for k, label, _s in _LAYERS],
        "books": [{"n": n, "name": BOOK_NAMES[n]} for n in range(1, 67)],
        "parts": [{"key": k, "label": label, "from": a, "to": z} for k, label, a, z in PARTS],
        "shown": len(lights),
        "linked_total": len(degree),
        "cap": cap,
        "means": {
            "lights": "[id, title, layer, book, chapter, verse, links, by] — by 'own' is the card's own "
                      "reference; 'links' is the book its lines point at most; '' is no book",
            "lines": "[from, to, kind] by index into lights and line_kinds; every line is a link the "
                     "keeping holds (a connection card or a card's own link). The structural skeleton "
                     "(member_of/part_of/…) is not drawn.",
            "shown": "lights in this sample — the most-linked of each layer in turn, up to cap",
            "linked_total": "every public card with at least one drawable line",
        },
    }


def sky(cap: int = DEFAULT_CAP) -> Dict[str, Any]:
    try:
        cap = int(cap)
    except (TypeError, ValueError):
        cap = DEFAULT_CAP
    cap = max(1, min(cap, MAX_CAP))
    if cap not in _CACHE:
        with _LOCK:
            if cap not in _CACHE:
                _CACHE.clear()  # one sample at a time: the box's memory is the limit
                _CACHE[cap] = _build(cap)
    return _CACHE[cap]


def reset() -> None:
    _CACHE.clear()


def light(card_id: str, limit: int = _LIGHT_LINK_CAP) -> Optional[Dict[str, Any]]:
    """One light: its reference (if it carries one) and its own lines with the seal of each.
    Lines held on OTHER cards that point here are found through the sky's sample only."""
    cards = corpus.default_corpus().cards
    cid = (card_id or "").strip()
    c = cards.get(cid)
    if not c or not _drawable(cards, cid):
        return None
    out: List[Dict[str, Any]] = []
    seen = set()

    def add(other: str, kind: str, seal: str, direction: str) -> None:
        if other in seen or not _drawable(cards, other):
            return
        seen.add(other)
        oc = cards[other]
        r = ref_of(oc)
        out.append({"id": other, "title": oc.get("title") or other, "layer": layer_of(oc),
                    "kind": kind, "seal": seal, "direction": direction,
                    "ref": ref_text(*r) if r else ""})

    for a, b, k, s in _links_of(cid, c):
        add(b, k, s, "out")
    # lines held by other cards, as far as the sky's sample knows them
    for sk in list(_CACHE.values()):
        ids = [l[0] for l in sk["lights"]]
        if cid in ids:
            i = ids.index(cid)
            for ia, ib, ki in sk["lines"]:
                if i in (ia, ib):
                    other = ids[ib if ia == i else ia]
                    add(other, sk["line_kinds"][ki], "", "in")
    total = len(out)
    r = ref_of(c)
    return {"scope": "light", "id": cid, "title": c.get("title") or cid, "layer": layer_of(c),
            "shelf": c.get("shelf") or "", "ref": ref_text(*r) if r else "",
            "body": (c.get("body") or "")[:600], "links": out[:max(1, min(limit, 400))], "total": total}


def path(a: str, b: str, cap: int = DEFAULT_CAP) -> Dict[str, Any]:
    """The shortest chain of lines joining two lights in the sky (breadth-first; ties go to the
    earlier-sampled light, so the same two lights always give the same chain)."""
    sk = sky(cap)
    ids = [l[0] for l in sk["lights"]]
    pos = {cid: i for i, cid in enumerate(ids)}
    if a not in pos or b not in pos:
        missing = [x for x in (a, b) if x not in pos]
        return {"scope": "path", "found": False, "chain": [], "why": "not in this sky", "missing": missing}
    adj: Dict[int, List[Tuple[int, int]]] = defaultdict(list)
    for ia, ib, k in sk["lines"]:
        adj[ia].append((ib, k))
        adj[ib].append((ia, k))
    for v in adj.values():
        v.sort()
    start, goal = pos[a], pos[b]
    prev: Dict[int, Tuple[int, int]] = {start: (-1, -1)}
    q = deque([start])
    while q and goal not in prev:
        u = q.popleft()
        for v, k in adj.get(u, ()):
            if v not in prev:
                prev[v] = (u, k)
                q.append(v)
    if goal not in prev:
        return {"scope": "path", "found": False, "chain": [], "why": "no chain of lines joins them in this sky"}
    chain = []
    u = goal
    while u != -1:
        p, k = prev[u]
        chain.append({"index": u, "id": ids[u], "title": sk["lights"][u][1],
                      "via": sk["line_kinds"][k] if k >= 0 else ""})
        u = p
    chain.reverse()
    return {"scope": "path", "found": True, "chain": chain, "hops": len(chain) - 1}

