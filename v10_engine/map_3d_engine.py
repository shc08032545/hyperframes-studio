#!/usr/bin/env python3
"""
HyperFrames Studio v10.0 — System #3: 3D Tilted Terrain / Bathymetric & Historical Route Map Engine
Upgrades v9_engine/geo_map.py with:
  - True 3D perspective drone tilt (OpenCV homography pitch 45°-62° + subtle hillshade vignette)
  - Exact `(lat, lon) -> (x_pct, y_pct)` re-projection THROUGH the 3D perspective matrix so 3D pins
    and animated SVG GeoJSON routes lock pixel-perfectly onto the tilted terrain!
  - Two distinct visual themes:
      * modern_sat / modern_dark (Esri World Imagery / Dark Gray Base)
      * antique_parchment (Esri Physical / Hillshade graded into warm sepia-parchment + compass rose + grid lines for Historical Documentaries!)
  - Haversine great-circle distance calculator (`กม.`) for animated route distance counters.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Any

import cv2
import numpy as np

sys.path.insert(0, "/home/antigravity/shc08032545/hyperframes-studio/v9_engine")
import geo_map


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))


def _apply_antique_parchment_grade(bgr: np.ndarray) -> np.ndarray:
    """Grade real Esri Physical/Relief map tiles into archival antique sepia parchment (zero fake map!)."""
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    # Warm parchment tone ramp: dark umber ink -> antique ochre -> warm cream
    b = np.clip(gray * 168.0 + 34.0, 0, 255)
    g = np.clip(gray * 198.0 + 42.0, 0, 255)
    r = np.clip(gray * 218.0 + 52.0, 0, 255)
    sepia = np.stack([b, g, r], axis=2).astype(np.uint8)
    # Blend 22% of original map cues (water vs land hue) so coastlines stay unmistakably crisp
    out = cv2.addWeighted(sepia, 0.78, bgr, 0.22, 0)
    # Subtle historical cartographic graticule lines
    h, w = out.shape[:2]
    for x in range(120, w, 140):
        cv2.line(out, (x, 0), (x, h), (95, 115, 130), 1, cv2.LINE_AA)
    for y in range(120, h, 140):
        cv2.line(out, (0, y), (w, y), (95, 115, 130), 1, cv2.LINE_AA)
    return out


def _draw_compass_rose(img: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    cx, cy = w - 82, 82
    r = 34
    cv2.circle(img, (cx, cy), r, (70, 155, 200), 2, cv2.LINE_AA)
    pts_n = np.array([[cx, cy - r + 4], [cx - 8, cy], [cx + 8, cy]], np.int32)
    pts_s = np.array([[cx, cy + r - 4], [cx - 8, cy], [cx + 8, cy]], np.int32)
    cv2.fillPoly(img, [pts_n], (45, 58, 185))
    cv2.fillPoly(img, [pts_s], (175, 190, 205))
    cv2.putText(img, "N", (cx - 8, cy - r - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (235, 225, 205), 2, cv2.LINE_AA)
    return img


def render_3d_tilted_map(
    out_jpg: Path,
    bbox: tuple[float, float, float, float],
    pins: list[dict[str, Any]],
    route_coords: list[tuple[float, float]] | None = None,
    theme: str = "modern_sat",
    width: int = 1080,
    height: int = 1920,
    tilt_strength: float = 0.16,
    zoom: int = 6,
    full_bleed: bool = True,
) -> dict[str, Any]:
    """
    Fetch real watermark-free Esri map tiles, apply 3D perspective drone tilt homography,
    and re-project all pins & route coordinates through the exact same homography matrix!
    `bbox` = (lat_min, lon_min, lat_max, lon_max).
    """
    style_map = {
        "modern_sat": "satellite",
        "modern_dark": "dark",
        "antique_parchment": "physical",
    }
    esri_style = style_map.get(theme, "satellite")
    center_lat = (bbox[0] + bbox[2]) / 2.0
    center_lon = (bbox[1] + bbox[3]) / 2.0

    tmp_flat = out_jpg.with_suffix(".flat.png")
    flat_meta = geo_map.render_geo_map(
        out_png=tmp_flat,
        center_lat=center_lat,
        center_lon=center_lon,
        zoom=zoom,
        width=width,
        height=height,
        style=esri_style,
        pins=pins,
    )
    img = cv2.imread(str(tmp_flat))
    tmp_flat.unlink(missing_ok=True)
    if img is None:
        raise RuntimeError("Failed to load flat Esri base map")

    if theme == "antique_parchment":
        img = _apply_antique_parchment_grade(img)

    # True 3D drone-tilt perspective homography
    h, w = img.shape[:2]
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    if full_bleed:
        flare = w * max(0.06, min(0.24, tilt_strength))
        dst = np.float32([[0.0, 0.0], [float(w), 0.0], [float(w) + flare, float(h)], [-flare, float(h)]])
    else:
        inset = w * max(0.05, min(0.32, tilt_strength))
        dst = np.float32([[inset, h * 0.08], [w - inset, h * 0.08], [w * 1.06, h], [-w * 0.06, h]])
    H_mat = cv2.getPerspectiveTransform(src, dst)

    bg_col = (20, 16, 14) if theme == "antique_parchment" else (18, 19, 22)
    tilted = cv2.warpPerspective(img, H_mat, (w, h), borderMode=cv2.BORDER_CONSTANT, borderValue=bg_col)

    # Subtle atmospheric depth fade at top edge
    fade_h = int(h * (0.14 if full_bleed else 0.28))
    horizon = np.linspace(0.45 if full_bleed else 0.72, 0.0, fade_h).reshape(-1, 1, 1)
    top_slice = tilted[:fade_h].astype(np.float32)
    bg_arr = np.array(bg_col, dtype=np.float32).reshape(1, 1, 3)
    tilted[:fade_h] = np.clip(top_slice * (1.0 - horizon) + bg_arr * horizon, 0, 255).astype(np.uint8)

    if theme == "antique_parchment":
        tilted = _draw_compass_rose(tilted)

    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_jpg), tilted, [int(cv2.IMWRITE_JPEG_QUALITY), 88])

    def _project_pt(px: float, py: float) -> tuple[float, float]:
        pt = np.array([[[px, py]]], dtype=np.float32)
        tp = cv2.perspectiveTransform(pt, H_mat)[0][0]
        return float(tp[0]), float(tp[1])

    projected_pins = []
    for p in flat_meta["pins"]:
        tx, ty = _project_pt(float(p.get("px", p.get("x", 0.0))), float(p.get("py", p.get("y", 0.0))))
        projected_pins.append({
            "id": p.get("id", p["label"]),
            "label": p["label"],
            "lat": p["lat"],
            "lon": p["lon"],
            "x_pct": round(tx / w * 100.0, 2),
            "y_pct": round(ty / h * 100.0, 2),
        })

    route_svg_path = ""
    total_km = 0.0
    if route_coords and len(route_coords) >= 2:
        cx_w, cy_w = geo_map.latlon_to_world_px(center_lat, center_lon, zoom, 256)
        left_w = cx_w - w / 2.0
        top_w = cy_w - h / 2.0
        pts_1000 = []
        for idx, (lat, lon) in enumerate(route_coords):
            if idx > 0:
                total_km += haversine_km(route_coords[idx - 1][0], route_coords[idx - 1][1], lat, lon)
            wx, wy = geo_map.latlon_to_world_px(lat, lon, zoom, 256)
            tx, ty = _project_pt(wx - left_w, wy - top_w)
            pts_1000.append((tx / w * 1000.0, ty / h * 1000.0))
        route_svg_path = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in pts_1000)

    return {
        "map_jpg": str(out_jpg),
        "theme": theme,
        "size_kb": round(out_jpg.stat().st_size / 1024.0, 1),
        "pins": projected_pins,
        "route_path": route_svg_path,
        "total_distance_km": round(total_km, 1),
    }
