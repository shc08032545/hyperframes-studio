#!/usr/bin/env python3
"""
HyperFrames Studio v10.0 — System #4: Self-Healing AI Vision Director Gate
Runs BEFORE spending 6 minutes on 30fps render:
  1. Captures multi-timestamp keyframe PNGs via `hyperframes snapshot --at ... --no-end`
  2. Computes deterministic OpenCV Vision Metrics:
       - Frame-to-frame Pixel Motion (flags Dead Zones < 1.5% diff)
       - Face-Occlusion Detector (Haar cascade verifies no face sits under the karaoke bar y=1350..1580)
       - Mobile Subtitle Contrast Check (checks luminance variance & contrast in TikTok safe zone)
  3. Sends stitched contact sheet + metrics to Gemini Vision (`gemini-3-flash-preview` -> fallback `gemini-2.5-flash`)
     for director critique (score 1-10) + structured CSS auto-patch directives
  4. `apply_css_patches()` can inject corrective CSS rules directly into index.html before final render!
"""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Any

import cv2
import numpy as np

sys.path.insert(0, "/home/antigravity/shc08032545/hyperframes-studio/v9_engine")
import audio_master


def capture_keyframes(project_dir: Path, timestamps: list[float], out_dir: Path) -> list[Path]:
    """Capture deterministic Chromium keyframes via `hyperframes snapshot --at ... --no-end`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.png"):
        old.unlink(missing_ok=True)
    at_arg = ",".join(f"{t:.2f}" for t in timestamps)
    env = os.environ.copy()
    env["PATH"] = f"/home/antigravity/.local/bin:{env.get('PATH', '')}"
    subprocess.run(
        ["hyperframes", "snapshot", "--at", at_arg, "--no-end", "-o", str(out_dir)],
        cwd=str(project_dir),
        env=env,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    return sorted(out_dir.glob("*.png"))


def analyze_frames_opencv(frame_paths: list[Path]) -> dict[str, Any]:
    """Deterministic OpenCV visual physics: motion delta, saliency, face occlusion, mobile legibility."""
    imgs = [cv2.imread(str(p)) for p in frame_paths]
    imgs = [im for im in imgs if im is not None]
    if not imgs:
        raise RuntimeError("No readable frames provided to Vision Director QA")

    cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    face_det = cv2.CascadeClassifier(cascade_path) if os.path.exists(cascade_path) else None

    per_frame: list[dict[str, Any]] = []
    dead_zones: list[int] = []
    face_occlusions: list[int] = []
    low_contrast_frames: list[int] = []

    prev_small = None
    for idx, im in enumerate(imgs):
        h, w = im.shape[:2]
        gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
        small = cv2.resize(gray, (270, 480))
        motion_pct = 100.0
        if prev_small is not None:
            diff = np.abs(small.astype(np.float32) - prev_small.astype(np.float32))
            motion_pct = round(float(np.mean(diff > 14.0) * 100.0), 2)
            if motion_pct < 1.5:
                dead_zones.append(idx)
        prev_small = small

        # Saliency edge density in upper visual stage (y: 12%..68%)
        stage = gray[int(h * 0.12): int(h * 0.68), :]
        sobel = cv2.Sobel(stage, cv2.CV_32F, 1, 1, ksize=3)
        saliency = round(float(np.mean(np.abs(sobel))), 2)

        # Subtitle safe-zone contrast check (bottom 410px band = y 70%..82%)
        sub_band = gray[int(h * 0.70): int(h * 0.82), int(w * 0.05): int(w * 0.86)]
        p95 = float(np.percentile(sub_band, 95))
        p10 = float(np.percentile(sub_band, 10))
        sub_contrast = round((p95 + 15.0) / (p10 + 15.0), 2)
        if sub_contrast < 2.2:
            low_contrast_frames.append(idx)

        # Face occlusion check inside karaoke band
        occluded = False
        if face_det is not None:
            faces = face_det.detectMultiScale(small, scaleFactor=1.15, minNeighbors=5, minSize=(28, 28))
            for (_, fy, _, fh) in faces:
                cy_norm = (fy + fh * 0.5) / 480.0
                if 0.69 <= cy_norm <= 0.84:
                    occluded = True
                    face_occlusions.append(idx)
                    break

        per_frame.append({
            "idx": idx,
            "file": frame_paths[idx].name,
            "motion_pct": motion_pct,
            "saliency": saliency,
            "subtitle_contrast": sub_contrast,
            "face_occluded": occluded,
        })

    return {
        "frame_count": len(imgs),
        "dead_zones": dead_zones,
        "face_occlusions": face_occlusions,
        "low_contrast_frames": low_contrast_frames,
        "per_frame": per_frame,
    }


def stitch_contact_sheet(frame_paths: list[Path], out_jpg: Path, cols: int = 4) -> Path:
    imgs = [cv2.imread(str(p)) for p in frame_paths]
    imgs = [im for im in imgs if im is not None]
    if not imgs:
        raise RuntimeError("No frames to stitch")
    tw, th = 270, 480
    rows = (len(imgs) + cols - 1) // cols
    canvas = np.full((rows * th, cols * tw, 3), 18, dtype=np.uint8)
    for i, im in enumerate(imgs):
        r, c = divmod(i, cols)
        resized = cv2.resize(im, (tw, th), interpolation=cv2.INTER_AREA)
        cv2.putText(resized, f"#{i}", (10, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (40, 210, 245), 2, cv2.LINE_AA)
        canvas[r * th:(r + 1) * th, c * tw:(c + 1) * tw] = resized
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_jpg), canvas, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
    return out_jpg


def critique_with_gemini_vision(contact_jpg: Path, cv_metrics: dict[str, Any]) -> dict[str, Any]:
    """Ask Gemini Vision to critique framing, overlap, Thai legibility, and emit optional CSS patches."""
    api_key = audio_master.load_google_api_key()
    b64 = base64.b64encode(contact_jpg.read_bytes()).decode("ascii")
    prompt = (
        "You are a ruthless short-form documentary Art Director reviewing a 9:16 TikTok/Reels contact sheet.\n"
        f"OpenCV telemetry: {json.dumps({k: cv_metrics[k] for k in ('frame_count','dead_zones','face_occlusions','low_contrast_frames')}, ensure_ascii=False)}\n"
        "Inspect EVERY frame for: text overlap, clipped headlines, illegible Thai subtitles, neon/slop artifacts, or dead framing.\n"
        "Return ONLY JSON:\n"
        '{"pass": true/false, "score": 1-10, "issues": ["..."], "css_patches": [{"selector": "...", "rule": "..."}]}'
    )
    payload = {
        "contents": [{
            "parts": [
                {"text": prompt},
                {"inlineData": {"mimeType": "image/jpeg", "data": b64}},
            ]
        }],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
    }
    last_err: Exception | None = None
    for mdl in ("gemini-3-flash-preview", "gemini-2.5-flash"):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{mdl}:generateContent?key={api_key}"
        try:
            req = urllib.request.Request(
                url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}
            )
            with urllib.request.urlopen(req, timeout=75) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            txt = data["candidates"][0]["content"]["parts"][0]["text"]
            m = re.search(r"\{.*\}", txt, re.S)
            parsed = json.loads(m.group(0) if m else txt)
            parsed["model"] = mdl
            return parsed
        except Exception as exc:
            last_err = exc
    return {"pass": False, "score": 0, "issues": [f"Vision API unavailable: {last_err}"], "css_patches": []}


def apply_css_patches(html_path: Path, css_patches: list[dict[str, str]]) -> int:
    """Inject self-healing CSS override block right before </style> without breaking lint rules."""
    if not css_patches:
        return 0
    safe_rules = []
    for patch in css_patches:
        sel = str(patch.get("selector", "")).strip()
        rule = str(patch.get("rule", "")).strip()
        if not sel or not rule:
            continue
        # Reject banned properties (neon/transition/backdrop-filter)
        if re.search(r"transition|backdrop-filter|animation", rule, re.I):
            continue
        safe_rules.append(f"    {sel} {{ {rule} }}")
    if not safe_rules:
        return 0
    src = html_path.read_text(encoding="utf-8")
    block = "\n    /* v10 Vision Director Auto-Patch */\n" + "\n".join(safe_rules) + "\n  </style>"
    updated = src.replace("  </style>", block, 1)
    html_path.write_text(updated, encoding="utf-8")
    return len(safe_rules)


def run_vision_director_gate(
    project_dir: Path,
    timestamps: list[float],
    use_gemini_vision: bool = True,
    auto_heal: bool = True,
) -> dict[str, Any]:
    snap_dir = project_dir / "output" / "_vision_qa"
    frames = capture_keyframes(project_dir, timestamps, snap_dir)
    cv_metrics = analyze_frames_opencv(frames)
    contact = stitch_contact_sheet(frames, snap_dir / "vision_contact_sheet.jpg")

    vision = {"pass": True, "score": 10, "issues": [], "css_patches": [], "model": "opencv-only"}
    if use_gemini_vision:
        vision = critique_with_gemini_vision(contact, cv_metrics)

    patches_applied = 0
    if auto_heal and vision.get("css_patches"):
        patches_applied = apply_css_patches(project_dir / "index.html", vision["css_patches"])

    ok = (
        len(cv_metrics["face_occlusions"]) == 0
        and len(cv_metrics["dead_zones"]) == 0
        and bool(vision.get("pass", True))
        and int(vision.get("score", 10)) >= 8
    )
    return {
        "ok": ok,
        "contact_sheet": str(contact),
        "opencv": cv_metrics,
        "vision": vision,
        "patches_applied": patches_applied,
    }
