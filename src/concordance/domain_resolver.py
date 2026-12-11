"""Which check a plain claim should go to. The core reads the words (concordance_core/domain_resolver.py) and shows the
ones it matched; a near-tie asks and never guesses. This adds the two things that are this engine's: a cry for help is
never routed, and on the witness face, and only there, the words that name Scripture, doctrine and testimony."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Tuple

from concordance_core import domain_resolver as _core, schema

from .derivation import _MATH_MODES
from .verifiers import WITNESS_VERIFIERS

_SAID: Dict[str, Tuple[str, ...]] = {
    "scripture": ("verse", "verses", "passage", "chapter", "bible", "scripture", "scriptures", "book of",
                  "bible say", "bible says", "gospel", "psalm", "psalms", "epistle",
                  "old testament", "new testament", "genesis", "exodus", "matthew", "mark", "luke", "john",
                  "romans", "revelation"),
    "theology_doctrine": ("doctrine", "doctrines", "creed", "nicene", "trinity", "justification", "atonement",
                          "sanctification", "catechism", "orthodox", "orthodoxy", "heresy", "council",
                          "confession faith", "systematic theology"),
    "witness": ("testimony", "testify", "profession faith", "bear witness", "three witnesses", "witnesses",
                "attest", "attestation", "witnessed"),
}


@lru_cache(maxsize=1)
def _witness_words() -> _core.Index:
    return _core.index_of(WITNESS_VERIFIERS, _SAID, Path(__file__).resolve().parent / "verifiers")


def resolve_domain(text: str, k: int = 3, surface: str = "secular") -> Dict[str, Any]:
    from .ask import is_crisis
    said = (str(text) if text else "").strip()
    if said and is_crisis(said):
        return {"query": said, "crisis": True, "candidates": [], "decision": None, "ask": False,
                "reason": "crisis — real people first, never a verifier"}
    return _core.resolve_domain(said, k=k, more=_witness_words() if surface == "witness" else None)


def find(text: str, surface: str = "secular") -> Dict[str, Any]:
    """resolve_domain, and in `packets` what each candidate reads, so a caller has no name to guess: the key its spec
    goes under and the fields in it, or the modes for mathematics."""
    out = resolve_domain(text, surface=surface)
    out["packets"] = {}
    for domain in (c["domain"] for c in out["candidates"]):
        reads = schema.schema_for(domain)
        if domain == "mathematics":
            out["packets"][domain] = {"mode": sorted(_MATH_MODES), "params": "the mode's own; a wrong name is answered "
                                                                             "with the right ones"}
        elif reads.get("artifact_key"):
            key = reads["artifact_key"]
            out["packets"][domain] = {key: sorted(reads["packet"]["properties"][key]["properties"])}
    return out
