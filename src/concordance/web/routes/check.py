"""CHECK: a claim in; a verdict, the worked trail and a seal out. And the open questions, as tick sticks."""
from __future__ import annotations

from pathlib import Path

from ... import cas, telemetry
from ...derivation import answer
from ..routing import err, ok, route


@route("GET", "/seals")
def get_seals(req):
    from ... import seals as _seals
    base = "https://narrowhighway.org"
    return ok(_seals.summary(cite_base=base))


@route("GET", "/sticks")
def get_sticks(req):
    # THE TICK STICK (the owner, 2026-10-05): open questions with the marks the engine can stand behind
    from ... import tickstick as _ts
    return ok(_ts.listing())


@route("GET", "/stick")
def get_stick(req):
    from ... import tickstick as _ts
    sid = (req.query.get("id") or "").strip()
    if not sid:
        return err(400, "id required (GET /sticks lists them)")
    r = _ts.read(sid)
    if not r.get("ok"):
        to = _ts.alias(sid)          # a dead id a mark names (the stick audit, 2026-11-25): read the stick it means
        if to:
            r = _ts.read(to)
            if r.get("ok"):
                r["resolved_from"] = sid
    return ok(r) if r.get("ok") else err(404, r.get("error", "no such stick"))


@route("GET", "/sticks/graph")
def get_sticks_graph(req):
    # WHERE THE STICKS POINT (2026-11-25): the stick names a stick's statement, references and marks carry, read as
    # edges - resolved on this node, through the dead-link table, or left dead (a want). Drawn on site/map.html.
    from ... import stick_graph as _sg
    return ok(_sg.graph())


@route("GET", "/sticks/recheck")
def get_sticks_recheck(req):
    # THE STICK RE-CHECK (2026-11-25): every sealed mark on the sticks re-read - its record present, unaltered and
    # HOLDS, and whether today's catalog mints the same seal. Read-only; the nightly live assay and every deploy
    # gate read it through one probe, so a lost or altered record surfaces without anyone looking for it.
    from ... import stick_recheck as _rc
    r = _rc.recheck()
    r["problems"] = [p for p in r.get("problems") or [] if p.get("integrity") in _rc.FAILING][:50]
    return ok(r)


@route("POST", "/stick")
def post_stick(req):
    from ... import tickstick as _ts
    if not isinstance(req.body, dict):
        return err(400, "question required")
    r = _ts.create(str(req.body.get("question") or ""), str(req.body.get("statement") or ""), str(req.body.get("field") or ""),
                   [str(x) for x in (req.body.get("references") or [])] if isinstance(req.body.get("references"), list) else None)
    return ok(r) if r.get("ok") else err(400, r.get("error", "refused"))


@route("POST", "/tick")
def post_tick(req):
    # a sealed tick must name a HOLDS seal in this keeping; a cited tick must name its source
    from ... import tickstick as _ts
    if not isinstance(req.body, dict):
        return err(400, "stick, kind, claim required")
    r = _ts.tick(str(req.body.get("stick") or ""), str(req.body.get("kind") or ""), str(req.body.get("claim") or ""),
                 seal=str(req.body.get("seal") or ""), source=str(req.body.get("source") or ""),
                 up_to=req.body.get("up_to"), unit=str(req.body.get("unit") or ""), by=str(req.body.get("by") or ""))
    return ok(r) if r.get("ok") else err(400, r.get("error", "refused"))


@route("GET", "/chains")
def get_chains(req):
    # CHAINS / FLOORS / CONNECTIONS (the owner, 2026-10-07): walk a lineage of discovery from a floor, or
    # find where two chains CONNECT. Bounded traversal over the keeping's connection graph (ids only,
    # no bodies) — ?root=<card_id> for the lineage, or ?a=<id>&b=<id> for the meeting point.
    from ... import chains as _chains
    rel = (req.query.get("rel") or "enables").strip() or "enables"
    a = (req.query.get("a") or "").strip()
    b = (req.query.get("b") or "").strip()
    root = (req.query.get("root") or "").strip()
    # THE ONE MAP (the owner, 2026-10-09): ?floors=1 lists the floors the map page draws; ?floor=<id> reads one -
    # its parts, its open ends, and where the ends connect (or the recorded miss). Ids, titles, evidence only.
    if (req.query.get("floors") or "").strip():
        return ok({"floors": [{"id": f, "title": (_chains._default_get_card(f) or {}).get("title") or f}
                              for f in _chains.FLOORS]})
    floor = (req.query.get("floor") or "").strip()
    if floor:
        m = _chains.floor_map(floor)
        return ok(m) if m is not None else err(404, f"no card with id {floor!r}")
    for cid in (x for x in (a, b, root) if x):
        if _chains._default_get_card(cid) is None:
            return err(404, f"no card with id {cid!r}")      # a lineage of nothing is not a lineage
    if a and b:
        conn = _chains.intersect(a, b, rels={rel} if rel else None)
        return ok({"a": a, "b": b, "rel": rel, "connection": conn})
    if root:
        return ok(_chains.chain(root, rel=rel))
    return err(400, "give ?root=<card_id> for a lineage, or ?a=<id>&b=<id> for where two chains connect")


@route("GET", "/roots")
def get_roots(req):
    # THE CONCORDANCE OF REALITY (the owner, 2026-10-11): the Word under the map. ?node=<id> -> the verse a
    # node is anchored in or inherits (the LEAD); ?verse=<ref> -> every reality-node rooted in that
    # verse (the CONCORDANCE, outward); ?coverage=1 -> how much of reality is rooted. Found, never
    # generated — an anchor is the operator's discernment, kept, and every tie is a real verse/edge.
    from ... import roots as _roots
    node = (req.query.get("node") or "").strip()
    verse = (req.query.get("verse") or req.query.get("ref") or "").strip()
    weave = (req.query.get("weave") or "").strip()
    if (req.query.get("coverage") or "").strip():
        return ok(_roots.resolved_coverage())
    if weave:
        # THE UNIFIED ENTRY — a verse woven to everything: text, reality (roots), cross-refs (TSK),
        # original words (Strong's), commentary. Connect it all, keyed by the Word.
        return ok(_roots.entry(weave))
    if node:
        r = _roots.resolve(node)
        return ok(r) if r else ok({"node": node, "rooted": False,
                   "note": "not yet rooted in the Word — an open want (the engine suggests, the operator keeps)"})
    if verse:
        return ok(_roots.confirmations(verse))
    return err(400, "give ?node=<floor:card_floor_x | domain:x | stick:x> for its root (the lead), "
                     "?verse=<ref> for every node rooted there (the concordance), or ?coverage=1")


@route("GET", "/papers")
def get_papers(req):
    # FORAGE (the owner, 2026-10-11): search current theories/white papers across ALL domains (OpenAlex) to
    # see whether a theory fits an open want, or a structure in one field answers another. ?q=<query>
    # forages; ?fit=<structure> cross-references all domains for a structural fit (grouped by domain).
    # Found and CITED, never ingested: candidates to verify, not sealed truth; the keeping stays PD.
    from ... import papers as _papers
    q = (req.query.get("q") or req.query.get("query") or "").strip()
    fit = (req.query.get("fit") or "").strip()
    try:
        limit = int(req.query.get("limit") or (12 if fit else 8))
    except ValueError:
        limit = 8
    if fit:
        return ok(_papers.structural_fit(fit, limit=limit))
    if q:
        return ok(_papers.search(q, limit=limit))
    return err(400, "give ?q=<query> to forage current theories, or ?fit=<structural description> to "
                     "cross-reference all domains for a structural fit")


@route("GET", "/benchmarks")
def get_benchmarks(req):
    # THE ENGINE MEASURES ITSELF IN PUBLIC (Gen 3 · 7): the standing benchmarks as tools/benchmarks.py
    # measured them on this node (nightly, and at every deploy) — served from the file, with its age.
    import datetime as _dt
    import json as _bjson
    import os as _benv                      # own aliases: dispatch rebinds _os locally further down
    bp = Path(_benv.environ.get("CONCORDANCE_DATA_DIR", "").strip() or "data") / "benchmarks.json"
    try:
        b = _bjson.loads(bp.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return err(404, "benchmarks never run on this node (tools/benchmarks.py)")
    age_h = None
    try:
        t = _dt.datetime.fromisoformat(str(b.get("generated_at")))
        age_h = round((_dt.datetime.now(_dt.timezone.utc) - t).total_seconds() / 3600, 2)
    except (TypeError, ValueError):
        pass
    b["age_hours"] = age_h
    b["stale"] = (age_h is None) or (age_h > 36)
    by = (b.get("domains") or {}).pop("by_domain", None)
    if str(req.query.get("detail") or "") in ("1", "true"):
        b["domains"]["by_domain"] = by
    return ok(b)


@route("GET", "/specs")
def get_specs(req):
    # VERIFIERS AS DATA (Gen 3 · 2): every check this node holds as a spec — law, inputs, sources, seal
    from concordance_core.verifiers import spec as _spec
    return ok(_spec.catalog())


@route("POST", "/verify", "/derivation/verify")
def post_verify(req):
    # /derivation/verify is the 1.0-compatible alias (preserves the public moat contract).
    if not isinstance(req.body, dict):
        return err(400, "JSON object body required")
    # THE GATEWAY'S "VERIFIED OUT" DOOR, free-text case (the wedge, 2026-09-05): an agent hands us
    # a plain-language `claim` — we FIND the checkable claim(s), verify across the engine's domains,
    # and hand back a verdict + a permanent, re-checkable receipt. Proof, not "trust me." Nothing
    # generated; the text is not kept. What is kept, unless ?seal=0, is the receipt: each claim found, with
    # personal details taken out. The precise moat path (structured {steps}/{mode,params})
    # stays below unchanged — this only adds the plain-claim door GATEWAY.md points agents to.
    claim = str(req.body.get("claim") or req.body.get("text") or "").strip()
    if claim and not req.body.get("steps") and not req.body.get("mode"):
        from ... import audit as _audit
        from ... import airlock as _airlock
        seal_on = str(req.query.get("seal", "1")).lower() not in ("0", "false", "no", "off")
        # THE AIRLOCK (2026-09-25): remove context before the verifier sees it, reapply after. audit
        # only ever sees the de-identified, necessity-only skeleton (framing held on the caller's
        # side, PII placeheld); a claim that cannot be de-identified safely is QUARANTINED, never
        # sent. The seal already redacts (receipts.py) — this makes the whole path, extraction
        # included, structurally clean rather than clean only at the seal.
        passage = _airlock.through(claim, lambda skel: _audit.audit(skel, req.config, seal=seal_on),
                                   minimal=True)
        if passage.leaked:
            telemetry.record("verify", surface=req.surface, verdict="QUARANTINE", mode="claim",
                             sealed=False)
            return ok({"verdict": "QUARANTINE", "claims_found": 0, "held": 0, "broken": 0,
                       "unchecked": 0, "checks": [], "receipt": None, "generated": False,
                       "note": ("The claim could not be de-identified safely, so nothing was sent "
                                "to the verifier and nothing was sealed — strip the personal "
                                "details and try again.")})
        ar = passage.result
        seal = ar.get("seal") or {}
        receipt = seal.get("cite_url") or (f"/s/{seal['content_hash']}" if seal.get("content_hash") else None)
        telemetry.record("verify", surface=req.surface, verdict=ar.get("verdict"),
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
            from ... import factfind as _ff
            try:
                out.update(_ff.verify_fallback(claim, passage.checked))
            except Exception:  # noqa: BLE001 — the find is a bonus; never break the verify answer
                pass
        return ok(out)
    dom = "mathematics"
    if isinstance(req.body.get("steps"), list):
        if not all(isinstance(s, dict) for s in req.body["steps"]):
            return err(400, "each step is an object: {id, domain, spec}")
        res = answer(req.body["steps"])
        if req.body["steps"]:
            dom = str(req.body["steps"][0].get("domain") or "mathematics")
    elif req.body.get("mode"):
        res = answer([{"id": "b", "domain": "mathematics", "spec": req.body}])
    else:
        return err(400, "body must have 'steps' or {mode, params}")
    # Mint the receipt: a verdict alone is "trust me"; the seal is re-checkable. ?seal=0 opts out.
    seal_on = str(req.query.get("seal", "1")).lower() not in ("0", "false", "no", "off")
    # A SCHEMA_ERROR checked nothing, so there is nothing to seal.
    from ... import receipts
    res = receipts.attach(res, config=req.config, domain=dom, enabled=seal_on and res["verdict"] != "SCHEMA_ERROR")
    telemetry.record("verify", surface=req.surface, verdict=res.get("verdict"),
                     mode=str(req.body.get("mode") or "steps"), sealed=bool(res.get("seal")))
    return ok(res)


@route("POST", "/chess")
def post_chess(req):
    # Chess as a deterministic verifier (game theory, applied): is this move legal, is the side
    # to move in check / checkmate / stalemate, what is the material — decided by the rules of
    # chess (move generator proven by perft), and sealed like any other verdict. It does not
    # play; it states what is true. Body: {fen, claim, move?}; claim ∈
    # {legal_move, check, checkmate, stalemate, material}.
    if not isinstance(req.body, dict) or not str(req.body.get("fen") or "").strip():
        return err(400, "fen required")
    from concordance_core import chess as _chess
    res = _chess.verify(str(req.body["fen"]), str(req.body.get("claim") or "check"),
                        move=(str(req.body["move"]) if req.body.get("move") else None))
    seal_on = str(req.query.get("seal", "1")).lower() not in ("0", "false", "no", "off")
    from ... import receipts
    res = receipts.attach(res, config=req.config, domain="chess", enabled=seal_on)
    telemetry.record("chess", surface=req.surface, verdict=res.get("verdict"),
                     sealed=bool(res.get("seal")))
    return ok(res)


@route("POST", "/conductor/manufacture")
def post_conductor_manufacture(req):
    # THE CONDUCTOR'S SHOP CALC DOOR (M2): route an engineering claim + its MFG numbers through the
    # engine's own manufacturing verifier -> seal -> hash-chained ledger, and report the disposition
    # (CALCULATED/CONTROLLED/PROVISIONAL/OPEN). Connects organs, rebuilds none; the engine verifies
    # the calc, the engineer decides the label; crisis outranks all. Body: {claim, calc, disposition?}.
    if not isinstance(req.body, dict):
        return err(400, "JSON object body required")
    claim = str(req.body.get("claim") or "").strip()
    calc = req.body.get("calc")
    if not claim:
        return err(400, "a claim is required")
    if not isinstance(calc, dict) or not calc:
        return err(400, "calc must be a non-empty MFG_VERIFY spec object")
    from ... import manufacture as _manufacture
    res = _manufacture.manufacture(claim, calc, disposition=req.body.get("disposition"), config=req.config)
    telemetry.record("manufacture", surface=req.surface, verdict=res.get("verdict"))
    return ok(res)


# THE TRAJECTORY OF A PATH (the owner, 2026-10-06): success guides, failure narrows. GET ?path= measures
# a path's trajectory (Wilson floor + direction); POST {path, success, seal|witness} records an
# outcome (a SUCCESS needs a witness — never self-graded; a FAILURE is recorded freely).
@route("GET", "/trajectory")
def get_trajectory(req):
    from ... import trajectory as _traj
    if req.query.get("tree"):
        return ok(_traj.tree(str(req.query["tree"])))
    if req.query.get("balance"):
        return ok(_traj.balance(str(req.query["balance"])))
    if req.query.get("standard"):
        return ok(_traj.standard(str(req.query["standard"])) or {"detail": "no proven standard yet"})
    if req.query.get("downline"):
        return ok(_traj.downline_value(str(req.query["downline"])))
    if req.query.get("fruit"):
        return ok(_traj.fruit(str(req.query["fruit"])))
    pth = str(req.query.get("path") or "").strip()
    if not pth:
        return err(400, "path required (?path=… · or ?tree=/?balance=/?standard=<unit>)")
    return ok(_traj.measure(pth))


@route("POST", "/trajectory")
def post_trajectory(req):
    from ... import trajectory as _traj
    if not isinstance(req.body, dict) or not str(req.body.get("path") or "").strip():
        return err(400, "body {path, success, seal|witness, parent?} required")
    r = _traj.record(str(req.body["path"]), bool(req.body.get("success")),
                     seal=str(req.body.get("seal") or ""), witness=str(req.body.get("witness") or ""),
                     note=str(req.body.get("note") or ""), parent=str(req.body.get("parent") or ""))
    if not r.get("ok"):
        return err(400, r.get("error") or "could not record")
    return ok(r)


@route("GET", "/path")
def get_path(req):
    # Wayfinding — a floorplan of the keeping. Given what you're asking (q) and optionally the
    # thread you're in, return where you stand, the connected rooms (on-topic by construction),
    # where you've been, and the next step. Deterministic; reads only.
    from ... import wayfind as _wf
    return ok(_wf.path(q=(req.query.get("q") or "").strip() or None,
                       thread_id=(req.query.get("thread") or "").strip() or None))


@route("POST", "/audit")
def post_audit(req):
    # The Auditor: deterministic extractors find every checkable claim in a pasted text,
    # the moat verifies the lot, one sealed coverage report comes back. Extraction is
    # conservative — it would rather miss a claim than check the wrong one.
    if not isinstance(req.body, dict) or not str(req.body.get("text") or "").strip():
        return err(400, "text required")
    from ... import audit as _audit
    seal_on = str(req.query.get("seal", "1")).lower() not in ("0", "false", "no", "off")
    res = _audit.audit(str(req.body["text"]), req.config, seal=seal_on)
    telemetry.record("audit", surface=req.surface, verdict=res.get("verdict"),
                     claims=res.get("claims_found", 0), sealed=bool(res.get("seal")))
    return ok(res)


@route("POST", "/context/run")
def post_context_run(req):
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
        return err(403, "the context loop runs only on a sovereign node — set "
                         "CONCORDANCE_SOVEREIGN_NODE to enable it on your own machine; on the shared "
                         "server, strip locally and send only the skeleton to /verify")
    if not isinstance(req.body, dict) or not str(req.body.get("text") or "").strip():
        return err(400, "text required")
    from ... import context as _context
    seal_on = str(req.query.get("seal", "1")).lower() not in ("0", "false", "no", "off")
    res = _context.run_verified(str(req.body["text"]), config=req.config, seal=seal_on)
    telemetry.record("context_run", surface=req.surface, verdict=res.get("status"))
    return ok(res)


# FIND_VERIFIER — the deterministic claim->domain resolver (no model): ranked domain candidates
# to confirm then pass to /verify. The data twin of the find_verifier tool and the /ask resolver.
@route("GET", "/find_verifier")
def get_find_verifier(req):
    q = (req.query.get("q") or req.query.get("query") or "").strip()
    if not q:
        return err(400, "q required")
    from ... import domain_resolver as _dr
    return ok(_dr.find(q, req.config.surface))


# ── THE EXPERT FACES — callable life-domain servants (the Steward, Tutor, Social Worker, Theorist).
# A face is a deterministic COMPOSER: it ARRANGES existing verifiers + shelves + discernment for a
# life-domain and never generates. Additive — the ordinary front door (/ask) is untouched; a caller
# consults a face explicitly. See docs/EXPERT_FACES.md.
@route("GET", "/recombine")
def get_recombine(req):
    # The expressive half of the Cubo model: SPEAK from the live keeping by recombining found,
    # verbatim clauses over the frame — nothing generated; references resolved found-for-found.
    q = (req.query.get("q") or "").strip()
    if not q:
        return err(400, "q required")
    subject = (req.query.get("lang") or "en").strip() or "en"
    from ... import recombine as _recombine
    return ok(_recombine.answer(q, subject=subject))


@route("POST", "/gates")
def post_gates(req):
    # THE FOUR GATES — a decision walked RED → FLOOR → BROTHERS → GOD, deterministically (four_gates.py): the
    # constraints and the kernel's witness rule, the faces for the facts, the Shepherd for the Word. No model.
    from ... import four_gates as _gates
    b = req.body if isinstance(req.body, dict) else {}
    action = str(b.get("action") or b.get("text") or "").strip()
    if not action:
        return err(400, "action required")
    return ok(_gates.run(action, config=req.config, witness=b.get("witness"), author=b.get("author")))


@route("GET", "/seal")
def get_seal(req):
    h = (req.query.get("hash") or "").strip()
    if not h:
        return err(400, "hash required")
    rec = cas.fetch_anywhere(h)   # the CAS object, or the card that carries it
    telemetry.record("seal_fetch", surface=req.surface, found=rec is not None)
    if rec is None:
        return err(404, "seal not found")
    return ok(rec)


@route("GET", "/almanac")
def get_almanac(req):
    # The Almanac — 1.0 claims RE-SEALED on the live 2.0 engine (verified-only). Secular,
    # freely surfaced: every entry carries a fresh live receipt, nothing archived-pending.
    from ... import almanac as almanac_mod
    aid = (req.query.get("id") or "").strip()
    if aid:
        rec = almanac_mod.get(aid)
        return ok(rec) if rec is not None else err(404, "almanac entry not found")
    q = (req.query.get("q") or "").strip()
    if q:
        return ok(almanac_mod.search(q))
    cat = (req.query.get("category") or "").strip()
    return ok(almanac_mod.list_entries(cat))


@route("POST", "/attest")
def post_attest(req):
    # Phase 2 of binding an identity to a record: you signed its content_hash on your own
    # machine; we verify and record the witness. No private key is accepted here or anywhere.
    if not isinstance(req.body, dict) or not str(req.body.get("content_hash") or "").strip():
        return err(400, "content_hash and attestation required")
    from ... import attest as _attest
    return ok(_attest.bear_witness(str(req.body["content_hash"]), req.body.get("attestation") or {}))


@route("GET", "/attest")
def get_attest(req):
    from ... import attest as _attest
    h = (req.query.get("hash") or req.query.get("content_hash") or "").strip()
    if not h:
        return err(400, "hash required")
    return ok(_attest.witnesses(h))


@route("GET", "/unchecked/answer")
@route("POST", "/unchecked/answer")
def unchecked_answer(req):
    # THE DOOR THE ASK POINTS AT. `present.derive` puts these links on every engine-written
    # card, so if this route did not exist the guarantee would be a 404 — worse than saying
    # nothing, because it looks like an invitation and is a dead end.
    #
    # GET is accepted deliberately: the link in the card must work for a reader with no
    # scripts, no account and no key, which is most of the people this is for. Nothing here is
    # destructive — an answer is an append to a log, and a single verdict cannot erase a card.
    from ... import unchecked as _unchecked
    src = req.body if (req.method == "POST" and isinstance(req.body, dict)) else req.query
    r = _unchecked.answer(str(src.get("card") or src.get("card_id") or ""),
                          str(src.get("verdict") or ""),
                          by=str(src.get("by") or ""), note=str(src.get("note") or ""),
                          attestation=(src.get("attestation")
                                       if isinstance(src.get("attestation"), dict) else None))
    return ok(r) if r.get("ok") else err(400, r.get("reason", "could not record the answer"))


@route("GET", "/unchecked")
def get_unchecked(req):
    # What the engine has written that no one has looked at yet. A library that publishes its
    # own unchecked list is harder to fool than one that waits to be audited.
    from ... import unchecked as _unchecked
    try:
        _lim = int(req.query.get("limit") or 100)
    except (TypeError, ValueError):
        _lim = 100                               # bad limit -> the default, never a 500 (red-team #6)
    return ok(_unchecked.standing(limit=_lim))
