// THE WAY IN, drawn. The data (parts, places, cameras) is window.WAY in way.html; this file only builds and moves the
// picture. 1 unit = 1 cubit. x runs west (0, the back wall) to east (80, the gate), y south to north, z up. The sizes are
// the ones Exodus 25-30 gives, as in the project's measured model; shapes the text leaves open are plain stand-ins.
const W = window.WAY, view = document.getElementById("view"), wait = document.getElementById("wait"), tags = document.getElementById("labels");
try {
  const THREE = await import("three"), { OrbitControls } = await import("/three/OrbitControls.js");
  const R = new THREE.WebGLRenderer({ antialias: true });
  R.setPixelRatio(Math.min(devicePixelRatio, 2));
  R.shadowMap.enabled = true; R.shadowMap.type = THREE.PCFSoftShadowMap;
  R.toneMapping = THREE.ACESFilmicToneMapping;
  const S = new THREE.Scene(), C = new THREE.PerspectiveCamera(38, 1, .5, 900);
  const hemi = new THREE.HemisphereLight("#eaf0ff", "#a5875a", 2), sun = new THREE.DirectionalLight("#fff0d2", 3);
  sun.position.set(110, 130, 90); sun.target.position.set(30, 0, 0); sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048);
  Object.assign(sun.shadow.camera, { left: -120, right: 120, top: 100, bottom: -100, far: 420 }); sun.shadow.bias = -.0005; sun.shadow.normalBias = .12;
  const lamp = new THREE.PointLight("#ffc36b", 60, 40, 1.6); lamp.position.set(17, 4.6, 3.2);
  S.add(hemi, sun, sun.target, lamp);
  const world = new THREE.Group(); world.rotation.x = -Math.PI / 2; S.add(world);

  const mat = (color, rough = .9, metal = 0, more) => new THREE.MeshStandardMaterial({ color, roughness: rough, metalness: metal, ...more });
  const M = {
    gold: mat("#cf942f", .42, .45), pure: mat("#edb545", .32, .5, { emissive: "#3a2400" }), silver: mat("#c9ced6", .35, .5), bronze: mat("#8f5a2b", .5, .4),
    white: mat("#efe8da", .95, 0, { side: THREE.DoubleSide }), screen: mat("#8d1f35"), veil: mat("#4d2f86"), sand: mat("#d9bf92", 1), ground: mat("#c3a778", 1),
    ghost: mat("#e9e4da", .9, 0, { transparent: true, opacity: .38, depthWrite: false }), room: mat("#5fb5a6", .8, 0, { transparent: true, opacity: .55 }),
    flame: new THREE.MeshBasicMaterial({ color: "#ffd98a" }), near: mat("#0f7a6c"), care: mat("#b5574a"), learning: mat("#54719f"), making: mat("#a3762d"), household: mat("#6f7f4a")
  };
  const hit = [];
  const put = (geo, m, at, id, group = world) => {
    const o = new THREE.Mesh(geo, m); o.position.set(...at); o.castShadow = !m.transparent && m !== M.ground && m !== M.sand; o.receiveShadow = true;
    if (id) { o.userData.id = id; hit.push(o); } group.add(o); return o;
  };
  const box = (x, y, z) => new THREE.BoxGeometry(x, y, z);
  const cyl = (r, h, top = r, n = 16) => new THREE.CylinderGeometry(top, r, h, n).rotateX(Math.PI / 2);
  const many = (geo, m, spots, id, group = world) => {
    const o = new THREE.InstancedMesh(geo, m, spots.length), t = new THREE.Matrix4();
    spots.forEach((p, i) => o.setMatrixAt(i, t.makeTranslation(...p))); o.castShadow = o.receiveShadow = true;
    if (id) { o.userData.id = id; hit.push(o); } group.add(o); return o;
  };
  const range = (n, f) => Array.from({ length: n }, (_, i) => f(i));

  // the ground and the court: 100 x 50, hangings 5 high, sixty pillars 5 apart, a gate of 20
  put(new THREE.CircleGeometry(460, 64), M.ground, [30, 0, -.5]);
  put(box(100, 50, .1), M.sand, [30, 0, -.35]);
  many(cyl(.2, 5), M.bronze, [...range(20, i => [-20 + 5 * i, -25, 2.5]), ...range(10, i => [80, -25 + 5 * i, 2.5]), ...range(20, i => [80 - 5 * i, 25, 2.5]), ...range(10, i => [-20, 25 - 5 * i, 2.5])]);
  many(box(100, .06, 5), M.white, [[30, -25, 2.5], [30, 25, 2.5]]);
  put(box(.06, 50, 5), M.white, [-20, 0, 2.5]);
  many(box(.06, 15, 5), M.white, [[80, -17.5, 2.5], [80, 17.5, 2.5]]);
  many(box(.3, 4, 5), M.screen, [[80, -8, 2.5], [80, 8, 2.5]], "gate");            // the gate's screen, drawn open
  // the tent: 30 long, 10 wide, 10 high, on silver sockets
  const south = new THREE.Group(); world.add(south);
  many(box(1.46, .25, 10), M.gold, range(20, i => [.75 + 1.5 * i, -5.125, 5]), null, south);
  many(box(30, .2, .25), M.gold, [1.5, 3.25, 5, 6.75, 8.5].map(z => [15, -5.35, z]), null, south);
  many(box(1.46, .25, 10), M.gold, range(20, i => [.75 + 1.5 * i, 5.125, 5]));
  many(box(30, .2, .25), M.gold, [1.5, 3.25, 5, 6.75, 8.5].map(z => [15, 5.35, z]));
  many(box(.25, 1.46, 10), M.gold, range(7, i => [-.125, -4.4 + 1.467 * i, 5]));
  many(box(.6, .5, .5), M.silver, [...range(40, i => [.375 + .75 * i, -5.125, 0]), ...range(40, i => [.375 + .75 * i, 5.125, 0])], "engine");
  many(box(.5, .5, .5), M.silver, range(16, i => [-.125, -4.65 + .62 * i, 0]), "engine");
  put(box(30, 10, .06), M.sand, [15, 0, -.25]);
  many(cyl(.22, 10), M.gold, [-4, -2, 0, 2, 4].map(y => [30, y, 5]), "sky");
  many(box(.3, 1.6, 10), M.screen, [[30.4, -4.2, 5], [30.4, 4.2, 5]], "sky");      // the door's screen, drawn open
  many(cyl(.22, 10), M.gold, [-3.75, -1.25, 1.25, 3.75].map(y => [10.1, y, 5]));
  many(box(.3, 3, 10), M.veil, [[9.8, -3.4, 5], [9.8, 3.4, 5]], "scripture");       // the veil, parted
  // the furniture
  put(box(1.5, 2.5, 1.5), M.pure, [5, 0, .75], "scripture"); put(box(1.5, 2.5, .12), M.pure, [5, 0, 1.56], "scripture");
  many(cyl(.28, 1.1, .08), M.pure, [[5, -.95, 2.17], [5, .95, 2.17]], "scripture");
  put(box(2, 1, 1.5), M.pure, [17, 3.4, .75], "word"); many(cyl(.3, .16), M.white, [...range(3, i => [16.4 + .6 * i, 3.4, 1.6]), ...range(3, i => [16.4 + .6 * i, 3.4, 1.8])], "word");
  put(cyl(.1, 3), M.pure, [17, -3.4, 1.5], "find"); put(cyl(.45, .2), M.pure, [17, -3.4, .1], "find"); put(box(2.6, .12, .12), M.pure, [17, -3.4, 2.95], "find");
  many(cyl(.1, .5), M.pure, range(7, i => [15.8 + .4 * i, -3.4, 3.2]), "find"); many(new THREE.SphereGeometry(.11, 10, 8), M.flame, range(7, i => [15.8 + .4 * i, -3.4, 3.55]), "find");
  put(cyl(1.1, .6, 1.1, 28), M.bronze, [42, 0, 1.5], "check"); put(cyl(.4, 1.2), M.bronze, [42, 0, .6], "check"); put(cyl(.98, .02, .98, 28), mat("#6fa9c4", .1, .3), [42, 0, 1.82], "check");
  // the places left empty are drawn as outlines, not as things
  const outline = (x, y, z, at, id) => { const g = box(x, y, z); put(g, M.ghost, at, id); const e = new THREE.LineSegments(new THREE.EdgesGeometry(g), new THREE.LineDashedMaterial({ color: "#6b4a2a", dashSize: .3, gapSize: .2 })); e.computeLineDistances(); e.position.set(...at); world.add(e); };
  outline(5, 5, 3, [58, 0, 1.5], "altar"); outline(1, 1, 2, [12, 0, 1], "incense");
  // Keep: side rooms, borrowed from the temple, standing against the north wall
  many(box(5.6, 4.4, 4.6), M.room, range(5, i => [3 + 6 * i, 8, 2.05]), "keep");
  // the path, gate to ark
  many(box(2.2, .5, .06), mat("#0f7a6c", .8), range(27, i => [112 - 3.9 * i, i > 11 && i < 16 ? 4.2 : 0, -.22]).filter(p => p[0] > 13 && !(p[0] < 31.6 && p[0] > 29)));

  // the village: one ridge tent for each servant
  const ridge = new THREE.Shape([new THREE.Vector2(-3.4, 0), new THREE.Vector2(3.4, 0), new THREE.Vector2(0, 4.6)]);
  const tent = new THREE.ExtrudeGeometry(ridge, { depth: 7, bevelEnabled: false }).translate(0, 0, -3.5).rotateX(Math.PI / 2);
  const flap = new THREE.ShapeGeometry(new THREE.Shape([new THREE.Vector2(-1.1, 0), new THREE.Vector2(1.1, 0), new THREE.Vector2(0, 3.1)])).rotateX(Math.PI / 2);
  const dark = new THREE.MeshBasicMaterial({ color: "#2a211a", side: THREE.DoubleSide });
  for (const g of W.village) for (const [id, , x, y] of g.tents) {
    const t = new THREE.Group(); t.position.set(x, y, -.45); world.add(t);
    put(tent, M[g.id], [0, 0, 0], id, t); put(flap, dark, [0, -3.56, .02], id, t);  // the door faces the middle of the camp
    t.rotation.z = Math.atan2(-y, 30 - x) + Math.PI / 2;
  }

  // labels: real buttons, moved over the picture; one that would cover another is lifted clear of it
  const spots = [];
  const spot = (id, text, at, cls, when) => {
    const b = document.createElement("button"), l = document.createElement("i");
    b.textContent = text; b.className = cls; b.onclick = () => W.go(id); b.tabIndex = -1; tags.append(l, b);
    spots.push({ id, b, l, when, v: new THREE.Vector3(at[0], at[2], -at[1]) });
  };
  for (const p of [...W.line, ...W.beside]) spot(p.id, p.empty ? p.place : p.name, p.at, p.core ? "core" : "", n => n === "whole" ? !p.empty : n === p.id);
  for (const g of W.village) {
    const cx = g.tents.reduce((s, t) => s + t[2], 0) / g.tents.length, cy = g.tents.reduce((s, t) => s + t[3], 0) / g.tents.length;
    if (g.id !== "near") spot(g.id, g.name, [cx, cy, 5], "side", n => n === "whole" || n === "village");
    for (const t of g.tents) spot(t[0], W.all[t[0]].name, [t[2], t[3], 4.4], "", n => n === g.id || n === t[0] || (W.all[n].tent && W.all[n].group === g) || (g.id === "near" && n === "village"));
  }
  const O = new OrbitControls(C, R.domElement); O.maxPolarAngle = 1.5; O.enablePan = false; O.enableZoom = true; O.minDistance = 3; O.maxDistance = 330;
  // the wheel scrolls the page unless the picture has the focus or ctrl is held, so nobody is trapped in it
  R.domElement.tabIndex = 0; R.domElement.setAttribute("role", "img"); R.domElement.setAttribute("aria-label", "A 3D picture of the parts in their places. The same list is written out below.");
  R.domElement.addEventListener("wheel", e => { if (!e.ctrlKey && document.activeElement !== R.domElement) e.stopImmediatePropagation(); }, { capture: true, passive: true });
  R.domElement.style.touchAction = "pan-y";

  const q = new THREE.Vector3();
  function label() {
    const w = view.clientWidth, h = view.clientHeight, taken = [];
    const show = spots.filter(s => { const on = s.when(W.now.id); s.b.hidden = s.l.hidden = !on; s.b.style.display = s.l.style.display = on ? "" : "none"; return on; });
    for (const s of show) { q.copy(s.v).project(C); s.x = (q.x + 1) / 2 * w; s.y = (1 - q.y) / 2 * h; s.off = q.z > 1 || s.x < 0 || s.x > w || s.y < 0 || s.y > h; s.w = s.b.offsetWidth; s.h = s.b.offsetHeight; }
    show.sort((a, b) => b.y - a.y);
    for (const s of show) {
      if (s.off) { s.b.style.display = s.l.style.display = "none"; continue; }
      const x = Math.max(4, Math.min(w - s.w - 4, s.x - s.w / 2)); let y = s.y - s.h - 14, clash;
      do { clash = taken.find(t => x < t.x + t.w + 4 && x + s.w + 4 > t.x && y < t.y + t.h + 3 && y + s.h + 3 > t.y); if (clash) y = clash.y - s.h - 4; } while (clash);
      y = Math.max(4, y); taken.push({ x, y, w: s.w, h: s.h });
      s.b.style.transform = `translate(${x}px,${y}px)`; s.l.style.transform = `translate(${s.x}px,${y + s.h}px)`; s.l.style.height = Math.max(0, s.y - y - s.h) + "px";
    }
  }
  const draw = () => { R.render(S, C); label(); };
  const V = p => new THREE.Vector3(p[0], p[2], -p[1]);
  const still = matchMedia("(prefers-reduced-motion: reduce)");
  let anim = 0;
  const INSIDE = new Set(["sky", "find", "word", "incense", "scripture"]);
  W.fly = (p, jump) => {
    cancelAnimationFrame(anim);
    south.visible = INSIDE.has(p.id) || p.id === "engine";
    const to = V(p.look), eye = V(p.eye), a = C.position.clone(), b = O.target.clone();
    if (C.aspect < 1.35 && !INSIDE.has(p.id)) eye.sub(to).multiplyScalar(Math.min(2, 1.35 / C.aspect)).add(to);
    const end = () => { C.position.copy(eye); O.target.copy(to); O.update(); draw(); };
    if (jump || still.matches) return end();
    const t0 = performance.now(), step = t => {
      const k = Math.min(1, (t - t0) / 1100), e = k * k * (3 - 2 * k);
      C.position.lerpVectors(a, eye, e); O.target.lerpVectors(b, to, e); C.lookAt(O.target); draw();
      if (k < 1) anim = requestAnimationFrame(step); else end();
    };
    anim = requestAnimationFrame(step);
  };
  O.addEventListener("start", () => cancelAnimationFrame(anim)); O.addEventListener("change", draw);

  const ray = new THREE.Raycaster(); let down = null;
  R.domElement.addEventListener("pointerdown", e => down = [e.clientX, e.clientY]);
  R.domElement.addEventListener("pointerup", e => {
    if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 6) return;
    const r = R.domElement.getBoundingClientRect();
    ray.setFromCamera(new THREE.Vector2((e.clientX - r.left) / r.width * 2 - 1, 1 - (e.clientY - r.top) / r.height * 2), C);
    const f = ray.intersectObjects(hit, false)[0]; if (f) W.go(f.object.userData.id);
  });

  const theme = () => {
    const t = document.documentElement.dataset.theme, night = t ? t === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
    S.background = new THREE.Color(night ? "#121a28" : "#cfe0ea"); S.fog = new THREE.Fog(S.background, 330, 560);
    hemi.intensity = night ? .7 : 2; sun.intensity = night ? .9 : 3; sun.color.set(night ? "#a9bfe8" : "#fff0d2"); lamp.intensity = night ? 160 : 40;
  };
  theme(); new MutationObserver(() => { theme(); draw(); }).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { theme(); draw(); });

  wait.remove(); view.prepend(R.domElement);
  let first = true;
  new ResizeObserver(() => {
    const w = view.clientWidth, h = view.clientHeight; R.setSize(w, h, false); C.aspect = w / h; C.updateProjectionMatrix();
    if (first) { first = false; W.fly(W.now, true); } else draw();
  }).observe(view);
} catch (e) {
  wait.textContent = "The 3D picture could not start in this browser. Everything it shows is written out below.";
  console.error(e);
}
