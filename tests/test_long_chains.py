"""A LONG CHAIN IS READ ONCE, AND A NEST TOO DEEP TO BE A CLAIM IS LEFT UNREAD (2026-12-04, the owner's yes to
"fix the long plus/minus chain cost").

The arithmetic grammar tries each term of a text as the start of a claim. Three things made that cost far more
than the length of the text:
  * where a parse found no claim it started again one term on, so a chain of terms with no claim in it
    ("12 - 12 - 12 ...") was read once from every term;
  * the parts read so far were copied at every term;
  * a bracket that never closes fails only after everything inside it has been read, and each bracket inside it
    then read the same text again.
Measured before the change: one such chain at the size bound took 376 s on a text route. And the parser calls
itself once for each bracket it enters, so a few hundred nested brackets ran the interpreter out of stack:
RecursionError from every text route, for a text of nothing but "(" and digits.

What is pinned here:
  * the claims are the ones a reader takes that tries every start, skips nothing and remembers nothing;
  * the parts of an expression come out in the order written, brackets and signs included;
  * a run that nests brackets deeper than MAX_NESTING is left unread whole, the runs beside it are read as they
    were, and no depth raises on any text route;
  * the time.
"""
from __future__ import annotations

import random
import time

import pytest

from concordance import audit as A
from concordance.config import EngineConfig
from concordance.mcp import server as S

C = EngineConfig()
LABELS = ("sum", "product", "quotient", "arith_words", "expression")


def five_readers(text):
    return [A._x_grammar(text, want) for want in LABELS]


def claims(text):
    """(left side, right side) of every claim the grammar takes: by label, then in the order written."""
    return [(spec["params"]["expr_a"], spec["params"]["expr_b"]) for found in five_readers(text) for _q, _d, spec in found]


def report(text):
    return A.audit(text, C, seal=False, index=False, card=False)


# ---------------------------------------------------------------- what is read

READ = [  # (text, the claims taken)
    # where the first parse ends with no claim, the reader goes on from there: the very next term may start one
    ("12 - 12 - 12\n3 + 4 = 7", [("3 + 4", "7")]),
    ("12 13 + 1 = 14", [("13 + 1", "14")]),
    ("12 - 12 - 12, and then 3 + 4 = 7", [("3 + 4", "7")]),
    ("12 - 12 - 12", []),
    ("12 - 12 - 12 = y", []),
    ("12 - 12 = 4 + y", []),
    ("12 + 12 + 12 = 36 and 12 - 12 - 12 = -12", [("12 + 12 + 12", "36"), ("12 - 12 - 12", "-12")]),
    ("1 + 2 = 3 + 4 = 7", [("3 + 4", "7")]),                     # a running calculation: read from its last step
    # a bracket that never closes: what stands inside it is still read
    ("(12 - 12 = 0", [("12 - 12", "0")]),
    ("(see 12 - 12 = 0", [("12 - 12", "0")]),
    ("((3 + 4) + 3 = 10", [("( 3 + 4 ) + 3", "10")]),
    ("(((3 + 4) + 3 = 10", [("( 3 + 4 ) + 3", "10")]),
    ("(1 - (2 - (3 - 4 = -1", [("3 - 4", "-1")]),
    ("-(-(1 - 5 = -4", [("1 - 5", "-4")]),
    ("(2 * 3 = 6) and (2 * 5 = 10", [("2 * 3", "6"), ("2 * 5", "10")]),
    ("(2 +\n3) + 1 = 6", [("( 2 + 3 ) + 1", "6")]),              # a left side may run over a line end
    # the parts, in the order written
    ("(1 + 2) * (3 + (4 - 5)) = 6", [("( 1 + 2 ) * ( 3 + ( 4 - 5 ) )", "6")]),
    ("2 + (3 * 4) + 5 = 19", [("2 + ( 3 * 4 ) + 5", "19")]),
    ("-(2 + 3) + 1 = -4", [("- ( 2 + 3 ) + 1", "-4")]),
    ("1 - 2 - 3 - 4 - 5 = -13", [("1 - 2 - 3 - 4 - 5", "-13")]),
    ("1 - (2 - (3 - (4 - 5))) = 3", [("1 - ( 2 - ( 3 - ( 4 - 5 ) ) )", "3")]),
    ("(1 + 2) + (3 + 4) = (5 + 5)", [("( 1 + 2 ) + ( 3 + 4 )", "( 5 + 5 )")]),
    ("2 plus 3 minus 1 equals 4", [("2 + 3 - 1", "4")]),
]


@pytest.mark.parametrize("text, taken", READ)
def test_what_is_read(text, taken):
    assert claims(text) == taken


def every_start(text, want):
    """The grammar's walk with nothing skipped and nothing remembered: every token is tried as the start of a
    claim, and a parse that finds none is followed by a parse from the next token."""
    toks = A._tokens(text)
    deep, ends, out = A._too_deep(toks), A._line_ends(toks, text), []
    i = 0
    while i < len(toks):
        step = 1
        if toks[i][0] in ("num", "lp", "neg") and not deep[i] and not A._tail_of_longer(toks, i, text):
            r = A._parse_expr(toks, i, text)
            if (r is not None and r[2] and r[0] + 1 < len(toks) and toks[r[0]][0] == "eq"
                    and A._adjacent(text, toks[r[0] - 1][3], toks[r[0]][2])):
                j, parts, _n_ops, kinds = r
                side = A._right_side(toks, j + 1, text, ends[j + 1], parts)
                if side is not None:
                    k, right, reading = side
                    step = (j + 1 if reading == "chain" else k) - i
                    if (reading in ("number", "whole") and A._label(parts, kinds) == want
                            and not A._divides_by_literal_zero(parts) and not A._divides_by_literal_zero(right)):
                        out.append((" ".join(parts), ("" if reading == "number" else " ").join(right)))
        i += step
    return out


PIECES = ["1", "2", "12", "3.5", "$4", "0", "7", " + ", " - ", "-", " -", " * ", " / ", "/", " x ", "x", "+", "*",
          " plus ", " minus ", " times ", " divided by ", "(", ")", " (", ") ", " = ", "=", " is ", " equals ",
          " totals ", " comes to ", "y", " a ", "z ", ". ", ", ", "\n", " ", "  ", "%", "^", "**", "e", "- ", "\n- ",
          " and ", ": ", "1e3", "-(", "(1 + 2)", "2 + 2 = 4", "= 5", "12 - 12"]
HAZARDS = [lead + chain + tail
           for lead in ("", "(", "((", "-(", "y ", "y + ", "3 ", "(1) ", "1 = ", "(1 - ", "(1 - (2 - ", "-(1 - ",
                        "((1) - (", "(1 + 1 = (", "(2\n", "(2 +\n", "1 + 1 = (2 +\n3) + ")
           for chain in ("12", "12 - 12 - 12", "12 + 12 + 12", "12 * 12 - 12", "(12 - 12) - 12", "12 minus 12")
           for tail in ("", " = 5", " = 5 + 1", " = 5 - 1", " = y", " = 5 y", " = 12 - 12 = 0", "\n= 5", " is 5.",
                        " = (5)", " = 5 (", " = -5", ") = 5", ")) = 5", "\n3 + 4 = 7", " 3 + 4 = 7")]


def test_skipping_changes_the_time_and_never_the_claims():
    rng = random.Random(20261204)
    texts = [t for t, _ in READ] + HAZARDS + ["".join(rng.choice(PIECES) for _ in range(rng.randint(1, 30)))
                                              for _ in range(3000)]
    with_a_claim = 0
    for text in texts:
        got = claims(text)
        assert got == [c for want in LABELS for c in every_start(text, want)], text
        with_a_claim += bool(got)
    assert with_a_claim > 500                                    # the texts do hold claims: the walk is exercised


def test_a_chain_of_many_terms_is_read_whole():
    text = "+".join(["1"] * 3000) + " = 3000"
    assert claims(text) == [(" + ".join(["1"] * 3000), "3000")]


# ---------------------------------------------------------------- a run too deep to be a claim

def test_the_bound():
    assert A.MAX_NESTING == 64


def deep(text):
    """One mark for each token of the text: D where its run is too deep to read."""
    return "".join("D" if d else "." for d in A._too_deep(A._tokens(text)))


NESTS = [  # (text, its tokens)
    ("", ""),
    ("(" * 64 + "1", "." * 65),                                          # at the bound
    ("(" * 65 + "1", "D" * 66),                                          # one deeper
    ("-(" * 65 + "1", "D" * 131),
    ("(1)" * 100, "." * 300),                                            # a bracket that closes is left behind
    (")" * 100 + "(" * 65 + "1", "D" * 166),                             # ... and one that closes nothing is not counted
    ("(" * 40 + "2 + 2 = 4 " + "(" * 40 + "1", "." * 86),                # a side ends at the verb: the count starts again
    ("(" * 65 + "1" + ")" * 65 + " = 2", "D" * 133),                     # ... but the run is both sides
    ("(" * 65 + "1" + ")" * 65 + " + (2) = 3", "D" * 137),               # the deepest it went, not where it ended
    ("(" * 40 + " y " + "(" * 40 + "1", "." * 82),                       # junk ends a run
    ("(" * 65 + "1 y 2 + 2 = 4", "D" * 66 + "." * 6),                    # ... and the next run is judged by itself
    ("2 + 2 = 4 y " + "(" * 65 + "1", "." * 6 + "D" * 66),               # a deep run that ends the text
]


@pytest.mark.parametrize("text, marks", NESTS)
def test_which_runs_are_too_deep(text, marks):
    assert deep(text) == marks


def test_at_the_bound_a_nest_is_read_and_one_deeper_is_not():
    at, over = ("(" * d + "1 + 1" + ")" * d for d in (64, 65))
    assert claims(at + " = 2") == [(" ".join(["("] * 64 + ["1", "+", "1"] + [")"] * 64), "2")]
    assert report(at + " = 2")["verdict"] == "HOLDS"
    assert report(at + " = 3")["verdict"] == "BROKEN"
    assert claims(over + " = 2") == []
    assert report(over + " = 3")["verdict"] == "NOTHING_TO_CHECK"


def test_a_claim_beside_a_deep_run_is_read_as_it_was():
    nest = "(" * 65 + "1"
    assert claims("2 + 2 = 5, and " + nest) == [("2 + 2", "5")]
    assert report("2 + 2 = 5, and " + nest)["verdict"] == "BROKEN"
    assert claims(nest + ")" * 65 + ", and 2 + 2 = 5") == [("2 + 2", "5")]


def test_a_deep_run_is_left_unread_whole():
    # (100) - 2 + 5 = 7 is false. Read from the second bracket in, it would be "2 + 5 = 7", which is true and is
    # not what the text says: a piece of an equation is not the equation.
    assert claims("(" * 65 + "100" + ")" * 65 + " - 2 + 5 = 7") == []
    assert claims("(" * 64 + "100" + ")" * 64 + " - 2 + 5 = 7") == [(" ".join(["("] * 64 + ["100"] + [")"] * 64 + ["-", "2", "+", "5"]), "7")]
    assert claims("2 + 5 = 7 - " + "(" * 65 + "1") == []             # the right side stands in the run too


DEEP = {
    "closed": lambda d: "(" * d + "1 + 1" + ")" * d + " = 2",
    "never closed": lambda d: "2 + 2 = 4 " + "(" * d + "1",
    "signs": lambda d: "-(" * d + "1" + ")" * d + " + 0 = 1",
    "terms": lambda d: "(1 + " * d + "1",
    "the right side": lambda d: "1 + 1 = " + "(" * d + "2" + ")" * d,
}


@pytest.mark.parametrize("depth", [65, 300, 1000, 3000])
@pytest.mark.parametrize("shape", sorted(DEEP))
def test_no_depth_raises(shape, depth):
    text = DEEP[shape](depth)
    assert len(text) <= A.MAX_TEXT
    assert claims(text) == []
    assert report(text)["verdict"] == "NOTHING_TO_CHECK"


def test_every_text_route_answers_a_deep_nest():
    text = DEEP["closed"](1000)
    assert S._call_tool("verify", {"claim": text, "seal": False}, C)["verdict"] == "INCOMPLETE"
    assert S._call_tool("audit", {"text": text, "seal": False}, C)["verdict"] == "NOTHING_TO_CHECK"


# ---------------------------------------------------------------- the time

@pytest.mark.parametrize("tail", ["", " = y"])
def test_a_chain_with_no_claim_in_it_is_read_once(tail):
    text = " - ".join(["12"] * 2500) + tail
    t0 = time.perf_counter()
    assert five_readers(text) == [[]] * 5
    assert time.perf_counter() - t0 < 2.0


def test_the_parts_of_a_chain_are_not_copied_at_every_term():
    text = "+".join(["1"] * 25000)
    t0 = time.perf_counter()
    assert five_readers(text) == [[]] * 5
    assert time.perf_counter() - t0 < 2.0


def test_a_bracket_that_never_closes_is_not_read_again_from_each_bracket_inside_it():
    text = "-(1 - " * A.MAX_NESTING + " - ".join(["12"] * 12000)
    t0 = time.perf_counter()
    assert five_readers(text) == [[]] * 5
    assert time.perf_counter() - t0 < 2.0


AT_THE_BOUND = {
    "a chain": lambda n: " - ".join(["12"] * (n // 5)),
    "a chain inside brackets that never close": lambda n: "-(1 - " * A.MAX_NESTING + " - ".join(["12"] * ((n - 6 * A.MAX_NESTING) // 5)),
    "a nest": lambda n: "(" * ((n - 9) // 2) + "1 + 1" + ")" * ((n - 9) // 2) + " = 2",
}


@pytest.mark.parametrize("shape", sorted(AT_THE_BOUND))
def test_a_text_at_the_size_bound_is_read_fast(shape):
    text = AT_THE_BOUND[shape](A.MAX_TEXT)
    assert A.MAX_TEXT - 10 <= len(text) <= A.MAX_TEXT
    t0 = time.perf_counter()
    assert report(text)["verdict"] == "NOTHING_TO_CHECK"
    assert time.perf_counter() - t0 < 2.0
