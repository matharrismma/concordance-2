# Sky Synth

A VST3 and CLAP instrument. Pick a body (an element, the hydrogen series, a planet with its moons,
the Sun, the solar system, the early universe) and play its chord. Built with
[nih-plug](https://github.com/robbert-vdh/nih-plug) in Rust.

## The rule

A tone is a measured frequency, or one over a measured period, moved by **whole octaves only**.
Its pitch class is exact; nothing is rounded to a piano key unless you ask for it.

- Light: 51 elements' persistent lines from NIST, each line's loudness sqrt(A / A_max) from its
  measured transition probability. Air wavelengths above 2000 angstroms are corrected to vacuum
  (frequency = c / (n_air x wavelength)). Hydrogen's three series are also recomputed from the
  Rydberg constant; tests check them against NIST's H I lines to 0.02 nm. Light is about 40 octaves
  above hearing.
- Orbits, spins and moons: NASA and JPL periods, about 16 to 36 octaves below hearing.
- The Sun: the 5-minute ringing comb (nu_max 3090 uHz, spacing 134.9 uHz).
- The early universe: Planck's acoustic peak multipoles. These are angular, not in time, so only
  their ratios carry over and the chord has no true key.

The measurements come from **`data/sky_tones.json` at the repo root**, the one table the sky page
(`src/concordance/music.py`) also reads; it is compiled into the plugin. `data/extra.json` holds only
what that table does not: the Sun's ringing, each planet's spin and other moons, hydrogen's series and
the early universe. Its planet orbits and Jupiter's four big moons point into the shared table
rather than repeating it. Where no measured strength exists, voicing weight follows the listed order.

## Levels inside levels

A tone can hold a child level: the solar system's Jupiter tone holds Jupiter's own chord (its orbit,
spin and moons), the elements chord holds each element's lines, and hydrogen's measured H-alpha line holds its three
series, each of which holds its own lines (four levels).
**Depth** sets how many levels sound. Level 1 sits within two octaves of the root; each child level is
voiced in the octave above the tone that holds it. Every child's root *is* its parent's tone, so the
levels nest exactly (tested).

Where a child's other tones do not land on the parent's pitch classes, nothing is moved by default.
`FIT.md` reports by how many cents, beside what a random pitch class would score. Turn on
**Snap levels to parent** to pull each child tone onto the nearest parent pitch class.

## Controls

| Control | What it does |
|---|---|
| Body | Which chord |
| Depth (levels) | 1 to 4 levels sounding. A chord holds at most 64 notes, filled a whole level at a time, so the finest level is what gets left out |
| Mode | *Chord on the key*: root on the key you play. *Chord in its own key*: root at the body's true pitch nearest the key you play. *Snap key to its notes*: one note, the key you play moved to the nearest note the body has (a tuning mode) |
| Tuning | *Measured*: the notes exactly as measured. *Simple ratios*: every note moved to the nearest simple whole-number ratio with the root (1:1, 5:4, 4:3, 3:2 and the rest of 5-limit just intonation), the "pure" intervals that ring without beating. *Piano keys*: every note moved to the nearest piano key. Switch between them to hear how close the measurement sits to each |
| Snap levels to parent | Child tones moved onto the parent's pitch classes |
| Attack, Release, Brightness, Gain | The sound |

## Build

Tests: `cargo test`. Bundles: `cargo xtask bundle sky_synth --release` writes
`target/bundled/Sky Synth.vst3` and `Sky Synth.clap`.

On Windows: install Rust from https://rustup.rs (it brings the MSVC build tools prompt), then in
this folder run the bundle command and copy `Sky Synth.vst3` to `C:\Program Files\Common Files\VST3`.
GitHub Actions also builds it on every change here (workflow "Sky Synth"); the Windows bundle is the
`sky-synth-Windows` artifact on the run.

Hear a body without a DAW: `cargo run --release --example render -- jupiter 2 jupiter.wav`
(no arguments lists the bodies). Add `ratios` or `piano` after the file name to hear the other tunings.

Cost: the heaviest chord (all 51 elements plus detail, 64 notes) renders about 20 times faster than
real time per voice on a small cloud machine; 12 voices of it is near the limit, ordinary bodies (3 to
15 notes) are far below it.

`clap-validator` passes the plugin on every test except four state save/load checks, which nih-plug's
own example plugin fails in the same way at the same version.

## What it does not show

It plays measurements as sound. That planets, moons and atoms can be heard as chords this way is a
choice of rule (octave moves), not a finding that they are music. Fits closer than chance are listed,
not claimed.
