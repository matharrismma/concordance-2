"""tools/core_ship.py: the checker pyproject.toml pins is the one the box gets, and a difference is never reported as none.
The box is a stand-in here; the one thing read for real is this environment, by the line the tool runs there."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import core_ship as S  # noqa: E402

OLD = "https://github.com/matharrismma/Concordance-V3/archive/" + "0" * 40 + ".tar.gz"


def _box(monkeypatch, installed, takes=True):
    """A box that has `installed`; `takes`: whether an install there works."""
    state, ran = {"url": installed}, []

    def run(*command):
        ran.append(command)
        if "pip" in command and takes:
            state["url"] = command[-1].split(" @ ")[1]
        return state["url"] if "-c" in command else ""
    monkeypatch.setattr(S, "on_the_box", run)
    return ran


def _installs(ran):
    return [c for c in ran if "pip" in c]


def test_the_pin_is_one_exact_commit(tmp_path):
    assert S.pinned().startswith("https://github.com/matharrismma/Concordance-V3/archive/")
    loose = tmp_path / "pyproject.toml"
    loose.write_text('dependencies = ["concordance-core>=3"]', encoding="utf-8")
    with pytest.raises(ValueError):
        S.pinned(loose)


@pytest.mark.parametrize("installed", [OLD, "", "no address"])
def test_asking_changes_nothing_and_a_difference_is_exit_1(monkeypatch, installed):
    ran = _box(monkeypatch, installed)
    assert S.main([]) == 1 and not _installs(ran)


def test_shipping_installs_the_pin_once_and_proves_it(monkeypatch):
    ran = _box(monkeypatch, OLD)
    assert S.main(["--ship"]) == 0 and len(_installs(ran)) == 1
    assert S.main(["--ship"]) == 0 and len(_installs(ran)) == 1      # it is there: nothing to do
    assert S.main([]) == 0


def test_an_install_that_did_not_take_is_not_called_done(monkeypatch):
    _box(monkeypatch, OLD, takes=False)
    assert S.main(["--ship"]) == 1


def test_an_unknown_argument_reaches_no_box(monkeypatch):
    ran = _box(monkeypatch, OLD)
    assert S.main(["--sihp"]) == 2 and not ran


def test_the_line_run_there_reads_a_real_environment():
    p = subprocess.run([sys.executable, "-c", S.INSTALLED], capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr
    assert p.stdout.strip() in ("", "no address") or "concordance" in p.stdout.lower()
