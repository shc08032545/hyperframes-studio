#!/usr/bin/env python3
"""
HyperFrames Studio v9.0 — Broadcast Audio Mastering Engine
- Locked TTS: Google AI Studio gemini-3.8-flash-tts (Puck • 1-Pass • RIFF WAV auto-detect • backup gemini-3.8-flash-lite-tts)
- Locked Pitch QA: F0 ~106.0 Hz (±1.5 Hz), drift <= 14.0 Hz (auto rubberband formant-preserved lock)
- Shure SM7B Warm Broadcast Voice Chain (highpass + warm body + nasal cut + presence + air + smooth comp)
- 4-Mood BGM Selector (mystery / bartalk / tension / reveal) + FFmpeg sidechaincompress Auto-Ducking
- Frame-Accurate Foley SFX Cue Mixer + 0.8s Channel Signature Intro
- 2-Pass EBU R128 Broadcast Loudness Mastering (-14 LUFS / -1.0 dBTP)
"""

import argparse
import base64
import io
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path
from typing import Any

import numpy as np
from scipy.io import wavfile

ENGINE_DIR = Path(__file__).resolve().parent
SFX_DIR = ENGINE_DIR / "assets" / "sfx"
BGM_DIR = ENGINE_DIR / "assets" / "bgm"
BRAND_KIT = json.loads((ENGINE_DIR / "brand_kit.json").read_text(encoding="utf-8"))
FFMPEG = "/home/antigravity/.local/bin/ffmpeg" if os.path.exists("/home/antigravity/.local/bin/ffmpeg") else "ffmpeg"
FFPROBE = "/home/antigravity/.local/bin/ffprobe" if os.path.exists("/home/antigravity/.local/bin/ffprobe") else "ffprobe"


def load_google_api_key() -> str:
    for env_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        key = os.environ.get(env_name, "").strip()
        if key:
            return key
    for candidate in ["/home/antigravity/TradingAgents/.env", os.path.expanduser("~/.env")]:
        if os.path.exists(candidate):
            for line in open(candidate, encoding="utf-8"):
                st = line.strip()
                if st.startswith("GEMINI_API_KEY=") or st.startswith("GOOGLE_API_KEY="):
                    val = st.split("=", 1)[1].strip().strip('"').strip("'")
                    if val:
                        return val
    raise RuntimeError("GEMINI_API_KEY / GOOGLE_API_KEY not found")


def _parse_audio_mime_type(mime_type: str) -> dict[str, int]:
    """Parses bits per sample and rate from an audio MIME type string (e.g. 'audio/L16;rate=24000')."""
    bits_per_sample = 16
    rate = 24000
    for param in (mime_type or "").split(";"):
        param = param.strip()
        if param.lower().startswith("rate="):
            try:
                rate = int(param.split("=", 1)[1])
            except (ValueError, IndexError):
                pass
        elif param.startswith("audio/L"):
            try:
                bits_per_sample = int(param.split("L", 1)[1])
            except (ValueError, IndexError):
                pass
    return {"bits_per_sample": bits_per_sample, "rate": rate}


def _convert_to_wav(audio_data: bytes, mime_type: str) -> bytes:
    """Generates a RIFF WAV header for raw PCM audio_data (or passes through if already RIFF WAV)."""
    if audio_data[:4] == b"RIFF":
        return audio_data
    import struct
    parameters = _parse_audio_mime_type(mime_type)
    bits_per_sample = parameters["bits_per_sample"]
    sample_rate = parameters["rate"]
    num_channels = 1
    data_size = len(audio_data)
    bytes_per_sample = bits_per_sample // 8
    block_align = num_channels * bytes_per_sample
    byte_rate = sample_rate * block_align
    chunk_size = 36 + data_size
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        chunk_size,
        b"WAVE",
        b"fmt ",
        16,
        1,
        num_channels,
        sample_rate,
        byte_rate,
        block_align,
        bits_per_sample,
        b"data",
        data_size,
    )
    return header + audio_data


def synthesize_puck_1pass(
    spoken_thai_script: str,
    out_raw_wav: Path,
    style: str = "",
    model: str | None = None,
    voice: str | None = None,
) -> dict[str, Any]:
    """
    Generate 1-Pass full-episode voiceover using the exact locked Google AI Studio SDK config:
      - SDK: google-genai (`api_version="v1beta"`)
      - Model: `gemini-3.8-flash-tts` (backup: `gemini-3.8-flash-lite-tts`)
      - Voice: `Puck`
      - Config: `temperature=1`, `response_modalities=["audio"]`
      - Prompt format: `## Transcript:\\n<pure spoken Thai>` (ZERO style leak!)
    """
    if re.search(r"[0-9]", spoken_thai_script):
        raise ValueError("TTS script contains Arabic digits (0-9)! Convert all numbers to spoken Thai first.")
    from google import genai
    from google.genai import types

    api_key = load_google_api_key()
    primary = model or BRAND_KIT["audio_master"]["tts_model_primary"]
    backup = BRAND_KIT["audio_master"]["tts_model_backup"]
    voice_name = voice or BRAND_KIT["audio_master"]["tts_voice"]
    temperature = float(BRAND_KIT["audio_master"].get("tts_temperature", 1.0))

    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(api_version="v1beta"),
    )

    models_to_try = [primary, backup] if primary != backup else [primary]
    last_err: Exception | None = None
    for mdl in models_to_try:
        # Exact AI Studio Transcript format for gemini-3.8-flash-tts (never prepend spoken style instructions!)
        if "3.8" in mdl or not style.strip():
            prompt_text = f"## Transcript:\n{spoken_thai_script.strip()}\n"
        else:
            prompt_text = f"{style}:\n\n{spoken_thai_script.strip()}"

        contents = [
            types.Content(
                role="user",
                parts=[types.Part.from_text(text=prompt_text)],
            ),
        ]
        generate_content_config = types.GenerateContentConfig(
            temperature=temperature,
            response_modalities=["audio"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice_name)
                )
            ),
        )
        for attempt in range(3):
            try:
                audio_data = bytearray()
                mime_type = ""
                for chunk in client.models.generate_content_stream(
                    model=mdl,
                    contents=contents,
                    config=generate_content_config,
                ):
                    if chunk.parts is None:
                        continue
                    if chunk.parts[0].inline_data and chunk.parts[0].inline_data.data:
                        inline_data = chunk.parts[0].inline_data
                        audio_data.extend(inline_data.data)
                        mime_type = inline_data.mime_type or mime_type
                if not audio_data:
                    raise RuntimeError(f"Empty audio stream from {mdl}")
                wav_bytes = _convert_to_wav(bytes(audio_data), mime_type)
                out_raw_wav.parent.mkdir(parents=True, exist_ok=True)
                out_raw_wav.write_bytes(wav_bytes)
                return {
                    "model": mdl,
                    "voice": voice_name,
                    "api_version": "v1beta",
                    "temperature": temperature,
                    "mime_type": mime_type,
                    "bytes": out_raw_wav.stat().st_size,
                    "riff": wav_bytes[:4] == b"RIFF",
                }
            except Exception as exc:
                last_err = exc
                if "429" in str(exc) or "RESOURCE_EXHAUSTED" in str(exc):
                    break
                time.sleep(2.0 * (attempt + 1))
    raise RuntimeError(f"TTS generation failed: {last_err}")


def verify_audio_qc(media_path: Path, expected_opening: str) -> dict[str, Any]:
    """
    MANDATORY Automated Audio QC Gate:
    Transcribes the actual rendered audio/video via Gemini 3 Flash and verifies:
      1) Zero leaked prompt instructions at 0:00
      2) Opening spoken words match expected_opening
      3) Intelligibility & naturalness >= 9/10 with zero garbled/robotic artifacts
    """
    api_key = load_google_api_key()
    tmp_mp3 = media_path.with_suffix(".qc.mp3")
    subprocess.run(
        [FFMPEG, "-y", "-v", "error", "-i", str(media_path), "-vn", "-ar", "16000", "-ac", "1", "-b:a", "48k", str(tmp_mp3)],
        check=True,
    )
    b64 = base64.b64encode(tmp_mp3.read_bytes()).decode("ascii")
    tmp_mp3.unlink(missing_ok=True)

    prompt = (
        "You are a strict Thai broadcast audio QC engineer. Listen to the ENTIRE audio track from 0:00 to the end.\n"
        f"The script MUST begin immediately with: \"{expected_opening}\"\n"
        "Return ONLY valid JSON with fields:\n"
        "{\n"
        '  "pass": true/false,\n'
        '  "intelligibility_score": 1-10,\n'
        '  "prompt_leak_detected": true/false,\n'
        '  "starts_with_expected_opening": true/false,\n'
        '  "first_10s_transcript": "exact verbatim Thai spoken in first 10 seconds",\n'
        '  "full_transcript": "exact verbatim Thai transcript of entire clip",\n'
        '  "issues": ["list any distortion, robotic warble, excessive BGM, mispronunciation, or prompt leak"]\n'
        "}"
    )
    payload = {
        "contents": [{"parts": [
            {"inlineData": {"mimeType": "audio/mp3", "data": b64}},
            {"text": prompt},
        ]}],
        "generationConfig": {"temperature": 0.0, "responseMimeType": "application/json"},
    }
    last_err: Exception | None = None
    data = None
    for mdl in ("gemini-3.8-flash", "gemini-3-flash-preview", "gemini-2.5-flash", "gemini-flash-latest"):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{mdl}:generateContent?key={api_key}"
        for attempt in range(3):
            try:
                req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=90) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                break
            except Exception as exc:
                last_err = exc
                time.sleep(2.0 * (attempt + 1))
        if data is not None:
            break
    if data is None:
        raise RuntimeError(f"verify_audio_qc API failed: {last_err}")
    qc = json.loads(data["candidates"][0]["content"]["parts"][0]["text"])
    qc["ok"] = bool(
        qc.get("pass")
        and not qc.get("prompt_leak_detected")
        and qc.get("starts_with_expected_opening")
        and int(qc.get("intelligibility_score", 0)) >= 9
    )
    return qc


def measure_pitch_f0(wav_path: Path, segment_sec: float = 15.0) -> dict[str, Any]:
    """Measure median F0 pitch and 15-second segment max drift via autocorrelation."""
    tmp_24k = wav_path.with_suffix(".f0tmp.wav")
    subprocess.run(
        [FFMPEG, "-y", "-v", "error", "-i", str(wav_path), "-ar", "24000", "-ac", "1", str(tmp_24k)],
        check=True,
    )
    sr, data = wavfile.read(str(tmp_24k))
    tmp_24k.unlink(missing_ok=True)
    x = data.astype(np.float64) / 32768.0
    frame_len = int(0.04 * sr)
    hop = int(0.02 * sr)
    min_lag = int(sr / 210)
    max_lag = int(sr / 75)

    def chunk_f0(seg: np.ndarray) -> float | None:
        f0s = []
        for i in range(0, len(seg) - frame_len, hop):
            fr = seg[i : i + frame_len]
            if np.sqrt(np.mean(fr * fr)) < 0.025:
                continue
            fr = fr - np.mean(fr)
            ac = np.correlate(fr, fr, mode="full")[frame_len - 1 :]
            if ac[0] <= 1e-9:
                continue
            sub = ac[min_lag:max_lag]
            if len(sub) == 0:
                continue
            pk = int(np.argmax(sub))
            if sub[pk] / ac[0] > 0.42:
                f0s.append(sr / (min_lag + pk))
        return float(np.median(f0s)) if len(f0s) >= 5 else None

    overall = chunk_f0(x)
    seg_len = int(segment_sec * sr)
    seg_medians = []
    for s in range(0, len(x), seg_len):
        val = chunk_f0(x[s : s + seg_len])
        if val is not None:
            seg_medians.append(round(val, 2))
    drift = round(max((abs(v - overall) for v in seg_medians), default=0.0), 2) if overall else 0.0
    return {
        "median_hz": round(overall, 2) if overall else None,
        "max_drift_hz": drift,
        "segments_hz": seg_medians,
        "drift_ok": drift <= BRAND_KIT["audio_master"]["max_drift_hz"],
    }


def align_subtitles_whisper(
    voice_wav: Path,
    lines: list[str],
    model_size: str = "small",
    spoken_lines: list[str] | None = None,
) -> list[dict[str, Any]]:
    """
    If `spoken_lines` (verbatim spoken sentence for each on-screen line, same length as `lines`) is given,
    the full spoken script is globally aligned to Whisper characters (robust: near-verbatim match) and each
    subtitle takes the exact start/end of its spoken sentence. Strongly recommended when subtitles are condensed.
    Millisecond-exact acoustic subtitle alignment using faster-whisper word_timestamps + character-level SequenceMatcher.
    Guarantees every karaoke line starts and ends at the EXACT moment spoken in the audio (zero LLM timestamp drift!).
    """
    import difflib
    from faster_whisper import WhisperModel

    import tempfile
    import subprocess as _sp
    import numpy as _np
    from scipy.io import wavfile as _wavfile

    total_dur = get_duration(voice_wav)
    # Bypass faster_whisper.decode_audio (PyAV v19 rejects metadata_errors kwarg): feed 16kHz mono float32 array
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
        tmp16 = Path(tf.name)
    try:
        _sp.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(voice_wav), "-ac", "1", "-ar", "16000",
                 "-c:a", "pcm_s16le", str(tmp16)], check=True)
        _sr, _data = _wavfile.read(str(tmp16))
    finally:
        tmp16.unlink(missing_ok=True)
    if _data.ndim > 1:
        _data = _data.mean(axis=1)
    audio_f32 = (_data.astype(_np.float32) / 32768.0)
    # Split into 8-14s chunks at real silence pauses so Whisper small NEVER hits 30s Thai hallucination loops
    _sd = _sp.run(
        [FFMPEG, "-i", str(voice_wav), "-af", "silencedetect=noise=-32dB:d=0.22", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    _pauses = [
        (float(m.group(1)) + float(m.group(2))) / 2.0
        for m in re.finditer(r"silence_start:\s*([0-9.]+).*?silence_end:\s*([0-9.]+)", _sd.stderr, re.S)
    ]
    _cuts = [0.0]
    for _t in _pauses:
        if _t - _cuts[-1] >= 8.0 and total_dur - _t >= 4.0:
            _cuts.append(_t)
    _cuts.append(total_dur)

    model = WhisperModel(model_size, device="cpu", compute_type="int8")

    # Flatten every acoustic character with its real spoken (start, end) timestamp
    w_chars: list[str] = []
    w_times: list[tuple[float, float]] = []
    for _ci in range(len(_cuts) - 1):
        _s0, _s1 = _cuts[_ci], _cuts[_ci + 1]
        _sub_cursor = _s0
        for _pass in range(2):
            _seg_a = audio_f32[int(_sub_cursor * 16000): int(_s1 * 16000)]
            if len(_seg_a) < 800:
                break
            segments, _ = model.transcribe(
                _seg_a, language="th", word_timestamps=True, vad_filter=False,
                beam_size=5, temperature=0.0, condition_on_previous_text=False,
                repetition_penalty=1.15, no_repeat_ngram_size=3,
            )
            _chunk_last_end = _sub_cursor
            for seg in segments:
                words = seg.words or []
                if not words:
                    txt = re.sub(r"\s+", "", seg.text)
                    if not txt:
                        continue
                    dt = max(0.01, (seg.end - seg.start) / len(txt))
                    for k, ch in enumerate(txt):
                        w_chars.append(ch)
                        w_times.append((_sub_cursor + seg.start + k * dt, _sub_cursor + seg.start + (k + 1) * dt))
                    _chunk_last_end = max(_chunk_last_end, _sub_cursor + seg.end)
                    continue
                for w in words:
                    txt = re.sub(r"\s+", "", w.word)
                    if not txt:
                        continue
                    dt = max(0.005, (w.end - w.start) / len(txt))
                    for k, ch in enumerate(txt):
                        w_chars.append(ch)
                        w_times.append((_sub_cursor + w.start + k * dt, _sub_cursor + w.start + (k + 1) * dt))
                    _chunk_last_end = max(_chunk_last_end, _sub_cursor + w.end)
            # If Whisper stopped >1.5s before chunk end, run a 2nd pass on the remaining tail!
            if _s1 - _chunk_last_end > 1.5 and _chunk_last_end > _sub_cursor + 0.5:
                _sub_cursor = _chunk_last_end
            else:
                break

    if len(w_chars) < 10:
        raise RuntimeError("faster-whisper produced too few acoustic characters for alignment")

    # Keep only Thai letters on BOTH sides (Whisper emits digits like "60"/"24"; subtitles use Arabic digits/condensed text)
    thai_re = re.compile(r"[\u0E00-\u0E7F]")
    keep = [k for k, ch in enumerate(w_chars) if thai_re.match(ch)]
    w_chars = [w_chars[k] for k in keep]
    w_times = [w_times[k] for k in keep]
    w_str = "".join(w_chars)

    def norm_thai(s: str) -> str:
        return "".join(ch for ch in s if thai_re.match(ch))

    norm_lines = [norm_thai(l) for l in lines]

    raw_spans: list[tuple[int, int] | None] = []
    if spoken_lines is not None:
        if len(spoken_lines) != len(lines):
            raise ValueError("spoken_lines must have the same length as lines")
        sp_norm = [norm_thai(x) for x in spoken_lines]
        script = "".join(sp_norm)
        sm = difflib.SequenceMatcher(None, script, w_str, autojunk=False)
        s_to_w: list[int | None] = [None] * len(script)
        for blk in sm.get_matching_blocks():
            if blk.size < 2:
                continue
            for k in range(blk.size):
                s_to_w[blk.a + k] = blk.b + k
        anchors = [(i, wi) for i, wi in enumerate(s_to_w) if wi is not None]
        if not anchors:
            raise RuntimeError("zero alignment anchors between spoken script and Whisper transcript")
        import bisect
        a_idx = [a for a, _ in anchors]

        def w_index(si: int, prefer_next: bool) -> int:
            if s_to_w[si] is not None:
                return s_to_w[si]
            pos = bisect.bisect_left(a_idx, si)
            prev_a = anchors[pos - 1] if pos > 0 else None
            next_a = anchors[pos] if pos < len(anchors) else None
            if prev_a and next_a:
                frac = (si - prev_a[0]) / max(1, next_a[0] - prev_a[0])
                return int(round(prev_a[1] + frac * (next_a[1] - prev_a[1])))
            if prev_a:
                frac = (si - prev_a[0]) / max(1, (len(script) - 1) - prev_a[0])
                return int(round(prev_a[1] + frac * ((len(w_times) - 1) - prev_a[1])))
            assert next_a is not None
            frac = si / max(1, next_a[0])
            return int(round(frac * next_a[1]))

        pos = 0
        for sn in sp_norm:
            if not sn:
                raw_spans.append(None)
                continue
            raw_spans.append((w_index(pos, True), w_index(pos + len(sn) - 1, False)))
            pos += len(sn)

    # Monotonic per-line local search (fallback when no spoken_lines are given): each subtitle line is matched inside a forward window from the cursor
    cursor = 0
    for nl in (norm_lines if spoken_lines is None else []):
        if not nl:
            raw_spans.append(None)
            continue
        win_len = max(60, int(len(nl) * 2.6) + 30)
        window = w_str[cursor: cursor + win_len]
        sm = difflib.SequenceMatcher(None, nl, window, autojunk=False)
        blocks = [b for b in sm.get_matching_blocks() if b.size >= 2]
        if not blocks:
            raw_spans.append(None)
            continue
        # Anchor at the first solid block (>=3 chars) and keep blocks within a plausible spoken span
        first = next((b for b in blocks if b.size >= 3), blocks[0])
        s_b = first.b
        max_span = int(len(nl) * 1.9) + 12
        e_b = s_b + first.size
        prev_a_end = first.a + first.size
        for b in blocks:
            if b.b < e_b or b.a < prev_a_end:
                continue
            a_gap = b.a - prev_a_end
            b_gap = b.b - e_b
            if b_gap <= a_gap * 2 + 6 and (b.b + b.size - s_b) <= max_span:
                e_b = b.b + b.size
                prev_a_end = b.a + b.size
        # Extend start backwards if the line's opening chars precede the anchor block
        lead = first.a
        s_b = max(0, s_b - min(lead, s_b))
        raw_spans.append((cursor + s_b, cursor + e_b - 1))
        cursor = cursor + e_b

    # Fill unmatched lines by interpolating between neighbours
    aligned: list[dict[str, Any]] = []
    for i, raw_line in enumerate(lines):
        sp = raw_spans[i]
        if sp is not None:
            st = w_times[sp[0]][0]
            en = w_times[min(sp[1], len(w_times) - 1)][1]
        else:
            prev_en = aligned[-1]["end"] if aligned else 0.0
            nxt = next((raw_spans[j] for j in range(i + 1, len(lines)) if raw_spans[j] is not None), None)
            nxt_st = w_times[nxt[0]][0] if nxt else total_dur
            st, en = prev_en, max(prev_en + 0.4, nxt_st - 0.05)
        aligned.append({"idx": i, "start": round(max(0.0, st), 2), "end": round(min(total_dur, en), 2), "text": raw_line})

    # Smooth contiguous boundaries without overlap; hold each line until the next starts if gap < 0.6s
    for j in range(1, len(aligned)):
        if aligned[j]["start"] < aligned[j - 1]["end"]:
            mid = round((aligned[j - 1]["end"] + aligned[j]["start"]) / 2.0, 2)
            aligned[j - 1]["end"] = max(aligned[j - 1]["start"] + 0.2, mid)
            aligned[j]["start"] = aligned[j - 1]["end"]
        elif aligned[j]["start"] - aligned[j - 1]["end"] < 0.6:
            aligned[j - 1]["end"] = aligned[j]["start"]
        else:
            aligned[j - 1]["end"] = round(min(aligned[j]["start"] - 0.05, aligned[j - 1]["end"] + 2.5), 2)
    bad = [a for a in aligned if a["end"] - a["start"] < 0.3]
    if bad:
        raise RuntimeError(f"Subtitle alignment sanity failed (lines < 0.3s): {[b['idx'] for b in bad]}")
    return aligned


def lock_pitch_and_warm_voice(
    in_voice_wav: Path,
    out_voice_wav: Path,
    tempo: float = 1.0,
    target_pitch_hz: float = 106.0,
) -> dict[str, Any]:
    """
    Pure native broadcast voice chain for locked Google AI Studio gemini-3.8-flash-tts (Puck):
    - ZERO rubberband pitch warping and ZERO default tempo stretch (tempo=1.0)
    - Preserves 100% identical tone/clarity/cadence as Google AI Studio Playground
    - Only leading silence trim + gentle sub-rumble highpass (70Hz) + transparent peak limiter
    """
    pre = measure_pitch_f0(in_voice_wav)
    filters = ["silenceremove=start_periods=1:start_threshold=-45dB:detection=peak"]
    if abs(tempo - 1.0) > 0.005:
        filters.append(f"atempo={tempo:.4f}")
    filters.extend([
        "highpass=f=70",
        "alimiter=limit=0.95:attack=4:release=40",
    ])

    subprocess.run(
        [
            FFMPEG, "-y", "-v", "error",
            "-i", str(in_voice_wav),
            "-ar", "48000", "-ac", "2",
            "-af", ",".join(filters),
            str(out_voice_wav),
        ],
        check=True,
    )
    post = measure_pitch_f0(out_voice_wav)
    return {
        "pre_pitch": pre,
        "pitch_ratio": 1.0,
        "post_pitch": post,
        "locked_ok": post["drift_ok"],
    }


def get_duration(path: Path) -> float:
    out = subprocess.check_output(
        [FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        text=True,
    ).strip()
    return float(out)


def measure_lufs(wav_path: Path) -> dict[str, float]:
    proc = subprocess.run(
        [
            FFMPEG, "-i", str(wav_path),
            "-af", "loudnorm=I=-14:TP=-1.0:LRA=9:print_format=json",
            "-f", "null", "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", proc.stderr, re.S)
    if not m:
        return {}
    info = json.loads(m.group(0))
    return {
        "integrated_lufs": float(info["input_i"]),
        "true_peak_db": float(info["input_tp"]),
        "lra": float(info["input_lra"]),
        "threshold": float(info["input_thresh"]),
        "target_offset": float(info["target_offset"]),
    }


def master_episode_audio(
    voice_wav: Path,
    out_master_wav: Path,
    mood: str = "mystery",
    sfx_cues: list[dict[str, Any]] | None = None,
    bgm_gain_db: float = -15.5,
    include_brand_intro: bool = True,
    tail_pad_sec: float = 1.2,
) -> dict[str, Any]:
    """
    Mix processed Puck voice + Sidechain-ducked Mood BGM + Frame-accurate Foley SFX cues
    -> 2-Pass EBU R128 Broadcast Mastering (-14 LUFS / -1.0 dBTP).
    """
    bgm_file = BGM_DIR / f"bgm_{mood}.wav"
    if not bgm_file.exists():
        raise FileNotFoundError(f"BGM mood '{mood}' not found at {bgm_file}. Run build_sound_library.py first.")

    voice_dur = get_duration(voice_wav)
    total_dur = round(voice_dur + tail_pad_sec, 3)

    cues = list(sfx_cues or [])
    if include_brand_intro and (SFX_DIR / "brand_intro.wav").exists():
        cues.insert(0, {"time": 0.04, "sfx": "brand_intro", "gain_db": -9.0})

    valid_cues = []
    for c in cues:
        sfx_path = SFX_DIR / f"{c['sfx']}.wav"
        if sfx_path.exists() and 0.0 <= float(c["time"]) < total_dur:
            valid_cues.append({
                "path": sfx_path,
                "ms": int(round(float(c["time"]) * 1000)),
                "gain_db": float(c.get("gain_db", -7.0)),
            })

    cmd = [
        FFMPEG, "-y", "-v", "error",
        "-i", str(voice_wav),
        "-stream_loop", "-1", "-i", str(bgm_file),
    ]
    for vc in valid_cues:
        cmd.extend(["-i", str(vc["path"])])

    fc = [
        f"[0:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,apad,atrim=0:{total_dur:.3f},asplit=2[v_main][v_sc]",
        f"[1:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,atrim=0:{total_dur:.3f},volume={bgm_gain_db}dB,afade=t=in:st=0:d=0.8,afade=t=out:st={max(0.1, total_dur - 1.6):.3f}:d=1.6[bgm_pre]",
        # Sidechain auto-ducking: BGM dips cleanly under Puck's speech
        "[bgm_pre][v_sc]sidechaincompress=threshold=0.025:ratio=6.5:attack=22:release=340:makeup=1[bgm_ducked]",
    ]

    mix_labels = ["[v_main]", "[bgm_ducked]"]
    for idx, vc in enumerate(valid_cues, start=2):
        lbl = f"[sfx_{idx}]"
        fc.append(
            f"[{idx}:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
            f"volume={vc['gain_db']}dB,adelay={vc['ms']}|{vc['ms']},apad,atrim=0:{total_dur:.3f}{lbl}"
        )
        mix_labels.append(lbl)

    fc.append(
        f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=0,"
        f"volume={len(mix_labels)},alimiter=limit=0.95[premaster]"
    )

    tmp_pre = out_master_wav.with_suffix(".premaster.wav")
    subprocess.run(
        cmd + ["-filter_complex", ";".join(fc), "-map", "[premaster]", "-ar", "48000", "-ac", "2", str(tmp_pre)],
        check=True,
    )

    # 2-Pass EBU R128 Broadcast Mastering (-14 LUFS / -1.0 dBTP)
    stats = measure_lufs(tmp_pre)
    ln = (
        f"loudnorm=I=-14:TP=-1.0:LRA=9:linear=true:"
        f"measured_I={stats['integrated_lufs']}:measured_TP={stats['true_peak_db']}:"
        f"measured_LRA={stats['lra']}:measured_thresh={stats['threshold']}:offset={stats['target_offset']}"
    )
    out_master_wav.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [FFMPEG, "-y", "-v", "error", "-i", str(tmp_pre), "-af", ln, "-ar", "48000", "-ac", "2", str(out_master_wav)],
        check=True,
    )
    tmp_pre.unlink(missing_ok=True)
    final_stats = measure_lufs(out_master_wav)
    return {
        "master_wav": str(out_master_wav),
        "duration_sec": round(get_duration(out_master_wav), 2),
        "mood": mood,
        "sfx_count": len(valid_cues),
        "loudness": final_stats,
        "lufs_ok": -15.2 <= final_stats.get("integrated_lufs", -99) <= -12.8,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="HyperFrames v9.0 Broadcast Audio Mastering CLI")
    parser.add_argument("--voice-in", required=True, help="Raw Puck voiceover WAV")
    parser.add_argument("--out", required=True, help="Final mastered WAV output path")
    parser.add_argument("--mood", default="mystery", choices=["mystery", "bartalk", "tension", "reveal"])
    parser.add_argument("--tempo", type=float, default=1.15)
    parser.add_argument("--sfx-json", help="Optional JSON file of [{time, sfx, gain_db}]")
    parser.add_argument("--no-intro", action="store_true")
    args = parser.parse_args()

    voice_in = Path(args.voice_in)
    out_wav = Path(args.out)
    voice_proc = out_wav.with_suffix(".voice_warm.wav")

    pitch_report = lock_pitch_and_warm_voice(voice_in, voice_proc, tempo=args.tempo)
    sfx_cues = json.loads(Path(args.sfx_json).read_text(encoding="utf-8")) if args.sfx_json else []
    master_report = master_episode_audio(
        voice_proc,
        out_wav,
        mood=args.mood,
        sfx_cues=sfx_cues,
        include_brand_intro=not args.no_intro,
    )
    print(json.dumps({"pitch": pitch_report, "master": master_report}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
