#!/usr/bin/env python3
"""
HyperFrames Studio v9.0 — Real Geo & Satellite Thailand Map Renderer
Downloads and stitches real Web Mercator map tiles (CartoDB Dark Matter / Esri World Imagery / Voyager)
into crisp high-res PNG canvases with exact (lat, lon) -> (px, py) projection for Vox/Johnny Harris animated maps!
"""

import argparse
import io
import json
import math
import urllib.request
from pathlib import Path
from typing import Any

from PIL import Image, ImageEnhance

TILE_PROVIDERS = {
    "dark": "https://services.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}",
    "satellite": "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    "physical": "https://server.arcgisonline.com/ArcGIS/rest/services/World_Physical_Map/MapServer/tile/{z}/{y}/{x}",
    "osm": "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
}

# Useful preset Thailand coordinates for quick documentary maps
THAILAND_PRESETS: dict[str, tuple[float, float]] = {
    "bangkok": (13.7563, 100.5018),
    "map_ta_phut": (12.7160, 101.1480),
    "saraburi": (14.5289, 100.9101),
    "lampang": (18.2888, 99.4909),
    "chiang_mai": (18.7883, 98.9853),
    "chiang_rai": (19.9105, 99.8406),
    "khon_kaen": (16.4322, 102.8236),
    "udon_thani": (17.4156, 102.7872),
    "songkhla": (7.1897, 100.5954),
    "phuket": (7.8804, 98.3923),
    "laem_chabang": (13.0827, 100.8830),
    "sa_kaeo": (13.8240, 102.0646),
}


def latlon_to_world_px(lat: float, lon: float, zoom: int, tile_size: int = 256) -> tuple[float, float]:
    n = 2.0 ** zoom
    x = (lon + 180.0) / 360.0 * n * tile_size
    lat_rad = math.radians(lat)
    y = (1.0 - math.log(math.tan(lat_rad) + 1.0 / math.cos(lat_rad)) / math.pi) / 2.0 * n * tile_size
    return x, y


def render_geo_map(
    out_png: Path,
    center_lat: float = 13.75,
    center_lon: float = 100.80,
    zoom: int = 6,
    width: int = 1080,
    height: int = 1920,
    style: str = "dark",
    pins: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    Stitch real map tiles centered at (center_lat, center_lon) into a crisp PNG,
    and return exact pixel coordinates for every requested pin/waypoint!
    """
    if style not in TILE_PROVIDERS:
        raise ValueError(f"Unknown style '{style}'. Choose from: {list(TILE_PROVIDERS)}")

    tile_size = 256
    cx, cy = latlon_to_world_px(center_lat, center_lon, zoom, tile_size)
    left = cx - width / 2.0
    top = cy - height / 2.0

    tx_min = int(math.floor(left / tile_size))
    tx_max = int(math.floor((left + width) / tile_size))
    ty_min = int(math.floor(top / tile_size))
    ty_max = int(math.floor((top + height) / tile_size))

    canvas = Image.new("RGB", (width, height), (18, 19, 22))
    url_tpl = TILE_PROVIDERS[style]
    n_tiles = 2 ** zoom

    fetched = 0
    for tx in range(tx_min, tx_max + 1):
        for ty in range(ty_min, ty_max + 1):
            if ty < 0 or ty >= n_tiles:
                continue
            wx = tx % n_tiles
            url = url_tpl.format(z=zoom, x=wx, y=ty)
            req = urllib.request.Request(url, headers={"User-Agent": "HyperFramesStudio/9.0"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                tile = Image.open(io.BytesIO(resp.read())).convert("RGB")
            if tile.size != (tile_size, tile_size):
                tile = tile.resize((tile_size, tile_size), Image.Resampling.LANCZOS)
            px = int(round(tx * tile_size - left))
            py = int(round(ty * tile_size - top))
            canvas.paste(tile, (px, py))
            fetched += 1

    # Subtle editorial grade (contrast + gentle desaturation on satellite so Thai overlays pop cleanly)
    if style == "satellite":
        canvas = ImageEnhance.Color(canvas).enhance(0.72)
        canvas = ImageEnhance.Brightness(canvas).enhance(0.68)
        canvas = ImageEnhance.Contrast(canvas).enhance(1.15)
    elif style.startswith("dark"):
        canvas = ImageEnhance.Contrast(canvas).enhance(1.18)

    out_png.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(str(out_png), format="PNG", optimize=True)

    projected_pins = []
    for p in pins or []:
        if "preset" in p and p["preset"] in THAILAND_PRESETS:
            plat, plon = THAILAND_PRESETS[p["preset"]]
        else:
            plat, plon = float(p["lat"]), float(p["lon"])
        px, py = latlon_to_world_px(plat, plon, zoom, tile_size)
        projected_pins.append({
            "id": p.get("id", ""),
            "label": p.get("label", ""),
            "lat": plat,
            "lon": plon,
            "x": round(px - left, 1),
            "y": round(py - top, 1),
        })

    return {
        "image": str(out_png),
        "style": style,
        "zoom": zoom,
        "width": width,
        "height": height,
        "tiles_fetched": fetched,
        "pins": projected_pins,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Render real Thailand Geo/Satellite map canvas")
    parser.add_argument("--out", required=True)
    parser.add_argument("--lat", type=float, default=14.6)
    parser.add_argument("--lon", type=float, default=100.8)
    parser.add_argument("--zoom", type=int, default=6)
    parser.add_argument("--width", type=int, default=1080)
    parser.add_argument("--height", type=int, default=1920)
    parser.add_argument("--style", default="dark", choices=list(TILE_PROVIDERS.keys()))
    parser.add_argument("--pins-json", help="Optional JSON list of {id, label, lat, lon} or {id, label, preset}")
    args = parser.parse_args()

    pins = json.loads(Path(args.pins_json).read_text(encoding="utf-8")) if args.pins_json else []
    res = render_geo_map(
        Path(args.out),
        center_lat=args.lat,
        center_lon=args.lon,
        zoom=args.zoom,
        width=args.width,
        height=args.height,
        style=args.style,
        pins=pins,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
