"""A PROBE NEVER WRITES: every probe that asks a door which keeps a deck says {"keep": false}.

Until 2026-12-13 the live assay's 19 /ask probes and three probe tools did not say it. On the box, 8,641 of 9,979
decks held nothing but their questions, and recall counted those decks as people's conversations: 16 of its 65
cards at the group tier stood there only on the probes' count. Nothing here touches the network: urlopen is
replaced, and each request is read as it would leave."""
import io
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tools import ask_probe, family_battery, live_assay as la, probe_usefulness  # noqa: E402


class _Answer(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def getcode(self):
        return 200


def _catch(monkeypatch, module):
    sent = []

    def fake_urlopen(req, timeout=None):
        sent.append(req)
        return _Answer(b'{"data": {}}')
    monkeypatch.setattr(module.urllib.request, "urlopen", fake_urlopen)
    return sent


def _body(req):
    return json.loads(req.data.decode("utf-8"))


def test_the_doors_that_keep_a_deck_are_the_ones_the_assay_names():
    """Read from the routes: a door whose handler calls _in_the_deck keeps the person's words. A new one must join
    KEEPS_A_DECK, or the assay's probes on it would write."""
    src = (ROOT / "src" / "concordance" / "web" / "routes" / "ask.py").read_text(encoding="utf-8")
    keeping = set()
    for block in re.split(r"(?m)^(?=@route\()", src):
        m = re.match(r'@route\("POST", "([^"]+)"\)', block)
        if m and re.search(r"(?<!def )_in_the_deck\(req", block):     # a call, not the helper's own definition
            keeping.add(m.group(1))
    assert keeping == set(la.KEEPS_A_DECK)


def test_every_assay_probe_on_a_keeping_door_goes_out_keeping_nothing(monkeypatch):
    sent = _catch(monkeypatch, la)
    probes = [p for p in la.load_probes() if p["path"].split("?")[0] in la.KEEPS_A_DECK]
    assert len(probes) >= 19                     # the file's /ask probes: an empty selection would pass vacuously
    before = json.dumps(probes, sort_keys=True)
    for p in probes:
        la.fetch(p)
    assert len(sent) == len(probes)
    for req in sent:
        assert _body(req)["keep"] is False, req.full_url
    assert json.dumps(probes, sort_keys=True) == before   # the probe file's own bodies are not changed in place


def test_a_probe_that_says_what_to_keep_is_sent_as_it_says(monkeypatch):
    sent = _catch(monkeypatch, la)
    la.fetch({"id": "x", "method": "POST", "path": "/ask", "body": {"text": "hi", "keep": True}})
    assert _body(sent[0]) == {"text": "hi", "keep": True}


def test_a_probe_on_another_door_is_sent_unchanged(monkeypatch):
    sent = _catch(monkeypatch, la)
    la.fetch({"id": "x", "method": "POST", "path": "/verify", "body": {"claim": "2+2=4"}})
    la.fetch({"id": "y", "method": "POST", "path": "/askew", "body": {"text": "hi"}})
    assert [_body(r) for r in sent] == [{"claim": "2+2=4"}, {"text": "hi"}]


def test_the_probe_tools_keep_nothing(monkeypatch):
    for module, call in ((ask_probe, lambda: ask_probe._ask("how do I purify water")),
                         (family_battery, lambda: family_battery.ask("http://127.0.0.1:1", "how do I pray")),
                         (probe_usefulness, lambda: probe_usefulness._ask_live("what is 2+2"))):
        sent = _catch(monkeypatch, module)
        call()
        assert len(sent) == 1 and sent[0].full_url.endswith("/ask"), module.__name__
        assert _body(sent[0])["keep"] is False, module.__name__
