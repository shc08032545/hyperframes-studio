#!/usr/bin/env python3
"""
HyperFrames Studio v9.0 — Episode Analytics & Performance Tracker
Tracks all episodes (EP.01 -> EP.11+) in episode_tracker.json & EPISODE_TRACKER.md:
- Storytelling formula (Mystery Thriller / Bar-Talk / Fast-Hook)
- Audio engine & Pitch lock metrics
- Cover variant (A/B) & Duration
- Platform metrics (TikTok / Reels / Shorts views, comments, completion rate)
- Auto-analytics report showing which formula + duration + cover drives highest engagement!
"""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

STUDIO_DIR = Path("/home/antigravity/shc08032545/hyperframes-studio")
TRACKER_JSON = STUDIO_DIR / "episode_tracker.json"
TRACKER_MD = STUDIO_DIR / "EPISODE_TRACKER.md"

SEED_EPISODES: list[dict[str, Any]] = [
    {"ep": "EP.01", "title": "ขยะอิเล็กทรอนิกส์จากจีนบุกไทย", "formula": "Mystery Thriller", "version": "v7", "duration_sec": 92.0, "voice": "Puck", "cover_style": "A", "views": 0, "comments": 0, "likes": 0, "avg_watch_pct": 0.0, "notes": "ต้นแบบเสียง Puck"},
    {"ep": "EP.02", "title": "แม่น้ำกกปนเปื้อนสารหนูจากเหมืองรัฐฉาน", "formula": "Mystery Thriller", "version": "v7.3", "duration_sec": 103.0, "voice": "Puck", "cover_style": "A", "views": 0, "comments": 0, "likes": 0, "avg_watch_pct": 0.0, "notes": "Zero-Repeat 1:43"},
    {"ep": "EP.03", "title": "หลุมขยะพิษสระแก้ว 10,000 ตัน", "formula": "Mystery Thriller", "version": "v7.4", "duration_sec": 100.0, "voice": "Puck", "cover_style": "A", "views": 0, "comments": 0, "likes": 0, "avg_watch_pct": 0.0, "notes": ""},
    {"ep": "EP.04", "title": "ทำไม 7-Eleven ถอนทัพจากกัมพูชา", "formula": "Bar-Talk", "version": "v7.5", "duration_sec": 95.0, "voice": "Puck", "cover_style": "A", "views": 0, "comments": 0, "likes": 0, "avg_watch_pct": 0.0, "notes": "Clean Cover v3"},
    {"ep": "EP.05", "title": "ปลาหมอคางดำบุกน่านน้ำไทย", "formula": "Mystery Thriller", "version": "v7.5", "duration_sec": 98.0, "voice": "Puck", "cover_style": "A", "views": 0, "comments": 0, "likes": 0, "avg_watch_pct": 0.0, "notes": ""},
    {"ep": "EP.06", "title": "เบื้องหลังตี 4 เรือเก็บกระทง กทม.", "formula": "Bar-Talk", "version": "v7.7", "duration_sec": 94.0, "voice": "Daniel", "cover_style": "A", "views": 0, "comments": 0, "likes": 0, "avg_watch_pct": 0.0, "notes": "ทดสอบ Daniel"},
    {"ep": "EP.07", "title": "ไมโครพลาสติกในขวดน้ำดื่มไทย", "formula": "Fast-Hook", "version": "v8.0", "duration_sec": 84.0, "voice": "Puck", "cover_style": "A", "views": 0, "comments": 0, "likes": 0, "avg_watch_pct": 0.0, "notes": "กลับมาใช้ Google TTS"},
    {"ep": "EP.08", "title": "538 โรงงานขยะพิษซ่อนในไทย", "formula": "Mystery Thriller", "version": "v8.1", "duration_sec": 88.0, "voice": "Puck", "cover_style": "A", "views": 0, "comments": 0, "likes": 0, "avg_watch_pct": 0.0, "notes": "Paper Cutout Collage"},
    {"ep": "EP.09", "title": "เบื้องหลังน้ำมันดีเซล 39.34 บาท", "formula": "Fast-Hook", "version": "v8.3", "duration_sec": 59.85, "voice": "Puck", "cover_style": "A", "views": 0, "comments": 0, "likes": 0, "avg_watch_pct": 0.0, "notes": "TikTok Safe bottom:410px"},
    {"ep": "EP.10", "title": "ซูเปอร์เอลนีโญ 2570 กับฝุ่น PM 2.5", "formula": "Mystery Thriller", "version": "v8.2", "duration_sec": 65.45, "voice": "Puck", "cover_style": "A", "views": 0, "comments": 0, "likes": 0, "avg_watch_pct": 0.0, "notes": "Adaptive Storytelling"},
    {"ep": "EP.11", "title": "ท่อส่งน้ำมันใต้ดินยาวที่สุดในอาเซียน", "formula": "Bar-Talk", "version": "v8.3", "duration_sec": 76.88, "voice": "Puck", "cover_style": "A", "views": 0, "comments": 0, "likes": 0, "avg_watch_pct": 0.0, "notes": "Untold Thai Fact"},
]


def load_tracker() -> dict[str, Any]:
    if not TRACKER_JSON.exists():
        data = {
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "episodes": SEED_EPISODES,
        }
        save_tracker(data)
        return data
    return json.loads(TRACKER_JSON.read_text(encoding="utf-8"))


def save_tracker(data: dict[str, Any]) -> None:
    data["updated_at"] = datetime.now(timezone.utc).isoformat()
    TRACKER_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    render_markdown(data)


def render_markdown(data: dict[str, Any]) -> None:
    lines = [
        "# HyperFrames Studio — Episode Analytics Tracker",
        f"_Updated: {data['updated_at']}_",
        "",
        "| EP | หัวข้อ | สูตรเล่าเรื่อง | เวอร์ชัน | ยาว (วิ) | เสียง | ปก | ยอดวิว | คอมเมนต์ | ดูจบ (%) |",
        "|---|---|---|---:|---:|---|---|---:|---:|---:|",
    ]
    for e in data["episodes"]:
        lines.append(
            f"| {e['ep']} | {e['title']} | {e['formula']} | {e['version']} | "
            f"{e['duration_sec']:.1f} | {e['voice']} | {e['cover_style']} | "
            f"{e['views']:,} | {e['comments']:,} | {e['avg_watch_pct']:.1f}% |"
        )
    TRACKER_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


def analyze(data: dict[str, Any]) -> dict[str, Any]:
    eps = data["episodes"]
    by_formula: dict[str, list[dict[str, Any]]] = {}
    for e in eps:
        by_formula.setdefault(e["formula"], []).append(e)
    formula_stats = {}
    for f, items in by_formula.items():
        with_views = [x for x in items if x["views"] > 0]
        formula_stats[f] = {
            "count": len(items),
            "avg_duration_sec": round(sum(x["duration_sec"] for x in items) / len(items), 1),
            "avg_views": round(sum(x["views"] for x in with_views) / len(with_views), 1) if with_views else None,
            "avg_comments": round(sum(x["comments"] for x in with_views) / len(with_views), 1) if with_views else None,
        }
    return {
        "total_episodes": len(eps),
        "avg_duration_sec": round(sum(e["duration_sec"] for e in eps) / max(1, len(eps)), 1),
        "by_formula": formula_stats,
        "tracker_md": str(TRACKER_MD),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="HyperFrames v9.0 Episode Analytics Tracker")
    sub = parser.add_subparsers(dest="cmd")

    sub.add_parser("summary")

    p_log = sub.add_parser("log-metrics")
    p_log.add_argument("--ep", required=True)
    p_log.add_argument("--views", type=int, required=True)
    p_log.add_argument("--comments", type=int, default=0)
    p_log.add_argument("--likes", type=int, default=0)
    p_log.add_argument("--watch-pct", type=float, default=0.0)

    p_add = sub.add_parser("add")
    p_add.add_argument("--ep", required=True)
    p_add.add_argument("--title", required=True)
    p_add.add_argument("--formula", required=True)
    p_add.add_argument("--version", default="v9.0")
    p_add.add_argument("--duration", type=float, required=True)
    p_add.add_argument("--voice", default="Puck (3.8)")
    p_add.add_argument("--cover", default="A")

    args = parser.parse_args()
    data = load_tracker()

    if args.cmd == "log-metrics":
        found = False
        for e in data["episodes"]:
            if e["ep"].upper() == args.ep.upper():
                e["views"] = args.views
                e["comments"] = args.comments
                e["likes"] = args.likes
                e["avg_watch_pct"] = args.watch_pct
                found = True
                break
        if not found:
            raise SystemExit(f"Episode {args.ep} not found")
        save_tracker(data)
    elif args.cmd == "add":
        data["episodes"].append({
            "ep": args.ep, "title": args.title, "formula": args.formula,
            "version": args.version, "duration_sec": args.duration,
            "voice": args.voice, "cover_style": args.cover,
            "views": 0, "comments": 0, "likes": 0, "avg_watch_pct": 0.0, "notes": "",
        })
        save_tracker(data)

    print(json.dumps(analyze(data), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
