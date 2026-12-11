"""The Webster 1913 parser (tools/card_etymology.py), pinned on a fixture in the Gutenberg text's own shape, and the
sounds and origins core_library.py reads back off the cards."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

from concordance.core_library import etymologies_in, pronunciations_in  # noqa: E402
from concordance_core.verifiers import wordcraft as W  # noqa: E402

FIXTURE = """The Project Gutenberg eBook of Webster's Unabridged Dictionary
SALARY
Sal"a*ry, a. Etym: [L. salarius.]

Defn: Saline [Obs.]

SALARY
Sal"a*ry, n.; pl. Salaries. Etym: [F. salarie, L. salarium,
originally, salt money, the money given to the Roman soldiers for
salt, fr. sal salt. See Salt.]

Defn: The recompense or consideration paid.

STRENGTH
Strength, n. Etym: [OE. strengthe, AS. streng, fr. strang strong. See
Strong.]

1. The quality or state of being strong.

SALT
Salt, n. Etym: [AS. sealt; akin to D. zout, G. salz, L. sal, Gr.
[Gr. hals].]

Defn: The chloride of sodium.
"""


def test_the_webster_parser_keeps_every_bracket_as_written():
    import card_etymology as CE
    entries = CE.parse_entries(FIXTURE)
    assert set(entries) == {"SALARY", "STRENGTH", "SALT"}
    assert entries["SALARY"] == [("a.", "L. salarius."),
                                 ("n.", "F. salarie, L. salarium, originally, salt money, the money given to the Roman soldiers for salt, fr. sal salt. See Salt.")]
    assert entries["STRENGTH"][0][1] == "OE. strengthe, AS. streng, fr. strang strong. See Strong."
    assert entries["SALT"][0][1] == "AS. sealt; akin to D. zout, G. salz, L. sal, Gr. [Gr. hals]."   # nested bracket balanced
    c = CE.card("SALARY", entries["SALARY"])
    assert c["id"] == "card_src_etym_salary" and c["shelf"] == "etymology" and c["generated"] is False
    assert etymologies_in(c["body"])[0] == "L. salarius."
    assert "(Gr. hals)" in CE.card("SALT", entries["SALT"])["body"]      # inner brackets become parentheses in the body
    # the card body feeds the verifier exactly as the shelf would
    etyms = etymologies_in(c["body"])
    assert W.verify_origin({"word": "salary", "claimed_language": "latin", "claimed_source_word": "salarium", "etymology": etyms}).status == "CONFIRMED"


def test_a_card_gives_back_every_sound_and_every_origin_it_holds():
    strength = "strength: pronounced (ARPABET) S T R EH1 NG K TH; also S T R EH1 NG TH. From the CMU Pronouncing Dictionary."
    assert pronunciations_in(strength) == ["S T R EH1 NG K TH", "S T R EH1 NG TH"]
    assert pronunciations_in("level: pronounced (ARPABET) L EH1 V AH0 L. From the CMU") == ["L EH1 V AH0 L"]
    salary = "salary: etymology (Webster 1913) — a.: [L. salarius.]; n.: [F. salarie, L. salarium (salt money)]. From Webster's."
    assert etymologies_in(salary) == ["L. salarius.", "F. salarie, L. salarium (salt money)"]
