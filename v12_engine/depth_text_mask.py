#!/usr/bin/env python3
"""
HyperFrames Studio v12.0 — 2.5D Depth-Text-Mask Engine
Uses local Depth-Anything-V2-Small (`v11_engine/depth_parallax_3d.py`) + fast edge-aware
guided filtering, morphological cleanup, and smooth Gaussian feathering to extract a
razor-clean RGBA foreground matte (`1080x1920`).

Enables Netflix / Vox-style 3-layer depth typography compositing:
  Layer 1 (Bottom): Aligned 1080x1920 Background Photo (`*_bg.jpg`)
  Layer 2 (Middle): Giant 130px Bold Thai Headline rising upward
  Layer 3 (Top):    Foreground RGBA Matte PNG (`*_fg_matte.png`)
Result: The giant headline physically emerges BEHIND real foreground objects (smokestacks,
buildings, excavators, borehole rigs) with zero jagged aliasing!
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import cv2
import numpy as np

# Ensure v11_engine is importable for `depth_parallax_3d.estimate_depth_map`
_V11_DIR = Path(__file__).resolve().parent.parent / "v11_engine"
if str(_V11_DIR) not in sys.path:
    sys.path.insert(0, str(_V11_DIR))

import depth_parallax_3d


def _center_crop_resize(img: np.ndarray, width: int = 1080, height: int = 1920) -> np.ndarray:
    """Center-crop and resize an image (or 2D depth field) cleanly to target WxH."""
    ih, iw = img.shape[:2]
    scale = max(width / iw, height / ih)
    rw, rh = int(round(iw * scale)), int(round(ih * scale))
    interp = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_LINEAR
    resized = cv2.resize(img, (rw, rh), interpolation=interp)
    x0, y0 = (rw - width) // 2, (rh - height) // 2
    return resized[y0 : y0 + height, x0 : x0 + width]


def _guided_filter_gray(guide: np.ndarray, src: np.ndarray, radius: int = 10, eps: float = 1e-3) -> np.ndarray:
    """
    Fast O(N) edge-preserving Guided Image Filter (He et al. 2013) in pure OpenCV.
    Snaps low-res depth matte boundaries onto crisp high-res RGB object edges.
    Both `guide` and `src` must be float32 arrays in [0.0, 1.0].
    """
    ksize = (2 * radius + 1, 2 * radius + 1)
    mean_I = cv2.boxFilter(guide, cv2.CV_32F, ksize)
    mean_p = cv2.boxFilter(src, cv2.CV_32F, ksize)
    mean_Ip = cv2.boxFilter(guide * src, cv2.CV_32F, ksize)
    cov_Ip = mean_Ip - mean_I * mean_p

    mean_II = cv2.boxFilter(guide * guide, cv2.CV_32F, ksize)
    var_I = mean_II - mean_I * mean_I

    a = cov_Ip / (var_I + eps)
    b = mean_p - a * mean_I

    mean_a = cv2.boxFilter(a, cv2.CV_32F, ksize)
    mean_b = cv2.boxFilter(b, cv2.CV_32F, ksize)
    return np.clip(mean_a * guide + mean_b, 0.0, 1.0)


def _smoothstep(x: np.ndarray, edge0: float, edge1: float) -> np.ndarray:
    """C1-continuous smoothstep ramp from 0 to 1 between edge0 and edge1."""
    denom = max(1e-5, edge1 - edge0)
    t = np.clip((x - edge0) / denom, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def extract_foreground_matte(
    image_path: Path,
    out_fg_png: Path,
    depth_percentile: float = 62.0,
    feather_px: int = 3,
    width: int = 1080,
    height: int = 1920,
    out_bg_jpg: Path | None = None,
    out_depth_png: Path | None = None,
) -> dict[str, Any]:
    """
    Estimate depth with local Depth-Anything-V2-Small and extract a clean 1080x1920 RGBA
    foreground matte PNG containing only the sharp foreground subject.

    Args:
        image_path: Input photo path (any resolution/aspect; center-cropped cleanly to width x height).
        out_fg_png: Output RGBA PNG path for the foreground matte.
        depth_percentile: Percentile of normalized depth [0..100] separating background vs foreground.
            Higher percentile = tighter foreground; 62.0 yields ~38% foreground coverage by default.
        feather_px: Edge feathering radius in pixels (default 3px for anti-aliased edges).
        width: Output width in pixels (default 1080).
        height: Output height in pixels (default 1920).
        out_bg_jpg: Optional path to also write the pixel-aligned 1080x1920 background JPG.
        out_depth_png: Optional path to save the grayscale depth map preview PNG.

    Returns:
        dict with output paths, threshold metadata, and alpha coverage QA metrics.
    """
    image_path = Path(image_path)
    out_fg_png = Path(out_fg_png)
    if not image_path.exists():
        raise FileNotFoundError(f"Input image not found: {image_path}")

    img_bgr = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if img_bgr is None:
        raise RuntimeError(f"OpenCV failed to read image: {image_path}")

    # 1. Center-crop & resize RGB identically to v11_engine/depth_parallax_3d.py
    base_bgr = _center_crop_resize(img_bgr, width=width, height=height)

    # Optionally export pixel-aligned background JPG so bg + fg align to exact sub-pixel
    if out_bg_jpg is not None:
        out_bg_jpg = Path(out_bg_jpg)
        out_bg_jpg.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(out_bg_jpg), base_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 94])

    # 2. Compute Depth-Anything-V2-Small normalized depth [0.0=far .. 1.0=near]
    raw_depth = depth_parallax_3d.estimate_depth_map(
        image_path,
        out_depth_png=Path(out_depth_png) if out_depth_png is not None else None,
    )
    depth = _center_crop_resize(raw_depth, width=width, height=height).astype(np.float32)

    # 3. Soft-threshold depth field around `depth_percentile`, with automatic flat sky-floor guard
    pct = float(np.clip(depth_percentile, 5.0, 95.0))
    raw_thr = float(np.percentile(depth, pct))
    thr = raw_thr
    sky_floor_detected = False

    # Detect if `raw_thr` landed inside a flat far-background plateau (e.g. open sky taking >55% of frame)
    at_or_above_raw = float(np.mean(depth >= raw_thr - 1e-3))
    if at_or_above_raw > 0.78:
        hist, bin_edges = np.histogram(depth, bins=64, range=(0.0, 1.0))
        # Search for dominant far-background mode in the lower half of depth [0.0 .. 0.5]
        low_bins = hist[:32]
        mode_idx = int(np.argmax(low_bins))
        mode_frac = float(low_bins[mode_idx]) / float(depth.size)
        if mode_frac >= 0.25:
            sky_upper = float(bin_edges[mode_idx + 1])
            # Lift cleanly just above the flat sky plateau so ALL non-sky foreground structures
            # (including tall smokestacks, poles, towers, and roofs) are preserved crisply!
            thr = float(min(0.45, sky_upper + 0.030))
            sky_floor_detected = True

    d_std = float(np.std(depth))
    half_band = float(np.clip(d_std * 0.06, 0.010, 0.022))
    soft_mask = _smoothstep(depth, thr - half_band, thr + half_band).astype(np.float32)

    # 4. Morphological cleanup on binary support to remove isolated specks & seal pinholes
    bin_mask = (soft_mask >= 0.5).astype(np.uint8) * 255
    k_open = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    k_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    cleaned = cv2.morphologyEx(bin_mask, cv2.MORPH_OPEN, k_open)
    cleaned = cv2.morphologyEx(cleaned, cv2.MORPH_CLOSE, k_close)

    # Remove tiny disconnected islands (< 0.15% of frame area) so floating dust/smoke wisps stay out
    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(cleaned, connectivity=8)
    min_area = int(width * height * 0.0015)
    filtered = np.zeros_like(cleaned)
    for lbl in range(1, num_labels):
        if stats[lbl, cv2.CC_STAT_AREA] >= min_area:
            filtered[labels == lbl] = 255

    # Fallback if everything was tiny (keep largest component)
    if np.count_nonzero(filtered) == 0 and num_labels > 1:
        largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        filtered[labels == largest] = 255

    # Blend cleaned structure with soft ramp so interior is solid while boundary stays smooth
    cleaned_f = filtered.astype(np.float32) / 255.0
    # Slight dilation margin around cleaned mask so guided filter can refine the exact silhouette edge
    k_edge = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))
    edge_zone = cv2.dilate(filtered, k_edge) - cv2.erode(filtered, k_edge)
    edge_zone_f = (edge_zone > 0).astype(np.float32)

    # 5. Edge-aware Guided Filter using high-res grayscale luminance so alpha locks onto crisp RGB edges
    guide_gray = cv2.cvtColor(base_bgr, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    # Blend cleaned mask and original soft mask inside edge band before guided snapping
    seed_alpha = np.where(edge_zone_f > 0.5, 0.55 * cleaned_f + 0.45 * soft_mask, cleaned_f).astype(np.float32)
    guided_alpha = _guided_filter_gray(guide_gray, seed_alpha, radius=max(6, feather_px * 3), eps=1.5e-3)

    # Push interior cleanly to 1.0 and far background cleanly to 0.0, keeping silky transition on silhouette
    alpha = _smoothstep(guided_alpha, 0.22, 0.78).astype(np.float32)

    # 6. Gentle Gaussian feathering (`feather_px`) for zero jagged aliasing
    if feather_px > 0:
        k_blur = int(feather_px) * 2 + 1
        sigma = max(0.6, feather_px * 0.55)
        alpha = cv2.GaussianBlur(alpha, (k_blur, k_blur), sigmaX=sigma, sigmaY=sigma)
        # Keep deep core 100% solid and deep sky 100% transparent
        alpha = np.clip((alpha - 0.04) / 0.92, 0.0, 1.0)

    alpha_u8 = np.clip(np.round(alpha * 255.0), 0, 255).astype(np.uint8)

    # 7. Compose 4-channel BGRA PNG (zero out fully transparent RGB to compress cleanly & prevent fringe)
    fg_bgr = base_bgr.copy()
    fg_bgr[alpha_u8 == 0] = 0
    bgra = cv2.merge([fg_bgr[:, :, 0], fg_bgr[:, :, 1], fg_bgr[:, :, 2], alpha_u8])

    out_fg_png.parent.mkdir(parents=True, exist_ok=True)
    ok = cv2.imwrite(str(out_fg_png), bgra, [int(cv2.IMWRITE_PNG_COMPRESSION), 6])
    if not ok:
        raise RuntimeError(f"Failed to write foreground matte PNG: {out_fg_png}")

    total_px = float(width * height)
    opaque_pct = round(100.0 * float(np.count_nonzero(alpha_u8 >= 128)) / total_px, 2)
    solid_opaque_pct = round(100.0 * float(np.count_nonzero(alpha_u8 >= 240)) / total_px, 2)
    semi_transparent_pct = round(
        100.0 * float(np.count_nonzero((alpha_u8 > 0) & (alpha_u8 < 240))) / total_px,
        2,
    )
    transparent_pct = round(100.0 * float(np.count_nonzero(alpha_u8 == 0)) / total_px, 2)

    return {
        "image_path": str(image_path),
        "out_fg_png": str(out_fg_png),
        "out_bg_jpg": str(out_bg_jpg) if out_bg_jpg is not None else None,
        "out_depth_png": str(out_depth_png) if out_depth_png is not None else None,
        "width": width,
        "height": height,
        "model": depth_parallax_3d.MODEL_ID,
        "depth_percentile": pct,
        "depth_threshold": round(thr, 4),
        "sky_floor_detected": sky_floor_detected,
        "feather_px": feather_px,
        "opaque_pct": opaque_pct,
        "solid_opaque_pct": solid_opaque_pct,
        "semi_transparent_pct": semi_transparent_pct,
        "transparent_pct": transparent_pct,
        "coverage_ok": 15.0 <= opaque_pct <= 65.0,
        "file_size_kb": round(out_fg_png.stat().st_size / 1024.0, 1),
    }


def build_depth_masked_title_html(
    bg_src: str,
    fg_matte_src: str,
    headline_th: str,
    kicker_th: str = "",
    font_size_px: int = 130,
    text_top_px: int = 680,
    start_sec: float = 0.0,
    duration_sec: float = 3.5,
    container_id: str = "v12-depth-title",
) -> dict[str, str]:
    """
    Generate ready-to-use 3-layer HTML + GSAP JS for Netflix/Vox depth-masked title reveals:
      [bg_src] -> [Giant Thai Headline rising up] -> [fg_matte_src]
    """
    import html as _html

    cid = _html.escape(container_id, quote=True)
    bg_esc = _html.escape(bg_src, quote=True)
    fg_esc = _html.escape(fg_matte_src, quote=True)
    head_esc = _html.escape(headline_th)
    kick_esc = _html.escape(kicker_th)

    kicker_html = (
        f'<div class="v12-dm-kicker">{kick_esc}</div>' if kicker_th else ""
    )

    markup = f"""<div id="{cid}" class="v12-dm-stage" style="position:relative;width:1080px;height:1920px;overflow:hidden;background:#05070c;font-family:'Noto Sans Thai',sans-serif;">
  <style>
    #{cid} .v12-dm-layer {{ position:absolute; inset:0; width:1080px; height:1920px; object-fit:cover; pointer-events:none; }}
    #{cid} .v12-dm-text-wrap {{
      position:absolute; left:0; right:0; top:{int(text_top_px)}px;
      display:flex; flex-direction:column; align-items:center; justify-content:center;
      text-align:center; padding:0 44px; z-index:2;
    }}
    #{cid} .v12-dm-kicker {{
      font-size:34px; font-weight:800; letter-spacing:2px; color:#f59e0b;
      background:rgba(7,11,20,0.72); border:2px solid rgba(245,158,11,0.55);
      padding:8px 26px; border-radius:999px; margin-bottom:20px;
      box-shadow:0 10px 30px rgba(0,0,0,0.65);
    }}
    #{cid} .v12-dm-headline {{
      font-size:{int(font_size_px)}px; font-weight:900; line-height:1.08;
      color:#f8f5ee; letter-spacing:-1px;
      text-shadow:0 14px 42px rgba(0,0,0,0.88), 0 2px 6px rgba(0,0,0,0.95);
      transform:translateY(260px); opacity:0;
    }}
  </style>
  <img class="v12-dm-layer v12-dm-bg" src="{bg_esc}" alt="" style="z-index:1;" />
  <div class="v12-dm-text-wrap">
    {kicker_html}
    <div class="v12-dm-headline">{head_esc}</div>
  </div>
  <img class="v12-dm-layer v12-dm-fg" src="{fg_esc}" alt="" style="z-index:3;" />
</div>"""

    gsap_js = f"""(function() {{
  window.animateDepthTitle_{container_id.replace('-', '_')} = function(timeline, startTime, dur) {{
    const s = typeof startTime === "number" ? startTime : {start_sec:.3f};
    const d = typeof dur === "number" ? dur : {duration_sec:.3f};
    timeline.fromTo("#{cid} .v12-dm-headline",
      {{ y: 280, opacity: 0, scale: 0.94 }},
      {{ y: 0, opacity: 1, scale: 1.0, duration: Math.min(1.15, d * 0.42), ease: "power4.out", immediateRender: false }},
      s + 0.08
    );
    timeline.to("#{cid} .v12-dm-bg", {{ scale: 1.06, duration: d, ease: "none" }}, s);
    timeline.to("#{cid} .v12-dm-fg", {{ scale: 1.11, y: -12, duration: d, ease: "none" }}, s);
  }};
  if (typeof tl !== "undefined" && tl && typeof tl.to === "function") {{
    window.animateDepthTitle_{container_id.replace('-', '_')}(tl, {start_sec:.3f}, {duration_sec:.3f});
  }}
}})();"""

    return {"html": markup, "gsap_js": gsap_js}


if __name__ == "__main__":
    print("HyperFrames Studio v12.0 Depth-Text-Mask Engine ready:", depth_parallax_3d.MODEL_ID)
