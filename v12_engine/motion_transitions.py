#!/usr/bin/env python3
"""
HyperFrames Studio v12.2 — Seamless Motion Transitions Engine (`motion_transitions.py`).

Replaces jarring all-hard-cut B-Roll stitches with selective, broadcast-grade
FFmpeg 6.1.1 `xfade` motion transitions (Whip-Pan smoothleft/smoothright/slideup,
Light-Leak warm flash, Fast Zoom/Radial match-cuts) while preserving exact target
timeline duration and exporting transition timestamps for `sfx_director.py`.

Also provides zero-CSS-transition GSAP Match-Cut helpers (Map -> SVG Cutaway zoom).
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

FFMPEG = "/usr/bin/ffmpeg" if os.path.exists("/usr/bin/ffmpeg") else "ffmpeg"
FFPROBE = "/usr/bin/ffprobe" if os.path.exists("/usr/bin/ffprobe") else "ffprobe"

# Curated broadcast transition palette (supported natively in FFmpeg 6.1.1 xfade)
TRANSITION_MAP = {
    "whip_left": ("smoothleft", 0.18),
    "whip_right": ("smoothright", 0.18),
    "whip_up": ("slideup", 0.18),
    "light_leak": ("fadewhite", 0.22),
    "fast_zoom": ("zoomin", 0.20),
    "dissolve": ("fade", 0.20),
    "cut": (None, 0.0),
}


def probe_duration(path: Path) -> float:
    out = subprocess.check_output(
        [FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        text=True,
    ).strip()
    return float(out)


def build_seamless_bg_master(
    clips: list[dict[str, Any]],
    out_mp4: Path,
    fps: int = 30,
    width: int = 1080,
    height: int = 1920,
    crf: int = 21,
    gop: int = 15,
    cue_json_out: Path | None = None,
) -> dict[str, Any]:
    """
    Stitches normalized 1080x1920 30fps clips into a single seamless `bg_master.mp4`
    with selective Whip-Pan / Light-Leak / Fast-Zoom transitions (while keeping ~55%
    punchy hard cuts for fast investigative rhythm).

    Each item in `clips`:
      {
        "path": Path | str,
        "duration": float,         # target net clip duration in final timeline
        "transition": str | None,  # "whip_left" | "whip_right" | "whip_up" | "light_leak" | "fast_zoom" | "cut" | "auto"
      }

    Returns dict with exact output duration and `transition_cues` ready for `sfx_director.py`.
    """
    assert len(clips) >= 2, "Need at least 2 clips to build seamless bg_master"
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    # Smart auto-pattern: keep crisp documentary rhythm (hard cut, hard cut, whip_left, hard cut, light_leak, whip_right...)
    auto_cycle = ["cut", "whip_left", "cut", "cut", "whip_right", "cut", "light_leak", "cut", "whip_up", "cut", "fast_zoom"]

    resolved: list[dict[str, Any]] = []
    for i, c in enumerate(clips):
        tr = c.get("transition") or "auto"
        if tr == "auto":
            tr = auto_cycle[i % len(auto_cycle)]
        if i == len(clips) - 1:
            tr = "cut"
        xf_name, xf_dur = TRANSITION_MAP.get(tr, (None, 0.0))
        resolved.append({
            "path": Path(c["path"]),
            "duration": float(c["duration"]),
            "tr_key": tr,
            "xf_name": xf_name,
            "xf_dur": xf_dur,
        })

    # Compensate source trim lengths so net timeline matches requested durations despite xfade overlap
    cmd = [FFMPEG, "-y", "-v", "error"]
    filter_parts: list[str] = []
    for i, item in enumerate(resolved):
        extra = item["xf_dur"] if item["xf_name"] else 0.0
        trim_d = item["duration"] + extra
        cmd.extend(["-stream_loop", "-1", "-t", f"{trim_d + 0.25:.3f}", "-i", str(item["path"])])
        filter_parts.append(
            f"[{i}:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},fps={fps},format=yuv420p,setsar=1,"
            f"trim=duration={trim_d:.3f},setpts=PTS-STARTPTS[v{i}]"
        )

    # Chain clips with xfade (or tiny 0.03s clean cut via concat/xfade=fade:duration=0.033)
    prev_label = "v0"
    timeline_pos = resolved[0]["duration"]
    transition_cues: list[dict[str, Any]] = []

    for i in range(1, len(resolved)):
        prev_item = resolved[i - 1]
        out_label = f"m{i}" if i < len(resolved) - 1 else "vout"
        if prev_item["xf_name"]:
            xf_name = prev_item["xf_name"]
            xf_dur = prev_item["xf_dur"]
            offset = max(0.05, timeline_pos)
            filter_parts.append(
                f"[{prev_label}][v{i}]xfade=transition={xf_name}:duration={xf_dur:.3f}:offset={offset:.3f}[{out_label}]"
            )
            transition_cues.append({
                "t": round(offset, 3),
                "type": prev_item["tr_key"],
                "xfade": xf_name,
                "duration_s": xf_dur,
            })
        else:
            # Exact hard cut using 1-frame minimal concat via xfade=fade:duration=0.001 or concat filter
            filter_parts.append(f"[{prev_label}][v{i}]concat=n=2:v=1:a=0[{out_label}]")
        prev_label = out_label
        timeline_pos += resolved[i]["duration"]

    cmd.extend([
        "-filter_complex", ";".join(filter_parts),
        "-map", f"[{prev_label}]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf),
        "-g", str(gop), "-keyint_min", str(gop), "-sc_threshold", "0",
        "-pix_fmt", "yuv420p", "-r", str(fps), "-an",
        str(out_mp4),
    ])
    subprocess.run(cmd, check=True)

    actual_dur = probe_duration(out_mp4)
    report = {
        "out_mp4": str(out_mp4),
        "clips_count": len(resolved),
        "target_duration_s": round(timeline_pos, 2),
        "actual_duration_s": round(actual_dur, 2),
        "motion_transitions": len(transition_cues),
        "transition_cues": transition_cues,
    }
    if cue_json_out:
        cue_json_out.parent.mkdir(parents=True, exist_ok=True)
        cue_json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def get_gsap_match_cut_js() -> str:
    """
    Returns GSAP helper JS (zero CSS `transition`, zero `backdrop-filter`) for seamless
    Map -> SVG Cutaway / Scene Match-Cut zoom transitions inside HyperFrames compositions.
    """
    return """
// HyperFrames v12.2 GSAP Seamless Match-Cut Helper (100% timeline-locked, 0 CSS transition)
function hfMatchCutZoom(tl, outSelector, inSelector, atTime, dur = 0.36) {
  tl.to(outSelector, { scale: 1.45, opacity: 0, duration: dur * 0.65, ease: 'power3.in' }, atTime);
  tl.fromTo(inSelector,
    { scale: 0.72, opacity: 0 },
    { scale: 1.0, opacity: 1, duration: dur, ease: 'power3.out' },
    atTime + dur * 0.28
  );
}
function hfPaperRipReveal(tl, selector, atTime, dur = 0.42) {
  tl.fromTo(selector,
    { clipPath: 'inset(0% 100% 0% 0%)', x: -36, rotation: -1.8, opacity: 0 },
    { clipPath: 'inset(0% 0% 0% 0%)', x: 0, rotation: 0, opacity: 1, duration: dur, ease: 'power3.out' },
    atTime
  );
}
""".strip()
