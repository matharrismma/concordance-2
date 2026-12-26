// The family tree page: the tree, adding from a record, review, leads, finding records, sharing, and taking it with you.
// The rules are in family-rules.js, where the tree is kept is in family-store.js, and GEDCOM is in family-gedcom.js.
{
const $ = s => document.querySelector(s), main = $('#main'), page = $('#fam');
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const web = u => /^https?:\/\//i.test(u || '') ? u : '';
const uid = p => p + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
const D = () => Store.data, vals = c => Object.values(D()[c]);
let focus = '', picked = '', q = { last: '', first: '', from: '', to: '', near: false }, hits = null, own = null, view = '';
let mine = {}; try { mine = JSON.parse(localStorage.getItem('nh-family-names') || '{}'); } catch {}

const miss = (l, d = D()) => RULES.check(l, d.people, d.records, d.links);
const ok = l => RULES.proven(l, D().people, D().records, D().links);
const parents = id => vals('links').filter(l => l.rel === 'parent' && l.a === id && ok(l));
const kids = id => vals('links').filter(l => l.rel === 'parent' && l.b === id && ok(l));
function name(id, d = D()) {
  const p = d.people[id]; if (!p) return 'Unknown person';
  if (!p.living) return p.n || 'Name not given';
  if (mine[id]) return mine[id];
  const near = Object.values(d.links).filter(l => l.a === id && d.people[l.b] && !d.people[l.b].living).map(l => d.people[l.b].n);
  return near.length ? 'Living child of ' + near[0] : 'Living relative';
}
const sorted = () => vals('people').sort((a, b) => name(a.id).localeCompare(name(b.id)));
const options = (sel, first) => `<option value="">${first}</option>` + sorted().map(p => `<option value="${esc(p.id)}"${p.id === sel ? ' selected' : ''}>${esc(name(p.id))}${p.by ? ', b. ' + p.by : ''}</option>`).join('');
function defaultFocus() {
  const l = vals('links').filter(ok), kidsOf = new Set(l.map(x => x.b));
  const tips = [...new Set(l.map(x => x.a))].filter(a => !kidsOf.has(a));
  tips.sort((a, b) => RULES.above(b, D().links).size - RULES.above(a, D().links).size);
  return tips[0] || vals('people')[0]?.id || '';
}
let toastT;
function toast(t, undo) {
  const el = $('#fam-toast'); el.hidden = false; el.textContent = t; clearTimeout(toastT);
  if (undo) { const b = document.createElement('button'); b.textContent = 'Undo'; b.onclick = async () => { await save(undo); }; el.append(b); }
  toastT = setTimeout(() => el.hidden = true, undo ? 9000 : 5000);
}
async function save(ops, msg) {
  try { const back = typeof ops === 'function' ? await ops() : await Store.write(ops); draw(); toast(msg || 'Undone.', msg ? back : null); return true; }
  catch (e) { toast('That did not save. ' + e.message); return false; }
}
const shared = () => Store.kind === 'shared', canAdd = () => !shared() || Store.tree.role !== 'reader';

/* Tree */
function ped(id, depth, seen = []) {
  const p = D().people[id], up = seen.includes(id) ? [] : parents(id);
  const card = `<button class="card" data-pick="${esc(id)}" aria-pressed="${id === picked}">${esc(name(id))}<span>${esc(p.living ? 'Details left out' : p.d || [p.by && 'Born ' + p.by, p.dy && 'died ' + p.dy].filter(Boolean).join(', ') || 'No dates yet')}</span></button>`;
  if (!depth) return `<div class="ped">${card}${up.length ? `<button class="more" data-focus="${esc(id)}" aria-label="Show the parents of ${esc(name(id))}">Older</button>` : ''}</div>`;
  const slots = up.map(l => ped(l.b, depth - 1, [...seen, id]));
  if (up.length < 2) slots.push(`<div class="ped"><button class="card gap" data-addparent="${esc(id)}"${canAdd() ? '' : ' disabled'}>${up.length ? 'Other parent' : 'Parents'} not proven yet. Add a record.</button></div>`);
  return `<div class="ped">${card}<div class="ups">${slots.join('')}</div></div>`;
}
const rec = id => { const r = D().records[id]; return !r ? '' : `<details><summary>${esc(r.t)}</summary><p class="soft">${esc(r.type)}${r.by ? '. Added by ' + esc(r.by) : ''}</p><p>${esc(r.says)}</p>${web(r.u) ? `<p><a href="${esc(r.u)}" target="_blank" rel="noopener">Open the source</a></p>` : ''}</details>`; };
const proof = (l, title) => `<section><h3>${esc(title)}</h3><p>${esc(l.says)}</p>${l.clash ? `<p><strong>What disagrees:</strong> ${esc(l.clash)}</p>` : ''}${l.match?.length ? `<p class="soft">Matched on: ${esc(l.match.join(', ').toLowerCase())}.${l.basis === 'together' ? ' Several records read together.' : ''}${l.by ? ' Added by ' + esc(l.by) + (l.at ? ', ' + esc(l.at) : '') + '.' : ''}${l.okby ? ' Approved by ' + esc(l.okby) + ', ' + esc(l.okat) + '.' : ''}</p>` : ''}${(l.recs || []).map(rec).join('')}${Store.keeper ? `<button class="txt" data-unlink="${esc(l.id)}">Move this link to leads</button>` : ''}</section>`;
function panel(id) {
  const p = D().people[id]; if (!p) return '';
  const up = parents(id), dn = kids(id), leads = vals('notes').filter(n => n.p === id), shown = new Set(up.flatMap(l => l.recs || []));
  return `<h2>${esc(name(id))}</h2>
  ${p.living ? `<p>This person is living, so the tree keeps no name, dates or places.</p><label>A name only you see <small>kept in this browser, never shared or exported</small><input id="myname" value="${esc(mine[id] || '')}" autocomplete="off"></label>`
    : `<p>${esc(p.d || '')}</p>${p.facts?.length ? `<ul>${p.facts.map(f => `<li>${esc(f)}</li>`).join('')}</ul>` : ''}`}
  <div class="acts">${id !== focus ? `<button data-focus="${esc(id)}">Start the tree here</button>` : ''}${canAdd() ? `<button data-addparent="${esc(id)}">Add a parent</button><button data-addchild="${esc(id)}">Add a child</button>` : ''}${p.living ? '' : `<button data-find="${esc(id)}">Find records</button>`}${Store.keeper ? `<button data-edit="${esc(id)}">${p.living ? 'This person has died' : 'Edit'}</button>` : ''}</div>
  <div id="edit"></div>
  ${up.map(l => proof(l, D().people[l.b].living ? 'Child of a living relative' : 'Child of ' + name(l.b))).join('')}
  ${dn.length ? `<section><h3>Children in the tree</h3><div class="acts">${dn.map(l => `<button data-pick="${esc(l.a)}">${esc(name(l.a))}</button>`).join('')}</div></section>` : ''}
  ${!p.living && p.recs?.some(r => !shown.has(r)) ? `<section><h3>Other records</h3>${p.recs.filter(r => !shown.has(r)).map(rec).join('')}</section>` : ''}
  ${leads.length ? `<section><h3>Leads, not proven</h3>${leads.map(n => `<p>${esc(n.t)}</p>`).join('')}<a href="#leads">See why</a></section>` : ''}`;
}
function tree() {
  if (!vals('people').length) {
    main.innerHTML = `<h2>Start with someone you can prove</h2><p>Enter a parent and child that a census page, obituary or certificate names together. The tree grows one record at a time. Living people are kept without names or dates.</p>${shared() ? '' : '<p>Your tree stays in this browser. There is no account. You can invite family to work on it with you when you want to.</p>'}<div class="acts">${canAdd() ? '<button class="main" data-go="add">Add the first record</button>' : ''}${Store.keeper ? '<button data-go="data">Bring in a tree file</button>' : ''}<button data-go="share">${shared() ? 'Who is in this tree' : 'Open or start a shared tree'}</button></div>`; return;
  }
  if (!D().people[focus]) focus = defaultFocus(); if (!D().people[picked]) picked = focus;
  main.innerHTML = `<div class="bar"><label style="flex:1 1 260px;max-width:420px">Start the tree at<select id="focus">${options(focus, 'Choose a person')}</select></label><button data-focus="${esc(defaultFocus())}">Newest generation</button></div>
  <div class="view"><div class="chart" tabindex="0" aria-label="Family tree chart">${ped(focus, innerWidth < 700 ? 2 : 3)}</div><div class="panel" id="panel">${panel(picked)}</div></div>`;
}

/* Add */
let F = null;
const blank = () => ({ sub: '', n: '', by: '', dy: '', state: 'died', rec: '', rtype: 'Obituary or newspaper', rt: '', ru: '', rsays: '', more: [], rels: [{ how: 'child', id: '', n: '', by: '', state: 'died' }], says: '', clash: '', match: [], basis: 'stated', who: '', lid: '' });
try { F = JSON.parse(localStorage.getItem('nh-family-draft') || 'null'); } catch {}
F = { ...blank(), ...F };
const keepDraft = () => { try { localStorage.setItem('nh-family-draft', JSON.stringify(F)); } catch {} };
const inp = (k, label, hint = '', attrs = '') => `<label>${label}${hint ? ` <small>${hint}</small>` : ''}<input id="f-${k}" data-f="${k}" value="${esc(F[k])}" ${attrs}></label>`;
const stateSel = (k, v) => `<label>Has this person died?<select id="f-${k}" data-f="${k}"><option value="died"${v === 'died' ? ' selected' : ''}>Yes</option><option value="living"${v === 'living' ? ' selected' : ''}>No, or not sure</option></select></label>`;
const recOpts = sel => vals('records').sort((a, b) => a.t.localeCompare(b.t)).map(r => `<option value="${esc(r.id)}"${r.id === sel ? ' selected' : ''}>${esc(r.t)}</option>`).join('');
function add() {
  if (!canAdd()) { main.innerHTML = '<h2>You are reading this tree</h2><p>A keeper can change that, so you can send additions for review.</p>'; return; }
  const year = 'inputmode="numeric" maxlength="4"';
  main.innerHTML = `<h2>Add people from a record</h2><p>One record can add a whole family. An obituary often names the parents, the children and the brothers and sisters.</p>
  <form class="add" id="addform" novalidate>
  <fieldset><legend>Who is the record about?</legend>
    <label>Person<select id="f-sub" data-f="sub" data-re>${options(F.sub, 'Someone new')}</select></label>
    ${F.sub ? '' : `<div class="two">${inp('n', 'Full name', '', F.state === 'living' ? 'disabled' : '')}${stateSel('state', F.state)}</div>${F.state === 'living' ? '<p class="soft">Living people are kept without a name or dates.</p>' : `<div class="two">${inp('by', 'Birth year', 'if the record gives it', year)}${inp('dy', 'Death year', 'if known', year)}</div>`}`}
  </fieldset>
  <fieldset><legend>What is the record?</legend>
    <label>Record<select id="f-rec" data-f="rec" data-re><option value="">A new record</option>${recOpts(F.rec)}</select></label>
    ${F.rec ? '' : `<div class="two"><label>Kind of record<select id="f-rtype" data-f="rtype" data-re>${RULES.types.map(t => `<option${t === F.rtype ? ' selected' : ''}>${t}</option>`).join('')}</select></label>${inp('rt', 'Title', 'who, what and when')}</div>
    ${inp('ru', 'Link to the free online page', '', 'type="url" placeholder="https://"')}
    <label>What the record says <small>copy its exact words, leaving out anyone living</small><textarea id="f-rsays" data-f="rsays">${esc(F.rsays)}</textarea></label>`}
  </fieldset>
  <fieldset><legend>Who does it name as family?</legend>
    ${F.rels.map((r, i) => `<div class="rel"><div class="two"><label>The person above is the<select id="f-how${i}" data-r="${i}.how"><option value="child"${r.how === 'child' ? ' selected' : ''}>child of</option><option value="parent"${r.how === 'parent' ? ' selected' : ''}>parent of</option></select></label>
      <label>Relative<select id="f-rid${i}" data-r="${i}.id" data-re>${options(r.id, 'Someone new')}</select></label></div>
      ${r.id ? '' : `<div class="two">${r.state === 'living' ? '' : `<label>Full name<input id="f-rn${i}" data-r="${i}.n" value="${esc(r.n)}"></label><label>Birth year<input id="f-rby${i}" data-r="${i}.by" value="${esc(r.by)}" ${year}></label>`}<label>Has this person died?<select id="f-rst${i}" data-r="${i}.state" data-re><option value="died">Yes</option><option value="living"${r.state === 'living' ? ' selected' : ''}>No, or not sure</option></select></label></div>`}
      ${F.rels.length > 1 ? `<button type="button" class="txt" data-drop="${i}" style="justify-self:start">Remove this relative</button>` : ''}</div>`).join('')}
    <button type="button" data-morerel style="justify-self:start">Add another relative</button>
  </fieldset>
  <fieldset><legend>How does it prove the link?</legend>
    <label>The words that state the relationship<textarea id="f-says" data-f="says" placeholder="Listed as “son” in the home of…">${esc(F.says)}</textarea></label>
    <div><strong>What shows it is the same person, not a namesake?</strong><div class="ticks">${RULES.match.map((m, i) => `<label><input type="checkbox" id="f-m${i}" data-m="${esc(m)}"${F.match.includes(m) ? ' checked' : ''}>${m}</label>`).join('')}</div></div>
    <label style="display:flex;gap:10px;align-items:center;min-height:44px"><input type="checkbox" id="f-together" data-together${F.basis === 'together' ? ' checked' : ''}>No single record states it. It takes several read together.</label>
    ${F.basis === 'together' ? `<label>The other records <small>hold Ctrl or Command to choose several</small><select id="f-more" multiple size="6" data-more>${vals('records').map(r => `<option value="${esc(r.id)}"${F.more.includes(r.id) ? ' selected' : ''}>${esc(r.t)}</option>`).join('')}</select></label>` : ''}
    <label>Does any other record disagree? <small>optional</small><textarea id="f-clash" data-f="clash" style="min-height:60px">${esc(F.clash)}</textarea></label>
    ${shared() ? '' : inp('who', 'Your name or initials', 'so the family knows who added it')}
  </fieldset>
  <div><div id="verdict" aria-live="polite"></div><div class="acts"><button class="main" type="submit">Send for review</button>${Store.keeper ? '<button type="button" id="direct">Add to the tree now</button>' : ''}<button type="button" class="txt" data-clear>Clear the form</button></div></div>
  </form>`;
  verdict();
}
const yr = v => /^\d{4}$/.test(String(v).trim()) ? +v : undefined;
function newPerson(n, by, dy, state) {
  const id = uid('p'), p = { id, n: n.trim(), d: '', facts: [], recs: [] };
  if (yr(by)) p.by = yr(by); if (yr(dy)) p.dy = yr(dy); if (state !== 'living') p.died = true;
  return RULES.isLiving(p) ? { id, n: '', living: true } : p;
}
function bundle() {
  const b = { id: uid('b'), who: F.who.trim(), at: new Date().toLocaleDateString('en-CA'), people: {}, records: {}, links: {}, notes: {} }, stop = [];
  let sub = F.sub, rid = F.rec;
  if (!sub) { if (F.state !== 'living' && !F.n.trim()) stop.push('Name the person the record is about.'); const p = newPerson(F.n, F.by, F.dy, F.state); b.people[p.id] = p; sub = p.id; }
  if (!rid) {
    if (!F.rt.trim()) stop.push('Give the record a title.');
    if (F.ru.trim() && !web(F.ru.trim())) stop.push('The link should start with https://.');
    if (!F.ru.trim() && F.rtype !== 'First-hand knowledge') stop.push('Add the link to the record, so others can check it.');
    rid = uid('r'); b.records[rid] = { id: rid, t: F.rt.trim(), type: F.rtype, u: F.ru.trim(), says: F.rsays.trim(), by: F.who.trim() };
  }
  for (const r of F.rels) {
    let o = r.id;
    if (!o) { if (r.state !== 'living' && !r.n.trim()) { stop.push('Name the relative, or choose one from the list.'); continue; } const p = newPerson(r.n, r.by, '', r.state); b.people[p.id] = p; o = p.id; }
    const [a, z] = r.how === 'child' ? [sub, o] : [o, sub], id = F.lid || `${a}-${z}`;
    b.links[id] = { id, rel: 'parent', a, b: z, basis: F.basis, says: F.says.trim(), clash: F.clash.trim(), match: [...F.match], recs: [...new Set([rid, ...(F.basis === 'together' ? F.more : [])])], by: F.who.trim(), at: b.at, ok: false };
  }
  for (const p of Object.values(b.people)) if (!p.living) p.recs = [rid];
  if (F.lid ? D().links[F.lid]?.ok : Object.keys(b.links).some(id => D().links[id]?.ok)) stop.push('That link is already proven. Choose another relative.');
  return { b, stop: [...new Set(stop)] };
}
// What the tree would look like with a bundle in it. Its links are treated as approved, so clashes between them show.
// An addition brings what is new. It never writes over a person, a record or an approved link already in the tree.
const fresh = b => { const o = { ...b }; for (const c of ['people', 'records', 'links', 'notes']) o[c] = Object.fromEntries(Object.entries(b[c] || {}).filter(([id]) => !D()[c][id] || (c === 'links' && !D()[c][id].ok))); return o; };
function withBundle(x) {
  const b = fresh(x);
  const d = {}; for (const c of ['people', 'records', 'links']) d[c] = { ...D()[c], ...(b[c] || {}) };
  for (const l of Object.values(b.links || {})) d.links[l.id] = { ...l, ok: true };
  return d;
}
const lacks = b => { const d = withBundle(b); return Object.values(fresh(b).links).map(l => [l, miss(l, d)]); };
function verdict() {
  const el = $('#verdict'); if (!el) return;
  const { b, stop } = bundle(), m = [...new Set([...stop, ...lacks(b).flatMap(x => x[1])])];
  el.innerHTML = m.length ? `<strong>Still needed before this can join the tree</strong><ul class="miss">${m.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : '<p class="good">The proof is complete.</p>';
  const dbtn = $('#direct'); if (dbtn) dbtn.disabled = !!m.length;
}
const opsFor = (x, approve, b = fresh(x)) => [...['people', 'records'].flatMap(c => Object.values(b[c] || {}).map(x => [c, x.id, x])), ...Object.values(b.links || {}).map(l => ['links', l.id, { ...l, ok: approve }]), ...Object.values(b.notes || {}).map(n => ['notes', n.id, n])];
async function submit(direct) {
  const { b, stop } = bundle(); if (stop.length) { verdict(); $('#verdict').scrollIntoView({ block: 'center' }); return; }
  if (direct && lacks(b).some(x => x[1].length)) return;
  const who = F.who, one = Object.values(b.links)[0];
  if (!await save(direct ? opsFor(b, true) : [['inbox', b.id, b]], direct ? 'Added to the tree.' : 'Sent for review.')) return;
  F = { ...blank(), who }; keepDraft();
  if (direct && one) { picked = one.a; focus = one.a; }
  location.hash = direct ? 'tree' : 'review';
}
function startAdd(o) { F = { ...blank(), who: F.who, ...o }; keepDraft(); if (location.hash === '#add') draw(); else location.hash = 'add'; }

/* Review */
function review() {
  const list = vals('inbox').sort((a, b) => (a.at || '').localeCompare(b.at || ''));
  main.innerHTML = `<h2>${list.length ? 'Waiting for review' : 'Nothing is waiting for review'}</h2><p>${Store.keeper ? 'Open the source and check the words before you approve. Anything without complete proof can only go to leads.' : 'The keeper of this tree checks each addition before it joins.'}</p>` +
  list.map(b => {
    const d = withBundle(b), ls = lacks(b), many = ls.length > 12, bad = ls.some(x => x[1].length) || !ls.length, ns = Object.values(b.notes || {});
    return `<div class="item"><h3>${!ls.length && ns.length === 1 ? `${ns[0].kind === 'log' ? 'A search already done' : 'A lead'}${ns[0].p ? ' about ' + esc(name(ns[0].p, d)) : ''}` : many || !ls.length ? `${Object.keys(b.people || {}).length} people, ${ls.length} links, ${ns.length} leads` : ls.map(([l]) => `${esc(name(l.a, d))}, child of ${esc(name(l.b, d))}`).join('<br>')}</h3><p class="soft">From ${esc(b.who || 'someone who left no name')}, ${esc(b.at)}</p>
    ${ns.slice(0, 12).map(n => `<p>${esc(n.t)}</p>${n.why ? `<p class="soft">${esc(n.why)}</p>` : ''}`).join('')}
    ${many ? '' : [...new Set(ls.map(([l]) => l.says))].map(s => s ? `<blockquote>${esc(s)}</blockquote>` : '').join('') + [...new Set(ls.flatMap(([l]) => l.recs || []))].map(id => d.records[id]).filter(Boolean).map(r => `<p>${esc(r.type)}: ${web(r.u) ? `<a href="${esc(r.u)}" target="_blank" rel="noopener">${esc(r.t)}</a>` : esc(r.t)}</p>${r.says ? `<p class="soft">${esc(r.says)}</p>` : ''}`).join('') + [...new Set(ls.map(([l]) => l.clash).filter(Boolean))].map(c => `<p><strong>What disagrees:</strong> ${esc(c)}</p>`).join('')}
    ${ls.some(x => x[1].length) ? `<ul class="miss">${[...new Set(ls.flatMap(x => x[1]))].map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : ls.length ? '<p class="good">The proof is complete.</p>' : ''}
    ${Store.keeper ? `<div class="acts"><button class="main" data-approve="${esc(b.id)}"${bad ? ' disabled' : ''}>Approve</button><button data-aslead="${esc(b.id)}">Keep as leads</button><button class="txt" data-reject="${esc(b.id)}">Discard</button></div>` : ''}</div>`;
  }).join('');
}

/* Leads and search log */
function leads() {
  const ns = vals('notes'), un = vals('links').filter(l => !ok(l));
  const L = ns.filter(n => n.kind !== 'log'), S = ns.filter(n => n.kind === 'log');
  main.innerHTML = `<h2>Leads and search log</h2><p>Nothing here is in the tree. A lead moves over only when a record proves it.</p>
  <h3>${L.length} ${L.length === 1 ? 'lead' : 'leads'}</h3>${L.map(n => `<div class="item"><h3>${esc(name(n.p))}</h3><p>${esc(n.t)}</p>${n.why ? `<p><strong>Why it is not proven:</strong> ${esc(n.why)}</p>` : ''}${n.need ? `<p><strong>What would settle it:</strong> ${esc(n.need)}</p>` : ''}<div class="acts">${canAdd() && n.p ? `<button data-addparent="${esc(n.p)}">I have a record</button>` : ''}${Store.keeper ? `<button class="txt" data-delnote="${esc(n.id)}">Remove</button>` : ''}</div></div>`).join('')}
  ${un.length ? `<section class="block"><h3>${un.length} links with no complete proof</h3>${un.slice(0, 100).map(l => `<div class="item"><strong>${esc(name(l.a))}, child of ${esc(name(l.b))}</strong><ul class="miss">${(miss(l).length ? miss(l) : ['Waiting for the keeper to approve it.']).map(m => `<li>${esc(m)}</li>`).join('')}</ul><div class="acts">${canAdd() ? `<button data-prove="${esc(l.id)}">Add the record</button>` : ''}${Store.keeper && !miss(l).length ? `<button data-oklink="${esc(l.id)}">Approve</button>` : ''}${Store.keeper ? `<button class="txt" data-dellink="${esc(l.id)}">Remove</button>` : ''}</div></div>`).join('')}${un.length > 100 ? '<p>The first 100 are shown.</p>' : ''}</section>` : ''}
  <section class="block"><h3>Already searched</h3>${S.length ? `<table class="stack"><thead><tr><th>Person</th><th>Searched</th><th>Result</th></tr></thead><tbody>${S.map(n => `<tr><td>${esc(name(n.p))}</td><td>${esc(n.t)}</td><td>${esc(n.why)}</td></tr>`).join('')}</tbody></table>` : '<p>Log each search, found or not, so nobody repeats it.</p>'}</section>
  ${canAdd() ? `<form class="add block" id="noteform" style="margin-top:30px"><fieldset><legend>Write one down</legend><div class="two"><label>Kind<select id="n-kind"><option value="lead">A lead</option><option value="log">A search already done</option></select></label><label>Person<select id="n-p">${options('', 'Choose a person')}</select></label></div>
  <label>The lead, or where you searched<input id="n-t"></label><label>Why it is not proven, or what you found<input id="n-why"></label></fieldset><div><button class="main">Save</button></div></form>` : ''}`;
}

/* Find records */
async function find() {
  if (q.last.replace(/[^A-Za-z]/g, '').length < 2) { hits = { msg: 'Enter at least two letters of the last name.' }; return drawHits(); }
  hits = { msg: 'Searching…' }; drawHits();
  const ask = new URLSearchParams({ last: q.last, first: q.first, near: q.near ? '1' : '' });
  if (yr(q.from)) ask.set('from', yr(q.from)); if (yr(q.to)) ask.set('to', yr(q.to));
  try {
    const res = await fetch('/kin/obituaries?' + ask), r = await res.json(); if (!res.ok) throw 0;
    hits = r.available ? r : { msg: 'The obituary index is not on this server yet. The searches below still work.' };
  } catch { hits = { msg: 'The obituary index did not load. Check your connection and search again.' }; }
  drawHits();
}
function drawHits() {
  const el = $('#hits'); if (!el || !hits) return;
  el.innerHTML = hits.msg ? `<p>${esc(hits.msg)}</p>` : `<p>${hits.count.toLocaleString()} found${hits.count > hits.rows.length ? `. The first ${hits.rows.length} are shown, so add a first name or years` : ''}.</p>${hits.rows.length ? `<table class="stack"><thead><tr><th>Name</th><th>Husband or wife</th><th>Published</th><th></th></tr></thead><tbody>${hits.rows.map((r, i) => `<tr><td><strong>${esc(r.last)}, ${esc(r.first)}</strong></td><td>${esc(r.spouse)}</td><td>${esc(r.date)}, ${esc(r.paper)}${r.page ? ', page ' + esc(r.page) : ''}</td><td>${canAdd() ? `<button data-usehit="${i}">Use this</button>` : ''}</td></tr>`).join('')}</tbody></table>` : ''}`;
}
function outside() {
  const l = q.last.trim(), full = [q.first.trim(), l].filter(Boolean).join(' '), e = encodeURIComponent, a = yr(q.from), z = yr(q.to), sx = RULES.soundex(l);
  return [
    ['Georgia Historic Newspapers', 'Local papers, with obituaries and notices', `https://gahistoricnewspapers.galileo.usg.edu/search/pages/results/?proxtext=${e(full)}`],
    ['Library of Congress newspapers', 'Papers from every state', `https://www.loc.gov/collections/chronicling-america/?q=${e(full)}${a && z ? `&start_date=${a}-01-01&end_date=${z}-12-31` : ''}`],
    ['1950 census', 'Free name search at the National Archives', `https://1950census.archives.gov/search/?name=${e(full)}&page=1`],
    ['Georgia death certificates', 'State archives, 1919 to 1927', `https://vault.georgiaarchives.org/digital/search/collection/gadeaths/searchterm/${e(full)}`],
    ['Tennessee death records', 'State library, full text', `https://teva.contentdm.oclc.org/digital/search/collection/p15138coll54!p15138coll61!p15138coll62/searchterm/${e(full)}`],
    ...[1880, 1900, 1920].map(y => [`${y} census cards`, sx ? `Look for code ${sx} on the film for the state` : 'Index cards by surname code', `https://archive.org/search?query=identifier%3Asoundex${y}*`])
  ];
}
const drawOut = () => { const el = $('#outside'); if (el) el.innerHTML = outside().map(([t, d, u]) => `<li><a href="${esc(u)}" target="_blank" rel="noopener">${esc(t)}</a><br><span class="soft">${esc(d)}</span></li>`).join(''); };
function search() {
  main.innerHTML = `<h2>Find records</h2><p>Obituaries are often the best source, because they list the whole family. This index of Chattanooga papers covers 1873 to 2024 and gives names, dates and pages. The index points to the obituary. It is not proof alone.</p>
  <form id="findform"><div class="two"><label>Last name<input id="q-last" data-q="last" value="${esc(q.last)}" autocomplete="off"></label><label>First name, or husband or wife<input id="q-first" data-q="first" value="${esc(q.first)}" autocomplete="off"></label><label>From year<input id="q-from" data-q="from" value="${esc(q.from)}" inputmode="numeric" maxlength="4"></label><label>To year<input id="q-to" data-q="to" value="${esc(q.to)}" inputmode="numeric" maxlength="4"></label></div>
  <label style="display:flex;gap:10px;align-items:center;min-height:48px;font-weight:400"><input type="checkbox" id="q-near"${q.near ? ' checked' : ''}>Include similar spellings, such as Smyth for Smith</label><button class="main">Search obituaries</button></form><div id="hits" style="margin-top:16px"></div>
  <section class="block"><h3>Search the same name elsewhere</h3><p>All free, with no account.</p><ul class="links" id="outside"></ul></section>
  <section class="block"><h3>Search a public list of your own</h3><p>Open any public index saved as a CSV file, such as a cemetery, marriage or death index. It is read in this browser and not sent anywhere.</p><label>CSV file<input type="file" id="ownfile" accept=".csv,.tsv,.txt"></label><div id="ownui"></div></section>`;
  drawHits(); drawOut(); drawOwn();
}
function csv(t) {
  const sep = (t.split('\n')[0].match(/\t/g) || []).length ? '\t' : ',', rows = []; let r = [], c = '', inq = false;
  for (let i = 0; i < t.length; i++) { const ch = t[i];
    if (inq) { if (ch === '"') { if (t[i + 1] === '"') { c += '"'; i++; } else inq = false; } else c += ch; }
    else if (ch === '"') inq = true; else if (ch === sep) { r.push(c); c = ''; }
    else if (ch === '\n') { r.push(c.replace(/\r$/, '')); rows.push(r); r = []; c = ''; } else c += ch; }
  if (c || r.length) { r.push(c); rows.push(r); } return rows;
}
function drawOwn() {
  const el = $('#ownui'); if (!el || !own) return;
  el.innerHTML = `<p style="margin-top:12px"><strong>${esc(own.name)}</strong>: ${(own.rows.length - 1).toLocaleString()} rows</p><label>Words to look for<input id="ownq" value="${esc(own.q)}"></label><div id="ownhits"></div>`; ownHits();
}
function ownHits() {
  const el = $('#ownhits'); if (!el) return; const w = own.q.toUpperCase().split(/\s+/).filter(Boolean);
  own.found = w.length ? own.rows.slice(1).filter(r => { const s = r.join(' ').toUpperCase(); return w.every(x => s.includes(x)); }) : [];
  el.innerHTML = !w.length ? '' : `<p style="margin-top:10px">${own.found.length.toLocaleString()} found${own.found.length > 50 ? '. The first 50 are shown' : ''}.</p>${own.found.slice(0, 50).map((r, i) => `<div class="item"><p>${r.map((c, j) => c ? `<span class="soft">${esc(own.rows[0][j] || '')}</span> ${esc(c)}` : '').filter(Boolean).join('<br>')}</p><button data-useown="${i}">Use this</button></div>`).join('')}`;
}

/* Your data */
function data() {
  main.innerHTML = `<h2>Your data</h2><p>${shared() ? 'This is a shared tree, kept on this site’s server.' : 'This tree is kept in this browser only. Nothing is sent anywhere. A browser can clear what it keeps, so save a tree file as your backup.'} There is no DNA here.</p>
  <section class="block"><h3>Take it with you</h3><p>The tree file holds everything: people, records, proof, leads and the search log. The GEDCOM file holds proven links and their sources, and other family tree programs can open it. Neither has the names of living people.</p><div class="acts"><button class="main" data-out="json">Save the tree file</button><button data-out="ged">Save as GEDCOM</button></div></section>
  ${canAdd() ? `<section class="block"><h3>Bring something in</h3><p>Open a tree file, or a GEDCOM file from Ancestry, MyHeritage or another program. A GEDCOM comes in as leads, because someone else’s tree is not proof. People who may be living lose their names on the way in.</p><label>Tree file or GEDCOM<input type="file" id="infile" accept=".json,.ged,.gedcom,.txt"></label></section>` : ''}
  ${!shared() && vals('people').length ? '<section class="block"><h3>Start over</h3><p>Save the tree file first. This clears the tree from this browser.</p><button data-wipe>Clear this tree</button></section>' : ''}`;
}
function give(filename, text) { const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([text])); a.download = filename; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60000); }

/* Sharing */
const can = { keeper: 'Keeper: reviews and changes the tree', helper: 'Helper: sends additions for review', reader: 'Reader: looks, and changes nothing' };
const roleOpts = sel => Object.entries(can).map(([k, t]) => `<option value="${k}"${k === sel ? ' selected' : ''}>${t}</option>`).join('');
const day = t => new Date(t * 1000).toLocaleDateString();
let invite = '', trees = null, past = null;
const invited = () => location.hash.match(/^#join=(kin_[0-9a-f]{24})\.([\w-]+)$/);
const keyBox = () => `<section class="block"><h3>Your key</h3><p>There is no account and no password. This device made a key, and the key is what opens your shared trees. If this browser is cleared, the key goes with it, and nobody here can make it again.</p>${Store.get('saved') ? '' : '<p class="miss">You have not saved your key yet.</p>'}<div class="acts"><button class="main" data-savekey>Save my key</button></div><p class="soft">Keep the file private. To use your trees on another device, open this page there and enter the key.</p></section>`;
const enterKey = () => `<form id="keyform" class="block"><h3>Use a key from another device</h3><label>Your saved key<input id="k-key" type="password" autocomplete="off"></label>${Store.key ? '<p class="soft">This takes the place of the key on this device. Save that one first.</p>' : ''}<button>Use this key</button></form>`;
function share() {
  const j = invited(), who = esc(F.who);
  if (j) {
    main.innerHTML = `<h2>You are invited to a family tree</h2><p>Write the name your family knows you by. This device then makes a key that opens the tree. There is no account, email or password.</p><form id="joinform" class="add"><label>Your name or initials<input id="j-who" value="${who}" maxlength="40" autocomplete="name"></label><div><button class="main">Join the tree</button></div></form>`; return;
  }
  if (!shared()) {
    main.innerHTML = `<h2>Work on it together</h2><p>A shared tree is kept on this site’s server and opens only for the people you invite. Living people stay without names there too. Whoever runs the server could read its files, so if that is not right for your family, keep the tree in this browser and send tree files instead.</p>
    <form id="shareform" class="add"><div class="two"><label>Name of the tree<input id="s-title" maxlength="80"></label><label>Your name or initials<input id="s-who" value="${who}" maxlength="40"></label></div><div><button class="main">${vals('people').length ? 'Share this tree' : 'Start a shared tree'}</button></div>${vals('people').length ? '<p class="soft">This browser keeps its own copy as it is now.</p>' : ''}</form>
    ${Store.key ? '<section class="block"><h3>Your shared trees</h3><div id="trees"><p>Looking…</p></div></section>' + keyBox() : ''}${enterKey()}`;
    if (Store.key) Store.send('mine').then(r => { trees = r.trees; const el = $('#trees'); if (el) el.innerHTML = trees.length ? trees.map(t => `<div class="item"><h3>${esc(t.title)}</h3><p class="soft">${t.people} people. You are a ${t.role}.</p><button data-opentree="${esc(t.id)}">Open</button></div>`).join('') : '<p>None yet.</p>'; }, e => { const el = $('#trees'); if (el) el.innerHTML = `<p>${esc(e.message)}</p>`; });
    return;
  }
  const t = Store.tree, k = Store.keeper;
  main.innerHTML = `<h2>${esc(t.title)}</h2><p>You are ${esc(t.handle)}, a ${t.role}.</p>
  ${k ? `<section class="block"><h3>Invite someone</h3><p>Each link works once and runs out in 14 days. Send it only to the person it is for.</p><form id="inviteform"><label>They will be a<select id="i-role">${roleOpts('helper')}</select></label><button class="main">Make an invitation link</button></form>${invite ? `<div class="rel"><label>Send this link<input id="i-link" readonly value="${esc(invite)}"></label><div class="acts"><button class="main" data-copylink>Copy the link</button>${navigator.share ? '<button data-sendlink>Send it</button>' : ''}</div></div>` : ''}
  ${t.invites.length ? `<p>Not used yet:</p>${t.invites.map(i => `<p>For a ${i.role}, until ${day(i.until)} <button class="txt" data-uninvite="${esc(i.id)}">Cancel</button></p>`).join('')}` : ''}</section>` : ''}
  <section class="block"><h3>In this tree</h3>${t.members.map(m => `<div class="item"><strong>${esc(m.handle)}</strong>${m.you ? ' (you)' : ''}${k && !m.you ? `<div class="two"><label>What they can do<select data-role="${esc(m.key)}">${roleOpts(m.role)}</select></label><div class="acts" style="align-self:end"><button class="txt" data-off="${esc(m.key)}">Take off the tree</button></div></div>` : `<p class="soft">${can[m.role]}</p>`}</div>`).join('')}</section>
  ${keyBox()}
  <section class="block"><h3>What has been done</h3><div id="past">${past ? past.map(x => `<p>${esc(new Date(x.at * 1000).toLocaleString())}: ${esc(x.who)} ${esc(x.did)}</p>`).join('') : '<button data-past>Show the history</button>'}</div></section>
  <section class="block"><h3>Close or leave</h3><div class="acts"><button data-closetree>Go to the tree in this browser</button><button data-leavetree>Leave this tree</button></div>
  ${k ? `<form id="deleteform"><p>Deleting takes the tree off the server for everyone, at once. The server’s own backups drop it within about a week. Save the tree file first.</p><label>Type the tree’s name to delete it<input id="d-title" autocomplete="off"></label><button>Delete this tree</button></form>` : ''}</section>`;
}
async function act(name, args, msg) { try { const r = await Store.ask(name, args); draw(); toast(msg); return r; } catch (e) { toast(e.message); draw(); } }
async function go(work, msg) { // a slower step that changes which tree is open
  main.inert = true;
  try { await work(); past = null; invite = ''; focus = picked = ''; main.inert = false; if (location.hash === '#tree') draw(); else location.hash = 'tree'; toast(msg); }
  catch (e) { main.inert = false; draw(); toast(e.message); }
}
const clean = p => p.living ? { id: p.id, n: '', living: true } : p;
async function bring(file) {
  const t = await file.text(); let b, inbox = {}, note = '';
  try {
    if (/^\uFEFF?\s*0\s+HEAD/.test(t)) { const g = Gedcom.in(t), pre = uid('') + '-', id = x => pre + x; b = { people: {}, records: {}, links: {}, notes: {} };
      for (const p of Object.values(g.people)) b.people[id(p.id)] = { ...p, id: id(p.id) };
      for (const l of Object.values(g.links)) b.links[id(l.id)] = { ...l, id: id(l.id), a: id(l.a), b: id(l.b) };
      note = ` ${g.hidden} who may be living had their names removed.`; }
    else { const j = JSON.parse(t); if (!['nh-family-tree', 'proven-tree'].includes(j.app)) throw 0; b = { people: {}, records: {}, links: {}, notes: {} };
      const okId = o => o && typeof o === 'object' && /^[A-Za-z0-9][\w-]{0,119}$/.test(o.id);
      for (const c of Object.keys(b)) for (const o of Object.values(j[c] || {})) if (okId(o)) b[c][o.id] = c === 'people' ? clean(o) : o;
      for (const o of Object.values(j.inbox || {})) if (okId(o)) { for (const p of Object.values(o.people || {})) if (okId(p)) o.people[p.id] = clean(p); inbox[o.id] = o; } }
  } catch { toast('That file is not a tree file or a GEDCOM file.'); return; }
  const n = Object.keys(b.people).length;
  if (!n && !Object.keys(inbox).length) { toast('That file has no people in it.'); return; }
  for (const l of Object.values(b.links)) if (!RULES.proven(l, b.people, b.records, b.links)) l.ok = false;
  const empty = !vals('people').length && Store.keeper;
  if (empty) { const ops = [...Object.keys(b).flatMap(c => Object.values(b[c]).map(o => [c, o.id, o])), ...Object.values(inbox).map(o => ['inbox', o.id, o])]; if (await save(ops, `Brought in ${n} people.${note}`)) location.hash = 'tree'; return; }
  for (const c of Object.keys(b)) for (const id of Object.keys(b[c])) if (D()[c][id]) delete b[c][id];
  const ops = Object.values(inbox).filter(o => !D().inbox[o.id] && !Object.values(o.links || {}).every(l => D().links[l.id]?.ok)).map(o => ['inbox', o.id, o]);
  if (Object.keys(b).some(c => Object.keys(b[c]).length)) { const x = uid('b'); ops.push(['inbox', x, { id: x, who: file.name, at: new Date().toLocaleDateString('en-CA'), ...b }]); }
  if (!ops.length) { toast('Everything in that file is already here.'); return; }
  if (shared() && ops.some(o => JSON.stringify(JSON.stringify(o)).length > 230000)) { toast('That is too much to review at once. Bring in a smaller branch.'); return; }
  for (const o of ops) if (!await save([o], `Waiting under Review.${note}`)) return;
  location.hash = 'review';
}

/* Drawing and events */
const views = { tree, add, review, leads, search, share, data };
function draw() {
  view = invited() ? 'share' : Object.hasOwn(views, location.hash.slice(1)) ? location.hash.slice(1) : 'tree';
  page.querySelectorAll('nav a').forEach(a => a.hash === '#' + view ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'));
  const n = vals('people').length, k = vals('links').filter(ok).length;
  $('#count').textContent = (shared() ? Store.tree.title + ': ' : '') + (n ? `${n} people, ${k} proven parent and child links` : 'Every link carries the record that proves it');
  $('#nrev').textContent = vals('inbox').length || '';
  views[view](); if (Store.problem) main.insertAdjacentHTML('afterbegin', `<p class="miss">${esc(Store.problem)}</p>`);
  if (shared() && view === 'tree' && !Store.get('saved')) main.insertAdjacentHTML('beforeend', '<p class="soft">Your key is only in this browser. <a href="#share">Save it</a>, so you can always open this tree.</p>');
}
Store.onchange = () => { // another person changed the shared tree: do not redraw a form that is in use
  if (!Store.ready) return; if (view === 'add' || view === 'search' || view === 'share' || (main.contains(document.activeElement) && /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName))) { $('#nrev').textContent = vals('inbox').length || ''; return; } draw();
};
function pick(id, start) { picked = id; if (start) focus = id; if (view !== 'tree') location.hash = 'tree'; else { const s = $('.chart')?.scrollTop, x = $('.chart')?.scrollLeft; tree(); if (!start) { $('.chart').scrollTop = s; $('.chart').scrollLeft = x; } if (innerWidth <= 1000 && !start) $('#panel').scrollIntoView({ block: 'start' }); } }
page.addEventListener('click', async e => {
  const b = e.target.closest('button'); if (!b) return; const s = b.dataset, L = D().links;
  if (s.pick) pick(s.pick); else if (s.focus) pick(s.focus, true); else if (s.go) location.hash = s.go;
  else if (s.addparent) startAdd({ sub: s.addparent });
  else if (s.addchild) startAdd({ sub: s.addchild, rels: [{ ...blank().rels[0], how: 'parent' }] });
  else if (s.prove) { const l = L[s.prove]; startAdd({ sub: l.a, rels: [{ ...blank().rels[0], id: l.b }], says: l.says, match: l.match || [], lid: l.id }); }
  else if (s.find) { const w = D().people[s.find].n.replace(/[“”"].*?[“”"]/g, '').trim().split(/\s+/); q = { last: w.pop(), first: '', from: '', to: '', near: true }; hits = null; location.hash = 'search'; find(); }
  else if (s.unlink) save([['links', s.unlink, { ...L[s.unlink], ok: false }]], 'Moved to leads.');
  else if (s.oklink) { if (!miss(L[s.oklink]).length) save([['links', s.oklink, { ...L[s.oklink], ok: true }]], 'Approved.'); }
  else if (s.dellink) save([['links', s.dellink, null]], 'Link removed.');
  else if (s.delnote) save([['notes', s.delnote, null]], 'Lead removed.');
  else if (s.approve) { const x = D().inbox[s.approve]; if (lacks(x).some(y => y[1].length)) return; if (await save(shared() ? () => Store.review(x.id, 'approve') : [...opsFor(x, true), ['inbox', x.id, null]], 'Added to the tree.')) { const l = Object.values(x.links)[0]; if (l) { pick(l.a, true); } } }
  else if (s.aslead) { const x = D().inbox[s.aslead]; save(shared() ? () => Store.review(x.id, 'leads') : [...opsFor(x, false), ['inbox', x.id, null]], 'Kept as leads.'); }
  else if (s.reject) save(shared() ? () => Store.review(s.reject, 'discard') : [['inbox', s.reject, null]], 'Discarded.');
  else if ('morerel' in s) { F.rels.push({ ...blank().rels[0], how: F.rels.at(-1).how }); F.lid = ''; keepDraft(); add(); $('#f-rid' + (F.rels.length - 1)).focus(); }
  else if (s.drop) { F.rels.splice(+s.drop, 1); keepDraft(); add(); }
  else if ('clear' in s) { F = { ...blank(), who: F.who }; keepDraft(); add(); }
  else if (b.id === 'direct') submit(true);
  else if (s.usehit) { const r = hits.rows[+s.usehit]; startAdd({ rtype: 'Index entry', rt: `Chattanooga obituary index, ${r.last}, ${r.first}, ${r.date}`, ru: hits.source.url, rsays: `${r.paper}, ${r.date}${r.page ? ', page ' + r.page : ''}.`, n: `${r.first} ${r.last}`.toLowerCase().replace(/(^|[\s(-])\w/g, c => c.toUpperCase()), dy: r.date.slice(0, 4) }); }
  else if (s.useown) { const r = own.found[+s.useown]; startAdd({ rtype: 'Index entry', rt: own.name, rsays: r.map((c, j) => c ? `${own.rows[0][j]}: ${c}` : '').filter(Boolean).join('; ') }); }
  else if (s.out) give(s.out === 'json' ? 'family-tree.json' : 'family-tree.ged', s.out === 'json' ? JSON.stringify({ app: 'nh-family-tree', v: 1, ...D() }, null, 1) : Gedcom.out(D(), ok));
  else if ('wipe' in s) save(Store.cols.flatMap(c => Object.keys(D()[c]).map(id => [c, id, null])), 'Tree cleared.');
  else if ('savekey' in s) { give('family-tree-key.txt', `Family tree key for narrowhighway.org\nKeep this private. Whoever has it can open your shared trees.\n\n${Store.key.private_key}\n`); Store.set('saved', true); toast('Your key is in the file family-tree-key.txt.'); }
  else if (s.opentree) go(async () => { Store.take(await Store.send('open', { tree: s.opentree })); Store.watch(); }, 'Opened.');
  else if (s.uninvite) act('uninvite', { id: s.uninvite }, 'Invitation cancelled.');
  else if (s.off) act('remove', { key: s.off }, 'Taken off the tree.');
  else if ('leavetree' in s) { if (await act('leave', {}, 'You left the tree.')) go(async () => {}, 'You left the tree.'); }
  else if ('closetree' in s) go(async () => Store.leave(), 'This is the tree in this browser.');
  else if ('copylink' in s) navigator.clipboard.writeText(invite).then(() => toast('Copied.'), () => $('#i-link').select());
  else if ('sendlink' in s) navigator.share({ title: 'Our family tree', url: invite }).catch(() => {});
  else if ('past' in s) { try { past = (await Store.send('log', { tree: Store.tree.id })).log; draw(); } catch (e) { toast(e.message); } }
  else if (s.edit) { const p = D().people[s.edit]; $('#edit').innerHTML = `<form id="editform" class="rel">${p.living ? '<p>Save this only when the death is known. The name and dates then join the tree.</p>' : ''}<label>Name<input id="e-n" value="${esc(p.n)}"></label><label>Short line under the name<input id="e-d" value="${esc(p.d)}"></label><div class="two"><label>Birth year<input id="e-by" value="${p.by || ''}" inputmode="numeric" maxlength="4"></label><label>Death year<input id="e-dy" value="${p.dy || ''}" inputmode="numeric" maxlength="4"></label></div><label>Facts <small>one on each line, only what a record says</small><textarea id="e-f">${esc((p.facts || []).join('\n'))}</textarea></label><div class="acts"><button class="main">Save</button><button type="button" data-pick="${esc(p.id)}">Cancel</button></div></form>`; $('#e-n').focus(); }
});
page.addEventListener('submit', async e => {
  e.preventDefault(); const v = i => $('#' + i).value.trim();
  if (e.target.id === 'addform') submit(false);
  if (e.target.id === 'findform') find();
  if (e.target.id === 'editform') { const p = { recs: [], ...D().people[picked], died: true, living: undefined, n: v('e-n'), d: v('e-d'), facts: v('e-f').split('\n').map(x => x.trim()).filter(Boolean) }; for (const [k, i] of [['by', 'e-by'], ['dy', 'e-dy']]) if (yr(v(i))) p[k] = yr(v(i)); else delete p[k]; delete p.living; if (p.n) save([['people', p.id, p]], 'Saved.'); }
  if (e.target.id === 'shareform') { if (!v('s-title') || !v('s-who')) { toast('Write a name for the tree and your own name.'); return; } F.who = v('s-who'); const t = v('s-title'); keepDraft(); go(() => Store.share(t, F.who, ok), 'Your tree is shared. Save your key, then invite family under Sharing.'); }
  if (e.target.id === 'joinform') { if (!v('j-who')) { toast('Write your name or initials.'); return; } F.who = v('j-who'); keepDraft(); const [, t, k] = invited(); go(() => Store.join(t, k, F.who), 'You are in. Save your key under Sharing.'); }
  if (e.target.id === 'inviteform') { const r = await act('invite', { role: v('i-role') }, 'The link is ready to send.'); if (r) { invite = `${location.origin}/family.html#join=${r.id}.${r.token}`; draw(); } }
  if (e.target.id === 'keyform') { try { await Store.useKey(v('k-key')); toast('This device now uses that key.'); draw(); } catch (x) { toast(x.message); } }
  if (e.target.id === 'deleteform') { const r = await act('delete', { title: v('d-title') }, 'The tree is deleted.'); if (r) go(async () => {}, 'The tree is deleted.'); }
  if (e.target.id === 'noteform') { if (!v('n-t') || !v('n-p')) { toast('Choose a person and write the note.'); return; } const n = { id: uid('n'), kind: v('n-kind'), p: v('n-p'), t: v('n-t'), why: v('n-why') };
    if (Store.keeper) save([['notes', n.id, n]], 'Saved.'); else { const x = uid('b'); save([['inbox', x, { id: x, who: F.who, at: new Date().toLocaleDateString('en-CA'), people: {}, records: {}, links: {}, notes: { [n.id]: n } }]], 'Sent for review.'); } }
});
page.addEventListener('input', e => {
  const t = e.target, s = t.dataset;
  if (s.f) { F[s.f] = t.value; if (s.f === 'sub') F.lid = ''; }
  else if (s.r) { const [i, k] = s.r.split('.'); F.rels[+i][k] = t.value; if (k !== 'by') F.lid = ''; }
  else if (s.m) F.match = t.checked ? [...F.match, s.m] : F.match.filter(x => x !== s.m);
  else if ('together' in s) F.basis = t.checked ? 'together' : 'stated';
  else if ('more' in s) F.more = [...t.selectedOptions].map(o => o.value);
  else if (s.q) { q[s.q] = t.value; drawOut(); return; }
  else if (t.id === 'q-near') { q.near = t.checked; return; }
  else if (t.id === 'ownq') { own.q = t.value; ownHits(); return; }
  else if (t.id === 'myname') { if (t.value.trim()) mine[picked] = t.value.trim(); else delete mine[picked]; try { localStorage.setItem('nh-family-names', JSON.stringify(mine)); } catch {} return; }
  else return;
  keepDraft(); if ('re' in s || 'together' in s || s.f === 'state') { const id = t.id; add(); $('#' + id)?.focus(); } else verdict();
});
page.addEventListener('change', async e => {
  if (e.target.id === 'focus' && e.target.value) pick(e.target.value, true);
  if (e.target.dataset.role) act('role', { key: e.target.dataset.role, role: e.target.value }, 'Changed.');
  if (e.target.id === 'infile' && e.target.files[0]) bring(e.target.files[0]);
  if (e.target.id === 'ownfile' && e.target.files[0]) { const f = e.target.files[0]; own = { name: f.name, rows: csv((await f.text()).replace(/^\uFEFF/, '')), q: '', found: [] }; drawOwn(); }
  if (e.target.id === 'myname') draw();
});
addEventListener('hashchange', () => { draw(); scrollTo(0, 0); });
Store.load().then(() => { Store.ready = true; draw(); });
}
