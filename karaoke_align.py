"""
karaoke_align.py — Trích timestamp từng từ từ audio giọng đọc đã tạo, dùng để
build phụ đề kiểu karaoke (chữ đổi màu theo từng từ đang đọc).

Ý TƯỞNG: KHÔNG phụ thuộc engine TTS nào tạo ra audio (OmniVoice, Edge,
ElevenLabs, Piper...) — chỉ cần audio giọng đọc CUỐI CÙNG (đã ghép đúng vị
trí timeline gốc, mode position=start), chạy Whisper (word_timestamps=True)
LẦN THỨ 2 trên chính file này để lấy timestamp từng từ. Vì audio đã nằm đúng
vị trí timeline, timestamp trả về khớp THẲNG với video — không cần quy đổi.

Chỉ nên gọi khi bật chế độ Karaoke (tốn thêm ~10-30s xử lý mỗi video tuỳ độ
dài + model Whisper dùng).
"""
from __future__ import annotations
import os
from dataclasses import dataclass
from typing import Callable

import pysubs2
from step1_stt import load_whisper_model


@dataclass
class WordTiming:
    word:  str
    start: float   # giây, tính từ đầu file audio giọng đọc
    end:   float


def get_word_timestamps(
    audio_path:    str,
    whisper_model: str = "base",
    language:      str | None = "vi",
    log_fn:        Callable[[str], None] = print,
    cancel_fn:     Callable[[], bool] = lambda: False,
) -> list[WordTiming]:
    """Chạy Whisper (word_timestamps=True) trên file audio giọng đọc đã tạo,
    trả về danh sách từ + thời điểm bắt đầu/kết thúc theo TOÀN BỘ audio này.
    """
    if not audio_path or not os.path.isfile(audio_path):
        raise RuntimeError(f"Không tìm thấy audio giọng đọc: {audio_path}")

    log_fn(f"[Karaoke] Đang phân tích timing từng từ (model={whisper_model})...")
    model = load_whisper_model(whisper_model, log_fn)

    segments_gen, info = model.transcribe(
        audio_path,
        language=language,
        beam_size=5,
        word_timestamps=True,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 300},
    )

    words: list[WordTiming] = []
    for seg in segments_gen:
        if cancel_fn():
            raise RuntimeError("Đã huỷ.")
        if not seg.words:
            continue
        for w in seg.words:
            wt = (w.word or "").strip()
            if wt:
                words.append(WordTiming(word=wt, start=w.start, end=w.end))

    log_fn(f"[Karaoke] ✔ Nhận diện {len(words)} từ trong audio giọng đọc.")
    return words


def _split_display_words(text: str) -> list[str]:
    """Tách 1 dòng SRT thành danh sách từ HIỂN THỊ (giữ nguyên dấu câu dính
    liền, chỉ tách theo khoảng trắng — khớp đúng cách người xem đọc từng
    'cụm chữ' trên màn hình, không cố tách âm tiết tiếng Việt)."""
    return [w for w in text.replace("\\N", " ").replace("\n", " ").split(" ") if w.strip()]


def assign_karaoke_timing(
    srt_path: str,
    words:    list[WordTiming],
    log_fn:   Callable[[str], None] = print,
) -> dict[int, list[tuple[str, float, float]]]:
    """Khớp danh sách từ (có timestamp từ Whisper) vào TỪNG DÒNG trong SRT.

    Trả về: {event_index: [(text_tu, start_sec, end_sec), ...], ...}
    event_index là chỉ số 0-based trong pysubs2.SSAFile.events, PHẢI dùng
    cùng cách load SRT (pysubs2.load) như lúc build ASS để khớp đúng thứ tự.

    Với mỗi dòng SRT [line_start, line_end]:
      - Lấy các từ Whisper có điểm giữa nằm trong khung này.
      - Số lượng từ Whisper KHỚP số từ hiển thị của dòng -> gán 1-1 theo thứ
        tự (CHÍNH XÁC, dùng đúng timestamp Whisper).
      - KHÔNG khớp số lượng (Whisper tách từ khác văn bản gốc — thường gặp
        với số/viết tắt/từ ghép tiếng Việt) -> fallback: chia đều thời gian
        trong khung [line_start, line_end] cho các từ hiển thị (vẫn tốt hơn
        ước lượng thuần vì mốc line_start/line_end vẫn là mốc THẬT đo bằng
        ffprobe, không phải suy diễn theo số ký tự).
    """
    subs = pysubs2.load(srt_path, encoding="utf-8")
    result: dict[int, list[tuple[str, float, float]]] = {}

    exact_count = 0
    fallback_count = 0

    for i, ev in enumerate(subs.events):
        line_start = ev.start / 1000.0
        line_end   = ev.end / 1000.0
        display_words = _split_display_words(ev.text)
        if not display_words:
            continue

        in_window = [
            w for w in words
            if line_start <= (w.start + w.end) / 2.0 < line_end
        ]

        if len(in_window) == len(display_words):
            result[i] = [(disp, w.start, w.end) for disp, w in zip(display_words, in_window)]
            exact_count += 1
        else:
            n = len(display_words)
            dur = max(line_end - line_start, 0.05)
            step = dur / n
            result[i] = [
                (disp, line_start + k * step, line_start + (k + 1) * step)
                for k, disp in enumerate(display_words)
            ]
            fallback_count += 1

    total = exact_count + fallback_count
    log_fn(f"[Karaoke] Khớp chính xác {exact_count}/{total} dòng, "
           f"ước lượng {fallback_count}/{total} dòng (số từ Whisper nhận diện "
           f"không khớp số từ hiển thị).")
    return result


def build_karaoke_words(
    srt_path:      str,
    voiceover_path: str,
    whisper_model: str = "base",
    language:      str | None = "vi",
    log_fn:        Callable[[str], None] = print,
    cancel_fn:     Callable[[], bool] = lambda: False,
) -> dict[int, list[tuple[str, float, float]]]:
    """Hàm tiện ích gộp 2 bước trên — dùng trực tiếp từ pipeline.py/app.py."""
    words = get_word_timestamps(
        voiceover_path, whisper_model=whisper_model, language=language,
        log_fn=log_fn, cancel_fn=cancel_fn,
    )
    if cancel_fn():
        raise RuntimeError("Đã huỷ.")
    return assign_karaoke_timing(srt_path, words, log_fn=log_fn)
