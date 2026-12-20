"""HERE — every layer of the project at one passage (GET /here?ref=).

Matt, 2026-12-18: "How do we connect the different tools into one cohesive thing?" The tools already share one
address, the verse: a sky level carries a verse, a place carries verses, the faces draw on Scripture shelves.
This module adds no store and no new data. It reads the passage once and asks each layer what it holds there:

  land     the places the passage names (by name, in its words) or that carry this passage (bible_places.PLACES),
           each with its status, and an earth.google.com link where it has coordinates (a disputed place's are its
           traditional site, and it stays marked disputed with its candidates)
  sky      the stops of the levels tour (music.tour) and of "The word that rang" (resonance.stops) whose verse
           is in this chapter, each with the sky page that opens it
  village  the face whose scope the passage's words fit best (faces.route); none when nothing fits
  check    the passage's own text, which the page can hand to the checker

What it does not do: decide what a passage means, or place an event the record does not place. A place named in
the words is listed as named; a disputed place keeps its candidates and gets no pin.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

_REF = re.compile(r"^\s*((?:[1-3]\s*)?[A-Za-z][A-Za-z ]*?)\s+(\d+)(?::(\d+)(?:\s*-\s*(\d+))?)?\s*$")
_EARTH = "https://earth.google.com/web/@{lat},{lon},800a,6000d,35y,0h,0t,0r"


def book_chapter(ref: str) -> Optional[Tuple[str, int]]:
    """(book, chapter) of a reference, book case-folded with single spaces; None when it does not parse."""
    m = _REF.match(ref or "")
    if not m:
        return None
    return re.sub(r"\s+", " ", m.group(1)).strip().lower(), int(m.group(2))


def _same_chapter(a: str, b: str) -> bool:
    x, y = book_chapter(a), book_chapter(b)
    return x is not None and x == y


def earth_link(lat: float, lon: float) -> str:
    return _EARTH.format(lat=lat, lon=lon)


def _names(name: str) -> List[str]:
    """The ways a place's name is written in the text: "Mount Sinai (Horeb)" -> Mount Sinai, Horeb, Sinai."""
    out = [name]
    m = re.match(r"^(.*?)\s*\((.*)\)\s*$", name)
    if m:
        out = [m.group(1), m.group(2)]
    out += [n[len("Mount "):] for n in out if n.startswith("Mount ")]
    return [n for n in out if len(n) > 2]


def land(ref: str, text: str) -> List[Dict[str, Any]]:
    from . import bible_places
    out = []
    for p in bible_places.PLACES:
        named = any(re.search(r"\b" + re.escape(n) + r"\b", text or "") for n in _names(p["name"]))
        carries = [r for r in p.get("refs") or [] if _same_chapter(r, ref)]
        if not (named or carries):
            continue
        row = {"name": p["name"], "status": p["status"], "why": "named in the passage" if named else
               "this chapter is one of its verses", "refs": p.get("refs") or []}
        if p["status"] in ("located", "disputed") and p.get("lat") is not None:
            # a disputed place's coordinates are its long-standing traditional site (bible_places says so); the
            # row stays marked disputed and carries its candidates, so the pin never reads as settled
            row.update(lat=p["lat"], lon=p["lon"], earth=earth_link(p["lat"], p["lon"]))
        if p.get("candidates"):
            row["candidates"] = p["candidates"]
        out.append(row)
    return out


def sky(ref: str) -> List[Dict[str, Any]]:
    from . import music, resonance
    out = []
    t = music.tour()
    for s in t.get("stops") or []:
        if _same_chapter(s.get("ref") or "", ref):
            out.append({"ref": s["ref"], "walk": t.get("name"), "stop": s.get("label"), "open": "/sky.html#tour"})
    if _same_chapter(t.get("closing_ref") or "", ref):
        out.append({"ref": t["closing_ref"], "walk": t.get("name"), "stop": "What repeats", "open": "/sky.html#tour"})
    for s in resonance.stops():
        if _same_chapter(s.get("ref") or "", ref):
            out.append({"ref": s["ref"], "walk": "The word that rang", "stop": s.get("theme"), "open": "/sky.html"})
    return out


def village(text: str) -> Optional[Dict[str, Any]]:
    from . import faces
    fid = faces.route(text or "")
    if not fid:
        return None
    f = faces.faces().get(fid) or {}
    # The words of the passage that tripped the face, not its whole scope list: the scope is the router's keyword
    # table, and shown to a reader it read as an internal dump (outside review, 2026-12-20, Psalm 19:1).
    low = " " + (text or "").lower() + " "
    toks = set(re.findall(r"[a-z']+", low))
    words = [s for s in f.get("scope") or [] if (s in low if " " in s else s in toks)]
    return {"id": fid, "name": f.get("name", fid), "words": words[:5]}


def here(ref: str, read=None) -> Dict[str, Any]:
    """Every layer at one passage. `read` is scripture.read_passage (injectable for tests)."""
    if read is None:
        from .verifiers import scripture
        read = scripture.read_passage
    p = read(ref)
    if (p or {}).get("status") != "ok" or not p.get("verses"):
        return {"ref": ref, "status": (p or {}).get("status") or "not_found", "detail": (p or {}).get("detail", "")}
    text = " ".join(v.get("text") or "" for v in p["verses"])
    at = p.get("ref") or ref
    return {"ref": at, "status": "ok", "verses": len(p["verses"]),
            "land": land(at, text), "sky": sky(at), "village": village(text), "check": {"text": text[:20000]},
            "means": "Each layer says what it holds at this passage. An empty layer holds nothing here yet; it is "
                     "not hidden. Places named in the words are listed as named, not as where the event happened."}


__all__ = ["here", "land", "sky", "village", "book_chapter", "earth_link"]
