#!/usr/bin/env python3
"""
HyperFrames Studio v12.0 — Broadcast Cartography Engine (`cartography_pro.py`)
Vox / Johnny Harris style 9:16 (1080x1920 logical, 1600x2844 supersampled basemap)
deterministic cartography generator with ZERO WebGL blank-frame risk.

Produces layered broadcast map assets + GSAP-ready SVG & HTML fragments:
  1. High-Res Composite Basemap (`base_map.jpg`, 1600x2844):
     Esri World Imagery (selectively graded to crisp tactical charcoal-slate relief
     with CLAHE topography & unsharp detail — zero muddy dark green!)
     + Esri World Transportation real highway/road network overlay
     + Optional subtle CartoDB Dark-Only Labels (@2x).
  2. Exact Thailand 77-Province GeoJSON Polygons (`svg_provinces`):
     Projected via exact Web Mercator math into the basemap coordinate space with
     Douglas-Peucker simplification, glowing animated highlight borders + tactical
     red/amber fills + dimmed neighbor outlines + Thai province labels.
  3. Tactical Cartography Overlays (100% vector SVG + HTML, GSAP-animatable):
     - Animated concentric radar pulse rings (`<circle class="v12-radar-ring">`)
     - Multi-layer glowing Catmull-Rom Bezier route splines + moving convoy
       truck/arrow markers (`<g class="v12-mover">`) + live Haversine distance
       telemetry (`0 -> XXX กม.`)
     - Circular 10x Satellite Zoom Loupe (`loupe_crop.jpg`, z=14 Esri satellite)
       with 260x260 targeting reticle, crosshair, pulsing center dot, dashed
       connector line from the pin, and lat/lon coordinate stamp
     - Vector Compass Rose, Perimeter Lat/Lon Grid Ticks, and mathematically
       exact Dynamic Scale Bar (`50 กม.`)
     - Multi-stage 3D Perspective Camera Choreography (`start_transform` ->
       `mid_transform` -> `end_transform`) for Johnny Harris drone flyover feel.
"""

from __future__ import annotations

import concurrent.futures
import html
import io
import json
import math
import re
import time
import urllib.request
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageEnhance, ImageFilter

# ---------------------------------------------------------------------------
# Paths & Constants
# ---------------------------------------------------------------------------

ENGINE_DIR = Path(__file__).resolve().parent
DEFAULT_GEOJSON_PATH = ENGINE_DIR / "data" / "thailand_provinces.geojson"
TILE_CACHE_DIR = ENGINE_DIR / "data" / ".tile_cache"

LOGICAL_W = 1080
LOGICAL_H = 1920

TILE_PROVIDERS: dict[str, dict[str, Any]] = {
    "esri_sat": {
        "url": "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        "max_zoom": 17,
        "tile_size": 256,
        "rgba": False,
    },
    "esri_transport": {
        "url": "https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Transportation/MapServer/tile/{z}/{y}/{x}",
        "max_zoom": 16,
        "tile_size": 256,
        "rgba": True,
    },
    "esri_dark_base": {
        "url": "https://services.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}",
        "max_zoom": 16,
        "tile_size": 256,
        "rgba": False,
    },
    "esri_dark_ref": {
        "url": "https://services.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}",
        "max_zoom": 16,
        "tile_size": 256,
        "rgba": True,
    },
    "esri_boundaries": {
        "url": "https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}",
        "max_zoom": 16,
        "tile_size": 256,
        "rgba": True,
    },
}

EASTERN_8_PROVINCES: list[str] = [
    "Chachoengsao",
    "Chonburi",
    "Rayong",
    "Chanthaburi",
    "Trat",
    "Prachin Buri",
    "Sa Kaeo",
    "Nakhon Nayok",
]

PROVINCE_ALIASES: dict[str, str] = {
    "bangkokmetropolis": "bangkok",
    "krungthep": "bangkok",
    "krungthepmahanakhon": "bangkok",
    "กทม": "bangkok",
    "กรุงเทพ": "bangkok",
    "chonburi": "chonburi",
    "prachinburi": "prachinburi",
    "sakaeo": "sakaeo",
    "samutprakan": "samutprakan",
    "samutsakhon": "samutsakhon",
    "samutsongkhram": "samutsongkhram",
    "nakhonpathom": "nakhonpathom",
    "nakhonnayok": "nakhonnayok",
    "nakhonratchasima": "nakhonratchasima",
    "korat": "nakhonratchasima",
    "ayutthaya": "phranakhonsiayutthaya",
    "phranakhonsiayutthaya": "phranakhonsiayutthaya",
    "buriram": "buriram",
    "sisaket": "sisaket",
    "chiangmai": "chiangmai",
    "chiangrai": "chiangrai",
    "phitsanulok": "phitsanulok",
    "lopburi": "lopburi",
    "phetchaburi": "phetchaburi",
    "prachubkhirikhan": "prachuapkhirikhan",
    "prachuapkhirikhan": "prachuapkhirikhan",
}

_GEOJSON_CACHE: dict[str, dict[str, Any]] = {}


# ---------------------------------------------------------------------------
# Web Mercator & Geodesic Math
# ---------------------------------------------------------------------------


def latlon_to_world_px(lat: float, lon: float, zoom: float, tile_size: int = 256) -> tuple[float, float]:
    """Convert WGS84 (lat, lon) to continuous Web Mercator pixel coordinates at float zoom."""
    lat_clamped = max(-85.05112878, min(85.05112878, lat))
    n = 2.0 ** zoom
    x = (lon + 180.0) / 360.0 * n * tile_size
    lat_rad = math.radians(lat_clamped)
    y = (1.0 - math.log(math.tan(lat_rad) + 1.0 / math.cos(lat_rad)) / math.pi) / 2.0 * n * tile_size
    return x, y


def world_px_to_latlon(wx: float, wy: float, zoom: float, tile_size: int = 256) -> tuple[float, float]:
    """Inverse Web Mercator projection from continuous pixel coords back to (lat, lon)."""
    n = 2.0 ** zoom
    lon = (wx / (n * tile_size)) * 360.0 - 180.0
    lat_rad = math.atan(math.sinh(math.pi * (1.0 - 2.0 * wy / (n * tile_size))))
    lat = math.degrees(lat_rad)
    return lat, lon


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometers between two WGS84 coordinates."""
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))


def meters_per_pixel(lat: float, zoom: float) -> float:
    """Ground resolution in meters/pixel at given latitude and float zoom (256px Web Mercator)."""
    return 156543.03392804097 * math.cos(math.radians(lat)) / (2.0 ** zoom)


def format_coord_stamp(lat: float, lon: float) -> str:
    """Format tactical broadcast coordinate string, e.g. '13.95°N 101.72°E'."""
    ns = "N" if lat >= 0 else "S"
    ew = "E" if lon >= 0 else "W"
    return f"{abs(lat):.2f}°{ns} {abs(lon):.2f}°{ew}"


# ---------------------------------------------------------------------------
# Thailand GeoJSON Handling
# ---------------------------------------------------------------------------


def normalize_province_name(name: str) -> str:
    """Normalize English/Thai province names so 'Chon Buri', 'Chonburi', 'ชลบุรี' all match."""
    cleaned = re.sub(r"[\s\-_\.]+", "", str(name).strip().lower())
    return PROVINCE_ALIASES.get(cleaned, cleaned)


def load_thailand_provinces(geojson_path: Path | str | None = None) -> dict[str, Any]:
    """Load and cache Thailand 77-province GeoJSON FeatureCollection."""
    path = Path(geojson_path) if geojson_path else DEFAULT_GEOJSON_PATH
    key = str(path.resolve())
    if key not in _GEOJSON_CACHE:
        if not path.exists():
            raise FileNotFoundError(
                f"Thailand GeoJSON not found at {path}. "
                "Expected 77-province FeatureCollection at v12_engine/data/thailand_provinces.geojson"
            )
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("type") != "FeatureCollection" or len(data.get("features", [])) < 70:
            raise ValueError(f"Invalid Thailand GeoJSON at {path}: expected FeatureCollection with >=70 features")
        _GEOJSON_CACHE[key] = data
    return _GEOJSON_CACHE[key]


def _feature_name_keys(props: dict[str, Any]) -> tuple[str, str, str]:
    """Extract (pro_en, pro_th, pro_code) across common Thailand GeoJSON schemas."""
    en = str(props.get("pro_en") or props.get("NAME_1") or props.get("name") or "")
    th = str(props.get("pro_th") or props.get("name_th") or en)
    code = str(props.get("pro_code") or props.get("ID_1") or "")
    return en, th, code


def match_province_feature(props: dict[str, Any], targets_norm: set[str]) -> bool:
    """Return True if feature matches any normalized target province name or code."""
    en, th, code = _feature_name_keys(props)
    candidates = {
        normalize_province_name(en),
        normalize_province_name(th),
        code.strip().lower(),
    }
    return bool(candidates & targets_norm)


def _iter_polygon_rings(geometry: dict[str, Any]) -> list[list[list[float]]]:
    """Return list of outer rings (each ring is list of [lon, lat]) for Polygon or MultiPolygon."""
    gtype = geometry.get("type")
    coords = geometry.get("coordinates", [])
    rings: list[list[list[float]]] = []
    if gtype == "Polygon" and coords:
        rings.append(coords[0])
    elif gtype == "MultiPolygon":
        for poly in coords:
            if poly:
                rings.append(poly[0])
    return rings


def douglas_peucker(pts: list[tuple[float, float]], eps: float = 1.15) -> list[tuple[float, float]]:
    """Fast iterative Ramer-Douglas-Peucker polyline simplification in screen pixel units."""
    if len(pts) <= 3:
        return pts
    keep = [False] * len(pts)
    keep[0] = True
    keep[-1] = True
    stack: list[tuple[int, int]] = [(0, len(pts) - 1)]
    eps_sq = eps * eps

    while stack:
        i0, i1 = stack.pop()
        if i1 <= i0 + 1:
            continue
        x0, y0 = pts[i0]
        x1, y1 = pts[i1]
        dx = x1 - x0
        dy = y1 - y0
        seg_len_sq = dx * dx + dy * dy
        max_d_sq = -1.0
        max_idx = -1
        for i in range(i0 + 1, i1):
            px, py = pts[i]
            if seg_len_sq == 0.0:
                d_sq = (px - x0) ** 2 + (py - y0) ** 2
            else:
                t = max(0.0, min(1.0, ((px - x0) * dx + (py - y0) * dy) / seg_len_sq))
                proj_x = x0 + t * dx
                proj_y = y0 + t * dy
                d_sq = (px - proj_x) ** 2 + (py - proj_y) ** 2
            if d_sq > max_d_sq:
                max_d_sq = d_sq
                max_idx = i
        if max_d_sq > eps_sq and max_idx != -1:
            keep[max_idx] = True
            stack.append((i0, max_idx))
            stack.append((max_idx, i1))

    return [p for p, k in zip(pts, keep) if k]


def _polyline_length(pts: list[tuple[float, float]]) -> float:
    total = 0.0
    for i in range(1, len(pts)):
        total += math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])
    return total


def catmull_rom_to_svg_bezier(pts: list[tuple[float, float]], tension: float = 0.38) -> str:
    """
    Convert a sequence of (x, y) waypoints into a smooth SVG Cubic Bezier path
    that passes EXACTLY through every waypoint with controlled highway-hugging tension.
    """
    if not pts:
        return ""
    if len(pts) == 1:
        return f"M {pts[0][0]:.1f} {pts[0][1]:.1f}"
    if len(pts) == 2:
        # Subtle editorial arc between two points so even 2-point routes feel organic
        x0, y0 = pts[0]
        x1, y1 = pts[1]
        mx, my = (x0 + x1) * 0.5, (y0 + y1) * 0.5
        dx, dy = x1 - x0, y1 - y0
        cx = mx - dy * 0.14
        cy = my + dx * 0.14
        return f"M {x0:.1f} {y0:.1f} Q {cx:.1f} {cy:.1f} {x1:.1f} {y1:.1f}"

    cmds = [f"M {pts[0][0]:.1f} {pts[0][1]:.1f}"]
    n = len(pts)
    alpha = tension / 3.0
    for i in range(n - 1):
        p0 = pts[i - 1] if i > 0 else pts[i]
        p1 = pts[i]
        p2 = pts[i + 1]
        p3 = pts[i + 2] if i + 2 < n else pts[i + 1]

        c1x = p1[0] + (p2[0] - p0[0]) * alpha
        c1y = p1[1] + (p2[1] - p0[1]) * alpha
        c2x = p2[0] - (p3[0] - p1[0]) * alpha
        c2y = p2[1] - (p3[1] - p1[1]) * alpha
        cmds.append(f"C {c1x:.1f} {c1y:.1f}, {c2x:.1f} {c2y:.1f}, {p2[0]:.1f} {p2[1]:.1f}")
    return " ".join(cmds)


# ---------------------------------------------------------------------------
# Parallel Tile Fetching & Multi-Layer Basemap Stitching
# ---------------------------------------------------------------------------


def _fetch_single_tile(provider_key: str, z: int, x: int, y: int) -> Image.Image:
    spec = TILE_PROVIDERS[provider_key]
    rgba = spec["rgba"]
    TILE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    ext = "png" if rgba else "jpg"
    cache_file = TILE_CACHE_DIR / f"{provider_key}_{z}_{x}_{y}.{ext}"

    raw: bytes | None = None
    if cache_file.exists() and cache_file.stat().st_size > 100:
        raw = cache_file.read_bytes()
    else:
        url = spec["url"].format(z=z, x=x, y=y)
        last_err: Exception | None = None
        for attempt in range(3):
            try:
                req = urllib.request.Request(
                    url,
                    headers={"User-Agent": "HyperFramesStudio/12.0 (+cartography_pro)"},
                )
                with urllib.request.urlopen(req, timeout=18) as resp:
                    raw = resp.read()
                if raw and len(raw) > 100:
                    cache_file.write_bytes(raw)
                    break
            except Exception as exc:
                last_err = exc
                time.sleep(0.35 * (attempt + 1))
        if not raw:
            if rgba:
                return Image.new("RGBA", (256, 256), (0, 0, 0, 0))
            raise RuntimeError(f"Failed to fetch tile {provider_key} {z}/{x}/{y}: {last_err}")

    img = Image.open(io.BytesIO(raw))
    img = img.convert("RGBA" if rgba else "RGB")
    if img.size != (256, 256):
        # Always normalize rasterized tiles to logical 256px grid; Carto @2x stays 512 if caller wants,
        # handled cleanly in stitch_tile_layer via target_tile_px.
        pass
    return img


def stitch_tile_layer(
    provider_key: str,
    center_lat: float,
    center_lon: float,
    zoom: float,
    width: int,
    height: int,
) -> Image.Image:
    """
    Stitch Web Mercator tiles at exact float `zoom` into `(width, height)`.
    Uses ceil(zoom) supersampling + Lanczos resampling for razor-sharp framing
    and 100% mathematical alignment with `latlon_to_world_px(lat, lon, zoom)`.
    """
    spec = TILE_PROVIDERS[provider_key]
    rgba = spec["rgba"]
    tile_px = spec["tile_size"]  # 256 for Esri, 512 for Carto @2x
    max_z = spec["max_zoom"]

    tile_z = min(max_z, max(2, int(math.ceil(zoom))))
    # Logical 256px world coordinates at target float zoom
    cx_f, cy_f = latlon_to_world_px(center_lat, center_lon, zoom, 256)
    left_f = cx_f - width / 2.0
    top_f = cy_f - height / 2.0

    # Scale factor from float zoom (256px basis) to tile_z (tile_px basis)
    scale = (2.0 ** (tile_z - zoom)) * (tile_px / 256.0)
    left_t = left_f * scale
    top_t = top_f * scale
    right_t = (left_f + width) * scale
    bottom_t = (top_f + height) * scale

    tx_min = int(math.floor(left_t / tile_px))
    tx_max = int(math.floor((right_t - 1e-6) / tile_px))
    ty_min = int(math.floor(top_t / tile_px))
    ty_max = int(math.floor((bottom_t - 1e-6) / tile_px))

    n_tiles = 2 ** tile_z
    grid_w = (tx_max - tx_min + 1) * tile_px
    grid_h = (ty_max - ty_min + 1) * tile_px

    mode = "RGBA" if rgba else "RGB"
    bg = (0, 0, 0, 0) if rgba else (14, 22, 34)
    stitched = Image.new(mode, (grid_w, grid_h), bg)

    coords_to_fetch: list[tuple[int, int, int]] = []
    for tx in range(tx_min, tx_max + 1):
        for ty in range(ty_min, ty_max + 1):
            if 0 <= ty < n_tiles:
                coords_to_fetch.append((tx, ty, tx % n_tiles))

    def _worker(item: tuple[int, int, int]) -> tuple[int, int, Image.Image]:
        tx, ty, wx = item
        tile = _fetch_single_tile(provider_key, tile_z, wx, ty)
        if tile.size != (tile_px, tile_px):
            tile = tile.resize((tile_px, tile_px), Image.Resampling.LANCZOS)
        return tx, ty, tile

    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        for tx, ty, tile in pool.map(_worker, coords_to_fetch):
            px = (tx - tx_min) * tile_px
            py = (ty - ty_min) * tile_px
            stitched.paste(tile, (px, py))

    # Exact sub-grid crop matching [left_t, right_t] x [top_t, bottom_t]
    crop_x0 = int(round(left_t - tx_min * tile_px))
    crop_y0 = int(round(top_t - ty_min * tile_px))
    crop_x1 = int(round(right_t - tx_min * tile_px))
    crop_y1 = int(round(bottom_t - ty_min * tile_px))

    cropped = stitched.crop((crop_x0, crop_y0, crop_x1, crop_y1))
    if cropped.size != (width, height):
        cropped = cropped.resize((width, height), Image.Resampling.LANCZOS)
    return cropped


def _grade_tactical_satellite(sat_pil: Image.Image) -> np.ndarray:
    """
    Transform raw Esri World Imagery into crisp Vox / Johnny Harris tactical slate relief.
    Eliminates muddy dark green while making coastlines, ocean depth, mountain ridges,
    rivers, and urban corridors razor-sharp!
    Returns BGR uint8 numpy array.
    """
    bgr = cv2.cvtColor(np.array(sat_pil.convert("RGB")), cv2.COLOR_RGB2BGR)

    # 1. Local relief contrast enhancement in LAB space (makes mountains & rivers pop!)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.3, tileGridSize=(8, 8))
    l_enh = clahe.apply(l_ch)
    bgr_relief = cv2.cvtColor(cv2.merge([l_enh, a_ch, b_ch]), cv2.COLOR_LAB2BGR)

    # 2. Selective HSV color sculpting: neutralize muddy jungle green into cool architectural slate,
    #    preserve deep oceanic navy-teal for water, brighten dry ridges & urban areas.
    hsv = cv2.cvtColor(bgr_relief, cv2.COLOR_BGR2HSV).astype(np.float32)
    h_ch, s_ch, v_ch = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]

    # Green vegetation band in OpenCV HSV (0-180 scale): approx 26..92
    green_mask = np.clip(1.0 - np.abs(h_ch - 56.0) / 34.0, 0.0, 1.0)
    # Ocean/water band: approx 90..135
    water_mask = np.clip(1.0 - np.abs(h_ch - 110.0) / 26.0, 0.0, 1.0)

    # Pull green saturation strongly down (anti-muddy-green!) and shift hue slightly toward cool steel-blue
    s_ch = s_ch * (1.0 - 0.68 * green_mask)
    s_ch = s_ch * (1.0 - 0.18 * (1.0 - water_mask))
    h_ch = np.where(green_mask > 0.2, h_ch + 28.0 * green_mask, h_ch) % 180.0

    # Keep land readable (charcoal-slate) and ocean distinctly deep dark navy
    v_ch = np.clip(v_ch * (0.76 - 0.16 * water_mask) + 12.0 * (1.0 - water_mask), 10, 235)

    graded = cv2.cvtColor(np.stack([h_ch, np.clip(s_ch, 0, 255), v_ch], axis=2).astype(np.uint8), cv2.COLOR_HSV2BGR)

    # 3. Cool broadcast dark-slate color balance (subtle steel-navy shadow tint)
    b_f, g_f, r_f = cv2.split(graded.astype(np.float32))
    r_f = np.clip(r_f * 0.90 + 5.0, 0, 255)
    g_f = np.clip(g_f * 0.94 + 8.0, 0, 255)
    b_f = np.clip(b_f * 1.08 + 16.0, 0, 255)
    graded = cv2.merge([b_f, g_f, r_f]).astype(np.uint8)

    # 4. Crisp unsharp mask for razor-sharp coastlines & terrain ridges
    blur = cv2.GaussianBlur(graded, (0, 0), sigmaX=1.35)
    sharp = cv2.addWeighted(graded, 1.42, blur, -0.42, 0)
    return sharp


def _composite_rgba_layer(
    base_bgr: np.ndarray,
    overlay_rgba: Image.Image,
    opacity: float = 0.55,
    tint_bgr: tuple[float, float, float] | None = None,
    boost_alpha: float = 1.0,
) -> np.ndarray:
    """Alpha-composite an RGBA tile layer (roads or labels) cleanly onto a BGR basemap."""
    ov = np.array(overlay_rgba.convert("RGBA")).astype(np.float32)
    ov_bgr = ov[:, :, [2, 1, 0]]
    alpha = np.clip((ov[:, :, 3:4] / 255.0) * boost_alpha, 0.0, 1.0) * opacity

    if tint_bgr is not None:
        tint = np.array(tint_bgr, dtype=np.float32).reshape(1, 1, 3)
        # Preserve luminance nuance of the road/label overlay while shifting toward crisp tint
        lum = np.mean(ov_bgr, axis=2, keepdims=True) / 255.0
        ov_bgr = np.clip(tint * (0.55 + 0.65 * lum), 0, 255)

    out = base_bgr.astype(np.float32) * (1.0 - alpha) + ov_bgr * alpha
    return np.clip(out, 0, 255).astype(np.uint8)


def _apply_subtle_edge_vignette(bgr: np.ndarray, strength: float = 0.28) -> np.ndarray:
    """Gentle edge framing vignette that keeps central map topography 100% crisp."""
    h, w = bgr.shape[:2]
    yy, xx = np.ogrid[:h, :w]
    nx = (xx - w * 0.5) / (w * 0.5)
    ny = (yy - h * 0.5) / (h * 0.5)
    dist = np.sqrt(nx * nx * 0.85 + ny * ny)
    vig = 1.0 - strength * np.clip((dist - 0.68) / 0.55, 0.0, 1.0) ** 1.8
    return np.clip(bgr.astype(np.float32) * vig[:, :, None], 0, 255).astype(np.uint8)


def render_composite_basemap(
    out_jpg: Path,
    center_lat: float,
    center_lon: float,
    zoom: float,
    width: int = 1600,
    height: int = 2844,
    style: str = "tactical_hybrid",
    show_basemap_labels: bool = True,
) -> dict[str, Any]:
    """
    Build the high-res supersampled composite basemap (`base_map.jpg`).
    100% watermark-free Esri ArcGIS tile stack!
    Styles:
      - 'tactical_hybrid' (default): Graded Esri World Imagery + subtle Esri Dark Gray structure
                                     + Esri World Transportation Roads + optional Esri Dark Reference Labels.
      - 'carto_dark' / 'esri_dark':  Esri World Dark Gray Base + Esri Roads + Esri Dark Reference Labels.
      - 'satellite_clean':           Crisp natural-contrast Esri Satellite + Esri Roads.
    """
    if style in ("carto_dark", "esri_dark"):
        dark_pil = stitch_tile_layer("esri_dark_base", center_lat, center_lon, zoom, width, height)
        base_bgr = cv2.cvtColor(np.array(dark_pil.convert("RGB")), cv2.COLOR_RGB2BGR)
        # Lift slight contrast so coastlines & dark water vs land are unmistakable
        base_bgr = cv2.convertScaleAbs(base_bgr, alpha=1.22, beta=8)
        roads_rgba = stitch_tile_layer("esri_transport", center_lat, center_lon, zoom, width, height)
        base_bgr = _composite_rgba_layer(
            base_bgr, roads_rgba, opacity=0.58, tint_bgr=(175, 210, 240), boost_alpha=1.25
        )
    elif style == "satellite_clean":
        sat_pil = stitch_tile_layer("esri_sat", center_lat, center_lon, zoom, width, height)
        sat_pil = ImageEnhance.Contrast(sat_pil).enhance(1.16)
        sat_pil = ImageEnhance.Color(sat_pil).enhance(0.88)
        sat_pil = ImageEnhance.Brightness(sat_pil).enhance(0.86)
        base_bgr = cv2.cvtColor(np.array(sat_pil.convert("RGB")), cv2.COLOR_RGB2BGR)
        roads_rgba = stitch_tile_layer("esri_transport", center_lat, center_lon, zoom, width, height)
        base_bgr = _composite_rgba_layer(
            base_bgr, roads_rgba, opacity=0.48, tint_bgr=(215, 232, 248), boost_alpha=1.15
        )
    else:
        # Default: Vox / Johnny Harris 'tactical_hybrid' (100% watermark-free Esri composite!)
        sat_pil = stitch_tile_layer("esri_sat", center_lat, center_lon, zoom, width, height)
        base_bgr = _grade_tactical_satellite(sat_pil)
        # Subtle 12% Esri Dark Gray Base blend sharpens water/land boundaries & coastal contrast
        dark_pil = stitch_tile_layer("esri_dark_base", center_lat, center_lon, zoom, width, height)
        dark_bgr = cv2.cvtColor(np.array(dark_pil.convert("RGB")), cv2.COLOR_RGB2BGR)
        base_bgr = cv2.addWeighted(base_bgr, 0.88, dark_bgr, 0.12, 3)

        # Razor-sharp real highway & road network overlay (warm tactical silver-amber)
        roads_rgba = stitch_tile_layer("esri_transport", center_lat, center_lon, zoom, width, height)
        base_bgr = _composite_rgba_layer(
            base_bgr, roads_rgba, opacity=0.64, tint_bgr=(192, 220, 248), boost_alpha=1.35
        )

    if show_basemap_labels:
        labels_rgba = stitch_tile_layer("esri_dark_ref", center_lat, center_lon, zoom, width, height)
        base_bgr = _composite_rgba_layer(
            base_bgr, labels_rgba, opacity=0.40, tint_bgr=(212, 226, 242), boost_alpha=1.15
        )

    base_bgr = _apply_subtle_edge_vignette(base_bgr, strength=0.26)

    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_jpg), base_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 92])

    return {
        "path": str(out_jpg),
        "width": width,
        "height": height,
        "style": style,
        "size_kb": round(out_jpg.stat().st_size / 1024.0, 1),
    }


def render_satellite_loupe(
    out_jpg: Path,
    lat: float,
    lon: float,
    loupe_zoom: int = 14,
    size_px: int = 520,
) -> dict[str, Any]:
    """
    Fetch a razor-sharp high-zoom (z=14) Esri World Imagery satellite crop
    centered on the exact hotspot `(lat, lon)` for the circular 10x Satellite Zoom Loupe.
    """
    sat_pil = stitch_tile_layer("esri_sat", lat, lon, float(loupe_zoom), size_px, size_px)
    roads_rgba = stitch_tile_layer("esri_transport", lat, lon, float(loupe_zoom), size_px, size_px)

    # Vivid, high-detail reconnaissance clarity (contrast + unsharp, NOT darkened like basemap)
    sat_pil = ImageEnhance.Contrast(sat_pil).enhance(1.18)
    sat_pil = ImageEnhance.Color(sat_pil).enhance(1.08)
    sat_pil = sat_pil.filter(ImageFilter.UnsharpMask(radius=1.4, percent=135, threshold=2))

    bgr = cv2.cvtColor(np.array(sat_pil.convert("RGB")), cv2.COLOR_RGB2BGR)
    bgr = _composite_rgba_layer(bgr, roads_rgba, opacity=0.28, tint_bgr=(230, 240, 255), boost_alpha=1.0)

    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_jpg), bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 93])

    return {
        "path": str(out_jpg),
        "lat": lat,
        "lon": lon,
        "zoom": loupe_zoom,
        "size_px": size_px,
        "coord_stamp": format_coord_stamp(lat, lon),
        "size_kb": round(out_jpg.stat().st_size / 1024.0, 1),
    }


# ---------------------------------------------------------------------------
# Auto-Framing, Scale Bar, Loupe Placement & 3D Camera Choreography
# ---------------------------------------------------------------------------


def _compute_auto_viewport(
    geojson: dict[str, Any],
    highlight_norm: set[str],
    pins: list[dict[str, Any]],
    routes: list[dict[str, Any]],
    width: int,
    height: int,
) -> tuple[float, float, float]:
    """
    Compute optimal `(center_lat, center_lon, zoom_float)` framing all highlighted
    provinces, pins, and route waypoints cleanly inside mobile 9:16 safe bounds
    (reserving top 14% for title & bottom 22% for Thai subtitles).
    """
    lats: list[float] = []
    lons: list[float] = []

    for p in pins:
        lats.append(float(p["lat"]))
        lons.append(float(p["lon"]))

    for r in routes:
        for lat, lon in r.get("coords", []):
            lats.append(float(lat))
            lons.append(float(lon))

    if highlight_norm:
        for feat in geojson["features"]:
            if match_province_feature(feat.get("properties", {}), highlight_norm):
                for ring in _iter_polygon_rings(feat["geometry"]):
                    for lon, lat in ring[::4]:
                        lats.append(float(lat))
                        lons.append(float(lon))

    if not lats or not lons:
        # Default central Thailand overview
        return 13.85, 100.95, 7.6

    lat_min, lat_max = min(lats), max(lats)
    lon_min, lon_max = min(lons), max(lons)

    # Bias vertical center slightly south so subject sits in the visual upper-middle (y ~ 22%..68%),
    # cleanly clear of the bottom subtitle safe zone (bottom: 355px)!
    lat_span = max(0.35, lat_max - lat_min)
    lon_span = max(0.35, lon_max - lon_min)
    center_lon = (lon_min + lon_max) * 0.5
    center_lat = (lat_min + lat_max) * 0.5 - lat_span * 0.12

    # Find largest float zoom where bbox fits comfortably inside 68% width & 48% height
    usable_w = width * 0.68
    usable_h = height * 0.46
    best_z = 7.0
    for z_step in range(55, 130):
        z = z_step / 10.0
        x0, y0 = latlon_to_world_px(lat_max, lon_min, z, 256)
        x1, y1 = latlon_to_world_px(lat_min, lon_max, z, 256)
        if abs(x1 - x0) <= usable_w and abs(y1 - y0) <= usable_h:
            best_z = z
        else:
            break

    return round(center_lat, 5), round(center_lon, 5), round(max(6.2, min(11.5, best_z)), 2)


def _compute_dynamic_scale_bar(center_lat: float, zoom: float, basemap_width: int) -> dict[str, Any]:
    """
    Compute a mathematically accurate dynamic scale bar in logical 1080px SVG coordinates.
    Picks a clean round distance (5, 10, 20, 25, 50, 100, 200 กม.) whose rendered bar
    falls in the crisp 140px..250px range.
    """
    m_per_basemap_px = meters_per_pixel(center_lat, zoom)
    # Convert from basemap pixel scale to logical 1080px SVG scale
    m_per_svg_px = m_per_basemap_px * (basemap_width / float(LOGICAL_W))

    candidates_km = [2, 5, 10, 20, 25, 50, 100, 200, 250, 500]
    chosen_km = 50
    best_diff = 1e9
    for km in candidates_km:
        px = (km * 1000.0) / m_per_svg_px
        diff = abs(px - 185.0)
        if 110.0 <= px <= 275.0 and diff < best_diff:
            best_diff = diff
            chosen_km = km

    bar_px = (chosen_km * 1000.0) / m_per_svg_px
    return {
        "km": chosen_km,
        "label_th": f"{chosen_km} กม.",
        "label_en": f"{chosen_km} km",
        "width_px": round(bar_px, 1),
        "meters_per_svg_px": round(m_per_svg_px, 2),
    }


def _choose_loupe_position(
    target_px: tuple[float, float],
    all_points: list[tuple[float, float]],
    explicit_pos: tuple[float, float] | None = None,
) -> tuple[float, float]:
    """
    Place the 260x260 circular satellite loupe (radius=130) in an uncluttered safe zone
    between y=340 and y=1320 (clear of top header & bottom subtitle zone at y>1480).
    """
    if explicit_pos is not None:
        return float(explicit_pos[0]), float(explicit_pos[1])

    candidates = [
        (850.0, 470.0),   # Top-right below compass
        (230.0, 470.0),   # Top-left
        (850.0, 1180.0),  # Mid-lower right (above subtitle zone)
        (230.0, 1180.0),  # Mid-lower left (above subtitle zone)
        (845.0, 780.0),   # Mid right
        (235.0, 780.0),   # Mid left
    ]

    best_pos = candidates[0]
    best_score = -1e9
    tx, ty = target_px
    for cx, cy in candidates:
        # Distance to nearest pin/route point (want breathing room >= 210px)
        min_dist = min((math.hypot(cx - px, cy - py) for px, py in all_points), default=400.0)
        # Distance to target pin (want clear connector line: 220..520px ideal)
        t_dist = math.hypot(cx - tx, cy - ty)
        connector_bonus = -abs(t_dist - 360.0) * 0.45
        score = min(min_dist, 380.0) * 1.4 + connector_bonus
        if score > best_score:
            best_score = score
            best_pos = (cx, cy)
    return best_pos


def _compute_camera_choreography(
    focus_points: list[tuple[float, float]],
    primary_pt: tuple[float, float],
) -> dict[str, Any]:
    """
    Compute 3-stage Johnny Harris 3D perspective camera choreography metadata.
    Keeps transforms safely within the supersampled 1600x2844 basemap bounds
    so there are ZERO blank borders or WebGL frame drops!
    """
    if focus_points:
        avg_x = sum(p[0] for p in focus_points) / len(focus_points)
        avg_y = sum(p[1] for p in focus_points) / len(focus_points)
    else:
        avg_x, avg_y = LOGICAL_W * 0.5, LOGICAL_H * 0.44

    px, py = primary_pt

    # Compute pan offset to nudge subject toward optical center (540, 820) — clear of subtitles!
    def _clamped_pan(target_x: float, target_y: float, scale: float) -> tuple[float, float]:
        max_dx = (scale - 1.0) * LOGICAL_W * 0.42
        max_dy = (scale - 1.0) * LOGICAL_H * 0.38
        dx = max(-max_dx, min(max_dx, (540.0 - target_x) * 0.55))
        dy = max(-max_dy, min(max_dy, (820.0 - target_y) * 0.45))
        return round(dx, 1), round(dy, 1)

    mid_scale = 1.28
    mid_x, mid_y = _clamped_pan(avg_x, avg_y, mid_scale)

    end_scale = 1.42
    end_x, end_y = _clamped_pan(px * 0.65 + avg_x * 0.35, py * 0.65 + avg_y * 0.35, end_scale)

    perspective = 1400
    origin = "50% 45%"

    def _stage(
        label: str,
        scale: float,
        x: float,
        y: float,
        rx: float,
        ry: float,
        rz: float,
        t_pct: float,
    ) -> dict[str, Any]:
        css = (
            f"perspective({perspective}px) "
            f"translate3d({x}px, {y}px, 0px) "
            f"rotateX({rx}deg) rotateY({ry}deg) rotateZ({rz}deg) "
            f"scale({scale})"
        )
        return {
            "label": label,
            "timeline_pct": t_pct,
            "scale": scale,
            "x": x,
            "y": y,
            "rotateX": rx,
            "rotateY": ry,
            "rotateZ": rz,
            "perspective": perspective,
            "css": css,
        }

    return {
        "perspective_px": perspective,
        "transform_origin": origin,
        "start_transform": _stage("Wide Regional Overview", 1.04, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0),
        "mid_transform": _stage("3D Perspective Tilt — Corridor Flyover", mid_scale, mid_x, mid_y, 20.0, -3.5, -2.2, 0.45),
        "end_transform": _stage("Tight Tactical Focus — Hotspot & Route", end_scale, end_x, end_y, 12.0, 2.5, 1.2, 1.0),
    }


# ---------------------------------------------------------------------------
# SVG & HTML Broadcast Assembly
# ---------------------------------------------------------------------------


def _build_grid_ticks_svg(
    center_lat: float,
    center_lon: float,
    zoom: float,
    basemap_w: int,
    basemap_h: int,
) -> str:
    """Generate perimeter lat/lon coordinate ticks & subtle tactical graticule lines."""
    cx, cy = latlon_to_world_px(center_lat, center_lon, zoom, 256)
    left = cx - basemap_w / 2.0
    top = cy - basemap_h / 2.0
    sx = LOGICAL_W / float(basemap_w)
    sy = LOGICAL_H / float(basemap_h)

    lat_top, lon_left = world_px_to_latlon(left, top, zoom, 256)
    lat_bot, lon_right = world_px_to_latlon(left + basemap_w, top + basemap_h, zoom, 256)

    lon_span = abs(lon_right - lon_left)
    step = 0.5 if lon_span < 2.2 else (1.0 if lon_span < 5.5 else 2.0)

    parts = ['<g id="v12-layer-grid" class="v12-grid">']
    # Subtle outer tactical crosshair border frame
    parts.append(
        '<rect x="24" y="24" width="1032" height="1872" fill="none" '
        'stroke="rgba(186, 214, 245, 0.16)" stroke-width="1.2"/>'
    )

    lon_cur = math.ceil(lon_left / step) * step
    while lon_cur < lon_right:
        wx, _ = latlon_to_world_px(center_lat, lon_cur, zoom, 256)
        x_svg = (wx - left) * sx
        if 70 < x_svg < LOGICAL_W - 70:
            lbl = f"{lon_cur:.1f}°E" if step < 1.0 else f"{int(round(lon_cur))}°E"
            parts.append(
                f'<line x1="{x_svg:.1f}" y1="24" x2="{x_svg:.1f}" y2="1896" '
                'stroke="rgba(160, 198, 235, 0.09)" stroke-width="1" stroke-dasharray="4 10"/>'
            )
            parts.append(
                f'<line x1="{x_svg:.1f}" y1="24" x2="{x_svg:.1f}" y2="40" '
                'stroke="rgba(220, 238, 255, 0.55)" stroke-width="1.5"/>'
            )
            parts.append(
                f'<text x="{x_svg:.1f}" y="58" text-anchor="middle" '
                'font-family="JetBrains Mono, monospace" font-size="15" font-weight="600" '
                f'fill="rgba(205, 225, 248, 0.58)">{lbl}</text>'
            )
        lon_cur += step

    lat_cur = math.ceil(lat_bot / step) * step
    while lat_cur < lat_top:
        _, wy = latlon_to_world_px(lat_cur, center_lon, zoom, 256)
        y_svg = (wy - top) * sy
        if 100 < y_svg < LOGICAL_H - 140:
            lbl = f"{lat_cur:.1f}°N" if step < 1.0 else f"{int(round(lat_cur))}°N"
            parts.append(
                f'<line x1="24" y1="{y_svg:.1f}" x2="1056" y2="{y_svg:.1f}" '
                'stroke="rgba(160, 198, 235, 0.09)" stroke-width="1" stroke-dasharray="4 10"/>'
            )
            parts.append(
                f'<line x1="24" y1="{y_svg:.1f}" x2="40" y2="{y_svg:.1f}" '
                'stroke="rgba(220, 238, 255, 0.55)" stroke-width="1.5"/>'
            )
            parts.append(
                f'<text x="48" y="{y_svg + 5:.1f}" text-anchor="start" '
                'font-family="JetBrains Mono, monospace" font-size="15" font-weight="600" '
                f'fill="rgba(205, 225, 248, 0.58)">{lbl}</text>'
            )
        lat_cur += step

    parts.append("</g>")
    return "\n".join(parts)


def _build_compass_rose_svg(cx: float = 972.0, cy: float = 165.0) -> str:
    """Crisp editorial broadcast vector Compass Rose."""
    return f"""<g id="v12-compass-rose" class="v12-compass" transform="translate({cx:.1f}, {cy:.1f})">
  <circle r="48" fill="rgba(9, 15, 24, 0.72)" stroke="rgba(195, 220, 248, 0.45)" stroke-width="1.6"/>
  <circle r="40" fill="none" stroke="rgba(195, 220, 248, 0.22)" stroke-width="1" stroke-dasharray="3 5"/>
  <line x1="0" y1="-48" x2="0" y2="-38" stroke="#FF4D4D" stroke-width="2.4"/>
  <line x1="0" y1="38" x2="0" y2="48" stroke="rgba(215,232,250,0.65)" stroke-width="1.6"/>
  <line x1="-48" y1="0" x2="-38" y2="0" stroke="rgba(215,232,250,0.65)" stroke-width="1.6"/>
  <line x1="38" y1="0" x2="48" y2="0" stroke="rgba(215,232,250,0.65)" stroke-width="1.6"/>
  <polygon points="0,-31 -9,2 0,-4 9,2" fill="#FF3B30" stroke="#FFD6D6" stroke-width="0.8"/>
  <polygon points="0,31 -9,-2 0,4 9,-2" fill="rgba(190, 212, 236, 0.72)"/>
  <circle r="4" fill="#F8FAFC"/>
  <text x="0" y="-56" text-anchor="middle" font-family="JetBrains Mono, sans-serif" font-size="16" font-weight="800" fill="#FF5A52" letter-spacing="1">N</text>
  <text x="58" y="5" text-anchor="middle" font-family="JetBrains Mono, sans-serif" font-size="12" font-weight="700" fill="rgba(205,224,245,0.68)">E</text>
  <text x="-58" y="5" text-anchor="middle" font-family="JetBrains Mono, sans-serif" font-size="12" font-weight="700" fill="rgba(205,224,245,0.68)">W</text>
</g>"""


def _build_scale_bar_svg(scale_info: dict[str, Any], x: float = 58.0, y: float = 1365.0) -> str:
    """Mathematically accurate Dynamic Scale Bar placed cleanly above bottom subtitle safe zone."""
    w = float(scale_info["width_px"])
    half = w * 0.5
    q = w * 0.25
    lbl = html.escape(scale_info["label_th"])
    return f"""<g id="v12-scale-bar" class="v12-scale-bar" transform="translate({x:.1f}, {y:.1f})">
  <rect x="-14" y="-34" width="{w + 28:.1f}" height="60" rx="8" fill="rgba(9, 15, 24, 0.78)" stroke="rgba(190, 218, 246, 0.35)" stroke-width="1.2"/>
  <rect x="0" y="0" width="{q:.1f}" height="8" fill="#F8FAFC"/>
  <rect x="{q:.1f}" y="0" width="{q:.1f}" height="8" fill="#1E293B" stroke="#CBD5E1" stroke-width="1"/>
  <rect x="{half:.1f}" y="0" width="{half:.1f}" height="8" fill="#F59E0B"/>
  <line x1="0" y1="-6" x2="0" y2="12" stroke="#F8FAFC" stroke-width="1.8"/>
  <line x1="{half:.1f}" y1="-4" x2="{half:.1f}" y2="10" stroke="#CBD5E1" stroke-width="1.3"/>
  <line x1="{w:.1f}" y1="-6" x2="{w:.1f}" y2="12" stroke="#F59E0B" stroke-width="1.8"/>
  <text x="0" y="-12" font-family="JetBrains Mono, monospace" font-size="14" font-weight="700" fill="#CBD5E1">0</text>
  <text x="{w:.1f}" y="-12" text-anchor="end" font-family="Prompt, Noto Sans Thai, sans-serif" font-size="17" font-weight="800" fill="#FDE68A">{lbl}</text>
</g>"""


def _build_loupe_svg(
    loupe_meta: dict[str, Any],
    loupe_cx: float,
    loupe_cy: float,
    target_x: float,
    target_y: float,
    loupe_img_href: str,
    label_text: str = "",
) -> str:
    """
    Circular 260x260 (r=130) 10x Satellite Zoom Loupe with:
      - Dashed connector line + subtle magnification wedge from pin to loupe
      - Crisp circular clipped high-zoom Esri satellite image
      - Targeting reticle, rotating degree ticks, crosshair, pulsing crimson center dot
      - Lat/Lon coordinate stamp (e.g. '13.95°N 101.72°E')
    """
    r = 130.0
    dx = loupe_cx - target_x
    dy = loupe_cy - target_y
    dist = max(1.0, math.hypot(dx, dy))
    ux, uy = dx / dist, dy / dist

    # Edge point on loupe perimeter facing the target pin
    edge_x = loupe_cx - ux * (r + 6.0)
    edge_y = loupe_cy - uy * (r + 6.0)

    # Tangent cone lines for tactical magnifier look
    px_perp, py_perp = -uy, ux
    cone_x1 = loupe_cx + px_perp * (r * 0.72)
    cone_y1 = loupe_cy + py_perp * (r * 0.72)
    cone_x2 = loupe_cx - px_perp * (r * 0.72)
    cone_y2 = loupe_cy - py_perp * (r * 0.72)

    stamp = html.escape(loupe_meta["coord_stamp"])
    sub_lbl = html.escape(label_text) if label_text else "10× SAT MAGNIFIER"

    # Build 24 tick marks around targeting bezel
    ticks = []
    for deg in range(0, 360, 15):
        rad = math.radians(deg)
        r_in = r - (12 if deg % 45 == 0 else 6)
        r_out = r + 2
        x1, y1 = math.cos(rad) * r_in, math.sin(rad) * r_in
        x2, y2 = math.cos(rad) * r_out, math.sin(rad) * r_out
        sw = "2.2" if deg % 90 == 0 else "1.1"
        col = "#FF4D4D" if deg % 90 == 0 else "rgba(255, 220, 160, 0.55)"
        ticks.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{col}" stroke-width="{sw}"/>')

    return f"""<g id="v12-layer-loupe" class="v12-loupe-group">
  <!-- Magnification cone & dashed connector from pin -->
  <polygon class="v12-loupe-cone" points="{target_x:.1f},{target_y:.1f} {cone_x1:.1f},{cone_y1:.1f} {cone_x2:.1f},{cone_y2:.1f}"
           fill="rgba(255, 77, 77, 0.08)" stroke="rgba(255, 110, 80, 0.22)" stroke-width="1"/>
  <line class="v12-loupe-connector" x1="{target_x:.1f}" y1="{target_y:.1f}" x2="{edge_x:.1f}" y2="{edge_y:.1f}"
        stroke="#FFD166" stroke-width="2.4" stroke-dasharray="8 6" filter="url(#v12-glow-gold)"/>
  <circle cx="{edge_x:.1f}" cy="{edge_y:.1f}" r="5" fill="#FFD166"/>

  <!-- Circular 260x260 Satellite Zoom Reticle -->
  <g class="v12-loupe-disc" transform="translate({loupe_cx:.1f}, {loupe_cy:.1f})">
    <circle r="{r + 9:.1f}" fill="rgba(8, 12, 20, 0.85)" stroke="rgba(255, 90, 82, 0.45)" stroke-width="2" stroke-dasharray="10 6"/>
    <image href="{html.escape(loupe_img_href)}" x="{-r:.1f}" y="{-r:.1f}" width="{r * 2:.1f}" height="{r * 2:.1f}"
           preserveAspectRatio="xMidYMid slice" clip-path="url(#v12-loupe-clip)"/>
    <!-- Subtle circular lens vignette -->
    <circle r="{r:.1f}" fill="url(#v12-loupe-vignette)"/>
    <!-- Crisp Double Bezel -->
    <circle r="{r:.1f}" fill="none" stroke="#FF4D4D" stroke-width="3.6" filter="url(#v12-glow-red)"/>
    <circle r="{r - 10:.1f}" fill="none" stroke="rgba(255, 255, 255, 0.25)" stroke-width="1"/>
    <!-- Rotating Bezel Ticks -->
    <g class="v12-loupe-ticks">
      {"".join(ticks)}
    </g>
    <!-- Precision Crosshair -->
    <line x1="-118" y1="0" x2="-18" y2="0" stroke="rgba(255, 255, 255, 0.65)" stroke-width="1.3"/>
    <line x1="18" y1="0" x2="118" y2="0" stroke="rgba(255, 255, 255, 0.65)" stroke-width="1.3"/>
    <line x1="0" y1="-118" x2="0" y2="-18" stroke="rgba(255, 255, 255, 0.65)" stroke-width="1.3"/>
    <line x1="0" y1="18" x2="0" y2="118" stroke="rgba(255, 255, 255, 0.65)" stroke-width="1.3"/>
    <!-- Pulsing Red Center Target Dot -->
    <circle class="v12-radar-ring v12-loupe-pulse" cx="0" cy="0" r="14" fill="none" stroke="#FF3B30" stroke-width="2.2"/>
    <circle cx="0" cy="0" r="6" fill="#FF3B30" stroke="#FFFFFF" stroke-width="2"/>

    <!-- Top Badge: 100% Thai 10x Satellite Zoom -->
    <rect x="-92" y="{-r - 22:.1f}" width="184" height="28" rx="6" fill="#B91C1C" stroke="#FCA5A5" stroke-width="1.2"/>
    <text x="0" y="{-r - 3:.1f}" text-anchor="middle" font-family="Noto Sans Thai, sans-serif" font-size="14" font-weight="800" fill="#FFFFFF">ขยายดาวเทียม 10 เท่า</text>

    <!-- Bottom Coordinate Stamp (clamped inside viewport, zero right-edge clip) -->
    <rect x="-120" y="{r + 12:.1f}" width="240" height="48" rx="8" fill="rgba(8, 13, 22, 0.92)" stroke="#FFD166" stroke-width="1.5"/>
    <text x="0" y="{r + 33:.1f}" text-anchor="middle" font-family="Noto Sans Thai, sans-serif" font-size="15" font-weight="800" fill="#FFD166">{stamp}</text>
    <text x="0" y="{r + 52:.1f}" text-anchor="middle" font-family="Noto Sans Thai, sans-serif" font-size="13.5" font-weight="700" fill="#E2E8F0">{sub_lbl[:24]}</text>
  </g>
</g>"""


def _build_gsap_timeline_js(
    camera_choreo: dict[str, Any],
    total_km: float,
    route_ids: list[str],
) -> str:
    """
    Generate self-contained GSAP 3 choreography script (zero MotionPathPlugin needed!)
    that animates:
      - 3-stage 3D drone flyover camera (start -> mid -> end)
      - Glowing Thailand province border draw-on
      - Route spline draw-on + moving convoy truck/arrow marker via native SVG getPointAtLength()
      - Live Haversine distance counter (0 -> XXX กม.)
      - Continuous radar pulse rings & circular 10x satellite loupe pop-in
    """
    choreo_json = json.dumps(camera_choreo, ensure_ascii=False)
    route_ids_json = json.dumps(route_ids, ensure_ascii=False)
    return f"""// HyperFrames Studio v12.0 — Broadcast Cartography GSAP Choreography
(function() {{
  const V12_CAMERA = {choreo_json};
  const V12_ROUTE_IDS = {route_ids_json};
  const V12_TOTAL_KM = {total_km:.1f};

  window.v12SetRouteProgress = function(routeId, progress) {{
    const t = Math.max(0, Math.min(1, progress));
    const path = document.getElementById('v12-route-path-' + routeId);
    const dash = document.getElementById('v12-route-dash-' + routeId);
    const glow = document.getElementById('v12-route-glow-' + routeId);
    const mover = document.querySelector('.v12-mover[data-route-id="' + routeId + '"]');
    if (!path) return;
    const len = path.getTotalLength();
    [path, glow].forEach(el => {{
      if (el) {{
        el.style.strokeDasharray = len;
        el.style.strokeDashoffset = (1 - t) * len;
      }}
    }});
    if (dash) {{
      dash.style.opacity = t > 0.02 ? 0.95 : 0;
      dash.style.strokeDashoffset = -t * 160;
    }}
    if (mover && len > 0) {{
      const pt = path.getPointAtLength(t * len);
      const ptAhead = path.getPointAtLength(Math.min(len, t * len + 4));
      const angle = Math.atan2(ptAhead.y - pt.y, ptAhead.x - pt.x) * 180 / Math.PI;
      mover.setAttribute('transform', `translate(${{pt.x.toFixed(1)}}, ${{pt.y.toFixed(1)}}) rotate(${{angle.toFixed(1)}})`);
      mover.style.opacity = t > 0.01 ? 1 : 0;
    }}
  }};

  window.v12BuildCartographyTimeline = function(gsapRef, opts) {{
    const g = gsapRef || window.gsap;
    if (!g) return null;
    const dur = (opts && opts.duration) || 8.0;
    const tl = g.timeline({{ defaults: {{ ease: 'power2.inOut' }} }});
    const stage = document.querySelector('.v12-map-stage');

    // Stage 1 -> 2 -> 3: 3D Perspective Drone Flyover
    if (stage) {{
      const s0 = V12_CAMERA.start_transform;
      const s1 = V12_CAMERA.mid_transform;
      const s2 = V12_CAMERA.end_transform;
      g.set(stage, {{
        transformOrigin: V12_CAMERA.transform_origin,
        transformPerspective: V12_CAMERA.perspective_px,
        scale: s0.scale, x: s0.x, y: s0.y,
        rotationX: s0.rotateX, rotationY: s0.rotateY, rotationZ: s0.rotateZ
      }});
      tl.to(stage, {{
        duration: dur * 0.48,
        scale: s1.scale, x: s1.x, y: s1.y,
        rotationX: s1.rotateX, rotationY: s1.rotateY, rotationZ: s1.rotateZ,
        ease: 'power2.inOut'
      }}, 0.15)
      .to(stage, {{
        duration: dur * 0.45,
        scale: s2.scale, x: s2.x, y: s2.y,
        rotationX: s2.rotateX, rotationY: s2.rotateY, rotationZ: s2.rotateZ,
        ease: 'power1.inOut'
      }}, dur * 0.52);
    }}

    // Province border draw-on + tactical highlight pulse
    document.querySelectorAll('.v12-prov-highlight').forEach((p, idx) => {{
      const len = p.getTotalLength ? p.getTotalLength() : 1200;
      g.set(p, {{ strokeDasharray: len, strokeDashoffset: len, fillOpacity: 0 }});
      tl.to(p, {{ strokeDashoffset: 0, fillOpacity: 1, duration: 1.15, ease: 'power2.out' }}, 0.25 + idx * 0.11);
    }});

    // Route draw-on + moving convoy marker + live distance counter (0 -> XXX กม.)
    const distProxy = {{ progress: 0 }};
    const distEl = document.querySelector('.v12-distance-val');
    tl.to(distProxy, {{
      progress: 1,
      duration: dur * 0.52,
      ease: 'power1.inOut',
      onUpdate: function() {{
        V12_ROUTE_IDS.forEach(rid => window.v12SetRouteProgress(rid, distProxy.progress));
        if (distEl) {{
          const km = Math.round(distProxy.progress * V12_TOTAL_KM);
          distEl.textContent = km.toLocaleString('th-TH') + ' กม.';
        }}
      }}
    }}, dur * 0.18);

    // Circular 10x Satellite Zoom Loupe reveal
    const loupe = document.querySelector('.v12-loupe-group');
    if (loupe) {{
      g.set(loupe, {{ opacity: 0, scale: 0.72, transformOrigin: 'center center' }});
      tl.to(loupe, {{ opacity: 1, scale: 1, duration: 0.85, ease: 'back.out(1.4)' }}, dur * 0.34);
    }}

    // Radar pulse rings (continuous broadcast radar sweep)
    document.querySelectorAll('.v12-radar-ring').forEach((ring, i) => {{
      g.fromTo(ring,
        {{ scale: 0.45, opacity: 0.95, transformOrigin: 'center center' }},
        {{ scale: 2.6, opacity: 0, duration: 1.9, repeat: -1, delay: (i % 3) * 0.55, ease: 'power1.out' }}
      );
    }});

    return tl;
  }};
}})();
"""


def _build_css_styles() -> str:
    return """/* HyperFrames Studio v12.0 — Broadcast Cartography CSS */
.v12-map-viewport {
  position: relative;
  width: 1080px;
  height: 1920px;
  overflow: hidden;
  background: #080E18;
  perspective: 1400px;
  font-family: 'Prompt', 'Noto Sans Thai', 'Inter', sans-serif;
}
.v12-map-stage {
  position: absolute;
  inset: 0;
  width: 1080px;
  height: 1920px;
  transform-style: preserve-3d;
  will-change: transform;
}
.v12-basemap-img {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}
.v12-overlay-svg {
  position: absolute;
  inset: 0;
  width: 1080px;
  height: 1920px;
  overflow: visible;
  pointer-events: none;
}
.v12-hud-layer {
  position: absolute;
  inset: 0;
  width: 1080px;
  height: 1920px;
  pointer-events: none;
}
.v12-distance-hud {
  position: absolute;
  right: 46px;
  top: 1310px;
  background: rgba(8, 13, 22, 0.88);
  border: 1.6px solid rgba(255, 209, 102, 0.72);
  border-left: 5px solid #FF3B30;
  border-radius: 10px;
  padding: 10px 18px;
  color: #F8FAFC;
  box-shadow: 0 10px 28px rgba(0, 0, 0, 0.55);
}
.v12-distance-hud .v12-hud-kicker {
  font-family: 'JetBrains Mono', monospace;
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 1.4px;
  color: #FCA5A5;
  text-transform: uppercase;
}
.v12-distance-hud .v12-distance-val {
  display: block;
  font-size: 30px;
  font-weight: 800;
  color: #FFD166;
  line-height: 1.15;
  margin-top: 2px;
}
.v12-title-badge {
  position: absolute;
  left: 48px;
  top: 78px;
  background: rgba(8, 13, 22, 0.86);
  border: 1.4px solid rgba(195, 220, 248, 0.32);
  border-left: 5px solid #FF3B30;
  border-radius: 8px;
  padding: 12px 20px;
  color: #F8FAFC;
  max-width: 780px;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.45);
}
.v12-title-badge .v12-kicker {
  font-family: 'JetBrains Mono', monospace;
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 1.8px;
  color: #FF6B6B;
  text-transform: uppercase;
}
.v12-title-badge .v12-title {
  font-size: 26px;
  font-weight: 800;
  color: #FFFFFF;
  margin-top: 3px;
}
@keyframes v12RadarFallback {
  0% { transform: scale(0.5); opacity: 0.92; }
  100% { transform: scale(2.45); opacity: 0; }
}
.v12-radar-ring {
  transform-box: fill-box;
  transform-origin: center;
}
"""


# ---------------------------------------------------------------------------
# Main Public API
# ---------------------------------------------------------------------------


def build_broadcast_map_pack(
    out_dir: Path | str,
    pins: list[dict[str, Any]],
    highlight_provinces: list[str] | None = None,
    primary_provinces: list[str] | None = None,
    routes: list[dict[str, Any]] | None = None,
    route_coords: list[tuple[float, float]] | None = None,
    loupe_target: dict[str, Any] | None = None,
    center_lat: float | None = None,
    center_lon: float | None = None,
    zoom: float | None = None,
    width: int = 1600,
    height: int = 2844,
    style: str = "tactical_hybrid",
    show_basemap_labels: bool = True,
    loupe_zoom: int = 14,
    loupe_pos: tuple[float, float] | None = None,
    title_badge: str = "",
    geojson_path: Path | str | None = None,
) -> dict[str, Any]:
    """
    Build a complete HyperFrames v12.0 Broadcast Cartography Map Pack.

    Args:
        out_dir: Output directory where `base_map.jpg`, `loupe_crop.jpg`,
            `map_overlay.svg`, `map_scene.html`, and `map_pack.json` are written.
        pins: List of hotspot pins:
            `[{"id": "kabin", "label": "อ.กบินทร์บุรี ปราจีนบุรี", "sublabel": "จุดต้นทาง",
               "lat": 13.951, "lon": 101.718, "primary": True, "color": "#FF3B30"}]`
        highlight_provinces: Province names (EN, TH, or 2-digit code) to render with
            glowing animated tactical border + red/amber semi-transparent fill.
            Supports space-insensitive matching (e.g. 'Chon Buri' == 'Chonburi').
        primary_provinces: Optional subset of `highlight_provinces` given intense
            crimson hotspot emphasis + tactical crosshatch texture.
        routes: Optional list of multi-branch routes:
            `[{"id": "to_saraburi", "label": "สายเหนือ → สระบุรี",
               "coords": [(lat, lon), ...], "color": "#FF5722"}]`
        route_coords: Convenience shorthand for a single route `[(lat, lon), ...]`.
        loupe_target: Optional `{"lat": float, "lon": float, "label": str}` for the
            260x260 circular 10x satellite zoom loupe. Defaults to the first primary pin.
        center_lat, center_lon, zoom: Optional explicit camera framing. When omitted,
            automatically calculated to frame all highlighted provinces, pins & routes.
        width, height: Supersampled basemap resolution (default 1600x2844, exact 9:16).
        style: 'tactical_hybrid' (default) | 'carto_dark' | 'satellite_clean'.
        show_basemap_labels: Whether to blend subtle CartoDB Dark Only Labels on basemap.
        loupe_zoom: Esri satellite zoom level for the 10x circular loupe (default 14).
        loupe_pos: Optional `(x, y)` in logical 1080x1920 space for the circular loupe.
        title_badge: Optional broadcast kicker/title badge displayed in top-left HUD.
        geojson_path: Override path to Thailand provinces GeoJSON.

    Returns:
        Complete map pack dictionary (also serialized to `<out_dir>/map_pack.json`).
    """
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    geojson = load_thailand_provinces(geojson_path)
    highlight_norm = {normalize_province_name(p) for p in (highlight_provinces or [])}
    primary_norm = {normalize_province_name(p) for p in (primary_provinces or [])}
    # Ensure primary_provinces are also included in highlight_norm
    highlight_norm |= primary_norm

    # Normalize routes list (supports both `routes` and shorthand `route_coords`)
    norm_routes: list[dict[str, Any]] = []
    if routes:
        for idx, r in enumerate(routes):
            norm_routes.append({
                "id": str(r.get("id") or f"route_{idx + 1}"),
                "label": str(r.get("label") or f"Route {idx + 1}"),
                "coords": [(float(c[0]), float(c[1])) for c in r.get("coords", [])],
                "color": str(r.get("color") or "#FF5722"),
            })
    elif route_coords and len(route_coords) >= 2:
        norm_routes.append({
            "id": "route_main",
            "label": "เส้นทางหลัก",
            "coords": [(float(c[0]), float(c[1])) for c in route_coords],
            "color": "#FF5722",
        })

    # Auto-framing when center/zoom not explicitly pinned
    auto_lat, auto_lon, auto_z = _compute_auto_viewport(geojson, highlight_norm, pins, norm_routes, width, height)
    c_lat = float(center_lat) if center_lat is not None else auto_lat
    c_lon = float(center_lon) if center_lon is not None else auto_lon
    z_val = float(zoom) if zoom is not None else auto_z

    # Coordinate projector: (lat, lon) -> (svg_x in 0..1080, svg_y in 0..1920)
    cx_w, cy_w = latlon_to_world_px(c_lat, c_lon, z_val, 256)
    left_w = cx_w - width / 2.0
    top_w = cy_w - height / 2.0
    sx = LOGICAL_W / float(width)
    sy = LOGICAL_H / float(height)

    def project(lat: float, lon: float) -> tuple[float, float]:
        wx, wy = latlon_to_world_px(lat, lon, z_val, 256)
        return (wx - left_w) * sx, (wy - top_w) * sy

    # 1. Render high-res composite basemap (`base_map.jpg`)
    basemap_jpg = out_path / "base_map.jpg"
    basemap_meta = render_composite_basemap(
        out_jpg=basemap_jpg,
        center_lat=c_lat,
        center_lon=c_lon,
        zoom=z_val,
        width=width,
        height=height,
        style=style,
        show_basemap_labels=show_basemap_labels,
    )

    # 2. Project exact Thailand 77-Province GeoJSON Polygons
    neighbor_paths_svg: list[str] = []
    highlight_paths_svg: list[str] = []
    highlight_labels_svg: list[str] = []
    matched_provinces_meta: list[dict[str, Any]] = []
    focus_points: list[tuple[float, float]] = []

    margin = 260.0  # Keep extra polygons outside frame for 3D zoom/tilt pan safety
    for feat in geojson["features"]:
        props = feat.get("properties", {})
        en_name, th_name, code = _feature_name_keys(props)
        is_highlight = match_province_feature(props, highlight_norm)
        is_primary = match_province_feature(props, primary_norm)

        rings = _iter_polygon_rings(feat["geometry"])
        ring_d_parts: list[str] = []
        total_len = 0.0
        any_in_view = False
        largest_ring_area = -1.0
        centroid_pt: tuple[float, float] | None = None

        for ring in rings:
            proj_pts = [project(float(lat), float(lon)) for lon, lat in ring]
            if not proj_pts:
                continue
            xs = [p[0] for p in proj_pts]
            ys = [p[1] for p in proj_pts]
            if (
                max(xs) < -margin
                or min(xs) > LOGICAL_W + margin
                or max(ys) < -margin
                or min(ys) > LOGICAL_H + margin
            ):
                continue
            any_in_view = True
            simp = douglas_peucker(proj_pts, eps=0.95 if is_highlight else 1.55)
            if len(simp) < 3:
                continue
            d_ring = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in simp) + " Z"
            ring_d_parts.append(d_ring)
            total_len += _polyline_length(simp)

            bbox_area = (max(xs) - min(xs)) * (max(ys) - min(ys))
            if bbox_area > largest_ring_area:
                largest_ring_area = bbox_area
                # Prefer official GeoJSON centroid if available
                if "lat" in props and "lon" in props:
                    centroid_pt = project(float(props["lat"]), float(props["lon"]))
                else:
                    centroid_pt = (sum(xs) / len(xs), sum(ys) / len(ys))

        if not any_in_view or not ring_d_parts:
            continue

        full_d = " ".join(ring_d_parts)
        en_esc = html.escape(en_name)
        th_esc = html.escape(th_name)

        if is_highlight:
            cls = "v12-prov-highlight v12-prov-primary" if is_primary else "v12-prov-highlight"
            fill_col = "url(#v12-primary-hatch)" if is_primary else "rgba(249, 115, 22, 0.22)"
            stroke_col = "#FF3B30" if is_primary else "#F59E0B"
            stroke_w = "3.4" if is_primary else "2.5"
            highlight_paths_svg.append(
                f'<path class="{cls}" data-pro-code="{html.escape(code)}" '
                f'data-pro-en="{en_esc}" data-pro-th="{th_esc}" data-length="{total_len:.1f}" '
                f'd="{full_d}" fill="{fill_col}" stroke="{stroke_col}" stroke-width="{stroke_w}" '
                f'stroke-linejoin="round" filter="url(#v12-glow-red)"/>'
            )
            if centroid_pt is not None:
                cx_p, cy_p = centroid_pt
                focus_points.append((cx_p, cy_p))
                if 60 < cx_p < LOGICAL_W - 60 and 120 < cy_p < LOGICAL_H - 220:
                    lbl_fill = "#FFFFFF" if is_primary else "#FEF3C7"
                    lbl_size = "20" if is_primary else "17"
                    highlight_labels_svg.append(
                        f'<g class="v12-prov-label" transform="translate({cx_p:.1f}, {cy_p:.1f})">'
                        f'<text text-anchor="middle" dy="5" font-family="Prompt, Noto Sans Thai, sans-serif" '
                        f'font-size="{lbl_size}" font-weight="800" fill="rgba(6, 10, 18, 0.92)" '
                        f'stroke="rgba(6, 10, 18, 0.92)" stroke-width="6" stroke-linejoin="round">{th_esc}</text>'
                        f'<text text-anchor="middle" dy="5" font-family="Prompt, Noto Sans Thai, sans-serif" '
                        f'font-size="{lbl_size}" font-weight="800" fill="{lbl_fill}">{th_esc}</text>'
                        f"</g>"
                    )
            matched_provinces_meta.append({
                "pro_code": code,
                "pro_en": en_name,
                "pro_th": th_name,
                "is_primary": is_primary,
                "centroid_svg": [round(centroid_pt[0], 1), round(centroid_pt[1], 1)] if centroid_pt else None,
                "path_length_px": round(total_len, 1),
                "svg_d": full_d,
            })
        else:
            neighbor_paths_svg.append(
                f'<path class="v12-prov-neighbor" data-pro-en="{en_esc}" data-pro-th="{th_esc}" '
                f'd="{full_d}" fill="rgba(12, 22, 36, 0.14)" stroke="rgba(165, 198, 232, 0.30)" '
                f'stroke-width="1.15" stroke-linejoin="round"/>'
            )

    svg_provinces = (
        '<g id="v12-layer-provinces">\n'
        '  <g class="v12-provinces-neighbors">\n    '
        + "\n    ".join(neighbor_paths_svg)
        + '\n  </g>\n  <g class="v12-provinces-highlighted">\n    '
        + "\n    ".join(highlight_paths_svg)
        + '\n  </g>\n  <g class="v12-provinces-labels">\n    '
        + "\n    ".join(highlight_labels_svg)
        + "\n  </g>\n</g>"
    )

    # 3. Project Multi-Layer Glowing Route Splines + Animated Convoy Markers
    routes_svg_parts: list[str] = ['<g id="v12-layer-routes">']
    routes_meta: list[dict[str, Any]] = []
    all_subject_pts: list[tuple[float, float]] = []
    total_route_km = 0.0

    for r in norm_routes:
        coords = r["coords"]
        if len(coords) < 2:
            continue
        rid = re.sub(r"[^a-zA-Z0-9_\-]", "_", r["id"])
        r_color = r["color"]
        km = 0.0
        pts_svg: list[tuple[float, float]] = []
        for idx, (lat, lon) in enumerate(coords):
            if idx > 0:
                km += haversine_km(coords[idx - 1][0], coords[idx - 1][1], lat, lon)
            pt = project(lat, lon)
            pts_svg.append(pt)
            all_subject_pts.append(pt)
            focus_points.append(pt)

        total_route_km += km
        bezier_d = catmull_rom_to_svg_bezier(pts_svg, tension=0.36)
        approx_len = _polyline_length(pts_svg) * 1.04
        start_pt = pts_svg[0]
        next_pt = pts_svg[1]
        init_angle = math.degrees(math.atan2(next_pt[1] - start_pt[1], next_pt[0] - start_pt[0]))

        # Layer 3a: Outer atmospheric red-amber glow
        # Layer 3b: Solid crimson-amber tactical core
        # Layer 3c: Bright gold dashed animated core
        # Layer 3d: Animated moving convoy truck/arrow marker `<g class="v12-mover">`
        routes_svg_parts.append(f"""  <g class="v12-route-group" data-route-id="{rid}" data-km="{km:.1f}">
    <path id="v12-route-glow-{rid}" class="v12-route-glow" d="{bezier_d}"
          fill="none" stroke="{r_color}" stroke-width="15" stroke-linecap="round"
          opacity="0.46" filter="url(#v12-glow-red)"/>
    <path id="v12-route-path-{rid}" class="v12-route-core" d="{bezier_d}" data-km="{km:.1f}" data-length="{approx_len:.1f}"
          fill="none" stroke="{r_color}" stroke-width="5.6" stroke-linecap="round"/>
    <path id="v12-route-dash-{rid}" class="v12-route-dash" d="{bezier_d}"
          fill="none" stroke="#FFD166" stroke-width="2.6" stroke-linecap="round"
          stroke-dasharray="12 10" filter="url(#v12-glow-gold)"/>
    <g class="v12-mover" data-route-id="{rid}" data-path-id="v12-route-path-{rid}"
       transform="translate({start_pt[0]:.1f}, {start_pt[1]:.1f}) rotate({init_angle:.1f})">
      <circle r="18" fill="rgba(255, 59, 48, 0.28)" stroke="#FFD166" stroke-width="1.6"/>
      <!-- Tactical Convoy Truck + Forward Arrow Chevron -->
      <rect x="-11" y="-6.5" width="14" height="13" rx="2.5" fill="#FFD166" stroke="#0B1120" stroke-width="1.4"/>
      <polygon points="4,-8.5 16,0 4,8.5 6.8,0" fill="#FF3B30" stroke="#FFFFFF" stroke-width="1.2"/>
    </g>
  </g>""")

        routes_meta.append({
            "id": rid,
            "label": r["label"],
            "color": r_color,
            "distance_km": round(km, 1),
            "approx_svg_length_px": round(approx_len, 1),
            "svg_path_id": f"v12-route-path-{rid}",
            "svg_d": bezier_d,
            "waypoints_svg": [[round(x, 1), round(y, 1)] for x, y in pts_svg],
        })

    routes_svg_parts.append("</g>")
    svg_routes = "\n".join(routes_svg_parts)

    # 4. Project Hotspot Pins + Animated Radar Pulse Rings + Smart Callout Badges
    pins_svg_parts: list[str] = ['<g id="v12-layer-pins">']
    projected_pins: list[dict[str, Any]] = []
    primary_pin: dict[str, Any] | None = None

    for idx, p in enumerate(pins):
        plat, plon = float(p["lat"]), float(p["lon"])
        px, py = project(plat, plon)
        all_subject_pts.append((px, py))
        focus_points.append((px, py))

        pid = str(p.get("id") or f"pin_{idx + 1}")
        label = str(p.get("label") or pid)
        sublabel = str(p.get("sublabel") or "")
        is_prim = bool(p.get("primary", idx == 0))
        color = str(p.get("color") or ("#FF3B30" if is_prim else "#F59E0B"))

        pin_info = {
            "id": pid,
            "label": label,
            "sublabel": sublabel,
            "lat": plat,
            "lon": plon,
            "primary": is_prim,
            "color": color,
            "svg_x": round(px, 1),
            "svg_y": round(py, 1),
            "x_pct": round(px / LOGICAL_W * 100.0, 2),
            "y_pct": round(py / LOGICAL_H * 100.0, 2),
            "coord_stamp": format_coord_stamp(plat, plon),
        }
        projected_pins.append(pin_info)
        if primary_pin is None and is_prim:
            primary_pin = pin_info

        # Smart badge side offset: orient edge pins inward so 3D zoom never clips labels
        box_w = max(210.0, min(340.0, max(len(label) * 12.6, len(sublabel) * 9.2) + 38.0))
        box_h = 62.0 if sublabel else 42.0

        side = p.get("badge_side")
        if side is None:
            if px > 700:
                side = "left" if py < 950 else "bottom-left"
            elif px < 380:
                side = "right" if py < 950 else "bottom-right"
            else:
                side = "top" if idx % 2 == 0 else "bottom-right"

        offset_map = {
            "right": (36, -54),
            "left": (-(box_w + 32), -54),
            "top": (-box_w * 0.5, -98),
            "bottom": (-box_w * 0.5, 46),
            "bottom-right": (34, 34),
            "bottom-left": (-(box_w + 32), 34),
        }
        ox, oy = offset_map.get(side, (36, -54))
        bx = max(88.0, min(LOGICAL_W - box_w - 88.0, px + ox))
        by = max(180.0, min(1280.0, py + oy))
        # Anchor leader line to nearest box edge
        anchor_x = bx if px < bx else (bx + box_w if px > bx + box_w else px)
        anchor_y = by + box_h * 0.5

        lbl_esc = html.escape(label)
        sub_esc = html.escape(sublabel)
        r_core = 10.0 if is_prim else 7.5

        pins_svg_parts.append(f"""  <g class="v12-pin-group" data-pin-id="{html.escape(pid)}">
    <!-- Concentric Animated Radar Pulse Rings -->
    <circle class="v12-radar-ring v12-radar-r1" cx="{px:.1f}" cy="{py:.1f}" r="{r_core * 2.2:.1f}"
            fill="none" stroke="{color}" stroke-width="2.6" opacity="0.88"/>
    <circle class="v12-radar-ring v12-radar-r2" cx="{px:.1f}" cy="{py:.1f}" r="{r_core * 3.4:.1f}"
            fill="none" stroke="{color}" stroke-width="1.8" opacity="0.58"/>
    <circle class="v12-radar-ring v12-radar-r3" cx="{px:.1f}" cy="{py:.1f}" r="{r_core * 4.6:.1f}"
            fill="none" stroke="#FFD166" stroke-width="1.3" opacity="0.35"/>
    <!-- Leader stem -->
    <polyline points="{px:.1f},{py:.1f} {anchor_x:.1f},{anchor_y:.1f}"
              fill="none" stroke="{color}" stroke-width="2" stroke-dasharray="4 3"/>
    <!-- Pin Core -->
    <circle cx="{px:.1f}" cy="{py:.1f}" r="{r_core + 4:.1f}" fill="rgba(8,13,22,0.75)" stroke="{color}" stroke-width="2.2"/>
    <circle cx="{px:.1f}" cy="{py:.1f}" r="{r_core:.1f}" fill="{color}" stroke="#FFFFFF" stroke-width="2.2" filter="url(#v12-glow-red)"/>
    <!-- Tactical Callout Pill -->
    <g transform="translate({bx:.1f}, {by:.1f})">
      <rect width="{box_w:.1f}" height="{box_h:.1f}" rx="8" fill="rgba(8, 13, 22, 0.90)" stroke="{color}" stroke-width="1.8"/>
      <rect width="6" height="{box_h:.1f}" rx="3" fill="{color}"/>
      <text x="16" y="27" font-family="Prompt, Noto Sans Thai, sans-serif" font-size="19" font-weight="800" fill="#FFFFFF">{lbl_esc}</text>
      {f'<text x="16" y="50" font-family="Prompt, JetBrains Mono, sans-serif" font-size="14" font-weight="600" fill="#FDE68A">{sub_esc}</text>' if sublabel else ''}
    </g>
  </g>""")

    pins_svg_parts.append("</g>")
    svg_pins = "\n".join(pins_svg_parts)

    if primary_pin is None and projected_pins:
        primary_pin = projected_pins[0]

    # 5. Render Circular 10x Satellite Zoom Loupe (`loupe_crop.jpg`, z=14)
    if loupe_target is not None:
        l_lat = float(loupe_target["lat"])
        l_lon = float(loupe_target["lon"])
        l_label = str(loupe_target.get("label") or "")
    elif primary_pin is not None:
        l_lat = float(primary_pin["lat"])
        l_lon = float(primary_pin["lon"])
        l_label = str(primary_pin["label"])
    else:
        l_lat, l_lon, l_label = c_lat, c_lon, "Hotspot"

    loupe_jpg = out_path / "loupe_crop.jpg"
    loupe_meta = render_satellite_loupe(loupe_jpg, l_lat, l_lon, loupe_zoom=loupe_zoom, size_px=520)
    target_svg_x, target_svg_y = project(l_lat, l_lon)
    loupe_cx, loupe_cy = _choose_loupe_position((target_svg_x, target_svg_y), all_subject_pts, explicit_pos=loupe_pos)
    loupe_meta["loupe_center_svg"] = [round(loupe_cx, 1), round(loupe_cy, 1)]
    loupe_meta["target_pin_svg"] = [round(target_svg_x, 1), round(target_svg_y, 1)]
    loupe_meta["diameter_px"] = 260
    loupe_meta["label"] = l_label

    svg_loupe = _build_loupe_svg(
        loupe_meta=loupe_meta,
        loupe_cx=loupe_cx,
        loupe_cy=loupe_cy,
        target_x=target_svg_x,
        target_y=target_svg_y,
        loupe_img_href="loupe_crop.jpg",
        label_text=l_label,
    )

    # 6. Dynamic Scale Bar, Compass Rose & Grid Ticks
    scale_info = _compute_dynamic_scale_bar(c_lat, z_val, width)
    svg_grid = _build_grid_ticks_svg(c_lat, c_lon, z_val, width, height)
    svg_compass = _build_compass_rose_svg(cx=972.0, cy=165.0)
    svg_scale = _build_scale_bar_svg(scale_info, x=58.0, y=1365.0)

    # 7. Multi-Stage 3D Camera Choreography Metadata
    camera_choreo = _compute_camera_choreography(focus_points, (target_svg_x, target_svg_y))

    # 8. Assemble Complete 1080x1920 Tactical Overlay SVG (Stage SVG moves with 3D map, HUD stays locked)
    svg_defs = """<defs>
  <filter id="v12-glow-red" x="-30%" y="-30%" width="160%" height="160%">
    <feGaussianBlur stdDeviation="5.5" result="blur"/>
    <feMerge>
      <feMergeNode in="blur"/>
      <feMergeNode in="SourceGraphic"/>
    </feMerge>
  </filter>
  <filter id="v12-glow-gold" x="-30%" y="-30%" width="160%" height="160%">
    <feGaussianBlur stdDeviation="3.5" result="blur"/>
    <feMerge>
      <feMergeNode in="blur"/>
      <feMergeNode in="SourceGraphic"/>
    </feMerge>
  </filter>
  <pattern id="v12-primary-hatch" width="12" height="12" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
    <rect width="12" height="12" fill="rgba(239, 68, 68, 0.28)"/>
    <line x1="0" y1="0" x2="0" y2="12" stroke="rgba(255, 120, 110, 0.42)" stroke-width="2.4"/>
  </pattern>
  <clipPath id="v12-loupe-clip">
    <circle cx="0" cy="0" r="128"/>
  </clipPath>
  <radialGradient id="v12-loupe-vignette" cx="50%" cy="50%" r="50%">
    <stop offset="68%" stop-color="rgba(0,0,0,0)"/>
    <stop offset="100%" stop-color="rgba(5,10,18,0.52)"/>
  </radialGradient>
</defs>"""

    svg_stage_overlay = (
        f'<svg class="v12-overlay-svg v12-stage-svg" xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 {LOGICAL_W} {LOGICAL_H}" width="{LOGICAL_W}" height="{LOGICAL_H}">\n'
        f"{svg_defs}\n{svg_provinces}\n{svg_routes}\n{svg_pins}\n{svg_loupe}\n</svg>"
    )

    svg_hud_overlay = (
        f'<svg class="v12-overlay-svg v12-hud-svg" xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 {LOGICAL_W} {LOGICAL_H}" width="{LOGICAL_W}" height="{LOGICAL_H}">\n'
        f"{svg_grid}\n{svg_compass}\n{svg_scale}\n</svg>"
    )

    # Full combined SVG saved to disk for vector inspection
    full_svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {LOGICAL_W} {LOGICAL_H}" '
        f'width="{LOGICAL_W}" height="{LOGICAL_H}">\n'
        f"{svg_defs}\n{svg_grid}\n{svg_provinces}\n{svg_routes}\n{svg_pins}\n{svg_loupe}\n"
        f"{svg_compass}\n{svg_scale}\n</svg>"
    )
    overlay_svg_path = out_path / "map_overlay.svg"
    overlay_svg_path.write_text(full_svg, encoding="utf-8")

    # 9. Build GSAP-ready HTML Fragment + Standalone Broadcast Preview HTML
    title_html = ""
    if title_badge:
        title_html = f"""  <div class="v12-title-badge">
    <div class="v12-kicker">ภาพถ่ายดาวเทียม • แผนที่จังหวัดไทย</div>
    <div class="v12-title">{html.escape(title_badge)}</div>
  </div>"""

    distance_html = ""
    if total_route_km > 0:
        distance_html = f"""  <div class="v12-distance-hud">
    <span class="v12-hud-kicker">ระยะทางเส้นทาง</span>
    <span class="v12-distance-val" data-target-km="{total_route_km:.1f}">{int(round(total_route_km)):,} กม.</span>
  </div>"""

    html_fragment = f"""<div class="v12-map-viewport" data-engine="hyperframes-v12-cartography">
  <div class="v12-map-stage">
    <img class="v12-basemap-img" src="base_map.jpg" alt="Thailand Broadcast Basemap" />
    {svg_stage_overlay}
  </div>
  <div class="v12-hud-layer">
    {svg_hud_overlay}
{title_html}
{distance_html}
  </div>
</div>"""

    css_styles = _build_css_styles()
    gsap_js = _build_gsap_timeline_js(
        camera_choreo=camera_choreo,
        total_km=total_route_km,
        route_ids=[r["id"] for r in routes_meta],
    )

    standalone_html = f"""<!DOCTYPE html>
<html lang="th">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=1080, initial-scale=1.0" />
  <title>{html.escape(title_badge or 'HyperFrames v12 Broadcast Cartography')}</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@600;800&family=Prompt:wght@600;700;800&display=swap" rel="stylesheet" />
  <script src="https://cdn.jsdelivr.net/npm/gsap@3.12.5/dist/gsap.min.js"></script>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{ background: #05080F; display: flex; justify-content: center; align-items: center; min-height: 100vh; }}
    {css_styles}
  </style>
</head>
<body>
{html_fragment}
<script>
{gsap_js}
window.addEventListener('DOMContentLoaded', () => {{
  if (window.gsap && window.v12BuildCartographyTimeline) {{
    window.v12Timeline = window.v12BuildCartographyTimeline(window.gsap, {{ duration: 8.0 }});
  }}
}});
</script>
</body>
</html>
"""
    scene_html_path = out_path / "map_scene.html"
    scene_html_path.write_text(standalone_html, encoding="utf-8")

    # 10. Serialize complete `map_pack.json`
    map_pack: dict[str, Any] = {
        "engine": "HyperFrames Studio v12.0 Cartography Pro",
        "logical_size": [LOGICAL_W, LOGICAL_H],
        "viewport": {
            "center_lat": c_lat,
            "center_lon": c_lon,
            "zoom": z_val,
            "basemap_width": width,
            "basemap_height": height,
        },
        "files": {
            "base_map": str(basemap_jpg),
            "loupe_crop": str(loupe_jpg),
            "map_overlay_svg": str(overlay_svg_path),
            "map_scene_html": str(scene_html_path),
            "map_pack_json": str(out_path / "map_pack.json"),
        },
        "basemap": basemap_meta,
        "loupe": loupe_meta,
        "scale_bar": scale_info,
        "provinces": {
            "geojson_source": str(Path(geojson_path) if geojson_path else DEFAULT_GEOJSON_PATH),
            "total_geojson_features": len(geojson["features"]),
            "highlighted_count": len(matched_provinces_meta),
            "highlighted": matched_provinces_meta,
        },
        "pins": projected_pins,
        "routes": routes_meta,
        "total_route_km": round(total_route_km, 1),
        "camera_choreography": camera_choreo,
        "svg_provinces": svg_provinces,
        "svg_stage_overlay": svg_stage_overlay,
        "svg_hud_overlay": svg_hud_overlay,
        "html_fragment": html_fragment,
        "css_styles": css_styles,
        "gsap_timeline_js": gsap_js,
    }

    pack_json_path = out_path / "map_pack.json"
    pack_json_path.write_text(json.dumps(map_pack, ensure_ascii=False, indent=2), encoding="utf-8")
    return map_pack


# ---------------------------------------------------------------------------
# Self-Test Demo: Prachin Buri -> Saraburi & Bang Pu Samut Prakan Corridor
# ---------------------------------------------------------------------------


def _run_demo_self_test() -> None:
    demo_dir = Path("/home/antigravity/shc08032545/hyperframes-studio/v12_demo_showcase/assets/map_v12")

    pins = [
        {
            "id": "prachin_kabin",
            "label": "อ.กบินทร์บุรี · ศรีมหาโพธิ",
            "sublabel": "ปราจีนบุรี (จุดต้นทาง)",
            "lat": 13.951,
            "lon": 101.718,
            "primary": True,
            "color": "#FF3B30",
            "badge_side": "right",
        },
        {
            "id": "saraburi",
            "label": "สระบุรี (แก่งคอย)",
            "sublabel": "ปลายทางสายเหนือ · เตาเผา",
            "lat": 14.529,
            "lon": 100.910,
            "primary": False,
            "color": "#F59E0B",
            "badge_side": "left",
        },
        {
            "id": "bangpu_samutprakan",
            "label": "นิคมฯ บางปู สมุทรปราการ",
            "sublabel": "ปลายทางสายตะวันตก · ชายฝั่ง",
            "lat": 13.538,
            "lon": 100.648,
            "primary": False,
            "color": "#F97316",
            "badge_side": "bottom-left",
        },
    ]

    routes = [
        {
            "id": "prachin_to_saraburi",
            "label": "ปราจีนบุรี → สระบุรี (ทล.33)",
            "color": "#FF5722",
            "coords": [
                (13.951, 101.718),  # Kabin Buri
                (14.055, 101.372),  # Prachin Buri / Hwy 33
                (14.206, 101.213),  # Nakhon Nayok
                (14.415, 100.955),  # Hin Kong
                (14.529, 100.910),  # Saraburi
            ],
        },
        {
            "id": "prachin_to_bangpu",
            "label": "ปราจีนบุรี → นิคมฯ บางปู (ทล.304)",
            "color": "#F59E0B",
            "coords": [
                (13.951, 101.718),  # Kabin Buri
                (13.918, 101.575),  # Si Maha Phot / 304 Industrial Park
                (13.748, 101.355),  # Phanom Sarakham
                (13.690, 101.077),  # Chachoengsao
                (13.595, 100.840),  # Bang Na-Trat Corridor
                (13.538, 100.648),  # Bang Pu, Samut Prakan
            ],
        },
    ]

    pack = build_broadcast_map_pack(
        out_dir=demo_dir,
        pins=pins,
        highlight_provinces=[
            "Prachin Buri",
            "Saraburi",
            "Samut Prakan",
            "Chachoengsao",
            "Chon Buri",
            "Rayong",
            "Sa Kaeo",
        ],
        primary_provinces=["Prachin Buri"],
        routes=routes,
        loupe_target={
            "lat": 13.951,
            "lon": 101.718,
            "label": "อ.กบินทร์บุรี · ปราจีนบุรี",
        },
        width=1600,
        height=2844,
        style="tactical_hybrid",
        show_basemap_labels=True,
        loupe_zoom=14,
        title_badge="เส้นทางขนส่งภาคตะวันออก: ปราจีนบุรี → สระบุรี · บางปู",
    )

    print("=== HyperFrames v12 Cartography Pro Self-Test OK ===")
    print(f"Basemap : {pack['files']['base_map']} ({pack['basemap']['width']}x{pack['basemap']['height']}, {pack['basemap']['size_kb']} KB)")
    print(f"Loupe   : {pack['files']['loupe_crop']} ({pack['loupe']['size_px']}x{pack['loupe']['size_px']} z={pack['loupe']['zoom']}, {pack['loupe']['size_kb']} KB, {pack['loupe']['coord_stamp']})")
    print(f"JSON    : {pack['files']['map_pack_json']}")
    print(f"HTML    : {pack['files']['map_scene_html']}")
    print(f"Viewport: lat={pack['viewport']['center_lat']}, lon={pack['viewport']['center_lon']}, zoom={pack['viewport']['zoom']}")
    print(f"ScaleBar: {pack['scale_bar']['label_th']} = {pack['scale_bar']['width_px']} px")
    print(f"Matched Highlight Provinces ({pack['provinces']['highlighted_count']}/7):")
    for pr in pack["provinces"]["highlighted"]:
        print(f"  - [{pr['pro_code']}] {pr['pro_en']} / {pr['pro_th']} (primary={pr['is_primary']})")
    print(f"Routes ({len(pack['routes'])}, total={pack['total_route_km']} km):")
    for rt in pack["routes"]:
        print(f"  - {rt['id']}: {rt['distance_km']} km")


if __name__ == "__main__":
    _run_demo_self_test()
