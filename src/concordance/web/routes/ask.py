"""WALK: the doors a person's own words come in by, and the faces that answer them."""
from __future__ import annotations

from ... import corpus, telemetry
from ..routing import err, ok, route
from ..shared import cached_scan, psalm_of_the_day


@route("POST", "/lead")
def post_lead(req):
    # THE LEAD (the owner, 2026-10-06): one body that discerns the SOLUTION (the biblical type this
    # situation is an instance of — the most applicable, it leads), the TOOL, the TECHNIQUE (a game
    # witness), and the STRATEGY (the figures' patterns and where they failed), then APPLIES the gate
    # to whatever is computably checkable. Composes archetypes + router + principles + the witnesses +
    # the gate; authors nothing, renders no verdict of its own; crisis outranks all. Body: {situation}.
    if not isinstance(req.body, dict):
        return err(400, "JSON object body required")
    situation = str(req.body.get("situation") or req.body.get("text") or "").strip()
    if not situation:
        return err(400, "a situation is required")
    from ... import lead as _lead, audit as _audit, airlock as _airlock

    def _apply(s: str):
        seal_on = str(req.query.get("seal", "1")).lower() not in ("0", "false", "no", "off")
        passage = _airlock.through(s, lambda skel: _audit.audit(skel, req.config, seal=seal_on), minimal=True)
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
    telemetry.record("lead", surface=req.surface, verdict=(res.get("applied") or {}).get("verdict"))
    return ok(res)


@route("POST", "/console")
def post_console(req):
    # THE CONSOLE — audio-native coach & scribe. Crisis-first, then route (ask · dictate · schedule
    # · copies), or form a LOCATED artifact from anything dropped in (the location, never the blob).
    # Returns the small, speakable, LoRa-ready payload. See docs/CONSOLE.md.
    if not isinstance(req.body, dict):
        return err(400, "text or intake required")
    from ... import console as _console
    intake = req.body.get("intake")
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
                return err(413, "file too large to extract here — keep it on a drive and give the location")
        r = _console.intake_artifact(
            source_location=str(intake.get("source_location") or ""),
            kind=str(intake.get("kind") or "file"), title=str(intake.get("title") or ""),
            extracted_text=str(intake.get("extracted_text") or ""),
            sha256=str(intake.get("sha256") or ""), pdf_bytes=pdf_bytes)
        return ok(r) if r.get("ok") else err(400, r.get("error") or "a source location is required")
    text = str(req.body.get("text") or "").strip()
    if not text:
        return err(400, "text or intake required")
    from ... import ask as _ask
    gate_open = (req.surface == "witness") or req.session_gate_open or _ask.gate_signal(text)
    # THEIR OWN COPY — a book the reader dropped in (its extracted text, held EDGE-SIDE by the
    # client, sent along here). Store-nothing: we locate and read within it, keep nothing. Capped so
    # one request stays light; a whole library belongs on their drive, not in a request body.
    src_text = req.body.get("source_text")
    src_text = str(src_text)[:2_000_000] if isinstance(src_text, str) and src_text.strip() else None
    src_title = str(req.body.get("source_title") or "")[:200] or None
    # a pending Socratic check the learner is answering: {unit, subject}, held client-side
    answering = req.body.get("answering") if isinstance(req.body.get("answering"), dict) else None
    # v1: dictation is kept edge-side (store-nothing, no account); the signed-write owner arrives
    # with the covenant flow. A proven owner may be threaded here later.
    r = _console.dispatch(text, req.config, owner=None, gate_open=gate_open,
                          source_text=src_text, source_title=src_title, answering=answering)
    # THE SAME DECK the typed chat keeps (2026-09-02): the Console spoke every utterance and
    # forgot it the instant the response was sent — no thread_id in or out, so "It's one
    # conversation, we pick up whatever thread you pull" (threads.py's own keystone) never
    # reached the voice door at all. Mirrors /ask exactly, off to the side: never alters or
    # breaks the spoken answer. A client that sends the SAME thread_id it uses for the typed
    # chat gets ONE continuous relationship whether they type or speak.
    try:
        from ... import threads as _threads
        tid = req.body.get("thread_id") if isinstance(req.body.get("thread_id"), str) else None
        if not tid:
            tid = _threads.new_thread(req.surface)["thread_id"]
        try:
            _threads.append(tid, text, r, surface=req.surface, gate_open=gate_open)
        except ValueError:  # a malformed client-held id — start a fresh deck instead of failing
            tid = _threads.new_thread(req.surface)["thread_id"]
            _threads.append(tid, text, r, surface=req.surface, gate_open=gate_open)
        r["thread_id"] = tid
        from ... import recall as _recall
        landed = _recall.land(text, thread_id=tid)
        if landed.get("landed"):
            r["landed"] = landed["cards"]
        kept = _recall.remember(tid)
        if kept.get("ok") and kept.get("count"):
            r["recalled"] = kept["kept"]
    except Exception:  # noqa: BLE001 — the spoken answer stands even if the deck write fails
        pass
    return ok(r)


@route("GET", "/v1/models")
def get_v1_models(req):
    from .. import openai_door as _od
    return ok({"object": "list", "data": _od.MODELS})


@route("POST", "/v1/chat/completions")
def post_v1_chat_completions(req):
    # THE OPENAI-COMPATIBLE DOOR. A client that speaks the OpenAI chat shape (Open WebUI, LM Studio,
    # Continue, a phone app, `openai` in a script) points its base URL here and asks for the model
    # "narrow-highway". The last user turn walks through the SAME front door a person does — crisis
    # first, then the classifier — and the reply is composed from the answer's own found text; the
    # structured answer (verdict, seal, house ending) rides along under `narrow_highway`. Nothing is
    # generated. Streaming is one chunk and [DONE] — honest, since nothing here is produced token by
    # token. The Gate keys on the text and the session cookie, exactly as /ask.
    from .. import openai_door as _od
    from ... import ask as _ask, doors as _doors
    if not isinstance(req.body, dict):
        return err(400, "JSON object body required")
    text = _od.last_user_text(req.body.get("messages"))
    if not text:
        return err(400, "messages must end with a user turn carrying text")
    prior_open = (req.surface == "witness") or req.session_gate_open
    gate_open = prior_open or _ask.gate_signal(text)
    r = _ask.respond(text, req.config, gate_open=gate_open, gate_just_opened=gate_open and not prior_open)
    if isinstance(r, dict) and "error" not in r:
        try:
            r = dict(r, house=_doors.house("ask", r, {"text": text}))   # the ending rides along, as on /ask
        except Exception:  # noqa: BLE001 — the reply never fails for want of its ending
            pass
    comp = _od.completion(r, model=str(req.body.get("model") or _od.MODEL))
    if req.body.get("stream"):
        return 200, {"_sse": _od.sse_chunks(comp)}
    return ok(comp)


@route("POST", "/ask")
def post_ask(req):
    # The conduit front door: find + verify + cite, never generate. Deterministic router.
    if not isinstance(req.body, dict) or not str(req.body.get("text") or "").strip():
        return err(400, "text required")
    from ... import ask as _ask, threads as _threads
    text = str(req.body["text"])
    tid = req.body.get("thread_id") if isinstance(req.body.get("thread_id"), str) else None
    # The Gate (Ask/Seek/Knock, Mt 7:7): facts by default; once the person's own seeking opens
    # the door, bring the Word — and keep bringing it. The open state lives on the thread (the
    # Deck remembers), so the door, once opened, stays open. We present; we do not cross.
    rec = _threads.get(tid) if tid else None
    prior_open = bool(rec and rec.get("gate_open")) or (req.surface == "witness") or req.session_gate_open
    gate_open = prior_open or _ask.gate_signal(text)
    just_opened = gate_open and not prior_open
    r = _ask.respond(text, req.config, gate_open=gate_open, gate_just_opened=just_opened)
    # Checking should not need a button. If the person wrote prose carrying numbers and the
    # router did not already send it to a verifier, the Auditor extracts the checkable claims
    # and checks them. This runs BEFORE the deck write so the stored exchange is the response
    # the person actually saw — attaching it afterwards left the record missing the check.
    # Never on crisis: numbers in "i have 3 kids and 40 dollars" must not summon arithmetic.
    if r.get("kind") not in ("verify", "crisis") and any(c.isdigit() for c in text):
        try:
            from ... import audit as _audit
            # Seal the checked turn so the visitor sees the engine's guarantee made real (a live,
            # re-checkable /s/<hash> receipt) — but index=False: the ambient audit is high-frequency,
            # so it seals durably (CAS + ledger) WITHOUT a card: index=False keeps it out of the live corpus
            # and card=False (2026-10-08) keeps it out of receipt_cards / verified_cards too — THAT is the
            # governor (Jevons): the ambient path can grow the CAS and the ledger by one object per DISTINCT
            # true claim (content-addressed), never the card files that every boot re-reads. The explicit
            # /verify door still mints cards; there is no steward budget on this path and none is claimed.
            _a = _audit.audit(text, req.config, seal=True, index=False, card=False)
            if _a.get("claims_found"):
                r["audit"] = _a
            else:
                # A FOUND FACT (2026-10-07): nothing computable, but the keeping's own sourced table may
                # hold the lookup fact the words name (a half-life, a boiling point, an atomic weight) —
                # the same honest answer the /verify door gives: cited, never a computed verdict, never a
                # receipt. Pure (the tables only, no corpus), so it costs nothing on the hot path.
                from ... import factfind as _ff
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
            tid = _threads.new_thread(req.surface)["thread_id"]
        try:
            _threads.append(tid, text, r, surface=req.surface, gate_open=gate_open)
        except ValueError:  # a malformed client-held id — start a fresh deck instead of failing
            tid = _threads.new_thread(req.surface)["thread_id"]
            _threads.append(tid, text, r, surface=req.surface, gate_open=gate_open)
        r = {**r, "thread_id": tid}
        # the organizing book: a list or reminder the responder discerned is pinned to
        # THIS page, so it greets the person at the next open. Off to the side — a pin
        # failure never breaks the answer.
        if r.get("pin"):
            try:
                from ... import pins as _pins
                _pins.add(tid, r["pin"]["kind"], r["pin"]["text"], due=r["pin"].get("due"))
            except Exception:  # noqa: BLE001
                pass
        # Recall: promote what this exchange left behind — a sealed receipt, a verse
        # reached for, a word studied — into cards. We cannot recall everything; we
        # recall what is worth recalling. The chain keeps every word regardless.
        # Off to the side, like the deck write: never alters or breaks the answer.
        try:
            from ... import recall as _recall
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
            from ... import groups as _groups
            fs = _groups.suggest(text).get("groups", [])
            if fs:
                r["fellowship"] = fs
        except Exception:  # noqa: BLE001 — a pointer to community is a bonus, never load-bearing
            pass
    telemetry.record("ask", surface=req.surface, kind=r.get("kind"), thread=tid, gate=gate_open)
    return ok(r)


@route("GET", "/faces")
def get_faces(req):
    from ... import faces as _faces
    reg = _faces.faces()
    return ok({"faces": [{"id": fid, "name": f["name"], "scope": f["scope"],
                          "shelves": sorted(f["shelves"]), "verifiers": f["verifiers"],
                          "manner": f["manner"]} for fid, f in reg.items()],
               "count": len(reg),
               "note": "callable life-domain servants; each arranges existing verifiers + shelves + "
                        "discernment and never generates. POST /face {text[, face]} to consult one."})


@route("POST", "/face")
def post_face(req):
    from ... import faces as _faces
    b = req.body if isinstance(req.body, dict) else {}
    text = str(b.get("text") or "").strip()
    if not text:
        return err(400, "text required")
    # pull a named expert (id, full name, or bare name — resolved by the Conductor), else direct it
    face_in = (b.get("face") or "").strip()
    fid = _faces._resolve_expert(face_in) if face_in else _faces.route(text)
    if not fid:
        why = (f"no expert named {face_in!r} — see GET /faces for the roster" if face_in
               else "no face fits this request — use the ordinary front door (POST /ask)")
        return err(404, why, "NO_FACE")
    return ok(_faces.compose(fid, text, req.config))


# ── BYOM — bring your own model. An OPTIONAL, gated EXTERNAL worker: the user's OpenAI-compatible
# model is called ONLY on the airlock-stripped skeleton, its output is verified (never trusted raw),
# and the checked outcome is captured for review. DEFAULT OFF: the free public core is no-LLM
# (project_cut_the_llm_already_free); enable on a sovereign node with CONCORDANCE_BYOM_ENABLED=1.
@route("POST", "/byom")
def post_byom(req):
    import os as _os
    if _os.environ.get("CONCORDANCE_BYOM_ENABLED", "").strip().lower() not in ("1", "true", "yes", "on"):
        return err(501, "BYOM is off on this node — the free core is no-LLM. Enable on a sovereign "
                         "node with CONCORDANCE_BYOM_ENABLED=1; the model is yours, and you pay for it.",
                   "BYOM_DISABLED")
    from ... import byom as _byom
    b = req.body if isinstance(req.body, dict) else {}
    text = str(b.get("text") or "").strip()
    mc = b.get("model") if isinstance(b.get("model"), dict) else None
    if not text or not mc:
        return err(400, "text and model {base_url, api_key, model} required")
    try:
        adapter = _byom.openai_adapter(mc)
    except ValueError as e:
        return err(400, str(e), "BAD_MODEL")
    verifiers = b.get("verifiers") if isinstance(b.get("verifiers"), list) else []
    # You may already HAVE it — search the keeping first; reach for the model only on a MISS, then
    # KEEP the checked answer (public_review, source+quality-gated). "Wikipedia for AI, through our
    # structure": the model fills the gap ONCE; recall serves it after. `force` overrides the search.
    if not b.get("force"):
        hits = corpus.search(text, limit=3)
        if hits:
            return ok({"status": "already_kept", "from": "the keeping",
                       "results": [{"id": c.get("id"), "title": c.get("title"),
                                    "snippet": (c.get("body", "") or "")[:200]} for c in hits[:3]],
                       "means": "the keeping already holds this — no model was called"})
    return ok(_byom.ingest(text, adapter, verifiers=verifiers, config=req.config))


@route("GET", "/daily")
def get_daily(req):
    _seed = req.query.get("seed") or None
    c = cached_scan("daily:%s" % (_seed or ""), lambda: corpus.daily(_seed))
    if c is None:
        return err(404, "the keeping is empty")
    # THE PSALM OF THE DAY (2026-10-03): the one thing the retired Lighthouse 1.0 daily-reading timer did
    # that 2.0 did not — ((day_of_year - 1) % 150) + 1, deterministic by date, the same calculation the 1.0
    # assembly page used. A reference to read, never a reading authored here.
    return ok(dict(c, psalm_of_the_day=psalm_of_the_day()))
