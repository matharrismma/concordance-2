"""Family trees: one door to read, one to write, and the obituary index. Who may do what is concordance/kin.py's."""
from __future__ import annotations

from ..routing import err, ok, route


# POST for a read too: the request is signed, and a signed request does not belong in an address that is logged.
@route("POST", "/kin/read")
def post_kin_read(req):
    from ... import kin
    return kin.answer(req.body, write=False)


@route("POST", "/kin")
def post_kin(req):
    from ... import kin
    return kin.answer(req.body, write=True)


@route("GET", "/kin/obituaries")
def get_kin_obituaries(req):
    from ... import obituaries
    if len(obituaries.letters(req.query.get("last") or "")) < 2:
        return err(400, "last required: at least two letters of the last name")
    years = [str(req.query.get(k) or d) for k, d in (("from", "0"), ("to", "9998"))]
    if not all(y.isascii() and y.isdigit() and len(y) <= 4 for y in years):
        return err(400, "from and to are years, four digits each")
    return ok(obituaries.search(req.query["last"][:80], (req.query.get("first") or "")[:120], int(years[0]), int(years[1]),
                                near=req.query.get("near") == "1"))
