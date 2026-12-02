"""
gen_ref_text.py — Tự tạo ref_text (file .txt) cho các giọng mẫu của OmniVoice
================================================================================
omnivoice_server.py -> preload_voices() đọc:
    voices/<tên>.wav   -> audio mẫu để clone giọng
    voices/<tên>.txt   -> transcript đúng nội dung audio mẫu (ref_text)

TỰ ĐỘNG NHẬN DẠNG GIỌNG ĐÃ CLONE — chỉ xử lý giọng CHƯA có ref_text.
Trạng thái lưu trong voices/.ref_manifest.json. Mỗi file .wav rơi vào 1 trong:

Chạy (bằng đúng python của kuden_env):
    kuden_env\\Scripts\\python.exe gen_ref_text.py            # chỉ giọng mới
    kuden_env\\Scripts\\python.exe gen_ref_text.py --status   # chỉ xem trạng thái
    kuden_env\\Scripts\\python.exe gen_ref_text.py --only giong_nam --force
    kuden_env\\Scripts\\python.exe gen_ref_text.py --force    # làm lại TẤT CẢ

Whisper có thể nghe sai tên riêng/dấu — nên mở .txt kiểm tra, sửa tay nếu cần
(sửa tay xong script sẽ không ghi đè nữa trừ khi dùng --force; khi --force,
.txt cũ được sao lưu sang <tên>.txt.bak).
================================================================================
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from typing import Optional

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_VOICES_DIR = os.path.join(BASE_DIR, "voices")
DEFAULT_SERVER_URL = "http://localhost:8090"
MANIFEST_NAME = ".ref_manifest.json"

REF_MIN_SEC = 3.0
REF_MAX_SEC = 15.0

# Trạng thái từng giọng
S_DONE = "done"            # đã clone, bỏ qua
S_ADOPT = "adopt"          # có .txt từ trước, chưa có trong manifest -> ghi nhận
S_NEW = "new"              # chưa có .txt / .txt rỗng -> cần chạy
S_WAV_CHANGED = "wav_changed"   # wav đổi, .txt do script tạo -> tạo lại
S_WAV_CHANGED_EDITED = "wav_changed_edited"  # wav đổi nhưng .txt đã sửa tay -> chỉ cảnh báo
S_BAD_TXT = "bad_txt"      # .txt có nhưng không đọc được (sai encoding) -> bảo vệ
S_ERROR = "error"          # không đọc được file .wav (đang bị khoá / hỏng quyền)

# Cụm Whisper hay "bịa" khi gặp đoạn im lặng / nhạc nền (đặc trưng tiếng Việt)
_HALLUCINATION_HINTS = (
    "ghiền mì gõ", "đăng ký kênh", "subscribe", "hãy like", "like và share",
    "cảm ơn các bạn đã xem", "amara.org", "để không bỏ lỡ",
)


def _setup_console() -> None:
    """Windows (cp1252/cp932...) sẽ CRASH khi print tiếng Việt/emoji, nhất là khi
    stdout bị pipe (app gọi script qua subprocess). Ép UTF-8 + thay ký tự lỗi."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:
            pass


# ─────────────────────────────────────────────────────────────────────────────
# Hash + manifest
# ─────────────────────────────────────────────────────────────────────────────
def _sha1_file(path: str) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _sha1_text(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def _read_txt(path: str) -> Optional[str]:
    """Đọc .txt đã strip.
        ''   -> không tồn tại / rỗng
        None -> file CÓ nội dung nhưng không giải mã được (VD lưu ANSI bằng Notepad)
    Trước đây mọi lỗi đều trả '' => .txt viết tay sai encoding bị coi là "rỗng"
    rồi bị GHI ĐÈ mất. Giờ tách riêng để bảo vệ."""
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except FileNotFoundError:
        return ""
    except OSError:
        return None

    if not raw.strip():
        return ""
    encodings = ("utf-16",) if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else ("utf-8-sig",)
    for enc in encodings:   # utf-8-sig: tự bỏ BOM của Notepad
        try:
            return raw.decode(enc).strip()
        except UnicodeDecodeError:
            continue
    return None


def _write_txt(path: str, text: str) -> None:
    """Ghi nguyên tử (không để lại file nửa chừng) + sao lưu bản cũ nếu có."""
    if os.path.exists(path) and os.path.getsize(path) > 0:
        try:
            shutil.copy2(path, path + ".bak")
        except OSError:
            pass
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text + "\n")
    os.replace(tmp, path)


def load_manifest(voices_dir: str) -> dict:
    p = os.path.join(voices_dir, MANIFEST_NAME)
    try:
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_manifest(voices_dir: str, manifest: dict) -> None:
    p = os.path.join(voices_dir, MANIFEST_NAME)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2, sort_keys=True)
    os.replace(tmp, p)


# ─────────────────────────────────────────────────────────────────────────────
# Phân loại trạng thái
# ─────────────────────────────────────────────────────────────────────────────
def classify(wav_path: str, manifest: dict) -> tuple[str, str]:
    """Trả về (trạng thái, wav_sha1)."""
    name = os.path.splitext(os.path.basename(wav_path))[0]
    txt_path = os.path.splitext(wav_path)[0] + ".txt"
    wav_hash = _sha1_file(wav_path)

    txt = _read_txt(txt_path)
    if txt is None:
        return S_BAD_TXT, wav_hash
    if not txt:
        return S_NEW, wav_hash

    entry = manifest.get(name)
    if not isinstance(entry, dict) or not entry:
        return S_ADOPT, wav_hash   # .txt có sẵn từ trước

    if entry.get("wav_sha1") == wav_hash:
        return S_DONE, wav_hash

    txt_edited = _sha1_text(txt) != entry.get("txt_sha1")
    return (S_WAV_CHANGED_EDITED if txt_edited else S_WAV_CHANGED), wav_hash


def _norm_only(only: list[str]) -> set[str]:
    """--only chấp nhận cả 'giong_nam' lẫn 'giong_nam.wav'."""
    out = set()
    for o in only:
        o = o.strip()
        if o.lower().endswith(".wav"):
            o = o[:-4]
        if o:
            out.add(o.lower())
    return out


def list_wavs(voices_dir: str, only: list[str]) -> list[str]:
    files = sorted(f for f in os.listdir(voices_dir) if f.lower().endswith(".wav"))
    wanted = _norm_only(only)
    if wanted:
        found = {os.path.splitext(f)[0].lower() for f in files}
        for miss in sorted(wanted - found):
            print(f"⚠ --only: không thấy giọng '{miss}' trong {voices_dir}")
        files = [f for f in files if os.path.splitext(f)[0].lower() in wanted]
    return [os.path.join(voices_dir, f) for f in files]


def audio_duration(path: str) -> float:
    try:
        import soundfile as sf
        info = sf.info(path)
        return info.frames / float(info.samplerate)
    except Exception:
        pass
    try:   # dự phòng bằng stdlib nếu soundfile thiếu/lỗi
        import wave
        with wave.open(path, "rb") as w:
            return w.getnframes() / float(w.getframerate())
    except Exception:
        return 0.0


# ─────────────────────────────────────────────────────────────────────────────
# Whisper
# ─────────────────────────────────────────────────────────────────────────────
def _find_models_dir() -> Optional[str]:
    try:
        from step1_stt import _MODELS_DIR  # dùng chung cache với Bước 1 · STT
        if isinstance(_MODELS_DIR, str) and _MODELS_DIR:
            return _MODELS_DIR
    except Exception:
        pass
    return None


def _cuda_available() -> bool:
    try:   # faster-whisper chạy trên ctranslate2 -> kiểm tra cái này mới đúng
        import ctranslate2
        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        pass
    try:
        import torch
        return bool(torch.cuda.is_available())
    except Exception:
        return False


def _looks_like_cuda_error(e: Exception) -> bool:
    msg = str(e).lower()
    return any(k in msg for k in ("cublas", "cudnn", "cuda", "cufft", "out of memory"))


class Transcriber:
    """Bọc faster-whisper, tự lùi về CPU nếu CUDA lỗi (thiếu cublas/cudnn dll rất
    hay gặp trên Windows — lỗi chỉ nổ ở lúc transcribe, không phải lúc nạp model)."""

    def __init__(self, model_name: str, device: str, compute_type: str):
        self.model_name = model_name
        if device == "auto":
            device = "cuda" if _cuda_available() else "cpu"
        if compute_type == "auto":
            compute_type = "float16" if device == "cuda" else "int8"
        self.device = device
        self.compute_type = compute_type
        self.model = None
        self._cls = None
        self._root = _find_models_dir()

    def _build(self) -> None:
        print(f"[Whisper] model={self.model_name} device={self.device} compute={self.compute_type}")
        self.model = self._cls(self.model_name, device=self.device,
                               compute_type=self.compute_type,
                               download_root=self._root)

    def _fallback_cpu(self, reason: Exception) -> None:
        print(f"[Whisper] ⚠ CUDA lỗi ({reason}) -> chuyển sang CPU (int8)")
        self.device, self.compute_type = "cpu", "int8"
        self._build()

    def load(self) -> None:
        try:
            from faster_whisper import WhisperModel
        except ImportError as e:
            raise RuntimeError("Chưa cài faster-whisper trong môi trường này "
                               "(pip install faster-whisper)") from e
        self._cls = WhisperModel
        try:
            self._build()
        except Exception as e:
            if self.device == "cuda":
                self._fallback_cpu(e)
            else:
                raise

    def _run(self, wav_path: str, language: Optional[str], vad: bool) -> str:
        segments, _ = self.model.transcribe(
            wav_path, language=language, beam_size=5,
            vad_filter=vad, condition_on_previous_text=False,
        )
        text = " ".join(s.text.strip() for s in segments)
        return " ".join(text.split())

    def _run_with_retry(self, wav_path: str, language: Optional[str], vad: bool) -> str:
        try:
            return self._run(wav_path, language, vad)
        except Exception as e:
            if self.device == "cuda" and _looks_like_cuda_error(e):
                self._fallback_cpu(e)
                return self._run(wav_path, language, vad)
            raise

    def transcribe(self, wav_path: str, language: Optional[str]) -> str:
        text = self._run_with_retry(wav_path, language, vad=True)
        if not text:
            # VAD có thể cắt sạch clip ngắn/nhiều nhạc nền -> thử lại không VAD
            text = self._run_with_retry(wav_path, language, vad=False)
        return text


def sanity_warnings(text: str, dur: float) -> list[str]:
    """ref_text sai/lệch so với audio sẽ làm clone giọng hỏng -> cảnh báo sớm."""
    warns: list[str] = []
    low = text.lower()
    for p in _HALLUCINATION_HINTS:
        if p in low:
            warns.append(f"có cụm nghi Whisper bịa ('{p}') — nghe lại audio rồi sửa tay")
            break
    tokens = low.split()
    if len(tokens) >= 8 and len(set(tokens)) / len(tokens) < 0.35:
        warns.append("văn bản lặp từ bất thường — có thể Whisper bị lặp, cần kiểm tra")
    if dur > 0 and tokens:
        wps = len(tokens) / dur
        if wps < 0.8:
            warns.append(f"quá ít chữ so với độ dài audio ({len(tokens)} từ / {dur:.1f}s) "
                         f"— audio có đoạn im lặng/nhạc hoặc Whisper bỏ sót")
        elif wps > 7.5:
            warns.append(f"quá nhiều chữ so với độ dài audio ({len(tokens)} từ / {dur:.1f}s) "
                         f"— nghi nhận dạng lặp/sai")
    return warns


# ─────────────────────────────────────────────────────────────────────────────
# Server reload
# ─────────────────────────────────────────────────────────────────────────────
def reload_server_voices(url: str, local_names: list[str]) -> None:
    """Báo server quét lại voices/ rồi ĐỐI CHIẾU: giọng nào có file local mà
    server vẫn chưa thấy thì in ra để biết ngay nguyên nhân."""
    try:
        import requests
    except ImportError:
        print("[Server] Thiếu thư viện requests -> bỏ qua bước báo server "
              "(pip install requests, hoặc tắt/bật lại server OmniVoice).")
        return

    try:
        # trust_env=False: localhost KHÔNG đi qua proxy/VPN hệ thống (hay gây timeout)
        with requests.Session() as s:
            s.trust_env = False
            r = s.post(url.rstrip("/") + "/voices/reload", timeout=10)
        r.raise_for_status()
        d = r.json()
        if not isinstance(d, dict):
            raise ValueError("phản hồi không phải JSON object")
    except Exception as e:
        print(f"[Server] Không gọi được /voices/reload ({e}).\n"
              f"         Server chưa chạy, hoặc là bản server cũ chưa có route này "
              f"-> tắt/bật lại server OmniVoice để nạp giọng mới.")
        return

    server_names = set()
    for v in d.get("voices", []) or []:
        server_names.add(str(v.get("name")) if isinstance(v, dict) else str(v))

    print(f"[Server] Đã nạp lại: {d.get('count_after')} giọng "
          f"(trước: {d.get('count_before')})")
    missing = [n for n in local_names if n not in server_names]
    if missing:
        print(f"[Server] ⚠ Server CHƯA thấy: {', '.join(missing)} — kiểm tra "
              f"đúng thư mục voices/ mà server đang dùng và file có đuôi .wav.")
    else:
        print("[Server] ✔ Mọi giọng local đều đã có trên server.")


# ─────────────────────────────────────────────────────────────────────────────
# Đổi mp3/m4a... -> wav
# ─────────────────────────────────────────────────────────────────────────────
AUDIO_EXTS_TO_CONVERT = (".mp3", ".m4a", ".flac", ".ogg", ".aac", ".wma", ".mp4")


def convert_audio_to_wav(voices_dir: str, only: Optional[list[str]] = None) -> int:
    """omnivoice_server.py CHỈ nhận file .wav trong voices/ — file .mp3/.m4a...
    sẽ bị bỏ qua hoàn toàn (không báo lỗi). Tự đổi sang .wav mono 24kHz,
    giữ file gốc (đổi đuôi thành .orig để không bị quét lại)."""
    wanted = _norm_only(only or [])
    count = 0
    for f in sorted(os.listdir(voices_dir)):
        base, ext = os.path.splitext(f)
        if ext.lower() not in AUDIO_EXTS_TO_CONVERT:
            continue
        if wanted and base.lower() not in wanted:   # tôn trọng --only
            continue
        src = os.path.join(voices_dir, f)
        dst = os.path.join(voices_dir, base + ".wav")
        if os.path.exists(dst):
            print(f"  ⏭  {f}: đã có {base}.wav — bỏ qua chuyển đổi")
            continue
        tmp = dst + ".tmp"   # xuất ra file tạm: lỡ lỗi giữa chừng không để lại .wav hỏng
        try:
            from pydub import AudioSegment
            seg = AudioSegment.from_file(src).set_channels(1).set_frame_rate(24000)
            seg.export(tmp, format="wav")
            os.replace(tmp, dst)
            os.replace(src, src + ".orig")
            print(f"  🔁 {f} -> {base}.wav (mono 24kHz)")
            count += 1
        except ImportError:
            print(f"  ❌ {f}: thiếu thư viện pydub (pip install pydub)")
        except Exception as e:
            print(f"  ❌ {f}: không chuyển được sang wav — {e} "
                  f"(cần ffmpeg trong PATH)")
        finally:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
    return count


# ─────────────────────────────────────────────────────────────────────────────
# main
# ─────────────────────────────────────────────────────────────────────────────
def main() -> int:
    _setup_console()

    ap = argparse.ArgumentParser(description="Tạo ref_text (.txt) cho giọng CHƯA clone của OmniVoice")
    ap.add_argument("--voices-dir", default=DEFAULT_VOICES_DIR)
    ap.add_argument("--model", default="small", help="tiny/base/small/medium/large-v3")
    ap.add_argument("--language", default="vi", help="vi/zh/en... hoặc 'auto'")
    ap.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    ap.add_argument("--compute-type", default="auto")
    ap.add_argument("--only", nargs="*", default=[], help="chỉ xét các giọng này (không cần .wav)")
    ap.add_argument("--force", action="store_true",
                    help="làm lại bất kể trạng thái (kể cả .txt đã sửa tay; bản cũ lưu .txt.bak)")
    ap.add_argument("--status", action="store_true",
                    help="chỉ in trạng thái từng giọng, không chạy Whisper")
    ap.add_argument("--server-url", default=DEFAULT_SERVER_URL)
    ap.add_argument("--no-reload", action="store_true")
    args = ap.parse_args()

    if not os.path.isdir(args.voices_dir):
        print(f"❌ Không thấy thư mục: {args.voices_dir}")
        return 1

    if not args.status:
        convert_audio_to_wav(args.voices_dir, args.only)

    wavs = list_wavs(args.voices_dir, args.only)
    local_names = [os.path.splitext(os.path.basename(w))[0] for w in wavs]
    if not wavs:
        print(f"⚠ Không có file .wav nào trong {args.voices_dir}")
        return 0

    manifest = load_manifest(args.voices_dir)

    # ── Bước 1: phân loại ────────────────────────────────────────────────
    plan: list[tuple[str, str, str]] = []   # (wav_path, state, wav_hash)
    print(f"Quét {len(wavs)} giọng trong {args.voices_dir}:")
    labels = {
        S_DONE: "✔ đã clone — bỏ qua",
        S_ADOPT: "✔ đã có .txt từ trước — ghi nhận, giữ nguyên",
        S_NEW: "● CHƯA clone — sẽ tạo ref_text",
        S_WAV_CHANGED: "↻ wav đã đổi — sẽ tạo lại ref_text",
        S_WAV_CHANGED_EDITED: "⚠ wav đã đổi nhưng .txt do anh sửa tay — giữ nguyên (dùng --force để tạo lại)",
        S_BAD_TXT: "⚠ .txt không đọc được (sai encoding?) — giữ nguyên; lưu lại dạng UTF-8 hoặc dùng --force",
        S_ERROR: "❌ không đọc được file .wav (đang bị khoá?) — bỏ qua",
    }
    for w in wavs:
        name = os.path.splitext(os.path.basename(w))[0]
        try:
            state, h = classify(w, manifest)
        except OSError:
            state, h = S_ERROR, ""
        plan.append((w, state, h))
        print(f"  {name:30s} {labels[state]}")

    if args.status:
        return 0

    # ── Bước 2: ghi nhận giọng có .txt sẵn (không cần Whisper) ───────────
    changed = False
    for w, state, h in plan:
        if state == S_ADOPT:
            name = os.path.splitext(os.path.basename(w))[0]
            txt = _read_txt(os.path.splitext(w)[0] + ".txt") or ""
            manifest[name] = {"wav_sha1": h, "txt_sha1": _sha1_text(txt)}
            changed = True
    if changed:
        save_manifest(args.voices_dir, manifest)

    # ── Bước 3: chọn giọng cần chạy ──────────────────────────────────────
    todo = [
        (w, h) for w, state, h in plan
        if state != S_ERROR and (args.force or state in (S_NEW, S_WAV_CHANGED))
    ]
    if not todo:
        print("\n✅ Không có giọng mới cần tạo ref_text. Dùng --force để làm lại.")
        # Vẫn báo server nạp lại: giọng mới có sẵn .txt (anh tự viết) cũng
        # chưa được server biết cho tới khi reload.
        if not args.no_reload:
            reload_server_voices(args.server_url, local_names)
        return 0

    language = None if args.language.lower() == "auto" else args.language
    tr = Transcriber(args.model, args.device, args.compute_type)
    try:
        tr.load()
    except Exception as e:
        print(f"❌ Không nạp được Whisper: {e}")
        return 1

    print(f"\nTạo ref_text cho {len(todo)} giọng:")
    ok = empty = err = 0
    for w, h in todo:
        name = os.path.splitext(os.path.basename(w))[0]
        txt_path = os.path.splitext(w)[0] + ".txt"

        dur = audio_duration(w)
        if dur and (dur < REF_MIN_SEC or dur > REF_MAX_SEC):
            print(f"  ⚠  {name}: audio {dur:.1f}s — khuyến nghị "
                  f"{REF_MIN_SEC:.0f}–{REF_MAX_SEC:.0f}s để clone tốt")
        try:
            text = tr.transcribe(w, language)
        except Exception as e:
            print(f"  ❌ {name}: lỗi nhận diện — {e}")
            err += 1
            continue

        if not text:
            print(f"  ⚠  {name}: không nhận diện được lời nào — không ghi .txt")
            empty += 1
            continue

        try:
            _write_txt(txt_path, text)
            manifest[name] = {"wav_sha1": h, "txt_sha1": _sha1_text(text)}
            save_manifest(args.voices_dir, manifest)   # lưu ngay, lỡ ngắt giữa chừng vẫn giữ
        except OSError as e:
            print(f"  ❌ {name}: không ghi được .txt/manifest — {e}")
            err += 1
            continue

        print(f"  ✅ {name} ({dur:.1f}s): {text[:70]}{'…' if len(text) > 70 else ''}")
        for msg in sanity_warnings(text, dur):
            print(f"     ⚠ {msg}")
        ok += 1

    print(f"\nXong — tạo mới: {ok} | rỗng: {empty} | lỗi: {err}")
    if ok:
        print("👉 Mở các file .txt vừa tạo kiểm tra/sửa tay nếu Whisper nghe sai.")
    if not args.no_reload:
        reload_server_voices(args.server_url, local_names)

    return 0 if (err == 0 and empty == 0) else 2


if __name__ == "__main__":
    sys.exit(main())
