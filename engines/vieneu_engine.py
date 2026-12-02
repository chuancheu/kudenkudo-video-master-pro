"""
engines/vieneu_engine.py
-------------------------
TTS engine adapter cho VieNeu-TTS (https://github.com/pnnbao97/VieNeu-TTS),
dùng trong Kudenkudo Video Master Pro.

Đọc file SRT, sinh audio từng câu bằng VieNeu-TTS, ghép lại theo timestamp
của phụ đề, xuất ra file audio cuối cùng (wav hoặc mp3).

Cài đặt:
    pip install vieneu soundfile numpy
    pip install librosa     # tùy chọn, để time-stretch giữ cao độ tự nhiên
                             # (nếu không cài, tự fallback sang resample tuyến tính)
"""

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

_TTS_INSTANCE = None
TIME_RE = re.compile(r"(\d{2}):(\d{2}):(\d{2})[,\.](\d{3})")


def _get_tts():
    """Khởi tạo VieNeu-TTS 1 lần duy nhất (singleton) để không load lại model mỗi lần gọi."""
    global _TTS_INSTANCE
    if _TTS_INSTANCE is None:
        from vieneu import Vieneu
        _TTS_INSTANCE = Vieneu()
    return _TTS_INSTANCE


def _time_to_seconds(t: str) -> float:
    h, m, s, ms = TIME_RE.match(t.strip()).groups()
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def _parse_srt(path: str):
    raw = Path(path).read_text(encoding="utf-8-sig")
    blocks = re.split(r"\n\s*\n", raw.strip())
    entries = []
    for block in blocks:
        lines = [l for l in block.splitlines() if l.strip()]
        time_idx = next((i for i, l in enumerate(lines) if "-->" in l), None)
        if time_idx is None:
            continue
        start_str, end_str = [p.strip() for p in lines[time_idx].split("-->")]
        start, end = _time_to_seconds(start_str), _time_to_seconds(end_str)
        text = " ".join(lines[time_idx + 1:]).strip()
        text = re.sub(r"<[^>]+>", "", text)
        if text:
            entries.append({"start": start, "end": end, "text": text, "speaker": None})
    return entries


# Nhận diện tag nhân vật, hỗ trợ nhiều biến thể:
#   [Nam]: text   [Nam] : text   [Nam] - text   Nam: text   Nam - text   Nam – text
# Cho phép có/không có ngoặc vuông, khoảng trắng linh hoạt quanh dấu phân cách,
# và dấu phân cách là : hoặc - hoặc – hoặc — hoặc ：(full-width).
SPEAKER_RE = re.compile(
    r"^\s*\[?\s*([^\]\:\-–—]{1,30}?)\s*\]?\s*[:\-–—：]\s*(.+)$",
    re.DOTALL,
)


def _parse_srt_conversation(path: str):
    """Parse SRT có tag nhân vật. Trả về list dict với key bổ sung 'speaker'
    (tên nhân vật hoặc None nếu dòng đó không có tag)."""
    raw = Path(path).read_text(encoding="utf-8-sig")
    blocks = re.split(r"\n\s*\n", raw.strip())
    entries = []
    for block in blocks:
        lines = [l for l in block.splitlines() if l.strip()]
        time_idx = next((i for i, l in enumerate(lines) if "-->" in l), None)
        if time_idx is None:
            continue
        start_str, end_str = [p.strip() for p in lines[time_idx].split("-->")]
        start, end = _time_to_seconds(start_str), _time_to_seconds(end_str)
        raw_text = " ".join(lines[time_idx + 1:]).strip()
        raw_text = re.sub(r"<[^>]+>", "", raw_text).strip()
        if not raw_text:
            continue
        m = SPEAKER_RE.match(raw_text)
        if m:
            speaker = m.group(1).strip()
            text    = m.group(2).strip()
            if not speaker:
                speaker = None
                text    = raw_text
        else:
            speaker = None
            text    = raw_text
        entries.append({"start": start, "end": end, "text": text, "speaker": speaker})
    return entries


# Tên public để app.py có thể dùng debug khi detect_speakers() trả về rỗng
parse_srt_conversation = _parse_srt_conversation


def detect_speakers(srt_path: str) -> list[str]:
    """Tự detect danh sách nhân vật duy nhất trong file SRT (theo thứ tự xuất hiện).
    Dùng để UI tự render các ô gán giọng."""
    entries = _parse_srt_conversation(srt_path)
    seen = []
    for e in entries:
        sp = e["speaker"]
        if sp and sp not in seen:
            seen.append(sp)
    return seen


def _pad_track(track: np.ndarray, n_extra: int) -> np.ndarray:
    if track.ndim == 1:
        return np.pad(track, (0, n_extra))
    return np.pad(track, ((0, n_extra), (0, 0)))


# Giới hạn time-stretch để giọng không bị biến dạng quá mức (chipmunk / rề rà):
# tăng tốc tối đa 1.5x, giảm tốc tối đa xuống 0.9x. Sai số dưới 5% thì bỏ qua,
# không đáng để xử lý (nghe không khác biệt).
MAX_SPEEDUP   = 1.5
MAX_SLOWDOWN  = 0.9
STRETCH_SKIP_TOLERANCE = 0.05


def _time_stretch_linear(data: np.ndarray, factor: float) -> np.ndarray:
    """Resample tuyến tính đơn giản (không cần thêm dependency). Đổi luôn cao độ
    giọng nhẹ theo tốc độ, giống kiểu chỉnh playback speed. Dùng làm fallback khi
    chưa cài librosa."""
    n_in = data.shape[0]
    n_out = max(1, int(round(n_in / factor)))
    x_old = np.linspace(0.0, 1.0, num=n_in)
    x_new = np.linspace(0.0, 1.0, num=n_out)
    if data.ndim == 1:
        return np.interp(x_new, x_old, data).astype(np.float32)
    out = np.empty((n_out, data.shape[1]), dtype=np.float32)
    for c in range(data.shape[1]):
        out[:, c] = np.interp(x_new, x_old, data[:, c])
    return out


_LIBROSA_AVAILABLE = None
_LIBROSA_WARNED = False


def _try_import_librosa() -> bool:
    global _LIBROSA_AVAILABLE
    if _LIBROSA_AVAILABLE is None:
        try:
            import librosa  # noqa: F401
            _LIBROSA_AVAILABLE = True
        except ImportError:
            _LIBROSA_AVAILABLE = False
    return _LIBROSA_AVAILABLE


def _time_stretch_librosa(data: np.ndarray, factor: float) -> np.ndarray:
    """Time-stretch giữ cao độ tự nhiên (phase vocoder), chỉ đổi tốc độ nói.
    librosa làm việc với audio mono 1-D, nên với stereo xử lý từng channel riêng
    rồi ghép lại (không dùng input 2D trực tiếp vì quy ước trục channel khác với
    soundfile)."""
    import librosa

    if data.ndim == 1:
        y = np.asarray(data, dtype=np.float32)
        return librosa.effects.time_stretch(y=y, rate=factor).astype(np.float32)

    channels_out = []
    for c in range(data.shape[1]):
        y = np.asarray(data[:, c], dtype=np.float32)
        channels_out.append(librosa.effects.time_stretch(y=y, rate=factor))

    max_len = max(len(c) for c in channels_out)
    out = np.zeros((max_len, data.shape[1]), dtype=np.float32)
    for c, arr in enumerate(channels_out):
        out[:len(arr), c] = arr
    return out


def _time_stretch(data: np.ndarray, factor: float, log_fn=print) -> np.ndarray:
    """Đổi tốc độ phát audio để khớp khung thời gian. factor > 1: nhanh hơn (ngắn
    lại); factor < 1: chậm hơn (dài ra). Ưu tiên librosa (giữ cao độ tự nhiên);
    nếu chưa cài librosa thì tự fallback sang resample tuyến tính đơn giản (sẽ
    đổi nhẹ cao độ theo tốc độ)."""
    if abs(factor - 1.0) < 1e-3:
        return data

    global _LIBROSA_WARNED
    if _try_import_librosa():
        try:
            return _time_stretch_librosa(data, factor)
        except Exception as e:
            log_fn(f"[VieNeu] ⚠️ librosa time-stretch lỗi ({e}), dùng resample tuyến tính thay thế.")
    elif not _LIBROSA_WARNED:
        log_fn(
            "[VieNeu] ℹ️ Chưa cài librosa nên dùng resample tuyến tính (đổi nhẹ cao độ giọng "
            "theo tốc độ). Cài 'pip install librosa' để giữ cao độ tự nhiên khi tăng/giảm tốc."
        )
        _LIBROSA_WARNED = True

    return _time_stretch_linear(data, factor)


def _convert_with_ffmpeg(wav_path: str, final_path: str, log_fn=print) -> bool:
    """Chuyển wav -> định dạng cuối (mp3...) bằng ffmpeg nếu có sẵn trên máy."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        log_fn("[VieNeu] Không tìm thấy ffmpeg trên PATH, giữ nguyên file .wav.")
        return False
    cmd = [ffmpeg, "-y", "-i", wav_path, "-q:a", "2", final_path]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return result.returncode == 0


_KNOWN_PRESET_VOICES = [
    "Bình An", "Ngọc Lan", "Gia Bảo", "Thái Sơn", "Đức Trí",
    "Mỹ Duyên", "Trúc Ly", "Xuân Vĩnh", "Trọng Hữu", "Ngọc Linh",
]

# Cache voice_data objects (kết quả get_preset_voice) để không gọi lại nhiều lần
_VOICE_DATA_CACHE: dict = {}


def list_preset_voices() -> list[str]:
    """Trả về danh sách tên ngắn của giọng built-in (vd: 'Bình An', 'Xuân Vĩnh'...).

    SDK v3 Turbo: tts.list_preset_voices() → [(label, voice_id), ...]
    Tên ngắn = voice_id (dùng để gọi get_preset_voice(voice_id)).
    """
    try:
        tts = _get_tts()
        raw = list(tts.list_preset_voices())
        # Mỗi item có thể là: str, tuple(label, id), hoặc list[label, id]
        ids = []
        for item in raw:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                ids.append(str(item[1]))   # voice_id ở index 1
            elif isinstance(item, (list, tuple)) and len(item) == 1:
                ids.append(str(item[0]))
            else:
                ids.append(str(item))
        return ids if ids else list(_KNOWN_PRESET_VOICES)
    except Exception:
        return list(_KNOWN_PRESET_VOICES)


def _preset_voice_short_names() -> list[str]:
    return list_preset_voices()


def _get_voice_data(tts, voice_id: str, log_fn=None):
    """Lấy voice_data từ SDK — dùng get_preset_voice() theo API mới.
    
    API cũ: tts.infer(text, voice="Bình An")          ← đã deprecated, chỉ 2 giọng default
    API mới: voice_data = tts.get_preset_voice("Bình An")
             tts.infer(text, voice=voice_data)          ← truyền object, không phải string
    """
    if not voice_id or voice_id == _DEFAULT_VOICE_LABEL:
        return None
    if voice_id in _VOICE_DATA_CACHE:
        return _VOICE_DATA_CACHE[voice_id]
    try:
        voice_data = tts.get_preset_voice(voice_id)
        _VOICE_DATA_CACHE[voice_id] = voice_data
        return voice_data
    except Exception as e:
        if log_fn:
            log_fn(f"[VieNeu] ⚠ get_preset_voice('{voice_id}') lỗi: {e}")
        return None


_DEFAULT_VOICE_LABEL = "(giọng mặc định)"

# Cache voice_data đã encode từ file audio mẫu (clone giọng), key = path tuyệt đối.
# Tránh gọi encode_reference() lặp lại cho mỗi câu trong file SRT (tốn thời gian).
_REF_AUDIO_CACHE: dict = {}
_REF_AUDIO_NO_ENCODE_METHOD = None  # None = chưa biết, True/False sau lần thử đầu


def _get_ref_voice_data(tts, ref_audio_path: str, log_fn=None):
    """Encode file audio mẫu thành voice_data để clone giọng.

    QUAN TRỌNG: SDK hiện tại của VieNeu-TTS dùng luồng
        voice_data = tts.encode_reference(path)
        tts.infer(text=..., voice=voice_data)
    thay vì truyền thẳng `ref_audio=path` vào infer(). Một số bản SDK không còn
    xử lý đúng tham số `ref_audio` khi truyền trực tiếp vào infer() — âm thầm bỏ
    qua (không lỗi) và rơi về giọng mặc định, khiến việc clone giọng "chạy được"
    nhưng ra sai giọng. Dùng encode_reference() trước sẽ chắc chắn hơn.

    Trả về voice_data nếu encode thành công, None nếu SDK không có
    encode_reference() (bản cũ) hoặc encode lỗi — lúc đó code gọi hàm này sẽ tự
    fallback sang truyền ref_audio= trực tiếp như trước.
    """
    global _REF_AUDIO_NO_ENCODE_METHOD
    if not ref_audio_path:
        return None
    if not os.path.isfile(ref_audio_path):
        if log_fn:
            log_fn(f"[VieNeu] ❌ Không tìm thấy file giọng mẫu: {ref_audio_path}")
        return None

    key = os.path.abspath(ref_audio_path)
    if key in _REF_AUDIO_CACHE:
        return _REF_AUDIO_CACHE[key]

    if _REF_AUDIO_NO_ENCODE_METHOD is True:
        return None  # đã biết SDK này không có encode_reference(), khỏi thử lại

    if not hasattr(tts, "encode_reference"):
        _REF_AUDIO_NO_ENCODE_METHOD = True
        if log_fn:
            log_fn(
                "[VieNeu] ℹ SDK bản này không có encode_reference(), "
                "dùng ref_audio= trực tiếp (SDK cũ hơn)."
            )
        return None

    try:
        voice_data = tts.encode_reference(ref_audio_path)
        _REF_AUDIO_CACHE[key] = voice_data
        if log_fn:
            log_fn(f"[VieNeu] ✔ Đã encode giọng mẫu: {os.path.basename(ref_audio_path)}")
        return voice_data
    except Exception as e:
        if log_fn:
            log_fn(f"[VieNeu] ⚠ encode_reference('{ref_audio_path}') lỗi: {e} — thử ref_audio= trực tiếp.")
        return None


def tts_vieneu(srt_file, output_audio, voice="", ref_audio=None, log_fn=print):
    """
    Engine adapter theo cùng convention với tts_piper / tts_edge.

    voice:      tên giọng có sẵn (preset) trong VieNeu-TTS. Để trống (hoặc placeholder
                "(giọng mặc định)" từ UI) = dùng giọng mặc định của model.
    ref_audio:  đường dẫn file audio mẫu 3-5s để clone giọng (ưu tiên hơn voice nếu có).
    """
    try:
        return _tts_vieneu_impl(srt_file, output_audio, voice, ref_audio, log_fn)
    except Exception:
        import traceback
        log_fn("[VieNeu] ❌ TRACEBACK CHI TIẾT:\n" + traceback.format_exc())
        raise


def _tts_vieneu_impl(srt_file, output_audio, voice, ref_audio, log_fn):
    if voice == _DEFAULT_VOICE_LABEL:
        voice = ""
    entries = _parse_srt(srt_file)
    if not entries:
        raise RuntimeError("File SRT không có phụ đề hợp lệ.")

    log_fn("[VieNeu] Đang khởi tạo model (lần đầu chạy có thể cần tải model, hơi lâu)...")
    tts = _get_tts()

    valid_voices = None
    try:
        valid_voices = _preset_voice_short_names()
    except Exception:
        valid_voices = list(_KNOWN_PRESET_VOICES)

    if voice and not ref_audio and voice not in valid_voices:
        log_fn(
            f"[VieNeu] ⚠️ Giọng '{voice}' không tồn tại trong preset, dùng giọng mặc định. "
            f"Các giọng có sẵn: {', '.join(valid_voices)}"
        )
        voice = ""

    # QUAN TRỌNG: nếu không có ref_audio và không chọn voice cụ thể, PHẢI chốt một
    # giọng mặc định cố định — gọi tts.infer() không kèm voice khiến SDK tự chọn
    # ngẫu nhiên cho MỖI câu, làm cả file bị "loạn giọng".
    if not ref_audio and not voice:
        voice = valid_voices[0] if valid_voices else _KNOWN_PRESET_VOICES[0]
        log_fn(f"[VieNeu] Dùng giọng mặc định cố định cho toàn bộ file: {voice}")

    sr = None
    channels = 1
    clips = []

    # Nạp trước voice_data một lần — tránh gọi get_preset_voice() lặp lại N lần
    voice_data = None
    if not ref_audio and voice:
        voice_data = _get_voice_data(tts, voice, log_fn)
        if voice_data is None:
            log_fn(f"[VieNeu] ⚠ Không tải được giọng '{voice}' → dùng giọng mặc định")

    # Encode giọng mẫu (clone) MỘT LẦN trước vòng lặp — dùng encode_reference()
    # theo API chuẩn hiện tại của SDK. Nếu SDK không hỗ trợ (bản cũ), tự fallback
    # sang truyền ref_audio= trực tiếp vào infer() như trước.
    ref_voice_data = None
    if ref_audio:
        ref_voice_data = _get_ref_voice_data(tts, ref_audio, log_fn)
        if ref_voice_data is None and not os.path.isfile(ref_audio):
            raise RuntimeError(f"[VieNeu] Không tìm thấy file giọng mẫu: {ref_audio}")
        if ref_voice_data is not None:
            log_fn(f"[VieNeu] 🎙️ Đang dùng giọng CLONE từ: {ref_audio}")
        else:
            log_fn(f"[VieNeu] 🎙️ Đang dùng giọng CLONE (chế độ fallback) từ: {ref_audio}")

    for i, e in enumerate(entries):
        preview = e["text"][:50].replace("\n", " ")
        log_fn(f"[VieNeu] [{i + 1}/{len(entries)}] {e['start']:.2f}s -> {preview}")

        kwargs = {}
        if ref_voice_data is not None:
            kwargs["voice"] = ref_voice_data
        elif ref_audio:
            kwargs["ref_audio"] = ref_audio  # fallback SDK cũ
        elif voice_data is not None:
            kwargs["voice"] = voice_data   # truyền object, không phải string

        try:
            audio = tts.infer(text=e["text"], **kwargs)
        except (ValueError, TypeError) as ve:
            log_fn(f"[VieNeu] ⚠️ Lỗi giọng ({ve}), thử lại không tham số.")
            audio = tts.infer(text=e["text"])

        tmp_path = tempfile.mktemp(suffix=".wav")
        tts.save(audio, tmp_path)

        data, this_sr = sf.read(tmp_path)
        os.remove(tmp_path)

        if sr is None:
            sr = this_sr
            channels = 1 if data.ndim == 1 else data.shape[1]
        elif this_sr != sr:
            raise RuntimeError(f"[VieNeu] Sample rate không đồng nhất: {this_sr} != {sr}")

        # Time-stretch để vừa khung phụ đề gốc (e["start"] -> e["end"])
        slot_duration = e["end"] - e["start"]
        audio_duration = len(data) / sr
        if slot_duration > 0.05 and audio_duration > 0.05:
            needed_factor = audio_duration / slot_duration
            factor = min(max(needed_factor, MAX_SLOWDOWN), MAX_SPEEDUP)
            if abs(factor - 1.0) > STRETCH_SKIP_TOLERANCE:
                data = _time_stretch(data, factor, log_fn)
                new_duration = len(data) / sr
                if abs(needed_factor - factor) > STRETCH_SKIP_TOLERANCE:
                    log_fn(
                        f"[VieNeu] ⚠️ Câu tại {e['start']:.2f}s cần đổi tốc độ {needed_factor:.2f}x để vừa "
                        f"khung ({audio_duration:.2f}s -> {slot_duration:.2f}s), đã giới hạn ở {factor:.2f}x "
                        f"({new_duration:.2f}s) để giữ giọng tự nhiên — vẫn còn lệch nhẹ."
                    )
                else:
                    log_fn(
                        f"[VieNeu]   Đã chỉnh tốc độ {factor:.2f}x cho câu tại {e['start']:.2f}s "
                        f"({audio_duration:.2f}s -> {new_duration:.2f}s)."
                    )

        clips.append((e["start"], data, e["end"]))

    last_start, last_data, _ = clips[-1]
    total_seconds = max(entries[-1]["end"], last_start + len(last_data) / sr) + 1.0
    total_samples = int(total_seconds * sr)

    shape = (total_samples,) if channels == 1 else (total_samples, channels)
    track = np.zeros(shape, dtype=np.float32)

    for start, data, sub_end in clips:
        start_sample = int(start * sr)
        end_sample = start_sample + len(data)
        if end_sample > len(track):
            track = _pad_track(track, end_sample - len(track))

        slot_duration = sub_end - start
        audio_duration = len(data) / sr
        if audio_duration > slot_duration + 0.15:
            log_fn(
                f"[VieNeu] ⚠️ Câu tại {start:.2f}s vẫn dài hơn khung sau khi tăng tốc tối đa "
                f"{MAX_SPEEDUP}x ({audio_duration:.2f}s > {slot_duration:.2f}s), audio tràn nhẹ sang câu sau."
            )

        track[start_sample:end_sample] += data

    peak = np.max(np.abs(track))
    if peak > 1.0:
        track = track / peak

    ext = os.path.splitext(output_audio)[1].lower()
    if ext == ".wav":
        sf.write(output_audio, track, sr)
    else:
        tmp_wav = os.path.splitext(output_audio)[0] + "_vieneu_tmp.wav"
        sf.write(tmp_wav, track, sr)
        ok = _convert_with_ffmpeg(tmp_wav, output_audio, log_fn)
        if ok:
            os.remove(tmp_wav)
        else:
            final_wav = os.path.splitext(output_audio)[0] + ".wav"
            os.replace(tmp_wav, final_wav)
            output_audio = final_wav

    log_fn(f"[VieNeu] ✅ Hoàn tất: {output_audio}")
    return output_audio


def tts_vieneu_conversation(
    srt_file,
    output_audio,
    speaker_map: dict,
    log_fn=print,
):
    """
    Chế độ hội thoại: đọc SRT có tag nhân vật dạng [Tên]: text hoặc Tên: text,
    mỗi nhân vật được gán một giọng riêng qua speaker_map.

    speaker_map: dict ánh xạ tên nhân vật -> config giọng, ví dụ:
        {
            "Nam": {"voice": "Bình An"},        # dùng preset
            "Nữ": {"ref_audio": "path.wav"},    # clone giọng
            "MC":  {"voice": "Ngọc Linh"},
        }
    Nếu nhân vật không có trong speaker_map, dùng giọng mặc định.
    Câu SRT không có tag nhân vật cũng dùng giọng mặc định.
    """
    try:
        return _tts_vieneu_conversation_impl(srt_file, output_audio, speaker_map, log_fn)
    except Exception:
        import traceback
        log_fn("[VieNeu] ❌ TRACEBACK CHI TIẾT:\n" + traceback.format_exc())
        raise


def _resolve_speaker_voices(speakers_found: list, speaker_map: dict, valid_presets: list) -> dict:
    """Chốt giọng CỐ ĐỊNH cho từng nhân vật trước khi bắt đầu đọc.

    Nhân vật đã có trong speaker_map (voice hợp lệ hoặc ref_audio) -> giữ nguyên.
    Nhân vật chưa cấu hình -> tự động gán 1 preset theo round-robin, khác nhau
    giữa các nhân vật nhưng CỐ ĐỊNH trong suốt file (không để trống, vì để trống
    khiến SDK tự chọn giọng ngẫu nhiên cho mỗi câu).

    Trả về dict: speaker -> {"voice": ...} hoặc {"ref_audio": ...}
    """
    resolved: dict = {}
    used_presets: set = set()
    fallback_pool = valid_presets or list(_KNOWN_PRESET_VOICES)
    rr_idx = 0

    for sp in speakers_found:
        cfg = speaker_map.get(sp, {}) or {}
        if cfg.get("ref_audio"):
            resolved[sp] = {"ref_audio": cfg["ref_audio"]}
            continue
        v = cfg.get("voice", "")
        if v and v != _DEFAULT_VOICE_LABEL and v in fallback_pool:
            resolved[sp] = {"voice": v}
            used_presets.add(v)
            continue
        # Chưa cấu hình hoặc cấu hình không hợp lệ -> round-robin giọng chưa dùng
        pick = None
        for _ in range(len(fallback_pool)):
            cand = fallback_pool[rr_idx % len(fallback_pool)]
            rr_idx += 1
            if cand not in used_presets:
                pick = cand
                break
        if pick is None:  # hết giọng chưa trùng -> đành lặp lại từ đầu
            pick = fallback_pool[rr_idx % len(fallback_pool)]
            rr_idx += 1
        resolved[sp] = {"voice": pick}
        used_presets.add(pick)

    return resolved


def _build_voice_kwargs(speaker: str | None, resolved_map: dict,
                         default_cfg: dict, tts, log_fn) -> dict:
    """Chuyển config đã resolve của một nhân vật thành kwargs cho tts.infer().
    Preset: get_preset_voice(id) → voice_data object, truyền vào voice=.
    Clone (ref_audio): encode_reference(path) → voice_data object, truyền vào
    voice= (API chuẩn hiện tại của SDK). Fallback ref_audio= trực tiếp nếu SDK
    không có encode_reference() (bản cũ hơn).
    """
    cfg = resolved_map.get(speaker) if speaker else None
    if not cfg:
        cfg = default_cfg
    if cfg.get("ref_audio"):
        ref_voice_data = _get_ref_voice_data(tts, cfg["ref_audio"], log_fn)
        if ref_voice_data is not None:
            return {"voice": ref_voice_data}
        return {"ref_audio": cfg["ref_audio"]}  # fallback SDK cũ
    voice_id = cfg.get("voice", "")
    if voice_id:
        voice_data = _get_voice_data(tts, voice_id, log_fn)
        if voice_data is not None:
            return {"voice": voice_data}
    return {}


def _tts_vieneu_conversation_impl(srt_file, output_audio, speaker_map, log_fn):
    entries = _parse_srt_conversation(srt_file)
    if not entries:
        raise RuntimeError("File SRT không có phụ đề hợp lệ.")

    # Thống kê nhân vật để log trước khi bắt đầu
    speakers_found = sorted({e["speaker"] for e in entries if e["speaker"]})
    log_fn(f"[VieNeu] 🎭 Chế độ hội thoại — nhân vật phát hiện: {', '.join(speakers_found) or '(không có tag)'}")

    if not speakers_found:
        log_fn(
            "[VieNeu] ⚠️ Không tìm thấy tag nhân vật nào trong file SRT. "
            "Định dạng hỗ trợ: '[Tên]: text', '[Tên] : text', 'Tên: text', 'Tên - text'. "
            "Kiểm tra dấu hai chấm/gạch ngang ngay sau tên nhân vật."
        )
        sample = entries[0]["text"][:60] if entries else ""
        log_fn(f"[VieNeu]    Ví dụ dòng đầu tiên đọc được: \"{sample}\"")

    log_fn("[VieNeu] Đang khởi tạo model...")
    tts = _get_tts()

    # Validate preset voices một lần
    try:
        valid_presets = _preset_voice_short_names()
    except Exception:
        valid_presets = list(_KNOWN_PRESET_VOICES)

    # Chốt giọng CỐ ĐỊNH cho từng nhân vật (round-robin nếu chưa cấu hình)
    resolved_map = _resolve_speaker_voices(speakers_found, speaker_map, valid_presets)
    default_cfg  = {"voice": valid_presets[0]} if valid_presets else {}

    # ── Pre-load TOÀN BỘ voice_data objects một lần trước vòng lặp ──────────
    # Gọi get_preset_voice() cho từng giọng unique — không gọi lại N lần trong loop
    _preloaded: dict = {}
    voices_to_load = set()
    for cfg in resolved_map.values():
        if cfg.get("voice"):
            voices_to_load.add(cfg["voice"])
    if default_cfg.get("voice"):
        voices_to_load.add(default_cfg["voice"])
    for vid in voices_to_load:
        vd = _get_voice_data(tts, vid, log_fn)
        if vd is not None:
            _preloaded[vid] = vd
            log_fn(f"[VieNeu]   ✔ Đã nạp giọng: {vid}")
        else:
            log_fn(f"[VieNeu]   ⚠ Không tải được giọng: {vid} → sẽ dùng giọng mặc định")

    for sp in speakers_found:
        cfg = resolved_map[sp]
        if cfg.get("ref_audio"):
            rvd = _get_ref_voice_data(tts, cfg["ref_audio"], log_fn)
            status = "✔ clone" if rvd is not None else "⚠ clone (fallback, xem log encode ở trên)"
            log_fn(f"[VieNeu]   {sp} → {status} giọng từ: {cfg['ref_audio']}")
        else:
            vid = cfg.get("voice","?")
            ok  = "✔" if vid in _preloaded else "⚠(fallback)"
            log_fn(f"[VieNeu]   {sp} → giọng: {vid} {ok}")
    if any(e["speaker"] is None for e in entries):
        d_vid = default_cfg.get("voice", "?")
        log_fn(f"[VieNeu]   (không có tag) → giọng mặc định: {d_vid}")

    sr = None
    channels = 1
    clips = []

    for i, e in enumerate(entries):
        speaker = e["speaker"]
        text    = e["text"]
        preview = f"[{speaker}] {text[:40]}" if speaker else text[:50]
        log_fn(f"[VieNeu] [{i + 1}/{len(entries)}] {e['start']:.2f}s → {preview}")

        kwargs = _build_voice_kwargs(speaker, resolved_map, default_cfg, tts, log_fn)

        try:
            audio = tts.infer(text=text, **kwargs)
        except (ValueError, TypeError) as ve:
            log_fn(f"[VieNeu] ⚠️ Lỗi giọng ({ve}), thử lại không tham số.")
            audio = tts.infer(text=text)

        tmp_path = tempfile.mktemp(suffix=".wav")
        tts.save(audio, tmp_path)
        data, this_sr = sf.read(tmp_path)
        os.remove(tmp_path)

        if sr is None:
            sr = this_sr
            channels = 1 if data.ndim == 1 else data.shape[1]
        elif this_sr != sr:
            raise RuntimeError(f"[VieNeu] Sample rate không đồng nhất: {this_sr} != {sr}")

        # Time-stretch
        slot_duration  = e["end"] - e["start"]
        audio_duration = len(data) / sr
        if slot_duration > 0.05 and audio_duration > 0.05:
            needed_factor = audio_duration / slot_duration
            factor = min(max(needed_factor, MAX_SLOWDOWN), MAX_SPEEDUP)
            if abs(factor - 1.0) > STRETCH_SKIP_TOLERANCE:
                data = _time_stretch(data, factor, log_fn)

        clips.append((e["start"], data, e["end"]))

    # Ghép track
    last_start, last_data, _ = clips[-1]
    total_seconds = max(entries[-1]["end"], last_start + len(last_data) / sr) + 1.0
    total_samples = int(total_seconds * sr)
    shape = (total_samples,) if channels == 1 else (total_samples, channels)
    track = np.zeros(shape, dtype=np.float32)

    for start, data, sub_end in clips:
        start_sample = int(start * sr)
        end_sample   = start_sample + len(data)
        if end_sample > len(track):
            track = _pad_track(track, end_sample - len(track))
        track[start_sample:end_sample] += data

    peak = np.max(np.abs(track))
    if peak > 1.0:
        track = track / peak

    ext = os.path.splitext(output_audio)[1].lower()
    if ext == ".wav":
        sf.write(output_audio, track, sr)
    else:
        tmp_wav = os.path.splitext(output_audio)[0] + "_vieneu_tmp.wav"
        sf.write(tmp_wav, track, sr)
        ok = _convert_with_ffmpeg(tmp_wav, output_audio, log_fn)
        if ok:
            os.remove(tmp_wav)
        else:
            final_wav = os.path.splitext(output_audio)[0] + ".wav"
            os.replace(tmp_wav, final_wav)
            output_audio = final_wav

    log_fn(f"[VieNeu] ✅ Hội thoại hoàn tất: {output_audio}")
    return output_audio
