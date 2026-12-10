"""KEEP: what is yours: keys, decks, studies, the fellowship."""
from __future__ import annotations

from typing import Any

from . import Call, no_private_key, tool


@tool("decks")
def decks(args: dict, call: Call) -> Any:
    from ... import decks as _decks
    return {"decks": _decks.all_decks()}


@tool("deck_open")
def deck_open(args: dict, call: Call) -> Any:
    from ... import decks as _decks
    opened = _decks.open_deck(str(args.get("id", "")).strip(), int(args.get("limit", 15)))
    return opened if opened is not None else {"error": "unknown deck"}


@tool("calendar_create")
def calendar_create(args: dict, call: Call) -> Any:
    from ... import connect_write as _cw
    return _cw.create_event(str(args.get("grantor_pubkey") or ""),
                            str(args.get("agent_fp") or ""),
                            str(args.get("summary") or ""), str(args.get("start_iso") or ""),
                            end_iso=(args.get("end_iso") or None),
                            description=str(args.get("description") or ""))


@tool("consent_check")
def consent_check(args: dict, call: Call) -> Any:
    from ... import consent as _consent
    return _consent.guard(str(args.get("agent_fp") or ""), str(args.get("verb") or ""),
                          str(args.get("grantor_pubkey") or ""))


@tool("shelf_signable")
def shelf_signable(args: dict, call: Call) -> Any:
    from ... import shelves as _sh
    return _sh.signable_drop(str(args.get("member") or ""), str(args.get("kind") or ""),
                             str(args.get("subject") or ""), str(args.get("body") or ""),
                             ring=str(args.get("ring") or "shelf"),
                             url=str(args.get("url") or ""),
                             quote=str(args.get("quote") or ""),
                             attribution=str(args.get("attribution") or ""))


@tool("shelf_drop")
def shelf_drop(args: dict, call: Call) -> Any:
    from ... import shelves as _sh
    if args.get("private_key") or (isinstance(args.get("fields"), dict)
                                   and args["fields"].get("private_key")):
        return no_private_key("shelf_drop")
    return _sh.drop(args.get("fields") if isinstance(args.get("fields"), dict) else None,
                    str(args.get("signature") or ""),
                    display_name=str(args.get("display_name") or ""))


@tool("shelf_read")
def shelf_read(args: dict, call: Call) -> Any:
    from ... import shelves as _sh, identity as _id, mesh as _mesh
    member = str(args.get("member") or "")
    viewer = str(args["viewer"]) if args.get("viewer") else ""

    def _friend(m: str, v: str) -> bool:
        try:
            return _mesh.are_linked(_id.fingerprint(m), _id.fingerprint(v))
        except Exception:  # noqa: BLE001
            return False
    # Access by PROOF, never a bare `viewer`: to see private/shelf rings, sign the read challenge
    # (nh-shelf-read:v1:member:viewer:at) with the viewer key and pass at+sig. No proof -> commons.
    access = _sh.access_for(member, viewer, args.get("at"), args.get("sig"), friend_fn=_friend)
    return _sh.shelf_of(member, viewer=(viewer or None), access=access)


@tool("commons_read")
def commons_read(args: dict, call: Call) -> Any:
    from ... import shelves as _sh
    return _sh.commons(limit=int(args.get("limit", 40) or 40))


@tool("playbook_signable")
def playbook_signable(args: dict, call: Call) -> Any:
    from ... import playbook as _pb
    op = str(args.get("op") or "entry").strip()
    if op == "entry":
        return _pb.signable_entry(str(args.get("author") or ""), str(args.get("confession") or ""),
                                  args.get("anchors") if isinstance(args.get("anchors"), list) else [],
                                  str(args.get("action") or ""), str(args.get("situation") or ""),
                                  str(args.get("body") or ""))
    if op == "witness":
        return _pb.signable_witness(str(args.get("witness") or ""), str(args.get("entry_id") or ""),
                                    bool(args.get("affirms", True)), str(args.get("note") or ""))
    if op == "outcome":
        return _pb.signable_outcome(str(args.get("by") or ""), str(args.get("entry_id") or ""),
                                    str(args.get("outcome") or ""), str(args.get("note") or ""))
    if op == "prune":
        return _pb.signable_prune(str(args.get("by") or ""), str(args.get("entry_id") or ""),
                                  str(args.get("reason") or ""))
    return {"error": "op must be entry | witness | outcome | prune"}


@tool("playbook_submit")
def playbook_submit(args: dict, call: Call) -> Any:
    from ... import playbook as _pb
    if isinstance(args.get("fields"), dict) and args["fields"].get("private_key"):
        return no_private_key("playbook_submit")
    op = str(args.get("op") or "entry").strip()
    fields = args.get("fields") if isinstance(args.get("fields"), dict) else None
    sig = str(args.get("signature") or "")
    if op == "entry":
        return _pb.record(fields, sig, str(args.get("display_name") or ""))
    if op == "witness":
        return _pb.add_witness(fields, sig)
    if op == "outcome":
        return _pb.add_outcome(fields, sig)
    if op == "prune":
        return _pb.prune(fields, sig)
    return {"error": "op must be entry | witness | outcome | prune"}


@tool("curate_queue")
def curate_queue(args: dict, call: Call) -> Any:
    from ... import shelves as _sh
    return _sh.review_queue()


@tool("curate")
def curate(args: dict, call: Call) -> Any:
    from ... import shelves as _sh
    return _sh.curate(str(args.get("card_id") or ""), str(args.get("action") or ""),
                      str(args.get("steward") or ""), reason=str(args.get("reason") or ""),
                      token=str(args.get("token") or ""),
                      fields=(args.get("fields") if isinstance(args.get("fields"), dict)
                              else None),
                      signature=str(args.get("signature") or ""))


@tool("curate_signable")
def curate_signable(args: dict, call: Call) -> Any:
    from ... import shelves as _sh
    return _sh.signable_curate(str(args.get("card_id") or ""), str(args.get("member") or ""),
                               str(args.get("action") or "withdrawn"))


@tool("moderation_signable")
def moderation_signable(args: dict, call: Call) -> Any:
    from ... import moderation as _mod
    return _mod.signable(str(args.get("action") or ""), str(args.get("target_id") or ""),
                         str(args.get("actor") or ""), extra=str(args.get("extra") or ""))


@tool("want_open")
def want_open(args: dict, call: Call) -> Any:
    from ... import wants as _wants
    return _wants.open_want(query=str(args.get("query") or ""),
                            kind=str(args.get("kind") or "missing"),
                            card_id=str(args.get("card_id") or ""),
                            note=str(args.get("note") or ""), plane="agent")


@tool("wants_list")
def wants_list(args: dict, call: Call) -> Any:
    from ... import wants as _wants
    return _wants.listing(state=(str(args.get("state") or "") or None),
                          plane=(str(args.get("plane") or "") or None))


@tool("want_offer")
def want_offer(args: dict, call: Call) -> Any:
    import time as _t
    from ... import wants as _wants
    return _wants.add_option(str(args.get("want_id") or ""), {
        "label": str(args.get("label") or ""), "url": str(args.get("url") or ""),
        "snippet": str(args.get("snippet") or ""), "domain": str(args.get("domain") or ""),
        "miner": "agent:" + (str(args.get("agent") or "unnamed")[:24]),
        "run": _t.strftime("mcp_%Y%m%d", _t.gmtime())})


@tool("profess")
def profess(args: dict, call: Call) -> Any:
    from ... import professions as _prof
    if args.get("private_key"):
        return no_private_key("profess")
    return _prof.seal(str(args.get("public_key") or ""), str(args.get("confession") or ""),
                      callsign=str(args.get("callsign") or ""),
                      discipled_by=(str(args["discipled_by"]) if args.get("discipled_by") else None),
                      confession_sig=(str(args["confession_sig"]) if args.get("confession_sig") else None))


@tool("mesh_signable")
def mesh_signable(args: dict, call: Call) -> Any:
    from ... import mesh as _mesh
    fp = str(args.get("fp") or "").strip()
    text = str(args.get("text") or "").strip()
    if not fp or not text:
        return {"error": "fp and text required"}
    target = str(args.get("target") or "").strip()
    if target:  # a word on one believer's door, rather than a post to those around you
        return _mesh.signable_door_note(fp, target, text,
                                        kind=str(args.get("kind") or "blessing"))
    try:
        ttl = int(args.get("ttl") or 2)
    except (TypeError, ValueError):
        ttl = 2
    return _mesh.signable_message(fp, text, kind=str(args.get("kind") or "word"), ttl=ttl)


@tool("mesh_leave_on_door")
def mesh_leave_on_door(args: dict, call: Call) -> Any:
    from ... import mesh as _mesh
    fp = str(args.get("fp") or "").strip()
    target = str(args.get("target") or "").strip()
    text = str(args.get("text") or "").strip()
    sig = str(args.get("signature") or "").strip()
    if not fp or not target or not text:
        return {"error": "fp, target and text required"}
    if not sig:
        return {"error": ("a signature is required — get the canonical bytes from mesh_signable "
                          "(pass target), sign them with your own key, and send the signature.")}
    if args.get("private_key"):
        return {"error": ("do not send a private key — this path never needs one. Sign the "
                          "canonical bytes locally and send only the signature.")}
    return _mesh.leave_on_door(fp, target, text, kind=str(args.get("kind") or "blessing"),
                               signature=sig, nonce=args.get("nonce"),
                               created_at=args.get("created_at"))


@tool("mesh_post")
def mesh_post(args: dict, call: Call) -> Any:
    from ... import mesh as _mesh
    fp = str(args.get("fp") or "").strip()
    text = str(args.get("text") or "").strip()
    sig = str(args.get("signature") or "").strip()
    if not fp or not text:
        return {"error": "fp and text required"}
    if not sig:
        return {"error": ("a signature is required — get the canonical bytes from "
                          "mesh_signable, sign them with your own key, and send the signature. "
                          "Unsigned speech is not carried.")}
    if args.get("private_key"):
        # Refused on principle, not as a technicality: the whole point is that the key stays
        # yours. Accepting it here would undo the sovereignty this path exists to protect.
        return {"error": ("do not send a private key — this path never needs one. Sign the "
                          "canonical bytes locally and send only the signature.")}
    try:
        ttl = int(args.get("ttl") or 2)
    except (TypeError, ValueError):
        ttl = 2
    return _mesh.post_message(fp, text, kind=str(args.get("kind") or "word"),
                              refs=args.get("refs") or [], ttl=ttl, signature=sig,
                              nonce=args.get("nonce"), created_at=args.get("created_at"))


@tool("mesh_map", "mesh_inbox", "mesh_door")
def mesh_read(args: dict, call: Call) -> Any:
    # Read-only. mesh.py gates each on the confession bound to this fingerprint and returns the
    # invitation (never the network) when it is absent — so the door keeps itself.
    from ... import mesh as _mesh
    fp = str(args.get("fp") or "").strip()
    if not fp:
        return {"error": "fp required — your own fingerprint (see identity_fingerprint)"}
    try:
        limit = int(args.get("limit") or 100)
    except (TypeError, ValueError):
        limit = 100
    if call.name == "mesh_map":
        try:
            hops = int(args.get("hops") or 2)
        except (TypeError, ValueError):
            hops = 2
        return _mesh.map_around(fp, hops=hops)
    _at, _sig = args.get("at"), args.get("sig")   # prove your key (nh-mesh-read:v1:fp:at) to read
    return (_mesh.inbox(fp, limit=limit, at=_at, signature=_sig) if call.name == "mesh_inbox"
            else _mesh.read_door(fp, limit=limit, at=_at, signature=_sig))


@tool("identity_create")
def identity_create(args: dict, call: Call) -> Any:
    # SECURITY (red-team P0, 2026-07-25): a private key must be BORN ON THE DEVICE — never minted
    # on the server and returned across a remote call, where it would transit the server and land
    # in the caller's/agent's context. The server only ever handles PUBLIC keys. Create yours
    # locally (the covenant client from your four verses, or a local keygen), then prove possession
    # with identity_verify. Kept as a tool so callers get this guidance instead of a leak.
    return {"error": "key_creation_is_local",
            "message": ("Your identity key is created on YOUR device, never on the server — no "
                        "private key ever crosses the wire. Derive it from your four covenant "
                        "verses, or generate one locally; the server only ever sees your PUBLIC "
                        "key and verifies signatures (identity_verify)."),
            "verify_with": "identity_verify", "fingerprint_with": "identity_fingerprint"}


@tool("identity_verify")
def identity_verify(args: dict, call: Call) -> Any:
    from ... import identity
    return {"ok": bool(identity.verify(args.get("public_key", ""), args.get("message", ""),
                                       args.get("sig", "")))}


@tool("identity_fingerprint")
def identity_fingerprint(args: dict, call: Call) -> Any:
    from ... import identity
    return {"id": identity.fingerprint(args.get("public_key", ""))}


@tool("badges_issue")
def badges_issue(args: dict, call: Call) -> Any:
    from ... import badges
    if args.get("private_key"):
        return no_private_key("badges_issue")
    # Issues UNSIGNED, which is the honest default here: "the evidence, not the signature, is the
    # badge." The returned content_hash is what you sign locally to bind your identity to it.
    return badges.issue_badge(args.get("seal_hashes") or [], subject_id=args.get("subject_id"),
                              title=str(args.get("title") or ""))


@tool("badges_verify")
def badges_verify(args: dict, call: Call) -> Any:
    from ... import badges
    return badges.verify_badge(args.get("hash", ""))


@tool("study_create")
def study_create(args: dict, call: Call) -> Any:
    from ... import badges
    return badges.study_create(str(args.get("key") or ""), args.get("cards") or [])


@tool("study_export")
def study_export(args: dict, call: Call) -> Any:
    from ... import badges
    if args.get("private_key"):
        return no_private_key("study_export")
    return badges.study_export(str(args.get("key") or ""))


@tool("study_import")
def study_import(args: dict, call: Call) -> Any:
    from ... import badges
    return badges.study_import(args.get("bundle") or {}, study_key=args.get("key"),
                               verify_signature=bool(args.get("verify_signature")))


@tool("groups_list")
def groups_list(args: dict, call: Call) -> Any:
    from ... import groups
    return groups.list_groups(str(args.get("q") or ""))


@tool("group_get")
def group_get(args: dict, call: Call) -> Any:
    from ... import groups
    return groups.get_group(str(args.get("id") or "")) or {"error": "group not found"}


@tool("group_create")
def group_create(args: dict, call: Call) -> Any:
    from ... import groups
    return groups.create_group(str(args.get("topic") or ""), title=str(args.get("title") or ""),
                               description=str(args.get("description") or ""),
                               creator_id=str(args.get("subject_id") or ""),
                               handle=str(args.get("handle") or ""))


@tool("group_join")
def group_join(args: dict, call: Call) -> Any:
    from ... import groups
    return groups.join_group(str(args.get("id") or ""), member_id=str(args.get("subject_id") or ""),
                             handle=str(args.get("handle") or "")) or {"error": "group not found"}


@tool("group_contribute")
def group_contribute(args: dict, call: Call) -> Any:
    from ... import groups
    if args.get("private_key"):
        return no_private_key("group_contribute")
    return groups.contribute(str(args.get("id") or ""), member_id=str(args.get("subject_id") or ""),
                             handle=str(args.get("handle") or ""), text=str(args.get("text") or ""),
                             kind=str(args.get("kind") or "note"), topics=args.get("topics") or [],
                             refs=args.get("refs") or [],
                             attestation=args.get("attestation")) or {"error": "group not found"}
