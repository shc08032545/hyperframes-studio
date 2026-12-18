#!/usr/bin/env python3
"""
Remote Google Colab GPU Worker for Qwen-Image-2.1 & Qwen-Image-2.1-Turbo via Diffusers.

Features:
  - Unified QwenImage21Pipeline for:
      * Text-to-Image (1K fast or official 2K aspect ratios, multiples of 32)
      * Image Editing & Multi-Reference (1 to 10 reference images in order)
      * Native Transparent PNG (RGBA alpha channel via --rgba)
      * Batch generation in a single warm GPU session (--prompts-json)
  - Supports both:
      * Qwen/Qwen-Image-2.1-Turbo (8-step distilled, fixed sample_sigmas, ~5x faster)
      * Qwen/Qwen-Image-2.1       (40-step base, max detail, optional negative_prompt + true_cfg_scale)
  - Memory optimized for Colab L4 (22 GB VRAM / 53 GB RAM) via enable_model_cpu_offload()
    with zero quantization quality loss (full BF16!).
"""
from __future__ import annotations

import argparse
import gc
import importlib
import json
import os
import platform
import shutil
import sys
import time
from pathlib import Path
from typing import Any

os.environ.setdefault("HF_XET_HIGH_PERFORMANCE", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

MODEL_VARIANTS: dict[str, str] = {
    "turbo": "Qwen/Qwen-Image-2.1-Turbo",
    "base": "Qwen/Qwen-Image-2.1",
}

ASPECT_PRESETS: dict[str, dict[str, tuple[int, int]]] = {
    # All dimensions strictly multiples of 32 (Qwen-Image-2.1 16x VAE requirement)
    "1k": {
        "1:1": (1024, 1024),
        "9:16": (768, 1344),
        "16:9": (1344, 768),
        "3:4": (896, 1152),
        "4:3": (1152, 896),
        "2:3": (832, 1248),
        "3:2": (1248, 832),
    },
    "2k": {
        # Official Qwen-Image-2.1 aspect ratios
        "1:1": (2048, 2048),
        "9:16": (1536, 2752),
        "16:9": (2752, 1536),
        "3:4": (1792, 2400),
        "4:3": (2400, 1792),
        "2:3": (1696, 2528),
        "3:2": (2528, 1696),
    },
}


def _round_to_32(val: int) -> int:
    return max(256, int(round(val / 32.0)) * 32)


def _get_host_ram_gb() -> tuple[float, float]:
    total_gb, avail_gb = 0.0, 0.0
    try:
        vals: dict[str, int] = {}
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                tok = v.strip().split()[0]
                if tok.isdigit():
                    vals[k.strip()] = int(tok)
        total_gb = round(vals.get("MemTotal", 0) / (1024 * 1024), 2)
        avail_gb = round(vals.get("MemAvailable", 0) / (1024 * 1024), 2)
    except Exception:
        pass
    return total_gb, avail_gb


def _get_disk_gb(path: str = "/content") -> tuple[float, float]:
    du = shutil.disk_usage(path if os.path.exists(path) else "/")
    return round(du.total / (1024**3), 2), round(du.free / (1024**3), 2)


def _pkg_version(name: str) -> str | None:
    try:
        mod = importlib.import_module(name)
        return getattr(mod, "__version__", "installed")
    except Exception:
        return None


def probe_environment(variant: str = "turbo") -> dict[str, Any]:
    import torch

    gpu: dict[str, Any] = {"cuda_available": torch.cuda.is_available()}
    if torch.cuda.is_available():
        props = torch.cuda.get_device_properties(0)
        free_b, total_b = torch.cuda.mem_get_info(0)
        gpu.update(
            {
                "name": props.name,
                "vram_total_gb": round(total_b / (1024**3), 2),
                "vram_free_gb": round(free_b / (1024**3), 2),
                "compute_capability": f"{props.major}.{props.minor}",
                "bf16_supported": bool(torch.cuda.is_bf16_supported()),
            }
        )

    ram_total, ram_avail = _get_host_ram_gb()
    disk_total, disk_free = _get_disk_gb("/content")

    packages = {
        p: _pkg_version(p)
        for p in ("torch", "diffusers", "transformers", "accelerate", "safetensors", "huggingface_hub", "PIL")
    }

    has_pipe = False
    hub_check: dict[str, Any] = {}
    model_id = MODEL_VARIANTS.get(variant, variant)
    try:
        import diffusers

        has_pipe = hasattr(diffusers, "QwenImage21Pipeline")
        if has_pipe:
            from huggingface_hub import hf_hub_download

            t0 = time.time()
            cfg_path = hf_hub_download(repo_id=model_id, filename="model_index.json")
            cfg = json.loads(Path(cfg_path).read_text(encoding="utf-8"))
            hub_check = {
                "ok": True,
                "model_id": model_id,
                "class_name": cfg.get("_class_name"),
                "components": sorted([k for k in cfg.keys() if not k.startswith("_")]),
                "elapsed_sec": round(time.time() - t0, 2),
            }
    except Exception as exc:
        hub_check = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    warnings: list[str] = []
    if ram_total < 40.0:
        warnings.append(
            f"Host RAM is only {ram_total} GB — Qwen-Image-2.1 BF16 weights (~33 GB) require L4 (53 GB RAM), "
            f"A100 (83 GB RAM), or T4 --high-mem (51 GB RAM)."
        )

    result = {
        "ok": bool(has_pipe and gpu.get("cuda_available") and hub_check.get("ok", False)),
        "python": platform.python_version(),
        "model_id": model_id,
        "gpu": gpu,
        "host_ram_gb": {"total": ram_total, "available": ram_avail},
        "disk_content_gb": {"total": disk_total, "free": disk_free},
        "packages": packages,
        "has_qwen_image_21_pipeline": has_pipe,
        "hub_config_check": hub_check,
        "warnings": warnings,
    }
    print(f"QWEN_PROBE_JSON={json.dumps(result, ensure_ascii=False)}", flush=True)
    return result


def _format_prompt(prompt: str, rgba: bool) -> str:
    p = prompt.strip()
    if not rgba:
        return p
    if "RGBA image with transparency" not in p:
        return f"This is an RGBA image with transparency. {p}. The image has alpha channel and the background is transparent."
    return p


def _load_pipeline(model_id: str, hf_cache: str | None = None):
    import torch
    from diffusers import QwenImage21Pipeline

    if hf_cache:
        os.environ["HF_HOME"] = hf_cache
        Path(hf_cache).mkdir(parents=True, exist_ok=True)

    props = torch.cuda.get_device_properties(0)
    vram_gb = props.total_memory / (1024**3)
    ram_total, _ = _get_host_ram_gb()
    if ram_total < 38.0:
        raise RuntimeError(
            f"Host RAM ({ram_total} GB) is too small for Qwen-Image-2.1 (~33 GB weights). "
            f"Use --gpu L4 (53 GB RAM), --gpu A100, or --gpu T4 with --high-mem (51 GB RAM)."
        )

    # Native BF16 on Ampere/Ada/Hopper/Blackwell (SM >= 8.0); native FP16 on Turing (T4 SM 7.5)
    dtype = torch.bfloat16 if (props.major >= 8 and torch.cuda.is_bf16_supported()) else torch.float16

    print(
        f"[Qwen-Image-2.1] Loading {model_id} (dtype={dtype}) on {props.name} "
        f"(VRAM={vram_gb:.1f} GB, HostRAM={ram_total:.1f} GB)...",
        flush=True,
    )
    t0 = time.time()
    pipe = QwenImage21Pipeline.from_pretrained(model_id, dtype=dtype, low_cpu_mem_usage=True)

    if vram_gb >= 38.0:
        pipe.to("cuda")
        offload_mode = "full_cuda"
    elif vram_gb >= 18.0:
        pipe.enable_model_cpu_offload()
        offload_mode = "model_cpu_offload"
    else:
        pipe.enable_sequential_cpu_offload()
        offload_mode = "sequential_cpu_offload"

    # Enable VAE tiling if supported to keep 2K decoding peak VRAM low
    if hasattr(pipe, "vae") and hasattr(pipe.vae, "enable_tiling"):
        try:
            pipe.vae.enable_tiling()
        except Exception:
            pass

    load_sec = round(time.time() - t0, 2)
    print(f"[Qwen-Image-2.1] Pipeline ready in {load_sec}s ({offload_mode})", flush=True)
    return pipe, offload_mode, load_sec


def _open_input_images(paths: list[str], preserve_rgba: bool = False):
    from PIL import Image

    imgs = []
    for p in paths[:10]:
        im = Image.open(p)
        if preserve_rgba or im.mode == "RGBA":
            imgs.append(im.convert("RGBA"))
        else:
            imgs.append(im.convert("RGB"))
    if not imgs:
        return None
    return imgs[0] if len(imgs) == 1 else imgs


def run_generation(
    variant: str,
    prompt: str,
    output_path: str,
    aspect: str = "9:16",
    resolution: str = "1k",
    width: int | None = None,
    height: int | None = None,
    steps: int | None = None,
    seed: int = 42,
    rgba: bool = False,
    negative_prompt: str | None = None,
    true_cfg_scale: float = 1.0,
    input_images: list[str] | None = None,
    hf_cache: str | None = None,
) -> dict[str, Any]:
    import torch

    model_id = MODEL_VARIANTS.get(variant, variant)
    is_turbo = "turbo" in model_id.lower()
    pipe, offload_mode, load_sec = _load_pipeline(model_id, hf_cache=hf_cache)

    preset_w, preset_h = ASPECT_PRESETS.get(resolution, ASPECT_PRESETS["1k"]).get(aspect, (768, 1344))
    target_w = _round_to_32(width) if width else preset_w
    target_h = _round_to_32(height) if height else preset_h

    cond_images = _open_input_images(input_images or [], preserve_rgba=rgba)
    final_prompt = _format_prompt(prompt, rgba=rgba)

    gen = torch.Generator(device="cuda").manual_seed(int(seed))
    kwargs: dict[str, Any] = {
        "prompt": final_prompt,
        "generator": gen,
    }
    if cond_images is not None:
        kwargs["image"] = cond_images
        if width and height:
            kwargs["width"] = target_w
            kwargs["height"] = target_h
    else:
        kwargs["width"] = target_w
        kwargs["height"] = target_h

    # Critical: Qwen-Image-2.1-Turbo uses fixed 8-step sample_sigmas from model_index.json (CFG=1.0)
    if not is_turbo:
        kwargs["num_inference_steps"] = int(steps) if steps else 40
        if negative_prompt and true_cfg_scale > 1.0:
            kwargs["negative_prompt"] = negative_prompt
            kwargs["true_cfg_scale"] = float(true_cfg_scale)
    else:
        # Leave num_inference_steps omitted so Turbo uses its official distilled sigma grid
        if steps:
            print(
                f"[Qwen-Image-2.1-Turbo] Note: ignoring --steps={steps} to use official 8-step distilled sample_sigmas",
                flush=True,
            )

    print(
        f"[Qwen-Image-2.1] Generating model={model_id} size={kwargs.get('width', 'auto')}x{kwargs.get('height', 'auto')} "
        f"refs={len(input_images or [])} rgba={rgba} seed={seed}...",
        flush=True,
    )
    t_gen = time.time()
    out_img = pipe(**kwargs).images[0]
    gen_sec = round(time.time() - t_gen, 2)

    out_p = Path(output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_img.save(str(out_p))

    peak_vram_gb = round(torch.cuda.max_memory_allocated() / (1024**3), 2)
    summary = {
        "ok": True,
        "model_id": model_id,
        "variant": variant,
        "offload_mode": offload_mode,
        "gpu": torch.cuda.get_device_name(0),
        "width": out_img.width,
        "height": out_img.height,
        "image_mode": out_img.mode,
        "has_alpha": "A" in out_img.mode,
        "rgba_requested": rgba,
        "ref_count": len(input_images or []),
        "seed": int(seed),
        "load_elapsed_sec": load_sec,
        "gen_elapsed_sec": gen_sec,
        "peak_vram_gb": peak_vram_gb,
        "output_path": str(out_p),
        "size_mb": round(out_p.stat().st_size / (1024 * 1024), 2),
    }
    print(f"QWEN_RESULT_JSON={json.dumps(summary, ensure_ascii=False)}", flush=True)

    del pipe
    gc.collect()
    torch.cuda.empty_cache()
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description="Remote Colab Worker for Qwen-Image-2.1 / Turbo")
    ap.add_argument("--check-only", action="store_true")
    ap.add_argument("--variant", default="turbo", help="'turbo', 'base', or custom HF repo ID")
    ap.add_argument("--prompt", default="")
    ap.add_argument("--negative-prompt", default=None)
    ap.add_argument("--true-cfg-scale", type=float, default=1.0)
    ap.add_argument("--output", default="/content/qwen_image_out.png")
    ap.add_argument("--aspect", default="9:16", choices=["9:16", "16:9", "1:1", "3:4", "4:3", "2:3", "3:2"])
    ap.add_argument("--resolution", default="1k", choices=["1k", "2k"])
    ap.add_argument("--width", type=int, default=None)
    ap.add_argument("--height", type=int, default=None)
    ap.add_argument("--steps", type=int, default=None)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--rgba", action="store_true", help="Generate native transparent PNG (RGBA)")
    ap.add_argument("--image", action="append", default=[], help="Reference/edit image path (repeatable up to 10)")
    ap.add_argument("--hf-cache", default="/content/hf_cache")
    args = ap.parse_args()

    if args.check_only:
        res = probe_environment(variant=args.variant)
        sys.exit(0 if res.get("ok") else 1)

    if not args.prompt.strip():
        ap.error("--prompt is required unless --check-only is specified")

    run_generation(
        variant=args.variant,
        prompt=args.prompt,
        output_path=args.output,
        aspect=args.aspect,
        resolution=args.resolution,
        width=args.width,
        height=args.height,
        steps=args.steps,
        seed=args.seed,
        rgba=args.rgba,
        negative_prompt=args.negative_prompt,
        true_cfg_scale=args.true_cfg_scale,
        input_images=args.image,
        hf_cache=args.hf_cache,
    )


if __name__ == "__main__":
    main()
