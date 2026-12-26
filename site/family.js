/* The family tree page. Every request a member makes is signed on this device: the server is sent the JSON text and a
   signature over it, and never the phrase or the key. Everything shown is built with textContent, because names and
   quotations are other people's words. */
(function () {
  "use strict";
  var KEY = "nh-family-key", PREFIX = "narrowhighway/family/v1\n";
  var me = null, V = null, tab = "tree", focus = null, enc = new TextEncoder();
  var $ = function (id) { return document.getElementById(id); };

  /* h("p.hint", {onclick: f}, "text", node, [nodes]) */
  function h(tag, attrs) {
    var bits = tag.split("."), n = document.createElement(bits[0]);
    if (bits.length > 1) n.className = bits.slice(1).join(" ");
    var rest = [].slice.call(arguments, 2);
    if (attrs && (typeof attrs !== "object" || attrs.nodeType || Array.isArray(attrs))) { rest.unshift(attrs); attrs = null; }
    Object.keys(attrs || {}).forEach(function (k) {
      if (typeof attrs[k] === "function" || k in n) n[k] = attrs[k]; else n.setAttribute(k, attrs[k]);
    });
    rest.flat(3).forEach(function (c) { if (c != null && c !== false && c !== "") n.append(c); });
    return n;
  }
  function say(text, how) { $("say").textContent = text || ""; $("say").className = "say " + (how || ""); }
  function day(t) { return t ? new Date(t * 1000).toLocaleDateString() : ""; }
  function vals(o) { return Object.keys(o || {}).map(function (k) { return o[k]; }); }

  // ── the key ──
  async function derive(phrase) {
    // the same derivation as Your keeping (profile.html, identity.derive_identity): one phrase, one key, everywhere
    var p = phrase.trim().replace(/\s+/g, " ");
    if (p.split(" ").length < 4 || p.length < 16) throw new Error("Use at least four words. The key is only as strong as the phrase.");
    var km = await crypto.subtle.importKey("raw", enc.encode(p), "PBKDF2", false, ["deriveBits"]);
    var seed = new Uint8Array(await crypto.subtle.deriveBits(
      { name: "PBKDF2", salt: enc.encode("narrowhighway/covenant/identity/v1"), iterations: 200000, hash: "SHA-256" }, km, 256));
    var head = [0x30, 0x2e, 2, 1, 0, 0x30, 5, 6, 3, 0x2b, 0x65, 0x70, 4, 0x22, 4, 0x20];
    var k = await crypto.subtle.importKey("pkcs8", new Uint8Array(head.concat(Array.from(seed))), { name: "Ed25519" }, true, ["sign"]);
    return { priv: NHKeys.b64u(seed), pub: (await crypto.subtle.exportKey("jwk", k)).x };
  }
  async function ask(op, data, tree) {
    var nonce = NHKeys.b64u(crypto.getRandomValues(new Uint8Array(15)));
    var payload = JSON.stringify({ op: op, tree: tree === undefined ? (V && V.id) || "" : tree, data: data || {}, nonce: nonce, ts: Math.floor(Date.now() / 1000) });
    var sig = await NHKeys.sign(me.priv, enc.encode(PREFIX + payload));
    if (!sig) throw new Error("This browser cannot sign. Please use a current Chrome, Firefox or Safari.");
    var r = await fetch("/family/do", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ public_key: me.pub, payload: payload, signature: sig }) });
    return answer(r);
  }
  async function answer(r) {
    var out = {};
    try { out = await r.json(); } catch (e) { /* not JSON: said below */ }
    if (r.ok && !out.error) return out;
    var err = new Error(out.error || "The server did not answer (" + r.status + ").");
    err.code = out.code; err.problems = out.problems || []; err.warnings = out.warnings || [];
    throw err;
  }
  /* run a step with its button held, and say plainly what went wrong */
  async function run(btn, f) {
    if (btn) btn.disabled = true;
    try { await f(); } catch (e) { say(e.message, "bad"); $("say").scrollIntoView({ block: "center" }); }
    finally { if (btn) btn.disabled = false; }
  }
  function on(form, f) { form.addEventListener("submit", function (e) { e.preventDefault(); run(form.querySelector("button.main"), f); }); return form; }

  // ── where we are ──
  var hash = new URLSearchParams(location.hash.slice(1));
  function only(id) { ["door", "join", "list", "tree"].forEach(function (s) { $(s).hidden = s !== id; }); }
  async function begin() {
    var id = hash.get("tree"), code = hash.get("code");
    if (me && id && code) {
      var held = await ask("mine", {}, "");
      if (!held.trees.some(function (t) { return t.id === id; })) return only("join");
      code = null;
    }
    if (me && id) { try { return await open(id); } catch (e) { say(e.message, "bad"); } }
    if (!me && id && !code) {
      try { V = await answer(await fetch("/family/tree?id=" + encodeURIComponent(id))); V.role = ""; focus = V.self; return draw(); }
      catch (e) { say("This tree is private, or is not here. If it is yours, open it with your phrase."); }
    }
    if (!me) { $("signhead").textContent = code ? "You are invited to a family tree. First, choose a phrase" : "Open your trees"; return only("door"); }
    await list();
  }
  async function list() {
    V = null; $("eyebrow").textContent = "The family tree"; $("title").textContent = "Your trees";
    var got = await ask("mine", {}, "");
    $("mine").replaceChildren.apply($("mine"), got.trees.map(function (t) {
      return h("div.card", h("h3", t.title), h("p.hint", "You are " + (t.role === "owner" ? "the owner" : "a " + t.role) + (t.waiting && t.role !== "reader" ? ". " + t.waiting + " waiting for review" : "")),
        h("button.main", { onclick: function () { var b = this; run(b, function () { return open(t.id); }); } }, "Open"));
    }));
    only("list");
  }
  async function open(id) {
    V = await ask("read", {}, id); focus = V.people[focus] ? focus : V.self;
    history.replaceState(null, "", "#tree=" + id); draw();
  }
  async function reload(text) { await open(V.id); say(text, "good"); }

  // ── small readings of the tree ──
  function name(p) { return (V.people[p] || {}).name || "someone"; }
  function links(rel, end, p, all) { return vals(V.links).filter(function (k) { return k.relation === rel && k[end] === p && (all || k.status === "confirmed"); }); }
  function couples(p) { return links("couple", "a", p).concat(links("couple", "b", p)); }
  function facts(p, kind) { return vals(V.facts).filter(function (f) { return f.person === p && f.status === "confirmed" && (!kind || f.kind === kind); }); }
  function years(p) {
    var b = facts(p, "birth")[0], d = facts(p, "death")[0], y = function (f) { return f ? (f.date.match(/\d{4}/) || [f.date])[0] : ""; };
    return y(b) || y(d) ? (y(b) || "?") + " to " + (y(d) || (V.people[p].may_be_living ? "" : "?")) : "";
  }
  function can() { return V.role === "owner" || V.role === "reviewer"; }
  function adds() { return can() || V.role === "contributor"; }
  function kind(t) { return (V.source_types[t] || {}).label || t; }
  function describe(i) {
    return i.relation === "parent" ? name(i.child) + ", child of " + name(i.parent) : i.relation === "couple" ? name(i.a) + " and " + name(i.b) : name(i.person) + ": " + i.kind;
  }

  /* the proof of a link or fact: the words, the record, how it identifies them, who added it */
  function proof(i) {
    if (i.withheld) return h("div.proof", h("p", i.withheld[0].toUpperCase() + i.withheld.slice(1) + "."));
    var box = h("div.proof" + (i.status === "confirmed" ? "" : ".lead"));
    (i.proofs || []).forEach(function (p) {
      var s = V.sources[p.source]; if (!s) return;
      var words = p.words || s.words;
      if (words) box.append(h("blockquote", "\u201c" + words + "\u201d"));
      box.append(h("p", h("span.tag", kind(s.type)), " ", s.url ? h("a", { href: s.url, target: "_blank", rel: "noopener noreferrer" }, s.citation) : s.citation, s.held_at ? " (held at " + s.held_at + ")" : ""));
      if (s.note) box.append(h("p.hint", s.note));
    });
    if (i.identifies) box.append(h("p", h("b", "Why these people: "), i.identifies));
    (i.conflicts || []).forEach(function (c) { box.append(h("p.look", "Records disagree: " + c.says)); });
    if (i.status !== "confirmed") (i.problems || []).forEach(function (w) { box.append(h("p.look", "Not in the tree: " + w + ".")); });
    if (i.added && V.handles) box.append(h("p.hint", "Added by " + (V.handles[i.added.by] || "a past member") + ", " + day(i.added.at)
      + (i.added.from ? ", from " + i.added.from.file : "") + (i.accepted ? ". Accepted by " + (V.handles[i.accepted.by] || "a past member") + ", " + day(i.accepted.at) : "")));
    return box;
  }
  function proofButton(i, after) {
    var open_ = null, fh = i.basis === "first_hand";
    return h("button.proofbtn" + (fh ? ".fh" : ""), { "aria-expanded": "false", "aria-label": "Proof: " + describe(i), onclick: function () {
      if (open_) { open_.remove(); open_ = null; } else { open_ = proof(i); after().after(open_); }
      this.setAttribute("aria-expanded", String(!!open_));
    } }, i.withheld ? "Withheld" : fh ? "Known first-hand" : "Proof");
  }
  function person(p, extra) {
    var row = h("div.who", h("button.name", { onclick: function () { focus = p; tab = "tree"; draw(); $("person").scrollIntoView({ block: "start", behavior: "smooth" }); } }, name(p)),
      h("span.years", years(p)));
    (extra || []).forEach(function (x) { row.append(x); });
    if ((V.people[p].conflicts || []).length) row.append(h("span.tag.look", "records disagree"));
    return row;
  }

  // ── the tabs ──
  function draw() {
    say("");
    $("eyebrow").textContent = V.role ? "Family tree \u00b7 " + (V.public ? "open to the public" : "private") : "Family tree \u00b7 public view";
    $("title").textContent = V.title;
    var tabs = [["tree", "The tree"]];
    if (V.role) {
      if (V.self) tabs.push(["lattice", "Strands"]);
      if (adds()) tabs.push(["add", "Add"]);
      if (V.role !== "reader") tabs.push(["review", "Review" + (V.waiting.length ? " (" + V.waiting.length + ")" : "")]);
      tabs.push(["leads", "Leads and searches"]);
    }
    tabs.push(["more", V.role ? "Family and files" : "Download"]);
    if (!tabs.some(function (t) { return t[0] === tab; })) tab = "tree";
    $("tabs").replaceChildren.apply($("tabs"), tabs.map(function (t) {
      return h("button", { role: "tab", "aria-selected": String(t[0] === tab), onclick: function () { tab = t[0]; draw(); } }, t[1]);
    }));
    $("body").replaceChildren(({ tree: drawTree, lattice: drawLattice, add: drawAdd, review: drawReview, leads: drawLeads, more: drawMore })[tab]());
    only("tree");
  }

  function ancestors(p, seen, link) {
    var row, li = h("li"), ps = links("parent", "child", p);
    row = person(p, link ? [proofButton(link, function () { return row; })] : []);
    li.append(row);
    if (seen.indexOf(p) >= 0) return li;
    var ul = h("ul");
    ps.forEach(function (k) { ul.append(ancestors(k.parent, seen.concat(p), k)); });
    if (ps.length < 2) {
      var lead = links("parent", "child", p, true).length - ps.length, text = (ps.length ? "Other parent" : "Parents") + " not proven yet" + (V.role && lead ? ", " + lead + (lead > 1 ? " leads" : " lead") : "");
      ul.append(h("li", adds() ? h("button.blank", { onclick: function () { tab = "add"; addFor = p; draw(); } }, text) : h("span.hint", text)));
    }
    li.append(ul);
    return li;
  }
  function drawTree() {
    var box = h("div");
    if (!V.self) return h("p", V.role === "owner" ? "Choose the person the tree starts from, under Family and files." : "This tree has no starting person yet.");
    var n = vals(V.links).filter(function (k) { return k.status === "confirmed"; }).length;
    box.append(h("p.hint", n + (n === 1 ? " link is" : " links are") + " confirmed. Press Proof beside a name to read the words that prove it, or the name to see the whole person."),
      h("ul.anc", ancestors(V.self, [])), h("div", { id: "person" }, card(focus || V.self)));
    return box;
  }
  function card(p) {
    var c = h("div.card", h("h2", { style: "margin-top:0" }, name(p)));
    if (V.people[p].may_be_living) c.append(h("p.hint", V.role ? "May be living. Outsiders never see these details." : "May be living, so nothing more is shown."));
    (V.people[p].conflicts || []).forEach(function (x) { c.append(h("p.look", "Records disagree about the " + x.about + ": " + x.values.map(function (v) { return v.date; }).join(" or ") + ".")); });
    function part(title, rows) { if (rows.length) c.append(h("h3", { style: "margin-top:.9rem" }, title), ...rows); }
    function kin(ks, other) { return ks.map(function (k) { var r = person(other(k), [proofButton(k, function () { return r; })]); return h("div", r); }); }
    part("Facts", facts(p).map(function (f) {
      var r = h("div.who", h("b", f.kind[0].toUpperCase() + f.kind.slice(1)), h("span", [f.date, f.place, f.text].filter(Boolean).join(", ")), proofButton(f, function () { return r; }));
      return h("div", r);
    }));
    part("Parents", kin(links("parent", "child", p), function (k) { return k.parent; }));
    part("Husband or wife", kin(couples(p), function (k) { return k.a === p ? k.b : k.a; }));
    part("Children", kin(links("parent", "parent", p), function (k) { return k.child; }));
    if (adds()) c.append(h("div.row", h("button", { onclick: function () { tab = "add"; addFor = p; draw(); } }, "Add a relative"),
      h("button", { onclick: function () { tab = "add"; addMode = "fact"; addFor = p; draw(); } }, "Add a date or place")));
    if (can()) {
      var nm = h("input", { value: name(p), maxLength: 200 }), sx = pick([["", "Not recorded"], ["M", "Man"], ["F", "Woman"]], V.people[p].sex || ""), lv = pick([["", "Not known"], ["yes", "Living"], ["no", "Has died"]], { true: "yes", false: "no" }[V.people[p].living] || "");
      c.append(h("details", { style: "margin-top:.8rem" }, h("summary", "Correct this person"), h("div.two", h("label", "Name", nm), h("label", "Living?", lv), h("label", "Man or woman", sx)),
        h("div.row", h("button", { onclick: function () { run(this, async function () {
          await ask("propose", { decide: "accept", seen: true, items: [{ kind: "person_edit", person: p, name: nm.value, sex: sx.value, living: { yes: true, no: false }[lv.value] === undefined ? null : lv.value === "yes" }] }); await reload("Saved.");
        }); } }, "Save"), removeButton(p, "Remove this person"))));
    }
    return c;
  }
  function pick(opts, value) { var s = h("select", opts.map(function (o) { return h("option", { value: o[0] }, o[1]); })); s.value = value == null ? opts[0][0] : value; return s; }
  /* two steps, and the reason is kept in the log */
  function removeButton(id, text) {
    var why = h("input", { placeholder: "Why? This is kept in the log", maxLength: 500, "aria-label": "Reason" });
    var go = h("button.bad", { onclick: function () { run(this, async function () { await ask("remove", { id: id, reason: why.value }); await reload("Done."); }); } }, "Yes, " + text.toLowerCase());
    var box = h("span", { hidden: true }, why, go);
    return h("span", h("button", { onclick: function () { box.hidden = !box.hidden; } }, text), box);
  }

  // ── the lattice: each person one point, the strands running through them ──
  var STRANDS = [["all", "Every line"], ["y", "Father's line (Y)"], ["mt", "Mother's line (mitochondrial)"], ["x", "X"]];
  var strand = "all", withLeads = false;
  var TELLS = {
    all: "You take half your DNA from each parent, so the average share halves with every step. The real share of any ancestor varies around it.",
    y: "The Y passes from father to son almost unchanged. It follows one line only.",
    mt: "Mitochondrial DNA passes from a mother to all her children. Only daughters pass it on.",
    x: "A son takes his X from his mother alone. A daughter takes one from each parent. So the X never passes from father to son."
  };
  function share(s) { var p = s * 100; return p >= 1 ? +p.toFixed(1) + "%" : "under 1%"; }
  function svg(tag, attrs, text) {
    var n = document.createElementNS("http://www.w3.org/2000/svg", tag);
    Object.keys(attrs).forEach(function (k) { n.setAttribute(k, attrs[k]); });
    if (text != null) n.textContent = text;
    return n;
  }
  function drawLattice() {
    var out = h("div.lattice"), box = h("div", h("div.row", { style: "margin-top:0" }, STRANDS.map(function (s) {
      return h("button.strand." + s[0], { "aria-pressed": String(s[0] === strand), onclick: function () { strand = s[0]; draw(); } }, s[1]);
    })), h("p.hint", TELLS[strand]), h("label.tick", h("input", { type: "checkbox", checked: withLeads, onchange: function () { withLeads = this.checked; draw(); } }), "Also show leads, as broken lines"), out);
    run(null, async function () { var L = await ask("lattice", { person: focus || V.self, leads: withLeads }); out.replaceChildren.apply(out, latticeParts(L));
      var pane = out.querySelector(".scroll"), me_ = L.nodes[0];      // a wide lattice opens on the person it starts from
      if (pane) pane.scrollLeft = me_.x - pane.clientWidth / 2; });
    return box;
  }
  function latticeParts(L) {
    var at = {}, rows = [], W = 168, H = 104, BW = 150, BH = 58;
    L.nodes.forEach(function (n) { at[n.id] = n; (rows[n.level] = rows[n.level] || []).push(n); });
    // order each row by where its children stand, father's side to the left, so that few lines cross
    L.nodes.forEach(function (n) { n.pos = 0; });
    rows.forEach(function (row, lv) {
      if (lv) row.forEach(function (n) {
        var kids = L.edges.filter(function (e) { return e.parent === n.id; });
        n.pos = kids.reduce(function (t, e) { return t + at[e.child].pos + ({ M: -1, F: 1 }[V.people[n.id].sex] || 0) / Math.pow(2, lv); }, 0) / kids.length;
      });
      row.sort(function (a, b) { return a.pos - b.pos; });
    });
    // then pull each point toward the people it is joined to, keeping the order and the room between boxes
    var near = {};
    L.edges.forEach(function (e) { (near[e.child] = near[e.child] || []).push(at[e.parent]); (near[e.parent] = near[e.parent] || []).push(at[e.child]); });
    rows.forEach(function (row, lv) { row.forEach(function (n, i) { n.x = (i - (row.length - 1) / 2) * W; n.y = (rows.length - lv) * H - H / 2; }); });
    for (var turn = 0; turn < 60; turn++) rows.forEach(function (row) {
      var want = row.map(function (n) { var k = near[n.id]; return k ? k.reduce(function (t, m) { return t + m.x; }, 0) / k.length : n.x; });
      var from = [], to = [];                       // the least each may stand from either side; the middle of the two keeps it fair
      row.forEach(function (n, i) { from[i] = i ? Math.max(want[i], from[i - 1] + W) : want[i]; });
      for (var i = row.length - 1; i >= 0; i--) to[i] = i < row.length - 1 ? Math.min(want[i], to[i + 1] - W) : want[i];
      row.forEach(function (n, i) { n.x = (from[i] + to[i]) / 2; });
    });
    var xs = L.nodes.map(function (n) { return n.x; }), left = Math.min.apply(null, xs) - W / 2, wide = Math.max.apply(null, xs) + W / 2 - left, tall = rows.length * H;
    L.nodes.forEach(function (n) { n.x -= left; });
    var pic = svg("svg", { viewBox: "0 0 " + wide + " " + tall, width: wide, height: tall, role: "group", "aria-label": "Ancestors of " + name(L.start) });
    function lit(x) { return strand === "all" || x.strands.indexOf(strand) >= 0; }
    L.edges.forEach(function (e) {
      var a = at[e.child], b = at[e.parent], m = (a.y + b.y) / 2, runs = strand === "all" ? ["all"].concat(e.strands) : lit(e) ? [strand] : ["off"];
      runs.forEach(function (s, i) {
        var d = (i - (runs.length - 1) / 2) * 5;
        pic.append(svg("path", { d: "M" + (a.x + d) + " " + (a.y - BH / 2) + "C" + (a.x + d) + " " + m + " " + (b.x + d) + " " + m + " " + (b.x + d) + " " + (b.y + BH / 2), "class": "run " + s + (e.sure ? "" : " lead") }));
      });
    });
    L.nodes.forEach(function (n) {
      var full = name(n.id), said = full + ", " + (n.level ? "average share " + share(n.share) : "the start") + (n.paths > 1 ? ", reached by " + n.paths + " lines" : "") + (n.sure ? "" : ", not proven");
      var g = svg("g", { "class": "pt" + (lit(n) ? "" : " dim") + (n.sure ? "" : " lead") + (n.paths > 1 ? " join" : ""), tabindex: 0, role: "button", "aria-label": said });
      g.append(svg("title", {}, said), svg("rect", { x: n.x - BW / 2, y: n.y - BH / 2, width: BW, height: BH, rx: 9 }));
      var words = full.split(" "), one = "", two = "";
      words.forEach(function (w) { if (!two && (one + " " + w).trim().length <= 19) one = (one + " " + w).trim(); else two = (two + " " + w).trim(); });
      if (two.length > 19) two = two.slice(0, 18) + "\u2026";
      g.append(svg("text", { x: n.x, y: n.y - (two ? 11 : 3) }, one)); if (two) g.append(svg("text", { x: n.x, y: n.y + 5 }, two));
      g.append(svg("text", { x: n.x, y: n.y + 21, "class": "sub" }, n.level ? share(n.share) + (n.paths > 1 ? ", " + n.paths + " lines meet" : "") : "starts here"));
      var go = function () { focus = n.id; draw(); };
      g.addEventListener("click", go); g.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(); } });
      pic.append(g);
    });
    function stop(s, who) {
      var e = L.ends[s];
      return h("li", h("b", who + ": "), (e.steps ? "reaches " + name(e.at) + ", " + e.steps + (e.steps > 1 ? " steps" : " step") + " back" : "does not leave " + name(L.start)) + ". It stops because " + e.why + (e.leads ? ". There " + (e.leads > 1 ? "are " + e.leads + " leads" : "is 1 lead") + " to follow" : "") + ".");
    }
    return [h("div.scroll", pic), h("div.card", h("h3", "How far each line goes"), h("ul", L.ends.y ? stop("y", "Father's line") : h("li", h("b", "Father's line: "), L.sex ? "a woman carries no Y. Start from her father or a brother to follow it." : "say whether " + name(L.start) + " is a man or a woman, under Correct this person on The tree. It decides the X too."),
      stop("mt", "Mother's line"), h("li", h("b", "Where lines rejoin: "), L.rejoin.length ? L.rejoin.map(name).join(", ") + ". Their shares are added over every line." : "nowhere yet in this drawing.")),
      h("p.hint", "Worked out from the links alone. No DNA is held or compared. Only a parent by birth is followed. Press a person to start from them."),
      focus !== V.self ? h("button", { onclick: function () { focus = V.self; draw(); } }, "Start from " + name(V.self)) : "")];
  }

  // ── adding ──
  var addFor = null, addMode = "relative";
  function people(first) {
    return (first ? [["", first]] : []).concat(vals(V.people).map(function (p) { return [p.id, p.name + (years(p.id) ? " (" + years(p.id) + ")" : "")]; })
      .sort(function (a, b) { return a[1].localeCompare(b[1]); }));
  }
  /* the source part of a form: choose one already here, or enter a new one */
  function sourceFields(opts) {
    opts = opts || {};
    var have = pick([["", "A new source"]].concat(vals(V.sources).map(function (s) { return [s.id, s.citation.slice(0, 90)]; })));
    var type = pick(Object.keys(V.source_types).filter(function (t) { return !opts.only || opts.only.indexOf(t) >= 0; }).map(function (t) { return [t, V.source_types[t].label]; }), opts.type);
    var cite = h("input", { maxLength: 1000, placeholder: "1900 census, the county and state, sheet 6" });
    var url = h("input", { type: "url", placeholder: "https://" }), held = h("input", { maxLength: 300 }), words = h("textarea", { placeholder: "Copy the words as they are written, spelling and all" });
    var told = h("p.hint"), fresh = h("div", h("label", "What kind of record", type), told, h("label", "Name of the record, with its date and place", cite),
      h("div.two", h("label", "Link to the free image or page", url), h("label", "Or where the original is held", held)));
    function sync() {
      fresh.hidden = !!have.value; var proves = V.source_types[type.value].proves;
      told.textContent = have.value ? "" : { link: "", fact: "An index can give a date. It cannot prove who someone's parents are.", lead: "Someone else's tree is not proof, so this will be kept as a lead.",
        first_hand: "Only for the starting person's own parents and grandparents. In the box above the words, say whose knowledge it is." }[proves];
    }
    have.onchange = type.onchange = sync; sync();
    var set = h("fieldset", h("legend", "The record that says so"), h("label", "Source", have), fresh, h("label", opts.words || "The exact words that state it", words));
    return { node: set, words: words, items: function () { return have.value ? [] : [{ kind: "source", ref: "s", type: type.value, citation: cite.value, url: url.value, held_at: held.value, words: words.value }]; },
      proofs: function () { return [{ source: have.value || "s", words: have.value ? words.value : "" }]; }, given: function () { return !!(have.value || cite.value.trim()); } };
  }
  /* send a proposal. A reviewer's own is decided at once: refused with the reasons, or asked to look at the warnings */
  function submit(form, build) {
    var out = h("div"), lead = h("button", { type: "button", onclick: function () { run(this, function () { return send("lead"); }); } }, "Keep as a lead");
    var seen = false;
    async function send(decide) {
      out.replaceChildren();
      try {
        var r = await ask("propose", { items: build(), decide: can() ? decide : undefined, seen: seen });
        addFor = null; tab = r.state === "waiting" ? "review" : decide === "lead" || tab === "leads" ? "leads" : "tree";     // working down the leads, stay there
        await reload(r.state === "waiting" ? "Sent to the family for review." : decide === "lead" ? "Kept as a lead, apart from the tree." : "It is in the tree.");
        if (r.state === "waiting" && r.problems.length) say("Sent for review. Still missing: " + r.problems.map(function (p) { return p.why; }).join("; ") + ".");
      } catch (e) {
        if (e.code !== "NOT_PROVEN" && e.code !== "LOOK_FIRST") throw e;
        seen = e.code === "LOOK_FIRST";
        out.append(h("div.card", h("h3", seen ? "Look at this before you accept" : "This cannot join the tree yet"),
          h("ul", (seen ? e.warnings : e.problems).map(function (w) { return h("li", w.item + ": " + w.why); })),
          h("p.hint", seen ? "If the record is right, press the button again to accept it." : "Add what is missing, or keep it as a lead.")));
        out.scrollIntoView({ block: "nearest" });
      }
    }
    form.addEventListener("input", function () { seen = false; });
    form.append(out, h("div.row", h("button.main", can() ? "Add to the tree" : "Send for review"), can() ? lead : ""));
    return on(form, function () { return send("accept"); });
  }
  function drawAdd() {
    var modes = [["relative", "A relative"], ["obituary", "An obituary"], ["fact", "A date or place"]];
    if (!addFor) addFor = focus || V.self;
    return h("div", h("div.row", modes.map(function (m) { return h("button" + (m[0] === addMode ? ".main" : ""), { "aria-pressed": String(m[0] === addMode), onclick: function () { addMode = m[0]; draw(); } }, m[1]); })),
      ({ relative: addRelative, obituary: addObituary, fact: addFact })[addMode]());
  }
  var LIVING = [["", "Not known"], ["yes", "Living"], ["no", "Has died"]];
  function lives(s) { return { yes: true, no: false }[s.value]; }
  function relation(rel, them, who, src, why, by) {
    if (rel === "spouse") return { kind: "link", relation: "couple", a: who, b: them, proofs: src, identifies: why };
    return { kind: "link", relation: "parent", parent: rel === "child" ? who : them, child: rel === "child" ? them : who, by: by || "birth", proofs: src, identifies: why };
  }
  function addRelative() {
    var who = pick(people(), addFor || undefined), rel = pick([["father", "Father"], ["mother", "Mother"], ["child", "Child"], ["spouse", "Husband or wife"]]);
    var old = pick(people("A new person")), nm = h("input", { maxLength: 200 }), born = h("input", { maxLength: 100, placeholder: "12 Feb 1890, or about 1890" }), place = h("input", { maxLength: 300 }), lv = pick(LIVING);
    var by = pick([["birth", "By birth"], ["adoption", "By adoption"], ["marriage", "Step-parent, by marriage"]]), byl = h("label", "Parent how?", by);
    rel.onchange = function () { byl.hidden = rel.value === "spouse"; };
    var src = sourceFields({ words: "The exact words that state the relationship" }), why = h("textarea", { placeholder: "The names, ages and places that show the record is about these people and not others of the same name" });
    var fresh = h("div", h("label", "Name", nm), h("div.two", h("label", "Born", born), h("label", "Where", place), h("label", "Living?", lv)));
    old.onchange = function () { fresh.hidden = !!old.value; };
    var f = h("form.card", h("div.two", h("label", "Who are you adding to?", who), h("label", "The person you are adding is their", rel), byl), h("label", "Is this person already here?", old), fresh,
      src.node, h("label", "How do you know it is them?", why));
    return submit(f, function () {
      var them = old.value || "p", items = src.given() ? src.items() : [], proofs = src.given() ? src.proofs() : [];
      if (!old.value) items.push({ kind: "person", ref: "p", name: nm.value, living: lives(lv), sex: { father: "M", mother: "F" }[rel.value] || "" });
      items.push(relation(rel.value, them, who.value, proofs, why.value, by.value));
      if (!old.value && (born.value || place.value)) items.push({ kind: "fact", person: "p", fact: "birth", date: born.value, place: place.value, proofs: proofs });
      return items;
    });
  }
  function addFact() {
    var who = pick(people(), addFor || undefined), what = pick(["birth", "death", "burial", "marriage", "residence", "occupation", "military", "name", "other"].map(function (k) { return [k, k[0].toUpperCase() + k.slice(1)]; }));
    var date = h("input", { maxLength: 100 }), place = h("input", { maxLength: 300 }), text = h("input", { maxLength: 2000 }), src = sourceFields();
    return submit(h("form.card", h("div.two", h("label", "Who", who), h("label", "What", what), h("label", "Date", date), h("label", "Place", place)), h("label", "Anything else", text), src.node),
      function () { return (src.given() ? src.items() : []).concat({ kind: "fact", person: who.value, fact: what.value, date: date.value, place: place.value, text: text.value, proofs: src.given() ? src.proofs() : [] }); });
  }
  /* An obituary lists the whole family, so it is entered once and every relative in it at the same time. A brother, sister
     or grandchild is kept as a lead: the notice does not say who their parents were. */
  function addObituary() {
    var dead = pick(people("A new person"), ""), nm = h("input", { maxLength: 200 }), died = h("input", { maxLength: 100 }), src = sourceFields({ only: ["obituary", "newspaper"], type: "obituary", words: "The obituary, word for word" });
    var why = h("textarea", { placeholder: "The names, ages and places that show this is your family" }), rows = h("div"), kin = [];
    function more() {
      var k = { rel: pick([["", "Relation"], ["child", "Son or daughter"], ["spouse", "Husband or wife"], ["father", "Father"], ["mother", "Mother"], ["sibling", "Brother or sister"], ["grandchild", "Grandchild"], ["other", "Other relative"]]),
        nm: h("input", { maxLength: 200, placeholder: "Name as printed" }), old: pick(people("A new person")) };
      kin.push(k); rows.append(h("div.kin", h("label", "Name", k.nm), h("label", "Already here?", k.old), h("label", "Relation to the person who died", k.rel)));
      k.old.onchange = function () { if (k.old.value) k.nm.value = name(k.old.value); };
    }
    more(); more(); more();
    var fresh = h("label", "Name", nm); dead.onchange = function () { fresh.hidden = !!dead.value; };
    var f = h("form.card", h("div.two", h("label", "Who died?", dead), fresh, h("label", "Date of death", died)), src.node, h("label", "How do you know it is them?", why),
      h("h3", { style: "margin-top:1rem" }, "The family it names"), h("p.hint", "Brothers, sisters and grandchildren are kept as leads, because an obituary does not say who their parents were. Anyone not known to have died is treated as living."), rows,
      h("button", { type: "button", onclick: more }, "Add another name"));
    return submit(f, function () {
      var items = src.items(), who = dead.value || "d", proofs = src.proofs();
      if (!dead.value) items.push({ kind: "person", ref: "d", name: nm.value, living: false });
      items.push({ kind: "fact", person: who, fact: "death", date: died.value, text: died.value ? "" : "Named in this obituary", proofs: proofs });
      kin.forEach(function (k, i) {
        if (!k.nm.value.trim() && !k.old.value) return;
        if (!k.rel.value) throw new Error("Choose how " + k.nm.value + " is related.");
        if (["sibling", "grandchild", "other"].indexOf(k.rel.value) >= 0) {
          items.push({ kind: "lead", about: who, text: k.nm.value + " is named as " + { sibling: "a brother or sister", grandchild: "a grandchild", other: "a relative" }[k.rel.value] + " in the obituary." });
          return;
        }
        if (!k.old.value) items.push({ kind: "person", ref: "k" + i, name: k.nm.value, sex: { father: "M", mother: "F" }[k.rel.value] || "" });
        items.push(relation(k.rel.value, k.old.value || "k" + i, who, proofs, why.value));
      });
      return items;
    });
  }

  // ── review ──
  function itemLine(i, all) {
    var who = function (r) { var n = all.filter(function (x) { return x.ref && x.ref === r; })[0]; return n ? n.name || n.citation : V.people[r] ? name(r) : r; };
    switch (i.kind) {
      case "person": return "New person: " + i.name;
      case "person_edit": return "Correct " + who(i.person) + (i.name ? " to " + i.name : "");
      case "link": return i.relation === "parent" ? who(i.child) + ", child of " + who(i.parent) : who(i.a) + " and " + who(i.b) + ", a couple";
      case "fact": return who(i.person) + ": " + [i.fact, i.date, i.place, i.text].filter(Boolean).join(", ");
      case "source": return h("span", h("span.tag", kind(i.type)), " ", /^https?:/i.test(i.url || "") ? h("a", { href: i.url, target: "_blank", rel: "noopener noreferrer" }, i.citation) : i.citation);
      case "proof": return "Proof for " + (V.links[i.on] || V.facts[i.on] ? describe(V.links[i.on] || V.facts[i.on]) : "a link");
      case "conflict": return "Records disagree: " + i.says;
      default: return "Lead: " + i.text;
    }
  }
  function drawReview() {
    var box = h("div", h("p.hint", can() ? "Open the record and read it yourself before you accept." : "These wait for a reviewer in the family."));
    if (!V.waiting.length) box.append(h("p", "Nothing is waiting."));
    V.waiting.forEach(function (p) {
      var reason = h("input", { maxLength: 2000 }), seen = h("input", { type: "checkbox" }), words = [];
      p.items.forEach(function (i) {
        if (i.words) words.push(i.words);
        (i.proofs || []).forEach(function (x) { if (x.words) words.push(x.words); });
      });
      var whys = p.items.map(function (i) { return i.identifies; }).filter(function (w, n, a) { return w && a.indexOf(w) === n; });
      function go(decide, done) { return function () { run(this, async function () { await ask("review", { proposal: p.id, decide: decide, reason: reason.value, seen: seen.checked }); await reload(done); }); }; }
      box.append(h("div.card", h("p.hint", (V.handles[p.by] || "Someone") + ", " + day(p.at)), h("ul", p.items.map(function (i) { return h("li", itemLine(i, p.items)); })),
        words.map(function (w) { return h("div.proof", h("blockquote", "\u201c" + w + "\u201d")); }), whys.map(function (w) { return h("p", h("b", "Why these people: "), w); }),
        p.problems.map(function (w) { return h("p.bad", "Not proven. " + w.item + ": " + w.why + "."); }), p.warnings.map(function (w) { return h("p.look", "Look at this. " + w.item + ": " + w.why + "."); }),
        can() ? [p.warnings.length && !p.problems.length ? h("label.tick", seen, "I read the record and these are all right") : "", h("label", "Note to the family, if any", reason),
          h("div.row", h("button.main", { disabled: !!p.problems.length, onclick: go("accept", "It is in the tree.") }, "Accept"), h("button", { onclick: go("lead", "Kept as a lead.") }, "Keep as a lead"), h("button", { onclick: go("decline", "Declined.") }, "Decline"))]
          : p.by === V.me ? h("button", { onclick: function () { run(this, async function () { await ask("withdraw", { proposal: p.id }); await reload("Withdrawn."); }); } }, "Withdraw") : ""));
    });
    if (V.decided.length) box.append(h("h2", "Decided"), h("ul.log", V.decided.slice().reverse().map(function (p) { return h("li", (V.handles[p.by] || "Someone") + "'s, " + p.state + " by " + (V.handles[p.decided_by] || "its author") + ", " + day(p.decided_at) + (p.reason ? ": " + p.reason : "")); })));
    return box;
  }

  // ── leads and searches ──
  function drawLeads() {
    var un = vals(V.links).concat(vals(V.facts)).filter(function (k) { return k.status === "lead"; }), box = h("div", h("p.hint", "Nothing here is in the tree. A lead joins it when its record is attached and a reviewer confirms it."));
    box.append(h("h2", "Not proven yet (" + un.length + ")"));
    var shown = 40, held = h("div");
    function fill() {
      held.replaceChildren.apply(held, un.slice(0, shown).map(leadCard));
      if (un.length > shown) held.append(h("button", { onclick: function () { shown += 40; fill(); } }, "Show more"));
    }
    fill(); box.append(held);
    var alone = vals(V.people).filter(function (p) { return !p.in_tree; });
    if (alone.length) box.append(h("h2", "People no confirmed link holds (" + alone.length + ")"), h("details", h("summary", "Show the names"), alone.map(function (p) { return person(p.id); })));
    box.append(h("h2", "Leads to follow"));
    vals(V.leads).forEach(function (l) {
      var out = h("input", { placeholder: "What came of it?", maxLength: 2000, "aria-label": "Outcome" });
      box.append(h("div.card", h("p", { style: "margin:0" }, l.about && V.people[l.about] ? h("b", name(l.about) + ": ") : "", l.text, l.url ? [" ", h("a", { href: l.url, target: "_blank", rel: "noopener noreferrer" }, "Open")] : ""),
        h("p.hint", (V.handles[l.added.by] || "Someone") + ", " + day(l.added.at)), l.closed ? h("p.hint", "Closed: " + l.closed.outcome) : adds() ? h("div.row", out, h("button", { onclick: function () { run(this, async function () { await ask("lead", { id: l.id, outcome: out.value }); await reload("Closed."); }); } }, "Close this lead")) : ""));
    });
    box.append(obituarySearch());
    if (adds()) {
      var t = h("textarea", { required: true, style: "min-height:3.5rem" }), a = pick(people("Nobody in particular")), u = h("input", { type: "url" });
      box.append(on(h("form.card", h("h3", "Add a lead"), h("label", "What might be true, and where to look", t), h("div.two", h("label", "About", a), h("label", "Link", u)), h("div.row", h("button.main", "Add"))),
        async function () { await ask("lead", { text: t.value, about: a.value, url: u.value }); await reload("Added."); }));
    }
    box.append(h("h2", "Already searched"));
    box.append(h("ul.log", vals(V.searches).reverse().map(function (s) { return h("li", s.url ? h("a", { href: s.url, target: "_blank", rel: "noopener noreferrer" }, s.where) : s.where, ", for " + s.looked_for + ": " + (s.found || "nothing found") + " ", h("span.hint", "(" + (V.handles[s.added.by] || "someone") + ", " + day(s.added.at) + ")")); })));
    if (adds()) {
      var w = h("input", { required: true, maxLength: 500 }), l = h("input", { required: true, maxLength: 1000 }), f = h("input", { maxLength: 2000, placeholder: "Leave empty for nothing" }), su = h("input", { type: "url" });
      box.append(on(h("form.card", h("h3", "Log a search, so nobody repeats it"), h("div.two", h("label", "Where you looked", w), h("label", "What for", l), h("label", "What you found", f), h("label", "Link", su)), h("div.row", h("button.main", "Log it"))),
        async function () { await ask("search", { where: w.value, looked_for: l.value, found: f.value, url: su.value }); await reload("Logged."); }));
    }
    return box;
  }
  /* the Chattanooga library's index. It points to a notice and proves nothing, so a result can only be kept as a lead */
  function obituarySearch() {
    var year = function (label) { return h("input", { inputMode: "numeric", pattern: "[0-9]{4}", maxLength: 4, placeholder: label }); };
    var last = h("input", { required: true, minLength: 2, maxLength: 80 }), first = h("input", { maxLength: 120 }), from = year("1873"), to = year("2024"), near = h("input", { type: "checkbox" }), out = h("div");
    var form = on(h("form.card", h("h3", "Search the Chattanooga obituary index"), h("p.hint", "The public library's index of the Chattanooga papers gives a name, a date and a page. It points to the obituary, which often names the whole family. The index alone is not proof."),
      h("div.two", h("label", "Last name", last), h("label", "First name, or husband or wife", first), h("label", "From year", from), h("label", "To year", to)),
      h("label.tick", near, "Include similar spellings, such as Smyth for Smith"), h("div.row", h("button.main", "Search")), out), async function () {
      var q = new URLSearchParams({ last: last.value, first: first.value, from: from.value, to: to.value, near: near.checked ? "1" : "" });
      var res = await fetch("/family/obituaries?" + q), r = await res.json();
      if (!res.ok) throw new Error(r.error || "The index did not answer. Try again.");
      if (!r.available) return out.replaceChildren(h("p.hint", "The obituary index is not on this server yet."));
      out.replaceChildren(h("p.hint", r.count.toLocaleString() + " found." + (r.count > r.rows.length ? " The first " + r.rows.length + " are shown, so add a first name or years." : "")),
        h("ul.log", r.rows.map(function (o) {
          var where = o.paper + ", " + o.date + (o.page ? ", page " + o.page : ""), who = o.last + ", " + o.first;
          return h("li", h("b", who.replace(/\.$/, "")), (o.spouse ? ", husband or wife " + o.spouse : "").replace(/\.$/, "") + ". " + where + ". ", adds() ? h("button", { type: "button", onclick: function () {
            var b = this; run(b, async function () { await ask("lead", { text: "Find the obituary of " + who + ": " + where + " (Chattanooga obituary index).", url: r.source.url }); b.replaceWith(h("span.hint", "Kept as a lead.")); });
          } }, "Keep as a lead") : "");
        })), h("p.hint", "From the ", h("a", { href: r.source.url, target: "_blank", rel: "noopener noreferrer" }, "City of Chattanooga's open data"), "."));
    });
    return form;
  }
  function leadCard(k) {
    var c = h("div.card", h("h3", describe(k) + (k.by === "adoption" ? ", by adoption" : k.by === "marriage" ? ", by marriage" : "") + (k.kind ? " " + [k.date, k.place].filter(Boolean).join(", ") : "")), proof(k));
    if (k.proofs.length === 0) c.append(h("p.hint", "No source yet."));
    if (can()) {
      var asked = h("p.look", { hidden: true }), seen = false;
      c.append(asked, h("div.row", h("button.main", { disabled: !!k.problems.length, onclick: function () { run(this, async function () {
        try { await ask("confirm", { id: k.id, seen: seen }); } catch (e) {
          if (e.code !== "LOOK_FIRST") throw e;
          seen = true; asked.hidden = false; asked.textContent = "Look at this first: " + e.warnings.map(function (w) { return w.why; }).join("; ") + ". Press Confirm again if the record is right."; return;
        }
        await reload("Confirmed. It is in the tree.");
      }); } }, "Confirm"), removeButton(k.id, "Remove")));
    }
    if (adds()) {
      // only the words are missing when a source is attached already: ask for those against it
      var held = k.proofs.map(function (p) { return p.source; }).filter(function (s) { return V.sources[s]; });
      var wordless = !k.proofs.some(function (p) { return p.words || (V.sources[p.source] || {}).words; });
      var build = function () {
        var form = h("form"), why = h("textarea", { value: k.identifies || "", style: "min-height:3.5rem" }), src = held.length ? null : sourceFields(), words, which;
        if (src) form.append(src.node); else {
          which = pick(held.map(function (s) { return [s, V.sources[s].citation.slice(0, 90)]; })); words = h("textarea");
          var link = h("a", { target: "_blank", rel: "noopener noreferrer" }, "Open the record");
          var sync = function () { var s = V.sources[which.value]; link.hidden = !s.url; if (s.url) link.href = s.url; }; which.onchange = sync; sync();
          form.append(h("label", "Source", which), link, h("label", wordless ? "The exact words that state it" : "More of its exact words, if they are needed", words));
        }
        if (k.relation) form.append(h("label", "How do you know it is them?", why));
        return submit(form, function () { return (src ? src.items() : []).concat({ kind: "proof", on: k.id, source: src ? src.proofs()[0].source : which.value, words: src ? src.proofs()[0].words : words.value, identifies: k.relation ? why.value : "" }); });
      };
      var d = h("details", { style: "margin-top:.6rem" }, h("summary", !held.length ? "Attach the record" : wordless ? "Add the exact words" : "Complete or add to the proof"));
      d.addEventListener("toggle", function () { if (d.open && d.children.length === 1) d.append(build()); });
      c.append(d);
    }
    return c;
  }

  // ── the family, the files ──
  function save(f) { var a = h("a", { href: URL.createObjectURL(new Blob([f.content])), download: f.filename }); a.click(); setTimeout(function () { URL.revokeObjectURL(a.href); }, 5000); }
  function drawMore() {
    var box = h("div");
    var get = function (fmt) { return function () { run(this, async function () { save(V.role ? await ask("export", { format: fmt }) : await answer(await fetch("/family/export?format=" + fmt + "&id=" + V.id))); }); }; };
    box.append(h("div.card", h("h3", "Take it with you"), h("p.hint", V.role ? "GEDCOM opens in every family tree program and holds the confirmed tree with its proofs. JSON holds everything, the leads and the log too. Both name living people, so mind who you give them to." : "The confirmed tree with its proofs. Living people are withheld."),
      h("div.row", h("button.main", { onclick: get("gedcom") }, "Download GEDCOM"), h("button", { onclick: get("json") }, "Download JSON"))));
    if (!V.role) return box;
    if (can()) {
      var file = h("input", { type: "file", accept: ".ged,.json" });
      box.append(on(h("form.card", h("h3", "Bring in a file"), h("p.hint", "People and links from a GEDCOM file arrive as leads. Each joins the tree when you confirm it against its record. A JSON file saved from here restores a tree when this one has no links yet."), h("label", "GEDCOM or JSON, up to 3 MB", file), h("div.row", h("button.main", "Bring it in"))), async function () {
        var f = file.files[0]; if (!f) throw new Error("Choose a file first."); if (f.size > 3e6) throw new Error("This file is over 3 MB.");
        var r = await ask("import", { name: f.name, content: await f.text() });
        await reload("Brought in " + r.people + " people, " + r.links + " links and " + r.facts + " facts. " + (r.confirmed ? r.confirmed + " are confirmed." : "All are leads until you confirm them."));
      }));
    }
    var fam = h("div.card", h("h3", "The family"));
    V.members.forEach(function (m) {
      var role = V.role === "owner" ? pick([["owner", "Owner"], ["reviewer", "Reviewer"], ["contributor", "Contributor"], ["reader", "Reader"], ["remove", "Remove"]], m.role) : null;
      if (role) { role.style.width = "auto"; role.setAttribute("aria-label", "Role of " + m.handle); role.onchange = function () { run(null, async function () { try { await ask("member", { member: m.id, role: role.value }); await open(V.id); } catch (e) { role.value = m.role; throw e; } }); }; }
      fam.append(h("div.row", h("span", m.handle + (m.id === V.me ? " (you)" : "")), role || h("span.tag", m.role)));
    });
    if (V.role === "owner") {
      var as = pick([["contributor", "Can propose additions"], ["reviewer", "Can also accept them"], ["reader", "Can only look"]]), out = h("div");
      fam.append(h("label", "Invite a relative who", as), h("div.row", h("button.main", { onclick: function () { run(this, async function () {
        var r = await ask("invite", { role: as.value }), link = location.origin + "/family.html#tree=" + V.id + "&code=" + r.code, field = h("input", { value: link, readOnly: true, "aria-label": "Invitation link", onclick: function () { this.select(); } });
        out.replaceChildren(h("p.hint", "Send this link to one person. It works once, until " + day(r.until) + "."), field, h("button", { onclick: function () { run(this, async function () { await navigator.clipboard.writeText(link); say("Copied.", "good"); }); } }, "Copy"));
      }); } }, "Make an invitation link")), out);
    }
    box.append(fam);
    if (V.role === "owner") {
      var title = h("input", { value: V.title, maxLength: 200 }), self = pick(people("Nobody yet"), V.self), pub = h("input", { type: "checkbox", checked: V.public }), liv = pick([["hide", "Hidden"], ["name", "Shown by name only"]], V.living);
      box.append(on(h("form.card", h("h3", "Settings"), h("label", "Name of the tree", title), h("label", "The person the tree starts from", self), h("label", "Living people, in the public view", liv), h("label.tick", pub, "Let anyone with the link see the confirmed tree"),
        h("p.hint", "The public view leaves out the leads, the log, the family's names, and every detail of anyone who may be living. It covers the names of living people in quotations when this tree knows them. An obituary can name people it does not know, so read your quotations before you open the tree."),
        V.public ? h("p", "Public address: ", h("code", location.origin + "/family.html#tree=" + V.id)) : "", h("div.row", h("button.main", "Save"))), async function () {
        var d = { title: title.value, living: liv.value, public: pub.checked }; if (self.value) d.self = self.value;
        focus = null; await ask("settings", d); await reload("Saved.");
      }));
      var t = h("input", { "aria-label": "Name of the tree", placeholder: V.title });
      box.append(h("details.card", h("summary", "Delete this tree"), h("p", "This removes the tree for everyone and cannot be undone. Download it first. Type its name to go on."), t,
        h("div.row", h("button.bad", { onclick: function () { run(this, async function () { await ask("delete", { title: t.value }); history.replaceState(null, "", location.pathname); await list(); say("The tree is gone.", "good"); }); } }, "Delete it"))));
    }
    box.append(h("details.card", h("summary", "Who did what, and when"), h("ul.log", V.log.slice().reverse().map(function (l) { return h("li", day(l.at) + ", " + (V.handles[l.by] || "someone") + " " + l.did + (l.about ? ": " + l.about : "")); }))));
    box.append(h("div.row", h("button", { onclick: function () { run(this, async function () { history.replaceState(null, "", location.pathname); hash = new URLSearchParams(); await list(); }); } }, "All my trees")));
    return box;
  }

  // ── start ──
  $("seen").onchange = function () { $("phrase").type = this.checked ? "text" : "password"; };
  on($("signin"), async function () {
    me = await derive($("phrase").value); $("phrase").value = "";
    if ($("stay").checked) { try { localStorage.setItem(KEY, JSON.stringify(me)); } catch (e) { /* this visit only */ } }
    say(""); await begin();
  });
  on($("joinform"), async function () { await ask("join", { code: hash.get("code"), handle: $("joinname").value }, hash.get("tree")); await open(hash.get("tree")); say("Welcome. You can add what you know under Add.", "good"); });
  on($("create"), async function () { var r = await ask("create", { title: $("c-title").value, handle: $("c-handle").value, name: $("c-name").value }, ""); await open(r.tree); });
  $("signout").onclick = function () { me = null; V = null; try { localStorage.removeItem(KEY); } catch (e) { /* nothing kept */ } hash = new URLSearchParams(); say(""); $("title").textContent = "Only what a record states"; only("door"); };
  window.addEventListener("hashchange", function () { hash = new URLSearchParams(location.hash.slice(1)); run(null, begin); });
  try { me = JSON.parse(localStorage.getItem(KEY) || "null"); } catch (e) { me = null; }
  run(null, begin);
})();
