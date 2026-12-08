# HyperFrames Studio — Viral Style Lock v10.4 (EP.03/EP.05 DNA + Fresh Footage + Rapid Cuts)

Locked by user feedback on 2026-12-05:
1. **Viral Hook & Storytelling DNA (EP.03 Sa Kaeo & EP.05 Blackchin Tilapia):**
   - *"เรื่องปลาหมอคางดำกับเรื่องไฟลุกกลางบ่อน้ำที่สระแก้วคนดูเยอะเปิด ฮุกได้ดีร็อคสไตล์นั้นไว้โอเคไหม"*
2. **Bottom-Center Subtitles:**
   - *"เอา subtitle ไว้ข้างล่างตรงกลางที่เหลือขอแบบมืออาชีพเหมือนเดิม"* (`bottom: 355px`, safely above TikTok bottom UI)
3. **100% Fresh Footage Only + Rapid Sentence-Level Cuts:**
   - *"เพิ่มกฎใหม่เมื่อทำคลิปใหม่ต้องใช้ footage ใหม่เท่านั้นห้ามซ้ำกับคลิปก่อนถ้าไม่มีก็ไปหามาถ้าหาไม่ได้ก็สร้างมาเจนเนอเรดมา อยากปรับเป็นฟุตเทจตามคำพูดพูดประโยคไหนฟุตเทจตัดไปประโยคนั้นเลยไม่ต้องแช่ไว้นานคนดูเบื่อ"*

## Mandatory v10.4 Production Checklist (Every Episode from EP.16 Onward!)
- [ ] **ZERO Cross-Episode Footage Reuse:** Every `<video>` and `<img>` in `assets/` is 100% NEW (newly fetched real footage OR freshly generated `9:16` editorial stills via `generate_image` OR freshly rendered 3D maps/charts). Verify SHA-256 hashes against `USED_MEDIA_REGISTRY.json` == `0 duplicates`!
- [ ] **Rapid Sentence-Level Literal-Match Cuts (`1.8–3.5s/shot`, max `4.0s`):** Every spoken sentence/clause triggers an immediate fresh visual shot (`26–36` unique shots per 90–100s episode) matching the exact spoken words so viewers NEVER get bored!
- [ ] **0–3s Visual Anomaly Shock Hook:** Immediate unbelievable visual + Thai province/number + `0.05s` `sub_boom` + bold 1-line headline (`76px`).
- [ ] **Mid-Video 0.34s Beat Drop + Flash (`immediateRender: false`) + `sub_boom`:** Right before Act 4 biggest twist.
- [ ] **100% Full-Bleed 9:16 (`1080×1920`), Zero Top HUD Bar (NO `#scene-credit-pill` / `#top-hud`), HARD-LOCKED Box-Free Borderless Bottom-Center Thai Subtitles (`bottom: 355px` CONSTANT, NO background box/border, `56px Prompt ExtraBold`, `-webkit-text-stroke: 11px`, word-by-word `.sub-tok` kinetic illumination via `v12_engine/episode_standard.py`), Map HUD & SVG cutaways `y <= 1400px`, 100% Thai on screen.**
- [ ] **Locked Audio:** `google-genai` SDK (`v1beta`) `gemini-3.8-flash-tts`, `Puck`, `temperature=1`, `## Transcript:\n...`, `tempo=1.0` raw clean (NO `rubberband`), `-14 LUFS`, Mandatory Verbatim Audio QC `>= 9/10` on raw, master, and final MP4.
- [ ] **Mandatory News Agency & Source Attribution:** Every `.dossier` news clipping MUST display the real news outlet masthead + date (e.g. `แหล่งข่าว: ข่าวสด`, `ที่มา: ไทยพีบีเอส`, `ข้อมูล: มูลนิธิบูรณะนิเวศ`) and referenced news/editorial visuals MUST carry `.src-credit` attribution tags pinned on `.polaroid`/map/SVG (enforced by `qa_checker.qa_pre_render()`).
- [ ] **Pure Open-Ended Question Ending Only:** End strictly on 1 sharp open-ended question (NO `"คอมเมนต์มาเลยครับ"`, NO `"มาคุยกัน"`, NO pulsing comment CTA button!) + `< 45 MB` Broadcast H.264 + Cover A Embedded (`attached_pic=1`, `Prompt-ExtraBold`, 3:4 Safe Zone) + `EPISODE_TRACKER.md` + `USED_MEDIA_REGISTRY.json` updated.
