#!/usr/bin/env python3
"""WHAT EACH FACE GATHERS — one source tree on one keeping, and the comparison of two.

    python tools/face_gathers.py walk [--src DIR] [--asks FILE] [--arm NAME]    # prints one GATHERS_JSON line
    python tools/face_gathers.py compare FILE [FILE ...]                        # reads those lines, prints what changed

WHY THIS EXISTS. On 2026-12-01 a change to what the faces gather (card paths) was measured on a laptop
keeping, where every shelf is held in memory: the Shepherd changed on 5 of 42 questions. Shipped, and
measured on the box, it changed on 16 of 42 — and led "is it a sin to doubt" with a creed whose "without
doubt he shall perish" had matched the word. On the box the large shelves are frozen, and a short card held
in memory that carries the question's words outranks them. The laptop cannot see that. It was rolled back
the same night.

So a change to what a search returns is read AT THE BOX'S SHAPE before it is put to anyone. This file is the
reading: for each question and each face the question is labelled for, it asks the face to gather exactly as
it would for a person, and writes down the cards — and what the face SAYS it found: the line its voice names
the found card in, or that it said its gap (2026-12-07, plan A7: a change to which card the voice names leaves
every page as it was, and a reading of the pages alone would call it no change at all). Run once per source tree — the code as it stands, and the
same code with the candidate files laid over it — and the two lines are compared. tools/compare_ship.sh runs
both arms on the box (never deploying anything) and hands the lines back here.

WHAT IT DOES NOT SAY. "Changed" means the cards a face gathered, or the card it names as found, differ between
the two trees. It does not say which is better. Nothing here grades an answer; the lists are printed so a person can read them.

IT IS READ-ONLY. Before anything is imported from the engine, in this process only:
  * the trail is off (a search deposits pheromone when stigmergy is on) and so is the load a served face
    records — the same two levers tools/village_round.py stands down;
  * the keeping's load cache is off. That cache is keyed on the engine's own source, so an arm built from
    another tree would write a second cache file and prune the first.
The gathering is CALLED, not copied: faces.compose runs with a search that only records what it was asked
and what came back; discern and the faculties are stood down because nothing here reads them. The search is
made the way the ENGINE makes it when the trail is on — the ranker itself at the asked limit, no radix cache
— so the page is the page a person is served, less the trail's boost.

THE ANSWER CAN VARY WITH THE HASH SEED until the subject seat breaks its ties by rule. Run each arm at a
fixed PYTHONHASHSEED and compare like with like; `compare` reports, per tree, how many questions differ
between seeds, so a seed's flip is never read as the change's.

Exit 0 the walk was made, or the comparison printed · 2 it refused (no questions, a question labelled for a
face that does not exist, fewer than two trees to compare, trees that were asked different questions).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
ASKS = ROOT / "eval" / "face_routes.json"
MARK = "GATHERS_JSON "
GAP = "(the gap: it names no card as found)"
TITLE = 60                  # characters of a card's title kept in a line

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass


class Refusal(Exception):
    """The walk or the comparison cannot be made truthfully. Said out loud; the exit code says so."""


def lay_no_trail() -> None:
    """Switch off, in this process only, what a walk would mark or write: the pheromone a search deposits,
    the load a served face records, and the keeping's load cache."""
    os.environ["CONCORDANCE_STIGMERGY"] = "0"
    os.environ["CONCORDANCE_ALLOCATION"] = "0"
    os.environ["CONCORDANCE_CORPUS_CACHE"] = "0"


def asks(path: Path) -> List[Tuple[str, str]]:
    """The questions, as (face id, text), in the file's own order. Two shapes are read: the village's given
    questions {"routes": [{"text", "faces": [ids]}]} and a plain plan {face id: [texts]}. Ours, never a
    visitor's words."""
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    out: List[Tuple[str, str]] = []
    if isinstance(doc, dict) and isinstance(doc.get("routes"), list):
        for r in doc["routes"]:
            if isinstance(r, dict) and str(r.get("text") or "").strip():
                out += [(str(f), str(r["text"])) for f in (r.get("faces") or [])]
    elif isinstance(doc, dict):
        for fid, texts in doc.items():
            if isinstance(texts, list):
                out += [(str(fid), str(t)) for t in texts if str(t or "").strip()]
    if not out:
        raise Refusal(f"{path} holds no question labelled for a face")
    return out


def _hit(h: dict) -> List[Any]:
    return [h.get("id"), h.get("shelf"), str(h.get("title") or "")[:TITLE], h.get("via")]


def walk(pairs: Iterable[Tuple[str, str]], compose_fn: Callable[..., Dict[str, Any]],
         search_fn: Callable[..., List[dict]], walk_fn: Optional[Callable[[str], List[str]]] = None,
         clock: Callable[[], float] = time.perf_counter) -> List[Dict[str, Any]]:
    """One record per (face, question): every search the face made, in order, with what came back and how
    long it took. A face that raises is RECORDED as having raised — in a comparison that is a finding."""
    out: List[Dict[str, Any]] = []
    for fid, text in pairs:
        rec: Dict[str, Any] = {"face": fid, "q": text, "calls": []}

        def recording(q: str, shelves: Any = None, limit: int = 6, also: Any = None, _rec: dict = rec) -> List[dict]:
            t = clock()
            # a search with no walked cards is called exactly as it always was
            hits = (search_fn(q, shelves=shelves, limit=limit, also=also) if also
                    else search_fn(q, shelves=shelves, limit=limit)) or []
            _rec["calls"].append({"scoped": shelves is not None, "also": len(also or ()),
                                  "ms": round((clock() - t) * 1000, 1),
                                  "hits": [_hit(h) for h in hits if isinstance(h, dict)]})
            return hits

        t0 = clock()
        try:
            served = compose_fn(fid, text, search_fn=recording, discern_fn=lambda _t: None,
                                faculty_fn=lambda _f, _t: None,
                                **({"walk_fn": walk_fn} if walk_fn is not None else {}))
            rec["kind"] = served.get("kind")
            voice = served.get("voice") or {}
            if voice.get("found") or voice.get("gap"):
                rec["says"] = voice.get("found") or GAP     # what the face names as found, or that it said its gap
            if served.get("error"):
                rec["error"] = str(served.get("error"))
            if served.get("walked"):
                rec["walked"] = served.get("walked")
            asked = (served.get("context") or {}).get("asked")
            if asked is not None and asked != text:
                rec["asked"] = asked               # what the keeping was asked, where it is not the person's words
        except Exception as e:  # noqa: BLE001 — recorded, never swallowed into "served"
            rec["raised"] = f"{type(e).__name__}: {e}"
        rec["ms"] = round((clock() - t0) * 1000, 1)
        out.append(rec)
    return out


def served(rec: Dict[str, Any]) -> List[List[Any]]:
    """The page a face serves: its own shelves' cards, or the whole keeping's when its own came back empty."""
    calls = rec.get("calls") or []
    for c in calls:
        if c.get("hits"):
            return c["hits"]
    return []


def _key(rec: Dict[str, Any]) -> Tuple[Any, ...]:
    return (rec.get("kind"), bool(rec.get("raised")), tuple(h[0] for h in served(rec)), rec.get("says"))


def read(lines: Iterable[str]) -> List[Dict[str, Any]]:
    """Every GATHERS line in a stream; whatever else the stream holds is passed over."""
    out = []
    for line in lines:
        if line.startswith(MARK):
            out.append(json.loads(line[len(MARK):]))
    return out


def compare(arms: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Two trees, seed by seed. The first tree named is the one compared FROM."""
    names: List[str] = []
    for a in arms:
        if a.get("arm") not in names:
            names.append(a.get("arm"))
    if len(names) != 2:
        raise Refusal(f"a comparison is between two trees; these lines name {len(names)}: {names}")
    old, new = names
    by: Dict[Tuple[str, str], Dict[str, Any]] = {(a["arm"], str(a.get("seed"))): a for a in arms}
    seeds = [s for s in dict.fromkeys(str(a.get("seed")) for a in arms) if (old, s) in by and (new, s) in by]
    if not seeds:
        raise Refusal("no seed was run on both trees")
    rep: Dict[str, Any] = {"old": old, "new": new, "seeds": [], "varies": {}}
    for s in seeds:
        A, B = by[(old, s)]["asks"], by[(new, s)]["asks"]
        if [(r["face"], r["q"]) for r in A] != [(r["face"], r["q"]) for r in B]:
            raise Refusal(f"at seed {s} the two trees were not asked the same questions")
        faces: Dict[str, Dict[str, int]] = {}
        changed = []
        for a, b in zip(A, B):
            f = faces.setdefault(a["face"], {"asks": 0, "changed": 0})
            f["asks"] += 1
            if _key(a) != _key(b):
                f["changed"] += 1
                changed.append({"face": a["face"], "q": a["q"], "old": a, "new": b})
        rep["seeds"].append({"seed": s, "asks": len(A), "changed": changed, "faces": faces,
                             "raised": {old: sum(1 for r in A if r.get("raised")),
                                        new: sum(1 for r in B if r.get("raised"))},
                             "ms": {old: round(sum(r.get("ms") or 0 for r in A)),
                                    new: round(sum(r.get("ms") or 0 for r in B))}})
    for name in names:                                  # the seed's own share, tree by tree
        runs = [by[(name, s)]["asks"] for s in seeds]
        if len(runs) > 1:
            rep["varies"][name] = sum(1 for recs in zip(*runs) if len({_key(r) for r in recs}) > 1)
    return rep


def _page(rec: Dict[str, Any]) -> str:
    if rec.get("raised"):
        return "RAISED " + str(rec["raised"])[:90]
    if rec.get("kind") == "crisis":
        return "(the crisis gate took it)"
    return " | ".join(f"{h[1]}: {h[2][:34]}" for h in served(rec)) or "(nothing)"


def show(rep: Dict[str, Any]) -> None:
    old, new = rep["old"], rep["new"]
    print(f"WHAT EACH FACE GATHERS — {old} against {new}")
    print("  read-only: no trail laid, no load recorded, no cache written; nothing here grades an answer")
    for s in rep["seeds"]:
        print(f"\n  seed {s['seed']}: {s['asks']} questions, {len(s['changed'])} changed"
              f" · raised {old} {s['raised'][old]}, {new} {s['raised'][new]}"
              f" · {old} {s['ms'][old]} ms, {new} {s['ms'][new]} ms")
        for fid, f in s["faces"].items():
            if f["changed"]:
                print(f"    {fid:22s} {f['changed']} of {f['asks']}")
        still = sum(f["asks"] for f in s["faces"].values() if not f["changed"])
        print(f"    {sum(1 for f in s['faces'].values() if not f['changed'])} faces unchanged on all {still} of their questions")
        for c in s["changed"]:
            print(f"\n    [{c['face']}] {c['q']!r}")
            if c["new"].get("asked"):
                print(f"      asked the keeping: {c['new']['asked']!r}")
            for w in c["new"].get("walked") or []:
                print(f"      walked {w}")
            print(f"      {old}: {_page(c['old'])}")
            print(f"      {new}: {_page(c['new'])}")
            if c["old"].get("says") != c["new"].get("says"):
                print(f"      {old} says: {str(c['old'].get('says') or '-')[:150]}")
                print(f"      {new} says: {str(c['new'].get('says') or '-')[:150]}")
    for name, n in rep["varies"].items():
        print(f"\n  between seeds, {name} differs on {n} question(s)"
              + ("" if not n else " — a seed's flip, not the change's; compare like with like"))
    print("\n  'changed' means the cards, or the card the face names as found, differ. Which serves a person better"
          " is a person's reading.")


def _live(src: Path) -> Tuple[Callable[..., Dict[str, Any]], Callable[..., List[dict]],
                               Optional[Callable[[str], List[str]]], set, str, str]:
    """The engine in `src`, as this process finds it: the face composer, the search the engine makes with the
    trail on (the ranker at the asked limit), the path walk where the tree has one, and the face ids."""
    sys.path.insert(0, str(src))
    from concordance import corpus, faces
    cp = corpus.default_corpus()
    ranker = getattr(corpus, "_search_impl", None)

    def search(q: str, shelves: Any = None, limit: int = 6, also: Any = None) -> List[dict]:
        path = {"also": frozenset(also)} if (also and shelves is not None) else {}
        if ranker is None:
            return corpus.search(q, limit=limit, shelves=shelves, **path)
        return ranker(cp, q, limit, True, shelves, **path)

    tree = "/".join(Path(corpus.__file__).resolve().parts[-4:-1])
    return (faces.compose, search, getattr(faces, "_walk", None), set(faces.faces()),
            "ranker" if ranker is not None else "cached", tree)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="What each face gathers, and what a change does to it.")
    sub = ap.add_subparsers(dest="verb", required=True)
    w = sub.add_parser("walk", help="ask every face its questions; print one GATHERS_JSON line")
    w.add_argument("--src", default=str(ROOT / "src"), help="the source tree to import the engine from")
    w.add_argument("--asks", default=str(ASKS), help="the questions (default: the village's given questions)")
    w.add_argument("--arm", default="tree", help="the name this tree goes by in the comparison")
    c = sub.add_parser("compare", help="read GATHERS_JSON lines from files; print what changed")
    c.add_argument("files", nargs="+")
    args = ap.parse_args(argv)

    try:
        if args.verb == "compare":
            lines: List[str] = []
            for f in args.files:
                with open(f, encoding="utf-8", errors="replace") as fh:
                    lines += fh.read().splitlines()
            show(compare(read(lines)))
            return 0
        lay_no_trail()                      # before the engine is imported, and before anything is asked
        pairs = asks(Path(args.asks))
        compose_fn, search_fn, walk_fn, known, how, tree = _live(Path(args.src))
        strangers = sorted({f for f, _t in pairs if f not in known})
        if strangers:
            raise Refusal(f"a question is labelled for a face that does not exist: {strangers}")
        recs = walk(pairs, compose_fn, search_fn, walk_fn)
    except Refusal as e:
        print(f"face_gathers: refused: {e}", file=sys.stderr)
        return 2
    try:
        import resource
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
    except Exception:  # noqa: BLE001 — no such module off POSIX
        rss = None
    print(MARK + json.dumps({"arm": args.arm, "seed": os.environ.get("PYTHONHASHSEED"), "search": how,
                             "tree": tree, "has_walk": walk_fn is not None, "max_rss_mb": rss, "asks": recs},
                            ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
