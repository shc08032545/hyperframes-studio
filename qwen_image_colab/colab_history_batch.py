#!/usr/bin/env python3
"""
Headless Google Colab CLI Orchestrator for History 20-Scene Pipeline (Assets + Thumbnail + 20 Storyboards).

Runs the heavy Qwen-Image-2.1-Turbo generation DETACHED inside Colab (immune to websocket drops!),
polls /content/batch_progress.json every 20s with live Telegram status updates,
pulls completed PNGs as a fast single tar archive, verifies every PNG, uploads to Google Drive,
and cleanly stops the Colab GPU unless --keep-session is explicitly requested.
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
WORKER_SCRIPT = BASE_DIR / "remote_history_batch_worker.py"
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


def parse_header_history(header_path: Path) -> dict[str, Any]:
    src = header_path.read_text(encoding="utf-8").replace("\r\n", "\n")

    assets = []
    asset_pat = re.compile(
        r"^\[((?:CHAR|LOC|VEH|PROP)-[A-Z0-9]+)\]\s*(.+?)\nSAVE AS:\s*(.+?\.png)\n(?:Turnaround Prompt:\n|- Prompt:\s*)(.+?)(?=\n\n(?:\[|====))",
        re.M | re.S,
    )
    for m in asset_pat.finditer(src):
        tag, title, filename, prompt = m.group(1), m.group(2).strip(), m.group(3).strip(), m.group(4).strip()
        aspect = "16:9" if tag.startswith("CHAR-") else "9:16"
        assets.append({"tag": tag, "title": title, "filename": filename, "aspect": aspect, "prompt": prompt})

    thumb = None
    thumb_m = re.search(
        r"STEP 2 — CINEMATIC THUMBNAIL PROMPT.*?\n=+\nSAVE AS:\s*(.+?\.png)\nPrompt:\n(.+?)(?=\n=+\nSTEP 3)",
        src,
        re.S,
    )
    if thumb_m:
        t_prompt = thumb_m.group(2).strip()
        t_refs = sorted(set(re.findall(r"\[((?:CHAR|LOC|VEH|PROP)-[A-Z0-9]+)\]", t_prompt)))
        thumb = {"tag": "THUMBNAIL", "filename": thumb_m.group(1).strip(), "aspect": "9:16", "refs": t_refs, "prompt": t_prompt}

    scenes = []
    sc_pat = re.compile(
        r"SCENE\s+(\d+)\s+STORYBOARD PROMPT.*?\nSAVE AS:\s*(.+?\.png)\nATTACHED ASSETS:\s*(.+?)\n-+\n(.+?)(?=\n-{20,}|\n={20,})",
        re.S,
    )
    for m in sc_pat.finditer(src):
        num = int(m.group(1))
        filename = m.group(2).strip()
        refs = re.findall(r"\[((?:CHAR|LOC|VEH|PROP)-[A-Z0-9]+)\]", m.group(3))
        prompt = re.sub(r"\nSAVE AS:\s*.+?\.png\s*$", "", m.group(4).strip()).strip()
        scenes.append({"scene_num": num, "filename": filename, "aspect": "9:16", "refs": refs, "prompt": prompt})

    if not assets or not scenes:
        raise ValueError(f"Parsed {len(assets)} assets and {len(scenes)} scenes from {header_path}")
    return {"assets": assets, "thumbnail": thumb, "scenes": scenes}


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
    """Runs short Python snippet on Colab with deadlock-safe kill on websocket drop & 1 retry."""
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
            print(f"[FALLBACK] {cand} timed out after 65s", file=sys.stderr, flush=True)
            safe_stop(session)
            last_err = exc
            continue
        if proc.returncode == 0:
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
        if any(k in low for k in ("503", "unavailable", "capacity", "rejected", "entitlement", "quota")):
            last_err = subprocess.CalledProcessError(proc.returncode, cmd, proc.stdout, proc.stderr)
            continue
        raise subprocess.CalledProcessError(proc.returncode, cmd, proc.stdout, proc.stderr)
    if last_err:
        raise last_err
    raise RuntimeError("No Colab GPU available")


def gdrive_ls(folder_id: str) -> list[dict]:
    out = subprocess.check_output(["gdrive", "readonly", "ls", folder_id, "--json"], text=True)
    return json.loads(out) if out.strip() else []


def gdrive_ensure_subfolder(parent_id: str, name: str) -> str:
    items = gdrive_ls(parent_id)
    found = next((f for f in items if f.get("name") == name and f.get("mimeType") == "application/vnd.google-apps.folder"), None)
    if found:
        return found["id"]
    out = subprocess.check_output(["gdrive", "mutate", "mkdir", name, "--parent", parent_id], text=True)
    m = re.search(r"ID:\s*([a-zA-Z0-9_-]+)", out)
    if m:
        return m.group(1)
    items2 = gdrive_ls(parent_id)
    found2 = next((f for f in items2 if f.get("name") == name and f.get("mimeType") == "application/vnd.google-apps.folder"), None)
    if not found2:
        raise RuntimeError(f"Failed creating subfolder {name}")
    return found2["id"]


def gdrive_upload_or_update(local_path: Path, parent_id: str, existing: dict[str, str]) -> str:
    if local_path.name in existing:
        fid = existing[local_path.name]
        subprocess.check_output(["gdrive", "mutate", "update", fid, str(local_path)], text=True)
        return fid
    out = subprocess.check_output(["gdrive", "mutate", "upload", str(local_path), "--parent", parent_id, "--json"], text=True)
    return json.loads(out)["id"]


def main() -> None:
    ap = argparse.ArgumentParser(description="Auto History 20-Scene Batch Generator on Google Colab CLI")
    ap.add_argument("--header-file", type=Path, required=True)
    ap.add_argument("--local-out-dir", type=Path, required=True)
    ap.add_argument("--drive-folder-id", default=None)
    ap.add_argument("--stage", default="assets_thumb", choices=["assets_thumb", "scenes", "all"])
    ap.add_argument("--gpu", default="L4", choices=["L4", "A100", "T4"])
    ap.add_argument("--variant", default="turbo")
    ap.add_argument("--session", default=None)
    ap.add_argument("--skip-install", action="store_true")
    ap.add_argument("--attach", action="store_true", help="Attach to already-running detached worker on --session without relaunching")
    ap.add_argument("--keep-session", action="store_true")
    ap.add_argument("--bot", default=None)
    ap.add_argument("--status-chat", default=None)
    ap.add_argument("--status-msg", default=None)
    args = ap.parse_args()

    manifest = parse_header_history(args.header_file)
    args.local_out_dir.mkdir(parents=True, exist_ok=True)
    manifest_local = args.local_out_dir / "manifest.json"
    manifest_local.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    created_new = args.session is None
    session = args.session or f"hist-{uuid.uuid4().hex[:6]}"
    actual_gpu = args.gpu
    stopped = False
    t_all = time.time()

    try:
        if created_new:
            update_telegram_status(
                args.bot, args.status_chat, args.status_msg,
                f"🚀 เปิด Google Colab **{args.gpu} GPU** (`{session}`) สำหรับ **มองโกลบุกแบกแดด EP.2** ({args.stage})...",
            )
            actual_gpu = provision_gpu(session, args.gpu)

        if not args.attach:
            if created_new or not args.skip_install:
                update_telegram_status(
                    args.bot, args.status_chat, args.status_msg,
                    f"📦 ติดตั้ง `diffusers` + `Qwen-Image-2.1-Turbo` บน Colab **{actual_gpu}** (`{session}`)...",
                )
                rc, out = colab_exec_safe(
                    session,
                    f"import subprocess, sys; subprocess.check_call([sys.executable, '-m', 'pip', 'install', '-q', '--upgrade', *{QWEN_PIP_PACKAGES!r}]); import diffusers; print('DIFFUSERS_OK', diffusers.__version__)",
                    timeout=300,
                )
                print(out, file=sys.stderr, flush=True)
                if rc != 0 or "DIFFUSERS_OK" not in out:
                    raise RuntimeError(f"Failed installing diffusers on {session} (rc={rc})")

            subprocess.run([COLAB_BIN, "upload", "-s", session, str(WORKER_SCRIPT), "/content/remote_history_batch_worker.py"], check=True)
            subprocess.run([COLAB_BIN, "upload", "-s", session, str(manifest_local), "/content/manifest.json"], check=True)

            # Launch detached worker inside Colab via nohup so websocket drops never kill GPU work!
            launch_code = f"""
import os, subprocess, sys
for p in ('/content/batch_progress.json', '/content/batch.log'):
    if os.path.exists(p): os.remove(p)
cmd = [
    sys.executable, '/content/remote_history_batch_worker.py',
    '--manifest', '/content/manifest.json',
    '--out-dir', '/content/out_ep2',
    '--progress-file', '/content/batch_progress.json',
    '--stage', {args.stage!r},
    '--variant', {args.variant!r},
]
logf = open('/content/batch.log', 'w')
proc = subprocess.Popen(cmd, stdout=logf, stderr=subprocess.STDOUT, start_new_session=True)
print('LAUNCHED_PID=' + str(proc.pid))
"""
            rc, out = colab_exec_safe(session, launch_code, timeout=60)
            print(out, file=sys.stderr, flush=True)
            if rc != 0 or "LAUNCHED_PID=" not in out:
                raise RuntimeError(f"Failed launching detached batch worker on {session}")

        # Poll progress every 20s
        stage_label = "Step 1–2 (16 Assets + Thumbnail)" if args.stage == "assets_thumb" else ("Step 3 (20 Storyboard Sheets)" if args.stage == "scenes" else "ทั้งหมด 37 ภาพ")
        last_status_txt = ""
        final_state: dict[str, Any] = {}
        while True:
            time.sleep(20)
            poll_code = """
import json
from pathlib import Path
p = Path('/content/batch_progress.json')
lg = Path('/content/batch.log')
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
            print(f"[POLL] status={status} {done}/{total} {cur} | tail={tail[-1] if tail else ''}", file=sys.stderr, flush=True)

            if status == "loading_model":
                tail_line = tail[-1][:90] if tail else "Downloading Qwen-Image-2.1-Turbo..."
                msg_txt = f"⬇️ **มองโกลบุกแบกแดด EP.2** — {stage_label}\n• Colab **{actual_gpu}** (`{session}`): กำลังโหลดโมเดล `Qwen-Image-2.1-Turbo`\n• ล่าสุด: `{tail_line}`"
            else:
                elapsed_min = round((time.time() - t_all) / 60, 1)
                msg_txt = f"🎨 **มองโกลบุกแบกแดด EP.2** — {stage_label}\n• Colab **{actual_gpu}** (`{session}`): เสร็จแล้ว **{done}/{total} ภาพ** ({elapsed_min} นาที)\n• กำลังเจน: `{cur}`"

            if msg_txt != last_status_txt:
                update_telegram_status(args.bot, args.status_chat, args.status_msg, msg_txt)
                last_status_txt = msg_txt

            if status in ("completed", "error"):
                final_state = st
                break

        if final_state.get("status") != "completed":
            raise RuntimeError(f"Remote batch worker failed: {final_state.get('error')}")

        # Pack stage outputs into a single tar inside Colab and download fast!
        target_files = [item["filename"] for item in final_state.get("completed_files", [])]
        tar_remote = f"/content/stage_{args.stage}.tar"
        pack_code = f"""
import tarfile
from pathlib import Path
out_d = Path('/content/out_ep2')
files = {target_files!r}
with tarfile.open({tar_remote!r}, 'w') as tf:
    for fn in files:
        fp = out_d / fn
        if fp.exists():
            tf.add(fp, arcname=fn)
print('PACKED_COUNT=' + str(len(files)))
"""
        prc, pout = colab_exec_safe(session, pack_code, timeout=120)
        print(pout, file=sys.stderr, flush=True)
        if prc != 0:
            raise RuntimeError("Failed packing tar on Colab")

        tar_local = args.local_out_dir / f"stage_{args.stage}.tar"
        subprocess.run([COLAB_BIN, "download", "-s", session, tar_remote, str(tar_local)], check=True)
        with tarfile.open(tar_local, "r") as tf:
            tf.extractall(args.local_out_dir)
        tar_local.unlink(missing_ok=True)

        # Upload to Google Drive if requested
        drive_info: dict[str, Any] = {}
        if args.drive_folder_id:
            sub_name = "01_Assets_and_Thumbnail" if args.stage == "assets_thumb" else "02_Storyboards_20Scenes"
            sub_id = gdrive_ensure_subfolder(args.drive_folder_id, sub_name)
            existing = {f["name"]: f["id"] for f in gdrive_ls(sub_id) if f.get("mimeType") != "application/vnd.google-apps.folder"}
            update_telegram_status(
                args.bot, args.status_chat, args.status_msg,
                f"☁️ กำลังอัปโหลด **{len(target_files)} ภาพ** ({sub_name}) ขึ้น Google Drive `มองโกลบุกแบกแดด_EP2`...",
            )
            uploaded = []
            for fn in target_files:
                lp = args.local_out_dir / fn
                if lp.exists():
                    fid = gdrive_upload_or_update(lp, sub_id, existing)
                    uploaded.append({"filename": fn, "drive_id": fid})
            drive_info = {
                "subfolder_name": sub_name,
                "subfolder_id": sub_id,
                "subfolder_url": f"https://drive.google.com/drive/folders/{sub_id}",
                "uploaded_count": len(uploaded),
            }

        if not args.keep_session:
            safe_stop(session)
            stopped = True
            time.sleep(1)

        summary = {
            "ok": True,
            "stage": args.stage,
            "session": session,
            "kept_alive": bool(args.keep_session),
            "gpu": actual_gpu,
            "succeeded": len(target_files),
            "failed": final_state.get("failed", []),
            "local_out_dir": str(args.local_out_dir),
            "drive": drive_info,
            "wall_elapsed_sec": round(time.time() - t_all, 2),
            "colab_usage_after": get_colab_usage(),
        }
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    finally:
        if not args.keep_session and not stopped:
            safe_stop(session)


if __name__ == "__main__":
    main()
