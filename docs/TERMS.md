# Terms: one name per thing

Locked by Matt on 19 December 2026. Every page, tool description and doc uses these names and no
other. A term on the right is retired: `tests/test_terms.py` stops it from spreading, and its count
only goes down. To change a term, change this file and the test's table together.

| Term | Means exactly | Retires |
|---|---|---|
| Claim | A statement someone makes that could be checked | assertion, statement (when checkable) |
| Check | Running a claim against a recompute: the door and the act | verify / audit / discern as words for people (they stay as tool names) |
| Verdict | HOLDS, PARTIAL, BROKEN, INCOMPLETE, SCHEMA_ERROR, SYSTEM_ERROR, and nothing else | CONFIRMED / MISMATCH in text a reader sees |
| Receipt | The sealed record of one check, which anyone can re-hash | record, seal (as a thing you hold) |
| Seal | Only the hash that makes a receipt tamper-evident | |
| Badge | A receipt that points at N receipts still standing | |
| Library | The public cards (925,115 on 128 shelves, 2026-12-19) | the keeping, corpus, commons (as a store) |
| Card | One entry in the library | |
| Passage | Scripture text by reference, the WEB by default | verse text, resolve |
| Keep | Each person's own database: their key, kept passages, receipts, studies, wants | your shelf, profile keeping, nh-kept, the keeping |
| Study | A set of cards a person made, kept in their Keep, shareable | shelf (a member's), group study |
| Deck | A set of cards the library curated for a need | hand |
| Fellowship | Everything shared between people: groups, mesh, commons, playbook | community plane |
| Steward | The person who reviews what waits in the queue | steward budget (steward_ as a prefix for budget tools) |
| Witness | A person who signs that they saw a receipt or a profession | witness as the name of the Scripture tools (they are Word) |
| Helm | The operator's own sign-in and controls | /keep.html |
| Engine | Concordance-V3, the one engine | the core, the house engine |
| Door | One of five: Check, Find, Word, Walk, Keep | mesh door, a route |

## What each door produces

| Door | Its fruit |
|---|---|
| Check | A verdict, the worked trail, and a receipt |
| Find | A value or a card, with where it came from |
| Word | A passage, with its original words, links and commentary |
| Walk | One next step that fits: a path, a parable, a lesson, a question back |
| Keep | Something saved under your own name |

Tool names (`verify`, `steward_budget`, `mesh_door`, the `witness` profile) are identifiers agents
already call; renaming them is a separate, versioned change. This file governs the words people read.

The map these terms came from: https://claude.ai/artifact/1ZwJgmL6uHZnvzEz9CYmgA
