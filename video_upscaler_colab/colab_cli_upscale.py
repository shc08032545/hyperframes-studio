#!/usr/bin/env python3
"""
One-Command Automated Video Upscaler via Official Google Colab CLI (`google-colab-cli`).
Provisions a real Google Colab GPU (T4 / L4 / G4 / A100 / H100), uploads the 360p video,
runs FP16 Real-ESRGAN (`spandrel`) -> exact 1080p MP4 with original audio, downloads the
finished MP4 back to this VM, and ALWAYS stops the Colab VM in a `finally:` block so
ZERO compute units are ever wasted!

Usage:
  python3 colab_cli_upscale.py <input.mp4> [--gpu T4|L4|G4|A100|H100] [--model general|hq|anime|ffmpeg] [--target 1080]
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
WORKER_SCRIPT = BASE_DIR / "remote_upscale_worker.py"
OUT_DIR = BASE_DIR / "outputs"


def run_cmd(cmd: list[str], capture: bool = False) -> subprocess.CompletedProcess:
    print(f"[CMD] {' '.join(cmd)}", file=sys.stderr, flush=True)
    return subprocess.run(cmd, check=True, text=True, capture_output=capture)


def main() -> None:
    ap = argparse.ArgumentParser(description="Headless Google Colab CLI GPU Video Upscaler")
    ap.add_argument("input_video", type=Path)
    ap.add_argument("--gpu", default="T4", choices=["T4", "L4", "G4", "A100", "H100"])
    ap.add_argument("--model", default="general", choices=["general", "hq", "anime", "ffmpeg"])
    ap.add_argument("--target", type=int, default=1080)
    ap.add_argument("--output", type=Path, default=None)
    args = ap.parse_args()

    in_path = args.input_video.resolve()
    if not in_path.exists():
        raise SystemExit(f"Input video not found: {in_path}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = args.output or (OUT_DIR / f"{in_path.stem}_{args.target}p_{args.gpu.lower()}.mp4")
    session = f"upscale-{uuid.uuid4().hex[:6]}"
    remote_in = f"/content/{in_path.name}"
    remote_out = f"/content/{out_path.name}"
    remote_worker = "/content/remote_upscale_worker.py"

    try:
        # 1. Provision GPU runtime
        run_cmd(["colab", "new", "-s", session, "--gpu", args.gpu])

        # 2. Install lightweight modern PyTorch SR loader (`spandrel` + opencv)
        run_cmd(["colab", "install", "-s", session, "spandrel", "opencv-python-headless"])

        # 3. Upload worker script & input video
        run_cmd(["colab", "upload", "-s", session, str(WORKER_SCRIPT), remote_worker])
        run_cmd(["colab", "upload", "-s", session, str(in_path), remote_in])

        # 4. Run GPU upscaler on Colab
        py_launch = (
            "import subprocess, sys; "
            f"subprocess.run([sys.executable, {remote_worker!r}, "
            f"'--input', {remote_in!r}, '--output', {remote_out!r}, "
            f"'--model', {args.model!r}, '--target', {str(args.target)!r}], check=True)"
        )
        proc = subprocess.run(
            ["colab", "exec", "-s", session],
            input=py_launch,
            text=True,
            capture_output=True,
            check=True,
        )
        print(proc.stdout, file=sys.stderr, flush=True)

        # 5. Download finished 1080p MP4 back to VM
        run_cmd(["colab", "download", "-s", session, remote_out, str(out_path)])

        result = {"ok": True, "local_output_path": str(out_path)}
        for line in proc.stdout.splitlines():
            if line.startswith("UPSCALE_RESULT_JSON="):
                parsed = json.loads(line.split("=", 1)[1])
                result.update(parsed)
                result["local_output_path"] = str(out_path)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    finally:
        # ALWAYS release Colab GPU VM so zero compute units are wasted!
        subprocess.run(["colab", "stop", "-s", session], check=False)


if __name__ == "__main__":
    main()
