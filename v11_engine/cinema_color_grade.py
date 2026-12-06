#!/usr/bin/env python3
"""
HyperFrames Studio v11.0 — Upgrade #6: Broadcast Cinema Color Grading Engine
Inspired by indranilbanerjee/cutforge look presets.
Applies unified FFmpeg documentary color grading (contrast/curves + color balance + crispness + subtle film grain)
so mixed footage (real stock videos + AI 3D parallax + 3D maps) blends into ONE seamless broadcast film look!
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

FFMPEG = "/home/antigravity/.local/bin/ffmpeg" if os.path.exists("/home/antigravity/.local/bin/ffmpeg") else "ffmpeg"

# Carefully tuned broadcast documentary presets (zero neon, zero clipping, skin-tone safe!)
GRADE_PRESETS: dict[str, dict[str, str]] = {
    "investigative_dark": {
        "desc": "Moody Vox/Netflix investigative thriller: deep crisp blacks, cool steel shadows, warm skin highlights, subtle 35mm grain",
        "vf": (
            "eq=contrast=1.08:brightness=-0.02:saturation=0.92:gamma=0.98,"
            "colorbalance=rs=-0.03:gs=0.00:bs=0.04:rm=0.00:gm=0.00:bm=0.01:rh=0.03:gh=0.01:bh=-0.02,"
            "unsharp=5:5:0.45:5:5:0.0,"
            "noise=alls=4:allf=t+u"
        ),
    },
    "breaking_news": {
        "desc": "High-impact Reuters/BBC documentary punch: crisp contrast, vivid natural greens/reds, razor sharpness",
        "vf": (
            "eq=contrast=1.10:brightness=0.00:saturation=1.06:gamma=1.00,"
            "colorbalance=rs=-0.01:gs=0.00:bs=0.02:rh=0.02:gh=0.01:bh=-0.01,"
            "unsharp=5:5:0.55:5:5:0.0,"
            "noise=alls=3:allf=t+u"
        ),
    },
    "historical_sepia": {
        "desc": "Warm archival museum chronicle: rich amber highlights, deep umber shadows, soft archival grain",
        "vf": (
            "eq=contrast=1.06:brightness=-0.01:saturation=0.84:gamma=0.97,"
            "colorbalance=rs=0.03:gs=0.01:bs=-0.04:rm=0.04:gm=0.02:bm=-0.03:rh=0.05:gh=0.02:bh=-0.04,"
            "unsharp=5:5:0.35:5:5:0.0,"
            "noise=alls=5:allf=t+u"
        ),
    },
    "natural_doc": {
        "desc": "Clean National Geographic neutral grade: balanced dynamic range, gentle micro-contrast",
        "vf": (
            "eq=contrast=1.05:brightness=0.00:saturation=1.02,"
            "unsharp=5:5:0.35:5:5:0.0,"
            "noise=alls=2:allf=t+u"
        ),
    },
}


def grade_clip(
    in_path: Path,
    out_path: Path,
    preset: str = "investigative_dark",
    crf: int = 21,
) -> dict[str, Any]:
    """Apply a unified cinematic color grade to an individual image or video clip."""
    if preset not in GRADE_PRESETS:
        raise ValueError(f"Unknown preset '{preset}'. Choose from: {list(GRADE_PRESETS)}")
    vf = GRADE_PRESETS[preset]["vf"]
    out_path.parent.mkdir(parents=True, exist_ok=True)

    is_image = in_path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
    if is_image:
        cmd = [FFMPEG, "-y", "-v", "error", "-i", str(in_path), "-vf", vf, "-q:v", "2", str(out_path)]
    else:
        cmd = [
            FFMPEG, "-y", "-v", "error",
            "-i", str(in_path),
            "-vf", vf,
            "-c:v", "libx264", "-crf", str(crf), "-preset", "medium", "-pix_fmt", "yuv420p",
            "-an", "-movflags", "+faststart",
            str(out_path),
        ]
    subprocess.run(cmd, check=True)
    return {
        "in": str(in_path),
        "out": str(out_path),
        "preset": preset,
        "size_mb": round(out_path.stat().st_size / 1048576, 2),
    }


def grade_final_master(
    in_mp4: Path,
    out_mp4: Path,
    preset: str = "investigative_dark",
    cover_jpg: Path | None = None,
    maxrate_k: int = 2800,
    crf: int = 23,
) -> dict[str, Any]:
    """
    Apply unified cinema color grade + broadcast <45MB Telegram-safe H.264 encode + Pass 2 Cover A embed
    (attached_pic=1, NO -shortest) in one clean delivery step!
    """
    if preset not in GRADE_PRESETS:
        raise ValueError(f"Unknown preset '{preset}'. Choose from: {list(GRADE_PRESETS)}")
    vf = GRADE_PRESETS[preset]["vf"]
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    pass1 = out_mp4.with_suffix(".grade_p1.mp4")

    subprocess.run(
        [
            FFMPEG, "-y", "-v", "error",
            "-i", str(in_mp4),
            "-map", "0:v:0", "-map", "0:a:0",
            "-vf", vf,
            "-c:v", "libx264", "-crf", str(crf), "-preset", "medium",
            "-maxrate", f"{maxrate_k}k", "-bufsize", f"{maxrate_k * 2}k",
            "-pix_fmt", "yuv420p", "-c:a", "copy",
            "-movflags", "+faststart",
            str(pass1),
        ],
        check=True,
    )

    if cover_jpg and cover_jpg.exists():
        subprocess.run(
            [
                FFMPEG, "-y", "-v", "error",
                "-i", str(pass1), "-i", str(cover_jpg),
                "-map", "0:v:0", "-map", "0:a:0", "-map", "1:v:0",
                "-c:v:0", "copy", "-c:a", "copy", "-c:v:1", "mjpeg",
                "-disposition:v:1", "attached_pic",
                "-movflags", "+faststart",
                str(out_mp4),
            ],
            check=True,
        )
        pass1.unlink(missing_ok=True)
    else:
        pass1.replace(out_mp4)

    return {
        "out_mp4": str(out_mp4),
        "preset": preset,
        "size_mb": round(out_mp4.stat().st_size / 1048576, 2),
        "cover_embedded": bool(cover_jpg and cover_jpg.exists()),
    }


if __name__ == "__main__":
    print("Available Cinema Grade Presets:", list(GRADE_PRESETS.keys()))
