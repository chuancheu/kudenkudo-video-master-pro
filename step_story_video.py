"""
step_story_video.py — Pipeline 3 bước: Nhập text/story → Chọn giọng TTS →
Xuất video (ảnh + voice + phụ đề).

Vì sao cần file riêng thay vì tái dùng thẳng "Đọc Story" (step_story_reader.py):
  "Đọc Story" chỉ tạo AUDIO (không phụ đề) và với nhiều engine, canh theo
  timestamp ƯỚC LƯỢNG (số ký tự / tốc độ đọc giả định) chứ không phải độ dài
  thật của giọng đọc — hợp cho nghe đơn thuần nhưng KHÔNG đủ để ghép phụ đề
  khớp audio (phụ đề hiện ra không đúng lúc giọng đọc câu đó).

Cách pipeline này giải quyết:
  1. Tách text thành từng "dòng phụ đề" (mỗi dòng ≈ 1 câu, dài tối đa
     `max_chars` ký tự để không tràn khung phụ đề).
  2. Với TỪNG dòng: gọi run_voiceover() (step3_voiceover.py) để lồng tiếng
     RIÊNG dòng đó (dùng chung engine/voice/rate với mọi engine sẵn có:
     edge, azure, elevenlabs, vbee, vieneu, piper, omnivoice...), rồi đo
     ĐỘ DÀI THẬT của audio vừa sinh ra bằng ffprobe.
  3. Ghép toàn bộ audio từng dòng nối tiếp nhau (chèn khoảng lặng `gap_ms`
     giữa các câu) → 1 file audio tổng.
  4. Dựng lại file SRT với timestamp THẬT dựa trên độ dài audio thật của
     từng dòng (không phải ước lượng) → phụ đề khớp chính xác giọng đọc.
  5. Gọi step_image_render.run_image_render() có sẵn để dựng video từ
     ảnh + audio tổng + SRT thật vừa tạo (kèm Ken Burns / logo / watermark /
     style phụ đề / chế độ khung ảnh crop-hoặc-pad 9:16...).

Cách làm này áp dụng ĐỒNG NHẤT cho MỌI engine TTS hiện có (không cần sửa
từng engine riêng), vì chỉ dựa vào 2 thứ mọi engine đều có: run_voiceover()
nhận 1 SRT (dù chỉ 1 dòng) và audio output đo được độ dài thật bằng ffprobe.
"""
from __future__ import annotations
import os
import re
import shutil
import tempfile
from typing import Callable, Optional

import pysrt
from pydub import AudioSegment

from step3_voiceover import run_voiceover
from step4_render import _get_duration
from step_image_render import (
    run_image_render, SUPPORTED_IMAGE_EXTS,
    LogoOptions, SubtitleStyle, TextWatermarkOptions,
)

# ══════════════════════════════════════════════════════════════════════════
# TÁCH TEXT THÀNH TỪNG DÒNG PHỤ ĐỀ
# ══════════════════════════════════════════════════════════════════════════

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[\.\!\?…])\s+")


def _hard_split(sentence: str, max_chars: int) -> list[str]:
    """Cắt 1 câu quá dài (không có dấu ngắt câu ở giữa) thành nhiều mảnh,
    ưu tiên cắt tại khoảng trắng gần nhất để không cắt vỡ từ."""
    parts = []
    s = sentence
    while len(s) > max_chars:
        cut = s.rfind(" ", 0, max_chars)
        if cut <= 0:
            cut = max_chars
        parts.append(s[:cut].strip())
        s = s[cut:].strip()
    if s:
        parts.append(s)
    return parts


def split_text_to_lines(text: str, max_chars: int = 100) -> list[str]:
    """Tách text dài thành danh sách dòng phụ đề (mỗi dòng ≈ 1 câu, tối đa
    `max_chars` ký tự). Giữ nguyên ranh giới đoạn văn (xuống dòng) của
    người dùng — không gộp 2 đoạn khác nhau vào chung 1 dòng phụ đề."""
    text = (text or "").strip()
    if not text:
        return []

    raw_paragraphs = [p.strip() for p in text.replace("\r\n", "\n").split("\n") if p.strip()]
    lines: list[str] = []

    for para in raw_paragraphs:
        sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(para) if s.strip()]
        buf = ""
        for s in sentences:
            pieces = _hard_split(s, max_chars) if len(s) > max_chars else [s]
            for piece in pieces:
                if not buf:
                    buf = piece
                elif len(buf) + 1 + len(piece) <= max_chars:
                    buf = f"{buf} {piece}"
                else:
                    lines.append(buf)
                    buf = piece
        if buf:
            lines.append(buf)

    return lines


# ══════════════════════════════════════════════════════════════════════════
# TTS TỪNG DÒNG + ĐO ĐỘ DÀI THẬT + GHÉP + DỰNG SRT THẬT
# ══════════════════════════════════════════════════════════════════════════

def _write_single_cue_srt(text_line: str, path: str) -> None:
    """Ghi 1 file .srt chỉ có ĐÚNG 1 dòng — timestamp ở đây KHÔNG quan
    trọng (chỉ cần hợp lệ để mọi engine TTS chấp nhận), vì pipeline này tự
    đo lại độ dài audio thật và tự dựng SRT thật ở bước sau."""
    subs = pysrt.SubRipFile()
    item = pysrt.SubRipItem(
        index=1,
        start=pysrt.SubRipTime(seconds=0),
        end=pysrt.SubRipTime(seconds=10),
        text=text_line,
    )
    subs.append(item)
    subs.save(path, encoding="utf-8")


def generate_story_audio_and_srt(
    text: str,
    engine: str,
    voice: str,
    output_audio: str,
    output_srt: str,
    rate: str = "+0%",
    max_chars: int = 100,
    gap_ms: int = 300,
    ffprobe: str = "ffprobe",
    keep_line_files: bool = False,
    segments_dir: Optional[str] = None,
    log_fn: Callable = print,
    cancel_fn: Callable = lambda: False,
    progress_fn: Callable = lambda p: None,
    **engine_kwargs,
) -> tuple[str, str]:
    """
    Lồng tiếng TỪNG DÒNG của `text` (dùng chung engine/voice/rate/kwargs với
    run_voiceover() — hoạt động với MỌI engine đã hỗ trợ ở step3_voiceover.py),
    đo độ dài audio THẬT của mỗi dòng, ghép nối tiếp thành 1 audio tổng, và
    dựng lại 1 file SRT với timestamp THẬT khớp chính xác audio đó.

    progress_fn chỉ tính tiến trình của giai đoạn TTS này (0..1) — KHÔNG bao
    gồm giai đoạn dựng video ở bước sau (run_image_render có progress_fn
    riêng).

    Trả về (output_audio, output_srt).
    """
    lines = split_text_to_lines(text, max_chars=max_chars)
    if not lines:
        raise RuntimeError("Không có nội dung text để đọc — hãy nhập hoặc tải nội dung trước.")

    if keep_line_files and not segments_dir:
        segments_dir = os.path.splitext(output_audio)[0] + "_segments"
    if keep_line_files:
        os.makedirs(segments_dir, exist_ok=True)
        log_fn(f"[Story→Video] Lưu audio từng dòng vào: {segments_dir}")

    tmp_dir = tempfile.mkdtemp(prefix="vmp_storyvid_")
    n = len(lines)
    log_fn(f"[Story→Video] Tách text thành {n} dòng phụ đề — bắt đầu lồng tiếng từng dòng...")

    # Đa giọng theo nhân vật (vd engine=omnivoice + omnivoice_speaker_map)
    # KHÔNG cần xử lý gì riêng ở đây — mỗi dòng vẫn được gói thành 1 SRT
    # 1-dòng rồi gọi run_voiceover() y hệt engine khác, và **engine_kwargs
    # (bao gồm omnivoice_speaker_map nếu có) được forward nguyên vẹn xuống
    # đó ở lệnh gọi bên dưới. Việc tách "Tên: lời thoại" -> chọn giọng diễn
    # ra BÊN TRONG run_voiceover()/tts_omnivoice(), không phải ở module này.
    # Chỉ log ra đây để dễ xác nhận đang chạy đa giọng khi debug.
    if engine_kwargs.get("omnivoice_speaker_map"):
        log_fn(f"[Story→Video] Đa giọng theo nhân vật: "
               f"{', '.join(engine_kwargs['omnivoice_speaker_map'].keys())} "
               f"— mỗi dòng text nên viết \"Tên: lời thoại\" trên 1 đoạn "
               f"riêng (xuống dòng) để nhận diện đúng nhân vật.")

    try:
        segments = []  # [{"text":..., "path":..., "dur_sec":...}]
        for i, line in enumerate(lines):
            if cancel_fn():
                raise RuntimeError("Đã hủy.")

            line_srt = os.path.join(tmp_dir, f"line_{i:04d}.srt")
            line_audio = os.path.join(tmp_dir, f"line_{i:04d}.mp3")
            _write_single_cue_srt(line, line_srt)

            log_fn(f"[Story→Video] ({i + 1}/{n}) Đang đọc: {line[:60]}{'...' if len(line) > 60 else ''}")
            run_voiceover(
                line_srt, line_audio,
                engine=engine, voice=voice, rate=rate,
                log_fn=log_fn, cancel_fn=cancel_fn, progress_fn=None,
                **engine_kwargs,
            )

            if not os.path.exists(line_audio):
                raise RuntimeError(f"Dòng {i + 1} không tạo được audio: {line[:60]}")

            dur_sec = _get_duration(ffprobe, line_audio)
            if dur_sec <= 0:
                raise RuntimeError(f"Không đọc được độ dài audio của dòng {i + 1} (file có thể bị lỗi).")

            if keep_line_files:
                seg_name = f"{i:04d}.mp3"
                shutil.copy2(line_audio, os.path.join(segments_dir, seg_name))

            segments.append({"text": line, "path": line_audio, "dur_sec": dur_sec})
            progress_fn((i + 1) / n)

        # ── Ghép audio nối tiếp + dựng SRT với timestamp THẬT ──────────────
        log_fn("[Story→Video] Ghép audio từng dòng + dựng phụ đề khớp thời lượng thật...")
        timeline = AudioSegment.silent(0)
        gap = AudioSegment.silent(gap_ms) if gap_ms > 0 else None
        srt_out = pysrt.SubRipFile()
        cur_ms = 0

        for idx, seg in enumerate(segments):
            audio = AudioSegment.from_file(seg["path"])
            if idx > 0 and gap is not None:
                timeline += gap
                cur_ms += gap_ms
            timeline += audio

            start_ms = cur_ms
            end_ms = cur_ms + int(seg["dur_sec"] * 1000)
            srt_out.append(pysrt.SubRipItem(
                index=idx + 1,
                start=pysrt.SubRipTime.from_ordinal(start_ms),
                end=pysrt.SubRipTime.from_ordinal(end_ms),
                text=seg["text"],
            ))
            cur_ms = end_ms

        os.makedirs(os.path.dirname(os.path.abspath(output_audio)) or ".", exist_ok=True)
        fmt = os.path.splitext(output_audio)[1].replace(".", "") or "mp3"
        timeline.export(output_audio, format=fmt)
        srt_out.save(output_srt, encoding="utf-8")

        log_fn(f"[Story→Video] ✔ Audio tổng: {output_audio} ({len(timeline) / 1000:.1f}s)")
        log_fn(f"[Story→Video] ✔ Phụ đề khớp thật: {output_srt}")
        return output_audio, output_srt
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


# ══════════════════════════════════════════════════════════════════════════
# CORE: run_story_to_video — TTS từng dòng + dựng video từ ảnh
# ══════════════════════════════════════════════════════════════════════════

def run_story_to_video(
    text: str,
    image_paths: list[str],
    output_path: str,
    engine: str = "edge",
    voice: str = "",
    rate: str = "+0%",
    max_chars: int = 100,
    gap_ms: int = 300,
    ken_burns: bool = False,
    fit_mode: str = "crop",
    logo: Optional[LogoOptions] = None,
    watermark: Optional[TextWatermarkOptions] = None,
    style: Optional[SubtitleStyle] = None,
    bg_color: str = "3a3a3a",
    mix_ratio: float = 0.4,
    crf: int = 22,
    preset: str = "fast",
    audio_bitrate: str = "192k",
    ffmpeg: str = "ffmpeg",
    ffprobe: str = "ffprobe",
    keep_audio_srt: bool = True,
    log_fn: Callable = print,
    cancel_fn: Callable = lambda: False,
    progress_fn: Callable = lambda p: None,
    **engine_kwargs,
) -> str:
    """
    Pipeline 3 bước gộp thành 1 lệnh gọi:
      ① text/story  ② engine + voice TTS  ③ ảnh → video (voice + ảnh + phụ đề)

    progress_fn: 0.0-0.5 = giai đoạn lồng tiếng từng dòng,
                 0.5-1.0 = giai đoạn dựng video (render).

    keep_audio_srt=True (mặc định): giữ lại audio tổng + SRT thật đã tạo
    cạnh video output (hậu tố "_audio.mp3" / ".srt") để nghe/xem lại hoặc
    tái sử dụng cho lần dựng khác — không tốn thêm chi phí tạo lại từ đầu.

    **engine_kwargs: forward nguyên vẹn xuống run_voiceover() cho từng
    dòng — với engine="omnivoice", truyền omnivoice_speaker_map={"Tên":
    {"voice": "..."}} để tự đổi giọng theo nhân vật khi `text` viết theo
    dòng "Tên: lời thoại" (mỗi nhân vật 1 đoạn/paragraph riêng, xuống dòng
    rõ ràng — tránh gộp chung nhiều nhân vật vào 1 dòng phụ đề bị cắt bởi
    max_chars, có thể làm mất tiền tố "Tên:" ở phần bị cắt tiếp theo).

    Trả về đường dẫn video output.
    """
    if not image_paths:
        raise RuntimeError("Cần ít nhất 1 ảnh.")
    if not (text or "").strip():
        raise RuntimeError("Cần nhập nội dung text/story.")

    output_path = output_path or os.path.splitext(image_paths[0])[0] + "_STORY_916.mp4"
    os.makedirs(os.path.dirname(os.path.abspath(output_path)) or ".", exist_ok=True)
    base_out = os.path.splitext(output_path)[0]

    audio_path = f"{base_out}_audio.mp3" if keep_audio_srt else tempfile.mktemp(suffix="_audio.mp3")
    srt_path = f"{base_out}.srt" if keep_audio_srt else tempfile.mktemp(suffix=".srt")

    try:
        generate_story_audio_and_srt(
            text=text, engine=engine, voice=voice, rate=rate,
            output_audio=audio_path, output_srt=srt_path,
            max_chars=max_chars, gap_ms=gap_ms, ffprobe=ffprobe,
            log_fn=log_fn, cancel_fn=cancel_fn,
            progress_fn=lambda p: progress_fn(p * 0.5),
            **engine_kwargs,
        )

        if cancel_fn():
            raise RuntimeError("Đã hủy.")

        result = run_image_render(
            image_paths=image_paths,
            audio_path=audio_path,
            srt_path=srt_path,
            output_path=output_path,
            ken_burns=ken_burns,
            fit_mode=fit_mode,
            logo=logo,
            watermark=watermark,
            style=style,
            bg_color=bg_color,
            mix_ratio=mix_ratio,
            crf=crf,
            preset=preset,
            audio_bitrate=audio_bitrate,
            ffmpeg=ffmpeg,
            ffprobe=ffprobe,
            log_fn=log_fn,
            cancel_fn=cancel_fn,
            progress_fn=lambda p: progress_fn(0.5 + p * 0.5),
        )
        return result
    finally:
        if not keep_audio_srt:
            for p in (audio_path, srt_path):
                try:
                    os.remove(p)
                except Exception:
                    pass
