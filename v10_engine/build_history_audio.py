#!/usr/bin/env python3
"""
HyperFrames Studio v10.0 — Historical Documentary Audio Pack Builder
Synthesizes broadcast 48kHz stereo historical BGM beds + tactile archival Foley SFX
and installs them into v9_engine/assets/ so audio_master.py supports:
  - mood="chronicle" (warm dark bowed cello drone + antique timepiece pulse)
  - mood="epic_history" (deep taiko/war-drum pulse + low brass swell)
  - SFX: quill_scratch, parchment_turn, chronicle_bell
"""

from pathlib import Path
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, filtfilt

SR = 48000
V9_ASSETS = Path("/home/antigravity/shc08032545/hyperframes-studio/v9_engine/assets")
V10_ASSETS = Path("/home/antigravity/shc08032545/hyperframes-studio/v10_engine/assets")


def _lowpass(sig: np.ndarray, cutoff: float, order: int = 4) -> np.ndarray:
    b, a = butter(order, cutoff / (SR / 2.0), btype="low")
    return filtfilt(b, a, sig, axis=0)


def _bandpass(sig: np.ndarray, lo: float, hi: float, order: int = 3) -> np.ndarray:
    b, a = butter(order, [lo / (SR / 2.0), hi / (SR / 2.0)], btype="band")
    return filtfilt(b, a, sig, axis=0)


def _save_stereo_wav(path: Path, stereo: np.ndarray, peak: float = 0.85) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    m = float(np.max(np.abs(stereo))) or 1.0
    norm = np.clip(stereo / m * peak, -0.99, 0.99)
    pcm = (norm * 32767.0).astype(np.int16)
    wavfile.write(str(path), SR, pcm)


def build_bgm_chronicle(duration_sec: float = 125.0) -> np.ndarray:
    """Warm dark historical documentary bed (D minor cello drone + subtle archival clockwork tick)."""
    n = int(duration_sec * SR)
    t = np.linspace(0.0, duration_sec, n, endpoint=False)
    # Slow breathing bowed string harmonics (D2=73.42, A2=110.0, F3=174.61, A3=220.0, C4=261.63)
    vib = 1.0 + 0.0025 * np.sin(2 * np.pi * 4.2 * t)
    swell1 = 0.65 + 0.35 * np.sin(2 * np.pi * 0.055 * t)
    swell2 = 0.55 + 0.45 * np.sin(2 * np.pi * 0.037 * t + 1.4)
    drone = (
        0.44 * np.sin(2 * np.pi * 73.42 * t * vib)
        + 0.24 * np.sin(2 * np.pi * 110.0 * t * vib + 0.2)
        + 0.16 * np.sin(2 * np.pi * 146.83 * t) * swell1
        + 0.11 * np.sin(2 * np.pi * 174.61 * t + 0.7) * swell2
        + 0.07 * np.sin(2 * np.pi * 220.0 * t) * swell1
        + 0.04 * np.sin(2 * np.pi * 261.63 * t) * (0.5 + 0.5 * np.sin(2 * np.pi * 0.025 * t))
    )
    # Gentle wooden harp/lute arpeggio pulse every 2.0s
    arp = np.zeros(n)
    notes = [146.83, 220.0, 261.63, 293.66, 261.63, 220.0, 174.61, 164.81]
    step = 1.5
    for idx in range(int(duration_sec / step)):
        st = int(idx * step * SR)
        ln = min(int(1.8 * SR), n - st)
        if ln <= 10:
            break
        lt = np.linspace(0, ln / SR, ln, endpoint=False)
        freq = notes[idx % len(notes)]
        env = np.exp(-lt * 2.6) * (1.0 - np.exp(-lt * 80.0))
        arp[st:st + ln] += 0.11 * env * (np.sin(2 * np.pi * freq * lt) + 0.3 * np.sin(4 * np.pi * freq * lt))

    # Subtle antique pocket-watch pulse every 0.75s (very soft)
    tick = np.zeros(n)
    rng = np.random.default_rng(42)
    for k in range(int(duration_sec / 0.75)):
        st = int(k * 0.75 * SR)
        ln = min(int(0.025 * SR), n - st)
        if ln <= 5:
            break
        lt = np.linspace(0, ln / SR, ln, endpoint=False)
        env = np.exp(-lt * 160.0)
        tick[st:st + ln] += 0.035 * env * np.sin(2 * np.pi * (1400 if k % 2 == 0 else 1180) * lt)

    bed = _lowpass(drone + arp, 1400.0) + tick
    fade = np.minimum(1.0, t / 2.0) * np.minimum(1.0, np.maximum(0.0, (duration_sec - t) / 2.5))
    # Subtle stereo width via tiny phase shift
    delay = int(0.008 * SR)
    right = np.roll(bed, delay) * 0.96 + 0.002 * rng.standard_normal(n)
    return np.stack([bed * fade, right * fade], axis=1)


def build_bgm_epic_history(duration_sec: float = 125.0) -> np.ndarray:
    """Tense historical turning-point bed (low war-drum heartbeat + dark brass/cello sustain)."""
    n = int(duration_sec * SR)
    t = np.linspace(0.0, duration_sec, n, endpoint=False)
    swell = 0.6 + 0.4 * np.sin(2 * np.pi * 0.06 * t)
    brass = (
        0.46 * np.sin(2 * np.pi * 65.41 * t)   # C2
        + 0.25 * np.sin(2 * np.pi * 98.00 * t)  # G2
        + 0.16 * np.sin(2 * np.pi * 130.81 * t) * swell
        + 0.10 * np.sin(2 * np.pi * 155.56 * t) * swell  # Eb3
        + 0.06 * np.sin(2 * np.pi * 196.00 * t)
    )
    drums = np.zeros(n)
    beat_sec = 0.85
    for b in range(int(duration_sec / beat_sec)):
        st = int(b * beat_sec * SR)
        ln = min(int(0.45 * SR), n - st)
        if ln <= 10:
            break
        lt = np.linspace(0, ln / SR, ln, endpoint=False)
        accent = 1.0 if b % 4 == 0 else (0.55 if b % 2 == 0 else 0.25)
        f = 84.0 * np.exp(-lt * 6.5) + 42.0
        env = np.exp(-lt * 8.0) * (1.0 - np.exp(-lt * 120.0))
        drums[st:st + ln] += 0.24 * accent * env * np.sin(2 * np.pi * f * lt)

    bed = _lowpass(brass + drums, 1100.0)
    fade = np.minimum(1.0, t / 1.8) * np.minimum(1.0, np.maximum(0.0, (duration_sec - t) / 2.2))
    right = np.roll(bed, int(0.011 * SR)) * 0.97
    return np.stack([bed * fade, right * fade], axis=1)


def build_sfx_pack() -> dict[str, np.ndarray]:
    rng = np.random.default_rng(108)
    # 1. chronicle_bell — deep resonant temple/brass chime for era transitions (1.6s)
    n1 = int(1.6 * SR)
    t1 = np.linspace(0, 1.6, n1, endpoint=False)
    bell = (
        0.55 * np.sin(2 * np.pi * 293.66 * t1) * np.exp(-t1 * 2.2)
        + 0.30 * np.sin(2 * np.pi * 587.33 * t1) * np.exp(-t1 * 3.1)
        + 0.18 * np.sin(2 * np.pi * 880.0 * t1) * np.exp(-t1 * 4.5)
        + 0.10 * np.sin(2 * np.pi * 1412.0 * t1) * np.exp(-t1 * 7.0)
    ) * (1.0 - np.exp(-t1 * 220.0))
    bell_st = np.stack([bell, np.roll(bell, int(0.004 * SR)) * 0.95], axis=1)

    # 2. parchment_turn — crisp old-book page flip (0.55s)
    n2 = int(0.55 * SR)
    t2 = np.linspace(0, 0.55, n2, endpoint=False)
    noise2 = _bandpass(rng.standard_normal(n2), 700, 4200)
    env2 = np.sin(np.pi * np.clip(t2 / 0.45, 0, 1)) ** 1.4 * np.exp(-t2 * 3.0)
    parch = noise2 * env2
    parch_st = np.stack([parch, np.roll(parch, int(0.006 * SR)) * 0.9], axis=1)

    # 3. quill_scratch — archival ink pen writing stroke (0.42s)
    n3 = int(0.42 * SR)
    t3 = np.linspace(0, 0.42, n3, endpoint=False)
    noise3 = _bandpass(rng.standard_normal(n3), 1800, 6200)
    burst = (0.5 + 0.5 * np.sin(2 * np.pi * 16.0 * t3)) * np.sin(np.pi * t3 / 0.42)
    quill = noise3 * burst
    quill_st = np.stack([quill, quill * 0.94], axis=1)

    return {
        "chronicle_bell": bell_st,
        "parchment_turn": parch_st,
        "quill_scratch": quill_st,
    }


def main() -> None:
    for root in (V9_ASSETS, V10_ASSETS):
        _save_stereo_wav(root / "bgm" / "bgm_chronicle.wav", build_bgm_chronicle(), peak=0.72)
        _save_stereo_wav(root / "bgm" / "bgm_epic_history.wav", build_bgm_epic_history(), peak=0.72)
        for name, wav in build_sfx_pack().items():
            _save_stereo_wav(root / "sfx" / f"{name}.wav", wav, peak=0.85)
    print("V10 HISTORICAL AUDIO PACK READY (bgm_chronicle, bgm_epic_history, chronicle_bell, parchment_turn, quill_scratch)")


if __name__ == "__main__":
    main()
