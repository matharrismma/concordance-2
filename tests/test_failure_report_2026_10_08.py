"""A numeric claim nobody could read is handed back as a form to fill, never as a missing source (2026-10-08, H7). The
rest of that day's report is pinned with the checker, in concordance-core's test file of the same name."""
from __future__ import annotations

from concordance import factfind
from concordance.audit import audit, looks_arithmetic, structured_hint
from concordance.config import EngineConfig


def test_h7_an_unparsed_numeric_claim_gets_a_structured_template_not_a_want():
    """H7: arithmetic the extractors could not parse was routed to "open a want" — a want is for a missing
    SOURCE, and arithmetic needs none. The door now hands back a template for the structured form, built from
    the words and never evaluated; a lookup-shaped numeric claim keeps the find path and gets the template too."""
    text = "the total of 3 widgets at 4 dollars comes to 12 dollars"
    read = audit(text, EngineConfig("secular"), seal=False, index=False, card=False)
    assert read["verdict"] == "NOTHING_TO_CHECK" and looks_arithmetic(text)
    fb = factfind.verify_fallback(text, search=lambda q, limit=3: [])
    assert "want" not in fb and fb["structured"]["template"]["mode"] == "equality"
    assert fb["structured"]["template"]["params"]["expr_b"] == "12"
    assert fb["structured"]["template"]["params"]["expr_a"].startswith("<")      # a slot to fill, never a guess
    assert "structured form" in fb["note"]
    h = structured_hint("40 hours at $18.50/hr = $800.00")
    assert h["template"]["mode"] == "equality" and h["template"]["params"]["expr_b"] == "800.00"
    assert h["template"]["params"]["expr_a"].startswith("<")                      # "40 18.50 /" is not arithmetic
    assert structured_hint("twelve divided by three is four") is None            # no number, no template
    assert structured_hint("3 times 4 plus 1 equals 13")["template"]["params"] == {"expr_a": "3 * 4 + 1", "expr_b": "13"}
    fb2 = factfind.verify_fallback("the mayor of Springfield is 55 years old", search=lambda q, limit=3: [])
    assert "want" in fb2 and fb2["structured"]["template"]["mode"] == "numeric"
