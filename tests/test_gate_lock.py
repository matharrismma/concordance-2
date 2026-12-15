"""The gate's lock asks whether its holder lives, and on Windows that question must never be a signal.

tools/check.py once asked with os.kill(pid, 0). On POSIX that is a probe; on Windows signal 0 IS
CTRL_C_EVENT, so CPython called GenerateConsoleCtrlEvent on the holder: it raised (a live holder read
as dead, its lock reclaimed beside it, the gate no longer alone) or it delivered a Ctrl+C to the
holder's console group. The probe is now the harness's `_pid_alive`, shared by both lock-takers.

Pure: no corpus, no network, no real lock. os.kill is replaced by a guard for every test here, so if
the old probe came back nothing would be signalled: the test fails instead.
"""
import os
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import check  # noqa: E402


@pytest.fixture(autouse=True)
def no_signal(monkeypatch):
    """os.kill may be a POSIX null-signal probe and nothing else; on Windows it may not be called."""
    real = os.kill

    def guard(pid, sig):
        if os.name == "nt" or sig != 0:
            raise AssertionError(f"the liveness probe sent signal {sig} to pid {pid}")
        return real(pid, sig)

    monkeypatch.setattr(os, "kill", guard)


@pytest.fixture
def lock(tmp_path, monkeypatch):
    path = tmp_path / ".gate.lock"
    monkeypatch.setattr(check, "_LOCK", str(path))
    return path


@pytest.fixture
def exited():
    """A child that has exited. The Popen stays referenced: on Windows its open handle pins the pid,
    so no unrelated live process can be handed that number while the test asks about it."""
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    child.wait()
    yield child


def test_the_probe_sees_this_process_alive():
    assert check._pid_alive(os.getpid())


def test_the_probe_sees_an_exited_child_dead(exited):
    assert not check._pid_alive(exited.pid)


def test_no_pid_is_never_alive():
    assert not check._pid_alive(0)
    assert not check._pid_alive(-1)         # on POSIX, os.kill(-1, 0) asks about every process


def test_a_live_holder_keeps_the_floor(lock):
    lock.write_text(f"{os.getpid()} holder\n", encoding="utf-8")
    assert check._take_the_floor() is False
    assert lock.read_text(encoding="utf-8") == f"{os.getpid()} holder\n"


def test_a_dead_holder_is_reclaimed_and_released(lock, exited):
    lock.write_text(f"{exited.pid} check.py\n", encoding="utf-8")
    assert check._take_the_floor() is True
    assert lock.read_text(encoding="utf-8").split()[0] == str(os.getpid())
    check._yield_the_floor()
    assert not lock.exists()
