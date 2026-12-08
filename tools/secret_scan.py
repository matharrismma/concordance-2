#!/usr/bin/env python3
"""THE SECRET SCAN — read every line a push would publish, before it is published.

    python tools/secret_scan.py                 # the commits on this branch that no remote has yet
    python tools/secret_scan.py --staged        # what is staged now
    python tools/secret_scan.py --range A..B    # the commits in a range
    git diff | python tools/secret_scan.py -    # a diff on stdin
    tools/hooks/pre-push                        # as git's pre-push hook: the refs being pushed, and where

WHY. A push to a public repository cannot be taken back: it is cloned, cached and indexed within the
hour, and a key published once has to be treated as known to everyone. A signing keypair was found
published in the Lighthouse archive, and until this tool the scan before each push was done by hand,
from a script outside any repository. This makes it the repository's own, and the hook makes it run.

WHAT IT READS. Every line each commit ADDS, commit by commit, not only the final diff: a key added in
one commit and removed in the next is still in the history that is pushed. Removed lines and context
are not read. A binary file is not read and is named.

WHAT IT LOOKS FOR. Two kinds of thing, kept apart on purpose:

  shapes    the forms a secret takes anywhere: a private key block, a cloud or code-host token, an
            API key, a JSON web token, a long key or seed under a field that names it private, a
            secret-named field given a long literal, an e-mail address, an IP address. These are in
            this file, because none of them names anyone.
  terms     the words that are private to this project: its people, its box, its paths. These are
            NOT in this file, which is public: a list of them published here would publish the very
            things it guards. They live in a file outside every repository, one term or regular
            expression per line (NH_SCAN_TERMS, else ~/.config/narrowhighway/scan_terms.txt).

THREE STATES, NEVER TWO. Exit 0: every line read, nothing found. Exit 1: something found, named by
file, line and kind, with the match itself masked (a scan that prints the secret into a terminal log
has published it there). Exit 2: it could not read what would be pushed. With no terms file it still
scans for shapes, says so, and that is not a clean bill for the terms.

A LINE THAT MUST CARRY A SHAPE (a documentation address, a test's fake key) says so on the line:
`secret-scan: allow`. That is reviewed with the line, in the diff, where a reader sees it.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

ALLOW_MARK = "secret-scan: allow"
ZEROS = "0" * 40

# (kind, pattern). Each pattern is written so that this file does not match itself.
SHAPES: List[Tuple[str, "re.Pattern[str]"]] = [
    ("private key block", re.compile(r"-----BEGIN ((RSA|EC|DSA|OPENSSH|ENCRYPTED|PGP) )?PRIVATE KEY( BLOCK)?-----")),
    ("AWS access key", re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{40,})\b")),
    ("API key (sk-)", re.compile(r"\bsk-(ant-|proj-)?[A-Za-z0-9_\-]{20,}")),
    ("Slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9\-]{10,}")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("Stripe live key", re.compile(r"\b(sk|rk)_live_[0-9A-Za-z]{16,}")),
    ("JSON web token", re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}")),
    ("private key or seed", re.compile(
        r"""(?i)["']?\b(private|secret|signing)[_\- ]?(key|seed)["']?\s*[:=]\s*["']?([0-9a-f]{32,}|[A-Za-z0-9+/]{40,}={0,2})""")),
    ("secret-named field with a literal", re.compile(
        r"""(?i)\b(api[_\-]?key|secret|token|password|passwd|bearer|auth[_\-]?key|access[_\-]?key)["']?\s*[:=]\s*["']([^"'\s]{16,})["']""")),
    ("e-mail address", re.compile(r"(?<!\\)\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}\b")),
    ("IP address", re.compile(r"(?<![\d.])(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})(?![\d.])")),
]

# A literal that is plainly not a secret: a placeholder, a variable, an environment read.
_PLACEHOLDER = re.compile(r"(?i)(x{6,}|\*{3,}|<[^>]*>|\$\{|\{\{|example|redacted|placeholder|changeme|dummy|your[_\-]|"
                          r"os\.environ|getenv|\.\.\.|(?<![a-z])(test|fake|sample|mock)(?![a-z]))")
# Addresses that name no one: documentation and reserved domains, and the commit trailers' own.
_SAFE_MAIL = re.compile(r"(?i)@(example\.(com|org|net)|[a-z0-9\-]+\.(example|invalid|test|localhost)|localhost|"
                        r"users\.noreply\.github\.com)$|^noreply@anthropic\.com$")


def _ip_is_private_to_us(m: "re.Match[str]") -> bool:
    """Every IPv4 address but loopback, the unspecified and broadcast ones, the documentation nets
    (192.0.2/24, 198.51.100/24, 203.0.113/24) and the private ranges: those name no machine of ours."""
    try:
        a, b, c, d = (int(x) for x in m.groups())
    except ValueError:
        return False
    if max(a, b, c, d) > 255:
        return False                              # not an address (a version, a date)
    if a in (0, 10, 127) or (a, b, c, d) == (255, 255, 255, 255):
        return False
    if (a, b, c) in ((192, 0, 2), (198, 51, 100), (203, 0, 113)):
        return False
    if (a == 172 and 16 <= b <= 31) or (a == 192 and b == 168) or (a == 169 and b == 254):
        return False
    return True


def _keep(kind: str, m: "re.Match[str]") -> bool:
    text = m.group(0)
    if kind == "IP address":
        return _ip_is_private_to_us(m)
    if kind == "e-mail address":
        return not _SAFE_MAIL.search(text)
    if kind in ("secret-named field with a literal", "private key or seed"):
        return not _PLACEHOLDER.search(text)
    return True


def _mask(text: str) -> str:
    return text[:4] + "…" + text[-2:] if len(text) > 8 else "…"


def terms_path() -> Path:
    return Path(os.environ.get("NH_SCAN_TERMS") or Path.home() / ".config" / "narrowhighway" / "scan_terms.txt")


def load_terms(path: Optional[Path] = None) -> Optional[List["re.Pattern[str]"]]:
    """The private terms, or None when there is no file to read them from."""
    p = path or terms_path()
    if not p.is_file():
        return None
    out = []
    for raw in p.read_text(encoding="utf-8").splitlines():
        t = raw.strip()
        if not t or t.startswith("#"):
            continue
        try:
            out.append(re.compile(t, re.I))
        except re.error:
            out.append(re.compile(re.escape(t), re.I))
    return out


def parse(patch: str) -> Tuple[List[Tuple[str, str, int, str]], List[str]]:
    """(added, binary): (commit, path, line number, text) for every line the patch adds, and the binary
    files it names. A patch from `git log -p` is a run of commits, each marked by a `commit:<sha>` line of
    our own format."""
    added: List[Tuple[str, str, int, str]] = []
    binary: List[str] = []
    commit, path, line = "", "", 0
    for ln in patch.splitlines():
        if ln.startswith("commit:"):
            commit = ln[7:].strip()
        elif ln.startswith("diff --git "):
            path, line = "", 0
        elif ln.startswith("+++ "):
            target = ln[4:].strip()
            path = "" if target == "/dev/null" else (target[2:] if target.startswith("b/") else target)
        elif ln.startswith("Binary files ") and " differ" in ln:
            binary.append(ln)
        elif ln.startswith("@@"):
            m = re.search(r"\+(\d+)", ln)
            line = int(m.group(1)) if m else 0
        elif ln.startswith("+") and not ln.startswith("+++"):
            added.append((commit, path, line, ln[1:]))
            line += 1
        elif ln.startswith(" "):
            line += 1
    return added, binary


def scan(added: List[Tuple[str, str, int, str]], terms: Optional[List["re.Pattern[str]"]]) -> List[dict]:
    hits = []
    for commit, path, line, text in added:
        if ALLOW_MARK in text:
            continue
        for kind, pat in SHAPES:
            for m in pat.finditer(text):
                if _keep(kind, m):
                    hits.append({"commit": commit, "path": path, "line": line, "kind": kind,
                                 "match": _mask(m.group(0))})
        for t in terms or []:
            m = t.search(text)
            if m:
                hits.append({"commit": commit, "path": path, "line": line, "kind": "private term",
                             "match": _mask(m.group(0))})
    return hits


def _git(*args: str) -> str:
    r = subprocess.run(["git", *args], capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.decode('utf-8', 'replace').strip()[:200]}")
    return r.stdout.decode("utf-8", "replace")


def _log_patch(*rev: str) -> str:
    """Every commit's own patch: what each commit adds is what the history publishes."""
    return _git("log", "-p", "--no-merges", "--no-color", "--no-ext-diff", "--unified=0", "--format=commit:%H", *rev)


def patch_for_push(lines: Iterable[str], remote: Optional[str] = None) -> str:
    """git's pre-push stdin: `<local ref> <local sha> <remote ref> <remote sha>` per ref being pushed.

    WHAT THE DESTINATION ALREADY HOLDS, AND ONLY THAT. A commit is left unread only when the remote being
    pushed TO already has it (its remote-tracking refs, `--remotes=<name>`). Excluding what ANY remote holds
    let history that sat only on a private remote be pushed to a public one unread (the review of
    2026-12-08). git hands the hook the destination as its first argument: a configured remote's name, or a
    bare URL. A destination with no remote-tracking refs to read (a URL) is read conservatively: an update
    leaves out only the commit it replaces, and a new branch is read whole."""
    named = bool(remote) and remote in _git("remote").split()
    held = [f"--remotes={remote}"] if named else []
    parts = []
    for raw in lines:
        f = raw.split()
        if len(f) != 4:
            continue
        local_sha, remote_sha = f[1], f[3]
        if local_sha == ZEROS:
            continue                                   # a delete publishes nothing
        if remote_sha == ZEROS:
            # a new branch: what the destination does not hold yet
            parts.append(_log_patch(local_sha, *(["--not", *held] if held else [])))
        else:
            # An update, fast-forward or forced: what it adds that neither the commit it replaces nor the
            # destination already holds. `remote..local` alone read the whole catch-up of a branch rebased
            # onto master, history published long ago, and stopped the push on that history's own findings.
            parts.append(_log_patch(local_sha, "--not", remote_sha, *held))
    return "\n".join(parts)


def main(argv: Optional[List[str]] = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("diff", nargs="?", help="'-' to read a diff on stdin")
    ap.add_argument("--staged", action="store_true", help="scan what is staged")
    ap.add_argument("--range", help="scan the commits in this range (A..B)")
    ap.add_argument("--pre-push", action="store_true", help="read git's pre-push lines on stdin")
    ap.add_argument("--remote", help="with --pre-push: the destination git names (a remote's name, or a URL)")
    ap.add_argument("--terms", help="the private terms file (default: NH_SCAN_TERMS or ~/.config/narrowhighway/scan_terms.txt)")
    args = ap.parse_args(argv)

    try:
        if args.diff == "-":
            patch, what = sys.stdin.buffer.read().decode("utf-8", "replace"), "the diff on stdin"
        elif args.staged:
            patch, what = _git("diff", "--cached", "--no-color", "--no-ext-diff", "--unified=0"), "what is staged"
        elif args.range:
            patch, what = _log_patch(args.range), f"the commits in {args.range}"
        elif args.pre_push:
            patch, what = patch_for_push(sys.stdin.read().splitlines(), args.remote), "the commits being pushed"
        else:
            patch, what = _log_patch("HEAD", "--not", "--remotes"), "the commits no remote has yet"
    except Exception as e:  # noqa: BLE001
        print(f"SECRET SCAN: could not read what would be published: {e}")
        return 2

    terms = load_terms(Path(args.terms) if args.terms else None)
    added, binary = parse(patch)
    hits = scan(added, terms)
    commits = len({c for c, *_ in added if c})
    print(f"SECRET SCAN — {what}: {len(added)} added line(s)" + (f" in {commits} commit(s)" if commits else ""))
    for b in binary:
        print(f"  not read (binary): {b[:160]}")
    if terms is None:
        print(f"  no private terms file at {terms_path()}: shapes were scanned, the project's own terms were not")
    for h in hits:
        where = f"{h['path']}:{h['line']}" + (f" ({h['commit'][:9]})" if h["commit"] else "")
        print(f"  HIT  {where}  {h['kind']}: {h['match']}")
    if hits:
        stopped = "The push is stopped: nothing was sent. " if args.pre_push else ""
        print(f"  {len(hits)} hit(s). {stopped}Remove each before it is pushed, or, for a line that must carry "
              f"it, add `{ALLOW_MARK}` to that line.")
        return 1
    print("  nothing found" + ("" if terms is not None else " (shapes only)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
