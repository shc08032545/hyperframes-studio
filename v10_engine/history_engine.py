#!/usr/bin/env python3
"""
HyperFrames Studio v10.0 — System #7: Dedicated Historical Documentary Engine (ระบบทำเรื่องประวัติศาสตร์)
Built specifically for Thai & World History storytelling (สุโขทัย, อยุธยา, ธนบุรี, รัตนโกสินทร์, สงครามโลก, อารยธรรมโบราณ):
  1. Thai & World Calendar Synchronizer (`พ.ศ. ↔ ค.ศ.` + Auto-Era/Dynasty Classifier + zero date mismatch!)
  2. Animated Chronology Scrubber Builder (`chronology` keyframes synced to camera beats)
  3. 2.5D Archival Portrait / Temple Mural Parallax Layer Separator (OpenCV GrabCut foreground + inpainted background)
     -> transforms static historical paintings/photos into genuine Netflix/Vox 2.5D depth push-ins!
  4. Historical Story Structure Blueprints (Chronicle Mystery / Turning Point / Forgotten Figure / Ancient Tech)
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import cv2
import numpy as np

# Verified Thai historical eras (Buddhist Era, inclusive)
THAI_ERAS: list[tuple[int, int, str]] = [
    (1100, 1780, "ยุคทวารวดี–ลพบุรี"),
    (1781, 1892, "สมัยกรุงสุโขทัย"),
    (1893, 2112, "สมัยอยุธยาตอนต้น"),
    (2113, 2231, "สมัยอยุธยาตอนกลาง"),
    (2232, 2310, "สมัยอยุธยาตอนปลาย"),
    (2310, 2325, "สมัยกรุงธนบุรี"),
    (2325, 2411, "สมัยรัตนโกสินทร์ตอนต้น (ร.1–ร.4)"),
    (2411, 2475, "สมัยปฏิรูปสยาม (ร.5–ร.7)"),
    (2475, 2490, "ยุคเปลี่ยนแปลงการปกครอง–สงครามโลกครั้งที่ 2"),
    (2491, 2530, "ยุคสงครามเย็นและพัฒนาประเทศ"),
    (2531, 2600, "ยุคร่วมสมัย"),
]


def be_to_ce(year_be: int) -> int:
    return int(year_be) - 543


def ce_to_be(year_ce: int) -> int:
    return int(year_ce) + 543


def classify_thai_era(year_be: int) -> str:
    for lo, hi, label in THAI_ERAS:
        if lo <= year_be <= hi:
            return label
    return "ยุคก่อนประวัติศาสตร์" if year_be < 1100 else "ยุคร่วมสมัย"


def verify_historical_dates(text: str) -> dict[str, Any]:
    """
    Cross-check every พ.ศ. / ค.ศ. pair mentioned in a historical script so mismatched years
    (e.g. writing พ.ศ. 2310 / ค.ศ. 1765 instead of 1767) are caught before TTS!
    """
    issues: list[str] = []
    found: list[dict[str, Any]] = []
    # Check explicit pairs like "พ.ศ. 2310 (ค.ศ. 1767)"
    for m in re.finditer(r"พ\.ศ\.\s*(\d{3,4})\s*[\(\[/\s]+ค\.ศ\.\s*(\d{3,4})", text):
        be, ce = int(m.group(1)), int(m.group(2))
        expected_ce = be - 543
        ok = abs(ce - expected_ce) <= 1  # allow 1-year Thai New Year (April) overlap pre-2484
        found.append({"be": be, "ce": ce, "era": classify_thai_era(be), "ok": ok})
        if not ok:
            issues.append(f"Date mismatch: พ.ศ. {be} should be ค.ศ. {expected_ce} (got ค.ศ. {ce})")

    for m in re.finditer(r"พ\.ศ\.\s*(\d{3,4})", text):
        be = int(m.group(1))
        if not any(f["be"] == be for f in found):
            found.append({"be": be, "ce": be - 543, "era": classify_thai_era(be), "ok": True})

    return {"ok": len(issues) == 0, "dates": found, "issues": issues}


def build_chronology_track(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Build normalized `chronology` keyframes for camera_canvas_25d.py's animated Chronology Scrubber Bar.
    Each event: {"t": 12.5, "year_be": 2310, "era_override": optional}
    """
    track: list[dict[str, Any]] = []
    for ev in sorted(events, key=lambda e: float(e["t"])):
        if "year_be" in ev:
            be = int(ev["year_be"])
            ce = be_to_ce(be)
            era = ev.get("era_override") or classify_thai_era(be)
            year_label = f"พ.ศ. {be}  (ค.ศ. {ce})"
        else:
            ce = int(ev["year_ce"])
            be = ce_to_be(ce)
            era = ev.get("era_override") or (f"คริสต์ศตวรรษที่ {(ce - 1) // 100 + 1}" if ce > 0 else "ยุคโบราณ")
            year_label = f"ค.ศ. {ce}  (พ.ศ. {be})" if ce > 0 else f"{abs(ce)} ปีก่อน ค.ศ."
        track.append({
            "t": round(float(ev["t"]), 2),
            "year_label": year_label,
            "era_label": era,
        })
    return track


def separate_25d_parallax_layers(
    src_image: Path,
    out_bg_jpg: Path,
    out_fg_png: Path,
    width: int = 920,
    height: int = 560,
    sepia_grade: bool = True,
) -> dict[str, Any]:
    """
    Convert any single real historical photo, portrait, or temple mural into genuine 2.5D parallax layers:
      - OpenCV GrabCut isolates the central historical subject into a clean alpha-feathered PNG (`fg_png`)
      - Telea inpainting fills behind the subject + subtle depth-of-field blur creates (`bg_jpg`)
      -> When camera_canvas_25d.py scales FG at 1.15x and BG at 1.09x, the historical subject floats in 3D space!
    """
    im = cv2.imread(str(src_image))
    if im is None:
        raise RuntimeError(f"Cannot read historical image: {src_image}")
    ih, iw = im.shape[:2]
    scale = max(width / iw, height / ih)
    rw, rh = int(round(iw * scale)), int(round(ih * scale))
    res = cv2.resize(im, (rw, rh), interpolation=cv2.INTER_AREA)
    x0, y0 = (rw - width) // 2, (rh - height) // 2
    crop = res[y0:y0 + height, x0:x0 + width]

    if sepia_grade:
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
        sep = np.stack([
            np.clip(gray * 172 + 20, 0, 255),
            np.clip(gray * 198 + 26, 0, 255),
            np.clip(gray * 224 + 34, 0, 255),
        ], axis=2).astype(np.uint8)
        crop = cv2.addWeighted(sep, 0.48, crop, 0.52, 0)

    # GrabCut centered subject window
    mask = np.zeros((height, width), np.uint8)
    rect = (int(width * 0.16), int(height * 0.08), int(width * 0.68), int(height * 0.88))
    bgd = np.zeros((1, 65), np.float64)
    fgd = np.zeros((1, 65), np.float64)
    cv2.grabCut(crop, mask, rect, bgd, fgd, 4, cv2.GC_INIT_WITH_RECT)
    fg_bin = np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)

    # Smooth edges + feather alpha
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    fg_clean = cv2.morphologyEx(fg_bin, cv2.MORPH_CLOSE, kernel)
    fg_alpha = cv2.GaussianBlur(fg_clean, (11, 11), 0)
    fg_ratio = float(np.mean(fg_clean > 128))

    # Build inpainted softly defocused background plate
    inpaint_mask = cv2.dilate(fg_clean, kernel, iterations=2)
    bg_inpainted = cv2.inpaint(crop, inpaint_mask, 7, cv2.INPAINT_TELEA)
    bg_plate = cv2.GaussianBlur(bg_inpainted, (7, 7), 0)

    # Compose FG RGBA
    fg_rgba = cv2.cvtColor(crop, cv2.COLOR_BGR2BGRA)
    fg_rgba[:, :, 3] = fg_alpha

    out_bg_jpg.parent.mkdir(parents=True, exist_ok=True)
    out_fg_png.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_bg_jpg), bg_plate, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
    cv2.imwrite(str(out_fg_png), fg_rgba)
    return {
        "bg_jpg": str(out_bg_jpg),
        "fg_png": str(out_fg_png),
        "fg_coverage_pct": round(fg_ratio * 100.0, 1),
        "dims": [width, height],
    }


def make_historical_episode_blueprint(
    title: str,
    era_be: int,
    bgm_mood: str = "chronicle",
    formula: str = "chronicle_mystery",
) -> dict[str, Any]:
    """Return a validated production blueprint for a Thai/World historical short documentary (65-95s)."""
    return {
        "mode": "historical",
        "title": title,
        "anchor_year_be": era_be,
        "anchor_year_ce": be_to_ce(era_be),
        "thai_era": classify_thai_era(era_be),
        "bgm_mood": bgm_mood if bgm_mood in ("chronicle", "epic_history") else "chronicle",
        "formula": formula,
        "recommended_sfx": ["chronicle_bell", "parchment_turn", "quill_scratch", "sub_boom"],
        "visual_pillars": [
            "1. 2.5D Archival Portrait/Mural Parallax (separate_25d_parallax_layers)",
            "2. 3D Antique Parchment Era Map + Animated Route (map_3d_engine theme='antique_parchment')",
            "3. Primary Chronicle / Royal Gazette Evidence Scan + Ink Highlight (forensics_extractor)",
            "4. Then-vs-Now Archival Split Reveal (prepare_before_after_pair)",
            "5. Animated Chronology Scrubber Bar (พ.ศ./ค.ศ.) + Open-Ended Historical Question Ending",
        ],
    }
