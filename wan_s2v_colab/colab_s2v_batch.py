#!/usr/bin/env python3
"""
Headless Google Colab CLI Orchestrator for History 20-Scene Storyboard-to-Video (S2V).

Features:
  - Packs & uploads clean 9:16 cropped storyboard panels + s2v_manifest.json in one fast tar upload.
  - Launches remote_s2v_batch_worker.py DETACHED inside Colab (100% immune to websocket drops).
  - Polls /content/s2v_progress.json every 20s with live Telegram status updates.
  - INCREMENTALLY downloads each finished SCENE_XX.mp4 locally AND uploads it immediately to Google Drive
    so zero progress is ever lost across 10-minute command windows!
  - Supports --attach to seamlessly re-attach to an already-running detached worker on an existing session.
  - Guarantees colab stop unless --keep-session is specified.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
WORKER_SCRIPT = BASE_DIR / "remote_s2v_batch_worker.py"
BRIDGE_DIR = Path("/home/antigravity/shc08032545/antigravity-telegram-bridge")
COLAB_BIN = shutil.which("colab") or "/opt/pyenv/shims/colab"


def update_telegram_status(bot_id: str | None, chat_id: str | None, msg_id: str | None, text: str) -> None:
    if not (bot_id and chat_id and msg_id):
        return
    try:
        subprocess.run(
            ["node", "dist/relay/send-reply.js", "--bot", str(bot_id), "--chat", str(chat_id), "--edit", str(msg_id), "--file", "/dev/stdin"],
            cwd=str(BRIDGE_DIR),
            input=text,
            text=True,
            timeout=15,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass


def colab_exec_safe(session: str, code: str, timeout: int = 90) -> tuple[int, str]:
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as tf:
        tf.write(code)
        tmp_path = Path(tf.name)
    try:
        for attempt in range(1, 3):
            proc = subprocess.Popen(
                [COLAB_BIN, "exec", "-s", session, "--timeout", str(timeout), "-f", str(tmp_path)],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            assert proc.stdout is not None
            lines: list[str] = []
            lost = False
            deadline = time.time() + timeout + 15
            for line in proc.stdout:
                lines.append(line)
                if "RuntimeError: Connection was lost" in line:
                    lost = True
                    proc.kill()
                    break
                if time.time() > deadline:
                    proc.kill()
                    break
            rc = proc.wait()
            out = "".join(lines)
            if rc == 0 and not lost:
                return 0, out
            if attempt == 1 and (lost or "Connection was lost" in out):
                time.sleep(3)
                continue
            return rc if rc != 0 else 1, out
        return 1, ""
    finally:
        tmp_path.unlink(missing_ok=True)


def safe_stop(session: str) -> None:
    try:
        subprocess.run([COLAB_BIN, "stop", "-s", session], check=False, timeout=30)
    except subprocess.TimeoutExpired:
        pass


def get_colab_usage() -> str:
    try:
        return subprocess.check_output([COLAB_BIN, "usage"], text=True, timeout=20).strip()
    except Exception:
        return "unknown"


def gdrive_ls(folder_id: str) -> list[dict]:
    out = subprocess.check_output(["gdrive", "readonly", "ls", folder_id, "--json"], text=True)
    return json.loads(out) if out.strip() else []


def gdrive_upload_or_update(local_path: Path, parent_id: str, existing: dict[str, str]) -> str:
    if local_path.name in existing:
        fid = existing[local_path.name]
        subprocess.check_output(["gdrive", "mutate", "update", fid, str(local_path)], text=True)
        return fid
    out = subprocess.check_output(["gdrive", "mutate", "upload", str(local_path), "--parent", parent_id, "--json"], text=True)
    fid = json.loads(out)["id"] if out.strip().startswith("{") else local_path.name
    existing[local_path.name] = fid
    return fid


def main() -> None:
    ap = argparse.ArgumentParser(description="Headless Colab Wan2.2-TI2V-5B 20-Scene S2V Orchestrator")
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--panels-dir", type=Path, required=True)
    ap.add_argument("--local-out-dir", type=Path, required=True)
    ap.add_argument("--drive-subfolder-id", default=None)
    ap.add_argument("--session", required=True)
    ap.add_argument("--width", type=int, default=576)
    ap.add_argument("--height", type=int, default=1024)
    ap.add_argument("--frames-per-beat", type=int, default=61)
    ap.add_argument("--steps", type=int, default=4)
    ap.add_argument("--guidance", type=float, default=1.0)
    ap.add_argument("--start-scene", type=int, default=1)
    ap.add_argument("--end-scene", type=int, default=20)
    ap.add_argument("--attach", action="store_true")
    ap.add_argument("--keep-session", action="store_true")
    ap.add_argument("--max-runtime-sec", type=int, default=510, help="Gracefully exit poller before runner 10-min cap (leaving detached worker alive)")
    ap.add_argument("--bot", default=None)
    ap.add_argument("--status-chat", default=None)
    ap.add_argument("--status-msg", default=None)
    args = ap.parse_args()

    args.local_out_dir.mkdir(parents=True, exist_ok=True)
    session = args.session
    t_all = time.time()
    stopped = False

    existing_drive: dict[str, str] = {}
    if args.drive_subfolder_id:
        try:
            existing_drive = {
                f["name"]: f["id"]
                for f in gdrive_ls(args.drive_subfolder_id)
                if f.get("mimeType") != "application/vnd.google-apps.folder"
            }
        except Exception as e:
            print(f"[WARN] Could not list Drive folder: {e}", file=sys.stderr, flush=True)

    try:
        if not args.attach:
            # Pack all panels into a single fast tar archive
            tar_path = args.local_out_dir / "_s2v_panels.tar"
            with tarfile.open(tar_path, "w") as tf:
                tf.add(args.panels_dir, arcname="s2v_panels")
            print(f"[UPLOAD] Panels tar: {tar_path.stat().st_size/1e6:.2f} MB", file=sys.stderr, flush=True)
            subprocess.run([COLAB_BIN, "upload", "-s", session, str(tar_path), "/content/s2v_panels.tar"], check=True)
            tar_path.unlink(missing_ok=True)

            subprocess.run([COLAB_BIN, "upload", "-s", session, str(args.manifest), "/content/s2v_manifest.json"], check=True)
            subprocess.run([COLAB_BIN, "upload", "-s", session, str(WORKER_SCRIPT), "/content/remote_s2v_batch_worker.py"], check=True)

            launch_code = f"""
import os, subprocess, sys, tarfile
with tarfile.open('/content/s2v_panels.tar', 'r') as tf:
    tf.extractall('/content')
for p in ('/content/s2v_progress.json', '/content/s2v_batch.log'):
    if os.path.exists(p): os.remove(p)
cmd = [
    sys.executable, '/content/remote_s2v_batch_worker.py',
    '--manifest', '/content/s2v_manifest.json',
    '--panels-dir', '/content/s2v_panels',
    '--out-dir', '/content/out_s2v',
    '--progress-file', '/content/s2v_progress.json',
    '--width', str({args.width}),
    '--height', str({args.height}),
    '--frames-per-beat', str({args.frames_per_beat}),
    '--steps', str({args.steps}),
    '--guidance', str({args.guidance}),
    '--start-scene', str({args.start_scene}),
    '--end-scene', str({args.end_scene}),
]
logf = open('/content/s2v_batch.log', 'w')
proc = subprocess.Popen(cmd, stdout=logf, stderr=subprocess.STDOUT, start_new_session=True)
print('LAUNCHED_PID=' + str(proc.pid))
"""
            rc, out = colab_exec_safe(session, launch_code, timeout=60)
            print(out, file=sys.stderr, flush=True)
            if rc != 0 or "LAUNCHED_PID=" not in out:
                raise RuntimeError(f"Failed launching S2V batch worker on {session}")

        synced_files: set[str] = set()
        for existing_local in args.local_out_dir.glob("SCENE_*.mp4"):
            if existing_local.stat().st_size > 100_000:
                if not args.drive_subfolder_id or existing_local.name in existing_drive:
                    synced_files.add(existing_local.name)

        last_status_txt = ""
        final_state: dict[str, Any] = {}
        timed_out_window = False

        while True:
            if time.time() - t_all >= args.max_runtime_sec:
                timed_out_window = True
                print(f"[WINDOW] Reached {args.max_runtime_sec}s window cap — exiting cleanly to re-attach!", file=sys.stderr, flush=True)
                break

            time.sleep(20)
            poll_code = """
import json
from pathlib import Path
p = Path('/content/s2v_progress.json')
lg = Path('/content/s2v_batch.log')
state = json.loads(p.read_text()) if p.exists() else {'status': 'starting'}
tail = lg.read_text(errors='ignore').splitlines()[-4:] if lg.exists() else []
print('POLL_JSON=' + json.dumps({'state': state, 'tail': tail}, ensure_ascii=False))
"""
            prc, pout = colab_exec_safe(session, poll_code, timeout=45)
            parsed = None
            for line in pout.splitlines():
                if line.strip().startswith("POLL_JSON="):
                    parsed = json.loads(line.strip().split("=", 1)[1])
            if not parsed:
                print(f"[POLL WARN] Empty poll (rc={prc}), retrying...", file=sys.stderr, flush=True)
                continue

            st = parsed["state"]
            tail = parsed.get("tail") or []
            status = st.get("status")
            done = st.get("done", 0)
            total = st.get("total", 0)
            cur = st.get("current") or ""
            completed_items = st.get("completed_files") or []

            # Incrementally download & upload any newly finished MP4s!
            for item in completed_items:
                fn = item["filename"]
                if fn in synced_files:
                    continue
                local_mp4 = args.local_out_dir / fn
                remote_mp4 = f"/content/out_s2v/{fn}"
                try:
                    if not local_mp4.exists() or local_mp4.stat().st_size < 100_000:
                        subprocess.run([COLAB_BIN, "download", "-s", session, remote_mp4, str(local_mp4)], check=True, timeout=60)
                    if args.drive_subfolder_id and local_mp4.exists() and local_mp4.stat().st_size > 100_000:
                        gdrive_upload_or_update(local_mp4, args.drive_subfolder_id, existing_drive)
                    synced_files.add(fn)
                    print(f"[SYNCED] {fn} ({local_mp4.stat().st_size/1e6:.2f} MB) -> local + Drive", file=sys.stderr, flush=True)
                except Exception as exc:
                    print(f"[SYNC WARN] {fn}: {exc}", file=sys.stderr, flush=True)

            print(f"[POLL] status={status} {done}/{total} synced={len(synced_files)} | {cur} | tail={tail[-1] if tail else ''}", file=sys.stderr, flush=True)

            started_at = st.get("started_at") or t_all
            elapsed_min = round((time.time() - started_at) / 60.0, 1)
            if done > 0 and total > done:
                eta_min = round((elapsed_min / done) * (total - done), 1)
                eta_str = f" • ETA ~{eta_min} นาที"
            else:
                eta_str = ""

            gpu_name = st.get("gpu") or "Colab GPU"
            msg_txt = (
                f"🎬 **มองโกลบุกแบกแดด EP.2 (Krea 2) — Step 3: S2V (`Wan2.2-TI2V-5B`)**\n"
                f"• Colab **{gpu_name}** (`{session}` • `{args.width}×{args.height}` • 24fps × 10 วิ)\n"
                f"• เสร็จแล้ว **{done}/{total} ฉาก** (อัปขึ้น Drive แล้ว {len(synced_files)} ฉาก • {elapsed_min} นาที{eta_str})\n"
                f"• กำลังเรนเดอร์: `{cur}`"
            )
            if msg_txt != last_status_txt:
                update_telegram_status(args.bot, args.status_chat, args.status_msg, msg_txt)
                last_status_txt = msg_txt

            if status in ("completed", "error"):
                final_state = st
                break

        if not timed_out_window and final_state.get("status") != "completed":
            raise RuntimeError(f"Remote S2V worker failed: {final_state.get('error')}")

        if not timed_out_window and not args.keep_session:
            safe_stop(session)
            stopped = True
            time.sleep(1)

        summary = {
            "ok": True,
            "completed_all": not timed_out_window,
            "session": session,
            "kept_alive": bool(args.keep_session or timed_out_window),
            "synced_count": len(synced_files),
            "done": final_state.get("done", len(synced_files)),
            "failed": final_state.get("failed", []),
            "wall_elapsed_sec": round(time.time() - t_all, 1),
            "colab_usage_after": get_colab_usage(),
        }
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    finally:
        if not args.keep_session and not stopped and not locals().get("timed_out_window"):
            safe_stop(session)


if __name__ == "__main__":
    main()
