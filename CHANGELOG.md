# Changelog

## 2.0
- WSL2 support: file paths in the REAPER script are converted to Windows paths.
- Fixed: stems could be staggered in time or land on the wrong track during import.
- Fixed: filename classification ("Lead Guitar" was vocals, "Electric Piano" was guitar).
- Stem analysis: LUFS, true peak, PLR, clipping runs, stereo phase, HF cutoff, band balance,
  alignment against the full mix, measured tuning.
- MIDI-to-WAV matching using audio content (onset timing and pitch fit) with confidence and runner-up.
- MIDI analysis: tempo map, key, chord chart, per-part note statistics.
- Clean per-instrument MIDI parts at a steady tempo (`midi_parts/`).
- Instrument suggestions per stem.
- REAPER template: folders per stem, virtual instruments from `instruments.json`, MIDI input,
  colors, tempo, sample rate and chord markers.
- `--tuning 432` writes RETUNE_TO_432.lua: retunes the finished mix by the measured amount,
  selects élastique Pro and renders it. Stems are no longer retuned at import.
- REAPER_IMPORT.lua fills in the render settings (<song>_440.wav, 48 kHz, 24-bit WAV, stereo, tail).
- Fixed: files from an earlier run's output folder were picked up as Suno exports.
- Automatic adjustments (skip with --no-auto): gain staging, a cleanup JSFX per stem (high-pass,
  mono bass, stereo width) set from the analysis, a starter master chain (ReaEQ, ReaComp,
  ReaLimit), and render normalization to -14 LUFS / -1 dBTP.
- Sharpen (on by default): transient punch and an exciter in the cleanup effect, set per instrument.
- ReaTune pitch correction on bass and lead vocal, set to the detected key (MIDI key signature,
  note analysis, or audio chroma when there is no MIDI).
- LOW END BOOST folder: a sub-bass layer following the bass MIDI and an 808 boom on every kick,
  played by a new sub-bass JSFX synth.
- ReaTune key/scale written directly into its saved state (its key isn't exposed to scripts).
- Instrument presets: instruments.json > presets names a REAPER preset per role, loaded on import;
  missing presets are listed in REAPER's console. Defaults for MT-PowerDrumKit, Splice INSTRUMENT
  and Surge XT.
- Layers switched on at starting levels: the drum kit under the Suno drums (-8 dB, only with a real
  drum plugin and a high-confidence match) and the sub layer (-12 dB). --no-blend keeps them muted.
- --learn-presets PROJECT.rpp: reads each MIDI track's active instrument and preset from a saved
  REAPER project (skipping bypassed plugins and unsaved presets) into instruments.json > parts,
  keyed "Stem/Part name" with "Stem/role" fallbacks; imports load them per part.

## 1.0
- WAV/MIDI inventory and basic audio analysis.
- Filename-based MIDI/audio match suggestions.
- Generated REAPER Lua importer for empty projects.
- Source files are read-only.
