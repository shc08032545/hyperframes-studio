#!/usr/bin/env python3
"""
Headless Google Colab CLI Orchestrator for Krea 2 (FP8) + Krea-2-Realism-LoRA.

Usage:
  krea2-image --prompt "Candid 35mm film still..." --aspect 9:16 --gpu L4
  krea2-image --prompt "..." --variant raw --realism-strength 0.85 --out ./out.png
  krea2-image --manifest jobs.json --out-dir ./outputs --drive-folder-id <id>
  krea2-image --stop-all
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
WORKER_SCRIPT = BASE_DIR / "remote_krea2_worker.py"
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
    cascade = ["L4", "A100", "T4"]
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
    ap = argparse.ArgumentParser(description="Krea 2 (FP8) + Realism LoRA on Google Colab CLI")
    ap.add_argument("--prompt", default=None)
    ap.add_argument("--negative", default="")
    ap.add_argument("--manifest", type=Path, default=None)
    ap.add_argument("--variant", default="turbo", choices=["turbo", "raw"])
    ap.add_argument("--aspect", default="9:16", choices=["9:16", "16:9", "1:1", "3:4", "4:3"])
    ap.add_argument("--realism-strength", type=float, default=0.85)
    ap.add_argument("--steps", type=int, default=0)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--gpu", default="L4", choices=["L4", "A100", "T4"])
    ap.add_argument("--out", type=Path, default=None, help="Output PNG path (single mode)")
    ap.add_argument("--out-dir", type=Path, default=Path("/tmp/krea2_out"), help="Output directory (batch mode)")
    ap.add_argument("--drive-folder-id", default=None)
    ap.add_argument("--session", default=None)
    ap.add_argument("--keep-session", action="store_true")
    ap.add_argument("--stop-all", action="store_true")
    args = ap.parse_args()

    if args.stop_all:
        subprocess.run([COLAB_BIN, "stop", "--all"], check=False, timeout=30)
        print(json.dumps({"ok": True, "action": "stop_all", "colab_usage": get_colab_usage()}, ensure_ascii=False, indent=2))
        return

    if not args.prompt and not args.manifest:
        ap.error("Provide --prompt or --manifest (or --stop-all)")

    out_dir = args.out.parent if args.out else args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    out_name = args.out.name if args.out else f"krea2_{int(time.time())}.png"

    created_new = args.session is None
    session = args.session or f"krea2-{uuid.uuid4().hex[:6]}"
    actual_gpu = args.gpu
    stopped = False
    t0 = time.time()

    try:
        if created_new:
            actual_gpu = provision_gpu(session, args.gpu)

        subprocess.run([COLAB_BIN, "upload", "-s", session, str(WORKER_SCRIPT), "/content/remote_krea2_worker.py"], check=True)
        extra_args: list[str] = []
        if args.manifest:
            subprocess.run([COLAB_BIN, "upload", "-s", session, str(args.manifest), "/content/krea2_manifest.json"], check=True)
            extra_args = ["--manifest", "/content/krea2_manifest.json"]
        else:
            extra_args = ["--prompt", args.prompt, "--negative", args.negative, "--out-name", out_name]

        cmd_list = [
            "python3",
            "/content/remote_krea2_worker.py",
            *extra_args,
            "--out-dir", "/content/krea2_out",
            "--variant", args.variant,
            "--aspect", args.aspect,
            "--realism-strength", str(args.realism_strength),
            "--steps", str(args.steps),
            "--seed", str(args.seed),
            "--progress-file", "/content/krea2_progress.json",
        ]
        launch_code = f"""
import os, subprocess, sys
for p in ('/content/krea2_progress.json', '/content/krea2.log'):
    if os.path.exists(p): os.remove(p)
cmd = {cmd_list!r}
cmd[0] = sys.executable
logf = open('/content/krea2.log', 'w')
proc = subprocess.Popen(cmd, stdout=logf, stderr=subprocess.STDOUT, start_new_session=True)
print('LAUNCHED_PID=' + str(proc.pid))
"""
        rc, out = colab_exec_safe(session, launch_code, timeout=60)
        if rc != 0 or "LAUNCHED_PID=" not in out:
            raise RuntimeError(f"Failed launching Krea 2 worker: {out}")

        final_state: dict[str, Any] = {}
        while True:
            time.sleep(15)
            poll_code = """
import json
from pathlib import Path
p = Path('/content/krea2_progress.json')
st = json.loads(p.read_text()) if p.exists() else {'status': 'starting'}
print('KREA2_POLL=' + json.dumps(st, ensure_ascii=False))
"""
            _, pout = colab_exec_safe(session, poll_code, timeout=40)
            st = None
            for line in pout.splitlines():
                if line.strip().startswith("KREA2_POLL="):
                    st = json.loads(line.strip().split("=", 1)[1])
            if not st:
                continue
            print(f"[KREA2] {st.get('status')} {st.get('done',0)}/{st.get('total',0)} | {st.get('current','')}", file=sys.stderr, flush=True)
            if st.get("status") in ("completed", "error"):
                final_state = st
                break

        if final_state.get("status") != "completed":
            raise RuntimeError(f"Krea 2 worker failed: {final_state.get('error')}")

        downloaded: list[str] = []
        uploaded_drive: list[dict[str, str]] = []
        for item in final_state.get("completed_files", []):
            fn = item["filename"]
            local_p = out_dir / fn
            subprocess.run([COLAB_BIN, "download", "-s", session, f"/content/krea2_out/{fn}", str(local_p)], check=True)
            downloaded.append(str(local_p))
            if args.drive_folder_id:
                uout = subprocess.check_output(
                    ["gdrive", "mutate", "upload", str(local_p), "--parent", args.drive_folder_id, "--json"],
                    text=True,
                )
                uploaded_drive.append({"filename": fn, "drive_id": json.loads(uout)["id"]})

        if not args.keep_session:
            safe_stop(session)
            stopped = True

        print(
            json.dumps(
                {
                    "ok": True,
                    "model": f"Krea 2 ({args.variant} FP8) + Realism LoRA ({args.realism_strength})",
                    "gpu": actual_gpu,
                    "session": session,
                    "kept_alive": bool(args.keep_session),
                    "outputs": downloaded,
                    "drive": uploaded_drive,
                    "failed": final_state.get("failed", []),
                    "wall_elapsed_sec": round(time.time() - t0, 1),
                    "colab_usage_after": get_colab_usage(),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    finally:
        if not args.keep_session and not stopped:
            safe_stop(session)


if __name__ == "__main__":
    main()
