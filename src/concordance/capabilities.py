"""The live capability statement — every public number, computed, with its definition attached.

Restores to 2.0 a capability 1.0 had and the rewrite dropped (`GET /capabilities`, 1.0 commit
18c3d5f) — along with Matt's standing rule from the day it was built (2026-06-10): *"do NOT hardcode
capability counts in page copy — they drift and break trust (the moat is TRUST)."* With no live
source to read, the pages drifted again exactly as predicted: a 2026-07-27 review found "71
verifiers", "~60 domains", and "64 checks" all claimed on one site.

The audit's finding was NOT that anyone lied. **Every one of those numbers is true of something:**

    61   distinct secular verifier MODULES          -> read as "~60 domains"
    64   distinct modules incl. witness (61 + 3)    -> read as "64 verification"
    122  domain NAMES the router accepts (aliases)  -> "mathematics" and "math" are one module
    64   verifier .py files on disk                 -> excludes __init__.py and base.py

So the fix is not to force the numbers into agreement — that would trade one wrong claim for
another. The fix is to compute each number from the running engine and **carry its definition with
it**, so a reader (human, agent, or robot) can never mistake which thing was counted. Honest on both
ends: we say what we have, and we say exactly what we mean by it.

Nothing here is hand-maintained and nothing is cached: every field is derived at call time from the
live registries (`verifiers.VERIFIERS`, the MCP tool lists, `web.api.ROUTES`, `corpus.stats()`, the
study tables). If a capability is added or removed, this statement changes with it or it is a bug.

Satisfies the frozen contract's worklist item 3 — "One capabilities manifest; all public counts
derive from it" — and its §5 DONE line "counts derive from one canonical manifest (no
hand-maintained public numbers)".
"""
from __future__ import annotations

from typing import Any, Dict, List

MISSION = ("Narrow Highway gives humans and agents a governed way to find, check, use, and preserve "
           "information without losing its source, authority, or history.")

NOTE = ("A conduit, not a source: the engine FINDS and VERIFIES; it does not generate the answer. "
        "Every count below is computed from the running engine at the moment you asked, and carries "
        "the definition of what was counted — so no number here can drift from what the code "
        "actually does, and none can be misread as a bigger claim than it is.")


def _spec_count() -> int:
    try:
        from concordance_core.verifiers import spec as _spec
        return int(_spec.catalog()["count"])
    except Exception:  # noqa: BLE001 — a count, never a crash in the capability statement
        return 0


def _rs_backend() -> str:
    try:
        from concordance_core.verifiers import riemann_accel as _ra
        return _ra.backend()
    except Exception:  # noqa: BLE001
        return "python"


def _rs_main_sum() -> str:
    try:
        from concordance_core.verifiers import riemann_accel as _ra
        return _ra.bulk_path()
    except Exception:  # noqa: BLE001
        return "python"


def _verifiers() -> Dict[str, Any]:
    from . import verifiers as V

    def by_module(reg: Dict[str, Any]) -> Dict[str, List[str]]:
        out: Dict[str, List[str]] = {}
        for name, mod in reg.items():
            out.setdefault(getattr(mod, "__name__", str(mod)), []).append(name)
        return out

    sec, wit = by_module(V.VERIFIERS), by_module(V.WITNESS_VERIFIERS)
    return {
        "secular_modules": {
            "count": len(sec),
            "means": "distinct verifier modules reachable on the secular surface",
        },
        "witness_modules": {
            "count": len(wit),
            "means": ("distinct verifier modules added on the witness surface (theology/doctrine, "
                      "scripture, witness) — surfaced only there"),
        },
        "distinct_modules_total": {
            "count": len(set(sec) | set(wit)),
            "means": "distinct verifier modules in total, secular + witness, counted once each",
        },
        "domain_names_accepted": {
            "count": len(V.VERIFIERS) + len(V.WITNESS_VERIFIERS),
            "means": ("domain NAMES the router accepts, including aliases — several names route to "
                      "one module ('mathematics' and 'math' are the same verifier), so this is "
                      "always larger than the module count and is NOT a count of capabilities"),
        },
        "spec_checks": {
            "count": _spec_count(),
            "means": ("checks held as DATA (data/verifier_specs.jsonl) and run by the generic evaluator — laws "
                      "contributed through the gate, proven by their own goldens, shipped without a deploy; "
                      "GET /specs lists them"),
        },
    }


def _tools(surface: str) -> Dict[str, Any]:
    from .config import EngineConfig
    from .mcp import server as _srv
    names = sorted(t["name"] for t in _srv._tools_for(EngineConfig(surface)))
    return {"count": len(names), "names": names,
            "means": f"MCP tools an agent can call on the {surface} surface"}


def _routes() -> Dict[str, Any]:
    from .web import api
    api_gets = sorted(api.API_GET_PATHS)
    # The machine-readable route map: every HTTP route with its methods and flags, straight from the
    # one registry (api.ROUTES). So an agent can discover endpoints — INCLUDING the POST routes that
    # api_get_paths omits (verify/audit/ask/drop/workshop…) — without parsing llms.txt prose. Pure
    # exposure of what already answers; nothing gated is revealed (authority still checks per request).
    registry = sorted(
        ({"path": r["path"], "methods": sorted(r.get("methods", ("GET",))),
          "api": bool(r.get("api")), "rate_limited": bool(r.get("rl")),
          "retired": bool(r.get("retired"))}
         for r in api.ROUTES),
        key=lambda e: e["path"])
    return {
        "api_get_paths": {"count": len(api_gets), "paths": api_gets,
                          "means": "JSON GET endpoints served by the engine (not static files)"},
        "rate_limited": {"count": len(api.RATELIMITED),
                         "means": "endpoints behind the rate limiter"},
        "registered_routes": {"count": len(api.ROUTES),
                              "means": "entries in the single route registry ROUTES"},
        "registry": {"count": len(registry), "routes": registry,
                     "means": "every HTTP route with its methods + flags — the machine-readable map "
                              "so an agent discovers endpoints (POSTs included) without parsing prose"},
    }


def _substrate() -> Dict[str, Any]:
    # ORIENTATION MUST NOT BLOCK (2026-10-11): this statement is an arriving agent's first call. It must
    # never trigger the ~600k-card corpus build or the 548k-body substance walk on the request path — a
    # 65s orientation call times out the client and is a bad front door. So the corpus counts are read
    # only when the corpus is already WARM (corpus.loaded()), and the substance split only when it is
    # already cached (ops.substance_if_cached, which never walks). A cold process reports "warming",
    # never hangs; the boot warms both in the background.
    out: Dict[str, Any] = {}
    try:
        from . import corpus
        # the profile mounts are free and always shown — a boundary nobody can discover does not reach the reader
        try:
            from .mcp.server import PROFILES
            out["mcp_profiles"] = {
                "count": len(PROFILES),
                "names": sorted(PROFILES),
                "means": ("mounts at /mcp/<name>, each serving one plane of the tool catalog "
                          "(every tool lives in exactly one); /mcp on this process serves the full catalog; "
                          "on narrowhighway.com the /mcp address is the eight-tool engine (see endpoints); "
                          "community is off unless the host enables it")}
        except Exception:                                      # noqa: BLE001 — never break the statement
            pass
        if not corpus.loaded():
            out["cards"] = {"count": None,
                            "means": "cards in the library (the shared corpus, both surfaces)",
                            "note": "the library is still warming in this process — the count is served once the corpus is loaded"}
        else:
            # the headline count only — O(1); stats()' per-shelf/per-surface Counter walks ~900k ids and
            # must never ride this orientation call.
            out["cards"] = {"count": corpus.card_count(),
                            "means": "cards in the library (the shared corpus, both surfaces)"}
            # THE FOLLOWER (corpus.poll_followed): the count follows the library's append-only card logs while
            # the engine runs; a followed file rewritten rather than appended is left to the next restart, and
            # said so here while it is. With none left the entry keeps exactly its two keys.
            follow_note = corpus.follow_note()
            if follow_note:
                out["cards"]["note"] = follow_note
            # G1 (docs/GAPS.md): a count never travels without its substance split — but only when the split
            # is already computed (the boot warms it in the background). Never walk 548k bodies on this call.
            from . import ops
            sub = ops.substance_if_cached()
            if sub:
                out["cards_substance"] = {"count": sub["substance_cards"], "means": sub["means"]["substance_cards"]}
                out["cards_stubs"] = {"count": sub["stub_cards"],
                                      "means": sub["means"]["stub_cards"] + f" — stub_ratio {sub['stub_ratio']}"}
                if sub.get("frozen_cards"):
                    out["cards_frozen"] = {"count": sub["frozen_cards"], "means": sub["means"]["frozen_cards"]}
            else:
                out["cards_substance"] = {"count": None,
                                          "means": "the substance/stub split warms in the background; served once computed"}
    except Exception as e:  # noqa: BLE001 — a substrate we cannot read is reported, never guessed
        out["cards"] = {"count": None, "unavailable": str(e)[:120]}
    try:
        from . import harmony, timeline
        out["harmony_events"] = {
            "count": len(harmony._HARMONY),
            "means": "events of Christ's life in the Harmony, each citing every gospel that records it"}
        out["timeline_events"] = {
            "count": len(timeline._TIMELINE),
            "means": "events on the Timeline across the Old Testament, New Testament, and Church History"}
        out["timeline_events_disputed"] = {
            "count": sum(1 for t in timeline._TIMELINE if t["disputed"]),
            "means": ("Timeline events whose date is genuinely disputed among scholars — these carry "
                      "BOTH positions and declare no winner")}
    except Exception as e:  # noqa: BLE001
        out["harmony_events"] = {"count": None, "unavailable": str(e)[:120]}
    return out


# THE PUBLIC MCP ENDPOINTS, named on purpose (2026-12-20, after an outside review found the desk asking the eight-tool
# engine for `ask`). One engine underneath all of them; what differs is how much of the house each one serves. The same
# table is in site/llms.txt, site/connect.html, site/.well-known/mcp.json and docs/DOOR.md (tests/test_desk_review.py).
ENDPOINTS = {
    "https://narrowhighway.com/mcp": {
        "serves": "the verification engine alone: eight tools (verify, audit, discern, find_verifier, seal_fetch, "
                  "scribe, capabilities, ledger_verify)",
        "for": "an agent that only checks numbers and formulas and wants a small, fixed tool list"},
    "https://api.narrowhighway.com/mcp": {
        "serves": "the whole house on that same engine: every door (ask, find, walk, keep, word); call tools/list "
                  "or capabilities for the live count",
        "for": "an agent that wants everything; profile mounts at /mcp/<name> serve one plane each"},
    "https://narrowhighway.org/mcp/witness": {
        "serves": "Scripture and original-language study only, every tool read-only (annotations.readOnlyHint)",
        "for": "a bot that quotes the Bible and must quote it word for word"},
    "https://narrowhighway.org/mcp": {
        "serves": "the whole house as on api.narrowhighway.com, with the Scripture tools open from the start",
        "for": "the Christian face's own clients"},
}


def statement(surface: str = "secular") -> Dict[str, Any]:
    """The whole live capability statement for a surface. Computed now; never cached, never hardcoded."""
    surface = "witness" if str(surface).lower() == "witness" else "secular"
    return {
        "mission": MISSION,
        "surface": surface,
        "note": NOTE,
        "verifiers": _verifiers(),
        "tools": _tools(surface),
        "routes": _routes(),
        "endpoints": ENDPOINTS,
        "substrate": _substrate(),
        "boundaries": {
            "generated": False,
            "means": ("nothing in the library is generated by a model; text is found and attributed, "
                      "and generated material is quarantined, never cited as a source"),
            "no_model_in_the_loop": True,
            "structuring_is_deterministic": ("a plain-language claim is reduced to checkable form by "
                      "deterministic extractors — POST /verify with a free-text `claim`, or /audit for "
                      "a whole document — with no model and no API key. An unparseable claim is "
                      "declared or FOUND as sourced cards, never guessed by a model; structured "
                      "{steps}/{mode,params} skip structuring entirely. So an agent never needs an "
                      "LLM to use this engine — enforced by the no-model-in-the-loop guard test."),
            "authority_is_never_silently_upgraded": True,
            "declines_when_it_cannot_verify": True,
            "no_account_required": True,
            "parity": ("every study surface a human reads as a page is a tool an agent can call over "
                       "the same data, under the same gate, with the same refusals"),
            "riemann_backend": _rs_backend(),
            "riemann_main_sum": _rs_main_sum(),
            "riemann_main_sum_means": ("'fft' when the blocked main sum is live: the same first-order "
                      "Riemann-Siegel formula over a long uniform block, summed by a type-1 NUFFT rather "
                      "than point by point. It is as close to exact mpmath as the point-by-point path at "
                      "every height measured, and the scan still recounts exactly near every candidate "
                      "zero with Backlund's strip count as the independent authority — a speed, never a "
                      "verdict. This is reported BESIDE riemann_backend, which keeps its own meaning"),
            "riemann_backend_means": ("the bulk Riemann-Siegel sweep (the Riemann stick): 'c' when _rs.c is "
                      "compiled on this node, else 'numpy', else 'python' — all compute the same formula and "
                      "defer to exact mpmath near every zero, so the zero count is identical whichever is live; "
                      "a speed, never a verdict"),
        },
        "how_to_read_this": ("Each count carries a 'means' line. Compare like with like: "
                             "'domain_names_accepted' counts router aliases, NOT capabilities; "
                             "'distinct_modules_total' is the honest answer to 'how many verifiers'."),
    }


__all__ = ["statement", "MISSION", "NOTE"]
