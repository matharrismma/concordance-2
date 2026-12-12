#!/usr/bin/env python3
"""THE DAILY REPORT — once a day, at 7 AM Eastern, one push to the owner's phone saying how the server is.

The owner, 2026-12-12: "Build the report." It only reads, and it reads what is already kept:
  * the watchman's records (data/watch*.json): whether each site's live checks hold;
  * each service: running or not, how long, restarts on its own since the last report;
  * /health on each port, the one read-only probe (a probe never writes);
  * each timer's last run and its result, held to the job's own period;
  * the nightly data backup, the decomposer's round, the benchmarks' regression flag;
  * memory and disk.
Then ONE push through ntfy, sent by tools/uptime.py's send_push, called and not copied: "all well" at low priority, or
"N things need you" at high priority, so it sounds. A known gap that has not changed (the off-site copy not set up yet)
is listed under "Still open" and does not raise the priority: a report that is never "all well" teaches you to ignore it.

Two channels on purpose. A server cannot report its own death, so the silence of a missing 7 AM push is the alarm, and
the GitHub uptime check (tools/uptime.py, run from outside) says whether the sites are down.

A part that cannot be read is said plainly ("could not read …") and counts as a thing that needs you: a report that
skips what it could not see would show a frozen but plausible "all well".

The topic is ntfy's only credential. It comes from NTFY_TOPIC, which the unit reads from the owner's own file
(/home/nh/.config/nh/ntfy.env, mode 600), never from the engine's .env; it is never printed, logged or written. Without
it the report is printed to the journal and the run fails (exit 3), so the missing topic shows rather than hides.

    python3 tools/daily_report.py --dry-run                 # measure and print; send nothing, write nothing
    python3 tools/daily_report.py --ntfy https://ntfy.sh    # the timer's run: send, then record data/daily_report.json

Exit: 0 sent (or a dry run) · 1 the push was refused or timed out · 3 no topic, or not a topic name: not sent
"""
from __future__ import annotations

import argparse
import glob as _glob
import importlib.util
import json
import os
import re
import shutil
import subprocess
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]
DATA = os.environ.get("CONCORDANCE_DATA_DIR") or str(ROOT / "data")
MIN, HOUR, DAY = 60, 3600, 86400

# ntfy refuses a message over 4096 bytes as a message (it becomes an attachment, which the push never sends).
BODY_LIMIT = 3800
NEEDS_SHOWN = 12

# (unit, what it is, health port or None). 8001 is the engine's witness face, in the same process as 8002.
SERVICES = (
    ("nh-engine", "the engine", (8002, 8001)),
    ("nh-mcp", "MCP", (8003,)),
    ("nh-org", ".org", (8010,)),
    ("nh-v3", "the checker", (8020,)),
    ("caddy", "the front door", ()),
)


class Job(NamedTuple):
    unit: str
    name: str
    period: int        # the longest a healthy schedule leaves between runs, with an hour or two of slack


# Each schedule read from the box's own timers, 2026-12-12 (the box keeps UTC).
JOBS = (
    Job("nh-storagebox", "off-site copy", 26 * HOUR),            # 03:40 daily
    Job("nh-zim", "library export", 8 * DAY),                    # Sundays 04:30
    Job("nh-assay", "live checks", 26 * HOUR),                   # 05:10 daily
    Job("nh-benchmarks", "benchmarks", 26 * HOUR),               # 05:20 daily
    Job("nh-substrate-backup", "substrate backup", 26 * HOUR),   # 08:00 daily
    Job("nh-hive", "hive", 26 * HOUR),                           # 10:00 daily; the decomposer's round runs in it
    Job("nh-restore-drill", "restore drill", 32 * DAY),          # the 1st of each month
    Job("nh-watch", "watchman", 2 * HOUR),                       # hourly
    Job("nh-engine-watch", "engine watchdog", 10 * MIN),         # every 30 s
)

STORAGEBOX_ENV = "/home/nh/.config/nh/storagebox.env"
BACKUPS = "/home/nh/backups/nh-2.0-data-*.tar.gz"                # tools/backup.sh, 03:00 daily from cron
LOW_MEMORY_MB = 700
LOW_DISK_GB = 8.0
SITE = {"narrowhighway.com": ".com", "api.narrowhighway.com": "api", "narrowhighway.org": ".org",
        "narrowhighway.tv": ".tv"}


# ------------------------------------------------------------------------------------------ the box, read only

class Box(NamedTuple):
    """Everything the report touches, so a test can stand in for the machine."""
    run: Callable[[Sequence[str]], str]                 # a command's stdout, "" when it fails
    get: Callable[[str, float], Tuple[int, float]]      # (HTTP status, seconds); status 0 when there is no answer
    exists: Callable[[str], bool]
    read: Callable[[str], str]
    disk: Callable[[str], Any]                          # shutil.disk_usage shape: total, used, free
    glob: Callable[[str], List[str]]
    mtime: Callable[[str], float]


def _run(cmd: Sequence[str]) -> str:
    try:
        return subprocess.run(list(cmd), capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # 127.0.0.1 never goes through a proxy


def _get(url: str, timeout: float) -> Tuple[int, float]:
    t0 = time.monotonic()
    try:
        with _OPENER.open(url, timeout=timeout) as r:
            r.read(4096)
            return r.status, time.monotonic() - t0
    except Exception:  # noqa: BLE001 — any failure to answer is "no answer"
        return 0, time.monotonic() - t0


def _read(path: str) -> str:
    with open(path, encoding="utf-8") as fh:
        return fh.read()


REAL = Box(_run, _get, os.path.exists, _read, shutil.disk_usage, _glob.glob, os.path.getmtime)


def show(box: Box, unit: str, *props: str) -> Dict[str, str]:
    """systemctl show, with timestamps as @unix seconds."""
    cmd = ["systemctl", "show", "--timestamp=unix", unit] + [a for p in props for a in ("-p", p)]
    out: Dict[str, str] = {}
    for line in box.run(cmd).splitlines():
        k, sep, v = line.partition("=")
        if sep:
            out[k] = v
    return out


def stamp(v: str) -> Optional[float]:
    m = re.fullmatch(r"@(\d+)(?:\.\d+)?", (v or "").strip())
    return float(m.group(1)) if m else None


# ------------------------------------------------------------------------------------------ measuring

def measure(box: Box, data_dir: str, now: float) -> Dict[str, Any]:
    """What the box says right now. A part that cannot be read is recorded as unread, never skipped."""
    m: Dict[str, Any] = {"now": now, "unread": []}

    m["services"] = []
    for unit, name, ports in SERVICES:
        s = show(box, unit, "ActiveState", "NRestarts", "ActiveEnterTimestamp")
        health = [(p, *box.get(f"http://127.0.0.1:{p}/health", 5.0)) for p in ports]
        m["services"].append({"unit": unit, "name": name, "state": s.get("ActiveState", ""),
                              "restarts": int(s["NRestarts"]) if s.get("NRestarts", "").isdigit() else None,
                              "since": stamp(s.get("ActiveEnterTimestamp", "")), "health": health})
    olla = show(box, "ollama", "ActiveState").get("ActiveState", "")
    m["ollama_running"] = olla in ("active", "activating", "reloading")

    m["jobs"] = []
    for job in JOBS:
        t = show(box, job.unit + ".timer", "LoadState", "ActiveState", "LastTriggerUSec")
        s = show(box, job.unit + ".service", "Result", "ExecMainStatus", "ActiveState")
        m["jobs"].append({"unit": job.unit, "name": job.name, "period": job.period,
                          "timer_loaded": t.get("LoadState", ""), "timer_state": t.get("ActiveState", ""),
                          "last": stamp(t.get("LastTriggerUSec", "")), "result": s.get("Result", ""),
                          "status": s.get("ExecMainStatus", ""), "running": s.get("ActiveState", "") == "activating"})
    m["storagebox_set_up"] = box.exists(STORAGEBOX_ENV)

    m["watch"] = []
    for p in sorted(box.glob(os.path.join(data_dir, "watch*.json"))):
        try:
            d = json.loads(box.read(p))
            host = str(d.get("host", "")).split("//")[-1].strip("/")
            m["watch"].append({"site": SITE.get(host, host), "at": float(d.get("at", 0)),
                               "counts": d.get("counts") or {}, "crashed": bool(d.get("crashed")),
                               "broken": [c.get("check", "?") for c in d.get("checks", [])
                                          if c.get("state") == "BROKEN"]})
        except (OSError, ValueError, AttributeError, TypeError):
            m["unread"].append(f"the watchman's record {os.path.basename(p)}")
    if not m["watch"]:
        m["unread"].append("any watchman record")

    backups = box.glob(BACKUPS)
    m["backup_at"] = max((box.mtime(p) for p in backups), default=None)

    m["decomposer"] = None
    p = os.path.join(data_dir, "decomposer.json")
    if box.exists(p):
        try:
            d = json.loads(box.read(p))
            h = d.get("health") or {}
            m["decomposer"] = {"at": d.get("at"), "units": h.get("units"), "measured": h.get("measured"),
                               "fits": h.get("fits"),
                               "ready": (d.get("proposal_status") or {}).get("ready for the owner's yes", 0)}
        except (OSError, ValueError, AttributeError, TypeError):
            m["unread"].append("the decomposer's record")

    m["regressed"] = None
    p = os.path.join(data_dir, "benchmarks.json")
    if box.exists(p):
        try:
            m["regressed"] = bool(json.loads(box.read(p)).get("regressed"))
        except (OSError, ValueError, AttributeError, TypeError):
            m["unread"].append("the benchmarks record")

    try:
        mem = {k.strip(): int(v.split()[0]) for k, v in
               (line.split(":", 1) for line in box.read("/proc/meminfo").splitlines() if ":" in line)}
        m["mem_avail_mb"], m["mem_total_mb"] = mem["MemAvailable"] // 1024, mem["MemTotal"] // 1024
    except (OSError, ValueError, KeyError):
        m["mem_avail_mb"] = None
        m["unread"].append("memory")
    try:
        du = box.disk("/")
        m["disk_free_gb"], m["disk_total_gb"] = du.free / 1e9, du.total / 1e9
    except (OSError, AttributeError):
        m["disk_free_gb"] = None
        m["unread"].append("the disk")
    try:
        m["up_s"] = float(box.read("/proc/uptime").split()[0])
    except (OSError, ValueError, IndexError):
        m["up_s"] = None
    return m


# ------------------------------------------------------------------------------------------ saying it

def ago(seconds: float) -> str:
    s = max(0, int(seconds))
    if s < 2 * HOUR:
        return f"{s // MIN} min"
    if s < 2 * DAY:
        return f"{s // HOUR} h"
    return f"{s // DAY} days"


class Report(NamedTuple):
    title: str
    priority: str
    body: str
    needs: List[str]
    restarts: Dict[str, int]


def compose(m: Dict[str, Any], previous: Optional[Dict[str, Any]] = None) -> Report:
    now = m["now"]
    needs: List[str] = [f"could not read {what}" for what in m["unread"]]
    still: List[str] = []
    lines: List[str] = []
    before = (previous or {}).get("restarts") or {}

    # the sites, as the watchman last walked them
    sites = []
    for w in m["watch"]:
        c, age = w["counts"], now - w["at"]
        if age > 2 * HOUR:
            needs.append(f"the watchman's record for {w['site']} is {ago(age)} old")
        if w["crashed"]:
            needs.append(f"the watchman could not finish its checks on {w['site']}")
        if w["broken"]:
            needs.append(f"{w['site']}: broken: {', '.join(w['broken'][:4])}")
        word = "ok" if not w["broken"] and not w["crashed"] else "BROKEN" if w["broken"] else "unfinished"
        cannot = c.get("CANNOT_CHECK", 0)
        sites.append(f"{w['site']} {word}" + (f" ({cannot} could not be checked)" if cannot else ""))
    if m["watch"]:
        newest = max(w["at"] for w in m["watch"])
        lines.append(f"Sites: {' · '.join(sites)} — watchman, {ago(now - newest)} ago")

    # the services
    restarts: Dict[str, int] = {}
    up, slowest = [], 0.0
    for s in m["services"]:
        if s["state"] != "active":
            needs.append(f"{s['name']} is not running ({s['state'] or 'unknown'})")
        else:
            up.append(s["name"])
        for port, status, secs in s["health"]:
            if status != 200:
                needs.append(f"{s['name']} does not answer /health on {port}")
            else:
                slowest = max(slowest, secs)
        if s["restarts"] is not None:
            restarts[s["unit"]] = s["restarts"]
            was = before.get(s["unit"])
            if isinstance(was, int) and s["restarts"] > was:
                n = s["restarts"] - was
                needs.append(f"{s['name']} restarted on its own {n} time{'s' if n > 1 else ''} since the last report")
    if up:
        engine = next((s for s in m["services"] if s["unit"] == "nh-engine" and s["since"]), None)
        tail = f"; the engine up {ago(now - engine['since'])}" if engine else ""
        lines.append(f"Running: {', '.join(up)}; slowest /health {slowest * 1000:.0f} ms{tail}")
    if m["ollama_running"]:
        needs.append("Ollama is running (it is meant to be off between tests)")

    # the jobs, each held to its own period
    done = []
    walked_broken = any(w["broken"] for w in m["watch"])
    for j in m["jobs"]:
        if j["unit"] == "nh-storagebox" and not m["storagebox_set_up"]:
            still.append("off-site copy (Storage Box): not set up")
            continue
        if j["timer_loaded"] != "loaded":
            needs.append(f"{j['name']}: its timer is missing")
            continue
        if j["timer_state"] != "active":
            needs.append(f"{j['name']}: not scheduled (timer {j['timer_state'] or 'unknown'})")
        if j["last"] is None:
            still.append(f"{j['name']}: not run yet")
            continue
        if now - j["last"] > j["period"]:
            needs.append(f"{j['name']}: no run for {ago(now - j['last'])}")
        if j["running"]:
            done.append(f"{j['name']} running")
        elif j["result"] != "success":
            done.append(f"{j['name']} FAILED")
            if j["unit"] == "nh-watch" and walked_broken:
                continue                       # the broken checks above already say why the watchman failed
            code = f", exit {j['status']}" if j["status"] not in ("", "0") else ""
            needs.append(f"{j['name']}: failed ({j['result'] or 'unknown'}{code}), {ago(now - j['last'])} ago")
        else:
            done.append(f"{j['name']} ok")
    if done:
        lines.append("Jobs: " + " · ".join(done))

    if m["backup_at"] is None:
        needs.append("no nightly data backup found")
    elif now - m["backup_at"] > 26 * HOUR:
        needs.append(f"the newest nightly data backup is {ago(now - m['backup_at'])} old")
    else:
        lines.append(f"Backup: last night's data backup made {ago(now - m['backup_at'])} ago")
    if m["regressed"]:
        needs.append("the benchmarks regressed")

    d = m["decomposer"]
    if d is None:
        still.append("the decomposer has no round on record yet")
    else:
        ready = d.get("ready") or 0
        lines.append(f"Decomposer: {d.get('fits')} of {d.get('measured')} measured parts fit, of {d.get('units')}; "
                     f"{ready} proposal{'s' if ready != 1 else ''} wait{'s' if ready == 1 else ''} for your yes")

    srv = []
    if m.get("mem_avail_mb") is not None:
        srv.append(f"memory {m['mem_avail_mb'] / 1024:.1f} GB free of {m['mem_total_mb'] / 1024:.1f}")
        if m["mem_avail_mb"] < LOW_MEMORY_MB:
            needs.append(f"only {m['mem_avail_mb']} MB of memory free")
    if m.get("disk_free_gb") is not None:
        srv.append(f"disk {m['disk_free_gb']:.0f} GB free")
        if m["disk_free_gb"] < LOW_DISK_GB or m["disk_free_gb"] < 0.10 * m["disk_total_gb"]:
            needs.append(f"only {m['disk_free_gb']:.1f} GB of disk free")
    if m.get("up_s"):
        srv.append(f"up {ago(m['up_s'])}")
    if srv:
        lines.append("Server: " + " · ".join(srv))

    n = len(needs)
    title = "Narrow Highway: all well" if not n else f"Narrow Highway: {n} thing{'s' if n > 1 else ''} need{'s' if n == 1 else ''} you"
    parts = []
    if needs:
        shown = needs[:NEEDS_SHOWN] + ([f"and {n - NEEDS_SHOWN} more"] if n > NEEDS_SHOWN else [])
        parts.append("Needs you:\n" + "\n".join(f"- {x}" for x in shown))
    parts.append("\n".join(lines))
    if still:
        parts.append("Still open:\n" + "\n".join(f"- {x}" for x in still))
    body = "\n\n".join(p for p in parts if p)
    if len(body.encode("utf-8")) > BODY_LIMIT:
        body = body.encode("utf-8")[:BODY_LIMIT - 20].decode("utf-8", "ignore").rstrip() + "\n… (cut to fit)"
    return Report(title, "high" if n else "low", body, needs, restarts)


# ------------------------------------------------------------------------------------------ sending

def _uptime():
    """tools/uptime.py, loaded by its path: its push is the one that already reaches the owner's phone."""
    spec = importlib.util.spec_from_file_location("uptime", ROOT / "tools" / "uptime.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def record(path: str, rep: Report, now: float, sent: bool) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({"at": int(now), "sent": sent, "title": rep.title, "priority": rep.priority, "needs": rep.needs,
                   "restarts": rep.restarts}, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def main(argv: Optional[Sequence[str]] = None, *, environ: Optional[Dict[str, str]] = None, box: Box = REAL,
         now: Optional[float] = None, send: Optional[Callable[..., bool]] = None, uptime: Any = None) -> int:
    ap = argparse.ArgumentParser(description="The daily report: one push to the owner's phone.")
    ap.add_argument("--dry-run", action="store_true", help="measure and print; send nothing, write nothing")
    ap.add_argument("--ntfy", default="https://ntfy.sh", help="the push server's base URL")
    ap.add_argument("--data", default=DATA, help="the data folder the records live in")
    args = ap.parse_args(argv)
    env = dict(os.environ if environ is None else environ)
    t = time.time() if now is None else now
    state = os.path.join(args.data, "daily_report.json")

    previous = None
    if box.exists(state):
        try:
            previous = json.loads(box.read(state))
        except (OSError, ValueError):
            previous = None
    rep = compose(measure(box, args.data, t), previous)
    print(rep.title)
    print(rep.body)
    if args.dry_run:
        print("\ndry run: nothing sent, nothing written")
        return 0

    up = uptime or _uptime()
    topic = env.get("NTFY_TOPIC", "")
    if not topic or not up.TOPIC_RX.match(topic):
        print("\nnot sent: NTFY_TOPIC is " + ("not set" if not topic else "not a topic name"))
        record(state, rep, t, False)
        return 3
    push = up.Push("report", rep.title, rep.body, rep.priority, None)
    try:
        sent = (send or up.send_push)(args.ntfy, topic, push, up.Timing())
    except Exception as e:  # noqa: BLE001 — the kind only: an error's text may carry the push URL, and so the topic
        print(f"\nnot sent: {type(e).__name__}")
        sent = False
    record(state, rep, t, sent)
    print("\nsent" if sent else "\nnot sent: the push server refused it or did not answer")
    return 0 if sent else 1


if __name__ == "__main__":
    raise SystemExit(main())
