#!/usr/bin/env python3
"""
Remote Google Colab GPU Batch Worker for Storyboard-to-Video (S2V) using
Wan2.2-TI2V-5B-Turbo (4-step Self-Forcing CFG-distilled I2V, 24fps, 9:16).

High-speed 2-phase VRAM-resident design for NVIDIA L4 (22GB VRAM):
  Phase 1: Load UMT5 text encoder ONCE -> pre-encode all scene/beat prompts to CPU tensors -> unload text encoder.
  Phase 2: Keep 5B Turbo Transformer (BF16, ~10GB) + Wan2.2 VAE (~2.6GB) PERMANENTLY resident on GPU
           (zero PCIe CPU-offload swapping!) -> generate all 4 beats per scene in 4 steps (guidance_scale=1.0)
           -> stitch into exact 10.00s 24fps H.264 MP4 per scene.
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

os.environ.setdefault("HF_XET_HIGH_PERFORMANCE", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")

BASE_MODEL_ID = "Wan-AI/Wan2.2-TI2V-5B-Diffusers"
TURBO_MODEL_ID = "yetter-ai/Wan2.2-TI2V-5B-Turbo-Diffusers"


def write_progress(path: Path, payload: dict[str, Any]) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def build_beat_prompt(scene: dict[str, Any], beat_idx: int) -> str:
    beats = scene.get("beats") or []
    beat_shot = ""
    if 0 <= beat_idx < len(beats):
        beat_shot = beats[beat_idx].get("shot", "").strip()
    camera = (scene.get("camera") or "").strip()
    lighting = (scene.get("lighting") or "").strip()
    env = (scene.get("environment") or "").strip()
    action = (scene.get("action") or "").strip()
    parts = [
        "Ultra-high budget Hollywood historical epic film, February 1258, ARRI Alexa 65 cinema realism, single continuous unbroken shot, natural realistic motion physics.",
    ]
    if beat_shot:
        parts.append(beat_shot)
    elif action:
        parts.append(action)
    if camera:
        parts.append(f"Camera: {camera}")
    if lighting:
        parts.append(f"Lighting: {lighting}")
    if env:
        parts.append(f"Environment: {env}")
    return " ".join(parts)


def stitch_beats(clip_paths: list[Path], out_mp4: Path, beat_dur: float = 2.50, fps: int = 24) -> None:
    tmp_dir = out_mp4.parent / f"_tmp_{out_mp4.stem}"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    trimmed: list[Path] = []
    try:
        for idx, cp in enumerate(clip_paths, 1):
            tp = tmp_dir / f"t_{idx}.mp4"
            subprocess.check_call(
                [
                    "ffmpeg", "-y", "-i", str(cp),
                    "-t", f"{beat_dur:.2f}",
                    "-c:v", "libx264", "-preset", "medium", "-crf", "18",
                    "-pix_fmt", "yuv420p", "-r", str(fps),
                    str(tp),
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            trimmed.append(tp)

        concat_txt = tmp_dir / "concat.txt"
        concat_txt.write_text("".join(f"file '{p}'\n" for p in trimmed), encoding="utf-8")
        tmp_final = out_mp4.with_suffix(".tmp.mp4")
        subprocess.check_call(
            [
                "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt),
                "-c:v", "libx264", "-preset", "medium", "-crf", "18",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                str(tmp_final),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        os.replace(tmp_final, out_mp4)
    finally:
        for f in tmp_dir.glob("*"):
            f.unlink(missing_ok=True)
        try:
            tmp_dir.rmdir()
        except OSError:
            pass


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--panels-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--progress-file", type=Path, required=True)
    ap.add_argument("--base-model-id", default=BASE_MODEL_ID)
    ap.add_argument("--turbo-model-id", default=TURBO_MODEL_ID)
    ap.add_argument("--width", type=int, default=576)
    ap.add_argument("--height", type=int, default=1024)
    ap.add_argument("--frames-per-beat", type=int, default=61)
    ap.add_argument("--beat-dur", type=float, default=2.50)
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--steps", type=int, default=4)
    ap.add_argument("--guidance", type=float, default=1.0)
    ap.add_argument("--start-scene", type=int, default=1)
    ap.add_argument("--end-scene", type=int, default=20)
    ap.add_argument("--seed-base", type=int, default=2026)
    args = ap.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    manifest: list[dict[str, Any]] = json.loads(args.manifest.read_text(encoding="utf-8"))
    target_scenes = [s for s in manifest if args.start_scene <= int(s["scene_num"]) <= args.end_scene]
    total = len(target_scenes)

    state: dict[str, Any] = {
        "status": "loading_model",
        "model_id": args.turbo_model_id,
        "resolution": f"{args.width}x{args.height}",
        "steps": args.steps,
        "guidance": args.guidance,
        "frames_per_beat": args.frames_per_beat,
        "done": 0,
        "total": total,
        "current": "Phase 1: Pre-encoding all 80 beat prompts with UMT5...",
        "completed_files": [],
        "failed": [],
        "started_at": time.time(),
    }
    write_progress(args.progress_file, state)

    try:
        for pkg in ("ftfy", "imageio[ffmpeg]", "sentencepiece"):
            try:
                __import__(pkg.split("[")[0])
            except ImportError:
                subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", pkg])

        import torch
        from PIL import Image
        from diffusers import AutoencoderKLWan, WanImageToVideoPipeline, WanTransformer3DModel
        from diffusers.utils import export_to_video

        props = torch.cuda.get_device_properties(0)
        dtype = torch.bfloat16 if props.major >= 8 else torch.float16
        state["gpu"] = props.name
        state["dtype"] = str(dtype)

        # Determine which scenes actually need rendering
        pending_scenes: list[dict[str, Any]] = []
        for scene in target_scenes:
            out_mp4 = args.out_dir / scene["output_filename"]
            if out_mp4.exists() and out_mp4.stat().st_size > 100_000:
                state["completed_files"].append({
                    "scene_num": int(scene["scene_num"]),
                    "filename": scene["output_filename"],
                    "bytes": out_mp4.stat().st_size,
                    "elapsed_sec": 0.0,
                    "skipped": True,
                })
            else:
                pending_scenes.append(scene)
        state["done"] = len(state["completed_files"])
        write_progress(args.progress_file, state)

        if not pending_scenes:
            state["status"] = "completed"
            state["current"] = "done"
            state["finished_at"] = time.time()
            write_progress(args.progress_file, state)
            print("[BATCH COMPLETE] All scenes already rendered.", flush=True)
            return

        # PHASE 1: Load ONLY text_encoder + tokenizer via lightweight pipeline shell to encode ALL pending prompts ONCE!
        t_enc = time.time()
        print(f"[PHASE 1] Loading UMT5 text encoder on {props.name} to pre-encode {len(pending_scenes)*4} prompts...", flush=True)
        enc_pipe = WanImageToVideoPipeline.from_pretrained(
            args.base_model_id,
            transformer=None,
            vae=None,
            dtype=dtype,
        )
        enc_pipe.text_encoder.to("cuda")

        prompt_cache: dict[tuple[int, int], torch.Tensor] = {}
        with torch.no_grad():
            for scene in pending_scenes:
                sc_num = int(scene["scene_num"])
                for b_idx in range(4):
                    ptxt = build_beat_prompt(scene, b_idx)
                    emb, _ = enc_pipe.encode_prompt(
                        prompt=ptxt,
                        negative_prompt=None,
                        do_classifier_free_guidance=False,
                        device="cuda",
                        dtype=dtype,
                    )
                    prompt_cache[(sc_num, b_idx)] = emb.to("cpu")

        del enc_pipe
        gc.collect()
        torch.cuda.empty_cache()
        print(f"[PHASE 1] Encoded {len(prompt_cache)} prompts in {time.time()-t_enc:.1f}s & freed text_encoder VRAM!", flush=True)

        # PHASE 2: Load Turbo Transformer (BF16 ~10GB) + VAE (BF16 ~1.3GB or FP32 ~2.6GB) PERMANENTLY on GPU!
        state["current"] = "Phase 2: Loading Wan2.2-TI2V-5B-Turbo (4-step) onto GPU VRAM..."
        write_progress(args.progress_file, state)

        t_load = time.time()
        vram_gb = props.total_memory / (1024 ** 3)
        vae_dtype = torch.bfloat16 if props.major >= 8 else torch.float16
        vae = AutoencoderKLWan.from_pretrained(args.base_model_id, subfolder="vae", dtype=vae_dtype)
        vae.enable_tiling()
        turbo_tx = WanTransformer3DModel.from_pretrained(args.turbo_model_id, subfolder="transformer", dtype=dtype)
        pipe = WanImageToVideoPipeline.from_pretrained(
            args.base_model_id,
            transformer=turbo_tx,
            vae=vae,
            text_encoder=None,
            dtype=dtype,
        )
        if vram_gb >= 18.0:
            pipe.to("cuda")
        else:
            pipe.enable_model_cpu_offload()
        print(
            f"[PHASE 2] Loaded Turbo Transformer + VAE on {props.name} ({vram_gb:.1f}GB VRAM) in {time.time()-t_load:.1f}s "
            f"| vae_dtype={vae_dtype} resident={vram_gb >= 18.0} alloc={torch.cuda.memory_allocated()/1e9:.2f}GB",
            flush=True,
        )

        state["status"] = "running"
        write_progress(args.progress_file, state)

        for scene in pending_scenes:
            sc_num = int(scene["scene_num"])
            out_name = scene["output_filename"]
            out_mp4 = args.out_dir / out_name
            t_scene = time.time()
            sc_panel_dir = args.panels_dir / f"SCENE_{sc_num:02d}"
            beat_clips: list[Path] = []
            beat_dir = args.out_dir / f"_beats_s{sc_num:02d}"
            beat_dir.mkdir(parents=True, exist_ok=True)

            try:
                for b_idx in range(4):
                    panel_path = sc_panel_dir / f"panel_{b_idx + 1}.png"
                    if not panel_path.exists():
                        raise FileNotFoundError(f"Missing panel {panel_path}")

                    beat_clip = beat_dir / f"beat_{b_idx + 1}.mp4"
                    state["current"] = f"SCENE {sc_num:02d} ({scene['title']}) — beat {b_idx + 1}/4"
                    write_progress(args.progress_file, state)

                    if beat_clip.exists() and beat_clip.stat().st_size > 30_000:
                        beat_clips.append(beat_clip)
                        continue

                    im = Image.open(panel_path).convert("RGB").resize((args.width, args.height), Image.Resampling.LANCZOS)
                    emb = prompt_cache[(sc_num, b_idx)].to("cuda", dtype=dtype)
                    gen = torch.Generator(device="cuda").manual_seed(args.seed_base + sc_num * 10 + b_idx)

                    tb = time.time()
                    frames = pipe(
                        image=im,
                        prompt_embeds=emb,
                        height=args.height,
                        width=args.width,
                        num_frames=args.frames_per_beat,
                        num_inference_steps=args.steps,
                        guidance_scale=args.guidance,
                        generator=gen,
                    ).frames[0]
                    import numpy as np
                    mid_arr = np.asarray(frames[len(frames) // 2], dtype=np.float32)
                    if np.isnan(mid_arr).any() or float(mid_arr.mean()) < 0.01:
                        raise RuntimeError(f"NaN or black frames detected on SCENE {sc_num:02d} beat {b_idx+1} (mean={float(np.nanmean(mid_arr)):.4f})")
                    export_to_video(frames, str(beat_clip), fps=args.fps)
                    del frames, emb
                    torch.cuda.empty_cache()
                    print(
                        f"[SCENE {sc_num:02d} BEAT {b_idx+1}/4] {time.time()-tb:.1f}s "
                        f"| peak_vram={torch.cuda.max_memory_allocated()/1e9:.2f}GB -> {beat_clip.name}",
                        flush=True,
                    )
                    torch.cuda.reset_peak_memory_stats()
                    beat_clips.append(beat_clip)

                stitch_beats(beat_clips, out_mp4, beat_dur=args.beat_dur, fps=args.fps)
                dt_sc = round(time.time() - t_scene, 1)
                print(f"[SCENE {sc_num:02d} DONE] {dt_sc}s | {out_mp4.stat().st_size/1e6:.2f} MB -> {out_name}", flush=True)

                state["completed_files"].append({
                    "scene_num": sc_num,
                    "filename": out_name,
                    "bytes": out_mp4.stat().st_size,
                    "elapsed_sec": dt_sc,
                })
                state["done"] = len(state["completed_files"])
                write_progress(args.progress_file, state)

                for bc in beat_clips:
                    bc.unlink(missing_ok=True)
                try:
                    beat_dir.rmdir()
                except OSError:
                    pass
            except Exception as exc:
                err_msg = f"SCENE {sc_num:02d}: {type(exc).__name__}: {exc}"
                print(f"[ERROR] {err_msg}", flush=True)
                traceback.print_exc()
                state["failed"].append({"scene_num": sc_num, "filename": out_name, "error": str(exc)})
                write_progress(args.progress_file, state)

        state["status"] = "completed"
        state["current"] = "done"
        state["finished_at"] = time.time()
        write_progress(args.progress_file, state)
        print(f"[BATCH COMPLETE] {state['done']}/{total} scenes | failed={len(state['failed'])}", flush=True)
    except Exception as exc:
        state["status"] = "error"
        state["error"] = f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}"
        write_progress(args.progress_file, state)
        print(f"[FATAL] {state['error']}", flush=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
