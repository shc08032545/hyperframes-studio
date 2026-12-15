#!/usr/bin/env python3
"""
High-Speed Headless Google Colab CLI Video Upscaler (Single Video + 15-Clip Batch Drive Folder!).

Modes:
  1) Single local video:
     python3 colab_cli_upscale.py input.mp4 [--gpu T4|L4|G4|A100|H100] [--model general|hq|anime|ffmpeg] [--target 1080] [--upload-drive-folder <ID>]

  2) Batch Google Drive Folder (e.g. 15 scenes -> 1 single Colab GPU session -> auto-push 1080p back to Drive!):
     python3 colab_cli_upscale.py --drive-folder <URL_OR_ID> [--gpu T4|L4|...] [--model general|hq|anime|ffmpeg] [--target 1080]

  3) Batch Local Folder (with optional Drive push):
     python3 colab_cli_upscale.py --local-folder /path/to/15_clips [--upload-drive-folder <ID>] [--gpu T4|L4|...]

Optional live Telegram progress flags (0% Antigravity quota!):
  --bot 9099174153 --status-chat 7469261794 --status-msg 1538
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import uuid
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
WORKER_SCRIPT = BASE_DIR / "remote_upscale_worker.py"
OUT_DIR = BASE_DIR / "outputs"
BRIDGE_DIR = Path("/home/antigravity/shc08032545/antigravity-telegram-bridge")
DEFAULT_OUTBOX_ID = "1uYOEvrxyei_9NDMTr8G-1k1tPwOrJ6QB"
DEFAULT_INBOX_ID = "1aQmE-82-7KmapZRE0XeRPyzCRC7eePgZ"
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi"}


def _nat_key(name: str):
    return [int(tok) if tok.isdigit() else tok.lower() for tok in re.split(r"(\d+)", name)]


def extract_drive_id(raw: str) -> str:
    s = raw.strip()
    m = re.search(r"/folders/([a-zA-Z0-9_-]{15,})", s)
    if m:
        return m.group(1)
    m = re.search(r"/file/d/([a-zA-Z0-9_-]{15,})", s)
    if m:
        return m.group(1)
    m = re.search(r"[?&]id=([a-zA-Z0-9_-]{15,})", s)
    if m:
        return m.group(1)
    return s


def update_telegram_status(bot_id: str | None, chat_id: str | None, msg_id: str | None, text: str) -> None:
    if not (bot_id and chat_id and msg_id):
        return
    try:
        subprocess.run(
            [
                "node", "dist/relay/send-reply.js",
                "--bot", str(bot_id),
                "--chat", str(chat_id),
                "--edit", str(msg_id),
                "--file", "/dev/stdin",
            ],
            cwd=str(BRIDGE_DIR),
            input=text,
            text=True,
            timeout=15,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass


def run_cmd(cmd: list[str], capture: bool = False) -> subprocess.CompletedProcess:
    print(f"[CMD] {' '.join(cmd)}", file=sys.stderr, flush=True)
    return subprocess.run(cmd, check=True, text=True, capture_output=capture)


def gdrive_ls(folder_id: str) -> list[dict]:
    out = subprocess.check_output(["gdrive", "readonly", "ls", folder_id, "--json"], text=True)
    return json.loads(out) if out.strip() else []


def gdrive_ensure_subfolder(parent_id: str, name: str) -> str:
    items = gdrive_ls(parent_id)
    found = next(
        (f for f in items if f.get("name") == name and f.get("mimeType") == "application/vnd.google-apps.folder"),
        None,
    )
    if found:
        return found["id"]
    out = subprocess.check_output(["gdrive", "mutate", "mkdir", name, "--parent", parent_id], text=True)
    m = re.search(r"ID:\s*([a-zA-Z0-9_-]+)", out)
    if m:
        return m.group(1)
    items2 = gdrive_ls(parent_id)
    found2 = next(
        (f for f in items2 if f.get("name") == name and f.get("mimeType") == "application/vnd.google-apps.folder"),
        None,
    )
    if not found2:
        raise RuntimeError(f"Failed to create Drive subfolder '{name}' under {parent_id}")
    return found2["id"]


def gdrive_upload_or_update(local_path: Path, parent_id: str, existing_map: dict[str, str] | None = None) -> dict:
    if existing_map and local_path.name in existing_map:
        fid = existing_map[local_path.name]
        out = subprocess.check_output(["gdrive", "mutate", "update", fid, str(local_path), "--json"], text=True)
        return json.loads(out)
    out = subprocess.check_output(
        ["gdrive", "mutate", "upload", str(local_path), "--parent", parent_id, "--json"],
        text=True,
    )
    return json.loads(out)


def verify_mp4_local(mp4_path: Path) -> dict:
    probe = json.loads(
        subprocess.check_output(
            [
                "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=width,height,nb_frames,duration",
                "-show_entries", "format=duration,size", "-of", "json", str(mp4_path),
            ],
            text=True,
        )
    )
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(mp4_path), "-f", "null", "-"], check=True)
    st = probe["streams"][0]
    return {
        "verified_resolution": f"{st['width']}x{st['height']}",
        "verified_duration_sec": round(float(probe["format"]["duration"]), 2),
        "verified_size_mb": round(mp4_path.stat().st_size / (1024 * 1024), 2),
        "verified_decode_errors": 0,
    }


def get_colab_balance() -> str:
    try:
        out = subprocess.check_output(["colab", "usage"], text=True, timeout=15)
        m = re.search(r"Current balance:\s*([0-9.]+\s*compute units)", out)
        return m.group(1) if m else out.strip().splitlines()[0]
    except Exception:
        return "unknown"


def provision_colab_gpu(session: str, gpu: str) -> str:
    """Provisions a Colab GPU session with stale-session recovery and automatic fallback to T4 on HTTP 503."""
    fallback_order = [gpu] + ([g for g in ("L4", "T4") if g != gpu] if gpu in ("A100", "H100", "G4") else (["T4"] if gpu != "T4" else []))
    last_err: Exception | None = None
    for cand in fallback_order:
        cmd = ["colab", "new", "-s", session, "--gpu", cand]
        print(f"[CMD] {' '.join(cmd)}", file=sys.stderr, flush=True)
        proc = subprocess.run(cmd, text=True, capture_output=True)
        if proc.returncode == 0:
            if proc.stdout:
                print(proc.stdout, end="", file=sys.stderr, flush=True)
            return cand
        combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
        print(combined, file=sys.stderr, flush=True)
        if any(k in combined.lower() for k in ("too many", "assignment", "limit", "already")):
            print("[COLAB RECOVERY] Stopping stale/orphaned Colab sessions and retrying once...", file=sys.stderr, flush=True)
            subprocess.run(["colab", "stop", "--all"], check=False)
            time.sleep(3)
            retry = subprocess.run(cmd, text=True, capture_output=True)
            if retry.returncode == 0:
                if retry.stdout:
                    print(retry.stdout, end="", file=sys.stderr, flush=True)
                return cand
            combined = (retry.stdout or "") + "\n" + (retry.stderr or "")
            print(combined, file=sys.stderr, flush=True)
        if "503" in combined or "unavailable" in combined.lower():
            print(f"[COLAB FALLBACK] {cand} unavailable (HTTP 503), trying next GPU...", file=sys.stderr, flush=True)
            last_err = subprocess.CalledProcessError(proc.returncode, cmd, proc.stdout, proc.stderr)
            continue
        raise subprocess.CalledProcessError(proc.returncode, cmd, proc.stdout, proc.stderr)
    if last_err:
        raise last_err
    raise RuntimeError("Failed to provision any Colab GPU")


def upscale_single(args: argparse.Namespace) -> dict:
    in_path = args.input_video.resolve()
    if not in_path.exists():
        raise SystemExit(f"Input video not found: {in_path}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = args.output or (OUT_DIR / f"{in_path.stem}_{args.target}p_{args.gpu.lower()}.mp4")
    session = f"upscale-{uuid.uuid4().hex[:6]}"
    remote_in = f"/content/{in_path.name}"
    remote_out = f"/content/{out_path.name}"
    remote_worker = "/content/remote_upscale_worker.py"

    t_all = time.time()
    try:
        update_telegram_status(
            args.bot, args.status_chat, args.status_msg,
            f"🚀 กำลังเปิด Colab {args.gpu} GPU + อัปสเกล `{in_path.name}` → {args.target}p (Batch FP16)...",
        )
        provision_colab_gpu(session, args.gpu)
        run_cmd(["colab", "install", "-s", session, "spandrel", "opencv-python-headless"])
        run_cmd(["colab", "upload", "-s", session, str(WORKER_SCRIPT), remote_worker])
        run_cmd(["colab", "upload", "-s", session, str(in_path), remote_in])

        launcher_code = (
            "import sys\n"
            "sys.path.insert(0, '/content')\n"
            "import remote_upscale_worker\n"
            f"remote_upscale_worker.run_upscale({remote_in!r}, {remote_out!r}, {args.model!r}, {args.target})\n"
        )
        launcher_path = OUT_DIR / f".launch_{session}.py"
        launcher_path.write_text(launcher_code, encoding="utf-8")
        lines_out: list[str] = []
        try:
            proc = subprocess.Popen(
                ["colab", "exec", "-s", session, "--timeout", "600", "-f", str(launcher_path)],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            assert proc.stdout is not None
            for line in proc.stdout:
                lines_out.append(line)
                print(line, end="", file=sys.stderr, flush=True)
            rc = proc.wait()
            if rc != 0:
                raise SystemExit(f"Remote upscale failed (exit {rc})")
        finally:
            launcher_path.unlink(missing_ok=True)

        run_cmd(["colab", "download", "-s", session, remote_out, str(out_path)])
        qa = verify_mp4_local(out_path)

        result = {"ok": True, "local_output_path": str(out_path), **qa}
        for line in lines_out:
            if line.startswith("UPSCALE_RESULT_JSON="):
                parsed = json.loads(line.split("=", 1)[1])
                result.update(parsed)
                result["local_output_path"] = str(out_path)

        if args.upload_drive_folder:
            folder_id = extract_drive_id(args.upload_drive_folder)
            up = gdrive_upload_or_update(out_path, folder_id)
            result["output_drive_id"] = up["id"]
            result["output_drive_url"] = f"https://drive.google.com/file/d/{up['id']}/view"

        result["wall_elapsed_sec"] = round(time.time() - t_all, 2)
        return result
    finally:
        subprocess.run(["colab", "stop", "-s", session], check=False)


def upscale_batch_folder(args: argparse.Namespace) -> dict:
    t_all = time.time()
    work_root = Path(tempfile.mkdtemp(prefix="upscale_batch_"))
    in_local = work_root / "in"
    out_local = work_root / "out"
    in_local.mkdir(parents=True, exist_ok=True)
    out_local.mkdir(parents=True, exist_ok=True)

    drive_src_id: str | None = None
    drive_out_folder_id: str | None = None
    folder_label = "local_folder"

    try:
        # 1. Gather input videos (either from Google Drive folder or local folder)
        if args.drive_folder:
            drive_src_id = extract_drive_id(args.drive_folder)
            if drive_src_id.lower() == "inbox":
                drive_src_id = DEFAULT_INBOX_ID
            try:
                finfo = json.loads(
                    subprocess.check_output(["gdrive", "readonly", "info", drive_src_id, "--json"], text=True)
                )
                folder_label = finfo.get("name") or drive_src_id
            except Exception:
                folder_label = drive_src_id

            update_telegram_status(
                args.bot, args.status_chat, args.status_msg,
                f"📥 กำลังดึงรายการฟุตเทจจากโฟลเดอร์ Google Drive `{folder_label}`...",
            )
            items = gdrive_ls(drive_src_id)
            vid_items = sorted(
                [
                    f for f in items
                    if f.get("mimeType") != "application/vnd.google-apps.folder"
                    and Path(f.get("name", "")).suffix.lower() in VIDEO_EXTS
                ],
                key=lambda x: _nat_key(x["name"]),
            )
            if not vid_items:
                raise SystemExit(f"ไม่พบไฟล์วิดีโอ (.mp4/.mov/.mkv/.webm) ในโฟลเดอร์ Drive `{folder_label}` ({drive_src_id})")

            update_telegram_status(
                args.bot, args.status_chat, args.status_msg,
                f"📥 พบฟุตเทจ **{len(vid_items)} คลิป** ใน `{folder_label}` กำลังดาวน์โหลดเตรียมส่งขึ้น Colab {args.gpu} GPU...",
            )
            for vi in vid_items:
                dst = in_local / vi["name"]
                subprocess.run(
                    ["gdrive", "readonly", "download", vi["id"], "--output", str(dst)],
                    check=True,
                    stdout=subprocess.DEVNULL,
                )
            # Determine target Drive output folder
            if args.upload_drive_folder:
                drive_out_folder_id = extract_drive_id(args.upload_drive_folder)
            else:
                drive_out_folder_id = gdrive_ensure_subfolder(drive_src_id, args.out_folder_name)
        else:
            src_dir = args.local_folder.resolve()
            if not src_dir.is_dir():
                raise SystemExit(f"Local folder not found: {src_dir}")
            folder_label = src_dir.name
            vids = sorted(
                [p for p in src_dir.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTS],
                key=lambda p: _nat_key(p.name),
            )
            if not vids:
                raise SystemExit(f"No videos found in {src_dir}")
            for vp in vids:
                shutil.copy2(vp, in_local / vp.name)
            if args.upload_drive_folder:
                parent_id = extract_drive_id(args.upload_drive_folder)
                drive_out_folder_id = gdrive_ensure_subfolder(parent_id, f"{folder_label}_{args.target}p")
            else:
                drive_out_folder_id = gdrive_ensure_subfolder(DEFAULT_OUTBOX_ID, f"{folder_label}_{args.target}p")

        local_videos = sorted(
            [p for p in in_local.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTS],
            key=lambda p: _nat_key(p.name),
        )
        total_clips = len(local_videos)

        # Pack all clips into a single uncompressed tar for 1 fast upload!
        tar_in = work_root / "batch_in.tar"
        with tarfile.open(tar_in, "w") as tf:
            for vp in local_videos:
                tf.add(vp, arcname=vp.name)

        session = f"batch-{uuid.uuid4().hex[:6]}"
        try:
            update_telegram_status(
                args.bot, args.status_chat, args.status_msg,
                f"🚀 เปิด **1 เซสชัน Colab {args.gpu} GPU** สำหรับฟุตเทจ **{total_clips} คลิป** (`{folder_label}`) + โมเดล `{args.model}` (Batch FP16)...",
            )
            provision_colab_gpu(session, args.gpu)
            run_cmd(["colab", "install", "-s", session, "spandrel", "opencv-python-headless"])
            run_cmd(["colab", "upload", "-s", session, str(WORKER_SCRIPT), "/content/remote_upscale_worker.py"])
            run_cmd(["colab", "upload", "-s", session, str(tar_in), "/content/batch_in.tar"])

            launcher_code = (
                "import sys, tarfile\n"
                "from pathlib import Path\n"
                "in_d = Path('/content/batch_in')\n"
                "out_d = Path('/content/batch_out')\n"
                "in_d.mkdir(parents=True, exist_ok=True)\n"
                "out_d.mkdir(parents=True, exist_ok=True)\n"
                "with tarfile.open('/content/batch_in.tar', 'r') as tf:\n"
                "    tf.extractall(in_d)\n"
                "sys.path.insert(0, '/content')\n"
                "import remote_upscale_worker\n"
                f"remote_upscale_worker.run_batch_folder(in_d, out_d, {args.model!r}, {args.target})\n"
            )
            launcher_path = work_root / f"launch_{session}.py"
            launcher_path.write_text(launcher_code, encoding="utf-8")

            batch_summary: dict | None = None
            proc = subprocess.Popen(
                ["colab", "exec", "-s", session, "--timeout", "900", "-f", str(launcher_path)],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            assert proc.stdout is not None
            last_tg = 0.0
            for line in proc.stdout:
                print(line, end="", file=sys.stderr, flush=True)
                s_line = line.strip()
                if s_line.startswith("BATCH_PROGRESS="):
                    try:
                        p = json.loads(s_line.split("=", 1)[1])
                        if time.time() - last_tg >= 4.0 or p["done"] == p["total"]:
                            update_telegram_status(
                                args.bot, args.status_chat, args.status_msg,
                                f"⚡ กำลังอัปสเกล Batch `{folder_label}` บน Colab **{args.gpu}**: **{p['done']}/{p['total']} คลิป**\n"
                                f"• ล่าสุด: `{p['file']}` ({p['elapsed_sec']} วิ • {p['proc_fps']} fps • {p['size_mb']} MB)",
                            )
                            last_tg = time.time()
                    except Exception:
                        pass
                elif s_line.startswith("BATCH_RESULT_JSON="):
                    batch_summary = json.loads(s_line.split("=", 1)[1])
            rc = proc.wait()
            if rc != 0:
                raise SystemExit(f"Remote batch upscale failed (exit {rc})")
            if not batch_summary or not batch_summary.get("results"):
                raise SystemExit("Remote batch finished without producing results")

            # Download all finished 1080p clips from Colab, verify, and push to Google Drive!
            update_telegram_status(
                args.bot, args.status_chat, args.status_msg,
                f"☁️ อัปสเกลครบ {batch_summary['succeeded']}/{total_clips} คลิปแล้ว! กำลังดึงไฟล์กลับ + ตรวจคุณภาพ + Push ขึ้น Google Drive...",
            )

            existing_out_map: dict[str, str] = {}
            if drive_out_folder_id:
                existing_out_map = {
                    f["name"]: f["id"]
                    for f in gdrive_ls(drive_out_folder_id)
                    if f.get("mimeType") != "application/vnd.google-apps.folder"
                }

            saved_dir = OUT_DIR / f"{folder_label}_{args.target}p"
            saved_dir.mkdir(parents=True, exist_ok=True)
            uploaded_files: list[dict] = []

            for idx_r, r in enumerate(batch_summary["results"], 1):
                out_name = r["output_filename"]
                local_mp4 = saved_dir / out_name
                run_cmd(["colab", "download", "-s", session, f"/content/batch_out/{out_name}", str(local_mp4)])
                qa = verify_mp4_local(local_mp4)
                entry = {**r, **qa, "local_output_path": str(local_mp4)}
                if drive_out_folder_id:
                    up = gdrive_upload_or_update(local_mp4, drive_out_folder_id, existing_out_map)
                    entry["drive_id"] = up["id"]
                    entry["drive_url"] = f"https://drive.google.com/file/d/{up['id']}/view"
                uploaded_files.append(entry)
                if idx_r % 5 == 0 or idx_r == len(batch_summary["results"]):
                    update_telegram_status(
                        args.bot, args.status_chat, args.status_msg,
                        f"☁️ กำลัง Push ไฟล์ 1080p ขึ้น Google Drive: **{idx_r}/{len(batch_summary['results'])} คลิป**...",
                    )
        finally:
            # ALWAYS release Colab GPU VM immediately!
            subprocess.run(["colab", "stop", "-s", session], check=False)

        balance_after = get_colab_balance()
        final_res = {
            "ok": True,
            "mode": "batch_folder",
            "folder_name": folder_label,
            "gpu": args.gpu,
            "model": args.model,
            "target": args.target,
            "total_clips": total_clips,
            "succeeded": len(uploaded_files),
            "failed": batch_summary.get("failed", []),
            "total_gpu_elapsed_sec": batch_summary.get("total_elapsed_sec"),
            "wall_elapsed_sec": round(time.time() - t_all, 2),
            "colab_balance_after": balance_after,
            "output_drive_folder_id": drive_out_folder_id,
            "output_drive_folder_url": (
                f"https://drive.google.com/drive/folders/{drive_out_folder_id}" if drive_out_folder_id else None
            ),
            "local_output_dir": str(saved_dir),
            "files": uploaded_files,
        }
        return final_res
    finally:
        shutil.rmtree(work_root, ignore_errors=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Headless Google Colab CLI GPU Video Upscaler (Single + Batch Folder)")
    ap.add_argument("input_video", nargs="?", type=Path, default=None)
    ap.add_argument("--drive-folder", default=None, help="Google Drive folder URL, ID, or 'inbox'")
    ap.add_argument("--local-folder", type=Path, default=None, help="Local directory of videos to batch upscale")
    ap.add_argument("--upload-drive-folder", default=None, help="Override destination Google Drive folder URL/ID")
    ap.add_argument("--out-folder-name", default="1080p_upscaled", help="Subfolder created inside source Drive folder")
    ap.add_argument("--gpu", default="T4", choices=["T4", "L4", "G4", "A100", "H100"])
    ap.add_argument("--model", default="general", choices=["general", "hq", "anime", "ffmpeg"])
    ap.add_argument("--target", type=int, default=1080)
    ap.add_argument("--output", type=Path, default=None)
    ap.add_argument("--bot", default=None)
    ap.add_argument("--status-chat", default=None)
    ap.add_argument("--status-msg", default=None)
    args = ap.parse_args()

    if args.drive_folder or args.local_folder:
        res = upscale_batch_folder(args)
    elif args.input_video:
        res = upscale_single(args)
    else:
        ap.error("Provide either input_video, --drive-folder, or --local-folder")
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
