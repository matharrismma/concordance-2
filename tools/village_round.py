#!/usr/bin/env python3
"""THE VILLAGE ROUND — walk the village with its own questions and say which face is hungry.

    PYTHONPATH=src python tools/village_round.py             # walk, print, write nothing
    PYTHONPATH=src python tools/village_round.py --record    # also write data/village.json + one history line

WHY THIS EXISTS. Matt, 2026-12-01: "look at hive and village. How do we integrate the two?" Measured that
day, they did not touch. The village (src/concordance/faces.py, eighteen faces) is where a need SHOWS: a
person asks, a face looks through its own shelves, and comes up short. The hive (tools/hive_cycle.py) is
what FILLS a need: it digs the want list, proposes connections, grows the keeping. Nothing carried a need
from one to the other — no hive step named a face, and no face named the want list. The Counsel looked
through shelves holding 9 cards of 924,769; eight of the fifty-nine shelf names the faces use held none.

So this is the first joint, and only the first: it makes the village the hive's MAP. It decides nothing.

WHAT IT DOES. It takes the village's own GIVEN questions (eval/face_routes.json — ours, written and
labelled by hand; never a visitor's words) and, for every question and every face that question is
labelled for, asks the face to gather exactly as it would for a person. The gathering is CALLED, not
copied: faces.compose runs with a search that only counts what it was asked and what came back. Then it
reads the shelf counts and writes one ledger line per face.

WHAT THE COLUMNS MEAN, and what they do not:

    own         the face's own shelves returned at least one card the question's words reached
    meaning     its own shelves returned cards only through the meaning supplement (via="meaning")
    fell back   its own shelves returned nothing, and the whole keeping returned something
    nothing     neither returned anything — an honest gap
    crisis      the crisis gate took the question first; the face never gathered, which is right

NONE OF THESE GRADES AN ANSWER. "own" says a card came back, not that it answers the question — on
2026-11-23 the faces routed right three times in three and said the wrong thing all three times. A count
of returned cards cannot see that, and a number that cannot tell an answer from a card must not be read
as one. This is a map of where the shelves are thin. Whether a full shelf SERVES is a person's reading.

IT IS READ-ONLY, by construction and by test (tests/test_village_round.py):
  * it opens no want. The want list takes an explicit human ask and nothing else (wants.py); a worker
    that filed a want on a battery's behalf would be a machine speaking for a person. It imports no
    module that can write the keeping, the ledger, the seals or the want list;
  * it lays no trail. A search deposits pheromone when stigmergy is on, and the hive's workers inherit
    the box's switches — so the trail and the load tally are switched off IN THIS PROCESS before anything
    is asked. The ranking it reads is therefore the box's without the trail's boost, which reorders
    within a tier and cannot change whether a shelf answered at all;
  * its only write is its own report, and only with --record.
Like every hive worker it loads the keeping, and so may refresh the keeping's load cache.

CARD PATHS, AND THEIR DRIFT. A face may also draw on a card path — a call number naming a box
(`codex.creeds`). The round walks each path with the keeping's own walk and writes how many cards it holds. A
path that holds none is a DEAD PATH and is reported beside the dead shelf names, because a path can rot exactly
as those eight shelf names did. `by path` counts the questions on which a walked card was among what the face
gathered — again a count of cards that came back, never a grade.

THREE STATES, NEVER TWO. A face with no question to its name, or whose every question went to the crisis
gate, is UNMEASURED — not fed and not hungry. And a round that cannot run REFUSES rather than print a tidy
table: no questions, an empty keeping, a question labelled for a face that does not exist, a search that
raised. Exit 0 the round was walked · 2 it refused. Hunger is not a failure; it never exits 1.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass

BATTERY = ROOT / "eval" / "face_routes.json"
OWN, MEANING, FELL_BACK, NOTHING, CRISIS = "own", "meaning", "fell_back", "nothing", "crisis"
OUTCOMES = (OWN, MEANING, FELL_BACK, NOTHING, CRISIS)
SUMMARY_WIDTH = 108          # the hive copies a worker's last line into its log and cuts it at 110; it is
                             # printed here behind a two-space indent, like every line of the report

SearchFn = Callable[..., List[dict]]


class Refusal(Exception):
    """The round cannot be walked truthfully. Said out loud, and the exit code says so."""


def lay_no_trail() -> None:
    """Switch off, in this process only, the two levers a walk would mark: the pheromone a search
    deposits, and the load a served face records. The hive hands its workers the box's switches, ON."""
    os.environ["CONCORDANCE_STIGMERGY"] = "0"
    os.environ["CONCORDANCE_ALLOCATION"] = "0"


def questions(path: Path = BATTERY) -> List[Dict[str, Any]]:
    """The village's given questions: [{"text", "faces": [face ids]}]. Ours, never a visitor's."""
    with open(path, encoding="utf-8") as fh:
        rows = json.load(fh).get("routes") or []
    return [{"text": str(r.get("text") or ""), "faces": [str(f) for f in (r.get("faces") or [])]}
            for r in rows if isinstance(r, dict) and str(r.get("text") or "").strip()]


WalkFn = Callable[[str], List[str]]


def gathering(face_id: str, text: str, search_fn: SearchFn,
              crisis_fn: Optional[Callable[[str], bool]] = None,
              walk_fn: Optional[WalkFn] = None,
              title_fn: Optional[Callable[[str], str]] = None) -> Tuple[str, int]:
    """How one face's gathering went for one question, and how many of the cards it gathered came by a card
    path — by CALLING the face, never by restating it.

    faces.compose strips the ask, walks the face's card paths, scopes the search to its shelves with the
    walked cards beside them, and falls back to the whole keeping when that returns nothing. Those rules live
    there; if one changes, this follows. Only the search is wrapped, to count; the walk is handed straight
    through; discern and the faculties are stood down because nothing here reads them."""
    from concordance import faces
    calls: List[Tuple[bool, int, int]] = []        # (scoped to the face's shelves?, hits, of which by meaning)

    def counting(q: str, shelves: Any = None, limit: int = 6, also: Any = None) -> List[dict]:
        # the walked cards ride the face's own search; a search with no walk is called exactly as it was
        hits = (search_fn(q, shelves=shelves, limit=limit, also=also) if also
                else search_fn(q, shelves=shelves, limit=limit)) or []
        calls.append((shelves is not None, len(hits),
                      sum(1 for h in hits if isinstance(h, dict) and h.get("via") == "meaning")))
        return hits

    served = faces.compose(face_id, text, search_fn=counting, crisis_fn=crisis_fn,
                           discern_fn=lambda _t: None, faculty_fn=lambda _f, _t: None,
                           **({"walk_fn": walk_fn} if walk_fn is not None else {}),
                           **({"title_fn": title_fn} if title_fn is not None else {}))
    if served.get("kind") == "crisis":
        return CRISIS, 0
    if served.get("error") or not calls or not calls[0][0]:
        raise Refusal(f"{face_id} did not gather the way this round reads it: "
                      f"{served.get('error') or 'no scoped search was made'}")
    by_path = sum(int(w.get("gathered") or 0) for w in (served.get("walked") or []) if isinstance(w, dict))
    _scoped, n, by_meaning = calls[0]
    if n:
        return (MEANING if by_meaning == n else OWN), by_path
    return (FELL_BACK if (len(calls) > 1 and calls[1][1]) else NOTHING), by_path


def gather(face_id: str, text: str, search_fn: SearchFn,
           crisis_fn: Optional[Callable[[str], bool]] = None,
           walk_fn: Optional[WalkFn] = None) -> str:
    """How one face's gathering went for one question (see `gathering`)."""
    return gathering(face_id, text, search_fn, crisis_fn, walk_fn)[0]


def _on_path(walk_fn: Optional[WalkFn], path: str) -> Optional[int]:
    """How many cards a path holds, by the walk handed in. None when there is no walk, or it could not be
    made — which is NOT the same as zero: a path nobody walked is unread, not dead."""
    if walk_fn is None:
        return None
    try:
        return len(walk_fn(path) or [])
    except Exception:  # noqa: BLE001
        return None


def walk(rows: List[Dict[str, Any]], registry: Dict[str, Dict[str, Any]], by_shelf: Dict[str, int],
         search_fn: SearchFn, crisis_fn: Optional[Callable[[str], bool]] = None,
         walk_fn: Optional[WalkFn] = None,
         title_fn: Optional[Callable[[str], str]] = None) -> Dict[str, Any]:
    """The round itself, pure but for the searches it is handed. Raises Refusal when it cannot be true."""
    from concordance import faces
    from check_deck_coverage import coverage      # the one dead-shelf-name rule, already kept for the decks

    cards = sum(int(n or 0) for n in by_shelf.values())
    if not rows:
        raise Refusal("no questions were given: a round with nothing to ask is not a round")
    if cards <= 0:
        raise Refusal("the keeping holds no cards here: every face would read as starving, and none is")
    strangers = sorted({f for r in rows for f in r["faces"]} - set(registry))
    if strangers:
        raise Refusal(f"the questions are labelled for faces that do not exist: {strangers}")

    ledger: Dict[str, Dict[str, Any]] = {}
    for fid, f in registry.items():
        shelves = sorted(f.get("shelves") or [])
        counts = {s: int(by_shelf.get(s, 0) or 0) for s in shelves}
        paths = {p: _on_path(walk_fn, p) for p in (f.get("paths") or [])}
        ledger[fid] = {"id": fid, "name": f.get("name") or fid, "cards": sum(counts.values()),
                       "shelves": counts, "dead_shelf_names": [s for s in shelves if not counts[s]],
                       "paths": paths, "dead_paths": [p for p, n in paths.items() if n == 0], "by_path": 0,
                       "asked": 0, "seated": 0, "led": 0, **{o: 0 for o in OUTCOMES}}

    walked: List[Dict[str, Any]] = []
    for r in rows:
        scores = faces._scores(r["text"])
        top = max(scores.values()) if scores else 0
        tier = sorted(fid for fid, sc in scores.items() if top > 0 and sc == top)
        outcomes: Dict[str, str] = {}
        for fid in r["faces"]:
            line = ledger[fid]
            line["asked"] += 1
            line["seated"] += 1 if scores.get(fid, 0) > 0 else 0     # the Conductor could seat it at all
            line["led"] += 1 if fid in tier else 0                    # ... and it would lead
            outcomes[fid], came_by_path = gathering(fid, r["text"], search_fn, crisis_fn, walk_fn, title_fn)
            line[outcomes[fid]] += 1
            line["by_path"] += 1 if came_by_path else 0
        walked.append({"text": r["text"], "labelled": list(r["faces"]), "top_tier": tier, "gathered": outcomes})

    for line in ledger.values():
        heard = line["asked"] - line[CRISIS]            # questions on which the face actually gathered
        line["measured"] = heard > 0
        line["unfed"] = (line[FELL_BACK] + line[NOTHING]) if heard else None
        line["unfed_share"] = round(line["unfed"] / heard, 4) if heard else None

    def hunger(line: Dict[str, Any]) -> Tuple:
        # the measured before the unmeasured; then the largest share of questions its own shelves did
        # not meet; then the thinnest shelves; then a stable name — never the order of a dict
        return (0 if line["measured"] else 1, -(line["unfed_share"] or 0.0), line["cards"], line["id"])

    order = sorted(ledger.values(), key=hunger)
    hungry = [ln for ln in order if ln["measured"] and ln["unfed"]]
    cover = coverage(by_shelf, {s for f in registry.values() for s in (f.get("shelves") or [])})
    unseen = cover["unrouted_content_shelves"]
    return {
        "at": int(time.time()),
        "keeping": {"cards": cards, "shelves": sum(1 for n in by_shelf.values() if int(n or 0) > 0)},
        "questions": len(rows),
        "asked": sum(ln["asked"] for ln in order),
        "totals": {o: sum(ln[o] for ln in order) for o in OUTCOMES},
        "seated": sum(ln["seated"] for ln in order),
        "hungriest": hungry[0]["id"] if hungry else None,
        "unmeasured": [ln["id"] for ln in order if not ln["measured"]],
        "dead_shelf_names": cover["dead_deck_shelves"],
        "dead_paths": sorted({p for ln in order for p in ln["dead_paths"]}),
        "shelves_no_face_names": {"shelves": len(unseen), "cards": sum(int(by_shelf.get(s, 0) or 0) for s in unseen)},
        "faces": order,
        "walked": walked,
    }


def summary(rep: Dict[str, Any]) -> str:
    """One line, every outcome in it so it sums to what was asked — the line the hive keeps. The
    hungriest face comes FIRST: it is what the line is for, and a cut can only ever take the tail."""
    t = rep["totals"]
    name = next((ln["name"] for ln in rep["faces"] if ln["id"] == rep["hungriest"]), "none")
    return (f"hungriest {name} · {rep['asked']} asked: own {t[OWN]}, meaning {t[MEANING]}, "
            f"fell back {t[FELL_BACK]}, nothing {t[NOTHING]}, crisis {t[CRISIS]}")[:SUMMARY_WIDTH]


def show(rep: Dict[str, Any]) -> None:
    k = rep["keeping"]
    print("THE VILLAGE ROUND — which face is hungry")
    print("  read-only: no want opened, nothing sealed, no trail laid")
    print(f"  {k['cards']:,} cards on {k['shelves']} shelves · {len(rep['faces'])} faces · "
          f"{rep['questions']} given questions, asked {rep['asked']} times\n")
    width = max(len(ln["name"]) for ln in rep["faces"])
    print(f"  {'face':<{width}}  {'cards':>9}  asked  seated  own  meaning  fell back  nothing  crisis  dead shelf names")
    for ln in rep["faces"]:
        mark = "" if ln["measured"] else "   (unmeasured: no question it gathered on)"
        print(f"  {ln['name']:<{width}}  {ln['cards']:>9,}  {ln['asked']:>5}  {ln['seated']:>6}  {ln[OWN]:>3}  "
              f"{ln[MEANING]:>7}  {ln[FELL_BACK]:>9}  {ln[NOTHING]:>7}  {ln[CRISIS]:>6}  "
              f"{', '.join(ln['dead_shelf_names'])}{mark}")
    print("\n  'own' means a card came back from the face's own shelves. It does NOT mean the card answers")
    print("  the question; nothing here grades an answer. 'seated' = the face's scope words fired at all.")
    if rep["dead_shelf_names"]:
        print(f"\n  {len(rep['dead_shelf_names'])} shelf name(s) the faces use hold no card: "
              f"{', '.join(rep['dead_shelf_names'])}")
    if rep.get("dead_paths"):
        print(f"\n  {len(rep['dead_paths'])} card path(s) the faces use hold no card: "
              f"{', '.join(rep['dead_paths'])}")
    for ln in rep["faces"]:
        for p, n in (ln.get("paths") or {}).items():
            held = "not walked" if n is None else f"{n:,} cards"
            print(f"  {ln['name']} · path {p}: {held}; a walked card was gathered on "
                  f"{ln['by_path']} of {ln['asked']} questions")
    u = rep["shelves_no_face_names"]
    print(f"  {u['shelves']} content shelves ({u['cards']:,} cards) are named by no face; a face reaches "
          f"them only by falling back")
    print("\n  " + summary(rep))


def _data_dir() -> Path:
    d = os.environ.get("CONCORDANCE_DATA_DIR", "").strip()
    return Path(d) if d else ROOT / "data"


def record(rep: Dict[str, Any], data_dir: Path) -> Path:
    """The report, whole; and one line of history so drift is visible. Nothing else is written."""
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / "village.json"
    tmp = data_dir / "village.json.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(rep, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)
    with open(data_dir / "village_history.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"at": rep["at"], "cards": rep["keeping"]["cards"], "asked": rep["asked"],
                             **rep["totals"], "hungriest": rep["hungriest"],
                             "dead_shelf_names": rep["dead_shelf_names"],
                             "dead_paths": rep.get("dead_paths") or []}, ensure_ascii=False) + "\n")
    return path


def _live() -> Tuple[SearchFn, Dict[str, int], WalkFn]:
    """The keeping as this process finds it: the same search a face makes, the shelf counts, and the same
    walk a face makes down a card path."""
    from concordance import corpus, faces

    def search(q: str, shelves: Any = None, limit: int = 6, also: Any = None) -> List[dict]:
        return corpus.search(q, limit=limit, shelves=shelves, **({"also": also} if also else {}))

    return search, dict(corpus.stats().get("by_shelf", {})), faces._walk


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Walk the village with its own questions; say which face is hungry.")
    ap.add_argument("--record", action="store_true",
                    help="write data/village.json and append one line to data/village_history.jsonl")
    ap.add_argument("--battery", default=str(BATTERY), help="the given questions (default: eval/face_routes.json)")
    args = ap.parse_args(argv)

    lay_no_trail()                      # before anything is asked
    try:
        from concordance import faces
        rows = questions(Path(args.battery))
        search_fn, by_shelf, walk_fn = _live()
        rep = walk(rows, faces.faces(), by_shelf, search_fn, walk_fn=walk_fn)
    except Refusal as e:
        print(f"REFUSING TO REPORT — {e}")
        return 2
    except Exception as e:  # noqa: BLE001 — a round that fell over is a hole, never a tidy table
        print(f"REFUSING TO REPORT — the round fell over: {type(e).__name__}: {e}")
        return 2

    show(rep)
    if args.record:
        path = record(rep, _data_dir())
        # the summary stays the LAST line: it is the one the hive copies
        print(f"  record -> {path}")
        print("  " + summary(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
