use sky_synth::engine::{midi_hz, notes_for_key, Engine, Mode, Settings};
use sky_synth::levels::{self, Tuning, tune, nearest_ratio, cents, levels, pc, pc_dist, voicing, Partial, MAX_PARTIALS};

fn idx(id: &str) -> usize {
    levels().index(id).unwrap_or_else(|| panic!("{id}"))
}
fn hz(node: &str, i: usize) -> f64 {
    let l = levels();
    l.hz(&l.nodes[idx(node)].tones[i])
}

#[test]
fn every_child_exists_and_nests_exactly() {
    // fractal: a child's root is the very tone of the parent that holds it
    let l = levels();
    for n in &l.nodes {
        assert!(!n.tones.is_empty(), "{} has tones", n.id);
        for t in &n.tones {
            if let Some(c) = &t.child {
                let ci = l.index(c).unwrap_or_else(|| panic!("{} -> {c}", n.id));
                let (a, b) = (l.hz(t), l.root_hz(ci));
                // exact where both come from one measurement; under 1 cent where the same line is
                // measured (NIST H-alpha in air) and recomputed (Rydberg)
                assert!(cents(a, b).abs() < 1.0, "{} tone {} != root of {c}", n.id, t.label);
            }
        }
    }
}

#[test]
fn hydrogen_balmer_recomputed_matches_nist_air() {
    let l = levels();
    let c = l.constants.c_m_per_s;
    // the shared table's NIST H I lines, strongest A first: 656.28, 486.13, 434.05, 410.17 nm in air
    let h = idx("h");
    let mut nist: Vec<f64> = l.nodes[h].tones.iter().map(|t| t.value.as_f64().unwrap() / 10.0).collect();
    nist.sort_by(|a, b| b.total_cmp(a));
    assert!(nist.len() >= 4);
    for (i, nist) in nist.iter().take(4).enumerate() {
        let f = hz("balmer", i);
        let air_nm = c / f / l.constants.n_air * 1e9;
        assert!((air_nm - nist).abs() < 0.02, "n={} {air_nm} vs {nist}", i + 3);
    }
}

#[test]
fn orbital_resonances_survive() {
    let (io, eu, ga) = (hz("jupiter", 2), hz("jupiter", 3), hz("jupiter", 4));
    assert!((io / eu - 2.0).abs() < 0.01 && (eu / ga - 2.0).abs() < 0.02);
    assert!((io - 3.0 * eu + 2.0 * ga).abs() / io < 1e-6, "Laplace lock");
    let (orbit, spin) = (hz("mercury", 0), hz("mercury", 1));
    assert!((spin / orbit - 1.5).abs() < 0.001, "Mercury 3:2");
    // Neptune and Pluto, 3:2
    let ss = idx("solar_system");
    let l = levels();
    let p = |label: &str| l.hz(l.nodes[ss].tones.iter().find(|t| t.label.starts_with(label)).unwrap());
    assert!((p("Neptune") / p("Pluto") - 1.5).abs() < 0.01);
}

#[test]
fn octave_moves_only_pitch_class_is_exact() {
    let l = levels();
    let mut buf = [Partial::default(); MAX_PARTIALS];
    for (ni, n) in l.nodes.iter().enumerate() {
        let k = voicing(ni, 1, false, &mut buf);
        let root = l.root_hz(ni);
        assert_eq!(k, n.tones.len().min(MAX_PARTIALS));
        for (t, p) in n.tones.iter().zip(&buf[..k]) {
            let d = pc_dist(pc(p.cents), pc(cents(l.hz(t), root)));
            assert!(d.abs() < 1e-6, "{} {}: {d}", n.id, t.label);
            assert!((0.0..2400.0).contains(&p.cents));
        }
    }
}

#[test]
fn deeper_levels_sit_an_octave_above_their_parent_tone() {
    let l = levels();
    let mut buf = [Partial::default(); MAX_PARTIALS];
    let ss = idx("solar_system");
    let k1 = voicing(ss, 1, false, &mut buf);
    let k2 = voicing(ss, 2, false, &mut buf);
    assert!(k2 > k1);
    for p in buf[..k2].iter().filter(|p| p.depth == 1) {
        assert!(p.cents >= 1200.0, "child placed above the first octave");
    }
    // three levels: hydrogen's NIST lines -> its three series (Rydberg) -> each series' lines
    let k3 = voicing(idx("h"), 3, false, &mut buf);
    assert!(buf[..k3].iter().any(|p| p.depth == 2));
    // a full table fills level by level: every element's line before any finer detail
    let e = idx("elements");
    let n_el = levels().nodes[e].tones.len();
    let k = voicing(e, 4, false, &mut buf);
    assert_eq!(k, MAX_PARTIALS);
    assert!(buf[..n_el].iter().all(|p| p.depth == 0) && buf[n_el..k].iter().all(|p| p.depth == 1));
    let _ = l;
}

#[test]
fn snap_levels_puts_children_on_parent_pitch_classes() {
    let l = levels();
    let mut buf = [Partial::default(); MAX_PARTIALS];
    let j = idx("jupiter");
    let ss = idx("solar_system");
    let root = l.root_hz(ss);
    let parent_pcs: Vec<f64> = l.nodes[ss].tones.iter().map(|t| pc(cents(l.hz(t), root))).collect();
    let k = voicing(ss, 2, true, &mut buf);
    for p in buf[..k].iter().filter(|p| p.depth == 1) {
        assert!(parent_pcs.iter().any(|q| pc_dist(pc(p.cents), *q).abs() < 1e-6));
    }
    assert!(!levels::fit(j, ss).is_empty());
}

#[test]
fn snap_mode_moves_a_key_less_than_half_the_widest_gap() {
    let mut scratch = [Partial::default(); MAX_PARTIALS];
    let mut out = [(0.0, 0.0); MAX_PARTIALS];
    let s = Settings { node: idx("na"), depth: 1, snap_levels: false, mode: Mode::Snap, attack_s: 0.01, release_s: 0.1, brightness: 0.0, tuning: Tuning::Measured };
    for key in 40..90u8 {
        assert_eq!(notes_for_key(&s, key, &mut scratch, &mut out), 1);
        assert!(cents(out[0].0, midi_hz(key as f64)).abs() <= 600.0);
    }
}

fn goertzel(x: &[f32], sr: f32, f: f32) -> f32 {
    let w = std::f32::consts::TAU * f / sr;
    let (mut s1, mut s2) = (0.0f32, 0.0f32);
    for &v in x {
        let s0 = v + 2.0 * w.cos() * s1 - s2;
        s2 = s1;
        s1 = s0;
    }
    (s1 * s1 + s2 * s2 - 2.0 * w.cos() * s1 * s2).sqrt() / x.len() as f32
}

#[test]
fn renders_the_chord_it_says() {
    let sr = 48_000.0;
    let s = Settings { node: idx("balmer"), depth: 1, snap_levels: false, mode: Mode::Chord, attack_s: 0.005, release_s: 0.2, brightness: 0.0, tuning: Tuning::Measured };
    let mut e = Engine::new(sr);
    e.note_on(&s, 57, 0, None, 1.0);
    let mut x = Vec::new();
    for _ in 0..(sr as usize) {
        let (l, r) = e.tick(&s);
        assert!(l.is_finite() && r.abs() <= 1.0);
        x.push(l + r);
    }
    let mut scratch = [Partial::default(); MAX_PARTIALS];
    let mut out = [(0.0, 0.0); MAX_PARTIALS];
    let n = notes_for_key(&s, 57, &mut scratch, &mut out);
    let floor = goertzel(&x, sr, 300.0);
    for &(f, _) in &out[..n] {
        assert!(goertzel(&x, sr, f as f32) > 20.0 * floor, "{f} Hz present");
    }
    e.note_off(57, 0, None);
    for _ in 0..(sr as usize * 2) {
        e.tick(&s);
    }
    assert_eq!(e.active_voices(), 0);
}

#[test]
fn every_atom_in_the_shared_table_is_a_level_and_planets_nest_into_the_solar_system() {
    let l = levels();
    let sky: serde_json::Value = serde_json::from_str(levels::SKY_TONES).unwrap();
    let atoms = sky["levels"].as_array().unwrap().iter().find(|x| x["key"] == "atoms").unwrap();
    for g in atoms["groups"].as_array().unwrap() {
        let id = g["key"].as_str().unwrap().to_lowercase();
        let n = &l.nodes[idx(&id)];
        assert_eq!(n.tones.len(), g["tones"].as_array().unwrap().len(), "{id}");
        assert_eq!(n.tones[0].weight, Some(1.0));
    }
    // Jupiter's moons come from the shared table, not a second copy
    let j = &l.nodes[idx("jupiter")];
    let io = j.tones.iter().find(|t| t.label == "Io").unwrap();
    assert_eq!(io.value.as_f64().unwrap(), 1.769137786);
}

#[test]
fn names_and_ids_are_unique() {
    let l = levels();
    let mut names: Vec<&str> = l.nodes.iter().map(|n| n.name.as_str()).collect();
    let mut ids: Vec<&str> = l.nodes.iter().map(|n| n.id.as_str()).collect();
    names.sort();
    ids.sort();
    let (a, b) = (names.len(), ids.len());
    names.dedup();
    ids.dedup();
    assert_eq!((names.len(), ids.len()), (a, b));
}

#[test]
fn tuning_moves_notes_to_ratios_or_keys_and_measured_moves_nothing() {
    assert_eq!(tune(386.3, Tuning::Measured), 386.3);
    // 5/4 is 386.31 cents; a measured 380 goes there, the piano key is 400
    assert!((tune(380.0, Tuning::SimpleRatios) - 386.3137).abs() < 1e-3);
    assert_eq!(tune(380.0, Tuning::PianoKeys), 400.0);
    // the octave is kept
    assert!((tune(1200.0 + 700.0, Tuning::SimpleRatios) - (1200.0 + 701.955)).abs() < 1e-3);
    assert_eq!(tune(1190.0, Tuning::PianoKeys), 1200.0);
    // Mercury: spin against orbit is 3:2, a fifth, within a few cents
    let ((n, d), off) = nearest_ratio(cents(hz("mercury", 1), hz("mercury", 0)));
    assert_eq!((n, d), (3, 2));
    assert!(off.abs() < 3.0, "{off}");
    // every tuned note of every body lands on its grid
    let mut scratch = [Partial::default(); MAX_PARTIALS];
    let mut out = [(0.0, 0.0); MAX_PARTIALS];
    for node in 0..levels().nodes.len() {
        let s = Settings { node, depth: 2, snap_levels: false, mode: Mode::Chord, attack_s: 0.01, release_s: 0.1, brightness: 0.0, tuning: Tuning::PianoKeys };
        let n = notes_for_key(&s, 60, &mut scratch, &mut out);
        for &(f, _) in &out[..n] {
            let c = cents(f, midi_hz(60.0));
            assert!(((c / 100.0).round() * 100.0 - c).abs() < 1e-6, "{c}");
        }
    }
}
