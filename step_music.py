"""
step_music.py — Nhạc nền (BGM) tự động cho video đã render.

Luồng:  SRT → (Gemini) mood + prompt nhạc → engine nhạc → mix vào video (ducking).

Engine:
  • "file"       — dùng file nhạc có sẵn (ổn định nhất, không tốn tiền, không rủi ro bản quyền API)
  • "elevenlabs" — ElevenLabs Music API (POST /v1/music)

Không phụ thuộc UI. Chỉ dùng thư viện chuẩn + requests (đã có trong app).
Chạy độc lập:  python step_music.py video.mp4 [--srt x.srt] [--engine file --file bgm.mp3]
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from typing import Callable, Optional

try:
    import requests
except ImportError:  # app vẫn chạy được nếu thiếu requests (chỉ engine file dùng được)
    requests = None

_NOWIN = {"creationflags": 0x08000000} if os.name == "nt" else {}  # CREATE_NO_WINDOW

MOODS = ["vui tươi", "hồi hộp", "buồn", "hài hước", "cảm động", "kịch tính", "thư giãn", "năng động"]


@dataclass
class MusicOptions:
    video_path: str
    output_path: str = ""            # rỗng = ghi đè video_path (an toàn: chỉ thay khi mix thành công)
    srt_path: str = ""
    engine: str = "file"             # "file" | "elevenlabs"
    bgm_file: str = ""               # engine "file"
    elevenlabs_key: str = ""
    gemini_key: str = ""             # để trống = bỏ qua phân tích mood
    gemini_model: str = "gemini-2.0-flash"
    manual_prompt: str = ""          # có giá trị → bỏ qua Gemini
    volume: float = 0.25             # mức nhạc nền khi KHÔNG có giọng (0..1)
    duck: bool = True                # tự hạ nhạc khi có giọng nói
    fade_out: float = 2.0            # giây
    ffmpeg: str = "ffmpeg"
    ffprobe: str = "ffprobe"


# ── SRT / Gemini ────────────────────────────────────────────────────────────
def read_srt_text(path: str, max_chars: int = 6000) -> str:
    """Lấy phần lời thoại thuần từ SRT (bỏ số thứ tự + timestamp)."""
    if not path or not os.path.isfile(path):
        return ""
    with open(path, "r", encoding="utf-8-sig", errors="ignore") as f:
        raw = f.read()
    lines = []
    for ln in raw.splitlines():
        ln = ln.strip()
        if not ln or ln.isdigit() or "-->" in ln:
            continue
        lines.append(ln)
    return " ".join(lines)[:max_chars]


def analyze_mood(text: str, gemini_key: str, model: str = "gemini-2.0-flash",
                 log: Callable[[str], None] = print) -> tuple[str, str]:
    """Trả về (mood, music_prompt). Lỗi → fallback an toàn, không raise."""
    fallback = ("năng động", "upbeat instrumental background music for a short social video, no vocals, light beat")
    if not text or not gemini_key or requests is None:
        return fallback
    prompt = (
        "Bạn là music supervisor cho video ngắn TikTok. Đọc lời thoại bên dưới, xác định cảm xúc chủ đạo "
        f"(chọn 1 trong: {', '.join(MOODS)}) và viết 1 prompt TIẾNG ANH (≤ 40 từ) mô tả nhạc nền phù hợp: "
        "thể loại, nhạc cụ, tempo. BẮT BUỘC instrumental, không lời, không nhắc tên nghệ sĩ/bài hát. "
        'Trả về JSON: {"mood": "...", "music_prompt": "..."}\n\nLỜI THOẠI:\n' + text
    )
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    try:
        r = requests.post(
            url, params={"key": gemini_key}, timeout=60,
            json={"contents": [{"parts": [{"text": prompt}]}],
                  "generationConfig": {"responseMimeType": "application/json", "temperature": 0.4}},
        )
        r.raise_for_status()
        raw = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        data = json.loads(re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.M).strip())
        mood = str(data.get("mood", fallback[0])).strip() or fallback[0]
        mp = str(data.get("music_prompt", "")).strip() or fallback[1]
        if "instrumental" not in mp.lower():
            mp += ", instrumental, no vocals"
        return mood, mp
    except Exception as e:  # noqa: BLE001
        log(f"⚠ Gemini phân tích mood lỗi: {e} — dùng prompt mặc định.")
        return fallback


# ── Engines ─────────────────────────────────────────────────────────────────
def generate_elevenlabs(prompt: str, key: str, seconds: float, out_path: str,
                        log: Callable[[str], None] = print) -> str:
    """ElevenLabs Music API. Giới hạn độ dài do API quy định (thường 10s–5 phút) → kẹp lại."""
    if requests is None:
        raise RuntimeError("Thiếu thư viện requests")
    if not key:
        raise RuntimeError("Chưa nhập ElevenLabs API key")
    ms = int(max(10.0, min(seconds, 300.0)) * 1000)
    log(f"🎼 ElevenLabs Music: tạo ~{ms // 1000}s nhạc…")
    r = requests.post(
        "https://api.elevenlabs.io/v1/music",
        headers={"xi-api-key": key, "Content-Type": "application/json"},
        json={"prompt": prompt, "music_length_ms": ms},
        timeout=300,
    )
    if r.status_code != 200:
        raise RuntimeError(f"ElevenLabs Music HTTP {r.status_code}: {r.text[:300]}")
    with open(out_path, "wb") as f:
        f.write(r.content)
    return out_path


# ── ffmpeg ──────────────────────────────────────────────────────────────────
def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore", **_NOWIN)


def probe_duration(path: str, ffprobe: str = "ffprobe") -> float:
    p = _run([ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path])
    try:
        return float(p.stdout.strip())
    except ValueError:
        raise RuntimeError(f"Không đọc được độ dài: {path}")


def has_audio(path: str, ffprobe: str = "ffprobe") -> bool:
    p = _run([ffprobe, "-v", "error", "-select_streams", "a", "-show_entries",
              "stream=index", "-of", "csv=p=0", path])
    return bool(p.stdout.strip())


def mix_bgm(video: str, bgm: str, out: str, volume: float = 0.25, duck: bool = True,
            fade_out: float = 2.0, ffmpeg: str = "ffmpeg", ffprobe: str = "ffprobe",
            log: Callable[[str], None] = print) -> None:
    """Trộn BGM vào video: lặp/cắt cho vừa, fade-out cuối, ducking theo giọng. Video giữ nguyên (-c:v copy)."""
    dur = probe_duration(video, ffprobe)
    fo = max(0.0, min(fade_out, dur / 2))
    bg = f"[1:a]volume={volume:.3f},afade=t=out:st={max(dur - fo, 0):.2f}:d={fo:.2f}[bg]"

    if has_audio(video, ffprobe):
        if duck:
            body = (f"[0:a]asplit=2[vo][sc];{bg};"
                    "[bg][sc]sidechaincompress=threshold=0.04:ratio=10:attack=20:release=450[duck];"
                    "[vo][duck]amix=inputs=2:duration=first:dropout_transition=0{norm}[a]")
        else:
            body = f"{bg};[0:a][bg]amix=inputs=2:duration=first:dropout_transition=0{{norm}}[a]"
    else:
        body = f"{bg};[bg]anull[a]"

    def attempt(norm: str) -> subprocess.CompletedProcess:
        fc = body.replace("{norm}", norm).replace("{{norm}}", norm)
        cmd = [ffmpeg, "-y", "-i", video, "-stream_loop", "-1", "-i", bgm,
               "-filter_complex", fc, "-map", "0:v:0", "-map", "[a]",
               "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", f"{dur:.3f}", out]
        return _run(cmd)

    # amix:normalize=0 cần ffmpeg ≥ 5.0 (giữ đúng mức âm lượng). Bản cũ → fallback + bù gain.
    p = attempt(":normalize=0")
    if p.returncode != 0 and "normalize" in (p.stderr or ""):
        log("ℹ️ ffmpeg cũ không có amix normalize=0 — dùng chế độ tương thích.")
        body = body.replace("[a]", ",volume=2[a]") if "amix" in body else body
        p = attempt("")
    if p.returncode != 0:
        raise RuntimeError("ffmpeg mix BGM lỗi:\n" + (p.stderr or "")[-600:])


# ── Orchestrator ────────────────────────────────────────────────────────────
def run_music(opts: MusicOptions, log_fn: Callable[[str], None] = print,
              cancel_fn: Optional[Callable[[], bool]] = None) -> str:
    cancelled = cancel_fn or (lambda: False)
    if not os.path.isfile(opts.video_path):
        raise FileNotFoundError(opts.video_path)
    dur = probe_duration(opts.video_path, opts.ffprobe)
    tmpdir = tempfile.mkdtemp(prefix="vmp_bgm_")
    try:
        if opts.engine == "file":
            if not opts.bgm_file or not os.path.isfile(opts.bgm_file):
                raise RuntimeError("Chưa chọn file nhạc nền hợp lệ")
            bgm = opts.bgm_file
            log_fn(f"🎵 BGM: dùng file {os.path.basename(bgm)}")
        else:
            if opts.manual_prompt.strip():
                mood, mprompt = "(thủ công)", opts.manual_prompt.strip()
            else:
                mood, mprompt = analyze_mood(read_srt_text(opts.srt_path), opts.gemini_key,
                                             opts.gemini_model, log_fn)
            log_fn(f"🎭 Mood: {mood}\n🎼 Prompt nhạc: {mprompt}")
            if cancelled():
                raise RuntimeError("Đã huỷ")
            bgm = os.path.join(tmpdir, "bgm.mp3")
            generate_elevenlabs(mprompt, opts.elevenlabs_key, dur, bgm, log_fn)

        if cancelled():
            raise RuntimeError("Đã huỷ")
        final = opts.output_path or opts.video_path
        tmp_out = os.path.join(tmpdir, "mixed.mp4")
        log_fn("🎚️ Đang trộn nhạc nền (ducking)…" if opts.duck else "🎚️ Đang trộn nhạc nền…")
        mix_bgm(opts.video_path, bgm, tmp_out, opts.volume, opts.duck, opts.fade_out,
                opts.ffmpeg, opts.ffprobe, log_fn)
        shutil.move(tmp_out, final)  # chỉ thay file gốc khi mix thành công
        log_fn(f"✅ Đã thêm nhạc nền → {final}")
        return final
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Thêm nhạc nền AI/file vào video")
    ap.add_argument("video"); ap.add_argument("--out", default="")
    ap.add_argument("--srt", default=""); ap.add_argument("--engine", default="file", choices=["file", "elevenlabs"])
    ap.add_argument("--file", default=""); ap.add_argument("--volume", type=float, default=0.25)
    ap.add_argument("--no-duck", action="store_true")
    ap.add_argument("--el-key", default=os.environ.get("ELEVENLABS_API_KEY", ""))
    ap.add_argument("--gemini-key", default=os.environ.get("GEMINI_API_KEY", ""))
    a = ap.parse_args()
    run_music(MusicOptions(video_path=a.video, output_path=a.out, srt_path=a.srt, engine=a.engine,
                           bgm_file=a.file, volume=a.volume, duck=not a.no_duck,
                           elevenlabs_key=a.el_key, gemini_key=a.gemini_key))
