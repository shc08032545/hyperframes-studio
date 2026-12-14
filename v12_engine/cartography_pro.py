#!/usr/bin/env python3
"""
HyperFrames Studio v12.3 — Clarity-First Broadcast Cartography Engine (`cartography_pro.py`)
Vox / Johnny Harris style 9:16 (1080x1920 logical, 1600x2844 supersampled basemap)
deterministic cartography designed for < 1 second comprehension on mobile screens.

Key v12.3 Clarity-First Upgrades (100% backward-compatible with v12.0–v12.2 callers):
  1. Clean Editorial Basemap (`style="editorial_clarity"` default):
     Calm deep navy ocean + architectural cool slate land + gentle denoised topographic
     relief + subtle highway context (opacity 0.20) + ZERO foreign map text clutter.
  2. 77-Province Thailand Mini-Locator Inset (`show_mini_locator=True`):
     Top-right pure vector Thailand map showing highlighted provinces, exact viewport
     rectangle, Bangkok reference pin (`กทม.`), North arrow (`↑ เหนือ`), Thai region,
     and real Haversine distance from Bangkok!
  3. Spotlight Focus Scrim & Clean Province Hierarchy:
     Gently dims non-target regions (`<mask id="v12-focus-mask">`) so target provinces pop
     immediately with crisp colored borders + zero diagonal hatch visual noise.
  4. Numbered Story Pins (`1`, `2`, `3`) & Multi-Obstacle Auto-Layout Solver:
     23px ExtraBold pin titles + 17px sublabels with automatic collision avoidance against
     Header, Mini-Locator, 10× Loupe, Bottom Legend/Subtitle Safe Zone, and other pins,
     plus smart province label nudging/suppression so labels NEVER overlap or get cut in half!
  5. Gentle Editorial Camera Choreography (`camera_mode="gentle_editorial"` default):
     Zero extreme 3D corner tilt blackouts (`1.03x -> 1.08x -> 1.12x`), zero distortion,
     and 4-beat guided storytelling timeline (`repeat: 5` safe, ZERO `repeat: -1`).
  6. Built-In 100% Thai Localization & Pre-Flight `layout_qa`:
     Zero `°N/°E/N/E/W/x/km` English leaks, zero `backdrop-filter`/`transition:`,
     strict `y <= 1385px` bottom safe zone protecting `bottom: 355px` Thai subtitles.
"""

from __future__ import annotations

import concurrent.futures
import html
import io
import json
import math
import os
import re
import time
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageEnhance, ImageFilter

# ---------------------------------------------------------------------------
# Paths & Constants
# ---------------------------------------------------------------------------

ENGINE_DIR = Path(__file__).resolve().parent
STUDIO_ROOT = ENGINE_DIR.parent
DEFAULT_GEOJSON_PATH = ENGINE_DIR / "data" / "thailand_provinces.geojson"
DEFAULT_FONTS_DIR = ENGINE_DIR / "assets" / "fonts"
TILE_CACHE_DIR = ENGINE_DIR / "data" / ".tile_cache"

LOGICAL_W = 1080
LOGICAL_H = 1920

# Official Bangkok coordinates (Grand Palace / City Pillar reference)
BANGKOK_LAT = 13.7563
BANGKOK_LON = 100.5018

# Strict 9:16 Safe Zones protecting Top HUD/Locator and Bottom Subtitles (bottom: 355px)
CARD_SAFE_X_MIN = 88.0
CARD_SAFE_X_MAX = 992.0  # LOGICAL_W - 88
CARD_SAFE_Y_MIN = 210.0
CARD_SAFE_Y_MAX = 1262.0
HUD_MAX_BOTTOM_Y = 1385.0

REGION_TH_MAP: dict[str, str] = {
    "north": "ภาคเหนือ",
    "uppernorth": "ภาคเหนือ",
    "lowwernorth": "ภาคเหนือตอนล่าง",
    "lowernorth": "ภาคเหนือตอนล่าง",
    "northeast": "ภาคอีสาน",
    "central": "ภาคกลาง",
    "east": "ภาคตะวันออก",
    "west": "ภาคตะวันตก",
    "south": "ภาคใต้",
}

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
    "กรุงเทพฯ": "bangkok",
    "กรุงเทพมหานคร": "bangkok",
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
    "โคราช": "nakhonratchasima",
    "ayutthaya": "phranakhonsiayutthaya",
    "phranakhonsiayutthaya": "phranakhonsiayutthaya",
    "อยุธยา": "phranakhonsiayutthaya",
    "buriram": "buriram",
    "sisaket": "sisaket",
    "ubon": "ubonratchathani",
    "อุบลฯ": "ubonratchathani",
    "chiangmai": "chiangmai",
    "chiangrai": "chiangrai",
    "phitsanulok": "phitsanulok",
    "lopburi": "lopburi",
    "phetchaburi": "phetchaburi",
    "prachubkhirikhan": "prachuapkhirikhan",
    "prachuapkhirikhan": "prachuapkhirikhan",
    "saraburi": "saraburi",
    "สระบุรี": "saraburi",
    "kamphaengphet": "kamphaengphet",
    "กำแพงเพชร": "kamphaengphet",
    "ranong": "ranong",
    "ระนอง": "ranong",
    "chumphon": "chumphon",
    "ชุมพร": "chumphon",
    "sukhothai": "sukhothai",
    "สุโขทัย": "sukhothai",
}

_GEOJSON_CACHE: dict[str, dict[str, Any]] = {}


# ---------------------------------------------------------------------------
# Web Mercator, Geodesic & Typography Helpers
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
    """Format broadcast coordinate string in 100% Thai, e.g. '14.81°น. 101.56°ตอ.'."""
    ns = "น." if lat >= 0 else "ต."
    ew = "ตอ." if lon >= 0 else "ตต."
    return f"{abs(lat):.2f}°{ns} {abs(lon):.2f}°{ew}"


def _thai_visual_len(text: str) -> float:
    """
    Estimate visual character advance count for Thai strings by ignoring combining
    upper/lower vowels and tone marks (ไม้หันอากาศ, สระอิ-อู, ไม้เอก-จัตวา, การันต์).
    Prevents overly wide callout cards when Thai strings stack diacritics.
    """
    if not text:
        return 0.0
    count = 0.0
    for ch in text:
        cp = ord(ch)
        if cp == 0x0E31 or (0x0E34 <= cp <= 0x0E3A) or (0x0E47 <= cp <= 0x0E4E):
            continue
        if ch in " .·•:|-/()":
            count += 0.55
        elif ch in "MWmwกฒณฌญ":
            count += 1.08
        else:
            count += 0.96
    return count


def _rect_intersection_area(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    x0 = max(a[0], b[0])
    y0 = max(a[1], b[1])
    x1 = min(a[2], b[2])
    y1 = min(a[3], b[3])
    if x1 <= x0 or y1 <= y0:
        return 0.0
    return (x1 - x0) * (y1 - y0)


def _pad_rect(r: tuple[float, float, float, float], pad: float) -> tuple[float, float, float, float]:
    return (r[0] - pad, r[1] - pad, r[2] + pad, r[3] + pad)


# ---------------------------------------------------------------------------
# Thailand GeoJSON Handling
# ---------------------------------------------------------------------------


def normalize_province_name(name: str) -> str:
    """Normalize English/Thai province names so 'Chon Buri', 'Chonburi', 'ชลบุรี' all match."""
    cleaned = re.sub(r"[\s\-_\.ฯ]+", "", str(name).strip().lower())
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


def catmull_rom_to_svg_bezier(pts: list[tuple[float, float]], tension: float = 0.36) -> str:
    """
    Convert a sequence of (x, y) waypoints into a smooth SVG Cubic Bezier path
    that passes EXACTLY through every waypoint.
    """
    if not pts:
        return ""
    if len(pts) == 1:
        return f"M {pts[0][0]:.1f} {pts[0][1]:.1f}"
    if len(pts) == 2:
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
# Parallel Tile Fetching & Clean Editorial Basemap Rendering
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
                    headers={"User-Agent": "HyperFramesStudio/12.3 (+cartography_pro)"},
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
    return img.convert("RGBA" if rgba else "RGB")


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
    and exact alignment with `latlon_to_world_px(lat, lon, zoom)`.
    """
    spec = TILE_PROVIDERS[provider_key]
    rgba = spec["rgba"]
    tile_px = spec["tile_size"]
    max_z = spec["max_zoom"]

    tile_z = min(max_z, max(2, int(math.ceil(zoom))))
    cx_f, cy_f = latlon_to_world_px(center_lat, center_lon, zoom, 256)
    left_f = cx_f - width / 2.0
    top_f = cy_f - height / 2.0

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

    crop_x0 = int(round(left_t - tx_min * tile_px))
    crop_y0 = int(round(top_t - ty_min * tile_px))
    crop_x1 = int(round(right_t - tx_min * tile_px))
    crop_y1 = int(round(bottom_t - ty_min * tile_px))

    cropped = stitched.crop((crop_x0, crop_y0, crop_x1, crop_y1))
    if cropped.size != (width, height):
        cropped = cropped.resize((width, height), Image.Resampling.LANCZOS)
    return cropped


def _composite_rgba_layer(
    base_bgr: np.ndarray,
    overlay_rgba: Image.Image,
    opacity: float = 0.55,
    tint_bgr: tuple[float, float, float] | None = None,
    boost_alpha: float = 1.0,
    spatial_mask: np.ndarray | None = None,
) -> np.ndarray:
    """Alpha-composite an RGBA tile layer (roads or labels) cleanly onto a BGR basemap."""
    ov = np.array(overlay_rgba.convert("RGBA")).astype(np.float32)
    ov_bgr = ov[:, :, [2, 1, 0]]
    alpha = np.clip((ov[:, :, 3:4] / 255.0) * boost_alpha, 0.0, 1.0) * opacity
    if spatial_mask is not None:
        alpha = alpha * spatial_mask[:, :, None]

    if tint_bgr is not None:
        tint = np.array(tint_bgr, dtype=np.float32).reshape(1, 1, 3)
        lum = np.mean(ov_bgr, axis=2, keepdims=True) / 255.0
        ov_bgr = np.clip(tint * (0.55 + 0.65 * lum), 0, 255)

    out = base_bgr.astype(np.float32) * (1.0 - alpha) + ov_bgr * alpha
    return np.clip(out, 0, 255).astype(np.uint8)


def _grade_editorial_clarity(dark_pil: Image.Image, sat_pil: Image.Image) -> tuple[np.ndarray, np.ndarray]:
    """
    Build Vox / Johnny Harris Clarity-First editorial basemap from Esri Dark Gray Base + Satellite relief.
    Verified empirical luminance from esri_dark_base tiles over Thailand:
      - Ocean / Large Water Bodies: L ~ 35
      - Land Surface              : L ~ 71
    Produces unmistakable deep nautical navy water vs calm architectural slate land with
    softly denoised topographic mountain relief (zero speckled tree/jungle noise!).
    Returns `(bgr_uint8, land_mask_float32)`.
    """
    dark_l = np.array(dark_pil.convert("L")).astype(np.float32)
    # Soft water-vs-land mask centered between L=35 (water) and L=71 (land),
    # scrubbed via median filter so faint ocean labels baked into Esri tiles vanish completely.
    raw_land = np.clip((dark_l - 41.0) / 22.0, 0.0, 1.0)
    dark_med = cv2.medianBlur(dark_l.astype(np.uint8), 11).astype(np.float32)
    ocean_clean = np.clip((dark_med - 41.0) / 20.0, 0.0, 1.0)
    land_mask = raw_land * ocean_clean

    # Subtle coastal halo gradient right along land/water shoreline
    blurred_land = cv2.GaussianBlur(land_mask, (0, 0), sigmaX=2.6)
    coast_edge = np.clip(np.abs(blurred_land - land_mask) * 3.8, 0.0, 1.0)

    # Extract smooth large-scale mountain/valley relief from Esri Satellite (no tree clutter)
    sat_rgb = np.array(sat_pil.convert("RGB"))
    sat_l = cv2.cvtColor(sat_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    # Bilateral smooth + multi-scale Difference-of-Gaussians captures terrain ridgelines cleanly
    sat_smooth = cv2.GaussianBlur(sat_l, (0, 0), sigmaX=2.4)
    sat_broad = cv2.GaussianBlur(sat_l, (0, 0), sigmaX=34.0)
    relief = np.clip(sat_smooth - sat_broad, -38.0, 38.0)
    relief_delta = relief * 0.34 * land_mask

    # Editorial color palette (OpenCV BGR ordering):
    # Ocean RGB(9, 22, 41) -> BGR(41, 22, 9)
    # Land  RGB(29, 45, 67) -> BGR(67, 45, 29)
    water_bgr = np.array([41.0, 22.0, 9.0], dtype=np.float32).reshape(1, 1, 3)
    land_bgr = np.array([67.0, 45.0, 29.0], dtype=np.float32).reshape(1, 1, 3)

    m3 = land_mask[:, :, None]
    base = water_bgr * (1.0 - m3) + land_bgr * m3

    # Subtle urban/road tonal nuance baked into esri_dark_base land pixels around L=55..66
    dark_detail = np.clip((dark_l - 71.0) * 0.16, -5.0, 5.0) * land_mask

    # Apply subtle terrain relief + clean ice-blue coastline accent
    coast_bgr = np.array([150.0, 112.0, 74.0], dtype=np.float32).reshape(1, 1, 3)
    base = base + (relief_delta + dark_detail)[:, :, None] * np.array([1.12, 0.98, 0.86], dtype=np.float32)
    base = base + (coast_edge[:, :, None] * 0.24) * (coast_bgr - base)

    return np.clip(base, 0, 255).astype(np.uint8), land_mask


def _grade_tactical_satellite(sat_pil: Image.Image) -> np.ndarray:
    """Legacy tactical dark slate relief grading (kept for style='tactical_hybrid')."""
    bgr = cv2.cvtColor(np.array(sat_pil.convert("RGB")), cv2.COLOR_RGB2BGR)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.3, tileGridSize=(8, 8))
    l_enh = clahe.apply(l_ch)
    bgr_relief = cv2.cvtColor(cv2.merge([l_enh, a_ch, b_ch]), cv2.COLOR_LAB2BGR)

    hsv = cv2.cvtColor(bgr_relief, cv2.COLOR_BGR2HSV).astype(np.float32)
    h_ch, s_ch, v_ch = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    green_mask = np.clip(1.0 - np.abs(h_ch - 56.0) / 34.0, 0.0, 1.0)
    water_mask = np.clip(1.0 - np.abs(h_ch - 110.0) / 26.0, 0.0, 1.0)
    s_ch = s_ch * (1.0 - 0.68 * green_mask)
    s_ch = s_ch * (1.0 - 0.18 * (1.0 - water_mask))
    h_ch = np.where(green_mask > 0.2, h_ch + 28.0 * green_mask, h_ch) % 180.0
    v_ch = np.clip(v_ch * (0.76 - 0.16 * water_mask) + 12.0 * (1.0 - water_mask), 10, 235)
    graded = cv2.cvtColor(np.stack([h_ch, np.clip(s_ch, 0, 255), v_ch], axis=2).astype(np.uint8), cv2.COLOR_HSV2BGR)

    b_f, g_f, r_f = cv2.split(graded.astype(np.float32))
    r_f = np.clip(r_f * 0.90 + 5.0, 0, 255)
    g_f = np.clip(g_f * 0.94 + 8.0, 0, 255)
    b_f = np.clip(b_f * 1.08 + 16.0, 0, 255)
    graded = cv2.merge([b_f, g_f, r_f]).astype(np.uint8)
    blur = cv2.GaussianBlur(graded, (0, 0), sigmaX=1.35)
    return cv2.addWeighted(graded, 1.42, blur, -0.42, 0)


def _apply_subtle_edge_vignette(bgr: np.ndarray, strength: float = 0.22) -> np.ndarray:
    """Gentle edge framing vignette that keeps central map topography crisp."""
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
    style: str = "editorial_clarity",
    show_basemap_labels: bool = False,
) -> dict[str, Any]:
    """
    Build the high-res supersampled composite basemap (`base_map.jpg`).
    Styles:
      - 'editorial_clarity' (default v12.3): Clean Vox/Johnny Harris navy ocean +
                                             cool slate land + subtle relief + calm highways.
      - 'tactical_hybrid': Legacy high-contrast satellite relief + bright highway network.
      - 'carto_dark' / 'esri_dark': Pure Esri Dark Gray Base + roads.
      - 'satellite_clean': Natural-contrast Esri Satellite + roads.
    """
    if style == "editorial_clarity":
        dark_pil = stitch_tile_layer("esri_dark_base", center_lat, center_lon, zoom, width, height)
        sat_pil = stitch_tile_layer("esri_sat", center_lat, center_lon, zoom, width, height)
        base_bgr, land_mask = _grade_editorial_clarity(dark_pil, sat_pil)
        roads_rgba = stitch_tile_layer("esri_transport", center_lat, center_lon, zoom, width, height)
        # Keep roads super calm & architectural so story pins + routes win focus 100%!
        road_land_mask = 0.15 + 0.85 * land_mask
        base_bgr = _composite_rgba_layer(
            base_bgr,
            roads_rgba,
            opacity=0.19,
            tint_bgr=(182.0, 148.0, 120.0),
            boost_alpha=0.92,
            spatial_mask=road_land_mask,
        )
    elif style in ("carto_dark", "esri_dark"):
        dark_pil = stitch_tile_layer("esri_dark_base", center_lat, center_lon, zoom, width, height)
        base_bgr = cv2.cvtColor(np.array(dark_pil.convert("RGB")), cv2.COLOR_RGB2BGR)
        base_bgr = cv2.convertScaleAbs(base_bgr, alpha=1.22, beta=8)
        roads_rgba = stitch_tile_layer("esri_transport", center_lat, center_lon, zoom, width, height)
        base_bgr = _composite_rgba_layer(
            base_bgr, roads_rgba, opacity=0.42, tint_bgr=(175, 200, 228), boost_alpha=1.15
        )
    elif style == "satellite_clean":
        sat_pil = stitch_tile_layer("esri_sat", center_lat, center_lon, zoom, width, height)
        sat_pil = ImageEnhance.Contrast(sat_pil).enhance(1.16)
        sat_pil = ImageEnhance.Color(sat_pil).enhance(0.88)
        sat_pil = ImageEnhance.Brightness(sat_pil).enhance(0.86)
        base_bgr = cv2.cvtColor(np.array(sat_pil.convert("RGB")), cv2.COLOR_RGB2BGR)
        roads_rgba = stitch_tile_layer("esri_transport", center_lat, center_lon, zoom, width, height)
        base_bgr = _composite_rgba_layer(
            base_bgr, roads_rgba, opacity=0.35, tint_bgr=(215, 232, 248), boost_alpha=1.05
        )
    else:
        sat_pil = stitch_tile_layer("esri_sat", center_lat, center_lon, zoom, width, height)
        base_bgr = _grade_tactical_satellite(sat_pil)
        dark_pil = stitch_tile_layer("esri_dark_base", center_lat, center_lon, zoom, width, height)
        dark_bgr = cv2.cvtColor(np.array(dark_pil.convert("RGB")), cv2.COLOR_RGB2BGR)
        base_bgr = cv2.addWeighted(base_bgr, 0.88, dark_bgr, 0.12, 3)
        roads_rgba = stitch_tile_layer("esri_transport", center_lat, center_lon, zoom, width, height)
        base_bgr = _composite_rgba_layer(
            base_bgr, roads_rgba, opacity=0.52, tint_bgr=(192, 220, 248), boost_alpha=1.25
        )

    if show_basemap_labels:
        labels_rgba = stitch_tile_layer("esri_dark_ref", center_lat, center_lon, zoom, width, height)
        base_bgr = _composite_rgba_layer(
            base_bgr, labels_rgba, opacity=0.32, tint_bgr=(212, 226, 242), boost_alpha=1.05
        )

    base_bgr = _apply_subtle_edge_vignette(base_bgr, strength=0.22 if style == "editorial_clarity" else 0.26)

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
    Fetch a sharp high-zoom (z=14) Esri World Imagery satellite crop centered on `(lat, lon)`
    for the circular 10× Satellite Zoom Loupe.
    """
    sat_pil = stitch_tile_layer("esri_sat", lat, lon, float(loupe_zoom), size_px, size_px)
    roads_rgba = stitch_tile_layer("esri_transport", lat, lon, float(loupe_zoom), size_px, size_px)

    sat_pil = ImageEnhance.Contrast(sat_pil).enhance(1.16)
    sat_pil = ImageEnhance.Color(sat_pil).enhance(1.06)
    sat_pil = sat_pil.filter(ImageFilter.UnsharpMask(radius=1.3, percent=125, threshold=2))

    bgr = cv2.cvtColor(np.array(sat_pil.convert("RGB")), cv2.COLOR_RGB2BGR)
    bgr = _composite_rgba_layer(bgr, roads_rgba, opacity=0.22, tint_bgr=(230, 240, 255), boost_alpha=1.0)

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
# Auto-Framing, Scale Bar, Mini-Locator, Multi-Obstacle Layout & Camera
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
    Compute optimal `(center_lat, center_lon, zoom_float)` placing active subjects cleanly
    in the optical sweet spot `y_svg ≈ 390..1240` (centered at `y_svg ≈ 810`), leaving generous
    breathing room below Top Header/Mini-Locator and completely above Bottom Legend/Subtitles!
    """
    pin_lats: list[float] = []
    pin_lons: list[float] = []
    for p in pins:
        pin_lats.append(float(p["lat"]))
        pin_lons.append(float(p["lon"]))
    for r in routes:
        for lat, lon in r.get("coords", []):
            pin_lats.append(float(lat))
            pin_lons.append(float(lon))

    prov_lats: list[float] = []
    prov_lons: list[float] = []
    if highlight_norm:
        for feat in geojson["features"]:
            if match_province_feature(feat.get("properties", {}), highlight_norm):
                for ring in _iter_polygon_rings(feat["geometry"]):
                    for lon, lat in ring[::3]:
                        prov_lats.append(float(lat))
                        prov_lons.append(float(lon))

    if not pin_lats and not prov_lats:
        return 13.85, 100.95, 7.6

    # Start from pin+route bbox if available so a huge province doesn't squash tight hotspots
    if pin_lats:
        p_lat_min, p_lat_max = min(pin_lats), max(pin_lats)
        p_lon_min, p_lon_max = min(pin_lons), max(pin_lons)
        p_mid_lat = (p_lat_min + p_lat_max) * 0.5
        p_mid_lon = (p_lon_min + p_lon_max) * 0.5
        p_lat_span = max(0.08, p_lat_max - p_lat_min)
        p_lon_span = max(0.08, p_lon_max - p_lon_min)

        if prov_lats:
            # Allow highlighted province shape to gently pull context up to ±max_cap around pins
            cap_lat = max(0.65, p_lat_span * 1.45)
            cap_lon = max(0.65, p_lon_span * 1.45)
            lat_min = max(min(prov_lats), min(p_lat_min, p_mid_lat - cap_lat))
            lat_max = min(max(prov_lats), max(p_lat_max, p_mid_lat + cap_lat))
            lon_min = max(min(prov_lons), min(p_lon_min, p_mid_lon - cap_lon))
            lon_max = min(max(prov_lons), max(p_lon_max, p_mid_lon + cap_lon))
            # Weighted focus midpoint favoring pins while showing surrounding provinces
            target_mid_lat = p_mid_lat * 0.72 + ((lat_min + lat_max) * 0.5) * 0.28
            target_mid_lon = p_mid_lon * 0.72 + ((lon_min + lon_max) * 0.5) * 0.28
        else:
            lat_min, lat_max = p_lat_min, p_lat_max
            lon_min, lon_max = p_lon_min, p_lon_max
            target_mid_lat, target_mid_lon = p_mid_lat, p_mid_lon
    else:
        lat_min, lat_max = min(prov_lats), max(prov_lats)
        lon_min, lon_max = min(prov_lons), max(prov_lons)
        target_mid_lat = (lat_min + lat_max) * 0.5
        target_mid_lon = (lon_min + lon_max) * 0.5

    # Pad small single-point scenes cleanly (~0.18 deg)
    if (lat_max - lat_min) < 0.16:
        pad_d = (0.18 - (lat_max - lat_min)) * 0.5
        lat_min -= pad_d
        lat_max += pad_d
    if (lon_max - lon_min) < 0.16:
        pad_d = (0.18 - (lon_max - lon_min)) * 0.5
        lon_min -= pad_d
        lon_max += pad_d

    # Fit inside 64% usable width and 38% usable height (central visual stage y=390..1240)
    usable_w = width * 0.64
    usable_h = height * 0.38
    best_z = 7.0
    max_auto_z = 10.6 if pin_lats and not prov_lats else 9.8
    for z_step in range(58, int(max_auto_z * 10) + 1):
        z = z_step / 10.0
        x0, y0 = latlon_to_world_px(lat_max, lon_min, z, 256)
        x1, y1 = latlon_to_world_px(lat_min, lon_max, z, 256)
        if abs(x1 - x0) <= usable_w and abs(y1 - y0) <= usable_h:
            best_z = z
        else:
            break

    z_final = round(max(6.2, min(max_auto_z, best_z)), 2)

    # Compute exact Web Mercator `center_lat` so `target_mid_lat` renders at optical sweet-spot y_svg = 815px
    # (which is cleanly centered between Header/Mini-Locator y=385 and Legend/Subtitle y=1255).
    cx_w, target_mid_y_w = latlon_to_world_px(target_mid_lat, target_mid_lon, z_final, 256)
    sweet_spot_y_svg = 815.0
    delta_world_px = (LOGICAL_H * 0.5 - sweet_spot_y_svg) * (height / float(LOGICAL_H))
    center_lat, center_lon = world_px_to_latlon(cx_w, target_mid_y_w + delta_world_px, z_final, 256)

    return round(center_lat, 5), round(center_lon, 5), z_final


def _compute_dynamic_scale_bar(center_lat: float, zoom: float, basemap_width: int) -> dict[str, Any]:
    """Compute crisp dynamic scale bar (`2..500 กม.`) fitting cleanly in `90..190px`."""
    m_per_basemap_px = meters_per_pixel(center_lat, zoom)
    m_per_svg_px = m_per_basemap_px * (basemap_width / float(LOGICAL_W))

    candidates_km = [2, 5, 10, 20, 25, 50, 100, 200, 250, 500]
    chosen_km = 50
    best_diff = 1e9
    for km in candidates_km:
        px = (km * 1000.0) / m_per_svg_px
        diff = abs(px - 135.0)
        if 76.0 <= px <= 200.0 and diff < best_diff:
            best_diff = diff
            chosen_km = km

    bar_px = (chosen_km * 1000.0) / m_per_svg_px
    return {
        "km": chosen_km,
        "label_th": f"{chosen_km} กม.",
        "width_px": round(bar_px, 1),
        "meters_per_svg_px": round(m_per_svg_px, 2),
    }


def _choose_loupe_position(
    target_px: tuple[float, float],
    all_points: list[tuple[float, float]],
    obstacles: list[tuple[float, float, float, float]],
    explicit_pos: tuple[float, float] | None = None,
) -> tuple[float, float]:
    """
    Place circular 10× satellite loupe (`r=123`, badge halo `[cx-134..cx+134, cy-154..cy+192]`)
    cleanly away from Header, Mini-Locator, Bottom Strip, and main pins/route.
    """
    if explicit_pos is not None:
        lx = max(195.0, min(885.0, float(explicit_pos[0])))
        ly = max(530.0, min(1065.0, float(explicit_pos[1])))
        return lx, ly

    # Safe candidates respecting top Header (y<=212), top-right Mini-Locator (x>=768, y<=388),
    # and Bottom Legend/Subtitle zone (y>=1268 => center y<=1065).
    candidates = [
        (865.0, 615.0),   # Upper-mid right (cleanly below Mini-Locator)
        (865.0, 995.0),   # Lower-mid right (above bottom HUD)
        (215.0, 520.0),   # Upper-mid left (below Title Header)
        (215.0, 995.0),   # Lower-mid left (above bottom HUD)
        (865.0, 810.0),   # Mid right
        (215.0, 765.0),   # Mid left
    ]

    tx, ty = target_px
    best_pos = candidates[0]
    best_score = -1e12
    for cx, cy in candidates:
        loupe_rect = (cx - 134.0, cy - 154.0, cx + 134.0, cy + 192.0)
        obs_penalty = sum(_rect_intersection_area(loupe_rect, obs) for obs in obstacles) * 50.0
        # Distance to all pins / route waypoints (want clear breathing room >= 190px)
        min_pt_dist = min((math.hypot(cx - px, cy - py) for px, py in all_points), default=400.0)
        pt_penalty = max(0.0, 185.0 - min_pt_dist) * 28.0
        # Connector length bonus: ideal 230..480px from target pin
        t_dist = math.hypot(cx - tx, cy - ty)
        conn_bonus = -abs(t_dist - 340.0) * 0.55
        score = min(min_pt_dist, 360.0) * 2.2 + conn_bonus - obs_penalty - pt_penalty
        if score > best_score:
            best_score = score
            best_pos = (cx, cy)
    return best_pos


def _layout_callout_cards(
    pins_raw: list[dict[str, Any]],
    projected_coords: list[tuple[float, float]],
    obstacles: list[tuple[float, float, float, float]],
    numbered_steps: bool,
    loupe_target_px: tuple[float, float] | None = None,
    loupe_center_px: tuple[float, float] | None = None,
) -> list[dict[str, Any]]:
    """
    Automatic Multi-Obstacle Collision-Free Pin Callout Placement Solver.
    Places 23px/17px numbered Thai callout cards cleanly without overlapping:
      - Header / Mini-Locator / 10× Loupe / Bottom Legend & Subtitles
      - Any other pin card or pin marker circle
    Uses 14-direction near/far candidate scoring + iterative separation + strict safe clamping.
    """
    n = len(pins_raw)
    if n == 0:
        return []

    items: list[dict[str, Any]] = []
    for idx, (p, (px, py)) in enumerate(zip(pins_raw, projected_coords)):
        label = str(p.get("label") or p.get("id") or f"จุดที่ {idx + 1}")
        sublabel = str(p.get("sublabel") or "")
        step_val = str(p.get("step") or (idx + 1))

        left_pad = 46.0 if numbered_steps else 18.0
        title_w = _thai_visual_len(label) * 14.5
        sub_w = _thai_visual_len(sublabel) * 10.6
        bw = max(230.0, min(420.0, left_pad + max(title_w, sub_w) + 22.0))
        bh = 74.0 if sublabel else 48.0

        items.append({
            "idx": idx,
            "pin": p,
            "px": px,
            "py": py,
            "bw": bw,
            "bh": bh,
            "label": label,
            "sublabel": sublabel,
            "step": step_val,
            "preferred_side": p.get("badge_side"),
            "bx": px,
            "by": py,
        })

    # All pin marker obstacle rects (r ~ 24px buffer around dot)
    pin_dot_rects = [(it["px"] - 24.0, it["py"] - 24.0, it["px"] + 24.0, it["py"] + 24.0) for it in items]

    def _candidates_for(it: dict[str, Any]) -> list[tuple[str, float, float]]:
        px, py, bw, bh = it["px"], it["py"], it["bw"], it["bh"]
        # Directional offsets (cx_offset, cy_offset) at near & expanded radial bands
        offsets: list[tuple[str, float, float]] = [
            ("right", 44.0, -bh * 0.5),
            ("left", -(bw + 44.0), -bh * 0.5),
            ("top", -bw * 0.5, -(bh + 42.0)),
            ("bottom", -bw * 0.5, 42.0),
            ("top-right", 42.0, -(bh + 24.0)),
            ("bottom-right", 42.0, 28.0),
            ("top-left", -(bw + 42.0), -(bh + 24.0)),
            ("bottom-left", -(bw + 42.0), 28.0),
            # Expanded band for dense clusters (keeps leader line clean without overlapping neighbors!)
            ("top-far", -bw * 0.5, -(bh + 108.0)),
            ("bottom-far", -bw * 0.5, 108.0),
            ("right-top-far", 82.0, -(bh + 76.0)),
            ("right-bot-far", 82.0, 74.0),
            ("left-top-far", -(bw + 82.0), -(bh + 76.0)),
            ("left-bot-far", -(bw + 82.0), 74.0),
        ]
        cands: list[tuple[str, float, float]] = []
        for sname, ox, oy in offsets:
            bx = max(CARD_SAFE_X_MIN, min(CARD_SAFE_X_MAX - bw, px + ox))
            by = max(CARD_SAFE_Y_MIN, min(CARD_SAFE_Y_MAX - bh, py + oy))
            cands.append((sname, bx, by))
        return cands

    def _segs_intersect(p1: tuple[float, float], p2: tuple[float, float], p3: tuple[float, float], p4: tuple[float, float]) -> bool:
        def _ccw(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> float:
            return (c[1] - a[1]) * (b[0] - a[0]) - (b[1] - a[1]) * (c[0] - a[0])
        if math.hypot(p1[0] - p3[0], p1[1] - p3[1]) < 4.0:
            return False
        d1 = _ccw(p3, p4, p1)
        d2 = _ccw(p3, p4, p2)
        d3 = _ccw(p1, p2, p3)
        d4 = _ccw(p1, p2, p4)
        return ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and ((d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0))

    placed_rects: list[tuple[float, float, float, float]] = []
    placed_leaders: list[tuple[tuple[float, float], tuple[float, float], tuple[float, float]]] = []

    # Place pins starting from northernmost / primary edge so parallel corridors stack top-to-bottom cleanly
    order_indices = sorted(range(n), key=lambda k: (items[k]["py"], -items[k]["px"]))

    for i in order_indices:
        it = items[i]
        px, py, bw, bh = it["px"], it["py"], it["bw"], it["bh"]
        pref = str(it["preferred_side"] or "")
        best_bx, best_by = px, py
        best_score = -1e12
        best_anchor = (px, py)

        for sname, bx, by in _candidates_for(it):
            rect = (bx, by, bx + bw, by + bh)
            score = 0.0

            # 1) Hard penalty for hitting Title, Mini-Locator, Loupe, or Bottom Safe Zone
            for obs in obstacles:
                area = _rect_intersection_area(rect, obs)
                if area > 0:
                    score -= area * 25.0 + 4000.0

            # 2) Heavy penalty for overlapping already-placed pin cards (with 14px breathing room)
            for pr in placed_rects:
                area = _rect_intersection_area(_pad_rect(rect, 7.0), _pad_rect(pr, 7.0))
                if area > 0:
                    score -= area * 22.0 + 3600.0

            # 3) Heavy penalty for covering ANY pin dot
            for dr in pin_dot_rects:
                area = _rect_intersection_area(rect, dr)
                if area > 0:
                    score -= area * 18.0 + 2800.0

            # 4) Clean leader geometry + zero leader crossings
            cx_card = bx + bw * 0.5
            cy_card = by + bh * 0.5
            anchor_x = bx if px < bx else (bx + bw if px > bx + bw else px)
            anchor_y = by + bh * 0.5
            if by > py + 24:
                anchor_y = by
                anchor_x = max(bx + 18.0, min(bx + bw - 18.0, px))
            elif by + bh < py - 24:
                anchor_y = by + bh
                anchor_x = max(bx + 18.0, min(bx + bw - 18.0, px))

            stem_len = math.hypot(anchor_x - px, anchor_y - py)
            if stem_len < 16.0:
                score -= (16.0 - stem_len) * 80.0
            score -= stem_len * 1.4

            for prev_pin, prev_anc, prev_card_center in placed_leaders:
                if _segs_intersect((px, py), (anchor_x, anchor_y), prev_pin, prev_anc):
                    score -= 4800.0
                # Geographic Y-order alignment when pins share the same side relative to cluster
                same_side = (cx_card - px) * (prev_card_center[0] - prev_pin[0]) > 0
                if same_side and abs(py - prev_pin[1]) > 4.0:
                    if (py - prev_pin[1]) * (cy_card - prev_card_center[1]) < 0:
                        score -= 950.0
                    else:
                        score += 180.0

            # 5) Keep edge bias balanced (slight preference to inward direction)
            if px > 700 and cx_card < px:
                score += 120.0
            elif px < 380 and cx_card > px:
                score += 120.0

            # 6) Honor caller's preferred side if cleanly free
            if pref and pref == sname:
                score += 220.0

            # 7) Avoid crossing right over the loupe connector line midpoint if known
            if loupe_target_px and loupe_center_px:
                lx_m = (loupe_target_px[0] + loupe_center_px[0]) * 0.5
                ly_m = (loupe_target_px[1] + loupe_center_px[1]) * 0.5
                if math.hypot(cx_card - lx_m, cy_card - ly_m) < 90.0:
                    score -= 420.0

            if score > best_score:
                best_score = score
                best_bx, best_by = bx, by
                best_anchor = (anchor_x, anchor_y)

        it["bx"] = best_bx
        it["by"] = best_by
        placed_rects.append((best_bx, best_by, best_bx + bw, best_by + bh))
        placed_leaders.append(((px, py), best_anchor, (best_bx + bw * 0.5, best_by + bh * 0.5)))

    # Iterative relaxation pass: push apart any residual touching boxes (up to 35 iterations)
    pad = 14.0
    for _ in range(35):
        moved = False
        for i in range(n):
            a = items[i]
            ar = (a["bx"], a["by"], a["bx"] + a["bw"], a["by"] + a["bh"])
            # Push away from fixed obstacles if touching
            for obs in obstacles:
                if _rect_intersection_area(ar, obs) > 0:
                    # Usually bottom strip or top obstacles — push away vertically first
                    if a["by"] + a["bh"] * 0.5 < (obs[1] + obs[3]) * 0.5:
                        a["by"] = max(CARD_SAFE_Y_MIN, obs[1] - a["bh"] - 6.0)
                    else:
                        a["by"] = min(CARD_SAFE_Y_MAX - a["bh"], obs[3] + 6.0)
                    moved = True

            for j in range(i + 1, n):
                b = items[j]
                ox = min(a["bx"] + a["bw"] + pad, b["bx"] + b["bw"] + pad) - max(a["bx"], b["bx"])
                oy = min(a["by"] + a["bh"] + pad, b["by"] + b["bh"] + pad) - max(a["by"], b["by"])
                if ox > 0 and oy > 0:
                    # Push along axis with smaller overlap / more room
                    if oy <= ox + 18.0:
                        shift = oy * 0.54
                        if a["by"] <= b["by"]:
                            a["by"] = max(CARD_SAFE_Y_MIN, a["by"] - shift)
                            b["by"] = min(CARD_SAFE_Y_MAX - b["bh"], b["by"] + shift)
                        else:
                            b["by"] = max(CARD_SAFE_Y_MIN, b["by"] - shift)
                            a["by"] = min(CARD_SAFE_Y_MAX - a["bh"], a["by"] + shift)
                    else:
                        shift = ox * 0.54
                        if a["bx"] <= b["bx"]:
                            a["bx"] = max(CARD_SAFE_X_MIN, a["bx"] - shift)
                            b["bx"] = min(CARD_SAFE_X_MAX - b["bw"], b["bx"] + shift)
                        else:
                            b["bx"] = max(CARD_SAFE_X_MIN, b["bx"] - shift)
                            a["bx"] = min(CARD_SAFE_X_MAX - a["bw"], a["bx"] + shift)
                    moved = True
        if not moved:
            break

    # Final strict safe clamp
    for it in items:
        it["bx"] = round(max(CARD_SAFE_X_MIN, min(CARD_SAFE_X_MAX - it["bw"], it["bx"])), 1)
        it["by"] = round(max(CARD_SAFE_Y_MIN, min(CARD_SAFE_Y_MAX - it["bh"], it["by"])), 1)

    return items


def _compute_camera_choreography(
    focus_points: list[tuple[float, float]],
    primary_pt: tuple[float, float],
    camera_mode: str = "gentle_editorial",
) -> dict[str, Any]:
    """
    Compute camera choreography keyframes.
    `gentle_editorial` (v12.3 default): subtle clean zoom `1.03 -> 1.08 -> 1.12`
    with mild 2–4° tilt & clamped small pan so basemap ALWAYS overscans 1080×1920 edges
    (ZERO dark corner voids, ZERO distorted side labels!).
    """
    if focus_points:
        avg_x = sum(p[0] for p in focus_points) / len(focus_points)
        avg_y = sum(p[1] for p in focus_points) / len(focus_points)
    else:
        avg_x, avg_y = LOGICAL_W * 0.5, 820.0
    px, py = primary_pt

    perspective = 1600
    origin = "50% 44%"

    def _clamped_pan(target_x: float, target_y: float, scale: float, cap_x: float, cap_y: float) -> tuple[float, float]:
        max_dx = min(cap_x, max(0.0, (scale - 1.0) * LOGICAL_W * 0.36))
        max_dy = min(cap_y, max(0.0, (scale - 1.0) * LOGICAL_H * 0.32))
        dx = max(-max_dx, min(max_dx, (540.0 - target_x) * 0.30))
        dy = max(-max_dy, min(max_dy, (820.0 - target_y) * 0.28))
        return round(dx, 1), round(dy, 1)

    def _stage(
        label: str, scale: float, x: float, y: float, rx: float, ry: float, rz: float, t_pct: float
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

    if camera_mode == "flat_static":
        return {
            "mode": "flat_static",
            "perspective_px": perspective,
            "transform_origin": origin,
            "start_transform": _stage("ภาพรวมนิ่งชัดเจน", 1.01, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0),
            "mid_transform": _stage("ซูมเบาๆ โฟกัสพื้นที่", 1.03, 0.0, 0.0, 0.0, 0.0, 0.0, 0.45),
            "end_transform": _stage("คงระยะอ่านง่าย", 1.05, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0),
        }

    if camera_mode == "cinematic_3d":
        mid_x, mid_y = _clamped_pan(avg_x, avg_y, 1.15, 34.0, 42.0)
        end_x, end_y = _clamped_pan(px * 0.65 + avg_x * 0.35, py * 0.65 + avg_y * 0.35, 1.22, 42.0, 48.0)
        return {
            "mode": "cinematic_3d",
            "perspective_px": perspective,
            "transform_origin": origin,
            "start_transform": _stage("มุมกว้างภาคภูมิศาสตร์", 1.08, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0),
            "mid_transform": _stage("เอียงกล้องสแกนแนวเส้นทาง", 1.15, mid_x, mid_y, 10.5, -2.0, -1.2, 0.45),
            "end_transform": _stage("โฟกัสจุดเกิดเหตุ", 1.22, end_x, end_y, 6.5, 1.4, 0.8, 1.0),
        }

    # Default: 'gentle_editorial' — clean Vox / Johnny Harris readability with subtle motion!
    mid_x, mid_y = _clamped_pan(avg_x, avg_y, 1.08, 20.0, 26.0)
    end_x, end_y = _clamped_pan(px * 0.55 + avg_x * 0.45, py * 0.55 + avg_y * 0.45, 1.12, 26.0, 32.0)
    return {
        "mode": "gentle_editorial",
        "perspective_px": perspective,
        "transform_origin": origin,
        "start_transform": _stage("ภาพรวมระดับภูมิภาค", 1.03, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0),
        "mid_transform": _stage("แพนนำสายตาอย่างนุ่มนวล", 1.08, mid_x, mid_y, 4.0, -1.0, -0.5, 0.45),
        "end_transform": _stage("โฟกัสจุดสำคัญชัดเจน", 1.12, end_x, end_y, 2.2, 0.7, 0.3, 1.0),
    }


# ---------------------------------------------------------------------------
# SVG & HUD Components (100% Thai Visible Copy!)
# ---------------------------------------------------------------------------


def _build_mini_locator_svg(
    geojson: dict[str, Any],
    highlight_norm: set[str],
    primary_norm: set[str],
    viewport_bounds: tuple[float, float, float, float],
    primary_latlon: tuple[float, float],
    show_bangkok_ref: bool = True,
    card_x: float = 780.0,
    card_y: float = 58.0,
) -> tuple[str, dict[str, Any]]:
    """
    Build crisp vector 77-Province Thailand Mini-Locator Card in top-right corner (`256×320`).
    Answers immediately:
      1) Where is this in Thailand? (red/gold highlight inside recognizable Thailand silhouette)
      2) How large is the zoom area? (glowing gold viewport box)
      3) How far is it from Bangkok? (`กทม.` marker + `ภาค... • ห่าง กทม. XXX กม.`)
      4) Which way is North? (`↑ เหนือ` clean minimal badge)
    """
    card_w, card_h = 256.0, 320.0
    lat_top, lon_left, lat_bot, lon_right = viewport_bounds

    # Geographic Thailand bounds & proportional equirectangular scaling
    th_lon_min, th_lon_max = 97.15, 105.85
    th_lat_min, th_lat_max = 5.45, 20.55
    cos_mid = math.cos(math.radians(13.2))

    # Inner map frame inside card
    box_x, box_y, box_w, box_h = 16.0, 42.0, 224.0, 238.0
    geo_w = (th_lon_max - th_lon_min) * cos_mid
    geo_h = th_lat_max - th_lat_min
    scale = min(box_w / geo_w, box_h / geo_h)
    draw_w = geo_w * scale
    draw_h = geo_h * scale
    ox = box_x + (box_w - draw_w) * 0.5
    oy = box_y + (box_h - draw_h) * 0.5

    def mproj(lat: float, lon: float) -> tuple[float, float]:
        mx = ox + (lon - th_lon_min) * cos_mid * scale
        my = oy + (th_lat_max - lat) * scale
        return mx, my

    bg_paths: list[str] = []
    hi_paths: list[str] = []
    region_counts: dict[str, int] = {}

    for feat in geojson["features"]:
        props = feat.get("properties", {})
        is_hi = match_province_feature(props, highlight_norm)
        is_prim = match_province_feature(props, primary_norm)
        if is_hi or is_prim:
            rk = str(props.get("reg_royin") or props.get("reg_nesdb") or "central").strip().lower()
            region_counts[rk] = region_counts.get(rk, 0) + (3 if is_prim else 1)

        rings = _iter_polygon_rings(feat["geometry"])
        d_parts: list[str] = []
        for ring in rings:
            pts = [mproj(float(lat), float(lon)) for lon, lat in ring]
            simp = douglas_peucker(pts, eps=0.65 if (is_hi or is_prim) else 1.05)
            if len(simp) >= 3:
                d_parts.append("M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in simp) + " Z")
        if not d_parts:
            continue
        d_str = " ".join(d_parts)
        if is_prim:
            hi_paths.append(f'<path d="{d_str}" fill="#EF4444" stroke="#FECACA" stroke-width="1.2" stroke-linejoin="round"/>')
        elif is_hi:
            hi_paths.append(f'<path d="{d_str}" fill="#F59E0B" stroke="#FDE68A" stroke-width="0.95" stroke-linejoin="round"/>')
        else:
            bg_paths.append(f'<path d="{d_str}" fill="#263B54" stroke="#47617E" stroke-width="0.55" stroke-linejoin="round"/>')

    # Determine dominant Thai region label
    if region_counts:
        top_rk = max(region_counts, key=lambda k: region_counts[k])
        region_th = REGION_TH_MAP.get(top_rk, "ประเทศไทย")
    else:
        region_th = "ประเทศไทย"

    # Clamp main viewport footprint rectangle onto Thailand mini-map
    vx0, vy0 = mproj(lat_top, lon_left)
    vx1, vy1 = mproj(lat_bot, lon_right)
    cx0 = max(ox - 2.0, min(ox + draw_w - 8.0, vx0))
    cy0 = max(oy - 2.0, min(oy + draw_h - 8.0, vy0))
    cx1 = max(cx0 + 8.0, min(ox + draw_w + 2.0, vx1))
    cy1 = max(cy0 + 8.0, min(oy + draw_h + 2.0, vy1))
    vw = max(10.0, cx1 - cx0)
    vh = max(10.0, cy1 - cy0)

    # Bangkok dot + anchor label (100% Thai)
    bkk_dist_km = round(haversine_km(BANGKOK_LAT, BANGKOK_LON, primary_latlon[0], primary_latlon[1]))
    bkk_svg = ""
    if show_bangkok_ref:
        bx_pt, by_pt = mproj(BANGKOK_LAT, BANGKOK_LON)
        # Put กทม. label neatly to left or right so it stays clear of viewport center
        vcx = (cx0 + cx1) * 0.5
        if vcx < bx_pt:
            bkk_lbl_x, bkk_anchor = bx_pt + 7.0, "start"
        else:
            bkk_lbl_x, bkk_anchor = bx_pt - 7.0, "end"
        bkk_svg = (
            f'<circle cx="{bx_pt:.1f}" cy="{by_pt:.1f}" r="4.2" fill="#FFFFFF" stroke="#0B1120" stroke-width="1.4"/>'
            f'<text x="{bkk_lbl_x:.1f}" y="{by_pt + 4.0:.1f}" text-anchor="{bkk_anchor}" '
            'font-family="Prompt, sans-serif" font-size="12" font-weight="800" '
            'stroke="#080E18" stroke-width="3.5" paint-order="stroke fill" fill="#E2E8F0">กทม.</text>'
        )

    if bkk_dist_km <= 35:
        footer_text = "กรุงเทพฯ และปริมณฑล"
    else:
        footer_text = f"{region_th} • ห่าง กทม. {bkk_dist_km:,} กม."

    svg_str = f"""<g id="v12-mini-locator" class="v12-mini-locator" transform="translate({card_x:.1f}, {card_y:.1f})" filter="url(#v12-hud-shadow)">
  <rect x="0" y="0" width="{card_w:.1f}" height="{card_h:.1f}" rx="14" fill="rgba(7, 13, 24, 0.92)" stroke="rgba(148, 184, 220, 0.38)" stroke-width="1.6"/>
  <!-- Card header: ประเทศไทย + compact ↑ เหนือ -->
  <text x="16" y="27" font-family="Prompt, sans-serif" font-size="16" font-weight="800" fill="#F8FAFC">ประเทศไทย</text>
  <g transform="translate(184, 9)">
    <rect width="58" height="24" rx="12" fill="rgba(255, 77, 77, 0.16)" stroke="rgba(255, 90, 82, 0.55)" stroke-width="1.1"/>
    <polygon points="13,5 9,16 13,13.5 17,16" fill="#FF4D4D"/>
    <text x="23" y="16.5" font-family="Prompt, sans-serif" font-size="12.5" font-weight="800" fill="#FCA5A5">เหนือ</text>
  </g>
  <line x1="14" y1="39" x2="{card_w - 14:.1f}" y2="39" stroke="rgba(148, 184, 220, 0.20)" stroke-width="1"/>
  <!-- 77-Province Thailand Silhouette -->
  <g class="v12-mini-thailand">
    {"".join(bg_paths)}
    {"".join(hi_paths)}
  </g>
  <!-- Viewport Scope Footprint -->
  <rect x="{cx0:.1f}" y="{cy0:.1f}" width="{vw:.1f}" height="{vh:.1f}" rx="3" fill="rgba(250, 204, 21, 0.14)" stroke="#FACC15" stroke-width="2.1"/>
  {bkk_svg}
  <!-- Footer Anchor: Region + Distance from Bangkok -->
  <rect x="10" y="{card_h - 34:.1f}" width="{card_w - 20:.1f}" height="26" rx="7" fill="rgba(15, 25, 42, 0.94)" stroke="rgba(250, 204, 21, 0.35)" stroke-width="1"/>
  <text x="{card_w * 0.5:.1f}" y="{card_h - 16.5:.1f}" text-anchor="middle" font-family="Prompt, sans-serif" font-size="13.5" font-weight="800" fill="#FDE68A">{html.escape(footer_text)}</text>
</g>"""

    meta = {
        "region_th": region_th,
        "bangkok_distance_km": bkk_dist_km,
        "footer_text": footer_text,
        "rect": [card_x, card_y, card_x + card_w, card_y + card_h],
    }
    return svg_str, meta


def _build_grid_ticks_svg(
    center_lat: float,
    center_lon: float,
    zoom: float,
    basemap_w: int,
    basemap_h: int,
) -> str:
    """Optional perimeter lat/lon grid lines with 100% Thai `°น.` / `°ตอ.` ticks."""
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
    lon_cur = math.ceil(lon_left / step) * step
    while lon_cur < lon_right:
        wx, _ = latlon_to_world_px(center_lat, lon_cur, zoom, 256)
        x_svg = (wx - left) * sx
        if 80 < x_svg < LOGICAL_W - 80:
            lbl = f"{lon_cur:.1f}°ตอ." if step < 1.0 else f"{int(round(lon_cur))}°ตอ."
            parts.append(
                f'<line x1="{x_svg:.1f}" y1="24" x2="{x_svg:.1f}" y2="1270" '
                'stroke="rgba(160, 198, 235, 0.08)" stroke-width="1" stroke-dasharray="4 10"/>'
            )
            parts.append(
                f'<text x="{x_svg:.1f}" y="44" text-anchor="middle" '
                'font-family="Prompt, sans-serif" font-size="14" font-weight="600" '
                f'fill="rgba(205, 225, 248, 0.52)">{lbl}</text>'
            )
        lon_cur += step

    lat_cur = math.ceil(lat_bot / step) * step
    while lat_cur < lat_top:
        _, wy = latlon_to_world_px(lat_cur, center_lon, zoom, 256)
        y_svg = (wy - top) * sy
        if 220 < y_svg < 1260:
            lbl = f"{lat_cur:.1f}°น." if step < 1.0 else f"{int(round(lat_cur))}°น."
            parts.append(
                f'<line x1="24" y1="{y_svg:.1f}" x2="1056" y2="{y_svg:.1f}" '
                'stroke="rgba(160, 198, 235, 0.08)" stroke-width="1" stroke-dasharray="4 10"/>'
            )
            parts.append(
                f'<text x="36" y="{y_svg + 5:.1f}" text-anchor="start" '
                'font-family="Prompt, sans-serif" font-size="14" font-weight="600" '
                f'fill="rgba(205, 225, 248, 0.52)">{lbl}</text>'
            )
        lat_cur += step

    parts.append("</g>")
    return "\n".join(parts)


def _build_legend_and_scale_svg(
    scale_info: dict[str, Any],
    legend_items: list[dict[str, str]],
    x: float = 44.0,
    y: float = 1288.0,
    max_width: float = 700.0,
) -> str:
    """
    Clean unified Bottom-Left Strip containing a compact Thai Color Legend + Scale Bar,
    strictly ending <= 1378px (leaving bottom: 355px subtitle safe zone 100% open!).
    """
    bar_w = float(scale_info["width_px"])
    lbl_km = html.escape(scale_info["label_th"])

    # Compute compact legend item chips
    chips_svg: list[str] = []
    cur_x = 18.0
    for item in legend_items[:3]:
        col = html.escape(item.get("color", "#EF4444"))
        txt = html.escape(item.get("label", ""))
        kind = item.get("kind", "box")
        item_w = _thai_visual_len(txt) * 11.2 + 28.0
        if cur_x + item_w > max_width - bar_w - 42.0:
            break
        if kind == "line":
            chips_svg.append(f'<line x1="{cur_x:.1f}" y1="26" x2="{cur_x + 18:.1f}" y2="26" stroke="{col}" stroke-width="5" stroke-linecap="round"/>')
        elif kind == "dot":
            chips_svg.append(f'<circle cx="{cur_x + 9:.1f}" cy="26" r="7" fill="{col}" stroke="#FFFFFF" stroke-width="1.8"/>')
        else:
            chips_svg.append(f'<rect x="{cur_x:.1f}" y="17" width="16" height="16" rx="4" fill="{col}" fill-opacity="0.45" stroke="{col}" stroke-width="2"/>')
        chips_svg.append(
            f'<text x="{cur_x + 24:.1f}" y="31.5" font-family="Prompt, sans-serif" font-size="17" font-weight="700" fill="#F1F5F9">{txt}</text>'
        )
        cur_x += item_w + 14.0

    # Place divider + vector scale bar right after legend chips inside one sleek pill
    div_x = max(cur_x + 4.0, 24.0) if chips_svg else 18.0
    sb_x = div_x + (18.0 if chips_svg else 0.0)
    total_w = min(max_width, sb_x + bar_w + 22.0)
    card_h = 56.0
    half = bar_w * 0.5
    q = bar_w * 0.25

    divider_svg = (
        f'<line x1="{div_x:.1f}" y1="12" x2="{div_x:.1f}" y2="{card_h - 12:.1f}" stroke="rgba(148, 184, 220, 0.26)" stroke-width="1.2"/>'
        if chips_svg
        else ""
    )

    return f"""<g id="v12-legend-scale" class="v12-legend-scale" transform="translate({x:.1f}, {y:.1f})" filter="url(#v12-hud-shadow)">
  <rect x="0" y="0" width="{total_w:.1f}" height="{card_h:.1f}" rx="12" fill="rgba(7, 13, 24, 0.90)" stroke="rgba(148, 184, 220, 0.34)" stroke-width="1.4"/>
  {"".join(chips_svg)}
  {divider_svg}
  <g id="v12-scale-bar" class="v12-scale-bar" transform="translate({sb_x:.1f}, 32)">
    <rect x="0" y="0" width="{q:.1f}" height="7" fill="#F8FAFC"/>
    <rect x="{q:.1f}" y="0" width="{q:.1f}" height="7" fill="#1E293B" stroke="#CBD5E1" stroke-width="0.9"/>
    <rect x="{half:.1f}" y="0" width="{half:.1f}" height="7" fill="#F59E0B"/>
    <line x1="0" y1="-5" x2="0" y2="11" stroke="#F8FAFC" stroke-width="1.8"/>
    <line x1="{bar_w:.1f}" y1="-5" x2="{bar_w:.1f}" y2="11" stroke="#F59E0B" stroke-width="1.8"/>
    <text x="0" y="-9" font-family="Prompt, sans-serif" font-size="14.5" font-weight="700" fill="#CBD5E1">0</text>
    <text x="{bar_w:.1f}" y="-9" text-anchor="end" font-family="Prompt, sans-serif" font-size="16" font-weight="800" fill="#FDE68A">{lbl_km}</text>
  </g>
</g>"""


def _build_loupe_svg(
    loupe_meta: dict[str, Any],
    loupe_cx: float,
    loupe_cy: float,
    target_x: float,
    target_y: float,
    loupe_img_href: str,
    label_text: str = "",
    sublabel_text: str = "",
    show_coords: bool = False,
) -> str:
    """
    Clean Circular 246×246 (r=123) 10× Satellite Zoom Loupe:
      - Unobstructed satellite photo center (subtle hairline cross, no heavy military reticle)
      - 100% Thai top pill (`ขยายดาวเทียม 10 เท่า`)
      - Human-readable bottom caption pill (shows place name + Thai context instead of cryptic GPS!)
    """
    r = 123.0
    dx = loupe_cx - target_x
    dy = loupe_cy - target_y
    dist = max(1.0, math.hypot(dx, dy))
    ux, uy = dx / dist, dy / dist

    edge_x = loupe_cx - ux * (r + 5.0)
    edge_y = loupe_cy - uy * (r + 5.0)
    px_perp, py_perp = -uy, ux
    cone_x1 = loupe_cx + px_perp * (r * 0.68)
    cone_y1 = loupe_cy + py_perp * (r * 0.68)
    cone_x2 = loupe_cx - px_perp * (r * 0.68)
    cone_y2 = loupe_cy - py_perp * (r * 0.68)

    main_raw = label_text or "จุดเกิดเหตุ"
    sec_raw = loupe_meta["coord_stamp"] if show_coords else (sublabel_text or "ภาพถ่ายดาวเทียมจริง")
    main_lbl = html.escape(main_raw[:30])
    sec_lbl = html.escape(sec_raw[:34])
    box_w = max(254.0, min(334.0, max(_thai_visual_len(main_raw) * 11.4, _thai_visual_len(sec_raw) * 9.2) + 34.0))

    svg_loupe_link = f"""<g id="v12-layer-loupe-link" class="v12-loupe-part">
  <polygon class="v12-loupe-cone" points="{target_x:.1f},{target_y:.1f} {cone_x1:.1f},{cone_y1:.1f} {cone_x2:.1f},{cone_y2:.1f}"
           fill="rgba(255, 77, 77, 0.08)" stroke="rgba(255, 110, 80, 0.22)" stroke-width="1"/>
  <line class="v12-loupe-connector" x1="{target_x:.1f}" y1="{target_y:.1f}" x2="{edge_x:.1f}" y2="{edge_y:.1f}"
        stroke="#FACC15" stroke-width="2.6" stroke-dasharray="8 6"/>
  <circle cx="{edge_x:.1f}" cy="{edge_y:.1f}" r="5" fill="#FACC15"/>
</g>"""

    svg_loupe_disc = f"""<g id="v12-layer-loupe" class="v12-loupe-group v12-loupe-part">
  <g class="v12-loupe-disc" transform="translate({loupe_cx:.1f}, {loupe_cy:.1f})" filter="url(#v12-card-shadow)">
    <circle r="{r + 7:.1f}" fill="rgba(7, 13, 24, 0.90)" stroke="rgba(255, 255, 255, 0.24)" stroke-width="1.8"/>
    <image href="{html.escape(loupe_img_href)}" x="{-r:.1f}" y="{-r:.1f}" width="{r * 2:.1f}" height="{r * 2:.1f}"
           preserveAspectRatio="xMidYMid slice" clip-path="url(#v12-loupe-clip)"/>
    <circle r="{r:.1f}" fill="url(#v12-loupe-vignette)"/>
    <circle r="{r:.1f}" fill="none" stroke="#FF4D4D" stroke-width="3.8"/>
    <circle r="{r - 6:.1f}" fill="none" stroke="rgba(255, 255, 255, 0.28)" stroke-width="1"/>

    <!-- Minimal non-intrusive center focus indicator -->
    <circle class="v12-radar-ring v12-loupe-pulse" cx="0" cy="0" r="14" data-r-start="9" data-r-end="30" fill="none" stroke="#FF3B30" stroke-width="2.2"/>
    <circle cx="0" cy="0" r="5.5" fill="#FF3B30" stroke="#FFFFFF" stroke-width="2"/>

    <!-- Top Badge (100% Thai) -->
    <rect x="-92" y="{-r - 22:.1f}" width="184" height="28" rx="14" fill="#B91C1C" stroke="#FECACA" stroke-width="1.3"/>
    <text x="0" y="{-r - 2.5:.1f}" text-anchor="middle" font-family="Prompt, sans-serif" font-size="14.5" font-weight="800" fill="#FFFFFF">ขยายดาวเทียม 10 เท่า</text>

    <!-- Clean Human-Readable Bottom Label Pill -->
    <rect x="{-box_w * 0.5:.1f}" y="{r + 10:.1f}" width="{box_w:.1f}" height="54" rx="10" fill="rgba(7, 13, 24, 0.94)" stroke="#FACC15" stroke-width="1.6"/>
    <text x="0" y="{r + 33:.1f}" text-anchor="middle" font-family="Prompt, sans-serif" font-size="17" font-weight="800" fill="#FFFFFF">{main_lbl}</text>
    <text x="0" y="{r + 54:.1f}" text-anchor="middle" font-family="Prompt, sans-serif" font-size="14" font-weight="600" fill="#FDE68A">{sec_lbl}</text>
  </g>
</g>"""
    return svg_loupe_link, svg_loupe_disc


def _build_gsap_timeline_js(
    camera_choreo: dict[str, Any],
    total_km: float,
    route_ids: list[str],
    has_loupe: bool = True,
) -> str:
    """
    4-Beat Guided Storytelling GSAP Timeline (zero MotionPathPlugin needed, zero repeat: -1):
      Beat 1 (0–20%): Region & highlighted provinces draw-on cleanly
      Beat 2 (14–44%): Numbered pins & callout cards pop in sequentially (1 -> 2 -> 3)
      Beat 3 (34–74%): Route draws smoothly + directional mover + live distance counter
      Beat 4 (52–92%): Circular 10× Satellite Loupe zooms in softly
    """
    choreo_json = json.dumps(camera_choreo, ensure_ascii=False)
    route_ids_json = json.dumps(route_ids, ensure_ascii=False)
    return f"""// HyperFrames Studio v12.3 — Clarity-First Guided Cartography Choreography
(function() {{
  const V12_CAMERA = {choreo_json};
  const V12_ROUTE_IDS = {route_ids_json};
  const V12_TOTAL_KM = {total_km:.1f};
  const V12_HAS_LOUPE = {"true" if has_loupe else "false"};

  window.v12SetRouteProgress = function(routeId, progress) {{
    const t = Math.max(0, Math.min(1, progress));
    const back = document.getElementById('v12-route-back-' + routeId);
    const path = document.getElementById('v12-route-path-' + routeId);
    const dash = document.getElementById('v12-route-dash-' + routeId);
    const glow = document.getElementById('v12-route-glow-' + routeId);
    const mover = document.querySelector('.v12-mover[data-route-id="' + routeId + '"]');
    if (!path) return;
    const len = path.getTotalLength();
    [back, path, glow].forEach(el => {{
      if (el) {{
        el.style.strokeDasharray = len;
        el.style.strokeDashoffset = (1 - t) * len;
      }}
    }});
    if (dash) {{
      dash.style.opacity = t > 0.03 ? 0.92 : 0;
      dash.style.strokeDashoffset = -t * 160;
    }}
    if (mover && len > 0) {{
      const mt = t >= 0.98 ? 0.94 : t;
      const pt = path.getPointAtLength(mt * len);
      const ptAhead = path.getPointAtLength(Math.min(len, mt * len + 4));
      const angle = Math.atan2(ptAhead.y - pt.y, ptAhead.x - pt.x) * 180 / Math.PI;
      mover.setAttribute('transform', `translate(${{pt.x.toFixed(1)}}, ${{pt.y.toFixed(1)}}) rotate(${{angle.toFixed(1)}})`);
      mover.style.opacity = t > 0.02 ? 1 : 0;
    }}
  }};

  window.v12BuildCartographyTimeline = function(gsapRef, opts) {{
    const g = gsapRef || window.gsap;
    if (!g) return null;
    const dur = (opts && opts.duration) || 8.0;
    const tl = g.timeline({{ defaults: {{ ease: 'power2.out' }} }});
    const stage = document.querySelector('.v12-map-stage');

    // Stage Camera: Gentle Editorial Motion (clean readability, zero corner voids)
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
      }}, 0.12)
      .to(stage, {{
        duration: dur * 0.45,
        scale: s2.scale, x: s2.x, y: s2.y,
        rotationX: s2.rotateX, rotationY: s2.rotateY, rotationZ: s2.rotateZ,
        ease: 'power1.inOut'
      }}, dur * 0.52);
    }}

    // Beat 1: Highlighted province outline draw-on
    document.querySelectorAll('.v12-prov-highlight').forEach((p, idx) => {{
      const len = p.getTotalLength ? p.getTotalLength() : 1200;
      g.set(p, {{ strokeDasharray: len, strokeDashoffset: len, fillOpacity: 0 }});
      tl.to(p, {{ strokeDashoffset: 0, fillOpacity: 1, duration: 0.95, ease: 'power2.out' }}, 0.15 + idx * 0.08);
    }});

    // Beat 2: Numbered story pins & callout cards pop in sequentially (1 -> 2 -> 3)
    const pinGroups = Array.from(document.querySelectorAll('.v12-pin-group'))
      .sort((a, b) => Number(a.getAttribute('data-step-idx') || 0) - Number(b.getAttribute('data-step-idx') || 0));
    pinGroups.forEach((pg, idx) => {{
      g.set(pg, {{ opacity: 0, y: 10 }});
      tl.to(pg, {{ opacity: 1, y: 0, duration: 0.42, ease: 'back.out(1.25)' }}, dur * 0.14 + idx * 0.28);
    }});

    // Beat 3: Direct GSAP route tweens (work reliably even under seek() with suppressed events!)
    const routeStart = dur * 0.34;
    const routeDur = dur * 0.42;
    const distProxy = {{ progress: 0 }};
    const distEl = document.querySelector('.v12-distance-val');
    if (V12_ROUTE_IDS.length > 0) {{
      V12_ROUTE_IDS.forEach(rid => {{
        const back = document.getElementById('v12-route-back-' + rid);
        const path = document.getElementById('v12-route-path-' + rid);
        const glow = document.getElementById('v12-route-glow-' + rid);
        const dash = document.getElementById('v12-route-dash-' + rid);
        const mover = document.querySelector('.v12-mover[data-route-id="' + rid + '"]');
        if (!path) return;
        const len = path.getTotalLength();
        [back, path, glow].forEach(el => {{
          if (el) {{
            g.set(el, {{ strokeDasharray: len, strokeDashoffset: len }});
            tl.to(el, {{ strokeDashoffset: 0, duration: routeDur, ease: 'power1.inOut' }}, routeStart);
          }}
        }});
        if (dash) {{
          g.set(dash, {{ opacity: 0, strokeDashoffset: 0 }});
          tl.to(dash, {{ opacity: 0.92, duration: 0.25 }}, routeStart + 0.05);
          tl.to(dash, {{ strokeDashoffset: -160, duration: routeDur, ease: 'none' }}, routeStart);
        }}
        if (mover) {{
          g.set(mover, {{ opacity: 0 }});
          tl.to(mover, {{ opacity: 1, duration: 0.2 }}, routeStart + 0.04);
        }}
      }});

      const chevrons = document.querySelectorAll('.v12-route-chevron');
      if (chevrons.length) {{
        g.set(chevrons, {{ opacity: 0 }});
        tl.to(chevrons, {{ opacity: 1, duration: 0.35, stagger: 0.08 }}, routeStart + routeDur * 0.35);
      }}

      tl.to(distProxy, {{
        progress: 1,
        duration: routeDur,
        ease: 'power1.inOut',
        onUpdate: function() {{
          V12_ROUTE_IDS.forEach(rid => {{
            const path = document.getElementById('v12-route-path-' + rid);
            const mover = document.querySelector('.v12-mover[data-route-id="' + rid + '"]');
            if (path && mover) {{
              const len = path.getTotalLength();
              const mt = distProxy.progress >= 0.98 ? 0.94 : distProxy.progress;
              const pt = path.getPointAtLength(mt * len);
              const ptAhead = path.getPointAtLength(Math.min(len, mt * len + 4));
              const angle = Math.atan2(ptAhead.y - pt.y, ptAhead.x - pt.x) * 180 / Math.PI;
              mover.setAttribute('transform', `translate(${{pt.x.toFixed(1)}}, ${{pt.y.toFixed(1)}}) rotate(${{angle.toFixed(1)}})`);
            }}
          }});
          if (distEl) {{
            const km = Math.round(distProxy.progress * V12_TOTAL_KM);
            distEl.textContent = km.toLocaleString('th-TH') + ' กม.';
          }}
        }}
      }}, routeStart);
    }}

    const routePill = document.querySelector('.v12-route-mid-pill');
    if (routePill) {{
      g.set(routePill, {{ opacity: 0, scale: 0.85, transformOrigin: 'center center' }});
      tl.to(routePill, {{ opacity: 1, scale: 1, duration: 0.38, ease: 'back.out(1.3)' }}, dur * 0.56);
    }}

    // Beat 4: Circular 10× Satellite Zoom Loupe (cone/connector behind cards, disc on top)
    const loupeLink = document.getElementById('v12-layer-loupe-link');
    const loupeDisc = document.querySelector('.v12-loupe-group');
    if (V12_HAS_LOUPE) {{
      if (loupeLink) {{
        g.set(loupeLink, {{ opacity: 0 }});
        tl.to(loupeLink, {{ opacity: 1, duration: 0.45, ease: 'power1.out' }}, dur * 0.52);
      }}
      if (loupeDisc) {{
        g.set(loupeDisc, {{ opacity: 0, scale: 0.78, transformOrigin: 'center center' }});
        tl.to(loupeDisc, {{ opacity: 1, scale: 1, duration: 0.65, ease: 'back.out(1.35)' }}, dur * 0.52);
      }}
    }}

    // Safe bounded concentric radar ripples (pure SVG attr radius -> zero transform origin drift!)
    document.querySelectorAll('.v12-radar-ring').forEach((ring, i) => {{
      const rStart = parseFloat(ring.getAttribute('data-r-start') || '16');
      const rEnd = parseFloat(ring.getAttribute('data-r-end') || '42');
      g.fromTo(ring,
        {{ attr: {{ r: rStart }}, opacity: 0.85 }},
        {{ attr: {{ r: rEnd }}, opacity: 0, duration: 1.5, repeat: 5, delay: 0.25 + (i % 3) * 0.4, ease: 'power1.out' }}
      );
    }});

    return tl;
  }};
}})();
"""


def _build_css_styles() -> str:
    return """/* HyperFrames Studio v12.3 — Clarity-First Broadcast Cartography CSS */
.v12-map-viewport {
  position: relative;
  width: 1080px;
  height: 1920px;
  overflow: hidden;
  background: #081221;
  perspective: 1600px;
  font-family: 'Prompt', sans-serif;
}
.v12-map-stage {
  position: absolute;
  inset: 0;
  width: 1080px;
  height: 1920px;
  transform-style: preserve-3d;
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
.v12-title-badge {
  position: absolute;
  left: 44px;
  top: 58px;
  width: 716px;
  background: rgba(7, 13, 24, 0.92);
  border: 1.5px solid rgba(148, 184, 220, 0.36);
  border-left: 7px solid #FF3B30;
  border-radius: 14px;
  padding: 14px 22px;
  color: #F8FAFC;
  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.56);
}
.v12-title-badge .v12-kicker {
  font-family: 'Prompt', sans-serif;
  font-size: 16px;
  font-weight: 800;
  color: #FCA5A5;
  margin-bottom: 3px;
}
.v12-title-badge .v12-title {
  font-family: 'Prompt', sans-serif;
  font-size: 25px;
  font-weight: 800;
  line-height: 1.24;
  color: #FFFFFF;
}
.v12-title-badge .v12-subtitle {
  font-family: 'Prompt', sans-serif;
  font-size: 17.5px;
  font-weight: 600;
  line-height: 1.32;
  color: #CBD5E1;
  margin-top: 5px;
}
.v12-distance-hud {
  position: absolute;
  right: 44px;
  top: 1284px;
  background: rgba(7, 13, 24, 0.92);
  border: 1.6px solid rgba(250, 204, 21, 0.72);
  border-left: 6px solid #FF3B30;
  border-radius: 12px;
  padding: 8px 18px;
  color: #F8FAFC;
  text-align: right;
  box-shadow: 0 10px 28px rgba(0, 0, 0, 0.52);
}
.v12-distance-hud .v12-hud-kicker {
  display: block;
  font-family: 'Prompt', sans-serif;
  font-size: 14.5px;
  font-weight: 700;
  color: #FCA5A5;
}
.v12-distance-hud .v12-distance-val {
  display: block;
  font-family: 'Prompt', sans-serif;
  font-size: 30px;
  font-weight: 800;
  color: #FACC15;
  line-height: 1.14;
  margin-top: 1px;
}
.v12-src-strip {
  position: absolute;
  right: 44px;
  top: 1358px;
  background: rgba(7, 13, 24, 0.86);
  border: 1px solid rgba(253, 230, 138, 0.34);
  border-radius: 6px;
  padding: 3px 11px;
  font-family: 'Prompt', sans-serif;
  font-size: 14px;
  font-weight: 600;
  color: #FDE68A;
}
.v12-src-strip--solo {
  top: 1300px;
}
"""


# ---------------------------------------------------------------------------
# Built-In Visible Text & Layout Self-QA Auditor
# ---------------------------------------------------------------------------


class _VisibleTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._skip = 0
        self.chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style", "title"):
            self._skip += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style", "title") and self._skip > 0:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if self._skip == 0 and data.strip():
            self.chunks.append(data.strip())


def _audit_map_pack(
    html_fragment: str,
    css_styles: str,
    gsap_js: str,
    cards_layout: list[dict[str, Any]],
    loupe_rect: tuple[float, float, float, float] | None,
    obstacles: list[tuple[float, float, float, float]],
    max_hud_y: float,
) -> dict[str, Any]:
    parser = _VisibleTextExtractor()
    parser.feed(html_fragment)
    visible = " ".join(parser.chunks)
    eng_tokens = sorted(set(re.findall(r"[A-Za-z]+", visible)))

    has_backdrop = bool(re.search(r"backdrop-filter", css_styles + html_fragment, re.I))
    has_transition = bool(re.search(r"(?<![-\w])transition\s*:", css_styles + html_fragment, re.I))
    has_infinite_repeat = bool(re.search(r"repeat\s*:\s*-1", gsap_js))

    pin_overlaps = 0
    loupe_overlaps = 0
    obstacle_overlaps = 0
    edge_clips = 0

    for i, a in enumerate(cards_layout):
        ar = (a["bx"], a["by"], a["bx"] + a["bw"], a["by"] + a["bh"])
        if ar[0] < 80.0 or ar[2] > 1000.0 or ar[1] < 40.0 or ar[3] > 1390.0:
            edge_clips += 1
        if loupe_rect and _rect_intersection_area(ar, loupe_rect) > 10.0:
            loupe_overlaps += 1
        for obs in obstacles:
            if _rect_intersection_area(ar, obs) > 10.0:
                obstacle_overlaps += 1
        for j in range(i + 1, len(cards_layout)):
            b = cards_layout[j]
            br = (b["bx"], b["by"], b["bx"] + b["bw"], b["by"] + b["bh"])
            if _rect_intersection_area(ar, br) > 10.0:
                pin_overlaps += 1

    max_card_y = max((c["by"] + c["bh"] for c in cards_layout), default=0.0)
    max_element_y = round(max(max_hud_y, max_card_y, loupe_rect[3] if loupe_rect else 0.0), 1)

    passed = (
        len(eng_tokens) == 0
        and not has_backdrop
        and not has_transition
        and not has_infinite_repeat
        and pin_overlaps == 0
        and loupe_overlaps == 0
        and obstacle_overlaps == 0
        and edge_clips == 0
        and max_element_y <= 1395.0
    )

    return {
        "passed": passed,
        "english_tokens": eng_tokens,
        "has_backdrop_filter": has_backdrop,
        "has_transition": has_transition,
        "has_infinite_repeat": has_infinite_repeat,
        "pin_overlaps": pin_overlaps,
        "loupe_overlaps": loupe_overlaps,
        "obstacle_overlaps": obstacle_overlaps,
        "edge_clips": edge_clips,
        "max_element_y": max_element_y,
    }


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
    style: str = "editorial_clarity",
    show_basemap_labels: bool = False,
    loupe_zoom: int = 14,
    loupe_pos: tuple[float, float] | None = None,
    title_badge: str = "",
    geojson_path: Path | str | None = None,
    *,
    subtitle_badge: str = "",
    show_mini_locator: bool = True,
    show_loupe: bool = True,
    show_legend: bool = True,
    show_grid: bool = False,
    show_bangkok_ref: bool = True,
    numbered_steps: bool = True,
    focus_dim_opacity: float = 0.44,
    source_credit: str = "แผนที่ดาวเทียมและขอบเขตจังหวัดไทย",
    legend_items: list[dict[str, str]] | None = None,
    camera_mode: str = "gentle_editorial",
    loupe_show_coords: bool = False,
    local_fonts_dir: str | None = None,
) -> dict[str, Any]:
    """
    Build a complete HyperFrames v12.3 Clarity-First Broadcast Cartography Map Pack.
    100% backward-compatible with v12.0–v12.2 signature while solving all mobile readability,
    Thai localization, mini-locator context, spotlight focus, and auto-collision problems.
    """
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    geojson = load_thailand_provinces(geojson_path)
    highlight_norm = {normalize_province_name(p) for p in (highlight_provinces or [])}
    primary_norm = {normalize_province_name(p) for p in (primary_provinces or [])}
    highlight_norm |= primary_norm

    norm_routes: list[dict[str, Any]] = []
    if routes:
        for idx, r in enumerate(routes):
            norm_routes.append({
                "id": str(r.get("id") or f"route_{idx + 1}"),
                "label": str(r.get("label") or f"เส้นทางที่ {idx + 1}"),
                "coords": [(float(c[0]), float(c[1])) for c in r.get("coords", [])],
                "color": str(r.get("color") or "#F59E0B"),
                "icon": str(r.get("icon") or "arrow"),
            })
    elif route_coords and len(route_coords) >= 2:
        norm_routes.append({
            "id": "route_main",
            "label": "เส้นทางหลัก",
            "coords": [(float(c[0]), float(c[1])) for c in route_coords],
            "color": "#F59E0B",
            "icon": "arrow",
        })

    auto_lat, auto_lon, auto_z = _compute_auto_viewport(geojson, highlight_norm, pins, norm_routes, width, height)
    c_lat = float(center_lat) if center_lat is not None else auto_lat
    c_lon = float(center_lon) if center_lon is not None else auto_lon
    z_val = float(zoom) if zoom is not None else auto_z

    cx_w, cy_w = latlon_to_world_px(c_lat, c_lon, z_val, 256)
    left_w = cx_w - width / 2.0
    top_w = cy_w - height / 2.0
    sx = LOGICAL_W / float(width)
    sy = LOGICAL_H / float(height)

    def project(lat: float, lon: float) -> tuple[float, float]:
        wx, wy = latlon_to_world_px(lat, lon, z_val, 256)
        return (wx - left_w) * sx, (wy - top_w) * sy

    lat_top, lon_left = world_px_to_latlon(left_w, top_w, z_val, 256)
    lat_bot, lon_right = world_px_to_latlon(left_w + width, top_w + height, z_val, 256)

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

    # 2. Project exact 77-Province GeoJSON Polygons + Spotlight Mask Geometry
    neighbor_paths_svg: list[str] = []
    highlight_paths_svg: list[str] = []
    focus_mask_cutouts: list[str] = []
    matched_provinces_meta: list[dict[str, Any]] = []
    highlight_label_candidates: list[dict[str, Any]] = []
    neighbor_label_candidates: list[dict[str, Any]] = []
    focus_points: list[tuple[float, float]] = []

    margin = 260.0
    for feat in geojson["features"]:
        props = feat.get("properties", {})
        en_name, th_name, code = _feature_name_keys(props)
        is_highlight = match_province_feature(props, highlight_norm)
        is_primary = match_province_feature(props, primary_norm)

        rings = _iter_polygon_rings(feat["geometry"])
        ring_d_parts: list[str] = []
        proj_simp_rings: list[list[tuple[float, float]]] = []
        prov_xs: list[float] = []
        prov_ys: list[float] = []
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
            simp = douglas_peucker(proj_pts, eps=0.95 if is_highlight else 1.50)
            if len(simp) < 3:
                continue
            d_ring = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in simp) + " Z"
            ring_d_parts.append(d_ring)
            total_len += _polyline_length(simp)
            if is_highlight:
                proj_simp_rings.append(simp)
                prov_xs.extend(p[0] for p in simp)
                prov_ys.extend(p[1] for p in simp)

            bbox_area = (max(xs) - min(xs)) * (max(ys) - min(ys))
            if bbox_area > largest_ring_area:
                largest_ring_area = bbox_area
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
            # Clean luminous fill WITHOUT cluttered diagonal crosshatch!
            fill_col = "rgba(239, 68, 68, 0.30)" if is_primary else "rgba(245, 158, 11, 0.22)"
            stroke_col = "#FF4D4D" if is_primary else "#FBBF24"
            stroke_w = "3.8" if is_primary else "2.6"
            highlight_paths_svg.append(
                f'<path class="{cls}" data-pro-code="{html.escape(code)}" '
                f'data-pro-en="{en_esc}" data-pro-th="{th_esc}" data-length="{total_len:.1f}" '
                f'd="{full_d}" fill="{fill_col}" stroke="{stroke_col}" stroke-width="{stroke_w}" '
                f'stroke-linejoin="round" filter="url(#v12-glow-red)"/>'
            )
            focus_mask_cutouts.append(f'<path d="{full_d}" fill="#000000"/>')

            if prov_xs and prov_ys:
                vis_bx0 = max(CARD_SAFE_X_MIN + 24.0, min(prov_xs))
                vis_bx1 = min(CARD_SAFE_X_MAX - 24.0, max(prov_xs))
                vis_by0 = max(CARD_SAFE_Y_MIN + 20.0, min(prov_ys))
                vis_by1 = min(CARD_SAFE_Y_MAX - 20.0, max(prov_ys))
                if vis_bx1 > vis_bx0 + 30.0 and vis_by1 > vis_by0 + 24.0:
                    if centroid_pt is not None:
                        cx_p = max(vis_bx0 + 18.0, min(vis_bx1 - 18.0, centroid_pt[0]))
                        cy_p = max(vis_by0 + 16.0, min(vis_by1 - 16.0, centroid_pt[1]))
                    else:
                        cx_p = (vis_bx0 + vis_bx1) * 0.5
                        cy_p = (vis_by0 + vis_by1) * 0.5
                    focus_points.append((cx_p, cy_p))
                    highlight_label_candidates.append({
                        "th": th_name,
                        "is_primary": is_primary,
                        "cx": cx_p,
                        "cy": cy_p,
                        "bbox": (vis_bx0, vis_by0, vis_bx1, vis_by1),
                        "rings": proj_simp_rings,
                    })
            elif centroid_pt is not None:
                focus_points.append(centroid_pt)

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
                f'd="{full_d}" fill="rgba(36, 56, 82, 0.14)" stroke="rgba(148, 184, 220, 0.28)" '
                f'stroke-width="1.1" stroke-linejoin="round"/>'
            )
            if centroid_pt is not None:
                cx_p, cy_p = centroid_pt
                if 130 < cx_p < LOGICAL_W - 130 and 260 < cy_p < 1210 and largest_ring_area > 5500:
                    is_bkk = normalize_province_name(en_name) == "bangkok"
                    neighbor_label_candidates.append({
                        "th": "กรุงเทพฯ" if is_bkk else th_name,
                        "cx": cx_p,
                        "cy": cy_p,
                        "score": (1e9 if is_bkk else largest_ring_area),
                    })

    # Build hard obstacle rectangles for automatic layout
    obstacles: list[tuple[float, float, float, float]] = [
        (0.0, 1265.0, float(LOGICAL_W), float(LOGICAL_H)),  # Bottom strip + 355px subtitle zone
    ]
    if title_badge:
        obstacles.append((36.0, 48.0, 758.0, 214.0 if subtitle_badge else 178.0))
    if show_mini_locator:
        obstacles.append((768.0, 48.0, 1044.0, 390.0))

    # 3. Project Pin Coordinates & Place 10× Loupe FIRST (so pin cards cleanly avoid it!)
    pin_proj_coords: list[tuple[float, float]] = []
    all_subject_pts: list[tuple[float, float]] = []
    primary_pin_raw: dict[str, Any] | None = None
    for idx, p in enumerate(pins):
        plat, plon = float(p["lat"]), float(p["lon"])
        pt = project(plat, plon)
        pin_proj_coords.append(pt)
        all_subject_pts.append(pt)
        focus_points.append(pt)
        if primary_pin_raw is None and bool(p.get("primary", idx == 0)):
            primary_pin_raw = p
    if primary_pin_raw is None and pins:
        primary_pin_raw = pins[0]

    for r in norm_routes:
        for lat, lon in r["coords"]:
            pt = project(lat, lon)
            all_subject_pts.append(pt)
            focus_points.append(pt)

    # Loupe asset & smart placement
    if loupe_target is not None:
        l_lat = float(loupe_target["lat"])
        l_lon = float(loupe_target["lon"])
        l_label = str(loupe_target.get("label") or "")
        l_sublabel = str(loupe_target.get("sublabel") or "")
    elif primary_pin_raw is not None:
        l_lat = float(primary_pin_raw["lat"])
        l_lon = float(primary_pin_raw["lon"])
        l_label = str(primary_pin_raw.get("label") or "")
        l_sublabel = str(primary_pin_raw.get("sublabel") or "")
    else:
        l_lat, l_lon, l_label, l_sublabel = c_lat, c_lon, "จุดสำคัญ", ""

    loupe_jpg = out_path / "loupe_crop.jpg"
    loupe_meta: dict[str, Any] = {}
    svg_loupe_link = ""
    svg_loupe = ""
    loupe_rect: tuple[float, float, float, float] | None = None
    target_svg_x, target_svg_y = project(l_lat, l_lon)

    if show_loupe:
        loupe_meta = render_satellite_loupe(loupe_jpg, l_lat, l_lon, loupe_zoom=loupe_zoom, size_px=520)
        loupe_cx, loupe_cy = _choose_loupe_position(
            (target_svg_x, target_svg_y), all_subject_pts, obstacles, explicit_pos=loupe_pos
        )
        loupe_meta["loupe_center_svg"] = [round(loupe_cx, 1), round(loupe_cy, 1)]
        loupe_meta["target_pin_svg"] = [round(target_svg_x, 1), round(target_svg_y, 1)]
        loupe_meta["diameter_px"] = 246
        loupe_meta["label"] = l_label
        loupe_rect = (loupe_cx - 134.0, loupe_cy - 154.0, loupe_cx + 134.0, loupe_cy + 192.0)
        obstacles.append(loupe_rect)
        svg_loupe_link, svg_loupe = _build_loupe_svg(
            loupe_meta=loupe_meta,
            loupe_cx=loupe_cx,
            loupe_cy=loupe_cy,
            target_x=target_svg_x,
            target_y=target_svg_y,
            loupe_img_href="loupe_crop.jpg",
            label_text=l_label,
            sublabel_text=l_sublabel,
            show_coords=loupe_show_coords,
        )
    else:
        loupe_cx, loupe_cy = None, None
        loupe_meta = {"enabled": False, "lat": l_lat, "lon": l_lon, "coord_stamp": format_coord_stamp(l_lat, l_lon)}

    # 4. Run Multi-Obstacle Auto-Layout for Numbered Story Pins & Callout Cards
    cards_layout = _layout_callout_cards(
        pins_raw=pins,
        projected_coords=pin_proj_coords,
        obstacles=obstacles,
        numbered_steps=numbered_steps,
        loupe_target_px=(target_svg_x, target_svg_y) if show_loupe else None,
        loupe_center_px=(loupe_cx, loupe_cy) if (show_loupe and loupe_cx is not None and loupe_cy is not None) else None,
    )

    pins_svg_parts: list[str] = ['<g id="v12-layer-pins">']
    projected_pins: list[dict[str, Any]] = [{} for _ in cards_layout]
    occupied_rects: list[tuple[float, float, float, float]] = list(obstacles)
    leader_segments: list[tuple[tuple[float, float], tuple[float, float]]] = []

    # Detect tight pin clusters (< 36px apart) to use compact crisp pin markers
    dense_flags: list[bool] = []
    for i, a in enumerate(cards_layout):
        min_d = min(
            (math.hypot(a["px"] - b["px"], a["py"] - b["py"]) for j, b in enumerate(cards_layout) if i != j),
            default=999.0,
        )
        dense_flags.append(min_d < 36.0)

    # Render in reverse order in SVG DOM so Step #1 (primary) always sits cleanly on top of tight clusters,
    # while GSAP Beat 2 animates via `data-step-idx` (0 -> 1 -> 2 -> ...)!
    rendered_groups: list[str] = []
    for item in cards_layout:
        p = item["pin"]
        idx = item["idx"]
        px, py = item["px"], item["py"]
        bx, by = item["bx"], item["by"]
        bw, bh = item["bw"], item["bh"]
        label = item["label"]
        sublabel = item["sublabel"]
        step_str = item["step"]
        pid = str(p.get("id") or f"pin_{idx + 1}")
        is_prim = bool(p.get("primary", idx == 0))
        color = str(p.get("color") or ("#FF3B30" if is_prim else "#F59E0B"))
        plat, plon = float(p["lat"]), float(p["lon"])

        occupied_rects.append((bx, by, bx + bw, by + bh))
        occupied_rects.append((px - 22.0, py - 22.0, px + 22.0, py + 22.0))

        projected_pins[idx] = {
            "id": pid,
            "step": step_str if numbered_steps else None,
            "label": label,
            "sublabel": sublabel,
            "lat": plat,
            "lon": plon,
            "primary": is_prim,
            "color": color,
            "svg_x": round(px, 1),
            "svg_y": round(py, 1),
            "badge_box": [bx, by, round(bw, 1), round(bh, 1)],
            "coord_stamp": format_coord_stamp(plat, plon),
        }

        # Clean leader line from pin edge to nearest card edge
        anchor_x = bx if px < bx else (bx + bw if px > bx + bw else px)
        anchor_y = by + bh * 0.5
        if by > py + 24:
            anchor_y = by
            anchor_x = max(bx + 18.0, min(bx + bw - 18.0, px))
        elif by + bh < py - 24:
            anchor_y = by + bh
            anchor_x = max(bx + 18.0, min(bx + bw - 18.0, px))

        leader_segments.append(((px, py), (anchor_x, anchor_y)))
        # Protect midpoint along leader segment too
        occupied_rects.append(((px + anchor_x) * 0.5 - 18.0, (py + anchor_y) * 0.5 - 18.0, (px + anchor_x) * 0.5 + 18.0, (py + anchor_y) * 0.5 + 18.0))

        lbl_esc = html.escape(label)
        sub_esc = html.escape(sublabel)
        is_dense = dense_flags[idx]
        r_core = (13.0 if is_dense else 17.0) if numbered_steps else (11.5 if is_prim else 9.0)
        dot_font_size = 14.5 if is_dense else 18.0
        dot_dy = 5.2 if is_dense else 6.5
        left_text_x = 50.0 if numbered_steps else 18.0
        title_y = 32.0 if sublabel else 31.0

        step_badge_dot = (
            f'<text x="{px:.1f}" y="{py + dot_dy:.1f}" text-anchor="middle" '
            f'font-family="Prompt, sans-serif" font-size="{dot_font_size:.1f}" font-weight="800" fill="#FFFFFF">'
            f"{html.escape(step_str)}</text>"
            if numbered_steps
            else ""
        )
        step_badge_card = (
            f'<rect x="14" y="{14 if sublabel else 11}" width="28" height="28" rx="9" fill="{color}"/>'
            f'<text x="28" y="{34 if sublabel else 31}" text-anchor="middle" '
            f'font-family="Prompt, sans-serif" font-size="17" font-weight="800" fill="#FFFFFF">{html.escape(step_str)}</text>'
            if numbered_steps
            else ""
        )

        rendered_groups.append(f"""  <g class="v12-pin-group" data-pin-id="{html.escape(pid)}" data-step-idx="{idx}">
    <circle class="v12-radar-ring v12-radar-r1" cx="{px:.1f}" cy="{py:.1f}" r="{r_core * 1.4:.1f}"
            data-r-start="{r_core * 1.15:.1f}" data-r-end="{r_core * 2.55:.1f}" fill="none" stroke="{color}" stroke-width="2.4" opacity="0.82"/>
    <circle class="v12-radar-ring v12-radar-r2" cx="{px:.1f}" cy="{py:.1f}" r="{r_core * 1.9:.1f}"
            data-r-start="{r_core * 1.35:.1f}" data-r-end="{r_core * 3.15:.1f}" fill="none" stroke="#FACC15" stroke-width="1.5" opacity="0.45"/>
    <polyline points="{px:.1f},{py:.1f} {anchor_x:.1f},{anchor_y:.1f}"
              fill="none" stroke="rgba(7, 13, 24, 0.85)" stroke-width="5"/>
    <polyline points="{px:.1f},{py:.1f} {anchor_x:.1f},{anchor_y:.1f}"
              fill="none" stroke="{color}" stroke-width="2.4"/>
    <circle cx="{anchor_x:.1f}" cy="{anchor_y:.1f}" r="4.2" fill="#FFFFFF" stroke="{color}" stroke-width="1.8"/>
    <circle cx="{px:.1f}" cy="{py:.1f}" r="{r_core + 4:.1f}" fill="rgba(7, 13, 24, 0.82)"/>
    <circle cx="{px:.1f}" cy="{py:.1f}" r="{r_core:.1f}" fill="{color}" stroke="#FFFFFF" stroke-width="2.8" filter="url(#v12-card-shadow)"/>
    {step_badge_dot}
    <g transform="translate({bx:.1f}, {by:.1f})" filter="url(#v12-card-shadow)">
      <rect width="{bw:.1f}" height="{bh:.1f}" rx="11" fill="rgba(7, 13, 24, 0.94)" stroke="{color}" stroke-width="2"/>
      <rect width="7" height="{bh:.1f}" rx="3.5" fill="{color}"/>
      {step_badge_card}
      <text x="{left_text_x:.1f}" y="{title_y:.1f}" font-family="Prompt, sans-serif" font-size="23" font-weight="800" fill="#FFFFFF">{lbl_esc}</text>
      {f'<text x="{left_text_x:.1f}" y="58" font-family="Prompt, sans-serif" font-size="17" font-weight="600" fill="#FDE68A">{sub_esc}</text>' if sublabel else ''}
    </g>
  </g>""")

    pins_svg_parts.extend(reversed(rendered_groups))
    pins_svg_parts.append("</g>")
    svg_pins = "\n".join(pins_svg_parts)

    def _pt_seg_dist(px0: float, py0: float, s1: tuple[float, float], s2: tuple[float, float]) -> float:
        vx, vy = s2[0] - s1[0], s2[1] - s1[1]
        wx, wy = px0 - s1[0], py0 - s1[1]
        l2 = vx * vx + vy * vy
        t = 0.0 if l2 == 0.0 else max(0.0, min(1.0, (wx * vx + wy * vy) / l2))
        return math.hypot(px0 - (s1[0] + t * vx), py0 - (s1[1] + t * vy))

    # 5. Project Routes + Directional Flow Chevrons + Optional Midpoint Distance Pill
    routes_svg_parts: list[str] = ['<g id="v12-layer-routes">']
    routes_meta: list[dict[str, Any]] = []
    total_route_km = 0.0

    for r in norm_routes:
        coords = r["coords"]
        if len(coords) < 2:
            continue
        rid = re.sub(r"[^a-zA-Z0-9_\-]", "_", r["id"])
        r_color = r["color"]
        r_icon = r.get("icon", "arrow")
        km = 0.0
        pts_svg: list[tuple[float, float]] = []
        for idx, (lat, lon) in enumerate(coords):
            if idx > 0:
                km += haversine_km(coords[idx - 1][0], coords[idx - 1][1], lat, lon)
            pts_svg.append(project(lat, lon))

        total_route_km += km
        bezier_d = catmull_rom_to_svg_bezier(pts_svg, tension=0.36)
        approx_len = _polyline_length(pts_svg) * 1.04
        start_pt = pts_svg[0]
        next_pt = pts_svg[1]
        init_angle = math.degrees(math.atan2(next_pt[1] - start_pt[1], next_pt[0] - start_pt[0]))

        # Compute directional chevrons along polyline (~34% and ~68%)
        chevrons_svg: list[str] = []
        cum_lens = [0.0]
        for k_i in range(1, len(pts_svg)):
            cum_lens.append(cum_lens[-1] + math.hypot(pts_svg[k_i][0] - pts_svg[k_i - 1][0], pts_svg[k_i][1] - pts_svg[k_i - 1][1]))
        tot_poly = max(1.0, cum_lens[-1])
        mid_pt: tuple[float, float] | None = None
        for frac in (0.34, 0.50, 0.68):
            target_d = tot_poly * frac
            for k_i in range(1, len(pts_svg)):
                if cum_lens[k_i] >= target_d:
                    seg_l = max(1e-5, cum_lens[k_i] - cum_lens[k_i - 1])
                    ratio = (target_d - cum_lens[k_i - 1]) / seg_l
                    qx = pts_svg[k_i - 1][0] + (pts_svg[k_i][0] - pts_svg[k_i - 1][0]) * ratio
                    qy = pts_svg[k_i - 1][1] + (pts_svg[k_i][1] - pts_svg[k_i - 1][1]) * ratio
                    ang = math.degrees(math.atan2(pts_svg[k_i][1] - pts_svg[k_i - 1][1], pts_svg[k_i][0] - pts_svg[k_i - 1][0]))
                    if frac == 0.50:
                        mid_pt = (qx, qy)
                    else:
                        chevrons_svg.append(
                            f'<g class="v12-route-chevron" transform="translate({qx:.1f}, {qy:.1f}) rotate({ang:.1f})">'
                            '<polygon points="-7,-8 9,0 -7,8 -2,0" fill="#FFFFFF" stroke="#081221" stroke-width="1.4"/>'
                            "</g>"
                        )
                    break

        mid_pill_svg = ""
        if mid_pt is not None and tot_poly > 150.0 and km >= 5.0:
            pw, ph = 96.0, 32.0
            mrect = (mid_pt[0] - pw * 0.5, mid_pt[1] - ph * 0.5, mid_pt[0] + pw * 0.5, mid_pt[1] + ph * 0.5)
            clear_of_rects = not any(_rect_intersection_area(_pad_rect(mrect, 20.0), occ) > 0 for occ in occupied_rects)
            clear_of_leaders = not any(_pt_seg_dist(mid_pt[0], mid_pt[1], s1, s2) < 42.0 for s1, s2 in leader_segments)
            if clear_of_rects and clear_of_leaders:
                occupied_rects.append(mrect)
                mid_pill_svg = (
                    f'<g class="v12-route-mid-pill" transform="translate({mid_pt[0]:.1f}, {mid_pt[1]:.1f})">'
                    f'<rect x="{-pw * 0.5:.1f}" y="{-ph * 0.5:.1f}" width="{pw:.1f}" height="{ph:.1f}" rx="15" fill="rgba(7, 13, 24, 0.94)" stroke="#FACC15" stroke-width="1.6"/>'
                    f'<text x="0" y="5.5" text-anchor="middle" font-family="Prompt, sans-serif" font-size="15.5" font-weight="800" fill="#FDE68A">{int(round(km)):,} กม.</text>'
                    "</g>"
                )

        if r_icon == "truck":
            mover_shape = (
                '<circle r="17" fill="rgba(7, 13, 24, 0.85)" stroke="#FACC15" stroke-width="2"/>'
                '<rect x="-10" y="-6" width="13" height="12" rx="2" fill="#FACC15" stroke="#0B1120" stroke-width="1.2"/>'
                '<polygon points="4,-8 15,0 4,8 6.5,0" fill="#FF3B30" stroke="#FFFFFF" stroke-width="1.1"/>'
            )
        else:
            mover_shape = (
                '<circle r="15" fill="rgba(255, 59, 48, 0.32)" stroke="#FACC15" stroke-width="2"/>'
                '<polygon points="-6,-8 12,0 -6,8 -1.5,0" fill="#FFFFFF" stroke="#FF3B30" stroke-width="1.4"/>'
            )

        routes_svg_parts.append(f"""  <g class="v12-route-group" data-route-id="{rid}" data-km="{km:.1f}">
    <path id="v12-route-back-{rid}" d="{bezier_d}" fill="none" stroke="rgba(7, 13, 24, 0.84)" stroke-width="11" stroke-linecap="round"/>
    <path id="v12-route-glow-{rid}" class="v12-route-glow" d="{bezier_d}" fill="none" stroke="{r_color}" stroke-width="14" stroke-linecap="round" opacity="0.34" filter="url(#v12-glow-gold)"/>
    <path id="v12-route-path-{rid}" class="v12-route-core" d="{bezier_d}" data-km="{km:.1f}" data-length="{approx_len:.1f}" fill="none" stroke="{r_color}" stroke-width="5.5" stroke-linecap="round"/>
    <path id="v12-route-dash-{rid}" class="v12-route-dash" d="{bezier_d}" fill="none" stroke="#FFFBEB" stroke-width="2.4" stroke-linecap="round" stroke-dasharray="10 10"/>
    {"".join(chevrons_svg)}
    {mid_pill_svg}
    <g class="v12-mover" data-route-id="{rid}" data-path-id="v12-route-path-{rid}"
       transform="translate({start_pt[0]:.1f}, {start_pt[1]:.1f}) rotate({init_angle:.1f})">
      {mover_shape}
    </g>
  </g>""")

        routes_meta.append({
            "id": rid,
            "label": r["label"],
            "color": r_color,
            "icon": r_icon,
            "distance_km": round(km, 1),
            "approx_svg_length_px": round(approx_len, 1),
            "svg_path_id": f"v12-route-path-{rid}",
            "svg_d": bezier_d,
            "waypoints_svg": [[round(x, 1), round(y, 1)] for x, y in pts_svg],
        })

    routes_svg_parts.append("</g>")
    svg_routes = "\n".join(routes_svg_parts)

    def _pt_in_rings(px_t: float, py_t: float, rings_list: list[list[tuple[float, float]]]) -> bool:
        for ring in rings_list:
            inside = False
            n_r = len(ring)
            j = n_r - 1
            for i_r in range(n_r):
                xi, yi = ring[i_r]
                xj, yj = ring[j]
                if ((yi > py_t) != (yj > py_t)) and (px_t < (xj - xi) * (py_t - yi) / ((yj - yi) or 1e-9) + xi):
                    inside = not inside
                j = i_r
            if inside:
                return True
        return False

    # 6. Smart Non-Overlapping Province Labels (placed AFTER pin cards & loupe!)
    highlight_labels_svg: list[str] = []
    for cand in highlight_label_candidates:
        lw = max(84.0, _thai_visual_len(cand["th"]) * 14.0 + 18.0)
        lh = 32.0
        vis_bx0, vis_by0, vis_bx1, vis_by1 = cand["bbox"]
        cand_rings = cand.get("rings", [])
        anchors = [
            (cand["cx"], cand["cy"]),
            ((vis_bx0 + vis_bx1) * 0.5, (vis_by0 + vis_by1) * 0.5),
            (vis_bx0 + (vis_bx1 - vis_bx0) * 0.72, vis_by0 + (vis_by1 - vis_by0) * 0.32),
            (vis_bx0 + (vis_bx1 - vis_bx0) * 0.72, vis_by0 + (vis_by1 - vis_by0) * 0.72),
        ]
        placed_pt: tuple[float, float] | None = None
        for ax, ay in anchors:
            for dy in (0.0, -48.0, 48.0, -96.0, 96.0, 145.0, -145.0, 200.0):
                for dx in (0.0, -70.0, 70.0, -135.0, 135.0):
                    tx, ty = ax + dx, ay + dy
                    if not (CARD_SAFE_X_MIN + lw * 0.5 <= tx <= CARD_SAFE_X_MAX - lw * 0.5):
                        continue
                    if not (CARD_SAFE_Y_MIN + 18.0 <= ty <= CARD_SAFE_Y_MAX - 18.0):
                        continue
                    if not (vis_bx0 <= tx <= vis_bx1 and vis_by0 <= ty <= vis_by1):
                        continue
                    if cand_rings and not _pt_in_rings(tx, ty, cand_rings):
                        continue
                    trect = (tx - lw * 0.5, ty - lh * 0.5, tx + lw * 0.5, ty + lh * 0.5)
                    if not any(_rect_intersection_area(_pad_rect(trect, 6.0), occ) > 0 for occ in occupied_rects):
                        placed_pt = (tx, ty)
                        occupied_rects.append(trect)
                        break
                if placed_pt is not None:
                    break
            if placed_pt is not None:
                break

        if placed_pt is not None:
            th_esc = html.escape(cand["th"])
            lbl_fill = "#FFFFFF" if cand["is_primary"] else "#FEF3C7"
            lbl_size = "21" if cand["is_primary"] else "18"
            highlight_labels_svg.append(
                f'<g class="v12-prov-label" transform="translate({placed_pt[0]:.1f}, {placed_pt[1]:.1f})">'
                f'<text text-anchor="middle" dy="6" font-family="Prompt, sans-serif" font-size="{lbl_size}" font-weight="800" '
                f'stroke="rgba(6, 10, 18, 0.94)" stroke-width="6.5" paint-order="stroke fill" fill="{lbl_fill}">{th_esc}</text>'
                "</g>"
            )

    # Subtle neighboring province context labels (max 2, prioritizing Bangkok!)
    neighbor_labels_svg: list[str] = []
    for ncand in sorted(neighbor_label_candidates, key=lambda x: x["score"], reverse=True):
        if len(neighbor_labels_svg) >= 2:
            break
        lw = max(72.0, _thai_visual_len(ncand["th"]) * 11.5 + 16.0)
        trect = (ncand["cx"] - lw * 0.5, ncand["cy"] - 14.0, ncand["cx"] + lw * 0.5, ncand["cy"] + 14.0)
        if not any(_rect_intersection_area(trect, occ) > 0 for occ in occupied_rects):
            occupied_rects.append(trect)
            neighbor_labels_svg.append(
                f'<g class="v12-neighbor-label" transform="translate({ncand["cx"]:.1f}, {ncand["cy"]:.1f})">'
                f'<text text-anchor="middle" dy="5" font-family="Prompt, sans-serif" font-size="16" font-weight="700" '
                f'stroke="rgba(6, 10, 18, 0.85)" stroke-width="4.5" paint-order="stroke fill" fill="rgba(226, 232, 240, 0.56)">{html.escape(ncand["th"])}</text>'
                "</g>"
            )

    # Assemble province polygons + spotlight scrim + labels
    spotlight_scrim = ""
    if highlight_norm and focus_dim_opacity > 0:
        spotlight_scrim = (
            f'  <rect x="-300" y="-300" width="1680" height="2520" '
            f'fill="rgba(4, 10, 20, {focus_dim_opacity:.2f})" mask="url(#v12-focus-mask)"/>'
        )

    svg_provinces = (
        '<g id="v12-layer-provinces">\n'
        '  <g class="v12-provinces-neighbors">\n    '
        + "\n    ".join(neighbor_paths_svg)
        + "\n  </g>\n"
        + spotlight_scrim
        + '\n  <g class="v12-provinces-highlighted">\n    '
        + "\n    ".join(highlight_paths_svg)
        + '\n  </g>\n  <g class="v12-provinces-labels">\n    '
        + "\n    ".join(highlight_labels_svg)
        + "\n    ".join(neighbor_labels_svg)
        + "\n  </g>\n</g>"
    )

    # 7. HUD Components: Mini-Locator + Legend/Scale Strip + Grid
    ref_latlon = (float(primary_pin_raw["lat"]), float(primary_pin_raw["lon"])) if primary_pin_raw else (c_lat, c_lon)
    svg_mini_locator = ""
    mini_locator_meta: dict[str, Any] = {"enabled": False, "region_th": "ประเทศไทย", "bangkok_distance_km": 0}
    if show_mini_locator:
        svg_mini_locator, mini_locator_meta = _build_mini_locator_svg(
            geojson=geojson,
            highlight_norm=highlight_norm,
            primary_norm=primary_norm,
            viewport_bounds=(lat_top, lon_left, lat_bot, lon_right),
            primary_latlon=ref_latlon,
            show_bangkok_ref=show_bangkok_ref,
        )
        mini_locator_meta["enabled"] = True

    scale_info = _compute_dynamic_scale_bar(c_lat, z_val, width)
    svg_grid = _build_grid_ticks_svg(c_lat, c_lon, z_val, width, height) if show_grid else ""

    eff_legend_items = legend_items
    if eff_legend_items is None:
        eff_legend_items = []
        if primary_norm or highlight_norm:
            eff_legend_items.append({"color": "#FF4D4D", "label": "พื้นที่หลัก", "kind": "box"})
        if highlight_norm - primary_norm:
            eff_legend_items.append({"color": "#FBBF24", "label": "พื้นที่เชื่อมโยง", "kind": "box"})
        if norm_routes:
            eff_legend_items.append({"color": norm_routes[0]["color"], "label": "เส้นทาง", "kind": "line"})
        if not eff_legend_items and pins:
            eff_legend_items.append({"color": "#FF3B30", "label": "จุดสำคัญ", "kind": "dot"})

    svg_legend_scale = ""
    max_hud_y = 1365.0
    if show_legend:
        svg_legend_scale = _build_legend_and_scale_svg(scale_info, eff_legend_items, x=44.0, y=1288.0)
        max_hud_y = 1344.0
    else:
        # Fallback clean standalone scale bar at y=1322
        svg_legend_scale = _build_legend_and_scale_svg(scale_info, [], x=44.0, y=1296.0)
        max_hud_y = 1352.0

    # 8. Camera Choreography + Complete SVGs & HTML Fragment
    camera_choreo = _compute_camera_choreography(focus_points, (target_svg_x, target_svg_y), camera_mode=camera_mode)

    svg_defs = f"""<defs>
  <filter id="v12-glow-red" x="-25%" y="-25%" width="150%" height="150%">
    <feGaussianBlur stdDeviation="4.5" result="blur"/>
    <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
  </filter>
  <filter id="v12-glow-gold" x="-25%" y="-25%" width="150%" height="150%">
    <feGaussianBlur stdDeviation="3.2" result="blur"/>
    <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
  </filter>
  <filter id="v12-card-shadow" x="-15%" y="-15%" width="130%" height="145%">
    <feDropShadow dx="0" dy="8" stdDeviation="8" flood-color="#020617" flood-opacity="0.72"/>
  </filter>
  <filter id="v12-hud-shadow" x="-15%" y="-15%" width="130%" height="140%">
    <feDropShadow dx="0" dy="8" stdDeviation="10" flood-color="#020617" flood-opacity="0.65"/>
  </filter>
  <mask id="v12-focus-mask">
    <rect x="-300" y="-300" width="1680" height="2520" fill="#FFFFFF"/>
    {"".join(focus_mask_cutouts)}
  </mask>
  <clipPath id="v12-loupe-clip">
    <circle cx="0" cy="0" r="121"/>
  </clipPath>
  <radialGradient id="v12-loupe-vignette" cx="50%" cy="50%" r="50%">
    <stop offset="72%" stop-color="rgba(0,0,0,0)"/>
    <stop offset="100%" stop-color="rgba(5,10,18,0.46)"/>
  </radialGradient>
</defs>"""

    svg_stage_overlay = (
        f'<svg class="v12-overlay-svg v12-stage-svg" xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 {LOGICAL_W} {LOGICAL_H}" width="{LOGICAL_W}" height="{LOGICAL_H}">\n'
        f"{svg_defs}\n{svg_provinces}\n{svg_routes}\n{svg_loupe_link}\n{svg_pins}\n{svg_loupe}\n</svg>"
    )

    svg_hud_overlay = (
        f'<svg class="v12-overlay-svg v12-hud-svg" xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 {LOGICAL_W} {LOGICAL_H}" width="{LOGICAL_W}" height="{LOGICAL_H}">\n'
        f"{svg_grid}\n{svg_mini_locator}\n{svg_legend_scale}\n</svg>"
    )

    full_svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {LOGICAL_W} {LOGICAL_H}" '
        f'width="{LOGICAL_W}" height="{LOGICAL_H}">\n'
        f"{svg_defs}\n{svg_grid}\n{svg_provinces}\n{svg_routes}\n{svg_loupe_link}\n{svg_pins}\n{svg_loupe}\n"
        f"{svg_mini_locator}\n{svg_legend_scale}\n</svg>"
    )
    overlay_svg_path = out_path / "map_overlay.svg"
    overlay_svg_path.write_text(full_svg, encoding="utf-8")

    # HUD Header, Distance Counter & Clean Source Attribution
    region_kicker = f"แผนที่ประเทศไทย • {mini_locator_meta['region_th']}" if show_mini_locator else "แผนที่ประเทศไทย"
    sub_badge_html = f'\n    <div class="v12-subtitle">{html.escape(subtitle_badge)}</div>' if subtitle_badge else ""
    title_html = ""
    if title_badge:
        title_html = f"""  <div class="v12-title-badge">
    <div class="v12-kicker">{html.escape(region_kicker)}</div>
    <div class="v12-title">{html.escape(title_badge)}</div>{sub_badge_html}
  </div>"""

    distance_html = ""
    if total_route_km > 0:
        distance_html = f"""  <div class="v12-distance-hud">
    <span class="v12-hud-kicker">ระยะทางเส้นทาง</span>
    <span class="v12-distance-val" data-target-km="{total_route_km:.1f}">{int(round(total_route_km)):,} กม.</span>
  </div>"""
        max_hud_y = max(max_hud_y, 1352.0)

    src_html = ""
    if source_credit:
        solo_cls = "" if total_route_km > 0 else " v12-src-strip--solo"
        src_html = f'  <div class="v12-src-strip{solo_cls}">ที่มา: {html.escape(source_credit)}</div>'
        max_hud_y = max(max_hud_y, 1384.0 if total_route_km > 0 else 1330.0)

    html_fragment = f"""<div class="v12-map-viewport" data-engine="hyperframes-v12.3-clarity">
  <div class="v12-map-stage">
    <img class="v12-basemap-img" src="base_map.jpg" alt="แผนที่ดาวเทียมประเทศไทย" />
    {svg_stage_overlay}
  </div>
  <div class="v12-hud-layer">
    {svg_hud_overlay}
{title_html}
{distance_html}
{src_html}
  </div>
</div>"""

    css_styles = _build_css_styles()
    gsap_js = _build_gsap_timeline_js(
        camera_choreo=camera_choreo,
        total_km=total_route_km,
        route_ids=[r["id"] for r in routes_meta],
        has_loupe=show_loupe,
    )

    layout_qa = _audit_map_pack(
        html_fragment=html_fragment,
        css_styles=css_styles,
        gsap_js=gsap_js,
        cards_layout=cards_layout,
        loupe_rect=loupe_rect,
        obstacles=obstacles,
        max_hud_y=max_hud_y,
    )

    # 9. Build Self-Contained Broadcast Preview `map_scene.html` with local Prompt fonts & GSAP
    fonts_dir = Path(local_fonts_dir) if local_fonts_dir else DEFAULT_FONTS_DIR
    font_face_blocks: list[str] = []
    for weight, fname in ((600, "Prompt-SemiBold.ttf"), (700, "Prompt-Bold.ttf"), (800, "Prompt-ExtraBold.ttf")):
        fpath = fonts_dir / fname
        if fpath.exists():
            rel_f = os.path.relpath(fpath, out_path).replace(os.sep, "/")
            ep_font = out_path.parent / "fonts" / fname
            if ep_font.exists():
                src_clause = f"url('../fonts/{fname}') format('truetype'), url('{rel_f}') format('truetype')"
            else:
                src_clause = f"url('{rel_f}') format('truetype')"
            font_face_blocks.append(
                f"@font-face {{ font-family: 'Prompt'; src: {src_clause}; font-weight: {weight}; font-style: normal; }}"
            )

    local_gsap_tag = '<script src="https://cdn.jsdelivr.net/npm/gsap@3.12.5/dist/gsap.min.js"></script>'
    for cand_gsap in (
        out_path.parent / "gsap.min.js",
        ENGINE_DIR / "assets" / "gsap.min.js",
        STUDIO_ROOT / "e_waste_final_pro_9x16" / "assets" / "gsap.min.js",
    ):
        if cand_gsap.exists():
            gsap_code = cand_gsap.read_text(encoding="utf-8", errors="ignore")
            local_gsap_tag = f"<script>\n{gsap_code}\n</script>"
            break

    standalone_html = f"""<!DOCTYPE html>
<html lang="th">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=1080, initial-scale=1.0" />
  <title>{html.escape(title_badge or 'แผนที่ HyperFrames Studio v12.3')}</title>
  {local_gsap_tag}
  <style>
    {chr(10).join(font_face_blocks)}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{ width: 1080px; height: 1920px; overflow: hidden; background: #081221; font-family: 'Prompt', sans-serif; }}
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
        "engine": "HyperFrames Studio v12.3 Clarity-First Cartography",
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
            "loupe_crop": str(loupe_jpg) if show_loupe else None,
            "map_overlay_svg": str(overlay_svg_path),
            "map_scene_html": str(scene_html_path),
            "map_pack_json": str(out_path / "map_pack.json"),
        },
        "basemap": basemap_meta,
        "loupe": loupe_meta,
        "mini_locator": mini_locator_meta,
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
        "layout_qa": layout_qa,
        "svg_provinces": svg_provinces,
        "svg_stage_overlay": svg_stage_overlay,
        "svg_hud_overlay": svg_hud_overlay,
        "html_fragment": html_fragment,
        "css_styles": css_styles,
        "gsap_timeline_js": gsap_js,
        # Direct aliases compatible with episode builders
        "html": html_fragment,
        "css": css_styles,
        "js": gsap_js,
    }

    pack_json_path = out_path / "map_pack.json"
    pack_json_path.write_text(json.dumps(map_pack, ensure_ascii=False, indent=2), encoding="utf-8")
    return map_pack


# ---------------------------------------------------------------------------
# Self-Test Demo: Prachin Buri -> Saraburi & Bang Pu Corridor (v12.3 Clarity)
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
        },
        {
            "id": "saraburi",
            "label": "สระบุรี (แก่งคอย)",
            "sublabel": "ปลายทางสายเหนือ · เตาเผา",
            "lat": 14.529,
            "lon": 100.910,
            "primary": False,
            "color": "#F59E0B",
        },
        {
            "id": "bangpu_samutprakan",
            "label": "นิคมฯ บางปู สมุทรปราการ",
            "sublabel": "ปลายทางสายตะวันตก · ชายฝั่ง",
            "lat": 13.538,
            "lon": 100.648,
            "primary": False,
            "color": "#38BDF8",
        },
    ]

    routes = [
        {
            "id": "prachin_to_saraburi",
            "label": "ปราจีนบุรี → สระบุรี",
            "color": "#F59E0B",
            "icon": "truck",
            "coords": [
                (13.951, 101.718),
                (14.055, 101.372),
                (14.206, 101.213),
                (14.415, 100.955),
                (14.529, 100.910),
            ],
        },
        {
            "id": "prachin_to_bangpu",
            "label": "ปราจีนบุรี → นิคมฯ บางปู",
            "color": "#38BDF8",
            "icon": "truck",
            "coords": [
                (13.951, 101.718),
                (13.918, 101.575),
                (13.748, 101.355),
                (13.690, 101.077),
                (13.595, 100.840),
                (13.538, 100.648),
            ],
        },
    ]

    pack = build_broadcast_map_pack(
        out_dir=demo_dir,
        pins=pins,
        highlight_provinces=["Prachin Buri", "Saraburi", "Samut Prakan", "Chachoengsao", "Chon Buri"],
        primary_provinces=["Prachin Buri"],
        routes=routes,
        loupe_target={
            "lat": 13.951,
            "lon": 101.718,
            "label": "อ.กบินทร์บุรี · ปราจีนบุรี",
            "sublabel": "จุดตั้งต้นเส้นทางขนส่ง",
        },
        title_badge="เส้นทางขนส่งภาคตะวันออก: ปราจีนบุรี → สระบุรี · บางปู",
        subtitle_badge="แกะรอยเส้นทางจากต้นทางสู่เตาเผาและชายฝั่ง 2 จังหวัด",
    )

    print("=== HyperFrames v12.3 Clarity-First Cartography Self-Test ===")
    print("layout_qa:", json.dumps(pack["layout_qa"], ensure_ascii=False))
    print("mini_locator:", json.dumps(pack["mini_locator"], ensure_ascii=False))
    print(f"Basemap : {pack['files']['base_map']} ({pack['basemap']['size_kb']} KB)")
    print(f"HTML    : {pack['files']['map_scene_html']}")


if __name__ == "__main__":
    _run_demo_self_test()
