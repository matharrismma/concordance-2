"""THE SERIAL: the owner's novels read aloud, chapter by chapter, as a radio-style show.

The owner, 2026-12-19: "Pre voice my novels. Use my voice except for dancing plague. I think it should be a woman."
Then: "Just build what you can each month. We don't have to do them all but I want to use my credits each month."

So this is a queue, not a job that must finish. Each run asks ElevenLabs how many characters are left this cycle, voices
the next pieces of the next chapters until only a small reserve is left, and stops. A piece already voiced is kept
on disk by its content address and never paid for twice, so a run that stops halfway resumes exactly where it stopped.
A book whose narrator the account cannot use (the owner's professional clone needs a paid tier) is skipped for that run
and named in the index, and the run moves on to a book it can voice.

Text comes from the shelf's own .epub files (site/library/, listed in index.json). Audio goes to site/serial/:
one mp3 per finished chapter, joined from its pieces, plus index.json, which site/serial.html reads. Conduit, not
source: it voices the author's own words and generates none.

THE CAST. tools/serial_cast/serial.py (free, rule-based) splits each book into episodes on its own headings and gives
every quoted line to the character who says it: data/serial/script/<book>/script.json and cast.json. When those exist
a book is played full-cast (the narrator is the owner's voice, OWNER in cast.json, except where the cast names a stock
voice); when they do not, it falls back to its chapters read by the narrator alone. Edit cast.json to recast anyone.
"""
from __future__ import annotations

import hashlib
import html
import importlib.util
import json
import os
import posixpath
import re
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_API = "https://api.elevenlabs.io/v1"
_MODEL = "eleven_multilingual_v2"
PIECE_MAX = 1200          # the same guard voice.py keeps on one call
RESERVE = 300             # characters left unspent each cycle, so the site's own check line still works
_TIMEOUT = 120

# Who reads each book. None = the operator's own voice (ELEVENLABS_VOICE_ID). The owner chose a woman for
# The Dancing Plague; Lily is a stock ElevenLabs voice (its id is public), billed as an actress, suited to long
# narration. data/serial/cast.json on the box overrides any entry without a code change.
CAST: Dict[str, Dict[str, Optional[str]]] = {
    "the-dancing-plague": {"voice_id": "pFZP5JQG7iQjIQuC4Bku", "name": "Lily"},
}

# Spine items that are not the story. Matched on the item's own title or file name.
_SKIP = re.compile(r"\b(cover|title ?page|titlepage|copyright|contents|toc|nav|dedication|acknowledg\w*|"
                   r"about the author|also by|colophon|imprint)\b", re.I)


# ── reading the book ──────────────────────────────────────────────────────────────────────────────────────────
def _text_of(xhtml: str) -> Tuple[str, str]:
    """(title, plain text) of one xhtml file: paragraphs kept as blank-line breaks, tags and scripts dropped."""
    body = re.sub(r"(?is)<(script|style|head)\b.*?</\1>", " ", xhtml)
    m = re.search(r"(?is)<h[1-3][^>]*>(.*?)</h[1-3]>", body)
    title = html.unescape(re.sub(r"<[^>]+>", " ", m.group(1))).strip() if m else ""
    body = re.sub(r"(?i)<br\s*/?>", "\n", body)
    body = re.sub(r"(?i)</(p|div|h[1-6]|li|blockquote)>", "\n\n", body)
    text = html.unescape(re.sub(r"<[^>]+>", " ", body))
    text = re.sub(r"[ \t\r\f\v\u00a0]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return re.sub(r"\s+", " ", title), text


def chapters(epub: Path) -> List[Dict[str, str]]:
    """The story's chapters in reading order (the OPF spine), front and back matter left out."""
    with zipfile.ZipFile(epub) as z:
        container = z.read("META-INF/container.xml").decode("utf-8", "replace")
        opf_path = re.search(r'full-path="([^"]+)"', container).group(1)
        opf = z.read(opf_path).decode("utf-8", "replace")
        base = posixpath.dirname(opf_path)
        items = {m.group("id"): m.group("href")
                 for m in re.finditer(r'<item\b(?=[^>]*\bid="(?P<id>[^"]+)")(?=[^>]*\bhref="(?P<href>[^"]+)")[^>]*>', opf)}
        out: List[Dict[str, str]] = []
        for idref in re.findall(r'<itemref\b[^>]*\bidref="([^"]+)"', opf):
            href = items.get(idref)
            if not href:
                continue
            name = posixpath.normpath(posixpath.join(base, urllib.request.unquote(href)))
            try:
                title, text = _text_of(z.read(name).decode("utf-8", "replace"))
            except KeyError:
                continue
            if len(text) < 200 or _SKIP.search(title or posixpath.basename(name)):
                continue
            out.append({"title": title or f"Part {len(out) + 1}", "text": text})
    return out


def pieces(text: str, limit: int = PIECE_MAX) -> List[str]:
    """Cut a chapter into pieces of at most `limit` characters, at paragraph ends where it can and sentence ends where
    it must, so no piece stops mid-sentence unless one sentence is itself longer than the limit."""
    units: List[str] = []
    for para in [p.strip() for p in text.split("\n\n") if p.strip()]:
        if len(para) <= limit:
            units.append(para)
            continue
        for s in re.split(r"(?<=[.!?…”\"])\s+", para):
            while len(s) > limit:
                cut = s.rfind(" ", 0, limit)
                cut = cut if cut > 0 else limit
                units.append(s[:cut].strip())
                s = s[cut:].strip()
            if s:
                units.append(s)
    out: List[str] = []
    for u in units:
        if out and len(out[-1]) + 2 + len(u) <= limit:
            out[-1] = out[-1] + "\n\n" + u
        else:
            out.append(u)
    return out


# ── the shelf and the cast ────────────────────────────────────────────────────────────────────────────────────
def shelf(site: Path) -> List[Dict[str, str]]:
    """The books on the site's shelf, in shelf order, each with its slug (the epub's file name without .epub)."""
    rows = json.loads((site / "library" / "index.json").read_text(encoding="utf-8")).get("books", [])
    return [dict(r, slug=Path(r["file"]).stem) for r in rows if str(r.get("file", "")).endswith(".epub")]


def cast(data: Path) -> Dict[str, Dict[str, Optional[str]]]:
    merged = {k: dict(v) for k, v in CAST.items()}
    f = data / "serial" / "cast.json"
    if f.is_file():
        for k, v in json.loads(f.read_text(encoding="utf-8")).items():
            merged[k] = dict(v)
    return merged


def narrator(slug: str, data: Path) -> Tuple[str, str]:
    """(voice_id, name) for a book; the operator's own voice unless the cast names another."""
    who = cast(data).get(slug) or {}
    vid = (who.get("voice_id") or os.environ.get("ELEVENLABS_VOICE_ID") or "").strip()
    return vid, (who.get("name") or "the author")


# ── the account and the call ──────────────────────────────────────────────────────────────────────────────────
def _key() -> str:
    return (os.environ.get("ELEVENLABS_API_KEY") or "").strip()


def remaining() -> Optional[int]:
    """Characters left in this billing cycle, from the account itself; None when it cannot be asked."""
    req = urllib.request.Request(f"{_API}/user/subscription", headers={"xi-api-key": _key()})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            sub = json.loads(r.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError):
        return None
    try:
        return max(0, int(sub["character_limit"]) - int(sub["character_count"]))
    except (KeyError, TypeError, ValueError):
        return None


class Refused(Exception):
    """The account will not voice with this narrator (wrong tier, voice gone). Skip the book this run."""


class Halt(Exception):
    """Stop the whole run: out of credits, rate-limited, or the service is down. The next run resumes."""


def digest(voice_id: str, text: str) -> str:
    return hashlib.sha256((voice_id + "|" + _MODEL + "|" + text).encode("utf-8")).hexdigest()


def synthesize(voice_id: str, text: str, before: str = "", after: str = "") -> bytes:
    payload: Dict[str, Any] = {"text": text, "model_id": _MODEL,
                               "voice_settings": {"stability": 0.5, "similarity_boost": 0.85, "style": 0.0,
                                                  "use_speaker_boost": True}}
    # The neighbouring text lets the voice carry the tone across a cut; it is not spoken and not billed.
    if before:
        payload["previous_text"] = before[-600:]
    if after:
        payload["next_text"] = after[:600]
    req = urllib.request.Request(f"{_API}/text-to-speech/{voice_id}?output_format=mp3_44100_128",
                                 data=json.dumps(payload).encode("utf-8"), method="POST",
                                 headers={"xi-api-key": _key(), "Content-Type": "application/json",
                                          "accept": "audio/mpeg"})
    try:
        with urllib.request.urlopen(req, timeout=_TIMEOUT) as r:
            audio = r.read()
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = json.loads(e.read().decode("utf-8")).get("detail", "")
        except Exception:  # noqa: BLE001 — the reason is a courtesy; the code decides
            pass
        reason = (detail.get("message") or detail.get("status") or "") if isinstance(detail, dict) else str(detail)
        if e.code in (401, 403, 404) and "quota" not in reason.lower():
            raise Refused(f"HTTP {e.code}: {reason}"[:200]) from None
        raise Halt(f"HTTP {e.code}: {reason}"[:200]) from None
    except (urllib.error.URLError, OSError) as e:
        raise Halt(f"network: {e}"[:200]) from None
    if not audio:
        raise Halt("empty audio")
    return audio


# ── the cast ──────────────────────────────────────────────────────────────────────────────────────────────────
_STOCK = Path(__file__).with_name("premade_voices.json")   # ElevenLabs' public stock voices: name -> id
GAP = {"heading": 1.2, "line": 0.35, "narration": 0.45}    # seconds of quiet after a piece, by its kind


def stock_voices() -> Dict[str, str]:
    return {v["name"]: v["id"] for v in json.loads(_STOCK.read_text(encoding="utf-8"))}


def build_scripts(site: Path, data: Path, log=print) -> List[str]:
    """Write script.json + cast.json for every shelf book that has none yet, with tools/serial_cast/serial.py. Free:
    it reads the epub and calls nothing. An existing cast.json is never overwritten, so a hand recast stays."""
    root = Path(__file__).resolve().parents[2] / "tools" / "serial_cast" / "serial.py"
    if not root.is_file():
        return []
    out = data / "serial" / "script"
    os.environ["SERIAL_OUT"] = str(out)
    spec = importlib.util.spec_from_file_location("serial_cast_script", root)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.OUT = out
    made = []
    for b in shelf(site):
        epub = site / "library" / b["file"]
        if epub.is_file() and not (out / b["slug"] / "script.json").is_file():
            try:
                mod.build(epub)
                made.append(b["slug"])
            except Exception as e:  # noqa: BLE001 — one odd book falls back to narration; it never stops the rest
                log(f"{b['slug']}: no cast script ({type(e).__name__}: {e}); narrator only")
    return made


def _silence(sample: bytes, seconds: float) -> bytes:
    """Silent mp3 frames shaped like a real frame of `sample` (same bitrate and rate), so they join cleanly."""
    i = sample.find(b"\xff")
    while i != -1 and not (i + 1 < len(sample) and sample[i + 1] & 0xE0 == 0xE0):
        i = sample.find(b"\xff", i + 1)
    if i == -1 or i + 4 > len(sample) or seconds <= 0:
        return b""
    h = bytearray(sample[i:i + 4])
    h[2] &= ~0x02
    rates = [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320]
    br, sr = rates[h[2] >> 4] * 1000, [44100, 48000, 32000, 44100][(h[2] >> 2) & 3]
    if not br:
        return b""
    return (bytes(h) + bytes(144 * br // sr - 4)) * max(1, int(seconds * sr / 1152))


def _untagged(audio: bytes) -> bytes:
    """The frames of one piece without its ID3 tag, so the joined chapter is one clean stream."""
    if audio[:3] == b"ID3" and len(audio) >= 10:
        return audio[10 + ((audio[6] << 21) | (audio[7] << 14) | (audio[8] << 7) | audio[9]):]
    return audio


def _episodes(slug: str, epub: Path, data: Path, owner: str) -> Tuple[List[Dict[str, Any]], str, bool]:
    """(episodes, narrator name, full cast?) for one book. Each episode holds parallel lists: pieces, voices, kinds."""
    d = data / "serial" / "script" / slug
    if (d / "script.json").is_file() and (d / "cast.json").is_file():
        cast_map = {k: v["voice"] for k, v in json.loads((d / "cast.json").read_text(encoding="utf-8")).items()}
        stock = stock_voices()

        def vid(name: str) -> str:
            return owner if name == "OWNER" else stock.get(name, "")
        eps = []
        for e in json.loads((d / "script.json").read_text(encoding="utf-8")):
            segs = [sg for sg in e["segments"] if sg["text"].strip()]
            eps.append({"n": e["episode"], "title": e["title"], "pieces": [sg["text"] for sg in segs],
                        "voices": [vid(cast_map.get(sg["who"]) or cast_map["narrator"]) for sg in segs],
                        "kinds": [sg.get("kind", "narration") for sg in segs]})
        nar = cast_map.get("narrator", "OWNER")
        return eps, ("the author" if nar == "OWNER" else nar), True
    vid, name = narrator(slug, data)
    eps = []
    for i, ch in enumerate(chapters(epub), 1):
        ps = pieces(ch["text"])
        eps.append({"n": i, "title": ch["title"], "pieces": ps, "voices": [vid] * len(ps), "kinds": ["narration"] * len(ps)})
    return eps, name, False


# ── the run ───────────────────────────────────────────────────────────────────────────────────────────────────
def plan(site: Path, data: Path) -> List[Dict[str, Any]]:
    """Every book, episode and piece, with which pieces are already on disk. Reads files; calls nothing."""
    store = data / "serial" / "pieces"
    owner = (os.environ.get("ELEVENLABS_VOICE_ID") or "").strip()
    books = []
    for b in shelf(site):
        epub = site / "library" / b["file"]
        if not epub.is_file():
            continue
        eps, name, full = _episodes(b["slug"], epub, data, owner)
        for ep in eps:
            ep["done"] = [bool(v) and (store / (digest(v, p) + ".mp3")).is_file() for p, v in zip(ep["pieces"], ep["voices"])]
        books.append({"slug": b["slug"], "title": b["title"], "author": b.get("author", ""), "narrator": name,
                      "full_cast": full, "chapters": eps})
    return books


def _join(book: Dict[str, Any], ch: Dict[str, Any], data: Path, out: Path) -> Optional[str]:
    """Write the episode's mp3 once all its pieces are voiced: pieces in order, a short quiet after each by its kind."""
    if not all(ch["done"]):
        return None
    rel = f"{book['slug']}/{ch['n']:02d}.mp3"
    dest = out / rel
    if not dest.is_file():
        dest.parent.mkdir(parents=True, exist_ok=True)
        store = data / "serial" / "pieces"
        tmp = dest.with_suffix(".part")
        sample = b""
        with tmp.open("wb") as f:
            for p, v, k in zip(ch["pieces"], ch["voices"], ch["kinds"]):
                audio = _untagged((store / (digest(v, p) + ".mp3")).read_bytes())
                sample = sample or audio
                f.write(audio)
                f.write(_silence(sample, GAP.get(k, 0.4)))
        tmp.replace(dest)
    return rel


def write_index(books: List[Dict[str, Any]], data: Path, out: Path, notes: Dict[str, str]) -> Dict[str, Any]:
    shows = []
    for b in books:
        eps = []
        for ch in b["chapters"]:
            rel = _join(b, ch, data, out)
            if rel:
                eps.append({"n": ch["n"], "title": ch["title"], "file": "/serial/" + rel,
                            "characters": sum(len(p) for p in ch["pieces"])})
        total = sum(len(p) for ch in b["chapters"] for p in ch["pieces"])
        spoken = sum(len(p) for ch in b["chapters"] for p, d in zip(ch["pieces"], ch["done"]) if d)
        shows.append({"slug": b["slug"], "title": b["title"], "author": b["author"], "narrator": b["narrator"],
                      "full_cast": b["full_cast"],
                      "chapters": len(b["chapters"]), "episodes": eps, "characters": total, "voiced": spoken,
                      "note": notes.get(b["slug"], "")})
    index = {"shows": shows}
    out.mkdir(parents=True, exist_ok=True)
    tmp = out / "index.json.part"
    tmp.write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(out / "index.json")
    return index


def run(site: Path, data: Path, budget: Optional[int] = None, reserve: int = RESERVE, dry: bool = False,
        log=print) -> Dict[str, Any]:
    """Voice what this cycle's credits allow, in shelf order, and refresh the index. Returns what it did."""
    books = plan(site, data)
    out = site / "serial"
    if budget is None:
        budget = 10 ** 12 if dry else (remaining() or 0)
    left = max(0, budget - reserve)
    spent, made, notes, halted = 0, 0, {}, ""
    store = data / "serial" / "pieces"
    store.mkdir(parents=True, exist_ok=True)
    for b in books:
        if halted:
            break
        if any(not v for ch in b["chapters"] for v in ch["voices"]):
            notes[b["slug"]] = "a voice in its cast is not configured"
            continue
        try:
            for ch in b["chapters"]:
                for i, p in enumerate(ch["pieces"]):
                    if ch["done"][i]:
                        continue
                    if len(p) > left - spent:
                        halted = "this cycle's characters are spent"
                        raise Halt(halted)
                    if dry:
                        spent += len(p)
                        continue
                    v = ch["voices"][i]
                    audio = synthesize(v, p,
                                       ch["pieces"][i - 1] if i else "",
                                       ch["pieces"][i + 1] if i + 1 < len(ch["pieces"]) else "")
                    (store / (digest(v, p) + ".mp3")).write_bytes(audio)
                    ch["done"][i] = True
                    spent += len(p)
                    made += 1
        except Refused as e:
            notes[b["slug"]] = f"waiting: the account cannot use this narrator ({e})"
            log(f"{b['slug']}: skipped, {e}")
        except Halt as e:
            halted = str(e)
    index = {} if dry else write_index(books, data, out, notes)
    result = {"budget": budget, "reserve": reserve, "spent": spent, "pieces": made, "stopped": halted or "queue done",
              "notes": notes, "dry_run": dry}
    if index:
        result["episodes"] = sum(len(s["episodes"]) for s in index["shows"])
    log(json.dumps(result))
    return result
