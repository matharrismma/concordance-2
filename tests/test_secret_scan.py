"""The secret scan has teeth: every shape it names is caught, nothing that names no one is, and what it
prints never repeats the secret (plan item B6, 2026-12-07).

Every fake secret here is built at run time from pieces, so this file itself carries none: the scan of
the commit that adds it must come back clean, and the last test checks exactly that.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("secret_scan", ROOT / "tools" / "secret_scan.py")
S = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S)

HEX64 = "9f" * 32
FAKES = {   # kind: a line carrying one, built so no literal secret sits in this file
    "private key block": "-----BEGIN " + "OPENSSH PRIVATE KEY-----",
    "AWS access key": "aws = '" + "AKIA" + "Q" * 16 + "'",
    "GitHub token": "token: " + "gh" + "p_" + "a1B2" * 9,
    "API key (sk-)": "ANTHROPIC = " + "sk" + "-ant-" + "Zq9" * 10,
    "Slack token": "hook " + "xo" + "xb-" + "12345-abcdefghij",
    "Google API key": "key=" + "AI" + "za" + "S" * 35,
    "Stripe live key": "stripe " + "sk" + "_live_" + "4eC39HqLyjWDarjtT1zdp7dc",
    "JSON web token": "auth " + "ey" + "J" + "hbGciOiJIUzI1NiJ9" + "." + "ey" + "J" + "zdWIiOiIxMjM0NTY3OD" + "." + "SflKxwRJSMeKKF2QT4fwpM",
    "private key or seed": '"private' + '_key": "' + HEX64 + '"',
    "secret-named field with a literal": "api" + '_key = "' + "q7Lm2Vx9Rt4Wz8Np" + '"',
    "e-mail address": "write to " + "jane.doe" + "@" + "realmail" + ".net",
    "IP address": "the box is at " + "93.184." + "216.34",
}


def _patch(*added: str, path: str = "src/x.py") -> str:
    body = "".join(f"+{a}\n" for a in added)
    return (f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n@@ -0,0 +1,{len(added)} @@\n" + body)


def _kinds(patch: str, terms=None):
    added, _ = S.parse(patch)
    return [h["kind"] for h in S.scan(added, terms)]


@pytest.mark.parametrize("kind", sorted(FAKES))
def test_each_shape_is_caught(kind):
    assert kind in _kinds(_patch(FAKES[kind])), kind


@pytest.mark.parametrize("line", [
    'api_key = os.environ["API_KEY"]',
    'password = "<your password here>"',
    'token = "xxxxxxxxxxxxxxxxxxxx"',
    'TOKEN = "helm-discern-test-token"',
    'secret = "REDACTED-REDACTED-REDACTED"',
    "Co-Authored-By: Claude <noreply@anthropic.com>",
    "mail t@example.invalid or a@example.com",
    "dev@users.noreply.github.com",
    'src = "import pytest\\n\\n\\n@pytest.mark.skip(reason=1)\\n"',
    "localhost is 127.0.0.1, the unspecified 0.0.0.0, docs use 192.0.2.10 and 203.0.113.5",
    "private nets 10.1.2.3, 172.16.0.9, 192.168.1.1; version 3.12.16.1.2; not an address 999.1.1.1",
    "a seal hash " + HEX64,
    "commit 4c2c7a0f1e2d3c4b5a69788796a5b4c3d2e1f0a9",
])
def test_what_names_no_one_is_not_caught(line):
    assert _kinds(_patch(line)) == [], line


def test_a_line_that_must_carry_a_shape_says_so_and_is_passed():
    assert _kinds(_patch(FAKES["IP address"] + "  # " + S.ALLOW_MARK)) == []


def test_what_it_prints_never_repeats_the_secret(capsys, monkeypatch):
    secret = FAKES["GitHub token"].split()[-1]
    monkeypatch.setattr(sys, "stdin", type("I", (), {"buffer": type("B", (), {"read": lambda self: _patch(
        FAKES["GitHub token"]).encode()})()})())
    assert S.main(["-", "--terms", os.devnull]) == 1
    out = capsys.readouterr().out
    assert "GitHub token" in out and secret not in out and secret[:12] not in out


def test_only_added_lines_are_read():
    patch = ("diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1,3 +1,2 @@\n"
             f"-{FAKES['AWS access key']}\n {FAKES['Slack token']}\n+clean\n")
    assert _kinds(patch) == []


def test_lines_are_numbered_as_the_file_has_them():
    patch = ("diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -10,0 +11,2 @@\n+clean\n"
             f"+{FAKES['AWS access key']}\n")
    added, _ = S.parse(patch)
    (hit,) = S.scan(added, None)
    assert (hit["path"], hit["line"]) == ("a.py", 12)


def test_the_private_terms_come_from_a_file_outside_the_repo(tmp_path):
    terms = tmp_path / "scan_terms.txt"
    terms.write_text("# a comment\n\nvorpal-thrimble\n\\bsnark\\d+\n[unbalanced\n", encoding="utf-8")
    loaded = S.load_terms(terms)
    assert len(loaded) == 3
    assert _kinds(_patch("the vorpal-thrimble box"), loaded) == ["private term"]
    assert _kinds(_patch("snark42 at the door"), loaded) == ["private term"]
    assert _kinds(_patch("a [unbalanced bracket"), loaded) == ["private term"]     # a bad regex is a literal
    assert S.load_terms(tmp_path / "absent.txt") is None


def test_with_no_terms_file_it_says_the_terms_were_not_scanned(capsys, monkeypatch, tmp_path):
    monkeypatch.setenv("NH_SCAN_TERMS", str(tmp_path / "absent.txt"))
    monkeypatch.setattr(sys, "stdin", type("I", (), {"buffer": type("B", (), {"read": lambda self: _patch(
        "clean").encode()})()})())
    assert S.main(["-"]) == 0
    out = capsys.readouterr().out
    assert "terms were not" in out and "shapes only" in out


def test_this_file_and_the_tool_carry_no_secret_of_their_own():
    lines = []
    for rel in ("tools/secret_scan.py", "tests/test_secret_scan.py", "tools/hooks/pre-push"):
        lines += (ROOT / rel).read_text(encoding="utf-8").splitlines()
    assert _kinds(_patch(*lines)) == []


# ── against a real repository: history, a push, a failure to read ──────────────────────────────

def _git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "repo"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    _git(r, "config", "user.email", "t@example.invalid")
    _git(r, "config", "user.name", "t")
    _git(r, "config", "commit.gpgsign", "false")
    (r / "a.txt").write_text("clean\n", encoding="utf-8")
    _git(r, "add", ".")
    _git(r, "commit", "-q", "-m", "first")
    return r


def _run(repo, *args, stdin=""):
    env = dict(os.environ, NH_SCAN_TERMS=os.devnull, PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, str(ROOT / "tools" / "secret_scan.py"), *args], cwd=repo, input=stdin,
                          capture_output=True, text=True, encoding="utf-8", env=env)


def test_a_key_added_then_removed_is_still_in_the_history_and_is_caught(repo):
    base = _git(repo, "rev-parse", "HEAD")
    (repo / "a.txt").write_text("clean\n" + FAKES["private key or seed"] + "\n", encoding="utf-8")
    _git(repo, "commit", "-qam", "add")
    (repo / "a.txt").write_text("clean\n", encoding="utf-8")
    _git(repo, "commit", "-qam", "remove")
    assert _git(repo, "diff", base, "HEAD") == ""          # the final diff is empty...
    r = _run(repo, "--range", f"{base}..HEAD")
    assert r.returncode == 1 and "private key or seed" in r.stdout    # ...and the history is not


def test_the_hook_scans_a_new_branch_and_lets_a_clean_one_through(repo):
    zeros = "0" * 40
    (repo / "b.txt").write_text(FAKES["AWS access key"] + "\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "key")
    head = _git(repo, "rev-parse", "HEAD")
    r = _run(repo, "--pre-push", stdin=f"refs/heads/main {head} refs/heads/main {zeros}\n")
    assert r.returncode == 1 and "AWS access key" in r.stdout and "push is stopped" in r.stdout
    parent = _git(repo, "rev-parse", "HEAD~1")
    clean = _run(repo, "--pre-push", stdin=f"refs/heads/main {parent} refs/heads/main {zeros}\n")
    assert clean.returncode == 0, clean.stdout
    gone = _run(repo, "--pre-push", stdin=f"(delete) {zeros} refs/heads/old {head}\n")
    assert gone.returncode == 0                             # a delete publishes nothing


def test_a_rebased_branch_is_judged_by_what_it_adds_not_by_the_history_it_catches_up_with(repo):
    """A branch rebased onto main is pushed over its old tip. The commits it catches up with are already on a
    remote, and whatever they carry was published with them: the push adds only the branch's own commits, and
    only those are read. A finding in the branch's own commits still stops it."""
    first = _git(repo, "rev-parse", "HEAD")
    _git(repo, "remote", "add", "origin", str(repo.parent / "origin.git"))
    (repo / "m.txt").write_text(FAKES["AWS access key"] + "\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "published long ago")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")          # main, with its finding, is public
    _git(repo, "switch", "-q", "-c", "feat", first)
    (repo / "f.txt").write_text("clean\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "the branch's own work")
    old = _git(repo, "rev-parse", "HEAD")
    _git(repo, "update-ref", "refs/remotes/origin/feat", old)             # the branch as the remote has it
    _git(repo, "rebase", "-q", "main")
    new = _git(repo, "rev-parse", "HEAD")
    r = _run(repo, "--pre-push", "--remote", "origin", stdin=f"refs/heads/feat {new} refs/heads/feat {old}\n")
    assert r.returncode == 0, r.stdout
    (repo / "f.txt").write_text("clean\n" + FAKES["GitHub token"] + "\n", encoding="utf-8")
    _git(repo, "commit", "-qam", "a finding of its own")
    own = _git(repo, "rev-parse", "HEAD")
    r = _run(repo, "--pre-push", "--remote", "origin", stdin=f"refs/heads/feat {own} refs/heads/feat {old}\n")
    assert r.returncode == 1 and "GitHub token" in r.stdout and "AWS access key" not in r.stdout


def test_what_only_another_remote_holds_is_read_before_it_reaches_this_one(repo):
    """A private remote and a public one (the review of 2026-12-08). History the private remote already
    holds is still unpublished to the public one: a push THERE reads it. Pushed back to the private remote,
    the same history is what that remote already has, and is left unread."""
    zeros = "0" * 40
    _git(repo, "remote", "add", "private", str(repo.parent / "private.git"))
    _git(repo, "remote", "add", "public", str(repo.parent / "public.git"))
    (repo / "p.txt").write_text(FAKES["AWS access key"] + "\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "kept on the private remote")
    head = _git(repo, "rev-parse", "HEAD")
    _git(repo, "update-ref", "refs/remotes/private/main", head)
    to_public = _run(repo, "--pre-push", "--remote", "public", stdin=f"refs/heads/main {head} refs/heads/main {zeros}\n")
    assert to_public.returncode == 1 and "AWS access key" in to_public.stdout, to_public.stdout
    to_private = _run(repo, "--pre-push", "--remote", "private", stdin=f"refs/heads/main {head} refs/heads/main {zeros}\n")
    assert to_private.returncode == 0, to_private.stdout


def test_a_push_to_a_bare_url_is_read_conservatively(repo):
    """git names a destination that is no configured remote by its URL: no remote-tracking refs say what it
    holds, so an update leaves out only the commit it replaces, and the history it catches up with is read."""
    first = _git(repo, "rev-parse", "HEAD")
    _git(repo, "remote", "add", "origin", str(repo.parent / "origin.git"))
    (repo / "m.txt").write_text(FAKES["AWS access key"] + "\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "on origin")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    _git(repo, "switch", "-q", "-c", "feat", first)
    (repo / "f.txt").write_text("clean\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "own")
    old = _git(repo, "rev-parse", "HEAD")
    _git(repo, "rebase", "-q", "main")
    new = _git(repo, "rev-parse", "HEAD")
    url = str(repo.parent / "elsewhere.git")
    r = _run(repo, "--pre-push", "--remote", url, stdin=f"refs/heads/feat {new} refs/heads/feat {old}\n")
    assert r.returncode == 1 and "AWS access key" in r.stdout, r.stdout


def test_what_it_cannot_read_is_not_a_pass(repo):
    r = _run(repo, "--range", "no-such-ref..HEAD")
    assert r.returncode == 2 and "could not read" in r.stdout


def test_the_hook_runs_the_scan_on_the_refs_being_pushed():
    hook = (ROOT / "tools" / "hooks" / "pre-push").read_text(encoding="utf-8")
    assert "tools/secret_scan.py --pre-push" in hook and hook.startswith("#!/bin/sh")
    assert '--remote "$1"' in hook          # the destination git names: only what IT holds is left unread
