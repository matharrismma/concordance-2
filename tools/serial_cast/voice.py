"""Voice a radio-serial episode (or a slice of one) from out/<book>/script.json + cast.json.

SPENDS ElevenLabs characters. It reads the account's remaining characters first and refuses to start
when the job is bigger than what is left, or bigger than --budget. Default is a dry run.

  python voice.py the-door 1                      # dry run: what it would cost
  python voice.py the-door 1 --go                 # voice the whole episode
  python voice.py the-door 1 --segs 10-40 --go    # a slice (a pilot)
  python voice.py the-door 1 --as narrator=George # recast for this run only

Audio for every request is cached by (voice, model, text) in cache/, so a re-run or a resumed run
never pays twice. The episode file is the segments joined with short silences, in out/<book>/audio/.
The API key and the operator's voice id are read from the .env and never printed.
"""
import argparse, hashlib, json, os, re, sys, time, urllib.error, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENV = Path(os.environ.get("SERIAL_ENV", ROOT / ".env"))   # the operator's .env; never committed
API = "https://api.elevenlabs.io/v1"
MODEL = "eleven_multilingual_v2"
CACHE = ROOT / "cache"
GAP = {"heading": 1.2, "line": 0.35, "narration": 0.45}
SETTINGS = {"stability": 0.5, "similarity_boost": 0.8, "style": 0.0, "use_speaker_boost": True}


def env(name):
    m = re.search(r"^" + name + r'=\s*"?([^"\r\n]+)', ENV.read_text(encoding="utf-8"), re.M)
    if not m:
        sys.exit(f"{name} missing from {ENV}")
    return m.group(1).strip()


def call(path, key, body=None):
    req = urllib.request.Request(API + path, headers={"xi-api-key": key, "Content-Type": "application/json",
                                                      "accept": "audio/mpeg" if body else "application/json"},
                                 data=json.dumps(body).encode() if body else None, method="POST" if body else "GET")
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def silence(sample_mp3: bytes, seconds: float) -> bytes:
    """Silent MP3 frames built from the header of a real frame ElevenLabs returned (same rate, same mode)."""
    i = sample_mp3.find(b"\xff")
    while i != -1 and not (i + 1 < len(sample_mp3) and sample_mp3[i + 1] & 0xE0 == 0xE0):
        i = sample_mp3.find(b"\xff", i + 1)
    if i == -1:
        return b""
    h = bytearray(sample_mp3[i:i + 4]); h[2] &= ~0x02  # no padding bit
    rates = [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320]
    br = rates[h[2] >> 4] * 1000; sr = [44100, 48000, 32000][(h[2] >> 2) & 3]
    size = 144 * br // sr
    frame = bytes(h) + bytes(size - 4)
    return frame * max(1, int(seconds * sr / 1152))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("book"); ap.add_argument("episode", type=int)
    ap.add_argument("--segs", help="a slice, e.g. 10-40 (1-based, inclusive)")
    ap.add_argument("--as", dest="recast", action="append", default=[], help="role=VoiceName, this run only")
    ap.add_argument("--budget", type=int, default=0, help="refuse a job larger than this many characters")
    ap.add_argument("--go", action="store_true", help="actually voice it (spends characters)")
    ap.add_argument("--name", help="output file name")
    a = ap.parse_args()

    d = ROOT / "out" / a.book
    script = json.loads((d / "script.json").read_text(encoding="utf-8"))
    cast = {k: v["voice"] for k, v in json.loads((d / "cast.json").read_text(encoding="utf-8")).items()}
    for r in a.recast:
        role, v = r.split("=", 1); cast[role] = v
    ep = next(e for e in script if e["episode"] == a.episode)
    segs = ep["segments"]
    if a.segs:
        lo, hi = (int(x) for x in a.segs.split("-")); segs = segs[lo - 1:hi]
    voices = {v["name"]: v["id"] for v in json.loads((ROOT.parents[1] / "src" / "concordance" / "premade_voices.json").read_text(encoding="utf-8"))}
    key = env("ELEVENLABS_API_KEY")

    def vid(role):
        name = cast.get(role) or cast["narrator"]
        return env("ELEVENLABS_VOICE_ID") if name == "OWNER" else voices[name], name

    CACHE.mkdir(exist_ok=True)
    todo, need = [], 0
    for s in segs:
        v, name = vid(s["who"])
        h = hashlib.sha256(f"{v}|{MODEL}|{s['text']}".encode()).hexdigest()
        cached = (CACHE / f"{h}.mp3").is_file()
        todo.append((s, v, name, h, cached))
        need += 0 if cached else len(s["text"])
    sub = json.loads(call("/user/subscription", key))
    left = sub["character_limit"] - sub["character_count"]
    roles = sorted({f"{s['who']}→{n}" for s, _, n, _, _ in todo})
    print(f"{a.book} ep {a.episode} '{ep['title'][:60]}': {len(todo)} segments, {need:,} new characters "
          f"(account: {sub['tier']}, {left:,} left this cycle)")
    print("  voices:", ", ".join(roles))
    if need > left:
        sys.exit("  refused: more than the account has left")
    if a.budget and need > a.budget:
        sys.exit(f"  refused: more than --budget {a.budget}")
    if "OWNER" in {n for _, _, n, _, c in todo if not c} and sub["tier"] == "free":
        sys.exit("  refused: the operator's own voice needs a Creator plan or above")
    if not a.go:
        print("  dry run — add --go to voice it"); return

    out, sample = [], None
    for i, (s, v, name, h, cached) in enumerate(todo, 1):
        f = CACHE / f"{h}.mp3"
        if not cached:
            for attempt in range(4):
                try:
                    f.write_bytes(call(f"/text-to-speech/{v}?output_format=mp3_44100_128", key,
                                       {"text": s["text"], "model_id": MODEL, "voice_settings": SETTINGS}))
                    break
                except urllib.error.HTTPError as e:
                    detail = e.read()[:300].decode("utf-8", "ignore")
                    if e.code in (429, 500, 502, 503) and attempt < 3:
                        time.sleep(5 * (attempt + 1)); continue
                    sys.exit(f"  stopped at segment {i}: HTTP {e.code} {detail}  (finished segments are cached; re-run resumes)")
        audio = f.read_bytes()
        if audio[:3] == b"ID3":  # drop each piece's tag so the joined file is one clean frame stream
            audio = audio[10 + ((audio[6] << 21) | (audio[7] << 14) | (audio[8] << 7) | audio[9]):]
        sample = sample or audio
        out.append(audio); out.append(silence(sample, GAP.get(s["kind"], 0.4)))
        print(f"  {i}/{len(todo)} {name:8} {'cache' if cached else 'new  '} {len(s['text']):5} chars", flush=True)
    adir = d / "audio"; adir.mkdir(exist_ok=True)
    name = a.name or f"ep{a.episode:02d}" + (f"_segs{a.segs}" if a.segs else "") + ".mp3"
    (adir / name).write_bytes(b"".join(out))
    print("  wrote", adir / name)


if __name__ == "__main__":
    main()
