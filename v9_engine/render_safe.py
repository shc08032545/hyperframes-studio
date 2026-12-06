#!/usr/bin/env python3
"""
HyperFrames Studio v9.0 — Invincible 30fps Safe Chunk Renderer + Lossless Concat + Cover Embedder
Uses non-blocking select.select() watchdog proven on EP.09 & EP.11:
  - -f 30 -w 1 -q standard --low-memory-mode --experimental-fast-capture=false
  - ~19-20s chunks, skips already-rendered chunks on resume
  - Non-blocking watchdog catches: 30s probe hang, 45s silent freeze hang, 60s sub-chunk heartbeatIndex:2 hang
  - FFmpeg Lossless Concat Demuxer (-c:v copy) + continuous mastered AAC audio
  - Separate Pass 2 cover embedding (attached_pic=1, NO -shortest)
"""

import argparse
import json
import os
import select
import signal
import subprocess
import time
from pathlib import Path

FFMPEG = "/home/antigravity/.local/bin/ffmpeg" if os.path.exists("/home/antigravity/.local/bin/ffmpeg") else "ffmpeg"


def kill_tree(proc: subprocess.Popen) -> None:
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(os.getpgid(proc.pid), sig)
        except Exception:
            pass
        time.sleep(1.2)


def render_chunk(project_dir: Path, start_s: float, end_s: float, out_mp4: Path, max_retries: int = 5) -> None:
    if out_mp4.exists() and out_mp4.stat().st_size > 400_000:
        print(f"[SKIP] {out_mp4.name} already rendered ({out_mp4.stat().st_size / 1e6:.2f} MB)", flush=True)
        return

    env = os.environ.copy()
    env["PATH"] = f"/home/antigravity/.local/bin:{env.get('PATH', '')}"
    cmd = [
        "hyperframes", "render",
        "-f", "30", "-w", "1", "-q", "standard",
        "--low-memory-mode",
        "--experimental-fast-capture=false",
        "--start", f"{start_s:.3f}",
        "--end", f"{end_s:.3f}",
        "-o", str(out_mp4),
    ]

    for attempt in range(1, max_retries + 1):
        out_mp4.unlink(missing_ok=True)
        print(f"=== [{out_mp4.name}] {start_s:.2f}s->{end_s:.2f}s attempt {attempt}/{max_retries} ===", flush=True)
        proc = subprocess.Popen(
            cmd,
            cwd=str(project_dir),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            preexec_fn=os.setsid,
        )
        assert proc.stdout is not None
        fd = proc.stdout.fileno()
        probe_done = False
        freeze_t: float | None = None
        in_capture = False
        stalled = False
        last_line_t = time.time()

        while True:
            ready, _, _ = select.select([fd], [], [], 2.0)
            now = time.time()
            if ready:
                line = proc.stdout.readline()
                if line:
                    last_line_t = now
                    print(line, end="", flush=True)
                    if "Composition ready" in line:
                        probe_done = True
                    if '"stage":"freeze"' in line:
                        freeze_t = now
                        in_capture = False
                    if '"phase":"capture_chunk"' in line and '"status":"start"' in line:
                        in_capture = True
                        freeze_t = None
                    if '"phase":"capture_chunk"' in line and '"status":"end"' in line:
                        freeze_t = now
                        in_capture = False
                    if "Still waiting for browser initialization" in line and not probe_done:
                        print("[WATCHDOG] Probe stalled at 30s -> fast-restarting!", flush=True)
                        stalled = True
                        kill_tree(proc)
                        break
                    if '"heartbeatIndex":2' in line or '"heartbeatIndex": 2' in line:
                        print("[WATCHDOG] Sub-chunk stuck at 60s -> fast-restarting!", flush=True)
                        stalled = True
                        kill_tree(proc)
                        break
                elif proc.poll() is not None:
                    break
            else:
                if proc.poll() is not None:
                    break
                if freeze_t is not None and not in_capture and (now - freeze_t > 45.0):
                    print(f"[WATCHDOG] Sub-chunk init silent {now - freeze_t:.0f}s -> fast-restarting!", flush=True)
                    stalled = True
                    kill_tree(proc)
                    break
                if now - last_line_t > 75.0:
                    print(f"[WATCHDOG] Total silence {now - last_line_t:.0f}s -> fast-restarting!", flush=True)
                    stalled = True
                    kill_tree(proc)
                    break

        rc = proc.wait()
        if rc == 0 and not stalled and out_mp4.exists() and out_mp4.stat().st_size > 400_000:
            print(f"[OK] {out_mp4.name} ({out_mp4.stat().st_size / 1e6:.2f} MB)", flush=True)
            return
        print(f"[RETRY] {out_mp4.name} attempt {attempt} exited rc={rc} stalled={stalled}", flush=True)
        time.sleep(2)
    raise RuntimeError(f"Chunk {start_s:.1f}-{end_s:.1f}s failed after {max_retries} attempts")


def render_full_episode(
    project_dir: Path,
    duration_sec: float,
    master_wav: Path,
    cover_jpg: Path | None,
    final_mp4: Path,
    chunk_sec: float = 18.0,
) -> dict[str, object]:
    chunks_dir = project_dir / "output" / "_chunks"
    chunks_dir.mkdir(parents=True, exist_ok=True)
    chunk_paths: list[Path] = []
    t = 0.0
    idx = 0
    while t < duration_sec - 0.05:
        nxt = min(duration_sec, round(t + chunk_sec, 3))
        cp = chunks_dir / f"chunk_{idx:02d}.mp4"
        render_chunk(project_dir, t, nxt, cp)
        chunk_paths.append(cp)
        t = nxt
        idx += 1

    concat_txt = chunks_dir / "concat.txt"
    concat_txt.write_text("\n".join(f"file '{p.resolve()}'" for p in chunk_paths) + "\n", encoding="utf-8")

    pass1_mp4 = final_mp4.with_suffix(".pass1.mp4")
    final_mp4.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            FFMPEG, "-y", "-v", "error",
            "-f", "concat", "-safe", "0", "-i", str(concat_txt),
            "-i", str(master_wav),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            "-movflags", "+faststart",
            str(pass1_mp4),
        ],
        check=True,
    )

    if cover_jpg and cover_jpg.exists():
        subprocess.run(
            [
                FFMPEG, "-y", "-v", "error",
                "-i", str(pass1_mp4),
                "-i", str(cover_jpg),
                "-map", "0:v:0", "-map", "0:a:0", "-map", "1:v:0",
                "-c:v:0", "copy", "-c:a", "copy", "-c:v:1", "mjpeg",
                "-disposition:v:1", "attached_pic",
                "-movflags", "+faststart",
                str(final_mp4),
            ],
            check=True,
        )
        pass1_mp4.unlink(missing_ok=True)
    else:
        pass1_mp4.replace(final_mp4)

    return {"final_mp4": str(final_mp4), "chunks": len(chunk_paths), "size_mb": round(final_mp4.stat().st_size / 1048576, 2)}


def main() -> None:
    parser = argparse.ArgumentParser(description="HyperFrames v9.0 Invincible Safe 30fps Chunk Renderer")
    parser.add_argument("--project", required=True)
    parser.add_argument("--duration", type=float, required=True)
    parser.add_argument("--audio", required=True)
    parser.add_argument("--cover")
    parser.add_argument("--out", required=True)
    parser.add_argument("--chunk-sec", type=float, default=18.0)
    args = parser.parse_args()
    res = render_full_episode(
        Path(args.project),
        args.duration,
        Path(args.audio),
        Path(args.cover) if args.cover else None,
        Path(args.out),
        chunk_sec=args.chunk_sec,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
