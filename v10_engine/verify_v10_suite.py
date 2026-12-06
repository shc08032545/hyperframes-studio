#!/usr/bin/env python3
"""
End-to-End Verification Suite for HyperFrames Studio v10.0 (All 7 Systems + Historical Mode).
Runs real data through every single module, verifies `hyperframes lint == 0 error(s)`,
captures real Chromium snapshots, and runs Vision Director QA!
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pymupdf

V10 = Path("/home/antigravity/shc08032545/hyperframes-studio/v10_engine")
sys.path.insert(0, str(V10))

import camera_canvas_25d
import forensics_extractor
import history_engine
import map_3d_engine
import prosody_choreo
import retention_physics
import vision_director_qa

DEMO_DIR = Path("/tmp/v10_smoke_demo")
ASSETS = DEMO_DIR / "assets"
ASSETS.mkdir(parents=True, exist_ok=True)


def main() -> None:
    report: dict[str, object] = {}

    # 1. Test System #2: Prosody Choreography on real EP.12 3.8 Puck WAV
    ep12_wav = Path("/home/antigravity/shc08032545/hyperframes-studio/ep12_submarine_cables_9x16/assets/vo_ep12_warm.wav")
    ep12_man = json.loads(Path("/home/antigravity/shc08032545/hyperframes-studio/ep12_submarine_cables_9x16/assets/audio_manifest_ep12.json").read_text())
    choreo = prosody_choreo.build_choreography(ep12_wav, ep12_man["aligned"], mode="historical")
    assert choreo["punch_count"] >= 5, "Expected >=5 real vocal emphasis punches"
    report["sys2_prosody"] = {
        "ok": True,
        "f0_median_hz": choreo["f0_median_hz"],
        "punch_count": choreo["punch_count"],
        "sample_punches": choreo["camera_punches"][:3],
        "sample_sfx": choreo["auto_sfx"][:3],
    }

    # 2. Test System #5: Retention Physics + Hook A/B Scorer
    hook_ab = retention_physics.score_hook_ab(
        "รู้ไหมครับว่ากรุงศรีอยุธยาเคยมีคลองลับที่ทำให้เรือรบหายไปทั้งกองทัพในคืนเดียว?",
        "วันนี้เราจะมาเรียนรู้เรื่องประวัติศาสตร์อยุธยาและแม่น้ำเจ้าพระยากันนะครับ",
    )
    assert hook_ab["winner"] == "A"
    ret = retention_physics.simulate_retention_curve([
        "รู้ไหมครับว่ากรุงศรีอยุธยา พ.ศ. 2310 มีความลับที่แทบไม่มีใครพูดถึง?",
        "หลายคนคิดว่ากองทัพข้าศึกบุกเข้าทางประตูเมือง แต่ความจริงช็อกกว่านั้นครับ",
        "จุดเปลี่ยนซ่อนอยู่ใต้กำแพงอิฐและคลองขุดโบราณที่เชื่อมตรงถึงอ่าวไทย",
        "แล้วแผนที่โบราณจากยุโรปบอกอะไรเราเกี่ยวกับคืนนั้น?",
        "ถ้าคุณอยู่ในกรุงศรีอยุธยาคืน พ.ศ. 2310 คุณจะเลือกทางไหนครับ คอมเมนต์มาคุยกันได้นะครับ",
    ])
    report["sys5_retention"] = {
        "ok": True,
        "hook_winner": hook_ab["winner"],
        "hook_scores": [hook_ab["hook_a"]["score"], hook_ab["hook_b"]["score"]],
        "grade": ret["grade"],
        "predicted_completion_pct": ret["predicted_completion_pct"],
    }

    # 3. Test System #3: 3D Antique Parchment Map (Ayutthaya -> Bangkok -> Gulf of Siam)
    map_res = map_3d_engine.render_3d_tilted_map(
        out_jpg=ASSETS / "ayutthaya_3d_parchment.jpg",
        bbox=(13.25, 99.90, 14.70, 101.15),
        pins=[
            {"id": "ayutthaya", "label": "กรุงศรีอยุธยา", "lat": 14.3532, "lon": 100.5689},
            {"id": "bangkok", "label": "ป้อมบางกอก", "lat": 13.7563, "lon": 100.5018},
            {"id": "paknam", "label": "ปากน้ำเจ้าพระยา", "lat": 13.5991, "lon": 100.5967},
        ],
        route_coords=[(14.3532, 100.5689), (13.95, 100.53), (13.7563, 100.5018), (13.5991, 100.5967)],
        theme="antique_parchment",
        zoom=8,
    )
    assert Path(map_res["map_jpg"]).exists() and map_res["total_distance_km"] > 50
    report["sys3_map3d"] = {
        "ok": True,
        "size_kb": map_res["size_kb"],
        "total_distance_km": map_res["total_distance_km"],
        "pins": map_res["pins"],
    }

    # 4. Test System #6: Real PyMuPDF Document Forensics Extractor
    sample_pdf = ASSETS / "sample_chronicle.pdf"
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 120), "ARCHIVAL CHRONICLE — AYUTTHAYA 1767 (B.E. 2310)", fontsize=16)
    page.insert_text((72, 170), "Primary Dispatch Record #41: Chao Phraya Defensive Canal & Fortifications.", fontsize=12)
    page.insert_text((72, 210), "Verified Key Clause: 1767 Siege lasted 14 months before final breach.", fontsize=12)
    doc.save(str(sample_pdf))
    doc.close()
    for_res = forensics_extractor.extract_pdf_evidence(
        pdf_path=sample_pdf,
        out_jpg=ASSETS / "evidence_scan.jpg",
        keywords=["1767 Siege", "14 months"],
        historical_tint=True,
    )
    assert len(for_res["highlight_boxes"]) >= 1
    report["sys6_forensics"] = {
        "ok": True,
        "page": for_res["page_number"],
        "matched": for_res["matched_keywords"],
        "boxes": len(for_res["highlight_boxes"]),
    }

    # 5. Test System #7: Historical Documentary Engine (Dates + 2.5D Parallax + Blueprint + Chronology)
    date_bad = history_engine.verify_historical_dates("พ.ศ. 2310 (ค.ศ. 1760)")
    date_ok = history_engine.verify_historical_dates("พ.ศ. 2310 (ค.ศ. 1767) และ พ.ศ. 2325 (ค.ศ. 1782)")
    assert (not date_bad["ok"]) and date_ok["ok"]
    # Run 2.5D parallax separation on a real existing studio cover image
    real_img = Path("/home/antigravity/shc08032545/hyperframes-studio/ep12_submarine_cables_9x16/output/covers/cover_A_investigative.jpg")
    par_res = history_engine.separate_25d_parallax_layers(
        real_img, ASSETS / "hist_bg.jpg", ASSETS / "hist_fg.png", sepia_grade=True
    )
    pair_res = forensics_extractor.prepare_before_after_pair(
        real_img, real_img, ASSETS / "then.jpg", ASSETS / "now.jpg"
    )
    chrono = history_engine.build_chronology_track([
        {"t": 0.0, "year_be": 2231},
        {"t": 3.0, "year_be": 2310},
        {"t": 6.0, "year_be": 2325},
        {"t": 8.5, "year_be": 2569},
    ])
    bp = history_engine.make_historical_episode_blueprint("ความลับกรุงศรีอยุธยา พ.ศ. 2310", 2310)
    report["sys7_history"] = {
        "ok": True,
        "date_guard_caught_mismatch": not date_bad["ok"],
        "dates_verified": len(date_ok["dates"]),
        "fg_coverage_pct": par_res["fg_coverage_pct"],
        "chronology_steps": len(chrono),
        "era": bp["thai_era"],
    }

    # 6. Test System #1: Assemble 2.5D Continuous-Camera Historical Composition + Run hyperframes lint!
    spec = {
        "title": "ทดสอบระบบ v10.0 สารคดีประวัติศาสตร์",
        "mode": "historical",
        "duration": 10.5,
        "world_w": 3600,
        "world_h": 4200,
        "default_source": "จดหมายเหตุและแผนที่โบราณ",
        "chronology": chrono,
        "nodes": [
            {
                "id": "n1", "kind": "parallax_portrait", "x": 1000, "y": 1000, "w": 920, "h": 900, "rot": -1.2,
                "bg_image": "assets/hist_bg.jpg", "fg_image": "assets/hist_fg.png",
                "era_badge": "พ.ศ. 2310 • อยุธยาตอนปลาย",
                "headline": "ความลับเส้นทางน้ำโบราณ",
                "caption": "ภาพแยกชั้น 2.5 มิติ พร้อมกล้องเคลื่อนต่อเนื่องไร้คัต",
                "source": "คลังภาพจดหมายเหตุ",
            },
            {
                "id": "n2", "kind": "map_3d", "x": 2350, "y": 1450, "w": 960, "h": 880, "rot": 1.0,
                "map_image": "assets/ayutthaya_3d_parchment.jpg",
                "era_badge": f"ระยะทาง {map_res['total_distance_km']} กม.",
                "headline": "เส้นทางเจ้าพระยา 3 มิติ (พ.ศ. 2310)",
                "pins": [
                    {**p, **({"dx": -115, "dy": -6} if p["id"] == "bangkok" else ({"dx": 120, "dy": 14} if p["id"] == "paknam" else {"dx": 0, "dy": -12}))}
                    for p in map_res["pins"]
                ],
                "route_path": map_res["route_path"],
                "source": "แผนที่ภูมิประเทศจริงปรับโทนโบราณ",
            },
            {
                "id": "n3", "kind": "forensic_doc", "x": 1250, "y": 2700, "w": 940, "h": 920, "rot": -0.8,
                "kicker": "หลักฐานจดหมายเหตุชั้นต้น",
                "date_tag": "พ.ศ. 2310 (ค.ศ. 1767)",
                "headline": "บันทึกการล้อมกรุง 14 เดือน",
                "doc_image": "assets/evidence_scan.jpg",
                "highlight_boxes": for_res["highlight_boxes"],
                "body": "เอกสารระบุชัดว่าแนวคลองและป้อมปราการคือจุดชี้ขาดตลอด 14 เดือนเต็ม",
                "highlight_phrase": "14 เดือนเต็ม",
                "source": "จดหมายเหตุหน้า 1",
            },
            {
                "id": "n4", "kind": "then_now_split", "x": 2500, "y": 3100, "w": 940, "h": 860, "rot": 0.6,
                "past_image": "assets/then.jpg", "now_image": "assets/now.jpg",
                "past_label": "อดีต พ.ศ. 2310", "now_label": "ปัจจุบัน",
                "headline": "เปรียบเทียบพื้นที่อดีตกับปัจจุบัน",
            },
        ],
        "connections": [
            {"from": "n1", "to": "n2"},
            {"from": "n2", "to": "n3"},
            {"from": "n3", "to": "n4"},
        ],
        "camera_beats": [
            {"t": 0.0, "fx": 1000, "fy": 1000, "zoom": 1.02, "node_id": "n1"},
            {"t": 2.6, "fx": 2350, "fy": 1450, "zoom": 1.00, "node_id": "n2", "thread_idx": 0},
            {"t": 5.4, "fx": 1250, "fy": 2700, "zoom": 1.03, "node_id": "n3", "thread_idx": 1},
            {"t": 8.0, "fx": 2500, "fy": 3100, "zoom": 1.00, "node_id": "n4", "thread_idx": 2},
        ],
        "camera_punches": [
            {"time": 1.1, "scale": 1.045, "attack_sec": 0.10, "settle_sec": 0.25},
            {"time": 4.2, "scale": 1.040, "attack_sec": 0.10, "settle_sec": 0.25},
            {"time": 6.8, "scale": 1.045, "attack_sec": 0.10, "settle_sec": 0.25},
        ],
        "karaoke": [
            {"start": 0.0, "end": 2.5, "text": "ความลับกรุงศรีอยุธยา พ.ศ. 2310"},
            {"start": 2.6, "end": 5.3, "text": "เส้นทางน้ำ 3 มิติ สู่ปากน้ำเจ้าพระยา"},
            {"start": 5.4, "end": 7.9, "text": "หลักฐานจดหมายเหตุ ล้อมกรุง 14 เดือน"},
            {"start": 8.0, "end": 10.4, "text": "เปรียบเทียบอดีต กับปัจจุบัน แบบไร้คัต"},
        ],
    }
    canvas_res = camera_canvas_25d.build_continuous_canvas_html(spec, DEMO_DIR / "index.html")
    env = os.environ.copy()
    env["PATH"] = f"/home/antigravity/.local/bin:{env.get('PATH', '')}"
    lint = subprocess.run(["hyperframes", "lint"], cwd=str(DEMO_DIR), env=env, capture_output=True, text=True)
    assert lint.returncode == 0, f"hyperframes lint failed:\n{lint.stdout}\n{lint.stderr}"
    report["sys1_canvas25d"] = {**canvas_res, "lint_ok": True}

    # 7. Test System #4: Vision Director QA Gate (Real Chromium Snapshots + OpenCV + Gemini Vision)
    vqa = vision_director_qa.run_vision_director_gate(
        DEMO_DIR, timestamps=[0.8, 3.6, 6.4, 9.0], use_gemini_vision=True, auto_heal=False
    )
    report["sys4_vision_qa"] = {
        "ok": vqa["ok"],
        "contact_sheet": vqa["contact_sheet"],
        "dead_zones": vqa["opencv"]["dead_zones"],
        "face_occlusions": vqa["opencv"]["face_occlusions"],
        "vision_score": vqa["vision"].get("score"),
        "vision_model": vqa["vision"].get("model"),
        "vision_issues": vqa["vision"].get("issues"),
    }

    print("V10_VERIFICATION_REPORT:")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
