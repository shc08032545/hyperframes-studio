#!/usr/bin/env python3
"""
Host Orchestrator for VRAM-Resident Batch MiniMax-H3-NF4 (24fps + 32 kHz Stereo Audio) on Google Colab A100 / L4.

Features:
  - Provisions A100/L4 or attaches (--attach) to an already-running detached worker across 8-minute waves
  - Streams each finished MP4 back to local disk and uploads immediately to Google Drive
  - Live Telegram status updates (--bot / --status-chat / --status-msg)
  - Resume-safe: skips scenes already saved locally (> 100 KB)
  - Gracefully hands off on --max-runtime-sec without stopping GPU; auto-stops GPU on completion or error
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
WORKER_SCRIPT = BASE_DIR / "remote_h3_nf4_batch_worker.py"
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


def provision_bf16_gpu(session: str, preferred: str) -> str:
    cascade = ["A100", "L4"] if preferred == "A100" else ["L4", "A100"]
    last_err: Exception | None = None
    for cand in cascade:
        cmd = [COLAB_BIN, "new", "-s", session, "--gpu", cand]
        print(f"[CMD] {' '.join(cmd)}", file=sys.stderr, flush=True)
        try:
            proc = subprocess.run(cmd, text=True, capture_output=True, timeout=70)
        except subprocess.TimeoutExpired as exc:
            safe_stop(session)
            last_err = exc
            continue
        if proc.returncode == 0:
            return cand
        low = ((proc.stdout or "") + "\n" + (proc.stderr or "")).lower()
        if any(k in low for k in ("too many", "assignment", "limit", "already")):
            subprocess.run([COLAB_BIN, "stop", "--all"], check=False, timeout=30)
            time.sleep(3)
            retry = subprocess.run(cmd, text=True, capture_output=True, timeout=70)
            if retry.returncode == 0:
                return cand
        last_err = subprocess.CalledProcessError(proc.returncode, cmd, proc.stdout, proc.stderr)
    if last_err:
        raise last_err
    raise RuntimeError("No BF16 Colab GPU (A100/L4) currently available")


def gdrive_ls_names(folder_id: str) -> set[str]:
    try:
        out = subprocess.check_output(["gdrive", "readonly", "ls", folder_id, "--json"], text=True, timeout=30)
        items = json.loads(out) if out.strip() else []
        return {it["name"] for it in items if it.get("mimeType") != "application/vnd.google-apps.folder"}
    except Exception:
        return set()


def upload_to_drive(local_path: Path, folder_id: str) -> str:
    proc = subprocess.run(
        ["gdrive", "mutate", "upload", str(local_path), "--parent", folder_id],
        text=True,
        capture_output=True,
        timeout=120,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Drive upload failed for {local_path.name}: {proc.stderr or proc.stdout}")
    return (proc.stdout or "").strip()


def main() -> None:
    ap = argparse.ArgumentParser(description="Batch MiniMax-H3-NF4 on Colab A100 / L4")
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--drive-folder-id", default=None)
    ap.add_argument("--aspect", default="9:16", choices=["9:16", "16:9", "1:1", "3:4", "4:3"])
    ap.add_argument("--quality", default="fast", choices=["fast", "hd"])
    ap.add_argument("--duration", type=float, default=10.0)
    ap.add_argument("--steps", type=int, default=20)
    ap.add_argument("--full-dit", action="store_true", help="Use full 31B NF4 DiT instead of pruned 20B")
    ap.add_argument("--gpu", default="A100", choices=["A100", "L4"])
    ap.add_argument("--session", default=None)
    ap.add_argument("--attach", action="store_true", help="Attach to an already-running detached batch worker")
    ap.add_argument("--keep-session", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--max-runtime-sec", type=int, default=480)
    ap.add_argument("--bot", default=None)
    ap.add_argument("--status-chat", default=None)
    ap.add_argument("--status-msg", default=None)
    args = ap.parse_args()

    use_pruned = not args.full_dit
    args.out_dir.mkdir(parents=True, exist_ok=True)
    all_jobs: list[dict[str, Any]] = json.loads(args.manifest.read_text(encoding="utf-8"))

    session = args.session or f"h3batch-{uuid.uuid4().hex[:6]}"
    actual_gpu = args.gpu
    stopped = False
    timed_out_window = False
    t0 = time.time()

    existing_drive: set[str] = gdrive_ls_names(args.drive_folder_id) if args.drive_folder_id else set()

    try:
        if not args.attach:
            pending: list[dict[str, Any]] = []
            for job in all_jobs:
                dst = args.out_dir / job["output_filename"]
                if dst.exists() and dst.stat().st_size > 100_000:
                    print(f"[SKIP] Already local: {job['output_filename']}", file=sys.stderr, flush=True)
                    continue
                pending.append(job)
            if args.limit > 0:
                pending = pending[: args.limit]
            if not pending:
                print(json.dumps({"ok": True, "completed_all": True, "message": "All clips already local", "total": len(all_jobs)}, ensure_ascii=False, indent=2))
                return

            actual_gpu = provision_bf16_gpu(session, args.gpu)

            colab_exec_safe(
                session,
                "import os\nos.makedirs('/content/h3_kf', exist_ok=True)\nos.makedirs('/content/h3_batch_out', exist_ok=True)\nprint('DIRS_OK')\n",
                timeout=30,
            )
            subprocess.run([COLAB_BIN, "upload", "-s", session, str(WORKER_SCRIPT), "/content/remote_h3_nf4_batch_worker.py"], check=True)

            remote_jobs: list[dict[str, Any]] = []
            for job in pending:
                kf_local = Path(job["keyframe_local"])
                if not kf_local.exists():
                    raise FileNotFoundError(f"Missing keyframe: {kf_local}")
                kf_remote = f"/content/h3_kf/scene_{int(job['scene_num']):02d}.png"
                subprocess.run([COLAB_BIN, "upload", "-s", session, str(kf_local), kf_remote], check=True)
                rj = dict(job)
                rj["keyframe_remote"] = kf_remote
                remote_jobs.append(rj)

            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tf:
                json.dump(remote_jobs, tf, ensure_ascii=False, indent=2)
                local_rmanifest = Path(tf.name)
            try:
                subprocess.run([COLAB_BIN, "upload", "-s", session, str(local_rmanifest), "/content/h3_batch_manifest.json"], check=True)
            finally:
                local_rmanifest.unlink(missing_ok=True)

            remote_cmd = [
                "python3", "/content/remote_h3_nf4_batch_worker.py",
                "--manifest", "/content/h3_batch_manifest.json",
                "--out-dir", "/content/h3_batch_out",
                "--aspect", args.aspect,
                "--quality", args.quality,
                "--duration", str(args.duration),
                "--steps", str(args.steps),
                "--progress-file", "/content/h3_batch_progress.json",
            ]
            if use_pruned:
                remote_cmd.append("--pruned")

            launch_code = f"""
import os, subprocess, sys
for p in ('/content/h3_batch_progress.json', '/content/h3_batch.log'):
    if os.path.exists(p): os.remove(p)
cmd = {remote_cmd!r}
cmd[0] = sys.executable
logf = open('/content/h3_batch.log', 'w')
proc = subprocess.Popen(cmd, stdout=logf, stderr=subprocess.STDOUT, start_new_session=True)
print('LAUNCHED_PID=' + str(proc.pid))
"""
            rc, out = colab_exec_safe(session, launch_code, timeout=60)
            if rc != 0 or "LAUNCHED_PID=" not in out:
                raise RuntimeError(f"Failed launching H3 batch worker: {out}")
            print(out.strip(), file=sys.stderr, flush=True)

        synced: set[str] = set()
        for existing_local in args.out_dir.glob("SCENE_*.mp4"):
            if existing_local.stat().st_size > 100_000:
                if not args.drive_folder_id or existing_local.name in existing_drive:
                    synced.add(existing_local.name)

        last_msg = ""
        final_state: dict[str, Any] = {}

        while True:
            if time.time() - t0 >= args.max_runtime_sec:
                timed_out_window = True
                print(f"[WINDOW] Reached {args.max_runtime_sec}s cap — exiting cleanly to re-attach!", file=sys.stderr, flush=True)
                break

            time.sleep(25)
            poll_code = """
import json
from pathlib import Path
p = Path('/content/h3_batch_progress.json')
lg = Path('/content/h3_batch.log')
st = json.loads(p.read_text()) if p.exists() else {'status': 'starting'}
tail = lg.read_text(errors='ignore').splitlines()[-3:] if lg.exists() else []
print('H3_BATCH_POLL=' + json.dumps({'state': st, 'tail': tail}, ensure_ascii=False))
"""
            prc, pout = colab_exec_safe(session, poll_code, timeout=45)
            parsed = None
            for line in pout.splitlines():
                if line.strip().startswith("H3_BATCH_POLL="):
                    parsed = json.loads(line.strip().split("=", 1)[1])
            if not parsed:
                print(f"[POLL WARN] empty poll rc={prc}, retrying...", file=sys.stderr, flush=True)
                continue

            st = parsed["state"]
            tail = parsed.get("tail") or []
            status = st.get("status")
            done = int(st.get("done", 0))
            total = int(st.get("total", len(all_jobs)))
            cur = st.get("current") or ""
            gpu_name = st.get("gpu") or actual_gpu

            for item in st.get("completed_files", []):
                fn = item["filename"]
                if fn in synced:
                    continue
                local_dst = args.out_dir / fn
                try:
                    if not local_dst.exists() or local_dst.stat().st_size < 100_000:
                        subprocess.run([COLAB_BIN, "download", "-s", session, f"/content/h3_batch_out/{fn}", str(local_dst)], check=True, timeout=90)
                    if args.drive_folder_id and fn not in existing_drive:
                        upload_to_drive(local_dst, args.drive_folder_id)
                        existing_drive.add(fn)
                    synced.add(fn)
                    print(f"[SYNCED] {fn} ({local_dst.stat().st_size/1e6:.2f} MB, luma={item.get('mean_luma')}, {item.get('elapsed_sec')}s) -> local + Drive", file=sys.stderr, flush=True)
                except Exception as exc:
                    print(f"[SYNC WARN] {fn}: {exc}", file=sys.stderr, flush=True)

            print(f"[H3-BATCH] {status} {done}/{total} synced={len(synced)} | {cur} | tail={tail[-1] if tail else ''}", file=sys.stderr, flush=True)

            started_at = st.get("started_at") or t0
            elapsed_min = round((time.time() - started_at) / 60.0, 1)
            eta_str = f" • ETA ~{round((elapsed_min / done) * (total - done), 1)} นาที" if done > 0 and total > done else ""
            msg_txt = (
                f"🎥 **มองโกลบุกแบกแดด EP.2 — MiniMax-H3-NF4 (วิดีโอ 24fps + เสียง 32 kHz)**\n"
                f"• Colab **{gpu_name}** (`{session}` • `{st.get('resolution','480x832')}` • 10.13 วิ/ฉาก)\n"
                f"• เสร็จแล้ว **{done}/{total} ฉาก** (อัปขึ้น Drive แล้ว {len(synced)} ฉาก • {elapsed_min} นาที{eta_str})\n"
                f"• กำลังทำ: `{cur}`"
            )
            if msg_txt != last_msg:
                update_telegram_status(args.bot, args.status_chat, args.status_msg, msg_txt)
                last_msg = msg_txt

            if status in ("completed", "error"):
                final_state = st
                break

        if not timed_out_window and final_state.get("status") != "completed":
            raise RuntimeError(f"MiniMax-H3-NF4 batch failed: {final_state.get('error')}")

        if not timed_out_window and not args.keep_session:
            safe_stop(session)
            stopped = True

        print(
            json.dumps(
                {
                    "ok": True,
                    "completed_all": not timed_out_window,
                    "gpu": actual_gpu,
                    "session": session,
                    "kept_alive": bool(args.keep_session or timed_out_window),
                    "synced_count": len(synced),
                    "done": final_state.get("done", len(synced)),
                    "failed": final_state.get("failed", []),
                    "wall_elapsed_sec": round(time.time() - t0, 1),
                    "colab_usage_after": get_colab_usage(),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    finally:
        if not args.keep_session and not stopped and not timed_out_window:
            safe_stop(session)


if __name__ == "__main__":
    main()
