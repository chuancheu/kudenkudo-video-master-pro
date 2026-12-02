"""
demucs_engine.py — Tách giọng hát / nhạc nền dùng Demucs (Facebook Research)

Cài: pip install demucs

Demucs tách audio thành 4 stems: vocals, drums, bass, other.
Hàm tiện ích ở đây chỉ lấy 2 phần: vocals.wav và no_vocals.wav (accompaniment).

Dùng trong pipeline:
    no_vocals.wav → làm nhạc nền (giảm âm lượng) + voiceover → mix âm thanh cuối
"""
from __future__ import annotations
import os
import subprocess
import tempfile
import shutil
from typing import Callable


def _is_demucs_installed() -> bool:
    try:
        import demucs  # noqa: F401
        return True
    except ImportError:
        return False


def _demucs_model_cache_dir() -> str:
    """Trả về thư mục torch.hub checkpoints nơi Demucs lưu model."""
    return os.path.join(os.path.expanduser("~"), ".cache", "torch", "hub", "checkpoints")


_DEMUCS_MODEL_PREFIXES = {
    "htdemucs":    "htdemucs-",
    "htdemucs_ft": "htdemucs_ft-",
    "mdx_extra":   "mdx_extra-",
}


def is_demucs_model_cached(model: str) -> bool:
    """Kiểm tra file model Demucs có trong torch.hub cache chưa — KHÔNG tải."""
    cache_dir = _demucs_model_cache_dir()
    if not os.path.isdir(cache_dir):
        return False
    prefix = _DEMUCS_MODEL_PREFIXES.get(model, model + "-")
    return any(
        f.startswith(prefix) and f.endswith(".th")
        for f in os.listdir(cache_dir)
    )


def separate_vocals(
    input_audio: str,
    output_dir: str | None = None,
    model: str = "htdemucs",
    device: str = "cpu",
    log_fn: Callable = print,
) -> dict[str, str]:
    """
    Tách vocals và nhạc nền từ file audio.

    Args:
        input_audio: Đường dẫn file audio/video đầu vào (.mp3, .wav, .mp4...)
        output_dir:  Thư mục lưu kết quả. Nếu None dùng thư mục temp.
        model:       Model Demucs. Mặc định 'htdemucs' (nhanh, chính xác tốt).
                     Các lựa chọn: htdemucs, htdemucs_ft, mdx_extra
        device:      'cpu' hoặc 'cuda' (nếu có GPU)
        log_fn:      Callback log tiến trình.

    Returns:
        Dict với keys:
            'vocals'    — đường dẫn file vocals.wav
            'no_vocals' — đường dẫn file nhạc nền (accompaniment) không có giọng
    """
    if not _is_demucs_installed():
        raise RuntimeError(
            "Demucs chưa được cài. Chạy: pip install demucs\n"
            "Demucs cần PyTorch — lần đầu có thể mất vài phút cài thêm."
        )

    if not os.path.isfile(input_audio):
        raise RuntimeError(f"Không tìm thấy file audio: {input_audio}")

    if output_dir is None:
        output_dir = tempfile.mkdtemp(prefix="demucs_")
        _tmp_dir = output_dir
    else:
        _tmp_dir = None
        os.makedirs(output_dir, exist_ok=True)

    track_name = os.path.splitext(os.path.basename(input_audio))[0]

    log_fn(f"[Demucs] 🎵 Đang tách vocals — model: {model}, device: {device}")
    log_fn(f"[Demucs] Input: {input_audio}")
    log_fn("[Demucs] ⏳ Lần đầu chạy có thể mất 1-2 phút (tải model ~300MB)...")

    # Demucs lưu output vào: output_dir/<model>/<track_name>/{vocals,drums,bass,other}.wav
    cmd = [
        "python", "-m", "demucs",
        "--two-stems", "vocals",   # Chỉ tách 2 stem: vocals + no_vocals
        "--out", output_dir,
        "--name", model,
        "--device", device,
        input_audio,
    ]

    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            universal_newlines=True,
            encoding="utf-8",
            errors="replace",
        )
        for line in proc.stdout:
            line = line.strip()
            if line:
                log_fn(f"[Demucs] {line}")
        proc.wait()
        if proc.returncode != 0:
            raise RuntimeError(f"Demucs thất bại (exit {proc.returncode})")
    except FileNotFoundError:
        # Thử import trực tiếp nếu CLI không có
        _separate_via_api(input_audio, output_dir, model, device, log_fn)

    # Tìm file output
    stem_dir = os.path.join(output_dir, model, track_name)
    vocals_path   = os.path.join(stem_dir, "vocals.wav")
    no_vocals_path = os.path.join(stem_dir, "no_vocals.wav")

    if not os.path.isfile(vocals_path):
        raise RuntimeError(f"Demucs không tạo được file vocals: {vocals_path}")

    log_fn(f"[Demucs] ✅ Tách xong!")
    log_fn(f"[Demucs]   Vocals:    {vocals_path}")
    log_fn(f"[Demucs]   No vocals: {no_vocals_path}")

    return {
        "vocals":    vocals_path,
        "no_vocals": no_vocals_path,
    }


def _separate_via_api(input_audio, output_dir, model, device, log_fn):
    """Fallback: gọi Demucs Python API trực tiếp nếu CLI không hoạt động."""
    try:
        from demucs.apply import apply_model, BagOfModels  # type: ignore
        from demucs.audio import save_audio                # type: ignore
        from demucs.pretrained import get_model            # type: ignore
        import torch                                       # type: ignore
        import soundfile as sf                             # type: ignore
        import numpy as np

        log_fn("[Demucs] Dùng Python API trực tiếp...")
        m = get_model(model)
        m.to(device)

        audio, sr = sf.read(input_audio, always_2d=True)
        audio = torch.from_numpy(audio.T).float()
        if audio.shape[0] == 1:
            audio = audio.repeat(2, 1)
        audio = audio.unsqueeze(0)

        with torch.no_grad():
            sources = apply_model(m, audio, device=device, progress=True)

        track_name = os.path.splitext(os.path.basename(input_audio))[0]
        stem_dir = os.path.join(output_dir, model, track_name)
        os.makedirs(stem_dir, exist_ok=True)

        stem_names = m.sources
        vocals_idx    = stem_names.index("vocals")
        no_vocals_mix = sum(sources[0][i] for i in range(len(stem_names)) if i != vocals_idx)

        for stem, out in [(sources[0][vocals_idx], "vocals.wav"),
                          (no_vocals_mix, "no_vocals.wav")]:
            arr = stem.numpy().T
            sf.write(os.path.join(stem_dir, out), arr, sr)

        log_fn("[Demucs] API tách xong.")

    except Exception as e:
        raise RuntimeError(f"Demucs API cũng thất bại: {e}")


def extract_audio_from_video(
    video_path: str,
    output_wav: str | None = None,
    ffmpeg: str = "ffmpeg",
    log_fn: Callable = print,
) -> str:
    """
    Trích xuất audio từ video thành file WAV 44.1kHz stereo
    để Demucs xử lý tốt nhất.
    """
    if output_wav is None:
        output_wav = tempfile.mktemp(suffix="_extracted.wav")

    log_fn(f"[Demucs] Trích audio từ: {os.path.basename(video_path)}")
    cmd = [
        ffmpeg, "-y", "-i", video_path,
        "-vn",                        # Không lấy video
        "-acodec", "pcm_s16le",       # WAV 16-bit
        "-ar", "44100",               # 44.1kHz (Demucs yêu cầu)
        "-ac", "2",                   # Stereo
        output_wav,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Không thể trích audio: {result.stderr[-500:]}")

    log_fn(f"[Demucs] ✅ Audio đã trích: {output_wav}")
    return output_wav


def is_demucs_available() -> bool:
    return _is_demucs_installed()


__all__ = [
    "separate_vocals", "extract_audio_from_video",
    "is_demucs_available", "is_demucs_model_cached",
]
