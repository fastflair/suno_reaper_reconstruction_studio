# Suno-to-REAPER Reconstruction Studio — Starter v1.0

A local Windows utility for preparing one Suno song export for a REAPER reconstruction session.

## What it does

- Finds WAV/WAVE and MIDI files in one song folder.
- Analyzes WAV metadata and calculates duration, peak, RMS, DC offset and near-full-scale sample counts.
- Classifies stems from filenames (best effort).
- Suggests likely WAV/MIDI pairings using filenames.
- Writes a JSON manifest, CSV inventory, Markdown report and REAPER Lua importer.
- Imports each WAV and MIDI file onto a separate REAPER track.
- Never changes the source WAV or MIDI files.

## What it does not do

- Does not log in to Suno or download files automatically.
- Does not create MIDI. Export MIDI in Suno Studio where available.
- Does not automatically repair or time-align stems.
- Does not create a final mix or master.
- Does not prove human authorship or change the origin of AI-generated audio.

## Quick start

1. Install Python 3.10+ and the dependencies (see [section 2](#2-install-python-dependencies-windows-powershell)).
2. Put one Suno song's WAV stems (and any MIDI files) in a single folder, e.g. `D:\MusicProjects\Song_001\`.
3. Run:
   ```powershell
   python .\suno_reaper_studio.py "D:\MusicProjects\Song_001"
   ```
4. Open the generated `_reconstruction_studio\production_report.md`, then run `REAPER_IMPORT.lua` in a new, empty REAPER project to import the stems and MIDI.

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

Optional separate output folder:

```powershell
python .\suno_reaper_studio.py "D:\MusicProjects\Song_001" --output "D:\MusicProjects\Song_001\Studio_Prep"
```

The tool creates:

```text
_reconstruction_studio\
    manifest.json
    production_report.md
    audio_inventory.csv
    REAPER_IMPORT.lua
```

Open `production_report.md` to inspect the analysis.

## 4. Import into REAPER

1. Launch REAPER and create a **new empty project**.
2. Save it in the song's reconstruction output folder.
3. Place the edit cursor at 0:00.
4. Open `Actions` > `Show action list`.
5. Choose `ReaScript` > `Load` (or the Load button in the action list).
6. Select `REAPER_IMPORT.lua`.
7. Run the newly loaded action.

The script creates one track per WAV and MIDI file. Audio tracks are named `REF - ...`; MIDI tracks are named `MIDI - ...`.

**Important:** The script intentionally refuses to run if the current project already contains tracks. This prevents accidental insertion into an existing project. It inserts at the current edit cursor, so start at 0:00.

## 5. Reconstruct a track

For each MIDI/audio pair:

1. Solo the reference WAV and listen.
2. Solo the corresponding MIDI track and inspect its notes.
3. If the MIDI is useful, assign a virtual instrument to that MIDI track.
4. Correct pitches, note lengths, timing, velocities and articulations.
5. Compare the new instrument render against the original Suno stem in the full arrangement.
6. Keep the original if the replacement is not clearly better.

MIDI may omit guitar string choice, pick direction, slides, bends, muting and realistic strumming. These often need manual editing or a phrase-based guitar instrument library.

## 6. Suggested first pass

Do not rebuild every stem. Start with one song and identify the two weakest parts.

- Bass: often relatively straightforward to compare and reconstruct.
- Keys/piano: MIDI can be useful if the stem is clear.
- Drums: compare the Suno stem with a MIDI drum arrangement before replacing it.
- Guitar: use MIDI as a draft; guitar articulation and strumming need extra attention.
- Vocals: retain the original vocal stem unless you have a genuinely new vocal performance to substitute.

## 7. Troubleshooting

**`ModuleNotFoundError: No module named 'soundfile'`**  
Activate the virtual environment and run `pip install -r requirements.txt`.

**No WAV files found**  
Check that the Suno WAV exports are in the folder passed to the script. Subfolders are searched too.

**MIDI matching suggestions are wrong**  
Matching is filename-based only. Verify and rename tracks in REAPER after listening.

**REAPER says the project is not empty**  
Create a new project tab and run the importer there.

**Files are inserted at the wrong position**  
Place the REAPER edit cursor at 0:00 before running the script. This starter does not automatically time-align stems.

## 8. Provenance

Keep untouched copies of the Suno exports and retain your Suno project details, prompts, lyrics, melody references and editing history. This workflow is for production quality and creative reconstruction, not for disguising AI-generated material or evading distributor classification rules.

## Roadmap

Version 2 will be built around real Suno exports rather than assumptions. Planned upgrades, in priority order:

1. Automatic MIDI-to-WAV matching with better confidence scoring.
2. MIDI note and chord analysis.
3. Automatic instrument recommendations based on stem content.
4. REAPER project templates with virtual instrument routing.
5. Original-versus-reconstructed audio comparisons.
6. Automated mixing and mastering quality checks.

### Help shape version 2

Run the tool on a representative song (ideally one with guitar, bass, drums and vocals) and [open an issue](https://github.com/fastflair/suno_reaper_reconstruction_studio/issues) with the generated `manifest.json`, `production_report.md` and a few representative MIDI files. Only share material you have the rights to share.

## Support this project

This tool is free to use. If it saves you time, voluntary tips are appreciated:

**XRP:** `rhszv2Ghe8NbqPDmmdJvJ4Cq2E3hjfYnYh`  
**Venmo:** [@fastflair](https://venmo.com/u/fastflair)

## License

MIT © 2026 Larry Bowden. See [LICENSE](LICENSE).
