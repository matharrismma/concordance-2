/* NHKind — the result-kind badge, shown on every surface.

   Conduit-not-source made visible: every result on Narrow Highway wears its KIND, so a visitor can
   tell at a glance what weight it carries. Five kinds (see /proof.html):
     verified  ✓  a sealed, re-checkable check (the moat)
     cited     ⌖  found + attributed — real material, NOT "verified true"
     scripture ✶  Scripture, found & cited (public-domain text)
     signpost  →  points toward Christ — never a proof
     yours     ✎  your own words, kept verbatim — never graded, never verified
   Each badge links to /proof.html so the boundary is one click from being fully explained.
   Self-styling (injects its CSS once); uses the page's austere theme vars with safe fallbacks. */
/* Installable — the app IS the carrying. Inject the manifest, icon, and theme once, on every page
   (so we don't hand-edit thirty <head>s), and a browser can install Narrow Highway to the home
   screen and launch it standalone, offline. Never blocks the page. */
(function () {
  try {
    var h = document.head; if (!h) return;
    function link(rel, href, extra) {
      if (document.querySelector('link[rel="' + rel + '"]')) return;
      var l = document.createElement('link'); l.rel = rel; l.href = href;
      if (extra) for (var k in extra) l.setAttribute(k, extra[k]);
      h.appendChild(l);
    }
    link('manifest', '/manifest.webmanifest');
    link('icon', '/icon.svg', { type: 'image/svg+xml' });
    link('apple-touch-icon', '/icon.svg');
    if (!document.querySelector('meta[name="theme-color"]')) {
      var m = document.createElement('meta'); m.name = 'theme-color'; m.content = '#0c0906';
      h.appendChild(m);
    }
  } catch (e) { /* installability is a bonus, never a requirement */ }
})();

(function () {
  if (window.NHKind) return;
  var css =
    '.nhk{display:inline-flex;align-items:center;gap:.3rem;font-size:.6rem;letter-spacing:.13em;' +
    'text-transform:uppercase;border:1px solid var(--line,rgba(201,162,74,.16));border-radius:2px;' +
    'padding:.12rem .5rem;text-decoration:none;line-height:1.5;white-space:nowrap}' +
    '@media(max-width:600px){.nhk{white-space:normal}}' +   // a long source note wraps on a phone, never widens the page
    '.nhk:hover{text-decoration:none;border-color:var(--gold,#c9a24a)}' +
    '.nhk-v{color:var(--pass,#8bbf8f)} .nhk-c{color:var(--goldsoft,#a98a3f)}' +
    '.nhk-s{color:var(--mid,#c9b06a)} .nhk-y{color:var(--dim,#8f8a7c)}' +
    // Visible keyboard focus everywhere this script loads (the dark inline-styled pages don't
    // link styles.css). WCAG 2.4.7 — a keyboard/low-vision user can see where they are.
    ':focus-visible{outline:2px solid var(--gold,#c9a24a);outline-offset:2px}' +
    'input:focus,textarea:focus,select:focus{border-color:var(--gold,#c9a24a);' +
    'box-shadow:0 0 0 2px rgba(201,162,74,.35)}';
  var st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);
  var K = {
    verified:  { s: '✓', l: 'Verified · sealed', c: 'v' },
    cited:     { s: '⌖', l: 'Found & cited', c: 'c' },
    scripture: { s: '✦', l: 'Scripture · found & cited', c: 'c' },
    signpost:  { s: '→', l: 'Signpost — not a proof', c: 's' },
    yours:     { s: '✎', l: 'Your own — kept, not verified', c: 'y' },
  };
  function esc(x){ var d=document.createElement('div'); d.textContent=String(x==null?'':x); return d.innerHTML; }
  // badge(kind[, note]) -> HTML string. `note` appends a source/context, e.g. "World English Bible (PD)".
  function badge(kind, note) {
    var k = K[kind] || K.cited;
    var lbl = k.l + (note ? (' · ' + note) : '');
    return '<a class="nhk nhk-' + k.c + '" href="/proof.html" ' +
      'title="What this means — what we prove, and what we don\'t">' + k.s + ' ' + esc(lbl) + '</a>';
  }
  // Declarative use: drop <span data-nhkind="cited" data-nhnote="the keeping"></span> anywhere and it fills
  // itself on load. Keeps the labels in one place; static pages need no inline script, only the include.
  function fill(root) {
    var els = (root || document).querySelectorAll('[data-nhkind]');
    for (var i = 0; i < els.length; i++) {
      var el = els[i];
      if (el.getAttribute('data-nhk-done')) continue;
      el.innerHTML = badge(el.getAttribute('data-nhkind'), el.getAttribute('data-nhnote') || undefined);
      el.setAttribute('data-nhk-done', '1');
    }
  }
  if (document.readyState !== 'loading') fill();
  else document.addEventListener('DOMContentLoaded', function () { fill(); });
  window.NHKind = { badge: badge, fill: fill };
})();

/* Offline (docs/THE_COMPANION.md §6b, Tier 1) — the surfaces keep working with no network.
   Registered here because every surface already loads this file. Fails silent by design:
   an unsupported or blocked worker must never break the page. */
(function () {
  if (!('serviceWorker' in navigator)) return;
  if (location.protocol !== 'https:' && location.hostname !== 'localhost') return;
  window.addEventListener('load', function () {
    navigator.serviceWorker.register('/sw.js').then(function (reg) {
      // once the worker is in control, the flagship experience is carried on this device — say so,
      // gently, ONE time. So the person knows they can walk away from the internet and still have it.
      if (!navigator.serviceWorker.controller) return;            // not controlling yet (first load)
      try { if (localStorage.getItem('nh_offline_told')) return; } catch (e) { return; }
      var t = document.createElement('div');
      t.setAttribute('role', 'status');
      t.style.cssText = 'position:fixed;left:50%;bottom:16px;transform:translateX(-50%);z-index:2147481400;' +
        'background:rgba(20,14,7,.94);color:#efe7d3;border:1px solid rgba(198,154,74,.5);border-radius:999px;' +
        'padding:.5rem 1rem;font:14px/1.3 "Iowan Old Style",Palatino,Georgia,serif;box-shadow:0 6px 20px -6px #000;' +
        'opacity:0;transition:opacity .4s ease;max-width:92vw;text-align:center';
      t.textContent = '✓ Ready to use offline — carry it with you.';
      document.body.appendChild(t);
      requestAnimationFrame(function () { t.style.opacity = '1'; });
      setTimeout(function () { t.style.opacity = '0'; setTimeout(function () { t.remove(); }, 500); }, 4200);
      try { localStorage.setItem('nh_offline_told', '1'); } catch (e) {}
    }).catch(function () { /* offline is a bonus, never a requirement */ });
  });
})();
