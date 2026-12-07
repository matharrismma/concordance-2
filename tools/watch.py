#!/usr/bin/env python3
"""THE WATCHMAN — walk the live doors the way a person does, and say plainly what is wrong.

    python tools/watch.py                          # every live door (DOORS), one after the other
    python tools/watch.py --host https://narrowhighway.org        # one door
    python tools/watch.py --host A --json a.json --host B --json b.json
                                                   # each door with its record (the timer does this)

ONE DOOR'S RED NEVER HIDES ANOTHER'S. Every door named is walked in the one run, and the exit code
is the worst any of them gave.

WHY THIS EXISTS, and why it is not more tests. On 2026-08-01 six real defects were found in one
day. The gate was green through every one of them. The suite had 1,000+ passing tests, the moat
was 60/60, and the box was serving 500s to every caller of /verify.

    every /verify answering 500 for over an hour       (a file-handle leak)
    a 200-byte request buying 1.67 MB and 5.1s of CPU  (no ceiling on `limit`)
    "what is Mahavira" answering with Marcus Aurelius  (stopwords matched)
    /search deaf while /ask acquired the same thing    (two doors, one capability)
    an agent minting into the shared keeping unseen    (a hardcoded lifecycle_stage)
    3 cards held for review that no human could see    (a boundary with no door)

EVERY ONE was invisible to static inspection and obvious the moment the system was DRIVEN END TO
END. That is the whole thesis of this file: the tests prove the code does what it was told; this
asks whether the LIBRARY still behaves — over a real socket, as a reader and as an agent.

THREE STATES, NEVER TWO. A check that cannot run is not a check that passed:

    HOLDS         the invariant is true right now
    BROKEN        it is false — a defect, and the exit code says so
    CANNOT_CHECK  we could not tell (offline, timeout, no token). NOT a pass, NOT a failure.

EVERY CHECK NAMES THE DEFECT IT EXISTS FOR, with its date. A watchman that reports "check 7
failed" teaches nothing at 3am; one that says "reading knocked out proving — the 2026-08-01 handle
leak" points straight at the cause and the fix.

AND IT REFUSES TO REPORT OVER A SUBSET. If a check raises, the run says so and exits 2 rather than
printing a tidy table — because the assay that ran 1 probe of 1,000 and printed a confident verdict
did exactly that, and was believed.

Static/store drift (shards vs the file, receipts vs the CAS, sitemap vs the pages) is
`tools/divergence.py`, which runs where the data lives. This is the wire.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, List, Optional

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass

HOLDS, BROKEN, CANNOT = "HOLDS", "BROKEN", "CANNOT_CHECK"
TIMEOUT = 60

# THE DOORS. One engine serves both faces, yet a face can break alone (a route, a surface gate, the
# proxy in front of it), so each is walked on its own. With no --host, every one of these is walked.
# The verifier core's door joins them on 2026-12-07 (plan item B2), with its own checks (CORE_CHECKS, below).
DOORS = ("https://narrowhighway.com", "https://narrowhighway.org", "https://api.narrowhighway.com")

# A term no archive holds and no card mentions — so a miss stays a miss. Deliberately nonsense:
# a real word would eventually be acquired and the check would rot into a false alarm.
NONSENSE = "zzqx-vorpal-thrimble"


def _get(host: str, path: str, timeout: int = TIMEOUT):
    try:
        with urllib.request.urlopen(host.rstrip("/") + path, timeout=timeout) as r:
            raw = r.read()
            return r.status, json.loads(raw.decode("utf-8", "replace")), len(raw)
    except urllib.error.HTTPError as e:
        return e.code, None, 0
    except Exception as e:  # noqa: BLE001
        return 0, {"__err__": f"{type(e).__name__}: {e}"}, 0


def _post(host: str, path: str, payload: dict, timeout: int = TIMEOUT):
    req = urllib.request.Request(host.rstrip("/") + path,
                                 data=json.dumps(payload).encode("utf-8"),
                                 headers={"content-type": "application/json",
                                          "accept": "application/json, text/event-stream"},
                                 method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "replace")
            body = raw.split("data: ")[-1] if "data: " in raw else raw
            return r.status, json.loads(body), len(raw)
    except urllib.error.HTTPError as e:
        return e.code, None, 0
    except Exception as e:  # noqa: BLE001
        return 0, {"__err__": f"{type(e).__name__}: {e}"}, 0


def _tool(host: str, name: str, args: dict):
    code, body, _ = _post(host, "/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                         "params": {"name": name, "arguments": args}})
    if code != 200 or not isinstance(body, dict):
        return code, None
    try:
        return code, json.loads(body["result"]["content"][0]["text"])
    except Exception:  # noqa: BLE001
        return code, None


# ── the checks. each one is a defect that actually happened. ────────────────────────────────────

def check_the_front_door_answers(host: str) -> dict:
    """The floor under every other check: if /health does not answer, nothing below means anything.

    Also the cheapest catch for a deploy that restarted into a broken state — the warm-up window
    after `tools/deploy.sh` is real, and a service that never finished warming has looked exactly
    like a healthy one from the outside more than once.
    """
    code, body, _ = _get(host, "/health")
    if code != 200 or not isinstance(body, dict):
        return {"state": BROKEN, "detail": f"/health answered {code}"}
    return {"state": HOLDS, "detail": f"version {body.get('version')}, surface {body.get('surface')}"}


def check_proving_still_works(host: str) -> dict:
    """2026-08-01: every POST /verify answered 500 for over an hour. Not because verification
    broke — because a handle leak meant Python could not open receipts.py to import it."""
    code, body, _ = _post(host, "/verify", {"mode": "equality", "params": {
        "expr_a": "1+1", "expr_b": "2", "variables": {}}})
    if code != 200 or not isinstance(body, dict):
        return {"state": BROKEN, "detail": f"/verify answered {code} — the engine cannot prove"}
    if body.get("verdict") != "HOLDS":
        return {"state": BROKEN, "detail": f"1+1=2 returned {body.get('verdict')!r}"}
    return {"state": HOLDS, "detail": "1+1=2 HOLDS"}


def _shard_count(body) -> Optional[dict]:
    """The engine's shard-handle counters from a /health body, or None when it reports none."""
    sh = body.get("shards") if isinstance(body, dict) else None
    return sh if isinstance(sh, dict) and "open" in sh else None


def _is_an_app_in_front(body) -> bool:
    """A door that is not the engine. narrowhighway.org has been one since the V3 split
    (2026-10-20): the witness app answers there and calls the engine over the wire. Its /health
    names the engine `doors` it composes and carries no engine `version` — and no handle count,
    because it holds no shards: its own boundary test forbids it to import the engine at all."""
    return isinstance(body, dict) and isinstance(body.get("doors"), list) and "version" not in body


def check_handles_are_not_accumulating(host: str) -> dict:
    """THE LEAK ITSELF, not its symptom. Thread-per-connection x connection-per-thread-per-shard
    with nothing closing one: ~1020 handles per 81 minutes of ordinary traffic, then EMFILE.

    2026-12-01, the first hour .org was walked again: this read BROKEN there, and had on the one
    stray walk of 2026-11-01, unseen. The door is not broken and the engine had not stopped
    counting — the door is an app in front of the engine and has no shards to count. Through it
    the engine's handles CANNOT be read, and that is the third state, not a pass: it stands only
    while some door the watchman knows still reports the count. If none does, nothing is counting
    the handles any more, and that is the defect this check exists for, whichever door found it.
    """
    code, body, _ = _get(host, "/health")
    if code != 200 or not isinstance(body, dict):
        return {"state": CANNOT, "detail": "/health did not answer"}
    sh = _shard_count(body)
    if sh is None and _is_an_app_in_front(body):
        for other in DOORS:
            if other.rstrip("/") == host.rstrip("/"):
                continue
            there = _shard_count(_get(other, "/health")[1])
            if there is not None:
                return {"state": CANNOT, "detail": (
                    f"this door is an app in front of the engine and holds no shards; the engine "
                    f"counts its handles at {other} (open {there.get('open')}, peak "
                    f"{there.get('peak')}) — read there, not a pass here")}
        return {"state": BROKEN, "detail": "this door holds no shards and no door the watchman "
                                           "knows reports the engine's — the leak would be "
                                           "invisible again"}
    if sh is None:
        return {"state": BROKEN, "detail": "/health no longer reports shard handles — the leak "
                                           "would be invisible again"}
    open_now, peak = int(sh.get("open", 0)), int(sh.get("peak", 0))
    if open_now > 200:
        return {"state": BROKEN, "detail": f"{open_now} shard handles open (peak {peak}) — "
                                           f"climbing toward the 2026-08-01 outage"}
    return {"state": HOLDS, "detail": f"open {open_now}, peak {peak}, "
                                      f"lifetime {sh.get('opened_total')}"}


def check_a_miss_stays_a_miss(host: str) -> dict:
    """2026-08-01: `what is Mahavira` returned Marcus Aurelius, because the matcher ORed every
    token including "what" and "is". A gap rendered as an answer, and the want never recorded."""
    code, body, _ = _get(host, "/search?q=what+is+" + NONSENSE)
    if code != 200 or not isinstance(body, dict):
        return {"state": CANNOT, "detail": f"/search answered {code}"}
    if body.get("count"):
        titles = [c.get("title") for c in (body.get("results") or [])[:2]]
        return {"state": BROKEN, "detail": f"a nonsense question returned {body['count']} "
                                           f"result(s): {titles} — junk is being served as an answer"}
    return {"state": HOLDS, "detail": "a question about nothing returns nothing"}


def check_the_ceiling_is_announced(host: str) -> dict:
    """2026-08-01: limit=10^9 returned 1.67 MB in 5.1s for a 200-byte request. Capped at 200 —
    and a cap that does not report itself reads as 'that was all of them'."""
    code, body, size = _get(host, "/search?q=grace&limit=1000000000")
    if code != 200 or not isinstance(body, dict):
        return {"state": CANNOT, "detail": f"/search answered {code}"}
    n = len(body.get("results") or [])
    if n > 200:
        return {"state": BROKEN, "detail": f"no ceiling: {n} results, {size:,} bytes"}
    if not body.get("limit_capped"):
        return {"state": BROKEN, "detail": "capped silently — the caller is not told"}
    return {"state": HOLDS, "detail": f"{n} results, capped and announced ({size:,} bytes)"}


def check_both_doors_expand(host: str) -> dict:
    """2026-08-01: /ask ran the tortoise and /search did not, so the same question got two
    different answers — and the deaf door was the one agents use."""
    code, body, _ = _get(host, "/search?q=" + NONSENSE, timeout=90)
    if code != 200 or not isinstance(body, dict):
        return {"state": CANNOT, "detail": f"/search answered {code}"}
    ex = body.get("expanded")
    if not isinstance(ex, dict):
        return {"state": BROKEN, "detail": "a miss on /search did not reach the slow lane at all "
                                           "— no `expanded` in the answer"}
    if ex.get("status") not in ("acquired", "nothing_found", "queued"):
        return {"state": BROKEN, "detail": f"unknown expansion status {ex.get('status')!r}"}
    return {"state": HOLDS, "detail": f"the slow lane ran and said {ex.get('status')!r}"}


def check_the_agent_plane_withholds(host: str) -> dict:
    """2026-08-01: lifecycle_stage was hardcoded "public", so an agent's acquisition entered the
    shared keeping with no human ever seeing it — against the covenant's "ask before writes".

    THE FIRST VERSION OF THIS CHECK PASSED VACUOUSLY, which is worth recording because it is the
    exact fault this whole file is against. It searched a nonsense term, got `nothing_found` (as it
    always would), never reached the branch that tests withholding, and reported `ok` anyway — a
    green light over a path it had not touched.

    So it now tests the invariant against what is ACTUALLY HELD: take a card the review desk says
    is waiting, and confirm the public surface does not serve it. If nothing is held there is
    nothing to prove, and that is CANNOT_CHECK — not a pass.
    """
    code, body, _ = _get(host, "/curate/queue")
    if code != 200 or not isinstance(body, dict):
        return {"state": CANNOT, "detail": "the review desk did not answer"}
    held = [i for i in (body.get("items") or []) if i.get("kind") == "acquisition"]
    if not held:
        return {"state": CANNOT, "detail": "nothing is held right now — the withholding cannot be "
                                           "observed, so this is not a pass"}
    cid = held[0].get("card_id")
    code, card, _ = _get(host, "/card?id=" + str(cid))
    if code == 200 and isinstance(card, dict):
        c = card.get("card") if isinstance(card.get("card"), dict) else card
        if (c or {}).get("id") == cid and (c or {}).get("lifecycle_stage") not in (
                "public_review", None):
            return {"state": BROKEN, "detail": f"{cid} is on the review desk but the public card "
                                               f"door serves it as {c.get('lifecycle_stage')!r}"}
        if (c or {}).get("id") == cid:
            return {"state": BROKEN, "detail": f"{cid} is awaiting review and the public card door "
                                               f"serves it anyway"}
    return {"state": HOLDS, "detail": f"{len(held)} held; {cid} is not served publicly"}


def check_the_review_desk_is_reachable(host: str) -> dict:
    """2026-08-01: three acquisitions sat in public_review and /curate/queue reported zero. A hold
    with no door is a grave, not a wait."""
    code, body, _ = _get(host, "/curate/queue")
    if code != 200 or not isinstance(body, dict) or "items" not in body:
        return {"state": BROKEN, "detail": f"/curate/queue answered {code} — nobody can see what "
                                           f"is waiting"}
    n = int(body.get("count") or 0)
    kinds = {}
    for i in body.get("items") or []:
        kinds[i.get("kind") or "?"] = kinds.get(i.get("kind") or "?", 0) + 1
    return {"state": HOLDS, "detail": f"{n} waiting {kinds or ''}".strip()}


def check_no_tool_advertises_a_private_key(host: str) -> dict:
    """The sovereignty promise, in the one place an agent LEARNS from: a tool schema is
    documentation agents imitate. Resolved 2026-07-28; this keeps it resolved."""
    code, body, _ = _post(host, "/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    if code != 200 or not isinstance(body, dict):
        return {"state": CANNOT, "detail": f"tools/list answered {code}"}
    tools = ((body.get("result") or {}).get("tools")) or []
    bad = [t.get("name") for t in tools if "private_key" in json.dumps(t)]
    if bad:
        return {"state": BROKEN, "detail": f"{len(bad)} tool schema(s) advertise a private key: {bad}"}
    return {"state": HOLDS, "detail": f"{len(tools)} tools, none asking for a key"}


def check_the_door_does_not_500_on_nonsense(host: str) -> dict:
    """Our fault must not surface as the caller's problem. Four malformed shapes, one request each."""
    shapes = [("not json", "this is not json"),
              ("no method", json.dumps({"jsonrpc": "2.0", "id": 1})),
              ("unknown tool", json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                           "params": {"name": "nope", "arguments": {}}})),
              ("bad arg type", json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                           "params": {"name": "search",
                                                      "arguments": {"query": "x", "limit": "many"}}}))]
    bad = []
    for label, raw in shapes:
        req = urllib.request.Request(host.rstrip("/") + "/mcp", data=raw.encode(),
                                     headers={"content-type": "application/json",
                                              "accept": "application/json, text/event-stream"},
                                     method="POST")
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                if r.status >= 500:
                    bad.append(f"{label}->{r.status}")
        except urllib.error.HTTPError as e:
            if e.code >= 500:
                bad.append(f"{label}->{e.code}")
        except Exception as e:  # noqa: BLE001
            bad.append(f"{label}->{type(e).__name__}")
    if bad:
        return {"state": BROKEN, "detail": "the door failed on malformed input: " + ", ".join(bad)}
    return {"state": HOLDS, "detail": f"{len(shapes)} malformed shapes, no 5xx"}


CHECKS: List[Callable[[str], dict]] = [
    check_the_front_door_answers,
    check_proving_still_works,
    check_handles_are_not_accumulating,
    check_a_miss_stays_a_miss,
    check_the_ceiling_is_announced,
    check_both_doors_expand,
    check_the_agent_plane_withholds,
    check_the_review_desk_is_reachable,
    check_no_tool_advertises_a_private_key,
    check_the_door_does_not_500_on_nonsense,
]

# ── THE VERIFIER CORE'S DOOR (2026-12-07, plan item B2) ─────────────────────────────────────────
# api.narrowhighway.com is V3, the verifier core: the door a caller brings a claim to for a verdict, a
# worked trail and a seal. Until this date nothing walked it between deploys. Its only probes were the
# two scripts each ship ran by hand (14 cases and 13), so a red there could stand from one release to the
# next unseen. It answers /health, /verify and /seals, not search, the review desk or MCP, so it is walked
# with its own checks. EVERY REQUEST HERE ASKS ?seal=0: a probe never writes.
CORE_DOOR = "https://api.narrowhighway.com"


def _cal(tz: str, at: str, claimed) -> dict:
    return {"steps": [{"id": "c", "domain": "calendar_time", "spec": {"CAL_VERIFY": {
        "timezone": tz, "at_iso": at, "claimed_utc_offset_hours": claimed}}}]}


def _num(expr: str, claimed: str, **more) -> dict:
    return {"mode": "numeric", "params": {"numeric_expr": expr, "claimed_value": claimed, **more}}


def _fiber(spec: dict) -> dict:
    return {"steps": [{"id": "s", "domain": "photonics", "spec": {"PHOT_VERIFY": spec}}]}


# (what it is, the claim, the verdict the core gives it). The two scripts' cases, unchanged: the shipped
# releases were judged by them, and each pair holds a true claim beside the wrong one it must refuse.
CORE_CASES = [
    # 2026-11-29 (4fb6b23): a zone was read from the machine's own tz files, so one claim held where they
    # were installed and was INCOMPLETE where they were not; zones now come from one pinned release, and a
    # name that is not a zone (a path) is never opened
    ("New York in July is UTC-4", _cal("America/New_York", "2024-07-04T12:00:00", -4), "HOLDS"),
    ("New York in January is UTC-5", _cal("America/New_York", "2024-01-04T12:00:00", -5), "HOLDS"),
    ("New York in July is UTC-5 (wrong)", _cal("America/New_York", "2024-07-04T12:00:00", -5), "BROKEN"),
    ("Kolkata is UTC+5.5", _cal("Asia/Kolkata", "2024-07-04T12:00:00", 5.5), "HOLDS"),
    ("Buenos Aires is UTC-3", _cal("America/Argentina/Buenos_Aires", "2024-07-04T12:00:00", -3), "HOLDS"),
    ("Etc/GMT+5 is UTC-5", _cal("Etc/GMT+5", "2024-07-04T12:00:00", -5), "HOLDS"),
    ("a path given as a zone", _cal("../../etc/passwd", "2024-07-04T12:00:00", -4), "INCOMPLETE"),
    ("a zone that does not exist", _cal("Not/AZone", "2024-07-04T12:00:00", -4), "INCOMPLETE"),
    # 2026-11-28 (b1c2a5b): a window that was absolute below one could not refuse a tiny claim
    ("10**-400 is 1e-400", _num("10**-400", "1e-400"), "HOLDS"),
    ("10**-400 is 2e-400 (wrong)", _num("10**-400", "2e-400"), "BROKEN"),
    ("x - x is 1e-400 (wrong)", _num("x - x", "1e-400", variables=["x"]), "BROKEN"),
    ("0.1 + 0.2 - 0.3 is 0", _num("0.1+0.2-0.3", "0"), "HOLDS"),
    ("an LC circuit, 10 uH and 100 pF, resonates at 5.0329 MHz",
     _num("1/(2*pi*sqrt(10e-6*100e-12))/1e6", "5.03292121044"), "HOLDS"),
    ("a shunt capacitor of 300 pF (wrong)", _num("1/(2*pi*14.2e6*50/sqrt(3))*1e12", "300"), "BROKEN"),
    # 2026-11-30: the nine fiber and OTDR checks; an OTDR set to glass's index reads a hollow-core fiber wrong
    ("1 km of glass delays 4.8967 us", _fiber({"group_index": 1.468, "length_km": 1, "claimed_delay_s": 4.8967e-6}),
     "HOLDS"),
    ("1 km of glass delays 3.35 us (wrong)",
     _fiber({"group_index": 1.468, "length_km": 1, "claimed_delay_s": 3.35e-6}), "BROKEN"),
    ("hollow core cuts latency by 0.3168",
     _fiber({"group_index": 1.003, "reference_group_index": 1.468, "claimed_latency_reduction": 0.3168}), "HOLDS"),
    ("hollow core cuts latency by 0.47, the speed gain (wrong)",
     _fiber({"group_index": 1.003, "reference_group_index": 1.468, "claimed_latency_reduction": 0.47,
             "claimed_literal": "0.47"}), "BROKEN"),
    ("10 km warmed 20 C at 40 ps/km/C drifts 8000 ps",
     _fiber({"thermal_delay_coefficient_ps_per_km_c": 40, "length_km": 10, "temperature_change_c": 20,
             "claimed_delay_drift_ps": 8000}), "HOLDS"),
    ("a 0.5 um membrane of index 1.45 resonates at 1.05 um",
     _fiber({"membrane_thickness_m": 0.5e-6, "membrane_index": 1.45, "resonance_order": 1,
             "claimed_resonance_wavelength_m": 1.0500e-6, "claimed_literal": "1.05e-6"}), "HOLDS"),
    ("an OTDR set to glass's index on hollow core (wrong)",
     _fiber({"otdr_round_trip_s": 2 * 10000 * 1.003 / 299792458, "group_index": 1.468, "claimed_distance_m": 10000}),
     "BROKEN"),
    ("a 10 ns pulse in glass resolves 1.021 m",
     _fiber({"otdr_pulse_width_s": 10e-9, "group_index": 1.468, "claimed_resolution_m": 1.02109,
             "claimed_literal": "1.02109"}), "HOLDS"),
    ("1 kHz in glass reaches 102.1 km",
     _fiber({"otdr_repetition_hz": 1000, "group_index": 1.468, "claimed_range_m": 102109,
             "claimed_literal": "102109"}), "HOLDS"),
    ("+15.3 and -14.7 dB average to a 0.30 dB event",
     _fiber({"otdr_loss_a_to_b_db": 15.3, "otdr_loss_b_to_a_db": -14.7, "claimed_event_loss_db": 0.30}), "HOLDS"),
    ("one direction read as the event, 15.3 dB (wrong)",
     _fiber({"otdr_loss_a_to_b_db": 15.3, "otdr_loss_b_to_a_db": -14.7, "claimed_event_loss_db": 15.3}), "BROKEN"),
    ("-80 dB backscatter, 10 ns, 1 dB peak: reflectance -72.329 dB",
     _fiber({"otdr_backscatter_db_1ns": -80, "otdr_pulse_width_s": 10e-9, "otdr_peak_height_db": 1,
             "claimed_reflectance_db": -72.329}), "HOLDS"),
    ("the reflectance without its -1 (wrong)",
     _fiber({"otdr_backscatter_db_1ns": -80, "otdr_pulse_width_s": 10e-9, "otdr_peak_height_db": 1,
             "claimed_reflectance_db": -68.0}), "BROKEN"),
]


def check_the_core_answers(host: str) -> dict:
    """The floor under the core's other checks, as for the faces: if /health does not answer, nothing
    below means anything. The core's /health says only that it is up."""
    code, body, _ = _get(host, "/health")
    if code != 200 or not isinstance(body, dict) or body.get("ok") is not True:
        return {"state": BROKEN, "detail": f"/health answered {code} {str(body)[:80] if body else ''}".strip()}
    return {"state": HOLDS, "detail": "/health answers ok"}


def check_the_core_judges_its_known_cases(host: str) -> dict:
    """2026-12-07, plan item B2: nothing probed the public /verify between deploys. These are the cases the
    releases of 2026-11-28 to 2026-12-07 were shipped on, each with the verdict it was shipped with. A
    verdict that moves is BROKEN: a true claim refused, or a wrong one let through, is the defect itself."""
    wrong, unread = [], []
    for what, body, want in CORE_CASES:
        code, got, _ = _post(host, "/verify?seal=0", body)
        if code != 200 or not isinstance(got, dict):
            unread.append(f"{what}: HTTP {code}")
            continue
        if got.get("verdict") != want:
            wrong.append(f"{what}: {got.get('verdict')}, shipped {want}")
    if wrong:
        return {"state": BROKEN, "detail": f"{len(wrong)} of {len(CORE_CASES)} moved: " + "; ".join(wrong[:3])}
    if unread:
        return {"state": BROKEN, "detail": f"{len(unread)} of {len(CORE_CASES)} not answered: " + "; ".join(unread[:3])}
    return {"state": HOLDS, "detail": f"{len(CORE_CASES)} of {len(CORE_CASES)} as shipped"}


def check_a_probe_that_asks_for_no_seal_gets_none(host: str) -> dict:
    """2026-11-02: a probe never writes. A seal is permanent and public, so every probe asks ?seal=0, and
    the watchman runs hourly: a door that sealed anyway would fill the public record with the watchman's
    own claims, one each hour."""
    code, got, _ = _post(host, "/verify?seal=0", CORE_CASES[0][1])
    if code != 200 or not isinstance(got, dict):
        return {"state": CANNOT, "detail": f"/verify answered {code}"}
    seal = got.get("seal")
    if isinstance(seal, dict) and seal.get("content_hash"):
        return {"state": BROKEN, "detail": f"asked ?seal=0 and was sealed: {seal.get('content_hash')[:16]}"}
    return {"state": HOLDS, "detail": "asked ?seal=0: no seal"}


def check_two_forms_in_one_call_are_refused(host: str) -> dict:
    """2026-12-07 (b9540f4): a call that sent both a plain claim and steps was answered as one form alone,
    so a false claim sent beside a true step read HOLDS. Such a call is now refused unanswered
    (INVALID_SPEC, HTTP 400). A HOLDS here is the defect back; any other 2xx is a verdict on half the call."""
    body = {"claim": "2 + 2 = 5", **_cal("America/New_York", "2024-07-04T12:00:00", -4)}
    code, got, _ = _post(host, "/verify?seal=0", body)
    if code == 400:
        return {"state": HOLDS, "detail": "claim and steps together: refused (400)"}
    if code == 200 and isinstance(got, dict):
        return {"state": BROKEN, "detail": f"claim and steps together were answered {got.get('verdict')}: "
                                           f"half the call was judged"}
    if code == 0 or code >= 500:
        return {"state": CANNOT, "detail": f"/verify answered {code}"}
    return {"state": BROKEN, "detail": f"answered {code}, not the 400 that refuses it"}


def check_the_core_does_not_500_on_nonsense(host: str) -> dict:
    """Our fault must not surface as the caller's problem, on the core's door as on the faces'. Malformed
    bodies, one request each: each is the caller's to fix, so a 4xx, never a 5xx."""
    shapes = [("not json", b"this is not json"),
              ("a list", b"[1, 2, 3]"),
              ("steps as a string", json.dumps({"steps": "c"}).encode())]
    bad = []
    for label, raw in shapes:
        req = urllib.request.Request(host.rstrip("/") + "/verify?seal=0", data=raw,
                                     headers={"content-type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                if r.status >= 500:
                    bad.append(f"{label}->{r.status}")
        except urllib.error.HTTPError as e:
            if e.code >= 500:
                bad.append(f"{label}->{e.code}")
        except Exception as e:  # noqa: BLE001
            bad.append(f"{label}->{type(e).__name__}")
    if bad:
        return {"state": BROKEN, "detail": "the core failed on malformed input: " + ", ".join(bad)}
    return {"state": HOLDS, "detail": f"{len(shapes)} malformed bodies, no 5xx"}


CORE_CHECKS: List[Callable[[str], dict]] = [
    check_the_core_answers,
    check_the_core_judges_its_known_cases,
    check_a_probe_that_asks_for_no_seal_gets_none,
    check_two_forms_in_one_call_are_refused,
    check_the_core_does_not_500_on_nonsense,
]


def _checks_for(host: str) -> List[Callable[[str], dict]]:
    """The core's door gets the core's checks; every other door is a face, and gets the faces' checks."""
    return CORE_CHECKS if host.rstrip("/") == CORE_DOOR else CHECKS


def watch(host: str) -> Dict[str, Any]:
    results, crashed = [], []
    checks = _checks_for(host)
    for fn in checks:
        t0 = time.time()
        try:
            r = fn(host)
        except Exception as e:  # noqa: BLE001 — a crashed check is a hole in the coverage
            crashed.append(f"{fn.__name__}: {type(e).__name__}: {e}")
            continue
        r["check"] = fn.__name__.removeprefix("check_").replace("_", " ")
        r["secs"] = round(time.time() - t0, 2)
        results.append(r)
    counts = {s: sum(1 for r in results if r["state"] == s) for s in (HOLDS, BROKEN, CANNOT)}
    return {"host": host, "at": int(time.time()), "ran": len(results), "planned": len(checks),
            "crashed": crashed, "counts": counts, "checks": results}


def walk(host: str, record: str = "") -> int:
    """Walk ONE door, print what was found, write its record.
    0 nothing broken · 1 broken · 2 refused to report."""
    print(f"THE WATCHMAN — {host}")
    print(f"  {len(_checks_for(host))} live checks, each one a defect that actually happened\n")
    rep = watch(host)

    # THE COVERAGE GATE, on the watchman itself. A tidy table over a subset is worse than nothing.
    if rep["crashed"]:
        print(f"REFUSING TO REPORT — {rep['ran']} of {rep['planned']} checks ran, "
              f"{len(rep['crashed'])} crashed:")
        for c in rep["crashed"]:
            print(f"    {c}")
        return 2

    width = max(len(r["check"]) for r in rep["checks"])
    for r in rep["checks"]:
        mark = {HOLDS: "  ok  ", BROKEN: " BROKEN", CANNOT: "  ??  "}[r["state"]]
        print(f"  {mark}  {r['check']:<{width}}  {r['detail']}")

    c = rep["counts"]
    print(f"\n  {c[HOLDS]} hold · {c[BROKEN]} broken · {c[CANNOT]} could not be checked "
          f"({rep['ran']}/{rep['planned']} ran)")

    if record:
        p = record
        os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(rep, fh, ensure_ascii=False, indent=1)
        # One line per run, so DRIFT is visible over time rather than only the latest snapshot.
        with open(os.path.join(os.path.dirname(p) or ".", "watch_history.jsonl"), "a",
                  encoding="utf-8") as fh:
            fh.write(json.dumps({"at": rep["at"], "host": rep["host"], **rep["counts"],
                                 "broken": [r["check"] for r in rep["checks"]
                                            if r["state"] == BROKEN]}, ensure_ascii=False) + "\n")
        print(f"  record -> {p}")

    # CANNOT_CHECK is not a failure. Only a broken invariant is.
    return 1 if c[BROKEN] else 0


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", action="append", default=None,
                    help="a door to walk; repeat it for more. Default: every door in DOORS")
    ap.add_argument("--json", action="append", default=None,
                    help="write that door's record here (and append to history); one per door, "
                         "in the same order")
    args = ap.parse_args(argv)
    hosts = args.host or list(DOORS)
    records = args.json or []
    if records and len(records) != len(hosts):
        ap.error(f"{len(records)} --json for {len(hosts)} door(s): give one record per door, or none")

    # EVERY DOOR IS WALKED, WHATEVER THE DOOR BEFORE IT SAID. The timer ran one command per door,
    # and systemd does not start a oneshot's next command after one fails — so in every hour .com
    # was red, .org was not walked at all. The history file counts it: .org is short of .com by 5
    # walks in August 2026, 184 in September, 610 in October and 718 in November, and each of
    # those is that month's count of red .com hours, exactly. The watchman went blind to one door
    # in just the hours it had found something wrong with the other. So the doors are walked HERE,
    # in one process, each in its own guard; the exit code is the worst any door gave.
    codes = []
    for i, host in enumerate(hosts):
        if i:
            print()
        try:
            codes.append(walk(host, records[i] if records else ""))
        except Exception as e:  # noqa: BLE001 — one door's walk falling over must not hide the next
            print(f"REFUSING TO REPORT — the walk of {host} fell over: {type(e).__name__}: {e}")
            codes.append(2)
    if len(hosts) > 1:
        # Exit 0 means NOTHING BROKEN, which is not the same as everything holding: a check that
        # could not run leaves the code at 0. The line said "holds" for a door with one such check
        # on the day it first had one (2026-12-01) — three states told as two, in the last line a
        # reader sees and the one the hive copies into its log.
        said = {0: "nothing broken", 1: "BROKEN", 2: "NOT REPORTED"}
        print("\n  " + " · ".join(f"{h} {said[c]}" for h, c in zip(hosts, codes)))
    return max(codes)


if __name__ == "__main__":
    sys.exit(main())
