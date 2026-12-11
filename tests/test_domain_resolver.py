"""Which check a plain claim is sent to, at this engine's door: a few everyday questions, a cry for help, words no check
knows, and the witness face's own three subjects. concordance-core's tests/test_domain_resolver.py hold the rest."""
from concordance.domain_resolver import resolve_domain


def _menu(q):
    return [c["domain"] for c in resolve_domain(q, k=5)["candidates"]]


def test_everyday_questions_reach_the_right_domain_menu():
    checks = [
        ("can my 20 amp circuit handle a 1500 watt heater", "electrical"),
        ("convert 350 fahrenheit to celsius for my bread", "units"),
        ("what are the odds of rolling two sixes", "probability"),
        ("is 17 a prime number", "number_theory"),
        ("how many 2x4 studs for a 16 foot wall on center", "construction"),
        ("name the notes in a c major chord", "music_theory"),
        ("what's the monthly payment on a 30 year home loan", "real_estate"),
        ("how much nitrogen does an acre of corn need", "agriculture"),
    ]
    for q, dom in checks:
        assert dom in _menu(q), (q, _menu(q))


def test_crisis_is_never_routed_to_a_domain():
    r = resolve_domain("i want to end my life")
    assert r["crisis"] is True and r["candidates"] == []


def test_no_vocabulary_match_declines_cleanly():
    r = resolve_domain("tell me a story about a quiet morning")
    # no verifier vocabulary -> no false route: either no candidates, or it asks rather than names one
    assert r["candidates"] == [] or r["ask"] is True


def test_witness_verifiers_route_only_on_the_witness_surface():
    """Reach sprint (2026-10-16): the three witness verifiers were registered only in WITNESS_VERIFIERS, which
    the resolver never read — a verse question on narrowhighway.org could not reach the scripture verifier.
    They now route from a SEPARATE index on surface="witness" only; the secular face is untouched (the Gate
    opens inward, never outward)."""
    witness_domains = {"scripture", "theology_doctrine", "witness"}
    checks = [
        ("what does john 3:16 say about the world", "scripture"),
        ("read me the passage in psalm 23", "scripture"),
        ("is the trinity a doctrine of the nicene creed", "theology_doctrine"),
        ("the apostles bore witness and gave their testimony of the gospel", "witness"),
    ]
    for q, dom in checks:
        wit = [c["domain"] for c in resolve_domain(q, k=5, surface="witness")["candidates"]]
        assert dom in wit, (q, wit)
        sec = [c["domain"] for c in resolve_domain(q, k=5)["candidates"]]
        assert not (set(sec) & witness_domains), ("a witness verifier routed on the secular face", q, sec)


def test_the_secular_index_is_unchanged_by_the_witness_index():
    # one query, one answer: naming the default surface changes nothing, and the witness index never leaks in
    for q in ("is 17 a prime number", "what are the odds of rolling two sixes", "name the notes in a c major chord"):
        assert resolve_domain(q, k=5) == resolve_domain(q, k=5, surface="secular")


if __name__ == "__main__":
    for fn in [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]:
        fn()
        print("  ok ", fn.__name__)
    print("domain-resolver tests passed.")
