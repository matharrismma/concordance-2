"""The proof rules of the family tree: what a parent-and-child link needs before it may stand.

A family tree is mostly claims copied from other trees. Here a link stands only when a record states it (or several
records, read together, show it) AND a keeper of the tree has approved it. Everything else is kept as a lead, apart.

The page runs the same rules in the browser (site/family-rules.js) so a person sees what is missing while typing. The
server runs these, so a link cannot be approved by a client that skipped them. tests/test_kin.py runs both over the same
cases and holds the sentences equal.

Pure functions, stdlib only, no I/O. Imports nothing from the engine.
"""
from __future__ import annotations

import time
from typing import Any, Dict, Iterable, List, Optional, Set

INDEX, OTHER_TREE, FIRST_HAND = "Index entry", "Someone else’s tree", "First-hand knowledge"
TYPES = ("Census", "Obituary or newspaper", "Birth, marriage or death record", "Will, land or court record",
         "Military or pension file", "Church or cemetery record", INDEX, FIRST_HAND, OTHER_TREE)
MATCH = ("Full name", "Age or birth date", "Place", "Husband or wife", "Children", "Brothers or sisters",
         "Parents named elsewhere", "Work or military service")
LIVING_YEARS = 110      # with no known death, a person is taken as living until born longer ago than this


def is_living(p: Dict[str, Any], year: Optional[int] = None) -> bool:
    """Living unless a death is known, or the birth is more than LIVING_YEARS ago. Unknown counts as living."""
    if p.get("living"):
        return True
    if p.get("died"):
        return False
    return not (p.get("by") and (year or time.gmtime().tm_year) - p["by"] > LIVING_YEARS)


def approved_parents(links: Dict[str, Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """{child id: [approved parent links]}, read once so a large tree is not walked again for every link."""
    up: Dict[str, List[Dict[str, Any]]] = {}
    for link in links.values():
        if link.get("ok"):
            up.setdefault(link["a"], []).append(link)
    return up


def above(person: str, up: Dict[str, List[Dict[str, Any]]]) -> Set[str]:
    """Everyone above a person, following approved links."""
    seen: Set[str] = set()
    todo = [person]
    while todo:
        for link in up.get(todo.pop(), ()):
            if link["b"] not in seen:
                seen.add(link["b"])
                todo.append(link["b"])
    return seen


def check(link: Dict[str, Any], people: Dict[str, Any], records: Dict[str, Any], links: Dict[str, Any],
          up: Optional[Dict[str, List[Dict[str, Any]]]] = None) -> List[str]:
    """What is missing, as plain sentences. An empty list means the proof is complete."""
    child, parent = people.get(link["a"]), people.get(link["b"])
    if not child or not parent:
        return ["Both people must be in the tree file."]
    if link["a"] == link["b"]:
        return ["A person cannot be their own parent."]
    if up is None:
        up = approved_parents(links)
    miss: List[str] = []
    recs = [records[r] for r in dict.fromkeys(link.get("recs") or []) if r in records]
    real = [r for r in recs if r["type"] not in (INDEX, OTHER_TREE)]
    first = any(r["type"] == FIRST_HAND for r in recs)
    if not recs:
        miss.append("Attach a record.")
    elif not real:
        miss.append("An index entry or someone else’s tree is not enough alone. Attach the record it points to.")
    if first and all(r["type"] == FIRST_HAND for r in real) and not child.get("living"):
        miss.append("First-hand knowledge only proves the parents of someone living. Attach a record.")
    says = (link.get("says") or "").strip()
    if link.get("basis") == "together":
        if len(recs) < 2:
            miss.append("Reading several records together needs at least two.")
        if len(says) < 60:
            miss.append("Explain, record by record, how they add up.")
    elif len(says) < 15:
        miss.append("Write what the record says about the relationship.")
    if not first and len(set(link.get("match") or [])) < 2:
        miss.append("Tick at least two details that show it is the same person.")
    if child.get("by") and parent.get("by") and child["by"] - parent["by"] < 12:
        miss.append("The birth years do not fit: the parent would have been under 12.")
    if child.get("by") and parent.get("dy") and child["by"] - parent["dy"] > 1:
        miss.append("The parent died before the child was born.")
    if link["a"] in above(link["b"], up):
        miss.append("This would make someone their own ancestor.")
    if len({o["b"] for o in up.get(link["a"], ()) if o["id"] != link["id"] and o["b"] != link["b"]}) >= 2:
        miss.append("This person already has two proven parents.")
    return miss


def unproven(ids: Iterable[str], people: Dict[str, Any], records: Dict[str, Any], links: Dict[str, Any]) -> List[str]:
    """Every distinct sentence still missing across these links, in order."""
    up = approved_parents(links)
    return list(dict.fromkeys(m for i in ids for m in check(links[i], people, records, links, up)))


def soundex(name: str) -> str:
    """The surname code on the 1880 to 1920 census card films: Smith and Smyth are both S530."""
    s = [c for c in str(name).upper() if "A" <= c <= "Z"]
    if not s:
        return ""
    codes = {c: d for d, cs in enumerate(("BFPV", "CGJKQSXZ", "DT", "L", "MN", "R"), 1) for c in cs}
    out, prev = s[0], codes.get(s[0], 0)
    for c in s[1:]:
        k = codes.get(c, 0)
        if k and k != prev:
            out += str(k)
        if c not in "HW":
            prev = k
    return (out + "000")[:4]
