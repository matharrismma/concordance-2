"""What more than one handler needs: the search ceiling, a hit's brief, the scan cache, a thread's privacy."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict


# THE SEARCH CEILING — announced, never silent.
#
# Measured on the live secular host, 2026-08-01: `limit=1,000,000,000` returned 5,007 results in
# 1.67 MB and 5.1 seconds of server CPU, for a 200-byte request. The read rate limit is deliberately
# generous (R4 — we asked agents to use this surface), so nothing else stood between a cheap request
# and an expensive answer. Four other routes in this file already clamp (500, 50, 50, 25); the two
# BUSIEST doors — GET /search and the MCP `search` tool — were the two with no ceiling at all. That
# was an oversight, not a decision.
#
# 200 is eight times the default and more than any reader needs: we refuse abuse, not use. And when
# the ceiling is applied the answer SAYS SO (`limit_capped`), because a cap that does not report
# itself reads as "that was all of them" — the same lie as a silently truncated measurement.
SEARCH_MAX = 200


def bounded_limit(raw, default: int):
    """(limit, capped-notice-or-None) — clamp a caller's `limit` and hand back what to disclose."""
    try:
        asked = int(raw) if raw not in (None, "") else default
    except (TypeError, ValueError):
        asked = default
    if asked < 1:
        asked = default
    served = min(asked, SEARCH_MAX)
    if served < asked:
        return served, {"asked": asked, "served": served,
                        "why": f"this door serves at most {SEARCH_MAX} results per request; "
                               f"page with a narrower query rather than a larger limit"}
    return served, None


def card_brief(c: dict) -> Dict[str, Any]:
    """A search hit, with enough to know what may be CLAIMED from it.

    Traffic, measured 2026-07-30: `/search` carries ~34k requests across the three hosts (re-measured 2026-08-01 with FULL logs (the earlier figure was read from tv.access.log alone — the only log file readable without sudo — and covered 9% of traffic)) and agents are a top client of
    all traffic is ClaudeBot. The brief carried title, shelf, and a snippet — nothing about
    AUTHORITY. So an agent had to fetch the full card just to learn whether the thing it had found
    was a sealed record, a public-domain source, or a member's own opinion. That is a wasted
    round-trip on the hottest path, and worse, it is the moment where an agent in a hurry cites
    something at the wrong weight.

    `authority_tier` and `generated` are the two facts that govern what a reader may say next, so
    they travel with the hit. Both are read straight off the card — nothing new is computed, and
    nothing is asserted that the card does not already carry.
    """
    src = c.get("source") or {}
    from .. import tortoise as _tortoise
    return {"id": c.get("id"), "title": c.get("title"), "shelf": c.get("shelf"),
            "surface": c.get("surface"), "snippet": (c.get("body", "") or "")[:200],
            "authority_tier": src.get("authority_tier") or "",
            "source": src.get("label") or "",
            # Whether the WHOLE public-domain work stands one click behind this hit (the tortoise):
            # a pure host check, no I/O. Governs what a reader may DO with the hit — open the book —
            # the way authority_tier governs what they may CLAIM from it. A listing reads it to put a
            # "Read the full work" link on the hit itself, so a work is one click from the results.
            "readable": _tortoise.readable(c),
            "generated": bool(c.get("generated", False))}


def unchecked_live(card_id: str, ask: Dict[str, Any]) -> Dict[str, Any]:
    """Put the LIVE answer count onto a pure ask block. ONE copy, used by both surfaces.

    `present.derive` is pure and cached by (id, updated_at), so the block it returns can only ever
    say "nobody has checked this" — it cannot see the log, and the cache would freeze that sentence
    in place even if it could. Reading the fold belongs to a route, which is already doing I/O.
    Written once and shared, because the first version of this lived only in the HTML renderer and
    the JSON surface quietly kept telling agents nothing had been checked.
    """
    from .. import unchecked as _u
    st = _u.state_of(card_id)
    if st["disputed"]:
        head = "A reader has disputed this card."
    elif st["answered"]:
        head = f"Checked by {st['checked_by']} reader(s) — you may add your own."
    else:
        head = ask.get("headline", "")
    return dict(ask, headline=head, open=not st["answered"],
                checked_by=st["checked_by"], disputed_by=st["disputed_by"],
                disputed=st["disputed"])


def thread_is_private(thread_id: str) -> bool:
    """True if this thread is bound to someone's key — then only that key may read it."""
    try:
        from .. import binding as _b
        return bool(_b.owner_of(thread_id))
    except Exception:
        return False


# ── A per-corpus-version cache for the whole-corpus scan routes (red-team DoS #1) ────────────────────
# These GET routes recompute an aggregate over the ENTIRE resident corpus per request (seconds each on a
# large corpus). The corpus is an immutable singleton BETWEEN writes, so a result stays valid until the
# corpus changes — keyed on a cheap fingerprint (the singleton's identity + its card count), which shifts
# on a reload (a new process) or a runtime add_card. A short TTL is a backstop for any in-place edit. This
# turns a repeatable multi-second CPU cost into a one-time-per-corpus-version cost; the read rate-limit
# still bounds the very first (cold) hits.
_SCAN_CACHE = {}
_SCAN_TTL_S = 120
_SCAN_CACHE_MAX = 512


def corpus_token():
    try:
        from .. import corpus as _c
        cc = _c.default_corpus()
        return (id(cc), len(cc.cards))
    except Exception:  # noqa: BLE001
        return (0, 0)


def cached_scan(key, compute):
    """Return compute()'s result, cached until the corpus changes (or the TTL lapses). Callers must treat
    the returned value as read-only (it is shared); copy before mutating."""
    import time as _t
    tok, now = corpus_token(), _t.time()
    hit = _SCAN_CACHE.get(key)
    if hit is not None and hit[0] == tok and hit[1] > now:
        return hit[2]
    val = compute()
    if len(_SCAN_CACHE) >= _SCAN_CACHE_MAX:
        _SCAN_CACHE.clear()
    _SCAN_CACHE[key] = (tok, now + _SCAN_TTL_S, val)
    return val


_REPO_ROOT = Path(__file__).resolve().parents[3]
_FOUNDATION_DOCS = (("FOUNDATION.md", "frozen 2026-07-25 — the foundation and the mission"),
                    ("docs/WORLD.md", "the world document — every subsystem in order"),
                    ("HANDOFF.md", "the handoff — how the whole thing is carried forward"))


def psalm_of_the_day(day=None) -> Dict[str, Any]:
    """Psalm ((day_of_year - 1) % 150) + 1 for the given date (UTC today by default)."""
    import datetime as _dt
    d = day or _dt.datetime.now(_dt.timezone.utc).date()
    n = ((d.timetuple().tm_yday - 1) % 150) + 1
    return {"ref": f"Psalm {n}", "read": f"/passage?ref=Psalm%20{n}", "rule": "((day of year - 1) mod 150) + 1"}


def foundation_hashes() -> Dict[str, Any]:
    """The sha256 of each constitution document as it is on disk NOW — a reader can hash their copy
    and compare; a changed hash is a changed constitution. Absent files are reported absent."""
    import hashlib
    out: Dict[str, Any] = {"note": ("sha256 of each document as served from this node now; recompute on your copy "
                                    "— tamper-evident continuity"), "documents": []}
    for rel, what in _FOUNDATION_DOCS:
        p = _REPO_ROOT / rel
        try:
            raw = p.read_bytes()
            out["documents"].append({"file": rel, "what": what, "sha256": hashlib.sha256(raw).hexdigest(),
                                     "bytes": len(raw)})
        except OSError:
            out["documents"].append({"file": rel, "what": what, "sha256": None, "bytes": 0})
    return out
