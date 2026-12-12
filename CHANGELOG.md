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
- `--tuning` option to retune audio stems (e.g. A4 = 432 Hz).

## 1.0
- WAV/MIDI inventory and basic audio analysis.
- Filename-based MIDI/audio match suggestions.
- Generated REAPER Lua importer for empty projects.
- Source files are read-only.
