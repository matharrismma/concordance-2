"""ONE BAR (2026-12-08: the owner agreed to the UX review's decision 3, retire each page's own menu and keep
only the shell bar). Eleven pages drew a menu of their own under the shell's five doors, and the menus
disagreed: one page was "Signposts" on three of them and "Prophecy" on three others, /#verify opened the
home, and /plow answered JSON. Their links now live in one place, shell.js ROOMS, drawn as a second row on
the pages inside that door. These tests keep it one place."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
SHELL = (SITE / "shell.js").read_text(encoding="utf-8")

# A <nav> that is not a menu of pages. Each is named with why.
NOT_A_MENU = {
    # in-page tab strips: CONTROLS that switch the view on the page, not routes (CLOSED_STYLE spares them too)
    ("golf.html", 'class="tabs"'), ("grappling.html", 'class="tabs"'), ("music.html", 'class="tabs"'),
    ("provision.html", 'class="tabs"'), ("wisdom.html", 'class="tabs"'),
    # index.html is the last landing home_for falls back to (served only with no console.html and no desk);
    # its door grid is the page's content, the five doors drawn as cards, and its top strip holds buttons
    ("index.html", 'class="top"'), ("index.html", 'id="desk"'),
}


def _rooms():
    """shell.js ROOMS, read as text: {door: [(label, href), ...]}."""
    block = SHELL[SHELL.index("var ROOMS = {"):]
    block = block[:block.index("\n  };")]
    out, door = {}, None
    for line in block.splitlines():
        m = re.match(r'\s*(\w+): \[', line)
        if m:
            door = m.group(1)
            out[door] = []
        m = re.search(r'label: "([^"]+)",\s*href: "([^"]+)"', line)
        if m:
            out[door].append((m.group(1), m.group(2)))
    return out


def _section_map():
    body = SHELL[SHELL.index("function activeSection()"):]
    body = body[:body.index("return map[p]")]
    return dict(re.findall(r'"(/[a-z0-9_-]+\.html)": "(\w+)"', body))


def test_no_page_carries_a_menu_of_its_own():
    menus = []
    for p in sorted(SITE.glob("*.html")):
        s = p.read_text(encoding="utf-8")
        if "/shell.js" not in s:
            continue
        for m in re.finditer(r'<nav\b([^>]*)>(.*?)</nav>', s, re.S):
            attrs = m.group(1)
            if any(p.name == page and mark in attrs for page, mark in NOT_A_MENU):
                continue
            menus.append(f"{p.name}: <nav{attrs}>")
    assert not menus, ("a page draws its own menu under the shell bar; put its links in shell.js ROOMS: "
                       + "; ".join(menus))


# the rooms that open the desk: Find's and Check's door pages are the desk's own rooms (the UX review's findings 5
# and 2). The desk holds every door, so it is in no door's section and draws no row of its own.
DESK_ROOMS = {"find": ("Search the keeping", "/desk.html#find"), "check": ("Bring a claim", "/desk.html#check")}


def test_every_room_is_a_page_that_ships_and_lives_behind_its_door():
    rooms, section = _rooms(), _section_map()
    assert set(rooms) == {"check", "find", "walk", "keep", "word"}, rooms.keys()
    for door, items in rooms.items():
        assert items, door
        for label, href in items:
            page = href.split("?")[0].split("#")[0]
            assert (SITE / page.lstrip("/")).exists(), f"{door}: {label} -> {href} does not ship"
            # a room is drawn on the pages of its door, so it must open a page of that door, or the row
            # would vanish under the reader's hand (The patterns is the one view of a find page, named here)
            if href != "/explore.html?view=strategy" and not href.startswith("/desk.html#"):
                assert section.get(page) == door, f"{label} ({page}) is not inside the {door} door"
    for door, first in DESK_ROOMS.items():
        assert rooms[door][0] == first, (door, rooms[door][0])


def test_each_page_of_a_door_with_rooms_is_one_of_its_rooms():
    """A page inside a door that has rooms but is not in the row would be a page with no way back to
    itself and no mark on the row; name it there or move it to another door. The halls' own rooms (golf,
    grappling, music, provision, systems) are reached from the halls, which is in the row."""
    rooms, section = _rooms(), _section_map()
    named = {href.split("?")[0] for items in rooms.values() for _, href in items}
    halls = {"/golf.html", "/grappling.html", "/music.html", "/provision.html", "/systems.html"}
    kept_apart = {"/" + n for n in UNLINKED}      # linked from nowhere on purpose, each named with why (below)
    loose = sorted(p for p, door in section.items()
                   if door in rooms and p not in named and p not in halls and p not in kept_apart)
    assert not loose, loose


def test_no_room_takes_a_hop_or_opens_json():
    """The two broken links the old menus carried, pinned shut: /#verify (the home, not a verifier) and
    /plow (the plow's JSON door, not its page)."""
    for _, href in [it for items in _rooms().values() for it in items]:
        assert href.startswith("/") and href.split("?")[0].split("#")[0].endswith(".html"), href
    assert 'href: "/#verify"' not in SHELL
    assert 'href: "/plow"' not in SHELL
    for p in SITE.glob("*.html"):
        s = p.read_text(encoding="utf-8")
        assert 'href="/#verify"' not in s and 'href="/plow"' not in s, p.name
    # the engine's card pages said the same; the desk opens its Check door at #check
    from concordance.web.api import render_card_html
    _, html = render_card_html("x", {"id": "x", "title": "x", "body": "x"})
    assert "/#verify" not in html and "/desk.html#check" in html


def test_a_closed_face_draws_no_rooms():
    """The reach face is closed (no nav, CLOSED_STYLE); the rooms row is drawn only where the doors are."""
    assert "if (!closed && ROOMS[sec])" in SHELL


# Links to a route the engine answers with JSON, kept on purpose: each shows the reader it is the machine's answer.
JSON_ON_PURPOSE = {
    ("about.html", "/identity"): "shown as the path, for agents: the engine's identity document",
    ("gateway.html", "/capabilities"): "the agent gateway's footer: the capability listing is what it points agents to",
    ("map.html", "/capabilities"): "the map's footer, beside systems: the listing the map is drawn from",
    ("helm.html", "/components"): "the operator's panel, shown as the path: the live computation it reads",
    ("proof.html", "/benchmarks"): "the evidence for '0 false positives', measured on the box",
    ("proof.html", "/seals"): "shown as the path: the seal ledger the sentence reports",
}


def test_a_link_never_sends_a_person_to_the_agents_json():
    """2026-12-08: the Walk page sent "the whole hand" and every subject to /deck/open, and the Workshop hall card to
    /workshop (an operator-only JSON queue that answers 403), the way /plow answered JSON before the one bar. A page
    link names a page; a route the engine answers with JSON is linked only where the page says so (JSON_ON_PURPOSE)."""
    import sys
    sys.path.insert(0, str(ROOT / "src"))
    from concordance.web import api
    json_paths = {r["path"] for r in api.ROUTES if r.get("api") and not r.get("serve")}
    assert "/deck/open" in json_paths and "/workshop" in json_paths
    pat = re.compile(r"""href=\\?["']?(/[^"'?#\s>\\]*)""")
    found, bad = set(), []
    for p in sorted(list(SITE.glob("*.html")) + list(SITE.glob("*.js"))):
        text = p.read_text(encoding="utf-8", errors="replace")
        for m in pat.finditer(text):
            if m.group(1) in json_paths:
                key = (p.name, m.group(1))
                found.add(key)
                if key not in JSON_ON_PURPOSE:
                    bad.append((p.name, text.count("\n", 0, m.start()) + 1, m.group(1)))
    assert not bad, f"page links that open the agents' JSON: {bad}"
    assert set(JSON_ON_PURPOSE) <= found, f"named on purpose but no longer linked: {set(JSON_ON_PURPOSE) - found}"


def test_the_walk_page_shows_no_raw_counts():
    """The UX review's finding 9: the Walk page, which a person in trouble may reach, read "354117 cards" beside each
    situation. The fullest hands still come first; the size of the shelf is not shown."""
    page = (SITE / "situations.html").read_text(encoding="utf-8")
    assert " cards</span>" not in page and "d.cards||0)+'" not in page
    assert "(b.cards||0)-(a.cards||0)" in page


# Pages that are linked from nowhere on purpose, each named with why. Everything else must be reached.
UNLINKED = {
    "helm.html": "the operator's panel (PLUMBING in docs/FIVE_DOORS_MAP.md), not a reader's page",
    "steward.html": "an operator instrument (PLUMBING in the five doors audit); an ask answer about a budget opens it",
    "index.html": "the last landing home_for falls back to; with the desk, / is the desk",
    "concordance.html": "the Check page's own address, kept for links that hold it and for its voice entry; its box "
                        "hands what is brought to the desk, the one box (the UX review's finding 2)",
}


def test_every_page_is_reached_or_named_with_why():
    """The UX review's finding 6: console, contact, gates, helm, live, reader, steward, theories, verifier and index were
    linked from nowhere. A page is reached when another page links it, when the bar names it (shell.js NAV or ROOMS,
    on .org), or when the engine names it as a door's page or view, which the desk draws in that door's room (the one
    way in on .com, whose bar carries no menu)."""
    import sys
    sys.path.insert(0, str(ROOT / "src"))
    from concordance import doors
    named = {item["href"] for d in doors.doors().values() for item in d["views"]}
    named |= {d["page"] for d in doors.doors().values()}
    named |= set(re.findall(r'href: "([^"]+)"', SHELL))
    named = {h.split("?")[0].split("#")[0] for h in named}
    texts = {p.name: p.read_text(encoding="utf-8", errors="replace") for p in SITE.glob("*.html")}
    loose = []
    for name in sorted(texts):
        link = re.compile(r'href="(?:(?:https://narrowhighway\.(?:com|org))?/)?' + re.escape(name) + r'[?#"]')
        if "/" + name in named or any(link.search(t) for other, t in texts.items() if other != name):
            continue
        if name not in UNLINKED:
            loose.append(name)
    assert not loose, f"pages linked from nowhere; link them or name them in UNLINKED with why: {loose}"
    stale = sorted(n for n in UNLINKED if n not in texts)
    assert not stale, f"UNLINKED names pages that no longer ship: {stale}"
    # the contact page folds into a line on about.html (the five doors audit), and the desk's footer names both
    assert 'href="/contact.html"' in texts["about.html"]
    assert 'href="https://narrowhighway.org/about.html"' in texts["desk.html"] and 'href="/contact.html"' in texts["desk.html"]

def test_words_sent_to_the_home_are_asked_by_the_desk():
    """Pages send their reader to the home with words to look up (/?q=Genesis 1:1, /?q=hymns from the retired
    /hymns.html), as they did when the home searched the keeping (the Check page's "More on ..." did too, until its
    box went to the desk). Since the desk became the home (2026-12-08) those
    words were dropped. The desk asks them once, through its own box and privacy filter, and lets the address go."""
    import sys
    sys.path.insert(0, str(ROOT / "src"))
    from concordance.web import api
    assert api._RETIRED["/hymns.html"] == "/?q=hymns"
    senders = [p.name for p in SITE.glob("*.html") if "/?q=" in p.read_text(encoding="utf-8")]
    assert {"crossrefs.html", "reader.html"} <= set(senders), senders
    desk = (SITE / "desk.html").read_text(encoding="utf-8")
    body = desk[desk.index("function broughtInTheAddress()"):]
    body = body[:body.index("})();")]
    assert 'u.searchParams.get("q")' in body and 'u.searchParams.delete("q")' in body
    assert body.index("history.replaceState") < body.index("box.requestSubmit()")   # gone from the bar before it is asked
    assert desk.index("drawDoors();") < desk.index("function broughtInTheAddress()")  # asked once the page is ready


def test_the_check_page_hands_its_box_to_the_desk():
    """The UX review's finding 2: the Check page (concordance.html) read what was brought for itself, a claim, a verse,
    a question or a word, and called a route of its own for each, so the same words could be read one way there and
    another at the desk. The owner chose one box (2026-12-09): the page hands what is typed or spoken to the desk,
    which asks the engine's own router through its privacy filter. The words go by session storage, not the address;
    a ?q= deep link goes straight on."""
    page = (SITE / "concordance.html").read_text(encoding="utf-8")
    for gone in ("function discern(", "async function doClaim(", "async function doVerse(", "async function doWord(",
                 "async function doQuestion(", "async function doLearn(", 'api("/verify"', 'api("/ask"', "/search?q="):
        assert gone not in page, gone
    assert 'sessionStorage.setItem(HAND,raw);location.href="/desk.html";' in page and 'const HAND="nh-desk-bring";' in page
    assert 'location.replace("/desk.html?q="+encodeURIComponent(urlq))' in page
    assert "onFinal:function(t){document.getElementById(\"q\").value=t;open(t);}" in page    # the voice entry hands off too
    desk = (SITE / "desk.html").read_text(encoding="utf-8")
    body = desk[desk.index("function broughtInTheAddress()"):]
    body = body[:body.index("})();")]
    assert 'sessionStorage.getItem("nh-desk-bring")' in body and 'sessionStorage.removeItem("nh-desk-bring")' in body
    assert body.index('removeItem("nh-desk-bring")') < body.index("box.requestSubmit()")   # let go before it is asked


def test_who_we_are_is_the_page_itself_on_both_faces():
    """The desk's footer names who we are (2026-12-09). On .com, Caddy sends /about.html to /guarantees.html and on
    to /proof.html (a 1.0 retirement, deploy/Caddyfile), so a bare /about.html on the .com desk landed on "What we
    prove". The page is the witness face's own, so the desk links it there; it is the same page on .org."""
    caddy = (ROOT / "deploy" / "Caddyfile").read_text(encoding="utf-8")
    com = caddy[caddy.index("narrowhighway.com {"):]
    com = com[:com.index("\n}")]
    desk = (SITE / "desk.html").read_text(encoding="utf-8")
    if "redir /about.html " in com:
        assert 'href="/about.html"' not in desk
    assert '<a href="https://narrowhighway.org/about.html">Who we are</a>' in desk
