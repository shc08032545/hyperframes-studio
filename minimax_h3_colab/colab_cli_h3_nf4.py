#!/usr/bin/env python3
"""
Headless Google Colab CLI Orchestrator for MiniMax-H3-NF4 (DiffSynth-Studio).

Generates 24fps Video + Synchronized 32 kHz Stereo Audio on Colab L4 (22 GB VRAM) or T4 High-RAM (15 GB VRAM)
using 4-bit NF4 weights (~28 GB total download vs 124 GB full BF16).

Usage:
  minimax-h3-nf4 --workflow t2va --prompt "..." --aspect 9:16 --duration 5
  minimax-h3-nf4 --workflow fl2va --image frame1.png --prompt "..." --pruned
  minimax-h3-nf4 --workflow ref2va --ref-image char.png --ref-image loc.png --prompt "..."
  minimax-h3-nf4 --setup-test --gpu L4
  minimax-h3-nf4 --stop-all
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
WORKER_SCRIPT = BASE_DIR / "remote_h3_nf4_worker.py"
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


def provision_gpu(session: str, gpu: str) -> str:
    # MiniMax-H3 requires native BF16 (SM >= 8.0: L4 / A100); FP16 on Turing T4 overflows to NaN.
    cascade = ["L4", "A100"]
    order = [gpu] + [g for g in cascade if g != gpu]
    last_err: Exception | None = None
    for cand in order:
        cmd = [COLAB_BIN, "new", "-s", session, "--gpu", cand]
        if cand == "T4":
            cmd.append("--high-mem")
        print(f"[CMD] {' '.join(cmd)}", file=sys.stderr, flush=True)
        try:
            proc = subprocess.run(cmd, text=True, capture_output=True, timeout=65)
        except subprocess.TimeoutExpired as exc:
            safe_stop(session)
            last_err = exc
            continue
        if proc.returncode == 0:
            return f"{cand}-highmem" if cand == "T4" else cand
        low = ((proc.stdout or "") + "\n" + (proc.stderr or "")).lower()
        if any(k in low for k in ("too many", "assignment", "limit", "already")):
            subprocess.run([COLAB_BIN, "stop", "--all"], check=False, timeout=30)
            time.sleep(3)
            retry = subprocess.run(cmd, text=True, capture_output=True, timeout=65)
            if retry.returncode == 0:
                return f"{cand}-highmem" if cand == "T4" else cand
        last_err = subprocess.CalledProcessError(proc.returncode, cmd, proc.stdout, proc.stderr)
    if last_err:
        raise last_err
    raise RuntimeError("No Colab GPU available")


def main() -> None:
    ap = argparse.ArgumentParser(description="MiniMax-H3-NF4 (DiffSynth-Studio) on Google Colab CLI — 24fps + 32kHz Audio")
    ap.add_argument("--setup-test", action="store_true")
    ap.add_argument("--stop-all", action="store_true")
    ap.add_argument("--workflow", default="t2va", choices=["t2va", "fl2va", "ref2va"])
    ap.add_argument("--prompt", default="")
    ap.add_argument("--image", type=Path, default=None, help="First keyframe image (fl2va)")
    ap.add_argument("--last-image", type=Path, default=None, help="Last keyframe image (fl2va)")
    ap.add_argument("--ref-image", type=Path, action="append", default=[], help="Reference image for ref2va (up to 9)")
    ap.add_argument("--aspect", default="9:16", choices=["9:16", "16:9", "1:1", "3:4", "4:3"])
    ap.add_argument("--quality", default="fast", choices=["fast", "hd"])
    ap.add_argument("--duration", type=float, default=5.0)
    ap.add_argument("--steps", type=int, default=25)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--pruned", action="store_true", help="Use pruned 20B NF4 DiT (10.48 GB)")
    ap.add_argument("--gpu", default="L4", choices=["L4", "A100", "T4"])
    ap.add_argument("--output", type=Path, default=Path("/tmp/minimax_h3_nf4.mp4"))
    ap.add_argument("--drive-folder-id", default=None)
    ap.add_argument("--session", default=None)
    ap.add_argument("--keep-session", action="store_true")
    ap.add_argument("--max-runtime-sec", type=int, default=510)
    args = ap.parse_args()

    if args.stop_all:
        subprocess.run([COLAB_BIN, "stop", "--all"], check=False, timeout=30)
        print(json.dumps({"ok": True, "action": "stop_all", "colab_usage": get_colab_usage()}, ensure_ascii=False, indent=2))
        return

    created_new = args.session is None
    session = args.session or f"h3nf4-{uuid.uuid4().hex[:6]}"
    actual_gpu = args.gpu
    stopped = False
    t0 = time.time()

    try:
        if created_new:
            actual_gpu = provision_gpu(session, args.gpu)

        subprocess.run([COLAB_BIN, "upload", "-s", session, str(WORKER_SCRIPT), "/content/remote_h3_nf4_worker.py"], check=True)
        remote_cmd = [
            "python3", "/content/remote_h3_nf4_worker.py",
            "--workflow", args.workflow,
            "--aspect", args.aspect,
            "--quality", args.quality,
            "--duration", str(args.duration),
            "--steps", str(args.steps),
            "--seed", str(args.seed),
            "--output", "/content/h3_nf4_out.mp4",
            "--progress-file", "/content/h3_nf4_progress.json",
        ]
        if args.pruned:
            remote_cmd.append("--pruned")
        if args.setup_test:
            remote_cmd.append("--check-only")
        else:
            if not args.prompt:
                ap.error("--prompt is required unless --setup-test or --stop-all")
            remote_cmd.extend(["--prompt", args.prompt])
            if args.image:
                rpath = f"/content/h3_first{args.image.suffix or '.png'}"
                subprocess.run([COLAB_BIN, "upload", "-s", session, str(args.image), rpath], check=True)
                remote_cmd.extend(["--first-image", rpath])
            if args.last_image:
                rpath = f"/content/h3_last{args.last_image.suffix or '.png'}"
                subprocess.run([COLAB_BIN, "upload", "-s", session, str(args.last_image), rpath], check=True)
                remote_cmd.extend(["--last-image", rpath])
            for idx, rimg in enumerate(args.ref_image[:9], 1):
                rpath = f"/content/h3_ref_{idx}{rimg.suffix or '.png'}"
                subprocess.run([COLAB_BIN, "upload", "-s", session, str(rimg), rpath], check=True)
                remote_cmd.extend(["--ref-image", rpath])

        launch_code = f"""
import os, subprocess, sys
for p in ('/content/h3_nf4_progress.json', '/content/h3_nf4.log'):
    if os.path.exists(p): os.remove(p)
cmd = {remote_cmd!r}
cmd[0] = sys.executable
logf = open('/content/h3_nf4.log', 'w')
proc = subprocess.Popen(cmd, stdout=logf, stderr=subprocess.STDOUT, start_new_session=True)
print('LAUNCHED_PID=' + str(proc.pid))
"""
        rc, out = colab_exec_safe(session, launch_code, timeout=60)
        if rc != 0 or "LAUNCHED_PID=" not in out:
            raise RuntimeError(f"Failed launching MiniMax-H3-NF4 worker: {out}")

        final_state: dict[str, Any] = {}
        while time.time() - t0 < args.max_runtime_sec:
            time.sleep(20)
            poll_code = """
import json
from pathlib import Path
p = Path('/content/h3_nf4_progress.json')
st = json.loads(p.read_text()) if p.exists() else {'status': 'starting'}
print('H3_POLL=' + json.dumps(st, ensure_ascii=False))
"""
            _, pout = colab_exec_safe(session, poll_code, timeout=40)
            st = None
            for line in pout.splitlines():
                if line.strip().startswith("H3_POLL="):
                    st = json.loads(line.strip().split("=", 1)[1])
            if not st:
                continue
            print(f"[H3-NF4] {st.get('status')} | {st.get('msg','')}", file=sys.stderr, flush=True)
            if st.get("status") in ("completed", "error"):
                final_state = st
                break

        if not final_state:
            print(json.dumps({"ok": True, "in_progress": True, "session": session, "colab_usage": get_colab_usage()}, indent=2))
            return
        if final_state.get("status") != "completed":
            raise RuntimeError(f"MiniMax-H3-NF4 worker failed: {final_state.get('error')}")

        drive_id = None
        if not args.setup_test:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run([COLAB_BIN, "download", "-s", session, "/content/h3_nf4_out.mp4", str(args.output)], check=True)
            if args.drive_folder_id:
                uout = subprocess.check_output(
                    ["gdrive", "mutate", "upload", str(args.output), "--parent", args.drive_folder_id, "--json"],
                    text=True,
                )
                drive_id = json.loads(uout)["id"]

        if not args.keep_session:
            safe_stop(session)
            stopped = True

        print(
            json.dumps(
                {
                    "ok": True,
                    "model": "DiffSynth-Studio/MiniMax-H3-NF4" + (" (pruned 20B)" if args.pruned else " (full 31B NF4)"),
                    "gpu": actual_gpu,
                    "session": session,
                    "output": None if args.setup_test else str(args.output),
                    "drive_id": drive_id,
                    "worker_result": final_state,
                    "wall_elapsed_sec": round(time.time() - t0, 1),
                    "colab_usage_after": get_colab_usage(),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    finally:
        if not args.keep_session and not stopped and final_state:
            safe_stop(session)


if __name__ == "__main__":
    main()
