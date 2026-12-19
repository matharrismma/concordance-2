"""FIND: search, cards, decks, shelves and the drawings of what is kept."""
from __future__ import annotations

from ... import corpus, telemetry
from ..routing import err, ok, route
from ..shared import bounded_limit, cached_scan, card_brief, unchecked_live


@route("GET", "/land")
def get_land(req):
    # Do we already hold a card for this? Then land on it rather than searching again.
    from ... import recall as _recall
    return ok(_recall.land((req.query.get("q") or "").strip()))


@route("GET", "/cards/for-the-group")
def get_cards_for_the_group(req):
    # Communal cards proven useful across several DIFFERENT conversations — the honest
    # candidates for the shared keeping. Candidates only: nothing is published
    # automatically, and a personal card can never appear here.
    from ... import recall as _recall
    try:
        n = max(2, min(int(req.query.get("min") or 3), 50))
    except (TypeError, ValueError):
        n = 3
    return ok(_recall.for_the_group(min_conversations=n))


@route("GET", "/apothecary")
def get_apothecary(req):
    # The Apothecary: read + search the living-with-the-land shelf. ?q= searches,
    # ?id= opens one monograph, bare browses. Safety and verdicts travel with every entry.
    from ... import apothecary as _apo
    if req.query.get("id"):
        res = _apo.get(str(req.query["id"]))
        return ok(res) if res.get("ok") else err(404, res.get("error", "not found"))
    if req.query.get("q"):
        return ok(_apo.search(str(req.query["q"])))
    return ok(_apo.browse())


@route("POST", "/apothecary/propose")
def post_apothecary_propose(req):
    # the write side: received and queued for the keeper — never self-publishing
    if not isinstance(req.body, dict) or not str(req.body.get("text") or "").strip():
        return err(400, "text required")
    from ... import apothecary as _apo
    res = _apo.propose(str(req.body["text"]), name=str(req.body.get("name") or ""),
                       kind=str(req.body.get("kind") or ""))
    return ok(res) if res.get("ok") else err(400, res.get("error", "refused"))


@route("GET", "/search")
def get_search(req):
    q = (req.query.get("q") or "").strip()
    if not q:
        return err(400, "q required")
    limit, capped = bounded_limit(req.query.get("limit"), 20)
    # search_question strips a leading question FRAME to the subject before matching (the airlock,
    # applied to the query), merged with the raw so recall never drops — see corpus.query_subject.
    res = corpus.search_question(q, limit=limit)  # shared keeping (both surfaces)
    expansion = None
    if not res:
        # THE SAME SLOW LANE /ask HAS ALWAYS HAD. Proven live 2026-08-01: /search?q=Rigveda
        # returned 0 while two /ask calls found and carded three public-domain Rigveda sources.
        # Same question, same engine, two doors, two answers — and this was the deaf one.
        # A miss is a slower answer, not a dead end.
        from ... import expand as _expand
        expansion = _expand.expand(q, req.config, plane="human")
        if expansion.get("status") == "acquired":
            res = corpus.search_question(q, limit=limit)      # it is in the library now
    telemetry.record("search", surface=req.surface, query=q, count=len(res))
    out = {"query": q, "count": len(res), "results": [card_brief(c) for c in res]}
    if capped:
        out["limit_capped"] = capped
    if expansion and expansion.get("status") != "acquired":
        # Never a bare zero: say WHY there is nothing, and whether it is coming.
        out["expanded"] = {k: v for k, v in expansion.items() if k != "documents"}
    elif expansion:
        out["expanded"] = {"status": "acquired", "message": expansion.get("message"),
                           "found": len(expansion.get("documents") or [])}
    return ok(out)


# THE THESAURUS door of the reference section — "the words that stand with it" (WordNet synonyms)
# plus the broader IS-A terms. Offline lookup (data/thesaurus.db, built once by
# tools/build_thesaurus.py); the same relation quietly sharpens /search recall (corpus.search_question
# broadens a subject by its synonyms when the literal query under-fills). Empty, never an error, for
# an unknown word or a node with no thesaurus loaded — a miss stays an honest miss.
@route("GET", "/thesaurus")
def get_thesaurus(req):
    w = (req.query.get("q") or req.query.get("word") or "").strip()
    if not w:
        return err(400, "q required")
    from concordance_core import thesaurus as _th
    syn, broader_terms = _th.synonyms(w), _th.broader(w)
    return ok({"word": w, "synonyms": syn, "broader": broader_terms,
               "count": len(syn) + len(broader_terms),
               "note": "WordNet synonyms + broader (IS-A) terms; empty if the word is unknown or "
                        "no thesaurus is loaded on this node"})


# THE DICTIONARY door of the reference section — "what this English word MEANS": Webster's 1913
# (public domain) plus our gathered supplement for terms it predates, each sense labeled with its
# source. Offline lookup (data/dictionary_en.db, built once by tools/build_dictionary.py). The peer
# of the thesaurus (synonyms) and word_study (original languages); it points to them rather than
# duplicating. Empty, never an error, for an unknown word or a node with no dictionary loaded.
@route("GET", "/dictionary")
def get_dictionary(req):
    w = (req.query.get("q") or req.query.get("word") or "").strip()
    if not w:
        return err(400, "q required")
    from ... import dictionary as _dict
    return ok(_dict.define(w))


# THE LOOKUP door — the found-value twin of /verify: return a value deterministically from the
# engine's offline PD data (molar_mass {formula}, element {symbol|name|atomic_number},
# convert {value,from,to}). Consolidated like verify; new kinds don't grow the surface.
@route("GET", "/lookup")
def get_lookup(req):
    kind = (req.query.get("kind") or "").strip()
    if not kind:
        return err(400, "kind required")
    params = {k: v for k, v in req.query.items() if k != "kind"}
    from ... import lookup as _lk
    return ok(_lk.lookup(kind, params))


# Library / keeping tools (ported from 1.0, additive — over the same shared corpus).
@route("GET", "/cards/stats")
def get_cards_stats(req):
    return ok(cached_scan("stats", corpus.stats))


@route("GET", "/cards")
def get_cards(req):
    try:
        limit = int(req.query.get("limit", "20"))
    except (TypeError, ValueError):
        limit = 20
    try:
        offset = int(req.query.get("offset", "0"))
    except (TypeError, ValueError):
        offset = 0
    _sh = req.query.get("shelf") or None
    _call = req.query.get("call") or None       # walk the Dewey call-number tree
    _facet = req.query.get("facet") or None      # filter by controlled facet (verse / person:david)
    return ok(cached_scan("browse:%s:%s:%s:%d:%d" % (_sh or "", _call or "", _facet or "", limit, offset),
                          lambda: corpus.browse(shelf=_sh, call=_call, facet=_facet, limit=limit, offset=offset)))


@route("GET", "/card")
def get_card(req):
    cid = (req.query.get("id") or "").strip()
    if not cid:
        return err(400, "id required")
    c = corpus.get_card(cid)
    if c is None:
        return err(404, "card not found")
    # The same overlay and the same adjoining cards the HTML page shows — so an agent reading
    # JSON and a person reading the page are looking at one thing, and the graph is walkable
    # from either. Both are DERIVED on the way out; the stored card is untouched.
    from ... import present as _present
    _p = _present.derive(c)
    if _p.get("unchecked"):
        # THE SAME LIVE COUNT THE PAGE SHOWS. Fixed here on 2026-08-01 after the HTML surface
        # was corrected and this one was not — the page would report "checked by 2 readers"
        # while an agent fetching the identical card was told nobody had ever looked at it.
        # Correct in one place and absent where the other reader stands is this project's
        # oldest failure, and agents are about 35% of the traffic.
        _p = dict(_p, unchecked=unchecked_live(str(c.get("id") or ""), _p["unchecked"]))
    return ok(dict(c, presentation=_p,
                   neighbors=_present.neighbors(c, resolve=corpus.get_card, limit=8)))


@route("GET", "/tortoise")
def get_tortoise(req):
    # THE TORTOISE — the whole public-domain source behind a catalogue card, fetched on demand and
    # read through (never stored on the box; the box carries the catalogue, not the library). Same
    # allowlist as the ark's fetch: you can only read what is catalogued, into PD hosts only.
    cid = (req.query.get("id") or "").strip()
    if not cid:
        return err(400, "id required")
    c = corpus.get_card(cid)
    if c is None:
        return err(404, "card not found")
    from ... import tortoise as _tortoise
    return ok(_tortoise.open_work(c))


@route("GET", "/witness")
def get_witness(req):
    # THE CLOUD OF WITNESSES' VOICE — public-domain witnesses' VERBATIM words that frame a question,
    # attributed (witness + work + ref + source). Proposes a way of seeing; the gate and the Word
    # dispose — never a verdict. Public (the commons — PD text), honest-empty where the cloud does not
    # reach. Optional `witness=` scopes to one voice. Nothing generated.
    q = (req.query.get("q") or "").strip()
    if not q:
        return err(400, "q required")
    from ... import witness as _witness
    who = (req.query.get("witness") or "").strip() or None
    # F6 (agent/bot audit): this scans the witness cloud per call — cache per (q, witness) by the
    # same per-corpus-version key the sibling scans use, so a repeat is free and cannot be hammered.
    return ok({"q": q, **cached_scan("witness:%s:%s" % (q, who or ""),
                                     lambda: _witness.see(q, witness=who, k=3))})


@route("GET", "/card/connections")
def get_card_connections(req):
    cid = (req.query.get("id") or "").strip()
    if not cid:
        return err(400, "id required")
    r = cached_scan("conn:%s" % cid, lambda: corpus.connections(cid))
    return ok(r) if r is not None else err(404, "card not found")


# The map — the connection-graph over the library (found edges, each sealed). Public on
# both surfaces (one shared library). scope=overview (default) | shelf | card | calltree.
@route("GET", "/graph")
def get_graph(req):
    from ... import graph as _graph
    scope = (req.query.get("scope") or "overview").strip()
    if scope == "overview":
        return ok(_graph.overview())
    if scope == "shelf":
        sh = (req.query.get("shelf") or "").strip()
        if not sh:
            return err(400, "shelf required")
        return ok(_graph.shelf_graph(sh))
    if scope == "card":
        cid = (req.query.get("id") or "").strip()
        if not cid:
            return err(400, "id required")
        r = _graph.neighborhood(cid)
        return ok(r) if r is not None else err(404, "card not found")
    if scope == "calltree":
        # walk the library's call-tree: section -> shelf -> drawer -> folder -> card
        return ok(_graph.calltree(req.query.get("prefix") or ""))
    if scope in ("sky", "light", "path"):
        # the sky (site/sky.html): sampled lights and lines, one light's own lines, or the chain joining two
        from ... import sky as _sky
        if scope == "sky":
            return ok(_sky.sky(req.query.get("cap") or _sky.DEFAULT_CAP))
        if scope == "light":
            cid = (req.query.get("id") or "").strip()
            if not cid:
                return err(400, "id required")
            r = _sky.light(cid)
            return ok(r) if r is not None else err(404, "card not found")
        a, b = (req.query.get("from") or "").strip(), (req.query.get("to") or "").strip()
        if not a or not b:
            return err(400, "from and to required")
        return ok(_sky.path(a, b))
    if scope == "formats":
        # the media plane — the library grouped by artifact format (maps, data, audio, film...)
        return ok(_graph.formats())
    return err(400, "unknown scope")


@route("GET", "/floor")
def get_floor(req):
    # the floor, made visible — the rooted design (both halves) + the two-tree grafts, so a
    # visitor SEES the coherence and is turned upward (Proverbs 9:10).
    from ... import floor as _floor
    # cached per corpus version like its sibling scan routes — payload() is a full-corpus scan
    # (public-card list + grafts), ~2s uncached and repeatable, so it rode the DoS-#1 caution.
    return ok(cached_scan("floor", _floor.payload))


@route("GET", "/locate")
def get_locate(req):
    _q = req.query.get("q") or ""
    return ok(cached_scan("locate:%s" % _q, lambda: corpus.locate(_q)))


# Pronunciation guide (synthesized, honest floor) — a neutral phonetic helper, both surfaces.
@route("GET", "/pronounce")
def get_pronounce(req):
    from ... import pronounce
    text = (req.query.get("text") or req.query.get("word") or "").strip()
    if not text:
        return err(400, "text required")
    return ok(pronounce.guide(text))


# Atlas / grid — the map, read-only.
@route("GET", "/grid")
def get_grid(req):
    from ... import grid
    ax = (req.query.get("axis") or "").strip()
    if ax:
        v = grid.axis_view(ax)
        return ok(v) if v is not None else err(404, "unknown axis")
    return ok(grid.overview())


@route("GET", "/grid/dimension")
def get_grid_dimension(req):
    from ... import grid
    d = (req.query.get("d") or req.query.get("dimension") or "").strip()
    if not d:
        return err(400, "d (dimension) required")
    if d not in grid.DIMENSIONS:
        return err(400, f"unknown dimension '{d[:60]}'; one of: {', '.join(grid.DIMENSIONS)}")
    return ok({"dimension": d, "axes": grid.dimension_axes(d)})


@route("GET", "/seeds")
def get_seeds(req):
    # Seeds of the Word — the Areopagus / logos spermatikos pass. Attributed, CONCORDANT/signpost,
    # NEVER HOLDS; the idol named and refused, the Source named — Jesus Christ (Acts 17; 1 John 4:1-3).
    from ... import seeds as seeds_mod
    sid = (req.query.get("id") or "").strip()
    if sid:
        rec = seeds_mod.get(sid)
        return ok(rec) if rec is not None else err(404, "seed not found")
    q = (req.query.get("q") or "").strip()
    if q:
        return ok(seeds_mod.search(q))
    trad = (req.query.get("tradition") or "").strip()
    base = seeds_mod.list_seeds(trad)
    base["areopagus"] = seeds_mod.method()
    return ok(base)


@route("GET", "/codex")
def get_codex(req):
    # The Codex — the project as a compiled, signed, cross-referenced manuscript.
    # Compiled not authored; witnessed cross-refs + the sealed spine; tier-graded.
    from ... import codex as codex_mod
    return ok(codex_mod.overview())


@route("GET", "/codex/scripture")
def get_codex_scripture(req):
    from ... import codex as codex_mod
    b = (req.query.get("book") or "").strip()
    if b:
        rec = codex_mod.scripture_book(b)
        return ok(rec) if rec is not None else err(404, "book not in index")
    return ok(codex_mod.scripture_summary())


@route("GET", "/codex/themes")
def get_codex_themes(req):
    from ... import codex as codex_mod
    t = (req.query.get("theme") or "").strip()
    if t:
        rec = codex_mod.theme(t)
        return ok(rec) if rec is not None else err(404, "theme not found")
    return ok(codex_mod.load_themes())


@route("GET", "/codex/connections")
def get_codex_connections(req):
    from ... import codex as codex_mod
    return ok(codex_mod.load_connections())


@route("GET", "/codex/artifact")
def get_codex_artifact(req):
    from ... import codex as codex_mod
    return ok(codex_mod.load_artifact())


@route("GET", "/codex/verify")
def get_codex_verify(req):
    from ... import codex as codex_mod
    return ok(codex_mod.verify_artifact())


@route("GET", "/works")
def get_works(req):
    # The Works — a technical volume of the one book: real worked demonstrations of the
    # depth of mathematics, science and engineering the tools reach, each run through the
    # engine and sealed. Proof, not assertion. Grows as demonstrations are added.
    from ... import compendium as works_mod
    return ok({"overview": works_mod.overview(), "demonstrations": works_mod.demonstrations()})


@route("GET", "/works/item")
def get_works_item(req):
    from ... import compendium as works_mod
    rec = works_mod.demonstration((req.query.get("id") or "").strip())
    return ok(rec) if rec is not None else err(404, "demonstration not found")


@route("GET", "/works/artifact")
def get_works_artifact(req):
    from ... import compendium as works_mod
    return ok(works_mod.artifact())


@route("GET", "/works/verify")
def get_works_verify(req):
    from ... import compendium as works_mod
    return ok(works_mod.verify_artifact())


@route("GET", "/decks")
def get_decks(req):
    # The Hare: the curated card sets (decks) with live counts — the atlas renders these.
    from ... import decks as _decks
    return ok({"decks": _decks.all_decks()})


@route("GET", "/decks/predict")
def get_decks_predict(req):
    # "Name the position": which deck(s) does this query call for?
    from ... import decks as _decks
    return ok({"query": req.query.get("q", ""), "predicted": _decks.predict(req.query.get("q", ""), k=3)})


@route("GET", "/deck")
def get_deck(req):
    # Search a deck first (fast), fall back to the whole keeping if it comes up short.
    from ... import decks as _decks
    try:
        lim = min(50, max(1, int(req.query.get("limit") or 12)))
    except (TypeError, ValueError):
        lim = 12
    return ok(_decks.search(req.query.get("q", ""), (req.query.get("id") or "").strip() or None, lim))


@route("GET", "/deck/open")
def get_deck_open(req):
    # Deal the frontloaded hand: open a deck (esp. a need-deck) to the cards it holds, in order,
    # with NO query needed — the anticipated hand for a situation. 404 for an unknown deck id.
    from ... import decks as _decks
    try:
        lim = min(60, max(1, int(req.query.get("limit") or 15)))
    except (TypeError, ValueError):
        lim = 15
    opened = _decks.open_deck((req.query.get("id") or "").strip(), lim)
    return ok(opened) if opened is not None else err(404, "unknown deck")


@route("GET", "/archetypes")
def get_archetypes(req):
    # The characters of the Bible + their micropositions (the pastoral decks).
    from ... import archetypes as _arch
    return ok({"archetypes": _arch.archetypes()})


@route("GET", "/archetypes/match")
def get_archetypes_match(req):
    # Name the position: which biblical moment does this person's need match? The fitting
    # Scripture references come back; the verse — not us — is the answer.
    from ... import archetypes as _arch
    return ok({"need": req.query.get("need", ""), "matches": _arch.match(req.query.get("need", ""), k=3)})


@route("GET", "/archetype")
def get_archetype(req):
    from ... import archetypes as _arch
    rec = _arch.get((req.query.get("id") or "").strip())
    return ok(rec) if rec is not None else err(404, "microposition not found")


@route("POST", "/want")
def post_want(req):
    # THE WANT LIST — the library grows by its misses. Explicit human asks only; the queue is
    # the hive's return-point, and wants.py enforces the covenant by shape, not judgement.
    from ... import wants as _wants
    if not isinstance(req.body, dict):
        return err(400, "query (kind=missing) or card_id (kind=expand) required")
    # The HTTP door is the HUMAN plane (the button, the flag). Agents come through MCP,
    # which opens on the agent plane — held separate until the next human seconds it.
    r = _wants.open_want(query=str(req.body.get("query") or ""),
                         kind=str(req.body.get("kind") or "missing"),
                         card_id=str(req.body.get("card_id") or ""),
                         note=str(req.body.get("note") or ""), plane="human")
    return (ok(r) if r.get("ok") else err(400, r.get("error", "could not record the want")))


@route("GET", "/wants")
def get_wants(req):
    # The desiderata list, posted at the desk — a library is honest about its gaps.
    from ... import wants as _wants
    return ok(_wants.listing(state=(req.query.get("state") or None),
                             plane=(req.query.get("plane") or None)))


@route("GET", "/study_find")
def get_study_find(req):
    # The quick-find index — one lookup across the whole reference section (archetypes,
    # storyboards, tables, atlas, harmony, timeline, encyclopedia). Witness content.
    from ... import study_index as si_mod
    return ok(si_mod.find(req.query.get("q") or "", limit=40))
