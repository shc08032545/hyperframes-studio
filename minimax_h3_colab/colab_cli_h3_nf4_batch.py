#!/usr/bin/env python3
"""
Host Orchestrator for VRAM-Resident Batch MiniMax-H3-NF4 (24fps + 32 kHz Stereo Audio) on Google Colab L4 / A100.

Features:
  - Reuses an existing L4/A100 session (--session) or provisions a fresh L4/A100 GPU
  - Optionally cleans ComfyUI / Krea 2 caches on reused sessions to free disk space
  - Streams each finished MP4 back to local disk and uploads immediately to Google Drive
  - Resume-safe: skips scenes already saved locally (> 100 KB)
  - Always stops Colab GPU cleanly on exit unless --keep-session is specified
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
COLAB_BIN = shutil.which("colab") or "/opt/pyenv/shims/colab"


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
    cascade = ["L4", "A100"]
    order = [preferred] + [g for g in cascade if g != preferred]
    last_err: Exception | None = None
    for cand in order:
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
    raise RuntimeError("No BF16 Colab GPU (L4/A100) currently available")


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
    ap = argparse.ArgumentParser(description="Batch MiniMax-H3-NF4 on Colab L4 / A100")
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--drive-folder-id", default=None)
    ap.add_argument("--aspect", default="9:16", choices=["9:16", "16:9", "1:1", "3:4", "4:3"])
    ap.add_argument("--quality", default="fast", choices=["fast", "hd"])
    ap.add_argument("--duration", type=float, default=10.0)
    ap.add_argument("--steps", type=int, default=20)
    ap.add_argument("--pruned", action="store_true", default=True)
    ap.add_argument("--full-dit", action="store_true", help="Use full 31B NF4 DiT instead of pruned 20B")
    ap.add_argument("--gpu", default="L4", choices=["L4", "A100"])
    ap.add_argument("--session", default=None, help="Reuse an existing L4/A100 Colab session")
    ap.add_argument("--cleanup-comfy", action="store_true", help="Free ComfyUI/Krea2 disk cache on reused session")
    ap.add_argument("--keep-session", action="store_true")
    ap.add_argument("--limit", type=int, default=0, help="Optional max number of pending clips to run (0 = all)")
    ap.add_argument("--max-runtime-sec", type=int, default=14400)
    args = ap.parse_args()

    use_pruned = not args.full_dit
    args.out_dir.mkdir(parents=True, exist_ok=True)
    all_jobs: list[dict[str, Any]] = json.loads(args.manifest.read_text(encoding="utf-8"))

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
        print(json.dumps({"ok": True, "message": "All clips already generated locally", "total": len(all_jobs)}, ensure_ascii=False, indent=2))
        return

    created_new = args.session is None
    session = args.session or f"h3batch-{uuid.uuid4().hex[:6]}"
    actual_gpu = args.gpu
    stopped = False
    t0 = time.time()

    try:
        if created_new:
            actual_gpu = provision_bf16_gpu(session, args.gpu)

        if args.cleanup_comfy:
            colab_exec_safe(
                session,
                "import shutil, os, subprocess\n"
                "subprocess.run(['pkill', '-f', 'ComfyUI/main.py'], check=False)\n"
                "for p in ('/content/ComfyUI', '/content/krea2_out', '/root/.cache/huggingface/hub/models--Comfy-Org--Krea-2', '/root/.cache/huggingface/hub/models--gokaygokay--Krea-2-Realism-LoRA'):\n"
                "    shutil.rmtree(p, ignore_errors=True)\n"
                "print('CLEANED_OK')\n",
                timeout=60,
            )

        colab_exec_safe(
            session,
            "import os\nos.makedirs('/content/h3_kf', exist_ok=True)\nos.makedirs('/content/h3_batch_out', exist_ok=True)\nprint('DIRS_OK')\n",
            timeout=30,
        )

        subprocess.run([COLAB_BIN, "upload", "-s", session, str(WORKER_SCRIPT), "/content/remote_h3_nf4_batch_worker.py"], check=True)

        remote_jobs: list[dict[str, Any]] = []
        for idx, job in enumerate(pending, 1):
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

        downloaded: set[str] = set()
        uploaded_drive: list[str] = []
        final_state: dict[str, Any] = {}

        while time.time() - t0 < args.max_runtime_sec:
            time.sleep(30)
            poll_code = """
import json
from pathlib import Path
p = Path('/content/h3_batch_progress.json')
st = json.loads(p.read_text()) if p.exists() else {'status': 'starting'}
print('H3_BATCH_POLL=' + json.dumps(st, ensure_ascii=False))
"""
            _, pout = colab_exec_safe(session, poll_code, timeout=45)
            st = None
            for line in pout.splitlines():
                if line.strip().startswith("H3_BATCH_POLL="):
                    st = json.loads(line.strip().split("=", 1)[1])
            if not st:
                continue

            print(
                f"[H3-BATCH] {st.get('status')} {st.get('done', 0)}/{st.get('total', len(pending))} | {st.get('current', '')}",
                file=sys.stderr,
                flush=True,
            )

            # Stream-download any newly completed clips immediately!
            for item in st.get("completed_files", []):
                fn = item["filename"]
                if fn in downloaded:
                    continue
                local_dst = args.out_dir / fn
                subprocess.run([COLAB_BIN, "download", "-s", session, f"/content/h3_batch_out/{fn}", str(local_dst)], check=True)
                downloaded.add(fn)
                print(f"[SAVED] {local_dst} ({local_dst.stat().st_size/1e6:.2f} MB)", file=sys.stderr, flush=True)
                if args.drive_folder_id:
                    upload_to_drive(local_dst, args.drive_folder_id)
                    uploaded_drive.append(fn)
                    print(f"[DRIVE] Uploaded {fn}", file=sys.stderr, flush=True)

            if st.get("status") in ("completed", "error"):
                final_state = st
                break

        if not args.keep_session:
            safe_stop(session)
            stopped = True

        print(
            json.dumps(
                {
                    "ok": final_state.get("status") == "completed",
                    "gpu": actual_gpu,
                    "session": session,
                    "downloaded_count": len(downloaded),
                    "uploaded_drive_count": len(uploaded_drive),
                    "failed": final_state.get("failed", []),
                    "worker_status": final_state.get("status", "timeout"),
                    "worker_error": final_state.get("error"),
                    "wall_elapsed_sec": round(time.time() - t0, 1),
                    "colab_usage_after": get_colab_usage(),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        if final_state.get("status") != "completed":
            sys.exit(1)
    finally:
        if not args.keep_session and not stopped:
            safe_stop(session)


if __name__ == "__main__":
    main()
