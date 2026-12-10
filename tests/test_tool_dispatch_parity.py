"""Every tool the catalog lists has a function that answers it, and every one that is answered is listed (issue #2).

A tool is three entries: its schema (mcp/catalog.py), its door and profile (tool_registry.py) and its function
(mcp/tools/). Executes no tool. Runs under pytest OR directly.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from concordance.config import EngineConfig  # noqa: E402
import pytest  # noqa: E402

from concordance.mcp import server  # noqa: E402
from concordance.mcp.tools import tool  # noqa: E402


def _catalog_names() -> set:
    names = set()
    for surface in ("secular", "witness"):
        for t in server._tools_for(EngineConfig(surface), gate_open=True):
            names.add(t["name"])
    return names


def test_every_catalog_tool_has_a_dispatch_handler():
    listed, answered = _catalog_names(), set(server.TOOLS)
    assert listed == answered, f"listed, not answered: {sorted(listed - answered)}; answered, not listed: {sorted(answered - listed)}"


def test_a_tool_is_answered_in_one_place():
    with pytest.raises(ValueError, match="answered twice"):
        tool("verify")(lambda args, call: None)


def test_catalog_matches_the_single_registry():
    """The other half of issue #2: the single tool registry (concordance.tool_registry) is the source
    of every tool's verb/kind/profile/capability, and `doors`/`PROFILES`/counts derive from it. This
    pins catalog <-> registry: a tool in the catalog with no registry entry has no verb/kind/profile
    (it would vanish from the doors and escape profile review); a registry entry with no catalog tool
    is a phantom. So adding a tool is one registry entry + its schema + its handler — all three checked
    against each other here and above, never silent drift."""
    from concordance import tool_registry
    catalog = _catalog_names()
    reg = set(tool_registry.NAMES)
    assert catalog == reg, (f"catalog-but-not-in-registry: {sorted(catalog - reg)}; "
                            f"registry-but-not-in-catalog: {sorted(reg - catalog)}")


if __name__ == "__main__":
    test_every_catalog_tool_has_a_dispatch_handler()
    print("ok — every catalog tool has a dispatch handler")
