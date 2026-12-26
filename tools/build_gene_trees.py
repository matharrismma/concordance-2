"""Build the two open trees the genetic tree page reads: site/genes/y.json.gz and site/genes/mt.json.gz.

    python tools/build_gene_trees.py <a folder to download into>

Father's line: YFull YTree (CC BY 4.0), with the GRCh37 place of each mutation from Yleaf (GPL 3.0).
Mother's line: mitoLEAF (MPL 2.0), read against the rCRS reference (NC_012920.1), here from PhyloTree's release.
Files already in the folder are used as they are. Stdlib only.

What is written, one column per field and one row per branch, a parent always before its children:
  n name, p parent row, m mutations, and for the father's line f and t, years since the branch formed and since the
  latest father all its known men share. A mutation is "NAME/OTHER NAME 22739367TC" (place, before, after), or its name alone
  when its place is not known. On the mother's line it is "16129GA", or the source's own notation when it is not a plain
  change of one letter; those are shown and never used to place anybody.
"""
from __future__ import annotations

import gzip
import io
import json
import re
import sys
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Tuple

OUT = Path(__file__).resolve().parent.parent / "site" / "genes"
RAW = "https://raw.githubusercontent.com/"
FILES = {
    "ytree.json": RAW + "YFullTeam/YTree/master/current_tree.json",
    "ytree-version.txt": RAW + "YFullTeam/YTree/master/current_version.txt",
    "yleaf-hg19.txt": RAW + "genid/Yleaf/master/yleaf/data/hg19/new_positions.txt",
    "mitoleaf.json": RAW + "forensicgenomics/mitoLeaf/main/docs/data/tree.json",
    "mitoleaf-news.md": RAW + "forensicgenomics/mitoLeaf/main/docs/textfiles/news.md",
    "rcrs.zip": "https://github.com/genepi/phylotree-rcrs-17/releases/download/17.3/phylotree-rcrs-17.3.zip",
}


def fathers(tree: Dict[str, Any], places: str, version: str) -> Dict[str, Any]:
    at: Dict[str, str] = {}
    for line in places.splitlines():
        c = line.split("\t")
        if len(c) >= 7 and len(c[5]) == len(c[6]) == 1:
            at.setdefault(c[1], c[3] + c[5] + c[6])
    out: Dict[str, Any] = {"tree": "y", "version": version, "n": [], "p": [], "f": [], "t": [], "m": []}
    todo: List[Tuple[Dict[str, Any], int]] = [(tree, -1)]
    while todo:
        b, parent = todo.pop()
        if b["id"].endswith("*"):       # not a branch: men on the parent who fit none of its children
            continue
        row = len(out["n"])
        marks = []
        for s in filter(None, b["snps"].split(", ")):
            known = next((at[x] for x in s.split("/") if x in at), "")
            marks.append(f"{s} {known}".strip())
        for k, v in (("n", b["id"] or "Root"), ("p", parent), ("f", b["formed"]), ("t", b["tmrca"]), ("m", ",".join(marks))):
            out[k].append(0 if v == "-" else v)
        todo += [(c, row) for c in reversed(b.get("children") or [])]
    return out


def mothers(tree: Dict[str, Any], rcrs: str, version: str) -> Dict[str, Any]:
    out: Dict[str, Any] = {"tree": "mt", "version": version, "n": [], "p": [], "m": []}
    todo: List[Tuple[Dict[str, Any], int, Dict[int, str]]] = [(tree, -1, {})]
    while todo:
        b, parent, above = todo.pop()
        row, state, marks = len(out["n"]), dict(above), []
        for s in b["HG"].split():
            plain = re.fullmatch(r"([ACGT]?)(\d+)([ACGT]?)", s)
            if plain and bool(plain[1]) != bool(plain[3]):      # "73G" is a change; "A73" is a change back to the reference
                pos, to = int(plain[2]), plain[3] or plain[1]
                was = state.get(pos, rcrs[pos - 1])
                state[pos] = to
                # At the root this is how the first mother differs from the reference, which sits far down the tree.
                marks.append(f"{pos}{was}{to}" if was != to else s)
            else:
                marks.append(s)
                spot = re.search(r"\d+", s)
                if spot:
                    state[int(spot[0])] = "?"
        out["n"].append(b["name"])
        out["p"].append(parent)
        out["m"].append(",".join(marks))
        todo += [(c, row, state) for c in reversed(b.get("children") or [])]
    return out


def main(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, url in FILES.items():
        if not (folder / name).exists():
            with urllib.request.urlopen(url, timeout=300) as r:
                (folder / name).write_bytes(r.read())

    def text(name: str) -> str:
        return (folder / name).read_text(encoding="utf-8")

    with zipfile.ZipFile(io.BytesIO((folder / "rcrs.zip").read_bytes())) as z:
        rcrs = "".join(z.read("rcrs.fasta").decode().split("\n")[1:])
    found = re.search(r"Version mitoLeaf v([\d.]+\d)", text("mitoleaf-news.md"))
    OUT.mkdir(exist_ok=True)
    for name, made in (("y", fathers(json.loads(text("ytree.json")), text("yleaf-hg19.txt"), text("ytree-version.txt").strip())),
                       ("mt", mothers(json.loads(text("mitoleaf.json")), rcrs, found[1] if found else ""))):
        raw = json.dumps(made, separators=(",", ":"), ensure_ascii=False).encode()
        (OUT / f"{name}.json.gz").write_bytes(gzip.compress(raw, 9, mtime=0))
        print(f"{name}: version {made['version']}, {len(made['n']):,} branches, {(OUT / f'{name}.json.gz').stat().st_size:,} bytes")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]))
