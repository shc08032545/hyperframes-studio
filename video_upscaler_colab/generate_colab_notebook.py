#!/usr/bin/env python3
"""
Generates `Video_Upscaler_Colab_Worker.ipynb` for Google Colab (Free T4 / Pro L4 / A100).
Uses `spandrel` (modern PyTorch 2.x / Python 3.12 compatible) + official Real-ESRGAN weights
with FP16 CUDA tiled inference + zero-disk-bloat FFmpeg pipe + exact 1080p scaling +
Google Drive queue (`MyDrive/video-upscaler-colab/{inbox,processing,outbox}`).
"""
from __future__ import annotations

import json
from pathlib import Path

OUT_DIR = Path("/home/antigravity/shc08032545/hyperframes-studio/video_upscaler_colab")
OUT_IPYNB = OUT_DIR / "Video_Upscaler_Colab_Worker.ipynb"


def md_cell(text: str) -> dict:
    return {
        "cell_type": "markdown",
        "metadata": {},
        "source": [line + "\n" for line in text.strip("\n").splitlines()],
    }


def code_cell(code: str) -> dict:
    return {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": [line + "\n" for line in code.strip("\n").splitlines()],
    }


CELL_INTRO = """
# 🚀 Telegram ↔ Google Colab GPU Video Upscaler (360p → 1080p)

ระบบอัปสเกลวิดีโออัตโนมัติเชื่อมกับแชท Telegram (`@lucariooobot`) ผ่าน Google Drive (`MyDrive/video-upscaler-colab/`)

### วิธีใช้งาน (ทำแค่ 2 ขั้นตอน):
1. เมนูด้านบนคลิก **Runtime → Change runtime type → เลือก `T4 GPU`** (ฟรี!) หรือ `L4` / `A100` (Colab Pro)
2. กด **Runtime → Run all** (กดยอมรับการเชื่อม Google Drive 1 ครั้ง)
3. กลับไปส่งวิดีโอ 360p (หรือพิมพ์ **เช็ก GPU**) ในแชท Telegram ได้เลยครับ! ระบบจะอัปสเกลเป็น **1080p** และส่งกลับเข้าแชทอัตโนมัติ 🎬
"""

CELL_GPU_CHECK = r'''
import os, platform, shutil, subprocess, json, time
from datetime import datetime, timezone

def inspect_gpu():
    info = {
        "has_gpu": False,
        "gpu_name": "CPU Only (ยังไม่ได้เปิด GPU)",
        "vram_gb": 0.0,
        "cuda_version": None,
        "driver_version": None,
        "recommended_profile": "ffmpeg_cpu",
        "supported_engines": ["ffmpeg"],
        "tier": "CPU",
    }
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader,nounits"],
            text=True,
        ).strip()
        if out:
            name, mem_mb, driver = [x.strip() for x in out.splitlines()[0].split(",")]
            vram_gb = round(float(mem_mb) / 1024.0, 1)
            info["has_gpu"] = True
            info["gpu_name"] = name
            info["vram_gb"] = vram_gb
            info["driver_version"] = driver
            up = name.upper()
            if "A100" in up or "H100" in up or vram_gb >= 38:
                info["tier"] = "Colab Pro+ High-End GPU"
                info["recommended_profile"] = "hq"
                info["supported_engines"] = ["general (realesr-general-x4v3 FP16)", "hq (RealESRGAN_x4plus FP16)", "anime (realesr-animevideov3 FP16)", "ffmpeg"]
            elif "L4" in up or "V100" in up or vram_gb >= 20:
                info["tier"] = "Colab Pro Mid/High GPU"
                info["recommended_profile"] = "hq"
                info["supported_engines"] = ["general (realesr-general-x4v3 FP16)", "hq (RealESRGAN_x4plus FP16)", "anime (realesr-animevideov3 FP16)", "ffmpeg"]
            else:
                info["tier"] = "Colab Free GPU (T4)"
                info["recommended_profile"] = "general"
                info["supported_engines"] = ["general (realesr-general-x4v3 FP16)", "hq (RealESRGAN_x4plus FP16)", "anime (realesr-animevideov3 FP16)", "ffmpeg"]
    except Exception:
        pass

    try:
        import torch
        info["torch_version"] = torch.__version__
        info["cuda_available"] = bool(torch.cuda.is_available())
        info["cuda_version"] = torch.version.cuda
    except Exception:
        info["cuda_available"] = False
    return info

GPU_INFO = inspect_gpu()
print("=" * 64)
print("🖥️  GOOGLE COLAB GPU DIAGNOSTIC")
print("=" * 64)
print(f"• GPU ที่ได้รับตอนนี้ : {GPU_INFO['gpu_name']}")
print(f"• VRAM             : {GPU_INFO['vram_gb']} GB")
print(f"• ระดับเครื่อง       : {GPU_INFO['tier']}")
print(f"• CUDA / PyTorch   : {GPU_INFO.get('cuda_version')} / {GPU_INFO.get('torch_version')}")
print(f"• โหมด AI แนะนำ     : {GPU_INFO['recommended_profile']}")
print(f"• เอนจินที่รองรับ     : {', '.join(GPU_INFO['supported_engines'])}")
print("=" * 64)
if not GPU_INFO["has_gpu"]:
    print("⚠️ ตอนนี้ยังเป็นโหมด CPU! แนะนำไปที่ Runtime -> Change runtime type -> เลือก T4 GPU แล้วกด Run all ใหม่ครับ")
else:
    print("✅ พร้อมอัปสเกล 360p -> 1080p ด้วย GPU เต็มสปีด!")
'''

CELL_MOUNT_DRIVE = r'''
from pathlib import Path
from google.colab import drive

drive.mount("/content/drive", force_remount=False)

QUEUE_ROOT = Path("/content/drive/MyDrive/video-upscaler-colab")
INBOX_DIR = QUEUE_ROOT / "inbox"
PROC_DIR = QUEUE_ROOT / "processing"
OUTBOX_DIR = QUEUE_ROOT / "outbox"
STATUS_FILE = QUEUE_ROOT / "worker_status.json"

for d in (QUEUE_ROOT, INBOX_DIR, PROC_DIR, OUTBOX_DIR):
    d.mkdir(parents=True, exist_ok=True)

def write_status(state: str = "idle", detail: str = "พร้อมรับงานจากแชท Telegram", progress_pct: float = 0.0, job_id: str | None = None):
    payload = {
        "online": True,
        "state": state,
        "detail": detail,
        "progress_pct": round(progress_pct, 1),
        "current_job_id": job_id,
        "heartbeat_utc": datetime.now(timezone.utc).isoformat(),
        "heartbeat_epoch": round(time.time(), 1),
        "gpu": GPU_INFO,
    }
    tmp = QUEUE_ROOT / ".worker_status.tmp.json"
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, STATUS_FILE)

write_status("booting", "กำลังติดตั้งเอนจิน AI Upscaler (spandrel + Real-ESRGAN FP16)...")
print(f"✅ เชื่อมต่อ Google Drive สำเร็จ: {QUEUE_ROOT}")
print(f"✅ อัปเดตสถานะ GPU ลง {STATUS_FILE.name} แล้ว (สามารถพิมพ์ 'เช็ก GPU' ในแชท Telegram ได้เลย!)")
'''

CELL_INSTALL_ENGINE = r'''
import urllib.request

# ติดตั้ง spandrel (รองรับ PyTorch 2.x + Python 3.12 ลื่นๆ ไม่ชน basicsr/torchvision!)
!pip -q install spandrel opencv-python-headless tqdm

WEIGHTS_DIR = Path("/content/upscaler_weights")
WEIGHTS_DIR.mkdir(parents=True, exist_ok=True)

MODEL_URLS = {
    "general": (
        "realesr-general-x4v3.pth",
        "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesr-general-x4v3.pth",
    ),
    "anime": (
        "realesr-animevideov3.pth",
        "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesr-animevideov3.pth",
    ),
    "hq": (
        "RealESRGAN_x4plus.pth",
        "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.0/RealESRGAN_x4plus.pth",
    ),
}

def ensure_weight(model_key: str) -> Path:
    key = model_key if model_key in MODEL_URLS else "general"
    fname, url = MODEL_URLS[key]
    dst = WEIGHTS_DIR / fname
    if not dst.exists() or dst.stat().st_size < 1_000_000:
        print(f"⬇️ กำลังดาวน์โหลดน้ำหนักโมเดล {fname}...")
        urllib.request.urlretrieve(url, dst)
    return dst

# ดาวน์โหลดโมเดลหลักล่วงหน้า (realesr-general-x4v3.pth ~4.9 MB)
ensure_weight("general")
print("✅ ติดตั้ง AI Upscaler พร้อมใช้งานเรียบร้อย!")
write_status("idle", f"พร้อมรับงานอัปสเกล 1080p ({GPU_INFO['gpu_name']})")
'''

CELL_WORKER_LOOP = r'''
import cv2
import numpy as np
import torch
from spandrel import ModelLoader

_LOADED_MODELS = {}

def get_sr_model(model_key: str):
    if model_key in _LOADED_MODELS:
        return _LOADED_MODELS[model_key]
    w_path = ensure_weight(model_key)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = ModelLoader().load_from_file(str(w_path)).eval().to(device)
    if device.type == "cuda":
        model = model.half()
    _LOADED_MODELS[model_key] = (model, device)
    return model, device

def upscale_frame_tiled(img_bgr: np.ndarray, model, device, tile: int = 512, pad: int = 24) -> np.ndarray:
    """Runs tiled FP16 super-resolution with zero OOM on any GPU (T4/L4/A100)."""
    img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
    h, w, _ = img_rgb.shape
    scale = int(getattr(model, "scale", 4) or 4)
    out = np.zeros((h * scale, w * scale, 3), dtype=np.uint8)

    with torch.inference_mode():
        for y in range(0, h, tile):
            for x in range(0, w, tile):
                y0 = max(0, y - pad)
                x0 = max(0, x - pad)
                y1 = min(h, y + tile + pad)
                x1 = min(w, x + tile + pad)
                patch = img_rgb[y0:y1, x0:x1]
                t = torch.from_numpy(patch).permute(2, 0, 1).unsqueeze(0).float().div_(255.0).to(device)
                if device.type == "cuda":
                    t = t.half()
                pred = model(t).float().clamp_(0.0, 1.0)
                pred_np = (pred.squeeze(0).permute(1, 2, 0).mul_(255.0).round().byte().cpu().numpy())

                oy0 = (y - y0) * scale
                ox0 = (x - x0) * scale
                oy1 = oy0 + (min(h, y + tile) - y) * scale
                ox1 = ox0 + (min(w, x + tile) - x) * scale
                out[y * scale : min(h, y + tile) * scale, x * scale : min(w, x + tile) * scale] = pred_np[oy0:oy1, ox0:ox1]

    return cv2.cvtColor(out, cv2.COLOR_RGB2BGR)

def probe_video(path: Path) -> dict:
    raw = subprocess.check_output(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height,r_frame_rate,nb_frames,duration",
         "-show_entries", "format=duration", "-of", "json", str(path)],
        text=True,
    )
    d = json.loads(raw)
    st = d["streams"][0]
    w, h = int(st["width"]), int(st["height"])
    fr = st.get("r_frame_rate", "30/1")
    num, den = fr.split("/") if "/" in fr else (fr, "1")
    fps = float(num) / max(1.0, float(den))
    dur = float(st.get("duration") or d.get("format", {}).get("duration") or 0.0)
    nb_frames = int(st["nb_frames"]) if str(st.get("nb_frames", "")).isdigit() else int(round(dur * fps))
    return {"width": w, "height": h, "fps": fps, "duration": dur, "nb_frames": nb_frames}

def compute_target_dims(w: int, h: int, target_short: int = 1080) -> tuple[int, int]:
    """Scales short side to 1080 (so 360x640 -> 1080x1920, 640x360 -> 1920x1080), always even."""
    if w >= h:
        new_h = target_short
        new_w = int(round((w / h) * new_h))
    else:
        new_w = target_short
        new_h = int(round((h / w) * new_w))
    new_w += new_w % 2
    new_h += new_h % 2
    return new_w, new_h

def upscale_video_job(job_path: Path):
    job = json.loads(job_path.read_text(encoding="utf-8"))
    job_id = str(job["job_id"])
    in_name = job["input_filename"]
    src_path = INBOX_DIR / in_name
    if not src_path.exists():
        raise FileNotFoundError(f"Input video not found in inbox: {in_name}")

    target_short = int(job.get("target_short", 1080))
    req_model = str(job.get("model", "auto")).lower()
    if req_model == "auto":
        req_model = "general" if GPU_INFO["has_gpu"] else "ffmpeg"

    meta = probe_video(src_path)
    w, h, fps = meta["width"], meta["height"], meta["fps"]
    out_w, out_h = compute_target_dims(w, h, target_short)
    stem = Path(in_name).stem
    local_work = Path("/content/work_upscale")
    local_work.mkdir(parents=True, exist_ok=True)
    local_in = local_work / in_name
    shutil.copy2(src_path, local_in)
    local_out = local_work / f"{stem}_{target_short}p.mp4"

    t0 = time.time()
    print(f"\n🎬 [JOB {job_id}] {in_name} ({w}x{h} -> {out_w}x{out_h} @ {fps:.2f}fps) | model={req_model} | GPU={GPU_INFO['gpu_name']}")
    write_status("processing", f"กำลังอัปสเกล {in_name} ({w}x{h} → {out_w}x{out_h}) ด้วย {req_model}", 5.0, job_id)

    if req_model == "ffmpeg" or not GPU_INFO["has_gpu"]:
        vf = f"hqdn3d=1.5:1.5:4:4,scale={out_w}:{out_h}:flags=lanczos,cas=0.35,eq=contrast=1.03:saturation=1.04"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(local_in),
             "-vf", vf, "-c:v", "libx264", "-crf", "18", "-preset", "fast", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(local_out)],
            check=True,
        )
        engine_used = "ffmpeg_cinema_restore"
        processed_frames = meta["nb_frames"]
    else:
        model, device = get_sr_model(req_model)
        scale = int(getattr(model, "scale", 4) or 4)
        sr_w, sr_h = w * scale, h * scale
        engine_used = f"spandrel_{req_model}_fp16 ({GPU_INFO['gpu_name']})"

        # Stream upscaled frames directly into FFmpeg (zero temp PNG bloat!)
        ff_cmd = [
            "ffmpeg", "-y", "-v", "error",
            "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{sr_w}x{sr_h}", "-r", f"{fps:.6f}", "-i", "pipe:0",
            "-i", str(local_in),
            "-map", "0:v:0", "-map", "1:a:0?",
            "-vf", f"scale={out_w}:{out_h}:flags=lanczos,cas=0.22",
            "-c:v", "libx264", "-crf", "18", "-preset", "fast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
            str(local_out),
        ]
        proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE)
        cap = cv2.VideoCapture(str(local_in))
        total_f = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or meta["nb_frames"])
        idx = 0
        last_report = time.time()
        try:
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                up_frame = upscale_frame_tiled(frame, model, device, tile=512, pad=24)
                proc.stdin.write(up_frame.tobytes())
                idx += 1
                if time.time() - last_report >= 4.0:
                    pct = min(98.0, 5.0 + 93.0 * (idx / total_f))
                    spd = idx / max(0.1, time.time() - t0)
                    write_status("processing", f"AI Upscaling {idx}/{total_f} เฟรม ({spd:.1f} fps)", pct, job_id)
                    print(f"   ... {idx}/{total_f} ({pct:.1f}%) | {spd:.1f} fps")
                    last_report = time.time()
        finally:
            cap.release()
            if proc.stdin:
                proc.stdin.close()
            rc = proc.wait()
            if rc != 0:
                raise RuntimeError(f"FFmpeg encode failed with code {rc}")
        processed_frames = idx

    elapsed = round(time.time() - t0, 2)
    out_name = f"{job_id}_{stem}_{target_short}p.mp4"
    drive_out = OUTBOX_DIR / out_name
    shutil.copy2(local_out, drive_out)
    size_mb = round(local_out.stat().st_size / (1024 * 1024), 2)

    result = {
        "ok": True,
        "job_id": job_id,
        "input_filename": in_name,
        "output_filename": out_name,
        "input_resolution": f"{w}x{h}",
        "output_resolution": f"{out_w}x{out_h}",
        "fps": round(fps, 2),
        "frames": processed_frames,
        "engine": engine_used,
        "gpu_name": GPU_INFO["gpu_name"],
        "vram_gb": GPU_INFO["vram_gb"],
        "elapsed_sec": elapsed,
        "size_mb": size_mb,
        "completed_utc": datetime.now(timezone.utc).isoformat(),
    }
    res_file = OUTBOX_DIR / f"job_{job_id}_result.json"
    res_file.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    # Archive completed job json into processing/ so it never re-runs
    shutil.move(str(job_path), str(PROC_DIR / job_path.name))
    try:
        local_in.unlink(missing_ok=True)
        local_out.unlink(missing_ok=True)
    except Exception:
        pass

    print(f"✅ [JOB {job_id} DONE] {w}x{h} -> {out_w}x{out_h} | {size_mb} MB | {elapsed}s | {engine_used}")
    write_status("idle", f"เสร็จงาน {job_id} ({out_w}x{out_h}, {elapsed} วิ) — พร้อมรับงานถัดไป", 100.0, None)

print("🚀 Colab GPU Worker กำลังเปิดรับงานจากแชท Telegram ตลอดเวลา... (หยุดด้วยปุ่ม Stop ได้ทุกเมื่อ)")
last_hb = 0.0
while True:
    try:
        if time.time() - last_hb >= 15.0:
            write_status("idle", f"ออนไลน์พร้อมรับงาน ({GPU_INFO['gpu_name']} • {GPU_INFO['vram_gb']} GB VRAM)")
            last_hb = time.time()

        jobs = sorted(INBOX_DIR.glob("job_*.json"))
        for jp in jobs:
            try:
                upscale_video_job(jp)
            except Exception as exc:
                err_id = jp.stem.replace("job_", "")
                print(f"❌ [JOB {err_id} ERROR] {exc}")
                (OUTBOX_DIR / f"job_{err_id}_result.json").write_text(
                    json.dumps({"ok": False, "job_id": err_id, "error": str(exc)}, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                shutil.move(str(jp), str(PROC_DIR / f"failed_{jp.name}"))
                write_status("idle", f"งาน {err_id} ผิดพลาด: {exc}")
            last_hb = time.time()
    except KeyboardInterrupt:
        write_status("offline", "หยุดทำงานโดยผู้ใช้")
        print("🛑 Worker stopped cleanly.")
        break
    except Exception as loop_err:
        print(f"⚠️ Loop warning: {loop_err}")
    time.sleep(5)
'''


def build_notebook() -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    nb = {
        "nbformat": 4,
        "nbformat_minor": 5,
        "metadata": {
            "colab": {
                "name": "Video_Upscaler_Colab_Worker.ipynb",
                "provenance": [],
                "gpuType": "T4",
            },
            "kernelspec": {
                "name": "python3",
                "display_name": "Python 3",
            },
            "language_info": {
                "name": "python",
            },
            "accelerator": "GPU",
        },
        "cells": [
            md_cell(CELL_INTRO),
            code_cell(CELL_GPU_CHECK),
            code_cell(CELL_MOUNT_DRIVE),
            code_cell(CELL_INSTALL_ENGINE),
            code_cell(CELL_WORKER_LOOP),
        ],
    }
    OUT_IPYNB.write_text(json.dumps(nb, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[NOTEBOOK BUILT] {OUT_IPYNB} ({OUT_IPYNB.stat().st_size} bytes)")
    return OUT_IPYNB


if __name__ == "__main__":
    build_notebook()
