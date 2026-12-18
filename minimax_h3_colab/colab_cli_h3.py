#!/usr/bin/env python3
"""
Headless Google Colab CLI Controller for MiniMax-H3 (Hailuo 3.0).

Features:
  1. --setup-test   : Provisions Colab GPU (default G4 96GB / fallback A100->H100->L4),
                      installs MiniMax-H3 Diffusers/Transformers/TorchAO/PyAV stack,
                      verifies GPU VRAM, Host RAM, Disk, and MiniMaxH3ModularPipeline config,
                      then cleanly stops the runtime (unless --keep-session is passed).
  2. Generation     : Runs t2va / fl2va / ref2va on Colab GPU, pulls finished MP4 (24fps + 32kHz audio),
                      runs local ffprobe/ffmpeg verification, and optionally uploads to Google Drive.
  3. Warm Sessions  : Use --keep-session to keep the Colab GPU & downloaded 124GB weights alive,
                      then pass --session <name> on subsequent clips for instant generation without
                      re-installing or re-downloading weights! Always stop with --stop-session <name>.

Usage examples:
  minimax-h3 --setup-test --gpu G4
  minimax-h3 --workflow t2va --prompt "Cinematic rain in Bangkok night market, neon reflections, ambient rain audio" --aspect 9:16 --duration 5 --gpu G4 --upload-drive
  minimax-h3 --workflow fl2va --image frame1.jpg --prompt "Slow camera push-in..." --gpu G4
  minimax-h3 --workflow ref2va --ref-image char.jpg --ref-image loc.jpg --prompt "<Picture 1> walks inside <Picture 2>..." --duration 8 --gpu G4
  minimax-h3 --status
  minimax-h3 --stop-all
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
WORKER_SCRIPT = BASE_DIR / "remote_h3_worker.py"
OUT_DIR = BASE_DIR / "outputs"
BRIDGE_DIR = Path("/home/antigravity/shc08032545/antigravity-telegram-bridge")
COLAB_BIN = shutil.which("colab") or "/opt/pyenv/shims/colab"

# Exact verified dependencies for MiniMaxAI/MiniMax-H3 (Diffusers ModularPipeline + Qwen3-VL + TorchAO INT8 + PyAV)
MINIMAX_H3_PIP_PACKAGES = [
    "diffusers>=0.40.0",
    "transformers>=4.57.0",
    "accelerate>=0.34.0",
    "safetensors>=0.4.3",
    "huggingface_hub>=0.25.0",
    "hf_transfer",
    "einops>=0.8.0",
    "soundfile>=0.12.0",
    "imageio>=2.34.0",
    "imageio-ffmpeg>=0.5.0",
    "av>=11.0.0",
    "torchao",
]

# Fallback commit from official MiniMax-AI/MiniMax-H3 requirements.txt if PyPI diffusers lacks MiniMaxH3
DIFFUSERS_GIT_FALLBACK = (
    "diffusers @ git+https://github.com/huggingface/diffusers.git@f53d552036a0d1bd5570782a39cd40cfabf112bc"
)


def extract_drive_id(raw: str) -> str:
    s = raw.strip()
    for pat in (r"/folders/([a-zA-Z0-9_-]{15,})", r"/file/d/([a-zA-Z0-9_-]{15,})", r"[?&]id=([a-zA-Z0-9_-]{15,})"):
        m = re.search(pat, s)
        if m:
            return m.group(1)
    return s


def update_telegram_status(bot_id: str | None, chat_id: str | None, msg_id: str | None, text: str) -> None:
    if not (bot_id and chat_id and msg_id):
        return
    try:
        subprocess.run(
            [
                "node",
                "dist/relay/send-reply.js",
                "--bot",
                str(bot_id),
                "--chat",
                str(chat_id),
                "--edit",
                str(msg_id),
                "--file",
                "/dev/stdin",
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


def run_cmd(cmd: list[str], capture: bool = False, check: bool = True) -> subprocess.CompletedProcess:
    print(f"[CMD] {' '.join(cmd)}", file=sys.stderr, flush=True)
    return subprocess.run(cmd, check=check, text=True, capture_output=capture)


def get_colab_usage() -> dict[str, Any]:
    proc = subprocess.run([COLAB_BIN, "usage"], text=True, capture_output=True, timeout=20)
    raw = (proc.stdout or "") + (proc.stderr or "")
    balance = None
    active = None
    m_bal = re.search(r"Current balance:\s*([0-9.]+\s*compute units)", raw)
    if m_bal:
        balance = m_bal.group(1)
    m_act = re.search(r"Active assignments:\s*(\d+)", raw)
    if m_act:
        active = int(m_act.group(1))
    return {"raw": raw.strip(), "balance": balance, "active_assignments": active}


def gdrive_ensure_root_folder(name: str = "MiniMax_H3_Outputs") -> str:
    out = subprocess.check_output(["gdrive", "readonly", "ls", "--json"], text=True)
    items = json.loads(out) if out.strip() else []
    found = next(
        (f for f in items if f.get("name") == name and f.get("mimeType") == "application/vnd.google-apps.folder"),
        None,
    )
    if found:
        return found["id"]
    mk = subprocess.check_output(["gdrive", "mutate", "mkdir", name], text=True)
    m = re.search(r"ID:\s*([a-zA-Z0-9_-]+)", mk)
    if m:
        return m.group(1)
    out2 = subprocess.check_output(["gdrive", "readonly", "ls", "--json"], text=True)
    items2 = json.loads(out2) if out2.strip() else []
    found2 = next(
        (f for f in items2 if f.get("name") == name and f.get("mimeType") == "application/vnd.google-apps.folder"),
        None,
    )
    if not found2:
        raise RuntimeError(f"Failed to create Drive folder '{name}'")
    return found2["id"]


def gdrive_upload(local_path: Path, parent_id: str) -> dict[str, Any]:
    out = subprocess.check_output(
        ["gdrive", "mutate", "upload", str(local_path), "--parent", parent_id, "--json"],
        text=True,
    )
    return json.loads(out)


def verify_mp4_local(mp4_path: Path) -> dict[str, Any]:
    probe = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels",
                "-show_entries",
                "format=duration,size",
                "-of",
                "json",
                str(mp4_path),
            ],
            text=True,
        )
    )
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(mp4_path), "-f", "null", "-"], check=True)
    v_stream = next((s for s in probe.get("streams", []) if s.get("codec_type") == "video"), {})
    a_stream = next((s for s in probe.get("streams", []) if s.get("codec_type") == "audio"), {})
    return {
        "verified_resolution": f"{v_stream.get('width')}x{v_stream.get('height')}",
        "verified_fps": v_stream.get("r_frame_rate"),
        "verified_audio": (
            f"{a_stream.get('codec_name')} {a_stream.get('sample_rate')}Hz {a_stream.get('channels')}ch"
            if a_stream
            else "none"
        ),
        "verified_duration_sec": round(float(probe["format"]["duration"]), 2),
        "verified_size_mb": round(mp4_path.stat().st_size / (1024 * 1024), 2),
        "verified_decode_errors": 0,
    }


def provision_colab_gpu(session: str, gpu: str, high_mem: bool = True, allow_fallback: bool = True) -> str:
    """Provisions a Colab GPU session with high-RAM fallback and automatic GPU cascade on 503/rejection."""
    if allow_fallback:
        cascade = ["A100", "G4", "L4", "H100", "T4"]
        gpu_order = [gpu] + [g for g in cascade if g != gpu]
    else:
        gpu_order = [gpu]

    # Build (gpu, use_high_mem) attempts: for A100/T4, try high-mem if requested then standard shape before dropping tier
    attempts: list[tuple[str, bool]] = []
    for g in gpu_order:
        if high_mem and g in ("A100", "T4"):
            attempts.append((g, True))
            attempts.append((g, False))
        else:
            attempts.append((g, False))

    last_err: Exception | None = None
    rejected_gpus: set[str] = set()
    for cand, use_hm in attempts:
        if cand in rejected_gpus:
            continue
        cmd = [COLAB_BIN, "new", "-s", session, "--gpu", cand]
        if use_hm:
            cmd.append("--high-mem")
        print(f"[CMD] {' '.join(cmd)}", file=sys.stderr, flush=True)
        try:
            proc = subprocess.run(cmd, text=True, capture_output=True, timeout=45)
        except subprocess.TimeoutExpired as exc:
            shape = f"{cand} --high-mem" if use_hm else cand
            print(f"[COLAB FALLBACK] {shape} timed out after 45s, cleaning up & trying next option...", file=sys.stderr, flush=True)
            subprocess.run([COLAB_BIN, "stop", "-s", session], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            last_err = exc
            continue
        if proc.returncode == 0:
            if proc.stdout:
                print(proc.stdout, end="", file=sys.stderr, flush=True)
            return cand
        combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
        print(combined, file=sys.stderr, flush=True)
        low = combined.lower()
        if any(k in low for k in ("too many", "assignment", "limit", "already")):
            print("[COLAB RECOVERY] Stopping stale Colab sessions and retrying once...", file=sys.stderr, flush=True)
            subprocess.run([COLAB_BIN, "stop", "--all"], check=False)
            time.sleep(3)
            try:
                retry = subprocess.run(cmd, text=True, capture_output=True, timeout=45)
            except subprocess.TimeoutExpired as exc:
                subprocess.run([COLAB_BIN, "stop", "-s", session], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                last_err = exc
                continue
            if retry.returncode == 0:
                if retry.stdout:
                    print(retry.stdout, end="", file=sys.stderr, flush=True)
                return cand
            combined = (retry.stdout or "") + "\n" + (retry.stderr or "")
            low = combined.lower()
            print(combined, file=sys.stderr, flush=True)
        if any(k in low for k in ("rejected accelerator", "entitlement", "quota")):
            print(f"[COLAB FALLBACK] {cand} not entitled on this account, skipping...", file=sys.stderr, flush=True)
            rejected_gpus.add(cand)
            last_err = subprocess.CalledProcessError(proc.returncode, cmd, proc.stdout, proc.stderr)
            continue
        if any(k in low for k in ("503", "unavailable", "capacity", "cannot currently connect")):
            shape = f"{cand} --high-mem" if use_hm else cand
            print(f"[COLAB FALLBACK] {shape} unavailable (capacity/503), trying next option...", file=sys.stderr, flush=True)
            last_err = subprocess.CalledProcessError(proc.returncode, cmd, proc.stdout, proc.stderr)
            continue
        raise subprocess.CalledProcessError(proc.returncode, cmd, proc.stdout, proc.stderr)

    if last_err:
        raise last_err
    raise RuntimeError("Failed to provision any Colab GPU")


def install_minimax_h3_env(session: str, timeout: int = 420) -> dict[str, Any]:
    """Installs MiniMax-H3 dependencies cleanly inside the Colab session (PyPI first, git fallback)."""
    installer_code = f"""
import importlib, subprocess, sys, time

t0 = time.time()
pkgs = {MINIMAX_H3_PIP_PACKAGES!r}
print("[INSTALL] Installing MiniMax-H3 stack:", pkgs, flush=True)
subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "--upgrade", *pkgs])

# Verify MiniMaxH3ModularPipeline exists in installed diffusers; if PyPI lags behind, install official commit
has_h3 = False
try:
    import diffusers
    has_h3 = hasattr(diffusers, "MiniMaxH3ModularPipeline") and hasattr(diffusers, "MiniMaxH3Transformer3DModel")
    print(f"[INSTALL] diffusers={{diffusers.__version__}} has_minimax_h3={{has_h3}}", flush=True)
except Exception as e:
    print(f"[INSTALL] diffusers check error: {{e}}", flush=True)

used_git_fallback = False
if not has_h3:
    print("[INSTALL] PyPI diffusers lacks MiniMax-H3; installing official diffusers commit...", flush=True)
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "--upgrade", {DIFFUSERS_GIT_FALLBACK!r}])
    used_git_fallback = True

import json
print("H3_INSTALL_JSON=" + json.dumps({{"ok": True, "used_git_fallback": used_git_fallback, "elapsed_sec": round(time.time() - t0, 2)}}), flush=True)
"""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as tf:
        tf.write(installer_code)
        tmp_path = Path(tf.name)

    try:
        proc = subprocess.Popen(
            [COLAB_BIN, "exec", "-s", session, "--timeout", str(timeout), "-f", str(tmp_path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        assert proc.stdout is not None
        meta: dict[str, Any] = {"ok": False}
        for line in proc.stdout:
            print(line, end="", file=sys.stderr, flush=True)
            if line.strip().startswith("H3_INSTALL_JSON="):
                meta = json.loads(line.strip().split("=", 1)[1])
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"MiniMax-H3 dependency installation failed on Colab (exit {rc})")
        return meta
    finally:
        tmp_path.unlink(missing_ok=True)


def run_remote_worker(session: str, worker_args: list[str], timeout: int = 1800) -> tuple[int, list[str]]:
    launcher = (
        "import subprocess, sys\n"
        f"cmd = [sys.executable, '/content/remote_h3_worker.py', *{worker_args!r}]\n"
        "proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)\n"
        "assert proc.stdout is not None\n"
        "for _line in proc.stdout:\n"
        "    print(_line, end='', flush=True)\n"
        "_rc = proc.wait()\n"
        "if _rc != 0:\n"
        "    raise SystemExit(_rc)\n"
    )
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as tf:
        tf.write(launcher)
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
            for line in proc.stdout:
                lines.append(line)
                print(line, end="", file=sys.stderr, flush=True)
            rc = proc.wait()
            if rc == 0:
                return rc, lines
            joined = "".join(lines)
            if attempt == 1 and "Connection was lost" in joined:
                print("[COLAB RETRY] Transient websocket disconnect; retrying colab exec in 3s...", file=sys.stderr, flush=True)
                time.sleep(3)
                continue
            return rc, lines
        return 1, []
    finally:
        tmp_path.unlink(missing_ok=True)


def safe_stop_session(session: str) -> None:
    try:
        subprocess.run([COLAB_BIN, "stop", "-s", session], check=False, timeout=30)
    except subprocess.TimeoutExpired:
        print(f"[COLAB WARN] stop -s {session} timed out after 30s", file=sys.stderr, flush=True)


def extract_prefixed_json(lines: list[str], prefix: str) -> dict[str, Any] | None:
    for line in reversed(lines):
        s = line.strip()
        if s.startswith(prefix):
            return json.loads(s.split("=", 1)[1])
    return None


def main() -> None:
    ap = argparse.ArgumentParser(description="Headless Google Colab CLI for MiniMax-H3 (Hailuo 3.0)")
    ap.add_argument("--setup-test", action="store_true", help="Provision GPU, install MiniMax-H3, verify hardware/imports, and stop")
    ap.add_argument("--status", action="store_true", help="Show Colab compute unit balance and active sessions")
    ap.add_argument("--stop-session", default=None, help="Stop a specific Colab session")
    ap.add_argument("--stop-all", action="store_true", help="Stop all active Colab sessions")

    # Runtime options
    ap.add_argument("--gpu", default="A100", choices=["A100", "H100", "G4", "L4", "T4"], help="Colab GPU tier (default: A100)")
    ap.add_argument("--no-high-mem", action="store_true", help="Do not pass --high-mem when provisioning Colab")
    ap.add_argument("--no-fallback", action="store_true", help="Fail instead of falling back to another GPU on HTTP 503")
    ap.add_argument("--session", default=None, help="Reuse an already-running warm Colab session")
    ap.add_argument("--skip-install", action="store_true", help="Skip pip install when reusing a warm --session")
    ap.add_argument("--keep-session", action="store_true", help="Keep Colab session alive after completion for fast reuse")

    # Generation options
    ap.add_argument("--workflow", default="auto", choices=["auto", "t2va", "fl2va", "ref2va"])
    ap.add_argument("--prompt", default=None, help="Generation prompt (video + sound/dialogue/music description)")
    ap.add_argument("--duration", type=float, default=5.0, help="Duration in seconds (5-15s, 24fps)")
    ap.add_argument("--aspect", default="9:16", choices=["9:16", "16:9", "1:1", "3:4", "4:3"])
    ap.add_argument("--quality", default="fast", choices=["fast", "hd"], help="fast=544p short-edge (~2.3x faster), hd=768p short-edge")
    ap.add_argument("--width", type=int, default=None)
    ap.add_argument("--height", type=int, default=None)
    ap.add_argument("--steps", type=int, default=30, help="Inference steps (default 30; official max 50)")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--quant", default="auto", choices=["auto", "bf16", "int8", "int8_seq"])
    ap.add_argument("--image", type=Path, default=None, help="First keyframe image for fl2va")
    ap.add_argument("--last-image", type=Path, default=None, help="Last keyframe image for fl2va")
    ap.add_argument("--ref-image", type=Path, action="append", default=[], help="Reference image for ref2va (up to 9)")
    ap.add_argument("--ref-video", type=Path, action="append", default=[], help="Reference video for ref2va (up to 3)")
    ap.add_argument("--ref-audio", type=Path, action="append", default=[], help="Reference audio for ref2va (up to 3)")
    ap.add_argument("--hf-cache", default="/content/hf_cache", help="Remote HF cache directory inside Colab")
    ap.add_argument("--output", type=Path, default=None, help="Local output MP4 path")

    # Drive & Telegram hooks
    ap.add_argument("--upload-drive", action="store_true", help="Upload output MP4 to Google Drive")
    ap.add_argument("--drive-folder", default=None, help="Google Drive folder URL or ID (defaults to MiniMax_H3_Outputs)")
    ap.add_argument("--bot", default=None)
    ap.add_argument("--status-chat", default=None)
    ap.add_argument("--status-msg", default=None)
    args = ap.parse_args()

    if args.status:
        usage = get_colab_usage()
        ls_proc = subprocess.run([COLAB_BIN, "sessions"], text=True, capture_output=True)
        print(json.dumps({"usage": usage, "sessions": (ls_proc.stdout or "").strip()}, ensure_ascii=False, indent=2))
        return

    if args.stop_all:
        run_cmd([COLAB_BIN, "stop", "--all"], check=False)
        print(json.dumps({"stopped": "all", "usage": get_colab_usage()}, ensure_ascii=False, indent=2))
        return

    if args.stop_session:
        run_cmd([COLAB_BIN, "stop", "-s", args.stop_session], check=False)
        print(json.dumps({"stopped": args.stop_session, "usage": get_colab_usage()}, ensure_ascii=False, indent=2))
        return

    if not args.setup_test and not args.prompt:
        ap.error("Specify --setup-test, --status, --stop-all, or --prompt '...' to generate a video")

    t_all = time.time()
    created_new_session = args.session is None
    session = args.session or f"h3-{uuid.uuid4().hex[:6]}"
    actual_gpu = args.gpu

    session_stopped = False
    try:
        if created_new_session:
            update_telegram_status(
                args.bot,
                args.status_chat,
                args.status_msg,
                f"🚀 กำลังเปิด Colab GPU ({args.gpu}) สำหรับ **MiniMax-H3**...",
            )
            actual_gpu = provision_colab_gpu(
                session=session,
                gpu=args.gpu,
                high_mem=not args.no_high_mem,
                allow_fallback=not args.no_fallback,
            )

        install_meta: dict[str, Any] = {"skipped": True}
        if created_new_session or not args.skip_install:
            update_telegram_status(
                args.bot,
                args.status_chat,
                args.status_msg,
                f"📦 กำลังติดตั้งแพ็กเกจ **MiniMax-H3** (`diffusers`, `transformers`, `torchao`, `av`) บน Colab **{actual_gpu}**...",
            )
            install_meta = install_minimax_h3_env(session)

        run_cmd([COLAB_BIN, "upload", "-s", session, str(WORKER_SCRIPT), "/content/remote_h3_worker.py"])

        if args.setup_test:
            wf = "t2va" if args.workflow == "auto" else args.workflow
            rc, lines = run_remote_worker(session, ["--check-only", "--workflow", wf], timeout=300)
            probe = extract_prefixed_json(lines, "H3_PROBE_JSON=") or {"ok": False, "rc": rc}
            if rc != 0:
                raise SystemExit(f"MiniMax-H3 setup probe failed (exit {rc})")
            final_out = {
                "ok": bool(probe.get("ok")),
                "mode": "setup_test",
                "session": session,
                "kept_alive": bool(args.keep_session),
                "requested_gpu": args.gpu,
                "provisioned_gpu": actual_gpu,
                "install": install_meta,
                "probe": probe,
                "wall_elapsed_sec": round(time.time() - t_all, 2),
            }
            if not args.keep_session and created_new_session:
                safe_stop_session(session)
                session_stopped = True
                time.sleep(1)
                final_out["colab_usage_after"] = get_colab_usage()
            print(json.dumps(final_out, ensure_ascii=False, indent=2))
            return

        # Generation flow: upload any local media inputs first
        remote_args: list[str] = [
            "--workflow",
            args.workflow,
            "--prompt",
            args.prompt,
            "--duration",
            str(args.duration),
            "--aspect",
            args.aspect,
            "--quality",
            args.quality,
            "--steps",
            str(args.steps),
            "--seed",
            str(args.seed),
            "--quant",
            args.quant,
            "--hf-cache",
            args.hf_cache,
        ]
        if args.width:
            remote_args.extend(["--width", str(args.width)])
        if args.height:
            remote_args.extend(["--height", str(args.height)])

        def _upload_input(local_p: Path, tag: str) -> str:
            resolved = local_p.resolve()
            if not resolved.exists():
                raise SystemExit(f"Input file not found: {resolved}")
            remote_p = f"/content/h3_in_{tag}_{resolved.name}"
            run_cmd([COLAB_BIN, "upload", "-s", session, str(resolved), remote_p])
            return remote_p

        if args.image:
            remote_args.extend(["--image", _upload_input(args.image, "img")])
        if args.last_image:
            remote_args.extend(["--last-image", _upload_input(args.last_image, "last")])
        for idx, p in enumerate(args.ref_image, 1):
            remote_args.extend(["--ref-image", _upload_input(p, f"refimg{idx}")])
        for idx, p in enumerate(args.ref_video, 1):
            remote_args.extend(["--ref-video", _upload_input(p, f"refvid{idx}")])
        for idx, p in enumerate(args.ref_audio, 1):
            remote_args.extend(["--ref-audio", _upload_input(p, f"refaud{idx}")])

        OUT_DIR.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        out_path = args.output or (OUT_DIR / f"minimax_h3_{args.workflow}_{stamp}.mp4")
        remote_out = f"/content/{out_path.name}"
        remote_args.extend(["--output", remote_out])

        update_telegram_status(
            args.bot,
            args.status_chat,
            args.status_msg,
            f"🎬 กำลังเรนเดอร์ **MiniMax-H3** ({args.workflow}, {args.aspect}, {args.duration}s) บน Colab **{actual_gpu}**...",
        )
        rc, lines = run_remote_worker(session, remote_args, timeout=3600)
        if rc != 0:
            raise SystemExit(f"MiniMax-H3 remote generation failed (exit {rc})")
        gen_meta = extract_prefixed_json(lines, "H3_RESULT_JSON=") or {}

        run_cmd([COLAB_BIN, "download", "-s", session, remote_out, str(out_path)])
        qa = verify_mp4_local(out_path)

        result: dict[str, Any] = {
            "ok": True,
            "mode": "generate",
            "session": session,
            "kept_alive": bool(args.keep_session),
            "provisioned_gpu": actual_gpu,
            "local_output_path": str(out_path),
            **qa,
            "remote": gen_meta,
            "wall_elapsed_sec": round(time.time() - t_all, 2),
        }

        if args.upload_drive or args.drive_folder:
            folder_id = extract_drive_id(args.drive_folder) if args.drive_folder else gdrive_ensure_root_folder()
            up = gdrive_upload(out_path, folder_id)
            result["drive_id"] = up["id"]
            result["drive_url"] = f"https://drive.google.com/file/d/{up['id']}/view"
            result["drive_folder_url"] = f"https://drive.google.com/drive/folders/{folder_id}"

        if not args.keep_session and created_new_session:
            safe_stop_session(session)
            session_stopped = True
            time.sleep(1)
            result["colab_usage_after"] = get_colab_usage()

        print(json.dumps(result, ensure_ascii=False, indent=2))
    finally:
        if created_new_session and not args.keep_session and not session_stopped:
            safe_stop_session(session)


if __name__ == "__main__":
    main()
