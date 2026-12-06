#!/usr/bin/env python3
"""
HyperFrames Studio v9.0 — Multi-Platform 5-Slide Editorial Carousel Generator
Turns one episode JSON spec into 5 crisp 4:5 (1080x1350) editorial slides ready for
TikTok Photo Mode, Instagram Carousel, and Facebook Album + a 5-slide contact preview!
"""

import argparse
import base64
import html
import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image

ENGINE_DIR = Path(__file__).resolve().parent
BRAND = json.loads((ENGINE_DIR / "brand_kit.json").read_text(encoding="utf-8"))
CHROME = "/usr/bin/google-chrome"


def img_to_uri(path: Path | None) -> str:
    if not path or not path.exists():
        return ""
    ext = path.suffix.lower().lstrip(".")
    mime = "image/jpeg" if ext in ("jpg", "jpeg") else "image/png"
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode('ascii')}"


def render_slide(html_str: str, out_jpg: Path, width: int = 1080, height: int = 1350) -> None:
    with tempfile.TemporaryDirectory(prefix="hf_car_") as tmp:
        hf = Path(tmp) / "slide.html"
        pf = Path(tmp) / "slide.png"
        hf.write_text(html_str, encoding="utf-8")
        subprocess.run(
            [
                CHROME, "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
                f"--window-size={width},{height}", "--virtual-time-budget=2200",
                f"--screenshot={pf}", f"file://{hf}",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        out_jpg.parent.mkdir(parents=True, exist_ok=True)
        Image.open(pf).convert("RGB").save(str(out_jpg), format="JPEG", quality=93, optimize=True)


def build_slide_html(slide: dict[str, Any], index: int, total: int, bg_uri: str = "") -> str:
    p = BRAND["palette"]
    wm = BRAND["channel"]["watermark_text"]
    kind = slide.get("kind", "editorial")
    kicker = html.escape(slide.get("kicker", ""))
    headline = html.escape(slide.get("headline", ""))
    body = html.escape(slide.get("body", ""))
    stat = html.escape(slide.get("stat", ""))
    source = html.escape(slide.get("source", ""))

    bg_block = f'<img class="bg" src="{bg_uri}" /><div class="scrim"></div>' if bg_uri else '<div class="grid"></div>'
    if kind == "paper":
        inner = f"""
        <div class="paper-card">
          <div class="paper-top"><span>{kicker}</span><span>{index}/{total}</span></div>
          <div class="paper-h">{headline}</div>
          {f'<div class="paper-stat">{stat}</div>' if stat else ''}
          <div class="paper-b">{body}</div>
          {f'<div class="paper-src">ที่มา: {source}</div>' if source else ''}
        </div>"""
    else:
        inner = f"""
        <div class="dark-card">
          <div class="kicker">{kicker}</div>
          {f'<div class="hero-stat">{stat}</div>' if stat else ''}
          <div class="h1">{headline}</div>
          {f'<div class="body">{body}</div>' if body else ''}
          {f'<div class="src">ที่มา: {source}</div>' if source else ''}
        </div>"""

    swipe = "ปัดซ้ายเพื่ออ่านต่อ →" if index < total else "คอมเมนต์มุมมองของคุณไว้ด้านล่าง 👇"
    return f"""<!DOCTYPE html>
<html lang="th"><head><meta charset="utf-8"/>
<style>
@import url('https://fonts.googleapis.com/css2?family=Noto+Sans+Thai:wght@500;700;800;900&family=Noto+Serif+Thai:wght@600;900&display=swap');
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
html, body {{ width: 1080px; height: 1350px; overflow: hidden; background: {p["obsidian_bg"]}; color: {p["ink_light"]}; font-family: 'Noto Sans Thai', sans-serif; position: relative; }}
.bg {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; filter: contrast(1.08) brightness(0.68); }}
.scrim {{ position: absolute; inset: 0; background: linear-gradient(180deg, rgba(18,19,22,0.45) 0%, rgba(18,19,22,0.75) 60%, rgba(18,19,22,0.95) 100%); }}
.grid {{ position: absolute; inset: 0; background-color: #16181D; background-image: linear-gradient(rgba(244,239,230,0.05) 1px, transparent 1px), linear-gradient(90deg, rgba(244,239,230,0.05) 1px, transparent 1px); background-size: 44px 44px; }}
.topbar {{ position: absolute; top: 56px; left: 64px; right: 64px; z-index: 10; display: flex; justify-content: space-between; align-items: center; }}
.wm {{ font-size: 26px; font-weight: 800; color: rgba(245,242,235,0.85); border-left: 5px solid {p["signal_red"]}; padding-left: 14px; }}
.pg {{ font-size: 24px; font-weight: 800; color: {p["archival_amber"]}; background: rgba(18,19,22,0.72); padding: 6px 16px; border-radius: 6px; }}
.dark-card {{ position: absolute; left: 64px; right: 64px; bottom: 150px; z-index: 10; }}
.kicker {{ display: inline-block; background: {p["signal_red"]}; color: #FFFFFF; font-size: 28px; font-weight: 800; padding: 8px 20px; border-radius: 5px; margin-bottom: 22px; }}
.hero-stat {{ font-size: 118px; font-weight: 900; line-height: 1.0; color: {p["archival_amber"]}; margin-bottom: 16px; }}
.h1 {{ font-size: 62px; font-weight: 900; line-height: 1.18; color: #FFFFFF; margin-bottom: 20px; }}
.body {{ font-size: 34px; font-weight: 500; line-height: 1.48; color: #E2E6EC; }}
.src {{ margin-top: 24px; font-size: 22px; color: {p["muted_ash"]}; }}
.paper-card {{ position: absolute; left: 64px; right: 64px; top: 185px; z-index: 10; background: {p["archival_paper"]}; color: {p["ink_dark"]}; border-top: 14px solid {p["signal_red"]}; padding: 48px 50px; box-shadow: 0 24px 48px rgba(0,0,0,0.45); }}
.paper-top {{ display: flex; justify-content: space-between; font-size: 24px; font-weight: 800; color: {p["signal_red"]}; border-bottom: 2px solid {p["ink_dark"]}; padding-bottom: 14px; margin-bottom: 26px; }}
.paper-h {{ font-family: 'Noto Serif Thai', serif; font-size: 54px; font-weight: 900; line-height: 1.24; color: {p["ink_dark"]}; margin-bottom: 24px; }}
.paper-stat {{ font-size: 92px; font-weight: 900; color: {p["signal_red"]}; margin-bottom: 18px; }}
.paper-b {{ font-size: 34px; font-weight: 600; line-height: 1.54; color: #2A2C32; }}
.paper-src {{ margin-top: 28px; padding-top: 18px; border-top: 1px solid {p["paper_border"]}; font-size: 22px; color: #5C6068; }}
.footer {{ position: absolute; left: 64px; right: 64px; bottom: 52px; z-index: 10; display: flex; justify-content: space-between; font-size: 24px; font-weight: 700; color: rgba(245,242,235,0.75); }}
</style></head>
<body>
  {bg_block}
  <div class="topbar"><div class="wm">{html.escape(wm)}</div><div class="pg">{index} / {total}</div></div>
  {inner}
  <div class="footer"><span>สารคดีสืบสวนเรื่องลับไทย</span><span>{swipe}</span></div>
</body></html>"""


def generate_carousel(spec: dict[str, Any], out_dir: Path) -> dict[str, Any]:
    slides = spec["slides"]
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    for idx, sl in enumerate(slides, start=1):
        bg_path = Path(sl["image"]) if sl.get("image") else None
        out_jpg = out_dir / f"slide_{idx:02d}.jpg"
        render_slide(build_slide_html(sl, idx, len(slides), img_to_uri(bg_path)), out_jpg)
        paths.append(out_jpg)

    # Create 5-slide strip preview
    thumb_w, thumb_h = 360, 450
    sheet = Image.new("RGB", (thumb_w * len(paths) + 20 * (len(paths) + 1), thumb_h + 40), (20, 22, 26))
    for i, pth in enumerate(paths):
        im = Image.open(pth).resize((thumb_w, thumb_h), Image.Resampling.LANCZOS)
        sheet.paste(im, (20 + i * (thumb_w + 20), 20))
    preview = out_dir / "carousel_preview_strip.jpg"
    sheet.save(str(preview), format="JPEG", quality=92)
    return {"slides": [str(p) for p in paths], "preview_strip": str(preview), "count": len(paths)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate 5-slide 4:5 editorial carousel")
    parser.add_argument("--spec", required=True, help="JSON with {slides: [{kind, kicker, headline, body, stat, source, image}]}")
    parser.add_argument("--out-dir", required=True)
    args = parser.parse_args()
    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    res = generate_carousel(spec, Path(args.out_dir))
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
