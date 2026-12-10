"""The engine itself: whether it is up, what it is, what it can do, what it has been doing, and its sync doors."""
from __future__ import annotations

from ... import __version__, corpus, telemetry
from ..addresses import resolve_mcp_profile
from ..routing import err, ok, route
from ..shared import cached_scan, foundation_hashes


@route("GET", "/", "/health")
def get_health(req):
    from ...validate import _HAS_JSONSCHEMA, schema_active
    # `shards` reports open file handles because on 2026-08-01 they climbed to 1023 of 1024
    # unseen, and the first symptom was every /verify answering 500. A leak that nobody can
    # watch is a leak that comes back; now health says the number out loud.
    from ... import corpus_db as _cdb
    return ok({"ok": True, "version": __version__, "surface": req.surface,
               "schema_active": schema_active(req.config.schema_path, req.config.skip_schema_validation),
               "jsonschema": _HAS_JSONSCHEMA,
               "shards": _cdb.open_connections()})


@route("GET", "/health/memory")
def get_health_memory(req):
    # WHERE THE RESIDENT CORPUS ACTUALLY SPENDS ITS MEMORY, from the live process. The freeze
    # design rests on a belief about this and nobody had measured it: 25,087 cards costing
    # 1.7 GB is ~68 KB each, which no card body explains. If the weight is the token index
    # rather than the cards, freezing moved the wrong thing. Sampled, and it says so.
    c = corpus.default_corpus()
    return ok({"resident": c.footprint(),
               "note": "an estimate from samples, labelled as one — see `measured_over`"})


@route("GET", "/speak/health")
def get_speak_health(req):
    # Is the operator's voice wired, or are we on the sovereign floor? Self-check without guessing:
    # actually synthesize one fixed line — content-addressed, so it hits the API once and the cache
    # forever after (near-free to poll). configured() only proves the env is set; this proves the
    # KEY WORKS. The owner, 2026-08-28: a glance-check after any rotation, no engineer needed.
    from ... import voice as _voice
    if not _voice.configured():
        return ok({"voice": "floor", "wired": False,
                   "reason": "ELEVENLABS_API_KEY / ELEVENLABS_VOICE_ID not set — sovereign floor"})
    s = _voice.speak("Narrow Highway voice check.")
    if s:
        return ok({"voice": "ceiling", "wired": True, "cache": s[1], "bytes": len(s[0])})
    return ok({"voice": "floor", "wired": False,
               "reason": "key present but the upstream voice call failed (bad/rotated key?) — floor"})


@route("GET", "/tv/lineup")
def get_tv_lineup(req):
    # narrowhighway.tv — the museum as an old-school cable network (the SHELL). Channels over the
    # halls we already hold; 'now playing' rotates by the clock, 'from the start' winds to the top,
    # and a 'For You' lane leads when the viewer says what they seek. Conduit — every item is a card
    # that already passed the gate, shown in a broadcast frame; nothing here is generated.
    import time as _time
    from ... import tv as _tv
    return ok(_tv.lineup(seeking=(req.query.get("seeking") or "").strip(), now_epoch=_time.time()))


@route("GET", "/tv/automaton")
def get_tv_automaton(req):
    # THE AUTOMATON — the hall of the museum: bring a situation, and the witness who FACED it
    # testifies in his OWN recorded words (public-domain, cited), never a fabricated "what he would
    # say." It TESTIFIES; it never IMPERSONATES — the no-generation law made structural, since this
    # is where the impersonation temptation is strongest. Composes the strict-PD cloud (witness.py);
    # honest-empty where no gathered witness has faced this yet (a miss stays a miss). Public — the
    # text is the commons — and read-bucket limited like /witness, since it scans the same corpus.
    from ... import automaton as _automaton
    seeking = (req.query.get("seeking") or req.query.get("q") or "").strip()
    who = (req.query.get("witness") or "").strip() or None
    return ok(_automaton.consult(seeking, witness=who))


@route("GET", "/status")
def get_status(req):
    # THE STATUS DOOR (2026-11-25): the tick stick's own reading for a question named plainly ("the Riemann
    # hypothesis", "P versus NP") - CITED, never a computed verdict, never a receipt. The words are not echoed.
    from ... import status as _status, doors as _dr
    q = (req.query.get("q") or req.query.get("question") or "").strip()
    if not q:
        return err(400, "q required: a question named plainly, e.g. ?q=the Riemann hypothesis")
    st = _status.status_of(q[:2000])
    if not st:
        return ok({"found": False,
                   "note": ("No tick stick charts a question these words name plainly. GET /sticks lists the "
                            "questions the keeping charts; a claim with a number in it goes to POST /verify."),
                   "house": {"door": "FIND", "kind": "status", "trail": None, "seal": None, "ends": _dr.ENDS,
                             "next_step": _dr._step("list the questions the keeping charts", "FIND", web="/sticks")}})
    return ok({"found": True, **st,
               "house": {"door": "FIND", "kind": "status", "trail": "stick", "seal": None, "ends": _dr.ENDS,
                         "next_step": _dr._step("read the stick: what is sealed, cited, closed and open", "FIND",
                                                web=st["link"])}})


@route("GET", "/sync/manifest")
def get_sync_manifest(req):
    # EVERY COPY IS WHOLE (Gen 3 · 1, 2026-10-04): this node as a BRANCH — its identity, its chain head and
    # the hash of every keeping file, signed. A node pins this node's fingerprint by hand and pulls.
    from ... import replicate as _rep
    return ok(_rep.manifest())


@route("GET", "/sync/ledger")
def get_sync_ledger(req):
    from ... import replicate as _rep
    hashes_only = str(req.query.get("hashes_only") or "").lower() in ("1", "true", "yes")
    try:
        limit = int(req.query.get("limit") or 500)
    except ValueError:
        limit = 500
    return ok(_rep.ledger_since((req.query.get("since") or "").strip(), limit, hashes_only=hashes_only))


@route("GET", "/identity")
def get_identity(req):
    # identity = what the engine IS (the dry, efficient truth); persona = WHO it is to talk to
    # (the separate voice / movie-style experience). The card system stays pure efficiency.
    # The FROZEN mission + kernel + agent covenant (the owner, 2026-07-25) are served here so any
    # agent that reads /identity reads the law it is bound by.
    from ... import branding as _branding
    from ... import replicate as _rep
    return ok({"surface": req.surface, "name": _branding.name_for(req.surface),
               # THE NODE (Gen 3 · 1): who this copy is — fingerprint + public key (public, safe to pin)
               "node": _rep.node_public(),
               "identity": req.config.identity, "persona": req.config.persona,
               "motto": _branding.MOTTO,
               # THE SEALED CONSTITUTION (2026-10-03, moat lever 3): the frozen foundation's own hash,
               # computed from the file at request time — tamper-evident continuity, never hardcoded
               "foundation": foundation_hashes(),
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


@route("GET", "/route")
def get_route(req):
    # The Router — names the member who should answer, and hands off. It NEVER answers.
    # Rule-based and deterministic (no model), so the body keeps its zero-dependency
    # property; every decision carries the evidence that produced it. No `q` -> the
    # directory of the body. See docs/THE_COMPANION.md §3.
    from ... import router as router_mod
    q = (req.query.get("q") or "").strip()
    if not q:
        return ok({"surface": req.surface, "members": router_mod.members(),
                   "note": "pass ?q= to route an input; the Router names a member, it never answers"})
    return ok({"surface": req.surface, "query": q, **router_mod.route(q)})


# Web Push — a word on your door becomes a notification. Sovereign (RFC 8291/8292, our own crypto);
# the network hop is OFF by default and isolated in push.send. No PII (a subscription, not a number).
@route("GET", "/push/key")
def get_push_key(req):
    from ... import push
    return ok({"key": push.public_key_b64(), "enabled": push.enabled()})


@route("POST", "/push/subscribe")
def post_push_subscribe(req):
    if not isinstance(req.body, dict) or not str(req.body.get("fp") or "").strip() \
       or not isinstance(req.body.get("subscription"), dict):
        return err(400, "fp and subscription required")
    from ... import push
    return ok(push.subscribe(str(req.body["fp"]), req.body["subscription"]))


@route("POST", "/push/unsubscribe")
def post_push_unsubscribe(req):
    if not isinstance(req.body, dict) or not str(req.body.get("fp") or "").strip():
        return err(400, "fp required")
    from ... import push
    return ok(push.unsubscribe(str(req.body["fp"]), endpoint=str(req.body.get("endpoint") or "")))


# The six mounts are ENUMERATED, not pattern-matched, so the route-coverage auditor
# (tests/test_routes.py reads these comparisons by AST) can prove each one is dispatched;
# test_mcp_profiles pins this tuple to PROFILES so the two cannot drift apart.
@route("POST", "/mcp", "/mcp/core", "/mcp/library", "/mcp/sovereign", "/mcp/coach", "/mcp/witness", "/mcp/community")
def post_mcp(req):
    # Remote MCP over HTTP — reuse the pure JSON-RPC handler, surface-gated. Stateless
    # request/response (initialize · tools/list · tools/call). Notifications get 202.
    # /mcp/<profile> mounts one plane of the catalog (task #123); the same resolution runs
    # in the streaming Handler, via the one shared helper below.
    from ...mcp import handle as _mcp_handle
    profile, refusal = resolve_mcp_profile(req.path)
    if refusal is not None:
        return refusal
    message = req.body if isinstance(req.body, dict) else {}
    telemetry.record("mcp", surface=req.surface, method=str(message.get("method") or ""),
                     profile=profile or "full")
    resp = _mcp_handle(message, req.config, profile=profile)
    return (200, resp) if resp is not None else (202, {})


@route("GET", "/growth")
def get_growth(req):
    # the standing steering report: corpus health + how much safe growth remains. Aggregate
    # only, read-only — the keeper reads it; the harvester (tools/grow.py) is operator-run.
    from ... import growth as _growth
    m = dict(cached_scan("growth", lambda: _growth.measure(  # the heavy scan, cached per corpus version
        list(corpus.default_corpus().cards.values()))))
    m["recent"] = _growth.ledger_read(limit=8)                 # the light ledger tail stays fresh
    return ok(m)


@route("GET", "/library/health")
def get_library_health(req):
    # `gauges=1` adds the gauge panel: every invented ranking constant located on the
    # measured distribution, with vacuous/binding verdicts. Opt-in because the panel walks
    # the whole token index (~300k entries) — an operator's read, not a heartbeat's.
    h = dict(cached_scan("health", corpus.health))
    if str(req.query.get("gauges") or "") in ("1", "true", "yes"):
        h["gauges"] = cached_scan("gauges", corpus.gauges)
    return ok(h)


@route("GET", "/now")
def get_now(req):
    # The actual date and time, current at this call. An agent's own clock is months stale
    # (its training cutoff); a layer that stamps receipts with time must be able to TELL time.
    # Served no-store by the JSON layer; freshness is the entire point of this route.
    from ... import ops
    return ok(ops.now((req.query.get("tz") or "").strip() or None))


@route("POST", "/contact")
def post_contact(req):
    # A public "reach the keeper" form. Messages go straight to the KEEP (the operator window) —
    # persisted to a durable inbox and shown newest-first at the top of the dashboard. No email,
    # no address on the page. Honeypot + the rate limiter above guard it.
    from .. import contact as _contact
    r = _contact.submit(req.body)
    return ok(r) if r.get("ok") else err(400, r.get("error") or "could not send")


@route("GET", "/activity.json")
def get_activity_json(req):
    # UNDER THE HOOD (the owner, 2026-08-05): .com is the working surface; .org is the WITNESS,
    # so .org is where "what we are doing" belongs — a live feed of the work. Every seal is
    # ALREADY public at /s/<hash>, so a stream of recent seals leaks nothing new. Whitelist
    # the fields explicitly — hash/short/domain/verdict/kind/when — and NEVER dump a record
    # (no bodies, no claim text, no operator data; helm.json stays gated). Both surfaces:
    # the record of the work is not witness-only content.
    from ... import cas as _cas, capabilities as _caps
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
    return ok({"surface": req.surface, "recent": rows, "totals": totals,
               "note": "Every seal here is already public at /s/<hash>; this is the work, "
                        "in the open. Counts and verdicts only — nothing personal is shown."})


@route("GET", "/build.json")
def get_build_json(req):
    # DEPLOYMENT PROVENANCE (red team 2026-08-06, R-14/R-06): tie the SERVED contract to a hash
    # a reviewer can compare against the repository, so "is this finding fixed in production or
    # only in source?" is answerable without trusting us. Everything here is derived live from
    # the running code; it leaks nothing — profile NAMES + tool counts, protocol revisions, and
    # a catalog hash. No bodies, no keys, no personal data, no per-tool internals.
    import hashlib as _hl
    try:
        from ...mcp import server as _srv
        catalog = sorted(f"{t}:{eff}" for p in _srv.PROFILES.values()
                         for t, eff in p["tools"].items())
        cat_hash = _hl.sha256("\n".join(catalog).encode("utf-8")).hexdigest()
        profiles = {n: {"version": p.get("version"), "tools": len(p["tools"])}
                    for n, p in _srv.PROFILES.items()}
        protocol = {"supported": list(_srv.SUPPORTED_PROTOCOL_VERSIONS),
                    "default": _srv.negotiate_protocol_version(None)}
    except Exception as e:  # noqa: BLE001 — provenance must never 500 the surface
        return ok({"surface": req.surface, "unavailable": str(e)[:120]})
    try:
        from importlib.metadata import version as _ver
        pkg = _ver("concordance")
    except Exception:  # noqa: BLE001
        pkg = None
    return ok({
        "surface": req.surface,
        "package_version": pkg,
        "protocol": protocol,
        "profiles": profiles,
        "tool_catalog_hash": cat_hash,
        "note": ("Derived live from the running code. Compare tool_catalog_hash against the "
                 "repository to confirm which catalog is deployed. Profile names and counts "
                 "only — no bodies, keys, or personal data."),
    })


@route("GET", "/capabilities")
def get_capabilities(req):
    # The live capability statement — every public number computed now, with its definition
    # attached. UNGATED on both surfaces by design: what this engine can and cannot do is not
    # witness content, and a reader who cannot check our claims cannot trust them.
    from ... import capabilities as _caps
    from ... import doors as _doors
    from ...verifiers import scripture as _scr
    return ok(dict(_caps.statement(req.surface), doors=_doors.doors(), welcome=_doors.welcome(req.surface),
                   bible_languages=[x["lang"] for x in _scr.languages()]))


@route("GET", "/systems")
def get_systems(req):
    # THE SYSTEMS HANDICAP — operational health of every subsystem as one number each (a golf
    # handicap: low is strong) and one for the course. Computed live from real signals (tests on
    # disk, SOP presence, module resolution, the issue register) so it recomputes itself as the
    # foundation is laid. UNGATED: knowing what is out is not witness content. Feeds site/systems.html.
    from ... import systems as _systems
    return ok(_systems.report())


@route("GET", "/components")
def get_components(req):
    # THE COMPONENTS — the engine as a vacuum-tube computer (docs/COMPONENTS.md): every part by
    # primitive, on the one authority chain (Main→Steward→Conductor→Reflex→Scribe→witness), with
    # layer, earned evidence status, and the regulators' live readings. UNGATED like /systems —
    # knowing the machine's parts is not witness content. Feeds The Helm.
    from ... import components as _components
    return ok(_components.report())


@route("GET", "/kernel")
def get_kernel(req):
    # THE GATE KERNEL — the law, published where agents READ it. The five moves, the eight-rule
    # agent covenant, the six KINDS, the authority lattice, and the nine-field record. UNGATED:
    # the rules an agent must keep are not witness content, and a reader who cannot see the law
    # cannot be held to it. Agents: check a proposed state-change at POST /kernel/gate first.
    from ... import kernel as _kernel
    return ok(_kernel.doctrine())


@route("POST", "/kernel/gate")
def post_kernel_gate(req):
    # Route ONE proposed state-change through the kernel and return the verdict + the nine-field
    # record — so an agent can discern before it writes (the covenant: stop when the evidence is
    # incomplete). Pure: this DECIDES and records; it never persists, and it never replaces the
    # caller's own signature / consent checks on the actual write.
    from ... import kernel as _kernel
    if not isinstance(req.body, dict):
        return err(400, "a JSON object is required: {artifact, authority_in, evidence, witness, author, ...}")
    art = req.body.get("artifact")
    if not isinstance(art, dict):
        return err(400, "artifact must be an object (the thing entering or changing state)")
    asum = req.body.get("assumptions")
    rec = _kernel.gate(
        art,
        entered_as=str(req.body.get("entered_as") or ""),
        authority_in=str(req.body.get("authority_in") or "quarantined"),
        kind_hint=str(req.body.get("kind_hint") or ""),
        evidence=req.body.get("evidence"),
        witness=req.body.get("witness"),
        author=req.body.get("author"),
        contradicts=bool(req.body.get("contradicts")),
        error=req.body.get("error"),
        assumptions=tuple(str(x) for x in asum) if isinstance(asum, list) else (),
        wait_satisfied=bool(req.body.get("wait_satisfied", True)),
        in_kind_checked=bool(req.body.get("in_kind_checked", False)),
        content=str(req.body.get("content") or ""),
    )
    return ok({"record": rec.to_dict(), "generated": False})
