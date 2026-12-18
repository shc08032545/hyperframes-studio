# MiniMax-H3 (Hailuo 3.0) on Google Colab CLI

ชุดเครื่องมือรัน **MiniMax-H3 (`MiniMaxAI/MiniMax-H3`)** แบบ Headless ผ่าน `google-colab-cli` (`colab`) สร้างวิดีโอ 24 FPS พร้อมเสียง Stereo 32 kHz ในรอบเดียว (รองรับครบทั้ง 3 โหมด: `t2va`, `fl2va`, `ref2va`)

## สิ่งที่ทดสอบและยืนยันแล้วบน Google Colab จริง

- **PyPI Install (ไม่เสียเวลา clone git):** `diffusers 0.43.0`, `transformers 5.27.1`, `torch 2.14.1+cu130`, `torchao 0.18.0`, `av 19.1.0`, `soundfile 0.14.0`, `huggingface_hub 2.8.0` (ติดตั้งเสร็จใน ~39 วินาที)
- **Pipeline Check:** `MiniMaxH3ModularPipeline` + `MiniMaxH3Blocks` + `MiniMaxH3ImageReference/VideoReference/AudioReference` + `Qwen3VLForConditionalGeneration` ผ่านครบ 14/14 สัญลักษณ์
- **Colab GPU ที่ทดสอบจริงบนบัญชีนี้:**
  - **NVIDIA L4** (`22.03 GB VRAM`, `52.96 GB RAM`, `235.2 GB Disk ฟรี`, `2.73 CU/hr`) — เปิดติดทันที ใช้โหมด `int8_seq` (โหลด Qwen3-VL เข้ารหัส Prompt → คืน RAM → โหลด Transformer+VAE แบบ INT8 streamed offload ใช้ RAM สูงสุด ~36 GB)
  - **NVIDIA A100** (`40/80 GB VRAM`, `83.5+ GB RAM`) — รองรับเมื่อมี capacity ว่าง ใช้โหมด `int8` หรือ `bf16` (A100 80GB)
  - **G4 / H100** — ต้องใช้สิทธิ์ Colab tier ที่รองรับ (ระบบจะ fallback อัตโนมัติหากถูกปฏิเสธหรือ HTTP 503)

## คำสั่งใช้งาน (`minimax-h3`)

ติดตั้ง wrapper ไว้ที่ `~/.local/bin/minimax-h3` เรียกใช้ได้จากทุกโฟลเดอร์:

### 1. เช็กยอด Colab Compute Units & Session ที่เปิดอยู่
```bash
minimax-h3 --status
```

### 2. ทดสอบติดตั้งและตรวจฮาร์ดแวร์ (ปิด GPU อัตโนมัติหลังตรวจเสร็จ)
```bash
minimax-h3 --setup-test --gpu L4
# หรือเจาะจง A100 (fallback อัตโนมัติถ้า 503)
minimax-h3 --setup-test --gpu A100
```

### 3. Text → Video + 32kHz Stereo Audio (`t2va`)
```bash
minimax-h3 \
  --workflow t2va \
  --prompt "Cinematic rain at a Bangkok night street market, warm neon reflections on wet asphalt, sizzle of street wok and soft rain ambiance" \
  --aspect 9:16 --quality fast --duration 5 --steps 30 \
  --gpu A100 --upload-drive
```

### 4. First/Last Keyframe → Video + Audio (`fl2va`)
```bash
minimax-h3 \
  --workflow fl2va \
  --image /path/to/start_frame.jpg \
  --prompt "Slow cinematic dolly push-in, gentle breeze moving hair, soft ambient room tone" \
  --duration 5 --gpu A100 --upload-drive
```

### 5. Omni-Reference (คุมหน้าตัวละคร + ฉาก + เสียง สำหรับหนังสั้น 9:16) (`ref2va`)
รองรับรูปอ้างอิงสูงสุด 9 รูป (`<Picture 1>`, `<Picture 2>`, ...), วิดีโอ 3 คลิป (`<Video 1>`), เสียง 3 ไฟล์ (`<Audio 1>`):
```bash
minimax-h3 \
  --workflow ref2va \
  --ref-image /path/to/char_sheet.jpg \
  --ref-image /path/to/location.jpg \
  --prompt "<Picture 1> stands inside <Picture 2>, turns slowly toward the camera with a tense expression, realistic Thai ambient sound" \
  --aspect 9:16 --quality fast --duration 8 --gpu A100 --upload-drive
```

### 6. ประหยัดเวลาโหลดน้ำหนักโมเดล 124 GB ด้วย `--keep-session`
น้ำหนักโมเดล 1 workflow อยู่ที่ ~124 GB (61.7 GB Transformer + 62.1 GB Qwen3-VL) หากจะเจนหลายคลิปติดกันให้เปิดค้างไว้แล้วใช้ `--session`:
```bash
# คลิปแรก: เปิดค้างไว้
minimax-h3 --workflow t2va --prompt "..." --gpu A100 --keep-session

# คลิปถัดไป: ใช้ session เดิม (ไม่ต้องลงแพ็กเกจและไม่ต้องโหลดน้ำหนักใหม่!)
minimax-h3 --session h3-xxxxxx --skip-install --keep-session --workflow t2va --prompt "..."

# เสร็จงานแล้วปิด GPU ทันที!
minimax-h3 --stop-session h3-xxxxxx
# หรือปิดทั้งหมด
minimax-h3 --stop-all
```

## ข้อควรทราบ
- MiniMax-H3 เป็นโมเดล guidance-distilled จึง **ไม่มี** `negative_prompt` และ `guidance_scale`
- ขนาดภาพต้องหาร 32 ลงตัว (`--quality fast` = `544×960` เร็วกว่า `hd` `768×1344` ~2.3 เท่า)
- MiniMax H3 Community License อนุญาตการใช้งานในประเทศไทย (หมายเหตุ: เครื่อง Google Colab อาจรันในภูมิภาค US/EU ตามการจัดสรรของ Google)
