#!/usr/bin/env python3
"""
HyperFrames Studio v9.0 — Studio SFX & 4-Mood BGM Library Builder
Builds verified 48kHz stereo WAV assets:
- Real Foley SFX (Mixkit royalty-free downloads + studio physical-modeling fallback)
- 4-Mood Cinematic Documentary BGM beds (mystery, bartalk, tension, reveal)
- 0.8s Channel Signature Intro Stinger (brand_intro.wav)
"""

import json
import math
import os
import subprocess
import urllib.request
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt

ENGINE_DIR = Path(__file__).resolve().parent
SFX_DIR = ENGINE_DIR / "assets" / "sfx"
BGM_DIR = ENGINE_DIR / "assets" / "bgm"
SR = 48000
FFMPEG = "/home/antigravity/.local/bin/ffmpeg"
if not os.path.exists(FFMPEG):
    FFMPEG = "ffmpeg"

# Verified royalty-free Mixkit SFX preview IDs (converted cleanly to 48kHz stereo WAV)
MIXKIT_SFX = {
    "camera_shutter": "https://assets.mixkit.co/active_storage/sfx/1438/1438-preview.mp3",
    "paper_tear": "https://assets.mixkit.co/active_storage/sfx/2380/2380-preview.mp3",
    "stamp_hit": "https://assets.mixkit.co/active_storage/sfx/2568/2568-preview.mp3",
    "whoosh_soft": "https://assets.mixkit.co/active_storage/sfx/2571/2571-preview.mp3",
    "type_tick": "https://assets.mixkit.co/active_storage/sfx/2365/2365-preview.mp3",
}


def write_stereo_wav(path: Path, left: np.ndarray, right: np.ndarray, peak_db: float = -3.0) -> None:
    audio = np.stack([left, right], axis=1).astype(np.float64)
    peak = np.max(np.abs(audio))
    if peak > 1e-9:
        target = 10.0 ** (peak_db / 20.0)
        audio = audio * (target / peak)
    pcm = np.clip(audio * 32767.0, -32767, 32767).astype(np.int16)
    wavfile.write(str(path), SR, pcm)


def bandpass(sig: np.ndarray, low: float, high: float, order: int = 4) -> np.ndarray:
    sos = butter(order, [low / (SR / 2), high / (SR / 2)], btype="bandpass", output="sos")
    return sosfilt(sos, sig)


def lowpass(sig: np.ndarray, cutoff: float, order: int = 4) -> np.ndarray:
    sos = butter(order, cutoff / (SR / 2), btype="lowpass", output="sos")
    return sosfilt(sos, sig)


def highpass(sig: np.ndarray, cutoff: float, order: int = 3) -> np.ndarray:
    sos = butter(order, cutoff / (SR / 2), btype="highpass", output="sos")
    return sosfilt(sos, sig)


def download_and_convert_mixkit(name: str, url: str, out_wav: Path) -> bool:
    tmp_mp3 = out_wav.with_suffix(".mp3")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=12) as resp:
            data = resp.read()
        if len(data) < 2000:
            return False
        tmp_mp3.write_bytes(data)
        subprocess.run(
            [
                FFMPEG, "-y", "-v", "error",
                "-i", str(tmp_mp3),
                "-ar", str(SR), "-ac", "2",
                "-af", "silenceremove=start_periods=1:start_threshold=-45dB:detection=peak,atrim=0:1.6,afade=t=out:st=1.35:d=0.25",
                str(out_wav),
            ],
            check=True,
        )
        tmp_mp3.unlink(missing_ok=True)
        return out_wav.exists() and out_wav.stat().st_size > 12000
    except Exception:
        tmp_mp3.unlink(missing_ok=True)
        return False


def synth_foley_sfx() -> dict[str, str]:
    """Generate/fetch full studio SFX pack in 48kHz stereo WAV."""
    rng = np.random.default_rng(20261128)
    manifest: dict[str, str] = {}

    # 1. Try downloading real Mixkit Foley recordings first
    for name, url in MIXKIT_SFX.items():
        out = SFX_DIR / f"{name}.wav"
        if download_and_convert_mixkit(name, url, out):
            manifest[name] = "mixkit_real"

    # 2. Studio-modeled Foley SFX (guaranteed crisp, tactile editorial textures)
    # Paper Tear (if Mixkit missed)
    if "paper_tear" not in manifest:
        dur = 0.42
        t = np.linspace(0, dur, int(SR * dur), endpoint=False)
        noise = rng.standard_normal(len(t))
        grain_mod = 0.55 + 0.45 * np.sin(2 * np.pi * (42 + 95 * t) * t)
        env = np.exp(-t * 6.5) * np.minimum(1.0, t / 0.012) * grain_mod
        sig = bandpass(noise * env, 1100, 6800, 4) + 0.25 * bandpass(noise * env, 320, 900, 3)
        write_stereo_wav(SFX_DIR / "paper_tear.wav", sig, np.roll(sig, 24), peak_db=-4.0)
        manifest["paper_tear"] = "studio_foley"

    # Tape Rip (masking tape pull — bright crisp zip)
    dur = 0.36
    t = np.linspace(0, dur, int(SR * dur), endpoint=False)
    noise = rng.standard_normal(len(t))
    zipper = 0.6 + 0.4 * np.abs(np.sin(2 * np.pi * (85 + 140 * t) * t))
    env = np.minimum(1.0, t / 0.015) * np.exp(-np.maximum(0, t - 0.14) * 14.0) * zipper
    tape = bandpass(noise * env, 2400, 10500, 4)
    write_stereo_wav(SFX_DIR / "tape_rip.wav", tape, np.roll(tape, 18) * 0.96, peak_db=-5.0)
    manifest["tape_rip"] = "studio_foley"

    # Marker Swipe (physical felt-tip highlighter stroke across paper)
    dur = 0.48
    t = np.linspace(0, dur, int(SR * dur), endpoint=False)
    noise = rng.standard_normal(len(t))
    env = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 0.75
    fibers = bandpass(noise, 1800, 5200, 4) * env
    squeak = 0.08 * np.sin(2 * np.pi * (2450 + 260 * np.sin(2 * np.pi * 6 * t)) * t) * env
    marker = fibers + squeak
    write_stereo_wav(SFX_DIR / "marker_swipe.wav", marker, np.roll(marker, 15) * 0.95, peak_db=-6.0)
    manifest["marker_swipe"] = "studio_foley"

    # Sub-Bass Beat Drop Boom (cinematic documentary punch — clean 90Hz -> 36Hz drop)
    dur = 1.35
    t = np.linspace(0, dur, int(SR * dur), endpoint=False)
    phase = 2 * np.pi * (38.0 * t + (54.0 / 6.5) * (1.0 - np.exp(-6.5 * t)))
    sub = np.sin(phase) * np.exp(-t * 2.4) * np.minimum(1.0, t / 0.008)
    punch = np.sin(2 * np.pi * 135 * t) * np.exp(-t * 26.0) * 0.45
    air = lowpass(rng.standard_normal(len(t)) * np.exp(-t * 14.0), 420, 3) * 0.35
    boom = sub + punch + air
    write_stereo_wav(SFX_DIR / "sub_boom.wav", boom, boom * 0.99, peak_db=-2.0)
    manifest["sub_boom"] = "studio_foley"

    # Tension Riser (1.2s documentary swell leading into Beat Drop)
    dur = 1.25
    t = np.linspace(0, dur, int(SR * dur), endpoint=False)
    prog = (t / dur) ** 2.2
    noise = rng.standard_normal(len(t))
    swell_n = bandpass(noise, 280, 4200, 3) * prog * np.exp(-np.maximum(0, t - 1.18) * 50.0)
    tone = (
        0.35 * np.sin(2 * np.pi * (110 + 220 * prog) * t)
        + 0.20 * np.sin(2 * np.pi * (165 + 330 * prog) * t)
    ) * prog * np.exp(-np.maximum(0, t - 1.18) * 50.0)
    riser_l = swell_n * 0.75 + tone
    riser_r = np.roll(swell_n, 48) * 0.75 + tone
    write_stereo_wav(SFX_DIR / "riser.wav", riser_l, riser_r, peak_db=-4.5)
    manifest["riser"] = "studio_foley"

    # Stamp Hit (rubber stamp thud + crisp desk click, fallback if Mixkit missed)
    if "stamp_hit" not in manifest:
        dur = 0.30
        t = np.linspace(0, dur, int(SR * dur), endpoint=False)
        thud = np.sin(2 * np.pi * (140 * np.exp(-t * 18) + 48) * t) * np.exp(-t * 15)
        snap = bandpass(rng.standard_normal(len(t)) * np.exp(-t * 45), 900, 4200, 3) * 0.65
        st = thud + snap
        write_stereo_wav(SFX_DIR / "stamp_hit.wav", st, st * 0.97, peak_db=-3.0)
        manifest["stamp_hit"] = "studio_foley"

    # Camera Shutter fallback
    if "camera_shutter" not in manifest:
        dur = 0.22
        t = np.linspace(0, dur, int(SR * dur), endpoint=False)
        c1 = np.exp(-((t - 0.012) / 0.004) ** 2)
        c2 = 0.7 * np.exp(-((t - 0.055) / 0.005) ** 2)
        sh = bandpass(rng.standard_normal(len(t)), 1400, 8000, 4) * (c1 + c2)
        write_stereo_wav(SFX_DIR / "camera_shutter.wav", sh, np.roll(sh, 10), peak_db=-4.0)
        manifest["camera_shutter"] = "studio_foley"

    # Type Tick fallback
    if "type_tick" not in manifest:
        dur = 0.12
        t = np.linspace(0, dur, int(SR * dur), endpoint=False)
        tk = bandpass(rng.standard_normal(len(t)) * np.exp(-t * 65), 1800, 7500, 3)
        write_stereo_wav(SFX_DIR / "type_tick.wav", tk, tk * 0.96, peak_db=-5.0)
        manifest["type_tick"] = "studio_foley"

    # Whoosh Soft fallback
    if "whoosh_soft" not in manifest:
        dur = 0.45
        t = np.linspace(0, dur, int(SR * dur), endpoint=False)
        env = np.sin(np.pi * t / dur) ** 1.6
        wh = bandpass(rng.standard_normal(len(t)), 320, 2600, 3) * env
        write_stereo_wav(SFX_DIR / "whoosh_soft.wav", wh, np.roll(wh, 36), peak_db=-6.0)
        manifest["whoosh_soft"] = "studio_foley"

    # Brand Signature Intro Stinger (0.80s warm editorial plucked marimba + low pulse)
    dur = 0.85
    t = np.linspace(0, dur, int(SR * dur), endpoint=False)
    n1 = np.sin(2 * np.pi * 293.66 * t) * np.exp(-t * 6.5)  # D4
    n2_mask = np.maximum(0.0, t - 0.13)
    n2 = (t >= 0.13) * np.sin(2 * np.pi * 440.00 * n2_mask) * np.exp(-n2_mask * 5.8)  # A4
    n3_mask = np.maximum(0.0, t - 0.27)
    n3 = (t >= 0.27) * (
        np.sin(2 * np.pi * 587.33 * n3_mask) + 0.35 * np.sin(2 * np.pi * 880.0 * n3_mask)
    ) * np.exp(-n3_mask * 4.5)  # D5
    sub_b = np.sin(2 * np.pi * 73.42 * t) * np.exp(-t * 4.0) * 0.55
    stinger_l = 0.45 * n1 + 0.42 * n2 + 0.45 * n3 + sub_b
    stinger_r = 0.40 * n1 + 0.46 * n2 + 0.48 * n3 + sub_b
    write_stereo_wav(SFX_DIR / "brand_intro.wav", stinger_l, stinger_r, peak_db=-4.0)
    manifest["brand_intro"] = "channel_signature"

    return manifest


def synth_4mood_bgm(duration_sec: float = 120.0) -> list[str]:
    """Generate 4 distinct, musical, loopable 120s documentary BGM tracks at 48kHz stereo."""
    t = np.linspace(0, duration_sec, int(SR * duration_sec), endpoint=False)
    rng = np.random.default_rng(9090)
    fade = np.minimum(1.0, t / 1.5) * np.minimum(1.0, (duration_sec - t) / 2.0)

    def soft_pluck(times_bpm: float, freqs: list[float], decay: float = 5.5) -> np.ndarray:
        step = 60.0 / times_bpm
        out = np.zeros_like(t)
        total_steps = int(duration_sec / step)
        for i in range(total_steps):
            start = int(i * step * SR)
            length = min(int(step * 1.4 * SR), len(t) - start)
            if length <= 0:
                continue
            lt = np.linspace(0, length / SR, length, endpoint=False)
            f = freqs[i % len(freqs)]
            sig = (np.sin(2 * np.pi * f * lt) + 0.25 * np.sin(4 * np.pi * f * lt)) * np.exp(-lt * decay)
            out[start : start + length] += sig * np.minimum(1.0, lt / 0.008)
        return out

    # 1. MYSTERY (Dark investigative pulse — Fern / Vox style, D minor @ 92 BPM)
    pulse = soft_pluck(184.0, [73.42, 73.42, 87.31, 73.42, 82.41, 73.42, 65.41, 73.42], decay=9.0) * 0.34
    pad_l = (
        0.38 * np.sin(2 * np.pi * 73.42 * t)
        + 0.22 * np.sin(2 * np.pi * 110.0 * t + 0.4)
        + 0.14 * np.sin(2 * np.pi * 174.61 * t)
    ) * (0.78 + 0.22 * np.sin(2 * np.pi * 0.12 * t))
    pad_r = (
        0.36 * np.sin(2 * np.pi * 73.42 * t + 0.1)
        + 0.24 * np.sin(2 * np.pi * 110.0 * t)
        + 0.15 * np.sin(2 * np.pi * 220.0 * t)
    ) * (0.78 + 0.22 * np.cos(2 * np.pi * 0.11 * t))
    tick = soft_pluck(184.0, [146.83, 0, 220.0, 0, 174.61, 0, 130.81, 0], decay=16.0) * 0.12
    write_stereo_wav(BGM_DIR / "bgm_mystery.wav", (pad_l + pulse + tick) * fade, (pad_r + pulse + np.roll(tick, 180)) * fade, peak_db=-6.0)

    # 2. BARTALK (Warm curious lo-fi plucked groove — Johnny Harris / curious story @ 104 BPM)
    bass = soft_pluck(104.0, [110.0, 110.0, 130.81, 98.0, 87.31, 87.31, 98.0, 110.0], decay=4.5) * 0.40
    marimba = soft_pluck(208.0, [220.0, 261.63, 329.63, 261.63, 196.0, 246.94, 293.66, 329.63], decay=8.5) * 0.24
    warm_pad = (
        0.28 * np.sin(2 * np.pi * 110.0 * t)
        + 0.18 * np.sin(2 * np.pi * 164.81 * t)
        + 0.12 * np.sin(2 * np.pi * 246.94 * t)
    ) * (0.85 + 0.15 * np.sin(2 * np.pi * 0.20 * t))
    vinyl = lowpass(rng.standard_normal(len(t)), 900, 2) * 0.015
    write_stereo_wav(
        BGM_DIR / "bgm_bartalk.wav",
        (warm_pad + bass + marimba + vinyl) * fade,
        (warm_pad * 0.96 + bass + np.roll(marimba, 240) + vinyl) * fade,
        peak_db=-6.0,
    )

    # 3. TENSION (Urgent ticking thriller — 116 BPM ostinato)
    ostinato = soft_pluck(232.0, [82.41, 82.41, 98.0, 82.41, 92.5, 82.41, 110.0, 82.41], decay=11.5) * 0.38
    drone = (
        0.42 * np.sin(2 * np.pi * 82.41 * t)
        + 0.24 * np.sin(2 * np.pi * 123.47 * t)
        + 0.16 * np.sin(2 * np.pi * 185.0 * t)
    ) * (0.72 + 0.28 * np.sin(2 * np.pi * 0.25 * t))
    write_stereo_wav(
        BGM_DIR / "bgm_tension.wav",
        (drone + ostinato) * fade,
        (drone * 0.97 + np.roll(ostinato, 140)) * fade,
        peak_db=-6.0,
    )

    # 4. REVEAL (Open inspiring documentary resolution — D major warm swell @ 96 BPM)
    arp = soft_pluck(192.0, [146.83, 220.0, 293.66, 369.99, 293.66, 220.0, 185.0, 220.0], decay=5.5) * 0.28
    maj_pad = (
        0.36 * np.sin(2 * np.pi * 73.42 * t)
        + 0.24 * np.sin(2 * np.pi * 146.83 * t)
        + 0.18 * np.sin(2 * np.pi * 185.00 * t)
        + 0.14 * np.sin(2 * np.pi * 220.00 * t)
    ) * (0.82 + 0.18 * np.sin(2 * np.pi * 0.15 * t))
    write_stereo_wav(
        BGM_DIR / "bgm_reveal.wav",
        (maj_pad + arp) * fade,
        (maj_pad * 0.98 + np.roll(arp, 260)) * fade,
        peak_db=-6.0,
    )

    return ["bgm_mystery.wav", "bgm_bartalk.wav", "bgm_tension.wav", "bgm_reveal.wav"]


def main() -> None:
    SFX_DIR.mkdir(parents=True, exist_ok=True)
    BGM_DIR.mkdir(parents=True, exist_ok=True)
    sfx_manifest = synth_foley_sfx()
    bgm_list = synth_4mood_bgm(120.0)
    summary = {"sfx": sfx_manifest, "bgm": bgm_list, "sample_rate": SR}
    (ENGINE_DIR / "assets" / "sound_library_manifest.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
