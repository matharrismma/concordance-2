"""Family trees (concordance/kin.py): who may open one, what may join it, and what is never kept.

Every request here goes in as the page sends it: JSON text signed by a key, through the HTTP dispatch.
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

from concordance import identity, kin, kin_rules, signing  # noqa: E402
from concordance.config import EngineConfig  # noqa: E402
from concordance.web import api  # noqa: E402

pytestmark = pytest.mark.skipif(not identity.signing_available(), reason="needs the signing extra")
WORDS = "Listed as son in the home of the father"


@pytest.fixture(autouse=True)
def _own_data(tmp_path, monkeypatch):
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("CONCORDANCE_KIN", raising=False)


class Person:
    """Someone with a key, asking as the page asks."""
    n = 0

    def __init__(self):
        self.k = identity.create_identity()

    def envelope(self, act, at=None, **args):
        Person.n += 1
        msg = json.dumps({"act": act, "at": int(time.time()) if at is None else at, "nonce": str(Person.n), **args})
        return {"msg": msg, "public_key": self.k["public_key"],
                "sig": signing.sign_bytes(kin.DOMAIN + msg.encode(), self.k["private_key"])}

    def ask(self, act, **args):
        return post(self.envelope(act, **args), read=act in kin.READS)


def post(envelope, read=False):
    return api.dispatch("POST", "/kin/read" if read else "/kin", {}, envelope, EngineConfig())


def good(answer):
    assert answer[0] == 200, answer
    return answer[1]


def person(i, **more):
    return {"id": i, "n": i.title() + " Marsh", "died": True, **more}


def record(i="r1", kind="Census", **more):
    return {"id": i, "t": "1880 census", "type": kind, "u": "https://example.org/1880", "says": WORDS, **more}


def link(a, b, **more):
    return {"id": f"{a}-{b}", "rel": "parent", "a": a, "b": b, "says": WORDS, "match": ["Full name", "Place"],
            "recs": ["r1"], "ok": True, **more}


def bundle(i="b1", **cols):
    return {"id": i, "who": "whoever the form says",
            **{c: {d["id"]: d for d in cols.get(c, [])} for c in ("people", "records", "links", "notes")}}


FAMILY = [["people", "john", person("john", by=1860)], ["people", "sam", person("sam", by=1830, dy=1900)],
          ["records", "r1", record()], ["links", "john-sam", link("john", "sam")]]


def tree_with(*roles):
    """A keeper's tree and one member for each role."""
    keeper = Person()
    t = good(keeper.ask("create", title="Marsh", handle="Ann"))["id"]
    members = []
    for role in roles:
        token = good(keeper.ask("invite", tree=t, role=role))["token"]
        members.append(Person())
        good(members[-1].ask("join", tree=t, token=token, handle=role.title()))
    return (t, keeper, *members)


# ── who may open a tree ────────────────────────────────────────────────────────────────────────────
def test_a_stranger_and_a_tree_that_never_was_get_the_same_answer():
    t, keeper = tree_with()
    stranger = Person()
    there, never = stranger.ask("open", tree=t), stranger.ask("open", tree="kin_" + "0" * 24)
    assert there == never and there[0] == 404 and there[1]["code"] == "NO_TREE"
    for act in ("log", "write", "propose", "review", "invite", "role", "remove", "rename", "leave", "delete", "uninvite"):
        args = {"ops": FAMILY, "bundle": bundle(people=[person("x")]), "how": "discard", "role": "reader", "title": "Marsh"}
        assert stranger.ask(act, tree=t, **args) == there, act
    assert good(stranger.ask("mine"))["trees"] == [] and len(good(keeper.ask("mine"))["trees"]) == 1
    for odd in ("../mesh", "kin_" + "0" * 24 + "/..", None, 7, {"a": 1}, ""):
        assert stranger.ask("open", tree=odd) == there


def test_a_request_needs_the_signature_of_its_own_bytes():
    t, keeper = tree_with()
    e = keeper.envelope("open", tree=t)
    assert post(e, read=True)[0] == 200
    for broken in ({**e, "msg": e["msg"] + " "}, {**e, "sig": e["sig"][:-4] + "AAAA"},
                   {**e, "public_key": Person().k["public_key"]}, {**e, "sig": None}, {}, None, [], "x"):
        assert post(broken, read=True)[1]["code"] == "SIGNATURE_REQUIRED", broken
    # a signature made for another purpose does not open a tree
    other = {**e, "sig": signing.sign_bytes(e["msg"].encode(), keeper.k["private_key"])}
    assert post(other, read=True)[0] == 401


def test_an_old_request_is_refused_and_a_write_is_taken_once():
    t, keeper = tree_with()
    for at in (int(time.time()) - kin.TTL_S - 5, int(time.time()) + 500):
        status, body = post(keeper.envelope("open", tree=t, at=at), read=True)
        assert status == 401 and body["code"] == "STALE" and abs(body["now"] - time.time()) < 5
    e = keeper.envelope("write", tree=t, ops=FAMILY)
    assert post(e)[0] == 200 and post(e)[1]["code"] == "ALREADY_DONE"
    # the same request to start a tree makes one tree
    c = keeper.envelope("create", title="Once", handle="Ann")
    assert good(post(c))["id"] == good(post(c))["id"] and len(good(keeper.ask("mine"))["trees"]) == 2


def test_a_write_is_not_taken_at_the_read_door():
    t, keeper = tree_with()
    assert post(keeper.envelope("write", tree=t, ops=FAMILY), read=True)[0] == 400
    assert post(keeper.envelope("open", tree=t))[0] == 400


def test_an_invitation_works_once_and_is_not_kept():
    t, keeper = tree_with()
    made = good(keeper.ask("invite", tree=t, role="helper", days=1))
    kept = (kin._dir() / (t + ".json")).read_text()
    assert made["token"] not in kept
    first, second = Person(), Person()
    assert good(first.ask("join", tree=t, token=made["token"], handle="Bo"))["role"] == "helper"
    spent = second.ask("join", tree=t, token=made["token"], handle="Cy")
    assert spent[1]["code"] == "NO_INVITE"
    # a wrong token, and a tree that never was, say no more than a spent one
    assert second.ask("join", tree=t, token="x", handle="Cy") == spent
    assert second.ask("join", tree="kin_" + "0" * 24, token=made["token"], handle="Cy") == spent
    late, cancelled = (good(keeper.ask("invite", tree=t, role="reader"))["token"] for _ in range(2))
    good(keeper.ask("uninvite", tree=t, id=good(keeper.ask("open", tree=t))["invites"][-1]["id"]))
    assert second.ask("join", tree=t, token=cancelled, handle="Cy") == spent
    raw = json.loads((kin._dir() / (t + ".json")).read_text())
    raw["invites"][0]["until"] = int(time.time()) - 1
    (kin._dir() / (t + ".json")).write_text(json.dumps(raw))
    assert second.ask("join", tree=t, token=late, handle="Cy") == spent


def test_each_role_does_only_its_own_part():
    t, keeper, helper, reader = tree_with("helper", "reader")
    good(keeper.ask("write", tree=t, ops=FAMILY))
    b = bundle(people=[person("ruth")])
    for who in (helper, reader):
        for act, args in (("write", {"ops": FAMILY}), ("review", {"id": "b1", "how": "approve"}), ("invite", {"role": "keeper"}),
                          ("rename", {"title": "Mine"}), ("delete", {"title": "Marsh"}), ("role", {"key": who.k["id"], "role": "keeper"})):
            assert who.ask(act, tree=t, **args)[1]["code"] == "NOT_YOURS_TO_DO", act
    good(helper.ask("propose", tree=t, bundle=b))
    assert reader.ask("propose", tree=t, bundle=bundle("b2", people=[person("eve")]))[0] == 403
    assert good(helper.ask("open", tree=t))["data"]["inbox"] and not good(reader.ask("open", tree=t))["data"]["inbox"]
    # only a keeper is told anyone's key
    assert all("key" not in m for m in good(helper.ask("open", tree=t))["members"])
    assert "invites" not in good(helper.ask("open", tree=t))


def test_a_tree_always_has_a_keeper_and_a_removed_member_is_out():
    t, keeper, helper = tree_with("helper")
    assert keeper.ask("leave", tree=t)[1]["code"] == "LAST_KEEPER"
    assert keeper.ask("role", tree=t, key=keeper.k["id"], role="reader")[1]["code"] == "LAST_KEEPER"
    assert keeper.ask("remove", tree=t, key=keeper.k["id"])[1]["code"] == "LAST_KEEPER"
    good(keeper.ask("role", tree=t, key=helper.k["id"], role="keeper"))
    good(keeper.ask("leave", tree=t))
    assert keeper.ask("open", tree=t)[0] == 404 and good(keeper.ask("mine"))["trees"] == []
    good(helper.ask("rename", tree=t, title="Marsh line"))
    assert helper.ask("delete", tree=t, title="marsh")[0] == 400
    good(helper.ask("delete", tree=t, title="Marsh line"))
    assert helper.ask("open", tree=t)[0] == 404 and not list(kin._dir().glob("kin_*.json"))


# ── the living ─────────────────────────────────────────────────────────────────────────────────────
def test_a_living_person_is_kept_without_a_name_on_every_way_in():
    t, keeper, helper = tree_with("helper")
    year = time.gmtime().tm_year
    people = [{"id": "l1", "n": "Zebulon Secret", "by": year - 40, "d": "Zebulon", "facts": ["Zebulon"], "recs": ["r1"]},
              {"id": "l2", "n": "Zebulon Unknown"}, {"id": "l3", "n": "Zebulon Flagged", "by": 1800, "living": True},
              {"id": "l4", "n": "Zebulon Edge", "by": year - 110}]
    good(keeper.ask("write", tree=t, ops=[["people", p["id"], p] for p in people]))
    good(helper.ask("propose", tree=t, bundle=bundle(people=[{**people[0], "id": "l5"}])))
    b = bundle("b9", people=[{**people[0], "id": "l6"}])
    good(keeper.ask("write", tree=t, ops=[["inbox", "b9", b]]))
    data = good(keeper.ask("open", tree=t))["data"]
    assert all(data["people"][p["id"]] == {"id": p["id"], "n": "", "living": True} for p in people)
    assert "Zebulon" not in (kin._dir() / (t + ".json")).read_text()
    # known to have died, or born longer ago than anyone lives
    good(keeper.ask("write", tree=t, ops=[["people", "l1", {**people[0], "died": True}], ["people", "o", {"id": "o", "n": "Old", "by": year - 111}]]))
    after = good(keeper.ask("open", tree=t))["data"]["people"]
    assert after["l1"]["n"] == "Zebulon Secret" and after["o"]["n"] == "Old"


# ── what may stand ─────────────────────────────────────────────────────────────────────────────────
def test_no_link_is_approved_without_its_proof():
    t, keeper, helper = tree_with("helper")
    good(keeper.ask("write", tree=t, ops=FAMILY))
    for wrong in (link("john", "sam", says="son"), link("john", "sam", match=["Place"]), link("john", "sam", recs=[]),
                  link("john", "sam", recs=["gone"]), link("sam", "john")):
        status, body = keeper.ask("write", tree=t, ops=[["links", wrong["id"], wrong]])
        assert status == 422 and body["code"] == "NOT_PROVEN" and body["missing"], wrong
    status, body = keeper.ask("write", tree=t, ops=[["records", "r1", record(kind="Index entry")], ["links", "john-sam", link("john", "sam")]])
    assert status == 422 and "index entry" in body["error"]
    # a refused write changes nothing
    assert good(keeper.ask("open", tree=t))["data"]["records"]["r1"]["type"] == "Census"
    good(helper.ask("propose", tree=t, bundle=bundle(people=[person("ruth")], links=[link("sam", "ruth", says="mother")])))
    assert keeper.ask("review", tree=t, id="b1", how="approve")[1]["code"] == "NOT_PROVEN"
    good(keeper.ask("review", tree=t, id="b1", how="leads"))
    data = good(keeper.ask("open", tree=t))["data"]
    assert data["links"]["sam-ruth"]["ok"] is False and not data["inbox"]


def test_who_added_and_who_approved_is_said_by_the_server():
    t, keeper, helper = tree_with("helper")
    good(keeper.ask("write", tree=t, ops=FAMILY))
    b = bundle(people=[person("ruth", by=1800)], records=[record("r2", by="Someone Else")],
               links=[link("sam", "ruth", recs=["r2"], by="Someone Else", okby="Someone Else")])
    sent = good(helper.ask("propose", tree=t, bundle=b))["docs"][0][2]
    assert sent["who"] == "Helper" and sent["links"]["sam-ruth"]["ok"] is False
    good(keeper.ask("review", tree=t, id="b1", how="approve"))
    data = good(keeper.ask("open", tree=t))["data"]
    kept = data["links"]["sam-ruth"]
    assert kept["ok"] and kept["by"] == "Helper" and kept["okby"] == "Ann" and data["records"]["r2"]["by"] == "Helper"
    assert "john" not in json.dumps(good(helper.ask("log", tree=t)))       # an id can be a name
    did = [(x["who"], x["did"]) for x in good(helper.ask("log", tree=t))["log"]]
    assert ("Ann", "approved an addition from Helper (1 person, 1 record, 1 link)") in did


def test_an_addition_cannot_write_over_what_is_there():
    t, keeper, helper = tree_with("helper")
    good(keeper.ask("write", tree=t, ops=FAMILY))
    b = bundle(people=[person("sam", d="Changed"), person("ruth", by=1800)], records=[record("r1", says="Changed")],
               links=[link("john", "sam", says="Changed, and long enough to pass"), link("sam", "ruth")])
    sent = good(helper.ask("propose", tree=t, bundle=b))["docs"][0][2]
    assert list(sent["people"]) == ["ruth"] and not sent["records"] and list(sent["links"]) == ["sam-ruth"]
    good(keeper.ask("review", tree=t, id="b1", how="approve"))
    assert "Changed" not in (kin._dir() / (t + ".json")).read_text()
    assert helper.ask("propose", tree=t, bundle=bundle("b2", people=[person("sam")]))[1]["code"] == "ALREADY_DONE"


def test_no_link_is_left_pointing_at_no_one():
    t, keeper, helper = tree_with("helper")
    good(keeper.ask("write", tree=t, ops=FAMILY))
    assert keeper.ask("write", tree=t, ops=[["people", "sam", None]])[1]["code"] == "LINK_LEFT"
    good(keeper.ask("write", tree=t, ops=[["people", "sam", None], ["links", "john-sam", None]]))
    assert helper.ask("propose", tree=t, bundle=bundle(links=[link("john", "sam")]))[0] == 400


def test_what_is_not_a_tree_document_is_refused():
    t, keeper = tree_with()
    for op in (["people", "__proto__", person("__proto__")], ["people", "a/b", person("a/b")], ["people", "x", person("y")],
               ["members", "x", person("x")], ["people", "x", "text"], ["people", "x"], "op",
               ["people", "x", person("x", by="1880")], ["people", "x", person("x", by=20000)], ["people", "x", person("x", facts=[1])],
               ["records", "r", record("r", u="javascript:alert(1)")], ["records", "r", record("r", kind="Rumour")],
               ["records", "r", record("r", says="x" * 20001)], ["people", "x", person("x", d="\ud800")], ["links", "x", {**link("x", "x"), "id": "x"}],
               ["links", "x", {**link("a", "b"), "id": "x", "match": ["Hair"]}]):
        assert keeper.ask("write", tree=t, ops=[op])[0] == 400, op
    assert keeper.ask("write", tree=t, ops=[])[0] == 400
    assert keeper.ask("nothing")[0] == 400


def test_opening_again_says_nothing_changed():
    t, keeper = tree_with()
    v = good(keeper.ask("write", tree=t, ops=FAMILY))["v"]
    assert good(keeper.ask("open", tree=t, since=v)) == {"ok": True, "v": v, "same": True}
    assert "data" in good(keeper.ask("open", tree=t, since=v - 1))


def test_the_server_can_be_told_to_keep_no_trees(monkeypatch):
    monkeypatch.setenv("CONCORDANCE_KIN", "0")
    status, body = Person().ask("create", title="T", handle="A")
    assert status == 503 and body["code"] == "KIN_OFF"
    monkeypatch.delenv("CONCORDANCE_KIN")
    t, keeper = tree_with()
    monkeypatch.setenv("CONCORDANCE_KIN_MAX_TREES", "1")
    good(keeper.ask("write", tree=t, ops=FAMILY))
    assert Person().ask("create", title="T", handle="A")[1]["code"] == "FULL"


def test_a_tree_never_leaves_with_the_library_or_the_code():
    """Synced nodes take an allow list of files from data/, and git takes none of data/kin/."""
    from concordance import replicate
    assert not any("kin" in a or a.startswith("obit") for a in replicate.ALLOW)
    assert "data/kin/" in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()


# ── the rules, in both places ──────────────────────────────────────────────────────────────────────
def _cases():
    people = {"old": person("old", by=1800, dy=1850), "mid": person("mid", by=1830), "new": person("new", by=1860),
              "late": person("late", by=1852), "near": person("near", by=1805), "live": {"id": "live", "n": "", "living": True},
              "p1": person("p1"), "p2": person("p2"), "p3": person("p3")}
    records = {"r1": record(), "r2": record("r2", "Index entry"), "r3": record("r3", "First-hand knowledge"),
               "r4": record("r4", "Someone else’s tree"), "r5": record("r5", "Obituary or newspaper")}
    base = {x["id"]: x for x in (link("mid", "old"), link("new", "mid"), link("p1", "p2"), link("p1", "p3"))}
    out = []
    for a, b in (("mid", "old"), ("old", "new"), ("late", "old"), ("near", "old"), ("live", "new"), ("p1", "old"), ("p2", "p1"),
                 ("new", "gone"), ("new", "new"), ("new", "mid")):
        for recs in ([], ["r1"], ["r2"], ["r4", "r2"], ["r3"], ["r1", "r5"], ["r3", "r2"], ["r1", "r1"], ["gone"]):
            for more in ({}, {"says": "short"}, {"basis": "together"}, {"basis": "together", "says": WORDS * 3},
                         {"match": ["Place"]}, {"match": ["Place", "Place"]}):
                out.append(link(a, b, recs=recs, **more))
    return people, records, base, out


@pytest.mark.skipif(not shutil.which("node"), reason="needs node to run the page's copy of the rules")
def test_the_page_and_the_server_hold_the_same_rules(tmp_path):
    people, records, base, cases = _cases()
    names = ["Smith", "Smyth", "Ashcraft", "Pfister", "O’Dell", "Tymczak", "Lee", "", "Baird"]
    folk = [*people.values(), {"by": 1900}, {"by": 2020}, {"by": 1900, "living": True}, {}]
    f = tmp_path / "cases.json"
    f.write_text(json.dumps([people, records, base, cases, names, folk]), encoding="utf-8")
    js = ("const R=require(process.argv[1]),[p,r,b,c,n,f]=JSON.parse(require('fs').readFileSync(process.argv[2]));"
          "console.log(JSON.stringify([c.map(l=>R.check(l,p,r,b)),n.map(R.soundex),f.map(x=>R.isLiving(x,2026)),R.types,R.match]))")
    done = subprocess.run(["node", "-e", js, str(ROOT / "site" / "family-rules.js"), str(f)], capture_output=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    theirs = json.loads(done.stdout)
    for case, page in zip(cases, theirs[0], strict=True):
        assert kin_rules.check(case, people, records, base) == page, case
    assert theirs[1] == [kin_rules.soundex(n) for n in names]
    assert theirs[2] == [kin_rules.is_living(p, 2026) for p in folk]
    assert theirs[3:] == [list(kin_rules.TYPES), list(kin_rules.MATCH)]
    assert any(not m for m in theirs[0]) and len({s for m in theirs[0] for s in m}) == 13      # every rule is in the cases


# ── the obituary index ─────────────────────────────────────────────────────────────────────────────
def _find(**query):
    return api.dispatch("GET", "/kin/obituaries", query, None, EngineConfig())


def test_the_obituary_index_says_when_it_is_not_there():
    status, body = _find(last="Smith")
    assert status == 200 and body["available"] is False and body["rows"] == []


def test_the_obituary_index_is_built_and_searched(tmp_path):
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


if __name__ == "__main__":
    sys.exit(int(pytest.main([__file__, "-q"])))
