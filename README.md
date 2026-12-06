# 🎞 HyperFrames Studio v12.0

Thai Investigative & Historical Short-Form Documentary Production Engine (`1080×1920`, `30fps`) — inspired by **Vox / Johnny Harris / Kurzgesagt / MagnatesMedia**.

## 🚀 v12.0 Core Engine (`v12_engine/`)

| Module | Purpose |
| :--- | :--- |
| [`v12_engine/cartography_pro.py`](v12_engine/cartography_pro.py) | True Cartography using real **77-province Thailand GeoJSON** (`v12_engine/data/thailand_provinces.geojson`), watermark-free Esri ArcGIS satellite + road hybrid tiles, circular **10× Satellite Loupe (Z14)**, animated moving vehicle/marker along curved paths (`getPointAtLength`), live Haversine distance counter, compass rose, scale bar, and 3-stage 3D camera choreography. |
| [`v12_engine/svg_explainer_engine.py`](v12_engine/svg_explainer_engine.py) | Animated dark-mode vector **Forensic Cutaway Diagrams** (`1080×1920`) with deterministic GSAP 30fps motion (rotary kiln `1,200°C` incinerator cutaway + `50m` borehole aquifer cutaway with live counters, bubbles, flames, and seepage plumes). |
| [`v12_engine/video_broll_engine.py`](v12_engine/video_broll_engine.py) | Zero-API-key **Wikimedia Commons Video** HD B-Roll fetcher (with optional Pexels/Pixabay API support) + 9:16 `1080×1920 30fps` normalizer (`-g 15` dense keyframes) + PHash v2.0 deduplication. |
| [`v12_engine/depth_text_mask.py`](v12_engine/depth_text_mask.py) | **2.5D Depth-Masked Titles** using local `Depth-Anything-V2-Small` + OpenCV Guided Filter to tuck kinetic headlines cleanly behind foreground smokestacks, buildings, and landmarks. |

## ⚙️ Supporting Engine Generations

- **`v11_engine/`** — 3D Depth Parallax (`depth_parallax_3d.py`), PHash Registry v2.0 (`fresh_footage_engine.py`), Thai Forced Alignment (`thai_word_align.py`), Cinema Color Grading (`cinema_color_grade.py`), MapLibre 3D (`maplibre_3d_engine.py`).
- **`v10_engine/`** — 2.5D Camera Canvas, Map 3D Engine, Retention Physics (Hook A/B scoring), Prosody Choreography, Vision Director QA.
- **`v9_engine/`** — Episode Tracker, Hook Cover Lab (Cover A/B + 3:4 Safe Zone), Carousel Generator, QA Checker.
- **`v12_demo_showcase/build_v12_demo.py`** — Self-contained 15.5s 30fps showcase builder integrating all 4 `v12_engine/` modules.

## 📜 Mandatory 4-Step Production Rules

See [`VIDEO_PRODUCTION_RULES.md`](VIDEO_PRODUCTION_RULES.md) for the locked **v12.0** workflow:
`/plan` → `/teamwork` (Parallel Multi-Agent) → `/create` (Visual QA + 30fps Chunk Render + Cinema Grade + Direct Telegram MP4 + Copy Boxes) → `/compact` (PHash v2.0 + `EPISODE_TRACKER.md`).
