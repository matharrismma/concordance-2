"""A plain arithmetic sentence gets a verdict at the ask door, not a reading list (2026-12-19).

"is half of 90 is 40 true?" and a simple-interest sentence were answered with "here is where to find it": the core
read no claim in them, so the router fell through to the library. Concordance-V3 #46 added the readers (part_of,
simple_interest); this pins that the door returns the check once the pinned core has them."""
from __future__ import annotations

import pytest

from concordance import ask
from concordance.config import EngineConfig

SEC = EngineConfig("secular")


@pytest.mark.parametrize("text,verdict", [
    ("is half of 90 is 40 true?", "BROKEN"),
    ("Half of 90 is 45", "HOLDS"),
    ("Is half of 90 40?", "BROKEN"),
    ("Is the simple interest on $12,000 at 6% for 3 years $2,160?", "HOLDS"),
    ("The simple interest on $12,000 at 6% for 3 years is $2,000", "BROKEN"),
])
def test_a_plain_arithmetic_sentence_gets_a_verdict(text, verdict):
    r = ask.respond(text, SEC)
    assert r["kind"] == "checked", (text, r.get("kind"))
    assert r["verdict"] == ("true" if verdict == "HOLDS" else "false"), (text, r["headline"])
    assert r["audit"]["rejected" if verdict == "BROKEN" else "survived"] == 1
