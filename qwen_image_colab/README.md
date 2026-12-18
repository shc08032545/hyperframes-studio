# Qwen-Image-2.1 & Turbo on Google Colab CLI

ชุดเครื่องมือรัน **Qwen-Image-2.1 (`Qwen/Qwen-Image-2.1` & `Qwen/Qwen-Image-2.1-Turbo`)** แบบ Headless ผ่าน `google-colab-cli` บน **Colab L4 (22 GB VRAM • 2.73 CU/hr)** — ไม่มี safety filter ในตัว รองรับ Text-to-Image, Image Editing / Multi-Reference สูงสุด **10 รูป** และ **Native Transparent PNG (RGBA)**

## คำสั่งใช้งาน (`qwen-image`)

### 1. เจนรูปไว 8-Step (`turbo`, ค่าเริ่มต้น 9:16 1K)
```bash
qwen-image \
  --variant turbo \
  --prompt "Cinematic photo of a Bangkok street food stall in neon rain at night, sharp film grain, realistic lighting" \
  --aspect 9:16 --resolution 1k --gpu L4 --upload-drive
```

### 2. เจนรูปความละเอียดสูง 2K (`base` 40 steps หรือ `turbo` 2K)
```bash
qwen-image --variant base --prompt "..." --aspect 9:16 --resolution 2k --gpu L4 --upload-drive
```

### 3. แก้รูป / คุมหน้าตัวละคร (รับรูปอ้างอิงสูงสุด 10 รูป)
```bash
qwen-image \
  --variant turbo \
  --image /path/to/character.jpg \
  --image /path/to/location.jpg \
  --prompt "Place the person from the first image standing inside the scene of the second image, cinematic lighting" \
  --gpu L4 --upload-drive
```

### 4. เจนภาพพื้นหลังโปร่งใสแท้ (`--rgba` 4-channel PNG สำหรับไดคัต/สติกเกอร์)
```bash
qwen-image --variant turbo --rgba --prompt "Vintage brass compass with glowing dial" --aspect 1:1 --gpu L4
```

### 5. เปิด session ค้างไว้เจนหลายรูปติดกัน (ไม่เสียเวลาโหลดน้ำหนัก ~33 GB ใหม่)
```bash
qwen-image --variant turbo --prompt "Scene 1..." --keep-session
qwen-image --session qimg-xxxxxx --skip-install --keep-session --prompt "Scene 2..."
qwen-image --stop-session qimg-xxxxxx
```
