#!/usr/bin/env python3
"""
VRAM-Resident Batch Remote Worker for MiniMax-H3-NF4 (DiffSynth-Studio) on Google Colab (L4 / A100).

Loads the 4-bit NF4 MiniMax-H3 FL2VA pipeline ONCE in native torch.bfloat16 (SM >= 8.0) and
generates an entire episode of 24fps Video + 32 kHz Stereo Audio clips sequentially with:
  - Resume-safe skip-if-exists
  - Automatic NaN / black-frame mean_luma guard
  - Atomic progress JSON updates after every clip for streaming host download & Drive upload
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
    # 17*n + 5 alignment @ 24fps: 124 (5.17s), 192 (8.00s), 243 (10.13s), 362 (15.08s)
    clamped = max(5.0, min(15.0, float(duration_sec)))
    cur = max(124, int(round(clamped * 24)))
    while cur % 17 != 5:
        cur += 1
    return min(362, cur)


def ensure_diffsynth() -> None:
    if not DIFFSYNTH_REPO.exists():
        subprocess.check_call(
            ["git", "clone", "--depth", "1", "https://github.com/modelscope/DiffSynth-Studio.git", str(DIFFSYNTH_REPO)]
        )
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
    from huggingface_hub import snapshot_download

    proc_dir = Path("/content/h3_processor")
    if (proc_dir / "tokenizer_config.json").exists() or (proc_dir / "preprocessor_config.json").exists():
        return str(proc_dir)
    proc_dir.mkdir(parents=True, exist_ok=True)
    snap = snapshot_download(repo_id=PROC_REPO, allow_patterns=["processor/*", "tokenizer/*"])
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
    ap = argparse.ArgumentParser(description="MiniMax-H3-NF4 Batch Worker (Single-Load VRAM-Resident)")
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, default=Path("/content/h3_batch_out"))
    ap.add_argument("--aspect", default="9:16", choices=["9:16", "16:9", "1:1", "3:4", "4:3"])
    ap.add_argument("--quality", default="fast", choices=["fast", "hd"])
    ap.add_argument("--duration", type=float, default=10.0)
    ap.add_argument("--steps", type=int, default=20)
    ap.add_argument("--pruned", action="store_true")
    ap.add_argument("--progress-file", type=Path, default=Path("/content/h3_batch_progress.json"))
    args = ap.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    jobs: list[dict[str, Any]] = json.loads(args.manifest.read_text(encoding="utf-8"))

    state: dict[str, Any] = {
        "status": "setup",
        "done": 0,
        "total": len(jobs),
        "current": "Installing DiffSynth-Studio & bitsandbytes...",
        "completed_files": [],
        "failed": [],
        "started_at": time.time(),
    }
    write_progress(args.progress_file, state)

    try:
        ensure_diffsynth()
        import numpy as np
        import torch
        import bitsandbytes
        from PIL import Image
        from diffsynth.pipelines.minimax_h3_audio_video import MiniMaxH3Pipeline, ModelConfig
        from diffsynth.utils.data.audio_video import write_video_audio

        props = torch.cuda.get_device_properties(0)
        vram_gb = round(props.total_memory / (1024 ** 3), 2)
        if props.major < 8:
            raise RuntimeError(
                f"GPU {props.name} (SM {props.major}.{props.minor}) lacks native BF16 tensor cores; "
                "MiniMax-H3-NF4 requires L4 or A100 (SM >= 8.0)!"
            )

        dtype = torch.bfloat16
        width, height = ASPECT_PRESETS[args.quality][args.aspect]
        num_frames = align_frame_count(args.duration)
        dit_file = "minimax-h3-fl2va-pruned-nf4.safetensors" if args.pruned else "minimax-h3-fl2va-nf4.safetensors"

        ram_gb = 0.0
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                ram_gb = int(line.split()[1]) / (1024 * 1024)
                break
        offload_dev = "cpu" if ram_gb >= 45.0 else "disk"
        offload_dt: Any = dtype if offload_dev == "cpu" else "disk"
        vram_limit = max(6.0, vram_gb - 3.5)

        state.update({
            "status": "downloading",
            "gpu": props.name,
            "vram_gb": vram_gb,
            "ram_gb": round(ram_gb, 1),
            "bitsandbytes": bitsandbytes.__version__,
            "resolution": f"{width}x{height}",
            "num_frames": num_frames,
            "dit_file": dit_file,
            "current": f"Downloading & loading {dit_file} + text_encoder + VAEs...",
        })
        write_progress(args.progress_file, state)

        proc_dir = prepare_processor_dir()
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
        print(f"[H3-BATCH] Loaded pipeline in {time.time() - t_load:.1f}s on {props.name} ({vram_gb}GB VRAM, {ram_gb:.1f}GB RAM)", flush=True)

        state["status"] = "running"
        state["load_elapsed_sec"] = round(time.time() - t_load, 1)
        write_progress(args.progress_file, state)

        for idx, job in enumerate(jobs, 1):
            fn = job["output_filename"]
            dst = args.out_dir / fn
            if dst.exists() and dst.stat().st_size > 100_000:
                state["completed_files"].append({
                    "scene_num": job.get("scene_num", idx),
                    "filename": fn,
                    "bytes": dst.stat().st_size,
                    "elapsed_sec": 0.0,
                    "skipped": True,
                })
                state["done"] = len(state["completed_files"])
                write_progress(args.progress_file, state)
                continue

            state["current"] = f"[{idx}/{len(jobs)}] {fn}"
            write_progress(args.progress_file, state)

            try:
                t_clip = time.time()
                call_kwargs: dict[str, Any] = {
                    "prompt": job["prompt"],
                    "height": height,
                    "width": width,
                    "num_frames": num_frames,
                    "num_inference_steps": int(job.get("steps", args.steps)),
                    "seed": int(job.get("seed", 125800 + idx)),
                    "cfg_scale": 1.0,
                    "tiled": True,
                }
                kf_path = job.get("keyframe_remote")
                if kf_path and Path(kf_path).exists():
                    call_kwargs["keyframes"] = [Image.open(kf_path).convert("RGB")]
                    call_kwargs["keyframe_indices"] = [0]

                video, audio = pipe(**call_kwargs)
                mid_frame = np.asarray(video[len(video) // 2], dtype=np.float32)
                mean_luma = float(mid_frame.mean())
                if mean_luma < 1.0:
                    raise RuntimeError(f"Black/NaN output detected on {fn} (mean_luma={mean_luma:.3f})")

                tmp_out = dst.with_suffix(".tmp.mp4")
                write_video_audio(
                    video=video,
                    audio=audio,
                    output_path=str(tmp_out),
                    fps=24,
                    audio_sample_rate=32000,
                )
                os.replace(tmp_out, dst)
                dt_clip = round(time.time() - t_clip, 1)
                sz = dst.stat().st_size
                print(f"[DONE {idx}/{len(jobs)}] {fn} ({dt_clip}s, {sz/1e6:.2f} MB, luma={mean_luma:.1f})", flush=True)
                state["completed_files"].append({
                    "scene_num": job.get("scene_num", idx),
                    "filename": fn,
                    "bytes": sz,
                    "mean_luma": round(mean_luma, 2),
                    "elapsed_sec": dt_clip,
                })
                state["done"] = len(state["completed_files"])
                write_progress(args.progress_file, state)
                del video, audio
                gc.collect()
                torch.cuda.empty_cache()
            except Exception as clip_exc:
                err_msg = f"{type(clip_exc).__name__}: {clip_exc}"
                print(f"[ERR {idx}/{len(jobs)}] {fn}: {err_msg}", flush=True)
                state["failed"].append({"scene_num": job.get("scene_num", idx), "filename": fn, "error": err_msg})
                write_progress(args.progress_file, state)
                gc.collect()
                torch.cuda.empty_cache()

        state["status"] = "completed"
        state["current"] = "done"
        state["finished_at"] = time.time()
        state["total_elapsed_sec"] = round(state["finished_at"] - state["started_at"], 1)
        write_progress(args.progress_file, state)
        print("H3_BATCH_RESULT_JSON=" + json.dumps(state, ensure_ascii=False), flush=True)
    except Exception as exc:
        err = f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}"
        state.update({"status": "error", "error": err})
        write_progress(args.progress_file, state)
        print(err, flush=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
