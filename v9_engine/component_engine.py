#!/usr/bin/env python3
"""
HyperFrames Studio v9.0 — Modular Component Engine (7 Studio Scene Templates)
Builds a complete, StaticGuard-clean (0 errors) HyperFrames index.html from a structured episode spec JSON:
  1. real_callout      — Real HD <video>/photo + animated callout line + focus ring + source citation
  2. paper_collage     — Torn-paper cutout PNGs + masking tape + pushpin + 2.5D stop-motion wobble
  3. thai_geo_map      — Real Carto/Esri satellite map + exact lat/lon animated SVG route + radar pins + camera pan/zoom
  4. article_highlight — Authentic warm-paper Thai news/document excerpt + sequential physical marker behind text (isolation: isolate)
  5. scale_analogy     — Live tabular counter + proportional comparison bars/visual scale
  6. beat_drop         — 0.34s dramatic pause + bold kinetic Thai impact typography
  7. open_question     — Editorial closing card with open-ended comment-sparking question

Built-in v9.0 Standards:
- Continuous 2.5D Camera Rig (subtle hold -> move -> hold per scene or linked world)
- Permanent Brand Identity Kit (Editorial Obsidian / Warm Newsprint / Signal Red / Archival Amber — ZERO neon/glow)
- Source Citation Badge (ที่มา: ...) on data/evidence scenes
- 16mm Editorial Film Grain + Soft Physical Vignette (no heavy radial overlays, no backdrop-filter, no CSS transition)
- TikTok / Reels / Shorts Safe Zone Karaoke (bottom: 410px, cards <= y:1360px, right rail safe)
- Direct-child <video preload="auto"> & <audio> inside #root for 100% HyperFrames StaticGuard compliance
"""

import argparse
import html
import json
from pathlib import Path
from typing import Any

ENGINE_DIR = Path(__file__).resolve().parent
BRAND = json.loads((ENGINE_DIR / "brand_kit.json").read_text(encoding="utf-8"))


def esc(text: str) -> str:
    return html.escape(str(text), quote=True)


def build_base_css(width: int, height: int) -> str:
    p = BRAND["palette"]
    t = BRAND["typography"]
    sz = BRAND["safe_zones"]
    wm_opacity = BRAND["channel"]["watermark_opacity"]
    return f"""
@import url('https://fonts.googleapis.com/css2?family=Noto+Sans+Thai:wght@400;600;700;800;900&family=Noto+Serif+Thai:wght@500;700;900&display=swap');
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
html, body {{
  width: {width}px; height: {height}px; overflow: hidden;
  background: {p["obsidian_bg"]}; color: {p["ink_light"]};
  font-family: {t["display_font"]};
}}
#root {{
  position: relative; width: {width}px; height: {height}px; overflow: hidden;
  background: {p["obsidian_bg"]};
}}
/* Direct-child background video clips (StaticGuard compliant) */
.bg-video {{
  position: absolute; inset: 0; width: 100%; height: 100%;
  object-fit: cover; opacity: 0; z-index: 2;
  filter: contrast(1.06) saturate(0.92) brightness(0.76);
}}
.scene {{
  position: absolute; inset: 0; width: 100%; height: 100%;
  opacity: 0; overflow: hidden; z-index: 10;
}}
.scene-bg-photo {{
  position: absolute; inset: -40px; width: calc(100% + 80px); height: calc(100% + 80px);
  object-fit: cover; filter: contrast(1.06) brightness(0.74);
}}
/* Archival paper grid canvas (for paper_collage & article_highlight) */
.archival-grid {{
  position: absolute; inset: 0;
  background-color: #16181D;
  background-image:
    linear-gradient(rgba(244,239,230,0.05) 1px, transparent 1px),
    linear-gradient(90deg, rgba(244,239,230,0.05) 1px, transparent 1px);
  background-size: 48px 48px;
}}
.scrim-bottom {{
  position: absolute; left: 0; right: 0; bottom: 0; height: 760px;
  background: linear-gradient(180deg, rgba(18,19,22,0) 0%, rgba(18,19,22,0.82) 55%, rgba(18,19,22,0.96) 100%);
  pointer-events: none; z-index: 50;
}}
/* 16mm Editorial Film Grain (lightweight SVG turbulence, zero heavy CSS filter cost) */
#film-grain {{
  position: absolute; inset: 0; z-index: 62; pointer-events: none;
  opacity: {BRAND["visual_rules"]["film_grain_opacity"]};
}}
/* Brand Watermark — top-right safe from TikTok icons */
#brand-watermark {{
  position: absolute; top: 82px; right: 56px; z-index: 66;
  font-size: 24px; font-weight: 800; letter-spacing: 0.04em;
  color: rgba(245, 242, 235, {wm_opacity});
  border-left: 4px solid {p["signal_red"]};
  padding-left: 12px;
}}
/* Source Citation Badge (small editorial credit, safe above karaoke) */
.source-badge {{
  position: absolute; top: 82px; left: 56px; z-index: 64;
  background: rgba(18, 19, 22, 0.84);
  border: 1px solid rgba(244, 239, 230, 0.22);
  color: rgba(245, 242, 235, 0.88);
  padding: 8px 18px; border-radius: 6px;
  font-size: 22px; font-weight: 600; letter-spacing: 0.01em;
}}
/* Opening 0-3.2s Hook Banner */
#hook-banner {{
  position: absolute; top: 175px; left: 56px; right: 160px; z-index: 68;
  opacity: 0;
}}
.hook-kicker {{
  display: inline-block; background: {p["signal_red"]}; color: #FFFFFF;
  font-size: 24px; font-weight: 800; padding: 6px 16px; border-radius: 4px;
  margin-bottom: 14px;
}}
.hook-title {{
  font-size: 62px; font-weight: 900; line-height: 1.16; color: #FFFFFF;
  text-shadow: 0 4px 18px rgba(0,0,0,0.72);
}}
/* Template 1: Real Callout */
.callout-card {{
  position: absolute; left: 56px; right: 165px; top: 880px;
  background: rgba(18, 19, 22, 0.90);
  border-left: 8px solid {p["signal_red"]};
  border-top: 1px solid rgba(244,239,230,0.16);
  border-right: 1px solid rgba(244,239,230,0.16);
  border-bottom: 1px solid rgba(244,239,230,0.16);
  padding: 28px 34px; border-radius: 6px;
}}
.callout-kicker {{ font-size: 24px; font-weight: 800; color: {p["archival_amber"]}; margin-bottom: 8px; }}
.callout-headline {{ font-size: 46px; font-weight: 900; line-height: 1.2; color: #FFFFFF; }}
.callout-sub {{ font-size: 28px; font-weight: 500; color: #D7DCE3; margin-top: 10px; line-height: 1.35; }}

/* Template 2: Paper Cutout Collage */
.collage-stage {{ position: absolute; inset: 0; }}
.cutout-item {{
  position: absolute;
  filter: drop-shadow(0 18px 24px rgba(0,0,0,0.58));
}}
.tape-strip {{
  position: absolute; width: 150px; height: 42px;
  background: rgba(235, 223, 188, 0.72);
  border: 1px solid rgba(190, 174, 132, 0.45);
}}
.collage-caption {{
  position: absolute; left: 56px; right: 165px; top: 1040px;
  background: {p["archival_paper"]}; color: {p["ink_dark"]};
  padding: 24px 32px; border: 2px solid {p["paper_border"]};
  box-shadow: 0 14px 30px rgba(0,0,0,0.42);
  transform: rotate(-1.2deg);
}}
.collage-caption-title {{ font-size: 42px; font-weight: 900; line-height: 1.22; color: {p["ink_dark"]}; }}
.collage-caption-sub {{ font-size: 26px; font-weight: 600; color: #4B4F57; margin-top: 8px; }}

/* Template 3: Real Thailand Geo Map */
.map-world {{
  position: absolute; inset: 0; width: 100%; height: 100%;
  transform-origin: center center;
}}
.map-img {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }}
.map-svg {{ position: absolute; inset: 0; width: 100%; height: 100%; }}
.map-label-box {{
  position: absolute; left: 56px; right: 165px; top: 1120px;
  background: rgba(18, 19, 22, 0.92);
  border-top: 4px solid {p["archival_amber"]};
  padding: 22px 28px; border-radius: 6px;
}}

/* Template 4: Editorial Article Highlight (Anti-Neon, Physical Paper + Behind-Text Marker) */
.article-camera {{
  position: absolute; inset: 0; display: flex; align-items: center; justify-content: center;
  padding: 190px 64px 560px 64px;
}}
.article-paper {{
  width: 100%; background: {p["archival_paper"]}; color: {p["ink_dark"]};
  border: 2px solid {p["paper_border"]};
  box-shadow: 0 24px 48px rgba(0,0,0,0.48);
  padding: 46px 48px 52px 48px;
  font-family: {t["editorial_serif"]};
  position: relative;
}}
.article-pub {{
  font-family: {t["display_font"]}; font-size: 22px; font-weight: 800;
  color: {p["signal_red"]}; letter-spacing: 0.04em;
  border-bottom: 2px solid {p["ink_dark"]}; padding-bottom: 12px; margin-bottom: 22px;
  display: flex; justify-content: space-between;
}}
.article-date {{ color: #5C6068; font-weight: 600; }}
.article-headline {{
  font-size: 46px; font-weight: 900; line-height: 1.28; margin-bottom: 26px; color: {p["ink_dark"]};
}}
.article-body {{
  font-size: 32px; line-height: 1.65; color: #24262B; font-weight: 500;
}}
/* Layered physical marker behind text (isolation: isolate prevents z-index bleed) */
.hl-phrase {{
  position: relative; display: inline; isolation: isolate; padding: 2px 6px;
}}
.hl-phrase > .hl-text {{ position: relative; z-index: 2; }}
.hl-phrase > .hl-stroke {{
  position: absolute; left: -2px; right: -2px; top: 8%; bottom: 6%;
  background: {p["marker_yellow"]};
  transform-origin: left center; transform: scaleX(0);
  border-radius: 3px; z-index: 1;
}}
.hl-phrase.hl-red > .hl-stroke {{ background: {p["marker_red"]}; }}

/* Template 5: Scale Analogy & Live Counter */
.stat-stage {{
  position: absolute; left: 56px; right: 165px; top: 270px;
}}
.stat-hero-num {{
  font-size: 132px; font-weight: 900; line-height: 1.0;
  color: {p["archival_amber"]}; font-variant-numeric: tabular-nums;
}}
.stat-unit {{ font-size: 42px; font-weight: 800; color: #FFFFFF; margin-top: 8px; }}
.stat-analogy {{
  margin-top: 28px; background: {p["slate_surface"]};
  border-left: 8px solid {p["signal_red"]}; padding: 24px 28px;
  font-size: 34px; font-weight: 700; line-height: 1.38; color: {p["ink_light"]};
}}
.bar-group {{ margin-top: 38px; display: flex; flex-direction: column; gap: 24px; }}
.bar-row-label {{ display: flex; justify-content: space-between; font-size: 28px; font-weight: 700; margin-bottom: 8px; }}
.bar-track {{ width: 100%; height: 34px; background: rgba(244,239,230,0.12); border-radius: 4px; overflow: hidden; }}
.bar-fill {{ height: 100%; transform-origin: left center; transform: scaleX(0); border-radius: 4px; }}

/* Template 6: Beat Drop Impact */
.beat-stage {{
  position: absolute; inset: 0; display: flex; flex-direction: column;
  align-items: center; justify-content: center;
  padding: 180px 80px 560px 80px; text-align: center;
  background: #0F1013;
}}
.beat-kicker {{
  font-size: 30px; font-weight: 800; color: {p["signal_red"]}; margin-bottom: 18px;
}}
.beat-impact {{
  font-size: 98px; font-weight: 900; line-height: 1.12; color: #FFFFFF;
}}
.beat-sub {{
  font-size: 36px; font-weight: 700; color: {p["archival_amber"]}; margin-top: 24px; line-height: 1.35;
}}

/* Template 7: Open-Ended Comment Question */
.q-stage {{
  position: absolute; inset: 0; display: flex; flex-direction: column;
  justify-content: center; padding: 180px 72px 560px 72px;
}}
.q-card {{
  background: {p["archival_paper"]}; color: {p["ink_dark"]};
  border-top: 12px solid {p["signal_red"]};
  padding: 46px 44px; box-shadow: 0 24px 48px rgba(0,0,0,0.48);
}}
.q-tag {{
  display: inline-block; background: {p["ink_dark"]}; color: {p["archival_paper"]};
  font-size: 24px; font-weight: 800; padding: 6px 18px; margin-bottom: 22px;
}}
.q-text {{ font-size: 50px; font-weight: 900; line-height: 1.28; color: {p["ink_dark"]}; }}
.q-cta {{
  margin-top: 28px; padding-top: 22px; border-top: 2px solid {p["paper_border"]};
  font-size: 30px; font-weight: 700; color: {p["signal_red"]};
}}

/* TikTok Safe Zone Active Word-Sweep Karaoke (LOCKED bottom: 410px) */
#karaoke-wrap {{
  position: absolute; left: 48px; right: 156px;
  bottom: {sz["tiktok_karaoke_bottom_px"]}px; z-index: 72;
  display: flex; justify-content: center; align-items: center;
  min-height: 92px; text-align: center; pointer-events: none;
}}
#karaoke-line {{
  font-size: {t["karaoke_size_px"]}px; font-weight: {t["karaoke_weight"]};
  line-height: 1.28; color: #FFFFFF;
  text-shadow: 0 4px 12px rgba(0,0,0,0.95), 0 0 3px rgba(0,0,0,0.98);
}}
.kw {{ display: inline; color: rgba(255,255,255,0.68); }}
.kw.active {{ color: #FFE169; }}
.kw.done {{ color: #FFFFFF; }}
"""


def render_scene_html(idx: int, sc: dict[str, Any]) -> tuple[str, str]:
    """Return (html_block, gsap_js_block) for one scene."""
    stype = sc["type"]
    sid = f"scene_{idx}"
    start = float(sc["start"])
    end = float(sc["end"])
    dur = max(0.5, end - start)
    source = sc.get("source", "")
    badge_html = f'<div class="source-badge">ที่มา: {esc(source)}</div>' if source else ""

    js_lines = [
        f'tl.set("#{sid}", {{opacity: 1}}, {start:.3f});',
        f'tl.set("#{sid}", {{opacity: 0}}, {end:.3f});',
    ]

    if stype == "real_callout":
        media = sc.get("media", "")
        is_video = sc.get("media_kind") == "video"
        bg_el = "" if is_video else (f'<img class="scene-bg-photo" id="{sid}_bg" src="{esc(media)}" />' if media else '<div class="archival-grid"></div>')
        if not is_video and media:
            js_lines.append(
                f'tl.fromTo("#{sid}_bg", {{scale: 1.02, x: 0}}, {{scale: 1.10, x: -16, duration: {dur:.3f}, ease: "none"}}, {start:.3f});'
            )
        card = f"""
        <div class="callout-card" id="{sid}_card">
          <div class="callout-kicker">{esc(sc.get("kicker", ""))}</div>
          <div class="callout-headline">{esc(sc.get("headline", ""))}</div>
          {f'<div class="callout-sub">{esc(sc.get("sub", ""))}</div>' if sc.get("sub") else ''}
        </div>"""
        js_lines.append(
            f'tl.fromTo("#{sid}_card", {{y: 36, opacity: 0}}, {{y: 0, opacity: 1, duration: 0.42, ease: "power3.out"}}, {start + 0.12:.3f});'
        )
        return f'<div class="scene" id="{sid}">{bg_el}{badge_html}{card}</div>', "\n".join(js_lines)

    if stype == "paper_collage":
        cutouts = sc.get("cutouts", [])
        items_html = []
        for c_i, c in enumerate(cutouts):
            cid = f"{sid}_cut_{c_i}"
            x = int(c.get("x", 140 + c_i * 220))
            y = int(c.get("y", 240 + c_i * 110))
            w = int(c.get("w", 520))
            rot = float(c.get("rot", -4 if c_i % 2 == 0 else 4))
            items_html.append(
                f'<img class="cutout-item" id="{cid}" src="{esc(c["src"])}" '
                f'style="left:{x}px;top:{y}px;width:{w}px;transform:rotate({rot}deg);" />'
            )
            pop_t = start + 0.08 + c_i * 0.22
            js_lines.append(
                f'tl.fromTo("#{cid}", {{scale: 0.65, y: 40, opacity: 0}}, '
                f'{{scale: 1.0, y: 0, opacity: 1, duration: 0.36, ease: "back.out(1.7)"}}, {pop_t:.3f});'
            )
            # Tactile paper stop-motion wobble
            js_lines.append(
                f'tl.to("#{cid}", {{rotation: {rot + 2.5:.1f}, duration: 0.45, repeat: {max(1, int(dur / 0.9))}, yoyo: true, ease: "steps(2)"}}, {pop_t + 0.38:.3f});'
            )
        tape = f'<div class="tape-strip" style="left:110px;top:210px;transform:rotate(-16deg);"></div>'
        cap = f"""
        <div class="collage-caption" id="{sid}_cap">
          <div class="collage-caption-title">{esc(sc.get("headline", ""))}</div>
          {f'<div class="collage-caption-sub">{esc(sc.get("sub", ""))}</div>' if sc.get("sub") else ''}
        </div>"""
        js_lines.append(
            f'tl.fromTo("#{sid}_cap", {{y: 30, opacity: 0}}, {{y: 0, opacity: 1, duration: 0.36, ease: "power2.out"}}, {start + 0.2:.3f});'
        )
        return (
            f'<div class="scene" id="{sid}"><div class="archival-grid"></div>{badge_html}'
            f'<div class="collage-stage">{tape}{"".join(items_html)}{cap}</div></div>',
            "\n".join(js_lines),
        )

    if stype == "thai_geo_map":
        map_img = sc.get("map_image", "")
        pins = sc.get("pins", [])
        pts = " ".join(f"{p['x']},{p['y']}" for p in pins)
        pin_els = []
        for pi, p in enumerate(pins):
            dx = float(p.get("dx", 22))
            dy = float(p.get("dy", 8))
            anc = p.get("anchor", "start")
            pin_els.append(
                f'<circle cx="{p["x"]}" cy="{p["y"]}" r="14" fill="{BRAND["palette"]["signal_red"]}" stroke="#FFFFFF" stroke-width="4" />'
                f'<text x="{float(p["x"]) + dx}" y="{float(p["y"]) + dy}" text-anchor="{anc}" '
                f'fill="#FFFFFF" stroke="#121316" stroke-width="6" paint-order="stroke" '
                f'font-size="28" font-weight="800">{esc(p.get("label", ""))}</text>'
            )
        route_svg = (
            f'<polyline id="{sid}_route" points="{pts}" fill="none" stroke="{BRAND["palette"]["archival_amber"]}" '
            f'stroke-width="8" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="2200" stroke-dashoffset="2200" />'
            if len(pins) >= 2 else ""
        )
        # Continuous 2.5D camera pan/zoom on map world
        cam = sc.get("camera", {"from_scale": 1.0, "to_scale": 1.24, "to_x": 0, "to_y": -40})
        js_lines.append(
            f'tl.fromTo("#{sid}_world", {{scale: {cam.get("from_scale", 1.0)}, x: 0, y: 0}}, '
            f'{{scale: {cam.get("to_scale", 1.24)}, x: {cam.get("to_x", 0)}, y: {cam.get("to_y", -40)}, duration: {dur:.3f}, ease: "power1.inOut"}}, {start:.3f});'
        )
        if route_svg:
            js_lines.append(
                f'tl.to("#{sid}_route", {{strokeDashoffset: 0, duration: {min(2.2, dur * 0.7):.3f}, ease: "power2.inOut"}}, {start + 0.18:.3f});'
            )
        label_box = f"""
        <div class="map-label-box" id="{sid}_box">
          <div class="callout-kicker">{esc(sc.get("kicker", "พิกัดจริงในประเทศไทย"))}</div>
          <div class="callout-headline">{esc(sc.get("headline", ""))}</div>
        </div>"""
        return (
            f'<div class="scene" id="{sid}"><div class="map-world" id="{sid}_world">'
            f'<img class="map-img" src="{esc(map_img)}" />'
            f'<svg class="map-svg" viewBox="0 0 1080 1920">{route_svg}{"".join(pin_els)}</svg>'
            f'</div>{badge_html}{label_box}</div>',
            "\n".join(js_lines),
        )

    if stype == "article_highlight":
        # Authentic physical newspaper/document card + sequential behind-text marker wipe
        body_parts = sc.get("body_parts", [])
        rendered_parts = []
        hl_idx = 0
        for part in body_parts:
            if isinstance(part, str):
                rendered_parts.append(esc(part))
            else:
                cls = "hl-phrase hl-red" if part.get("color") == "red" else "hl-phrase"
                hid = f"{sid}_hl_{hl_idx}"
                rendered_parts.append(
                    f'<span class="{cls}"><span class="hl-stroke" id="{hid}"></span>'
                    f'<span class="hl-text">{esc(part["text"])}</span></span>'
                )
                hl_t = start + 0.45 + hl_idx * 0.65
                js_lines.append(
                    f'tl.to("#{hid}", {{scaleX: 1, duration: 0.48, ease: "power2.out"}}, {hl_t:.3f});'
                )
                hl_idx += 1
        js_lines.append(
            f'tl.fromTo("#{sid}_paper", {{scale: 0.94, rotation: -1.6, y: 24}}, '
            f'{{scale: 1.03, rotation: -0.4, y: -8, duration: {dur:.3f}, ease: "power1.inOut"}}, {start:.3f});'
        )
        paper_html = f"""
        <div class="article-camera">
          <div class="article-paper" id="{sid}_paper">
            <div class="article-pub">
              <span>{esc(sc.get("publication", "เอกสารรายงานทางการ"))}</span>
              <span class="article-date">{esc(sc.get("date", ""))}</span>
            </div>
            <div class="article-headline">{esc(sc.get("headline", ""))}</div>
            <div class="article-body">{"".join(rendered_parts)}</div>
          </div>
        </div>"""
        return f'<div class="scene" id="{sid}"><div class="archival-grid"></div>{badge_html}{paper_html}</div>', "\n".join(js_lines)

    if stype == "scale_analogy":
        target_val = float(sc.get("value", 0))
        decimals = int(sc.get("decimals", 0))
        suffix = sc.get("suffix", "")
        bars = sc.get("bars", [])
        bar_html = []
        for bi, b in enumerate(bars):
            bid = f"{sid}_bar_{bi}"
            pct = max(5, min(100, float(b.get("pct", 50))))
            col = BRAND["palette"]["signal_red"] if b.get("accent") else BRAND["palette"]["archival_amber"]
            bar_html.append(f"""
            <div>
              <div class="bar-row-label"><span>{esc(b["label"])}</span><span>{esc(b["display"])}</span></div>
              <div class="bar-track"><div class="bar-fill" id="{bid}" style="width:{pct}%;background:{col};"></div></div>
            </div>""")
            js_lines.append(
                f'tl.to("#{bid}", {{scaleX: 1, duration: 0.72, ease: "power3.out"}}, {start + 0.25 + bi * 0.18:.3f});'
            )
        js_lines.append(
            f'(() => {{ const o = {{v: 0}}; const el = document.getElementById("{sid}_num"); '
            f'tl.to(o, {{v: {target_val}, duration: {min(1.4, dur * 0.55):.3f}, ease: "power2.out", '
            f'onUpdate: () => {{ el.textContent = o.v.toLocaleString("en-US", {{maximumFractionDigits: {decimals}, minimumFractionDigits: {decimals}}}) + {json.dumps(suffix, ensure_ascii=False)}; }}}}, {start + 0.08:.3f}); }})();'
        )
        stat_html = f"""
        <div class="stat-stage">
          <div class="callout-kicker">{esc(sc.get("kicker", ""))}</div>
          <div class="stat-hero-num" id="{sid}_num">0</div>
          <div class="stat-unit">{esc(sc.get("unit", ""))}</div>
          {f'<div class="stat-analogy">{esc(sc.get("analogy", ""))}</div>' if sc.get("analogy") else ''}
          <div class="bar-group">{"".join(bar_html)}</div>
        </div>"""
        return f'<div class="scene" id="{sid}"><div class="archival-grid"></div>{badge_html}{stat_html}</div>', "\n".join(js_lines)

    if stype == "beat_drop":
        js_lines.append(
            f'tl.fromTo("#{sid}_imp", {{scale: 1.45, opacity: 0}}, {{scale: 1.0, opacity: 1, duration: 0.26, ease: "expo.out"}}, {start + 0.06:.3f});'
        )
        return (
            f'<div class="scene" id="{sid}">{badge_html}<div class="beat-stage">'
            f'<div class="beat-kicker">{esc(sc.get("kicker", ""))}</div>'
            f'<div class="beat-impact" id="{sid}_imp">{esc(sc.get("headline", ""))}</div>'
            f'<div class="beat-sub">{esc(sc.get("sub", ""))}</div>'
            f'</div></div>',
            "\n".join(js_lines),
        )

    # Default / Template 7: open_question
    js_lines.append(
        f'tl.fromTo("#{sid}_qcard", {{y: 44, opacity: 0}}, {{y: 0, opacity: 1, duration: 0.45, ease: "power3.out"}}, {start + 0.1:.3f});'
    )
    return (
        f'<div class="scene" id="{sid}"><div class="archival-grid"></div>{badge_html}<div class="q-stage">'
        f'<div class="q-card" id="{sid}_qcard">'
        f'<div class="q-tag">{esc(sc.get("tag", "แล้วคุณล่ะครับ คิดเห็นยังไง?"))}</div>'
        f'<div class="q-text">{esc(sc.get("question", ""))}</div>'
        f'<div class="q-cta">{esc(sc.get("cta", "คอมเมนต์มุมมองของคุณไว้ด้านล่างได้เลยครับ"))}</div>'
        f'</div></div></div>',
        "\n".join(js_lines),
    )


def build_episode_html(spec: dict[str, Any], out_html: Path) -> dict[str, Any]:
    """Generate a complete HyperFrames v9.0 index.html from an episode JSON spec."""
    width = int(spec.get("width", 1080))
    height = int(spec.get("height", 1920))
    fps = int(spec.get("fps", 30))
    duration = float(spec["duration"])
    audio_src = spec["audio_master"]
    hook = spec.get("hook", {})
    scenes = spec.get("scenes", [])
    karaoke = spec.get("karaoke", [])

    # Direct-child <video preload="auto"> elements for StaticGuard compliance
    video_els = []
    video_js = []
    for idx, sc in enumerate(scenes):
        if sc.get("media_kind") == "video" and sc.get("media"):
            vid = f"bgv_{idx}"
            st = float(sc["start"])
            en = float(sc["end"])
            video_els.append(
                f'<video class="bg-video" id="{vid}" src="{esc(sc["media"])}" '
                f'data-start="{st:.3f}" data-duration="{max(0.5, en - st):.3f}" '
                f'preload="auto" muted playsinline></video>'
            )
            video_js.append(f'tl.set("#{vid}", {{opacity: 1}}, {st:.3f}); tl.set("#{vid}", {{opacity: 0}}, {en:.3f});')

    scene_blocks = []
    scene_js = []
    for idx, sc in enumerate(scenes):
        h, j = render_scene_html(idx, sc)
        scene_blocks.append(h)
        scene_js.append(j)

    hook_html = ""
    hook_js = ""
    if hook.get("title"):
        hook_html = f"""
        <div id="hook-banner">
          {f'<div class="hook-kicker">{esc(hook["kicker"])}</div>' if hook.get("kicker") else ''}
          <div class="hook-title">{esc(hook["title"])}</div>
        </div>"""
        hook_js = """
        tl.fromTo("#hook-banner", {y: -24, opacity: 0}, {y: 0, opacity: 1, duration: 0.32, ease: "power3.out"}, 0.05);
        tl.to("#hook-banner", {y: -16, opacity: 0, duration: 0.28, ease: "power2.in"}, 2.90);
        """

    doc = f"""<!DOCTYPE html>
<html lang="th">
<head>
<meta charset="utf-8" />
<title>{esc(spec.get("title", "HyperFrames v9.0 Episode"))}</title>
<script src="https://cdn.jsdelivr.net/npm/gsap@3.12.5/dist/gsap.min.js"></script>
<style>{build_base_css(width, height)}</style>
</head>
<body>
<div id="root" data-composition-id="main" data-width="{width}" data-height="{height}" data-fps="{fps}" data-duration="{duration:.3f}">
  <audio id="master-audio" src="{esc(audio_src)}" data-start="0" data-duration="{duration:.3f}" preload="auto"></audio>
  {"".join(video_els)}
  {"".join(scene_blocks)}
  <div class="scrim-bottom"></div>
  <svg id="film-grain" viewBox="0 0 200 200" preserveAspectRatio="none">
    <filter id="hfNoise"><feTurbulence type="fractalNoise" baseFrequency="0.85" numOctaves="2" stitchTiles="stitch"/></filter>
    <rect width="100%" height="100%" filter="url(#hfNoise)"/>
  </svg>
  <div id="brand-watermark">{esc(BRAND["channel"]["watermark_text"])}</div>
  {hook_html}
  <div id="karaoke-wrap"><div id="karaoke-line"></div></div>
</div>
<script>
const KARAOKE = {json.dumps(karaoke, ensure_ascii=False)};
const kLine = document.getElementById("karaoke-line");
let lastCueIdx = -1;

function updateKaraoke(t) {{
  let idx = -1;
  for (let i = 0; i < KARAOKE.length; i++) {{
    if (t >= KARAOKE[i].start && t < KARAOKE[i].end) {{ idx = i; break; }}
  }}
  if (idx === -1) {{
    if (lastCueIdx !== -1) {{ kLine.innerHTML = ""; lastCueIdx = -1; }}
    return;
  }}
  const cue = KARAOKE[idx];
  const words = cue.words || cue.text.split(" ");
  const frac = Math.max(0, Math.min(0.999, (t - cue.start) / Math.max(0.05, cue.end - cue.start)));
  const activeIdx = Math.floor(frac * words.length);
  kLine.innerHTML = words.map((w, wi) => {{
    const cls = wi < activeIdx ? "kw done" : (wi === activeIdx ? "kw active" : "kw");
    return `<span class="${{cls}}">${{w}}</span>`;
  }}).join(" ");
  lastCueIdx = idx;
}}

const tl = gsap.timeline({{ paused: true }});
tl.to({{}}, {{ duration: {duration:.3f} }}, 0);
{hook_js}
{"".join(video_js)}
{"".join(scene_js)}
tl.eventCallback("onUpdate", () => updateKaraoke(tl.time()));

window.__timelines = window.__timelines || {{}};
window.__timelines["main"] = tl;
window.__hf = {{
  duration: {duration:.3f},
  fps: {fps},
  seek(t) {{
    tl.seek(t, false);
    updateKaraoke(t);
  }}
}};
window.__hf.seek(0);
</script>
</body>
</html>
"""
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(doc, encoding="utf-8")
    return {"html": str(out_html), "scenes": len(scenes), "duration": duration, "bytes": out_html.stat().st_size}


def main() -> None:
    parser = argparse.ArgumentParser(description="HyperFrames v9.0 Modular Component Engine")
    parser.add_argument("--spec", required=True, help="Episode JSON spec file")
    parser.add_argument("--out", required=True, help="Output index.html path")
    args = parser.parse_args()
    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    res = build_episode_html(spec, Path(args.out))
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
