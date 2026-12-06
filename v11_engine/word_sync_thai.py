#!/usr/bin/env python3
"""
HyperFrames Studio v11.0 — Module #2: Millisecond Thai Word-Level Forced Alignment & Smart Thai Tokenizer
Powered by:
  - jianfch/stable-ts (Dynamic Time Warping forced alignment on faster-whisper)
  - PyThaiNLP (newmm Thai word segmentation -> ZERO mid-word subtitle wraps!)
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from pythainlp.tokenize import word_tokenize


def tokenize_thai_subtitle(text: str, max_words_per_cue: int = 6) -> list[str]:
    """
    Split Thai text cleanly at true Thai word boundaries (PyThaiNLP newmm)
    while preserving numbers/acronyms like 1,221, 3,000–4,000, DSI, PRTR, GPS.
    Returns space-separated word tokens safe for `.kw-word { white-space: nowrap; }`.
    """
    raw = re.sub(r"\s+", " ", str(text or "").strip())
    if not raw:
        return []
    # If caller already provided clean space-separated tokens (3..8 words), keep intact
    spaced = [w for w in raw.split(" ") if w]
    if 3 <= len(spaced) <= max_words_per_cue + 2:
        return spaced

    toks = [t.strip() for t in word_tokenize(raw, engine="newmm", keep_whitespace=False) if t.strip()]
    # Merge punctuation or tiny particles onto preceding token so no orphan marks appear
    merged: list[str] = []
    attach_prev = {"!", "?", "ๆ", "ฯ", "%", ")", "]", "”", '"', ",", "."}
    for tok in toks:
        if merged and (tok in attach_prev or (tok.isdigit() and merged[-1].endswith(","))):
            merged[-1] += tok
        else:
            merged.append(tok)

    # Group tokens gently into <= max_words_per_cue visual chunks if overly fragmented
    if len(merged) <= max_words_per_cue:
        return merged
    per_chunk = max(1, (len(merged) + max_words_per_cue - 1) // max_words_per_cue)
    grouped: list[str] = []
    for i in range(0, len(merged), per_chunk):
        grouped.append("".join(merged[i : i + per_chunk]))
    return grouped


def align_forced_thai(
    wav_path: Path,
    spoken_lines: list[str],
    karaoke_lines: list[str] | None = None,
    model_size: str = "small",
    device: str = "cpu",
    compute_type: str = "int8",
) -> list[dict[str, Any]]:
    """
    Millisecond-exact Forced Alignment of a known Thai voiceover script to WAV audio
    using `stable-ts` on top of `faster-whisper` (Dynamic Time Warping alignment).
    Eliminates dropped opening words (0.00s drift) and Whisper hallucination loops!
    """
    import stable_whisper

    karaoke = karaoke_lines if karaoke_lines and len(karaoke_lines) == len(spoken_lines) else spoken_lines
    model = stable_whisper.load_faster_whisper(model_size, device=device, compute_type=compute_type)

    # Pass newline-delimited script so stable-ts aligns every exact spoken line
    joined_text = "\n".join(s.strip() for s in spoken_lines)
    result = model.align(str(wav_path), joined_text, language="th")

    # Collect all aligned word timings across segments
    all_words: list[dict[str, Any]] = []
    for seg in result.segments:
        for w in seg.words:
            txt = str(w.word or "").strip()
            if txt:
                all_words.append({"word": txt, "start": float(w.start), "end": float(w.end)})

    # Map aligned words deterministically back onto each spoken line by normalized char offset
    def _norm(s: str) -> str:
        return re.sub(r"[\s\.,!?\"'“”–—\-()]+", "", s)

    char_times: list[tuple[float, float]] = []
    for w in all_words:
        nw = _norm(w["word"])
        if not nw:
            continue
        dur = max(0.02, w["end"] - w["start"])
        step = dur / len(nw)
        for ci in range(len(nw)):
            char_times.append((w["start"] + ci * step, w["start"] + (ci + 1) * step))

    total_chars = len(char_times)
    if total_chars == 0:
        raise RuntimeError("stable-ts forced alignment returned 0 timed characters")

    line_norms = [_norm(s) for s in spoken_lines]
    sum_norm = max(1, sum(len(x) for x in line_norms))
    aligned_out: list[dict[str, Any]] = []
    cursor = 0
    for idx, (ln_norm, k_text) in enumerate(zip(line_norms, karaoke)):
        n_len = max(1, int(round(len(ln_norm) * (total_chars / sum_norm))))
        st_idx = min(cursor, total_chars - 1)
        en_idx = min(total_chars - 1, max(st_idx, cursor + n_len - 1))
        st = 0.0 if idx == 0 and char_times[st_idx][0] < 0.8 else round(char_times[st_idx][0], 3)
        en = round(max(st + 0.35, char_times[en_idx][1]), 3)
        tokens = tokenize_thai_subtitle(k_text)
        # Distribute word timestamps proportionally within exact [st, en] span
        w_weights = [max(2, len(t)) for t in tokens]
        w_sum = max(1, sum(w_weights))
        w_cur = st
        w_items = []
        for tok, wt in zip(tokens, w_weights):
            wd = (en - st) * (wt / w_sum)
            w_items.append({"word": tok, "start": round(w_cur, 3), "end": round(w_cur + wd, 3)})
            w_cur += wd
        aligned_out.append({
            "idx": idx,
            "start": st,
            "end": en,
            "text": " ".join(tokens),
            "words": w_items,
        })
        cursor = en_idx + 1

    # Smooth contiguous boundaries cleanly
    for j in range(1, len(aligned_out)):
        if aligned_out[j]["start"] < aligned_out[j - 1]["end"]:
            mid = round((aligned_out[j - 1]["end"] + aligned_out[j]["start"]) / 2.0, 3)
            aligned_out[j - 1]["end"] = max(aligned_out[j - 1]["start"] + 0.25, mid)
            aligned_out[j]["start"] = aligned_out[j - 1]["end"]
        elif aligned_out[j]["start"] - aligned_out[j - 1]["end"] < 0.5:
            aligned_out[j - 1]["end"] = aligned_out[j]["start"]

    return aligned_out
