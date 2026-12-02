# OmniVoice Engine fixed
import os, io, re, time, tempfile, requests, shutil
import pysrt
from pydub import AudioSegment

# QUAN TRỌNG: OmniVoice server (omnivoice_server.py) chạy ở PORT 8090
# (OMNIVOICE_PORT trong server_manager.py) — port 8080 là của VietTTS.
# Nếu để nhầm 8080 ở đây, mọi request /tts của OmniVoice sẽ bị gửi lệch
# sang VietTTS -> VietTTS không biết giọng đó nên lặng lẽ dùng giọng mặc
# định của NÓ, không báo lỗi gì -> "chỉ chạy giọng mặc định dù danh sách
# có giọng đã thêm".
DEFAULT_OMNIVOICE_URL = "http://localhost:8090"

# Ký tự/giây tối thiểu chấp nhận được cho audio trả về so với độ dài text
# gửi đi. Nếu audio ngắn hơn ngưỡng này -> nghi ngờ OmniVoice model đã cắt
# bớt câu (model autoregressive voice-cloning có giới hạn token sinh ra nội
# bộ, câu càng dài càng dễ bị dừng giữa chừng mà KHÔNG báo lỗi gì cả).
_MIN_CHARS_PER_SEC = 20.0

# Ngưỡng NGƯỢC LẠI — audio quá DÀI so với text. Model autoregressive (nhất
# là voice-cloning) rất hay KHÔNG nhận biết đúng lúc dừng sinh audio khi
# input quá NGẮN (1-2 câu ngắn) — nó lặp lại vài từ cuối 1-2 lần trước khi
# dừng hẳn, KHÔNG báo lỗi gì, chỉ trả về audio dài hơn thực tế. 4 ký tự/giây
# coi như tốc độ đọc chậm nhất hợp lý (chậm hơn thế gần như chắc chắn là do
# lặp/hallucinate chứ không phải đọc chậm thật) — +1.5s đệm cho khoảng lặng
# đầu/cuối câu tự nhiên của model.
_MAX_CHARS_PER_SEC_FLOOR = 4.0
_MAX_DUR_PADDING_SEC = 1.5
_MAX_RETRY_ON_TOO_LONG = 2  # số lần thử lại (KHÔNG chia nhỏ) khi nghi bị lặp

# Không tự chia nhỏ nếu text đã ngắn hơn mức này (tránh chia vụn câu ngắn
# bình thường chỉ vì audio hơi ngắn do câu có nhiều khoảng lặng/dấu câu).
_MIN_SPLIT_LEN = 60

# Giới hạn số lần chia đệ quy để tránh vòng lặp vô hạn nếu server luôn trả
# audio ngắn bất thường (vd: do voice lỗi) chứ không phải do độ dài text.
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
    """Cắt WAV bytes, chỉ giữ lại `keep_sec` giây đầu tiên. Dùng làm phương
    án cuối khi nghi audio bị model lặp lại cuối câu và đã thử lại vẫn
    không hết — cắt bớt phần đuôi còn hơn giao nguyên audio bị lặp."""
    seg = AudioSegment.from_wav(io.BytesIO(wav_bytes))
    trimmed = seg[: int(max(keep_sec, 0.5) * 1000)]
    buf = io.BytesIO()
    trimmed.export(buf, format="wav")
    return buf.getvalue()

def is_omnivoice_running(url=DEFAULT_OMNIVOICE_URL):
    try:
        return requests.get(url.rstrip("/")+"/health", timeout=5).status_code == 200
    except Exception:
        return False

def list_omnivoice_voices(url=DEFAULT_OMNIVOICE_URL, api_key=""):
    """Lấy danh sách giọng (speaker) từ OmniVoice server (endpoint GET /voices).

    Trả về:
      - list[str]  : danh sách tên giọng (có thể rỗng nếu server chưa có voice nào)
      - None       : không kết nối được / server lỗi
    """
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    try:
        r = requests.get(url.rstrip("/")+"/voices", headers=headers, timeout=10)
        r.raise_for_status()
        data = r.json()
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            # phòng trường hợp server trả {"voices":[...]} ở version khác
            return data.get("voices", [])
        return []
    except Exception:
        return None

def _tts_segment_raw(text, url, voice="", speed=1.0, api_key=""):
    """Gọi 1 lần TTS thô (không sanity-check độ dài). Dùng nội bộ bởi
    _tts_segment(); giữ tách riêng để _tts_segment có thể gọi đệ quy trên
    các nửa câu mà không lồng lại logic HTTP mỗi lần."""
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    payload = {"text": text, "speed": speed}
    if voice:
        payload["voice"] = voice

    r = requests.post(url.rstrip("/")+"/tts", json=payload,
                      headers=headers, timeout=180)
    r.raise_for_status()
    data = r.json()

    if "job_id" not in data:
        raise RuntimeError(f"Invalid response: {data}")

    job = data["job_id"]

    for _ in range(180):
        time.sleep(1)
        s = requests.get(url.rstrip("/")+"/job/"+job, timeout=10).json()
        if s.get("status") == "done":
            break
        if s.get("status") == "error":
            raise RuntimeError(str(s))
    else:
        raise TimeoutError("OmniVoice timeout")

    audio = requests.get(url.rstrip("/")+"/download/"+job,
                         timeout=60).content

    if not audio.startswith(b"RIFF"):
        raise RuntimeError("Downloaded audio is not WAV")

    return audio


def _tts_segment(text, url, voice="", speed=1.0, api_key="",
                 log_fn=print, _depth=0):
    audio = _tts_segment_raw(text, url, voice, speed, api_key)

    # ── Sanity-check: audio quá ngắn so với độ dài text -> nghi model đã
    # cắt bớt câu giữa chừng (thường gặp với câu dài ở TTS voice-cloning
    # autoregressive, KHÔNG báo lỗi gì, chỉ trả về audio ngắn hơn thực tế). ──
    actual_sec = _wav_duration_sec(audio)
    expected_min_sec = (len(text) / _MIN_CHARS_PER_SEC) / max(speed, 0.1)

    if (actual_sec < expected_min_sec
            and len(text) >= _MIN_SPLIT_LEN
            and _depth < _MAX_SPLIT_DEPTH):

        log_fn(f"[OmniVoice] ⚠ Nghi audio bị cắt thiếu chữ "
               f"(len={len(text)} ký tự, audio={actual_sec:.1f}s, "
               f"kỳ vọng tối thiểu {expected_min_sec:.1f}s) — "
               f"tự chia nhỏ câu và gọi lại...")

        mid = len(text) // 2
        cut = text.rfind(" ", 0, mid)
        if cut <= 0:
            cut = mid
        part1_text = text[:cut].strip()
        part2_text = text[cut:].strip()

        part1 = _tts_segment(part1_text, url, voice, speed, api_key,
                             log_fn=log_fn, _depth=_depth + 1)
        part2 = _tts_segment(part2_text, url, voice, speed, api_key,
                             log_fn=log_fn, _depth=_depth + 1)
        return _concat_wav_bytes(part1, part2)

    # ── Sanity-check NGƯỢC LẠI: audio quá DÀI so với text -> nghi model
    # autoregressive không nhận biết đúng lúc dừng và LẶP LẠI vài từ cuối
    # câu (rất hay gặp khi text đầu vào NGẮN — 1-2 câu — model thiếu ngữ
    # cảnh để dự đoán đúng điểm dừng). KHÔNG chia nhỏ ở đây (chia nhỏ không
    # sửa được lặp, chỉ hợp cho trường hợp bị CẮT ở check phía trên) — thay
    # vào đó thử gọi lại (phòng server không cố định seed cho mọi trường
    # hợp), giữ bản ngắn nhất; nếu vẫn dài sau khi hết lượt thử thì cắt bớt
    # về đúng độ dài kỳ vọng tối đa làm phương án cuối, còn hơn giao nguyên
    # audio bị lặp cho người dùng mà không cảnh báo gì.
    expected_max_sec = (len(text) / _MAX_CHARS_PER_SEC_FLOOR) / max(speed, 0.1) + _MAX_DUR_PADDING_SEC

    if actual_sec > expected_max_sec and _depth == 0:
        log_fn(f"[OmniVoice] ⚠ Nghi audio bị LẶP cuối câu "
               f"(len={len(text)} ký tự, audio={actual_sec:.1f}s, "
               f"kỳ vọng tối đa ~{expected_max_sec:.1f}s) — thử lại...")

        best_audio, best_sec = audio, actual_sec
        for attempt in range(_MAX_RETRY_ON_TOO_LONG):
            if best_sec <= expected_max_sec:
                break
            retry_audio = _tts_segment_raw(text, url, voice, speed, api_key)
            retry_sec = _wav_duration_sec(retry_audio)
            log_fn(f"[OmniVoice]   Thử lại lần {attempt + 1}/{_MAX_RETRY_ON_TOO_LONG}: {retry_sec:.1f}s")
            if retry_sec < best_sec:
                best_audio, best_sec = retry_audio, retry_sec

        if best_sec > expected_max_sec:
            log_fn(f"[OmniVoice] ⚠ Vẫn nghi lặp sau {_MAX_RETRY_ON_TOO_LONG} lần thử lại "
                   f"({best_sec:.1f}s) — tự CẮT về ~{expected_max_sec:.1f}s để tránh giao "
                   f"audio bị lặp. Nên nghe lại đoạn này (file trong segments_dir nếu bật "
                   f"keep_segments) — nếu vẫn lỗi, thử viết dài thêm 1-2 câu cho đoạn này.")
            best_audio = _trim_wav_bytes(best_audio, expected_max_sec)

        audio = best_audio

    return audio

def _safe_filename_part(text, maxlen=40):
    """Rút gọn + làm sạch text thành phần tên file an toàn (bỏ ký tự đặc
    biệt, khoảng trắng -> gạch dưới), dùng để đặt tên file segment dễ nhận
    biết nội dung khi cần nghe lại từng dòng để debug."""
    import re
    s = re.sub(r"[^\w\-]+", "_", text, flags=re.UNICODE).strip("_")
    return s[:maxlen] or "line"


# ── Đa giọng theo nhân vật (multi-speaker) ──────────────────────────────
# Định dạng nhận diện: mỗi dòng SRT bắt đầu bằng "<Tên nhân vật>: <lời
# thoại>" (dấu ':' thường hoặc '：' full-width). Cùng định dạng với panel
# hội thoại đang dùng cho engine vieneu_conv trong app.py, để người dùng
# chỉ cần soạn 1 kiểu SRT dùng chung được cho cả 2 engine.
_SPEAKER_LINE_RE = re.compile(r'^([^:：\n]{1,40})[:：]\s*(.+)$', re.UNICODE)


def parse_speaker_line(raw_text):
    """Tách 1 dòng SRT thành (speaker, dialogue).

    speaker=None nếu dòng KHÔNG theo định dạng "Tên: lời thoại" (câu thoại
    thường, dùng giọng mặc định) -> dialogue trả về nguyên văn.

    Có vài heuristic tránh nhận nhầm:
    - Phần "tên" chỉ toàn chữ số (vd mốc thời gian "10:30") -> không coi
      là speaker.
    - Phần "tên" rỗng sau khi strip -> không coi là speaker.
    - Giới hạn tên tối đa 40 ký tự -> câu thoại dài có dấu ':' ở giữa (vd
      trích dẫn, tỉ lệ "3:1") khó bị cắt nhầm thành "tên nhân vật".
    """
    m = _SPEAKER_LINE_RE.match(raw_text.strip())
    if not m:
        return None, raw_text.strip()

    speaker, dialogue = m.group(1).strip(), m.group(2).strip()

    if not speaker or not dialogue or speaker.replace(" ", "").isdigit():
        return None, raw_text.strip()

    # Cả 2 vế đều "trông giống số" (vế trước kết thúc bằng số, vế sau bắt
    # đầu bằng số) -> nhiều khả năng là tỉ số/thời gian dạng "3:1", "10:30"
    # bị lẫn số ở giữa tên (vd "Tỉ số 3:1...") chứ không phải tên nhân vật
    # thật. Tên nhân vật thật hiếm khi vừa kết thúc bằng số vừa đứng trước
    # 1 lời thoại cũng mở đầu bằng số.
    if speaker[-1].isdigit() and dialogue[0].isdigit():
        return None, raw_text.strip()

    return speaker, dialogue


def _resolve_voice_for_speaker(speaker, speaker_map, default_voice, log_fn):
    """Tra `speaker` trong speaker_map (dict {tên: {"voice": ...} hoặc
    {"ref_audio": ...} hoặc str}) -> trả về voice id dùng cho dòng này.

    Fallback về default_voice nếu:
    - speaker=None (dòng không theo định dạng multi-speaker), hoặc
    - speaker_map rỗng/không có entry cho tên này (log cảnh báo để dễ phát
      hiện lỗi gõ sai tên nhân vật so với panel cấu hình), hoặc
    - entry có nhưng chỉ có "ref_audio" (OmniVoice server hiện CHƯA hỗ trợ
      nhận ref_audio qua API /tts — server chọn giọng theo tên có sẵn
      trong thư mục voices/ — nên phải fallback, kèm cảnh báo).
    """
    if not speaker:
        return default_voice

    if not speaker_map:
        return default_voice

    entry = speaker_map.get(speaker)

    if entry is None:
        log_fn(f"[OmniVoice] ⚠ Không tìm thấy nhân vật \"{speaker}\" trong "
               f"speaker_map — dùng giọng mặc định cho dòng này. Kiểm tra "
               f"lại tên có gõ khớp với panel gán giọng không.")
        return default_voice

    if isinstance(entry, str):
        return entry or default_voice

    if isinstance(entry, dict):
        v = entry.get("voice", "")
        if v:
            return v
        if entry.get("ref_audio"):
            log_fn(f"[OmniVoice] ⚠ Nhân vật \"{speaker}\" chỉ gán ref_audio, "
                   f"nhưng OmniVoice server hiện chưa hỗ trợ ref_audio qua "
                   f"API /tts (chỉ chọn được giọng có sẵn trong voices/) — "
                   f"dùng giọng mặc định cho dòng này.")
        return default_voice

    return default_voice


def detect_speakers_omnivoice(srt_file):
    """Đọc file SRT, trả về danh sách tên nhân vật DUY NHẤT (theo thứ tự
    xuất hiện lần đầu) nhận diện được từ định dạng "Tên: lời thoại" (xem
    parse_speaker_line()) — dùng cho panel "🎭 Đa giọng theo nhân vật" trên
    UI để tự dựng sẵn danh sách nhân vật cần gán giọng, không phải gõ tay.

    Chỉ hỗ trợ ĐÚNG 1 định dạng "Tên: lời thoại" — khác với detect_speakers()
    của vieneu_engine (hỗ trợ thêm '[Tên]: text', 'Tên - text'...). Dòng
    không theo định dạng này sẽ không được tính là có nhân vật.

    Trả về [] nếu SRT không có dòng nào theo định dạng multi-speaker (không
    phải lỗi — nghĩa là file này chỉ cần 1 giọng duy nhất, dùng bình thường).
    """
    subs = pysrt.open(srt_file, encoding="utf-8")
    seen_order = []
    seen_set = set()

    for sub in subs:
        raw = sub.text.replace("\n", " ").strip()
        if not raw:
            continue
        speaker, _dialogue = parse_speaker_line(raw)
        if speaker and speaker not in seen_set:
            seen_set.add(speaker)
            seen_order.append(speaker)

    return seen_order


# ── Đoán giới tính theo tên (heuristic, KHÔNG chính xác 100%) ───────────
# Tiếng Việt không có cách đoán giới tính hoàn hảo bằng thuật toán — nhiều
# tên dùng chung cho cả nam/nữ (Anh, An, Bình, Ngọc, Minh, Xuân...). Đây
# CHỈ là gợi ý ban đầu để tự động tiền-chọn giọng, đỡ phải gán tay từ đầu;
# UI luôn cho sửa lại thủ công qua dropdown nếu đoán sai — xem
# _s3_omni_conv_build_rows() trong app.py.
_FEMALE_MIDDLE_MARKERS = {"thị"}
_MALE_MIDDLE_MARKERS = {"văn"}

# Từ chỉ giới tính CHUNG CHUNG (không phải tên riêng) — vd nhân vật đặt tên
# thẳng là "Nam"/"Nữ" (hay gặp làm placeholder trong kịch bản/SRT, ví dụ
# "Nam: ...", "Nữ: ...", "Giọng Nam 1: ...", "Nữ chính: ..."). Đây là tín
# hiệu ĐÁNG TIN CẬY GẦN NHƯ TUYỆT ĐỐI — kiểm tra ở MỌI token trong tên
# (không chỉ từ cuối), vì các từ này thường đứng kèm số/nhãn khác chứ
# không phải lúc nào cũng là từ cuối cùng (vd "Nam 1", "Giọng Nam").
_EXPLICIT_GENDER_WORDS_MALE = {"nam", "trai"}
_EXPLICIT_GENDER_WORDS_FEMALE = {"nữ", "gái"}

# Chữ đệm "Thị"/"Văn" là tín hiệu ĐÁNG TIN CẬY NHẤT trong tên tiếng Việt
# truyền thống — ưu tiên check trước. Sau đó mới thử tra "tên gọi" (từ
# cuối cùng trong tên đầy đủ, cũng là phần thường dùng để xưng hô) trong 2
# danh sách tên phổ biến bên dưới — danh sách này KHÔNG đầy đủ, chỉ phủ
# các tên thường gặp nhất, và có thể sai với tên hiếm/tên vùng miền khác.
#
# LƯU Ý: "nam" cũng xuất hiện trong _MALE_GIVEN_NAMES bên dưới (trùng với
# _EXPLICIT_GENDER_WORDS_MALE) — giữ cả 2 chỗ không sao vì logic đoán check
# _EXPLICIT_GENDER_WORDS_* trước tiên rồi mới tới given-names, không xung
# đột kết quả.
_MALE_GIVEN_NAMES = {
    "nam", "hùng", "dũng", "cường", "tuấn", "sơn", "long", "hải", "đức",
    "thắng", "phong", "khang", "quân", "kiên", "vũ", "huy", "đạt", "tùng",
    "việt", "hoàng", "khoa", "đông", "bảo", "duy", "hiếu", "phúc", "thành",
    "trung", "toàn", "vinh", "quang", "hưng", "khánh", "đăng", "nghĩa",
    "trường", "thịnh", "phát", "tài", "cảnh", "luân", "tân", "hòa",
    "chiến", "bằng", "hào", "giang", "kỳ", "lâm", "phú", "tiến", "vương",
}
_FEMALE_GIVEN_NAMES = {
    "hoa", "lan", "hương", "linh", "trang", "thảo", "nga", "nhung", "mai",
    "thủy", "hằng", "yến", "vy", "chi", "trinh", "my", "kiều", "dung",
    "phương", "huyền", "thu", "hạnh", "loan", "nhi", "quyên", "tuyết",
    "ly", "nguyệt", "vân", "hiền", "liên", "oanh", "diễm", "uyên", "thư",
    "trâm", "ngân", "quỳnh", "tâm", "duyên", "hồng", "thắm", "xoan", "hà",
}


def guess_gender_from_name(name):
    """Đoán giới tính (heuristic, KHÔNG chính xác 100%) từ 1 tên tiếng
    Việt. Trả về "male", "female", hoặc None (không đoán được — tên
    không nằm trong danh sách/không có chữ đệm rõ giới tính, hoặc là tên
    dùng chung cho cả 2 giới).

    CHỈ dùng làm gợi ý tự động tiền-chọn giọng trên UI — LUÔN cho sửa tay
    nếu đoán sai."""
    if not name:
        return None

    tokens = name.strip().lower().split()
    if not tokens:
        return None

    # Ưu tiên cao nhất: từ chỉ giới tính CHUNG CHUNG xuất hiện ở BẤT KỲ
    # đâu trong tên (vd nhân vật đặt thẳng tên "Nam"/"Nữ"/"Nam 1"/"Giọng
    # Nữ chính") — đây gần như chắc chắn đúng, kiểm tra trước cả chữ đệm
    # Thị/Văn lẫn danh sách tên riêng bên dưới.
    for t in tokens:
        if t in _EXPLICIT_GENDER_WORDS_MALE:
            return "male"
        if t in _EXPLICIT_GENDER_WORDS_FEMALE:
            return "female"

    for t in tokens:
        if t in _FEMALE_MIDDLE_MARKERS:
            return "female"
        if t in _MALE_MIDDLE_MARKERS:
            return "male"

    last = tokens[-1]
    if last in _MALE_GIVEN_NAMES:
        return "male"
    if last in _FEMALE_GIVEN_NAMES:
        return "female"

    return None


def _fit_audio_to_slot(wav_path, slot_ms, max_speed_ratio, log_fn, line_no):
    """Nếu audio tại `wav_path` DÀI HƠN khung thời gian gốc `slot_ms` của
    dòng SRT đó, tăng tốc (time-stretch, giữ nguyên cao độ) để vừa khít,
    GIỚI HẠN tối đa `max_speed_ratio` để tránh giọng bị méo/khó nghe khi
    tăng tốc quá nhiều. Ghi đè lại `wav_path` với bản đã tăng tốc (nếu có
    áp dụng). Không làm gì nếu audio đã vừa/ngắn hơn khung, hoặc slot_ms
    không hợp lệ (<=0, dòng có thời lượng 0 trong SRT gốc)."""
    if slot_ms <= 0:
        return

    try:
        audio = AudioSegment.from_wav(wav_path)
    except Exception as e:
        log_fn(f"[OmniVoice] ⚠ Dòng {line_no}: không đọc được audio để "
               f"kiểm tra khung thời gian ({e}) — bỏ qua bước tăng tốc.")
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
        log_fn(f"[OmniVoice] ⚠ Dòng {line_no}: lỗi tăng tốc audio ({e}) — "
               f"giữ nguyên bản gốc, có thể lấn sang dòng kế tiếp.")
        return

    if ratio > max_speed_ratio:
        log_fn(f"[OmniVoice] ⚠ Dòng {line_no}: audio dài {audio_ms/1000:.1f}s "
               f"nhưng khung SRT chỉ {slot_ms/1000:.1f}s (cần tăng tốc "
               f"{ratio:.2f}x) — đã giới hạn ở {max_speed_ratio:.2f}x để giữ "
               f"giọng còn nghe rõ, audio vẫn có thể lấn nhẹ sang dòng kế "
               f"tiếp. Cân nhắc rút ngắn câu hoặc nới khung thời gian dòng "
               f"này trong SRT gốc.")
    else:
        log_fn(f"[OmniVoice] ⏩ Dòng {line_no}: tăng tốc {applied_ratio:.2f}x "
               f"để khớp khung thời gian ({audio_ms/1000:.1f}s → "
               f"{slot_ms/1000:.1f}s).")


def tts_omnivoice(srt_file, output_audio, voice="",
                  url=DEFAULT_OMNIVOICE_URL,
                  api_key="", speed=1.0,
                  log_fn=print, cancel_fn=None,
                  sequential=False, gap_ms=300,
                  keep_segments=False, segments_dir=None,
                  progress_fn=None, speaker_map=None,
                  fit_to_timing=False, max_speed_ratio=2.0):
    """
    sequential=False (mặc định): định vị mỗi đoạn theo đúng timestamp trong
        SRT — dùng cho lồng tiếng cần khớp video/phụ đề gốc. Nếu SRT có
        khoảng lặng thật giữa các câu (do timing gốc), audio output sẽ giữ
        nguyên khoảng lặng đó — đây là hành vi ĐÚNG cho use case này.
    sequential=True: bỏ qua timestamp trong SRT, ghép audio các đoạn NỐI
        TIẾP liên tục theo đúng độ dài thật của từng đoạn, chỉ chèn 1
        khoảng lặng cố định `gap_ms` giữa các câu. Dùng cho Đọc Story (văn
        bản dài, không cần khớp video) — timestamp trong SRT tạm ở đây chỉ
        là ƯỚC LƯỢNG (len(text)/12 ký tự/giây) nên không phản ánh đúng độ
        dài audio thật, dùng position=start kiểu cũ sẽ tạo khoảng trống lớn
        mỗi khi audio thật ngắn hơn ước lượng.
    keep_segments=False (mặc định): giữ hành vi cũ — audio từng dòng chỉ là
        file tạm, bị xoá sau khi ghép xong file tổng.
    keep_segments=True: LƯU VĨNH VIỄN audio từng dòng (không xoá), đồng
        thời VẪN tự ghép ra file audio tổng như bình thường. Hữu ích để
        nghe/debug xem dòng nào bị lỗi (thiếu chữ, dính transcript...) mà
        không cần tạo lại từ đầu.
    segments_dir=None: thư mục lưu audio từng dòng khi keep_segments=True.
        Mặc định (None) -> tự tạo thư mục "<output_audio không đuôi>_segments/"
        ngay cạnh file output.
    progress_fn=None: callback nhận 1 số thực 0.0-1.0, gọi sau mỗi dòng SRT
        xử lý xong (không tính các dòng rỗng bị bỏ qua) — dùng để cập nhật
        thanh tiến trình trên UI theo đúng % số câu đã đọc xong, thay vì
        đứng yên tới khi xong hẳn mới nhảy 100%. Tham số này TÙY CHỌN, giữ
        mặc định None để không phá vỡ chỗ gọi cũ chưa truyền progress_fn.
    speaker_map=None: dict {"Tên nhân vật": {"voice": "voice_id"}} (hoặc
        giá trị là chuỗi voice_id trực tiếp) để TỰ ĐỘNG đổi giọng theo từng
        dòng, nếu dòng SRT viết theo định dạng "Tên nhân vật: lời thoại"
        (xem parse_speaker_line()). Dòng KHÔNG theo định dạng này, hoặc
        tên không khớp entry nào trong speaker_map, sẽ dùng `voice` mặc
        định của cả hàm. Để trống/None -> giữ hành vi cũ, mọi dòng cùng 1
        giọng `voice`, không parse tên nhân vật gì cả (an toàn ngược, các
        chỗ gọi cũ không cần sửa gì thêm).
    fit_to_timing=False (mặc định): CHỈ áp dụng khi sequential=False (khớp
        video/phụ đề gốc). True -> nếu audio 1 dòng sinh ra DÀI HƠN khung
        thời gian (end-start) của đúng dòng đó trong SRT, tự tăng tốc
        (time-stretch, không đổi cao độ giọng) để vừa khít khung, tránh
        audio dòng này ĐÈ CHỒNG lên dòng kế tiếp khi ghép (hành vi CŨ: chỉ
        overlay tại đúng mốc start, không co giãn gì cả -> lấn tiếng nếu
        audio dài hơn khung). Mặc định False để giữ nguyên hành vi cũ cho
        chỗ gọi hàm chưa truyền tham số này.
    max_speed_ratio=2.0: giới hạn tăng tốc tối đa khi fit_to_timing=True —
        vượt ngưỡng này giọng đọc dễ bị méo/khó nghe, nên CHỈ tăng tốc tới
        mức này rồi dừng (audio vẫn có thể hơi lấn dòng kế tiếp nếu khung
        quá ngắn so với câu quá dài — sẽ log cảnh báo kèm gợi ý rút ngắn
        câu hoặc nới khung thời gian trong SRT gốc).
    """

    if not is_omnivoice_running(url):
        raise RuntimeError("OmniVoice server unavailable")

    if keep_segments and not segments_dir:
        segments_dir = os.path.splitext(output_audio)[0] + "_segments"
    if keep_segments:
        os.makedirs(segments_dir, exist_ok=True)
        log_fn(f"[OmniVoice] Lưu audio từng dòng vào: {segments_dir}")

    if speaker_map:
        log_fn(f"[OmniVoice] Đa giọng theo nhân vật: {', '.join(speaker_map.keys())}")

    subs = pysrt.open(srt_file, encoding="utf-8")
    total = len(subs)
    # Số dòng THỰC SỰ có nội dung (bỏ dòng trống) — dùng làm mẫu số cho %
    # tiến trình, để thanh progress chạm đúng 100% khi xong dòng cuối cùng
    # có nội dung, thay vì dừng ở vài % dưới 100 nếu SRT có dòng trống xen kẽ.
    total_nonempty = sum(
        1 for s in subs if s.text.replace("\n", " ").strip()
    )
    if total_nonempty == 0:
        raise RuntimeError("File SRT không có dòng nào có nội dung để đọc")
    tmp = tempfile.mkdtemp(prefix="omni_")
    parts=[]
    done=0

    log_fn(f"[OmniVoice] Tổng {total} dòng cần đọc")

    try:
        for i, sub in enumerate(subs):
            if cancel_fn and cancel_fn():
                return None

            raw_text=sub.text.replace("\n"," ").strip()
            if not raw_text:
                continue

            # ── Tách "Tên nhân vật: lời thoại" nếu speaker_map được truyền
            # vào — CHỈ parse khi có speaker_map, để tránh cắt nhầm dấu ':'
            # trong câu thoại bình thường (giờ giấc, tỉ lệ...) ở use case
            # không multi-speaker. ──
            if speaker_map:
                speaker, text = parse_speaker_line(raw_text)
                line_voice = _resolve_voice_for_speaker(
                    speaker, speaker_map, voice, log_fn
                )
            else:
                speaker, text = None, raw_text
                line_voice = voice

            wav=_tts_segment(text,url,line_voice,speed,api_key,log_fn=log_fn)
            f=os.path.join(tmp,f"seg_{i:04d}.wav")
            open(f,"wb").write(wav)

            # ── Tăng tốc audio để khớp khung thời gian gốc của dòng SRT
            # này, nếu bật fit_to_timing. CHỈ áp dụng cho sequential=False
            # (khớp video/phụ đề gốc) — sequential=True (Đọc Story) đã bỏ
            # timestamp SRT từ đầu, không có "khung" nào để khớp vào. ──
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
                # Copy ngay (không chờ tới cuối) để nếu tiến trình bị hủy/lỗi
                # giữa chừng, các dòng đã xử lý xong vẫn được giữ lại. Tên
                # file có thêm tên nhân vật (nếu có) để dễ nhận biết khi
                # nghe lại nhiều giọng xen kẽ.
                seg_prefix = f"{i:04d}_{_safe_filename_part(speaker)}" if speaker else f"{i:04d}"
                seg_name = f"{seg_prefix}_{_safe_filename_part(text)}.wav"
                shutil.copy2(f, os.path.join(segments_dir, seg_name))

            start=(sub.start.hours*3600+sub.start.minutes*60+
                   sub.start.seconds)*1000+sub.start.milliseconds
            parts.append((start,f))

            # ── Báo tiến trình sau mỗi dòng xử lý xong. Dùng i+1 (số thứ
            # tự dòng trong SRT gốc) khi LOG để dễ tra lại đúng dòng đó
            # trong file SRT khi cần debug, nhưng dùng `done`/`total_nonempty`
            # (đếm riêng, bỏ dòng trống) khi tính % cho progress_fn. ──
            done += 1
            speaker_tag = f" [{speaker}→{line_voice or '(auto)'}]" if speaker_map else ""
            log_fn(f"[OmniVoice] 🎙 Xong dòng {i+1}/{total} "
                   f"({done}/{total_nonempty} câu có nội dung){speaker_tag}: {text[:40]}")
            if progress_fn:
                try:
                    progress_fn(done/total_nonempty)
                except Exception:
                    pass

        if sequential:
            # Ghép nối tiếp theo đúng độ dài audio thật, bỏ timestamp SRT.
            timeline=AudioSegment.silent(0)
            gap=AudioSegment.silent(gap_ms) if gap_ms > 0 else None
            for idx,(start,f) in enumerate(parts):
                audio=AudioSegment.from_wav(f)
                if idx>0 and gap is not None:
                    timeline += gap
                timeline += audio
        else:
            timeline=AudioSegment.silent(1)
            for start,f in parts:
                audio=AudioSegment.from_wav(f)
                if len(timeline)<start+len(audio):
                    timeline += AudioSegment.silent(start+len(audio)-len(timeline))
                timeline=timeline.overlay(audio,position=start)

        fmt=os.path.splitext(output_audio)[1].replace(".","") or "mp3"
        timeline.export(output_audio,format=fmt)
        return output_audio
    finally:
        shutil.rmtree(tmp,ignore_errors=True)


def cleanup_server(url=DEFAULT_OMNIVOICE_URL, api_key=""):
    """Gọi POST /cleanup trên OmniVoice server để xóa TOÀN BỘ cache audio
    (CACHE_DIR/*.wav) và segment từng chunk (SEGMENTS_DIR/<key>/...) đã lưu
    trên server. Đây là kho lưu trữ RIÊNG trên server — không liên quan gì
    tới thư mục "<file>_segments" tạo cục bộ khi keep_segments=True (xem
    cleanup_local_segments bên dưới).

    Trả về dict:
      - Thành công: {"cache_removed": int, "segments_removed": int, "jobs_cleared": int}
      - Server đang bận (còn job queued/processing): {"error": "..."}
    Có thể raise requests.exceptions.* nếu không kết nối được server —
    caller tự bắt nếu cần.
    """
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    r = requests.post(url.rstrip("/") + "/cleanup", headers=headers, timeout=30)

    if r.status_code == 409:
        return {"error": r.json().get("error", "Server đang bận, thử lại sau")}

    r.raise_for_status()
    return r.json()


def cleanup_local_segments(base_dir, recursive=False, log_fn=print):
    """Xóa các thư mục "<tên>_segments" được tts_omnivoice() tạo ra khi gọi
    với keep_segments=True — audio từng dòng được LƯU VĨNH VIỄN NGAY CẠNH
    file audio/video đã xuất (vd "baitap01_dubbed_segments/"), để debug
    nghe lại. Các thư mục này tích tụ dần theo từng lần export và không tự
    xóa — dùng hàm này để dọn thủ công khi cần.

    LƯU Ý: đây KHÔNG phải segment trên server (xem cleanup_server) — 2 kho
    lưu trữ hoàn toàn tách biệt, phải dọn riêng từng cái.

    base_dir: thư mục gốc để quét (thường là thư mục chứa các file đã xuất).
    recursive=False (mặc định): chỉ quét thư mục con TRỰC TIẾP trong
        base_dir — an toàn, nhanh.
    recursive=True: quét toàn bộ cây thư mục con (os.walk) — hữu ích nếu
        các file export nằm rải rác nhiều cấp thư mục con, nhưng có thể
        chậm nếu base_dir là thư mục dự án lớn.

    Trả về (count, removed_paths).
    """
    removed = []

    if not os.path.isdir(base_dir):
        log_fn(f"[OmniVoice] ⚠ Thư mục không tồn tại: {base_dir}")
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
                    log_fn(f"[OmniVoice] 🗑 Đã xóa {full}")
                except OSError as e:
                    log_fn(f"[OmniVoice] ⚠ Không xóa được {full}: {e}")
                dirs.remove(d)  # đã xóa -> không cần os.walk đi sâu vào nữa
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
                log_fn(f"[OmniVoice] 🗑 Đã xóa {full}")
            except OSError as e:
                log_fn(f"[OmniVoice] ⚠ Không xóa được {full}: {e}")

    return len(removed), removed
