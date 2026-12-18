//! The measured data (`data/sky_tones.json` at the repo root, plus `data/extra.json`) and the one rule that turns it into notes.
//!
//! The rule: a tone is a measured frequency, or the inverse of a measured period, moved by whole
//! octaves only. Its pitch class is therefore exact. A tone that names a `child` carries that child's
//! chord inside it, voiced in the octave above the tone, one octave band higher per level. That is
//! the fractal: the same rule at every scale, and each level's notes sit inside the note of the
//! level that holds them. Where a child's notes do not fit the parent's, [`fit`] says by how many
//! cents; they are moved only when the player asks for "snap levels to parent".

use serde::Deserialize;
use std::sync::OnceLock;

pub const MAX_PARTIALS: usize = 64;

#[derive(Debug, Deserialize)]
pub struct Constants {
    pub c_m_per_s: f64,
    pub rydberg_hydrogen_per_m: f64,
    pub n_air: f64,
    pub a4_hz: f64,
}

#[derive(Debug, Deserialize, Clone)]
pub struct Tone {
    pub label: String,
    #[serde(default)]
    pub value: serde_json::Value,
    #[serde(default)]
    pub unit: String,
    #[serde(default)]
    pub child: Option<String>,
    /// A measurement taken from data/sky_tones.json: "level/group/name" or "level/group/index".
    #[serde(default, rename = "ref")]
    pub reference: Option<String>,
    /// Voicing weight. From sky_tones.json atoms: sqrt(A / A_max) within the element. Otherwise by order.
    #[serde(default)]
    pub weight: Option<f32>,
}

#[derive(Debug, Deserialize, Clone)]
pub struct Node {
    pub id: String,
    pub name: String,
    pub level: String,
    pub tones: Vec<Tone>,
    pub source: String,
    /// False when the values are not time frequencies (the early universe's peaks are angular):
    /// only their ratios carry over, so the chord has no true key.
    #[serde(default = "yes")]
    pub absolute: bool,
}

fn yes() -> bool {
    true
}

#[derive(Debug, Deserialize)]
struct Extra {
    constants: Constants,
    sun_tone: Tone,
    nodes: Vec<Node>,
}

pub struct Levels {
    pub constants: Constants,
    pub nodes: Vec<Node>,
}

/// The shared table (repo root) and what the plugin adds to it.
pub const SKY_TONES: &str = include_str!("../../../data/sky_tones.json");
pub const EXTRA: &str = include_str!("../data/extra.json");

pub fn levels() -> &'static Levels {
    static L: OnceLock<Levels> = OnceLock::new();
    L.get_or_init(|| build(SKY_TONES, EXTRA))
}

fn group<'a>(sky: &'a serde_json::Value, level: &str, key: &str) -> &'a serde_json::Value {
    sky["levels"]
        .as_array()
        .and_then(|ls| ls.iter().find(|l| l["key"] == level))
        .and_then(|l| l["groups"].as_array())
        .and_then(|gs| gs.iter().find(|g| g["key"] == key))
        .unwrap_or_else(|| panic!("sky_tones.json has no {level}/{key}"))
}

/// A sky_tones.json tone as a plugin tone.
fn measured(t: &serde_json::Value, label: String) -> Tone {
    let (value, unit) = if let Some(w) = t.get("wl_A") {
        (w.clone(), "wl_A".to_string())
    } else {
        (t["period_days"].clone(), "period_days".to_string())
    };
    Tone { label, value, unit, child: None, reference: None, weight: None }
}

fn resolve(sky: &serde_json::Value, r: &str) -> serde_json::Value {
    let parts: Vec<&str> = r.split('/').collect();
    let g = group(sky, parts[0], parts[1]);
    let tones = g["tones"].as_array().expect("tones");
    match parts[2].parse::<usize>() {
        Ok(i) => tones[i].clone(),
        Err(_) => tones.iter().find(|t| t["name"] == parts[2]).unwrap_or_else(|| panic!("no {r}")).clone(),
    }
}

pub fn build(sky_src: &str, extra_src: &str) -> Levels {
    let sky: serde_json::Value = serde_json::from_str(sky_src).expect("sky_tones.json parses");
    let extra: Extra = serde_json::from_str(extra_src).expect("extra.json parses");
    let mut nodes: Vec<Node> = Vec::new();
    let has = |id: &str| extra.nodes.iter().any(|n| n.id == id);

    // the solar system: the Sun, then every planet in the shared table
    let planets = group(&sky, "planets", "solar_system");
    let mut ss = vec![extra.sun_tone.clone()];
    for p in planets["tones"].as_array().unwrap() {
        let name = p["name"].as_str().unwrap().to_string();
        let mut t = measured(p, format!("{name} orbit"));
        let id = name.to_lowercase();
        if has(&id) {
            t.child = Some(id);
        }
        ss.push(t);
    }
    nodes.push(Node {
        id: "solar_system".into(),
        name: "Solar system".into(),
        level: "star and planets".into(),
        tones: ss,
        source: format!("{} (via data/sky_tones.json); the Sun: see its own level", planets.get("source").and_then(|s| s.as_str()).unwrap_or("NASA Planetary Fact Sheet")),
        absolute: true,
    });

    // the plugin's own levels, refs filled in from the shared table
    for n in &extra.nodes {
        let mut n = n.clone();
        for t in n.tones.iter_mut() {
            if let Some(r) = &t.reference {
                let m = measured(&resolve(&sky, r), t.label.clone());
                t.value = m.value;
                t.unit = m.unit;
            }
        }
        nodes.push(n);
    }

    // atoms: one level per element, lines strongest first, weight sqrt(A / A_max)
    let atoms = sky["levels"].as_array().unwrap().iter().find(|l| l["key"] == "atoms").expect("atoms level");
    let mut table = Vec::new();
    let mut elements = Vec::new();
    for g in atoms["groups"].as_array().unwrap() {
        let id = g["key"].as_str().unwrap().to_lowercase();
        let mut lines: Vec<&serde_json::Value> = g["tones"].as_array().unwrap().iter().collect();
        lines.sort_by(|a, b| b["A_1e8_per_s"].as_f64().unwrap_or(0.0).total_cmp(&a["A_1e8_per_s"].as_f64().unwrap_or(0.0)));
        let amax = lines[0]["A_1e8_per_s"].as_f64().unwrap_or(1.0).max(1e-12);
        let tones: Vec<Tone> = lines
            .iter()
            .map(|l| {
                let nm = l["wl_A"].as_f64().unwrap() / 10.0;
                let mut t = measured(l, format!("{nm:.2} nm"));
                t.weight = Some((l["A_1e8_per_s"].as_f64().unwrap_or(0.0) / amax).sqrt() as f32);
                t
            })
            .collect();
        let mut tones = tones;
        if id == "h" && extra.nodes.iter().any(|n| n.id == "hydrogen") {
            // the measured H-alpha line holds hydrogen's three series, recomputed from the Rydberg constant
            tones[0].child = Some("hydrogen".into());
        }
        let label = g["label"].as_str().unwrap().to_string();
        let mut head = tones[0].clone();
        head.label = label.clone();
        head.child = Some(id.clone());
        head.weight = None;
        elements.push(head);
        let sym = g["key"].as_str().unwrap();
        table.push(Node {
            id,
            name: format!("{label} ({sym})"),
            level: "atom".into(),
            tones,
            source: g["source"].as_str().unwrap_or("NIST").to_string() + " (via data/sky_tones.json)",
            absolute: true,
        });
    }
    nodes.push(Node {
        id: "elements".into(),
        name: "Elements (each one's strongest line)".into(),
        level: "periodic table".into(),
        tones: elements,
        source: "NIST persistent lines of neutral atoms (via data/sky_tones.json)".into(),
        absolute: true,
    });
    nodes.extend(table);
    Levels { constants: extra.constants, nodes }
}

impl Levels {
    pub fn index(&self, id: &str) -> Option<usize> {
        self.nodes.iter().position(|n| n.id == id)
    }

    /// The tone's frequency in hertz (for `multipole`, the bare number: only ratios mean anything).
    pub fn hz(&self, t: &Tone) -> f64 {
        let k = &self.constants;
        let num = |v: &serde_json::Value| v.as_f64().expect("numeric tone value");
        match t.unit.as_str() {
            "hz" | "multipole" => num(&t.value),
            "uhz" => num(&t.value) * 1e-6,
            "period_days" => 1.0 / (num(&t.value) * 86_400.0),
            "period_hours" => 1.0 / (num(&t.value) * 3_600.0),
            "nm_air" => k.c_m_per_s / (num(&t.value) * 1e-9 * k.n_air),
            // NIST convention: air wavelengths above 2000 angstroms, vacuum below.
            "wl_A" => {
                let w = num(&t.value);
                let n = if w > 2000.0 { k.n_air } else { 1.0 };
                k.c_m_per_s / (w * 1e-10 * n)
            }
            "rydberg" => {
                let a = t.value.as_array().expect("[n_lower, n_upper]");
                let (n1, n2) = (num(&a[0]), num(&a[1]));
                k.c_m_per_s * k.rydberg_hydrogen_per_m * (1.0 / (n1 * n1) - 1.0 / (n2 * n2))
            }
            u => panic!("unknown unit {u}"),
        }
    }

    pub fn root_hz(&self, node: usize) -> f64 {
        self.hz(&self.nodes[node].tones[0])
    }
}

/// Cents folded into `[0, 1200)`.
pub fn pc(cents: f64) -> f64 {
    cents.rem_euclid(1200.0)
}

/// Cents of `hz` above `ref_hz`.
pub fn cents(hz: f64, ref_hz: f64) -> f64 {
    1200.0 * (hz / ref_hz).log2()
}

/// Signed distance in cents between two pitch classes, in `[-600, 600)`.
pub fn pc_dist(a: f64, b: f64) -> f64 {
    (a - b + 600.0).rem_euclid(1200.0) - 600.0
}

#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Partial {
    /// Cents above the chord's root as voiced (octave placement included).
    pub cents: f64,
    pub weight: f32,
    /// 0 for the chosen body, 1 for its children, and so on.
    pub depth: u8,
}

/// The chord of `node` voiced to `depth` levels (1 = just this body), relative to its root.
/// Top level: each tone's pitch class placed within two octaves above the root. Children: each
/// child tone's pitch class placed in the octave above its parent tone. With `snap`, a child tone
/// takes the nearest pitch class among its parent node's tones. Filled level by level (a whole
/// level before any of the next), so when a deep chord hits MAX_PARTIALS it is the deepest, finest
/// detail that is left out. Writes into `out`, returns count.
pub fn voicing(node: usize, depth: u8, snap: bool, out: &mut [Partial; MAX_PARTIALS]) -> usize {
    let l = levels();
    let root = l.root_hz(node);
    // which (node, tone) each partial came from, so the next level can find its children
    let mut from = [(0usize, 0usize); MAX_PARTIALS];
    let mut n = 0;
    for (i, t) in l.nodes[node].tones.iter().enumerate() {
        if n == MAX_PARTIALS {
            break;
        }
        let c = cents(l.hz(t), root);
        let w = c.rem_euclid(2400.0);
        // keep the tone's own octave above the root when it falls within two octaves
        let placed = if c > 0.0 && w >= 1200.0 { w } else { pc(c) };
        out[n] = Partial { cents: placed, weight: t.weight.unwrap_or_else(|| weight(i)), depth: 0 };
        from[n] = (node, i);
        n += 1;
    }
    let (mut start, mut end) = (0, n);
    for level in 1..depth {
        for k in start..end {
            let (pn, ti) = from[k];
            let Some(cid) = &l.nodes[pn].tones[ti].child else { continue };
            let child = l.index(cid).expect("child exists");
            let band = out[k].cents + 1200.0;
            for (i, ct) in l.nodes[child].tones.iter().enumerate() {
                if n == MAX_PARTIALS {
                    return n;
                }
                let mut p = pc(cents(l.hz(ct), root));
                if snap {
                    p = l.nodes[pn]
                        .tones
                        .iter()
                        .map(|q| pc(cents(l.hz(q), root)))
                        .min_by(|a, b| pc_dist(p, *a).abs().total_cmp(&pc_dist(p, *b).abs()))
                        .unwrap_or(p);
                }
                out[n] = Partial {
                    cents: band + pc(p - band),
                    weight: ct.weight.unwrap_or_else(|| weight(i)) * 0.6f32.powi(level as i32),
                    depth: level,
                };
                from[n] = (child, i);
                n += 1;
            }
        }
        start = end;
        end = n;
    }
    n
}

/// Voicing weight by listed order, where no measured strength is given. Not a measured intensity.
pub fn weight(i: usize) -> f32 {
    1.0 / (1.0 + 0.5 * i as f32)
}

/// How a child's tones fit its parent's: for each child tone after its root (the root is the parent's
/// own tone by construction, so counting it would flatter the fit), cents to the nearest parent pitch class.
pub fn fit(child: usize, parent: usize) -> Vec<(String, f64)> {
    let l = levels();
    let r = l.root_hz(parent);
    let pcs: Vec<f64> = l.nodes[parent].tones.iter().map(|t| pc(cents(l.hz(t), r))).collect();
    l.nodes[child]
        .tones
        .iter()
        .skip(1)
        .map(|t| {
            let p = pc(cents(l.hz(t), r));
            let d = pcs
                .iter()
                .map(|q| pc_dist(p, *q))
                .min_by(|a, b| a.abs().total_cmp(&b.abs()))
                .unwrap();
            (t.label.clone(), d)
        })
        .collect()
}

/// The body's true pitch class of its root, in cents above A (440 Hz), for absolute nodes.
pub fn root_pc_from_a(node: usize) -> f64 {
    let l = levels();
    pc(cents(l.root_hz(node), l.constants.a4_hz))
}

/// The mean distance, in cents, from a pitch class picked at random to the nearest of `parent`'s
/// pitch classes. A child fits better than chance only if its mean offset is below this.
pub fn chance(parent: usize) -> f64 {
    let l = levels();
    let r = l.root_hz(parent);
    let mut pcs: Vec<f64> = l.nodes[parent].tones.iter().map(|t| pc(cents(l.hz(t), r))).collect();
    pcs.sort_by(f64::total_cmp);
    let gaps = pcs.windows(2).map(|w| w[1] - w[0]).chain(std::iter::once(1200.0 - pcs[pcs.len() - 1] + pcs[0]));
    gaps.map(|g| g * g / 4.0).sum::<f64>() / 1200.0
}

/// How the chord's intervals are tuned. `Measured` is the data as it is; the other two move each note
/// so you can hear what the measurement is being compared with.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Tuning {
    /// Exactly the measured ratios (octave moves only).
    Measured,
    /// Each interval above the root moved to the nearest simple whole-number ratio (5-limit just
    /// intonation: 1/1, 16/15, 9/8, 6/5, 5/4, 4/3, 45/32, 3/2, 8/5, 5/3, 9/5, 15/8).
    SimpleRatios,
    /// Each interval moved to the nearest piano key (12 equal steps per octave).
    PianoKeys,
}

/// The 5-limit just-intonation ratios within one octave, as (numerator, denominator).
pub const JUST: [(u32, u32); 12] =
    [(1, 1), (16, 15), (9, 8), (6, 5), (5, 4), (4, 3), (45, 32), (3, 2), (8, 5), (5, 3), (9, 5), (15, 8)];

/// `cents` (above the root) moved to the nearest note of `tuning`, keeping its octave.
pub fn tune(cents: f64, tuning: Tuning) -> f64 {
    let octave = (cents / 1200.0).floor() * 1200.0;
    let within = cents - octave;
    let target = match tuning {
        Tuning::Measured => return cents,
        Tuning::PianoKeys => (within / 100.0).round() * 100.0,
        Tuning::SimpleRatios => JUST
            .iter()
            .map(|&(n, d)| 1200.0 * (n as f64 / d as f64).log2())
            .chain(std::iter::once(1200.0))
            .min_by(|a, b| (a - within).abs().total_cmp(&(b - within).abs()))
            .unwrap(),
    };
    octave + target
}

/// The simple ratio nearest an interval, and how many cents the measurement sits from it.
pub fn nearest_ratio(cents: f64) -> ((u32, u32), f64) {
    let within = pc(cents);
    let mut best = ((1, 1), within);
    for &(n, d) in JUST.iter().chain(std::iter::once(&(2, 1))) {
        let c = 1200.0 * (n as f64 / d as f64).log2();
        if (within - c).abs() < best.1.abs() {
            best = ((n, d), within - c);
        }
    }
    best
}
