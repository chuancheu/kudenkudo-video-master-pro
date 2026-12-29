"""
sfx_library.py — Kho hiệu ứng âm thanh (SFX) tích hợp cho Timeline
================================================================
Tự động tạo 6 hiệu ứng âm thanh mẫu (WAV 44.1kHz mono) trong thư mục `sfx/`
nếu chưa có, hỗ trợ liệt kê mọi file âm thanh trong `sfx/` và nghe thử nhanh.
"""
from __future__ import annotations
import math
import os
import random
import struct
import subprocess
import wave

SFX_DIR = os.path.join(os.path.dirname(__file__), "sfx")
SFX_EXTS = (".wav", ".mp3", ".ogg", ".m4a", ".aac", ".flac")


def _write_wav(path: str, samples: list[float], sample_rate: int = 44100) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        pcm = bytearray()
        for s in samples:
            v = max(-1.0, min(1.0, s))
            pcm += struct.pack("<h", int(v * 32767))
        wf.writeframes(bytes(pcm))


def ensure_starter_sfx() -> str:
    """Tạo thư mục sfx/ và 6 hiệu ứng âm thanh cơ bản nếu chưa tồn tại."""
    os.makedirs(SFX_DIR, exist_ok=True)
    sr = 44100

    # 1. whoosh.wav — tiếng lướt chuyển cảnh (~0.45s)
    p = os.path.join(SFX_DIR, "whoosh.wav")
    if not os.path.exists(p):
        n = int(sr * 0.45)
        rng = random.Random(42)
        lp = 0.0
        out = []
        for i in range(n):
            t = i / n
            env = math.sin(math.pi * t) ** 1.4
            alpha = 0.08 + 0.35 * math.sin(math.pi * t)
            lp = lp + alpha * (rng.uniform(-1.0, 1.0) - lp)
            out.append(lp * env * 0.85)
        _write_wav(p, out, sr)

    # 2. pop.wav — tiếng nảy chữ / sticker (~0.14s)
    p = os.path.join(SFX_DIR, "pop.wav")
    if not os.path.exists(p):
        n = int(sr * 0.14)
        phase = 0.0
        out = []
        for i in range(n):
            t = i / sr
            freq = 280.0 + 620.0 * math.exp(-t * 28.0)
            phase += 2.0 * math.pi * freq / sr
            env = math.exp(-t * 30.0) * min(1.0, t / 0.005)
            out.append(math.sin(phase) * env * 0.8)
        _write_wav(p, out, sr)

    # 3. ding.wav — chuông nhấn mạnh (~0.65s)
    p = os.path.join(SFX_DIR, "ding.wav")
    if not os.path.exists(p):
        n = int(sr * 0.65)
        out = []
        for i in range(n):
            t = i / sr
            env = math.exp(-t * 6.0) * min(1.0, t / 0.004)
            s = (
                0.65 * math.sin(2 * math.pi * 1046.5 * t)
                + 0.25 * math.sin(2 * math.pi * 2093.0 * t) * math.exp(-t * 8.0)
                + 0.10 * math.sin(2 * math.pi * 3136.0 * t) * math.exp(-t * 12.0)
            )
            out.append(s * env * 0.75)
        _write_wav(p, out, sr)

    # 4. boom.wav — tiếng trầm kịch tính (~0.8s)
    p = os.path.join(SFX_DIR, "boom.wav")
    if not os.path.exists(p):
        n = int(sr * 0.8)
        phase = 0.0
        out = []
        for i in range(n):
            t = i / sr
            freq = 42.0 + 110.0 * math.exp(-t * 14.0)
            phase += 2.0 * math.pi * freq / sr
            env = math.exp(-t * 4.5) * min(1.0, t / 0.008)
            out.append(math.tanh(math.sin(phase) * 1.6) * env * 0.9)
        _write_wav(p, out, sr)

    # 5. chime.wav — tiếng lấp lánh (~0.7s)
    p = os.path.join(SFX_DIR, "chime.wav")
    if not os.path.exists(p):
        n = int(sr * 0.7)
        notes = [(0.0, 1318.5), (0.07, 1568.0), (0.14, 2093.0)]
        out = [0.0] * n
        for st, freq in notes:
            st_i = int(st * sr)
            for i in range(st_i, n):
                dt = (i - st_i) / sr
                env = math.exp(-dt * 7.0) * min(1.0, dt / 0.005)
                out[i] += 0.38 * math.sin(2 * math.pi * freq * dt) * env
        _write_wav(p, out, sr)

    # 6. click.wav — tiếng click UI (~0.06s)
    p = os.path.join(SFX_DIR, "click.wav")
    if not os.path.exists(p):
        n = int(sr * 0.06)
        out = []
        for i in range(n):
            t = i / sr
            env = math.exp(-t * 85.0)
            s = math.sin(2 * math.pi * 1600.0 * t) + 0.5 * math.sin(2 * math.pi * 3200.0 * t)
            out.append(s * env * 0.55)
        _write_wav(p, out, sr)

    return SFX_DIR


def list_sfx_files() -> list[tuple[str, str]]:
    """Trả về danh sách (tên hiển thị, đường dẫn) các file SFX trong thư mục sfx/."""
    ensure_starter_sfx()
    out: list[tuple[str, str]] = []
    try:
        for name in sorted(os.listdir(SFX_DIR)):
            if name.lower().endswith(SFX_EXTS):
                out.append((name, os.path.join(SFX_DIR, name)))
    except Exception:
        pass
    return out


def preview_sfx(path: str) -> None:
    """Nghe thử nhanh 1 file SFX (không chặn UI)."""
    if not path or not os.path.isfile(path):
        return
    if os.name == "nt" and path.lower().endswith(".wav"):
        try:
            import winsound
            winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
            return
        except Exception:
            pass
    try:
        kw: dict = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if os.name == "nt":
            kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        subprocess.Popen(["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", path], **kw)
    except Exception:
        pass
