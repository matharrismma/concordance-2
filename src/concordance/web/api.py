"""Sovereign HTTP API: the floor, exposed. Stdlib only (http.server), zero required dependencies.

`dispatch()` is pure: (method, path, query, body, config) in, (status, payload) out, with no socket, so every door can be
tested without a server. One dispatcher serves both surfaces by EngineConfig(surface): .com runs "secular" (the reach),
.org "witness". `serve()` puts it on the wire.

    routing.py     a request, a reply, and the table from an address to its handler
    routes/        the handlers, one module per topic (check, find, ask, word, keep, fellowship, node)
    addresses.py   every address and its metadata, what each retired page became, which host keeps what
    pages.py       the pages the engine draws itself: receipts, badges, cards
    shared.py      what more than one handler needs
    handler.py     one HTTP request, from the socket to the answer

Scripture (a witness verifier) is imported inside the handlers that read it, never at module top: the secular surface
must not load witness code.
"""
from __future__ import annotations

import os
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional

from .. import corpus, ratelimit
from ..config import EngineConfig
from ..derivation import use_cells
from . import routes  # noqa: F401 — fills routing.TABLE
from .addresses import (API_GET_PATHS, CANONICAL_HOST, MOVED_TO_ORG, RATELIMITED, READ_LIMITED, RETIRED, ROUTES, did_you_mean,  # noqa: F401
                        home_for, not_found, one_address, public_base, rate_bucket, redirect_for, resolve_mcp_profile,
                        resolve_site_file, retire_to, sitemap_pages)
from .handler import Handler, raw_house_header  # noqa: F401
from .pages import render_badge_html, render_card_html, render_missing_html, render_seal_html  # noqa: F401
from .routing import TABLE, Request, Response, err, methods_for, ok
from .shared import psalm_of_the_day  # noqa: F401

# WHAT THE GATE IS FOR — AND WHAT IT NEVER WAS.
#
# Matt, 2026-07-31, in three passes:
#   "I think seeing them is fine. Understanding the deeper meaning comes after the gate."
#   "We don't need to refuse use. We refuse abuse."
#   "We don't hide knowledge. We aren't a secret society. Everyone is a part of the group.
#    They experience what they want of it."
#
# The Gate held twenty paths. The first pass freed fifteen — the text and its reference apparatus,
# which are seeing. The third pass freed the last five, and it is the one that settles the matter:
# a person is not made ready by being refused. Everyone is already part of the group; the depth
# they go to is theirs to choose, not ours to ration.
#
# So NOTHING here is behind the Gate, and tests/test_the_gate_refuses_abuse_not_use.py asks every door to
# prove it. The Gate itself remains — as the INVITATION it always should have been. The
# conversation that opens into Scripture still opens; ask.py still meets a reader in kind; the
# .org surface still leads with the witness and .com still leads with the proof. What is gone is
# the refusal.
#
# Abuse is still refused, by the instruments built for it: the read and write ceilings, the named
# crawler refusals in robots.txt, the operator token, the steward warrants with their terms, the
# moderation floor. And what is NOT knowledge is still governed — the operator console is
# authority, a member's private shelf is theirs, and the mesh asks for a confession because
# joining a fellowship is a covenant, not a lookup.


# HELP FIRST ON EVERY DOOR A PERSON TYPES INTO (the owner, 2026-11-20: "same as composing").
#
# The composing doors each hold their own gate — /ask, /discern, and /recombine since c8d563d.
# The LOOKUP doors did not: a structural audit of all 218 handler blocks found 27 that read a
# prose-shaped parameter, and ~17 of them are search boxes that answered a cry with a record
# list and no help. This is ONE gate at the ONE chokepoint rather than seventeen edits, because
# the path is the function, not the instances — and because a per-handler gate is a gate someone
# forgets when they add door eighteen.
#
# `ask.is_crisis` is called, never copied, and the words come from `ask.crisis_help()`, for the
# reason its own docstring gives: a copied list is a list that drifts.
#
# THE COST, MEASURED rather than assumed. Of 23 legitimate lookup terms, this intercepts five —
# `suicide`, `suicidal`, `self-harm`, `suicide prevention`, `overdose` — so looking up those
# words returns the helpline instead of a definition. It does NOT touch `euthanasia`, `martyr`,
# `despair`, `grief`, `hospice`, `laudanum`, `hemlock`, `kill`, `death`, `dying`, `end of life
# care`, `last rites`, `Samson`, `Judas`, `Ahithophel`, or `Saul fell on his own sword` — the
# scripture, history and medical lookups are untouched. A person researching prevention gets the
# number, which is the trade this project already accepts: the false-positive cost of the crisis
# net is documented as living in the backstop, and the asymmetry is the whole argument.
#
# GET only. POST bodies belong to /ask and /discern, which hold their own gates and shapes.
# `found: False` is included so /recombine's shipped contract is unchanged when this fires first.
# EVERY prose parameter present is checked, not just the first — a request carrying a benign
# `q` and a cry in `text` must still reach help.
_PROSE = ("q", "text", "claim", "question")


def _help_first(req: Request) -> Optional[Response]:
    """Help, when the words typed into any lookup door are a cry for it; otherwise None, and the door answers."""
    typed = [v for v in ((req.query.get(k) or "").strip() for k in _PROSE) if v]
    if req.method != "GET" or not typed:
        return None
    try:
        from .. import ask
        if not any(ask.is_crisis(t) for t in typed):
            return None
        help_ = ask.crisis_help()
    except Exception:  # noqa: BLE001 — fails SAFE: see recombine.answer's gate
        help_ = {"message": "Please reach a real person right now — someone who can be with you.",
                 "resources": [{"label": "Call or text 988 — US Suicide & Crisis Lifeline, 24/7", "ref": "tel:988"}]}
    return ok({"kind": "crisis", "found": False, "generated": False,
               "note": "a cry for help is answered with help, not with a search result", **(help_ or {})})


def _dispatch_core(method: str, path: str, query: Dict[str, str], body: Any, config: EngineConfig,
                   session_gate_open: bool = False, operator: bool = False) -> Response:
    req = Request((method or "GET").upper(), path.rstrip("/") or "/", query, body, config, session_gate_open, operator)
    helped = _help_first(req)
    if helped is not None:
        return helped
    handler = TABLE.get((req.method, req.path))
    if handler:
        return handler(req)
    allowed = methods_for(req.path)
    if allowed:
        status, payload = err(405, f"{req.path} takes {' or '.join(allowed)}, not {req.method}")
        return status, {**payload, "allow": list(allowed)}
    return 404, not_found(req.path)


# ── THE HOUSE ENDING on the web twins (2026-10-02, the owner: "keep going API") ─────────────────────
# A door's answer ends the same way on every door — a verdict or a card, the trail, a seal, ONE next
# step — whether it arrives through the agent catalog or its web twin. One wrapper around dispatch,
# so the handler, the tests and any other caller all see the same ending; nothing inside changes.
def dispatch(method: str, path: str, query: Dict[str, str], body: Any, config: EngineConfig,
             session_gate_open: bool = False, operator: bool = False) -> Response:
    """Pure request dispatch: (method, path, query, body, config, flags) -> (status, payload).

    session_gate_open carries the Gate across a conversation: once the person's own seeking has opened the door
    (Ask/Seek/Knock, see /ask), the witness content is surfaced on the secular reach too, not just the witness face.

    operator is the keep operator decision, computed by the handler from the REAL socket peer + the keep token (never
    X-Forwarded-For) and threaded in for the operator-only routes (the workshop drain)."""
    status, payload = _dispatch_core(method, path, query, body, config, session_gate_open, operator)
    if status == 200 and isinstance(payload, dict) and "error" not in payload:
        from .. import doors
        tool = doors.DOOR_ROUTES.get(path)
        if tool and path not in doors.RAW_ROUTES:   # a receipt is served as sealed — its ending rides in a header
            # the request is the query and, for a POST, the body: /ask's words come in the body, and the next step that
            # carries them forward said text: "" here while the same question at /mcp carried them (2026-12-10)
            asked = {**(query if isinstance(query, dict) else {}), **(body if isinstance(body, dict) else {})}
            payload = dict(payload, house=doors.house(tool, payload, asked))
    return status, payload


class _QuietServer(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        pass  # no stderr tracebacks (info leak); handlers already return clean JSON 500s


def build_server(host: str = "127.0.0.1", port: int = 8000, surface: str = "secular",
                 site_dir: str = None, warm: bool = True) -> ThreadingHTTPServer:
    """The configured server, built but NOT started, so a test can bind port 0 and drive the real wire: some guarantees
    live in the request handler, not in `dispatch()`. Pass `warm=False` to skip the ~5s corpus/verifier warm."""
    bound = type("Handler", (Handler,), {
        "config": EngineConfig(surface), "surface": surface, "dispatch": staticmethod(dispatch),
        "site": Path(site_dir).resolve() if site_dir else None,
        "limiter": ratelimit.from_env(), "read_limiter": ratelimit.from_env(read=True),   # the generous bucket: see READ_LIMITED
        "max_body": int(os.environ.get("CONCORDANCE_MAX_BODY") or 256 * 1024)})
    if warm:
        _warm()
    return _QuietServer((host, port), bound)


def _warm() -> None:
    """Warm the heavy singletons at boot (behind their locks), so the first request skips the ~5s corpus and graph build
    and concurrent first hits cannot stampede it; and import sympy/scipy/numpy, so the first heavy verification does not
    pay for that inside its own time limit (which could shed a true claim to a transient ERROR). See derivation.warm()."""
    # THE LAUNCH ROLL-CALL (2026-10-08): each warm step is timed with its resident-memory delta, then every
    # subsystem checks in (systems.checkin: ms + KB per piece, edges priced by what they pull in), one
    # journal line each, written to data/boot_checkin.json and served at /systems and on The Helm.
    # Each step is best-effort exactly as before — the boot never fails on a measurement.
    try:
        from .. import systems as _systems
        _singletons = [_systems.measure("corpus (default_corpus)", corpus.default_corpus)]
        # the corpus warm, PHASED: where its time went (corpus.LOAD_PHASES) rides in its own row
        _singletons[0]["phases"] = dict(getattr(corpus, "LOAD_PHASES", None) or {})

        def _warm_graph() -> None:
            from .. import graph as _graph_warm
            _graph_warm._graph()

        def _warm_verify_deps() -> None:
            from ..derivation import warm as _warm_verify
            _warm_verify()

        _singletons.append(_systems.measure("graph (_graph)", _warm_graph))
        _singletons.append(_systems.measure("verify deps (derivation.warm)", _warm_verify_deps))
        _systems.checkin(extra=_singletons)
    except Exception:
        pass
    # The substance split (a 548k-body walk) warms in the BACKGROUND, off the critical path: it must
    # not delay the port binding or a request, but once it lands the capabilities statement serves the
    # full split instead of "warming". capabilities is guarded regardless, so this only enriches it.
    try:
        import threading as _threading

        def _warm_substance() -> None:
            try:
                from .. import ops as _ops
                _ops.substance_of_the_keeping()
            except Exception:
                pass

        _threading.Thread(target=_warm_substance, name="nh-warm-substance", daemon=True).start()
    except Exception:
        pass
    # THE FOLLOWER (corpus.start_follower), after the corpus warm: one daemon thread per serving process
    # (nh-engine and nh-mcp alike run this serve path) polls the keeping's append-only card logs every 30 s,
    # so a card another process appends is counted without a restart. A second start is a no-op.
    try:
        corpus.start_follower()
    except Exception:
        pass


def serve(host: str = "127.0.0.1", port: int = 8000, surface: str = "secular",
          site_dir: str = None) -> None:
    """Thin http.server shell: the API + (optionally) the static site, same-origin. Stdlib only.
    Reads run in cells (cells.py): what holds Python's global lock must not hold this process."""
    use_cells()                 # before the warm, so the warm leaves the heavy libraries to the cells
    httpd = build_server(host, port, surface, site_dir)
    where = f" + site {site_dir}" if site_dir else ""
    print(f"Narrow Highway API ({surface}) on http://{host}:{port}{where}")
    httpd.serve_forever()


def serve_many(host: str, listeners: "list[tuple[int, str]]", site_dir: str = None) -> None:
    """ONE PROCESS, EVERY SURFACE (Matt, 2026-10-08: "one corpus for both surfaces").

    Each (port, surface) gets its own listener and handler — the witness on 8001, the secular on 8002,
    Caddy's upstreams unchanged — but they share ONE interpreter, one corpus, one graph, one set of verify
    deps and one launch roll-call: the warm runs once, on the first listener, and the rest find the
    singletons already resident. Measured before this: two processes, two corpora of ~1.1 GB each, the
    idle one paged out to swap so the .org paid swap-in on its first use after idle.

    The trade, stated: one failure domain — a crash takes both faces down together (deploy.sh's gate and
    auto-revert remain; its staggered witness-first canary does not apply to one unit). Ctrl-C stops all.
    Reads run in cells (cells.py), and one pool serves every listener."""
    use_cells()                 # before the warm, so the warm leaves the heavy libraries to the cells
    servers = []
    for i, (port, surface) in enumerate(listeners):
        httpd = build_server(host, port, surface, site_dir, warm=(i == 0))
        where = f" + site {site_dir}" if site_dir else ""
        tail = "" if i else "   [one process, one corpus, every surface]"
        print(f"Narrow Highway API ({surface}) on http://{host}:{port}{where}{tail}")
        servers.append((surface, httpd))
    threads = [threading.Thread(target=h.serve_forever, name=f"serve-{s}", daemon=True) for s, h in servers]
    for t in threads:
        t.start()
    try:
        for t in threads:
            t.join()
    except KeyboardInterrupt:
        for _, h in servers:
            h.shutdown()
