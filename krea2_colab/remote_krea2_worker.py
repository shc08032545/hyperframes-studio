#!/usr/bin/env python3
"""
Remote Google Colab GPU Worker for Krea 2 (FP8) + Krea-2-Realism-LoRA via Headless ComfyUI.

Uses 100% ungated official/community weights:
  - Comfy-Org/Krea-2:
      * diffusion_models/krea2_turbo_fp8_scaled.safetensors (10-step fast photorealistic)
      * diffusion_models/krea2_raw_fp8_scaled.safetensors   (30-step base photorealistic)
      * text_encoders/qwen3vl_4b_fp8_scaled.safetensors
      * vae/qwen_image_vae.safetensors
  - gokaygokay/Krea-2-Realism-LoRA:
      * krea2_realism_lora.safetensors (candid 35mm film realism)

Supports single-prompt generation or batch JSON manifest execution in a single warm ComfyUI process.
"""
from __future__ import annotations

import argparse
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

ASPECT_SIZES: dict[str, tuple[int, int]] = {
    "9:16": (768, 1344),
    "16:9": (1344, 768),
    "1:1": (1024, 1024),
    "3:4": (896, 1152),
    "4:3": (1152, 896),
}


def write_progress(path: Path | None, payload: dict[str, Any]) -> None:
    if not path:
        return
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def http_json(url: str, payload: dict[str, Any] | None = None, timeout: int = 60) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if data else {}
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def ensure_comfyui() -> None:
    if not COMFY_DIR.exists():
        subprocess.check_call(["git", "clone", "--depth", "1", "https://github.com/Comfy-Org/ComfyUI.git", str(COMFY_DIR)])
    marker = COMFY_DIR / ".deps_installed_krea2"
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
        req_f = Path("/content/comfy_reqs_notorch.txt")
        req_f.write_text("\n".join(filtered) + "\n", encoding="utf-8")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "-r", str(req_f)])
        marker.write_text("ok", encoding="utf-8")


def dl_model(repo: str, remote_file: str, dest_rel: str) -> Path:
    from huggingface_hub import hf_hub_download

    dest = COMFY_DIR / "models" / dest_rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 1_000_000:
        return dest
    cached = hf_hub_download(repo_id=repo, filename=remote_file)
    if dest.exists() or dest.is_symlink():
        dest.unlink()
    os.symlink(cached, dest)
    return dest


def start_comfy_server() -> subprocess.Popen[Any]:
    # Reuse already running ComfyUI if alive
    try:
        http_json("http://127.0.0.1:8188/system_stats", timeout=3)
        return None  # type: ignore[return-value]
    except Exception:
        pass

    logf = open("/content/comfy_krea2.log", "w")
    proc = subprocess.Popen(
        [sys.executable, str(COMFY_DIR / "main.py"), "--listen", "127.0.0.1", "--port", "8188", "--disable-auto-launch"],
        cwd=str(COMFY_DIR),
        stdout=logf,
        stderr=subprocess.STDOUT,
    )
    for _ in range(90):
        time.sleep(2)
        try:
            http_json("http://127.0.0.1:8188/system_stats", timeout=5)
            return proc
        except Exception:
            if proc.poll() is not None:
                err = Path("/content/comfy_krea2.log").read_text(errors="ignore")[-2000:]
                raise RuntimeError(f"ComfyUI crashed on startup:\n{err}")
    raise TimeoutError("ComfyUI server failed to start within 180s")


def queue_and_wait(workflow: dict[str, Any], label: str, timeout: int = 600) -> tuple[Path, float]:
    t0 = time.time()
    res = http_json("http://127.0.0.1:8188/prompt", {"prompt": workflow})
    pid = res["prompt_id"]
    while time.time() - t0 < timeout:
        time.sleep(2)
        hist = http_json(f"http://127.0.0.1:8188/history/{pid}")
        if pid in hist:
            entry = hist[pid]
            status = entry.get("status", {})
            if status.get("status_str") == "error":
                raise RuntimeError(f"ComfyUI error on {label}: {json.dumps(status)[:600]}")
            for _, node_out in entry.get("outputs", {}).items():
                imgs = node_out.get("images") or []
                if imgs:
                    fn = imgs[0]["filename"]
                    sub = imgs[0].get("subfolder", "")
                    src = COMFY_DIR / "output" / sub / fn if sub else COMFY_DIR / "output" / fn
                    return src, round(time.time() - t0, 2)
    raise TimeoutError(f"Timeout waiting for {label}")


def build_krea2_workflow(
    prompt: str,
    negative: str,
    unet_name: str,
    clip_type: str,
    width: int,
    height: int,
    steps: int,
    cfg: float,
    seed: int,
    realism_strength: float,
    prefix: str,
) -> dict[str, Any]:
    wf: dict[str, Any] = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": unet_name, "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen3vl_4b_fp8_scaled.safetensors", "type": clip_type, "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "qwen_image_vae.safetensors"}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": prompt}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": negative}},
        "7": {"class_type": "EmptySD3LatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
    }
    model_ref: list[Any] = ["1", 0]
    if realism_strength > 0.0:
        wf["4"] = {
            "class_type": "LoraLoaderModelOnly",
            "inputs": {
                "model": ["1", 0],
                "lora_name": "krea2_realism_lora.safetensors",
                "strength_model": float(realism_strength),
            },
        }
        model_ref = ["4", 0]
    wf["8"] = {
        "class_type": "KSampler",
        "inputs": {
            "model": model_ref,
            "positive": ["5", 0],
            "negative": ["6", 0],
            "latent_image": ["7", 0],
            "seed": int(seed),
            "steps": int(steps),
            "cfg": float(cfg),
            "sampler_name": "euler",
            "scheduler": "simple",
            "denoise": 1.0,
        },
    }
    wf["9"] = {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}}
    wf["10"] = {"class_type": "SaveImage", "inputs": {"images": ["9", 0], "filename_prefix": prefix}}
    return wf


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompt", default=None)
    ap.add_argument("--negative", default="")
    ap.add_argument("--manifest", type=Path, default=None, help="Optional JSON list of jobs [{filename, prompt, aspect, seed}]")
    ap.add_argument("--out-dir", type=Path, default=Path("/content/krea2_out"))
    ap.add_argument("--out-name", default="output.png")
    ap.add_argument("--variant", default="turbo", choices=["turbo", "raw"])
    ap.add_argument("--aspect", default="9:16", choices=list(ASPECT_SIZES.keys()))
    ap.add_argument("--width", type=int, default=0)
    ap.add_argument("--height", type=int, default=0)
    ap.add_argument("--steps", type=int, default=0)
    ap.add_argument("--cfg", type=float, default=0.0)
    ap.add_argument("--realism-strength", type=float, default=0.85)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--progress-file", type=Path, default=Path("/content/krea2_progress.json"))
    args = ap.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    jobs: list[dict[str, Any]] = []
    if args.manifest:
        jobs = json.loads(args.manifest.read_text(encoding="utf-8"))
    elif args.prompt:
        jobs = [{"filename": args.out_name, "prompt": args.prompt, "negative": args.negative, "aspect": args.aspect, "seed": args.seed}]
    else:
        raise ValueError("Provide --prompt or --manifest")

    unet_file = "krea2_turbo_fp8_scaled.safetensors" if args.variant == "turbo" else "krea2_raw_fp8_scaled.safetensors"
    default_steps = 10 if args.variant == "turbo" else 30
    default_cfg = 1.0 if args.variant == "turbo" else 4.0
    steps = args.steps if args.steps > 0 else default_steps
    cfg = args.cfg if args.cfg > 0 else default_cfg

    state: dict[str, Any] = {
        "status": "setup",
        "variant": args.variant,
        "realism_strength": args.realism_strength,
        "done": 0,
        "total": len(jobs),
        "current": "Installing ComfyUI & downloading Krea 2 FP8 + Realism LoRA...",
        "completed_files": [],
        "failed": [],
        "started_at": time.time(),
    }
    write_progress(args.progress_file, state)

    comfy_proc = None
    try:
        ensure_comfyui()
        state["status"] = "downloading"
        state["current"] = f"Downloading Comfy-Org/Krea-2 ({unet_file}) + gokaygokay/Krea-2-Realism-LoRA..."
        write_progress(args.progress_file, state)

        dl_model("Comfy-Org/Krea-2", f"diffusion_models/{unet_file}", f"diffusion_models/{unet_file}")
        dl_model("Comfy-Org/Krea-2", "text_encoders/qwen3vl_4b_fp8_scaled.safetensors", "text_encoders/qwen3vl_4b_fp8_scaled.safetensors")
        dl_model("Comfy-Org/Krea-2", "vae/qwen_image_vae.safetensors", "vae/qwen_image_vae.safetensors")
        if args.realism_strength > 0.0:
            dl_model("gokaygokay/Krea-2-Realism-LoRA", "krea2_realism_lora.safetensors", "loras/krea2_realism_lora.safetensors")

        state["current"] = "Starting headless ComfyUI..."
        write_progress(args.progress_file, state)
        comfy_proc = start_comfy_server()

        clip_info = http_json("http://127.0.0.1:8188/object_info/CLIPLoader")
        clip_types = clip_info["CLIPLoader"]["input"]["required"]["type"][0]
        clip_type = "krea2" if "krea2" in clip_types else "qwen_image"

        state["status"] = "running"
        write_progress(args.progress_file, state)

        for idx, job in enumerate(jobs, 1):
            fn = job["filename"]
            dst = args.out_dir / fn
            if dst.exists() and dst.stat().st_size > 20_000:
                state["completed_files"].append({"filename": fn, "elapsed_sec": 0.0, "skipped": True})
                state["done"] = len(state["completed_files"])
                write_progress(args.progress_file, state)
                continue

            aspect = job.get("aspect") or args.aspect
            w, h = ASPECT_SIZES.get(aspect, (768, 1344))
            if job.get("width") and job.get("height"):
                w, h = int(job["width"]), int(job["height"])
            elif args.width > 0 and args.height > 0:
                w, h = args.width, args.height
            seed = int(job.get("seed", args.seed + idx - 1))
            neg = job.get("negative", args.negative)

            state["current"] = f"[{idx}/{len(jobs)}] {fn}"
            write_progress(args.progress_file, state)

            try:
                wf = build_krea2_workflow(
                    prompt=job["prompt"],
                    negative=neg,
                    unet_name=unet_file,
                    clip_type=clip_type,
                    width=w,
                    height=h,
                    steps=steps,
                    cfg=cfg,
                    seed=seed,
                    realism_strength=args.realism_strength,
                    prefix=f"krea2_{idx:02d}",
                )
                src, dt = queue_and_wait(wf, fn)
                shutil.copy2(src, dst)
                print(f"[DONE {idx}/{len(jobs)}] {fn} ({dt}s, {dst.stat().st_size/1e6:.2f} MB)", flush=True)
                state["completed_files"].append({"filename": fn, "elapsed_sec": dt, "bytes": dst.stat().st_size, "size": f"{w}x{h}"})
                state["done"] = len(state["completed_files"])
                write_progress(args.progress_file, state)
            except Exception as exc:
                print(f"[ERR] {fn}: {exc}", flush=True)
                state["failed"].append({"filename": fn, "error": str(exc)})
                write_progress(args.progress_file, state)

        state["status"] = "completed"
        state["current"] = "done"
        state["finished_at"] = time.time()
        write_progress(args.progress_file, state)
        print(f"KREA2_RESULT_JSON={json.dumps(state, ensure_ascii=False)}", flush=True)
    except Exception as exc:
        state["status"] = "error"
        state["error"] = f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}"
        write_progress(args.progress_file, state)
        print(state["error"], flush=True)
        sys.exit(1)
    finally:
        if comfy_proc is not None:
            comfy_proc.terminate()


if __name__ == "__main__":
    main()
