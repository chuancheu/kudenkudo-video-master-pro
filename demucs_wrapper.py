"""
demucs_wrapper.py
Chạy Demucs tách vocal hoàn toàn qua subprocess — tránh lỗi WinError 127
do torchaudio DLL không tương thích khi import trong-process.

Dùng thay cho: from demucs.separate import main
"""
import os
import sys
import subprocess
import shutil
import tempfile


def separate_vocals(
    input_audio: str,
    output_dir: str = None,
    model: str = "htdemucs",
    device: str = "auto",
    jobs: int = 1,
    two_stems: str = "vocals",
    log_fn=print,
) -> dict:
    """
    Tách vocal khỏi nhạc nền bằng Demucs, chạy qua subprocess.

    Args:
        input_audio: Đường dẫn file audio/video đầu vào
        output_dir:  Thư mục đầu ra (mặc định: tmpdir)
        model:       Tên model demucs (htdemucs / htdemucs_ft / mdx_extra)
        device:      'auto', 'cpu' hoặc 'cuda'
        jobs:        Số luồng xử lý
        two_stems:   'vocals' để tách nhanh 2 stems (vocals + no_vocals), hoặc '' để tách 4 stems
        log_fn:      Hàm log

    Returns:
        dict với keys:
          'vocals'   → đường dẫn file vocal (wav)
          'no_vocals'→ đường dẫn file nhạc nền không có giọng (wav)
          'output_dir' → thư mục chứa kết quả
    """
    if not os.path.isfile(input_audio):
        raise FileNotFoundError(f"File không tồn tại: {input_audio}")

    if device == "auto":
        try:
            import torch
            device = "cuda" if torch.cuda.is_available() else "cpu"
        except Exception:
            device = "cpu"

    if output_dir is None:
        output_dir = tempfile.mkdtemp(prefix="demucs_out_")
    os.makedirs(output_dir, exist_ok=True)

    log_fn(f"[Demucs] Model: {model} | Device: {device}")
    log_fn(f"[Demucs] Input : {input_audio}")
    log_fn(f"[Demucs] Output: {output_dir}")

    # Chạy demucs.separate qua subprocess
    cmd = [
        sys.executable, "-m", "demucs.separate",
        "--name", model,
        "--device", device,
        "--jobs", str(jobs),
        "--out", output_dir,
    ]
    if two_stems:
        cmd += ["--two-stems", two_stems]
    cmd.append(input_audio)

    log_fn(f"[Demucs] Chạy: {' '.join(cmd)}")

    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=1800,   # 30 phút timeout
    )

    # Log output
    if proc.stdout:
        log_fn(proc.stdout[-1000:])
    if proc.stderr:
        # Demucs hay in progress ra stderr — không coi là lỗi
        log_fn(proc.stderr[-500:])

    if proc.returncode != 0:
        raise RuntimeError(
            f"Demucs thất bại (code {proc.returncode}).\n"
            f"{proc.stderr[-600:]}\n\n"
            f"Gợi ý: Cài lại torch+torchaudio khớp nhau:\n"
            f"  pip install torch==2.1.2 torchaudio==2.1.2 "
            f"--index-url https://download.pytorch.org/whl/cpu"
        )

    # Tìm file kết quả
    # Demucs tạo: output_dir/<model>/<stem_name>/vocals.wav + no_vocals.wav / other.wav
    stem_name = os.path.splitext(os.path.basename(input_audio))[0]
    result_dir = os.path.join(output_dir, model, stem_name)

    if not os.path.isdir(result_dir):
        # Thử tìm bất kỳ subdir nào
        for root, dirs, files in os.walk(output_dir):
            wav_files = [f for f in files if f.endswith(".wav")]
            if wav_files:
                result_dir = root
                break

    vocals_path    = os.path.join(result_dir, "vocals.wav")
    no_vocals_path = os.path.join(result_dir, "no_vocals.wav")

    # Một số model xuất "other.wav" + "bass.wav" thay vì "no_vocals.wav"
    if not os.path.isfile(no_vocals_path):
        # Ghép các stem còn lại thành no_vocals
        other_stems = [
            f for f in os.listdir(result_dir)
            if f.endswith(".wav") and f != "vocals.wav"
        ]
        if other_stems:
            no_vocals_path = _merge_stems(result_dir, other_stems, log_fn)

    if not os.path.isfile(vocals_path):
        raise RuntimeError(
            f"Demucs chạy xong nhưng không tìm thấy vocals.wav.\n"
            f"Thư mục kết quả: {result_dir}\n"
            f"Files: {os.listdir(result_dir) if os.path.isdir(result_dir) else 'N/A'}"
        )

    log_fn(f"[Demucs] ✅ Vocal : {vocals_path}")
    log_fn(f"[Demucs] ✅ Nhạc  : {no_vocals_path}")

    return {
        "vocals":    vocals_path,
        "no_vocals": no_vocals_path,
        "output_dir": result_dir,
    }


def _merge_stems(stem_dir: str, stem_files: list, log_fn=print) -> str:
    """Ghép nhiều stem WAV thành 1 file no_vocals.wav bằng ffmpeg."""
    import shutil as _sh

    if len(stem_files) == 1:
        # Chỉ 1 stem → đổi tên
        src = os.path.join(stem_dir, stem_files[0])
        dst = os.path.join(stem_dir, "no_vocals.wav")
        _sh.copy2(src, dst)
        return dst

    # Nhiều stem → mix bằng ffmpeg
    out = os.path.join(stem_dir, "no_vocals.wav")
    inputs = []
    for f in stem_files:
        inputs += ["-i", os.path.join(stem_dir, f)]

    filter_complex = f"amix=inputs={len(stem_files)}:duration=longest:normalize=0"
    cmd = ["ffmpeg", "-y"] + inputs + ["-filter_complex", filter_complex, out]

    log_fn(f"[Demucs] Ghép {len(stem_files)} stems → no_vocals.wav")
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not os.path.isfile(out):
        # Fallback: dùng stem đầu tiên
        _sh.copy2(os.path.join(stem_dir, stem_files[0]), out)
    return out


def check_demucs_available() -> tuple[bool, str]:
    """
    Kiểm tra demucs có cài và chạy được không (qua subprocess).
    Returns: (ok: bool, message: str)
    """
    check = subprocess.run(
        [sys.executable, "-c", "import demucs; print(demucs.__version__)"],
        capture_output=True, text=True, timeout=15,
    )
    if check.returncode == 0:
        ver = check.stdout.strip()
        return True, f"demucs {ver} sẵn sàng"
    return False, f"demucs chưa cài: {check.stderr.strip()[:200]}"


def install_demucs(log_fn=print) -> bool:
    """Cài demucs qua subprocess pip."""
    log_fn("[Demucs] Đang cài demucs...")
    r = subprocess.run(
        [sys.executable, "-m", "pip", "install", "demucs"],
        capture_output=True, text=True, timeout=300,
    )
    log_fn(r.stdout[-500:] if r.stdout else "")
    if r.returncode != 0:
        log_fn(f"[Demucs] ❌ Cài thất bại: {r.stderr[-300:]}")
        return False
    log_fn("[Demucs] ✅ Đã cài xong demucs.")
    return True
