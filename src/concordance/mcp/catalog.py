"""What the MCP server offers: every tool's name, description and argument schema, as tools/list sends them."""
from __future__ import annotations

from typing import List

from ..derivation import _MATH_MODES


def _secular_tools() -> List[dict]:
    return [
        {"name": "verify",
         "description": ("Verify a claim deterministically — returns a verdict "
                         "(HOLDS / PARTIAL / BROKEN / INCOMPLETE / SYSTEM_ERROR / SCHEMA_ERROR), the worked trail, AND a "
                         "sealed receipt "
                         "{content_hash, cite_url} you can re-fetch and re-verify (seal_fetch). "
                         "Three forms: (a) PLAIN — {claim}: a plain-language claim; the engine finds "
                         "the checkable claim(s) in it (de-identified in an airlock first), verifies and "
                         "seals them, or answers INCOMPLETE if no extractor recognizes one; "
                         "(b) MATH — {mode, params}; (c) ANY DOMAIN — pass `steps`, a "
                         "list of {id, domain, spec} where spec is that domain's packet (e.g. "
                         "{domain:'physics', spec:{PHYS_VERIFY:{mass_kg, acceleration_m_per_s2, "
                         "claimed_force_N}}}). ~60 secular domains are covered (physics, medicine, "
                         "finance, chemistry, ...); find_verifier(keyword) locates the right one and names the fields its packet takes. "
                         "The engine eliminates what is not the answer; it does not generate it. "
                         "READ THE VERDICT EXACTLY: only BROKEN is a finding about the claim. "
                         "SYSTEM_ERROR means OUR verifier could not run (see `means` and `error_at`) "
                         "and says NOTHING about whether the claim is true — never relay it to a "
                         "human as a refutation. SCHEMA_ERROR means a name in the request is not one the check reads: "
                         "nothing was checked, and `problems` gives the names to use. INCOMPLETE means no verifier applied (`gap_at`), or every claim found was governed by a negation, a reported belief or a condition and was DECLINED. PARTIAL means the checked fragment held and material text around it was NOT checked (`coverage.unchecked_text`) — never quote PARTIAL as HOLDS."),
         "inputSchema": {"type": "object", "properties": {
             "claim": {"type": "string", "description": "PLAIN form: a plain-language claim, in the caller's words"},
             "domain": {"type": "string", "description": "PLAIN form: an optional domain hint (from find_verifier); recorded, never trusted to pick the verifier"},
             "mode": {"type": "string", "description": "MATH form: " + " | ".join(sorted(_MATH_MODES))},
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
                         "returns the candidates, never a single guess. `packets` gives each candidate's spec key and "
                         "the fields it reads: use those names. The agent twin of GET /find_verifier."),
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
         "description": ("Strong's word study — original-language definition + pronunciation + where the word stands, up to 200 "
                         "places. `occurrence_count` is given for Hebrew words; the Greek is tagged in part, and the reply "
                         "says so."),
         "inputSchema": {"type": "object", "properties": {
             "strongs": {"type": "string", "description": "e.g. G26, H2617"}}, "required": ["strongs"]}},
        {"name": "cross_references",
         "description": ("Verses connected to a reference by SHARED original words (Strong's) — the "
                         "dots, connected; deterministic and found, ranked by shared-word count."),
         "inputSchema": {"type": "object", "properties": {"ref": {"type": "string"}}, "required": ["ref"]}},
        # word_occurrences FOLDED INTO word_study (2026-10-01): word_study already returns definition +
        # pronunciation + the occurrences, so a separate occurrences tool was a redundant agent door.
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
