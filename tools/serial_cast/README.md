# serial_cast — the full-cast radio-serial pipeline

Turns each novel (epub) into a radio-style serial: episodes, a cast, who speaks every line, then
voiced audio. This folder holds the code only. Book text, audio, `cast.json`/`script.json` files,
reports and keys are never committed here.

The box runs it: `tools/serial_render.py` (daily, `deploy/nh-serial.timer`) calls `serial.py` here for any shelf book
with no script yet (`SERIAL_BOOKS=site/library`, `SERIAL_OUT=data/serial/script`), then `src/concordance/serial.py`
voices the next pieces with what is left of the month's characters and joins finished episodes into `site/serial/`.
A book with no script falls back to its chapters read by the narrator alone. Edit a book's `cast.json` on the box to
recast; it is never overwritten.

All paths are relative to the folder the scripts sit in (`ROOT`).

| Script | What it does | Reads | Writes | Paid? |
|---|---|---|---|---|
| `survey.py` | One-off look at epubs: heading count, quote count, first-person rate, repeated headings. Used to choose how each book splits. | epub paths on the command line | stdout | no |
| `serial.py` | **Episode splitting + speaker attribution.** Splits each book on its own headings (short sections ride into the next episode), gives narration to the narrator (or a POV character for first-person sections, an announcer for interstitials), attributes quoted speech to its speaker (said-tags, pronouns, action beats, two-way exchanges), and assigns voices: 3+ lines get their own voice, the rest share a minor voice by gender. | `books/*.epub` | `out/<book>/script.json`, `out/<book>/cast.json` (edit to recast), `out/REPORT.md` | no |
| `voice.py` | **Voicing.** Voices one episode, or a slice of one, with ElevenLabs. Dry run by default; checks the account's remaining characters and refuses a job larger than what is left or than `--budget`. Every request is cached by (voice, model, text), so a re-run never pays twice; segments are joined into one episode file. `--as role=Voice` recasts for one run. | `out/<book>/script.json`, `cast.json`, `premade_voices.json`, the operator's `.env` | `cache/*.mp3`, `out/<book>/audio/epNN.mp3` | **yes, with `--go`** |

## Keys

`voice.py` (for one-off pilots on a desktop) reads `ELEVENLABS_API_KEY` and `ELEVENLABS_VOICE_ID` (the owner's
voice, used where the cast says `OWNER`) from the `.env` named by `SERIAL_ENV`, else `ROOT/.env`.
They are never printed and never written to any output.

## Run

```
python serial.py                      # build scripts and casts (free)
python voice.py the-door 1            # dry run: what episode 1 would cost
python voice.py the-door 1 --go       # voice it
```

The stock voice list (ElevenLabs' public premade voices: name, id, gender, accent) is `src/concordance/premade_voices.json`.
