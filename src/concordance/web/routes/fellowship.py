"""What people do together: the mesh, groups, the commons, consent, wants, and the floor of moderation."""
from __future__ import annotations

from ..routing import err, ok, route


# Groups — pseudonymous shared-study groups (community: connect around what you study). NOT gated
# (an opt-in connection surface, both faces); anonymity is the floor (handles, never PII); the
# Coach/children are a SEPARATE, never-joined surface. Member content is attributed, not verified.
@route("POST", "/groups")
def post_groups(req):
    if not isinstance(req.body, dict) or not str(req.body.get("topic") or "").strip():
        return err(400, "topic required")
    from ... import groups
    return ok(groups.create_group(str(req.body["topic"]), title=str(req.body.get("title") or ""),
                                  description=str(req.body.get("description") or ""),
                                  creator_id=str(req.body.get("subject_id") or ""),
                                  handle=str(req.body.get("handle") or "")))


@route("GET", "/groups")
def get_groups(req):
    from ... import groups
    return ok(groups.list_groups(req.query.get("q") or ""))


@route("GET", "/group")
def get_group(req):
    from ... import groups
    g = groups.get_group((req.query.get("id") or "").strip())
    return ok(g) if g is not None else err(404, "group not found")


@route("POST", "/group/join")
def post_group_join(req):
    if not isinstance(req.body, dict) or not str(req.body.get("id") or "").strip():
        return err(400, "id required")
    from ... import groups
    g = groups.join_group(str(req.body["id"]), member_id=str(req.body.get("subject_id") or ""),
                          handle=str(req.body.get("handle") or ""))
    return ok(g) if g is not None else err(404, "group not found")


@route("POST", "/group/contribute")
def post_group_contribute(req):
    if not isinstance(req.body, dict) or not str(req.body.get("id") or "").strip():
        return err(400, "id required")
    from ... import groups
    r = groups.contribute(str(req.body["id"]), member_id=str(req.body.get("subject_id") or ""),
                          handle=str(req.body.get("handle") or ""), text=str(req.body.get("text") or ""),
                          kind=str(req.body.get("kind") or "note"), topics=req.body.get("topics") or [],
                          refs=req.body.get("refs") or [],
                          attestation=req.body.get("attestation"))
    return ok(r) if r is not None else err(404, "group not found")


# The Fellowship Mesh — a network of believers who serve each other (offer / need / collaborate /
# create). NOT a church, NOT a tithe (a framing so no one is scared off; we support the churches —
# a church that serves here is just another node). Sovereign: the key on your drive is your node,
# no account, no PII, no directory of persons. Posts are content-addressed (unaltered) + optionally
# signed (authentic), hop-limited like a LoRa mesh. Personal data lives in data/mesh/ — never committed.
@route("GET", "/mesh")
def get_mesh(req):
    from ... import mesh
    return ok(mesh.guidance())


@route("POST", "/mesh/node")
def post_mesh_node(req):
    if not isinstance(req.body, dict) or not str(req.body.get("public_key") or "").strip():
        return err(400, "public_key required (the key on your drive is your identity)")
    from ... import mesh
    return ok(mesh.register_node(str(req.body["public_key"]), callsign=str(req.body.get("callsign") or ""),
                                 node_type=str(req.body.get("type") or "believer"),
                                 confession=str(req.body.get("confession") or ""),
                                 confession_sig=req.body.get("confession_sig")))


@route("POST", "/mesh/link")
def post_mesh_link(req):
    if not isinstance(req.body, dict) or not str(req.body.get("fp") or "").strip() \
       or not str(req.body.get("neighbor") or "").strip():
        return err(400, "fp and neighbor (fingerprints) required")
    from ... import mesh
    return ok(mesh.link(str(req.body["fp"]), str(req.body["neighbor"]), op=str(req.body.get("op") or "link"),
                        signature=req.body.get("signature"), nonce=req.body.get("nonce")))


@route("GET", "/mesh/map")
def get_mesh_map(req):
    from ... import mesh
    try:
        hops = int(req.query.get("hops") or 2)
    except (TypeError, ValueError):
        hops = 2
    return ok(mesh.map_around((req.query.get("fp") or "").strip(), hops=hops))


@route("POST", "/mesh/post")
def post_mesh_post(req):
    if not isinstance(req.body, dict) or not str(req.body.get("fp") or "").strip() \
       or not str(req.body.get("text") or "").strip():
        return err(400, "fp and text required")
    from ... import mesh
    try:
        ttl = int(req.body.get("ttl") or 2)
    except (TypeError, ValueError):
        ttl = 2
    # ONE way in over the wire: you signed the canonical body on your OWN machine (see
    # GET /mesh/signable) and send only the signature. The legacy `private_key` parameter is gone
    # — no client ever sent it, and a secret in a request body is a secret on the wire (§3).
    return ok(mesh.post_message(str(req.body["fp"]), str(req.body["text"]), kind=str(req.body.get("kind") or "word"),
                                refs=req.body.get("refs") or [], ttl=ttl,
                                signature=req.body.get("signature"),
                                nonce=req.body.get("nonce"),
                                created_at=req.body.get("created_at")))


@route("GET", "/mesh/signable")
def get_mesh_signable(req):
    # The exact bytes to sign, so anyone — human or agent — can speak without sending a secret.
    from ... import mesh
    fp = (req.query.get("fp") or "").strip()
    text = req.query.get("text") or ""
    if not fp or not str(text).strip():
        return err(400, "fp and text required")
    try:
        ttl = int(req.query.get("ttl") or 2)
    except (TypeError, ValueError):
        ttl = 2
    target = (req.query.get("target") or "").strip()
    if target:   # a door note to a specific believer, rather than a post to those around you
        return ok(mesh.signable_door_note(fp, target, str(text),
                                          kind=str(req.query.get("kind") or "blessing")))
    return ok(mesh.signable_message(fp, str(text), kind=str(req.query.get("kind") or "word"),
                                    ttl=ttl))


@route("GET", "/mesh/inbox")
def get_mesh_inbox(req):
    from ... import mesh
    try:
        limit = int(req.query.get("limit") or 100)
    except (TypeError, ValueError):
        limit = 100
    return ok(mesh.inbox((req.query.get("fp") or "").strip(), limit=limit,
                         at=req.query.get("at"), signature=req.query.get("sig")))


@route("POST", "/mesh/tend")
def post_mesh_tend(req):
    if not isinstance(req.body, dict) or not str(req.body.get("fp") or "").strip() \
       or not str(req.body.get("target") or "").strip():
        return err(400, "fp (a Guide) and target (the node) required")
    from ... import mesh
    return ok(mesh.tend(str(req.body["fp"]), str(req.body["target"]), str(req.body.get("role") or "member"),
                        signature=req.body.get("signature"), nonce=req.body.get("nonce")))


@route("POST", "/mesh/invite")
def post_mesh_invite(req):
    if not isinstance(req.body, dict) or not str(req.body.get("fp") or "").strip():
        return err(400, "fp required")
    from ... import mesh
    try:
        _mu, _ttl = int(req.body.get("max_uses") or 0), int(req.body.get("ttl_days") or 30)
    except (TypeError, ValueError):
        return err(400, "max_uses and ttl_days must be integers")   # not a 500 (red-team #6)
    return ok(mesh.make_invite(str(req.body["fp"]), max_uses=_mu, ttl_days=_ttl))


@route("POST", "/mesh/redeem")
def post_mesh_redeem(req):
    if not isinstance(req.body, dict) or not str(req.body.get("fp") or "").strip() \
       or not str(req.body.get("token") or "").strip():
        return err(400, "fp and token required")
    from ... import mesh
    return ok(mesh.redeem_invite(str(req.body["token"]), str(req.body["fp"])))


@route("POST", "/mesh/door")
def post_mesh_door(req):
    if not isinstance(req.body, dict) or not str(req.body.get("fp") or "").strip() \
       or not str(req.body.get("target") or "").strip() or not str(req.body.get("text") or "").strip():
        return err(400, "fp, target and text required")
    from ... import mesh
    return ok(mesh.leave_on_door(str(req.body["fp"]), str(req.body["target"]), str(req.body["text"]),
                                 kind=str(req.body.get("kind") or "blessing"),
                                 signature=req.body.get("signature"),
                                 nonce=req.body.get("nonce"),
                                 created_at=req.body.get("created_at")))


@route("GET", "/mesh/door")
def get_mesh_door(req):
    from ... import mesh
    try:
        limit = int(req.query.get("limit") or 100)
    except (TypeError, ValueError):
        limit = 100
    return ok(mesh.read_door((req.query.get("fp") or "").strip(), limit=limit,
                             at=req.query.get("at"), signature=req.query.get("sig")))


# Formation — "make a wish for life"; the tool FINDS the fitting practice, then points off the
# screen. Stateless (stores nothing about a person's life); found/attributed, never generated.
@route("GET", "/formation")
def get_formation(req):
    from ... import formation
    return ok(formation.guidance())


@route("GET", "/formation/kinds")
def get_formation_kinds(req):
    from ... import formation
    return ok(formation.kinds())


@route("GET", "/formation/help")
def get_formation_help(req):
    from ... import formation
    return ok(formation.help((req.query.get("wish") or "").strip(), kind=(req.query.get("kind") or "become").strip()))


@route("POST", "/self-attest")
def post_self_attest(req):
    # A person's OWN words — a DISTINCTLY TYPED record that can NEVER count as a sealed check.
    if not isinstance(req.body, dict):
        return err(400, "JSON object required")
    from ... import badges
    return ok(badges.self_attest(str(req.body.get("subject_id") or ""),
                                 str(req.body.get("statement") or ""),
                                 study=req.body.get("study")))


# ── THE WORKSHOP — the operator's improvement queue (the owner, 2026-09-23: "an interface … to
# begin working to improve it through the site … structure you as a call back"). Filing is
# covenant-SIGNED and operator-authorized (workshop._verify); the drain (queue + status) is
# gated by the keep operator decision, threaded in as `operator`. The steward records; it
# never executes — see workshop.py.
@route("POST", "/workshop/signable")
def post_workshop_signable(req):
    from ... import workshop as _wk
    b = req.body if isinstance(req.body, dict) else {}
    return ok(_wk.signable(b.get("author", ""), b.get("kind", ""), b.get("title", ""),
                           b.get("body", ""), b.get("target", "")))


@route("POST", "/workshop")
def post_workshop(req):
    from ... import workshop as _wk
    b = req.body if isinstance(req.body, dict) else {}
    r = _wk.file(b.get("fields"), b.get("signature", ""))
    if r.get("ok"):
        return ok(r)
    authz = "authorized operator" in r.get("error", "")
    return err(403 if authz else 400, r.get("error", "could not file"),
               "OPERATOR_ONLY" if authz else "BAD_REQUEST")


@route("GET", "/workshop")
def get_workshop(req):
    from ... import workshop as _wk
    if not req.operator:
        return err(403, "the workshop queue is the operator's — sign in at the keep",
                   "OPERATOR_ONLY")
    state = (req.query.get("state") or "").strip() or None
    try:
        limit = int(req.query.get("limit", "200"))
    except (TypeError, ValueError):
        limit = 200
    return ok(_wk.queue(state=state, limit=limit))


@route("POST", "/workshop/status")
def post_workshop_status(req):
    from ... import workshop as _wk
    if not req.operator:
        return err(403, "only the operator drains the workshop", "OPERATOR_ONLY")
    b = req.body if isinstance(req.body, dict) else {}
    r = _wk.update(b.get("id", ""), state=(b.get("state") or None),
                   note=b.get("note", ""), by=(b.get("by") or "operator"))
    return ok(r) if r.get("ok") else err(400, r.get("error", "could not update"))


# PROFESSIONS OF FAITH — sealed and kept, witnessed by two or three (Deut 19:15), rooted at Polycarp.
# Confession is with the mouth (Rom 10:9); the engine keeps it, it does not judge the heart (1 Sam 16:7).
@route("POST", "/profess")
def post_profess(req):
    if not isinstance(req.body, dict) or not str(req.body.get("public_key") or "").strip():
        return err(400, "public_key and confession required")
    from ... import professions as _prof
    return ok(_prof.seal(str(req.body.get("public_key") or ""), str(req.body.get("confession") or ""),
                         callsign=str(req.body.get("callsign") or ""),
                         discipled_by=(str(req.body["discipled_by"]) if req.body.get("discipled_by") else None),
                         confession_sig=(str(req.body["confession_sig"]) if req.body.get("confession_sig") else None)))


@route("POST", "/profession/witness")
def post_profession_witness(req):
    # Bear witness to a sealed profession — sign its content_hash on your own machine, submit the
    # attestation only. The same two-or-three gate as /attest, but it refuses any record that is not
    # a profession, and returns the lineage it joins.
    if not isinstance(req.body, dict) or not str(req.body.get("content_hash") or "").strip():
        return err(400, "content_hash and attestation required")
    from ... import professions as _prof
    return ok(_prof.witness(str(req.body["content_hash"]), req.body.get("attestation") or {}))


@route("GET", "/profession")
def get_profession(req):
    from ... import professions as _prof
    h = (req.query.get("hash") or req.query.get("content_hash") or "").strip()
    if not h:
        # no hash -> name the lineage root (Polycarp, the initial trajectory), so the door is self-describing
        return ok(_prof.profession(_prof.ensure_root()))
    return ok(_prof.profession(h))


@route("GET", "/consent/signable")
def get_consent_signable(req):
    # Step 1 of a consent grant: the human asks for the exact canonical bytes, signs them ON
    # THEIR DEVICE, and submits only the signature. The key never travels — the mesh's own
    # detached-signature pattern, applied before the bug can exist.
    from ... import consent as _consent
    scope = [s for s in (req.query.get("scope") or "").split(",") if s.strip()]
    try:
        ttl = int(req.query.get("ttl_s") or 86400)
    except (TypeError, ValueError):
        ttl = 86400
    r = _consent.signable_grant(req.query.get("grantor") or "", req.query.get("agent") or "",
                                scope, ttl_s=ttl)
    return ok(r) if r.get("ok") else err(400, r.get("error") or "bad request")


@route("POST", "/consent")
def post_consent(req):
    # Step 2: verify the grantor's detached signature over those bytes; keep the grant.
    from ... import consent as _consent
    if not isinstance(req.body, dict):
        return err(400, "fields and signature required")
    r = _consent.grant(req.body.get("fields") or {}, str(req.body.get("signature") or ""))
    return ok(r) if r.get("ok") else err(400, r.get("error") or "refused")


@route("GET", "/consent")
def get_consent(req):
    from ... import consent as _consent
    return ok(_consent.check(req.query.get("agent") or "", req.query.get("verb") or "",
                             req.query.get("grantor") or ""))


@route("POST", "/consent/revoke")
def post_consent_revoke(req):
    from ... import consent as _consent
    if not isinstance(req.body, dict):
        return err(400, "agent, grant_id, grantor, signature required")
    r = _consent.revoke(str(req.body.get("agent") or ""), str(req.body.get("grant_id") or ""),
                        str(req.body.get("grantor") or ""), str(req.body.get("signature") or ""))
    return ok(r) if r.get("ok") else err(400, r.get("error") or "refused")


# ── THE COMMONS · C1b — the member shelf over HTTP ──────────────────────────────────────
# A shelf is a covenant key with signed cards on it. The gate is on AMPLIFICATION only:
# a `shelf` drop is live the moment it is signed; a `commons` drop waits for a human.
@route("GET", "/drop/signable")
def get_drop_signable(req):
    from ... import shelves as _sh
    r = _sh.signable_drop(req.query.get("member") or "", req.query.get("kind") or "note",
                          req.query.get("subject") or "", req.query.get("body") or "",
                          req.query.get("ring") or "shelf",
                          url=req.query.get("url") or "", quote=req.query.get("quote") or "",
                          attribution=req.query.get("attribution") or "")
    return ok(r) if r.get("ok") else err(400, r.get("error") or "bad request")


@route("POST", "/drop")
def post_drop(req):
    from ... import shelves as _sh
    if not isinstance(req.body, dict):
        return err(400, "signed fields and signature required")
    r = _sh.drop(req.body.get("fields") if isinstance(req.body.get("fields"), dict) else None,
                 str(req.body.get("signature") or ""),
                 display_name=str(req.body.get("display_name") or ""))
    return ok(r) if r.get("ok") else err(400, r.get("error") or "refused")


# C1b-place — a member POINTS the catalogue at content THEY host (Drive/Dropbox/a shared folder or
# server). We keep the small high-value card; the heavy file stays on their storage, user to user.
# Storage and tokens on their dime; we connect and dress. The commons ring is license-gated.
@route("GET", "/place/signable")
def get_place_signable(req):
    from ... import shelves as _sh
    r = _sh.signable_place(req.query.get("member") or "", req.query.get("title") or "",
                           req.query.get("curation") or "", req.query.get("url") or "",
                           storage=req.query.get("storage") or "url",
                           license=req.query.get("license") or "", ring=req.query.get("ring") or "commons")
    return ok(r) if r.get("ok") else err(400, r.get("error") or "bad request")


@route("POST", "/place")
def post_place(req):
    from ... import shelves as _sh
    if not isinstance(req.body, dict):
        return err(400, "signed fields and signature required")
    r = _sh.place(req.body.get("fields") if isinstance(req.body.get("fields"), dict) else None,
                  str(req.body.get("signature") or ""),
                  display_name=str(req.body.get("display_name") or ""),
                  abstract=str(req.body.get("abstract") or ""))
    return ok(r) if r.get("ok") else err(400, r.get("error") or "refused", r.get("code") or "BAD_REQUEST")


@route("GET", "/shelf")
def get_shelf(req):
    # Access is decided by PROOF, never by a bare `viewer` param (which is public): an unproven
    # reader sees only the promoted commons; the member (a signature over the read challenge from
    # their own key) sees every ring; a proven MUTUAL mesh friend sees the `shelf` ring too.
    # Nothing records that they looked — known when you speak, unseen when you read.
    from ... import shelves as _sh
    member = req.query.get("member") or ""
    viewer = req.query.get("viewer") or ""

    def _friend(m: str, v: str) -> bool:
        from ... import identity as _id, mesh as _mesh
        return _mesh.are_linked(_id.fingerprint(m), _id.fingerprint(v))

    access = _sh.access_for(member, viewer, req.query.get("at"), req.query.get("sig"), friend_fn=_friend)
    r = _sh.shelf_of(member, viewer=(viewer or None), access=access)
    return ok(r) if r.get("ok") else err(404, r.get("error") or "no such shelf")


@route("GET", "/commons")
def get_commons(req):
    from ... import shelves as _sh
    try:
        lim = int(req.query.get("limit") or 40)
    except (TypeError, ValueError):
        lim = 40
    return ok(_sh.commons(limit=lim))


@route("GET", "/curate/queue")
def get_curate_queue(req):
    # Open on purpose: what waits on a steward is public, so the queue can be watched. Only
    # ACTING on it is gated.
    from ... import shelves as _sh
    return ok(_sh.review_queue())


@route("GET", "/curate/signable")
def get_curate_signable(req):
    # A member taking their OWN card down needs nobody's permission — only their own key.
    from ... import shelves as _sh
    r = _sh.signable_curate(req.query.get("card_id") or "", req.query.get("member") or "",
                            req.query.get("action") or "withdrawn")
    return ok(r) if r.get("ok") else err(400, r.get("error") or "bad request")


@route("POST", "/curate")
def post_curate(req):
    # Authorization lives in shelves.curate, not here, so the MCP door cannot bypass it: a
    # steward token to promote or refuse, or the member's own signature to withdraw. A typed
    # name is not authority. 403 for "not you", 400 for a malformed act.
    from ... import shelves as _sh
    if not isinstance(req.body, dict):
        return err(400, "card_id, action, steward, reason required")
    r = _sh.curate(str(req.body.get("card_id") or ""), str(req.body.get("action") or ""),
                   str(req.body.get("steward") or ""), str(req.body.get("reason") or ""),
                   token=str(req.body.get("token") or ""),
                   fields=req.body.get("fields") if isinstance(req.body.get("fields"), dict) else None,
                   signature=str(req.body.get("signature") or ""))
    if r.get("ok"):
        return ok(r)
    return err(403 if "not authorized" in (r.get("error") or "") else 400,
               r.get("error") or "refused")


@route("GET", "/moderation/signable")
def get_moderation_signable(req):
    # Step 1 of a report or a block: the exact canonical bytes to sign ON THE DEVICE. Three
    # witnesses means three KEYS (Deut 19:15) — never three invented names.
    from ... import moderation as _mod
    return ok(_mod.signable((req.query.get("action") or "").strip(),
                            req.query.get("target_id") or "", req.query.get("actor") or "",
                            extra=req.query.get("extra") or ""))


@route("POST", "/report")
def post_report(req):
    # The moderation floor: anyone may report; nobody's report is a verdict. One report is a
    # claim; three distinct SIGNING reporters hold the item for a HUMAN steward (Deut 19:15).
    from ... import moderation as _mod
    if not isinstance(req.body, dict):
        return err(400, "kind, target_id, reason, signed fields + signature required")
    r = _mod.report(str(req.body.get("kind") or ""), str(req.body.get("target_id") or ""),
                    str(req.body.get("reason") or ""),
                    note=str(req.body.get("note") or ""),
                    fields=req.body.get("fields") if isinstance(req.body.get("fields"), dict) else None,
                    signature=str(req.body.get("signature") or ""))
    return ok(r) if r.get("ok") else err(400, r.get("error") or "refused")


@route("POST", "/block")
def post_block(req):
    # Viewer-side and sovereign: filters what YOU see. A boundary, not a verdict — and only
    # the viewer's own signature may raise or lift it (nobody edits another person's eyes).
    from ... import moderation as _mod
    if not isinstance(req.body, dict):
        return err(400, "handle, signed fields + signature required")
    fn = _mod.unblock if req.body.get("off") else _mod.block
    r = fn(blocked_handle=str(req.body.get("handle") or ""),
           fields=req.body.get("fields") if isinstance(req.body.get("fields"), dict) else None,
           signature=str(req.body.get("signature") or ""))
    return ok(r) if r.get("ok") else err(400, r.get("error") or "refused")
