"""tools/daily_report.py — the 7 AM push to the owner's phone.

Everything the report touches goes through a Box, so these tests stand a fake machine in for the server: a healthy box
must read "all well" at low priority; each thing that should wake the owner must say so at high priority; a known gap
that has not changed stays under "Still open" and never raises the priority; and the topic, ntfy's only credential, is
never printed whatever goes wrong. The units are pinned too: one job, its own fuses, the owner's topic file and nothing
of the engine's .env, at 7 AM Eastern.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
from collections import namedtuple
from fnmatch import fnmatch
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "daily_report.py"
SERVICE = ROOT / "deploy" / "nh-daily-report.service"
TIMER = ROOT / "deploy" / "nh-daily-report.timer"

NOW = 1_797_000_000.0
TOPIC = "a-made-up-topic_for-tests"


def _load():
    spec = importlib.util.spec_from_file_location("daily_report", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


dr = _load()
Disk = namedtuple("Disk", "total used free")


class Fake:
    """A healthy server, every part of it editable by a test before it is read."""

    def __init__(self, data: str) -> None:
        self.data = data
        self.units = {}
        for unit, _name, _ports in dr.SERVICES:
            self.units[unit] = {"ActiveState": "active", "NRestarts": "0",
                                "ActiveEnterTimestamp": f"@{int(NOW - 3 * dr.DAY)}"}
        self.units["ollama"] = {"ActiveState": "inactive"}
        for job in dr.JOBS:
            self.units[job.unit + ".timer"] = {"LoadState": "loaded", "ActiveState": "active",
                                               "LastTriggerUSec": f"@{int(NOW - 60)}"}
            self.units[job.unit + ".service"] = {"Result": "success", "ExecMainStatus": "0",
                                                 "ActiveState": "inactive"}
        self.health = {}                                   # port -> (status, seconds); default 200 in 1 ms
        self.files = {
            "/proc/meminfo": "MemTotal:        7932000 kB\nMemAvailable:    4600000 kB\n",
            "/proc/uptime": "16070400.00 900000.00\n",
        }
        for name, host in (("watch.json", "https://narrowhighway.com"), ("watch_core.json", "https://api.narrowhighway.com"),
                           ("watch_org.json", "https://narrowhighway.org")):
            self.watch(name, host)
        self.put("decomposer.json", {"at": NOW - 2 * dr.HOUR, "health": {"units": 400, "measured": 166, "fits": 166},
                                     "proposal_status": {"ready for the owner's yes": 0}})
        self.put("benchmarks.json", {"regressed": False})
        self.present = {dr.STORAGEBOX_ENV}
        self.mtimes = {"/home/nh/backups/nh-2.0-data-20261212-030001.tar.gz": NOW - 4 * dr.HOUR}
        self.space = Disk(80e9, 44e9, 36e9)

    def watch(self, name, host, at=None, checks=None, crashed=None):
        checks = checks if checks is not None else [{"check": "health", "state": "HOLDS"}]
        counts = {s: sum(1 for c in checks if c["state"] == s) for s in ("HOLDS", "BROKEN", "CANNOT_CHECK")}
        self.put(name, {"host": host, "at": NOW - 30 * dr.MIN if at is None else at, "counts": counts,
                        "crashed": crashed or [], "checks": checks})

    def put(self, name, obj):
        self.files[os.path.join(self.data, name)] = obj if isinstance(obj, str) else json.dumps(obj)

    # the Box interface
    def run(self, cmd):
        assert cmd[:3] == ["systemctl", "show", "--timestamp=unix"], cmd
        unit, props = cmd[3], cmd[5::2]
        u = self.units.get(unit, {})
        return "".join(f"{p}={u.get(p, '')}\n" for p in props)

    def get(self, url, timeout):
        port = int(re.search(r":(\d+)/", url).group(1))
        return self.health.get(port, (200, 0.001))

    def exists(self, path):
        return path in self.present or path in self.files

    def read(self, path):
        if path not in self.files:
            raise OSError(path)
        return self.files[path]

    def disk(self, path):
        return self.space

    def glob(self, pattern):
        return [p for p in list(self.files) + list(self.mtimes) if fnmatch(p, pattern)]

    def mtime(self, path):
        return self.mtimes[path]

    def box(self):
        return dr.Box(self.run, self.get, self.exists, self.read, self.disk, self.glob, self.mtime)


@pytest.fixture
def fake(tmp_path):
    return Fake(str(tmp_path))


def report(fake, previous=None):
    return dr.compose(dr.measure(fake.box(), fake.data, NOW), previous)


# ------------------------------------------------------------------------------------------ reading the box

def test_a_healthy_box_reads_all_well_at_low_priority(fake):
    rep = report(fake)
    assert rep.needs == []
    assert rep.title == "Narrow Highway: all well"
    assert rep.priority == "low"
    assert "Needs you" not in rep.body and "Still open" not in rep.body
    assert ".com ok" in rep.body and "api ok" in rep.body and ".org ok" in rep.body
    assert "166 of 166 measured parts fit, of 400; 0 proposals wait for your yes" in rep.body
    assert "memory 4.4 GB free of 7.6" in rep.body and "disk 36 GB free" in rep.body


def _failed_job(f):
    f.units["nh-assay.service"].update(Result="exit-code", ExecMainStatus="1")


def _stale_watch(f):
    f.watch("watch.json", "https://narrowhighway.com", at=NOW - 3 * dr.HOUR)


def _broken_check(f):
    f.watch("watch.json", "https://narrowhighway.com",
            checks=[{"check": "health", "state": "HOLDS"}, {"check": "ask door", "state": "BROKEN"}])


def _crashed_watch(f):
    f.watch("watch_org.json", "https://narrowhighway.org", crashed=["check_x: ValueError: boom"])


def _service_down(f):
    f.units["nh-mcp"]["ActiveState"] = "failed"


def _no_health(f):
    f.health[8020] = (0, 5.0)


def _restarted(f):
    f.units["nh-engine"]["NRestarts"] = "2"


def _ollama(f):
    f.units["ollama"]["ActiveState"] = "active"


def _low_memory(f):
    f.files["/proc/meminfo"] = "MemTotal:        7932000 kB\nMemAvailable:     512000 kB\n"


def _low_disk(f):
    f.space = Disk(80e9, 75e9, 5e9)


def _unreadable_record(f):
    f.put("watch.json", "{not json")


def _stale_job(f):
    f.units["nh-hive.timer"]["LastTriggerUSec"] = f"@{int(NOW - 30 * dr.HOUR)}"


def _timer_missing(f):
    f.units["nh-benchmarks.timer"]["LoadState"] = "not-found"


def _timer_stopped(f):
    f.units["nh-zim.timer"]["ActiveState"] = "inactive"


def _old_backup(f):
    f.mtimes = {p: NOW - 30 * dr.HOUR for p in f.mtimes}


def _no_backup(f):
    f.mtimes = {}


def _regressed(f):
    f.put("benchmarks.json", {"regressed": True})


@pytest.mark.parametrize("break_it, says", [
    (_failed_job, "live checks: failed (exit-code, exit 1)"),
    (_stale_watch, "the watchman's record for .com is 3 h old"),
    (_broken_check, ".com: broken: ask door"),
    (_crashed_watch, "the watchman could not finish its checks on .org"),
    (_service_down, "MCP is not running (failed)"),
    (_no_health, "the checker does not answer /health on 8020"),
    (_restarted, "the engine restarted on its own 2 times since the last report"),
    (_ollama, "Ollama is running"),
    (_low_memory, "only 500 MB of memory free"),
    (_low_disk, "only 5.0 GB of disk free"),
    (_unreadable_record, "could not read the watchman's record watch.json"),
    (_stale_job, "hive: no run for 30 h"),
    (_timer_missing, "benchmarks: its timer is missing"),
    (_timer_stopped, "library export: not scheduled (timer inactive)"),
    (_old_backup, "the newest nightly data backup is 30 h old"),
    (_no_backup, "no nightly data backup found"),
    (_regressed, "the benchmarks regressed"),
])
def test_each_thing_that_should_wake_the_owner_does(fake, break_it, says):
    break_it(fake)
    rep = report(fake, previous={"restarts": {"nh-engine": 0}})
    assert says in rep.body, rep.body
    assert rep.body.startswith("Needs you:")
    assert rep.priority == "high"
    assert rep.title == f"Narrow Highway: {len(rep.needs)} thing{'s' if len(rep.needs) > 1 else ''} " \
                        f"need{'s' if len(rep.needs) == 1 else ''} you"


def test_restarts_count_only_against_a_previous_report(fake):
    fake.units["nh-engine"]["NRestarts"] = "2"
    assert report(fake).needs == []                                        # the first report has nothing to compare
    assert report(fake, previous={"restarts": {"nh-engine": 2}}).needs == []
    assert report(fake, previous={"restarts": {"nh-engine": 3}}).needs == []   # a manual restart may reset the count


def test_a_known_gap_stays_still_open_and_does_not_raise_the_priority(fake):
    fake.present.discard(dr.STORAGEBOX_ENV)
    fake.files.pop(os.path.join(fake.data, "decomposer.json"))
    rep = report(fake)
    assert rep.needs == [] and rep.priority == "low" and rep.title == "Narrow Highway: all well"
    assert "Still open:\n- off-site copy (Storage Box): not set up" in rep.body
    assert "the decomposer has no round on record yet" in rep.body


def test_a_failed_watchman_is_said_once_when_its_broken_checks_say_why(fake):
    _broken_check(fake)
    fake.units["nh-watch.service"].update(Result="exit-code", ExecMainStatus="1")
    rep = report(fake)
    assert rep.needs == [".com: broken: ask door"]
    assert "watchman FAILED" in rep.body


def test_a_running_job_is_not_a_failure(fake):
    fake.units["nh-hive.service"].update(Result="success", ActiveState="activating")
    rep = report(fake)
    assert rep.needs == [] and "hive running" in rep.body


def test_many_needs_fit_one_push(fake):
    for unit, _n, _p in dr.SERVICES:
        fake.units[unit]["ActiveState"] = "failed"
    for job in dr.JOBS:
        fake.units[job.unit + ".service"].update(Result="exit-code", ExecMainStatus="2")
    for port in (8001, 8002, 8003, 8010, 8020):
        fake.health[port] = (0, 5.0)
    rep = report(fake)
    assert len(rep.needs) > dr.NEEDS_SHOWN
    assert f"and {len(rep.needs) - dr.NEEDS_SHOWN} more" in rep.body
    assert len(rep.body.encode("utf-8")) <= dr.BODY_LIMIT
    assert rep.title == f"Narrow Highway: {len(rep.needs)} things need you"


def test_a_body_over_the_limit_is_cut_and_says_so(fake, monkeypatch):
    monkeypatch.setattr(dr, "BODY_LIMIT", 300)
    rep = report(fake)
    assert len(rep.body.encode("utf-8")) <= 300
    assert rep.body.endswith("(cut to fit)")


def test_show_reads_unix_timestamps():
    assert dr.stamp("@1797000000") == 1797000000.0
    assert dr.stamp("@1797000000.25") == 1797000000.0
    for blank in ("", "n/a", "Sat 2026-12-12 15:20:54 UTC"):
        assert dr.stamp(blank) is None


# ------------------------------------------------------------------------------------------ sending

class Sender:
    def __init__(self, result=True, raises=None):
        self.calls, self.result, self.raises = [], result, raises

    def __call__(self, base, topic, push, timing):
        self.calls.append((base, topic, push, timing))
        if self.raises:
            raise self.raises
        return self.result


def run_main(fake, *args, environ=None, send=None):
    return dr.main(["--data", fake.data, *args], environ=environ or {}, box=fake.box(), now=NOW, send=send)


def written(fake):
    p = os.path.join(fake.data, "daily_report.json")
    return json.loads(Path(p).read_text(encoding="utf-8")) if os.path.exists(p) else None


def test_a_dry_run_sends_nothing_and_writes_nothing(fake, capsys):
    send = Sender()
    assert run_main(fake, "--dry-run", environ={"NTFY_TOPIC": TOPIC}, send=send) == 0
    assert send.calls == [] and written(fake) is None
    out = capsys.readouterr().out
    assert "Narrow Highway: all well" in out and "dry run: nothing sent, nothing written" in out
    assert TOPIC not in out


@pytest.mark.parametrize("environ, says", [({}, "NTFY_TOPIC is not set"),
                                           ({"NTFY_TOPIC": "not a topic/" + TOPIC}, "NTFY_TOPIC is not a topic name")])
def test_no_topic_sends_nothing_and_fails_without_printing_it(fake, capsys, environ, says):
    send = Sender()
    assert run_main(fake, environ=environ, send=send) == 3
    assert send.calls == []
    out = capsys.readouterr().out
    assert says in out and TOPIC not in out
    assert written(fake)["sent"] is False


def test_a_sent_report_goes_through_the_uptime_push_and_is_recorded(fake, capsys):
    send = Sender()
    assert run_main(fake, "--ntfy", "https://ntfy.sh", environ={"NTFY_TOPIC": TOPIC}, send=send) == 0
    (base, topic, push, _timing), = send.calls
    assert (base, topic) == ("https://ntfy.sh", TOPIC)
    assert type(push).__name__ == "Push" and push.kind == "report"
    assert (push.title, push.priority) == ("Narrow Highway: all well", "low")
    rec = written(fake)
    assert rec["sent"] is True and rec["needs"] == [] and rec["restarts"]["nh-engine"] == 0
    assert TOPIC not in capsys.readouterr().out and TOPIC not in json.dumps(rec)


def test_restarts_are_compared_with_the_report_before(fake):
    send = Sender()
    run_main(fake, environ={"NTFY_TOPIC": TOPIC}, send=send)
    fake.put("daily_report.json", written(fake))                  # the box now holds yesterday's record
    fake.units["nh-engine"]["NRestarts"] = "1"
    run_main(fake, environ={"NTFY_TOPIC": TOPIC}, send=send)
    assert send.calls[-1][2].priority == "high"
    assert "the engine restarted on its own 1 time since the last report" in send.calls[-1][2].body


def test_a_refused_push_exits_one(fake):
    assert run_main(fake, environ={"NTFY_TOPIC": TOPIC}, send=Sender(result=False)) == 1
    assert written(fake)["sent"] is False


def test_a_push_error_prints_only_its_kind(fake, capsys):
    boom = Sender(raises=RuntimeError(f"could not reach https://ntfy.sh/{TOPIC}"))
    assert run_main(fake, environ={"NTFY_TOPIC": TOPIC}, send=boom) == 1
    out = capsys.readouterr().out
    assert "not sent: RuntimeError" in out
    assert TOPIC not in out and "ntfy.sh/" not in out


# ------------------------------------------------------------------------------------------ the units

def _lines(path):
    return [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.strip().startswith("#")]


def test_the_service_is_one_read_only_job_with_its_own_fuses_and_the_owners_topic_file():
    lines = _lines(SERVICE)
    starts = [ln for ln in lines if ln.startswith("ExecStart=")]
    assert len(starts) == 1 and "tools/daily_report.py" in starts[0] and "--dry-run" not in starts[0]
    assert "Type=oneshot" in lines and "User=nh" in lines
    assert [ln for ln in lines if ln.startswith("EnvironmentFile=")] == [
        "EnvironmentFile=-/home/nh/.config/nh/ntfy.env"]                  # never the engine's .env
    assert not any("concordance-2/.env" in ln for ln in lines)
    timeout = [ln for ln in lines if ln.startswith("TimeoutStartSec=")]
    assert timeout and 0 < int(timeout[0].split("=")[1]) <= 600
    assert any(ln.startswith("MemoryMax=") for ln in lines)
    assert not any(re.search(r"mail|OnFailure", ln, re.I) for ln in lines)   # no alert may email


def test_the_timer_fires_at_seven_eastern_and_catches_up():
    lines = _lines(TIMER)
    assert "OnCalendar=*-*-* 07:00:00 America/New_York" in lines
    assert "Persistent=true" in lines and "WantedBy=timers.target" in lines


def test_the_unit_files_keep_lf_line_ends():
    for p in (SERVICE, TIMER):
        assert b"\r" not in p.read_bytes(), p


def test_every_job_but_the_box_only_one_has_its_timer_in_the_repo():
    box_only = {"nh-substrate-backup"}                         # the Lighthouse's own backup, installed on the box only
    for job in dr.JOBS:
        if job.unit not in box_only:
            assert (ROOT / "deploy" / f"{job.unit}.timer").exists(), job.unit
