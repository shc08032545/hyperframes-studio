#!/usr/bin/env python3
"""
HyperFrames Studio v12.2 — Python wrapper for Split-Track Smart-Hold Alpha Renderer (`turbo_renderer.py`).

Replaces 8-chunk video-in-Chrome rendering (~38 min/episode) with a SINGLE-PASS
Split-Track Alpha + Smart-Hold render piped directly into FFmpeg 6.1.1 (~4-10 min/episode)
with optional investigative_dark Cinema Grade, audio mux, and 9:16 cover embedding.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

TURBO_MJS = Path(__file__).resolve().parent / "turbo_renderer.mjs"


def render_turbo_split_track(
    project_dir: Path,
    bg_video: Path,
    out_mp4: Path,
    start_s: float = 0.0,
    end_s: float = 90.0,
    html_name: str = "index.html",
    audio_wav: Path | None = None,
    cover_jpg: Path | None = None,
    fps: int = 30,
    bg_offset_s: float | None = None,
    cinema_grade: bool = True,
    smart_hold: bool = True,
    crf: int = 23,
    maxrate: str = "2600k",
) -> dict[str, Any]:
    cmd = [
        "node", str(TURBO_MJS),
        "--project", str(project_dir),
        "--html", html_name,
        "--bg", str(bg_video),
        "--out", str(out_mp4),
        "--start", f"{start_s:.3f}",
        "--end", f"{end_s:.3f}",
        "--fps", str(fps),
        "--bg-offset", f"{(start_s if bg_offset_s is None else bg_offset_s):.3f}",
        "--grade", "true" if cinema_grade else "false",
        "--smart-hold", "true" if smart_hold else "false",
        "--crf", str(crf),
        "--maxrate", maxrate,
    ]
    if audio_wav:
        cmd.extend(["--audio", str(audio_wav)])
    if cover_jpg:
        cmd.extend(["--cover", str(cover_jpg)])

    proc = subprocess.run(cmd, capture_output=True, text=True, check=True)
    # Parse last JSON object from stdout
    out_txt = proc.stdout.strip()
    j_start = out_txt.rfind("{")
    if j_start != -1:
        return json.loads(out_txt[j_start:])
    return {"ok": True, "stdout": out_txt}
