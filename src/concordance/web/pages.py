"""The pages the engine draws itself: a receipt, a badge, a card, the sitemap, and the page for a missing page."""
from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from .. import corpus
from .addresses import CANONICAL_HOST, CANONICAL_WITNESS, sitemap_pages
from .shared import unchecked_live


def esc(s: Any) -> str:
    return (str("" if s is None else s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def safe_url(u: Any) -> str:
    """Allowlist URL schemes before a value reaches an href/src — blocks javascript:, data:,
    vbscript: and other script-executing schemes. Returns "" for anything not clearly safe.
    esc handles the quote/angle-bracket context; this handles the URL-scheme context."""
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


def site_header(nav_inner: str) -> str:
    """The brand + nav header bar. `nav_inner` is the page-appropriate set of <a> links."""
    return ("<header class=site><div class=wrap style=\"padding:.9rem 1.2rem;display:flex;"
            "justify-content:space-between;align-items:center\"><a class=brand href=/>Narrow"
            f"<span class=road>Highway</span></a><nav class=site>{nav_inner}</nav></div></header>")


def _notfound_page(title: str, body_html: str) -> str:
    """A 404 page: the shared head + a noindex meta + a minimal body. `title`/`body_html` pre-escaped."""
    return (f"{_HEAD}<title>{title} — Narrow Highway</title><meta name=robots content=noindex>"
            f"</head><body><main class=wrap>{body_html}</main></body></html>")


def render_seal_html(content_hash: str, record: Optional[Dict[str, Any]]) -> Tuple[int, str]:
    """Server-render a sealed receipt as a crawlable, citable HTML page (data in the markup,
    not client-JS) so search engines and LLMs can read + cite a verification. (status, html)."""
    short = esc((content_hash or "")[:16])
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
    label = {"PASS": "✓ HOLDS", "REJECT": "✗ BROKEN", "QUARANTINE": "◷ INCOMPLETE"}.get(overall, esc(overall))
    rows = []
    for v in record.get("verifier_results", []):
        claim = esc((v.get("data") or {}).get("claim") or v.get("name") or "")
        rows.append(f"<div class=result><span class=s>{esc(v.get('status', ''))}</span> "
                    f"<span class=t>{claim}</span><div class=trail>{esc(v.get('detail', ''))}</div></div>")
    trail_html = "".join(rows) or "<p class=muted>(no verifier trail)</p>"
    gates = ", ".join(f"{esc(g.get('gate'))}:{esc(g.get('status'))}" for g in record.get("gate_results", []))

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
                f"<span class=t>{esc(a.get('fingerprint') or (a.get('pubkey') or '')[:16])}</span>"
                f"<div class=trail>{esc(a.get('detail') or '')}</div></div>"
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
    desc = (f"A re-checkable verification receipt — verdict {esc(overall)}, sealed {short}. "
            f"Narrow Highway: every answer is a receipt, not 'trust me'.")
    html = (f"{head}<title>Receipt {short}… · {label} · Narrow Highway</title>"
            f"<meta name=description content=\"{desc}\">"
            f"<meta property=\"og:title\" content=\"Verification receipt · {label}\">"
            f"<meta property=\"og:description\" content=\"{desc}\">"
            f"<link rel=canonical href=\"{CANONICAL_WITNESS}/s/{esc(content_hash)}\">"
            f"<meta property=\"og:type\" content=article>"
            f"<meta name=\"twitter:card\" content=\"summary\"></head><body>"
            f"{site_header('<a href=/checkit.html>Verify</a><a href=/proof.html>Seal</a>')}<main class=wrap>"
            f"<h1>The receipt</h1><div class=\"verdict {vcls}\" style=\"font-size:1.4rem\">{label}</div>"
            f"<p class=lede>A permanent, tamper-evident record of a verification. The content hash IS "
            f"the proof — re-fetch it and the bytes must match, or it is not this record.</p>"
            f"<section><h2>Worked trail</h2>{trail_html}</section>"
            f"{witness_html}"
            f"<section class=card><div class=muted style=\"font-size:.8rem\">gates</div>"
            f"<div class=mono>{gates}</div><div class=muted style=\"font-size:.8rem;margin-top:.5rem\">"
            f"content hash (the seal)</div><div class=mono style=\"word-break:break-all\">{esc(content_hash)}</div>"
            f"<p style=\"margin-top:.6rem\"><a href=\"/seal?hash={esc(content_hash)}\">raw JSON ↗</a> · "
            f"re-check: <span class=mono>GET /seal?hash={short}…</span></p></section>"
            f"<footer class=site><p>Every answer is a receipt, not \"trust me.\" The engine verifies; "
            f"it does not generate the answer. <a href=/>Narrow Highway →</a></p></footer></main></body></html>")
    return 200, html


def render_badge_html(badge_hash: str, verify_result: Optional[Dict[str, Any]]) -> Tuple[int, str]:
    """Server-render a badge as a crawlable, citable HTML page (data in the markup) — MIRRORS
    render_seal_html. A badge points at N seals that STILL STAND; the page states EXACTLY N (the
    result's own copy, VERBATIM — no competency noun) and links each sealed check to its /s/<hash>
    seal page so anyone can re-check the evidence. (status, html)."""
    short = esc((badge_hash or "")[:16])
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
    copy = esc(verify_result.get("copy") or "")   # the result's own copy — VERBATIM, no competency noun
    title = esc(verify_result.get("title") or "")
    rows = []
    for h in verify_result.get("sealed_checks", []):
        hs = esc(str(h))
        hshort = esc(str(h)[:16])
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
            f"{site_header('<a href=/checkit.html>Verify</a><a href=/proof.html>Seal</a>')}<main class=wrap>"
            f"<h1>{esc(heading)}</h1><div class=\"verdict holds\" style=\"font-size:1.4rem\">{copy}</div>"
            f"<p class=lede>A badge is a receipt you OWN. It claims no mastery, skill, or level — only "
            f"that {esc(str(n))} sealed verifications still stand when you re-check them. The evidence "
            f"is the seals below; re-fetch any one and its bytes must match, or it does not count.</p>"
            f"<section><h2>Sealed checks ({esc(str(n))})</h2>{checks_html}</section>"
            f"<section class=card><div class=muted style=\"font-size:.8rem\">badge hash (content address)</div>"
            f"<div class=mono style=\"word-break:break-all\">{esc(badge_hash)}</div>"
            f"<p style=\"margin-top:.6rem\"><a href=\"/badges?hash={esc(badge_hash)}\">raw JSON ↗</a> · "
            f"re-check: <span class=mono>GET /badges?hash={short}…</span></p></section>"
            f"<footer class=site><p>A badge reports, re-checkably, how many verifications you sealed — "
            f"nothing about how good you are. Success is needing the tool less (John 3:30). "
            f"<a href=/>Narrow Highway →</a></p></footer></main></body></html>")
    return 200, html


def render_card_html(card_id: str, card: Optional[Dict[str, Any]]) -> Tuple[int, str]:
    """Server-render a keeping card as a crawlable, citable HTML page (data IN the markup, not
    client-JS) — MIRRORS render_seal_html. The first artifact of 2.0 standing alone: only FOUND
    fields render (title, body, the cited source line) — cite-fair, generate nothing. Carries a
    canonical link, description + og tags, a schema.org CreativeWork (with citation) JSON-LD, and a
    cross-link to /search. 404 page carries meta robots noindex. (status, html)."""
    import json as _json
    short = esc((card_id or "")[:24])
    head = _HEAD
    if card is None:
        html = _notfound_page("Card not found",
                f"<h1>No such record</h1>"
                f"<p class=muted>No card matches <span class=mono>{short}</span> in the keeping.</p>"
                f"<p><a href=/search>← Search the keeping</a></p>")
        return 404, html
    title = esc(card.get("title") or card_id)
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
        body_html = "".join(f"<p>{esc(p)}</p>" for p in body_txt.split("\n\n") if p.strip())
    else:
        body_html = f"<p>{esc(body_txt)}</p>" if body_txt else ""
    src = card.get("source") or {}
    src_ref = str(src.get("ref") or "").strip()
    src_label = str(src.get("label") or "").strip()
    src_url = safe_url(src.get("url"))  # scheme-allowlisted — no javascript:/data: into href
    # The cited source line — cite-fair: render only what is found, generate nothing.
    cite_bits = []
    if src_label:
        cite_bits.append(esc(src_label))
    if src_ref:
        cite_bits.append(esc(src_ref))
    cite_text = " · ".join(cite_bits)
    if cite_text and src_url:
        source_html = (f"<div class=muted style=\"font-size:.8rem\">source</div>"
                       f"<div><a href=\"{esc(src_url)}\">{cite_text} ↗</a></div>")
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
            f"<a href=\"/reader.html?card={esc(card_id)}\" "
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
    canonical = f"{CANONICAL_HOST}/card/{esc(card_id)}"
    # ── THE OVERLAY + THE ADJOINING CARDS ────────────────────────────────────────────────────
    # The owner, 2026-07-30: "Add an overlay for each card when it is pulled by a human. Links to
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
                   f"{esc(' · '.join(bits))}</p>")
    # THE OPEN QUESTION, PUT TO THE READER WHO ACTUALLY OPENED THIS CARD (the owner, 2026-08-01: "you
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
        _ask = unchecked_live(card_id, _ask)
        _links = " · ".join(
            f"<a href=\"{esc(_ask['answers'][v])}\">{esc(label)}</a>"
            for v, label in (("holds", "Yes, it holds"), ("wrong", "No, this is wrong"),
                             ("unsure", "I'm not sure")))
        _src = _ask.get("source") or {}
        _cite = esc(str(_src.get("label") or ""))
        if _src.get("url"):
            _cite = f"<a href=\"{esc(str(_src['url']))}\" rel=nofollow>{_cite}</a>"
        unchecked_block = (
            "<div style=\"border:1px solid #d8cfa8;background:#fbf8ee;padding:.7rem .85rem;"
            "margin:.8rem 0;border-radius:3px\">"
            f"<p style=\"margin:0 0 .35rem;font-weight:600\">{esc(_ask['headline'])}</p>"
            f"<p class=muted style=\"margin:0 0 .45rem;font-size:.82rem\">{esc(_ask['question'])}</p>"
            + (f"<p class=muted style=\"margin:0 0 .45rem;font-size:.78rem\">Source: {_cite}</p>"
               if _cite else "")
            + f"<p style=\"margin:0 0 .3rem;font-size:.85rem\">{_links}</p>"
            f"<p class=muted style=\"margin:0;font-size:.72rem\">{esc(_ask['note'])}</p>"
            "</div>")

    adjoining = ""
    if _nb:
        rows = "".join(
            f"<li style=\"margin:.28rem 0\">"
            f"<span class=muted style=\"font-size:.72rem\">{esc(n['relationship'])} →</span> "
            f"<a href=\"{esc(n['href'])}\">{esc(n['title'] or n['id'])}</a>"
            + (f" <span class=muted style=\"font-size:.72rem\">— {esc(n['why'][:90])}</span>"
               if n.get("why") else "")
            + "</li>"
            for n in _nb)
        adjoining = (f"<section class=card style=\"margin-top:1rem\">"
                     f"<div class=muted style=\"font-size:.8rem\">adjoining cards</div>"
                     f"<ul style=\"list-style:none;padding-left:0;margin:.4rem 0 0\">{rows}</ul>"
                     f"</section>")
    desc = esc((body_txt or (card.get("title") or ""))[:200])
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
    # A script's text is not unescaped by its reader: HTML entities here made every card's data unreadable JSON. "<" as a
    # JSON escape keeps it JSON, and no title can close the element.
    ld_json = _json.dumps(ld, ensure_ascii=False).replace("<", "\\u003c")
    related = (f"<p style=\"margin-top:.6rem\"><a href=\"/search?q={esc((card.get('title') or '')[:60])}\">"
               f"related in the keeping ↗</a>")
    if seal_hash:
        related += f" · <a href=\"/s/{esc(seal_hash)}\">its seal ↗</a>"
    related += f" · <a href=\"/card?id={esc(card_id)}\">raw JSON ↗</a></p>"
    html = (f"{head}<title>{title} · Narrow Highway</title>"
            f"<link rel=canonical href=\"{canonical}\">"
            f"<meta name=description content=\"{desc}\">"
            f"<meta property=\"og:title\" content=\"{title}\">"
            f"<meta property=\"og:description\" content=\"{desc}\">"
            f"<meta property=\"og:type\" content=article>"
            f"<meta property=\"og:url\" content=\"{canonical}\">"
            f"<meta name=\"twitter:card\" content=\"summary\">"
            f"<script type=\"application/ld+json\">{ld_json}</script></head><body>"
            f"{site_header('<a href=/search>Search</a><a href=/checkit.html>Verify</a>')}<main class=wrap>"
            # THE INVITATION (the owner, 2026-08-01: "Imagine this is the only site someone has.").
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
            f"<div class=mono style=\"word-break:break-all\">{esc(card_id)}</div>"
            f"<div class=muted style=\"font-size:.8rem;margin-top:.5rem\">address</div>"
            f"<div class=mono style=\"word-break:break-all\" title=\"{esc(_addr_unplaced or 'a pure function of the fields this card carries — derived, never assigned')}\">{esc(_addr)}</div>"
            f"{related}</section>"
            f"{adjoining}"
            # Local connection-graph — progressive enhancement (hidden until JS finds a real
            # neighborhood, so the crawlable page stands alone). Each edge links to its seal.
            f"<section class=card id=nhconn data-cid=\"{esc(card_id)}\" style=\"margin-top:1rem;display:none\">"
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
            # Steward to call out for more information and expand" (the owner, 2026-08-01). One dumb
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


def render_missing_html(site, path: str) -> str:
    """The page a person meets at an address that holds nothing (2026-12-10: it was raw JSON, and what it
    suggested were retired addresses). Says so, offers the nearest pages that are really here, then the home."""
    import difflib
    asked = (path or "").strip("/")
    stem = asked.rsplit("/", 1)[-1].lower()
    stem = stem[:-5] if stem.endswith(".html") else stem
    here = sorted(p.stem for p in site.glob("*.html") if p.stem not in ("helm", "index", "steward"))
    near = difflib.get_close_matches(stem, here, n=3, cutoff=0.6) if stem else []
    offer = "".join(f"<li><a href=\"/{esc(n)}.html\">{esc(n)}</a></li>" for n in near)
    return _notfound_page("Page not found",
            "<h1>There is no page here</h1>"
            f"<p class=muted>Nothing is kept at <span class=mono>/{esc(asked[:120])}</span>.</p>"
            + (f"<p>The nearest pages:</p><ul>{offer}</ul>" if offer else "")
            + "<p><a href=\"/desk.html#find\">Search the keeping</a> · <a href=\"/\">← Narrow Highway</a></p>")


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
    rows = "\n".join(f"  <url><loc>{esc(u)}</loc></url>" for u in urls)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            f"{rows}\n</urlset>\n")
