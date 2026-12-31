"""
long_to_short.py — Tự động cắt Video dài thành nhiều Short (Long-to-Short Auto Clipper).

Quy trình:
  1. Whisper STT nhận diện nội dung toàn bộ video dài (hoặc dùng SRT có sẵn).
  2. AI (Gemini / DeepSeek, hoặc Heuristic nếu offline) phân tích kịch bản theo timestamp,
     chọn ra N đoạn cao trào/viral nhất (mặc định 30–60s).
  3. Tự động cắt video, dịch chuyển timestamp SRT về 00:00:00, và render chuẩn 9:16 kèm phụ đề.
"""

from __future__ import annotations
import os
import re
import json
import math
import subprocess
import tempfile
import urllib.request
from dataclasses import dataclass, field
from typing import Callable, Optional

import pysubs2

from step1_stt import run_stt
from step4_render import (
    run_render, RenderOptions, SubtitleStyle, LogoOptions,
    TextWatermarkOptions, AntiCopyrightOptions, BgmOptions, _get_duration,
)


@dataclass
class HighlightSegment:
    index: int
    start_sec: float
    end_sec: float
    title: str = ""
    hook_text: str = ""
    reason: str = ""
    score: float = 0.0
    selected: bool = True

    @property
    def duration(self) -> float:
        return max(0.0, self.end_sec - self.start_sec)

    @property
    def time_range_str(self) -> str:
        return f"{_fmt_mmss(self.start_sec)} → {_fmt_mmss(self.end_sec)} ({self.duration:.0f}s)"


def _fmt_mmss(sec: float) -> str:
    sec = max(0, int(round(sec)))
    m, s = divmod(sec, 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def _slugify(text: str, max_len: int = 32) -> str:
    s = re.sub(r"[^\w\s-]", "", text, flags=re.UNICODE).strip().lower()
    s = re.sub(r"[-\s]+", "_", s)
    return (s[:max_len].strip("_")) or "clip"


def _load_srt_lines(srt_path: str) -> list[tuple[float, float, str]]:
    subs = pysubs2.load(srt_path, encoding="utf-8")
    out: list[tuple[float, float, str]] = []
    for ev in subs:
        if ev.is_comment:
            continue
        txt = ev.plaintext.replace("\n", " ").strip()
        if not txt:
            continue
        out.append((ev.start / 1000.0, ev.end / 1000.0, txt))
    return out


def _snap_to_srt_bounds(
    start_s: float, end_s: float,
    lines: list[tuple[float, float, str]],
    min_sec: float, max_sec: float, total_dur: float
) -> tuple[float, float]:
    """Căn chỉnh mốc cắt vào ranh giới câu gần nhất trong SRT, đảm bảo [min_sec, max_sec]."""
    if not lines:
        s = max(0.0, start_s)
        e = min(total_dur, max(s + min_sec, min(s + max_sec, end_s)))
        return s, e

    # Tìm câu có start gần start_s nhất
    best_start = min(lines, key=lambda x: abs(x[0] - start_s))[0]
    best_start = max(0.0, best_start - 0.25)

    # Tìm câu có end gần end_s nhất sao cho dur nằm trong [min_sec, max_sec]
    target_end = min(total_dur, best_start + max(min_sec, min(max_sec, end_s - best_start)))
    candidates = [x[1] for x in lines if best_start + min_sec <= x[1] <= min(total_dur, best_start + max_sec)]
    if candidates:
        best_end = min(candidates, key=lambda x: abs(x - target_end))
        best_end = min(total_dur, best_end + 0.25)
    else:
        best_end = min(total_dur, best_start + min(max_sec, max(min_sec, target_end - best_start)))
    return round(best_start, 2), round(best_end, 2)


def _call_ai_highlights(
    transcript_text: str,
    total_dur: float,
    num_clips: int,
    min_sec: int,
    max_sec: int,
    engine: str,
    api_key: str,
    model_name: str,
    log_fn: Callable[[str], None] = print,
) -> list[dict]:
    prompt = (
        f"You are an expert short-form video editor (TikTok, Reels, YouTube Shorts).\n"
        f"Below is a timestamped transcript of a {total_dur:.0f}-second video.\n"
        f"Select the TOP {num_clips} most engaging, viral, emotional, or insightful highlight segments.\n"
        f"Rules:\n"
        f"- Each segment MUST be between {min_sec} and {max_sec} seconds long (end_sec - start_sec).\n"
        f"- Segments MUST NOT overlap.\n"
        f"- Start at a natural hook/sentence beginning and end at a complete thought.\n"
        f"- Write 'title' and 'hook_text' (3-6 punchy words for thumbnail) and 'reason' in Vietnamese.\n"
        f"Return ONLY a JSON array of objects with keys: "
        f"start_sec (number), end_sec (number), title (string), hook_text (string), reason (string), score (number 1-10).\n\n"
        f"TRANSCRIPT:\n{transcript_text}"
    )

    raw = ""
    if engine == "gemini":
        from google import genai
        client = genai.Client(api_key=api_key)
        resp = client.models.generate_content(
            model=model_name or "gemini-2.0-flash",
            contents=prompt,
        )
        raw = resp.text or ""
    elif engine == "deepseek":
        payload = json.dumps({
            "model": model_name or "deepseek-chat",
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.4,
        }).encode("utf-8")
        req = urllib.request.Request(
            "https://api.deepseek.com/chat/completions",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
        )
        with urllib.request.urlopen(req, timeout=90) as r:
            data = json.loads(r.read().decode("utf-8"))
        raw = data["choices"][0]["message"]["content"]
    else:
        raise ValueError(f"Unsupported AI engine: {engine}")

    clean = re.sub(r"^```(?:json)?\s*", "", raw.strip())
    clean = re.sub(r"\s*```$", "", clean)
    m = re.search(r"\[.*\]", clean, re.DOTALL)
    if m:
        clean = m.group(0)
    parsed = json.loads(clean)
    if not isinstance(parsed, list):
        raise ValueError("AI không trả về JSON array hợp lệ.")
    return parsed


def _heuristic_highlights(
    lines: list[tuple[float, float, str]],
    total_dur: float,
    num_clips: int,
    min_sec: int,
    max_sec: int,
) -> list[dict]:
    """Fallback thông minh khi không có API key: chọn các cửa sổ có mật độ lời & cảm xúc cao nhất."""
    if total_dur <= 0:
        return []
    target_len = min(max_sec, max(min_sec, (min_sec + max_sec) / 2.0))
    step = max(10.0, target_len * 0.5)
    windows: list[tuple[float, float, float, str]] = []

    t = 0.0
    while t + min_sec <= total_dur:
        w_end = min(total_dur, t + target_len)
        seg_texts = [txt for s, e, txt in lines if e >= t and s <= w_end]
        joined = " ".join(seg_texts)
        word_count = len(joined.split())
        exclaim_bonus = joined.count("!") * 6 + joined.count("?") * 5
        score = word_count + exclaim_bonus
        first_line = seg_texts[0] if seg_texts else f"Đoạn cao trào {_fmt_mmss(t)}"
        windows.append((score, t, w_end, first_line))
        t += step

    if not windows:
        return [{
            "start_sec": 0.0,
            "end_sec": min(total_dur, float(max_sec)),
            "title": "Highlight 1",
            "hook_text": "Đừng bỏ lỡ đoạn này",
            "reason": "Đoạn mở đầu video",
            "score": 7.0,
        }]

    windows.sort(key=lambda x: x[0], reverse=True)
    chosen: list[dict] = []
    for score, s, e, preview in windows:
        if any(not (e <= c["start_sec"] or s >= c["end_sec"]) for c in chosen):
            continue
        short_title = " ".join(preview.split()[:8])
        chosen.append({
            "start_sec": s,
            "end_sec": e,
            "title": short_title or f"Highlight {len(chosen)+1}",
            "hook_text": " ".join(preview.split()[:5]).upper(),
            "reason": "Mật độ nội dung & cao trào cao (Heuristic)",
            "score": round(min(10.0, 5.0 + score / 40.0), 1),
        })
        if len(chosen) >= num_clips:
            break

    chosen.sort(key=lambda x: x["start_sec"])
    return chosen


def analyze_highlights(
    video_path: str,
    srt_path: str = "",
    whisper_model: str = "base",
    language: Optional[str] = None,
    num_clips: int = 5,
    min_sec: int = 30,
    max_sec: int = 60,
    engine: str = "gemini",
    api_key: str = "",
    model_name: str = "gemini-2.0-flash",
    ffprobe: str = "ffprobe",
    log_fn: Callable[[str], None] = print,
    cancel_fn: Callable[[], bool] = lambda: False,
    stt_engine: str = "whisper",
    hf_token: str = "",
    ffmpeg: str = "ffmpeg",
) -> tuple[list[HighlightSegment], str]:
    """
    Phân tích video dài -> trả về (danh sách HighlightSegment, đường dẫn file SRT đầy đủ).
    """
    if not os.path.isfile(video_path):
        raise FileNotFoundError(f"Không tìm thấy video: {video_path}")

    total_dur = _get_duration(video_path, ffprobe)
    if total_dur <= 0:
        raise RuntimeError("Không đọc được thời lượng video.")

    # Bước 1: Lấy SRT (dùng sẵn hoặc chạy Whisper)
    if srt_path and os.path.isfile(srt_path):
        log_fn(f"[AutoClip] 📄 Dùng SRT có sẵn: {os.path.basename(srt_path)}")
        full_srt = srt_path
    elif stt_engine == "quan":
        import step1_quan
        full_srt = f"{os.path.splitext(video_path)[0]}_full_stt.srt"
        log_fn("[AutoClip] 🎤 Đang chạy QUAN-Transcribe (tiếng Việt) cho video dài...")
        step1_quan.run_quan_stt(video_path, full_srt, ffmpeg=ffmpeg, hf_token=hf_token,
                                log_fn=log_fn, cancel_fn=cancel_fn)
    else:
        base = os.path.splitext(video_path)[0]
        full_srt = f"{base}_full_stt.srt"
        log_fn(f"[AutoClip] 🎤 Đang chạy Whisper ({whisper_model}) nhận diện nội dung video dài...")
        run_stt(
            video_path=video_path,
            output_srt=full_srt,
            whisper_model=whisper_model,
            language=None if (not language or language == "auto") else language,
            log_fn=log_fn,
            cancel_fn=cancel_fn,
        )

    if cancel_fn():
        raise RuntimeError("Đã huỷ.")

    lines = _load_srt_lines(full_srt)
    log_fn(f"[AutoClip] ✔ Đọc được {len(lines)} câu thoại (tổng thời lượng {total_dur:.0f}s).")

    # Gom transcript rút gọn gửi AI (giới hạn ~14,000 ký tự để vừa context)
    transcript_rows = [f"[{s:.1f}s-{e:.1f}s] {txt}" for s, e, txt in lines]
    transcript_text = "\n".join(transcript_rows)
    if len(transcript_text) > 14000:
        # Lấy mẫu đều nếu video quá dài (>2 tiếng)
        step = max(1, len(transcript_rows) // 350)
        transcript_text = "\n".join(transcript_rows[::step])

    # Bước 2: AI chọn cao trào
    raw_items: list[dict] = []
    use_ai = engine in ("gemini", "deepseek") and bool(api_key.strip())
    if use_ai:
        try:
            log_fn(f"[AutoClip] 🧠 Đang nhờ {engine.upper()} chọn {num_clips} đoạn cao trào ({min_sec}-{max_sec}s)...")
            raw_items = _call_ai_highlights(
                transcript_text=transcript_text,
                total_dur=total_dur,
                num_clips=num_clips,
                min_sec=min_sec,
                max_sec=max_sec,
                engine=engine,
                api_key=api_key.strip(),
                model_name=model_name,
                log_fn=log_fn,
            )
        except Exception as e:
            log_fn(f"[AutoClip] ⚠ AI phân tích lỗi ({e}) — chuyển sang chế độ Heuristic.")
            raw_items = []
    else:
        log_fn("[AutoClip] ℹ Không có API key hoặc đang chọn Heuristic — tự động chấm điểm mật độ cao trào.")

    if not raw_items:
        raw_items = _heuristic_highlights(lines, total_dur, num_clips, min_sec, max_sec)

    highlights: list[HighlightSegment] = []
    for idx, item in enumerate(raw_items, 1):
        try:
            s0 = float(item.get("start_sec", 0))
            e0 = float(item.get("end_sec", s0 + min_sec))
        except (TypeError, ValueError):
            continue
        s, e = _snap_to_srt_bounds(s0, e0, lines, min_sec, max_sec, total_dur)
        if e - s < 5:
            continue
        # Tránh chồng lấn với các clip trước
        if any(not (e <= h.start_sec or s >= h.end_sec) for h in highlights):
            continue
        highlights.append(HighlightSegment(
            index=len(highlights) + 1,
            start_sec=s,
            end_sec=e,
            title=str(item.get("title", f"Clip {idx}")).strip(),
            hook_text=str(item.get("hook_text", "")).strip(),
            reason=str(item.get("reason", "")).strip(),
            score=float(item.get("score", 8.0) or 8.0),
            selected=True,
        ))

    highlights.sort(key=lambda h: h.start_sec)
    for i, h in enumerate(highlights, 1):
        h.index = i

    log_fn(f"[AutoClip] ✅ Đã chọn xong {len(highlights)} đoạn cao trào!")
    return highlights, full_srt


def _slice_srt(full_srt: str, start_sec: float, end_sec: float, out_srt: str) -> str:
    """Trích xuất các dòng phụ đề trong [start_sec, end_sec] và dịch chuyển về 0."""
    subs = pysubs2.load(full_srt, encoding="utf-8")
    out = pysubs2.SSAFile()
    s_ms = int(start_sec * 1000)
    e_ms = int(end_sec * 1000)
    for ev in subs:
        if ev.is_comment:
            continue
        if ev.end <= s_ms or ev.start >= e_ms:
            continue
        new_ev = ev.copy()
        new_ev.start = max(0, ev.start - s_ms)
        new_ev.end = min(e_ms - s_ms, ev.end - s_ms)
        if new_ev.end > new_ev.start:
            out.append(new_ev)
    out.save(out_srt, encoding="utf-8")
    return out_srt


def cut_and_render_clips(
    video_path: str,
    full_srt: str,
    highlights: list[HighlightSegment],
    output_dir: str = "",
    render_916: bool = True,
    style: Optional[SubtitleStyle] = None,
    logo: Optional[LogoOptions] = None,
    watermark: Optional[TextWatermarkOptions] = None,
    anti_copyright: Optional[AntiCopyrightOptions] = None,
    bgm: Optional[BgmOptions] = None,
    bg_color: str = "3a3a3a",
    crf: int = 22,
    preset: str = "fast",
    ffmpeg: str = "ffmpeg",
    ffprobe: str = "ffprobe",
    log_fn: Callable[[str], None] = print,
    cancel_fn: Callable[[], bool] = lambda: False,
    progress_fn: Callable[[float], None] = lambda p: None,
) -> list[str]:
    """
    Cắt từng đoạn HighlightSegment thành file clip riêng, tạo SRT tương ứng,
    và (tuỳ chọn) render sang chuẩn 9:16 kèm phụ đề + logo + watermark.
    Trả về danh sách đường dẫn file video thành phẩm.
    """
    selected = [h for h in highlights if h.selected]
    if not selected:
        raise ValueError("Chưa chọn đoạn cao trào nào để cắt.")

    if not output_dir.strip():
        base_name = os.path.splitext(os.path.basename(video_path))[0]
        output_dir = os.path.join(os.path.dirname(video_path), f"{base_name}_shorts")
    os.makedirs(output_dir, exist_ok=True)

    outputs: list[str] = []
    total = len(selected)

    for idx, seg in enumerate(selected):
        if cancel_fn():
            raise RuntimeError("Đã huỷ.")

        slug = _slugify(seg.title)
        clip_prefix = os.path.join(output_dir, f"short_{idx+1:02d}_{slug}")
        raw_clip = f"{clip_prefix}_raw.mp4"
        clip_srt = f"{clip_prefix}.srt"
        final_clip = f"{clip_prefix}_916.mp4" if render_916 else f"{clip_prefix}.mp4"

        log_fn(f"\n[AutoClip] ✂️ [{idx+1}/{total}] Cắt {seg.time_range_str} — {seg.title}")

        # 1. Cắt đoạn video chính xác bằng FFmpeg
        dur = max(1.0, seg.end_sec - seg.start_sec)
        cmd = [
            ffmpeg, "-y",
            "-ss", f"{seg.start_sec:.3f}",
            "-i", video_path,
            "-t", f"{dur:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
            "-c:a", "aac", "-b:a", "192k",
            raw_clip,
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0 or not os.path.isfile(raw_clip):
            raise RuntimeError(f"FFmpeg cắt clip {idx+1} thất bại: {proc.stderr[-400:]}")

        # 2. Cắt SRT cho clip
        _slice_srt(full_srt, seg.start_sec, seg.end_sec, clip_srt)

        # 3. Render 9:16 kèm phụ đề nếu bật
        if render_916:
            opts = RenderOptions(
                video_path=raw_clip,
                srt_path=clip_srt,
                output_path=final_clip,
                style=style or SubtitleStyle(),
                logo=logo or LogoOptions(),
                watermark=watermark or TextWatermarkOptions(),
                anti_copyright=anti_copyright or AntiCopyrightOptions(),
                bgm=bgm or BgmOptions(),
                keep_orig=True,
                mix_ratio=1.0,
                orig_volume=1.0,
                crf=crf,
                preset=preset,
                bg_color=bg_color,
                ffmpeg=ffmpeg,
                ffprobe=ffprobe,
            )
            run_render(
                opts=opts,
                log_fn=log_fn,
                cancel_fn=cancel_fn,
                progress_fn=lambda p, i=idx: progress_fn((i + p) / total),
            )
            try:
                os.remove(raw_clip)
            except Exception:
                pass
        else:
            os.replace(raw_clip, final_clip)
            progress_fn((idx + 1) / total)

        outputs.append(final_clip)
        log_fn(f"[AutoClip] ✅ Xuất clip {idx+1}/{total}: {final_clip}")

    progress_fn(1.0)
    return outputs
