#!/usr/bin/env python3
"""
Headless Google Colab CLI Orchestrator for LTX-2.5 (22B Audio+Video — STRICT 1080p ONLY).

Usage:
  # Single I2V (1080x1920 Full HD + Synchronized Audio)
  ltx25-video --image scene03.png --prompt "35mm cinema..." --aspect 9:16 --duration 5 --out ./scene03_1080p.mp4

  # Single T2V (1080x1920 Full HD + Synchronized Audio)
  ltx25-video --prompt "35mm cinema..." --aspect 9:16 --duration 5 --out ./clip_1080p.mp4

  # Batch multi-scene (loads 43GB model ONCE in 1 Colab session!)
  ltx25-video --manifest jobs.json --out-dir ./outputs_1080p --drive-folder-id <folder_id>

  # Setup check / Stop all Colab sessions
  ltx25-video --setup-test --gpu L4
  ltx25-video --stop-all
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
WORKER_SCRIPT = BASE_DIR / "remote_ltx25_worker.py"
COLAB_BIN = shutil.which("colab") or "/opt/pyenv/shims/colab"
GDRIVE_BIN = shutil.which("gdrive") or "/opt/antigravity/bin/gdrive"

EXPECTED_1080P = {
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
    "1:1": (1080, 1080),
}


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


def provision_gpu(session: str, gpu: str, strict_native: bool = False) -> str:
    cascade = ["L4", "A100"] if strict_native else ["L4", "A100", "T4"]
    order = [gpu] + [g for g in cascade if g != gpu] if gpu in cascade else cascade
    last_err: Exception | None = None
    for cand in order:
        cmd = [COLAB_BIN, "new", "-s", session, "--gpu", cand]
        if cand == "T4":
            cmd.append("--high-mem")
        print(f"[PROVISION] {' '.join(cmd)}", file=sys.stderr, flush=True)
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


def verify_local_1080p(mp4_path: Path, aspect: str) -> dict[str, Any]:
    exp_w, exp_h = EXPECTED_1080P[aspect]
    raw = subprocess.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration,size:stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate",
            "-of", "json", str(mp4_path),
        ],
        text=True,
    )
    data = json.loads(raw)
    v_streams = [s for s in data.get("streams", []) if s.get("codec_type") == "video"]
    a_streams = [s for s in data.get("streams", []) if s.get("codec_type") == "audio"]
    if not v_streams:
        raise RuntimeError(f"Downloaded file has no video stream: {mp4_path}")
    w, h = int(v_streams[0]["width"]), int(v_streams[0]["height"])
    if (w, h) != (exp_w, exp_h):
        raise RuntimeError(f"LOCAL 1080p GATE FAILED for {mp4_path.name}: got {w}x{h}, expected {exp_w}x{exp_h}")
    return {
        "file": str(mp4_path),
        "width": w,
        "height": h,
        "fps": v_streams[0].get("r_frame_rate"),
        "duration_sec": round(float(data.get("format", {}).get("duration") or 0.0), 2),
        "size_mb": round(mp4_path.stat().st_size / 1e6, 2),
        "has_audio": bool(a_streams),
    }


def upload_to_drive(local_file: Path, folder_id: str) -> str | None:
    if not Path(GDRIVE_BIN).exists():
        return None
    proc = subprocess.run(
        [GDRIVE_BIN, "mutate", "upload", "--parent", folder_id, str(local_file)],
        text=True, capture_output=True, check=False, timeout=180,
    )
    return (proc.stdout or proc.stderr or "").strip() if proc.returncode == 0 else None


def main() -> None:
    ap = argparse.ArgumentParser(description="LTX-2.5 (22B Audio+Video) 1080p-ONLY Colab CLI")
    ap.add_argument("--prompt", default=None, help="Visual + audio prompt (single mode)")
    ap.add_argument("--audio-prompt", default=None, help="Optional audio description appended to prompt")
    ap.add_argument("--negative", default=None)
    ap.add_argument("--image", type=Path, default=None, help="Optional input image path (I2V). Omit for T2V.")
    ap.add_argument("--manifest", type=Path, default=None, help="JSON list of jobs for batch mode")
    ap.add_argument("--aspect", default="9:16", choices=["9:16", "16:9", "1:1"])
    ap.add_argument("--duration", type=float, default=5.0, help="Clip duration in seconds (default 5.0 -> 121f @ 24fps)")
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--gpu", default="L4", choices=["L4", "A100", "T4"])
    ap.add_argument("--strict-native-gpu", action="store_true", help="Only allow L4/A100 (no T4 fallback)")
    ap.add_argument("--render-mode", default="auto", choices=["auto", "native1080", "t4_esrgan1080"])
    ap.add_argument("--out", type=Path, default=None, help="Output MP4 path (single mode)")
    ap.add_argument("--out-dir", type=Path, default=Path("/tmp/ltx25_out_1080p"), help="Output directory (batch mode)")
    ap.add_argument("--drive-folder-id", default=None, help="Optional Google Drive folder ID to auto-upload 1080p MP4s")
    ap.add_argument("--session", default=None, help="Colab session name")
    ap.add_argument("--resume", action="store_true", help="Attach to an already running session without re-launching")
    ap.add_argument("--max-wait-sec", type=int, default=3600, help="Max poll wait seconds before handoff")
    ap.add_argument("--keep-session", action="store_true", help="Keep Colab session alive after completion")
    ap.add_argument("--setup-test", action="store_true", help="Verify Colab GPU/VRAM/RAM/Disk & stop GPU cleanly")
    ap.add_argument("--stop-all", action="store_true", help="Stop all Colab GPU sessions immediately")
    args = ap.parse_args()

    if args.stop_all:
        subprocess.run([COLAB_BIN, "stop", "--all"], check=False, timeout=30)
        print(json.dumps({"ok": True, "action": "stop_all", "colab_usage": get_colab_usage()}, ensure_ascii=False, indent=2))
        return

    if args.setup_test:
        sess = args.session or f"ltx25-chk-{uuid.uuid4().hex[:5]}"
        try:
            got = provision_gpu(sess, args.gpu, strict_native=args.strict_native_gpu)
            rc, out = colab_exec_safe(
                sess,
                "import shutil, torch, psutil, json\n"
                "p = torch.cuda.get_device_properties(0)\n"
                "d = shutil.disk_usage('/content')\n"
                "print('SETUP_CHK=' + json.dumps({\n"
                "  'gpu': p.name,\n"
                "  'vram_gb': round(p.total_memory / 1024**3, 2),\n"
                "  'ram_gb': round(psutil.virtual_memory().total / 1024**3, 1),\n"
                "  'disk_free_gb': round(d.free / 1024**3, 1),\n"
                "  'native_1080p_ready': (p.total_memory / 1024**3) >= 22.0\n"
                "}))\n",
                timeout=60,
            )
            info = {}
            for line in out.splitlines():
                if line.strip().startswith("SETUP_CHK="):
                    info = json.loads(line.strip().split("=", 1)[1])
            safe_stop(sess)
            print(json.dumps({"ok": rc == 0, "provisioned": got, "hardware": info, "colab_usage": get_colab_usage()}, ensure_ascii=False, indent=2))
        finally:
            safe_stop(sess)
        return

    if not args.prompt and not args.manifest and not args.resume:
        ap.error("Provide --prompt, --manifest, --setup-test, or --stop-all")

    # Build local -> remote job manifest
    local_jobs: list[dict[str, Any]] = []
    if args.manifest:
        raw_jobs = json.loads(args.manifest.read_text(encoding="utf-8"))
        args.out_dir.mkdir(parents=True, exist_ok=True)
        for i, j in enumerate(raw_jobs, 1):
            aspect = j.get("aspect", args.aspect)
            jid = str(j.get("id") or f"scene_{i:02d}")
            local_out = Path(j["out"]) if j.get("out") else (args.out_dir / f"{jid}_1080p.mp4")
            local_jobs.append({
                "id": jid,
                "local_image": str(Path(j["image"]).resolve()) if j.get("image") else None,
                "prompt": str(j["prompt"]),
                "negative": j.get("negative") or args.negative,
                "aspect": aspect,
                "duration": float(j.get("duration", args.duration)),
                "fps": int(j.get("fps", args.fps)),
                "seed": int(j.get("seed", args.seed + i)),
                "local_out": str(local_out),
                "remote_out": f"/content/ltx25_out/{i:03d}_{jid}_1080p.mp4",
            })
    elif args.prompt:
        full_prompt = args.prompt.strip()
        if args.audio_prompt:
            full_prompt = f"{full_prompt} Audio: {args.audio_prompt.strip()}"
        local_out = args.out or (args.out_dir / f"ltx25_{int(time.time())}_1080p.mp4")
        local_out.parent.mkdir(parents=True, exist_ok=True)
        local_jobs.append({
            "id": local_out.stem,
            "local_image": str(args.image.resolve()) if args.image else None,
            "prompt": full_prompt,
            "negative": args.negative,
            "aspect": args.aspect,
            "duration": args.duration,
            "fps": args.fps,
            "seed": args.seed,
            "local_out": str(local_out),
            "remote_out": f"/content/ltx25_out/{local_out.name}",
        })

    session = args.session or f"ltx25-{uuid.uuid4().hex[:6]}"
    actual_gpu = args.gpu
    handed_off = False
    t0 = time.time()

    try:
        st_out = subprocess.run([COLAB_BIN, "status"], text=True, capture_output=True).stdout
        if session not in st_out:
            if args.resume:
                raise RuntimeError(f"Cannot resume: Colab session '{session}' is not active.")
            actual_gpu = provision_gpu(session, args.gpu, strict_native=args.strict_native_gpu)
            print(f"[GPU] Provisioned {actual_gpu} (session={session})", file=sys.stderr, flush=True)

        if not args.resume:
            subprocess.run([COLAB_BIN, "upload", "-s", session, str(WORKER_SCRIPT), "/content/remote_ltx25_worker.py"], check=True, timeout=60)
            colab_exec_safe(session, "import os; os.makedirs('/content/ltx25_in', exist_ok=True); os.makedirs('/content/ltx25_out', exist_ok=True)", timeout=40)

            remote_manifest: list[dict[str, Any]] = []
            for idx, j in enumerate(local_jobs, 1):
                remote_img: str | None = None
                if j["local_image"]:
                    p = Path(j["local_image"])
                    if not p.exists():
                        raise FileNotFoundError(f"Input image not found: {p}")
                    remote_img = f"/content/ltx25_in/{idx:03d}_{p.name}"
                    subprocess.run([COLAB_BIN, "upload", "-s", session, str(p), remote_img], check=True, timeout=60)
                entry: dict[str, Any] = {
                    "id": j["id"],
                    "image": remote_img,
                    "prompt": j["prompt"],
                    "aspect": j["aspect"],
                    "duration": j["duration"],
                    "fps": j["fps"],
                    "seed": j["seed"],
                    "out": j["remote_out"],
                }
                if j.get("negative"):
                    entry["negative"] = j["negative"]
                remote_manifest.append(entry)

            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as mf:
                json.dump(remote_manifest, mf, ensure_ascii=False, indent=2)
                mf_path = Path(mf.name)
            try:
                subprocess.run([COLAB_BIN, "upload", "-s", session, str(mf_path), "/content/ltx25_manifest.json"], check=True, timeout=60)
            finally:
                mf_path.unlink(missing_ok=True)

            cmd = [
                "python3", "/content/remote_ltx25_worker.py",
                "--manifest", "/content/ltx25_manifest.json",
                "--render-mode", args.render_mode,
                "--progress-file", "/content/ltx25_progress.json",
            ]
            launch_code = (
                "import os, subprocess, sys\n"
                "for p in ('/content/ltx25_progress.json', '/content/ltx25.log'):\n"
                "    if os.path.exists(p): os.remove(p)\n"
                f"cmd = {cmd!r}\n"
                "cmd[0] = sys.executable\n"
                "logf = open('/content/ltx25.log', 'w')\n"
                "proc = subprocess.Popen(cmd, stdout=logf, stderr=subprocess.STDOUT, start_new_session=True)\n"
                "print('LAUNCHED_PID=' + str(proc.pid))\n"
            )
            rc, out = colab_exec_safe(session, launch_code, timeout=60)
            if rc != 0 or "LAUNCHED_PID=" not in out:
                raise RuntimeError(f"Failed to launch remote LTX-2.5 worker: {out}")
            print(f"[LAUNCHED] {out.strip()}", file=sys.stderr, flush=True)

        # Poll remote progress
        poll_start = time.time()
        last_st: dict[str, Any] = {}
        while time.time() - poll_start < args.max_wait_sec:
            time.sleep(20)
            _, pout = colab_exec_safe(
                session,
                "import json; from pathlib import Path; "
                "p=Path('/content/ltx25_progress.json'); lg=Path('/content/comfy_ltx25.log'); "
                "d=json.loads(p.read_text()) if p.exists() else {'status':'starting'}; "
                "t=lg.read_text(errors='ignore').splitlines()[-2:] if lg.exists() else []; "
                "print('LTX_POLL=' + json.dumps({'s':d,'t':t}, ensure_ascii=False))",
                timeout=45,
            )
            parsed = None
            for line in pout.splitlines():
                if line.strip().startswith("LTX_POLL="):
                    try:
                        parsed = json.loads(line.strip().split("=", 1)[1])
                    except Exception:
                        pass
            if not parsed:
                continue
            last_st = parsed["s"]
            print(f"[LTX2.5] {last_st.get('status')} | {last_st.get('msg','')} | tail={parsed.get('t')}", file=sys.stderr, flush=True)
            if last_st.get("status") in ("completed", "error"):
                break

        if last_st.get("status") == "error":
            raise RuntimeError(f"Remote LTX-2.5 worker error:\n{last_st.get('error')}")

        if last_st.get("status") != "completed":
            handed_off = True
            print(json.dumps({
                "ok": False,
                "handoff": True,
                "session": session,
                "gpu": actual_gpu,
                "status": last_st.get("status"),
                "msg": last_st.get("msg"),
                "resume_hint": f"ltx25-video --resume --session {session}",
            }, ensure_ascii=False, indent=2))
            return

        # Download & locally verify EVERY clip is strictly 1080p!
        verified_results: list[dict[str, Any]] = []
        completed_remote = last_st.get("completed_jobs") or []
        by_out = {j["remote_out"]: j for j in local_jobs}

        for rj in completed_remote:
            r_out = rj["out"]
            lj = by_out.get(r_out)
            if lj:
                dest = Path(lj["local_out"])
                aspect = lj["aspect"]
            else:
                args.out_dir.mkdir(parents=True, exist_ok=True)
                dest = args.out_dir / Path(r_out).name
                aspect = args.aspect
            dest.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run([COLAB_BIN, "download", "-s", session, r_out, str(dest)], check=True, timeout=180)
            v = verify_local_1080p(dest, aspect)
            v["pipeline"] = rj.get("pipeline")
            v["remote_qc"] = rj.get("qc")
            if args.drive_folder_id:
                v["drive_upload"] = upload_to_drive(dest, args.drive_folder_id)
            verified_results.append(v)

        if not args.keep_session:
            safe_stop(session)

        print(json.dumps({
            "ok": True,
            "session": session,
            "gpu": last_st.get("gpu") or actual_gpu,
            "pipeline": last_st.get("pipeline"),
            "elapsed_sec": round(time.time() - t0, 1),
            "outputs_1080p": verified_results,
            "colab_usage": get_colab_usage(),
        }, ensure_ascii=False, indent=2))
    finally:
        if not args.keep_session and not handed_off:
            safe_stop(session)


if __name__ == "__main__":
    main()
