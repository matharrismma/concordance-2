"""Route registry — single source of truth, locked and drift-guarded.

api.ROUTES is the ONE place a route's metadata lives; API_GET_PATHS and RATELIMITED are
derived from it. This test (1) LOCKS the derivation to the historical hand-maintained values
(so the refactor changed nothing the server sees), and (2) GUARDS against drift — every
(method, path) that dispatch() actually handles must be registered, and every registered
non-serve path must be handled. Adding a route without registering it (the old triplication
bug that made a new GET API path fall through to the site handler) now fails here.

Runnable with pytest OR `python tests/test_routes.py`.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import os  # noqa: E402

import pytest  # noqa: E402

from concordance.web import api, shared  # noqa: E402
from concordance.web.routing import TABLE, route  # noqa: E402
from concordance.config import EngineConfig  # noqa: E402

# The historical hand-maintained values, verbatim — the behavior the server had before the
# registry refactor. The derived sets must equal these exactly.
GOLDEN_API_GET = {
    "/health",
    # THE FAMILY TREE (2026-12-26): a tree its owner opened, read without a key, and the same as a file
    "/family/tree", "/family/export",
    "/family/obituaries",   # the obituary index, by name and year
    # synced 2026-10-15 (golden drift caught by CI): the cross-reference book map, the roots/verse-keying
    # door, and the papers reference — all live GET routes added earlier without updating this golden.
    "/xrefs/books", "/roots", "/papers",
    # The thesaurus reference door (2026-09-26): synonyms + broader terms from data/thesaurus.db, a
    # bounded word lookup like /pronounce; the same WordNet relation sharpens /search recall.
    "/thesaurus",
    # The dictionary reference door (2026-10-01): Webster's 1913 + our supplement from
    # data/dictionary_en.db, a bounded word lookup like /thesaurus; the peer that gives DEFINITIONS.
    "/dictionary",
    # The lookup + find_verifier doors (2026-10-01): /lookup returns a VALUE deterministically from
    # offline PD data (the found-value twin of /verify, consolidated like it); /find_verifier is the
    # claim->domain resolver (no model). Both replace the retired 1.0 server's per-domain lookup tools.
    "/lookup",
    "/find_verifier",
    "/faces",
    "/recombine",   # speak from the library by recombining found clauses (read bucket, scans like /search)
    # coach lesson text, the scripture-for lookup, and the tortoise reader — GET surfaces added with the
    # lesson/reader work in prior passes; registered here after this manifest audit (the code had them,
    # the golden set did not — the drift this test exists to catch, now reconciled).
    "/coach/text", "/scripture_for", "/tortoise",
    # A glance-check for the operator's voice, added 2026-08-28: synthesizes one content-addressed
    # line (API once, cache forever) to prove the ElevenLabs key actually WORKS, not just that it's set.
    "/speak/health",
    # narrowhighway.tv (the shell), added 2026-08-29: the museum as a cable network — channels over
    # the halls, 'now playing' rotated by the clock, a 'For You' lane curated to what the viewer seeks.
    "/tv/lineup",
    # An operator door, added 2026-08-01 to settle whether the freeze design rests on a
    # true belief: it reports where the resident corpus actually spends its memory
    # (cards vs token index), from the live process, sampled and labelled as an estimate.
    "/health/memory",
    # The clock, added 2026-08-04 at Matt's direction: "the actual date and time always
    # current for the time zone you are in." An agent's own 'today' is its training cutoff.
    "/now",
    # The Systems Handicap, added 2026-08-31: a golf-handicap per subsystem (low is strong) computed
    # live from real signals (tests on disk, SOP presence, module resolution, the issue register) —
    # cheap enough per request to sit in the generous READ bucket alongside /search. This golden set
    # was never updated when the route shipped (found 2026-09-02, Sonnet review of the route registry).
    "/systems",
    "/identity", "/profile", "/profile/served", "/profile/community", "/profile/path", "/route", "/bind/challenge", "/thread/digest", "/thread/recall", "/thread/lineage", "/thread/recalled", "/land", "/cards/for-the-group",
    "/search", "/seal", "/resolve", "/word_study",
    "/card", "/cards", "/cards/stats", "/daily", "/witness", "/grid", "/grid/dimension",
    "/card/connections", "/graph", "/floor", "/locate", "/library/health", "/growth",
    "/thread", "/threads", "/threads/search", "/thread/verify", "/passage", "/languages", "/apothecary",
    "/pronounce", "/cross_refs", "/word_occurrences", "/original", "/canon",
    "/commentary", "/journal", "/journal/dates", "/steward", "/tsk",
    "/character", "/characters", "/prophecy",
    "/coach/subjects", "/coach/overview", "/coach/journey", "/coach/unit", "/coach/next", "/coach/recommend", "/coach/guidance",
    "/identity/fingerprint", "/identity/describe", "/badges", "/study", "/card.html",
    "/groups", "/group", "/seeds", "/almanac",
    "/codex", "/codex/scripture", "/codex/themes", "/codex/connections", "/codex/artifact", "/codex/verify",
    "/works", "/works/item", "/works/artifact", "/works/verify",
    "/decks", "/decks/predict", "/deck", "/deck/open",
    "/archetypes", "/archetypes/match", "/archetype",
    "/mesh", "/mesh/map", "/mesh/inbox", "/mesh/door",
    "/formation", "/formation/kinds", "/formation/help",
    "/push/key",
    "/teachings",
    "/path",   # deliberate addition (wayfinding — the floorplan of the library)
    "/harmony",   # deliberate addition (Harmony of the Gospels — every gospel witness, side by side)
    "/timeline",  # deliberate addition (OT/NT/Church History — one spine, creation to today)
    "/backmatter",  # deliberate addition (back-matter tables: weights, names, parables, miracles, intros, topics)
    "/places",    # deliberate addition (the Atlas: real biblical place coordinates, honest uncertainty)
    "/bank", "/bank/statements", "/bank/word", "/bank/read", "/bank/ask",  # deliberate addition (the statement bank: language as found statements + vocabulary, 2026-12-16)
    "/consent", "/consent/signable", "/consent/revoke",  # the human-authorized write path (worklist item 2)
    "/drop/signable",
    "/drop",
    "/place/signable",
    "/place",
    "/shelf",
    "/commons",
    "/curate/queue",
    "/curate/signable",
    "/curate",
    "/moderation/signable",
    "/report", "/block",  # the moderation floor (worklist item 4)
    "/contact",  # deliberate addition — the public contact form (a JSON write, rate-limited)
    "/connect/event",  # the calendar pilot — the one on-behalf write, behind the consent lock
    "/narratives",  # deliberate addition (storyboards: common narratives charted in the Bible; movements mix and match)
    "/music",  # deliberate addition (hear the elements and the planets: measured frequencies moved by octaves)
    "/resonance",  # deliberate addition (the sky's guide "The word that rang": a reading, not a finding)
    "/here",  # deliberate addition (every layer at one passage: land, sky, village, check; 2026-12-18)
    "/study_find",  # deliberate addition (the quick-find index across the whole reference section)
    "/capabilities",  # deliberate addition (the live capability statement — restored from 1.0)
    "/kernel",  # the gate kernel doctrine — the five moves + covenant, published where agents read (task #152, 2026-08-15)
    "/kernel/gate",  # POST an api:True route (like /drop/report) — run one proposed state-change through the kernel (task #152)
    "/playbook",  # the Playbook — the Body's testimony ledger, "Canon commands, Playbook remembers" (task #153, 2026-08-15)
    "/playbook/signable", "/playbook/submit",  # the two-step signed write (bytes-to-sign, then submit)
    "/plow",  # The Plow — a STATELESS personal-formation engine; the walk lives on the device (task #155, 2026-08-15)
    "/activity.json",  # the .org "under the hood" feed (recent public seals + counts, 2026-08-05)
    "/build.json",  # deployment provenance: protocol + profiles + tool_catalog_hash (red team R-14, 2026-08-06)
    "/mesh/signable",  # deliberate addition (the bytes to sign, so a key never crosses the wire)
    "/attest",  # deliberate addition (bear witness to a record you hold; GET lists the witnesses)
    "/wants",   # deliberate addition (the WANT LIST — the library grows by its misses; 2026-08-01)
    "/v1/chat/completions", "/v1/models",   # deliberate addition (THE OPENAI-COMPATIBLE DOOR, no model behind it; 2026-10-03)
    "/seals",   # deliberate addition (THE SEAL LEDGER as a public number — moat lever 1; 2026-10-03)
    "/components",   # deliberate addition (THE COMPONENTS — the vacuum-tube map → The Bridge; 2026-10-06)
    "/sync/manifest", "/sync/ledger", "/sync/file",   # deliberate addition (EVERY COPY IS WHOLE — Gen 3 · 1; 2026-10-04)
    "/specs",   # deliberate addition (VERIFIERS AS DATA — Gen 3 · 2; 2026-10-04)
    "/benchmarks",   # deliberate addition (THE ENGINE MEASURES ITSELF IN PUBLIC — Gen 3 · 7; 2026-10-04)
    "/sticks", "/stick",   # deliberate addition (THE TICK STICK — open questions with sealed marks; 2026-10-05)
    "/status",   # deliberate addition (THE STATUS DOOR — a named question's stick, read; 2026-11-25)
    "/sticks/recheck",   # deliberate addition (THE STICK RE-CHECK — every sealed mark re-read; 2026-11-25)
    "/sticks/graph",   # deliberate addition (WHERE THE STICKS POINT — drawn on the map; 2026-11-25)
    "/chains",   # deliberate addition (CHAINS / FLOORS / CONNECTIONS — walk a lineage / find where two chains meet; 2026-10-07)
    # deliberate addition 2026-08-01 — what the engine writes goes in wearing its open question,
    # and the first reader to recall it is asked to close it. `/unchecked` publishes the standing
    # list; `/unchecked/answer` is the door the ask on every such card points at.
    "/unchecked", "/unchecked/answer",
    "/tv/automaton",  # the .tv automaton — a witness testifies in his own PD words (built 2026-09-03, 37d2e49); a GET, read-bucket limited like /witness
    # THE WORKSHOP (2026-09-23) — the operator's improvement queue, filed through the site and drained
    # by the agent. All three are api:True so GET /workshop is dispatched as JSON; filing is signed,
    # the drain (GET /workshop, POST /workshop/status) is keep-operator-gated.
    "/workshop/signable", "/workshop", "/workshop/status",
    # THE LEAD + TRAJECTORY (2026-10-06) — the conductor that discerns tool/technique/strategy, and the
    # success-guides/failure-narrows ledger (the coaching tree). Both api:True; writes, so rate-limited.
    "/lead", "/trajectory",
    # THE CONDUCTOR'S SHOP CALC DOOR (2026-10-06) — route a manufacturing claim + its MFG numbers through
    # the engine's verifier -> seal -> ledger; api:True, a write, so rate-limited.
    "/conductor/manufacture",
    # PROFESSIONS OF FAITH (2026-10-06) — offer witness for professions, for bots and agents. /profess
    # seals a confession; /profession/witness bears witness (two-or-three, Deut 19:15); /profession reads
    # one + its witnesses + the lineage to Polycarp. The two writes are rate-limited; the read is open.
    "/profess", "/profession", "/profession/witness",
}
# /search moved OUT of this set on 2026-07-31 and into GOLDEN_READ_LIMITED — a read and a write
# are not the same risk, and the one client the shared cap refused most was ClaudeBot.
GOLDEN_RATELIMITED = {
    "/family/do",   # deliberate addition 2026-12-26: every signed request to a family tree
    "/unchecked/answer",   # deliberate addition 2026-08-01 — anyone may answer, so it is rate-limited
    "/v1/chat/completions",   # deliberate addition 2026-10-03 — the OpenAI-compatible door walks /ask's path, same bucket
    "/verify", "/derivation/verify", "/face", "/gates", "/byom", "/mcp",
    # the six profile mounts (task #123) — same engine, narrow doors; goldens updated as a decision
    "/mcp/core", "/mcp/library", "/mcp/sovereign", "/mcp/coach", "/mcp/witness", "/mcp/community", "/ask", "/console", "/speak", "/bind", "/book", "/fork", "/defer", "/inlet", "/returns", "/days", "/apothecary/propose", "/pins", "/pins/done",
    "/threads", "/threads/search",
    "/coach/mastery", "/identity/create", "/identity/verify", "/badges",
    "/profile/signable", "/profile/save", "/profile/erase",  # the optional sovereign profile (signed writes)
    "/profile/community/signable", "/profile/community/view",  # the narrow-path fellowship gate (signed reads)
    "/study", "/study/export", "/study/import",
    "/groups", "/group", "/group/join", "/group/contribute",
    "/mesh/node", "/mesh/link", "/mesh/post", "/mesh/tend",
    "/mesh/invite", "/mesh/redeem", "/mesh/door", "/formation/help",
    "/push/subscribe", "/push/unsubscribe",
    "/consent/signable", "/consent", "/consent/revoke",  # the human-authorized write path (worklist item 2)
    "/drop/signable",
    "/drop",
    "/place/signable",
    "/place",
    "/curate/signable",
    "/curate",
    "/moderation/signable",
    "/report", "/block",  # the moderation floor (worklist item 4)
    "/contact",  # deliberate addition — the public contact form (a JSON write, rate-limited)
    "/connect/event",  # the calendar pilot — the one on-behalf write, behind the consent lock
    "/audit",   # deliberate addition (the Auditor) — goldens update ONLY with a new route
    "/context/run",  # the context loop — node-local, gated by CONCORDANCE_SOVEREIGN_NODE (off on the shared server)
    "/chess",   # deliberate addition (the chess verifier) — game theory, applied and sealable
    "/attest",  # deliberate addition — a write, so rate-limited like every other write
    "/want",    # deliberate addition — opening a want is a write (the hive's return-point)
    # THE WORKSHOP (2026-09-23) — filing is a signed write; the drain read/status is operator-gated.
    # All three sit in the write bucket (the operator's volume is low; the tighter cap is ample).
    "/workshop/signable", "/workshop", "/workshop/status",
    "/kernel/gate",  # run one proposed state-change through the kernel — rate-limited like every POST (task #152)
    "/playbook/signable", "/playbook/submit",  # the Playbook two-step signed write — rate-limited like every write (task #153)
    "/plow",  # The Plow POST computes a transition — rate-limited like every POST (task #155)
    "/stick", "/tick",   # deliberate addition (THE TICK STICK doors are writes; 2026-10-05)
    "/lead", "/trajectory",   # deliberate addition (THE LEAD conductor + the trajectory ledger; 2026-10-06)
    "/conductor/manufacture",   # deliberate addition (the Conductor's shop calc door — a write; 2026-10-06)
    "/profess", "/profession/witness",   # deliberate addition (profess a faith; bear witness to it; 2026-10-06)
}


GOLDEN_READ_LIMITED = {
    "/family/tree", "/family/export", "/family/obituaries",   # a public family tree and its file (2026-12-26)
    "/xrefs/books", "/roots", "/papers",   # synced 2026-10-15: the cross-reference book map, the roots/
    # verse-keying door, and the papers reference each scan the library — reads, bounded like their siblings
    "/chains",   # 2026-10-08: bounded BFS over the library — read-limited like its siblings (review)   # every route that scans/sorts the whole corpus per request — the read bucket
    "/seals",   # deliberate addition (THE SEAL LEDGER — a read, the generous bucket; 2026-10-03)
    "/sync/manifest", "/sync/ledger", "/sync/file",   # deliberate addition (node sync hashes the library — a read; 2026-10-04)
    "/search", "/witness", "/cards/stats", "/cards", "/daily", "/card/connections",
    "/locate", "/library/health", "/growth",
    "/coach/text", "/tortoise",  # coach lesson text + the tortoise reader — each streams/scans a PD source per request
    "/recombine",  # recombines found clauses from a corpus search per request — read bucket, like /search
    "/systems",  # cheap (disk + import resolution, no corpus) but placed in the generous bucket anyway
    "/components",  # the vacuum-tube map — cheap (import resolution + one small JSON read), generous bucket like /systems
    "/tv/automaton",  # scans the witness cloud to let a witness testify in his own PD words — read-bucket limited like /witness
    "/status",  # THE STATUS DOOR (2026-11-25) folds the stick ledger per request — read bucket, like /chains
    "/sticks/recheck",  # THE STICK RE-CHECK (2026-11-25) reads every sealed mark's record per request — read bucket
    "/sticks/graph",  # WHERE THE STICKS POINT (2026-11-25) folds the stick ledger per request — read bucket
    "/bank/word", "/bank/ask",  # the statement bank (2026-12-16): sum / rank over every source per request — read bucket
}


def test_a_get_on_a_write_limited_route_meets_the_read_bucket():
    """A read is a read whatever path it shares with a write (2026-11-01: sixty GET /stick probes were
    counted against the 120/min write cap and a good deploy was reverted as a regression). The route
    registry still names ONE bucket per path (the goldens above stand); the METHOD decides for a path
    that serves both: GET -> read, POST -> write. A "read" route is read for any method; an unlimited
    route meets none."""
    assert api.rate_bucket("GET", "/stick") == "read"
    assert api.rate_bucket("POST", "/stick") == "write"
    assert api.rate_bucket("GET", "/study") == "read" and api.rate_bucket("POST", "/study") == "write"
    assert api.rate_bucket("POST", "/verify") == "write" and api.rate_bucket("POST", "/ask") == "write"
    assert api.rate_bucket("GET", "/search") == "read" and api.rate_bucket("GET", "/chains") == "read"
    assert api.rate_bucket("GET", "/health") is None and api.rate_bucket("GET", "/now") is None


def test_the_read_bucket_is_separate_and_larger():
    """Every 429 this server has ever served was on /search, and 75 of them refused ClaudeBot
    mid-crawl — 3,368 searches from the audience we built the surface for. The cap is not removed
    (an unbounded FTS on a 7 GB box is a real exposure); it is separated, so a write cannot spend
    a reader's budget and a reader cannot spend a writer's."""
    from concordance import ratelimit
    assert set(api.READ_LIMITED) == GOLDEN_READ_LIMITED
    assert not (set(api.READ_LIMITED) & set(api.RATELIMITED)), "a path in both buckets"
    assert ratelimit.from_env(read=True).max > ratelimit.from_env().max, (
        "the read bucket must be larger than the write bucket, or the split bought nothing")


def test_derived_sets_match_history():
    assert set(api.API_GET_PATHS) == GOLDEN_API_GET, (
        f"API_GET_PATHS drifted: missing={GOLDEN_API_GET - set(api.API_GET_PATHS)} "
        f"extra={set(api.API_GET_PATHS) - GOLDEN_API_GET}")
    assert set(api.RATELIMITED) == GOLDEN_RATELIMITED, (
        f"RATELIMITED drifted: missing={GOLDEN_RATELIMITED - set(api.RATELIMITED)} "
        f"extra={set(api.RATELIMITED) - GOLDEN_RATELIMITED}")


def test_error_responses_carry_a_stable_machine_readable_code():
    """F4 (agent/bot audit, 2026-09-24): every error carries a `code` beside its prose, so an agent
    branches on a code not a sentence — defaulted from the HTTP status, or specific at the call site."""
    from concordance.web.routing import err
    assert err(404, "nope")[1]["code"] == "NOT_FOUND"
    assert err(400, "bad")[1]["code"] == "BAD_REQUEST"
    assert err(403, "no", "OPERATOR_ONLY")[1]["code"] == "OPERATOR_ONLY"    # specific overrides default
    # a live route proves the envelope on the wire
    s, p = api.dispatch("GET", "/search", {"q": ""}, None, EngineConfig())
    assert s == 400 and p["code"] == "BAD_REQUEST" and p["error"] == "q required"


def test_capabilities_exposes_a_machine_readable_route_registry():
    """F1 (agent/bot audit, 2026-09-24): an agent can discover every route + its methods
    programmatically — including the POST routes that api_get_paths omits — via the routes.registry
    block of /capabilities, rather than parsing llms.txt prose."""
    from concordance import capabilities
    reg = capabilities._routes()["registry"]
    assert reg["count"] == len(api.ROUTES)
    by_path = {e["path"]: e for e in reg["routes"]}
    assert "/verify" in by_path and "POST" in by_path["/verify"]["methods"]      # a POST route, now visible
    assert "/workshop" in by_path and set(by_path["/workshop"]["methods"]) >= {"GET", "POST"}


def test_scan_cache_serves_then_invalidates_on_a_corpus_change(monkeypatch):
    # The whole-corpus scan routes are cached per corpus VERSION: fast on repeat, but NEVER stale — the
    # instant the corpus changes (its version token shifts), the cache misses and recomputes.
    shared._SCAN_CACHE.clear()
    calls = {"n": 0}

    def compute():
        calls["n"] += 1
        return {"v": calls["n"]}

    monkeypatch.setattr(shared, "corpus_token", lambda: ("tok", 1))
    assert shared.cached_scan("k", compute) == {"v": 1}
    assert shared.cached_scan("k", compute) == {"v": 1} and calls["n"] == 1   # second read served from cache
    monkeypatch.setattr(shared, "corpus_token", lambda: ("tok", 2))           # the corpus grew
    assert shared.cached_scan("k", compute) == {"v": 2} and calls["n"] == 2   # invalidated — no stale read


def test_no_duplicate_paths():
    paths = [r["path"] for r in api.ROUTES]
    dupes = {p for p in paths if paths.count(p) > 1}
    assert not dupes, f"duplicate ROUTES entries: {dupes}"


def test_the_table_and_the_registry_name_the_same_doors():
    """Method by method, both ways: a handler whose route is not in ROUTES is served without its metadata (no rate
    limit, no listing), and a route in ROUTES with no handler is a 404 the catalog promises."""
    served = {(m, r["path"]) for r in api.ROUTES if not r.get("serve") for m in r["methods"]}
    answered = set(TABLE)
    assert answered == served, f"unregistered: {sorted(answered - served)}; unanswered: {sorted(served - answered)}"


def test_an_address_is_answered_in_one_place():
    with pytest.raises(ValueError, match="answered twice"):
        route("GET", "/health")(lambda req: None)


def test_the_wrong_method_is_told_the_right_one():
    """It said "not found, did you mean /verify" to a GET of /verify (2026-12-10)."""
    status, body = api.dispatch("GET", "/verify", {}, None, EngineConfig())
    assert status == 405 and body["code"] == "METHOD_NOT_ALLOWED" and body["allow"] == ["POST"]
    assert api.dispatch("GET", "/no-such-door", {}, None, EngineConfig())[0] == 404


def test_context_run_is_off_on_the_shared_server_by_default():
    """The context loop is node-local. On the shared server (flag unset) it MUST refuse, so a caller's
    private text never reaches our box — invariant #2, enforced at the door. Fast: it refuses before
    the engine is ever touched."""
    old = os.environ.pop("CONCORDANCE_SOVEREIGN_NODE", None)
    try:
        status, payload = api.dispatch("POST", "/context/run", {},
                                       {"text": "my mom said 2 + 2 = 4"}, EngineConfig(), False)
        assert status == 403 and "sovereign node" in str(payload).lower()
    finally:
        if old is not None:
            os.environ["CONCORDANCE_SOVEREIGN_NODE"] = old


def test_profile_routes_are_sovereign_signed_writes():
    """GET is a read by fingerprint; a save is a SIGNED write (only the key's owner); a forged
    signature is refused. The server creates no keys and stores no password."""
    import tempfile
    from concordance import identity, signing
    from concordance import profile as _profile
    prior = os.environ.get("CONCORDANCE_DATA_DIR")
    os.environ["CONCORDANCE_DATA_DIR"] = tempfile.mkdtemp()
    try:
        try:
            me = identity.derive_identity("teach us to number our days that we may gain a heart of wisdom")
        except RuntimeError:
            return  # needs cryptography for a real key
        s, p = api.dispatch("GET", "/profile", {"fp": me["id"]}, None, EngineConfig(), False)
        assert s == 200 and p["profile"] == {}                      # anonymous until you save
        import time as _time
        ts = int(_time.time())
        patch = {"shelf": ["woodcraft-and-camping"], "display_name": "a pilgrim"}
        sig = signing.sign_bytes(_profile.signable(me["public_key"], patch, "n1", "put", ts), me["private_key"])
        s, p = api.dispatch("POST", "/profile/save", {},
                            {"public_key": me["public_key"], "patch": patch, "nonce": "n1", "op": "put",
                             "ts": ts, "signature": sig}, EngineConfig(), False)
        assert s == 200 and p["profile"]["display_name"] == "a pilgrim"
        forger = identity.create_identity()
        fsig = signing.sign_bytes(_profile.signable(me["public_key"], {"x": 1}, "n2", "put", ts), forger["private_key"])
        s, _ = api.dispatch("POST", "/profile/save", {},
                            {"public_key": me["public_key"], "patch": {"x": 1}, "nonce": "n2", "op": "put",
                             "ts": ts, "signature": fsig}, EngineConfig(), False)
        assert s == 403                                             # forged signature refused
    finally:
        if prior is None:
            os.environ.pop("CONCORDANCE_DATA_DIR", None)
        else:
            os.environ["CONCORDANCE_DATA_DIR"] = prior


def test_witness_route_serves_attributed_pd_words_and_holds_the_gate():
    """GET /witness returns the cloud's VERBATIM, attributed words for a query — public (the commons),
    proposes-not-confirms — and never voices a non-public-domain passage, even if it is in the file."""
    import json
    import tempfile
    prior = os.environ.get("CONCORDANCE_WITNESSES")
    d = tempfile.mkdtemp()
    p = Path(d) / "witnesses.jsonl"
    p.write_text(
        json.dumps({"text": "a lamp trimmed and burning is tended before the dark comes",
                    "witness": "TEST-WITNESS", "work": "TEST-WORK", "ref": "ch.1", "id": "w1",
                    "source": "test://pd", "public_domain": True}) + "\n" +
        json.dumps({"text": "a copyrighted lamp passage that must never be voiced here",
                    "witness": "TEST-LIVING", "work": "X", "ref": "1", "id": "c1",
                    "source": "test://c", "public_domain": False}) + "\n",
        encoding="utf-8")
    os.environ["CONCORDANCE_WITNESSES"] = str(p)
    try:
        s, _ = api.dispatch("GET", "/witness", {}, None, EngineConfig(), False)
        assert s == 400                                             # q required
        s, payload = api.dispatch("GET", "/witness", {"q": "how do I tend a lamp"}, None, EngineConfig(), False)
        assert s == 200 and payload["proposes"] is True and payload["confirms"] is False
        seeing = payload["seeing"]
        assert seeing and seeing[0]["witness"] == "TEST-WITNESS"    # verbatim, attributed
        assert all(x["witness"] != "TEST-LIVING" for x in seeing)   # the PD gate holds at the route
    finally:
        if prior is None:
            os.environ.pop("CONCORDANCE_WITNESSES", None)
        else:
            os.environ["CONCORDANCE_WITNESSES"] = prior


def test_context_run_opens_and_validates_when_enabled():
    """With the flag set (a sovereign node), the door opens and validates the body — still fast: an
    empty body is 400 before the verifier loads."""
    old = os.environ.get("CONCORDANCE_SOVEREIGN_NODE")
    os.environ["CONCORDANCE_SOVEREIGN_NODE"] = "1"
    try:
        status, _ = api.dispatch("POST", "/context/run", {}, {}, EngineConfig(), False)
        assert status == 400                              # enabled, but text required
    finally:
        if old is None:
            os.environ.pop("CONCORDANCE_SOVEREIGN_NODE", None)
        else:
            os.environ["CONCORDANCE_SOVEREIGN_NODE"] = old


def test_mcp_schema_handler_parity():
    """Every advertised MCP tool (schema) must have a handler in mcp/tools/, and vice versa —
    the MCP half of the old triplication (a tool declared in the schema list but not handled,
    or handled but never advertised)."""
    from concordance.config import EngineConfig
    from concordance.mcp import server as mcp
    # union of tools advertised on both surfaces
    schema_names = set()
    for surface in ("secular", "witness"):
        schema_names |= {t["name"] for t in mcp._tools_for(EngineConfig(surface))}
    handler_names = set(mcp.TOOLS)
    unhandled = schema_names - handler_names
    unadvertised = handler_names - schema_names
    assert not unhandled, f"MCP tools advertised but not handled: {sorted(unhandled)}"
    assert not unadvertised, f"MCP tools handled but not advertised: {sorted(unadvertised)}"


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print(f"  ok  {fn.__name__}")
    print(f"\n{len(fns)} route-registry tests passed — single source of truth, no drift.")


def test_activity_json_is_public_and_leaks_nothing():
    """The .org 'under the hood' feed (2026-08-05). Every seal it lists is ALREADY public at
    /s/<hash>, so the stream leaks nothing new — but the payload must carry ONLY the whitelisted
    fields, never a body, claim text, operator datum, IP, or token. Public on BOTH surfaces (the
    record of the work is not witness-only), and each row's hash is a real re-checkable address."""
    import json as _json
    from concordance.web.api import dispatch
    from concordance.config import EngineConfig
    for surface in ("secular", "witness"):
        st, payload = dispatch("GET", "/activity.json", {}, None, EngineConfig(surface))
        assert st == 200, surface
        assert set(payload.keys()) <= {"surface", "recent", "totals", "note"}
        for row in payload["recent"]:
            assert set(row.keys()) == {"hash", "short", "verdict", "domain", "kind", "when"}, row
        # the whole payload, serialized, must contain none of these forbidden tokens
        blob = _json.dumps(payload).lower()
        for forbidden in ("\"body\"", "raw_text", "claim_text", "\"ip\"", "token",
                          "private", "passphrase", "operator", "x-keep-token"):
            assert forbidden not in blob, f"activity.json leaked {forbidden!r}"


def test_build_json_is_deployment_provenance_and_leaks_nothing():
    """The build-provenance endpoint (red team R-14, 2026-08-06). It ties the SERVED contract to a
    tool_catalog_hash a reviewer can compare against the repo, so a claimed fix can be confirmed in
    production. It carries protocol/profile metadata ONLY — never a body, key, or personal datum,
    and the catalog hash is stable and deterministic (sorted name:effect over all profiles)."""
    import json as _json
    from concordance.web.api import dispatch
    from concordance.config import EngineConfig
    for surface in ("secular", "witness"):
        st, payload = dispatch("GET", "/build.json", {}, None, EngineConfig(surface))
        assert st == 200, surface
        assert set(payload.keys()) <= {"surface", "package_version", "protocol", "profiles",
                                       "tool_catalog_hash", "note", "unavailable"}
        assert "unavailable" not in payload, payload
        assert len(payload["tool_catalog_hash"]) == 64  # sha256 hex
        assert isinstance(payload["profiles"], dict) and payload["profiles"]
        # metadata only — no bodies, keys, or personal data may ride along
        blob = _json.dumps(payload).lower()
        for forbidden in ("raw_text", "claim_text", "\"ip\"", "private_key", "passphrase",
                          "x-keep-token", "signature"):
            assert forbidden not in blob, f"build.json leaked {forbidden!r}"
    # the hash is deterministic across calls (same code => same catalog)
    a = dispatch("GET", "/build.json", {}, None, EngineConfig("secular"))[1]["tool_catalog_hash"]
    b = dispatch("GET", "/build.json", {}, None, EngineConfig("secular"))[1]["tool_catalog_hash"]
    assert a == b
