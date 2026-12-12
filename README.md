# Suno-to-REAPER Reconstruction Studio — v2.0

A local utility that turns one Suno song (its WAV stems and MIDI files) into a ready-to-work REAPER project, so you can rebuild and remix the song with real instruments.

## How it works, and what to expect

**This tool does not change or clean up the audio itself.** It doesn't remove noise or artifacts, and it doesn't make the song sound sharper or clearer on its own. Your Suno files are never modified. What it does is the slow preparation work, so you can spend your time making the song better in REAPER:

1. **It analyzes the song** (Python, before REAPER):
   - It measures every stem: loudness, peaks, clipping, stereo problems, missing high frequencies and tuning.
   - It reads Suno's MIDI: which instruments Suno heard, the notes, tempo, key and chords.
   - It checks which MIDI file belongs to which stem by comparing the notes with the audio.
2. **It writes a report** (`production_report.md`) that tells you, stem by stem:
   - what Suno transcribed;
   - which instrument to rebuild it with;
   - which audio problems to fix.
3. **It builds the REAPER project for you** (`REAPER_IMPORT.lua`):
   - one folder per stem, with the Suno audio and each MIDI part on its own track with an instrument loaded;
   - the tempo, key/chord markers and sample rate set;
   - the render settings filled in;
   - a few safe automatic adjustments (see below).
4. **It applies automatic adjustments** in REAPER. These are standard mixing housekeeping, not a cure for the generated sound:
   - **Gain staging:** every stem is lowered by the same amount, so the mix has headroom.
   - **A cleanup and sharpen effect** on each stem: low cut, mono bass, narrower phasey stereo, transient punch for crisper attacks, and an exciter that adds high harmonics.
   - **ReaTune pitch correction** on the bass and lead vocal, set to the song's detected key.
   - **A gentle master chain:** EQ, light compression and a limiter.
   - **A loudness-normalized render** at −14 LUFS.
   - **A LOW END BOOST folder**, muted until you want it: a deep sub layer that follows the bass MIDI, and an 808-style boom on every kick drum, tuned to the song's key.
5. **You improve the song in REAPER.** Swap in better instruments, fix the MIDI notes, replace or layer the weakest parts, re-record vocals if you can, then mix. These steps are what make the song sound better and less generic. The biggest gains come from replacing parts with real or well-sampled instruments and real performances, not from processing the Suno audio.
6. **Optional: retune to A4 = 432 Hz** (`RETUNE_TO_432.lua`). This shifts the finished mix down by about a third of a semitone (about −31 cents) without changing its tempo. It makes the song very slightly lower in pitch. It doesn't make it cleaner or sharper, and many listeners can't hear the difference; it's a matter of taste.


## What it does

Everything happens before REAPER: the tool analyzes one Suno song's stems and MIDI, then writes a script that builds a ready-to-work REAPER project.

- **Stem analysis:** loudness (LUFS), true peak, dynamics (PLR), clipping, DC offset, stereo phase, high-frequency cutoff, band balance, alignment against the full mix, and the stems' actual tuning (A4 in Hz).
- **MIDI-to-WAV matching with confidence:** combines file names, instrument category, the MIDI drum channel and register, and the audio itself: whether the MIDI note timings line up with the stem's attacks, and whether its pitches match the stem's harmonic content. Generically named MIDI files are matched by content.
- **MIDI note and chord analysis:** tempo map (Suno writes a tempo event on every beat), key, per-part range, velocity spread, timing against the grid, polyphony, and a chord chart per half bar.
- **Clean MIDI parts:** each Suno MIDI file is split into one file per instrument (Suno labels parts with General MIDI instruments) at a single steady tempo, with stray drum hits separated. Note timing is kept within a millisecond of the original, so the parts still line up with the audio.
- **Instrument suggestions** per stem, from the instruments Suno transcribed and the sound of the stem.
- **REAPER project template:** one folder per stem holding the Suno audio and its MIDI parts, a virtual instrument on each MIDI track (from `instruments.json`), MIDI input and monitoring set up, colors, project sample rate and tempo, and a marker at every chord change.
- **Automatic adjustments:** gain staging, a cleanup and sharpen effect per stem (high-pass, mono bass, stereo width, transient punch, exciter) set from the analysis, ReaTune pitch correction to the detected key, a starter master chain, and loudness-normalized rendering. Use `--no-auto` to skip them.
- **Low end boost:** a sub-bass layer from the bass MIDI and an 808 boom from the kick drum MIDI, played by a built-in sub-bass synth.
- **Render presets and 432 Hz retuning:** the import fills in REAPER's render settings. With `--tuning 432`, a second script retunes the finished mix by the exact amount measured from the stems and renders it (see [Retune the finished song to 432 Hz](#retune-the-finished-song-to-432-hz)).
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
| `--tuning 432` | Also write `RETUNE_TO_432.lua`, which retunes your finished mix to A4 = 432 Hz and renders it. The pitch shift is calculated from the stems' measured tuning. The stems themselves are imported at their normal tuning. See [section 6](#retune-the-finished-song-to-432-hz). |
| `--instruments FILE` | Instrument plugin list to use (default: `instruments.json` next to the script) |
| `--no-auto` | Skip all automatic adjustments: gain staging, cleanup/sharpen, pitch correction, master chain and render loudness |
| `--no-sharpen` | Keep the cleanup effect but leave out transient punch and the exciter |
| `--no-pitch-correct` | Don't add ReaTune to the bass and lead vocal |
| `--no-low-end` | Don't add the LOW END BOOST tracks |
| `--learn-presets PROJECT.rpp` | Instead of preparing a song: read a saved REAPER project and store each MIDI part's plugin and preset in `instruments.json` |
| `--no-blend` | Keep the drum-kit and sub layers muted instead of switching them on at a starting level |
| `--min-part-notes N` | Skip MIDI parts with fewer notes (default 8; tiny parts are usually transcription noise) |
| `--path-style auto/windows/posix` | How file paths are written for REAPER (default `auto`, see below) |

The tool creates:

```text
_reconstruction_studio\
    manifest.json           every measurement, in machine-readable form
    production_report.md    the readable report: instrument suggestions, chord chart, MIDI parts, matching
    audio_inventory.csv     one row per stem
    REAPER_IMPORT.lua       builds the REAPER project
    RETUNE_TO_432.lua       retunes and renders the finished mix (only with --tuning 432)
    midi_parts\            cleaned MIDI, one file per instrument part
```

Open `production_report.md` to inspect the analysis.

### Running from WSL

If you run the tool inside WSL while REAPER runs on Windows, keep the song on a Windows drive and use the `/mnt/...` path:

```bash
python3 suno_reaper_studio.py /mnt/f/music/7_bells --tuning 432
```

Paths in `REAPER_IMPORT.lua` are converted to Windows form (`F:\music\...`) automatically.

### Choosing instruments

Edit `instruments.json` to name the plugins you own for each role (piano, bass, guitar, strings, harp, synth_pad, drums and so on). Use names as REAPER's FX browser shows them, such as `"VST3i: Surge XT (Surge Synth Team)"`. The first plugin REAPER finds is loaded; otherwise ReaSynth (or ReaSynDr for drums) is used.

The included `instruments.json` is set up for three free plugins:

| Parts | Plugin |
|---|---|
| Drums | MT-PowerDrumKit 2 (VST3) |
| Piano and electric piano | Splice INSTRUMENT (VST3) |
| Everything else: bass, pads, strings, synth voice, harp, guitar | Surge XT (VST3) |

Install them into `C:\Program Files\Common Files\VST3` (both MT-PowerDrumKit files go in the same folder), then in REAPER use `Options` > `Preferences` > `Plug-ins` > `VST` > **Re-scan**.

#### Your sounds on every import: presets

Plugins start on their default sound (Surge XT's is a plain "Init" saw wave). To have every import load the sounds you chose, save them once as REAPER presets with the names in `instruments.json` > `presets`:

| Preset name | Used for | Suggested sound |
|---|---|---|
| `Suno Drums` | all drum parts | MT-PowerDrumKit with the kit and mix you like |
| `Suno Piano` | piano and electric piano | a piano in Splice INSTRUMENT |
| `Suno Bass` | bass parts | a Surge XT patch from the **Basses** category |
| `Suno Pad` | synth pads | a Surge XT **Pads** patch |
| `Suno Strings` | string ensembles | a Surge XT strings-like pad |
| `Suno Voice` | choir and synth voice guide parts | a choir-like Surge XT **Pads** patch, or a soft **Leads** or **Winds** patch (avoid **Vocoder**: it needs an audio input) |

To save one: open the plugin on any track, choose the sound, then click **`+`** (top right of the FX window) > **Save preset...** and type the exact name. Use REAPER's **`+`** button, not the plugin's own save function (for example Surge XT's "Save patch"), which the import script can't load. REAPER remembers presets per plugin, so this works in every project. Until a preset exists, the import loads the plugin's default sound and REAPER's console lists the missing names. You can rename them or add other roles (for example `"harp"` or `"default"`) in `instruments.json`.

#### Learn your sounds from a finished project (recommended)

Instead of fixed names, you can choose a sound for each part while working on a song, and let the tool remember them:

1. In REAPER, for each MIDI part you like, choose a plugin and a sound. You may swap the plugin: add another instrument and bypass the first one.
2. Save each sound with **`+`** > **Save preset...**, using any name you like (for example `Keyboard` or `Synth_Pad1`).
3. Save the project (`Ctrl+S`).
4. Run:

   ```bash
   python3 suno_reaper_studio.py --learn-presets "/mnt/f/reconstruction_studio/7_bells/7_bells/7_bells.rpp"
   ```

The tool reads which plugin and preset each MIDI track uses, skipping bypassed plugins and anything that isn't one of your saved REAPER presets. It writes them into `instruments.json` > `parts`:
- as `"Stem/Part name"`, for example `"Keyboard/Acoustic Grand Piano"`, for the exact part;
- as `"Stem/part type"`, for example `"Keyboard/piano"`, as a fallback when another song's parts are named differently.

On every later import, those parts load the same plugin and sound automatically. Run it again whenever you change or add sounds; new entries replace old ones.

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
- **Render settings filled in** (`File` > `Render...`): master mix, entire project with a 1-second tail, 48 kHz stereo WAV, 24-bit. The file name is `<song>_440.wav` (e.g. `7_bells_440.wav`), saved in the output folder.

### Automatic adjustments

Unless you used `--no-auto`, the import script also applies these. The report's "Automatic adjustments" section lists exactly what was applied to your song. Each can be changed or switched off in REAPER, and the original files are untouched.

| Adjustment | What it does | Where to change it |
|---|---|---|
| **Gain staging** | Lowers every Suno stem by the same amount (e.g. −5.9 dB), so the summed mix sits near −20 LUFS. That leaves headroom for effects; the balance between stems doesn't change. A full-mix reference, if present, is loudness-matched for fair comparison. | Each item's volume: `Media Item Properties` (F2) > Volume |
| **Cleanup and sharpen** | Adds `JS: Suno Studio Stem Cleanup` to each stem. **Cleanup:** a high-pass below the lowest note the part plays (cuts rumble and mud), mono bass below 120 Hz, and phasey stereo narrowed to 70%. **Sharpen:** *transient punch* raises the first milliseconds of each hit by up to 6 dB, so attacks are crisper without making the sound louder. It's strongest on drums (35%) and off on vocals. The *exciter* adds new high harmonics from 3.5–6 kHz upward, which restores some "air"; it's stronger where the report finds the highs cut off. | The track's `FX` button. Drag the sliders, or bypass the effect to compare. |
| **Pitch correction** | Adds ReaTune to the bass and the lead vocal (backing vocals are skipped). It's set to the song's key, taken from the MIDI key signature, from the notes, or from the audio if there's no MIDI. ReaTune doesn't expose its key and scale to scripts, so the import script writes ReaTune's saved settings directly: automatic correction on, allowed notes = the song's scale. ReaTune's Key/Scale boxes may still show the defaults; the highlighted notes on its keyboard are what count. Major and minor keys are supported. | The track's `FX` button. Bypass it if it sounds robotic. |
| **Master chain** | ReaEQ (flat, ready for tone tweaks), ReaComp (2:1 at −18 dB, attack 30 ms, release 150 ms: light "glue"), ReaLimit (ceiling −1 dB). | The master track's `FX` button |
| **Render loudness** | The render is normalized to −14 LUFS integrated with a −1 dB true-peak limit, the common streaming target. The retune script uses the same setting. | `File` > `Render...` > Normalize/Limit |

The cleanup and sub-bass effects are small JSFX files that the script writes into REAPER's `Effects/Suno Studio` folder.

### Low end boost: thunderous bass from the MIDI

The `LOW END BOOST` folder (muted) uses the song's own MIDI to add weight under the Suno bass:

- **Sub layer:** a deep sine that follows the bass notes, folded into the 32–64 Hz octave. This turns a light bass line into a heavy one.
- **808 boom on kick:** one 808-style note on every kick drum hit, tuned to the song's key, with a fast pitch drop for a "thunder" effect. It's only as busy as the song's kick pattern; sparse kicks give sparse booms.

To use them, unmute a track, play the loudest section, and raise its fader until the low end feels right. Check on headphones or a subwoofer, because small speakers barely reproduce these frequencies. The synth's **Drive** control adds harmonics so the sub is heard on small speakers too. **Decay**, **Sustain** and **Pitch drop** shape the boom.

The script refuses to run in a project that already has tracks, and places every file at 0:00 whatever the edit cursor position.

### If your stems were imported retuned (projects made before this update)

An earlier version of `--tuning 432` shifted the Suno stems at import, which leaves your virtual instruments (still at 440 Hz) out of tune with them. You can tell because the stems' **Pitch adjust** shows a value such as −0.3047. Put the stems back to normal tuning and retune the finished song instead ([section 6](#retune-the-finished-song-to-432-hz)):

1. Click in the track area and press **Ctrl+A** to select all items.
2. Press **F2** to open **Media Item Properties** (the title shows how many items are selected).
3. In **Take properties**, change **Pitch adjust (semitones)** to **0**.
4. Click **OK**.

### What to do after the import: three levels

You can export straight away, or go further. Pick a level:

**Level 1, quick (about 10 minutes): check, then export.** Everything automatic is already applied; the MIDI tracks are muted, so they don't change the sound.
1. **Listen through once** and watch the master meter. It shouldn't hit red; if it does, lower the master fader.
2. **Compare with the original.** Solo the muted **Full Mix** track at the top to hear Suno's original, then unsolo it. Toggle each automatic effect's bypass to check it helps. Bypass any that sound worse, for example ReaTune making a vocal robotic or the exciter making a stem harsh.
3. **Save** (`Ctrl+S`), then export: `File` > `Render...` > **Render 1 file**. The settings are already filled in, and you get `<song>_440.wav`.
4. **For 432 Hz:** run `RETUNE_TO_432.lua` from the action list (only if you used `--tuning 432`). See [Retune the finished song to 432 Hz](#retune-the-finished-song-to-432-hz).

**Level 2, medium (add 15–30 minutes): heavier bass, punchier drums.** The import now switches these layers on for you at starting levels (use `--no-blend` to keep them muted):
- **Punchier drums:** the drum MIDI track in the **DRUMS** folder plays your drum plugin (MT-PowerDrumKit) at −8 dB under the Suno drum stem. It's only switched on when the drum MIDI matched the drum stem with high confidence and a real drum plugin loaded, not the ReaSynDr placeholder. Balance the two faders: more kit for sharper hits, more Suno stem for the original feel.
- **Heavier bass:** **Sub layer** in the **LOW END BOOST** folder plays at −12 dB. Raise its fader during a loud part until the bass feels full but not boomy, and check on headphones. The **808 boom** track stays muted; try it on songs with a busy kick pattern.
- **Your sounds:** if you've saved the presets described in [Choosing instruments](#choosing-instruments), the MIDI tracks already play them. Otherwise, pick sounds now and save the presets so the next song gets them automatically.
- Then export as in level 1.

**Level 3, full rebuild: replace Suno parts with your own instruments.** This changes the song most and takes longest. Follow the steps below, one folder at a time. Re-recording the vocal yourself is the single biggest change.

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

1. **Gain-stage.** The Suno stems are already lowered automatically. Keep the instruments you add at a similar level: loudest parts peaking around −10 to −6 dBFS.
2. **Mix.** Balance the folders, then add EQ, compression and reverb on the folder tracks.
3. **Check loudness.** Put a loudness meter on the master (JS: Loudness Meter Peak/RMS/LUFS) to see how the mix develops. The render is normalized to −14 LUFS with a −1 dBTP true-peak limit automatically, so you don't need to push the mix loud yourself.
4. **Check for clipping.** Play the loudest part and watch the master meter. If it hits 0 dB (red), lower the master fader a little.
5. **Keep your originals.** Keep the Suno files and your Suno project details along with the REAPER project.

### Render settings

`REAPER_IMPORT.lua` fills these in for you, so normally you just open `File` > `Render...`, check them, and click **Render 1 file**. For reference, or if you change them:

| Setting | Value |
|---|---|
| Source | **Master mix** |
| Bounds (dropdown next to Source) | **Entire project** |
| Tail | On, 1000 ms, so reverb or delay at the end isn't cut off |
| Directory | The song's output folder (`_reconstruction_studio`), filled in automatically |
| File name | **`7_bells_440`** (`<song>_440`), filled in automatically. Keep this name if you'll use the retune script, which looks for it. |
| Sample rate | **48000** Hz (Suno's stems are 48 kHz) |
| Channels | **Stereo** |
| Render speed (dropdown on the right) | **Offline render, full speed** (REAPER's default; not set by the script) |
| Resample mode | **Sinc Interpolation: 192pt** (not set by the script; choose it once) |
| Format | **WAV**, WAV bit depth **24 bit PCM** |
| Dither | Off (not needed at 24-bit) |
| Normalize/Limit | Normalize to −14 LUFS-I, brickwall limit −1 dB true peak (set automatically unless `--no-auto`) |

Leave the other options at their defaults. Click **Dry run (no output)** first if you want REAPER to measure the song without writing a file: its peak should stay below about −1 dB. Then click **Render 1 file**.

### Retune the finished song to 432 Hz

Build and mix the song at normal tuning, then shift the finished render once. Everything moves together, so no instrument needs retuning, and the audio is only pitch-shifted once.

**Automatic (recommended):** run the tool with `--tuning 432`. Once `7_bells_440.wav` is rendered:

1. In REAPER, open `Actions` > `Show action list` > `New action` > `Load ReaScript...` and run **`RETUNE_TO_432.lua`** from the output folder.
2. It opens a new project tab if needed, finds `7_bells_440.wav` and asks you to confirm. Choose **No** to pick a different file.
3. It sets **Pitch adjust** to the computed value (−0.3047 for stems measured at 439.67 Hz). It also picks the newest **élastique Pro** pitch shift mode your REAPER has and fills in the render settings.
4. Choose **Yes** to render `7_bells_432.wav` straight away, or **No** to open the Render window and check the settings first.

**By hand**, if you prefer:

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

**"A Suno Studio effect could not be loaded" in REAPER's console**  
REAPER hadn't noticed the newly installed effects yet. Open the FX browser on any track and press **F5** to rescan. Then either run the import script again in a new project, or add `JS: Suno Studio Stem Cleanup` / `JS: Suno Studio Sub Bass` to the listed tracks by hand, with the settings from the report.

**"ReaTune was added but its key/scale could not be set"**  
Open ReaTune on the listed tracks. In its Correction tab, enable automatic pitch correction and choose the key shown in the message.

**ReaComp or ReaLimit settings look wrong**  
The script sets them by matching the values REAPER displays. If a REAPER version names a control differently, the console says so; set threshold, ratio and ceiling by hand as listed in the report.

**Rebuilt instruments sound out of tune against the stems**  
The stems were probably imported with an earlier version of `--tuning 432`. Set their pitch back to 0 (see [If your stems were imported retuned](#if-your-stems-were-imported-retuned-projects-made-before-this-update)) and retune the finished song instead.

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
