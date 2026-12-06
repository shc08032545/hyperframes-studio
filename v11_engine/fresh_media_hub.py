#!/usr/bin/env python3
"""
HyperFrames Studio v11.0 — Module #3: Fresh Media Hub + Perceptual Dedup (PHash + SHA-256) + PySceneDetect Auto-Splitter
Enforces v10.4 / v11.0 Rule #1 (100% Fresh Footage Only — ZERO Cross-Episode Reuse!)
and Rule #2 (Rapid Sentence-Level 1.8-3.5s Shots!).
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import cv2
import imagehash
from PIL import Image

STUDIO_ROOT = Path("/home/antigravity/shc08032545/hyperframes-studio")
REGISTRY_PATH = STUDIO_ROOT / "USED_MEDIA_REGISTRY.json"
FFMPEG = "/home/antigravity/.local/bin/ffmpeg"
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO_EXTS = {".mp4", ".mov", ".webm", ".mkv"}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compute_media_phashes(path: Path) -> list[str]:
    """Compute 64-bit perceptual hash(es) for an image (1 hash) or video (3 keyframes at 20%/50%/80%)."""
    ext = path.suffix.lower()
    if ext in IMAGE_EXTS:
        with Image.open(path) as im:
            return [str(imagehash.phash(im.convert("RGB")))]
    if ext in VIDEO_EXTS:
        cap = cv2.VideoCapture(str(path))
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        hashes: list[str] = []
        if total > 0:
            for frac in (0.2, 0.5, 0.8):
                cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, int(total * frac)))
                ok, frame = cap.read()
                if ok and frame is not None:
                    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    hashes.append(str(imagehash.phash(Image.fromarray(rgb))))
        cap.release()
        return hashes
    return []


def _hamming(h1: str, h2: str) -> int:
    return imagehash.hex_to_hash(h1) - imagehash.hex_to_hash(h2)


def load_registry() -> dict[str, Any]:
    if REGISTRY_PATH.exists():
        data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        data.setdefault("hashes", {})
        data.setdefault("phashes", {})
        return data
    return {"version": "2.0", "hashes": {}, "phashes": {}}


def rebuild_full_perceptual_registry() -> dict[str, Any]:
    """Scan all existing episode folders and index BOTH SHA-256 and visual pHash into USED_MEDIA_REGISTRY.json."""
    reg: dict[str, Any] = {"version": "2.0", "hashes": {}, "phashes": {}}
    for ep_dir in sorted(STUDIO_ROOT.iterdir()):
        if not ep_dir.is_dir() or not (ep_dir.name.startswith("ep") or ep_dir.name.startswith("e_waste")):
            continue
        assets = ep_dir / "assets"
        if not assets.exists():
            continue
        for f in assets.rglob("*"):
            if not f.is_file() or "v10_generated" in f.parts:
                continue
            ext = f.suffix.lower()
            if ext not in IMAGE_EXTS and ext not in VIDEO_EXTS:
                continue
            rel = f"{ep_dir.name}/{f.relative_to(ep_dir)}"
            reg["hashes"].setdefault(_sha256(f), []).append(rel)
            try:
                for ph in compute_media_phashes(f):
                    reg["phashes"].setdefault(ph, []).append(rel)
            except Exception:
                pass
    REGISTRY_PATH.write_text(json.dumps(reg, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"sha256_count": len(reg["hashes"]), "phash_count": len(reg["phashes"]), "registry": str(REGISTRY_PATH)}


def check_episode_freshness(episode_dir: Path, phash_threshold: int = 6) -> dict[str, Any]:
    """
    MANDATORY v11.0 Pre-Build Gate:
    Verify ZERO files in `episode_dir/assets/{media,videos}` match ANY prior episode by SHA-256 OR visual pHash!
    """
    reg = load_registry()
    ep_prefix = episode_dir.name + "/"
    prior_sha = {h: [p for p in ps if not p.startswith(ep_prefix)] for h, ps in reg["hashes"].items()}
    prior_sha = {h: ps for h, ps in prior_sha.items() if ps}
    prior_ph = {h: [p for p in ps if not p.startswith(ep_prefix)] for h, ps in reg["phashes"].items()}
    prior_ph = {h: ps for h, ps in prior_ph.items() if ps}

    duplicates: list[dict[str, Any]] = []
    checked = 0
    for sub in ("media", "videos"):
        d = episode_dir / "assets" / sub
        if not d.exists():
            continue
        for f in sorted(d.iterdir()):
            if not f.is_file() or f.suffix.lower() not in (IMAGE_EXTS | VIDEO_EXTS):
                continue
            checked += 1
            h = _sha256(f)
            if h in prior_sha:
                duplicates.append({"file": f.name, "reason": "exact_sha256", "matched": prior_sha[h][:2]})
                continue
            for ph in compute_media_phashes(f):
                hit = next((k for k in prior_ph if _hamming(ph, k) <= phash_threshold), None)
                if hit:
                    duplicates.append({"file": f.name, "reason": f"visual_phash(d<={phash_threshold})", "matched": prior_ph[hit][:2]})
                    break
    return {"ok": len(duplicates) == 0, "checked": checked, "duplicates": duplicates}


def register_episode_media(episode_dir: Path) -> dict[str, Any]:
    """Add all fresh media from a completed episode into USED_MEDIA_REGISTRY.json."""
    reg = load_registry()
    added = 0
    for sub in ("media", "videos"):
        d = episode_dir / "assets" / sub
        if not d.exists():
            continue
        for f in sorted(d.iterdir()):
            if not f.is_file() or f.suffix.lower() not in (IMAGE_EXTS | VIDEO_EXTS):
                continue
            rel = f"{episode_dir.name}/{f.relative_to(episode_dir)}"
            h = _sha256(f)
            if rel not in reg["hashes"].setdefault(h, []):
                reg["hashes"][h].append(rel)
                added += 1
            for ph in compute_media_phashes(f):
                if rel not in reg["phashes"].setdefault(ph, []):
                    reg["phashes"][ph].append(rel)
    REGISTRY_PATH.write_text(json.dumps(reg, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"added": added, "total_sha256": len(reg["hashes"]), "total_phash": len(reg["phashes"])}


def split_video_scenes(
    video_path: Path,
    out_dir: Path,
    min_sec: float = 1.8,
    max_sec: float = 3.8,
    threshold: float = 27.0,
) -> list[dict[str, Any]]:
    """
    Use PySceneDetect (`ContentDetector`) to automatically slice a long B-roll or news video
    into crisp 1.8-3.8s rapid-cut 9:16 shots ready for HyperFrames v11.0!
    """
    from scenedetect import ContentDetector, detect

    out_dir.mkdir(parents=True, exist_ok=True)
    scenes = detect(str(video_path), ContentDetector(threshold=threshold))
    cap = cv2.VideoCapture(str(video_path))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    total_dur = float(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0) / max(1.0, fps)
    cap.release()

    spans: list[tuple[float, float]] = []
    if scenes:
        for s_start, s_end in scenes:
            st, en = s_start.get_seconds(), s_end.get_seconds()
            while en - st > max_sec + 0.5:
                spans.append((round(st, 3), round(st + max_sec, 3)))
                st += max_sec
            if en - st >= min_sec:
                spans.append((round(st, 3), round(en, 3)))
    else:
        st = 0.0
        while st + min_sec <= total_dur:
            en = min(total_dur, st + max_sec)
            spans.append((round(st, 3), round(en, 3)))
            st = en

    clips: list[dict[str, Any]] = []
    for idx, (st, en) in enumerate(spans):
        out_mp4 = out_dir / f"{video_path.stem}_shot_{idx:02d}.mp4"
        subprocess.run(
            [
                FFMPEG, "-y", "-v", "error",
                "-ss", f"{st:.3f}", "-to", f"{en:.3f}",
                "-i", str(video_path),
                "-an",
                "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30",
                "-c:v", "libx264", "-crf", "22", "-preset", "fast", "-pix_fmt", "yuv420p",
                "-movflags", "+faststart",
                str(out_mp4),
            ],
            check=True,
        )
        clips.append({"file": str(out_mp4), "start": st, "end": en, "dur": round(en - st, 2)})
    return clips


def fetch_fresh_wikimedia_photos(query: str, out_dir: Path, limit: int = 5) -> list[dict[str, Any]]:
    """
    Search Wikimedia Commons API for fresh real documentary photographs and automatically skip
    any image matching USED_MEDIA_REGISTRY.json (SHA-256 + pHash)!
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    reg = load_registry()
    url = (
        "https://commons.wikimedia.org/w/api.php?"
        + urllib.parse.urlencode({
            "action": "query",
            "generator": "search",
            "gsrsearch": f"{query} filetype:bitmap",
            "gsrnamespace": "6",
            "gsrlimit": str(limit * 3),
            "prop": "imageinfo",
            "iiprop": "url|size|mime",
            "iiurlwidth": "1400",
            "format": "json",
        })
    )
    req = urllib.request.Request(url, headers={"User-Agent": "HyperFramesStudio/11.0 (documentary research)"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    saved: list[dict[str, Any]] = []
    pages = data.get("query", {}).get("pages", {}).values()
    for page in pages:
        if len(saved) >= limit:
            break
        info = (page.get("imageinfo") or [{}])[0]
        img_url = info.get("thumburl") or info.get("url")
        mime = info.get("mime", "")
        if not img_url or not mime.startswith("image/") or "svg" in mime:
            continue
        safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in page.get("title", "img").replace("File:", ""))[:52]
        dst = out_dir / f"wm_{safe_name}.jpg"
        try:
            dreq = urllib.request.Request(img_url, headers={"User-Agent": "HyperFramesStudio/11.0"})
            with urllib.request.urlopen(dreq, timeout=20) as r:
                dst.write_bytes(r.read())
            h = _sha256(dst)
            if h in reg["hashes"]:
                dst.unlink(missing_ok=True)
                continue
            phs = compute_media_phashes(dst)
            if any(any(_hamming(ph, k) <= 6 for k in reg["phashes"]) for ph in phs):
                dst.unlink(missing_ok=True)
                continue
            saved.append({"file": str(dst), "title": page.get("title", ""), "url": img_url})
        except Exception:
            dst.unlink(missing_ok=True)
    return saved
