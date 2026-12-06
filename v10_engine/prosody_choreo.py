#!/usr/bin/env python3
"""
HyperFrames Studio v10.0 — System #2: Waveform Prosody & Beat-Synced Choreography Engine
Analyzes the real locked gemini-3.8-flash-tts (Puck) WAV waveform:
  - Computes 20ms-resolution RMS energy envelope + F0 vocal pitch contour (scipy/numpy)
  - Aligns with faster-whisper millisecond subtitle lines (v9_engine/audio_master.py)
  - Detects vocal emphasis spikes (punch words, numbers, dramatic drops)
  - Emits deterministic Choreography Cues (`choreo_manifest.json`):
      * camera_punches (3-frame micro punch-zoom right on stressed syllables)
      * kinetic_words (word-level emphasis tier: normal | punch | shock)
      * auto_sfx (consonant-attack-aligned Foley SFX triggers)
      * dead_air_segments (natural breathing pauses > 0.75s)
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import numpy as np
from scipy.io import wavfile


def _load_mono_float(wav_path: Path) -> tuple[int, np.ndarray]:
    sr, data = wavfile.read(str(wav_path))
    if data.ndim > 1:
        data = data.mean(axis=1)
    if np.issubdtype(data.dtype, np.integer):
        data = data.astype(np.float32) / float(np.iinfo(data.dtype).max)
    else:
        data = data.astype(np.float32)
    return int(sr), data


def extract_prosody_envelope(wav_path: Path, hop_sec: float = 0.02, win_sec: float = 0.05) -> dict[str, Any]:
    """Compute RMS energy (dB), spectral flux onset, and rough F0 pitch envelope at 20ms hop."""
    sr, sig = _load_mono_float(wav_path)
    hop = max(1, int(sr * hop_sec))
    win = max(hop, int(sr * win_sec))
    n_frames = max(1, (len(sig) - win) // hop + 1)

    times = np.zeros(n_frames, dtype=np.float32)
    rms = np.zeros(n_frames, dtype=np.float32)
    f0 = np.zeros(n_frames, dtype=np.float32)

    min_lag = max(1, int(sr / 280.0))
    max_lag = min(win // 2, int(sr / 70.0))

    for i in range(n_frames):
        st = i * hop
        frame = sig[st: st + win]
        times[i] = (st + win * 0.5) / sr
        e = float(np.sqrt(np.mean(frame * frame) + 1e-12))
        rms[i] = e
        if e > 0.02 and max_lag > min_lag:
            centered = frame - np.mean(frame)
            ac = np.correlate(centered, centered, mode="full")[len(centered) - 1:]
            seg = ac[min_lag:max_lag]
            if len(seg) > 0 and ac[0] > 1e-8:
                peak_idx = int(np.argmax(seg))
                if seg[peak_idx] / ac[0] > 0.35:
                    f0[i] = sr / float(min_lag + peak_idx)

    voiced = rms[rms > 0.015]
    rms_med = float(np.median(voiced)) if len(voiced) else 0.05
    rms_std = float(np.std(voiced)) if len(voiced) else 0.02
    f0_voiced = f0[f0 > 0]
    f0_med = float(np.median(f0_voiced)) if len(f0_voiced) else 120.0
    f0_std = float(np.std(f0_voiced)) if len(f0_voiced) else 15.0

    # Composite emphasis z-score (RMS energy spike + pitch jump + positive energy slope)
    rms_z = (rms - rms_med) / max(rms_std, 1e-4)
    f0_z = np.where(f0 > 0, (f0 - f0_med) / max(f0_std, 5.0), 0.0)
    onset = np.maximum(0.0, np.diff(rms_z, prepend=rms_z[0]))
    emphasis = 0.55 * rms_z + 0.25 * f0_z + 0.20 * onset

    # Detect breathing/dead-air pauses > 0.75s
    silent_mask = rms < (rms_med * 0.16)
    pauses: list[dict[str, float]] = []
    in_s = False
    s0 = 0.0
    for i, is_s in enumerate(silent_mask):
        if is_s and not in_s:
            in_s = True
            s0 = float(times[i])
        elif not is_s and in_s:
            in_s = False
            s1 = float(times[i])
            if s1 - s0 >= 0.75:
                pauses.append({"start": round(s0, 2), "end": round(s1, 2), "dur": round(s1 - s0, 2)})

    return {
        "duration_sec": round(len(sig) / sr, 3),
        "hop_sec": hop_sec,
        "rms_median": round(rms_med, 5),
        "f0_median_hz": round(f0_med, 2),
        "times": times,
        "rms": rms,
        "f0": f0,
        "emphasis": emphasis,
        "dead_air_segments": pauses,
    }


def build_choreography(
    wav_path: Path,
    aligned_lines: list[dict[str, Any]],
    mode: str = "investigative",
    min_punch_gap_sec: float = 3.2,
) -> dict[str, Any]:
    """
    Build millisecond-accurate camera punches, kinetic word tiers, and auto-SFX cues
    directly from the speaker's actual vocal energy & pitch contours.
    """
    env = extract_prosody_envelope(wav_path)
    times = env["times"]
    emphasis = env["emphasis"]
    rms = env["rms"]

    num_re = re.compile(r"[0-9%]+|พ\.ศ\.|ค\.ศ\.|ช็อก|ความลับ|ขาด|ล่ม|สงคราม|ลับ|หายสาบสูญ|ปฏิวัติ")
    kinetic_lines: list[dict[str, Any]] = []
    candidate_punches: list[dict[str, Any]] = []

    for line in aligned_lines:
        st = float(line["start"])
        en = float(line["end"])
        text = str(line["text"]).strip()
        tokens = text.split() or [text]
        total_chars = max(1, sum(len(tok) for tok in tokens))
        cur = st
        word_entries: list[dict[str, Any]] = []

        for tok in tokens:
            w_dur = max(0.08, (en - st) * (len(tok) / total_chars))
            w_st = cur
            w_en = min(en, cur + w_dur)
            cur = w_en

            mask = (times >= w_st) & (times <= w_en)
            peak_emp = float(np.max(emphasis[mask])) if np.any(mask) else 0.0
            peak_rms = float(np.max(rms[mask])) if np.any(mask) else 0.0
            is_kw = bool(num_re.search(tok))

            if (is_kw and peak_emp >= 0.45) or peak_emp >= 1.55:
                tier = "shock"
            elif is_kw or peak_emp >= 0.85:
                tier = "punch"
            else:
                tier = "normal"

            # Find exact millisecond of vocal attack inside this word
            if np.any(mask):
                sub_idx = np.where(mask)[0]
                best_i = int(sub_idx[int(np.argmax(emphasis[sub_idx]))])
                attack_t = round(float(times[best_i]), 3)
            else:
                attack_t = round(w_st, 3)

            word_entries.append({
                "word": tok,
                "start": round(w_st, 3),
                "end": round(w_en, 3),
                "attack_t": attack_t,
                "emphasis": round(peak_emp, 3),
                "tier": tier,
            })

            if tier == "shock" or (tier == "punch" and is_kw):
                score = peak_emp + (0.65 if is_kw else 0.0)
                candidate_punches.append({
                    "time": attack_t,
                    "word": tok,
                    "line_idx": line.get("idx", 0),
                    "tier": tier,
                    "score": round(score, 3),
                    "rms": round(peak_rms, 4),
                })

        kinetic_lines.append({
            "idx": line.get("idx", 0),
            "start": round(st, 3),
            "end": round(en, 3),
            "text": text,
            "words": word_entries,
        })

    # Greedy non-maximum suppression so punches feel musical (never frantic/spammy)
    candidate_punches.sort(key=lambda x: x["score"], reverse=True)
    selected_punches: list[dict[str, Any]] = []
    for cand in candidate_punches:
        if cand["time"] < 0.8 or cand["time"] > env["duration_sec"] - 1.5:
            continue
        if all(abs(cand["time"] - p["time"]) >= min_punch_gap_sec for p in selected_punches):
            scale = 1.048 if cand["tier"] == "shock" else 1.030
            selected_punches.append({
                "time": cand["time"],
                "word": cand["word"],
                "line_idx": cand["line_idx"],
                "tier": cand["tier"],
                "scale": scale,
                "attack_sec": 0.10,
                "settle_sec": 0.28,
            })
    selected_punches.sort(key=lambda x: x["time"])

    # Auto-SFX cues synced 40ms before vocal attack (sub-bass/foley never masks consonant attack!)
    sfx_palette = (
        ["chronicle_bell", "parchment_turn", "quill_scratch", "sub_boom"]
        if mode == "historical"
        else ["sub_boom", "stamp_hit", "marker_swipe", "paper_tear"]
    )
    auto_sfx: list[dict[str, Any]] = []
    for idx, p in enumerate(selected_punches[:12]):
        sfx_name = sfx_palette[0] if p["tier"] == "shock" and idx % 2 == 0 else sfx_palette[idx % len(sfx_palette)]
        auto_sfx.append({
            "time": round(max(0.05, p["time"] - 0.04), 3),
            "sfx": sfx_name,
            "gain_db": -10.5 if p["tier"] == "shock" else -12.0,
            "reason_word": p["word"],
        })

    return {
        "duration_sec": env["duration_sec"],
        "mode": mode,
        "f0_median_hz": env["f0_median_hz"],
        "punch_count": len(selected_punches),
        "camera_punches": selected_punches,
        "auto_sfx": auto_sfx,
        "dead_air_segments": env["dead_air_segments"],
        "kinetic_lines": kinetic_lines,
    }


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 3:
        print("Usage: python3 prosody_choreo.py <voice.wav> <audio_manifest.json> [mode]")
        sys.exit(1)
    wav_p = Path(sys.argv[1])
    man = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    m = sys.argv[3] if len(sys.argv) > 3 else "investigative"
    res = build_choreography(wav_p, man["aligned"], mode=m)
    print(json.dumps({
        "duration_sec": res["duration_sec"],
        "f0_median_hz": res["f0_median_hz"],
        "punch_count": res["punch_count"],
        "camera_punches": res["camera_punches"][:8],
        "auto_sfx": res["auto_sfx"][:6],
        "dead_air_segments": res["dead_air_segments"],
    }, ensure_ascii=False, indent=2))
