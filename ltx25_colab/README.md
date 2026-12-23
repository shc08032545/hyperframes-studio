# 🎬 LTX-2.5 (22B Audio+Video) — 1080p-ONLY Colab Production Engine

ระบบสร้างวิดีโอสมจริงระดับภาพยนตร์ + เสียงซิงก์ในตัว ด้วย **Lightricks LTX-2.5 (22B Distilled `UD-Q4_K_XL` GGUF + Gemma-4-12B + Video/Audio VAE + 2× Latent Spatial Upscaler)** จากคลัง `unsloth/LTX-2.5-GGUF` (Ungated 100%, ไม่ใช้ HF Token)

## 🔒 กฎเหล็ก 1080p เท่านั้น (Strict 1080p-ONLY Gate)
ทุกไฟล์ที่ส่งออกจาก `ltx25-video` ผ่านด่านตรวจ `ffprobe` + 3-Frame Luma/NaN Guard ทั้งฝั่ง Colab และฝั่งเครื่องหลัก บังคับความละเอียดเป๊ะ **Full HD 1080p** เท่านั้น:
- **9:16 แนวตั้ง:** `1080×1920` (24fps + AAC 48kHz Stereo)
- **16:9 แนวนอน:** `1920×1080` (24fps + AAC 48kHz Stereo)
- **1:1 จัตุรัส:** `1080×1080` (24fps + AAC 48kHz Stereo)

### ระบบปรับตามการ์ดจออัตโนมัติ (Adaptive 1080p Pipeline)
| GPU บน Colab | วิธีเรนเดอร์ 1080p | เวลาเฉลี่ย/คลิป (5 วิ) |
|---|---|---|
| **L4 (22.5 GB) / A100 (40–80 GB)** | **Native 1080p 100%:** Stage 1 `544×960` → 2× Latent Upscaler → Stage 2 `1088×1920` → ครอปไร้สูญเสีย 4px → **`1080×1920`** | ~4–6 นาที |
| **T4 High-RAM (15 GB, Fallback)** | Stage 1 `352×640` → 2× Latent Upscaler → Stage 2 `704×1280` → ปิด ComfyUI คืน VRAM แล้วรัน **Real-ESRGAN (`realesr-general-x4v3` FP16 GPU)** ในเซสชันเดียวกัน → **`1080×1920`** พร้อมเสียงเดิม | ~19 นาที (+15 วิ upscale) |

*(ต้องการบังคับเฉพาะ L4/A100 ไม่ Fallback ลง T4 ให้เติม `--strict-native-gpu`)*

---

## 🚀 คำสั่งใช้งานหลัก (`ltx25-video`)

### 1. Image-to-Video (I2V 1080p — แนะนำคู่ภาพจาก `krea2-image`)
```bash
ltx25-video \
  --image ./scene03_hulagu.png \
  --prompt "35mm cinema film footage, Hulagu Khan on warhorse..." \
  --audio-prompt "cold steppe wind, leather reins creaking, horse breathing, no music" \
  --aspect 9:16 --duration 5 \
  --out ./scene03_1080p.mp4
```

### 2. Text-to-Video (T2V 1080p — ไม่มีรูปอ้างอิง)
```bash
ltx25-video \
  --prompt "35mm cinema film footage, dawn mist over ancient Baghdad..." \
  --audio-prompt "distant desert wind, flowing river water, subtle morning ambience" \
  --aspect 9:16 --duration 5 \
  --out ./baghdad_1080p.mp4
```

### 3. Batch หลายฉากใน 1 Colab Session (โหลดโมเดล 43 GB ครั้งเดียว!)
สร้างไฟล์ `jobs.json`:
```json
[
  {
    "id": "scene_01",
    "image": "/path/to/scene_01.png",
    "prompt": "35mm cinema... Audio: ...",
    "aspect": "9:16",
    "duration": 5,
    "seed": 101
  },
  {
    "id": "scene_02",
    "image": "/path/to/scene_02.png",
    "prompt": "35mm cinema... Audio: ...",
    "aspect": "9:16",
    "duration": 5,
    "seed": 102
  }
]
```
แล้วรัน:
```bash
ltx25-video --manifest jobs.json --out-dir ./outputs_1080p --drive-folder-id <DRIVE_FOLDER_ID>
```

### 4. คำสั่งตรวจระบบ & ปิด GPU
```bash
# ทดสอบความพร้อม GPU/VRAM/RAM/Disk (ปิด GPU คืนอัตโนมัติ)
ltx25-video --setup-test --gpu L4

# ปิด Colab GPU ที่ค้างทั้งหมดทันที
ltx25-video --stop-all
```

## 📱 คำสั่งด่วนใน Telegram (`@lucariooobot`)
- `/ltx` — เปิดเมนู **🎬 LTX-2.5 1080p**
- `/ltx <พรอมป์>` — สั่งเจนคลิป T2V 1080p (`1080×1920`) ทันที
- ส่งรูป + พิมพ์แคปชันพรอมป์หลังเลือกโหมด I2V → เจนคลิป 1080p จากรูปนั้นทันที
