# SOP-15 — The decomposer: fit, not use

> The owner, 2026-12-12: *"We have the components of an ecosystem in our system but we need a decomposer.
> Something that breaks down the old and dead and provides the substrate for new to grow in its place. The
> village is the main place we would see it."* The same day came the correction that is the method: *"It must
> be about fit. Not use."* Then: *"Referee and judges."* and *"The referee is the conductor. The conductor
> can be rule based."*

`Built 2026-12-12 — not yet deployed.` First round, on the box's own files copied read-only to a laptop
(village walk 4.4 h old, no ticket mask in force, bench empty): **166 of the 166 parts the referee can see
fit. It sees 166 of 400 (42%).** There are 0 proposals. 3 scope words are contested and go to the bench. 216
scope words are said by no labelled question. 2 faces are judged by one question each. 14 of the 15 live wants
have options waiting for a person.

---

## Why this is not pruning

SOP-14 ([PRUNING.md](PRUNING.md)) asks whether a part was **used** in a window. Its first run found 180 of
308 scope words "dead", and the dead list was the village's own questions that no corpus had asked. Use cannot
tell a part nobody needed from a part nobody has needed *yet*.

The decomposer asks something else: does this part do its subsystem's job? A referee that is not the part
judges that. Nothing here reads traffic, trail, firing windows or age. A part that fits stays, used or not.
A part that does not fit is not deleted. It is broken down, and each piece goes to something that grows from
it.

The system could already cut. The mask withholds a scope word, the stages withhold a card, and the trail
evaporates. Nothing turned what was cut into food. That is the gap this SOP fills.

## The four outcomes

| Outcome | Meaning | What happens |
|---|---|---|
| **fits** | it does its subsystem's job | it stays |
| **fits elsewhere** | it does another face's job | a *move* is proposed (cut here, regrow there) |
| **fits nowhere** | it does no job the referee can see | a *breakdown* is proposed; its pieces feed the substrate |
| **unknown** | the referee cannot see it | **untouched**, and it becomes a question |

**Unknown is never a reason to cut.** No evidence is not evidence of a misfit.

## The units (v1) and their referee

| Part | Unit id | Referee | fits | fits elsewhere | fits nowhere | unknown |
|---|---|---|---|---|---|---|
| scope word | `scope:<face>\|<word>` | the labelled questions (`eval/face_routes.json`), matched by the faces' own `scope_fires`, one question at a time | fires on its own face's questions and no other | fires on none of its own; every question it fires on is labelled for one same other face | fires on none of its own; those it fires on share no face | fires on no labelled question (*untested*), or on its own and another's (*contested*) |
| shelf name | `shelf:<face>\|<shelf>` | the village walk's card count (`data/village.json`) | holds ≥ 1 card | — | holds no card | no walk, a walk older than 2 days, or a name the walk did not count |
| card path | `path:<face>\|<path>` | the same walk | holds ≥ 1 card | — | holds no card | no walk, too old, or not walkable |
| want | `want:<id>` | **a person** | — | — | — | always, while it is live |

**Wants.** Age never decomposes a want. Whether its gap is still open needs a reader of answers, and the
keeping does not have one. A person returns a want through the want list's own `close` or `drop`. A ballot
cannot. A want with options becomes a bench question: choose one, or drop it.

**Never a unit.** These are listed in `RULES["protected"]`:
- every kind in `ticket.PROTECTED` (verifier, kernel, receipt, ledger, scripture, crisis);
- every scope word the crisis gate (`ask.is_crisis`) takes as a cry;
- Scripture's shelves (`scripture`, `greek_nt`, `hebrew_ot`).

A protected part is judged, and it is shown as held back. It is never proposed. If the crisis gate cannot be
asked, every word is held back (fail closed).

## The referee: the Conductor's gates

Every proposal runs the gates of `conductor/reference.py` in order, as a decomposer profile. It stops at the
first gate that does not pass:

| Gate | Passes when | Otherwise |
|---|---|---|
| **INPUT** | there is evidence (the referee's, or a counted ruling) | HALT: untouched |
| **RED** | the part is not protected | HALT: held back, never proposed |
| **FLOOR** | two kinds of evidence back it: *labels* (the battery), *structure* (the walk's counts), *ruling* (the bench) | HALT: needs a second kind |
| **WITNESS** | at least two counted judges give the same ruling, and none differs (Deut 19:15) | WAIT: on the judges; if they split, it goes up to the owner |
| **WAIT** | the agreement has stood its window | HOLD |

**A PASS means "ready for the owner's yes". It means nothing more.** v1 has no apply. Nothing is moved,
masked, removed or sealed. A cut is a person's act, every time.

The windows are a scope word 1 hour, a shelf name or card path 1 day, and canon 7 days (canon has no unit in
v1). They are **a proposal**, frozen in v1.0 so they can be measured, not a finding.

## The bench

The judges work where they are, offline. Their rulings come here as files, and the file is the protocol.
Nothing on the server calls a model.

- `data/decomposer/bench.json`: `{"judges": [{"id": "…", "kind": "person" | "model"}]}`
- `data/decomposer/ballots.jsonl`: one ruling per line:
  `{"unit": "scope:face_planner|timeline", "judge": "…", "ruling": "fits" | "fits_elsewhere" | "fits_nowhere" | "draft", "to": "<face>" (for fits_elsewhere), "at": <unix seconds>}`

Rules:
- A ruling counts only if its judge is on the bench.
- A judge counts once on a part. Its latest ruling stands.
- A judge never counts on a part it drafted (`"ruling": "draft"`).
- **A model's ruling is kept, and it counts only once its agreement with people's rulings has been measured
  from the ballots:** at least 20 parts where it and the people both ruled, with 90% agreement. The part being
  judged is left out of that measure, so a model never vouches for itself. Where people split, there is no
  answer to agree with. A model that *declares* itself calibrated is not thereby calibrated.
- A line that is not a ruling is skipped and counted, never fatal.

With no bench, every proposal waits, and the report says so.

**A ruling the referee did not make is a case.** When the bench rules otherwise than the referee, or rules
where the referee is blind, the ruling is listed under `cases`. The decomposer never edits the battery. A
person adds the labelled question, and the next round's referee sees it. That is how the judges grow the
referee.

## The substrate: what each piece feeds

| Feeds | From | What it is given |
|---|---|---|
| `battery` | an untested scope word; a face with ≤ 1 labelled question | a labelled question to write |
| `bench` | a contested scope word; a want with options | a question for a person |
| `face:<id>` | a word that fits elsewhere; an empty shelf or path | the word, or the freed slot |
| `forage` | an empty shelf or path | the need its face was looking for |
| `ticket` | a word that fits nowhere | a mask candidate *by fit* (SOP-14) |

## Health

Health is three numbers, never one:
1. **fit share**: the parts that fit, out of the parts the referee can see (with the count);
2. **seen share**: the parts the referee can see, out of all parts;
3. **trend**: the change in both since the last round.

A rising fit share over a falling seen share means a blinder referee, not a healthier village. The summary line
leads with the fit and its denominator for that reason. The rounds are kept in
`data/decomposer_history.jsonl` as the Conductor's hash chain. A chain that does not verify is refused and
never extended.

## The rules are frozen

`RULES` in `tools/decomposer.py`, version **1.0**, frozen 2026-12-12, sha-256
`df01a560bf212ec758aa49c797666fb28629f85702910c06abd7a323aec7c8bb`. `tests/test_decomposer.py` pins the hash,
and the rules are read-only while the process runs.

**To amend a rule:**
1. Bump `RULES["version"]`.
2. Add a CHANGELOG line that says why.
3. Add the new hash as its own line in the test's `PINS`. Never edit an old line.
4. Re-run the round under both versions and keep both results.

**What v1.0 was not blind to.** These rules were written after the scope-word fit of the battery had been
counted by hand on 2026-12-12: 89 fit, 3 contested, 0 misfit, 216 untested. The first version therefore saw
that count before it was frozen, and does not claim to be a blind test of it.

## Running it

```
PYTHONPATH=src python tools/decomposer.py             # judge and print; writes nothing
PYTHONPATH=src python tools/decomposer.py --record    # also data/decomposer.json + one history line
```

It reads the battery, the faces' registry, the village walk, the want list (folded) and the bench's files. It
loads no keeping and runs no search. Exit 0 means the round was judged. Exit 2 means it refused (no labelled
questions, a label naming a face that does not exist, or a broken history). A misfit is not a failure and
never exits 1.

In the hive it is the `decompose` step (REFINE). It runs right after `village`, because it judges the walk
that step just recorded.

## What v1 does not do

- It applies nothing. There is no move, no mask and no removal.
- It does not judge cards, roads or synonyms. They have no fit referee yet.
- It does not return wants. A person does that, through the want list.
- It calls no model on the server.
- It does not write the battery.

## Open for the owner

- The wait windows (1 h / 1 day / 7 days) are a proposal.
- The model's bar (20 shared rulings, 90% agreement) is a proposal.
- Who sits on the bench.
- Whether a ready move is carried out through SOP-14's growth half or by hand.
