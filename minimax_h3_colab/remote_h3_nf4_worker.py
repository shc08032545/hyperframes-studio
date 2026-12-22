#!/usr/bin/env python3
"""
Remote Google Colab GPU Worker for MiniMax-H3-NF4 (DiffSynth-Studio) — Video (24fps) + Stereo Audio (32kHz).

Uses 100% ungated 4-bit NF4 weights from `DiffSynth-Studio/MiniMax-H3-NF4`:
  - minimax-h3-fl2va-nf4.safetensors (17.16 GB) / minimax-h3-fl2va-pruned-nf4.safetensors (10.48 GB)
  - minimax-h3-ref2va-nf4.safetensors (17.16 GB) / minimax-h3-ref2va-pruned-nf4.safetensors (10.48 GB)
  - minimax-h3-text-encoder-nf4.safetensors (15.32 GB)
  - video_vae_nf4.safetensors (1.61 GB) + audio_vae_nf4.safetensors (0.28 GB)
  - processor from MiniMaxAI/MiniMax-H3 (Hugging Face, ungated)

Runs smoothly on Colab NVIDIA L4 (22 GB VRAM / 53 GB RAM), T4 High-RAM (15 GB VRAM / 51 GB RAM), and A100!
"""
from __future__ import annotations

import argparse
import gc
import json
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path
from typing import Any

os.environ.setdefault("DIFFSYNTH_DOWNLOAD_SOURCE", "huggingface")
os.environ.setdefault("HF_XET_HIGH_PERFORMANCE", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")

DIFFSYNTH_REPO = Path("/content/DiffSynth-Studio")
NF4_REPO = "DiffSynth-Studio/MiniMax-H3-NF4"
PROC_REPO = "MiniMaxAI/MiniMax-H3"

ASPECT_PRESETS: dict[str, dict[str, tuple[int, int]]] = {
    "fast": {
        "9:16": (480, 832),
        "16:9": (832, 480),
        "1:1": (640, 640),
        "3:4": (544, 704),
        "4:3": (704, 544),
    },
    "hd": {
        "9:16": (544, 960),
        "16:9": (960, 544),
        "1:1": (768, 768),
        "3:4": (576, 768),
        "4:3": (768, 576),
    },
}


def write_progress(path: Path | None, payload: dict[str, Any]) -> None:
    if not path:
        return
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def align_frame_count(duration_sec: float) -> int:
    # MiniMax-H3 24fps VAE snaps up to 17*n + 5 (124 = 5.17s, 141 = 5.88s, ..., 243 = 10.13s, 362 = 15.08s)
    clamped = max(5.0, min(15.0, float(duration_sec)))
    cur = max(124, int(round(clamped * 24)))
    while cur % 17 != 5:
        cur += 1
    return min(362, cur)


def ensure_diffsynth() -> None:
    if not DIFFSYNTH_REPO.exists():
        subprocess.check_call(["git", "clone", "--depth", "1", "https://github.com/modelscope/DiffSynth-Studio.git", str(DIFFSYNTH_REPO)])
    marker = DIFFSYNTH_REPO / ".deps_installed_h3_nf4"
    if not marker.exists():
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "--no-deps", "-e", str(DIFFSYNTH_REPO)])
        subprocess.check_call([
            sys.executable, "-m", "pip", "install", "-q",
            "bitsandbytes", "einops", "ftfy", "sentencepiece", "protobuf",
            "av", "soundfile", "imageio[ffmpeg]", "modelscope", "safetensors",
            "accelerate", "transformers", "huggingface_hub",
        ])
        marker.write_text("ok", encoding="utf-8")
    if str(DIFFSYNTH_REPO) not in sys.path:
        sys.path.insert(0, str(DIFFSYNTH_REPO))


def prepare_processor_dir() -> str:
    """Download lightweight tokenizer/processor files from Hugging Face MiniMaxAI/MiniMax-H3 (no 124GB weights!)."""
    from huggingface_hub import snapshot_download

    proc_dir = Path("/content/h3_processor")
    if (proc_dir / "tokenizer_config.json").exists() or (proc_dir / "preprocessor_config.json").exists():
        return str(proc_dir)
    proc_dir.mkdir(parents=True, exist_ok=True)
    snap = snapshot_download(
        repo_id=PROC_REPO,
        allow_patterns=["processor/*", "tokenizer/*"],
    )
    # Merge processor/ and tokenizer/ into a flat directory for AutoProcessor
    for sub in ("tokenizer", "processor"):
        sdir = Path(snap) / sub
        if sdir.exists():
            for fp in sdir.iterdir():
                if fp.is_file():
                    dst = proc_dir / fp.name
                    if not dst.exists():
                        os.symlink(fp, dst)
    return str(proc_dir)


def main() -> None:
    ap = argparse.ArgumentParser(description="MiniMax-H3-NF4 (DiffSynth-Studio) Worker — 24fps + 32kHz Stereo Audio")
    ap.add_argument("--workflow", default="t2va", choices=["t2va", "fl2va", "ref2va"])
    ap.add_argument("--prompt", default="")
    ap.add_argument("--first-image", default=None)
    ap.add_argument("--last-image", default=None)
    ap.add_argument("--ref-image", action="append", default=[])
    ap.add_argument("--aspect", default="9:16", choices=["9:16", "16:9", "1:1", "3:4", "4:3"])
    ap.add_argument("--quality", default="fast", choices=["fast", "hd"])
    ap.add_argument("--duration", type=float, default=5.0)
    ap.add_argument("--steps", type=int, default=25)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--pruned", action="store_true", help="Use pruned 20B NF4 DiT (10.48 GB instead of 17.16 GB)")
    ap.add_argument("--output", type=Path, default=Path("/content/h3_nf4_out.mp4"))
    ap.add_argument("--progress-file", type=Path, default=Path("/content/h3_nf4_progress.json"))
    ap.add_argument("--check-only", action="store_true")
    args = ap.parse_args()

    state: dict[str, Any] = {
        "status": "setup",
        "workflow": args.workflow,
        "pruned": bool(args.pruned),
        "msg": "Installing DiffSynth-Studio & bitsandbytes...",
        "started_at": time.time(),
    }
    write_progress(args.progress_file, state)

    try:
        ensure_diffsynth()
        import torch
        import bitsandbytes
        from PIL import Image
        from diffsynth.pipelines.minimax_h3_audio_video import MiniMaxH3Pipeline, ModelConfig
        from diffsynth.utils.data.audio_video import write_video_audio

        props = torch.cuda.get_device_properties(0)
        vram_gb = round(props.total_memory / (1024 ** 3), 2)
        if props.major < 8:
            print("[WARN] GPU SM < 8.0 (e.g. T4) lacks native BF16 tensor cores; MiniMax-H3 overflows FP16 -> forcing BF16 emulation (slower) or use L4/A100!", flush=True)
        dtype = torch.bfloat16
        state.update({"gpu": props.name, "vram_gb": vram_gb, "dtype": str(dtype), "bitsandbytes": bitsandbytes.__version__})

        if args.check_only:
            proc_dir = prepare_processor_dir()
            state.update({"status": "completed", "ok": True, "processor_dir": proc_dir, "msg": "MiniMax-H3-NF4 check passed"})
            write_progress(args.progress_file, state)
            print("H3_NF4_CHECK_JSON=" + json.dumps(state, ensure_ascii=False), flush=True)
            return

        if not args.prompt:
            raise ValueError("--prompt is required")

        width, height = ASPECT_PRESETS[args.quality][args.aspect]
        num_frames = align_frame_count(args.duration)

        if args.workflow == "ref2va":
            dit_file = "minimax-h3-ref2va-pruned-nf4.safetensors" if args.pruned else "minimax-h3-ref2va-nf4.safetensors"
        else:
            dit_file = "minimax-h3-fl2va-pruned-nf4.safetensors" if args.pruned else "minimax-h3-fl2va-nf4.safetensors"

        state["status"] = "downloading"
        state["msg"] = f"Downloading {NF4_REPO} ({dit_file} + text_encoder + video/audio VAEs)..."
        write_progress(args.progress_file, state)

        proc_dir = prepare_processor_dir()

        # Use CPU offload when host RAM >= 45 GB (Colab L4 53GB / T4 High-RAM 51GB) for much faster streaming than disk!
        ram_gb = 0.0
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                ram_gb = int(line.split()[1]) / (1024 * 1024)
                break
        offload_dev = "cpu" if ram_gb >= 45.0 else "disk"
        offload_dt: Any = dtype if offload_dev == "cpu" else "disk"
        vram_limit = max(6.0, vram_gb - 3.5)

        vram_config = {
            "offload_dtype": offload_dt,
            "offload_device": offload_dev,
            "onload_dtype": dtype,
            "onload_device": "cpu",
            "preparing_dtype": dtype,
            "preparing_device": "cuda",
            "computation_dtype": dtype,
            "computation_device": "cuda",
        }
        print(f"[LOAD] {dit_file} | {props.name} ({vram_gb}GB VRAM, {ram_gb:.1f}GB RAM) | dtype={dtype} offload={offload_dev} vram_limit={vram_limit:.1f}GB", flush=True)

        t_load = time.time()
        pipe = MiniMaxH3Pipeline.from_pretrained(
            torch_dtype=dtype,
            device="cuda",
            model_configs=[
                ModelConfig(model_id=NF4_REPO, origin_file_pattern=dit_file, download_source="huggingface", **vram_config),
                ModelConfig(model_id=NF4_REPO, origin_file_pattern="minimax-h3-text-encoder-nf4.safetensors", download_source="huggingface", **vram_config),
                ModelConfig(model_id=NF4_REPO, origin_file_pattern="video_vae_nf4.safetensors", download_source="huggingface", **vram_config),
                ModelConfig(model_id=NF4_REPO, origin_file_pattern="audio_vae_nf4.safetensors", download_source="huggingface", **vram_config),
            ],
            processor_config=ModelConfig(path=proc_dir),
            vram_limit=vram_limit,
        )
        print(f"[LOAD] Ready in {time.time()-t_load:.1f}s", flush=True)

        state["status"] = "generating"
        state["msg"] = f"Generating {args.workflow} {width}x{height} ({num_frames}f @ 24fps + 32kHz audio, {args.steps} steps)..."
        write_progress(args.progress_file, state)

        call_kwargs: dict[str, Any] = {
            "prompt": args.prompt,
            "height": height,
            "width": width,
            "num_frames": num_frames,
            "num_inference_steps": args.steps,
            "seed": args.seed,
            "cfg_scale": 1.0,
            "tiled": True,
        }

        if args.workflow == "fl2va":
            kfs: list[Any] = []
            kidx: list[int] = []
            if args.first_image:
                kfs.append(Image.open(args.first_image).convert("RGB"))
                kidx.append(0)
            if args.last_image:
                kfs.append(Image.open(args.last_image).convert("RGB"))
                kidx.append(num_frames - 1)
            if kfs:
                call_kwargs["keyframes"] = kfs
                call_kwargs["keyframe_indices"] = kidx
        elif args.workflow == "ref2va" and args.ref_image:
            call_kwargs["references"] = [
                {"type": "image", "image": Image.open(rp).convert("RGB")}
                for rp in args.ref_image[:9]
            ]
            call_kwargs["ref_image_short_edge"] = 1024

        t_gen = time.time()
        video, audio = pipe(**call_kwargs)
        dt_gen = round(time.time() - t_gen, 1)

        # Guard against NaN / all-black frames before writing
        import numpy as np
        mid_frame = np.asarray(video[len(video) // 2], dtype=np.float32)
        mean_luma = float(mid_frame.mean())
        if mean_luma < 1.0:
            raise RuntimeError(f"Generated video frames are black (mean_luma={mean_luma:.3f}); ensure native BF16 GPU (L4/A100)!")

        args.output.parent.mkdir(parents=True, exist_ok=True)
        write_video_audio(
            video=video,
            audio=audio,
            output_path=str(args.output),
            fps=24,
            audio_sample_rate=32000,
        )
        out_bytes = args.output.stat().st_size
        state.update({
            "status": "completed",
            "ok": True,
            "output": str(args.output),
            "bytes": out_bytes,
            "mean_luma": round(mean_luma, 2),
            "resolution": f"{width}x{height}",
            "num_frames": num_frames,
            "fps": 24,
            "audio_sample_rate": 32000,
            "gen_elapsed_sec": dt_gen,
            "total_elapsed_sec": round(time.time() - state["started_at"], 1),
            "msg": f"Done in {dt_gen}s ({out_bytes/1e6:.2f} MB, luma={mean_luma:.1f})",
        })
        write_progress(args.progress_file, state)
        print("H3_NF4_RESULT_JSON=" + json.dumps(state, ensure_ascii=False), flush=True)
        del pipe
        gc.collect()
        torch.cuda.empty_cache()
    except Exception as exc:
        err = f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}"
        state.update({"status": "error", "ok": False, "error": err})
        write_progress(args.progress_file, state)
        print(err, flush=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
