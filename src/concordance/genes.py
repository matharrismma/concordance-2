"""The two open genetic trees, by branch name: the father's line (the Y, YFull) and the mother's line (mitochondrial, mitoLEAF).

A person's DNA file is read in their own browser (site/genes.js) and never comes here. What may come here is a branch name
a family chose to keep. This module knows which names are branches, and how two branches stand to each other.

The trees are site/genes/*.json.gz, built by tools/build_gene_trees.py. Read once, on first use. Stdlib only.
"""
from __future__ import annotations

import gzip
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

SITE = Path(__file__).resolve().parents[2] / "site" / "genes"
STRANDS = {"y": {"label": "father's line", "tree": "YFull YTree"}, "mt": {"label": "mother's line", "tree": "mitoLEAF"}}
_PLAIN = re.compile(r"(?:^| )\d+[ACGT][ACGT]$")


class _Tree:
    """One tree held small: names, parents, ages and how many plain mutations each branch adds."""

    def __init__(self, strand: str):
        raw = json.loads(gzip.decompress((SITE / f"{strand}.json.gz").read_bytes()))
        self.version: str = raw["version"]
        self.name: List[str] = raw["n"]
        self.up: List[int] = raw["p"]
        self.shared: List[int] = raw.get("t") or [0] * len(self.name)
        self.adds = [sum(1 for m in s.split(",") if _PLAIN.search(m)) if s else 0 for s in raw["m"]] if strand == "mt" else []
        self.row = {n.upper(): i for i, n in enumerate(self.name)}

    def path(self, i: int) -> List[int]:
        out = []
        while i >= 0:
            out.append(i)
            i = self.up[i]
        return out[::-1]


@lru_cache(maxsize=2)
def tree(strand: str) -> _Tree:
    return _Tree(strand)


def branch(strand: str, name: Any) -> Optional[str]:
    """The branch's own spelling, or None when the tree has no such branch."""
    t = tree(strand)
    i = t.row.get(str(name or "").strip().upper())
    return None if i is None else t.name[i]


def compare(strand: str, a: str, b: str) -> Dict[str, Any]:
    """Where two branches part. `same`: one lies on the way to the other, so nothing sets them apart. `years`: how long ago
    the latest father shared by both sides lived, by the tree's own estimate (0 when it gives none). `apart`: on the mother's
    line, how many mutations lie between them."""
    t = tree(strand)
    pa, pb = t.path(t.row[a.upper()]), t.path(t.row[b.upper()])
    k = 0
    while k < len(pa) and k < len(pb) and pa[k] == pb[k]:
        k += 1
    meet = pa[k - 1]
    return {"meet": t.name[meet], "same": k in (len(pa), len(pb)), "years": t.shared[meet],
            "apart": sum(t.adds[i] for i in pa[k:] + pb[k:]) if t.adds else 0}
