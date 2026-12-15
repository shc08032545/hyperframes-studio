#!/usr/bin/env python3
"""
VM-side Controller for Telegram <-> Google Drive <-> Google Colab GPU Video Upscaler (360p -> 1080p).

Subcommands:
  python3 upscale_job.py status
      Reads `worker_status.json` from Google Drive (`video-upscaler-colab`) to report live Colab GPU status.

  python3 upscale_job.py submit <video_path> [--model auto|general|hq|anime|ffmpeg] [--target 1080] [--wait 600]
      Uploads input video + job JSON to Drive `inbox/`, polls `outbox/` for finished 1080p MP4,
      downloads it locally, and outputs full JSON summary including Drive link.

  python3 upscale_job.py local <video_path> [--target 1080]
      Fast local CPU fallback using FFmpeg Cinema Restore (hqdn3d + lanczos 1080p + cas).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "drive_config.json"
OUT_LOCAL_DIR = BASE_DIR / "outputs"
FFMPEG = "/home/antigravity/.local/bin/ffmpeg" if os.path.exists("/home/antigravity/.local/bin/ffmpeg") else "ffmpeg"
FFPROBE = "/home/antigravity/.local/bin/ffprobe" if os.path.exists("/home/antigravity/.local/bin/ffprobe") else "ffprobe"

DEFAULT_CONFIG = {
    "root_id": "1ziwI5Svu0glGdpKzK_opWk8Cv98XIOVK",
    "inbox_id": "1aQmE-82-7KmapZRE0XeRPyzCRC7eePgZ",
    "processing_id": "1O4uaKywiBeerYmcP6fuO0JLd9scs_RMq",
    "outbox_id": "1uYOEvrxyei_9NDMTr8G-1k1tPwOrJ6QB",
    "notebook_id": "",
}


def load_config() -> dict:
    if CONFIG_PATH.exists():
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        return {**DEFAULT_CONFIG, **cfg}
    return dict(DEFAULT_CONFIG)


def gdrive_ls(folder_id: str) -> list[dict]:
    out = subprocess.check_output(["gdrive", "readonly", "ls", folder_id, "--json"], text=True)
    return json.loads(out) if out.strip() else []


def gdrive_upload(local_path: Path, parent_id: str) -> dict:
    out = subprocess.check_output(
        ["gdrive", "mutate", "upload", str(local_path), "--parent", parent_id, "--json"],
        text=True,
    )
    return json.loads(out)


def gdrive_download(file_id: str, dst_path: Path) -> Path:
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["gdrive", "readonly", "download", file_id, "--output", str(dst_path)],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    return dst_path


def probe_video(path: Path) -> dict:
    raw = subprocess.check_output(
        [FFPROBE, "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height,r_frame_rate,duration",
         "-show_entries", "format=duration", "-of", "json", str(path)],
        text=True,
    )
    d = json.loads(raw)
    st = d["streams"][0]
    w, h = int(st["width"]), int(st["height"])
    dur = float(st.get("duration") or d.get("format", {}).get("duration") or 0.0)
    return {"width": w, "height": h, "duration": round(dur, 2)}


def cmd_status() -> dict:
    cfg = load_config()
    items = gdrive_ls(cfg["root_id"])
    st_file = next((f for f in items if f.get("name") == "worker_status.json"), None)
    colab_url = (
        f"https://colab.research.google.com/drive/{cfg['notebook_id']}"
        if cfg.get("notebook_id")
        else f"https://drive.google.com/drive/folders/{cfg['root_id']}"
    )
    if not st_file:
        res = {
            "online": False,
            "state": "not_started",
            "reason": "ยังไม่พบไฟล์ worker_status.json (ยังไม่ได้กด Run ใน Google Colab)",
            "colab_url": colab_url,
            "drive_folder_url": f"https://drive.google.com/drive/folders/{cfg['root_id']}",
        }
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return res

    with tempfile.TemporaryDirectory() as td:
        local_st = Path(td) / "worker_status.json"
        gdrive_download(st_file["id"], local_st)
        data = json.loads(local_st.read_text(encoding="utf-8"))

    age_s = round(time.time() - float(data.get("heartbeat_epoch", 0)), 1)
    is_online = bool(data.get("online")) and age_s <= 90.0
    data["online_live"] = is_online
    data["heartbeat_age_sec"] = age_s
    data["colab_url"] = colab_url
    data["drive_folder_url"] = f"https://drive.google.com/drive/folders/{cfg['root_id']}"
    print(json.dumps(data, ensure_ascii=False, indent=2))
    return data


def cmd_submit(video_path: Path, model: str, target_short: int, wait_sec: int) -> dict:
    if not video_path.exists():
        raise SystemExit(f"Video not found: {video_path}")
    cfg = load_config()
    meta = probe_video(video_path)
    job_id = time.strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:6]

    # Upload video first so Colab never sees job json before video is ready
    up_vid = gdrive_upload(video_path, cfg["inbox_id"])
    job_payload = {
        "job_id": job_id,
        "input_filename": video_path.name,
        "input_drive_id": up_vid["id"],
        "input_resolution": f"{meta['width']}x{meta['height']}",
        "model": model,
        "target_short": target_short,
        "created_epoch": round(time.time(), 1),
    }
    with tempfile.TemporaryDirectory() as td:
        jp = Path(td) / f"job_{job_id}.json"
        jp.write_text(json.dumps(job_payload, ensure_ascii=False, indent=2), encoding="utf-8")
        up_job = gdrive_upload(jp, cfg["inbox_id"])

    print(
        json.dumps(
            {
                "stage": "submitted",
                "job_id": job_id,
                "input_resolution": f"{meta['width']}x{meta['height']}",
                "input_duration": meta["duration"],
                "video_drive_id": up_vid["id"],
                "job_drive_id": up_job["id"],
            },
            ensure_ascii=False,
        ),
        flush=True,
    )

    if wait_sec <= 0:
        return job_payload

    res_name = f"job_{job_id}_result.json"
    deadline = time.time() + wait_sec
    while time.time() < deadline:
        out_items = gdrive_ls(cfg["outbox_id"])
        res_entry = next((f for f in out_items if f.get("name") == res_name), None)
        if res_entry:
            with tempfile.TemporaryDirectory() as td:
                local_res = Path(td) / res_name
                gdrive_download(res_entry["id"], local_res)
                result = json.loads(local_res.read_text(encoding="utf-8"))

            if not result.get("ok"):
                print(json.dumps(result, ensure_ascii=False, indent=2))
                raise SystemExit(f"Colab job failed: {result.get('error')}")

            out_fname = result["output_filename"]
            mp4_entry = next((f for f in out_items if f.get("name") == out_fname), None)
            if not mp4_entry:
                time.sleep(3)
                continue

            OUT_LOCAL_DIR.mkdir(parents=True, exist_ok=True)
            local_mp4 = OUT_LOCAL_DIR / out_fname
            gdrive_download(mp4_entry["id"], local_mp4)
            result["local_output_path"] = str(local_mp4)
            result["output_drive_id"] = mp4_entry["id"]
            result["output_drive_url"] = f"https://drive.google.com/file/d/{mp4_entry['id']}/view"
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return result
        time.sleep(5)

    raise SystemExit(
        f"Timed out after {wait_sec}s waiting for Colab GPU worker (job_id={job_id}). "
        "กรุณาเช็กว่าเปิดหน้า Google Colab และกด Run all อยู่หรือไม่"
    )


def cmd_local(video_path: Path, target_short: int) -> dict:
    if not video_path.exists():
        raise SystemExit(f"Video not found: {video_path}")
    meta = probe_video(video_path)
    w, h = meta["width"], meta["height"]
    if w >= h:
        out_h = target_short
        out_w = int(round((w / h) * out_h))
    else:
        out_w = target_short
        out_h = int(round((h / w) * out_w))
    out_w += out_w % 2
    out_h += out_h % 2

    OUT_LOCAL_DIR.mkdir(parents=True, exist_ok=True)
    out_mp4 = OUT_LOCAL_DIR / f"{video_path.stem}_{target_short}p_local.mp4"
    t0 = time.time()
    vf = f"hqdn3d=1.5:1.5:4:4,scale={out_w}:{out_h}:flags=lanczos,cas=0.35,eq=contrast=1.03:saturation=1.04"
    subprocess.run(
        [FFMPEG, "-y", "-v", "error", "-i", str(video_path),
         "-vf", vf, "-c:v", "libx264", "-crf", "18", "-preset", "fast", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out_mp4)],
        check=True,
    )
    res = {
        "ok": True,
        "engine": "local_ffmpeg_cinema_restore",
        "input_resolution": f"{w}x{h}",
        "output_resolution": f"{out_w}x{out_h}",
        "elapsed_sec": round(time.time() - t0, 2),
        "size_mb": round(out_mp4.stat().st_size / (1024 * 1024), 2),
        "local_output_path": str(out_mp4),
    }
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return res


def main() -> None:
    ap = argparse.ArgumentParser(description="Colab GPU Video Upscaler Controller")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status", help="Check live Colab GPU worker status from Google Drive")

    p_sub = sub.add_parser("submit", help="Submit video to Colab GPU queue on Google Drive")
    p_sub.add_argument("video", type=Path)
    p_sub.add_argument("--model", default="auto", choices=["auto", "general", "hq", "anime", "ffmpeg"])
    p_sub.add_argument("--target", type=int, default=1080)
    p_sub.add_argument("--wait", type=int, default=600)

    p_loc = sub.add_parser("local", help="Fast local FFmpeg 1080p Cinema Restore fallback")
    p_loc.add_argument("video", type=Path)
    p_loc.add_argument("--target", type=int, default=1080)

    args = ap.parse_args()
    if args.cmd == "status":
        cmd_status()
    elif args.cmd == "submit":
        cmd_submit(args.video, args.model, args.target, args.wait)
    elif args.cmd == "local":
        cmd_local(args.video, args.target)


if __name__ == "__main__":
    main()
