"""The checker's one door. Every claim this engine checks goes through here to concordance-core (Concordance-V3), which
works it out. The library, the doors and the receipts are this engine's; the verdict is the core's.

    verify_derivation(steps)     a worked derivation, or one claim: HOLDS, PARTIAL, BROKEN, INCOMPLETE or SYSTEM_ERROR,
                                 with the trail, and in `asks` each fact a check still needs
    verify(spec, domain)         the same, for one claim
    verify_domain(domain, spec)  one domain's packet, read on its own and reduced to a status
    answer(steps)                what a door says: the verdict, or SCHEMA_ERROR naming what to change where nothing was
                                 settled because the request used a name no check reads

BROKEN is a finding about the claim. SYSTEM_ERROR is a failure of ours and says nothing about it.
"""
from __future__ import annotations

from typing import Any, Dict, List

from concordance_core import cells, derivation as _core, schema
from concordance_core.derivation import _MATH_MODES, use_cells, verify_domain

from . import verifiers  # noqa: F401 - hands the core this engine's library and data before anything is checked

# What only the core's own doors and receipts read. It is left off, so an answer here, and a seal made from it, says
# what the caller asked and nothing about how the core keeps its books.
_THE_CORES_OWN = frozenset({"trace", "refutations", "trust", "halt", "memo", "_spec"})


def verify_derivation(steps: List[Dict[str, Any]]) -> Dict[str, Any]:
    out = {k: v for k, v in _core.verify_derivation(steps).items() if k not in _THE_CORES_OWN}
    out["trail"] = [{k: v for k, v in step.items() if k not in _THE_CORES_OWN} for step in out["trail"]]
    return out


def verify(spec: Dict[str, Any], domain: str = "mathematics") -> Dict[str, Any]:
    return verify_derivation([{"id": "b", "domain": domain, "spec": spec}])


def answer(steps: List[Dict[str, Any]]) -> Dict[str, Any]:
    out = verify_derivation(steps)
    return schema.refused(steps, out["verdict"]) or out


def warm() -> None:
    """Load what the checks import before the first request needs it. With cells on they hold it, and nothing loads here."""
    if cells.active() is None:
        _core.warm()


__all__ = ["_MATH_MODES", "answer", "use_cells", "verify", "verify_derivation", "verify_domain", "warm"]
