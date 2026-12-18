#!/usr/bin/env python3
"""
Remote Google Colab GPU Worker for MiniMax-H3 (Hailuo 3.0) via Diffusers ModularPipeline.

Supports:
  - Hardware & dependency verification (--check-only): probes GPU VRAM, Host RAM,
    Disk space, Diffusers/Transformers/TorchAO versions, and MiniMax-H3 ModularPipeline config
    without downloading 124 GB weights.
  - Full joint Video (24fps) + Stereo Audio (32kHz) generation:
      * t2va   : Text -> Video + Audio (uses transformer/)
      * fl2va  : First and/or Last Keyframe -> Video + Audio (uses transformer/)
      * ref2va : Omni-Reference (<=9 images, <=3 videos, <=3 audios) -> Video + Audio (uses transformer_ref/)
  - Hardware-aware memory recipes:
      * bf16 : ComponentsManager + enable_auto_cpu_offload (recommended on G4 96GB / A100 80GB / H100 80GB)
      * int8 : TorchAoConfig(Int8WeightOnlyConfig(version=2)) + streamed block/leaf group offloading
               (for 24-48GB VRAM cards like L4 / A100 40GB, requires ~75GB host RAM)
"""
from __future__ import annotations

import argparse
import gc
import importlib
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

# Enable fast Xet high-performance transfers in huggingface_hub >= 2.x
os.environ.setdefault("HF_XET_HIGH_PERFORMANCE", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

MODEL_ID = "MiniMaxAI/MiniMax-H3"

ASPECT_PRESETS: dict[str, dict[str, tuple[int, int]]] = {
    # (width, height) — all multiples of 32
    "fast": {
        "9:16": (544, 960),
        "16:9": (960, 544),
        "1:1": (640, 640),
        "3:4": (576, 768),
        "4:3": (768, 576),
    },
    "hd": {
        "9:16": (768, 1344),
        "16:9": (1344, 768),
        "1:1": (768, 768),
        "3:4": (768, 1024),
        "4:3": (1024, 768),
    },
}


def _round_to_32(val: int) -> int:
    return max(256, int(round(val / 32.0)) * 32)


def _duration_to_frames(duration_sec: float) -> int:
    # MiniMax-H3 is 24 fps, 5-15s; VAE snaps up to 17 * n + 5 (124, 141, 158, ..., 362)
    clamped = max(5.0, min(15.0, float(duration_sec)))
    raw = int(round(clamped * 24))
    # Snap up to next 17*n + 5 within [124, 362]
    n = max(7, (raw - 5 + 16) // 17)
    snapped = 17 * n + 5
    return min(362, max(124, snapped))


def _get_host_ram_gb() -> tuple[float, float]:
    total_gb = 0.0
    avail_gb = 0.0
    try:
        meminfo = Path("/proc/meminfo").read_text(encoding="utf-8")
        vals: dict[str, int] = {}
        for line in meminfo.splitlines():
            parts = line.split(":")
            if len(parts) == 2:
                k = parts[0].strip()
                num = parts[1].strip().split()[0]
                if num.isdigit():
                    vals[k] = int(num)
        total_gb = round(vals.get("MemTotal", 0) / (1024 * 1024), 2)
        avail_gb = round(vals.get("MemAvailable", 0) / (1024 * 1024), 2)
    except Exception:
        pass
    return total_gb, avail_gb


def _get_disk_gb(path: str = "/content") -> tuple[float, float]:
    target = path if os.path.exists(path) else "/"
    usage = shutil.disk_usage(target)
    return (
        round(usage.total / (1024**3), 2),
        round(usage.free / (1024**3), 2),
    )


def _pkg_version(name: str) -> str | None:
    try:
        mod = importlib.import_module(name)
        return getattr(mod, "__version__", "installed")
    except Exception:
        return None


def probe_environment(workflow: str = "t2va", verify_hub_config: bool = True) -> dict[str, Any]:
    import torch

    gpu_info: dict[str, Any] = {"cuda_available": torch.cuda.is_available()}
    vram_total_gb = 0.0
    if torch.cuda.is_available():
        props = torch.cuda.get_device_properties(0)
        free_b, total_b = torch.cuda.mem_get_info(0)
        vram_total_gb = round(total_b / (1024**3), 2)
        gpu_info.update(
            {
                "name": props.name,
                "vram_total_gb": vram_total_gb,
                "vram_free_gb": round(free_b / (1024**3), 2),
                "compute_capability": f"{props.major}.{props.minor}",
                "bf16_supported": bool(torch.cuda.is_bf16_supported()),
                "device_count": torch.cuda.device_count(),
            }
        )

    ram_total_gb, ram_avail_gb = _get_host_ram_gb()
    disk_total_gb, disk_free_gb = _get_disk_gb("/content")

    packages = {
        pkg: _pkg_version(pkg)
        for pkg in (
            "torch",
            "diffusers",
            "transformers",
            "accelerate",
            "safetensors",
            "huggingface_hub",
            "hf_transfer",
            "torchao",
            "einops",
            "av",
            "soundfile",
            "imageio",
            "PIL",
        )
    }

    symbol_checks: dict[str, bool | str] = {}
    checks = [
        ("diffusers", "ModularPipeline"),
        ("diffusers", "ComponentsManager"),
        ("diffusers", "MiniMaxH3Transformer3DModel"),
        ("diffusers", "MiniMaxH3ModularPipeline"),
        ("diffusers", "MiniMaxH3Blocks"),
        ("diffusers", "TorchAoConfig"),
        ("diffusers.modular_pipelines.minimax_h3", "MiniMaxH3ImageReference"),
        ("diffusers.modular_pipelines.minimax_h3", "MiniMaxH3VideoReference"),
        ("diffusers.modular_pipelines.minimax_h3", "MiniMaxH3AudioReference"),
        ("diffusers.utils.export_utils", "encode_video"),
        ("diffusers.hooks", "apply_group_offloading"),
        ("transformers", "Qwen3VLForConditionalGeneration"),
        ("transformers", "TorchAoConfig"),
        ("torchao.quantization", "Int8WeightOnlyConfig"),
    ]
    all_symbols_ok = True
    for mod_name, sym in checks:
        key = f"{mod_name}.{sym}"
        try:
            m = importlib.import_module(mod_name)
            has = hasattr(m, sym)
            symbol_checks[key] = has
            if not has:
                all_symbols_ok = False
        except Exception as exc:
            symbol_checks[key] = f"ERROR: {exc}"
            all_symbols_ok = False

    hub_check: dict[str, Any] = {"skipped": not verify_hub_config}
    if verify_hub_config and all_symbols_ok:
        try:
            from diffusers import ModularPipeline

            t0 = time.time()
            pipe = ModularPipeline.from_pretrained(MODEL_ID, workflow=workflow)
            # Only fetches lightweight modular_model_index.json (no 124GB weights loaded!)
            comp_names = sorted(list(pipe.components.keys())) if hasattr(pipe, "components") else []
            expected_names = sorted(list(pipe.expected_components.keys())) if hasattr(pipe, "expected_components") else []
            hub_check = {
                "ok": True,
                "model_id": MODEL_ID,
                "workflow": workflow,
                "pipeline_class": pipe.__class__.__name__,
                "expected_components": expected_names or comp_names,
                "elapsed_sec": round(time.time() - t0, 2),
            }
            del pipe
            gc.collect()
        except Exception as exc:
            hub_check = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    # Determine recommended quantization / viability on this Colab runtime
    warnings: list[str] = []
    if vram_total_gb >= 70.0 and ram_total_gb >= 130.0:
        recommended_mode = "bf16"
    elif vram_total_gb >= 14.0 and ram_total_gb >= 72.0:
        recommended_mode = "int8"
    elif vram_total_gb >= 14.0 and ram_total_gb >= 45.0:
        recommended_mode = "int8_seq"
        warnings.append(
            f"Host RAM is {ram_total_gb} GB (Colab L4 shape); auto-selecting 2-stage sequential INT8 (`int8_seq`: "
            f"encode prompt with Qwen3-VL -> unload -> load transformer+VAE) to stay under ~38 GB peak RAM."
        )
    else:
        recommended_mode = "insufficient_memory"
        warnings.append(
            f"Host RAM ({ram_total_gb} GB) or VRAM ({vram_total_gb} GB) is below MiniMax-H3 minimum "
            f"(>=45 GB RAM for 2-stage INT8 on L4, >=75 GB RAM for INT8 on A100, or >=140 GB RAM + >=80 GB VRAM for BF16)."
        )

    if disk_free_gb < 135.0:
        warnings.append(
            f"Free disk on /content is {disk_free_gb} GB; single-workflow MiniMax-H3 weights require ~125-130 GB "
            f"(61.7 GB transformer + 62.1 GB Qwen3-VL + VAEs)."
        )

    result = {
        "ok": bool(all_symbols_ok and (hub_check.get("ok", True) if verify_hub_config else True)),
        "python": platform.python_version(),
        "gpu": gpu_info,
        "host_ram_gb": {"total": ram_total_gb, "available": ram_avail_gb},
        "disk_content_gb": {"total": disk_total_gb, "free": disk_free_gb},
        "packages": packages,
        "all_symbols_ok": all_symbols_ok,
        "symbol_checks": symbol_checks,
        "hub_config_check": hub_check,
        "recommended_mode": recommended_mode,
        "warnings": warnings,
    }
    print(f"H3_PROBE_JSON={json.dumps(result, ensure_ascii=False)}", flush=True)
    return result


def _choose_quant_mode(requested: str, vram_gb: float, ram_gb: float) -> str:
    if requested in ("bf16", "int8", "int8_seq"):
        return requested
    if vram_gb >= 70.0 and ram_gb >= 130.0:
        return "bf16"
    if ram_gb >= 72.0:
        return "int8"
    return "int8_seq"


def load_minimax_h3_pipeline(workflow: str, quant_mode: str, hf_cache: str | None = None):
    import torch
    from diffusers import ComponentsManager, ModularPipeline

    if hf_cache:
        os.environ["HF_HOME"] = hf_cache
        Path(hf_cache).mkdir(parents=True, exist_ok=True)

    props = torch.cuda.get_device_properties(0)
    vram_gb = props.total_memory / (1024**3)
    ram_total_gb, _ = _get_host_ram_gb()
    mode = _choose_quant_mode(quant_mode, vram_gb, ram_total_gb)

    print(
        f"[MiniMax-H3] Loading workflow={workflow!r} mode={mode!r} on {props.name} "
        f"(VRAM={vram_gb:.1f}GB, HostRAM={ram_total_gb:.1f}GB)...",
        flush=True,
    )

    t0 = time.time()
    if mode == "bf16":
        manager = ComponentsManager()
        pipe = ModularPipeline.from_pretrained(
            MODEL_ID,
            workflow=workflow,
            components_manager=manager,
        )
        pipe.load_components(dtype=torch.bfloat16)
        reserve = "12GB" if vram_gb >= 75.0 else "6GB"
        manager.enable_auto_cpu_offload(device="cuda", memory_reserve_margin=reserve)

        # Hopper (SM 9.0, e.g. H100) gets ~3x speedup from FlashAttention-3 hub kernel
        if props.major == 9 and props.minor == 0:
            tf_attr = "transformer_ref" if workflow == "ref2va" else "transformer"
            tf_mod = getattr(pipe, tf_attr, None)
            if tf_mod is not None and hasattr(tf_mod, "set_attention_backend"):
                try:
                    tf_mod.set_attention_backend("_flash_3_hub")
                    print(f"[MiniMax-H3] Enabled _flash_3_hub on Hopper {tf_attr}", flush=True)
                except Exception as exc:
                    print(f"[MiniMax-H3] Skipping _flash_3_hub ({exc}); using default SDPA", flush=True)
    else:
        # Official INT8 weight-only + streamed block/leaf group offloading recipe (for 16-48GB GPUs)
        from diffusers import MiniMaxH3Transformer3DModel, TorchAoConfig
        from diffusers.hooks import apply_group_offloading
        from torchao.quantization import Int8WeightOnlyConfig
        from transformers import Qwen3VLForConditionalGeneration
        from transformers import TorchAoConfig as TransformersTorchAoConfig

        pipe = ModularPipeline.from_pretrained(MODEL_ID, workflow=workflow)
        tf_subfolder = "transformer_ref" if workflow == "ref2va" else "transformer"
        tf_component_name = "transformer_ref" if workflow == "ref2va" else "transformer"

        tf_model = MiniMaxH3Transformer3DModel.from_pretrained(
            MODEL_ID,
            subfolder=tf_subfolder,
            dtype=torch.bfloat16,
            quantization_config=TorchAoConfig(
                Int8WeightOnlyConfig(version=2),
                modules_to_not_convert=[
                    "proj_in",
                    "audio_proj_in",
                    "context_embedder",
                    "time_embedder",
                    "time_proj",
                    "token_refiner",
                    "norm_out",
                    "proj_out",
                    "audio_proj_out",
                ],
            ),
            low_cpu_mem_usage=False,
        )
        text_encoder = Qwen3VLForConditionalGeneration.from_pretrained(
            MODEL_ID,
            subfolder="text_encoder",
            dtype=torch.bfloat16,
            quantization_config=TransformersTorchAoConfig(
                Int8WeightOnlyConfig(version=2),
                modules_to_not_convert=[
                    "model.visual",
                    "model.language_model.embed_tokens",
                    "model.language_model.norm",
                    "lm_head",
                ],
            ),
        )
        pipe.update_components(**{tf_component_name: tf_model, "text_encoder": text_encoder})
        pipe.load_components(dtype=torch.bfloat16)

        tf_active = getattr(pipe, tf_component_name)
        tf_active.requires_grad_(False)
        pipe.text_encoder.requires_grad_(False)

        offload = dict(
            onload_device=torch.device("cuda"),
            offload_device=torch.device("cpu"),
            use_stream=True,
        )
        tf_active.enable_group_offload(offload_type="block_level", num_blocks_per_group=1, **offload)
        apply_group_offloading(pipe.text_encoder.model, offload_type="leaf_level", **offload)

        if vram_gb < 18.0:
            apply_group_offloading(
                pipe.vae,
                offload_type="leaf_level",
                onload_device=torch.device("cuda"),
                offload_device=torch.device("cpu"),
                use_stream=False,
            )
        else:
            pipe.vae.to("cuda")
        pipe.audio_vae.to("cuda")

    load_sec = round(time.time() - t0, 2)
    print(f"[MiniMax-H3] Pipeline ready in {load_sec}s (mode={mode})", flush=True)
    return pipe, mode, load_sec


def run_generation(
    workflow: str,
    prompt: str,
    output_path: str,
    duration: float = 5.0,
    aspect: str = "9:16",
    quality: str = "fast",
    width: int | None = None,
    height: int | None = None,
    steps: int = 30,
    seed: int = 42,
    quant: str = "auto",
    image_path: str | None = None,
    last_image_path: str | None = None,
    ref_images: list[str] | None = None,
    ref_videos: list[str] | None = None,
    ref_audios: list[str] | None = None,
    hf_cache: str | None = None,
) -> dict[str, Any]:
    import torch
    from diffusers.utils import load_image
    from diffusers.utils.export_utils import encode_video

    ref_images = ref_images or []
    ref_videos = ref_videos or []
    ref_audios = ref_audios or []

    # Auto-infer workflow if needed
    if workflow == "auto":
        if ref_images or ref_videos or ref_audios:
            workflow = "ref2va"
        elif image_path or last_image_path:
            workflow = "fl2va"
        else:
            workflow = "t2va"

    if workflow == "fl2va" and not (image_path or last_image_path):
        raise ValueError("workflow='fl2va' requires --image and/or --last-image")
    if workflow == "ref2va" and not (ref_images or ref_videos):
        raise ValueError("workflow='ref2va' requires at least one --ref-image or --ref-video")

    if hf_cache:
        os.environ["HF_HOME"] = hf_cache
        Path(hf_cache).mkdir(parents=True, exist_ok=True)

    preset_w, preset_h = ASPECT_PRESETS.get(quality, ASPECT_PRESETS["fast"]).get(aspect, (544, 960))
    target_w = _round_to_32(width) if width else preset_w
    target_h = _round_to_32(height) if height else preset_h
    num_frames = _duration_to_frames(duration)

    gen = torch.Generator(device="cpu").manual_seed(int(seed))
    call_kwargs: dict[str, Any] = {
        "prompt": prompt,
        "num_frames": num_frames,
        "num_inference_steps": int(steps),
        "generator": gen,
        "output": ["videos", "audio", "sampling_rate"],
    }

    if workflow == "fl2va":
        if image_path:
            call_kwargs["image"] = load_image(image_path)
        if last_image_path:
            call_kwargs["last_image"] = load_image(last_image_path)
        if width and height:
            call_kwargs["width"] = target_w
            call_kwargs["height"] = target_h
    elif workflow == "ref2va":
        from diffusers.modular_pipelines.minimax_h3 import (
            MiniMaxH3AudioReference,
            MiniMaxH3ImageReference,
            MiniMaxH3VideoReference,
        )

        refs = []
        for p in ref_images[:9]:
            refs.append(MiniMaxH3ImageReference.from_file(p))
        for p in ref_videos[:3]:
            refs.append(MiniMaxH3VideoReference.from_file(p))
        for p in ref_audios[:3]:
            refs.append(MiniMaxH3AudioReference.from_file(p))
        if len(refs) > 12:
            refs = refs[:12]
        call_kwargs["references"] = refs
        call_kwargs["width"] = target_w
        call_kwargs["height"] = target_h
    else:
        call_kwargs["width"] = target_w
        call_kwargs["height"] = target_h

    props = torch.cuda.get_device_properties(0)
    vram_gb = props.total_memory / (1024**3)
    ram_total_gb, _ = _get_host_ram_gb()
    active_mode = _choose_quant_mode(quant, vram_gb, ram_total_gb)

    if active_mode == "int8_seq":
        # Two-stage sequential INT8: keeps peak Host RAM around ~36 GB (fits Colab L4 53GB RAM!)
        from diffusers import MiniMaxH3Transformer3DModel, ModularPipeline, TorchAoConfig
        from diffusers.hooks import apply_group_offloading
        from torchao.quantization import Int8WeightOnlyConfig
        from transformers import Qwen3VLForConditionalGeneration
        from transformers import TorchAoConfig as TransformersTorchAoConfig

        t_stage1 = time.time()
        print(f"[MiniMax-H3 int8_seq] Stage 1/2: Encoding prompt with Qwen3-VL (INT8)...", flush=True)
        wf_blocks = ModularPipeline.from_pretrained(MODEL_ID).blocks.get_workflow(workflow)
        text_block = wf_blocks.sub_blocks.pop("text_encoder")
        conditioner = text_block.init_pipeline(MODEL_ID)
        text_encoder = Qwen3VLForConditionalGeneration.from_pretrained(
            MODEL_ID,
            subfolder="text_encoder",
            dtype=torch.bfloat16,
            quantization_config=TransformersTorchAoConfig(
                Int8WeightOnlyConfig(version=2),
                modules_to_not_convert=[
                    "model.visual",
                    "model.language_model.embed_tokens",
                    "model.language_model.norm",
                    "lm_head",
                ],
            ),
        )
        conditioner.update_components(text_encoder=text_encoder)
        conditioner.load_components(dtype=torch.bfloat16)
        conditioner.text_encoder.requires_grad_(False)
        apply_group_offloading(
            conditioner.text_encoder.model,
            offload_type="leaf_level",
            onload_device=torch.device("cuda"),
            offload_device=torch.device("cpu"),
            use_stream=True,
        )
        cond_inputs = {k: v for k, v in call_kwargs.items() if k in ("prompt", "image", "last_image", "references")}
        state = conditioner(**cond_inputs)
        del conditioner, text_encoder
        gc.collect()
        torch.cuda.empty_cache()
        s1_sec = round(time.time() - t_stage1, 2)
        print(f"[MiniMax-H3 int8_seq] Stage 1 done in {s1_sec}s; RAM freed! Loading Stage 2/2 Transformer (INT8)...", flush=True)

        t_stage2 = time.time()
        rest = wf_blocks.init_pipeline(MODEL_ID)
        tf_subfolder = "transformer_ref" if workflow == "ref2va" else "transformer"
        tf_component_name = "transformer_ref" if workflow == "ref2va" else "transformer"
        tf_model = MiniMaxH3Transformer3DModel.from_pretrained(
            MODEL_ID,
            subfolder=tf_subfolder,
            dtype=torch.bfloat16,
            quantization_config=TorchAoConfig(
                Int8WeightOnlyConfig(version=2),
                modules_to_not_convert=[
                    "proj_in",
                    "audio_proj_in",
                    "context_embedder",
                    "time_embedder",
                    "time_proj",
                    "token_refiner",
                    "norm_out",
                    "proj_out",
                    "audio_proj_out",
                ],
            ),
            low_cpu_mem_usage=False,
        )
        rest.update_components(**{tf_component_name: tf_model})
        rest.load_components(dtype=torch.bfloat16)
        tf_active = getattr(rest, tf_component_name)
        tf_active.requires_grad_(False)
        tf_active.enable_group_offload(
            offload_type="block_level",
            num_blocks_per_group=1,
            onload_device=torch.device("cuda"),
            offload_device=torch.device("cpu"),
            use_stream=True,
        )
        rest.vae.to("cuda")
        rest.audio_vae.to("cuda")
        load_sec = round(s1_sec + (time.time() - t_stage2), 2)

        rest_kwargs = {k: v for k, v in call_kwargs.items() if k != "prompt"}
        rest_kwargs["state"] = state
        print(
            f"[MiniMax-H3 int8_seq] Generating workflow={workflow} frames={num_frames} ({num_frames/24:.2f}s @24fps) "
            f"canvas={call_kwargs.get('width', 'auto')}x{call_kwargs.get('height', 'auto')} steps={steps} seed={seed}...",
            flush=True,
        )
        t_gen = time.time()
        results = rest(**rest_kwargs)
        gen_sec = round(time.time() - t_gen, 2)
    else:
        pipe, active_mode, load_sec = load_minimax_h3_pipeline(workflow, active_mode, hf_cache=hf_cache)
        print(
            f"[MiniMax-H3] Generating workflow={workflow} frames={num_frames} ({num_frames/24:.2f}s @24fps) "
            f"canvas={call_kwargs.get('width', 'auto')}x{call_kwargs.get('height', 'auto')} steps={steps} seed={seed}...",
            flush=True,
        )
        t_gen = time.time()
        results = pipe(**call_kwargs)
        gen_sec = round(time.time() - t_gen, 2)

    out_p = Path(output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    encode_video(
        results["videos"][0],
        fps=24,
        output_path=str(out_p),
        audio=results["audio"][0],
        audio_sample_rate=results["sampling_rate"],
    )

    # Probe output with ffprobe if available
    probe_meta: dict[str, Any] = {}
    try:
        raw = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "stream=codec_type,codec_name,width,height,sample_rate,channels",
                "-show_entries",
                "format=duration,size",
                "-of",
                "json",
                str(out_p),
            ],
            text=True,
        )
        probe_meta = json.loads(raw)
    except Exception:
        pass

    summary = {
        "ok": True,
        "model_id": MODEL_ID,
        "workflow": workflow,
        "quant_mode": active_mode,
        "gpu": torch.cuda.get_device_name(0),
        "num_frames": num_frames,
        "fps": 24,
        "sampling_rate": int(results["sampling_rate"]),
        "steps": int(steps),
        "seed": int(seed),
        "load_elapsed_sec": load_sec,
        "gen_elapsed_sec": gen_sec,
        "output_path": str(out_p),
        "size_mb": round(out_p.stat().st_size / (1024 * 1024), 2),
        "ffprobe": probe_meta,
    }
    print(f"H3_RESULT_JSON={json.dumps(summary, ensure_ascii=False)}", flush=True)
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description="Remote Colab Worker for MiniMax-H3 (Hailuo 3.0)")
    ap.add_argument("--check-only", action="store_true", help="Probe GPU/RAM/Disk & MiniMax-H3 imports/config only")
    ap.add_argument("--no-hub-check", action="store_true", help="Skip Hugging Face metadata check in --check-only")
    ap.add_argument("--workflow", default="auto", choices=["auto", "t2va", "fl2va", "ref2va"])
    ap.add_argument("--prompt", default="")
    ap.add_argument("--output", default="/content/minimax_h3_out.mp4")
    ap.add_argument("--duration", type=float, default=5.0)
    ap.add_argument("--aspect", default="9:16", choices=["9:16", "16:9", "1:1", "3:4", "4:3"])
    ap.add_argument("--quality", default="fast", choices=["fast", "hd"])
    ap.add_argument("--width", type=int, default=None)
    ap.add_argument("--height", type=int, default=None)
    ap.add_argument("--steps", type=int, default=30)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--quant", default="auto", choices=["auto", "bf16", "int8", "int8_seq"])
    ap.add_argument("--image", default=None)
    ap.add_argument("--last-image", default=None)
    ap.add_argument("--ref-image", action="append", default=[])
    ap.add_argument("--ref-video", action="append", default=[])
    ap.add_argument("--ref-audio", action="append", default=[])
    ap.add_argument("--hf-cache", default=None)
    args = ap.parse_args()

    if args.check_only:
        wf = "t2va" if args.workflow == "auto" else args.workflow
        res = probe_environment(workflow=wf, verify_hub_config=not args.no_hub_check)
        sys.exit(0 if res.get("ok") else 1)

    if not args.prompt.strip():
        ap.error("--prompt is required unless --check-only is specified")

    run_generation(
        workflow=args.workflow,
        prompt=args.prompt,
        output_path=args.output,
        duration=args.duration,
        aspect=args.aspect,
        quality=args.quality,
        width=args.width,
        height=args.height,
        steps=args.steps,
        seed=args.seed,
        quant=args.quant,
        image_path=args.image,
        last_image_path=args.last_image,
        ref_images=args.ref_image,
        ref_videos=args.ref_video,
        ref_audios=args.ref_audio,
        hf_cache=args.hf_cache,
    )


if __name__ == "__main__":
    main()
