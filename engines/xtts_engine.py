# XTTS Engine — client wrapper gọi xtts_server.py
import os, io, re, time, tempfile, requests, shutil
import pysrt
from pydub import AudioSegment

# QUAN TRỌNG: XTTS server (xtts_server.py) chạy ở PORT 8091 — KHÁC OmniVoice
# (8090). Nếu để nhầm port ở đây, request /tts sẽ bị gửi lệch sang server
# khác -> server đó lặng lẽ dùng giọng/model của NÓ, không báo lỗi gì.
DEFAULT_XTTS_URL = "http://localhost:8091"

# Ngôn ngữ mặc định — tool này chủ yếu dùng cho nội dung tiếng Việt. LƯU Ý:
# chỉ có tác dụng đúng nếu server đang chạy checkpoint viXTTS — XTTS-v2 GỐC
# không hỗ trợ tiếng Việt (xem cảnh báo trong xtts_server.py).
DEFAULT_LANGUAGE = "vi"

# ── Ngưỡng sanity-check giống OmniVoice — XTTS là model khác kiến trúc nên
# các ngưỡng này CÓ THỂ cần tinh chỉnh lại sau khi test thực tế trên máy
# bạn (XTTS ít bị lặp/hallucinate hơn model autoregressive kiểu OmniVoice,
# nhưng vẫn có thể cắt thiếu ở câu quá dài do CHUNK_SIZE phía server) — giữ
# lại làm lưới an toàn, không phải con số đã kiểm chứng cho XTTS. ──
_MIN_CHARS_PER_SEC = 20.0
_MAX_CHARS_PER_SEC_FLOOR = 4.0
_MAX_DUR_PADDING_SEC = 1.5
_MAX_RETRY_ON_TOO_LONG = 2
_MIN_SPLIT_LEN = 60
_MAX_SPLIT_DEPTH = 2


def _wav_duration_sec(wav_bytes: bytes) -> float:
    """Đo thời lượng (giây) của WAV bytes bằng pydub. Trả 0.0 nếu lỗi."""
    try:
        seg = AudioSegment.from_wav(io.BytesIO(wav_bytes))
        return len(seg) / 1000.0
    except Exception:
        return 0.0


def _concat_wav_bytes(wav_a: bytes, wav_b: bytes) -> bytes:
    """Nối 2 đoạn WAV bytes thành 1, trả về bytes WAV."""
    seg_a = AudioSegment.from_wav(io.BytesIO(wav_a))
    seg_b = AudioSegment.from_wav(io.BytesIO(wav_b))
    combined = seg_a + seg_b
    buf = io.BytesIO()
    combined.export(buf, format="wav")
    return buf.getvalue()


def _trim_wav_bytes(wav_bytes: bytes, keep_sec: float) -> bytes:
    """Cắt WAV bytes, chỉ giữ lại `keep_sec` giây đầu tiên."""
    seg = AudioSegment.from_wav(io.BytesIO(wav_bytes))
    trimmed = seg[: int(max(keep_sec, 0.5) * 1000)]
    buf = io.BytesIO()
    trimmed.export(buf, format="wav")
    return buf.getvalue()


def is_xtts_running(url=DEFAULT_XTTS_URL):
    try:
        return requests.get(url.rstrip("/") + "/health", timeout=5).status_code == 200
    except Exception:
        return False


def xtts_supports_vietnamese(url=DEFAULT_XTTS_URL):
    """Hỏi server đang chạy model/checkpoint nào — trả về True/False/None
    (None = không kết nối được). Dùng để cảnh báo sớm trên UI nếu người
    dùng lỡ khởi động XTTS gốc thay vì viXTTS trước khi chạy cả batch dài."""
    try:
        r = requests.get(url.rstrip("/") + "/health", timeout=5)
        r.raise_for_status()
        return bool(r.json().get("vietnamese_supported"))
    except Exception:
        return None


def list_xtts_voices(url=DEFAULT_XTTS_URL, api_key=""):
    """Lấy danh sách giọng mẫu (speaker_wav) từ XTTS server (GET /voices).

    Trả về:
      - list[str]  : danh sách tên giọng
      - None       : không kết nối được / server lỗi
    """
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    try:
        r = requests.get(url.rstrip("/") + "/voices", headers=headers, timeout=10)
        r.raise_for_status()
        data = r.json()
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            return data.get("voices", [])
        return []
    except Exception:
        return None


def _tts_segment_raw(text, url, voice="", speed=1.0, language=DEFAULT_LANGUAGE, api_key=""):
    """Gọi 1 lần TTS thô (không sanity-check độ dài). Dùng nội bộ bởi
    _tts_segment(); giữ tách riêng để _tts_segment có thể gọi đệ quy trên
    các nửa câu mà không lồng lại logic HTTP mỗi lần."""
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    payload = {"text": text, "speed": speed, "language": language}
    if voice:
        payload["voice"] = voice

    r = requests.post(url.rstrip("/") + "/tts", json=payload, headers=headers, timeout=180)
    r.raise_for_status()
    data = r.json()

    if "job_id" not in data:
        raise RuntimeError(f"Invalid response: {data}")

    job = data["job_id"]

    for _ in range(180):
        time.sleep(1)
        s = requests.get(url.rstrip("/") + "/job/" + job, timeout=10).json()
        if s.get("status") == "done":
            break
        if s.get("status") == "error":
            raise RuntimeError(str(s))
    else:
        raise TimeoutError("XTTS timeout")

    audio = requests.get(url.rstrip("/") + "/download/" + job, timeout=60).content

    if not audio.startswith(b"RIFF"):
        raise RuntimeError("Downloaded audio is not WAV")

    return audio


def _tts_segment(text, url, voice="", speed=1.0, language=DEFAULT_LANGUAGE,
                  api_key="", log_fn=print, _depth=0):
    audio = _tts_segment_raw(text, url, voice, speed, language, api_key)

    # ── Sanity-check: audio quá ngắn so với text -> nghi bị cắt giữa chừng. ──
    actual_sec = _wav_duration_sec(audio)
    expected_min_sec = (len(text) / _MIN_CHARS_PER_SEC) / max(speed, 0.1)

    if (actual_sec < expected_min_sec
            and len(text) >= _MIN_SPLIT_LEN
            and _depth < _MAX_SPLIT_DEPTH):

        log_fn(f"[XTTS] ⚠ Nghi audio bị cắt thiếu chữ "
               f"(len={len(text)} ký tự, audio={actual_sec:.1f}s, "
               f"kỳ vọng tối thiểu {expected_min_sec:.1f}s) — "
               f"tự chia nhỏ câu và gọi lại...")

        mid = len(text) // 2
        cut = text.rfind(" ", 0, mid)
        if cut <= 0:
            cut = mid
        part1_text = text[:cut].strip()
        part2_text = text[cut:].strip()

        part1 = _tts_segment(part1_text, url, voice, speed, language, api_key,
                              log_fn=log_fn, _depth=_depth + 1)
        part2 = _tts_segment(part2_text, url, voice, speed, language, api_key,
                              log_fn=log_fn, _depth=_depth + 1)
        return _concat_wav_bytes(part1, part2)

    # ── Sanity-check ngược lại: audio quá DÀI so với text -> nghi lặp cuối câu. ──
    expected_max_sec = (len(text) / _MAX_CHARS_PER_SEC_FLOOR) / max(speed, 0.1) + _MAX_DUR_PADDING_SEC

    if actual_sec > expected_max_sec and _depth == 0:
        log_fn(f"[XTTS] ⚠ Nghi audio bị LẶP cuối câu "
               f"(len={len(text)} ký tự, audio={actual_sec:.1f}s, "
               f"kỳ vọng tối đa ~{expected_max_sec:.1f}s) — thử lại...")

        best_audio, best_sec = audio, actual_sec
        for attempt in range(_MAX_RETRY_ON_TOO_LONG):
            if best_sec <= expected_max_sec:
                break
            retry_audio = _tts_segment_raw(text, url, voice, speed, language, api_key)
            retry_sec = _wav_duration_sec(retry_audio)
            log_fn(f"[XTTS]   Thử lại lần {attempt + 1}/{_MAX_RETRY_ON_TOO_LONG}: {retry_sec:.1f}s")
            if retry_sec < best_sec:
                best_audio, best_sec = retry_audio, retry_sec

        if best_sec > expected_max_sec:
            log_fn(f"[XTTS] ⚠ Vẫn nghi lặp sau {_MAX_RETRY_ON_TOO_LONG} lần thử lại "
                   f"({best_sec:.1f}s) — tự CẮT về ~{expected_max_sec:.1f}s để tránh giao "
                   f"audio bị lặp. Nên nghe lại đoạn này (file trong segments_dir nếu bật "
                   f"keep_segments) — nếu vẫn lỗi, thử viết dài thêm 1-2 câu cho đoạn này.")
            best_audio = _trim_wav_bytes(best_audio, expected_max_sec)

        audio = best_audio

    return audio


def _safe_filename_part(text, maxlen=40):
    """Rút gọn + làm sạch text thành phần tên file an toàn."""
    s = re.sub(r"[^\w\-]+", "_", text, flags=re.UNICODE).strip("_")
    return s[:maxlen] or "line"


# ── Đa giọng theo nhân vật (multi-speaker) — cùng định dạng "Tên: lời
# thoại" dùng chung với omnivoice_engine.py / vieneu_engine, để soạn 1 kiểu
# SRT dùng chung được cho mọi engine. ──
_SPEAKER_LINE_RE = re.compile(r'^([^:：\n]{1,40})[:：]\s*(.+)$', re.UNICODE)


def parse_speaker_line(raw_text):
    """Tách 1 dòng SRT thành (speaker, dialogue). speaker=None nếu dòng
    không theo định dạng "Tên: lời thoại" (xem omnivoice_engine.py để biết
    chi tiết các heuristic tránh nhận nhầm dấu ':' trong câu thoại)."""
    m = _SPEAKER_LINE_RE.match(raw_text.strip())
    if not m:
        return None, raw_text.strip()

    speaker, dialogue = m.group(1).strip(), m.group(2).strip()

    if not speaker or not dialogue or speaker.replace(" ", "").isdigit():
        return None, raw_text.strip()

    if speaker[-1].isdigit() and dialogue[0].isdigit():
        return None, raw_text.strip()

    return speaker, dialogue


def _resolve_voice_lang_for_speaker(speaker, speaker_map, default_voice, default_language, log_fn):
    """Tra `speaker` trong speaker_map -> trả về (voice, language) dùng
    cho dòng này. speaker_map entry có thể là:
      - chuỗi voice_id trực tiếp (giữ default_language)
      - dict {"voice": ..., "language": ...} (language tùy chọn, fallback
        về default_language nếu không có — hữu ích khi lồng tiếng đa ngôn
        ngữ xen kẽ nhiều nhân vật khác quốc tịch trong cùng 1 SRT)

    Fallback về (default_voice, default_language) nếu speaker=None, hoặc
    speaker_map rỗng/không có entry cho tên này (kèm log cảnh báo)."""
    if not speaker or not speaker_map:
        return default_voice, default_language

    entry = speaker_map.get(speaker)
    if entry is None:
        log_fn(f"[XTTS] ⚠ Không tìm thấy nhân vật \"{speaker}\" trong "
               f"speaker_map — dùng giọng mặc định cho dòng này.")
        return default_voice, default_language

    if isinstance(entry, str):
        return entry or default_voice, default_language

    if isinstance(entry, dict):
        v = entry.get("voice", "") or default_voice
        lang = entry.get("language", "") or default_language
        return v, lang

    return default_voice, default_language


def detect_speakers_xtts(srt_file):
    """Đọc SRT, trả về danh sách tên nhân vật DUY NHẤT (theo thứ tự xuất
    hiện lần đầu) nhận diện từ định dạng "Tên: lời thoại" — dùng cho panel
    gán giọng trên UI."""
    subs = pysrt.open(srt_file, encoding="utf-8")
    seen_order, seen_set = [], set()

    for sub in subs:
        raw = sub.text.replace("\n", " ").strip()
        if not raw:
            continue
        speaker, _dialogue = parse_speaker_line(raw)
        if speaker and speaker not in seen_set:
            seen_set.add(speaker)
            seen_order.append(speaker)

    return seen_order


def _fit_audio_to_slot(wav_path, slot_ms, max_speed_ratio, log_fn, line_no):
    """Nếu audio tại `wav_path` DÀI HƠN khung thời gian gốc `slot_ms` của
    dòng SRT đó, tăng tốc (time-stretch, giữ nguyên cao độ) để vừa khít,
    giới hạn tối đa `max_speed_ratio`. Ghi đè lại `wav_path`."""
    if slot_ms <= 0:
        return

    try:
        audio = AudioSegment.from_wav(wav_path)
    except Exception as e:
        log_fn(f"[XTTS] ⚠ Dòng {line_no}: không đọc được audio để kiểm tra "
               f"khung thời gian ({e}) — bỏ qua bước tăng tốc.")
        return

    audio_ms = len(audio)
    if audio_ms <= slot_ms:
        return

    ratio = audio_ms / slot_ms
    applied_ratio = min(ratio, max_speed_ratio)

    try:
        sped = audio.speedup(playback_speed=applied_ratio)
        sped.export(wav_path, format="wav")
    except Exception as e:
        log_fn(f"[XTTS] ⚠ Dòng {line_no}: lỗi tăng tốc audio ({e}) — giữ "
               f"nguyên bản gốc, có thể lấn sang dòng kế tiếp.")
        return

    if ratio > max_speed_ratio:
        log_fn(f"[XTTS] ⚠ Dòng {line_no}: audio dài {audio_ms/1000:.1f}s nhưng "
               f"khung SRT chỉ {slot_ms/1000:.1f}s (cần tăng tốc {ratio:.2f}x) — "
               f"đã giới hạn ở {max_speed_ratio:.2f}x, audio có thể lấn nhẹ sang "
               f"dòng kế tiếp. Cân nhắc rút ngắn câu hoặc nới khung thời gian.")
    else:
        log_fn(f"[XTTS] ⏩ Dòng {line_no}: tăng tốc {applied_ratio:.2f}x để khớp "
               f"khung thời gian ({audio_ms/1000:.1f}s → {slot_ms/1000:.1f}s).")


def tts_xtts(srt_file, output_audio, voice="",
             url=DEFAULT_XTTS_URL, language=DEFAULT_LANGUAGE,
             api_key="", speed=1.0,
             log_fn=print, cancel_fn=None,
             sequential=False, gap_ms=300,
             keep_segments=False, segments_dir=None,
             progress_fn=None, speaker_map=None,
             fit_to_timing=False, max_speed_ratio=2.0):
    """
    Đọc toàn bộ 1 file SRT qua XTTS server, ghép thành 1 file audio.

    Tham số giống hệt tts_omnivoice() (xem omnivoice_engine.py để biết chi
    tiết từng flag) — CHỈ khác thêm `language` (XTTS là model đa ngôn ngữ
    thật, bắt buộc chỉ định ngôn ngữ mỗi lần synth; OmniVoice không có
    khái niệm này). Mặc định language="vi" — CHỈ đúng nếu server đang chạy
    checkpoint viXTTS (xem cảnh báo trong xtts_server.py).

    speaker_map=None: dict {"Tên nhân vật": voice_id_hoặc_dict}. Nếu là
    dict, có thể thêm key "language" riêng cho nhân vật đó (mặc định dùng
    chung `language` của cả hàm nếu không chỉ định).
    """
    if not is_xtts_running(url):
        raise RuntimeError("XTTS server unavailable")

    vn_ok = xtts_supports_vietnamese(url)
    if language == "vi" and vn_ok is False:
        log_fn("[XTTS] ⚠⚠⚠ CẢNH BÁO: server đang chạy KHÔNG hỗ trợ tiếng Việt "
               "(có vẻ đang chạy XTTS-v2 gốc thay vì checkpoint viXTTS) — "
               "audio sinh ra rất có thể sai/lạ. Khởi động lại server với "
               "--model-path/--config-path trỏ tới viXTTS trước khi tiếp tục.")

    if keep_segments and not segments_dir:
        segments_dir = os.path.splitext(output_audio)[0] + "_segments"
    if keep_segments:
        os.makedirs(segments_dir, exist_ok=True)
        log_fn(f"[XTTS] Lưu audio từng dòng vào: {segments_dir}")

    if speaker_map:
        log_fn(f"[XTTS] Đa giọng theo nhân vật: {', '.join(speaker_map.keys())}")

    subs = pysrt.open(srt_file, encoding="utf-8")
    total = len(subs)
    total_nonempty = sum(1 for s in subs if s.text.replace("\n", " ").strip())
    if total_nonempty == 0:
        raise RuntimeError("File SRT không có dòng nào có nội dung để đọc")

    tmp = tempfile.mkdtemp(prefix="xtts_")
    parts = []
    done = 0

    log_fn(f"[XTTS] Tổng {total} dòng cần đọc (language={language})")

    try:
        for i, sub in enumerate(subs):
            if cancel_fn and cancel_fn():
                return None

            raw_text = sub.text.replace("\n", " ").strip()
            if not raw_text:
                continue

            if speaker_map:
                speaker, text = parse_speaker_line(raw_text)
                line_voice, line_lang = _resolve_voice_lang_for_speaker(
                    speaker, speaker_map, voice, language, log_fn
                )
            else:
                speaker, text = None, raw_text
                line_voice, line_lang = voice, language

            wav = _tts_segment(text, url, line_voice, speed, line_lang, api_key, log_fn=log_fn)
            f = os.path.join(tmp, f"seg_{i:04d}.wav")
            open(f, "wb").write(wav)

            if fit_to_timing and not sequential:
                slot_ms = (
                    (sub.end.hours*3600+sub.end.minutes*60+sub.end.seconds)*1000
                    + sub.end.milliseconds
                ) - (
                    (sub.start.hours*3600+sub.start.minutes*60+sub.start.seconds)*1000
                    + sub.start.milliseconds
                )
                _fit_audio_to_slot(f, slot_ms, max_speed_ratio, log_fn, i + 1)

            if keep_segments:
                seg_prefix = f"{i:04d}_{_safe_filename_part(speaker)}" if speaker else f"{i:04d}"
                seg_name = f"{seg_prefix}_{_safe_filename_part(text)}.wav"
                shutil.copy2(f, os.path.join(segments_dir, seg_name))

            start = (sub.start.hours*3600+sub.start.minutes*60+
                     sub.start.seconds)*1000+sub.start.milliseconds
            parts.append((start, f))

            done += 1
            speaker_tag = f" [{speaker}→{line_voice or '(auto)'}]" if speaker_map else ""
            log_fn(f"[XTTS] 🎙 Xong dòng {i+1}/{total} "
                   f"({done}/{total_nonempty} câu có nội dung){speaker_tag}: {text[:40]}")
            if progress_fn:
                try:
                    progress_fn(done / total_nonempty)
                except Exception:
                    pass

        if sequential:
            timeline = AudioSegment.silent(0)
            gap = AudioSegment.silent(gap_ms) if gap_ms > 0 else None
            for idx, (start, f) in enumerate(parts):
                audio = AudioSegment.from_wav(f)
                if idx > 0 and gap is not None:
                    timeline += gap
                timeline += audio
        else:
            timeline = AudioSegment.silent(1)
            for start, f in parts:
                audio = AudioSegment.from_wav(f)
                if len(timeline) < start + len(audio):
                    timeline += AudioSegment.silent(start + len(audio) - len(timeline))
                timeline = timeline.overlay(audio, position=start)

        fmt = os.path.splitext(output_audio)[1].replace(".", "") or "mp3"
        timeline.export(output_audio, format=fmt)
        return output_audio
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def cleanup_server(url=DEFAULT_XTTS_URL, api_key=""):
    """Gọi POST /cleanup trên XTTS server để xóa toàn bộ cache + segment.
    Trả về dict {"cache_removed", "segments_removed", "jobs_cleared"} hoặc
    {"error": "..."} nếu server đang bận."""
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    r = requests.post(url.rstrip("/") + "/cleanup", headers=headers, timeout=30)

    if r.status_code == 409:
        return {"error": r.json().get("error", "Server đang bận, thử lại sau")}

    r.raise_for_status()
    return r.json()


def cleanup_local_segments(base_dir, recursive=False, log_fn=print):
    """Xóa các thư mục "<tên>_segments" tạo bởi tts_xtts() khi gọi với
    keep_segments=True. Xem omnivoice_engine.cleanup_local_segments() để
    biết chi tiết — logic giống hệt, chỉ đổi log_fn prefix."""
    removed = []

    if not os.path.isdir(base_dir):
        log_fn(f"[XTTS] ⚠ Thư mục không tồn tại: {base_dir}")
        return 0, removed

    if recursive:
        for root, dirs, _files in os.walk(base_dir):
            for d in list(dirs):
                if not d.endswith("_segments"):
                    continue
                full = os.path.join(root, d)
                try:
                    shutil.rmtree(full)
                    removed.append(full)
                    log_fn(f"[XTTS] 🗑 Đã xóa {full}")
                except OSError as e:
                    log_fn(f"[XTTS] ⚠ Không xóa được {full}: {e}")
                dirs.remove(d)
    else:
        for name in os.listdir(base_dir):
            if not name.endswith("_segments"):
                continue
            full = os.path.join(base_dir, name)
            if not os.path.isdir(full):
                continue
            try:
                shutil.rmtree(full)
                removed.append(full)
                log_fn(f"[XTTS] 🗑 Đã xóa {full}")
            except OSError as e:
                log_fn(f"[XTTS] ⚠ Không xóa được {full}: {e}")

    return len(removed), removed
