"""
step1_stt.py — Bước 1: Whisper STT

Cache model vào thư mục models/ trong cùng thư mục tool.
Sau lần tải đầu tiên, chạy hoàn toàn OFFLINE — không verify internet.

CLI:
  python step1_stt.py video.mp4
  python step1_stt.py video.mp4 -m small -l zh
  python step1_stt.py video.mp4 -o out.srt --model medium
"""
from __future__ import annotations
import os, sys

# Patch tương thích PyAV >= 19.0.0 với faster-whisper (sửa lỗi 'metadata_errors')
try:
    import av
    _orig_av_open = av.open
    def _safe_av_open(*args, **kwargs):
        if "metadata_errors" in kwargs:
            try:
                return _orig_av_open(*args, **kwargs)
            except TypeError:
                kwargs.pop("metadata_errors", None)
                return _orig_av_open(*args, **kwargs)
        return _orig_av_open(*args, **kwargs)
    av.open = _safe_av_open
except Exception:
    pass

import pysubs2
from faster_whisper import WhisperModel
from typing import Callable


def _detect_device_and_compute() -> tuple[str, str]:
    """
    Tự động chọn GPU (CUDA) nếu khả dụng, fallback về CPU.
    GPU cho phép dùng model lớn (large-v3) với tốc độ chấp nhận được
    -> tăng độ chính xác đáng kể so với chạy CPU/int8.
    """
    try:
        import torch
        if torch.cuda.is_available():
            return "cuda", "float16"
    except Exception:
        pass
    return "cpu", "int8"

# ── Thư mục cache model — cùng thư mục với script ────────────────────────────
_SCRIPT_DIR  = os.path.dirname(os.path.abspath(__file__))
_MODELS_DIR  = os.path.join(_SCRIPT_DIR, "models", "whisper")

# Tên model trên HuggingFace → tên folder local
_MODEL_REPO = {
    "tiny":   "Systran/faster-whisper-tiny",
    "base":   "Systran/faster-whisper-base",
    "small":  "Systran/faster-whisper-small",
    "medium": "Systran/faster-whisper-medium",
    "large":  "Systran/faster-whisper-large-v3",
    "large-v2": "Systran/faster-whisper-large-v2",
    "large-v3": "Systran/faster-whisper-large-v3",
}

# File bắt buộc phải có để coi model là đã tải xong
_REQUIRED_FILES = ["model.bin", "config.json", "tokenizer.json"]


def _get_model_dir(model_name: str) -> str:
    """Trả về đường dẫn thư mục cache của model."""
    return os.path.join(_MODELS_DIR, model_name)


def _is_model_cached(model_name: str) -> bool:
    """Kiểm tra model đã tải đủ file chưa."""
    model_dir = _get_model_dir(model_name)
    if not os.path.isdir(model_dir):
        return False
    for fname in _REQUIRED_FILES:
        if not os.path.exists(os.path.join(model_dir, fname)):
            return False
    return True


def _get_model_size_mb(model_name: str) -> str:
    """Ước tính kích thước download."""
    sizes = {
        "tiny": "~75 MB", "base": "~145 MB", "small": "~465 MB",
        "medium": "~1.5 GB", "large": "~3 GB",
        "large-v2": "~3 GB", "large-v3": "~3 GB",
    }
    return sizes.get(model_name, "~500 MB")


def load_whisper_model(
    model_name: str = "base",
    log_fn: Callable[[str], None] = print,
) -> WhisperModel:
    """
    Tải hoặc load WhisperModel từ cache local.

    Lần đầu: tải về thư mục models/whisper/<model_name>/
    Lần sau: load thẳng từ disk, KHÔNG cần internet.
    """
    os.makedirs(_MODELS_DIR, exist_ok=True)
    model_dir = _get_model_dir(model_name)

    device, compute_type = _detect_device_and_compute()

    if _is_model_cached(model_name):
        # Load offline từ thư mục local
        log_fn(f"[STT] Load model từ cache: {model_dir} (device={device}, compute={compute_type})")
        try:
            model = WhisperModel(
                model_dir,
                device=device,
                compute_type=compute_type,
                local_files_only=True,   # KHÔNG kết nối internet
                num_workers=2,
            )
        except Exception as e:
            if device == "cuda":
                log_fn(f"[STT] CUDA loi ({e}) -- fallback ve CPU/int8.")
                model = WhisperModel(
                    model_dir,
                    device="cpu",
                    compute_type="int8",
                    local_files_only=True,
                    num_workers=2,
                )
            else:
                raise
    else:
        # Tải lần đầu
        size_hint = _get_model_size_mb(model_name)
        log_fn(f"[STT] Tải model '{model_name}' lần đầu ({size_hint})...")
        log_fn(f"[STT] Cache tại: {model_dir}")
        log_fn(f"[STT] Từ lần sau sẽ không cần tải lại.")

        repo_id = _MODEL_REPO.get(model_name, f"Systran/faster-whisper-{model_name}")

        model = WhisperModel(
            repo_id,
            device=device,
            compute_type=compute_type,
            download_root=_MODELS_DIR,   # lưu vào thư mục tool
            num_workers=2,
        )

        # Đổi tên folder HuggingFace → tên gọn (models/whisper/base)
        # faster-whisper lưu dạng: models/whisper/models--Systran--faster-whisper-base/...
        # Tạo symlink/alias để lần sau nhận ra
        hf_dir = os.path.join(
            _MODELS_DIR,
            f"models--{repo_id.replace('/', '--')}"
        )
        if os.path.isdir(hf_dir) and not os.path.isdir(model_dir):
            # Copy snapshots về thư mục gọn hơn
            import shutil
            snapshots = os.path.join(hf_dir, "snapshots")
            if os.path.isdir(snapshots):
                versions = os.listdir(snapshots)
                if versions:
                    src = os.path.join(snapshots, versions[0])
                    shutil.copytree(src, model_dir)
                    log_fn(f"[STT] Model lưu tại: {model_dir}")

        log_fn(f"[STT] ✅ Tải xong model '{model_name}'.")

    return model


def run_stt(
    video_path:    str,
    output_srt:    str,
    whisper_model: str = "base",
    language:      str | None = None,
    initial_prompt: str | None = None,
    log_fn:        Callable[[str], None] = print,
    cancel_fn:     Callable[[], bool] = lambda: False,
    beam_size:     int = 8,
    best_of:       int = 8,
    condition_on_previous_text: bool = False,
    min_silence_duration_ms: int = 500,
    speech_pad_ms: int = 200,
    use_word_level_timing: bool = True,
) -> tuple[pysubs2.SSAFile, str]:
    """
    beam_size / best_of: tang -> Whisper xet nhieu gia thuyet hon khi doan tu,
        giam sai tu do nham am gan giong nhau (danh doi: cham hon).
    condition_on_previous_text: True giup doan tu kho dua vao ngu canh cau
        truoc (giam sai tu), nhung de risk hallucination/lap cau o doan dai.
        Mac dinh False de uu tien on dinh; bat True neu van ban co mach van
        ro rang va van con nham tu nhieu.
    min_silence_duration_ms / speech_pad_ms: dieu chinh ranh gioi VAD.
        min_silence_duration_ms thap -> tach cau vun; cao -> gop nhieu cau
        vao 1 dong. speech_pad_ms giu them bien de khong cat cut dau/cuoi tu.
    use_word_level_timing: dung timestamp cap TU (word_timestamps) de gioi han
        start/end cua tung dong SRT sat hon, thay vi dung timestamp cap DOAN
        (segment) tho hon cua Whisper -- day la nguyen nhan chinh gay SRT
        lech/cat cau khi khoang lang dau/cuoi doan bi tinh vao timing.
    """

    cached = _is_model_cached(whisper_model)
    if cached:
        log_fn(f"[STT] Model '{whisper_model}' co trong cache — khong can internet.")
    else:
        log_fn(f"[STT] Model '{whisper_model}' chua co — se tai lan nay ({_get_model_size_mb(whisper_model)}).")

    model = load_whisper_model(whisper_model, log_fn)

    log_fn("[STT] Bat dau phien am...")
    segments_gen, info = model.transcribe(
        video_path,
        language=language,
        beam_size=beam_size,
        best_of=best_of,
        # Temperature fallback: neu ket qua tin cay thap se tu dong thu lai
        # o nhiet do cao hon thay vi giu ket qua kem chat luong.
        temperature=(0.0, 0.2, 0.4, 0.6, 0.8, 1.0),
        # True: dung cau truoc lam ngu canh -> giam sai tu do nham am gan
        # giong nhau. False: tranh "troi van ban" / lap cau o doan dai.
        condition_on_previous_text=condition_on_previous_text,
        # Nguong nen: doan co it noi dung moi so voi doan truoc se bi coi
        # la lap/hallucination va loai bo.
        compression_ratio_threshold=2.4,
        log_prob_threshold=-1.0,
        no_speech_threshold=0.6,
        vad_filter=True,
        vad_parameters={
            "min_silence_duration_ms": min_silence_duration_ms,
            "speech_pad_ms": speech_pad_ms,
        },
        # Goi y tu vung / ten rieng / thuong hieu hay xuat hien trong noi
        # dung -> giup Whisper nhan dien dung hon (vd ten kenh, tu chuyen nganh).
        initial_prompt=initial_prompt,
        # Can cho buoc karaoke_align.py sau nay, va de can lai timing SRT
        # chinh xac hon o duoi (word-level timestamp).
        word_timestamps=True,
    )

    subs  = pysubs2.SSAFile()
    count = 0
    for seg in segments_gen:
        if cancel_fn():
            raise RuntimeError("Da huy.")

        # Mac dinh dung timestamp cap doan (segment) cua Whisper.
        start_s, end_s = seg.start, seg.end

        # Neu co word-level timestamp, can lai start/end theo tu dau/cuoi
        # thuc te -> tranh khoang lang dau/cuoi doan bi tinh vao timing,
        # day la nguyen nhan pho bien gay SRT lech/cat cau.
        if use_word_level_timing and getattr(seg, "words", None):
            words = [w for w in seg.words if w.start is not None and w.end is not None]
            if words:
                start_s = words[0].start
                end_s   = words[-1].end

        subs.append(pysubs2.SSAEvent(
            start=int(start_s * 1000),
            end=int(end_s * 1000),
            text=seg.text.strip(),
        ))
        count += 1
        if count % 30 == 0:
            log_fn(f"[STT] Da nhan {count} cau...")

    subs.save(output_srt, encoding="utf-8")
    log_fn(f"[STT] Xong -- {count} cau | ngon ngu: {info.language} ({info.language_probability:.0%})")
    log_fn(f"[STT] -> {output_srt}")
    return subs, info.language


def list_cached_models() -> list[dict]:
    """Liệt kê các model đã tải về local."""
    result = []
    if not os.path.isdir(_MODELS_DIR):
        return result
    for name in _MODEL_REPO:
        d = _get_model_dir(name)
        if _is_model_cached(name):
            size = sum(
                os.path.getsize(os.path.join(d, f))
                for f in os.listdir(d)
                if os.path.isfile(os.path.join(d, f))
            )
            result.append({
                "name": name,
                "path": d,
                "size_mb": round(size / 1024 / 1024, 1),
            })
    return result


def delete_model_cache(model_name: str) -> bool:
    """Xoá cache của một model."""
    import shutil
    d = _get_model_dir(model_name)
    if os.path.isdir(d):
        shutil.rmtree(d)
        return True
    return False


# ── CLI ────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser(
        description="Buoc 1 -- Whisper STT (cache model local, offline sau lan dau)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Vi du:
  python step1_stt.py video.mp4
  python step1_stt.py video.mp4 -m small -l zh
  python step1_stt.py video.mp4 -o out.srt

Quan ly cache:
  python step1_stt.py --list-models
  python step1_stt.py --cache-dir
  python step1_stt.py --delete-model base
  python step1_stt.py --preload base small
""")
    p.add_argument("video",          nargs="?", default="", help="File video dau vao")
    p.add_argument("-o","--output",  default="", help="File SRT dau ra")
    p.add_argument("-m","--model",   default="base",
                   choices=list(_MODEL_REPO.keys()),
                   help="Whisper model (mac dinh: base)")
    p.add_argument("-l","--lang",    default="", help="Ma ngon ngu ISO-639-1 (vd: zh, en, ja)")
    p.add_argument("-p","--prompt",  default="", help="Goi y ngu canh / thuat ngu / ten rieng hay gap")
    p.add_argument("--beam-size",    type=int, default=8, help="Beam size (mac dinh: 8, cang cao cang chinh xac nhung cham hon)")
    p.add_argument("--best-of",      type=int, default=8, help="Best-of (mac dinh: 8)")
    p.add_argument("--condition-on-previous", action="store_true",
                   help="Dung cau truoc lam ngu canh de doan tu kho (giam sai tu, tang risk hallucination doan dai)")
    p.add_argument("--min-silence-ms", type=int, default=500, help="VAD: khoang lang toi thieu de tach cau (ms)")
    p.add_argument("--speech-pad-ms",  type=int, default=200, help="VAD: bien dem giu lai quanh tieng noi (ms)")
    p.add_argument("--no-word-timing", action="store_true",
                   help="Tat can chinh timing theo word-level timestamp (dung timestamp cap doan tho nhu cu)")
    p.add_argument("--list-models",  action="store_true", help="Liet ke model da tai")
    p.add_argument("--cache-dir",    action="store_true", help="In duong dan thu muc cache")
    p.add_argument("--delete-model", default="", metavar="NAME", help="Xoa cache 1 model")
    p.add_argument("--preload",      nargs="+", metavar="MODEL", help="Tai truoc 1 hoac nhieu model")
    args = p.parse_args()

    # Lệnh quản lý cache
    if args.cache_dir:
        print(f"Cache dir: {_MODELS_DIR}")
        sys.exit(0)

    if args.list_models:
        models = list_cached_models()
        if not models:
            print(f"Chua co model nao trong cache.")
            print(f"Thu muc cache: {_MODELS_DIR}")
        else:
            print(f"Models da tai ({_MODELS_DIR}):")
            for m in models:
                print(f"  {m['name']:12s}  {m['size_mb']:7.1f} MB  {m['path']}")
        sys.exit(0)

    if args.delete_model:
        if delete_model_cache(args.delete_model):
            print(f"Da xoa cache: {args.delete_model}")
        else:
            print(f"Khong tim thay cache: {args.delete_model}")
        sys.exit(0)

    if args.preload:
        for model_name in args.preload:
            if model_name not in _MODEL_REPO:
                print(f"Model khong hop le: {model_name}")
                continue
            if _is_model_cached(model_name):
                print(f"[{model_name}] Da co trong cache.")
            else:
                print(f"[{model_name}] Dang tai {_get_model_size_mb(model_name)}...")
                load_whisper_model(model_name)
                print(f"[{model_name}] Xong.")
        sys.exit(0)

    # Chạy STT
    if not args.video:
        p.print_help()
        sys.exit(1)

    if not os.path.exists(args.video):
        print(f"Khong tim thay file: {args.video}", file=sys.stderr)
        sys.exit(1)

    out  = args.output or os.path.splitext(args.video)[0] + "_raw.srt"
    lang = args.lang or None

    try:
        run_stt(args.video, out, whisper_model=args.model, language=lang,
                initial_prompt=(args.prompt or None),
                beam_size=args.beam_size,
                best_of=args.best_of,
                condition_on_previous_text=args.condition_on_previous,
                min_silence_duration_ms=args.min_silence_ms,
                speech_pad_ms=args.speech_pad_ms,
                use_word_level_timing=not args.no_word_timing)
    except Exception as e:
        print(f"LOI: {e}", file=sys.stderr)
        sys.exit(1)
