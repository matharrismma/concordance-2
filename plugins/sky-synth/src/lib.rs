//! Sky Synth: pick an element, a planet, the Sun or the early universe and play its chord.
//! See README.md for the rule that turns a measurement into a note.

use nih_plug::prelude::*;
use std::sync::Arc;

pub mod engine;
pub mod levels;

use engine::{Engine, Mode, Settings};

#[derive(Enum, Debug, PartialEq, Eq, Clone, Copy)]
pub enum PlayMode {
    #[name = "Chord on the key"]
    Chord,
    #[name = "Chord in its own key"]
    TrueKey,
    #[name = "Snap key to its notes"]
    Snap,
}

#[derive(Enum, Debug, PartialEq, Eq, Clone, Copy)]
pub enum TuningChoice {
    #[name = "Measured"]
    Measured,
    #[name = "Simple ratios"]
    SimpleRatios,
    #[name = "Piano keys"]
    PianoKeys,
}

#[derive(Params)]
pub struct SkyParams {
    #[id = "body"]
    pub body: IntParam,
    #[id = "depth"]
    pub depth: IntParam,
    #[id = "mode"]
    pub mode: EnumParam<PlayMode>,
    #[id = "tuning"]
    pub tuning: EnumParam<TuningChoice>,
    #[id = "snaplv"]
    pub snap_levels: BoolParam,
    #[id = "attack"]
    pub attack: FloatParam,
    #[id = "release"]
    pub release: FloatParam,
    #[id = "bright"]
    pub brightness: FloatParam,
    #[id = "gain"]
    pub gain: FloatParam,
}

impl Default for SkyParams {
    fn default() -> Self {
        let l = levels::levels();
        let last = l.nodes.len() as i32 - 1;
        let start = l.index("hydrogen").unwrap_or(0) as i32;
        SkyParams {
            body: IntParam::new("Body", start, IntRange::Linear { min: 0, max: last })
                .with_value_to_string(Arc::new(|v| levels::levels().nodes[v as usize].name.clone()))
                .with_string_to_value(Arc::new(|s| {
                    let s = s.trim().to_lowercase();
                    let nodes = &levels::levels().nodes;
                    nodes
                        .iter()
                        .position(|n| n.name.to_lowercase() == s || n.id == s)
                        .or_else(|| nodes.iter().position(|n| n.name.to_lowercase().starts_with(&s)))
                        .map(|i| i as i32)
                })),
            depth: IntParam::new("Depth (levels)", 2, IntRange::Linear { min: 1, max: 4 }),
            mode: EnumParam::new("Mode", PlayMode::Chord),
            tuning: EnumParam::new("Tuning", TuningChoice::Measured),
            snap_levels: BoolParam::new("Snap levels to parent", false),
            attack: FloatParam::new("Attack", 20.0, FloatRange::Skewed { min: 1.0, max: 4000.0, factor: FloatRange::skew_factor(-2.0) })
                .with_unit(" ms"),
            release: FloatParam::new("Release", 800.0, FloatRange::Skewed { min: 5.0, max: 8000.0, factor: FloatRange::skew_factor(-2.0) })
                .with_unit(" ms"),
            brightness: FloatParam::new("Brightness", 0.2, FloatRange::Linear { min: 0.0, max: 1.0 }),
            gain: FloatParam::new("Gain", util::db_to_gain(-6.0), FloatRange::Skewed {
                min: util::db_to_gain(-36.0),
                max: util::db_to_gain(6.0),
                factor: FloatRange::gain_skew_factor(-36.0, 6.0),
            })
            .with_smoother(SmoothingStyle::Logarithmic(30.0))
            .with_unit(" dB")
            .with_value_to_string(formatters::v2s_f32_gain_to_db(1))
            .with_string_to_value(formatters::s2v_f32_gain_to_db()),
        }
    }
}

pub struct SkySynth {
    params: Arc<SkyParams>,
    engine: Engine,
}

impl Default for SkySynth {
    fn default() -> Self {
        SkySynth { params: Arc::new(SkyParams::default()), engine: Engine::new(48_000.0) }
    }
}

impl SkySynth {
    fn settings(&self) -> Settings {
        let p = &self.params;
        Settings {
            node: p.body.value() as usize,
            depth: p.depth.value() as u8,
            snap_levels: p.snap_levels.value(),
            mode: match p.mode.value() {
                PlayMode::Chord => Mode::Chord,
                PlayMode::TrueKey => Mode::TrueKey,
                PlayMode::Snap => Mode::Snap,
            },
            attack_s: p.attack.value() / 1000.0,
            release_s: p.release.value() / 1000.0,
            brightness: p.brightness.value(),
            tuning: match p.tuning.value() {
                TuningChoice::Measured => levels::Tuning::Measured,
                TuningChoice::SimpleRatios => levels::Tuning::SimpleRatios,
                TuningChoice::PianoKeys => levels::Tuning::PianoKeys,
            },
        }
    }
}

impl Plugin for SkySynth {
    const NAME: &'static str = "Sky Synth";
    const VENDOR: &'static str = "Narrow Highway";
    const URL: &'static str = "https://github.com/matharrismma/concordance-2";
    const EMAIL: &'static str = "";
    const VERSION: &'static str = env!("CARGO_PKG_VERSION");

    const AUDIO_IO_LAYOUTS: &'static [AudioIOLayout] = &[AudioIOLayout {
        main_input_channels: None,
        main_output_channels: NonZeroU32::new(2),
        ..AudioIOLayout::const_default()
    }];
    const MIDI_INPUT: MidiConfig = MidiConfig::Basic;
    const SAMPLE_ACCURATE_AUTOMATION: bool = true;

    type SysExMessage = ();
    type BackgroundTask = ();

    fn params(&self) -> Arc<dyn Params> {
        self.params.clone()
    }

    fn initialize(&mut self, _: &AudioIOLayout, cfg: &BufferConfig, _: &mut impl InitContext<Self>) -> bool {
        levels::levels();
        self.engine.set_sample_rate(cfg.sample_rate);
        true
    }

    fn reset(&mut self) {
        self.engine.reset();
    }

    fn process(&mut self, buffer: &mut Buffer, _: &mut AuxiliaryBuffers, ctx: &mut impl ProcessContext<Self>) -> ProcessStatus {
        let mut next = ctx.next_event();
        for (i, mut ch) in buffer.iter_samples().enumerate() {
            let s = self.settings();
            while let Some(ev) = next {
                if ev.timing() > i as u32 {
                    break;
                }
                match ev {
                    NoteEvent::NoteOn { note, channel, voice_id, velocity, .. } => {
                        self.engine.note_on(&s, note, channel, voice_id, velocity)
                    }
                    NoteEvent::NoteOff { note, channel, voice_id, .. } => self.engine.note_off(note, channel, voice_id),
                    NoteEvent::Choke { .. } => self.engine.all_off(),
                    _ => {}
                }
                next = ctx.next_event();
            }
            let g = self.params.gain.smoothed.next();
            let (l, r) = self.engine.tick(&s);
            let mut it = ch.iter_mut();
            if let Some(x) = it.next() {
                *x = l * g;
            }
            if let Some(x) = it.next() {
                *x = r * g;
            }
        }
        ProcessStatus::Normal
    }
}

impl ClapPlugin for SkySynth {
    const CLAP_ID: &'static str = "com.narrowhighway.sky-synth";
    const CLAP_DESCRIPTION: Option<&'static str> = Some("Measured frequencies as nested chords");
    const CLAP_MANUAL_URL: Option<&'static str> = None;
    const CLAP_SUPPORT_URL: Option<&'static str> = None;
    const CLAP_FEATURES: &'static [ClapFeature] = &[ClapFeature::Instrument, ClapFeature::Synthesizer, ClapFeature::Stereo];
}

impl Vst3Plugin for SkySynth {
    const VST3_CLASS_ID: [u8; 16] = *b"NarrowHwySkySyn1";
    const VST3_SUBCATEGORIES: &'static [Vst3SubCategory] = &[Vst3SubCategory::Instrument, Vst3SubCategory::Synth];
}

nih_export_clap!(SkySynth);
nih_export_vst3!(SkySynth);
