// Where the tree is kept: in this browser alone, or on this site's server for the people a family invites.
// One interface either way: load, write (returns the reverse, for undo), review. The rest is for a shared tree.
// Every request to the server is signed here by a key made on this device (nh-keys.js); concordance/kin.py says who may.
const Store = {
  cols: ['people', 'records', 'links', 'notes', 'inbox'],
  data: { people: {}, records: {}, links: {}, notes: {}, inbox: {} },
  kind: 'local', keeper: true, tree: null, key: null, problem: '', skew: 0, onchange() {},
  blank: () => ({ people: {}, records: {}, links: {}, notes: {}, inbox: {} }),
  get(k) { try { return JSON.parse(localStorage.getItem('nh-family-' + k) || 'null'); } catch { return null; } },
  set(k, v) { try { if (v == null) localStorage.removeItem('nh-family-' + k); else localStorage.setItem('nh-family-' + k, JSON.stringify(v)); return true; } catch { return false; } },

  async load() {
    this.key = this.get('key');
    const at = this.get('at');
    if (at && this.key) {
      try { this.take(await this.send('open', { tree: at })); this.watch(); return; }
      catch (e) {
        this.problem = e.code === 'NO_TREE' ? 'That shared tree is no longer open to this key. This is the tree kept in this browser.'
          : 'The shared tree could not be opened: ' + e.message + ' This is the tree kept in this browser.';
        if (e.code === 'NO_TREE') this.set('at', null);
      }
    }
    this.local();
  },
  local() {
    this.kind = 'local'; this.keeper = true; this.tree = null; this.data = this.blank();
    const s = this.get('tree'); if (s) for (const c of this.cols) this.data[c] = s[c] || {};
  },
  take(r) { // a whole tree as the server sent it
    this.kind = 'shared'; this.keeper = r.role === 'keeper'; this.data = r.data; this.problem = '';
    this.tree = { id: r.id, title: r.title, v: r.v, role: r.role, handle: r.handle, members: r.members, invites: r.invites || [] };
    this.set('at', r.id);
  },
  leave() { this.set('at', null); this.problem = ''; this.local(); },
  watch() { // see what others have added, without redrawing when nothing changed
    if (this.watching) return; this.watching = true;
    const look = async () => {
      if (!this.tree || document.hidden || this.busy) return;
      const t = this.tree;
      try { const r = await this.send('open', { tree: t.id, since: t.v }); if (!r.same && this.tree === t && !this.busy && r.v >= t.v) { this.take(r); this.onchange(); } } catch {}
    };
    setInterval(look, 25000); document.addEventListener('visibilitychange', look);
  },

  async makeKey() {
    if (this.key) return this.key;
    const k = await NHKeys.create();
    if (!k) throw new Error('This browser is too old to make a key. Update it, or use a current Safari, Chrome or Firefox.');
    if (!this.set('key', k)) throw new Error('This browser is not letting the page keep a key. Turn off private browsing and try again.');
    this.key = k; try { navigator.storage?.persist?.(); } catch {}
    return k;
  },
  async useKey(text) { // a key saved on another device: the private half, from which the browser works out the public one
    const priv = (String(text).match(/(?:^|\s)([A-Za-z0-9_-]{43})(?=\s|$)/) || [])[1], bad = new Error('That is not a saved family tree key.');
    if (!priv) throw bad;
    let pub;
    try {
      const head = [0x30, 0x2e, 0x02, 0x01, 0x00, 0x30, 0x05, 0x06, 0x03, 0x2b, 0x65, 0x70, 0x04, 0x22, 0x04, 0x20];
      const k = await crypto.subtle.importKey('pkcs8', new Uint8Array([...head, ...NHKeys.unb64u(priv)]), { name: 'Ed25519' }, true, ['sign']);
      pub = (await crypto.subtle.exportKey('jwk', k)).x;
    } catch { throw bad; }
    this.key = { public_key: pub, private_key: priv }; this.set('key', this.key); this.set('saved', true);
  },
  async send(act, args = {}, again) {
    const read = ['open', 'mine', 'log'].includes(act), key = this.key;
    const msg = JSON.stringify({ act, at: Math.floor(Date.now() / 1000) + this.skew, nonce: NHKeys.b64u(crypto.getRandomValues(new Uint8Array(12))), ...args });
    const sig = await NHKeys.sign(key.private_key, new TextEncoder().encode('nh-kin:v1\n' + msg));
    if (!sig) throw new Error('This browser is too old to sign for a shared tree.');
    let res, r;
    try { res = await fetch(read ? '/kin/read' : '/kin', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ msg, sig, public_key: key.public_key }) }); }
    catch { throw new Error('The server could not be reached. Check your connection.'); }
    try { r = await res.json(); } catch { r = {}; }
    if (r.code === 'STALE' && r.now && !again) { this.skew = r.now - Math.floor(Date.now() / 1000); return this.send(act, args, true); }
    if (res.status === 413 && !r.code) throw new Error('That is too much to send at once.');
    if (!res.ok || !r.ok) throw Object.assign(new Error(r.error || 'The server did not answer.'), { code: r.code });
    return r;
  },
  // the server takes 256 KB at a time, so a long list of changes goes in parts, in an order where links come last
  parts(ops) {
    const out = [[]]; let size = 0;
    for (const op of ops) {
      const n = new TextEncoder().encode(JSON.stringify(JSON.stringify(op))).length + 2;
      if (out.at(-1).length && (size + n > 200000 || out.at(-1).length >= 400)) { out.push([]); size = 0; }
      out.at(-1).push(op); size += n;
    }
    return out;
  },
  put(docs) { for (const [c, id, doc] of docs) { const o = { ...this.data[c] }; if (doc) o[id] = doc; else delete o[id]; this.data[c] = o; } },
  // ops: [collection, id, document or null to delete]. Returns the reverse ops, or null where there is no undo.
  async write(ops) {
    ops = ops.map(([c, id, doc]) => [c, id, doc && JSON.parse(JSON.stringify(doc))]);
    const back = ops.map(([c, id]) => [c, id, this.data[c][id] || null]).reverse();
    if (this.kind === 'local') {
      this.put(ops);
      this.problem = this.set('tree', this.data) ? '' : 'This browser is full or not keeping data. Save a tree file before you leave.';
      return back;
    }
    this.busy = true;
    try {
      if (ops.length === 1 && ops[0][0] === 'inbox' && ops[0][2] && !ops[0][2].key) { this.done(await this.send('propose', { tree: this.tree.id, bundle: ops[0][2] })); return this.keeper ? back : null; }
      for (const part of this.parts(ops)) this.done(await this.send('write', { tree: this.tree.id, ops: part }));
      return back;
    } finally { this.busy = false; }
  },
  done(r) { this.put(r.docs); this.tree.v = r.v; },
  async review(id, how) { // shared trees only: the server checks the proof again, then moves the addition
    this.busy = true;
    try {
      const was = { ...this.data }, r = await this.send('review', { tree: this.tree.id, id, how });
      this.done(r); return r.docs.map(([c, i]) => [c, i, was[c][i] || null]).reverse();
    } finally { this.busy = false; }
  },
  async share(title, handle, isProven) { // start a shared tree and carry this browser's tree into it. The browser keeps its copy.
    await this.makeKey();
    const from = this.data, r = await this.send('create', { title, handle });
    const ops = ['people', 'records', 'links', 'notes'].flatMap(c => Object.values(from[c]).map(o => [c, o.id, c === 'links' ? { ...o, ok: isProven(o) } : o]));
    this.take(r);
    try { if (ops.length) await this.write(ops); }
    catch (e) { // half a tree is worse than none
      try { await this.send('delete', { tree: r.id, title: r.title }); } catch {}
      this.leave(); throw e;
    }
    this.watch();
  },
  async ask(act, args) { // members, invitations and the tree's name: each answers with the whole tree
    const r = await this.send(act, { tree: this.tree.id, ...args });
    if (r.left || r.deleted) this.leave(); else this.take(r);
    return r;
  },
  async join(tree, token, handle) { await this.makeKey(); this.take(await this.send('join', { tree, token, handle })); this.watch(); }
};
