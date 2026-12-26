"""Site test — the front door's files exist and call the right endpoints.

Lightweight (no live server — the integrated server is exercised in dev via
`python -m concordance serve`; the dispatcher is covered by test_api). Guards that the
site is present, named, positioned, wired to the API, and honestly links to the witness.
Runnable with `pytest` OR `python tests/test_site.py`.
"""
from __future__ import annotations

import sys
import re
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
SITE = _ROOT / "site"


def test_site_files_exist():
    for f in ("index.html", "proof.html", "styles.css"):
        assert (SITE / f).is_file(), f"missing site file: {f}"


def test_index_named_positioned_and_wired():
    """The landing is now the conversation itself, not a product page — but the principles it
    had to satisfy are unchanged: it names itself, states its positioning, calls the engine,
    and never hides the witness. The interactive demo moved to /check.html (below)."""
    t = (SITE / "index.html").read_text(encoding="utf-8")
    assert "Narrow" in t and "narrowing the possibilities" in t, "name + positioning"
    assert "/ask" in t, "the landing must call the engine — it IS the conversation"
    assert "narrowhighway.org" in t, "honest link to the witness — not hiding"
    assert "narrowhighway.org" in t and "Christ" in t, "surface-aware: name the foundation on .org"


def test_identity_line_is_one_source():
    """THE REFRAME (Matt, 2026-08-06: "Deterministic verification engine. We need to reframe and
    reorganize."). What the engine IS is defined ONCE — branding.IDENTITY_LINE — and surfaced
    verbatim on every face a person reads it on, so the identity can never rot back into the buried,
    per-page paraphrases it was before (it lived in a hidden span and a footer, not a headline).
    The agent-facing descriptors state the SAME identity in machine register — verified here by the
    two load-bearing claims, not the exact wording: it is a *verification* engine, and there is *no
    model in the loop*."""
    import sys as _sys
    _sys.path.insert(0, str(_ROOT / "src"))
    from concordance import branding
    anchor = branding.IDENTITY_LINE
    # RECALIBRATED 2026-09-19: the identity leads with what the thing IS — a deterministic MODEL OF
    # REALITY — not one faculty ("verification engine"). Verification is the entry, not the whole name.
    assert anchor == "A deterministic model of reality.", anchor
    # the long-form identity is BUILT from the line — the single source is internally consistent
    assert branding.SECULAR_IDENTITY.startswith(anchor), "SECULAR_IDENTITY must open with the line"
    # every human-read SECULAR surface carries the exact line — one source, no drift. The .com face
    # is com.html (the surface sort, 2026-09-01): the model-of-reality identity lives on the secular
    # landing, not the witness desk (index.html), which names the Rock in its own language instead.
    for rel in ("site/com.html", "site/live.html", "site/llms.txt"):
        t = (_ROOT / rel).read_text(encoding="utf-8")
        assert anchor in t, f"{rel} does not surface the identity line verbatim"
    # the agent descriptors say the same thing in machine-register — two load-bearing claims (the exact
    # human wording is not): it does deterministic verification, and there is NO LLM in the loop. "model"
    # is reserved for "model of reality" now, so the anti-generation guarantee says "no LLM" to disambiguate.
    # docs/registry/server.json was deleted 2026-10-16 (a duplicate of deploy/mcp-registry/server.json and
    # site/.well-known/mcp.json); the served descriptor and the connect page carry the framing.
    for rel in ("site/.well-known/mcp.json", "site/connect.html"):
        t = (_ROOT / rel).read_text(encoding="utf-8").lower()
        assert "deterministic verification" in t, f"{rel} lost the engine framing"
        assert "no llm in the loop" in t, f"{rel} lost the 'no LLM in the loop' guarantee"


def test_the_name_is_one_source_and_reaches_both_faces():
    """THE NAME (Matt, 2026-09-22: "That's the name. Witness."). Like the identity line and the
    foundation, the coach's name is defined ONCE — branding.COACH_NAME — and is the SAME under both
    faces (only its depth of meaning differs). The name is true because the guard makes it a *faithful*
    witness by construction: it testifies to what it found, verbatim and cited, and never bluffs. This
    pins it so the name cannot silently fork per surface, and proves the voice actually says it."""
    import sys as _sys
    _sys.path.insert(0, str(_ROOT / "src"))
    from concordance import branding
    assert branding.COACH_NAME == "Witness", branding.COACH_NAME
    # ONE name — the surface never changes it (the foundation is the same under both faces).
    assert branding.name_for("witness") == "Witness"
    assert branding.name_for("secular") == "Witness"
    # the VOICE names itself — both personas open by giving the name, so a person hears who is speaking.
    assert branding.SECULAR_PERSONA.startswith("I'm Witness"), "the secular voice must name itself"
    assert branding.WITNESS_PERSONA.startswith("I'm Witness"), "the witness voice must name itself"


def test_every_page_offers_a_way_home():
    """One identical home control, injected everywhere, so it cannot drift per page."""
    # mesh.html is THE HIDDEN discovery surface (the Fellowship Mesh / "The Way"). It must NOT carry
    # the shared home control, because that control injects the nav + Ctrl-K palette — which would
    # advertise a page that is meant to be found only when the agent reveals it (Matthew 7:7). It
    # carries its own minimal brand-home link instead, and the flock is protected by the confession
    # gate, not by nav-hiding alone.
    # live.html is the austere .org "under the hood" ledger — like mesh.html it carries its own
    # minimal home link, not the shared nav/palette control (which would clutter the calm feed).
    # Self-contained surfaces that carry their OWN nav, not the shared home control: the efficiency
    # front door and its confession/lobby (checkit/about/halls — the .com door leads with the working
    # tool, no shared nav by design, per the Domain Sort), the offline instrument apps (golf/grappling),
    # and the operator/sovereign/pastoral surfaces (playbook/plow/profile/situations). Declared here
    # rather than each carrying nh-home.js — the same treatment mesh.html/live.html already get.
    # verifier.html is the .com MVP LANDING (Matt, 2026-11-19), served at / on the reach face. It IS
    # home, and the spine deliberately gives the reach face no nav at all, so it carries no shared
    # home control by design — the same standing com.html has.
    hidden = {"verifier.html",
              "live.html", "checkit.html", "about.html", "halls.html", "golf.html",
              "grappling.html", "music.html", "provision.html", "wisdom.html", "workshop.html",
              "coach.html", "tv.html", "playbook.html", "plow.html", "profile.html", "situations.html",
              "steward.html",
              # com.html is the .com secular LANDING (surface sort, 2026-09-01): it IS home and carries
              # its own nav, not the shared desk control. systems.html/prophecy.html/map.html are
              # self-contained surfaces with their own nav (map.html is in the Ctrl-K palette).
              "com.html", "systems.html", "prophecy.html", "map.html",
              # sky.html is the full-viewport sky (a canvas you fly through), linked from map.html and the palette.
              "sky.html",
              # the reading surfaces carry their own E-Ink brand-home link, not the shared nh-home.js:
              # books.html (the Library / reading room), parable.html (the WALK door's parable), both
              # reached from the Console footer / direct URL, and reader.html (the tortoise source-reader).
              "books.html", "parable.html", "reader.html", "crossrefs.html",
              # serial.html (the novels read aloud, 2026-12-19) carries the same brand-home link as books.html.
              "serial.html",
              # family.html (the family tree, 2026-12-26): the shell's bar carries its way home.
              "family.html",
              # harmony.html + timeline.html are self-contained scripture study surfaces with their
              # own nav (modeled on prophecy.html), reached from the Bible study-desk nav (bible.html),
              # not the shared witness home control.
              "harmony.html", "timeline.html",
              # gateway.html — the .com Gateway product surface ("private in, verified out"), its own
              # nav, reached from com.html's receipt section, not the shared witness home control.
              "gateway.html",
              # fellowship.html — the .org social hall (study groups + the commons + the confession-gated
              # mesh), its own nav, reached from the witness desk door and profile.html, not the shared control.
              "fellowship.html",
              # the Atlas visualization family (tools/atlas_explore.py + the torus/completeness generators) —
              # full-viewport generated SVG surfaces that carry their OWN minimal home link (a target=_top
              # "← narrowhighway.com"), not the shared witness desk control which would fight the canvas.
              # explore.html is the ONE interactive Atlas (also in the Ctrl-K palette); its six single-view
              # statics were retired 2026-10-16 (issue #16) into its ?view= layouts — see api._RETIRED.
              "explore.html", "completeness.html", "torus.html",
              # reader.html (the tortoise reader) carries its own minimal home link, not the shared
              # nh-home.js; concordance.html is the LIVE .com front door served at / by home_for()
              # (2026-09-21), reached as the domain root, not via nh-home.js.
              "concordance.html",
              # THE UNIFIED HERO (2026-10-11): console.html carries its own brand-home link (href="/"),
              # not the shared nh-home.js; it is served at / by home_for() on both faces. helm.html is
              # the operator console with its own home control. (keep.html, once listed here, is gone:
              # /keep* is answered by api._keep with the Bridge shell — issue #20, 2026-10-16.)
              "console.html", "helm.html",
              # bank.html — the statement bank, read aloud and talked through (2026-12-16). Its own home link; the
              # bank is box-side only and seeded per node, so the page is reached by direct URL until it is.
              "bank.html"}
    dead = sorted(n for n in hidden if not (SITE / n).exists())
    assert not dead, f"hidden names pages that no longer ship — drop them: {dead}"
    missing = [f.name for f in SITE.glob("*.html")
               if f.name != "index.html" and f.name not in hidden
               and "nh-home.js" not in f.read_text(encoding="utf-8")]
    assert not missing, f"pages with no way home: {missing}"


def test_cli_entrypoint_importable():
    sys.path.insert(0, str(_ROOT / "src"))
    import concordance.__main__ as m
    assert hasattr(m, "main")


# ── the tools have to actually be reachable ─────────────────────────────────────────────────

def _palette():
    """Every entry in the Ctrl-K list: (href, name)."""
    js = (SITE / "nh-tools.js").read_text(encoding="utf-8")
    return re.findall(r"\{ h: '([^']+)',\s*n: '([^']+)'", js)


def test_every_tool_in_the_palette_exists():
    """A list that points at a page which is not there is worse than no list."""
    for href, name in _palette():
        if href == "/":
            continue
        # a palette entry may be a DEEP link (/corpus.html?section=drawers) — the page has to
        # exist, the query does not name a file
        page = href.split("?")[0].split("#")[0]
        assert (SITE / page.lstrip("/")).exists(), f"{name!r} points at a missing page: {href}"


def test_the_palette_never_offers_a_page_that_is_not_public():
    """/keep.html is the operator's sign-in door (answered by api._keep; no file ships): noindex. Listing it would
    hand every visitor a door that opens onto nothing — or worse, onto something private."""
    for href, name in _palette():
        assert "keep.html" not in href, f"{name!r} exposes the operator surface"


def test_the_palette_reaches_every_public_page():
    """Anything shipped in site/ should be findable, or deliberately excluded with a reason
    written in nh-tools.js. Silence is how a page becomes unreachable without anyone noticing."""
    listed = {h.lstrip("/") for h, _n in _palette()}
    # documented exclusions — see the comment above TOOLS in nh-tools.js. mesh.html is the HIDDEN
    # discovery surface: never in the palette (the whole point is that it is found, not advertised —
    # Matthew 13:44), served but revealing nothing until the agent opens it and confession is made.
    # (keep.html / ask.html / encyclopedia.html were excused here after they were gone — a server door
    # with no file, and two api._RETIRED 301s. A name here must ship; the guard below holds it.)
    excused = {"index.html", "live.html",
               # self-contained surfaces, reached by direct URL / their own nav, not the palette: the
               # efficiency front door + confession + lobby, the offline instruments, the operator pages
               "checkit.html", "about.html", "halls.html", "golf.html", "grappling.html",
               "coach.html", "tv.html", "music.html", "provision.html", "wisdom.html", "workshop.html", "playbook.html", "plow.html", "profile.html", "situations.html",
               # steward.html is reached the same way — a direct link from the chat's steward branch
               # (ask.py's "Open the Steward" resource), not the palette.
               "steward.html",
               # com.html is the .com bare homepage (served at "/"), like index.html; systems.html is the
               # operator dashboard and prophecy.html a direct-URL surface — reached by URL, not the palette.
               "com.html", "systems.html", "prophecy.html",
               # harmony.html + timeline.html — study aids reached from the Bible study-desk nav
               # (bible.html), a direct nav like prophecy.html, deliberately off the Ctrl-K palette.
               "harmony.html", "timeline.html",
               # gateway.html — the .com Gateway, reached from com.html's receipt section, not the palette.
               "gateway.html",
               # fellowship.html — the .org social hall, reached from the witness desk door + profile.html.
               "fellowship.html",
               # the Atlas visualization family: explore.html (the ONE interactive Atlas) IS in the palette;
               # torus/completeness are its generated shape views, reached from com.html, not separate
               # palette entries. The six single-view statics (one per explore.html layout) were retired
               # 2026-10-16 (issue #16) into explore.html's ?view= layouts — api._RETIRED 301s each to its view.
               "completeness.html", "torus.html",
               # reader.html — the tortoise reader, reached from search "read it" buttons / ?find=, a
               # contextual reader, not the nav.
               "reader.html",
               # books.html (the Library / reading room) + parable.html (the WALK door's parable) — reached
               # from the Console footer / the WALK flow / direct URL; crossrefs.html — a reference surface.
               "books.html", "parable.html", "crossrefs.html",
               # concordance.html — the LIVE .com front door, served at / on the secular surface by
               # home_for() (Matt, 2026-09-21: "make it the front door"). A human reaches it as the domain
               # root, never a /concordance.html <a href> — the same surface-routing excuse as com.html.
               "concordance.html",
               # console.html — THE UNIFIED HERO, served at / by home_for() on both faces (2026-10-11);
               # helm.html — THE HELM, the operator's panel. Reached by surface routing /
               # redirect (and by /keep* and /bridge*, its older doors), never by the palette.
               "console.html", "helm.html",
               # verifier.html — the .com MVP landing, served at / on the reach face by home_for()
               # (2026-11-19 to 2026-12-07; since then the desk is, and this is its fallback). Never a
               # /verifier.html <a href>: the same surface-routing excuse as com.html and console.html.
               "verifier.html",
               # bank.html — the statement bank, read aloud and talked through; the bank is box-side and seeded
               # per node, so the page is reached by direct URL until a node holds one, not the palette.
               "bank.html"}
    dead = sorted(n for n in excused if not (SITE / n).exists())
    assert not dead, f"excused names pages that no longer ship — drop them: {dead}"
    unreachable = sorted(
        p.name for p in SITE.glob("*.html") if p.name not in listed and p.name not in excused)
    assert not unreachable, f"no way to reach: {unreachable} (list them or excuse them by name)"


def test_the_palette_is_on_every_page_that_has_the_home_control():
    """Reachable from where you are standing, not only from the landing."""
    for p in SITE.glob("*.html"):
        t = p.read_text(encoding="utf-8")
        if "nh-home.js" in t:
            assert "nh-tools.js" in t, f"{p.name} can go home but cannot reach the tools"


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print(f"  ok  {fn.__name__}")
    print(f"\n{len(fns)} site tests passed — the front door is built, named, and wired.")
