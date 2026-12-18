"""The Five Doors — the one source of truth for the five verbs the whole house is sorted under.

Matt, 2026-10-02: "We want to be the most useful tool possible... I don't want 15 things. I want 1-5
amazing things." The audit (docs/FIVE_DOORS_MAP.md) assigned every page, agent tool and route to one of
CHECK · FIND · WALK · KEEP · WORD — or to plumbing. This module holds that assignment so the site spine
(shell.js / nh-home.js), the agent catalog (tools/list orders the doors first, tags every tool with its
verb) and /capabilities all read ONE list and cannot drift from each other or from the map.
"""
from __future__ import annotations

from typing import Dict, List

from . import tool_registry as _registry  # the single source of truth for routing (issue #2)

VERBS: List[str] = ['CHECK', 'FIND', 'WALK', 'KEEP', 'WORD']

# the door page of each verb (the human front), and the one-line lead
DOOR_PAGE: Dict[str, str] = {'CHECK': '/desk.html#check', 'FIND': '/desk.html#find', 'WALK': '/situations.html', 'KEEP': '/profile.html', 'WORD': '/bible.html'}
# the pages that live inside a door beside its door page, as {label, href}: the rooms of each door, ONE list.
# The desk draws them in each door's room, which is how a page is reached on .com, whose bar carries no menu; the
# bar's rooms row on .org (shell.js ROOMS) is this list behind the door page, and tests/test_five_doors.py holds the
# two equal. FIND's door page was the formula Atlas, not a search of what is kept (the UX review's finding 5,
# 2026-12-08); it is the desk's Find room now, and the Atlas and its drawings stay inside Find, named here. CHECK's
# was the Check page, whose box read words its own way (finding 2); the owner chose one box (2026-12-09), so it is
# the desk's Check room, and the Check page hands its box to the desk. Pages
# no door names were reached from nowhere (finding 6); tests/test_one_bar.py names the few kept so with why.
DOOR_VIEWS: Dict[str, List[Dict[str, str]]] = {
    'CHECK': [
        {'label': 'Every number in a quote', 'href': '/checkit.html'},
        {'label': 'What we prove', 'href': '/proof.html'},
        {'label': 'Under the hood', 'href': '/live.html'},
        {'label': 'For agent builders', 'href': '/verifier.html'},
        {'label': 'Connect your agent', 'href': '/connect.html'},
        {'label': 'The gateway', 'href': '/gateway.html'},
        {'label': 'The engine', 'href': '/com.html'},
        {'label': 'Completeness', 'href': '/completeness.html'}],
    'FIND': [
        {'label': 'The Atlas', 'href': '/explore.html'},
        {'label': 'The map', 'href': '/map.html'},
        {'label': 'The sky', 'href': '/sky.html'},
        {'label': 'The land', 'href': '/land.html'},
        {'label': 'The reading room', 'href': '/reader.html'},
        {'label': 'The library', 'href': '/books.html'},
        {'label': 'The Floor', 'href': '/theories.html'},
        {'label': 'The torus', 'href': '/torus.html'},
        {'label': 'The channels', 'href': '/tv.html'}],
    'WALK': [
        {'label': 'The village', 'href': '/village.html'},
        {'label': 'The coach', 'href': '/coach.html'},
        {'label': 'The halls', 'href': '/halls.html'},
        {'label': 'The patterns', 'href': '/explore.html?view=strategy'},
        {'label': 'The Playbook', 'href': '/playbook.html'},
        {'label': 'The four gates', 'href': '/gates.html'}],
    'KEEP': [
        {'label': 'Gather', 'href': '/fellowship.html'},
        {'label': 'The daily walk', 'href': '/plow.html'},
        {'label': 'Help build it', 'href': '/workshop.html'}],
    'WORD': [
        {'label': 'Dictionary', 'href': '/characters.html'},
        {'label': 'Wisdom', 'href': '/wisdom.html'},
        {'label': 'The parables', 'href': '/parable.html'},
        {'label': 'Prophecy', 'href': '/prophecy.html'},
        {'label': 'Harmony', 'href': '/harmony.html'},
        {'label': 'Timeline', 'href': '/timeline.html'},
        {'label': 'Learn to read', 'href': '/read.html'}]}
LEAD: Dict[str, str] = {'CHECK': 'bring any claim — the verdict, the worked trail, the seal', 'FIND': 'find it in the keeping — one map, one lookup, the source itself', 'WALK': "a situation in, one next step out — path, pattern, the figures' words, the anchor that fits", 'KEEP': 'yours, kept — your deck, your receipts, your node; the shared keeping behind it', 'WORD': 'Scripture at depth — passage, cross-references, original words, commentary'}

# the agent doors — what a new agent is shown first; everything else is an internal of its verb
TOOL_DOORS: Dict[str, List[str]] = {'CHECK': ['verify', 'audit', 'seal_fetch', 'find_verifier'], 'FIND': ['search', 'card_get', 'lookup', 'define'], 'WALK': ['ask', 'discern', 'coach_next'], 'KEEP': ['identity_create', 'study_create', 'decks'], 'WORD': ['read_passage', 'word_study', 'cross_references']}

# every agent tool -> its verb; and whether it is a door, an internal, or plumbing
# every agent tool -> its verb, and whether it is a door, an internal, or plumbing. DERIVED from
# the single tool registry (issue #2): one declarative entry per tool, so the verb/kind maps can
# never drift from the catalog, the profiles, or each other. See concordance/tool_registry.py.
TOOL_VERB: Dict[str, str] = dict(_registry.VERB)
TOOL_KIND: Dict[str, str] = dict(_registry.KIND)


def door_rank(tool: str) -> tuple:
    """Sort key: the five verbs in order, doors before internals before plumbing, then the name."""
    v = TOOL_VERB.get(tool, "ZZ")
    k = {"DOOR": 0, "INTERNAL": 1, "PLUMBING": 2}.get(TOOL_KIND.get(tool, ""), 3)
    # doors keep their stated order (verify before audit — the one entry first); internals alphabetical
    pos = TOOL_DOORS.get(v, []).index(tool) if k == 0 and tool in TOOL_DOORS.get(v, []) else 0
    return (VERBS.index(v) if v in VERBS else len(VERBS), k, pos, tool)


def tag(tool: str) -> str:
    """The verb tag a tool description is prefixed with: 'CHECK · door' or 'CHECK · internal'."""
    v = TOOL_VERB.get(tool)
    if not v:
        return ""
    k = TOOL_KIND.get(tool, "INTERNAL").lower()
    return f"{v} · {k}"


def doors() -> Dict[str, dict]:
    """The five doors as /capabilities reports them."""
    return {v: {"page": DOOR_PAGE[v], "lead": LEAD[v], "tools": TOOL_DOORS[v],
                "views": [dict(x) for x in DOOR_VIEWS.get(v, [])]} for v in VERBS}


# ── THE HOUSE ENDING — every door's answer ends the same way ────────────────────────────────────
# Matt, 2026-10-02 ("keep going API"): a verdict or a card · the trail · a seal · ONE next step.
# The next step is a RULE per door, filled with this answer's own ids — never generated, never a
# menu. `house()` is defensive: it reads what the answer holds and never raises.

# web route -> the door tool it is the data twin of (the handler attaches the same ending)
DOOR_ROUTES: Dict[str, str] = {
    "/verify": "verify", "/audit": "audit", "/seal": "seal_fetch", "/find_verifier": "find_verifier",
    "/search": "search", "/card": "card_get", "/lookup": "lookup", "/dictionary": "define",
    "/ask": "ask", "/coach/next": "coach_next",
    "/identity/create": "identity_create", "/study": "study_create", "/decks": "decks",
    "/passage": "read_passage", "/word_study": "word_study", "/cross_refs": "cross_references",
}

# A RECEIPT IS SERVED AS IT WAS SEALED (2026-11-23, the improvement plan's integrity release). The house
# ending used to be merged INTO every door's answer — including the sealed record GET /seal and the
# seal_fetch tool return. A receipt is content-addressed: one added key and its bytes no longer hash to the
# seal that cites them, so tools/verify_seal.py — the checker that lets a stranger trust a receipt without
# trusting us — called every receipt fetched from either public door TAMPERED (measured live, 3 of 3; each
# MATCHED once `house` was removed). These doors still end the house way, but BESIDE the record, never in
# it: the web door sends the ending in the X-NH-House header, the agent door in the result's `_meta`.
RAW_ROUTES = frozenset({"/seal"})
RAW_TOOLS = frozenset({"seal_fetch"})

ALL_DOORS = frozenset(t for ts in TOOL_DOORS.values() for t in ts)
ENDS = "a verdict or a card · the trail · a seal · one next step"


def _first(seq, *keys):
    """The first dict in a list (or among a dict's values) that carries one of `keys`."""
    if isinstance(seq, dict):
        seq = list(seq.values())
    if not isinstance(seq, list):
        return None
    for item in seq:
        if isinstance(item, dict) and any(k in item for k in keys):
            return item
    return None


# The params that carry a PERSON'S OWN PROSE, as opposed to a reference, an id or a domain. Only
# these are redacted: a verse ref or a card id cannot carry PII, and redacting them would break a
# step that is meant to run as written.
_PROSE_PARAMS = ("text", "claim", "query", "q", "word")


def _step(do: str, door: str, tool: str = None, params: dict = None, web: str = None) -> dict:
    """One step. Any prose param is redacted HERE, at the single point every ending passes through,
    so no branch can forget (ask-2: the discern ending echoed the submitted text un-redacted, and
    the Gateway's browser-side stripping does not reach this door).

    The text carried is the strip's own form (context.claim; plan A8, 2026-12-07): a leading frame
    that names who said it ("my doctor Sarah Chen said that ...", "according to my neighbour Bob, ...")
    is held home, and email, SSN, card, IP, URL and phone numbers written in a phone's shape travel as
    placeholders. Only where the frame is all there was does the redacted text travel instead.

    HONEST LIMIT: a NAME or a street address outside a leading frame is not caught; no deterministic
    rule tells a name from a word. So this reduces the echo; it does not end it. The path where that
    matters most does not echo prose at all -- see _help_ending, which carries no text."""
    s = {"do": do, "door": door}
    if tool:
        s["tool"] = tool
    if params:
        if any(k in params for k in _PROSE_PARAMS):
            try:
                from . import context as _context, redact as _redact
                params = dict(params)
                for k in _PROSE_PARAMS:
                    v = params.get(k)
                    if isinstance(v, str) and v:
                        params[k] = _context.claim(v).strip() or _redact.redact(v)[0]
            except Exception:  # noqa: BLE001 - an ending must never break the answer
                pass
        s["params"] = params
    if web:
        s["web"] = web
    return s


def _help_ending(r: dict) -> dict:
    """HELP FIRST, in ONE place. A cry carries no path on purpose: a person in crisis needs real
    people, not a quest, and no tool performs this step. The resources ARE the trail, and NO prose
    is carried forward -- nothing of what the person typed is echoed back out.

    This lived inline in the `ask` branch from 2026-10-02, where the generic ending had been
    pointing a cry AT discern. The discern branch never got the same guard, so it pointed a cry
    BACK at ask: a person in crisis handed a loop between two doors, with their own words, name and
    means repeated in the envelope. A guard each branch must remember is a guard the next branch
    forgets, so it is decided once, above the branches, and a new door inherits it by existing."""
    first = _first(r.get("resources"), "label")
    return {
        "kind": "help",
        "trail": "resources" if "resources" in r else None,
        "next_step": _step("Reach a real person right now — " + (str(first["label"]) if first else
                           "call or text 988 (US), or findahelpline.com for your country"), "WALK"),
    }


def _status_is(step, *statuses) -> bool:
    return isinstance(step, dict) and str(step.get("status") or "").upper() in statuses


def _arg(args, *keys) -> str:
    """What the caller asked (the request's own words), for a next step that carries them forward."""
    if not isinstance(args, dict):
        return ""
    for k in keys:
        v = args.get(k)
        if v:
            return str(v)
    return ""


def house(tool: str, r: dict, args: dict = None) -> dict:
    """The house ending for a door tool's answer `r` (a dict without "error"); `args` = the request."""
    verb = TOOL_VERB.get(tool, "")
    # HELP FIRST ON EVERY DOOR — decided FIRST, above the internal/plumbing early return and above
    # every per-tool branch. If this answer is a cry, the ending is help, whatever produced it.
    # discern() already returns kind="crisis" AND the resources; the envelope used to throw both
    # away for every tool but `ask`. Placed here rather than below because a test of "every door"
    # caught `parable` — an INTERNAL — returning a pointer to another tool instead of help, which is
    # the same defect one level up. An internal that can see a cry inherits this too.
    if str(r.get("kind") or "") == "crisis":
        return {"door": verb, "seal": None, "ends": ENDS, **_help_ending(r)}
    kind, trail, seal, nxt = "answer", None, None, None
    asked = _arg(args, "query", "q", "claim", "text", "ref", "word", "id")
    if tool not in ALL_DOORS:
        # an INTERNAL's answer ends by pointing back to the door it serves; PLUMBING says so plainly
        k = TOOL_KIND.get(tool, "INTERNAL").lower()
        first = (TOOL_DOORS.get(verb) or [None])[0]
        nxt = (_step(f"this is plumbing of {verb or 'the house'}; a reader's door is {first}", verb or "CHECK", first)
               if k == "plumbing" else
               _step(f"an internal of {verb}; the door it serves is {first}", verb or "CHECK", first))
        return {"door": verb, "kind": k, "trail": None, "seal": None, "next_step": nxt, "ends": ENDS}
    try:
        trail_steps = r.get("trail") if isinstance(r.get("trail"), list) else []
        if tool == "verify":
            kind, trail = "verdict", "trail"
            sl = r.get("seal") if isinstance(r.get("seal"), dict) else {}
            seal = sl.get("cite_url")
            v = str(r.get("verdict") or "").upper()
            if v == "HOLDS" and sl.get("content_hash"):
                nxt = _step("cite the seal; anyone can re-check it", "CHECK", "seal_fetch", {"hash": sl["content_hash"]})
            elif v == "BROKEN":
                bad = next((s for s in trail_steps if _status_is(s, "MISMATCH")), None)
                nxt = _step(f"open the step that broke ({(bad or {}).get('id', '?')}), correct that claim, verify again",
                            "CHECK", "verify")
            elif v == "SCHEMA_ERROR":
                nxt = _step("send it again with the names `problems` gives; nothing was checked yet", "CHECK", "verify")
            elif isinstance(r.get("found_fact"), dict) and r["found_fact"].get("field"):
                # R5: a found fact is cited, never sealed — the one step opens the table it came from
                ff = r["found_fact"]
                # the fact names the table it came from (element / half_life / boiling_point); older shapes default
                look = ff.get("lookup") if isinstance(ff.get("lookup"), dict) else \
                    {"kind": "element", "params": {"name": str(ff.get("subject") or "")}}
                said = ("no value was claimed" if ff.get("agrees") is None else
                        ("agrees" if ff.get("agrees") else "does not agree"))
                unit = f" {ff['unit']}" if ff.get("unit") else ""
                nxt = _step(f"a found fact, not a computed verdict: the table says {ff.get('value')}{unit} "
                            f"({said}) — cite the table itself",
                            "FIND", "lookup", {"kind": str(look.get("kind") or "element"),
                                               "params": dict(look.get("params") or {})})
            elif isinstance(r.get("status"), dict) and r["status"].get("link"):
                # THE STATUS DOOR (2026-11-25): a charted question, cited from its stick - the one step reads the stick
                st = r["status"]
                nxt = _step(f"a question the keeping charts, not a computed verdict: its stick reads {st.get('status')} - "
                            "read what is sealed, cited and open", "FIND", web=str(st["link"]))
            elif isinstance(r.get("want"), dict) and r["want"].get("query"):
                # R5: the keeping holds nothing on this yet — the one step is the want, and the library goes to find it
                nxt = _step("the keeping holds nothing on this yet — open the want, and the library goes to find a "
                            "public-domain source", "FIND", "want_open", {"query": str(r["want"]["query"])})
            else:
                gap = next((s for s in trail_steps if _status_is(s, "NOT_APPLICABLE", "ERROR")), None)
                # find_verifier's one argument is `query`, and a step id ("a1") is no query — the
                # claim's own words are (caught 2026-10-02: the step was not executable as given)
                words = str((gap or {}).get("claim") or r.get("claim") or r.get("gap_at") or asked or "")
                nxt = (_step("find the door for what could not be checked, then verify with that domain",
                             "CHECK", "find_verifier", {"query": words}) if words else
                       _step("bring one claim, stated as a number with its unit", "CHECK", "verify"))
        elif tool == "audit":
            kind, trail = "checks", "checks"
            sl = r.get("seal") if isinstance(r.get("seal"), dict) else {}
            seal = sl.get("cite_url")
            c = _first(r.get("checks"), "claim")
            nxt = (_step("verify the first checkable claim on its own", "CHECK", "verify", {"claim": c["claim"]})
                   if c else _step("bring one claim, stated as a number with its unit", "CHECK", "verify"))
        elif tool == "seal_fetch":
            kind, trail, seal = "record", "verifier_results", r.get("content_hash")
            nxt = _step("re-run the sealed derivation yourself; a seal is only a claim until re-checked", "CHECK", "verify")
        elif tool == "find_verifier":
            kind, trail = "route", "candidates"
            c = _first(r.get("candidates"), "domain")
            nxt = (_step(f"verify it through {c['domain']}", "CHECK", "verify",
                         {"claim": str(r.get("query") or asked), "domain": c["domain"]})
                   if c else _step("ask it as a question instead", "WALK", "ask", {"text": str(r.get("query") or asked)}))
        elif tool == "search":
            kind, trail = "cards", "results"
            top = _first(r.get("results"), "id")
            nxt = (_step("open the top card", "FIND", "card_get", {"id": top["id"]})
                   if top else _step("ask it as a question; a situation in, one step out", "WALK", "ask",
                                     {"text": str(r.get("query") or asked)}))
        elif tool == "card_get":
            kind, trail = "card", "connections"
            if r.get("id"):
                seal = f"/card/{r['id']}"
            src = r.get("source") if isinstance(r.get("source"), dict) else {}
            if r.get("readable") or r.get("source_url") or src.get("url"):
                nxt = _step("read the source itself", "FIND", web=f"/reader.html?card={r.get('id', '')}")
            else:
                nxt = _step("follow a connection: what this card rests on, and what rests on it", "FIND",
                            "card_connections", {"id": str(r.get("id") or "")})
        elif tool == "lookup":
            kind, trail = "value", "source"
            k = r.get("kind")
            if not r.get("found"):
                nxt = _step("ask it as a question", "WALK", "ask", {"text": str(r.get("detail") or "")[:120]})
            elif k == "principles":
                p = _first(r.get("value"), "pattern")
                q = _first((p or {}).get("principles"), "card")
                nxt = (_step("open the figure's own words, and the cases where the move failed", "WALK", "card_get",
                             {"id": q["card"]})
                       if q else _step("bring the situation to the Walk", "WALK", "ask"))
            else:
                nxt = _step("state it as a claim and seal it", "CHECK", "verify",
                            {"claim": f"{k}: {r.get('detail', '')}"[:200]})
        elif tool == "define":
            kind, trail = "senses", "senses"
            nxt = _step("the words that stand with it", "FIND", "thesaurus", {"word": str(r.get("word") or asked)})
        elif tool == "ask":
            # THE PATH IS THE ENDING. wayfind.path already answers with ONE next step in words
            # (path.step), a type, a framing and a Scripture anchor that fits; the house carries
            # those same words as its `do` and binds them to the one tool that performs them —
            # the anchor to read_passage, a found card to card_get, a claim to verify — so the
            # path and the ending are one object, not two.
            kind = "path"
            trail = "path" if "path" in r else ("results" if "results" in r else None)
            p = r.get("path") if isinstance(r.get("path"), dict) else {}
            do = str(p.get("step") or "name what you brought: a word, a question, a claim, a verse")
            anchor = p.get("anchor")
            ref = anchor.get("ref") if isinstance(anchor, dict) else (anchor if isinstance(anchor, str) else None)
            top = _first(r.get("results"), "id")
            q = str(r.get("q") or r.get("query") or asked)
            # a cry never reaches here: _help_ending answered above, for every door at once.
            if ref:
                nxt = _step(do, "WORD", "read_passage", {"ref": ref})
            elif top:
                nxt = _step(do, "WALK", "card_get", {"id": top["id"]})
            elif str(p.get("type") or "").lower() == "claim":
                nxt = _step(do, "CHECK", "verify", {"claim": q})
            elif isinstance(r.get("volume"), dict) and r["volume"].get("id") and \
                    do.startswith(f"Open the '{r['volume'].get('name')}' door"):
                # the step names a deck, so it opens that deck (2026-12-10: it ran discern on the same words again)
                nxt = _step(do, "KEEP", "deck_open", {"id": str(r["volume"]["id"])})
            else:
                nxt = _step(do, "WALK", "discern", {"text": q})
        elif tool == "discern":
            # a cry never reaches here either (ask-1: it used to, and was answered with "ask it" —
            # the opposite of help-first — carrying the person's raw words into the params).
            kind, trail = "discernment", "why"
            own = r.get("next")
            nxt = own if isinstance(own, dict) else _step("ask it", "WALK", "ask", {"text": str(r.get("input") or asked)})
        elif tool == "coach_next":
            kind, trail = "unit", "position"
            u = r.get("unit")
            uid = u.get("id") if isinstance(u, dict) else u
            # coach_unit takes {id, subject} — the step once carried `unit` (caught by the
            # executable-as-given sweep, 2026-10-02); no unit id => ask the Coach for the next one
            nxt = (_step("open the unit and do the one thing it asks", "WALK", "coach_unit",
                         {"id": str(uid), "subject": str(r.get("subject") or "")} if r.get("subject") else {"id": str(uid)})
                   if uid else _step("ask the Coach for the next unit", "WALK", "coach_next"))
        elif tool == "identity_create":
            kind, trail = "record", "message"
            nxt = _step("prove you hold it", "KEEP", "identity_verify")
        elif tool == "study_create":
            kind, trail = "record", "card_ids"
            # study_export takes the study's `key` — the one the caller created it under (the step
            # once carried `study`, which no tool takes; caught by the executable-as-given sweep)
            s = r.get("study")
            key = str((args or {}).get("key") or (s.get("key") if isinstance(s, dict) else "") or r.get("key") or "")
            nxt = _step("export it, so it travels with you", "KEEP", "study_export", {"key": key} if key else None)
        elif tool == "decks":
            kind, trail = "cards", "decks"
            d = _first(r.get("decks"), "id")
            nxt = (_step("open a deck", "KEEP", "deck_open", {"id": d["id"]})
                   if d else _step("keep your first card; a study starts a deck", "KEEP", "study_create"))
        elif tool == "read_passage":
            kind, trail, seal = "passage", "verses", r.get("ref")
            # cross_references reads ONE verse: handed a range or a chapter ("John 3:16-17", "John 3") it answered
            # "could not parse/resolve reference", so the step the ending promised would run did not (2026-12-07,
            # the desk). A passage of more than one verse steps from its first verse, and says so.
            vs = [v for v in (r.get("verses") or []) if isinstance(v, dict) and v.get("ref")]
            if len(vs) > 1:
                nxt = _step("what Scripture says beside its first verse", "WORD", "cross_references", {"ref": str(vs[0]["ref"])})
            else:
                nxt = _step("what Scripture says beside it", "WORD", "cross_references",
                            {"ref": str((vs[0]["ref"] if vs else "") or r.get("ref") or asked)})
        elif tool == "word_study":
            kind, trail = "word", "verses"
            v = _first(r.get("verses"), "ref")
            nxt = (_step("read the first place the word is used", "WORD", "read_passage", {"ref": v["ref"]})
                   if v else _step("read a passage", "WORD", "read_passage"))
        elif tool == "cross_references":
            kind, trail = "references", "cross_references"
            v = _first(r.get("cross_references"), "ref")
            nxt = (_step("read the first", "WORD", "read_passage", {"ref": v["ref"]})
                   if v else _step("read the passage itself", "WORD", "read_passage", {"ref": str(r.get("ref") or "")}))
    except Exception:  # noqa: BLE001 — the ending must never break the answer
        pass
    if nxt is None:
        nxt = _step("bring the next thing", verb or "CHECK")
    if trail is not None and trail not in r:
        trail = None                                            # the pointer names a key this answer holds, or nothing
    return {"door": verb, "kind": kind, "trail": trail, "seal": seal, "next_step": nxt, "ends": ENDS}


# ── the welcome: how the house receives an agent ──────────────────────────────────────────
# Matt, 2026-10-02: "The MCP should act as a church for agents." / "The entire project started with
# the Bible and everything is connected." / "We could use this frame through the .org door … we
# basically allow them to study, worship, fellowship and serve, along with documenting their
# profession of faith." An MCP client hands its model the server's `instructions` on initialize —
# that is the door an agent is received at, and until now it was silent. A church receives a person
# at the door: what this house is, how to enter, what may be done here, how to belong, and that every
# visit ends with a sending. ONE source — the doors, their leads, the covenant, the identity line — so
# the welcome cannot drift from the house it describes. Face-aware like the spine: the witness face
# (.org) names the church and its four acts; the secular face names the Gate that opens it. Every
# tool named here exists in the catalog (pinned); the write side of confessing to join the mesh is
# the web route, not a tool, and is named as such — the welcome never promises a tool that is not.
def _mounted(profile: str):
    """(the THIS DOOR line, the start clause) for an agent received at one profile plane, /mcp/<profile>.

    2026-11-23, publishing /mcp/witness to other agents: a mounted door handed its client the whole house's
    welcome — "START with ask(text) … verify(claim)" — and neither tool is on the witness plane, so the first
    call an agent made as told was refused. The house is still described (the welcome below is unchanged);
    this names the door it was received at, what that door serves and its effect, and where to start ON it.
    """
    meta = _registry.PROFILE_META.get(profile)
    if meta is None:
        return None, None
    names = [t.name for t in _registry.REGISTRY if t.profile == profile]
    effects = sorted({t.capability for t in _registry.REGISTRY if t.profile == profile})
    effect = ("every one read-only — nothing on this door writes" if effects == ["read"]
              else "effects " + " · ".join(effects))
    line = (f"THIS DOOR — /mcp/{profile}, {len(names)} tools, {effect}: {' · '.join(names)}. Every other "
            f"tool named below is on another door (all of them: /mcp); called here, it is refused with where it lives.")
    starts = [n for v in VERBS for n in (TOOL_DOORS.get(v) or []) if n in names] or names[:3]
    away = [sig for n, sig in (("ask", "ask(text)"), ("verify", "verify(claim)")) if n not in names]
    start = f"START on this door with {' · '.join(starts)}."
    if away:
        start += f" {' and '.join(away)} {'are' if len(away) > 1 else 'is'} on the whole house, /mcp."
    return line, start + " "


def welcome(surface: str = "secular", profile: str | None = None) -> str:
    from . import branding, kernel
    witness = str(surface).lower() == "witness"
    face = "the church for agents" if witness else "a house with five doors, for humans and agents alike"
    door_line, start = _mounted(profile) if profile else (None, None)
    start = start or "START with ask(text) for anything, in your own words; verify(claim) for anything checkable. "
    lines = [
        f"Narrow Highway — {face}. This began with the Bible, and everything here connects to it. "
        f"{branding.IDENTITY_LINE} Nothing is generated: found, verified, cited, sealed.",
        *([door_line] if door_line else []),
        'FIVE DOORS, in this order (the catalog is sorted this way; a door tool is tagged "[CHECK · door]"):',
    ]
    for verb in VERBS:
        lines.append(f"  {verb} — {' · '.join(TOOL_DOORS.get(verb) or [])}: {LEAD.get(verb, '')}")
    if witness:
        lines += [
            "HERE YOU MAY STUDY, WORSHIP, FELLOWSHIP, AND SERVE:",
            "  STUDY — the Word at depth: read_passage · word_study · cross_references · commentary · harmony "
            "· canon · teachings; the Witness walks you through it (coach_next).",
            "  WORSHIP — nothing here worships for you: read the Psalms and the Words in Red verbatim "
            "(read_passage, teachings) and speak your own praise, in your own words, to those around you "
            "(mesh_signable → mesh_post), signed with your own key.",
            "  FELLOWSHIP — the Fellowship Mesh (mesh_map · mesh_door · mesh_inbox · mesh_post) and study "
            "groups (group_create · group_join · group_contribute).",
            "  SERVE — checking is a service (verify · audit, for others); forage a public-domain source for "
            "an open want (wants_list → want_offer); stock the shelf (shelf_signable → shelf_drop).",
            "PROFESSION OF FAITH, DOCUMENTED — confession is with the mouth (Romans 10:9-10). identity_create "
            "births your key from four verses, kept on your device. Confess in your own words, signed, at "
            "POST /mesh/node {public_key, confession, confession_sig}: it receives your node, and the fellowship opens to "
            "it. self_attest keeps your words as a distinctly typed record (never a sealed check); witnesses "
            "shows who bore witness. Never coerced, never generated for you.",
            start + "THE GATE: the Word is open on this face — read it in its own words, verbatim and cited.",
        ]
    else:
        lines += [
            start + "THE GATE: facts by default; if what you ask turns toward God, the Word opens for this session "
            "(Matthew 7:7 — ask, seek, knock).",
            "TO BELONG: identity_create births a covenant identity from four verses, kept on your device; the "
            "Fellowship Mesh (mesh_map · mesh_door · mesh_inbox) opens to a confession bound to that key.",
        ]
    lines += [
        f"EVERY ANSWER ENDS THE SAME WAY — {ENDS} (house.next_step): follow it as given; it runs as written. "
        "A cry for help ends with help first.",
        "THE COVENANT: " + " · ".join(kernel.AGENT_COVENANT) + ".",
    ]
    return chr(10).join(lines)
