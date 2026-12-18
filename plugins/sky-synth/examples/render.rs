//! Render a body to a WAV so it can be heard without a DAW, and print how its levels fit.
//! cargo run --release --example render -- <body id> [depth] [out.wav] [measured|ratios|piano]
use sky_synth::engine::{Engine, Mode, Settings};
use sky_synth::levels::{self, levels};
use std::io::Write;

fn main() {
    let a: Vec<String> = std::env::args().collect();
    let l = levels();
    if a.len() < 2 {
        for n in &l.nodes {
            println!("{:16} {}", n.id, n.name);
        }
        return;
    }
    let node = l.index(&a[1]).expect("unknown body id (run with no arguments for the list)");
    let depth: u8 = a.get(2).map(|d| d.parse().unwrap()).unwrap_or(2);
    let out = a.get(3).cloned().unwrap_or(format!("{}.wav", a[1]));
    let tuning = match a.get(4).map(|s| s.as_str()) {
        Some("ratios") => levels::Tuning::SimpleRatios,
        Some("piano") => levels::Tuning::PianoKeys,
        _ => levels::Tuning::Measured,
    };
    let sr = 48_000u32;
    let s = Settings { node, depth, snap_levels: false, mode: Mode::TrueKey, attack_s: 0.4, release_s: 2.0, brightness: 0.15, tuning };
    let mut e = Engine::new(sr as f32);
    let mut pcm: Vec<i16> = Vec::new();
    e.note_on(&s, 57, 0, None, 0.9);
    for i in 0..(sr * 9) {
        if i == sr * 6 {
            e.note_off(57, 0, None);
        }
        let (x, y) = e.tick(&s);
        pcm.push((x * 0.8 * 32767.0) as i16);
        pcm.push((y * 0.8 * 32767.0) as i16);
    }
    let mut f = std::fs::File::create(&out).unwrap();
    let data = (pcm.len() * 2) as u32;
    f.write_all(b"RIFF").unwrap();
    f.write_all(&(36 + data).to_le_bytes()).unwrap();
    f.write_all(b"WAVEfmt ").unwrap();
    f.write_all(&16u32.to_le_bytes()).unwrap();
    f.write_all(&1u16.to_le_bytes()).unwrap();
    f.write_all(&2u16.to_le_bytes()).unwrap();
    f.write_all(&sr.to_le_bytes()).unwrap();
    f.write_all(&(sr * 4).to_le_bytes()).unwrap();
    f.write_all(&4u16.to_le_bytes()).unwrap();
    f.write_all(&16u16.to_le_bytes()).unwrap();
    f.write_all(b"data").unwrap();
    f.write_all(&data.to_le_bytes()).unwrap();
    for v in pcm {
        f.write_all(&v.to_le_bytes()).unwrap();
    }
    println!("{} -> {out} (depth {depth}, root {:.4e} Hz, moved {:+.1} octaves to reach A3)", l.nodes[node].name, l.root_hz(node),
             (220.0 / l.root_hz(node)).log2());
    for t in l.nodes[node].tones.iter() {
        if let Some(c) = &t.child {
            let ci = l.index(c).unwrap();
            let fit = levels::fit(ci, node);
            if fit.is_empty() {
                continue;
            }
            let mean = fit.iter().map(|x| x.1.abs()).sum::<f64>() / fit.len() as f64;
            println!("  {:<28} -> {:<36} mean offset {:5.1} cents (chance {:5.1})", t.label, l.nodes[ci].name, mean, levels::chance(node));
        }
    }
}
