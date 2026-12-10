"""WALK: a situation in, one next step out."""
from __future__ import annotations

from typing import Any

from . import Call, tool


@tool("playbook_read")
def playbook_read(args: dict, call: Call) -> Any:
    from ... import playbook as _pb
    if args.get("id"):
        got = _pb.get(str(args["id"]))
        return got["entry"] if got.get("ok") else {"error": "no such entry"}
    return _pb.list_entries(status=str(args.get("status") or ""),
                            author=str(args.get("author") or ""),
                            limit=int(args.get("limit", 50) or 50))


@tool("ask")
def ask(args: dict, call: Call) -> Any:
    # The same front door a human walks through: ask.respond() classifies, answers in kind,
    # keeps crisis absolute, and reports whether this turn opened the Gate. handle() reads
    # `gate_open` off this result to remember the opening for the session — the flag is the
    # classifier's verdict, never the caller's assertion, so an agent cannot claim its way in.
    from ... import ask as _ask
    text = str(args.get("text") or "")
    if not text.strip():
        # the web twin (POST /ask) refuses an empty text with 400; the agent door silently
        # searched for nothing and answered "found nothing" (caught 2026-10-02 when a step
        # carried the wrong key). An empty ask is an error, not an answer.
        return {"error": "text required — what you are bringing, in your own words"}
    kind = _ask.classify(text)
    opened = _ask.gate_signal(text)
    # seal:false answers the same and mints nothing (2026-12-08, the desk's review): a person's page sends
    # it so a public receipt is kept only when they choose one. Omitted, ask seals as it always has.
    result = _ask.respond(text, call.config, gate_open=bool(call.voice_open or opened),
                          gate_just_opened=bool(opened and not call.voice_open),
                          seal=args.get("seal", True) is not False)
    if isinstance(result, dict):
        result.setdefault("kind", kind)
        result["gate_open"] = bool(call.voice_open or opened)
    return result


@tool("discern")
def discern(args: dict, call: Call) -> Any:
    # The proposal half of the engine, laid open: what KIND, the necessary claim, the structured
    # (domain, spec) the gate would verify, where it routes — and never a verdict. Crisis is
    # discerned first and routed to real people. Twin of `verify`: discern proposes, verify disposes.
    # served() wires the full WAY OF SEEING: the near witness (the owner's lens) AND the far witnesses (the
    # cloud — the wise men's craft + their verbatim PD words). It isn't just one man's seeing.
    from ... import discern as _discern
    return _discern.served(str(args.get("text") or ""))


@tool("parable")
def parable(args: dict, call: Call) -> Any:
    # The WALK door's final register: the one of Christ's parables whose shape fits the situation,
    # walked (meet -> the story verbatim -> his own turn -> one step). Found + cited; None -> honest
    # silence. The same register the HTTP /console attaches to any brought situation.
    from ... import parable as _parable
    text = str(args.get("text") or "")
    if not text.strip():
        return {"error": "text required — the situation, in your own words"}
    w = _parable.walk(text)
    if not w:
        return {"found": False, "note": ("no single parable fits this one — not every situation has "
                                         "one story. Bring it to `ask`, and the Word may meet it another way.")}
    return {"found": True, **w}


@tool("coach_subjects")
def coach_subjects(args: dict, call: Call) -> Any:
    from ... import coach  # the subjects available (read / mcguffey / aesop / …)
    return coach.subjects()


@tool("coach_overview")
def coach_overview(args: dict, call: Call) -> Any:
    from ... import coach  # find + present the curriculum; never generate, never grade
    return coach.overview(args.get("subject") or coach.DEFAULT_SUBJECT)


@tool("coach_unit")
def coach_unit(args: dict, call: Call) -> Any:
    from ... import coach
    return coach.unit(args.get("id", ""), args.get("subject") or coach.DEFAULT_SUBJECT)


@tool("coach_next")
def coach_next(args: dict, call: Call) -> Any:
    from ... import coach
    return coach.next_unit(args.get("after"), args.get("subject") or coach.DEFAULT_SUBJECT)


@tool("coach_recommend")
def coach_recommend(args: dict, call: Call) -> Any:
    from ... import coach
    return coach.recommend(args.get("completed") or [], args.get("subject") or coach.DEFAULT_SUBJECT)


@tool("coach_mastery")
def coach_mastery(args: dict, call: Call) -> Any:
    # Seal the HONEST integer count of completed units — same receipts path the endpoint uses.
    from ... import coach, receipts
    out = coach.mastery(args.get("completed") or [])
    m = coach.mastery_result(args.get("completed") or [])
    out["seal"] = receipts.attach(m["result"], config=call.config, domain="mathematics").get("seal")
    return out


@tool("coach_guidance")
def coach_guidance(args: dict, call: Call) -> Any:
    from ... import coach
    return coach.guidance()
