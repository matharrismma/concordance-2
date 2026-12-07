"""THE NEXT STEP HOLDS PERSONAL DETAILS AT HOME (plan A8, 2026-12-07).

house.next_step carries the caller's words forward so the next tool can run them. Measured 2026-12-07 on master
(0aecb95): a name in "my doctor Sarah Chen said that ...", a street address in "according to my neighbor Bob at 42 Oak
Street, ..." and every phone number travelled out verbatim; only email and SSN were placeheld. Now the step carries
the strip's own form (context.claim): a leading frame naming who said it is held home, and a phone written in a
phone's shape travels as [PHONE_n] beside the classes the redactor already held. The claim's own words still travel,
so the step still runs as written. A name outside a leading frame is not caught: that limit is pinned in
test_house_ending.py."""
from __future__ import annotations

import json

import pytest

from concordance import context, doors, redact

ASKED = [
    ("My doctor Sarah Chen said that vitamin C cures cancer", ["Sarah", "Chen", "doctor"], "vitamin C cures cancer"),
    ("Dr. Sarah Chen says the earth is flat", ["Sarah", "Chen"], "the earth is flat"),
    ("according to my neighbor Bob at 42 Oak Street, the earth is 6000 years old", ["Bob", "Oak Street"],
     "the earth is 6000 years old"),
    ("call me at (901) 555-0142, is 2+2=5?", ["555-0142", "(901)"], "is 2+2=5?"),
    ("text me on +44 20 7946 0958 about whether water boils at 90 C", ["7946", "+44"], "whether water boils"),
    ("write to sarah.chen@example.com, my SSN is 123-45-6789: does 7% double money in 10 years?",
     ["sarah.chen", "123-45-6789"], "does 7% double money in 10 years?"),
]

# every ending that carries the caller's prose forward: (tool, the answer, where the words sit in the step)
ENDINGS = [
    ("discern", lambda t: {"input": t}),
    ("search", lambda t: {"query": t, "results": []}),
    ("find_verifier", lambda t: {"query": t, "candidates": []}),
    ("verify", lambda t: {"verdict": "INCOMPLETE", "claim": t, "trail": []}),
    ("audit", lambda t: {"checks": [{"claim": t}]}),
    ("ask", lambda t: {"q": t, "path": {"step": "check it", "type": "claim"}}),
    ("lookup", lambda t: {"found": False, "detail": t}),
]


@pytest.mark.parametrize("tool, answer", ENDINGS, ids=[e[0] for e in ENDINGS])
@pytest.mark.parametrize("text, private, kept", ASKED, ids=[a[0][:24] for a in ASKED])
def test_the_step_carries_the_claim_and_not_the_person(tool, answer, text, private, kept):
    step = doors.house(tool, answer(text), {"text": text, "query": text, "claim": text})["next_step"]
    said = json.dumps(step, ensure_ascii=False)
    for p in private:
        assert p not in said, (tool, p, said)
    assert kept[:20] in said, (tool, kept, said)


def test_a_frame_that_is_all_there_was_still_travels_redacted_so_the_step_runs():
    step = doors.house("discern", {"input": "my doctor said"}, {"text": "my doctor said"})["next_step"]
    assert step["params"]["text"] == "my doctor said"


def test_figures_that_only_look_like_phones_travel_as_written():
    for t in ("the world has 8 000 000 000 people", "2026-12-07 is a Monday", "the sum 100 200 3000 is 3300",
              "pi is 3.1415926535", "ISBN 978-0-306-40615-7", "c = 299 792 458 m/s", "+5 -3 +2 = 4", "call 911"):
        assert redact.redact(t)[0] == t, t
        step = doors.house("discern", {"input": t}, {"text": t})["next_step"]
        assert step["params"]["text"] == t, (t, step)


def test_the_phone_shapes_are_held():
    for t in ("(901) 555-0142", "901-555-0142", "901.555.0142", "1-800-555-0199", "+1-800-555-0199",
              "+1 (901) 555-0142", "+1 901 555 0142", "+44 20 7946 0958", "(901) 555 0142"):
        assert redact.redact(f"call {t} now")[0] == "call [PHONE_1] now", t
    for t in ("901-555.0142", "901 555 0142", "555-0142", "+1 23"):      # mixed or bare: not a phone's shape
        assert redact.redact(t)[0] == t, t


def test_a_name_is_held_home_only_in_a_leading_frame_and_a_lower_case_word_is_never_a_name():
    assert context.claim("My son Jacob thinks 2+2=5") == "2+2=5"
    assert context.claim("my doctor really said that vitamin C cures cancer").startswith("my doctor really said")
    assert context.claim("vitamin C cures cancer, my doctor Sarah Chen said") == \
        "vitamin C cures cancer, my doctor Sarah Chen said"                    # not leading: travels (the pinned limit)
