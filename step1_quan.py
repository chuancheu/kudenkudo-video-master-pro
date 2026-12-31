"""
Bước 1 · STT tiếng Việt bằng QUAN-Transcribe (https://github.com/qnguyen3/QUAN-Transcribe).

QUAN chạy trong một venv RIÊNG (quan_env) vì cần transformers>=5.19, dễ xung đột
với VieNeu/OmniVoice. File này vừa là adapter (app.py import, không cần torch),
vừa là worker (chạy bằng python của quan_env).
"""
from __future__ import annotations
import os, sys, json, shutil, subprocess, tempfile, threading, queue

COMMIT = "88ddcd2130a3c355d081bc002439f29e5e849060"   # ghim: worker dùng API nội bộ asr._forward
PKG_URL = f"https://github.com/qnguyen3/quan-transcribe/archive/{COMMIT}.zip"
TORCH_CUDA_INDEX = "https://download.pytorch.org/whl/cu126"
ENV_DIR = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "KudenKudo", "quan_env")
_MARKER = os.path.join(ENV_DIR, "kuden_ready.txt")
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _env_python() -> str:
    sub = ("Scripts", "python.exe") if os.name == "nt" else ("bin", "python")
    return os.path.join(ENV_DIR, *sub)


def is_installed() -> bool:
    return os.path.exists(_env_python()) and os.path.exists(_MARKER)


def uninstall() -> None:
    """Xoá quan_env. Cache model trong ~/.cache/huggingface được giữ lại."""
    shutil.rmtree(ENV_DIR, ignore_errors=True)


def _worker_copy(tmp: str) -> str:
    """Copy worker ra thư mục tạm, tránh python ngoài nạp nhầm thư viện đóng gói cạnh file (PyInstaller)."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    src = os.path.join(base, "step1_quan.py")
    if not os.path.exists(src):
        raise RuntimeError('Thiếu step1_quan.py trong bản đóng gói (thêm --add-data "step1_quan.py;.")')
    return shutil.copy(src, os.path.join(tmp, "quan_worker.py"))


def _stream(cmd, log_fn, cancel_fn=None, hf_token="") -> list[str]:
    """Chạy lệnh, đẩy log từng dòng, cho phép huỷ. Trả về các dòng output."""
    env = dict(os.environ)
    if hf_token:
        env["HF_TOKEN"] = hf_token          # truyền qua env, không lộ trên dòng lệnh/log
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
                         text=True, encoding="utf-8", errors="replace", creationflags=_NO_WINDOW)
    q: queue.Queue = queue.Queue()

    def _read():
        for line in p.stdout:
            q.put(line.rstrip())
        q.put(None)

    threading.Thread(target=_read, daemon=True).start()
    lines = []
    while True:
        if cancel_fn and cancel_fn():
            p.kill(); p.wait()
            raise RuntimeError("Đã huỷ.")
        try:
            line = q.get(timeout=0.3)
        except queue.Empty:
            continue
        if line is None:
            break
        lines.append(line)
        if line.startswith("@@LOG "):
            log_fn(line[6:])
        elif cancel_fn is None and line:     # đang cài đặt: hiện cả log pip
            log_fn(line)
    if p.wait() != 0:
        tail = "\n".join(lines[-15:])
        if any(k in tail for k in ("gated", "GatedRepo", "401 Client", "403 Client")):
            raise RuntimeError(
                "Hugging Face từ chối tải google/embeddinggemma-2.\n"
                "1) Mở https://huggingface.co/google/embeddinggemma-2 và bấm chấp nhận điều khoản.\n"
                "2) Tạo token (quyền Read) rồi dán vào ô 'HF token' ở Bước 1.")
        raise RuntimeError(f"QUAN-Transcribe lỗi:\n{tail}")
    return lines


def install(base_python: str, log_fn=print, hf_token: str = "") -> None:
    """Tạo quan_env, cài torch + quan-transcribe, tải model."""
    if not base_python:
        raise RuntimeError("Không tìm thấy Python trên máy. Cài Python 3.10+ rồi thử lại.")
    if os.path.exists(_MARKER):
        os.remove(_MARKER)
    if not os.path.exists(_env_python()):
        log_fn(f"[QUAN] Tạo môi trường riêng: {ENV_DIR}")
        _stream([base_python, "-m", "venv", ENV_DIR], log_fn)
    pip = [_env_python(), "-m", "pip", "install", "--progress-bar", "off"]
    if shutil.which("nvidia-smi"):
        log_fn("[QUAN] Cài PyTorch CUDA (vài GB, chờ lâu)...")
        _stream(pip + ["torch", "--index-url", TORCH_CUDA_INDEX], log_fn)
    log_fn("[QUAN] Cài quan-transcribe...")
    _stream(pip + [PKG_URL], log_fn)
    log_fn("[QUAN] Tải model...")
    with tempfile.TemporaryDirectory() as tmp:
        _stream([_env_python(), "-I", "-X", "utf8", "-u", _worker_copy(tmp), "--download"],
                log_fn, hf_token=hf_token)
    with open(_MARKER, "w", encoding="utf-8") as f:
        f.write(COMMIT)


def run_quan_stt(video: str, out_srt: str, *, ffmpeg: str = "ffmpeg", preprocess_audio: bool = True,
                 max_words_per_line: int = 12, min_silence_ms: int = 500, speech_pad_ms: int = 200,
                 hf_token: str = "", log_fn=print, cancel_fn=lambda: False) -> str:
    """Video/audio tiếng Việt -> file SRT."""
    if not is_installed():
        raise RuntimeError("Chưa cài QUAN-Transcribe. Vào tab Models -> QUAN-Transcribe -> Tải về.")
    with tempfile.TemporaryDirectory() as tmp:
        wav = os.path.join(tmp, "audio.wav")
        cmd = [ffmpeg, "-y", "-i", video, "-vn", "-ac", "1", "-ar", "16000"]
        if preprocess_audio:
            cmd += ["-af", "highpass=f=80,loudnorm"]
        log_fn("[QUAN] Tách audio...")
        r = subprocess.run(cmd + [wav], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", creationflags=_NO_WINDOW)
        if r.returncode != 0:
            raise RuntimeError(f"FFmpeg lỗi: {r.stderr[-600:]}")
        result = os.path.join(tmp, "out.srt")
        _stream([_env_python(), "-I", "-X", "utf8", "-u", _worker_copy(tmp), wav, result,
                 str(max_words_per_line), str(min_silence_ms), str(speech_pad_ms)],
                log_fn, cancel_fn, hf_token)
        shutil.move(result, out_srt)
    return out_srt


# ── Phần dưới: thuần Python, dựng phụ đề từ output CTC ──────────────────────
FRAME_S = 0.04   # encoder: 25 frame/giây


def ctc_tokens(frame_ids: list[int], offset_s: float) -> list[tuple[int, float, float]]:
    """argmax từng frame -> [(unit_id, start, end)]; 0 = blank, 1 = unk."""
    out, i, n = [], 0, len(frame_ids)
    while i < n:
        j = i
        while j + 1 < n and frame_ids[j + 1] == frame_ids[i]:
            j += 1
        if frame_ids[i] >= 2:
            out.append((frame_ids[i], offset_s + i * FRAME_S, offset_s + (j + 1) * FRAME_S))
        i = j + 1
    return out


def group_lines(words, max_words: int, min_silence_ms: int, pad_ms: int, max_dur: float = 7.0):
    """[(word, start, end)] -> [[start, end, text]]: ngắt khi im lặng, đủ số từ hoặc quá dài."""
    lines, cur = [], []
    for w in words:
        if cur and (w[1] - cur[-1][2] >= min_silence_ms / 1000 or len(cur) >= max(1, max_words)
                    or w[2] - cur[0][1] > max_dur):
            lines.append(cur); cur = []
        cur.append(w)
    if cur:
        lines.append(cur)
    out = [[c[0][1], c[-1][2], " ".join(w[0] for w in c)] for c in lines]
    pad = pad_ms / 1000
    raw = [(s, e) for s, e, _ in out]
    for k, row in enumerate(out):          # đệm 2 đầu nhưng không chồng lên câu bên cạnh
        lo = (raw[k - 1][1] + raw[k][0]) / 2 if k else 0.0
        hi = (raw[k][1] + raw[k + 1][0]) / 2 if k + 1 < len(raw) else raw[k][1] + pad
        row[0], row[1] = max(lo, raw[k][0] - pad), min(hi, raw[k][1] + pad)
    return out


def to_srt(lines) -> str:
    def ts(t):
        ms = round(t * 1000)
        return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"
    return "".join(f"{i}\n{ts(s)} --> {ts(e)}\n{t}\n\n" for i, (s, e, t) in enumerate(lines, 1))


# ── Worker (chạy trong quan_env) ────────────────────────────────────────────
def _say(msg):
    print("@@LOG " + msg, flush=True)


def _worker(argv):
    import torch
    from quan_transcribe import QuanTranscribe
    from quan_transcribe.audio import load_audio, split_quiet

    if argv[0] == "--download":
        QuanTranscribe.from_pretrained(device="cpu")
        _say("[QUAN] Model đã sẵn sàng.")
        return
    wav_path, out_path = argv[0], argv[1]
    max_words, min_sil, pad = map(int, argv[2:5])
    device = "cuda" if torch.cuda.is_available() else "cpu"
    _say(f"[QUAN] Nạp model ({device})...")
    try:
        asr = QuanTranscribe.from_pretrained(device=device)
    except torch.cuda.OutOfMemoryError:
        _say("[QUAN] Hết VRAM, chuyển sang CPU.")
        asr = QuanTranscribe.from_pretrained(device="cpu")

    chunks = split_quiet(load_audio(wav_path), 30.0)
    words, offset = [], 0.0
    for k, chunk in enumerate(chunks, 1):
        try:
            logits, lens = asr._forward([chunk], False, None)
        except torch.cuda.OutOfMemoryError:
            _say("[QUAN] Hết VRAM, chuyển sang CPU.")
            asr.model.to("cpu"); asr.device = torch.device("cpu")
            torch.cuda.empty_cache()
            logits, lens = asr._forward([chunk], False, None)
        ids = logits[0, : int(lens[0])].argmax(-1).cpu().tolist()
        group, start, end = [], 0.0, 0.0

        def flush():
            text = asr.decode_units(group)
            if text:
                words.append((text, start, end))

        for unit, s, e in ctc_tokens(ids, offset):
            piece = asr.tokenizer.convert_ids_to_tokens(asr.gemma_ids[unit - 2])
            if group and piece.startswith("\u2581"):
                flush(); group = []
            if not group:
                start = s
            group.append(unit); end = e
        if group:
            flush()
        offset += len(chunk) / 16000
        _say(f"[QUAN] Nhận dạng {k}/{len(chunks)}")

    if not words:
        raise RuntimeError("Không nhận dạng được lời nói tiếng Việt nào.")
    lines = group_lines(words, max_words, min_sil, pad)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(to_srt(lines))
    _say(f"[QUAN] {len(lines)} dòng phụ đề.")


if __name__ == "__main__":
    _worker(sys.argv[1:])
