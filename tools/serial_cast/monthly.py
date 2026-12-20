"""Spend this month's ElevenLabs characters on the radio serial, in order, and stop.

The owner (2026-12-20): "Just build what you can each month. We don't have to do them all but I
want to use my credits each month."

Runs once a day from Windows Task Scheduler (task "RadioSerialMonthly"). Each run reads what the
account has left; when the month's allowance has reset, it voices the next segments in QUEUE order
until the next one would not fit, keeping RESERVE characters back. A book narrated in the owner's
own voice is skipped while the plan cannot use that voice (free tier) and picked up automatically
once it can. Finished episodes are joined into out/<book>/audio/epNN.mp3. Nothing is ever voiced
twice: every request is cached in cache/. Log: monthly.log.

Turn it off:  schtasks /Delete /TN RadioSerialMonthly /F
"""
import datetime, hashlib, json, os, sys, time, urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import voice as V  # noqa: E402

ROOT = V.ROOT
QUEUE = ["the-dancing-plague", "the-door", "kings-of-appalachia-the-line", "kings-of-appalachia-the-keeping",
         "tell-me-you-got-that", "treebound", "molasses"]   # apokalypsis waits for the owner's word
RESERVE = 200
LOG = ROOT / "monthly.log"
LOCK = ROOT / "monthly.lock"


def log(msg):
    line = f"{datetime.datetime.now():%Y-%m-%d %H:%M} {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def plan(key, owner_ok):
    voices = {v["name"]: v["id"] for v in json.loads((ROOT / "premade_voices.json").read_text(encoding="utf-8"))}
    owner_id = V.env("ELEVENLABS_VOICE_ID")
    for book in QUEUE:
        d = ROOT / "out" / book
        cast = {k: v["voice"] for k, v in json.loads((d / "cast.json").read_text(encoding="utf-8")).items()}
        uses_owner = "OWNER" in cast.values()
        if uses_owner and not owner_ok:
            continue
        for ep in json.loads((d / "script.json").read_text(encoding="utf-8")):
            for s in ep["segments"]:
                name = cast.get(s["who"]) or cast["narrator"]
                vid = owner_id if name == "OWNER" else voices[name]
                h = hashlib.sha256(f"{vid}|{V.MODEL}|{s['text']}".encode()).hexdigest()
                yield book, ep, s, vid, h


def assemble(book):
    """Join every fully voiced episode of a book that has no file yet."""
    d = ROOT / "out" / book
    cast = {k: v["voice"] for k, v in json.loads((d / "cast.json").read_text(encoding="utf-8")).items()}
    voices = {v["name"]: v["id"] for v in json.loads((ROOT / "premade_voices.json").read_text(encoding="utf-8"))}
    owner_id = V.env("ELEVENLABS_VOICE_ID")
    (d / "audio").mkdir(exist_ok=True)
    for ep in json.loads((d / "script.json").read_text(encoding="utf-8")):
        out_f = d / "audio" / f"ep{ep['episode']:02d}.mp3"
        if out_f.exists():
            continue
        parts = []
        for s in ep["segments"]:
            name = cast.get(s["who"]) or cast["narrator"]
            vid = owner_id if name == "OWNER" else voices[name]
            f = V.CACHE / (hashlib.sha256(f"{vid}|{V.MODEL}|{s['text']}".encode()).hexdigest() + ".mp3")
            if not f.is_file():
                break
            parts.append((s, f.read_bytes()))
        else:
            out, sample = [], None
            for s, audio in parts:
                if audio[:3] == b"ID3":
                    audio = audio[10 + ((audio[6] << 21) | (audio[7] << 14) | (audio[8] << 7) | audio[9]):]
                sample = sample or audio
                out += [audio, V.silence(sample, V.GAP.get(s["kind"], 0.4))]
            out_f.write_bytes(b"".join(out))
            log(f"episode done: {book} ep{ep['episode']:02d} ({len(parts)} segments) -> {out_f.name}")


def main():
    if LOCK.exists() and time.time() - LOCK.stat().st_mtime < 6 * 3600:
        return log("another run is going; skipped")
    LOCK.write_text(str(os.getpid()))
    try:
        key = V.env("ELEVENLABS_API_KEY")
        sub = json.loads(V.call("/user/subscription", key))
        left = sub["character_limit"] - sub["character_count"] - RESERVE
        owner_ok = sub["tier"] != "free"
        if left < 50:
            return log(f"nothing to spend ({sub['tier']}: {sub['character_count']:,}/{sub['character_limit']:,} used)")
        V.CACHE.mkdir(exist_ok=True)
        spent, n, touched = 0, 0, set()
        for book, ep, s, vid, h in plan(key, owner_ok):
            f = V.CACHE / f"{h}.mp3"
            if f.is_file():
                continue
            if len(s["text"]) > left - spent:
                break
            try:
                f.write_bytes(V.call(f"/text-to-speech/{vid}?output_format=mp3_44100_128", key,
                                     {"text": s["text"], "model_id": V.MODEL, "voice_settings": V.SETTINGS}))
            except urllib.error.HTTPError as e:
                log(f"stopped: HTTP {e.code} {e.read()[:200].decode('utf-8', 'ignore')}")
                break
            spent += len(s["text"]); n += 1; touched.add(book)
            last = f"{book} ep{ep['episode']:02d}"
        log(f"voiced {n} segments, {spent:,} characters" + (f", up to {last}" if n else "") +
            f" ({sub['tier']}; {'own voice usable' if owner_ok else 'own-voice books waiting for a paid plan'})")
        for b in touched:
            assemble(b)
    finally:
        LOCK.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
