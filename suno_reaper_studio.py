#!/usr/bin/env python3
"""Suno-to-REAPER Reconstruction Studio.

Analyzes one Suno song's WAV stems and MIDI exports, writes a manifest and a
production report with remastering guidance, and generates a REAPER Lua script
that builds the reconstruction project. Source files are never modified.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import platform
import re
import struct
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

try:
    import numpy as np
    import soundfile as sf
    from scipy import signal
except ImportError:
    print("Missing dependencies. Run: python -m pip install -r requirements.txt", file=sys.stderr)
    raise

VERSION = "2.0"
AUDIO_EXTS = {".wav", ".wave"}
OWN_FOLDERS = {"_reconstruction_studio", "midi_parts"}
MIDI_EXTS = {".mid", ".midi"}

# Checked in order; the first category with a matching word wins, so specific
# instruments come before generic words ("Lead Guitar" -> guitar, "Synth Bass" -> bass).
CATEGORY_RULES = [
    ("drums", ("drum", "percussion", "perc", "kick", "snare", "tom", "cymbal", "hat", "hihat", "clap")),
    ("bass", ("bass", "sub", "808")),
    ("guitar", ("guitar", "gtr", "banjo", "mandolin", "ukulele", "uke")),
    ("keys", ("piano", "keyboard", "keys", "organ", "synth", "rhodes", "pad", "epiano")),
    ("strings", ("string", "violin", "viola", "fiddle", "cello", "orchestra", "orchestral")),
    ("brass", ("brass", "trumpet", "trombone", "horn", "tuba")),
    ("woodwinds", ("woodwind", "sax", "saxophone", "flute", "clarinet", "oboe", "harmonica")),
    ("vocals", ("vocal", "vox", "voice", "choir", "lead", "backing", "harmony", "harmonies", "bgv", "acapella")),
    ("fx", ("fx", "sfx", "effect", "riser", "ambience", "ambient", "noise")),
    ("mix", ("mix", "mixdown", "master", "full", "instrumental")),
]
CATEGORY_ORDER = ["mix", "drums", "bass", "guitar", "keys", "strings", "brass", "woodwinds", "vocals", "fx", "other"]
CATEGORY_COLORS = {
    "mix": (120, 120, 120), "drums": (214, 88, 72), "bass": (230, 160, 60), "guitar": (225, 205, 80),
    "keys": (110, 190, 110), "strings": (80, 180, 190), "brass": (200, 140, 60),
    "woodwinds": (150, 200, 120), "vocals": (90, 140, 230), "fx": (170, 110, 200), "other": (150, 150, 150),
}
NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLAT_NAMES = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]

GM_NAMES = [
    "Acoustic Grand Piano", "Bright Acoustic Piano", "Electric Grand Piano", "Honky-tonk Piano",
    "Electric Piano 1", "Electric Piano 2", "Harpsichord", "Clavinet",
    "Celesta", "Glockenspiel", "Music Box", "Vibraphone", "Marimba", "Xylophone", "Tubular Bells", "Dulcimer",
    "Drawbar Organ", "Percussive Organ", "Rock Organ", "Church Organ", "Reed Organ", "Accordion", "Harmonica",
    "Tango Accordion",
    "Acoustic Guitar (nylon)", "Acoustic Guitar (steel)", "Electric Guitar (jazz)", "Electric Guitar (clean)",
    "Electric Guitar (muted)", "Overdriven Guitar", "Distortion Guitar", "Guitar Harmonics",
    "Acoustic Bass", "Electric Bass (finger)", "Electric Bass (pick)", "Fretless Bass", "Slap Bass 1",
    "Slap Bass 2", "Synth Bass 1", "Synth Bass 2",
    "Violin", "Viola", "Cello", "Contrabass", "Tremolo Strings", "Pizzicato Strings", "Orchestral Harp", "Timpani",
    "String Ensemble 1", "String Ensemble 2", "Synth Strings 1", "Synth Strings 2", "Choir Aahs", "Voice Oohs",
    "Synth Voice", "Orchestra Hit",
    "Trumpet", "Trombone", "Tuba", "Muted Trumpet", "French Horn", "Brass Section", "Synth Brass 1", "Synth Brass 2",
    "Soprano Sax", "Alto Sax", "Tenor Sax", "Baritone Sax", "Oboe", "English Horn", "Bassoon", "Clarinet",
    "Piccolo", "Flute", "Recorder", "Pan Flute", "Blown Bottle", "Shakuhachi", "Whistle", "Ocarina",
    "Lead 1 (square)", "Lead 2 (sawtooth)", "Lead 3 (calliope)", "Lead 4 (chiff)", "Lead 5 (charang)",
    "Lead 6 (voice)", "Lead 7 (fifths)", "Lead 8 (bass + lead)",
    "Pad 1 (new age)", "Pad 2 (warm)", "Pad 3 (polysynth)", "Pad 4 (choir)", "Pad 5 (bowed)", "Pad 6 (metallic)",
    "Pad 7 (halo)", "Pad 8 (sweep)",
    "FX 1 (rain)", "FX 2 (soundtrack)", "FX 3 (crystal)", "FX 4 (atmosphere)", "FX 5 (brightness)",
    "FX 6 (goblins)", "FX 7 (echoes)", "FX 8 (sci-fi)",
    "Sitar", "Banjo", "Shamisen", "Koto", "Kalimba", "Bagpipe", "Fiddle", "Shanai",
    "Tinkle Bell", "Agogo", "Steel Drums", "Woodblock", "Taiko Drum", "Melodic Tom", "Synth Drum", "Reverse Cymbal",
    "Guitar Fret Noise", "Breath Noise", "Seashore", "Bird Tweet", "Telephone Ring", "Helicopter", "Applause",
    "Gunshot",
]
# Instrument roles used to pick a plugin from instruments.json (one per General MIDI family).
GM_ROLES = ["piano", "chromatic_percussion", "organ", "guitar", "bass", "strings", "ensemble", "brass",
            "reed", "pipe", "synth_lead", "synth_pad", "synth_fx", "ethnic", "percussive", "sound_fx"]
GM_DRUMS = {35: "Kick 2", 36: "Kick", 37: "Side Stick", 38: "Snare", 39: "Clap", 40: "Snare 2", 41: "Low Floor Tom",
            42: "Closed Hat", 43: "Floor Tom", 44: "Pedal Hat", 45: "Low Tom", 46: "Open Hat", 47: "Low-Mid Tom",
            48: "Hi-Mid Tom", 49: "Crash", 50: "High Tom", 51: "Ride", 52: "China", 53: "Ride Bell",
            54: "Tambourine", 55: "Splash", 56: "Cowbell", 57: "Crash 2", 59: "Ride 2", 69: "Cabasa",
            70: "Maracas", 75: "Claves", 81: "Open Triangle", 80: "Mute Triangle", 82: "Shaker"}


def gm_role(program):
    if 46 == program:
        return "harp"
    if 52 <= program <= 54:
        return "choir"
    return GM_ROLES[program // 8]


STREAMING_LUFS, STREAMING_TP = -14.0, -1.0


# ---------------------------------------------------------------- names

def tokens(name):
    """Split a file name into lowercase words, including CamelCase parts."""
    return [t.lower() for t in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", Path(name).stem)]


def _word_match(token, word):
    return token == word or token == word + "s" or (len(word) >= 4 and token.startswith(word))


def classify(name):
    toks = tokens(name)
    for category, words in CATEGORY_RULES:
        if any(_word_match(t, w) for t in toks for w in words):
            return category
    return "other"


def safe_name(name):
    return re.sub(r"[^a-z0-9]+", "", Path(name).stem.lower())


# ---------------------------------------------------------------- paths

def running_in_wsl():
    return "microsoft" in platform.uname().release.lower()


def to_reaper_path(path, style):
    """Return the path as REAPER will need it. REAPER runs on Windows, so paths
    produced under WSL (/mnt/d/...) must be converted to D:\\... form."""
    s = str(path)
    if style == "posix" or (style == "auto" and not running_in_wsl()):
        return s
    m = re.match(r"^/mnt/([a-zA-Z])(/.*)?$", s)
    if m:
        return f"{m.group(1).upper()}:" + (m.group(2) or "/").replace("/", "\\")
    try:
        return subprocess.run(["wslpath", "-w", s], capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return s


# ---------------------------------------------------------------- audio analysis

def db(x):
    return 20 * math.log10(x) if x and x > 0 else None


def rnd(x, n=2):
    return None if x is None or not math.isfinite(x) else round(float(x), n)


def k_weighting_sos(sr):
    """ITU-R BS.1770 K-weighting (pre-filter shelf + RLB high-pass) for any sample rate."""
    f0, gain_db, q = 1681.974450955533, 3.999843853973347, 0.7071752369554196
    k = math.tan(math.pi * f0 / sr)
    vh = 10 ** (gain_db / 20)
    vb = vh ** 0.4996667741545416
    a0 = 1 + k / q + k * k
    shelf = [(vh + vb * k / q + k * k) / a0, 2 * (k * k - vh) / a0, (vh - vb * k / q + k * k) / a0,
             1.0, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0]
    f0, q = 38.13547087602444, 0.5003270373238773
    k = math.tan(math.pi * f0 / sr)
    a0 = 1 + k / q + k * k
    highpass = [1.0, -2.0, 1.0, 1.0, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0]
    return np.array([shelf, highpass])


def integrated_loudness(data, sr):
    """BS.1770-4 gated integrated loudness in LUFS, or None for silence / very short files."""
    n = data.shape[0]
    block, step = int(round(0.4 * sr)), int(round(0.1 * sr))
    if n < block:
        return None
    sq = signal.sosfilt(k_weighting_sos(sr), data.astype(np.float64), axis=0)
    np.square(sq, out=sq)
    np.cumsum(sq, axis=0, out=sq)
    starts = np.arange(0, n - block + 1, step)
    ends = sq[starts + block - 1]
    before = np.where(starts[:, None] > 0, sq[np.maximum(starts - 1, 0)], 0.0)
    power = ((ends - before) / block).sum(axis=1)
    with np.errstate(divide="ignore"):
        lk = -0.691 + 10 * np.log10(power)
    gated = power[lk > -70]
    if not gated.size:
        return None
    relative = -0.691 + 10 * math.log10(gated.mean()) - 10
    final = power[(lk > -70) & (lk > relative)]
    return -0.691 + 10 * math.log10(final.mean())


def true_peak(data, sr):
    """Approximate true peak: 4x oversampled, processed in chunks to limit memory."""
    peak = float(np.abs(data).max()) if data.size else 0.0
    if sr >= 176400 or not data.size:
        return peak
    n, chunk, pad = data.shape[0], sr * 10, 64
    for ch in range(data.shape[1]):
        for start in range(0, n, chunk):
            lo, hi = max(0, start - pad), min(n, start + chunk + pad)
            up = signal.resample_poly(data[lo:hi, ch].astype(np.float64), 4, 1)
            a = (start - lo) * 4
            b = a + (min(n, start + chunk) - start) * 4
            peak = max(peak, float(np.abs(up[a:b]).max()))
    return peak


def clip_runs(data, threshold=0.999, min_run=3):
    """Count runs of >= min_run consecutive samples at full scale (likely hard clipping)."""
    count = 0
    for ch in range(data.shape[1]):
        hot = (np.abs(data[:, ch]) >= threshold).astype(np.int8)
        if not hot.any():
            continue
        edges = np.diff(np.concatenate(([0], hot, [0])))
        count += int(np.count_nonzero(np.flatnonzero(edges == -1) - np.flatnonzero(edges == 1) >= min_run))
    return count


BANDS = [("sub", 0, 60), ("low", 60, 250), ("low_mid", 250, 2000),
         ("high_mid", 2000, 6000), ("high", 6000, 12000), ("air", 12000, 1e9)]


def spectrum_stats(mono, sr):
    """Band balance (dB relative to total energy) and detection of a hard high-frequency cutoff."""
    nper = 8192
    out = {f"band_{name}_db": None for name, _, _ in BANDS}
    out["hf_cutoff_hz"] = None
    out["spectral_centroid_hz"] = None
    if mono.size < nper:
        return out
    f, p = signal.welch(mono, sr, nperseg=nper)
    total = p.sum()
    if total <= 0:
        return out
    out["spectral_centroid_hz"] = int(round(float((f * p).sum() / total)))
    for name, lo, hi in BANDS:
        out[f"band_{name}_db"] = rnd(10 * math.log10(max(p[(f >= lo) & (f < hi)].sum(), 1e-30) / total), 1)
    width = max(1, int(round(100 / (f[1] - f[0]))))
    pdb = 10 * np.log10(np.convolve(p, np.ones(width) / width, mode="same") + 1e-30)
    nyquist = sr / 2
    best = None
    for fc in np.arange(10000, nyquist - 1000, 250):
        below = pdb[(f >= fc - 1500) & (f < fc - 250)]
        above = pdb[f >= fc + 250]
        if not below.size or not above.size:
            continue
        drop = float(np.median(below) - np.percentile(above, 95))
        if drop >= 30 and (best is None or drop > best[1]):
            best = (float(fc), drop)
    if best:
        out["hf_cutoff_hz"] = int(best[0])
    return out


def decimated_mono(mono, sr, seconds=120):
    """Mono copy at ~11 kHz (first `seconds`) used for tempo and alignment checks."""
    q = max(1, sr // 11025)
    seg = mono[: int(sr * seconds)].astype(np.float64)
    if q > 1 and seg.size > 64 * q:
        seg = signal.decimate(seg, q, ftype="fir", zero_phase=True)
    return seg.astype(np.float32), sr / q


def analyze_wav(path):
    """Return (record for the manifest, cache of signals used for cross-file checks)."""
    info = sf.info(str(path))
    data, sr = sf.read(str(path), dtype="float32", always_2d=True)
    n, channels = data.shape
    total = data.size
    peak = float(np.abs(data).max()) if total else 0.0
    rms = math.sqrt(float(np.square(data, dtype=np.float64).sum()) / total) if total else 0.0
    near_clipped = int(np.count_nonzero(np.abs(data) >= 0.9999))
    dc = data.mean(axis=0, dtype=np.float64) if n else np.zeros(channels)
    lufs = integrated_loudness(data, sr)
    tp = true_peak(data, sr)

    loud = np.flatnonzero(np.abs(data).max(axis=1) > 10 ** (-60 / 20)) if n else np.array([])
    lead = loud[0] / sr if loud.size else n / sr
    tail = (n - 1 - loud[-1]) / sr if loud.size else 0.0

    corr = side_db = None
    if channels >= 2 and n:
        left, right = data[:, 0].astype(np.float64), data[:, 1].astype(np.float64)
        denom = math.sqrt(float(np.dot(left, left)) * float(np.dot(right, right)))
        corr = float(np.dot(left, right)) / denom if denom > 0 else None
        mid_e = float(np.square(left + right).sum())
        side_e = float(np.square(left - right).sum())
        side_db = 10 * math.log10(side_e / mid_e) if side_e > 0 and mid_e > 0 else None
        del left, right

    mono = data.mean(axis=1) if channels > 1 else data[:, 0]
    record = {
        "file": path.name, "path": str(path.resolve()), "category": classify(path.name),
        "samplerate": sr, "channels": channels, "frames": n,
        "duration_seconds": round(info.duration, 4), "subtype": info.subtype,
        "peak_dbfs": rnd(db(peak)), "true_peak_dbtp": rnd(db(tp)), "rms_dbfs": rnd(db(rms)),
        "integrated_lufs": rnd(lufs, 1),
        "plr_db": rnd(db(tp) - lufs, 1) if lufs is not None and tp > 0 else None,
        "dc_offset": round(float(np.max(np.abs(dc))), 8),
        "near_clipped_samples": near_clipped,
        "near_clipped_percent": round(100 * near_clipped / total, 6) if total else 0.0,
        "clip_runs": clip_runs(data),
        "leading_silence_s": round(lead, 3), "trailing_silence_s": round(tail, 3),
        "stereo_correlation": rnd(corr, 3), "side_to_mid_db": rnd(side_db, 1),
    }
    record.update(spectrum_stats(mono, sr))
    ds, ds_sr = decimated_mono(mono, sr)
    return record, {"mono": ds, "sr": ds_sr}




def stem_features(x, sr):
    """Onset envelope, chroma and sustain measure from the ~11 kHz mono copy of a stem."""
    nfft, hop = 2048, 256
    if x.size < nfft * 4:
        return None
    f, _, z = signal.stft(x, sr, nperseg=nfft, noverlap=nfft - hop, boundary=None, padded=False)
    mag = np.abs(z).astype(np.float32)
    del z
    flux = np.maximum(0, np.diff(np.log1p(100 * mag), axis=1)).sum(axis=0)
    sel = (f >= 60) & (f <= 2000)
    pcs = np.round(12 * np.log2(f[sel] / 440) + 69).astype(int) % 12
    chroma = np.bincount(pcs, weights=(mag[sel].astype(np.float64) ** 2).sum(axis=1), minlength=12)
    level = np.sqrt((mag.astype(np.float64) ** 2).sum(axis=0))
    decay = note_decay_db(level, flux, sr / hop)
    total = chroma.sum()
    tuning = estimate_tuning(f, mag)
    # flux[k] compares frames k and k+1; frame k+1 is centred at ((k+1)*hop + nfft/2) samples.
    return {"flux": flux, "fps": sr / hop, "t0": (hop + nfft / 2) / sr,
            "chroma": chroma / total if total > 0 else chroma, "decay_db": decay,
            "tuning_cents": tuning[0], "tuning_strength": tuning[1]}


def note_decay_db(level, flux, fps):
    """Median level drop in the 250 ms after strong note attacks: large for plucked or
    percussive sounds, small for sustained ones."""
    if level.max() <= 0:
        return None
    lvl = 20 * np.log10(level + level.max() * 1e-5)
    f = flux[: lvl.size - 1]
    thr = np.percentile(f, 90)
    span, gap = max(3, int(0.25 * fps)), max(2, int(0.08 * fps))
    drops, last = [], -gap
    for k in np.flatnonzero(f > thr):
        if k - last < gap or k + span >= lvl.size or lvl[k + 1] < lvl.max() - 40:
            continue
        last = k
        attack = lvl[k + 1:k + 4].max()
        drops.append(attack - lvl[k + 4:k + span].min())
    return round(float(np.median(drops)), 1) if len(drops) >= 10 else None


def estimate_tuning(f, mag):
    """How far the stem's pitches sit from the A=440 grid, in cents (-50..50), from interpolated
    spectral peaks. Returns (cents, strength 0-1); strength is low for noisy or unpitched audio."""
    lo, hi = np.searchsorted(f, 150), np.searchsorted(f, 2500)
    frames = mag[:, ::4]
    if frames.shape[1] == 0 or hi - lo < 3:
        return None, None
    m = np.log(frames[lo - 1:hi + 1].astype(np.float64) + 1e-9)
    c, left, right = m[1:-1], m[:-2], m[2:]
    peak = (c > left) & (c > right) & (c > c.max(axis=0, keepdims=True) - 4)
    rows, cols = np.nonzero(peak)
    if rows.size < 50:
        return None, None
    a, b, g = left[rows, cols], c[rows, cols], right[rows, cols]
    shift = 0.5 * (a - g) / np.where(a - 2 * b + g == 0, -1e-9, a - 2 * b + g)
    freq = (lo + rows + np.clip(shift, -0.5, 0.5)) * (f[1] - f[0])
    dev = (1200 * np.log2(freq / 440.0)) % 100
    weight = np.exp(b - b.max())
    angle = dev / 100 * 2 * np.pi
    vec = (weight * np.exp(1j * angle)).sum() / weight.sum()
    cents = np.angle(vec) / (2 * np.pi) * 100
    if cents >= 50:
        cents -= 100
    return round(float(cents), 1), round(float(abs(vec)), 3)


def estimate_tempo(flux, fps):
    """Rough BPM from onset autocorrelation. Octave errors (half/double) are possible."""
    flux = flux.astype(np.float64)
    w = max(1, int(fps))
    flux = np.maximum(0, flux - np.convolve(flux, np.ones(w) / w, mode="same"))
    flux -= flux.mean()
    n = flux.size
    if n < 8 * fps or not np.any(flux):
        return None
    ac = np.fft.irfft(np.abs(np.fft.rfft(flux, 2 * n)) ** 2)[:n]
    bpms = np.arange(60.0, 200.01, 0.1)
    lags = 60 * fps / bpms
    idx = np.arange(n)
    score = np.interp(lags, idx, ac) + 0.5 * np.interp(2 * lags, idx, ac)
    score *= np.exp(-0.5 * (np.log2(bpms / 120) / 0.9) ** 2)
    return round(float(bpms[int(np.argmax(score))]), 1)


def offset_vs(ref, x, sr, max_ms=500, seconds=60):
    """Offset of x relative to ref in ms (positive = x is late) and normalized correlation."""
    n = min(ref.size, x.size, int(sr * seconds))
    if n < sr:
        return None, None
    a = ref[:n].astype(np.float64) - ref[:n].mean()
    b = x[:n].astype(np.float64) - x[:n].mean()
    energy = math.sqrt(float(np.dot(a, a)) * float(np.dot(b, b)))
    if energy <= 0:
        return None, None
    c = signal.correlate(a, b, mode="full", method="fft")
    lags = np.arange(-n + 1, n)
    keep = np.abs(lags) <= int(sr * max_ms / 1000)
    c, lags = c[keep], lags[keep]
    i = int(np.argmax(c))
    return round(-lags[i] * 1000 / sr, 2), round(float(c[i]) / energy, 3)


# ---------------------------------------------------------------- MIDI reading

def _vlq(buf, i):
    value = 0
    while True:
        b = buf[i]
        i += 1
        value = (value << 7) | (b & 0x7F)
        if not b & 0x80:
            return value, i


def read_smf(path):
    """Minimal Standard MIDI File reader. Returns tempo map, meta data and per-track notes
    as (start_tick, end_tick, channel, pitch, velocity)."""
    data = path.read_bytes()
    if data[:4] != b"MThd":
        raise ValueError("not a Standard MIDI File")
    hlen = int.from_bytes(data[4:8], "big")
    fmt_, ntracks, ppq = struct.unpack(">HHH", data[8:14])
    if ppq & 0x8000:
        raise ValueError("SMPTE time division is not supported")
    smf = {"format": fmt_, "ppq": ppq, "tempos": [], "timesig": None, "keysig": None, "tracks": []}
    pos = 8 + hlen
    while pos + 8 <= len(data):
        cid, clen = data[pos:pos + 4], int.from_bytes(data[pos + 4:pos + 8], "big")
        body = data[pos + 8:pos + 8 + clen]
        pos += 8 + clen
        if cid != b"MTrk":
            continue
        track = {"name": None, "programs": {}, "notes": []}
        i = tick = 0
        status = None
        active = {}
        while i < len(body):
            delta, i = _vlq(body, i)
            tick += delta
            if i >= len(body):
                break
            if body[i] & 0x80:
                status = body[i]
                i += 1
            elif status is None:
                raise ValueError("corrupt track data (running status without status byte)")
            if status == 0xFF:
                mtype = body[i]
                length, i = _vlq(body, i + 1)
                payload = body[i:i + length]
                i += length
                status = None
                if mtype == 0x51 and length == 3:
                    smf["tempos"].append((tick, int.from_bytes(payload, "big")))
                elif mtype == 0x58 and length >= 2 and smf["timesig"] is None:
                    smf["timesig"] = (payload[0], 2 ** payload[1])
                elif mtype == 0x59 and length == 2 and smf["keysig"] is None:
                    smf["keysig"] = (int.from_bytes(payload[:1], "big", signed=True), payload[1])
                elif mtype == 0x03 and payload and track["name"] is None:
                    track["name"] = payload.decode("latin-1").strip()
                elif mtype == 0x2F:
                    break
            elif status in (0xF0, 0xF7):
                length, i = _vlq(body, i)
                i += length
                status = None
            else:
                kind, chan = status & 0xF0, status & 0x0F
                size = 1 if kind in (0xC0, 0xD0) else 2
                d = body[i:i + size]
                i += size
                if kind == 0xC0 and d:
                    track["programs"].setdefault(chan, d[0])
                elif kind == 0x90 and len(d) == 2 and d[1] > 0:
                    active.setdefault((chan, d[0]), []).append((tick, d[1]))
                elif kind in (0x80, 0x90) and len(d) == 2 and active.get((chan, d[0])):
                    start, vel = active[(chan, d[0])].pop(0)
                    track["notes"].append((start, tick, chan, d[0], vel))
        for (chan, pitch), starts in active.items():
            track["notes"].extend((s, tick, chan, pitch, v) for s, v in starts)
        smf["tracks"].append(track)
    return smf


class TempoMap:
    """Converts MIDI ticks to seconds using the file's tempo map."""

    def __init__(self, tempos, ppq):
        points = {}
        for tick, us in sorted(tempos):
            points[tick] = us
        if 0 not in points:
            points[0] = points[min(points)] if points else 500000
        self.ticks = np.array(sorted(points), dtype=np.float64)
        self.us = np.array([points[t] for t in sorted(points)], dtype=np.float64)
        self.ppq = ppq
        spans = np.diff(self.ticks) * self.us[:-1] / ppq / 1e6
        self.secs = np.concatenate(([0.0], np.cumsum(spans)))

    def seconds(self, ticks):
        t = np.asarray(ticks, dtype=np.float64)
        i = np.clip(np.searchsorted(self.ticks, t, side="right") - 1, 0, None)
        return self.secs[i] + (t - self.ticks[i]) * self.us[i] / self.ppq / 1e6


def key_name(keysig):
    """Name of a MIDI key signature (sharps/flats count, minor flag)."""
    sf_, minor = keysig
    if not -7 <= sf_ <= 7:
        return None
    majors = ["Cb", "Gb", "Db", "Ab", "Eb", "Bb", "F", "C", "G", "D", "A", "E", "B", "F#", "C#"]
    minors = ["Ab", "Eb", "Bb", "F", "C", "G", "D", "A", "E", "B", "F#", "C#", "G#", "D#", "A#"]
    return f"{(minors if minor else majors)[sf_ + 7]} {'minor' if minor else 'major'}"


def pitch_name(pc, flats):
    return (FLAT_NAMES if flats else NOTE_NAMES)[pc % 12]


def note_name(n, flats=False):
    return f"{pitch_name(n, flats)}{n // 12 - 1}"


def analyze_midi(path):
    """Read a MIDI file, split it into instrument parts and summarize tempo, key and notes.
    Returns (record for the manifest, parts with note arrays for later steps)."""
    smf = read_smf(path)
    ppq = smf["ppq"]
    tmap = TempoMap(smf["tempos"], ppq)
    channel_programs = {}
    for tr in smf["tracks"]:
        for ch, prog in tr["programs"].items():
            channel_programs.setdefault(ch, prog)

    groups = {}
    for tr in smf["tracks"]:
        for start, end, ch, pitch, vel in tr["notes"]:
            key = -1 if ch == 9 else tr["programs"].get(ch, channel_programs.get(ch))
            groups.setdefault(key, []).append((start, end, pitch, vel))

    all_ticks = [n[1] for g in groups.values() for n in g]
    last_tick = max(all_ticks) if all_ticks else 0
    if last_tick > 0:
        bpm = round(60 * (last_tick / ppq) / float(tmap.seconds(last_tick)), 3)
    else:
        bpm = round(60e6 / tmap.us[0], 3)
    onsets = np.array(sorted({n[0] for g in groups.values() for n in g}), dtype=np.float64)
    drift = float(np.max(np.abs(tmap.seconds(onsets) - onsets / ppq * 60 / bpm))) * 1000 if onsets.size else 0.0
    bpms = 60e6 / tmap.us
    ts = smf["timesig"] or (4, 4)
    flats = bool(smf["keysig"] and smf["keysig"][0] < 0)

    parts = []
    for key, notes in groups.items():
        arr = np.array(notes, dtype=np.float64)
        start_s, end_s = tmap.seconds(arr[:, 0]), tmap.seconds(arr[:, 1])
        order = np.argsort(start_s, kind="stable")
        is_drums = key == -1
        known = key is not None and not is_drums
        # Without a program change the instrument is unknown; the stem decides the role later.
        parts.append({
            "name": "Drums" if is_drums else GM_NAMES[key] if known else "Notes",
            "program": key if known else None,
            "role": "drums" if is_drums else gm_role(key) if known else None, "is_drums": is_drums,
            "ticks": arr[order, 0], "start": start_s[order], "end": end_s[order],
            "pitch": arr[order, 2].astype(int), "velocity": arr[order, 3].astype(int),
        })
    parts.sort(key=lambda p: (-p["pitch"].size, p["name"]))
    total_notes = sum(p["pitch"].size for p in parts)
    for p in parts:
        p["stats"] = note_stats(p, ppq, bpm, flats)
        p["stats"]["share_percent"] = round(100 * p["pitch"].size / total_notes, 1) if total_notes else 0

    hist = np.zeros(12)
    for p in parts:
        if not p["is_drums"]:
            np.add.at(hist, p["pitch"] % 12, np.maximum(p["end"] - p["start"], 0.01))
    est, est_conf = estimate_key(hist, flats)
    record = {
        "format": smf["format"], "ppq": ppq, "midi_tracks": len(smf["tracks"]),
        "tempo_from_file": bool(smf["tempos"]), "bpm": bpm,
        "tempo_events": len(smf["tempos"]),
        "tempo_min": round(float(bpms.min()), 3), "tempo_max": round(float(bpms.max()), 3),
        "grid_drift_ms": round(drift, 1),
        "time_signature": f"{ts[0]}/{ts[1]}" if smf["timesig"] else None,
        "key_signature": key_name(smf["keysig"]) if smf["keysig"] else None,
        "keysig_raw": list(smf["keysig"]) if smf["keysig"] else None,
        "key_estimate": est, "key_confidence": est_conf,
        "note_count": total_notes, "is_drums": bool(parts) and all(p["is_drums"] for p in parts),
        "duration_seconds": round(float(max(p["end"].max() for p in parts)), 3) if parts else 0.0,
        "median_pitch": int(np.median(np.concatenate([p["pitch"] for p in parts if not p["is_drums"]])))
        if any(not p["is_drums"] for p in parts) else None,
        "pitch_class_seconds": [round(float(v), 3) for v in hist],
        "parts": [{"name": p["name"], "program": p["program"], "role": p["role"], **p["stats"]} for p in parts],
    }
    return record, parts


def note_stats(part, ppq, bpm, flats):
    pitch, vel = part["pitch"], part["velocity"]
    n = pitch.size
    stats = {"notes": int(n)}
    if not n:
        return stats
    # Polyphony: sweep over note starts (+1) and ends (-1).
    events = np.concatenate([np.stack([part["start"], np.ones(n)], 1), np.stack([part["end"], -np.ones(n)], 1)])
    events = events[np.lexsort((events[:, 1], events[:, 0]))]
    grid = ppq / 4  # sixteenth note
    off = np.mod(part["ticks"], grid)
    dev_ms = np.minimum(off, grid - off) / ppq * 60 / bpm * 1000
    stats.update({
        "lowest_note": None if part["is_drums"] else note_name(int(pitch.min()), flats),
        "lowest_pitch": None if part["is_drums"] else int(pitch.min()),
        "highest_note": None if part["is_drums"] else note_name(int(pitch.max()), flats),
        "velocity_mean": round(float(vel.mean()), 1), "velocity_std": round(float(vel.std()), 1),
        "velocity_min": int(vel.min()), "velocity_max": int(vel.max()),
        "max_polyphony": int(np.cumsum(events[:, 1]).max()),
        "mean_length_s": round(float(np.mean(part["end"] - part["start"])), 3),
        "on_grid_percent": round(100 * float(np.mean(dev_ms <= 10)), 1),
        "notes_per_second": round(n / max(float(part["end"].max() - part["start"].min()), 1.0), 2),
    })
    if part["is_drums"]:
        stats["drum_hits"] = {GM_DRUMS.get(int(k), f"Note {k}"): int(c)
                              for k, c in sorted(Counter(pitch.tolist()).items(), key=lambda kv: -kv[1])[:8]}
    return stats


MAJOR_PROFILE = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MINOR_PROFILE = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


def estimate_key(hist, flats=False):
    """Krumhansl-Schmuckler key estimate from a duration-weighted pitch-class histogram."""
    hist = np.asarray(hist, dtype=float)
    if hist.sum() <= 0 or np.count_nonzero(hist) < 3:
        return None, None
    best = (-2.0, None)
    for tonic in range(12):
        for profile, mode in ((MAJOR_PROFILE, "major"), (MINOR_PROFILE, "minor")):
            r = float(np.corrcoef(hist, np.roll(profile, tonic))[0, 1])
            if r > best[0]:
                best = (r, f"{pitch_name(tonic, flats)} {mode}")
    return best[1], round(best[0], 2)


# ---------------------------------------------------------------- chords

CHORD_TYPES = [("", (0, 4, 7)), ("m", (0, 3, 7)), ("7", (0, 4, 7, 10)), ("maj7", (0, 4, 7, 11)),
               ("m7", (0, 3, 7, 10)), ("dim", (0, 3, 6)), ("sus4", (0, 5, 7)), ("sus2", (0, 2, 7)),
               ("5", (0, 7))]


def name_chord(weights, bass_pc, flats):
    total = weights.sum()
    if total <= 0:
        return None
    best = (-9.0, None)
    for root in range(12):
        for suffix, intervals in CHORD_TYPES:
            tones = [(root + i) % 12 for i in intervals]
            third = next((i for i in intervals if i in (3, 4)), None)
            if third is not None and weights[(root + third) % 12] < 0.03 * total:
                continue  # no third present: call it a power chord or sus, not major/minor
            inside = weights[tones].sum()
            missing = sum(1 for t in tones if weights[t] < 0.03 * total)
            score = (inside - 0.6 * (total - inside)) / total - 0.04 * abs(len(tones) - 3) - 0.12 * missing
            if bass_pc == root:
                score += 0.15
            if weights[root] <= 0:
                score -= 0.3
            if score > best[0]:
                best = (score, f"{pitch_name(root, flats)}{suffix}")
    if bass_pc is not None and best[1] and not best[1].startswith(pitch_name(bass_pc, flats)):
        root_len = 2 if len(best[1]) > 1 and best[1][1] in "#b" else 1
        tones = set()
        for suffix, intervals in CHORD_TYPES:
            if best[1][root_len:] == suffix:
                root = (FLAT_NAMES if flats else NOTE_NAMES).index(best[1][:root_len])
                tones = {(root + i) % 12 for i in intervals}
        if bass_pc in tones:
            return f"{best[1]}/{pitch_name(bass_pc, flats)}"
    return best[1]


def analyze_chords(parts, bpm, ts_num, ts_den, flats, song_end):
    """Name the chord in each half bar (each bar if the meter is odd) from all pitched parts."""
    pitched = [p for p in parts if not p["is_drums"] and p["pitch"].size]
    if not pitched or not bpm:
        return []
    start = np.concatenate([p["start"] for p in pitched])
    end = np.concatenate([p["end"] for p in pitched])
    pitch = np.concatenate([p["pitch"] for p in pitched])
    beat = 60 / bpm * 4 / ts_den
    bar = beat * ts_num
    per_bar = 2 if ts_num % 2 == 0 else 1
    seg = bar / per_bar
    chords = []
    nseg = int(math.ceil(max(song_end, float(end.max())) / seg))
    for s in range(nseg):
        a, b = s * seg, (s + 1) * seg
        overlap = np.clip(np.minimum(end, b) - np.maximum(start, a), 0, None)
        on = overlap > seg * 0.1
        if not on.any():
            name = None
        else:
            weights = np.zeros(12)
            np.add.at(weights, pitch[on] % 12, overlap[on])
            bass_pc = int(pitch[on].min()) % 12
            name = name_chord(weights, bass_pc, flats)
        chords.append({"bar": s // per_bar + 1, "half": s % per_bar + 1, "time": round(a, 4), "chord": name})
    return chords


def chord_changes(chords):
    """Collapse repeated chords: one marker per change."""
    out, last = [], object()
    for c in chords:
        if c["chord"] != last:
            if c["chord"]:
                out.append({"time": c["time"], "name": c["chord"], "bar": c["bar"]})
            last = c["chord"]
    return out


# ---------------------------------------------------------------- clean MIDI export

def write_part_midi(path, part, bpm, ts, keysig, title, ppq=960):
    """Write one instrument part as a format-0 MIDI file at a single steady tempo.
    Note times come from the original tempo map, so they still line up with the audio."""
    chan = 9 if part["is_drums"] else 0

    def vlq(v):
        out = [v & 0x7F]
        v >>= 7
        while v:
            out.insert(0, (v & 0x7F) | 0x80)
            v >>= 7
        return bytes(out)

    to_tick = lambda s: int(round(s * bpm / 60 * ppq))
    events = []
    for st, en, p, v in zip(part["start"], part["end"], part["pitch"], part["velocity"]):
        a = to_tick(st)
        b = max(a + 1, to_tick(en))
        events.append((a, 1, bytes([0x90 | chan, int(p), max(1, int(v))])))
        events.append((b, 0, bytes([0x80 | chan, int(p), 0])))
    events.sort(key=lambda e: (e[0], e[1]))
    head = bytearray()
    name = title.encode("latin-1", "replace")
    head += vlq(0) + b"\xff\x03" + vlq(len(name)) + name
    head += vlq(0) + b"\xff\x51\x03" + int(round(60e6 / bpm)).to_bytes(3, "big")
    head += vlq(0) + b"\xff\x58\x04" + bytes([ts[0], int(math.log2(ts[1])), 24, 8])
    if keysig:
        head += vlq(0) + b"\xff\x59\x02" + struct.pack(">bB", keysig[0], keysig[1])
    if part["program"] is not None:
        head += vlq(0) + bytes([0xC0 | chan, part["program"]])
    last = 0
    for tick, _, data in events:
        head += vlq(tick - last) + data
        last = tick
    head += vlq(0) + b"\xff\x2f\x00"
    path.write_bytes(b"MThd" + struct.pack(">IHHH", 6, 0, 1, ppq) + b"MTrk" + struct.pack(">I", len(head)) + head)


# ---------------------------------------------------------------- matching

def common_tokens(names):
    """Words shared by every file name (usually the song title), ignored when matching."""
    sets = [set(tokens(n)) for n in names]
    return set.intersection(*sets) if len(sets) > 1 else set()


def label(name):
    """Short label for a file: the text in Suno's trailing parentheses, e.g. 'Backing Vocals'."""
    stem = Path(name).stem
    m = re.search(r"\(([^()]*)\)\s*$", stem)
    return m.group(1).strip() if m else stem


def _smooth(x, sigma):
    k = np.arange(-3 * sigma, 3 * sigma + 1)
    g = np.exp(-0.5 * (k / sigma) ** 2)
    return np.convolve(x, g / g.sum(), mode="same")


def content_similarity(parts, feat, is_drums):
    """How well a MIDI file fits a stem's audio: onset timing correlation and pitch-class similarity."""
    if not feat or not parts:
        return None, None
    fps, flux = feat["fps"], feat["flux"]
    n = flux.size
    train = np.zeros(n)
    for p in parts:
        idx = np.round((p["start"] - feat["t0"]) * fps).astype(int)
        ok = (idx >= 0) & (idx < n)
        np.add.at(train, idx[ok], p["velocity"][ok] / 127)
    a, b = _smooth(train, 2), _smooth(flux.astype(np.float64), 2)
    onset_r = None
    if a.std() > 0 and b.std() > 0:
        # Allow a few frames of slack (about +-30 ms) for transcription timing.
        onset_r = round(max(float(np.corrcoef(np.roll(a, k), b)[0, 1]) for k in range(-3, 4)), 3)
    pitch_sim = None
    if not is_drums:
        hist = np.zeros(12)
        limit = n / fps
        for p in parts:
            if not p["is_drums"]:
                sel = p["start"] < limit
                np.add.at(hist, p["pitch"][sel] % 12, np.maximum(p["end"][sel] - p["start"][sel], 0.01))
        if hist.sum() > 0 and feat["chroma"].sum() > 0:
            pitch_sim = round(float(np.dot(hist, feat["chroma"]) /
                                    (np.linalg.norm(hist) * np.linalg.norm(feat["chroma"]))), 3)
    return onset_r, pitch_sim


def match_midi(midi, parts, audio, features, shared):
    """Score each WAV stem as the source of a MIDI file (names, category, register and the
    audio content itself). Best first, with a confidence that accounts for the runner-up."""
    mtoks = set(tokens(midi["file"])) - shared
    results = []
    for a in audio:
        if a["category"] == "mix":
            continue
        score, reasons = 0, []
        wtoks = set(tokens(a["file"])) - shared
        if mtoks and mtoks == wtoks:
            score += 40
            reasons.append("same name")
        elif mtoks and wtoks and mtoks & wtoks:
            score += int(30 * len(mtoks & wtoks) / len(mtoks | wtoks))
            reasons.append("similar name")
        if midi["category"] != "other" and a["category"] != "other":
            if midi["category"] == a["category"]:
                score += 20
                reasons.append(f"both {a['category']}")
            else:
                score -= 20
        if midi.get("is_drums") and a["category"] == "drums":
            score += 15
            reasons.append("drum channel")
        median = midi.get("median_pitch")
        if median is not None and a["category"] == "bass" and median < 48:
            score += 10
            reasons.append("low register")
        onset_r, pitch_sim = content_similarity(parts, features.get(a["file"]), midi.get("is_drums"))
        if onset_r is not None:
            pts = int(round(min(max(onset_r, 0), 0.6) / 0.6 * 40))
            score += pts
            if pts >= 10:
                reasons.append(f"note timing fits the audio (r={onset_r})")
        if pitch_sim is not None:
            pts = int(round(min(max(pitch_sim - 0.5, 0), 0.4) / 0.4 * 20))
            score += pts
            if pts >= 8:
                reasons.append(f"pitches fit the audio ({pitch_sim})")
        results.append({"file": a["file"], "score": score, "onset_correlation": onset_r,
                        "pitch_similarity": pitch_sim, "reasons": reasons})
    results.sort(key=lambda r: (-r["score"], r["file"]))
    for i, r in enumerate(results):
        margin = r["score"] - (results[1]["score"] if i == 0 and len(results) > 1 else 0) if i == 0 else 0
        if i == 0 and r["score"] >= 70 and margin >= 15:
            r["confidence"] = "high"
        elif i == 0 and r["score"] >= 45 and margin >= 8:
            r["confidence"] = "medium"
        else:
            r["confidence"] = "low"
    return [r for r in results[:3] if r["score"] > 0]


# ---------------------------------------------------------------- guidance

def recommendations(a, mix_present):
    """Problems in the audio itself that are worth fixing before or during the rebuild."""
    cat, recs = a["category"], []
    if a["clip_runs"]:
        recs.append(f"{a['clip_runs']} hard-clipped run(s) found. Repair with a declipper before other processing; "
                    "clipping makes cymbals and vocals sound harsh.")
    if a["true_peak_dbtp"] is not None and a["true_peak_dbtp"] > -0.1 and cat != "mix":
        recs.append("True peak is at or above 0 dBTP. Lower the item gain (about -6 dB) to leave headroom.")
    if a["dc_offset"] > 0.002:
        recs.append(f"DC offset ({a['dc_offset']}). A high-pass filter (ReaEQ, 20-30 Hz) removes it.")
    if a["integrated_lufs"] is None or a["integrated_lufs"] < -50:
        recs.append("Almost silent. This stem may be empty or only contain bleed; consider leaving it out.")
        return recs
    if cat == "mix":
        lufs, plr = a["integrated_lufs"], a["plr_db"]
        if lufs > -10 or (plr is not None and plr < 8):
            recs.append(f"Heavily limited ({lufs} LUFS, PLR {plr} dB). Flat, squashed dynamics are a big part of the "
                        "generated sound. Rebuild from the stems instead of processing this mix.")
        if a["hf_cutoff_hz"]:
            recs.append(f"High frequencies stop abruptly near {a['hf_cutoff_hz'] / 1000:.1f} kHz, a sign of lossy "
                        "encoding. Boosting the top end will mostly raise artifacts.")
    else:
        if a["hf_cutoff_hz"] and cat not in ("bass", "fx"):
            recs.append(f"Hard high-frequency cutoff near {a['hf_cutoff_hz'] / 1000:.1f} kHz. Don't boost above it; "
                        "if this part needs brightness, rebuild it from MIDI or samples.")
        sub = a.get("band_sub_db")
        if cat not in ("bass", "drums", "fx") and sub is not None and sub > -20:
            recs.append(f"Noticeable energy below 60 Hz ({sub} dB of total). A high-pass around 80-120 Hz will "
                        "clean up mud and make room for kick and bass.")
        corr, side = a["stereo_correlation"], a["side_to_mid_db"]
        if cat == "bass" and side is not None and side > -15:
            recs.append("Bass has a lot of stereo content. Keep the low end mono (below ~150 Hz).")
        elif corr is not None and corr < 0.2:
            recs.append(f"Low stereo correlation ({corr}). Phasey, swirly width is a common artifact in generated "
                        "stems. Check in mono and narrow it if it collapses.")
    if mix_present and a.get("offset_vs_mix_ms") is not None and abs(a["offset_vs_mix_ms"]) >= 1 \
            and (a.get("offset_correlation") or 0) >= 0.1:
        recs.append(f"Appears {a['offset_vs_mix_ms']} ms out of time with the full mix. Nudge the item to line up.")
    return recs


ARTICULATION_SUGGESTIONS = {
    "bass": ("Electric bass (finger or pick) or upright bass", "Synth bass, or fretless with long notes"),
    "guitar": ("Clean electric or steel-string acoustic guitar", "Overdriven or distorted electric guitar"),
    "keys": ("Acoustic or electric piano", "Organ, pad or sustained synth"),
    "strings": ("Pizzicato strings or harp", "String ensemble with legato/sustain patches"),
    "brass": ("Short brass stabs", "Brass section with sustains and swells"),
    "woodwinds": ("Staccato woodwinds", "Solo or ensemble woodwinds with legato"),
    "drums": ("Drum sampler kit; layer kick and snare samples", "Drum sampler kit; layer kick and snare samples"),
    "vocals": ("No instrument. Keep or re-record the vocal; the MIDI is a melody guide",) * 2,
    "fx": ("Keep the audio, or recreate with impacts/risers from a sample library",) * 2,
    "other": ("Pick an instrument by ear; the MIDI shows the notes",) * 2,
}


# General MIDI programs whose notes decay on their own (piano, mallets, guitar, bass, harp, pizzicato...).
PLUCKED_PROGRAMS = set(range(0, 16)) | set(range(24, 40)) | {45, 46, 47} | set(range(104, 109)) | {112, 114, 115}

CATEGORY_ROLES = {"drums": "drums", "bass": "bass", "guitar": "guitar", "keys": "piano", "strings": "strings",
                  "brass": "brass", "woodwinds": "reed", "vocals": "synth_lead", "fx": "synth_fx"}


def instrument_advice(a, midi_item):
    """Suggest instruments for rebuilding a stem from what the MIDI and the audio show."""
    out = {}
    if a["category"] == "mix":
        return out
    # Prefer the instruments in the MIDI transcription; reverb and overlapping notes in
    # generated stems hide note decay, so the audio measure is only a fallback.
    artic = None
    parts = [p for p in (midi_item or {}).get("parts", []) if p["role"] and p["role"] != "drums"]
    if parts:
        total = sum(p["notes"] for p in parts)
        plucked = sum(p["notes"] for p in parts if p["program"] in PLUCKED_PROGRAMS) / total
        artic = "plucked/percussive" if plucked >= 0.65 else "sustained" if plucked <= 0.35 else "mixed"
    elif a.get("note_decay_db") is not None:
        decay = a["note_decay_db"]
        artic = "plucked/percussive" if decay > 9 else "sustained" if decay < 4 else "mixed"
    if a["category"] == "drums":
        artic = "plucked/percussive"
    out["articulation"] = artic
    bands = [a.get(f"band_{b}_db") for b in ("high_mid", "high", "air")]
    if None in bands:
        out["tone"] = None
    else:
        top = 10 * math.log10(sum(10 ** (b / 10) for b in bands))  # energy share above 2 kHz
        out["tone"] = "bright" if top > -15 else "dark" if top < -30 else "balanced"
    plucked, sustained = ARTICULATION_SUGGESTIONS.get(a["category"], ARTICULATION_SUGGESTIONS["other"])
    if artic == "plucked/percussive":
        out["suggestion"] = plucked
    elif artic == "sustained":
        out["suggestion"] = sustained
    else:
        out["suggestion"] = plucked if plucked == sustained else f"{plucked}; or {sustained[0].lower()}{sustained[1:]}"
    if midi_item and midi_item.get("parts"):
        main = [p for p in midi_item["parts"] if p["share_percent"] >= 10 and p["role"] is not None]
        out["transcribed_as"] = ", ".join(f"{p['name']} {p['share_percent']:g}%" for p in main)
    return out


# ---------------------------------------------------------------- automatic adjustments

MIX_TARGET_LUFS = -20.0       # stems are lowered so the summed mix lands about here: headroom for effects
RENDER_LUFS, RENDER_TRUE_PEAK = -14.0, -1.0
HIGHPASS_DEFAULTS = {"vocals": 90, "guitar": 80, "keys": 60, "strings": 60, "brass": 80, "woodwinds": 100,
                     "other": 60}
MASTER_CHAIN = {"comp_threshold_db": -18.0, "comp_ratio": 2.0, "comp_attack_ms": 30.0, "comp_release_ms": 150.0,
                "limit_ceiling_db": -1.0}


def gain_staging(audio):
    """One gain for every stem (keeps the balance) so the summed mix is near MIX_TARGET_LUFS."""
    stems = [a for a in audio if a["category"] != "mix" and a["integrated_lufs"] is not None]
    if not stems:
        return None
    estimate = 10 * math.log10(sum(10 ** (a["integrated_lufs"] / 10) for a in stems))
    gain = round(min(6.0, max(-24.0, MIX_TARGET_LUFS - estimate)), 1)
    return {"gain_db": gain, "estimated_mix_lufs": round(estimate, 1),
            "target_lufs": MIX_TARGET_LUFS}


def cleanup_plan(a, midi_item):
    """Settings for the cleanup effect on one stem, from the analysis; None if nothing to do."""
    cat = a["category"]
    if cat == "mix" or a["integrated_lufs"] is None or a["integrated_lufs"] < -50:
        return None
    plan = {"highpass_hz": 0, "mono_below_hz": 0, "width_percent": 100}
    reasons = []
    if cat in HIGHPASS_DEFAULTS:
        hp = HIGHPASS_DEFAULTS[cat]
        lows = [p["lowest_pitch"] for p in (midi_item or {}).get("parts", [])
                if p.get("lowest_pitch") is not None and p["notes"] >= 8 and p.get("share_percent", 0) >= 25]
        if lows:
            # Stay below the lowest note the part plays (75% of its fundamental).
            hp = min(hp, int(0.75 * 440 * 2 ** ((min(lows) - 69) / 12)))
        if hp >= 30:
            plan["highpass_hz"] = hp
            reasons.append(f"high-pass at {hp} Hz to clear low-end mud")
    if a["dc_offset"] > 0.002 and plan["highpass_hz"] == 0:
        plan["highpass_hz"] = 20
        reasons.append("high-pass at 20 Hz to remove DC offset")
    if cat == "bass" and a["channels"] >= 2:
        plan["mono_below_hz"] = 120
        reasons.append("mono below 120 Hz for a solid low end")
    corr = a.get("stereo_correlation")
    if cat not in ("bass", "fx") and corr is not None and corr < 0.2:
        plan["width_percent"] = 70
        reasons.append(f"stereo width 70% (correlation {corr}: phasey)")
    if not reasons:
        return None
    plan["reasons"] = reasons
    return plan


CATEGORY_TIPS = {
    "vocals": "Vocals give generated songs away most. A metallic or warbly tone, smeared consonants and "
              "unnatural breaths are hard to fix with EQ. A re-sung vocal is the biggest single upgrade.",
    "drums": "Generated drums often lack transient snap and have washy cymbals. Replace or layer kick and "
             "snare with samples using the drum MIDI, and rebuild hats and cymbals for a clean top end.",
    "bass": "Usually the easiest part to rebuild. Program it from the MIDI and keep it mono in the low end.",
    "guitar": "Use the MIDI as a sketch only. Strumming, string choice, slides and muting need manual "
              "editing or a phrase-based guitar library; re-playing is better if possible.",
    "keys": "MIDI is often usable as-is. A good piano or synth instrument quickly beats the generated audio.",
    "strings": "Rebuild from MIDI with an orchestral library; shape note lengths and expression (CC1/CC11).",
}


def midi_advice(part):
    """Notes on a MIDI part that make a rebuild sound mechanical."""
    s, tips = part, []
    if s["notes"] >= 16 and s.get("velocity_std", 99) < 3:
        tips.append("velocities are almost all the same; vary them for a human feel")
    if s["notes"] >= 16 and s.get("on_grid_percent", 0) >= 98:
        tips.append("timing is perfectly on the grid; consider slight humanizing")
    if s["notes"] < 8:
        tips.append("only a few notes; probably transcription noise")
    return tips


# ---------------------------------------------------------------- instruments config

DEFAULT_INSTRUMENTS = {
    "_comment": "Instrument plugins tried in order for each role; the first one REAPER finds is used. "
                "Use names as shown in REAPER's FX browser, e.g. \"VST3i: LABS (Spitfire Audio)\".",
    "drums": ["ReaSynDr"],
    "default": ["ReaSynth"],
}


def load_instruments(path):
    config = dict(DEFAULT_INSTRUMENTS)
    if path and path.is_file():
        try:
            user = json.loads(path.read_text(encoding="utf-8"))
            config.update({k: v for k, v in user.items() if isinstance(v, list)})
        except (OSError, ValueError) as e:
            print(f"Warning: could not read {path}: {e}; using built-in instruments", file=sys.stderr)
    return config


def instrument_candidates(role, config):
    names = list(config.get(role, [])) + list(config.get("drums" if role == "drums" else "default", []))
    fallback = "ReaSynDr" if role == "drums" else "ReaSynth"
    if fallback not in names:
        names.append(fallback)
    return list(dict.fromkeys(names))


# ---------------------------------------------------------------- outputs

def lua_value(v):
    if v is None:
        return "nil"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, str):
        return '"' + v.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r") + '"'
    if isinstance(v, (list, tuple)):
        return "{ " + ", ".join(lua_value(x) for x in v) + " }"
    if isinstance(v, dict):
        return "{ " + ", ".join(f"{k} = {lua_value(x)}" for k, x in v.items()) + " }"
    raise TypeError(type(v))


LUA_TEMPLATE = r"""-- Generated by Suno-to-REAPER Reconstruction Studio __VERSION__.
-- Run in a NEW, EMPTY REAPER project: Actions > Show action list > New action > Load ReaScript...
-- Builds one folder per stem: the Suno audio plus one MIDI track per instrument part,
-- each with a virtual instrument. Source files are referenced in place and never modified.

local TITLE = "Suno Studio Importer"
local PROJECT = __PROJECT__
local TRACKS = {
__TRACKS__
}
local MARKERS = {
__MARKERS__
}
local RENDER = __RENDER__
local RETUNE = __RETUNE__
local AUTO = __AUTO__
local CLEANUP_JSFX = [==[
__JSFX__]==]

local function log(s) reaper.ShowConsoleMsg(s .. "\n") end
__RENDER_FUNCTION__
__AUTO_FUNCTIONS__

if reaper.CountTracks(0) > 0 then
  reaper.ShowMessageBox("This project already contains tracks. Create a new empty project first (File > New project).", TITLE, 0)
  return
end

local missing = 0
for _, t in ipairs(TRACKS) do
  if t.path and not reaper.file_exists(t.path) then
    missing = missing + 1
    log("Missing file: " .. t.path)
  end
end
if missing > 0 then
  local answer = reaper.ShowMessageBox(missing .. " file(s) could not be found (see the console window).\n" ..
    "Were the files moved, or is the path not visible from Windows?\n\nContinue with the files that exist?", TITLE, 4)
  if answer ~= 6 then return end
end

reaper.Undo_BeginBlock()
reaper.PreventUIRefresh(1)

if PROJECT.samplerate then
  reaper.GetSetProjectInfo(0, "PROJECT_SRATE", PROJECT.samplerate, true)
  reaper.GetSetProjectInfo(0, "PROJECT_SRATE_USE", 1, true)
end
if PROJECT.bpm then
  reaper.SetTempoTimeSigMarker(0, -1, 0, -1, -1, PROJECT.bpm, PROJECT.ts_num or 0, PROJECT.ts_den or 0, false)
  reaper.UpdateTimeline()
end

local inserted, files, no_instrument = 0, 0, {}
local cleanup_ready = AUTO and AUTO.cleanup and install_cleanup_fx()
local cleaned, cleanup_failed, gain_set = 0, 0, 0
for _, t in ipairs(TRACKS) do
  local index = reaper.CountTracks(0)
  reaper.InsertTrackAtIndex(index, true)
  local track = reaper.GetTrack(0, index)
  reaper.GetSetMediaTrackInfo_String(track, "P_NAME", t.name, true)
  reaper.SetMediaTrackInfo_Value(track, "I_CUSTOMCOLOR", reaper.ColorToNative(t.color[1], t.color[2], t.color[3]) | 0x1000000)
  reaper.SetMediaTrackInfo_Value(track, "I_FOLDERDEPTH", t.depth)
  if t.mute then reaper.SetMediaTrackInfo_Value(track, "B_MUTE", 1) end
  if t.kind == "midi" then
    -- Input: all MIDI devices, all channels; monitoring on, so you can play the instrument.
    reaper.SetMediaTrackInfo_Value(track, "I_RECINPUT", 4096 | (63 << 5))
    reaper.SetMediaTrackInfo_Value(track, "I_RECMON", 1)
  end
  if t.fx then
    local loaded = false
    for _, name in ipairs(t.fx) do
      if reaper.TrackFX_AddByName(track, name, false, 1) >= 0 then loaded = true break end
    end
    if not loaded then no_instrument[#no_instrument + 1] = t.name end
  end
  if t.path then
    files = files + 1
    if reaper.file_exists(t.path) then
      -- InsertMedia targets the last-touched track at the edit cursor, so set both every time.
      reaper.SetOnlyTrackSelected(track)
      reaper.Main_OnCommand(40914, 0) -- Track: Set first selected track as last touched track
      reaper.SetEditCurPos(0, false, false)
      local before = reaper.CountTrackMediaItems(track)
      reaper.InsertMedia(t.path, 0)
      if reaper.CountTrackMediaItems(track) > before then
        inserted = inserted + 1
        local item = reaper.GetTrackMediaItem(track, before)
        if AUTO and AUTO.gain_staging and t.gain_db and item then
          reaper.SetMediaItemInfo_Value(item, "D_VOL", 10 ^ (t.gain_db / 20))
          gain_set = gain_set + 1
        end
      else
        log("Could not insert: " .. t.path)
      end
    end
  end
end

-- Cleanup effect on the stems that need it (separate pass, after all files are in).
if cleanup_ready then
  for i = 0, reaper.CountTracks(0) - 1 do
    local track = reaper.GetTrack(0, i)
    local t = TRACKS[i + 1]
    if t and t.cleanup then
      local fx = add_cleanup_fx(track)
      if fx >= 0 then
        reaper.TrackFX_SetParam(track, fx, 0, t.cleanup.highpass_hz)
        reaper.TrackFX_SetParam(track, fx, 1, t.cleanup.mono_below_hz)
        reaper.TrackFX_SetParam(track, fx, 2, t.cleanup.width_percent)
        cleaned = cleaned + 1
      else
        cleanup_failed = cleanup_failed + 1
      end
    end
  end
  if cleanup_failed > 0 then
    log("The cleanup effect could not be loaded on " .. cleanup_failed .. " track(s). In the FX browser, " ..
      "press F5 to rescan, then add 'JS: Suno Studio Stem Cleanup' by hand (see production_report.md for settings).")
  end
end
local master_chain = AUTO and AUTO.master and setup_master(AUTO.master) or {}

for _, m in ipairs(MARKERS) do
  reaper.AddProjectMarker2(0, false, m[1], 0, m[2], -1, 0)
end

set_render_settings(RENDER.directory, RENDER.pattern, RENDER.samplerate, RENDER.tail_ms,
                    AUTO and AUTO.render_loudness or nil)

reaper.SetOnlyTrackSelected(reaper.GetTrack(0, 0))
reaper.SetEditCurPos(0, true, false)
reaper.PreventUIRefresh(-1)
reaper.TrackList_AdjustWindows(false)
reaper.UpdateArrange()
reaper.Undo_EndBlock("Import Suno stems and MIDI parts", -1)

if #no_instrument > 0 then
  log("No instrument plugin could be loaded on: " .. table.concat(no_instrument, ", "))
end
local notes = "Imported " .. inserted .. " of " .. files .. " files."
if PROJECT.bpm then notes = notes .. "\nTempo: " .. PROJECT.bpm .. " BPM. Chord markers: " .. #MARKERS .. "." end
notes = notes .. "\n\nEach folder holds the Suno stem and its MIDI parts. MIDI tracks are muted;"
notes = notes .. "\nunmute or solo one to hear its instrument against the stem."
if PROJECT.has_mix then notes = notes .. "\nThe full-mix reference track is muted too." end
if AUTO then
  notes = notes .. "\n\nAutomatic adjustments:"
  if gain_set > 0 then notes = notes .. "\n- Stem gain: " .. AUTO.gain_staging.gain_db .. " dB on every stem (balance unchanged)" end
  if cleaned > 0 then notes = notes .. "\n- Cleanup effect on " .. cleaned .. " stem(s)" end
  if #master_chain > 0 then notes = notes .. "\n- Master: " .. table.concat(master_chain, ", ") end
  if AUTO.render_loudness then
    notes = notes .. "\n- Render normalized to " .. AUTO.render_loudness.lufs .. " LUFS, true peak " ..
      AUTO.render_loudness.true_peak_db .. " dB"
  end
end
notes = notes .. "\n\nRender settings are filled in: " .. RENDER.pattern .. ".wav in " .. RENDER.directory .. "."
if RETUNE then
  notes = notes .. "\nWhen the mix is rendered, run " .. RETUNE .. " to make the retuned version."
end
reaper.ShowMessageBox(notes, TITLE, 0)
"""


JSFX_STEM_CLEANUP = r"""desc:Suno Studio Stem Cleanup
//tags: filter utility stereo
//author: Suno-to-REAPER Reconstruction Studio
// High-pass filter (24 dB/octave), mono below a frequency, and stereo width.
// Installed and set up by REAPER_IMPORT.lua; adjust the sliders freely.

slider1:0<0,400,1>High-pass frequency (Hz, 0 = off)
slider2:0<0,300,1>Mono below (Hz, 0 = off)
slider3:100<0,150,1>Stereo width (%)

in_pin:left input
in_pin:right input
out_pin:left output
out_pin:right output

@init
l1x1 = l1x2 = l1y1 = l1y2 = l2x1 = l2x2 = l2y1 = l2y2 = 0;
r1x1 = r1x2 = r1y1 = r1y2 = r2x1 = r2x2 = r2y1 = r2y2 = 0;
sx1 = sx2 = sy1 = sy2 = tx1 = tx2 = ty1 = ty2 = 0;

@slider
// RBJ high-pass biquad, Q = 0.7071; two in series give 24 dB/octave.
hp_on = slider1 > 0;
hp_on ? (
  w0 = 2 * $pi * slider1 / srate;
  cw = cos(w0);
  al = sin(w0) / (2 * 0.70710678);
  a0 = 1 + al;
  hb0 = (1 + cw) / 2 / a0;
  hb1 = -(1 + cw) / a0;
  hb2 = hb0;
  ha1 = -2 * cw / a0;
  ha2 = (1 - al) / a0;
);
// The side (stereo) signal goes through the same 24 dB/octave high-pass, so the
// sound below this frequency becomes mono.
mono_on = slider2 > 0;
mono_on ? (
  w1 = 2 * $pi * slider2 / srate;
  cw1 = cos(w1);
  al1 = sin(w1) / (2 * 0.70710678);
  b01 = 1 + al1;
  mb0 = (1 + cw1) / 2 / b01;
  mb1 = -(1 + cw1) / b01;
  mb2 = mb0;
  ma1 = -2 * cw1 / b01;
  ma2 = (1 - al1) / b01;
);
width = slider3 / 100;

@sample
l = spl0;
r = spl1;
hp_on ? (
  y = hb0 * l + hb1 * l1x1 + hb2 * l1x2 - ha1 * l1y1 - ha2 * l1y2;
  l1x2 = l1x1; l1x1 = l; l1y2 = l1y1; l1y1 = y; l = y;
  y = hb0 * l + hb1 * l2x1 + hb2 * l2x2 - ha1 * l2y1 - ha2 * l2y2;
  l2x2 = l2x1; l2x1 = l; l2y2 = l2y1; l2y1 = y; l = y;
  y = hb0 * r + hb1 * r1x1 + hb2 * r1x2 - ha1 * r1y1 - ha2 * r1y2;
  r1x2 = r1x1; r1x1 = r; r1y2 = r1y1; r1y1 = y; r = y;
  y = hb0 * r + hb1 * r2x1 + hb2 * r2x2 - ha1 * r2y1 - ha2 * r2y2;
  r2x2 = r2x1; r2x1 = r; r2y2 = r2y1; r2y1 = y; r = y;
);
m = (l + r) * 0.5;
s = (l - r) * 0.5;
mono_on ? (
  y = mb0 * s + mb1 * sx1 + mb2 * sx2 - ma1 * sy1 - ma2 * sy2;
  sx2 = sx1; sx1 = s; sy2 = sy1; sy1 = y; s = y;
  y = mb0 * s + mb1 * tx1 + mb2 * tx2 - ma1 * ty1 - ma2 * ty2;
  tx2 = tx1; tx1 = s; ty2 = ty1; ty1 = y; s = y;
);
s *= width;
spl0 = m + s;
spl1 = m - s;
"""

LUA_AUTO_FUNCTIONS = r"""
-- Automatic adjustments --------------------------------------------------------

-- Write the cleanup effect (a JSFX) into REAPER's Effects folder so tracks can load it.
local function install_cleanup_fx()
  local dir = reaper.GetResourcePath() .. "/Effects/Suno Studio"
  reaper.RecursiveCreateDirectory(dir, 0)
  local f = io.open(dir .. "/stem_cleanup.jsfx", "w")
  if not f then
    log("Could not write the cleanup effect to " .. dir)
    return false
  end
  f:write(CLEANUP_JSFX)
  f:close()
  return true
end

local function add_cleanup_fx(track)
  for _, name in ipairs({ "JS:Suno Studio/stem_cleanup.jsfx", "JS:Suno Studio/stem_cleanup",
                          "JS: Suno Studio Stem Cleanup" }) do
    local fx = reaper.TrackFX_AddByName(track, name, false, -1)
    if fx >= 0 then return fx end
  end
  return -1
end

local function find_param(track, fx, word)
  for p = 0, reaper.TrackFX_GetNumParams(track, fx) - 1 do
    local _, name = reaper.TrackFX_GetParamName(track, fx, p, "")
    if name:lower():find(word, 1, true) then return p end
  end
end

-- The number REAPER displays for a control (e.g. "-18.0", "2.0:1", "1.2k").
local function shown(track, fx, p)
  local _, s = reaper.TrackFX_GetFormattedParamValue(track, fx, p, "")
  local low = s:lower()
  if low:find("inf", 1, true) then return low:find("-", 1, true) and -1e9 or 1e9 end
  local v = tonumber(s:match("[-+]?%d*%.?%d+"))
  if v and low:find("%d%s*k") then v = v * 1000 end
  return v
end

-- Set a plugin control to a displayed value (dB, ms, ratio...), whatever its internal scale.
local function set_shown(track, fx, word, target)
  local p = find_param(track, fx, word)
  if not p then return false end
  reaper.TrackFX_SetParamNormalized(track, fx, p, 0)
  local v0 = shown(track, fx, p)
  reaper.TrackFX_SetParamNormalized(track, fx, p, 1)
  local v1 = shown(track, fx, p)
  if not v0 or not v1 or v0 == v1 then return false end
  local up = v1 > v0
  local lo, hi = 0, 1
  for _ = 1, 30 do
    local mid = (lo + hi) / 2
    reaper.TrackFX_SetParamNormalized(track, fx, p, mid)
    local v = shown(track, fx, p)
    if v == nil then return false end
    if (v < target) == up then lo = mid else hi = mid end
  end
  -- The display is rounded: take whichever side of the boundary shows closest to the target.
  reaper.TrackFX_SetParamNormalized(track, fx, p, lo)
  local vlo = shown(track, fx, p) or target
  reaper.TrackFX_SetParamNormalized(track, fx, p, hi)
  local vhi = shown(track, fx, p) or target
  if math.abs(vlo - target) < math.abs(vhi - target) then
    reaper.TrackFX_SetParamNormalized(track, fx, p, lo)
  end
  return true
end

-- Starter master chain: flat ReaEQ, gentle ReaComp, ReaLimit with a ceiling below 0 dB.
local function setup_master(cfg)
  local master = reaper.GetMasterTrack(0)
  local done = {}
  if reaper.TrackFX_AddByName(master, "ReaEQ", false, 1) >= 0 then done[#done + 1] = "ReaEQ (flat)" end
  local comp = reaper.TrackFX_AddByName(master, "ReaComp", false, 1)
  if comp >= 0 then
    local ok = set_shown(master, comp, "thresh", cfg.comp_threshold_db)
    ok = set_shown(master, comp, "ratio", cfg.comp_ratio) and ok
    set_shown(master, comp, "attack", cfg.comp_attack_ms)
    set_shown(master, comp, "release", cfg.comp_release_ms)
    done[#done + 1] = ok and "ReaComp" or "ReaComp (check its settings)"
    if not ok then log("ReaComp: could not set threshold/ratio; please set them by hand.") end
  end
  local lim = reaper.TrackFX_AddByName(master, "ReaLimit", false, 1)
  if lim >= 0 then
    local ok = set_shown(master, lim, "ceiling", cfg.limit_ceiling_db)
    done[#done + 1] = ok and "ReaLimit" or "ReaLimit (check its ceiling)"
    if not ok then log("ReaLimit: could not set the ceiling; please set it by hand.") end
  end
  return done
end
"""


# Shared by both scripts: fill in the project's render settings (File > Render...).
LUA_RENDER_FUNCTION = r"""
local WAV_24BIT = "ZXZhdxgAAQ=="  -- REAPER's render format code for WAV, 24-bit PCM
local function set_render_settings(directory, pattern, samplerate, tail_ms, loudness)
  reaper.GetSetProjectInfo(0, "RENDER_SETTINGS", 0, true)        -- source: master mix
  reaper.GetSetProjectInfo(0, "RENDER_BOUNDSFLAG", 1, true)      -- bounds: entire project
  reaper.GetSetProjectInfo(0, "RENDER_SRATE", samplerate, true)
  reaper.GetSetProjectInfo(0, "RENDER_CHANNELS", 2, true)        -- stereo
  reaper.GetSetProjectInfo(0, "RENDER_DITHER", 0, true)
  reaper.GetSetProjectInfo(0, "RENDER_TAILFLAG", tail_ms > 0 and 2 or 0, true)  -- tail when rendering the entire project
  reaper.GetSetProjectInfo(0, "RENDER_TAILMS", tail_ms, true)
  reaper.GetSetProjectInfo_String(0, "RENDER_FILE", directory, true)
  reaper.GetSetProjectInfo_String(0, "RENDER_PATTERN", pattern, true)
  local _, format = reaper.GetSetProjectInfo_String(0, "RENDER_FORMAT", "", false)
  if format == "" or format:sub(1, 5) ~= "ZXZhd" then  -- not WAV yet
    reaper.GetSetProjectInfo_String(0, "RENDER_FORMAT", WAV_24BIT, true)
  end
  if loudness then
    -- Normalize to integrated loudness (LUFS-I) with a true-peak brickwall limit.
    reaper.GetSetProjectInfo(0, "RENDER_NORMALIZE", 1 | 64 | 128, true)
    reaper.GetSetProjectInfo(0, "RENDER_NORMALIZE_TARGET", 10 ^ (loudness.lufs / 20), true)
    reaper.GetSetProjectInfo(0, "RENDER_BRICKWALL", 10 ^ (loudness.true_peak_db / 20), true)
  end
end
"""


def make_lua(manifest, destination):
    keys = ("name", "path", "kind", "depth", "mute", "color", "fx", "gain_db", "cleanup")
    tracks = ",\n".join("  " + lua_value({k: t[k] for k in keys if t.get(k) is not None})
                        for t in manifest["reaper_tracks"])
    markers = ",\n".join(f"  {{ {m['time']!r}, {lua_value(m['name'])} }}" for m in manifest["chord_markers"])
    lua = (LUA_TEMPLATE.replace("__VERSION__", VERSION)
           .replace("__PROJECT__", lua_value(manifest["reaper_project"]))
           .replace("__TRACKS__", tracks).replace("__MARKERS__", markers)
           .replace("__RENDER__", lua_value(manifest["render"]))
           .replace("__RETUNE__", lua_value(manifest["summary"].get("retune_script")))
           .replace("__RENDER_FUNCTION__", LUA_RENDER_FUNCTION)
           .replace("__AUTO_FUNCTIONS__", LUA_AUTO_FUNCTIONS)
           .replace("__AUTO__", lua_value(manifest["auto"]))
           .replace("__JSFX__", JSFX_STEM_CLEANUP))
    destination.write_text(lua, encoding="utf-8")


RETUNE_TEMPLATE = r"""-- Generated by Suno-to-REAPER Reconstruction Studio __VERSION__.
-- Retunes your finished mix from A4 = __MEASURED__ Hz (measured in the Suno stems) to A4 = __TARGET__ Hz
-- and renders it. Pitch changes; tempo and length stay the same. The mix file itself is not modified.
-- Run from Actions > Show action list > New action > Load ReaScript...

local TITLE = "Retune to __TARGET__ Hz"
local CFG = __CFG__

local function log(s) reaper.ShowConsoleMsg(s .. "\n") end
__RENDER_FUNCTION__
local function join(dir, name)
  local sep = dir:find("\\", 1, true) and "\\" or "/"
  if dir:sub(-1) == sep then return dir .. name end
  return dir .. sep .. name
end

-- The highest-version "elastique ... Pro" pitch shifter this REAPER offers.
local function elastique_pro()
  local best, best_name, best_version = nil, nil, -1
  for i = 0, 63 do
    local ok, name = reaper.EnumPitchShiftModes(i)
    if ok and name and name:find("lastique", 1, true) and name:find("Pro", 1, true) then
      local a, b, c = name:match("(%d+)%.(%d+)%.?(%d*)")
      local version = (tonumber(a) or 0) * 10000 + (tonumber(b) or 0) * 100 + (tonumber(c) or 0)
      if version > best_version then best, best_name, best_version = i, name, version end
    end
  end
  return best, best_name
end

-- 1. Work in an empty project (opens a new project tab if this one has content).
if reaper.CountTracks(0) > 0 then
  reaper.Main_OnCommand(40859, 0) -- New project tab
  if reaper.CountTracks(0) > 0 then
    reaper.ShowMessageBox("Please open a new, empty project and run this script again.", TITLE, 0)
    return
  end
end

-- 2. Find the finished mix.
local path
local default = join(CFG.directory, CFG.source .. ".wav")
if reaper.file_exists(default) then
  local answer = reaper.ShowMessageBox("Retune this mix to A4 = " .. CFG.target .. " Hz?\n\n" .. default ..
    "\n\nChoose No to pick a different file.", TITLE, 3)
  if answer == 2 then return end
  if answer == 6 then path = default end
end
if not path then
  local ok, file = reaper.GetUserFileNameForRead(join(CFG.directory, ""), "Choose the finished mix to retune", "wav")
  if not ok or file == "" then return end
  path = file
end
local out_dir = path:match("^(.*)[\\/]") or CFG.directory

-- 3. Import it and set the pitch.
reaper.Undo_BeginBlock()
reaper.GetSetProjectInfo(0, "PROJECT_SRATE", CFG.samplerate, true)
reaper.GetSetProjectInfo(0, "PROJECT_SRATE_USE", 1, true)
reaper.InsertTrackAtIndex(0, true)
local track = reaper.GetTrack(0, 0)
reaper.GetSetMediaTrackInfo_String(track, "P_NAME", "Retuned to " .. CFG.target .. " Hz", true)
reaper.SetOnlyTrackSelected(track)
reaper.Main_OnCommand(40914, 0) -- Track: Set first selected track as last touched track
reaper.SetEditCurPos(0, false, false)
reaper.InsertMedia(path, 0)
local item = reaper.GetTrackMediaItem(track, 0)
local take = item and reaper.GetActiveTake(item)
if not take then
  reaper.Undo_EndBlock("Retune mix", -1)
  reaper.ShowMessageBox("Could not import:\n" .. path, TITLE, 0)
  return
end
reaper.SetMediaItemTakeInfo_Value(take, "D_PITCH", CFG.shift)
reaper.SetMediaItemTakeInfo_Value(take, "B_PPITCH", 1)
local mode, mode_name = elastique_pro()
if mode then
  reaper.SetMediaItemTakeInfo_Value(take, "I_PITCHMODE", mode << 16)
else
  mode_name = "project default (elastique Pro not found)"
end
reaper.SetEditCurPos(0, true, false)
reaper.UpdateArrange()

-- 4. Fill in the render settings and render.
set_render_settings(out_dir, CFG.pattern, CFG.samplerate, 0, CFG.loudness)
reaper.Undo_EndBlock("Retune mix to " .. CFG.target .. " Hz", -1)

local out = join(out_dir, CFG.pattern .. ".wav")
local summary = "Pitch adjust: " .. CFG.shift .. " semitones (A4 " .. CFG.measured .. " -> " .. CFG.target ..
  " Hz)\nPitch shift mode: " .. mode_name .. "\nOutput: " .. out
log(summary)
local answer = reaper.ShowMessageBox(summary ..
  "\n\nRender now?\n(No opens the Render window so you can check the settings first.)", TITLE, 4)
if answer == 6 then
  reaper.Main_OnCommand(41824, 0) -- File: Render project, using the most recent render settings
  if reaper.file_exists(out) then
    reaper.ShowMessageBox("Done:\n" .. out, TITLE, 0)
  else
    reaper.ShowMessageBox("The render did not produce\n" .. out .. "\nOpen File > Render... to check the settings.", TITLE, 0)
  end
else
  reaper.Main_OnCommand(40015, 0) -- File: Render project to disk...
end
"""


def make_retune_lua(cfg, destination):
    lua = (RETUNE_TEMPLATE.replace("__VERSION__", VERSION)
           .replace("__MEASURED__", f"{cfg['measured']:g}").replace("__TARGET__", f"{cfg['target']:g}")
           .replace("__CFG__", lua_value(cfg)).replace("__RENDER_FUNCTION__", LUA_RENDER_FUNCTION))
    destination.write_text(lua, encoding="utf-8")


def plan_tracks(audio, midi, instruments):
    """REAPER layout: full mix first (muted), then a folder per stem with the stem audio and
    one track per MIDI part. MIDI files without a confident match get their own folder."""
    by_wav, unmatched = {}, []
    for m in midi:
        best = m["suggested_audio_matches"][0] if m.get("suggested_audio_matches") else None
        if best and best["confidence"] in ("high", "medium"):
            by_wav.setdefault(best["file"], []).append(m)
        elif m.get("part_files"):
            unmatched.append(m)

    def part_tracks(m, cat):
        rows = []
        for pf in m.get("part_files", []):
            rows.append({"name": f"{label(m['file'])} - {pf['name']} (MIDI)", "path": pf["reaper_path"],
                         "kind": "midi", "depth": 0, "mute": True, "color": list(CATEGORY_COLORS[cat]),
                         "fx": instrument_candidates(pf["role"], instruments)})
        return rows

    plan = []
    for a in sorted(audio, key=lambda a: (CATEGORY_ORDER.index(a["category"]), a["file"].lower())):
        cat = a["category"]
        color = list(CATEGORY_COLORS[cat])
        stem = {"name": f"{label(a['file'])} (Suno {'mix' if cat == 'mix' else 'stem'})", "path": a["reaper_path"],
                "kind": "audio", "depth": 0, "mute": cat == "mix", "color": color,
                "gain_db": a.get("auto_gain_db"),
                "cleanup": {k: v for k, v in a["cleanup"].items() if k != "reasons"} if a.get("cleanup") else None}
        children = [row for m in by_wav.get(a["file"], []) for row in part_tracks(m, cat)]
        if children:
            plan.append({"name": label(a["file"]).upper(), "kind": "folder", "depth": 1, "mute": False, "color": color})
            plan.append(stem)
            plan += children
            plan[-1]["depth"] = -1
        else:
            plan.append(stem)
    for m in unmatched:
        cat = m["category"]
        children = part_tracks(m, cat)
        plan.append({"name": f"MIDI: {label(m['file'])}", "kind": "folder", "depth": 1, "mute": False,
                     "color": list(CATEGORY_COLORS[cat])})
        plan += children
        plan[-1]["depth"] = -1
    return plan


def fmt(v, unit=""):
    return "-" if v is None else f"{v}{unit}"


def chord_chart(chords, bars_per_row=4):
    if not chords:
        return []
    bars = {}
    for c in chords:
        bars.setdefault(c["bar"], []).append(c["chord"] or "N.C.")
    cells = []
    for b in sorted(bars):
        names = bars[b]
        cells.append(names[0] if all(n == names[0] for n in names) else " / ".join(names))
    lines = ["| Bars | " + " | ".join(f"{i + 1}" for i in range(bars_per_row)) + " |",
             "|---|" + "---|" * bars_per_row]
    for row in range(0, len(cells), bars_per_row):
        chunk = cells[row:row + bars_per_row] + [""] * (bars_per_row - len(cells[row:row + bars_per_row]))
        lines.append(f"| {row + 1}-{row + bars_per_row} | " + " | ".join(chunk) + " |")
    return lines


def build_report(m):
    p, s = m["reaper_project"], m["summary"]
    timesig = f"{p['ts_num']}/{p['ts_den']}" if p["ts_num"] else "-"
    lines = [
        f"# Reconstruction report: {m['project_name']}", "",
        f"- Created: {m['created_utc']} (Studio {m['tool_version']})",
        f"- Source folder: `{m['source_folder']}`",
        f"- WAV stems: {len(m['audio'])} | MIDI files: {len(m['midi'])}",
        f"- Project sample rate: {fmt(p['samplerate'], ' Hz')}",
        f"- Tempo: {s['tempo_text']}",
        f"- Time signature: {timesig}",
        f"- Key: {s['key_text']}",
        f"- Tuning: {s['tuning_text']}",
        "",
    ]
    r = m["render"]
    lines += [f"- Render: `{r['pattern']}.wav` in `{r['directory']}` (pre-filled by REAPER_IMPORT.lua)", ""]
    if s.get("retune_script"):
        lines += [f"> **A4 = {s['target_a4_hz']:g} Hz:** build and mix the song at normal tuning. When "
                  f"`{r['pattern']}.wav` is rendered, run `{s['retune_script']}` in REAPER: it imports the mix, "
                  f"sets pitch adjust to {s['pitch_shift_semitones']:+g} semitones with elastique Pro, and renders "
                  f"the retuned version.", ""]
    mix = next((a for a in m["audio"] if a["category"] == "mix"), None)
    if mix:
        cutoff = f"{mix['hf_cutoff_hz'] / 1000:.1f} kHz" if mix["hf_cutoff_hz"] else "none detected"
        lines += ["## Full mix at a glance", "",
                  f"- Integrated loudness: **{fmt(mix['integrated_lufs'], ' LUFS')}**",
                  f"- True peak: **{fmt(mix['true_peak_dbtp'], ' dBTP')}**",
                  f"- Peak-to-loudness ratio: **{fmt(mix['plr_db'], ' dB')}** (below ~8 dB sounds squashed)",
                  f"- High-frequency cutoff: **{cutoff}**", ""]

    lines += ["## Stems and instrument suggestions", "",
              "| Stem | Category | MIDI match | Transcribed as | Sound | Suggested rebuild |",
              "|---|---|---|---|---|---|"]
    matched = {}
    for x in m["midi"]:
        best = x["suggested_audio_matches"][0] if x.get("suggested_audio_matches") else None
        if best and best["confidence"] in ("high", "medium"):
            matched.setdefault(best["file"], []).append((x, best))
    for a in m["audio"]:
        adv = a.get("instrument_advice", {})
        pairs = matched.get(a["file"], [])
        match = "<br>".join(f"`{label(x['file'])}.mid` ({b['confidence']})" for x, b in pairs) or "-"
        sound = ", ".join(v for v in (adv.get("articulation"), adv.get("tone")) if v) or "-"
        lines.append(f"| `{label(a['file'])}` | {a['category']} | {match} | {adv.get('transcribed_as') or '-'} | "
                     f"{sound} | {adv.get('suggestion', '-')} |")
    present = [c for c in CATEGORY_ORDER if c in CATEGORY_TIPS and any(a["category"] == c for a in m["audio"])]
    if present:
        lines += [""] + [f"- **{c.capitalize()}:** {CATEGORY_TIPS[c]}" for c in present]

    if m["chords"]:
        lines += ["", "## Chord chart", "",
                  "Estimated from all pitched MIDI except vocals, drums and FX, per half bar. "
                  "Verify by ear; REAPER_IMPORT.lua adds a marker at each chord change.", ""]
        lines += chord_chart(m["chords"])

    lines += ["", "## MIDI parts", "",
              "Each Suno MIDI file is split into one cleaned file per instrument (in `midi_parts/`), "
              "at one steady tempo so it lines up with the stems and REAPER's grid.", "",
              "| MIDI file | Part | Notes | Range | Velocity (mean ± sd) | On 1/16 grid | Polyphony | Notes |",
              "|---|---|---:|---|---|---:|---:|---|"]
    for x in m["midi"]:
        if x.get("error"):
            lines.append(f"| `{x['file']}` | - | - | - | - | - | - | could not read: {x['error']} |")
            continue
        for part in x["parts"]:
            rng = ", ".join(list(part.get("drum_hits", {}))[:3]) if part["role"] == "drums" else \
                f"{part.get('lowest_note')}-{part.get('highest_note')}"
            tips = "; ".join(midi_advice(part)) or ""
            if part["name"] not in {pf["name"] for pf in x.get("part_files", [])}:
                tips = (tips + "; " if tips else "") + "not imported"
            lines.append(f"| `{label(x['file'])}` | {part['name']} | {part['notes']} | {rng} | "
                         f"{part.get('velocity_mean')} ± {part.get('velocity_std')} | {part.get('on_grid_percent')}% | "
                         f"{part.get('max_polyphony')} | {tips} |")

    lines += ["", "## Matching details", "",
              "| MIDI file | Best stem | Confidence | Score | Timing fit (r) | Pitch fit | Runner-up |",
              "|---|---|---|---:|---:|---:|---|"]
    for x in m["midi"]:
        res = x.get("suggested_audio_matches") or []
        if not res:
            lines.append(f"| `{x['file']}` | none | - | - | - | - | - |")
            continue
        b = res[0]
        runner = f"`{label(res[1]['file'])}` ({res[1]['score']})" if len(res) > 1 else "-"
        lines.append(f"| `{label(x['file'])}.mid` | `{label(b['file'])}` | {b['confidence']} | {b['score']} | "
                     f"{fmt(b['onset_correlation'])} | {fmt(b['pitch_similarity'])} | {runner} |")

    lines += ["", "## Audio measurements", "",
              "| Stem | Duration | LUFS | True peak | PLR | HF cutoff | Stereo corr. | Offset vs mix |",
              "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for a in m["audio"]:
        cutoff = f"{a['hf_cutoff_hz'] / 1000:.1f} kHz" if a["hf_cutoff_hz"] else "-"
        lines.append(f"| `{label(a['file'])}` | {a['duration_seconds']} s | {fmt(a['integrated_lufs'])} | "
                     f"{fmt(a['true_peak_dbtp'])} | {fmt(a['plr_db'])} | {cutoff} | {fmt(a['stereo_correlation'])} | "
                     f"{fmt(a.get('offset_vs_mix_ms'), ' ms')} |")

    lines += ["", "## Audio recommendations", ""]
    any_recs = False
    for a in m["audio"]:
        if a["recommendations"]:
            any_recs = True
            lines.append(f"**`{label(a['file'])}`** ({a['category']})")
            lines += [f"- {r}" for r in a["recommendations"]]
            lines.append("")
    if not any_recs:
        lines += ["No file-specific problems detected.", ""]

    au = m.get("auto")
    if au:
        lines += ["## Automatic adjustments", "",
                  "`REAPER_IMPORT.lua` applies these. All of them can be changed or switched off in REAPER, "
                  "and the original files are not modified.", ""]
        st = au.get("gain_staging")
        if st:
            lines.append(f"- **Gain staging:** {st['gain_db']:+g} dB on every stem (item volume), so the summed mix "
                         f"is near {st['target_lufs']:g} LUFS instead of about {st['estimated_mix_lufs']:g} LUFS. "
                         "The balance between stems is unchanged.")
            mixes = [a for a in m["audio"] if a["category"] == "mix" and a.get("auto_gain_db") is not None]
            for a in mixes:
                lines.append(f"- **Full-mix reference:** {a['auto_gain_db']:+g} dB, loudness-matched to the stems "
                             "for fair comparison.")
        cleaned = [a for a in m["audio"] if a.get("cleanup")]
        if cleaned:
            lines.append("- **Cleanup effect** (`JS: Suno Studio Stem Cleanup`, last effect on the stem's track):")
            for a in cleaned:
                lines.append(f"  - `{label(a['file'])}`: " + "; ".join(a["cleanup"]["reasons"]))
        mc = au["master"]
        lines.append(f"- **Master chain:** ReaEQ (flat, ready for tonal tweaks), ReaComp ({mc['comp_ratio']:g}:1 at "
                     f"{mc['comp_threshold_db']:g} dB, attack {mc['comp_attack_ms']:g} ms, release "
                     f"{mc['comp_release_ms']:g} ms: light glue), ReaLimit (ceiling {mc['limit_ceiling_db']:g} dB).")
        rl = au["render_loudness"]
        lines += [f"- **Render loudness:** normalized to {rl['lufs']:g} LUFS integrated with a "
                  f"{rl['true_peak_db']:g} dB true-peak limit (`File` > `Render...` > Normalize/Limit).", ""]

    lines += ["## Warnings", ""]
    lines += [f"- {w}" for w in m["warnings"]] if m["warnings"] else ["- None."]
    lines += [
        "", "## Next steps", "",
        "1. In REAPER, create a new empty project, then run `REAPER_IMPORT.lua` (Actions > Show action list > "
        "New action > Load ReaScript). It sets sample rate and tempo, builds a folder per stem with its MIDI "
        "parts and instruments, and adds chord markers.",
        "2. Save the project in this output folder.",
        "3. For each stem, solo it, then unmute its MIDI parts and compare. Rebuild the weakest parts first.",
        "4. Put your preferred instrument plugins in `instruments.json` so future imports load them automatically.",
        f"5. Mix, then render (`File` > `Render...`; the settings are filled in) to `{m['render']['pattern']}.wav`.",
        (f"6. Run `{s['retune_script']}` to make the A4 = {s['target_a4_hz']:g} Hz version." if s.get("retune_script")
         else "6. To make an A4 = 432 Hz version, run the tool again with `--tuning 432` and use the retune script."),
        "",
        "## Notes", "",
        "- Measurements and chord names are estimates; verify by listening.",
        "- The originals are referenced in place and never modified; cleaned MIDI is written to `midi_parts/`.",
        "- This workflow is for production quality, not for disguising AI-generated material or evading "
        "platform classifications. Keep your Suno originals and project details.",
        "",
    ]
    return "\n".join(lines)


def most_common(values):
    values = [v for v in values if v is not None]
    return Counter(values).most_common(1)[0][0] if values else None


def safe_filename(name):
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .") or "part"


def prepare(source, output, path_style="auto", instruments_path=None, min_part_notes=8, tuning=None, auto=True):
    source, output = source.expanduser().resolve(), output.expanduser().resolve()
    if not source.is_dir():
        raise SystemExit(f"Source folder does not exist: {source}")
    output.mkdir(parents=True, exist_ok=True)
    instruments = load_instruments(instruments_path)

    def collect(exts):
        # Skip this tool's own output folders (from this or an earlier run), so generated
        # MIDI parts and renders are never mistaken for Suno exports.
        return sorted(p for p in source.rglob("*")
                      if p.is_file() and p.suffix.lower() in exts and output not in p.parents
                      and not any(part in OWN_FOLDERS for part in p.relative_to(source).parts[:-1]))
    wavs, midis = collect(AUDIO_EXTS), collect(MIDI_EXTS)
    warnings, audio, cache, features = [], [], {}, {}

    for p in wavs:
        print(f"Analyzing {p.name} ...", flush=True)
        try:
            record, c = analyze_wav(p)
        except Exception as e:  # keep going: one bad file should not stop the run
            warnings.append(f"Could not analyze {p.name}: {e}")
            continue
        record["reaper_path"] = to_reaper_path(p.resolve(), path_style)
        feat = stem_features(c["mono"], c["sr"])
        features[record["file"]] = feat
        record["note_decay_db"] = feat["decay_db"] if feat else None
        record["tuning_cents"] = feat["tuning_cents"] if feat else None
        record["tuning_strength"] = feat["tuning_strength"] if feat else None
        audio.append(record)
        cache[record["file"]] = c

    # Suno names the full mix after the song ("My Song.wav") and stems "My Song (Vocals).wav":
    # an unclassified file whose name prefixes other stems' names is the full mix.
    for a in audio:
        if a["category"] == "other":
            key = safe_name(a["file"])
            if key and any(b is not a and safe_name(b["file"]).startswith(key) for b in audio):
                a["category"] = "mix"

    shared = common_tokens([p.name for p in wavs + midis])
    midi, midi_parts = [], {}
    for p in midis:
        item = {"file": p.name, "path": str(p.resolve())}
        parts = []
        try:
            record, parts = analyze_midi(p)
            item.update(record)
        except Exception as e:
            item["error"] = str(e)
            warnings.append(f"Could not read MIDI {p.name}: {e}")
        cat = classify(p.name)
        if cat in ("other", "mix") and item.get("is_drums"):
            cat = "drums"
        item["category"] = cat
        item["suggested_audio_matches"] = match_midi(item, parts, audio, features, shared) if parts else []
        midi.append(item)
        midi_parts[p.name] = parts

    mix = next((a for a in audio if a["category"] == "mix"), None)
    if mix:
        ref = cache[mix["file"]]
        for a in audio:
            c = cache[a["file"]]
            if a is mix or c["sr"] != ref["sr"]:
                continue
            a["offset_vs_mix_ms"], a["offset_correlation"] = offset_vs(ref["mono"], c["mono"], c["sr"])
    cache.clear()

    # Project settings.
    samplerate = most_common([a["samplerate"] for a in audio])
    rates = {a["samplerate"] for a in audio}
    if len(rates) > 1:
        warnings.append(f"Stems use different sample rates ({', '.join(str(r) for r in sorted(rates))} Hz). "
                        "REAPER will resample on playback; export all stems at the same rate if possible.")
    tempo_midi = [x for x in midi if x.get("tempo_from_file")]
    bpm = float(np.median([x["bpm"] for x in tempo_midi])) if tempo_midi else None
    bpm = round(bpm, 3) if bpm else None
    if tempo_midi and max(x["bpm"] for x in tempo_midi) - min(x["bpm"] for x in tempo_midi) > 0.5:
        warnings.append("MIDI files disagree on tempo; the median tempo was used for the project.")
    ts = most_common([x.get("time_signature") for x in tempo_midi]) or "4/4"
    ts_num, ts_den = (int(v) for v in ts.split("/"))
    keysig = most_common([tuple(x["keysig_raw"]) for x in midi if x.get("keysig_raw")])
    flats = bool(keysig and keysig[0] < 0)

    drift = max((x.get("grid_drift_ms", 0) for x in tempo_midi), default=0)
    tempo_source = next((a for a in audio if a["category"] == "drums"), mix or (audio[0] if audio else None))
    feat = features.get(tempo_source["file"]) if tempo_source else None
    audio_bpm = estimate_tempo(feat["flux"], feat["fps"]) if feat else None
    if bpm:
        events = max((x["tempo_events"] for x in tempo_midi), default=0)
        tmin = min(x["tempo_min"] for x in tempo_midi)
        tmax = max(x["tempo_max"] for x in tempo_midi)
        tempo_text = f"{bpm:g} BPM (average of the MIDI tempo map)"
        if events > 1:
            tempo_text += (f"; the map has {events} tempo events between {tmin:g} and {tmax:g} BPM. "
                           f"A steady {bpm:g} BPM grid stays within {drift:g} ms of it")
            if drift > 30:
                warnings.append(f"The MIDI tempo really changes (up to {drift:g} ms away from a steady grid). "
                                "Audio and cleaned MIDI still line up, but the bar lines will drift.")
    elif audio_bpm:
        tempo_text = (f"about {audio_bpm:g} BPM (estimated from `{tempo_source['file']}`; could be half or double). "
                      "Project tempo was not changed.")
    else:
        tempo_text = "unknown"

    # Tuning: weighted average of the pitched stems, then the shift to the requested reference.
    pitched = [a for a in audio if a["category"] not in ("drums", "fx", "mix") and a.get("tuning_strength")
               and a["tuning_strength"] >= 0.15 and (a["integrated_lufs"] or -99) > -50]
    if pitched:
        w = np.array([a["tuning_strength"] for a in pitched])
        ang = np.array([a["tuning_cents"] for a in pitched]) / 100 * 2 * np.pi
        song_cents = round(float(np.angle((w * np.exp(1j * ang)).sum()) / (2 * np.pi) * 100), 1)
    else:
        song_cents = None
    measured_a4 = round(440 * 2 ** ((song_cents or 0) / 1200), 2)
    target = tuning or 432.0
    pitch_shift = round(12 * math.log2(target / measured_a4), 4)
    tuning_text = (f"stems measured at A4 = {measured_a4:g} Hz ({song_cents:+g} cents from 440)"
                   if song_cents is not None else "not measured (no clearly pitched stems); assuming A4 = 440 Hz")
    tuning_text += f". For A4 = {target:g} Hz, the finished mix needs a pitch adjust of {pitch_shift:+g} semitones"

    # Chords and key from harmonic parts (vocals, drums and FX excluded).
    harmonic = []
    for x in midi:
        if x.get("error") or x["category"] in ("vocals", "drums", "fx"):
            continue
        best = x["suggested_audio_matches"][0] if x["suggested_audio_matches"] else None
        matched_cat = next((a["category"] for a in audio if best and a["file"] == best["file"]), None)
        if matched_cat in ("vocals", "drums", "fx"):
            continue
        harmonic += [pt for pt in midi_parts[x["file"]] if not pt["is_drums"] and pt["pitch"].size >= min_part_notes]
    song_end = max([a["duration_seconds"] for a in audio] + [0.0])
    chords = analyze_chords(harmonic, bpm, ts_num, ts_den, flats, song_end) if bpm else []
    hist = np.zeros(12)
    for pt in harmonic:
        np.add.at(hist, pt["pitch"] % 12, np.maximum(pt["end"] - pt["start"], 0.01))
    est, est_conf = estimate_key(hist, flats)
    sig_name = key_name(keysig) if keysig else None
    if sig_name:
        key_text = f"{sig_name} (MIDI key signature)"
        if est and est != sig_name:
            key_text += f"; the notes suggest {est} (confidence {est_conf})"
    elif est:
        key_text = f"{est} (estimated from the notes, confidence {est_conf})"
    else:
        key_text = "unknown (needs pitched MIDI)"

    # Cleaned per-instrument MIDI files.
    parts_dir = output / "midi_parts"
    parts_dir.mkdir(exist_ok=True)
    for old in parts_dir.glob("*.mid"):
        old.unlink()
    categories = {a["file"]: a["category"] for a in audio}
    for x in midi:
        x["part_files"] = []
        best = x["suggested_audio_matches"][0] if x.get("suggested_audio_matches") else None
        x["matched_category"] = categories.get(best["file"]) if best and best["confidence"] != "low" else None
        if x.get("error") or not bpm:
            continue
        for pt in midi_parts[x["file"]]:
            if pt["pitch"].size < min_part_notes:
                continue
            path = parts_dir / safe_filename(f"{label(x['file'])} - {pt['name']}.mid")
            write_part_midi(path, pt, bpm, (ts_num, ts_den), keysig, f"{label(x['file'])} - {pt['name']}")
            role = pt["role"] or CATEGORY_ROLES.get(x["matched_category"] or x["category"], "default")
            x["part_files"].append({"name": pt["name"], "role": role, "notes": int(pt["pitch"].size),
                                    "file": str(path), "reaper_path": to_reaper_path(path, path_style)})
    if midi and not bpm:
        warnings.append("No MIDI tempo found, so cleaned MIDI parts were not written. The original MIDI "
                        "files can still be imported by hand.")

    by_file = {x["file"]: x for x in midi}
    for a in audio:
        a["recommendations"] = recommendations(a, mix is not None)
        best_midi = next((x for x in midi if x.get("suggested_audio_matches")
                          and x["suggested_audio_matches"][0]["file"] == a["file"]
                          and x["suggested_audio_matches"][0]["confidence"] in ("high", "medium")), None)
        a["instrument_advice"] = instrument_advice(a, by_file.get(best_midi["file"]) if best_midi else None)
        a["cleanup"] = cleanup_plan(a, by_file.get(best_midi["file"]) if best_midi else None) if auto else None

    staging = gain_staging(audio) if auto else None
    if staging:
        staged_mix = staging["estimated_mix_lufs"] + staging["gain_db"]
        for a in audio:
            if a["category"] != "mix":
                a["auto_gain_db"] = staging["gain_db"]
            elif a["integrated_lufs"] is not None:
                # Loudness-match the full-mix reference to the staged stems for fair A/B comparison.
                a["auto_gain_db"] = round(min(6.0, max(-30.0, staged_mix - a["integrated_lufs"])), 1)

    if not audio:
        warnings.append("No WAV files found. Place Suno WAV exports in the source folder.")
    if not midi:
        warnings.append("No MIDI files found. Export MIDI from Suno Studio (Get MIDI) to get parts, chords and "
                        "instrument tracks; the WAV workflow still works.")
    low = [x["file"] for x in midi if x.get("suggested_audio_matches")
           and x["suggested_audio_matches"][0]["confidence"] == "low"]
    if low:
        warnings.append("No confident stem match for: " + ", ".join(low) + ". Their parts go in separate folders.")
    durations = [a["duration_seconds"] for a in audio]
    if len(durations) > 1 and max(durations) - min(durations) > 0.25:
        warnings.append("Stem durations differ by more than 0.25 seconds. Check that all items line up in REAPER.")
    if any(a["clip_runs"] for a in audio):
        warnings.append("Clipping found in: " + ", ".join(label(a["file"]) for a in audio if a["clip_runs"]) + ".")
    if path_style != "posix" and running_in_wsl() and not str(source).startswith("/mnt/"):
        warnings.append("The song folder is inside the WSL file system. REAPER can read it through \\\\wsl.localhost, "
                        "but it is slow; keep music on a Windows drive (e.g. /mnt/d/...).")

    manifest = {
        "schema_version": "2.0", "tool_version": VERSION, "project_name": source.name,
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source_folder": str(source), "output_folder": str(output),
        "summary": {"tuning_text": tuning_text, "measured_a4_hz": measured_a4, "target_a4_hz": target,
                    "pitch_shift_semitones": pitch_shift,
                    "retune_script": f"RETUNE_TO_{target:g}.lua" if tuning else None, "bpm_midi": bpm, "bpm_audio_estimate": audio_bpm, "tempo_text": tempo_text,
                    "key_signature": sig_name, "key_estimate": est, "key_confidence": est_conf,
                    "key_text": key_text},
        "reaper_project": {"samplerate": samplerate, "bpm": bpm, "ts_num": ts_num if bpm else None,
                           "ts_den": ts_den if bpm else None, "has_mix": mix is not None},
        "render": {"directory": to_reaper_path(output, path_style), "pattern": safe_filename(f"{source.name}_440"),
                   "samplerate": samplerate or 48000, "tail_ms": 1000},
        "auto": {"gain_staging": staging, "cleanup": any(a.get("cleanup") for a in audio),
                 "master": MASTER_CHAIN,
                 "render_loudness": {"lufs": RENDER_LUFS, "true_peak_db": RENDER_TRUE_PEAK}} if auto else None,
        "audio": audio, "midi": midi, "chords": chords, "chord_markers": chord_changes(chords),
        "instruments": instruments, "warnings": warnings,
    }
    manifest["reaper_tracks"] = plan_tracks(audio, midi, instruments)

    (output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (output / "production_report.md").write_text(build_report(manifest), encoding="utf-8")
    with (output / "audio_inventory.csv").open("w", newline="", encoding="utf-8-sig") as f:
        fields = [k for k, v in audio[0].items() if not isinstance(v, (list, dict))] if audio else \
            ["file", "category", "duration_seconds", "samplerate", "channels", "integrated_lufs", "true_peak_dbtp"]
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(audio)
    make_lua(manifest, output / "REAPER_IMPORT.lua")
    created = "manifest.json, production_report.md, audio_inventory.csv, REAPER_IMPORT.lua"
    if tuning:
        make_retune_lua({"shift": pitch_shift, "target": target, "measured": measured_a4,
                         "directory": manifest["render"]["directory"], "source": manifest["render"]["pattern"],
                         "pattern": safe_filename(f"{source.name}_{target:g}"),
                         "samplerate": manifest["render"]["samplerate"],
                         "loudness": manifest["auto"]["render_loudness"] if manifest["auto"] else None},
                        output / manifest["summary"]["retune_script"])
        created += ", " + manifest["summary"]["retune_script"]

    nparts = sum(len(x.get("part_files", [])) for x in midi)
    print(f"\nPrepared: {source}\nOutput:   {output}")
    print(f"WAV stems: {len(audio)} | MIDI files: {len(midi)} ({nparts} instrument parts) | "
          f"Tempo: {f'{bpm:g} BPM' if bpm else 'unknown'} | Key: {sig_name or est or 'unknown'} | "
          f"Chord changes: {len(manifest['chord_markers'])}")
    if mix:
        print(f"Full mix: {fmt(mix['integrated_lufs'], ' LUFS')}, true peak {fmt(mix['true_peak_dbtp'], ' dBTP')}")
    if warnings:
        print(f"{len(warnings)} warning(s); see production_report.md")
    print(f"Created {created}, midi_parts/")


def main():
    ap = argparse.ArgumentParser(description="Prepare Suno WAV stems and MIDI exports for a REAPER rebuild.")
    ap.add_argument("source", help="Folder containing one song's WAV stems and optional MIDI exports")
    ap.add_argument("--output", help="Output folder (default: SOURCE/_reconstruction_studio)")
    ap.add_argument("--instruments", help="JSON file mapping instrument roles to plugin names "
                                          "(default: instruments.json next to this script, if present)")
    ap.add_argument("--min-part-notes", type=int, default=8,
                    help="Skip MIDI parts with fewer notes than this; usually transcription noise (default: 8)")
    ap.add_argument("--tuning", type=float, metavar="HZ",
                    help="Also write RETUNE_TO_<HZ>.lua, which retunes your finished mix to this A4 reference "
                         "(e.g. 432) and renders it")
    ap.add_argument("--no-auto", action="store_true",
                    help="Skip the automatic adjustments (gain staging, cleanup effect, master chain, "
                         "render loudness)")
    ap.add_argument("--path-style", choices=["auto", "windows", "posix"], default="auto",
                    help="How file paths are written into REAPER_IMPORT.lua. 'auto' converts WSL paths "
                         "to Windows paths so REAPER on Windows can open them (default: auto)")
    ap.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    args = ap.parse_args()
    if args.tuning is not None and not 400 <= args.tuning <= 480:
        ap.error("--tuning should be an A4 frequency between 400 and 480 Hz, e.g. 432")
    src = Path(args.source)
    inst = Path(args.instruments) if args.instruments else Path(__file__).resolve().parent / "instruments.json"
    prepare(src, Path(args.output) if args.output else src / "_reconstruction_studio",
            args.path_style, inst, args.min_part_notes, args.tuning, not args.no_auto)


if __name__ == "__main__":
    main()
