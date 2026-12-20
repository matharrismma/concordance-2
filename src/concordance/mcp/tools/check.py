"""CHECK: bring a claim, get the verdict, the worked trail and the seal."""
from __future__ import annotations

from typing import Any

from ... import cas
from ...derivation import answer
from . import Call, no_private_key, tool


@tool("verify")
def verify(args: dict, call: Call) -> Any:
    claim = str(args.get("claim") or "").strip()
    if claim and not isinstance(args.get("steps"), list) and not args.get("mode"):
        # THE PLAIN-CLAIM DOOR, on the agent plane (2026-10-02). POST /verify has taken a plain-
        # language `claim` since 2026-09-05; this tool did not — yet the house ending's own step
        # after find_verifier/audit/lookup hands `verify` exactly that ("verify it through
        # <domain>" with {claim, domain}), so the one step was not executable as given. Same
        # path as the web twin: the airlock de-identifies the claim (a claim that cannot be
        # de-identified is QUARANTINED, never sent), the auditor FINDS the checkable claim(s),
        # the derivation verifies them, one seal is attached. The result keeps the derivation
        # shape (verdict, trail, seal) so a reader of `verify` reads one shape, and adds the
        # per-claim checks. `domain` is a hint from find_verifier, recorded, never trusted to
        # pick the verifier — the extractors decide, or the verdict is INCOMPLETE.
        from ... import audit as _audit
        from ... import airlock as _airlock
        seal_on = args.get("seal", True) is not False
        passage = _airlock.through(claim, lambda skel: _audit.audit(skel, call.config, seal=seal_on), minimal=True)
        if passage.leaked:
            return {"verdict": "QUARANTINE", "claim": claim, "claims_found": 0, "trail": [], "seal": None,
                    "generated": False,
                    "note": ("The claim could not be de-identified safely, so nothing was sent to the "
                             "verifier and nothing was sealed — strip the personal details and try again.")}
        ar = passage.result if isinstance(passage.result, dict) else {}
        results = ar.get("results") or []
        trail = [{"id": f"a{i + 1}", "domain": c.get("domain"), "status": c.get("status"),
                  "detail": c.get("detail", ""), "claim": c.get("claim")} for i, c in enumerate(results)]
        verdict = str(ar.get("verdict") or "")
        out = {"verdict": "INCOMPLETE" if verdict == "NOTHING_TO_CHECK" else verdict,
               "claim": claim, "claims_found": ar.get("claims_found", 0), "held": ar.get("held", 0),
               "broken": ar.get("broken", 0), "unchecked": ar.get("unchecked", 0),
               "checks": [{"claim": c.get("claim"), "verdict": c.get("status"), "domain": c.get("domain"),
                           "detail": c.get("detail")} for c in results],
               "trail": trail, "seal": ar.get("seal") if isinstance(ar.get("seal"), dict) else None,
               "coverage": ar.get("coverage"),
               "generated": False, "note": ar.get("note", "")}
        if args.get("domain"):
            out["domain_hint"] = str(args["domain"])
        governed = ((ar.get("coverage") or {}).get("governed") or []) if isinstance(ar.get("coverage"), dict) else []
        if out["verdict"] == "INCOMPLETE" and governed:
            # 2026-10-08 (the failure report C2): every checkable claim here is governed — a negation, a reported
            # belief or a condition in its sentence — so it was DECLINED, not checked as asserted.
            out["gap_at"] = claim
            out["means"] = ("every checkable claim in these words is governed by a negation, a reported belief or a "
                            "condition (see coverage.governed), so it was declined rather than checked as if "
                            "asserted; this says NOTHING about whether the bare claim is true. State the bare "
                            "claim to check it.")
        elif out["verdict"] == "INCOMPLETE":
            out["gap_at"] = claim
            out["means"] = ("no deterministic extractor recognized a checkable claim in these words; this says "
                            "NOTHING about whether the claim is true. State it as a number with its unit, or "
                            "bring the domain's packet as steps=[{id, domain, spec}].")
            from ... import factfind as _ff         # R5: a found fact / on-subject cards / a want offered
            try:
                out.update(_ff.verify_fallback(claim))
            except Exception:  # noqa: BLE001 — the find is a bonus; never break the verdict
                pass
            if out.get("status"):                        # THE STATUS DOOR (2026-11-25): the stick's reading, cited
                out["means"] = ("no deterministic extractor recognized a checkable claim in these words, so there is no "
                                "computed verdict; the library charts this question on a tick stick, and `status` holds "
                                "the stick's own reading - CITED, not a verdict, and it does not judge these words.")
            if out.get("structured"):                    # H7 (2026-10-08): the words carry a number — a template, not a dead end
                out["means"] = ("no deterministic extractor recognized a checkable claim in these words; this says "
                                "NOTHING about whether the claim is true. `structured` holds a template for the "
                                "structured form — edit it and send it as {mode, params}, or bring the domain's packet "
                                "as steps=[{id, domain, spec}] (find_verifier names it).")
        return out
    if isinstance(args.get("steps"), list):
        if not all(isinstance(s, dict) for s in args["steps"]):
            return {"error": "each step is an object: {id, domain, spec}"}
        res = answer(args["steps"])
        dom = str(args["steps"][0].get("domain") or "mathematics") if args["steps"] else "mathematics"
    else:
        res = answer([{"id": "b", "domain": "mathematics",
                       "spec": {"mode": args.get("mode"), "params": args.get("params", {})}}])
        dom = "mathematics"
    if res["verdict"] == "SCHEMA_ERROR":        # nothing was checked, so there is nothing to seal
        return res
    # Agents get a receipt too: a re-checkable seal, not just a verdict. seal:false opts out.
    from ... import receipts
    return receipts.attach(res, config=call.config, domain=dom, enabled=args.get("seal", True) is not False)


@tool("audit")
def audit(args: dict, call: Call) -> Any:
    from ... import audit as _audit  # the document-level coverage report
    return _audit.audit(args.get("text", ""), call.config, seal=args.get("seal", True) is not False)


@tool("seal_fetch")
def seal_fetch(args: dict, call: Call) -> Any:
    h = args.get("hash", "")
    rec = cas.fetch(h)
    if rec is None:
        rec = cas.fetch_engine(h)              # a seal the engine made lives in the engine's store
    return rec if rec is not None else {"error": "seal not found"}


@tool("redact")
def redact(args: dict, call: Call) -> Any:
    from ... import redact as _redact  # the strip-context-then-reapply gateway
    clean, mapping = _redact.redact(args.get("text", ""))
    return {"clean": clean, "mapping": mapping, "count": len(mapping)}


@tool("report")
def report(args: dict, call: Call) -> Any:
    from ... import moderation as _mod
    if args.get("private_key"):
        return no_private_key("report")
    return _mod.report(str(args.get("kind") or ""), str(args.get("target_id") or ""),
                       str(args.get("reason") or ""),
                       note=str(args.get("note") or ""),
                       fields=args.get("fields") if isinstance(args.get("fields"), dict) else None,
                       signature=str(args.get("signature") or ""))


@tool("attest_record")
def attest_record(args: dict, call: Call) -> Any:
    from ... import attest as _attest
    if args.get("private_key"):
        return no_private_key("attest_record")
    return _attest.bear_witness(str(args.get("content_hash") or ""),
                                args.get("attestation") or {})


@tool("witnesses")
def witnesses(args: dict, call: Call) -> Any:
    from ... import attest as _attest
    return _attest.witnesses(str(args.get("content_hash") or ""))


@tool("witness_profession")
def witness_profession(args: dict, call: Call) -> Any:
    from ... import professions as _prof
    if args.get("private_key"):
        return no_private_key("witness_profession")
    return _prof.witness(str(args.get("content_hash") or ""), args.get("attestation") or {})


@tool("profession")
def profession(args: dict, call: Call) -> Any:
    from ... import professions as _prof
    h = str(args.get("content_hash") or "").strip()
    return _prof.profession(h) if h else _prof.profession(_prof.ensure_root())


@tool("candidate_commit")
def candidate_commit(args: dict, call: Call) -> Any:
    from ... import candidates as _cand
    try:
        cs = _cand.create_set(str(args.get("query") or ""),
                              args.get("candidates") or [],
                              generator=str(args.get("generator") or ""),
                              generation_method=str(args.get("generation_method") or ""),
                              prompt=(str(args["prompt"]) if args.get("prompt") else None))
        _cand.commit(cs)
    except ValueError as e:
        return {"error": str(e)}   # typed by the envelope; messages say what is missing
    # Seal the commitment NOW, while no evaluation exists anywhere — the durable anchor a
    # later narrowing receipt must match, so an omitted candidate has nowhere to hide.
    anchor = {"kind": "candidate_commitment",
              "candidate_set_id": cs["candidate_set_id"],
              "commitment": cs["commitment"], "query_hash": cs["query_hash"],
              "generator": cs["generator"],
              "generation_method": cs["generation_method"],
              "prompt_hash": cs["prompt_hash"]}
    try:
        anchor_hash = cas.store(anchor)
    except Exception:  # noqa: BLE001 — the commitment stands in the set; the anchor is durability
        anchor_hash = None
    out = dict(cs)
    out["candidates"] = [dict(c) for c in cs["candidates"]]  # tuple -> list for transport
    out["commitment_seal"] = anchor_hash
    return out


@tool("candidate_narrow")
def candidate_narrow(args: dict, call: Call) -> Any:
    from ... import candidates as _cand
    cset = args.get("cset")
    if not isinstance(cset, dict):
        return {"error": "cset required — the committed set exactly as candidate_commit "
                         "returned it"}
    cset = dict(cset)
    cset.pop("commitment_seal", None)   # transport metadata, not membership
    try:
        _cand.route(cset)               # fixed pre-registered policy — never a caller choice
        trace = _cand.narrow(cset, call.config)
    except ValueError as e:
        return {"error": str(e)}
    sealed = _cand.receipt(cset, call.config)
    sealed.pop("record", None)          # the set below IS the record; do not ship it twice
    return {"cset": dict(cset, candidates=[dict(c) for c in cset["candidates"]]),
            "trace": trace, "receipt": sealed}


@tool("candidate_get")
def candidate_get(args: dict, call: Call) -> Any:
    rec = cas.fetch(str(args.get("hash") or ""))
    if rec is None:
        return {"error": "no seal under that hash"}
    if rec.get("kind") not in ("candidate_set", "candidate_commitment"):
        return {"error": "no seal of a candidate kind under that hash — seal_fetch serves "
                         "generic seals"}
    return rec


@tool("manufacture")
def manufacture(args: dict, call: Call) -> Any:
    from ... import manufacture as _mfg
    claim = str(args.get("claim") or "")
    calc = args.get("calc")
    if not isinstance(calc, dict) or not calc:
        return {"error": "calc required — a non-empty MFG_VERIFY spec object"}
    disp = str(args["disposition"]) if args.get("disposition") else None
    return _mfg.manufacture(claim, calc, disposition=disp, config=call.config)


@tool("kernel")
def kernel(args: dict, call: Call) -> Any:
    from ... import kernel as _kernel       # the law, never gated — you must be able to read it
    return _kernel.doctrine()


@tool("kernel_gate")
def kernel_gate(args: dict, call: Call) -> Any:
    from ... import kernel as _kernel
    art = args.get("artifact")
    if not isinstance(art, dict):
        return {"error": "artifact must be an object (the thing entering or changing state)"}
    rec = _kernel.gate(
        art,
        entered_as=str(args.get("entered_as") or ""),
        authority_in=str(args.get("authority_in") or "quarantined"),
        kind_hint=str(args.get("kind_hint") or ""),
        evidence=args.get("evidence"),
        witness=args.get("witness"),
        author=args.get("author"),
        contradicts=bool(args.get("contradicts")),
        error=args.get("error"),
        wait_satisfied=bool(args.get("wait_satisfied", True)),
        in_kind_checked=bool(args.get("in_kind_checked", False)),
        content=str(args.get("content") or ""),
    )
    return {"record": rec.to_dict(), "generated": False}


@tool("find_verifier")
def find_verifier(args: dict, call: Call) -> Any:
    from ... import domain_resolver as _dr  # deterministic claim->domain resolver (no model)
    return _dr.find(str(args.get("query") or ""), call.config.surface)


@tool("self_attest")
def self_attest(args: dict, call: Call) -> Any:
    from ... import badges
    return badges.self_attest(str(args.get("subject_id") or ""),
                              str(args.get("statement") or ""), study=args.get("study"))


@tool("resolve")
def resolve(args: dict, call: Call) -> Any:
    from ...verifiers import scripture
    return scripture.resolve_ref(args.get("ref", ""))
