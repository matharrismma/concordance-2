"""FAMILY: a tree that holds only what a record states. One signed door for the family, two open ones for a public tree."""
from __future__ import annotations

from ..routing import err, ok, route


def _answer(fn, *args):
    from ... import family
    try:
        return ok(fn(*args))
    except family.Refused as e:
        status, payload = err(e.status, str(e), str(e.more.get("code") or ""))
        return status, {**payload, **{k: v for k, v in e.more.items() if k != "code"}}


@route("POST", "/family/do")
def post_family_do(req):
    from ... import family
    b = req.body if isinstance(req.body, dict) else {}
    return _answer(family.do, b.get("public_key"), b.get("payload"), b.get("signature"))


@route("GET", "/family/tree")
def get_family_tree(req):
    from ... import family
    return _answer(family.public_view, req.query.get("id"))


@route("GET", "/family/export")
def get_family_export(req):
    from ... import family
    return _answer(family.public_export, req.query.get("id"), req.query.get("format") or "json")
