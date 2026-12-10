"""Every MCP tool: one function each, found by name in TOOLS. The modules are the five doors.

A tool's schema and description live in ../catalog.py, its door and profile in ../../tool_registry.py;
tests/test_tool_dispatch_parity.py holds the three to one list.
"""
from __future__ import annotations

from dataclasses import dataclass
from importlib import import_module
from typing import Any, Callable, Dict

from ...config import EngineConfig


@dataclass(frozen=True)
class Call:
    """Who is asking, beside the arguments. `voice_open` is the classifier's verdict that this caller is seeking,
    never the caller's own word; it decides how ask.py speaks to them, and no tool is withheld by it."""
    name: str
    config: EngineConfig
    voice_open: bool = False


TOOLS: Dict[str, Callable[[dict, Call], Any]] = {}


def tool(*names: str):
    def register(fn):
        for name in names:
            if name in TOOLS:
                raise ValueError(f"tool {name!r} is answered twice")
            TOOLS[name] = fn
        return fn
    return register


def no_private_key(tool: str) -> Dict[str, Any]:
    """The one refusal, in one place. No agent tool takes a private key.

    Contract §3: keys "are born on the device… the server holds only public keys". Until 2026-07-28
    three tool SCHEMAS advertised a `private_key` field — which is worse than merely accepting one,
    because a schema teaches an agent that handing over its key is the normal way to work here. The
    field is gone and the value is refused: the action still succeeds unsigned (for a badge, "the
    evidence, not the signature, is the badge"), and identity is bound afterward by signing the
    returned content_hash locally. Whoever holds the key does the signing — that is the whole point.
    """
    return {"error": (f"{tool} does not take a private key, and no tool here ever will. Your key is "
                      "what makes you sovereign; sending it would end that. Run this without it — "
                      "the action succeeds unsigned — then sign the returned content_hash with your "
                      "own key on your own machine to bind your identity to the record."),
            "sign_locally": True, "over": "content_hash"}


for _door in ("check", "find", "walk", "keep", "word"):
    import_module(f".{_door}", __name__)
