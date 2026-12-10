"""What this engine's library answers when concordance-core asks it (concordance_core/library.py): how a word sounds,
where it came from, and what Strong's lexicon says of a number.

The core computes and ships no text, so these checks decline there until a host hands it a library. This is ours:

    from concordance_core import library
    library.use(core_library.TheLibrary())

Every answer is read off a shelf or out of the lexicon, and None means it is not there. When it cannot look at all it
raises, which the core reports as a failure of ours and never as a word nobody holds. This engine's own Strong's checks
(verifiers/linguistics.py) read the lexicon through here too, so both engines judge by one reading of it.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple


def _word_card(word: str, shelf: str, prefix: str, must_have: str) -> Optional[Tuple[str, str]]:
    """(body, source) of a word's card on a shelf."""
    from . import corpus
    from .verifiers import wordcraft
    if not corpus.loaded():
        raise LookupError("the library is not loaded in this process")
    card = wordcraft._shelf_card_of(word, shelf, prefix, must_have)
    return (str(card.get("body") or ""), str((card.get("source") or {}).get("label") or shelf)) if card else None


class TheLibrary:
    def pronunciations(self, word: str) -> Optional[Tuple[List[str], str]]:
        from .verifiers import wordcraft
        card = _word_card(word, "pronunciation", "card_src_pron_", "(ARPABET)")
        held = card and wordcraft.arpabet_variants_from_body(card[0])
        return (held, card[1]) if held else None

    def etymologies(self, word: str) -> Optional[Tuple[List[str], str]]:
        from .verifiers import wordcraft
        card = _word_card(word, "etymology", "card_src_etym_", "etymology")
        held = card and wordcraft.etymologies_from_body(card[0])
        return (held, card[1]) if held else None

    def strongs(self, number: str) -> Optional[Dict[str, Any]]:
        """The lexicon's entry, its definition joined by the words the King James renders it by. A count goes with it
        only where the whole text is tagged, with the name of that text."""
        from .verifiers import scripture
        study = scripture.word_study(number)
        if study.get("status") == "unavailable":
            raise LookupError(study.get("detail") or "the lexicon could not be read")
        if not any(study.get(k) for k in ("word", "transliteration", "definition", "derivation")):
            return None
        entry = {k: study.get(k) or "" for k in ("word", "transliteration", "derivation")}
        entry["definition"] = " ".join(filter(None, (study.get("definition"), study.get("kjv_def"))))
        return dict(entry, **{k: study[k] for k in ("occurrence_count", "counted_in") if k in study})
