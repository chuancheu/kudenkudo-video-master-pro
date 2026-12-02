"""
engines/piper_engine.py
Piper TTS - offline, chạy qua subprocess piper.exe / piper binary.

Cài đặt:
  1. Tải piper binary: https://github.com/rhasspy/piper/releases
  2. Tải model .onnx tiếng Việt (vd: vi_VN-vivos-x_low.onnx)
     https://huggingface.co/rhasspy/piper-voices/tree/main/vi/vi_VN
  3. Đặt đường dẫn model vào voice field trong UI.

Cách dùng trong UI:
  - Engine: piper
  - Voice/Model: D:/models/vi_VN-vivos-x_low.onnx
  - API Key: (để trống hoặc đường dẫn piper.exe nếu không trong PATH)
"""
import os, subprocess, tempfile, shutil
import pysrt
from pydub import AudioSegment

# Model Piper tiếng Việt có sẵn trên HuggingFace (rhasspy/piper-voices)
# Đã kiểm chứng đúng cấu trúc thư mục thực tế trên HF — xem VOICES.md của Piper:
# https://github.com/rhasspy/piper/blob/master/VOICES.md (mục Vietnamese / vi_VN)
# LƯU Ý: "vi_VN-vivos-low" (quality "low") KHÔNG tồn tại — vivos chỉ có "x_low".
PIPER_VI_MODELS = {
    "vi_VN-vais1000-medium":    "vi/vi_VN/vais1000/medium/vi_VN-vais1000-medium.onnx",       # ~63MB, chất lượng tốt nhất — khuyên dùng
    "vi_VN-vivos-x_low":        "vi/vi_VN/vivos/x_low/vi_VN-vivos-x_low.onnx",                # ~5MB, nhẹ, chất lượng thấp
    "vi_VN-25hours_single-low": "vi/vi_VN/25hours_single/low/vi_VN-25hours_single-low.onnx",  # ~63MB, giọng đơn 25h dữ liệu
}

DEFAULT_PIPER_EXE = "piper"   # hoặc "piper.exe" trên Windows


def _find_piper(exe_path=""):
    """Tìm piper binary: ưu tiên exe_path → PATH → cùng thư mục script."""
    if exe_path and os.path.isfile(exe_path):
        return exe_path
    found = shutil.which(exe_path or DEFAULT_PIPER_EXE)
    if found:
        return found
    # Thử cùng thư mục với engines/
    local = os.path.join(os.path.dirname(__file__), "..", "piper.exe")
    if os.path.isfile(local):
        return os.path.abspath(local)
    raise FileNotFoundError(
        "Không tìm thấy piper binary.\n"
        "Tải tại: https://github.com/rhasspy/piper/releases\n"
        "Sau đó đặt piper.exe vào thư mục app hoặc nhập đường dẫn vào 'TTS API Key'."
    )


def tts_piper(
    srt_file: str,
    output_audio: str,
    model_path: str = "",
    piper_exe: str = "",
    speed: float = 1.0,
    log_fn=print,
    cancel_fn=None,
):
    """
    Đọc SRT → tổng hợp từng segment bằng Piper → ghép thành file audio cuối.

    Args:
        srt_file:     Đường dẫn file .srt
        output_audio: Đường dẫn file đầu ra (.mp3 / .wav)
        model_path:   Đường dẫn file .onnx (bắt buộc)
        piper_exe:    Đường dẫn piper binary (để trống nếu đã trong PATH)
        speed:        Tốc độ đọc (0.5 – 2.0, mặc định 1.0)
        log_fn:       Hàm log
        cancel_fn:    Hàm kiểm tra cancel (trả về True để dừng)
    """
    if not model_path:
        raise ValueError(
            "Chưa chọn model Piper.\n"
            "Nhập đường dẫn file .onnx vào ô 'Voice / Model' trong UI.\n"
            "Tải model tại: https://huggingface.co/rhasspy/piper-voices/tree/main/vi/vi_VN"
        )
    if not os.path.isfile(model_path):
        raise FileNotFoundError(f"Không tìm thấy model: {model_path}")

    piper = _find_piper(piper_exe)
    log_fn(f"[Piper] Binary: {piper}")
    log_fn(f"[Piper] Model : {model_path}")

    subs = pysrt.open(srt_file, encoding="utf-8")
    if not subs:
        raise ValueError("File SRT rỗng.")

    tmpdir = tempfile.mkdtemp(prefix="piper_")
    segments: list[tuple[float, float, str]] = []  # (start_ms, end_ms, wav_path)

    try:
        for i, sub in enumerate(subs):
            if cancel_fn and cancel_fn():
                log_fn("[Piper] Đã hủy.")
                return None

            text = sub.text.replace("\n", " ").strip()
            if not text:
                continue

            start_ms = (sub.start.hours * 3600 + sub.start.minutes * 60 +
                        sub.start.seconds) * 1000 + sub.start.milliseconds
            end_ms   = (sub.end.hours * 3600 + sub.end.minutes * 60 +
                        sub.end.seconds) * 1000 + sub.end.milliseconds

            out_wav = os.path.join(tmpdir, f"seg_{i:04d}.wav")

            # Piper nhận text từ stdin, xuất WAV ra stdout hoặc file
            cmd = [
                piper,
                "--model", model_path,
                "--output_file", out_wav,
                "--length_scale", str(round(1.0 / max(speed, 0.1), 3)),
            ]

            log_fn(f"[Piper] {i+1}/{len(subs)}: {text[:40]}...")
            result = subprocess.run(
                cmd,
                input=text.encode("utf-8"),
                capture_output=True,
                timeout=30,
            )
            if result.returncode != 0:
                err = result.stderr.decode("utf-8", errors="replace")
                log_fn(f"[Piper] ⚠ Segment {i+1} lỗi: {err[:200]}")
                continue

            if os.path.isfile(out_wav):
                segments.append((start_ms, end_ms, out_wav))

        if not segments:
            raise RuntimeError("Không tạo được segment audio nào từ Piper.")

        log_fn(f"[Piper] Ghép {len(segments)} segments...")
        total_dur = int(segments[-1][1]) + 500
        timeline  = AudioSegment.silent(duration=total_dur)

        for start_ms, end_ms, wav_path in segments:
            seg_audio = AudioSegment.from_wav(wav_path)
            # Fit vào khoảng thời gian SRT nếu cần
            slot_ms = end_ms - start_ms
            if len(seg_audio) > slot_ms * 1.15:
                # Speed up nhẹ để khớp
                ratio = len(seg_audio) / slot_ms
                seg_audio = seg_audio.speedup(playback_speed=min(ratio, 2.0))
            timeline = timeline.overlay(seg_audio, position=int(start_ms))

        ext = os.path.splitext(output_audio)[1].lower().lstrip(".")
        fmt = ext if ext in ("mp3", "wav", "ogg", "flac") else "mp3"
        timeline.export(output_audio, format=fmt)
        log_fn(f"[Piper] ✅ Xong → {output_audio}")
        return output_audio

    finally:
        # Dọn tmpdir
        import shutil as _sh
        _sh.rmtree(tmpdir, ignore_errors=True)
