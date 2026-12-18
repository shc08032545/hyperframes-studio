#!/usr/bin/env python3
"""
Headless Google Colab CLI Controller for Qwen-Image-2.1 & Qwen-Image-2.1-Turbo.

Features:
  - Default GPU: L4 (22 GB VRAM, 53 GB RAM, 235 GB Disk, 2.73 CU/hr) — allocates immediately!
  - Supports both `turbo` (Qwen/Qwen-Image-2.1-Turbo, 8-step fast) and `base` (Qwen/Qwen-Image-2.1, 40-step max quality)
  - Supports Text-to-Image (1K / 2K), Image Editing / Multi-Reference (up to 10 `--image` files), and Native Transparent PNG (`--rgba`)
  - Supports `--keep-session` / `--session <name>` to keep weights warm across multiple images
  - Auto-uploads PNG to Google Drive (`Qwen_Image_21_Outputs`) when `--upload-drive` is passed
  - Guaranteed Colab GPU cleanup in `finally` (`Active assignments: 0`)
"""
from __future__ import annotations

import argparse
import json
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
WORKER_SCRIPT = BASE_DIR / "remote_qwen_worker.py"
OUT_DIR = BASE_DIR / "outputs"
BRIDGE_DIR = Path("/home/antigravity/shc08032545/antigravity-telegram-bridge")
COLAB_BIN = shutil.which("colab") or "/opt/pyenv/shims/colab"

QWEN_PIP_PACKAGES = [
    "diffusers>=0.41.0",
    "transformers>=5.17.0",
    "accelerate>=0.34.0",
    "safetensors>=0.4.3",
    "huggingface_hub>=0.25.0",
    "pillow>=10.0.0",
]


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


def run_cmd(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess:
    print(f"[CMD] {' '.join(cmd)}", file=sys.stderr, flush=True)
    return subprocess.run(cmd, check=check, text=True)


def get_colab_usage() -> dict[str, Any]:
    proc = subprocess.run([COLAB_BIN, "usage"], text=True, capture_output=True, timeout=20)
    raw = (proc.stdout or "") + (proc.stderr or "")
    m_bal = re.search(r"Current balance:\s*([0-9.]+\s*compute units)", raw)
    m_act = re.search(r"Active assignments:\s*(\d+)", raw)
    return {
        "raw": raw.strip(),
        "balance": m_bal.group(1) if m_bal else None,
        "active_assignments": int(m_act.group(1)) if m_act else None,
    }


def safe_stop_session(session: str) -> None:
    try:
        subprocess.run([COLAB_BIN, "stop", "-s", session], check=False, timeout=30)
    except subprocess.TimeoutExpired:
        print(f"[COLAB WARN] stop -s {session} timed out after 30s", file=sys.stderr, flush=True)


def gdrive_ensure_root_folder(name: str = "Qwen_Image_21_Outputs") -> str:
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


def provision_colab_gpu(session: str, gpu: str, allow_fallback: bool = True) -> str:
    cascade = ["L4", "A100", "T4"]
    order = [gpu] + [g for g in cascade if g != gpu] if allow_fallback else [gpu]
    last_err: Exception | None = None
    for cand in order:
        cmd = [COLAB_BIN, "new", "-s", session, "--gpu", cand]
        # T4 standard only has 12.7 GB Host RAM (too small for 33 GB Qwen-Image-2.1); T4 --high-mem gives 51 GB RAM!
        if cand == "T4":
            cmd.append("--high-mem")
        print(f"[CMD] {' '.join(cmd)}", file=sys.stderr, flush=True)
        try:
            proc = subprocess.run(cmd, text=True, capture_output=True, timeout=65)
        except subprocess.TimeoutExpired as exc:
            print(f"[COLAB FALLBACK] {cand} timed out after 65s, trying next GPU...", file=sys.stderr, flush=True)
            safe_stop_session(session)
            last_err = exc
            continue
        if proc.returncode == 0:
            if proc.stdout:
                print(proc.stdout, end="", file=sys.stderr, flush=True)
            return f"{cand}-highmem" if cand == "T4" else cand
        combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
        print(combined, file=sys.stderr, flush=True)
        low = combined.lower()
        if any(k in low for k in ("too many", "assignment", "limit", "already")):
            subprocess.run([COLAB_BIN, "stop", "--all"], check=False, timeout=30)
            time.sleep(3)
            retry = subprocess.run(cmd, text=True, capture_output=True, timeout=65)
            if retry.returncode == 0:
                return f"{cand}-highmem" if cand == "T4" else cand
        if any(k in low for k in ("503", "unavailable", "capacity", "rejected accelerator", "entitlement", "quota")):
            last_err = subprocess.CalledProcessError(proc.returncode, cmd, proc.stdout, proc.stderr)
            continue
        raise subprocess.CalledProcessError(proc.returncode, cmd, proc.stdout, proc.stderr)
    if last_err:
        raise last_err
    raise RuntimeError("Failed to provision any Colab GPU")


def install_qwen_env(session: str, timeout: int = 360) -> dict[str, Any]:
    installer_code = f"""
import json, subprocess, sys, time
t0 = time.time()
pkgs = {QWEN_PIP_PACKAGES!r}
print("[INSTALL] Installing Qwen-Image-2.1 stack:", pkgs, flush=True)
subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "--upgrade", *pkgs])
import diffusers
has_q = hasattr(diffusers, "QwenImage21Pipeline")
used_git = False
if not has_q:
    print("[INSTALL] Installing latest diffusers from git for QwenImage21Pipeline...", flush=True)
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "--upgrade", "git+https://github.com/huggingface/diffusers.git"])
    used_git = True
print("QWEN_INSTALL_JSON=" + json.dumps({{"ok": True, "diffusers": diffusers.__version__, "used_git_fallback": used_git, "elapsed_sec": round(time.time() - t0, 2)}}), flush=True)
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
            if line.strip().startswith("QWEN_INSTALL_JSON="):
                meta = json.loads(line.strip().split("=", 1)[1])
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"Qwen-Image-2.1 dependency install failed (exit {rc})")
        return meta
    finally:
        tmp_path.unlink(missing_ok=True)


def run_remote_worker(session: str, worker_args: list[str], timeout: int = 1200) -> tuple[int, list[str]]:
    launcher = (
        "import subprocess, sys\n"
        f"cmd = [sys.executable, '/content/remote_qwen_worker.py', *{worker_args!r}]\n"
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
            lost_conn = False
            for line in proc.stdout:
                lines.append(line)
                print(line, end="", file=sys.stderr, flush=True)
                if "RuntimeError: Connection was lost" in line:
                    lost_conn = True
                    proc.kill()
                    break
            rc = proc.wait()
            if rc == 0 and not lost_conn:
                return rc, lines
            if attempt == 1 and (lost_conn or "Connection was lost" in "".join(lines)):
                print("[COLAB RETRY] Transient websocket disconnect; killed hung client & retrying in 3s...", file=sys.stderr, flush=True)
                time.sleep(3)
                continue
            return rc if rc != 0 else 1, lines
        return 1, []
    finally:
        tmp_path.unlink(missing_ok=True)


def extract_prefixed_json(lines: list[str], prefix: str) -> dict[str, Any] | None:
    for line in reversed(lines):
        s = line.strip()
        if s.startswith(prefix):
            return json.loads(s.split("=", 1)[1])
    return None


def main() -> None:
    ap = argparse.ArgumentParser(description="Headless Google Colab CLI for Qwen-Image-2.1 & Turbo")
    ap.add_argument("--setup-test", action="store_true", help="Provision GPU, install stack, verify QwenImage21Pipeline, and stop")
    ap.add_argument("--status", action="store_true", help="Show Colab compute units and active sessions")
    ap.add_argument("--stop-session", default=None)
    ap.add_argument("--stop-all", action="store_true")

    # Runtime options
    ap.add_argument("--gpu", default="L4", choices=["L4", "A100", "T4"], help="Colab GPU (default: L4 22GB)")
    ap.add_argument("--no-fallback", action="store_true")
    ap.add_argument("--session", default=None, help="Reuse an already-warm Colab session")
    ap.add_argument("--skip-install", action="store_true")
    ap.add_argument("--keep-session", action="store_true", help="Keep Colab session alive for fast subsequent images")

    # Generation options
    ap.add_argument("--variant", default="turbo", help="'turbo' (8-step fast), 'base' (40-step), or custom HF repo ID")
    ap.add_argument("--prompt", default=None)
    ap.add_argument("--negative-prompt", default=None)
    ap.add_argument("--true-cfg-scale", type=float, default=1.0)
    ap.add_argument("--aspect", default="9:16", choices=["9:16", "16:9", "1:1", "3:4", "4:3", "2:3", "3:2"])
    ap.add_argument("--resolution", default="1k", choices=["1k", "2k"], help="1k=fast (~768x1344), 2k=native 2K (~1536x2752)")
    ap.add_argument("--width", type=int, default=None)
    ap.add_argument("--height", type=int, default=None)
    ap.add_argument("--steps", type=int, default=None)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--rgba", action="store_true", help="Generate native transparent PNG (RGBA)")
    ap.add_argument("--image", type=Path, action="append", default=[], help="Reference/edit image (up to 10)")
    ap.add_argument("--hf-cache", default="/content/hf_cache")
    ap.add_argument("--output", type=Path, default=None)

    # Drive & Telegram hooks
    ap.add_argument("--upload-drive", action="store_true")
    ap.add_argument("--drive-folder", default=None)
    ap.add_argument("--bot", default=None)
    ap.add_argument("--status-chat", default=None)
    ap.add_argument("--status-msg", default=None)
    args = ap.parse_args()

    if args.status:
        usage = get_colab_usage()
        ls = subprocess.run([COLAB_BIN, "sessions"], text=True, capture_output=True)
        print(json.dumps({"usage": usage, "sessions": (ls.stdout or "").strip()}, ensure_ascii=False, indent=2))
        return

    if args.stop_all:
        run_cmd([COLAB_BIN, "stop", "--all"], check=False)
        print(json.dumps({"stopped": "all", "usage": get_colab_usage()}, ensure_ascii=False, indent=2))
        return

    if args.stop_session:
        safe_stop_session(args.stop_session)
        print(json.dumps({"stopped": args.stop_session, "usage": get_colab_usage()}, ensure_ascii=False, indent=2))
        return

    if not args.setup_test and not args.prompt:
        ap.error("Provide --setup-test, --status, --stop-all, or --prompt '...'")

    t_all = time.time()
    created_new = args.session is None
    session = args.session or f"qimg-{uuid.uuid4().hex[:6]}"
    actual_gpu = args.gpu
    session_stopped = False

    try:
        if created_new:
            update_telegram_status(
                args.bot,
                args.status_chat,
                args.status_msg,
                f"🚀 กำลังเปิด Colab **{args.gpu} GPU** สำหรับ **Qwen-Image-2.1 ({args.variant})**...",
            )
            actual_gpu = provision_colab_gpu(session, args.gpu, allow_fallback=not args.no_fallback)

        install_meta: dict[str, Any] = {"skipped": True}
        if created_new or not args.skip_install:
            update_telegram_status(
                args.bot,
                args.status_chat,
                args.status_msg,
                f"📦 กำลังติดตั้ง `diffusers` + `QwenImage21Pipeline` บน Colab **{actual_gpu}**...",
            )
            install_meta = install_qwen_env(session)

        run_cmd([COLAB_BIN, "upload", "-s", session, str(WORKER_SCRIPT), "/content/remote_qwen_worker.py"])

        if args.setup_test:
            rc, lines = run_remote_worker(session, ["--check-only", "--variant", args.variant], timeout=240)
            probe = extract_prefixed_json(lines, "QWEN_PROBE_JSON=") or {"ok": False, "rc": rc}
            if rc != 0:
                raise SystemExit(f"Qwen-Image-2.1 probe failed (exit {rc})")
            out = {
                "ok": bool(probe.get("ok")),
                "mode": "setup_test",
                "session": session,
                "kept_alive": bool(args.keep_session),
                "provisioned_gpu": actual_gpu,
                "install": install_meta,
                "probe": probe,
                "wall_elapsed_sec": round(time.time() - t_all, 2),
            }
            if not args.keep_session and created_new:
                safe_stop_session(session)
                session_stopped = True
                time.sleep(1)
                out["colab_usage_after"] = get_colab_usage()
            print(json.dumps(out, ensure_ascii=False, indent=2))
            return

        remote_args: list[str] = [
            "--variant",
            args.variant,
            "--prompt",
            args.prompt,
            "--aspect",
            args.aspect,
            "--resolution",
            args.resolution,
            "--seed",
            str(args.seed),
            "--hf-cache",
            args.hf_cache,
        ]
        if args.width:
            remote_args.extend(["--width", str(args.width)])
        if args.height:
            remote_args.extend(["--height", str(args.height)])
        if args.steps:
            remote_args.extend(["--steps", str(args.steps)])
        if args.rgba:
            remote_args.append("--rgba")
        if args.negative_prompt:
            remote_args.extend(["--negative-prompt", args.negative_prompt])
            remote_args.extend(["--true-cfg-scale", str(args.true_cfg_scale)])

        for idx, img_p in enumerate(args.image[:10], 1):
            resolved = img_p.resolve()
            if not resolved.exists():
                raise SystemExit(f"Input image not found: {resolved}")
            remote_in = f"/content/qimg_ref_{idx}_{resolved.name}"
            run_cmd([COLAB_BIN, "upload", "-s", session, str(resolved), remote_in])
            remote_args.extend(["--image", remote_in])

        OUT_DIR.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        suffix = "_rgba" if args.rgba else ""
        out_path = args.output or (OUT_DIR / f"qwen21_{args.variant}_{stamp}{suffix}.png")
        remote_out = f"/content/{out_path.name}"
        remote_args.extend(["--output", remote_out])

        update_telegram_status(
            args.bot,
            args.status_chat,
            args.status_msg,
            f"🎨 กำลังโหลดน้ำหนัก & เจนภาพ **Qwen-Image-2.1 ({args.variant})** [{args.aspect} • {args.resolution}] บน Colab **{actual_gpu}**...",
        )
        rc, lines = run_remote_worker(session, remote_args, timeout=1200)
        if rc != 0:
            raise SystemExit(f"Qwen-Image-2.1 remote generation failed (exit {rc})")
        gen_meta = extract_prefixed_json(lines, "QWEN_RESULT_JSON=") or {}

        run_cmd([COLAB_BIN, "download", "-s", session, remote_out, str(out_path)])
        if not out_path.exists() or out_path.stat().st_size == 0:
            raise SystemExit(f"Downloaded image missing or empty: {out_path}")

        result: dict[str, Any] = {
            "ok": True,
            "mode": "generate",
            "session": session,
            "kept_alive": bool(args.keep_session),
            "provisioned_gpu": actual_gpu,
            "local_output_path": str(out_path),
            "local_size_mb": round(out_path.stat().st_size / (1024 * 1024), 2),
            "remote": gen_meta,
            "wall_elapsed_sec": round(time.time() - t_all, 2),
        }

        if args.upload_drive or args.drive_folder:
            folder_id = extract_drive_id(args.drive_folder) if args.drive_folder else gdrive_ensure_root_folder()
            up = gdrive_upload(out_path, folder_id)
            result["drive_id"] = up["id"]
            result["drive_url"] = f"https://drive.google.com/file/d/{up['id']}/view"
            result["drive_folder_url"] = f"https://drive.google.com/drive/folders/{folder_id}"

        if not args.keep_session and created_new:
            safe_stop_session(session)
            session_stopped = True
            time.sleep(1)
            result["colab_usage_after"] = get_colab_usage()

        print(json.dumps(result, ensure_ascii=False, indent=2))
    finally:
        if created_new and not args.keep_session and not session_stopped:
            safe_stop_session(session)


if __name__ == "__main__":
    main()
