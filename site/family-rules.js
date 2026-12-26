// The proof rules, as the page runs them. src/concordance/kin_rules.py is the same set, run by the server before a
// link is approved; tests/test_kin.py runs both over the same cases and holds the sentences equal.
// A link counts as proven only when check() finds nothing missing AND a keeper has approved it.
const RULES = {
  // Things that can show a record is about our person and not a namesake.
  match: ['Full name', 'Age or birth date', 'Place', 'Husband or wife', 'Children', 'Brothers or sisters', 'Parents named elsewhere', 'Work or military service'],
  types: ['Census', 'Obituary or newspaper', 'Birth, marriage or death record', 'Will, land or court record', 'Military or pension file', 'Church or cemetery record', 'Index entry', 'First-hand knowledge', 'Someone else’s tree'],

  // living unless a death is known or the person was born over 110 years ago
  isLiving(p, now = new Date().getFullYear()) {
    if (p.living) return true;
    if (p.died) return false;
    if (p.by && now - p.by > 110) return false;
    return true;
  },

  // Returns a list of plain sentences saying what is missing. Empty means the proof is complete.
  check(link, people, records, links) {
    const miss = [];
    const child = people[link.a], parent = people[link.b];
    if (!child || !parent) return ['Both people must be in the tree file.'];
    if (link.a === link.b) return ['A person cannot be their own parent.'];
    const recs = [...new Set(link.recs || [])].map(id => records[id]).filter(Boolean);
    const real = recs.filter(r => r.type !== 'Index entry' && r.type !== 'Someone else’s tree');
    const first = recs.some(r => r.type === 'First-hand knowledge');
    if (!recs.length) miss.push('Attach a record.');
    else if (!real.length) miss.push('An index entry or someone else’s tree is not enough alone. Attach the record it points to.');
    if (first && real.every(r => r.type === 'First-hand knowledge') && !child.living)
      miss.push('First-hand knowledge only proves the parents of someone living. Attach a record.');
    if (link.basis === 'together') {
      if (recs.length < 2) miss.push('Reading several records together needs at least two.');
      if ((link.says || '').trim().length < 60) miss.push('Explain, record by record, how they add up.');
    } else if ((link.says || '').trim().length < 15) miss.push('Write what the record says about the relationship.');
    if (!first && new Set(link.match || []).size < 2) miss.push('Tick at least two details that show it is the same person.');
    if (link.rel === 'parent') {
      if (child.by && parent.by && child.by - parent.by < 12) miss.push('The birth years do not fit: the parent would have been under 12.');
      if (child.by && parent.dy && child.by - parent.dy > 1) miss.push('The parent died before the child was born.');
      if (RULES.above(link.b, links).has(link.a)) miss.push('This would make someone their own ancestor.');
      const others = Object.values(links).filter(l => l.id !== link.id && l.rel === 'parent' && l.a === link.a && l.ok && l.b !== link.b);
      if (new Set(others.map(l => l.b)).size >= 2) miss.push('This person already has two proven parents.');
    }
    return miss;
  },
  proven(link, people, records, links) {
    return !!link.ok && !RULES.check(link, people, records, links).length;
  },
  // everyone above a person, following approved links
  above(id, links, seen = new Set()) {
    for (const l of Object.values(links))
      if (l.rel === 'parent' && l.ok && l.a === id && !seen.has(l.b)) { seen.add(l.b); RULES.above(l.b, links, seen); }
    return seen;
  },
  // The code used by the 1880, 1900, 1910 and 1920 census card films
  soundex(name) {
    const s = String(name).toUpperCase().replace(/[^A-Z]/g, '');
    if (!s) return '';
    const c = ch => 'BFPV'.includes(ch) ? 1 : 'CGJKQSXZ'.includes(ch) ? 2 : 'DT'.includes(ch) ? 3 : ch === 'L' ? 4 : 'MN'.includes(ch) ? 5 : ch === 'R' ? 6 : 0;
    let out = s[0], prev = c(s[0]);
    for (const ch of s.slice(1)) {
      const k = c(ch);
      if (k && k !== prev) out += k;
      if (!'HW'.includes(ch)) prev = k;
    }
    return (out + '000').slice(0, 4);
  }
};
if (typeof module !== 'undefined') module.exports = RULES;
