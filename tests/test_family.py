"""Family: a link is in the tree only while a record states it. Every person here is invented.

Needs the cryptography library, because every request is signed; skips without it.
"""
from __future__ import annotations

import csv
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

from concordance import family, family_formats, identity, signing  # noqa: E402
from concordance.config import EngineConfig  # noqa: E402
from concordance.web import dispatch  # noqa: E402

pytestmark = pytest.mark.skipif(not identity.signing_available(), reason="needs the cryptography library")
CFG = EngineConfig("witness")
_n = iter(range(10**9))


class Person:
    """Somebody with a key, asking through the web door exactly as the page does."""

    def __init__(self):
        k = identity.create_identity()
        self.pub, self.priv, self.fp = k["public_key"], k["private_key"], k["id"]

    def ask(self, op, tree="", status=200, ts=None, nonce=None, **data):
        payload = json.dumps({"op": op, "tree": tree, "data": data, "ts": time.time() if ts is None else ts,
                              "nonce": nonce or f"nonce-{next(_n):08d}"})
        sig = signing.sign_bytes((family.SIGN_PREFIX + payload).encode(), self.priv)
        got, out = dispatch("POST", "/family/do", {}, {"public_key": self.pub, "payload": payload, "signature": sig}, CFG)
        assert got == status, (got, out)
        return out


CENSUS = {"kind": "source", "ref": "s", "type": "census", "citation": "1900 census, Example County, sheet 6",
          "url": "https://archive.org/details/example/page/n1",
          "words": "Amos Fielding, head, born 1850. Ruth Fielding, wife. Silas Fielding, son, born Mar 1883"}
WHY = "Silas is 17 in the same township where he farmed in 1910, beside the same brother"


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))


@pytest.fixture
def owner():
    return Person()


@pytest.fixture
def tree(owner):
    return owner.ask("create", title="Fielding family", handle="Nell", name="Silas Fielding")["tree"]


def start(owner, tree):
    return owner.ask("read", tree)["self"]


def father(child, source=None, **link):
    items = [{"kind": "person", "ref": "f", "name": "Amos Fielding"}, dict(source or CENSUS),
             {"kind": "link", "relation": "parent", "parent": "f", "child": child, "proofs": [{"source": "s"}],
              "identifies": WHY, **link}]
    return items


def only_link(view):
    (k,) = view["links"].values()
    return k


def test_a_link_a_record_states_joins_the_tree(owner, tree):
    out = owner.ask("propose", tree, items=father(start(owner, tree)), decide="accept")
    assert out["state"] == "accepted" and not out["warnings"]
    v = owner.ask("read", tree)
    assert only_link(v)["status"] == "confirmed" and sum(p["in_tree"] for p in v["people"].values()) == 2


@pytest.mark.parametrize("change, link, why", [
    ({"type": "index"}, {}, "an index entry alone is not proof"),
    ({"type": "tree"}, {}, "someone else's tree is not proof"),
    ({"words": ""}, {}, "exact words"),
    ({"url": ""}, {}, "no link"),
    ({}, {"identifies": ""}, "nobody has said how"),
    ({}, {"proofs": []}, "no source is attached"),
])
def test_what_is_not_proof_is_refused_and_can_only_be_a_lead(owner, tree, change, link, why):
    items = father(start(owner, tree), {**CENSUS, **change}, **link)
    out = owner.ask("propose", tree, status=422, items=items, decide="accept")
    assert out["code"] == "NOT_PROVEN" and why in out["error"]
    assert len(owner.ask("read", tree)["people"]) == 1, "a refused proposal leaves nothing behind"
    owner.ask("propose", tree, items=items, decide="lead")
    v = owner.ask("read", tree)
    assert only_link(v)["status"] == "lead" and sum(p["in_tree"] for p in v["people"].values()) == 1
    assert owner.ask("confirm", tree, status=422, id=only_link(v)["id"])["code"] == "NOT_PROVEN"


def test_a_lead_joins_when_its_proof_arrives(owner, tree):
    owner.ask("propose", tree, items=father(start(owner, tree), proofs=[], identifies=""), decide="lead")
    k = only_link(owner.ask("read", tree))
    owner.ask("propose", tree, decide="accept",
              items=[dict(CENSUS), {"kind": "proof", "on": k["id"], "source": "s", "identifies": WHY}])
    assert only_link(owner.ask("read", tree))["status"] == "confirmed"


def test_words_added_to_a_source_already_there_complete_its_proof(owner, tree):
    owner.ask("propose", tree, items=father(start(owner, tree), {**CENSUS, "words": ""}), decide="lead")
    k = only_link(owner.ask("read", tree))
    add = {"kind": "proof", "on": k["id"], "source": k["proofs"][0]["source"], "words": CENSUS["words"]}
    owner.ask("propose", tree, decide="accept", items=[add])
    k = only_link(owner.ask("read", tree))
    assert k["status"] == "confirmed" and len(k["proofs"]) == 1


def test_the_link_leaves_the_tree_when_its_source_does(owner, tree):
    owner.ask("propose", tree, items=father(start(owner, tree)), decide="accept")
    (sid,) = owner.ask("read", tree)["sources"]
    owner.ask("remove", tree, id=sid, reason="wrong county")
    k = only_link(owner.ask("read", tree))
    assert k["accepted"] and k["status"] == "lead" and k["problems"] == ["no source is attached"]


def test_a_file_edited_by_hand_cannot_confirm_an_unproven_link(owner, tree):
    owner.ask("propose", tree, items=father(start(owner, tree), proofs=[]), decide="lead")
    t = family._load(tree)
    next(iter(t["links"].values())).update(accepted={"by": owner.fp, "at": 1}, status="confirmed")
    family._write(family._path(tree), t)
    assert only_link(owner.ask("read", tree))["status"] == "lead"


def test_words_about_other_people_must_be_looked_at_first(owner, tree):
    items = father(start(owner, tree), {**CENSUS, "words": "John Brown, head. Mary Brown, 40"})
    out = owner.ask("propose", tree, status=409, items=items, decide="accept")
    assert out["code"] == "LOOK_FIRST" and len(out["warnings"]) == 3
    owner.ask("propose", tree, items=items, decide="accept", seen=True)


def test_no_one_is_their_own_ancestor(owner, tree):
    me = start(owner, tree)
    owner.ask("propose", tree, items=father(me), decide="accept")
    dad = only_link(owner.ask("read", tree))["parent"]
    loop = [dict(CENSUS), {"kind": "link", "relation": "parent", "parent": me, "child": dad, "proofs": [{"source": "s"}],
                           "identifies": WHY}]
    assert "own ancestor" in owner.ask("propose", tree, status=422, items=loop, decide="accept", seen=True)["error"]


def test_first_hand_reaches_grandparents_and_no_further(owner, tree):
    known = {"kind": "source", "ref": "s", "type": "first_hand", "citation": "Silas Fielding, from his own knowledge"}
    child = start(owner, tree)
    for name, status in (("Parent One", 200), ("Grand One", 200), ("Great One", 422)):
        out = owner.ask("propose", tree, status=status, decide="accept", items=[
            {"kind": "person", "ref": "p", "name": name}, known,
            {"kind": "link", "relation": "parent", "parent": "p", "child": child, "proofs": [{"source": "s"}]}])
        if status == 200:
            v = owner.ask("read", tree)
            child = next(i for i, p in v["people"].items() if p["name"] == name)
            assert {k["basis"] for k in v["links"].values()} == {"first_hand"}
    assert "first-hand knowledge reaches only" in out["error"]


def test_a_relative_proposes_and_a_reviewer_decides(owner, tree):
    kin, stranger = Person(), Person()
    code = owner.ask("invite", tree)["code"]
    assert code not in family._path(tree).read_text(), "the code itself is not kept"
    kin.ask("join", tree, code=code, handle="Cousin May")
    stranger.ask("join", tree, status=403, code=code, handle="Late")            # once only
    stranger.ask("read", tree, status=404)                                      # a private tree is not admitted to
    out = kin.ask("propose", tree, items=father(start(owner, tree)))
    assert out["state"] == "waiting" and not out["problems"]
    assert not owner.ask("read", tree)["links"], "nothing joins before review"
    kin.ask("review", tree, status=403, proposal=out["proposal"], decide="accept")
    kin.ask("propose", tree, status=403, items=[{"kind": "person", "name": "X"}], decide="accept")
    owner.ask("review", tree, proposal=out["proposal"], decide="accept")
    v = owner.ask("read", tree)
    k = only_link(v)
    assert v["handles"][k["added"]["by"]] == "Cousin May" and k["accepted"]["by"] == owner.fp
    assert [t["id"] for t in kin.ask("mine")["trees"]] == [tree]
    owner.ask("member", tree, member=kin.fp, role="remove")
    kin.ask("read", tree, status=404)
    assert owner.ask("read", tree)["handles"][kin.fp] == "Cousin May" and not kin.ask("mine")["trees"]


def test_a_request_is_signed_fresh_and_used_once(owner, tree):
    payload = json.dumps({"op": "read", "tree": tree, "data": {}, "ts": time.time(), "nonce": "nonce-xx"})
    body = {"public_key": owner.pub, "payload": payload, "signature": signing.sign_bytes(b"other", owner.priv)}
    assert dispatch("POST", "/family/do", {}, body, CFG)[0] == 401
    owner.ask("read", tree, status=401, ts=time.time() - 3600)
    owner.ask("lead", tree, nonce="nonce-once", text="Ask Aunt Jo")
    owner.ask("lead", tree, nonce="nonce-once", status=409, text="Ask Aunt Jo")
    assert len(owner.ask("read", tree)["leads"]) == 1
    for bad in (None, [], {"public_key": 1}, {"public_key": "x", "payload": "{}", "signature": "y"}):
        assert dispatch("POST", "/family/do", {}, bad, CFG)[0] in (400, 401)
    for bad in ("../../etc/passwd", "", None, "fam_0000000000000000"):
        assert dispatch("GET", "/family/tree", {"id": bad}, None, CFG)[0] == 404


def test_only_web_links_are_kept(owner, tree):
    items = father(start(owner, tree), {**CENSUS, "url": "javascript:alert(1)"})
    owner.ask("propose", tree, status=400, items=items)


def test_leads_and_searches_are_kept_apart(owner, tree):
    owner.ask("lead", tree, text="A Harold in Ohio may be a brother", about=start(owner, tree))
    owner.ask("search", tree, where="1910 census, Example County", looked_for="Silas", found="nothing")
    v = owner.ask("read", tree)
    (lead,), (s,) = v["leads"].values(), v["searches"].values()
    owner.ask("lead", tree, id=lead["id"], outcome="a different family")
    assert s["found"] == "nothing" and owner.ask("read", tree)["leads"][lead["id"]]["closed"]["outcome"]


def test_two_records_that_disagree_are_both_kept(owner, tree):
    me = start(owner, tree)
    for year in ("Mar 1883", "1885"):
        owner.ask("propose", tree, decide="accept", items=[dict(CENSUS), {
            "kind": "fact", "person": me, "fact": "birth", "date": year, "proofs": [{"source": "s"}]}])
    (c,) = owner.ask("read", tree)["people"][me]["conflicts"]
    assert c["about"] == "birth" and [v["date"] for v in c["values"]] == ["Mar 1883", "1885"]


def _grow(owner, tree):
    """Silas (living) > Amos (died 1950) > Enoch, whose dates nobody recorded."""
    me = start(owner, tree)
    obit = {"kind": "source", "ref": "s", "type": "obituary", "citation": "The Example Gazette, 5 May 1950",
            "url": "https://example.org/1950", "words": "Amos Fielding, son of Enoch Fielding, leaves a son, Silas Fielding"}
    owner.ask("propose", tree, decide="accept", items=[
        obit, {"kind": "person", "ref": "a", "name": "Amos Fielding", "sex": "M", "living": False},
        {"kind": "person", "ref": "e", "name": "Enoch Fielding", "sex": "M"},
        {"kind": "link", "relation": "parent", "parent": "a", "child": me, "proofs": [{"source": "s"}], "identifies": WHY},
        {"kind": "link", "relation": "parent", "parent": "e", "child": "a", "proofs": [{"source": "s"}],
         "identifies": "the same notice names both"},
        {"kind": "fact", "person": "a", "fact": "birth", "date": "2 Feb 1880", "proofs": [{"source": "s"}]},
        {"kind": "fact", "person": me, "fact": "birth", "date": "9 Sep 1949", "place": "Example Falls",
         "proofs": [{"source": "s"}]}])
    owner.ask("lead", tree, text="Private family matter")


def test_the_public_never_sees_the_living(owner, tree):
    _grow(owner, tree)
    assert dispatch("GET", "/family/tree", {"id": tree}, None, CFG)[0] == 404, "private until opened"
    owner.ask("settings", tree, public=True)
    for path, q in (("/family/tree", {}), ("/family/export", {"format": "json"}), ("/family/export", {"format": "gedcom"})):
        status, out = dispatch("GET", path, {"id": tree, **q}, None, CFG)
        said = json.dumps(out)
        assert status == 200 and "Enoch" in said and "leaves a son, [a living person]" in said
        for private in ("Silas", "9 Sep 1949", "Example Falls", "Private family matter", "Nell", owner.fp, WHY):
            assert private not in said, (path, q, private)
    owner.ask("settings", tree, living="name")
    said = json.dumps(dispatch("GET", "/family/tree", {"id": tree}, None, CFG)[1])
    assert "Silas Fielding" in said and "9 Sep 1949" not in said and "Example Falls" not in said


def test_unknown_is_living_until_the_years_say_otherwise(owner, tree):
    _grow(owner, tree)
    t = family._load(tree)
    names = lambda year: {t["people"][p]["name"] for p in family.living_people(t, year)}  # noqa: E731
    assert names(2026) == {"Silas Fielding"}             # Enoch had a son in 1880, so was born by 1868
    assert names(1970) == {"Silas Fielding", "Enoch Fielding"}
    assert names(2100) == {"Silas Fielding"}             # marked living by the family: the years do not overrule them


def _lattice_tree(links, sexes, lead=()):
    """Bare links, accepted and proven, for the shape alone."""
    names = sorted({n for pair in links for n in pair[:2]})
    src = {"s": {"id": "s", "type": "census", "citation": "c", "url": "https://example.org", "words": "son of"}}
    return {"self": "me", "facts": {}, "sources": src,
            "people": {n: {"id": n, "name": n, "sex": sexes.get(n, "")} for n in names},
            "links": {f"k{i}": {"id": f"k{i}", "relation": "parent", "child": p[0], "parent": p[1], "identifies": "x",
                                "by": p[2] if len(p) > 2 else "birth", "proofs": [{"source": "s", "words": ""}],
                                "accepted": None if p in lead else {"by": "o", "at": 1}} for i, p in enumerate(links)}}


FOUR = [("me", "dad"), ("me", "mum"), ("dad", "dd"), ("dad", "dm"), ("mum", "md"), ("mum", "mm"), ("dd", "ddd"), ("mm", "mmd")]
SEXES = {"me": "M", "dad": "M", "mum": "F", "dd": "M", "dm": "F", "md": "M", "mm": "F", "ddd": "M", "mmd": "M"}


def _on(out, strand):
    return {n["id"] for n in out["nodes"] if strand in n["strands"]}


def test_each_strand_follows_its_own_rule():
    out = family.lattice(_lattice_tree(FOUR, SEXES), "me")
    assert _on(out, "y") == {"me", "dad", "dd", "ddd"}
    assert _on(out, "mt") == {"me", "mum", "mm"}
    assert _on(out, "x") == {"me", "mum", "md", "mm", "mmd"}, "a son has no X from his father"
    assert {n["id"]: n["share"] for n in out["nodes"]}["ddd"] == 1 / 8
    assert out["ends"]["y"]["at"] == "ddd" and out["ends"]["mt"]["at"] == "mm" and not out["rejoin"]
    her = family.lattice(_lattice_tree(FOUR, {**SEXES, "me": "F"}), "me")
    assert not _on(her, "y") and "y" not in her["ends"]
    assert _on(her, "x") == {"me", "mum", "md", "mm", "mmd", "dad", "dm"}, "a daughter's father passes on his mother's X"


def test_lines_that_rejoin_are_one_person_with_the_shares_added():
    """The parents are first cousins: dd and md are brothers, sons of one couple."""
    links = [k for k in FOUR if k[0] not in ("dd", "mm")] + [("dd", "gg"), ("md", "gg"), ("dd", "gw"), ("md", "gw")]
    out = family.lattice(_lattice_tree(links, {**SEXES, "gg": "M", "gw": "F"}), "me")
    assert sorted(out["rejoin"]) == ["gg", "gw"] and len(out["nodes"]) == 9
    gg = next(n for n in out["nodes"] if n["id"] == "gg")
    assert (gg["paths"], gg["share"], gg["level"]) == (2, 0.25, 3)


def test_only_birth_carries_a_strand():
    adopted = family.lattice(_lattice_tree([("me", "dad", "adoption"), ("me", "mum")], SEXES), "me")
    assert {n["id"] for n in adopted["nodes"]} == {"me", "mum"} and adopted["ends"]["y"]["at"] == "me"


def test_a_lead_is_left_out_or_marked():
    t = _lattice_tree(FOUR, SEXES, lead=[("dad", "dd")])
    out = family.lattice(t, "me")
    assert _on(out, "y") == {"me", "dad"} and out["ends"]["y"]["leads"] == 1
    out = family.lattice(t, "me", leads=True)
    sure = {n["id"]: n["sure"] for n in out["nodes"]}
    assert _on(out, "y") == {"me", "dad", "dd", "ddd"} and sure["dad"] and not sure["dd"] and not sure["ddd"]


def test_a_loop_among_leads_ends():
    t = _lattice_tree([("me", "dad"), ("dad", "dd"), ("dd", "me")], SEXES, lead=[("dd", "me")])
    assert len(family.lattice(t, "me", leads=True)["nodes"]) == 3


def test_a_member_reads_the_lattice_and_a_stranger_does_not(owner, tree):
    _grow(owner, tree)
    out = owner.ask("lattice", tree)
    assert [n["level"] for n in out["nodes"]] == [0, 1, 2]
    Person().ask("lattice", tree, status=404)
    owner.ask("propose", tree, status=400, items=[{"kind": "person", "ref": "z", "name": "Z"}, {
        "kind": "link", "relation": "parent", "parent": "z", "child": out["start"], "by": "magic"}])


def test_our_own_export_comes_back_whole(owner, tree):
    _grow(owner, tree)
    out = owner.ask("export", tree, format="json")
    assert "_nonces" not in out["content"] and "invites" not in json.loads(out["content"])
    new = owner.ask("create", title="Again", handle="Nell", name="Silas Fielding")["tree"]
    got = owner.ask("import", new, name="tree.json", content=out["content"])
    assert (got["people"], got["links"], got["facts"], got["confirmed"]) == (3, 2, 2, 4)
    v = owner.ask("read", new)
    assert len(v["people"]) == 3 and v["people"][v["self"]]["name"] == "Silas Fielding" and len(v["leads"]) == 1
    # the same file in someone's tree that has links already is another person's tree: leads
    assert owner.ask("import", new, name="tree.json", content=out["content"])["confirmed"] == 0


def test_a_restored_file_cannot_smuggle_in_an_unproven_link(owner, tree):
    _grow(owner, tree)
    d = json.loads(owner.ask("export", tree, format="json")["content"])
    for s in d["sources"].values():
        s["words"] = ""
    new = owner.ask("create", title="Again", handle="Nell")["tree"]
    owner.ask("import", new, name="tree.json", content=json.dumps(d))
    assert {k["status"] for k in owner.ask("read", new)["links"].values()} == {"lead"}


def test_gedcom_carries_the_proof_out_and_comes_back_as_leads(owner, tree):
    _grow(owner, tree)
    ged = owner.ask("export", tree, format="gedcom")["content"]
    lines = ged.split("\r\n")
    assert lines[0] == "0 HEAD" and lines[-2] == "0 TRLR" and max(map(len, lines)) <= 255
    assert "1 NAME Amos /Fielding/" in lines and "3 TEXT Amos Fielding, son of Enoch Fielding, leaves a son, Silas Fielding" in lines
    new = owner.ask("create", title="Again", handle="Nell")["tree"]
    got = owner.ask("import", new, name="tree.ged", content="\ufeff" + ged)
    assert (got["people"], got["links"], got["sources"], got["confirmed"]) == (3, 2, 1, 0)
    v = owner.ask("read", new)
    assert {k["status"] for k in v["links"].values()} == {"lead"}
    assert all(p["words"] for k in v["links"].values() for p in k["proofs"])
    assert next(iter(v["sources"].values()))["type"] == "obituary"
    assert next(iter(v["people"].values()))["added"]["from"]["file"] == "tree.ged"


def test_an_adoption_survives_gedcom(owner, tree):
    owner.ask("propose", tree, items=father(start(owner, tree), by="adoption"), decide="accept")
    ged = owner.ask("export", tree, format="gedcom")["content"]
    assert "2 PEDI adopted" in ged
    new = owner.ask("create", title="Again", handle="Nell")["tree"]
    owner.ask("import", new, name="t.ged", content=ged)
    assert only_link(owner.ask("read", new))["by"] == "adoption"


def test_long_and_odd_words_survive_gedcom():
    words = "a@b.example  " + "word " * 200 + "\nsecond line\n\nfourth " + "x" * 700
    node = family_formats._parse("0 HEAD\n" + "\n".join(family_formats._lines(0, "TEXT", words)))["TEXT"][0]
    assert node.text() == words


@pytest.mark.parametrize("content", ["", "hello", "{", "{}", '{"format":"narrowhighway-family/1"}', "[" * 5000, "{" * 5000,
                                     "0 HEAD\n0 TRLR", '{"people":{"a":1},"sources":{},"links":{},"facts":{}}'])
def test_a_file_that_is_not_a_tree_is_refused_plainly(owner, tree, content):
    owner.ask("import", tree, status=400, name="x", content=content)


def test_a_large_gedcom_is_read_and_shown_in_time(owner, tree):
    n = 3000
    ged = ["0 HEAD"] + [x for i in range(n) for x in (f"0 @I{i}@ INDI", f"1 NAME P{i} /Fielding/", "1 BIRT", f"2 DATE {1700 + i % 200}")]
    for i in range(n // 3):
        ged += [f"0 @F{i}@ FAM", f"1 HUSB @I{i}@", f"1 WIFE @I{i + n // 3}@", f"1 CHIL @I{i + 2 * n // 3}@"]
    t0 = time.time()
    assert owner.ask("import", tree, name="big.ged", content="\n".join(ged))["links"] == n
    assert len(owner.ask("read", tree)["people"]) == n + 1
    assert time.time() - t0 < 10


def test_only_the_owner_erases_and_by_name(owner, tree):
    owner.ask("delete", tree, status=400, title="wrong")
    owner.ask("delete", tree, title="Fielding family")
    owner.ask("read", tree, status=404)
    assert not owner.ask("mine")["trees"]


# ── the obituary index ──
def _find(**query):
    return dispatch("GET", "/family/obituaries", query, None, CFG)


def test_the_obituary_index_says_when_it_is_not_there(tmp_path, monkeypatch):
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    status, body = _find(last="Smith")
    assert status == 200 and body["available"] is False and body["rows"] == []


def test_the_obituary_index_is_built_and_searched(tmp_path, monkeypatch):
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    import build_obituaries
    src = tmp_path / "index.csv"
    with open(src, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(build_obituaries.WANTED)
        w.writerow(["Smith", "Clara", "Mrs", "Edwin", "1958-11-08", "Chattanooga Times", "Vol 1, page 12."])
        w.writerow(["Smyth", "Otis", "", "", "1936-02-01", "Chattanooga Times", ""])
        w.writerow(["O'Dell", "100%_Real", "", "", "1950-01-01", "Chattanooga Times", ""])
        w.writerow(["", "Nobody", "", "", "1950-01-01", "Chattanooga Times", ""])
    assert build_obituaries.build(src) == 3
    body = _find(last="smith")[1]
    assert body["count"] == 1 and body["rows"][0] == {"last": "Smith", "first": "Clara (Mrs)", "spouse": "Edwin",
                                                      "date": "1958-11-08", "paper": "Chattanooga Times", "page": "12"}
    assert _find(last="Smith", near="1")[1]["count"] == 2
    assert _find(last="Smith", first="edwin")[1]["count"] == 1 and _find(last="Smith", first="otis")[1]["count"] == 0
    assert _find(last="Smith", near="1", **{"from": "1936", "to": "1936"})[1]["count"] == 1
    assert _find(last="ODell", first="%")[1]["count"] == 1 and _find(last="Smith", first="%")[1]["count"] == 0
    for bad in ({"last": "F"}, {}, {"last": "Smith", "from": "x"}, {"last": "Smith", "to": "99999"}):
        assert _find(**bad)[0] == 400


# ── the record tree beside the genetic one ──
DNA = {"kind": "source", "ref": "d", "type": "dna", "citation": "A branch report", "held_at": "with the family"}


def _cousins(owner, tree):
    """Silas and Enoch, brothers by the census, sons of Amos."""
    silas = start(owner, tree)
    owner.ask("propose", tree, decide="accept", seen=True, items=[
        {"kind": "person_edit", "person": silas, "sex": "M"}, {"kind": "person", "ref": "f", "name": "Amos Fielding", "sex": "M"},
        {"kind": "person", "ref": "b", "name": "Enoch Fielding", "sex": "M"}, dict(CENSUS),
        *({"kind": "link", "relation": "parent", "parent": "f", "child": c, "proofs": [{"source": "s"}], "identifies": WHY}
          for c in (silas, "b")),
        {"kind": "fact", "person": "f", "fact": "birth", "date": "1850", "proofs": [{"source": "s"}]},
        {"kind": "fact", "person": silas, "fact": "birth", "date": "Mar 1883", "proofs": [{"source": "s"}]}])
    by = {p["name"]: i for i, p in owner.ask("read", tree)["people"].items()}
    return by["Silas Fielding"], by["Enoch Fielding"], by["Amos Fielding"]


def _branch(owner, tree, person, name, kind="y_branch", status=200, source=DNA):
    return owner.ask("propose", tree, status=status, decide="accept", seen=True, items=[
        dict(source), {"kind": "fact", "person": person, "fact": kind, "text": name, "proofs": [{"source": "d"}]}])


@pytest.mark.parametrize("other,says", [("R-M269", "agree"), ("R-U106", "agree"), ("I1", "disagree")])
def test_brothers_by_the_records_must_share_a_branch(owner, tree, other, says):
    a, b, dad = _cousins(owner, tree)
    _branch(owner, tree, a, "r-m269")
    _branch(owner, tree, b, other)
    (pair,) = owner.ask("two_trees", tree)["pairs"]
    assert pair["says"] == says and pair["common"] == dad and len(pair["links"]) == 2
    rec = owner.ask("proof", tree, strand="y", a=a, b=b)["record"]
    assert rec["checked"]["verdict"] == ("HOLDS" if says == "disagree" else "NOTHING_TO_COMPUTE")


def test_a_shared_branch_alone_is_only_a_lead(owner, tree):
    a = start(owner, tree)
    owner.ask("propose", tree, decide="accept", seen=True, items=[{"kind": "person", "name": "Otis Marsh", "sex": "M"}])
    b = next(i for i in owner.ask("read", tree)["people"] if i != a)
    _branch(owner, tree, a, "R-M269")
    _branch(owner, tree, b, "R-M269")
    (pair,) = owner.ask("two_trees", tree)["pairs"]
    assert pair["says"] == "lead" and not pair["links"] and not owner.ask("read", tree)["links"]


def test_the_mothers_line_needs_three_mutations_to_disagree(owner, tree):
    a, b, _ = _cousins(owner, tree)
    _branch(owner, tree, a, "H1", "mt_branch")
    _branch(owner, tree, b, "J1c", "mt_branch")
    (pair,) = owner.ask("two_trees", tree)["pairs"]
    assert pair["apart"] >= 3 and pair["says"] == "apart"       # the census joins them by their father, not a mother


def test_a_branch_needs_a_real_name_a_dna_test_and_a_man_for_the_y(owner, tree):
    a, _, dad = _cousins(owner, tree)
    _branch(owner, tree, a, "R-NOSUCH", status=400)
    _branch(owner, tree, a, "R-M269", status=422, source={**CENSUS, "ref": "d"})
    owner.ask("propose", tree, decide="accept", seen=True, items=[{"kind": "person_edit", "person": dad, "sex": "F"}])
    _branch(owner, tree, dad, "R-M269", status=400)


def test_a_branch_is_never_public(owner, tree):
    _, _, dad = _cousins(owner, tree)
    _branch(owner, tree, dad, "R-M269")
    owner.ask("propose", tree, decide="accept", seen=True, items=[{"kind": "person_edit", "person": dad, "living": False}])
    owner.ask("settings", tree, public=True)
    status, out = dispatch("GET", "/family/tree", {"id": tree}, None, CFG)
    assert status == 200 and "R-M269" not in json.dumps(out) and "branch report" not in json.dumps(out)
    for fmt in ("json", "gedcom"):
        assert "R-M269" not in json.dumps(dispatch("GET", "/family/export", {"id": tree, "format": fmt}, None, CFG)[1])


def test_a_link_is_checked_and_sealed_and_a_stranger_gets_nothing(owner, tree):
    import verify_seal
    _cousins(owner, tree)
    link = next(iter(owner.ask("read", tree)["links"]))
    rec = next(r for r in (owner.ask("proof", tree, id=k)["record"] for k in owner.ask("read", tree)["links"]) if r["checked"]["steps"])
    assert rec["status"] == "confirmed" and rec["checked"]["verdict"] == "HOLDS"
    assert verify_seal.verify(rec)[0]
    assert not verify_seal.verify({**rec, "identifies": "changed"})[0]
    Person().ask("proof", tree, status=404, id=link)
    Person().ask("two_trees", tree, status=404)


def test_the_browser_seals_as_the_house_does(tmp_path):
    """site/genes.js writes the same canonical form as validate.py, so one tool re-checks both."""
    node = shutil.which("node")
    if not node:
        pytest.skip("needs node")
    from concordance.validate import content_hash
    rec = {"b": [1, True, "é “x”\n"], "a": {"z": "", "y": None}, "content_hash": "x"}
    js = "require(process.argv[1]).seal(JSON.parse(process.argv[2])).then(h=>console.log(h))"
    got = subprocess.run([node, "-e", js, str(ROOT / "site" / "genes.js"), json.dumps(rec)], capture_output=True, text=True, check=True)
    assert got.stdout.strip() == content_hash(rec, exclude=("content_hash",))
