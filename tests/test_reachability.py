"""Reachability — a capability nobody can reach is not shipped.

GAPS.md G4, measured 2026-07-29: 51 of 140 API routes were referenced by no page at all, and 8
pages (including `mesh.html`, a V1 capstone) were linked from nowhere. Correct server-side and
invisible to the person is the failure this project has hit more than any other — five times in
one night in July, and this was the sixth shape of it.

So reachability becomes a gate, with the same shape as the route goldens: every route is either
REACHED by a page or DECLARED agent-only; every page is either LINKED from another page or
DECLARED deliberately unlisted. Both declarations live here, in the open, with reasons — so the
next person adding a route has to say which it is, and drift fails loudly instead of quietly
burying the work.

Runnable with pytest OR directly.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import pytest  # noqa: E402

SITE = ROOT / "site"

# Routes that exist for AGENTS and machines, not for a page. Each is reachable through the MCP
# tool surface, llms.txt, or a documented HTTP call — a human page would add nothing.
AGENT_ONLY = {
    # Matt's books (2026-12-16): novel.html reads /novel, /novel/read and /novel/ask; the statement and word doors are
    # the bank and vocabulary themselves, for agents and later pages
    "/novel/statements", "/novel/word",
    # THE CUT of 2026-08-05 (lever 5): these routes' pages were retired — 31 pages earned
    # fewer than 12 human visits in a week while agents kept calling the ROUTES (MCP tools
    # map onto many). The features remain as agent/API surface; humans reach the substance
    # through the desk, the card pages, and search.
    "/apothecary/propose", "/backmatter", "/codex/artifact", "/codex/connections",
    "/codex/scripture", "/codex/themes", "/codex/verify", "/commons", "/curate",
    "/curate/queue", "/curate/signable", "/deck", "/deck/open", "/decks", "/drop", "/drop/signable",
    "/formation", "/formation/help", "/formation/kinds", "/group", "/group/contribute",
    "/group/join", "/groups", "/journal/dates", "/mesh/door", "/mesh/inbox", "/mesh/invite",
    "/mesh/link", "/mesh/map", "/mesh/node", "/mesh/post", "/mesh/redeem", "/narratives",
    "/places", "/push/key", "/push/subscribe", "/shelf", "/steward/budget",
    "/steward/cost-destroyed", "/study", "/study_find", "/teachings", "/thread/verify",
    "/threads",      # refuses (403) and says where one's own conversations come from; the offline worker named it until 2026-12-10
    "/want", "/works/artifact", "/works/verify",
    # FORAGE (2026-10-11): /papers searches current theories across all domains (OpenAlex) for a
    # structural fit to an open want — the research loop's agent/operator endpoint, not a page's.
    "/papers",
    "/health",
    # THE OPENAI-COMPATIBLE DOOR (2026-10-03): a client's door, not a page's — announced in llms.txt
    "/v1/chat/completions", "/v1/models",
    # A readiness probe for the voice faculty (ceiling ElevenLabs vs. sovereign floor) — read by the
    # console's own script and by operators checking the voice is up, not a page a reader visits.
    "/speak/health",
    # THE BIBLES BY LANGUAGE (2026-10-04, Lighthouse 1.0 integrated): the catalogue a client reads
    # before asking /passage?lang=; the reader page passes lang through, the list is the agent's.
    "/languages",
    # EVERY COPY IS WHOLE (Gen 3 · 1): a node's doors, read by `python -m concordance sync`, never by a page
    "/sync/manifest", "/sync/ledger", "/sync/file",
    # VERIFIERS AS DATA (Gen 3 · 2): the spec catalogue, read by agents and the operator's tool
    "/specs",
    # THE TICK STICK (2026-10-05): read by agents and the operator's tool; a page comes with the first stick
    "/sticks", "/stick", "/tick",
    # THE STATUS DOOR (2026-11-25): an agent/API read - the verify door carries the same answer for a page
    # The verse a word appears in: the Check page's own word view called it until that page handed its box to the
    # desk (2026-12-09, the UX review's finding 2); a reader now reaches the substance through the desk's ask.
    "/scripture_for",
    "/status",
    # THE STICK RE-CHECK (2026-11-25): read by the nightly live assay and the deploy gate, not by a page
    "/sticks/recheck",
    # CHAINS / FLOORS / CONNECTIONS (2026-10-07): an agent/API read — walk a lineage, find where two chains meet
    "/chains",
    # The six MCP profile mounts (task #123): an agent's client mounts one plane by URL;
    # a human page linking them would be a door drawn for someone who cannot walk through it.
    # The full /mcp is documented on the connect page; the profiles are documented beside it.
    "/mcp/core", "/mcp/library", "/mcp/sovereign", "/mcp/coach", "/mcp/witness", "/mcp/community",
    # The clock. An agent's own 'today' is its training cutoff — months stale — so this is the
    # correction an AGENT needs; a human reader has a wall clock and a phone. The MCP `now` tool
    # is the primary door; this route is the same reading over plain HTTP for scripts and
    # connectors that speak REST rather than MCP.
    "/now",
    # No page links this and none should: it is an OPERATOR instrument, read by a
    # person deciding an architecture, not a reader looking something up. Declared
    # rather than quietly exempted — an undeclared door is how a registry rots.
    "/health/memory",
    "/capabilities", "/identity/create", "/identity/describe",
    # /activity.json powers the /live.html "under the hood" ledger via fetch()
    # (the AST auditor reads only literal links, not fetch strings) — a data
    # endpoint, not a page a human navigates TO. The human surface is /live.html.
    "/activity.json",
    # /build.json is deployment provenance (red team R-14) — protocol + profiles +
    # tool_catalog_hash a reviewer compares to the repo; a data endpoint, not a page.
    "/build.json",
    "/identity/fingerprint", "/identity/verify", "/attest", "/self-attest",
    "/bind", "/bind/challenge", "/consent", "/consent/signable", "/consent/revoke",
    "/connect/event", "/moderation/signable", "/derivation/verify", "/grid",
    "/grid/dimension", "/locate", "/resolve", "/route", "/path", "/inlet", "/land",
    "/defer", "/fork", "/returns", "/steward/ask", "/mesh/tend", "/mesh/signable",
    "/push/unsubscribe", "/study/export", "/study/import", "/card/connections",
    "/cards/for-the-group", "/decks/predict", "/thread/digest", "/thread/lineage",
    "/thread/recall", "/thread/recalled", "/threads/search", "/word_occurrences",
    # /dictionary, /thesaurus and /pronounce are reference-section lookup APIs (single word ->
    # definitions / synonyms / phonetics), the data twins of the `define`, `thesaurus` and `pronounce`
    # agent tools — data endpoints, not pages a human navigates TO. All three are documented in
    # site/llms.txt; the human doors are the reference shelf and search.
    "/dictionary", "/thesaurus", "/lookup", "/find_verifier",
    # THE LIVING COMMUNITY's callable faces (2026-09-26): /faces lists the life-domain servants and
    # /face consults one (composes verifiers + shelves + discernment) — an agent's door, reached
    # through the MCP tools; a human reaches the same servants through the desk and the halls.
    # /recombine speaks from the keeping by recombining found clauses — the discern/ask flow's
    # instrument, not a page. /byom is the gated external-worker door (default OFF; 403 until an
    # operator enables it) — a page linking it would be a door drawn shut. /place + /place/signable
    # are the catalogue's signed two-step write (keep the card, not the file) — driven by a
    # contributor's agent or script with content it already hosts, never a public <a href>.
    "/faces", "/face", "/recombine", "/byom", "/place", "/place/signable",
    "/works/item", "/library/health", "/growth", "/daily", "/pronounce", "/book",
    "/badges", "/archetype", "/archetypes", "/archetypes/match", "/coach/guidance",
    "/chess", "/report", "/block",
    # The open-question pair (Matt, 2026-08-01: "you ask the first person that recalls the cards
    # to verify them"). `/unchecked` is the standing ledger — a Steward instrument, same shape as
    # `/wants`. `/unchecked/answer` IS reader-facing and is NOT quietly exempt: it is linked as a
    # real <a href> from every engine-written card page, which api.render_card_html builds at
    # request time. This checker reads static markup only (site/*.html, site/*.js), so it cannot
    # see a server-rendered link — the limit is in the instrument, not in the door, and saying so
    # here is the point of declaring rather than exempting. tests/test_unchecked_route.py holds
    # the link itself, by rendering the page and asserting the href is in the HTML.
    "/unchecked", "/unchecked/answer",
    "/wants",   # the desiderata ledger — read by the Steward's rounds and the mint; humans reach
                # the WRITE side (/want) from the empty-search offer and the card flag

    # Verification / keeping surfaces no page links, by design: /witness is the Cloud of Witnesses' voice
    # (public-domain, attributed) reached by agents and the discern flow; /context/run is the node-local
    # context loop, gated by CONCORDANCE_SOVEREIGN_NODE (403 on the shared box); /kernel + /kernel/gate run
    # a proposed state-change through the invariant lattice; /playbook/signable + /playbook/submit are the
    # Playbook's signed two-step write. All agent/API surface, not a human page.
    "/witness", "/context/run", "/kernel", "/kernel/gate", "/playbook/signable", "/playbook/submit",
    # THE WORKSHOP drain (2026-09-23) — /workshop/status marks progress (in_progress/done/declined),
    # reached only by the agent draining the queue. The filing side (/workshop, /workshop/signable) IS
    # referenced by improve.html, so only the drain-status endpoint is declared agent-only here.
    "/workshop/status",
    # THE FIVE DOORS (2026-10-02): improve.html (the operator's filing desk, the only page that linked the
    # signed filing step) is retired into workshop.html; the signable is the agent/script half of the
    # write — a contributor's tool signs and submits it — never a public <a href>.
    "/workshop/signable",

    # THE PERSONAL KEEPING FLOW, write side: /journal keeps the day's ideas/writings, and /days counts
    # your time + concentration from the conversations THIS BROWSER holds — both POSTed with data the
    # client already carries (a note; a roster of thread ids that must stay out of a query string), so
    # they are driven by the coach/keeping flow acting for the person, never a public <a href>. Their
    # human dashboards (a "your days" glance, a journal surface) are future standalone projects; the
    # endpoints stand ready for them. Sibling /journal/dates is already declared above.
    "/days", "/journal",

    # THE WALK + COACH flow, agent/API side (2026-10-06): /lead is THE LEAD conductor (a situation in, the
    # discerned biblical type + tool + technique + strategy out — the HTTP twin of the WALK door's ask/
    # discern/coach_next tools); /trajectory is the outcome ledger (success guides, failure narrows — posted
    # by the coach flow, read back by it). Both agent/API surface, not a human page.
    "/lead", "/trajectory",
    # THE CONDUCTOR'S SHOP CALC DOOR, agent/API side (2026-10-06): /conductor/manufacture routes an
    # engineering claim + its MFG numbers through the manufacturing verifier -> seal -> ledger (the HTTP
    # twin of the `manufacture` MCP tool). Reached by a shop agent, never a public <a href>.
    "/conductor/manufacture",
    # PROFESSIONS OF FAITH, agent/API side (2026-10-06): /profess seals a profession, /profession/witness
    # bears witness (two-or-three, Deut 19:15), /profession reads one + its witnesses + the lineage to
    # Polycarp. Reached by agents (and the MCP tools profess/witness_profession/profession) and the mesh
    # confession flow, never a public <a href>.
    "/profess", "/profession", "/profession/witness",

    # THE COMMONS: nothing here is agent-only any more. C1b declared the six shelf routes on this
    # list with a promise that `shelf.html` would land in C1c and they would come off it — C1c
    # landed, and they came off. That is what the declaration was for.
}

# Pages reachable by design without an in-site link: entered by URL, by QR, by an app shell,
# or deliberately quiet. Named so "unlinked" is a decision, never an accident.
UNLISTED_PAGES = {
    "novel.html",         # Matt's books, read aloud and talked through (2026-12-16): a book answers the operator alone until he seeds it public, so no public page links it; reached by direct URL (?book=)
    "coach.html",         # Coach (the audio-native desk; internal codename console) — reached by voice / direct URL / home-screen install, an E-Ink-first tool, not a page on the public witness nav
    "tv.html",            # narrowhighway.tv (the museum/broadcast shell) — reached by direct URL / the .tv domain, curated to what the viewer seeks, not a page on the witness nav
    "helm.html",          # THE HELM — the operator's panel (the vacuum-tube computer, live + on trend), noindex; renamed from bridge.html 2026-11-22 because "bridge" already meant a thing that joins two things in four other places; reached by direct URL, token-gated, and /keep* + /bridge* still open it
    "steward.html",       # the Steward's instrument (budget, rounds, cost-destroyed) — plumbing in the five-doors map (2026-10-02); documented on connect.html, never a reader's door
    "crossrefs.html",     # a cross-reference reference surface — reached by direct URL, not on the public nav (pre-existing orphan, declared 2026-10-15)
    "profile.html",       # the opt-in sovereign keeping (ez-login) — reached by direct URL / the keeping flow, not the public nav
    "reader.html",        # the tortoise reader (the whole PD source on demand) — reached from search-result "read it" buttons and ?find= deep links, a contextual reader, not a page on the nav
    "golf.html",          # Gate Golf — the founder's N=1 instrument (NarrowFairway), a self-contained offline tool; reached by direct URL / home-screen install, not the public nav
    "grappling.html",     # Grappling — the grappling/MMA hall (internal codename tatami), the same engine as golf.html applied to fight sports; a self-contained offline tool reached by direct URL / home-screen install, not the public nav
    "music.html",         # Music — the instrument-practice hall (mandolin/guitar/fiddle…), the same engine as golf.html applied to practice; a self-contained offline tool reached by direct URL / home-screen install and from the Halls, not the public nav
    "provision.html",     # Provision — the work/livelihood hall (ship-rate, the stall, the Masters flywheel), the same engine as golf.html applied to a man's work; a self-contained offline tool reached by direct URL / home-screen install and from the Halls, not the public nav
    "wisdom.html",        # Wisdom — the Scripture/crown hall (Treasure/Understand/Live); treasure + live are offline localStorage, Understand fetches the scripture-depth API (/passage, /cross_refs, /original, /commentary, /word_study); reached by direct URL / home-screen install and from the Halls, not the public nav
    "workshop.html",      # Workshop — the contributor front (help build it): fetches the want-list (GET /wants) as the board, POST /want to name a gap, explains the content/build fronts and the gate; reached by direct URL and from the Halls, not the public nav
    "halls.html",         # The Halls — the lobby that lists the halls (golf, grappling, and what's coming); reached by direct URL, a front door for the instruments line, not the main witness-site nav
    "checkit.html",       # the .com efficiency front door (the working auditor) — the pending homepage per the Domain Sort; reached at /checkit during review, and served at / on the secular surface once the flip lands
    "com.html",           # the LIVE .com homepage — served at / on the secular surface by home_for() (the Domain Sort flip landed), so a human reaches it as the domain root, never a /com.html <a href>. The static link-checker reads html hrefs only and cannot see surface routing — the same limit as checkit.html/about.html. Its own footer now links the steward.
    "about.html",         # the confession, whole (Domain Sort: the declaration lives at /about + /identity). Linked from checkit.html's footer as the CLEAN url /about, which the static link-checker (html hrefs only) cannot see — hence declared, same limit as /unchecked/answer
    "playbook.html",      # the Playbook surface — operator/agent authoring, not the public nav
    "plow.html",          # the Plow surface — an operator instrument, not the public nav
    # THE UNIFIED HERO (2026-10-11): console.html is served at / by home_for() on BOTH faces (the domain
    # root — surface routing the static link-checker cannot see). helm.html is the same case and is
    # declared above: the handler's _helm serves it for /helm*, /keep* and /bridge* (no keep.html or bridge.html
    # file — see test_retired_pages), so it is never a nav <a href> either, same limit as com.html.
    # (It was listed twice until 2026-11-22; a set hid the duplicate.)
    "console.html",
    # THE MVP FRONT DOOR (2026-11-19): verifier.html was served at / on the REACH face by home_for().
    # Since 2026-12-07 the desk is served there and verifier.html is its fallback (and its own address);
    # never a nav <a href>, so the static link-checker cannot see it, the same limit as com.html.
    "verifier.html",
}


def _pages():
    return sorted(p for p in SITE.glob("*.html"))


def _all_markup():
    """Pages AND scripts. The first run of this check read only `*.html` and reported 51
    unreachable routes and 8 orphan pages — but most routes are called from scripts, and
    `nh-tools.js` IS a reachability surface (the Everything palette). Measuring the wrong
    surface manufactures findings: check the check first."""
    return "\n".join(p.read_text(encoding="utf-8", errors="ignore")
                     for p in _pages() + sorted(SITE.glob("*.js")))


def _palette():
    """The Everything palette (Ctrl-K) — a page listed there is reachable from every page."""
    js = SITE / "nh-tools.js"
    if not js.exists():
        return set()
    return set(re.findall(r"h: '/([a-z0-9_-]+\.html)", js.read_text(encoding="utf-8")))


def _spine():
    """The shell bar (shell.js): its five doors and each door's rooms are drawn on every page that loads it,
    written as object literals (`href: "/bible.html"`), which the `href="..."` reading cannot see. Since
    2026-12-08 the rooms ARE the menus eleven pages used to carry, so a page linked only there is linked."""
    js = SITE / "shell.js"
    if not js.exists():
        return set()
    return set(re.findall(r'href: "/([a-z0-9_-]+\.html)', js.read_text(encoding="utf-8")))


def test_every_api_route_is_reachable_or_declared_agent_only():
    from concordance.web import api
    markup = _all_markup()
    unreachable = []
    for r in api.ROUTES:
        path = r["path"]
        if path in AGENT_ONLY or path.startswith("/s/"):
            continue
        # A retired path is unlinked ON PURPOSE — it catches inbound links we do not control and
        # forwards them. Requiring a page to link it would put a tombstone in the navigation.
        if r.get("retired"):
            continue
        if path not in markup:
            unreachable.append(path)
    assert not unreachable, (
        "routes no page can reach — add them to a page, or declare them in AGENT_ONLY with a "
        "reason: " + ", ".join(sorted(unreachable)))


def test_agent_only_declarations_are_real_routes():
    """A stale declaration would silently excuse a route that no longer exists — and worse,
    would let a NEW route inherit an old exemption by name."""
    from concordance.web import api
    live = {r["path"] for r in api.ROUTES}
    stale = sorted(AGENT_ONLY - live)
    assert not stale, f"AGENT_ONLY names routes that no longer exist: {stale}"


def test_unlisted_declarations_are_real_pages():
    """The same drift on the page side: five names sat here after their files were gone (keep.html,
    ask.html, encyclopedia.html, offline.html, 404.html — cleared 2026-10-16, issue #20). A stale name
    would let a NEW page inherit an old exemption by name."""
    stale = sorted(n for n in UNLISTED_PAGES if not (SITE / n).exists())
    assert not stale, f"UNLISTED_PAGES names pages that no longer ship: {stale}"


def test_every_page_is_linked_or_declared_unlisted():
    markup = _all_markup()
    linked = set(re.findall(r'href="/?([a-z0-9_\-]+\.html)"', markup)) | _palette() | _spine()
    orphans = [p.name for p in _pages()
               if p.name not in linked and p.name != "index.html"
               and p.name not in UNLISTED_PAGES]
    assert not orphans, (
        "pages linked from nowhere — link them, or declare them in UNLISTED_PAGES with a "
        "reason: " + ", ".join(sorted(orphans)))


if __name__ == "__main__":
    sys.exit(int(pytest.main([__file__, "-q"])))
