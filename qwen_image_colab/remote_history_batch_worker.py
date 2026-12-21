#!/usr/bin/env python3
"""
Detached Google Colab GPU Batch Worker for History 20-Scene Pipeline (Qwen-Image-2.1-Turbo).

Runs completely inside Colab (via nohup) so transient websocket disconnects NEVER interrupt generation.
Writes atomic progress JSON to --progress-file after every image.

Stages:
  - assets_thumb : Generates Step 1 (16 Assets) + Step 2 (1 Thumbnail referencing Step 1 assets)
  - scenes       : Generates Step 3 (20 Storyboard Sheets referencing Step 1 assets in /content/out_ep2)
  - all          : Runs both sequentially in one loaded pipeline
"""
from __future__ import annotations

import argparse
import gc
import json
import os
import sys
import time
import traceback
from pathlib import Path
from typing import Any

os.environ.setdefault("HF_XET_HIGH_PERFORMANCE", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

MODEL_ID_MAP = {
    "turbo": "Qwen/Qwen-Image-2.1-Turbo",
    "base": "Qwen/Qwen-Image-2.1",
}

DIMS_1K = {
    "16:9": (1344, 768),
    "9:16": (768, 1344),
    "1:1": (1024, 1024),
    "3:4": (896, 1152),
    "4:3": (1152, 896),
}


def write_progress(path: Path, data: dict[str, Any]) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def get_host_ram_gb() -> float:
    try:
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("MemTotal:"):
                return round(int(line.split()[1]) / (1024 * 1024), 2)
    except Exception:
        pass
    return 0.0


def load_pipeline(variant: str, hf_cache: str):
    import torch
    from diffusers import QwenImage21Pipeline

    os.environ["HF_HOME"] = hf_cache
    Path(hf_cache).mkdir(parents=True, exist_ok=True)
    model_id = MODEL_ID_MAP.get(variant, variant)

    props = torch.cuda.get_device_properties(0)
    vram_gb = props.total_memory / (1024**3)
    ram_gb = get_host_ram_gb()
    if ram_gb < 38.0:
        raise RuntimeError(f"Host RAM {ram_gb}GB too small for Qwen-Image-2.1 (need >=40GB: L4 / A100 / T4 --high-mem)")

    dtype = torch.bfloat16 if (props.major >= 8 and torch.cuda.is_bf16_supported()) else torch.float16
    print(f"[BATCH] Loading {model_id} ({dtype}) on {props.name} (VRAM={vram_gb:.1f}GB, RAM={ram_gb:.1f}GB)...", flush=True)
    t0 = time.time()
    pipe = QwenImage21Pipeline.from_pretrained(model_id, dtype=dtype, low_cpu_mem_usage=True)
    if vram_gb >= 38.0:
        pipe.to("cuda")
        mode = "full_cuda"
    elif vram_gb >= 18.0:
        pipe.enable_model_cpu_offload()
        mode = "model_cpu_offload"
    else:
        pipe.enable_sequential_cpu_offload()
        mode = "sequential_cpu_offload"
    if hasattr(pipe, "vae") and hasattr(pipe.vae, "enable_tiling"):
        try:
            pipe.vae.enable_tiling()
        except Exception:
            pass
    sec = round(time.time() - t0, 2)
    print(f"[BATCH] Pipeline ready in {sec}s ({mode})", flush=True)
    return pipe, model_id, mode, sec, props.name


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, default=Path("/content/out_ep2"))
    ap.add_argument("--progress-file", type=Path, default=Path("/content/batch_progress.json"))
    ap.add_argument("--stage", default="all", choices=["assets_thumb", "scenes", "all"])
    ap.add_argument("--variant", default="turbo")
    ap.add_argument("--hf-cache", default="/content/hf_cache")
    ap.add_argument("--seed", type=int, default=1258)
    args = ap.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))

    # Map tag -> saved PNG path
    tag_to_file: dict[str, Path] = {}
    for a in manifest["assets"]:
        tag_to_file[a["tag"]] = args.out_dir / a["filename"]

    jobs: list[dict[str, Any]] = []
    if args.stage in ("assets_thumb", "all"):
        for a in manifest["assets"]:
            jobs.append({"kind": "asset", **a, "refs": []})
        if manifest.get("thumbnail"):
            jobs.append({"kind": "thumbnail", **manifest["thumbnail"]})
    if args.stage in ("scenes", "all"):
        for s in manifest["scenes"]:
            jobs.append({"kind": "scene", **s})

    total = len(jobs)
    state: dict[str, Any] = {
        "status": "loading_model",
        "stage": args.stage,
        "variant": args.variant,
        "done": 0,
        "total": total,
        "current": None,
        "completed_files": [],
        "failed": [],
        "started_at": time.time(),
        "updated_at": time.time(),
    }
    write_progress(args.progress_file, state)

    try:
        import torch
        from PIL import Image

        pipe, model_id, offload_mode, load_sec, gpu_name = load_pipeline(args.variant, args.hf_cache)
        is_turbo = "turbo" in model_id.lower()
        state.update(
            {
                "status": "running",
                "gpu": gpu_name,
                "offload_mode": offload_mode,
                "model_load_sec": load_sec,
                "updated_at": time.time(),
            }
        )
        write_progress(args.progress_file, state)

        for idx, job in enumerate(jobs, 1):
            fname = job["filename"]
            out_path = args.out_dir / fname
            state["current"] = f"[{idx}/{total}] {fname}"
            state["updated_at"] = time.time()
            write_progress(args.progress_file, state)

            if out_path.exists() and out_path.stat().st_size > 10_000:
                print(f"[SKIP] Already exists: {fname}", flush=True)
                state["completed_files"].append({"filename": fname, "kind": job["kind"], "skipped": True})
                state["done"] = idx
                state["updated_at"] = time.time()
                write_progress(args.progress_file, state)
                continue

            w, h = DIMS_1K.get(job.get("aspect", "9:16"), (768, 1344))
            ref_tags = job.get("refs") or []
            max_refs = 4 if torch.cuda.get_device_properties(0).total_memory < 18 * (1024**3) else 10
            ref_imgs = []
            ref_legend_parts = []
            for r_idx, tag in enumerate(ref_tags[:max_refs], 1):
                rp = tag_to_file.get(tag)
                if rp and rp.exists():
                    ref_imgs.append(Image.open(rp).convert("RGB"))
                    ref_legend_parts.append(f"Image {r_idx} is [{tag}]")

            prompt = job["prompt"]
            if ref_legend_parts:
                prompt = f"Reference mapping ({', '.join(ref_legend_parts)}). Strictly preserve the exact appearance, costume, architecture, and props from these reference images.\n\n{prompt}"

            t0 = time.time()
            try:
                gen = torch.Generator(device="cuda").manual_seed(args.seed + idx)
                call_kw: dict[str, Any] = {
                    "prompt": prompt,
                    "width": w,
                    "height": h,
                    "generator": gen,
                }
                if ref_imgs:
                    call_kw["image"] = ref_imgs[0] if len(ref_imgs) == 1 else ref_imgs
                if not is_turbo:
                    call_kw["num_inference_steps"] = 35

                img = pipe(**call_kw).images[0]
                img.save(str(out_path))
                elapsed = round(time.time() - t0, 2)
                size_mb = round(out_path.stat().st_size / (1024 * 1024), 2)
                print(
                    f"[OK {idx}/{total}] {fname} ({img.width}x{img.height}, {size_mb}MB, refs={len(ref_imgs)}, {elapsed}s)",
                    flush=True,
                )
                state["completed_files"].append(
                    {
                        "filename": fname,
                        "kind": job["kind"],
                        "width": img.width,
                        "height": img.height,
                        "size_mb": size_mb,
                        "refs": ref_tags,
                        "elapsed_sec": elapsed,
                    }
                )
            except Exception as exc:
                err_msg = f"{type(exc).__name__}: {exc}"
                print(f"[ERR {idx}/{total}] {fname}: {err_msg}", flush=True)
                traceback.print_exc()
                state["failed"].append({"filename": fname, "kind": job["kind"], "error": err_msg})

            state["done"] = idx
            state["updated_at"] = time.time()
            write_progress(args.progress_file, state)
            gc.collect()
            torch.cuda.empty_cache()

        state["status"] = "completed"
        state["current"] = None
        state["total_elapsed_sec"] = round(time.time() - state["started_at"], 2)
        state["updated_at"] = time.time()
        write_progress(args.progress_file, state)
        print(f"[BATCH DONE] {len(state['completed_files'])}/{total} succeeded, {len(state['failed'])} failed in {state['total_elapsed_sec']}s", flush=True)
    except Exception as exc:
        state["status"] = "error"
        state["error"] = f"{type(exc).__name__}: {exc}"
        state["traceback"] = traceback.format_exc()
        state["updated_at"] = time.time()
        write_progress(args.progress_file, state)
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
