"""THE STATEMENT BANK (bank.py): every text the node holds as found statements and the words they use, read aloud and
talked through. Each answer is a source's own sentences, cited. A source not seeded public answers the operator alone
(the handler decides operator from the socket peer and the token, as for the workshop); to anyone else it is not held."""
from __future__ import annotations

from ..routing import err, ok, route


def _int(req, name: str, default: int) -> int:
    try:
        return int(req.query.get(name) or default)
    except ValueError:
        return default


def _source(req) -> str:
    return (req.query.get("source") or "").strip().lower()


def _not_held(source: str):
    return err(404, f"this node does not hold {source!r}", "NOT_HELD")


@route("GET", "/bank")
def get_bank(req):
    from ... import bank
    source = _source(req)
    if not source:
        return ok(bank.sources(req.operator))
    src = bank.readable(source, req.operator)
    return ok(src["source"]) if src else _not_held(source)


@route("GET", "/bank/statements")
def get_bank_statements(req):
    from ... import bank
    if not _source(req):
        return err(400, "source required")
    res = bank.statements(_source(req), operator=req.operator, section=(req.query.get("section") or "").strip(),
                          start=_int(req, "from", 1), limit=_int(req, "limit", 50))
    return ok(res) if res["held"] else _not_held(_source(req))


@route("GET", "/bank/word")
def get_bank_word(req):
    from ... import bank
    if _source(req) and not bank.readable(_source(req), req.operator):
        return _not_held(_source(req))
    w = (req.query.get("w") or "").strip()
    if w:
        return ok(bank.word(w, operator=req.operator, source=_source(req), limit=_int(req, "limit", 25)))
    return ok(bank.vocabulary(operator=req.operator, source=_source(req), limit=_int(req, "limit", 100),
                              min_len=_int(req, "min_len", 1)))


@route("GET", "/bank/read")
def get_bank_read(req):
    from ... import bank
    section = (req.query.get("section") or "").strip()
    if not _source(req) or not section:
        return err(400, "source and section required")
    res = bank.reading(_source(req), section, operator=req.operator)
    if not res["held"]:
        return _not_held(_source(req))
    return ok(res) if res["found"] else err(404, "no such section", "NOT_FOUND")


@route("GET", "/bank/ask")
def get_bank_ask(req):
    from ... import bank
    q = (req.query.get("q") or "").strip()
    if not q:
        return err(400, "q required")
    res = bank.ask(q[:500], operator=req.operator, source=_source(req), k=_int(req, "k", 5))
    return ok(res) if res["held"] else _not_held(_source(req))
