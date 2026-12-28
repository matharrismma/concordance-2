# Changelog

## 2026-12-28

- The Precepts are set (the owner, 2026-12-28): `docs/PRECEPTS.md`, twelve fixed rules, each with its verse. The first ten
  are the fixed rules of `docs/FIXED_AND_FLEXIBLE.md`, which now points there. Two are new: point to Christ, never stand
  in His place; judge by the fruit. Documents only; no page or code changes.
- Precept 6 says what is free (the owner, 2026-12-28): families and all checking, with no account. The paid account is for
  businesses: a solution customized to their need. This widens the paid keeping of D-2 in `conductor/CANON_CORRECTIONS.md`.
- The Shema stands at the head of the Precepts, unnumbered, above the twelve (the owner, 2026-12-28: "12+1").
- The Shema card (`card_n_6d9c7ed3a175`) cited Deuteronomy 6:4-9, stopped at verse 7 and named no translation. It now shows
  all six verses from the World English Bible and says so. A row in `card_corrections.json` may name a passage (`web`),
  which is read from the held Bible, never retyped; where the Bible is not held the card is left alone.
- The word-by-word Hebrew gives back the large letters it lost: "hear" and "one" in Deuteronomy 6:4 were each a letter
  short, as was "belly" in Leviticus 11:42. The tagged table stopped reading a word at an enlarged letter. The verse
  card holds the word whole, and `scripture.whole_words` takes it from there, in the verse, the word lookup and the
  occurrences of a word study.

## 2026-12-27

- The Bible reader has a Listen button (the owner chose the reader, 2026-12-27): the open chapter of the 66 books, read by
  Ron Altman in LibriVox's complete World English Bible (public domain), streamed from archive.org and only once
  pressed. `site/bible-audio.js` plays it; `site/bible-audio.json` says which of the recording's 124 files each of the
  1,189 chapters is in, and the second it starts and ends. Each start was found by a speech recogniser hearing the
  announcement or the opening words; 30 chapters checked again with a larger one, 30 right. The reader says "End of
  chapter N", and announces 1 Chronicles 19 as "Chapter 20" (the words are chapter 19). A whole chapter that has the
  recording drops the browser's Read aloud; a few verses, and the books beyond the 66, keep it.

## 2026-12-26

- The family tree (the owner's brief, 2026-12-25): `site/family.html`, `family.py`, `family_formats.py`, in the Keep door.
  A parent and child link is in the tree only while a source that states it is attached, with its exact words and how it
  identifies the people. "Confirmed" is worked out from the proof at every read and never stored, so it cannot be set by
  hand. Relatives join by a one-use link and propose; a reviewer accepts, keeps as a lead, or declines; who and when is
  logged. An obituary enters the whole family at once. Leads and searches are kept apart. Trees are private until opened;
  the public view withholds anyone who may be living. Out as GEDCOM 5.5.1 or JSON, back in the same way (another
  program's links arrive as leads). Requests are signed with the keeping's own key: no account, email or phone.
  Strands (the owner, 2026-12-26: "think of genetics as a multi strand lattice"): descent drawn as a lattice, each person
  once, with the Y, mitochondrial and X strands and the average share, added where lines rejoin. No DNA is held.
  `GET /family/obituaries` searches the Chattanooga library's open obituary index once `tools/build_obituaries.py` has made
  `data/obituaries.db`. This replaces the first family tree page (#135, `kin.py`), never live; its obituary search stays.
  Four routes: `POST /family/do`, `GET /family/tree`, `GET /family/export`, `GET /family/obituaries`. Why this and not Gramps Web: `docs/FAMILY.md`.

## 2026-12-20

- The .com desk works again: narrowhighway.com/mcp is the V3 engine's eight tools (since 2026-12-19), so the desk's
  own example answered "unknown tool: ask". On narrowhighway.com the desk now sends its MCP calls to
  api.narrowhighway.com/mcp (CORS-open); pages, /capabilities and /s/ links stay on .com. Measured in Chromium against
  the live sites with the patched page: the "wrong one" example reads "That does not hold" (speed of light, off by
  +207,542 m/s); the doors list 102 tools (18/18/11/37); before, "unknown tool: ask" and 8 tools.
- One endpoint table, said the same way everywhere: `capabilities.ENDPOINTS` (also in `GET /capabilities` →
  `endpoints`), llms.txt, connect.html, .well-known/mcp.json, docs/DOOR.md. .com/mcp = the checker alone (8 tools);
  api.narrowhighway.com/mcp = the whole house; .org/mcp/witness = Scripture, read-only. Listing copy and both
  registry manifests point at api. with the live registry name `com.narrowhighway/concordance`.
- The public benchmark figure is V3's (1,916 cases, 0 FP, 0 FN, re-run 2026-12-20), not the old 60-case set:
  connect.html, llms.txt, DOOR.md, BENCHMARK.md (marked superseded for the live engine).

## 2026-12-19

- Keep is each person's own database (the owner, 2026-12-19): opening Your keeping with your verses joins this browser's
  kept list with the one in your signed profile, and from then on both keep it. The profile holds it LOCKED
  (`kept_locked`, AES-GCM; the key is SHA-256 of your own Ed25519 signature over one fixed sentence, so only your
  verses make it): a reader who knows your fingerprint sees a locked box, never the passages or quotes. "Let go" while
  open lets go in both. Measured in three fresh browsers on one key: kept on one, read on the next, let go there, gone on the third.
- Other work (the owner: "Yes, one Other work door"): `site/other.html` lists the pages that do other good work than
  the one question (practice, everyday tools, agent builders, the engine explaining itself, the workshop). They leave the
  bar's rooms and the doors' views (`shell.js` ROOMS, `doors.py` DOOR_VIEWS); every address still opens. Linked from the
  desk footer, About and the tools list. The operator panel and the old front doors stay unlinked, as before.
- Every verse named on a page leads back to the passage: the bar (`shell.js`, 46 of 49 pages) links "John 3:16",
  "1 Cor 13:4-7", "Ps 23:1" to `/bible.html?ref=`, including content that arrives later. Only chapter:verse is linked;
  links, fields, code, buttons and the reader's verse rows are left alone (`data-no-verse-links` opts out). Before, 9
  pages linked any verse back.
- Keep joins the passage panel: "Keep this passage" (`NHKeep`, this browser only, never sent); `profile.html` lists
  what was kept, each with "Let go".

## 2026-12-18

- The land under the sky (the owner: "Land under the sky and the village", then "go on all of them"). `site/land.html`
  (Find door, beside the sky): the 72 places of `bible_places.py` on a map, each pinned one with "See it in Google Earth"
  (an `earth.google.com/web/@lat,lon` link: free, no key), disputed places with their candidates, the 5 unlocatable
  ones listed with no pin, and "Download for Google Earth" (a KML built in the page: Old/New Testament folders).
  Eight journeys (`bible_places.JOURNEYS`: Nazareth to Bethlehem, Abraham, the Exodus, Paul's three journeys and the
  voyage to Rome, the seven churches), measured by straight lines over the globe between the stops the table holds; a
  stop it does not hold (Perga, Iconium, Lystra, Derbe, Troas, Miletus, Myra, Antioch of Pisidia) is named, never
  guessed. Each journey shows on the map and downloads as a Google Earth tour. Measured: Nazareth to Bethlehem 111.2 km
  on the sphere (the WGS84 geodesic is 110.9 km), 3.7 days at an assumed 30 km a day, stated as an assumption;
  Paul's second journey 3,625 km over the stops held. `GET /places?journey=`, `?journeys=1`, `?q=` (the places a
  sentence names and the distances between them).
- The levels tour comes back down: after the galaxy, a last stop "Down to the land" (Psalm 115:16) opens the land page
  or Jerusalem in Google Earth.
- Every expert meets the land: `faces.compose` adds `land` (the places a question names, whole capitalised words, with
  their verses, Google Earth links and the distances between them; a named journey comes whole). Empty when no place
  is named. The Planner's scope gains journey, how far, travel, route. The desk shows it under "On the land".
  `tests/test_land.py` (6, no corpus needed).
- The village has a page (`site/village.html`, palette and the Walk door): the 18 faces from `GET /faces`, each with what it
  keeps; pick one (or let the words choose) and ask, through `POST /face`; a cry for help gets the help lines first. The
  passage panel links the face a passage fits (`/village.html?face=`). Each sky tour stop's verse now ends in "Read it"
  (`/bible.html?ref=`), so Word and Sky link both ways.
- Here: every layer at one passage (`here.py`, `GET /here?ref=`, bible.html "At this passage, across the project"). The
  land: places the passage names or that carry its chapter (`bible_places`), with a Google Earth link where a place has
  coordinates; a disputed place stays marked disputed with its candidates, an unlocated one gets no pin. The sky: the
  levels tour and "The word that rang" stops in its chapter. The village: the face its words fit (`faces.route`), or
  none. The numbers: a button hands the passage to the checker. Adds no data and no store. `tests/test_here.py` (5).
- narrowhighway.org opens on the sky (the owner: "Yes, .org opens on the Sky"): `home_for` lands the witness face on
  `sky.html`, which reads `/` (or `#tour`) as the levels tour and heads the page "The heavens declare" (Psalm 19:1). The
  .com front door is unchanged. `NH_ORG_HOME=console` puts the Console back. `tests/test_clean_urls.py` (+1).
- Levels tour, atom to galaxy (`music.tour()`, `GET /music?scope=tour`, sky.html Guide and Listen): five levels, each
  with a verse, a size, and the ratios between its measured frequencies set beside the simplest fraction near them,
  what holds each one there (a law, gravity, or nothing known) and its chance (the share of its octave as close to a
  fraction as simple). Hear each pair one after the other, then together, at one whole-octave shift. Measured:
  hydrogen H-alpha:H-beta 27:20 and H-beta:H-delta 32:27 to 0.01 cent of the Rydberg law; H-alpha:H-gamma is 13.8 cents
  off a fifth and on the law's 189:125. Sun: overtones 134.9 uHz apart, loudest ~22.9 steps up (neighbours ~24:23).
  Europa:Io +6.3 and Ganymede:Europa +12.7 cents off 2:1, held by gravity (chance 1 in 48, 1 in 24); Callisto:Ganymede
  -0.5 cents off 7:3 (1 in 146), nothing known holds it. Pluto:Neptune +5.3 off 3:2, held (1 in 57); Earth:Venus +0.6
  off 13:8 (1 in 49), Saturn:Jupiter -11.6 off 5:2 (1 in 13), Neptune:Uranus -33.7 off 2:1 (1 in 18), none held. Galaxy:
  bar:Sun 1.29 +/- 0.12, a band holding 6:5, 5:4, 9:7, 4:3 and 7:5; the measurement cannot tell, and the tour says so.
- `data/sky_tones.json` gains two levels: the Sun's ringing (Kjeldsen & Bedding 1995, nu_max 3090 uHz, step 134.9 uHz;
  shift +17) and the Milky Way (Reid & Brunthaler 2020 Sun 30.32 +/- 0.27 km/s/kpc; Portail et al. 2017 bar 39.0 +/- 3.5;
  shift +61). A tone whose published error is wider than the 25-cent window (the bar: 149 cents) is left out of the
  shared-pitch-class count. The Listen wheel draws all five levels.
- The ratio finder (`ratio_finder.py`, `GET /music?scope=ratios`, "Simple ratios" in the sky's Listen panel): within
  each group of `data/sky_tones.json` (an element's lines, Jupiter's four moons, the nine planets) every pair of tones
  is checked for a simple ratio p : q (p up to 6, within 17 cents, unison left out), and the count is set beside a
  measured chance: the same number of random tones over the same span (log scale), 2,000 times, seed 1. Measured:
  atoms 32 found / 39.6 by chance (p 0.91), moons 2 / 0.7 (p 0.14), planets 2 / 2.0 (p 0.60), all 36 / 42.4 (p 0.86):
  about what chance gives at the headline setting. Across six settings (p up to 4/6/9, 10 or 17 cents) the moons beat
  chance once (up to 4, 17 cents: 2 / 0.3, p 0.04, the Laplace 1 : 2 : 4 lock), and atoms come out under chance at the
  looser settings (close fine-structure pairs never count); with 18 tries one small p is about chance. Found and named:
  Neptune : Pluto 3 : 2 (+5.3 cents), Io : Europa 2 : 1 (+6.3), Jupiter : Saturn 5 : 2 (-11.6), Europa : Ganymede 2 : 1
  (+12.7). Hydrogen checked apart as the exact case: every Balmer line meets Rydberg's whole-number ratio to the red
  line within 0.01 cent (27 : 20, 189 : 125, 8 : 5, 81 : 49, 27 : 16). The Sun and the Milky Way (added the same day by the levels tour) are left out of the count: the Sun's
  overtones are evenly spaced by construction and its span is too narrow for the null, and the bar's error (149 cents)
  is wider than the window. `tests/test_ratio_finder.py` (6).

## 2026-12-17

- Sky Synth (`plugins/sky-synth/`, Rust, nih-plug): a VST3 and CLAP instrument that plays a body's chord: 51
  elements, hydrogen's three series (Rydberg), the Sun's 5-minute ringing, the solar system, each planet with its spin
  and moons, the early universe's peaks. Reads `data/sky_tones.json` at build time; `plugins/sky-synth/data/extra.json`
  adds only what that table lacks. Tones move by whole octaves only. Levels nest: a tone holds its child level's chord
  in the octave above it, up to four levels (elements, H-alpha, the series, their lines); a "Snap levels to parent"
  switch pulls children onto the parent's pitch classes, and `FIT.md` lists how far they sit without it, beside chance.
  Modes: chord on the key, chord in the body's own key, snap a key to the body's notes. Measured: 10 Rust tests (H
  lines against NIST to 0.02 nm, Laplace lock, Mercury 3:2, Neptune-Pluto 3:2, exact nesting, rendered partials);
  clap-validator: 32 pass, 8 skipped, 4 fail; the 4 are state tests nih-plug's own example fails the same way. Workflow "Sky Synth"
  builds Windows, macOS and Linux bundles. A Tuning switch plays a body as measured, moved to the nearest simple
  ratios (5-limit just intonation), or moved to the nearest piano keys, so the three can be heard side by side.

- Every level, one tone rule (`music.py`, `data/sky_tones.json`, `GET /music?scope=levels|moons`): the atoms (215
  NIST persistent and Balmer lines, 51 groups), Jupiter's four moons (JPL periods) and the nine planets (NASA periods)
  share one table and one rule: a tone is the measured frequency times 2^k, one whole k per level, the k that puts the
  level's geometric mean nearest A 440. Measured: atoms k = -41, moons +28, planets +37. Pitch class is exact. Shared
  pitch classes within 25 cents, against chance: atoms-moons 37 (35.8 expected), atoms-planets 71 (80.6), moons-planets
  3 (1.5); counted, not interpreted. Air lines (above 2000 A) are read as f = c/(n_air·λ), n_air 1.000277, as in resonance.py. Listen panel: an octave wheel with the three levels as rings, a Play per level,
  and the levels played together. The same table is the source for the separate plug-in work.

- The sky (`sky.py`, `site/sky.html`): the keeping drawn as lights you fly through (drag to turn, scroll to fly
  closer, W A S D / Q E / R F), after the owner pointed at a 3D map of Scripture and asked for its ways of
  organising. A light is a public card; a line is a link the keeping already holds (a connection card or a card's own
  link such as `comments_on`); the member_of/part_of skeleton is not drawn. Sort: by kind (a ring per layer, the
  fewest nearest the center), by book (a ring per part of the canon, in the Bible's order), by testament, a part or
  book as a line through the center in chapter order, and the Tonnetz: a triangle lattice whose three axes are three
  kinds of link (the canon, words, commentary), with the count of lights on their own axis and of closed triangles
  reported. A light's book comes only from its own fields (extra.book, source.ref, a subject that is a reference, a
  verse card's id); a light without one takes the book its lines point at most and is marked `links`. Guide walks the
  storyboards (`/narratives`) and each part of the canon; Connect finds the shortest chain of lines between two
  lights; Layers shows one shelf family alone; Search reaches the wider keeping. An opened verse shows its lines with
  their seals, the commentary held on it (`/commentary`) and its cross-references (`/tsk`). The sky is a sample (the
  most-linked lights of each layer in turn, 9,000 by default, `cap` up to 20,000), and says so. Doors:
  `/graph?scope=sky|light|path`. Measured: `tests/test_sky.py` (7) on a fixture corpus; the page was driven in
  Chromium on a 7,255-card synthetic keeping (no errors; Tonnetz placed 900, 697 on their own axis). Not yet run
  against the box's ~925k cards: the build's time and memory there are unmeasured.
- The word that rang (`resonance.py`, `GET /resonance`, a guide on the sky): the owner asked to tie the sky to the
  question of music and the universe. Seven verses on creation by speech, each beside a measurement recomputed from
  named constants (CODATA 2018, NIST ASD, Planck 2018, JPL, GW170817): the Compton frequencies counted in octaves,
  hydrogen's Balmer lines (predicted to within 0.010 nm), the acoustic peaks of the early universe, the stretch of
  its light, the 1:2:4 resonance of Jupiter's moons, and two places the picture breaks (n_s is 8.4 sigma from the
  flat spectrum an instant strike would give; no medium to move through has been found). Each stop says what it
  does not show. Framed on every response as a reading, not a finding: the pairing is ours. The Tonnetz panel now
  names the musical interval each axis stands in for. Measured: `tests/test_resonance.py` (3).

## 2026-12-16

- The statement bank: language as found statements and the words they use (`bank.py`, `site/bank.html`). The owner:
  "create a bank of statements and a vocabulary. It should be able to read a book to you or have a discussion", and
  then "I meant for language overall." One bank for every text a node holds. `tools/seed_bank.py` feeds a source into
  `data/bank/<id>/` (gitignored): `bible` (the WEB, one statement per verse, public), `script` (episode scripts made
  for a voice: `[CHAPTER]`, `[BREAK]`, `[HOLD n]`, production notes dropped) and `text` (plain text, sections at
  "Chapter N" or "# Heading" lines). Each statement is verbatim and placed (a verse, or episode, chapter and
  paragraph). The vocabulary counts every word per source and names the statements that hold it, with the dictionary's
  meaning where the node has one. Doors: `/bank`, `/bank/statements`, `/bank/word`, `/bank/read` (pieces of at most
  1,200 characters, split between sentences, markers as seconds of silence) and `/bank/ask` (statements from every
  visible source ranked by shared words, cited, plus two questions back built from those statements; it says when the
  bank does not use the question's words). Reading goes through `/speak`, so the paid-door rule holds. A source is
  private to the operator (the Helm token) unless seeded `--public`; to anyone else it is not held. Measured on one
  script source, Apokalypsis (not committed): 12 sections, 5,150 statements, 71,504 words (3,820 distinct). Tests use
  invented texts.

## 2026-12-13

- A probe keeps no deck. `/ask` and `/console` keep a person's words in a deck unless the request says
  `{"keep": false}`, and recall then counts that deck as a conversation. The live assay's 19 `/ask` probes and three
  probe tools (`ask_probe`, `family_battery`, `probe_usefulness`) did not say it. On the box, 8,641 of the 9,979 decks
  (52.7 of 57.4 MB) held nothing but their questions, 874 of the 881 opened this month among them. Recall counted
  them as people: at least 16 of its 65 cards at the group tier stand there only on the probes' count, and 9 more are
  lifted to useful (a deck is counted as a probe's only when every question in it is one of these tools'). The assay's wire now sends `keep: false` on those two doors unless a probe says otherwise, and each tool
  says it in its own request. `tests/test_probes_keep_nothing.py` reads the doors that keep a deck from the routes, so
  a new one cannot be missed. The decks and the recall counts already on the box are unchanged: removing them is the
  owner's call, on a list.

- The onboard Bible. The owner asked for an onboard copy of the Bible with a word numbering tool, so our language can
  be built from a source, and set the first rule: the Words in Red come first, and where Jesus does not speak we go
  down the chain. `src/concordance/onboard.py` reads one pinned edition, the World English Bible (Updated, American
  spelling, eBible's `engwebp_usfm.zip`), and refuses any zip whose sha256 is not the pinned one. It never extracts or
  edits the text. Every word gets an address, BOOK.chapter.verse.n (JHN.3.16.2 is "God"); footnotes, headings and
  introductions take no number, and a Psalm's title is verse 0. Each word carries the source's own Words in Red flag.
  `tools/onboard_bible.py` builds the index and reads it: a word's every use with the Words in Red first, the first
  rule for a word, one verse, one address. From the pinned zip: 66 books, 31,098 verses holding words (five verse
  markers hold only a footnote), 757,243 words, 40,896 of them in red across 2,059 verses. The first rule here reads
  the use of a word, never a ruling on a topic. The source's Strong's tags are a machine alignment with many wrong
  links; they are kept as given and every read of them says so. The built index is derived data under
  `data/onboard/` and is not committed. Nothing on the site reads it yet.

## 2026-12-12

- The decomposer. The hive could dig, fill, connect and cut, and nothing judged whether a part of the village still fits,
  or turned what does not fit into food for what grows next. `tools/decomposer.py` judges every scope word, shelf name,
  card path and live want by its fit, never its use or its age. A part fits, fits elsewhere (a move is proposed), fits
  nowhere (a breakdown is proposed, and each piece is named with what it would feed), or is unknown (it is left alone,
  and it becomes a question). The referee is the labelled questions and the village walk's counts. Every proposal then
  passes the Conductor's own gates in order: evidence present, never a protected part, two kinds of evidence, two
  judges, a waiting window. The furthest it can go is ready for the owner's yes, and there is no apply. Judges sit on a
  bench kept in a file and rule in a file. A model's ruling counts only once its agreement with people's has been
  measured. The rules are frozen at version 1.0, and their hash is pinned. It runs in the hive as `decompose`, right
  after `village`, and loads no keeping. The first round, on the box's own files: 166 of the 166 parts the referee can
  see fit, and it can see 166 of 400. 216 scope words wait for a labelled question that says them. SOP-15,
  `docs/SOP/DECOMPOSER.md`; `tests/test_decomposer.py`.

## 2026-12-11

- One checker. Every claim this engine checks is worked out by concordance-core (Concordance-V3), and the second copy of
  the checks is gone from here, 48,000 lines with its tests. Two copies had to be mended twice, and they had begun to
  differ: this one still read a claimed greatest common divisor of 6.9 as 6. The library, the doors, the receipts and the
  three witness checks stay. `concordance-core` is required now, at the one commit `pyproject.toml` pins, so moving the pin is a
  change like any other. The side-by-side test retires with the engine it compared, and so does the routing check on pull
  requests: both repositories pin the same questions. `tests/test_one_checker.py`.
  Every stick keeps its marks and its verdicts. 144 seals on 28 of the 203 sticks get a new address the next time they are
  minted, since the sentence a record gives as its reason is the core's; the ones already kept still open and still hold.

- A wrong name is answered with the right ones. Of 876 checks on the live MCP door, 392 ended with no verdict, most of
  them because the caller had to guess what to call things: 57 read SYSTEM_ERROR, as if the failure were ours, for a math
  mode that does not exist, and others were told only that nothing had been checked. Both doors answer SCHEMA_ERROR now,
  with the names to use, and nothing is sealed. A settled claim is never withheld for a name. `find_verifier` gives the
  names each candidate reads (`packets`), and the call record counts these apart (`"gap": "names"`).

- A verdict of PARTIAL from a worked chain is sealed as unjudged, with the step it stopped at; the table had no line for
  it, and the default is a rejection.

## 2026-12-10

A review of both public sites and of what shipped since 2026-12-08, for gaps and errors.

- concordance-core reads this engine's library. A host hands it one (`concordance_core.library`), and
  `src/concordance/core_library.py` is ours: how a word sounds, where it came from, what Strong's lexicon says of a
  number. The 47 questions of the side-by-side test that only this engine could answer are answered by both, and alike.

- Wrong answers about words, found on the way. The Strong's checks confirmed that H430 means "the horse" (they matched
  "the"), that G25 and G2821 are cognate ("G25" was found inside "G2564") and that H430 occurs 200 times (the query read no
  more than that; it occurs 2,600 times). They refused that G25 means "love", and the spellings elohim, hesed and ruach.
  Every word of a gloss is looked for now, whole; two numbers are cognate where the lexicon derives one from the other;
  and what the lexicon does not settle is declined. "Butter ends with an r sound" was refused too, and holds.
  `tests/test_core_library.py`.

- A Greek word is not counted. The Greek is tagged only where a word stands in its dictionary form, so G26's 36 places
  were never its count. `/word_study` gives `tagged` for every number, `occurrence_count` only for a Hebrew one, and the
  note says which. `definition` is text for every number, with the King James's renderings in `kjv_def`; it was text for
  some numbers and the whole entry for the rest, so the desk, the first page and the Bible page each showed
  nothing, or `[object Object]`, for one kind or the other. The desk draws a word study now: the word, its meaning and
  where it stands; asked for "G26" it said only to search the Word.

- A claim that was read and not settled keeps its step open. `{"word": "table", "claimed_letters": 5,
  "claimed_syllables": 9}` came back HOLDS on its letters, and nobody had looked up its syllables. It is INCOMPLETE,
  and the reason names what was not settled.

- A packet holds only when every claim in it was checked. A check that lacks an input does not run, and it said nothing
  of the claim it would have tested, so beside another check's confirmation the packet held with that claim unread: the
  table's syllables were one case of it. With one claim of every known-true packet made false and one other field taken
  out, 302 of 2,958 held, in 37 subjects. None does now, and every true one still holds. Where everything decided is a
  confirmation, each claim is swapped for another and the packet is read again; a claim that can be swapped for anything
  without changing the answer was not read, so the step is INCOMPLETE and names it
  (`verifiers.base.claims_not_read`, the same as the core's), and the gates (`engine.validate_packet`) quarantine a packet
  with a claim left open, where they passed it. `tests/test_every_claim.py`.

- Found by it: 18 of those true packets rested on checks that would also have confirmed "not a number" (a circle's area, a
  BMI, the Planck length). They asked whether the claim was too far off, and nothing is too far from what is not a
  number; each asks now whether it is near. A crop rotation or a sound law claimed NOT to hold was confirmed when it
  does. An atom's shell and subshell are both checked when both are claimed. An atomic number that is no whole number is
  an error; it was passed over.

- The deploy's recall test loads the library as the engine does. It had none of the engine's settings, so each deploy
  loaded the library whole beside the running engine (3.9 GB, against 1.6), pushed the engine out of memory and wrote
  over its cache. It reads the one setting it needs from the box's `.env`, and nothing else in that file.

- What is brought is asked whole. The Check page and the desk each cut what was handed over at 500 characters, saying
  nothing, so a true sum at the end of a long text came back "That does not hold". All three cuts are gone. A hand-over
  now carries its time, and one older than a minute (a desk that never opened) is dropped, not asked on a later visit;
  where the browser refuses storage the words ride behind the `#`, which no server is sent. `/?q=` addresses are read
  in one place (`nh-home.js`); since 2026-12-09 the desk read them too. (That day's entry said those words had been
  dropped before. They had not: `nh-home.js` was already asking them.)

- The one next step runs as written. `POST /ask` handed back a next step with empty text, because the ending read only
  the query and the words are in the body; and a step that said "Open the 'The Land' door" ran `discern` on the same
  words again. It opens that deck now.

- Every address handed out arrives. "Read the whole passage" under a parable and the Shepherd's Scripture sources
  opened the reading lessons; they open the passage. "Search the whole library" opens the search. Herb cautions and
  almanac entries linked pages retired in August, which land on the home page: a herb's words now stand without a link,
  and an almanac entry links its own receipt. The coach's whole floor, the proof badge on every result, the audit link
  on the connect page, the fellowship notices and the study index's archetypes, storyboards, tables and places name
  addresses that hold them. `/floor.html` and `/brain.html` go on to the Atlas, not to the agents' JSON. The harmony and
  the timeline open at the event they are sent (`?id=`). `tests/test_addresses.py` holds all of it.

- What a crawler is told. On .org, `robots.txt` and the sitemap named `https://127.0.0.1` for every page, since that
  face's app calls this engine over loopback; they name the face's public address now. The sitemap's pages come from the
  list of doors and their rooms; the hand-kept list held the operator's steward and two pages .com sends on to .org.

- A page that is not there says so as a page, with the nearest ones that are, when a person asks; a program still gets
  the JSON. `HEAD` answers a page, a file, a card or a receipt as `GET` does, without the body; engine routes still
  refuse it, since some keep what they find.

- The desk. It takes a voice, as the Check page did before it began handing its words here, and says that some browsers
  send the sound to their maker. When the privacy filter does not load it is fetched again, and the words stay in the
  box. One lost `/capabilities` read no longer leaves every room without its links until a reload. It has share tags.

- The library and the parables are reached. The test that holds every page reached counted a link from any page, so
  `console`, `parable` and `books` passed by linking only each other. It walks from the home now; the library joined
  Find and the parables joined Word, in the one list the bar and the desk both draw. The console is named with why.

- Smaller. "More cards" on the Walk page keeps the cards already dealt and the reader's place, and can be tried again.
  The bar's menu closes on a link to the page it is on; on narrowhighway.tv its Check opens the .com home, not the guide.
  The offline worker's fallback page and its notification tap were each left as an empty call in August, so neither ran;
  both do. Two pages no longer run wider than a phone; every page has a first heading and a description; the gateway's
  boxes and the plow's sliders have names. A combat observation that is not an object is refused on
  a node without the grammar file too, and `test_trajectory` puts the data folder back when it is done: together they
  failed the suite now and then, by the order it ran in.

- The code is cut into parts a person can read. `web/api.py` held 4,833 lines, 2,765 of them one function; the MCP's
  tools were one function of 759 and the answer to an asking one of 804. Each route and each tool is now a
  function of its own, found by name in a table, and so is each kind of asking. Nothing else was to change, and it
  was measured: 6,733 requests, 3,416 tool calls and 2,949 askings were put to the old code and the new, and every
  answer agrees but for the clock, random ids and the two corrections below. `docs/ARCHITECTURE.md` has the map.

- A request is answered for what it is. A path asked with a method it does not take answers 405 with `Allow` (it said
  "not found, did you mean" the same path); a `Content-Length` that is not a whole number is a 400 (a negative one held
  its thread until the caller hung up); a chunked body is a 411 (it was read as empty). A grid dimension that does not
  exist is refused by name, where it was a 500 on the web and an internal failure on the MCP. A silent socket is let go
  after a minute. `tests/test_http_requests.py`.

- A page is sent once. Each carries an `ETag`, and a browser that already has it gets a 304 with no body; until now
  every visit sent every page and script whole.

- Sources are named by their whole host. `wikipedia.org` was shown as `ikipedia.org` and `worldbank.org` as
  `orldbank.org`. The linter found it, and it now fails CI on that mistake, on unused imports and variables (some 200
  are gone), and on a key written twice.

- A piece of a number is not the number. The plain-text reader took the nearest figure before a verb, whatever stood in
  front of it: `sqrt(16) * 2 = 32` and `−5 + 3 = 8` came back HOLDS, and the true `sqrt(16) * 2 = 8` came back BROKEN. It
  is Concordance-V3's reader now, the same file, which also reads a chain of sums whole (`12 * 300 * 7 = 420 * 60` was
  called false), and a figure counts only when nothing before it belongs to it. Where something does, the claim gets no
  verdict and the text is named as unread. `tests/test_a_piece_of_a_number.py`, `tests/test_long_chains.py`.

- A seal's file is there whole or not at all: written under another name, flushed and renamed. A damaged file at a
  seal's address is written again instead of being taken for the seal. `/ledger/verify` reports `head`, the newest hash,
  and `cut` when the last entry written is gone; the helm and the timed check name that cause, and a node that sets its
  own entries aside to follow a branch is not told they are lost. `docs/SEAL_SPEC.md` says what a record holds and what it does not.

- What is kept is said where it is kept. The parable page and the Console saved every message, the Console's own
  demonstration included, in conversations whose ids they threw away: nobody could read them back or delete them. The
  parable page and the demonstration keep nothing now (`"keep": false`), the Console holds the same conversation as the
  Coach, and both can forget it. Forgetting one takes the reminders pinned from it, which used to stay. Two pages said
  nothing was stored while they made a public receipt. README has a section on it and `tests/test_what_is_kept.py` holds it.

- Forgotten is forgotten. An answer still on its way when a conversation was forgotten wrote it down again, under the id
  the browser had just let go; it is dropped now. And the offline worker answered every engine address it had no rule for
  from its own last copy first, so a forgotten conversation was still shown on that device. It answers only for what it
  names (pages, the keeping, files) and leaves the rest to the network, and it drops the conversations it had kept.

- A card acquired from an archive waits for its review whoever asks again. A second asking of the same question used to
  release it to everyone.

- One request has one share of the clock. Each step had its own eight seconds and a body holds thousands of steps; after
  30 seconds in all (`CONCORDANCE_DERIVATION_BUDGET_S`) the rest come back as not checked. A step that is not an object is
  a 400, an MCP batch holds at most 20 messages, and a call without a tool's name gets an error where the connection was
  dropped. `tests/test_one_request.py`, `tests/test_mcp_messages.py`.

- An address from outside never opens a connection to the inside. A dropped link's name was checked and then looked up
  again by the connection, so its owner could answer the second time with 127.0.0.1. The connection goes to the address
  that was checked now; the same holds for a caller's model and a push endpoint. `outbound.py`, `tests/test_outbound.py`.

- A card page's structured data is JSON. It was written with HTML's escapes, which a script's reader does not undo, so
  no crawler could parse it. The decks are counted again only when the library changes, not at every request.

- Both engines, side by side. `tools/two_engines.py` runs this checker and Concordance-V3 in one process over 1,334
  questions and names every difference, and `tests/test_two_engines.py` holds them together while the checker here
  retires into V3. 47 questions about a word's sound, its origin or its Strong's number are answered here alone, and
  have to be settled first. The `core` extra installs V3 at one exact commit. Nothing that serves calls it yet.

- `/health` answers HEAD, which is how uptime monitors ask; it said 501.

## 2026-12-09

- The desk's "Who we are" opens the page itself on both faces. On .com, Caddy sends `/about.html` on to the proof
  (a 1.0 retirement in `deploy/Caddyfile`), so the footer added earlier today landed on "What we prove" there. The
  page is the witness face's own, so the desk links `https://narrowhighway.org/about.html`.

- One box (the UX review's finding 2; the owner's choice). The Check page (`concordance.html`) read what was brought
  for itself, a claim, a verse, a question or a word, and called a route of its own for each, so the same words could
  be read one way there and another at the desk. Its box, typed or spoken, now hands the words to the desk by this
  tab's session storage (not the address), and the desk asks the engine's own router through its privacy filter. A
  `?q=` link to the Check page goes straight on to the desk. The Check door's page is the desk's Check room
  (`/desk.html#check`), as Find's is; `/scripture_for`, which only that page's word view called, is declared agent-only.

- Words sent to the home are asked again. The cross-references, the reading room, the Check page's "More on ..."
  and the retired `/hymns.html` send their reader to `/?q=...`, as they did when the home searched the keeping; since
  the desk became the home those words were dropped. The desk now asks them once, through its own box and privacy
  filter, and takes them out of the address so a reload does not ask again.

- The Floor on the one look. `tools/theory_map.py`, which the box runs daily to write `theories.html` (a box-owned
  file, never deployed), now writes the page on the look's tokens, following the reader's light or dark; its two
  drawings keep the night plate they paint for themselves, with rounded corners. The page changes on the box's next
  daily run after the generator is deployed. The committed `theories.html` is an older snapshot and is left as it is.

- Every page is reached. The UX review's finding 6 named ten pages linked from nowhere; seven still were, and on .com,
  whose bar carries no menu, every room beyond a door's own page was out of reach. The engine now names each door's
  rooms (`doors.DOOR_VIEWS`, in `/capabilities`), the desk draws them in each door's room, and the bar's rooms row on
  .org is the same list behind the door's page, now on all five doors (Check and Find had none). The four gates and
  the agent builders' page joined Walk and Check; the Floor, the torus and the channels joined Find. The desk's footer
  names who we are and how to write to us, and the about page carries the contact line the five doors audit gave it.
  `tests/test_one_bar.py` holds every page reached, or named with why (the helm, the steward, the fallback index).

## 2026-12-08

- The Find door opens a search of what is kept. Every Find link, the bar's on both faces and the engine's own door list
  (`doors.DOOR_PAGE`, which `/capabilities` and the desk read), opened the formula Atlas: the UX review's finding 5.
  Find's page is now the desk's Find room, where `search`, `card_get`, `lookup` and `define` run. The Atlas, the map
  and the reading room stay inside Find: `/capabilities` names them as the door's `views`, and the desk draws them
  under the door's own tools where it would have linked to itself. The room's links are drawn again when `/capabilities`
  arrives, since it is read after the tools and a room opened first was drawn without them. The bar no longer marks
  Check on the .org home, which is the desk and holds every door.

- The atlas, completeness and the torus on the one look. Each is written on demand by a generator in `tools/`, so the
  generator took the edit and the committed page took the same difference (made before and after from the same
  seeds), leaving the snapshots' data as it was. The panels, tabs, headings and text follow the reader's light or
  dark; each drawing keeps its own night plate, since its colours (and the torus's depth shading) are made for it.
  Gold text the generators wrote inline, unreadable on a light page, now names the page's colours.

- Six more pages on the one look. `com`, `concordance`, `systems` and `steward` had palettes of their own; their
  names now point at the look's tokens (the seal and the green are the accent; good, warn and crit, keep and spend
  are the verdict colours), so they follow the reader's light and dark, and two stop asking Google for fonts.
  `com` and `concordance` set a dark button ink and the roads' dark tints outside any dark rule, so a light page
  got them too; the buttons take the accent's own ink and the roads hold light and dark values. `styles.css`, the
  dark gold theme of July, set the look's own names to gold on void: it now keeps its legacy names pointed at the
  look, and `live.html` and the engine's card, seal and badge pages link `look.css` before it. The map is on the
  look too: `graph.js` drew every view dark, so it now draws in the page's own light or dark and redraws when that
  changes (without it, a card page's connection graph would have put light labels on the light page), and the
  map's own constellation reads the look's tokens when it draws.

- A page moved to .org is sent there in one hop: `.com/bible` answered 301 to `.org/bible`, which answered 301 to
  `.org/bible.html`. A bare address of a moved page now goes straight to the .org page's own address, query kept.

- The Walk page deals its hands in place. It showed each situation's raw count ("354117 cards") on a page a person
  in trouble may reach: the counts are gone, and the fullest hands still come first. Its "whole hand" link and its
  33 subjects sent a person to `/deck/open`, the agents' JSON: a situation now deals 12 cards and "More cards" deals
  the most the engine gives (60) in place, and a subject opens its hand under the subjects, one at a time. The
  Workshop hall card linked `/workshop`, an operator-only JSON queue that answers 403; it opens `workshop.html`. A
  test now holds every page to it: a link names a page, and the six links to the machine's JSON that are kept on
  purpose (identity, capabilities, components, benchmarks, seals) are named with why.

- The shell and the look are asked of the network first. The first load after the one bar shipped came with the
  page fresh (its menu gone) and `shell.js` stale from the offline worker's cache, without the rooms that replaced
  the menu: one load with no links but the bar. `shell.js` had never been on the worker's network-first list, and
  nine files the pages load were not (`shell.js`, `look.css`, `styles.css`, `speak.js`, `redact.js`,
  `nh-listen.js`, `nh-keys.js`, `nh-caps.js`, `graph.js`). The list is now every script and stylesheet a page loads
  from this site, `shell.js` travels offline with `look.css`, and `tests/test_one_look.py` holds every page, and
  the engine's card pages, to it. Seen in a browser: under the old worker a changed `shell.js` came back stale,
  under the new one fresh. The cache is not bumped, as before: nothing carried offline is taken away.

- One look, for 32 pages. The desk's tokens (Spectral to read, Plex to work, Plex Mono for labels, the teal accent,
  its verdict colours, light and dark) now live once, in `site/look.css`. A page takes the look by linking it and
  naming its tokens: where a page had names of its own (`--void`, `--gold`, `--walnut`, `--rule`, `--brass`), they
  point at the tokens or their uses are written as the tokens, so each page's layout is untouched and its colours
  come from one place. The Word's pages, the walk's, the keeping's, the halls, checking, the console's family and
  the coach now follow the reader's light or dark (most were fixed to one). Five pages stop asking Google for fonts.
  The palette and its button take the page's tokens, keeping their brass where a page has none. The shell no longer
  reads a gradient-only page as dark. Fourteen pages are not on the look yet, each named with why in
  `tests/test_one_look.py` (the drawings coloured in script, the pages with palettes of their own, `.tv`, the helm);
  a test holds the desk and `look.css` to the same values, and a page on the look to no token of its own.
- One bar. Eleven pages (the Word's pages, the walk's and the keeping's) drew a menu of their own under the shell bar,
  and the menus disagreed: one page was "Signposts" on three and "Prophecy" on three others, "Verify" opened the home
  (`/#verify`, an anchor the desk does not have), and "The daily walk" opened the plow's JSON (`/plow`). Their links
  now live once, in the shell (`ROOMS` in shell.js), drawn as a second row on the pages inside the Word, Walk and
  Keep doors, with the page you are on marked; on a phone the row scrolls sideways and brings that page into view.
  The reach face is closed and draws no row, as it draws no nav. The pages' own headers and the CSS that styled only
  them are gone. The card pages' "verify one yourself" and proof's "Try one yourself" open the desk's Check door
  (`/desk.html#check`). The reachability check reads the shell's links, and a test holds every page to one bar.
- One address per page. A bare `/x` whose page is `x.html` answers 301 to `/x.html`, its query kept, so each page has
  one address to share, cache and count. `.html` is the one kept because it is the one in use: the site's links,
  the engine's replies, the sitemap and the canonical tags. `/`, directories, files with an extension, API routes
  and `/tv` (served by a rewrite on narrowhighway.tv, which `/tv.html` is retired to) keep their addresses. The site's
  links that would have taken a hop name the page's address.
- api.narrowhighway.com may call its own `/mcp`. Its home is the desk since the desk became the secular home, and the
  origin was not on the MCP door's list, so every call from that page was refused 403 and the page said the engine
  could not be reached.
- The desk, after an outside review. A check that minted a receipt was drawn "not sealed": the desk looked for the
  seal only at the top of the answer, and ask keeps it under `verify` or `audit`. The desk now finds it where the
  engine put it, shows the verifier's verdict rather than ask's true/false summary, and asks every tool that can
  seal not to: beside a check that kept none it offers "Create a public receipt", and a seal ticked in a form asks
  first. Every call (the box, a form, a next step, an offer) goes through one gate, so a next step that keeps a
  record, such as `want_open`, runs only after a plainly named yes. The page no longer says personal details stay
  on the person's side: it swaps emails, card numbers, US Social Security numbers, IP addresses and web links for
  placeholders before sending (redact.js), shows them back locally, and says that names are not caught. Links in
  answers are parsed: the desk's own doors open in place, from `/` and from `/desk.html`, keeping the walk; another
  site shows its name; anything else is not a link. Resources show beside results. A failed catalog is not kept,
  and offers to try again; an error is never read as an empty catalog. Booleans a person did not touch are not
  sent, so the engine's default stands. A session the engine no longer holds is noticed and replaced, and a call
  that may have run is never sent twice. Focus moves to each answer and to each confirmation.
- `ask` takes `seal` (default true, as before): `seal: false` answers the same and mints nothing. A checked answer
  names the receipt it minted (`audit.seal`), and its message says "with its receipt" only when one was kept.
- `playbook_signable.affirms`, `kernel_gate.wait_satisfied` and the `seal` of `verify` and `audit` declare their
  default of true; a test holds every boolean a handler defaults to true to the same.
- The desk home is a setting: `NH_DESK_HOME=0` puts the verifier back at `/` and leaves the desk where ask's links
  point. Deleting the page would have broken those links.
- The secret scan before a push leaves out only what the destination remote already holds, not what any remote
  holds, so history kept on a private remote is read before it reaches a public one. The hook passes git's
  destination; a bare URL is read conservatively.

## 2026-12-07

- The desk is the .com home (the owner's word, 2026-12-07). `/` on narrowhighway.com serves `/desk.html`: one
  box that takes anything, every answer ending in one next step, and the five doors with every tool below it.
  It leads with checking and names the MCP endpoint on the page, so the agent builder the verifier landing
  (2026-11-19) spoke to still finds the door; the verifier is one of its tools and keeps its own address.
  Guarded on the file: without desk.html the home is the verifier again. narrowhighway.org is unchanged.
- Two of ask's pointers lead to the desk's doors. For a question with no verified answer, ask points to "the
  free libraries & references" and to "check a specific claim"; they named `/corpus.html`, which only
  redirected home, and `/check.html`, which redirected to the page for connecting an agent. They now open the
  desk's Find and Check doors (`/desk.html#find`, `/desk.html#check`), on both faces.
- The desk on narrowhighway.org names its doors and the keeping. There `/capabilities` is answered by the
  verifier core, which names no doors and no keeping, so the .org desk showed five bare doors and no count
  (seen live after the deploy). Both faces are one engine over one keeping: when the answer names no doors,
  the desk reads the .com face's, the same doors and the same count.
- The desk (`/desk.html`): one page that reaches everything the engine does. One box sends what is
  brought to `ask`, the router every agent starts at, so the page never guesses a route. Every answer
  is drawn the same way (a verdict or a card, the trail, a seal, the one next step), and the next step
  is a button that runs the tool it names with the parameters it carries. A cry for help is answered
  with help and nothing else. Below the box, the five doors and every tool of each are read from the
  running engine's own `tools/list` and `/capabilities` each time the page opens, each with a form drawn
  from its own input schema, so the page cannot fall behind the engine. A tool that only reads or
  computes runs at once; one that keeps a record, publishes or acts outside the library says so and
  runs only after a second, plainly named button; a tool whose effect is not stated is treated as one
  that writes. `verify` and `audit` show their seal box ticked, as the engine defaults, and send it
  either way. The Keep door makes a signing key in the browser (`nh-keys.js`) and sends only its public
  half, to be fingerprinted. The page holds one MCP session per tab, as an agent does, so asking opens
  the Word for the visit the same way it does for an agent. In the Ctrl-K list as "The Desk".

- The whole `/mcp` listing states each tool's effect. The mounted planes (`/mcp/<profile>`) carried
  `effect` and `annotations.readOnlyHint`; the full listing, the one a person's page and most agents
  read, carried neither, so no client could tell a tool that reads from one that keeps or publishes.
  It now carries both, from the same registry and by the same rule: `readOnlyHint` is true only for
  `read`.

- The scan before a push reads what an update adds that no remote already holds. It read an update as
  everything between the branch's old tip and its new one, so a branch rebased onto master was judged on the
  whole of master it caught up with, history published long ago, and the push was stopped on that history's
  own findings. A new branch was already read this way; an update now is too, fast-forward or forced. What a
  branch adds of its own is read as before. Tests: one more in tests/test_secret_scan.py.
- The watchman walks the verifier core's public door, api.narrowhighway.com, every hour (plan B2). Until now
  nothing probed V3's `/verify` between deploys: its probes were two scripts each ship ran by hand. The core
  answers `/health`, `/verify` and `/seals`, not search, the review desk or MCP, so it has checks of its own
  (`CORE_CHECKS`): its `/health` answers ok; the 27 cases the releases of 2026-11-28 to 2026-12-07 were shipped
  on still give the verdicts they were shipped with (zones from the pinned release, a path given as a zone, the
  tiny claims, the fiber and OTDR checks, each true claim beside the wrong one it must refuse); a probe that
  asks for no seal gets none; a false claim sent beside a true step is refused (400), never answered HOLDS; and
  malformed bodies get a 4xx, never a 5xx. Every request asks `?seal=0`. Walked live on adding it: 5 of 5
  hold, 27 of 27 as shipped. Run bare (the hive), the watchman walks all three doors. The timer's unit names
  each door, so `deploy/nh-watch.service` names the third with its record (`data/watch_core.json`, never
  replicated), and has to be installed again for the timer to walk it. Tests: 13 more in
  tests/test_watch.py, each feeding the core a broken answer.
- The secret scan before a push is the repository's own (plan B6). It was done by hand, from a script
  outside any repository; a signing keypair was once found published in the Lighthouse archive.
  `tools/secret_scan.py` reads every line each commit adds, commit by commit (a key added and removed again
  is still in the history a push publishes), and names by file, line and kind each private key block, cloud
  or code-host token, API key, JSON web token, key or seed under a field that names it private,
  secret-named field given a long literal, e-mail address and IP address, with the match masked so the scan
  never prints the secret it found. Addresses that name no one pass: loopback, documentation and private
  nets, example and invalid domains, the commit trailers' noreply address. The project's own private terms
  (its people, its box, its paths) are read from a file outside every repository (`NH_SCAN_TERMS`, else
  `~/.config/narrowhighway/scan_terms.txt`): a list of them here would publish what it guards. Without that
  file it says the terms were not scanned. A line that must carry a shape says `secret-scan: allow`. Exit 0
  clean, 1 found, 2 could not read. `tools/hooks/pre-push` runs it on the refs being pushed and stops the
  push on a hit; turn it on once per clone with `git config core.hooksPath tools/hooks`. Over the last 400
  commits (187,344 added lines) it finds 8: the box's address in four documents published before it, a law's
  section number shaped like an address (three), and a test's made-up address. Tests:
  tests/test_secret_scan.py (36), every fake secret built at run time so the file carries none.

- The box comparison (2026-12-01, below) reads what each face SAYS as well as what it gathers: the line its
  voice names the found card in, or that it said its gap, so a change to which card the voice names is no
  longer read as no change at all. It runs with 3.5 G available on the box (it was 4 G; the owner's word,
  2026-12-02); the 3 G cap on an arm is unchanged. Its first use was the anchor rule below.
- A face names as found only a card that holds a word of what was asked (plan A7). The `found` frame says
  "<source> says: <card>", and it named the page's first card whatever it was: asked "my marriage is in
  conflict and I'm overwhelmed with grief — how do I cope", the Counselor answered "Others have written of
  exactly this; from Project Gutenberg: Men I'm Not Married To — Dorothy Parker". That page held not one of the
  person's words, only `i'm`, which takes the search's subject seat by rarity. Now the voice names the first card
  that holds a word of the stripped ask, in either number, counting only words that carry a subject (not the
  stop list, and not a stopword wearing an apostrophe: `corpus_db.carries_subject`, the function written for
  the parked seat change, word for word); when no card on the page holds one, the face says its gap. The page
  is never changed, and the search does not read the new function. Measured on the box, read-only, 96
  questions of the 18 faces at two seeds, against a bar written first: 6 change, the same 6 at both seeds, and
  every page is as it was. The Counselor's two marriage questions, the Steward's "I'm sick and I can't afford
  to see a doctor" and "what is my purpose" now say their gap; the Social Worker answers "I lost my job, I can't
  afford rent" with LawHelp instead of the radio prowords; "how do i worship" names a commentary that speaks of
  worship. None of the 21 answers the bar named as plainly right changed. Not cured: the Physician still names
  the first-aid shelf's own boundary card for the sick person who cannot afford a doctor; it holds `doctor`, and
  nothing else on that page holds a word of the question. That is the page's fault.
- A face reaches a box by its card path, when the question names the card (plan A2). A path is a call
  number that names a box (`codex.creeds`, `reference.archetypes`); the keeping's own call-number walk finds
  the cards on it. A walked card is handed to the search only when every content word of its title is in what
  was asked. It joins the page the face's own shelves make: the page is ranked, cut to its subject tier and cut
  to its length exactly as before, and only then is the named card scored by the same ranker and set in where
  its score puts it. The page's own cards keep their order and leave only from the end, and a search that found
  nothing still finds nothing, so the whole-keeping fallback runs as before. `corpus.search` takes the named
  cards as `also`; without it the search is unchanged. The first form of this (2026-12-01) let walked cards
  take part in making the page and was taken back out the next day (`0aecb95`): on the box it led a doubt
  question with the Athanasian Creed and emptied the forgiveness parable's page. Measured on the box, read-only,
  96 questions of the 18 faces at two seeds (2026-12-02, and again 2026-12-07 over the seat fix): 8 change, the
  same 8 at both seeds. The Apostles' Creed, The Lord's Prayer, The Nicene Creed (on "my pastor said ..."),
  Jonah, The Rich Young Ruler, Thomas the Doubter and The Prodigal Son join their pages, and one page changes
  by the strip below; the doubt question, "how can i be saved", "what is sin", "what is the nicene creed" and
  the parable questions are unchanged, and 16 faces are unchanged on all 42 of their questions.
- A face strips the context before it searches, and gives it back. The ask goes through `context.py`
  (strip, hold locally, reattach): a leading "my pastor said that" and anything private stay home, the
  keeping is asked what is left, and the person's own words come back in the voice untouched. Words
  that are all private are not searched at all. Each answer now says what it asked the keeping
  (`context`), which paths it walked and what each held and gave (`walked`), and which subsystems ran
  (`fired`). The crisis gate still reads the person's own words, first.
- The village round walks every card path and reports one that holds no card (`dead_paths`), beside the
  dead shelf names, in its report and its history line.

- Every shelf a face lists is a shelf. Eight names in the faces' registry held no card: `harmony`,
  `creeds`, `archetypes` and `voices` are boxes inside other shelves, `study` is the name of a file
  whose cards are shelved on `scripture`, `canon` and `narratives` are modules that were never carded,
  and `theology` is a verifier domain. The search filters by shelf, so none of them was ever reached;
  they are removed from the Shepherd, the Bard, the Scholar and the Counselor, and what those faces
  gather is unchanged. The map of where each really lives is `faces.NOT_SHELVES`. Pointing a face at
  the whole shelf around a box was measured and refused; the two boxes that hold cards are reached by
  card path instead (above).

- The next step holds personal details at home (plan A8). `house.next_step` carries the caller's words
  forward so the next tool can run them, and on master a name in "my doctor Sarah Chen said that ...", a
  street address in "according to my neighbor Bob at 42 Oak Street, ..." and every phone number went out
  verbatim; only email, SSN, card and IP were placeheld. `_step` now carries the strip's own form
  (`context.claim`): a leading frame naming who said it is held home, and the claim's words travel. The
  frame may now carry a name of one to three Capitalised words between the person and the verb. `redact`
  catches a phone written in a phone's own shape, `[PHONE_n]`: (901) 555-0142, 901-555-0142, 901.555.0142,
  1-800-555-0199, or any number led by + with 8 to 15 digits in three or more groups; numbers set apart by
  spaces alone stay quantities ("the sum 100 200 3000"), and dates, SSNs, decimals and counts in thousands
  are none of these shapes. Closes `ask-5` for phones; a seven-digit local number and a name outside a
  leading frame are still not caught (pinned). Tests: tests/test_next_step_holds_details_home.py (46; 37
  fail on master).

## 2026-12-01

- What the faces gather can be read at the box's shape before a change ships. `tools/face_gathers.py` asks
  every face its questions on one source tree and writes down the cards each one gathered;
  `sh tools/compare_ship.sh src/concordance/<file> ...` runs it on the box for two trees, the engine's own
  files and the same files with the candidates laid over, at fixed hash seeds, and prints which questions
  changed for which face. It deploys nothing: both trees live in a temporary directory that is removed when
  the run ends, the engine that is serving never sees a candidate file, no trail is laid and no cache is
  written. `eval/face_gather_asks.json` holds 96 questions of ours to ask. It records and compares and does
  not grade: which page serves a person better is still a person's reading. It exists because a change to
  the faces' gathering was measured on a laptop keeping, where no shelf is frozen, shipped, and withdrawn
  the same night when the box showed three times the change and a wrong card leading a question about
  doubt.

- The hive walks the village. A new step, `village` (`tools/village_round.py`), puts the village's
  own given questions to the faces each day and writes one ledger line per face: how many cards its
  shelves hold, which of its shelf names hold none, and whether its own shelves returned anything,
  only the whole keeping did, or nothing did. It is a map and it is read-only: it opens no want, seals
  nothing, lays no trail, and its one write is its own report (`data/village.json`, with a line in
  `data/village_history.jsonl`). It does not grade an answer — a card coming back is not the question
  being answered — and it says so beside its table. It runs last in the cycle: meeting a stale load
  cache it rebuilds the keeping and peaked at 2.8 G under the hive's 3 G ceiling, so nothing is placed
  behind it to be lost if that ceiling is ever reached.

- The watchman's handle check tells an app in front of the engine from an engine that stopped
  counting. narrowhighway.org is the witness app; it holds no shards and its `/health` reports none,
  so the first hour that door was walked again the check read BROKEN there. Through such a door the
  count now reads CANNOT_CHECK, with the engine door where it was read; it reads BROKEN, on that door
  too, when no door the watchman knows reports the engine's handles.

## 2026-11-30

- Every MCP tools/call now leaves one line in the activity log (`mcp_call`): the tool, how the call
  ended, how long it took, and for `verify` and `audit` the verdict, the form, the domains that
  checked it, whether a seal was minted and, when nothing could be checked, why. Every value is a
  registered name, a fixed word or a number: never the claim, the query, the arguments or who called.
  The log stays operator-only (the Helm) and is never replicated.
- A question about a word the keeping lacks is a miss again. Search's meaning supplement expanded
  every word of the query as typed, so "what is X" brought back cards holding a neighbour of "what"
  (`know`, `mind`, `good`) as though they answered X; a query made only of stopwords returned a full
  page. The supplement now expands only the words the matcher counts as the subject, from the
  matcher's own stop list. Lexical results are unchanged; a hit the supplement adds is still labelled
  `via: "meaning"` and still sits below them.
- The watchman walks every door in one run. Its timer unit ran one command per door, and systemd
  does not start a oneshot's next command after one fails, so a red narrowhighway.com hid
  narrowhighway.org in exactly those hours. `tools/watch.py` now takes each door with its record,
  walks them all whatever the one before said, and exits with the worst result; run bare, it walks
  both doors. The unit (`deploy/nh-watch.service`) has one `ExecStart` and has to be installed again
  for the timer to use it.

## 2026-11-06

- An Integer or Rational power past the bound (`_MAX_POW_BITS`, 2**20 bits) is refused where it is
  computed, and so is a root that would multiply out past it or leave more than 2**14 bits unfactored.
  A claim that reaches one reads as not checkable, never as an answer.
- Arithmetic holds the same bound: `compute` measures every power and product before computing it,
  and declines a text past 500 characters.

This is a floor at those two powers, not at every long read. Other long reads stay open to run
2026-11-06-engine-cells, which holds the list.
