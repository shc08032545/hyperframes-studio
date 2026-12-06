#!/usr/bin/env python3
"""
Google AI Studio (Gemini 3.8 Flash TTS) Voiceover + Cinematic Ambient BGM Generator
for HyperFrames Storytelling Projects.

Default locked model: gemini-3.8-flash-tts (backup: gemini-3.8-flash-lite-tts)
Default locked voice: Puck

Usage:
  python3 scripts/google_tts.py --script scenes.json --out ./my_video/assets --voice Puck
"""

import argparse
import base64
import io
import json
import math
import os
import struct
import time
import urllib.request
import wave


def load_google_api_key() -> str:
    for env_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        key = os.environ.get(env_name, "").strip()
        if key:
            return key
    for candidate in [
        "/home/antigravity/TradingAgents/.env",
        os.path.expanduser("~/.env"),
    ]:
        if os.path.exists(candidate):
            for line in open(candidate, encoding="utf-8"):
                st = line.strip()
                if st.startswith("GEMINI_API_KEY=") or st.startswith("GOOGLE_API_KEY="):
                    val = st.split("=", 1)[1].strip().strip('"').strip("'")
                    if val:
                        return val
    raise RuntimeError("GEMINI_API_KEY / GOOGLE_API_KEY not found in environment or ~/.env")


def parse_audio_mime_type(mime_type: str) -> dict[str, int]:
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


def convert_to_wav(audio_data: bytes, mime_type: str) -> bytes:
    if audio_data[:4] == b"RIFF":
        return audio_data
    parameters = parse_audio_mime_type(mime_type)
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


def synthesize_tts(api_key: str, text: str, style: str, voice: str, model: str) -> bytes:
    from google import genai
    from google.genai import types

    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(api_version="v1beta"),
    )
    prompt_text = f"## Transcript:\n{text.strip()}\n" if "3.8" in model or not style.strip() else f"{style}:\n{text.strip()}"
    contents = [
        types.Content(
            role="user",
            parts=[types.Part.from_text(text=prompt_text)],
        ),
    ]
    generate_content_config = types.GenerateContentConfig(
        temperature=1,
        response_modalities=["audio"],
        speech_config=types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice)
            )
        ),
    )
    for attempt in range(4):
        try:
            audio_data = bytearray()
            mime_type = ""
            for chunk in client.models.generate_content_stream(
                model=model,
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
                raise RuntimeError(f"Empty audio stream from {model}")
            return convert_to_wav(bytes(audio_data), mime_type)
        except Exception as exc:
            if attempt == 3:
                raise
            print(f"[retry {attempt + 1}] {exc}")
            time.sleep(2.5 * (attempt + 1))
    raise RuntimeError("Unreachable")


def extract_pcm_from_audio(raw: bytes, default_sr: int = 24000) -> tuple[bytes, int]:
    """Handle both complete RIFF WAV (gemini-3.8-flash-tts) and raw 16-bit mono PCM (legacy 2.5)."""
    if raw[:4] == b"RIFF":
        with wave.open(io.BytesIO(raw), "rb") as wf:
            nch = wf.getnchannels()
            sw = wf.getsampwidth()
            sr = wf.getframerate()
            frames = wf.readframes(wf.getnframes())
            if sw != 2:
                raise ValueError(f"Unsupported WAV sample width: {sw}")
            if nch == 2:
                stereo = struct.unpack(f"<{len(frames) // 2}h", frames)
                mono = [(stereo[i] + stereo[i + 1]) // 2 for i in range(0, len(stereo), 2)]
                frames = struct.pack(f"<{len(mono)}h", *mono)
            return frames, sr
    return raw, default_sr


def trim_and_normalize(raw_audio: bytes, sr: int = 24000, thresh: int = 260) -> tuple[bytes, float, int]:
    raw_pcm, actual_sr = extract_pcm_from_audio(raw_audio, default_sr=sr)
    samples = struct.unpack(f"<{len(raw_pcm) // 2}h", raw_pcm)
    pad = int(0.12 * actual_sr)
    start_i = 0
    for i, val in enumerate(samples):
        if abs(val) > thresh:
            start_i = max(0, i - pad)
            break
    end_i = len(samples)
    for i in range(len(samples) - 1, -1, -1):
        if abs(samples[i]) > thresh:
            end_i = min(len(samples), i + pad)
            break
    trimmed = samples[start_i:end_i]
    peak = max((abs(v) for v in trimmed), default=1)
    gain = min(2.0, (32767 * 0.88) / max(peak, 1))
    normed = [max(-32767, min(32767, int(v * gain))) for v in trimmed]
    return struct.pack(f"<{len(normed)}h", *normed), len(normed) / actual_sr, actual_sr


def generate_bgm(out_path: str, total_dur: float, scene_starts: list[float], hopeful_start: float, sr: int = 24000) -> None:
    n_total = int(total_dur * sr)
    buf = bytearray(n_total * 4)
    for i in range(n_total):
        t = i / sr
        env = min(1.0, t / 1.5) * min(1.0, max(0.0, (total_dur - t) / 2.2))
        hope = max(0.0, min(1.0, (t - hopeful_start) / 2.0))
        lfo = 0.85 + 0.15 * math.sin(2 * math.pi * 0.18 * t)
        dark = (
            0.48 * math.sin(2 * math.pi * 73.42 * t)
            + 0.25 * math.sin(2 * math.pi * 110.0 * t + 0.3)
            + 0.14 * math.sin(2 * math.pi * 174.61 * t)
            + 0.08 * math.sin(2 * math.pi * 220.0 * t)
        )
        bright = (
            0.42 * math.sin(2 * math.pi * 73.42 * t)
            + 0.28 * math.sin(2 * math.pi * 146.83 * t)
            + 0.18 * math.sin(2 * math.pi * 185.00 * t)
            + 0.12 * math.sin(2 * math.pi * 220.00 * t)
            + 0.08 * math.sin(2 * math.pi * 293.66 * t)
        )
        pad = ((1.0 - hope) * dark + hope * bright) * lfo * 0.11
        hit = 0.0
        for st in scene_starts:
            dt = t - st
            if 0.0 <= dt < 0.85:
                freq = 92.0 * math.exp(-dt * 2.2) + 38.0
                hit += math.sin(2 * math.pi * freq * dt) * math.exp(-dt * 4.5) * 0.18
        val_l = max(-32767, min(32767, int((pad + hit) * env * 32767)))
        val_r = max(-32767, min(32767, int((pad * 0.96 + hit) * env * 32767)))
        struct.pack_into("<hh", buf, i * 4, val_l, val_r)
    with wave.open(out_path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(buf)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--script", required=True, help="JSON list of {id, text, style}")
    parser.add_argument("--out", required=True, help="Output assets directory")
    parser.add_argument("--voice", default="Puck", help="Google AI Studio prebuilt voice name (locked default: Puck)")
    parser.add_argument(
        "--model",
        default="gemini-3.8-flash-tts",
        help="Google AI Studio TTS model (locked: gemini-3.8-flash-tts; backup: gemini-3.8-flash-lite-tts)",
    )
    args = parser.parse_args()

    api_key = load_google_api_key()
    os.makedirs(args.out, exist_ok=True)
    scenes = json.load(open(args.script, encoding="utf-8"))
    sr = 24000
    cursor = 0.50
    manifest = []

    for idx, sc in enumerate(scenes):
        raw = synthesize_tts(
            api_key,
            sc["text"],
            sc.get("style", "Speak in Thai with a cinematic documentary narrator tone"),
            args.voice,
            args.model,
        )
        clean_pcm, dur, actual_sr = trim_and_normalize(raw, sr=sr)
        wav_name = f"{sc['id']}_clean.wav"
        with wave.open(os.path.join(args.out, wav_name), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(actual_sr)
            wf.writeframes(clean_pcm)
        gap = 0.55 if idx < len(scenes) - 1 else 1.4
        scene_start = 0.0 if idx == 0 else round(cursor - 0.15, 2)
        next_cursor = cursor + dur + gap
        scene_end = round(next_cursor, 2) if idx == len(scenes) - 1 else round(next_cursor - 0.15, 2)
        manifest.append({
            "id": sc["id"],
            "text": sc["text"],
            "wav": f"assets/{wav_name}",
            "voiceStart": round(cursor, 2),
            "voiceDuration": round(dur, 2),
            "sceneStart": scene_start,
            "sceneEnd": scene_end,
            "sceneDuration": round(scene_end - scene_start, 2),
        })
        print(f"{sc['id']}: {dur:.2f}s | scene=[{scene_start:.2f}..{scene_end:.2f}]")
        cursor = next_cursor
        time.sleep(0.8)

    total = round(cursor, 2)
    generate_bgm(
        os.path.join(args.out, "bgm.wav"),
        total,
        [m["sceneStart"] for m in manifest],
        manifest[-1]["sceneStart"] if manifest else total,
        sr=sr,
    )
    out_json = os.path.join(args.out, "voice_manifest.json")
    json.dump({"totalDuration": total, "scenes": manifest}, open(out_json, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"DONE: total={total}s -> {out_json}")


if __name__ == "__main__":
    main()
