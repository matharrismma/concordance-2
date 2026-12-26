# The family tree

`site/family.html`, in the Keep door. A family tree where every parent-and-child link carries the record that proves it.
The large trees and the DNA databases belong to a few companies and one church; this one belongs to the family that
keeps it, and leaves with them as a file at any time.

## The one rule

A link stands when a record states it, or several records read together show it, **and** a keeper has approved it. An
index entry, or someone else's tree, is a pointer and never proof alone. Everything else is a lead, kept apart. The rules
are in `src/concordance/kin_rules.py` and, for the page, `site/family-rules.js`; `tests/test_kin.py` runs both over the
same cases.

## Where a tree is kept

| | in the browser | shared |
|---|---|---|
| Who can open it | whoever has the device | the people invited |
| On the server | nothing | `data/kin/<tree>.json` |
| Works with no server | yes | no |

A shared tree has **keepers** (review, change, invite), **helpers** (send additions for review) and **readers**.

## Keys

There is no account. The device makes an Ed25519 key, keeps it in the browser's own storage, and signs each request.
The page asks a person to save the key, because a cleared browser loses it (Safari can clear a site's storage after a week
without a visit) and nobody can make it again. Another keeper can always invite the person back with a new key.

The key is random, not derived from chosen verses as the fellowship's is. Two people can choose the same verse, and a
well-known verse can be guessed; either would open a family's tree.

## What is covered, and what is not

- A stranger, a removed member and a wrong address get one answer, so a tree cannot be probed for.
- A signed request is good for five minutes, and a write is taken once. An invitation works once, runs out, travels
  after the `#` of a link (no server is sent that part), and is kept only as a hash.
- People with no known death, born within 110 years or with no birth year, are stored with no name, date or note. The
  server does this on every way in. It cannot see a living person's name typed into a record's own words; the form asks
  people to leave those out, and a keeper reads them before approving.
- Trees are **not** encrypted from whoever runs the server, and the page says so. The proof rules could not run on the
  server if they were.
- `tools/backup.sh` takes `data/kin/` with the rest, so a deleted tree is in the backups until they are pruned (7 kept).
  Trees never travel to a synced node (`replicate.py` takes an allow list) and never enter git.

## Running it

- `CONCORDANCE_KIN=0` stops the server keeping trees; the page still works in the browser.
- `CONCORDANCE_KIN_MAX_TREES` (default 2000) and `CONCORDANCE_KIN_MAX_MB` (default 1024) are the most one server keeps. A
  tree holds up to 5,000 people and 6 MB. Anyone may start a tree, so someone could use up those places on purpose; the
  write rate limit slows that, and nothing already kept is lost to it.
- The obituary search needs `data/obituaries.db` (about 70 MB, 554,151 entries, 1873 to 2024). Download the CSV from the
  [City of Chattanooga's open data](https://data.chattanooga.gov/datasets/c39d009d151c479ab70671c5ddfe890f/about) and run
  `python tools/build_obituaries.py <file>` with `CONCORDANCE_DATA_DIR` set. Until then the page says the index is not there.

## The request

`POST /kin/read` (acts `open`, `mine`, `log`) and `POST /kin` (every write), each
`{"msg": "<JSON text>", "sig": "<b64u>", "public_key": "<b64u>"}`. The signature is Ed25519 over `nh-kin:v1`, a newline, and
the exact bytes of `msg`; `msg` holds `act`, `at` (unix seconds), `nonce`, `tree` and the act's own fields.
