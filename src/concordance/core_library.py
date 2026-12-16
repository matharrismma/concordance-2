"""What this engine's library answers when the checker asks it (concordance_core/library.py): how a word sounds, where it
came from, what Strong's lexicon says of a number, and the words of a cited passage.

The core computes and ships no text. This is ours, handed over once by verifiers/__init__.py. Every answer is read off a
shelf or out of the lexicon, and None means it is not there. When it cannot look at all it raises, which the core reports
as a failure of ours and never as a word nobody holds.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple


def card_of(word: str, shelf: str, prefix: str, must_have: str) -> Optional[Dict[str, Any]]:
    """A word's card on a shelf. The shelves name their cards by the word, so the card is read by its id first, since
    ranking is not a lookup (live 2026-10-08: "encyclopedia" surfaced only "encyclopedias" in the top twelve); search is
    for a word whose id is spelt differently."""
    from . import corpus
    if not corpus.loaded():
        raise LookupError("the library is not loaded in this process")
    held, w = corpus.default_corpus(), str(word or "").strip().lower()
    ids = [(prefix + re.sub(r"[^a-z0-9]+", "_", w)).strip("_")]
    ids += [h["id"] for h in held.search(w, limit=12, include_witness=False) or [] if h.get("id")]
    for card in (held.full(i) or {} for i in ids if held.has(i)):
        if (card.get("shelf") == shelf and str(card.get("title") or card.get("subject") or "").strip().lower() == w
                and must_have in str(card.get("body") or "")):
            return card
    return None


def pronunciations_in(body: str) -> List[str]:
    """Every pronunciation a card gives, the usual one first: "strength: pronounced (ARPABET) S T R EH1 NG K TH; also
    S T R EH1 NG TH. From the CMU ..." """
    given = re.split(r"\.\s|\.$", body.partition("(ARPABET)")[2].strip(), maxsplit=1)[0]
    parts = (re.sub(r"\s+", " ", p.strip()) for p in re.split(r";\s*also\s+|,\s*", given))
    return list(dict.fromkeys(p for p in parts if re.fullmatch(r"[A-Z]{1,2}[0-2]?(?: [A-Z]{1,2}[0-2]?)*", p)))


def etymologies_in(body: str) -> List[str]:
    """Every derivation a card quotes: what stands between [ and ]."""
    return [e.strip() for e in re.findall(r"\[(.*?)\]", body) if e.strip()]


def etymology_of(word: str) -> List[str]:
    """Where Webster's 1913 says a word came from, or [] when no card holds it or no library is loaded."""
    try:
        return (TheLibrary().etymologies(word) or ([], ""))[0]
    except LookupError:
        return []


class TheLibrary:
    def pronunciations(self, word: str) -> Optional[Tuple[List[str], str]]:
        return self._on(word, "pronunciation", "card_src_pron_", "(ARPABET)", pronunciations_in)

    def etymologies(self, word: str) -> Optional[Tuple[List[str], str]]:
        return self._on(word, "etymology", "card_src_etym_", "etymology", etymologies_in)

    @staticmethod
    def _on(word, shelf, prefix, must_have, read) -> Optional[Tuple[List[str], str]]:
        card = card_of(word, shelf, prefix, must_have)
        held = read(str(card.get("body") or "")) if card else []
        return (held, str((card.get("source") or {}).get("label") or shelf)) if held else None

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

    def passage(self, ref: str) -> Optional[Tuple[str, str]]:
        """The words of a cited passage ("John 1:1", "Genesis 1:1-3") in the English Bible this engine reads by default,
        with that translation's name, for the checker's quotation check. A reference it does not hold is None; a Bible
        that is not provisioned raises, which the checker reports as a failure of ours."""
        from .verifiers import scripture
        p = scripture.read_passage(ref, "en")
        if p.get("status") == "source_missing":
            raise LookupError(p.get("detail") or "the Bible is not provisioned")
        if p.get("status") != "ok" or p.get("lang") != "en":
            return None
        words = " ".join(str(v.get("text") or "").strip() for v in p.get("verses") or []).strip()
        return (words, str(p.get("translation") or "the World English Bible")) if words else None
