"""Every address the engine answers: the one table of routes, what each retired page became, and which host keeps what."""
from __future__ import annotations

from typing import Any, Dict, List, Optional
from urllib.parse import parse_qsl, urlencode


# THE TWO KEEPERS. The owner, 2026-08-01: ".tv isn't the priority. We focus on .com and then .org." —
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
CANONICAL_LIBRARY = "https://narrowhighway.com"
CANONICAL_WITNESS = "https://narrowhighway.org"
CANONICAL_HOST = CANONICAL_LIBRARY   # cards and pages of the library


# ── Route registry — ONE declaration per route ───────────────────────────
# Each entry carries a route's methods + metadata: api = a JSON/API GET that must be served
# even when the static site is mounted (else it would fall through to the site handler);
# rl = rate-limited; serve = handled in the serve() Handler rather than dispatch() (e.g. the
# streamed /speak, the site-or-json /card.html). The two sets the server actually consults
# (_API_GET_PATHS, RATELIMITED) are DERIVED below, so a route's metadata lives in exactly one
# place. tests/test_routes.py locks the derivation to the historical values AND asserts every
# path dispatch() handles is registered here — so the two can never silently drift apart.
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
    # FAMILY: a tree that holds only what a record states (family.py). Every write, and every read of a private tree, is one
    # signed request at /family/do; a tree its owner opened is read without a key, living people withheld.
    {"path": "/family/do", "methods": ("POST",), "rl": True},
    {"path": "/family/tree", "methods": ("GET",), "api": True, "rl": "read"},
    {"path": "/family/export", "methods": ("GET",), "api": True, "rl": "read"},
    {"path": "/family/obituaries", "methods": ("GET",), "api": True, "rl": "read"},   # the Chattanooga library's open index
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
    {"path": "/recombine", "methods": ("GET",), "api": True, "rl": "read"},  # speak from the library by recombining found clauses (scans the corpus like /search)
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
    {"path": "/bank", "methods": ("GET",), "api": True},   # the statement bank: every text as found statements (2026-12-16)
    {"path": "/bank/statements", "methods": ("GET",), "api": True},
    {"path": "/bank/word", "methods": ("GET",), "api": True, "rl": "read"},   # sums the vocabulary over every source
    {"path": "/bank/read", "methods": ("GET",), "api": True},
    {"path": "/bank/ask", "methods": ("GET",), "api": True, "rl": "read"},   # ranks every statement per request
    {"path": "/narratives", "methods": ("GET",), "api": True},
    {"path": "/music", "methods": ("GET",), "api": True},   # the sky's Listen panel: element lines and orbits moved by octaves (2026-12-17)
    {"path": "/resonance", "methods": ("GET",), "api": True},   # the sky's guide: verses beside recomputed measurements (2026-12-17)
    {"path": "/here", "methods": ("GET",), "api": True},   # every layer at one passage: land, sky, village, check (2026-12-18)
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
    # Retired pages — see RETIRED and the /daily.html handler in serve(). `retired` marks a path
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
RETIRED = {
    # THE CUT of 2026-08-05 (lever 5, the owner approved it): measured over 7 days of access logs,
    # 31 pages earned fewer than 12 visits — below the scanner-noise line — while /search,
    # /card, /encyclopedia, /graph, /characters, /bible and the desk carried the site.
    # 43 files -> 8 (+ routes). Every entry names the FINAL home of its content, no chains.
    "/hymns.html": "/?q=hymns",                           # the desk searches the library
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
    # NHDeepLink), and retire_to merges whatever the old link carried onto it.
    "/calculations.html": "/explore.html?view=wheel",    # the fractal calc map IS the form wheel
    "/one_body.html": "/explore.html?view=onebody",
    "/spiral.html": "/explore.html?view=spiral",
    "/domains.html": "/explore.html?view=domains",
    "/bridges.html": "/explore.html?view=bridges",
    "/strategy.html": "/explore.html?view=strategy",     # Walk's 'the patterns' view, kept inside the Atlas
}


def retire_to(path: str, query: str) -> str:
    """Where a retired path goes, CARRYING WHAT IT WAS ASKED FOR.

    A redirect that drops the query is the /canon.html failure: `?ref=X` 301s to a generic page,
    the reader lands somewhere plausible with the reference gone, and nothing reports it. So the
    incoming query is merged onto the destination's own, and the incoming side wins — a link that
    says `?ref=Aaron` means Aaron, whatever section the destination would have opened by default.

    Each destination is the FINAL one, not a hop into another retired page: /hymns.html goes
    straight to the Corpus with its shelf, not through library.html on the way.
    """
    dest = RETIRED[path]
    if not query:
        return dest
    base, _, own = dest.partition("?")
    merged = dict(parse_qsl(own, keep_blank_values=True))
    merged.update(dict(parse_qsl(query, keep_blank_values=True)))
    return base + ("?" + urlencode(merged) if merged else "")


# The JSON/API GET paths (served even with a static site mounted) — DERIVED from ROUTES.
API_GET_PATHS = frozenset(r["path"] for r in ROUTES if r.get("api"))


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


def head_is_a_page(path: str) -> bool:
    """Whether HEAD may stand for this address's GET: only where the GET serves something already made. /health is the one
    engine route a monitor asks that way: its GET reads the running state and keeps nothing."""
    return path == "/health" or (path not in API_GET_PATHS and rate_bucket("GET", path) is None)


def resolve_mcp_profile(path: str):
    """(profile_or_None, refusal_or_None) for an /mcp* path — ONE resolution for both doors.

    The streaming Handler and dispatch() must agree about which planes exist and whether the
    Fellowship plane is enabled, or a client would get different boundaries depending on which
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


def wants_a_page(path: str, accept: str) -> bool:
    """Whether a missing address was asked for as a page: a .html address, or a bare name asked for by a browser
    (its Accept names text/html). A program asking for a bare name, or a missing .js or .png, gets the JSON."""
    last = (path or "").rsplit("/", 1)[-1].lower()
    return last.endswith(".html") or ("." not in last and "text/html" in (accept or "").lower())


def resolve_site_file(site, path: str):
    """Map a request path to a file under `site`, or None if there is none.

    Clean URLs (the owner, 2026-08-22 — "2 paths on everything"): `/golf` resolves to `golf.html`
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
    if twin in RETIRED:
        return None
    fp = resolve_site_file(site, path)
    if fp is None or fp.name != last + ".html":
        return None
    return twin + (("?" + query) if query else "")


def home_for(surface: str, site, path: str) -> str:
    """The bare homepage, SORTED BY SURFACE (the owner, 2026-09-01: ".org should be up front religious; the
    .com should be more secular and obviously geared to computing and business — the current .com page
    is better suited for .org"). Two faces of one engine, each in its own language:
    - .com (secular): "/" serves concordance.html — the redesigned front door (the owner, 2026-09-21: "make
      it the front door"). A near-empty, centered page — "a guide to what is true" — with one box that
      takes ANYTHING and discerns what you brought (word · question · claim · verse), then answers from
      the live engine: found, checked, sealed, never generated. The manifesto that used to sit here
      (com.html — "a deterministic model of reality", the mechanism, the Atlas, the API door) moves
      BEHIND the door, reachable at /com.html and linked from the concordance footer ("the engine →").
    - .org (witness): "/" keeps index.html — the desk whose doors open on Scripture, wisdom, and the
      family, the foundation named plain. (A religious-forward .org pass is the next step.)
    Guarded on the file existing so a missing concordance.html falls back to the manifesto, then the
    desk, never a 500. Reversible: point this back at /com.html (or drop the branch) to restore."""
    # THE UNIFIED HERO (the owner, 2026-10-11: "the User experience is unified and we land immediately into our
    # hero."): BOTH faces now land in THE CONSOLE - the one augmented-Bible surface you can listen to, or
    # study to the inner workings of reality. One experience, reached by asking, not a menu. Guarded on the
    # file; falls back to the prior secular front door, then the desk (index.html), never a 500. Reversible:
    # drop the console branch to restore the two-home behaviour.
    if path in ("/", "/index.html"):
        # THE MVP FRONT DOOR (the owner, 2026-11-19: "the verifier core needs to be all that we have on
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
        # THE HEAVENS DECLARE (the owner, 2026-12-18, "Yes, .org opens on the Sky"): the witness face lands on the sky,
        # which opens on the levels tour (atom to galaxy, a verse at each level; sky.html reads "/" as the tour). The
        # checker stays the .com front door. NH_ORG_HOME=console in the box's .env (and a restart) puts the Console back.
        org_home = _os.environ.get("NH_ORG_HOME", "sky").strip().lower()
        if surface != "secular" and org_home == "sky" and resolve_site_file(site, "/sky.html"):
            return "/sky.html"
        if resolve_site_file(site, "/console.html"):
            return "/console.html"
        if surface == "secular":
            if resolve_site_file(site, "/concordance.html"):
                return "/concordance.html"
            if resolve_site_file(site, "/com.html"):
                return "/com.html"
    return path


# Domain Sort Part 2 (the owner, 2026-08-24): the family / teaching / scripture HUMAN PAGES whose home is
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


# Live, canonical pages only. Retired paths (see RETIRED) 301 to a tombstone-successor, so a
# sitemap listing them is the very drift the ROUTES comment warns of — a live surface pointing a
# crawler at a redirect instead of the content. Pruned 2026-09-23 (consolidation surface-5): the
# 19 RETIRED entries removed; each is still caught by the 301 for inbound bookmarks/crawlers.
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
        if p != "/desk.html" and p not in out and p not in RETIRED and redirect_for(surface, p) is None:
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
