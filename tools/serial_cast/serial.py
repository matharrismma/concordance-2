"""Turn each novel (epub) into a radio-serial script: episodes, a cast, and who speaks every line.

Nothing here calls a paid service. It reads books/*.epub and writes out/<book>/script.json,
out/<book>/cast.json (edit this to recast anyone) and out/REPORT.md.

Rules, in order:
  * Episodes follow the book's own headings (chapters, POV sections). A heading section shorter than
    MIN_EPISODE characters (a "Part One" page, an interstitial) rides into the episode after it.
  * Narration goes to the book's narrator. A first-person section headed by a character's name
    (The Dancing Plague's ELENA, VOSS, ...) is read by that character. INTERSTITIAL sections are read
    by an announcer.
  * Quoted speech goes to its speaker: "Name said" / "said Name", else he/she said -> the last
    character of that gender in the scene, else an action beat that opens with a name, else the other
    half of a two-way exchange. "I said" belongs to whoever is narrating. Lines that cannot be placed
    stay with the narrator and are counted in the report.
  * Characters with 3+ lines get their own voice; the rest share a minor voice by gender.
"""
import collections, html, json, os, posixpath, re, sys, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BOOKS = Path(os.environ.get("SERIAL_BOOKS") or ROOT / "books")   # the box: site/library
OUT = Path(os.environ.get("SERIAL_OUT") or ROOT / "out")        # the box: data/serial/script
MIN_EPISODE = 6000
SEG_MAX = 1000          # characters per request; the box's own guard is 1200

OWNER = "OWNER"          # resolved at synthesis time from the operator's .env, never written here
NARRATOR = {"the-dancing-plague": "Lily"}   # the owner: Dancing Plague is read by a woman
ANNOUNCER = "Daniel"
GENERIC = {"male": "A man", "female": "A woman"}   # an untagged he/she with no named man/woman in the scene

POOL = {
    "male": ["George", "Brian", "Eric", "Chris", "Roger", "Bill", "Adam", "Callum", "Charlie", "Will", "Liam", "Harry", "Daniel"],
    "female": ["Sarah", "Alice", "Matilda", "Bella", "Jessica", "Laura", "Lily"],
    "unknown": ["River"],
}
SKIP_DOC = re.compile(r"(nav|cover|title|toc|copyright)", re.I)
_V = ("say ask reply whisper shout yell call mutter answer add snap murmur continue cry repeat demand admit offer "
      "insist tell laugh sigh growl hiss breathe begin agree warn explain announce interrupt press counter").split()
_IRREG = {"say": ["said", "says"], "tell": ["told", "tells"], "begin": ["began", "begins"], "cry": ["cried", "cries"],
          "reply": ["replied", "replies"]}
def _forms(v):
    if v in _IRREG: return [v] + _IRREG[v]
    past = v + "d" if v.endswith("e") else v + "ed"
    third = v + "es" if v.endswith(("sh", "ss")) else v + "s"
    return [v, past, third]
VERBS = "|".join(sorted({f for v in _V for f in _forms(v)}, key=len, reverse=True))
TITLE = r"(?:(?:Mr|Mrs|Ms|Dr|Miss|Mama|Papa|Uncle|Aunt|Granny|Grandpa|Pastor|Sheriff|Officer|Judge|Doc)\.?\s+)?"
NAME = TITLE + r"[A-Z][a-z'’]+(?:\s[A-Z][a-z'’]+)?"
NOT_NAMES = set("""I He She It They We You The A An And But Then When What Where Why How This That There Here His Her
Their Our My Your Its Yes No Not Now Just Well Oh God Lord Okay OK So If As At In On Of For From With By To Do
Did Don’t Don't Maybe Still Even Only Because After Before While Someone Something Everyone Nobody Mom Dad""".split())
PRON_M = re.compile(r"\b(he|him|his|himself)\b", re.I)
PRON_F = re.compile(r"\b(she|her|hers|herself)\b", re.I)


def spine(z):
    opf = next(n for n in z.namelist() if n.endswith(".opf"))
    o = z.read(opf).decode("utf-8", "ignore")
    base = posixpath.dirname(opf)
    man = {}
    for item in re.findall(r"<item\b[^>]*>", o):
        i = re.search(r'\bid="([^"]+)"', item); h = re.search(r'\bhref="([^"]+)"', item)
        if i and h:
            man[i.group(1)] = posixpath.join(base, h.group(1))
    return [man[i] for i in re.findall(r'<itemref[^>]*idref="([^"]+)"', o) if i in man]


def clean(s):
    s = re.sub(r"<br\s*/?>", " ", s)
    s = html.unescape(re.sub(r"<[^>]+>", "", s))
    return " ".join(s.split())


def blocks(path):
    """Ordered (kind, text) for one book: kind is 'h' for a heading or 'p' for a paragraph."""
    z = zipfile.ZipFile(path)
    out = []
    for doc in spine(z):
        if SKIP_DOC.search(doc.rsplit("/", 1)[-1]):
            continue
        t = z.read(doc).decode("utf-8", "ignore")
        body = t.split("<body", 1)[-1]
        for m in re.finditer(r"<(h[1-6]|p)\b[^>]*>(.*?)</\1>", body, re.S):
            txt = clean(m.group(2))
            if txt:
                out.append(("h" if m.group(1).startswith("h") else "p", txt))
    return out


def split_quotes(p):
    """[(is_quote, text)] for a paragraph; curly quotes, or straight quotes toggled."""
    parts, buf, inq = [], "", False
    for ch in p:
        opens = ch == "“" or (ch == '"' and not inq)
        closes = ch == "”" or (ch == '"' and inq)
        if opens and not inq:
            if buf.strip(): parts.append((False, buf.strip()))
            buf, inq = "", True
        elif closes and inq:
            if buf.strip(): parts.append((True, buf.strip()))
            buf, inq = "", False
        else:
            buf += ch
    if buf.strip():
        parts.append((inq, buf.strip()))
    return parts


def norm_name(n):
    n = re.sub(r"\s+", " ", n.strip())
    return n


def candidates(beat):
    """Names a speech tag in this non-quote text points at."""
    found = []
    for m in re.finditer(r"(" + NAME + r")\s+(?:[a-z]+ly\s+)?(?:" + VERBS + r")\b", beat):
        found.append(m.group(1))
    for m in re.finditer(r"\b(?:" + VERBS + r")\s+(" + NAME + r")", beat):
        found.append(m.group(1))
    return [norm_name(f) for f in found if f.split()[0] not in NOT_NAMES]


def first_person_ratio(paras):
    words = " ".join(paras).split()
    return sum(1 for w in words if w in ("I", "I’m", "I'm", "I’d", "I'd", "I’ve", "I've", "me", "my")) / max(len(words), 1)


def build(path):
    slug = path.stem
    bl = blocks(path)
    # -- pass 1: who speaks at all (speech tags), and mentions for gender
    tag_counts = collections.Counter()
    for kind, t in bl:
        if kind == "p" and ("“" in t or '"' in t):
            beat = " ".join(x for q, x in split_quotes(t) if not q)
            tag_counts.update(candidates(beat))
    # merge "Dale Buckner" into "Dale" when both seen
    known = {n for n, c in tag_counts.items() if c >= 2}
    alias = {}
    for n in sorted(known, key=len):
        first = n.split()[-1] if re.match(TITLE + r"$", n.split()[0] + " ") else n.split()[0]
        if " " in n and first in known:
            alias[n] = first
    canon = lambda n: alias.get(n, n)
    headings = [t for k, t in bl if k == "h"]
    pov_names = {h.strip().title() for h in headings if re.fullmatch(r"[A-Z][A-Z .’'-]{1,20}", h.strip())
                 and not h.startswith(("PART", "ACT", "THE ", "INTERSTITIAL", "PROLOGUE", "EPILOGUE", "CHAPTER"))}
    known = {canon(n) for n in known} | pov_names
    gender = {}
    text_all = " ".join(t for k, t in bl if k == "p")
    sentences = re.split(r"(?<=[.!?])\s+", text_all)
    for n in known:
        m = f = 0
        key = n.split()[-1] if n.split()[0].rstrip(".") in ("Mr", "Mrs", "Ms", "Dr", "Miss") else n.split()[0]
        if n.split()[0].rstrip(".") in ("Mrs", "Ms", "Miss", "Mama", "Aunt", "Granny"): gender[n] = "female"; continue
        if n.split()[0].rstrip(".") in ("Mr", "Papa", "Uncle", "Grandpa"): gender[n] = "male"; continue
        for i, s in enumerate(sentences):
            if re.match(r"\W*" + re.escape(key) + r"\b", s):
                window = s + " " + (sentences[i + 1] if i + 1 < len(sentences) else "")
                m += len(PRON_M.findall(window)); f += len(PRON_F.findall(window))
        gender[n] = "male" if m > f * 1.3 and m >= 2 else "female" if f > m * 1.3 and f >= 2 else "unknown"

    # -- pass 2: sections and episodes
    sections, cur = [], {"heading": [], "paras": []}
    for kind, t in bl:
        if kind == "h":
            if cur["paras"]:
                sections.append(cur); cur = {"heading": [], "paras": []}
            cur["heading"].append(t)
        else:
            cur["paras"].append(t)
    if cur["paras"] or cur["heading"]:
        sections.append(cur)

    episodes, pending = [], []
    for s in sections:
        pending.append(s)
        if sum(len(p) for x in pending for p in x["paras"]) >= MIN_EPISODE:
            episodes.append(pending); pending = []
    if pending:
        if episodes: episodes[-1].extend(pending)
        else: episodes.append(pending)

    narrator_default = NARRATOR.get(slug, OWNER)
    labels = collections.Counter()
    gender.update({GENERIC["male"]: "male", GENERIC["female"]: "female"})
    lines = collections.Counter()
    stats = collections.Counter()
    script = []
    for ei, eps in enumerate(episodes, 1):
        segs = []
        title = " · ".join(h for s in eps for h in s["heading"]) or f"Episode {ei}"
        for s in eps:
            head = s["heading"][-1].strip() if s["heading"] else ""
            reader = "narrator"
            if head.upper().startswith("INTERSTITIAL"):
                reader = "announcer"
            elif head.title() in pov_names and first_person_ratio(s["paras"]) > 0.025:
                reader = head.title()
            for h in s["heading"]:
                segs.append({"who": "narrator", "kind": "heading", "text": h.rstrip(".") + "."})
            recent, last_two, prev_was_dialogue, subject = [], [], False, None
            for p in s["paras"]:
                lab = re.match(r"([A-Z][A-Z .’'-]{1,24}):\s+(.+)", p)
                if lab and lab.group(1).strip() not in ("PART", "ACT"):
                    who = lab.group(1).strip().title()
                    labels[who] += 1
                    stats["quoted"] += 1; stats["placed_label"] += 1; lines[who] += 1
                    segs.append({"who": who, "kind": "line", "text": lab.group(2), "how": "label"})
                    continue
                parts = split_quotes(p)
                has_q = any(q for q, _ in parts)
                beat = " ".join(x for q, x in parts if not q)
                # mentions in narration keep the scene's cast warm
                for n in known:
                    if re.search(r"\b" + re.escape(n.split()[0]) + r"\b", beat):
                        recent = [x for x in recent if x != n] + [n]
                speaker, how = None, None
                if has_q:
                    c = [canon(x) for x in candidates(beat)]
                    c = [x for x in c if x in known]
                    if c:
                        speaker, how = c[0], "tag"
                    elif re.search(r"\bI\s+(?:[a-z]+ly\s+)?(?:" + VERBS + r")\b|\b(?:" + VERBS + r")\s+I\b", beat):
                        speaker, how = reader, "first-person"
                    else:
                        pm = re.search(r"\b(he|she)\s+(?:[a-z]+ly\s+)?(?:" + VERBS + r")\b", beat, re.I)
                        if pm:
                            g = "male" if pm.group(1).lower() == "he" else "female"
                            pick = [x for x in reversed(recent) if gender.get(x) == g and x != reader]
                            speaker, how = (pick[0], "pronoun") if pick else (GENERIC[g], "pronoun-generic")
                        if not speaker:
                            lead = re.match(r"\W*(" + NAME + r")", beat or "")
                            if lead and canon(lead.group(1)) in known:
                                speaker, how = canon(lead.group(1)), "beat"
                        if not speaker and prev_was_dialogue and len(last_two) == 2:
                            speaker, how = last_two[0], "alternation"
                        if not speaker and not prev_was_dialogue and subject and subject != reader:
                            speaker, how = subject, "subject"
                    if speaker:
                        last_two = [x for x in last_two if x != speaker][-1:] + [speaker]
                        recent = [x for x in recent if x != speaker] + [speaker]
                prev_was_dialogue = has_q
                if not has_q:
                    lead = re.match(r"\W*(" + NAME + r")", p)
                    subject = canon(lead.group(1)) if lead and canon(lead.group(1)) in known else None
                for q, x in parts:
                    if q:
                        who = speaker or reader
                        stats["quoted"] += 1; stats["placed_" + (how or "unplaced")] += 1
                        if speaker and speaker != reader: lines[speaker] += 1
                        segs.append({"who": who, "kind": "line", "text": x, "how": how or "unplaced"})
                    else:
                        segs.append({"who": reader, "kind": "narration", "text": x})
        # merge consecutive same-voice narration into requests up to SEG_MAX, split long ones at sentences
        merged = []
        for sg in segs:
            pieces = [sg["text"]]
            if len(sg["text"]) > SEG_MAX:
                pieces, buf = [], ""
                for sent in re.split(r"(?<=[.!?…])\s+", sg["text"]):
                    if buf and len(buf) + len(sent) + 1 > SEG_MAX:
                        pieces.append(buf); buf = sent
                    else:
                        buf = (buf + " " + sent).strip()
                if buf: pieces.append(buf)
            for pc in pieces:
                if (merged and sg["kind"] == "narration" and merged[-1]["kind"] == "narration"
                        and merged[-1]["who"] == sg["who"] and len(merged[-1]["text"]) + len(pc) + 1 <= SEG_MAX):
                    merged[-1]["text"] += " " + pc
                else:
                    merged.append(dict(sg, text=pc))
        script.append({"episode": ei, "title": title, "chars": sum(len(x["text"]) for x in merged), "segments": merged})

    # -- cast: voices by gender, the lead roles first, no two leads share a voice
    narrator_voice = narrator_default
    used = {narrator_voice, ANNOUNCER}
    cast = {"narrator": narrator_voice, "announcer": ANNOUNCER}
    readers = {sg["who"] for e in script for sg in e["segments"]} - {"narrator", "announcer"}
    leads = sorted((n for n in readers if lines[n] >= 3 or n in pov_names), key=lambda n: -lines[n])
    if slug == "the-dancing-plague" and "Elena" in leads:
        cast["Elena"] = narrator_voice   # the anchor POV is the woman who narrates
        leads.remove("Elena")
    for n in leads:
        g = gender.get(n, "unknown")
        pool = POOL.get(g, POOL["unknown"]) if g != "unknown" else POOL["male"] + POOL["female"]
        free = [v for v in pool if v not in used]
        v = free[0] if free else min(pool, key=lambda x: sum(1 for c in cast.values() if c == x))
        cast[n] = v; used.add(v)
    minor = {}
    for g in ("male", "female", "unknown"):
        free = [v for v in POOL[g] + POOL["unknown"] if v not in used]
        minor[g] = free[0] if free else POOL[g][-1]
    for n in readers:
        if n not in cast:
            cast[n] = minor[gender.get(n, "unknown")]
    meta = {n: {"voice": v, "gender": gender.get(n, "-"), "lines": lines.get(n, 0)} for n, v in cast.items()}
    d = OUT / slug
    d.mkdir(parents=True, exist_ok=True)
    (d / "script.json").write_text(json.dumps(script, ensure_ascii=False, indent=1), encoding="utf-8")
    (d / "cast.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return slug, script, meta, stats


def main(argv):
    paths = [BOOKS / (a if a.endswith(".epub") else a + ".epub") for a in argv] or sorted(BOOKS.glob("*.epub"))
    rep = ["# Radio serial — scripts built from the novels", "",
           "OWNER = the operator's own voice (needs a Creator plan or above). Every other name is a stock ElevenLabs voice.", ""]
    total = 0
    for p in paths:
        slug, script, meta, st = build(p)
        chars = sum(e["chars"] for e in script); total += chars
        q = st["quoted"] or 1
        rep += [f"## {slug}", f"- {len(script)} episodes, {chars:,} characters to voice, avg {chars // max(len(script),1):,} per episode",
                f"- quoted lines: {st['quoted']}; placed by tag {st['placed_tag']}, pronoun {st['placed_pronoun']}, "
                f"name-beat {st['placed_beat']}, first person {st['placed_first-person']}, alternation {st['placed_alternation']}, "
                f"scene subject {st['placed_subject']}, speaker label {st['placed_label']}, unnamed he/she {st['placed_pronoun-generic']}, "
                f"left with the narrator {st['placed_unplaced']} ({100*st['placed_unplaced']//q}%)",
                "- cast: " + "; ".join(f"{n} → {m['voice']}" + (f" ({m['lines']} lines)" if m['lines'] else "")
                                       for n, m in sorted(meta.items(), key=lambda kv: -kv[1]['lines'])[:16]), ""]
    rep.append(f"**All books: {total:,} characters.**")
    (OUT / "REPORT.md").write_text("\n".join(rep), encoding="utf-8")
    print("\n".join(rep))


if __name__ == "__main__":
    main(sys.argv[1:])
