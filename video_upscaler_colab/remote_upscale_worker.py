#!/usr/bin/env python3
"""
Remote GPU worker script executed directly inside a Google Colab GPU VM via `colab exec`.
Usage inside Colab:
  python remote_upscale_worker.py --input /content/in.mp4 --output /content/out.mp4 --model general --target 1080
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

import cv2
import numpy as np
import torch
from spandrel import ModelLoader

WEIGHTS_DIR = Path("/content/upscaler_weights")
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
    WEIGHTS_DIR.mkdir(parents=True, exist_ok=True)
    key = model_key if model_key in MODEL_URLS else "general"
    fname, url = MODEL_URLS[key]
    dst = WEIGHTS_DIR / fname
    if not dst.exists() or dst.stat().st_size < 1_000_000:
        urllib.request.urlretrieve(url, dst)
    return dst


def probe_video(path: Path) -> dict:
    raw = subprocess.check_output(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height,r_frame_rate,nb_frames,duration",
            "-show_entries", "format=duration", "-of", "json", str(path),
        ],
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
    if w >= h:
        new_h = target_short
        new_w = int(round((w / h) * new_h))
    else:
        new_w = target_short
        new_h = int(round((h / w) * new_w))
    new_w += new_w % 2
    new_h += new_h % 2
    return new_w, new_h


def upscale_frame_tiled(img_bgr: np.ndarray, model, device, tile: int = 512, pad: int = 24) -> np.ndarray:
    img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
    h, w, _ = img_rgb.shape
    scale = int(getattr(model, "scale", 4) or 4)
    out = np.zeros((h * scale, w * scale, 3), dtype=np.uint8)

    use_amp = device.type == "cuda"
    with torch.inference_mode(), torch.amp.autocast("cuda", dtype=torch.float16, enabled=use_amp):
        for y in range(0, h, tile):
            for x in range(0, w, tile):
                y0 = max(0, y - pad)
                x0 = max(0, x - pad)
                y1 = min(h, y + tile + pad)
                x1 = min(w, x + tile + pad)
                patch = img_rgb[y0:y1, x0:x1]
                t = torch.from_numpy(patch).permute(2, 0, 1).unsqueeze(0).float().div_(255.0).to(device)
                pred = model(t).float().clamp_(0.0, 1.0)
                pred_np = pred.squeeze(0).permute(1, 2, 0).mul_(255.0).round().byte().cpu().numpy()

                oy0 = (y - y0) * scale
                ox0 = (x - x0) * scale
                oy1 = oy0 + (min(h, y + tile) - y) * scale
                ox1 = ox0 + (min(w, x + tile) - x) * scale
                out[y * scale : min(h, y + tile) * scale, x * scale : min(w, x + tile) * scale] = pred_np[oy0:oy1, ox0:ox1]

    return cv2.cvtColor(out, cv2.COLOR_RGB2BGR)


def run_upscale(
    input_path: str | Path,
    output_path: str | Path,
    model_name: str = "general",
    target: int = 1080,
) -> dict:
    in_path = Path(input_path)
    out_path = Path(output_path)
    meta = probe_video(in_path)
    w, h, fps = meta["width"], meta["height"], meta["fps"]
    out_w, out_h = compute_target_dims(w, h, target)
    gpu_name = torch.cuda.get_device_name(0) if torch.cuda.is_available() else "CPU"
    vram_gb = round(torch.cuda.get_device_properties(0).total_memory / (1024**3), 1) if torch.cuda.is_available() else 0.0
    print(f"[START] {in_path.name} ({w}x{h} -> {out_w}x{out_h} @ {fps:.2f}fps, ~{meta['nb_frames']} frames) | model={model_name} | GPU={gpu_name} ({vram_gb} GB)", flush=True)

    t0 = time.time()
    if model_name == "ffmpeg" or not torch.cuda.is_available():
        vf = f"hqdn3d=1.5:1.5:4:4,scale={out_w}:{out_h}:flags=lanczos,cas=0.35,eq=contrast=1.03:saturation=1.04"
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error", "-i", str(in_path),
                "-vf", vf, "-c:v", "libx264", "-crf", "18", "-preset", "fast", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out_path),
            ],
            check=True,
        )
        frames = meta["nb_frames"]
        engine = "ffmpeg_cinema_restore"
    else:
        w_path = ensure_weight(model_name)
        print(f"[WEIGHT OK] {w_path.name} ({w_path.stat().st_size / (1024*1024):.1f} MB)", flush=True)
        device = torch.device("cuda")
        model = ModelLoader().load_from_file(str(w_path)).eval().to(device)
        scale = int(getattr(model, "scale", 4) or 4)
        sr_w, sr_h = w * scale, h * scale
        engine = f"spandrel_{model_name}_fp16 ({gpu_name})"

        ff_cmd = [
            "ffmpeg", "-y", "-v", "error",
            "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{sr_w}x{sr_h}", "-r", f"{fps:.6f}", "-i", "pipe:0",
            "-i", str(in_path),
            "-map", "0:v:0", "-map", "1:a:0?",
            "-vf", f"scale={out_w}:{out_h}:flags=lanczos,cas=0.22",
            "-c:v", "libx264", "-crf", "18", "-preset", "fast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
            str(out_path),
        ]
        proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE)
        cap = cv2.VideoCapture(str(in_path))
        total_f = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or meta["nb_frames"])
        idx = 0
        try:
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                up_frame = upscale_frame_tiled(frame, model, device, tile=512, pad=24)
                proc.stdin.write(up_frame.tobytes())
                idx += 1
                if idx % 30 == 0 or idx == total_f:
                    spd = idx / max(0.1, time.time() - t0)
                    print(f"[PROGRESS] {idx}/{total_f} ({100.0*idx/total_f:.1f}%) | {spd:.1f} fps", flush=True)
        finally:
            cap.release()
            if proc.stdin:
                proc.stdin.close()
            rc = proc.wait()
            if rc != 0:
                raise RuntimeError(f"FFmpeg encode failed with code {rc}")
        frames = idx

    elapsed = round(time.time() - t0, 2)
    size_mb = round(out_path.stat().st_size / (1024 * 1024), 2)
    summary = {
        "ok": True,
        "input_resolution": f"{w}x{h}",
        "output_resolution": f"{out_w}x{out_h}",
        "fps": round(fps, 2),
        "frames": frames,
        "gpu_name": gpu_name,
        "vram_gb": vram_gb,
        "engine": engine,
        "elapsed_sec": elapsed,
        "size_mb": size_mb,
    }
    print("UPSCALE_RESULT_JSON=" + json.dumps(summary, ensure_ascii=False), flush=True)
    return summary


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--model", default="general", choices=["general", "hq", "anime", "ffmpeg"])
    ap.add_argument("--target", type=int, default=1080)
    args = ap.parse_args()
    run_upscale(args.input, args.output, args.model, args.target)


if __name__ == "__main__":
    main()
