"""Which checks this engine runs.

The deterministic ones are concordance-core's (Concordance-V3), reached through its own register, VERIFIERS. The witness
ones (Scripture, doctrine, testimony) are this engine's, and run only where surface == "witness": a signpost, never a
verdict that mints HOLDS.

The core ships no text and no tables of ours, so both are handed to it here, once, before any check runs: the library
(core_library.py) and the data folder.
"""
from __future__ import annotations

import importlib
import os
from pathlib import Path
from types import ModuleType
from typing import Dict, List, Optional

from concordance_core import library as _library, verifiers as _core
from concordance_core.verifiers import VERIFIERS
from concordance_core.verifiers.base import (VerifierResult, VerifierStatus, claims_not_read, confirm, error, mismatch,
                                             na)

from ..core_library import TheLibrary

os.environ.setdefault("CONCORDANCE_DATA_DIR", str(Path(__file__).resolve().parents[3] / "data"))
_library.use(TheLibrary())

_P = __name__ + "."

WITNESS_VERIFIERS: Dict[str, str] = {
    "theology_doctrine": _P + "theology_doctrine", "theology": _P + "theology_doctrine",
    "doctrine": _P + "theology_doctrine", "scripture_doctrine": _P + "theology_doctrine",
    "witness": _P + "witness", "testimony": _P + "witness",
    "scripture": _P + "scripture", "scripture_anchors": _P + "scripture",
}


def _get_witness_module(domain: str) -> Optional[ModuleType]:
    path = WITNESS_VERIFIERS.get(domain)
    return importlib.import_module(path) if path else None


def run_for_domain(domain: str, packet, surface: str = "secular") -> List[VerifierResult]:
    """Every check there is for this domain, and on the witness surface this engine's own beside them. Any claim the
    packet makes that none of them read is named with their verdicts (claims_not_read)."""
    d = (domain or "").lower()
    ours = _get_witness_module(d) if surface == "witness" else None
    if ours is None:
        return _core.run_for_domain(d, packet)

    def read(p) -> List[VerifierResult]:
        theirs = _core._get_module(d)
        return (list(theirs.run(p)) if theirs else []) + list(ours.run(p))
    results = read(packet)
    return results + claims_not_read(f"{d}.every_claim", read, packet, results)


__all__ = [
    "VerifierResult", "VerifierStatus", "na", "confirm", "mismatch", "error",
    "run_for_domain", "VERIFIERS", "WITNESS_VERIFIERS",
]
