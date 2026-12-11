#!/usr/bin/env python3
"""The checker this engine pins (concordance-core, pyproject.toml), and the one the box has.

tools/deploy.sh sends files and installs nothing, so a deploy whose pin moved needs the new checker there first.

    python tools/core_ship.py           # what is pinned and what is installed; exit 1 where they differ. Changes nothing
    python tools/core_ship.py --ship    # install the pinned one in the box's own environment, then say what is there

Shipping restarts nothing: the running engine keeps the checker it loaded until deploy.sh restarts it. To go back, check
out the pyproject.toml of before and ship again.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_deploy import DEST, HOST, KEY, ROOT  # noqa: E402 - the box is named in one place for the python tools

PYTHON = f"{DEST}/.venv/bin/python"
# pip writes down the address a package was installed from; nothing is printed where there is no such package
INSTALLED = ("import importlib.metadata as m, json; d = [x for x in m.distributions() if x.metadata['Name'] == 'concordance-core']; "
             "print(json.loads(d[0].read_text('direct_url.json') or '{}').get('url', 'no address') if d else '')")


def pinned(pyproject: Optional[Path] = None) -> str:
    """The address pyproject.toml pins, down to the commit."""
    (url,) = re.findall(r'"concordance-core @ (https://github\.com/\S+/archive/[0-9a-f]{40}\.tar\.gz)"',
                        (pyproject or ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return url


def on_the_box(*command: str) -> str:
    quoted = " ".join("'" + c.replace("'", "'\\''") + "'" for c in command)
    return subprocess.run(["ssh", "-i", KEY, "-o", "ConnectTimeout=10", HOST, quoted], check=True, capture_output=True,
                          text=True, encoding="utf-8").stdout.strip()


def main(argv: Optional[list] = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv not in ([], ["--ship"]):
        print(__doc__)
        return 2
    want, have = pinned(), on_the_box(PYTHON, "-c", INSTALLED)
    if argv and have != want:
        print(f"before: {have or 'none installed'}")
        on_the_box(PYTHON, "-m", "pip", "install", "--quiet", "--no-deps", "--force-reinstall", f"concordance-core @ {want}")
        have = on_the_box(PYTHON, "-c", INSTALLED)
    print(f"pinned: {want}\non the box: {have or 'none installed'}")
    return 0 if have == want else 1


if __name__ == "__main__":
    raise SystemExit(main())
