"""A word's own entry leads its definition. No corpus needed: the library is stood in for."""
from concordance import ask


def test_the_words_own_entry_leads_its_definition(monkeypatch):
    # Read on the live site 2027-01-01: "what does love mean" opened on "sexual love", "grace" on "grace kelly".
    def card(cid, title):
        return {"id": cid, "title": title, "shelf": "dictionary", "body": title, "visibility": "public"}
    own = {c["id"]: c for c in (card("card_enc_easton_love", "Love"), card("card_src_word_love", "love"))}
    monkeypatch.setattr(ask.corpus, "get_card", own.get)
    monkeypatch.setattr(ask.corpus, "search", lambda *a, **k: [card("card_src_word_sexual_love", "sexual love"),
                                                               own["card_src_word_love"]])
    def ids(witness):
        a = ask._Asking("what does love mean", None, "define", witness, False, False)
        return [r["id"] for r in ask._answer_define(a)["results"]]
    assert ids(True) == ["card_enc_easton_love", "card_src_word_love", "card_src_word_sexual_love"]
    assert ids(False) == ["card_src_word_love", "card_src_word_sexual_love"]
