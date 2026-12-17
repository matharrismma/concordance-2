"""The word that rang: every number is recomputed from its constants, every stop says what it does not
show and names its sources, the two breaks stay in, and the pairing is framed as a reading."""
from concordance import resonance


def test_every_stop_is_a_reference_with_measurements_limits_and_sources():
    g = resonance.guide()
    assert "not a finding" in g["framing"] and "never a proof" in g["framing"]
    for s in g["stops"]:
        assert s["ref"] and s["measured"] and s["not_shown"] and s["sources"], s["ref"]


def test_the_breaks_are_kept():
    breaks = [s["ref"] for s in resonance.stops() if s.get("breaks")]
    assert breaks == ["Genesis 1:3", "Psalm 139:7"]


def test_the_numbers_recompute():
    by = {s["ref"]: s for s in resonance.stops()}
    assert by["Hebrews 11:3"]["within"] <= 0.011                      # Balmer, predicted vs NIST, nm
    text = " ".join(by["Colossians 1:17"]["measured"])
    assert "57.96 octaves" in text and "68.80 octaves" in text         # Compton frequencies vs A440
    assert "301.8" in " ".join(by["Psalm 33:6"]["measured"])            # pi / theta*
    assert "8.4 standard deviations" in " ".join(by["Genesis 1:3"]["measured"])
    assert "2.0073" in " ".join(by["Job 38:7"]["measured"])
