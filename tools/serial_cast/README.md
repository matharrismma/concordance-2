# serial_cast — the full-cast radio-serial pipeline

Turns each novel (epub) into a radio-style serial: episodes, a cast, who speaks every line, then
voiced audio. This folder holds the code only. Book text, audio, `cast.json`/`script.json` files,
reports and keys are never committed here.

The narrator-only monthly job the site runs is `src/concordance/serial.py`. This pipeline is the
full-cast version: it reads the cast files kept on the box at `data/serial/cast/<book>.json`.

All paths are relative to the folder the scripts sit in (`ROOT`).

| Script | What it does | Reads | Writes | Paid? |
|---|---|---|---|---|
| `survey.py` | One-off look at epubs: heading count, quote count, first-person rate, repeated headings. Used to choose how each book splits. | epub paths on the command line | stdout | no |
| `serial.py` | **Episode splitting + speaker attribution.** Splits each book on its own headings (short sections ride into the next episode), gives narration to the narrator (or a POV character for first-person sections, an announcer for interstitials), attributes quoted speech to its speaker (said-tags, pronouns, action beats, two-way exchanges), and assigns voices: 3+ lines get their own voice, the rest share a minor voice by gender. | `books/*.epub` | `out/<book>/script.json`, `out/<book>/cast.json` (edit to recast), `out/REPORT.md` | no |
| `voice.py` | **Voicing.** Voices one episode, or a slice of one, with ElevenLabs. Dry run by default; checks the account's remaining characters and refuses a job larger than what is left or than `--budget`. Every request is cached by (voice, model, text), so a re-run never pays twice; segments are joined into one episode file. `--as role=Voice` recasts for one run. | `out/<book>/script.json`, `cast.json`, `premade_voices.json`, the operator's `.env` | `cache/*.mp3`, `out/<book>/audio/epNN.mp3` | **yes, with `--go`** |
| `monthly.py` | **Resume / monthly spend.** Run daily (on the desktop: Task Scheduler "RadioSerialMonthly"). When the month's allowance has reset it voices the next segments in `QUEUE` order until the next would not fit, keeping `RESERVE` characters back, then stops. Books narrated in the owner's voice are skipped until the plan can use it. Picks up where the last run stopped via the cache. | as `voice.py` | as `voice.py`, plus `monthly.log`, `monthly.lock` | **yes** |
| `premade_voices.json` | ElevenLabs' public premade voice catalog (name, id, gender, accent). No account data. | — | — | — |

## Keys

`voice.py` and `monthly.py` read `ELEVENLABS_API_KEY` and `ELEVENLABS_VOICE_ID` (the owner's
voice, used where the cast says `OWNER`) from the `.env` named by `SERIAL_ENV`, else `ROOT/.env`.
They are never printed and never written to any output.

## Run

```
python serial.py                      # build scripts and casts (free)
python voice.py the-door 1            # dry run: what episode 1 would cost
python voice.py the-door 1 --go       # voice it
python monthly.py                     # spend this month's characters in queue order
```
