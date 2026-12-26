/* The genetic tree: read a person's own DNA file in the browser and place it on the open father's-line and mother's-line
   trees (site/genes, built by tools/build_gene_trees.py). Nothing here sends a file, a letter of it or a result anywhere.

   The rule is the record tree's: a step stands when a named mutation, read in this file, shows it. A branch the file cannot
   read is not guessed at; a branch one letter alone points to is a lead. */
(function (root, make) { if (typeof module === "object") module.exports = make(); else root.Genes = make(); })(this, function () {
  "use strict";
  var AGAINST = 3;                      // a letter that contradicts a branch weighs as much as three that agree
  var MARGIN = { y: 1, mt: 2 };         // the mother's line has few letters, and some change often

  /* the built file, with each branch's mutations read once: {name, at, from, to}, `at` 0 when its place is not known */
  function open(raw) {
    var T = { tree: raw.tree, version: raw.version, name: raw.n, up: raw.p, formed: raw.f || [], shared: raw.t || [], raw: raw.m, down: raw.n.map(function () { return []; }), row: {}, marks: [] };
    raw.p.forEach(function (p, i) { if (p >= 0) T.down[p].push(i); });
    raw.n.forEach(function (n, i) { T.row[n.toUpperCase()] = i; });
    return T;
  }
  function marks(T, i) {
    if (T.marks[i]) return T.marks[i];
    return (T.marks[i] = !T.raw[i] ? [] : T.raw[i].split(",").map(function (s) {
      var m = /^(?:(.+) )?(\d+)([ACGT])([ACGT])$/.exec(s);
      if (!m) return { name: s, at: 0 };
      return { name: m[1] || m[3] + m[2] + m[4], at: +m[2], from: m[3], to: m[4] };
    }));
  }
  function path(T, i) { var out = []; for (; i >= 0; i = T.up[i]) out.unshift(i); return out; }
  /* a branch by its name, or by a mutation that defines it: "R-M269", "r-m269", "M269" */
  function find(T, text) {
    var q = String(text || "").trim().toUpperCase();
    if (!q) return -1;
    if (q in T.row) return T.row[q];
    var bare = q.replace(/^[A-T]\d?[A-Z]?-/, "");
    if (!T.byMark) {
      T.byMark = {};
      T.raw.forEach(function (_, i) { marks(T, i).forEach(function (m) { m.name.toUpperCase().split("/").forEach(function (n) { (T.byMark[n] = T.byMark[n] || []).push(i); }); }); });
    }
    // the same mutation can have happened on more than one line: the letter in front says which
    var all = T.byMark[bare] || [], same = all.filter(function (i) { return T.name[i][0] === q[0]; });
    if (bare !== q ? same.length : all.length) return bare !== q ? same[0] : all[0];
    return -1;
  }

  /* read a raw file: 23andMe, AncestryDNA, MyHeritage, FamilyTreeDNA, Living DNA, or a VCF. Only the Y and the
     mitochondrial letters are kept. */
  function read(text) {
    var y = {}, mt = {}, build = 0, ny = 0, nm = 0, vcf = /^##fileformat=VCF/i.test(text), col = null, start = 0, end;
    if (/build\s*38|GRCh38|hg38/i.test(text.slice(0, 20000))) build = 38;
    else if (/build\s*37|GRCh37|hg19|b37|hs37|37\.1/i.test(text.slice(0, 20000))) build = 37;
    else if (/build\s*36|hg18|NCBI36/i.test(text.slice(0, 20000))) build = 36;
    while (start < text.length) {
      end = text.indexOf("\n", start); if (end < 0) end = text.length;
      var line = text.slice(start, end).replace(/\r$/, ""); start = end + 1;
      if (!line || (line[0] === "#" && !vcf)) continue;
      if (vcf && line[0] === "#") continue;
      var c = line.replace(/"/g, "").split(line.indexOf("\t") >= 0 ? "\t" : ","), chr, pos, g;
      if (vcf) {
        if (c.length < 10) continue;
        var gt = c[9].split(":")[0].split(/[\/|]/), alleles = [c[3]].concat(c[4].split(","));
        chr = c[0]; pos = +c[1]; g = gt.map(function (n) { return alleles[+n] || "-"; }); g = g.every(function (x) { return x === g[0]; }) ? g[0] : "-";
      } else {
        if (c.length < 4 || !/^\d+$/.test(c[2])) continue;
        chr = c[1]; pos = +c[2]; g = c[4] !== undefined && /^[ACGT]$/.test(c[4]) ? c[3] + c[4] : c[3];
        if (g.length === 2) g = g[0] === g[1] ? g[0] : "-";
      }
      if (!/^[ACGT]$/.test(g)) continue;
      chr = chr.toUpperCase().replace(/^CHR/, "");
      if (chr === "Y" || chr === "24") { if (!(pos in y)) ny++; y[pos] = g; }
      else if (chr === "MT" || chr === "M" || chr === "26") { if (!(pos in mt)) nm++; mt[pos] = g; }
    }
    return { build: build, y: y, mt: mt, counts: { y: ny, mt: nm } };
  }

  /* Walk every branch once, keeping what the letters say about the whole way down to it. At a place that changed more than
     once on the way, only the last change counts. */
  function place(T, letters) {
    var held = {}, best = { row: 0, score: 0 }, scores = new Int32Array(T.name.length), score = 0, stack = [[0, 0]], undo = [];
    function worth(at, to) { return letters[at] === to ? 1 : -AGAINST; }
    while (stack.length) {
      var top = stack[stack.length - 1], i = top[0];
      if (top[1] === 0) {
        var back = [score];
        marks(T, i).forEach(function (m) {
          if (!m.at || !(m.at in letters) || (letters[m.at] !== m.to && letters[m.at] !== m.from && T.tree === "y")) return;
          var was = held[m.at]; back.push([m.at, was]);
          if (was) score -= worth(m.at, was);
          held[m.at] = m.to; score += worth(m.at, m.to);
        });
        undo.push(back); scores[i] = score;
        if (score > best.score) best = { row: i, score: score };
      }
      if (top[1] < T.down[i].length) stack.push([T.down[i][top[1]++], 0]);
      else {
        undo[undo.length - 1].slice(1).reverse().forEach(function (b) { if (b[1] === undefined) delete held[b[0]]; else held[b[0]] = b[1]; });
        score = undo.pop()[0]; stack.pop();
      }
    }
    // Sure only as far as every branch within MARGIN letters of the best agrees: a rival that close, or a last step that
    // rests on so little, is not settled by one misread letter.
    var sure = best.row, on = {};
    path(T, sure).forEach(function (i) { on[i] = 1; });
    scores.forEach(function (s, i) {
      if (s < best.score - MARGIN[T.tree] || i === best.row) return;
      while (!on[i]) i = T.up[i];
      if (T.up[sure] >= 0 && i < sure) sure = i;
    });
    var got = explain(T, letters, best.row), k = got.steps.findIndex(function (s) { return s.row === sure; });
    while (k > 0 && got.steps[k].state !== "shown") k--;
    got.sure = got.steps[k].row; return got;
  }
  /* the way down to a branch, each step with what this file read there */
  function explain(T, letters, row) {
    var way = path(T, row), later = {};
    way.forEach(function (i, k) { marks(T, i).forEach(function (m) { if (m.at) later[m.at] = k; }); });
    var steps = way.map(function (i, k) {
      var s = { row: i, branch: T.name[i], shows: [], against: [], marks: marks(T, i).length };
      marks(T, i).forEach(function (m) {
        if (!m.at || !(m.at in letters) || later[m.at] !== k) return;
        (letters[m.at] === m.to ? s.shows : s.against).push(m);
      });
      s.state = !s.shows.length ? (s.against.length ? "against" : "unread") : s.against.length >= s.shows.length ? "mixed" : "shown";
      return s;
    });
    var last = steps.length - 1;
    var ruled = [], open = [];
    T.down[row].forEach(function (c) {
      var r = marks(T, c).filter(function (m) { return m.at && m.at in letters; });
      (r.length ? ruled : open).push(c);
    });
    return { row: row, sure: row, steps: steps, ruled: ruled, open: open,
      read: steps.reduce(function (n, s) { return n + s.shows.length; }, 0), against: steps.reduce(function (n, s) { return n + s.against.length; }, 0) };
  }

  /* how two branches stand to each other */
  function compare(T, a, b) {
    var pa = path(T, a), pb = path(T, b), k = 0;
    while (k < pa.length && k < pb.length && pa[k] === pb[k]) k++;
    var meet = pa[k - 1], n = function (p) { return p.slice(k).reduce(function (s, i) { return s + marks(T, i).length; }, 0); };
    return { meet: meet, same: meet === a || meet === b, apart: n(pa) + n(pb), years: T.shared[meet] || 0 };
  }

  /* the house's canonical form (docs/SEAL_SPEC.md in Concordance V3), for records that hold text, whole numbers, true and
     false: sorted keys, no spaces, UTF-8. Its SHA-256 is the seal, and tools/verify_seal.py re-checks it. */
  function canonical(v) {
    if (Array.isArray(v)) return "[" + v.map(canonical).join(",") + "]";
    if (v && typeof v === "object") return "{" + Object.keys(v).filter(function (k) { return k !== "content_hash" && k !== "permanent_ref"; }).sort().map(function (k) { return JSON.stringify(k) + ":" + canonical(v[k]); }).join(",") + "}";
    if (typeof v === "number" && !Number.isSafeInteger(v)) throw new Error("a sealed record holds whole numbers only");
    return JSON.stringify(v);
  }
  async function seal(record) {
    var d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(canonical(record)));
    return Array.from(new Uint8Array(d)).map(function (b) { return b.toString(16).padStart(2, "0"); }).join("");
  }
  /* what a placement rests on, sealed. It holds letters of the person's DNA, so it stays with them */
  async function proof(T, got, who) {
    var rec = { kind: "genetic_placement", tree: T.tree === "y" ? "YFull YTree" : "mitoLEAF", version: T.version, who: who || "", branch: T.name[got.sure], lead: got.sure === got.row ? "" : T.name[got.row],
      steps: got.steps.filter(function (s) { return s.shows.length || s.against.length; }).map(function (s) {
        var line = function (m) { return m.name + " at " + m.at + ": " + m.from + " to " + m.to; };
        return { branch: s.branch, shows: s.shows.map(line), against: s.against.map(line) };
      }) };
    rec.content_hash = await seal(rec);
    return rec;
  }

  var kept = {};
  async function load(tree) {
    if (kept[tree]) return kept[tree];
    var r = await fetch("/genes/" + tree + ".json.gz"); if (!r.ok) throw new Error("The tree did not load. Try again.");
    var b = new Uint8Array(await r.arrayBuffer()), text;
    // a proxy may have unpacked it on the way
    if (b[0] === 0x1f && b[1] === 0x8b) text = await new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream("gzip"))).text();
    else text = new TextDecoder().decode(b);
    return (kept[tree] = open(JSON.parse(text)));
  }
  return { open: open, load: load, read: read, place: place, explain: explain, find: find, path: path, marks: marks, compare: compare, seal: seal, canonical: canonical, proof: proof };
});
