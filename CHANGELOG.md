# Changelog

## 2026-12-01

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
