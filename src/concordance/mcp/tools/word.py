"""WORD: Scripture at depth."""
from __future__ import annotations

from typing import Any

from . import Call, tool


@tool("read_passage")
def read_passage(args: dict, call: Call) -> Any:
    from ...verifiers import scripture
    return scripture.read_passage(args.get("ref", ""), (str(args.get("lang") or "").strip() or None),
                                  edition=(str(args.get("edition") or "").strip() or None))


@tool("word_study")
def word_study(args: dict, call: Call) -> Any:
    from ...verifiers import scripture
    return scripture.word_study(args.get("strongs", ""))


@tool("cross_references")
def cross_references(args: dict, call: Call) -> Any:
    from ...verifiers import scripture
    return scripture.cross_references(args.get("ref", ""))


# word_occurrences folded into word_study (which already returns every occurrence); the web
# route /word_occurrences keeps the paginated concordance-listing view.
@tool("commentary")
def commentary(args: dict, call: Call) -> Any:
    from ... import commentary
    if args.get("sources") is True:  # which sources cover the reference: a separate answer, never the default
        return commentary.sources_for(args.get("ref", ""))
    return commentary.for_ref(args.get("ref", ""), source=args.get("source") or commentary.DEFAULT_SOURCE)


@tool("tsk_cross_references")
def tsk_cross_references(args: dict, call: Call) -> Any:
    from ... import xrefs
    return xrefs.for_ref(args.get("ref", ""), limit=int(args.get("limit", 20)))


@tool("character_get")
def character_get(args: dict, call: Call) -> Any:
    from ... import characters
    rec = characters.get(args.get("name", ""))
    return rec if rec is not None else {"error": "not found in Easton's"}


@tool("characters_browse")
def characters_browse(args: dict, call: Call) -> Any:
    from ... import characters
    return characters.browse(letter=args.get("letter"), search=args.get("search"),
                             limit=int(args.get("limit", 100)))


@tool("prophecy_traces")
def prophecy_traces(args: dict, call: Call) -> Any:
    from ... import prophecy
    if args.get("id"):
        rec = prophecy.get(args["id"])
        return rec if rec is not None else {"error": "trace not found"}
    return prophecy.search(args["q"]) if args.get("q") else prophecy.list_traces()


@tool("harmony")
def harmony(args: dict, call: Call) -> Any:
    from ... import harmony
    if args.get("id"):
        rec = harmony.get(args["id"])
        return rec if rec is not None else {"error": "event not found"}
    return harmony.periods()


@tool("timeline")
def timeline(args: dict, call: Call) -> Any:
    from ... import timeline
    if args.get("id"):
        rec = timeline.get(args["id"])
        return rec if rec is not None else {"error": "event not found"}
    return timeline.eras()


@tool("backmatter")
def backmatter(args: dict, call: Call) -> Any:
    from ... import backmatter as _bm
    if args.get("table"):
        rec = _bm.get_table(str(args["table"]))
        return rec if rec is not None else {"error": "table not found"}
    return _bm.tables()


@tool("bible_places")
def bible_places(args: dict, call: Call) -> Any:
    from ... import bible_places as _bp
    if args.get("name"):
        rec = _bp.get(str(args["name"]))
        return rec if rec is not None else {"error": "place not found"}
    return _bp.places()


@tool("narratives")
def narratives(args: dict, call: Call) -> Any:
    from ... import narratives as _narr
    if args.get("id"):
        rec = _narr.get(str(args["id"]))
        return rec if rec is not None else {"error": "storyboard not found"}
    if args.get("movement"):
        rec = _narr.by_movement(str(args["movement"]))
        return rec if rec is not None else {"error": "movement not found"}
    return _narr.storyboards()


@tool("study_find")
def study_find(args: dict, call: Call) -> Any:
    from ... import study_index as _si
    return _si.find(str(args.get("q") or ""), limit=40)


@tool("original_words")
def original_words(args: dict, call: Call) -> Any:
    from ...verifiers import scripture as _scr
    ref = str(args.get("ref") or "").strip()
    return _scr.original_words(ref) if ref else {"error": "ref required"}


@tool("canon")
def canon(args: dict, call: Call) -> Any:
    from ... import canon as _canon
    book = str(args.get("book") or "").strip()
    return _canon.canon_status(book) if book else _canon.overview()


@tool("teachings")
def teachings(args: dict, call: Call) -> Any:
    from ... import teachings as _teach
    if args.get("id"):
        rec = _teach.get(str(args["id"]))
        return rec if rec is not None else {"error": "teaching not found"}
    return _teach.queue()


@tool("seeds")
def seeds(args: dict, call: Call) -> Any:
    from ... import seeds
    if args.get("id"):
        rec = seeds.get(args["id"])
        return rec if rec is not None else {"error": "seed not found"}
    if args.get("q"):
        return seeds.search(args["q"])
    base = seeds.list_seeds(args.get("tradition", ""))
    base["areopagus"] = seeds.method()
    return base
