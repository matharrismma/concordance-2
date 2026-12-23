# The Door — getting the engine in front of agents

The remote MCP server is live and unauthenticated (Streamable HTTP). One engine, and the split between its
addresses is deliberate (2026-12-20; the same table is in `site/llms.txt`, `site/connect.html` and `GET /capabilities` →
`endpoints`):

| Address | Serves | List it as |
|---|---|---|
| `https://api.narrowhighway.com/mcp` | the whole house: every door (ask, find, walk, keep, word); `capabilities` gives the live count | **the** listing below |
| `https://narrowhighway.com/mcp` | the verification engine alone, eight tools (verify, audit, discern, find_verifier, seal_fetch, scribe, capabilities, ledger_verify) | only as a separate "checker only" entry, with the eight-tool description; never with the copy below |
| `https://narrowhighway.org/mcp/witness` | Scripture only, every tool read-only | a Scripture entry, if listed at all |

A listing that names `narrowhighway.com/mcp` beside copy about search, redact and cards sends people to an address
where those tools answer "unknown tool" (found by an outside review, 2026-12-20). The on-site doors are `/connect.html` (humans setting up
agents), `/llms.txt` (agents reading the site), and `/proof.html` (what we prove — and what we won't).

What remains is **publishing** — listing the server where agents and their people already
look. Submissions are outward-facing, so they are Matt's to send. Everything below is
ready to paste.

## Ready-to-paste listing copy

- **Name:** Concordance
- **Server URL:** `https://api.narrowhighway.com/mcp` (remote, Streamable HTTP, no auth)
- **One-liner:** Deterministic verification with receipts — verify claims across dozens of domains
  (math, physics, medicine, finance, law, ...) and get a verdict, the worked trail, and a
  permanent content-addressed seal anyone can re-check. 0 false positives, benchmarked.
- **Longer description:** Language models generate; Concordance verifies. The `verify`
  tool checks a claim deterministically (no LLM in the loop) and returns
  HOLDS / BROKEN / INCOMPLETE with the worked reasoning and a sealed receipt
  (`content_hash` + `cite_url`) that re-fetches byte-identical or not at all. Also:
  ranked `search` over a library of over half a million records, `seal_fetch` to re-verify any
  receipt, `redact` to strip PII before text travels, and a sealed connection graph. Runs
  sovereign/offline too (stdlib-first Python). The test suite covers every domain; the public
  benchmark is 1,916 labelled cases (v2.12.0) — 0 false positives and 0 false negatives on that
  benchmark, every build (not a claim the engine cannot err elsewhere). Dozens of tools live.
- **Categories:** verification · math · research · trust & safety · knowledge base
- **Maintainer:** M. Harris — mharris.wcs@icloud.com
- **Homepage:** `https://narrowhighway.com` (the site brand is Narrow Highway; the engine
  is Concordance — the tool is named for the engine)

## Where to submit — grounded against what's already listed (checked 2026-07-07)

0. **mcp.so — UPDATE, don't duplicate.** Matt's past submission is live at
   `mcp.so/server/concordance-engine/matharrismma` but describes the 1.0 engine
   ("eleven verifier tools", stdio). Update it in place (keeps any accumulated standing +
   the existing `concordance-engine` slug already matches the name): the REMOTE url
   `https://api.narrowhighway.com/mcp`, the live tool count, the copy above.
1. **Official MCP servers list** — github.com/modelcontextprotocol/servers → PR adding one
   line under "Community Servers" using the copy above. Highest trust signal; agents and
   client vendors read this list. NOT currently listed.
2. **Smithery** (smithery.ai) — "Add server", paste URL + copy. NOT currently listed.
3. **PulseMCP** (pulsemcp.com) — community directory, submission form. NOT currently listed.
4. **Glama** (glama.ai/mcp/servers) — directory with health checks; remote URL supported.
   NOT currently listed.

Naming note: the server is listed as **Concordance** — the engine's own name, and the one
Matt's existing `mcp.so` listing already uses (`concordance-engine`). Do NOT list it as
"Lighthouse": searches for that drown in Google-Lighthouse performance tools, so the 1.0
name was uncitable there. The public site remains branded "Narrow Highway" at
narrowhighway.com; the tool is named for the engine, not the domain.

## Exact paste blocks

**GitHub PR line** (modelcontextprotocol/servers → `README.md`, "Community Servers",
alphabetical — insert at the "C" position). This is the only destination that needs a
special one-line markdown format:

```
- **[Concordance](https://narrowhighway.com)** – Deterministic verification with receipts across dozens of domains (math, physics, medicine, finance, law…). Returns HOLDS/BROKEN/INCOMPLETE with the worked trail and a permanent, re-checkable content-addressed seal. No model in the loop; 0 false positives, benchmarked.
```
PR title: `Add Concordance (deterministic verification server)`
PR body: one sentence + link to `https://narrowhighway.com/proof.html` as evidence.

**Smithery / PulseMCP / Glama form fields** (paste from the listing copy above):

| Field | Value |
|---|---|
| Name | `Concordance` |
| Remote URL | `https://api.narrowhighway.com/mcp` |
| Transport | Streamable HTTP (no auth) |
| Summary | the one-liner above |
| Description | the longer description above |
| Categories/Tags | verification, math, research, trust-and-safety, knowledge-base |
| Homepage | `https://narrowhighway.com` |
| Health check | `https://api.narrowhighway.com/health` |

**mcp.so** — edit the existing `concordance-engine` listing: swap the description for the
longer copy above, set the URL to the remote `https://api.narrowhighway.com/mcp`, tool count = the live
`capabilities` count (38 when this was written; 102 as of 2026-10-16 — never paste a remembered number).

## After listing (watch the fruit)

Two honest reads on the droplet:
- `data/traffic.json` — first-party request tally by class. **As of 2026-07-08 (dated figures — re-read
  the file for today's):**
  4,683 human requests (1,205 unique IPs), 1,257 agent requests, 10,157 bot/crawler hits.
  Arrival is real; the top human page after `/` was `/almanac.html` (retired 2026-08-05; it 301s to `/`).
- `data/ledger/` — durable seals minted. **As of 2026-07-08: 26 (dated).** This is the number that
  matters: it counts how often the *moat itself* was used, not just browsed. The gap between
  1,257 agent requests and 26 seals is the whole reason to list — to convert arrival into
  verification.

Check both a week after each listing. `GET /health` is the uptime check directories will hit.

## Deliberately NOT done

- No accounts created, no PRs opened, nothing posted anywhere — that is Matt's hand.
- No analytics beyond the existing first-party activity log.
- No paid listings/ads. The math should win on its own or not at all.
