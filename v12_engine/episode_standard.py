#!/usr/bin/env python3
"""
HyperFrames Studio v12.2 — Unified Episode Brand & Production Standard (Single Source of Truth)

EVERY episode from EP.21 onward MUST import CSS/HTML/JS blocks from this module so ALL episodes
share 100% identical broadcast visual DNA (zero style drift between episodes!):
  - Font: Local @font-face 'Prompt' (600 / 700 / 800) — Thai + Arabic digits, zero tofu, zero lint errors
  - Subtitles: HARD-LOCKED bottom: 355px, BOX-FREE / BORDERLESS floating text, 56px ExtraBold,
    -webkit-text-stroke: 11px rgba(4,6,12,0.96), paint-order: stroke fill, heavy black drop shadow,
    word-by-word kinetic illumination (.sub-tok -> .sub-tok.on + gold .sub-tok.acc), ZERO JS position jump!
  - Top Safe Zone: ZERO top HUD bar (source credits live on .dossier mastheads, .polaroid .src-credit,
    and map/SVG footers at y <= 1385px).
  - Collage DNA (EP.03/EP.18/EP.19): Paper .dossier + real news agency masthead + .hl-bar yellow sweep +
    .polaroid + .tape + .boil (0.16s) + .src-credit + .stamp-red + .stat-card + .bar-row + .xray-bar +
    .impact-strobe (126px) + #summary-stack (3 Killer Numbers) + #ending-panel (2 Perspectives +
    PURE Open-Ended Question ONLY — ZERO comment-begging CTA!).
  - v12.2 + v12.3 Engine Upgrades (EP.22+ Default):
    1) Split-Track Smart-Hold Alpha Renderer (`v12_engine/turbo_renderer.mjs` + FFmpeg 6.1.1): 4.76x faster capture, single-pass grade+audio+cover!
    2) Auto Micro-SFX & Foley Director (`v12_engine/sfx_director.py`): 8 broadcast 48kHz stereo SFX synced to GSAP cues & transitions!
    3) Seamless Motion Transitions (`v12_engine/motion_transitions.py`) + Faster-Whisper Thai Word Sync (`v12_engine/word_sync.py`, 87.8% acoustic lock, 100% spelling preserved)!
    4) Clarity-First Broadcast Cartography v12.3 (`v12_engine/cartography_pro.py`): Clean `editorial_clarity` basemap, 77-province Thailand Mini-Locator Inset + Bangkok distance anchor, spotlight scrim, numbered story steps (1->2->3), multi-obstacle auto-layout, gentle editorial camera, 100% Thai & built-in `layout_qa`!
"""

from __future__ import annotations

import json
import re
from typing import Any

# Locked Broadcast Render & Grading Parameters (v12.2 Turbo Split-Track + FFmpeg 6.1.1 + v12.3 Cartography)
STANDARD_RENDER_CONFIG: dict[str, Any] = {
    "fps": 30,
    "width": 1080,
    "height": 1920,
    "render_engine": "turbo_split_track",
    "turbo_smart_hold": True,
    "sfx_director_enabled": True,
    "seamless_transitions_enabled": True,
    "word_sync_whisper_model": "base",
    "cartography_version": "v12.3_clarity_first",
    "cartography_default_style": "editorial_clarity",
    "cartography_mini_locator": True,
    "cartography_numbered_steps": True,
    "cartography_show_loupe": False,
    "chunk_duration_sec": 11.75,
    "workers": 1,
    "quality": "draft",
    "video_frame_format": "jpg",
    "low_memory_mode": True,
    "experimental_fast_capture": False,
    "cinema_grade_preset": "investigative_dark",
    "cinema_grade_x264_preset": "veryfast",
    "cinema_grade_crf": 23,
    "cinema_grade_maxrate_k": 2600,
    "max_shot_duration_sec": 4.0,
    "subtitle_bottom_px": 355,
    "max_diagram_y_px": 1400,
    "max_file_size_mb": 45.0,
    "max_duration_sec": 118.0,
    "target_lufs": -14.0,
    "beat_drop_silence_sec": 0.34,
}


def sanitize_imported_css(css_str: str) -> str:
    """Enforce Prompt @font-face and strip forbidden CSS (backdrop-filter / transition)."""
    s = re.sub(r"font-family\s*:[^;}]+", "font-family: 'Prompt', sans-serif", css_str)
    s = re.sub(r"backdrop-filter\s*:[^;]+;?", "", s, flags=re.I)
    s = re.sub(r"(?<![-\w])transition\s*:[^;]+;?", "", s, flags=re.I)
    return s


def sanitize_imported_html(html_str: str) -> str:
    s = re.sub(r'font-family="[^"]+"', 'font-family="Prompt, sans-serif"', html_str)
    s = re.sub(r"font-family\s*:[^;\"}>]+", "font-family: 'Prompt', sans-serif", s)
    return s


def sanitize_imported_js(js_str: str) -> str:
    return re.sub(r"repeat\s*:\s*-1", "repeat: 5", js_str)


STANDARD_BASE_CSS = """
@font-face {
  font-family: 'Prompt';
  src: url('assets/fonts/Prompt-SemiBold.ttf') format('truetype');
  font-weight: 600;
  font-style: normal;
}
@font-face {
  font-family: 'Prompt';
  src: url('assets/fonts/Prompt-Bold.ttf') format('truetype');
  font-weight: 700;
  font-style: normal;
}
@font-face {
  font-family: 'Prompt';
  src: url('assets/fonts/Prompt-ExtraBold.ttf') format('truetype');
  font-weight: 800;
  font-style: normal;
}

* { box-sizing: border-box; margin: 0; padding: 0; }
html, body {
  width: 1080px;
  height: 1920px;
  overflow: hidden;
  background: #06090F;
  font-family: 'Prompt', sans-serif;
  color: #F8FAFC;
}
#root, #stage {
  position: relative;
  width: 1080px;
  height: 1920px;
  overflow: hidden;
  background: #06090F;
}
#cam-rig {
  position: absolute;
  inset: 0;
  width: 1080px;
  height: 1920px;
  transform-origin: 540px 960px;
}
#bg-master {
  position: absolute;
  inset: 0;
  width: 1080px;
  height: 1920px;
  object-fit: cover;
  z-index: 1;
}
#bg-vignette {
  position: absolute;
  inset: 0;
  z-index: 2;
  pointer-events: none;
  background:
    linear-gradient(180deg, rgba(5,9,16,0.52) 0%, rgba(5,9,16,0.12) 24%, rgba(5,9,16,0.12) 60%, rgba(5,9,16,0.84) 100%),
    radial-gradient(ellipse at 50% 44%, rgba(0,0,0,0) 45%, rgba(0,0,0,0.58) 100%);
}

/* ============================================================================
   UNIFIED CHANNEL SIGNATURE SUBTITLES (EP.21+ LOCKED STANDARD)
   - HARD-LOCKED at bottom: 355px across 100% of frames (ZERO jumping!)
   - 100% BOX-FREE & BORDERLESS (NO background, NO border, NO pill!)
   - Crisp heavy black stroke (-webkit-text-stroke: 11px) + deep drop shadow
   - Word-by-word kinetic illumination (.sub-tok -> .sub-tok.on + gold .acc)
   ============================================================================ */
#sub-wrap {
  position: absolute;
  left: 44px;
  right: 44px;
  bottom: 355px;
  z-index: 50;
  text-align: center;
  pointer-events: none;
  background: transparent;
  border: none;
}
#sub-line {
  display: inline-block;
  max-width: 992px;
  font-size: 56px;
  font-weight: 800;
  line-height: 1.30;
  color: #FFFDF8;
  background: transparent;
  border: none;
  -webkit-text-stroke: 11px rgba(4, 6, 12, 0.96);
  paint-order: stroke fill;
  text-shadow: 0 10px 28px rgba(0, 0, 0, 0.98);
}
.sub-tok {
  display: inline-block;
  margin: 0 9px;
  opacity: 0.42;
}
.sub-tok.on {
  opacity: 1;
}
.sub-tok.acc {
  color: #FACC15;
}

/* News Agency Paper Dossier (.dossier + mandatory news masthead + yellow .hl-bar) */
.dossier {
  position: absolute;
  z-index: 18;
  width: 840px;
  left: 120px;
  background: #F4EFE4;
  color: #111827;
  border-radius: 10px;
  padding: 26px 32px 24px 32px;
  box-shadow: 0 24px 55px rgba(0,0,0,0.72), 0 0 0 2px rgba(255,255,255,0.22);
  border-top: 10px solid #B91C1C;
  visibility: hidden;
  opacity: 0;
}
.dossier-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  border-bottom: 2px solid #D6CFC2;
  padding-bottom: 12px;
  margin-bottom: 16px;
}
.dossier-src { font-size: 24px; font-weight: 800; color: #991B1B; }
.dossier-date { font-size: 21px; font-weight: 700; color: #4B5563; background: #E7E0D3; padding: 4px 14px; border-radius: 6px; }
.dossier-title { font-size: 38px; font-weight: 800; line-height: 1.28; color: #0F172A; margin-bottom: 12px; }
.dossier-body { font-size: 27px; font-weight: 600; line-height: 1.42; color: #1F2937; }
.hl-wrap { position: relative; display: inline-block; padding: 0 6px; }
.hl-bar { position: absolute; left: 0; right: 0; bottom: 2px; height: 78%; background: #FACC15; mix-blend-mode: multiply; z-index: 2; transform-origin: left center; transform: scaleX(0); }
.hl-text { position: relative; z-index: 1; }
.stamp-red {
  position: absolute;
  right: 26px;
  bottom: -18px;
  border: 6px solid #DC2626;
  color: #DC2626;
  font-size: 34px;
  font-weight: 800;
  padding: 6px 20px;
  border-radius: 8px;
  transform: rotate(-9deg) scale(2.2);
  opacity: 0;
  background: rgba(244,239,228,0.88);
}

/* Boiled Polaroid Cutout + Masking Tape + Mandatory .src-credit */
.polaroid {
  position: absolute;
  z-index: 18;
  background: #F8F5EE;
  padding: 14px 14px 48px 14px;
  border-radius: 6px;
  box-shadow: 0 22px 48px rgba(0,0,0,0.75);
  visibility: hidden;
  opacity: 0;
}
.polaroid img { display: block; width: 100%; height: 100%; object-fit: cover; border-radius: 3px; }
.polaroid .tape {
  position: absolute;
  top: -18px;
  left: 50%;
  width: 136px;
  height: 36px;
  margin-left: -68px;
  background: rgba(245, 224, 152, 0.86);
  transform: rotate(-3deg);
  box-shadow: 0 2px 6px rgba(0,0,0,0.22);
}
.polaroid .pol-cap { position: absolute; left: 16px; right: 16px; bottom: 10px; font-size: 22px; font-weight: 800; color: #111827; text-align: center; }
.src-credit {
  position: absolute;
  right: 20px;
  top: 22px;
  background: rgba(8,13,22,0.84);
  color: #FDE68A;
  font-size: 18px;
  font-weight: 700;
  padding: 4px 12px;
  border-radius: 6px;
  border: 1px solid rgba(253,230,138,0.45);
}

/* Impact Strobe 126px, Stat Card, X-Ray Scan, Bar Chart, Film Burn */
.stat-card {
  position: absolute;
  z-index: 18;
  left: 110px;
  width: 860px;
  background: rgba(9, 15, 26, 0.92);
  border: 3px solid #F59E0B;
  border-left: 12px solid #EF4444;
  border-radius: 16px;
  padding: 24px 32px;
  text-align: center;
  box-shadow: 0 24px 55px rgba(0,0,0,0.78);
  visibility: hidden;
  opacity: 0;
}
.stat-kicker { font-size: 26px; font-weight: 700; color: #FCA5A5; margin-bottom: 6px; }
.stat-num { font-size: 108px; font-weight: 800; line-height: 1.05; color: #FFD166; }
.stat-sub { font-size: 28px; font-weight: 700; color: #F1F5F9; margin-top: 8px; }
.bar-row { margin-top: 18px; text-align: left; }
.bar-head { display: flex; justify-content: space-between; font-size: 25px; font-weight: 700; color: #F8FAFC; margin-bottom: 8px; }
.bar-track { width: 100%; height: 28px; background: rgba(30,41,59,0.92); border-radius: 999px; overflow: hidden; }
.bar-fill { height: 100%; width: 0%; border-radius: 999px; }
.xray-bar {
  position: absolute;
  left: 0;
  right: 0;
  height: 10px;
  background: linear-gradient(90deg, transparent, #38BDF8, #FFFFFF, #38BDF8, transparent);
  box-shadow: 0 0 26px #38BDF8, 0 0 55px #0284C7;
  z-index: 21;
  visibility: hidden;
  opacity: 0;
}
.impact-strobe {
  position: absolute;
  inset: 0;
  z-index: 24;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  background: rgba(8, 10, 16, 0.92);
  padding: 0 48px 340px 48px;
  text-align: center;
  visibility: hidden;
  opacity: 0;
}
.strobe-kicker { background: #DC2626; color: #FFFFFF; font-size: 34px; font-weight: 800; padding: 10px 28px; border-radius: 10px; margin-bottom: 24px; }
.strobe-big { font-size: 126px; font-weight: 800; line-height: 1.08; color: #FFD166; text-shadow: 0 10px 34px rgba(220,38,38,0.65); }
.strobe-sub { font-size: 42px; font-weight: 700; color: #FFFFFF; margin-top: 18px; }
#film-burn {
  position: absolute;
  inset: 0;
  z-index: 26;
  pointer-events: none;
  opacity: 0;
  background: radial-gradient(circle at 50% 45%, #FFF7ED 0%, #FB923C 32%, #DC2626 68%, rgba(0,0,0,0) 100%);
  mix-blend-mode: screen;
}
"""

STANDARD_SUBTITLE_HTML = """<div id="sub-wrap"><div id="sub-line"></div></div>"""


def build_kinetic_subtitle_cues(
    subtitles: list[dict[str, Any]],
    accent_keywords: tuple[str, ...] = (),
) -> list[dict[str, Any]]:
    """
    Convert balanced Thai subtitles into word-by-word kinetic token cues
    (zero orphan chunks <= 5 chars; preserves exact acoustic token timings when provided,
    otherwise computes proportional word timings inside each cue).
    """
    cues: list[dict[str, Any]] = []
    for item in subtitles:
        txt = str(item.get("text") or "").strip()
        if not txt:
            continue
        start = round(float(item["start"]), 3)
        end = round(float(item["end"]), 3)
        dur = max(0.15, end - start)

        raw_tokens = item.get("tokens")
        if (
            isinstance(raw_tokens, list)
            and raw_tokens
            and all(isinstance(tk, dict) and "w" in tk and "s" in tk and "e" in tk for tk in raw_tokens)
        ):
            tokens = [
                {
                    "w": str(tk["w"]),
                    "s": round(float(tk["s"]), 3),
                    "e": round(float(tk["e"]), 3),
                    "a": bool(tk["a"]) if "a" in tk else any(k in str(tk["w"]) for k in accent_keywords),
                }
                for tk in raw_tokens
                if str(tk.get("w") or "").strip()
            ]
            if tokens:
                cues.append({"start": start, "end": end, "text": txt, "tokens": tokens})
                continue

        words = [w for w in txt.split() if w]
        if not words:
            words = [txt]
        total_chars = max(1, sum(len(w) for w in words))
        cursor = start
        tokens = []
        for idx, w in enumerate(words):
            w_dur = dur * (len(w) / total_chars)
            w_end = end if idx == len(words) - 1 else round(cursor + w_dur, 3)
            tokens.append({
                "w": w,
                "s": round(cursor, 3),
                "e": w_end,
                "a": any(k in w for k in accent_keywords),
            })
            cursor = w_end
        cues.append({"start": start, "end": end, "text": txt, "tokens": tokens})
    return cues


def build_kinetic_subtitle_js(cues: list[dict[str, Any]]) -> str:
    """Return deterministic word-by-word floating subtitle JS (ZERO box, ZERO position jump, instant card handoff!)."""
    cues_json = json.dumps(cues, ensure_ascii=False)
    return f"""
const SUBS = {cues_json};
const subLineEl = document.getElementById("sub-line");
function renderStandardSubtitles(t) {{
  if (!subLineEl) return;
  let active = null;
  for (let i = 0; i < SUBS.length; i++) {{
    const nextStart = (i + 1 < SUBS.length) ? SUBS[i + 1].start : 999999;
    const effEnd = Math.min(SUBS[i].end + 0.08, nextStart - 0.015);
    if (t >= SUBS[i].start - 0.02 && t <= effEnd) {{
      active = SUBS[i];
      break;
    }}
  }}
  if (!active) {{ subLineEl.innerHTML = ""; return; }}
  let html = "";
  for (let j = 0; j < active.tokens.length; j++) {{
    const tk = active.tokens[j];
    const on = t >= tk.s - 0.02 ? " on" : "";
    const acc = tk.a ? " acc" : "";
    html += '<span class="sub-tok' + on + acc + '">' + tk.w + '</span>';
  }}
  subLineEl.innerHTML = html;
}}
"""
