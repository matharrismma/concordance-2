"""KEEP A CHECK: a quote checked on /checkit.html can be kept in this browser and re-opened there.

It uses the one store, NHKeep in shell.js (localStorage 'nh-kept'), not a second one. A kept thing that is not
a passage carries its own address, which must be one of this site's, and Your keeping opens it there.
"""
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent / "site"


def _read(name: str) -> str:
    return (SITE / name).read_text(encoding="utf-8")


def test_the_one_store_takes_a_thing_with_its_own_address():
    s = _read("shell.js")
    assert "add: function (ref, note, extra)" in s and "get: function (ref)" in s
    assert "/^\\/(?![\\/\\\\])/.test(extra.href)" in s   # only this site's own addresses (not //host or /\\host)


def test_a_checked_quote_can_be_kept_and_reopened():
    c = _read("checkit.html")
    assert "NHKeep.add(id, \"\", {kind:\"check\"" in c
    assert 'href:"/checkit.html?kept="' in c and "NHKeep.get(k)" in c
    assert "nh-kept" not in c and "localStorage" not in c   # no second store


def test_your_keeping_opens_a_kept_check_at_its_own_address():
    p = _read("profile.html")
    assert "What you kept" in p
    assert 'a.href = own ? k.href : "/bible.html?ref="' in p


def test_keep_follows_you_locked_by_your_own_key():
    """Keep is each person's own database (the owner, 2026-12-19). Opening Your keeping joins this browser's list
    with the one kept in the signed profile, and the profile holds it LOCKED (AES-GCM, key from the owner's own
    signature), so a reader who knows the fingerprint sees a locked box, never the passages or quotes."""
    p = _read("profile.html")
    assert "patch = {kept_locked: await lockKept(list)}" in p          # only the locked box is written
    assert '{name:"AES-GCM", iv}' in p and 'crypto.subtle.sign("Ed25519", PRIV, enc.encode(KEEP_SENTENCE))' in p
    assert "b64u(a) !== b64u(b)" in p                                    # refuses a browser whose signatures vary
    assert "syncKept(prof.kept_locked)" in p and "if(PRIV) putKept(rest)" in p
    assert "KEEPKEY=null" in p                                           # signing out forgets the key
