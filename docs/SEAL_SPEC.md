# The Seal, Specified — canonical form, replay, standing (2026-08-04)

Task #127 (assessment F-12). This is the NORMATIVE description of how a Narrow Highway seal is
minted and how anyone re-checks one without trusting us. The reference implementation is
`src/concordance/validate.py` (`canonical_json_bytes`, `content_hash`); the independent verifier
is `tools/verify_seal.py` (~60 lines, stdlib only, no concordance imports).

## Canonical form
1. Take the record as a JSON object.
2. **Exclude** the self-referential fields `content_hash` and `permanent_ref` (a hash cannot
   contain itself).
3. Serialize: JSON, **sorted keys**, separators `(",", ":")` (no whitespace),
   `ensure_ascii=False` — Greek and Hebrew stay human-readable in stored seals AND hash
   identically everywhere. Encode UTF-8.
4. **SHA-256** over those bytes; lowercase hex. That is the `content_hash`.

Two things a checker in another language must match. **Numbers** are written as Python writes them: the shortest decimal
that reads back to the same double, so `1.0` keeps its `.0`, and an exponent is used at 1e16 and up and below 1e-4
(`1e-05`, `1e+16`). JavaScript's `JSON.stringify` writes `1`, `0.00001` and `10000000000000000` for those and gets another
hash. This is not RFC 8785 (JCS), which writes numbers JavaScript's way and orders keys by UTF-16 unit; here keys are
ordered by code point. **Strings** escape `"`, `\` and the controls below U+0020 (`\b \f \n \r \t`, the rest `\u00xx`), and
nothing else; a lone surrogate is encoded as its own three bytes.

One canonical form for the whole floor: CAS records, the ledger, badges, and receipts all pass
through `cas.store()`, the one place a seal is born.

## What a seal binds
The record of a check holds the verdict (`overall`, `gate_results`) and, for each step, its name, status, the sentence the
check wrote (`detail`), its domain, what it rests on (`uses`) and the caller's own words for it when there were any
(`claim`). The hash binds ALL of it: alter one character and the hash moves, and `verify_seal.py` reports
TAMPERED-OR-WRONG with both hashes shown.

The numbers that were checked are not in the record and are not kept: `data.spec_hash` is the SHA-256 of the packet's
canonical JSON. Whoever holds the packet can show it is the one that was checked; the record alone shows what `detail` says.

Two more things the record does not hold. **No time:** when it was sealed is in the ledger entry that points to it, so the
same check gives the same hash on any day. **No engine version:** a later release that words a `detail` differently gives
the same claim another hash, and both records stand.

## Replay
`GET https://narrowhighway.org/seal?hash=<content_hash>` returns the record as JSON; re-run the four steps above
and compare, or `python tools/verify_seal.py record.json`. (`/s/<content_hash>` is the address to cite and to open in
a browser.) Beside the record there may be an `attestation`: who signed it, never part of the hash. Three outcomes, never two:
MATCHES / TAMPERED-OR-WRONG / NO_CLAIM (nothing to verify against is not a pass).

## Standing
Seals are append-only (CAS is idempotent; the ledger chains records, so an entry altered or taken from the middle
shows). What a chain alone cannot show is that its newest entries were removed: `ledger/verify` reports `head` and `total`
for anyone to note and compare later. A superseded or retracted
finding is recorded by a LATER record — the old seal still verifies over its own bytes; standing
is a ledger question, not a hash question. Ask `witnesses`/`attest_record` for who has borne
witness to a record since.

## Algorithm agility
Current and only algorithm: SHA-256. A future algorithm change adds a version field to new
records; existing seals keep verifying under the rules above — a seal's rules are frozen at mint.
