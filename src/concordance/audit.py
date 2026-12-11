"""What a plain text claims, and what of it was checked. The reading is concordance-core's (concordance_core/audit.py);
the receipt for what it found is this engine's own."""
from __future__ import annotations

from typing import Any, Dict

from concordance_core import audit as _core
from concordance_core.audit import COMBINATORICS_NOTATION_RE, compose_uses, extract, looks_arithmetic, structured_hint

from . import receipts, verifiers  # noqa: F401 - verifiers hands the core this engine's library and data


def audit(text: str, config, seal: bool = True, index: bool = True, card: bool = True) -> Dict[str, Any]:
    return _core.audit(text, config, seal=seal, index=index, card=card, attach=receipts.attach)


__all__ = ["COMBINATORICS_NOTATION_RE", "audit", "compose_uses", "extract", "looks_arithmetic", "structured_hint"]
