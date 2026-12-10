"""What one request may cost, and what it may be made of (2026-12-10)."""
from __future__ import annotations

import json
import re
import time

import pytest

from concordance import corpus, decks, derivation
from concordance.config import EngineConfig
from concordance.mcp import server
from concordance.web import api, pages

C = EngineConfig("secular")
TRUE = {"domain": "mathematics", "spec": {"mode": "equality", "params": {"expr_a": "2 + 2", "expr_b": "4"}}}
FALSE = {"domain": "mathematics", "spec": {"mode": "equality", "params": {"expr_a": "2 + 2", "expr_b": "5"}}}


def test_one_request_has_one_share_of_the_clock(monkeypatch):
    """Each step had its own eight seconds and a body holds thousands of steps."""
    ran = []

    def slow(domain, spec):
        ran.append(1)
        time.sleep(0.05)
        return {"status": "CONFIRMED", "detail": "", "data": {}}
    monkeypatch.setattr(derivation, "verify_step", slow)
    monkeypatch.setattr(derivation, "_DERIVATION_BUDGET_S", 0.2)
    out = derivation.verify_derivation([dict(TRUE) for _ in range(400)])
    assert len(ran) < 10 and out["verdict"] == "SYSTEM_ERROR" and len(out["trail"]) == 400
    assert "not checked" in out["trail"][-1]["detail"]


def test_a_step_left_unchecked_hides_no_falsehood(monkeypatch):
    monkeypatch.setattr(derivation, "_DERIVATION_BUDGET_S", 0.0)
    assert derivation.verify_derivation([FALSE])["verdict"] == "SYSTEM_ERROR"       # not checked: never BROKEN, never HOLDS
    monkeypatch.setattr(derivation, "_DERIVATION_BUDGET_S", 30.0)
    assert derivation.verify_derivation([TRUE, FALSE])["verdict"] == "BROKEN"


@pytest.mark.parametrize("steps", [[5], ["2 + 2 = 4"], [None], [TRUE, [1]]])
def test_a_step_that_is_not_an_object_is_the_callers_to_fix(steps):
    status, out = api.dispatch("POST", "/verify", {"seal": "0"}, {"steps": steps}, C)[:2]
    assert status == 400 and "each step is an object" in json.dumps(out)
    assert "each step is an object" in json.dumps(server._call_tool("verify", {"steps": steps, "seal": False}, C))


SHELF = sorted(decks._DECKS[0]["shelves"])[0]


def card(n, shelf=SHELF, **more):
    return {"id": f"card_{n}", "title": f"Card {n}", "shelf": shelf, "body": "x", "lifecycle_stage": "public",
            "visibility": "public", **more}


def test_the_decks_are_counted_once_until_the_library_changes(monkeypatch):
    c = corpus.Corpus({f"card_{n}": card(n) for n in range(3)})
    monkeypatch.setattr(corpus, "default_corpus", lambda *a: c)
    walks = []
    monkeypatch.setattr(corpus, "is_public", lambda x, real=corpus.is_public: walks.append(1) or real(x))

    def field():
        return next(d["cards"] for d in decks.all_decks() if SHELF in d["shelves"])
    first, walked = field(), len(walks)
    assert first == 3 and walked == 3 and field() == first and len(walks) == walked
    c.add_card(card(9))
    assert field() == first + 1
    c.add_card(card(10, lifecycle_stage="public_review"))
    assert field() == first + 1
    c.add_card(card(10))                                     # released
    assert field() == first + 2


def test_a_cards_structured_data_is_json_and_cannot_close_its_script():
    title = "\"Light\" & </script><script>alert(1)</script>"
    html = pages.render_card_html("card_1", card(1, title=title))[1]
    ld = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S).group(1)
    assert json.loads(ld)["name"] == title and "<script>alert(1)" not in html
