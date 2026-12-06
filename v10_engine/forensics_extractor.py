#!/usr/bin/env python3
"""
HyperFrames Studio v10.0 — System #6: Primary-Source Document Forensics Engine
Extracts real primary-source documentary proof directly from PDFs (Royal Gazette / ราชกิจจานุเบกษา,
EIA reports, budgets, historical treaties/chronicles) using PyMuPDF:
  - Searches real PDF pages for target Thai/numeric keywords
  - Renders the exact page at 220 DPI and crops cleanly around the evidence paragraph/table
  - Applies tactile archival paper scan finish (subtle warm tone + scan grain, zero fake text!)
  - Outputs normalized `[x, y, w, h]` highlight boxes so camera_canvas_25d.py animates a marker sweep
    directly over the real primary-source text!
  - Also includes a clean Before/After Image Pair normalizer for Satellite / Historical Then-vs-Now wipes.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pymupdf


def _archival_paper_finish(bgr: np.ndarray, sepia_strength: float = 0.28) -> np.ndarray:
    """Give a crisp PDF page render a subtle physical archival paper scan look."""
    rng = np.random.default_rng(7)
    warm = bgr.astype(np.float32)
    # Slight warm newsprint/parchment tint
    warm[:, :, 0] *= (1.0 - 0.10 * sepia_strength)
    warm[:, :, 1] *= (1.0 - 0.03 * sepia_strength)
    warm[:, :, 2] = np.clip(warm[:, :, 2] * (1.0 + 0.03 * sepia_strength), 0, 255)
    noise = rng.normal(0.0, 3.2, warm.shape).astype(np.float32)
    out = np.clip(warm + noise, 0, 255).astype(np.uint8)
    return out


def extract_pdf_evidence(
    pdf_path: Path,
    out_jpg: Path,
    keywords: list[str],
    page_num: int | None = None,
    dpi: int = 220,
    historical_tint: bool = False,
) -> dict[str, Any]:
    """
    Locate keywords inside a real PDF, render that page, crop around the evidence region,
    and return exact normalized highlight boxes `[x, y, w, h]` relative to the cropped image.
    """
    doc = pymupdf.open(str(pdf_path))
    if len(doc) == 0:
        raise RuntimeError(f"Empty PDF: {pdf_path}")

    target_page_idx = (page_num - 1) if page_num is not None else 0
    found_rects: list[pymupdf.Rect] = []
    matched_kw: list[str] = []

    pages_to_scan = [target_page_idx] if page_num is not None else list(range(len(doc)))
    for p_idx in pages_to_scan:
        page = doc[p_idx]
        rects_here: list[pymupdf.Rect] = []
        kws_here: list[str] = []
        for kw in keywords:
            hits = page.search_for(kw)
            if hits:
                rects_here.extend(hits[:3])
                kws_here.append(kw)
        if rects_here:
            target_page_idx = p_idx
            found_rects = rects_here
            matched_kw = kws_here
            break

    page = doc[target_page_idx]
    pr = page.rect
    scale = dpi / 72.0
    pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    bgr = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)

    # Crop tightly around the evidence area with generous editorial breathing room
    if found_rects:
        y0_pt = max(0.0, min(r.y0 for r in found_rects) - pr.height * 0.16)
        y1_pt = min(pr.height, max(r.y1 for r in found_rects) + pr.height * 0.20)
        if (y1_pt - y0_pt) < pr.height * 0.42:
            mid = (y0_pt + y1_pt) / 2.0
            y0_pt = max(0.0, mid - pr.height * 0.24)
            y1_pt = min(pr.height, mid + pr.height * 0.24)
    else:
        y0_pt, y1_pt = 0.0, min(pr.height, pr.height * 0.65)

    cy0, cy1 = int(y0_pt * scale), int(y1_pt * scale)
    crop = bgr[cy0:cy1, :]
    crop = _archival_paper_finish(crop, sepia_strength=0.65 if historical_tint else 0.25)

    ch, cw = crop.shape[:2]
    hl_boxes: list[dict[str, float]] = []
    for r in found_rects:
        rx0 = max(0.0, (r.x0 * scale) / cw)
        ry0 = max(0.0, (r.y0 * scale - cy0) / ch)
        rw = min(1.0 - rx0, ((r.x1 - r.x0) * scale) / cw)
        rh = min(1.0 - ry0, ((r.y1 - r.y0) * scale) / ch)
        if rw > 0.01 and rh > 0.005:
            hl_boxes.append({"x": round(rx0, 4), "y": round(ry0, 4), "w": round(rw, 4), "h": round(rh, 4)})

    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_jpg), crop, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
    doc.close()

    return {
        "evidence_jpg": str(out_jpg),
        "page_number": target_page_idx + 1,
        "matched_keywords": matched_kw,
        "highlight_boxes": hl_boxes,
        "size_kb": round(out_jpg.stat().st_size / 1024.0, 1),
    }


def prepare_before_after_pair(
    past_src: Path,
    now_src: Path,
    out_past_jpg: Path,
    out_now_jpg: Path,
    width: int = 920,
    height: int = 560,
    age_past_photo: bool = True,
) -> dict[str, Any]:
    """Normalize two real photos/satellite captures to identical framing for a Then-vs-Now split wipe."""
    def _fit(src: Path, age: bool) -> np.ndarray:
        im = cv2.imread(str(src))
        if im is None:
            raise RuntimeError(f"Cannot read image: {src}")
        ih, iw = im.shape[:2]
        scale = max(width / iw, height / ih)
        rw, rh = int(round(iw * scale)), int(round(ih * scale))
        res = cv2.resize(im, (rw, rh), interpolation=cv2.INTER_AREA)
        x0 = (rw - width) // 2
        y0 = (rh - height) // 2
        crop = res[y0:y0 + height, x0:x0 + width]
        if age:
            gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
            sepia = np.stack([
                np.clip(gray * 165 + 24, 0, 255),
                np.clip(gray * 195 + 32, 0, 255),
                np.clip(gray * 222 + 38, 0, 255),
            ], axis=2).astype(np.uint8)
            crop = cv2.addWeighted(sepia, 0.72, crop, 0.28, 0)
        return crop

    out_past_jpg.parent.mkdir(parents=True, exist_ok=True)
    out_now_jpg.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_past_jpg), _fit(past_src, age_past_photo), [int(cv2.IMWRITE_JPEG_QUALITY), 88])
    cv2.imwrite(str(out_now_jpg), _fit(now_src, False), [int(cv2.IMWRITE_JPEG_QUALITY), 88])
    return {"past_jpg": str(out_past_jpg), "now_jpg": str(out_now_jpg), "dims": [width, height]}
