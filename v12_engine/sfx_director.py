#!/usr/bin/env python3
"""
HyperFrames Studio v12.2 — Auto Micro-SFX & Foley Director (`sfx_director.py`).

Generates broadcast-grade, subtle, non-cheesy 48kHz stereo Micro-SFX / Foley cues
(paper_flip, camera_shutter, satellite_ping, sub_boom, counter_tick, whip_whoosh,
riser_tension, question_chime) using deterministic numpy DSP, auto-extracts cue
timestamps from episode HTML / timeline / transition manifests, and mixes them
sample-accurately under narration with broadcast -14 LUFS mastering.

Zero external paid APIs. Zero copyright risk. 100% deterministic.
"""
from __future__ import annotations

import json
import math
import os
import re
import subprocess
import wave
from pathlib import Path
from typing import Any

import numpy as np

SR = 48000
FFMPEG = "/usr/bin/ffmpeg" if os.path.exists("/usr/bin/ffmpeg") else "ffmpeg"
SFX_CACHE_DIR = Path(__file__).resolve().parent / "sfx_library"


def _norm_peak(sig: np.ndarray, peak: float = 0.85) -> np.ndarray:
    m = float(np.max(np.abs(sig)))
    if m < 1e-9:
        return sig
    return sig * (peak / m)


def _one_pole_lp(x: np.ndarray, cutoff_hz: float, sr: int = SR) -> np.ndarray:
    rc = 1.0 / (2.0 * math.pi * max(20.0, cutoff_hz))
    dt = 1.0 / sr
    alpha = dt / (rc + dt)
    y = np.empty_like(x)
    acc = 0.0
    for i in range(len(x)):
        acc += alpha * (x[i] - acc)
        y[i] = acc
    return y


def _one_pole_hp(x: np.ndarray, cutoff_hz: float, sr: int = SR) -> np.ndarray:
    return x - _one_pole_lp(x, cutoff_hz, sr)


def _bandpass(x: np.ndarray, low_hz: float, high_hz: float, sr: int = SR) -> np.ndarray:
    return _one_pole_lp(_one_pole_hp(x, low_hz, sr), high_hz, sr)


def _pink_noise(n: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    white = rng.standard_normal(n)
    # Voss-McCartney style spectral tilt via FFT (-3dB/oct)
    spec = np.fft.rfft(white)
    freqs = np.fft.rfftfreq(n, d=1.0 / SR)
    freqs[0] = 1.0
    spec /= np.sqrt(freqs)
    pink = np.fft.irfft(spec, n=n)
    return _norm_peak(pink, 1.0)


def synth_paper_flip() -> np.ndarray:
    """Crisp tactile documentary dossier paper flip (0.28s stereo)."""
    dur = 0.28
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    pink = _pink_noise(n, seed=101)
    # Main slide rustle + subtle secondary snap
    env1 = np.exp(-((t - 0.075) / 0.055) ** 2) * np.minimum(1.0, t / 0.015)
    env2 = 0.65 * np.exp(-((t - 0.165) / 0.032) ** 2)
    body = _bandpass(pink, 950.0, 5200.0) * (env1 + env2)
    # Soft low thud of cardstock landing
    thud = np.sin(2 * math.pi * 145.0 * t) * np.exp(-t * 28.0) * 0.18
    left = _norm_peak(body * 1.05 + thud, 0.78)
    right = _norm_peak(_bandpass(_pink_noise(n, seed=102), 1100.0, 4800.0) * (env1 * 0.9 + env2 * 1.1) + thud, 0.76)
    return np.stack([left, right], axis=1)


def synth_camera_shutter() -> np.ndarray:
    """Tight mechanical SLR shutter click for .polaroid evidence pins (0.16s stereo)."""
    dur = 0.16
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    rng = np.random.default_rng(202)
    noise = rng.standard_normal(n)
    # Dual impulse: mirror up (0.012s) + shutter curtain (0.055s)
    c1 = np.exp(-np.maximum(0.0, t - 0.010) * 140.0) * (t >= 0.010)
    c2 = 0.75 * np.exp(-np.maximum(0.0, t - 0.052) * 170.0) * (t >= 0.052)
    click = _bandpass(noise, 1800.0, 7500.0) * (c1 + c2)
    mech = (np.sin(2 * math.pi * 420.0 * t) * c1 + np.sin(2 * math.pi * 620.0 * t) * c2) * 0.25
    sig = _norm_peak(click + mech, 0.80)
    # Subtle stereo width
    delay = int(0.0004 * SR)
    right = np.roll(sig, delay)
    right[:delay] = 0.0
    return np.stack([sig, right * 0.94], axis=1)


def synth_satellite_ping() -> np.ndarray:
    """Subtle airy radar/GPS lock ping + soft zoom air for 77-Province Map & 10x Loupe (0.65s)."""
    dur = 0.65
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    # Soft dual harmonic ping
    env_p = np.minimum(1.0, t / 0.008) * np.exp(-t * 6.5)
    ping = (0.72 * np.sin(2 * math.pi * 1174.66 * t) + 0.28 * np.sin(2 * math.pi * 1760.0 * t)) * env_p
    # Subtle airy telemetry whoosh underneath
    air = _bandpass(_pink_noise(n, seed=303), 500.0, 2600.0) * np.sin(math.pi * np.clip(t / 0.35, 0, 1)) ** 2 * 0.22
    left = _norm_peak(ping + air, 0.75)
    right = _norm_peak(ping * 0.95 + _bandpass(_pink_noise(n, seed=304), 550.0, 2400.0) * np.sin(math.pi * np.clip(t / 0.35, 0, 1)) ** 2 * 0.22, 0.75)
    return np.stack([left, right], axis=1)


def synth_sub_boom() -> np.ndarray:
    """Warm cinematic low-end drop (105Hz -> 38Hz) for Beat Drops & 3 Killer Numbers (0.78s)."""
    dur = 0.78
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    # Exponential frequency glide 105Hz -> 38Hz
    f_t = 38.0 + 67.0 * np.exp(-t * 9.5)
    phase = 2.0 * math.pi * np.cumsum(f_t) / SR
    env = np.minimum(1.0, t / 0.012) * np.exp(-t * 4.2)
    sub = np.tanh(1.6 * np.sin(phase) * env)
    # Tight muffled punch transient
    punch = _one_pole_lp(_pink_noise(n, seed=404), 320.0) * np.exp(-t * 38.0) * 0.32
    sig = _norm_peak(sub + punch, 0.88)
    return np.stack([sig, sig], axis=1)


def synth_counter_tick() -> np.ndarray:
    """Crisp soft mechanical micro-tick for animated counters & timeline nodes (0.06s)."""
    dur = 0.06
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    env = np.exp(-t * 140.0)
    sig = (np.sin(2 * math.pi * 1650.0 * t) * 0.6 + _bandpass(_pink_noise(n, seed=505), 1400.0, 4200.0) * 0.4) * env
    sig = _norm_peak(sig, 0.72)
    return np.stack([sig, sig * 0.96], axis=1)


def synth_whip_whoosh() -> np.ndarray:
    """Tight stereo-panned air swish (0.22s) synced to Whip-Pan transitions."""
    dur = 0.22
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    env = np.sin(math.pi * (t / dur)) ** 1.7
    p1 = _bandpass(_pink_noise(n, seed=606), 340.0, 2200.0) * env
    p2 = _bandpass(_pink_noise(n, seed=607), 380.0, 2400.0) * env
    # Subtle L->R pan sweep
    pan = np.linspace(0.25, 0.75, n)
    left = _norm_peak(p1 * np.cos(pan * math.pi / 2), 0.78)
    right = _norm_peak(p2 * np.sin(pan * math.pi / 2), 0.78)
    return np.stack([left, right], axis=1)


def synth_riser_tension() -> np.ndarray:
    """Smooth rising filtered tension swell leading into Beat Drop / reveal (1.15s)."""
    dur = 1.15
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    ramp = (t / dur) ** 2.4
    fade_out = np.where(t > dur - 0.04, np.maximum(0.0, (dur - t) / 0.04), 1.0)
    env = ramp * fade_out
    air = _bandpass(_pink_noise(n, seed=707), 450.0, 4200.0) * env
    # Subtle rising harmonic drone
    f_t = 90.0 + 180.0 * (t / dur) ** 2.0
    phase = 2.0 * math.pi * np.cumsum(f_t) / SR
    tone = np.sin(phase) * env * 0.28
    left = _norm_peak(air + tone, 0.72)
    right = _norm_peak(_bandpass(_pink_noise(n, seed=708), 500.0, 4400.0) * env + tone, 0.72)
    return np.stack([left, right], axis=1)


def synth_question_chime() -> np.ndarray:
    """Warm mellow marimba/bell harmonic tail for Open-Ended Question ending card (0.95s)."""
    dur = 0.95
    n = int(SR * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    env1 = np.minimum(1.0, t / 0.012) * np.exp(-t * 3.8)
    env2 = np.minimum(1.0, np.maximum(0.0, t - 0.09) / 0.012) * np.exp(-np.maximum(0.0, t - 0.09) * 3.6) * (t >= 0.09)
    n1 = (0.78 * np.sin(2 * math.pi * 523.25 * t) + 0.22 * np.sin(2 * math.pi * 1046.5 * t)) * env1
    n2 = (0.78 * np.sin(2 * math.pi * 659.25 * t) + 0.22 * np.sin(2 * math.pi * 1318.5 * t)) * env2
    left = _norm_peak(n1 * 0.9 + n2 * 0.65, 0.70)
    right = _norm_peak(n1 * 0.65 + n2 * 0.9, 0.70)
    return np.stack([left, right], axis=1)


SFX_GENERATORS = {
    "paper_flip": synth_paper_flip,
    "camera_shutter": synth_camera_shutter,
    "satellite_ping": synth_satellite_ping,
    "sub_boom": synth_sub_boom,
    "counter_tick": synth_counter_tick,
    "whip_whoosh": synth_whip_whoosh,
    "riser_tension": synth_riser_tension,
    "question_chime": synth_question_chime,
}

# Broadcast-safe default gain in dBFS (always sits cleanly under -14 LUFS Thai narration!)
DEFAULT_GAIN_DB = {
    "paper_flip": -18.5,
    "camera_shutter": -19.0,
    "satellite_ping": -21.0,
    "sub_boom": -15.5,
    "counter_tick": -22.5,
    "whip_whoosh": -20.5,
    "riser_tension": -20.0,
    "question_chime": -21.5,
}


def _write_wav_stereo(path: Path, stereo: np.ndarray, sr: int = SR) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = np.clip(stereo * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def ensure_sfx_library(force: bool = False) -> dict[str, Path]:
    """Generate/cache all 8 broadcast Micro-SFX WAV files in v12_engine/sfx_library/."""
    SFX_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}
    for name, gen in SFX_GENERATORS.items():
        p = SFX_CACHE_DIR / f"{name}.wav"
        if force or not p.exists():
            _write_wav_stereo(p, gen())
        paths[name] = p
    return paths


def _load_wav_float(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        ch = wf.getnchannels()
        raw = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float64) / 32768.0
        if ch == 1:
            return np.stack([raw, raw], axis=1)
        return raw.reshape(-1, ch)[:, :2]


def auto_extract_cues(
    html_path: Path | None = None,
    timeline_json: Path | None = None,
    transition_cues: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """
    Automatically extract Micro-SFX cues from:
      1) Episode index.html GSAP cue times (dossier, polaroid, map, loupe, cutaway, killer, ending)
      2) Timeline JSON (beat_drop_t -> riser_tension + sub_boom)
      3) Seamless transition cues (whip_pan -> whip_whoosh)
    Deduplicates events within 0.35s of same SFX type to prevent clutter.
    """
    cues: list[dict[str, Any]] = []

    if html_path and html_path.exists():
        html = html_path.read_text(encoding="utf-8", errors="ignore")
        # Look for GSAP timeline calls like .to('#dossier-1', ..., 12.6) or .fromTo('#polaroid-1', ..., 18.2)
        patterns = [
            (r"(?:dossier|doc-card|news-card)[^\n]{0,160},\s*([0-9]+(?:\.[0-9]+)?)\s*\)", "paper_flip"),
            (r"(?:polaroid|evidence-photo)[^\n]{0,160},\s*([0-9]+(?:\.[0-9]+)?)\s*\)", "camera_shutter"),
            (r"(?:map-layer|map-wrap|loupe|thailand-map)[^\n]{0,160},\s*([0-9]+(?:\.[0-9]+)?)\s*\)", "satellite_ping"),
            (r"(?:killer|stat-card|big-num)[^\n]{0,160},\s*([0-9]+(?:\.[0-9]+)?)\s*\)", "sub_boom"),
            (r"(?:ending|question-card|outro-q)[^\n]{0,160},\s*([0-9]+(?:\.[0-9]+)?)\s*\)", "question_chime"),
        ]
        for pat, sfx in patterns:
            for m in re.finditer(pat, html, flags=re.IGNORECASE):
                t = float(m.group(1))
                if t >= 0.4:
                    cues.append({"t": round(t, 2), "sfx": sfx, "source": "html_gsap"})

    if timeline_json and timeline_json.exists():
        tl = json.loads(timeline_json.read_text(encoding="utf-8"))
        # Support multiple timeline schemas
        bd = tl.get("beat_drop_t") or tl.get("beat_drop", {}).get("start_s")
        if bd is not None:
            bd = float(bd)
            if bd > 1.3:
                cues.append({"t": round(bd - 1.15, 2), "sfx": "riser_tension", "source": "beat_drop"})
            cues.append({"t": round(bd + 0.32, 2), "sfx": "sub_boom", "gain_db": -14.5, "source": "beat_drop"})

    if transition_cues:
        for tr in transition_cues:
            if tr.get("type", "").startswith(("whip", "slide", "zoom", "light")):
                cues.append({"t": round(float(tr["t"]), 2), "sfx": "whip_whoosh", "source": "transition"})

    # Deduplicate by (sfx, time window 0.55s) and cap density so audio never feels busy
    cues.sort(key=lambda x: x["t"])
    dedup: list[dict[str, Any]] = []
    last_by_type: dict[str, float] = {}
    last_any = -9.0
    for c in cues:
        sfx = c["sfx"]
        t = float(c["t"])
        if sfx not in SFX_GENERATORS:
            continue
        if t - last_by_type.get(sfx, -99.0) < 1.5:
            continue
        if t - last_any < 0.45 and sfx not in ("sub_boom", "riser_tension"):
            continue
        entry = {
            "t": round(t, 2),
            "sfx": sfx,
            "gain_db": float(c.get("gain_db", DEFAULT_GAIN_DB[sfx])),
            "source": c.get("source", "manual"),
        }
        dedup.append(entry)
        last_by_type[sfx] = t
        last_any = t
    return dedup


def mix_sfx_into_master(
    master_wav: Path,
    sfx_events: list[dict[str, Any]],
    out_wav: Path,
    cue_sheet_path: Path | None = None,
    target_lufs: float = -14.0,
) -> dict[str, Any]:
    """
    Sample-accurately mixes Micro-SFX cues into master_wav (48kHz stereo) and applies
    broadcast loudnorm (-14 LUFS / -1.0 dBTP) with zero clipping.
    """
    lib = ensure_sfx_library()
    # Ensure input is 48kHz stereo PCM WAV via FFmpeg if needed
    tmp_in = out_wav.with_suffix(".in48k.wav")
    subprocess.run(
        [FFMPEG, "-y", "-v", "error", "-i", str(master_wav), "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", str(tmp_in)],
        check=True,
    )
    mix = _load_wav_float(tmp_in)
    tmp_in.unlink(missing_ok=True)
    total_samples = len(mix)
    applied: list[dict[str, Any]] = []

    for ev in sfx_events:
        name = ev["sfx"]
        if name not in lib:
            continue
        t = float(ev["t"])
        start = int(round(t * SR))
        if start < 0 or start >= total_samples:
            continue
        gain_db = float(ev.get("gain_db", DEFAULT_GAIN_DB.get(name, -19.0)))
        gain = 10.0 ** (gain_db / 20.0)
        sfx_arr = _load_wav_float(lib[name]) * gain
        end = min(total_samples, start + len(sfx_arr))
        mix[start:end] += sfx_arr[: end - start]
        applied.append({"t": round(t, 3), "sfx": name, "gain_db": gain_db, "source": ev.get("source", "manual")})

    # Gentle safety limiter before loudnorm
    mix = np.tanh(mix * 1.05) / np.tanh(1.05)
    tmp_raw = out_wav.with_suffix(".pre_ln.wav")
    _write_wav_stereo(tmp_raw, mix)

    # Single-pass broadcast loudnorm targeting -14 LUFS / -1.0 dBTP
    subprocess.run(
        [
            FFMPEG, "-y", "-v", "error",
            "-i", str(tmp_raw),
            "-af", f"loudnorm=I={target_lufs}:TP=-1.0:LRA=7.0:linear=true",
            "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le",
            str(out_wav),
        ],
        check=True,
    )
    tmp_raw.unlink(missing_ok=True)

    # Verify loudness via ebur128
    eb = subprocess.run(
        [FFMPEG, "-i", str(out_wav), "-filter_complex", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    lufs_val, peak_val = None, None
    for ln in eb.stderr.splitlines():
        s = ln.strip()
        if s.startswith("I:"):
            lufs_val = s.split()[1]
        elif s.startswith("Peak:"):
            peak_val = s.split()[1]

    report = {
        "out_wav": str(out_wav),
        "duration_s": round(total_samples / SR, 2),
        "sfx_count": len(applied),
        "lufs": lufs_val,
        "true_peak_dbfs": peak_val,
        "cues": applied,
    }
    if cue_sheet_path:
        cue_sheet_path.parent.mkdir(parents=True, exist_ok=True)
        cue_sheet_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    libs = ensure_sfx_library(force=True)
    print(f"SFX Library generated ({len(libs)} assets) in {SFX_CACHE_DIR}:")
    for k, p in libs.items():
        print(f"  - {k}: {p.stat().st_size // 1024} KB")
