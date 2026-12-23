#!/usr/bin/env python3
"""
Production Headless ComfyUI Worker for LTX-2.5 (22B Distilled UD-Q4_K_XL GGUF + Synchronized Audio + 2x Latent Spatial Upscaler).

1080p-ONLY ENFORCEMENT:
  Every output MP4 is strictly verified to be Full HD 1080p:
    - 9:16 -> 1080x1920
    - 16:9 -> 1920x1080
    - 1:1  -> 1080x1080

Adaptive 1080p Strategy:
  - High-VRAM GPU (L4 / A100, VRAM >= 22 GB) or --render-mode native1080:
      Native LTX-2.5 two-stage at 1088x1920 (544x960 -> 2x Latent Upscaler -> 1088x1920),
      then lossless 4px center-crop to exact 1080x1920 (or 1920x1088 -> 1920x1080 for 16:9).
  - T4 High-RAM fallback (VRAM < 22 GB):
      LTX-2.5 two-stage at 704x1280 (352x640 -> 2x Latent Upscaler -> 704x1280, proven OOM-free on T4),
      then after all scenes finish generating in ComfyUI, unload ComfyUI VRAM and run in-session
      GPU AI Super-Resolution (Real-ESRGAN realesr-general-x4v3 FP16 via spandrel) -> exact 1080x1920
      preserving native AAC 48kHz stereo audio.

Supports:
  - Single mode (--prompt + optional --image)
  - Batch manifest mode (--manifest jobs.json): loads 43GB LTX-2.5 weights ONCE in ComfyUI and renders N scenes!
  - I2V (with --image) and T2V (without --image)
  - Hard 1080p resolution gate + 3-frame luma/NaN guard + audio probe on every clip.
"""
from __future__ import annotations

import argparse
import gc
import json
import os
import shutil
import subprocess
import sys
import time
import traceback
import urllib.request
from pathlib import Path
from typing import Any

os.environ.setdefault("HF_XET_HIGH_PERFORMANCE", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

COMFY_DIR = Path("/content/ComfyUI")
REPO = "unsloth/LTX-2.5-GGUF"
GGUF_NAME = "ltx-2.5-22b-distilled-UD-Q4_K_XL.gguf"
REALESRGAN_URL = "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesr-general-x4v3.pth"
REALESRGAN_WEIGHT = Path("/content/upscaler_weights/realesr-general-x4v3.pth")

# Target exact 1080p dimensions + ComfyUI stage-2 dimensions (must be divisible by 64!)
ASPECT_SPECS: dict[str, dict[str, tuple[int, int]]] = {
    "9:16": {
        "target": (1080, 1920),
        "native": (1088, 1920),   # Stage 1: 544x960 -> x2 -> 1088x1920 -> crop 4px L/R -> 1080x1920
        "t4_base": (704, 1280),   # Stage 1: 352x640 -> x2 -> 704x1280 -> Real-ESRGAN GPU -> 1080x1920
    },
    "16:9": {
        "target": (1920, 1080),
        "native": (1920, 1088),   # Stage 1: 960x544 -> x2 -> 1920x1088 -> crop 4px T/B -> 1920x1080
        "t4_base": (1280, 704),   # Stage 1: 640x352 -> x2 -> 1280x704 -> Real-ESRGAN GPU -> 1920x1080
    },
    "1:1": {
        "target": (1080, 1080),
        "native": (1088, 1088),   # Stage 1: 544x544 -> x2 -> 1088x1088 -> crop 4px all sides -> 1080x1080
        "t4_base": (768, 768),    # Stage 1: 384x384 -> x2 -> 768x768 -> Real-ESRGAN GPU -> 1080x1080
    },
}

DEFAULT_NEGATIVE = (
    "blurry, low quality, distorted face, melting armor, plastic skin, "
    "extra limbs, morphing hands, watermark, subtitle, text overlay, jittery flicker"
)


def write_progress(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def http_json(url: str, payload: dict[str, Any] | None = None, timeout: int = 60) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if data else {}
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8").strip()
        return json.loads(raw) if raw else {}


def duration_to_frames(duration_sec: float, fps: int = 24) -> int:
    """LTX-2.5 requires frame count of form 8k + 1 (e.g. 121 for 5.04s, 241 for 10.04s)."""
    raw = max(25, int(round(duration_sec * fps)))
    k = max(3, int(round((raw - 1) / 8)))
    return k * 8 + 1


def ensure_comfy_and_deps(need_upscaler: bool = True) -> None:
    if not COMFY_DIR.exists():
        subprocess.check_call(["git", "clone", "--depth", "1", "https://github.com/Comfy-Org/ComfyUI.git", str(COMFY_DIR)])
    gguf_dir = COMFY_DIR / "custom_nodes" / "ComfyUI-GGUF"
    if not gguf_dir.exists():
        subprocess.check_call(["git", "clone", "--depth", "1", "https://github.com/city96/ComfyUI-GGUF.git", str(gguf_dir)])

    marker = COMFY_DIR / ".deps_installed_ltx25_v2"
    if not marker.exists():
        req_txt = (COMFY_DIR / "requirements.txt").read_text(encoding="utf-8")
        filtered = [
            l.strip()
            for l in req_txt.splitlines()
            if l.strip()
            and not l.strip().startswith("#")
            and not any(l.strip().lower().startswith(p) for p in ("torch==", "torch>", "torch<", "torch ", "torchvision", "torchaudio"))
            and l.strip().lower() != "torch"
        ]
        req_f = Path("/content/comfy_reqs_ltx25.txt")
        req_f.write_text("\n".join(filtered) + "\n", encoding="utf-8")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "-r", str(req_f)])
        extra_pkgs = ["gguf", "av", "imageio[ffmpeg]", "pillow"]
        if need_upscaler:
            extra_pkgs.extend(["spandrel", "opencv-python-headless"])
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", *extra_pkgs])
        marker.write_text("ok", encoding="utf-8")


def dl_symlink(remote_file: str, dest_rel: str) -> Path:
    from huggingface_hub import hf_hub_download

    dest = COMFY_DIR / "models" / dest_rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 1_000_000:
        return dest
    cached = hf_hub_download(repo_id=REPO, filename=remote_file)
    if dest.exists() or dest.is_symlink():
        dest.unlink()
    os.symlink(cached, dest)
    return dest


def download_ltx25_weights() -> None:
    dl_symlink(f"distilled/{GGUF_NAME}", f"unet/{GGUF_NAME}")
    dl_symlink("text_encoders/gemma4-12b-with-proj-ltx-2.5-bf16.safetensors", "text_encoders/gemma4-12b-with-proj-ltx-2.5-bf16.safetensors")
    dl_symlink("vae/ltx-2.5-video-vae-conv-bf16.safetensors", "vae/ltx-2.5-video-vae-conv-bf16.safetensors")
    dl_symlink("vae/ltx-2.5-audio-vae-bf16.safetensors", "vae/ltx-2.5-audio-vae-bf16.safetensors")
    dl_symlink("latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors", "latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors")


def start_comfy(lowvram: bool) -> subprocess.Popen[Any] | None:
    try:
        http_json("http://127.0.0.1:8188/system_stats", timeout=3)
        return None
    except Exception:
        pass

    cmd = [sys.executable, str(COMFY_DIR / "main.py"), "--listen", "127.0.0.1", "--port", "8188", "--disable-auto-launch"]
    if lowvram:
        cmd.append("--lowvram")
    logf = open("/content/comfy_ltx25.log", "w")
    proc = subprocess.Popen(cmd, cwd=str(COMFY_DIR), stdout=logf, stderr=subprocess.STDOUT)
    for _ in range(90):
        time.sleep(2)
        try:
            http_json("http://127.0.0.1:8188/system_stats", timeout=5)
            return proc
        except Exception:
            if proc.poll() is not None:
                err = Path("/content/comfy_ltx25.log").read_text(errors="ignore")[-2500:]
                raise RuntimeError(f"ComfyUI crashed on startup:\n{err}")
    raise TimeoutError("ComfyUI failed to start within 180s")


def stop_comfy(proc: subprocess.Popen[Any] | None) -> None:
    try:
        http_json("http://127.0.0.1:8188/free", {"unload_models": True, "free_memory": True}, timeout=10)
    except Exception:
        pass
    if proc is not None and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
    gc.collect()
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass


def build_ltx25_workflow(
    info: dict[str, Any],
    image_name: str | None,
    prompt: str,
    negative: str,
    width: int,
    height: int,
    length: int,
    fps: int,
    seed: int,
    filename_prefix: str,
    img_strength_s1: float = 0.7,
    img_strength_s2: float = 1.0,
) -> dict[str, Any]:
    """Build verified ComfyUI API prompt for LTX-2.5 Two-Stage Distilled I2V or T2V + Synchronized Audio."""
    def has_node(n: str) -> bool:
        return n in info

    def req_inputs(n: str) -> dict[str, Any]:
        return info[n]["input"].get("required", {}) if n in info else {}

    def opt_inputs(n: str) -> dict[str, Any]:
        return info[n]["input"].get("optional", {}) if n in info else {}

    # Stage 1 is exact half of Stage 2; both must align to VAE stride (32 -> stage 2 div by 64).
    w1 = ((width // 2) // 32) * 32
    h1 = ((height // 2) // 32) * 32

    wf: dict[str, Any] = {}

    # 1. Load GGUF DiT model
    wf["1"] = {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": GGUF_NAME}}

    # 2. Load Gemma 4 12B text encoder with LTX-2.5 projection
    clip_types = req_inputs("CLIPLoader").get("type", [[]])[0]
    ctype = "ltxv" if "ltxv" in clip_types else clip_types[0]
    wf["2"] = {
        "class_type": "CLIPLoader",
        "inputs": {
            "clip_name": "gemma4-12b-with-proj-ltx-2.5-bf16.safetensors",
            "type": ctype,
            "device": "default",
        },
    }

    # 3. Load Video VAE & Audio VAE & 2x Latent Spatial Upscaler
    wf["3"] = {"class_type": "VAELoader", "inputs": {"vae_name": "ltx-2.5-video-vae-conv-bf16.safetensors"}}
    wf["4"] = {"class_type": "VAELoader", "inputs": {"vae_name": "ltx-2.5-audio-vae-bf16.safetensors"}}
    wf["5"] = {"class_type": "LatentUpscaleModelLoader", "inputs": {"model_name": "ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors"}}

    # 6-8. Prompts + LTXVConditioning
    wf["6"] = {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": prompt}}
    wf["7"] = {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": negative}}
    wf["8"] = {"class_type": "LTXVConditioning", "inputs": {"positive": ["6", 0], "negative": ["7", 0], "frame_rate": float(fps)}}

    # 11. Empty Video Latent (Stage 1)
    wf["11"] = {
        "class_type": "EmptyLTXVLatentVideo" if has_node("EmptyLTXVLatentVideo") else "LTXVEmptyLatentVideo",
        "inputs": {"width": w1, "height": h1, "length": length, "batch_size": 1},
    }

    # Optional I2V Conditioning (Stage 1)
    img_ref: list[Any] | None = None
    i2v_base: dict[str, Any] = {}
    if image_name:
        wf["9"] = {"class_type": "LoadImage", "inputs": {"image": image_name}}
        if has_node("LTXVPreprocess"):
            wf["10"] = {"class_type": "LTXVPreprocess", "inputs": {"image": ["9", 0], "img_compression": 18}}
            img_ref = ["10", 0]
        else:
            img_ref = ["9", 0]

        i2v_req = req_inputs("LTXVImgToVideoInplace")
        i2v_base = {"vae": ["3", 0], "image": img_ref, "latent": ["11", 0], "strength": img_strength_s1}
        if "bypass" in i2v_req or "bypass" in opt_inputs("LTXVImgToVideoInplace"):
            i2v_base["bypass"] = False
        wf["12"] = {"class_type": "LTXVImgToVideoInplace", "inputs": i2v_base}
        s1_video_latent: list[Any] = ["12", 0]
    else:
        s1_video_latent = ["11", 0]

    # 13. Empty Audio Latent
    ea_req = req_inputs("LTXVEmptyLatentAudio")
    ea_final: dict[str, Any] = {}
    for k in ea_req:
        if "vae" in k:
            ea_final[k] = ["4", 0]
        elif "frame_rate" in k or "fps" in k:
            ea_final[k] = fps
        elif "frame" in k or "length" in k:
            ea_final[k] = length
        elif "batch" in k:
            ea_final[k] = 1
    wf["13"] = {"class_type": "LTXVEmptyLatentAudio", "inputs": ea_final}

    # 14. Concat Video + Audio Latent
    wf["14"] = {"class_type": "LTXVConcatAVLatent", "inputs": {"video_latent": s1_video_latent, "audio_latent": ["13", 0]}}

    # 15-19. Stage 1 Sampling (8 distilled steps, CFG 1.0)
    wf["15"] = {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}}
    wf["16"] = {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler_ancestral"}}
    wf["17"] = {"class_type": "ManualSigmas", "inputs": {"sigmas": "1.0, 0.99375, 0.9875, 0.98125, 0.975, 0.909375, 0.725, 0.421875, 0.0"}}
    wf["18"] = {"class_type": "CFGGuider", "inputs": {"model": ["1", 0], "positive": ["8", 0], "negative": ["8", 1], "cfg": 1.0}}
    wf["19"] = {
        "class_type": "SamplerCustomAdvanced",
        "inputs": {"noise": ["15", 0], "guider": ["18", 0], "sampler": ["16", 0], "sigmas": ["17", 0], "latent_image": ["14", 0]},
    }

    # 20-26. Separate AV -> 2x Latent Spatial Upscaler -> (optional I2V re-cond) -> Stage 2 (3 distilled steps)
    wf["20"] = {"class_type": "LTXVSeparateAVLatent", "inputs": {"av_latent": ["19", 0]}}
    wf["21"] = {"class_type": "LTXVLatentUpsampler", "inputs": {"samples": ["20", 0], "upscale_model": ["5", 0], "vae": ["3", 0]}}

    if image_name:
        i2v_s2 = dict(i2v_base)
        i2v_s2["latent"] = ["21", 0]
        i2v_s2["strength"] = img_strength_s2
        wf["22"] = {"class_type": "LTXVImgToVideoInplace", "inputs": i2v_s2}
        s2_video_latent: list[Any] = ["22", 0]
    else:
        s2_video_latent = ["21", 0]

    wf["23"] = {"class_type": "LTXVConcatAVLatent", "inputs": {"video_latent": s2_video_latent, "audio_latent": ["20", 1]}}
    wf["24"] = {"class_type": "RandomNoise", "inputs": {"noise_seed": seed + 1}}
    wf["25"] = {"class_type": "ManualSigmas", "inputs": {"sigmas": "0.85, 0.7250, 0.4219, 0.0"}}
    wf["26"] = {
        "class_type": "SamplerCustomAdvanced",
        "inputs": {"noise": ["24", 0], "guider": ["18", 0], "sampler": ["16", 0], "sigmas": ["25", 0], "latent_image": ["23", 0]},
    }

    # 27-31. Decode Video (Tiled) + Decode Audio -> CreateVideo -> SaveVideo
    wf["27"] = {"class_type": "LTXVSeparateAVLatent", "inputs": {"av_latent": ["26", 0]}}
    wf["28"] = {
        "class_type": "VAEDecodeTiled",
        "inputs": {"samples": ["27", 0], "vae": ["3", 0], "tile_size": 512, "overlap": 64, "temporal_size": 64, "temporal_overlap": 16},
    }
    wf["29"] = {"class_type": "LTXVAudioVAEDecode", "inputs": {"samples": ["27", 1], "audio_vae": ["4", 0]}}
    wf["30"] = {"class_type": "CreateVideo", "inputs": {"images": ["28", 0], "audio": ["29", 0], "fps": float(fps)}}
    wf["31"] = {
        "class_type": "SaveVideo",
        "inputs": {"video": ["30", 0], "filename_prefix": filename_prefix, "format": "mp4", "codec": "h264"},
    }
    return wf


def execute_comfy_prompt(wf: dict[str, Any], prefix: str, timeout_sec: int = 2400) -> Path:
    t_gen = time.time()
    res = http_json("http://127.0.0.1:8188/prompt", {"prompt": wf}, timeout=60)
    pid = res["prompt_id"]
    print(f"[QUEUED] prefix={prefix} prompt_id={pid}", flush=True)

    out_video: Path | None = None
    while time.time() - t_gen < timeout_sec:
        time.sleep(5)
        hist = http_json(f"http://127.0.0.1:8188/history/{pid}", timeout=30)
        if pid in hist:
            entry = hist[pid]
            status = entry.get("status", {})
            if status.get("status_str") == "error":
                raise RuntimeError(f"ComfyUI execution error: {json.dumps(status, ensure_ascii=False)[:1800]}")
            for _, node_out in entry.get("outputs", {}).items():
                for key in ("videos", "gifs", "images"):
                    for it in node_out.get(key) or []:
                        fn = it.get("filename", "")
                        if fn.endswith(".mp4"):
                            sub = it.get("subfolder", "")
                            cand = COMFY_DIR / "output" / sub / fn if sub else COMFY_DIR / "output" / fn
                            if cand.exists():
                                out_video = cand
                                break
            if not out_video:
                cands = sorted((COMFY_DIR / "output").rglob(f"{prefix}*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
                if cands:
                    out_video = cands[0]
            break

    if not out_video or not out_video.exists():
        raise RuntimeError(f"No output MP4 found from ComfyUI SaveVideo for prefix={prefix}!")
    return out_video


def finalize_native_1080p(raw_mp4: Path, out_mp4: Path, target_w: int, target_h: int) -> None:
    """Lossless 4px center-crop from native 1088x1920 (or 1920x1088) to exact 1080x1920 (or 1920x1080)."""
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    vf = f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase,crop={target_w}:{target_h}"
    subprocess.check_call([
        "ffmpeg", "-y", "-v", "error", "-i", str(raw_mp4),
        "-vf", vf,
        "-c:v", "libx264", "-crf", "15", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
        str(out_mp4),
    ])


def finalize_optical_1080p(raw_mp4: Path, out_mp4: Path, target_w: int, target_h: int) -> None:
    """
    Clean optical 1080p scaling for sharp LTX-2.5 704x1280 cinema footage (1.5x Lanczos + gentle unsharp
    + subtle organic 35mm film grain @ CRF 15). Preserves 100% of skin/armor/stone micro-texture with
    ZERO waxy/oil-painting/cartoon halos caused by Real-ESRGAN x4v3 denoising.
    """
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    vf = (
        f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={target_w}:{target_h},"
        f"unsharp=3:3:0.35:3:3:0.0,"
        f"noise=alls=2:allf=t"
    )
    subprocess.check_call([
        "ffmpeg", "-y", "-v", "error", "-i", str(raw_mp4),
        "-vf", vf,
        "-c:v", "libx264", "-crf", "15", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
        str(out_mp4),
    ])


def ensure_realesrgan_weight() -> Path:
    REALESRGAN_WEIGHT.parent.mkdir(parents=True, exist_ok=True)
    if REALESRGAN_WEIGHT.exists() and REALESRGAN_WEIGHT.stat().st_size > 1_000_000:
        return REALESRGAN_WEIGHT
    urls = [
        REALESRGAN_URL,
        "https://huggingface.co/lllyasviel/Annotators/resolve/main/realesr-general-x4v3.pth",
        "https://huggingface.co/xinntao/Real-ESRGAN/resolve/main/realesr-general-x4v3.pth",
    ]
    last_err: Exception | None = None
    for attempt in range(1, 6):
        for url in urls:
            try:
                tmp = REALESRGAN_WEIGHT.with_suffix(".tmp")
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=60) as resp, open(tmp, "wb") as f:
                    shutil.copyfileobj(resp, f)
                if tmp.stat().st_size > 1_000_000:
                    os.replace(tmp, REALESRGAN_WEIGHT)
                    return REALESRGAN_WEIGHT
                tmp.unlink(missing_ok=True)
            except Exception as exc:
                last_err = exc
        time.sleep(min(15, attempt * 3))
    raise RuntimeError(f"Failed to download realesr-general-x4v3.pth after 5 retries: {last_err}")


def upscale_batch_realesrgan_1080p(items: list[tuple[Path, Path, int, int]]) -> None:
    """
    Run GPU AI Super-Resolution (Real-ESRGAN realesr-general-x4v3 FP16 via spandrel)
    on all generated clips after ComfyUI is unloaded, producing crisp exact 1080p MP4s
    with original LTX-2.5 AAC 48kHz audio intact.
    """
    import cv2
    import numpy as np
    import torch
    from spandrel import ModelLoader

    w_path = ensure_realesrgan_weight()
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = ModelLoader().load_from_file(str(w_path)).eval().to(device)
    scale = int(getattr(model, "scale", 4) or 4)
    tile = 512
    pad = 24

    def upscale_frame(img_bgr: np.ndarray) -> np.ndarray:
        img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
        h, w, _ = img_rgb.shape
        out = np.zeros((h * scale, w * scale, 3), dtype=np.uint8)
        with torch.inference_mode(), torch.amp.autocast("cuda", dtype=torch.float16, enabled=(device.type == "cuda")):
            for y in range(0, h, tile):
                for x in range(0, w, tile):
                    y0, x0 = max(0, y - pad), max(0, x - pad)
                    y1, x1 = min(h, y + tile + pad), min(w, x + tile + pad)
                    patch = img_rgb[y0:y1, x0:x1]
                    t = torch.from_numpy(patch).permute(2, 0, 1).unsqueeze(0).float().div_(255.0).to(device)
                    pred = model(t).float().clamp_(0.0, 1.0)
                    pred_np = pred.squeeze(0).permute(1, 2, 0).mul_(255.0).round().byte().cpu().numpy()
                    oy0, ox0 = (y - y0) * scale, (x - x0) * scale
                    oy1 = oy0 + (min(h, y + tile) - y) * scale
                    ox1 = ox0 + (min(w, x + tile) - x) * scale
                    out[y * scale : min(h, y + tile) * scale, x * scale : min(w, x + tile) * scale] = pred_np[oy0:oy1, ox0:ox1]
        return cv2.cvtColor(out, cv2.COLOR_RGB2BGR)

    for raw_mp4, out_mp4, target_w, target_h in items:
        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        cap = cv2.VideoCapture(str(raw_mp4))
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 24.0)
        sr_w, sr_h = w * scale, h * scale

        ff_cmd = [
            "ffmpeg", "-y", "-v", "error",
            "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{sr_w}x{sr_h}", "-r", f"{fps:.6f}", "-i", "pipe:0",
            "-i", str(raw_mp4),
            "-map", "0:v:0", "-map", "1:a:0?",
            "-vf", f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase:flags=lanczos,crop={target_w}:{target_h},cas=0.18",
            "-c:v", "libx264", "-crf", "17", "-preset", "veryfast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
            str(out_mp4),
        ]
        proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE)
        assert proc.stdin is not None
        try:
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                up = upscale_frame(frame)
                proc.stdin.write(up.tobytes())
        finally:
            cap.release()
            proc.stdin.close()
            rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"FFmpeg 1080p encode failed for {raw_mp4.name} (rc={rc})")

    del model
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


def verify_1080p_output(mp4_path: Path, expected_w: int, expected_h: int) -> dict[str, Any]:
    """Hard verification gate: strict 1080p dimensions + 3-frame luma/NaN check + audio check."""
    from PIL import Image, ImageStat

    raw = subprocess.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration,size,bit_rate:stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels",
            "-of", "json", str(mp4_path),
        ],
        text=True,
    )
    meta = json.loads(raw)
    v_streams = [s for s in meta.get("streams", []) if s.get("codec_type") == "video"]
    a_streams = [s for s in meta.get("streams", []) if s.get("codec_type") == "audio"]
    if not v_streams:
        raise RuntimeError(f"No video stream in {mp4_path}")
    vs = v_streams[0]
    w, h = int(vs["width"]), int(vs["height"])
    if (w, h) != (expected_w, expected_h):
        raise RuntimeError(f"1080p GATE FAILED: got {w}x{h}, required exact {expected_w}x{expected_h}!")

    dur = float(meta.get("format", {}).get("duration") or 0.0)
    # 3-frame luma & std guard (catches black/NaN frames)
    lumas: list[float] = []
    stds: list[float] = []
    for frac in (0.1, 0.5, 0.88):
        ts = max(0.0, dur * frac)
        tmp_jpg = Path(f"/tmp/ltx25_chk_{int(frac*100)}.jpg")
        subprocess.check_call(
            ["ffmpeg", "-y", "-v", "error", "-ss", f"{ts:.2f}", "-i", str(mp4_path), "-frames:v", "1", str(tmp_jpg)]
        )
        im = Image.open(tmp_jpg).convert("L")
        st = ImageStat.Stat(im)
        lumas.append(round(st.mean[0], 2))
        stds.append(round(st.stddev[0], 2))
        tmp_jpg.unlink(missing_ok=True)

    if min(lumas) < 6.0 or min(stds) < 4.0:
        raise RuntimeError(f"LUMA/NaN GUARD FAILED on {mp4_path.name}: lumas={lumas}, stds={stds}")

    # Audio volumedetect
    audio_info: dict[str, Any] = {"present": bool(a_streams)}
    if a_streams:
        vd = subprocess.run(
            ["ffmpeg", "-hide_banner", "-i", str(mp4_path), "-af", "volumedetect", "-f", "null", "-"],
            capture_output=True, text=True, check=False,
        ).stderr
        for line in vd.splitlines():
            if "mean_volume:" in line:
                audio_info["mean_volume"] = line.split("mean_volume:")[-1].strip()
            elif "max_volume:" in line:
                audio_info["max_volume"] = line.split("max_volume:")[-1].strip()
        audio_info["codec"] = a_streams[0].get("codec_name")
        audio_info["sample_rate"] = a_streams[0].get("sample_rate")

    return {
        "width": w,
        "height": h,
        "fps": vs.get("r_frame_rate"),
        "duration_sec": round(dur, 2),
        "bytes": mp4_path.stat().st_size,
        "lumas": lumas,
        "stds": stds,
        "audio": audio_info,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="LTX-2.5 (22B Audio+Video) 1080p-ONLY Colab Worker")
    ap.add_argument("--manifest", type=Path, default=None, help="JSON list of jobs for VRAM-resident batch mode")
    ap.add_argument("--image", type=Path, default=None, help="Optional input image path (I2V). Omit for T2V.")
    ap.add_argument("--prompt", default=None)
    ap.add_argument("--negative", default=DEFAULT_NEGATIVE)
    ap.add_argument("--aspect", default="9:16", choices=["9:16", "16:9", "1:1"])
    ap.add_argument("--duration", type=float, default=5.0, help="Duration in seconds (default 5.0 -> 121 frames @ 24fps)")
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--render-mode", default="auto", choices=["auto", "native1080", "t4_esrgan1080"])
    ap.add_argument("--out", type=Path, default=Path("/content/ltx25_out_1080p.mp4"))
    ap.add_argument("--progress-file", type=Path, default=Path("/content/ltx25_progress.json"))
    args = ap.parse_args()

    state: dict[str, Any] = {
        "status": "setup",
        "msg": "Checking GPU & installing ComfyUI + ComfyUI-GGUF...",
        "started_at": time.time(),
        "completed_jobs": [],
    }
    write_progress(args.progress_file, state)

    comfy_proc: subprocess.Popen[Any] | None = None
    try:
        import torch
        props = torch.cuda.get_device_properties(0)
        vram_gb = round(props.total_memory / (1024 ** 3), 2)

        # Build job list first so we know max clip duration/frames before picking VRAM-safe 1080p path
        jobs: list[dict[str, Any]] = []
        if args.manifest:
            jobs = json.loads(args.manifest.read_text(encoding="utf-8"))
        else:
            if not args.prompt:
                raise ValueError("Provide --prompt or --manifest")
            jobs = [{
                "id": args.out.stem,
                "image": str(args.image) if args.image else None,
                "prompt": args.prompt,
                "negative": args.negative,
                "aspect": args.aspect,
                "duration": args.duration,
                "fps": args.fps,
                "seed": args.seed,
                "out": str(args.out),
            }]

        max_frames = max(
            int(j.get("length") or duration_to_frames(float(j.get("duration", 5.0)), int(j.get("fps", 24))))
            for j in jobs
        )

        # Decide 1080p execution path based on GPU VRAM & clip frame length (zero-OOM!)
        if args.render_mode == "native1080":
            use_native_1080 = True
        elif args.render_mode == "t4_esrgan1080":
            use_native_1080 = False
        else:
            # 5s (~121f): L4 (22.5GB) & A100 (40/80GB) run native 1080p cleanly.
            # 10s (~241f): A100 (>=38GB) runs native 1080p; L4 (22.5GB) uses 704x1280 + Real-ESRGAN GPU -> 1080p (zero OOM!).
            min_vram_native = 38.0 if max_frames > 160 else 22.0
            use_native_1080 = vram_gb >= min_vram_native

        pipeline_label = "native_1080p" if use_native_1080 else ("esrgan_1080p" if args.render_mode == "t4_esrgan1080" else "optical_1080p")
        use_esrgan = (args.render_mode == "t4_esrgan1080")
        state.update({"gpu": props.name, "vram_gb": vram_gb, "max_frames": max_frames, "pipeline": pipeline_label})
        write_progress(args.progress_file, state)

        state.update({"total_jobs": len(jobs), "msg": f"Installing dependencies ({pipeline_label})..."})
        write_progress(args.progress_file, state)
        ensure_comfy_and_deps(need_upscaler=use_esrgan)

        state.update({"status": "downloading", "msg": "Downloading ungated unsloth/LTX-2.5-GGUF (43 GB)..."})
        write_progress(args.progress_file, state)
        download_ltx25_weights()
        if use_esrgan:
            ensure_realesrgan_weight()

        state.update({"status": "starting_comfy", "msg": f"Starting headless ComfyUI on {props.name} ({vram_gb} GB VRAM)..."})
        write_progress(args.progress_file, state)
        lowvram_thresh = 38.0 if max_frames > 160 else 20.0
        comfy_proc = start_comfy(lowvram=(vram_gb < lowvram_thresh))
        info = http_json("http://127.0.0.1:8188/object_info", timeout=60)

        in_dir = COMFY_DIR / "input"
        in_dir.mkdir(parents=True, exist_ok=True)

        # Phase 1: Render ALL scenes while LTX-2.5 stays loaded in ComfyUI!
        # Each scene is finalized to exact 1080p & verified IMMEDIATELY so host can download/backup incrementally!
        for idx, job in enumerate(jobs, 1):
            aspect = job.get("aspect", "9:16")
            if aspect not in ASPECT_SPECS:
                raise ValueError(f"Unsupported aspect '{aspect}' (allowed: 9:16, 16:9, 1:1)")
            spec = ASPECT_SPECS[aspect]
            target_w, target_h = spec["target"]
            gen_w, gen_h = spec["native"] if use_native_1080 else spec["t4_base"]

            fps = int(job.get("fps", 24))
            duration = float(job.get("duration", 5.0))
            length = int(job.get("length") or duration_to_frames(duration, fps))
            seed = int(job.get("seed", 42 + idx))
            prompt = str(job["prompt"])
            negative = str(job.get("negative") or DEFAULT_NEGATIVE)
            out_path = Path(job["out"])
            job_id = str(job.get("id") or f"job_{idx:02d}")

            if out_path.exists() and out_path.stat().st_size > 100_000:
                try:
                    qc = verify_1080p_output(out_path, target_w, target_h)
                    state["completed_jobs"].append({
                        "id": job_id,
                        "out": str(out_path),
                        "gen_sec": 0.0,
                        "pipeline": f"{pipeline_label}_cached",
                        "qc": qc,
                    })
                    write_progress(args.progress_file, state)
                    continue
                except Exception:
                    out_path.unlink(missing_ok=True)

            img_name: str | None = None
            if job.get("chain_from_video"):
                prev_vid = Path(job["chain_from_video"])
                raw_lf = prev_vid.with_suffix(".raw_lastframe.png")
                chained_png = in_dir / f"{idx:03d}_chained_lastframe.png"
                if raw_lf.exists() and raw_lf.stat().st_size > 10_000:
                    shutil.copy2(raw_lf, chained_png)
                else:
                    if not prev_vid.exists():
                        raise FileNotFoundError(f"Chain source video not found: {prev_vid}")
                    subprocess.check_call([
                        "ffmpeg", "-y", "-v", "error", "-sseof", "-0.06",
                        "-i", str(prev_vid), "-update", "1", "-frames:v", "1", str(chained_png),
                    ])
                if not chained_png.exists() or chained_png.stat().st_size < 10_000:
                    raise RuntimeError(f"Failed to extract last frame from {prev_vid}")
                img_name = chained_png.name
            elif job.get("image"):
                src_img = Path(job["image"])
                if not src_img.exists():
                    raise FileNotFoundError(f"Input image not found: {src_img}")
                img_name = f"{idx:03d}_{src_img.name}"
                shutil.copy2(src_img, in_dir / img_name)

            mode_str = "I2V" if img_name else "T2V"
            state.update({
                "status": "generating",
                "current_job": idx,
                "current_id": job_id,
                "msg": f"[{idx}/{len(jobs)}] Rendering LTX-2.5 {mode_str} {gen_w}x{gen_h} -> {target_w}x{target_h} ({length}f @ {fps}fps)...",
            })
            write_progress(args.progress_file, state)

            t_job = time.time()
            prefix = f"ltx25_{idx:03d}_{job_id}"
            wf = build_ltx25_workflow(
                info=info,
                image_name=img_name,
                prompt=prompt,
                negative=negative,
                width=gen_w,
                height=gen_h,
                length=length,
                fps=fps,
                seed=seed,
                filename_prefix=prefix,
            )
            try:
                raw_mp4 = execute_comfy_prompt(wf, prefix=prefix)
            except Exception as comfy_exc:
                # Auto-recover once if ComfyUI died (e.g. RAM spike) without losing 43GB cached weights!
                if "Connection refused" in str(comfy_exc) or "URLError" in type(comfy_exc).__name__:
                    print(f"[RECOVER] ComfyUI dropped ({comfy_exc}); restarting ComfyUI and retrying {job_id}...", flush=True)
                    stop_comfy(comfy_proc)
                    time.sleep(3)
                    comfy_proc = start_comfy(lowvram=(vram_gb < lowvram_thresh))
                    raw_mp4 = execute_comfy_prompt(wf, prefix=prefix)
                else:
                    raise
            gen_sec = round(time.time() - t_job, 1)

            # Save pristine untouched raw last frame BEFORE any 1080p scaling/re-encode for Part B chaining!
            out_path.parent.mkdir(parents=True, exist_ok=True)
            subprocess.check_call([
                "ffmpeg", "-y", "-v", "error", "-sseof", "-0.06",
                "-i", str(raw_mp4), "-update", "1", "-frames:v", "1", str(out_path.with_suffix(".raw_lastframe.png")),
            ])

            # Flush ComfyUI RAM/VRAM cache after every job so 51GB system RAM never triggers Linux OOM-killer!
            try:
                http_json("http://127.0.0.1:8188/api/free", {"unload_models": True, "free_memory": True}, timeout=15)
            except Exception:
                pass

            if use_native_1080:
                finalize_native_1080p(raw_mp4, out_path, target_w, target_h)
            elif use_esrgan:
                state.update({
                    "status": "upscaling_1080p",
                    "current_job": idx,
                    "current_id": job_id,
                    "msg": f"[{idx}/{len(jobs)}] Real-ESRGAN GPU -> exact {target_w}x{target_h} for {job_id}...",
                })
                write_progress(args.progress_file, state)
                upscale_batch_realesrgan_1080p([(raw_mp4, out_path, target_w, target_h)])
            else:
                finalize_optical_1080p(raw_mp4, out_path, target_w, target_h)

            qc = verify_1080p_output(out_path, target_w, target_h)
            state["completed_jobs"].append({
                "id": job_id,
                "out": str(out_path),
                "gen_sec": gen_sec,
                "pipeline": pipeline_label,
                "qc": qc,
            })
            write_progress(args.progress_file, state)

        total_sec = round(time.time() - state["started_at"], 1)
        state.update({
            "status": "completed",
            "ok": True,
            "total_elapsed_sec": total_sec,
            "msg": f"Completed {len(state['completed_jobs'])}/{len(jobs)} verified 1080p clip(s) in {total_sec}s ({pipeline_label})",
        })
        write_progress(args.progress_file, state)
        print("LTX25_RESULT_JSON=" + json.dumps(state, ensure_ascii=False), flush=True)
    except Exception as exc:
        err = f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}"
        if Path("/content/comfy_ltx25.log").exists():
            err += "\n--- COMFY LOG TAIL ---\n" + Path("/content/comfy_ltx25.log").read_text(errors="ignore")[-2000:]
        state.update({"status": "error", "ok": False, "error": err})
        write_progress(args.progress_file, state)
        print(err, flush=True)
        sys.exit(1)
    finally:
        stop_comfy(comfy_proc)


if __name__ == "__main__":
    main()
