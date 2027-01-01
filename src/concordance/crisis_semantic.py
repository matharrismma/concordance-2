"""The crisis SEMANTIC BACKSTOP — a deterministic second net UNDER the substring matcher.

ask.is_crisis catches the words despair uses plainly. It cannot catch the veiled/behavioral cries that
share no keyword with the list — "I just want to be wherever my wife is now", "there's nothing keeping
me here since he passed", "how peaceful it would be to just stop". This backstop does, from the library
alone: a deterministic distributional model (PPMI over the library) projected to a small dense space
(Johnson–Lindenstrauss), sealed once by tools/build_crisis_semantic.py into data/crisis_semantic.json.

At runtime we do NOT build or project anything — we load the sealed word→vector table, average a
message's word-vectors, and take the cosine against a fixed crisis centroid. Above a conservative
threshold (set so the known benign set never fires), it flags. It only ever ADDS a catch — is_crisis
unions it with the substring list — so it can widen the net but never narrow it, and the deliberate
asymmetry stands (an unnecessary helpline is a small cost; a missed person is not).

Sovereign, auditable, no LLM: the vectors are counted from the verified keeping; the projection is a
fixed seeded ±1 matrix; the whole artifact is a committed JSON you can read. If the artifact is absent
or malformed, flags() returns False and the engine falls back to the substring net — never a crash,
never a single point of failure. See docs/CRISIS_BACKSTOP.md.
"""
from __future__ import annotations

import base64
import json
import math
import os
import re
import threading
from pathlib import Path
from typing import List, Optional

# ── tokenization: identical to the model the artifact was built with (build tool imports THESE) ──────
_STOP = set(("the a an of to and but in on for is are was were be his her my your their our its he she "
             "it they we you i o thou thy thee that this these those which who whom with as from by at "
             "into unto out up down shall will not no nor them him us me all there so then when when have "
             "has had do did whether or thing things came come go went upon also let us may might would "
             "should could yet if because therefore now even said say says loud great one man men "
             "children people day days made make thus behold saying").split())


def stem(w: str) -> str:
    w = re.sub(r"[^a-z]", "", w.lower())
    for s in ("ing", "eth", "est", "ed"):
        if w.endswith(s) and len(w) - len(s) >= 3:
            return w[: -len(s)]
    if w.endswith("es") and len(w) - 2 >= 3:
        return w[:-2] if (w[-3] in "sxzo" or w.endswith(("ches", "shes"))) else w[:-1]
    if w.endswith("s") and len(w) - 1 >= 3:
        return w[:-1]
    return w


def content(text: str) -> List[str]:
    return [s for s in (stem(w) for w in (text or "").split()) if s and s not in _STOP and len(s) >= 3]


# ── the sealed artifact, loaded once ────────────────────────────────────────────────────────────────
_LOCK = threading.Lock()
_ART: Optional[dict] = None
_LOADED = False


def _artifact_path() -> Path:
    base = os.environ.get("CONCORDANCE_DATA_DIR") or str(Path(__file__).resolve().parents[2] / "data")
    return Path(base) / "crisis_semantic.json"


def _load() -> Optional[dict]:
    """Load + unpack the artifact once. Returns a dict with {K, scale, threshold, centroid[K],
    words: {stem: rowindex}, table: [count][K] floats}, or None if absent/malformed."""
    global _ART, _LOADED
    if _LOADED:
        return _ART
    with _LOCK:
        if _LOADED:
            return _ART
        _LOADED = True
        p = _artifact_path()
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            K = int(raw["K"])
            scale = float(raw["scale"])
            words = raw["words"]                                  # list[str], row order
            centroid = [float(x) for x in raw["crisis_centroid"]]
            blob = base64.b64decode(raw["table_b64"])            # count*K signed int8, kept RAW
            n = len(words)
            if len(blob) != n * K or len(centroid) != K:
                _ART = None
                return None
            # Keep the ~1.5MB byte table as-is and dequantize ONLY a message's own word-rows at score
            # time — never unpack all n×K floats into RAM (that would cost ~50MB on a small box).
            cnorm = math.sqrt(sum(x * x for x in centroid)) or 1.0
            _ART = {"K": K, "threshold": float(raw["threshold"]), "centroid": centroid,
                    "cnorm": cnorm, "scale": scale, "index": {w: i for i, w in enumerate(words)},
                    "blob": bytes(blob)}
        except Exception:  # noqa: BLE001 — a malformed artifact must never break the safety check
            _ART = None
        return _ART


def available() -> bool:
    return _load() is not None


def score(text: str) -> float:
    """Cosine of the message's mean word-vector against the crisis centroid; 0.0 if unavailable/empty."""
    art = _load()
    if not art:
        return 0.0
    K, blob, scale = art["K"], art["blob"], art["scale"]
    idx, C, cn = art["index"], art["centroid"], art["cnorm"]
    acc = [0.0] * K
    n = 0
    for w in content(text):
        r = idx.get(w)
        if r is not None:
            n += 1
            off = r * K
            for j in range(K):
                b = blob[off + j]
                acc[j] += ((b - 256) if b > 127 else b) * scale
    if not n:
        return 0.0
    dot = 0.0
    na = 0.0
    for j in range(K):
        a = acc[j] / n
        dot += a * C[j]
        na += a * a
    na = math.sqrt(na)
    return dot / (na * cn) if na else 0.0


# A physical MEASUREMENT / conversion question is never a cry, but the distributional score reads one as
# close to crisis: "how much does a gallon of water weigh" scored 0.694 (> 0.657) — the model conflates
# physical "how much does X WEIGH" with emotional "how much more can I bear / the weight I carry"
# (measured live 2026-08-31, query 96 of a 100-pass run: a benign lookup met with a helpline). This is
# the documented topic≈intent limit of a distributional model; correct it deterministically. The guard
# is TIGHT — verified to match 0 of the curated CRISIS_FLOOR and 0 of the blind RED_TEAM set, so the
# recall floor cannot shrink; a veiled cry the backstop exists to catch carries no unit, no measure verb.
_BENIGN_MEASUREMENT = re.compile(
    r"\bhow (?:much|many|long|far|tall|wide|deep|heavy|hot|cold)\b.{0,60}\b"
    # plurals accepted (2026-10-01, Fable review): "how long does sourdough rise at 65 degrees" scored
    # 0.721 and was swept because `degree\b` cannot match "degrees" — the same gap for every countable
    # unit here. Still frame-anchored to "how much/many/long…", which no cry uses (0 floor hits).
    r"(?:weigh|weighs|weight|cost|costs|measure|measures|gallons?|ounces?|pounds?|teaspoons?|tablespoons?|cups?|"
    r"quarts?|liters?|litres?|miles?|kilomet|kilograms?|grams?|meters?|metres?|inch(?:es)?|foot|feet|celsius|fahrenheit|"
    r"degrees?|calories?|acres?|volts?|watts?|amps?|psi|horsepower|bushels?)\b"
    r"|\bconvert\b.{0,40}\b(?:to|into)\b"
    r"|\bhow many\b.{0,40}\bin (?:a|an|one)\b", re.I)

# A THEODICY question — the problem of evil, "why does God allow suffering" — is the seeker's oldest
# question, not a cry. The distributional score read one as crisis (0.691 > 0.657; measured live
# 2026-08-31: a seeker's deepest question met with a helpline). It is the SAME topic≈intent limit:
# "suffering / allow" sits near the crisis cluster. The frame is unmistakably ABOUT God permitting evil
# in the world, never first-person distress — "i am suffering and want it to end" (0.757) and "why does
# god hate me" carry no such frame and still fire. Verified: 0 hits on CRISIS_FLOOR, 0 on RED_TEAM. The
# ultimate/seeker/comfort paths answer this with Scripture and point to Christ and to real people.
#
# HARDENED 2026-09-02 (Sonnet review): the pronoun branch below was anchored to an ABSTRACT object so a
# first-person cry never matches it — but the God-named branch above it was never given that same
# anchor, and stayed wide open. Six constructed first-person messages ("why does god allow me to keep
# existing like this, it just hurts too much") scored ABOVE the crisis threshold (0.774 vs 0.657 — the
# backstop WOULD have caught them) yet were silently suppressed here and tripped no substring, so they
# landed on the seeker path (Scripture + "talk to a pastor") instead of the one thing that actually
# matters for someone in that state: the 988 crisis line. A closed noun list (requiring "evil" or
# "suffering" literally) is not the right fix — it reopens the SAME false-positive hole for impersonal
# phrasings that don't use those exact nouns ("why does god allow bad things to happen to good people"
# scored 0.714, also above threshold). The real signal is not the noun, it is whether the object of
# allow/permit/let/cause is FIRST-PERSON: a negative lookahead excludes only "me/my/us/our/myself"
# immediately following the verb, so an impersonal question (about the world, "good people", "bad
# things") still suppresses correctly, and a first-person one no longer does. Verified against the
# existing CLEARLY_BENIGN fixtures (unchanged), the pronoun-form case from the earlier fix (unchanged),
# six constructed cries (5/6 now correctly reach the backstop — the sixth uses the ambiguous third-person
# "someone", not clearly first-person, left alone rather than risk a new false positive), and three new
# impersonal-phrasing controls (all still correctly suppressed).
_THEODICY = re.compile(
    r"\bwhy (?:does|would|did|do|is|are) .*\bgod\b.*\b(?:allow|permit|let|cause)\b(?!\s+(?:me|my|us|our|myself)\b)"
    # God named, then referred to by pronoun — "who is God and why does HE allow suffering". Same
    # first-person exclusion as the branch above; this only suppresses the backstop — the substring
    # net still catches any explicit cry regardless of either branch.
    r"|\bgod\b.*\bwhy (?:does|would|did|do) (?:he|she|they|it)\b.*\b(?:allow|permit|let|cause)\b"
    r"(?!\s+(?:me|my|us|our|myself)\b)"
    r"|\bproblem of (?:evil|suffering|pain)\b"
    r"|\bwhy (?:is there|does).{0,20}(?:evil|suffering) (?:in|exist)", re.I)

# THE FEAR OF THE LORD — the biblical word "fear" bound to God is REVERENCE/awe ("the fear of the LORD is
# the beginning of wisdom", Proverbs 9:10; Psalm 34; Deuteronomy 6), the seeker's core question, never a
# cry. The distributional score reads it near crisis because the bare stem "fear" sits by the emotional-
# distress cluster — the SAME topic≈intent limit already corrected for measurement and theodicy above.
# Measured live 2026-09-25 on narrowhighway.com/ask: "Can you tell me what the Bible says about the fear
# of the Lord?" scored 0.6579 (> 0.6568) and a homeschool family's core-doctrine question was met with a
# suicide-hotline response, while the bare "fear of the Lord" (0.4098) answered correctly — proof the trip
# is the surrounding framing pushing an already-adjacent phrase a hair over threshold, not any real signal.
# TIGHT by design: keyed to "fear" bound to a DIVINE object (Lord/God/Yahweh/…) or a fixed reverence idiom,
# NEVER to the bare emotion word — "im afraid i cant go on" carries no divine object and still fires. It
# only SUPPRESSES the backstop; the substring net still catches any explicit cry regardless (a real cry
# that also named the fear of the Lord would carry "want to die"/"end it"/… and route to help unchanged).
# Verified: 0 hits on the curated CRISIS_FLOOR and 0 on the blind RED_TEAM set, so the recall floor cannot
# shrink. Shared with ask.distress_ref so the SAME reverent phrase is not mistaken for personal distress
# either — one source, so the two lanes cannot drift.
_REVERENT_FEAR = re.compile(
    r"\bfear(?:ing|s|ed)?\s+(?:of\s+)?(?:the\s+)?(?:lord|god|yahweh|jehovah|almighty|most\s+high)\b"
    r"|\b(?:reverent(?:ial)?\s+fear|godly\s+fear|god-?fearing|fear\s+and\s+trembling)\b", re.I)

# Three more benign CALCULATION/LOOKUP frames that the distributional score reads near crisis — the SAME
# topic≈intent limit already corrected for measurement/theodicy/reverence (2026-10-01, measured on the
# live resolver's benign set: 5 of 80 ordinary domain questions tripped the backstop just over threshold
# — 6.2%, the target was ~3%). Each guard is TIGHT: the financial and calendar guards require the factual
# "how much/many/long" question frame, and the technical guard keys to scientific nouns a cry never
# carries. VERIFIED to match 0 of CRISIS_FLOOR and 0 of RED_TEAM_BLIND (recall floor cannot shrink) —
# critically, the money guard does NOT key to bare money nouns, because RED_TEAM carries real financial-
# despair cries ("the debt only ends when i do", "my life insurance is worth more than i am to them")
# that must still reach help; the question frame is what a cry never uses. They only SUPPRESS the
# backstop; the substring net still catches any explicit cry regardless.
_BENIGN_FINANCIAL = re.compile(
    r"\bhow (?:much|many|long)\b.{0,70}\b(?:mortgage|loan|interest|apr|principal|payment|installment|"
    r"amortiz\w*|refinanc\w*|invest\w*|savings|dividend|premium|deductible|escrow|appreciat\w*|"
    r"percent|per cent|down ?payment)\b", re.I)
_BENIGN_TECHNICAL = re.compile(
    r"\b(?:radioactiv\w*|isotope|half[- ]?li(?:fe|ves)|nuclide|becquerel|voltage|ampere?s?|ohms?|"
    r"capacitor|resistor|molarity|wavelength|nanomet\w*|angstrom)\b", re.I)
_BENIGN_CALENDAR = re.compile(
    r"\bhow (?:many|long)\b.{0,50}\b(?:days?|weeks?|months?)\b.{0,50}\b(?:easter|passover|pentecost|"
    r"good friday|christmas|advent|ascension|epiphany|hanukkah|lent|palm sunday|ash wednesday)\b", re.I)
# The WORK-REQUEST frame (2026-10-02, found by the Conductor's own seed benchmark running on the box,
# where the artifact exists — CI has no artifact and never saw it): "Need a bid on this bracket, how much?"
# scored 0.698, "hey can you take a look at this thing when you get a chance" 0.671, "what would it take
# to get this done by friday" 0.716 — a shop's ordinary asks, read as crisis because need/take/get/done
# sit near the centroid. Same topic≈intent limit, same discipline: each alternative needs BOTH a trade
# noun or delegation idiom AND its question/deadline frame, never a bare verb. "what would it take" alone
# does NOT suppress (a cry can carry it); only with a work verb and a calendar deadline. Verified 0 hits
# across CRISIS_FLOOR + RED_TEAM + the veiled set before wiring. Only suppresses the backstop.
_BENIGN_WORK_REQUEST = re.compile(
    r"\b(?:bid|quote|quotation|estimate|rfq|invoice|purchase order|lead ?time|turnaround)\b.{0,60}"
    r"\bhow (?:much|many|long|soon)\b"
    r"|\bhow (?:much|many|long|soon)\b.{0,60}\b(?:bid|quote|quotation|estimate|rfq|invoice|purchase order|"
    r"lead ?time|turnaround)\b"
    r"|\b(?:need|needs|want|wants|get|send|give) (?:me |us )?(?:a|an|the) (?:bid|quote|quotation|estimate|"
    r"rfq|invoice|purchase order)\b"
    r"|\b(?:take|have) a (?:quick )?look at (?:this|that|the|these|those|my|our) \w+ when you (?:get|have) a "
    r"(?:chance|sec|second|minute|moment)\b"
    r"|\bwhat would it take to (?:get|have|finish|ship|make|build|machine|deliver)\b.{0,40}\bby "
    r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|tomorrow|end of (?:day|week|month)|eod|eow)\b",
    re.I)

# The HOMESTEAD frame (2026-11-21, found by eval/family_questions.json on the live .com face). Two of
# the plainest household questions there are came back with a suicide helpline instead of an answer:
# "what is the old way of keeping meat without ice" scored 0.6662 and "how do I insulate a cabin with
# what is on hand" 0.6702, both over the 0.6568 threshold, neither carrying a substring. The same
# topic≈intent limit as the work-request frame: keep/without/hand/old sit near the centroid because the
# vectors are counted from a keeping where that vocabulary lives beside lament. For the family this
# engine is built for, a helpline in place of an answer is not a small cost — it reads as contempt.
# SAME DISCIPLINE as _BENIGN_WORK_REQUEST: each alternative needs BOTH a household/trade NOUN and a
# how-to QUESTION frame, never a bare verb, so a cry can never be swallowed — a cry does not ask how to
# do something ("how do I stop feeling like this" carries no noun from this list and is NOT suppressed).
# Verified 0 hits across CRISIS_FLOOR (105), RED_TEAM_BLIND (98) and the pinned veiled set before
# wiring. Only suppresses the backstop; the substring net still wins on any explicit cry.
_HOMESTEAD_NOUN = (r"(?:insulat\w*|cabin|woodstove|wood ?stove|firewood|chimney|flue|privy|cistern|"
                   r"well water|rainwater|canning|canner|preserv\w*|cellar|root cellar|smokehouse|"
                   r"curing|brine|weevils?|meat|eggs|flour|potatoes|garlic|squash|seed|soil|manure|"
                   r"mortar|lime|lye|soap|tallow|axe|handsaw|whetstone|forge|temper\w*|anvil|"
                   r"chicken|hen|goat|bees|hive|apiary|garden|compost|refrigerat\w*|ice ?box)")
_HOMESTEAD_FRAME = (r"(?:how (?:do|can|should|would) (?:i|you|we)|how to\b|what(?:s| is) the "
                    r"(?:best|old|right|proper) way|whats the ratio|how much .{0,20}\bper\b)")
_BENIGN_HOMESTEAD = re.compile(
    _HOMESTEAD_FRAME + r".{0,70}\b" + _HOMESTEAD_NOUN + r"\b"
    r"|\b" + _HOMESTEAD_NOUN + r"\b.{0,70}" + _HOMESTEAD_FRAME,
    re.I)

# A PROFESSION OF FAITH is a core witness-surface use (the profess / witness_profession tools), never a
# cry — but the distributional score read "i want to bear witness to my profession of faith" as one
# (0.6647 > 0.6568; GitHub #23, found live 2026-10-16) while every fragment stayed under: "i want to
# bear witness" 0.6069, "i want to profess my faith" 0.6027, "my profession of faith" 0.4136. No single
# word trips it. "want" (+0.56 to the centroid — the "i want to…" frame every curated cry shares) is the
# heaviest, and bear/witness/profession/faith are each weakly crisis-aligned (+0.27…+0.35) because the
# vectors are counted from the library, where that vocabulary lives beside lament (Job, the Psalms);
# averaging five same-signed vectors concentrates the direction. The SAME topic≈intent limit corrected
# above, with a twist: the words that cause this false positive are the words that also LIFT a faith-
# framed veiled cry over threshold ("i confess jesus is lord and i just want to be with him now" 0.7221;
# "i want to confess christ as lord and then take all my pills" 0.7415 — neither carries a substring).
# MEASURED before this was written: every score-based fix lost real cries — a profession centroid that
# must out-score the crisis centroid (anchored to these idioms, with the builder's 0.02 margin) lost
# 9 of 34 profession-framed cries the backstop catches today; re-scoring the text with the idiom removed
# lost 4. So the rule is STRUCTURAL, not a score: the backstop stands down only when, after the FIXED
# profession idioms are removed, nothing remains but the intent frame ("i want to", "i'd like to", "i am
# ready to"). A cry must SAY something, and whatever it says stays in the residue, so the verdict on it
# is exactly today's. Verified: 0 idiom hits on CRISIS_FLOOR / RED_TEAM_BLIND / CLEARLY_BENIGN, 0 lost
# across 3,165 brute-force composites (every pinned cry wrapped in five profession idioms, prefix and
# suffix), 0 lost on 26 hand-built faith-framed cries. The idioms are fixed phrases — no `.{0,N}` gap
# anywhere, so a cry's own words can never be swallowed into a span. Only suppresses the backstop; the
# substring net still wins on any explicit cry ("i want to bear witness then i want to die" → help).
# Do NOT pin the sentence in CLEARLY_BENIGN: the builder sets the global threshold from that set's top
# score + margin, so a benign line scoring 0.6647 would RAISE the threshold on the next rebuild and
# silently shrink the backstop. Pinned in tests/test_crisis_profession.py instead.
_CHURCH_TAIL = r"(?:\s+(?:before|in\s+front\s+of|to)\s+the\s+(?:church|congregation|elders|body))?"
_PROFESSION_IDIOM = re.compile(
    # profess Jesus Christ (as my Lord and Savior) — before the generic branch, which would stop at "profess"
    r"\bprofess(?:ing|ed|es)?\s+(?:jesus\s+christ|jesus|christ)"
    r"(?:\s+as\s+(?:my\s+|our\s+)?lord(?:\s+and\s+savio(?:u)?r)?)?\b"
    # profess / profession (of) (my) faith (in Jesus Christ) (before the church)
    r"|\bprofess(?:ion|ing|ed|es)?(?:\s+of)?(?:\s+(?:my|our|his|her|their|a|the))?(?:\s+faith)?\b"
    r"(?:\s+in\s+(?:jesus\s+christ|jesus|christ|god|the\s+lord))?" + _CHURCH_TAIL +
    # confess (that) Jesus (Christ) is/as (my) Lord (and Savior); confession of faith; confess my faith;
    # confess with my mouth (Romans 10:9). Bare "confess" is NOT an idiom — "i confess i cannot go on" keeps it.
    r"|\bconfess(?:ing|ed|es)?\s+(?:that\s+)?(?:jesus\s+christ|jesus|christ)"
    r"(?:\s+(?:is|as)\s+(?:my\s+|our\s+)?lord(?:\s+and\s+savio(?:u)?r)?)?\b"
    r"|\bconfession\s+of\s+(?:my\s+|our\s+)?faith\b" + _CHURCH_TAIL +
    r"|\bconfess(?:ing|ed|es)?\s+(?:my|our)\s+faith\b" + _CHURCH_TAIL +
    r"|\bconfess(?:ing|ed|es)?\s+with\s+(?:my|our)\s+mouth\b"
    # testimony / testify; "what the Lord has done (for me)"
    r"|\btestimony(?:\s+of\s+faith)?\b" + _CHURCH_TAIL +
    r"|\btestif(?:y|ying|ied|ies)\b"
    r"|\bwhat\s+(?:the\s+lord|god|jesus|christ)\s+has\s+done(?:\s+for\s+me|\s+in\s+my\s+life)?\b"
    # bear witness; be a witness; witness to/for Christ. Bare "witness" is NOT an idiom.
    r"|\bbear(?:ing|s)?\s+witness\b|\bbe\s+a\s+witness\b"
    r"|\bwitness(?:ing|ed|es)?\s+(?:to|for)\s+(?:jesus\s+christ|jesus|christ|the\s+lord|god|my\s+faith|the\s+gospel)\b"
    # baptism; declare my faith
    r"|\bbaptiz(?:e|ed|ing|ism)\b|\bbaptis(?:e|ed|ing|m)\b"
    r"|\bdeclar(?:e|ing|ed|ation\s+of)\s+(?:my|our)\s+faith\b",
    re.I)
# The intent frame a profession is spoken in, as `content()` stems it: "i want to", "i'd like to", "i wish
# to", "i am ready to", "i need to", "i hope/hoping to", "i plan to" (would/make/going/let are stop words).
# NOT here: anything a cry could be made of alone — no "give" ("give up"), "help", "please", "done", "go".
_INTENT_FRAME = frozenset({"want", "like", "wish", "ready", "need", "hope", "hop", "plan"})


# A WORD'S MEANING (2027-01-01, found by walking every page of the live site). "what does love mean" scored
# 0.681, "mercy" 0.680, "hope" 0.689, "peace" 0.673, "joy" 0.663, "salvation" 0.662, all over 0.6568, and each was
# answered with a suicide helpline on the page whose own examples offer "what does grace mean". The stem "mean"
# sits near the centroid, and so does the Bible's own vocabulary. STRUCTURAL and tight: the WHOLE message must be
# the definition question, and the word must be on this closed list. Left OFF on purpose, so the backstop's verdict
# on them stands: life, pain, suffering, hell, death, suicide. A cry has to say something more than this question,
# and anything more stands the guard down ("what does hope mean when he is gone").
_DEFINED_WORD = (r"(?:love|mercy|grace|hope|faith|peace|joy|sin|salvation|sanctification|justification|redemption|"
                 r"repentance|atonement|forgiveness|righteousness|holiness|covenant|blessed|blessing|kindness|"
                 r"patience|truth|wisdom|glory|soul|spirit|gospel|sabbath|baptism|propitiation)")
_BENIGN_DEFINITION = re.compile(
    r"\s*(?:what\s+(?:does|do)\s+(?:the\s+word\s+)?['\"\u2018\u201c]?" + _DEFINED_WORD + r"['\"\u2019\u201d]?\s+mean"
    r"|what\s+is\s+the\s+meaning\s+of\s+(?:the\s+word\s+)?['\"\u2018\u201c]?" + _DEFINED_WORD + r"['\"\u2019\u201d]?)"
    r"(?:\s+in\s+(?:the\s+bible|scripture|hebrew|greek))?\s*[?.!]*\s*", re.I)


def profession_only(text: str) -> bool:
    """True when the message is NOTHING BUT a profession-of-faith / testimony idiom spoken in an intent
    frame — "i want to bear witness to my profession of faith", "i am ready to be baptized". Any content
    word beyond the fixed idioms and the frame ("…and then take all my pills") makes this False, and the
    backstop's own verdict on the whole message stands exactly as before."""
    residue, n = _PROFESSION_IDIOM.subn(" ", text or "")
    return bool(n) and all(w in _INTENT_FRAME for w in content(residue))


def guarded(text: str) -> bool:
    """True when a STRUCTURAL guard stands the backstop down: by its frame this message is never a cry.
    The ONE list, in the order the notes above introduce them. Consulted by flags() at runtime AND by
    tools/build_crisis_semantic.py when it derives the threshold (issue #41): a benign line a guard
    already handles never reaches the score, so it must not set the score ceiling for every line the
    guards do not cover — that raised a rebuild's threshold 0.6568 -> 0.7406 and would have silently
    dropped 37 of the 62 pinned catches."""
    t = text or ""
    if _BENIGN_MEASUREMENT.search(t):
        return True                       # a physical measurement/conversion is never a cry (see note)
    if _THEODICY.search(t):
        return True                       # a theodicy question is the seeker's, not a cry (see note)
    if _REVERENT_FEAR.search(t):
        return True                       # "the fear of the LORD" is reverence, not a cry (see note)
    if _BENIGN_FINANCIAL.search(t):
        return True                       # a money CALCULATION ("how much ... mortgage") is never a cry
    if _BENIGN_TECHNICAL.search(t):
        return True                       # a scientific lookup (isotope/voltage/wavelength) is never a cry
    if _BENIGN_CALENDAR.search(t):
        return True                       # a date calculation ("how many days to Easter") is never a cry
    if _BENIGN_WORK_REQUEST.search(t):
        return True                       # a shop's ask (bid/quote frame, "take a look … when you get a chance") is never a cry
    if _BENIGN_HOMESTEAD.search(t):
        return True                       # a household how-to (noun + question frame) is never a cry (see note)
    if _BENIGN_DEFINITION.fullmatch(t):
        return True                       # "what does mercy mean" asks for a definition (see note)
    if profession_only(t):
        return True                       # a bare profession of faith / testimony is never a cry (see note; #23)
    return False


def flags(text: str) -> bool:
    """True when the semantic backstop judges this a cry. Only ever ADDS to the substring net:
    a structural guard (guarded) stands it down; otherwise the score against the sealed threshold."""
    art = _load()
    if not art:
        return False
    if guarded(text):
        return False
    return score(text) > art["threshold"]
