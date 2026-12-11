"""FIND: what the keeping holds, and where."""
from __future__ import annotations

from typing import Any

from ... import corpus
from . import Call, tool


@tool("search")
def search(args: dict, call: Call) -> Any:
    # Same announced ceiling as GET /search — one rule for both doors, and the agent is TOLD
    # when it applies rather than left to assume it saw everything. (2026-08-01: this door
    # served 1.67 MB / 5.1 s for a 200-byte request asking limit=10^9.)
    from ...web.shared import bounded_limit
    _limit, _capped = bounded_limit(args.get("limit"), 10)
    # search_question strips a leading question FRAME to the subject before matching (recall-safe;
    # the raw results are still merged in) — the airlock applied to the agent's query.
    res = corpus.search_question(args.get("query", ""), limit=_limit)
    out = {"count": len(res), "results": [
        {"id": c.get("id"), "title": c.get("title"), "shelf": c.get("shelf"),
         "snippet": (c.get("body", "") or "")[:200]} for c in res]}
    if _capped:
        out["limit_capped"] = _capped
    if not res:
        # SAME MECHANISM AS THE HUMAN DOOR, DIFFERENT PLANE. A miss is a slower answer, not a
        # chore handed to a person: we go to the public-domain archives now and card what we
        # find. On the AGENT plane the card enters `public_review`, withheld from every public
        # read path until a human looks — the agent gets its answer, the shared library waits.
        #
        # The want list is only for having NO CONNECTION. Queueing something we could simply
        # have fetched turns a slower answer into someone's homework, which is backwards.
        from ... import expand as _expand
        ex = _expand.expand(args.get("query", ""), call.config, plane="agent")
        if ex.get("status") == "acquired":
            res = corpus.search_question(args.get("query", ""), limit=_limit)
            out["count"] = len(res)
            out["results"] = [{"id": c.get("id"), "title": c.get("title"),
                               "shelf": c.get("shelf"),
                               "snippet": (c.get("body", "") or "")[:200]} for c in res]
            out["expanded"] = {
                "status": "acquired", "message": ex.get("message"),
                "held_for_review": ex.get("held_for_review"),
                "documents": [{"title": d.get("title"), "url": d.get("url"),
                               "source": d.get("source"), "license": d.get("license")}
                              for d in (ex.get("documents") or [])[:5]]}
        else:
            out["expanded"] = {k: v for k, v in ex.items() if k != "documents"}
    return out


@tool("card_get")
def card_get(args: dict, call: Call) -> Any:
    c = corpus.get_card(args.get("id", ""))
    return c if c is not None else {"error": "card not found"}


@tool("cards_browse")
def cards_browse(args: dict, call: Call) -> Any:
    return corpus.browse(shelf=args.get("shelf"), limit=int(args.get("limit", 20)),
                         offset=int(args.get("offset", 0)))


@tool("cards_stats")
def cards_stats(args: dict, call: Call) -> Any:
    return corpus.stats()


@tool("daily_card")
def daily_card(args: dict, call: Call) -> Any:
    c = corpus.daily(args.get("seed"))
    return c if c is not None else {"error": "the keeping is empty"}


@tool("grid_axis")
def grid_axis(args: dict, call: Call) -> Any:
    from ... import grid
    ax = args.get("axis")
    if ax:
        v = grid.axis_view(ax)
        return v if v is not None else {"error": "unknown axis"}
    return grid.overview()


@tool("grid_dimension")
def grid_dimension(args: dict, call: Call) -> Any:
    from ... import grid
    d = args.get("dimension", "")
    if d not in grid.DIMENSIONS:
        return {"error": f"unknown dimension '{str(d)[:60]}'; one of: {', '.join(grid.DIMENSIONS)}"}
    return {"dimension": d, "axes": grid.dimension_axes(d)}


@tool("card_connections")
def card_connections(args: dict, call: Call) -> Any:
    r = corpus.connections(args.get("id", ""))
    return r if r is not None else {"error": "card not found"}


@tool("locate")
def locate(args: dict, call: Call) -> Any:
    return corpus.locate(args.get("q", ""))


@tool("library_health")
def library_health(args: dict, call: Call) -> Any:
    return corpus.health()


@tool("now")
def now(args: dict, call: Call) -> Any:
    from ... import ops as _ops   # both surfaces, never gated: the time of day belongs to all
    return _ops.now(str(args.get("tz") or "").strip() or None)


@tool("capabilities")
def capabilities(args: dict, call: Call) -> Any:
    from ... import capabilities as _caps  # both surfaces: the statement is never gated
    from ... import doors as _doors
    return dict(_caps.statement(call.config.surface), doors=_doors.doors(), welcome=_doors.welcome(call.config.surface))


@tool("pronounce")
def pronounce(args: dict, call: Call) -> Any:
    from ... import pronounce as _pron  # neutral phonetic helper, both surfaces
    return _pron.guide(args.get("text", ""))


@tool("thesaurus")
def thesaurus(args: dict, call: Call) -> Any:
    from concordance_core import thesaurus as _th   # offline WordNet synonyms/broader — the agent twin of /thesaurus
    w = str(args.get("word") or "")
    syn, broader = _th.synonyms(w), _th.broader(w)
    return {"word": w, "synonyms": syn, "broader": broader, "count": len(syn) + len(broader),
            "note": "WordNet synonyms + broader (IS-A) terms; empty if unknown or no thesaurus loaded"}


@tool("define")
def define(args: dict, call: Call) -> Any:
    from ... import dictionary as _dict   # offline Webster's 1913 + supplement — the agent twin of /dictionary
    return _dict.define(str(args.get("word") or ""))


@tool("lookup")
def lookup(args: dict, call: Call) -> Any:
    from ... import lookup as _lk         # offline deterministic value lookup — the found-value twin of verify
    return _lk.lookup(str(args.get("kind") or ""), args.get("params") or {})


@tool("steward_budget")
def steward_budget(args: dict, call: Call) -> Any:
    from ... import steward  # shows + plans; never moves money
    return steward.budget(args.get("income"), args.get("expenses") or [])


@tool("steward_cost_destroyed")
def steward_cost_destroyed(args: dict, call: Call) -> Any:
    from ... import steward
    return steward.cost_destroyed(args.get("items") or [])
