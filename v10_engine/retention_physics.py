#!/usr/bin/env python3
"""
HyperFrames Studio v10.0 — System #5: Retention-Curve Simulator & Open-Loop Physics Engine
Runs BEFORE TTS synthesis so weak pacing, mid-video sag, or boring hooks get caught at zero cost:
  1. 3-Second Window Attention Curve (0..95s) with explicit Drop-Off Risk Map
  2. Open-Loop Chain Validator (flags any >12s stretch without a curiosity gap, twist, or reveal)
  3. Cognitive Load & Max-3-Killer-Numbers Guard (rejects PSA lecture tone & jargon overload)
  4. First-3-Second Hook A/B Scorer (ranks 2 candidate hooks on Curiosity Gap + Concrete Contrast)
"""

from __future__ import annotations

import json
import re
from typing import Any

OPEN_LOOP_CUES = [
    "ทำไม", "แต่ความจริง", "แต่รู้ไหม", "คำถามคือ", "เรื่องจริง", "ช็อก", "ซ่อนอยู่",
    "เบื้องหลัง", "ไม่เคยรู้", "ลับ", "แต่ถ้า", "เกิดอะไรขึ้น", "ใครอยู่เบื้องหลัง",
    "จุดเปลี่ยน", "ความลับ", "หายสาบสูญ", "หักมุม", "?",
]
LECTURE_BANS = [
    "ดังนั้นเราทุกคนควร", "ข้อที่หนึ่ง", "ข้อที่สอง", "ข้อที่สาม",
    "สรุปได้ว่าเราควรช่วยกัน", "ขอเชิญชวนทุกคน", "เพื่อสังคมที่น่าอยู่",
]
NUMBER_RE = re.compile(r"[0-9]+(?:[.,][0-9]+)?%?|เก้าสิบเก้า|สองร้อย|หกสิบ|พันล้าน|ร้อยล้าน|หมื่น|แสน|ล้าน|พ\.ศ\.\s*[0-9]+")


def score_hook_ab(hook_a: str, hook_b: str) -> dict[str, Any]:
    """Compare two opening 3-second hooks on Curiosity Gap, Concrete Contrast, and Immediacy."""
    def _eval(h: str) -> dict[str, Any]:
        score = 50.0
        reasons: list[str] = []
        length = len(h.strip())
        if 35 <= length <= 125:
            score += 15.0
            reasons.append("ความยาว 3 วิแรกพอดีคำ")
        elif length > 160:
            score -= 12.0
            reasons.append("ยาวเกิน 3 วินาทีแรก เสี่ยงคนปัดหนี")
        if any(c in h for c in ("คุณ", "มือถือ", "บ้านคุณ", "ทุกวัน", "เงิน", "ชีวิต")):
            score += 12.0
            reasons.append("ดึงใกล้ตัวคนดูทันที (Immediacy)")
        if any(c in h for c in ("แต่", "ไม่ได้", "ไม่ใช่", "ความลับ", "ซ่อน", "ช็อก", "ทำไม", "?")):
            score += 15.0
            reasons.append("สร้าง Curiosity Gap / Contrast ชัดเจน")
        if NUMBER_RE.search(h):
            score += 8.0
            reasons.append("มีตัวเลข/พ.ศ. ตรึงสายตา")
        return {"text": h, "score": round(min(100.0, score), 1), "reasons": reasons}

    ra, rb = _eval(hook_a), _eval(hook_b)
    winner = "A" if ra["score"] >= rb["score"] else "B"
    return {"winner": winner, "hook_a": ra, "hook_b": rb}


def simulate_retention_curve(
    sentences: list[str],
    est_chars_per_sec: float = 14.5,
) -> dict[str, Any]:
    """
    Simulate 3-second attention curve, Open-Loop continuity, and Cognitive Load across the entire script.
    """
    if not sentences:
        raise ValueError("Empty script sentences")

    # Assign estimated timeline to each sentence
    timeline: list[dict[str, Any]] = []
    t = 0.0
    for idx, s in enumerate(sentences):
        s_clean = s.strip()
        dur = max(1.6, len(s_clean) / est_chars_per_sec)
        has_loop = any(cue in s_clean for cue in OPEN_LOOP_CUES)
        has_num = bool(NUMBER_RE.search(s_clean))
        has_ban = [b for b in LECTURE_BANS if b in s_clean]
        timeline.append({
            "idx": idx,
            "start": round(t, 2),
            "end": round(t + dur, 2),
            "text": s_clean,
            "has_open_loop": has_loop,
            "has_number": has_num,
            "lecture_flags": has_ban,
        })
        t += dur

    total_dur = round(t, 2)
    distinct_numbers = sum(1 for item in timeline if item["has_number"])
    lecture_violations = [item["idx"] for item in timeline if item["lecture_flags"]]

    # Walk 3-second windows and model retention decay vs curiosity boosts
    curve: list[dict[str, Any]] = []
    risk_windows: list[dict[str, Any]] = []
    retention = 100.0
    sec_since_loop = 0.0

    for w_start in range(0, int(total_dur) + 1, 3):
        w_end = min(total_dur, w_start + 3.0)
        active = [x for x in timeline if x["end"] > w_start and x["start"] < w_end]
        loop_hit = any(x["has_open_loop"] for x in active)
        num_hit = any(x["has_number"] for x in active)

        if loop_hit:
            sec_since_loop = 0.0
            decay = 0.7 if w_start < 10 else 0.45
        else:
            sec_since_loop += 3.0
            decay = 2.6 if sec_since_loop > 12.0 else 1.25
        if num_hit:
            decay = max(0.3, decay - 0.35)

        retention = max(18.0, retention - decay)
        danger = sec_since_loop > 12.0 and w_start < total_dur - 6.0
        pt = {
            "window": f"{w_start:02d}-{int(w_end):02d}s",
            "retention_pct": round(retention, 1),
            "sec_since_loop": round(sec_since_loop, 1),
            "danger": danger,
        }
        curve.append(pt)
        if danger:
            risk_windows.append(pt)

    # Check open-question ending (pure open-ended question ONLY — NO cliché "คอมเมนต์มาเลยครับ"!)
    ending_text = " ".join(sentences[-2:])
    has_open_question = any(k in ending_text for k in ("?", "ไหม", "ไหน", "หรือ", "คิดยังไง", "ถ้าเป็นคุณ", "จริงหรือ", "หรือยัง"))
    banned_outro_phrases = ("คอมเมนต์", "คอมเม้น", "พิมพ์ใต้คลิป", "กดไลก์", "กดติดตาม", "มาคุยกัน")
    has_banned_outro_cta = any(k in ending_text for k in banned_outro_phrases)

    issues: list[str] = []
    if total_dur < 52.0 or total_dur > 105.0:
        issues.append(f"Estimated duration {total_dur}s outside target sweet spot 55-100s")
    if len(risk_windows) > 2:
        issues.append(f"Mid-video retention sag risk at {[r['window'] for r in risk_windows]} (>12s without open loop)")
    if lecture_violations:
        issues.append(f"PSA/lecture phrasing detected in sentences {lecture_violations}")
    if not has_open_question:
        issues.append("Missing pure open-ended question at the ending")
    if has_banned_outro_cta:
        issues.append("Banned cliché outro CTA detected — end strictly with a pure open-ended question only (NO 'คอมเมนต์มาเลยครับ')")
    if distinct_numbers > 6:
        issues.append(f"High cognitive load: {distinct_numbers} numeric beats (keep to 2-4 killer numbers!)")

    predicted_completion = round(curve[-1]["retention_pct"], 1) if curve else 0.0
    grade = "A+" if not issues and predicted_completion >= 62 else ("A" if len(issues) <= 1 else "B-")
    return {
        "ok": len(issues) == 0,
        "grade": grade,
        "estimated_duration_sec": total_dur,
        "predicted_completion_pct": predicted_completion,
        "numeric_beats": distinct_numbers,
        "has_open_question_ending": has_open_question,
        "has_banned_outro_cta": has_banned_outro_cta,
        "risk_windows": risk_windows,
        "issues": issues,
        "curve": curve,
    }


if __name__ == "__main__":
    sample = [
        "คุณกำลังดูคลิปนี้อยู่ใช่ไหมครับ",
        "หลายคนคิดว่าเน็ตมือถือมาจากดาวเทียมบนฟ้า แต่ความจริงช็อกกว่านั้นครับ",
        "เพราะ 99% ของอินเทอร์เน็ตข้ามประเทศซ่อนอยู่ใต้ก้นทะเล",
        "แล้วสายพวกนี้ขึ้นฝั่งไทยตรงไหน? คำตอบซ่อนอยู่ตามชายหาดเงียบๆ 4 จุด",
        "แต่รู้ไหมครับว่าศัตรูตัวร้ายที่ทำสายขาดปีละ 200 ครั้งไม่ใช่ฉลามกัด",
        "ถ้าวันหนึ่งสมอเรือเกี่ยวสายขาดพร้อมกันจนเน็ตล่ม 24 ชั่วโมง ชีวิตคุณจะสะดุดเรื่องไหนก่อน?",
    ]
    print(json.dumps(simulate_retention_curve(sample), ensure_ascii=False, indent=2))
