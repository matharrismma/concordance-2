"""KEEP: what is a person's own: their key, profile, threads, studies, journal, coach and plan."""
from __future__ import annotations

from ... import corpus, telemetry
from ..routing import err, ok, route
from ..shared import thread_is_private


@route("GET", "/bind/challenge")
def get_bind_challenge(req):
    # A single-use nonce. Sign it with the private key on your drive to prove possession.
    from ... import binding as binding_mod
    return ok(binding_mod.challenge((req.query.get("public_key") or "").strip()))


@route("POST", "/bind")
def post_bind(req):
    # The key on your drive IS the identity (docs/THE_COMPANION.md §4.2). No account, no
    # password, no row about you: we store a public key and the ids of threads we already
    # hold. Possession of the drive is the whole proof — and there is no recovery backdoor,
    # because a backdoor we could open for you can be opened without you.
    from ... import binding as binding_mod
    if not isinstance(req.body, dict):
        return err(400, "JSON object body required")
    r = binding_mod.claim((req.body.get("public_key") or "").strip(), req.body.get("nonce"),
                          req.body.get("signature"),
                          (req.body.get("thread_id") or "").strip() or None)
    return ok(r) if r.get("ok") else err(403, r.get("error", "not proven"))


@route("POST", "/book")
def post_book(req):
    # The Book of Days — answers only to the key on your drive. Written by you, indexed by
    # us: notes are stored verbatim, derived pointers are labelled with what produced them,
    # amend keeps the prior text, forget is a real delete, export hands you everything.
    # Every op spends a single-use challenge, so send each proof exactly once.
    from ... import binding as binding_mod, bookofdays as book_mod
    if not isinstance(req.body, dict):
        return err(400, "JSON object body required")
    owner = binding_mod.prove((req.body.get("public_key") or "").strip(),
                              req.body.get("nonce"), req.body.get("signature"))
    if not owner:
        return err(403, "not proven — sign a fresh challenge with the key on your drive")
    op = str(req.body.get("op") or "read").strip()
    try:
        limit = max(1, min(int(req.body.get("limit") or 100), 500))
    except (TypeError, ValueError):
        limit = 100
    if op == "read":
        return ok(book_mod.entries(owner, limit=limit))
    if op == "export":
        return ok(book_mod.export(owner))
    if op == "write":
        r = book_mod.write(owner, req.body.get("text") or "")
    elif op == "amend":
        r = book_mod.amend(owner, str(req.body.get("entry_id") or "").strip(),
                           req.body.get("text") or "")
    elif op == "forget":
        r = book_mod.forget(owner, str(req.body.get("entry_id") or "").strip())
    elif op == "derive":
        r = book_mod.derive(owner, str(req.body.get("thread_id") or "").strip())
    else:
        return err(400, "unknown op — read|write|amend|forget|derive|export")
    return ok(r) if r.get("ok") else err(400, r.get("error", "refused"))


@route("POST", "/inlet")
def post_inlet(req):
    # Bring anything. The Router names the member, the Scribe records it verbatim, and the
    # receipt says exactly where it went — nothing is filed invisibly. Answers to your key.
    from ... import binding as binding_mod, inlet as inlet_mod
    if not isinstance(req.body, dict):
        return err(400, "JSON object body required")
    who = binding_mod.prove((req.body.get("public_key") or "").strip(),
                            req.body.get("nonce"), req.body.get("signature"))
    if not who:
        return err(403, "not proven — sign a fresh challenge with the key on your drive")
    r = inlet_mod.receive(who, req.body.get("text") or "",
                          thread_id=str(req.body.get("thread_id") or "").strip(),
                          surface=req.surface)
    return ok(r) if r.get("ok") else err(400, r.get("error", "nothing brought"))


@route("POST", "/returns")
def post_returns(req):
    # What should come back right now, and why — time (a deferral came due), state (sealed
    # work gone quiet), or concordance (the keeping speaks to what you keep carrying).
    # Every item answers "why now?"; nothing is inferred and nothing is generated.
    from ... import binding as binding_mod, inlet as inlet_mod
    if not isinstance(req.body, dict):
        return err(400, "JSON object body required")
    who = binding_mod.prove((req.body.get("public_key") or "").strip(),
                            req.body.get("nonce"), req.body.get("signature"))
    if not who:
        return err(403, "not proven — sign a fresh challenge with the key on your drive")
    try:
        limit = max(1, min(int(req.body.get("limit") or 10), 50))
    except (TypeError, ValueError):
        limit = 10
    return ok(inlet_mod.returns(who, limit=limit))


@route("POST", "/fork")
def post_fork(req):
    # Branch a thread at a turn. The shared past keeps its hashes, so ancestry is PROVABLE
    # rather than asserted. A thread bound to a key may only be forked by that key.
    from ... import binding as binding_mod, branch as branch_mod
    if not isinstance(req.body, dict):
        return err(400, "JSON object body required")
    tid = str(req.body.get("thread_id") or "").strip()
    bound_to = binding_mod.owner_of(tid)
    if bound_to:
        who = binding_mod.prove((req.body.get("public_key") or "").strip(),
                                req.body.get("nonce"), req.body.get("signature"))
        if who != bound_to:
            return err(403, "this thread is bound to a key — prove it to fork it")
    seq = req.body.get("seq")
    try:
        seq = None if seq is None else int(seq)
    except (TypeError, ValueError):
        return err(400, "seq must be an integer")
    r = branch_mod.fork(tid, seq)
    return ok(r) if r.get("ok") else err(400, r.get("error", "refused"))


@route("GET", "/thread/lineage")
def get_thread_lineage(req):
    _tid = (req.query.get("id") or req.query.get("thread_id") or "").strip()
    if _tid and thread_is_private(_tid):
        return err(403, "this conversation is bound to a key — it is not readable without it")
    # Where a thread came from, and how much of the past it genuinely shares (by hash).
    from ... import branch as branch_mod
    r = branch_mod.lineage((req.query.get("id") or req.query.get("thread_id") or "").strip())
    return ok(r) if r.get("ok") else err(404, r.get("error", "no such thread"))


@route("POST", "/defer")
def post_defer(req):
    # Hand a thread or a note forward to a member and a time — "the Steward has this in
    # April". `due` is what lets the companion bring something back when it matters.
    from ... import binding as binding_mod, branch as branch_mod
    if not isinstance(req.body, dict):
        return err(400, "JSON object body required")
    who = binding_mod.prove((req.body.get("public_key") or "").strip(),
                            req.body.get("nonce"), req.body.get("signature"))
    if not who:
        return err(403, "not proven — sign a fresh challenge with the key on your drive")
    op = str(req.body.get("op") or "due").strip()
    if op == "due":
        return ok(branch_mod.due(who))
    if op == "pending":
        return ok(branch_mod.pending(who))
    if op == "defer":
        r = branch_mod.defer(who, member=str(req.body.get("member") or ""),
                             when=req.body.get("when"), note=str(req.body.get("note") or ""),
                             thread_id=str(req.body.get("thread_id") or "").strip())
    elif op == "release":
        r = branch_mod.release(who, str(req.body.get("item_id") or "").strip())
    else:
        return err(400, "unknown op — defer|due|pending|release")
    return ok(r) if r.get("ok") else err(400, r.get("error", "refused"))


@route("GET", "/thread/recalled")
def get_thread_recalled(req):
    # What this conversation left behind that was worth recalling — seals, verses, words.
    _tid = (req.query.get("id") or req.query.get("thread_id") or "").strip()
    if _tid and thread_is_private(_tid):
        return err(403, "this conversation is bound to a key — it is not readable without it")
    from ... import recall as _recall
    return ok(_recall.recalled(_tid))


@route("GET", "/thread/digest")
def get_thread_digest(req):
    _tid = (req.query.get("id") or req.query.get("thread_id") or "").strip()
    if _tid and thread_is_private(_tid):
        return err(403, "this conversation is bound to a key — it is not readable without it")
    # An INDEX of a thread, never a summary: what was verified and sealed, what Scripture
    # it cited, which words recur, whether the chain is intact. Counted, not judged —
    # nothing is compressed away, because summarising would mean generating.
    from ... import distill as distill_mod
    tid = (req.query.get("id") or req.query.get("thread_id") or "").strip()
    r = distill_mod.digest(tid)
    return ok(r) if r.get("ok") else err(404, r.get("error", "no such thread"))


@route("GET", "/thread/recall")
def get_thread_recall(req):
    _tid = (req.query.get("id") or req.query.get("thread_id") or "").strip()
    if _tid and thread_is_private(_tid):
        return err(403, "this conversation is bound to a key — it is not readable without it")
    # Retrieval INTO the chain — the exchanges themselves, verbatim, with why each matched.
    # This is what replaces "summarise the old turns": the past is retrieved, not rewritten.
    from ... import distill as distill_mod
    tid = (req.query.get("id") or req.query.get("thread_id") or "").strip()
    try:
        limit = max(1, min(int(req.query.get("limit", "5")), 25))
    except (TypeError, ValueError):
        limit = 5
    r = distill_mod.recall(tid, req.query.get("q") or "", limit=limit)
    return ok(r) if r.get("ok") else err(404, r.get("error", "no such thread"))


@route("POST", "/days")
def post_days(req):
    # Your days: time + concentration, counted from the conversations THIS BROWSER holds.
    # POST, not GET, because a roster of thread ids is personal and belongs in a body rather
    # than a query string that lands in access logs and history. Nothing is enumerated here:
    # ids the caller does not hold simply return nothing, and crisis is never charted.
    if not isinstance(req.body, dict) or not isinstance(req.body.get("thread_ids"), list):
        return err(400, "thread_ids (a list) required")
    try:
        tz = int(req.body.get("tz_offset_minutes") or 0)
    except (TypeError, ValueError):
        tz = 0
    tz = max(-840, min(840, tz))
    from ... import days as _days
    res = _days.chart(req.body["thread_ids"], tz_offset_minutes=tz)
    telemetry.record("days", surface=req.surface, threads=res.get("threads_found", 0))
    return ok(res)


@route("POST", "/pins")
def post_pins(req):
    # what the pages this browser holds are still carrying. POST: ids are personal.
    if not isinstance(req.body, dict) or not isinstance(req.body.get("thread_ids"), list):
        return err(400, "thread_ids (a list) required")
    from ... import pins as _pins
    return ok(_pins.collect(req.body["thread_ids"]))


@route("POST", "/pins/done")
def post_pins_done(req):
    if not isinstance(req.body, dict) or not req.body.get("thread_id") or not req.body.get("id"):
        return err(400, "thread_id and id required")
    from ... import pins as _pins
    res = _pins.done(str(req.body["thread_id"]), str(req.body["id"]))
    return ok(res) if res.get("ok") else err(404, res.get("error", "not found"))


@route("POST", "/journal")
def post_journal(req):
    # The Journal: keep the day's ideas/writings — the extra that rescues what chats waste.
    if not isinstance(req.body, dict) or not str(req.body.get("text") or "").strip():
        return err(400, "text required")
    from ... import stacks
    topics = req.body.get("topics") if isinstance(req.body.get("topics"), list) else None
    r = stacks.journal_add(str(req.body["text"]), kind=str(req.body.get("kind") or "idea"), topics=topics)
    telemetry.record("journal", surface=req.surface, kind=str(req.body.get("kind") or "idea"))
    return ok(r)


@route("POST", "/steward/budget")
def post_steward_budget(req):
    # Steward: the honest arithmetic of a household, sealed. It shows; it never moves money.
    if not isinstance(req.body, dict):
        return err(400, "JSON object required")
    from ... import steward
    b = steward.budget(req.body.get("income"), req.body.get("expenses") or [])
    # Seal the math in exact integer cents — a receipt for your money (the moat applied to finance).
    inc_c, tot_c, net_c = round(b["income"] * 100), round(b["total_expenses"] * 100), round(b["net"] * 100)
    from ...derivation import verify as _verify
    from ... import receipts
    res = _verify({"mode": "equality",
                   "params": {"expr_a": str(net_c), "expr_b": f"({inc_c})-({tot_c})", "variables": {}}})
    b["seal"] = receipts.attach(res, config=req.config, domain="mathematics").get("seal")
    telemetry.record("steward", surface=req.surface, op="budget", sealed=bool(b.get("seal")))
    return ok(b)


@route("POST", "/steward/cost-destroyed")
def post_steward_cost_destroyed(req):
    if not isinstance(req.body, dict):
        return err(400, "JSON object required")
    from ... import steward
    return ok(steward.cost_destroyed(req.body.get("items") or []))


@route("POST", "/steward/ask")
def post_steward_ask(req):
    # Free-text to Steward: the boundary, enforced — money-move/advice is declined + pointed back.
    if not isinstance(req.body, dict) or not str(req.body.get("text") or "").strip():
        return err(400, "text required")
    from ... import steward
    g = steward.money_guardrail(str(req.body["text"]))
    return ok(g if g else {"kind": "ok", **steward.guidance()})


# Coach — the Shepherd as a K-3 reading tutor. READ-ONLY teaching is the floor (NOT gated); it
# finds + presents the operator's authored curriculum, never generates a lesson, never grades a child.
@route("POST", "/coach/mastery")
def post_coach_mastery(req):
    # Seal an HONEST INTEGER count of completed units — the moat's math applied to progress, never
    # to the person. Mirrors /steward/budget EXACTLY: hand the derivation-shaped result to
    # receipts.attach (it reads verdict+trail; re-runs NO verifier), so no derivation import here.
    if not isinstance(req.body, dict):
        return err(400, "JSON object required")
    from ... import coach, receipts
    out = coach.mastery(req.body.get("completed") or [])
    m = coach.mastery_result(req.body.get("completed") or [])
    out["seal"] = receipts.attach(m["result"], config=req.config, domain="mathematics").get("seal")
    telemetry.record("coach", surface=req.surface, op="mastery", sealed=bool(out.get("seal")))
    return ok(out)


# Sovereign, portable identity — the person owns a keypair; we reference only the public key.
# SECURITY (red-team P0, 2026-07-25): keys are BORN ON THE DEVICE. The server never mints and
# returns a private key over the wire (it would transit the server + land in an agent's context).
# Create yours client-side (the covenant client from four verses, or a local keygen); the server
# only ever verifies PUBLIC keys.
@route("POST", "/identity/create")
def post_identity_create(req):
    telemetry.record("identity", surface=req.surface, op="create_refused_remote")
    return err(400, "identity keys are created on your device — never by the server. Derive one "
                     "from your four covenant verses (the covenant client) or generate one "
                     "locally; the server only verifies public keys (/identity/verify).")


@route("POST", "/identity/verify")
def post_identity_verify(req):
    if not isinstance(req.body, dict):
        return err(400, "JSON object required")
    from ... import identity
    good = identity.verify(str(req.body.get("public_key") or ""), req.body.get("message") or "",
                           str(req.body.get("sig") or ""))
    return ok({"ok": bool(good)})


# PROFILE — your keeping, keyed by your fingerprint. Optional, sovereign, no account, no password.
# The server creates NO keys (see /identity/create) and stores no secret: a human derives their key
# from their verses on their own device, an agent holds one; both sign their own writes. The default
# is anonymous — no key, no profile.
@route("GET", "/profile")
def get_profile(req):
    fp = (req.query.get("fp") or "").strip()
    if not fp:
        return err(400, "fp required (your fingerprint, from your public key)")
    from ... import profile as _profile
    return ok({"id": fp, "profile": _profile.get(fp)})


@route("GET", "/profile/served")
def get_profile_served(req):
    # SERVING — what has come back for you: your wants, met by the keeping, or still sought (honest).
    fp = (req.query.get("fp") or "").strip()
    if not fp:
        return err(400, "fp required")
    from ... import profile as _profile
    from ... import serve as _serve
    wants = _profile.get(fp).get("wants") or []
    return ok({"id": fp, **_serve.returns(wants)})


@route("GET", "/profile/community")
def get_profile_community(req):
    # COMMUNITY — the fellowship is GATED behind the narrow path (the owner: they must be a confessing
    # Christian to see other members). An OPEN read never reveals a member, so this returns only the
    # narrow-path invitation. To actually see a member's fellowship — your own, or another's once you
    # have confessed — POST a SIGNED request to /profile/community/view (the signature proves your key,
    # so the gate cannot be walked past by quoting a fingerprint).
    from ... import community as _community
    return ok({"id": (req.query.get("fp") or "").strip(),
               **_community.for_member((req.query.get("fp") or "").strip(), viewer_fp=None),
               "view": "POST /profile/community/view (signed) to see a member's fellowship"})


@route("GET", "/profile/path")
def get_profile_path(req):
    # DISCIPLESHIP — a member's walked path with the coach, computed from their own progress (`done`).
    fp = (req.query.get("fp") or "").strip()
    if not fp:
        return err(400, "fp required")
    from ... import disciple as _disciple
    return ok({"id": fp, **_disciple.walk(fp)})


@route("POST", "/profile/community/signable")
def post_profile_community_signable(req):
    # The exact bytes a viewer signs to see a member's fellowship (the narrow-path gate is applied after
    # the signature verifies). Computed here for correctness; a sovereign client may compute them itself.
    if not isinstance(req.body, dict) or not str(req.body.get("public_key") or "").strip():
        return err(400, "public_key required")
    from ... import community as _community
    canon = _community.signable_view(str(req.body["public_key"]), str(req.body.get("member") or ""),
                                      str(req.body.get("nonce") or ""))
    return ok({"signable": canon.decode("utf-8"),
               "note": "sign these exact bytes with your private key, then POST /profile/community/view"})


@route("POST", "/profile/community/view")
def post_profile_community_view(req):
    # SIGNED fellowship view. The viewer proves their key; their fingerprint is derived from it, then the
    # narrow-path gate decides: your own in full, a confessor sees the member, anyone else is shown the
    # invitation (200 with the gate). A bad signature is refused — the gate cannot be walked past.
    if not isinstance(req.body, dict):
        return err(400, "body required")
    from ... import community as _community
    r = _community.view(str(req.body.get("public_key") or ""), str(req.body.get("member") or ""),
                        str(req.body.get("nonce") or ""), str(req.body.get("signature") or ""))
    if r.get("ok") or r.get("gated"):
        return ok(r)                            # served, or the narrow-path invitation — both 200
    return err(403, r.get("error") or "cannot view the fellowship")


@route("POST", "/profile/signable")
def post_profile_signable(req):
    # The exact bytes to sign with your private key — computed here for correctness; a sovereign
    # client may compute them itself. Nothing is stored, no key is seen.
    if not isinstance(req.body, dict) or not str(req.body.get("public_key") or "").strip():
        return err(400, "public_key required")
    from ... import profile as _profile
    try:
        _ts = int(req.body.get("ts") or 0)
    except (TypeError, ValueError):
        _ts = 0
    canon = _profile.signable(str(req.body["public_key"]), req.body.get("patch") or {},
                              str(req.body.get("nonce") or ""), op=str(req.body.get("op") or "put"), ts=_ts)
    return ok({"signable": canon.decode("utf-8"),
               "note": "sign these exact bytes with your private key, then POST /profile/save"})


@route("POST", "/profile/save")
def post_profile_save(req):
    # SIGNED write. The server verifies your signature against your public key, then saves — only
    # the key's owner can write, no password, replay refused.
    if not isinstance(req.body, dict):
        return err(400, "JSON object required")
    from ... import profile as _profile
    try:
        _ts = int(req.body.get("ts") or 0)
    except (TypeError, ValueError):
        _ts = 0
    res = _profile.put(str(req.body.get("public_key") or ""), req.body.get("patch") or {},
                       str(req.body.get("nonce") or ""), str(req.body.get("signature") or ""), ts=_ts)
    if res.get("ok") and isinstance(req.body.get("patch"), dict) and req.body["patch"].get("wants"):
        # SERVING — a member's stated wants become the hive's work (deduped; the queue fills them).
        from ... import serve as _serve
        _serve.take([str(w) for w in req.body["patch"]["wants"] if isinstance(w, str)])
    telemetry.record("profile", surface=req.surface, op="save", saved=bool(res.get("ok")))
    return ok(res) if res.get("ok") else err(403, res.get("error") or "refused")


@route("POST", "/profile/erase")
def post_profile_erase(req):
    # SIGNED erase — it is yours to take back.
    if not isinstance(req.body, dict):
        return err(400, "JSON object required")
    from ... import profile as _profile
    try:
        _ts = int(req.body.get("ts") or 0)
    except (TypeError, ValueError):
        _ts = 0
    res = _profile.delete(str(req.body.get("public_key") or ""), str(req.body.get("nonce") or ""),
                          str(req.body.get("signature") or ""), ts=_ts)
    telemetry.record("profile", surface=req.surface, op="erase", saved=bool(res.get("ok")))
    return ok(res) if res.get("ok") else err(403, res.get("error") or "refused")


# Badges — a re-checkable receipt pointing at N seals that still stand. NEVER a competency claim.
@route("POST", "/badges")
def post_badges(req):
    if not isinstance(req.body, dict):
        return err(400, "JSON object required")
    seal_hashes = req.body.get("seal_hashes")
    if not isinstance(seal_hashes, list):
        return err(400, "seal_hashes (list) required")
    from ... import badges
    # Issues UNSIGNED — "the evidence, not the signature, is the badge". Bind your identity
    # afterward by signing the returned content_hash locally and POSTing it to /attest.
    out = badges.issue_badge(seal_hashes, subject_id=req.body.get("subject_id"),
                             title=str(req.body.get("title") or ""),
                             )
    telemetry.record("badge", surface=req.surface, op="issue", checks=int(out.get("checks", 0)))
    return ok(out)


# Shared study — a superposition stack: one card lives once, referenced; portable, optionally signed.
@route("POST", "/study")
def post_study(req):
    if not isinstance(req.body, dict) or not str(req.body.get("key") or "").strip():
        return err(400, "key required")
    from ... import badges
    return ok(badges.study_create(str(req.body["key"]), req.body.get("cards") or []))


@route("POST", "/study/export")
def post_study_export(req):
    if not isinstance(req.body, dict) or not str(req.body.get("key") or "").strip():
        return err(400, "key required")
    from ... import badges
    # Returns the bundle and its content_hash; sign that hash locally and POST /attest to bind
    # your identity to it. No private key crosses the wire.
    return ok(badges.study_export(str(req.body["key"])))


@route("POST", "/study/import")
def post_study_import(req):
    if not isinstance(req.body, dict):
        return err(400, "JSON object required")
    from ... import badges
    return ok(badges.study_import(req.body.get("bundle") or req.body,
                                  study_key=req.body.get("key"),
                                  verify_signature=bool(req.body.get("verify_signature"))))


# The Deck — a conversation as a resumable, searchable, tamper-evident chain (threads).
@route("GET", "/thread")
def get_thread(req):
    _tid = (req.query.get("id") or req.query.get("thread_id") or "").strip()
    if _tid and thread_is_private(_tid):
        return err(403, "this conversation is bound to a key — it is not readable without it")
    from ... import threads as _threads
    tid = (req.query.get("id") or "").strip()
    if not tid:
        return err(400, "id required")
    rec = _threads.get(tid)
    return ok(rec) if rec is not None else err(404, "thread not found")


@route("GET", "/threads", "/threads/search")
def get_threads(req):
    # PRIVACY: these used to list/search EVERY conversation on the box, with the person's
    # first message as the title — a stranger could enumerate ids and then read the whole
    # thread. Enumeration is now refused outright. Your own threads come back from
    # POST /bind, which requires the key on your drive.
    return err(403, "listing conversations is not public — prove your key at POST /bind "
                     "to get your own threads")


@route("GET", "/thread/verify")
def get_thread_verify(req):
    from ... import threads as _threads
    tid = (req.query.get("id") or "").strip()
    if not tid:
        return err(400, "id required")
    whole, detail = _threads.verify_thread(tid)
    return ok({"thread_id": tid, "ok": whole, "detail": detail})


@route("DELETE", "/thread")
def delete_thread(req):
    # Right-to-be-forgotten: the client holds the id; anyone with it may forget the deck.
    from ... import threads as _threads
    return ok({"deleted": _threads.delete((req.query.get("id") or "").strip())})


# The Journal — a date-stack of the day's ideas/writings + the Deck's exchanges (superposition).
@route("GET", "/journal")
def get_journal(req):
    from ... import stacks
    return ok(stacks.journal_day(req.query.get("date") or None))


@route("GET", "/journal/dates")
def get_journal_dates(req):
    from ... import stacks
    return ok({"dates": stacks.journal_dates()})


@route("GET", "/steward")
def get_steward(req):
    from ... import steward
    return ok(steward.guidance())


# Coach GETs — read-only teaching, NOT gated (teaching is the floor on both surfaces). ?subject=
# selects the path (read / mcguffey / aesop / founding / pilgrims / es); default is the reading path.
@route("GET", "/coach/subjects")
def get_coach_subjects(req):
    from ... import coach
    return ok(coach.subjects())


@route("GET", "/coach/overview")
def get_coach_overview(req):
    from ... import coach
    return ok(coach.overview(req.query.get("subject") or coach.DEFAULT_SUBJECT))


@route("GET", "/coach/journey")
def get_coach_journey(req):
    # the one lifelong arc, for any age; ?done=id1,id2,... names where the learner is + next step.
    # Caller holds progress (no personal data). Starts youngest, stays with you, opens the keeping.
    from ... import coach
    done = [x for x in (req.query.get("done") or "").split(",") if x.strip()]
    return ok(coach.journey(done))


@route("GET", "/coach/unit")
def get_coach_unit(req):
    from ... import coach
    return ok(coach.unit(req.query.get("id", ""), req.query.get("subject") or coach.DEFAULT_SUBJECT))


@route("GET", "/coach/next")
def get_coach_next(req):
    from ... import coach
    return ok(coach.next_unit(req.query.get("after"), req.query.get("subject") or coach.DEFAULT_SUBJECT))


@route("GET", "/coach/recommend")
def get_coach_recommend(req):
    # Adaptive next: ?done=id1,id2,...&subject= (the caller holds progress — no personal data here).
    from ... import coach
    done = [x for x in (req.query.get("done") or "").split(",") if x.strip()]
    return ok(coach.recommend(done, req.query.get("subject") or coach.DEFAULT_SUBJECT))


@route("GET", "/coach/guidance")
def get_coach_guidance(req):
    from ... import coach
    return ok(coach.guidance())


@route("GET", "/coach/text")
def get_coach_text(req):
    # READ WITH THE COACH — the learner's CHOSEN work becomes the cube's decodable surface. Given
    # a card (a public-domain work) and a subject (a cube), find the real sentences in that work
    # the learner can read by the anchors — verbatim, found, cited. Fetches the text (the tortoise),
    # so read-bucket limited. The chosen text supplies the words; the cube is the frame.
    cid = (req.query.get("card") or req.query.get("id") or "").strip()
    if not cid:
        return err(400, "card required")
    c = corpus.get_card(cid)
    if c is None:
        return err(404, "card not found")
    from ... import readwith as _readwith
    subj = (req.query.get("subject") or "").strip() or _readwith.subjects_for_language(
        c.get("language") or (c.get("extra") or {}).get("language") or "")
    return ok(_readwith.decodable(c, subj))


# Identity GETs — capabilities + fingerprint derivation (public key only; no secret involved).
@route("GET", "/identity/fingerprint")
def get_identity_fingerprint(req):
    from ... import identity
    pk = (req.query.get("public_key") or "").strip()
    if not pk:
        return err(400, "public_key required")
    return ok({"id": identity.fingerprint(pk)})


@route("GET", "/identity/describe")
def get_identity_describe(req):
    from ... import identity
    return ok(identity.describe())


# Badge verify (machine JSON) — re-checks a badge from the store; 404 when it does not stand.
@route("GET", "/badges")
def get_badges(req):
    h = (req.query.get("hash") or "").strip()
    if not h:
        return err(400, "hash required")
    from ... import badges
    rec = badges.verify_badge(h)
    return ok(rec) if rec.get("ok") else err(404, "badge not found")


# Study resolve (machine JSON) — the cards referenced by a study (they live once).
@route("GET", "/study")
def get_study(req):
    key = (req.query.get("key") or "").strip()
    if not key:
        return err(400, "key required")
    from ... import badges
    return ok(badges.study_get(key))


@route("POST", "/connect/event")
def post_connect_event(req):
    # The calendar pilot — the ONE on-behalf write, behind the consent lock. The event lands
    # in the calendar the USER named (their .ics or their CalDAV); nothing is stored here.
    from ... import connect_write as _cw
    if not isinstance(req.body, dict):
        return err(400, "grantor, agent, summary, start_iso required")
    r = _cw.create_event(str(req.body.get("grantor") or ""), str(req.body.get("agent") or ""),
                         str(req.body.get("summary") or ""), str(req.body.get("start_iso") or ""),
                         end_iso=(req.body.get("end_iso") or None),
                         description=str(req.body.get("description") or ""))
    if r.get("ok"):
        return ok(r)
    # A consent refusal is 403 with the teaching attached — not a silent 400.
    return (403, r) if r.get("refused") else err(400, r.get("error") or "refused")


@route("GET", "/playbook")
def get_playbook(req):
    # THE PLAYBOOK — "Canon commands, Playbook remembers." The Body's testimony of faithful
    # obedience: read-only here (list, or one entry by ?id=). Confirmed testimony is affirmed BY
    # THE BODY — it is NOT Scripture and binds no conscience; the payload says so on every view.
    from ... import playbook as _pb
    eid = (req.query.get("id") or "").strip()
    if eid:
        got = _pb.get(eid)
        return ok(got["entry"]) if got.get("ok") else err(404, "no such entry")
    return ok(_pb.list_entries(status=req.query.get("status") or "",
                               author=req.query.get("author") or "",
                               limit=int(req.query["limit"]) if str(req.query.get("limit") or "").isdigit() else 50))


@route("POST", "/playbook/signable")
def post_playbook_signable(req):
    # Step 1: the exact bytes to sign ON THE DEVICE for a create/witness/outcome/prune. The key
    # never travels; the server mints the nonce + clock so stored and signed bytes cannot drift.
    from ... import playbook as _pb
    b = req.body if isinstance(req.body, dict) else {}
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
        return err(400, "op must be entry | witness | outcome | prune")
    return ok(r) if r.get("ok") else err(400, r.get("error") or "refused")


@route("POST", "/playbook/submit")
def post_playbook_submit(req):
    # Step 2: verify the detached signature over those exact bytes and enter the testimony / event.
    from ... import playbook as _pb
    b = req.body if isinstance(req.body, dict) else {}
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
        return err(400, "op must be entry | witness | outcome | prune")
    return ok(r) if r.get("ok") else err(400, r.get("error") or "refused")


@route("GET", "/plow")
def get_plow(req):
    # THE PLOW — a personal formation companion. STATELESS: the walk lives on the person's own
    # device; this returns a fresh field + the pattern. It works the field, never judges the
    # farmer, and keeps nothing. Ungated: the pattern is not witness content.
    from ... import plow as _plow
    return ok({"blank": _plow.blank(), "phases": list(_plow.PHASES), "tiers": list(_plow.TIERS),
               "signals": {"burden": list(_plow.SIGNALS_BURDEN), "fruit": list(_plow.SIGNALS_FRUIT),
                           "triad": list(_plow.TRIAD)}, "scale": _plow._SCALE, "generated": False,
               "note": "The Plow works the field; it does not judge the farmer. Your walk lives "
                        "on your device — nothing here is stored on the server."})


@route("POST", "/plow")
def post_plow(req):
    # The one transition: the client sends its OWN state + today's signals; the engine returns the
    # next state + ONE next step. Pure and stateless — it stores nothing, records no one.
    from ... import plow as _plow
    b = req.body if isinstance(req.body, dict) else {}
    sig = b.get("signals") if isinstance(b.get("signals"), dict) else {}
    st = b.get("state") if isinstance(b.get("state"), dict) else None
    return ok(_plow.step(st, sig))
