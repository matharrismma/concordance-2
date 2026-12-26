// GEDCOM is the format every family tree program can read. Export: proven links only, with sources. Import: names and links as leads.
const Gedcom = {
  out(d, isProven) {
    const L = ['0 HEAD', '1 SOUR NarrowHighwayFamilyTree', '1 GEDC', '2 VERS 5.5.1', '2 FORM LINEAGE-LINKED', '1 CHAR UTF-8', '1 SUBM @U1@', '0 @U1@ SUBM', '1 NAME Family tree keeper'];
    const one = s => String(s || '').replace(/\s+/g, ' ').replace(/@/g, '@@');
    const long = (lv, tag, s) => { const w = Array.from(one(s)); L.push(`${lv} ${tag} ${w.splice(0, 180).join('')}`); while (w.length) L.push(`${lv + 1} CONC ${w.splice(0, 180).join('')}`); };
    const pid = {}, sid = {}; let n = 0;
    for (const p of Object.keys(d.people)) pid[p] = `@I${++n}@`;
    n = 0; for (const r of Object.keys(d.records)) sid[r] = `@S${++n}@`;
    const fams = {};
    for (const l of Object.values(d.links)) if (l.rel === 'parent' && isProven(l)) (fams[l.a] ||= []).push(l);
    const byPair = {};
    for (const [kid, ls] of Object.entries(fams)) { const k = ls.map(l => l.b).sort().join('|'); (byPair[k] ||= []).push([kid, ls]); }
    const famc = {}, fs = {}; let fn = 0; const F = [];
    for (const [k, kids] of Object.entries(byPair)) {
      const id = `@F${++fn}@`, ps = k.split('|'); F.push(`0 ${id} FAM`);
      ps.forEach((p, i) => { F.push(`1 ${i ? 'WIFE' : 'HUSB'} ${pid[p]}`); (fs[p] ||= []).push(id); });
      kids.forEach(([c]) => { F.push(`1 CHIL ${pid[c]}`); famc[c] = id; });
    }
    for (const p of Object.values(d.people)) {
      L.push(`0 ${pid[p.id]} INDI`);
      const w = one(p.n).split(' '), last = w.pop();
      L.push(p.living ? '1 NAME Living //' : `1 NAME ${w.join(' ')} /${last}/`);
      if (!p.living) {
        if (p.by) L.push('1 BIRT', `2 DATE ${p.by}`);
        if (p.dy) L.push('1 DEAT', `2 DATE ${p.dy}`); else if (p.died) L.push('1 DEAT Y');
        for (const f of [p.d, ...(p.facts || [])].filter(Boolean)) long(1, 'NOTE', f);
        for (const r of p.recs || []) if (sid[r]) L.push(`1 SOUR ${sid[r]}`);
      }
      if (famc[p.id]) { L.push(`1 FAMC ${famc[p.id]}`); }
      for (const l of fams[p.id] || []) for (const r of l.recs) if (sid[r]) { L.push(`1 SOUR ${sid[r]}`); long(2, 'PAGE', 'Proof of parent: ' + l.says); }
      for (const f of fs[p.id] || []) L.push(`1 FAMS ${f}`);
    }
    L.push(...F);
    for (const r of Object.values(d.records)) { L.push(`0 ${sid[r.id]} SOUR`); long(1, 'TITL', r.t); if (r.u) long(1, 'PUBL', r.u); if (r.says) long(1, 'NOTE', r.says); }
    L.push('0 TRLR'); return L.join('\n') + '\n';
  },
  in(text) {
    const people = {}, links = {}, X = {}; let cur = null, sub = '', hidden = 0;
    const key = s => 'g' + s.replace(/[^A-Za-z0-9]/g, '').toLowerCase();
    for (const raw of text.replace(/^\uFEFF/, '').split(/\r\n|\r|\n/)) {
      const m = raw.match(/^\s*(\d+)\s+(?:(@[^@]+@)\s+)?(\S+)(?:\s(.*))?$/); if (!m) continue;
      const [, lv, id, tag, val = ''] = m;
      if (lv === '0') { cur = id ? X[id] = { id, tag, kids: [], par: [] } : null; sub = ''; continue; }
      if (!cur) continue;
      if (lv === '1') {
        sub = tag;
        if (tag === 'NAME' && !cur.name) cur.name = val.replace(/\//g, '').replace(/\s+/g, ' ').trim();
        if (tag === 'DEAT' || tag === 'BURI') cur.dead = true;
        if (tag === 'HUSB' || tag === 'WIFE') cur.par.push(val.trim());
        if (tag === 'CHIL') cur.kids.push(val.trim());
      } else if (lv === '2' && tag === 'DATE') {
        const y = +(val.match(/\b(1[0-9]\d\d|20\d\d)\b/) || [])[1];
        if (y && sub === 'BIRT') cur.by = y; if (y && sub === 'DEAT') cur.dy = y;
      }
    }
    for (const r of Object.values(X)) if (r.tag === 'INDI') {
      const p = { id: key(r.id), n: r.name || 'Name not given', d: '', facts: [], recs: [] };
      if (r.by) p.by = r.by; if (r.dy) p.dy = r.dy; if (r.dead) p.died = true;
      if (RULES.isLiving(p)) { hidden++; people[p.id] = { id: p.id, n: '', living: true }; } else { p.died = true; people[p.id] = p; }
    }
    for (const r of Object.values(X)) if (r.tag === 'FAM') for (const c of r.kids) for (const b of r.par) {
      const a = key(c), q = key(b); if (!people[a] || !people[q]) continue;
      links[a + '-' + q] = { id: a + '-' + q, rel: 'parent', a, b: q, basis: 'stated', says: '', recs: [], match: [], ok: false };
    }
    return { people, links, hidden };
  }
};
if (typeof module !== 'undefined') { globalThis.RULES ||= require('./family-rules.js'); module.exports = Gedcom; }
