#!/usr/bin/env python3
"""
HyperFrames Studio v11.0 — Module #4: MapLibre GL JS + OpenFreeMap 3D Drone Flyover Map Engine
Powered by:
  - maplibre/maplibre-gl-js (WebGL 3D pitched/bearing vector & satellite maps)
  - hyperknot/openfreemap (Free, zero-API-key OpenStreetMap vector styles + Esri satellite hybrid)
Generates a self-contained HyperFrames-compatible HTML scene OR pre-renders deterministic
Johnny Harris / Vox-style 3D flying camera map videos!
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def build_maplibre_3d_scene_html(
    out_html: Path,
    waypoints: list[dict[str, Any]],
    route_coords: list[list[float]] | None = None,
    duration_sec: float = 4.5,
    style_mode: str = "satellite_hybrid",
    title: str = "MapLibre 3D Drone Flyover",
) -> dict[str, Any]:
    """
    Create a deterministic 1080x1920 HyperFrames-ready 3D MapLibre GL JS scene driven by
    `window.__timelines["main"]` (GSAP seeks exact camera lng/lat/zoom/pitch/bearing per frame!).

    waypoints: list of {"lon": float, "lat": float, "zoom": float, "pitch": float, "bearing": float, "label": str}
    route_coords: list of [lon, lat] pairs for animated golden GeoJSON route line.
    """
    if not waypoints:
        raise ValueError("At least 1 waypoint is required")

    # Zero-API-key tile sources: Esri World Imagery (satellite) or OpenFreeMap vector dark/liberty
    if style_mode == "openfreemap_liberty":
        style_js = '"https://tiles.openfreemap.org/styles/liberty"'
    elif style_mode == "openfreemap_positron":
        style_js = '"https://tiles.openfreemap.org/styles/positron"'
    else:
        # Crisp Esri World Imagery satellite + subtle dark atmospheric tint (100% API-key free!)
        style_obj = {
            "version": 8,
            "sources": {
                "esri_sat": {
                    "type": "raster",
                    "tiles": ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"],
                    "tileSize": 256,
                }
            },
            "layers": [{"id": "sat", "type": "raster", "source": "esri_sat", "paint": {"raster-brightness-max": 0.78, "raster-contrast": 0.14}}],
        }
        style_js = json.dumps(style_obj)

    wp_js = json.dumps(waypoints, ensure_ascii=False)
    route_js = json.dumps(route_coords or [[w["lon"], w["lat"]] for w in waypoints], ensure_ascii=False)
    w0 = waypoints[0]

    html_doc = f"""<!DOCTYPE html>
<html lang="th">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=1080, height=1920, initial-scale=1.0" />
  <title>{title}</title>
  <link href="https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.css" rel="stylesheet" />
  <script src="https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.js"></script>
  <script src="https://cdn.jsdelivr.net/npm/gsap@3.12.5/dist/gsap.min.js"></script>
  <link href="https://fonts.googleapis.com/css2?family=Noto+Sans+Thai:wght@700;800;900&display=swap" rel="stylesheet" />
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body, #root, #map {{
      width: 1080px; height: 1920px; overflow: hidden;
      background: #0A0B0D; font-family: 'Noto Sans Thai', sans-serif;
    }}
    .ml-pin {{
      display: flex; flex-direction: column; align-items: center;
      pointer-events: none;
    }}
    .ml-pin-lbl {{
      background: rgba(12, 14, 18, 0.92); color: #FFFFFF;
      border: 2px solid #FACC15; border-radius: 8px;
      padding: 8px 18px; font-size: 26px; font-weight: 800;
      white-space: nowrap; margin-bottom: 8px;
      text-shadow: 0 2px 6px rgba(0,0,0,0.95);
    }}
    .ml-pin-dot {{
      width: 24px; height: 24px; border-radius: 50%;
      background: #EF4444; border: 3px solid #FFFFFF;
    }}
    .maplibregl-ctrl-attrib, .maplibregl-ctrl-logo {{ display: none !important; }}
  </style>
</head>
<body>
  <div id="root" data-composition-id="main" data-start="0" data-duration="{duration_sec:.2f}" data-width="1080" data-height="1920">
    <div id="map"></div>
  </div>
  <script>
    const WAYPOINTS = {wp_js};
    const ROUTE = {route_js};
    const TOTAL_DUR = {duration_sec:.3f};

    const map = new maplibregl.Map({{
      container: 'map',
      style: {style_js},
      center: [{w0["lon"]}, {w0["lat"]}],
      zoom: {w0.get("zoom", 8.5)},
      pitch: {w0.get("pitch", 52)},
      bearing: {w0.get("bearing", -14)},
      interactive: false,
      attributionControl: false,
      preserveDrawingBuffer: true
    }});

    map.on('load', () => {{
      map.addSource('route', {{
        type: 'geojson',
        data: {{ type: 'Feature', geometry: {{ type: 'LineString', coordinates: [ROUTE[0], ROUTE[0]] }} }}
      }});
      map.addLayer({{
        id: 'route-line',
        type: 'line',
        source: 'route',
        layout: {{ 'line-cap': 'round', 'line-join': 'round' }},
        paint: {{ 'line-color': '#FACC15', 'line-width': 9, 'line-opacity': 0.95 }}
      }});
      WAYPOINTS.forEach((wp) => {{
        const el = document.createElement('div');
        el.className = 'ml-pin';
        el.innerHTML = `<div class="ml-pin-lbl">${{wp.label || ''}}</div><div class="ml-pin-dot"></div>`;
        new maplibregl.Marker({{ element: el, anchor: 'bottom' }}).setLngLat([wp.lon, wp.lat]).addTo(map);
      }});
    }});

    // Deterministic GSAP camera rig: HyperFrames seeks exact frame time t -> MapLibre jumps smoothly!
    const cam = {{
      lon: WAYPOINTS[0].lon,
      lat: WAYPOINTS[0].lat,
      zoom: WAYPOINTS[0].zoom ?? 8.5,
      pitch: WAYPOINTS[0].pitch ?? 52,
      bearing: WAYPOINTS[0].bearing ?? -14,
      routeProg: 0,
    }};

    function applyCam() {{
      map.jumpTo({{ center: [cam.lon, cam.lat], zoom: cam.zoom, pitch: cam.pitch, bearing: cam.bearing }});
      const src = map.getSource('route');
      if (src && ROUTE.length >= 2) {{
        const segs = ROUTE.length - 1;
        const scaled = cam.routeProg * segs;
        const fullIdx = Math.floor(scaled);
        const frac = scaled - fullIdx;
        const pts = ROUTE.slice(0, Math.min(ROUTE.length, fullIdx + 1));
        if (fullIdx < segs) {{
          const a = ROUTE[fullIdx], b = ROUTE[fullIdx + 1];
          pts.push([a[0] + (b[0] - a[0]) * frac, a[1] + (b[1] - a[1]) * frac]);
        }}
        if (pts.length < 2) pts.push(pts[0]);
        src.setData({{ type: 'Feature', geometry: {{ type: 'LineString', coordinates: pts }} }});
      }}
    }}

    const tl = gsap.timeline({{ paused: true, onUpdate: applyCam }});
    tl.to({{}}, {{ duration: TOTAL_DUR }}, 0);
    if (WAYPOINTS.length > 1) {{
      const step = TOTAL_DUR / (WAYPOINTS.length - 1);
      for (let i = 1; i < WAYPOINTS.length; i++) {{
        const w = WAYPOINTS[i];
        tl.to(cam, {{
          lon: w.lon, lat: w.lat,
          zoom: w.zoom ?? 9.5, pitch: w.pitch ?? 58, bearing: w.bearing ?? 12,
          duration: step, ease: 'power1.inOut'
        }}, (i - 1) * step);
      }}
    }} else {{
      tl.to(cam, {{
        zoom: (WAYPOINTS[0].zoom ?? 8.5) + 0.9,
        bearing: (WAYPOINTS[0].bearing ?? -14) + 22,
        duration: TOTAL_DUR, ease: 'none'
      }}, 0);
    }}
    tl.to(cam, {{ routeProg: 1, duration: TOTAL_DUR * 0.82, ease: 'power2.inOut' }}, TOTAL_DUR * 0.08);

    window.__timelines = window.__timelines || {{}};
    window.__timelines["main"] = tl;
  </script>
</body>
</html>
"""
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(html_doc, encoding="utf-8")
    return {"html": str(out_html), "waypoints": len(waypoints), "style": style_mode, "duration": duration_sec}
