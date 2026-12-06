#!/usr/bin/env python3
"""
End-to-End Verification Suite for HyperFrames Studio v11.0 Apex Upgrade (ALL 6 Upgrades!)
Tests every single module with REAL media on this VM and prints structured pass/fail evidence.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, "/home/antigravity/shc08032545/hyperframes-studio/v11_engine")

import cinema_color_grade
import depth_parallax_3d
import fresh_footage_engine
import maplibre_3d_engine
import thai_word_align

ROOT = Path("/home/antigravity/shc08032545/hyperframes-studio")
TMP = Path("/tmp/v11_verify")
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)


def main() -> None:
    report: dict = {"ok": True, "checks": {}}
    env = os.environ.copy()
    env["PATH"] = f"/home/antigravity/.local/bin:{env.get('PATH', '')}"

    # 1. Upgrade #1: HyperFrames 0.10.15 CLI
    t0 = time.time()
    ver = subprocess.check_output(["hyperframes", "--version"], env=env, text=True).strip()
    assert ver.startswith("0.10."), f"Expected HyperFrames 0.10.x, got {ver}"
    report["checks"]["1_hyperframes_cli"] = {"ok": True, "version": ver, "sec": round(time.time() - t0, 2)}
    print("[1/6 PASS] HyperFrames CLI:", ver, flush=True)

    # 2. Upgrade #2: stable-ts + PyThaiNLP word-level forced alignment on real EP.15 audio
    t0 = time.time()
    ep15_wav = ROOT / "ep15_nakhonpathom_pigfarm_dross" / "assets" / "vo_ep15_warm.wav"
    ep15_manifest = json.loads((ROOT / "ep15_nakhonpathom_pigfarm_dross" / "assets" / "audio_manifest_ep15.json").read_text(encoding="utf-8"))
    spoken = [a["text"] for a in ep15_manifest["aligned"][:4]]
    # Test on first 18s slice for fast verification
    slice_wav = TMP / "ep15_18s.wav"
    subprocess.run(["/home/antigravity/.local/bin/ffmpeg", "-y", "-v", "error", "-i", str(ep15_wav), "-t", "17.0", str(slice_wav)], check=True)
    spoken_raw = [
        "ช็อกที่นครปฐมครับ ชาวบ้านไม่เคยรู้เลยว่าฟาร์มหมูร้างข้างบ้านนานสิบปี",
        "แอบซุกถุงบิ๊กแบ็กกากพิษไว้กว่าสามถึงสี่พันถุง",
        "และที่น่ากลัวสุดคือ แค่โดนน้ำฝนมันปล่อยก๊าซพิษและลุกติดไฟได้เอง",
        "เรื่องนี้มายังไง มาแกะรอยกันครับ",
    ]
    al = thai_word_align.align_thai_words_forced(slice_wav, spoken_raw, spoken, model_size="small")
    assert al["lines"][0]["start"] <= 0.35, f"Opening drift: {al['lines'][0]}"
    assert al["avg_shot_sec"] <= 4.0, f"Avg shot too long: {al['avg_shot_sec']}"
    report["checks"]["2_stable_ts_pythainlp"] = {
        "ok": True,
        "aligned_words": al["total_words_aligned"],
        "opening_start": al["lines"][0]["start"],
        "rapid_cuts": len(al["rapid_cuts"]),
        "avg_shot_sec": al["avg_shot_sec"],
        "sec": round(time.time() - t0, 2),
    }
    print("[2/6 PASS] stable-ts + PyThaiNLP:", json.dumps(report["checks"]["2_stable_ts_pythainlp"], ensure_ascii=False), flush=True)

    # 3. Upgrade #3: Registry v2.0 (SHA-256 + PHash) + Freshness Gate + PySceneDetect slicer
    t0 = time.time()
    reg_stat = fresh_footage_engine.rebuild_registry_v2()
    # Test duplicate detector catches an already-used photo!
    dup_dir = TMP / "dup_test"
    dup_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "ep15_nakhonpathom_pigfarm_dross" / "assets" / "media" / "01_pigfarm_bigbags_hero.jpg", dup_dir / "recycled.jpg")
    dup_res = fresh_footage_engine.check_freshness(dup_dir, current_ep_prefix="ep16_new")
    assert not dup_res["ok"] and dup_res["duplicate_count"] == 1, f"Dedup failed to catch recycled file: {dup_res}"
    # Test PySceneDetect slicer on a real B-roll clip
    sample_vid = ROOT / "ep14_prachinburi_rainbow_river" / "assets" / "videos" / "v01_drone_river.mp4"
    sliced = fresh_footage_engine.split_video_scenes(sample_vid, TMP / "sliced_shots", min_sec=1.8, max_sec=3.0)
    assert len(sliced) >= 1
    report["checks"]["3_fresh_footage_scenedetect"] = {
        "ok": True,
        "registry_v2": reg_stat,
        "dedup_caught_recycled": True,
        "sliced_shots": len(sliced),
        "sec": round(time.time() - t0, 2),
    }
    print("[3/6 PASS] Fresh Footage + PHash + PySceneDetect:", json.dumps(report["checks"]["3_fresh_footage_scenedetect"], ensure_ascii=False), flush=True)

    # 4. Upgrade #4: MapLibre GL JS 3D Drone Flyover + HyperFrames 0.10.15 Lint & Snapshot!
    t0 = time.time()
    map_proj = TMP / "maplibre_proj"
    map_proj.mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "v11_engine" / "templates" / "hyperframes.json", map_proj / "hyperframes.json")
    map_res = maplibre_3d_engine.build_maplibre_3d_scene_html(
        out_html=map_proj / "index.html",
        start_cam={"lon": 100.50, "lat": 13.75, "zoom": 7.5, "pitch": 45.0, "bearing": -15.0},
        end_cam={"lon": 101.52, "lat": 13.92, "zoom": 10.2, "pitch": 58.0, "bearing": 22.0},
        pins=[
            {"label": "กรุงเทพฯ", "lon": 100.50, "lat": 13.75},
            {"label": "อ.ศรีมหาโพธิ ปราจีนบุรี", "lon": 101.52, "lat": 13.92},
        ],
        route_coords=[(100.50, 13.75), (101.05, 13.85), (101.52, 13.92)],
        duration_sec=4.0,
        style_mode="satellite",
    )
    lint = subprocess.run(["hyperframes", "lint"], cwd=str(map_proj), env=env, capture_output=True, text=True)
    assert lint.returncode == 0, f"MapLibre lint failed: {lint.stdout}\n{lint.stderr}"
    snap = subprocess.run(
        ["hyperframes", "snapshot", "--at", "2.0", "--output", str(TMP / "maplibre_snap")],
        cwd=str(map_proj), env=env, capture_output=True, text=True,
    )
    assert snap.returncode == 0, f"MapLibre snapshot failed: {snap.stdout}\n{snap.stderr}"
    report["checks"]["4_maplibre_3d"] = {
        "ok": True,
        "lint_ok": True,
        "snapshot_ok": (TMP / "maplibre_snap" / "frame-00-at-2s.png").exists(),
        "sec": round(time.time() - t0, 2),
    }
    print("[4/6 PASS] MapLibre 3D Drone Flyover:", json.dumps(report["checks"]["4_maplibre_3d"], ensure_ascii=False), flush=True)

    # 5. Upgrade #5: Depth-Anything-V2-Small True 3D Parallax Video Synthesis!
    t0 = time.time()
    hero_img = ROOT / "ep15_nakhonpathom_pigfarm_dross" / "assets" / "media" / "01_pigfarm_bigbags_hero.jpg"
    parallax_mp4 = TMP / "test_3d_parallax.mp4"
    depth_png = TMP / "test_depth_map.png"
    p_res = depth_parallax_3d.render_3d_parallax_video(
        hero_img, parallax_mp4, duration_sec=2.0, fps=30, motion="dolly_orbit", strength_px=34.0, save_depth_preview=depth_png
    )
    assert parallax_mp4.exists() and parallax_mp4.stat().st_size > 200_000
    report["checks"]["5_depth_anything_v2_3d_parallax"] = {**p_res, "ok": True, "sec": round(time.time() - t0, 2)}
    print("[5/6 PASS] Depth-Anything-V2 3D Parallax:", json.dumps(report["checks"]["5_depth_anything_v2_3d_parallax"], ensure_ascii=False), flush=True)

    # 6. Upgrade #6: Cinema Color Grading Engine (investigative_dark)
    t0 = time.time()
    graded_mp4 = TMP / "test_3d_parallax_graded.mp4"
    g_res = cinema_color_grade.grade_clip(parallax_mp4, graded_mp4, preset="investigative_dark")
    assert graded_mp4.exists() and graded_mp4.stat().st_size > 150_000
    report["checks"]["6_cinema_color_grade"] = {**g_res, "ok": True, "sec": round(time.time() - t0, 2)}
    print("[6/6 PASS] Cinema Color Grade:", json.dumps(report["checks"]["6_cinema_color_grade"], ensure_ascii=False), flush=True)

    print("ALL_6_V11_UPGRADES_VERIFIED:", json.dumps(report, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
