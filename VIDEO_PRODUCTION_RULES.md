# 🎬 HyperFrames Studio — กฎเหล็กการทำคลิป v12.0 (`/plan` → `/teamwork` → `/create` → `/compact`)

เอกสารกติกาถาวรสำหรับการผลิตสารคดีสืบสวน/ข่าวร้อน/ประวัติศาสตร์ 9:16 (30fps) ด้วย **HyperFrames Studio v12.0 (True Cartography + Animated SVG Cutaways + Real HD Video B-Roll + 2.5D Depth-Mask + Apex Motion Collage)** ระดับสตูดิโอ **Vox / Johnny Harris / Kurzgesagt / MagnatesMedia**

---

## 🚀 เครื่องยนต์หลัก v12.0 (`v12_engine/`) ผสาน `v11_engine/`

1. **🗺️ True Cartography 77 จังหวัดไทย v12.3 Clarity-First (`v12_engine/cartography_pro.py` + `v12_engine/data/thailand_provinces.geojson`):**
   - พื้นหลังแผนที่สะอาดระดับสตูดิโอ (`style="editorial_clarity"` น้ำทะเลน้ำเงินเข้ม/แผ่นดินเทาหินชนวน + ถนนจาง 19% + ป้ายต่างชาติ 0%) ซ้อน **แผนที่ย่อยประเทศไทย 77 จังหวัด (Mini-Locator)** + ระยะห่าง กทม. + Spotlight Scrim เน้นจังหวัดหลัก
   - หมุดลำดับเลขเรื่องเล่า **`1 → 2 → 3`** ฟอนต์ `Prompt` 23px/17px + ตัวแก้การซ้อนทับอัตโนมัติ + เส้นทางแม่น้ำ/ถนน + ลูกศรนำทาง + กล้องแพนมุมนุ่มนวล (`gentle_editorial`) + **ไร้กรอบขยายดาวเทียม 10 เท่าให้จอโล่ง (`show_loupe=False` ค่าเริ่มต้น)** + `layout_qa` ภาษาไทยล้วน 100% (y ≤ 1385px)
2. **⚙️ Animated SVG Forensic Cutaways (`v12_engine/svg_explainer_engine.py`):**
   - แผนภาพผ่าตัดกลไกวิศวกรรม/ธรณีวิทยา **ขยับจริงทุกชิ้นส่วน 30fps** (เช่น เตาเผาหมุน 1,200°C + เปลวไฟ + เกจ์ความร้อนวิ่งสด + ฟองหอดักคลอรีน หรือ บ่อบาดาลลึก 50 ม. + สายสารพิษซึมลงชั้นหิน + มิเตอร์ความลึก)
3. **🎥 Real HD Motion Video B-Roll (`v12_engine/video_broll_engine.py`):**
   - ดึงคลิปวิดีโอเคลื่อนไหว HD จริงจาก Wikimedia Commons Video (ฟรี ไร้ API Key) และรองรับ Pexels/Pixabay API เมื่อตั้งคีย์ แปลงเป็น 9:16 30fps คีย์เฟรมทุก 0.5 วิ (`-g 15`) พร้อมตรวจ PHash v2.0 `0%` ซ้ำ
4. **🎬 2.5D Depth-Mask Title (`v12_engine/depth_text_mask.py`):**
   - ใช้ `Depth-Anything-V2-Small` + OpenCV Guided Filter แยกฉากหน้าอัตโนมัติ ให้พาดหัวยักษ์ซ้อน **หลังวัตถุจริง** (ปล่องควัน, ตึก, ภูเขา) อย่างคมกริบ
5. **🔥 ผสานครบ 6 ระบบ `v11_engine/`:** 3D Parallax 30fps (`depth_parallax_3d.py`), PHash Registry v2.0 (`fresh_footage_engine.py`), Thai Forced Alignment (`thai_word_align.py`), Cinema Color Grading (`cinema_color_grade.py`), MapLibre 3D (`maplibre_3d_engine.py`), และลายเซ็น Motion Collage EP.03

---

## 🔒 มาตรฐานกลางเดียวกันทุกตอน — เช็กลิสต์กฎเหล็กห้ามลืม 10 ข้อ (Single Source of Truth: `v12_engine/episode_standard.py` + Auto-Blocked ใน `qa_checker.qa_pre_render()`)

> **⚠️ กฎเหล็กแก้ปัญหางานเพี้ยนข้ามตอน:** ทุกตอนตั้งแต่ **EP.21 เป็นต้นไป** ห้ามเขียน CSS/JS ซับและ Collage ใหม่เองจากศูนย์ — **ต้อง `import v12_engine.episode_standard`** เพื่อใช้ฐาน CSS/HTML/JS ชุดเดียวกัน 100% ทุกตอน!

1. **จบด้วยคำถามปลายเปิดอย่างเดียว:** ห้ามพูดหรือขึ้นป้าย `"คอมเมนต์มาเลยครับ"`, `"พิมพ์ใต้คลิป"`, `"กดไลก์กดติดตาม"` เด็ดขาด (บล็อกทั้งใน `retention_physics.py` และ `qa_checker.py`)
2. **ซับไตเติลไร้กล่อง 100% + ขอบดำหนา + ไฮไลต์วิ่งทีละคำ (`.sub-tok`):** ห้ามใส่ `background` หรือ `border` รอบซับเด็ดขาด ใช้ตัวอักษรลอย `56px Prompt ExtraBold` ขอบดำหนา `-webkit-text-stroke: 11px` + `paint-order: stroke fill` + ไฮไลต์สว่างทีละคำ (`.sub-tok.on` + คำสำคัญสีทอง `.sub-tok.acc`) จาก `episode_standard.py`
3. **ล็อกตำแหน่งซับ `bottom: 355px` คงที่ 100% ทุกเฟรม (ZERO JUMP):** ห้ามเขียน JS `.style.bottom` / `.style.top` เลื่อนซับลงล่าง ทุกแผนที่ GeoJSON และ SVG ผ่าตัดต้องจบสูงกว่า `y <= 1400px`
4. **ห้ามมี Top HUD Bar ลอยด้านบน + อ้างอิงชื่อสำนักข่าวบน `.dossier` และ `.src-credit` ทุกจุด:** พื้นที่ด้านบนจอต้องสะอาดไร้ป้ายลอย (`#scene-credit-pill` / `#top-hud` ถูกบล็อก!) — แสดงชื่อสำนักข่าว+วันที่บนหัวแฟ้ม `.dossier` และติด `.src-credit` ตรงมุมภาพ `.polaroid`/แผนที่/SVG (`y <= 1385px`)
5. **100% ภาษาไทยบนหน้าจอ (`stray_english: []`):** ห้ามหลุดคำอังกฤษหรืออักษรย่อบนจอ/HUD (เช่น `SATELLITE INTEL`, `CORRIDOR DISTANCE`, `vs`, `EEC`, `E-Waste`) — ใช้ไทยล้วน 100%
6. **ห้ามใช้ CSS ต้องห้าม:** ห้ามมี `backdrop-filter:`, `transition:` (แม้แต่ `transition: none;`), หรือ `z-index` ติดลบ
7. **ป้ายแผนที่หันเข้ากลางจอห่างขอบ `>= 88px` + แบ่งซับสมดุล `3–6` คำ/จอ:** ห้ามข้อความแผนที่ตกขอบตอนกล้อง 3D ซูม และห้ามตัดซับทิ้งเศษ 1 คำสั้นโดดๆ (`<= 5` ตัวอักษร)
8. **ตัดภาพไวตามคำพูด (`1.8–3.8 วิ/ช็อต`, ห้ามแช่เกิน `4.0 วิ`) + ไร้ภาพซ้ำข้ามตอน (`PHash v2.0 == 0`):** คลิปพื้นหลัง `bg_master.mp4` ต้องตัดเปลี่ยนจังหวะ `26–38` ช็อตตลอดเรื่อง (3D Parallax + Real HD B-Roll + ภาพข่าวสด Ken Burns) + มีครบทั้งแผนที่ 77 จังหวัด, ผ่าตัด SVG 30fps, 2.5D Depth-Mask, และกราฟ/ตัวเลขวิ่ง
9. **บังคับผ่าน `qa_checker.qa_pre_render()` (`ok: true`, `issues: []`) + รวมพื้นหลังเป็น 1 แทร็ก `bg_master.mp4` (`<= 2 <video>`):** ห้ามเรนเดอร์ถ้าไม่ผ่านครบทุกข้อ และหั่นพื้นหลังช่วงละ `11.75 วิ` (`-f 30 -w 1 -q draft --video-frame-format=jpg`) ก่อนเกรดสี `investigative_dark` (`-preset veryfast -crf 23`, `< 45 MB`, ฝังปก A `attached_pic=1`)
10. **เสียงและส่งมอบมาตรฐานเดียวทุกตอน:** `3.8 Flash TTS Puck` (`v1beta`, `temp=1`, `tempo=1.0`, NO rubberband) • `-14 LUFS` • Beat Drop `0.34 วิ` • Verbatim Audio QC ≥ `9/10` ทั้ง Raw / Master / Final MP4 • ปก A/B ฟอนต์ `Prompt-ExtraBold` อยู่ในกรอบ `3:4 Safe Zone` • ส่ง MP4 เข้าแชท Telegram + Drive + **3 กล่อง Copy (Title สั้น + 5 Hashtags)**!

---

## 🧭 โครงสร้าง 4 ขั้นตอนบังคับ (`/plan` → `/teamwork` → `/create` → `/compact`)

### 1. `/plan` — วางแผนการผลิต & ตรวจข้อเท็จจริงชั้นต้น (Pre-Production Gate)
1. **เช็กไม่ซ้ำ:** ตรวจ [EPISODE_TRACKER.md](./EPISODE_TRACKER.md) ก่อนทุกครั้ง ห้ามทำหัวข้อซ้ำตอนเก่า
2. **ข้อเท็จจริงชั้นต้น 100%:** ค้นข่าวจริงวันนี้/ล่าสุดจากแหล่งน่าเชื่อถืออย่างน้อย 2–3 แหล่ง (Thai PBS / The Active / NationTV / กรมโรงงานฯ / กรมควบคุมโรค ฯลฯ) และเปิดอ่านเนื้อหาจริงก่อนเขียนบท ห้ามเดาตัวเลข
3. **ล็อก 3 Killer Numbers เท่านั้น:** จำกัดตัวเลขหลักให้จำง่ายสูงสุด 3 ตัวเลขต่อคลิป (เช่น `2.5 เท่า`, `125 คน`, `94 ราย`)
4. **วางโครงสร้างเล่าเรื่อง 90–105 วินาที (ห้ามเกิน `118s`):**
   - `0–3 วิ` **Shock Hook + 2.5D Depth-Mask Title** (ผ่าน `retention_physics.score_hook_ab()` ชนะชัดเจน)
   - **Act 1–2:** ปูเหตุการณ์ + หลักฐาน + **แผนที่ True Cartography GeoJSON 77 จังหวัดไทย (Clarity-First ไม่มีกรอบขยายดาวเทียม)**
   - **Mid-Video (`~45–55 วิ`):** **0.34s Beat Drop + Impact Strobe 130px** เฉลยจุดหักมุม + **Animated SVG Cutaway** อธิบายกลไกลึก
   - **Act 4–5:** **Real HD Motion Video B-Roll** + ต้นตอ + สรุป 3 ตัวเลข + **คำถามปลายเปิดชวนคิดอย่างเดียว (Pure Open-Ended Question Only)** — **ห้ามพูดหรือขึ้นป้าย `"คอมเมนต์มาเลยครับ"` / `"พิมพ์มาคุยกัน"` / `"กดไลก์กดติดตาม"` เด็ดขาด!**
5. **แจ้งแผนให้ผู้ใช้เห็นก่อนลุย** (สรุปหัวข้อ, 3 ตัวเลข, และรายชื่อทีม Agent)

---

### 2. `/teamwork` — จัดหน้าที่ Multi-Agent ทำงานคู่ขนาน (Parallel Execution)
แบ่งงานออกเป็น 3–4 บทบาทชัดเจน (ห้ามแก้ไขไฟล์ทับกันเด็ดขาด):
- **🎙️ Agent #1 — Audio & Script Engineer (`invoke_subagent`, `workspace: inherit`):**
  - เขียนบทพากย์ **19 บรรทัด** (`~1,120–1,200` ตัวอักษรไทย เพื่อคุมความยาว **`88–104 วิ`**)
  - **กฎเหล็กบทพากย์ (Strict Audio Lock):** ไทยล้วน 100%, **ห้ามใส่เลขอารบิก / อักษรย่ออังกฤษ / เครื่องหมาย `ฯ`** ใน `SPOKEN_LINES` (สะกดคำอ่านเต็ม เช่น `จีพีเอส`, `อาร์โอ`, `สองเท่าครึ่ง`)
  - **กฎเหล็กตอนจบ (Pure Open-Ended Ending — ล็อกถาวร):** บรรทัดสุดท้ายต้องจบด้วย **คำถามปลายเปิดชวนคิดอย่างเดียว** แบบสารคดี Vox / Johnny Harris **ห้ามพูดคำว่า `"คอมเมนต์มาเลยครับ"`, `"คอมเมนต์มาคุยกัน"`, `"พิมพ์ใต้คลิป"`, `"กดไลก์กดติดตาม"` เด็ดขาด!** (ตรวจผ่าน `retention_physics.simulate_retention_curve()` → `has_banned_outro_cta == False`)
  - เจนเสียง 1-Pass ด้วย **`google-genai` SDK (`v1beta`) • `gemini-3.8-flash-tts` • `Puck` • `temperature=1` • `tempo=1.0`** (ห้ามใช้ `rubberband`)
  - รัน Forced Alignment (`thai_word_align.py` + **`[ALIGN GUARD]`**) ตัดช็อตเร็ว **`1.8–3.5 วิ/ช็อต`** (`32–40` คัต)
  - มาสเตอร์เสียง **`-14 LUFS`** พร้อม **Beat Drop `0.34 วิ`** ก่อนจุดหักมุม + 12 SFX
  - **บังคับ Verbatim Audio QC ≥ `9/10`** (`prompt_leak_detected: false`) ทั้งเสียงดิบและเสียงมาสเตอร์
- **🗺️ Agent #2 — Cartography, Cutaway & B-Roll Engineer (`invoke_subagent`, `workspace: inherit`):**
  - ตั้งค่า `hyperframes.json` (`0.10.15`, `30fps`, `1080×1920`) และ `package.json`
  - สร้างแผนที่ **True Cartography GeoJSON 77 จังหวัด v12.3 Clarity-First + เส้นทาง/หมุดเลข 1→2→3 (`show_loupe=False`)** (`v12_engine/cartography_pro.py`)
  - สร้าง **Animated SVG Forensic Cutaway** 1–2 ฉาก (`v12_engine/svg_explainer_engine.py`)
  - ดึง **Real HD Motion Video B-Roll** 3–5 คลิป (`v12_engine/video_broll_engine.py`) + ภาพข่าว/สถานที่จริงสดใหม่ 25+ ภาพ และตรวจ **PHash Registry v2.0 (`fresh_footage_engine.check_freshness`) ให้ `duplicate_count == 0`**
  - สร้าง **2.5D Depth-Mask Title** (`v12_engine/depth_text_mask.py`) และ **3D Parallax 30fps** 8–10 ช็อต (`v11_engine/depth_parallax_3d.py`) ไร้ป้ายภาษาต่างประเทศกวนตา
- **🎬 Lead Producer (Main Agent — ผู้กำกับหลัก):**
  - คุมศิลป์ **v12.0 Motion Collage**, ตรวจ Contact Sheet 8 เฟรม & ปก A/B ด้วยตาจริง, เรนเดอร์, เกรดสี, รัน Final QA และส่งมอบงาน

---

### 3. `/create` — ประกอบงาน เรนเดอร์ ตรวจ QA และส่งมอบครบชุด
1. **ประกอบ `index.html` แบบ v12.0 (ห้ามทำภาพนิ่งลอยๆ เรียบๆ เด็ดขาด!):**
   - **🗺️ v12.0 Core Visuals:** แผนที่ GeoJSON 77 จังหวัด v12.3 Clarity-First (≥ 1 ฉาก, ไร้กรอบขยายดาวเทียม), Animated SVG Cutaway ขยับจริง (≥ 1 ฉาก), Real HD Video B-Roll เคลื่อนไหวจริง (≥ 2 ช็อต), และ 2.5D Depth-Mask Title (≥ 1 ฉาก)
   - **✂️ Cutout Collage:** แฟ้มข่าวกระดาษ `.dossier` + ไฮไลต์เหลืองปาดทับ `.hl-bar` (≥ 4 จุด) + โพลาลอยด์แปะเทป `.polaroid` + `.tape` + `.boil` กระตุกทุก `0.16s` (≥ 6 ใบ) + แถบสแกน `.xray-bar` (≥ 2 จุด)
   - **⚡ Dynamic Impact FX:** `filmBurn()` แสงวาบเปลี่ยนองก์ (5–7 ครั้ง) + `impactStrobe()` พาดหัวยักษ์ `130px` กระแทกเต็มจอ 2 ครั้ง (รวมจุด Beat Drop) + `camShake()` + Zoom-Whip Transitions
   - **🔤 Kinetic Text Motion:** `rollCounter()` ตัวเลขวิ่งนับขึ้น 3 จุด + กราฟแท่งเปรียบเทียบวิ่งจริง + ตราประทับ `.stamp-red` กระแทก + การ์ดสรุป 3 ตัวเลขเด้งทีละใบ + **ฉากจบการ์ด 2 มุมมองพร้อมแถบคำถามปลายเปิด (ห้ามใส่ปุ่ม CTA "คอมเมนต์มาเลย!" เด็ดขาด!)**
   - **🔒 กฎเหล็กล็อกตำแหน่ง Subtitle ถาวร (ZERO JUMP — ล็อกถาวรทุกตอน!):**
     - `#sub-wrap` ต้อง **ล็อกตำแหน่งคงที่ไว้ที่ `bottom: 355px` (`margin: 0 9px`, ภาษาไทย 100%, ไม่มีแถบ HUD ด้านบน)** ตลอด 100% ของความยาวคลิป!
     - **ห้ามเขียน JS เปลี่ยน `subWrap.style.bottom` / `top` หรือทำให้ซับกระโดดลงล่างสุดเด็ดขาด** ไม่ว่าจะอยู่ฉากแผนที่ GeoJSON, ฉากผ่าตัด SVG, หรือฉากกราฟใดๆ!
     - **ทุกฉากแผนที่ / SVG ผ่าตัด / การ์ดข้อมูล** ต้องออกแบบให้อยู่สูงกว่า `y <= 1400px` เพื่อเว้นช่องซับ `bottom: 355px` ว่าง 100% ตลอดทั้งคลิป!
   - **📰 กฎเหล็กอ้างอิงสำนักข่าว & ป้ายที่มาภาพ (Mandatory Source Attribution — ล็อกถาวรทุกตอน!):**
     - **ทุกแฟ้มข่าว `.dossier` (News Clipping):** ต้องแสดงชื่อ **สำนักข่าว/หน่วยงานต้นทาง + วันที่จริง** ชัดเจนบนหัวการ์ด (เช่น `📰 แหล่งข่าว: ข่าวสด • 5 ธ.ค. 2569`, `📰 แหล่งข่าว: Thai PBS`, `🏛️ ที่มา: กมธ.การที่ดินฯ / TP Channel`) ห้ามใส่แค่คำกว้างๆ โดยไม่ระบุชื่อสำนักข่าว!
     - **ทุกภาพข่าว / คลิปอ้างอิง / สถิติ / ภาพจำลอง:** ต้องติดป้ายเครดิต `.src-credit` ชัดเจน (เช่น `ที่มา: ข่าวสด`, `ข้อมูล: มูลนิธิบูรณะนิเวศ`, `ภาพ: Wikimedia Commons`, `ภาพจำลองประกอบเหตุการณ์`) ให้ดูน่าเชื่อถือระดับสารคดีมืออาชีพเหมือน EP.03 / EP.17 / EP.18!
     - **บังคับผ่าน `qa_checker.qa_pre_render()`** (ตรวจล็อก `bottom: 355px` + ห้าม JS เลื่อนซับ + ตรวจป้ายอ้างอิงสำนักข่าว `.src-credit`/`ที่มา:`/`แหล่งข่าว:`) และ **`hyperframes lint: 0 errors, 0 warnings`** (รวม `<video>` พื้นหลังเป็น 1 แทร็ก `bg_master.mp4` + `autoAlpha` เพื่อเรนเดอร์เร็ว 12×)
2. **สร้างปก A/B & ตรวจด้วยตาจริงก่อนเรนเดอร์ (Visual QA Gate):**
   - สร้าง Cover A/B + `cover_ab_safezone_preview.jpg` (ตรวจให้อยู่ในกรอบ 3:4 Safe Zone 100%)
   - ถ่าย **Contact Sheet 8 เฟรม** (`hyperframes snapshot --at ... --no-end`) เปิดดูด้วย `view_file` เช็กคำซ้อน, ป้ายภาษาต่างประเทศกวนตา, รูป Loupe โหลดครบ, ตำแหน่งหมุดแผนที่ — เจอจุดบกพร่องแก้ทันทีก่อนเรนเดอร์!
3. **เรนเดอร์ 30fps แบบปลอดภัยทีละ 1 Chunk:**
   - แบ่งเรนเดอร์ทีละ `22–23 วิ/คำสั่ง` (`-f 30 -w 1 -q standard --low-memory-mode --experimental-fast-capture=false`) เพื่อไม่ชน timeout 10 นาทีและไม่ค้าง RAM
   - ต่อไฟล์ด้วย `ffmpeg -f concat` พร้อมสลับเสียงเป็น `master_epXX.wav` แบบไม่เสียคุณภาพ
4. **Cinema Color Grading + Final QA Gate:**
   - เกรดสีด้วย `cinema_color_grade.grade_final_master(..., preset="investigative_dark", cover_jpg=cover_A)` → บีบ **`< 45 MB`** + ฝังปก A (`attached_pic=1`)
   - รัน `qa_checker.qa_post_render()` (`ok: true`, `decode_errors: 0`, `attached_pic: true`, `duration <= 118s`)
   - รัน **Final MP4 Verbatim Audio QC ≥ `9/10`** (`leak: false`)
   - แตกภาพจาก MP4 ตัวจริง 3 เฟรมตรวจด้วย `view_file` ยืนยันสีและซับจริง
5. **กฎเหล็กการส่งมอบ (Mandatory Delivery Format):**
   - อัปโหลด MP4 + ปก A ขึ้น **Google Drive** (`gdrive mutate upload --parent 1d9Vucj7nlQ0Dygxd8pAWHqkcgRCPSEBz`) + สร้าง URL Artifacts
   - **ส่งไฟล์วิดีโอ MP4 ขึ้นแชท Telegram โดยตรง (`--video <final_mp4>`)** ทุกตอน (ไฟล์ `< 45 MB` ส่งได้ทันที!)
   - **ส่งกล่อง Copy สำเร็จรูป (` ``` `)** บน Telegram โดยมี:
     - **Title สั้นๆ กระชับ กระตุ้นคลิก** (1 บรรทัด)
     - **Hashtags จำนวน 5 ตัวเป๊ะ** (เช่น `#กากอุตสาหกรรม #ปราจีนบุรี #สารพิษ #ข่าววันนี้ #สารคดีสืบสวน`)
     - จัดให้ครบทั้งกล่อง **Title + 5 Hashtags รวมกัน**, กล่อง **Title อย่างเดียว**, และกล่อง **5 Hashtags อย่างเดียว** เพื่อให้กด Copy 1-Tap ได้ทันที!
   - แนบคำเตือนเปิดป้าย **AI-generated content** ก่อนโพสต์

---

### 4. `/compact` — ปิดจ็อบ อัปเดตฐานข้อมูล และเคลียร์ความจำให้สะอาด
1. **อัปเดต PHash Registry v2.0:** รัน `fresh_footage_engine.rebuild_registry_v2()` บันทึกภาพ/คลิปทุกไฟล์ของตอนใหม่กันซ้ำในอนาคต
2. **อัปเดตทะเบียนตอน:** เพิ่มแถวตอนใหม่ใน [EPISODE_TRACKER.md](./EPISODE_TRACKER.md) พร้อมความยาว, เวอร์ชัน, เสียง, ปก
3. **สรุปกระชับ (Compact Report):** รายงานเฉพาะตัวเลขสำคัญ + ลิงก์ไฟล์หลัก (ไม่สรุปซ้ำยาวเกินจำเป็น) เพื่อประหยัดบริบทสำหรับการผลิตตอนถัดไป
4. **เปิด Telegram Direct Relay รอคำสั่งตอนต่อไป** (2 รอบ × 10 นาที หยุดอัตโนมัติเมื่อครบ 20 นาทีไม่มีข้อความ)

---

## ⚡ HyperFrames Studio v12.2 + v12.3 Engine Upgrades (EP.22+ Default)
1. **Split-Track Smart-Hold Alpha Engine (`v12_engine/turbo_renderer.mjs` + `v12_engine/turbo_renderer.py`) + FFmpeg 6.1.1:**
   - แยกเรนเดอร์เฉพาะเลเยอร์ HTML/CSS/SVG/GSAP โปร่งใสผ่าน `chrome-headless-shell` (`PNG optimizeForSpeed` + `/dev/shm` RAM-disk Unique-Frame Concat) ลดภาระจับเฟรมซ้ำด้วย GSAP DOM-tween Smart-Hold (`63%` dedup, จับเฟรมเร็วขึ้น `4.76×`)
   - ซ้อนเลเยอร์โปร่งใสลงบน `bg_master.mp4` 30fps + เกรดสี `investigative_dark` + ใส่เสียง `master.wav` + ฝังปก 9:16 (`-c:v:1 copy -disposition:v:1 attached_pic`) จบใน **1 รอบเดียว** (ลดเวลาทั้งตอน 90 วิ จาก ~44.5 นาที → ~15–17 นาที, `0 decode errors`)
2. **Auto Micro-SFX & Foley Director (`v12_engine/sfx_director.py`):**
   - คลังเสียง 48kHz Stereo 8 ชุด (`paper_flip`, `camera_shutter`, `satellite_ping`, `sub_boom`, `counter_tick`, `whip_whoosh`, `riser_tension`, `question_chime`) ดึงจังหวะอัตโนมัติจาก GSAP HTML + `epXX_timeline.json` + `transition_cues` แล้วมิกซ์แบบ broadcast-safe (`-14 LUFS`, 0 clipping) ไม่แย่งเสียงพากย์
3. **Seamless Motion Transitions (`v12_engine/motion_transitions.py`) + Word-Level Thai Speech Sync (`v12_engine/word_sync.py`):**
   - รอยต่อฉาก `bg_master.mp4` แบบ FFmpeg 6.1.1 `xfade` (`whip_left`, `whip_right`, `whip_up`, `light_leak`, `fast_zoom`) รักษาความยาวเป๊ะ + ส่งพิกัดเข้า `sfx_director` อัตโนมัติ พร้อม GSAP Match-Cut (`hfMatchCutZoom`, `hfPaperRipReveal`)
   - `faster-whisper` (INT8 CPU + FFmpeg 16kHz PCM) จับจังหวะคำพูดภาษาไทยจริง (`87.8%` acoustic lock, แก้ดีเลย์เฉลี่ย ~200ms) โดยคงตัวสะกดคำศัพท์เฉพาะภาษาไทย 100%
4. **Clarity-First Broadcast Cartography v12.3 (`v12_engine/cartography_pro.py`):**
   - แผนที่ข่าวแนวตั้ง 9:16 แบบ `editorial_clarity` แยกสีพื้นน้ำ/บกชัดเจนและลบอักษรน้ำภาษาอังกฤษที่จางติดมากับไทล์ พร้อมมาสก์ส่องสว่างพื้นที่เป้าหมาย (`#v12-focus-mask`)
   - มุมขวาบนแสดง **แผนที่ย่อยประเทศไทย 77 จังหวัด** (`ประเทศไทย` + `↑ เหนือ` + จุด `กทม.` + กรอบพื้นที่เกิดเหตุ + ป้ายบอกภูมิภาคและระยะห่างจากกรุงเทพฯ) อ่านพิกัดได้ใน < 1 วินาที
   - ลำดับเล่าเรื่องด้วยหมุดตัวเลข `1→2→3` + การ์ดชื่อขนาดใหญ่อ่านง่ายบนมือถือ (`23px/17px Prompt`), เส้นทางลูกศร/เชฟรอนเชื่อมโยงจุด (`strokeDashoffset` + `.v12-route-chevron` ตรงกับ GSAP `seek()`), ตัวแก้ตำแหน่งป้ายอัตโนมัติ (`_layout_callout_cards` กันชนทุกจุดสำคัญ) และ**ไร้กรอบขยายดาวเทียม 10 เท่าให้จอโล่ง (`show_loupe=False` ค่าเริ่มต้น)** พร้อมแถบสัญลักษณ์+มาตราส่วนรวมด้านล่าง (`y <= 1385px` ปลอดภัยเหนือซับ `bottom: 355px`)
   - ฟอนต์ `Prompt` และ `gsap.min.js` ออฟไลน์ในเครื่อง 100% พร้อมระบบตรวจคุณภาพอัตโนมัติ `_audit_map_pack` (`layout_qa`: ห้ามมีข้อความภาษาอังกฤษ, 0 ป้ายทับกัน, 0 backdrop-filter/transition/repeat:-1)
