#!/usr/bin/env python3
"""
HyperFrames Studio v12.0 — Real HD Motion Video B-Roll Fetcher & Transcoder
===========================================================================
Production-grade motion B-roll pipeline for HyperFrames 0.10.15 (9:16 vertical HD):

- Source A (Free, Zero-API-Key):
    Wikimedia Commons Video Search (`filetype:video`) via MediaWiki API
    (`commons.wikimedia.org/w/api.php`, `gsrnamespace=6`).
    Filters real video MIME types (`video/webm`, `video/mp4`, `application/ogg`
    verified to contain a real video stream), width >= 640px, duration >= 3.0s,
    with automatic query relaxation and full CC/PD license attribution.

- Source B (Auto-Enabled when API keys are set in environment or `.env`):
    - Pexels Video API (`PEXELS_API_KEY`) — portrait-first 1080p/4K MP4 streams.
    - Pixabay Video API (`PIXABAY_API_KEY`) — HD/4K MP4 stock video streams.
    The moment either key is set in `STUDIO_ROOT/.env` or environment variables,
    `fetch_motion_broll()` automatically prioritizes Pexels/Pixabay and falls back
    seamlessly to Wikimedia Commons.

- HyperFrames 0.10.15 Transcoder (`normalize_broll_9x16()`):
    Center-crops & scales to exact 1080x1920, 30fps CFR, H.264 `yuv420p`,
    dense keyframes (`-g 15 -keyint_min 15 -sc_threshold 0` = every 0.5s so
    HyperFrames never emits sparse-keyframe warnings and seeks frame-accurately),
    strips audio (`-an`), trims to `clip_sec` (default 4.5s), and faststarts MP4.

- Cross-Episode Perceptual Dedup (PHash v2.0):
    Integrates directly with `v11_engine/fresh_footage_engine.py` and
    `USED_MEDIA_REGISTRY.json` (SHA-256 + multi-frame 64-bit PHash) so no
    duplicate video clip is reused across episodes or within a single batch.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import cv2
import imagehash
from PIL import Image

STUDIO_ROOT = Path("/home/antigravity/shc08032545/hyperframes-studio")
REGISTRY_PATH = STUDIO_ROOT / "USED_MEDIA_REGISTRY.json"
DEFAULT_ENV_PATH = STUDIO_ROOT / ".env"

# Import v11 PHash v2.0 engine cleanly
_V11_DIR = STUDIO_ROOT / "v11_engine"
if str(_V11_DIR) not in sys.path:
    sys.path.insert(0, str(_V11_DIR))

try:
    import fresh_footage_engine as _v11_fresh  # type: ignore
except Exception:
    _v11_fresh = None

FFMPEG = (
    "/home/antigravity/.local/bin/ffmpeg"
    if os.path.exists("/home/antigravity/.local/bin/ffmpeg")
    else shutil.which("ffmpeg") or "ffmpeg"
)
FFPROBE = (
    "/home/antigravity/.local/bin/ffprobe"
    if os.path.exists("/home/antigravity/.local/bin/ffprobe")
    else shutil.which("ffprobe") or "ffprobe"
)

USER_AGENT = (
    "HyperFramesStudio/12.0 "
    "(https://github.com/shc08032545/hyperframes-studio; documentary-broll-engine)"
)
WIKIMEDIA_VIDEO_MIMES = {"video/webm", "video/mp4", "application/ogg"}
MIN_OUTPUT_BYTES = 200_000


# ---------------------------------------------------------------------------
# Environment & Source Discovery
# ---------------------------------------------------------------------------

def load_studio_env(env_path: Path = DEFAULT_ENV_PATH) -> dict[str, bool]:
    """
    Load KEY=VALUE entries from `env_path` into `os.environ` without overwriting
    already-set variables. Returns boolean availability flags for stock API keys.
    """
    if env_path.exists():
        for raw_line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and key not in os.environ and val:
                os.environ[key] = val

    return {
        "pexels": bool(os.environ.get("PEXELS_API_KEY", "").strip()),
        "pixabay": bool(os.environ.get("PIXABAY_API_KEY", "").strip()),
        "wikimedia": True,
    }


def get_available_sources(env_path: Path = DEFAULT_ENV_PATH) -> list[str]:
    """Return prioritized list of currently active video B-roll sources."""
    flags = load_studio_env(env_path)
    sources: list[str] = []
    if flags["pexels"]:
        sources.append("pexels")
    if flags["pixabay"]:
        sources.append("pixabay")
    sources.append("wikimedia")
    return sources


# ---------------------------------------------------------------------------
# Utility Helpers
# ---------------------------------------------------------------------------

def _strip_html(text: str) -> str:
    if not text:
        return ""
    cleaned = re.sub(r"<[^>]+>", " ", text)
    cleaned = html.unescape(cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _safe_slug(text: str, max_len: int = 44) -> str:
    base = re.sub(r"^File:", "", text, flags=re.IGNORECASE)
    base = re.sub(r"\.[a-zA-Z0-9]{2,5}$", "", base)
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", base).strip("_").lower()
    return (slug or "clip")[:max_len]


def _http_get_json(url: str, headers: dict[str, str] | None = None, timeout: int = 25) -> dict[str, Any]:
    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _download_file(
    url: str,
    dst: Path,
    headers: dict[str, str] | None = None,
    max_bytes: int = 100 * 1024 * 1024,
    timeout: int = 45,
) -> int:
    hdrs = {"User-Agent": USER_AGENT}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs)
    total = 0
    dst.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(req, timeout=timeout) as resp, dst.open("wb") as fh:
        while True:
            chunk = resp.read(256 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise ValueError(f"Download exceeded limit ({max_bytes} bytes): {url}")
            fh.write(chunk)
    return total


def _parse_fps(rate_str: str) -> float:
    if not rate_str or rate_str in ("0/0", "N/A"):
        return 0.0
    if "/" in rate_str:
        num, den = rate_str.split("/", 1)
        try:
            d = float(den)
            return round(float(num) / d, 3) if d > 0 else 0.0
        except ValueError:
            return 0.0
    try:
        return round(float(rate_str), 3)
    except ValueError:
        return 0.0


# ---------------------------------------------------------------------------
# Video Probing & Keyframe Verification
# ---------------------------------------------------------------------------

def probe_video(video_path: Path, check_keyframes: bool = False) -> dict[str, Any]:
    """
    Inspect a video file with `ffprobe`. Returns resolution, codec, fps, pix_fmt,
    duration, file size, audio presence, and optional max keyframe interval.
    """
    video_path = Path(video_path)
    if not video_path.exists():
        return {"ok": False, "has_video": False, "error": "file_not_found"}

    cmd = [
        FFPROBE,
        "-v", "error",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        str(video_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        return {"ok": False, "has_video": False, "error": proc.stderr.strip() or "ffprobe_failed"}

    data = json.loads(proc.stdout or "{}")
    streams = data.get("streams", [])
    fmt = data.get("format", {})

    vstream = next((s for s in streams if s.get("codec_type") == "video"), None)
    astream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not vstream:
        return {"ok": False, "has_video": False, "has_audio": astream is not None, "error": "no_video_stream"}

    dur_raw = vstream.get("duration") or fmt.get("duration") or "0"
    try:
        duration = round(float(dur_raw), 3)
    except (TypeError, ValueError):
        duration = 0.0

    fps = _parse_fps(str(vstream.get("avg_frame_rate") or vstream.get("r_frame_rate") or "0"))
    width = int(vstream.get("width") or 0)
    height = int(vstream.get("height") or 0)
    file_size = video_path.stat().st_size

    info: dict[str, Any] = {
        "ok": width > 0 and height > 0 and duration > 0,
        "has_video": True,
        "has_audio": astream is not None,
        "codec": str(vstream.get("codec_name") or ""),
        "pix_fmt": str(vstream.get("pix_fmt") or ""),
        "width": width,
        "height": height,
        "resolution": f"{width}x{height}",
        "fps": fps,
        "duration": duration,
        "file_size_bytes": file_size,
        "bit_rate": int(fmt.get("bit_rate") or vstream.get("bit_rate") or 0),
    }

    if check_keyframes:
        kf_cmd = [
            FFPROBE,
            "-v", "error",
            "-select_streams", "v:0",
            "-skip_frame", "nokey",
            "-show_entries", "frame=best_effort_timestamp_time",
            "-of", "csv=p=0",
            str(video_path),
        ]
        kf_proc = subprocess.run(kf_cmd, capture_output=True, text=True)
        times: list[float] = []
        for line in (kf_proc.stdout or "").splitlines():
            line = line.strip().rstrip(",")
            if not line:
                continue
            try:
                times.append(float(line))
            except ValueError:
                pass
        if len(times) >= 2:
            gaps = [round(times[i + 1] - times[i], 3) for i in range(len(times) - 1)]
            info["keyframe_count"] = len(times)
            info["max_keyframe_interval_sec"] = max(gaps)
        else:
            info["keyframe_count"] = len(times)
            info["max_keyframe_interval_sec"] = round(duration, 3)

    return info


# ---------------------------------------------------------------------------
# Perceptual Dedup (PHash v2.0 via v11_engine/fresh_footage_engine.py)
# ---------------------------------------------------------------------------

def _sample_video_phashes(video_path: Path) -> list[str]:
    """Extract 64-bit PHashes at 20%, 50%, 80% frames for robust video dedup."""
    cap = cv2.VideoCapture(str(video_path))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    hashes: list[str] = []
    if total > 0:
        for frac in (0.2, 0.5, 0.8):
            cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, int(total * frac)))
            ok, frame = cap.read()
            if ok and frame is not None:
                pil_img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                h = str(imagehash.phash(pil_img))
                if h not in hashes:
                    hashes.append(h)
    cap.release()
    return hashes


def is_duplicate_in_registry(
    media_path: Path,
    registry_path: Path = REGISTRY_PATH,
    current_ep_prefix: str = "",
    phash_threshold: int = 8,
    extra_phashes: list[str] | None = None,
    extra_sha256: set[str] | None = None,
) -> tuple[bool, str, dict[str, Any]]:
    """
    Check a candidate video clip against `USED_MEDIA_REGISTRY.json` (PHash v2.0)
    using `v11_engine/fresh_footage_engine.compute_media_fingerprint()` + multi-frame
    PHash comparison and optional in-batch dedup sets.

    Returns: `(is_duplicate, reason, fingerprint_dict)`.
    """
    media_path = Path(media_path)
    if _v11_fresh is not None:
        fp: dict[str, Any] = dict(_v11_fresh.compute_media_fingerprint(media_path))
    else:
        import hashlib
        sha = hashlib.sha256(media_path.read_bytes()).hexdigest()
        ph_list = _sample_video_phashes(media_path)
        fp = {"sha256": sha, "phash": ph_list[0] if ph_list else "", "dhash": ""}

    sample_phashes = _sample_video_phashes(media_path)
    if fp.get("phash") and fp["phash"] not in sample_phashes:
        sample_phashes.insert(0, fp["phash"])
    fp["sample_phashes"] = sample_phashes

    # 1. In-batch dedup
    if extra_sha256 and fp["sha256"] in extra_sha256:
        return True, "batch_exact_sha256", fp
    if extra_phashes:
        for ph in sample_phashes:
            ch = imagehash.hex_to_hash(ph)
            for bph in extra_phashes:
                dist = ch - imagehash.hex_to_hash(bph)
                if dist <= phash_threshold:
                    return True, f"batch_perceptual_phash(dist={dist})", fp

    # 2. Cross-episode registry v2.0 dedup
    if not registry_path.exists():
        return False, "fresh_no_registry", fp

    reg = json.loads(registry_path.read_text(encoding="utf-8"))
    known_sha: dict[str, list[str]] = reg.get("hashes", {})
    if fp["sha256"] in known_sha:
        prior = [
            p for p in known_sha[fp["sha256"]]
            if not (current_ep_prefix and p.startswith(current_ep_prefix))
        ]
        if prior:
            return True, f"registry_exact_sha256({prior[0]})", fp

    known_phashes: dict[str, list[str]] = reg.get("phashes", {})
    parsed_known = [
        (imagehash.hex_to_hash(k), v)
        for k, v in known_phashes.items()
        if k
    ]
    for ph in sample_phashes:
        ch = imagehash.hex_to_hash(ph)
        for kh, paths in parsed_known:
            prior = [
                p for p in paths
                if not (current_ep_prefix and p.startswith(current_ep_prefix))
            ]
            if not prior:
                continue
            dist = ch - kh
            if dist <= phash_threshold:
                return True, f"registry_perceptual_phash(dist={dist},{prior[0]})", fp

    return False, "fresh", fp


# ---------------------------------------------------------------------------
# Source A: Wikimedia Commons Video Search (Free, Zero-API-Key)
# ---------------------------------------------------------------------------

def _wikimedia_query_variants(query: str) -> list[str]:
    words = [w for w in re.split(r"\s+", query.strip()) if w]
    variants: list[str] = []
    if query.strip():
        variants.append(query.strip())
    if len(words) >= 3:
        # Pairwise relaxations keeping strongest descriptive terms
        variants.append(" ".join(words[:2]))
        variants.append(" ".join(words[-2:]))
        variants.append(f"{words[0]} {words[-1]}")
    elif len(words) == 2:
        variants.append(words[0])
    # Preserve order, deduplicate
    seen: set[str] = set()
    out: list[str] = []
    for v in variants:
        k = v.lower()
        if k not in seen:
            seen.add(k)
            out.append(v)
    return out


def search_wikimedia_videos(
    query: str,
    limit: int = 8,
    min_width: int = 640,
    min_duration_sec: float = 3.0,
    max_duration_sec: float = 360.0,
    max_size_mb: float = 95.0,
) -> list[dict[str, Any]]:
    """
    Source A (Zero-API-Key): Search Wikimedia Commons for real video files
    (`gsrnamespace=6`, `filetype:video`). Filters valid video MIME types
    (`video/webm`, `video/mp4`, `application/ogg`), resolution >= `min_width`,
    and duration >= `min_duration_sec`. Automatically relaxes narrow multi-word
    queries if zero matches are returned.
    """
    max_bytes = int(max_size_mb * 1024 * 1024)
    query_tokens = {w.lower() for w in re.findall(r"[a-zA-Z0-9]+", query) if len(w) >= 3}

    candidates: list[dict[str, Any]] = []
    seen_urls: set[str] = set()

    for q_variant in _wikimedia_query_variants(query):
        params = urllib.parse.urlencode({
            "action": "query",
            "generator": "search",
            "gsrnamespace": "6",
            "gsrsearch": f"{q_variant} filetype:video",
            "gsrlimit": str(max(limit * 3, 18)),
            "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata",
            "format": "json",
        })
        api_url = f"https://commons.wikimedia.org/w/api.php?{params}"
        try:
            data = _http_get_json(api_url, timeout=20)
        except Exception:
            continue

        pages = list((data.get("query", {}).get("pages") or {}).values())
        pages.sort(key=lambda p: int(p.get("index", 9999)))

        for page in pages:
            infos = page.get("imageinfo") or []
            if not infos:
                continue
            info = infos[0]
            mime = str(info.get("mime") or "").lower()
            if mime not in WIKIMEDIA_VIDEO_MIMES:
                continue

            width = int(info.get("width") or 0)
            height = int(info.get("height") or 0)
            size = int(info.get("size") or 0)
            try:
                duration = float(info.get("duration") or 0.0)
            except (TypeError, ValueError):
                duration = 0.0

            dl_url = str(info.get("url") or "")
            if not dl_url or dl_url in seen_urls:
                continue
            if width < min_width or height < 360:
                continue
            if duration < min_duration_sec or duration > max_duration_sec:
                continue
            if size <= 0 or size > max_bytes:
                continue

            title = str(page.get("title") or "")
            title_low = title.lower()
            meta = info.get("extmetadata") or {}
            license_name = _strip_html(str((meta.get("LicenseShortName") or {}).get("value") or "Wikimedia Commons"))
            author = _strip_html(str((meta.get("Artist") or {}).get("value") or ""))
            description = _strip_html(str((meta.get("ImageDescription") or {}).get("value") or ""))[:240]
            desc_url = str(info.get("descriptionurl") or dl_url)

            # Reject obvious non-documentary noise (video game trailers, gameplay, memes, shootouts)
            # unless the caller explicitly included that term in the search query.
            noise_terms = (
                "trailer", "gameplay", "video game", "scp", "halloween event",
                "minecraft", "fortnite", "roblox", "meme", "parody", "prank",
                "shootout", "gunfire", "bodycam", "animation", "diagram",
            )
            combined_meta = f"{title_low} {description.lower()}"
            q_low = query.lower()
            if any(nt in combined_meta and nt not in q_low for nt in noise_terms):
                continue

            # Score relevance + quality for documentary B-roll
            title_hits = sum(1 for tok in query_tokens if tok in title_low)
            desc_hits = sum(1 for tok in query_tokens if tok in description.lower())
            score = 0.0
            score += max(0.0, 20.0 - float(page.get("index", 20)))
            score += title_hits * 12.0 + desc_hits * 4.0
            if max(width, height) >= 1280:
                score += 8.0
            if max(width, height) >= 1920:
                score += 4.0
            if height > width:
                score += 6.0  # Portrait native bonus for 9:16
            if 4.5 <= duration <= 45.0:
                score += 8.0
            elif 3.0 <= duration <= 90.0:
                score += 4.0
            if size < 45 * 1024 * 1024:
                score += 4.0
            if q_variant != query.strip():
                score -= 3.0

            seen_urls.add(dl_url)
            candidates.append({
                "source": "wikimedia",
                "query_used": q_variant,
                "title": title,
                "source_url": desc_url,
                "download_url": dl_url,
                "license": license_name,
                "author": author,
                "description": description,
                "mime": mime,
                "width": width,
                "height": height,
                "duration": round(duration, 3),
                "size_bytes": size,
                "score": round(score, 2),
            })

        if len(candidates) >= limit:
            break

    candidates.sort(key=lambda c: c["score"], reverse=True)
    return candidates[:limit]


# ---------------------------------------------------------------------------
# Source B: Pexels & Pixabay Video APIs (Auto-Enabled when API Keys Set)
# ---------------------------------------------------------------------------

def search_pexels_videos(
    query: str,
    limit: int = 8,
    min_width: int = 720,
    min_duration_sec: float = 3.0,
    orientation: str | None = "portrait",
    api_key: str | None = None,
) -> list[dict[str, Any]]:
    """
    Source B1 (Auto-Enabled via `PEXELS_API_KEY`): Search Pexels Video API for
    crisp 1080p/4K vertical or HD MP4 footage.
    """
    load_studio_env()
    key = (api_key or os.environ.get("PEXELS_API_KEY", "")).strip()
    if not key:
        return []

    orientations = [orientation, None] if orientation else [None]
    results: list[dict[str, Any]] = []
    seen_ids: set[int] = set()

    for orient in orientations:
        if len(results) >= limit:
            break
        qparams: dict[str, str] = {
            "query": query,
            "per_page": str(min(max(limit * 2, 10), 40)),
        }
        if orient:
            qparams["orientation"] = orient
        url = f"https://api.pexels.com/videos/search?{urllib.parse.urlencode(qparams)}"
        try:
            data = _http_get_json(url, headers={"Authorization": key}, timeout=20)
        except Exception:
            continue

        for vid in data.get("videos") or []:
            vid_id = int(vid.get("id") or 0)
            if vid_id in seen_ids:
                continue
            dur = float(vid.get("duration") or 0.0)
            if dur < min_duration_sec:
                continue

            mp4_files = [
                vf for vf in (vid.get("video_files") or [])
                if str(vf.get("file_type") or "").lower() == "video/mp4"
                and int(vf.get("width") or 0) >= min_width
                and vf.get("link")
            ]
            if not mp4_files:
                continue

            # Prefer crisp 1080p-4K (portrait bonus), avoid unnecessary >250MB raw files
            def _pexels_rank(vf: dict[str, Any]) -> tuple[int, int]:
                w = int(vf.get("width") or 0)
                h = int(vf.get("height") or 0)
                portrait_bonus = 1 if h >= w else 0
                long_edge = max(w, h)
                # Sweet spot: 1920..3840
                res_score = long_edge if long_edge <= 3840 else 3840
                return (portrait_bonus, res_score)

            mp4_files.sort(key=_pexels_rank, reverse=True)
            best = mp4_files[0]
            seen_ids.add(vid_id)
            user_info = vid.get("user") or {}
            results.append({
                "source": "pexels",
                "query_used": query,
                "title": f"Pexels Video #{vid_id} ({query})",
                "source_url": str(vid.get("url") or f"https://www.pexels.com/video/{vid_id}/"),
                "download_url": str(best["link"]),
                "license": "Pexels License (Free to use)",
                "author": str(user_info.get("name") or "Pexels Contributor"),
                "description": f"Pexels HD stock video for '{query}'",
                "mime": "video/mp4",
                "width": int(best.get("width") or 0),
                "height": int(best.get("height") or 0),
                "duration": round(dur, 3),
                "size_bytes": 0,
                "score": 100.0 + (10.0 if int(best.get("height") or 0) > int(best.get("width") or 0) else 0.0),
            })

    return results[:limit]


def search_pixabay_videos(
    query: str,
    limit: int = 8,
    min_width: int = 720,
    min_duration_sec: float = 3.0,
    api_key: str | None = None,
) -> list[dict[str, Any]]:
    """
    Source B2 (Auto-Enabled via `PIXABAY_API_KEY`): Search Pixabay Video API for
    HD/4K MP4 stock footage.
    """
    load_studio_env()
    key = (api_key or os.environ.get("PIXABAY_API_KEY", "")).strip()
    if not key:
        return []

    params = urllib.parse.urlencode({
        "key": key,
        "q": query,
        "per_page": str(min(max(limit * 2, 10), 40)),
        "safesearch": "true",
    })
    url = f"https://pixabay.com/api/videos/?{params}"
    try:
        data = _http_get_json(url, timeout=20)
    except Exception:
        return []

    results: list[dict[str, Any]] = []
    for hit in data.get("hits") or []:
        dur = float(hit.get("duration") or 0.0)
        if dur < min_duration_sec:
            continue
        videos = hit.get("videos") or {}
        chosen = None
        for tier in ("large", "medium", "small"):
            cand = videos.get(tier) or {}
            if cand.get("url") and int(cand.get("width") or 0) >= min_width:
                chosen = cand
                break
        if not chosen:
            continue

        hit_id = hit.get("id")
        tags = str(hit.get("tags") or query)
        results.append({
            "source": "pixabay",
            "query_used": query,
            "title": f"Pixabay #{hit_id}: {tags}",
            "source_url": str(hit.get("pageURL") or ""),
            "download_url": str(chosen["url"]),
            "license": "Pixabay Content License",
            "author": str(hit.get("user") or "Pixabay Contributor"),
            "description": tags,
            "mime": "video/mp4",
            "width": int(chosen.get("width") or 0),
            "height": int(chosen.get("height") or 0),
            "duration": round(dur, 3),
            "size_bytes": int(chosen.get("size") or 0),
            "score": 90.0 + (10.0 if int(chosen.get("height") or 0) > int(chosen.get("width") or 0) else 0.0),
        })
        if len(results) >= limit:
            break

    return results


# ---------------------------------------------------------------------------
# Transcoder & Preview Generator for HyperFrames 0.10.15
# ---------------------------------------------------------------------------

def normalize_broll_9x16(
    src_path: Path,
    out_path: Path,
    clip_sec: float = 4.5,
    start_sec: float | None = None,
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
    gop_frames: int = 15,
    crf: int = 20,
) -> dict[str, Any]:
    """
    Transcode and optimize any video B-roll clip for HyperFrames 0.10.15:
      - Exact center-crop & scale to 1080x1920 (`setsar=1`)
      - Constant 30fps (`fps=30` + `-r 30`)
      - H.264 `yuv420p` (`-profile:v high -level 4.1`)
      - Dense keyframes every 0.5s (`-g 15 -keyint_min 15 -sc_threshold 0`)
        so HyperFrames NEVER prints sparse-keyframe warnings and seeks cleanly
      - Strips audio (`-an`), faststart (`+faststart`), trims to `clip_sec` (default 4.5s)
    """
    src_path = Path(src_path)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    src_probe = probe_video(src_path)
    if not src_probe.get("has_video"):
        raise ValueError(f"Source has no valid video stream: {src_path} ({src_probe.get('error')})")

    src_dur = float(src_probe.get("duration") or 0.0)
    if src_dur <= 0.5:
        raise ValueError(f"Source video duration too short ({src_dur}s): {src_path}")

    if start_sec is None:
        # Skip leading 1.0s fade-in/title frames if plenty of footage remains
        eff_start = 1.0 if src_dur >= (clip_sec + 2.0) else 0.0
    else:
        eff_start = max(0.0, min(start_sec, max(0.0, src_dur - 1.0)))

    eff_clip_sec = min(clip_sec, max(0.5, src_dur - eff_start))

    vf = (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},"
        f"setsar=1,"
        f"fps={fps}"
    )

    cmd = [
        FFMPEG,
        "-y",
        "-v", "error",
        "-ss", f"{eff_start:.3f}",
        "-i", str(src_path),
        "-t", f"{eff_clip_sec:.3f}",
        "-vf", vf,
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", str(crf),
        "-pix_fmt", "yuv420p",
        "-profile:v", "high",
        "-level", "4.1",
        "-g", str(gop_frames),
        "-keyint_min", str(gop_frames),
        "-sc_threshold", "0",
        "-r", str(fps),
        "-an",
        "-movflags", "+faststart",
        str(out_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg normalize_broll_9x16 failed: {proc.stderr.strip()}")

    out_probe = probe_video(out_path, check_keyframes=True)
    out_probe["source_probe"] = {
        "width": src_probe["width"],
        "height": src_probe["height"],
        "duration": src_probe["duration"],
        "codec": src_probe["codec"],
    }
    out_probe["trim_start_sec"] = round(eff_start, 3)
    out_probe["requested_clip_sec"] = round(clip_sec, 3)
    out_probe["gop_frames"] = gop_frames
    return out_probe


def extract_preview_frame(
    video_path: Path,
    out_jpg: Path,
    timestamp_sec: float | None = None,
) -> Path:
    """Extract 1 crisp preview JPG frame (defaults to video midpoint) for QA review."""
    video_path = Path(video_path)
    out_jpg = Path(out_jpg)
    out_jpg.parent.mkdir(parents=True, exist_ok=True)

    if timestamp_sec is None:
        p = probe_video(video_path)
        dur = float(p.get("duration") or 2.0)
        timestamp_sec = max(0.2, min(dur - 0.2, dur * 0.5))

    cmd = [
        FFMPEG,
        "-y",
        "-v", "error",
        "-ss", f"{timestamp_sec:.3f}",
        "-i", str(video_path),
        "-frames:v", "1",
        "-q:v", "2",
        str(out_jpg),
    ]
    subprocess.run(cmd, check=True, capture_output=True, text=True)
    return out_jpg


# ---------------------------------------------------------------------------
# Unified Fetcher + Manifest Writer
# ---------------------------------------------------------------------------

def _load_or_init_manifest(manifest_path: Path, active_sources: list[str]) -> dict[str, Any]:
    if manifest_path.exists():
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("clips"), list):
                data["active_sources"] = active_sources
                data["updated_at"] = _dt.datetime.now(_dt.timezone.utc).isoformat()
                return data
        except Exception:
            pass
    return {
        "engine": "HyperFrames Studio v12.0 — Real HD Motion Video B-Roll Engine",
        "generated_at": _dt.datetime.now(_dt.timezone.utc).isoformat(),
        "updated_at": _dt.datetime.now(_dt.timezone.utc).isoformat(),
        "active_sources": active_sources,
        "target_spec": {
            "resolution": "1080x1920",
            "fps": 30,
            "codec": "h264",
            "pix_fmt": "yuv420p",
            "gop_frames": 15,
            "audio": "stripped (-an)",
        },
        "clips": [],
    }


def fetch_motion_broll(
    query: str,
    out_dir: Path,
    count: int = 1,
    clip_sec: float = 4.5,
    min_width: int = 640,
    min_duration_sec: float = 3.0,
    sources: tuple[str, ...] | None = None,
    current_ep_prefix: str = "",
    phash_threshold: int = 8,
    extract_preview: bool = True,
    manifest_path: Path | None = None,
    filename_prefix: str | None = None,
    registry_path: Path = REGISTRY_PATH,
    _batch_phashes: list[str] | None = None,
    _batch_sha256: set[str] | None = None,
) -> list[dict[str, Any]]:
    """
    Search, download, PHash-dedup, and normalize real moving HD B-roll clips
    into 1080x1920 30fps dense-keyframe MP4s ready for HyperFrames 0.10.15.

    Automatically uses Pexels/Pixabay when `PEXELS_API_KEY` or `PIXABAY_API_KEY`
    is set, and Wikimedia Commons (`filetype:video`, zero-API-key) seamlessly.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    active_sources = list(sources) if sources else get_available_sources()
    batch_phashes = _batch_phashes if _batch_phashes is not None else []
    batch_sha = _batch_sha256 if _batch_sha256 is not None else set()

    # Gather ranked candidates across enabled sources
    all_candidates: list[dict[str, Any]] = []
    search_limit = max(count * 6, 10)
    for src in active_sources:
        if src == "pexels":
            all_candidates.extend(
                search_pexels_videos(
                    query, limit=search_limit, min_width=max(min_width, 720), min_duration_sec=min_duration_sec
                )
            )
        elif src == "pixabay":
            all_candidates.extend(
                search_pixabay_videos(
                    query, limit=search_limit, min_width=max(min_width, 720), min_duration_sec=min_duration_sec
                )
            )
        elif src == "wikimedia":
            all_candidates.extend(
                search_wikimedia_videos(
                    query, limit=search_limit, min_width=min_width, min_duration_sec=min_duration_sec
                )
            )

    saved: list[dict[str, Any]] = []
    prefix_slug = _safe_slug(filename_prefix or query, max_len=28)

    with tempfile.TemporaryDirectory(prefix="hf_v12_broll_") as tmp_dir_str:
        tmp_dir = Path(tmp_dir_str)
        for idx, cand in enumerate(all_candidates):
            if len(saved) >= count:
                break

            dl_url = cand["download_url"]
            ext = Path(urllib.parse.urlparse(dl_url).path).suffix.lower()
            if ext not in (".mp4", ".webm", ".ogv", ".ogg", ".mov", ".mkv"):
                ext = ".webm" if cand["mime"] == "video/webm" else ".mp4"
            raw_path = tmp_dir / f"raw_{idx:02d}{ext}"

            try:
                _download_file(dl_url, raw_path)
            except Exception:
                continue

            # 1. Confirm real video stream & minimum duration/width
            raw_probe = probe_video(raw_path)
            if not raw_probe.get("has_video"):
                raw_path.unlink(missing_ok=True)
                continue
            if int(raw_probe.get("width") or 0) < min_width or float(raw_probe.get("duration") or 0.0) < min_duration_sec:
                raw_path.unlink(missing_ok=True)
                continue

            # 2. PHash v2.0 dedup on raw download before spending encode cycles
            is_dup_raw, _, _ = is_duplicate_in_registry(
                raw_path,
                registry_path=registry_path,
                current_ep_prefix=current_ep_prefix,
                phash_threshold=phash_threshold,
                extra_phashes=batch_phashes,
                extra_sha256=batch_sha,
            )
            if is_dup_raw:
                raw_path.unlink(missing_ok=True)
                continue

            # 3. Transcode to HyperFrames 0.10.15 9x16 dense-keyframe MP4
            clip_num = len(saved) + 1
            title_slug = _safe_slug(cand["title"], max_len=26)
            out_name = f"{prefix_slug}_{clip_num:02d}_{cand['source']}_{title_slug}.mp4"
            out_mp4 = out_dir / out_name

            try:
                out_probe = normalize_broll_9x16(raw_path, out_mp4, clip_sec=clip_sec)
            except Exception:
                out_mp4.unlink(missing_ok=True)
                raw_path.unlink(missing_ok=True)
                continue
            finally:
                raw_path.unlink(missing_ok=True)

            # 4. Verify HyperFrames output quality gates
            if (
                out_probe.get("width") != 1080
                or out_probe.get("height") != 1920
                or out_probe.get("codec") != "h264"
                or float(out_probe.get("duration") or 0.0) < min_duration_sec
                or int(out_probe.get("file_size_bytes") or 0) < MIN_OUTPUT_BYTES
            ):
                out_mp4.unlink(missing_ok=True)
                continue

            # 5. PHash v2.0 dedup on final 9:16 normalized clip
            is_dup_norm, dedup_reason, norm_fp = is_duplicate_in_registry(
                out_mp4,
                registry_path=registry_path,
                current_ep_prefix=current_ep_prefix,
                phash_threshold=phash_threshold,
                extra_phashes=batch_phashes,
                extra_sha256=batch_sha,
            )
            if is_dup_norm:
                out_mp4.unlink(missing_ok=True)
                continue

            batch_sha.add(norm_fp["sha256"])
            for ph in norm_fp.get("sample_phashes") or []:
                batch_phashes.append(ph)

            preview_path: str | None = None
            if extract_preview:
                jpg_path = out_mp4.with_suffix(".preview.jpg")
                extract_preview_frame(out_mp4, jpg_path)
                preview_path = str(jpg_path)

            entry: dict[str, Any] = {
                "id": out_mp4.stem,
                "query": query,
                "query_used": cand.get("query_used", query),
                "source": cand["source"],
                "title": cand["title"],
                "source_url": cand["source_url"],
                "download_url": cand["download_url"],
                "license": cand["license"],
                "author": cand.get("author", ""),
                "duration": out_probe["duration"],
                "source_duration": out_probe["source_probe"]["duration"],
                "resolution": out_probe["resolution"],
                "source_resolution": f"{out_probe['source_probe']['width']}x{out_probe['source_probe']['height']}",
                "fps": out_probe["fps"],
                "codec": out_probe["codec"],
                "pix_fmt": out_probe["pix_fmt"],
                "max_keyframe_interval_sec": out_probe.get("max_keyframe_interval_sec"),
                "keyframe_count": out_probe.get("keyframe_count"),
                "has_audio": out_probe["has_audio"],
                "file_size_bytes": out_probe["file_size_bytes"],
                "local_path": str(out_mp4),
                "preview_jpg": preview_path,
                "sha256": norm_fp["sha256"],
                "phash": norm_fp["phash"],
                "dhash": norm_fp["dhash"],
                "dedup_status": dedup_reason,
            }
            saved.append(entry)

    # Persist manifest JSON
    m_path = manifest_path or (out_dir / "broll_manifest.json")
    manifest = _load_or_init_manifest(m_path, active_sources)
    existing_paths = {c.get("local_path") for c in manifest["clips"]}
    for item in saved:
        if item["local_path"] not in existing_paths:
            manifest["clips"].append(item)
            existing_paths.add(item["local_path"])
    manifest["total_clips"] = len(manifest["clips"])
    m_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    return saved


def fetch_broll_pack(
    queries: list[str] | dict[str, str],
    out_dir: Path,
    clip_sec: float = 4.5,
    min_width: int = 640,
    min_duration_sec: float = 3.0,
    sources: tuple[str, ...] | None = None,
    current_ep_prefix: str = "",
    phash_threshold: int = 8,
    extract_preview: bool = True,
    manifest_path: Path | None = None,
    registry_path: Path = REGISTRY_PATH,
) -> dict[str, Any]:
    """
    Fetch a full multi-scene motion B-roll pack (1 clip per query or `{slot_id: query}`),
    enforcing cross-episode AND intra-pack PHash v2.0 dedup and saving a unified manifest JSON.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    m_path = manifest_path or (out_dir / "broll_manifest.json")

    items = list(queries.items()) if isinstance(queries, dict) else [(f"broll_{i + 1:02d}", q) for i, q in enumerate(queries)]
    batch_phashes: list[str] = []
    batch_sha: set[str] = set()
    all_saved: list[dict[str, Any]] = []

    for slot_id, q in items:
        clips = fetch_motion_broll(
            query=q,
            out_dir=out_dir,
            count=1,
            clip_sec=clip_sec,
            min_width=min_width,
            min_duration_sec=min_duration_sec,
            sources=sources,
            current_ep_prefix=current_ep_prefix,
            phash_threshold=phash_threshold,
            extract_preview=extract_preview,
            manifest_path=m_path,
            filename_prefix=slot_id,
            registry_path=registry_path,
            _batch_phashes=batch_phashes,
            _batch_sha256=batch_sha,
        )
        all_saved.extend(clips)

    manifest = json.loads(m_path.read_text(encoding="utf-8")) if m_path.exists() else {"clips": all_saved}
    manifest["manifest_path"] = str(m_path)
    return manifest


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser(description="HyperFrames Studio v12.0 — Real HD Motion Video B-Roll Engine")
    parser.add_argument("--query", type=str, help="Single B-roll search query")
    parser.add_argument("--queries", nargs="+", help="Multiple B-roll search queries (1 clip each)")
    parser.add_argument("--out-dir", type=Path, required=True, help="Output directory for normalized 9x16 clips")
    parser.add_argument("--count", type=int, default=1, help="Clips per single --query")
    parser.add_argument("--clip-sec", type=float, default=4.5, help="Target clip duration in seconds (default 4.5)")
    parser.add_argument("--sources", nargs="+", choices=["pexels", "pixabay", "wikimedia"], help="Override source order")
    parser.add_argument("--manifest", type=Path, default=None, help="Optional custom manifest JSON path")
    args = parser.parse_args()

    src_tuple = tuple(args.sources) if args.sources else None
    if args.queries:
        res = fetch_broll_pack(
            queries=args.queries,
            out_dir=args.out_dir,
            clip_sec=args.clip_sec,
            sources=src_tuple,
            manifest_path=args.manifest,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    if args.query:
        res = fetch_motion_broll(
            query=args.query,
            out_dir=args.out_dir,
            count=args.count,
            clip_sec=args.clip_sec,
            sources=src_tuple,
            manifest_path=args.manifest,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    parser.error("Provide either --query or --queries")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
