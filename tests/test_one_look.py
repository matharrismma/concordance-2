"""ONE LOOK (2026-12-08: the owner agreed to the UX review's decision 5, the desk's tokens on every page, page by
page). site/look.css holds the desk's tokens once; a page takes the look by linking it and naming its tokens. These
tests keep the tokens in one place and keep the pages not yet on it named, with why, so the rest is visible work."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
LOOK = (SITE / "look.css").read_text(encoding="utf-8")
TOKENS = {"bg", "panel", "ink", "soft", "faint", "line", "accent", "accent-ink", "chip", "holds", "broken", "partial",
          "incomplete", "help", "serif", "sans", "mono"}

# Pages that do not link look.css yet, each with why. A page leaves this list when it takes the look.
NOT_YET = {
    "desk.html": "the source of the tokens: it carries them inline, and test_the_desk_and_look_css_agree holds them equal",
    "theories.html": "box-owned (tools/harness.py): the hive rewrites it daily from tools/theory_map.py, which carries"
                     " the look (test_the_drawings_keep_their_plate...); this committed copy is an older snapshot",
    "tv.html": "the .tv face (family and entertainment): the review keeps it apart from the desk",
    "helm.html": "the operator's panel, not a reader's page",
    "index.html": "the last landing home_for falls back to, served only with no console.html and no desk",
}


def _blocks(text):
    """The :root token blocks of a stylesheet: {selector: {name: value}}, light first."""
    out = {}
    text = re.sub(r'/\*.*?\*/', "", text, flags=re.S)
    for m in re.finditer(r'(:root[^{]*)\{([^{}]*)\}', text):
        out.setdefault(m.group(1).strip(), {}).update(
            {k: v.strip() for k, v in re.findall(r'--([\w-]+)\s*:\s*([^;]+);', m.group(2))})
    return out


def test_the_desk_and_look_css_agree():
    desk = (SITE / "desk.html").read_text(encoding="utf-8")
    desk_css = desk[desk.index("<style>"):desk.index("</style>")]
    look, mine = _blocks(LOOK), _blocks(desk_css)
    assert set(look) == {":root", ":root:not([data-theme=light])", ":root[data-theme=dark]"}, look.keys()
    for sel, tokens in look.items():
        assert {"bg", "ink", "accent", "accent-ink"} <= set(tokens), sel
        assert mine.get(sel) == tokens, f"desk.html and look.css differ at {sel}"


def test_every_page_takes_the_look_or_is_named_with_why():
    missing = sorted(p.name for p in SITE.glob("*.html")
                     if 'href="/look.css"' not in p.read_text(encoding="utf-8") and p.name not in NOT_YET)
    assert not missing, f"pages with neither the look nor a reason in NOT_YET: {missing}"
    stale = sorted(n for n in NOT_YET if not (SITE / n).exists())
    assert not stale, f"NOT_YET names pages that no longer ship: {stale}"
    done = sorted(n for n in NOT_YET if 'href="/look.css"' in (SITE / n).read_text(encoding="utf-8"))
    assert not done, f"these pages took the look; take them off NOT_YET: {done}"


def test_a_page_on_the_look_does_not_redefine_its_tokens():
    """A page that links look.css and then sets --accent (or any token) in its own :root would quietly fork the look
    again. Its own names (--void, --ot, ...) may stay, pointed at the tokens or kept for what only it draws."""
    forks = []
    for p in sorted(SITE.glob("*.html")):
        s = p.read_text(encoding="utf-8")
        if 'href="/look.css"' not in s:
            continue
        head = s[:s.index('href="/look.css"')]
        assert "<style" not in head, f"{p.name}: look.css must come before the page's own style"
        css = "".join(re.findall(r'<style[^>]*>(.*?)</style>', s, re.S))
        for sel, tokens in _blocks(css).items():
            clash = sorted(set(tokens) & TOKENS)
            if clash:
                forks.append(f"{p.name} {sel}: {clash}")
    assert not forks, forks


def test_a_page_on_the_look_fetches_no_outside_fonts():
    """The look's fonts are served from /fonts; a page on it asks no font host for anything."""
    for p in sorted(SITE.glob("*.html")):
        s = p.read_text(encoding="utf-8")
        if 'href="/look.css"' in s:
            assert "fonts.googleapis.com" not in s and "fonts.gstatic.com" not in s, p.name


def test_the_look_is_carried_offline_and_its_fonts_ship():
    sw = (SITE / "sw.js").read_text(encoding="utf-8")
    core = sw[sw.index("const CORE"):sw.index("];", sw.index("const CORE"))]
    assert "'/look.css'" in core
    for src in re.findall(r'url\((/fonts/[^)]+)\)', LOOK):
        assert (SITE / src.lstrip("/")).exists(), src


def _local_assets(text):
    """Every script and stylesheet a page loads from this site, as the path the worker sees."""
    found = set()
    for tag in re.findall(r"<script\b[^>]*>", text):
        m = re.search(r"""\bsrc=["']?([^"'\s>]+)""", tag)
        if m:
            found.add(m.group(1))
    for tag in re.findall(r"<link\b[^>]*>", text):
        if "stylesheet" in tag:
            m = re.search(r"""\bhref=["']?([^"'\s>]+)""", tag)
            if m:
                found.add(m.group(1))
    out = set()
    for src in found:
        src = src.split("?")[0].split("#")[0]
        if src.startswith(("http:", "https:", "//", "data:", "/vendor/")):
            continue
        path = "/" + src.lstrip("./").lstrip("/")
        if (SITE / path.lstrip("/")).is_file():
            out.add(path)
    return out


def test_every_script_and_stylesheet_a_page_loads_is_asked_of_the_network_first():
    """2026-12-08, the first load after the one bar shipped: the page came fresh with its menu gone and shell.js came
    stale from the worker's cache without the rooms, so that load had no links but the bar. A file that decides what a
    page does or shows must be network-first (sw.js SHELL), with the cached copy for no network. The engine's own
    pages (card, seal) count too."""
    sw = (SITE / "sw.js").read_text(encoding="utf-8")
    shell = set(re.findall(r"'(/[^']+)'", sw[sw.index("const SHELL"):sw.index("];", sw.index("const SHELL"))]))
    loaded = {}
    sources = list(SITE.glob("*.html")) + [ROOT / "src" / "concordance" / "web" / "pages.py"]
    for p in sources:
        for a in _local_assets(p.read_text(encoding="utf-8", errors="replace").replace('\\"', '"')):
            loaded.setdefault(a, p.name)
    assert {"/shell.js", "/look.css"} <= set(loaded), sorted(loaded)
    stale = {a: page for a, page in loaded.items() if a not in shell}
    assert not stale, f"loaded by a page but served stale-while-revalidate: {stale}"


def test_the_shell_travels_offline():
    sw = (SITE / "sw.js").read_text(encoding="utf-8")
    core = sw[sw.index("const CORE"):sw.index("];", sw.index("const CORE"))]
    assert "'/shell.js'" in core, "the pages' only links are drawn by shell.js; offline they need it"


def test_styles_css_names_the_look_and_redefines_none_of_it():
    """styles.css was the dark gold theme of July, and it set --bg, --ink, --accent, --line, --panel and --serif to
    gold-on-void values. It now keeps its legacy names (--gold, --dim, --pass, ...) pointed at the look's tokens,
    so the pages that use it (live, coach, and the engine's card, seal and badge pages) take the look."""
    css = (SITE / "styles.css").read_text(encoding="utf-8")
    root = re.sub(r"/\*.*?\*/", "", css[css.index(":root"):css.index("}", css.index(":root"))], flags=re.S)
    defined = set(re.findall(r"--([a-z0-9-]+)\s*:", root))
    assert defined and not (defined & TOKENS), sorted(defined & TOKENS)
    assert "201,162,74" not in css and "#c9a24a" not in css.lower()


def test_the_engines_own_pages_link_the_look_before_styles_css():
    import sys
    sys.path.insert(0, str(ROOT / "src"))
    from concordance.web import pages
    head = pages._HEAD
    assert head.index("/look.css") < head.index("/styles.css")
    live = (SITE / "live.html").read_text(encoding="utf-8")
    assert live.index("/look.css") < live.index("/styles.css")


def test_the_graph_draws_in_the_pages_own_light_or_dark():
    """graph.js drew every view "dark", on the dark map and the dark gold card pages. Once those pages follow the
    reader, a light page would get light labels on light. Each view now takes the page's theme and redraws when the
    shell's toggle or the system setting changes it."""
    js = (SITE / "graph.js").read_text(encoding="utf-8")
    assert 'new View(cv, "dark")' not in js and "new View(cv, pageTheme())" in js
    assert 'attributeFilter: ["data-theme"]' in js and "prefers-color-scheme: dark" in js
    page = (SITE / "map.html").read_text(encoding="utf-8")
    assert 'tok("--ink"' in page and 'attributeFilter:["data-theme"]' in page


def test_the_drawings_keep_their_plate_and_their_generators_carry_the_look():
    """The atlas, completeness, the torus and the Floor are written by tools/ generators (the Floor daily, on the box). Their pages took the look by
    the same edit as their generators (made before and after from the same seeds, the difference applied to the
    page), so the next regeneration keeps it. The drawings stay on their own night plate: the figure is not the page."""
    gens = {"explore.html": "atlas_explore.py", "completeness.html": "completeness_view.py", "torus.html": "torus_map.py",
            "theories.html": "theory_map.py"}   # theories.html itself is box-owned: its generator is what carries the look
    for page, gen in gens.items():
        src = (SITE.parent / "tools" / gen).read_text(encoding="utf-8")
        assert '<link rel="stylesheet" href="/look.css">' in src, gen
        assert "--bg:" not in src and "--ink:#" not in src and "color-scheme:dark" not in src, gen
    assert "fill:'#0f0d09'" in (SITE / "explore.html").read_text(encoding="utf-8")
    assert 'fill="#0f0d09"' in (SITE / "completeness.html").read_text(encoding="utf-8")
    assert "radial-gradient(120% 120% at 50% 35%,#151209" in (SITE / "torus.html").read_text(encoding="utf-8")
    floor = (SITE.parent / "tools" / "theory_map.py").read_text(encoding="utf-8")
    assert floor.count('<rect width="100%" height="100%" fill="#12100c"/>') == 2 and "background:#12100c" not in floor
