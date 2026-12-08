#!/usr/bin/env python3
import json, os, re, subprocess, sys
from pathlib import Path

EP = Path("/home/antigravity/shc08032545/hyperframes-studio/ep21_lamtakong_underground_power")
SPANS = {x["idx"]: (x["start"], x["end"]) for x in json.loads((EP / "assets/bg_chunks/spans.json").read_text())}
idx = int(sys.argv[1])
s, e = SPANS[idx]
dur = e - s
master_html = (EP / "qa/index_full_master.html.bak").read_text(encoding="utf-8")
patched = re.sub(
    r'<video id="bg-master"[^>]+></video>',
    f'<video id="bg-master" src="assets/bg_chunks/bg_{idx:02d}.mp4" data-start="{s:.2f}" data-duration="{dur:.2f}" muted playsinline preload="auto"></video>',
    master_html,
)
(EP / "index.html").write_text(patched, encoding="utf-8")
env = os.environ.copy()
env["PATH"] = f"/home/antigravity/.local/bin:{env.get('PATH', '')}"
out = EP / f"output/chunks8/chunk_{idx:02d}.mp4"
out.parent.mkdir(parents=True, exist_ok=True)
try:
    subprocess.run([
        "hyperframes", "render",
        "--start", f"{s:.2f}", "--end", f"{e:.2f}",
        "-f", "30", "-w", "1", "-q", "draft", "--video-frame-format=jpg",
        "--low-memory-mode", "--experimental-fast-capture=false",
        "-o", str(out),
    ], cwd=str(EP), env=env, check=True)
finally:
    (EP / "index.html").write_text(master_html, encoding="utf-8")
print(f"EP21 CHUNK {idx}/8 COMPLETE -> {out} ({out.stat().st_size // 1024} KB)", flush=True)
