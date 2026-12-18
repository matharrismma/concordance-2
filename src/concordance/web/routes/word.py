"""WORD: Scripture in its own words, the tongues under it, and what stands beside it."""
from __future__ import annotations

from ..routing import err, ok, route


@route("GET", "/resolve")
def get_resolve(req):
    ref = (req.query.get("ref") or "").strip()
    if not ref:
        return err(400, "ref required")
    from ...verifiers import scripture  # lazy: witness-only
    return ok(scripture.resolve_ref(ref))


@route("GET", "/passage")
def get_passage(req):
    # Read a passage (verse / range / whole chapter) — the Bible reading primitive.
    ref = (req.query.get("ref") or "").strip()
    if not ref:
        return err(400, "ref required")
    from ...verifiers import scripture  # lazy: witness-only
    # edition: the canon layers' edition for a book beyond the 66 (eng-web by default, engDRA on request)
    return ok(scripture.read_passage(ref, (req.query.get("lang") or "").strip() or None,
                                     edition=(req.query.get("edition") or "").strip() or None))


@route("GET", "/languages")
def get_languages(req):
    # THE BIBLES THIS NODE HOLDS (2026-10-04, Lighthouse 1.0 integrated, not retired): one public-
    # domain translation per language, read from the data dir now. Five 1.0 languages are HELD at
    # the licence gate (see tools/migrate_bible.py) and are simply absent here.
    from ...verifiers import scripture  # lazy
    langs = scripture.languages()
    return ok({"languages": langs, "count": len(langs),
               "note": "GET /passage?ref=John 3:16&lang=es — every row is public domain; the WEB is 'en'."})


@route("GET", "/word_study")
def get_word_study(req):
    s = (req.query.get("strongs") or "").strip()
    if not s:
        return err(400, "strongs required")
    from ...verifiers import scripture  # lazy: witness-only
    return ok(scripture.word_study(s))


@route("GET", "/cross_refs")
def get_cross_refs(req):
    ref = (req.query.get("ref") or "").strip()
    if not ref:
        return err(400, "ref required")
    from ...verifiers import scripture  # lazy: witness-only
    return ok(scripture.cross_references(ref))


@route("GET", "/word_occurrences")
def get_word_occurrences(req):
    s = (req.query.get("strongs") or "").strip()
    if not s:
        return err(400, "strongs required")
    from ...verifiers import scripture  # lazy: witness-only
    return ok(scripture.word_occurrences(s))


@route("GET", "/original")
def get_original(req):
    ref = (req.query.get("ref") or "").strip()
    if not ref:
        return err(400, "ref required")
    from ...verifiers import scripture  # lazy: witness-only
    return ok(scripture.original_words(ref))


@route("GET", "/scripture_for")
def get_scripture_for(req):
    # A plain English WORD → its scripture home in the ORIGINAL tongue (the concordance's
    # "In the Word" register). Finds the word in the WEB text, returns a representative verse's
    # Hebrew/Greek words with Strong's. Conduit — it surfaces what is kept, never generates.
    from ...verifiers import scripture
    return ok(scripture.for_word((req.query.get("word") or "").strip()))


@route("GET", "/canon")
def get_canon(req):
    # The canon as concentric layers — the 66 core + disputed books, framed, never merged.
    from ... import canon
    book = (req.query.get("book") or "").strip()
    return ok(canon.canon_status(book) if book else canon.overview())


@route("GET", "/commentary")
def get_commentary(req):
    # Public-domain, attributed commentary (Matthew Henry) — the father's own words, found.
    ref = (req.query.get("ref") or "").strip()
    if not ref:
        return err(400, "ref required")
    from ... import commentary
    if (req.query.get("sources") or "").strip().lower() in ("1", "true", "yes"):
        # Which sources cover the reference: a separate answer, never a change to the default response.
        return ok(commentary.sources_for(ref))
    return ok(commentary.for_ref(ref, source=(req.query.get("source") or commentary.DEFAULT_SOURCE)))


@route("GET", "/tsk")
def get_tsk(req):
    # Editorial cross-references (openbible.info, CC BY — expansion of the public-domain TSK).
    ref = (req.query.get("ref") or "").strip()
    if not ref:
        return err(400, "ref required")
    try:
        limit = int(req.query.get("limit", "20"))
    except (TypeError, ValueError):
        limit = 20
    from ... import xrefs
    return ok(xrefs.for_ref(ref, limit=limit))


@route("GET", "/xrefs/books")
def get_xrefs_books(req):
    # The book×book cross-reference MAP — the Word's own web of self-reference, aggregated from the
    # openbible/TSK links. No params: the whole 66×66 matrix (memoized). ?from=&to= (book numbers):
    # the actual verse links behind one cell (the drill-down). Found + cited; honest source_missing.
    from ... import xrefs
    fb, tb = req.query.get("from"), req.query.get("to")
    if fb and tb:
        try:
            limit = int(req.query.get("limit", "60"))
        except (TypeError, ValueError):
            limit = 60
        return ok(xrefs.book_pair(fb, tb, limit=limit))
    return ok(xrefs.book_matrix())


@route("GET", "/character")
def get_character(req):
    # A Bible figure from Easton's (1897, PD) — summary + every verse that speaks of them.
    name = (req.query.get("name") or "").strip()
    if not name:
        return err(400, "name required")
    from ... import characters
    rec = characters.get(name)
    return ok(rec) if rec is not None else err(404, "not found in Easton's")


@route("GET", "/characters")
def get_characters(req):
    from ... import characters
    try:
        limit = int(req.query.get("limit", "100"))
    except (TypeError, ValueError):
        limit = 100
    return ok(characters.browse(letter=(req.query.get("letter") or None),
                                search=(req.query.get("search") or None), limit=limit,
                                category=(req.query.get("category") or None)))


@route("GET", "/prophecy")
def get_prophecy(req):
    # Two maps under one door, both attributed and NEVER "HOLDS" (a signpost to Christ, not a proof):
    # the cross-cultural SIGNPOSTS (prophecy.py) and the OT->NT FULFILLMENTS the New Testament itself
    # names (prophecy_fulfillments.py — verdict CONCORDANT, Scripture's own witness carried, not ours).
    from ... import prophecy
    from ... import prophecy_fulfillments as pf
    ref = (req.query.get("ref") or "").strip()
    if ref:                                      # stand on a verse/chapter, see what the NT takes up
        return ok(pf.for_ref(ref))
    tid = (req.query.get("id") or "").strip()
    if tid.startswith("mp_"):                    # one OT->NT fulfillment, whole (both verses' text)
        rec = pf.get(tid)
        return ok(rec) if rec is not None else err(404, "fulfillment not found")
    if tid:                                      # one cross-cultural signpost trace
        rec = prophecy.get(tid)
        return ok(rec) if rec is not None else err(404, "trace not found")
    if (req.query.get("fulfillments") or "").strip():   # the whole OT->NT map, grouped by theme
        return ok(pf.list_all())
    q = (req.query.get("q") or "").strip()
    return ok(prophecy.search(q) if q else prophecy.list_traces())


@route("GET", "/harmony")
def get_harmony(req):
    # Harmony of the Gospels — one event, every gospel that witnesses it, side by side.
    # Witness content: the same gate as /teachings, /prophecy, /commentary.
    from ... import harmony as harmony_mod
    eid = (req.query.get("id") or "").strip()
    if eid:
        rec = harmony_mod.get(eid)
        return ok(rec) if rec is not None else err(404, "event not found")
    return ok(harmony_mod.periods())


@route("GET", "/timeline")
def get_timeline(req):
    # Timeline — Old Testament, New Testament (Acts onward), and Church History, one spine.
    # Witness content: the same gate as /harmony, /teachings, /prophecy, /commentary.
    from ... import timeline as timeline_mod
    eid = (req.query.get("id") or "").strip()
    if eid:
        rec = timeline_mod.get(eid)
        return ok(rec) if rec is not None else err(404, "event not found")
    return ok(timeline_mod.eras())


@route("GET", "/backmatter")
def get_backmatter(req):
    # Back-matter reference tables — weights & measures, names of God, parables, miracles,
    # book introductions, topical index. Disputes carried, refs verified, Strong's linked.
    # Witness content: the same gate as /harmony and /timeline.
    from ... import backmatter as backmatter_mod
    key = (req.query.get("table") or "").strip()
    if key:
        rec = backmatter_mod.get_table(key)
        return ok(rec) if rec is not None else err(404, "table not found")
    return ok(backmatter_mod.tables())


@route("GET", "/places")
def get_places(req):
    # The Atlas — real biblical place coordinates, honest uncertainty. Located places carry
    # coordinates; disputed sites name their candidates; unlocatable places stay blanks.
    # Witness content: the same gate as /harmony, /timeline, /backmatter.
    # The land under the sky (site/land.html): ?journey=<id> one journey measured, ?journeys=1 all of them,
    # ?q= the places a sentence names (each with its Google Earth link and the distances between them).
    from ... import bible_places as places_mod
    nm = (req.query.get("name") or "").strip()
    if nm:
        rec = places_mod.get(nm)
        return ok(rec) if rec is not None else err(404, "place not found")
    jid = (req.query.get("journey") or "").strip()
    if jid:
        rec = places_mod.journey(jid)
        return ok(rec) if rec is not None else err(404, "journey not found")
    if (req.query.get("journeys") or "").strip():
        return ok(places_mod.journeys())
    q = (req.query.get("q") or "").strip()
    if q:
        return ok(places_mod.land_for(q[:2000]) or {"places": []})
    return ok(places_mod.places())


@route("GET", "/here")
def get_here(req):
    # Every layer at one passage (here.py): the places it names, the sky stops at its verses, the face its words fit,
    # and its text for the checker. Witness content, like /places and /resonance.
    ref = (req.query.get("ref") or "").strip()
    if not ref:
        return err(400, "ref required")
    from ... import here as here_mod
    return ok(here_mod.here(ref))


@route("GET", "/resonance")
def get_resonance(req):
    # The word that rang (site/sky.html's guide): verses on creation by speech, each beside a measurement
    # recomputed from named constants. A reading, not a finding: the pairing is marked as ours.
    from ... import resonance
    return ok(resonance.guide())


@route("GET", "/music")
def get_music(req):
    # Hear the elements and the planets (site/sky.html's Listen panel): NIST persistent lines moved down by
    # whole octaves, NASA orbital periods moved up; one shift per level (data/sky_tones.json).
    # scope=elements (default) | element&symbol= | planets | moons | levels | tour (atom to galaxy) | ratios (ratio_finder.py).
    from ... import music
    scope = (req.query.get("scope") or "elements").strip()
    if scope == "planets":
        return ok(music.planets())
    if scope == "moons":
        return ok(music.moons())
    if scope == "levels":
        return ok(music.levels())
    if scope == "tour":
        return ok(music.tour())
    if scope == "ratios":
        from ... import ratio_finder
        return ok(ratio_finder.find())
    if scope == "element":
        r = music.element(req.query.get("symbol") or "")
        return ok(r) if r is not None else err(404, "element not found")
    return ok(music.elements())


@route("GET", "/narratives")
def get_narratives(req):
    # The storyboards — the common narratives charted in the Bible; components (movements)
    # isolate and recombine. Reference points, never identities. Witness content.
    from ... import narratives as narr_mod
    nid = (req.query.get("id") or "").strip()
    mv = (req.query.get("movement") or "").strip()
    if nid:
        rec = narr_mod.get(nid)
        return ok(rec) if rec is not None else err(404, "storyboard not found")
    if mv:
        rec = narr_mod.by_movement(mv)
        return ok(rec) if rec is not None else err(404, "movement not found")
    return ok(narr_mod.storyboards())


@route("GET", "/teachings")
def get_teachings(req):
    # Phase 3 — the teaching-review workspace (Words in Red). Witness content: the engine
    # assembles the frozen Greek anchor + existing sites; the operator records the reading.
    from ... import teachings as teachings_mod
    tid = (req.query.get("id") or "").strip()
    if tid:
        rec = teachings_mod.get(tid)
        return ok(rec) if rec is not None else err(404, "teaching not found")
    return ok(teachings_mod.queue())
