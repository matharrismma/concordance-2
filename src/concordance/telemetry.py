"""Sovereign activity log — so the operator can SEE the engine working.

Append-only JSONL beside the engine (gitignored). Best-effort: a logging failure NEVER
breaks a request. An event is an action, a surface, a verdict and counts. One holds a person's own
words: /search keeps the query, cut to 140 characters, so the operator can see what was not found.
The keep dashboard reads this. Sovereign: stdlib only.
"""
from __future__ import annotations

import json
import os
import time
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

_MAX_STR = 140


def _path() -> Path:
    base = os.environ.get("CONCORDANCE_DATA_DIR", "").strip() or "data"
    return Path(base) / "activity.jsonl"


def record(action: str, surface: str = "secular", **detail: Any) -> None:
    """Append one activity event. Best-effort — swallows all errors."""
    try:
        ev: Dict[str, Any] = {"t": int(time.time()), "action": action, "surface": surface}
        for k, v in detail.items():
            if isinstance(v, str) and len(v) > _MAX_STR:
                v = v[:_MAX_STR] + "…"
            ev[k] = v
        p = _path()
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps(ev, ensure_ascii=False) + "\n")
    except Exception:
        pass  # the engine never fails because telemetry did


def _tail(p: Path, n: int) -> List[bytes]:
    """The last n lines, read from the end: the log only grows, and the page that shows it wants fifty lines."""
    with open(p, "rb") as f:
        at, held = f.seek(0, os.SEEK_END), b""
        while at > 0 and held.count(b"\n") <= n:
            step = min(at, 1 << 16)
            at -= step
            f.seek(at)
            held = f.read(step) + held
    return held.splitlines()[-n:]


def recent(n: int = 50) -> List[Dict[str, Any]]:
    """The last n events (newest last). Empty if none."""
    try:
        lines = _tail(_path(), n)
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def stats(window: int = 2000) -> Dict[str, Any]:
    """Aggregate over the recent window: counts by action, by verdict, by surface."""
    evs = recent(window)
    return {
        "events": len(evs),
        "by_action": dict(Counter(e.get("action") for e in evs)),
        "by_verdict": dict(Counter(e.get("verdict") for e in evs if e.get("verdict"))),
        "by_surface": dict(Counter(e.get("surface") for e in evs)),
        "first_t": evs[0]["t"] if evs else None,
        "last_t": evs[-1]["t"] if evs else None,
    }
