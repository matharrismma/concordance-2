//! The sound: a small polyphonic additive synth with no host dependency, so tests and the
//! offline renderer drive exactly what the plugin plays.

use crate::levels::{self, Partial, Tuning, MAX_PARTIALS};

pub const VOICES: usize = 12;
const TABLE: usize = 2048;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Mode {
    /// The body's chord, its root on the key you play.
    Chord,
    /// The body's chord at its own key: the root is the true pitch nearest the key you play.
    TrueKey,
    /// One note: the key you play, moved to the nearest note the body has.
    Snap,
}

#[derive(Clone, Copy, Debug)]
pub struct Settings {
    pub node: usize,
    pub depth: u8,
    pub snap_levels: bool,
    pub mode: Mode,
    pub attack_s: f32,
    pub release_s: f32,
    pub brightness: f32,
    pub tuning: Tuning,
}

#[derive(Clone, Copy)]
struct Osc {
    freq: f32,
    amp: f32,
    pan: f32,
    phase: f32,
}

#[derive(Clone, Copy)]
struct Voice {
    active: bool,
    note: u8,
    channel: u8,
    voice_id: Option<i32>,
    vel: f32,
    env: f32,
    releasing: bool,
    age: u64,
    n: usize,
    osc: [Osc; MAX_PARTIALS],
}

impl Default for Voice {
    fn default() -> Self {
        Voice {
            active: false,
            note: 0,
            channel: 0,
            voice_id: None,
            vel: 0.0,
            env: 0.0,
            releasing: false,
            age: 0,
            n: 0,
            osc: [Osc { freq: 0.0, amp: 0.0, pan: 0.0, phase: 0.0 }; MAX_PARTIALS],
        }
    }
}

pub struct Engine {
    sr: f32,
    voices: [Voice; VOICES],
    table: Vec<f32>,
    clock: u64,
    scratch: [Partial; MAX_PARTIALS],
}

pub fn midi_hz(note: f64) -> f64 {
    440.0 * 2f64.powf((note - 69.0) / 12.0)
}

/// The frequencies (Hz) and weights one key sounds under `s`. Writes into `out`, returns count.
pub fn notes_for_key(s: &Settings, key: u8, scratch: &mut [Partial; MAX_PARTIALS], out: &mut [(f64, f32); MAX_PARTIALS]) -> usize {
    let l = levels::levels();
    let n = levels::voicing(s.node, s.depth.max(1), s.snap_levels, scratch);
    for p in scratch.iter_mut().take(n) {
        p.cents = levels::tune(p.cents, s.tuning);
    }
    let key_hz = midi_hz(key as f64);
    let absolute = l.nodes[s.node].absolute;
    match s.mode {
        Mode::Chord => {
            for i in 0..n {
                out[i] = (key_hz * 2f64.powf(scratch[i].cents / 1200.0), scratch[i].weight);
            }
            n
        }
        Mode::TrueKey => {
            let root = if absolute { nearest_with_pc(key_hz, levels::root_pc_from_a(s.node)) } else { key_hz };
            for i in 0..n {
                out[i] = (root * 2f64.powf(scratch[i].cents / 1200.0), scratch[i].weight);
            }
            n
        }
        Mode::Snap => {
            // the body's pitch classes, absolute when it has a key, else relative to C
            let base = if absolute { levels::root_pc_from_a(s.node) } else { 300.0 };
            let key_pc = levels::pc(levels::cents(key_hz, 440.0));
            let mut best = (f64::MAX, 0.0);
            for p in scratch.iter().take(n) {
                let target = levels::pc(base + p.cents);
                let d = levels::pc_dist(target, key_pc);
                if d.abs() < best.0.abs() {
                    best = (d, 0.0);
                }
            }
            out[0] = (key_hz * 2f64.powf(best.0 / 1200.0), 1.0);
            1
        }
    }
}

/// The frequency nearest `hz` whose pitch class is `pc_from_a` cents above A.
pub fn nearest_with_pc(hz: f64, pc_from_a: f64) -> f64 {
    let d = levels::pc_dist(pc_from_a, levels::pc(levels::cents(hz, 440.0)));
    hz * 2f64.powf(d / 1200.0)
}

impl Engine {
    pub fn new(sr: f32) -> Self {
        let table = (0..=TABLE).map(|i| (i as f32 / TABLE as f32 * std::f32::consts::TAU).sin()).collect();
        Engine { sr, voices: [Voice::default(); VOICES], table, clock: 0, scratch: [Partial::default(); MAX_PARTIALS] }
    }

    pub fn set_sample_rate(&mut self, sr: f32) {
        self.sr = sr;
    }

    pub fn reset(&mut self) {
        self.voices = [Voice::default(); VOICES];
    }

    pub fn note_on(&mut self, s: &Settings, note: u8, channel: u8, voice_id: Option<i32>, vel: f32) {
        self.clock += 1;
        let mut freqs = [(0.0f64, 0.0f32); MAX_PARTIALS];
        let n = notes_for_key(s, note, &mut self.scratch, &mut freqs);
        let slot = self
            .voices
            .iter()
            .position(|v| !v.active)
            .unwrap_or_else(|| (0..VOICES).min_by_key(|&i| self.voices[i].age).unwrap());
        let nyq = self.sr * 0.45;
        let mut v = Voice { active: true, note, channel, voice_id, vel, age: self.clock, ..Voice::default() };
        let total: f32 = freqs[..n].iter().map(|f| f.1).sum::<f32>().max(1e-6);
        let mut k = 0;
        for (i, &(f, w)) in freqs[..n].iter().enumerate() {
            let f = f as f32;
            if f < 16.0 || f > nyq.min(18_000.0) {
                continue;
            }
            let pan = if n == 1 { 0.0 } else { (i as f32 / (n - 1) as f32 - 0.5) * 0.6 };
            v.osc[k] = Osc { freq: f, amp: w / total, pan, phase: (i as f32 * 0.137).fract() };
            k += 1;
        }
        v.n = k;
        self.voices[slot] = v;
    }

    pub fn note_off(&mut self, note: u8, channel: u8, voice_id: Option<i32>) {
        for v in self.voices.iter_mut().filter(|v| v.active && !v.releasing) {
            let hit = match (voice_id, v.voice_id) {
                (Some(a), Some(b)) => a == b,
                _ => v.note == note && v.channel == channel,
            };
            if hit {
                v.releasing = true;
            }
        }
    }

    pub fn all_off(&mut self) {
        for v in self.voices.iter_mut() {
            v.releasing = true;
        }
    }

    #[inline]
    fn sin(&self, phase: f32) -> f32 {
        let x = phase * TABLE as f32;
        let i = x as usize;
        let f = x - i as f32;
        self.table[i] + (self.table[i + 1] - self.table[i]) * f
    }

    /// One stereo sample.
    pub fn tick(&mut self, s: &Settings) -> (f32, f32) {
        let a_step = 1.0 / (s.attack_s.max(0.001) * self.sr);
        let r_coef = (-1.0 / (s.release_s.max(0.005) * self.sr)).exp();
        let b = s.brightness.clamp(0.0, 1.0);
        let (mut l, mut r) = (0.0f32, 0.0f32);
        let inv_sr = 1.0 / self.sr;
        for vi in 0..VOICES {
            if !self.voices[vi].active {
                continue;
            }
            let mut v = self.voices[vi];
            if v.releasing {
                v.env *= r_coef;
                if v.env < 1e-4 {
                    v.active = false;
                    self.voices[vi] = v;
                    continue;
                }
            } else if v.env < 1.0 {
                v.env = (v.env + a_step).min(1.0);
            }
            let g = v.env * v.vel;
            for o in v.osc[..v.n].iter_mut() {
                let mut x = self.sin(o.phase);
                if b > 0.0 {
                    // the octave above each partial: sin 2p = 2 sin p cos p, one more lookup
                    let c = self.sin((o.phase + 0.25).fract());
                    x = (x + b * x * c) / (1.0 + 0.5 * b);
                }
                let y = x * o.amp * g;
                l += y * (0.5 - o.pan);
                r += y * (0.5 + o.pan);
                o.phase += o.freq * inv_sr;
                if o.phase >= 1.0 {
                    o.phase -= 1.0;
                }
            }
            self.voices[vi] = v;
        }
        // soft ceiling so a stack of chords never clips hard
        (l.tanh(), r.tanh())
    }

    pub fn active_voices(&self) -> usize {
        self.voices.iter().filter(|v| v.active).count()
    }
}
