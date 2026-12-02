"""
XTTS Server — chạy XTTS-v2 (Coqui) hoặc viXTTS (fine-tune tiếng Việt cộng
đồng, cùng kiến trúc XTTS) qua thư viện `coqui-tts` (fork PyPI đang được
maintain, thay cho gói `TTS` gốc đã ngừng phát triển).

⚠️ QUAN TRỌNG VỀ TIẾNG VIỆT:
XTTS-v2 GỐC (model_name mặc định "tts_models/multilingual/multi-dataset/
xtts_v2") CHỈ hỗ trợ 17 ngôn ngữ — KHÔNG có tiếng Việt (en es fr de it pt
pl tr ru nl cs ar zh-cn ja hu ko hi). Muốn dùng tiếng Việt, PHẢI trỏ tới
checkpoint viXTTS (fine-tune cộng đồng, thêm "vi") qua --model-path +
--config-path, ví dụ:

  python xtts_server.py --model-path models/vixtts --config-path models/vixtts/config.json

Server tự kiểm tra và IN CẢNH BÁO RÕ lúc khởi động nếu "vi" không có trong
danh sách ngôn ngữ model đang tải — tránh trường hợp chạy nhầm model gốc
rồi thắc mắc sao giọng đọc tiếng Việt sai/lạ.

Kiến trúc bám sát omnivoice_server.py để dùng chung pattern với
omnivoice_engine.py / server_manager.py / tts_server_panel.py hiện có:
- Job queue async (queued -> processing -> done/error), poll qua /job/<id>.
- Cache theo hash(text|voice|speed|language) — CÓ gồm cả voice VÀ language
  trong key (bug từng gặp ở OmniVoice: quên "voice" trong cache key khiến
  audio bị cache nhầm giọng — ở đây đã tránh ngay từ đầu).
- Segment từng đoạn được lưu vĩnh viễn vào segments/<key>/ để debug.
- Endpoint tương thích: /health /voices /v1/voices /voices/reload /tts
  /job/<id> /download/<id> /segments/<key> /segments/<key>/<fname> /cleanup

Khác biệt so với OmniVoice:
- XTTS là model ĐA NGÔN NGỮ thật sự (cần truyền `language` mỗi request),
  OmniVoice không có khái niệm này.
- "Voice" ở đây là 1 file .wav mẫu giọng để clone (voice cloning qua
  speaker_wav) — KHÔNG cần file .txt ref_text đi kèm như OmniVoice
  (XTTS không cần transcript của mẫu giọng).
- Không có tham số --dtype riêng (thư viện coqui-tts không lộ tham số ép
  fp16/fp32 ở tầng TTS.api) — chỉ có --device.
"""

import os
import re
import time
import uuid
import queue
import shutil
import hashlib
import argparse
import threading

import numpy as np
import soundfile as sf
from flask import Flask, request, jsonify, send_file


BASE = os.path.dirname(os.path.abspath(__file__))

VOICE_DIR = os.path.join(BASE, "voices")
CACHE_DIR = os.path.join(BASE, "cache")
OUTPUT_DIR = os.path.join(BASE, "outputs")
SEGMENTS_DIR = os.path.join(BASE, "segments")

for d in [VOICE_DIR, CACHE_DIR, OUTPUT_DIR, SEGMENTS_DIR]:
    os.makedirs(d, exist_ok=True)

print(f"[XTTS] SEGMENTS_DIR = {SEGMENTS_DIR}")


# Model mặc định — XTTS-v2 GỐC, KHÔNG có tiếng Việt (xem cảnh báo ở đầu file).
# Muốn tiếng Việt: chạy với --model-path/--config-path trỏ tới viXTTS.
DEFAULT_MODEL_NAME = "tts_models/multilingual/multi-dataset/xtts_v2"

# Kích thước chunk khi chia câu dài — XTTS khuyến nghị giữ input ngắn
# (~200-250 ký tự/lần synth) để tránh giảm chất lượng/ổn định, đặc biệt
# với ngôn ngữ ít dữ liệu train như tiếng Việt (viXTTS README có ghi nhận
# câu quá ngắn <10 từ dễ ra kết quả bất thường — chunk vẫn nên ưu tiên cắt
# theo dấu câu, không cắt giữa câu).
CHUNK_SIZE = 220
MAX_TEXT = 2000  # giới hạn an toàn tổng độ dài 1 request /tts
DEBUG = False

DEVICE = "cuda"
MODEL_NAME = DEFAULT_MODEL_NAME
MODEL_PATH = ""
CONFIG_PATH = ""

app = Flask(__name__)


_model = None
_model_lock = threading.Lock()
_tts_lock = threading.Lock()
_sample_rate = 24000  # cập nhật động sau khi load model (xem load_model())
_model_languages = []  # cập nhật động sau khi load model

_voice_cache = {}
_jobs = {}
_jobs_lock = threading.Lock()

task_queue = queue.Queue()


def log(*x):
    if DEBUG:
        print(*x)


def preload_voices():
    """Quét VOICE_DIR, nạp danh sách file .wav mẫu giọng (dùng để clone
    qua speaker_wav). Khác OmniVoice: XTTS KHÔNG cần file .txt ref_text đi
    kèm — chỉ cần đúng 1 file audio mẫu giọng sạch, dài 6-10 giây là đủ."""
    global _voice_cache

    new_cache = {}
    for f in os.listdir(VOICE_DIR):
        if not f.lower().endswith(".wav"):
            continue
        name = os.path.splitext(f)[0]
        new_cache[name] = {"audio": os.path.join(VOICE_DIR, f)}

    _voice_cache = new_cache
    print("[XTTS] voices cached:", len(_voice_cache))


def get_voices():
    return _voice_cache


def cache_key(text, voice, speed, language):
    """QUAN TRỌNG: key PHẢI gồm cả voice VÀ language — thiếu 1 trong 2 sẽ
    gây bug y hệt lỗi từng gặp ở OmniVoice (audio bị cache/trả nhầm giọng
    hoặc nhầm ngôn ngữ cho cùng 1 đoạn text)."""
    raw = f"{text}|{voice}|{speed}|{language}"
    return hashlib.sha1(raw.encode("utf8")).hexdigest()


def cache_path(k):
    return os.path.join(CACHE_DIR, k + ".wav")


def split_text(text, size=CHUNK_SIZE):
    """Chia text dài thành các câu/chunk nhỏ hơn `size` ký tự, ưu tiên cắt
    tại dấu câu (. ! ? tiếng Việt/Latin và。！？ full-width) — giữ nguyên
    logic đã dùng ở omnivoice_server.py để 2 engine nhất quán."""
    parts = re.split(r'(?<=[.!?。！？])\s+', text)

    out = []
    buf = ""
    for p in parts:
        if len(buf) + len(p) < size:
            buf += " " + p
        else:
            if buf.strip():
                out.append(buf.strip())
            buf = p
    if buf.strip():
        out.append(buf.strip())

    return out


def load_model():
    global _model, _sample_rate, _model_languages

    with _model_lock:
        if _model is not None:
            return _model

        import torch
        from TTS.api import TTS

        want_cuda = DEVICE.startswith("cuda")
        use_cuda = want_cuda and torch.cuda.is_available()

        if want_cuda and not use_cuda:
            print(f"[XTTS] ⚠ Yêu cầu device={DEVICE} nhưng không phát hiện GPU "
                  f"CUDA khả dụng — chạy CPU thay thế (sẽ CHẬM hơn nhiều).")

        device = DEVICE if use_cuda else "cpu"
        print(f"[XTTS] device={device} model_name={MODEL_NAME or '(custom checkpoint)'}"
              f"{' model_path=' + MODEL_PATH if MODEL_PATH else ''}")

        if MODEL_PATH:
            # Checkpoint tuỳ chỉnh (vd viXTTS) — cần cả model_path VÀ config_path.
            if not CONFIG_PATH:
                raise RuntimeError(
                    "Đã truyền --model-path nhưng thiếu --config-path — "
                    "checkpoint XTTS cần cả model.pth VÀ config.json đi kèm."
                )
            m = TTS(model_path=MODEL_PATH, config_path=CONFIG_PATH)
        else:
            m = TTS(model_name=MODEL_NAME)

        m = m.to(device)
        _model = m

        # Lấy sample rate THẬT của model đang tải (24kHz là mặc định XTTS,
        # nhưng đọc động để an toàn nếu checkpoint tuỳ chỉnh khác đi).
        try:
            _sample_rate = int(_model.synthesizer.output_sample_rate)
        except Exception:
            _sample_rate = 24000

        try:
            _model_languages = list(_model.languages or [])
        except Exception:
            _model_languages = []

        print(f"[XTTS] ready — sample_rate={_sample_rate} languages={_model_languages}")

        # ── Cảnh báo RÕ RÀNG nếu model đang tải KHÔNG hỗ trợ tiếng Việt.
        # Đây là lỗi rất dễ mắc (chạy nhầm model gốc thay vì viXTTS) và im
        # lặng chạy sai ngôn ngữ sẽ khó phát hiện hơn nhiều so với cảnh báo
        # to ngay từ lúc khởi động. ──
        if _model_languages and "vi" not in _model_languages:
            print("=" * 70)
            print("[XTTS] ⚠⚠⚠ MODEL ĐANG TẢI KHÔNG HỖ TRỢ TIẾNG VIỆT ⚠⚠⚠")
            print(f"[XTTS] Ngôn ngữ hỗ trợ: {_model_languages}")
            print("[XTTS] XTTS-v2 gốc KHÔNG có tiếng Việt. Muốn tiếng Việt, "
                  "hãy chạy lại server với checkpoint viXTTS:")
            print("[XTTS]   python xtts_server.py --model-path <dir_vixtts> "
                  "--config-path <dir_vixtts>/config.json")
            print("=" * 70)

        return _model


def normalize(audio):
    audio = np.asarray(audio, dtype=np.float32)
    if audio.size == 0:
        raise RuntimeError("empty audio")
    peak = np.max(np.abs(audio))
    if peak > 0:
        audio = audio / peak * 0.95
    return audio


def generate(job):
    jid = job["id"]

    try:
        job["status"] = "processing"
        job["progress"] = 5

        text = job["text"]
        voice = job["voice"]
        language = job["language"]

        key = cache_key(text, voice, job["speed"], language)
        out = cache_path(key)
        job_seg_dir = os.path.join(SEGMENTS_DIR, key)

        if os.path.exists(out):
            job["file"] = out
            job["status"] = "done"
            job["progress"] = 100
            if os.path.isdir(job_seg_dir):
                job["segments"] = sorted(os.listdir(job_seg_dir))
                print(f"[XTTS] Cache HIT (key={key[:10]}...) — "
                      f"{len(job['segments'])} segment cũ tại {job_seg_dir}")
            else:
                job["segments"] = []
            job["segments_dir"] = key
            return

        model = load_model()

        ref_audio = None
        if voice:
            info = _voice_cache.get(voice)
            if not info:
                raise RuntimeError("Voice not found: " + voice)
            if not os.path.isfile(info["audio"]):
                raise RuntimeError(
                    f"File giọng \"{voice}\" không còn tồn tại trên đĩa: "
                    f"{info['audio']}. Danh sách giọng chỉ được nạp 1 LẦN "
                    f"lúc BẬT SERVER — nếu vừa xóa/đổi tên/di chuyển file "
                    f"trong thư mục voices/ SAU KHI server đã chạy, hãy TẮT "
                    f"RỒI BẬT LẠI server XTTS để nạp lại danh sách hiện có, "
                    f"hoặc chọn giọng khác."
                )
            ref_audio = info["audio"]
        else:
            # XTTS-v2/viXTTS đều yêu cầu voice cloning qua speaker_wav —
            # KHÔNG có "giọng mặc định" build-in như 1 số model TTS khác.
            raise RuntimeError(
                "XTTS cần chọn 1 giọng mẫu (voice) để clone — chưa có "
                "'voice' mặc định built-in. Thêm 1 file .wav mẫu giọng vào "
                "thư mục voices/ rồi chọn lại."
            )

        chunks = split_text(text)
        result_audio = []
        segment_files = []
        total = len(chunks)

        os.makedirs(job_seg_dir, exist_ok=True)

        with _tts_lock:
            for i, chunk in enumerate(chunks):
                job["progress"] = int(30 + i / max(total, 1) * 50)

                wav = model.tts(text=chunk, speaker_wav=ref_audio, language=language)
                chunk_audio = np.asarray(wav, dtype=np.float32)
                result_audio.append(chunk_audio)

                try:
                    seg_path = os.path.join(job_seg_dir, f"seg_{i:03d}.wav")
                    sf.write(seg_path, normalize(chunk_audio), _sample_rate)
                    segment_files.append(os.path.basename(seg_path))
                except Exception as seg_err:
                    print("[XTTS] ⚠ Lỗi lưu segment", i, seg_err)

        audio = np.concatenate(result_audio) if result_audio else np.zeros(1, dtype=np.float32)
        audio = normalize(audio)
        sf.write(out, audio, _sample_rate)

        job["file"] = out
        job["progress"] = 100
        job["status"] = "done"
        job["segments"] = segment_files
        job["segments_dir"] = key

        print(f"[XTTS] ✔ Xong job {jid} — đã lưu {len(segment_files)}/{total} "
              f"segment vào {job_seg_dir}")

    except Exception as e:
        job["status"] = "error"
        job["message"] = str(e)
        job["progress"] = 0
        print("[ERROR]", e)


def worker():
    print("[Worker] started")
    while True:
        job = task_queue.get()
        try:
            generate(job)
        finally:
            task_queue.task_done()


threading.Thread(target=worker, daemon=True).start()


def _has_active_jobs():
    if not task_queue.empty():
        return True
    with _jobs_lock:
        for j in _jobs.values():
            if j.get("status") in ("queued", "processing"):
                return True
    return False


@app.route("/health")
def health():
    return jsonify({
        "status": "ok",
        "model_loaded": _model is not None,
        "voices": len(_voice_cache),
        "languages": _model_languages,
        "vietnamese_supported": "vi" in _model_languages,
    })


@app.route("/status")
def status():
    return jsonify({
        "jobs": len(_jobs),
        "voices": list(_voice_cache.keys()),
        "languages": _model_languages,
    })


@app.route("/voices")
def voices():
    return jsonify(list(_voice_cache.keys()))


@app.route("/v1/voices")
def voices2():
    return jsonify(list(_voice_cache.keys()))


@app.route("/voices/reload", methods=["POST"])
def voices_reload():
    before = len(_voice_cache)
    preload_voices()
    after = len(_voice_cache)
    return jsonify({
        "voices": list(_voice_cache.keys()),
        "count_before": before,
        "count_after": after,
    })


@app.route("/tts", methods=["POST"])
def tts():
    data = request.json or {}

    text = str(data.get("text", "")).strip()
    if not text:
        return jsonify({"error": "empty text"}), 400
    if len(text) > MAX_TEXT:
        return jsonify({"error": f"text quá dài (>{MAX_TEXT} ký tự) — hãy chia nhỏ trước khi gửi"}), 400

    jid = str(uuid.uuid4())
    job = {
        "id": jid,
        "text": text,
        "voice": data.get("voice", ""),
        "speed": float(data.get("speed", 1)),
        # Mặc định "vi" vì tool này chủ yếu dùng cho nội dung tiếng Việt —
        # nhưng model phải là viXTTS mới thực sự hiểu tiếng Việt (xem cảnh
        # báo lúc khởi động ở load_model()). Truyền "language" khác nếu cần
        # lồng tiếng ngôn ngữ khác.
        "language": str(data.get("language", "vi")),
        "status": "queued",
        "progress": 0,
    }
    _jobs[jid] = job
    task_queue.put(job)

    return jsonify({"job_id": jid})


@app.route("/job/<jid>")
def job(jid):
    return jsonify(_jobs.get(jid, {"error": "not found"}))


@app.route("/segments/<key>")
def segments_list(key):
    job_seg_dir = os.path.join(SEGMENTS_DIR, key)
    if not os.path.isdir(job_seg_dir):
        return jsonify({"error": "not found"}), 404
    return jsonify(sorted(os.listdir(job_seg_dir)))


@app.route("/segments/<key>/<fname>")
def segment_download(key, fname):
    job_seg_dir = os.path.join(SEGMENTS_DIR, key)
    path = os.path.join(job_seg_dir, fname)

    if not os.path.abspath(path).startswith(os.path.abspath(job_seg_dir) + os.sep):
        return jsonify({"error": "invalid path"}), 400
    if not os.path.exists(path):
        return jsonify({"error": "not found"}), 404

    return send_file(path, mimetype="audio/wav")


@app.route("/download/<jid>")
def download(jid):
    job = _jobs.get(jid)
    if not job or job.get("status") != "done":
        return jsonify(job or {})
    return send_file(job["file"], mimetype="audio/wav")


@app.route("/cleanup", methods=["POST"])
def cleanup():
    if _has_active_jobs():
        return jsonify({
            "error": "Server đang có job đang xử lý/chờ xử lý — thử lại sau khi job xong"
        }), 409

    cache_removed = 0
    segments_removed = 0

    for fname in os.listdir(CACHE_DIR):
        if not fname.lower().endswith(".wav"):
            continue
        fpath = os.path.join(CACHE_DIR, fname)
        try:
            os.remove(fpath)
            cache_removed += 1
        except OSError as e:
            print("[XTTS] ⚠ Không xóa được cache", fpath, e)

    for key_dir in os.listdir(SEGMENTS_DIR):
        dir_path = os.path.join(SEGMENTS_DIR, key_dir)
        if not os.path.isdir(dir_path):
            continue
        try:
            shutil.rmtree(dir_path)
            segments_removed += 1
        except OSError as e:
            print("[XTTS] ⚠ Không xóa được segment dir", dir_path, e)

    with _jobs_lock:
        stale = [jid for jid, j in _jobs.items() if j.get("status") in ("done", "error")]
        for jid in stale:
            del _jobs[jid]

    print(f"[XTTS] 🗑 Cleanup: xóa {cache_removed} cache, "
          f"{segments_removed} segment dir, {len(stale)} job cũ")

    return jsonify({
        "cache_removed": cache_removed,
        "segments_removed": segments_removed,
        "jobs_cleared": len(stale),
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="XTTS-v2 / viXTTS TTS Server")
    parser.add_argument("--host", default="0.0.0.0", help="Địa chỉ host để bind (mặc định 0.0.0.0)")
    # PORT 8091 — KHÔNG trùng OmniVoice (8090) hay VietTTS cũ (8080, đã gỡ).
    # Nếu chạy nhiều server TTS cùng lúc, giữ đúng port riêng cho từng cái,
    # tránh lặp lại đúng bug OmniVoice/VietTTS từng gặp (gọi nhầm port ->
    # request bị route sang server khác, server đó lặng lẽ dùng giọng mặc
    # định của NÓ, không báo lỗi gì).
    parser.add_argument("--port", type=int, default=8091, help="Cổng lắng nghe (mặc định 8091)")
    parser.add_argument("--device", default=DEVICE,
                         help="Thiết bị chạy model: 'cuda', 'cuda:0', 'cuda:1', hoặc 'cpu'. "
                              "Mặc định 'cuda' — tự fallback CPU (kèm cảnh báo) nếu máy không "
                              "có GPU CUDA khả dụng.")
    parser.add_argument("--model-name", default=DEFAULT_MODEL_NAME,
                         help="Tên model tải từ Coqui model hub (mặc định XTTS-v2 GỐC — "
                              "KHÔNG có tiếng Việt). Bỏ qua nếu dùng --model-path.")
    parser.add_argument("--model-path", default="",
                         help="Đường dẫn thư mục checkpoint tuỳ chỉnh (vd viXTTS) — PHẢI đi "
                              "kèm --config-path. Ưu tiên hơn --model-name nếu cả 2 cùng truyền.")
    parser.add_argument("--config-path", default="",
                         help="Đường dẫn config.json đi kèm --model-path.")
    args = parser.parse_args()

    DEVICE = args.device
    MODEL_NAME = args.model_name
    MODEL_PATH = args.model_path
    CONFIG_PATH = args.config_path

    print(f"[XTTS] Cấu hình khởi động: host={args.host} port={args.port} device={DEVICE} "
          f"model_name={MODEL_NAME} model_path={MODEL_PATH or '(none)'} "
          f"config_path={CONFIG_PATH or '(none)'}")

    preload_voices()
    load_model()

    app.run(host=args.host, port=args.port, threaded=True)
