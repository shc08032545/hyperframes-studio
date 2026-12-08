#!/usr/bin/env python3
"""
EP.21 Script & Verified Editorial Metadata — HyperFrames Studio v12.1
Topic: โรงไฟฟ้าใต้ดินแห่งเดียวของไทย! แบตเตอรี่น้ำยักษ์ลึก 350 เมตร ใต้ภูเขาเขายายเที่ยง
       (โรงไฟฟ้าลำตะคองชลภาวัฒนา อ.สีคิ้ว จ.นครราชสีมา)
Sources: การไฟฟ้าฝ่ายผลิตแห่งประเทศไทย (กฟผ.), กรมชลประทาน, เอเนอร์ดาต้า (Enerdata).

STRICT AUDIO & SUBTITLE LOCK:
  - 18 lines, 1,120–1,220 pure Thai characters -> natural 1.0x Puck TTS lands cleanly in 85–97s
  - SPOKEN_LINES: 100% pure Thai words — ZERO Arabic digits, ZERO English letters, ZERO ฯ, ZERO punctuation
  - DISPLAY_LINES & CURATED_SUBTITLE_CARDS: 100% Thai copy (clean Arabic numbers allowed, ZERO English letters!)
  - Curated Balanced Subtitle Cards: EVERY card strictly 14–34 chars, 3–6 words, ZERO 1-word orphans,
    ZERO split Thai compound words!
  - Beat Drop 0.34s + riser + sub_boom right before Line 8 ("แบตเตอรี่น้ำยักษ์ 1,000 เมกะวัตต์" reveal)
  - Balanced 2 Perspectives + Pure Open-Ended Question Outro ONLY (ZERO banned comment/like/subscribe CTA!)
"""

from __future__ import annotations

import json
import re
from pathlib import Path

EPISODE_ID = "EP.21"
EPISODE_SLUG = "ep21_lamtakong_underground_power"
TITLE = "โรงไฟฟ้าใต้ดินแห่งเดียวของไทย! แบตเตอรี่น้ำยักษ์ลึก 350 เมตร ใต้ภูเขาเขายายเที่ยง"
KILLER_NUMBERS = ["ลึก 350 เมตร", "1,000 เมกะวัตต์", "10.3 ล้าน ลบ.ม."]
TWIST_LINE_IDX = 8  # 0.34s Beat Drop silence + riser + sub_boom right before the "1,000 เมกะวัตต์ / แบตเตอรี่น้ำยักษ์" reveal

HOOK_A = "ขับรถผ่านเขายายเที่ยงทุกวัน คุณเห็นแค่กังหันลม แต่รู้ไหมใต้ภูเขาลึก 350 เมตร ซ่อนโรงไฟฟ้าใต้ดิน 1,000 เมกะวัตต์!"
HOOK_B = "วันนี้เราจะพามาทำความรู้จักกับโรงไฟฟ้าลำตะคองชลภาวัฒนาที่อำเภอสีคิ้วจังหวัดนครราชสีมากันครับ"

EXPECTED_OPENING = "ขับรถผ่านถนนมิตรภาพอำเภอสีคิ้ว"

# 18 lines, 100% pure Thai spoken script (ZERO Arabic digits, ZERO English letters, ZERO ฯ, ZERO punctuation)
SPOKEN_LINES: list[str] = [
    "ขับรถผ่านถนนมิตรภาพอำเภอสีคิ้ว คุณเห็นแค่กังหันลมสิบสี่ต้นบนเขายายเที่ยง",
    "แต่รู้ไหมใต้ภูเขาลึกสามร้อยห้าสิบเมตร ซ่อนโรงไฟฟ้าใต้ดินแห่งเดียวของไทย",
    "คือโรงไฟฟ้าลำตะคองชลภาวัฒนา นครราชสีมา ของการไฟฟ้าฝ่ายผลิต",
    "เจาะโถงใต้หินกว้างยี่สิบสาม ยาวร้อยเจ็ดสิบห้า สูงสี่สิบเจ็ดเมตร",
    "ใหญ่เท่าตึกสิบห้าชั้น ซ่อนกลางท้องภูเขา",
    "ทำไมต้องขุดภูเขาลึกขนาดนี้ คำตอบอยู่ที่อ่างน้ำยอดเขา",
    "อ่างหินถมยางมะตอย จุสิบจุดสามล้านลูกบาศก์เมตร ผิวน้ำศูนย์จุดสามสี่ตารางกิโลเมตร",
    "แต่ความลับที่ช็อก ที่นี่ไม่ใช่เขื่อนธรรมดา",
    "แต่มันคือแบตเตอรี่น้ำยักษ์ จ่ายไฟเต็มพิกัดหนึ่งพันเมกะวัตต์",
    "กลางคืนไฟเหลือ สูบน้ำลำตะคองขึ้นยอดเขา",
    "กลางวันไฟพีค ปล่อยน้ำดิ่งท่อลึกสามร้อยห้าสิบเมตร",
    "เรื่องจริงคือหมุนกังหันสี่เครื่องละสองร้อยห้าสิบ ส่งไฟสองร้อยสามสิบกิโลโวลต์",
    "แล้วน้ำไหลกลับเขื่อน ไม่เสียสักหยด",
    "เบื้องหลังอนุมัติปีสามเจ็ด เดินเครื่องสี่ห้า พระราชทานนามสุดท้ายรัชกาลที่เก้าปีห้าสอง",
    "จุดเปลี่ยนขยายครบหนึ่งพันเมกะวัตต์ปีหกสอง พ่วงไฮโดรเจนสามร้อยกิโลวัตต์แรกในเอเชีย",
    "ฝั่งหนุนชี้เก็บโซลาร์และลมได้มาก ใช้นานเกินห้าสิบปี",
    "แต่คำถามคือลงทุนสูงพึ่งภูเขาใกล้เขื่อน เช่นเขื่อนจุฬาภรณ์แปดร้อยเมกะวัตต์",
    "ในวันที่ไทยกำลังขยายโซลาร์เซลล์และพลังงานลมมากขึ้น คุณคิดว่าเราควรสร้างแบตเตอรี่น้ำใต้ดินแบบลำตะคองเพิ่มอีก หรือทุ่มงบกับแบตเตอรี่ลิเธียมจะตอบโจทย์กว่ากันครับ",
]

# Curated balanced Thai subtitle cards per spoken line:
# EVERY card strictly 3-6 clean Thai tokens, 14-34 chars, ZERO 1-word orphans, ZERO split compound words, ZERO English!
CURATED_SUBTITLE_CARDS: list[list[list[str]]] = [
    # Line 0
    [
        ["ขับรถผ่าน", "ถนนมิตรภาพ", "อ.สีคิ้ว"],
        ["เห็นกังหันลม", "14 ต้น", "บนเขายายเที่ยง"],
    ],
    # Line 1
    [
        ["แต่รู้ไหม", "ใต้ภูเขาลึก", "350 เมตร"],
        ["โรงไฟฟ้าใต้ดิน", "แห่งเดียว", "ของไทย!"],
    ],
    # Line 2
    [
        ["โรงไฟฟ้า", "ลำตะคอง", "ชลภาวัฒนา"],
        ["จ.นครราชสีมา", "แห่งแรก", "โดย กฟผ."],
    ],
    # Line 3
    [
        ["เจาะโถงใต้หิน", "กว้าง 23", "ยาว 175 ม."],
        ["และสูงถึง", "47 เมตร", "ใต้ภูเขาหิน!"],
    ],
    # Line 4
    [
        ["ใหญ่เทียบเท่า", "ตึกสูง", "15 ชั้น!"],
        ["ซ่อนตัวเงียบ", "กลางท้อง", "ภูเขาทั้งลูก"],
    ],
    # Line 5
    [
        ["ทำไมต้องขุด", "ภูเขาลึก", "ขนาดนี้?"],
        ["คำตอบอยู่บน", "อ่างน้ำ", "เขายายเที่ยง"],
    ],
    # Line 6
    [
        ["อ่างหินถม", "ดาดยางมะตอย", "กันน้ำซึม"],
        ["จุน้ำ 10.3", "ล้าน ลบ.ม.", "บนยอดเขา"],
        ["พื้นที่ผิวน้ำ", "0.34", "ตร.กม."],
    ],
    # Line 7
    [
        ["ความลับที่", "หักมุมจนช็อก", "คืออะไร?"],
        ["ที่นี่ไม่ใช่", "เขื่อนไฟฟ้า", "ธรรมดาเลย"],
    ],
    # Line 8 (TWIST — Beat Drop)
    [
        ["นี่คือ", "แบตเตอรี่น้ำยักษ์", "ใต้ภูเขา!"],
        ["จ่ายไฟเต็ม", "พิกัด 1,000", "เมกะวัตต์!"],
    ],
    # Line 9
    [
        ["กลางคืน", "ช่วงไฟเหลือ", "สูบน้ำขึ้นเขา"],
        ["จากเขื่อน", "ลำตะคอง", "สู่เขายายเที่ยง"],
    ],
    # Line 10
    [
        ["กลางวัน", "ช่วงไฟพีค", "ปล่อยน้ำดิ่งลง"],
        ["ทะลุท่อลึก", "350 เมตร", "ลงใต้ภูเขา!"],
    ],
    # Line 11
    [
        ["หมุนกังหัน", "4 เครื่อง", "เครื่องละ 250"],
        ["จ่ายไฟสายส่ง", "230", "กิโลโวลต์!"],
    ],
    # Line 12
    [
        ["แล้วไหลกลับ", "ลงเขื่อน", "ลำตะคอง"],
        ["ไม่เสียน้ำทิ้ง", "แม้แต่", "หยดเดียว!"],
    ],
    # Line 13
    [
        ["ครม.อนุมัติ", "ปี 2537", "เฟสแรก 2545"],
        ["พระราชทานนาม", "ปี 2552", "สุดท้าย ร.9"],
    ],
    # Line 14
    [
        ["ครบ 1,000", "เมกะวัตต์", "ปี 2562–2563"],
        ["ไฮโดรเจน", "300 กิโลวัตต์", "แรกในเอเชีย"],
    ],
    # Line 15
    [
        ["ฝั่งหนุนชี้", "เก็บโซลาร์", "และลมได้มาก"],
        ["อายุเกิน 50 ปี", "ใช้น้ำ", "หมุนเวียนซ้ำ"],
    ],
    # Line 16
    [
        ["แต่คำถามคือ", "งบลงทุนสูง", "พึ่งภูเขา"],
        ["สร้างเพิ่ม", "ได้จำกัด", "ต้องใกล้เขื่อน"],
        ["เช่นโครงการ", "จุฬาภรณ์", "800 เมกะวัตต์"],
    ],
    # Line 17 (Pure Open-Ended Question Outro — 5 crisp balanced cards!)
    [
        ["ในวันที่ไทย", "ขยายโซลาร์", "และพลังลม"],
        ["คุณคิดว่า", "ควรสร้าง", "แบตเตอรี่น้ำ"],
        ["ใต้ภูเขา", "แบบลำตะคอง", "เพิ่มอีกไหม"],
        ["หรือทุ่มงบ", "แบตเตอรี่ลิเธียม", "ดีกว่า"],
        ["แบบไหนจะ", "ตอบโจทย์ไทย", "มากกว่าครับ?"],
    ],
]

# Derive clean Thai DISPLAY_LINES directly from CURATED_SUBTITLE_CARDS (100% synced, ZERO English letters!)
DISPLAY_LINES: list[str] = [
    " ".join(" ".join(card) for card in cards)
    for cards in CURATED_SUBTITLE_CARDS
]

KARAOKE_TEXTS = DISPLAY_LINES
SPOKEN_THAI_SCRIPT = " ".join(SPOKEN_LINES)

BANNED_OUTRO_PATTERNS = (
    "คอมเมนต์มาเลย",
    "คอมเมนต์มาคุย",
    "คอมเมนต์",
    "คอมเม้น",
    "พิมพ์มาคุย",
    "พิมพ์ใต้คลิป",
    "กดไลก์",
    "กดติดตาม",
    "กดแชร์",
    "มาคุยกัน",
)


def validate_script() -> dict:
    assert 17 <= len(SPOKEN_LINES) <= 19, f"Expected 17-19 spoken lines, got {len(SPOKEN_LINES)}"
    assert len(DISPLAY_LINES) == len(SPOKEN_LINES), "DISPLAY_LINES count mismatch"
    assert len(CURATED_SUBTITLE_CARDS) == len(SPOKEN_LINES), "CURATED_SUBTITLE_CARDS count mismatch"

    bad_spoken = re.findall(r"[0-9A-Za-zฯ.?!…—–\-/\"'%]", SPOKEN_THAI_SCRIPT)
    assert not bad_spoken, f"Forbidden char in SPOKEN_THAI_SCRIPT: {bad_spoken}"

    bad_display = re.findall(r"[A-Za-z]", " ".join(DISPLAY_LINES))
    assert not bad_display, f"English char in DISPLAY_LINES: {bad_display}"

    full_all = SPOKEN_THAI_SCRIPT + " " + " ".join(DISPLAY_LINES)
    for banned in BANNED_OUTRO_PATTERNS:
        assert banned not in full_all, f"Banned outro CTA '{banned}' detected!"

    total_chars = len(SPOKEN_THAI_SCRIPT)
    assert 1120 <= total_chars <= 1220, f"SPOKEN_THAI_SCRIPT length {total_chars} outside 1120-1220!"

    # Validate every curated subtitle card strictly: 14-34 chars, 3-6 words, ZERO English, ZERO 1-word orphans
    card_lengths: list[int] = []
    card_words: list[int] = []
    for li, cards in enumerate(CURATED_SUBTITLE_CARDS):
        assert len(cards) >= 1, f"Line {li} has no cards"
        for ci, tokens in enumerate(cards):
            assert 3 <= len(tokens) <= 6, f"Line {li} Card {ci} has {len(tokens)} words (must be 3-6): {tokens}"
            txt = " ".join(tokens).strip()
            assert not re.search(r"[A-Za-z]", txt), f"English letter in Line {li} Card {ci}: {txt!r}"
            assert 14 <= len(txt) <= 34, (
                f"Line {li} Card {ci} char_count={len(txt)} outside 14-34: {txt!r}"
            )
            card_lengths.append(len(txt))
            card_words.append(len(tokens))

    twist_chars = len(" ".join(SPOKEN_LINES[:TWIST_LINE_IDX]))
    twist_ratio = twist_chars / total_chars
    return {
        "lines": len(SPOKEN_LINES),
        "total_chars": total_chars,
        "twist_line_idx": TWIST_LINE_IDX,
        "twist_char_ratio": round(twist_ratio, 3),
        "killer_numbers": KILLER_NUMBERS,
        "curated_card_count": len(card_lengths),
        "min_card_chars": min(card_lengths),
        "max_card_chars": max(card_lengths),
        "min_card_words": min(card_words),
        "max_card_words": max(card_words),
    }


if __name__ == "__main__":
    import sys

    sys.path.insert(0, "/home/antigravity/shc08032545/hyperframes-studio/v10_engine")
    import retention_physics

    meta = validate_script()
    hook_ab = retention_physics.score_hook_ab(HOOK_A, HOOK_B)
    curve = retention_physics.simulate_retention_curve(SPOKEN_LINES)
    print("[SCRIPT VALID]", json.dumps(meta, ensure_ascii=False))
    print("[HOOK A/B]", json.dumps(hook_ab, ensure_ascii=False))
    print(
        "[RETENTION]",
        json.dumps({k: v for k, v in curve.items() if k != "curve"}, ensure_ascii=False),
    )
    assert hook_ab["hook_a"]["score"] >= 92.0, f"Hook A score too low: {hook_ab['hook_a']['score']}"
    assert curve["has_open_question_ending"] is True
    assert curve["has_banned_outro_cta"] is False
    assert curve["grade"] in ("A", "A+"), f"Retention grade too low: {curve['grade']}"
    assert curve["ok"] is True, f"Retention check failed: {curve['issues']}"

    out_path = Path("/home/antigravity/shc08032545/hyperframes-studio/ep21_lamtakong_underground_power/audio/ep21_script.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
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
        "script_meta": meta,
        "hook_ab": hook_ab,
        "retention_sim": {k: v for k, v in curve.items() if k != "curve"},
    }
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[SAVED] {out_path}")
