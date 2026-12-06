#!/usr/bin/env python3
"""
HyperFrames Studio v10.2 — System #1: Full-Bleed 9:16 Pro Cinema Documentary Engine
100% edge-to-edge full-screen (1080x1920) visuals — ZERO half-screen cards, ZERO black margins, ZERO top bars:
  - Every photo, 2.5D parallax scene, 3D tilted antique map, Then-vs-Now split, and finale fills 100% of 1080x1920
  - Smooth cinematic Ken Burns motion + seamless full-screen cross-dissolves synced to speech beats
  - Prosody-driven Micro Camera Punch-Zooms on vocal emphasis peaks
  - 5-7 Thai word Karaoke Subtitle locked DEAD-CENTER of the screen (left: 50%, top: 50%)
    with inline-block nowrap word tokens (zero mid-word breaks), soft readability scrim, zero chunky boxes
  - Minimal diegetic era pill (top: 150px, safely below TikTok top UI) + refined lower editorial caption (bottom: 400px, above TikTok bottom UI)
  - 100% Zero Neon, Zero Glow, Zero backdrop-filter, Zero CSS transitions, hyperframes lint: 0 error(s)
"""

from __future__ import annotations

import html as _html
import json
from pathlib import Path
from typing import Any

ENGINE_DIR = Path(__file__).resolve().parent
V10_CONFIG = json.loads((ENGINE_DIR / "v10_config.json").read_text(encoding="utf-8"))


def _esc(text: Any) -> str:
    return _html.escape(str(text or ""), quote=True)


def _render_lower_caption(kicker: str, headline: str, caption: str, source: str) -> str:
    if not (kicker or headline or caption or source):
        return ""
    return (
        f'  <div class="scene-lower-meta">'
        f'    <div class="meta-hairline"></div>'
        f'    {f"<div class=meta-kicker>{kicker}</div>" if kicker else ""}'
        f'    {f"<div class=meta-headline>{headline}</div>" if headline else ""}'
        f'    {f"<div class=meta-caption>{caption}</div>" if caption else ""}'
        f'    {f"<div class=meta-source>{source}</div>" if source else ""}'
        f'  </div>'
    )


def _render_scene_html(node: dict[str, Any], idx: int, palette: dict[str, Any]) -> str:
    nid = _esc(node["id"])
    kind = node.get("kind", "evidence_photo")
    kicker = _esc(node.get("kicker", ""))
    headline = _esc(node.get("headline", ""))
    caption = _esc(node.get("caption", ""))
    source = _esc(node.get("source", ""))
    badge = _esc(node.get("era_badge", ""))
    obj_pos = _esc(node.get("object_position", "center center"))

    badge_html = f'<div class="era-pill">{badge}</div>' if badge else ""
    lower_html = _render_lower_caption(kicker, headline, caption, source)

    if kind == "evidence_photo":
        img = _esc(node["image"])
        return (
            f'<div class="cinema-scene scene-photo" id="node-{nid}" data-idx="{idx}">'
            f'  <div class="kb-wrap">'
            f'    <img class="full-img" src="{img}" style="object-position:{obj_pos};" alt="" />'
            f'  </div>'
            f'  <div class="scene-scrim"></div>'
            f'  {badge_html}'
            f'  {lower_html}'
            f'</div>'
        )

    if kind == "parallax_portrait":
        bg_img = _esc(node["bg_image"])
        fg_img = _esc(node.get("fg_image", ""))
        fg_tag = f'<img class="parallax-fg" src="{fg_img}" alt="" />' if fg_img else ""
        return (
            f'<div class="cinema-scene scene-parallax" id="node-{nid}" data-idx="{idx}">'
            f'  <div class="parallax-stage">'
            f'    <img class="parallax-bg" src="{bg_img}" alt="" />'
            f'    {fg_tag}'
            f'  </div>'
            f'  <div class="scene-scrim"></div>'
            f'  {badge_html}'
            f'  {lower_html}'
            f'</div>'
        )

    if kind == "map_3d":
        img = _esc(node["map_image"])
        pins_html = ""
        for pin in node.get("pins", []):
            px = float(pin["x_pct"])
            py = float(pin["y_pct"])
            dx = float(pin.get("dx", 0))
            dy = float(pin.get("dy", 0))
            lbl = _esc(pin["label"])
            pins_html += (
                f'<div class="map-pin" style="left:{px:.2f}%;top:{py:.2f}%;">'
                f'  <div class="map-pin-dot"></div>'
                f'  <div class="map-pin-label" style="transform:translate({dx:.0f}px,{dy:.0f}px);">{lbl}</div>'
                f'</div>'
            )
        route_svg = ""
        if node.get("route_path"):
            route_svg = (
                f'<svg class="map-route-svg" viewBox="0 0 1000 1000" preserveAspectRatio="none">'
                f'  <path class="map-route-path" d="{_esc(node["route_path"])}" />'
                f'</svg>'
            )
        return (
            f'<div class="cinema-scene scene-map3d" id="node-{nid}" data-idx="{idx}">'
            f'  <div class="kb-wrap map-kb">'
            f'    <img class="full-img" src="{img}" alt="" />'
            f'    {route_svg}'
            f'    {pins_html}'
            f'  </div>'
            f'  <div class="scene-scrim map-scrim"></div>'
            f'  {badge_html}'
            f'  {_render_lower_caption(kicker or "เส้นทางประวัติศาสตร์", headline, caption, source)}'
            f'</div>'
        )

    if kind == "then_now_split":
        past_img = _esc(node["past_image"])
        now_img = _esc(node["now_image"])
        past_lbl = _esc(node.get("past_label", "อดีต"))
        now_lbl = _esc(node.get("now_label", "ปัจจุบัน"))
        return (
            f'<div class="cinema-scene scene-split" id="node-{nid}" data-idx="{idx}">'
            f'  <div class="split-frame">'
            f'    <img class="split-now" src="{now_img}" alt="" />'
            f'    <div class="split-past-clip"><img class="split-past" src="{past_img}" alt="" /></div>'
            f'    <div class="split-divider"></div>'
            f'  </div>'
            f'  <div class="scene-scrim"></div>'
            f'  <div class="split-tag split-tag-left">{past_lbl}</div>'
            f'  <div class="split-tag split-tag-right">{now_lbl}</div>'
            f'  {_render_lower_caption("เปรียบเทียบอดีต ↔ ปัจจุบัน", headline, caption, source)}'
            f'</div>'
        )

    # beat_stat / open_question with full-bleed atmospheric backdrop image!
    bg_img = _esc(node.get("bg_image", node.get("image", "")))
    big_num = _esc(node.get("big_stat", ""))
    bg_html = (
        f'<div class="kb-wrap"><img class="full-img finale-bg" src="{bg_img}" alt="" /></div>'
        if bg_img
        else ""
    )
    raw_headline = str(node.get("headline", "")).strip()
    finale_headline_html = (
        f'<div class="finale-headline">'
        + "".join(f'<span class="kw-word">{_esc(w)}</span>' for w in raw_headline.split())
        + "</div>"
        if raw_headline
        else ""
    )
    return (
        f'<div class="cinema-scene scene-finale" id="node-{nid}" data-idx="{idx}">'
        f'  {bg_html}'
        f'  <div class="scene-scrim finale-scrim"></div>'
        f'  <div class="finale-top">'
        f'    {f"<div class=meta-kicker>{kicker}</div>" if kicker else ""}'
        f'    {f"<div class=big-stat>{big_num}</div>" if big_num else ""}'
        f'    {finale_headline_html}'
        f'  </div>'
        f'  {_render_lower_caption("", "", caption, source)}'
        f'</div>'
    )


def build_continuous_canvas_html(spec: dict[str, Any], out_html: Path) -> dict[str, Any]:
    """
    Generate a 100% Full-Bleed 9:16 Pro Cinema HyperFrames composition (`index.html`).
    - Edge-to-edge 1080x1920 full-screen visuals (ZERO half-screen boxes, ZERO top bar!)
    - Dead-center 5-7 word Thai Karaoke subtitle (left: 50%, top: 50%)
    - Zero CSS transitions, zero backdrop-filter, zero neon/glow, hyperframes lint: 0 error(s)
    """
    mode = spec.get("mode", "historical")
    pal = V10_CONFIG["modes"].get(mode, V10_CONFIG["modes"]["investigative"])
    duration = float(spec["duration"])
    audio_src = spec.get("audio_src", "")
    nodes: list[dict[str, Any]] = spec["nodes"]
    camera_beats: list[dict[str, Any]] = spec["camera_beats"]
    karaoke: list[dict[str, Any]] = spec.get("karaoke", [])
    punches: list[dict[str, Any]] = spec.get("camera_punches", [])

    scenes_html = "\n".join(_render_scene_html(n, idx, pal) for idx, n in enumerate(nodes))
    audio_tag = (
        f'<audio id="master-audio" src="{_esc(audio_src)}" data-start="0" data-duration="{duration:.2f}" preload="auto"></audio>'
        if audio_src
        else ""
    )

    html_doc = f"""<!DOCTYPE html>
<html lang="th">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=1080, height=1920, initial-scale=1.0" />
  <title>{_esc(spec.get("title", "HyperFrames v10.2 Full-Bleed Pro Cinema"))}</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Noto+Sans+Thai:wght@500;600;700;800;900&family=Noto+Serif+Thai:wght@600;700;900&display=swap" rel="stylesheet" />
  <script src="https://cdn.jsdelivr.net/npm/gsap@3.12.5/dist/gsap.min.js"></script>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      width: 1080px;
      height: 1920px;
      overflow: hidden;
      background: #0D0C0B;
      color: #FAF6EE;
      font-family: {pal["display_font"]};
      font-variant-numeric: tabular-nums;
      -webkit-font-smoothing: antialiased;
    }}
    #root {{
      position: relative;
      width: 1080px;
      height: 1920px;
      overflow: hidden;
      background: #0D0C0B;
    }}
    #cinema-rig {{
      position: absolute;
      inset: 0;
      width: 1080px;
      height: 1920px;
      overflow: hidden;
      transform-origin: 540px 960px;
      will-change: transform;
      z-index: 5;
    }}
    .cinema-scene {{
      position: absolute;
      inset: 0;
      width: 1080px;
      height: 1920px;
      overflow: hidden;
      opacity: 0;
      z-index: 1;
      will-change: opacity, transform;
    }}
    .kb-wrap, .parallax-stage, .split-frame {{
      position: absolute;
      inset: 0;
      width: 1080px;
      height: 1920px;
      overflow: hidden;
      transform-origin: 540px 960px;
      will-change: transform;
    }}
    .full-img {{
      width: 100%;
      height: 100%;
      object-fit: cover;
      display: block;
    }}
    .parallax-bg {{
      position: absolute;
      inset: -4%;
      width: 108%;
      height: 108%;
      object-fit: cover;
    }}
    .parallax-fg {{
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
      object-fit: cover;
      z-index: 3;
    }}
    .split-now, .split-past {{
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
      object-fit: cover;
    }}
    .split-past-clip {{
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
      overflow: hidden;
      z-index: 2;
    }}
    .split-divider {{
      position: absolute;
      top: 0;
      bottom: 0;
      left: 0;
      width: 5px;
      background: {pal["secondary_accent"]};
      z-index: 4;
    }}
    .finale-bg {{
      opacity: 0.44;
    }}

    /* Cinematic soft scrims: keep 100% full-bleed imagery alive while making typography razor-readable */
    .scene-scrim {{
      position: absolute;
      inset: 0;
      pointer-events: none;
      z-index: 6;
      background:
        linear-gradient(to bottom, rgba(10, 9, 8, 0.48) 0%, rgba(10, 9, 8, 0.05) 18%, rgba(10, 9, 8, 0.08) 38%, rgba(10, 9, 8, 0.56) 50%, rgba(10, 9, 8, 0.16) 63%, rgba(10, 9, 8, 0.78) 82%, rgba(10, 9, 8, 0.90) 100%);
    }}
    .map-scrim {{
      background:
        linear-gradient(to bottom, rgba(12, 10, 8, 0.42) 0%, rgba(12, 10, 8, 0.04) 20%, rgba(12, 10, 8, 0.06) 39%, rgba(12, 10, 8, 0.54) 50%, rgba(12, 10, 8, 0.12) 63%, rgba(12, 10, 8, 0.76) 84%, rgba(12, 10, 8, 0.88) 100%);
    }}
    .finale-scrim {{
      background:
        linear-gradient(to bottom, rgba(10, 9, 8, 0.72) 0%, rgba(10, 9, 8, 0.54) 50%, rgba(10, 9, 8, 0.88) 100%);
    }}

    /* Map 3D Route & Editorial Pins */
    .map-route-svg {{
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
      z-index: 4;
      pointer-events: none;
    }}
    .map-route-path {{
      fill: none;
      stroke: #F5C76B;
      stroke-width: 10;
      stroke-linecap: round;
      stroke-dasharray: 2400;
      stroke-dashoffset: 2400;
    }}
    .map-pin {{
      position: absolute;
      transform: translate(-50%, -50%);
      z-index: 5;
    }}
    .map-pin-dot {{
      width: 22px;
      height: 22px;
      border-radius: 50%;
      background: {pal["accent"]};
      border: 3px solid #FFFDF8;
      margin: 0 auto 8px;
    }}
    .map-pin-label {{
      background: rgba(14, 12, 10, 0.88);
      color: #FAF6EE;
      border: 1.5px solid rgba(245, 199, 107, 0.85);
      border-radius: 8px;
      padding: 7px 16px;
      font-size: 26px;
      font-weight: 800;
      white-space: nowrap;
      text-shadow: 0 2px 6px rgba(0, 0, 0, 0.9);
    }}

    /* Diegetic Floating Era Pill (safely below TikTok top UI, NO cluttered top bar!) */
    .era-pill {{
      position: absolute;
      top: 156px;
      left: 48px;
      padding: 9px 22px;
      border-radius: 999px;
      background: rgba(14, 12, 10, 0.76);
      border: 1px solid rgba(217, 179, 108, 0.72);
      color: #F6E6C6;
      font-size: 25px;
      font-weight: 800;
      letter-spacing: 0.4px;
      z-index: 10;
    }}
    .split-tag {{
      position: absolute;
      top: 156px;
      padding: 9px 22px;
      border-radius: 999px;
      background: rgba(14, 12, 10, 0.80);
      border: 1px solid rgba(217, 179, 108, 0.78);
      color: #FAF6EE;
      font-size: 25px;
      font-weight: 800;
      z-index: 10;
    }}
    .split-tag-left {{ left: 44px; }}
    .split-tag-right {{ right: 44px; }}

    /* Refined Lower-Mid Editorial Caption (cleanly above TikTok bottom UI) */
    .scene-lower-meta {{
      position: absolute;
      left: 72px;
      right: 72px;
      bottom: 400px;
      text-align: center;
      z-index: 10;
      pointer-events: none;
    }}
    .meta-hairline {{
      width: 56px;
      height: 2.5px;
      background: #E8BC67;
      margin: 0 auto 14px;
    }}
    .meta-kicker {{
      font-size: 23px;
      font-weight: 800;
      color: #E8BC67;
      letter-spacing: 0.6px;
      margin-bottom: 6px;
      text-shadow: 0 2px 10px rgba(0, 0, 0, 0.95);
    }}
    .meta-headline {{
      font-family: {pal["display_font"]};
      font-size: 36px;
      font-weight: 800;
      line-height: 1.32;
      color: #FAF6EE;
      text-wrap: balance;
      text-shadow: 0 3px 16px rgba(0, 0, 0, 0.96);
    }}
    .meta-caption {{
      margin-top: 8px;
      font-size: 24px;
      font-weight: 600;
      line-height: 1.44;
      color: rgba(250, 246, 238, 0.84);
      text-wrap: balance;
      text-shadow: 0 2px 12px rgba(0, 0, 0, 0.95);
    }}
    .meta-source {{
      margin-top: 10px;
      font-size: 19px;
      font-weight: 500;
      color: rgba(250, 246, 238, 0.56);
      text-shadow: 0 2px 8px rgba(0, 0, 0, 0.95);
    }}

    /* Finale Top Focal Block */
    .finale-top {{
      position: absolute;
      left: 72px;
      right: 72px;
      top: 260px;
      text-align: center;
      z-index: 10;
    }}
    .big-stat {{
      font-size: 118px;
      font-weight: 900;
      line-height: 1.06;
      color: #FAF6EE;
      letter-spacing: 10px;
      margin: 12px 0 20px;
      text-shadow: 0 4px 20px rgba(0, 0, 0, 0.9);
    }}
    .finale-headline {{
      font-family: {pal["display_font"]};
      font-size: 42px;
      font-weight: 800;
      line-height: 1.36;
      color: #F6C869;
      text-wrap: balance;
      text-shadow: 0 3px 18px rgba(0, 0, 0, 0.96);
    }}

    /* Dead-Center 5-6 Word Pro Cinema Subtitle (EXACT 50%, 50% center over full-screen footage!) */
    #karaoke-wrap {{
      position: absolute;
      left: 50%;
      top: 50%;
      transform: translate(-50%, -50%);
      width: 920px;
      z-index: 45;
      text-align: center;
      pointer-events: none;
    }}
    #karaoke-text {{
      display: inline-block;
      max-width: 900px;
      padding: 8px 16px;
      font-family: 'Noto Sans Thai', sans-serif;
      font-size: 56px;
      font-weight: 900;
      line-height: 1.50;
      letter-spacing: 0.2px;
      color: #FFFDF8;
      text-wrap: balance;
      text-shadow:
        0 4px 24px rgba(0, 0, 0, 0.98),
        0 2px 8px rgba(0, 0, 0, 1.0),
        0 0 2px rgba(0, 0, 0, 1.0);
    }}
    .kw-word {{
      display: inline-block;
      white-space: nowrap;
      margin: 0 5px;
    }}
    .kw-active {{
      color: #F6C869;
    }}
    .kw-accent {{
      color: #FFFDF8;
      background: rgba(176, 42, 36, 0.92);
      padding: 0 13px;
      border-radius: 7px;
    }}
    #vignette {{
      position: absolute;
      inset: 0;
      pointer-events: none;
      z-index: 30;
      box-shadow: inset 0 0 180px rgba(0, 0, 0, 0.52);
    }}
  </style>
</head>
<body>
  <div id="root" data-composition-id="main" data-start="0" data-duration="{duration:.2f}" data-width="1080" data-height="1920">
    {audio_tag}
    <div id="cinema-rig">
      {scenes_html}
    </div>
    <div id="vignette"></div>
    <div id="karaoke-wrap"><div id="karaoke-text"></div></div>
  </div>

  <script>
    const DURATION = {duration:.3f};
    const BEATS = {json.dumps(camera_beats, ensure_ascii=False)};
    const PUNCHES = {json.dumps(punches, ensure_ascii=False)};
    const KARAOKE = {json.dumps(karaoke, ensure_ascii=False)};

    const rigEl = document.getElementById("cinema-rig");
    const karaokeEl = document.getElementById("karaoke-text");
    const cam = {{ punch: 1.0 }};

    function applyRig() {{
      rigEl.style.transform = `scale(${{cam.punch.toFixed(4)}})`;
    }}

    function updateOverlays(t) {{
      let activeLine = null;
      for (let i = 0; i < KARAOKE.length; i++) {{
        if (t >= KARAOKE[i].start && t <= KARAOKE[i].end + 0.06) {{
          activeLine = KARAOKE[i];
          break;
        }}
      }}
      if (!activeLine) {{
        karaokeEl.style.display = "none";
      }} else {{
        karaokeEl.style.display = "inline-block";
        if (activeLine.words && activeLine.words.length) {{
          karaokeEl.innerHTML = activeLine.words.map((w) => {{
            const spoken = t >= w.start && t <= w.end + 0.06;
            if (spoken && w.tier === "accent") return `<span class="kw-word kw-accent">${{w.word}}</span>`;
            if (spoken) return `<span class="kw-word kw-active">${{w.word}}</span>`;
            return `<span class="kw-word">${{w.word}}</span>`;
          }}).join("");
        }} else {{
          const words = activeLine.text.split(" ");
          const frac = Math.max(0, Math.min(0.999, (t - activeLine.start) / Math.max(0.1, activeLine.end - activeLine.start)));
          const hi = Math.floor(frac * words.length);
          karaokeEl.innerHTML = words.map((w, idx) => idx === hi ? `<span class="kw-word kw-active">${{w}}</span>` : `<span class="kw-word">${{w}}</span>`).join("");
        }}
      }}
    }}

    const tl = gsap.timeline({{ paused: true }});
    tl.to({{}}, {{ duration: DURATION }}, 0);

    // Full-bleed seamless cross-dissolves + continuous Ken Burns & 2.5D motion per beat!
    for (let i = 0; i < BEATS.length; i++) {{
      const b = BEATS[i];
      const nextT = (i + 1 < BEATS.length) ? BEATS[i + 1].t : DURATION;
      const segDur = Math.max(2.0, nextT - b.t + 0.65);
      const nodeEl = b.node_id ? document.getElementById("node-" + b.node_id) : null;
      if (!nodeEl) continue;

      const xfade = 0.55;
      if (i === 0) {{
        tl.set(nodeEl, {{ opacity: 1, zIndex: 2 }}, 0);
      }} else {{
        const prevEl = BEATS[i - 1].node_id ? document.getElementById("node-" + BEATS[i - 1].node_id) : null;
        tl.set(nodeEl, {{ zIndex: 3 }}, Math.max(0, b.t - xfade));
        tl.fromTo(nodeEl, {{ opacity: 0 }}, {{ opacity: 1, duration: xfade, ease: "power2.inOut" }}, Math.max(0, b.t - xfade * 0.5));
        if (prevEl) {{
          tl.to(prevEl, {{ opacity: 0, duration: xfade, ease: "power2.inOut" }}, Math.max(0, b.t - xfade * 0.2));
          tl.set(prevEl, {{ zIndex: 1 }}, b.t + xfade);
        }}
      }}

      // Smooth full-screen Ken Burns motion (alternating subtle pan/zoom directions)
      const kb = nodeEl.querySelector(".kb-wrap");
      if (kb) {{
        const isMap = kb.classList.contains("map-kb");
        const startS = isMap ? 1.02 : (i % 2 === 0 ? 1.03 : 1.09);
        const endS = isMap ? 1.08 : (i % 2 === 0 ? 1.11 : 1.03);
        const startX = isMap ? 0 : (i % 2 === 0 ? -12 : 12);
        const endX = isMap ? 0 : (i % 2 === 0 ? 12 : -12);
        tl.fromTo(kb, {{ scale: startS, x: startX }}, {{ scale: endS, x: endX, duration: segDur, ease: "none" }}, Math.max(0, b.t - 0.3));
      }}

      // 2.5D Parallax depth separation across full 1080x1920 screen
      const pBg = nodeEl.querySelector(".parallax-bg");
      const pFg = nodeEl.querySelector(".parallax-fg");
      if (pBg) {{
        tl.fromTo(pBg, {{ scale: 1.0, y: 0 }}, {{ scale: 1.08, y: -14, duration: segDur, ease: "none" }}, Math.max(0, b.t - 0.3));
      }}
      if (pFg) {{
        tl.fromTo(pFg, {{ scale: 1.02, y: 18 }}, {{ scale: 1.14, y: -18, duration: segDur, ease: "none" }}, Math.max(0, b.t - 0.3));
      }}

      // 3D Map animated gold route draw
      const route = nodeEl.querySelector(".map-route-path");
      if (route) {{
        tl.to(route, {{ strokeDashoffset: 0, duration: Math.min(2.4, segDur * 0.45), ease: "power1.inOut" }}, b.t + 0.25);
      }}

      // Full-screen Then-vs-Now vertical split wipe (1080px wide)
      const splitClip = nodeEl.querySelector(".split-past-clip");
      const splitDiv = nodeEl.querySelector(".split-divider");
      if (splitClip && splitDiv) {{
        tl.fromTo(splitClip, {{ clipPath: "inset(0 18% 0 0)" }}, {{ clipPath: "inset(0 82% 0 0)", duration: Math.min(3.4, segDur * 0.65), ease: "power2.inOut" }}, b.t + 0.35);
        tl.fromTo(splitDiv, {{ x: 1080 * 0.82 }}, {{ x: 1080 * 0.18, duration: Math.min(3.4, segDur * 0.65), ease: "power2.inOut" }}, b.t + 0.35);
      }}
    }}

    // Prosody-driven Micro Camera Punch-Zooms synced to vocal emphasis peaks
    for (let i = 0; i < PUNCHES.length; i++) {{
      const p = PUNCHES[i];
      tl.to(cam, {{ punch: p.scale || 1.032, duration: p.attack_sec || 0.10, ease: "power2.out" }}, p.time);
      tl.to(cam, {{ punch: 1.0, duration: p.settle_sec || 0.28, ease: "power2.inOut" }}, p.time + (p.attack_sec || 0.10));
    }}

    tl.eventCallback("onUpdate", () => {{
      applyRig();
      updateOverlays(tl.time());
    }});
    applyRig();
    updateOverlays(0);

    window.__timelines = window.__timelines || {{}};
    window.__timelines["main"] = tl;
  </script>
</body>
</html>
"""
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(html_doc, encoding="utf-8")
    return {
        "html": str(out_html),
        "mode": mode,
        "layout": "full_bleed_9x16_v10_2",
        "nodes": len(nodes),
        "beats": len(camera_beats),
        "punches": len(punches),
        "duration": duration,
        "bytes": out_html.stat().st_size,
    }
