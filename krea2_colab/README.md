# Krea 2 (FP8) + Realism LoRA on Google Colab CLI

Photorealistic film-grade image generation replacing `Qwen-Image-2.1` as the default photorealistic image engine.

## Models (100% Ungated — Zero HF Token Required)
- **Base DiT:** `Comfy-Org/Krea-2`
  - `krea2_turbo_fp8_scaled.safetensors` (`13.14 GB`, 10 steps, CFG `1.0` — fast default)
  - `krea2_raw_fp8_scaled.safetensors` (`13.14 GB`, 30 steps, CFG `4.0` — max detail)
- **Text Encoder:** `qwen3vl_4b_fp8_scaled.safetensors` (`5.24 GB`, `CLIPLoader type="krea2"`)
- **VAE:** `qwen_image_vae.safetensors` (`0.25 GB`)
- **Realism LoRA:** `gokaygokay/Krea-2-Realism-LoRA` (`krea2_realism_lora.safetensors`, default strength `0.85`)

## Quick Usage
```bash
# Fast 10-step photorealistic 9:16 image (auto-stops Colab GPU after completion)
krea2-image --prompt "Candid 35mm film still..." --aspect 9:16 --gpu L4 --out /tmp/shot.png

# Ultra-detail 30-step RAW FP8 mode
krea2-image --prompt "..." --variant raw --aspect 9:16 --realism-strength 0.85

# Batch JSON manifest in one warm Colab session
krea2-image --manifest jobs.json --out-dir ./outputs --drive-folder-id <DRIVE_ID>

# Emergency stop all Colab GPUs
krea2-image --stop-all
```
