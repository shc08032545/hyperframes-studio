#!/usr/bin/env python3
"""
HyperFrames Studio v12.0 — Animated SVG Forensic Cutaway Explainer Engine
Produces Vox / Johnny Harris / Kurzgesagt-level `1080x1920` editorial vector cutaways
purpose-built for dark investigative documentaries, with crisp Thai labels, safe subtitle
margins (`bottom: 355px`), and deterministic frame-by-frame GSAP timeline choreography.

Public API:
  - build_incinerator_cutaway_svg(title_th="ระบบเตาเผากากพิษ 1,200 องศา", target_temp=1200, ...) -> dict
  - build_borehole_aquifer_cutaway_svg(depth_m=50, limit_val=0.010, found_val=0.025, ...) -> dict
"""

from __future__ import annotations

import html
import math
from typing import Any


def _esc(s: str) -> str:
    return html.escape(str(s), quote=True)


def _gear_polygon_points(
    cx: float,
    cy: float,
    r_outer: float,
    r_root: float,
    teeth: int = 16,
    tooth_ratio: float = 0.45,
) -> str:
    """Generate crisp SVG polygon points for an industrial spoked/toothed gear ring."""
    pts: list[str] = []
    step = (2.0 * math.pi) / teeth
    half_t = step * tooth_ratio * 0.5
    half_g = step * (1.0 - tooth_ratio) * 0.5
    for i in range(teeth):
        base = i * step
        a0 = base - half_g * 0.5
        a1 = base + half_g * 0.5
        a2 = base + half_g * 0.5 + half_t * 0.35
        a3 = base + half_g * 0.5 + half_t * 1.65
        for ang, rad in (
            (a0, r_root),
            (a1, r_root),
            (a2, r_outer),
            (a3, r_outer),
        ):
            pts.append(f"{cx + rad * math.cos(ang):.1f},{cy + rad * math.sin(ang):.1f}")
    return " ".join(pts)


def build_incinerator_cutaway_svg(
    title_th: str = "ระบบเตาเผากากพิษ 1,200 องศา",
    target_temp: int = 1200,
    start_sec: float = 0.0,
    duration_sec: float = 5.0,
    auto_attach: bool = True,
) -> dict[str, Any]:
    """
    Build a crisp 1080x1920 Vox / Kurzgesagt-level animated SVG forensic cutaway of an
    industrial hazardous waste rotary kiln incinerator.

    Returns:
        dict with keys:
          - "html": Self-contained 1080x1920 HTML + SVG cutaway markup with explicit IDs/classes
          - "gsap_js": Deterministic frame-by-frame GSAP animation script (exposes
            `window.animateIncineratorCutaway(timeline, startTime, duration)` and auto-attaches
            to `tl` when present)
          - "meta": Structural metadata for QA and orchestration
    """
    target_temp_int = int(target_temp)
    title_esc = _esc(title_th)
    temp_fmt = f"{target_temp_int:,}"

    # Precompute precision industrial gear rings (positioned in rotary kiln local coordinates)
    gear_1_pts = _gear_polygon_points(0, 0, r_outer=28, r_root=22, teeth=12)
    gear_2_pts = _gear_polygon_points(0, 0, r_outer=28, r_root=22, teeth=12)
    pinion_pts = _gear_polygon_points(0, 0, r_outer=18, r_root=13, teeth=9)

    # Generate refractory firebrick cutaway rows inside rotary kiln (kiln interior x: -185..185)
    firebrick_top = []
    firebrick_bot = []
    for bx in range(-182, 178, 24):
        shade_t = "#9a3412" if (bx // 24) % 2 == 0 else "#7c2d12"
        shade_b = "#7c2d12" if (bx // 24) % 2 == 0 else "#9a3412"
        firebrick_top.append(
            f'<rect x="{bx}" y="-62" width="21" height="14" rx="2" fill="{shade_t}" stroke="#431407" stroke-width="1"/>'
        )
        firebrick_bot.append(
            f'<rect x="{bx}" y="48" width="21" height="14" rx="2" fill="{shade_b}" stroke="#431407" stroke-width="1"/>'
        )
    firebricks_svg = "\n          ".join(firebrick_top + firebrick_bot)

    # Falling toxic waste pellets (.waste-drop) down the sealed hopper chute
    waste_pellet_specs = [
        (268, 466, 9, "#f59e0b", 0.00),
        (285, 456, 8, "#eab308", 0.14),
        (276, 474, 10, "#ea580c", 0.28),
        (294, 468, 7, "#fbbf24", 0.42),
        (264, 462, 8, "#d97706", 0.56),
        (288, 476, 9, "#f97316", 0.70),
        (272, 460, 7, "#facc15", 0.84),
        (282, 470, 9, "#ea580c", 0.98),
        (269, 472, 8, "#f59e0b", 1.12),
        (291, 462, 8, "#fb923c", 1.26),
    ]
    waste_drops_svg = "\n        ".join(
        f'<polygon class="waste-drop" data-delay="{delay:.2f}" '
        f'points="{x},{y-r} {x+r*0.85:.1f},{y-r*0.3:.1f} {x+r*0.6:.1f},{y+r*0.85:.1f} '
        f'{x-r*0.7:.1f},{y+r*0.75:.1f} {x-r*0.9:.1f},{y-r*0.25:.1f}" '
        f'fill="{col}" stroke="#451a03" stroke-width="1.5"/>'
        for x, y, r, col, delay in waste_pellet_specs
    )

    # Rising neutralizing bubbles (.scrub-bubble) inside Wet Chlorine Scrubber Tower (x: 794..886, y: 545..865)
    bubble_specs = [
        (808, 855, 6.5, 0.00),
        (826, 862, 8.0, 0.18),
        (845, 852, 5.5, 0.34),
        (863, 860, 7.5, 0.52),
        (878, 854, 6.0, 0.68),
        (818, 858, 5.0, 0.84),
        (837, 864, 9.0, 1.00),
        (855, 856, 6.5, 1.16),
        (871, 862, 5.5, 1.32),
        (812, 860, 7.0, 1.48),
        (848, 858, 7.5, 1.64),
        (830, 854, 5.5, 1.80),
        (866, 855, 6.0, 1.96),
        (840, 860, 6.5, 2.12),
    ]
    bubbles_svg = "\n        ".join(
        f'<circle class="scrub-bubble" data-delay="{d:.2f}" cx="{x}" cy="{y}" r="{r}" '
        f'fill="rgba(186,230,253,0.72)" stroke="#e0f2fe" stroke-width="1.6"/>'
        for x, y, r, d in bubble_specs
    )

    # Neutralized slag / bottom ash pellets (.ash-pellet) moving along Bottom Ash Conveyor (right -> left: 660 -> 385)
    ash_pellets_svg = "\n        ".join(
        f'<g class="ash-pellet" data-idx="{i}">'
        f'<polygon points="658,1135 667,1131 673,1139 664,1145 654,1142" '
        f'fill="{("#94a3b8" if i % 2 == 0 else "#cbd5e1")}" stroke="#1e293b" stroke-width="1.5"/>'
        f'</g>'
        for i in range(9)
    )

    # Conveyor belt rollers
    conveyor_rollers_svg = "\n        ".join(
        f'<g class="conveyor-roller" data-cx="{rx}" data-cy="1158">'
        f'<circle cx="{rx}" cy="1158" r="10" fill="#334155" stroke="#94a3b8" stroke-width="2"/>'
        f'<line x1="{rx-6}" y1="1158" x2="{rx+6}" y2="1158" stroke="#e2e8f0" stroke-width="1.8"/>'
        f'<line x1="{rx}" y1="1152" x2="{rx}" y2="1164" stroke="#e2e8f0" stroke-width="1.8"/>'
        f'</g>'
        for rx in range(386, 686, 37)
    )

    markup = f"""<div id="v12-incinerator-cutaway" class="v12-cutaway-stage" style="position:relative;width:1080px;height:1920px;overflow:hidden;background:#070b14;font-family:'Noto Sans Thai','Sarabun',sans-serif;">
  <style>
    #v12-incinerator-cutaway svg {{ display:block; width:1080px; height:1920px; }}
    #v12-incinerator-cutaway .th-title {{ font-family:'Noto Sans Thai','Sarabun',sans-serif; font-weight:900; }}
    #v12-incinerator-cutaway .th-label {{ font-family:'Noto Sans Thai','Sarabun',sans-serif; font-weight:800; }}
    #v12-incinerator-cutaway .th-sub {{ font-family:'Noto Sans Thai','Sarabun',sans-serif; font-weight:500; }}
    #v12-incinerator-cutaway .mono-num {{ font-family:'JetBrains Mono','Noto Sans Thai',monospace; font-weight:800; }}
  </style>
  <svg id="v12-incinerator-svg" viewBox="0 0 1080 1920" width="1080" height="1920" xmlns="http://www.w3.org/2000/svg">
    <defs>
      <!-- Deep editorial slate backdrop -->
      <linearGradient id="inc-bg-grad" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#070b14"/>
        <stop offset="48%" stop-color="#0d1525"/>
        <stop offset="82%" stop-color="#0a101d"/>
        <stop offset="100%" stop-color="#05070d"/>
      </linearGradient>

      <!-- Architectural blueprint grid -->
      <pattern id="inc-grid-minor" width="40" height="40" patternUnits="userSpaceOnUse">
        <path d="M 40 0 L 0 0 0 40" fill="none" stroke="rgba(148,163,184,0.05)" stroke-width="1"/>
      </pattern>
      <pattern id="inc-grid-major" width="200" height="200" patternUnits="userSpaceOnUse">
        <rect width="200" height="200" fill="url(#inc-grid-minor)"/>
        <path d="M 200 0 L 0 0 0 200" fill="none" stroke="rgba(148,163,184,0.095)" stroke-width="1.2"/>
      </pattern>

      <!-- Subtle warm furnace ambient glow behind kiln -->
      <radialGradient id="inc-furnace-halo" cx="46%" cy="40%" r="32%">
        <stop offset="0%" stop-color="rgba(249,115,22,0.22)"/>
        <stop offset="55%" stop-color="rgba(220,38,38,0.07)"/>
        <stop offset="100%" stop-color="rgba(7,11,20,0)"/>
      </radialGradient>

      <!-- Brushed industrial steel shell -->
      <linearGradient id="inc-steel-v" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#475569"/>
        <stop offset="22%" stop-color="#334155"/>
        <stop offset="78%" stop-color="#1e293b"/>
        <stop offset="100%" stop-color="#0f172a"/>
      </linearGradient>
      <linearGradient id="inc-steel-h" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0%" stop-color="#1e293b"/>
        <stop offset="32%" stop-color="#475569"/>
        <stop offset="68%" stop-color="#334155"/>
        <stop offset="100%" stop-color="#0f172a"/>
      </linearGradient>

      <!-- Kiln cutaway interior core -->
      <linearGradient id="inc-kiln-core" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0%" stop-color="#2b0c06"/>
        <stop offset="38%" stop-color="#451008"/>
        <stop offset="78%" stop-color="#5c1609"/>
        <stop offset="100%" stop-color="#3b0d06"/>
      </linearGradient>

      <!-- Plasma-orange flame gradients -->
      <linearGradient id="inc-flame-outer" x1="0" y1="0.5" x2="1" y2="0.5">
        <stop offset="0%" stop-color="#dc2626"/>
        <stop offset="50%" stop-color="#f97316"/>
        <stop offset="100%" stop-color="#fb923c" stop-opacity="0.75"/>
      </linearGradient>
      <linearGradient id="inc-flame-inner" x1="0" y1="0.5" x2="1" y2="0.5">
        <stop offset="0%" stop-color="#fb923c"/>
        <stop offset="55%" stop-color="#fde047"/>
        <stop offset="100%" stop-color="#fef9c3"/>
      </linearGradient>

      <!-- Thermometer mercury bar gradient -->
      <linearGradient id="inc-mercury-grad" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0%" stop-color="#38bdf8"/>
        <stop offset="35%" stop-color="#f59e0b"/>
        <stop offset="72%" stop-color="#f97316"/>
        <stop offset="100%" stop-color="#ef4444"/>
      </linearGradient>

      <!-- Wet chlorine scrubber alkaline bath -->
      <linearGradient id="inc-scrubber-liq" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#38bdf8" stop-opacity="0.32"/>
        <stop offset="35%" stop-color="#0284c7" stop-opacity="0.62"/>
        <stop offset="100%" stop-color="#0e7490" stop-opacity="0.88"/>
      </linearGradient>

      <!-- Clean exhaust plume gradient -->
      <radialGradient id="inc-plume-grad" cx="50%" cy="55%" r="55%">
        <stop offset="0%" stop-color="#f0f9ff" stop-opacity="0.92"/>
        <stop offset="60%" stop-color="#bae6fd" stop-opacity="0.58"/>
        <stop offset="100%" stop-color="#38bdf8" stop-opacity="0.0"/>
      </radialGradient>

      <!-- Hazard stripes pattern -->
      <pattern id="inc-hazard" width="20" height="20" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
        <rect width="10" height="20" fill="#f59e0b"/>
        <rect x="10" width="10" height="20" fill="#111827"/>
      </pattern>

      <!-- Soft combustion glow filter -->
      <filter id="inc-fire-glow" x="-25%" y="-25%" width="150%" height="150%">
        <feGaussianBlur stdDeviation="7" result="blur"/>
        <feMerge>
          <feMergeNode in="blur"/>
          <feMergeNode in="SourceGraphic"/>
        </feMerge>
      </filter>

      <!-- Soft cyan clean glow -->
      <filter id="inc-clean-glow" x="-30%" y="-30%" width="160%" height="160%">
        <feGaussianBlur stdDeviation="5" result="blur"/>
        <feMerge>
          <feMergeNode in="blur"/>
          <feMergeNode in="SourceGraphic"/>
        </feMerge>
      </filter>

      <!-- Clip paths -->
      <clipPath id="inc-kiln-clip">
        <rect x="-182" y="-48" width="364" height="96" rx="4"/>
      </clipPath>
      <clipPath id="inc-scrubber-clip">
        <rect x="794" y="542" width="96" height="332" rx="6"/>
      </clipPath>
      <clipPath id="inc-tempbar-clip">
        <rect x="424" y="424" width="236" height="22" rx="11"/>
      </clipPath>
    </defs>

    <!-- 0. BACKGROUND + BLUEPRINT GRID -->
    <rect width="1080" height="1920" fill="url(#inc-bg-grad)"/>
    <rect width="1080" height="1920" fill="url(#inc-grid-major)"/>
    <rect width="1080" height="1920" fill="url(#inc-furnace-halo)"/>

    <!-- Subtle vertical editorial framing ticks -->
    <line x1="48" y1="92" x2="1032" y2="92" stroke="rgba(148,163,184,0.18)" stroke-width="1.2"/>
    <line x1="48" y1="1436" x2="1032" y2="1436" stroke="rgba(148,163,184,0.18)" stroke-width="1.2"/>

    <!-- 1. TOP EDITORIAL HEADER (y: 108..264) -->
    <g id="v12-inc-header">
      <rect x="52" y="108" width="388" height="38" rx="19" fill="rgba(245,158,11,0.14)" stroke="rgba(245,158,11,0.58)" stroke-width="1.6"/>
      <circle cx="75" cy="127" r="5.5" fill="#f59e0b"/>
      <text x="92" y="134" fill="#fcd34d" font-size="20" class="th-label" letter-spacing="0.6">แผนผังวิศวกรรม • ระบบกำจัดกากอุตสาหกรรม</text>

      <text x="52" y="206" fill="#f8fafc" font-size="47" class="th-title">{title_esc}</text>
      <rect x="52" y="220" width="142" height="5" rx="2.5" fill="#f97316"/>
      <rect x="202" y="220" width="54" height="5" rx="2.5" fill="#38bdf8"/>

      <!-- 4-step editorial legend strip -->
      <g transform="translate(52, 242)">
        <rect x="0" y="0" width="228" height="34" rx="7" fill="rgba(15,23,42,0.86)" stroke="rgba(245,158,11,0.35)" stroke-width="1.2"/>
        <text x="14" y="23" fill="#fbbf24" font-size="18" class="th-label">① ป้อนกากระบบปิด</text>

        <rect x="242" y="0" width="234" height="34" rx="7" fill="rgba(15,23,42,0.86)" stroke="rgba(249,115,22,0.45)" stroke-width="1.2"/>
        <text x="256" y="23" fill="#fb923c" font-size="18" class="th-label">② เตาหมุนเผา {temp_fmt}°C</text>

        <rect x="490" y="0" width="234" height="34" rx="7" fill="rgba(15,23,42,0.86)" stroke="rgba(56,189,248,0.42)" stroke-width="1.2"/>
        <text x="504" y="23" fill="#7dd3fc" font-size="18" class="th-label">③ ฟอกควันเปียก</text>

        <rect x="738" y="0" width="238" height="34" rx="7" fill="rgba(15,23,42,0.86)" stroke="rgba(148,163,184,0.42)" stroke-width="1.2"/>
        <text x="752" y="23" fill="#e2e8f0" font-size="18" class="th-label">④ เถ้าส่งโรงปูน</text>
      </g>
    </g>

    <!-- 2. INDUSTRIAL FLOOR SLABS & STRUCTURAL SUPPORTS -->
    <g id="v12-inc-structure">
      <!-- Main industrial deck at y=932 -->
      <rect x="48" y="932" width="984" height="14" rx="3" fill="#1e293b" stroke="#334155" stroke-width="1.4"/>
      <!-- Lower basement conveyor floor at y=1326 -->
      <rect x="48" y="1326" width="984" height="12" rx="3" fill="#1e293b" stroke="#334155" stroke-width="1.4"/>

      <!-- Concrete ramp for waste truck (top-left) -->
      <polygon points="48,476 236,476 236,506 48,506" fill="#334155" stroke="#475569" stroke-width="1.5"/>
      <rect x="48" y="476" width="188" height="8" fill="url(#inc-hazard)"/>
      <!-- Ramp support pillars -->
      <rect x="74" y="506" width="22" height="426" fill="#151f31" stroke="#263348" stroke-width="1.2"/>
      <rect x="192" y="506" width="22" height="426" fill="#151f31" stroke="#263348" stroke-width="1.2"/>

      <!-- Rotary kiln steel support piers (trunnion pedestals) -->
      <polygon points="324,932 344,826 394,826 414,932" fill="#1e293b" stroke="#475569" stroke-width="1.6"/>
      <polygon points="528,932 548,856 598,856 618,932" fill="#1e293b" stroke="#475569" stroke-width="1.6"/>
      <!-- Trunnion support rollers under kiln -->
      <circle cx="369" cy="828" r="14" fill="#475569" stroke="#94a3b8" stroke-width="2"/>
      <circle cx="573" cy="858" r="14" fill="#475569" stroke="#94a3b8" stroke-width="2"/>
    </g>

    <!-- 3. STAGE 1: WASTE TRUCK + SEALED FEED HOPPER + FALLING PELLETS (.waste-drop) -->
    <g id="v12-inc-stage1">
      <!-- Industrial Waste Truck unloading hazardous big-bags -->
      <g id="v12-waste-truck">
        <!-- Chassis -->
        <rect x="64" y="438" width="154" height="16" rx="3" fill="#334155" stroke="#64748b" stroke-width="1.4"/>
        <!-- Truck Cab (left side facing left, backing up to hopper) -->
        <path d="M 66,438 L 66,396 Q 66,386 76,386 L 110,386 L 116,438 Z" fill="#cbd5e1" stroke="#475569" stroke-width="1.8"/>
        <polygon points="72,394 104,394 107,414 72,414" fill="#0f172a" stroke="#38bdf8" stroke-width="1.2"/>
        <rect x="64" y="424" width="10" height="8" rx="2" fill="#fbbf24"/>
        <!-- Hydraulic lift piston -->
        <line x1="158" y1="438" x2="184" y2="394" stroke="#94a3b8" stroke-width="5" stroke-linecap="round"/>
        <!-- Tilted Dump Bed unloading into hopper -->
        <g transform="translate(208, 434) rotate(24)">
          <polygon points="-92,-44 10,-44 16,-4 -92,-4" fill="#475569" stroke="#94a3b8" stroke-width="1.8"/>
          <rect x="-86" y="-38" width="82" height="14" rx="2" fill="#b45309"/>
          <!-- Marked hazardous big-bags tumbling out -->
          <rect x="-66" y="-62" width="32" height="24" rx="6" fill="#d97706" stroke="#451a03" stroke-width="1.6"/>
          <text x="-50" y="-46" text-anchor="middle" fill="#111827" font-size="11" class="th-label">พิษ</text>
          <rect x="-26" y="-66" width="34" height="26" rx="6" fill="#f59e0b" stroke="#451a03" stroke-width="1.6"/>
          <text x="-9" y="-49" text-anchor="middle" fill="#111827" font-size="11" class="th-label">กาก</text>
        </g>
        <!-- Truck Wheels -->
        <circle cx="92" cy="460" r="16" fill="#0f172a" stroke="#94a3b8" stroke-width="4"/>
        <circle cx="92" cy="460" r="6" fill="#cbd5e1"/>
        <circle cx="164" cy="460" r="16" fill="#0f172a" stroke="#94a3b8" stroke-width="4"/>
        <circle cx="164" cy="460" r="6" fill="#cbd5e1"/>
        <circle cx="202" cy="460" r="16" fill="#0f172a" stroke="#94a3b8" stroke-width="4"/>
        <circle cx="202" cy="460" r="6" fill="#cbd5e1"/>
      </g>

      <!-- Sealed Negative-Pressure Steel Feed Hopper (Cutaway) -->
      <g id="v12-feed-hopper">
        <!-- Outer steel funnel -->
        <polygon points="228,434 342,434 316,548 316,668 254,668 254,548" fill="url(#inc-steel-h)" stroke="#64748b" stroke-width="2.4"/>
        <!-- Inner dark cutaway cavity -->
        <polygon points="240,444 330,444 306,548 306,664 264,664 264,548" fill="#0b101b" stroke="#334155" stroke-width="1.4"/>
        <!-- Sealed airlock flap valve -->
        <line x1="258" y1="538" x2="284" y2="554" stroke="#f59e0b" stroke-width="4" stroke-linecap="round"/>
        <line x1="312" y1="538" x2="288" y2="554" stroke="#f59e0b" stroke-width="4" stroke-linecap="round"/>
        <circle cx="258" cy="538" r="4" fill="#e2e8f0"/>
        <circle cx="312" cy="538" r="4" fill="#e2e8f0"/>
        <!-- Negative pressure suction hood top bar -->
        <rect x="222" y="424" width="126" height="12" rx="3" fill="#475569" stroke="#94a3b8" stroke-width="1.4"/>
        <!-- Animated Falling Toxic Waste Pellets (.waste-drop) -->
        {waste_drops_svg}
      </g>
    </g>

    <!-- 4. STAGE 2: ANGLED ROTARY KILN CYLINDER + GEARS + PLASMA FLAMES -->
    <g id="v12-rotary-kiln-assembly">
      <!-- Angled kiln body (tilt +8.2 deg so waste tumbles left->right) -->
      <g transform="translate(476, 742) rotate(8.2)">
        <!-- Outer steel cylinder casing -->
        <rect x="-196" y="-76" width="392" height="152" rx="10" fill="url(#inc-steel-v)" stroke="#64748b" stroke-width="2.6"/>
        <!-- Cutaway combustion chamber core -->
        <rect x="-182" y="-62" width="364" height="124" rx="5" fill="url(#inc-kiln-core)" stroke="#9a3412" stroke-width="1.8"/>

        <!-- Refractory Firebrick Cutaway Lining (top & bottom inner walls) -->
        <g id="v12-firebricks">
          {firebricks_svg}
        </g>

        <!-- Glowing Combustion Flames (.kiln-flame) clipped cleanly inside kiln core -->
        <g clip-path="url(#inc-kiln-clip)" filter="url(#inc-fire-glow)">
          <!-- Tumbling burning waste bed along bottom refractory wall -->
          <path d="M -180,48 Q -120,26 -60,38 Q 10,20 85,36 Q 145,28 182,48 L 182,52 L -180,52 Z" fill="#9a3412" opacity="0.92"/>
          <!-- Primary flame jet from left burner -->
          <path class="kiln-flame" data-idx="0"
                d="M -178,4 C -130,-42 -60,-34 15,-14 C 65,-2 115,-22 162,-4 C 110,24 55,14 -12,26 C -80,38 -135,28 -178,4 Z"
                fill="url(#inc-flame-outer)" opacity="0.92"/>
          <path class="kiln-flame" data-idx="1"
                d="M -172,2 C -120,-24 -52,-18 10,-4 C 55,6 98,-8 134,4 C 86,20 35,12 -24,18 C -85,24 -132,16 -172,2 Z"
                fill="url(#inc-flame-inner)" opacity="0.95"/>
          <!-- Secondary swirling plasma tongues -->
          <path class="kiln-flame" data-idx="2"
                d="M -95,-4 C -45,-44 32,-40 96,-14 C 132,0 162,-12 180,2 C 138,30 78,24 18,34 C -44,44 -74,20 -95,-4 Z"
                fill="url(#inc-flame-outer)" opacity="0.80"/>
          <path class="kiln-flame" data-idx="3"
                d="M -42,8 C 6,-22 68,-26 122,-6 C 148,4 166,0 176,10 C 134,26 78,20 24,26 C -14,30 -32,20 -42,8 Z"
                fill="url(#inc-flame-inner)" opacity="0.88"/>

          <!-- Floating hot plasma sparks inside chamber -->
          <circle class="kiln-ember" cx="-90" cy="-14" r="3.5" fill="#fef08a"/>
          <circle class="kiln-ember" cx="-20" cy="12" r="4.0" fill="#fde047"/>
          <circle class="kiln-ember" cx="45" cy="-18" r="3.2" fill="#fed7aa"/>
          <circle class="kiln-ember" cx="110" cy="8" r="3.8" fill="#fef08a"/>
          <circle class="kiln-ember" cx="148" cy="-10" r="3.0" fill="#fde047"/>
        </g>

        <!-- Burner nozzle at left inlet -->
        <rect x="-208" y="-14" width="32" height="28" rx="4" fill="#475569" stroke="#cbd5e1" stroke-width="1.8"/>
        <circle cx="-186" cy="0" r="6" fill="#fb923c"/>

        <!-- Riding Steel Tire Bands wrapping the kiln -->
        <rect x="-126" y="-82" width="22" height="164" rx="3" fill="#64748b" stroke="#cbd5e1" stroke-width="1.8"/>
        <rect x="82" y="-82" width="22" height="164" rx="3" fill="#64748b" stroke="#cbd5e1" stroke-width="1.8"/>

        <!-- Rotating External Drive Gear Rings (.kiln-gear) — mounted visibly on kiln drive shaft -->
        <g transform="translate(-115, 0)">
          <g class="kiln-gear" data-dir="1">
            <polygon points="{gear_1_pts}" fill="#94a3b8" stroke="#0f172a" stroke-width="1.8"/>
            <circle cx="0" cy="0" r="14" fill="#1e293b" stroke="#f59e0b" stroke-width="2.2"/>
            <line x1="-11" y1="0" x2="11" y2="0" stroke="#fbbf24" stroke-width="2.4"/>
            <line x1="0" y1="-11" x2="0" y2="11" stroke="#fbbf24" stroke-width="2.4"/>
            <circle cx="0" cy="0" r="4.5" fill="#f8fafc"/>
          </g>
        </g>
        <g transform="translate(93, 0)">
          <g class="kiln-gear" data-dir="1">
            <polygon points="{gear_2_pts}" fill="#94a3b8" stroke="#0f172a" stroke-width="1.8"/>
            <circle cx="0" cy="0" r="14" fill="#1e293b" stroke="#f59e0b" stroke-width="2.2"/>
            <line x1="-11" y1="0" x2="11" y2="0" stroke="#fbbf24" stroke-width="2.4"/>
            <line x1="0" y1="-11" x2="0" y2="11" stroke="#fbbf24" stroke-width="2.4"/>
            <circle cx="0" cy="0" r="4.5" fill="#f8fafc"/>
          </g>
        </g>
        <!-- Meshing counter-rotating drive pinion below first gear -->
        <g transform="translate(-115, 58)">
          <g class="kiln-gear" data-dir="-1">
            <polygon points="{pinion_pts}" fill="#f59e0b" stroke="#451a03" stroke-width="1.6"/>
            <circle cx="0" cy="0" r="6" fill="#0f172a" stroke="#fef3c7" stroke-width="1.5"/>
          </g>
        </g>
      </g>
    </g>

    <!-- 5. LIVE TEMPERATURE GAUGE PANEL (#v12-temp-val & #v12-temp-bar) -->
    <g id="v12-temp-gauge">
      <!-- Probe line down into rotary kiln core -->
      <path class="callout-line" d="M 526,502 L 526,645 L 496,685" fill="none" stroke="#f97316" stroke-width="2.4" stroke-dasharray="8 6"/>
      <circle class="callout-dot" cx="496" cy="685" r="7" fill="#fb923c" stroke="#fff7ed" stroke-width="2.4"/>

      <!-- Instrument housing -->
      <rect x="394" y="304" width="294" height="198" rx="16" fill="rgba(11,17,30,0.94)" stroke="#f97316" stroke-width="2"/>
      <rect x="394" y="304" width="294" height="38" rx="16" fill="rgba(249,115,22,0.16)"/>
      <circle cx="416" cy="323" r="5" fill="#ef4444"/>
      <text x="430" y="330" fill="#fdba74" font-size="19" class="th-label">อุณหภูมิห้องเผาไหม้ (สด)</text>

      <!-- Live Numeric Counter (#v12-temp-val) -->
      <text id="v12-temp-val" x="541" y="398" text-anchor="middle" fill="#fff7ed" font-size="56" class="mono-num">25°C</text>

      <!-- Thermometer Scale + Rising Mercury Bar (#v12-temp-bar) -->
      <rect x="424" y="424" width="236" height="22" rx="11" fill="#1e293b" stroke="#475569" stroke-width="1.5"/>
      <g clip-path="url(#inc-tempbar-clip)">
        <rect id="v12-temp-bar" x="424" y="424" width="12" height="22" rx="11" fill="url(#inc-mercury-grad)"/>
      </g>
      <!-- Calibrated tick marks -->
      <text x="424" y="464" fill="#94a3b8" font-size="14" class="mono-num">25°C</text>
      <text x="542" y="464" text-anchor="middle" fill="#fbbf24" font-size="14" class="mono-num">{target_temp_int // 2:,}°C</text>
      <text x="660" y="464" text-anchor="end" fill="#fb923c" font-size="14" class="mono-num">{temp_fmt}°C</text>

      <text x="541" y="489" text-anchor="middle" fill="#cbd5e1" font-size="14" class="th-sub">สลายไดออกซิน 99.99% (คงค้าง ≥ 2 วินาที)</text>
    </g>

    <!-- 6. STAGE 3: SECONDARY COMBUSTION + WET CHLORINE SCRUBBER + SMOKESTACK -->
    <g id="v12-inc-stage3">
      <!-- Secondary Combustion Chamber (vertical afterburner x: 668..754, y: 558..932) -->
      <rect x="668" y="558" width="84" height="374" rx="10" fill="url(#inc-steel-h)" stroke="#64748b" stroke-width="2.2"/>
      <rect x="680" y="574" width="60" height="320" rx="6" fill="#2c0b06" stroke="#9a3412" stroke-width="1.5"/>
      <!-- Rising secondary combustion heat ribbons -->
      <path class="kiln-flame" data-idx="4" d="M 710,876 Q 690,810 712,750 Q 730,692 708,608" fill="none" stroke="#f97316" stroke-width="10" stroke-linecap="round" opacity="0.86" filter="url(#inc-fire-glow)"/>
      <path class="kiln-flame" data-idx="5" d="M 710,872 Q 722,806 706,748 Q 694,690 712,618" fill="none" stroke="#fde047" stroke-width="4.5" stroke-linecap="round" opacity="0.92"/>
      <!-- Secondary burner port -->
      <rect x="650" y="654" width="24" height="18" rx="3" fill="#475569" stroke="#cbd5e1" stroke-width="1.4"/>

      <!-- Overhead crossover gas duct from Secondary Chamber -> Scrubber Tower -->
      <path d="M 710,558 L 710,492 Q 710,472 730,472 L 822,472 Q 842,472 842,492 L 842,516"
            fill="none" stroke="#334155" stroke-width="34" stroke-linejoin="round"/>
      <path d="M 710,558 L 710,492 Q 710,472 730,472 L 822,472 Q 842,472 842,492 L 842,516"
            fill="none" stroke="#fb923c" stroke-width="4" stroke-dasharray="12 10" class="gas-flow-line"/>

      <!-- Clean unobstructed label pill above crossover arch -->
      <rect x="708" y="420" width="144" height="30" rx="7" fill="rgba(10,16,28,0.92)" stroke="rgba(251,146,60,0.62)" stroke-width="1.4"/>
      <text x="780" y="440" text-anchor="middle" fill="#fdba74" font-size="16" class="th-label">ห้องเผาซ้ำ {temp_fmt}°C</text>

      <!-- Wet Chlorine Scrubber Tower (x: 782..902, y: 516..932) -->
      <rect x="782" y="516" width="120" height="416" rx="12" fill="url(#inc-steel-h)" stroke="#38bdf8" stroke-width="2.2"/>
      <!-- Translucent cutaway glass window -->
      <rect x="794" y="542" width="96" height="332" rx="6" fill="#081a2c" stroke="#0284c7" stroke-width="1.5"/>
      <!-- Alkaline neutralizing bath + animated rising bubbles (.scrub-bubble) -->
      <g clip-path="url(#inc-scrubber-clip)">
        <rect x="794" y="620" width="96" height="256" fill="url(#inc-scrubber-liq)"/>
        <!-- Downward alkaline spray nozzles at top of scrubber -->
        <line x1="794" y1="564" x2="890" y2="564" stroke="#7dd3fc" stroke-width="3"/>
        <path d="M 814,566 L 802,616 M 814,566 L 824,616 M 842,566 L 832,616 M 842,566 L 852,616 M 870,566 L 860,616 M 870,566 L 882,616"
              stroke="rgba(125,211,252,0.52)" stroke-width="1.8" stroke-dasharray="4 4"/>
        <!-- Liquid surface wave -->
        <path d="M 792,620 Q 818,612 842,620 T 892,620" fill="none" stroke="#bae6fd" stroke-width="2.4"/>
        <!-- Animated rising neutralizing bubbles -->
        {bubbles_svg}
      </g>
      <!-- Chemical formula tag on scrubber -->
      <rect x="798" y="886" width="88" height="28" rx="6" fill="rgba(14,116,144,0.45)" stroke="#38bdf8" stroke-width="1.2"/>
      <text x="842" y="905" text-anchor="middle" fill="#e0f2fe" font-size="14" class="th-label">ด่างดักคลอรีน</text>

      <!-- Clean gas outlet pipe from Scrubber -> Tall Smokestack -->
      <path d="M 902,576 L 948,576" fill="none" stroke="#334155" stroke-width="26"/>
      <path d="M 902,576 L 948,576" fill="none" stroke="#38bdf8" stroke-width="3.5" stroke-dasharray="8 8" class="gas-flow-line"/>

      <!-- Tall Industrial Smokestack (x: 942..1002, y: 360..932) -->
      <polygon points="942,932 950,360 994,360 1002,932" fill="url(#inc-steel-h)" stroke="#94a3b8" stroke-width="2"/>
      <!-- Red & White Aviation Safety Bands -->
      <polygon points="949,382 995,382 995.6,406 948.4,406" fill="#dc2626"/>
      <polygon points="948.4,406 995.6,406 996.2,430 947.8,430" fill="#f8fafc"/>
      <polygon points="947.8,430 996.2,430 996.8,454 947.2,454" fill="#dc2626"/>
      <!-- CEMS Emissions Sensor Box -->
      <rect x="912" y="690" width="56" height="46" rx="6" fill="#0f172a" stroke="#2dd4bf" stroke-width="1.8"/>
      <circle cx="940" cy="706" r="4.5" fill="#2dd4bf"/>
      <text x="940" y="726" text-anchor="middle" fill="#99f6e4" font-size="12.5" class="th-label">ตรวจวัด</text>

      <!-- Glowing Clean Exhaust Plume exiting Smokestack -->
      <g id="v12-clean-plume" filter="url(#inc-clean-glow)">
        <circle class="exhaust-plume" data-idx="0" cx="972" cy="340" r="24" fill="url(#inc-plume-grad)"/>
        <circle class="exhaust-plume" data-idx="1" cx="984" cy="314" r="32" fill="url(#inc-plume-grad)"/>
        <circle class="exhaust-plume" data-idx="2" cx="1002" cy="286" r="40" fill="url(#inc-plume-grad)"/>
        <circle class="exhaust-plume" data-idx="3" cx="1024" cy="256" r="46" fill="url(#inc-plume-grad)"/>
        <circle class="exhaust-plume" data-idx="4" cx="964" cy="322" r="20" fill="url(#inc-plume-grad)"/>
      </g>
    </g>

    <!-- 7. STAGE 4: BOTTOM ASH CONVEYOR + SLAG PELLETS (.ash-pellet) -> CEMENT PLANT -->
    <g id="v12-inc-stage4">
      <!-- Vertical Quench & Slag Discharge Chute below Rotary Kiln exit -->
      <polygon points="622,846 668,846 678,1134 632,1134" fill="url(#inc-steel-h)" stroke="#64748b" stroke-width="2"/>
      <rect x="634" y="948" width="32" height="176" fill="#0f172a" stroke="#334155" stroke-width="1.2"/>
      <!-- Cooled slag dropping onto belt -->
      <circle cx="650" cy="996" r="6" fill="#94a3b8"/>
      <circle cx="646" cy="1038" r="5" fill="#cbd5e1"/>
      <circle cx="654" cy="1082" r="6" fill="#94a3b8"/>

      <!-- Bottom Ash Conveyor Belt (moves slag right -> left into Cement Plant) -->
      <g id="v12-ash-conveyor">
        <!-- Support trestles -->
        <line x1="422" y1="1174" x2="404" y2="1326" stroke="#334155" stroke-width="6"/>
        <line x1="538" y1="1174" x2="538" y2="1326" stroke="#334155" stroke-width="6"/>
        <line x1="654" y1="1174" x2="672" y2="1326" stroke="#334155" stroke-width="6"/>
        <!-- Belt frame -->
        <rect x="372" y="1142" width="326" height="32" rx="16" fill="#1e293b" stroke="#64748b" stroke-width="2.4"/>
        <!-- Animated Belt Surface Dashed Treads -->
        <line x1="388" y1="1143" x2="682" y2="1143" stroke="#94a3b8" stroke-width="3" stroke-dasharray="14 10" class="belt-tread"/>
        <!-- Rotating Conveyor Rollers -->
        {conveyor_rollers_svg}
        <!-- Animated Neutralized Slag Pellets (.ash-pellet) -->
        {ash_pellets_svg}
        <!-- Direction arrows underneath conveyor -->
        <path d="M 610,1202 L 460,1202 M 474,1192 L 458,1202 L 474,1212" fill="none" stroke="#38bdf8" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>
        <text x="536" y="1234" text-anchor="middle" fill="#cbd5e1" font-size="19" class="th-label">สายพานลำเลียงเถ้าหนักไร้พิษ</text>
      </g>

      <!-- Cement Plant Silhouette (bottom-left x: 64..372, y: 1036..1326) -->
      <g id="v12-cement-plant">
        <!-- Main factory silhouette body -->
        <rect x="82" y="1186" width="278" height="140" fill="#172133" stroke="#475569" stroke-width="2"/>
        <!-- Twin Cement Silos -->
        <rect x="96" y="1068" width="66" height="258" rx="6" fill="#1e293b" stroke="#64748b" stroke-width="2"/>
        <rect x="174" y="1068" width="66" height="258" rx="6" fill="#1e293b" stroke="#64748b" stroke-width="2"/>
        <!-- Silo dome roofs -->
        <path d="M 96,1068 Q 129,1044 162,1068 Z" fill="#334155" stroke="#64748b" stroke-width="1.8"/>
        <path d="M 174,1068 Q 207,1044 240,1068 Z" fill="#334155" stroke="#64748b" stroke-width="1.8"/>
        <!-- Preheater Tower & Intake Hopper receiving conveyor -->
        <rect x="254" y="1096" width="92" height="230" fill="#1a2538" stroke="#64748b" stroke-width="2"/>
        <polygon points="346,1132 376,1120 376,1176 346,1164" fill="#334155" stroke="#64748b" stroke-width="1.8"/>
        <!-- Factory lit industrial windows -->
        <rect x="270" y="1120" width="22" height="14" rx="2" fill="#38bdf8" opacity="0.65"/>
        <rect x="304" y="1120" width="22" height="14" rx="2" fill="#38bdf8" opacity="0.65"/>
        <rect x="270" y="1152" width="22" height="14" rx="2" fill="#fbbf24" opacity="0.65"/>
        <rect x="304" y="1152" width="22" height="14" rx="2" fill="#fbbf24" opacity="0.65"/>
        <!-- Cement Plant Iconic Label Badge -->
        <rect x="68" y="1256" width="328" height="54" rx="10" fill="rgba(15,23,42,0.96)" stroke="#2dd4bf" stroke-width="2.2"/>
        <circle cx="92" cy="1283" r="6" fill="#2dd4bf"/>
        <text x="108" y="1290" fill="#f0fdfa" font-size="22" class="th-label">ส่งเถ้าเข้าโรงปูน (ไม่ฝังกลบ)</text>
      </g>
    </g>

    <!-- 8. CLEAN THAI TECHNICAL CALLOUT LEADER LINES & EDITORIAL CARDS -->
    <g id="v12-inc-callouts">
      <!-- Callout 1: Sealed Hopper (left) -->
      <path class="callout-line" d="M 156,574 L 222,574 L 254,554" fill="none" stroke="#fbbf24" stroke-width="2.2" stroke-dasharray="7 5"/>
      <circle class="callout-dot" cx="254" cy="554" r="6" fill="#fbbf24" stroke="#0f172a" stroke-width="2"/>
      <rect x="52" y="544" width="194" height="74" rx="10" fill="rgba(10,16,28,0.93)" stroke="rgba(251,191,36,0.62)" stroke-width="1.6"/>
      <text x="66" y="575" fill="#fde68a" font-size="19" class="th-label">① ช่องป้อนปิดสนิท</text>
      <text x="66" y="602" fill="#cbd5e1" font-size="15.5" class="th-sub">คุมความดันลบกันกลิ่นรั่ว</text>

      <!-- Callout 2: Rotary Kiln (below left of kiln) -->
      <path class="callout-line" d="M 278,890 L 348,890 L 408,816" fill="none" stroke="#f97316" stroke-width="2.2" stroke-dasharray="7 5"/>
      <circle class="callout-dot" cx="408" cy="816" r="6" fill="#f97316" stroke="#0f172a" stroke-width="2"/>
      <rect x="52" y="852" width="246" height="72" rx="10" fill="rgba(10,16,28,0.93)" stroke="rgba(249,115,22,0.65)" stroke-width="1.6"/>
      <text x="66" y="882" fill="#fdba74" font-size="19" class="th-label">② เตาเผาหมุนทรงกระบอก</text>
      <text x="66" y="908" fill="#cbd5e1" font-size="15.5" class="th-sub">อิฐทนไฟหมุนคลุกเผา {temp_fmt}°C</text>

      <!-- Callout 3: Clean Exhaust Plume (top right) -->
      <path class="callout-line" d="M 934,352 L 948,352" fill="none" stroke="#38bdf8" stroke-width="2.2" stroke-dasharray="7 5"/>
      <circle class="callout-dot" cx="950" cy="352" r="6" fill="#38bdf8" stroke="#0f172a" stroke-width="2"/>
      <rect x="700" y="314" width="234" height="72" rx="10" fill="rgba(10,16,28,0.93)" stroke="rgba(56,189,248,0.65)" stroke-width="1.6"/>
      <text x="714" y="344" fill="#bae6fd" font-size="19" class="th-label">ไอน้ำสะอาดผ่านเกณฑ์</text>
      <text x="714" y="370" fill="#cbd5e1" font-size="15" class="th-sub">ตรวจวัดมลพิษปลายปล่อง 24 ชม.</text>

      <!-- Callout 4: Wet Scrubber Tower (bottom right) -->
      <path class="callout-line" d="M 842,980 L 842,928" fill="none" stroke="#38bdf8" stroke-width="2.2" stroke-dasharray="7 5"/>
      <circle class="callout-dot" cx="842" cy="924" r="6" fill="#38bdf8" stroke="#0f172a" stroke-width="2"/>
      <rect x="716" y="980" width="310" height="84" rx="10" fill="rgba(10,16,28,0.93)" stroke="rgba(56,189,248,0.62)" stroke-width="1.6"/>
      <text x="732" y="1012" fill="#7dd3fc" font-size="20" class="th-label">③ หอฟอกก๊าซคลอรีนเปียก</text>
      <text x="732" y="1040" fill="#cbd5e1" font-size="16" class="th-sub">พ่นสารละลายด่างดักกรด-โลหะหนัก</text>

      <!-- Callout 5: Quenched Neutralized Slag (bottom right lower) -->
      <path class="callout-line" d="M 730,1154 L 686,1154" fill="none" stroke="#2dd4bf" stroke-width="2.2" stroke-dasharray="7 5"/>
      <circle class="callout-dot" cx="682" cy="1154" r="6" fill="#2dd4bf" stroke="#0f172a" stroke-width="2"/>
      <rect x="724" y="1116" width="302" height="84" rx="10" fill="rgba(10,16,28,0.93)" stroke="rgba(45,212,191,0.58)" stroke-width="1.6"/>
      <text x="740" y="1148" fill="#99f6e4" font-size="20" class="th-label">④ กากเถ้าหลอมไร้มลพิษ</text>
      <text x="740" y="1176" fill="#cbd5e1" font-size="16" class="th-sub">แปรรูปเป็นวัตถุดิบผสมปูนซีเมนต์</text>
    </g>

    <!-- 9. EDITORIAL FOOTER BAR (Safely above y=1460 subtitle zone!) -->
    <g id="v12-inc-footer">
      <text x="52" y="1408" fill="#94a3b8" font-size="18" class="th-sub">ระบบเตาเผากากอุตสาหกรรมแบบหมุนความร้อนสูง • ปราศจากการฝังกลบสารพิษตกค้าง</text>
      <text x="1028" y="1408" text-anchor="end" fill="#64748b" font-size="16" class="mono-num">แผนภาพผ่าตัดวิศวกรรม • 30 เฟรม/วิ</text>
    </g>
  </svg>
</div>"""

    auto_block = (
        f'\n  if (typeof tl !== "undefined" && tl && typeof tl.to === "function") {{\n'
        f'    window.animateIncineratorCutaway(tl, {start_sec:.3f}, {duration_sec:.3f});\n'
        f'  }}'
        if auto_attach
        else ""
    )

    gsap_js = f"""(function() {{
  const TARGET_TEMP = {target_temp_int};
  window.animateIncineratorCutaway = function(timeline, startTime, duration) {{
    const s = typeof startTime === "number" ? startTime : {start_sec:.3f};
    const d = typeof duration === "number" ? duration : {duration_sec:.3f};
    const root = "#v12-incinerator-cutaway";

    // 1. Editorial header & callout leader lines draw-in
    timeline.fromTo(root + " #v12-inc-header",
      {{ opacity: 0, y: -24 }},
      {{ opacity: 1, y: 0, duration: 0.45, ease: "power3.out", immediateRender: false }},
      s + 0.04
    );
    document.querySelectorAll(root + " .callout-line").forEach((line, idx) => {{
      const len = typeof line.getTotalLength === "function" ? Math.ceil(line.getTotalLength()) : 220;
      timeline.fromTo(line,
        {{ strokeDasharray: len, strokeDashoffset: len, opacity: 0.2 }},
        {{ strokeDashoffset: 0, opacity: 1, duration: 0.55, ease: "power2.out", immediateRender: false }},
        s + 0.18 + idx * 0.11
      );
    }});

    // 2. Falling toxic waste pellets (.waste-drop) dropping down hopper chute into kiln
    const dropCycle = 0.95;
    const dropRepeats = Math.max(2, Math.ceil(d / dropCycle));
    document.querySelectorAll(root + " .waste-drop").forEach((pellet, idx) => {{
      const delay = parseFloat(pellet.getAttribute("data-delay") || (idx * 0.12));
      const driftX = ((idx % 3) - 1) * 10;
      timeline.fromTo(pellet,
        {{ y: 0, x: 0, opacity: 0, rotation: 0 }},
        {{
          y: 195,
          x: driftX,
          opacity: 1,
          rotation: idx % 2 === 0 ? 140 : -140,
          duration: dropCycle,
          repeat: dropRepeats,
          ease: "power1.in",
          immediateRender: false
        }},
        s + (delay % dropCycle)
      );
    }});

    // 3. Rotating Rotary Kiln Gear Rings (.kiln-gear) — continuous mechanical drive
    document.querySelectorAll(root + " .kiln-gear").forEach((gear) => {{
      const dir = parseFloat(gear.getAttribute("data-dir") || "1");
      timeline.to(gear, {{
        rotation: dir * 360 * Math.max(1, d / 2.2),
        transformOrigin: "50% 50%",
        duration: d,
        ease: "none"
      }}, s);
    }});

    // 4. Plasma-orange combustion flames (.kiln-flame) pulsing & surging
    const flameCycle = 0.24;
    const flameRepeats = Math.max(6, Math.ceil(d / flameCycle));
    document.querySelectorAll(root + " .kiln-flame").forEach((fl, idx) => {{
      timeline.to(fl, {{
        scaleX: idx % 2 === 0 ? 1.09 : 0.93,
        scaleY: idx % 2 === 0 ? 1.14 : 0.88,
        opacity: idx % 2 === 0 ? 1.0 : 0.78,
        transformOrigin: "10% 50%",
        duration: flameCycle,
        repeat: flameRepeats,
        yoyo: true,
        ease: "sine.inOut"
      }}, s + idx * 0.05);
    }});
    document.querySelectorAll(root + " .kiln-ember").forEach((em, idx) => {{
      timeline.fromTo(em,
        {{ x: -40, opacity: 0 }},
        {{ x: 110, y: (idx % 2 === 0 ? -14 : 12), opacity: 0.95, duration: 0.75, repeat: Math.max(3, Math.ceil(d / 0.75)), ease: "none", immediateRender: false }},
        s + idx * 0.14
      );
    }});

    // 5. Live Temperature Gauge (#v12-temp-val: 25°C -> TARGET_TEMP°C + rising mercury bar #v12-temp-bar)
    const tempValEl = document.querySelector(root + " #v12-temp-val");
    const tempObj = {{ v: 25 }};
    const rampDur = Math.min(2.2, Math.max(1.1, d * 0.52));
    if (tempValEl) {{
      timeline.to(tempObj, {{
        v: TARGET_TEMP,
        duration: rampDur,
        ease: "power2.out",
        onUpdate: () => {{
          tempValEl.textContent = Math.round(tempObj.v).toLocaleString("en-US") + "°C";
        }}
      }}, s + 0.25);
    }}
    timeline.fromTo(root + " #v12-temp-bar",
      {{ attr: {{ width: 10 }} }},
      {{ attr: {{ width: 236 }}, duration: rampDur, ease: "power2.out", immediateRender: false }},
      s + 0.25
    );

    // 6. Wet Chlorine Scrubber rising neutralizing bubbles (.scrub-bubble)
    const scrubCycle = 1.35;
    const scrubRepeats = Math.max(2, Math.ceil(d / scrubCycle));
    document.querySelectorAll(root + " .scrub-bubble").forEach((bub, idx) => {{
      const delay = parseFloat(bub.getAttribute("data-delay") || (idx * 0.15));
      timeline.fromTo(bub,
        {{ y: 0, x: 0, opacity: 0.25, scale: 0.75 }},
        {{
          y: -235,
          x: (idx % 2 === 0 ? 7 : -7),
          opacity: 0.95,
          scale: 1.12,
          duration: scrubCycle,
          repeat: scrubRepeats,
          ease: "sine.out",
          immediateRender: false
        }},
        s + (delay % scrubCycle)
      );
    }});

    // 7. Glowing clean exhaust plume drifting out of tall smokestack
    document.querySelectorAll(root + " .exhaust-plume").forEach((puff, idx) => {{
      timeline.fromTo(puff,
        {{ x: 0, y: 0, scale: 0.72, opacity: 0.35 }},
        {{
          x: 24 + idx * 7,
          y: -36 - idx * 8,
          scale: 1.28,
          opacity: 0.88,
          duration: 1.6,
          repeat: Math.max(2, Math.ceil(d / 1.6)),
          ease: "sine.out",
          immediateRender: false
        }},
        s + idx * 0.22
      );
    }});

    // 8. Bottom Ash Conveyor moving neutralized slag pellets (.ash-pellet) -> Cement Plant
    const ashCycle = 2.1;
    const ashRepeats = Math.max(2, Math.ceil(d / ashCycle));
    document.querySelectorAll(root + " .ash-pellet").forEach((pel, idx) => {{
      const phase = (idx / 9.0) * ashCycle;
      timeline.fromTo(pel,
        {{ x: 0, opacity: 0.95 }},
        {{
          x: -292,
          opacity: 1,
          duration: ashCycle,
          repeat: ashRepeats,
          ease: "none",
          immediateRender: false
        }},
        s + phase
      );
    }});
    document.querySelectorAll(root + " .conveyor-roller").forEach((roller) => {{
      const cx = roller.getAttribute("data-cx") || "500";
      const cy = roller.getAttribute("data-cy") || "1158";
      timeline.to(roller, {{
        rotation: -360 * Math.max(2, d / 1.1),
        svgOrigin: cx + " " + cy,
        duration: d,
        ease: "none"
      }}, s);
    }});
    timeline.to(root + " .gas-flow-line", {{
      strokeDashoffset: -180,
      duration: d,
      ease: "none"
    }}, s);
    timeline.to(root + " .belt-tread", {{
      strokeDashoffset: 220,
      duration: d,
      ease: "none"
    }}, s);
  }};{auto_block}
}})();"""

    return {
        "html": markup,
        "gsap_js": gsap_js,
        "meta": {
            "cutaway_id": "v12-incinerator-cutaway",
            "title_th": title_th,
            "target_temp": target_temp_int,
            "resolution": "1080x1920",
            "animated_selectors": [
                ".waste-drop",
                ".kiln-gear",
                ".kiln-flame",
                "#v12-temp-val",
                "#v12-temp-bar",
                ".scrub-bubble",
                ".exhaust-plume",
                ".ash-pellet",
                ".callout-line",
            ],
        },
    }


def build_borehole_aquifer_cutaway_svg(
    depth_m: int = 50,
    limit_val: float = 0.010,
    found_val: float = 0.025,
    title_th: str | None = None,
    start_sec: float = 0.0,
    duration_sec: float = 5.0,
    auto_attach: bool = True,
) -> dict[str, Any]:
    """
    Build a crisp 1080x1920 Vox / Johnny Harris / Kurzgesagt-level animated geological cutaway:
    Northern Thai hills, rural school + elevated water tank, orange arsenic-contaminated river,
    stratified clay/gravel/fractured bedrock layers, glowing orange arsenic plumes (`.plume-path`)
    seeping into a deep blue aquifer, 6-inch steel borehole plunging to `-{depth_m} ม.` with upward
    pumped water bubbles (`.pump-dot`), live side depth ruler, and contamination meter.

    Returns:
        dict with keys "html", "gsap_js", and "meta".
    """
    depth_int = max(10, int(depth_m))
    ratio = found_val / max(1e-6, limit_val)
    ratio_str = f"{ratio:.1f}".rstrip("0").rstrip(".")
    limit_str = f"{limit_val:.3f}"
    found_str = f"{found_val:.3f}"
    resolved_title = title_th or f"เจาะบาดาลลึก {depth_int} เมตร ยังเจอสารหนู!"
    title_esc = _esc(resolved_title)

    # Dynamic vertical depth ruler ticks (y: 500 = 0 ม., y: 1180 = -{depth_int} ม.)
    y_top_ground = 500.0
    y_bot_borehole = 1180.0
    ruler_ticks = []
    for step_idx in range(6):
        frac = step_idx / 5.0
        ty = y_top_ground + frac * (y_bot_borehole - y_top_ground)
        d_label = int(round(frac * depth_int))
        lbl = "0 ม." if d_label == 0 else f"-{d_label} ม."
        ruler_ticks.append(
            f'<line x1="96" y1="{ty:.1f}" x2="118" y2="{ty:.1f}" stroke="#cbd5e1" stroke-width="2.2"/>'
            f'<text x="88" y="{ty + 6:.1f}" text-anchor="end" fill="{("#38bdf8" if step_idx == 5 else "#cbd5e1")}" '
            f'font-size="18" class="mono-num">{lbl}</text>'
        )
        if step_idx < 5:
            mid_y = ty + 0.5 * (y_bot_borehole - y_top_ground) / 5.0
            ruler_ticks.append(
                f'<line x1="104" y1="{mid_y:.1f}" x2="118" y2="{mid_y:.1f}" stroke="#64748b" stroke-width="1.4"/>'
            )
    ruler_ticks_svg = "\n      ".join(ruler_ticks)

    # Gravel pebbles scattered in the sand & gravel stratum (y: 670..835)
    pebble_coords = [
        (165, 700, 6), (215, 738, 8), (275, 692, 5), (330, 760, 7), (395, 712, 6),
        (455, 785, 8), (585, 710, 6), (635, 765, 7), (705, 725, 6), (765, 790, 8),
        (835, 715, 6), (905, 768, 7), (965, 710, 6), (240, 808, 7), (360, 818, 6),
        (600, 812, 5), (875, 815, 8), (190, 775, 5), (470, 695, 5), (945, 805, 6),
    ]
    pebbles_svg = "\n      ".join(
        f'<ellipse cx="{px}" cy="{py}" rx="{pr}" ry="{pr*0.62:.1f}" fill="#786145" opacity="0.58"/>'
        for px, py, pr in pebble_coords
    )

    # 6-inch steel borehole pipe flanged joints every ~115px
    pipe_joints_svg = "\n      ".join(
        f'<rect x="502" y="{jy}" width="40" height="8" rx="2" fill="#94a3b8" stroke="#1e293b" stroke-width="1.4"/>'
        for jy in (595, 715, 835, 955, 1075)
    )

    # Borehole slotted intake screen at bottom (-45m to -50m, y: 1110..1182)
    screen_slots_svg = "\n      ".join(
        f'<line x1="510" y1="{sy}" x2="534" y2="{sy}" stroke="#0b2948" stroke-width="3"/>'
        for sy in range(1116, 1178, 8)
    )

    # Upward pumped water bubbles (.pump-dot) rising inside 6-inch pipe from -50m -> surface water tank
    pump_dots_svg = "\n      ".join(
        f'<circle class="pump-dot" data-idx="{i}" cx="{522 + ((i % 3) - 1) * 4}" cy="1164" r="{4.5 + (i % 2) * 1.4:.1f}" '
        f'fill="{("#fb923c" if i % 3 == 0 else "#7dd3fc")}" stroke="#fff7ed" stroke-width="1.2"/>'
        for i in range(12)
    )

    # Contamination bar geometry: bar width 610px (x: 82..692)
    # Safe limit marker at 32% of bar (limit_val), found_val bar fills proportionally (clamped 45%..96%)
    safe_x_pct = 0.32
    found_fill_pct = min(0.96, max(0.38, safe_x_pct * ratio))
    safe_marker_x = 82 + 610 * safe_x_pct
    found_bar_w = int(round(610 * found_fill_pct))

    markup = f"""<div id="v12-borehole-cutaway" class="v12-cutaway-stage" style="position:relative;width:1080px;height:1920px;overflow:hidden;background:#070c16;font-family:'Noto Sans Thai','Sarabun',sans-serif;">
  <style>
    #v12-borehole-cutaway svg {{ display:block; width:1080px; height:1920px; }}
    #v12-borehole-cutaway .th-title {{ font-family:'Noto Sans Thai','Sarabun',sans-serif; font-weight:900; }}
    #v12-borehole-cutaway .th-label {{ font-family:'Noto Sans Thai','Sarabun',sans-serif; font-weight:800; }}
    #v12-borehole-cutaway .th-sub {{ font-family:'Noto Sans Thai','Sarabun',sans-serif; font-weight:500; }}
    #v12-borehole-cutaway .mono-num {{ font-family:'JetBrains Mono','Noto Sans Thai',monospace; font-weight:800; }}
  </style>
  <svg id="v12-borehole-svg" viewBox="0 0 1080 1920" width="1080" height="1920" xmlns="http://www.w3.org/2000/svg">
    <defs>
      <!-- Deep investigative twilight sky -->
      <linearGradient id="bh-sky" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#070c16"/>
        <stop offset="55%" stop-color="#0f1b2e"/>
        <stop offset="100%" stop-color="#1a2c44"/>
      </linearGradient>

      <!-- Subtle architectural grid overlay -->
      <pattern id="bh-grid" width="48" height="48" patternUnits="userSpaceOnUse">
        <path d="M 48 0 L 0 0 0 48" fill="none" stroke="rgba(148,163,184,0.045)" stroke-width="1"/>
      </pattern>

      <!-- Geological strata gradients -->
      <linearGradient id="bh-clay" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#3f2c1d"/>
        <stop offset="100%" stop-color="#4d3623"/>
      </linearGradient>
      <linearGradient id="bh-gravel" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#4e3f2c"/>
        <stop offset="100%" stop-color="#3d3123"/>
      </linearGradient>
      <linearGradient id="bh-bedrock" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#252e3f"/>
        <stop offset="100%" stop-color="#192130"/>
      </linearGradient>
      <linearGradient id="bh-aquifer" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#0c3663"/>
        <stop offset="48%" stop-color="#0d4a84"/>
        <stop offset="100%" stop-color="#08284a"/>
      </linearGradient>

      <!-- Toxic orange river gradient -->
      <linearGradient id="bh-orange-river" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0%" stop-color="#c2410c"/>
        <stop offset="48%" stop-color="#f97316"/>
        <stop offset="100%" stop-color="#ea580c"/>
      </linearGradient>

      <!-- Arsenic plume cloud spreading inside blue aquifer -->
      <radialGradient id="bh-plume-cloud" cx="55%" cy="45%" r="55%">
        <stop offset="0%" stop-color="rgba(249,115,22,0.82)"/>
        <stop offset="52%" stop-color="rgba(234,88,12,0.42)"/>
        <stop offset="100%" stop-color="rgba(234,88,12,0.0)"/>
      </radialGradient>

      <!-- Steel 6-inch borehole pipe gradient -->
      <linearGradient id="bh-steel-pipe" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0%" stop-color="#334155"/>
        <stop offset="35%" stop-color="#cbd5e1"/>
        <stop offset="68%" stop-color="#64748b"/>
        <stop offset="100%" stop-color="#1e293b"/>
      </linearGradient>

      <!-- Contamination bar gradient -->
      <linearGradient id="bh-meter-grad" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0%" stop-color="#2dd4bf"/>
        <stop offset="32%" stop-color="#f59e0b"/>
        <stop offset="65%" stop-color="#f97316"/>
        <stop offset="100%" stop-color="#dc2626"/>
      </linearGradient>

      <!-- Soft toxic plume glow -->
      <filter id="bh-plume-glow" x="-25%" y="-25%" width="150%" height="150%">
        <feGaussianBlur stdDeviation="6" result="blur"/>
        <feMerge>
          <feMergeNode in="blur"/>
          <feMergeNode in="SourceGraphic"/>
        </feMerge>
      </filter>

      <clipPath id="bh-meter-clip">
        <rect x="82" y="1376" width="610" height="24" rx="12"/>
      </clipPath>
    </defs>

    <!-- 0. BACKGROUND SKY + DARK CANVAS -->
    <rect width="1080" height="1920" fill="#070c16"/>
    <rect x="0" y="0" width="1080" height="520" fill="url(#bh-sky)"/>
    <rect width="1080" height="1920" fill="url(#bh-grid)"/>

    <!-- 1. TOP EDITORIAL HEADER (y: 102..224) -->
    <g id="v12-bh-header">
      <rect x="52" y="102" width="406" height="38" rx="19" fill="rgba(249,115,22,0.16)" stroke="rgba(249,115,22,0.62)" stroke-width="1.6"/>
      <circle cx="75" cy="121" r="5.5" fill="#f97316"/>
      <text x="92" y="128" fill="#fdba74" font-size="20" class="th-label">แผนผังชั้นธรณีวิทยา • น้ำบาดาลปนเปื้อนสารหนู</text>

      <text x="52" y="198" fill="#f8fafc" font-size="47" class="th-title">{title_esc}</text>
      <rect x="52" y="212" width="154" height="5" rx="2.5" fill="#f97316"/>
      <rect x="214" y="212" width="62" height="5" rx="2.5" fill="#38bdf8"/>
    </g>

    <!-- 2. SURFACE LANDSCAPE: NORTHERN THAI HILLS + RURAL SCHOOL + WATER TANK + ORANGE RIVER -->
    <g id="v12-bh-surface">
      <!-- Distant Misty Northern Thai Mountain Ridges -->
      <path d="M 48,475 Q 160,310 295,368 Q 415,255 565,342 Q 715,245 865,326 Q 960,290 1032,356 L 1032,505 L 48,505 Z"
            fill="#112136" stroke="rgba(148,163,184,0.16)" stroke-width="1.2"/>
      <path d="M 48,485 Q 190,375 340,418 Q 510,330 675,404 Q 825,335 1032,412 L 1032,505 L 48,505 Z"
            fill="#162b44" stroke="rgba(148,163,184,0.18)" stroke-width="1.2"/>
      <!-- Rolling Foothills & Valley Ground Surface -->
      <path d="M 48,494 L 688,494 Q 726,496 742,522 L 998,522 Q 1018,496 1032,494 L 1032,510 L 48,510 Z"
            fill="#274031" stroke="#3f624c" stroke-width="2"/>

      <!-- Rural Thai School Building (x: 132..354, y: 392..494) -->
      <g id="v12-rural-school">
        <!-- Main classroom block -->
        <rect x="148" y="428" width="194" height="66" fill="#e2e8f0" stroke="#475569" stroke-width="2"/>
        <!-- Concrete porch base -->
        <rect x="142" y="484" width="206" height="10" fill="#94a3b8"/>
        <!-- Traditional Sloped Thai School Roof -->
        <polygon points="132,430 164,394 326,394 358,430" fill="#9a3412" stroke="#431407" stroke-width="2"/>
        <line x1="164" y1="394" x2="326" y2="394" stroke="#fdba74" stroke-width="2.6"/>
        <!-- Warm lit classroom windows -->
        <rect x="166" y="444" width="28" height="24" rx="2" fill="#0f172a" stroke="#64748b" stroke-width="1.6"/>
        <rect x="208" y="444" width="28" height="24" rx="2" fill="#fde68a" stroke="#64748b" stroke-width="1.6"/>
        <rect x="250" y="444" width="28" height="24" rx="2" fill="#fde68a" stroke="#64748b" stroke-width="1.6"/>
        <rect x="292" y="444" width="28" height="24" rx="2" fill="#0f172a" stroke="#64748b" stroke-width="1.6"/>
        <!-- School Flagpole -->
        <line x1="370" y1="382" x2="370" y2="494" stroke="#cbd5e1" stroke-width="2.5"/>
        <rect x="371" y="384" width="24" height="15" fill="#dc2626"/>
        <rect x="371" y="387" width="24" height="9" fill="#f8fafc"/>
        <rect x="371" y="389.5" width="24" height="4" fill="#1d4ed8"/>
        <!-- School label pill -->
        <rect x="150" y="346" width="188" height="34" rx="8" fill="rgba(10,16,28,0.88)" stroke="rgba(226,232,240,0.45)" stroke-width="1.4"/>
        <text x="244" y="369" text-anchor="middle" fill="#f8fafc" font-size="18.5" class="th-label">โรงเรียนชนบท</text>
      </g>

      <!-- Elevated Village Water Tank (หอถังประปา x: 412..486, y: 344..494) -->
      <g id="v12-water-tank">
        <!-- Steel tower legs & cross bracing -->
        <line x1="422" y1="414" x2="412" y2="494" stroke="#94a3b8" stroke-width="4"/>
        <line x1="474" y1="414" x2="484" y2="494" stroke="#94a3b8" stroke-width="4"/>
        <line x1="418" y1="444" x2="479" y2="478" stroke="#64748b" stroke-width="2"/>
        <line x1="478" y1="444" x2="417" y2="478" stroke="#64748b" stroke-width="2"/>
        <!-- Tank cylinder -->
        <rect x="416" y="356" width="64" height="60" rx="8" fill="#1e3a5f" stroke="#7dd3fc" stroke-width="2.2"/>
        <path d="M 416,356 Q 448,340 480,356 Z" fill="#334155" stroke="#7dd3fc" stroke-width="1.8"/>
        <!-- Water level inside tank -->
        <rect x="421" y="378" width="54" height="34" rx="4" fill="#0ea5e9" opacity="0.72"/>
        <!-- Pipe connecting borehole pump head -> elevated tank -> school -->
        <path d="M 522,462 L 522,388 L 480,388" fill="none" stroke="#38bdf8" stroke-width="6" stroke-linejoin="round"/>
        <path d="M 416,402 L 392,402 L 392,474 L 342,474" fill="none" stroke="#38bdf8" stroke-width="4.5" stroke-linejoin="round"/>
        <!-- Tank label -->
        <rect x="386" y="302" width="132" height="32" rx="7" fill="rgba(10,16,28,0.88)" stroke="rgba(56,189,248,0.55)" stroke-width="1.4"/>
        <text x="452" y="324" text-anchor="middle" fill="#bae6fd" font-size="17" class="th-label">ถังน้ำโรงเรียน</text>
      </g>

      <!-- Surface Borehole Pump Head (x: 502..542, y: 462..496) -->
      <rect x="502" y="462" width="40" height="34" rx="4" fill="#475569" stroke="#cbd5e1" stroke-width="2"/>
      <rect x="494" y="488" width="56" height="10" rx="2" fill="#94a3b8"/>

      <!-- Orange Contaminated River on Right Bank (x: 722..1030, y: 472..534) -->
      <g id="v12-orange-river">
        <path d="M 716,496 Q 740,534 868,534 Q 992,534 1032,498 L 1032,482 Q 870,486 716,482 Z"
              fill="url(#bh-orange-river)" stroke="#fdba74" stroke-width="1.6"/>
        <!-- Animated murky orange river ripples -->
        <path class="river-ripple" d="M 748,498 Q 786,492 824,498 T 904,498 T 986,498" fill="none" stroke="#fed7aa" stroke-width="2.4" stroke-linecap="round"/>
        <path class="river-ripple" d="M 768,512 Q 814,507 860,512 T 960,512" fill="none" stroke="#ffedd5" stroke-width="1.8" stroke-linecap="round" opacity="0.72"/>
        <!-- Warning label above orange river -->
        <rect x="690" y="388" width="332" height="68" rx="10" fill="rgba(28,12,8,0.92)" stroke="#f97316" stroke-width="2"/>
        <circle cx="714" cy="412" r="6" fill="#f97316"/>
        <text x="728" y="418" fill="#fed7aa" font-size="19.5" class="th-label">ลำน้ำปนเปื้อนสีส้ม (สารหนู)</text>
        <text x="728" y="443" fill="#fdba74" font-size="15.5" class="th-sub">สารโลหะหนักซึมลงรอยแตกใต้ดิน</text>
        <line x1="856" y1="456" x2="856" y2="486" stroke="#f97316" stroke-width="2" stroke-dasharray="5 4"/>
      </g>
    </g>

    <!-- 3. STRATIFIED GEOLOGICAL CUTAWAY BLOCK (x: 126..1032, y: 500..1246) -->
    <g id="v12-bh-strata">
      <!-- Layer 1: Topsoil & Alluvial Clay (0 to -12m, y: 500..656) -->
      <path d="M 126,500 L 716,500 Q 750,534 868,534 Q 988,534 1032,500 L 1032,656 Q 760,672 520,652 Q 300,636 126,658 Z"
            fill="url(#bh-clay)" stroke="#6b4c32" stroke-width="1.4"/>
      <text x="152" y="544" fill="#e7d3be" font-size="19" class="th-label">ชั้นดินตะกอน-ดินเหนียว</text>
      <text x="152" y="569" fill="#c2a68a" font-size="15" class="th-sub">ความลึก 0 ถึง -12 เมตร</text>

      <!-- Layer 2: Sand & Gravel Stratum (-12 to -28m, y: 652..850) -->
      <path d="M 126,658 Q 300,636 520,652 Q 760,672 1032,656 L 1032,850 Q 760,834 520,854 Q 290,870 126,848 Z"
            fill="url(#bh-gravel)" stroke="#755f44" stroke-width="1.4"/>
      {pebbles_svg}
      <text x="152" y="704" fill="#ebd8be" font-size="19" class="th-label">ชั้นทรายและกรวดปนดิน</text>
      <text x="152" y="729" fill="#c7b093" font-size="15" class="th-sub">น้ำซึมผ่านได้เร็ว (-12 ถึง -28 ม.)</text>

      <!-- Layer 3: Fractured Bedrock (-28 to -42m, y: 848..1038) -->
      <path d="M 126,848 Q 290,870 520,854 Q 760,834 1032,850 L 1032,1038 Q 740,1054 520,1036 Q 310,1022 126,1042 Z"
            fill="url(#bh-bedrock)" stroke="#3b475e" stroke-width="1.6"/>
      <!-- Jagged Geological Rock Fracture Cracks beneath river -->
      <path d="M 792,844 L 774,892 L 798,926 L 760,978 L 772,1044" fill="none" stroke="#0c111b" stroke-width="7" stroke-linejoin="round"/>
      <path d="M 886,848 L 856,906 L 872,944 L 826,996 L 814,1044" fill="none" stroke="#0c111b" stroke-width="6" stroke-linejoin="round"/>
      <path d="M 720,850 L 692,908 L 710,948 L 664,1004 L 642,1042" fill="none" stroke="#0c111b" stroke-width="5.5" stroke-linejoin="round"/>
      <text x="152" y="902" fill="#cbd5e1" font-size="19" class="th-label">ชั้นหินผุมีรอยแตก</text>
      <text x="152" y="927" fill="#94a3b8" font-size="15" class="th-sub">ช่องทางสารพิษรั่วลงชั้นล่าง (-28 ถึง -42 ม.)</text>

      <!-- Layer 4: Deep Confined Blue Aquifer (-42 to -56m, y: 1036..1216) -->
      <path d="M 126,1042 Q 310,1022 520,1036 Q 740,1054 1032,1038 L 1032,1216 L 126,1216 Z"
            fill="url(#bh-aquifer)" stroke="#38bdf8" stroke-width="2"/>
      <!-- Horizontal deep groundwater flow streamlines -->
      <path d="M 150,1084 Q 320,1076 486,1086 M 162,1134 Q 310,1142 478,1132 M 156,1180 Q 320,1172 484,1182"
            fill="none" stroke="rgba(125,211,252,0.34)" stroke-width="2.2" stroke-dasharray="14 10"/>
      <text x="152" y="1096" fill="#bae6fd" font-size="21" class="th-label">ชั้นน้ำบาดาลลึก</text>
      <text x="152" y="1124" fill="#7dd3fc" font-size="17" class="mono-num">(-{depth_int} ม. • แหล่งน้ำดิบ)</text>

      <!-- Layer 5: Impermeable Deep Basalt Base -->
      <rect x="126" y="1216" width="906" height="36" fill="#0d1320" stroke="#1e293b" stroke-width="1.4"/>

      <!-- Outer technical frame around geological block -->
      <rect x="126" y="500" width="906" height="752" fill="none" stroke="rgba(148,163,184,0.28)" stroke-width="1.6"/>
    </g>

    <!-- 4. ANIMATED GLOWING ORANGE ARSENIC PLUMES (.plume-path) SEEPING INTO AQUIFER -->
    <g id="v12-arsenic-plumes" filter="url(#bh-plume-glow)">
      <!-- Glowing contamination plume spreading inside deep blue aquifer toward borehole intake! -->
      <ellipse class="plume-cloud" cx="688" cy="1136" rx="198" ry="68" fill="url(#bh-plume-cloud)"/>
      <ellipse class="plume-cloud" cx="566" cy="1148" rx="92" ry="44" fill="url(#bh-plume-cloud)"/>

      <!-- Primary seepage path #1: river -> clay -> gravel -> fracture -> borehole intake -->
      <path class="plume-path" data-idx="0"
            d="M 812,528 C 796,595 814,655 786,718 C 760,776 796,826 786,868 L 774,894 L 796,928 L 760,980 L 766,1054 C 750,1112 672,1136 544,1148"
            fill="none" stroke="#f97316" stroke-width="11" stroke-linecap="round" stroke-linejoin="round" opacity="0.92"/>
      <!-- Inner bright core of plume #1 -->
      <path class="plume-path" data-idx="1"
            d="M 812,528 C 796,595 814,655 786,718 C 760,776 796,826 786,868 L 774,894 L 796,928 L 760,980 L 766,1054 C 750,1112 672,1136 544,1148"
            fill="none" stroke="#fde047" stroke-width="3.6" stroke-linecap="round" stroke-linejoin="round" opacity="0.90"/>

      <!-- Secondary seepage path #2: right bank fracture -->
      <path class="plume-path" data-idx="2"
            d="M 906,526 C 918,605 884,668 898,742 C 910,800 894,832 884,856 L 856,906 L 872,944 L 826,996 L 810,1068 C 788,1132 710,1164 562,1168"
            fill="none" stroke="#ea580c" stroke-width="8.5" stroke-linecap="round" stroke-linejoin="round" opacity="0.86"/>

      <!-- Tertiary seepage path #3: left river margin fracture -->
      <path class="plume-path" data-idx="3"
            d="M 754,522 C 728,590 746,664 714,734 C 690,788 726,826 716,858 L 692,908 L 710,948 L 664,1004 L 638,1072 C 622,1114 584,1132 542,1136"
            fill="none" stroke="#fb923c" stroke-width="7.5" stroke-linecap="round" stroke-linejoin="round" opacity="0.88"/>

      <!-- Seepage warning callout badge -->
      <rect x="782" y="1084" width="234" height="68" rx="10" fill="rgba(28,12,8,0.92)" stroke="#fb923c" stroke-width="1.8"/>
      <text x="899" y="1113" text-anchor="middle" fill="#fed7aa" font-size="18.5" class="th-label">กลุ่มสารหนูซึมลงชั้นน้ำ</text>
      <text x="899" y="1138" text-anchor="middle" fill="#fdba74" font-size="15" class="th-sub">ไหลตามรอยแตกหินสู่บ่อบาดาล</text>
    </g>

    <!-- 5. 6-INCH STEEL BOREHOLE PIPE PLUNGING TO -{depth_int} ม. + PUMP BUBBLES (.pump-dot) -->
    <g id="v12-borehole-pipe">
      <!-- Cement sanitary grout seal around upper bore -->
      <rect x="498" y="500" width="48" height="96" fill="#475569" opacity="0.55"/>
      <!-- 6-inch vertical steel casing pipe (x: 507..537, y: 494..1186) -->
      <rect x="507" y="494" width="30" height="692" fill="url(#bh-steel-pipe)" stroke="#e2e8f0" stroke-width="1.6"/>
      <!-- Inner translucent cutaway channel showing pumped water -->
      <rect x="515" y="494" width="14" height="686" fill="#082038"/>
      <!-- Pipe joint collars -->
      {pipe_joints_svg}
      <!-- Slotted intake screen at -{depth_int}m -->
      <rect x="507" y="1110" width="30" height="72" fill="#38bdf8" opacity="0.35" stroke="#bae6fd" stroke-width="1.6"/>
      {screen_slots_svg}
      <!-- Submersible pump cap -->
      <path d="M 505,1182 L 539,1182 L 532,1196 L 512,1196 Z" fill="#94a3b8" stroke="#1e293b" stroke-width="1.6"/>

      <!-- Animated Upward Pumped Water Bubbles (.pump-dot) -->
      {pump_dots_svg}

      <!-- Borehole Pipe Callout Tag -->
      <path class="callout-line" d="M 416,608 L 502,608" fill="none" stroke="#7dd3fc" stroke-width="2.2" stroke-dasharray="6 4"/>
      <circle cx="506" cy="608" r="5.5" fill="#38bdf8" stroke="#0f172a" stroke-width="2"/>
      <rect x="190" y="576" width="230" height="64" rx="10" fill="rgba(10,16,28,0.93)" stroke="#38bdf8" stroke-width="1.6"/>
      <text x="305" y="604" text-anchor="middle" fill="#bae6fd" font-size="18.5" class="th-label">ท่อบาดาลเหล็ก 6 นิ้ว</text>
      <text x="305" y="628" text-anchor="middle" fill="#cbd5e1" font-size="15.5" class="th-sub">สูบน้ำจากระดับ -{depth_int} เมตร</text>
    </g>

    <!-- 6. LIVE SIDE DEPTH RULER (x: 24..122, y: 500..1180) -->
    <g id="v12-depth-ruler">
      <line x1="118" y1="500" x2="118" y2="1184" stroke="#64748b" stroke-width="2.6"/>
      {ruler_ticks_svg}

      <!-- Animated Plunging Depth Marker (#v12-depth-marker + #v12-depth-val) -->
      <g id="v12-depth-marker" transform="translate(0, 0)">
        <polygon points="118,500 102,491 102,509" fill="#f97316"/>
        <rect x="16" y="482" width="84" height="36" rx="7" fill="#ea580c" stroke="#fed7aa" stroke-width="1.6"/>
        <text id="v12-depth-val" x="58" y="506" text-anchor="middle" fill="#ffffff" font-size="18" class="mono-num">0 ม.</text>
      </g>
    </g>

    <!-- 7. LIVE CONTAMINATION METER PANEL (y: 1272..1434 — safely above bottom:355px subtitles!) -->
    <g id="v12-contamination-meter">
      <rect x="52" y="1272" width="976" height="162" rx="16" fill="rgba(11,17,30,0.96)" stroke="#f97316" stroke-width="2.2"/>
      <!-- Top strip label -->
      <circle cx="82" cy="1306" r="6" fill="#ef4444"/>
      <text x="98" y="1313" fill="#fdba74" font-size="21" class="th-label">ผลตรวจสารหนูในน้ำบาดาล (As)</text>
      <text x="692" y="1313" text-anchor="end" fill="#94a3b8" font-size="17" class="th-sub">ค่ามาตรฐานปลอดภัย ≤ {limit_str} มก./ล.</text>

      <!-- Live animated reading: 0.010 → 0.025 มก./ล. -->
      <text x="82" y="1358" fill="#cbd5e1" font-size="26" class="mono-num">{limit_str} → </text>
      <text id="v12-arsenic-val" x="218" y="1358" fill="#fb923c" font-size="34" class="mono-num">{limit_str} มก./ล.</text>

      <!-- Horizontal Contamination Progress Bar (#v12-arsenic-bar) -->
      <rect x="82" y="1376" width="610" height="24" rx="12" fill="#1e293b" stroke="#475569" stroke-width="1.5"/>
      <g clip-path="url(#bh-meter-clip)">
        <rect id="v12-arsenic-bar" x="82" y="1376" width="{int(round(610 * safe_x_pct))}" height="24" rx="12" fill="url(#bh-meter-grad)"/>
      </g>
      <!-- Safe Limit Threshold Vertical Line -->
      <line x1="{safe_marker_x:.1f}" y1="1368" x2="{safe_marker_x:.1f}" y2="1408" stroke="#f8fafc" stroke-width="2.6" stroke-dasharray="4 3"/>
      <text x="{safe_marker_x:.1f}" y="1424" text-anchor="middle" fill="#cbd5e1" font-size="14.5" class="mono-num">เกณฑ์ {limit_str}</text>
      <text x="692" y="1424" text-anchor="end" fill="#fb923c" font-size="14.5" class="mono-num">พบจริง {found_str} มก./ล.</text>

      <!-- Right High-Impact Exceeded Badge -->
      <g id="v12-arsenic-badge">
        <rect x="724" y="1296" width="276" height="114" rx="14" fill="rgba(220,38,38,0.22)" stroke="#ef4444" stroke-width="2.4"/>
        <text x="862" y="1334" text-anchor="middle" fill="#fca5a5" font-size="20" class="th-label">เกินมาตรฐาน</text>
        <text x="862" y="1388" text-anchor="middle" fill="#fef2f2" font-size="44" class="th-title">เกิน {ratio_str} เท่า!</text>
      </g>
    </g>
  </svg>
</div>"""

    auto_block = (
        f'\n  if (typeof tl !== "undefined" && tl && typeof tl.to === "function") {{\n'
        f'    window.animateBoreholeCutaway(tl, {start_sec:.3f}, {duration_sec:.3f});\n'
        f'  }}'
        if auto_attach
        else ""
    )

    gsap_js = f"""(function() {{
  const DEPTH_M = {depth_int};
  const LIMIT_VAL = {limit_val:.4f};
  const FOUND_VAL = {found_val:.4f};
  const FOUND_BAR_W = {found_bar_w};
  window.animateBoreholeCutaway = function(timeline, startTime, duration) {{
    const s = typeof startTime === "number" ? startTime : {start_sec:.3f};
    const d = typeof duration === "number" ? duration : {duration_sec:.3f};
    const root = "#v12-borehole-cutaway";

    // 1. Editorial header reveal
    timeline.fromTo(root + " #v12-bh-header",
      {{ opacity: 0, y: -22 }},
      {{ opacity: 1, y: 0, duration: 0.42, ease: "power3.out", immediateRender: false }},
      s + 0.04
    );

    // 2. River ripple subtle drift
    timeline.to(root + " .river-ripple", {{
      x: 18,
      duration: 1.2,
      repeat: Math.max(2, Math.ceil(d / 1.2)),
      yoyo: true,
      ease: "sine.inOut"
    }}, s);

    // 3. Glowing orange arsenic plumes (.plume-path) seeping down rock fractures into deep blue aquifer
    const seepDur = Math.min(2.1, Math.max(1.1, d * 0.46));
    document.querySelectorAll(root + " .plume-path").forEach((pathEl, idx) => {{
      const len = typeof pathEl.getTotalLength === "function" ? Math.ceil(pathEl.getTotalLength()) : 1200;
      timeline.fromTo(pathEl,
        {{ strokeDasharray: len, strokeDashoffset: len, opacity: 0.3 }},
        {{ strokeDashoffset: 0, opacity: 0.94, duration: seepDur, ease: "power2.inOut", immediateRender: false }},
        s + 0.16 + idx * 0.14
      );
    }});
    timeline.fromTo(root + " .plume-cloud",
      {{ scale: 0.25, opacity: 0, transformOrigin: "50% 50%" }},
      {{ scale: 1.04, opacity: 0.92, duration: Math.min(1.4, d * 0.35), ease: "power2.out", immediateRender: false }},
      s + seepDur * 0.65
    );

    // 4. Side Depth Ruler marker plunging smoothly 0 ม. -> -DEPTH_M ม.
    const depthDur = Math.min(1.8, Math.max(0.9, d * 0.42));
    const depthObj = {{ m: 0 }};
    const depthValEl = document.querySelector(root + " #v12-depth-val");
    timeline.fromTo(root + " #v12-depth-marker",
      {{ y: 0 }},
      {{ y: 680, duration: depthDur, ease: "power2.inOut", immediateRender: false }},
      s + 0.15
    );
    if (depthValEl) {{
      timeline.to(depthObj, {{
        m: DEPTH_M,
        duration: depthDur,
        ease: "power2.inOut",
        onUpdate: () => {{
          const v = Math.round(depthObj.m);
          depthValEl.textContent = v === 0 ? "0 ม." : ("-" + v + " ม.");
        }}
      }}, s + 0.15);
    }}

    // 5. Upward Water Pump Bubbles (.pump-dot) rising inside 6-inch borehole pipe from -50m -> surface tank
    const pumpCycle = 1.65;
    const pumpRepeats = Math.max(2, Math.ceil(d / pumpCycle));
    document.querySelectorAll(root + " .pump-dot").forEach((dot, idx) => {{
      const phase = (idx / 12.0) * pumpCycle;
      timeline.fromTo(dot,
        {{ y: 0, opacity: 0.25, scale: 0.78 }},
        {{
          y: -702,
          opacity: 0.96,
          scale: 1.12,
          duration: pumpCycle,
          repeat: pumpRepeats,
          ease: "none",
          immediateRender: false
        }},
        s + phase
      );
    }});

    // 6. Live Contamination Meter (0.010 -> 0.025 มก./ล. • เกิน 2.5 เท่า!)
    const meterStart = s + Math.min(1.2, d * 0.28);
    const meterDur = Math.min(1.5, Math.max(0.8, d * 0.34));
    const arsenicObj = {{ v: LIMIT_VAL }};
    const arsenicEl = document.querySelector(root + " #v12-arsenic-val");
    if (arsenicEl) {{
      timeline.to(arsenicObj, {{
        v: FOUND_VAL,
        duration: meterDur,
        ease: "power3.out",
        onUpdate: () => {{
          arsenicEl.textContent = arsenicObj.v.toFixed(3) + " มก./ล.";
        }}
      }}, meterStart);
    }}
    timeline.fromTo(root + " #v12-arsenic-bar",
      {{ attr: {{ width: {int(round(610 * safe_x_pct))} }} }},
      {{ attr: {{ width: FOUND_BAR_W }}, duration: meterDur, ease: "power3.out", immediateRender: false }},
      meterStart
    );
    timeline.fromTo(root + " #v12-arsenic-badge",
      {{ scale: 0.84, opacity: 0.5, transformOrigin: "50% 50%" }},
      {{ scale: 1.0, opacity: 1.0, duration: 0.42, ease: "back.out(2.0)", immediateRender: false }},
      meterStart + meterDur * 0.65
    );
  }};{auto_block}
}})();"""

    return {
        "html": markup,
        "gsap_js": gsap_js,
        "meta": {
            "cutaway_id": "v12-borehole-cutaway",
            "title_th": resolved_title,
            "depth_m": depth_int,
            "limit_val": limit_val,
            "found_val": found_val,
            "exceeded_ratio": round(ratio, 2),
            "resolution": "1080x1920",
            "animated_selectors": [
                ".plume-path",
                ".plume-cloud",
                ".pump-dot",
                "#v12-depth-marker",
                "#v12-depth-val",
                "#v12-arsenic-val",
                "#v12-arsenic-bar",
                "#v12-arsenic-badge",
            ],
        },
    }


if __name__ == "__main__":
    inc = build_incinerator_cutaway_svg()
    bh = build_borehole_aquifer_cutaway_svg()
    print(
        f"svg_explainer_engine ready | incinerator: html={len(inc['html'])}B js={len(inc['gsap_js'])}B "
        f"| borehole: html={len(bh['html'])}B js={len(bh['gsap_js'])}B"
    )
