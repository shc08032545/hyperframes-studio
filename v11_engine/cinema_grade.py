#!/usr/bin/env python3
"""
HyperFrames Studio v11.0 — Module #6: Documentary Cinema Color Grade (LUT / Curves + Subtle Film Grain)
Inspired by indranilbanerjee/cutforge: unifies mixed real stock footage, generated photojournalism stills,
and 3D maps into ONE cohesive Netflix/Vox documentary film look!
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

FFMPEG = "/home/antigravity/.local/bin/ffmpeg"

PRESETS: dict[str, str] = {
    # Crisp moody investigative teal-shadow / warm-highlight film curve + fine 35mm organic grain
    "investigative_dark": (
        "eq=contrast=1.06:saturation=0.96:brightness=-0.01,"
        "colorbalance=rs=-0.03:gs=0.01:bs=0.04:rh=0.03:gh=0.01:bh=-0.02,"
        "noise=alls=3:allf=t+u"
    ),
    # High-impact news documentary punch (crisp contrast + vivid highlights, zero muddiness)
    "breaking_news": (
        "eq=contrast=1.08:saturation=1.04:brightness=0.00,"
        "colorbalance=rs=-0.01:gs=0.00:bs=0.02:rh=0.02:gh=0.01:bh=-0.01,"
        "noise=alls=2:allf=t"
    ),
    # Warm archival historical film grade (subtle sepia warmth + organic grain)
    "historical_warm": (
        "eq=contrast=1.05:saturation=0.88:brightness=0.00,"
        "colorbalance=rs=0.04:gs=0.02:bs=-0.04:rh=0.05:gh=0.02:bh=-0.04,"
        "noise=alls=4:allf=t+u"
    ),
}


def apply_cinema_grade(
    in_mp4: Path,
    out_mp4: Path,
    preset: str = "investigative_dark",
    cover_jpg: Path | None = None,
    crf: int = 23,
    maxrate: str = "2800k",
) -> dict[str, Any]:
    """
    Apply unified documentary color grade + organic grain in the SAME pass as <45MB Telegram H.264 optimization,
    then cleanly embed 9:16 Cover A (`attached_pic=1`, NO `-shortest`).
    """
    vf = PRESETS.get(preset, PRESETS["investigative_dark"])
    pass1 = out_mp4.with_suffix(".grade_pass1.mp4")
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    subprocess.run(
        [
            FFMPEG, "-y", "-v", "error",
            "-i", str(in_mp4),
            "-map", "0:v:0", "-map", "0:a:0",
            "-vf", vf,
            "-c:v", "libx264", "-crf", str(crf), "-preset", "medium",
            "-maxrate", maxrate, "-bufsize", "5600k",
            "-pix_fmt", "yuv420p",
            "-c:a", "copy",
            "-movflags", "+faststart",
            str(pass1),
        ],
        check=True,
    )

    if cover_jpg and cover_jpg.exists():
        subprocess.run(
            [
                FFMPEG, "-y", "-v", "error",
                "-i", str(pass1),
                "-i", str(cover_jpg),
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
    }
