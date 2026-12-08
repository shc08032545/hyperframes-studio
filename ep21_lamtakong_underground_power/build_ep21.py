#!/usr/bin/env python3
"""
EP.21 — Build Unified HyperFrames Studio v12.1 HTML (Single Source of Truth!)
Strictly imports v12_engine/episode_standard.py:
  - Box-free borderless 56px Prompt ExtraBold kinetic .sub-tok subtitles HARD-LOCKED at bottom: 355px
  - ZERO Top HUD bar (source credits pinned cleanly on .dossier mastheads, .polaroid .src-credit, map/SVG footers)
  - 100% Thai on screen (0 English words)
  - ZERO backdrop-filter, ZERO CSS transition
  - DOM Culling (display: none) on inactive Map & SVG Cutaway trees for fast 30fps chunk render
  - Pure Open-Ended Question Outro ONLY (0 banned CTA)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, "/home/antigravity/shc08032545/hyperframes-studio/v12_engine")
import episode_standard as std

EP = Path("/home/antigravity/shc08032545/hyperframes-studio/ep21_lamtakong_underground_power")
TL = json.loads((EP / "audio/ep21_timeline.json").read_text(encoding="utf-8"))
MAP_PACK = json.loads((EP / "assets/map_v12/ep21_map_pack.json").read_text(encoding="utf-8"))
SVG_PACK = json.loads((EP / "assets/svg_cutaway/lamtakong_350m_cutaway.json").read_text(encoding="utf-8"))
PHOTOS = json.loads((EP / "assets/media_manifest.json").read_text(encoding="utf-8"))["photos"]

ACCENT_KEYWORDS = (
    "350", "14", "15", "47", "175", "23", "10.3", "0.34", "1,000", "250", "230",
    "300", "50", "800", "2537", "2545", "2552", "2562", "2563", "ร.9",
    "ใต้ดิน", "แห่งเดียว", "เขายายเที่ยง", "ลำตะคอง", "แบตเตอรี่น้ำยักษ์",
    "เมกะวัตต์", "กิโลโวลต์", "ไฮโดรเจน", "ลิเธียม", "ไม่เสียน้ำทิ้ง",
)


def pick_photo(topic: str, idx: int = 0) -> tuple[str, str]:
    arr = [p for p in PHOTOS if p["topic"] == topic]
    p = arr[idx % len(arr)]
    return p["rel_path"], p["src_credit"]


def build_html() -> None:
    dur = float(TL["duration"])
    lines = TL["lines"]
    subs = TL["subtitles"]
    t_map = {int(ln["idx"]): (float(ln["start"]), float(ln["end"])) for ln in lines}

    cues = std.build_kinetic_subtitle_cues(subs, accent_keywords=ACCENT_KEYWORDS)
    sub_js = std.build_kinetic_subtitle_js(cues)

    map_css = std.sanitize_imported_css(MAP_PACK["css"])
    map_html = std.sanitize_imported_html(MAP_PACK["html"])
    map_html = map_html.replace('src="base_map.jpg"', 'src="assets/map_v12/base_map.jpg"').replace('href="loupe_crop.jpg"', 'href="assets/map_v12/loupe_crop.jpg"').replace('src="loupe_crop.jpg"', 'src="assets/map_v12/loupe_crop.jpg"')
    map_js = std.sanitize_imported_js(MAP_PACK["js"])

    svg_css = std.sanitize_imported_css(SVG_PACK["css"])
    svg_html = std.sanitize_imported_html(SVG_PACK["html"])
    svg_js = std.sanitize_imported_js(SVG_PACK["js"])

    cav_img, cav_cred = pick_photo("underground_cavern", 1)
    turb_img, turb_cred = pick_photo("francis_turbine", 0)
    wind_img, wind_cred = pick_photo("khao_yai_thiang_wind", 0)
    bat_img, bat_cred = pick_photo("battery_storage", 0)

    extra_css = """
/* === EP.21 UNIFIED v12.1 SCENE MODULES (ZERO Top HUD, ZERO backdrop-filter, ZERO transition!) === */
#depth-hero-scene {
  position: absolute;
  inset: 0;
  z-index: 12;
  visibility: hidden;
  opacity: 0;
  overflow: hidden;
}
.dm-bg {
  position: absolute;
  inset: 0;
  width: 1080px;
  height: 1920px;
  object-fit: cover;
  z-index: 1;
}
.dm-title-wrap {
  position: absolute;
  left: 44px;
  right: 44px;
  top: 410px;
  z-index: 2;
  text-align: center;
}
.dm-kicker {
  display: inline-block;
  background: #DC2626;
  color: #FFFFFF;
  font-size: 32px;
  font-weight: 800;
  padding: 8px 26px;
  border-radius: 10px;
  margin-bottom: 14px;
}
.dm-headline {
  font-size: 112px;
  font-weight: 800;
  line-height: 1.04;
  color: #FFD166;
  -webkit-text-stroke: 12px rgba(4, 6, 12, 0.96);
  paint-order: stroke fill;
  text-shadow: 0 14px 36px rgba(0, 0, 0, 0.95);
}
.dm-sub {
  margin-top: 10px;
  font-size: 46px;
  font-weight: 800;
  color: #FFFDF8;
  -webkit-text-stroke: 7px rgba(4, 6, 12, 0.94);
  paint-order: stroke fill;
}
.dm-fg {
  position: absolute;
  inset: 0;
  width: 1080px;
  height: 1920px;
  object-fit: cover;
  z-index: 3;
  pointer-events: none;
}
.dm-credit {
  position: absolute;
  right: 36px;
  top: 1320px;
  z-index: 4;
  background: rgba(8, 13, 22, 0.84);
  color: #FDE68A;
  font-size: 20px;
  font-weight: 700;
  padding: 5px 14px;
  border-radius: 6px;
  border: 1px solid rgba(253, 230, 138, 0.45);
}

#scene-map-v12, #scene-cutaway-v12 {
  position: absolute;
  inset: 0;
  width: 1080px;
  height: 1920px;
  z-index: 16;
  visibility: hidden;
  opacity: 0;
  display: none;
}

#summary-stack {
  position: absolute;
  top: 230px;
  left: 72px;
  right: 72px;
  z-index: 22;
  display: flex;
  flex-direction: column;
  gap: 24px;
  visibility: hidden;
  opacity: 0;
}
.sum-head {
  text-align: center;
  font-size: 44px;
  font-weight: 800;
  color: #FFD166;
  -webkit-text-stroke: 7px rgba(4,6,12,0.95);
  paint-order: stroke fill;
  margin-bottom: 6px;
}
.sum-card {
  background: rgba(9, 15, 26, 0.94);
  border: 3px solid #F59E0B;
  border-left: 14px solid #EF4444;
  border-radius: 18px;
  padding: 22px 30px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  box-shadow: 0 20px 44px rgba(0, 0, 0, 0.78);
}
.sum-num {
  font-size: 62px;
  font-weight: 800;
  color: #FFD166;
  line-height: 1.05;
}
.sum-desc {
  text-align: right;
  font-size: 28px;
  font-weight: 700;
  color: #F1F5F9;
  line-height: 1.3;
}
.sum-src {
  text-align: center;
  font-size: 22px;
  font-weight: 700;
  color: #FDE68A;
  margin-top: 4px;
}

#ending-panel {
  position: absolute;
  top: 205px;
  left: 56px;
  right: 56px;
  z-index: 23;
  visibility: hidden;
  opacity: 0;
}
.end-grid {
  display: flex;
  gap: 20px;
  margin-bottom: 28px;
}
.end-col {
  flex: 1;
  background: rgba(10, 16, 28, 0.94);
  border-radius: 18px;
  padding: 24px 22px;
  box-shadow: 0 20px 48px rgba(0, 0, 0, 0.78);
}
.end-col.pro { border-top: 10px solid #10B981; border-left: 2px solid rgba(16,185,129,0.4); border-right: 2px solid rgba(16,185,129,0.4); border-bottom: 2px solid rgba(16,185,129,0.4); }
.end-col.con { border-top: 10px solid #F59E0B; border-left: 2px solid rgba(245,158,11,0.4); border-right: 2px solid rgba(245,158,11,0.4); border-bottom: 2px solid rgba(245,158,11,0.4); }
.end-tag {
  font-size: 28px;
  font-weight: 800;
  margin-bottom: 12px;
}
.end-col.pro .end-tag { color: #34D399; }
.end-col.con .end-tag { color: #FBBF24; }
.end-txt {
  font-size: 26px;
  font-weight: 700;
  line-height: 1.42;
  color: #F1F5F9;
}
.end-qbox {
  background: rgba(15, 23, 42, 0.96);
  border: 4px solid #FACC15;
  border-radius: 22px;
  padding: 28px 30px;
  text-align: center;
  box-shadow: 0 24px 55px rgba(0, 0, 0, 0.85);
}
.end-qkicker {
  display: inline-block;
  background: #FACC15;
  color: #0F172A;
  font-size: 26px;
  font-weight: 800;
  padding: 6px 22px;
  border-radius: 999px;
  margin-bottom: 14px;
}
.end-qtitle {
  font-size: 38px;
  font-weight: 800;
  line-height: 1.35;
  color: #FFFDF8;
}
.end-qsrc {
  margin-top: 12px;
  font-size: 21px;
  font-weight: 700;
  color: #CBD5E1;
}
"""

    # Key timeline landmarks directly from verified alignment
    t01_s = t_map[1][0]   # 5.82
    t02_s = t_map[2][0]   # 11.38
    t03_s = t_map[3][0]   # 15.56
    t04_s = t_map[4][0]   # 21.18
    t05_s = t_map[5][0]   # 23.93 (Map start)
    t07_s = t_map[7][0]   # 34.42 (Map end / pre-twist)
    t08_s = t_map[8][0]   # 37.14 (Beat drop reveal: 1,000 MW!)
    t09_s = t_map[9][0]   # 41.59 (SVG Cutaway start)
    t13_s = t_map[13][0]  # 56.75 (SVG Cutaway end / Timeline dossier)
    t14_s = t_map[14][0]  # 62.71 (Wind + Hydrogen 300 kW)
    t15_s = t_map[15][0]  # 69.26 (3 Killer Numbers + Pros)
    t16_s = t_map[16][0]  # 73.68 (2-Perspective Ending + Open Question)

    html = f"""<!DOCTYPE html>
<html lang="th">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=1080, height=1920, initial-scale=1.0" />
  <title>โรงไฟฟ้าใต้ดินแห่งเดียวของไทย ลึก 350 เมตร ใต้เขายายเที่ยง</title>
  <script src="https://cdn.jsdelivr.net/npm/gsap@3.12.5/dist/gsap.min.js"></script>
  <style>
{std.STANDARD_BASE_CSS}
{map_css}
{svg_css}
{extra_css}
  </style>
</head>
<body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{dur:.3f}" data-width="1080" data-height="1920">
  <audio id="master-audio" src="audio/master_ep21.wav" data-start="0" data-duration="{dur:.3f}" preload="auto"></audio>
  <div id="stage">
    <div id="cam-rig">
      <video id="bg-master" src="assets/ep21_bg_master.mp4" data-start="0" data-duration="{dur:.3f}" muted playsinline preload="auto"></video>
      <div id="bg-vignette"></div>

      <!-- 0.00 - {t01_s:.2f}s: 2.5D DEPTH-MASK OPENING (Headline emerging behind Khao Yai Thiang ridge!) -->
      <div id="depth-hero-scene">
        <img class="dm-bg" src="assets/depth_mask/hero_bg.jpg" alt="เขายายเที่ยงและเขื่อนลำตะคอง" />
        <div id="dm-title" class="dm-title-wrap">
          <div class="dm-kicker">ความลับใต้ภูเขา จ.นครราชสีมา</div>
          <div class="dm-headline">โรงไฟฟ้าใต้ดิน</div>
          <div class="dm-sub">ซ่อนอยู่ลึก 350 เมตร ใต้เขายายเที่ยง</div>
        </div>
        <img class="dm-fg" src="assets/depth_mask/hero_fg_matte.png" alt="สันเขาเขายายเที่ยง" />
        <div class="dm-credit">ภาพ: วิกิมีเดียคอมมอนส์ / เขื่อนลำตะคอง</div>
      </div>

      <!-- {t01_s:.2f} - {t02_s:.2f}s: IMPACT STROBE #1 (350 เมตร!) -->
      <div id="strobe-350" class="impact-strobe">
        <div class="strobe-kicker">โรงไฟฟ้าใต้ดินแห่งเดียวของไทย</div>
        <div class="strobe-big">ลึก 350 เมตร</div>
        <div class="strobe-sub">ใต้ภูเขาหิน เขายายเที่ยง อ.สีคิ้ว</div>
      </div>

      <!-- {t02_s:.2f} - {t03_s:.2f}s: OFFICIAL EGAT PAPER DOSSIER -->
      <div id="dossier-egat" class="dossier" style="top: 255px;">
        <div class="dossier-head">
          <div class="dossier-src">แฟ้มข้อมูล • การไฟฟ้าฝ่ายผลิตแห่งประเทศไทย (กฟผ.)</div>
          <div class="dossier-date">จ.นครราชสีมา</div>
        </div>
        <div class="dossier-title">โรงไฟฟ้าลำตะคองชลภาวัฒนา</div>
        <div class="dossier-body">
          สร้างแบบ <span class="hl-wrap"><span id="hl-1" class="hl-bar"></span><span class="hl-text">โรงไฟฟ้าพลังน้ำใต้ดินแบบสูบกลับ</span></span> แห่งแรกและแห่งเดียวในประเทศไทย เพื่อเสริมความมั่นคงไฟฟ้าภาคอีสาน
        </div>
        <div id="stamp-1" class="stamp-red">แห่งเดียวในไทย</div>
      </div>

      <!-- {t03_s:.2f} - {t05_s:.2f}s: CAVERN DIMENSIONS STAT CARD + REAL POLAROID -->
      <div id="stat-cavern" class="stat-card" style="top: 200px;">
        <div class="stat-kicker">ขนาดโถงโรงไฟฟ้าใต้ภูเขาหิน (ข้อมูล กฟผ.)</div>
        <div class="stat-num">สูง 47 เมตร</div>
        <div class="stat-sub">กว้าง 23 ม. × ยาว 175 ม. เทียบเท่าตึกสูง 15 ชั้น!</div>
        <div class="bar-row">
          <div class="bar-head"><span>ระดับความลึกใต้ผิวดิน</span><span>350 เมตร</span></div>
          <div class="bar-track"><div id="bar-depth" class="bar-fill" style="background: linear-gradient(90deg, #38BDF8, #FACC15);"></div></div>
        </div>
      </div>
      <div id="pol-cavern" class="polaroid" style="top: 665px; left: 170px; width: 740px; height: 590px; transform: rotate(-2deg);">
        <div class="tape"></div>
        <img src="{cav_img}" alt="โถงโรงไฟฟ้าพลังน้ำใต้ดิน" />
        <div class="src-credit">{cav_cred}</div>
        <div class="pol-cap">โครงสร้างโถงโรงไฟฟ้าพลังน้ำแบบสูบกลับใต้ดิน</div>
      </div>

      <!-- {t05_s:.2f} - {t07_s:.2f}s: TRUE CARTOGRAPHY GEOJSON 77 PROVINCES + 10x SATELLITE LOUPE -->
      <div id="scene-map-v12">
{map_html}
      </div>

      <!-- {t08_s:.2f} - {t09_s:.2f}s: POST-BEAT-DROP IMPACT STROBE #2 (1,000 เมกะวัตต์!) -->
      <div id="strobe-1000" class="impact-strobe">
        <div class="strobe-kicker">แบตเตอรี่น้ำยักษ์ใต้ภูเขา</div>
        <div class="strobe-big">1,000 เมกะวัตต์</div>
        <div class="strobe-sub">สูบน้ำขึ้นตอนกลางคืน • ปล่อยลงปั่นไฟตอนกลางวัน</div>
      </div>

      <!-- {t09_s:.2f} - {t13_s:.2f}s: ANIMATED 30fps FORENSIC SVG CUTAWAY (350m Pumped-Storage!) -->
      <div id="scene-cutaway-v12">
{svg_html}
      </div>

      <!-- {t13_s:.2f} - {t14_s:.2f}s: TIMELINE DOSSIER (2537 -> 2552) + TURBINE POLAROID -->
      <div id="dossier-timeline" class="dossier" style="top: 215px;">
        <div class="dossier-head">
          <div class="dossier-src">บันทึกโครงการ • มติ ครม. และ กฟผ.</div>
          <div class="dossier-date">พ.ศ. 2537–2563</div>
        </div>
        <div class="dossier-title">โรงไฟฟ้าแห่งสุดท้ายที่ได้รับพระราชทานนามใน ร.9</div>
        <div class="dossier-body">
          อนุมัติปี 2537 • เดินเครื่องเฟสแรกปี 2545 • พระราชทานนาม <span class="hl-wrap"><span id="hl-2" class="hl-bar"></span><span class="hl-text">ลำตะคองชลภาวัฒนา ปี 2552</span></span> • ขยายครบ 1,000 เมกะวัตต์ ปี 2562–2563
        </div>
      </div>
      <div id="pol-turbine" class="polaroid" style="top: 675px; left: 200px; width: 680px; height: 560px; transform: rotate(2deg);">
        <div class="tape"></div>
        <img src="{turb_img}" alt="บ่อกังหันพลังน้ำฟรานซิส" />
        <div class="src-credit">{turb_cred}</div>
        <div class="pol-cap">ชุดกังหันน้ำแบบสูบกลับกำลังผลิตสูง</div>
      </div>

      <!-- {t14_s:.2f} - {t15_s:.2f}s: WIND HYDROGEN HYBRID POLAROID + STAT CARD -->
      <div id="stat-hydro" class="stat-card" style="top: 215px;">
        <div class="stat-kicker">นวัตกรรมต่อยอดบนยอดเขายายเที่ยง (ข้อมูล กฟผ.)</div>
        <div class="stat-num">300 กิโลวัตต์</div>
        <div class="stat-sub">ระบบกังหันลมคู่เซลล์เชื้อเพลิงไฮโดรเจน แห่งแรกในเอเชีย</div>
      </div>
      <div id="pol-wind" class="polaroid" style="top: 645px; left: 190px; width: 700px; height: 580px; transform: rotate(-1.8deg);">
        <div class="tape"></div>
        <img src="{wind_img}" alt="กังหันลมผลิตไฟฟ้า กฟผ." />
        <div class="src-credit">{wind_cred}</div>
        <div class="pol-cap">กังหันลมผลิตไฟฟ้า กฟผ. เชื่อมระบบกักเก็บไฮโดรเจน</div>
      </div>

      <!-- {t15_s:.2f} - {t16_s:.2f}s: 3 KILLER NUMBERS SUMMARY STACK -->
      <div id="summary-stack">
        <div class="sum-head">3 ตัวเลขจำติดหัว • ลำตะคองชลภาวัฒนา</div>
        <div id="sum-c1" class="sum-card">
          <div class="sum-num">350 ม.</div>
          <div class="sum-desc">ความลึกโถงใต้ภูเขาหิน<br/>สูง 47 ม. เท่าตึก 15 ชั้น</div>
        </div>
        <div id="sum-c2" class="sum-card">
          <div class="sum-num">10.3 ล้าน</div>
          <div class="sum-desc">ความจุอ่างพักน้ำบนยอดเขา<br/>ดาดยางมะตอยกันน้ำซึม</div>
        </div>
        <div id="sum-c3" class="sum-card">
          <div class="sum-num">1,000</div>
          <div class="sum-desc">กำลังผลิตไฟฟ้าเมกะวัตต์<br/>ใช้น้ำหมุนเวียนไม่เสียทิ้ง</div>
        </div>
        <div class="sum-src">แหล่งข้อมูล: การไฟฟ้าฝ่ายผลิตแห่งประเทศไทย (กฟผ.)</div>
      </div>

      <!-- {t16_s:.2f} - {dur:.2f}s: 2-PERSPECTIVE ENDING PANEL + PURE OPEN-ENDED QUESTION ONLY! -->
      <div id="ending-panel">
        <div class="end-grid">
          <div id="end-left" class="end-col pro">
            <div class="end-tag">มุมมองสนับสนุน</div>
            <div class="end-txt">• กักเก็บไฟโซลาร์และลมได้มหาศาล<br/>• อายุใช้งานยาวเกิน 50 ปี<br/>• น้ำหมุนเวียนซ้ำไม่เสื่อมเหมือนแบตเคมี</div>
          </div>
          <div id="end-right" class="end-col con">
            <div class="end-tag">ข้อจำกัดที่ต้องชั่งน้ำหนัก</div>
            <div class="end-txt">• เงินลงทุนตั้งต้นสูงมาก<br/>• ต้องพึ่งภูมิประเทศภูเขาใกล้เขื่อน<br/>• ขยายพื้นที่ได้จำกัด (เช่น จุฬาภรณ์ 800 เมกะวัตต์)</div>
          </div>
        </div>
        <div id="end-qbox" class="end-qbox">
          <div class="end-qkicker">คำถามชวนคิด</div>
          <div class="end-qtitle">ไทยควรสร้าง “แบตเตอรี่น้ำใต้ภูเขา” เพิ่มอีก<br/>หรือทุ่มงบกับ “แบตเตอรี่ลิเธียม” จะตอบโจทย์กว่า?</div>
          <div class="end-qsrc">อ้างอิงข้อมูล: การไฟฟ้าฝ่ายผลิตแห่งประเทศไทย (กฟผ.) • กรมชลประทาน</div>
        </div>
      </div>

      <div id="film-burn"></div>
    </div>

    <!-- UNIFIED v12.1 BOX-FREE BORDERLESS KINETIC SUBTITLES (HARD-LOCKED bottom: 355px) -->
    {std.STANDARD_SUBTITLE_HTML}
  </div>
</div>

<script>
const TOTAL_DUR = {dur:.3f};
{sub_js}
{map_js}
{svg_js}

const master = gsap.timeline({{ paused: true }});

function filmBurn(atT) {{
  master.fromTo("#film-burn", {{ opacity: 0 }}, {{ opacity: 0.55, duration: 0.14, ease: "power2.out", immediateRender: false }}, Math.max(0, atT - 0.08));
  master.to("#film-burn", {{ opacity: 0, duration: 0.24, ease: "power2.in" }}, atT + 0.06);
}}

// === 0.00 - {t01_s:.2f}s: 2.5D DEPTH-MASK OPENING ===
master.set("#depth-hero-scene", {{ autoAlpha: 1 }}, 0);
master.fromTo("#depth-hero-scene .dm-bg", {{ scale: 1.0 }}, {{ scale: 1.08, duration: {t01_s:.2f}, ease: "none" }}, 0);
master.fromTo("#depth-hero-scene .dm-fg", {{ scale: 1.0 }}, {{ scale: 1.11, duration: {t01_s:.2f}, ease: "none" }}, 0);
master.fromTo("#dm-title", {{ y: 260, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.95, ease: "power3.out" }}, 0.25);
master.to("#depth-hero-scene", {{ autoAlpha: 0, duration: 0.22 }}, {t01_s - 0.22:.2f});
filmBurn({t01_s:.2f});

// === {t01_s:.2f} - {t02_s:.2f}s: IMPACT STROBE #1 (ลึก 350 เมตร!) ===
master.fromTo("#strobe-350", {{ autoAlpha: 0, scale: 1.18 }}, {{ autoAlpha: 1, scale: 1.0, duration: 0.35, ease: "back.out(1.4)", immediateRender: false }}, {t01_s + 0.08:.2f});
master.to("#strobe-350", {{ autoAlpha: 0, duration: 0.24 }}, {t02_s - 0.25:.2f});
filmBurn({t02_s:.2f});

// === {t02_s:.2f} - {t03_s:.2f}s: EGAT PAPER DOSSIER ===
master.fromTo("#dossier-egat", {{ autoAlpha: 0, y: 70, rotation: -3 }}, {{ autoAlpha: 1, y: 0, rotation: 0, duration: 0.45, ease: "power3.out", immediateRender: false }}, {t02_s + 0.05:.2f});
master.to("#hl-1", {{ scaleX: 1, duration: 0.65, ease: "power2.out" }}, {t02_s + 0.65:.2f});
master.fromTo("#stamp-1", {{ opacity: 0, scale: 2.3 }}, {{ opacity: 1, scale: 1.0, duration: 0.35, ease: "back.out(1.8)", immediateRender: false }}, {t02_s + 1.45:.2f});
master.to("#dossier-egat", {{ autoAlpha: 0, y: -40, duration: 0.24 }}, {t03_s - 0.25:.2f});

// === {t03_s:.2f} - {t05_s:.2f}s: CAVERN STAT CARD + REAL POLAROID ===
master.fromTo("#stat-cavern", {{ autoAlpha: 0, y: -50 }}, {{ autoAlpha: 1, y: 0, duration: 0.42, ease: "power3.out", immediateRender: false }}, {t03_s + 0.05:.2f});
master.to("#bar-depth", {{ width: "100%", duration: 1.2, ease: "power2.out" }}, {t03_s + 0.45:.2f});
master.fromTo("#pol-cavern", {{ autoAlpha: 0, y: 80, rotation: -6 }}, {{ autoAlpha: 1, y: 0, rotation: -2, duration: 0.5, ease: "back.out(1.2)", immediateRender: false }}, {t03_s + 0.85:.2f});
master.to(["#stat-cavern", "#pol-cavern"], {{ autoAlpha: 0, duration: 0.24 }}, {t05_s - 0.25:.2f});
filmBurn({t05_s:.2f});

// === {t05_s:.2f} - {t07_s:.2f}s: TRUE CARTOGRAPHY GEOJSON MAP + 10x SATELLITE LOUPE ===
master.fromTo("#scene-map-v12", {{ autoAlpha: 0 }}, {{ autoAlpha: 1, duration: 0.28, immediateRender: false }}, {t05_s:.2f});
if (typeof window.buildV12MapTimeline === "function") {{
  const mapTl = window.buildV12MapTimeline(gsap, {t07_s - t05_s:.2f});
  if (mapTl) master.add(mapTl, {t05_s:.2f});
}}
master.to("#scene-map-v12", {{ autoAlpha: 0, duration: 0.25 }}, {t07_s - 0.25:.2f});
filmBurn({t07_s:.2f});

// === {t08_s:.2f} - {t09_s:.2f}s: POST-BEAT-DROP IMPACT STROBE #2 (1,000 เมกะวัตต์!) ===
master.fromTo("#strobe-1000", {{ autoAlpha: 0, scale: 1.22 }}, {{ autoAlpha: 1, scale: 1.0, duration: 0.32, ease: "back.out(1.6)", immediateRender: false }}, {t08_s:.2f});
master.to("#strobe-1000", {{ autoAlpha: 0, duration: 0.24 }}, {t09_s - 0.25:.2f});
filmBurn({t09_s:.2f});

// === {t09_s:.2f} - {t13_s:.2f}s: ANIMATED 30fps FORENSIC SVG CUTAWAY ===
master.fromTo("#scene-cutaway-v12", {{ autoAlpha: 0 }}, {{ autoAlpha: 1, duration: 0.25, immediateRender: false }}, {t09_s:.2f});
if (typeof buildLamtakongCutaway === "function") {{
  buildLamtakongCutaway(master, {t09_s:.2f}, {t13_s - t09_s:.2f});
}}
master.to("#scene-cutaway-v12", {{ autoAlpha: 0, duration: 0.25 }}, {t13_s - 0.25:.2f});
filmBurn({t13_s:.2f});

// === {t13_s:.2f} - {t14_s:.2f}s: TIMELINE DOSSIER + TURBINE POLAROID ===
master.fromTo("#dossier-timeline", {{ autoAlpha: 0, y: 60 }}, {{ autoAlpha: 1, y: 0, duration: 0.45, ease: "power3.out", immediateRender: false }}, {t13_s + 0.05:.2f});
master.to("#hl-2", {{ scaleX: 1, duration: 0.7, ease: "power2.out" }}, {t13_s + 0.75:.2f});
master.fromTo("#pol-turbine", {{ autoAlpha: 0, y: 70, rotation: 5 }}, {{ autoAlpha: 1, y: 0, rotation: 2, duration: 0.48, ease: "back.out(1.2)", immediateRender: false }}, {t13_s + 0.90:.2f});
master.to(["#dossier-timeline", "#pol-turbine"], {{ autoAlpha: 0, duration: 0.24 }}, {t14_s - 0.25:.2f});

// === {t14_s:.2f} - {t15_s:.2f}s: WIND HYDROGEN HYBRID 300 kW ===
master.fromTo("#stat-hydro", {{ autoAlpha: 0, y: -50 }}, {{ autoAlpha: 1, y: 0, duration: 0.42, ease: "power3.out", immediateRender: false }}, {t14_s + 0.05:.2f});
master.fromTo("#pol-wind", {{ autoAlpha: 0, y: 70, rotation: -5 }}, {{ autoAlpha: 1, y: 0, rotation: -1.8, duration: 0.48, ease: "back.out(1.2)", immediateRender: false }}, {t14_s + 0.55:.2f});
master.to(["#stat-hydro", "#pol-wind"], {{ autoAlpha: 0, duration: 0.24 }}, {t15_s - 0.25:.2f});
filmBurn({t15_s:.2f});

// === {t15_s:.2f} - {t16_s:.2f}s: 3 KILLER NUMBERS SUMMARY STACK ===
master.fromTo("#summary-stack", {{ autoAlpha: 0 }}, {{ autoAlpha: 1, duration: 0.25, immediateRender: false }}, {t15_s:.2f});
master.fromTo("#sum-c1", {{ opacity: 0, x: -90 }}, {{ opacity: 1, x: 0, duration: 0.40, ease: "back.out(1.4)", immediateRender: false }}, {t15_s + 0.15:.2f});
master.fromTo("#sum-c2", {{ opacity: 0, x: -90 }}, {{ opacity: 1, x: 0, duration: 0.40, ease: "back.out(1.4)", immediateRender: false }}, {t15_s + 0.95:.2f});
master.fromTo("#sum-c3", {{ opacity: 0, x: -90 }}, {{ opacity: 1, x: 0, duration: 0.40, ease: "back.out(1.4)", immediateRender: false }}, {t15_s + 1.75:.2f});
master.to("#summary-stack", {{ autoAlpha: 0, duration: 0.24 }}, {t16_s - 0.25:.2f});
filmBurn({t16_s:.2f});

// === {t16_s:.2f} - {dur:.2f}s: 2-PERSPECTIVE ENDING PANEL + PURE OPEN-ENDED QUESTION ===
master.fromTo("#ending-panel", {{ autoAlpha: 0 }}, {{ autoAlpha: 1, duration: 0.28, immediateRender: false }}, {t16_s:.2f});
master.fromTo("#end-left", {{ opacity: 0, x: -75 }}, {{ opacity: 1, x: 0, duration: 0.48, ease: "power3.out", immediateRender: false }}, {t16_s + 0.18:.2f});
master.fromTo("#end-right", {{ opacity: 0, x: 75 }}, {{ opacity: 1, x: 0, duration: 0.48, ease: "power3.out", immediateRender: false }}, {t16_s + 0.68:.2f});
master.fromTo("#end-qbox", {{ opacity: 0, y: 55, scale: 0.92 }}, {{ opacity: 1, y: 0, scale: 1, duration: 0.52, ease: "back.out(1.4)", immediateRender: false }}, {t16_s + 2.20:.2f});

// Deterministic DOM Culling + Box-Free Kinetic Subtitle Sync (ZERO position jump!)
const mapEl = document.getElementById("scene-map-v12");
const cutEl = document.getElementById("scene-cutaway-v12");
const syncState = {{ p: 0 }};

function renderOverlay(t) {{
  if (mapEl) mapEl.style.display = (t >= {t05_s - 0.2:.2f} && t <= {t07_s + 0.2:.2f}) ? "block" : "none";
  if (cutEl) cutEl.style.display = (t >= {t09_s - 0.2:.2f} && t <= {t13_s + 0.2:.2f}) ? "block" : "none";
  renderStandardSubtitles(t);
}}

master.to(syncState, {{ p: 1, duration: TOTAL_DUR, ease: "none", onUpdate: () => renderOverlay(master.time()) }}, 0);
renderOverlay(0);

window.__timelines = window.__timelines || {{}};
window.__timelines["main"] = master;
</script>
</body>
</html>
"""
    (EP / "qa/index_full_master.html.bak").write_text(html, encoding="utf-8")
    (EP / "index_full_master.html").unlink(missing_ok=True)
    (EP / "index.html").write_text(html, encoding="utf-8")
    print(f"[EP.21 HTML BUILT] duration={dur:.2f}s subtitles={len(cues)}")


if __name__ == "__main__":
    build_html()
