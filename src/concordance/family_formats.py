"""A family tree as a file: GEDCOM 5.5.1 out and in, and our own JSON back in. No lock-in.

Out, the confirmed tree goes to GEDCOM with each link's proof beside it: the source and its quoted words are cited on the
family record, which every other program reads. In, a GEDCOM brings people, facts and links as LEADS: another program's tree
does not say which record states a link, so nothing joins until somebody confirms it against its source.
"""
from __future__ import annotations

import json
import re
import time
from typing import Any, Dict, Iterator, List, Optional, Set, Tuple

from . import family as fam

_EVENTS = {"birth": "BIRT", "death": "DEAT", "burial": "BURI", "residence": "RESI", "occupation": "OCCU"}
_KINDS = {**{v: k for k, v in _EVENTS.items()}, "CHR": "other", "BAPM": "other", "EVEN": "other"}


# ── out ──

def _lines(level: int, tag: str, value: str = "") -> Iterator[str]:
    """One GEDCOM value: CONT for each new line in it, CONC where a line would pass the 255 the format allows."""
    head = f"{level} {tag}"
    for part in (value or "").replace("\r", "").split("\n"):
        # an @ is doubled, and a value is never cut beside a space, which readers drop
        part = part.replace("@", "@@")
        while True:
            cut = 180
            if len(part) > cut:
                while cut > 1 and (part[cut - 1] == " " or part[cut] == " " or "@" in part[cut - 1:cut + 1]):
                    cut -= 1
            chunk, part = (part[:cut], part[cut:]) if len(part) > 180 else (part, "")
            yield f"{head} {chunk}" if chunk else head
            head = f"{level + 1} CONC"
            if not part:
                break
        head = f"{level + 1} CONT"


def _gedname(name: str) -> str:
    words = name.replace("/", " ").split()
    if len(words) > 2 and words[-1].rstrip(".").lower() in ("jr", "sr", "ii", "iii", "iv"):
        return f"{' '.join(words[:-2])} /{words[-2]}/ {words[-1]}"
    return f"{' '.join(words[:-1])} /{words[-1]}/" if len(words) > 1 else name


def to_gedcom(view: Dict[str, Any]) -> str:
    """`view` holds people, links, facts and sources, already only what may be written."""
    people, links, facts, sources = view["people"], view["links"].values(), view["facts"].values(), view["sources"]
    ids = {p: f"@I{n}@" for n, p in enumerate(people, 1)}
    sids = {s: f"@S{n}@" for n, s in enumerate(sources, 1)}

    # a family is a set of parents: gather each child under theirs, then add the couples that have none
    parents: Dict[str, List[Dict[str, Any]]] = {}
    for k in links:
        if k["relation"] == "parent":
            parents.setdefault(k["child"], []).append(k)
    families: Dict[Tuple[str, ...], Dict[str, List[Any]]] = {}
    for child, ks in parents.items():
        for i in range(0, len(ks), 2):       # a third recorded parent makes a second family, as GEDCOM has two seats
            pair = ks[i:i + 2]
            f = families.setdefault(tuple(sorted(k["parent"] for k in pair)), {"children": [], "links": []})
            f["children"].append(child)
            f["links"] += pair
    for k in links:
        if k["relation"] == "couple":
            families.setdefault(tuple(sorted((k["a"], k["b"]))), {"children": [], "links": []})["links"].append(k)
    fids = {key: f"@F{n}@" for n, key in enumerate(families, 1)}

    out: List[str] = ["0 HEAD", "1 SOUR NARROWHIGHWAY", "2 NAME Narrow Highway family tree", "1 GEDC", "2 VERS 5.5.1",
                      "2 FORM LINEAGE-LINKED", "1 CHAR UTF-8", "1 SUBM @U1@"]

    def cite(level: int, item: Dict[str, Any], about: str = "") -> None:
        for p in item.get("proofs", []):
            if p["source"] in sids:
                out.append(f"{level} SOUR {sids[p['source']]}")
                words = p["words"] or sources[p["source"]].get("words") or ""
                if words:
                    out.append(f"{level + 1} DATA")
                    out.extend(_lines(level + 2, "TEXT", words))
                note = " ".join(x for x in (about, item.get("identifies", "")) if x)
                if note:
                    out.extend(_lines(level + 1, "NOTE", note))
        for c in item.get("conflicts", []):
            out.extend(_lines(level, "NOTE", f"Records disagree. {about} {c['says']}".replace("  ", " ")))

    for pid, p in people.items():
        out.append(f"0 {ids[pid]} INDI")
        out.extend(_lines(1, "NAME", _gedname(p["name"])))
        if p.get("sex"):
            out.append(f"1 SEX {p['sex']}")
        if p.get("may_be_living"):
            out.append("1 RESN privacy")
        for f in facts:
            if f["person"] != pid:
                continue
            tag = _EVENTS.get(f["kind"], "EVEN")
            if tag == "OCCU":
                out.extend(_lines(1, "OCCU", f.get("text") or ""))
            else:
                out.append(f"1 {tag}")
                if tag == "EVEN":
                    out.append(f"2 TYPE {f['kind']}")
            for sub, val in (("DATE", f["date"]), ("PLAC", f["place"]), ("NOTE", f.get("text") if tag != "OCCU" else "")):
                if val:
                    out.extend(_lines(2, sub, val))
            cite(2, f)
        for key, f in families.items():
            if pid in f["children"]:
                out.append(f"1 FAMC {fids[key]}")
                if any(k.get("by") == "adoption" and k.get("child") == pid for k in f["links"]):
                    out.append("2 PEDI adopted")
            if pid in key:
                out.append(f"1 FAMS {fids[key]}")
    for key, f in families.items():
        out.append(f"0 {fids[key]} FAM")
        # HUSB and WIFE are the format's two seats; where the sex is not recorded, the seat says nothing about it
        seats = sorted(key, key=lambda p: {"M": 0, "F": 2}.get(people[p].get("sex", ""), 1))
        if len(seats) == 1:
            out.append(f"1 {'WIFE' if people[seats[0]].get('sex') == 'F' else 'HUSB'} {ids[seats[0]]}")
        else:
            out += [f"1 HUSB {ids[seats[0]]}", f"1 WIFE {ids[seats[1]]}"]
        out += [f"1 CHIL {ids[c]}" for c in f["children"]]
        for k in f["links"]:
            ends = (k["child"], "child of", k["parent"]) if k["relation"] == "parent" else (k["a"], "and", k["b"])
            cite(1, k, f"{people[ends[0]]['name']} {ends[1]} {people[ends[2]]['name']}.")
    for sid, s in sources.items():
        out.append(f"0 {sids[sid]} SOUR")
        out.extend(_lines(1, "TITL", s["citation"]))
        if s.get("url") or s.get("held_at"):
            out.extend(_lines(1, "PUBL", s.get("url") or s["held_at"]))
        if s.get("words"):
            out.extend(_lines(1, "TEXT", s["words"]))
        out.extend(_lines(1, "NOTE", fam.SOURCE_TYPES[s["type"]][0]))
    out += ["0 @U1@ SUBM", "1 NAME Narrow Highway family tree", "0 TRLR"]
    return "\r\n".join(out) + "\r\n"


# ── in ──

_LINE = re.compile(r"\s*(\d{1,2})\s+(?:(@[^@\s]+@)\s+)?([A-Za-z0-9_]+)(?: (.*))?$")


class _Node:
    __slots__ = ("xref", "tag", "value", "kids")

    def __init__(self, xref: str, tag: str, value: str):
        self.xref, self.tag, self.value, self.kids = xref, tag, value, []

    def all(self, *tags: str) -> List["_Node"]:
        return [k for k in self.kids if k.tag in tags]

    def text(self, tag: Optional[str] = None) -> str:
        """The value with its CONC and CONT lines joined; with a tag, the first such child's."""
        if tag:
            kids = self.all(tag)
            return kids[0].text() if kids else ""
        s = self.value
        for k in self.kids:
            if k.tag in ("CONC", "CONT"):
                s += ("\n" if k.tag == "CONT" else "") + k.value
        return s.replace("@@", "@").strip()


def _parse(text: str) -> Dict[str, List[_Node]]:
    root = _Node("", "ROOT", "")
    stack = [root]
    for raw in text.lstrip("\ufeff").splitlines():
        m = _LINE.match(raw)
        if not m:
            if raw.strip() and len(stack) > 1:       # a line some programs break without a CONT
                stack[-1].value += "\n" + raw
            continue
        level, node = int(m[1]), _Node(m[2] or "", m[3].upper(), m[4] or "")
        del stack[min(level, len(stack) - 1) + 1:]
        stack[-1].kids.append(node)
        stack.append(node)
    out: Dict[str, List[_Node]] = {}
    for n in root.kids:
        out.setdefault(n.tag, []).append(n)
    return out


def _clip(s: str, n: int) -> str:
    return s if len(s) <= n else s[:n - 1] + "…"


def _read_gedcom(tree: Dict[str, Any], text: str, name: str, by: str) -> Dict[str, Any]:
    top = _parse(text)
    if "HEAD" not in top or "INDI" not in top:
        raise fam.Refused("this is not a GEDCOM file with people in it")
    if len(top["INDI"]) > fam.MAX_IMPORT_PEOPLE:
        raise fam.Refused(f"this file has {len(top['INDI'])} people; the most is {fam.MAX_IMPORT_PEOPLE}")
    pairs = {fam.pair_key(k): k["id"] for k in tree["links"].values()}

    def put(xref: str, item: Dict[str, Any]) -> str:
        """One item in as a lead, remembering the file and the record in it that it came from."""
        before = {t: len(tree[t]) for t in ("people", "sources", "links", "facts")}
        fam._apply(tree, [item], by, {"at": int(time.time()), "from": {"file": name, "record": xref}}, None, pairs)
        table = next(t for t in before if len(tree[t]) > before[t])
        return next(reversed(tree[table]))

    def link(url: str) -> str:
        m = re.search(r"https?://\S+", url)
        return m[0][:2000] if m else ""

    sources: Dict[str, str] = {}
    for s in top.get("SOUR", []):
        cite = " ".join(x for x in (s.text("AUTH"), s.text("TITL")) if x) or f"Source {s.xref.strip('@')} in {name}"
        # what kind of record it is, only a person can say; "other" can carry a link once somebody confirms it
        label = s.text("NOTE")
        kind = next((k for k, v in fam.SOURCE_TYPES.items() if v[0] == label), "other")
        sources[s.xref] = put(s.xref, {"kind": "source", "type": kind, "citation": _clip(cite, 1000),
                                       "url": link(s.text("PUBL") + " " + s.text("TITL")),
                                       "words": _clip(s.text("TEXT"), 20000)})

    def proofs(node: _Node) -> List[Dict[str, str]]:
        out = []
        for c in node.all("SOUR"):
            sid = sources.get(c.value.strip())
            if sid is None and c.value.strip() and not c.value.strip().startswith("@"):
                sid = put("", {"kind": "source", "type": "other", "citation": _clip(c.text(), 1000), "url": link(c.text())})
            if sid:
                words = "\n".join(t.text() for d in c.all("DATA") for t in d.all("TEXT")) or c.text("TEXT")
                out.append({"source": sid, "words": _clip(words, 8000)})
        return out[:30]

    people: Dict[str, str] = {}
    n_facts = 0
    for p in top["INDI"]:
        full = re.sub(r"\s+", " ", p.text("NAME").replace("/", " ")).strip() or "Name not recorded"
        people[p.xref] = pid = put(p.xref, {"kind": "person", "name": _clip(full, 200), "sex": p.text("SEX")[:1],
                                            "living": False if p.all("DEAT", "BURI") else None})
        for e in p.kids:
            if e.tag in _KINDS or e.tag in ("DEAT", "BURI"):
                date, place = _clip(e.text("DATE"), 100), _clip(e.text("PLAC"), 300)
                said = _clip(" ".join(x for x in (e.text() if e.tag == "OCCU" else "", e.text("TYPE"), e.text("NOTE")) if x), 2000)
                if date or place or said:
                    put(p.xref, {"kind": "fact", "person": pid, "fact": _KINDS[e.tag], "date": date, "place": place,
                                 "text": said, "proofs": proofs(e)})
                    n_facts += 1
    adopted = {(p.xref, c.value.strip()) for p in top["INDI"] for c in p.all("FAMC") if c.text("PEDI").lower() == "adopted"}
    seen: Set[Tuple[str, str]] = set()
    n_links = 0
    for f in top.get("FAM", []):
        pair = [people[x.value.strip()] for x in f.all("HUSB", "WIFE") if x.value.strip() in people][:2]
        kids = [(people[x.value.strip()], "adoption" if (x.value.strip(), f.xref) in adopted else "birth")
                for x in f.all("CHIL") if x.value.strip() in people]
        cited = proofs(f)
        jobs = [{"relation": "parent", "parent": a, "child": c, "by": how} for c, how in kids for a in pair]
        if len(pair) == 2:
            jobs.append({"relation": "couple", "a": pair[0], "b": pair[1]})
        for j in jobs:
            ends = (j.get("parent") or j["a"], j.get("child") or j["b"])
            if ends in seen or ends[::-1] in seen or ends[0] == ends[1]:
                continue
            seen.add(ends)
            put(f.xref, {"kind": "link", **j, "proofs": cited})
            n_links += 1
    return {"people": len(people), "links": n_links, "facts": n_facts, "sources": len(sources), "confirmed": 0,
            "note": "links from another program come in as leads, and join the tree when you confirm each against its record"}


def _read_json(tree: Dict[str, Any], text: str, name: str, by: str, restore: bool) -> Dict[str, Any]:
    """Our own export. An owner bringing it into a tree with no links yet is restoring: what was accepted stays accepted,
    though the rule is still asked of every link. Anywhere else it is somebody's tree, and arrives as leads."""
    try:
        d = json.loads(text)
        tables = {t: list(d[t].values()) for t in ("people", "sources", "links", "facts")}
        extra = {t: list((d.get(t) or {}).values()) for t in ("leads", "searches")}
    except (ValueError, KeyError, AttributeError, TypeError, RecursionError):
        raise fam.Refused("this is not a family tree exported from here") from None
    if d.get("format") != fam.FORMAT or not all(isinstance(i, dict) for v in (*tables.values(), *extra.values()) for i in v):
        raise fam.Refused("this is not a family tree exported from here")
    if len(tables["people"]) > fam.MAX_IMPORT_PEOPLE:
        raise fam.Refused(f"the most people in one file is {fam.MAX_IMPORT_PEOPLE}")
    restore = restore and not tree["links"]
    start = tree["self"] if restore else ""
    ids: Dict[str, str] = {}
    pairs = {fam.pair_key(k): k["id"] for k in tree["links"].values()}

    def put(table: str, old: Dict[str, Any], item: Dict[str, Any]) -> str:
        fam._apply(tree, [item], by, {"at": int(time.time()), "from": {"file": name, "record": str(old.get("id"))}},
                   None, pairs)
        new = next(reversed(tree[table]))
        ids[str(old.get("id"))] = new
        was = old.get("added") or {}
        if was:                              # who first added it, and when, stays with it
            tree[table][new]["added"]["first"] = {"by": str((d.get("members") or {}).get(was.get("by"), {}).get("handle")
                                                            or (d.get("past") or {}).get(was.get("by")) or "")[:60],
                                                  "at": was.get("at") if isinstance(was.get("at"), int) else 0}
        return new

    for p in tables["people"]:
        if restore and start and p.get("id") == d.get("self") and tree["people"][start]["name"] == p.get("name"):
            ids[str(p["id"])] = start        # the person this tree was started with is the one in the file
            if p.get("sex") in ("M", "F"):
                tree["people"][start]["sex"] = p["sex"]
            continue
        put("people", p, {**p, "kind": "person", "ref": None})
    if restore and ids.get(str(d.get("self"))):
        tree["self"] = ids[str(d["self"])]
    for s in tables["sources"]:
        put("sources", s, {**s, "kind": "source", "ref": None})

    def again(item: Dict[str, Any]) -> Dict[str, Any]:
        moved = {k: ids.get(str(item[k]), "") for k in ("parent", "child", "a", "b", "person", "about") if item.get(k)}
        known = [p for p in item.get("proofs") or [] if isinstance(p, dict) and str(p.get("source")) in ids]
        return {**item, **moved, "ref": None, "proofs": [{**p, "source": ids[str(p["source"])]} for p in known]}

    for table, kind in (("links", "link"), ("facts", "fact")):
        for i in tables[table]:
            item = again(i)
            if table == "facts":
                item["fact"] = i.get("kind")
            new = tree[table][put(table, i, {**item, "kind": kind})]
            new["conflicts"] = [{"says": fam._text(c.get("says"), 2000, "a conflict"), "source": ids.get(str(c.get("source")), ""),
                                 "added": new["added"]} for c in i.get("conflicts") or [] if isinstance(c, dict)]
            if restore and i.get("accepted"):
                new["accepted"] = {"by": by, "at": int(time.time())}
    # counted after all are in: a first-hand link leans on the links below it
    brought = set(ids.values())
    n_confirmed = sum(fam._confirmed(tree, i) for t in ("links", "facts") for i in tree[t].values() if i["id"] in brought)
    for i in extra["leads"]:
        put("leads", i, {**again(i), "kind": "lead"})
        if isinstance(i.get("closed"), dict):
            tree["leads"][next(reversed(tree["leads"]))]["closed"] = {
                "by": by, "at": int(time.time()), "outcome": fam._text(i["closed"].get("outcome"), 2000, "the outcome")}
    for i in extra["searches"]:
        fam._op_search(tree, by, {**again(i)})
    return {"people": len(tables["people"]), "links": len(tables["links"]), "facts": len(tables["facts"]),
            "sources": len(tables["sources"]), "confirmed": n_confirmed,
            "note": "restored, with every link asked for its proof again" if restore else "brought in as leads"}


def read_file(tree: Dict[str, Any], text: str, name: str, by: str, restore: bool) -> Dict[str, Any]:
    if text.lstrip("\ufeff \r\n\t").startswith("{"):
        return _read_json(tree, text.lstrip("\ufeff"), name, by, restore)
    return _read_gedcom(tree, text, name, by)
