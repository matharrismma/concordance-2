/* shell.js — the one spine for every Narrow Highway surface.
 *
 * Include once, high in <head>, WITHOUT defer, so the theme is stamped before
 * first paint and the bar is built on DOMContentLoaded:
 *     <script src="/shell.js"></script>
 *
 * It renders a single consistent header (wordmark, canonical nav, the three-faces
 * switcher, a light/dark toggle) so all ~45 pages read as one building instead of
 * one-off rooms. It is self-contained: its own scoped styles (prefix .nhs-), its own
 * brand fonts, no dependency on any page's CSS variables. A page opts a section into
 * the "active" state with  <html data-nh-section="atlas">  (else it is inferred from
 * the path). Numbers marked  data-nh-count="verifiers.distinct_modules_total"  are
 * filled live from /capabilities so a count can never silently drift from the engine.
 *
 * Owning the spine in one file means the nav, the faces, and the theme are changed
 * once, here — not edited across 45 hand-authored files.
 */
(function () {
  "use strict";
  var THEME_KEY = "nh_theme"; // reuse the landing's existing key so a saved choice carries over

  /* --- 1. anti-FOUC: stamp a saved theme at parse time, before the body paints --- */
  try {
    var saved = localStorage.getItem(THEME_KEY);
    if (saved === "light" || saved === "dark") {
      document.documentElement.setAttribute("data-theme", saved);
    }
  } catch (e) {}

  /* --- the canonical spine. Links are absolute so they work from any surface. --- */
  /* THE FIVE DOORS (Matt, 2026-10-02: "I don't want 15 things. I want 1-5 amazing things.") —
     the spine shows the same five verbs on every page: Check · Find · Walk · Keep · Word.
     Everything else is a view inside one of them (docs/FIVE_DOORS_MAP.md, src/concordance/doors.py).
     domains/map/torus/… are the Atlas's own views, reachable inside Find, never siblings here. */
  /* Find opens the desk's Find room, the search of what is kept (the UX review's finding 5, 2026-12-08: it opened
     the formula Atlas). The Atlas and its drawings are still inside Find: the room links them, and on their pages
     this door is marked. */
  var NAV_REACH = [
    { k: "check", label: "Check", href: "/" },
    { k: "find",  label: "Find",  href: "/desk.html#find" },
    { k: "walk",  label: "Walk",  href: "/situations.html" },
    { k: "keep",  label: "Keep",  href: "/profile.html" },
    { k: "word",  label: "Word",  href: "https://narrowhighway.org/bible.html" }
  ];
  /* the witness face leads with the Word, and "Check" there is the auditor (the desk at / is Walk's
     front, not the .com box). ONE spine, one order per face — a page carries no nav of its own. */
  var NAV_WITNESS = [
    { k: "word",  label: "Word",  href: "/bible.html" },
    { k: "walk",  label: "Walk",  href: "/situations.html" },
    { k: "check", label: "Check", href: "/checkit.html" },
    { k: "find",  label: "Find",  href: "/desk.html#find" },
    { k: "keep",  label: "Keep",  href: "/profile.html" }
  ];
  var NAV = activeFace() === "witness" ? NAV_WITNESS : NAV_REACH;
  /* on .tv, / is the guide, so Check names the reach's own home (2026-12-10: it opened the guide) */
  if (activeFace() === "museum") NAV[0].href = "https://narrowhighway.com/";
  /* EACH DOOR'S ROOMS, ONCE (2026-12-08: the owner agreed to the UX review's decision 3, retire each page's own
     menu and keep only this bar). Eleven pages carried a menu of their own under this bar, with names that
     disagreed (Signposts and Prophecy for one page) and links that broke (/#verify opened the home; /plow is
     JSON). Their links live here now, one list per door, drawn as a second row on the pages inside that door
     (activeSection decides which). A closed face draws no row, as it draws no nav (see CLOSED_STYLE).
     Each row is its door's page, then the views the engine names for that door (concordance/doors.py DOOR_VIEWS,
     which the desk draws in the door's room); tests/test_five_doors.py holds the two equal. */
  var ROOMS = {
    check: [
      { label: "Bring a claim", href: "/desk.html#check" },
      { label: "Every number in a quote", href: "/checkit.html" },
      { label: "What we prove", href: "/proof.html" }
    ],
    find: [
      { label: "Search the library", href: "/desk.html#find" },
      { label: "The Atlas",     href: "/explore.html" },
      { label: "The map",       href: "/map.html" },
      { label: "The sky",       href: "/sky.html" },
      { label: "The land",      href: "/land.html" },
      { label: "The reading room", href: "/reader.html" },
      { label: "The library",   href: "/books.html" },
      { label: "The serial",    href: "/serial.html" },
      { label: "The channels",  href: "/tv.html" }
    ],
    word: [
      { label: "The Word",      href: "/bible.html" },
      { label: "Dictionary",    href: "/characters.html" },
      { label: "Wisdom",        href: "/wisdom.html" },
      { label: "The parables",  href: "/parable.html" },
      { label: "Prophecy",      href: "/prophecy.html" },
      { label: "Harmony",       href: "/harmony.html" },
      { label: "Timeline",      href: "/timeline.html" }
    ],
    walk: [
      { label: "Right now",     href: "/situations.html" },
      { label: "The way in",    href: "/way.html" },
      { label: "The village",   href: "/village.html" },
      { label: "The coach",     href: "/coach.html" },
      { label: "The halls",     href: "/halls.html" },
      { label: "The patterns",  href: "/explore.html?view=strategy" },
      { label: "The four gates", href: "/gates.html" }
    ],
    keep: [
      { label: "Your keeping",  href: "/profile.html" },
      { label: "The family tree", href: "/family.html" },
      { label: "Gather",        href: "/fellowship.html" }
    ]
  };
  var FACES = [
    { k: "reach",   label: "reach",   href: "https://narrowhighway.com" },
    { k: "witness", label: "witness", href: "https://narrowhighway.org" },
    { k: "museum",  label: "museum",  href: "https://narrowhighway.tv" }
  ];

  function activeSection() {
    var override = document.documentElement.getAttribute("data-nh-section");
    if (override) return override;
    var p = location.pathname.replace(/\/+$/, "") || "/";
    /* the .com home is Check's front; the .org home is the desk, which holds every door, so no one door is marked */
    if (p === "/" || p === "/index.html") return activeFace() === "reach" ? "check" : "";
    var map = {
      "/concordance.html": "check", "/checkit.html": "check", "/proof.html": "check", "/com.html": "other",
      "/connect.html": "other", "/gateway.html": "other", "/live.html": "other", "/completeness.html": "other",
      "/verifier.html": "other", "/gates.html": "walk",
      "/explore.html": "find", "/reader.html": "find", "/map.html": "find", "/sky.html": "find", "/land.html": "find", "/village.html": "walk", "/way.html": "walk", "/other.html": "other", "/theories.html": "other",
      "/torus.html": "other", "/tv.html": "find", "/books.html": "find", "/serial.html": "find",
      "/situations.html": "walk", "/coach.html": "walk", "/halls.html": "walk", "/golf.html": "walk",
      "/grappling.html": "walk", "/music.html": "walk", "/provision.html": "walk", "/systems.html": "walk",
      "/playbook.html": "other",
      "/profile.html": "keep", "/family.html": "keep", "/fellowship.html": "keep", "/workshop.html": "other", "/plow.html": "other",
      "/bible.html": "word", "/characters.html": "word", "/harmony.html": "word", "/timeline.html": "word",
      "/prophecy.html": "word", "/read.html": "other", "/wisdom.html": "word", "/parable.html": "word"
    };
    return map[p] || "";
  }
  function activeFace() {
    var h = location.hostname;
    if (/(^|\.)narrowhighway\.org$/.test(h)) return "witness";
    if (/(^|\.)narrowhighway\.tv$/.test(h))  return "museum";
    return "reach";
  }

  /* effective light/dark for the BAR itself — a page may be hard-coded to one theme
   * with no data-theme (e.g. the dark Map), so fall back to reading its body colour. */
  function effectiveDark() {
    var dt = document.documentElement.getAttribute("data-theme");
    if (dt === "dark") return true;
    if (dt === "light") return false;
    // a page whose frame and reading surface differ in tone can pin the bar explicitly
    var pin = document.documentElement.getAttribute("data-nh-bar");
    if (pin === "dark") return true;
    if (pin === "light") return false;
    try {
      var bg = getComputedStyle(document.body).backgroundColor || "";
      var m = bg.match(/rgba?\(([^)]+)\)/);
      if (m) {
        var p = m[1].split(",").map(parseFloat);
        var lum = 0.2126 * p[0] + 0.7152 * p[1] + 0.0722 * p[2];
        /* a body painted only with gradients reports transparent black: that says nothing about its tone */
        if (!isNaN(lum) && !(p.length > 3 && p[3] === 0)) return lum < 128;
      }
    } catch (e) {}
    return !!(window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches);
  }

  var STYLE =
  '@font-face{font-family:"NHSpectral";font-weight:600;font-display:swap;src:url(/fonts/spectral-600.woff2) format("woff2")}' +
  '@font-face{font-family:"NHPlex";font-weight:400;font-display:swap;src:url(/fonts/plexsans-400.woff2) format("woff2")}' +
  '@font-face{font-family:"NHPlex";font-weight:500;font-display:swap;src:url(/fonts/plexsans-500.woff2) format("woff2")}' +
  '@font-face{font-family:"NHMono";font-weight:500;font-display:swap;src:url(/fonts/plexmono-500.woff2) format("woff2")}' +
  /* the spine supersedes the old shared home button and the per-page wordmark; a page's
     section sub-nav (e.g. the scripture cluster) stays, but its duplicate brand is hidden */
  '#nh-home{display:none!important}' +
  'header.site .brand,header.bar .brand{display:none!important}' +
  '.nhs{position:sticky;top:0;z-index:9990;width:100%;-webkit-backdrop-filter:blur(9px);backdrop-filter:blur(9px);' +
    'background:var(--b-bg);border-bottom:1px solid var(--b-line);' +
    'font-family:"NHPlex",system-ui,-apple-system,"Segoe UI",sans-serif}' +
  '.nhs[data-mode="dark"]{--b-bg:rgba(11,14,19,.82);--b-solid:#0d1218;--b-ink:#aeb9c4;--b-brand:#eef2f6;--b-line:rgba(255,255,255,.09);--b-accent:#3bb6a3;--b-chip:rgba(255,255,255,.05)}' +
  '.nhs[data-mode="light"]{--b-bg:rgba(247,249,251,.88);--b-solid:#f4f6f9;--b-ink:#4c5763;--b-brand:#12161c;--b-line:rgba(16,22,28,.11);--b-accent:#0c6b5f;--b-chip:rgba(16,22,28,.03)}' +
  '.nhs-in{max-width:1180px;margin:0 auto;height:54px;display:flex;align-items:center;gap:1rem;' +
    'padding:0 clamp(1rem,3.5vw,2.4rem)}' +
  '.nhs-brand{display:flex;align-items:center;gap:.5rem;text-decoration:none;color:var(--b-brand);' +
    'font-family:"NHSpectral",Georgia,serif;font-weight:600;font-size:1.04rem;letter-spacing:-.01em;white-space:nowrap}' +
  '.nhs-mk{width:12px;height:12px;border:2px solid var(--b-accent);border-radius:50%;flex:0 0 auto}' +
  '.nhs-nav{display:flex;align-items:center;gap:1.2rem;margin-left:1.4rem;font-size:.88rem}' +
  '.nhs-link{color:var(--b-ink);text-decoration:none;white-space:nowrap;padding:.15rem 0;' +
    'border-bottom:2px solid transparent;transition:color .12s}' +
  '.nhs-link:hover{color:var(--b-accent)}' +
  '.nhs-link[aria-current]{color:var(--b-brand);border-bottom-color:var(--b-accent)}' +
  '.nhs-right{margin-left:auto;display:flex;align-items:center;gap:.7rem}' +
  '.nhs-faces{display:flex;gap:.15rem;padding:.18rem;border:1px solid var(--b-line);border-radius:999px;' +
    'font-family:"NHMono",ui-monospace,Menlo,monospace;font-size:.66rem;letter-spacing:.02em}' +
  '.nhs-face{color:var(--b-ink);text-decoration:none;padding:.2rem .55rem;border-radius:999px;line-height:1;transition:color .12s,background .12s}' +
  '.nhs-face:hover{color:var(--b-brand)}' +
  '.nhs-face[data-f="reach"][aria-current]{color:#fff;background:#3bb6a3}' +
  '.nhs-face[data-f="witness"][aria-current]{color:#12161c;background:#c9a24a}' +
  '.nhs-face[data-f="museum"][aria-current]{color:#fff;background:#8a7fd6}' +
  '.nhs-btn{font:inherit;color:var(--b-ink);background:var(--b-chip);border:1px solid var(--b-line);' +
    'border-radius:8px;width:32px;height:30px;display:grid;place-items:center;cursor:pointer;padding:0;transition:color .12s,border-color .12s}' +
  '.nhs-btn:hover{color:var(--b-accent);border-color:var(--b-accent)}' +
  /* the door's rooms: a second row under the bar, on the pages inside that door; it scrolls sideways on a phone */
  '.nhs-rooms{border-top:1px solid var(--b-line)}' +
  '.nhs-rooms-in{max-width:1180px;margin:0 auto;height:38px;display:flex;align-items:center;gap:1.15rem;' +
    'padding:0 clamp(1rem,3.5vw,2.4rem);overflow-x:auto;scrollbar-width:none;font-size:.8rem}' +
  '.nhs-rooms-in::-webkit-scrollbar{display:none}' +
  '.nhs-rooms a{color:var(--b-ink);text-decoration:none;white-space:nowrap;padding:.1rem 0;border-bottom:2px solid transparent}' +
  '.nhs-rooms a:hover{color:var(--b-accent)}' +
  '.nhs-rooms a[aria-current]{color:var(--b-brand);border-bottom-color:var(--b-accent)}' +
  '.nhs-rooms a:focus-visible{outline:2px solid var(--b-accent);outline-offset:2px}' +
  '.nhs-menu{display:none}' +
  '.nhs-panel{display:none}' +
  /* the reciprocal road — fills <div data-nh-road>; closes the reach/witness/museum loop from any face */
  '.nhs-road{padding:2.4rem clamp(1rem,4vw,2.2rem);border-top:1px solid var(--r-line);background:var(--r-bg)}' +
  '.nhs-road[data-mode="dark"]{--r-bg:#0d1218;--r-line:rgba(255,255,255,.09);--r-card:rgba(255,255,255,.03);--r-ink:#aeb9c4;--r-brand:#eef2f6;--r-mut:#8493a1}' +
  '.nhs-road[data-mode="light"]{--r-bg:#f4f6f9;--r-line:rgba(16,22,28,.1);--r-card:#ffffff;--r-ink:#4c5763;--r-brand:#12161c;--r-mut:#7c8894}' +
  '.nhs-road-in{max-width:1000px;margin:0 auto;font-family:"NHPlex",system-ui,sans-serif}' +
  '.nhr-head{font-family:"NHSpectral",Georgia,serif;font-size:clamp(1.3rem,3vw,1.7rem);color:var(--r-brand);margin:0 0 1.2rem;max-width:34ch;line-height:1.22}' +
  '.nhr-faces{display:grid;grid-template-columns:repeat(3,1fr);gap:.8rem}' +
  '@media(max-width:680px){.nhr-faces{grid-template-columns:1fr}}' +
  '.nhr-face{background:var(--r-card);border:1px solid var(--r-line);border-left:3px solid var(--r-line);border-radius:10px;padding:1rem 1.1rem;display:flex;flex-direction:column;text-decoration:none;color:inherit}' +
  'a.nhr-face{transition:transform .14s,border-color .14s,box-shadow .14s}a.nhr-face:hover{transform:translateY(-2px);box-shadow:0 16px 26px -20px rgba(0,0,0,.5)}' +
  '.nhr-step{font-family:"NHMono",ui-monospace,monospace;font-size:.62rem;letter-spacing:.16em;text-transform:uppercase;color:var(--r-mut);min-height:1em}' +
  '.nhr-name{font-family:"NHSpectral",Georgia,serif;font-size:1.12rem;color:var(--r-brand);margin:.28rem 0 .25rem}' +
  '.nhr-line{font-size:.86rem;color:var(--r-ink);margin:0 0 .7rem;flex:1}' +
  '.nhr-go{font-family:"NHMono",ui-monospace,monospace;font-size:.8rem;font-weight:500}' +
  '.nhr-face[data-f="reach"]{border-left-color:#3bb6a3}.nhr-face[data-f="reach"] .nhr-go{color:#3bb6a3}' +
  '.nhr-face[data-f="witness"]{border-left-color:#c9a24a}.nhr-face[data-f="witness"] .nhr-go{color:#c9a24a}' +
  '.nhr-face[data-f="museum"]{border-left-color:#8a7fd6}.nhr-face[data-f="museum"] .nhr-go{color:#8a7fd6}' +
  '.nhr-face.here .nhr-step{color:var(--r-brand)}' +
  /* collapse well before the full bar (~800px of content) can overflow a narrow viewport */
  '@media(max-width:900px){' +
    '.nhs-nav,.nhs-faces{display:none}' +
    '.nhs-menu{display:grid}' +
    '.nhs.open .nhs-panel{display:block;position:absolute;left:0;right:0;top:54px;' +
      'background:var(--b-solid);border-bottom:1px solid var(--b-line);' +
      'box-shadow:0 18px 30px -20px rgba(0,0,0,.5);padding:.6rem clamp(1rem,3.5vw,2.4rem) 1rem}' +
    '.nhs-panel a{display:block;padding:.55rem 0;color:var(--b-ink);text-decoration:none;' +
      'border-bottom:1px solid var(--b-line);font-size:.95rem}' +
    '.nhs-panel a[aria-current]{color:var(--b-brand)}' +
    '.nhs-panel .nhs-plabel{font-family:"NHMono",monospace;font-size:.6rem;letter-spacing:.22em;' +
      'text-transform:uppercase;color:var(--b-accent);margin:.7rem 0 .1rem}' +
  '}';

  /* THE CLOSED DOORS (Matt, 2026-11-19: "Everything else has no navigation. We keep it behind
     closed doors."). On the REACH face the landing is the verifier core and nothing else is
     signposted: the spine renders no section nav, no face switcher and no menu, and a page's own
     header nav is suppressed. EVERY URL STILL RESOLVES — this takes down the signposts, not the
     roads, so anyone holding a link still arrives. In-page tab strips (nav.tabs) are CONTROLS, not
     routes, and are deliberately left alone. The witness and museum faces keep their full spine.
     Reversible: delete CLOSED_STYLE and the `closed` branch in build(). */
  var CLOSED_STYLE =
    'nav.site,nav.top,nav#desk,header nav:not(.tabs):not(.nhs-nav){display:none!important}';

  function el(tag, cls, attrs) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (attrs) for (var a in attrs) n.setAttribute(a, attrs[a]);
    return n;
  }

  function build() {
    if (document.getElementById("nhs-root")) return; // idempotent
    var sec = activeSection(), face = activeFace();

    var style = el("style", null, { id: "nhs-style" });
    style.textContent = STYLE;
    document.head.appendChild(style);

    var bar = el("header", "nhs", { id: "nhs-root", role: "banner" });
    var inner = el("div", "nhs-in");

    var brand = el("a", "nhs-brand", { href: "/", "aria-label": "Narrow Highway — home" });
    brand.appendChild(el("span", "nhs-mk"));
    brand.appendChild(document.createTextNode("Narrow Highway"));
    inner.appendChild(brand);

    var closed = (face === "reach");   /* see CLOSED_STYLE */
    if (closed) {
      var shut = el("style", null, { id: "nhs-closed" });
      shut.textContent = CLOSED_STYLE;
      document.head.appendChild(shut);
    }

    if (!closed) {
      var nav = el("nav", "nhs-nav", { "aria-label": "Primary" });
      NAV.forEach(function (item) {
        var a = el("a", "nhs-link", { href: item.href });
        if (item.k === sec) a.setAttribute("aria-current", "page");
        a.textContent = item.label;
        nav.appendChild(a);
      });
      inner.appendChild(nav);
    }

    var right = el("div", "nhs-right");
    if (!closed) {
      var faces = el("div", "nhs-faces", { "aria-label": "Three faces, one engine" });
      FACES.forEach(function (f) {
        var a = el("a", "nhs-face", { href: f.href, "data-f": f.k, title: f.href.replace("https://", "") });
        if (f.k === face) a.setAttribute("aria-current", "true");
        a.textContent = f.label;
        faces.appendChild(a);
      });
      right.appendChild(faces);
    }

    var toggle = el("button", "nhs-btn", { type: "button", "aria-label": "Toggle light or dark" });
    toggle.innerHTML = "&#9680;";
    toggle.addEventListener("click", function () {
      var root = document.documentElement, cur = root.getAttribute("data-theme");
      var next = cur === "dark" ? "light" : cur === "light" ? "dark"
        : (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "light" : "dark");
      root.setAttribute("data-theme", next);
      try { localStorage.setItem(THEME_KEY, next); } catch (e) {}
      syncMode();
    });
    right.appendChild(toggle);

    if (!closed) {
      var menu = el("button", "nhs-btn nhs-menu", { type: "button", "aria-label": "Menu", "aria-expanded": "false" });
      menu.innerHTML = "&#9776;";
      menu.addEventListener("click", function () {
        var open = bar.classList.toggle("open");
        menu.setAttribute("aria-expanded", open ? "true" : "false");
      });
      right.appendChild(menu);
      /* a link to a place on this same page (the desk's Find room) loads nothing, so the menu closes itself */
      bar.addEventListener("click", function (e) {
        if (!e.target.closest || !e.target.closest(".nhs-panel a")) return;
        bar.classList.remove("open"); menu.setAttribute("aria-expanded", "false");
      });
    }
    inner.appendChild(right);
    bar.appendChild(inner);

    /* the door's rooms (see ROOMS): the page you are on is marked; a room with a query is marked only on that view */
    if (!closed && ROOMS[sec]) {
      var door = NAV.filter(function (item) { return item.k === sec; })[0];
      var rooms = el("nav", "nhs-rooms", { "aria-label": "In " + (door ? door.label : sec) });
      var rin = el("div", "nhs-rooms-in");
      ROOMS[sec].forEach(function (r) {
        var a = el("a", null, { href: r.href });
        if (a.pathname === location.pathname && (!a.search || a.search === location.search)) {
          a.setAttribute("aria-current", "page");
        }
        a.textContent = r.label;
        rin.appendChild(a);
      });
      rooms.appendChild(rin);
      bar.appendChild(rooms);
    }

    /* mobile panel — same links, stacked. A closed face has no links to stack. */
    if (!closed) {
      var panel = el("div", "nhs-panel");
      NAV.forEach(function (item) {
        var a = el("a", null, { href: item.href });
        if (item.k === sec) a.setAttribute("aria-current", "page");
        a.textContent = item.label;
        panel.appendChild(a);
      });
      var pl = el("div", "nhs-plabel"); pl.textContent = "three faces"; panel.appendChild(pl);
      FACES.forEach(function (f) {
        var a = el("a", null, { href: f.href, "data-f": f.k });
        if (f.k === face) a.setAttribute("aria-current", "true");
        a.textContent = f.label + "  —  " + f.href.replace("https://", "");
        panel.appendChild(a);
      });
      bar.appendChild(panel);
    }

    document.body.insertBefore(bar, document.body.firstChild);
    /* on a phone the rooms row scrolls sideways; bring the page you are on into view */
    var here = bar.querySelector(".nhs-rooms a[aria-current]");
    if (here && here.offsetLeft + here.offsetWidth > here.parentNode.clientWidth) {
      here.parentNode.scrollLeft = here.offsetLeft - 24;
    }

    function syncMode() { bar.setAttribute("data-mode", effectiveDark() ? "dark" : "light"); }
    syncMode();
    if (window.matchMedia) {
      try { window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", syncMode); } catch (e) {}
    }
    fillCounts();
    renderRoad();
  }

  /* live counts from /capabilities — only fires if a page actually asks for one */
  function fillCounts() {
    var nodes = document.querySelectorAll("[data-nh-count]");
    if (!nodes.length) return;
    fetch("/capabilities").then(function (r) { return r.json(); }).then(function (c) {
      nodes.forEach(function (n) {
        var v = n.getAttribute("data-nh-count").split(".").reduce(function (o, k) {
          return (o && o[k] != null) ? o[k] : null;
        }, c);
        if (v != null) n.textContent = (typeof v === "number") ? v.toLocaleString("en-US") : String(v);
      });
    }).catch(function () {});
  }

  /* the reciprocal road — fills every [data-nh-road] with the reach/witness/museum loop,
     framed from the face you are on, so the journey circles instead of ending. */
  function renderRoad() {
    var slots = document.querySelectorAll("[data-nh-road]");
    if (!slots.length) return;
    var active = activeFace(), order = ["reach", "witness", "museum"];
    var HEAD = {
      reach:   "You’ve seen it hold. Here is what it holds to.",
      witness: "You’ve found the foundation. Here is what stands on it — and what it keeps.",
      museum:  "You’re in the kept library. Here is the engine that finds it — and the foundation it rests on."
    };
    var INFO = {
      reach:   { name: "The reach",   href: "https://narrowhighway.com", line: "A deterministic model of reality — the engine, the open API, the agent door." },
      witness: { name: "The witness", href: "https://narrowhighway.org", line: "The foundation made plain — Scripture in the original languages, Christ at the center." },
      museum:  { name: "The museum",  href: "https://narrowhighway.tv",  line: "Curated public-domain channels — the kept library of what endures." }
    };
    slots.forEach(function (slot) {
      var road = el("section", "nhs-road", { "data-mode": effectiveDark() ? "dark" : "light", "aria-label": "Three faces, one road" });
      var inner = el("div", "nhs-road-in");
      var h = el("div", "nhr-head"); h.textContent = HEAD[active] || HEAD.reach; inner.appendChild(h);
      var faces = el("div", "nhr-faces");
      order.forEach(function (f) {
        var here = (f === active), info = INFO[f];
        var card = el(here ? "div" : "a", "nhr-face" + (here ? " here" : ""),
                      here ? { "data-f": f } : { "data-f": f, href: info.href });
        var step = el("div", "nhr-step"); step.textContent = here ? "you are here" : ""; card.appendChild(step);
        var nm = el("div", "nhr-name"); nm.textContent = info.name; card.appendChild(nm);
        var ln = el("div", "nhr-line"); ln.textContent = info.line; card.appendChild(ln);
        if (!here) { var go = el("div", "nhr-go"); go.textContent = "Enter ›"; card.appendChild(go); }
        faces.appendChild(card);
      });
      inner.appendChild(faces); road.appendChild(inner);
      slot.innerHTML = ""; slot.appendChild(road);
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", build);
  } else {
    build();
  }
})();

/* Every verse named on a page leads back to the passage.
 *
 * The site has one address that every part shares: the passage. The Bible page gathers every layer
 * at a passage (the land, the sky, the village, the numbers), but a verse NAMED anywhere else (a card,
 * a servant's answer, a guide stop, a commentary note) was plain text, so most pages could be reached
 * from a passage and led back to none. One adopter here fixes every page at once: a reference such as
 * "John 3:16" or "Rom 8:28-30" becomes a link to /bible.html?ref=<full name> <chapter>:<verse>.
 *
 * Only chapter:verse is linked ("Mark 5" alone is too often a name). Text inside links, form fields,
 * code, buttons and the verse rows of the reader itself is left alone, and a page can opt out of any
 * part with data-no-verse-links. Content that arrives later (answers, panels) is linked as it lands.
 */
(function () {
  if (window.NHVerseLinks) return;
  var BOOKS = {
    'Genesis': ['Gen'], 'Exodus': ['Exod'], 'Leviticus': ['Lev'], 'Numbers': ['Num'], 'Deuteronomy': ['Deut'],
    'Joshua': ['Josh'], 'Judges': ['Judg'], 'Ruth': [], '1 Samuel': ['1 Sam'], '2 Samuel': ['2 Sam'],
    '1 Kings': ['1 Kgs'], '2 Kings': ['2 Kgs'], '1 Chronicles': ['1 Chr', '1 Chron'], '2 Chronicles': ['2 Chr', '2 Chron'],
    'Ezra': [], 'Nehemiah': ['Neh'], 'Esther': ['Esth'], 'Job': [], 'Psalms': ['Psalm', 'Ps', 'Psa'],
    'Proverbs': ['Prov'], 'Ecclesiastes': ['Eccl', 'Eccles'], 'Song of Solomon': ['Song of Songs'], 'Isaiah': ['Isa'],
    'Jeremiah': ['Jer'], 'Lamentations': ['Lam'], 'Ezekiel': ['Ezek'], 'Daniel': ['Dan'], 'Hosea': ['Hos'],
    'Joel': [], 'Amos': [], 'Obadiah': ['Obad'], 'Jonah': [], 'Micah': ['Mic'], 'Nahum': ['Nah'],
    'Habakkuk': ['Hab'], 'Zephaniah': ['Zeph'], 'Haggai': ['Hag'], 'Zechariah': ['Zech'], 'Malachi': ['Mal'],
    'Matthew': ['Matt', 'Mt'], 'Mark': ['Mk'], 'Luke': ['Lk'], 'John': ['Jn'], 'Acts': [], 'Romans': ['Rom'],
    '1 Corinthians': ['1 Cor'], '2 Corinthians': ['2 Cor'], 'Galatians': ['Gal'], 'Ephesians': ['Eph'],
    'Philippians': ['Phil'], 'Colossians': ['Col'], '1 Thessalonians': ['1 Thess'], '2 Thessalonians': ['2 Thess'],
    '1 Timothy': ['1 Tim'], '2 Timothy': ['2 Tim'], 'Titus': [], 'Philemon': ['Phlm', 'Philem'], 'Hebrews': ['Heb'],
    'James': ['Jas'], '1 Peter': ['1 Pet'], '2 Peter': ['2 Pet'], '1 John': ['1 Jn'], '2 John': ['2 Jn'],
    '3 John': ['3 Jn'], 'Jude': [], 'Revelation': ['Rev']
  };
  var FULL = {}, NAMES = [];
  function add(name, full) {
    FULL[name.toLowerCase()] = full; NAMES.push(name);
    var roman = name.replace(/^1 /, 'I ').replace(/^2 /, 'II ').replace(/^3 /, 'III ');
    if (roman !== name) { FULL[roman.toLowerCase()] = full; NAMES.push(roman); }
  }
  Object.keys(BOOKS).forEach(function (full) { add(full, full); BOOKS[full].forEach(function (a) { add(a, full); }); });
  NAMES.sort(function (a, b) { return b.length - a.length; });          // longest first: "1 John" before "John"
  var alt = NAMES.map(function (n) { return n.replace(/ /g, '\\s'); }).join('|');
  // name, an optional abbreviation dot, chapter:verse, an optional -verse or -chapter:verse
  var RE = new RegExp('(^|[^A-Za-z0-9])(' + alt + ')\\.?\\s(\\d{1,3}):(\\d{1,3})((?:\\s?[-\\u2013]\\s?\\d{1,3}(?::\\d{1,3})?)?)(?![\\d:])', 'g');
  var SKIP = /^(A|SCRIPT|STYLE|TEXTAREA|INPUT|SELECT|OPTION|BUTTON|CODE|PRE|SVG|NOSCRIPT|TITLE)$/;

  function refOf(m) {
    var full = FULL[m[2].replace(/\s+/g, ' ').toLowerCase()];
    if (!full) return null;
    return full + ' ' + m[3] + ':' + m[4] + (m[5] ? m[5].replace(/\s/g, '').replace('\u2013', '-') : '');
  }
  function skipped(el) {
    for (; el && el.nodeType === 1; el = el.parentNode) {
      if (SKIP.test(el.nodeName.toUpperCase())) return true;
      if (el.isContentEditable || el.hasAttribute('data-no-verse-links')) return true;
      if (el.classList && (el.classList.contains('verse-row') || el.id === 'nh-bar' || el.id === 'nh-home')) return true;
    }
    return false;
  }
  function linkNode(t) {
    var s = t.nodeValue; RE.lastIndex = 0;
    if (!s || s.length < 6 || !/\d:\d/.test(s)) return;
    var m, last = 0, frag = null;
    while ((m = RE.exec(s))) {
      var ref = refOf(m); if (!ref) continue;
      frag = frag || document.createDocumentFragment();
      var start = m.index + m[1].length;
      frag.appendChild(document.createTextNode(s.slice(last, start)));
      var a = document.createElement('a');
      a.href = '/bible.html?ref=' + encodeURIComponent(ref);
      a.className = 'nh-verse'; a.title = 'Open ' + ref;
      a.textContent = s.slice(start, RE.lastIndex);
      frag.appendChild(a); last = RE.lastIndex;
    }
    if (!frag) return;
    frag.appendChild(document.createTextNode(s.slice(last)));
    t.parentNode.replaceChild(frag, t);
  }
  function scan(root) {
    if (!root || skipped(root.nodeType === 1 ? root : root.parentNode)) return;
    if (root.nodeType === 3) { linkNode(root); return; }
    var w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode: function (n) { return /\d:\d/.test(n.nodeValue) && !skipped(n.parentNode) ? 1 : 3; }
    });
    var list = [], n;
    while ((n = w.nextNode())) list.push(n);
    list.forEach(linkNode);
  }
  window.NHVerseLinks = { scan: scan, ref: function (s) { RE.lastIndex = 0; var m = RE.exec(s); return m && refOf(m); } };

  var pending = [], timer = 0;
  function flush() { timer = 0; var p = pending; pending = []; p.forEach(function (n) { if (n.isConnected) scan(n); }); }
  function start() {
    scan(document.body);
    if (!window.MutationObserver) return;
    new MutationObserver(function (muts) {
      muts.forEach(function (mu) {
        mu.addedNodes.forEach(function (n) {
          if (n.nodeType === 1 && n.classList && n.classList.contains('nh-verse')) return;   // our own links
          if (n.nodeType === 1 || n.nodeType === 3) pending.push(n);
        });
      });
      if (pending.length && !timer) timer = setTimeout(flush, 60);
    }).observe(document.body, { childList: true, subtree: true });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();

/* Keep: what you carry away from a visit.
 *
 * "Keep this" on a passage puts it on your list in THIS browser (localStorage, never sent to the
 * server). The library page shows the list. Signing in with your verses is a separate, signed record.
 */
(function () {
  var KEY = 'nh-kept';
  function all() { try { return JSON.parse(localStorage.getItem(KEY) || '[]'); } catch (e) { return []; } }
  function save(list) { try { localStorage.setItem(KEY, JSON.stringify(list.slice(0, 500))); return true; } catch (e) { return false; } }
  window.NHKeep = {
    all: all,
    has: function (ref) { return all().some(function (k) { return k.ref === ref; }); },
    get: function (ref) { return all().filter(function (k) { return k.ref === ref; })[0] || null; },
    // extra (optional): {kind, title, href, text} for a thing that is not a passage, such as a checked quote.
    // Its href must be one of this site's own addresses, so a kept thing always opens here.
    add: function (ref, note, extra) {
      if (extra && !(typeof extra.href === 'string' && /^\/(?![\/\\])/.test(extra.href))) return false;
      var list = all().filter(function (k) { return k.ref !== ref; });
      var row = { ref: ref, note: note || '', at: new Date().toISOString().slice(0, 10) };
      if (extra && typeof extra.href === 'string' && /^\/(?![\/\\])/.test(extra.href)) {
        row.kind = String(extra.kind || 'thing'); row.title = String(extra.title || ref); row.href = extra.href;
        if (typeof extra.text === 'string') row.text = extra.text.slice(0, 20000);
      }
      list.unshift(row);
      return save(list);
    },
    remove: function (ref) { return save(all().filter(function (k) { return k.ref !== ref; })); }
  };
})();
