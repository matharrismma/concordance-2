"""Family: a family tree that holds only what a record states.

THE ONE RULE. A parent and child link is in the tree only when a record states the relationship, in words that are kept
with it, and somebody has said how the names, ages and places identify these people. Matching siblings, an index entry
alone, and another person's tree are not proof. A blank generation is better than a wrong one.

How the rule is held: "confirmed" is never stored. A link stores who accepted it; `status_of` works the rest out from the
proof attached to it every time the tree is read. Take the proof away and the link leaves the tree by itself, whoever
accepted it and however the file came to be edited.

One exception, and it is shown as what it is: a person may state from first-hand knowledge who their own parents and
grandparents are (`first_hand`), counted from the tree's starting person. Nothing further back.

Who may do what. A person is their key (identity.py): every write is signed on their device, there is no account, no email
and no phone. An owner starts a tree and invites; a contributor proposes; a reviewer accepts, keeps as a lead, or declines.
Every change is logged with who and when.

Living people. A tree is private until its owner opens it. In a public view a living person is a name at most, or hidden;
their facts and the proof of any link that touches them stay with the family. Anyone not known to have died, and not
provably born 110 years ago, counts as living.

Storage: one JSON file per tree in data/families/, never committed. Nothing is generated: the words are the record's.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from . import filelock, genes, identity, signing

SIGN_PREFIX = "narrowhighway/family/v1\n"
FORMAT = "narrowhighway-family/1"
FRESH_S = 300
INVITE_S = 30 * 86400
LIVING_YEARS = 110
MAX_TREE_BYTES = 8 * 1024 * 1024
MAX_TREES_PER_KEY = 20
MAX_PENDING_PER_MEMBER = 100
MAX_PROPOSAL_BYTES = 200_000
MAX_ITEMS = 80
MAX_IMPORT_PEOPLE = 5000

# type -> (label, what it can prove). "link": it can carry a parent, child or couple link. "fact": a date or place, never a
# link. "lead": nothing by itself.
SOURCE_TYPES: Dict[str, Tuple[str, str]] = {
    "census": ("Census page", "link"),
    "census_card": ("Census card (Soundex)", "link"),
    "birth_record": ("Birth or baptism record", "link"),
    "death_certificate": ("Death certificate", "link"),
    "marriage_record": ("Marriage record", "link"),
    "obituary": ("Obituary", "link"),
    "newspaper": ("Newspaper notice", "link"),
    "legal": ("Will, estate or legal notice", "link"),
    "military": ("Military or pension file", "link"),
    "family_record": ("Family Bible or letter", "link"),
    "gravestone": ("Gravestone", "link"),
    "other": ("Other record", "link"),
    "first_hand": ("Known first-hand", "first_hand"),
    "dna": ("DNA test", "fact"),
    "index": ("Index entry", "fact"),
    "tree": ("Someone else's tree", "lead"),
}
FACT_KINDS = ("birth", "death", "burial", "marriage", "residence", "occupation", "military", "name", "other")
BRANCHES = {"y_branch": "y", "mt_branch": "mt"}    # facts too: a person's place on one of the two open genetic trees (genes.py)
ONCE = ("birth", "death")                    # a person has one of these, so two years for it is a conflict to show
PARENT_BY = ("birth", "adoption", "marriage")    # only a parent by birth passes DNA on; "marriage" is a step-parent
ROLES = ("owner", "reviewer", "contributor", "reader")

_RELATION_WORDS = re.compile(
    r"\b(sons?|daughters?|dau|child(ren)?|fathers?|mothers?|parents?|wife|husband|widow(er)?|spouse|married|marriage|"
    r"brothers?|sisters?|siblings?|grand\w+|step\w+|n[eé]e|maiden|mr\.? and mrs|born to|uncle|aunt|nephew|niece|"
    r"hijos?|hijas?|padre|madre|sohn|tochter|vater|mutter|fils|fille|p[eè]re|m[eè]re)\b", re.I)
_YEAR = re.compile(r"\b(1[0-9]{3}|20[0-9]{2})\b")


class Refused(Exception):
    """The change is not made, and this says why. `status` is the HTTP status; `more` travels with the message."""

    def __init__(self, message: str, status: int = 400, **more: Any):
        super().__init__(message)
        self.status, self.more = status, more


# ── the store ──

def _dir() -> Path:
    d = Path(os.environ.get("CONCORDANCE_DATA_DIR", "").strip() or "data") / "families"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _path(tree_id: str) -> Path:
    if not re.fullmatch(r"fam_[0-9a-f]{16}", str(tree_id or "")):
        raise Refused("no such tree", 404)
    return _dir() / f"{tree_id}.json"


def _load(tree_id: str) -> Dict[str, Any]:
    try:
        return json.loads(_path(tree_id).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise Refused("no such tree", 404) from None


def _write(path: Path, payload: Any) -> None:
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    if len(raw) > MAX_TREE_BYTES:
        raise Refused("this tree is full (8 MB)", 413)
    tmp = path.with_name(f"{path.name}.{secrets.token_hex(4)}.tmp")
    tmp.write_bytes(raw)
    tmp.replace(path)


class _Locked:
    """Hold one file's lock or refuse; never write without it."""

    def __init__(self, path: Path):
        self._lock = path.with_name(path.name + ".lock")

    def __enter__(self) -> None:
        if not filelock.acquire(self._lock):
            raise Refused("someone else is saving to this tree; try again", 409)

    def __exit__(self, *_: Any) -> None:
        filelock.release(self._lock)


def _mine_path(fp: str) -> Path:
    d = _dir() / "members"
    d.mkdir(exist_ok=True)
    return d / f"{fp}.json"


def _my_trees(fp: str) -> List[str]:
    try:
        return json.loads(_mine_path(fp).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []


def _remember(fp: str, tree_id: str, keep: bool = True) -> None:
    path = _mine_path(fp)
    with _Locked(path):
        ids = [t for t in _my_trees(fp) if t != tree_id]
        _write(path, ids + [tree_id] if keep else ids)


def _new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(6)}"


def _text(value: Any, limit: int, what: str, required: bool = False) -> str:
    if value is None:
        value = ""
    if not isinstance(value, (str, int, float)):
        raise Refused(f"{what} must be text")
    s = str(value).replace("\x00", "").strip()
    if len(s) > limit:
        raise Refused(f"{what} is too long ({len(s)} characters; the most is {limit})")
    if required and not s:
        raise Refused(f"{what} is needed")
    return s


def _url(value: Any) -> str:
    s = _text(value, 2000, "the link")
    if s and not re.match(r"https?://[^\s/]+", s, re.I):
        raise Refused("a link must begin with http:// or https://")
    return s


# ── what the record can carry ──

def _year(text: str) -> Optional[int]:
    m = _YEAR.search(text or "")
    return int(m.group(1)) if m else None


def _names(name: str) -> List[str]:
    return [w for w in re.findall(r"[^\W\d_]+", name or "") if len(w) > 1]


def _named_in(name: str, words: str) -> bool:
    """Whether any part of the name stands in the words, so a quote about other people is noticed."""
    said = {w.lower() for w in _names(words)}
    return any(w.lower() in said for w in _names(name))


def _proofs(tree: Dict[str, Any], item: Dict[str, Any]) -> List[Tuple[Dict[str, Any], str]]:
    """(source, words) for each proof whose source is still in the tree. A proof's own words win over the source's."""
    out = []
    for p in item.get("proofs", []):
        src = tree["sources"].get(p.get("source"))
        if src:
            out.append((src, p.get("words") or src.get("words") or ""))
    return out


class _Indexed:
    """While a tree is only being read, find a child's parent links and a person's facts without walking every one. The
    index is taken off again on the way out, so it is never saved and never stale."""

    def __init__(self, tree: Dict[str, Any]):
        self._tree = tree

    def __enter__(self) -> None:
        ix: Dict[Any, List[Dict[str, Any]]] = {}
        for k in self._tree["links"].values():
            if k["relation"] == "parent":
                ix.setdefault(k["child"], []).append(k)
        for f in self._tree["facts"].values():
            ix.setdefault((f["person"], f["kind"]), []).append(f)
        self._tree["_ix"] = ix

    def __exit__(self, *_: Any) -> None:
        self._tree.pop("_ix", None)


def _parent_links(tree: Dict[str, Any], child: str) -> List[Dict[str, Any]]:
    if "_ix" in tree:
        return tree["_ix"].get(child, [])
    return [k for k in tree["links"].values() if k["relation"] == "parent" and k["child"] == child]


def _first_hand_children(tree: Dict[str, Any]) -> Set[str]:
    """Whose parents the starting person may state: their own, and their parents'."""
    me = tree.get("self")
    if not me:
        return set()
    return {me} | {k["parent"] for k in _parent_links(tree, me) if k.get("accepted")}


def link_problems(tree: Dict[str, Any], link: Dict[str, Any]) -> List[str]:
    """Why this link cannot be in the tree. Empty means a record states it."""
    pair = [link[k] for k in (("parent", "child") if link["relation"] == "parent" else ("a", "b"))]
    if any(p not in tree["people"] for p in pair):
        return ["one of the two people is no longer here"]
    if pair[0] == pair[1]:
        return ["a person cannot be linked to themselves"]
    if link["relation"] == "parent" and _is_ancestor(tree, link["child"], link["parent"]):
        return ["this would make a person their own ancestor"]
    proofs = _proofs(tree, link)
    if not proofs:
        return ["no source is attached"]
    if any(SOURCE_TYPES[s["type"]][1] == "first_hand" for s, _ in proofs):
        mine = _first_hand_children(tree)
        if (link["child"] in mine) if link["relation"] == "parent" else any(
                k["parent"] in pair and k["child"] in mine for k in tree["links"].values() if k["relation"] == "parent"):
            return []
    records = [(s, w) for s, w in proofs if SOURCE_TYPES[s["type"]][1] == "link"]
    if not records:
        kinds = {s["type"] for s, _ in proofs}
        if "first_hand" in kinds:
            return ["first-hand knowledge reaches only the starting person's own parents and grandparents"]
        return ["an index entry alone is not proof" if "index" in kinds else "someone else's tree is not proof"]
    problems = []
    if not any(w for _, w in records):
        problems.append("the exact words that state the relationship are missing")
    if not any(s.get("url") or s.get("held_at") for s, _ in records):
        problems.append("the source has no link and does not say where the record is held")
    if not link.get("identifies"):
        problems.append("nobody has said how the names, ages and places identify these people")
    return problems


def link_warnings(tree: Dict[str, Any], link: Dict[str, Any]) -> List[str]:
    """What a reviewer should look at before accepting. A machine cannot read a record; it can notice these."""
    people, out = tree["people"], []
    keys = ("parent", "child") if link["relation"] == "parent" else ("a", "b")
    if any(link[k] not in people for k in keys):
        return out
    records = [(s, w) for s, w in _proofs(tree, link) if w and SOURCE_TYPES[s["type"]][1] == "link"]
    if records:
        words = " ".join(w for _, w in records)
        if not _RELATION_WORDS.search(words):
            out.append("the quoted words hold no relationship word (son, daughter, wife, parents...)")
        for k in keys:
            if not _named_in(people[link[k]]["name"], words):
                out.append(f"the quoted words do not name {people[link[k]]['name']}")
    if link["relation"] == "parent" and link.get("by") in (None, "birth"):
        born = [_fact_year(tree, link[k], "birth") for k in keys]
        if born[0] and born[1] and not 12 <= born[1] - born[0] <= 80:
            out.append(f"the parent was born in {born[0]} and the child in {born[1]}")
        others = [k for k in _parent_links(tree, link["child"]) if k["id"] != link["id"]
                  and k.get("by") in (None, "birth") and _confirmed(tree, k)]
        if len(others) >= 2:
            out.append(f"{people[link['child']]['name']} already has two confirmed parents by birth")
    return out


def _is_ancestor(tree: Dict[str, Any], who: str, of: str) -> bool:
    seen, todo = set(), [of]
    while todo:
        p = todo.pop()
        if p == who:
            return True
        if p not in seen:
            seen.add(p)
            todo += [k["parent"] for k in _parent_links(tree, p) if k.get("accepted")]
    return False


def fact_problems(tree: Dict[str, Any], fact: Dict[str, Any]) -> List[str]:
    proofs = _proofs(tree, fact)
    if fact["person"] not in tree["people"]:
        return ["the person is no longer here"]
    if not proofs:
        return ["no source is attached"]
    if all(SOURCE_TYPES[s["type"]][1] == "lead" for s, _ in proofs):
        return ["someone else's tree is not proof"]
    if fact["kind"] in BRANCHES and not any(s["type"] == "dna" for s, _ in proofs):
        return ["only a DNA test shows a person's branch"]
    return []


def problems_of(tree: Dict[str, Any], item: Dict[str, Any]) -> List[str]:
    return link_problems(tree, item) if "relation" in item else fact_problems(tree, item)


def _confirmed(tree: Dict[str, Any], item: Dict[str, Any]) -> bool:
    return bool(item.get("accepted")) and not problems_of(tree, item)


def status_of(tree: Dict[str, Any], item: Dict[str, Any]) -> str:
    """"confirmed" when it was accepted AND its proof still stands, now; "lead" otherwise."""
    return "confirmed" if _confirmed(tree, item) else "lead"


def _facts(tree: Dict[str, Any], person: str, kind: str) -> List[Dict[str, Any]]:
    held = tree["_ix"].get((person, kind), []) if "_ix" in tree else tree["facts"].values()
    return [f for f in held if f["person"] == person and f["kind"] == kind and _confirmed(tree, f)]


def _fact_year(tree: Dict[str, Any], person: str, kind: str) -> Optional[int]:
    years = [y for y in (_year(f["date"]) for f in _facts(tree, person, kind)) if y]
    return min(years) if years else None


def conflicts_of(tree: Dict[str, Any], person: str) -> List[Dict[str, Any]]:
    """Two confirmed births, or deaths, in different years: both stay, and the disagreement is shown."""
    out = []
    for kind in ONCE:
        facts = _facts(tree, person, kind)
        if len({y for y in (_year(f["date"]) for f in facts) if y}) > 1:
            out.append({"about": kind, "values": [{"fact": f["id"], "date": f["date"]} for f in facts]})
    return out


def living_people(tree: Dict[str, Any], this_year: Optional[int] = None) -> Set[str]:
    """Everyone who may be living. Someone marked, or recorded, as dead is not; nor is anyone who was born, or whose
    child, grandchild and so on was born, too long ago (a parent is at least 12 years older than the child)."""
    cutoff = (this_year or time.gmtime().tm_year) - LIVING_YEARS
    children: Dict[str, List[str]] = {}
    for k in tree["links"].values():
        if k["relation"] == "parent" and k.get("by") in (None, "birth") and _confirmed(tree, k):
            children.setdefault(k["parent"], []).append(k["child"])
    bound: Dict[str, float] = {}
    # born no later than: their own latest recorded year, or twelve years before a child's. Repeated until it settles;
    # the count is bounded so that a loop in bad data ends.
    for p in tree["people"]:
        years = [y for y in (_year(f["date"]) for f in _facts(tree, p, "birth")) if y]
        bound[p] = max(years) if years else float("inf")
    for _ in range(60):
        moved = False
        for p, kids in children.items():
            b = min([bound[c] - 12 for c in kids if c in bound] + [bound.get(p, float("inf"))])
            if b < bound.get(p, float("inf")):
                bound[p], moved = b, True
        if not moved:
            break
    out = set()
    for pid, p in tree["people"].items():
        if p.get("living") is False:
            continue
        if p.get("living") is None and (_facts(tree, pid, "death") or _facts(tree, pid, "burial") or bound[pid] <= cutoff):
            continue
        out.add(pid)
    return out


# ── the lattice: descent as strands, not one branching line ──
#
# A family is not a tree: each person is one point, the lines through them cross, and far enough back they rejoin. Four
# strands run through it, each by its own rule: the Y from father to son; the mitochondrial from a mother to all her
# children; the X to a son from his mother only, and to a daughter from both; and everything else, half from each parent.
# This reads those rules over links already in the tree. No DNA is held, asked for or compared.

def lattice(tree: Dict[str, Any], start: str, leads: bool = False) -> Dict[str, Any]:
    """The birth ancestors of `start`, each once, with the strands that reach them, the average share of DNA (half for
    every step, added over every path), and where each strand stops. `leads` walks unproven links too, marked as such."""
    if start not in tree["people"]:
        raise Refused("that person is not in this tree", 404)
    up: Dict[str, List[Dict[str, Any]]] = {}
    unproven: Dict[str, int] = {}
    for k in tree["links"].values():
        if k["relation"] != "parent" or k.get("by") not in (None, "birth") or k["parent"] not in tree["people"]:
            continue
        sure = _confirmed(tree, k)
        if not sure:
            unproven[k["child"]] = unproven.get(k["child"], 0) + 1
        if sure or leads:
            up.setdefault(k["child"], []).append({"id": k["id"], "parent": k["parent"], "child": k["child"], "sure": sure})

    # every child before its parents, so each point is finished before it is passed on; a loop among leads is cut
    order: List[str] = []
    state: Dict[str, int] = {}
    looped: Set[str] = set()
    todo: List[Tuple[str, bool]] = [(start, False)]
    while todo:
        p, done = todo.pop()
        if done:
            state[p] = 2
            order.append(p)
        elif p not in state:
            state[p] = 1
            todo.append((p, True))
            for k in up.get(p, []):
                if state.get(k["parent"]) == 1:
                    looped.add(k["id"])
                elif k["parent"] not in state:
                    todo.append((k["parent"], False))
    order.reverse()

    def sex(p: str) -> str:
        return tree["people"][p].get("sex") or ""

    nodes = {p: {"id": p, "level": 0, "share": 0.0, "paths": 0, "strands": [], "sure": False} for p in order}
    nodes[start].update(share=1.0, paths=1, sure=True, strands=["mt", "x"] + (["y"] if sex(start) == "M" else []))
    edges = []
    for p in order:
        n = nodes[p]
        for k in up.get(p, []):
            if k["id"] in looped:
                continue
            q, s = nodes[k["parent"]], sex(k["parent"])
            runs = [x for x in n["strands"] if (x == "y" and s == "M") or (x == "mt" and s == "F")
                    or (x == "x" and (s == "F" or (s == "M" and sex(p) == "F")))]
            q["level"] = max(q["level"], n["level"] + 1)
            q["share"] += n["share"] / 2
            q["paths"] += n["paths"]
            q["sure"] = q["sure"] or (n["sure"] and k["sure"])
            q["strands"] += [x for x in runs if x not in q["strands"]]
            edges.append({**k, "strands": runs})

    def end(strand: str, want: str) -> Dict[str, Any]:
        """Follow one of the two single-file strands to its last person, and say what would carry it on."""
        p, steps = start, 0
        while True:
            on = [e for e in edges if e["child"] == p and strand in e["strands"]]
            if len(on) != 1:
                break
            p, steps = on[0]["parent"], steps + 1
        unsexed = any(e["child"] == p and not sex(e["parent"]) for e in edges)
        return {"at": p, "steps": steps, "leads": 0 if leads else unproven.get(p, 0),
                "why": f"two people are recorded as the {want}" if len(on) > 1 else
                       f"a parent is here, but not whether they are the {want}" if unsexed else f"no {want} is recorded"
                       + ("" if leads else " and proven")}

    ends = {"mt": end("mt", "mother")}
    if sex(start) == "M":
        ends["y"] = end("y", "father")
    return {"start": start, "nodes": list(nodes.values()), "edges": edges, "ends": ends,
            "sex": sex(start), "rejoin": [p for p in order if nodes[p]["paths"] > 1]}


# ── the two trees: what records state beside what DNA shows ──

def _single_line(tree: Dict[str, Any], start: str, strand: str) -> List[Tuple[str, str]]:
    """(person, the link that led there) up the one line a strand follows, over confirmed birth links, as far as it goes."""
    want, out, seen = ("M" if strand == "y" else "F"), [(start, "")], {start}
    while True:
        ups = [k for k in _parent_links(tree, out[-1][0]) if k.get("by") in (None, "birth") and _confirmed(tree, k)
               and tree["people"].get(k["parent"], {}).get("sex") == want]
        if len(ups) != 1 or ups[0]["parent"] in seen:
            return out
        seen.add(ups[0]["parent"])
        out.append((ups[0]["parent"], ups[0]["id"]))


def _since(tree: Dict[str, Any], lines: List[List[str]], this_year: int) -> int:
    """The most years that can have passed since the last person of each line was born: from any dated person on the way,
    allowing 80 years for each step. 0 when nobody on the way is dated."""
    spans = []
    for line in lines:
        for i, p in enumerate(line):
            born = _fact_year(tree, p, "birth")
            if born:
                spans.append(this_year - born + 80 * (len(line) - 1 - i))
    return min(spans) if spans else 0


def two_trees(tree: Dict[str, Any], this_year: Optional[int] = None) -> Dict[str, Any]:
    """Each person with a confirmed branch, and for every two of them on one strand whether the two trees agree.

    The records say two people share a father's (or mother's) line; then their branches must lie on one way down. Branches
    that part longer ago than the records allow cannot both be right. Agreement proves no link: many families share a branch."""
    year = this_year or time.gmtime().tm_year
    placed: List[Dict[str, Any]] = []
    pairs: List[Dict[str, Any]] = []
    for kind, strand in BRANCHES.items():
        here = [{"person": f["person"], "fact": f["id"], "strand": strand, "branch": f["text"],
                 "line": _single_line(tree, f["person"], strand)}
                for f in tree["facts"].values() if f["kind"] == kind and _confirmed(tree, f) and genes.branch(strand, f["text"])]
        placed += here
        for i, a in enumerate(here):
            pairs += [_pair(tree, strand, a, b, year) for b in here[i + 1:]]
    return {"placed": [{**p, "line": [x for x, _ in p["line"]]} for p in placed], "pairs": pairs,
            "versions": {s: {"tree": v["tree"], "version": genes.tree(s).version} for s, v in genes.STRANDS.items()} if placed else {}}


def _pair(tree, strand, a, b, year) -> Dict[str, Any]:
    c = genes.compare(strand, a["branch"], b["branch"])
    out = {"strand": strand, "a": a["person"], "b": b["person"], "branches": [a["branch"], b["branch"]], "part": c["meet"],
           "years": c["years"], "apart": c["apart"], "common": "", "links": [], "allowed": 0}
    la, lb = [p for p, _ in a["line"]], [p for p, _ in b["line"]]
    if a["person"] == b["person"]:
        out["says"] = "agree" if c["same"] else "look"
        return out
    common = next((p for p in la if p in lb), "")
    if not common:
        # DNA alone never makes a link; two people on one narrow branch are worth a search
        out["says"] = "lead" if c["same"] else "apart"
        return out
    ia, ib = la.index(common), lb.index(common)
    out.update(common=common, links=[k for _, k in a["line"][1:ia + 1] + b["line"][1:ib + 1]],
               allowed=_since(tree, [la[:ia + 1], lb[:ib + 1]], year))
    if c["same"]:
        out["says"] = "agree"
    elif strand == "y":
        out["says"] = "disagree" if out["allowed"] and c["years"] > out["allowed"] else "look"
    else:       # the mother's tree gives no ages. One mutation can be new in a family; three or more are not
        out["says"] = "disagree" if c["apart"] >= 3 else "look"
    return out


# ── checked by Concordance, and sealed ──

def _checked(claims: List[Tuple[str, str, str, str]], check: Optional[Callable[..., Dict[str, Any]]]) -> Dict[str, Any]:
    """Each (what it says, left, op, right) worked out by the checker, which the door hands in: this module never imports it
    (tests/test_isolation.py). No name goes into a claim, and nothing is stored. The verdict is the worst of the steps."""
    if not claims or check is None:
        return {"verdict": "NOTHING_TO_COMPUTE" if check else "NOT_CHECKED", "steps": []}
    steps = [{"says": says, "worked": f"{lhs} {op} {rhs}",
              "verdict": check({"mode": "inequality", "params": {"lhs": lhs, "rhs": rhs, "op": op}})["verdict"]}
             for says, lhs, op, rhs in claims]
    other = [s["verdict"] for s in steps if s["verdict"] != "HOLDS"]
    return {"verdict": "BROKEN" if "BROKEN" in other else other[0] if other else "HOLDS", "steps": steps}


def _link_claims(tree: Dict[str, Any], link: Dict[str, Any]) -> List[Tuple[str, str, str, str]]:
    if link["relation"] != "parent" or link.get("by") not in (None, "birth"):
        return []
    born, child = _fact_year(tree, link["parent"], "birth"), _fact_year(tree, link["child"], "birth")
    died = _fact_year(tree, link["parent"], "death")
    out = []
    if born and child:
        out += [("the parent was at least 12 when the child was born", f"{born} + 12", "<=", str(child)),
                ("the parent was at most 80 when the child was born", str(child), "<=", f"{born} + 80")]
    if died and child:
        out.append(("the child was born before the parent died, or within a year", str(child), "<=", f"{died} + 1"))
    return out


def proof_of(tree: Dict[str, Any], d: Dict[str, Any], check: Optional[Callable[..., Dict[str, Any]]] = None) -> Dict[str, Any]:
    """One link, or one meeting of the two trees, as a record anyone can check again: what it rests on, what Concordance
    worked out, and the seal over all of it. It is handed to the family and kept nowhere else, because it names people."""
    from .validate import content_hash

    def name(p: str) -> str:
        return tree["people"].get(p, {}).get("name", "someone")
    link = tree["links"].get(str(d.get("id") or ""))
    if link:
        record: Dict[str, Any] = {
            "kind": "family_link", "says": _describe(tree, link), "by": link.get("by", ""), "status": status_of(tree, link),
            "missing": problems_of(tree, link), "identifies": link.get("identifies", ""),
            "proofs": [{"type": SOURCE_TYPES[s["type"]][0], "citation": s["citation"], "url": s["url"], "held_at": s["held_at"],
                        "words": w} for s, w in _proofs(tree, link)],
            "conflicts": [c["says"] for c in link["conflicts"]], "checked": _checked(_link_claims(tree, link), check)}
    else:
        strand, two = d.get("strand"), {str(d.get("a") or ""), str(d.get("b") or "")}
        both = two_trees(tree)
        pair = next((p for p in both["pairs"] if p["strand"] == strand and {p["a"], p["b"]} == two), None)
        if pair is None:
            raise Refused("those two are not both on that genetic tree", 404)
        claims = []
        if pair["common"] and pair["years"] and pair["allowed"] and pair["says"] in ("disagree", "look"):
            claims = [("the branches parted longer ago than the records allow", str(pair["years"]), ">", str(pair["allowed"]))]
        elif pair["says"] == "disagree":
            claims = [("three or more mutations lie between the branches", str(pair["apart"]), ">=", "3")]
        record = {"kind": "two_trees", "strand": genes.STRANDS[strand]["label"], "tree": both["versions"][strand],
                  "people": [name(pair["a"]), name(pair["b"])], "branches": pair["branches"], "part_at": pair["part"],
                  "says": pair["says"], "common_in_records": name(pair["common"]) if pair["common"] else "",
                  "links": [_describe(tree, tree["links"][k]) for k in pair["links"]], "checked": _checked(claims, check)}
    record["note"] = "The seal shows this record has not been changed. It does not show that the source is right."
    return {"record": {**record, "content_hash": content_hash(record)}}


# ── putting items into a tree ──

def _need(table: Dict[str, Any], refs: Dict[str, str], key: Any, what: str) -> str:
    key = refs.get(str(key), str(key or ""))
    if key not in table:
        raise Refused(f"{what} is not in this tree")
    return key


def _clean_proofs(tree, refs, raw) -> List[Dict[str, str]]:
    if raw is None:
        return []
    if not isinstance(raw, list) or len(raw) > 30 or not all(isinstance(p, dict) for p in raw):
        raise Refused("proofs must be a list")
    return [{"source": _need(tree["sources"], refs, p.get("source"), "the source"),
             "words": _text(p.get("words"), 8000, "the quoted words")} for p in raw]


def _trial(tree: Dict[str, Any]) -> Dict[str, Any]:
    """A copy to try a proposal on: its own tables and items, sharing the words."""
    out: Dict[str, Any] = {t: {i: {k: list(v) if isinstance(v, list) else v for k, v in item.items()}
                               for i, item in tree[t].items()} for t in ("people", "links", "facts", "sources", "leads")}
    out["self"] = tree["self"]
    return out


def pair_key(link: Dict[str, Any]) -> Tuple[str, ...]:
    """One key for one relationship: a couple is the same couple either way round."""
    if link["relation"] == "parent":
        return ("parent", link["parent"], link["child"])
    return ("couple", *sorted((link["a"], link["b"])))


def _apply(tree: Dict[str, Any], items: Any, by: str, stamp: Dict[str, Any], accepted_by: Optional[str],
           pairs: Optional[Dict[Tuple[str, ...], str]] = None) -> List[str]:
    """Put each item in, in order, and return the ids of the links and facts touched. A later item names an earlier one by
    its `ref`. `accepted_by` None leaves links and facts as leads. `pairs` holds the links already there, by pair_key; an import, which
    calls this once per record, passes its own so that it is built once."""
    if not isinstance(items, list) or not items or len(items) > MAX_ITEMS or not all(isinstance(i, dict) for i in items):
        raise Refused(f"a proposal is a list of 1 to {MAX_ITEMS} items")
    refs: Dict[str, str] = {}
    touched: List[str] = []
    now = stamp["at"]
    mark = {"by": by, "at": now, **{k: v for k, v in stamp.items() if k == "from"}}
    accepted = {"by": accepted_by, "at": int(time.time())} if accepted_by else None
    if pairs is None and any(i.get("kind") == "link" for i in items):
        pairs = {pair_key(k): k["id"] for k in tree["links"].values()}

    def keep(table: str, prefix: str, item: Dict[str, Any], raw: Dict[str, Any]) -> str:
        item["id"] = _new_id(prefix)
        item["added"] = mark
        tree[table][item["id"]] = item
        if raw.get("ref"):
            refs[str(raw["ref"])] = item["id"]
        return item["id"]

    for raw in items:
        kind = raw.get("kind")
        if kind == "person":
            living = raw.get("living")
            sex = str(raw.get("sex") or "").upper()
            keep("people", "p", {"name": _text(raw.get("name"), 200, "the name", True),
                                 "sex": sex if sex in ("M", "F") else "",
                                 "living": living if isinstance(living, bool) else None}, raw)
        elif kind == "person_edit":
            p = tree["people"][_need(tree["people"], refs, raw.get("person"), "the person")]
            if raw.get("name") is not None:
                p["name"] = _text(raw["name"], 200, "the name", True)
            if "living" in raw:
                p["living"] = raw["living"] if isinstance(raw["living"], bool) else None
            if str(raw.get("sex") or "").upper() in ("M", "F"):
                p["sex"] = raw["sex"].upper()
        elif kind == "source":
            if raw.get("type") not in SOURCE_TYPES:
                raise Refused(f"unknown source type; use one of {', '.join(SOURCE_TYPES)}")
            keep("sources", "s", {"type": raw["type"], "citation": _text(raw.get("citation"), 1000, "the citation", True),
                                  "url": _url(raw.get("url")), "held_at": _text(raw.get("held_at"), 300, "where it is held"),
                                  "words": _text(raw.get("words"), 20000, "the quoted words"),
                                  "note": _text(raw.get("note"), 4000, "the note")}, raw)
        elif kind == "link":
            rel = raw.get("relation")
            if rel not in ("parent", "couple"):
                raise Refused("a link is a parent or a couple")
            ends = ("parent", "child") if rel == "parent" else ("a", "b")
            link = {"relation": rel, **{e: _need(tree["people"], refs, raw.get(e), "the person") for e in ends}}
            if pair_key(link) in pairs:
                raise Refused("these two are already linked; add the source to that link instead", link=pairs[pair_key(link)])
            link.update(identifies=_text(raw.get("identifies"), 4000, "how it identifies them"),
                        proofs=_clean_proofs(tree, refs, raw.get("proofs")), conflicts=[], accepted=accepted)
            if rel == "parent":
                if raw.get("by") not in (None, "", *PARENT_BY):
                    raise Refused(f"a parent is by {', '.join(PARENT_BY)}")
                link["by"] = raw.get("by") or "birth"
            touched.append(keep("links", "k", link, raw))
            pairs[pair_key(link)] = link["id"]
        elif kind == "fact":
            if raw.get("fact") not in (*FACT_KINDS, *BRANCHES):
                raise Refused(f"unknown fact; use one of {', '.join((*FACT_KINDS, *BRANCHES))}")
            fact = {"person": _need(tree["people"], refs, raw.get("person"), "the person"), "kind": raw["fact"],
                    "date": _text(raw.get("date"), 100, "the date"), "place": _text(raw.get("place"), 300, "the place"),
                    "text": _text(raw.get("text"), 2000, "the text"),
                    "proofs": _clean_proofs(tree, refs, raw.get("proofs")), "conflicts": [], "accepted": accepted}
            if fact["kind"] in BRANCHES:
                strand = BRANCHES[fact["kind"]]
                known = genes.branch(strand, fact["text"])
                if known is None:
                    raise Refused(f"{fact['text'] or 'that'} is not a branch of the {genes.STRANDS[strand]['label']} tree")
                if strand == "y" and tree["people"][fact["person"]].get("sex") == "F":
                    raise Refused("a woman carries no Y, so she has no place on the father's line; test her father or a brother")
                fact["text"] = known
            if not (fact["date"] or fact["place"] or fact["text"]):
                raise Refused("a fact needs a date, a place or some text")
            touched.append(keep("facts", "f", fact, raw))
        elif kind in ("proof", "conflict"):
            on = refs.get(str(raw.get("on")), str(raw.get("on") or ""))
            item = tree["links"].get(on) or tree["facts"].get(on)
            if item is None:
                raise Refused("that link or fact is not in this tree")
            if kind == "conflict":
                item["conflicts"].append({"says": _text(raw.get("says"), 2000, "what the other record says", True),
                                          "source": _need(tree["sources"], refs, raw["source"], "the source")
                                          if raw.get("source") else "", "added": mark})
            else:
                (new,) = _clean_proofs(tree, refs, [raw])
                held = next((p for p in item["proofs"] if p["source"] == new["source"]), None)
                if held is None or (held["words"] and new["words"]):    # a second passage of one record is a second proof
                    item["proofs"] += [new]
                elif new["words"]:
                    item["proofs"] = [new if p is held else p for p in item["proofs"]]
                if raw.get("identifies"):
                    item["identifies"] = _text(raw["identifies"], 4000, "how it identifies them")
                if accepted and not item.get("accepted"):
                    item["accepted"] = accepted
                touched.append(on)
        elif kind == "lead":
            about = raw.get("about")
            keep("leads", "l", {"text": _text(raw.get("text"), 4000, "the lead", True), "url": _url(raw.get("url")),
                                "about": _need(tree["people"], refs, about, "the person") if about else "", "closed": None},
                 raw)
        else:
            raise Refused("unknown item in the proposal")
    return touched


def _weigh(tree: Dict[str, Any], touched: List[str]) -> Dict[str, Any]:
    """What stands in the way of each link and fact touched, and what a reviewer should look at."""
    problems, warnings = [], []
    for i in dict.fromkeys(touched):
        item = tree["links"].get(i) or tree["facts"][i]
        what = _describe(tree, item)
        problems += [{"item": what, "why": w} for w in problems_of(tree, item)]
        if "relation" in item:
            warnings += [{"item": what, "why": w} for w in link_warnings(tree, item)]
    return {"problems": problems, "warnings": warnings}


def _describe(tree: Dict[str, Any], item: Dict[str, Any]) -> str:
    def name(p):
        return tree["people"].get(p, {}).get("name", "someone")
    if item.get("relation") == "parent":
        return f"{name(item['child'])}, child of {name(item['parent'])}"
    if item.get("relation") == "couple":
        return f"{name(item['a'])} and {name(item['b'])}, a couple"
    if item["kind"] in BRANCHES:
        return f"{name(item['person'])}: a branch of the {genes.STRANDS[BRANCHES[item['kind']]]['label']}"
    return f"{name(item['person'])}: {item['kind']}"


# ── what a signed request may ask ──

def _role(tree: Dict[str, Any], fp: str) -> str:
    return tree["members"].get(fp, {}).get("role", "")


def _can(tree: Dict[str, Any], fp: str, *roles: str) -> None:
    role = _role(tree, fp)
    if not role:
        raise Refused("no such tree", 404)       # a stranger does not learn that a private tree is there
    if role not in roles:
        raise Refused(f"this needs to be done by {' or '.join(roles)}; you are a {role}", 403)


def _log(tree: Dict[str, Any], fp: str, did: str, about: str = "") -> None:
    tree["log"].append({"at": int(time.time()), "by": fp, "did": did, "about": about[:300]})


def _op_settings(tree, fp, d):
    _can(tree, fp, "owner")
    if d.get("title") is not None:
        tree["title"] = _text(d["title"], 200, "the title", True)
    if d.get("self") is not None:
        tree["self"] = _need(tree["people"], {}, d["self"], "the starting person")
    if d.get("living") is not None:
        if d["living"] not in ("hide", "name"):
            raise Refused("living people are shown by name at most: hide or name")
        tree["living"] = d["living"]
    if d.get("public") is not None:
        tree["public"] = d["public"] is True
    _log(tree, fp, "changed the settings", ", ".join(k for k in ("title", "self", "living", "public") if d.get(k) is not None))
    return {}


def _op_invite(tree, fp, d):
    _can(tree, fp, "owner")
    role = d.get("role") or "contributor"
    if role not in ROLES[1:]:
        raise Refused("invite a reviewer, a contributor or a reader")
    code, now = secrets.token_urlsafe(18), int(time.time())
    tree["invites"] = [i for i in tree["invites"] if i["until"] > now][-49:]
    tree["invites"].append({"sha256": hashlib.sha256(code.encode()).hexdigest(), "role": role, "until": now + INVITE_S})
    _log(tree, fp, "made an invitation", role)
    return {"code": code, "role": role, "until": now + INVITE_S,
            "note": "this code works once, for 30 days, and is shown only now"}


def _op_join(tree, fp, d):
    digest, now = hashlib.sha256(str(d.get("code") or "").encode()).hexdigest(), int(time.time())
    held = next((i for i in tree["invites"] if secrets.compare_digest(i["sha256"], digest) and i["until"] > now), None)
    if held is None:
        raise Refused("this invitation is not valid any more; ask for a new one", 403)
    if fp in tree["members"]:
        raise Refused("you are already in this tree", 409)
    handle = _text(d.get("handle"), 60, "your name", True)
    tree["invites"].remove(held)
    tree["members"][fp] = {"handle": handle, "role": held["role"], "at": now}
    _log(tree, fp, "joined", held["role"])
    return {"role": held["role"]}


def _op_member(tree, fp, d):
    who, role = str(d.get("member") or ""), d.get("role")
    if who not in tree["members"]:
        raise Refused("no such member", 404)
    if not (role == "remove" and who == fp):         # anyone may leave
        _can(tree, fp, "owner")
    if role != "remove" and role not in ROLES:
        raise Refused(f"a role is one of {', '.join(ROLES)}, or remove")
    if _role(tree, who) == "owner" and role != "owner" and sum(m["role"] == "owner" for m in tree["members"].values()) == 1:
        raise Refused("a tree needs an owner; make someone else an owner first", 409)
    # the handle stays readable in the log after a member goes: who added what is kept
    tree["past"][who] = tree["members"][who]["handle"]
    if role == "remove":
        del tree["members"][who]
    else:
        tree["members"][who]["role"] = role
    _log(tree, fp, f"set a member to {role}", tree["past"][who])
    return {"_forget": who} if role == "remove" else {}


def _op_propose(tree, fp, d):
    """Hold a change for review. It is tried on a copy first, so what cannot be read is refused now, and the person sees
    what is still missing. A reviewer may accept their own in the same step; the same rule holds."""
    _can(tree, fp, "owner", "reviewer", "contributor")
    if sum(p["by"] == fp and p["state"] == "waiting" for p in tree["proposals"].values()) >= MAX_PENDING_PER_MEMBER:
        raise Refused("you have 100 proposals waiting; let them be reviewed first", 429)
    if len(json.dumps(d.get("items"))) > MAX_PROPOSAL_BYTES:
        raise Refused("this proposal is too large", 413)
    now, trial = int(time.time()), _trial(tree)
    weighed = _weigh(trial, _apply(trial, d.get("items"), fp, {"at": now}, fp))
    pid = _new_id("r")
    tree["proposals"][pid] = {"id": pid, "by": fp, "at": now, "note": _text(d.get("note"), 2000, "the note"),
                              "items": d["items"], "state": "waiting"}
    _log(tree, fp, "proposed", "; ".join(_item_line(i) for i in d["items"]))
    if d.get("decide"):
        return {"proposal": pid, **_decide(tree, fp, pid, d)}
    return {"proposal": pid, "state": "waiting", **weighed}


def _item_line(i: Dict[str, Any]) -> str:
    return " ".join(str(i[k]) for k in ("kind", "name", "relation", "fact", "type") if i.get(k))


def _decide(tree, fp, pid, d) -> Dict[str, Any]:
    _can(tree, fp, "owner", "reviewer")
    prop = tree["proposals"].get(pid)
    if prop is None or prop["state"] != "waiting":
        raise Refused("nothing is waiting under that id", 404)
    decision = d.get("decide")
    if decision not in ("accept", "lead", "decline"):
        raise Refused("decide accept, lead or decline")
    out: Dict[str, Any] = {}
    if decision != "decline":
        touched = _apply(tree, prop["items"], prop["by"], {"at": prop["at"]}, fp if decision == "accept" else None)
        out = _weigh(tree, touched)
        if decision == "accept" and out["problems"]:
            raise Refused("this cannot join the tree yet: " + out["problems"][0]["why"], 422, code="NOT_PROVEN", **out)
        if decision == "accept" and out["warnings"] and d.get("seen") is not True:
            raise Refused("look at these before accepting", 409, code="LOOK_FIRST", **out)
    prop.update(state={"accept": "accepted", "lead": "kept as a lead", "decline": "declined"}[decision], decided_by=fp,
                decided_at=int(time.time()), reason=_text(d.get("reason"), 2000, "the reason"),
                seen=[w["why"] for w in out.get("warnings", [])])
    _log(tree, fp, prop["state"], "; ".join(_item_line(i) for i in prop["items"]))
    return {"state": prop["state"], **out}


def _op_review(tree, fp, d):
    _can(tree, fp, "owner", "reviewer")
    return _decide(tree, fp, str(d.get("proposal") or ""), d)


def _op_withdraw_proposal(tree, fp, d):
    prop = tree["proposals"].get(str(d.get("proposal") or ""))
    if prop is None or prop["by"] != fp or prop["state"] != "waiting":
        raise Refused("nothing of yours is waiting under that id", 404)
    prop["state"] = "withdrawn"
    _log(tree, fp, "withdrew a proposal")
    return {}


def _op_confirm(tree, fp, d):
    """A lead that has its proof now joins the tree."""
    _can(tree, fp, "owner", "reviewer")
    i = str(d.get("id") or "")
    item = tree["links"].get(i) or tree["facts"].get(i)
    if item is None:
        raise Refused("that link or fact is not in this tree", 404)
    weighed = _weigh(tree, [i])
    if weighed["problems"]:
        raise Refused("this cannot join the tree yet: " + weighed["problems"][0]["why"], 422, code="NOT_PROVEN", **weighed)
    if weighed["warnings"] and d.get("seen") is not True:
        raise Refused("look at these before accepting", 409, code="LOOK_FIRST", **weighed)
    item["accepted"] = {"by": fp, "at": int(time.time())}
    _log(tree, fp, "confirmed", _describe(tree, item))
    return weighed


def _op_remove(tree, fp, d):
    """Take something out, with the reason. A link or fact goes back to the leads first; removed again, it is gone."""
    _can(tree, fp, "owner", "reviewer")
    i, reason = str(d.get("id") or ""), _text(d.get("reason"), 2000, "the reason", True)
    for table in ("links", "facts"):
        if i in tree[table]:
            item = tree[table][i]
            _log(tree, fp, "took back to the leads" if item.get("accepted") else "removed", f"{_describe(tree, item)}: {reason}")
            if item.get("accepted"):
                item["accepted"] = None
            else:
                del tree[table][i]
            return {}
    if i in tree["people"]:
        used = [k for k in tree["links"].values() if i in (k.get("parent"), k.get("child"), k.get("a"), k.get("b"))]
        if used or i == tree.get("self"):
            raise Refused("remove this person's links first" if used else "choose another starting person first", 409)
        _log(tree, fp, "removed", f"{tree['people'][i]['name']}: {reason}")
        tree["facts"] = {k: f for k, f in tree["facts"].items() if f["person"] != i}
        del tree["people"][i]
        return {}
    if i in tree["sources"]:                 # whatever rested on it alone leaves the tree with it: status_of sees to that
        _log(tree, fp, "removed a source", f"{tree['sources'][i]['citation']}: {reason}")
        del tree["sources"][i]
        return {}
    raise Refused("that is not in this tree", 404)


def _op_lead(tree, fp, d):
    _can(tree, fp, "owner", "reviewer", "contributor")
    if d.get("id"):
        lead = tree["leads"].get(str(d["id"]))
        if lead is None:
            raise Refused("no such lead", 404)
        lead["closed"] = {"by": fp, "at": int(time.time()), "outcome": _text(d.get("outcome"), 2000, "the outcome", True)}
        _log(tree, fp, "closed a lead", lead["text"])
        return {}
    _apply(tree, [{**d, "kind": "lead"}], fp, {"at": int(time.time())}, None)
    _log(tree, fp, "added a lead", str(d.get("text")))
    return {}


def _op_search(tree, fp, d):
    """What was searched, where, and what came of it, including nothing: so nobody repeats the work."""
    _can(tree, fp, "owner", "reviewer", "contributor")
    s = {"id": _new_id("q"), "where": _text(d.get("where"), 500, "where you searched", True),
         "looked_for": _text(d.get("looked_for"), 1000, "what you looked for", True),
         "found": _text(d.get("found"), 2000, "what you found"), "url": _url(d.get("url")),
         "about": _need(tree["people"], {}, d["about"], "the person") if d.get("about") else "",
         "added": {"by": fp, "at": int(time.time())}}
    tree["searches"][s["id"]] = s
    _log(tree, fp, "logged a search", s["where"])
    return {}


def _op_import(tree, fp, d):
    _can(tree, fp, "owner", "reviewer")
    text, name = d.get("content"), _text(d.get("name"), 200, "the file name") or "a file"
    if not isinstance(text, str) or not text.strip():
        raise Refused("the file is empty")
    from . import family_formats
    out = family_formats.read_file(tree, text, name, fp, restore=_role(tree, fp) == "owner")
    _log(tree, fp, "imported", f"{name}: {out['people']} people, {out['links']} links")
    return out


OPS: Dict[str, Callable[..., Dict[str, Any]]] = {
    "settings": _op_settings, "invite": _op_invite, "join": _op_join, "member": _op_member, "propose": _op_propose,
    "review": _op_review, "withdraw": _op_withdraw_proposal, "confirm": _op_confirm, "remove": _op_remove,
    "lead": _op_lead, "search": _op_search, "import": _op_import}


def _create(fp: str, d: Dict[str, Any], nonce: str) -> Dict[str, Any]:
    if len(_my_trees(fp)) >= MAX_TREES_PER_KEY:
        raise Refused(f"one key holds at most {MAX_TREES_PER_KEY} trees", 429)
    now = int(time.time())
    # the id comes from the signed request, so the same request sent twice makes one tree
    tid = "fam_" + hashlib.sha256(f"{fp}:{nonce}".encode()).hexdigest()[:16]
    tree: Dict[str, Any] = {
        "format": FORMAT, "id": tid, "title": _text(d.get("title"), 200, "the title", True), "at": now, "self": "",
        "public": False, "living": "hide",
        "members": {fp: {"handle": _text(d.get("handle"), 60, "your name", True), "role": "owner", "at": now}}, "past": {},
        "invites": [], "people": {}, "links": {}, "facts": {}, "sources": {}, "proposals": {}, "leads": {}, "searches": {},
        "log": [], "_nonces": [nonce]}
    if d.get("name"):
        _apply(tree, [{"kind": "person", "name": d["name"], "living": True}], fp, {"at": now}, fp)
        tree["self"] = next(iter(tree["people"]))
    _log(tree, fp, "started the tree", tree["title"])
    path = _path(tid)
    with _Locked(path):
        if path.exists():
            raise Refused("already made", 409)
        _write(path, tree)
    _remember(fp, tid)
    return {"ok": True, "tree": tid}


def do(public_key: Any, payload: Any, signature: Any, check: Optional[Callable[..., Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Answer one signed request. `payload` is the JSON TEXT the person signed, {op, tree, data, nonce, ts}; the signature is
    over SIGN_PREFIX + that text, so what was signed is exactly what is read. `check` is the checker, for a proof."""
    if not all(isinstance(x, str) for x in (public_key, payload, signature)):
        raise Refused("public_key, payload and signature are needed")
    try:
        good = signing.verify_bytes((SIGN_PREFIX + payload).encode("utf-8"), signature, public_key)
    except Exception:  # noqa: BLE001 — no cryptography here means nothing can be proven, so nothing is written
        raise Refused("signatures cannot be checked on this server", 503) from None
    if not good:
        raise Refused("the signature does not match", 401)
    try:
        req = json.loads(payload)
    except (ValueError, RecursionError):
        raise Refused("the request is not JSON") from None
    if not isinstance(req, dict) or not isinstance(req.get("data") or {}, dict):
        raise Refused("the request is not an object")
    ts, nonce, op, d = req.get("ts"), str(req.get("nonce") or ""), req.get("op"), req.get("data") or {}
    if not isinstance(ts, (int, float)) or abs(time.time() - ts) > FRESH_S:
        raise Refused("this request is too old, or this device's clock is wrong", 401)
    if not 8 <= len(nonce) <= 100:
        raise Refused("a nonce is needed")
    fp = identity.fingerprint(public_key)

    if op == "mine":
        out = []
        for tid in _my_trees(fp):
            try:
                t = _load(tid)
            except Refused:
                continue
            if fp in t["members"]:
                out.append({"id": tid, "title": t["title"], "role": _role(t, fp),
                            "waiting": sum(p["state"] == "waiting" for p in t["proposals"].values())})
        return {"ok": True, "me": fp, "trees": out}
    if op == "create":
        return _create(fp, d, nonce)

    tid = str(req.get("tree") or "")
    if op in ("read", "export", "lattice", "two_trees", "proof"):
        tree = _load(tid)
        _can(tree, fp, *ROLES)
        if op == "lattice":
            with _Indexed(tree):
                return {"ok": True, **lattice(tree, str(d.get("person") or tree["self"]), d.get("leads") is True)}
        if op in ("two_trees", "proof"):
            with _Indexed(tree):
                return {"ok": True, **(two_trees(tree) if op == "two_trees" else proof_of(tree, d, check))}
        return {"ok": True, **(member_view(tree, fp) if op == "read" else export(tree, d.get("format"), whole=True))}

    path = _path(tid)
    with _Locked(path):
        tree = _load(tid)
        if op != "join":
            _can(tree, fp, *ROLES)
        if nonce in tree["_nonces"]:
            raise Refused("this request was already used", 409)
        if op == "delete":
            _can(tree, fp, "owner")
            if d.get("title") != tree["title"]:
                raise Refused("type the tree's title to delete it")
            members = list(tree["members"])
            path.unlink()
        elif op in OPS:
            out = OPS[op](tree, fp, d)
            tree["_nonces"] = (tree["_nonces"] + [nonce])[-2000:]
            _write(path, tree)
        else:
            raise Refused("unknown request")
    if op == "delete":
        for m in members:
            _remember(m, tid, keep=False)
        return {"ok": True}
    if op == "join":
        _remember(fp, tid)
    if out.pop("_forget", None):
        _remember(str(d["member"]), tid, keep=False)
    return {"ok": True, **out}


# ── what is shown ──

def _shown(tree: Dict[str, Any], item: Dict[str, Any]) -> Dict[str, Any]:
    out = {**item, "status": status_of(tree, item), "problems": problems_of(tree, item)}
    if "relation" in item:
        out["warnings"] = link_warnings(tree, item)
        out["basis"] = "record" if any(SOURCE_TYPES[s["type"]][1] == "link" and w for s, w in _proofs(tree, item)) \
            else "first_hand"
    return out


def in_tree(tree: Dict[str, Any]) -> Set[str]:
    """The starting person, and everyone a confirmed link holds."""
    out = {tree["self"]} if tree.get("self") else set()
    for k in tree["links"].values():
        if _confirmed(tree, k):
            out |= {k[e] for e in (("parent", "child") if k["relation"] == "parent" else ("a", "b"))}
    return out


def member_view(tree: Dict[str, Any], fp: str) -> Dict[str, Any]:
    with _Indexed(tree):
        return _member_view(tree, fp)


def _member_view(tree: Dict[str, Any], fp: str) -> Dict[str, Any]:
    living, inside = living_people(tree), in_tree(tree)
    names = {**tree["past"], **{m: v["handle"] for m, v in tree["members"].items()}}
    waiting = []
    for p in tree["proposals"].values():
        if p["state"] == "waiting":
            trial = _trial(tree)
            try:
                weighed = _weigh(trial, _apply(trial, p["items"], p["by"], {"at": p["at"]}, p["by"]))
            except Refused as e:             # the tree moved under it
                weighed = {"problems": [{"item": "the proposal", "why": str(e)}], "warnings": []}
            waiting.append({**p, **weighed})
    return {
        "id": tree["id"], "title": tree["title"], "self": tree["self"], "public": tree["public"], "living": tree["living"],
        "me": fp, "role": _role(tree, fp), "handles": names,
        "members": [{"id": m, **v} for m, v in tree["members"].items()],
        "people": {i: {**p, "in_tree": i in inside, "may_be_living": i in living, "conflicts": conflicts_of(tree, i)}
                   for i, p in tree["people"].items()},
        "links": {i: _shown(tree, k) for i, k in tree["links"].items()},
        "facts": {i: _shown(tree, f) for i, f in tree["facts"].items()},
        "sources": tree["sources"], "leads": tree["leads"], "searches": tree["searches"], "waiting": waiting,
        "decided": [{k: v for k, v in p.items() if k != "items"} for p in tree["proposals"].values()
                    if p["state"] != "waiting"][-50:],
        "log": tree["log"][-200:],
        "source_types": {k: {"label": v[0], "proves": v[1]} for k, v in SOURCE_TYPES.items()}}


def _mask(text: str, hidden: List[str]) -> str:
    """The words of a record with the name of each hidden living person covered. It can only cover people the tree knows."""
    for name in hidden:
        parts = _names(name)
        forms = [parts] + ([[parts[0], parts[-1]]] if len(parts) > 2 else [])
        for f in forms:
            if len(f) > 1:
                text = re.sub(r"\b" + r"[\W_]+".join(map(re.escape, f)) + r"\b", "[a living person]", text, flags=re.I)
    return text


def public_tree(tree: Dict[str, Any]) -> Dict[str, Any]:
    with _Indexed(tree):
        return _public_tree(tree)


def _public_tree(tree: Dict[str, Any]) -> Dict[str, Any]:
    """The confirmed tree with nothing in it about anyone who may be living but, if the owner chose so, a name. Leads,
    searches, proposals, members and the log are the family's own and never here."""
    living, inside = living_people(tree), in_tree(tree)
    hide = tree["living"] != "name"
    masked = [tree["people"][p]["name"] for p in living] if hide else []

    def cover(s: str) -> str:
        return _mask(s, masked)

    people = {}
    for i in inside:
        p = tree["people"][i]
        people[i] = ({"id": i, "name": "Living person" if hide else p["name"], "may_be_living": True, "conflicts": []}
                     if i in living else {"id": i, "name": p["name"], "sex": p["sex"], "may_be_living": False,
                                          "conflicts": conflicts_of(tree, i)})
    used: Set[str] = set()

    def bare(item: Dict[str, Any], about: List[str]) -> Dict[str, Any]:
        out = {k: item[k] for k in ("id", "relation", "by", "parent", "child", "a", "b", "person", "kind", "date", "place") if k in item}
        out["status"] = "confirmed"
        if any(p in living for p in about):
            out.pop("by", None)
            return {**out, "withheld": "the proof names someone who may be living, so the family keeps it"}
        proofs = []
        for p in item["proofs"]:
            src = tree["sources"].get(p["source"])
            if src:
                used.add(p["source"])
                proofs.append({"source": p["source"], "words": cover(p["words"] or src["words"])})
        return {**out, "proofs": proofs, "text": cover(item.get("text", "")), "identifies": cover(item.get("identifies", "")),
                "conflicts": [{"says": cover(c["says"])} for c in item["conflicts"]],
                "basis": _shown(tree, item).get("basis", "record")}

    links = {i: bare(k, [k[e] for e in ("parent", "child", "a", "b") if e in k])
             for i, k in tree["links"].items() if _confirmed(tree, k)}
    facts = {i: bare(f, [f["person"]]) for i, f in tree["facts"].items()
             if f["person"] in inside and f["person"] not in living and f["kind"] not in BRANCHES and _confirmed(tree, f)}
    # a dead man's branch is his living sons' too, so no branch is ever shown in public
    # a source's own full words are left out: they can name people the quoted sentence does not
    sources = {i: {"id": i, "type": s["type"], "citation": cover(s["citation"]), "url": s["url"], "held_at": s["held_at"],
                   "words": ""} for i, s in tree["sources"].items() if i in used}
    return {"format": FORMAT, "id": tree["id"], "title": tree["title"], "self": tree["self"], "public": True,
            "living": tree["living"], "people": people, "links": links, "facts": facts, "sources": sources,
            "source_types": {k: {"label": v[0], "proves": v[1]} for k, v in SOURCE_TYPES.items()}}


def public_view(tree_id: str) -> Dict[str, Any]:
    tree = _load(tree_id)
    if not tree["public"]:
        raise Refused("no such tree", 404)
    return public_tree(tree)


def export(tree: Dict[str, Any], fmt: Any, whole: bool) -> Dict[str, Any]:
    """The tree as a file. `whole` is a member's copy, with the leads and the log; otherwise it is the public view."""
    from . import family_formats
    if fmt not in ("json", "gedcom"):
        raise Refused("export as json or gedcom")
    view = {k: v for k, v in tree.items() if k not in ("_nonces", "invites")} if whole else public_tree(tree)
    name = re.sub(r"[^A-Za-z0-9]+", "-", tree["title"]).strip("-").lower() or "family"
    if fmt == "json":
        return {"filename": f"{name}.json", "content": json.dumps(view, ensure_ascii=False, indent=1)}
    if whole:
        with _Indexed(tree):
            living = living_people(tree)
        view["people"] = {i: {**p, "may_be_living": i in living} for i, p in tree["people"].items()}
        view["links"] = {i: k for i, k in tree["links"].items() if _confirmed(tree, k)}
        view["facts"] = {i: f for i, f in tree["facts"].items() if _confirmed(tree, f)}
    return {"filename": f"{name}.ged", "content": family_formats.to_gedcom(view)}


def public_export(tree_id: str, fmt: Any) -> Dict[str, Any]:
    tree = _load(tree_id)
    if not tree["public"]:
        raise Refused("no such tree", 404)
    return export(tree, fmt, whole=False)
