"""Sovereign HTTP API — the floor, exposed. Stdlib only (http.server), zero required deps.

One pure dispatcher serves BOTH surfaces via EngineConfig(surface): the .com runs
surface="secular" (the reach), the .org runs surface="witness". The witness endpoints
(/resolve, /word_study) are surfaced only on the witness surface; /verify, /search,
/seal, /identity are on both (the keeping is shared). `dispatch()` is framework-agnostic
and fully testable; `serve()` is a thin http.server shell.

Endpoints:
  GET  /            · /health      → {ok, version, surface}
  GET  /identity                   → {surface, identity}
  POST /verify   {steps:[...]} OR {mode, params}   → derivation verdict + trail (the moat)
  GET  /search?q=&limit=           → ranked corpus results (shared keeping)
  GET  /seal?hash=                 → the sealed record (the receipt), or 404
  GET  /resolve?ref=     (witness) → scripture reference → WEB text
  GET  /word_study?strongs=  (witness) → Strong's definition + occurrences
"""
from __future__ import annotations
from pathlib import Path

from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qsl, urlencode

from .. import __version__, cas, corpus, telemetry
from ..config import EngineConfig
from ..derivation import use_cells, verify_derivation
# NOTE: scripture (a witness verifier) is imported LAZILY inside the witness-gated branches
# below — never at module top. The secular surface (.com) must not load witness code.

Response = Tuple[int, Dict[str, Any]]


def _ok(payload: Dict[str, Any]) -> Response:
    return 200, payload


# Stable, machine-readable error codes so an agent branches on a CODE, not on prose (agent/bot audit
# F4, 2026-09-24). Every _err carries one — defaulted from the HTTP status, or a more specific code
# passed at the call site (e.g. OPERATOR_ONLY, SIGNATURE_REQUIRED). This brings the transport-error
# envelope up to the standard verify's verdict schema already sets. Additive: the `error` prose stays.
_ERR_CODE_BY_STATUS = {
    400: "BAD_REQUEST", 401: "UNAUTHORIZED", 403: "FORBIDDEN", 404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED", 409: "CONFLICT", 413: "TOO_LARGE", 422: "UNPROCESSABLE",
    429: "RATE_LIMITED", 500: "SERVER_ERROR", 501: "NOT_IMPLEMENTED", 503: "UNAVAILABLE",
}


def _err(status: int, msg: str, code: str = "") -> Response:
    return status, {"error": msg, "code": code or _ERR_CODE_BY_STATUS.get(status, "ERROR")}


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
# So NOTHING here is behind the Gate. This set is empty and stays empty, and the test walks the
# code to prove it. The Gate itself remains — as the INVITATION it always should have been. The
# conversation that opens into Scripture still opens; ask.py still meets a reader in kind; the
# .org surface still leads with the witness and .com still leads with the proof. What is gone is
# the refusal.
#
# Abuse is still refused, by the instruments built for it: the read and write ceilings, the named
# crawler refusals in robots.txt, the operator token, the steward warrants with their terms, the
# moderation floor. And what is NOT knowledge is still governed — the operator console is
# authority, a member's private shelf is theirs, and the mesh asks for a confession because
# joining a fellowship is a covenant, not a lookup.
AFTER_THE_GATE = frozenset()


def _gate_closed() -> Response:
    """A path of UNDERSTANDING reached before the person's seeking has opened the gate
    (Ask/Seek/Knock, Mt 7:7). Still 404 — the meaning is not surfaced yet — but MARKED, so a client
    can invite them to open it rather than showing a dead end. We present the path; we never cross
    it. The text itself is never behind this: see AFTER_THE_GATE."""
    return 404, {"error": "gate_closed", "gate": "closed",
                 "detail": "The deeper reading opens as you seek it — bring up Scripture in the "
                           "conversation, and the way opens. The text itself is already yours."}


def _card_brief(c: dict) -> Dict[str, Any]:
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


def _esc(s: Any) -> str:
    return (str("" if s is None else s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _safe_url(u: Any) -> str:
    """Allowlist URL schemes before a value reaches an href/src — blocks javascript:, data:,
    vbscript: and other script-executing schemes. Returns "" for anything not clearly safe.
    _esc handles the quote/angle-bracket context; this handles the URL-scheme context."""
    s = str("" if u is None else u).strip()
    low = s.lower().replace("\t", "").replace("\n", "").replace("\r", "")
    if low.startswith(("http://", "https://", "mailto:", "/", "#", "?", "./")):
        return s
    return ""


# ── Server-rendered page shell (shared by render_seal/badge/card_html) ────
# ONE definition of the crawlable page chrome — the <head>, the site header+nav, and the
# not-found body — so the three server-rendered pages don't each re-declare it. Data stays in
# the markup (no client-JS), so search engines and LLMs can read + cite the page.
_HEAD = ("<!doctype html><html lang=en><head><meta charset=utf-8>"
         "<meta name=viewport content=\"width=device-width,initial-scale=1\">"
         "<link rel=stylesheet href=/look.css><link rel=stylesheet href=/styles.css>")


def _site_header(nav_inner: str) -> str:
    """The brand + nav header bar. `nav_inner` is the page-appropriate set of <a> links."""
    return ("<header class=site><div class=wrap style=\"padding:.9rem 1.2rem;display:flex;"
            "justify-content:space-between;align-items:center\"><a class=brand href=/>Narrow"
            f"<span class=road>Highway</span></a><nav class=site>{nav_inner}</nav></div></header>")


def _notfound_page(title: str, body_html: str) -> str:
    """A 404 page: the shared head + a noindex meta + a minimal body. `title`/`body_html` pre-escaped."""
    return (f"{_HEAD}<title>{title} — Narrow Highway</title><meta name=robots content=noindex>"
            f"</head><body><main class=wrap>{body_html}</main></body></html>")


# THE TWO KEEPERS. Matt, 2026-08-01: ".tv isn't the priority. We focus on .com and then .org." —
# and, the same night: "We could also make the .org keep the receipts."
#
# The pages used PATH-relative canonicals, so the same page served on .com, .tv and api. declared
# three different "true addresses" and split its standing three ways. Now each addressable thing
# names its ONE keeper, whichever door served it — concentration, not redirection:
#   the LIBRARY lives on .com  — cards, the corpus, the engine;
#   the RECORD lives on .org   — seals and badges. The witness keeps the testimony; that is the
#   job description matching the domain name, and receipts.py already minted witness-surface
#   cite_urls onto .org before this constant existed.
# Old sealed records carry .com cite_urls INSIDE their hashed content — unrewritable by
# construction, and still resolving (every door serves /s/). New records name their keeper.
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


CANONICAL_LIBRARY = "https://narrowhighway.com"
CANONICAL_WITNESS = "https://narrowhighway.org"
CANONICAL_HOST = CANONICAL_LIBRARY   # cards and pages of the library


def render_seal_html(content_hash: str, record: Optional[Dict[str, Any]]) -> Tuple[int, str]:
    """Server-render a sealed receipt as a crawlable, citable HTML page (data in the markup,
    not client-JS) so search engines and LLMs can read + cite a verification. (status, html)."""
    short = _esc((content_hash or "")[:16])
    head = _HEAD
    if record is None:
        html = _notfound_page("Seal not found",
                f"<h1>No such seal</h1>"
                f"<p class=muted>No sealed record matches <span class=mono>{short}…</span>. A seal is "
                f"content-addressed — if it existed, this hash would fetch it.</p>"
                f"<p><a href=/>← Narrow Highway</a></p>")
        return 404, html
    overall = record.get("overall", "?")
    vcls = "holds" if overall == "PASS" else "broken"
    label = {"PASS": "✓ HOLDS", "REJECT": "✗ BROKEN", "QUARANTINE": "◷ INCOMPLETE"}.get(overall, _esc(overall))
    rows = []
    for v in record.get("verifier_results", []):
        claim = _esc((v.get("data") or {}).get("claim") or v.get("name") or "")
        rows.append(f"<div class=result><span class=s>{_esc(v.get('status', ''))}</span> "
                    f"<span class=t>{claim}</span><div class=trail>{_esc(v.get('detail', ''))}</div></div>")
    trail_html = "".join(rows) or "<p class=muted>(no verifier trail)</p>"
    gates = ", ".join(f"{_esc(g.get('gate'))}:{_esc(g.get('status'))}" for g in record.get("gate_results", []))

    # WHO HAS BORNE WITNESS. The attestation store existed but no reader of a receipt could see it —
    # and this page is precisely where someone lands to CHECK a claim (it is what cite_url points at).
    # A witness nobody can see is not a witness. Each signature is re-verified as this renders; an
    # entry that no longer checks is shown as broken rather than quietly dropped.
    witness_html = ""
    try:
        from .. import attest as _attest
        w = _attest.witnesses(content_hash)
        n = int(w.get("witnesses") or 0)
        bad = int(w.get("invalid") or 0)
        if n or bad:
            items = "".join(
                f"<div class=result><span class=s>{'✓' if a.get('valid') else '✗'}</span> "
                f"<span class=t>{_esc(a.get('fingerprint') or (a.get('pubkey') or '')[:16])}</span>"
                f"<div class=trail>{_esc(a.get('detail') or '')}</div></div>"
                for a in (w.get("attestations") or []))
            established = ("<b>two or three witnesses</b> — this begins to be established "
                           "(Deuteronomy 19:15)" if n >= 2 else
                           "<b>one witness</b> — a claim, not yet established (Deuteronomy 19:15 "
                           "asks two or three)")
            warn = (f" <span class=muted>{bad} attestation(s) no longer verify.</span>" if bad else "")
            witness_html = (f"<section><h2>Who has borne witness</h2>"
                            f"<p class=lede>{established}.{warn} We count the witnesses and show "
                            f"their keys; we do not tell you the matter is settled — weigh them "
                            f"yourself. Every signature here was re-checked as this page rendered.</p>"
                            f"{items}</section>")
    except Exception:  # noqa: BLE001 — a receipt renders with or without an attestation store
        witness_html = ""
    desc = (f"A re-checkable verification receipt — verdict {_esc(overall)}, sealed {short}. "
            f"Narrow Highway: every answer is a receipt, not 'trust me'.")
    html = (f"{head}<title>Receipt {short}… · {label} · Narrow Highway</title>"
            f"<meta name=description content=\"{desc}\">"
            f"<meta property=\"og:title\" content=\"Verification receipt · {label}\">"
            f"<meta property=\"og:description\" content=\"{desc}\">"
            f"<link rel=canonical href=\"{CANONICAL_WITNESS}/s/{_esc(content_hash)}\">"
            f"<meta property=\"og:type\" content=article>"
            f"<meta name=\"twitter:card\" content=\"summary\"></head><body>"
            f"{_site_header('<a href=/checkit.html>Verify</a><a href=/proof.html>Seal</a>')}<main class=wrap>"
            f"<h1>The receipt</h1><div class=\"verdict {vcls}\" style=\"font-size:1.4rem\">{label}</div>"
            f"<p class=lede>A permanent, tamper-evident record of a verification. The content hash IS "
            f"the proof — re-fetch it and the bytes must match, or it is not this record.</p>"
            f"<section><h2>Worked trail</h2>{trail_html}</section>"
            f"{witness_html}"
            f"<section class=card><div class=muted style=\"font-size:.8rem\">gates</div>"
            f"<div class=mono>{gates}</div><div class=muted style=\"font-size:.8rem;margin-top:.5rem\">"
            f"content hash (the seal)</div><div class=mono style=\"word-break:break-all\">{_esc(content_hash)}</div>"
            f"<p style=\"margin-top:.6rem\"><a href=\"/seal?hash={_esc(content_hash)}\">raw JSON ↗</a> · "
            f"re-check: <span class=mono>GET /seal?hash={short}…</span></p></section>"
            f"<footer class=site><p>Every answer is a receipt, not \"trust me.\" The engine verifies; "
            f"it does not generate the answer. <a href=/>Narrow Highway →</a></p></footer></main></body></html>")
    return 200, html


def render_badge_html(badge_hash: str, verify_result: Optional[Dict[str, Any]]) -> Tuple[int, str]:
    """Server-render a badge as a crawlable, citable HTML page (data in the markup) — MIRRORS
    render_seal_html. A badge points at N seals that STILL STAND; the page states EXACTLY N (the
    result's own copy, VERBATIM — no competency noun) and links each sealed check to its /s/<hash>
    seal page so anyone can re-check the evidence. (status, html)."""
    short = _esc((badge_hash or "")[:16])
    head = _HEAD
    if verify_result is None or not verify_result.get("ok"):
        html = _notfound_page("Badge not found",
                f"<h1>No such badge</h1>"
                f"<p class=muted>No badge matches <span class=mono>{short}…</span>. A badge is "
                f"content-addressed — if it existed, this hash would fetch it, and every seal it "
                f"points at would re-verify.</p>"
                f"<p><a href=/>← Narrow Highway</a></p>")
        return 404, html
    n = verify_result.get("checks", 0)
    copy = _esc(verify_result.get("copy") or "")   # the result's own copy — VERBATIM, no competency noun
    title = _esc(verify_result.get("title") or "")
    rows = []
    for h in verify_result.get("sealed_checks", []):
        hs = _esc(str(h))
        hshort = _esc(str(h)[:16])
        rows.append(f"<div class=result><a class=mono href=\"/s/{hs}\">{hshort}… ↗</a>"
                    f"<div class=trail>a sealed verification that re-verifies in the store</div></div>")
    checks_html = "".join(rows) or "<p class=muted>(no sealed checks stand)</p>"
    desc = (f"A re-checkable badge — {copy}, content-addressed {short}. Every referenced seal "
            f"re-verifies from the floor. Narrow Highway: a receipt you own, not a rank we grant.")
    heading = title if title else "The badge"
    html = (f"{head}<title>Badge {short}… · {copy} · Narrow Highway</title>"
            f"<meta name=description content=\"{desc}\">"
            f"<meta property=\"og:title\" content=\"Badge · {copy}\">"
            f"<meta property=\"og:description\" content=\"{desc}\"></head><body>"
            f"{_site_header('<a href=/checkit.html>Verify</a><a href=/proof.html>Seal</a>')}<main class=wrap>"
            f"<h1>{_esc(heading)}</h1><div class=\"verdict holds\" style=\"font-size:1.4rem\">{copy}</div>"
            f"<p class=lede>A badge is a receipt you OWN. It claims no mastery, skill, or level — only "
            f"that {_esc(str(n))} sealed verifications still stand when you re-check them. The evidence "
            f"is the seals below; re-fetch any one and its bytes must match, or it does not count.</p>"
            f"<section><h2>Sealed checks ({_esc(str(n))})</h2>{checks_html}</section>"
            f"<section class=card><div class=muted style=\"font-size:.8rem\">badge hash (content address)</div>"
            f"<div class=mono style=\"word-break:break-all\">{_esc(badge_hash)}</div>"
            f"<p style=\"margin-top:.6rem\"><a href=\"/badges?hash={_esc(badge_hash)}\">raw JSON ↗</a> · "
            f"re-check: <span class=mono>GET /badges?hash={short}…</span></p></section>"
            f"<footer class=site><p>A badge reports, re-checkably, how many verifications you sealed — "
            f"nothing about how good you are. Success is needing the tool less (John 3:30). "
            f"<a href=/>Narrow Highway →</a></p></footer></main></body></html>")
    return 200, html


def _unchecked_live(card_id: str, ask: Dict[str, Any]) -> Dict[str, Any]:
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


def render_card_html(card_id: str, card: Optional[Dict[str, Any]]) -> Tuple[int, str]:
    """Server-render a keeping card as a crawlable, citable HTML page (data IN the markup, not
    client-JS) — MIRRORS render_seal_html. The first artifact of 2.0 standing alone: only FOUND
    fields render (title, body, the cited source line) — cite-fair, generate nothing. Carries a
    canonical link, description + og tags, a schema.org CreativeWork (with citation) JSON-LD, and a
    cross-link to /search. 404 page carries meta robots noindex. (status, html)."""
    import json as _json
    short = _esc((card_id or "")[:24])
    head = _HEAD
    if card is None:
        html = _notfound_page("Card not found",
                f"<h1>No such record</h1>"
                f"<p class=muted>No card matches <span class=mono>{short}</span> in the keeping.</p>"
                f"<p><a href=/search>← Search the keeping</a></p>")
        return 404, html
    title = _esc(card.get("title") or card_id)
    body_txt = card.get("body") or ""
    # An ISBE stub opens into the FULL 1915 article at render time (found, attributed — the
    # guarantee reaches the reader; the resident card stays ~600 bytes). If the acquisition
    # db cannot answer, the stub renders — a shorter answer, never a broken page.
    _isbe_head = str((card.get("extra") or {}).get("isbe_headword") or "").strip()
    if _isbe_head:
        from .. import isbe as _isbe_mod
        _full = _isbe_mod.get(_isbe_head)
        if _full and _full.get("text"):
            body_txt = _full["text"]
    if _isbe_head and "\n" in body_txt:
        body_html = "".join(f"<p>{_esc(p)}</p>" for p in body_txt.split("\n\n") if p.strip())
    else:
        body_html = f"<p>{_esc(body_txt)}</p>" if body_txt else ""
    src = card.get("source") or {}
    src_ref = str(src.get("ref") or "").strip()
    src_label = str(src.get("label") or "").strip()
    src_url = _safe_url(src.get("url"))  # scheme-allowlisted — no javascript:/data: into href
    # The cited source line — cite-fair: render only what is found, generate nothing.
    cite_bits = []
    if src_label:
        cite_bits.append(_esc(src_label))
    if src_ref:
        cite_bits.append(_esc(src_ref))
    cite_text = " · ".join(cite_bits)
    if cite_text and src_url:
        source_html = (f"<div class=muted style=\"font-size:.8rem\">source</div>"
                       f"<div><a href=\"{_esc(src_url)}\">{cite_text} ↗</a></div>")
    elif cite_text:
        source_html = (f"<div class=muted style=\"font-size:.8rem\">source</div>"
                       f"<div>{cite_text}</div>")
    else:
        source_html = ""
    # THE TORTOISE DOOR — a catalogue card (the hare) that points at a fetchable public-domain source
    # opens into the WHOLE WORK, read on demand. Shown only when the source is on the allowlist
    # (Internet Archive / Gutenberg / LoC), so a card that points nowhere fetchable makes no false
    # promise. The book is never carried in the card; the reader fetches it live.
    from .. import tortoise as _tortoise
    read_block = ""
    if _tortoise.readable(card):
        read_block = (
            "<p style=\"margin:.5rem 0 1.1rem\">"
            f"<a href=\"/reader.html?card={_esc(card_id)}\" "
            "style=\"display:inline-block;border:1px solid #b8973a;background:#fbf8ee;color:#7a5f18;"
            "padding:.6rem 1.15rem;border-radius:4px;text-decoration:none;font-size:.92rem\">"
            "Read the full work &mdash; the whole source, on demand &rarr;</a></p>")
    # Related seal cross-link, if this card carries one (found only).
    # A SEAL, AND ONLY A SEAL. This used to fall back to `source_hash`, and the fallback was a
    # false claim: a `source_hash` fingerprints the SOURCE TEXT, while a seal is a sealed
    # verification record in the CAS. They are different objects. Measured 2026-07-31: 66 cards
    # carry a real `seal_hash`; **11,084 carried only a source_hash and were shown a
    # "its seal ↗" link anyway** — and every one of those resolved to 404, because the receipt was
    # never minted. Offering a receipt that does not exist is worse than offering none: it is a
    # claim of verification we never performed, on the surface built to prove we do not do that,
    # read mostly by agents. A fingerprint is not a verdict — never silently upgrade authority.
    seal_hash = str((card.get("extra") or {}).get("seal_hash") or "").strip()
    canonical = f"{CANONICAL_HOST}/card/{_esc(card_id)}"
    # ── THE OVERLAY + THE ADJOINING CARDS ────────────────────────────────────────────────────
    # Matt, 2026-07-30: "Add an overlay for each card when it is pulled by a human. Links to
    # adjoining cards as well for agents and users."
    #
    # The edges were already on the card, but they reached a reader ONLY through the JS canvas
    # below — which stays hidden until scripts run. So on ~39k card views (full-log figure,
    # 2026-08-01), every crawler, every reader without JavaScript, and ClaudeBot arrived at a dead
    # end. These are now real <a href> in the markup, so the graph is walkable by anything that can
    # read HTML. The canvas stays as enhancement for those who get it.
    from .. import present as _present
    from .. import address as _address
    _addr, _addr_unplaced = _address.derive(card)
    _over = _present.derive(card)
    _nb = _present.neighbors(card, resolve=corpus.get_card, limit=8)
    overlay = ""
    bits = [b for b in (_over.get("kind_label"), _over.get("posted"), _over.get("standing")) if b]
    if bits:
        overlay = (f"<p class=muted style=\"font-size:.78rem;margin:.1rem 0 .6rem\">"
                   f"{_esc(' · '.join(bits))}</p>")
    # THE OPEN QUESTION, PUT TO THE READER WHO ACTUALLY OPENED THIS CARD (Matt, 2026-08-01: "you
    # ask the first person that recalls the cards to verify them"). Real <a href>, no JavaScript —
    # the adjoining-card graph was invisible to every no-JS reader and every crawler across ~39k
    # views for exactly that reason, and an ask nobody can see is worse than no ask, because the
    # card then wears the same face as a checked one.
    unchecked_block = ""
    _ask = _over.get("unchecked")
    if _ask:
        # THE COUNT COMES FROM THE LOG, NOT FROM THE CARD. `present.derive` is pure and cached by
        # (id, updated_at), so the block it hands back can only ever say "nobody has checked this"
        # — it has no way to know an answer arrived, and the cache would freeze that sentence in
        # place besides. Reading the fold HERE, where I/O already happens, is what keeps the page
        # honest after the first reader answers. Without this the ask would be a lie within a
        # minute of working correctly.
        _ask = _unchecked_live(card_id, _ask)
        _links = " · ".join(
            f"<a href=\"{_esc(_ask['answers'][v])}\">{_esc(label)}</a>"
            for v, label in (("holds", "Yes, it holds"), ("wrong", "No, this is wrong"),
                             ("unsure", "I'm not sure")))
        _src = _ask.get("source") or {}
        _cite = _esc(str(_src.get("label") or ""))
        if _src.get("url"):
            _cite = f"<a href=\"{_esc(str(_src['url']))}\" rel=nofollow>{_cite}</a>"
        unchecked_block = (
            "<div style=\"border:1px solid #d8cfa8;background:#fbf8ee;padding:.7rem .85rem;"
            "margin:.8rem 0;border-radius:3px\">"
            f"<p style=\"margin:0 0 .35rem;font-weight:600\">{_esc(_ask['headline'])}</p>"
            f"<p class=muted style=\"margin:0 0 .45rem;font-size:.82rem\">{_esc(_ask['question'])}</p>"
            + (f"<p class=muted style=\"margin:0 0 .45rem;font-size:.78rem\">Source: {_cite}</p>"
               if _cite else "")
            + f"<p style=\"margin:0 0 .3rem;font-size:.85rem\">{_links}</p>"
            f"<p class=muted style=\"margin:0;font-size:.72rem\">{_esc(_ask['note'])}</p>"
            "</div>")

    adjoining = ""
    if _nb:
        rows = "".join(
            f"<li style=\"margin:.28rem 0\">"
            f"<span class=muted style=\"font-size:.72rem\">{_esc(n['relationship'])} →</span> "
            f"<a href=\"{_esc(n['href'])}\">{_esc(n['title'] or n['id'])}</a>"
            + (f" <span class=muted style=\"font-size:.72rem\">— {_esc(n['why'][:90])}</span>"
               if n.get("why") else "")
            + "</li>"
            for n in _nb)
        adjoining = (f"<section class=card style=\"margin-top:1rem\">"
                     f"<div class=muted style=\"font-size:.8rem\">adjoining cards</div>"
                     f"<ul style=\"list-style:none;padding-left:0;margin:.4rem 0 0\">{rows}</ul>"
                     f"</section>")
    desc = _esc((body_txt or (card.get("title") or ""))[:200])
    # schema.org CreativeWork — a citation-carrying record, machine-readable.
    ld: Dict[str, Any] = {"@context": "https://schema.org", "@type": "CreativeWork",
                          "identifier": card_id, "name": card.get("title") or card_id}
    if body_txt:
        ld["text"] = body_txt
    if src_label or src_ref or src_url:
        citation = {"@type": "CreativeWork"}
        if src_label:
            citation["name"] = src_label
        if src_url:
            citation["url"] = src_url
        if src_ref:
            citation["citation"] = src_ref
        ld["citation"] = citation
    # The adjoining cards, for an agent parsing structured data rather than markup. Same edges,
    # same order, so the two surfaces cannot drift apart.
    if _nb:
        ld["relatedLink"] = [f"{canonical.rsplit('/card/', 1)[0]}/card/{n['id']}" for n in _nb]
    ld_json = _esc(_json.dumps(ld, ensure_ascii=False))
    related = (f"<p style=\"margin-top:.6rem\"><a href=\"/search?q={_esc((card.get('title') or '')[:60])}\">"
               f"related in the keeping ↗</a>")
    if seal_hash:
        related += f" · <a href=\"/s/{_esc(seal_hash)}\">its seal ↗</a>"
    related += f" · <a href=\"/card?id={_esc(card_id)}\">raw JSON ↗</a></p>"
    html = (f"{head}<title>{title} · Narrow Highway</title>"
            f"<link rel=canonical href=\"{canonical}\">"
            f"<meta name=description content=\"{desc}\">"
            f"<meta property=\"og:title\" content=\"{title}\">"
            f"<meta property=\"og:description\" content=\"{desc}\">"
            f"<meta property=\"og:type\" content=article>"
            f"<meta property=\"og:url\" content=\"{canonical}\">"
            f"<meta name=\"twitter:card\" content=\"summary\">"
            f"<script type=\"application/ld+json\">{ld_json}</script></head><body>"
            f"{_site_header('<a href=/search>Search</a><a href=/checkit.html>Verify</a>')}<main class=wrap>"
            # THE INVITATION (Matt, 2026-08-01: "Imagine this is the only site someone has.").
            # 95% of measured traffic is agents, and the card page is where their citations land a
            # person — /card/* is the most-hit path on the site. That person arrives mid-library,
            # cold, with no idea the rest exists. One quiet line says what this place is and that
            # it costs nothing. Server-rendered like everything else here: no script, no account.
            "<p class=muted style=\"font-size:.74rem;margin:0 0 .55rem\">"
            "A card from <a href=\"/\">a free library</a> — ask anything, no account, works "
            "offline. Every card carries its source.</p>"
            f"<h1>{title}</h1>{overlay}{unchecked_block}{body_html}{read_block}"
            f"<section class=card>{source_html}"
            f"<div class=muted style=\"font-size:.8rem;margin-top:.5rem\">card id</div>"
            f"<div class=mono style=\"word-break:break-all\">{_esc(card_id)}</div>"
            f"<div class=muted style=\"font-size:.8rem;margin-top:.5rem\">address</div>"
            f"<div class=mono style=\"word-break:break-all\" title=\"{_esc(_addr_unplaced or 'a pure function of the fields this card carries — derived, never assigned')}\">{_esc(_addr)}</div>"
            f"{related}</section>"
            f"{adjoining}"
            # Local connection-graph — progressive enhancement (hidden until JS finds a real
            # neighborhood, so the crawlable page stands alone). Each edge links to its seal.
            f"<section class=card id=nhconn data-cid=\"{_esc(card_id)}\" style=\"margin-top:1rem;display:none\">"
            f"<div class=muted style=\"font-size:.8rem\">connections</div>"
            f"<canvas id=nhlg role=img aria-label=\"Connection graph — this card and its linked records\" style=\"width:100%;height:320px;display:block;margin:.4rem 0\"></canvas>"
            f"<p class=muted id=nhlg-cap style=\"font-size:.75rem\"></p></section>"
            # A FRONT DOOR, alongside `/`. First measured on a partial instrument; the full logs
            # (2026-08-01) show ~39k card views across the hosts against ~6k on the homepage —
            # the homepage from 2,318 distinct IPs, the widest genuine reach we have. The card page was offering
            # only its own seal and raw JSON — so the most-read surface we have said nothing about
            # the engine that makes it worth trusting, or the room where people put their own work.
            # Three doors, named plainly, in the page's own voice. No pitch.
            # THE FLAG — "the user can also flag our card as incomplete and that will trigger
            # Steward to call out for more information and expand" (Matt, 2026-08-01). One dumb
            # control opening a want of kind `expand`; the Steward's rounds do the rest.
            f"<p class=muted style=\"font-size:.78rem\"><a href=\"#\" id=nh-flag>"
            f"Is this card incomplete? Tell the library — it will call out for more ↗</a></p>"
            f"<script>document.getElementById('nh-flag').addEventListener('click',function(e){{"
            f"e.preventDefault();var el=this;"
            f"fetch('/want',{{method:'POST',headers:{{'content-type':'application/json'}},"
            f"body:JSON.stringify({{kind:'expand',card_id:document.getElementById('nhconn').dataset.cid}})}})"
            f".then(function(r){{return r.json()}}).then(function(d){{"
            f"el.textContent=d.ok?'Noted — the library will seek more on this.':(d.error||'Could not record that.')}})"
            f".catch(function(){{el.textContent='Could not reach the want list right now.'}})}});</script>"
            f"<footer class=site><p>A record from the keeping — found and cited, never generated. "
            f"<a href=/search>Search the keeping →</a></p>"
            f"<p class=muted style=\"font-size:.82rem\">"
            f"Every claim here can be checked: <a href=\"/desk.html#check\">verify one yourself ↗</a>"
            f" · members keep and share their own in <a href=\"/fellowship.html\">the fellowship ↗</a>"
            f" · <a href=\"/llms.txt\">if you are an agent, start here ↗</a></p></footer></main>"
            f"<script src=/graph.js defer></script>"
            f"<script>addEventListener('load',function(){{var s=document.getElementById('nhconn');"
            f"if(window.NHGraph&&s)NHGraph.local('nhconn','nhlg',s.getAttribute('data-cid'));}});</script>"
            f"</body></html>")
    return 200, html


# Live, canonical pages only. Retired paths (see _RETIRED) 301 to a tombstone-successor, so a
# sitemap listing them is the very drift the ROUTES comment warns of — a live surface pointing a
# crawler at a redirect instead of the content. Pruned 2026-09-23 (consolidation surface-5): the
# 19 _RETIRED entries removed; each is still caught by the 301 for inbound bookmarks/crawlers.
# 2026-12-10: the hand-kept list had drifted (an operator's instrument on it, half the doors' rooms off it, and
# two pages .com sends on to .org), so the pages are read from the one list of doors and their rooms.
def sitemap_pages(surface: str = "secular") -> List[str]:
    """The pages a face serves at their own address: the home, each door's page and rooms, and contact (and who we
    are, on the witness face: .com's Caddy sends /about.html to the proof). No address that answers a redirect."""
    from .. import doors as _doors
    hrefs = ["/"]
    for d in _doors.doors().values():
        hrefs += [d["page"]] + [v["href"] for v in d["views"]]
    hrefs += ["/contact.html"] + (["/about.html"] if surface == "witness" else [])
    out: List[str] = []
    for h in hrefs:
        p = h.split("?")[0].split("#")[0]
        if p != "/desk.html" and p not in out and p not in _RETIRED and redirect_for(surface, p) is None:
            out.append(p)
    return out


def public_base(host: str, surface: str) -> str:
    """The address a crawler should be told, from the Host header. .org's app (the witness, :8010) calls this
    engine over loopback, so for .org the header said 127.0.0.1, and its robots.txt and sitemap named 1,385
    addresses on https://127.0.0.1 (found 2026-12-10). A loopback host is the face's own public address instead;
    any other host, a node's own name included, is kept as it was asked for."""
    host = (host or "").strip().lower()
    name = "" if host.startswith("[") else host.split(":")[0]
    if name in ("", "localhost") or name.startswith("127."):
        return CANONICAL_WITNESS if surface == "witness" else CANONICAL_LIBRARY
    return "https://" + name


def build_sitemap(base_url: str, surface: str = "secular") -> str:
    """A crawlable sitemap of the main pages + EVERY public card permalink (/card/<id>) —
    so the ~5k citable, JSON-LD-bearing card pages are discoverable by search + LLM crawlers
    instead of orphaned behind JS. base_url is per-host (each surface advertises its own)."""
    urls = [f"{base_url}{p}" for p in sitemap_pages(surface)]
    try:
        for c in corpus.default_corpus().cards.values():
            if c.get("kind") == "note" and corpus.is_public(c):
                urls.append(f"{base_url}/card/{c.get('id')}")
    except Exception:
        pass
    rows = "\n".join(f"  <url><loc>{_esc(u)}</loc></url>" for u in urls)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            f"{rows}\n</urlset>\n")



def _thread_is_private(thread_id: str) -> bool:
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


def _corpus_token():
    try:
        from .. import corpus as _c
        cc = _c.default_corpus()
        return (id(cc), len(cc.cards))
    except Exception:  # noqa: BLE001
        return (0, 0)


def _cached_scan(key, compute):
    """Return compute()'s result, cached until the corpus changes (or the TTL lapses). Callers must treat
    the returned value as read-only (it is shared); copy before mutating."""
    import time as _t
    tok, now = _corpus_token(), _t.time()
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


def _foundation_hashes() -> Dict[str, Any]:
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


def dispatch(method: str, path: str, query: Dict[str, str], body: Any,
             config: EngineConfig, session_gate_open: bool = False,
             operator: bool = False) -> Response:
    """Pure request dispatch — (method, path, query, body, config, flags) → (status, payload).

    session_gate_open carries the Gate across a conversation: once the person's own seeking has
    opened the door (Ask/Seek/Knock — see /ask), the witness content is surfaced on the secular
    reach too, not just the witness face.

    operator is the keep operator decision, computed by the handler from the REAL socket peer +
    the keep token (never X-Forwarded-For) and threaded in for the operator-only routes (the
    workshop drain). Pure and defaulted, so every existing caller and test is unaffected."""
    method = (method or "GET").upper()
    path = path.rstrip("/") or "/"
    surface = config.surface
    # The Gate (Mt 7:7): witness content opens on the witness face, OR once the conversation has
    # opened the gate. The FOUNDATION is load-bearing on both faces regardless; this governs only
    # what is surfaced. We present the path; we do not cross it.
    allow_witness = config.witness_surfaced or session_gate_open

    # HELP FIRST ON EVERY DOOR A PERSON TYPES INTO (Matt, 2026-11-20: "same as composing").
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
    _typed = [v for v in ((query.get(k) or "").strip() for k in ("q", "text", "claim", "question")) if v]
    if method == "GET" and _typed:
        try:
            from .. import ask as _ask_gate
            _cry = any(_ask_gate.is_crisis(t) for t in _typed)
            _payload = _ask_gate.crisis_help() if _cry else None
        except Exception:  # noqa: BLE001 — fails SAFE: see recombine.answer's gate
            _cry, _payload = True, {"message": "Please reach a real person right now — someone who "
                                               "can be with you.",
                                    "resources": [{"label": "Call or text 988 — US Suicide & Crisis "
                                                            "Lifeline, 24/7", "ref": "tel:988"}]}
        if _cry:
            return _ok({"kind": "crisis", "found": False, "generated": False,
                        "note": "a cry for help is answered with help, not with a search result",
                        **(_payload or {})})

    if method == "GET" and path in ("/", "/health"):
        from ..validate import _HAS_JSONSCHEMA, schema_active
        # `shards` reports open file handles because on 2026-08-01 they climbed to 1023 of 1024
        # unseen, and the first symptom was every /verify answering 500. A leak that nobody can
        # watch is a leak that comes back; now health says the number out loud.
        from .. import corpus_db as _cdb
        return _ok({"ok": True, "version": __version__, "surface": surface,
                    "schema_active": schema_active(config.schema_path, config.skip_schema_validation),
                    "jsonschema": _HAS_JSONSCHEMA,
                    "shards": _cdb.open_connections()})
    if method == "GET" and path == "/health/memory":
        # WHERE THE RESIDENT CORPUS ACTUALLY SPENDS ITS MEMORY, from the live process. The freeze
        # design rests on a belief about this and nobody had measured it: 25,087 cards costing
        # 1.7 GB is ~68 KB each, which no card body explains. If the weight is the token index
        # rather than the cards, freezing moved the wrong thing. Sampled, and it says so.
        c = corpus.default_corpus()
        return _ok({"resident": c.footprint(),
                    "note": "an estimate from samples, labelled as one — see `measured_over`"})
    if method == "GET" and path == "/speak/health":
        # Is the operator's voice wired, or are we on the sovereign floor? Self-check without guessing:
        # actually synthesize one fixed line — content-addressed, so it hits the API once and the cache
        # forever after (near-free to poll). configured() only proves the env is set; this proves the
        # KEY WORKS. Matt, 2026-08-28: a glance-check after any rotation, no engineer needed.
        from .. import voice as _voice
        if not _voice.configured():
            return _ok({"voice": "floor", "wired": False,
                        "reason": "ELEVENLABS_API_KEY / ELEVENLABS_VOICE_ID not set — sovereign floor"})
        s = _voice.speak("Narrow Highway voice check.")
        if s:
            return _ok({"voice": "ceiling", "wired": True, "cache": s[1], "bytes": len(s[0])})
        return _ok({"voice": "floor", "wired": False,
                    "reason": "key present but the upstream voice call failed (bad/rotated key?) — floor"})
    if method == "GET" and path == "/tv/lineup":
        # narrowhighway.tv — the museum as an old-school cable network (the SHELL). Channels over the
        # halls we already hold; 'now playing' rotates by the clock, 'from the start' winds to the top,
        # and a 'For You' lane leads when the viewer says what they seek. Conduit — every item is a card
        # that already passed the gate, shown in a broadcast frame; nothing here is generated.
        import time as _time
        from .. import tv as _tv
        return _ok(_tv.lineup(seeking=(query.get("seeking") or "").strip(), now_epoch=_time.time()))

    if method == "GET" and path == "/tv/automaton":
        # THE AUTOMATON — the hall of the museum: bring a situation, and the witness who FACED it
        # testifies in his OWN recorded words (public-domain, cited), never a fabricated "what he would
        # say." It TESTIFIES; it never IMPERSONATES — the no-generation law made structural, since this
        # is where the impersonation temptation is strongest. Composes the strict-PD cloud (witness.py);
        # honest-empty where no gathered witness has faced this yet (a miss stays a miss). Public — the
        # text is the commons — and read-bucket limited like /witness, since it scans the same corpus.
        from .. import automaton as _automaton
        seeking = (query.get("seeking") or query.get("q") or "").strip()
        who = (query.get("witness") or "").strip() or None
        return _ok(_automaton.consult(seeking, witness=who))

    if method == "GET" and path == "/seals":
        from .. import seals as _seals
        base = "https://narrowhighway.org"
        return _ok(_seals.summary(cite_base=base))

    if method == "GET" and path == "/sticks":
        # THE TICK STICK (Matt, 2026-10-05): open questions with the marks the engine can stand behind
        from .. import tickstick as _ts
        return _ok(_ts.listing())

    if method == "GET" and path == "/stick":
        from .. import tickstick as _ts
        sid = (query.get("id") or "").strip()
        if not sid:
            return _err(400, "id required (GET /sticks lists them)")
        r = _ts.read(sid)
        if not r.get("ok"):
            to = _ts.alias(sid)          # a dead id a mark names (the stick audit, 2026-11-25): read the stick it means
            if to:
                r = _ts.read(to)
                if r.get("ok"):
                    r["resolved_from"] = sid
        return _ok(r) if r.get("ok") else _err(404, r.get("error", "no such stick"))

    if method == "GET" and path == "/sticks/graph":
        # WHERE THE STICKS POINT (2026-11-25): the stick names a stick's statement, references and marks carry, read as
        # edges - resolved on this node, through the dead-link table, or left dead (a want). Drawn on site/map.html.
        from .. import stick_graph as _sg
        return _ok(_sg.graph())

    if method == "GET" and path == "/sticks/recheck":
        # THE STICK RE-CHECK (2026-11-25): every sealed mark on the sticks re-read - its record present, unaltered and
        # HOLDS, and whether today's catalog mints the same seal. Read-only; the nightly live assay and every deploy
        # gate read it through one probe, so a lost or altered record surfaces without anyone looking for it.
        from .. import stick_recheck as _rc
        r = _rc.recheck()
        r["problems"] = [p for p in r.get("problems") or [] if p.get("integrity") in _rc.FAILING][:50]
        return _ok(r)

    if method == "GET" and path == "/status":
        # THE STATUS DOOR (2026-11-25): the tick stick's own reading for a question named plainly ("the Riemann
        # hypothesis", "P versus NP") - CITED, never a computed verdict, never a receipt. The words are not echoed.
        from .. import status as _status, doors as _dr
        q = (query.get("q") or query.get("question") or "").strip()
        if not q:
            return _err(400, "q required: a question named plainly, e.g. ?q=the Riemann hypothesis")
        st = _status.status_of(q[:2000])
        if not st:
            return _ok({"found": False,
                        "note": ("No tick stick charts a question these words name plainly. GET /sticks lists the "
                                 "questions the keeping charts; a claim with a number in it goes to POST /verify."),
                        "house": {"door": "FIND", "kind": "status", "trail": None, "seal": None, "ends": _dr.ENDS,
                                  "next_step": _dr._step("list the questions the keeping charts", "FIND", web="/sticks")}})
        return _ok({"found": True, **st,
                    "house": {"door": "FIND", "kind": "status", "trail": "stick", "seal": None, "ends": _dr.ENDS,
                              "next_step": _dr._step("read the stick: what is sealed, cited, closed and open", "FIND",
                                                     web=st["link"])}})

    if method == "POST" and path == "/stick":
        from .. import tickstick as _ts
        if not isinstance(body, dict):
            return _err(400, "question required")
        r = _ts.create(str(body.get("question") or ""), str(body.get("statement") or ""), str(body.get("field") or ""),
                       [str(x) for x in (body.get("references") or [])] if isinstance(body.get("references"), list) else None)
        return _ok(r) if r.get("ok") else _err(400, r.get("error", "refused"))

    if method == "POST" and path == "/tick":
        # a sealed tick must name a HOLDS seal in this keeping; a cited tick must name its source
        from .. import tickstick as _ts
        if not isinstance(body, dict):
            return _err(400, "stick, kind, claim required")
        r = _ts.tick(str(body.get("stick") or ""), str(body.get("kind") or ""), str(body.get("claim") or ""),
                     seal=str(body.get("seal") or ""), source=str(body.get("source") or ""),
                     up_to=body.get("up_to"), unit=str(body.get("unit") or ""), by=str(body.get("by") or ""))
        return _ok(r) if r.get("ok") else _err(400, r.get("error", "refused"))

    if method == "GET" and path == "/chains":
        # CHAINS / FLOORS / CONNECTIONS (Matt, 2026-10-07): walk a lineage of discovery from a floor, or
        # find where two chains CONNECT. Bounded traversal over the keeping's connection graph (ids only,
        # no bodies) — ?root=<card_id> for the lineage, or ?a=<id>&b=<id> for the meeting point.
        from .. import chains as _chains
        rel = (query.get("rel") or "enables").strip() or "enables"
        a = (query.get("a") or "").strip()
        b = (query.get("b") or "").strip()
        root = (query.get("root") or "").strip()
        # THE ONE MAP (Matt, 2026-10-09): ?floors=1 lists the floors the map page draws; ?floor=<id> reads one -
        # its parts, its open ends, and where the ends connect (or the recorded miss). Ids, titles, evidence only.
        if (query.get("floors") or "").strip():
            return _ok({"floors": [{"id": f, "title": (_chains._default_get_card(f) or {}).get("title") or f}
                                   for f in _chains.FLOORS]})
        floor = (query.get("floor") or "").strip()
        if floor:
            m = _chains.floor_map(floor)
            return _ok(m) if m is not None else _err(404, f"no card with id {floor!r}")
        for cid in (x for x in (a, b, root) if x):
            if _chains._default_get_card(cid) is None:
                return _err(404, f"no card with id {cid!r}")      # a lineage of nothing is not a lineage
        if a and b:
            conn = _chains.intersect(a, b, rels={rel} if rel else None)
            return _ok({"a": a, "b": b, "rel": rel, "connection": conn})
        if root:
            return _ok(_chains.chain(root, rel=rel))
        return _err(400, "give ?root=<card_id> for a lineage, or ?a=<id>&b=<id> for where two chains connect")

    if method == "GET" and path == "/roots":
        # THE CONCORDANCE OF REALITY (Matt, 2026-10-11): the Word under the map. ?node=<id> -> the verse a
        # node is anchored in or inherits (the LEAD); ?verse=<ref> -> every reality-node rooted in that
        # verse (the CONCORDANCE, outward); ?coverage=1 -> how much of reality is rooted. Found, never
        # generated — an anchor is the operator's discernment, kept, and every tie is a real verse/edge.
        from .. import roots as _roots
        node = (query.get("node") or "").strip()
        verse = (query.get("verse") or query.get("ref") or "").strip()
        weave = (query.get("weave") or "").strip()
        if (query.get("coverage") or "").strip():
            return _ok(_roots.resolved_coverage())
        if weave:
            # THE UNIFIED ENTRY — a verse woven to everything: text, reality (roots), cross-refs (TSK),
            # original words (Strong's), commentary. Connect it all, keyed by the Word.
            return _ok(_roots.entry(weave))
        if node:
            r = _roots.resolve(node)
            return _ok(r) if r else _ok({"node": node, "rooted": False,
                       "note": "not yet rooted in the Word — an open want (the engine suggests, the operator keeps)"})
        if verse:
            return _ok(_roots.confirmations(verse))
        return _err(400, "give ?node=<floor:card_floor_x | domain:x | stick:x> for its root (the lead), "
                         "?verse=<ref> for every node rooted there (the concordance), or ?coverage=1")

    if method == "GET" and path == "/papers":
        # FORAGE (Matt, 2026-10-11): search current theories/white papers across ALL domains (OpenAlex) to
        # see whether a theory fits an open want, or a structure in one field answers another. ?q=<query>
        # forages; ?fit=<structure> cross-references all domains for a structural fit (grouped by domain).
        # Found and CITED, never ingested: candidates to verify, not sealed truth; the keeping stays PD.
        from .. import papers as _papers
        q = (query.get("q") or query.get("query") or "").strip()
        fit = (query.get("fit") or "").strip()
        try:
            limit = int(query.get("limit") or (12 if fit else 8))
        except ValueError:
            limit = 8
        if fit:
            return _ok(_papers.structural_fit(fit, limit=limit))
        if q:
            return _ok(_papers.search(q, limit=limit))
        return _err(400, "give ?q=<query> to forage current theories, or ?fit=<structural description> to "
                         "cross-reference all domains for a structural fit")

    if method == "GET" and path == "/benchmarks":
        # THE ENGINE MEASURES ITSELF IN PUBLIC (Gen 3 · 7): the standing benchmarks as tools/benchmarks.py
        # measured them on this node (nightly, and at every deploy) — served from the file, with its age.
        import datetime as _dt
        import json as _bjson
        import os as _benv                      # own aliases: dispatch rebinds _os locally further down
        bp = Path(_benv.environ.get("CONCORDANCE_DATA_DIR", "").strip() or "data") / "benchmarks.json"
        try:
            b = _bjson.loads(bp.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return _err(404, "benchmarks never run on this node (tools/benchmarks.py)")
        age_h = None
        try:
            t = _dt.datetime.fromisoformat(str(b.get("generated_at")))
            age_h = round((_dt.datetime.now(_dt.timezone.utc) - t).total_seconds() / 3600, 2)
        except (TypeError, ValueError):
            pass
        b["age_hours"] = age_h
        b["stale"] = (age_h is None) or (age_h > 36)
        by = (b.get("domains") or {}).pop("by_domain", None)
        if str(query.get("detail") or "") in ("1", "true"):
            b["domains"]["by_domain"] = by
        return _ok(b)

    if method == "GET" and path == "/specs":
        # VERIFIERS AS DATA (Gen 3 · 2): every check this node holds as a spec — law, inputs, sources, seal
        from ..verifiers import spec as _spec
        return _ok(_spec.catalog())

    if method == "GET" and path == "/sync/manifest":
        # EVERY COPY IS WHOLE (Gen 3 · 1, 2026-10-04): this node as a BRANCH — its identity, its chain head and
        # the hash of every keeping file, signed. A node pins this node's fingerprint by hand and pulls.
        from .. import replicate as _rep
        return _ok(_rep.manifest())

    if method == "GET" and path == "/sync/ledger":
        from .. import replicate as _rep
        hashes_only = str(query.get("hashes_only") or "").lower() in ("1", "true", "yes")
        try:
            limit = int(query.get("limit") or 500)
        except ValueError:
            limit = 500
        return _ok(_rep.ledger_since((query.get("since") or "").strip(), limit, hashes_only=hashes_only))

    if method == "GET" and path == "/identity":
        # identity = what the engine IS (the dry, efficient truth); persona = WHO it is to talk to
        # (the separate voice / movie-style experience). The card system stays pure efficiency.
        # The FROZEN mission + kernel + agent covenant (Matt, 2026-07-25) are served here so any
        # agent that reads /identity reads the law it is bound by.
        from .. import branding as _branding
        from .. import replicate as _rep
        return _ok({"surface": surface, "name": _branding.name_for(surface),
                    # THE NODE (Gen 3 · 1): who this copy is — fingerprint + public key (public, safe to pin)
                    "node": _rep.node_public(),
                    "identity": config.identity, "persona": config.persona,
                    "motto": _branding.MOTTO,
                    # THE SEALED CONSTITUTION (2026-10-03, moat lever 3): the frozen foundation's own hash,
                    # computed from the file at request time — tamper-evident continuity, never hardcoded
                    "foundation": _foundation_hashes(),
                    "mission": ("Narrow Highway gives humans and agents a governed way to find, check, "
                                "use, and preserve information without losing its source, authority, "
                                "or history."),
                    "serves_first": ("Families, children, and communities that need us — the people "
                                     "who cannot afford to be without it. Free, no account."),
                    "kernel": ["find what is relevant", "distinguish what kind of thing it is",
                               "verify what can actually be verified", "preserve the trail",
                               "prevent authority from being silently upgraded"],
                    "agent_covenant": [
                        "retrieve from corpora first",
                        "distinguish citation from proof",
                        "quarantine generated material",
                        "request human authorization before writes",
                        "produce a receipt for consequential actions",
                        "carry provenance through every transformation",
                        "respect local data and identity boundaries",
                        "stop when evidence is incomplete"]})

    if method == "GET" and path == "/route":
        # The Router — names the member who should answer, and hands off. It NEVER answers.
        # Rule-based and deterministic (no model), so the body keeps its zero-dependency
        # property; every decision carries the evidence that produced it. No `q` -> the
        # directory of the body. See docs/THE_COMPANION.md §3.
        from .. import router as router_mod
        q = (query.get("q") or "").strip()
        if not q:
            return _ok({"surface": surface, "members": router_mod.members(),
                        "note": "pass ?q= to route an input; the Router names a member, it never answers"})
        return _ok({"surface": surface, "query": q, **router_mod.route(q)})

    if method == "GET" and path == "/bind/challenge":
        # A single-use nonce. Sign it with the private key on your drive to prove possession.
        from .. import binding as binding_mod
        return _ok(binding_mod.challenge((query.get("public_key") or "").strip()))

    if method == "POST" and path == "/bind":
        # The key on your drive IS the identity (docs/THE_COMPANION.md §4.2). No account, no
        # password, no row about you: we store a public key and the ids of threads we already
        # hold. Possession of the drive is the whole proof — and there is no recovery backdoor,
        # because a backdoor we could open for you can be opened without you.
        from .. import binding as binding_mod
        if not isinstance(body, dict):
            return _err(400, "JSON object body required")
        r = binding_mod.claim((body.get("public_key") or "").strip(), body.get("nonce"),
                              body.get("signature"),
                              (body.get("thread_id") or "").strip() or None)
        return _ok(r) if r.get("ok") else _err(403, r.get("error", "not proven"))

    if method == "POST" and path == "/book":
        # The Book of Days — answers only to the key on your drive. Written by you, indexed by
        # us: notes are stored verbatim, derived pointers are labelled with what produced them,
        # amend keeps the prior text, forget is a real delete, export hands you everything.
        # Every op spends a single-use challenge, so send each proof exactly once.
        from .. import binding as binding_mod, bookofdays as book_mod
        if not isinstance(body, dict):
            return _err(400, "JSON object body required")
        owner = binding_mod.prove((body.get("public_key") or "").strip(),
                                  body.get("nonce"), body.get("signature"))
        if not owner:
            return _err(403, "not proven — sign a fresh challenge with the key on your drive")
        op = str(body.get("op") or "read").strip()
        try:
            limit = max(1, min(int(body.get("limit") or 100), 500))
        except (TypeError, ValueError):
            limit = 100
        if op == "read":
            return _ok(book_mod.entries(owner, limit=limit))
        if op == "export":
            return _ok(book_mod.export(owner))
        if op == "write":
            r = book_mod.write(owner, body.get("text") or "")
        elif op == "amend":
            r = book_mod.amend(owner, str(body.get("entry_id") or "").strip(),
                               body.get("text") or "")
        elif op == "forget":
            r = book_mod.forget(owner, str(body.get("entry_id") or "").strip())
        elif op == "derive":
            r = book_mod.derive(owner, str(body.get("thread_id") or "").strip())
        else:
            return _err(400, "unknown op — read|write|amend|forget|derive|export")
        return _ok(r) if r.get("ok") else _err(400, r.get("error", "refused"))

    if method == "POST" and path == "/inlet":
        # Bring anything. The Router names the member, the Scribe records it verbatim, and the
        # receipt says exactly where it went — nothing is filed invisibly. Answers to your key.
        from .. import binding as binding_mod, inlet as inlet_mod
        if not isinstance(body, dict):
            return _err(400, "JSON object body required")
        who = binding_mod.prove((body.get("public_key") or "").strip(),
                                body.get("nonce"), body.get("signature"))
        if not who:
            return _err(403, "not proven — sign a fresh challenge with the key on your drive")
        r = inlet_mod.receive(who, body.get("text") or "",
                              thread_id=str(body.get("thread_id") or "").strip(),
                              surface=surface)
        return _ok(r) if r.get("ok") else _err(400, r.get("error", "nothing brought"))

    if method == "POST" and path == "/returns":
        # What should come back right now, and why — time (a deferral came due), state (sealed
        # work gone quiet), or concordance (the keeping speaks to what you keep carrying).
        # Every item answers "why now?"; nothing is inferred and nothing is generated.
        from .. import binding as binding_mod, inlet as inlet_mod
        if not isinstance(body, dict):
            return _err(400, "JSON object body required")
        who = binding_mod.prove((body.get("public_key") or "").strip(),
                                body.get("nonce"), body.get("signature"))
        if not who:
            return _err(403, "not proven — sign a fresh challenge with the key on your drive")
        try:
            limit = max(1, min(int(body.get("limit") or 10), 50))
        except (TypeError, ValueError):
            limit = 10
        return _ok(inlet_mod.returns(who, limit=limit))

    if method == "POST" and path == "/fork":
        # Branch a thread at a turn. The shared past keeps its hashes, so ancestry is PROVABLE
        # rather than asserted. A thread bound to a key may only be forked by that key.
        from .. import binding as binding_mod, branch as branch_mod
        if not isinstance(body, dict):
            return _err(400, "JSON object body required")
        tid = str(body.get("thread_id") or "").strip()
        bound_to = binding_mod.owner_of(tid)
        if bound_to:
            who = binding_mod.prove((body.get("public_key") or "").strip(),
                                    body.get("nonce"), body.get("signature"))
            if who != bound_to:
                return _err(403, "this thread is bound to a key — prove it to fork it")
        seq = body.get("seq")
        try:
            seq = None if seq is None else int(seq)
        except (TypeError, ValueError):
            return _err(400, "seq must be an integer")
        r = branch_mod.fork(tid, seq)
        return _ok(r) if r.get("ok") else _err(400, r.get("error", "refused"))

    if method == "GET" and path == "/thread/lineage":
        _tid = (query.get("id") or query.get("thread_id") or "").strip()
        if _tid and _thread_is_private(_tid):
            return _err(403, "this conversation is bound to a key — it is not readable without it")
        # Where a thread came from, and how much of the past it genuinely shares (by hash).
        from .. import branch as branch_mod
        r = branch_mod.lineage((query.get("id") or query.get("thread_id") or "").strip())
        return _ok(r) if r.get("ok") else _err(404, r.get("error", "no such thread"))

    if method == "POST" and path == "/defer":
        # Hand a thread or a note forward to a member and a time — "the Steward has this in
        # April". `due` is what lets the companion bring something back when it matters.
        from .. import binding as binding_mod, branch as branch_mod
        if not isinstance(body, dict):
            return _err(400, "JSON object body required")
        who = binding_mod.prove((body.get("public_key") or "").strip(),
                                body.get("nonce"), body.get("signature"))
        if not who:
            return _err(403, "not proven — sign a fresh challenge with the key on your drive")
        op = str(body.get("op") or "due").strip()
        if op == "due":
            return _ok(branch_mod.due(who))
        if op == "pending":
            return _ok(branch_mod.pending(who))
        if op == "defer":
            r = branch_mod.defer(who, member=str(body.get("member") or ""),
                                 when=body.get("when"), note=str(body.get("note") or ""),
                                 thread_id=str(body.get("thread_id") or "").strip())
        elif op == "release":
            r = branch_mod.release(who, str(body.get("item_id") or "").strip())
        else:
            return _err(400, "unknown op — defer|due|pending|release")
        return _ok(r) if r.get("ok") else _err(400, r.get("error", "refused"))

    if method == "GET" and path == "/land":
        # Do we already hold a card for this? Then land on it rather than searching again.
        from .. import recall as _recall
        return _ok(_recall.land((query.get("q") or "").strip()))

    if method == "GET" and path == "/cards/for-the-group":
        # Communal cards proven useful across several DIFFERENT conversations — the honest
        # candidates for the shared keeping. Candidates only: nothing is published
        # automatically, and a personal card can never appear here.
        from .. import recall as _recall
        try:
            n = max(2, min(int(query.get("min") or 3), 50))
        except (TypeError, ValueError):
            n = 3
        return _ok(_recall.for_the_group(min_conversations=n))

    if method == "GET" and path == "/thread/recalled":
        # What this conversation left behind that was worth recalling — seals, verses, words.
        _tid = (query.get("id") or query.get("thread_id") or "").strip()
        if _tid and _thread_is_private(_tid):
            return _err(403, "this conversation is bound to a key — it is not readable without it")
        from .. import recall as _recall
        return _ok(_recall.recalled(_tid))

    if method == "GET" and path == "/thread/digest":
        _tid = (query.get("id") or query.get("thread_id") or "").strip()
        if _tid and _thread_is_private(_tid):
            return _err(403, "this conversation is bound to a key — it is not readable without it")
        # An INDEX of a thread, never a summary: what was verified and sealed, what Scripture
        # it cited, which words recur, whether the chain is intact. Counted, not judged —
        # nothing is compressed away, because summarising would mean generating.
        from .. import distill as distill_mod
        tid = (query.get("id") or query.get("thread_id") or "").strip()
        r = distill_mod.digest(tid)
        return _ok(r) if r.get("ok") else _err(404, r.get("error", "no such thread"))

    if method == "GET" and path == "/thread/recall":
        _tid = (query.get("id") or query.get("thread_id") or "").strip()
        if _tid and _thread_is_private(_tid):
            return _err(403, "this conversation is bound to a key — it is not readable without it")
        # Retrieval INTO the chain — the exchanges themselves, verbatim, with why each matched.
        # This is what replaces "summarise the old turns": the past is retrieved, not rewritten.
        from .. import distill as distill_mod
        tid = (query.get("id") or query.get("thread_id") or "").strip()
        try:
            limit = max(1, min(int(query.get("limit", "5")), 25))
        except (TypeError, ValueError):
            limit = 5
        r = distill_mod.recall(tid, query.get("q") or "", limit=limit)
        return _ok(r) if r.get("ok") else _err(404, r.get("error", "no such thread"))

    if method == "POST" and path in ("/verify", "/derivation/verify"):
        # /derivation/verify is the 1.0-compatible alias (preserves the public moat contract).
        if not isinstance(body, dict):
            return _err(400, "JSON object body required")
        # THE GATEWAY'S "VERIFIED OUT" DOOR, free-text case (the wedge, 2026-09-05): an agent hands us
        # a plain-language `claim` — we FIND the checkable claim(s), verify across the engine's domains,
        # and hand back a verdict + a permanent, re-checkable receipt. Proof, not "trust me." Nothing
        # generated; nothing stored (store-nothing, no account); the claim is redacted before it is
        # sealed, so the receipt carries no PII. The precise moat path (structured {steps}/{mode,params})
        # stays below unchanged — this only adds the plain-claim door GATEWAY.md points agents to.
        claim = str(body.get("claim") or body.get("text") or "").strip()
        if claim and not body.get("steps") and not body.get("mode"):
            from .. import audit as _audit
            from .. import airlock as _airlock
            seal_on = str(query.get("seal", "1")).lower() not in ("0", "false", "no", "off")
            # THE AIRLOCK (2026-09-25): remove context before the verifier sees it, reapply after. audit
            # only ever sees the de-identified, necessity-only skeleton (framing held on the caller's
            # side, PII placeheld); a claim that cannot be de-identified safely is QUARANTINED, never
            # sent. The seal already redacts (receipts.py) — this makes the whole path, extraction
            # included, structurally clean rather than clean only at the seal.
            passage = _airlock.through(claim, lambda skel: _audit.audit(skel, config, seal=seal_on),
                                       minimal=True)
            if passage.leaked:
                telemetry.record("verify", surface=surface, verdict="QUARANTINE", mode="claim",
                                 sealed=False)
                return _ok({"verdict": "QUARANTINE", "claims_found": 0, "held": 0, "broken": 0,
                            "unchecked": 0, "checks": [], "receipt": None, "generated": False,
                            "note": ("The claim could not be de-identified safely, so nothing was sent "
                                     "to the verifier and nothing was sealed — strip the personal "
                                     "details and try again.")})
            ar = passage.result
            seal = ar.get("seal") or {}
            receipt = seal.get("cite_url") or (f"/s/{seal['content_hash']}" if seal.get("content_hash") else None)
            telemetry.record("verify", surface=surface, verdict=ar.get("verdict"),
                             mode="claim", sealed=bool(seal))
            out = {
                "verdict": ar.get("verdict"), "claims_found": ar.get("claims_found", 0),
                "held": ar.get("held", 0), "broken": ar.get("broken", 0),
                "unchecked": ar.get("unchecked", 0),
                "checks": [{"claim": c.get("claim"), "verdict": c.get("status"),
                            "domain": c.get("domain"), "detail": c.get("detail")}
                           for c in (ar.get("results") or [])],
                # COVERAGE (2026-10-08, the failure report C4): what the verdict stands on and what it does NOT —
                # PARTIAL names the unchecked text here; a governed (declined) claim names its governor.
                "coverage": ar.get("coverage"),
                "receipt": receipt, "generated": False,
                "note": ("found and verified across the engine's domains, never generated; only the "
                         "claims named were checked; the receipt is permanent and re-checkable; the "
                         "claim is de-identified in an airlock before the verifier sees it — framing and "
                         "personal details stay on your side, and the receipt carries no personal data."),
            }
            # THE FIND FALLBACK (dogfood 2026-09-06). The auditor's deterministic extractors recognize
            # only COMPUTABLE claims (arithmetic, constants, …). A developer's real claim is often a
            # LOOKUP fact ("the max acetaminophen dose is 4000 mg", "the capital of France is Paris")
            # the extractors can't parse — claims_found 0 — a dead NOTHING_TO_CHECK even though the
            # sourced keeping HOLDS the answer. So when nothing is computably checkable, FIND it: return
            # the keeping's own sourced cards, clearly labelled FOUND (cited, NOT a computed verdict —
            # no receipt is minted for a find). The receipt stays reserved for what was actually
            # computed; the two outcomes never blur. Honest, and the door is useful instead of dead.
            if not out["claims_found"]:
                # R5 (2026-10-03): a found FACT that agrees or not (the keeping's own sourced table), or
                # on-subject cards only (title names the subject), or "not held yet" with a WANT OFFERED —
                # never three unrelated cards labelled FOUND, never a computed verdict, never a receipt.
                from .. import factfind as _ff
                try:
                    out.update(_ff.verify_fallback(claim, passage.checked))
                except Exception:  # noqa: BLE001 — the find is a bonus; never break the verify answer
                    pass
            return _ok(out)
        dom = "mathematics"
        if isinstance(body.get("steps"), list):
            res = verify_derivation(body["steps"])
            if body["steps"]:
                dom = str(body["steps"][0].get("domain") or "mathematics")
        elif body.get("mode"):
            res = verify_derivation([{"id": "b", "domain": "mathematics", "spec": body}])
        else:
            return _err(400, "body must have 'steps' or {mode, params}")
        # Mint the receipt: a verdict alone is "trust me"; the seal is re-checkable. ?seal=0 opts out.
        seal_on = str(query.get("seal", "1")).lower() not in ("0", "false", "no", "off")
        from .. import receipts
        res = receipts.attach(res, config=config, domain=dom, enabled=seal_on)
        telemetry.record("verify", surface=surface, verdict=res.get("verdict"),
                         mode=str(body.get("mode") or "steps"), sealed=bool(res.get("seal")))
        return _ok(res)

    if method == "POST" and path == "/chess":
        # Chess as a deterministic verifier (game theory, applied): is this move legal, is the side
        # to move in check / checkmate / stalemate, what is the material — decided by the rules of
        # chess (move generator proven by perft), and sealed like any other verdict. It does not
        # play; it states what is true. Body: {fen, claim, move?}; claim ∈
        # {legal_move, check, checkmate, stalemate, material}.
        if not isinstance(body, dict) or not str(body.get("fen") or "").strip():
            return _err(400, "fen required")
        from .. import chess as _chess
        res = _chess.verify(str(body["fen"]), str(body.get("claim") or "check"),
                            move=(str(body["move"]) if body.get("move") else None))
        seal_on = str(query.get("seal", "1")).lower() not in ("0", "false", "no", "off")
        from .. import receipts
        res = receipts.attach(res, config=config, domain="chess", enabled=seal_on)
        telemetry.record("chess", surface=surface, verdict=res.get("verdict"),
                         sealed=bool(res.get("seal")))
        return _ok(res)

    if method == "POST" and path == "/lead":
        # THE LEAD (Matt, 2026-10-06): one body that discerns the SOLUTION (the biblical type this
        # situation is an instance of — the most applicable, it leads), the TOOL, the TECHNIQUE (a game
        # witness), and the STRATEGY (the figures' patterns and where they failed), then APPLIES the gate
        # to whatever is computably checkable. Composes archetypes + router + principles + the witnesses +
        # the gate; authors nothing, renders no verdict of its own; crisis outranks all. Body: {situation}.
        if not isinstance(body, dict):
            return _err(400, "JSON object body required")
        situation = str(body.get("situation") or body.get("text") or "").strip()
        if not situation:
            return _err(400, "a situation is required")
        from .. import lead as _lead, audit as _audit, airlock as _airlock

        def _apply(s: str):
            seal_on = str(query.get("seal", "1")).lower() not in ("0", "false", "no", "off")
            passage = _airlock.through(s, lambda skel: _audit.audit(skel, config, seal=seal_on), minimal=True)
            if passage.leaked:
                return {"verdict": "QUARANTINE", "claims_found": 0, "checks": [], "receipt": None}
            ar = passage.result or {}
            seal = ar.get("seal") or {}
            return {"verdict": ar.get("verdict"), "claims_found": ar.get("claims_found", 0),
                    "checks": [{"claim": c.get("claim"), "verdict": c.get("status"), "domain": c.get("domain"),
                                "detail": c.get("detail")} for c in (ar.get("results") or [])],
                    "coverage": ar.get("coverage"),
                    "receipt": seal.get("cite_url") or (f"/s/{seal['content_hash']}" if seal.get("content_hash") else None)}

        res = _lead.lead(situation, apply_fn=_apply)
        telemetry.record("lead", surface=surface, verdict=(res.get("applied") or {}).get("verdict"))
        return _ok(res)

    if method == "POST" and path == "/conductor/manufacture":
        # THE CONDUCTOR'S SHOP CALC DOOR (M2): route an engineering claim + its MFG numbers through the
        # engine's own manufacturing verifier -> seal -> hash-chained ledger, and report the disposition
        # (CALCULATED/CONTROLLED/PROVISIONAL/OPEN). Connects organs, rebuilds none; the engine verifies
        # the calc, the engineer decides the label; crisis outranks all. Body: {claim, calc, disposition?}.
        if not isinstance(body, dict):
            return _err(400, "JSON object body required")
        claim = str(body.get("claim") or "").strip()
        calc = body.get("calc")
        if not claim:
            return _err(400, "a claim is required")
        if not isinstance(calc, dict) or not calc:
            return _err(400, "calc must be a non-empty MFG_VERIFY spec object")
        from .. import manufacture as _manufacture
        res = _manufacture.manufacture(claim, calc, disposition=body.get("disposition"), config=config)
        telemetry.record("manufacture", surface=surface, verdict=res.get("verdict"))
        return _ok(res)

    if path == "/trajectory":
        # THE TRAJECTORY OF A PATH (Matt, 2026-10-06): success guides, failure narrows. GET ?path= measures
        # a path's trajectory (Wilson floor + direction); POST {path, success, seal|witness} records an
        # outcome (a SUCCESS needs a witness — never self-graded; a FAILURE is recorded freely).
        from .. import trajectory as _traj
        if method == "GET":
            if query.get("tree"):
                return _ok(_traj.tree(str(query["tree"])))
            if query.get("balance"):
                return _ok(_traj.balance(str(query["balance"])))
            if query.get("standard"):
                return _ok(_traj.standard(str(query["standard"])) or {"detail": "no proven standard yet"})
            if query.get("downline"):
                return _ok(_traj.downline_value(str(query["downline"])))
            if query.get("fruit"):
                return _ok(_traj.fruit(str(query["fruit"])))
            pth = str(query.get("path") or "").strip()
            if not pth:
                return _err(400, "path required (?path=… · or ?tree=/?balance=/?standard=<unit>)")
            return _ok(_traj.measure(pth))
        if method == "POST":
            if not isinstance(body, dict) or not str(body.get("path") or "").strip():
                return _err(400, "body {path, success, seal|witness, parent?} required")
            r = _traj.record(str(body["path"]), bool(body.get("success")),
                             seal=str(body.get("seal") or ""), witness=str(body.get("witness") or ""),
                             note=str(body.get("note") or ""), parent=str(body.get("parent") or ""))
            if not r.get("ok"):
                return _err(400, r.get("error") or "could not record")
            return _ok(r)

    if method == "GET" and path == "/path":
        # Wayfinding — a floorplan of the keeping. Given what you're asking (q) and optionally the
        # thread you're in, return where you stand, the connected rooms (on-topic by construction),
        # where you've been, and the next step. Deterministic; reads only.
        from .. import wayfind as _wf
        return _ok(_wf.path(q=(query.get("q") or "").strip() or None,
                            thread_id=(query.get("thread") or "").strip() or None))

    if method == "POST" and path == "/audit":
        # The Auditor: deterministic extractors find every checkable claim in a pasted text,
        # the moat verifies the lot, one sealed coverage report comes back. Extraction is
        # conservative — it would rather miss a claim than check the wrong one.
        if not isinstance(body, dict) or not str(body.get("text") or "").strip():
            return _err(400, "text required")
        from .. import audit as _audit
        seal_on = str(query.get("seal", "1")).lower() not in ("0", "false", "no", "off")
        res = _audit.audit(str(body["text"]), config, seal=seal_on)
        telemetry.record("audit", surface=surface, verdict=res.get("verdict"),
                         claims=res.get("claims_found", 0), sealed=bool(res.get("seal")))
        return _ok(res)

    if method == "POST" and path == "/context/run":
        # THE CONTEXT LOOP — node-local ONLY. Runs the whole circuit behind the node's own walls: hold
        # the private/framing context, verify ONLY the necessity-only, de-identified skeleton in-process,
        # then reattach the verdict with the boundary declared. It is OFF unless the operator opts in
        # (CONCORDANCE_SOVEREIGN_NODE), because on the SHARED hosted server this request body would carry
        # the caller's full private text to us — the exact thing the loop exists to prevent (context
        # stays local). On the shared server: strip locally and send only the skeleton to /verify.
        import os as _os
        # EXPLICIT truthy allowlist — a bare "non-empty" check would let CONCORDANCE_SOVEREIGN_NODE=0/false
        # (an operator's attempt to DISABLE) turn the private-context loop ON on the shared server.
        if _os.environ.get("CONCORDANCE_SOVEREIGN_NODE", "").strip().lower() not in ("1", "true", "yes", "on"):
            return _err(403, "the context loop runs only on a sovereign node — set "
                             "CONCORDANCE_SOVEREIGN_NODE to enable it on your own machine; on the shared "
                             "server, strip locally and send only the skeleton to /verify")
        if not isinstance(body, dict) or not str(body.get("text") or "").strip():
            return _err(400, "text required")
        from .. import context as _context
        seal_on = str(query.get("seal", "1")).lower() not in ("0", "false", "no", "off")
        res = _context.run_verified(str(body["text"]), config=config, seal=seal_on)
        telemetry.record("context_run", surface=surface, verdict=res.get("status"))
        return _ok(res)

    if method == "POST" and path == "/days":
        # Your days: time + concentration, counted from the conversations THIS BROWSER holds.
        # POST, not GET, because a roster of thread ids is personal and belongs in a body rather
        # than a query string that lands in access logs and history. Nothing is enumerated here:
        # ids the caller does not hold simply return nothing, and crisis is never charted.
        if not isinstance(body, dict) or not isinstance(body.get("thread_ids"), list):
            return _err(400, "thread_ids (a list) required")
        try:
            tz = int(body.get("tz_offset_minutes") or 0)
        except (TypeError, ValueError):
            tz = 0
        tz = max(-840, min(840, tz))
        from .. import days as _days
        res = _days.chart(body["thread_ids"], tz_offset_minutes=tz)
        telemetry.record("days", surface=surface, threads=res.get("threads_found", 0))
        return _ok(res)

    if method == "GET" and path == "/apothecary":
        # The Apothecary: read + search the living-with-the-land shelf. ?q= searches,
        # ?id= opens one monograph, bare browses. Safety and verdicts travel with every entry.
        from .. import apothecary as _apo
        if query.get("id"):
            res = _apo.get(str(query["id"]))
            return _ok(res) if res.get("ok") else _err(404, res.get("error", "not found"))
        if query.get("q"):
            return _ok(_apo.search(str(query["q"])))
        return _ok(_apo.browse())

    if method == "POST" and path == "/apothecary/propose":
        # the write side: received and queued for the keeper — never self-publishing
        if not isinstance(body, dict) or not str(body.get("text") or "").strip():
            return _err(400, "text required")
        from .. import apothecary as _apo
        res = _apo.propose(str(body["text"]), name=str(body.get("name") or ""),
                           kind=str(body.get("kind") or ""))
        return _ok(res) if res.get("ok") else _err(400, res.get("error", "refused"))

    if method == "POST" and path == "/pins":
        # what the pages this browser holds are still carrying. POST: ids are personal.
        if not isinstance(body, dict) or not isinstance(body.get("thread_ids"), list):
            return _err(400, "thread_ids (a list) required")
        from .. import pins as _pins
        return _ok(_pins.collect(body["thread_ids"]))

    if method == "POST" and path == "/pins/done":
        if not isinstance(body, dict) or not body.get("thread_id") or not body.get("id"):
            return _err(400, "thread_id and id required")
        from .. import pins as _pins
        res = _pins.done(str(body["thread_id"]), str(body["id"]))
        return _ok(res) if res.get("ok") else _err(404, res.get("error", "not found"))

    if method == "POST" and path == "/console":
        # THE CONSOLE — audio-native coach & scribe. Crisis-first, then route (ask · dictate · schedule
        # · copies), or form a LOCATED artifact from anything dropped in (the location, never the blob).
        # Returns the small, speakable, LoRa-ready payload. See docs/CONSOLE.md.
        if not isinstance(body, dict):
            return _err(400, "text or intake required")
        from .. import console as _console
        intake = body.get("intake")
        if isinstance(intake, dict):
            # A PDF may be sent as base64 for TEXT extraction only — we extract, then discard the bytes
            # (we keep the location + the usable text, never the blob). Capped so intake stays light.
            pdf_bytes = None
            b64 = intake.get("pdf_b64")
            if isinstance(b64, str) and b64:
                import base64 as _b64
                try:
                    pdf_bytes = _b64.b64decode(b64)
                except Exception:  # noqa: BLE001
                    pdf_bytes = None
                if pdf_bytes and len(pdf_bytes) > 12_000_000:
                    return _err(413, "file too large to extract here — keep it on a drive and give the location")
            r = _console.intake_artifact(
                source_location=str(intake.get("source_location") or ""),
                kind=str(intake.get("kind") or "file"), title=str(intake.get("title") or ""),
                extracted_text=str(intake.get("extracted_text") or ""),
                sha256=str(intake.get("sha256") or ""), pdf_bytes=pdf_bytes)
            return _ok(r) if r.get("ok") else _err(400, r.get("error") or "a source location is required")
        text = str(body.get("text") or "").strip()
        if not text:
            return _err(400, "text or intake required")
        from .. import ask as _ask
        gate_open = (surface == "witness") or session_gate_open or _ask.gate_signal(text)
        # THEIR OWN COPY — a book the reader dropped in (its extracted text, held EDGE-SIDE by the
        # client, sent along here). Store-nothing: we locate and read within it, keep nothing. Capped so
        # one request stays light; a whole library belongs on their drive, not in a request body.
        src_text = body.get("source_text")
        src_text = str(src_text)[:2_000_000] if isinstance(src_text, str) and src_text.strip() else None
        src_title = str(body.get("source_title") or "")[:200] or None
        # a pending Socratic check the learner is answering: {unit, subject}, held client-side
        answering = body.get("answering") if isinstance(body.get("answering"), dict) else None
        # v1: dictation is kept edge-side (store-nothing, no account); the signed-write owner arrives
        # with the covenant flow. A proven owner may be threaded here later.
        r = _console.dispatch(text, config, owner=None, gate_open=gate_open,
                              source_text=src_text, source_title=src_title, answering=answering)
        # THE SAME DECK the typed chat keeps (2026-09-02): the Console spoke every utterance and
        # forgot it the instant the response was sent — no thread_id in or out, so "It's one
        # conversation, we pick up whatever thread you pull" (threads.py's own keystone) never
        # reached the voice door at all. Mirrors /ask exactly, off to the side: never alters or
        # breaks the spoken answer. A client that sends the SAME thread_id it uses for the typed
        # chat gets ONE continuous relationship whether they type or speak.
        try:
            from .. import threads as _threads
            tid = body.get("thread_id") if isinstance(body.get("thread_id"), str) else None
            if not tid:
                tid = _threads.new_thread(surface)["thread_id"]
            try:
                _threads.append(tid, text, r, surface=surface, gate_open=gate_open)
            except ValueError:  # a malformed client-held id — start a fresh deck instead of failing
                tid = _threads.new_thread(surface)["thread_id"]
                _threads.append(tid, text, r, surface=surface, gate_open=gate_open)
            r["thread_id"] = tid
            from .. import recall as _recall
            landed = _recall.land(text, thread_id=tid)
            if landed.get("landed"):
                r["landed"] = landed["cards"]
            kept = _recall.remember(tid)
            if kept.get("ok") and kept.get("count"):
                r["recalled"] = kept["kept"]
        except Exception:  # noqa: BLE001 — the spoken answer stands even if the deck write fails
            pass
        return _ok(r)

    if method == "GET" and path == "/v1/models":
        from . import openai_door as _od
        return _ok({"object": "list", "data": _od.MODELS})

    if method == "POST" and path == "/v1/chat/completions":
        # THE OPENAI-COMPATIBLE DOOR. A client that speaks the OpenAI chat shape (Open WebUI, LM Studio,
        # Continue, a phone app, `openai` in a script) points its base URL here and asks for the model
        # "narrow-highway". The last user turn walks through the SAME front door a person does — crisis
        # first, then the classifier — and the reply is composed from the answer's own found text; the
        # structured answer (verdict, seal, house ending) rides along under `narrow_highway`. Nothing is
        # generated. Streaming is one chunk and [DONE] — honest, since nothing here is produced token by
        # token. The Gate keys on the text and the session cookie, exactly as /ask.
        from . import openai_door as _od
        from .. import ask as _ask, doors as _doors
        if not isinstance(body, dict):
            return _err(400, "JSON object body required")
        text = _od.last_user_text(body.get("messages"))
        if not text:
            return _err(400, "messages must end with a user turn carrying text")
        prior_open = (surface == "witness") or session_gate_open
        gate_open = prior_open or _ask.gate_signal(text)
        r = _ask.respond(text, config, gate_open=gate_open, gate_just_opened=gate_open and not prior_open)
        if isinstance(r, dict) and "error" not in r:
            try:
                r = dict(r, house=_doors.house("ask", r, {"text": text}))   # the ending rides along, as on /ask
            except Exception:  # noqa: BLE001 — the reply never fails for want of its ending
                pass
        comp = _od.completion(r, model=str(body.get("model") or _od.MODEL))
        if body.get("stream"):
            return 200, {"_sse": _od.sse_chunks(comp)}
        return _ok(comp)

    if method == "POST" and path == "/ask":
        # The conduit front door: find + verify + cite, never generate. Deterministic router.
        if not isinstance(body, dict) or not str(body.get("text") or "").strip():
            return _err(400, "text required")
        from .. import ask as _ask, threads as _threads
        text = str(body["text"])
        tid = body.get("thread_id") if isinstance(body.get("thread_id"), str) else None
        # The Gate (Ask/Seek/Knock, Mt 7:7): facts by default; once the person's own seeking opens
        # the door, bring the Word — and keep bringing it. The open state lives on the thread (the
        # Deck remembers), so the door, once opened, stays open. We present; we do not cross.
        rec = _threads.get(tid) if tid else None
        prior_open = bool(rec and rec.get("gate_open")) or (surface == "witness") or session_gate_open
        gate_open = prior_open or _ask.gate_signal(text)
        just_opened = gate_open and not prior_open
        r = _ask.respond(text, config, gate_open=gate_open, gate_just_opened=just_opened)
        # Checking should not need a button. If the person wrote prose carrying numbers and the
        # router did not already send it to a verifier, the Auditor extracts the checkable claims
        # and checks them. This runs BEFORE the deck write so the stored exchange is the response
        # the person actually saw — attaching it afterwards left the record missing the check.
        # Never on crisis: numbers in "i have 3 kids and 40 dollars" must not summon arithmetic.
        if r.get("kind") not in ("verify", "crisis") and any(c.isdigit() for c in text):
            try:
                from .. import audit as _audit
                # Seal the checked turn so the visitor sees the engine's guarantee made real (a live,
                # re-checkable /s/<hash> receipt) — but index=False: the ambient audit is high-frequency,
                # so it seals durably (CAS + ledger) WITHOUT a card: index=False keeps it out of the live corpus
                # and card=False (2026-10-08) keeps it out of receipt_cards / verified_cards too — THAT is the
                # governor (Jevons): the ambient path can grow the CAS and the ledger by one object per DISTINCT
                # true claim (content-addressed), never the card files that every boot re-reads. The explicit
                # /verify door still mints cards; there is no steward budget on this path and none is claimed.
                _a = _audit.audit(text, config, seal=True, index=False, card=False)
                if _a.get("claims_found"):
                    r["audit"] = _a
                else:
                    # A FOUND FACT (2026-10-07): nothing computable, but the keeping's own sourced table may
                    # hold the lookup fact the words name (a half-life, a boiling point, an atomic weight) —
                    # the same honest answer the /verify door gives: cited, never a computed verdict, never a
                    # receipt. Pure (the tables only, no corpus), so it costs nothing on the hot path.
                    from .. import factfind as _ff
                    _fact = _ff.find_fact(text)
                    if _fact and _fact.get("field"):
                        _fact["sentence"] = _ff.fact_sentence(_fact)
                        r["found_fact"] = _fact
            except Exception:  # noqa: BLE001
                pass
        # Anticipate — a step ahead: the likely next question, as clickable follow-ups. Best-effort,
        # off to the side; never on crisis/grief (anticipate() returns nothing there).
        try:
            _nxt = _ask.anticipate(text, r)
            if _nxt:
                r["next"] = _nxt
        except Exception:  # noqa: BLE001
            pass
        # The Deck: append this exchange (verbatim user text + the exact response) so the
        # conversation is one continuous, resumable chain, carrying the sticky gate state. Nothing
        # generated. Best-effort, OFF TO THE SIDE — never alters the answer, never breaks it.
        try:
            if not tid:
                tid = _threads.new_thread(surface)["thread_id"]
            try:
                _threads.append(tid, text, r, surface=surface, gate_open=gate_open)
            except ValueError:  # a malformed client-held id — start a fresh deck instead of failing
                tid = _threads.new_thread(surface)["thread_id"]
                _threads.append(tid, text, r, surface=surface, gate_open=gate_open)
            r = {**r, "thread_id": tid}
            # the organizing book: a list or reminder the responder discerned is pinned to
            # THIS page, so it greets the person at the next open. Off to the side — a pin
            # failure never breaks the answer.
            if r.get("pin"):
                try:
                    from .. import pins as _pins
                    _pins.add(tid, r["pin"]["kind"], r["pin"]["text"], due=r["pin"].get("due"))
                except Exception:  # noqa: BLE001
                    pass
            # Recall: promote what this exchange left behind — a sealed receipt, a verse
            # reached for, a word studied — into cards. We cannot recall everything; we
            # recall what is worth recalling. The chain keeps every word regardless.
            # Off to the side, like the deck write: never alters or breaks the answer.
            try:
                from .. import recall as _recall
                # We search once. If a card is already held for what this names, land on it —
                # it comes back first, and the use is counted toward what the card has earned.
                landed = _recall.land(text, thread_id=tid)
                if landed.get("landed"):
                    r["landed"] = landed["cards"]
                kept = _recall.remember(tid)
                if kept.get("ok") and kept.get("count"):
                    r["recalled"] = kept["kept"]
            except Exception:  # noqa: BLE001
                pass
        except Exception:  # noqa: BLE001 — the conduit answer stands even if the deck write fails
            pass
        # Fellowship: if others are already studying this, point to them — the conversation opens into
        # real community (John 3:30). FOUND, never generated; off to the side; never breaks the answer;
        # never for crisis (help-first stays clean). Only when the door is open (they're seeking).
        if r.get("kind") != "crisis" and (gate_open or r.get("kind") in ("ultimate", "scripture")):
            try:
                from .. import groups as _groups
                fs = _groups.suggest(text).get("groups", [])
                if fs:
                    r["fellowship"] = fs
            except Exception:  # noqa: BLE001 — a pointer to community is a bonus, never load-bearing
                pass
        telemetry.record("ask", surface=surface, kind=r.get("kind"), thread=tid, gate=gate_open)
        return _ok(r)

    if method == "POST" and path == "/journal":
        # The Journal: keep the day's ideas/writings — the extra that rescues what chats waste.
        if not isinstance(body, dict) or not str(body.get("text") or "").strip():
            return _err(400, "text required")
        from .. import stacks
        topics = body.get("topics") if isinstance(body.get("topics"), list) else None
        r = stacks.journal_add(str(body["text"]), kind=str(body.get("kind") or "idea"), topics=topics)
        telemetry.record("journal", surface=surface, kind=str(body.get("kind") or "idea"))
        return _ok(r)

    if method == "POST" and path == "/steward/budget":
        # Steward: the honest arithmetic of a household, sealed. It shows; it never moves money.
        if not isinstance(body, dict):
            return _err(400, "JSON object required")
        from .. import steward
        b = steward.budget(body.get("income"), body.get("expenses") or [])
        # Seal the math in exact integer cents — a receipt for your money (the moat applied to finance).
        inc_c, tot_c, net_c = round(b["income"] * 100), round(b["total_expenses"] * 100), round(b["net"] * 100)
        from ..derivation import verify as _verify
        from .. import receipts
        res = _verify({"mode": "equality",
                       "params": {"expr_a": str(net_c), "expr_b": f"({inc_c})-({tot_c})", "variables": {}}})
        b["seal"] = receipts.attach(res, config=config, domain="mathematics").get("seal")
        telemetry.record("steward", surface=surface, op="budget", sealed=bool(b.get("seal")))
        return _ok(b)

    if method == "POST" and path == "/steward/cost-destroyed":
        if not isinstance(body, dict):
            return _err(400, "JSON object required")
        from .. import steward
        return _ok(steward.cost_destroyed(body.get("items") or []))

    if method == "POST" and path == "/steward/ask":
        # Free-text to Steward: the boundary, enforced — money-move/advice is declined + pointed back.
        if not isinstance(body, dict) or not str(body.get("text") or "").strip():
            return _err(400, "text required")
        from .. import steward
        g = steward.money_guardrail(str(body["text"]))
        return _ok(g if g else {"kind": "ok", **steward.guidance()})

    # Groups — pseudonymous shared-study groups (community: connect around what you study). NOT gated
    # (an opt-in connection surface, both faces); anonymity is the floor (handles, never PII); the
    # Coach/children are a SEPARATE, never-joined surface. Member content is attributed, not verified.
    if method == "POST" and path == "/groups":
        if not isinstance(body, dict) or not str(body.get("topic") or "").strip():
            return _err(400, "topic required")
        from .. import groups
        return _ok(groups.create_group(str(body["topic"]), title=str(body.get("title") or ""),
                                       description=str(body.get("description") or ""),
                                       creator_id=str(body.get("subject_id") or ""),
                                       handle=str(body.get("handle") or "")))
    if method == "GET" and path == "/groups":
        from .. import groups
        return _ok(groups.list_groups(query.get("q") or ""))
    if method == "GET" and path == "/group":
        from .. import groups
        g = groups.get_group((query.get("id") or "").strip())
        return _ok(g) if g is not None else _err(404, "group not found")
    if method == "POST" and path == "/group/join":
        if not isinstance(body, dict) or not str(body.get("id") or "").strip():
            return _err(400, "id required")
        from .. import groups
        g = groups.join_group(str(body["id"]), member_id=str(body.get("subject_id") or ""),
                              handle=str(body.get("handle") or ""))
        return _ok(g) if g is not None else _err(404, "group not found")
    if method == "POST" and path == "/group/contribute":
        if not isinstance(body, dict) or not str(body.get("id") or "").strip():
            return _err(400, "id required")
        from .. import groups
        r = groups.contribute(str(body["id"]), member_id=str(body.get("subject_id") or ""),
                              handle=str(body.get("handle") or ""), text=str(body.get("text") or ""),
                              kind=str(body.get("kind") or "note"), topics=body.get("topics") or [],
                              refs=body.get("refs") or [],
                              attestation=body.get("attestation"))
        return _ok(r) if r is not None else _err(404, "group not found")

    # The Fellowship Mesh — a network of believers who serve each other (offer / need / collaborate /
    # create). NOT a church, NOT a tithe (a framing so no one is scared off; we support the churches —
    # a church that serves here is just another node). Sovereign: the key on your drive is your node,
    # no account, no PII, no directory of persons. Posts are content-addressed (unaltered) + optionally
    # signed (authentic), hop-limited like a LoRa mesh. Personal data lives in data/mesh/ — never committed.
    if method == "GET" and path == "/mesh":
        from .. import mesh
        return _ok(mesh.guidance())
    if method == "POST" and path == "/mesh/node":
        if not isinstance(body, dict) or not str(body.get("public_key") or "").strip():
            return _err(400, "public_key required (the key on your drive is your identity)")
        from .. import mesh
        return _ok(mesh.register_node(str(body["public_key"]), callsign=str(body.get("callsign") or ""),
                                      node_type=str(body.get("type") or "believer"),
                                      confession=str(body.get("confession") or ""),
                                      confession_sig=body.get("confession_sig")))
    if method == "POST" and path == "/mesh/link":
        if not isinstance(body, dict) or not str(body.get("fp") or "").strip() \
           or not str(body.get("neighbor") or "").strip():
            return _err(400, "fp and neighbor (fingerprints) required")
        from .. import mesh
        return _ok(mesh.link(str(body["fp"]), str(body["neighbor"]), op=str(body.get("op") or "link"),
                             signature=body.get("signature"), nonce=body.get("nonce")))
    if method == "GET" and path == "/mesh/map":
        from .. import mesh
        try:
            hops = int(query.get("hops") or 2)
        except (TypeError, ValueError):
            hops = 2
        return _ok(mesh.map_around((query.get("fp") or "").strip(), hops=hops))
    if method == "POST" and path == "/mesh/post":
        if not isinstance(body, dict) or not str(body.get("fp") or "").strip() \
           or not str(body.get("text") or "").strip():
            return _err(400, "fp and text required")
        from .. import mesh
        try:
            ttl = int(body.get("ttl") or 2)
        except (TypeError, ValueError):
            ttl = 2
        # ONE way in over the wire: you signed the canonical body on your OWN machine (see
        # GET /mesh/signable) and send only the signature. The legacy `private_key` parameter is gone
        # — no client ever sent it, and a secret in a request body is a secret on the wire (§3).
        return _ok(mesh.post_message(str(body["fp"]), str(body["text"]), kind=str(body.get("kind") or "word"),
                                     refs=body.get("refs") or [], ttl=ttl,
                                     signature=body.get("signature"),
                                     nonce=body.get("nonce"),
                                     created_at=body.get("created_at")))
    if method == "GET" and path == "/mesh/signable":
        # The exact bytes to sign, so anyone — human or agent — can speak without sending a secret.
        from .. import mesh
        fp = (query.get("fp") or "").strip()
        text = query.get("text") or ""
        if not fp or not str(text).strip():
            return _err(400, "fp and text required")
        try:
            ttl = int(query.get("ttl") or 2)
        except (TypeError, ValueError):
            ttl = 2
        target = (query.get("target") or "").strip()
        if target:   # a door note to a specific believer, rather than a post to those around you
            return _ok(mesh.signable_door_note(fp, target, str(text),
                                               kind=str(query.get("kind") or "blessing")))
        return _ok(mesh.signable_message(fp, str(text), kind=str(query.get("kind") or "word"),
                                         ttl=ttl))
    if method == "GET" and path == "/mesh/inbox":
        from .. import mesh
        try:
            limit = int(query.get("limit") or 100)
        except (TypeError, ValueError):
            limit = 100
        return _ok(mesh.inbox((query.get("fp") or "").strip(), limit=limit,
                              at=query.get("at"), signature=query.get("sig")))
    if method == "POST" and path == "/mesh/tend":
        if not isinstance(body, dict) or not str(body.get("fp") or "").strip() \
           or not str(body.get("target") or "").strip():
            return _err(400, "fp (a Guide) and target (the node) required")
        from .. import mesh
        return _ok(mesh.tend(str(body["fp"]), str(body["target"]), str(body.get("role") or "member"),
                             signature=body.get("signature"), nonce=body.get("nonce")))
    if method == "POST" and path == "/mesh/invite":
        if not isinstance(body, dict) or not str(body.get("fp") or "").strip():
            return _err(400, "fp required")
        from .. import mesh
        try:
            _mu, _ttl = int(body.get("max_uses") or 0), int(body.get("ttl_days") or 30)
        except (TypeError, ValueError):
            return _err(400, "max_uses and ttl_days must be integers")   # not a 500 (red-team #6)
        return _ok(mesh.make_invite(str(body["fp"]), max_uses=_mu, ttl_days=_ttl))
    if method == "POST" and path == "/mesh/redeem":
        if not isinstance(body, dict) or not str(body.get("fp") or "").strip() \
           or not str(body.get("token") or "").strip():
            return _err(400, "fp and token required")
        from .. import mesh
        return _ok(mesh.redeem_invite(str(body["token"]), str(body["fp"])))
    if method == "POST" and path == "/mesh/door":
        if not isinstance(body, dict) or not str(body.get("fp") or "").strip() \
           or not str(body.get("target") or "").strip() or not str(body.get("text") or "").strip():
            return _err(400, "fp, target and text required")
        from .. import mesh
        return _ok(mesh.leave_on_door(str(body["fp"]), str(body["target"]), str(body["text"]),
                                      kind=str(body.get("kind") or "blessing"),
                                      signature=body.get("signature"),
                                      nonce=body.get("nonce"),
                                      created_at=body.get("created_at")))
    if method == "GET" and path == "/mesh/door":
        from .. import mesh
        try:
            limit = int(query.get("limit") or 100)
        except (TypeError, ValueError):
            limit = 100
        return _ok(mesh.read_door((query.get("fp") or "").strip(), limit=limit,
                                  at=query.get("at"), signature=query.get("sig")))

    # Formation — "make a wish for life"; the tool FINDS the fitting practice, then points off the
    # screen. Stateless (stores nothing about a person's life); found/attributed, never generated.
    if method == "GET" and path == "/formation":
        from .. import formation
        return _ok(formation.guidance())
    if method == "GET" and path == "/formation/kinds":
        from .. import formation
        return _ok(formation.kinds())
    if method == "GET" and path == "/formation/help":
        from .. import formation
        return _ok(formation.help((query.get("wish") or "").strip(), kind=(query.get("kind") or "become").strip()))

    # Web Push — a word on your door becomes a notification. Sovereign (RFC 8291/8292, our own crypto);
    # the network hop is OFF by default and isolated in push.send. No PII (a subscription, not a number).
    if method == "GET" and path == "/push/key":
        from .. import push
        return _ok({"key": push.public_key_b64(), "enabled": push.enabled()})
    if method == "POST" and path == "/push/subscribe":
        if not isinstance(body, dict) or not str(body.get("fp") or "").strip() \
           or not isinstance(body.get("subscription"), dict):
            return _err(400, "fp and subscription required")
        from .. import push
        return _ok(push.subscribe(str(body["fp"]), body["subscription"]))
    if method == "POST" and path == "/push/unsubscribe":
        if not isinstance(body, dict) or not str(body.get("fp") or "").strip():
            return _err(400, "fp required")
        from .. import push
        return _ok(push.unsubscribe(str(body["fp"]), endpoint=str(body.get("endpoint") or "")))

    # Coach — the Shepherd as a K-3 reading tutor. READ-ONLY teaching is the floor (NOT gated); it
    # finds + presents the operator's authored curriculum, never generates a lesson, never grades a child.
    if method == "POST" and path == "/coach/mastery":
        # Seal an HONEST INTEGER count of completed units — the moat's math applied to progress, never
        # to the person. Mirrors /steward/budget EXACTLY: hand the derivation-shaped result to
        # receipts.attach (it reads verdict+trail; re-runs NO verifier), so no derivation import here.
        if not isinstance(body, dict):
            return _err(400, "JSON object required")
        from .. import coach, receipts
        out = coach.mastery(body.get("completed") or [])
        m = coach.mastery_result(body.get("completed") or [])
        out["seal"] = receipts.attach(m["result"], config=config, domain="mathematics").get("seal")
        telemetry.record("coach", surface=surface, op="mastery", sealed=bool(out.get("seal")))
        return _ok(out)

    # Sovereign, portable identity — the person owns a keypair; we reference only the public key.
    # SECURITY (red-team P0, 2026-07-25): keys are BORN ON THE DEVICE. The server never mints and
    # returns a private key over the wire (it would transit the server + land in an agent's context).
    # Create yours client-side (the covenant client from four verses, or a local keygen); the server
    # only ever verifies PUBLIC keys.
    if method == "POST" and path == "/identity/create":
        telemetry.record("identity", surface=surface, op="create_refused_remote")
        return _err(400, "identity keys are created on your device — never by the server. Derive one "
                         "from your four covenant verses (the covenant client) or generate one "
                         "locally; the server only verifies public keys (/identity/verify).")

    if method == "POST" and path == "/identity/verify":
        if not isinstance(body, dict):
            return _err(400, "JSON object required")
        from .. import identity
        ok = identity.verify(str(body.get("public_key") or ""), body.get("message") or "",
                             str(body.get("sig") or ""))
        return _ok({"ok": bool(ok)})

    # PROFILE — your keeping, keyed by your fingerprint. Optional, sovereign, no account, no password.
    # The server creates NO keys (see /identity/create) and stores no secret: a human derives their key
    # from their verses on their own device, an agent holds one; both sign their own writes. The default
    # is anonymous — no key, no profile.
    if method == "GET" and path == "/profile":
        fp = (query.get("fp") or "").strip()
        if not fp:
            return _err(400, "fp required (your fingerprint, from your public key)")
        from .. import profile as _profile
        return _ok({"id": fp, "profile": _profile.get(fp)})

    if method == "GET" and path == "/profile/served":
        # SERVING — what has come back for you: your wants, met by the keeping, or still sought (honest).
        fp = (query.get("fp") or "").strip()
        if not fp:
            return _err(400, "fp required")
        from .. import profile as _profile
        from .. import serve as _serve
        wants = _profile.get(fp).get("wants") or []
        return _ok({"id": fp, **_serve.returns(wants)})

    if method == "GET" and path == "/profile/community":
        # COMMUNITY — the fellowship is GATED behind the narrow path (Matt: they must be a confessing
        # Christian to see other members). An OPEN read never reveals a member, so this returns only the
        # narrow-path invitation. To actually see a member's fellowship — your own, or another's once you
        # have confessed — POST a SIGNED request to /profile/community/view (the signature proves your key,
        # so the gate cannot be walked past by quoting a fingerprint).
        from .. import community as _community
        return _ok({"id": (query.get("fp") or "").strip(),
                    **_community.for_member((query.get("fp") or "").strip(), viewer_fp=None),
                    "view": "POST /profile/community/view (signed) to see a member's fellowship"})

    if method == "GET" and path == "/profile/path":
        # DISCIPLESHIP — a member's walked path with the coach, computed from their own progress (`done`).
        fp = (query.get("fp") or "").strip()
        if not fp:
            return _err(400, "fp required")
        from .. import disciple as _disciple
        return _ok({"id": fp, **_disciple.walk(fp)})

    if method == "POST" and path == "/profile/community/signable":
        # The exact bytes a viewer signs to see a member's fellowship (the narrow-path gate is applied after
        # the signature verifies). Computed here for correctness; a sovereign client may compute them itself.
        if not isinstance(body, dict) or not str(body.get("public_key") or "").strip():
            return _err(400, "public_key required")
        from .. import community as _community
        canon = _community.signable_view(str(body["public_key"]), str(body.get("member") or ""),
                                          str(body.get("nonce") or ""))
        return _ok({"signable": canon.decode("utf-8"),
                    "note": "sign these exact bytes with your private key, then POST /profile/community/view"})

    if method == "POST" and path == "/profile/community/view":
        # SIGNED fellowship view. The viewer proves their key; their fingerprint is derived from it, then the
        # narrow-path gate decides: your own in full, a confessor sees the member, anyone else is shown the
        # invitation (200 with the gate). A bad signature is refused — the gate cannot be walked past.
        if not isinstance(body, dict):
            return _err(400, "body required")
        from .. import community as _community
        r = _community.view(str(body.get("public_key") or ""), str(body.get("member") or ""),
                            str(body.get("nonce") or ""), str(body.get("signature") or ""))
        if r.get("ok") or r.get("gated"):
            return _ok(r)                            # served, or the narrow-path invitation — both 200
        return _err(403, r.get("error") or "cannot view the fellowship")

    if method == "POST" and path == "/profile/signable":
        # The exact bytes to sign with your private key — computed here for correctness; a sovereign
        # client may compute them itself. Nothing is stored, no key is seen.
        if not isinstance(body, dict) or not str(body.get("public_key") or "").strip():
            return _err(400, "public_key required")
        from .. import profile as _profile
        try:
            _ts = int(body.get("ts") or 0)
        except (TypeError, ValueError):
            _ts = 0
        canon = _profile.signable(str(body["public_key"]), body.get("patch") or {},
                                  str(body.get("nonce") or ""), op=str(body.get("op") or "put"), ts=_ts)
        return _ok({"signable": canon.decode("utf-8"),
                    "note": "sign these exact bytes with your private key, then POST /profile/save"})

    if method == "POST" and path == "/profile/save":
        # SIGNED write. The server verifies your signature against your public key, then saves — only
        # the key's owner can write, no password, replay refused.
        if not isinstance(body, dict):
            return _err(400, "JSON object required")
        from .. import profile as _profile
        try:
            _ts = int(body.get("ts") or 0)
        except (TypeError, ValueError):
            _ts = 0
        res = _profile.put(str(body.get("public_key") or ""), body.get("patch") or {},
                           str(body.get("nonce") or ""), str(body.get("signature") or ""), ts=_ts)
        if res.get("ok") and isinstance(body.get("patch"), dict) and body["patch"].get("wants"):
            # SERVING — a member's stated wants become the hive's work (deduped; the queue fills them).
            from .. import serve as _serve
            _serve.take([str(w) for w in body["patch"]["wants"] if isinstance(w, str)])
        telemetry.record("profile", surface=surface, op="save", saved=bool(res.get("ok")))
        return _ok(res) if res.get("ok") else _err(403, res.get("error") or "refused")

    if method == "POST" and path == "/profile/erase":
        # SIGNED erase — it is yours to take back.
        if not isinstance(body, dict):
            return _err(400, "JSON object required")
        from .. import profile as _profile
        try:
            _ts = int(body.get("ts") or 0)
        except (TypeError, ValueError):
            _ts = 0
        res = _profile.delete(str(body.get("public_key") or ""), str(body.get("nonce") or ""),
                              str(body.get("signature") or ""), ts=_ts)
        telemetry.record("profile", surface=surface, op="erase", saved=bool(res.get("ok")))
        return _ok(res) if res.get("ok") else _err(403, res.get("error") or "refused")

    # Badges — a re-checkable receipt pointing at N seals that still stand. NEVER a competency claim.
    if method == "POST" and path == "/badges":
        if not isinstance(body, dict):
            return _err(400, "JSON object required")
        seal_hashes = body.get("seal_hashes")
        if not isinstance(seal_hashes, list):
            return _err(400, "seal_hashes (list) required")
        from .. import badges
        # Issues UNSIGNED — "the evidence, not the signature, is the badge". Bind your identity
        # afterward by signing the returned content_hash locally and POSTing it to /attest.
        out = badges.issue_badge(seal_hashes, subject_id=body.get("subject_id"),
                                 title=str(body.get("title") or ""),
                                 )
        telemetry.record("badge", surface=surface, op="issue", checks=int(out.get("checks", 0)))
        return _ok(out)

    if method == "POST" and path == "/self-attest":
        # A person's OWN words — a DISTINCTLY TYPED record that can NEVER count as a sealed check.
        if not isinstance(body, dict):
            return _err(400, "JSON object required")
        from .. import badges
        return _ok(badges.self_attest(str(body.get("subject_id") or ""),
                                      str(body.get("statement") or ""),
                                      study=body.get("study")))

    # Shared study — a superposition stack: one card lives once, referenced; portable, optionally signed.
    if method == "POST" and path == "/study":
        if not isinstance(body, dict) or not str(body.get("key") or "").strip():
            return _err(400, "key required")
        from .. import badges
        return _ok(badges.study_create(str(body["key"]), body.get("cards") or []))

    if method == "POST" and path == "/study/export":
        if not isinstance(body, dict) or not str(body.get("key") or "").strip():
            return _err(400, "key required")
        from .. import badges
        # Returns the bundle and its content_hash; sign that hash locally and POST /attest to bind
        # your identity to it. No private key crosses the wire.
        return _ok(badges.study_export(str(body["key"])))

    if method == "POST" and path == "/study/import":
        if not isinstance(body, dict):
            return _err(400, "JSON object required")
        from .. import badges
        return _ok(badges.study_import(body.get("bundle") or body,
                                       study_key=body.get("key"),
                                       verify_signature=bool(body.get("verify_signature"))))

    # The six mounts are ENUMERATED, not pattern-matched, so the route-coverage auditor
    # (tests/test_routes.py reads these comparisons by AST) can prove each one is dispatched;
    # test_mcp_profiles pins this tuple to PROFILES so the two cannot drift apart.
    if method == "POST" and (path == "/mcp" or path in (
            "/mcp/core", "/mcp/library", "/mcp/sovereign",
            "/mcp/coach", "/mcp/witness", "/mcp/community")):
        # Remote MCP over HTTP — reuse the pure JSON-RPC handler, surface-gated. Stateless
        # request/response (initialize · tools/list · tools/call). Notifications get 202.
        # /mcp/<profile> mounts one plane of the catalog (task #123); the same resolution runs
        # in the streaming Handler, via the one shared helper below.
        from ..mcp import handle as _mcp_handle
        profile, refusal = resolve_mcp_profile(path)
        if refusal is not None:
            return refusal
        req = body if isinstance(body, dict) else {}
        telemetry.record("mcp", surface=surface, method=str(req.get("method") or ""),
                         profile=profile or "full")
        resp = _mcp_handle(req, config, profile=profile)
        return (200, resp) if resp is not None else (202, {})

    if method == "GET" and path == "/search":
        q = (query.get("q") or "").strip()
        if not q:
            return _err(400, "q required")
        limit, capped = bounded_limit(query.get("limit"), 20)
        # search_question strips a leading question FRAME to the subject before matching (the airlock,
        # applied to the query), merged with the raw so recall never drops — see corpus.query_subject.
        res = corpus.search_question(q, limit=limit)  # shared keeping (both surfaces)
        expansion = None
        if not res:
            # THE SAME SLOW LANE /ask HAS ALWAYS HAD. Proven live 2026-08-01: /search?q=Rigveda
            # returned 0 while two /ask calls found and carded three public-domain Rigveda sources.
            # Same question, same engine, two doors, two answers — and this was the deaf one.
            # A miss is a slower answer, not a dead end.
            from .. import expand as _expand
            expansion = _expand.expand(q, config, plane="human")
            if expansion.get("status") == "acquired":
                res = corpus.search_question(q, limit=limit)      # it is in the keeping now
        telemetry.record("search", surface=surface, query=q, count=len(res))
        out = {"query": q, "count": len(res), "results": [_card_brief(c) for c in res]}
        if capped:
            out["limit_capped"] = capped
        if expansion and expansion.get("status") != "acquired":
            # Never a bare zero: say WHY there is nothing, and whether it is coming.
            out["expanded"] = {k: v for k, v in expansion.items() if k != "documents"}
        elif expansion:
            out["expanded"] = {"status": "acquired", "message": expansion.get("message"),
                               "found": len(expansion.get("documents") or [])}
        return _ok(out)

    # THE THESAURUS door of the reference section — "the words that stand with it" (WordNet synonyms)
    # plus the broader IS-A terms. Offline lookup (data/thesaurus.db, built once by
    # tools/build_thesaurus.py); the same relation quietly sharpens /search recall (corpus.search_question
    # broadens a subject by its synonyms when the literal query under-fills). Empty, never an error, for
    # an unknown word or a node with no thesaurus loaded — a miss stays an honest miss.
    if method == "GET" and path == "/thesaurus":
        w = (query.get("q") or query.get("word") or "").strip()
        if not w:
            return _err(400, "q required")
        from .. import thesaurus as _th
        syn, broader_terms = _th.synonyms(w), _th.broader(w)
        return _ok({"word": w, "synonyms": syn, "broader": broader_terms,
                    "count": len(syn) + len(broader_terms),
                    "note": "WordNet synonyms + broader (IS-A) terms; empty if the word is unknown or "
                            "no thesaurus is loaded on this node"})

    # THE DICTIONARY door of the reference section — "what this English word MEANS": Webster's 1913
    # (public domain) plus our gathered supplement for terms it predates, each sense labeled with its
    # source. Offline lookup (data/dictionary_en.db, built once by tools/build_dictionary.py). The peer
    # of the thesaurus (synonyms) and word_study (original languages); it points to them rather than
    # duplicating. Empty, never an error, for an unknown word or a node with no dictionary loaded.
    if method == "GET" and path == "/dictionary":
        w = (query.get("q") or query.get("word") or "").strip()
        if not w:
            return _err(400, "q required")
        from .. import dictionary as _dict
        return _ok(_dict.define(w))

    # THE LOOKUP door — the found-value twin of /verify: return a value deterministically from the
    # engine's offline PD data (molar_mass {formula}, element {symbol|name|atomic_number},
    # convert {value,from,to}). Consolidated like verify; new kinds don't grow the surface.
    if method == "GET" and path == "/lookup":
        kind = (query.get("kind") or "").strip()
        if not kind:
            return _err(400, "kind required")
        params = {k: v for k, v in query.items() if k != "kind"}
        from .. import lookup as _lk
        return _ok(_lk.lookup(kind, params))

    # FIND_VERIFIER — the deterministic claim->domain resolver (no model): ranked domain candidates
    # to confirm then pass to /verify. The data twin of the find_verifier tool and the /ask resolver.
    if method == "GET" and path == "/find_verifier":
        q = (query.get("q") or query.get("query") or "").strip()
        if not q:
            return _err(400, "q required")
        from .. import domain_resolver as _dr
        return _ok(_dr.resolve_domain(q, surface=config.surface))

    # ── THE EXPERT FACES — callable life-domain servants (the Steward, Tutor, Social Worker, Theorist).
    # A face is a deterministic COMPOSER: it ARRANGES existing verifiers + shelves + discernment for a
    # life-domain and never generates. Additive — the ordinary front door (/ask) is untouched; a caller
    # consults a face explicitly. See docs/EXPERT_FACES.md.
    if method == "GET" and path == "/recombine":
        # The expressive half of the Cubo model: SPEAK from the live keeping by recombining found,
        # verbatim clauses over the frame — nothing generated; references resolved found-for-found.
        q = (query.get("q") or "").strip()
        if not q:
            return _err(400, "q required")
        subject = (query.get("lang") or "en").strip() or "en"
        from .. import recombine as _recombine
        return _ok(_recombine.answer(q, subject=subject))
    if method == "GET" and path == "/faces":
        from .. import faces as _faces
        reg = _faces.faces()
        return _ok({"faces": [{"id": fid, "name": f["name"], "scope": f["scope"],
                               "shelves": sorted(f["shelves"]), "verifiers": f["verifiers"],
                               "manner": f["manner"]} for fid, f in reg.items()],
                    "count": len(reg),
                    "note": "callable life-domain servants; each arranges existing verifiers + shelves + "
                            "discernment and never generates. POST /face {text[, face]} to consult one."})
    if method == "POST" and path == "/face":
        from .. import faces as _faces
        b = body if isinstance(body, dict) else {}
        text = str(b.get("text") or "").strip()
        if not text:
            return _err(400, "text required")
        # pull a named expert (id, full name, or bare name — resolved by the Conductor), else direct it
        face_in = (b.get("face") or "").strip()
        fid = _faces._resolve_expert(face_in) if face_in else _faces.route(text)
        if not fid:
            why = (f"no expert named {face_in!r} — see GET /faces for the roster" if face_in
                   else "no face fits this request — use the ordinary front door (POST /ask)")
            return _err(404, why, "NO_FACE")
        return _ok(_faces.compose(fid, text, config))
    if method == "POST" and path == "/gates":
        # THE FOUR GATES — a decision walked RED → FLOOR → BROTHERS → GOD, deterministically (four_gates.py): the
        # constraints and the kernel's witness rule, the faces for the facts, the Shepherd for the Word. No model.
        from .. import four_gates as _gates
        b = body if isinstance(body, dict) else {}
        action = str(b.get("action") or b.get("text") or "").strip()
        if not action:
            return _err(400, "action required")
        return _ok(_gates.run(action, config=config, witness=b.get("witness"), author=b.get("author")))

    # ── BYOM — bring your own model. An OPTIONAL, gated EXTERNAL worker: the user's OpenAI-compatible
    # model is called ONLY on the airlock-stripped skeleton, its output is verified (never trusted raw),
    # and the checked outcome is captured for review. DEFAULT OFF: the free public core is no-LLM
    # (project_cut_the_llm_already_free); enable on a sovereign node with CONCORDANCE_BYOM_ENABLED=1.
    if method == "POST" and path == "/byom":
        import os as _os
        if _os.environ.get("CONCORDANCE_BYOM_ENABLED", "").strip().lower() not in ("1", "true", "yes", "on"):
            return _err(501, "BYOM is off on this node — the free core is no-LLM. Enable on a sovereign "
                             "node with CONCORDANCE_BYOM_ENABLED=1; the model is yours, and you pay for it.",
                        "BYOM_DISABLED")
        from .. import byom as _byom
        b = body if isinstance(body, dict) else {}
        text = str(b.get("text") or "").strip()
        mc = b.get("model") if isinstance(b.get("model"), dict) else None
        if not text or not mc:
            return _err(400, "text and model {base_url, api_key, model} required")
        try:
            adapter = _byom.openai_adapter(mc)
        except ValueError as e:
            return _err(400, str(e), "BAD_MODEL")
        verifiers = b.get("verifiers") if isinstance(b.get("verifiers"), list) else []
        # You may already HAVE it — search the keeping first; reach for the model only on a MISS, then
        # KEEP the checked answer (public_review, source+quality-gated). "Wikipedia for AI, through our
        # structure": the model fills the gap ONCE; recall serves it after. `force` overrides the search.
        if not b.get("force"):
            hits = corpus.search(text, limit=3)
            if hits:
                return _ok({"status": "already_kept", "from": "the keeping",
                            "results": [{"id": c.get("id"), "title": c.get("title"),
                                         "snippet": (c.get("body", "") or "")[:200]} for c in hits[:3]],
                            "means": "the keeping already holds this — no model was called"})
        return _ok(_byom.ingest(text, adapter, verifiers=verifiers, config=config))

    # Library / keeping tools (ported from 1.0, additive — over the same shared corpus).
    if method == "GET" and path == "/cards/stats":
        return _ok(_cached_scan("stats", corpus.stats))
    # ── THE WORKSHOP — the operator's improvement queue (Matt, 2026-09-23: "an interface … to
    # begin working to improve it through the site … structure you as a call back"). Filing is
    # covenant-SIGNED and operator-authorized (workshop._verify); the drain (queue + status) is
    # gated by the keep operator decision, threaded in as `operator`. The steward records; it
    # never executes — see workshop.py.
    if path in ("/workshop", "/workshop/signable", "/workshop/status"):
        from .. import workshop as _wk
        if method == "POST" and path == "/workshop/signable":
            b = body if isinstance(body, dict) else {}
            return _ok(_wk.signable(b.get("author", ""), b.get("kind", ""), b.get("title", ""),
                                    b.get("body", ""), b.get("target", "")))
        if method == "POST" and path == "/workshop":
            b = body if isinstance(body, dict) else {}
            r = _wk.file(b.get("fields"), b.get("signature", ""))
            if r.get("ok"):
                return _ok(r)
            authz = "authorized operator" in r.get("error", "")
            return _err(403 if authz else 400, r.get("error", "could not file"),
                        "OPERATOR_ONLY" if authz else "BAD_REQUEST")
        if method == "GET" and path == "/workshop":
            if not operator:
                return _err(403, "the workshop queue is the operator's — sign in at the keep",
                            "OPERATOR_ONLY")
            state = (query.get("state") or "").strip() or None
            try:
                limit = int(query.get("limit", "200"))
            except (TypeError, ValueError):
                limit = 200
            return _ok(_wk.queue(state=state, limit=limit))
        if method == "POST" and path == "/workshop/status":
            if not operator:
                return _err(403, "only the operator drains the workshop", "OPERATOR_ONLY")
            b = body if isinstance(body, dict) else {}
            r = _wk.update(b.get("id", ""), state=(b.get("state") or None),
                           note=b.get("note", ""), by=(b.get("by") or "operator"))
            return _ok(r) if r.get("ok") else _err(400, r.get("error", "could not update"))
        return _err(405, "method not allowed")
    if method == "GET" and path == "/cards":
        try:
            limit = int(query.get("limit", "20"))
        except (TypeError, ValueError):
            limit = 20
        try:
            offset = int(query.get("offset", "0"))
        except (TypeError, ValueError):
            offset = 0
        _sh = query.get("shelf") or None
        _call = query.get("call") or None       # walk the Dewey call-number tree
        _facet = query.get("facet") or None      # filter by controlled facet (verse / person:david)
        return _ok(_cached_scan("browse:%s:%s:%s:%d:%d" % (_sh or "", _call or "", _facet or "", limit, offset),
                                lambda: corpus.browse(shelf=_sh, call=_call, facet=_facet, limit=limit, offset=offset)))
    if method == "GET" and path == "/card":
        cid = (query.get("id") or "").strip()
        if not cid:
            return _err(400, "id required")
        c = corpus.get_card(cid)
        if c is None:
            return _err(404, "card not found")
        # The same overlay and the same adjoining cards the HTML page shows — so an agent reading
        # JSON and a person reading the page are looking at one thing, and the graph is walkable
        # from either. Both are DERIVED on the way out; the stored card is untouched.
        from .. import present as _present
        _p = _present.derive(c)
        if _p.get("unchecked"):
            # THE SAME LIVE COUNT THE PAGE SHOWS. Fixed here on 2026-08-01 after the HTML surface
            # was corrected and this one was not — the page would report "checked by 2 readers"
            # while an agent fetching the identical card was told nobody had ever looked at it.
            # Correct in one place and absent where the other reader stands is this project's
            # oldest failure, and agents are about 35% of the traffic.
            _p = dict(_p, unchecked=_unchecked_live(str(c.get("id") or ""), _p["unchecked"]))
        return _ok(dict(c, presentation=_p,
                        neighbors=_present.neighbors(c, resolve=corpus.get_card, limit=8)))
    if method == "GET" and path == "/tortoise":
        # THE TORTOISE — the whole public-domain source behind a catalogue card, fetched on demand and
        # read through (never stored on the box; the box carries the catalogue, not the library). Same
        # allowlist as the ark's fetch: you can only read what is catalogued, into PD hosts only.
        cid = (query.get("id") or "").strip()
        if not cid:
            return _err(400, "id required")
        c = corpus.get_card(cid)
        if c is None:
            return _err(404, "card not found")
        from .. import tortoise as _tortoise
        return _ok(_tortoise.open_work(c))

    if method == "GET" and path == "/witness":
        # THE CLOUD OF WITNESSES' VOICE — public-domain witnesses' VERBATIM words that frame a question,
        # attributed (witness + work + ref + source). Proposes a way of seeing; the gate and the Word
        # dispose — never a verdict. Public (the commons — PD text), honest-empty where the cloud does not
        # reach. Optional `witness=` scopes to one voice. Nothing generated.
        q = (query.get("q") or "").strip()
        if not q:
            return _err(400, "q required")
        from .. import witness as _witness
        who = (query.get("witness") or "").strip() or None
        # F6 (agent/bot audit): this scans the witness cloud per call — cache per (q, witness) by the
        # same per-corpus-version key the sibling scans use, so a repeat is free and cannot be hammered.
        return _ok({"q": q, **_cached_scan("witness:%s:%s" % (q, who or ""),
                                           lambda: _witness.see(q, witness=who, k=3))})

    if method == "GET" and path == "/daily":
        _seed = query.get("seed") or None
        c = _cached_scan("daily:%s" % (_seed or ""), lambda: corpus.daily(_seed))
        if c is None:
            return _err(404, "the keeping is empty")
        # THE PSALM OF THE DAY (2026-10-03): the one thing the retired Lighthouse 1.0 daily-reading timer did
        # that 2.0 did not — ((day_of_year - 1) % 150) + 1, deterministic by date, the same calculation the 1.0
        # assembly page used. A reference to read, never a reading authored here.
        return _ok(dict(c, psalm_of_the_day=psalm_of_the_day()))

    if method == "GET" and path == "/card/connections":
        cid = (query.get("id") or "").strip()
        if not cid:
            return _err(400, "id required")
        r = _cached_scan("conn:%s" % cid, lambda: corpus.connections(cid))
        return _ok(r) if r is not None else _err(404, "card not found")

    # The map — the connection-graph over the keeping (found edges, each sealed). Public on
    # both surfaces (one shared library). scope=overview (default) | shelf | card | calltree.
    if method == "GET" and path == "/graph":
        from .. import graph as _graph
        scope = (query.get("scope") or "overview").strip()
        if scope == "overview":
            return _ok(_graph.overview())
        if scope == "shelf":
            sh = (query.get("shelf") or "").strip()
            if not sh:
                return _err(400, "shelf required")
            return _ok(_graph.shelf_graph(sh))
        if scope == "card":
            cid = (query.get("id") or "").strip()
            if not cid:
                return _err(400, "id required")
            r = _graph.neighborhood(cid)
            return _ok(r) if r is not None else _err(404, "card not found")
        if scope == "calltree":
            # walk the library's call-tree: section -> shelf -> drawer -> folder -> card
            return _ok(_graph.calltree(query.get("prefix") or ""))
        if scope == "formats":
            # the media plane — the keeping grouped by artifact format (maps, data, audio, film...)
            return _ok(_graph.formats())
        return _err(400, "unknown scope")
    if method == "GET" and path == "/floor":
        # the floor, made visible — the rooted design (both halves) + the two-tree grafts, so a
        # visitor SEES the coherence and is turned upward (Proverbs 9:10).
        from .. import floor as _floor
        # cached per corpus version like its sibling scan routes — payload() is a full-corpus scan
        # (public-card list + grafts), ~2s uncached and repeatable, so it rode the DoS-#1 caution.
        return _ok(_cached_scan("floor", _floor.payload))
    if method == "GET" and path == "/locate":
        _q = query.get("q") or ""
        return _ok(_cached_scan("locate:%s" % _q, lambda: corpus.locate(_q)))
    if method == "GET" and path == "/growth":
        # the standing steering report: corpus health + how much safe growth remains. Aggregate
        # only, read-only — the keeper reads it; the harvester (tools/grow.py) is operator-run.
        from .. import growth as _growth
        m = dict(_cached_scan("growth", lambda: _growth.measure(  # the heavy scan, cached per corpus version
            list(corpus.default_corpus().cards.values()))))
        m["recent"] = _growth.ledger_read(limit=8)                 # the light ledger tail stays fresh
        return _ok(m)

    if method == "GET" and path == "/library/health":
        # `gauges=1` adds the gauge panel: every invented ranking constant located on the
        # measured distribution, with vacuous/binding verdicts. Opt-in because the panel walks
        # the whole token index (~300k entries) — an operator's read, not a heartbeat's.
        h = dict(_cached_scan("health", corpus.health))
        if str(query.get("gauges") or "") in ("1", "true", "yes"):
            h["gauges"] = _cached_scan("gauges", corpus.gauges)
        return _ok(h)

    # Pronunciation guide (synthesized, honest floor) — a neutral phonetic helper, both surfaces.
    if method == "GET" and path == "/pronounce":
        from .. import pronounce
        text = (query.get("text") or query.get("word") or "").strip()
        if not text:
            return _err(400, "text required")
        return _ok(pronounce.guide(text))

    # The Deck — a conversation as a resumable, searchable, tamper-evident chain (threads).
    if method == "GET" and path == "/thread":
        _tid = (query.get("id") or query.get("thread_id") or "").strip()
        if _tid and _thread_is_private(_tid):
            return _err(403, "this conversation is bound to a key — it is not readable without it")
        from .. import threads as _threads
        tid = (query.get("id") or "").strip()
        if not tid:
            return _err(400, "id required")
        rec = _threads.get(tid)
        return _ok(rec) if rec is not None else _err(404, "thread not found")
    if method == "GET" and path in ("/threads", "/threads/search"):
        # PRIVACY: these used to list/search EVERY conversation on the box, with the person's
        # first message as the title — a stranger could enumerate ids and then read the whole
        # thread. Enumeration is now refused outright. Your own threads come back from
        # POST /bind, which requires the key on your drive.
        return _err(403, "listing conversations is not public — prove your key at POST /bind "
                         "to get your own threads")

    if method == "GET" and path == "/thread/verify":
        from .. import threads as _threads
        tid = (query.get("id") or "").strip()
        if not tid:
            return _err(400, "id required")
        ok, detail = _threads.verify_thread(tid)
        return _ok({"thread_id": tid, "ok": ok, "detail": detail})
    if method == "DELETE" and path == "/thread":
        # Right-to-be-forgotten: the client holds the id; anyone with it may forget the deck.
        from .. import threads as _threads
        return _ok({"deleted": _threads.delete((query.get("id") or "").strip())})

    # The Journal — a date-stack of the day's ideas/writings + the Deck's exchanges (superposition).
    if method == "GET" and path == "/journal":
        from .. import stacks
        return _ok(stacks.journal_day(query.get("date") or None))
    if method == "GET" and path == "/journal/dates":
        from .. import stacks
        return _ok({"dates": stacks.journal_dates()})

    if method == "GET" and path == "/steward":
        from .. import steward
        return _ok(steward.guidance())

    # Coach GETs — read-only teaching, NOT gated (teaching is the floor on both surfaces). ?subject=
    # selects the path (read / mcguffey / aesop / founding / pilgrims / es); default is the reading path.
    if method == "GET" and path == "/coach/subjects":
        from .. import coach
        return _ok(coach.subjects())
    if method == "GET" and path == "/coach/overview":
        from .. import coach
        return _ok(coach.overview(query.get("subject") or coach.DEFAULT_SUBJECT))
    if method == "GET" and path == "/coach/journey":
        # the one lifelong arc, for any age; ?done=id1,id2,... names where the learner is + next step.
        # Caller holds progress (no personal data). Starts youngest, stays with you, opens the keeping.
        from .. import coach
        done = [x for x in (query.get("done") or "").split(",") if x.strip()]
        return _ok(coach.journey(done))
    if method == "GET" and path == "/coach/unit":
        from .. import coach
        return _ok(coach.unit(query.get("id", ""), query.get("subject") or coach.DEFAULT_SUBJECT))
    if method == "GET" and path == "/coach/next":
        from .. import coach
        return _ok(coach.next_unit(query.get("after"), query.get("subject") or coach.DEFAULT_SUBJECT))
    if method == "GET" and path == "/coach/recommend":
        # Adaptive next: ?done=id1,id2,...&subject= (the caller holds progress — no personal data here).
        from .. import coach
        done = [x for x in (query.get("done") or "").split(",") if x.strip()]
        return _ok(coach.recommend(done, query.get("subject") or coach.DEFAULT_SUBJECT))
    if method == "GET" and path == "/coach/guidance":
        from .. import coach
        return _ok(coach.guidance())

    if method == "GET" and path == "/coach/text":
        # READ WITH THE COACH — the learner's CHOSEN work becomes the cube's decodable surface. Given
        # a card (a public-domain work) and a subject (a cube), find the real sentences in that work
        # the learner can read by the anchors — verbatim, found, cited. Fetches the text (the tortoise),
        # so read-bucket limited. The chosen text supplies the words; the cube is the frame.
        cid = (query.get("card") or query.get("id") or "").strip()
        if not cid:
            return _err(400, "card required")
        c = corpus.get_card(cid)
        if c is None:
            return _err(404, "card not found")
        from .. import readwith as _readwith
        subj = (query.get("subject") or "").strip() or _readwith.subjects_for_language(
            c.get("language") or (c.get("extra") or {}).get("language") or "")
        return _ok(_readwith.decodable(c, subj))

    # Identity GETs — capabilities + fingerprint derivation (public key only; no secret involved).
    if method == "GET" and path == "/identity/fingerprint":
        from .. import identity
        pk = (query.get("public_key") or "").strip()
        if not pk:
            return _err(400, "public_key required")
        return _ok({"id": identity.fingerprint(pk)})
    if method == "GET" and path == "/identity/describe":
        from .. import identity
        return _ok(identity.describe())

    # Badge verify (machine JSON) — re-checks a badge from the store; 404 when it does not stand.
    if method == "GET" and path == "/badges":
        h = (query.get("hash") or "").strip()
        if not h:
            return _err(400, "hash required")
        from .. import badges
        rec = badges.verify_badge(h)
        return _ok(rec) if rec.get("ok") else _err(404, "badge not found")

    # Study resolve (machine JSON) — the cards referenced by a study (they live once).
    if method == "GET" and path == "/study":
        key = (query.get("key") or "").strip()
        if not key:
            return _err(400, "key required")
        from .. import badges
        return _ok(badges.study_get(key))

    # Atlas / grid — the map, read-only.
    if method == "GET" and path == "/grid":
        from .. import grid
        ax = (query.get("axis") or "").strip()
        if ax:
            v = grid.axis_view(ax)
            return _ok(v) if v is not None else _err(404, "unknown axis")
        return _ok(grid.overview())
    if method == "GET" and path == "/grid/dimension":
        from .. import grid
        d = (query.get("d") or query.get("dimension") or "").strip()
        if not d:
            return _err(400, "d (dimension) required")
        return _ok({"dimension": d, "axes": grid.dimension_axes(d)})

    if method == "GET" and path == "/seal":
        h = (query.get("hash") or "").strip()
        if not h:
            return _err(400, "hash required")
        rec = cas.fetch_anywhere(h)   # the CAS object, or the card that carries it
        telemetry.record("seal_fetch", surface=surface, found=rec is not None)
        if rec is None:
            return _err(404, "seal not found")
        return _ok(rec)

    if method == "GET" and path == "/resolve":
        ref = (query.get("ref") or "").strip()
        if not ref:
            return _err(400, "ref required")
        from ..verifiers import scripture  # lazy: witness-only
        return _ok(scripture.resolve_ref(ref))

    if method == "GET" and path == "/passage":
        # Read a passage (verse / range / whole chapter) — the Bible reading primitive.
        ref = (query.get("ref") or "").strip()
        if not ref:
            return _err(400, "ref required")
        from ..verifiers import scripture  # lazy: witness-only
        # edition: the canon layers' edition for a book beyond the 66 (eng-web by default, engDRA on request)
        return _ok(scripture.read_passage(ref, (query.get("lang") or "").strip() or None,
                                          edition=(query.get("edition") or "").strip() or None))

    if method == "GET" and path == "/languages":
        # THE BIBLES THIS NODE HOLDS (2026-10-04, Lighthouse 1.0 integrated, not retired): one public-
        # domain translation per language, read from the data dir now. Five 1.0 languages are HELD at
        # the licence gate (see tools/migrate_bible.py) and are simply absent here.
        from ..verifiers import scripture  # lazy
        langs = scripture.languages()
        return _ok({"languages": langs, "count": len(langs),
                    "note": "GET /passage?ref=John 3:16&lang=es — every row is public domain; the WEB is 'en'."})

    if method == "GET" and path == "/word_study":
        s = (query.get("strongs") or "").strip()
        if not s:
            return _err(400, "strongs required")
        from ..verifiers import scripture  # lazy: witness-only
        return _ok(scripture.word_study(s))

    if method == "GET" and path == "/cross_refs":
        ref = (query.get("ref") or "").strip()
        if not ref:
            return _err(400, "ref required")
        from ..verifiers import scripture  # lazy: witness-only
        return _ok(scripture.cross_references(ref))

    if method == "GET" and path == "/word_occurrences":
        s = (query.get("strongs") or "").strip()
        if not s:
            return _err(400, "strongs required")
        from ..verifiers import scripture  # lazy: witness-only
        return _ok(scripture.word_occurrences(s))

    if method == "GET" and path == "/original":
        ref = (query.get("ref") or "").strip()
        if not ref:
            return _err(400, "ref required")
        from ..verifiers import scripture  # lazy: witness-only
        return _ok(scripture.original_words(ref))

    if method == "GET" and path == "/scripture_for":
        # A plain English WORD → its scripture home in the ORIGINAL tongue (the concordance's
        # "In the Word" register). Finds the word in the WEB text, returns a representative verse's
        # Hebrew/Greek words with Strong's. Conduit — it surfaces what is kept, never generates.
        from ..verifiers import scripture
        return _ok(scripture.for_word((query.get("word") or "").strip()))

    if method == "GET" and path == "/now":
        # The actual date and time, current at this call. An agent's own clock is months stale
        # (its training cutoff); a layer that stamps receipts with time must be able to TELL time.
        # Served no-store by the JSON layer; freshness is the entire point of this route.
        from .. import ops
        return _ok(ops.now((query.get("tz") or "").strip() or None))

    if method == "GET" and path == "/canon":
        # The canon as concentric layers — the 66 core + disputed books, framed, never merged.
        from .. import canon
        book = (query.get("book") or "").strip()
        return _ok(canon.canon_status(book) if book else canon.overview())

    if method == "GET" and path == "/commentary":
        # Public-domain, attributed commentary (Matthew Henry) — the father's own words, found.
        ref = (query.get("ref") or "").strip()
        if not ref:
            return _err(400, "ref required")
        from .. import commentary
        if (query.get("sources") or "").strip().lower() in ("1", "true", "yes"):
            # Which sources cover the reference: a separate answer, never a change to the default response.
            return _ok(commentary.sources_for(ref))
        return _ok(commentary.for_ref(ref, source=(query.get("source") or commentary.DEFAULT_SOURCE)))

    if method == "GET" and path == "/tsk":
        # Editorial cross-references (openbible.info, CC BY — expansion of the public-domain TSK).
        ref = (query.get("ref") or "").strip()
        if not ref:
            return _err(400, "ref required")
        try:
            limit = int(query.get("limit", "20"))
        except (TypeError, ValueError):
            limit = 20
        from .. import xrefs
        return _ok(xrefs.for_ref(ref, limit=limit))

    if method == "GET" and path == "/xrefs/books":
        # The book×book cross-reference MAP — the Word's own web of self-reference, aggregated from the
        # openbible/TSK links. No params: the whole 66×66 matrix (memoized). ?from=&to= (book numbers):
        # the actual verse links behind one cell (the drill-down). Found + cited; honest source_missing.
        from .. import xrefs
        fb, tb = query.get("from"), query.get("to")
        if fb and tb:
            try:
                limit = int(query.get("limit", "60"))
            except (TypeError, ValueError):
                limit = 60
            return _ok(xrefs.book_pair(fb, tb, limit=limit))
        return _ok(xrefs.book_matrix())

    if method == "GET" and path == "/character":
        # A Bible figure from Easton's (1897, PD) — summary + every verse that speaks of them.
        name = (query.get("name") or "").strip()
        if not name:
            return _err(400, "name required")
        from .. import characters
        rec = characters.get(name)
        return _ok(rec) if rec is not None else _err(404, "not found in Easton's")

    if method == "GET" and path == "/characters":
        from .. import characters
        try:
            limit = int(query.get("limit", "100"))
        except (TypeError, ValueError):
            limit = 100
        return _ok(characters.browse(letter=(query.get("letter") or None),
                                     search=(query.get("search") or None), limit=limit,
                                     category=(query.get("category") or None)))

    if method == "GET" and path == "/prophecy":
        # Two maps under one door, both attributed and NEVER "HOLDS" (a signpost to Christ, not a proof):
        # the cross-cultural SIGNPOSTS (prophecy.py) and the OT->NT FULFILLMENTS the New Testament itself
        # names (prophecy_fulfillments.py — verdict CONCORDANT, Scripture's own witness carried, not ours).
        from .. import prophecy
        from .. import prophecy_fulfillments as pf
        ref = (query.get("ref") or "").strip()
        if ref:                                      # stand on a verse/chapter, see what the NT takes up
            return _ok(pf.for_ref(ref))
        tid = (query.get("id") or "").strip()
        if tid.startswith("mp_"):                    # one OT->NT fulfillment, whole (both verses' text)
            rec = pf.get(tid)
            return _ok(rec) if rec is not None else _err(404, "fulfillment not found")
        if tid:                                      # one cross-cultural signpost trace
            rec = prophecy.get(tid)
            return _ok(rec) if rec is not None else _err(404, "trace not found")
        if (query.get("fulfillments") or "").strip():   # the whole OT->NT map, grouped by theme
            return _ok(pf.list_all())
        q = (query.get("q") or "").strip()
        return _ok(prophecy.search(q) if q else prophecy.list_traces())

    if method == "GET" and path == "/seeds":
        # Seeds of the Word — the Areopagus / logos spermatikos pass. Attributed, CONCORDANT/signpost,
        # NEVER HOLDS; the idol named and refused, the Source named — Jesus Christ (Acts 17; 1 John 4:1-3).
        from .. import seeds as seeds_mod
        sid = (query.get("id") or "").strip()
        if sid:
            rec = seeds_mod.get(sid)
            return _ok(rec) if rec is not None else _err(404, "seed not found")
        q = (query.get("q") or "").strip()
        if q:
            return _ok(seeds_mod.search(q))
        trad = (query.get("tradition") or "").strip()
        base = seeds_mod.list_seeds(trad)
        base["areopagus"] = seeds_mod.method()
        return _ok(base)

    if method == "GET" and path == "/almanac":
        # The Almanac — 1.0 claims RE-SEALED on the live 2.0 engine (verified-only). Secular,
        # freely surfaced: every entry carries a fresh live receipt, nothing archived-pending.
        from .. import almanac as almanac_mod
        aid = (query.get("id") or "").strip()
        if aid:
            rec = almanac_mod.get(aid)
            return _ok(rec) if rec is not None else _err(404, "almanac entry not found")
        q = (query.get("q") or "").strip()
        if q:
            return _ok(almanac_mod.search(q))
        cat = (query.get("category") or "").strip()
        return _ok(almanac_mod.list_entries(cat))

    if method == "GET" and path == "/codex":
        # The Codex — the project as a compiled, signed, cross-referenced manuscript.
        # Compiled not authored; witnessed cross-refs + the sealed spine; tier-graded.
        from .. import codex as codex_mod
        return _ok(codex_mod.overview())
    if method == "GET" and path == "/codex/scripture":
        from .. import codex as codex_mod
        b = (query.get("book") or "").strip()
        if b:
            rec = codex_mod.scripture_book(b)
            return _ok(rec) if rec is not None else _err(404, "book not in index")
        return _ok(codex_mod.scripture_summary())
    if method == "GET" and path == "/codex/themes":
        from .. import codex as codex_mod
        t = (query.get("theme") or "").strip()
        if t:
            rec = codex_mod.theme(t)
            return _ok(rec) if rec is not None else _err(404, "theme not found")
        return _ok(codex_mod.load_themes())
    if method == "GET" and path == "/codex/connections":
        from .. import codex as codex_mod
        return _ok(codex_mod.load_connections())
    if method == "GET" and path == "/codex/artifact":
        from .. import codex as codex_mod
        return _ok(codex_mod.load_artifact())
    if method == "GET" and path == "/codex/verify":
        from .. import codex as codex_mod
        return _ok(codex_mod.verify_artifact())

    if method == "GET" and path == "/works":
        # The Works — a technical volume of the one book: real worked demonstrations of the
        # depth of mathematics, science and engineering the tools reach, each run through the
        # engine and sealed. Proof, not assertion. Grows as demonstrations are added.
        from .. import compendium as works_mod
        return _ok({"overview": works_mod.overview(), "demonstrations": works_mod.demonstrations()})
    if method == "GET" and path == "/works/item":
        from .. import compendium as works_mod
        rec = works_mod.demonstration((query.get("id") or "").strip())
        return _ok(rec) if rec is not None else _err(404, "demonstration not found")
    if method == "GET" and path == "/works/artifact":
        from .. import compendium as works_mod
        return _ok(works_mod.artifact())
    if method == "GET" and path == "/works/verify":
        from .. import compendium as works_mod
        return _ok(works_mod.verify_artifact())

    if method == "GET" and path == "/decks":
        # The Hare: the curated card sets (decks) with live counts — the atlas renders these.
        from .. import decks as _decks
        return _ok({"decks": _decks.all_decks()})
    if method == "GET" and path == "/decks/predict":
        # "Name the position": which deck(s) does this query call for?
        from .. import decks as _decks
        return _ok({"query": query.get("q", ""), "predicted": _decks.predict(query.get("q", ""), k=3)})
    if method == "GET" and path == "/deck":
        # Search a deck first (fast), fall back to the whole keeping if it comes up short.
        from .. import decks as _decks
        try:
            lim = min(50, max(1, int(query.get("limit") or 12)))
        except (TypeError, ValueError):
            lim = 12
        return _ok(_decks.search(query.get("q", ""), (query.get("id") or "").strip() or None, lim))
    if method == "GET" and path == "/deck/open":
        # Deal the frontloaded hand: open a deck (esp. a need-deck) to the cards it holds, in order,
        # with NO query needed — the anticipated hand for a situation. 404 for an unknown deck id.
        from .. import decks as _decks
        try:
            lim = min(60, max(1, int(query.get("limit") or 15)))
        except (TypeError, ValueError):
            lim = 15
        opened = _decks.open_deck((query.get("id") or "").strip(), lim)
        return _ok(opened) if opened is not None else _err(404, "unknown deck")

    if method == "GET" and path == "/archetypes":
        # The characters of the Bible + their micropositions (the pastoral decks).
        from .. import archetypes as _arch
        return _ok({"archetypes": _arch.archetypes()})
    if method == "GET" and path == "/archetypes/match":
        # Name the position: which biblical moment does this person's need match? The fitting
        # Scripture references come back; the verse — not us — is the answer.
        from .. import archetypes as _arch
        return _ok({"need": query.get("need", ""), "matches": _arch.match(query.get("need", ""), k=3)})
    if method == "GET" and path == "/archetype":
        from .. import archetypes as _arch
        rec = _arch.get((query.get("id") or "").strip())
        return _ok(rec) if rec is not None else _err(404, "microposition not found")

    if method == "POST" and path == "/attest":
        # Phase 2 of binding an identity to a record: you signed its content_hash on your own
        # machine; we verify and record the witness. No private key is accepted here or anywhere.
        if not isinstance(body, dict) or not str(body.get("content_hash") or "").strip():
            return _err(400, "content_hash and attestation required")
        from .. import attest as _attest
        return _ok(_attest.bear_witness(str(body["content_hash"]), body.get("attestation") or {}))
    if method == "GET" and path == "/attest":
        from .. import attest as _attest
        h = (query.get("hash") or query.get("content_hash") or "").strip()
        if not h:
            return _err(400, "hash required")
        return _ok(_attest.witnesses(h))

    # PROFESSIONS OF FAITH — sealed and kept, witnessed by two or three (Deut 19:15), rooted at Polycarp.
    # Confession is with the mouth (Rom 10:9); the engine keeps it, it does not judge the heart (1 Sam 16:7).
    if method == "POST" and path == "/profess":
        if not isinstance(body, dict) or not str(body.get("public_key") or "").strip():
            return _err(400, "public_key and confession required")
        from .. import professions as _prof
        return _ok(_prof.seal(str(body.get("public_key") or ""), str(body.get("confession") or ""),
                              callsign=str(body.get("callsign") or ""),
                              discipled_by=(str(body["discipled_by"]) if body.get("discipled_by") else None),
                              confession_sig=(str(body["confession_sig"]) if body.get("confession_sig") else None)))
    if method == "POST" and path == "/profession/witness":
        # Bear witness to a sealed profession — sign its content_hash on your own machine, submit the
        # attestation only. The same two-or-three gate as /attest, but it refuses any record that is not
        # a profession, and returns the lineage it joins.
        if not isinstance(body, dict) or not str(body.get("content_hash") or "").strip():
            return _err(400, "content_hash and attestation required")
        from .. import professions as _prof
        return _ok(_prof.witness(str(body["content_hash"]), body.get("attestation") or {}))
    if method == "GET" and path == "/profession":
        from .. import professions as _prof
        h = (query.get("hash") or query.get("content_hash") or "").strip()
        if not h:
            # no hash -> name the lineage root (Polycarp, the initial trajectory), so the door is self-describing
            return _ok(_prof.profession(_prof.ensure_root()))
        return _ok(_prof.profession(h))

    if method == "GET" and path == "/consent/signable":
        # Step 1 of a consent grant: the human asks for the exact canonical bytes, signs them ON
        # THEIR DEVICE, and submits only the signature. The key never travels — the mesh's own
        # detached-signature pattern, applied before the bug can exist.
        from .. import consent as _consent
        scope = [s for s in (query.get("scope") or "").split(",") if s.strip()]
        try:
            ttl = int(query.get("ttl_s") or 86400)
        except (TypeError, ValueError):
            ttl = 86400
        r = _consent.signable_grant(query.get("grantor") or "", query.get("agent") or "",
                                    scope, ttl_s=ttl)
        return _ok(r) if r.get("ok") else _err(400, r.get("error") or "bad request")
    if method == "POST" and path == "/consent":
        # Step 2: verify the grantor's detached signature over those bytes; keep the grant.
        from .. import consent as _consent
        if not isinstance(body, dict):
            return _err(400, "fields and signature required")
        r = _consent.grant(body.get("fields") or {}, str(body.get("signature") or ""))
        return _ok(r) if r.get("ok") else _err(400, r.get("error") or "refused")
    if method == "GET" and path == "/consent":
        from .. import consent as _consent
        return _ok(_consent.check(query.get("agent") or "", query.get("verb") or "",
                                  query.get("grantor") or ""))
    if method == "POST" and path == "/consent/revoke":
        from .. import consent as _consent
        if not isinstance(body, dict):
            return _err(400, "agent, grant_id, grantor, signature required")
        r = _consent.revoke(str(body.get("agent") or ""), str(body.get("grant_id") or ""),
                            str(body.get("grantor") or ""), str(body.get("signature") or ""))
        return _ok(r) if r.get("ok") else _err(400, r.get("error") or "refused")

    if method == "POST" and path == "/connect/event":
        # The calendar pilot — the ONE on-behalf write, behind the consent lock. The event lands
        # in the calendar the USER named (their .ics or their CalDAV); nothing is stored here.
        from .. import connect_write as _cw
        if not isinstance(body, dict):
            return _err(400, "grantor, agent, summary, start_iso required")
        r = _cw.create_event(str(body.get("grantor") or ""), str(body.get("agent") or ""),
                             str(body.get("summary") or ""), str(body.get("start_iso") or ""),
                             end_iso=(body.get("end_iso") or None),
                             description=str(body.get("description") or ""))
        if r.get("ok"):
            return _ok(r)
        # A consent refusal is 403 with the teaching attached — not a silent 400.
        return (403, r) if r.get("refused") else _err(400, r.get("error") or "refused")

    # ── THE COMMONS · C1b — the member shelf over HTTP ──────────────────────────────────────
    # A shelf is a covenant key with signed cards on it. The gate is on AMPLIFICATION only:
    # a `shelf` drop is live the moment it is signed; a `commons` drop waits for a human.
    if method == "GET" and path == "/drop/signable":
        from .. import shelves as _sh
        r = _sh.signable_drop(query.get("member") or "", query.get("kind") or "note",
                              query.get("subject") or "", query.get("body") or "",
                              query.get("ring") or "shelf",
                              url=query.get("url") or "", quote=query.get("quote") or "",
                              attribution=query.get("attribution") or "")
        return _ok(r) if r.get("ok") else _err(400, r.get("error") or "bad request")
    if method == "POST" and path == "/drop":
        from .. import shelves as _sh
        if not isinstance(body, dict):
            return _err(400, "signed fields and signature required")
        r = _sh.drop(body.get("fields") if isinstance(body.get("fields"), dict) else None,
                     str(body.get("signature") or ""),
                     display_name=str(body.get("display_name") or ""))
        return _ok(r) if r.get("ok") else _err(400, r.get("error") or "refused")
    # C1b-place — a member POINTS the catalogue at content THEY host (Drive/Dropbox/a shared folder or
    # server). We keep the small high-value card; the heavy file stays on their storage, user to user.
    # Storage and tokens on their dime; we connect and dress. The commons ring is license-gated.
    if method == "GET" and path == "/place/signable":
        from .. import shelves as _sh
        r = _sh.signable_place(query.get("member") or "", query.get("title") or "",
                               query.get("curation") or "", query.get("url") or "",
                               storage=query.get("storage") or "url",
                               license=query.get("license") or "", ring=query.get("ring") or "commons")
        return _ok(r) if r.get("ok") else _err(400, r.get("error") or "bad request")
    if method == "POST" and path == "/place":
        from .. import shelves as _sh
        if not isinstance(body, dict):
            return _err(400, "signed fields and signature required")
        r = _sh.place(body.get("fields") if isinstance(body.get("fields"), dict) else None,
                      str(body.get("signature") or ""),
                      display_name=str(body.get("display_name") or ""),
                      abstract=str(body.get("abstract") or ""))
        return _ok(r) if r.get("ok") else _err(400, r.get("error") or "refused", r.get("code") or "BAD_REQUEST")
    if method == "GET" and path == "/shelf":
        # Access is decided by PROOF, never by a bare `viewer` param (which is public): an unproven
        # reader sees only the promoted commons; the member (a signature over the read challenge from
        # their own key) sees every ring; a proven MUTUAL mesh friend sees the `shelf` ring too.
        # Nothing records that they looked — known when you speak, unseen when you read.
        from .. import shelves as _sh
        member = query.get("member") or ""
        viewer = query.get("viewer") or ""

        def _friend(m: str, v: str) -> bool:
            from .. import identity as _id, mesh as _mesh
            return _mesh.are_linked(_id.fingerprint(m), _id.fingerprint(v))

        access = _sh.access_for(member, viewer, query.get("at"), query.get("sig"), friend_fn=_friend)
        r = _sh.shelf_of(member, viewer=(viewer or None), access=access)
        return _ok(r) if r.get("ok") else _err(404, r.get("error") or "no such shelf")
    if method == "GET" and path == "/commons":
        from .. import shelves as _sh
        try:
            lim = int(query.get("limit") or 40)
        except (TypeError, ValueError):
            lim = 40
        return _ok(_sh.commons(limit=lim))
    if method == "GET" and path == "/curate/queue":
        # Open on purpose: what waits on a steward is public, so the queue can be watched. Only
        # ACTING on it is gated.
        from .. import shelves as _sh
        return _ok(_sh.review_queue())
    if method == "GET" and path == "/curate/signable":
        # A member taking their OWN card down needs nobody's permission — only their own key.
        from .. import shelves as _sh
        r = _sh.signable_curate(query.get("card_id") or "", query.get("member") or "",
                                query.get("action") or "withdrawn")
        return _ok(r) if r.get("ok") else _err(400, r.get("error") or "bad request")
    if method == "POST" and path == "/curate":
        # Authorization lives in shelves.curate, not here, so the MCP door cannot bypass it: a
        # steward token to promote or refuse, or the member's own signature to withdraw. A typed
        # name is not authority. 403 for "not you", 400 for a malformed act.
        from .. import shelves as _sh
        if not isinstance(body, dict):
            return _err(400, "card_id, action, steward, reason required")
        r = _sh.curate(str(body.get("card_id") or ""), str(body.get("action") or ""),
                       str(body.get("steward") or ""), str(body.get("reason") or ""),
                       token=str(body.get("token") or ""),
                       fields=body.get("fields") if isinstance(body.get("fields"), dict) else None,
                       signature=str(body.get("signature") or ""))
        if r.get("ok"):
            return _ok(r)
        return _err(403 if "not authorized" in (r.get("error") or "") else 400,
                    r.get("error") or "refused")

    if method == "GET" and path == "/moderation/signable":
        # Step 1 of a report or a block: the exact canonical bytes to sign ON THE DEVICE. Three
        # witnesses means three KEYS (Deut 19:15) — never three invented names.
        from .. import moderation as _mod
        return _ok(_mod.signable((query.get("action") or "").strip(),
                                 query.get("target_id") or "", query.get("actor") or "",
                                 extra=query.get("extra") or ""))
    if method == "POST" and path == "/want":
        # THE WANT LIST — the library grows by its misses. Explicit human asks only; the queue is
        # the hive's return-point, and wants.py enforces the covenant by shape, not judgement.
        from .. import wants as _wants
        if not isinstance(body, dict):
            return _err(400, "query (kind=missing) or card_id (kind=expand) required")
        # The HTTP door is the HUMAN plane (the button, the flag). Agents come through MCP,
        # which opens on the agent plane — held separate until the next human seconds it.
        r = _wants.open_want(query=str(body.get("query") or ""),
                             kind=str(body.get("kind") or "missing"),
                             card_id=str(body.get("card_id") or ""),
                             note=str(body.get("note") or ""), plane="human")
        return (_ok(r) if r.get("ok") else _err(400, r.get("error", "could not record the want")))

    if method == "GET" and path == "/wants":
        # The desiderata list, posted at the desk — a library is honest about its gaps.
        from .. import wants as _wants
        return _ok(_wants.listing(state=(query.get("state") or None),
                                  plane=(query.get("plane") or None)))

    if path == "/unchecked/answer" and method in ("GET", "POST"):
        # THE DOOR THE ASK POINTS AT. `present.derive` puts these links on every engine-written
        # card, so if this route did not exist the guarantee would be a 404 — worse than saying
        # nothing, because it looks like an invitation and is a dead end.
        #
        # GET is accepted deliberately: the link in the card must work for a reader with no
        # scripts, no account and no key, which is most of the people this is for. Nothing here is
        # destructive — an answer is an append to a log, and a single verdict cannot erase a card.
        from .. import unchecked as _unchecked
        src = body if (method == "POST" and isinstance(body, dict)) else query
        r = _unchecked.answer(str(src.get("card") or src.get("card_id") or ""),
                              str(src.get("verdict") or ""),
                              by=str(src.get("by") or ""), note=str(src.get("note") or ""),
                              attestation=(src.get("attestation")
                                           if isinstance(src.get("attestation"), dict) else None))
        return _ok(r) if r.get("ok") else _err(400, r.get("reason", "could not record the answer"))

    if method == "GET" and path == "/unchecked":
        # What the engine has written that no one has looked at yet. A library that publishes its
        # own unchecked list is harder to fool than one that waits to be audited.
        from .. import unchecked as _unchecked
        try:
            _lim = int(query.get("limit") or 100)
        except (TypeError, ValueError):
            _lim = 100                               # bad limit -> the default, never a 500 (red-team #6)
        return _ok(_unchecked.standing(limit=_lim))

    if method == "POST" and path == "/report":
        # The moderation floor: anyone may report; nobody's report is a verdict. One report is a
        # claim; three distinct SIGNING reporters hold the item for a HUMAN steward (Deut 19:15).
        from .. import moderation as _mod
        if not isinstance(body, dict):
            return _err(400, "kind, target_id, reason, signed fields + signature required")
        r = _mod.report(str(body.get("kind") or ""), str(body.get("target_id") or ""),
                        str(body.get("reason") or ""),
                        note=str(body.get("note") or ""),
                        fields=body.get("fields") if isinstance(body.get("fields"), dict) else None,
                        signature=str(body.get("signature") or ""))
        return _ok(r) if r.get("ok") else _err(400, r.get("error") or "refused")
    if method == "POST" and path == "/contact":
        # A public "reach the keeper" form. Messages go straight to the KEEP (the operator window) —
        # persisted to a durable inbox and shown newest-first at the top of the dashboard. No email,
        # no address on the page. Honeypot + the rate limiter above guard it.
        from . import contact as _contact
        r = _contact.submit(body)
        return _ok(r) if r.get("ok") else _err(400, r.get("error") or "could not send")
    if method == "POST" and path == "/block":
        # Viewer-side and sovereign: filters what YOU see. A boundary, not a verdict — and only
        # the viewer's own signature may raise or lift it (nobody edits another person's eyes).
        from .. import moderation as _mod
        if not isinstance(body, dict):
            return _err(400, "handle, signed fields + signature required")
        fn = _mod.unblock if body.get("off") else _mod.block
        r = fn(blocked_handle=str(body.get("handle") or ""),
               fields=body.get("fields") if isinstance(body.get("fields"), dict) else None,
               signature=str(body.get("signature") or ""))
        return _ok(r) if r.get("ok") else _err(400, r.get("error") or "refused")

    if method == "GET" and path == "/activity.json":
        # UNDER THE HOOD (Matt, 2026-08-05): .com is the working surface; .org is the WITNESS,
        # so .org is where "what we are doing" belongs — a live feed of the work. Every seal is
        # ALREADY public at /s/<hash>, so a stream of recent seals leaks nothing new. Whitelist
        # the fields explicitly — hash/short/domain/verdict/kind/when — and NEVER dump a record
        # (no bodies, no claim text, no operator data; helm.json stays gated). Both surfaces:
        # the record of the work is not witness-only content.
        from .. import cas as _cas, capabilities as _caps
        import os as _os, time as _time
        base = _cas._cas_dir()
        rows = []
        try:
            files = []
            if base.exists():
                for pd in base.iterdir():
                    if pd.is_dir() and len(pd.name) == 2:
                        for f in pd.glob("*.json"):
                            try:
                                files.append((f.stat().st_mtime, pd.name + f.stem, f))
                            except OSError:
                                pass
            files.sort(key=lambda x: x[0], reverse=True)
            for mtime, h, f in files[:30]:
                rec = _cas.fetch(h) or {}
                gr = (rec.get("gate_results") or [{}])
                g0 = gr[0] if gr else {}
                verdict = (rec.get("verdict") or rec.get("overall")
                           or g0.get("verdict") or g0.get("status") or "sealed")
                domain = (rec.get("domain") or g0.get("domain") or rec.get("kind") or "")
                rows.append({"hash": h, "short": h[:16],
                             "verdict": str(verdict)[:24], "domain": str(domain)[:40],
                             "kind": str(rec.get("kind") or "seal")[:40],
                             "when": int(mtime)})
        except Exception:  # noqa: BLE001 — the feed must never 500 the surface
            rows = []
        totals = {}
        try:
            sub = _caps._substrate()
            totals = {"cards": (sub.get("cards") or {}).get("count"),
                      "seals": (sub.get("seals") or {}).get("count") or _cas.stats().get("count"),
                      "domains": (sub.get("domains") or {}).get("count")}
        except Exception:  # noqa: BLE001
            try:
                totals = {"seals": _cas.stats().get("count")}
            except Exception:  # noqa: BLE001
                totals = {}
        # freshness lives in the client's cache-busting URL (a browser won't honour no-store on
        # its own — the stale-read lesson); dispatch()'s Response is (status, payload) only.
        return _ok({"surface": surface, "recent": rows, "totals": totals,
                    "note": "Every seal here is already public at /s/<hash>; this is the work, "
                            "in the open. Counts and verdicts only — nothing personal is shown."})

    if method == "GET" and path == "/build.json":
        # DEPLOYMENT PROVENANCE (red team 2026-08-06, R-14/R-06): tie the SERVED contract to a hash
        # a reviewer can compare against the repository, so "is this finding fixed in production or
        # only in source?" is answerable without trusting us. Everything here is derived live from
        # the running code; it leaks nothing — profile NAMES + tool counts, protocol revisions, and
        # a catalog hash. No bodies, no keys, no personal data, no per-tool internals.
        import hashlib as _hl
        try:
            from ..mcp import server as _srv
            catalog = sorted(f"{t}:{eff}" for p in _srv.PROFILES.values()
                             for t, eff in p["tools"].items())
            cat_hash = _hl.sha256("\n".join(catalog).encode("utf-8")).hexdigest()
            profiles = {n: {"version": p.get("version"), "tools": len(p["tools"])}
                        for n, p in _srv.PROFILES.items()}
            protocol = {"supported": list(_srv.SUPPORTED_PROTOCOL_VERSIONS),
                        "default": _srv.negotiate_protocol_version(None)}
        except Exception as e:  # noqa: BLE001 — provenance must never 500 the surface
            return _ok({"surface": surface, "unavailable": str(e)[:120]})
        try:
            from importlib.metadata import version as _ver
            pkg = _ver("concordance")
        except Exception:  # noqa: BLE001
            pkg = None
        return _ok({
            "surface": surface,
            "package_version": pkg,
            "protocol": protocol,
            "profiles": profiles,
            "tool_catalog_hash": cat_hash,
            "note": ("Derived live from the running code. Compare tool_catalog_hash against the "
                     "repository to confirm which catalog is deployed. Profile names and counts "
                     "only — no bodies, keys, or personal data."),
        })

    if method == "GET" and path == "/capabilities":
        # The live capability statement — every public number computed now, with its definition
        # attached. UNGATED on both surfaces by design: what this engine can and cannot do is not
        # witness content, and a reader who cannot check our claims cannot trust them.
        from .. import capabilities as _caps
        from .. import doors as _doors
        from ..verifiers import scripture as _scr
        return _ok(dict(_caps.statement(surface), doors=_doors.doors(), welcome=_doors.welcome(surface),
                        bible_languages=[x["lang"] for x in _scr.languages()]))

    if method == "GET" and path == "/systems":
        # THE SYSTEMS HANDICAP — operational health of every subsystem as one number each (a golf
        # handicap: low is strong) and one for the course. Computed live from real signals (tests on
        # disk, SOP presence, module resolution, the issue register) so it recomputes itself as the
        # foundation is laid. UNGATED: knowing what is out is not witness content. Feeds site/systems.html.
        from .. import systems as _systems
        return _ok(_systems.report())

    if method == "GET" and path == "/components":
        # THE COMPONENTS — the engine as a vacuum-tube computer (docs/COMPONENTS.md): every part by
        # primitive, on the one authority chain (Main→Steward→Conductor→Reflex→Scribe→witness), with
        # layer, earned evidence status, and the regulators' live readings. UNGATED like /systems —
        # knowing the machine's parts is not witness content. Feeds The Helm.
        from .. import components as _components
        return _ok(_components.report())

    if method == "GET" and path == "/kernel":
        # THE GATE KERNEL — the law, published where agents READ it. The five moves, the eight-rule
        # agent covenant, the six KINDS, the authority lattice, and the nine-field record. UNGATED:
        # the rules an agent must keep are not witness content, and a reader who cannot see the law
        # cannot be held to it. Agents: check a proposed state-change at POST /kernel/gate first.
        from .. import kernel as _kernel
        return _ok(_kernel.doctrine())

    if method == "POST" and path == "/kernel/gate":
        # Route ONE proposed state-change through the kernel and return the verdict + the nine-field
        # record — so an agent can discern before it writes (the covenant: stop when the evidence is
        # incomplete). Pure: this DECIDES and records; it never persists, and it never replaces the
        # caller's own signature / consent checks on the actual write.
        from .. import kernel as _kernel
        if not isinstance(body, dict):
            return _err(400, "a JSON object is required: {artifact, authority_in, evidence, witness, author, ...}")
        art = body.get("artifact")
        if not isinstance(art, dict):
            return _err(400, "artifact must be an object (the thing entering or changing state)")
        asum = body.get("assumptions")
        rec = _kernel.gate(
            art,
            entered_as=str(body.get("entered_as") or ""),
            authority_in=str(body.get("authority_in") or "quarantined"),
            kind_hint=str(body.get("kind_hint") or ""),
            evidence=body.get("evidence"),
            witness=body.get("witness"),
            author=body.get("author"),
            contradicts=bool(body.get("contradicts")),
            error=body.get("error"),
            assumptions=tuple(str(x) for x in asum) if isinstance(asum, list) else (),
            wait_satisfied=bool(body.get("wait_satisfied", True)),
            in_kind_checked=bool(body.get("in_kind_checked", False)),
            content=str(body.get("content") or ""),
        )
        return _ok({"record": rec.to_dict(), "generated": False})

    if method == "GET" and path == "/playbook":
        # THE PLAYBOOK — "Canon commands, Playbook remembers." The Body's testimony of faithful
        # obedience: read-only here (list, or one entry by ?id=). Confirmed testimony is affirmed BY
        # THE BODY — it is NOT Scripture and binds no conscience; the payload says so on every view.
        from .. import playbook as _pb
        eid = (query.get("id") or "").strip()
        if eid:
            got = _pb.get(eid)
            return _ok(got["entry"]) if got.get("ok") else _err(404, "no such entry")
        return _ok(_pb.list_entries(status=query.get("status") or "",
                                    author=query.get("author") or "",
                                    limit=int(query["limit"]) if str(query.get("limit") or "").isdigit() else 50))

    if method == "POST" and path == "/playbook/signable":
        # Step 1: the exact bytes to sign ON THE DEVICE for a create/witness/outcome/prune. The key
        # never travels; the server mints the nonce + clock so stored and signed bytes cannot drift.
        from .. import playbook as _pb
        b = body if isinstance(body, dict) else {}
        op = str(b.get("op") or "entry").strip()
        if op == "entry":
            r = _pb.signable_entry(str(b.get("author") or ""), str(b.get("confession") or ""),
                                   b.get("anchors") if isinstance(b.get("anchors"), list) else [],
                                   str(b.get("action") or ""), str(b.get("situation") or ""),
                                   str(b.get("body") or ""),
                                   int(b["wait_seconds"]) if str(b.get("wait_seconds") or "").isdigit() else _pb.DEFAULT_WAIT_S)
        elif op == "witness":
            r = _pb.signable_witness(str(b.get("witness") or ""), str(b.get("entry_id") or ""),
                                     bool(b.get("affirms", True)), str(b.get("note") or ""))
        elif op == "outcome":
            r = _pb.signable_outcome(str(b.get("by") or ""), str(b.get("entry_id") or ""),
                                     str(b.get("outcome") or ""), str(b.get("note") or ""))
        elif op == "prune":
            r = _pb.signable_prune(str(b.get("by") or ""), str(b.get("entry_id") or ""),
                                   str(b.get("reason") or ""))
        else:
            return _err(400, "op must be entry | witness | outcome | prune")
        return _ok(r) if r.get("ok") else _err(400, r.get("error") or "refused")

    if method == "POST" and path == "/playbook/submit":
        # Step 2: verify the detached signature over those exact bytes and enter the testimony / event.
        from .. import playbook as _pb
        b = body if isinstance(body, dict) else {}
        op = str(b.get("op") or "entry").strip()
        fields = b.get("fields") if isinstance(b.get("fields"), dict) else None
        sig = str(b.get("signature") or "")
        if op == "entry":
            r = _pb.record(fields, sig, str(b.get("display_name") or ""))
        elif op == "witness":
            r = _pb.add_witness(fields, sig)
        elif op == "outcome":
            r = _pb.add_outcome(fields, sig)
        elif op == "prune":
            r = _pb.prune(fields, sig)
        else:
            return _err(400, "op must be entry | witness | outcome | prune")
        return _ok(r) if r.get("ok") else _err(400, r.get("error") or "refused")

    if method == "GET" and path == "/plow":
        # THE PLOW — a personal formation companion. STATELESS: the walk lives on the person's own
        # device; this returns a fresh field + the pattern. It works the field, never judges the
        # farmer, and keeps nothing. Ungated: the pattern is not witness content.
        from .. import plow as _plow
        return _ok({"blank": _plow.blank(), "phases": list(_plow.PHASES), "tiers": list(_plow.TIERS),
                    "signals": {"burden": list(_plow.SIGNALS_BURDEN), "fruit": list(_plow.SIGNALS_FRUIT),
                                "triad": list(_plow.TRIAD)}, "scale": _plow._SCALE, "generated": False,
                    "note": "The Plow works the field; it does not judge the farmer. Your walk lives "
                            "on your device — nothing here is stored on the server."})

    if method == "POST" and path == "/plow":
        # The one transition: the client sends its OWN state + today's signals; the engine returns the
        # next state + ONE next step. Pure and stateless — it stores nothing, records no one.
        from .. import plow as _plow
        b = body if isinstance(body, dict) else {}
        sig = b.get("signals") if isinstance(b.get("signals"), dict) else {}
        st = b.get("state") if isinstance(b.get("state"), dict) else None
        return _ok(_plow.step(st, sig))

    if method == "GET" and path == "/harmony":
        # Harmony of the Gospels — one event, every gospel that witnesses it, side by side.
        # Witness content: the same gate as /teachings, /prophecy, /commentary.
        from .. import harmony as harmony_mod
        eid = (query.get("id") or "").strip()
        if eid:
            rec = harmony_mod.get(eid)
            return _ok(rec) if rec is not None else _err(404, "event not found")
        return _ok(harmony_mod.periods())

    if method == "GET" and path == "/timeline":
        # Timeline — Old Testament, New Testament (Acts onward), and Church History, one spine.
        # Witness content: the same gate as /harmony, /teachings, /prophecy, /commentary.
        from .. import timeline as timeline_mod
        eid = (query.get("id") or "").strip()
        if eid:
            rec = timeline_mod.get(eid)
            return _ok(rec) if rec is not None else _err(404, "event not found")
        return _ok(timeline_mod.eras())

    if method == "GET" and path == "/backmatter":
        # Back-matter reference tables — weights & measures, names of God, parables, miracles,
        # book introductions, topical index. Disputes carried, refs verified, Strong's linked.
        # Witness content: the same gate as /harmony and /timeline.
        from .. import backmatter as backmatter_mod
        key = (query.get("table") or "").strip()
        if key:
            rec = backmatter_mod.get_table(key)
            return _ok(rec) if rec is not None else _err(404, "table not found")
        return _ok(backmatter_mod.tables())

    if method == "GET" and path == "/places":
        # The Atlas — real biblical place coordinates, honest uncertainty. Located places carry
        # coordinates; disputed sites name their candidates; unlocatable places stay blanks.
        # Witness content: the same gate as /harmony, /timeline, /backmatter.
        from .. import bible_places as places_mod
        nm = (query.get("name") or "").strip()
        if nm:
            rec = places_mod.get(nm)
            return _ok(rec) if rec is not None else _err(404, "place not found")
        return _ok(places_mod.places())

    if method == "GET" and path == "/narratives":
        # The storyboards — the common narratives charted in the Bible; components (movements)
        # isolate and recombine. Reference points, never identities. Witness content.
        from .. import narratives as narr_mod
        nid = (query.get("id") or "").strip()
        mv = (query.get("movement") or "").strip()
        if nid:
            rec = narr_mod.get(nid)
            return _ok(rec) if rec is not None else _err(404, "storyboard not found")
        if mv:
            rec = narr_mod.by_movement(mv)
            return _ok(rec) if rec is not None else _err(404, "movement not found")
        return _ok(narr_mod.storyboards())

    if method == "GET" and path == "/study_find":
        # The quick-find index — one lookup across the whole reference section (archetypes,
        # storyboards, tables, atlas, harmony, timeline, encyclopedia). Witness content.
        from .. import study_index as si_mod
        return _ok(si_mod.find(query.get("q") or "", limit=40))

    if method == "GET" and path == "/teachings":
        # Phase 3 — the teaching-review workspace (Words in Red). Witness content: the engine
        # assembles the frozen Greek anchor + existing sites; the operator records the reading.
        from .. import teachings as teachings_mod
        tid = (query.get("id") or "").strip()
        if tid:
            rec = teachings_mod.get(tid)
            return _ok(rec) if rec is not None else _err(404, "teaching not found")
        return _ok(teachings_mod.queue())

    return 404, not_found(path)


# ── Route registry — ONE declaration per route ───────────────────────────
# Each entry carries a route's methods + metadata: api = a JSON/API GET that must be served
# even when the static site is mounted (else it would fall through to the site handler);
# rl = rate-limited; serve = handled in the serve() Handler rather than dispatch() (e.g. the
# streamed /speak, the site-or-json /card.html). The two sets the server actually consults
# (_API_GET_PATHS, RATELIMITED) are DERIVED below, so a route's metadata lives in exactly one
# place. tests/test_routes.py locks the derivation to the historical values AND asserts every
# path dispatch() handles is registered here — so the two can never silently drift apart.
def resolve_mcp_profile(path: str):
    """(profile_or_None, refusal_or_None) for an /mcp* path — ONE resolution for both doors.

    The streaming Handler and dispatch() must agree about which planes exist and whether the
    community plane is enabled, or a client would get different boundaries depending on which
    code path served it. Community is a deployment decision (assessment F-13): publish-class
    tools need governance with a named owner before a host serves them, so the door is closed
    unless CONCORDANCE_COMMUNITY_MCP=1 — and the refusal says so, a sign rather than a void.
    """
    import os
    if not path.startswith("/mcp/"):
        return None, None
    from ..mcp.server import PROFILES
    profile = path[len("/mcp/"):]
    if profile not in PROFILES:
        return None, (404, {"error": f"unknown MCP profile '{profile}'",
                            "profiles": sorted(PROFILES)})
    if profile == "community" and os.environ.get("CONCORDANCE_COMMUNITY_MCP", "").strip() != "1":
        return None, (403, {
            "error": "the community profile is not enabled on this host",
            "why": ("publish-class tools (groups, mesh, commons, moderation) require a "
                    "deployment decision with governance attached; set "
                    "CONCORDANCE_COMMUNITY_MCP=1 to serve this plane"),
            "available": sorted(p for p in PROFILES if p != "community")})
    return profile, None


ROUTES = [
    {"path": "/", "methods": ("GET",)},
    {"path": "/health", "methods": ("GET",), "api": True},
    {"path": "/speak/health", "methods": ("GET",), "api": True},
    {"path": "/tv/lineup", "methods": ("GET",), "api": True},
    {"path": "/tv/automaton", "methods": ("GET",), "api": True, "rl": "read"},   # a witness testifies in his own PD words — scans the witness cloud, so read-bucket limited like /witness
    {"path": "/health/memory", "methods": ("GET",), "api": True},
    {"path": "/now", "methods": ("GET",), "api": True},
    {"path": "/identity", "methods": ("GET",), "api": True},
    # THE SEAL LEDGER as a public number (2026-10-03, moat lever 1): minted, re-verified, when
    {"path": "/seals", "methods": ("GET",), "api": True, "rl": "read"},
    # EVERY COPY IS WHOLE (Gen 3 · 1, 2026-10-04): the branch side of node sync — signed manifest, the chain
    # since a hash, one keeping file's bytes (served raw by the handler, declared here so it is catalogued)
    {"path": "/specs", "methods": ("GET",), "api": True},   # VERIFIERS AS DATA — the checks held as specs (Gen 3 · 2)
    {"path": "/benchmarks", "methods": ("GET",), "api": True},   # THE ENGINE MEASURES ITSELF IN PUBLIC (Gen 3 · 7)
    {"path": "/roots", "methods": ("GET",), "api": True, "rl": "read"},   # THE CONCORDANCE OF REALITY — the Word under the map (2026-10-11)
    {"path": "/papers", "methods": ("GET",), "api": True, "rl": "read"},   # FORAGE — current theories across all domains, for a structural fit (2026-10-11)
    # THE TICK STICK (2026-10-05): an open question, the marks the engine can stand behind, the fit they establish
    {"path": "/sticks", "methods": ("GET",), "api": True},
    {"path": "/stick", "methods": ("GET", "POST"), "api": True, "rl": True},
    {"path": "/status", "methods": ("GET",), "api": True, "rl": "read"},   # THE STATUS DOOR: a named question's stick, read (2026-11-25)
    {"path": "/sticks/recheck", "methods": ("GET",), "api": True, "rl": "read"},   # every sealed mark re-read: present, unaltered, HOLDS (2026-11-25)
    {"path": "/sticks/graph", "methods": ("GET",), "api": True, "rl": "read"},   # where the sticks point: the stick names each carries, as edges (2026-11-25)
    {"path": "/chains", "methods": ("GET",), "api": True, "rl": "read"},   # walk a discovery lineage / find where two chains connect (2026-10-07)
    {"path": "/tick", "methods": ("POST",), "rl": True},
    {"path": "/sync/manifest", "methods": ("GET",), "api": True, "rl": "read"},
    {"path": "/sync/ledger", "methods": ("GET",), "api": True, "rl": "read"},
    {"path": "/sync/file", "methods": ("GET",), "api": True, "rl": "read", "serve": True},   # raw bytes: the handler, not dispatch
    {"path": "/route", "methods": ("GET",), "api": True},
    {"path": "/bind/challenge", "methods": ("GET",), "api": True},
    {"path": "/bind", "methods": ("POST",), "rl": True},
    {"path": "/book", "methods": ("POST",), "rl": True},
    {"path": "/inlet", "methods": ("POST",), "rl": True},
    {"path": "/returns", "methods": ("POST",), "rl": True},
    {"path": "/fork", "methods": ("POST",), "rl": True},
    {"path": "/defer", "methods": ("POST",), "rl": True},
    {"path": "/thread/lineage", "methods": ("GET",), "api": True},
    {"path": "/land", "methods": ("GET",), "api": True},
    {"path": "/cards/for-the-group", "methods": ("GET",), "api": True},
    {"path": "/thread/recalled", "methods": ("GET",), "api": True},
    {"path": "/thread/digest", "methods": ("GET",), "api": True},
    {"path": "/thread/recall", "methods": ("GET",), "api": True},
    {"path": "/verify", "methods": ("POST",), "rl": True},
    {"path": "/derivation/verify", "methods": ("POST",), "rl": True},
    {"path": "/audit", "methods": ("POST",), "rl": True},
    {"path": "/context/run", "methods": ("POST",), "rl": True},  # the context loop — node-local (gated by CONCORDANCE_SOVEREIGN_NODE)
    {"path": "/chess", "methods": ("POST",), "rl": True},
    {"path": "/path", "methods": ("GET",), "api": True},
    {"path": "/days", "methods": ("POST",), "rl": True},
    {"path": "/ask", "methods": ("POST",), "rl": True},
    {"path": "/lead", "methods": ("POST",), "api": True, "rl": True},
    {"path": "/conductor/manufacture", "methods": ("POST",), "api": True, "rl": True},
    {"path": "/trajectory", "methods": ("GET", "POST"), "api": True, "rl": True},
    # THE OPENAI-COMPATIBLE DOOR (2026-10-03, "lean into the open doors"): the shape every chat client
    # speaks, answered by the engine — no model behind it (web/openai_door.py)
    {"path": "/v1/chat/completions", "methods": ("POST",), "rl": True, "api": True},
    {"path": "/v1/models", "methods": ("GET",), "api": True},
    {"path": "/console", "methods": ("POST",), "rl": True},
    {"path": "/journal", "methods": ("GET", "POST"), "api": True},
    {"path": "/steward/budget", "methods": ("POST",)},
    {"path": "/steward/cost-destroyed", "methods": ("POST",)},
    {"path": "/steward/ask", "methods": ("POST",)},
    {"path": "/groups", "methods": ("GET", "POST"), "api": True, "rl": True},
    {"path": "/group", "methods": ("GET",), "api": True, "rl": True},
    {"path": "/group/join", "methods": ("POST",), "rl": True},
    {"path": "/group/contribute", "methods": ("POST",), "rl": True},
    {"path": "/mesh", "methods": ("GET",), "api": True},
    {"path": "/mesh/node", "methods": ("POST",), "rl": True},
    {"path": "/mesh/link", "methods": ("POST",), "rl": True},
    {"path": "/mesh/map", "methods": ("GET",), "api": True},
    {"path": "/mesh/post", "methods": ("POST",), "rl": True},
    {"path": "/mesh/inbox", "methods": ("GET",), "api": True},
    {"path": "/mesh/tend", "methods": ("POST",), "rl": True},
    {"path": "/mesh/invite", "methods": ("POST",), "rl": True},
    {"path": "/mesh/redeem", "methods": ("POST",), "rl": True},
    {"path": "/mesh/door", "methods": ("GET", "POST"), "api": True, "rl": True},
    {"path": "/formation", "methods": ("GET",), "api": True},
    {"path": "/formation/kinds", "methods": ("GET",), "api": True},
    {"path": "/formation/help", "methods": ("GET",), "api": True, "rl": True},
    {"path": "/push/key", "methods": ("GET",), "api": True},
    {"path": "/push/subscribe", "methods": ("POST",), "rl": True},
    {"path": "/push/unsubscribe", "methods": ("POST",), "rl": True},
    {"path": "/coach/mastery", "methods": ("POST",), "rl": True},
    {"path": "/identity/create", "methods": ("POST",), "rl": True},
    {"path": "/identity/verify", "methods": ("POST",), "rl": True},
    {"path": "/profile", "methods": ("GET",), "api": True},   # your keeping, keyed by fingerprint (opt-in)
    {"path": "/profile/served", "methods": ("GET",), "api": True},   # serving — your wants, met or still sought
    {"path": "/profile/community", "methods": ("GET",), "api": True},   # community — the narrow-path invitation (no member data on an open read)
    {"path": "/profile/community/signable", "methods": ("POST",), "rl": True},   # bytes to sign for a fellowship view
    {"path": "/profile/community/view", "methods": ("POST",), "rl": True},   # SIGNED fellowship view — gated by confession
    {"path": "/profile/path", "methods": ("GET",), "api": True},   # discipleship — your walked path with the coach
    {"path": "/profile/signable", "methods": ("POST",), "rl": True},
    {"path": "/profile/save", "methods": ("POST",), "rl": True},   # signed write — no account, no password
    {"path": "/profile/erase", "methods": ("POST",), "rl": True},  # signed delete — yours to take back
    {"path": "/badges", "methods": ("GET", "POST"), "api": True, "rl": True},
    {"path": "/self-attest", "methods": ("POST",)},
    {"path": "/study", "methods": ("GET", "POST"), "api": True, "rl": True},
    {"path": "/study/export", "methods": ("POST",), "rl": True},
    {"path": "/study/import", "methods": ("POST",), "rl": True},
    {"path": "/mcp", "methods": ("POST",), "rl": True},
    {"path": "/mcp/core", "methods": ("POST",), "rl": True},
    {"path": "/mcp/library", "methods": ("POST",), "rl": True},
    {"path": "/mcp/sovereign", "methods": ("POST",), "rl": True},
    {"path": "/mcp/coach", "methods": ("POST",), "rl": True},
    {"path": "/mcp/witness", "methods": ("POST",), "rl": True},
    {"path": "/mcp/community", "methods": ("POST",), "rl": True},
    {"path": "/search", "methods": ("GET",), "api": True, "rl": "read"},
    # These GET routes scan/sort the whole resident corpus per request — put them on the READ bucket so an
    # unauthenticated flood cannot pin every core and starve /verify (red-team #1). /card is a bounded
    # single-id lookup and stays unlimited.
    {"path": "/cards/stats", "methods": ("GET",), "api": True, "rl": "read"},
    {"path": "/cards", "methods": ("GET",), "api": True, "rl": "read"},
    {"path": "/card", "methods": ("GET",), "api": True},
    {"path": "/witness", "methods": ("GET",), "api": True, "rl": "read"},   # Cloud of Witnesses' voice — PD, attributed; scans the corpus so read-bucket limited like /search
    {"path": "/tortoise", "methods": ("GET",), "api": True, "rl": "read"},  # the whole PD source on demand — outbound fetch to the allowlist, read-bucket limited
    {"path": "/daily", "methods": ("GET",), "api": True, "rl": "read"},
    {"path": "/card/connections", "methods": ("GET",), "api": True, "rl": "read"},
    {"path": "/graph", "methods": ("GET",), "api": True},
    {"path": "/floor", "methods": ("GET",), "api": True},
    {"path": "/locate", "methods": ("GET",), "api": True, "rl": "read"},
    {"path": "/library/health", "methods": ("GET",), "api": True, "rl": "read"},
    {"path": "/growth", "methods": ("GET",), "api": True, "rl": "read"},
    {"path": "/pronounce", "methods": ("GET",), "api": True},
    {"path": "/thesaurus", "methods": ("GET",), "api": True},   # bounded single-word lookup (data/thesaurus.db), like /pronounce
    {"path": "/dictionary", "methods": ("GET",), "api": True},  # Webster's 1913 + supplement definitions (data/dictionary_en.db)
    {"path": "/lookup", "methods": ("GET",), "api": True},      # deterministic value lookup (molar_mass/element/convert) — twin of /verify
    {"path": "/find_verifier", "methods": ("GET",), "api": True},  # claim->domain resolver (no model)
    {"path": "/faces", "methods": ("GET",), "api": True},       # list the callable life-domain servants
    {"path": "/recombine", "methods": ("GET",), "api": True, "rl": "read"},  # speak from the keeping by recombining found clauses (scans the corpus like /search)
    {"path": "/face", "methods": ("POST",), "rl": True},        # consult one — composes verifiers+shelves+discernment
    {"path": "/gates", "methods": ("POST",), "rl": True},       # the Four Gates: a decision walked RED→FLOOR→BROTHERS→GOD, no model
    {"path": "/byom", "methods": ("POST",), "rl": True},        # bring your own model — gated external worker (default OFF)
    {"path": "/thread", "methods": ("DELETE", "GET"), "api": True},
    {"path": "/threads", "methods": ("GET",), "api": True, "rl": True},
    {"path": "/threads/search", "methods": ("GET",), "api": True, "rl": True},
    {"path": "/thread/verify", "methods": ("GET",), "api": True},
    {"path": "/journal/dates", "methods": ("GET",), "api": True},
    {"path": "/steward", "methods": ("GET",), "api": True},
    {"path": "/coach/subjects", "methods": ("GET",), "api": True},
    {"path": "/coach/overview", "methods": ("GET",), "api": True},
    {"path": "/coach/journey", "methods": ("GET",), "api": True},
    {"path": "/coach/unit", "methods": ("GET",), "api": True},
    {"path": "/coach/next", "methods": ("GET",), "api": True},
    {"path": "/coach/recommend", "methods": ("GET",), "api": True},
    {"path": "/coach/guidance", "methods": ("GET",), "api": True},
    {"path": "/coach/text", "methods": ("GET",), "api": True, "rl": "read"},  # read with the coach — fetches the chosen work (the tortoise)
    {"path": "/identity/fingerprint", "methods": ("GET",), "api": True},
    {"path": "/identity/describe", "methods": ("GET",), "api": True},
    {"path": "/grid", "methods": ("GET",), "api": True},
    {"path": "/grid/dimension", "methods": ("GET",), "api": True},
    {"path": "/seal", "methods": ("GET",), "api": True},
    {"path": "/resolve", "methods": ("GET",), "api": True},
    {"path": "/passage", "methods": ("GET",), "api": True},
    {"path": "/languages", "methods": ("GET",), "api": True},   # the Bibles held, by language (2026-10-04)
    {"path": "/word_study", "methods": ("GET",), "api": True},
    {"path": "/cross_refs", "methods": ("GET",), "api": True},
    {"path": "/word_occurrences", "methods": ("GET",), "api": True},
    {"path": "/original", "methods": ("GET",), "api": True},
    {"path": "/scripture_for", "methods": ("GET",), "api": True},
    {"path": "/canon", "methods": ("GET",), "api": True},
    {"path": "/commentary", "methods": ("GET",), "api": True},
    {"path": "/tsk", "methods": ("GET",), "api": True},
    {"path": "/xrefs/books", "methods": ("GET",), "api": True, "rl": "read"},  # the book×book cross-reference map (2026-10-12)
    {"path": "/character", "methods": ("GET",), "api": True},
    {"path": "/characters", "methods": ("GET",), "api": True},
    {"path": "/prophecy", "methods": ("GET",), "api": True},
    {"path": "/harmony", "methods": ("GET",), "api": True},
    {"path": "/timeline", "methods": ("GET",), "api": True},
    {"path": "/backmatter", "methods": ("GET",), "api": True},
    {"path": "/places", "methods": ("GET",), "api": True},
    {"path": "/narratives", "methods": ("GET",), "api": True},
    {"path": "/study_find", "methods": ("GET",), "api": True},
    {"path": "/capabilities", "methods": ("GET",), "api": True},
    {"path": "/systems", "methods": ("GET",), "api": True, "rl": "read"},
    {"path": "/components", "methods": ("GET",), "api": True, "rl": "read"},   # the vacuum-tube map → The Helm
    {"path": "/kernel", "methods": ("GET",), "api": True},
    {"path": "/kernel/gate", "methods": ("POST",), "api": True, "rl": True},
    {"path": "/playbook", "methods": ("GET",), "api": True},
    {"path": "/playbook/signable", "methods": ("POST",), "api": True, "rl": True},
    {"path": "/playbook/submit", "methods": ("POST",), "api": True, "rl": True},
    {"path": "/plow", "methods": ("GET", "POST"), "api": True, "rl": True},
    {"path": "/activity.json", "methods": ("GET",), "api": True},
    {"path": "/build.json", "methods": ("GET",), "api": True},
    {"path": "/mesh/signable", "methods": ("GET",), "api": True},
    {"path": "/attest", "methods": ("GET", "POST"), "api": True, "rl": True},
    {"path": "/profess", "methods": ("POST",), "api": True, "rl": True},
    {"path": "/profession", "methods": ("GET",), "api": True},
    {"path": "/profession/witness", "methods": ("POST",), "api": True, "rl": True},
    {"path": "/consent/signable", "methods": ("GET",), "api": True, "rl": True},
    {"path": "/consent", "methods": ("GET", "POST"), "api": True, "rl": True},
    {"path": "/consent/revoke", "methods": ("POST",), "api": True, "rl": True},
    {"path": "/connect/event", "methods": ("POST",), "api": True, "rl": True},
    # THE COMMONS (C1b): the shelf, the drops, the curation desk.
    {"path": "/drop/signable", "methods": ("GET",), "api": True, "rl": True},
    {"path": "/drop", "methods": ("POST",), "api": True, "rl": True},
    {"path": "/place/signable", "methods": ("GET",), "api": True, "rl": True},   # point the catalogue at content you host
    {"path": "/place", "methods": ("POST",), "api": True, "rl": True},           # keep the card, not the file
    {"path": "/shelf", "methods": ("GET",), "api": True},
    {"path": "/commons", "methods": ("GET",), "api": True},
    {"path": "/curate/queue", "methods": ("GET",), "api": True},
    {"path": "/curate/signable", "methods": ("GET",), "api": True, "rl": True},
    {"path": "/curate", "methods": ("POST",), "api": True, "rl": True},
    {"path": "/moderation/signable", "methods": ("GET",), "api": True, "rl": True},
    {"path": "/want", "methods": ("POST",), "rl": True},
    {"path": "/wants", "methods": ("GET",), "api": True},
    # THE WORKSHOP — operator improvement queue. `api:True` so GET /workshop is dispatched as JSON
    # (not static/redirected). Filing is signature-gated; the drain is keep-operator-gated.
    {"path": "/workshop/signable", "methods": ("POST",), "api": True, "rl": True},
    {"path": "/workshop", "methods": ("GET", "POST"), "api": True, "rl": True},
    {"path": "/workshop/status", "methods": ("POST",), "api": True, "rl": True},
    {"path": "/unchecked", "methods": ("GET",), "api": True},
    {"path": "/unchecked/answer", "methods": ("GET", "POST"), "api": True, "rl": True},
    {"path": "/report", "methods": ("POST",), "api": True, "rl": True},
    {"path": "/block", "methods": ("POST",), "api": True, "rl": True},
    {"path": "/contact", "methods": ("POST",), "api": True, "rl": True},
    {"path": "/seeds", "methods": ("GET",), "api": True},
    {"path": "/almanac", "methods": ("GET",), "api": True},
    {"path": "/apothecary", "methods": ("GET",), "api": True},
    {"path": "/apothecary/propose", "methods": ("POST",), "rl": True},
    {"path": "/pins", "methods": ("POST",), "rl": True},
    {"path": "/pins/done", "methods": ("POST",), "rl": True},
    {"path": "/codex", "methods": ("GET",), "api": True},
    {"path": "/codex/scripture", "methods": ("GET",), "api": True},
    {"path": "/codex/themes", "methods": ("GET",), "api": True},
    {"path": "/codex/connections", "methods": ("GET",), "api": True},
    {"path": "/codex/artifact", "methods": ("GET",), "api": True},
    {"path": "/codex/verify", "methods": ("GET",), "api": True},
    {"path": "/works", "methods": ("GET",), "api": True},
    {"path": "/works/item", "methods": ("GET",), "api": True},
    {"path": "/works/artifact", "methods": ("GET",), "api": True},
    {"path": "/works/verify", "methods": ("GET",), "api": True},
    {"path": "/decks", "methods": ("GET",), "api": True},
    {"path": "/decks/predict", "methods": ("GET",), "api": True},
    {"path": "/deck", "methods": ("GET",), "api": True},
    {"path": "/deck/open", "methods": ("GET",), "api": True},
    {"path": "/archetypes", "methods": ("GET",), "api": True},
    {"path": "/archetypes/match", "methods": ("GET",), "api": True},
    {"path": "/archetype", "methods": ("GET",), "api": True},
    {"path": "/teachings", "methods": ("GET",), "api": True},
    {"path": "/card.html", "methods": ("GET",), "api": True, "serve": True},
    {"path": "/speak", "methods": ("POST",), "rl": True, "serve": True},
    # Retired pages — see _RETIRED and the /daily.html handler in serve(). `retired` marks a path
    # that is deliberately linked from NOWHERE: it exists to catch inbound links we do not control
    # (bookmarks, old indexes, crawlers) and send them where the content actually went. A live page
    # linking to one would be the drift — pointing readers at a tombstone instead of the destination.
    {"path": "/daily.html", "methods": ("GET",), "serve": True, "retired": True},
    {"path": "/hymns.html", "methods": ("GET",), "serve": True, "retired": True},
    # THE CORPUS: four pages were doing one job under four invented names. They are now four
    # sections of /corpus.html, and every old address still resolves.
    {"path": "/library.html", "methods": ("GET",), "serve": True, "retired": True},
    {"path": "/catalog.html", "methods": ("GET",), "serve": True, "retired": True},
    {"path": "/codex.html", "methods": ("GET",), "serve": True, "retired": True},
    {"path": "/works.html", "methods": ("GET",), "serve": True, "retired": True},
    # The 1.0 canon reader. Caddy has been 301ing this to /bible.html since the cutover and
    # DROPPING the ?ref= on the way — 3,020 hard 404s on the witness host, and on the secular host
    # a reader landing on a generic Bible page with the reference silently gone. Handled here now
    # so the reference travels; the Caddy line is removed.
    {"path": "/canon.html", "methods": ("GET",), "serve": True, "retired": True},
]

# A page that existed and is gone is NOT a 404. Each entry names where its content actually
# lives now — and only pages with a real successor belong here. When nothing holds the content
# any more, the honest answer is to leave it 404 rather than send a reader somewhere plausible.
_RETIRED = {
    # THE CUT of 2026-08-05 (lever 5, Matt-approved): measured over 7 days of access logs,
    # 31 pages earned fewer than 12 visits — below the scanner-noise line — while /search,
    # /card, /encyclopedia, /graph, /characters, /bible and the desk carried the site.
    # 43 files -> 8 (+ routes). Every entry names the FINAL home of its content, no chains.
    "/hymns.html": "/?q=hymns",                           # the desk searches the keeping
    # THE FIVE DOORS (2026-10-02, docs/FIVE_DOORS_MAP.md): four pages folded into their doors
    "/atlas.html": "/explore.html",                       # an unlisted duplicate of the Atlas
    "/improve.html": "/workshop.html",                    # the second Workshop page, same title
    "/crossing.html": "/concordance.html",                # an interstitial with no door of its own
    "/encyclopedia.html": "/characters.html",             # the redirect stub, made a real 301
    "/library.html": "/",
    "/catalog.html": "/",
    "/codex.html": "/",
    "/works.html": "/proof.html",                         # worked, sealed demonstrations ARE the proof
    "/canon.html": "/bible.html",                         # the Word — and ?ref= still arrives with it
    "/corpus.html": "/",                                  # the desk is the one door to the shelves
    "/almanac.html": "/",
    "/apothecary.html": "/",
    "/ask.html": "/",                                     # the desk asks
    "/audit.html": "/proof.html",
    "/backmatter.html": "/bible.html",
    "/boundary.html": "/proof.html",
    "/brain.html": "/explore.html",                       # a page for a person, not the /graph JSON
    "/check.html": "/connect.html",
    "/collapse.html": "/proof.html",
    "/community.html": "/",
    "/companion.html": "/",
    "/corrected.html": "/proof.html",
    "/days.html": "/",
    "/floor.html": "/explore.html",
    "/game.html": "/",
    "/guarantees.html": "/proof.html",
    "/journal.html": "/",
    "/mesh.html": "/fellowship.html",   # the mesh surface consolidated INTO fellowship.html — send the
                                        # door/invite/notification journeys there, not home (a lost link)
    "/narratives.html": "/bible.html",
    "/places.html": "/characters.html",                   # FINAL home (encyclopedia.html itself retired 2026-10-02 — no chains)
    "/reason.html": "/proof.html",
    "/seal.html": "/proof.html",
    "/seeds.html": "/proof.html",
    "/shelf.html": "/",
    "/teachings.html": "/bible.html",
    "/tv.html": "https://narrowhighway.tv/",
    "/voices.html": "/bible.html",
    "/walk.html": "/read.html",
    # THE ONE VISUALIZATION SURFACE (2026-10-16, issue #16): six single-view static renderings were
    # explore.html's own layouts drawn twice (tools/*_map.py + *_view.py, unreferenced by deploy/CI/tests;
    # four of the pages linked from nothing). Each goes to ITS view — explore.html reads ?view= (its
    # NHDeepLink), and _retire_to merges whatever the old link carried onto it.
    "/calculations.html": "/explore.html?view=wheel",    # the fractal calc map IS the form wheel
    "/one_body.html": "/explore.html?view=onebody",
    "/spiral.html": "/explore.html?view=spiral",
    "/domains.html": "/explore.html?view=domains",
    "/bridges.html": "/explore.html?view=bridges",
    "/strategy.html": "/explore.html?view=strategy",     # Walk's 'the patterns' view, kept inside the Atlas
}


def _retire_to(path: str, query: str) -> str:
    """Where a retired path goes, CARRYING WHAT IT WAS ASKED FOR.

    A redirect that drops the query is the /canon.html failure: `?ref=X` 301s to a generic page,
    the reader lands somewhere plausible with the reference gone, and nothing reports it. So the
    incoming query is merged onto the destination's own, and the incoming side wins — a link that
    says `?ref=Aaron` means Aaron, whatever section the destination would have opened by default.

    Each destination is the FINAL one, not a hop into another retired page: /hymns.html goes
    straight to the Corpus with its shelf, not through library.html on the way.
    """
    dest = _RETIRED[path]
    if not query:
        return dest
    base, _, own = dest.partition("?")
    merged = dict(parse_qsl(own, keep_blank_values=True))
    merged.update(dict(parse_qsl(query, keep_blank_values=True)))
    return base + ("?" + urlencode(merged) if merged else "")

# The JSON/API GET paths (served even with a static site mounted) — DERIVED from ROUTES.
_API_GET_PATHS = frozenset(r["path"] for r in ROUTES if r.get("api"))


def did_you_mean(path: str, n: int = 3) -> List[str]:
    """An unknown path -> the closest KNOWN routes, from the one route table (2026-10-03: GET
    /original_words answered a bare {"error": "not found"}; the route is /original and the MCP tool is
    original_words — a caller who knows the tool's name can't find the door). A 404 that points nowhere
    is a dead end; one that names the nearest doors and the catalog is a house ending."""
    import difflib
    p = "/" + (path or "").strip().strip("/").lower()
    if p == "/":
        return []
    paths = sorted({r["path"] for r in ROUTES})
    hits = difflib.get_close_matches(p, paths, n=n, cutoff=0.6)
    stem = p.split("_")[0]                       # /original_words -> /original ; /word_study -> /word (if a route)
    if stem != p and stem in paths and stem not in hits:
        hits.insert(0, stem)
    return hits[:n]


def not_found(path: str) -> Dict[str, Any]:
    out: Dict[str, Any] = {"error": "not found", "code": "NOT_FOUND", "path": path}
    dym = did_you_mean(path)
    if dym:
        out["did_you_mean"] = dym
    out["routes"] = "/capabilities"
    return out
# The rate-limited paths (consulted in serve()) — DERIVED from ROUTES.
#
# TWO buckets, because a read and a write are not the same risk. Both were sharing one 120/min
# cap per client. Re-based on the FULL logs (2026-08-01): 441 refusals ever served — 313 to
# ClaudeBot, mostly /search, across all three hosts. Refusing a reader on the search path is
# refusing the use we asked for, at any percentage.
#
# The ceiling is not removed, it is separated and raised. /search runs FTS across the shards; an
# unbounded one on a 7 GB box is a real exposure, so one source still cannot exhaust it. Writes
# keep the tighter cap they always had.
RATELIMITED = tuple(r["path"] for r in ROUTES if r.get("rl") is True)
READ_LIMITED = tuple(r["path"] for r in ROUTES if r.get("rl") == "read")


def head_is_a_page(path: str) -> bool:
    """Whether HEAD may stand for this address's GET: only where the GET serves something already made."""
    return path not in _API_GET_PATHS and rate_bucket("GET", path) is None


class _HeadersOnly:
    """What HEAD writes through: the status line and headers pass, and everything after the blank line is dropped."""

    def __init__(self, raw):
        self._raw, self._done = raw, False

    def write(self, data) -> int:
        if not self._done:
            head, blank, _ = bytes(data).partition(b"\r\n\r\n")
            self._raw.write(head + blank)
            self._done = bool(blank)
        return len(data)

    def __getattr__(self, name):
        return getattr(self._raw, name)


def rate_bucket(method: str, path: str) -> Optional[str]:
    """Which limiter a request meets: "read" (the generous bucket), "write" (the cap), or None.

    A route flagged "read" always meets the read bucket. A route flagged True meets the WRITE bucket for a
    POST and the READ bucket for a GET — a read is a read whatever path it shares with a write: GET /stick
    reads a stick file, POST /stick creates one; GET /study reads, POST /study writes. Measured 2026-11-01:
    the gate's sixty GET /stick probes were counted against the 120/min write cap alongside its /verify and
    /ask POSTs, the last two were refused 429, and a good deploy was reverted as a regression."""
    if path in READ_LIMITED:
        return "read"
    if path in RATELIMITED:
        return "read" if method == "GET" else "write"
    return None


def build_server(host: str = "127.0.0.1", port: int = 8000, surface: str = "secular",
                 site_dir: str = None, warm: bool = True):
    """The configured server, built but NOT started — so a test can bind port 0 and drive the real
    wire. `serve()` below is this plus `serve_forever()`.

    Split out 2026-07-29: some guarantees live in the request handler, not in `dispatch()` — the
    `cache-control` header is one. A dispatch-level test would have passed the whole time the wire
    stayed silent about caching, which is how a stale shelf reached a real browser. Pass
    `warm=False` to skip the ~5s corpus/verifier warm when a test does not need it."""
    import json
    import mimetypes
    import os
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from pathlib import Path
    from urllib.parse import parse_qs, quote, urlparse

    # Correct MIME for the self-hosted ML assets: ESM modules are MIME-strict (a browser
    # refuses an .mjs served as octet-stream), and .wasm should be application/wasm.
    mimetypes.add_type("text/javascript", ".mjs")
    mimetypes.add_type("text/javascript", ".js")
    mimetypes.add_type("application/wasm", ".wasm")
    mimetypes.add_type("application/json", ".json")
    mimetypes.add_type("font/woff2", ".woff2")   # self-hosted fonts (sovereign) served with a real type

    from .. import ratelimit

    config = EngineConfig(surface)
    site = Path(site_dir).resolve() if site_dir else None
    limiter = ratelimit.from_env()
    read_limiter = ratelimit.from_env(read=True)   # the generous bucket — see READ_LIMITED
    MAX_BODY = int(os.environ.get("CONCORDANCE_MAX_BODY", str(256 * 1024)) or 256 * 1024)
    # RATELIMITED is derived from the ROUTES registry (module-level) — single source of truth.

    class Handler(BaseHTTPRequestHandler):
        # Don't advertise the exact Python/http.server version (aids targeted attacks).
        server_version = "NarrowHighway"
        sys_version = ""

        def handle(self) -> None:
            """A thread returns what it borrowed.

            This server is thread-per-connection and corpus_db is connection-per-thread-per-shard,
            so without this `finally` the two multiply without bound. On 2026-08-01 a 250-request
            read burst drove the secular engine to 1023 of 1024 file descriptors and every POST
            /verify then answered 500 — Python could not open receipts.py to import it. Reading
            knocked out proving. The close belongs here, at the one place every request path ends,
            rather than in each route that happens to touch a shard.

            Once per CONNECTION, not per request: keep-alive still reuses an open shard.
            """
            try:
                super().handle()
            finally:
                try:
                    from .. import corpus_db as _cdb
                    _cdb.close_this_thread()
                except Exception:  # noqa: BLE001 — cleanup must never raise into the socket loop
                    pass

        def _json(self, status: int, payload: dict, extra: dict = None) -> None:
            """Every JSON answer here is computed fresh, so every one says so.

            Until 2026-07-29 no API response carried a `cache-control` header at all. A response
            with no directive is HEURISTICALLY cacheable: a browser, a proxy, or a CDN may serve a
            stale copy and be within spec. That surfaced on the Commons as a shelf that was exactly
            one write behind — a member withdrew a card, the store recorded it, and the page still
            showed the card. The reader was told the opposite of the record.

            It was never a shelf bug. It was every read endpoint on this server, so the fix belongs
            here in the one place they all pass through rather than as a cache-buster on one page.
            `extra` still wins, so a route that genuinely wants to be cached can say so out loud.
            """
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("content-type", "application/json; charset=utf-8")
            self.send_header("x-content-type-options", "nosniff")
            if "cache-control" not in {k.lower() for k in (extra or {})}:
                self.send_header("cache-control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _static(self, path: str) -> None:
            # The Domain Sort flip: on .com the homepage IS the tool (see home_for). Witness untouched.
            path = home_for(surface, site, path)
            # Resolution (clean-URL + traversal guard) lives in resolve_site_file() so it is unit-
            # tested without warming the server; None means no such file (or an escape attempt).
            fp = resolve_site_file(site, path)
            if fp is None:
                if wants_a_page(path, self.headers.get("accept") or ""):
                    return self._html(404, render_missing_html(site, path))
                return self._json(404, not_found(path))
            body = fp.read_bytes()
            ctype = mimetypes.guess_type(str(fp))[0] or "application/octet-stream"
            self.send_response(200)
            self.send_header("content-type", ctype)
            self.send_header("x-content-type-options", "nosniff")
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _redirect(self, status: int, location: str) -> None:
            self.send_response(status)
            self.send_header("location", location)
            self.send_header("content-length", "0")
            # a 302 must not be cached — its destination is computed per request
            if status != 301:
                self.send_header("cache-control", "no-store")
            self.end_headers()

        def _html(self, status: int, html: str) -> None:
            body = html.encode("utf-8")
            self.send_response(status)
            self.send_header("content-type", "text/html; charset=utf-8")
            self.send_header("x-content-type-options", "nosniff")
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _rl_key(self) -> str:
            """Rate-limit key: the REAL client. Caddy (the single trusted proxy, same host) APPENDS the
            peer to X-Forwarded-For, so behind Caddy the real client is the LAST hop. But X-Forwarded-For
            is trusted ONLY when the request actually arrived from the trusted proxy (the socket peer is
            loopback / a configured proxy). A request that reaches the origin port DIRECTLY (bypassing
            Caddy) has an untrusted peer, so its client-supplied XFF is IGNORED and we key on the real
            socket IP — a rotating X-Forwarded-For can no longer mint a fresh bucket per request
            (red-team #3). Configure non-loopback proxies via CONCORDANCE_TRUSTED_PROXY (comma-separated)."""
            import os as _os
            peer = self.client_address[0] if self.client_address else "?"
            trusted = {"127.0.0.1", "::1", "localhost"}
            trusted |= {p.strip() for p in (_os.environ.get("CONCORDANCE_TRUSTED_PROXY", "") or "").split(",")
                        if p.strip()}
            if peer in trusted:
                parts = [p.strip() for p in (self.headers.get("x-forwarded-for") or "").split(",") if p.strip()]
                if parts:
                    return parts[-1]
            return peer or "?"

        def _helm(self, u) -> None:
            """THE HELM — the operator's panel. The DATA (/helm.json) is operator-gated; the
            sign-in SHELL (/helm.html) is served publicly so the operator can sign in from any
            device — no operator data is exposed until /helm.json authenticates. (Trades the old hide-existence for a real
            sign-in, per operator decision 2026-07-25.) SECURITY: the operator decision uses the REAL
            socket peer + token (?token= or the X-Helm-Token header) only; the spoofable
            X-Forwarded-For is never consulted for access (see keep.is_operator)."""
            from .keep import dashboard as _keep_dash
            from .keep import request_is_operator
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            peer_ip = self.client_address[0] if self.client_address else ""
            if u.path in ("/helm.json", "/bridge.json", "/keep.json"):
                if not request_is_operator(peer_ip, self.headers, q):
                    return self._json(404, {"error": "not found"})   # the DATA stays gated
                return self._json(200, _keep_dash(config), {"cache-control": "no-store"})
            # the SHELL — only a sign-in prompt; reveals no operator data. THE HELM is this panel's
            # name (Matt, 2026-11-22): "bridge" already meant a thing that joins two things in four
            # other places (verifiers/bridges.py, kind=bridge cards, meshtastic_bridge, engine_bridge),
            # and /bridge sat one character from the PUBLIC /bridges.html. The /keep* and /bridge* URLs
            # stay as doors so no bookmark breaks. (site/keep.html, a JS redirect this handler always
            # pre-empted, was deleted 2026-10-16 — issue #20.)
            if site is not None:
                return self._static("helm.html")
            return self._json(404, {"error": "not found"})

        def _helm_probe(self, u, method: str) -> None:
            """THE HELM's probes — operator-gated, allow-listed, bounded. GET returns the catalog
            (executes nothing); POST {"probe": "<id>"} fires one and returns the same four things
            every time: verdict, ok, cost in ms, and the one next step.

            Matt's decision 2026-11-22: this handler MAY spawn the tools directly instead of
            queueing them for the desk. helm_probes.py is where that power is fenced — no value
            from a request ever reaches an argv, argv is always an explicit list with -I and never
            a shell, and a probe whose inputs are missing declines rather than running (which is
            what stops `traffic` writing a file of zeros over a good traffic.json on the desk).

            404 to everyone who is not the operator — the same hide-existence rule as /helm.json.
            NOTE the status code is about the REQUEST, never the verdict: a probe that ran and
            found a broken chain is a 200 with ok=false. Only an unknown id is a 400."""
            from .keep import request_is_operator
            from . import helm_probes
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            peer_ip = self.client_address[0] if self.client_address else ""
            if not request_is_operator(peer_ip, self.headers, q):
                return self._json(404, {"error": "not found"})
            if method == "GET":
                return self._json(200, {"probes": helm_probes.catalog()},
                                  {"cache-control": "no-store"})
            n = int(self.headers.get("content-length") or 0)
            raw = self.rfile.read(n) if n else b""
            try:
                body = json.loads(raw or b"{}") or {}
            except (ValueError, TypeError):
                body = {}
            res = helm_probes.run(body.get("probe") or q.get("probe") or "")
            bad_id = res.get("verdict") == "no such probe"
            return self._json(400 if bad_id else 200, res, {"cache-control": "no-store"})

        def _helm_push(self, u, method: str) -> None:
            """THE HELM on the operator's phone — operator-gated, like the rest of the panel.

            GET  → {available, delivery_enabled, key, devices}: the VAPID PUBLIC key (which is what
                   the browser needs as applicationServerKey) and how many devices are registered.
            POST {"subscription": {...}} registers THIS device · {"test": true} sends one
                   notification · {"forget": true} drops every device.

            The Helm's subscription key is a server-side SECRET and is never accepted from a
            request. The site's own /push/subscribe is unauthenticated by design (a mesh node is
            keyed by its own public fingerprint), so reusing it here would let a stranger who
            guessed that key either receive the operator's alerts or silence his phone —
            see helm_push.py. A malformed body is the only 400; a host that cannot push says so
            in a 200 with ok=false, because that is not the caller's mistake."""
            from .keep import request_is_operator
            from . import helm_push
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            peer_ip = self.client_address[0] if self.client_address else ""
            if not request_is_operator(peer_ip, self.headers, q):
                return self._json(404, {"error": "not found"})
            if method == "GET":
                return self._json(200, helm_push.status(), {"cache-control": "no-store"})
            n = int(self.headers.get("content-length") or 0)
            raw = self.rfile.read(n) if n else b""
            try:
                body = json.loads(raw or b"{}") or {}
            except (ValueError, TypeError):
                body = {}
            if body.get("forget"):
                res = helm_push.forget()
            elif body.get("test"):
                res = helm_push.test()
            elif isinstance(body.get("subscription"), dict):
                res = helm_push.subscribe(body["subscription"])
            else:
                return self._json(400, {"ok": False,
                                        "error": "one of subscription, test or forget is required"})
            return self._json(200, res, {"cache-control": "no-store"})

        def _helm_discern(self, u, method: str) -> None:
            """THE HELM's discernment tier — operator-gated. GET lists (executes nothing); POST
            {"discernment": "<id>"} runs its probes serially and returns ONE verdict with the trail
            of every probe that fed it.

            A discernment has THREE outcomes, not two: it holds (ok=true, tell=true), it does not
            hold and names which inputs disagree (ok=false, tell=true), or it CANNOT BE JUDGED and
            names the missing input (tell=false). Same rule as the probes on status codes: only an
            unknown id is a 400; everything a discernment actually decided is a 200."""
            from .keep import request_is_operator
            from . import helm_discern
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            peer_ip = self.client_address[0] if self.client_address else ""
            if not request_is_operator(peer_ip, self.headers, q):
                return self._json(404, {"error": "not found"})
            if method == "GET":
                return self._json(200, {"discernments": helm_discern.catalog()},
                                  {"cache-control": "no-store"})
            n = int(self.headers.get("content-length") or 0)
            raw = self.rfile.read(n) if n else b""
            try:
                body = json.loads(raw or b"{}") or {}
            except (ValueError, TypeError):
                body = {}
            res = helm_discern.run(body.get("discernment") or q.get("discernment") or "")
            bad_id = res.get("verdict") == "no such discernment"
            return self._json(400 if bad_id else 200, res, {"cache-control": "no-store"})

        def _do(self, method: str) -> None:
            """Catch-all: any unhandled exception becomes a clean JSON 500 for the CALLER — never a
            dropped connection or a leaked traceback (that would defeat the Server-header
            hardening). But it is logged for US.

            Found by pressure test 2026-08-01: /wants began answering 500 on the secular process
            while the identical code served 200 on the witness, and the log said NOTHING. A
            restart healed it and took the evidence with it. A failure that leaves no trace is
            the same blindness as a log glob that silently reads one file — we could not tell
            our own fault from the caller's. The caller still learns nothing; the operator now
            learns everything.
            """
            try:
                self._do_inner(method)
            except Exception:
                try:
                    import sys as _sys
                    import traceback as _tb
                    print("[500] " + method + " " + str(self.path) + "\n" + _tb.format_exc(),
                          file=_sys.stderr, flush=True)
                except Exception:  # noqa: BLE001 — logging must never mask the 500 itself
                    pass
                try:
                    self._json(500, {"error": "internal error"})
                except Exception:
                    pass

        def _do_inner(self, method: str) -> None:
            u = urlparse(self.path)
            # DoS guard: reject oversized bodies before reading a single byte
            if method == "POST":
                try:
                    clen = int(self.headers.get("content-length") or 0)
                except ValueError:
                    clen = 0
                if clen > MAX_BODY:
                    return self._json(413, {"error": f"request body too large (> {MAX_BODY} bytes)"})
            if method == "GET" and u.path in ("/robots.txt", "/sitemap.xml"):
                # Surface-aware: each host advertises ITS OWN sitemap + absolute URLs, so the
                # .com reach is crawled (not pointed at .org), and every card permalink is listed.
                base = public_base(self.headers.get("host") or "", surface)
                if u.path == "/robots.txt":
                    # SERVED FROM HERE, not from site/robots.txt — editing the file does nothing,
                    # which is how the first attempt at this change silently failed. Kept generated
                    # because the Sitemap line must name the requesting host.
                    #
                    # Readers and AI agents: welcome, explicitly. ClaudeBot is the single largest
                    # agent we serve (~67k requests across the hosts, full-log 2026-08-01) and the
                    # card permalink is among the most-used things we have — the intended use.
                    #
                    # SEO backlink crawlers: refused by name. SemrushBot alone was 26,883 requests
                    # on the .tv host (34.5% of .tv; ~3% site-wide — re-measured 2026-08-01 with FULL logs (the earlier figure was read from tv.access.log alone — the only log file readable without sudo — and covered 9% of traffic)),
                    # indexing us for a marketing product nobody here uses.
                    # This is a free library on one small box; that capacity belongs to readers and
                    # to agents that actually cite us. Named individually, never a blanket rule, so
                    # a genuine reader is never caught by it.
                    seo = ("SemrushBot", "AhrefsBot", "MJ12bot", "DotBot", "BLEXBot")
                    b = ("# Narrow Highway — a public verification engine.\n"
                         "# Agents: read /llms.txt, then use /search and /card. No login, and\n"
                         "# nothing here records who read what.\n"
                         "User-agent: *\nAllow: /\nDisallow: /helm\nDisallow: /helm.html\n"
                         "Disallow: /helm/probe\nDisallow: /helm/push\nDisallow: /helm/discern\n"
                         "Disallow: /keep\nDisallow: /keep.html\n"
                         "Disallow: /bridge\nDisallow: /bridge.html\n"
                         "Disallow: /improve\nDisallow: /improve.html\n\n"
                         "# SEO backlink crawlers — this capacity belongs to readers.\n"
                         + "".join(f"User-agent: {n}\nDisallow: /\n" for n in seo)
                         + f"\nSitemap: {base}/sitemap.xml\n").encode("utf-8")
                    ctype = "text/plain; charset=utf-8"
                else:
                    b = build_sitemap(base, surface).encode("utf-8")
                    ctype = "application/xml; charset=utf-8"
                self.send_response(200)
                self.send_header("content-type", ctype)
                self.send_header("x-content-type-options", "nosniff")
                self.send_header("content-length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)
                return
            if method == "GET" and u.path in ("/helm", "/helm.html", "/helm.json",
                                               "/keep", "/keep.html", "/keep.json",
                                               "/bridge", "/bridge.html", "/bridge.json"):
                return self._helm(u)  # operator-gated panel — THE HELM
            if u.path == "/helm/probe" and method in ("GET", "POST"):
                return self._helm_probe(u, method)   # the panel's ACTION side, gated
            if u.path == "/helm/push" and method in ("GET", "POST"):
                return self._helm_push(u, method)    # the operator's own phone, gated
            if u.path == "/helm/discern" and method in ("GET", "POST"):
                return self._helm_discern(u, method) # several probes → ONE verdict, gated
            if method == "GET" and u.path.startswith("/s/"):  # server-rendered citable receipt
                h = u.path[3:].split("/")[0].strip()
                status, html = render_seal_html(h, cas.fetch_anywhere(h))
                return self._html(status, html)
            if method == "GET" and u.path.startswith("/b/"):  # server-rendered citable badge (mirrors /s/)
                h = u.path[3:].split("/")[0].strip()
                from .. import badges as _badges
                status, html = render_badge_html(h, _badges.verify_badge(h))
                return self._html(status, html)
            # Card pages (server-rendered HTML). CRITICAL: /card/connections stays JSON — match it
            # BEFORE the generic /card/<id> HTML prefix. /card (no slug) also stays JSON (falls through).
            if method == "GET" and u.path == "/card.html":  # ?id=<id>  → HTML
                cid = (parse_qs(u.query).get("id", [""]) or [""])[0].strip()
                status, html = render_card_html(cid, corpus.get_card(cid) if cid else None)
                return self._html(status, html)
            if (method == "GET" and u.path.startswith("/card/")
                    and u.path != "/card/connections"):  # /card/<id>  → HTML (JSON routes excluded)
                cid = u.path[len("/card/"):].split("/")[0].strip()
                status, html = render_card_html(cid, corpus.get_card(cid) if cid else None)
                return self._html(status, html)
            # rate limit the compute / IO paths, keyed by the real client; a GET meets the read bucket
            bucket = rate_bucket(method, u.path)
            if bucket:
                lim = read_limiter if bucket == "read" else limiter
                key = self._rl_key()
                if not lim.allow(key):
                    return self._json(429, {"error": "rate limit exceeded", "code": "RATE_LIMITED"},
                                      {"retry-after": str(lim.retry_after(key))})
            if u.path == "/mcp" or u.path.startswith("/mcp/"):
                # Full catalog on /mcp (existing clients keep working); PROFILE MOUNTS on
                # /mcp/<name> — the assessment's §3.3 made deployment-real. A client that mounts
                # /mcp/library sees and may call ONLY the library plane; a call across planes is
                # refused by name. See docs/archive/MCP_ASSESSMENT_2026-08-04.md and task #123.
                from ..mcp.http import handle_http
                profile, refusal = resolve_mcp_profile(u.path)
                if refusal is not None:
                    return self._json(refusal[0], refusal[1])
                raw = b""
                if method == "POST":
                    n = int(self.headers.get("content-length") or 0)
                    raw = self.rfile.read(n) if n else b""
                status, hdrs, body = handle_http(method, self.headers, raw, config,
                                                 profile=profile)
                self.send_response(status)
                for k, v in hdrs.items():
                    self.send_header(k, v)
                self.send_header("content-length", str(len(body)))
                self.end_headers()
                if body:
                    self.wfile.write(body)
                return
            if method == "GET" and u.path == "/sync/file":
                # one allow-listed keeping file, raw, with its sha256 — a node re-hashes before it writes
                from .. import replicate as _rep
                name = (parse_qs(u.query).get("name", [""]) or [""])[0]
                offset = 0
                rng = (self.headers.get("range") or "").strip()
                if rng.startswith("bytes=") and rng.endswith("-") and rng[6:-1].isdigit():
                    offset = int(rng[6:-1])                       # "bytes=N-": resume a stalled pull from N
                blob = _rep.file_bytes(name, offset=offset)
                if blob is None:
                    return self._json(416 if offset else 404, {"error": "range not satisfiable", "code": "RANGE"}
                                      if offset else not_found(u.path))
                data, sha, total = blob
                self.send_response(206 if offset else 200)
                if offset:
                    self.send_header("content-range", f"bytes {offset}-{total - 1}/{total}")
                self.send_header("accept-ranges", "bytes")
                self.send_header("content-type", "application/x-ndjson; charset=utf-8" if name.endswith(".jsonl")
                                 else "application/json; charset=utf-8")
                self.send_header("x-sha256", sha)
                self.send_header("x-content-type-options", "nosniff")
                self.send_header("cache-control", "no-store")
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            if u.path == "/speak":  # optional voice ceiling — returns audio/mpeg, else 503 -> floor
                text = (parse_qs(u.query).get("text", [""]) or [""])[0]
                if method == "POST":
                    n = int(self.headers.get("content-length") or 0)
                    raw = self.rfile.read(n) if n else b""
                    try:
                        text = (json.loads(raw or b"{}") or {}).get("text", text)
                    except (ValueError, TypeError):
                        pass
                # THE PAID DOOR (2026-11-19). A cache hit costs nothing, so it stays public — every
                # line already paid for replays free, forever. A cache MISS is money, so it asks for
                # the operator by the same rule The Helm uses: the REAL socket peer + token, never
                # the spoofable X-Forwarded-For. A stranger meets the ordinary 503, which
                # site/speak.js already answers by speaking in the browser's own free voice — so the
                # page gains no new failure mode, only a plainer voice for an unwarmed line.
                from .. import voice as _voice
                from .keep import request_is_operator
                _peer = self.client_address[0] if self.client_address else ""
                _q = {k: v[0] for k, v in parse_qs(u.query).items()}
                if not _voice.may_synthesize(text, request_is_operator(_peer, self.headers, _q)):
                    return self._json(503, {"audio": False,
                                            "reason": "voice ceiling unavailable — use the browser floor"})
                res = _voice.speak(text)
                if not res:
                    return self._json(503, {"audio": False,
                                            "reason": "voice ceiling unavailable — use the browser floor"})
                audio, state = res
                self.send_response(200)
                self.send_header("content-type", "audio/mpeg")
                self.send_header("x-content-type-options", "nosniff")
                self.send_header("cache-control", "public, max-age=31536000, immutable")
                self.send_header("x-voice-cache", state)
                self.send_header("content-length", str(len(audio)))
                self.end_headers()
                self.wfile.write(audio)
                return
            # RETIRED PAGES — answered with where the content WENT.
            #
            # Both are 1.0 pages on narrowhighway.tv, and both were 404ing: 70 requests for
            # /daily.html and 63 for /hymns.html, every one of them with no referrer — bookmarks,
            # crawlers, and old indexes still asking. A 404 says "no such thing ever existed",
            # which is false. So each is sent to what actually holds its content now.
            #
            # The discipline is the one /canon.html breaks: a redirect must land on the thing that
            # was asked for. /canon.html?ref=X 301s to bible.html having dropped the ref, so the
            # reader arrives somewhere plausible and wrong. These two have real successors — 97
            # hymn cards on a shelf, and the daily card itself — so the redirect is honest.
            if method == "GET" and u.path == "/daily.html":
                # 302, never 301: today's card is a different card tomorrow, and a permanent
                # redirect would be cached in browsers pointing at one frozen day forever.
                c = corpus.daily(None)
                if c and c.get("id"):
                    return self._redirect(302, "/card/" + quote(str(c["id"]), safe=""))
                return self._json(404, {"error": "the keeping is empty"})
            if method == "GET" and u.path in _RETIRED:
                return self._redirect(301, _retire_to(u.path, u.query))
            # static site (GET only) for non-API paths, when a site dir is configured
            if method == "GET" and site is not None and u.path not in _API_GET_PATHS:
                # Domain Sort Part 2: family/teaching pages have moved to .org — 301 there (secular
                # only; the API routes above already ran, so agent endpoints never redirect).
                org = redirect_for(surface, u.path)
                if org is not None:
                    # one hop (2026-12-08): a bare /bible goes straight to the .org page's own address, not to
                    # .org's /bible, which would send it on to /bible.html
                    kept = one_address(site, u.path, u.query)
                    if kept is not None:
                        return self._redirect(301, CANONICAL_WITNESS + kept)
                    return self._redirect(301, org + (("?" + u.query) if u.query else ""))
                # one address per page (2026-12-08): a bare /x whose page is x.html is sent there
                kept = one_address(site, u.path, u.query)
                if kept is not None:
                    return self._redirect(301, kept)
                return self._static(u.path)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            body = None
            if method == "POST":
                n = int(self.headers.get("content-length") or 0)
                raw = self.rfile.read(n) if n else b""
                try:
                    body = json.loads(raw or b"{}")
                except (ValueError, TypeError, RecursionError):
                    # RecursionError: a deeply-nested JSON payload ([[[[…]]]]) — treat as an empty/invalid
                    # body so the handler returns a clean 400, never a 500 + traceback (red-team #5).
                    body = {}
            # The Gate carried across the conversation: a simple session flag set by the server when
            # /ask opens the door (Ask/Seek/Knock). Once open, the witness content is surfaced on
            # this reach too. Not an access secret — the gate opens on seeking; this only remembers it.
            session_gate_open = "nh_gate=open" in (self.headers.get("cookie") or "")
            # The keep operator decision — computed ONLY for the operator-gated workshop-drain routes,
            # from the REAL socket peer + keep token (never X-Forwarded-For; see keep.request_is_operator).
            operator = False
            if u.path in ("/workshop", "/workshop/status"):
                try:
                    from .keep import request_is_operator
                    peer_ip = self.client_address[0] if self.client_address else ""
                    operator = request_is_operator(peer_ip, self.headers, q)
                except Exception:  # noqa: BLE001 — a gate that errors is CLOSED, never open
                    operator = False
            status, payload = dispatch(method, u.path, q, body, config,
                                       session_gate_open=session_gate_open, operator=operator)
            extra = None
            if (u.path == "/ask" and isinstance(payload, dict) and payload.get("gate_open")
                    and not session_gate_open):
                extra = {"Set-Cookie": "nh_gate=open; Path=/; Max-Age=31536000; SameSite=Lax"}
            raw_h = raw_house_header(u.path, status, payload, q)   # a receipt's ending, beside it — never in it
            if raw_h:
                extra = dict(extra or {}, **raw_h)
            if isinstance(payload, dict) and isinstance(payload.get("_sse"), list):
                self._sse(status, payload["_sse"])      # the OpenAI door's streaming form
                return
            self._json(status, payload, extra)

        def _sse(self, status: int, chunks: list) -> None:
            """One-shot server-sent events: the whole reply in one chunk, then [DONE] — for clients that
            insist on `stream: true`. No chunked encoding: the body is complete, so it carries its length."""
            data = "".join(chunks).encode("utf-8")
            self.send_response(status)
            self.send_header("content-type", "text/event-stream; charset=utf-8")
            self.send_header("cache-control", "no-store")
            self.send_header("x-content-type-options", "nosniff")
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            self._do("GET")

        def do_POST(self) -> None:
            self._do("POST")

        def do_DELETE(self) -> None:
            self._do("DELETE")

        def do_HEAD(self) -> None:
            # Health checkers HEAD the MCP mounts (measured 2026-08-05: 501s from the server
            # class, which knows no do_HEAD). A reachable mount answers 204.
            # A page, a file, a card or a receipt answers HEAD as its GET would, without the body
            # (2026-12-10: link checkers and uptime monitors read our 501 as a dead site). An engine
            # route still refuses: its GET computes, and some keep what they find, which a HEAD must not.
            from urllib.parse import urlparse as _up
            p = _up(self.path).path
            if p == "/mcp" or p.startswith("/mcp/"):
                self.send_response(204)
                self.send_header("Allow", "POST, GET, DELETE")
                self.end_headers()
                return
            if head_is_a_page(p):
                out, self.wfile = self.wfile, _HeadersOnly(self.wfile)
                try:
                    self._do("GET")
                finally:
                    self.wfile = out
                return
            self.send_response(501)
            self.end_headers()

        def end_headers(self) -> None:
            # THE OPEN DOOR (CORS), added once for every response so the widest door is also the
            # DRY-est. This is a read/verify API with NO ambient credential: the one cookie, nh_gate,
            # is never sent cross-origin because we allow no credentials — so answering every origin
            # is safe. A third-party web app or browser-agent gets the secular, UNGATED reads (the
            # correct default — the witness surfaces only on the reader's OWN seeking, which needs the
            # same-origin cookie), and a WRITE still requires an Ed25519 signature, not a session.
            # `*` without credentials leaks nothing and unblocks every browser integrator.
            self.send_header("access-control-allow-origin", "*")
            self.send_header("access-control-expose-headers", "*")
            super().end_headers()

        def do_OPTIONS(self) -> None:
            # CORS preflight — the browser's question before it will let a page READ our JSON. Answer
            # 204 with the methods and request-headers we accept (content-type for JSON bodies; the
            # Mcp-* headers so a browser can also mount the remote MCP). end_headers() adds
            # Allow-Origin. Max-Age caches the answer so the preflight is paid once a day, not per call.
            self.send_response(204)
            self.send_header("access-control-allow-methods", "GET, POST, DELETE, OPTIONS")
            self.send_header("access-control-allow-headers",
                             "content-type, mcp-session-id, mcp-protocol-version, last-event-id")
            self.send_header("access-control-max-age", "86400")
            self.send_header("content-length", "0")
            self.end_headers()

        def log_message(self, *args) -> None:  # quiet
            pass

    class _QuietServer(ThreadingHTTPServer):
        def handle_error(self, request, client_address):
            pass  # no stderr tracebacks (info leak); handlers already return clean JSON 500s

    # Warm the heavy singletons at boot (behind their locks) so the first request skips the
    # ~5s corpus+graph build, and concurrent first-hits can't stampede it. Also pre-import the
    # heavy verify deps (sympy/scipy/numpy) so the FIRST heavy-domain verification never pays a
    # cold C-extension import inside the per-verification timeout (which could shed a TRUE claim
    # to a transient ERROR — errs safe, but a false negative). See derivation.warm().
    if warm:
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

    return _QuietServer((host, port), Handler)


def wants_a_page(path: str, accept: str) -> bool:
    """Whether a missing address was asked for as a page: a .html address, or a bare name asked for by a browser
    (its Accept names text/html). A program asking for a bare name, or a missing .js or .png, gets the JSON."""
    last = (path or "").rsplit("/", 1)[-1].lower()
    return last.endswith(".html") or ("." not in last and "text/html" in (accept or "").lower())


def render_missing_html(site, path: str) -> str:
    """The page a person meets at an address that holds nothing (2026-12-10: it was raw JSON, and what it
    suggested were retired addresses). Says so, offers the nearest pages that are really here, then the home."""
    import difflib
    asked = (path or "").strip("/")
    stem = asked.rsplit("/", 1)[-1].lower()
    stem = stem[:-5] if stem.endswith(".html") else stem
    here = sorted(p.stem for p in site.glob("*.html") if p.stem not in ("helm", "index", "steward"))
    near = difflib.get_close_matches(stem, here, n=3, cutoff=0.6) if stem else []
    offer = "".join(f"<li><a href=\"/{_esc(n)}.html\">{_esc(n)}</a></li>" for n in near)
    return _notfound_page("Page not found",
            "<h1>There is no page here</h1>"
            f"<p class=muted>Nothing is kept at <span class=mono>/{_esc(asked[:120])}</span>.</p>"
            + (f"<p>The nearest pages:</p><ul>{offer}</ul>" if offer else "")
            + "<p><a href=\"/desk.html#find\">Search the keeping</a> · <a href=\"/\">← Narrow Highway</a></p>")


def resolve_site_file(site, path: str):
    """Map a request path to a file under `site`, or None if there is none.

    Clean URLs (Matt, 2026-08-22 — "2 paths on everything"): `/golf` resolves to `golf.html`
    when the bare path names no file and carries no extension, so every page answers to BOTH its
    clean address and its old `/page.html` one — no forced redirect, whichever they type is served.
    Traversal-guarded: a resolved path that escapes `site` (`../`) returns None. Extensioned paths
    that miss (a stray `.css`) are NOT retried as `.html`. Pure and importable so the behaviour is
    unit-tested without warming the whole server (tests/test_clean_urls.py).
    """
    rel = path.lstrip("/") or "index.html"
    fp = (site / rel).resolve()
    if (not fp.is_file()) and "." not in rel.rsplit("/", 1)[-1]:
        alt = (site / (rel + ".html")).resolve()
        if alt.is_relative_to(site) and alt.is_file():
            fp = alt
    if not fp.is_relative_to(site) or not fp.is_file():
        return None
    return fp


def one_address(site, path: str, query: str = ""):
    """ONE ADDRESS PER PAGE (the owner, 2026-12-08, agreeing to the UX review's decision 4): the Location a bare
    clean path is sent to, or None when it is served as it is.

    Every page answered at both /x and /x.html since 2026-08-22, so one page had two addresses: shared, cached and
    counted twice. /x.html is the address kept, because it is the one in use: 113 links in the site, 185 in the
    engine's replies (ask's /desk.html#find among them), the sitemap and the canonical tags. A bare /x whose only
    file is x.html answers 301 to /x.html with its query kept, so whatever was typed or bookmarked still arrives.

    Not moved: /, a directory, a path with an extension, a path that is a file of its own, a path with no page,
    and a page whose .html address is itself retired. /tv.html is retired to narrowhighway.tv/, which serves /tv by
    a Caddy rewrite, so /tv keeps its clean address or the two would loop. API paths never reach here: the static
    branch runs only for paths that are not API routes."""
    rel = (path or "").lstrip("/")
    if not rel or rel.endswith("/"):
        return None
    last = rel.rsplit("/", 1)[-1]
    if "." in last:
        return None
    twin = "/" + rel + ".html"
    if twin in _RETIRED:
        return None
    fp = resolve_site_file(site, path)
    if fp is None or fp.name != last + ".html":
        return None
    return twin + (("?" + query) if query else "")


def home_for(surface: str, site, path: str) -> str:
    """The bare homepage, SORTED BY SURFACE (Matt, 2026-09-01: ".org should be up front religious; the
    .com should be more secular and obviously geared to computing and business — the current .com page
    is better suited for .org"). Two faces of one engine, each in its own language:
    - .com (secular): "/" serves concordance.html — the redesigned front door (Matt, 2026-09-21: "make
      it the front door"). A near-empty, centered page — "a guide to what is true" — with one box that
      takes ANYTHING and discerns what you brought (word · question · claim · verse), then answers from
      the live engine: found, checked, sealed, never generated. The manifesto that used to sit here
      (com.html — "a deterministic model of reality", the mechanism, the Atlas, the API door) moves
      BEHIND the door, reachable at /com.html and linked from the concordance footer ("the engine →").
    - .org (witness): "/" keeps index.html — the desk whose doors open on Scripture, wisdom, and the
      family, the foundation named plain. (A religious-forward .org pass is the next step.)
    Guarded on the file existing so a missing concordance.html falls back to the manifesto, then the
    desk, never a 500. Reversible: point this back at /com.html (or drop the branch) to restore."""
    # THE UNIFIED HERO (Matt, 2026-10-11: "the User experience is unified and we land immediately into our
    # hero."): BOTH faces now land in THE CONSOLE - the one augmented-Bible surface you can listen to, or
    # study to the inner workings of reality. One experience, reached by asking, not a menu. Guarded on the
    # file; falls back to the prior secular front door, then the desk (index.html), never a 500. Reversible:
    # drop the console branch to restore the two-home behaviour.
    if path in ("/", "/index.html"):
        # THE MVP FRONT DOOR (Matt, 2026-11-19: "the verifier core needs to be all that we have on
        # the landing. Everything else has no navigation. We keep it behind closed doors."). The
        # REACH face lands on the verifier and nothing else. Measured 2026-11-18, the buyer who
        # actually arrived is the agent builder: 77,981 /mcp calls from 2,950 distinct clients in
        # 30 days, against TWENTY /ask requests — so the landing speaks to them, in their terms,
        # with the endpoint on the page. The WITNESS face is untouched and still lands in the
        # Console; the family library is not moved, only unsignposted on .com. Guarded on the file
        # existing, so a missing verifier.html falls through to exactly the old behaviour.
        # Reversible: drop this branch and .com returns to the Console.
        # THE ONE DESK (the owner, 2026-12-07: "Yes, make it home"). The reach face lands on the desk: one box
        # that takes anything to `ask`, every answer drawn one way and ending in one next step, and below it
        # the five doors and every tool, read from the running engine. It leads with checking ("check it
        # before you rely on it") and names the MCP endpoint on the page, so the agent builder the landing of
        # 2026-11-19 spoke to still finds the door; the verifier is one of its tools. Guarded on the file:
        # with no desk.html the reach face lands on the verifier exactly as before. Reversible: drop this
        # branch. The witness face is untouched.
        # THE SWITCH IS A SETTING, NOT A DELETION (2026-12-08, the desk's review): deleting desk.html would also
        # break the links ask now hands out (/desk.html#find, #check) on both faces. NH_DESK_HOME=0 in the box's
        # .env (and a restart) puts the verifier back at / and leaves the desk where those links point.
        import os as _os
        desk_home = _os.environ.get("NH_DESK_HOME", "1").strip().lower() not in ("0", "false", "off", "no")
        if surface == "secular" and desk_home and resolve_site_file(site, "/desk.html"):
            return "/desk.html"
        if surface == "secular" and resolve_site_file(site, "/verifier.html"):
            return "/verifier.html"
        if resolve_site_file(site, "/console.html"):
            return "/console.html"
        if surface == "secular":
            if resolve_site_file(site, "/concordance.html"):
                return "/concordance.html"
            if resolve_site_file(site, "/com.html"):
                return "/com.html"
    return path


# Domain Sort Part 2 (Matt, 2026-08-24): the family / teaching / scripture HUMAN PAGES whose home is
# the .org witness. On the .com (secular) surface they 301 to their .org twin; .org serves them.
#
# ONLY HUMAN PAGES MOVE — agent endpoints never do, which the live surface bore out and pruned this
# set: characters, prophecy, harmony, timeline, backmatter, places, narratives, teachings, seeds,
# journal, steward all answer their clean URL with application/json — they are AGENT ENDPOINTS, not
# pages, so redirecting them would move the machine plane (forbidden). They correctly stay on .com;
# their family CONTENT is already surface-gated in the engine and rendered through the desk. What
# remains as a genuine static human page moving to .org is this short, verified list (each 200 on
# .org, each a real HTML page that 301s cleanly). Expand it only for pages that are actually served
# HTML, never a JSON route. (situations = crisis-first, stays everywhere; almanac/profile: later.)
MOVED_TO_ORG = frozenset({"bible", "read", "encyclopedia"})


def redirect_for(surface: str, path: str):
    """The .org home for a moved family/teaching page, or None. Pure and testable; the set is the
    sort. Reversible — remove a name and .com serves the page again."""
    if surface != "secular":
        return None
    base = path.strip("/").rsplit("/", 1)[-1]
    if base.endswith(".html"):
        base = base[:-5]
    if base in MOVED_TO_ORG:
        return "https://narrowhighway.org" + path
    return None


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
    import threading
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


# ── THE HOUSE ENDING on the web twins (2026-10-02, Matt: "keep going API") ─────────────────────
# A door's answer ends the same way on every door — a verdict or a card, the trail, a seal, ONE next
# step — whether it arrives through the agent catalog or its web twin. One wrapper around dispatch,
# so the handler, the tests and any other caller all see the same ending; nothing inside changes.
_dispatch_core = dispatch


def dispatch(method, path, query, body, config, session_gate_open=False, operator=False):  # noqa: F811 — the wrapped door
    # the SAME signature as the core (callers pass the flags positionally — CI caught **kw swallowing none)
    status, payload = _dispatch_core(method, path, query, body, config, session_gate_open, operator)
    if status == 200 and isinstance(payload, dict) and "error" not in payload:
        from .. import doors as _doors
        tool = _doors.DOOR_ROUTES.get(path)
        if tool and path not in _doors.RAW_ROUTES:   # a receipt is served as sealed — its ending rides in a header
            # the request is the query and, for a POST, the body: /ask's words come in the body, and the next step that
            # carries them forward said text: "" here while the same question at /mcp carried them (2026-12-10)
            asked = {**(query if isinstance(query, dict) else {}), **(body if isinstance(body, dict) else {})}
            payload = dict(payload, house=_doors.house(tool, payload, asked))
    return status, payload


def raw_house_header(path, status, payload, query) -> Optional[Dict[str, str]]:
    """The house ending for a RAW route (doors.RAW_ROUTES), as a response header instead of a key.

    The body of GET /seal is the sealed record byte for byte, so tools/verify_seal.py can re-check it
    unchanged; the door's one next step travels beside it as X-NH-House (ASCII JSON — header-safe)."""
    import json
    from .. import doors as _doors
    if path not in _doors.RAW_ROUTES or status != 200 or not isinstance(payload, dict) or "error" in payload:
        return None
    tool = _doors.DOOR_ROUTES.get(path)
    if not tool:
        return None
    h = _doors.house(tool, payload, query if isinstance(query, dict) else None)
    return {"X-NH-House": json.dumps(h, ensure_ascii=True, separators=(",", ":"))}
