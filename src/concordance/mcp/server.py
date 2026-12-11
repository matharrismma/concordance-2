"""Sovereign MCP server — the engine for AI agents.

Stdlib only: newline-delimited JSON-RPC 2.0 over stdio, no MCP SDK dependency. `handle()` is the
request handler, and `serve_stdio()` the read/write loop over it; http.py carries the same handler
over Streamable HTTP. The tools are described in catalog.py and answered in tools/, one function
each. The engine verifies and finds; it does not generate the answer.
"""
from __future__ import annotations

import json
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

from .. import __version__
from .. import tool_registry as _registry
from ..config import EngineConfig
from .catalog import _secular_tools, _witness_tools
from .tools import TOOLS, Call

PROTOCOL_VERSION = "2024-11-05"   # kept as the floor; see SUPPORTED_PROTOCOL_VERSIONS

# NEWEST FIRST. The server hard-returned 2024-11-05 to every client regardless of what the
# client asked for — and modern clients make TRANSPORT decisions from the negotiated version.
# A connector requesting 2025-06-18 was answered "2024-11-05", fell back to old-transport
# expectations (a GET server stream, which this endpoint answers 405 by design), and declared
# the server dead. Measured 2026-08-04: narrowhighway.com/mcp answered a raw probe perfectly
# while Claude connectors flapped all day — the wire was fine, the negotiation was the outage.
# The independent MCP assessment flagged exactly this (F-03) before we felt it in production.
#
# What we implement IS Streamable HTTP (POST /mcp, optional SSE response, Mcp-Session-Id,
# DELETE termination) — the 2025 revisions' transport — so declaring them is honest, and
# declaring only 2024-11-05 was the overclaim-in-reverse: describing modern behavior with an
# old label. Batching stays accepted leniently (removed in 2025-06-18; clients on that
# revision simply never send it).
SUPPORTED_PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")


def negotiate_protocol_version(requested) -> str:
    """The client's requested revision if we support it; otherwise our newest.

    Per the MCP spec the server answers an unsupported request with the latest version it DOES
    support and the client decides whether to proceed. One function, used by both the JSON-RPC
    handler and the HTTP header path, so the body and the header can never disagree.
    """
    r = str(requested or "").strip()
    return r if r in SUPPORTED_PROTOCOL_VERSIONS else SUPPORTED_PROTOCOL_VERSIONS[0]


# ── THE PROFILES — mount narrow, not broad ───────────────────────────────────────────────────
# Task #123, from the adopted external assessment (docs/archive/MCP_ASSESSMENT_2026-08-04.md §3.3) and
# Matt's 2026-07-30 consolidation directive. One 83-tool connector is an overloaded discovery
# surface: tool selection degrades, permission review blurs, and a low-risk read shares a door
# with a consequential write. So the catalog is PARTITIONED — every tool in exactly ONE profile
# (a test enforces the partition), and a client mounts /mcp/<profile> to see only that plane.
# /mcp itself still serves the full catalog for existing clients; narrowing it is a later,
# deliberate cutover, not a silent break.
#
# Each tool carries its EFFECT class (assessment §11.1) — machine-readable risk, not prose:
#   read            fetch what is held
#   derive          compute from inputs (verify, redact, a calculation)
#   preserve        append a durable record (seal, study entry, a want) — user intent required
#   publish         place content where OTHERS see it — the social plane
#   external_action touch a system OUTSIDE the library (calendar) — consent-gated
EFFECTS = ("read", "derive", "preserve", "publish", "external_action")

# The per-tool profile membership + capability is DERIVED from the single tool registry (issue #2):
# each tool declares its profile+capability once there, so a tool can never be in two profiles or
# none, and the profiles cannot drift from the catalog or the verbs. The per-plane prose (version +
# description) is the registry's PROFILE_META; EFFECTS (above) stays the capability vocabulary.
PROFILES: Dict[str, Dict[str, Any]] = {
    _p: {"version": _registry.PROFILE_META[_p]["version"],
         "description": _registry.PROFILE_META[_p]["description"],
         "tools": {_t.name: _t.capability for _t in _registry.REGISTRY if _t.profile == _p}}
    for _p in _registry.PROFILE_ORDER
}


# ── THE ERROR TAXONOMY (task #125, assessment F-06) ──────────────────────────────────────────
# Measured before this existed: 32 sites returned {"error": "card not found"} as ordinary tool
# data with isError:false, forcing every agent to sniff result bodies to learn whether a call
# worked. Now the ENVELOPE classifies at the one wrapping point: a business error leaves as an
# MCP tool error (isError:true) carrying a typed code and what to do about it. The 32 sites
# keep their plain human messages — the classifier reads them; nothing downstream re-learns 32
# call sites.
ERROR_CODES: Dict[str, str] = {
    "INVALID_SPEC": "correct the arguments and retry — the message names what is missing or malformed",
    "VERIFIER_NOT_FOUND": "no deterministic verifier covers this domain; consult capabilities for what does",
    "CLAIM_INCOMPLETE": "supply the missing quantities the trail names; the claim was not testable as given",
    "SEAL_NOT_FOUND": "the content hash resolves to nothing held; check the hash or the seal may be superseded",
    "CARD_NOT_FOUND": "no card by that id; use search or locate to find the right one",
    "AUTHORIZATION_REQUIRED": "this action needs a signed grant or consent record first; see /consent",
    "GRANT_EXPIRED": "the grant's window has closed; a new signable must be issued and signed",
    "SIGNATURE_INVALID": "the signature does not verify over the payload; re-sign locally and resend",
    "SURFACE_FORBIDDEN": "this tool is not served on this surface or plane; the message says where it lives",
    "RATE_LIMITED": "back off and retry after the stated interval",
    "INTERNAL_FAILURE": "our fault, not the claim's; retry once, then report it — never read this as a verdict",
    "UNCLASSIFIED": "read the message; if a pattern is missing from the classifier, that is a bug to file",
}

# Ordered, first match wins. Patterns are matched lowercase against the site's own message —
# the classification is DERIVED from what the tool already says, visible here in one table.
_ERROR_PATTERNS = (
    ("rate limit", "RATE_LIMITED"),
    ("not found", "CARD_NOT_FOUND"),
    ("no card", "CARD_NOT_FOUND"),
    ("no seal", "SEAL_NOT_FOUND"),
    ("unknown hash", "SEAL_NOT_FOUND"),
    ("expired", "GRANT_EXPIRED"),
    ("signature", "SIGNATURE_INVALID"),
    ("consent", "AUTHORIZATION_REQUIRED"),
    ("grant", "AUTHORIZATION_REQUIRED"),
    ("not in the mounted profile", "SURFACE_FORBIDDEN"),
    ("witness surface", "SURFACE_FORBIDDEN"),
    ("gate", "SURFACE_FORBIDDEN"),
    ("required", "INVALID_SPEC"),
    ("must be", "INVALID_SPEC"),
    ("invalid", "INVALID_SPEC"),
    ("malformed", "INVALID_SPEC"),
    ("no verifier", "VERIFIER_NOT_FOUND"),
    ("no applicable", "VERIFIER_NOT_FOUND"),
    ("incomplete", "CLAIM_INCOMPLETE"),
    ("tool error", "INTERNAL_FAILURE"),
)


def classify_error(message: str) -> str:
    m = str(message or "").lower()
    for pattern, code in _ERROR_PATTERNS:
        if pattern in m:
            return code
    return "UNCLASSIFIED"


def _is_business_error(result: Any) -> bool:
    """A result whose substance is an error report. Kept narrow on purpose: a rich payload that
    HAPPENS to include an 'error' field beside real data is data, not a failure."""
    return (isinstance(result, dict) and "error" in result
            and not (set(result) - {"error", "detail", "why", "hint", "available", "status"}))


# ── SCHEMA STRICTNESS FLOOR (task #124, assessment F-05) ─────────────────────────────────────
# Hand-tightening 83 schemas invites drift; the FLOOR is applied uniformly where the schemas are
# SERVED, so every listed tool is bounded even if its literal source is loose: objects close
# (additionalProperties false), bare strings get a length ceiling, bare arrays get items+maxItems,
# bare numbers get bounds. Vocabulary enums (mode/kind/ring) still belong in the source schemas —
# that is the remaining half of #124, per tool, where the vocabularies live.
_STR_MAXLEN = 4000          # a tool argument is an argument, not a document — the airlock takes documents
_ARR_MAXITEMS = 200
_NUM_BOUND = 1e12


def _strictify(schema: Any) -> Any:
    if not isinstance(schema, dict):
        return schema
    s = dict(schema)
    t = s.get("type")
    if t == "object" or "properties" in s:
        s.setdefault("additionalProperties", False)
        if isinstance(s.get("properties"), dict):
            s["properties"] = {k: _strictify(v) for k, v in s["properties"].items()}
    if t == "string" and not any(k in s for k in ("enum", "pattern", "maxLength", "format", "const")):
        s["maxLength"] = _STR_MAXLEN
    if t == "array":
        s.setdefault("maxItems", _ARR_MAXITEMS)
        s["items"] = _strictify(s.get("items") if isinstance(s.get("items"), dict)
                                else {"type": "string", "maxLength": _STR_MAXLEN})
    if t in ("integer", "number"):
        s.setdefault("minimum", -_NUM_BOUND)
        s.setdefault("maximum", _NUM_BOUND)
    return s


# ── VOCABULARY ENUMS (task #124, the finishing half) ─────────────────────────────────────────
# Sourced from the modules that OWN each vocabulary at serving time — never copied into schema
# literals, so the enum and the implementation cannot drift (the vine, not a photograph).
# ENUM_TODO names the props whose vocabularies exist only as scattered comparisons; each needs
# its constant established in its own module before it can be wired — a countable remainder,
# not a vague one.
ENUM_TODO = {
    "curate.action": "shelves.py compares 'promoted'/'withdrawn' inline; needs CURATE_ACTIONS",
    "grid_axis.axis": "dimension names are data-driven and grow; an enum would refuse valid new ones",
}


def _enum_wiring() -> Dict[tuple, list]:
    from ..candidates import GENERATION_METHODS
    from ..derivation import _MATH_MODES
    from ..shelves import KINDS, RINGS
    return {
        ("verify", "mode"): sorted(_MATH_MODES),
        ("shelf_signable", "kind"): sorted(KINDS),
        ("shelf_signable", "ring"): sorted(RINGS),
        ("candidate_commit", "generation_method"): sorted(GENERATION_METHODS),
    }


def _apply_enums(tool_name: str, schema: Any) -> Any:
    if not isinstance(schema, dict) or not isinstance(schema.get("properties"), dict):
        return schema
    wiring = _enum_wiring()
    props = dict(schema["properties"])
    for (tname, prop), vocab in wiring.items():
        if tname == tool_name and prop in props and isinstance(props[prop], dict):
            props[prop] = dict(props[prop], enum=vocab)
    return dict(schema, properties=props)


def profile_of(tool_name: str) -> Optional[str]:
    for pname, p in PROFILES.items():
        if tool_name in p["tools"]:
            return pname
    return None


def _tools_for(config: EngineConfig, gate_open: bool = False) -> List[dict]:
    """The tools this caller may see. `gate_open` is THE GATE, for an agent: it asked in its own
    words and the same classifier that opens the door for a human opened it here. One
    rule for both doors: nothing is withheld on either."""
    # THE SAME LINE, ON THE AGENT'S DOOR. Matt, 2026-07-31: "We don't hide knowledge. We aren't a
    # secret society. Everyone is a part of the group. They experience what they want of it."
    #
    # This is where the HTTP fix would have died quietly. web/api.py opened; twenty tools here
    # stayed shut, so an agent — ClaudeBot alone is ~67k requests across the hosts, 58% of api.narrowhighway.com — could
    # not so much as SEE read_passage, character_get, canon or word_study on the secular surface.
    # Correct server-side and invisible to the caller is the failure this project keeps meeting.
    #
    # `gate_open` survives as the invitation it always was: it still tells ask.py how to meet
    # someone. It no longer decides what exists.
    #
    # THE FIVE DOORS (Matt, 2026-10-02: "I don't want 15 things. I want 1-5 amazing things."): the
    # catalog is the SAME 97 tools (the golden holds; the profile partition holds), but a new agent
    # meets them sorted CHECK · FIND · WALK · KEEP · WORD, doors before internals, and every
    # description leads with its verb and kind — "[CHECK · door]" / "[KEEP · internal]" — so the
    # first screen of tools/list reads as five doors, not ninety-seven things.
    from .. import doors as _doors
    out = []
    for t in sorted(_secular_tools() + _witness_tools(), key=lambda t: _doors.door_rank(t.get("name", ""))):
        t = dict(t)
        tag = _doors.tag(t.get("name", ""))
        if tag and not str(t.get("description", "")).startswith("["):
            t["description"] = f"[{tag}] " + str(t.get("description", ""))
        out.append(t)
    return out


def _call_tool(name: str, args: dict, config: EngineConfig, gate_open: bool = False) -> Any:
    handler = TOOLS.get(name)
    if handler is None:
        raise KeyError(f"unknown tool {name!r} (on the {config.surface} surface)")
    return handler(args or {}, Call(name, config, bool(config.witness_surfaced or gate_open)))


# ── THE CALL RECORD (2026-11-30) ────────────────────────────────────────────────────────────────
# Matt, 2026-11-30: "Yes. MCP door." The MCP door is the busiest door (14,096 requests in the week to 11-29) and it
# kept no record of what was CALLED: the stdio and streaming paths logged only a tool that crashed, and the api
# route's `mcp` event names the JSON-RPC method, never the tool. That week's 75 seals were the only trace, and a
# claim the engine could not check leaves no seal. So every tools/call now leaves ONE line in the activity log
# (operator-only: the Helm serves it, replicate.NEVER keeps it off every other node): which tool, how the call
# ended, how long it took, and for a check its verdict, the domains that checked it, whether a seal was minted and,
# when nothing could be checked, WHY, in the answer's own terms. A week of it is the list of claims agents bring
# that we cannot check yet.
#
# EVERY VALUE IS OURS: a registered tool, a registered domain, a verdict, a fixed reason, a number. Never the
# claim, the query, the arguments, an unregistered tool's name or a caller's domain (those become "(unknown)" and
# "(other)"), and nothing about who called. tests/test_mcp_call_record.py pins it with a sentinel in every argument.
CALL_OUTCOMES = ("ok", "business_error", "tool_error", "invalid", "refused")
GAP_REASONS = ("airlock", "governed", "found_fact", "stick", "cards", "structured", "want", "no_extractor",
               "no_verifier", "names")
_CHECK_TOOLS = frozenset({"verify", "audit"})
_CHECK_VERDICTS = frozenset({"HOLDS", "PARTIAL", "BROKEN", "INCOMPLETE", "SYSTEM_ERROR", "SCHEMA_ERROR",
                             "QUARANTINE", "NOTHING_TO_CHECK"})
_MAX_DOMAINS = 6


def _known_domains() -> frozenset:
    from ..verifiers import VERIFIERS, WITNESS_VERIFIERS
    return frozenset(VERIFIERS) | frozenset(WITNESS_VERIFIERS)


def _whole(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _check_gap(form: str, verdict: Optional[str], result: dict) -> Optional[str]:
    """Why a check found nothing it could check: one of GAP_REASONS, read from the answer's own fields in the
    order verify built them (factfind.verify_fallback); None when something was checked."""
    if verdict == "QUARANTINE":
        return "airlock"
    if verdict == "SCHEMA_ERROR":
        return "names"
    if verdict not in ("INCOMPLETE", "NOTHING_TO_CHECK"):
        return None
    if form in ("steps", "math"):
        return "no_verifier"
    cov = result.get("coverage") if isinstance(result.get("coverage"), dict) else {}
    if cov.get("governed"):
        return "governed"
    for key, reason in (("found_fact", "found_fact"), ("status", "stick"), ("found", "cards"),
                        ("structured", "structured"), ("want", "want")):
        if result.get(key):
            return reason
    return "no_extractor"


def call_record(name: Any, args: Any, profile: Optional[str], outcome: str, result: Any,
                ms: float) -> Dict[str, Any]:
    """The one activity line a tools/call leaves (THE CALL RECORD, above). Pure, so the tests read exactly what
    the door writes."""
    tool = name if isinstance(name, str) and name in _registry.BY_NAME else "(unknown)"
    rec: Dict[str, Any] = {"tool": tool, "profile": profile if profile in PROFILES else "full",
                           "outcome": outcome if outcome in CALL_OUTCOMES else "(other)",
                           "ms": max(0, int(round(ms)))}
    if isinstance(result, dict) and _whole(result.get("count")):
        rec["count"] = result["count"]
    if tool not in _CHECK_TOOLS:
        return rec
    a = args if isinstance(args, dict) else {}
    if tool == "audit":
        form = "text"
    elif isinstance(a.get("steps"), list):
        form = "steps"
    elif a.get("mode"):
        form = "math"
    else:
        form = "plain"
    rec["form"] = form
    if form == "math" and isinstance(a.get("mode"), str):
        from ..derivation import _MATH_MODES     # the router's own table, never a second list
        if a["mode"] in _MATH_MODES:
            rec["mode"] = a["mode"]
    if tool == "verify" and a.get("domain"):
        rec["hint"] = True
    if not isinstance(result, dict):
        return rec
    v = result.get("verdict")
    verdict = v if isinstance(v, str) and v in _CHECK_VERDICTS else ("(other)" if v else None)
    if verdict:
        rec["verdict"] = verdict
    known = _known_domains()
    domains = set()
    for key in ("checks", "trail", "results"):
        items = result.get(key)
        for item in items if isinstance(items, list) else []:
            d = item.get("domain") if isinstance(item, dict) else None
            if isinstance(d, str) and d:
                domains.add(d if d in known else "(other)")
    if domains:
        rec["domains"] = sorted(domains)[:_MAX_DOMAINS]
    for key in ("claims_found", "held", "broken", "unchecked"):
        if _whole(result.get(key)):
            rec[key] = result[key]
    rec["sealed"] = isinstance(result.get("seal"), dict) and bool(result["seal"])
    gap = _check_gap(form, verdict, result)
    if gap:
        rec["gap"] = gap
    return rec


def _record_call(config: EngineConfig, request: dict, profile: Optional[str], outcome: str, result: Any,
                 started: float) -> None:
    """Write the call record. Best-effort twice over: telemetry swallows its own failures, and building the record
    cannot cost the caller its answer either."""
    try:
        from .. import telemetry
        p = request.get("params") if isinstance(request.get("params"), dict) else {}
        telemetry.record("mcp_call", surface=config.surface,
                         **call_record(p.get("name"), p.get("arguments"), profile, outcome, result,
                                       (time.perf_counter() - started) * 1000.0))
    except Exception:  # noqa: BLE001 — a record never costs the caller its answer
        pass


def _tools_call(request: dict, config: EngineConfig, session: Optional[Dict[str, Any]], profile: Optional[str],
                rid: Any, gate_open: bool) -> Tuple[dict, str, Any]:
    """One tools/call, answered: (the JSON-RPC response, how the call ended, one of CALL_OUTCOMES, and the tool's
    own result, None when no tool ran). handle() writes the call record from the last two."""
    p = request.get("params") or {}
    name, args = p.get("name"), p.get("arguments") or {}
    if not isinstance(name, str) or not isinstance(args, dict):
        return {"jsonrpc": "2.0", "id": rid, "error": {
            "code": -32602, "message": "name is a tool's name and arguments an object"}}, "invalid", None
    if profile is not None and name not in PROFILES[profile]["tools"]:
        # a mount is a BOUNDARY, not a suggestion: the tool may exist on another plane,
        # and the refusal says so by name rather than pretending it does not exist
        home = profile_of(str(name))
        return {"jsonrpc": "2.0", "id": rid, "error": {
            "code": -32602,
            "message": (f"tool '{name}' is not in the mounted profile '{profile}'" +
                        (f" — it lives on /mcp/{home}" if home else " — no such tool"))}}, "refused", None
    try:
        result = _call_tool(name, args, config, gate_open=gate_open)
        # The door, remembered: only `ask` can open it, and only because the classifier said so.
        if (name == "ask" and session is not None and isinstance(result, dict)
                and result.get("gate_open")):
            session["gate_open"] = True
    except KeyError as e:
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32602, "message": str(e)}}, "invalid", None
    except Exception as e:  # noqa: BLE001 — tool errors are results, not crashes
        from .. import telemetry  # log detail server-side; return a generic message
        telemetry.record("mcp_error", surface=config.surface, tool=str(name),
                         detail=f"{type(e).__name__}: {str(e)[:160]}")
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "content": [{"type": "text", "text": json.dumps(
                {"error": "tool error", "code": "INTERNAL_FAILURE",
                 "remedy": ERROR_CODES["INTERNAL_FAILURE"]})}], "isError": True}}, "tool_error", None
    if _is_business_error(result):
        code = classify_error(result.get("error"))
        typed = dict(result, code=code, remedy=ERROR_CODES[code])
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "content": [{"type": "text", "text": json.dumps(typed, ensure_ascii=False)}],
            "isError": True}}, "business_error", result
    # THE HOUSE ENDING (2026-10-02): a door's answer ends the same way on every door — a verdict
    # or a card, the trail, a seal, ONE next step — so an agent is never handed a lobby.
    # An internal's ending points back to the door it serves; plumbing says it is plumbing.
    from .. import doors as _doors
    if name in _doors.RAW_TOOLS and isinstance(result, dict):
        # A RECEIPT IS SERVED AS IT WAS SEALED (2026-11-23): merging `house` into the record made every
        # fetched receipt fail tools/verify_seal.py. The ending rides in the result's _meta, beside it.
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}], "isError": False,
            "_meta": {"house": _doors.house(name, result, args)}}}, "ok", result
    if name in _doors.TOOL_VERB and isinstance(result, dict):
        result = dict(result, house=_doors.house(name, result, args))
    return {"jsonrpc": "2.0", "id": rid, "result": {
        "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}], "isError": False}}, "ok", result


def handle(request: dict, config: EngineConfig, session: Optional[Dict[str, Any]] = None,
           profile: Optional[str] = None) -> Optional[dict]:
    """Pure JSON-RPC handler. Returns a response dict, or None for notifications.

    `session` is an optional mutable dict owned by the caller (the HTTP layer's per-session record,
    or one process-lifetime dict for stdio). It carries ONE thing: whether the Gate has been opened
    for this conversation. It is read here, and written only when the classifier — never the caller —
    says a turn opened the door. No session, or a session that never asked, means the Gate is closed.
    """
    rid = request.get("id")
    method = request.get("method")
    params = request.get("params")
    if not isinstance(method, str) or not isinstance(params or {}, dict):
        return {"jsonrpc": "2.0", "id": rid, "error": {
            "code": -32600, "message": "a request names its method in words and carries its params as an object"}}
    gate_open = bool((session or {}).get("gate_open"))

    if method == "initialize":
        negotiated = negotiate_protocol_version(
            (request.get("params") or {}).get("protocolVersion"))
        # THE WELCOME (Matt, 2026-10-02: "The MCP should act as a church for agents"): `instructions`
        # is what a client hands its model on connect — the door an agent is received at. One source
        # (doors.welcome): the five doors in order, the Gate, the ending, how to belong, the covenant.
        from .. import doors as _welcome_doors   # own alias: _tools_call binds `_doors`
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "protocolVersion": negotiated, "capabilities": {"tools": {}},
            "serverInfo": {"name": "narrow-highway", "version": __version__, "surface": config.surface},
            "instructions": _welcome_doors.welcome(config.surface, profile)}}
    if method == "tools/list":
        tools = [dict(t, inputSchema=_strictify(_apply_enums(t["name"],
                                    t.get("inputSchema") or {"type": "object", "properties": {}})))
                 for t in _tools_for(config, gate_open=gate_open)]
        if profile is not None:
            allowed = PROFILES[profile]["tools"]
            # the mounted plane and nothing else — plus the effect class, machine-readable,
            # so a client can review risk from the listing instead of from prose. The same class rides
            # in the protocol's own field (2026-11-23, publishing /mcp/witness to other agents): a client
            # reads `annotations.readOnlyHint` and never our `effect`, so without it every call on the
            # read-only door was presented as one that might write. True only for `read`; every other
            # class stays unhinted, so the client keeps its own default and asks.
            tools = [dict(t, effect=allowed[t["name"]],
                          annotations=dict(t.get("annotations") or {},
                                           readOnlyHint=allowed[t["name"]] == "read"))
                     for t in tools if t["name"] in allowed]
        else:
            # THE WHOLE HOUSE SAYS IT TOO (2026-12-07, the one desk): the full /mcp listing is the one a person's
            # page and most agents read, and it carried no effect at all, so neither could tell a tool that only
            # reads from one that keeps, publishes or acts outside. The same class, from the same registry, the
            # same rule: readOnlyHint is true only for `read`. A tool the registry does not name gets neither.
            tools = [dict(t, effect=_registry.CAPABILITY[t["name"]],
                          annotations=dict(t.get("annotations") or {},
                                           readOnlyHint=_registry.CAPABILITY[t["name"]] == "read"))
                     if t["name"] in _registry.CAPABILITY else t
                     for t in tools]
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": tools}}
    if method == "tools/call":
        # One call, answered, then ONE record of it (THE CALL RECORD, above): every ending passes here.
        started = time.perf_counter()
        response, outcome, result = _tools_call(request, config, session, profile, rid, gate_open)
        _record_call(config, request, profile, outcome, result, started)
        return response
    if method and method.startswith("notifications/"):
        return None  # notifications get no response
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"method not found: {method}"}}


def serve_stdio(surface: str = "secular") -> None:
    """Read newline-delimited JSON-RPC from stdin, write responses to stdout. Stdlib only.

    One process is one conversation, so a single session dict spans it — the sovereign local
    equivalent of a person's browser session: ask once, and the door stays open while you are here.
    """
    config = EngineConfig(surface)
    session: Dict[str, Any] = {}
    # JSON-RPC over stdio is UTF-8 by contract, whatever the console's code page: on Windows the default
    # stdout is cp1252 and the first non-ASCII character (an arrow in the welcome) killed the desktop
    # node with UnicodeEncodeError (2026-10-04, the first run of the desktop as a 2.0 node).
    for stream in (sys.stdin, sys.stdout):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")   # type: ignore[attr-defined]
        except (AttributeError, ValueError):
            pass
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        resp = handle(req, config, session)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
