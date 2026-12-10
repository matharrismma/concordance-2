"""A piece of a number is not the number (2026-12-10).

A cold reader put "sqrt(16) * 2 = 32" to the sister engine and it came back HOLDS: the reader had started at the bracket.
This one declined that, and passed its neighbours: "√16 + 2 = 18", ".5 + 4 = 9", and "−5 + 4 = 9" with the minus a word
processor types. A claim read from the middle of a number, or from under a word that acts on it, is a different claim.
Each text here is hand-checked. Declining is always allowed; HOLDS on a false text, or BROKEN on a true one, never is.
"""
import pytest

from concordance.audit import audit
from concordance.config import EngineConfig

C = EngineConfig()


def verdict(text):
    return audit(text, C, seal=False)["verdict"]


FALSE = ["sqrt(16) * 2 = 32", "log(100) + 2 = 102", "abs(-3) * 2 = -6", "√16 + 2 = 18", "√16 * 2 = 32", "∛8 + 2 = 10",
         "the square root of 16 * 2 = 32", "half of 8 + 1 = 9", "double 5 + 4 = 9", "the average of 2 + 4 = 6",
         "−5 + 4 = 9", "-5 + 4 = 9", "±5 + 4 = 9", ".5 + 4 = 9", "5 + 4 = 9²", "5 + 4 = 9 million", "π5 + 4 = 9",
         ".5% of 100 = 5", "-5% of 100 = 5", "1,005% of 100 = 5", "half of 10% of 50 = 5", "3 + 5% of 100 = 5",
         "20% of 50 = 10%", "5% of 10% of 100 = 10", "1,022 hours at $10/hr = $220"]
UNKNOWN = ["x5 + 4 = 9", " x5 + 4 = 9", "x_5 + 4 = 9", "e5 + 4 = 9"]            # nothing says what x is
TRUE_BUT_HARD = ["7^2 + 1 = 50", "√16 + 2 = 6", "1 + 1 = 10 in binary", "10 + 4 = 2 (mod 12)", "10 + 4 = 2 mod 12",
                 "1,5 + 1,5 = 3", "3 + 5% of 100 = 8", "4! + 1 = 25"]
TRUE = ["95 + 21 = 43 + 73", "5 − 4 = 1", "5 - 4 = 1", "The sum of 5 + 4 = 9", "the value of 5 + 4 is 9", "total: 5 + 4 = 9",
        "**5 + 4 = 9**", "_5 + 4 = 9_", "*5% of 100 = 5*", "- 5 + 4 = 9\n- 2 + 2 = 4", "• 5 + 4 = 9", "1,200 + 300 = 1,500",
        "12,34,567 + 1 = 12,34,568", "Tip - 5% of 100 = 5", "5 + 4 = 9, which is right", "22 hours at $10/hr = $220",
        "(5 + 4) * 2 = 18", "I paid $3 + $4 = $7 today."]


@pytest.mark.parametrize("text", FALSE + UNKNOWN)
def test_what_is_not_so_never_holds(text):
    assert verdict(text) not in ("HOLDS", "PARTIAL")


@pytest.mark.parametrize("text", TRUE_BUT_HARD + UNKNOWN)
def test_what_may_be_so_is_never_called_broken(text):
    assert verdict(text) != "BROKEN"


@pytest.mark.parametrize("text", TRUE)
def test_plain_claims_are_still_read(text):
    assert verdict(text) == "HOLDS"
