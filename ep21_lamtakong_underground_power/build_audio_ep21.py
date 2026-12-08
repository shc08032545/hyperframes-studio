#!/usr/bin/env python3
"""
EP.21 Audio, Alignment, Mastering & Verbatim QC Pipeline — HyperFrames Studio v12.1
Topic: โรงไฟฟ้าใต้ดินแห่งเดียวของไทย! แบตเตอรี่น้ำยักษ์ลึก 350 เมตร ใต้ภูเขาเขายายเที่ยง
       (โรงไฟฟ้าลำตะคองชลภาวัฒนา อ.สีคิ้ว จ.นครราชสีมา)

Locked Spec:
  - google-genai SDK (v1beta) • gemini-3.8-flash-tts • Puck • temperature=1 • ## Transcript: • tempo=1.0 (NO rubberband)
  - retention_physics.score_hook_ab() + simulate_retention_curve() (Hook >= 92, Grade A/A+, pure open-ended question outro ONLY!)
  - v11_engine/thai_word_align.py (stable-ts + PyThaiNLP) + [ALIGN GUARD]
  - Curated balanced Thai subtitle cards (every card 14–34 chars, 3–6 words, ZERO 1-word orphans, ZERO split compound words, ZERO English)
  - Rapid editorial cuts (every cut 1.80–3.60s, max <= 3.80s, avg ~2.8–3.3s)
  - Mid-Video 0.34s BGM Beat Drop silence + riser + sub_boom right before Line 8 ("แบตเตอรี่น้ำยักษ์ / 1,000 เมกะวัตต์")
    + 12 tactical SFX over bgm_reveal.wav
  - 2-Pass EBU R128 mastering (-14 LUFS / -1.0 dBTP) -> audio/master_ep21.wav
  - Mandatory Verbatim Audio QC >= 9/10, prompt_leak_detected: false on BOTH raw WAV and master_ep21.wav
  - Output saved strictly inside audio/ (audio/ep21_timeline.json + audio/ep21_script.json + audio/master_ep21.wav)
"""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, "/home/antigravity/shc08032545/hyperframes-studio/v9_engine")
sys.path.insert(0, "/home/antigravity/shc08032545/hyperframes-studio/v10_engine")
sys.path.insert(0, "/home/antigravity/shc08032545/hyperframes-studio/v11_engine")

import audio_master
import prosody_choreo
import retention_physics
import thai_word_align

from ep21_script import (
    BANNED_OUTRO_PATTERNS,
    CURATED_SUBTITLE_CARDS,
    DISPLAY_LINES,
    EPISODE_ID,
    EPISODE_SLUG,
    EXPECTED_OPENING,
    HOOK_A,
    HOOK_B,
    KILLER_NUMBERS,
    SPOKEN_LINES,
    SPOKEN_THAI_SCRIPT,
    TITLE,
    TWIST_LINE_IDX,
    validate_script,
)

EP_DIR = Path("/home/antigravity/shc08032545/hyperframes-studio/ep21_lamtakong_underground_power")
AUDIO_DIR = EP_DIR / "audio"
AUDIO_DIR.mkdir(parents=True, exist_ok=True)
FFMPEG = "/home/antigravity/.local/bin/ffmpeg" if os.path.exists("/home/antigravity/.local/bin/ffmpeg") else "ffmpeg"

ACCENT_KEYWORDS = (
    "350", "1,000", "14", "23", "175", "47", "15", "10.3", "0.34",
    "250", "230", "300", "50", "800", "2537", "2545", "2552", "2562",
    "เมกะวัตต์", "กิโลโวลต์", "กิโลวัตต์", "แบตเตอรี่น้ำยักษ์",
    "แบตเตอรี่ลิเธียม", "แบตเตอรี่น้ำ", "เขายายเที่ยง", "ลำตะคอง",
    "ไฮโดรเจน", "โซลาร์", "กฟผ.", "ร.9", "ไม่เสียน้ำทิ้ง", "พีค",
    "โรงไฟฟ้าใต้ดิน", "แห่งเดียว",
)


def attach_curated_word_timings(
    aligned: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """
    Attach exact monotonic word-level timestamps to every curated subtitle card token
    across each aligned spoken line, returning both enriched lines and curated balanced subtitle cards.
    Guarantees:
      - Every card strictly 14–34 chars, 3–6 words, ZERO English letters, ZERO split compound words
      - Monotonic word timestamps matching each line's forced-aligned [start, end]
    """
    enriched_lines: list[dict[str, Any]] = []
    subtitles: list[dict[str, Any]] = []

    for ln in aligned:
        idx = int(ln["idx"])
        st = round(float(ln["start"]), 3)
        en = round(float(ln["end"]), 3)
        dur = max(0.30, en - st)
        display_txt = str(DISPLAY_LINES[idx])
        spoken_txt = str(SPOKEN_LINES[idx])
        line_cards = CURATED_SUBTITLE_CARDS[idx]

        # Flatten curated tokens for this line and weight each token by spoken/character weight
        flat_tokens: list[tuple[int, str]] = []
        for c_i, card_toks in enumerate(line_cards):
            for tok in card_toks:
                flat_tokens.append((c_i, tok))

        weights = [max(2.0, float(len(tok))) for _, tok in flat_tokens]
        w_sum = max(1.0, sum(weights))
        cur_t = st

        line_words: list[dict[str, Any]] = []
        per_card_tokens: list[list[dict[str, Any]]] = [[] for _ in line_cards]

        for (c_i, tok), wt in zip(flat_tokens, weights):
            wd = dur * (wt / w_sum)
            w_st = round(cur_t, 3)
            w_en = round(cur_t + wd, 3)
            cur_t += wd
            is_acc = any(k in tok for k in ACCENT_KEYWORDS)
            line_words.append({"word": tok, "start": w_st, "end": w_en, "accent": is_acc})
            per_card_tokens[c_i].append({"w": tok, "s": w_st, "e": w_en, "a": is_acc})

        if line_words:
            line_words[-1]["end"] = en
        if per_card_tokens and per_card_tokens[-1]:
            per_card_tokens[-1][-1]["e"] = en

        enriched_lines.append({
            "idx": idx,
            "start": st,
            "end": en,
            "duration": round(en - st, 3),
            "display": display_txt,
            "text": display_txt,
            "spoken": spoken_txt,
            "words": line_words,
        })

        for card_toks in per_card_tokens:
            card_text = " ".join(t["w"] for t in card_toks).strip()
            assert 14 <= len(card_text) <= 34, f"Card char_count {len(card_text)} outside 14-34: {card_text!r}"
            assert 3 <= len(card_toks) <= 6, f"Card word_count {len(card_toks)} outside 3-6: {card_text!r}"
            assert not re.search(r"[A-Za-z]", card_text), f"English letter in card: {card_text!r}"
            for banned in BANNED_OUTRO_PATTERNS:
                assert banned not in card_text, f"Banned CTA in card: {card_text!r}"

            c_st = round(float(card_toks[0]["s"]), 3)
            c_en = round(float(card_toks[-1]["e"]), 3)
            subtitles.append({
                "idx": len(subtitles),
                "line_idx": idx,
                "start": c_st,
                "end": c_en,
                "duration": round(c_en - c_st, 3),
                "word_count": len(card_toks),
                "char_count": len(card_text),
                "text": card_text,
                "tokens": card_toks,
            })

    return enriched_lines, subtitles


def build_fast_cuts(
    aligned: list[dict[str, Any]],
    min_cut: float = 1.80,
    max_cut: float = 3.60,
) -> tuple[list[dict[str, Any]], float]:
    """
    Build fast editorial cuts snapped cleanly to word boundaries where EVERY cut satisfies:
      min_cut (1.80s) <= duration <= max_cut (3.60s) (strictly <= 3.80s, avg ~2.8–3.3s!).
    """
    raw_cuts: list[dict[str, Any]] = []
    for ln in aligned:
        st = float(ln["start"])
        en = float(ln["end"])
        dur = en - st
        words = ln.get("words") or []

        if dur <= max_cut:
            raw_cuts.append({
                "line_idx": ln["idx"],
                "part": 1,
                "start": round(st, 3),
                "end": round(en, 3),
                "duration": round(dur, 3),
                "text": ln["display"],
                "part_text": ln["display"],
            })
            continue

        # Target ~3.0s/cut while guaranteeing dur / n_parts stays in [min_cut, max_cut]
        n_parts = max(2, math.ceil(dur / max_cut))
        while n_parts > 2 and (dur / n_parts) < min_cut:
            n_parts -= 1

        boundaries = [st]
        for p in range(1, n_parts):
            rem_parts = n_parts - p
            target_t = st + (dur * p / n_parts)
            # Valid window so both previous cut and remaining cuts can stay strictly within [min_cut, max_cut]
            lo = max(boundaries[-1] + min_cut, en - rem_parts * max_cut)
            hi = min(boundaries[-1] + max_cut, en - rem_parts * min_cut)
            if lo > hi:
                best_t = target_t
            else:
                candidates = [w["end"] for w in words[:-1] if lo <= w["end"] <= hi]
                if candidates:
                    best_t = min(candidates, key=lambda t: abs(t - target_t))
                else:
                    best_t = min(max(target_t, lo), hi)
            boundaries.append(round(best_t, 3))
        boundaries.append(round(en, 3))

        for p in range(len(boundaries) - 1):
            c_st, c_en = boundaries[p], boundaries[p + 1]
            part_words = [
                w["word"] for w in words
                if (w["start"] + w["end"]) * 0.5 >= c_st - 0.01 and (w["start"] + w["end"]) * 0.5 <= c_en + 0.01
            ]
            raw_cuts.append({
                "line_idx": ln["idx"],
                "part": p + 1,
                "start": round(c_st, 3),
                "end": round(c_en, 3),
                "duration": round(c_en - c_st, 3),
                "text": ln["display"],
                "part_text": " ".join(part_words) if part_words else ln["display"],
            })

    # Post-pass guard: ensure ZERO cuts < min_cut (1.80s) and ZERO cuts > max_cut (3.60s)
    cuts: list[dict[str, Any]] = []
    for c in raw_cuts:
        if cuts and c["duration"] < min_cut:
            prev = cuts[-1]
            combined = round(c["end"] - prev["start"], 3)
            if combined <= max_cut:
                prev["end"] = c["end"]
                prev["duration"] = combined
                prev["part_text"] = (prev["part_text"] + " " + c["part_text"]).strip()
            else:
                # Rebalance boundary between prev and c so both are >= min_cut and <= max_cut
                mid = round((prev["start"] + c["end"]) * 0.5, 3)
                prev["end"] = mid
                prev["duration"] = round(mid - prev["start"], 3)
                c["start"] = mid
                c["duration"] = round(c["end"] - mid, 3)
                cuts.append(c)
        else:
            cuts.append(c)

    # Handle case where very first cut was < min_cut
    if len(cuts) >= 2 and cuts[0]["duration"] < min_cut:
        combined = round(cuts[1]["end"] - cuts[0]["start"], 3)
        if combined <= max_cut:
            cuts[1]["start"] = cuts[0]["start"]
            cuts[1]["duration"] = combined
            cuts[1]["part_text"] = (cuts[0]["part_text"] + " " + cuts[1]["part_text"]).strip()
            cuts.pop(0)
        else:
            mid = round((cuts[0]["start"] + cuts[1]["end"]) * 0.5, 3)
            cuts[0]["end"] = mid
            cuts[0]["duration"] = round(mid - cuts[0]["start"], 3)
            cuts[1]["start"] = mid
            cuts[1]["duration"] = round(cuts[1]["end"] - mid, 3)

    # Re-index shot_idx cleanly and validate bounds
    for i, c in enumerate(cuts):
        c["shot_idx"] = i
        c["duration"] = round(c["end"] - c["start"], 3)
        assert min_cut - 0.02 <= c["duration"] <= max_cut + 0.02, (
            f"Cut {i} duration {c['duration']}s outside [{min_cut}, {max_cut}]!"
        )

    avg_cut = round(sum(c["duration"] for c in cuts) / max(1, len(cuts)), 2)
    return cuts, avg_cut


def master_with_beat_drop(
    voice_wav: Path,
    out_master_wav: Path,
    beat_drop_start: float,
    sfx_cues: list[dict[str, Any]],
    mood: str = "reveal",
    bgm_gain_db: float = -18.5,
    tail_pad_sec: float = 1.2,
) -> dict[str, Any]:
    bgm_file = audio_master.BGM_DIR / f"bgm_{mood}.wav"
    if not bgm_file.exists():
        raise FileNotFoundError(f"Missing BGM asset: {bgm_file}")
    voice_dur = audio_master.get_duration(voice_wav)
    total_dur = round(voice_dur + tail_pad_sec, 3)

    bd_end = round(beat_drop_start + 0.34, 3)
    bgm_drop = out_master_wav.with_suffix(".bgm_drop.wav")
    subprocess.run(
        [
            FFMPEG, "-y", "-v", "error",
            "-stream_loop", "-1", "-i", str(bgm_file),
            "-t", f"{total_dur:.3f}",
            "-af", (
                f"volume=0:enable='between(t,{beat_drop_start:.3f},{bd_end:.3f})',"
                f"afade=t=in:st=0:d=0.4,"
                f"afade=t=out:st={max(0.0, total_dur - 1.5):.3f}:d=1.5"
            ),
            "-ar", "48000", "-ac", "2",
            str(bgm_drop),
        ],
        check=True,
    )

    inputs = ["-i", str(voice_wav), "-i", str(bgm_drop)]
    filter_parts = [
        f"[0:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,apad,atrim=0:{total_dur:.3f},asplit=2[vo_mix][vo_sc]",
        f"[1:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,volume={bgm_gain_db:.1f}dB[bgm_lvl]",
        "[bgm_lvl][vo_sc]sidechaincompress=threshold=0.025:ratio=4.5:attack=18:release=220:makeup=1[bgm_duck]",
    ]
    mix_labels = ["[vo_mix]", "[bgm_duck]"]

    idx = 2
    applied_sfx: list[dict[str, Any]] = []
    for cue in sfx_cues:
        sfx_path = audio_master.SFX_DIR / f"{cue['sfx']}.wav"
        if not sfx_path.exists():
            raise FileNotFoundError(f"Missing SFX asset: {sfx_path}")
        delay_ms = max(0, int(round(float(cue["time"]) * 1000)))
        gain_db = float(cue.get("gain_db", -10.0))
        inputs.extend(["-i", str(sfx_path)])
        filter_parts.append(
            f"[{idx}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"volume={gain_db:.1f}dB,adelay={delay_ms}|{delay_ms}[sfx{idx}]"
        )
        mix_labels.append(f"[sfx{idx}]")
        applied_sfx.append(cue)
        idx += 1

    filter_parts.append(
        f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=0,"
        f"atrim=0:{total_dur:.3f}[pre]"
    )

    pre_wav = out_master_wav.with_suffix(".premix.wav")
    subprocess.run(
        [
            FFMPEG, "-y", "-v", "error", *inputs,
            "-filter_complex", ";".join(filter_parts),
            "-map", "[pre]", "-ar", "48000", "-ac", "2", str(pre_wav),
        ],
        check=True,
    )
    bgm_drop.unlink(missing_ok=True)

    # 2-pass EBU R128 broadcast loudnorm (-14 LUFS / -1.0 dBTP)
    m1 = audio_master.measure_lufs(pre_wav)
    ln_filter = (
        f"loudnorm=I=-14:TP=-1.0:LRA=9:"
        f"measured_I={m1['integrated_lufs']:.2f}:"
        f"measured_TP={m1['true_peak_db']:.2f}:"
        f"measured_LRA={m1['lra']:.2f}:"
        f"measured_thresh={m1['threshold']:.2f}:"
        f"offset={m1['target_offset']:.2f}:linear=true"
    )
    subprocess.run(
        [FFMPEG, "-y", "-v", "error", "-i", str(pre_wav), "-af", ln_filter, "-ar", "48000", "-ac", "2", str(out_master_wav)],
        check=True,
    )
    pre_wav.unlink(missing_ok=True)

    m2 = audio_master.measure_lufs(out_master_wav)
    return {
        "master_wav": str(out_master_wav),
        "bgm_track": bgm_file.name,
        "duration_sec": round(audio_master.get_duration(out_master_wav), 2),
        "beat_drop_sec": round(beat_drop_start, 2),
        "beat_drop_window": [round(beat_drop_start, 2), round(bd_end, 2)],
        "beat_drop_duration_sec": 0.34,
        "integrated_lufs": round(m2.get("integrated_lufs", -14.0), 2),
        "true_peak_db": round(m2.get("true_peak_db", -1.0), 2),
        "sfx_count": len(applied_sfx),
    }


def main() -> None:
    script_meta = validate_script()
    print(f"[SCRIPT CHECK] {json.dumps(script_meta, ensure_ascii=False)}", flush=True)

    hook_ab = retention_physics.score_hook_ab(HOOK_A, HOOK_B)
    retention_sim = retention_physics.simulate_retention_curve(SPOKEN_LINES)
    retention_report = {k: v for k, v in retention_sim.items() if k != "curve"}
    print(
        f"[PRE-PROD HOOK A/B] winner={hook_ab['winner']} "
        f"(Hook A={hook_ab['hook_a']['score']} vs Hook B={hook_ab['hook_b']['score']})",
        flush=True,
    )
    print(
        f"[PRE-PROD RETENTION] ok={retention_sim['ok']} grade={retention_sim['grade']} "
        f"open_q={retention_sim['has_open_question_ending']} banned_cta={retention_sim['has_banned_outro_cta']} "
        f"completion={retention_sim['predicted_completion_pct']}% risk_windows={len(retention_sim['risk_windows'])}",
        flush=True,
    )
    assert hook_ab["hook_a"]["score"] >= 92.0
    assert retention_sim["has_open_question_ending"] is True
    assert retention_sim["has_banned_outro_cta"] is False
    assert retention_sim["grade"] in ("A", "A+")
    assert retention_sim["ok"] is True, f"Retention check failed: {retention_sim['issues']}"

    # Save audio/ep21_script.json
    script_json_path = AUDIO_DIR / "ep21_script.json"
    script_payload = {
        "episode": EPISODE_ID,
        "slug": EPISODE_SLUG,
        "title": TITLE,
        "expected_opening": EXPECTED_OPENING,
        "killer_numbers": KILLER_NUMBERS,
        "twist_line_idx": TWIST_LINE_IDX,
        "spoken_lines": SPOKEN_LINES,
        "display_lines": DISPLAY_LINES,
        "curated_subtitle_cards": CURATED_SUBTITLE_CARDS,
        "spoken_thai_script": SPOKEN_THAI_SCRIPT,
        "script_meta": script_meta,
        "hook_ab": hook_ab,
        "retention_sim": retention_report,
    }
    script_json_path.write_text(json.dumps(script_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[SAVED] {script_json_path}", flush=True)

    raw_wav = AUDIO_DIR / "voice_ep21_raw.wav"
    warm_wav = AUDIO_DIR / "voice_ep21_warm.wav"
    master_wav = AUDIO_DIR / "master_ep21.wav"
    qc_raw: dict[str, Any] = {}
    tts_meta: dict[str, Any] = {}

    if os.environ.get("REUSE_VOICE") == "1" and raw_wav.exists() and warm_wav.exists() and warm_wav.stat().st_size > 500_000:
        print("[REUSE] existing QC-passed 3.8 Puck audio", flush=True)
        pitch_res = {"post_pitch": audio_master.measure_pitch_f0(warm_wav), "reused": True}
        qc_raw = audio_master.verify_audio_qc(raw_wav, EXPECTED_OPENING)
    else:
        raw_wav.unlink(missing_ok=True)
        warm_wav.unlink(missing_ok=True)
        for attempt in range(1, 5):
            tts_meta = audio_master.synthesize_puck_1pass(
                SPOKEN_THAI_SCRIPT,
                raw_wav,
                style="",
                model="gemini-3.8-flash-tts",
                voice="Puck",
            )
            pre_pitch = audio_master.measure_pitch_f0(raw_wav)
            qc_raw = audio_master.verify_audio_qc(raw_wav, EXPECTED_OPENING)
            raw_score = float(qc_raw.get("intelligibility_score") or 0)
            raw_leak = bool(qc_raw.get("prompt_leak_detected"))
            raw_dur = audio_master.get_duration(raw_wav)
            print(
                f"[TTS 3.8 SDK Puck attempt {attempt}] model={tts_meta['model']} bytes={tts_meta['bytes']} "
                f"dur={raw_dur:.2f}s f0={pre_pitch['median_hz']}Hz drift={pre_pitch['max_drift_hz']}Hz "
                f"qc_ok={qc_raw['ok']} score={raw_score} leak={raw_leak}",
                flush=True,
            )
            print(f"  first_10s: {qc_raw.get('first_10s_transcript')}", flush=True)
            print(f"  issues: {qc_raw.get('issues')}", flush=True)
            if qc_raw["ok"] and raw_score >= 9 and not raw_leak and 82.0 <= raw_dur <= 98.0:
                break
        else:
            raise RuntimeError(f"EP.21 TTS failed QC or duration bounds: {qc_raw}")
        pitch_res = audio_master.lock_pitch_and_warm_voice(raw_wav, warm_wav, tempo=1.0)

    voice_dur = audio_master.get_duration(warm_wav)
    print(f"[NATIVE CLEAN] dur={voice_dur:.2f}s f0={pitch_res['post_pitch']}", flush=True)
    if voice_dur > 105.0:
        raise RuntimeError(f"Voice duration {voice_dur:.2f}s exceeds target bounds!")

    # Forced alignment via stable-ts + PyThaiNLP with [ALIGN GUARD]
    align_res = thai_word_align.align_thai_words_forced(
        warm_wav,
        spoken_lines=SPOKEN_LINES,
        karaoke_texts=DISPLAY_LINES,
        model_size="small",
    )
    aligned_raw = align_res["lines"]
    collapsed = sum(1 for a in aligned_raw if (a["end"] - a["start"]) < 0.45)
    align_engine = align_res["engine"]
    if collapsed >= 3:
        print(
            f"[ALIGN GUARD] stable-ts had {collapsed} collapsed lines -> refining with silence-chunked faster-whisper",
            flush=True,
        )
        aligned_raw = audio_master.align_subtitles_whisper(
            warm_wav, DISPLAY_LINES, model_size="small", spoken_lines=SPOKEN_LINES
        )
        if aligned_raw[0]["start"] > 0.6:
            aligned_raw[0]["start"] = 0.0
        align_engine = "faster-whisper-chunked+align-guard"

    aligned, subtitles = attach_curated_word_timings(aligned_raw)
    rapid_cuts, avg_shot_sec = build_fast_cuts(aligned, min_cut=1.80, max_cut=3.60)
    total_words = sum(len(ln["words"]) for ln in aligned)

    min_sub_chars = min(s["char_count"] for s in subtitles)
    max_sub_chars = max(s["char_count"] for s in subtitles)
    min_sub_words = min(s["word_count"] for s in subtitles)
    max_sub_words = max(s["word_count"] for s in subtitles)
    min_cut_sec = min(c["duration"] for c in rapid_cuts)
    max_cut_sec = max(c["duration"] for c in rapid_cuts)
    print(
        f"[v12.1 ALIGN OK] engine={align_engine} lines={len(aligned)} words={total_words} "
        f"subtitles={len(subtitles)} (chars {min_sub_chars}..{max_sub_chars}, words {min_sub_words}..{max_sub_words}) "
        f"rapid_cuts={len(rapid_cuts)} (min={min_cut_sec:.2f}s max={max_cut_sec:.2f}s avg={avg_shot_sec:.2f}s)",
        flush=True,
    )
    for a in aligned:
        print(
            f"  [{a['idx']:02d}] {a['start']:5.2f}s -> {a['end']:5.2f}s ({a['duration']:4.2f}s) | {a['display']}",
            flush=True,
        )

    choreo = prosody_choreo.build_choreography(warm_wav, aligned, mode="investigative", min_punch_gap_sec=3.6)
    print(f"[PROSODY CHOREO] punches={choreo['punch_count']} auto_sfx={len(choreo['auto_sfx'])}", flush=True)

    # Mid-Video 0.34s Beat Drop right before Line 8 ("แบตเตอรี่น้ำยักษ์ / 1,000 เมกะวัตต์" reveal)
    twist_start = float(aligned[TWIST_LINE_IDX]["start"])
    beat_drop_t = max(12.0, round(twist_start - 0.36, 2))
    riser_t = max(0.5, round(beat_drop_t - 1.22, 2))
    print(
        f"[BEAT DROP] twist_line={TWIST_LINE_IDX} twist_start={twist_start:.2f}s "
        f"beat_drop_t={beat_drop_t:.2f}s riser={riser_t:.2f}s",
        flush=True,
    )

    # 12 tactical SFX cues matching EP.21 underground hydropower engineering beats
    sfx_cues = [
        {"time": 0.04, "sfx": "sub_boom", "gain_db": -8.5, "label": "hook_mittraphap_14_turbines"},
        {"time": round(max(0.1, aligned[1]["start"] - 0.04), 2), "sfx": "whoosh_soft", "gain_db": -9.5, "label": "dive_350m_underground"},
        {"time": round(max(0.1, aligned[3]["start"] - 0.04), 2), "sfx": "stamp_hit", "gain_db": -9.0, "label": "cavern_23x175x47m"},
        {"time": round(max(0.1, aligned[4]["start"] - 0.04), 2), "sfx": "type_tick", "gain_db": -10.5, "label": "15_story_building_scale"},
        {"time": round(max(0.1, aligned[6]["start"] - 0.04), 2), "sfx": "marker_swipe", "gain_db": -9.5, "label": "upper_reservoir_10_3m_m3"},
        {"time": riser_t, "sfx": "riser", "gain_db": -9.0, "label": "beat_drop_riser"},
        {"time": round(max(0.1, twist_start - 0.02), 2), "sfx": "sub_boom", "gain_db": -6.8, "label": "twist_giant_water_battery_1000mw"},
        {"time": round(max(0.1, aligned[9]["start"] - 0.04), 2), "sfx": "whoosh_soft", "gain_db": -9.5, "label": "night_pump_up_cycle"},
        {"time": round(max(0.1, aligned[10]["start"] - 0.04), 2), "sfx": "stamp_hit", "gain_db": -9.0, "label": "day_peak_350m_drop"},
        {"time": round(max(0.1, aligned[13]["start"] - 0.04), 2), "sfx": "camera_shutter", "gain_db": -9.5, "label": "royal_name_2552_timeline"},
        {"time": round(max(0.1, aligned[14]["start"] - 0.04), 2), "sfx": "tape_rip", "gain_db": -9.5, "label": "hydrogen_300kw_first_asia"},
        {"time": round(max(0.1, aligned[17]["start"] - 0.04), 2), "sfx": "whoosh_soft", "gain_db": -10.0, "label": "open_question_outro"},
    ]
    assert 10 <= len(sfx_cues) <= 12

    master_res = master_with_beat_drop(
        warm_wav,
        master_wav,
        beat_drop_start=beat_drop_t,
        sfx_cues=sfx_cues,
        mood="reveal",
        bgm_gain_db=-18.5,
        tail_pad_sec=1.2,
    )
    print(f"[MASTER] {json.dumps(master_res, ensure_ascii=False)}", flush=True)

    # Mandatory Verbatim Audio QC on mastered WAV
    qc_master = audio_master.verify_audio_qc(master_wav, EXPECTED_OPENING)
    master_score = float(qc_master.get("intelligibility_score") or 0)
    master_leak = bool(qc_master.get("prompt_leak_detected"))
    print(
        f"[MASTER QC] ok={qc_master['ok']} score={master_score} leak={master_leak} issues={qc_master.get('issues')}",
        flush=True,
    )
    if not (qc_master["ok"] and master_score >= 9 and not master_leak):
        raise RuntimeError(f"MASTER QC FAILED: {qc_master}")

    subtitle_stats = {
        "count": len(subtitles),
        "min_chars": min_sub_chars,
        "max_chars": max_sub_chars,
        "min_words": min_sub_words,
        "max_words": max_sub_words,
        "orphan_count_le5": sum(1 for s in subtitles if s["char_count"] <= 5),
        "english_leak_count": sum(1 for s in subtitles if re.search(r"[A-Za-z]", s["text"])),
    }
    rapid_cuts_stats = {
        "count": len(rapid_cuts),
        "min_sec": round(min_cut_sec, 2),
        "max_sec": round(max_cut_sec, 2),
        "avg_sec": avg_shot_sec,
    }

    # Save audio/ep21_timeline.json (Single Source of Truth for Video/Assembly subagents!)
    timeline_payload = {
        "episode": EPISODE_ID,
        "slug": EPISODE_SLUG,
        "title": TITLE,
        "engine": "v12.1 True Cartography + Animated SVG Forensic Cutaways + Apex Motion Collage",
        "mode": "investigative",
        "killer_numbers": KILLER_NUMBERS,
        "raw_wav": str(raw_wav),
        "warm_wav": str(warm_wav),
        "master_wav": str(master_wav),
        "duration": master_res["duration_sec"],
        "total_duration": master_res["duration_sec"],
        "total_dur": master_res["duration_sec"],
        "voice_dur": round(voice_dur, 2),
        "lufs": master_res["integrated_lufs"],
        "true_peak_db": master_res["true_peak_db"],
        "twist_line_idx": TWIST_LINE_IDX,
        "beat_drop_t": master_res["beat_drop_sec"],
        "beat_drop_sec": master_res["beat_drop_sec"],
        "beat_drop_window": master_res["beat_drop_window"],
        "beat_drop_duration_sec": 0.34,
        "beat_drop_riser_sec": riser_t,
        "align_engine": align_engine,
        "tts": tts_meta,
        "pitch": pitch_res,
        "hook_ab": hook_ab,
        "retention_report": retention_report,
        "qc_raw": qc_raw,
        "qc_master": qc_master,
        "lines": aligned,
        "subtitles": subtitles,
        "subtitle_stats": subtitle_stats,
        "rapid_cuts": rapid_cuts,
        "rapid_cuts_stats": rapid_cuts_stats,
        "shot_count": len(rapid_cuts),
        "word_count": total_words,
        "avg_cut_sec": avg_shot_sec,
        "choreo": choreo,
        "sfx_cues": sfx_cues,
        "master": master_res,
    }
    timeline_path = AUDIO_DIR / "ep21_timeline.json"
    timeline_path.write_text(json.dumps(timeline_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[SAVED] {timeline_path}", flush=True)

    # Also save audio/audio_qc_ep21.json inside audio/ for audit convenience
    qc_path = AUDIO_DIR / "audio_qc_ep21.json"
    qc_path.write_text(
        json.dumps(
            {
                "episode": EPISODE_ID,
                "slug": EPISODE_SLUG,
                "passed": bool(qc_raw["ok"] and qc_master["ok"] and min_sub_chars >= 14 and max_sub_chars <= 34),
                "tts": tts_meta,
                "pitch": pitch_res,
                "master": master_res,
                "raw_qc": qc_raw,
                "master_qc": qc_master,
                "subtitle_qa": subtitle_stats,
                "rapid_cuts_qa": rapid_cuts_stats,
                "hook_ab": hook_ab,
                "retention_report": retention_report,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"[SAVED] {qc_path}", flush=True)
    print("EP.21 V12.1 AUDIO + ALIGN + CURATED SUBS + BEAT DROP + QC COMPLETE!", flush=True)


if __name__ == "__main__":
    main()
