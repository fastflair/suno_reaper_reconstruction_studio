# Suno-to-REAPER Reconstruction Studio — v2.0

A local Windows utility for preparing one Suno song export for a REAPER reconstruction session.

## What it does

Everything happens before REAPER: the tool analyzes one Suno song's stems and MIDI, then writes a script that builds a ready-to-work REAPER project.

- **Stem analysis:** loudness (LUFS), true peak, dynamics (PLR), clipping, DC offset, stereo phase, high-frequency cutoff, band balance, alignment against the full mix, and the stems' actual tuning (A4 in Hz).
- **MIDI-to-WAV matching with confidence:** combines file names, instrument category, the MIDI drum channel and register, and the audio itself: whether the MIDI note timings line up with the stem's attacks, and whether its pitches match the stem's harmonic content. Generically named MIDI files are matched by content.
- **MIDI note and chord analysis:** tempo map (Suno writes a tempo event on every beat), key, per-part range, velocity spread, timing against the grid, polyphony, and a chord chart per half bar.
- **Clean MIDI parts:** each Suno MIDI file is split into one file per instrument (Suno labels parts with General MIDI instruments) at a single steady tempo, with stray drum hits separated. Note timing is kept within a millisecond of the original, so the parts still line up with the audio.
- **Instrument suggestions** per stem, from the instruments Suno transcribed and the sound of the stem.
- **REAPER project template:** one folder per stem holding the Suno audio and its MIDI parts, a virtual instrument on each MIDI track (from `instruments.json`), MIDI input and monitoring set up, colors, project sample rate and tempo, and a marker at every chord change.
- **Tuning help:** measures the stems' tuning so you can retune the finished song, for example to A4 = 432 Hz (see [Retune the finished song to 432 Hz](#retune-the-finished-song-to-432-hz)).
- Never changes the source WAV or MIDI files.

## What it does not do

- Does not log in to Suno or download files automatically.
- Does not create MIDI. Export MIDI in Suno Studio where available.
- Does not automatically repair or time-align stems (it measures and reports offsets).
- Does not create a final mix or master.
- Does not prove human authorship or change the origin of AI-generated audio.

## Quick start

1. Install Python 3.10+ and the dependencies (see [section 2](#2-install-python-dependencies-windows-powershell)).
2. Put one Suno song's WAV stems (and any MIDI files) in a single folder, e.g. `D:\MusicProjects\Song_001\`.
3. Run:
   ```powershell
   python .\suno_reaper_studio.py "D:\MusicProjects\Song_001"
   ```
4. Open the generated `_reconstruction_studio\production_report.md`, then run `REAPER_IMPORT.lua` in a new, empty REAPER project ([section 4](#4-import-into-reaper)) and follow the rebuild steps in [section 5](#5-rebuild-the-song-in-reaper).

**First test song:** pick one with guitar, bass, drums and vocals. That exercises the whole workflow across several instrument types.

## 1. Export from Suno

Create a separate folder for each song, for example:

```text
D:\MusicProjects\Song_001\
```

From Suno Studio / your Suno library, download the full mix WAV (optional reference), individual WAV stems, and MIDI files for stems where Suno offers **Get MIDI**. Keep original filenames if possible. Put all files for one song in the same folder.

Example:

```text
D:\MusicProjects\Song_001\
    Full_Mix.wav
    Vocals.wav
    Guitar.wav
    Bass.wav
    Drums.wav
    Guitar.mid
    Bass.mid
```

MIDI files are optional. Export them from Suno Studio using **Get MIDI** where available. Suno's available stem names and MIDI export availability can vary by song and current Studio interface. If MIDI is unavailable for a stem, leave it out.

## 2. Install Python dependencies (Windows PowerShell)

Install Python 3.10 or newer and Git. Clone this repository and open PowerShell in its folder:

```powershell
git clone https://github.com/fastflair/suno_reaper_reconstruction_studio.git
cd suno_reaper_reconstruction_studio
```

(Or use **Code > Download ZIP** on GitHub and extract it.) Then run:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If PowerShell blocks activation, run this once in the current PowerShell window:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

Then activate the environment again.

## 3. Prepare a song

```powershell
python .\suno_reaper_studio.py "D:\MusicProjects\Song_001"
```

Options:

| Option | What it does |
|---|---|
| `--output FOLDER` | Where to write the results (default: `SONG\_reconstruction_studio`) |
| `--tuning 432` | Retune the audio stems at import (item pitch; tempo unchanged). **Not recommended:** your virtual instruments then have to be retuned one by one to match. Retuning the finished song is simpler; see [section 6](#retune-the-finished-song-to-432-hz). |
| `--instruments FILE` | Instrument plugin list to use (default: `instruments.json` next to the script) |
| `--min-part-notes N` | Skip MIDI parts with fewer notes (default 8; tiny parts are usually transcription noise) |
| `--path-style auto/windows/posix` | How file paths are written for REAPER (default `auto`, see below) |

The tool creates:

```text
_reconstruction_studio\
    manifest.json           every measurement, in machine-readable form
    production_report.md    the readable report: instrument suggestions, chord chart, MIDI parts, matching
    audio_inventory.csv     one row per stem
    REAPER_IMPORT.lua       builds the REAPER project
    midi_parts\            cleaned MIDI, one file per instrument part
```

Open `production_report.md` to inspect the analysis.

### Running from WSL

If you run the tool inside WSL while REAPER runs on Windows, keep the song on a Windows drive and use the `/mnt/...` path:

```bash
python3 suno_reaper_studio.py /mnt/f/music/7_bells
```

Paths in `REAPER_IMPORT.lua` are converted to Windows form (`F:\music\...`) automatically.

### Choosing instruments

Edit `instruments.json` to name the plugins you own for each role (piano, bass, guitar, strings, harp, synth_pad, drums and so on). Use names as REAPER's FX browser shows them, such as `"VST3i: LABS (Spitfire Audio)"`. The first plugin REAPER finds is loaded; otherwise ReaSynth (or ReaSynDr for drums) is used.

## 4. Import into REAPER

1. Open REAPER and create a **new, empty project** (`File` > `New project`).
2. Open `Actions` > `Show action list`. Click `New action` > `Load ReaScript...`, select `REAPER_IMPORT.lua` in the song's `_reconstruction_studio` folder, then click `Run`.
3. If REAPER asks about MIDI import options or the tempo map while files load, answer **No** to importing the tempo map. The script has already set the project tempo, and the cleaned MIDI parts use that same tempo.
4. Read the summary message, and check REAPER's console window if one opens: it lists any file that couldn't be found or any track where no instrument plugin could be loaded.
5. Save the project (`File` > `Save project as...`) into the `_reconstruction_studio` folder. Leave "copy media" off: the project references the original Suno files, so don't move or rename them afterwards.

What you get:

- **One folder track per stem** (`STRINGS`, `BASS` ...). Inside: the Suno audio (`Strings (Suno stem)`) and one track per instrument part from Suno's MIDI (`Strings - Orchestral Harp (MIDI)`), each with a virtual instrument loaded. The folder track works as a bus for the stem and its rebuild.
- **MIDI tracks start muted**, so the song first plays exactly as Suno made it. MIDI input and monitoring are switched on for them, so you can also play the instrument from a keyboard.
- **Chord markers** along the timeline (from the report's chord chart), with the project tempo and time signature already set, so the grid follows the song.
- A full-mix reference, if your folder had one, muted at the top.

The script refuses to run in a project that already has tracks, and places every file at 0:00 whatever the edit cursor position.

### If you ran the tool with `--tuning 432`

The Suno stems were imported shifted down to 432 Hz, but your virtual instruments are still at 440 Hz, so they will sound out of tune against the stems. Put the stems back to normal tuning and retune the finished song instead ([section 6](#retune-the-finished-song-to-432-hz)):

1. Click in the track area and press **Ctrl+A** to select all items.
2. Press **F2** to open **Media Item Properties** (the title shows how many items are selected).
3. In **Take properties**, change **Pitch adjust (semitones)** to **0**.
4. Click **OK**.

## 5. Rebuild the song in REAPER

Work through one stem at a time. Open `production_report.md` next to REAPER: it lists, for each stem, what Suno transcribed, the suggested instrument and any audio problems.

1. **Listen to the original.** Solo the stem's folder track and play the song.
2. **Hear the MIDI version.** Unmute one MIDI part, then switch between it and the Suno stem by muting and unmuting each.
3. **Load a better instrument.** The built-in ReaSynth is only a placeholder. Open the track's FX (click the `FX` button) and replace it with a real piano, bass, string, harp or drum instrument. Once you know your favourites, add them to `instruments.json`, and future imports will load them automatically.
4. **Edit the notes.** Double-click a MIDI item to open the MIDI editor:
   - Fix wrong pitches and remove stray notes, since Suno's MIDI is a transcription.
   - Set note lengths and velocities.
   - If the report says velocities are all the same or the timing is perfectly on the grid, use `Edit` > `Humanize notes...` lightly.
5. **Decide what to keep.** For each part, choose one of three options:
   - Keep the Suno stem.
   - Layer the rebuilt part under it.
   - Replace it: mute the Suno stem and keep the rebuilt part.

   Keep the original wherever the rebuild isn't clearly better.
6. **Fix audio problems** the report lists for stems you keep:
   - High-pass filters on stems that shouldn't carry low end.
   - Narrowing phasey stereo.
   - Repairing clipping.
   - Not boosting above a high-frequency cutoff.

Tips by instrument:

- **Bass:** usually the easiest and most rewarding part to rebuild. Keep it mono in the low end.
- **Drums and percussion:** use the drum MIDI to trigger a drum sampler. Layering kick and snare samples under the Suno drums adds punch.
- **Keys, strings and harp:** the MIDI is often close; a good sample library makes a big difference quickly.
- **Guitar:** treat the MIDI as a sketch. Strumming, slides, bends and muting need editing or a phrase-based guitar library; re-playing is best if you can.
- **Vocals:** keep the Suno vocal unless you have a real new vocal performance. The vocal MIDI is a melody guide, not a replacement.

## 6. Mix and export

1. **Gain-stage.** Pull stem and instrument levels down so the loudest parts peak around −10 to −6 dBFS before adding effects.
2. **Mix.** Balance the folders, then add EQ, compression and reverb on the folder tracks.
3. **Check loudness.** Put a loudness meter on the master (JS: Loudness Meter Peak/RMS/LUFS). A common target for streaming is about −14 LUFS integrated with true peak at or below −1 dBTP.
4. **Check for clipping.** Play the loudest part and watch the master meter. If it hits 0 dB (red), lower the master fader a little.
5. **Keep your originals.** Keep the Suno files and your Suno project details along with the REAPER project.

### Render settings

Open `File` > `Render...` and use:

| Setting | Value |
|---|---|
| Source | **Master mix** |
| Bounds (dropdown next to Source) | **Entire project** |
| Tail | Tick it (1000 ms) if you added reverb or delay, so the last echo isn't cut off |
| Directory | Your output folder, e.g. `F:\reconstruction_studio\7_bells` |
| File name | A clear name, e.g. **`7_bells_440`** (the default `$project` would overwrite the same file on every render) |
| Sample rate | **48000** Hz (Suno's stems are 48 kHz) |
| Channels | **Stereo** |
| Render speed (dropdown on the right) | **Offline render, full speed** |
| Resample mode | **Sinc Interpolation: 192pt** |
| Format | **WAV**, WAV bit depth **24 bit PCM** |
| Dither | Off (not needed at 24-bit) |

Leave the other options at their defaults. Click **Dry run (no output)** first if you want REAPER to measure the song without writing a file: its peak should stay below about −1 dB. Then click **Render 1 file**.

### Retune the finished song to 432 Hz

Build and mix the song at normal tuning, then shift the finished render once. Everything moves together, so no instrument needs retuning, and the audio is only pitch-shifted once.

1. Render the finished song as above, e.g. `7_bells_440.wav`.
2. Create a new project (`File` > `New project`) and drag the WAV into it.
3. Click the item to select it and press **F2** to open **Media Item Properties**.
4. In **Pitch adjust (semitones)**, enter the shift:
   - **−0.3177** if your stems are at standard A4 = 440 Hz.
   - Otherwise check the **Tuning** line in `production_report.md`. For example, "A4 = 439.67 Hz" needs **−0.3047**. The formula is 12 × log2(432 ÷ measured A4).
5. Under **Take pitch shift/time stretch mode**, change the first dropdown from **Project default** to the **élastique … Pro** entry. The version number varies with your REAPER version. Leave the box next to it at its default.
6. Click **OK**. Leave "Preserve pitch when changing rate" as it is, and don't change the playback rate: the pitch adjust alone keeps the length and tempo the same.
7. Render again with the same settings, and name the file **`7_bells_432`**.

## 7. Troubleshooting

**`ModuleNotFoundError: No module named 'soundfile'` (or `scipy`)**  
Activate the virtual environment and run `pip install -r requirements.txt`.

**No WAV files found**  
Check that the Suno WAV exports are in the folder passed to the script. Subfolders are searched too.

**A MIDI file ended up in the wrong folder, or in its own "MIDI: ..." folder**  
Check the report's "Matching details" table. Low-confidence matches get their own folder rather than a guess. Drag the tracks into the right folder in REAPER, or rename the MIDI file to match its stem and run the tool again.

**REAPER says the project is not empty**  
Create a new project tab and run the importer there.

**"Missing file" in REAPER's console**  
The original files were moved or renamed after running the tool, or the path isn't reachable from Windows. If you ran the tool in WSL, the song must be on a Windows drive (`/mnt/c`, `/mnt/f` ...). Run the tool again after moving files.

**"No instrument plugin could be loaded" in REAPER's console**  
A name in `instruments.json` doesn't match REAPER's FX browser exactly. The track is left without an instrument; add one through the track's `FX` button.

**A MIDI part sounds out of time with the stem**  
Make sure you answered No to importing the MIDI tempo map, so the project stays at the tempo the script set. If the report warns that the tempo really changes during the song, the audio and MIDI still line up, but the bar grid will drift slightly.

**Rebuilt instruments sound out of tune against the stems**  
The stems were probably imported with `--tuning 432`. Set their pitch back to 0 (see [If you ran the tool with `--tuning 432`](#if-you-ran-the-tool-with---tuning-432)) and retune the finished song instead.

## 8. Provenance

Keep untouched copies of the Suno exports and retain your Suno project details, prompts, lyrics, melody references and editing history. This workflow is for production quality and creative reconstruction, not for disguising AI-generated material or evading distributor classification rules.

## Roadmap

Done in 2.0: MIDI-to-WAV matching with confidence scoring, MIDI note and chord analysis, instrument suggestions from stem content, and a REAPER project template with virtual instrument routing.

Next:

1. Original-versus-reconstructed audio comparisons.
2. Automated mixing and mastering quality checks.

### Help shape the next version

Run the tool on a representative song (ideally one with guitar, bass, drums and vocals) and [open an issue](https://github.com/fastflair/suno_reaper_reconstruction_studio/issues) with the generated `manifest.json`, `production_report.md` and a few representative MIDI files. Only share material you have the rights to share.

## Support this project

This tool is free to use. If it saves you time, voluntary tips are appreciated:

**XRP:** `rhszv2Ghe8NbqPDmmdJvJ4Cq2E3hjfYnYh`  
**Venmo:** [@fastflair](https://venmo.com/u/fastflair)

## License

MIT © 2026 Larry Bowden. See [LICENSE](LICENSE).
