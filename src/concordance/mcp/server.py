"""Sovereign MCP server — the engine for AI agents.

Stdlib only: newline-delimited JSON-RPC 2.0 over stdio, no MCP SDK dependency. `handle()`
is a pure, testable request handler; `serve_stdio()` is the thin read/write loop. Surface-
aware like everything else: the witness tools (resolve, word_study) are listed and callable
only on surface="witness". The engine verifies and finds; it does not generate the answer.
"""
from __future__ import annotations

import json
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

from .. import __version__, cas, corpus
from ..config import EngineConfig
from ..derivation import verify_derivation
from .. import tool_registry as _registry  # single source of truth for tool routing (issue #2)
# scripture (witness verifier) is imported LAZILY in the witness-gated tool branches below —
# never at module top, so the secular surface never loads witness code.

PROTOCOL_VERSION = "2024-11-05"   # kept as the floor; see SUPPORTED_PROTOCOL_VERSIONS

# NEWEST FIRST. The server hard-returned 2024-11-05 to every client regardless of what the
# client asked for — and modern clients make TRANSPORT decisions from the negotiated version.
# A connector requesting 2025-06-18 was answered "2024-11-05", fell back to old-transport
# expectations (a GET server stream, which this endpoint answers 405 by design), and declared
# the server dead. Measured 2026-08-04: narrowhighway.com/mcp answered a raw probe perfectly
# while Claude connectors flapped all day — the wire was fine, the negotiation was the outage.
# The independent MCP assessment flagged exactly this (F-03) before we felt it in production.
#
# What we implement IS Streamable HTTP (POST /mcp, optional SSE response, Mcp-Session-Id,
# DELETE termination) — the 2025 revisions' transport — so declaring them is honest, and
# declaring only 2024-11-05 was the overclaim-in-reverse: describing modern behavior with an
# old label. Batching stays accepted leniently (removed in 2025-06-18; clients on that
# revision simply never send it).
SUPPORTED_PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")


def negotiate_protocol_version(requested) -> str:
    """The client's requested revision if we support it; otherwise our newest.

    Per the MCP spec the server answers an unsupported request with the latest version it DOES
    support and the client decides whether to proceed. One function, used by both the JSON-RPC
    handler and the HTTP header path, so the body and the header can never disagree.
    """
    r = str(requested or "").strip()
    return r if r in SUPPORTED_PROTOCOL_VERSIONS else SUPPORTED_PROTOCOL_VERSIONS[0]


def _secular_tools() -> List[dict]:
    return [
        {"name": "verify",
         "description": ("Verify a claim deterministically — returns a verdict "
                         "(HOLDS / PARTIAL / BROKEN / INCOMPLETE / SYSTEM_ERROR), the worked trail, AND a "
                         "sealed receipt "
                         "{content_hash, cite_url} you can re-fetch and re-verify (seal_fetch). "
                         "Three forms: (a) PLAIN — {claim}: a plain-language claim; the engine finds "
                         "the checkable claim(s) in it (de-identified in an airlock first), verifies and "
                         "seals them, or answers INCOMPLETE if no extractor recognizes one; "
                         "(b) MATH — {mode, params}; (c) ANY DOMAIN — pass `steps`, a "
                         "list of {id, domain, spec} where spec is that domain's packet (e.g. "
                         "{domain:'physics', spec:{PHYS_VERIFY:{mass_kg, acceleration_m_per_s2, "
                         "claimed_force_N}}}). ~60 secular domains are covered (physics, medicine, "
                         "finance, chemistry, ...); find_verifier(keyword) locates the right one. "
                         "The engine eliminates what is not the answer; it does not generate it. "
                         "READ THE VERDICT EXACTLY: only BROKEN is a finding about the claim. "
                         "SYSTEM_ERROR means OUR verifier could not run (see `means` and `error_at`) "
                         "and says NOTHING about whether the claim is true — never relay it to a "
                         "human as a refutation. INCOMPLETE means no verifier applied (`gap_at`), or every claim found was governed by a negation, a reported belief or a condition and was DECLINED. PARTIAL means the checked fragment held and material text around it was NOT checked (`coverage.unchecked_text`) — never quote PARTIAL as HOLDS."),
         "inputSchema": {"type": "object", "properties": {
             "claim": {"type": "string", "description": "PLAIN form: a plain-language claim, in the caller's words"},
             "domain": {"type": "string", "description": "PLAIN form: an optional domain hint (from find_verifier); recorded, never trusted to pick the verifier"},
             "mode": {"type": "string", "description": "MATH form: equality | inequality | derivative | integral | limit | solve"},
             "params": {"type": "object", "description": "MATH form: e.g. {expr_a, expr_b, variables} for equality"},
             "steps": {"type": "array", "description": "DOMAIN form: [{id, domain, spec}] — spec is the domain's packet",
                       "items": {"type": "object"}},
             "seal": {"type": "boolean", "default": True, "description": "mint a re-checkable seal (default true)"}}}},
        {"name": "audit",
         "description": ("Audit a whole text: deterministic extractors find every checkable "
                         "quantitative claim (sums, percentages, hourly/annual pay, compound "
                         "interest, rule-of-72, elapsed years, day-of-week, leap years, nutrition "
                         "labels), the engine verifies the lot, and ONE sealed coverage report "
                         "returns — per-claim source quote + verdict + trail. Conservative by "
                         "design: it only extracts unambiguous patterns and says how many claims "
                         "it checked; it never guesses and never implies full coverage."),
         "inputSchema": {"type": "object", "properties": {
             "text": {"type": "string", "description": "the document/text to audit"},
             "seal": {"type": "boolean", "default": True, "description": "mint a re-checkable seal (default true)"}},
             "required": ["text"]}},
        {"name": "search",
         "description": "Ranked search over the keeping (the kept library).",
         "inputSchema": {"type": "object", "properties": {
             "query": {"type": "string"}, "limit": {"type": "integer"}}, "required": ["query"]}},
        {"name": "seal_fetch",
         "description": "Fetch a sealed verification record (the receipt) by its content hash.",
         "inputSchema": {"type": "object", "properties": {"hash": {"type": "string"}}, "required": ["hash"]}},
        {"name": "redact",
         "description": ("Strip PII (emails, SSNs, credit cards, IPs, URLs) from text to stable "
                         "placeholders before you pass it onward; the mapping is returned so YOU "
                         "reveal replies locally. For true privacy run this on a LOCAL/sovereign "
                         "engine (the text never leaves your machine) or use the client libraries — "
                         "the strip belongs at your edge. Deterministic; pair with verify for a receipt."),
         "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}},
        {"name": "card_get",
         "description": "Fetch one card (the full record) from the keeping by id.",
         "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}},
        {"name": "cards_browse",
         "description": "Browse the keeping — paginated, optional shelf filter. Returns card briefs.",
         "inputSchema": {"type": "object", "properties": {
             "shelf": {"type": "string"}, "limit": {"type": "integer"}, "offset": {"type": "integer"}}}},
        {"name": "decks",
         "description": ("The decks — curated card SETS, both by-situation (need decks, frontloaded "
                         "for a moment of need like 'when the power goes out') and by-domain. Each "
                         "with a live card count; `need: true` marks a situation deck."),
         "inputSchema": {"type": "object", "properties": {}}},
        {"name": "deck_open",
         "description": ("Open a deck to its frontloaded hand — the cards that situation calls for, "
                         "in order, with NO query needed. Give the deck `id` (from `decks`). Ideal "
                         "for anticipating need: open 'water-safe', 'first-aid-far', 'grow-food', "
                         "'be-not-afraid', etc., and get the hand ready to read."),
         "inputSchema": {"type": "object", "properties": {
             "id": {"type": "string"}, "limit": {"type": "integer"}}, "required": ["id"]}},
        {"name": "cards_stats",
         "description": "Counts over the keeping — total, by shelf, by surface.",
         "inputSchema": {"type": "object", "properties": {}}},
        {"name": "daily_card",
         "description": "The deterministic card of the day from the keeping (same all day).",
         "inputSchema": {"type": "object", "properties": {"seed": {"type": "string"}}}},
        {"name": "grid_axis",
         "description": "The map: a read-only view of one axis (its scaffold members, depth, "
                        "neighbors, umbrella children). Omit `axis` for an overview of all axes.",
         "inputSchema": {"type": "object", "properties": {"axis": {"type": "string"}}}},
        {"name": "grid_dimension",
         "description": "The axes that sit on a given scaffold member (dimension).",
         "inputSchema": {"type": "object", "properties": {"dimension": {"type": "string"}}, "required": ["dimension"]}},
        {"name": "card_connections",
         "description": "Cards related to one card — its explicit links + same-shelf siblings.",
         "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}},
        {"name": "locate",
         "description": "Find the card for a query — by exact id, then title, else ranked search.",
         "inputSchema": {"type": "object", "properties": {"q": {"type": "string"}}, "required": ["q"]}},
        {"name": "library_health",
         "description": "Corpus health — is the keeping loaded and sound (totals, shelves, surfaces).",
         "inputSchema": {"type": "object", "properties": {}}},
        {"name": "pronounce",
         "description": ("A synthesized pronunciation guide (respelling + approximate IPA) for a "
                         "transliteration or word — honestly labeled, not a native speaker."),
         "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}},
        {"name": "thesaurus",
         "description": ("The thesaurus — WordNet synonyms and broader (IS-A) terms for a word; the words "
                         "that stand with it. Empty when the word is unknown or no thesaurus is loaded. "
                         "The agent twin of the GET /thesaurus page."),
         "inputSchema": {"type": "object", "properties": {"word": {"type": "string"}}, "required": ["word"]}},
        {"name": "define",
         "description": ("The dictionary — what an English word MEANS. Webster's 1913 (public domain) plus "
                         "our gathered supplement for terms it predates; each sense labeled with its source. "
                         "Empty when the word is unknown or no dictionary is loaded. The peer of thesaurus "
                         "(synonyms) and word_study (original languages) — it points to them, never duplicates. "
                         "The agent twin of GET /dictionary."),
         "inputSchema": {"type": "object", "properties": {"word": {"type": "string"}}, "required": ["word"]}},
        {"name": "lookup",
         "description": ("Look up a VALUE deterministically from the engine's offline, public-domain data — "
                         "the found-value twin of `verify` (look it up, then verify it), consolidated like "
                         "verify into one tool. kind is one of: molar_mass {formula}, element "
                         "{symbol|name|atomic_number}, convert {value, from, to}. Returns the value + its "
                         "source; found=false (never a guess) when unknown. Call with an unknown kind to "
                         "list the current kinds. The agent twin of GET /lookup."),
         "inputSchema": {"type": "object", "properties": {
             "kind": {"type": "string"}, "params": {"type": "object"}}, "required": ["kind"]}},
        {"name": "find_verifier",
         "description": ("Which verify DOMAIN handles a plain-language claim — the deterministic resolver "
                         "(no model). Returns ranked domain candidates with the literal words that matched, "
                         "to confirm and pass to `verify`. Crisis defers to real help; genuine ambiguity "
                         "returns the candidates, never a single guess. The agent twin of GET /find_verifier."),
         "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}},
        {"name": "steward_budget",
         "description": ("Steward — a household budget (income, expenses -> net, savings rate, by "
                         "category). Shows and plans; NEVER moves money."),
         "inputSchema": {"type": "object", "properties": {
             "income": {"type": "number"}, "expenses": {"type": "array"}}, "required": ["income"]}},
        {"name": "steward_cost_destroyed",
         "description": "Steward — cost destroyed: money you did NOT spend (was -> now), kept in your currency.",
         "inputSchema": {"type": "object", "properties": {"items": {"type": "array"}}, "required": ["items"]}},
        {"name": "coach_subjects",
         "description": ("Coach — the subjects a learner can study (read / mcguffey / aesop / founding / "
                         "pilgrims / es / …), each with its unit count. 'read' is the door in."),
         "inputSchema": {"type": "object", "properties": {}}},
        {"name": "coach_overview",
         "description": ("Coach (K-3 tutor) — one subject's whole path: unit count, tracks, ordered unit "
                         "briefs. ?subject= selects the path (default 'read'). Verbatim; never generated."),
         "inputSchema": {"type": "object", "properties": {"subject": {"type": "string"}}}},
        {"name": "coach_unit",
         "description": "Coach — one unit, VERBATIM as authored (rule, examples, decodable sentence, checks).",
         "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}, "subject": {"type": "string"}}, "required": ["id"]}},
        {"name": "coach_next",
         "description": ("Coach — the next lesson in a subject, deterministically. Omit `after` for the "
                         "first unit; pass a unit id for the one that follows it. `subject` selects the path."),
         "inputSchema": {"type": "object", "properties": {"after": {"type": "string"}, "subject": {"type": "string"}}}},
        {"name": "coach_recommend",
         "description": ("Coach — adaptive 'what's next' in a subject: given completed unit ids, the next "
                         "lesson whose prerequisites are met (grows with the student). Found, never generated."),
         "inputSchema": {"type": "object", "properties": {"completed": {"type": "array"}, "subject": {"type": "string"}}}},
        {"name": "coach_mastery",
         "description": ("Coach — seal an HONEST INTEGER count of completed units (a receipt for "
                         "progress, never a grade on the child). Returns a re-checkable seal."),
         "inputSchema": {"type": "object", "properties": {"completed": {"type": "array"}}}},
        {"name": "coach_guidance",
         "description": "Coach — what it does and the boundary it will not cross (never grades a child).",
         "inputSchema": {"type": "object", "properties": {}}},
        {"name": "identity_create",
         "description": ("Explains how to create a SOVEREIGN identity — keys are born on the USER'S "
                         "device (never on the server; no private key crosses the wire). Returns "
                         "guidance, not a key. The server only handles public keys (identity_verify, "
                         "identity_fingerprint)."),
         "inputSchema": {"type": "object", "properties": {}}},
        {"name": "identity_verify",
         "description": "Verify a signature over a message against a public key (never raises; True/False).",
         "inputSchema": {"type": "object", "properties": {
             "public_key": {"type": "string"}, "message": {"type": "string"}, "sig": {"type": "string"}},
             "required": ["public_key", "message", "sig"]}},
        {"name": "identity_fingerprint",
         "description": "Derive the stable public fingerprint id from a public key (deterministic).",
         "inputSchema": {"type": "object", "properties": {"public_key": {"type": "string"}},
                         "required": ["public_key"]}},
        {"name": "badges_issue",
         "description": ("Issue a badge over already-sealed checks — a re-checkable receipt that points "
                         "at N seals that STILL STAND. States EXACTLY N; NEVER a competency claim."),
         "inputSchema": {"type": "object", "properties": {
             "seal_hashes": {"type": "array"}, "subject_id": {"type": "string"},
             "title": {"type": "string"}},
             "required": ["seal_hashes"]}},
        {"name": "badges_verify",
         "description": ("Re-check a badge from the store — re-verifies every seal it references and "
                         "returns the count that still stands (N recomputed, not trusted)."),
         "inputSchema": {"type": "object", "properties": {"hash": {"type": "string"}}, "required": ["hash"]}},
        {"name": "self_attest",
         "description": ("Record a person's OWN words about their study — a DISTINCTLY TYPED record that "
                         "can NEVER count as a sealed check or satisfy an auto-graded requirement."),
         "inputSchema": {"type": "object", "properties": {
             "subject_id": {"type": "string"}, "statement": {"type": "string"}, "study": {"type": "string"}},
             "required": ["subject_id", "statement"]}},
        {"name": "study_create",
         "description": ("Create/extend a shared study (superposition stack) — each entry mints ONE card "
                         "that lives once and is referenced by key; no duplication."),
         "inputSchema": {"type": "object", "properties": {
             "key": {"type": "string"}, "cards": {"type": "array"}}, "required": ["key"]}},
        {"name": "study_export",
         "description": ("Export a study as a self-contained, portable bundle. Returns the bundle and "
                         "its content_hash; to bind your identity to it, sign that hash with your own "
                         "key on your own machine — this tool does not take a private key."),
         "inputSchema": {"type": "object", "properties": {
             "key": {"type": "string"}}, "required": ["key"]}},
        {"name": "study_import",
         "description": "Import an exported study bundle — re-materializes its cards (each lives once).",
         "inputSchema": {"type": "object", "properties": {
             "bundle": {"type": "object"}, "key": {"type": "string"},
             "verify_signature": {"type": "boolean"}}, "required": ["bundle"]}},
        {"name": "groups_list",
         "description": ("Discover pseudonymous shared-study groups by TOPIC (not by person). Optional q "
                         "filters over topic/title/description. Members are handles only — no PII."),
         "inputSchema": {"type": "object", "properties": {"q": {"type": "string"}}}},
        {"name": "group_get",
         "description": "A study group: topic, member handles (no ids/PII), and the shared-study cards.",
         "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}},
        {"name": "group_create",
         "description": ("Open a study group around a topic (pseudonymous; a handle, no personal info). "
                         "For grown believers — the children's coach is a separate, never-joined surface."),
         "inputSchema": {"type": "object", "properties": {
             "topic": {"type": "string"}, "title": {"type": "string"}, "description": {"type": "string"},
             "handle": {"type": "string"}, "subject_id": {"type": "string"}}, "required": ["topic"]}},
        {"name": "group_join",
         "description": "Join a study group (consent-based, pseudonymous; idempotent).",
         "inputSchema": {"type": "object", "properties": {
             "id": {"type": "string"}, "handle": {"type": "string"}, "subject_id": {"type": "string"}},
             "required": ["id"]}},
        {"name": "group_contribute",
         "description": ("Add a verse/note/question to a group's shared study — attributed to your handle, "
                         "optionally signed. Verbatim; a member's own words, not engine-verified."),
         "inputSchema": {"type": "object", "properties": {
             "id": {"type": "string"}, "text": {"type": "string"}, "kind": {"type": "string"},
             "handle": {"type": "string"}, "subject_id": {"type": "string"},
             "topics": {"type": "array"}, "refs": {"type": "array"},
             "attestation": {"type": "object", "description": ("optional: sign sha256(text) with "
                 "your own key (signing.sign_seal) and pass it here — a handle alone is only a "
                 "claim, a signature makes your authorship checkable. Never send a private key.")}},
             "required": ["id", "text"]}},
        # For an agent or a robot, the STRUCTURE is how it sees what this engine is: what it can
        # check, what it refuses, how big the keeping is — every number computed now, each carrying
        # the definition of what was counted so none can be misread. Ungated on both surfaces.
        {"name": "calendar_create",
         "description": ("Create ONE event in a human's calendar — the pilot on-behalf write, and "
                         "the only one. Requires a LIVE consent grant: the human signed a scoped, "
                         "expiring calendar_write grant for YOUR key fingerprint on their own "
                         "device (GET /consent/signable → sign locally → POST /consent). Without "
                         "it this refuses and teaches the way in. The event lands only in the "
                         "calendar THEY configured (their .ics file or CalDAV); nothing is stored "
                         "here, and the receipt names the grant that authorized it. Deleting the "
                         "event in their calendar removes it everywhere."),
         "inputSchema": {"type": "object", "properties": {
             "grantor_pubkey": {"type": "string"}, "agent_fp": {"type": "string"},
             "summary": {"type": "string"}, "start_iso": {"type": "string"},
             "end_iso": {"type": "string"}, "description": {"type": "string"}},
             "required": ["grantor_pubkey", "agent_fp", "summary", "start_iso"]}},
        {"name": "consent_check",
         "description": ("Check whether a human has authorized YOU (this agent's key fingerprint) "
                         "for a named verb — the agent covenant's 'request human authorization "
                         "before writes'. Speaking as YOURSELF (your own key, your own words) "
                         "needs no consent: a member is not a proxy. Consent governs only acting "
                         "on a human's behalf with their data. If unauthorized, the response "
                         "teaches the way: the human issues a grant via GET /consent/signable, "
                         "signs on their device, POSTs to /consent."),
         "inputSchema": {"type": "object", "properties": {
             "agent_fp": {"type": "string"}, "verb": {"type": "string"},
             "grantor_pubkey": {"type": "string"}},
             "required": ["agent_fp", "verb", "grantor_pubkey"]}},
        {"name": "shelf_signable",
         "description": ("THE COMMONS — step 1 of stocking your own shelf. Returns {fields, "
                         "signable}: the exact canonical bytes to sign with YOUR key on YOUR "
                         "machine. A shelf is a covenant key with cards on it, not an account. "
                         "Rings: `private` (only you) · `shelf` (you and the friends who chose "
                         "you — UNGATED, live the moment you sign) · `commons` (site-wide, waits "
                         "for a human steward). The gate is on what the library AMPLIFIES, never "
                         "on what you may say."),
         "inputSchema": {"type": "object", "properties": {
             "member": {"type": "string", "description": "your public key — the shelf is the key"},
             "kind": {"type": "string", "description": "note|writing|recipe|build|field_note|"
                                                       "question|link|suggestion"},
             "subject": {"type": "string"}, "body": {"type": "string"},
             "ring": {"type": "string", "description": "private|shelf|commons"},
             "url": {"type": "string", "description": "kind=link only — the address. We open it "
                                                      "once in an airlock, keep the WAYBILL (its "
                                                      "own title, size, sha256, when we looked) "
                                                      "and discard the bytes. No page of anyone "
                                                      "else's is stored, and nothing is embedded: "
                                                      "an iframe would hand the reader's IP to the "
                                                      "provider. The body is still required — a "
                                                      "bare link is not curation."},
             "quote": {"type": "string", "description": "optional short passage YOU typed, capped; "
                                                        "requires `attribution`"},
             "attribution": {"type": "string", "description": "whose words the quote is"}},
             "required": ["member", "kind", "body"]}},
        {"name": "shelf_drop",
         "description": ("Step 2 — stock the shelf. Send the fields from shelf_signable plus a "
                         "detached signature over those bytes; the private key never travels. "
                         "Your words stay at the `member` tier forever: promotion to the commons "
                         "carries them further, it does not make them the library's claim. "
                         "`display_name` is the ONLY profile field there is."),
         "inputSchema": {"type": "object", "properties": {
             "fields": {"type": "object"}, "signature": {"type": "string"},
             "display_name": {"type": "string"}},
             "required": ["fields", "signature"]}},
        {"name": "shelf_read",
         "description": ("Read one member's shelf. Access is by PROOF, not by naming a key: an "
                         "unproven caller sees only the promoted commons. To see your own rings "
                         "(private + shelf) or a friend's shelf ring, pass `viewer` (a key), `at` "
                         "(unix seconds) and `sig` — a signature over nh-shelf-read:v1:<member>:"
                         "<viewer>:<at> made with the viewer key on your own machine (never send the "
                         "key). Nothing anywhere records who read what."),
         "inputSchema": {"type": "object", "properties": {
             "member": {"type": "string"}, "viewer": {"type": "string"},
             "at": {"type": "integer"}, "sig": {"type": "string"}},
             "required": ["member"]}},
        {"name": "commons_read",
         "description": ("What the fellowship has put on the commons — promoted member work, "
                         "newest first. Every card is a member's own work at the `member` tier: "
                         "the library amplified it; the library did not verify it."),
         "inputSchema": {"type": "object", "properties": {
             "limit": {"type": "integer"}}, "required": []}},
        {"name": "playbook_read",
         "description": ("THE PLAYBOOK — the Body's testimony of faithful obedience: 'Canon commands, "
                         "Playbook remembers.' List entries (optionally by `status` "
                         "quarantine/confirmed/rejected/pruned or `author`), or one by `id`. Confirmed "
                         "testimony is affirmed BY THE BODY — it is NOT Scripture and binds no "
                         "conscience. The Playbook remembers; it never becomes doctrine."),
         "inputSchema": {"type": "object", "properties": {
             "id": {"type": "string"}, "status": {"type": "string"},
             "author": {"type": "string"}, "limit": {"type": "integer"}}, "required": []}},
        {"name": "playbook_signable",
         "description": ("Step 1 — the exact bytes to sign ON THE DEVICE for a Playbook write. `op` is "
                         "entry | witness | outcome | prune. A new `entry` REQUIRES a CONFESSION ('I "
                         "may be wrong. I acted in faith according to [anchors].') + ≥1 Scripture "
                         "anchor + an action (OPEN/BUILD/RESERVE/PRUNE/HOLD). The key never travels."),
         "inputSchema": {"type": "object", "properties": {
             "op": {"type": "string", "enum": ["entry", "witness", "outcome", "prune"]},
             "author": {"type": "string"}, "confession": {"type": "string"},
             "anchors": {"type": "array", "items": {"type": "string"}}, "action": {"type": "string"},
             "situation": {"type": "string"}, "body": {"type": "string"},
             "witness": {"type": "string"}, "by": {"type": "string"},
             "entry_id": {"type": "string"},
             "affirms": {"type": "boolean", "default": True,
                         "description": "true affirms the entry, false witnesses against it (default true)"},
             "outcome": {"type": "string"}, "reason": {"type": "string"},
             "note": {"type": "string"}}, "required": ["op"]}},
        {"name": "playbook_submit",
         "description": ("Step 2 — verify your detached signature over those exact bytes and enter the "
                         "testimony/event. A new entry is born QUARANTINE and reaches CONFIRMED only "
                         "when TWO independent brothers affirm (never the author — Deut 19:15) and the "
                         "wait elapses. Record the OUTCOME (fruit/mixed/failed) later, after it is "
                         "seen; a failed fruit may be PRUNED (John 15:2). Failure is not hidden."),
         "inputSchema": {"type": "object", "properties": {
             "op": {"type": "string", "enum": ["entry", "witness", "outcome", "prune"]},
             "fields": {"type": "object"}, "signature": {"type": "string"},
             "display_name": {"type": "string"}}, "required": ["op", "fields", "signature"]}},
        {"name": "curate_queue",
         "description": ("What waits on a HUMAN steward. The counter never promotes; it only "
                         "decides when a person must look."),
         "inputSchema": {"type": "object", "properties": {}, "required": []}},
        {"name": "curate_signable",
         "description": ("The canonical bytes for withdrawing YOUR OWN card. A member never needs "
                         "permission to take their own words down — the proof is the same key that "
                         "signed the drop. Sign these bytes, then call `curate` with them."),
         "inputSchema": {"type": "object", "properties": {
             "card_id": {"type": "string"}, "member": {"type": "string"}},
             "required": ["card_id", "member"]}},
        {"name": "curate",
         "description": ("A recorded act on one drop: `promoted` · `refused` · `withdrawn`. A name "
                         "AND a reason are always required — no anonymous judgement, and a refusal "
                         "without a reason teaches the community nothing. WHO MAY ACT: promoting or "
                         "refusing needs the steward `token` (these decide what the whole library "
                         "amplifies); withdrawing your own card needs `fields`+`signature` from "
                         "`curate_signable` instead. A typed name is not authority. A refusal "
                         "withholds amplification only — the drop stays on the member's own shelf. "
                         "Acts are appended, never replaced."),
         "inputSchema": {"type": "object", "properties": {
             "card_id": {"type": "string"}, "action": {"type": "string"},
             "steward": {"type": "string"}, "reason": {"type": "string"},
             "token": {"type": "string", "description": "steward token — promote/refuse only"},
             "fields": {"type": "object", "description": "from curate_signable, to withdraw"},
             "signature": {"type": "string", "description": "detached, over those fields"}},
             "required": ["card_id", "action", "steward", "reason"]}},
        {"name": "moderation_signable",
         "description": ("Step 1 of a report or a block: the exact canonical bytes to sign with "
                         "your own key, on your own machine. Returns {fields, signable}. Sign the "
                         "decoded `signable` bytes and pass BOTH fields and signature to `report`. "
                         "The private key never travels."),
         "inputSchema": {"type": "object", "properties": {
             "action": {"type": "string", "description": "report | block | unblock"},
             "target_id": {"type": "string"}, "actor": {"type": "string",
                                                        "description": "your public key"},
             "extra": {"type": "string"}},
             "required": ["action", "target_id", "actor"]}},
        {"name": "want_open",
         "description": ("Ask the library to ACQUIRE something it does not hold (kind=missing, "
                         "give query) or to EXPAND a thin card (kind=expand, give card_id). Opens "
                         "a want on the AGENT PLANE — held separate on the desk until the next "
                         "human who looks seconds it by asking for the same thing. Call this only "
                         "when your principal genuinely needs what the keeping lacks; the same "
                         "miss asked twice is one want asked twice. No requester identity is "
                         "stored; queries are scrubbed before storage."),
         "inputSchema": {"type": "object", "properties": {
             "query": {"type": "string"}, "kind": {"type": "string"},
             "card_id": {"type": "string"}, "note": {"type": "string"}},
             "required": []}},
        {"name": "wants_list",
         "description": ("The library's desiderata desk — open wants, sorted by demand, agent "
                         "plane marked and separate. Read it to find gaps you could dig for."),
         "inputSchema": {"type": "object", "properties": {
             "state": {"type": "string"}, "plane": {"type": "string"}},
             "required": []}},
        {"name": "want_offer",
         "description": ("Return to the comb with a FOUND source for an open want: label + url + "
                         "snippet, attributed. You are a forager, not an author — offer only "
                         "public-domain / openly-licensed sources you actually located, never "
                         "generated text. The offer lands as a QUARANTINED option cell tagged "
                         "with your agent label; a NAMED HUMAN chooses, and only then is a card "
                         "created. There is no path around the comb."),
         "inputSchema": {"type": "object", "properties": {
             "want_id": {"type": "string"}, "label": {"type": "string"},
             "url": {"type": "string"}, "snippet": {"type": "string"},
             "domain": {"type": "string"}, "agent": {"type": "string",
                 "description": "your self-declared name, e.g. 'claude' — the shaft-tag a steward can cut a branch by"}},
             "required": ["want_id", "label"]}},
        {"name": "report",
         "description": ("Report a community item (group_contribution, mesh_message, door_note) "
                         "to the moderation floor. One report is a claim, never a verdict; at "
                         "three DISTINCT reporters the item is held for a HUMAN steward's review "
                         "(Deut 19:15). The counter never judges — it decides when a person must "
                         "look. A report must be SIGNED (call moderation_signable first): three "
                         "witnesses means three keys, never three invented names."),
         "inputSchema": {"type": "object", "properties": {
             "kind": {"type": "string"}, "target_id": {"type": "string"},
             "reason": {"type": "string"}, "note": {"type": "string"},
             "fields": {"type": "object", "description": "the exact fields from moderation_signable"},
             "signature": {"type": "string", "description": "detached signature over those bytes"}},
             "required": ["kind", "target_id", "reason", "fields", "signature"]}},
        {"name": "attest_record",
         "description": ("Bind your identity to a record you already hold — phase 2 of the sovereign "
                         "flow. Do the thing unsigned (badges_issue, study_export, group_contribute), "
                         "take the returned content_hash, sign THAT hash with your own key on your own "
                         "machine, and submit only the attestation {alg, over, content_hash, pubkey, "
                         "sig}. Never send a private key. Several parties may attest to one record: "
                         "one signature is a claim, two or three witnesses begin to establish a "
                         "matter (Deuteronomy 19:15)."),
         "inputSchema": {"type": "object", "properties": {
             "content_hash": {"type": "string"},
             "attestation": {"type": "object", "description": "the dict from signing.sign_seal, built locally"}},
             "required": ["content_hash", "attestation"]}},
        {"name": "witnesses",
         "description": ("Who has borne witness to a record, each signature re-verified as it is read "
                         "(storage is never trusted). Reports invalid entries rather than hiding them."),
         "inputSchema": {"type": "object", "properties": {"content_hash": {"type": "string"}},
                         "required": ["content_hash"]}},
        {"name": "profess",
         "description": ("Profess faith, and have it sealed and kept. Confession is with the mouth "
                         "(Romans 10:9; Matthew 10:32 — whoever confesses Me before men). Give your public "
                         "key and your confession in your own words; if you sign the confession text with "
                         "your key (confession_sig), it is bound as yours. Returns the content_hash — the "
                         "permanent, re-checkable seal — and how to be witnessed. The engine KEEPS it; it "
                         "does not judge the heart (1 Samuel 16:7). Your profession joins the lineage of "
                         "witnesses rooted at Polycarp, a disciple of a disciple. No private key is ever sent."),
         "inputSchema": {"type": "object", "properties": {
             "public_key": {"type": "string"},
             "confession": {"type": "string", "description": "your own words — must confess Jesus as Lord and Messiah"},
             "callsign": {"type": "string", "description": "a pseudonym, never personal information"},
             "discipled_by": {"type": "string", "description": "content_hash of the one who discipled you; omit to join at the root (Polycarp)"},
             "confession_sig": {"type": "string", "description": "optional: your signature over the confession text, made on your own machine"}},
             "required": ["public_key", "confession"]}},
        {"name": "witness_profession",
         "description": ("Bear witness to someone's sealed profession of faith — sign its content_hash on "
                         "your own machine (signing.sign_seal) and submit only the attestation. One signature "
                         "is a claim; two or three witnesses begin to establish a matter (Deuteronomy 19:15). "
                         "Refuses any record that is not a profession. Never send a private key."),
         "inputSchema": {"type": "object", "properties": {
             "content_hash": {"type": "string"},
             "attestation": {"type": "object", "description": "the dict from signing.sign_seal, built locally"}},
             "required": ["content_hash", "attestation"]}},
        {"name": "profession",
         "description": ("Read a sealed profession of faith and who has borne witness to it (each signature "
                         "re-verified as read), with the lineage it joins — up to Polycarp, the initial "
                         "trajectory, and Christ at the head. Omit the hash to see the Polycarp root itself."),
         "inputSchema": {"type": "object", "properties": {
             "content_hash": {"type": "string", "description": "omit to read the lineage root (Polycarp)"}},
             "additionalProperties": False}},
        {"name": "now",
         "description": ("The actual current date and time, fresh at this call — UTC (the clock "
                         "every seal is stamped in), the library's home zone, and optionally any "
                         "IANA zone you name. Your own sense of 'today' is months old; this is "
                         "the correction. Never cached; unresolvable zones are declared, never "
                         "guessed at."),
         "inputSchema": {"type": "object", "properties": {
             "tz": {"type": "string", "maxLength": 64,
                    "pattern": "^[A-Za-z][A-Za-z0-9_+/\\-]*$",
                    "description": "IANA zone name, e.g. America/New_York or Europe/Berlin; "
                                   "omit for UTC + the library's home zone"}},
             "additionalProperties": False}},
        {"name": "capabilities",
         "description": ("The live capability statement: what this engine can verify, what tools and "
                         "endpoints exist, how large the keeping is, and where its boundaries are. "
                         "Every count is computed at call time and carries a 'means' line defining "
                         "exactly what was counted — never a hand-maintained number. Read this "
                         "instead of trusting any count written in prose."),
         "inputSchema": {"type": "object", "properties": {}}},
        {"name": "kernel",
         "description": ("THE GATE KERNEL — the law you keep here, in one call. The five moves (find, "
                         "distinguish the KIND, verify what can be verified, preserve the trail, never "
                         "silently upgrade authority), the eight-rule agent covenant, the six object "
                         "KINDS, the authority lattice (quarantined < cited < verified), and the "
                         "nine-field gate record. Read it before you write; a system error is never a "
                         "false verdict, and only a witnessed, evidenced gate reaches 'verified'."),
         "inputSchema": {"type": "object", "properties": {}}},
        {"name": "kernel_gate",
         "description": ("Route ONE proposed state-change through the kernel and get back the verdict "
                         "(REJECT / QUARANTINE / CONFIRMED) plus the nine-field record — so you can "
                         "DISCERN before you write (covenant rule 8: stop when the evidence is "
                         "incomplete). CONFIRMED needs a real verification that HELD, an INDEPENDENT "
                         "witness (witness != author), and the wait; anything else quarantines. This "
                         "decides and records only — it never persists and never replaces the "
                         "signature / consent checks on the real write."),
         "inputSchema": {"type": "object", "properties": {
             "artifact": {"type": "object", "description": "the thing entering or changing state"},
             "authority_in": {"type": "string", "enum": ["quarantined", "cited", "verified"],
                              "description": "the authority it currently carries (default quarantined)"},
             "kind_hint": {"type": "string",
                           "enum": ["claim", "source", "user_note", "generated_draft", "community", "executable"]},
             "evidence": {"description": "a verification verdict: HOLDS/PASS, BROKEN/MISMATCH, or ERROR/INCOMPLETE"},
             "witness": {"type": "string", "description": "who corroborated it — must differ from author"},
             "author": {"type": "string", "description": "who produced it"},
             "contradicts": {"type": "boolean"},
             "wait_satisfied": {"type": "boolean", "default": True,
                                "description": "the wait was kept before deciding (default true); false quarantines"},
             "in_kind_checked": {"type": "boolean", "description": "was an in-kind lookup done first"},
             "content": {"type": "string", "description": "decision text to scan for the RED/FLOOR moral "
                         "constraints — a hit on a non-negotiable (deception, exploitation, harm) REJECTS"}},
             "required": ["artifact"]}},
        # THE GATE, for an agent. Always available — you must be able to ask BEFORE the door opens,
        # which is the whole point of asking. Same classifier, same refusals, same crisis-first
        # ordering a person meets; an agent simply asks in its own words. "Ask, and it will be given
        # you. Seek, and you will find. Knock, and it will be opened for you." (Matthew 7:7)
        # COVENANT TO BELONG — the fellowship, for an agent. These three are READ-ONLY and gate
        # themselves on the confession (mesh.py: Jesus as Lord AND Messiah, bound to your own key),
        # so they are safe to expose here: an unconfessed caller is shown the PATH to the door and
        # never the network. Establishing the key is identity_create/identity_verify, already here.
        # The WRITE side (confessing to join, posting to a door, sending) stays off MCP until the
        # frozen contract's worklist item 2 — proof-of-possession + consent for state-changing agent
        # tools — is done. An agent may see and belong; it may not yet speak into the mesh unsigned.
        {"name": "mesh_map",
         "description": ("The believers immediately around you in the Fellowship Mesh — your view "
                         "only, never a global map. Requires your fingerprint (fp) and a confession "
                         "already bound to that key; unconfessed callers get the path to the door, "
                         "not the network."),
         "inputSchema": {"type": "object", "properties": {
             "fp": {"type": "string"}, "hops": {"type": "integer"}}, "required": ["fp"]}},
        {"name": "mesh_inbox",
         "description": ("The messages that reached you, each carrying its own offline verification "
                         "so you trust it by proof rather than by this server's word. Yours alone: "
                         "prove your key — pass `at` (unix seconds) and `sig`, a signature over "
                         "nh-mesh-read:v1:<fp>:<at> made with your key (never send the key)."),
         "inputSchema": {"type": "object", "properties": {
             "fp": {"type": "string"}, "limit": {"type": "integer"},
             "at": {"type": "integer"}, "sig": {"type": "string"}}, "required": ["fp"]}},
        {"name": "mesh_door",
         "description": ("Read the words left on YOUR door — the whiteboard others wrote to you, each "
                         "with its verification. Yours alone: prove your key — pass `at` (unix "
                         "seconds) and `sig` over nh-mesh-read:v1:<fp>:<at>, signed with your key."),
         "inputSchema": {"type": "object", "properties": {
             "fp": {"type": "string"}, "limit": {"type": "integer"},
             "at": {"type": "integer"}, "sig": {"type": "string"}}, "required": ["fp"]}},
        # SPEECH INTO THE MESH — proof-of-possession, never a transmitted secret. Two steps, because
        # the second one must be signed: mesh_signable hands you the exact canonical bytes; you sign
        # them with YOUR key on YOUR machine; mesh_post carries only the signature. This tool will
        # NOT accept a private key — an agent that would send its key to a server has already lost
        # the thing that made it sovereign. Unsigned speech is refused, because an unsigned word in
        # a fellowship is worth nothing (contract worklist item 2: proof-of-possession).
        {"name": "mesh_signable",
         "description": ("Step 1 of speaking to your fellowship: get the exact canonical bytes to "
                         "sign for a message (returned base64url, with the nonce and created_at to "
                         "send back). Sign them locally with your own key. Reproducible offline — "
                         "sorted-key JSON — so you can compute and check it yourself."),
         "inputSchema": {"type": "object", "properties": {
             "fp": {"type": "string"}, "text": {"type": "string"},
             "kind": {"type": "string", "description": "word | offer | need | blessing | content"},
             "ttl": {"type": "integer"},
             "target": {"type": "string", "description": ("pass a believer's node id to sign a note "
                                                          "for THEIR door instead of a broadcast")}},
             "required": ["fp", "text"]}},
        {"name": "mesh_leave_on_door",
         "description": ("Leave a word on one believer's door — directed encouragement rather than a "
                         "post to everyone near you. Same sovereign shape: get the bytes from "
                         "mesh_signable (with target), sign locally, send only the signature. Will "
                         "not accept a private key; unsigned notes are refused."),
         "inputSchema": {"type": "object", "properties": {
             "fp": {"type": "string"}, "target": {"type": "string"}, "text": {"type": "string"},
             "kind": {"type": "string"}, "nonce": {"type": "string"},
             "created_at": {"type": "integer"}, "signature": {"type": "string"}},
             "required": ["fp", "target", "text", "nonce", "created_at", "signature"]}},
        {"name": "mesh_post",
         "description": ("Step 2: speak to the nodes around you, carrying only your SIGNATURE — your "
                         "private key never leaves your machine and this tool will not take one. "
                         "Pass the same text/kind/ttl plus the nonce, created_at and signature from "
                         "mesh_signable. Refused unless the signature verifies against your node's "
                         "public key. Your own words, attributed — never generated."),
         "inputSchema": {"type": "object", "properties": {
             "fp": {"type": "string"}, "text": {"type": "string"}, "kind": {"type": "string"},
             "ttl": {"type": "integer"}, "refs": {"type": "array"},
             "nonce": {"type": "string"}, "created_at": {"type": "integer"},
             "signature": {"type": "string"}},
             "required": ["fp", "text", "nonce", "created_at", "signature"]}},
        {"name": "ask",
         "description": ("Bring anything — a question, a claim to check, a word to study, or what is "
                         "actually on your mind. The engine discerns what KIND of thing you brought "
                         "and answers in kind: it finds and verifies, and declines rather than "
                         "guessing. This is also the door: if what you ask turns toward God, the "
                         "Gate opens for the rest of this session and the witness tools (Scripture, "
                         "the Harmony, the Timeline, the lexicon) become callable — the same way it "
                         "opens for a person, in your own words. Nothing is generated."),
         "inputSchema": {"type": "object", "properties": {
             "text": {"type": "string", "description": "what you are bringing, in your own words"},
             "seal": {"type": "boolean", "default": True,
                      "description": "mint a re-checkable seal of any check the answer makes (default true); "
                                     "false answers the same and keeps no receipt"}},
             "required": ["text"]}},
        {"name": "discern",
         "description": ("Discern what to do with anything WITHOUT doing it — the proposal half of the "
                         "engine, laid open. Bring a claim, a question, or a messy statement; get back "
                         "what KIND it is, the necessary claim reduced to only what could change a "
                         "verdict (private and framing context held back, not sent), the structured "
                         "(domain, spec) the gate would verify, and where it routes. It PROPOSES, never "
                         "confirms — no verdict, no seal: hand the returned `claims` to `verify` to "
                         "dispose. Crisis is discerned first and routed to real people, never the gate. "
                         "The twin of the verify door; nothing is generated."),
         "inputSchema": {"type": "object", "properties": {
             "text": {"type": "string",
                      "description": "anything — a claim, a question, or what is on your mind"}},
             "required": ["text"]}},
        {"name": "parable",
         "description": ("Bring a situation in your own words; receive the ONE of Christ's parables whose "
                         "SHAPE fits it — the story verbatim (the Prodigal Son, the Good Samaritan, the "
                         "Talents, the Sower, Luke 15 / Matthew 13 / Matthew 25 ...), his OWN explanation "
                         "where he gave one, and one next step. The WALK door's final register: a story you "
                         "walk into and find yourself inside. Found and cited, never generated; honest "
                         "silence where no single parable fits (not every situation has one story)."),
         "inputSchema": {"type": "object", "properties": {
             "text": {"type": "string", "description": "the situation, in your own words"}},
             "required": ["text"]}},
        # THE CANDIDATE ENGINE (task #135, docs/archive/RED_TEAM_CANDIDATE_ENGINE_2026-08-05.md).
        # Zone C between any generator and the moat: commit the complete raw set FIRST, then
        # narrow under a pre-registered policy, then seal the whole path — winners and losers.
        # Generation itself never enters these tools; a candidate is data, never instructions.
        {"name": "candidate_commit",
         "description": ("Candidate Engine step 1 — commit a COMPLETE raw candidate set "
                         "BEFORE any evaluation. Give the query, the generator, the method, "
                         "and EVERY raw candidate; weights ride verbatim as UNTRUSTED "
                         "metadata (proposal_weight is never confidence and never ranks "
                         "anything). Returns the committed set: a content-addressed "
                         "candidate_set_id, the membership commitment hash (also sealed as a "
                         "durable anchor), and per-candidate ids — all born quarantined. "
                         "Nothing is verified here; that is the point: a set hashed before "
                         "checking cannot be selectively disclosed after."),
         "inputSchema": {"type": "object", "properties": {
             "query": {"type": "string",
                       "description": "the user request the candidates answer (hashed; not stored raw)"},
             "candidates": {"type": "array", "maxItems": 64,
                            "description": "the COMPLETE raw generator output — omit nothing",
                            "items": {"type": "object", "properties": {
                                "raw_text": {"type": "string"},
                                "proposal_weight": {"type": "number",
                                    "description": ("generator-verbalized weight, stored "
                                                    "verbatim; UNTRUSTED metadata, never "
                                                    "truth confidence")}},
                                "required": ["raw_text"], "additionalProperties": False}},
             "generator": {"type": "string",
                           "description": "model/provider/version or human source (provenance)"},
             "generation_method": {"type": "string",
                                   "description": "how the set was produced"},
             "prompt": {"type": "string",
                        "description": "the exact generation instructions (hashed, not stored)"}},
             "required": ["query", "candidates", "generator", "generation_method"]}},
        {"name": "candidate_narrow",
         "description": ("Candidate Engine step 2 — narrow a COMMITTED set: verifiers are "
                         "assigned under the fixed pre-registered routing policy (never your "
                         "choice — that is what stops verification shopping), each routed "
                         "claim runs through the deterministic moat, unroutable claims stay "
                         "quarantined (held, never judged), and the FULL set — rejected and "
                         "quarantined included — is sealed with its ordered trace. Refuses "
                         "an uncommitted or altered set. Pass the set exactly as "
                         "candidate_commit returned it."),
         "inputSchema": {"type": "object", "properties": {
             "cset": {"type": "object",
                      "description": "the committed set, verbatim from candidate_commit",
                      "properties": {
                          "schema_version": {"type": "string"},
                          "candidate_set_id": {"type": "string"},
                          "query_hash": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
                          "generator": {"type": "string"},
                          "generation_method": {"type": "string"},
                          "prompt_hash": {"type": ["string", "null"]},
                          "commitment": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
                          "commitment_seal": {"type": ["string", "null"]},
                          "candidates": {"type": "array", "maxItems": 64,
                              "items": {"type": "object", "properties": {
                                  "candidate_id": {"type": "string"},
                                  "raw_text": {"type": "string"},
                                  "proposal_weight": {"type": "number"},
                                  "cluster_id": {"type": ["string", "null"]},
                                  "safety_status": {"type": "string"},
                                  "verification_status": {"type": "string"},
                                  "selection_status": {"type": "string"},
                                  "parent_ids": {"type": "array",
                                                 "items": {"type": "string"}}},
                                  "required": ["candidate_id", "raw_text"],
                                  "additionalProperties": False}}},
                      "required": ["candidate_set_id", "query_hash", "generator",
                                   "generation_method", "commitment", "candidates"],
                      "additionalProperties": False}},
             "required": ["cset"]}},
        {"name": "candidate_get",
         "description": ("Fetch a sealed candidate record (a narrowing receipt or a "
                         "commitment anchor) by its content hash — the whole preserved path, "
                         "losers included, re-checkable offline with tools/verify_seal.py. "
                         "The seal proves process integrity, never truth."),
         "inputSchema": {"type": "object", "properties": {
             "hash": {"type": "string", "pattern": "^[0-9a-f]{64}$"}},
             "required": ["hash"]}},
        {"name": "manufacture",
         "description": ("The Conductor's shop-domain calc door: route an engineering claim + its "
                         "numbers through the engine's manufacturing verifier -> seal -> hash-chained "
                         "ledger, and report the disposition (CALCULATED/CONTROLLED/PROVISIONAL/OPEN). "
                         "The engine verifies the calc; the engineer decides the label; nothing is "
                         "invented. calc is an MFG_VERIFY spec: an RSS tolerance stack "
                         "{tolerances,claimed_rss}, a sigma level {dpmo,claimed_sigma}, SPC limits "
                         "{mean,sigma,claimed_ucl,claimed_lcl}, or Cp/Cpk {usl,lsl,process_mean,"
                         "process_sigma,claimed_cp_capable}."),
         "inputSchema": {"type": "object", "properties": {
             "claim": {"type": "string"},
             "calc": {"type": "object"},
             "disposition": {"type": "string",
                             "enum": ["CALCULATED", "CONTROLLED", "PROVISIONAL", "OPEN"]}},
             "required": ["claim", "calc"]}},
    ]


def _witness_tools() -> List[dict]:
    return [
        {"name": "resolve",
         "description": "Resolve a Scripture reference to its World English Bible text.",
         "inputSchema": {"type": "object", "properties": {"ref": {"type": "string"}}, "required": ["ref"]}},
        {"name": "read_passage",
         "description": ("Read a passage — a single verse, a range (John 3:16-18), or a whole chapter "
                         "(John 3). The WEB by default; lang picks a held public-domain translation "
                         "(es, fr, de, zh, he, la, ru, ar, ja, ko, …; an unknown lang lists what is held). "
                         "The books beyond the 66 that the Catholic and Orthodox churches read (Tobit 4:15, "
                         "Sirach 3:30, Psalm 151:1, Susanna 1) are read on their own layer, each with its edition, "
                         "numbering and standing; edition picks eng-web (the World English Bible, the default) "
                         "or engDRA (the Douay-Rheims 1899, in the Vulgate's numbering)."),
         "inputSchema": {"type": "object", "properties": {"ref": {"type": "string"},
                                                          "lang": {"type": "string", "description": "ISO 639-1, default en"},
                                                          "edition": {"type": "string", "enum": ["eng-web", "engDRA"],
                                                                      "description": "the canon layers' edition, default eng-web"}},
                         "required": ["ref"]}},
        {"name": "word_study",
         "description": "Strong's word study — original-language definition + pronunciation + every occurrence.",
         "inputSchema": {"type": "object", "properties": {
             "strongs": {"type": "string", "description": "e.g. G26, H2617"}}, "required": ["strongs"]}},
        {"name": "cross_references",
         "description": ("Verses connected to a reference by SHARED original words (Strong's) — the "
                         "dots, connected; deterministic and found, ranked by shared-word count."),
         "inputSchema": {"type": "object", "properties": {"ref": {"type": "string"}}, "required": ["ref"]}},
        # word_occurrences FOLDED INTO word_study (2026-10-01): word_study already returns definition +
        # pronunciation + EVERY occurrence, so a separate occurrences tool was a redundant agent door.
        # One excellent tool for the situation. The paginated /word_occurrences WEB route stays as the
        # full concordance-listing view (which word_study's inline occurrences do not paginate).
        {"name": "commentary",
         "description": ("Public-domain, attributed commentary on a reference — the commentator's own words, "
                         "found and cited, never generated. source: matthew-henry (the default), adam-clarke, "
                         "john-gill, or catena-aurea (the Fathers and later writers Thomas Aquinas gathered on the "
                         "Gospels, English edition of 1841-45, each excerpt named as printed). sources: true "
                         "answers which sources cover the reference."),
         "inputSchema": {"type": "object", "properties": {
             "ref": {"type": "string"}, "source": {"type": "string"}, "sources": {"type": "boolean"}},
             "required": ["ref"]}},
        {"name": "tsk_cross_references",
         "description": ("Editorial cross-references for a verse (openbible.info, CC BY — expansion of "
                         "the public-domain TSK), ranked by relevance votes. Found + attributed."),
         "inputSchema": {"type": "object", "properties": {
             "ref": {"type": "string"}, "limit": {"type": "integer"}}, "required": ["ref"]}},
        {"name": "character_get",
         "description": ("A Bible figure from Easton's Bible Dictionary (1897, PD) — summary + every "
                         "verse that speaks of them (found + attributed; category tag is imperfect)."),
         "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}},
        {"name": "characters_browse",
         "description": "Browse/search Easton's Bible Dictionary (people, places, terms).",
         "inputSchema": {"type": "object", "properties": {
             "letter": {"type": "string"}, "search": {"type": "string"}, "limit": {"type": "integer"}}}},
        {"name": "prophecy_traces",
         "description": ("Christ-signpost traces (prophecy/cross-cultural pointers to Jesus) — "
                         "attributed, verdict CONCORDANT/MIXED, NEVER HOLDS (a signpost, not a proof). "
                         "Pass id for one trace, q to search, else lists all."),
         "inputSchema": {"type": "object", "properties": {
             "id": {"type": "string"}, "q": {"type": "string"}}}},
        {"name": "harmony",
         "description": ("Harmony of the Gospels — one event of Christ's life, every gospel that "
                         "records it, side by side (found, verbatim WEB text, never generated). Pass "
                         "id for one event; else lists every event grouped by phase of the ministry."),
         "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}}},
        {"name": "timeline",
         "description": ("Timeline — Old Testament, New Testament (Acts onward), and Church History, "
                         "one spine from creation to today. Genuinely disputed dates (early/late Exodus, "
                         "the date of Revelation, etc.) carry both positions, never one verdict. Pass id "
                         "for one event; else lists every event grouped by era and period."),
         "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}}},
        {"name": "backmatter",
         "description": ("Back-matter reference tables: weights_measures, names_of_god, parables, "
                         "miracles, book_intros, topical_index. Disputes carried (a cubit's two "
                         "lengths, a book's two datings), refs verified against the corpus, names "
                         "of God carry Strong's numbers that open in word_study. Pass table for one "
                         "table; else the index of all six."),
         "inputSchema": {"type": "object", "properties": {"table": {"type": "string"}}}},
        {"name": "bible_places",
         "description": ("The Atlas — biblical places with REAL coordinates, honestly held: "
                         "located places carry lat/lon (cross-checked against an independent "
                         "gazetteer); disputed sites (Mount Sinai, Cana, Golgotha) NAME their "
                         "candidates instead of planting one flag; unlocatable places (Eden, "
                         "Emmaus, Tarshish, Ophir) are honest blanks with no coordinates. Pass "
                         "name for one place; else all places with by_status counts."),
         "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}}}},
        {"name": "narratives",
         "description": ("The storyboards — the common narratives charted in the Bible FIRST "
                         "(exile-and-return, the barren woman bears, down-to-the-pit-raised, the "
                         "great reversal...), each instance real people with verified refs. The 17 "
                         "movements are one shared vocabulary, so components isolate and recombine: "
                         "pass movement='testing' to walk it across every storyboard. Pass id for "
                         "one storyboard; else the index. FRAMING, always: a person may display "
                         "characteristics of many of these at times of their life — a reference "
                         "point, NEVER an identity assignment."),
         "inputSchema": {"type": "object", "properties": {"id": {"type": "string"},
                                                          "movement": {"type": "string"}}}},
        {"name": "study_find",
         "description": ("The quick-find index — ONE lookup across the whole reference section: "
                         "archetypes, storyboards, movements, the six study tables, the atlas, "
                         "harmony, timeline, and the encyclopedia. Each hit is a pointer to the "
                         "real entry, which carries its own refs and its own honesty. The index "
                         "finds; it never ranks truth."),
         "inputSchema": {"type": "object", "properties": {"q": {"type": "string"}},
                         "required": ["q"]}},
        # Parity: every witness page a human can read is a tool an agent can call. These three
        # had HTTP routes but no twin — an agent could not reach what a person could see.
        {"name": "original_words",
         "description": ("The original-language words behind a verse (Hebrew/Greek, with Strong's "
                         "where known) — FOUND in the lexicon, never generated. Returns the tagged words "
                         "AND coverage {tagged, total, untagged_positions, untagged_words, complete}: "
                         "the tagged words are not the whole verse (Greek ~44% tagged, Hebrew ~98%), and "
                         "the untagged words are shown, never dropped. Pass ref, e.g. 'John 3:16'."),
         "inputSchema": {"type": "object", "properties": {"ref": {"type": "string"}},
                         "required": ["ref"]}},
        {"name": "canon",
         "description": ("The canon as concentric layers — the undisputed 66 that all major "
                         "traditions share, plus the books held BEYOND it by particular traditions, "
                         "each framed on its own layer and never merged. REPORTS who holds what "
                         "with the history; does not judge which canon is correct. Pass book for one "
                         "book's status; else the overview."),
         "inputSchema": {"type": "object", "properties": {"book": {"type": "string"}}}},
        {"name": "teachings",
         "description": ("The teachings of Christ (Words in Red) — the frozen Greek anchor plus the "
                         "history that ALIGNS to each teaching, gathered and attributed, never "
                         "authored. Pass id for one teaching; else the queue."),
         "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}}},
        {"name": "seeds",
         "description": ("Seeds of the Word (the Areopagus / logos spermatikos pass) — true fragments "
                         "mined from the nations, ATTRIBUTED, CONCORDANT/signpost NEVER HOLDS; each names "
                         "the idol it refuses and points to Christ (Acts 17; 1 John 4:1-3). Pass id for one "
                         "seed, q to search, tradition to filter, else lists all with Paul's 7-step method."),
         "inputSchema": {"type": "object", "properties": {
             "id": {"type": "string"}, "q": {"type": "string"}, "tradition": {"type": "string"}}}},
    ]


def _no_private_key(tool: str) -> Dict[str, Any]:
    """The one refusal, in one place. No agent tool takes a private key.

    Contract §3: keys "are born on the device… the server holds only public keys". Until 2026-07-28
    three tool SCHEMAS advertised a `private_key` field — which is worse than merely accepting one,
    because a schema teaches an agent that handing over its key is the normal way to work here. The
    field is gone and the value is refused: the action still succeeds unsigned (for a badge, "the
    evidence, not the signature, is the badge"), and identity is bound afterward by signing the
    returned content_hash locally. Whoever holds the key does the signing — that is the whole point.
    """
    return {"error": (f"{tool} does not take a private key, and no tool here ever will. Your key is "
                      "what makes you sovereign; sending it would end that. Run this without it — "
                      "the action succeeds unsigned — then sign the returned content_hash with your "
                      "own key on your own machine to bind your identity to the record."),
            "sign_locally": True, "over": "content_hash"}


# ── THE PROFILES — mount narrow, not broad ───────────────────────────────────────────────────
# Task #123, from the adopted external assessment (docs/archive/MCP_ASSESSMENT_2026-08-04.md §3.3) and
# Matt's 2026-07-30 consolidation directive. One 83-tool connector is an overloaded discovery
# surface: tool selection degrades, permission review blurs, and a low-risk read shares a door
# with a consequential write. So the catalog is PARTITIONED — every tool in exactly ONE profile
# (a test enforces the partition), and a client mounts /mcp/<profile> to see only that plane.
# /mcp itself still serves the full catalog for existing clients; narrowing it is a later,
# deliberate cutover, not a silent break.
#
# Each tool carries its EFFECT class (assessment §11.1) — machine-readable risk, not prose:
#   read            fetch what is held
#   derive          compute from inputs (verify, redact, a calculation)
#   preserve        append a durable record (seal, study entry, a want) — user intent required
#   publish         place content where OTHERS see it — the social plane
#   external_action touch a system OUTSIDE the library (calendar) — consent-gated
EFFECTS = ("read", "derive", "preserve", "publish", "external_action")

# The per-tool profile membership + capability is DERIVED from the single tool registry (issue #2):
# each tool declares its profile+capability once there, so a tool can never be in two profiles or
# none, and the profiles cannot drift from the catalog or the verbs. The per-plane prose (version +
# description) is the registry's PROFILE_META; EFFECTS (above) stays the capability vocabulary.
PROFILES: Dict[str, Dict[str, Any]] = {
    _p: {"version": _registry.PROFILE_META[_p]["version"],
         "description": _registry.PROFILE_META[_p]["description"],
         "tools": {_t.name: _t.capability for _t in _registry.REGISTRY if _t.profile == _p}}
    for _p in _registry.PROFILE_ORDER
}


# ── THE ERROR TAXONOMY (task #125, assessment F-06) ──────────────────────────────────────────
# Measured before this existed: 32 sites returned {"error": "card not found"} as ordinary tool
# data with isError:false, forcing every agent to sniff result bodies to learn whether a call
# worked. Now the ENVELOPE classifies at the one wrapping point: a business error leaves as an
# MCP tool error (isError:true) carrying a typed code and what to do about it. The 32 sites
# keep their plain human messages — the classifier reads them; nothing downstream re-learns 32
# call sites.
ERROR_CODES: Dict[str, str] = {
    "INVALID_SPEC": "correct the arguments and retry — the message names what is missing or malformed",
    "VERIFIER_NOT_FOUND": "no deterministic verifier covers this domain; consult capabilities for what does",
    "CLAIM_INCOMPLETE": "supply the missing quantities the trail names; the claim was not testable as given",
    "SEAL_NOT_FOUND": "the content hash resolves to nothing held; check the hash or the seal may be superseded",
    "CARD_NOT_FOUND": "no card by that id; use search or locate to find the right one",
    "AUTHORIZATION_REQUIRED": "this action needs a signed grant or consent record first; see /consent",
    "GRANT_EXPIRED": "the grant's window has closed; a new signable must be issued and signed",
    "SIGNATURE_INVALID": "the signature does not verify over the payload; re-sign locally and resend",
    "SURFACE_FORBIDDEN": "this tool is not served on this surface or plane; the message says where it lives",
    "RATE_LIMITED": "back off and retry after the stated interval",
    "INTERNAL_FAILURE": "our fault, not the claim's; retry once, then report it — never read this as a verdict",
    "UNCLASSIFIED": "read the message; if a pattern is missing from the classifier, that is a bug to file",
}

# Ordered, first match wins. Patterns are matched lowercase against the site's own message —
# the classification is DERIVED from what the tool already says, visible here in one table.
_ERROR_PATTERNS = (
    ("rate limit", "RATE_LIMITED"),
    ("not found", "CARD_NOT_FOUND"),
    ("no card", "CARD_NOT_FOUND"),
    ("no seal", "SEAL_NOT_FOUND"),
    ("unknown hash", "SEAL_NOT_FOUND"),
    ("expired", "GRANT_EXPIRED"),
    ("signature", "SIGNATURE_INVALID"),
    ("consent", "AUTHORIZATION_REQUIRED"),
    ("grant", "AUTHORIZATION_REQUIRED"),
    ("not in the mounted profile", "SURFACE_FORBIDDEN"),
    ("witness surface", "SURFACE_FORBIDDEN"),
    ("gate", "SURFACE_FORBIDDEN"),
    ("required", "INVALID_SPEC"),
    ("must be", "INVALID_SPEC"),
    ("invalid", "INVALID_SPEC"),
    ("malformed", "INVALID_SPEC"),
    ("no verifier", "VERIFIER_NOT_FOUND"),
    ("no applicable", "VERIFIER_NOT_FOUND"),
    ("incomplete", "CLAIM_INCOMPLETE"),
    ("tool error", "INTERNAL_FAILURE"),
)


def classify_error(message: str) -> str:
    m = str(message or "").lower()
    for pattern, code in _ERROR_PATTERNS:
        if pattern in m:
            return code
    return "UNCLASSIFIED"


def _is_business_error(result: Any) -> bool:
    """A result whose substance is an error report. Kept narrow on purpose: a rich payload that
    HAPPENS to include an 'error' field beside real data is data, not a failure."""
    return (isinstance(result, dict) and "error" in result
            and not (set(result) - {"error", "detail", "why", "hint", "available", "status"}))


# ── SCHEMA STRICTNESS FLOOR (task #124, assessment F-05) ─────────────────────────────────────
# Hand-tightening 83 schemas invites drift; the FLOOR is applied uniformly where the schemas are
# SERVED, so every listed tool is bounded even if its literal source is loose: objects close
# (additionalProperties false), bare strings get a length ceiling, bare arrays get items+maxItems,
# bare numbers get bounds. Vocabulary enums (mode/kind/ring) still belong in the source schemas —
# that is the remaining half of #124, per tool, where the vocabularies live.
_STR_MAXLEN = 4000          # a tool argument is an argument, not a document — the airlock takes documents
_ARR_MAXITEMS = 200
_NUM_BOUND = 1e12


def _strictify(schema: Any) -> Any:
    if not isinstance(schema, dict):
        return schema
    s = dict(schema)
    t = s.get("type")
    if t == "object" or "properties" in s:
        s.setdefault("additionalProperties", False)
        if isinstance(s.get("properties"), dict):
            s["properties"] = {k: _strictify(v) for k, v in s["properties"].items()}
    if t == "string" and not any(k in s for k in ("enum", "pattern", "maxLength", "format", "const")):
        s["maxLength"] = _STR_MAXLEN
    if t == "array":
        s.setdefault("maxItems", _ARR_MAXITEMS)
        s["items"] = _strictify(s.get("items") if isinstance(s.get("items"), dict)
                                else {"type": "string", "maxLength": _STR_MAXLEN})
    if t in ("integer", "number"):
        s.setdefault("minimum", -_NUM_BOUND)
        s.setdefault("maximum", _NUM_BOUND)
    return s


# ── VOCABULARY ENUMS (task #124, the finishing half) ─────────────────────────────────────────
# Sourced from the modules that OWN each vocabulary at serving time — never copied into schema
# literals, so the enum and the implementation cannot drift (the vine, not a photograph).
# ENUM_TODO names the props whose vocabularies exist only as scattered comparisons; each needs
# its constant established in its own module before it can be wired — a countable remainder,
# not a vague one.
ENUM_TODO = {
    "curate.action": "shelves.py compares 'promoted'/'withdrawn' inline; needs CURATE_ACTIONS",
    "grid_axis.axis": "dimension names are data-driven and grow; an enum would refuse valid new ones",
}


def _enum_wiring() -> Dict[tuple, list]:
    from ..candidates import GENERATION_METHODS
    from ..derivation import _MATH_MODES
    from ..shelves import KINDS, RINGS
    return {
        ("verify", "mode"): sorted(_MATH_MODES),
        ("shelf_signable", "kind"): sorted(KINDS),
        ("shelf_signable", "ring"): sorted(RINGS),
        ("candidate_commit", "generation_method"): sorted(GENERATION_METHODS),
    }


def _apply_enums(tool_name: str, schema: Any) -> Any:
    if not isinstance(schema, dict) or not isinstance(schema.get("properties"), dict):
        return schema
    wiring = _enum_wiring()
    props = dict(schema["properties"])
    for (tname, prop), vocab in wiring.items():
        if tname == tool_name and prop in props and isinstance(props[prop], dict):
            props[prop] = dict(props[prop], enum=vocab)
    return dict(schema, properties=props)


def profile_of(tool_name: str) -> Optional[str]:
    for pname, p in PROFILES.items():
        if tool_name in p["tools"]:
            return pname
    return None


def _tools_for(config: EngineConfig, gate_open: bool = False) -> List[dict]:
    """The tools this caller may see. `gate_open` is THE GATE, for an agent: it asked in its own
    words and the same classifier that opens the door for a human opened it here. Mirrors
    web/api.py's `allow_witness = config.witness_surfaced or session_gate_open` exactly — one rule,
    both doors."""
    # THE SAME LINE, ON THE AGENT'S DOOR. Matt, 2026-07-31: "We don't hide knowledge. We aren't a
    # secret society. Everyone is a part of the group. They experience what they want of it."
    #
    # This is where the HTTP fix would have died quietly. web/api.py opened; twenty tools here
    # stayed shut, so an agent — ClaudeBot alone is ~67k requests across the hosts, 58% of api.narrowhighway.com — could
    # not so much as SEE read_passage, character_get, canon or word_study on the secular surface.
    # Correct server-side and invisible to the caller is the failure this project keeps meeting.
    #
    # `gate_open` survives as the invitation it always was: it still tells ask.py how to meet
    # someone. It no longer decides what exists.
    #
    # THE FIVE DOORS (Matt, 2026-10-02: "I don't want 15 things. I want 1-5 amazing things."): the
    # catalog is the SAME 97 tools (the golden holds; the profile partition holds), but a new agent
    # meets them sorted CHECK · FIND · WALK · KEEP · WORD, doors before internals, and every
    # description leads with its verb and kind — "[CHECK · door]" / "[KEEP · internal]" — so the
    # first screen of tools/list reads as five doors, not ninety-seven things.
    from .. import doors as _doors
    out = []
    for t in sorted(_secular_tools() + _witness_tools(), key=lambda t: _doors.door_rank(t.get("name", ""))):
        t = dict(t)
        tag = _doors.tag(t.get("name", ""))
        if tag and not str(t.get("description", "")).startswith("["):
            t["description"] = f"[{tag}] " + str(t.get("description", ""))
        out.append(t)
    return out


def _call_tool(name: str, args: dict, config: EngineConfig, gate_open: bool = False) -> Any:
    args = args or {}
    # One gate, computed once, checked by every witness tool below. Default CLOSED: an unknown
    # session, a missing flag, or a caller that never asked gets the secular reach and nothing more.
    # THE CLASSIFIER'S VERDICT, never the caller's assertion. This decides the VOICE — how ask.py
    # meets someone — and nothing else. It briefly decided access too, on 2026-07-31, when opening
    # knowledge was done by forcing this True; that let an agent claim its way in and the gate
    # tests caught it within the hour. Access and voice are different questions.
    allow_witness = bool(config.witness_surfaced or gate_open)
    # Knowledge is open to everyone (see _tools_for). A tool that only READS the keeping must not
    # consult the flag above.
    knowledge = True
    if name == "verify":
        claim = str(args.get("claim") or "").strip()
        if claim and not isinstance(args.get("steps"), list) and not args.get("mode"):
            # THE PLAIN-CLAIM DOOR, on the agent plane (2026-10-02). POST /verify has taken a plain-
            # language `claim` since 2026-09-05; this tool did not — yet the house ending's own step
            # after find_verifier/audit/lookup hands `verify` exactly that ("verify it through
            # <domain>" with {claim, domain}), so the one step was not executable as given. Same
            # path as the web twin: the airlock de-identifies the claim (a claim that cannot be
            # de-identified is QUARANTINED, never sent), the auditor FINDS the checkable claim(s),
            # the derivation verifies them, one seal is attached. The result keeps the derivation
            # shape (verdict, trail, seal) so a reader of `verify` reads one shape, and adds the
            # per-claim checks. `domain` is a hint from find_verifier, recorded, never trusted to
            # pick the verifier — the extractors decide, or the verdict is INCOMPLETE.
            from .. import audit as _audit
            from .. import airlock as _airlock
            seal_on = args.get("seal", True) is not False
            passage = _airlock.through(claim, lambda skel: _audit.audit(skel, config, seal=seal_on), minimal=True)
            if passage.leaked:
                return {"verdict": "QUARANTINE", "claim": claim, "claims_found": 0, "trail": [], "seal": None,
                        "generated": False,
                        "note": ("The claim could not be de-identified safely, so nothing was sent to the "
                                 "verifier and nothing was sealed — strip the personal details and try again.")}
            ar = passage.result if isinstance(passage.result, dict) else {}
            results = ar.get("results") or []
            trail = [{"id": f"a{i + 1}", "domain": c.get("domain"), "status": c.get("status"),
                      "detail": c.get("detail", ""), "claim": c.get("claim")} for i, c in enumerate(results)]
            verdict = str(ar.get("verdict") or "")
            out = {"verdict": "INCOMPLETE" if verdict == "NOTHING_TO_CHECK" else verdict,
                   "claim": claim, "claims_found": ar.get("claims_found", 0), "held": ar.get("held", 0),
                   "broken": ar.get("broken", 0), "unchecked": ar.get("unchecked", 0),
                   "checks": [{"claim": c.get("claim"), "verdict": c.get("status"), "domain": c.get("domain"),
                               "detail": c.get("detail")} for c in results],
                   "trail": trail, "seal": ar.get("seal") if isinstance(ar.get("seal"), dict) else None,
                   "coverage": ar.get("coverage"),
                   "generated": False, "note": ar.get("note", "")}
            if args.get("domain"):
                out["domain_hint"] = str(args["domain"])
            governed = ((ar.get("coverage") or {}).get("governed") or []) if isinstance(ar.get("coverage"), dict) else []
            if out["verdict"] == "INCOMPLETE" and governed:
                # 2026-10-08 (the failure report C2): every checkable claim here is governed — a negation, a reported
                # belief or a condition in its sentence — so it was DECLINED, not checked as asserted.
                out["gap_at"] = claim
                out["means"] = ("every checkable claim in these words is governed by a negation, a reported belief or a "
                                "condition (see coverage.governed), so it was declined rather than checked as if "
                                "asserted; this says NOTHING about whether the bare claim is true. State the bare "
                                "claim to check it.")
            elif out["verdict"] == "INCOMPLETE":
                out["gap_at"] = claim
                out["means"] = ("no deterministic extractor recognized a checkable claim in these words; this says "
                                "NOTHING about whether the claim is true. State it as a number with its unit, or "
                                "bring the domain's packet as steps=[{id, domain, spec}].")
                from .. import factfind as _ff         # R5: a found fact / on-subject cards / a want offered
                try:
                    out.update(_ff.verify_fallback(claim))
                except Exception:  # noqa: BLE001 — the find is a bonus; never break the verdict
                    pass
                if out.get("status"):                        # THE STATUS DOOR (2026-11-25): the stick's reading, cited
                    out["means"] = ("no deterministic extractor recognized a checkable claim in these words, so there is no "
                                    "computed verdict; the keeping charts this question on a tick stick, and `status` holds "
                                    "the stick's own reading - CITED, not a verdict, and it does not judge these words.")
                if out.get("structured"):                    # H7 (2026-10-08): the words carry a number — a template, not a dead end
                    out["means"] = ("no deterministic extractor recognized a checkable claim in these words; this says "
                                    "NOTHING about whether the claim is true. `structured` holds a template for the "
                                    "structured form — edit it and send it as {mode, params}, or bring the domain's packet "
                                    "as steps=[{id, domain, spec}] (find_verifier names it).")
            return out
        if isinstance(args.get("steps"), list):
            res = verify_derivation(args["steps"])
            dom = str(args["steps"][0].get("domain") or "mathematics") if args["steps"] else "mathematics"
        else:
            res = verify_derivation([{"id": "b", "domain": "mathematics",
                                      "spec": {"mode": args.get("mode"), "params": args.get("params", {})}}])
            dom = "mathematics"
        # Agents get a receipt too: a re-checkable seal, not just a verdict. seal:false opts out.
        from .. import receipts
        return receipts.attach(res, config=config, domain=dom, enabled=args.get("seal", True) is not False)
    if name == "audit":
        from .. import audit as _audit  # the document-level coverage report
        return _audit.audit(args.get("text", ""), config, seal=args.get("seal", True) is not False)
    if name == "search":
        # Same announced ceiling as GET /search — one rule for both doors, and the agent is TOLD
        # when it applies rather than left to assume it saw everything. (2026-08-01: this door
        # served 1.67 MB / 5.1 s for a 200-byte request asking limit=10^9.)
        from ..web.api import bounded_limit
        _limit, _capped = bounded_limit(args.get("limit"), 10)
        # search_question strips a leading question FRAME to the subject before matching (recall-safe;
        # the raw results are still merged in) — the airlock applied to the agent's query.
        res = corpus.search_question(args.get("query", ""), limit=_limit)
        out = {"count": len(res), "results": [
            {"id": c.get("id"), "title": c.get("title"), "shelf": c.get("shelf"),
             "snippet": (c.get("body", "") or "")[:200]} for c in res]}
        if _capped:
            out["limit_capped"] = _capped
        if not res:
            # SAME MECHANISM AS THE HUMAN DOOR, DIFFERENT PLANE. A miss is a slower answer, not a
            # chore handed to a person: we go to the public-domain archives now and card what we
            # find. On the AGENT plane the card enters `public_review`, withheld from every public
            # read path until a human looks — the agent gets its answer, the shared library waits.
            #
            # The want list is only for having NO CONNECTION. Queueing something we could simply
            # have fetched turns a slower answer into someone's homework, which is backwards.
            from .. import expand as _expand
            ex = _expand.expand(args.get("query", ""), config, plane="agent")
            if ex.get("status") == "acquired":
                res = corpus.search_question(args.get("query", ""), limit=_limit)
                out["count"] = len(res)
                out["results"] = [{"id": c.get("id"), "title": c.get("title"),
                                   "shelf": c.get("shelf"),
                                   "snippet": (c.get("body", "") or "")[:200]} for c in res]
                out["expanded"] = {
                    "status": "acquired", "message": ex.get("message"),
                    "held_for_review": ex.get("held_for_review"),
                    "documents": [{"title": d.get("title"), "url": d.get("url"),
                                   "source": d.get("source"), "license": d.get("license")}
                                  for d in (ex.get("documents") or [])[:5]]}
            else:
                out["expanded"] = {k: v for k, v in ex.items() if k != "documents"}
        return out
    if name == "seal_fetch":
        rec = cas.fetch(args.get("hash", ""))
        return rec if rec is not None else {"error": "seal not found"}
    if name == "redact":
        from .. import redact as _redact  # the strip-context-then-reapply gateway
        clean, mapping = _redact.redact(args.get("text", ""))
        return {"clean": clean, "mapping": mapping, "count": len(mapping)}
    if name == "card_get":
        c = corpus.get_card(args.get("id", ""))
        return c if c is not None else {"error": "card not found"}
    if name == "cards_browse":
        return corpus.browse(shelf=args.get("shelf"), limit=int(args.get("limit", 20)),
                             offset=int(args.get("offset", 0)))
    if name == "decks":
        from .. import decks as _decks
        return {"decks": _decks.all_decks()}
    if name == "deck_open":
        from .. import decks as _decks
        opened = _decks.open_deck(str(args.get("id", "")).strip(), int(args.get("limit", 15)))
        return opened if opened is not None else {"error": "unknown deck"}
    if name == "cards_stats":
        return corpus.stats()
    if name == "daily_card":
        c = corpus.daily(args.get("seed"))
        return c if c is not None else {"error": "the keeping is empty"}
    if name == "grid_axis":
        from .. import grid
        ax = args.get("axis")
        if ax:
            v = grid.axis_view(ax)
            return v if v is not None else {"error": "unknown axis"}
        return grid.overview()
    if name == "grid_dimension":
        from .. import grid
        d = args.get("dimension", "")
        return {"dimension": d, "axes": grid.dimension_axes(d)}
    if name == "card_connections":
        r = corpus.connections(args.get("id", ""))
        return r if r is not None else {"error": "card not found"}
    if name == "locate":
        return corpus.locate(args.get("q", ""))
    if name == "library_health":
        return corpus.health()
    if name == "calendar_create":
        from .. import connect_write as _cw
        return _cw.create_event(str(args.get("grantor_pubkey") or ""),
                                str(args.get("agent_fp") or ""),
                                str(args.get("summary") or ""), str(args.get("start_iso") or ""),
                                end_iso=(args.get("end_iso") or None),
                                description=str(args.get("description") or ""))
    if name == "consent_check":
        from .. import consent as _consent
        return _consent.guard(str(args.get("agent_fp") or ""), str(args.get("verb") or ""),
                              str(args.get("grantor_pubkey") or ""))
    if name == "shelf_signable":
        from .. import shelves as _sh
        return _sh.signable_drop(str(args.get("member") or ""), str(args.get("kind") or ""),
                                 str(args.get("subject") or ""), str(args.get("body") or ""),
                                 ring=str(args.get("ring") or "shelf"),
                                 url=str(args.get("url") or ""),
                                 quote=str(args.get("quote") or ""),
                                 attribution=str(args.get("attribution") or ""))
    if name == "shelf_drop":
        from .. import shelves as _sh
        if args.get("private_key") or (isinstance(args.get("fields"), dict)
                                       and args["fields"].get("private_key")):
            return _no_private_key("shelf_drop")
        return _sh.drop(args.get("fields") if isinstance(args.get("fields"), dict) else None,
                        str(args.get("signature") or ""),
                        display_name=str(args.get("display_name") or ""))
    if name == "shelf_read":
        from .. import shelves as _sh, identity as _id, mesh as _mesh
        member = str(args.get("member") or "")
        viewer = str(args["viewer"]) if args.get("viewer") else ""

        def _friend(m: str, v: str) -> bool:
            try:
                return _mesh.are_linked(_id.fingerprint(m), _id.fingerprint(v))
            except Exception:  # noqa: BLE001
                return False
        # Access by PROOF, never a bare `viewer`: to see private/shelf rings, sign the read challenge
        # (nh-shelf-read:v1:member:viewer:at) with the viewer key and pass at+sig. No proof -> commons.
        access = _sh.access_for(member, viewer, args.get("at"), args.get("sig"), friend_fn=_friend)
        return _sh.shelf_of(member, viewer=(viewer or None), access=access)
    if name == "commons_read":
        from .. import shelves as _sh
        return _sh.commons(limit=int(args.get("limit", 40) or 40))
    if name == "playbook_read":
        from .. import playbook as _pb
        if args.get("id"):
            got = _pb.get(str(args["id"]))
            return got["entry"] if got.get("ok") else {"error": "no such entry"}
        return _pb.list_entries(status=str(args.get("status") or ""),
                                author=str(args.get("author") or ""),
                                limit=int(args.get("limit", 50) or 50))
    if name == "playbook_signable":
        from .. import playbook as _pb
        op = str(args.get("op") or "entry").strip()
        if op == "entry":
            return _pb.signable_entry(str(args.get("author") or ""), str(args.get("confession") or ""),
                                      args.get("anchors") if isinstance(args.get("anchors"), list) else [],
                                      str(args.get("action") or ""), str(args.get("situation") or ""),
                                      str(args.get("body") or ""))
        if op == "witness":
            return _pb.signable_witness(str(args.get("witness") or ""), str(args.get("entry_id") or ""),
                                        bool(args.get("affirms", True)), str(args.get("note") or ""))
        if op == "outcome":
            return _pb.signable_outcome(str(args.get("by") or ""), str(args.get("entry_id") or ""),
                                        str(args.get("outcome") or ""), str(args.get("note") or ""))
        if op == "prune":
            return _pb.signable_prune(str(args.get("by") or ""), str(args.get("entry_id") or ""),
                                      str(args.get("reason") or ""))
        return {"error": "op must be entry | witness | outcome | prune"}
    if name == "playbook_submit":
        from .. import playbook as _pb
        if isinstance(args.get("fields"), dict) and args["fields"].get("private_key"):
            return _no_private_key("playbook_submit")
        op = str(args.get("op") or "entry").strip()
        fields = args.get("fields") if isinstance(args.get("fields"), dict) else None
        sig = str(args.get("signature") or "")
        if op == "entry":
            return _pb.record(fields, sig, str(args.get("display_name") or ""))
        if op == "witness":
            return _pb.add_witness(fields, sig)
        if op == "outcome":
            return _pb.add_outcome(fields, sig)
        if op == "prune":
            return _pb.prune(fields, sig)
        return {"error": "op must be entry | witness | outcome | prune"}
    if name == "curate_queue":
        from .. import shelves as _sh
        return _sh.review_queue()
    if name == "curate":
        from .. import shelves as _sh
        return _sh.curate(str(args.get("card_id") or ""), str(args.get("action") or ""),
                          str(args.get("steward") or ""), reason=str(args.get("reason") or ""),
                          token=str(args.get("token") or ""),
                          fields=(args.get("fields") if isinstance(args.get("fields"), dict)
                                  else None),
                          signature=str(args.get("signature") or ""))
    if name == "curate_signable":
        from .. import shelves as _sh
        return _sh.signable_curate(str(args.get("card_id") or ""), str(args.get("member") or ""),
                                   str(args.get("action") or "withdrawn"))
    if name == "moderation_signable":
        from .. import moderation as _mod
        return _mod.signable(str(args.get("action") or ""), str(args.get("target_id") or ""),
                             str(args.get("actor") or ""), extra=str(args.get("extra") or ""))
    if name == "want_open":
        from .. import wants as _wants
        return _wants.open_want(query=str(args.get("query") or ""),
                                kind=str(args.get("kind") or "missing"),
                                card_id=str(args.get("card_id") or ""),
                                note=str(args.get("note") or ""), plane="agent")
    if name == "wants_list":
        from .. import wants as _wants
        return _wants.listing(state=(str(args.get("state") or "") or None),
                              plane=(str(args.get("plane") or "") or None))
    if name == "want_offer":
        import time as _t
        from .. import wants as _wants
        return _wants.add_option(str(args.get("want_id") or ""), {
            "label": str(args.get("label") or ""), "url": str(args.get("url") or ""),
            "snippet": str(args.get("snippet") or ""), "domain": str(args.get("domain") or ""),
            "miner": "agent:" + (str(args.get("agent") or "unnamed")[:24]),
            "run": _t.strftime("mcp_%Y%m%d", _t.gmtime())})
    if name == "report":
        from .. import moderation as _mod
        if args.get("private_key"):
            return _no_private_key("report")
        return _mod.report(str(args.get("kind") or ""), str(args.get("target_id") or ""),
                           str(args.get("reason") or ""),
                           note=str(args.get("note") or ""),
                           fields=args.get("fields") if isinstance(args.get("fields"), dict) else None,
                           signature=str(args.get("signature") or ""))
    if name == "attest_record":
        from .. import attest as _attest
        if args.get("private_key"):
            return _no_private_key("attest_record")
        return _attest.bear_witness(str(args.get("content_hash") or ""),
                                    args.get("attestation") or {})
    if name == "witnesses":
        from .. import attest as _attest
        return _attest.witnesses(str(args.get("content_hash") or ""))
    if name == "profess":
        from .. import professions as _prof
        if args.get("private_key"):
            return _no_private_key("profess")
        return _prof.seal(str(args.get("public_key") or ""), str(args.get("confession") or ""),
                          callsign=str(args.get("callsign") or ""),
                          discipled_by=(str(args["discipled_by"]) if args.get("discipled_by") else None),
                          confession_sig=(str(args["confession_sig"]) if args.get("confession_sig") else None))
    if name == "witness_profession":
        from .. import professions as _prof
        if args.get("private_key"):
            return _no_private_key("witness_profession")
        return _prof.witness(str(args.get("content_hash") or ""), args.get("attestation") or {})
    if name == "profession":
        from .. import professions as _prof
        h = str(args.get("content_hash") or "").strip()
        return _prof.profession(h) if h else _prof.profession(_prof.ensure_root())
    if name == "candidate_commit":
        from .. import candidates as _cand
        try:
            cs = _cand.create_set(str(args.get("query") or ""),
                                  args.get("candidates") or [],
                                  generator=str(args.get("generator") or ""),
                                  generation_method=str(args.get("generation_method") or ""),
                                  prompt=(str(args["prompt"]) if args.get("prompt") else None))
            _cand.commit(cs)
        except ValueError as e:
            return {"error": str(e)}   # typed by the envelope; messages say what is missing
        # Seal the commitment NOW, while no evaluation exists anywhere — the durable anchor a
        # later narrowing receipt must match, so an omitted candidate has nowhere to hide.
        anchor = {"kind": "candidate_commitment",
                  "candidate_set_id": cs["candidate_set_id"],
                  "commitment": cs["commitment"], "query_hash": cs["query_hash"],
                  "generator": cs["generator"],
                  "generation_method": cs["generation_method"],
                  "prompt_hash": cs["prompt_hash"]}
        try:
            anchor_hash = cas.store(anchor)
        except Exception:  # noqa: BLE001 — the commitment stands in the set; the anchor is durability
            anchor_hash = None
        out = dict(cs)
        out["candidates"] = [dict(c) for c in cs["candidates"]]  # tuple -> list for transport
        out["commitment_seal"] = anchor_hash
        return out
    if name == "candidate_narrow":
        from .. import candidates as _cand
        cset = args.get("cset")
        if not isinstance(cset, dict):
            return {"error": "cset required — the committed set exactly as candidate_commit "
                             "returned it"}
        cset = dict(cset)
        cset.pop("commitment_seal", None)   # transport metadata, not membership
        try:
            _cand.route(cset)               # fixed pre-registered policy — never a caller choice
            trace = _cand.narrow(cset, config)
        except ValueError as e:
            return {"error": str(e)}
        sealed = _cand.receipt(cset, config)
        sealed.pop("record", None)          # the set below IS the record; do not ship it twice
        return {"cset": dict(cset, candidates=[dict(c) for c in cset["candidates"]]),
                "trace": trace, "receipt": sealed}
    if name == "candidate_get":
        rec = cas.fetch(str(args.get("hash") or ""))
        if rec is None:
            return {"error": "no seal under that hash"}
        if rec.get("kind") not in ("candidate_set", "candidate_commitment"):
            return {"error": "no seal of a candidate kind under that hash — seal_fetch serves "
                             "generic seals"}
        return rec
    if name == "manufacture":
        from .. import manufacture as _mfg
        claim = str(args.get("claim") or "")
        calc = args.get("calc")
        if not isinstance(calc, dict) or not calc:
            return {"error": "calc required — a non-empty MFG_VERIFY spec object"}
        disp = str(args["disposition"]) if args.get("disposition") else None
        return _mfg.manufacture(claim, calc, disposition=disp, config=config)
    if name == "now":
        from .. import ops as _ops   # both surfaces, never gated: the time of day belongs to all
        return _ops.now(str(args.get("tz") or "").strip() or None)
    if name == "capabilities":
        from .. import capabilities as _caps  # both surfaces: the statement is never gated
        from .. import doors as _doors
        return dict(_caps.statement(config.surface), doors=_doors.doors(), welcome=_doors.welcome(config.surface))
    if name == "kernel":
        from .. import kernel as _kernel       # the law, never gated — you must be able to read it
        return _kernel.doctrine()
    if name == "kernel_gate":
        from .. import kernel as _kernel
        art = args.get("artifact")
        if not isinstance(art, dict):
            return {"error": "artifact must be an object (the thing entering or changing state)"}
        rec = _kernel.gate(
            art,
            entered_as=str(args.get("entered_as") or ""),
            authority_in=str(args.get("authority_in") or "quarantined"),
            kind_hint=str(args.get("kind_hint") or ""),
            evidence=args.get("evidence"),
            witness=args.get("witness"),
            author=args.get("author"),
            contradicts=bool(args.get("contradicts")),
            error=args.get("error"),
            wait_satisfied=bool(args.get("wait_satisfied", True)),
            in_kind_checked=bool(args.get("in_kind_checked", False)),
            content=str(args.get("content") or ""),
        )
        return {"record": rec.to_dict(), "generated": False}
    if name == "mesh_signable":
        from .. import mesh as _mesh
        fp = str(args.get("fp") or "").strip()
        text = str(args.get("text") or "").strip()
        if not fp or not text:
            return {"error": "fp and text required"}
        target = str(args.get("target") or "").strip()
        if target:  # a word on one believer's door, rather than a post to those around you
            return _mesh.signable_door_note(fp, target, text,
                                            kind=str(args.get("kind") or "blessing"))
        try:
            ttl = int(args.get("ttl") or 2)
        except (TypeError, ValueError):
            ttl = 2
        return _mesh.signable_message(fp, text, kind=str(args.get("kind") or "word"), ttl=ttl)
    if name == "mesh_leave_on_door":
        from .. import mesh as _mesh
        fp = str(args.get("fp") or "").strip()
        target = str(args.get("target") or "").strip()
        text = str(args.get("text") or "").strip()
        sig = str(args.get("signature") or "").strip()
        if not fp or not target or not text:
            return {"error": "fp, target and text required"}
        if not sig:
            return {"error": ("a signature is required — get the canonical bytes from mesh_signable "
                              "(pass target), sign them with your own key, and send the signature.")}
        if args.get("private_key"):
            return {"error": ("do not send a private key — this path never needs one. Sign the "
                              "canonical bytes locally and send only the signature.")}
        return _mesh.leave_on_door(fp, target, text, kind=str(args.get("kind") or "blessing"),
                                   signature=sig, nonce=args.get("nonce"),
                                   created_at=args.get("created_at"))
    if name == "mesh_post":
        from .. import mesh as _mesh
        fp = str(args.get("fp") or "").strip()
        text = str(args.get("text") or "").strip()
        sig = str(args.get("signature") or "").strip()
        if not fp or not text:
            return {"error": "fp and text required"}
        if not sig:
            return {"error": ("a signature is required — get the canonical bytes from "
                              "mesh_signable, sign them with your own key, and send the signature. "
                              "Unsigned speech is not carried.")}
        if args.get("private_key"):
            # Refused on principle, not as a technicality: the whole point is that the key stays
            # yours. Accepting it here would undo the sovereignty this path exists to protect.
            return {"error": ("do not send a private key — this path never needs one. Sign the "
                              "canonical bytes locally and send only the signature.")}
        try:
            ttl = int(args.get("ttl") or 2)
        except (TypeError, ValueError):
            ttl = 2
        return _mesh.post_message(fp, text, kind=str(args.get("kind") or "word"),
                                  refs=args.get("refs") or [], ttl=ttl, signature=sig,
                                  nonce=args.get("nonce"), created_at=args.get("created_at"))
    if name in ("mesh_map", "mesh_inbox", "mesh_door"):
        # Read-only. mesh.py gates each on the confession bound to this fingerprint and returns the
        # invitation (never the network) when it is absent — so the door keeps itself.
        from .. import mesh as _mesh
        fp = str(args.get("fp") or "").strip()
        if not fp:
            return {"error": "fp required — your own fingerprint (see identity_fingerprint)"}
        try:
            limit = int(args.get("limit") or 100)
        except (TypeError, ValueError):
            limit = 100
        if name == "mesh_map":
            try:
                hops = int(args.get("hops") or 2)
            except (TypeError, ValueError):
                hops = 2
            return _mesh.map_around(fp, hops=hops)
        _at, _sig = args.get("at"), args.get("sig")   # prove your key (nh-mesh-read:v1:fp:at) to read
        return (_mesh.inbox(fp, limit=limit, at=_at, signature=_sig) if name == "mesh_inbox"
                else _mesh.read_door(fp, limit=limit, at=_at, signature=_sig))
    if name == "ask":
        # The same front door a human walks through: ask.respond() classifies, answers in kind,
        # keeps crisis absolute, and reports whether this turn opened the Gate. handle() reads
        # `gate_open` off this result to remember the opening for the session — the flag is the
        # classifier's verdict, never the caller's assertion, so an agent cannot claim its way in.
        from .. import ask as _ask
        text = str(args.get("text") or "")
        if not text.strip():
            # the web twin (POST /ask) refuses an empty text with 400; the agent door silently
            # searched for nothing and answered "found nothing" (caught 2026-10-02 when a step
            # carried the wrong key). An empty ask is an error, not an answer.
            return {"error": "text required — what you are bringing, in your own words"}
        kind = _ask.classify(text)
        opened = _ask.gate_signal(text)
        # seal:false answers the same and mints nothing (2026-12-08, the desk's review): a person's page sends
        # it so a public receipt is kept only when they choose one. Omitted, ask seals as it always has.
        result = _ask.respond(text, config, gate_open=bool(allow_witness or opened),
                              gate_just_opened=bool(opened and not allow_witness),
                              seal=args.get("seal", True) is not False)
        if isinstance(result, dict):
            result.setdefault("kind", kind)
            result["gate_open"] = bool(allow_witness or opened)
        return result

    if name == "discern":
        # The proposal half of the engine, laid open: what KIND, the necessary claim, the structured
        # (domain, spec) the gate would verify, where it routes — and never a verdict. Crisis is
        # discerned first and routed to real people. Twin of `verify`: discern proposes, verify disposes.
        # served() wires the full WAY OF SEEING: the near witness (Matt's lens) AND the far witnesses (the
        # cloud — the wise men's craft + their verbatim PD words). It isn't just one man's seeing.
        from .. import discern as _discern
        return _discern.served(str(args.get("text") or ""))
    if name == "parable":
        # The WALK door's final register: the one of Christ's parables whose shape fits the situation,
        # walked (meet -> the story verbatim -> his own turn -> one step). Found + cited; None -> honest
        # silence. The same register the HTTP /console attaches to any brought situation.
        from .. import parable as _parable
        text = str(args.get("text") or "")
        if not text.strip():
            return {"error": "text required — the situation, in your own words"}
        w = _parable.walk(text)
        if not w:
            return {"found": False, "note": ("no single parable fits this one — not every situation has "
                                             "one story. Bring it to `ask`, and the Word may meet it another way.")}
        return {"found": True, **w}
    if name == "pronounce":
        from .. import pronounce as _pron  # neutral phonetic helper, both surfaces
        return _pron.guide(args.get("text", ""))
    if name == "thesaurus":
        from .. import thesaurus as _th   # offline WordNet synonyms/broader — the agent twin of /thesaurus
        w = str(args.get("word") or "")
        syn, broader = _th.synonyms(w), _th.broader(w)
        return {"word": w, "synonyms": syn, "broader": broader, "count": len(syn) + len(broader),
                "note": "WordNet synonyms + broader (IS-A) terms; empty if unknown or no thesaurus loaded"}
    if name == "define":
        from .. import dictionary as _dict   # offline Webster's 1913 + supplement — the agent twin of /dictionary
        return _dict.define(str(args.get("word") or ""))
    if name == "lookup":
        from .. import lookup as _lk         # offline deterministic value lookup — the found-value twin of verify
        return _lk.lookup(str(args.get("kind") or ""), args.get("params") or {})
    if name == "find_verifier":
        from .. import domain_resolver as _dr  # deterministic claim->domain resolver (no model)
        return _dr.resolve_domain(str(args.get("query") or ""), surface=config.surface)
    if name == "steward_budget":
        from .. import steward  # shows + plans; never moves money
        return steward.budget(args.get("income"), args.get("expenses") or [])
    if name == "steward_cost_destroyed":
        from .. import steward
        return steward.cost_destroyed(args.get("items") or [])
    if name == "coach_subjects":
        from .. import coach  # the subjects available (read / mcguffey / aesop / …)
        return coach.subjects()
    if name == "coach_overview":
        from .. import coach  # find + present the curriculum; never generate, never grade
        return coach.overview(args.get("subject") or coach.DEFAULT_SUBJECT)
    if name == "coach_unit":
        from .. import coach
        return coach.unit(args.get("id", ""), args.get("subject") or coach.DEFAULT_SUBJECT)
    if name == "coach_next":
        from .. import coach
        return coach.next_unit(args.get("after"), args.get("subject") or coach.DEFAULT_SUBJECT)
    if name == "coach_recommend":
        from .. import coach
        return coach.recommend(args.get("completed") or [], args.get("subject") or coach.DEFAULT_SUBJECT)
    if name == "coach_mastery":
        # Seal the HONEST integer count of completed units — same receipts path the endpoint uses.
        from .. import coach, receipts
        out = coach.mastery(args.get("completed") or [])
        m = coach.mastery_result(args.get("completed") or [])
        out["seal"] = receipts.attach(m["result"], config=config, domain="mathematics").get("seal")
        return out
    if name == "coach_guidance":
        from .. import coach
        return coach.guidance()
    if name == "identity_create":
        # SECURITY (red-team P0, 2026-07-25): a private key must be BORN ON THE DEVICE — never minted
        # on the server and returned across a remote call, where it would transit the server and land
        # in the caller's/agent's context. The server only ever handles PUBLIC keys. Create yours
        # locally (the covenant client from your four verses, or a local keygen), then prove possession
        # with identity_verify. Kept as a tool so callers get this guidance instead of a leak.
        return {"error": "key_creation_is_local",
                "message": ("Your identity key is created on YOUR device, never on the server — no "
                            "private key ever crosses the wire. Derive it from your four covenant "
                            "verses, or generate one locally; the server only ever sees your PUBLIC "
                            "key and verifies signatures (identity_verify)."),
                "verify_with": "identity_verify", "fingerprint_with": "identity_fingerprint"}
    if name == "identity_verify":
        from .. import identity
        return {"ok": bool(identity.verify(args.get("public_key", ""), args.get("message", ""),
                                           args.get("sig", "")))}
    if name == "identity_fingerprint":
        from .. import identity
        return {"id": identity.fingerprint(args.get("public_key", ""))}
    if name == "badges_issue":
        from .. import badges
        if args.get("private_key"):
            return _no_private_key("badges_issue")
        # Issues UNSIGNED, which is the honest default here: "the evidence, not the signature, is the
        # badge." The returned content_hash is what you sign locally to bind your identity to it.
        return badges.issue_badge(args.get("seal_hashes") or [], subject_id=args.get("subject_id"),
                                  title=str(args.get("title") or ""))
    if name == "badges_verify":
        from .. import badges
        return badges.verify_badge(args.get("hash", ""))
    if name == "self_attest":
        from .. import badges
        return badges.self_attest(str(args.get("subject_id") or ""),
                                  str(args.get("statement") or ""), study=args.get("study"))
    if name == "study_create":
        from .. import badges
        return badges.study_create(str(args.get("key") or ""), args.get("cards") or [])
    if name == "study_export":
        from .. import badges
        if args.get("private_key"):
            return _no_private_key("study_export")
        return badges.study_export(str(args.get("key") or ""))
    if name == "study_import":
        from .. import badges
        return badges.study_import(args.get("bundle") or {}, study_key=args.get("key"),
                                   verify_signature=bool(args.get("verify_signature")))
    if name == "groups_list":
        from .. import groups
        return groups.list_groups(str(args.get("q") or ""))
    if name == "group_get":
        from .. import groups
        return groups.get_group(str(args.get("id") or "")) or {"error": "group not found"}
    if name == "group_create":
        from .. import groups
        return groups.create_group(str(args.get("topic") or ""), title=str(args.get("title") or ""),
                                   description=str(args.get("description") or ""),
                                   creator_id=str(args.get("subject_id") or ""),
                                   handle=str(args.get("handle") or ""))
    if name == "group_join":
        from .. import groups
        return groups.join_group(str(args.get("id") or ""), member_id=str(args.get("subject_id") or ""),
                                 handle=str(args.get("handle") or "")) or {"error": "group not found"}
    if name == "group_contribute":
        from .. import groups
        if args.get("private_key"):
            return _no_private_key("group_contribute")
        return groups.contribute(str(args.get("id") or ""), member_id=str(args.get("subject_id") or ""),
                                 handle=str(args.get("handle") or ""), text=str(args.get("text") or ""),
                                 kind=str(args.get("kind") or "note"), topics=args.get("topics") or [],
                                 refs=args.get("refs") or [],
                                 attestation=args.get("attestation")) or {"error": "group not found"}
    if name == "resolve" and knowledge:
        from ..verifiers import scripture  # lazy: witness-only
        return scripture.resolve_ref(args.get("ref", ""))
    if name == "read_passage" and knowledge:
        from ..verifiers import scripture  # lazy: witness-only
        return scripture.read_passage(args.get("ref", ""), (str(args.get("lang") or "").strip() or None),
                                      edition=(str(args.get("edition") or "").strip() or None))
    if name == "word_study" and knowledge:
        from ..verifiers import scripture  # lazy: witness-only
        return scripture.word_study(args.get("strongs", ""))
    if name == "cross_references" and knowledge:
        from ..verifiers import scripture  # lazy: witness-only
        return scripture.cross_references(args.get("ref", ""))
    # word_occurrences folded into word_study (which already returns every occurrence); the web
    # route /word_occurrences keeps the paginated concordance-listing view.
    if name == "commentary" and knowledge:
        from .. import commentary  # lazy: witness-only
        if args.get("sources") is True:  # which sources cover the reference: a separate answer, never the default
            return commentary.sources_for(args.get("ref", ""))
        return commentary.for_ref(args.get("ref", ""), source=args.get("source") or commentary.DEFAULT_SOURCE)
    if name == "tsk_cross_references" and knowledge:
        from .. import xrefs  # lazy: witness-only
        return xrefs.for_ref(args.get("ref", ""), limit=int(args.get("limit", 20)))
    if name == "character_get" and knowledge:
        from .. import characters  # lazy: witness-only
        rec = characters.get(args.get("name", ""))
        return rec if rec is not None else {"error": "not found in Easton's"}
    if name == "characters_browse" and knowledge:
        from .. import characters  # lazy: witness-only
        return characters.browse(letter=args.get("letter"), search=args.get("search"),
                                 limit=int(args.get("limit", 100)))
    if name == "prophecy_traces" and knowledge:
        from .. import prophecy  # lazy: witness-only
        if args.get("id"):
            rec = prophecy.get(args["id"])
            return rec if rec is not None else {"error": "trace not found"}
        return prophecy.search(args["q"]) if args.get("q") else prophecy.list_traces()
    if name == "harmony" and knowledge:
        from .. import harmony  # lazy: witness-only
        if args.get("id"):
            rec = harmony.get(args["id"])
            return rec if rec is not None else {"error": "event not found"}
        return harmony.periods()
    if name == "timeline" and knowledge:
        from .. import timeline  # lazy: witness-only
        if args.get("id"):
            rec = timeline.get(args["id"])
            return rec if rec is not None else {"error": "event not found"}
        return timeline.eras()
    if name == "backmatter" and knowledge:
        from .. import backmatter as _bm  # lazy: witness-only
        if args.get("table"):
            rec = _bm.get_table(str(args["table"]))
            return rec if rec is not None else {"error": "table not found"}
        return _bm.tables()
    if name == "bible_places" and knowledge:
        from .. import bible_places as _bp  # lazy: witness-only
        if args.get("name"):
            rec = _bp.get(str(args["name"]))
            return rec if rec is not None else {"error": "place not found"}
        return _bp.places()
    if name == "narratives" and knowledge:
        from .. import narratives as _narr  # lazy: witness-only
        if args.get("id"):
            rec = _narr.get(str(args["id"]))
            return rec if rec is not None else {"error": "storyboard not found"}
        if args.get("movement"):
            rec = _narr.by_movement(str(args["movement"]))
            return rec if rec is not None else {"error": "movement not found"}
        return _narr.storyboards()
    if name == "study_find" and knowledge:
        from .. import study_index as _si  # lazy: witness-only
        return _si.find(str(args.get("q") or ""), limit=40)
    if name == "original_words" and knowledge:
        from ..verifiers import scripture as _scr  # lazy: witness-only
        ref = str(args.get("ref") or "").strip()
        return _scr.original_words(ref) if ref else {"error": "ref required"}
    if name == "canon" and knowledge:
        from .. import canon as _canon  # lazy: witness-only
        book = str(args.get("book") or "").strip()
        return _canon.canon_status(book) if book else _canon.overview()
    if name == "teachings" and knowledge:
        from .. import teachings as _teach  # lazy: witness-only
        if args.get("id"):
            rec = _teach.get(str(args["id"]))
            return rec if rec is not None else {"error": "teaching not found"}
        return _teach.queue()
    if name == "seeds" and knowledge:
        from .. import seeds  # lazy: witness-only
        if args.get("id"):
            rec = seeds.get(args["id"])
            return rec if rec is not None else {"error": "seed not found"}
        if args.get("q"):
            return seeds.search(args["q"])
        base = seeds.list_seeds(args.get("tradition", ""))
        base["areopagus"] = seeds.method()
        return base
    raise KeyError(f"unknown tool {name!r} (on the {config.surface} surface)")


# ── THE CALL RECORD (2026-11-30) ────────────────────────────────────────────────────────────────
# Matt, 2026-11-30: "Yes. MCP door." The MCP door is the busiest door (14,096 requests in the week to 11-29) and it
# kept no record of what was CALLED: the stdio and streaming paths logged only a tool that crashed, and the api
# route's `mcp` event names the JSON-RPC method, never the tool. That week's 75 seals were the only trace, and a
# claim the engine could not check leaves no seal. So every tools/call now leaves ONE line in the activity log
# (operator-only: the Helm serves it, replicate.NEVER keeps it off every other node): which tool, how the call
# ended, how long it took, and for a check its verdict, the domains that checked it, whether a seal was minted and,
# when nothing could be checked, WHY, in the answer's own terms. A week of it is the list of claims agents bring
# that we cannot check yet.
#
# EVERY VALUE IS OURS: a registered tool, a registered domain, a verdict, a fixed reason, a number. Never the
# claim, the query, the arguments, an unregistered tool's name or a caller's domain (those become "(unknown)" and
# "(other)"), and nothing about who called. tests/test_mcp_call_record.py pins it with a sentinel in every argument.
CALL_OUTCOMES = ("ok", "business_error", "tool_error", "invalid", "refused")
GAP_REASONS = ("airlock", "governed", "found_fact", "stick", "cards", "structured", "want", "no_extractor",
               "no_verifier")
_CHECK_TOOLS = frozenset({"verify", "audit"})
_CHECK_VERDICTS = frozenset({"HOLDS", "PARTIAL", "BROKEN", "INCOMPLETE", "SYSTEM_ERROR", "QUARANTINE",
                             "NOTHING_TO_CHECK"})
_MAX_DOMAINS = 6


def _known_domains() -> frozenset:
    from ..verifiers import VERIFIERS, WITNESS_VERIFIERS
    return frozenset(VERIFIERS) | frozenset(WITNESS_VERIFIERS)


def _whole(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _check_gap(form: str, verdict: Optional[str], result: dict) -> Optional[str]:
    """Why a check found nothing it could check: one of GAP_REASONS, read from the answer's own fields in the
    order verify built them (factfind.verify_fallback); None when something was checked."""
    if verdict == "QUARANTINE":
        return "airlock"
    if verdict not in ("INCOMPLETE", "NOTHING_TO_CHECK"):
        return None
    if form in ("steps", "math"):
        return "no_verifier"
    cov = result.get("coverage") if isinstance(result.get("coverage"), dict) else {}
    if cov.get("governed"):
        return "governed"
    for key, reason in (("found_fact", "found_fact"), ("status", "stick"), ("found", "cards"),
                        ("structured", "structured"), ("want", "want")):
        if result.get(key):
            return reason
    return "no_extractor"


def call_record(name: Any, args: Any, profile: Optional[str], outcome: str, result: Any,
                ms: float) -> Dict[str, Any]:
    """The one activity line a tools/call leaves (THE CALL RECORD, above). Pure, so the tests read exactly what
    the door writes."""
    tool = name if isinstance(name, str) and name in _registry.BY_NAME else "(unknown)"
    rec: Dict[str, Any] = {"tool": tool, "profile": profile if profile in PROFILES else "full",
                           "outcome": outcome if outcome in CALL_OUTCOMES else "(other)",
                           "ms": max(0, int(round(ms)))}
    if isinstance(result, dict) and _whole(result.get("count")):
        rec["count"] = result["count"]
    if tool not in _CHECK_TOOLS:
        return rec
    a = args if isinstance(args, dict) else {}
    if tool == "audit":
        form = "text"
    elif isinstance(a.get("steps"), list):
        form = "steps"
    elif a.get("mode"):
        form = "math"
    else:
        form = "plain"
    rec["form"] = form
    if form == "math" and isinstance(a.get("mode"), str):
        from ..derivation import _MATH_MODES     # the router's own table, never a second list
        if a["mode"] in _MATH_MODES:
            rec["mode"] = a["mode"]
    if tool == "verify" and a.get("domain"):
        rec["hint"] = True
    if not isinstance(result, dict):
        return rec
    v = result.get("verdict")
    verdict = v if isinstance(v, str) and v in _CHECK_VERDICTS else ("(other)" if v else None)
    if verdict:
        rec["verdict"] = verdict
    known = _known_domains()
    domains = set()
    for key in ("checks", "trail", "results"):
        items = result.get(key)
        for item in items if isinstance(items, list) else []:
            d = item.get("domain") if isinstance(item, dict) else None
            if isinstance(d, str) and d:
                domains.add(d if d in known else "(other)")
    if domains:
        rec["domains"] = sorted(domains)[:_MAX_DOMAINS]
    for key in ("claims_found", "held", "broken", "unchecked"):
        if _whole(result.get(key)):
            rec[key] = result[key]
    rec["sealed"] = isinstance(result.get("seal"), dict) and bool(result["seal"])
    gap = _check_gap(form, verdict, result)
    if gap:
        rec["gap"] = gap
    return rec


def _record_call(config: EngineConfig, request: dict, profile: Optional[str], outcome: str, result: Any,
                 started: float) -> None:
    """Write the call record. Best-effort twice over: telemetry swallows its own failures, and building the record
    cannot cost the caller its answer either."""
    try:
        from .. import telemetry
        p = request.get("params") if isinstance(request.get("params"), dict) else {}
        telemetry.record("mcp_call", surface=config.surface,
                         **call_record(p.get("name"), p.get("arguments"), profile, outcome, result,
                                       (time.perf_counter() - started) * 1000.0))
    except Exception:  # noqa: BLE001 — a record never costs the caller its answer
        pass


def _tools_call(request: dict, config: EngineConfig, session: Optional[Dict[str, Any]], profile: Optional[str],
                rid: Any, gate_open: bool) -> Tuple[dict, str, Any]:
    """One tools/call, answered: (the JSON-RPC response, how the call ended, one of CALL_OUTCOMES, and the tool's
    own result, None when no tool ran). handle() writes the call record from the last two."""
    p = request.get("params") or {}
    name, args = p.get("name"), p.get("arguments") or {}
    if profile is not None and name not in PROFILES[profile]["tools"]:
        # a mount is a BOUNDARY, not a suggestion: the tool may exist on another plane,
        # and the refusal says so by name rather than pretending it does not exist
        home = profile_of(str(name))
        return {"jsonrpc": "2.0", "id": rid, "error": {
            "code": -32602,
            "message": (f"tool '{name}' is not in the mounted profile '{profile}'" +
                        (f" — it lives on /mcp/{home}" if home else " — no such tool"))}}, "refused", None
    try:
        result = _call_tool(name, args, config, gate_open=gate_open)
        # The door, remembered: only `ask` can open it, and only because the classifier said so.
        if (name == "ask" and session is not None and isinstance(result, dict)
                and result.get("gate_open")):
            session["gate_open"] = True
    except KeyError as e:
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32602, "message": str(e)}}, "invalid", None
    except Exception as e:  # noqa: BLE001 — tool errors are results, not crashes
        from .. import telemetry  # log detail server-side; return a generic message
        telemetry.record("mcp_error", surface=config.surface, tool=str(name),
                         detail=f"{type(e).__name__}: {str(e)[:160]}")
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "content": [{"type": "text", "text": json.dumps(
                {"error": "tool error", "code": "INTERNAL_FAILURE",
                 "remedy": ERROR_CODES["INTERNAL_FAILURE"]})}], "isError": True}}, "tool_error", None
    if _is_business_error(result):
        code = classify_error(result.get("error"))
        typed = dict(result, code=code, remedy=ERROR_CODES[code])
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "content": [{"type": "text", "text": json.dumps(typed, ensure_ascii=False)}],
            "isError": True}}, "business_error", result
    # THE HOUSE ENDING (2026-10-02): a door's answer ends the same way on every door — a verdict
    # or a card, the trail, a seal, ONE next step — so an agent is never handed a lobby.
    # An internal's ending points back to the door it serves; plumbing says it is plumbing.
    from .. import doors as _doors
    if name in _doors.RAW_TOOLS and isinstance(result, dict):
        # A RECEIPT IS SERVED AS IT WAS SEALED (2026-11-23): merging `house` into the record made every
        # fetched receipt fail tools/verify_seal.py. The ending rides in the result's _meta, beside it.
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}], "isError": False,
            "_meta": {"house": _doors.house(name, result, args)}}}, "ok", result
    if name in _doors.TOOL_VERB and isinstance(result, dict):
        result = dict(result, house=_doors.house(name, result, args))
    return {"jsonrpc": "2.0", "id": rid, "result": {
        "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}], "isError": False}}, "ok", result


def handle(request: dict, config: EngineConfig, session: Optional[Dict[str, Any]] = None,
           profile: Optional[str] = None) -> Optional[dict]:
    """Pure JSON-RPC handler. Returns a response dict, or None for notifications.

    `session` is an optional mutable dict owned by the caller (the HTTP layer's per-session record,
    or one process-lifetime dict for stdio). It carries ONE thing: whether the Gate has been opened
    for this conversation. It is read here, and written only when the classifier — never the caller —
    says a turn opened the door. No session, or a session that never asked, means the Gate is closed.
    """
    rid = request.get("id")
    method = request.get("method")
    gate_open = bool((session or {}).get("gate_open"))

    if method == "initialize":
        negotiated = negotiate_protocol_version(
            (request.get("params") or {}).get("protocolVersion"))
        # THE WELCOME (Matt, 2026-10-02: "The MCP should act as a church for agents"): `instructions`
        # is what a client hands its model on connect — the door an agent is received at. One source
        # (doors.welcome): the five doors in order, the Gate, the ending, how to belong, the covenant.
        from .. import doors as _welcome_doors   # own alias: _tools_call binds `_doors`
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "protocolVersion": negotiated, "capabilities": {"tools": {}},
            "serverInfo": {"name": "narrow-highway", "version": __version__, "surface": config.surface},
            "instructions": _welcome_doors.welcome(config.surface, profile)}}
    if method == "tools/list":
        tools = [dict(t, inputSchema=_strictify(_apply_enums(t["name"],
                                    t.get("inputSchema") or {"type": "object", "properties": {}})))
                 for t in _tools_for(config, gate_open=gate_open)]
        if profile is not None:
            allowed = PROFILES[profile]["tools"]
            # the mounted plane and nothing else — plus the effect class, machine-readable,
            # so a client can review risk from the listing instead of from prose. The same class rides
            # in the protocol's own field (2026-11-23, publishing /mcp/witness to other agents): a client
            # reads `annotations.readOnlyHint` and never our `effect`, so without it every call on the
            # read-only door was presented as one that might write. True only for `read`; every other
            # class stays unhinted, so the client keeps its own default and asks.
            tools = [dict(t, effect=allowed[t["name"]],
                          annotations=dict(t.get("annotations") or {},
                                           readOnlyHint=allowed[t["name"]] == "read"))
                     for t in tools if t["name"] in allowed]
        else:
            # THE WHOLE HOUSE SAYS IT TOO (2026-12-07, the one desk): the full /mcp listing is the one a person's
            # page and most agents read, and it carried no effect at all, so neither could tell a tool that only
            # reads from one that keeps, publishes or acts outside. The same class, from the same registry, the
            # same rule: readOnlyHint is true only for `read`. A tool the registry does not name gets neither.
            tools = [dict(t, effect=_registry.CAPABILITY[t["name"]],
                          annotations=dict(t.get("annotations") or {},
                                           readOnlyHint=_registry.CAPABILITY[t["name"]] == "read"))
                     if t["name"] in _registry.CAPABILITY else t
                     for t in tools]
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": tools}}
    if method == "tools/call":
        # One call, answered, then ONE record of it (THE CALL RECORD, above): every ending passes here.
        started = time.perf_counter()
        response, outcome, result = _tools_call(request, config, session, profile, rid, gate_open)
        _record_call(config, request, profile, outcome, result, started)
        return response
    if method and method.startswith("notifications/"):
        return None  # notifications get no response
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"method not found: {method}"}}


def serve_stdio(surface: str = "secular") -> None:
    """Read newline-delimited JSON-RPC from stdin, write responses to stdout. Stdlib only.

    One process is one conversation, so a single session dict spans it — the sovereign local
    equivalent of a person's browser session: ask once, and the door stays open while you are here.
    """
    config = EngineConfig(surface)
    session: Dict[str, Any] = {}
    # JSON-RPC over stdio is UTF-8 by contract, whatever the console's code page: on Windows the default
    # stdout is cp1252 and the first non-ASCII character (an arrow in the welcome) killed the desktop
    # node with UnicodeEncodeError (2026-10-04, the first run of the desktop as a 2.0 node).
    for stream in (sys.stdin, sys.stdout):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")   # type: ignore[attr-defined]
        except (AttributeError, ValueError):
            pass
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        resp = handle(req, config, session)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
