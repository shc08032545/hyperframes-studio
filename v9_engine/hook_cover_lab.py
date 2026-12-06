#!/usr/bin/env python3
"""
HyperFrames Studio v9.0 — Hook 3s & A/B Cover Preview Lab
Generates:
  1. Cover A (Investigative Dramatic — bold Signal Red kicker + high-contrast dark scrim)
  2. Cover B (Mystery Curiosity — warm archival paper strip + Archival Amber accent)
  3. Side-by-side A/B Preview with dashed TikTok/Reels 3:4 Profile Grid Safe-Zone guide
     (y=240..1680 on 1080x1920) so headlines NEVER get clipped on profile grids!
  4. Optional 3-second Opening Hook frame strip via hyperframes snapshot
"""

import argparse
import base64
import html
import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

ENGINE_DIR = Path(__file__).resolve().parent
BRAND = json.loads((ENGINE_DIR / "brand_kit.json").read_text(encoding="utf-8"))
CHROME = "/usr/bin/google-chrome"


def img_to_data_uri(path: Path) -> str:
    ext = path.suffix.lower().lstrip(".")
    mime = "image/jpeg" if ext in ("jpg", "jpeg") else "image/png"
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def render_html_to_jpg(html_str: str, out_jpg: Path, width: int = 1080, height: int = 1920) -> None:
    with tempfile.TemporaryDirectory(prefix="hf_cover_") as tmp:
        html_file = Path(tmp) / "cover.html"
        png_file = Path(tmp) / "cover.png"
        html_file.write_text(html_str, encoding="utf-8")
        subprocess.run(
            [
                CHROME,
                "--headless=new",
                "--no-sandbox",
                "--disable-gpu",
                "--hide-scrollbars",
                f"--window-size={width},{height}",
                "--virtual-time-budget=2500",
                f"--screenshot={png_file}",
                f"file://{html_file}",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        out_jpg.parent.mkdir(parents=True, exist_ok=True)
        Image.open(png_file).convert("RGB").save(str(out_jpg), format="JPEG", quality=93, optimize=True)


def build_cover_html(
    bg_uri: str,
    kicker: str,
    line1: str,
    line2: str,
    variant: str = "A",
) -> str:
    p = BRAND["palette"]
    wm = BRAND["channel"]["watermark_text"]
    if variant == "A":
        # Variant A: Investigative Dramatic (centered inside 3:4 safe zone y=240..1680)
        accent = p["signal_red"]
        card_css = f"""
        .headline-wrap {{
          position: absolute; left: 68px; right: 68px; bottom: 340px; z-index: 5;
        }}
        .kicker {{
          display: inline-block; background: {accent}; color: #FFFFFF;
          font-size: 36px; font-weight: 900; padding: 10px 26px; border-radius: 6px;
          margin-bottom: 22px;
        }}
        .h1 {{
          font-size: 92px; font-weight: 900; line-height: 1.12; color: #FFFFFF;
          text-shadow: 0 8px 28px rgba(0,0,0,0.88);
        }}
        .h2 {{
          font-size: 92px; font-weight: 900; line-height: 1.12; color: {p["archival_amber"]};
          text-shadow: 0 8px 28px rgba(0,0,0,0.88); margin-top: 8px;
        }}
        """
    else:
        # Variant B: Editorial Magazine Paper Strip (Mystery / Untold Fact — super crisp in 3:4 grid)
        card_css = f"""
        .headline-wrap {{
          position: absolute; left: 56px; right: 56px; bottom: 350px; z-index: 5;
          background: {p["archival_paper"]}; color: {p["ink_dark"]};
          border-left: 16px solid {p["signal_red"]};
          padding: 36px 40px 42px 40px;
          box-shadow: 0 24px 48px rgba(0,0,0,0.62);
          transform: rotate(-1deg);
        }}
        .kicker {{
          display: inline-block; background: {p["ink_dark"]}; color: {p["archival_amber"]};
          font-size: 32px; font-weight: 800; padding: 8px 20px; margin-bottom: 18px;
        }}
        .h1 {{
          font-size: 78px; font-weight: 900; line-height: 1.14; color: {p["ink_dark"]};
        }}
        .h2 {{
          font-size: 78px; font-weight: 900; line-height: 1.14; color: {p["signal_red"]};
          margin-top: 8px;
        }}
        """

    return f"""<!DOCTYPE html>
<html lang="th"><head><meta charset="utf-8"/>
<style>
@import url('https://fonts.googleapis.com/css2?family=Noto+Sans+Thai:wght@700;800;900&display=swap');
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
html, body {{ width: 1080px; height: 1920px; overflow: hidden; background: #121316; font-family: 'Noto Sans Thai', sans-serif; }}
.bg {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; filter: contrast(1.10) brightness(0.84); }}
.scrim {{ position: absolute; inset: 0; background: linear-gradient(180deg, rgba(18,19,22,0.35) 0%, rgba(18,19,22,0.08) 38%, rgba(18,19,22,0.88) 78%, rgba(18,19,22,0.96) 100%); }}
.wm {{ position: absolute; top: 280px; right: 64px; z-index: 6; font-size: 28px; font-weight: 800; color: rgba(245,242,235,0.72); border-left: 5px solid {p["signal_red"]}; padding-left: 14px; }}
{card_css}
</style></head>
<body>
  <img class="bg" src="{bg_uri}" />
  <div class="scrim"></div>
  <div class="wm">{html.escape(wm)}</div>
  <div class="headline-wrap">
    <div class="kicker">{html.escape(kicker)}</div>
    <div class="h1">{html.escape(line1)}</div>
    <div class="h2">{html.escape(line2)}</div>
  </div>
</body></html>"""


def create_ab_safezone_preview(cover_a: Path, cover_b: Path, out_preview: Path) -> None:
    """Create side-by-side comparison with 3:4 TikTok/Reels Profile Grid Safe-Zone border."""
    im_a = Image.open(cover_a).convert("RGB").resize((540, 960), Image.Resampling.LANCZOS)
    im_b = Image.open(cover_b).convert("RGB").resize((540, 960), Image.Resampling.LANCZOS)
    sheet = Image.new("RGB", (1140, 1040), (20, 22, 26))
    sheet.paste(im_a, (20, 60))
    sheet.paste(im_b, (580, 60))

    draw = ImageDraw.Draw(sheet)
    # 3:4 profile crop box on 540x960 is y=120..840 (scaled from y=240..1680 on 1080x1920)
    for x0, label in [(20, "COVER A: INVESTIGATIVE (3:4 SAFE ZONE = YELLOW)"), (580, "COVER B: EDITORIAL PAPER (3:4 SAFE ZONE = YELLOW)")]:
        draw.text((x0 + 8, 22), label, fill=(245, 242, 235))
        draw.rectangle([x0 + 2, 60 + 120, x0 + 538, 60 + 840], outline=(245, 200, 66), width=3)

    out_preview.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(str(out_preview), format="JPEG", quality=92)


def generate_ab_covers(
    hero_image: Path,
    out_dir: Path,
    kicker_a: str,
    line1_a: str,
    line2_a: str,
    kicker_b: str | None = None,
    line1_b: str | None = None,
    line2_b: str | None = None,
) -> dict[str, str]:
    bg_uri = img_to_data_uri(hero_image)
    out_dir.mkdir(parents=True, exist_ok=True)
    cover_a = out_dir / "cover_A_investigative.jpg"
    cover_b = out_dir / "cover_B_editorial.jpg"
    preview = out_dir / "cover_ab_safezone_preview.jpg"

    render_html_to_jpg(build_cover_html(bg_uri, kicker_a, line1_a, line2_a, "A"), cover_a)
    render_html_to_jpg(
        build_cover_html(bg_uri, kicker_b or kicker_a, line1_b or line1_a, line2_b or line2_a, "B"),
        cover_b,
    )
    create_ab_safezone_preview(cover_a, cover_b, preview)
    return {
        "cover_a": str(cover_a),
        "cover_b": str(cover_b),
        "ab_preview": str(preview),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate A/B 9:16 Covers + 3:4 Safe Zone preview")
    parser.add_argument("--hero", required=True, help="Background hero image path")
    parser.add_argument("--out-dir", required=True, help="Output directory")
    parser.add_argument("--kicker-a", required=True)
    parser.add_argument("--line1-a", required=True)
    parser.add_argument("--line2-a", required=True)
    parser.add_argument("--kicker-b")
    parser.add_argument("--line1-b")
    parser.add_argument("--line2-b")
    args = parser.parse_args()

    res = generate_ab_covers(
        Path(args.hero),
        Path(args.out_dir),
        args.kicker_a,
        args.line1_a,
        args.line2_a,
        args.kicker_b,
        args.line1_b,
        args.line2_b,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
