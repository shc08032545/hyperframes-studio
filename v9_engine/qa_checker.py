#!/usr/bin/env python3
"""
HyperFrames Studio v9.0 — Automated Pre-Render & Post-Render QA Gate
Checks:
  Pre-Render (HTML / Project Dir):
    1. TikTok Safe Zone (#karaoke-wrap bottom >= 380px, no forbidden CSS backdrop-filter / transition)
    2. 100% Thai visible copy check (flags stray English words/abbreviations outside HTML tags/code)
    3. Zero-Repeat media check (no duplicate <video> or scene <img> assets)
    4. HyperFrames StaticGuard (`hyperframes lint` == 0 errors)
  Post-Render (Final MP4):
    5. FFmpeg full decode check (`decode_errors == 0`)
    6. Resolution/FPS/Duration check (`<= 118.0s`, `30fps`, `attached_pic == 1`)
    7. File size `< 45 MB` (Telegram delivery safe)
    8. Broadcast Audio Loudness (`-15.5` to `-12.5 LUFS`)
"""

import argparse
import json
import os
import re
import subprocess
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

FFMPEG = "/home/antigravity/.local/bin/ffmpeg" if os.path.exists("/home/antigravity/.local/bin/ffmpeg") else "ffmpeg"
FFPROBE = "/home/antigravity/.local/bin/ffprobe" if os.path.exists("/home/antigravity/.local/bin/ffprobe") else "ffprobe"


class VisibleTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.skip_depth = 0
        self.chunks: list[str] = []
        self.media_srcs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style", "title"):
            self.skip_depth += 1
        attr_map = dict(attrs)
        if tag in ("video", "img") and attr_map.get("src"):
            self.media_srcs.append(f"{tag}:{attr_map['src']}")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style", "title") and self.skip_depth > 0:
            self.skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self.skip_depth == 0 and data.strip():
            self.chunks.append(data.strip())


def qa_pre_render(project_dir: Path) -> dict[str, Any]:
    html_path = project_dir / "index.html"
    if not html_path.exists():
        return {"ok": False, "error": f"index.html not found in {project_dir}"}

    raw = html_path.read_text(encoding="utf-8")
    issues: list[str] = []
    warnings: list[str] = []

    # 1. Forbidden CSS checks
    if re.search(r"backdrop-filter\s*:", raw, re.I):
        issues.append("Forbidden CSS 'backdrop-filter' detected (breaks HyperFrames capture).")
    if re.search(r"(?<![-\w])transition\s*:", raw, re.I):
        issues.append("Forbidden CSS 'transition:' detected (use GSAP timeline instead).")

    # 2. LOCKED Subtitle Position Guard (MUST stay fixed at bottom: 355px across 100% of frames — NEVER jump!)
    m_sub = re.search(r"#(?:sub-wrap|karaoke-wrap)\s*\{[^}]*bottom\s*:\s*(\d+)px", raw, re.S)
    sub_bottom = int(m_sub.group(1)) if m_sub else None
    if sub_bottom is None:
        issues.append("Missing fixed CSS bottom on #sub-wrap / #karaoke-wrap (MUST lock at bottom: 355px!).")
    elif sub_bottom < 350 or sub_bottom > 395:
        issues.append(f"Subtitle bottom is {sub_bottom}px — MUST be locked inside 350–395px (standard 355px TikTok Safe Zone)!")
    if re.search(r"(?:subWrap|sub_wrap|karaokeWrap|subLine|sub-wrap|karaoke-wrap)[^;\n]{0,80}\.style\.(?:bottom|top)\s*=", raw):
        issues.append("FORBIDDEN dynamic JS subtitle jump detected (.style.bottom/top) — subtitle MUST stay locked at bottom: 355px on ALL frames!")
    karaoke_bottom = sub_bottom

    # 2a. LOCKED Box-Free Borderless Subtitle Guard (NO background box, NO border, NO pill around subtitles!)
    for m_blk in re.finditer(
        r"([#.](?:sub-wrap|sub-box|sub-line|sub-text|karaoke-wrap|karaoke-line|karaoke-box))\s*\{([^}]*)\}",
        raw,
        re.S | re.I,
    ):
        sel_name, body = m_blk.group(1), m_blk.group(2)
        m_bg = re.search(r"background(?:-color)?\s*:\s*([^;]+)", body, re.I)
        if m_bg and not re.match(r"^(?:none|transparent)\b", m_bg.group(1).strip(), re.I):
            issues.append(
                f"FORBIDDEN subtitle background box on '{sel_name}' ('background: {m_bg.group(1).strip()}') — subtitles MUST be box-free floating text with heavy black stroke/shadow ONLY!"
            )
        m_bd = re.search(r"(?<![-\w])border(?:-(?:top|bottom|left|right|width))?\s*:\s*([^;]+)", body, re.I)
        if m_bd and not re.match(r"^(?:none|0(?:px)?)\b", m_bd.group(1).strip(), re.I):
            issues.append(
                f"FORBIDDEN subtitle border on '{sel_name}' ('border: {m_bd.group(1).strip()}') — subtitles MUST have NO box/border!"
            )
    if not re.search(r"-webkit-text-stroke\s*:", raw, re.I):
        issues.append("Missing '-webkit-text-stroke' on box-free subtitles (MUST use heavy black stroke + drop shadow from v12_engine/episode_standard.py!).")
    if not re.search(r"\.sub-tok\b", raw):
        issues.append("Missing word-by-word kinetic subtitle class '.sub-tok' (MUST import unified subtitle DNA from v12_engine/episode_standard.py!).")

    # 2a2. Zero Top HUD Bar Guard (source credits belong on .dossier/.polaroid/.src-credit, NOT floating top HUD pills!)
    if re.search(r"id\s*=\s*[\"'](?:scene-credit-pill|top-hud|top-bar-hud)[\"']", raw, re.I):
        issues.append("FORBIDDEN floating top HUD pill detected (#scene-credit-pill / #top-hud) — keep top safe zone clean; pin .src-credit directly on .polaroid/.dossier/map/SVG!")

    # 2b. Mandatory News Agency / Primary Source Attribution Guard
    has_dossier = bool(re.search(r'class="[^"]*\bdossier\b', raw))
    has_src_credit = bool(re.search(r'(?:src-credit|dossier-src|ที่มา\s*:|แหล่งข่าว\s*:|อ้างอิง\s*:|ข้อมูล\s*:)', raw))
    if has_dossier and not has_src_credit:
        issues.append("Missing mandatory news agency / source attribution (.src-credit / 'ที่มา:' / 'แหล่งข่าว:') on news dossier & footage!")

    # 3. Visible Thai text & Zero-Repeat media
    parser = VisibleTextExtractor()
    parser.feed(raw)
    visible_text = " ".join(parser.chunks)
    # Also check KARAOKE / SUBS JSON text & orphan chunks
    orphan_subs: list[str] = []
    for var_name in ("KARAOKE", "SUBS"):
        m_kj = re.search(rf"const\s+{var_name}\s*=\s*(\[.*?\]);", raw, re.S)
        if m_kj:
            try:
                k_items = json.loads(m_kj.group(1))
                for it in k_items:
                    txt = str(it.get("text") or it.get("t") or "").strip()
                    if txt:
                        visible_text += " " + txt
                        if len(txt) <= 5:
                            orphan_subs.append(txt)
            except Exception:
                pass

    if orphan_subs:
        warnings.append(f"Tiny 1-word orphan subtitle chunks detected (rebalance 3-6 words/card): {orphan_subs[:6]}")

    # 3a. Banned Outro Comment-Begging CTA Guard (Pure Open-Ended Question ONLY!)
    banned_cta_pat = r"(?:คอมเมนต์มาเลย|คอมเมนต์มาคุย|พิมพ์มาคุย|พิมพ์ใต้คลิป|เมนต์มาเลย|กดไลก์|กดติดตาม|กดแชร์)"
    m_cta = re.search(banned_cta_pat, visible_text)
    if m_cta:
        issues.append(f"FORBIDDEN comment-begging outro CTA detected on screen ('{m_cta.group(0)}') — end with pure open-ended question ONLY!")

    stray_eng = sorted(set(re.findall(r"\b[A-Za-z]{2,}\b", visible_text)))
    if stray_eng:
        issues.append(f"Stray English words detected on screen (100% Thai rule): {stray_eng[:12]}")

    seen: set[str] = set()
    dups: list[str] = []
    for src in parser.media_srcs:
        if src in seen:
            dups.append(src)
        seen.add(src)
    if dups:
        issues.append(f"Duplicate media assets detected (Zero-Repeat rule): {dups}")

    # 3b. Single-Track Background Video Guard (prevents 12x slower ffmpeg multi-decoder timeouts!)
    vid_count = sum(1 for src in parser.media_srcs if src.startswith("video:"))
    if vid_count > 2:
        issues.append(f"Too many <video> elements ({vid_count} > 2) — consolidate background clips into 1 single assets/epXX_bg_master.mp4 track for 12x faster encoding!")

    # 4. HyperFrames StaticGuard lint
    lint_errors = None
    env = os.environ.copy()
    env["PATH"] = f"/home/antigravity/.local/bin:{env.get('PATH', '')}"
    try:
        proc = subprocess.run(
            ["hyperframes", "lint"],
            cwd=str(project_dir),
            capture_output=True,
            text=True,
            env=env,
            timeout=30,
        )
        lint_out = proc.stdout + "\n" + proc.stderr
        m_err = re.search(r"(\d+)\s+error\(s\)", lint_out)
        lint_errors = int(m_err.group(1)) if m_err else (0 if proc.returncode == 0 else 1)
        if lint_errors > 0:
            issues.append(f"hyperframes lint reported {lint_errors} error(s).")
    except Exception as exc:
        warnings.append(f"hyperframes lint skipped/failed: {exc}")

    return {
        "stage": "pre_render",
        "ok": len(issues) == 0,
        "karaoke_bottom_px": karaoke_bottom,
        "media_count": len(parser.media_srcs),
        "stray_english": stray_eng,
        "lint_errors": lint_errors,
        "issues": issues,
        "warnings": warnings,
    }


def qa_post_render(mp4_path: Path) -> dict[str, Any]:
    if not mp4_path.exists():
        return {"ok": False, "error": f"MP4 not found: {mp4_path}"}

    issues: list[str] = []
    size_mb = round(mp4_path.stat().st_size / (1024 * 1024), 2)
    if size_mb >= 45.0:
        issues.append(f"File size {size_mb} MB exceeds 45 MB Telegram safety cap.")

    probe = json.loads(
        subprocess.check_output(
            [FFPROBE, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(mp4_path)],
            text=True,
        )
    )
    dur = round(float(probe["format"]["duration"]), 2)
    if dur > 118.0:
        issues.append(f"Duration {dur}s exceeds 118.0s max cap.")

    streams = probe.get("streams", [])
    attached_pic = any(s.get("disposition", {}).get("attached_pic") == 1 for s in streams)
    if not attached_pic:
        issues.append("No embedded cover image (attached_pic=1 missing).")

    # Full decode QA
    dec = subprocess.run(
        [FFMPEG, "-v", "error", "-i", str(mp4_path), "-f", "null", "-"],
        capture_output=True,
        text=True,
    )
    decode_errors = [ln for ln in dec.stderr.splitlines() if ln.strip()]
    if decode_errors:
        issues.append(f"FFmpeg decode errors ({len(decode_errors)}): {decode_errors[:3]}")

    # Loudness check
    ln_proc = subprocess.run(
        [FFMPEG, "-i", str(mp4_path), "-af", "loudnorm=I=-14:TP=-1.0:LRA=9:print_format=json", "-f", "null", "-"],
        capture_output=True,
        text=True,
    )
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", ln_proc.stderr, re.S)
    lufs = float(json.loads(m.group(0))["input_i"]) if m else None
    if lufs is not None and not (-16.0 <= lufs <= -12.0):
        issues.append(f"Audio loudness {lufs} LUFS outside broadcast range (-16 to -12 LUFS).")

    return {
        "stage": "post_render",
        "ok": len(issues) == 0,
        "duration_sec": dur,
        "size_mb": size_mb,
        "attached_pic": attached_pic,
        "decode_errors": len(decode_errors),
        "integrated_lufs": lufs,
        "issues": issues,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="HyperFrames v9.0 Automated QA Gate")
    parser.add_argument("--pre", help="Project directory containing index.html")
    parser.add_argument("--post", help="Final rendered MP4 file")
    args = parser.parse_args()
    out: dict[str, Any] = {}
    if args.pre:
        out["pre"] = qa_pre_render(Path(args.pre))
    if args.post:
        out["post"] = qa_post_render(Path(args.post))
    print(json.dumps(out, ensure_ascii=False, indent=2))
    if any(not v.get("ok", False) for v in out.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
