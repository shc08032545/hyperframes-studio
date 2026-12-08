# 🎞 HyperFrames Studio v12.1

Thai Investigative & Historical Short-Form Documentary Production Engine (`1080×1920`, `30fps`) — inspired by **Vox / Johnny Harris / Kurzgesagt / MagnatesMedia**, unified under one Single-Source-of-Truth standard across every episode.

## 🚀 v12.1 Core Engine (`v12_engine/`)

| Module | Purpose |
| :--- | :--- |
| [`v12_engine/episode_standard.py`](v12_engine/episode_standard.py) | **Single Source of Truth** (mandatory import for EP.21+): locks `Prompt` font (`56px` ExtraBold), box-free borderless floating subtitles (`-webkit-text-stroke: 11px`, `paint-order: stroke fill`), word-by-word kinetic `.sub-tok` / `.sub-tok.acc` highlight pinned at `bottom: 355px`, zero floating Top HUD, and unified `.dossier` / `.polaroid` / `.src-credit` / `.stamp-red` styling. |
| [`v12_engine/cartography_pro.py`](v12_engine/cartography_pro.py) | True Cartography using real **77-province Thailand GeoJSON** (`v12_engine/data/thailand_provinces.geojson`), watermark-free Esri ArcGIS satellite + road hybrid tiles, circular **10× Satellite Loupe (Z14)**, animated moving vehicle/marker along curved paths (`getPointAtLength`), live Haversine distance counter, compass rose, scale bar, 100% Thai labels clamped `>= 88px` inward, and 3-stage 3D camera choreography. |
| [`v12_engine/svg_explainer_engine.py`](v12_engine/svg_explainer_engine.py) | Animated dark-mode vector **Forensic Cutaway Diagrams** (`1080×1920`) with deterministic GSAP 30fps motion, 100% Thai labels, and subtitle-safe bounds (`y <= 1400px`). |
| [`v12_engine/video_broll_engine.py`](v12_engine/video_broll_engine.py) | Zero-API-key **Wikimedia Commons Video** HD B-Roll fetcher (with optional Pexels/Pixabay API support) + 9:16 `1080×1920 30fps` normalizer (`-g 15` dense keyframes) + PHash v2.0 deduplication. |
| [`v12_engine/depth_text_mask.py`](v12_engine/depth_text_mask.py) | **2.5D Depth-Masked Titles** using local `Depth-Anything-V2-Small` + OpenCV Guided Filter to tuck kinetic headlines cleanly behind foreground smokestacks, buildings, and landmarks. |

## ⚙️ Supporting Engine Generations

- **`v11_engine/`** — 3D Depth Parallax (`depth_parallax_3d.py`), PHash Registry v2.0 (`fresh_footage_engine.py`), Thai Forced Alignment (`thai_word_align.py`), Cinema Color Grading (`cinema_color_grade.py`), MapLibre 3D (`maplibre_3d_engine.py`).
- **`v10_engine/`** — 2.5D Camera Canvas, Map 3D Engine, Retention Physics (Hook A/B scoring), Prosody Choreography, Vision Director QA.
- **`v9_engine/`** — Episode Tracker, Hook Cover Lab (Cover A/B + 3:4 Safe Zone + `Prompt-ExtraBold`), Carousel Generator, **QA Checker (`qa_checker.py` — 10 Unified Auto-Blocked Rules)**.
- **`v12_demo_showcase/build_v12_demo.py`** — Self-contained 15.5s 30fps showcase builder integrating `v12_engine/` modules.

## 📜 Mandatory 4-Step Workflow & 10 Unified Auto-Blocked Rules

See [`VIDEO_PRODUCTION_RULES.md`](VIDEO_PRODUCTION_RULES.md) and [`VIRAL_STYLE_LOCK.md`](VIRAL_STYLE_LOCK.md) for the locked **v12.1** standard:
`/plan` → `/teamwork` (Parallel Multi-Agent) → `/create` (10 Auto-Blocked Pre-Render QA + 30fps Chunk Render + Cinema Grade + Direct Telegram MP4 + 3 Copy Boxes) → `/compact` (PHash v2.0 + `EPISODE_TRACKER.md`).
