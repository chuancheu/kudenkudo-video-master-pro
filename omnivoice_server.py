"""
OmniVoice Server v4 FAST
Optimized for RTX 3050 4GB

Features:
- Voice metadata preload cache
- FP16 CUDA optimization
- CUDA warmup
- Sentence chunking
- WAV cache
- Stable queue worker
- Progress tracking
- Manual cleanup (cache + segments)
- Compatible API:
  /health
  /status
  /voices
  /v1/voices
  /tts
  /job/<id>
  /download/<id>
  /segments/<key>            (liệt kê tên file từng đoạn đã sinh cho job)
  /segments/<key>/<fname>    (tải 1 đoạn cụ thể)
  /cleanup                   (POST — xóa toàn bộ cache + segment, thủ công)

Lưu ý: mỗi job /tts vừa lưu file audio TỔNG đã ghép vào cache (như cũ),
vừa lưu VĨNH VIỄN audio từng đoạn (chunk) riêng lẻ vào segments/<key>/ —
không xoá sau khi ghép xong, để debug/nghe lại từng đoạn khi cần.

Việc dọn cache + segment giờ có thể làm THỦ CÔNG qua POST /cleanup (ví dụ
từ nút bấm trên app.py) — server sẽ TỪ CHỐI nếu đang có job queued/processing
để tránh xóa file đang được job khác dùng dở.
"""

import os

# Tắt tải hub kernels (liger-kernels cần triton, không có trên Windows) —
# bắt buộc đặt TRƯỚC khi import transformers/omnivoice để áp dụng cho cả
# model chính và audio_tokenizer.
os.environ.setdefault("USE_HUB_KERNELS", "0")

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

print(f"[OmniVoice] SEGMENTS_DIR = {SEGMENTS_DIR}")


SAMPLE_RATE = 24000
MAX_TEXT = 500
DEBUG = False

DEVICE = "cuda"
DTYPE = "auto"

app = Flask(__name__)


_model = None
_model_lock = threading.Lock()
_tts_lock = threading.Lock()

_voice_cache = {}
_jobs = {}
_jobs_lock = threading.Lock()

task_queue = queue.Queue()


def log(*x):
    if DEBUG:
        print(*x)


def preload_voices():
    global _voice_cache

    # Build vào dict TẠM rồi mới gán lại _voice_cache 1 LẦN DUY NHẤT ở cuối
    # (thay vì xóa _voice_cache rồi populate dần) — vì gán lại tên biến là
    # thao tác atomic dưới GIL của Python, nên job khác đang đọc
    # _voice_cache.get(voice) trong lúc reload đang chạy (vd qua POST
    # /voices/reload) sẽ LUÔN thấy dict CŨ đầy đủ hoặc dict MỚI đầy đủ,
    # không bao giờ thấy trạng thái rỗng/dở dang ở giữa.
    new_cache = {}

    for f in os.listdir(VOICE_DIR):
        if not f.lower().endswith(".wav"):
            continue

        name = os.path.splitext(f)[0]
        audio = os.path.join(VOICE_DIR, f)
        txt = os.path.splitext(audio)[0] + ".txt"

        ref_text = ""

        if os.path.exists(txt):
            with open(txt, "r", encoding="utf8") as fp:
                ref_text = fp.read().strip()

        new_cache[name] = {
            "audio": audio,
            "text": ref_text
        }

    _voice_cache = new_cache

    print(
        "[OmniVoice] voices cached:",
        len(_voice_cache)
    )


def get_voices():
    return _voice_cache


def cache_key(text, voice, speed):
    raw = f"{text}|{voice}|{speed}"
    return hashlib.sha1(
        raw.encode("utf8")
    ).hexdigest()


def cache_path(k):
    return os.path.join(
        CACHE_DIR,
        k + ".wav"
    )


def split_text(text, size=55):
    parts = re.split(
        r'(?<=[.!?。！？\n])\s+',
        text
    )

    out = []
    buf = ""

    for p in parts:
        p = p.strip()
        if not p:
            continue
        is_q = buf.strip().endswith("?") or buf.strip().endswith("\n")
        if (len(buf) + len(p) < size) and not is_q:
            buf += (" " if buf else "") + p
        else:
            if buf.strip():
                out.append(buf.strip())
            buf = p

    if buf.strip():
        out.append(buf.strip())

    return out


def load_model():

    global _model

    with _model_lock:

        if _model is not None:
            return _model

        import torch
        from omnivoice import OmniVoice

        # DEVICE/DTYPE lấy từ cờ --device/--dtype (xem argparse ở cuối file) —
        # tôn trọng đúng lựa chọn của người dùng thay vì chỉ probe CUDA rồi tự
        # quyết, để --device cpu ép được CPU dù máy có GPU (debug/so sánh),
        # và --device cuda:1 chọn đúng GPU thứ 2 nếu máy có nhiều GPU.
        want_cuda = DEVICE.startswith("cuda")
        use_cuda = want_cuda and torch.cuda.is_available()

        if want_cuda and not use_cuda:
            print(
                "[OmniVoice] ⚠ Yêu cầu device="
                + DEVICE
                + " nhưng không phát hiện GPU CUDA khả dụng — "
                + "chạy CPU thay thế (sẽ CHẬM hơn nhiều)."
            )

        if use_cuda:
            device = DEVICE
            dtype = (
                torch.float32
                if DTYPE == "fp32"
                else torch.float16
            )

            torch.backends.cudnn.benchmark = True
            torch.backends.cuda.matmul.allow_tf32 = True
            torch.backends.cudnn.allow_tf32 = True

        else:
            device = "cpu"
            dtype = torch.float32

        print(
            "[OmniVoice]",
            device,
            dtype
        )

        _model = OmniVoice.from_pretrained(
            "k2-fsa/OmniVoice",
            device_map=device,
            dtype=dtype,
            use_kernels=False,
        )

        try:
            _model.generate(
                text="xin chao"
            )
        except Exception:
            pass

        print(
            "[OmniVoice] ready"
        )

        return _model


def normalize(audio):

    audio = np.asarray(
        audio,
        dtype=np.float32
    )

    if audio.size == 0:
        raise RuntimeError(
            "empty audio"
        )

    peak = np.max(
        np.abs(audio)
    )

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

        key = cache_key(
            text,
            voice,
            job["speed"]
        )

        out = cache_path(key)

        # Thư mục lưu VĨNH VIỄN từng đoạn (segment/chunk) đã sinh cho job
        # này — KHÔNG bị xoá sau khi ghép xong file tổng, để debug/nghe lại
        # từng đoạn riêng (vd đoạn nào bị lặp/cắt chữ) mà không cần tạo lại
        # từ đầu. Đặt tên theo `key` (không phải `jid`) để job khác gọi lại
        # CÙNG text/voice/speed (cache hit) vẫn map về đúng segment cũ.
        # Muốn dọn sạch cache + segment này, gọi POST /cleanup.
        job_seg_dir = os.path.join(SEGMENTS_DIR, key)

        if os.path.exists(out):
            job["file"] = out
            job["status"] = "done"
            job["progress"] = 100
            # Cache hit -> segment của lần sinh gốc (nếu có) vẫn còn nguyên
            # trên đĩa từ trước, chỉ cần liệt kê lại chứ không tạo mới.
            if os.path.isdir(job_seg_dir):
                job["segments"] = sorted(os.listdir(job_seg_dir))
                print(f"[OmniVoice] Cache HIT (key={key[:10]}...) — "
                      f"{len(job['segments'])} segment cũ tại {job_seg_dir}")
            else:
                job["segments"] = []
                print(f"[OmniVoice] Cache HIT (key={key[:10]}...) nhưng KHÔNG có "
                      f"segment cũ (audio này được cache TRƯỚC KHI bật tính năng lưu "
                      f"segment) — không có file segment nào để hiện. Muốn có segment, "
                      f"xoá file cache tương ứng ({out}) rồi tạo lại, hoặc đổi text/voice/"
                      f"speed để không bị trùng cache.")
            job["segments_dir"] = key
            return


        model = load_model()

        chunks = split_text(text)

        result_audio = []
        segment_files = []

        total = len(chunks)

        os.makedirs(job_seg_dir, exist_ok=True)

        with _tts_lock:

            import torch

            with torch.inference_mode():

                for i, chunk in enumerate(chunks):

                    job["progress"] = int(
                        30 + i / total * 50
                    )

                    if voice:

                        info = _voice_cache.get(
                            voice
                        )

                        if not info:
                            raise RuntimeError(
                                "Voice not found: " + voice
                            )

                        # Danh sách giọng (_voice_cache) chỉ được nạp ĐÚNG 1
                        # LẦN lúc server khởi động (preload_voices()), lưu
                        # sẵn đường dẫn file audio lúc đó. Nếu file trong
                        # voices/ bị xóa/đổi tên/di chuyển SAU KHI server đã
                        # chạy, đường dẫn cũ vẫn còn trong bộ nhớ -> lúc dùng
                        # mới phát hiện file không còn, gây lỗi khó hiểu
                        # "[Errno 2] No such file or directory: ...". Check
                        # trước và báo lỗi RÕ RÀNG + hướng dẫn khắc phục ngay,
                        # thay vì để lỗi Python gốc lọt ra job["message"].
                        if not os.path.isfile(info["audio"]):
                            raise RuntimeError(
                                f"File giọng \"{voice}\" không còn tồn tại trên "
                                f"đĩa: {info['audio']}. Danh sách giọng chỉ được "
                                f"nạp 1 LẦN lúc BẬT SERVER — nếu anh vừa xóa/đổi "
                                f"tên/di chuyển file trong thư mục voices/ SAU "
                                f"KHI server đã chạy, hãy TẮT RỒI BẬT LẠI server "
                                f"OmniVoice để nạp lại đúng danh sách hiện có, "
                                f"hoặc chọn giọng khác."
                            )

                        if "prompt" not in info:
                            try:
                                info["prompt"] = model.create_voice_clone_prompt(
                                    ref_audio=info["audio"],
                                    ref_text=info["text"]
                                )
                            except Exception:
                                info["prompt"] = None

                        gen_kwargs = {
                            "text": chunk,
                            "speed": job["speed"],
                            "num_step": job.get("num_step", 16),
                        }
                        if info.get("prompt") is not None:
                            gen_kwargs["voice_clone_prompt"] = info["prompt"]
                        else:
                            gen_kwargs["ref_audio"] = info["audio"]
                            gen_kwargs["ref_text"] = info["text"]

                        audio = model.generate(**gen_kwargs)

                    else:

                        audio = model.generate(
                            text=chunk,
                            speed=job["speed"],
                            num_step=job.get("num_step", 16)
                        )

                    if isinstance(audio, (list, tuple)):
                        audio = audio[0]

                    chunk_audio = np.asarray(
                        audio,
                        dtype=np.float32
                    )

                    result_audio.append(chunk_audio)

                    # ── Lưu riêng đoạn này ra đĩa NGAY (không chờ ghép xong
                    # toàn bộ) — nếu job lỗi/bị hủy giữa chừng, các đoạn đã
                    # sinh xong trước đó vẫn được giữ lại để debug. Normalize
                    # riêng từng đoạn để nghe được rõ (file tổng normalize
                    # chung theo peak của TOÀN BỘ audio đã ghép, có thể khiến
                    # từng đoạn nghe nhỏ/to khác nhau khi tách ra nghe riêng). ──
                    try:
                        seg_path = os.path.join(job_seg_dir, f"seg_{i:03d}.wav")
                        sf.write(seg_path, normalize(chunk_audio), SAMPLE_RATE)
                        segment_files.append(os.path.basename(seg_path))
                    except Exception as seg_err:
                        print("[OmniVoice] ⚠ Lỗi lưu segment", i, seg_err)


        audio = np.concatenate(
            result_audio
        )

        audio = normalize(audio)

        sf.write(
            out,
            audio,
            SAMPLE_RATE
        )

        # Segment của từng đoạn KHÔNG bị xoá ở đây — giữ vĩnh viễn trong
        # SEGMENTS_DIR/<key>/ dù file tổng đã ghép + cache xong, cho tới khi
        # gọi POST /cleanup thủ công.
        job["file"] = out
        job["progress"] = 100
        job["status"] = "done"
        job["segments"] = segment_files
        job["segments_dir"] = key

        print(f"[OmniVoice] ✔ Xong job {jid} — đã lưu {len(segment_files)}/{total} "
              f"segment vào {job_seg_dir}")


    except Exception as e:

        job["status"] = "error"
        job["message"] = str(e)
        job["progress"] = 0

        print(
            "[ERROR]",
            e
        )


def worker():

    print(
        "[Worker] started"
    )

    while True:

        job = task_queue.get()

        try:
            generate(job)

        finally:
            task_queue.task_done()


threading.Thread(
    target=worker,
    daemon=True
).start()


def _has_active_jobs():
    """True nếu còn job queued/processing — dùng để chặn /cleanup xóa nhầm
    file đang được job khác dùng dở."""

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
        "voices": len(_voice_cache)
    })


@app.route("/status")
def status():

    return jsonify({
        "jobs": len(_jobs),
        "voices": list(_voice_cache.keys())
    })


@app.route("/voices")
def voices():

    return jsonify(
        list(_voice_cache.keys())
    )


@app.route("/v1/voices")
def voices2():

    return jsonify(
        list(_voice_cache.keys())
    )


@app.route("/voices/reload", methods=["POST"])
def voices_reload():
    """Quét lại thư mục voices/ và nạp lại danh sách giọng — KHÔNG cần
    khởi động lại cả server (đỡ phải load lại model AI, mất thời gian).

    Dùng khi vừa thêm/xóa/đổi tên file .wav trong voices/ sau khi server
    đã chạy — trước đây phải TẮT/BẬT LẠI SERVER mới thấy thay đổi, vì
    preload_voices() chỉ chạy 1 lần lúc khởi động. Cũng khắc phục đúng lỗi
    "[Errno 2] No such file..." khi dùng giọng đã bị xóa/đổi tên mà server
    chưa biết."""

    before = len(_voice_cache)
    preload_voices()
    after = len(_voice_cache)

    return jsonify({
        "voices": list(_voice_cache.keys()),
        "count_before": before,
        "count_after": after
    })


@app.route("/tts", methods=["POST"])
def tts():

    data = request.json or {}

    text = str(
        data.get("text","")
    ).strip()

    if not text:
        return jsonify(
            {"error":"empty text"}
        ),400

    jid = str(
        uuid.uuid4()
    )

    job = {
        "id": jid,
        "text": text,
        "voice": data.get("voice",""),
        "speed": float(
            data.get("speed",1)
        ),
        "num_step": int(
            data.get("num_step") or data.get("steps") or os.getenv("OMNIVOICE_STEPS", 16)
        ),
        "status":"queued",
        "progress":0
    }

    _jobs[jid] = job

    task_queue.put(job)

    return jsonify({
        "job_id": jid
    })


@app.route("/job/<jid>")
def job(jid):

    return jsonify(
        _jobs.get(
            jid,
            {"error":"not found"}
        )
    )


@app.route("/segments/<key>")
def segments_list(key):
    """Liệt kê tên các file segment (chunk) đã lưu cho 1 job — `key` chính
    là cache_key (text|voice|speed) trả về trong job["segments_dir"]."""
    job_seg_dir = os.path.join(SEGMENTS_DIR, key)
    if not os.path.isdir(job_seg_dir):
        return jsonify({"error": "not found"}), 404
    return jsonify(sorted(os.listdir(job_seg_dir)))


@app.route("/segments/<key>/<fname>")
def segment_download(key, fname):
    job_seg_dir = os.path.join(SEGMENTS_DIR, key)
    path = os.path.join(job_seg_dir, fname)

    # An toàn: chặn path traversal — file phải nằm ĐÚNG trong thư mục
    # segment của job này, không được trỏ ra ngoài qua "../".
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

    return send_file(
        job["file"],
        mimetype="audio/wav"
    )


@app.route("/cleanup", methods=["POST"])
def cleanup():
    """Xóa TOÀN BỘ cache (CACHE_DIR/*.wav) và TOÀN BỘ segment
    (SEGMENTS_DIR/<key>/...) — gọi thủ công, ví dụ từ nút 'Dọn cache &
    segment' trên app.py. Từ chối (409) nếu đang có job queued/processing,
    để tránh xóa file mà job khác đang đọc/ghi dở.

    KHÔNG đụng tới OUTPUT_DIR (audio tổng của các job đã tải về máy khách
    thường đã được copy ra chỗ khác rồi, nhưng OUTPUT_DIR không nằm trong
    phạm vi "cache/segment" nên giữ nguyên cho an toàn)."""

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
            print("[OmniVoice] ⚠ Không xóa được cache", fpath, e)

    for key_dir in os.listdir(SEGMENTS_DIR):
        dir_path = os.path.join(SEGMENTS_DIR, key_dir)

        if not os.path.isdir(dir_path):
            continue

        try:
            shutil.rmtree(dir_path)
            segments_removed += 1
        except OSError as e:
            print("[OmniVoice] ⚠ Không xóa được segment dir", dir_path, e)

    # Dọn luôn _jobs đã done/error để giải phóng RAM — job đang chạy đã bị
    # chặn ở _has_active_jobs() nên chỉ còn job cũ done/error trong dict.
    with _jobs_lock:
        stale = [
            jid for jid, j in _jobs.items()
            if j.get("status") in ("done", "error")
        ]
        for jid in stale:
            del _jobs[jid]

    print(f"[OmniVoice] 🗑 Cleanup: xóa {cache_removed} cache, "
          f"{segments_removed} segment dir, {len(stale)} job cũ")

    return jsonify({
        "cache_removed": cache_removed,
        "segments_removed": segments_removed,
        "jobs_cleared": len(stale)
    })


if __name__ == "__main__":

    # ── Nhận cờ --host/--port/--device/--dtype từ tts_server_panel.py (hoặc
    # chạy tay từ terminal). TRƯỚC ĐÂY server bỏ qua hoàn toàn các cờ này —
    # dù panel UI có gửi --device cuda:0 --dtype auto, code vẫn chỉ dùng
    # DEVICE/DTYPE hardcode ở đầu file, "trùng hợp" khớp mặc định nên
    # tưởng đang hoạt động đúng. Giờ đã nối thật, đổi trên UI có tác dụng
    # thật (vd chọn --dtype fp32 để debug, hoặc --device cuda:1 nếu máy có
    # nhiều GPU). ──
    parser = argparse.ArgumentParser(description="OmniVoice TTS Server")
    parser.add_argument(
        "--host", default="0.0.0.0",
        help="Địa chỉ host để bind (mặc định 0.0.0.0)"
    )
    parser.add_argument(
        "--port", type=int, default=8090,
        help="Cổng lắng nghe (mặc định 8090)"
    )
    parser.add_argument(
        "--device", default=DEVICE,
        help="Thiết bị chạy model: 'cuda', 'cuda:0', 'cuda:1', hoặc 'cpu'. "
             "Mặc định 'cuda' — tự fallback CPU (kèm cảnh báo) nếu máy "
             "không có GPU CUDA khả dụng."
    )
    parser.add_argument(
        "--dtype", default=DTYPE, choices=["auto", "fp16", "fp32"],
        help="Độ chính xác tính toán: 'auto' (fp16 nếu chạy GPU, fp32 nếu "
             "CPU — khuyến nghị cho RTX 3050), 'fp16' ép fp16, 'fp32' ép "
             "fp32 (chính xác hơn, chậm hơn — dùng khi cần debug số liệu)."
    )
    args = parser.parse_args()

    DEVICE = args.device
    DTYPE = args.dtype

    print(
        f"[OmniVoice] Cấu hình khởi động: host={args.host} port={args.port} "
        f"device={DEVICE} dtype={DTYPE}"
    )

    preload_voices()

    load_model()

    app.run(
        host=args.host,
        port=args.port,
        threaded=True
    )
