#!/usr/bin/env python3
"""
Verification & Visual QA Suite for HyperFrames Studio v12.3 Clarity-First Cartography.

Tests 3 real documentary map scenarios WITHOUT any manual regex/collision patches:
  Case A: EP.21 Lamtakong Underground Power Plant (tight cluster 4 pins, Before vs After ref)
  Case B: Prachin Buri -> Saraburi & Bang Pu (multi-branch truck routes, 7 Eastern provinces)
  Case C: EP.22 Nuclear Reactor Bangkok (Bang Khen -> Ongkharak Nakhon Nayok)

Renders all 3 via chrome-headless-shell + puppeteer-core at 1080x1920 (t=6.8s)
and builds `compare_before_after_v12_3.jpg` using local Prompt-ExtraBold.ttf.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

STUDIO_ROOT = Path("/home/antigravity/shc08032545/hyperframes-studio")
sys.path.insert(0, str(STUDIO_ROOT))

from v12_engine.cartography_pro import build_broadcast_map_pack  # noqa: E402

QA_ROOT = STUDIO_ROOT / "v12_demo_showcase" / "qa" / "v12_3_maps"
BEFORE_EP21_IMG = STUDIO_ROOT / "ep21_lamtakong_underground_power" / "assets" / "map_v12" / "_preview_map.png"
FONT_BOLD = STUDIO_ROOT / "v12_engine" / "assets" / "fonts" / "Prompt-ExtraBold.ttf"
FONT_MED = STUDIO_ROOT / "v12_engine" / "assets" / "fonts" / "Prompt-SemiBold.ttf"


def build_three_cases() -> list[dict[str, Any]]:
    QA_ROOT.mkdir(parents=True, exist_ok=True)
    cases: list[dict[str, Any]] = []

    # ------------------------------------------------------------------
    # Case A: EP.21 Exact Coordinates (NO manual collision or Thai hacks!)
    # ------------------------------------------------------------------
    case_a_dir = QA_ROOT / "case_a_ep21"
    pack_a = build_broadcast_map_pack(
        out_dir=case_a_dir,
        pins=[
            {
                "id": "khao_yai_thiang",
                "label": "อ่างบนเขายายเที่ยง",
                "sublabel": "จุดเก็บน้ำบนเขา • กังหันลม",
                "lat": 14.812,
                "lon": 101.564,
                "primary": True,
                "color": "#FF3B30",
            },
            {
                "id": "underground_cavern",
                "label": "โถงโรงไฟฟ้าใต้ดิน 350 ม.",
                "sublabel": "กำลังผลิต 1,000 เมกะวัตต์",
                "lat": 14.835,
                "lon": 101.562,
                "primary": True,
                "color": "#F59E0B",
            },
            {
                "id": "lamtakong_dam",
                "label": "เขื่อนลำตะคอง",
                "sublabel": "อ่างล่าง • อ.สีคิ้ว นครราชสีมา",
                "lat": 14.863,
                "lon": 101.560,
                "primary": False,
                "color": "#38BDF8",
            },
            {
                "id": "grid_230kv",
                "label": "สายส่ง 230 กิโลโวลต์",
                "sublabel": "ส่งไฟฟ้าเชื่อมสู่ จ.สระบุรี",
                "lat": 14.880,
                "lon": 101.400,
                "primary": False,
                "color": "#FACC15",
            },
        ],
        highlight_provinces=["Nakhon Ratchasima", "Saraburi"],
        primary_provinces=["Nakhon Ratchasima"],
        routes=[
            {
                "id": "water_power_corridor",
                "label": "แนวอุโมงค์น้ำและสายส่งไฟ",
                "color": "#F59E0B",
                "coords": [
                    (14.812, 101.564),
                    (14.835, 101.562),
                    (14.863, 101.560),
                    (14.880, 101.400),
                    (14.745, 101.185),
                    (14.535, 100.920),
                ],
            }
        ],
        loupe_target={
            "lat": 14.812,
            "lon": 101.564,
            "label": "อ่างบนเขายายเที่ยง",
            "sublabel": "อ.สีคิ้ว จ.นครราชสีมา",
        },
        title_badge="โรงไฟฟ้าใต้ดินลำตะคอง (นครราชสีมา → สระบุรี)",
        subtitle_badge="สูบน้ำขึ้นเขาเวลากลางคืน ปล่อยปั่นไฟในโถงลึก 350 เมตร",
        source_credit="แผนที่ดาวเทียมและขอบเขตจังหวัดไทย • กฟผ.",
    )
    cases.append({"name": "Case A (EP.21 ลำตะคอง)", "dir": case_a_dir, "out_png": QA_ROOT / "case_a_ep21_v12_3.png", "pack": pack_a})

    # ------------------------------------------------------------------
    # Case B: Prachin Buri -> Saraburi & Bang Pu (Multi-branch Eastern)
    # ------------------------------------------------------------------
    case_b_dir = QA_ROOT / "case_b_east"
    pack_b = build_broadcast_map_pack(
        out_dir=case_b_dir,
        pins=[
            {
                "id": "prachin_kabin",
                "label": "ไร่ข้าวโพด อ.กบินทร์บุรี",
                "sublabel": "จุดต้นทาง จ.ปราจีนบุรี",
                "lat": 13.951,
                "lon": 101.718,
                "primary": True,
                "color": "#FF3B30",
            },
            {
                "id": "saraburi",
                "label": "เตาเผา อ.แก่งคอย",
                "sublabel": "ปลายทางสายเหนือ จ.สระบุรี",
                "lat": 14.529,
                "lon": 100.910,
                "primary": False,
                "color": "#F59E0B",
            },
            {
                "id": "bangpu_samutprakan",
                "label": "นิคมฯ บางปู สมุทรปราการ",
                "sublabel": "ปลายทางสายตะวันตก ชายฝั่งอ่าวไทย",
                "lat": 13.538,
                "lon": 100.648,
                "primary": False,
                "color": "#38BDF8",
            },
        ],
        highlight_provinces=["Prachin Buri", "Saraburi", "Samut Prakan", "Chachoengsao", "Chon Buri", "Rayong", "Sa Kaeo"],
        primary_provinces=["Prachin Buri"],
        routes=[
            {
                "id": "prachin_to_saraburi",
                "label": "เส้นทางสู่สระบุรี",
                "color": "#F59E0B",
                "icon": "truck",
                "coords": [(13.951, 101.718), (14.055, 101.372), (14.206, 101.213), (14.415, 100.955), (14.529, 100.910)],
            },
            {
                "id": "prachin_to_bangpu",
                "label": "เส้นทางสู่บางปู",
                "color": "#38BDF8",
                "icon": "truck",
                "coords": [(13.951, 101.718), (13.918, 101.575), (13.748, 101.355), (13.690, 101.077), (13.595, 100.840), (13.538, 100.648)],
            },
        ],
        loupe_target={
            "lat": 13.951,
            "lon": 101.718,
            "label": "จุดฝังกลบ 20 ไร่ ปราจีนบุรี",
            "sublabel": "ต.ลาดตะเคียน อ.กบินทร์บุรี",
        },
        title_badge="แกะรอยขยะอิเล็กทรอนิกส์ ปราจีนบุรี → สระบุรี · บางปู",
        subtitle_badge="เชื่อม 2 เส้นทางขนส่งข้ามภาคตะวันออกและภาคกลาง",
    )
    cases.append({"name": "Case B (Eastern Corridor)", "dir": case_b_dir, "out_png": QA_ROOT / "case_b_east_v12_3.png", "pack": pack_b})

    # ------------------------------------------------------------------
    # Case C: EP.22 Preview — Nuclear Research Reactor Bangkok -> Ongkharak
    # ------------------------------------------------------------------
    case_c_dir = QA_ROOT / "case_c_reactor"
    pack_c = build_broadcast_map_pack(
        out_dir=case_c_dir,
        pins=[
            {
                "id": "bkk_reactor",
                "label": "เตาปฏิกรณ์วิจัย ปปว-1/1",
                "sublabel": "บางเขน เขตจตุจักร • เดินเครื่องตั้งแต่ปี 2505",
                "lat": 13.845,
                "lon": 100.577,
                "primary": True,
                "color": "#FF3B30",
            },
            {
                "id": "ongkharak_site",
                "label": "โครงการเตาใหม่ 20 เมกะวัตต์",
                "sublabel": "อ.องครักษ์ จ.นครนายก (ข้อพิพาท)",
                "lat": 14.122,
                "lon": 101.005,
                "primary": False,
                "color": "#F59E0B",
            },
        ],
        highlight_provinces=["Bangkok", "Nakhon Nayok"],
        primary_provinces=["Bangkok"],
        routes=[
            {
                "id": "bkk_to_ongkharak",
                "label": "เปรียบเทียบระยะห่างจาก กทม.",
                "color": "#FACC15",
                "coords": [(13.845, 100.577), (14.000, 100.785), (14.122, 101.005)],
            }
        ],
        loupe_target={
            "lat": 13.845,
            "lon": 100.577,
            "label": "เตาปฏิกรณ์กลางกรุงเทพฯ",
            "sublabel": "ริมถนนวิภาวดีฯ เขตจตุจักร",
        },
        title_badge="เตาปฏิกรณ์นิวเคลียร์วิจัยกลางกรุงเทพฯ นานกว่า 64 ปี",
        subtitle_badge="จากพื้นที่บางเขน (2 เมกะวัตต์) เทียบแผนขยายสู่องครักษ์ (20 เมกะวัตต์)",
        source_credit="สำนักงานปรมาณูเพื่อสันติ • แผนที่ประเทศไทย",
    )
    cases.append({"name": "Case C (EP.22 Reactor Preview)", "dir": case_c_dir, "out_png": QA_ROOT / "case_c_bkk_reactor_v12_3.png", "pack": pack_c})

    return cases


def render_screenshots(cases: list[dict[str, Any]]) -> None:
    """Serve STUDIO_ROOT over ephemeral HTTP and screenshot all 3 cases via chrome-headless-shell."""
    render_list = [
        {
            "url_path": "/" + str((Path(c["dir"]) / "map_scene.html").relative_to(STUDIO_ROOT)).replace("\\", "/"),
            "out_png": str(c["out_png"]),
        }
        for c in cases
    ]

    node_script = """
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { createRequire } from 'node:module';

const require = createRequire('/opt/nvm/versions/node/v22.23.5/lib/node_modules/hyperframes/package.json');
const puppeteer = require('puppeteer-core');

const rootDir = process.argv[2];
const targets = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));

function findChromeBinary() {
  const cacheRoot = '/home/antigravity/.cache/hyperframes/chrome/chrome-headless-shell';
  if (fs.existsSync(cacheRoot)) {
    for (const ver of fs.readdirSync(cacheRoot).sort().reverse()) {
      const cand = path.join(cacheRoot, ver, 'chrome-headless-shell-linux64', 'chrome-headless-shell');
      if (fs.existsSync(cand)) return cand;
    }
  }
  for (const cand of ['/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser']) {
    if (fs.existsSync(cand)) return cand;
  }
  throw new Error('Browser binary not found');
}

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.ttf': 'font/ttf',
};

const server = http.createServer((req, res) => {
  const urlPath = decodeURIComponent((req.url || '/').split('?')[0]);
  const filePath = path.join(rootDir, urlPath.replace(/^\\/+/, ''));
  if (!filePath.startsWith(rootDir) || !fs.existsSync(filePath) || fs.statSync(filePath).isDirectory()) {
    res.writeHead(404);
    res.end('Not found');
    return;
  }
  const ext = path.extname(filePath).toLowerCase();
  res.writeHead(200, { 'Content-Type': MIME[ext] || 'application/octet-stream' });
  fs.createReadStream(filePath).pipe(res);
});

await new Promise((r) => server.listen(0, '127.0.0.1', r));
const port = server.address().port;

const browser = await puppeteer.launch({
  executablePath: findChromeBinary(),
  headless: true,
  args: ['--no-sandbox', '--disable-setuid-sandbox', '--disable-dev-shm-usage'],
});

try {
  const page = await browser.newPage();
  await page.setViewport({ width: 1080, height: 1920, deviceScaleFactor: 1 });
  for (const t of targets) {
    await page.goto(`http://127.0.0.1:${port}${t.url_path}`, { waitUntil: 'networkidle0', timeout: 30000 });
    await page.evaluate(async () => {
      if (document.fonts && document.fonts.ready) await document.fonts.ready;
      if (window.v12Timeline) {
        window.v12Timeline.seek(6.8, false).pause();
      }
    });
    await new Promise((r) => setTimeout(r, 150));
    await page.screenshot({ path: t.out_png, type: 'png' });
    console.log('Rendered:', t.out_png);
  }
} finally {
  await browser.close();
  server.close();
}
"""
    with tempfile.NamedTemporaryFile("w", suffix=".mjs", delete=False, encoding="utf-8") as nf:
        nf.write(node_script)
        script_path = nf.name
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as jf:
        json.dump(render_list, jf, ensure_ascii=False)
        json_path = jf.name

    try:
        subprocess.run(["node", script_path, str(STUDIO_ROOT), json_path], check=True)
    finally:
        Path(script_path).unlink(missing_ok=True)
        Path(json_path).unlink(missing_ok=True)


def build_before_after_comparison(after_png: Path, out_jpg: Path) -> None:
    """Create crisp side-by-side Before (v12.0 EP.21) vs After (v12.3 Clarity-First) comparison."""
    before_img = Image.open(BEFORE_EP21_IMG).convert("RGB")
    after_img = Image.open(after_png).convert("RGB")

    # Panel crop focusing on primary visual framing + whole 9:16 portrait scaled cleanly
    panel_w = 540
    panel_h = 960
    gap = 28
    pad_x = 28
    header_h = 96
    footer_h = 34

    canvas_w = pad_x * 2 + panel_w * 2 + gap
    canvas_h = header_h + panel_h + footer_h
    canvas = Image.new("RGB", (canvas_w, canvas_h), (8, 14, 25))
    draw = ImageDraw.Draw(canvas)

    f_title = ImageFont.truetype(str(FONT_BOLD), 30)
    f_sub = ImageFont.truetype(str(FONT_MED), 20)

    before_resized = before_img.resize((panel_w, panel_h), Image.Resampling.LANCZOS)
    after_resized = after_img.resize((panel_w, panel_h), Image.Resampling.LANCZOS)

    x_left = pad_x
    x_right = pad_x + panel_w + gap
    y_img = header_h

    canvas.paste(before_resized, (x_left, y_img))
    canvas.paste(after_resized, (x_right, y_img))

    # Crisp borders & header banners
    draw.rounded_rectangle([x_left, 18, x_left + panel_w, 82], radius=12, fill=(127, 29, 29), outline=(252, 165, 165), width=2)
    draw.text((x_left + panel_w // 2, 50), "ก่อนอัปเกรด (v12.0 EP.21 เดิม)", font=f_title, fill=(255, 255, 255), anchor="mm")

    draw.rounded_rectangle([x_right, 18, x_right + panel_w, 82], radius=12, fill=(6, 78, 59), outline=(110, 231, 183), width=2)
    draw.text((x_right + panel_w // 2, 50), "หลังอัปเกรด (v12.3 เข้าใจง่าย)", font=f_title, fill=(255, 255, 255), anchor="mm")

    draw.rectangle([x_left - 1, y_img - 1, x_left + panel_w, y_img + panel_h], outline=(71, 85, 105), width=2)
    draw.rectangle([x_right - 1, y_img - 1, x_right + panel_w, y_img + panel_h], outline=(250, 204, 21), width=3)

    draw.text(
        (canvas_w // 2, canvas_h - 17),
        "HyperFrames Studio v12.3 • แผนที่ย่อย 77 จังหวัด + ระยะห่าง กทม. + ลำดับเลข 1-2-3 + ไร้ป้ายทับซ้อน + ช่องซับด้านล่างโล่ง 100%",
        font=f_sub,
        fill=(253, 230, 138),
        anchor="mm",
    )

    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_jpg, quality=92)
    print("Comparison saved:", out_jpg)


def main() -> None:
    cases = build_three_cases()
    for c in cases:
        qa = c["pack"]["layout_qa"]
        loc = c["pack"]["mini_locator"]
        print(f"\n[{c['name']}]")
        print("  layout_qa   :", json.dumps(qa, ensure_ascii=False))
        print("  mini_locator:", json.dumps({k: loc[k] for k in ("region_th", "bangkok_distance_km", "footer_text")}, ensure_ascii=False))
        print("  viewport    :", json.dumps(c["pack"]["viewport"]))
        assert qa["passed"], f"QA failed for {c['name']}: {qa}"
        assert qa["english_tokens"] == [], f"English tokens leaked: {qa['english_tokens']}"
        assert qa["pin_overlaps"] == 0, f"Pin overlaps detected: {qa['pin_overlaps']}"
        assert qa["loupe_overlaps"] == 0, f"Loupe overlaps detected: {qa['loupe_overlaps']}"
        assert qa["edge_clips"] == 0, f"Edge clips detected: {qa['edge_clips']}"
        assert qa["max_element_y"] <= 1395.0, f"Max element Y exceeded 1395: {qa['max_element_y']}"

    render_screenshots(cases)
    build_before_after_comparison(cases[0]["out_png"], QA_ROOT / "compare_before_after_v12_3.jpg")
    print("\nALL 3 CASES PASSED AUTOMATED LAYOUT + RENDER QA!")


if __name__ == "__main__":
    main()
