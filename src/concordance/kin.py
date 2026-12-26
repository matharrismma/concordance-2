"""Family trees a family keeps together: private to the people invited, and nothing joins without its record.

WHO MAY OPEN A TREE. There is no account. Every request, a read as much as a write, is signed on the device by a key
born there (site/nh-keys.js), and a tree answers only the keys on its own list of members. A key joins the list by an
invitation: a link used once, that runs out, of which only a hash is kept here. A stranger, a wrong key and a tree that
does not exist all get the same answer, so a tree cannot be probed for.

WHAT MAY STAND. A keeper approves; a helper sends additions to review; a reader reads. Approval runs the proof rules here
(kin_rules), so no client can approve a link its records do not carry. An approved link names who approved it and when.

THE LIVING. A person with no known death, born within 110 years or with no birth year, is kept with no name, date, place
or note. That is done here, on every way in, not left to the page.

THE REQUEST. {"msg": "<JSON text>", "sig": "<b64u>", "public_key": "<b64u>"}: the signature covers DOMAIN + the exact
bytes of msg, so no canonical form has to be agreed. msg holds act, at (unix seconds), nonce, tree and the act's own
fields. A signed request is good for five minutes, and a write is good once (its hash is kept in the tree until then).

WHAT THIS DOES NOT DO. Trees are plain files in data/kin/, which is never committed and never synced to another node
(replicate.py's allow list). They are not encrypted from whoever runs the server, and the page says so. A family that
wants nobody else to hold its tree keeps it in the browser, where the same page works with no server.

Stdlib + identity/signing only. Imports nothing from the engine that verifies and seals. Nothing here is generated.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import identity, kin_rules, signing
from .filelock import locked

DOMAIN = b"nh-kin:v1\n"
TTL_S = 300                         # how long a signed request is good for
COLS = ("people", "records", "links", "notes", "inbox")
ROLES = ("keeper", "helper", "reader")
MAX_TREE_BYTES = 6 * 1024 * 1024
MAX_PEOPLE = 5000
MAX_OPS = 500
MAX_MEMBERS = 100
MAX_INVITES = 30
MAX_WAITING_EACH = 40               # additions one member may have waiting for review
MAX_TREES_EACH = 20
LOG_KEPT = 1000

_TREE_ID = re.compile(r"kin_[0-9a-f]{24}")
_DOC_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,119}")
_WEB = re.compile(r"https?://[^\s\"'<>]+", re.I)


class Refused(Exception):
    """A request that is not answered, with the HTTP status, a stable code and a sentence for the person."""

    def __init__(self, status: int, code: str, msg: str, **more: Any):
        super().__init__(msg)
        self.status, self.code, self.msg, self.more = status, code, msg, more


def _bad(msg: str, **more: Any) -> Refused:
    return Refused(400, "BAD_REQUEST", msg, **more)


def _no_tree() -> Refused:
    # one answer for a stranger, a removed member and a tree that was never there
    return Refused(404, "NO_TREE", "There is no tree here for this key.")


def enabled() -> bool:
    """CONCORDANCE_KIN=0 stops the server keeping trees; the page still works in the browser alone."""
    return os.environ.get("CONCORDANCE_KIN", "1").strip().lower() not in ("0", "false", "off", "no")


# ── files ──────────────────────────────────────────────────────────────────────────────────────────
def _dir(sub: str = "") -> Path:
    d = Path((os.environ.get("CONCORDANCE_DATA_DIR", "").strip() or "data")) / "kin" / sub
    d.mkdir(parents=True, exist_ok=True, mode=0o700)
    return d


def _read_json(p: Path) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


def _write_json(p: Path, value: Any) -> None:
    raw = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    tmp = p.with_suffix(".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(raw)
    tmp.replace(p)


def _setting(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name) or default)
    except ValueError:
        return default


def _room(trees: int = 0) -> None:
    """Refuse when this server holds as many trees, or as much, as it was told to: no one fills the disk from outside."""
    sizes = [p.stat().st_size for p in _dir().glob("kin_*.json")]
    if (len(sizes) + trees > _setting("CONCORDANCE_KIN_MAX_TREES", 2000)
            or sum(sizes) > _setting("CONCORDANCE_KIN_MAX_MB", 1024) * 1024 * 1024):
        raise Refused(503, "FULL", "This server is keeping as many trees as it can. A tree in your browser still works.")


def _tree_path(tid: Any) -> Path:
    if not isinstance(tid, str) or not _TREE_ID.fullmatch(tid):
        raise _no_tree()
    return _dir() / (tid + ".json")


def _mine(fp: str, change: Optional[Callable[[List[str]], List[str]]] = None) -> List[str]:
    """The trees a key is in. Kept as one small file per key, so finding yours never reads anyone else's."""
    p = _dir("members") / (fp + ".json")
    if change is None:
        return _read_json(p) or []
    with locked(str(p) + ".lock") as held:
        if not held:
            raise Refused(503, "BUSY", "The server is busy. Try again in a moment.")
        now = change(_read_json(p) or [])
        if now:
            _write_json(p, now)
        else:
            p.unlink(missing_ok=True)
        return now


# ── what a document may hold ───────────────────────────────────────────────────────────────────────
def _text(v: Any, most: int, what: str) -> str:
    if v is None:
        return ""
    if not isinstance(v, str):
        raise _bad(f"{what} should be text.")
    if len(v) > most:
        raise _bad(f"{what} is too long. The most is {most:,} characters.")
    if any("\ud800" <= c <= "\udfff" for c in v):
        raise _bad(f"{what} has a broken character in it.")
    return v.strip()


def _ids(v: Any, most: int, what: str) -> List[str]:
    if v is None:
        return []
    if not isinstance(v, list) or len(v) > most or not all(isinstance(x, str) and _DOC_ID.fullmatch(x) for x in v):
        raise _bad(f"{what} is not a list of ids.")
    return list(dict.fromkeys(v))


def _year(v: Any) -> Optional[int]:
    if v in (None, ""):
        return None
    if isinstance(v, bool) or not isinstance(v, int) or not 1000 <= v <= time.gmtime().tm_year + 1:
        raise _bad("A year should have four digits.")
    return v


def _person(d: Dict[str, Any]) -> Dict[str, Any]:
    p: Dict[str, Any] = {"id": d["id"], "n": _text(d.get("n"), 200, "A name"), "d": _text(d.get("d"), 600, "The short line")}
    facts = d.get("facts") or []
    if not isinstance(facts, list) or len(facts) > 80:
        raise _bad("A person can have up to 80 facts.")
    p["facts"] = [f for f in (_text(x, 2000, "A fact") for x in facts) if f]
    p["recs"] = _ids(d.get("recs"), 200, "A person's records")
    for k in ("by", "dy"):
        y = _year(d.get(k))
        if y:
            p[k] = y
    if d.get("died") or p.get("dy"):
        p["died"] = True
    # the one place a living person's details stop, whatever the page sent
    if d.get("living") or kin_rules.is_living(p):
        return {"id": d["id"], "n": "", "living": True}
    return p


def _record(d: Dict[str, Any]) -> Dict[str, Any]:
    if d.get("type") not in kin_rules.TYPES:
        raise _bad("Choose the kind of record from the list.")
    u = _text(d.get("u"), 2000, "The link to the record")
    if u and not _WEB.fullmatch(u):
        raise _bad("The link to a record should start with https:// and have no spaces.")
    return {"id": d["id"], "t": _text(d.get("t"), 500, "The record's title"), "type": d["type"], "u": u,
            "says": _text(d.get("says"), 20000, "The record's words"), "by": _text(d.get("by"), 80, "A name")}


def _link(d: Dict[str, Any]) -> Dict[str, Any]:
    if d.get("rel") != "parent":
        raise _bad("A link says who is a parent of whom.")
    a, b = _ids([d.get("a"), d.get("b")] if d.get("a") != d.get("b") else None, 2, "The people in a link") or (None, None)
    if not a:
        raise _bad("A person cannot be their own parent.")
    match = d.get("match") or []
    if not isinstance(match, list) or not all(isinstance(m, str) and m in kin_rules.MATCH for m in match):
        raise _bad("The matching details should come from the list.")
    return {"id": d["id"], "rel": "parent", "a": a, "b": b,
            "basis": "together" if d.get("basis") == "together" else "stated",
            "says": _text(d.get("says"), 10000, "The words that prove the link"),
            "clash": _text(d.get("clash"), 10000, "What disagrees"), "match": list(dict.fromkeys(match)),
            "recs": _ids(d.get("recs"), 60, "A link's records"), "by": _text(d.get("by"), 80, "A name"),
            "at": _text(d.get("at"), 20, "A date"), "ok": d.get("ok") is True}


def _note(d: Dict[str, Any]) -> Dict[str, Any]:
    n = {"id": d["id"], "p": (_ids([d.get("p")], 1, "The person in a note") if d.get("p") else [""])[0],
         "t": _text(d.get("t"), 4000, "A note"), "why": _text(d.get("why"), 6000, "A note"),
         "need": _text(d.get("need"), 4000, "A note")}
    if d.get("kind") == "log":
        n["kind"] = "log"
    return n


def _bundle(d: Dict[str, Any]) -> Dict[str, Any]:
    out = {"id": d["id"], "who": _text(d.get("who"), 80, "A name"), "at": _text(d.get("at"), 20, "A date")}
    if isinstance(d.get("key"), str):
        out["key"] = d["key"][:40]
    for c in ("people", "records", "links", "notes"):
        docs = d.get(c) or {}
        if not isinstance(docs, dict) or len(docs) > MAX_OPS:
            raise _bad(f"One addition can hold up to {MAX_OPS} of each kind.")
        out[c] = {i: _doc(c, i, x) for i, x in docs.items()}
    for link in out["links"].values():
        link["ok"] = False              # an addition never arrives approved
    return out


_SHAPE = {"people": _person, "records": _record, "links": _link, "notes": _note, "inbox": _bundle}


def _doc(col: str, doc_id: Any, d: Any) -> Dict[str, Any]:
    if not isinstance(doc_id, str) or not _DOC_ID.fullmatch(doc_id) or not isinstance(d, dict) or d.get("id") != doc_id:
        raise _bad("Something in that request has no proper id.")
    return _SHAPE[col](d)


# ── the signed request ─────────────────────────────────────────────────────────────────────────────
def _signed(envelope: Any) -> Tuple[str, Dict[str, Any], str]:
    """(the signer's id, the request, the request's hash), or Refused. Nothing is looked up before this passes."""
    if not enabled():
        raise Refused(503, "KIN_OFF", "This server is not keeping shared trees. A tree in your browser still works.")
    if not identity.signing_available():
        raise Refused(503, "KIN_OFF", "This server cannot check signatures, so it is not keeping shared trees.")
    e = envelope if isinstance(envelope, dict) else {}
    msg, sig, pub = e.get("msg"), e.get("sig"), e.get("public_key")
    if not (isinstance(msg, str) and isinstance(sig, str) and isinstance(pub, str)):
        raise Refused(401, "SIGNATURE_REQUIRED", "A family tree answers only a signed request: msg, sig and public_key.")
    raw = msg.encode("utf-8", "surrogatepass")
    if not signing.verify_bytes(DOMAIN + raw, sig, pub):
        raise Refused(401, "SIGNATURE_REQUIRED", "The signature does not match this key.")
    try:
        req = json.loads(msg)
    except (ValueError, RecursionError):
        req = None
    now = int(time.time())
    if not isinstance(req, dict) or isinstance(req.get("at"), bool) or not isinstance(req.get("at"), int):
        raise _bad("The signed message is not a request.")
    if not now - TTL_S <= req["at"] <= now + 120:
        raise Refused(401, "STALE", "The request ran out. Check that this device's clock is right.", now=now)
    return identity.fingerprint(pub), req, hashlib.sha256(raw).hexdigest()


def _member(tree: Dict[str, Any], fp: str) -> Optional[Dict[str, Any]]:
    return next((m for m in tree["members"] if m["key"] == fp), None)


def _load(tid: Any, fp: str, *roles: str) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    tree = _read_json(_tree_path(tid))
    me = _member(tree, fp) if tree else None
    if not tree or not me:
        raise _no_tree()
    if roles and me["role"] not in roles:
        raise Refused(403, "NOT_YOURS_TO_DO", "Only a keeper of this tree can do that." if roles == ("keeper",)
                      else "You can read this tree, but not add to it. Ask a keeper.")
    return tree, me


def _view(tree: Dict[str, Any], me: Dict[str, Any]) -> Dict[str, Any]:
    keeper = me["role"] == "keeper"
    data = {c: tree["data"][c] for c in COLS}
    if me["role"] == "reader":
        data["inbox"] = {}
    out = {"ok": True, "id": tree["id"], "title": tree["title"], "v": tree["v"], "role": me["role"], "handle": me["handle"],
           "members": [{"handle": m["handle"], "role": m["role"], "at": m["at"], "you": m is me,
                        **({"key": m["key"]} if keeper else {})} for m in tree["members"]], "data": data}
    if keeper:
        now = time.time()
        out["invites"] = [{"id": i["id"], "role": i["role"], "until": i["until"]} for i in tree["invites"] if i["until"] > now]
    return out


class _Change:
    """One write to one tree, under its lock: a signed request is taken once, and the file is replaced whole or not at all."""

    def __init__(self, req: Dict[str, Any], fp: str, digest: str, *roles: str):
        self.path, self.args = _tree_path(req.get("tree")), (req, fp, digest, roles)
        self.lock = locked(str(self.path) + ".lock")

    def __enter__(self) -> "_Change":
        req, fp, digest, roles = self.args
        if not self.lock.__enter__():
            self.lock.__exit__(None, None, None)
            raise Refused(503, "BUSY", "Someone else is saving to this tree. Try again in a moment.")
        try:
            if roles:
                self.tree, self.me = _load(req.get("tree"), fp, *roles)
            else:                       # joining: not a member yet, so the caller decides
                self.tree, self.me = _read_json(self.path), {"handle": "", "key": fp}
            if self.tree:
                now = int(time.time())
                seen = {h: t for h, t in self.tree["seen"].items() if t > now - 2 * TTL_S}
                if digest in seen:
                    raise Refused(409, "ALREADY_DONE", "That request was already carried out.")
                seen[digest] = now
                self.tree["seen"] = seen
        except BaseException:
            self.lock.__exit__(None, None, None)
            raise
        return self

    def log(self, did: str) -> None:
        self.tree["log"] = (self.tree["log"] + [{"at": int(time.time()), "who": self.me["handle"], "did": did}])[-LOG_KEPT:]

    def save(self) -> None:
        t = self.tree
        if len(t["data"]["people"]) > MAX_PEOPLE:
            raise Refused(413, "TREE_FULL", f"A shared tree can hold up to {MAX_PEOPLE:,} people.")
        size, was = len(json.dumps(t, ensure_ascii=False).encode("utf-8")), self.path.stat().st_size
        if size > MAX_TREE_BYTES:
            raise Refused(413, "TREE_FULL", "This tree is as large as the server keeps. Save the file and start a branch.")
        if size > was + 65536:          # a small change is always let through, so a full server still takes corrections
            _room()
        t["v"] += 1
        _write_json(self.path, t)

    def __exit__(self, *exc: Any) -> None:
        self.lock.__exit__(None, None, None)


# ── changing what the tree holds ───────────────────────────────────────────────────────────────────
def _put(tree: Dict[str, Any], me: Dict[str, Any], ops: List[Tuple[str, str, Optional[Dict[str, Any]]]]) -> List[list]:
    """Apply documents to a tree and hold it to its rules. Raises before anything is saved."""
    data, today = tree["data"], time.strftime("%Y-%m-%d", time.gmtime())
    touched: List[str] = []
    for col, i, doc in ops:
        before = data[col].get(i)
        if doc is None:
            data[col].pop(i, None)
            continue
        if col == "links":
            touched.append(i)
            doc["by"], doc["at"] = doc["by"] or me["handle"], doc["at"] or today
            if doc["ok"]:               # who approved it is said by the server, never by the page
                kept = before and before.get("ok")
                doc["okby"] = before.get("okby", "") if kept else me["handle"]
                doc["okat"] = before.get("okat", "") if kept else today
        data[col][i] = doc
    people, links = data["people"], data["links"]
    if any(link["a"] not in people or link["b"] not in people for link in links.values()):
        raise Refused(409, "LINK_LEFT", "A link would point to someone who is not in the tree. Remove the link first.")
    lacking = kin_rules.unproven([i for i in touched if i in links and links[i]["ok"]], people, data["records"], links)
    if lacking:
        raise Refused(422, "NOT_PROVEN", "The proof is not complete: " + " ".join(lacking), missing=lacking)
    return [[c, i, data[c].get(i)] for c, i, _ in ops]


def _fresh(tree: Dict[str, Any], b: Dict[str, Any]) -> Dict[str, Any]:
    """An addition may bring what is new. It may not write over a person, a record or an approved link already here."""
    data = tree["data"]
    return {**b, **{c: {i: d for i, d in b[c].items() if i not in data[c] or (c == "links" and not data[c][i]["ok"])}
                    for c in ("people", "records", "links", "notes")}}


def _count(b: Dict[str, Any]) -> str:
    plural = {"inbox": "waiting additions"}
    said = [f"{len(b[c])} {one if len(b[c]) == 1 else plural.get(c, c)}" for c, one in
            (("people", "person"), ("records", "record"), ("links", "link"), ("notes", "note"), ("inbox", "waiting addition"))
            if b.get(c)]
    return ", ".join(said) or "nothing new"


# ── the acts ───────────────────────────────────────────────────────────────────────────────────────
def _handle(v: Any) -> str:
    h = " ".join(_text(v, 40, "Your name or initials").split())
    if not h:
        raise _bad("Write your name or initials, so the family knows who you are.")
    return h


def _create(fp: str, req: Dict[str, Any], digest: str) -> Dict[str, Any]:
    title, handle = _text(req.get("title"), 80, "The tree's name"), _handle(req.get("handle"))
    if not title:
        raise _bad("Give the tree a name.")
    tid = "kin_" + digest[:24]          # from the signed request, so the same request twice makes one tree
    path = _tree_path(tid)
    if not path.exists():
        if len(_mine(fp)) >= MAX_TREES_EACH:
            raise Refused(409, "TOO_MANY", f"One key can be in up to {MAX_TREES_EACH} trees.")
        _room(trees=1)
        now = int(time.time())
        _write_json(path, {"id": tid, "title": title, "v": 1, "at": now, "seen": {}, "invites": [],
                           "members": [{"key": fp, "handle": handle, "role": "keeper", "at": now}],
                           "data": {c: {} for c in COLS}, "log": [{"at": now, "who": handle, "did": "started the tree"}]})
        _mine(fp, lambda ids: list(dict.fromkeys(ids + [tid])))
    return _view(*_load(tid, fp))


def _write(fp: str, req: Dict[str, Any], digest: str) -> Dict[str, Any]:
    ops = req.get("ops")
    if not isinstance(ops, list) or not 0 < len(ops) <= MAX_OPS:
        raise _bad(f"Send between 1 and {MAX_OPS} changes at a time.")
    clean = []
    for op in ops:
        if not isinstance(op, list) or len(op) != 3 or op[0] not in COLS or not isinstance(op[1], str):
            raise _bad("Each change names a collection, an id and a document.")
        clean.append((op[0], op[1], None if op[2] is None else _doc(op[0], op[1], op[2])))
    with _Change(req, fp, digest, "keeper") as c:
        done = _put(c.tree, c.me, clean)
        # counts, never ids: an id from someone's own file can be a living person's name
        for did, some in (("saved", [k for k, _, d in clean if d]), ("removed", [k for k, _, d in clean if d is None])):
            if some:
                c.log(f"{did} " + _count({k: [x for x in some if x == k] for k in COLS}))
        c.save()
        return {"ok": True, "v": c.tree["v"], "docs": done}


def _propose(fp: str, req: Dict[str, Any], digest: str) -> Dict[str, Any]:
    b = req.get("bundle")
    b = _doc("inbox", b.get("id") if isinstance(b, dict) else None, b)
    with _Change(req, fp, digest, "keeper", "helper") as c:
        inbox = c.tree["data"]["inbox"]
        if b["id"] in inbox:
            raise Refused(409, "ALREADY_DONE", "That addition is already waiting.")
        if sum(1 for x in inbox.values() if x.get("key") == fp) >= MAX_WAITING_EACH:
            raise Refused(409, "TOO_MANY", f"You have {MAX_WAITING_EACH} additions waiting. A keeper has to review some first.")
        b = _fresh(c.tree, b)
        if not any(b[k] for k in ("people", "records", "links", "notes")):
            raise Refused(409, "ALREADY_DONE", "Everything in that addition is already in the tree.")
        b.update(who=c.me["handle"], key=fp, at=time.strftime("%Y-%m-%d", time.gmtime()))
        for x in [*b["links"].values(), *b["records"].values()]:
            x["by"] = c.me["handle"]    # who added it is the key that signed it, not what the form says
        known = {**b["people"], **c.tree["data"]["people"]}
        if any(x["a"] not in known or x["b"] not in known for x in b["links"].values()):
            raise _bad("A link in that addition names someone who is not in it.")
        inbox[b["id"]] = b
        c.log(f"sent an addition for review ({_count(b)})")
        c.save()
        return {"ok": True, "v": c.tree["v"], "docs": [["inbox", b["id"], b]]}


def _review(fp: str, req: Dict[str, Any], digest: str) -> Dict[str, Any]:
    how = req.get("how")
    if how not in ("approve", "leads", "discard"):
        raise _bad("An addition is approved, kept as leads, or discarded.")
    with _Change(req, fp, digest, "keeper") as c:
        b = c.tree["data"]["inbox"].get(str(req.get("id")))
        if not b:
            raise Refused(409, "ALREADY_DONE", "That addition was already reviewed.")
        ops: List[Tuple[str, str, Optional[Dict[str, Any]]]] = [("inbox", b["id"], None)]
        if how != "discard":
            new = _fresh(c.tree, b)
            if how == "approve" and not new["links"]:
                raise Refused(422, "NOT_PROVEN", "There is no link in it to approve. Keep it as a lead.")
            for col in ("people", "records", "links", "notes"):
                ops += [(col, i, {**d, "ok": how == "approve"} if col == "links" else d) for i, d in new[col].items()]
        done = _put(c.tree, c.me, ops)
        c.log({"approve": "approved", "leads": "kept as leads", "discard": "discarded"}[how]
              + f" an addition from {b['who'] or 'someone'} ({_count(b)})")
        c.save()
        return {"ok": True, "v": c.tree["v"], "docs": done}


def _invite(fp: str, req: Dict[str, Any], digest: str) -> Dict[str, Any]:
    role, days = req.get("role"), req.get("days", 14)
    if role not in ROLES:
        raise _bad("An invitation is for a keeper, a helper or a reader.")
    if isinstance(days, bool) or not isinstance(days, int) or not 1 <= days <= 30:
        raise _bad("An invitation lasts from 1 to 30 days.")
    with _Change(req, fp, digest, "keeper") as c:
        now = int(time.time())
        live = [i for i in c.tree["invites"] if i["until"] > now]
        if len(live) >= MAX_INVITES:
            raise Refused(409, "TOO_MANY", f"There are {MAX_INVITES} open invitations. Cancel some first.")
        token = secrets.token_urlsafe(24)
        h = hashlib.sha256(token.encode()).hexdigest()
        c.tree["invites"] = live + [{"id": h[:12], "hash": h, "role": role, "until": now + days * 86400, "by": c.me["handle"]}]
        c.log(f"made an invitation for a {role}")
        c.save()
        # said once, here. It travels after the # of a link, which no server is sent.
        return {**_view(c.tree, c.me), "token": token}


def _join(fp: str, req: Dict[str, Any], digest: str) -> Dict[str, Any]:
    handle, token = _handle(req.get("handle")), req.get("token")
    no = Refused(404, "NO_INVITE", "This invitation does not work. It may have been used already, or it ran out. "
                 "Ask for a new one.")
    if not isinstance(token, str) or not isinstance(req.get("tree"), str) or not _TREE_ID.fullmatch(req["tree"]):
        raise no
    if not _tree_path(req["tree"]).exists():
        raise no
    with _Change(req, fp, digest) as c:
        h = hashlib.sha256(token.encode("utf-8", "surrogatepass")).hexdigest()
        found = next((i for i in (c.tree or {}).get("invites", []) if secrets.compare_digest(i["hash"], h)), None)
        if not found or found["until"] <= time.time():
            raise no
        if _member(c.tree, fp):
            return _view(*_load(req["tree"], fp))       # already in: the invitation is left for someone else
        if len(c.tree["members"]) >= MAX_MEMBERS or len(_mine(fp)) >= MAX_TREES_EACH:
            raise Refused(409, "TOO_MANY", "This tree has no room for another member, or this key is in too many trees.")
        c.me = {"key": fp, "handle": handle, "role": found["role"], "at": int(time.time())}
        c.tree["members"].append(c.me)
        c.tree["invites"] = [i for i in c.tree["invites"] if i is not found]
        c.log(f"joined as a {found['role']}")
        c.save()
        _mine(fp, lambda ids: list(dict.fromkeys(ids + [req["tree"]])))
        return _view(c.tree, c.me)


def _people(fp: str, req: Dict[str, Any], digest: str) -> Dict[str, Any]:
    """Cancel an invitation, change what a member may do, take a member off, rename the tree."""
    act = req["act"]
    with _Change(req, fp, digest, "keeper") as c:
        t, off = c.tree, None
        if act == "rename":
            t["title"] = _text(req.get("title"), 80, "The tree's name") or t["title"]
            c.log("renamed the tree")
        elif act == "uninvite":
            t["invites"] = [i for i in t["invites"] if i["id"] != req.get("id")]
            c.log("cancelled an invitation")
        else:
            m = _member(t, str(req.get("key")))
            if not m:
                raise Refused(409, "ALREADY_DONE", "That member is not in the tree.")
            if m["role"] == "keeper" and sum(x["role"] == "keeper" for x in t["members"]) == 1:
                raise Refused(409, "LAST_KEEPER", "A tree needs a keeper. Make someone else a keeper first.")
            if act == "role":
                if req.get("role") not in ROLES:
                    raise _bad("A member is a keeper, a helper or a reader.")
                m["role"] = req["role"]
                c.log(f"made {m['handle']} a {m['role']}")
            else:
                t["members"], off = [x for x in t["members"] if x is not m], m["key"]
                c.log(f"took {m['handle']} off the tree")
        c.save()
        if off:
            _mine(off, lambda ids: [i for i in ids if i != t["id"]])
        return _view(t, c.me) if off != fp else {"ok": True, "left": True}


def _leave(fp: str, req: Dict[str, Any], digest: str) -> Dict[str, Any]:
    with _Change(req, fp, digest, *ROLES) as c:
        t = c.tree
        if c.me["role"] == "keeper" and sum(x["role"] == "keeper" for x in t["members"]) == 1:
            raise Refused(409, "LAST_KEEPER", "You are the only keeper. Make someone else a keeper first, or delete the tree.")
        t["members"] = [m for m in t["members"] if m is not c.me]
        c.log("left the tree")
        c.save()
        _mine(fp, lambda ids: [i for i in ids if i != t["id"]])
        return {"ok": True, "left": True}


def _delete(fp: str, req: Dict[str, Any], digest: str) -> Dict[str, Any]:
    with _Change(req, fp, digest, "keeper") as c:
        if req.get("title") != c.tree["title"]:
            raise _bad("Type the tree's name exactly to delete it.")
        keys = [m["key"] for m in c.tree["members"]]
        c.path.unlink(missing_ok=True)
        for k in keys:
            _mine(k, lambda ids: [i for i in ids if i != c.tree["id"]])
        return {"ok": True, "deleted": True}


def _open(fp: str, req: Dict[str, Any], digest: str) -> Dict[str, Any]:
    tree, me = _load(req.get("tree"), fp)
    if req.get("since") == tree["v"]:
        return {"ok": True, "v": tree["v"], "same": True}
    return _view(tree, me)


def _list(fp: str, req: Dict[str, Any], digest: str) -> Dict[str, Any]:
    out = []
    for tid in _mine(fp):
        try:
            tree, me = _load(tid, fp)
        except Refused:
            continue
        out.append({"id": tid, "title": tree["title"], "role": me["role"], "people": len(tree["data"]["people"])})
    return {"ok": True, "trees": out}


def _log(fp: str, req: Dict[str, Any], digest: str) -> Dict[str, Any]:
    tree, _ = _load(req.get("tree"), fp)
    return {"ok": True, "log": tree["log"][::-1][:200]}


READS = {"open": _open, "mine": _list, "log": _log}
WRITES = {"create": _create, "write": _write, "propose": _propose, "review": _review, "invite": _invite, "join": _join,
          "uninvite": _people, "role": _people, "remove": _people, "rename": _people, "leave": _leave, "delete": _delete}


def answer(envelope: Any, *, write: bool) -> Tuple[int, Dict[str, Any]]:
    """(HTTP status, reply) for one signed request. A read asked at the write door, or the other way, is refused, so the
    two rate limits each count what they are for."""
    try:
        fp, req, digest = _signed(envelope)
        act = (WRITES if write else READS).get(str(req.get("act")))
        if not act:
            raise _bad("No such act here. It takes: " + ", ".join(WRITES if write else READS) + ".")
        return 200, act(fp, req, digest)
    except Refused as r:
        return r.status, {"error": r.msg, "code": r.code, **r.more}
