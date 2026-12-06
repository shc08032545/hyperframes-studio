#!/usr/bin/env python3
"""
HyperFrames Studio v11.0 — Upgrade #5: Depth-Anything-V2 3D Parallax Video Engine
Combines:
  - DepthAnything/Depth-Anything-V2 (Small-hf via HuggingFace transformers — runs fast on CPU!)
  - DepthFlow-inspired 3D disparity camera dolly/orbit synthesis (`cv2.remap` + smooth depth field)
Converts ANY single 9:16 editorial photo (`generate_image` still) into a genuine 30fps 1080x1920
3D parallax MP4 video clip where foreground subjects physically shift in 3D space over backgrounds!
"""

from __future__ import annotations

import math
import os
import subprocess
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image

FFMPEG = "/home/antigravity/.local/bin/ffmpeg" if os.path.exists("/home/antigravity/.local/bin/ffmpeg") else "ffmpeg"
MODEL_ID = "depth-anything/Depth-Anything-V2-Small-hf"
_DEPTH_PIPE = None


def _get_depth_pipeline():
    global _DEPTH_PIPE
    if _DEPTH_PIPE is None:
        from transformers import pipeline
        _DEPTH_PIPE = pipeline(task="depth-estimation", model=MODEL_ID, device=-1)
    return _DEPTH_PIPE


def estimate_depth_map(image_path: Path, out_depth_png: Path | None = None) -> np.ndarray:
    """Compute normalized float32 depth map [0.0=far background .. 1.0=near foreground]."""
    pipe = _get_depth_pipeline()
    pil = Image.open(image_path).convert("RGB")
    res = pipe(pil)
    depth_pil = res["depth"]
    depth = np.array(depth_pil, dtype=np.float32)
    d_min, d_max = float(depth.min()), float(depth.max())
    if d_max - d_min > 1e-6:
        depth = (depth - d_min) / (d_max - d_min)
    else:
        depth = np.zeros_like(depth, dtype=np.float32)

    # Edge-preserving bilateral smooth prevents harsh tearing halos around foreground silhouettes!
    depth_smooth = cv2.bilateralFilter(depth, d=9, sigmaColor=0.12, sigmaSpace=12)
    if out_depth_png is not None:
        out_depth_png.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(out_depth_png), np.clip(depth_smooth * 255.0, 0, 255).astype(np.uint8))
    return depth_smooth


def render_3d_parallax_video(
    image_path: Path,
    out_mp4: Path,
    duration_sec: float = 3.2,
    fps: int = 30,
    width: int = 1080,
    height: int = 1920,
    motion: str = "dolly_orbit",
    strength_px: float = 34.0,
    save_depth_preview: Path | None = None,
) -> dict[str, Any]:
    """
    Synthesize a genuine 30fps 1080x1920 3D parallax video from a single photo using Depth-Anything-V2!
    motion options:
      - "dolly_orbit": subtle 3D push-in + smooth horizontal parallax sweep (cinema documentary signature!)
      - "dolly_in": 3D forward dolly zoom where foreground expands faster than background
      - "orbit_left" / "orbit_right": horizontal 3D camera truck with parallax separation
      - "drone_rise": vertical crane rise with 3D ground parallax
    """
    img_bgr = cv2.imread(str(image_path))
    if img_bgr is None:
        raise FileNotFoundError(f"Cannot read image: {image_path}")

    # Center-crop & resize cleanly to target 1080x1920
    ih, iw = img_bgr.shape[:2]
    scale = max(width / iw, height / ih)
    rw, rh = int(round(iw * scale)), int(round(ih * scale))
    resized = cv2.resize(img_bgr, (rw, rh), interpolation=cv2.INTER_AREA)
    x0, y0 = (rw - width) // 2, (rh - height) // 2
    base_bgr = resized[y0 : y0 + height, x0 : x0 + width]

    # Estimate depth map at native aspect, then resize smoothly to 1080x1920
    raw_depth = estimate_depth_map(image_path, out_depth_png=save_depth_preview)
    rd_res = cv2.resize(raw_depth, (rw, rh), interpolation=cv2.INTER_LINEAR)
    depth = rd_res[y0 : y0 + height, x0 : x0 + width].astype(np.float32)

    # Precompute pixel grids (float32 for ultra-fast cv2.remap)
    gx, gy = np.meshgrid(np.arange(width, dtype=np.float32), np.arange(height, dtype=np.float32))
    cx, cy = width * 0.5, height * 0.5
    # Center depth around pivot 0.45 so mid-ground stays anchored while foreground & background separate cleanly!
    disp_field = depth - 0.45

    n_frames = max(15, int(round(duration_sec * fps)))
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    # Pipe raw BGR frames directly into FFmpeg (zero temp PNG disk bloat!)
    cmd = [
        FFMPEG, "-y", "-v", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{width}x{height}", "-pix_fmt", "bgr24", "-r", str(fps),
        "-i", "-",
        "-c:v", "libx264", "-crf", "20", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None

    # Safe margin zoom (1.06 -> 1.12) keeps border pixels 100% inside frame with ZERO edge repeat!
    for i in range(n_frames):
        t = i / max(1, n_frames - 1)
        # Smooth ease-in-out
        e = 0.5 - 0.5 * math.cos(math.pi * t)

        if motion == "dolly_in":
            zoom = 1.05 + 0.08 * e
            shift_x = 0.0
            shift_y = -0.35 * strength_px * (e - 0.5)
            z_push = 0.9 * strength_px * e
        elif motion == "orbit_left":
            zoom = 1.07 + 0.03 * e
            shift_x = strength_px * (0.5 - e) * 1.4
            shift_y = 0.0
            z_push = 0.3 * strength_px * e
        elif motion == "orbit_right":
            zoom = 1.07 + 0.03 * e
            shift_x = strength_px * (e - 0.5) * 1.4
            shift_y = 0.0
            z_push = 0.3 * strength_px * e
        elif motion == "drone_rise":
            zoom = 1.06 + 0.05 * e
            shift_x = 0.25 * strength_px * math.sin(math.pi * t)
            shift_y = strength_px * (0.5 - e) * 1.2
            z_push = 0.45 * strength_px * e
        else:  # "dolly_orbit" (default cinema signature)
            zoom = 1.05 + 0.06 * e
            shift_x = strength_px * (e - 0.5) * 1.15
            shift_y = -0.25 * strength_px * (e - 0.5)
            z_push = 0.65 * strength_px * e

        # Base zoom coordinates + depth-aware 3D parallax displacement (foreground shifts more than background!)
        inv_z = 1.0 / zoom
        nx = (gx - cx) * inv_z + cx
        ny = (gy - cy) * inv_z + cy

        # Radial dolly expansion proportional to depth (true 3D camera approach!)
        rad_x = (gx - cx) / max(1.0, cx)
        rad_y = (gy - cy) / max(1.0, cy)

        map_x = (nx - disp_field * shift_x - depth * rad_x * z_push).astype(np.float32)
        map_y = (ny - disp_field * shift_y - depth * rad_y * z_push).astype(np.float32)

        warped = cv2.remap(base_bgr, map_x, map_y, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
        proc.stdin.write(warped.tobytes())

    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"FFmpeg exited rc={rc} while encoding 3D parallax video")

    return {
        "out_mp4": str(out_mp4),
        "model": MODEL_ID,
        "motion": motion,
        "frames": n_frames,
        "duration_sec": duration_sec,
        "size_mb": round(out_mp4.stat().st_size / 1048576, 2),
    }


if __name__ == "__main__":
    print("Depth-Anything-V2 3D Parallax Engine ready:", MODEL_ID)
