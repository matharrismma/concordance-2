"""NOVELS: Matt's books as a bank of statements and a vocabulary (novel.py). Each answer is the book's own sentences,
cited; a node that does not hold the book says so and names the ones it does. A book not seeded --public answers the
operator alone (the handler decides operator from the socket peer and the token, as for the workshop)."""
from __future__ import annotations

from ..routing import err, ok, route


def _int(req, name: str, default: int) -> int:
    try:
        return int(req.query.get(name) or default)
    except ValueError:
        return default


def _book(req) -> str:
    return (req.query.get("book") or "").strip().lower()


@route("GET", "/novel")
def get_novel(req):
    from ... import novel
    book = _book(req)
    if not book:
        return ok({"novels": novel.held(req.operator)})
    bank = novel.readable(book, req.operator)
    if not bank:
        return err(404, f"this node does not hold {book!r}", "NOT_HELD")
    return ok(bank["book"])


@route("GET", "/novel/statements")
def get_novel_statements(req):
    from ... import novel
    if not _book(req):
        return err(400, "book required")
    res = novel.statements(_book(req), operator=req.operator, episode=_int(req, "episode", 0), chapter=_int(req, "chapter", 0),
                           start=_int(req, "from", 1), limit=_int(req, "limit", 50))
    return ok(res) if res["held"] else err(404, f"this node does not hold {_book(req)!r}", "NOT_HELD")


@route("GET", "/novel/word")
def get_novel_word(req):
    from ... import novel
    if not _book(req):
        return err(400, "book required")
    w = (req.query.get("w") or "").strip()
    res = novel.word(_book(req), w, operator=req.operator, limit=_int(req, "limit", 25)) if w else novel.vocabulary(
        _book(req), operator=req.operator, limit=_int(req, "limit", 100), min_len=_int(req, "min_len", 1))
    return ok(res) if res["held"] else err(404, f"this node does not hold {_book(req)!r}", "NOT_HELD")


@route("GET", "/novel/read")
def get_novel_read(req):
    from ... import novel
    if not _book(req):
        return err(400, "book required")
    res = novel.reading(_book(req), _int(req, "episode", 1), operator=req.operator)
    if not res["held"]:
        return err(404, f"this node does not hold {_book(req)!r}", "NOT_HELD")
    return ok(res) if res["found"] else err(404, "no such episode", "NOT_FOUND")


@route("GET", "/novel/ask")
def get_novel_ask(req):
    from ... import novel
    q = (req.query.get("q") or "").strip()
    if not _book(req) or not q:
        return err(400, "book and q required")
    res = novel.ask(_book(req), q[:500], operator=req.operator, k=_int(req, "k", 5))
    return ok(res) if res["held"] else err(404, f"this node does not hold {_book(req)!r}", "NOT_HELD")
