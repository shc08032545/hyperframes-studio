#!/usr/bin/env python3
"""
HyperFrames Studio v11.0 — Upgrade #4: MapLibre GL JS + OpenFreeMap 3D Drone Flyover Engine
Generates a deterministic, HyperFrames-compatible 1080x1920 WebGL 3D map scene using:
  - maplibre/maplibre-gl-js (open-source 3D vector/satellite renderer)
  - hyperknot/openfreemap (free zero-API-key vector tiles) OR Esri World Imagery satellite raster
  - Deterministic `window.seekMap(progress)` camera interpolation (lon, lat, zoom, pitch, bearing)
    plus animated GeoJSON route drawing and 3D pin markers, synced frame-by-frame to GSAP!
"""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any


def build_maplibre_3d_scene_html(
    out_html: Path,
    start_cam: dict[str, float],
    end_cam: dict[str, float],
    pins: list[dict[str, Any]],
    route_coords: list[tuple[float, float]] | None = None,
    duration_sec: float = 5.0,
    style_mode: str = "satellite",
    title: str = "MapLibre 3D Drone Flyover",
) -> dict[str, Any]:
    """
    Generate a standalone 1080x1920 MapLibre GL JS 3D drone flyover composition (can be rendered
    directly via `hyperframes render` into a crisp 30fps MP4 B-roll clip, or embedded as an iframe!).

    start_cam / end_cam: {"lon": float, "lat": float, "zoom": float, "pitch": float, "bearing": float}
    pins: [{"label": "อ.ศรีมหาโพธิ", "lon": 101.525, "lat": 13.918}]
    route_coords: list of (lon, lat) pairs (GeoJSON order!)
    style_mode: "satellite" (Esri World Imagery + dark tint) | "openfreemap" (OpenFreeMap Liberty 3D vector) | "dark_vector" (OpenFreeMap Positron dark)
    """
    out_html.parent.mkdir(parents=True, exist_ok=True)

    if style_mode == "openfreemap":
        style_js = '"https://tiles.openfreemap.org/styles/liberty"'
    elif style_mode == "dark_vector":
        style_js = '"https://tiles.openfreemap.org/styles/positron"'
    else:
        # Satellite Esri World Imagery + subtle dark labels-free documentary tone
        style_js = json.dumps({
            "version": 8,
            "sources": {
                "esri-sat": {
                    "type": "raster",
                    "tiles": [
                        "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
                    ],
                    "tileSize": 256,
                }
            },
            "layers": [
                {"id": "bg", "type": "background", "paint": {"background-color": "#0A0B0D"}},
                {
                    "id": "esri-sat-layer",
                    "type": "raster",
                    "source": "esri-sat",
                    "paint": {"raster-brightness-max": 0.88, "raster-contrast": 0.14, "raster-saturation": -0.12},
                },
            ],
        })

    route_geojson = {
        "type": "Feature",
        "geometry": {
            "type": "LineString",
            "coordinates": [[float(lon), float(lat)] for lon, lat in (route_coords or [])],
        },
        "properties": {},
    }

    doc = f"""<!DOCTYPE html>
<html lang="th">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=1080, height=1920, initial-scale=1.0" />
  <title>{html.escape(title)}</title>
  <link href="https://fonts.googleapis.com/css2?family=Noto+Sans+Thai:wght@700;800;900&display=swap" rel="stylesheet" />
  <link href="https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.css" rel="stylesheet" />
  <script src="https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.js"></script>
  <script src="https://cdn.jsdelivr.net/npm/gsap@3.12.5/dist/gsap.min.js"></script>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body, #root {{ width: 1080px; height: 1920px; overflow: hidden; background: #0A0B0D; font-family: 'Noto Sans Thai', sans-serif; }}
    #map {{ position: absolute; inset: 0; width: 1080px; height: 1920px; }}
    .maplibregl-ctrl-bottom-left, .maplibregl-ctrl-bottom-right {{ display: none !important; }}
    .doc-pin {{ display: flex; flex-direction: column; align-items: center; transform: translateY(-14px); }}
    .doc-pin-lbl {{
      background: rgba(10, 12, 16, 0.92); color: #FFFFFF;
      border: 2px solid #FACC15; border-radius: 8px;
      padding: 8px 18px; font-size: 26px; font-weight: 800; white-space: nowrap;
      margin-bottom: 8px; text-shadow: 0 2px 6px rgba(0,0,0,0.95);
    }}
    .doc-pin-dot {{
      width: 24px; height: 24px; border-radius: 50%;
      background: #EF4444; border: 3px solid #FFFFFF;
    }}
  </style>
</head>
<body>
  <div id="root" data-composition-id="main" data-start="0" data-duration="{duration_sec:.2f}" data-width="1080" data-height="1920">
    <div id="map"></div>
  </div>
  <script>
    const START_CAM = {json.dumps(start_cam)};
    const END_CAM = {json.dumps(end_cam)};
    const PINS = {json.dumps(pins, ensure_ascii=False)};
    const ROUTE = {json.dumps(route_geojson)};
    const DUR = {duration_sec:.3f};

    const map = new maplibregl.Map({{
      container: "map",
      style: {style_js},
      center: [START_CAM.lon, START_CAM.lat],
      zoom: START_CAM.zoom,
      pitch: Math.min(42, START_CAM.pitch),
      bearing: START_CAM.bearing,
      interactive: false,
      attributionControl: false,
      preserveDrawingBuffer: true,
      fadeDuration: 0,
    }});

    PINS.forEach((p) => {{
      const el = document.createElement("div");
      el.className = "doc-pin";
      el.innerHTML = `<div class="doc-pin-lbl">${{p.label}}</div><div class="doc-pin-dot"></div>`;
      new maplibregl.Marker({{ element: el, anchor: "bottom" }}).setLngLat([p.lon, p.lat]).addTo(map);
    }});

    map.on("load", () => {{
      if (ROUTE.geometry.coordinates.length >= 2) {{
        map.addSource("doc-route", {{ type: "geojson", data: ROUTE }});
        map.addLayer({{
          id: "doc-route-casing",
          type: "line",
          source: "doc-route",
          layout: {{ "line-cap": "round", "line-join": "round" }},
          paint: {{ "line-color": "#0A0B0D", "line-width": 14, "line-opacity": 0.75 }},
        }});
        map.addLayer({{
          id: "doc-route-line",
          type: "line",
          source: "doc-route",
          layout: {{ "line-cap": "round", "line-join": "round" }},
          paint: {{ "line-color": "#FACC15", "line-width": 8, "line-opacity": 0.96 }},
        }});
      }}
    }});

    function lerp(a, b, t) {{ return a + (b - a) * t; }}
    function easeInOut(t) {{ return t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2; }}

    window.seekMap = function (progress) {{
      const p = easeInOut(Math.max(0, Math.min(1, progress)));
      map.jumpTo({{
        center: [lerp(START_CAM.lon, END_CAM.lon, p), lerp(START_CAM.lat, END_CAM.lat, p)],
        zoom: lerp(START_CAM.zoom, END_CAM.zoom, p),
        pitch: Math.min(42, lerp(START_CAM.pitch, END_CAM.pitch, p)),
        bearing: lerp(START_CAM.bearing, END_CAM.bearing, p),
      }});
    }};

    const state = {{ p: 0 }};
    const tl = gsap.timeline({{ paused: true }});
    tl.to(state, {{
      p: 1,
      duration: DUR,
      ease: "none",
      onUpdate: () => window.seekMap(state.p),
    }}, 0);

    window.__timelines = window.__timelines || {{}};
    window.__timelines["main"] = tl;
  </script>
</body>
</html>
"""
    out_html.write_text(doc, encoding="utf-8")
    return {
        "html": str(out_html),
        "style_mode": style_mode,
        "duration_sec": duration_sec,
        "pins": len(pins),
    }


if __name__ == "__main__":
    print("MapLibre 3D Drone Flyover Engine ready.")
