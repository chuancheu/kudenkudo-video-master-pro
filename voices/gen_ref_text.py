"""
gen_ref_text.py
Tự động tạo file transcript (.txt) cho các giọng OmniVoice còn thiếu, bằng
Whisper (faster-whisper nếu có, fallback sang openai-whisper).

Vì sao cần: server OmniVoice dùng voices/<voice>.txt làm ref_text để model
căn chỉnh (align) độ dài/nhịp điệu khi sinh audio. Nếu thiếu ref_text, model
dễ dừng sinh SỚM HƠN thực tế với câu dài -> audio bị cắt cụt/thiếu chữ.

Cách dùng:
    python gen_ref_text.py --voices-dir "D:\tool\tiktok\voices"

Sau khi chạy xong, mỗi file <voice>.wav thiếu <voice>.txt sẽ có transcript
tương ứng được tạo ra (không đè lên file .txt đã có sẵn).
"""
import argparse
import os
import sys


def transcribe_with_faster_whisper(wav_path: str, model_size: str = "medium") -> str:
    from faster_whisper import WhisperModel
    # device="cpu" cố định: tránh lỗi thiếu cublas64_12.dll (CUDA/cuDNN chưa
    # cài đủ) khi để "auto" tự dò GPU. Máy nào không có CUDA setup hoàn
    # chỉnh sẽ luôn gãy ở bước load model nếu để auto detect GPU.
    # compute_type="int8" chạy nhanh và nhẹ RAM hơn trên CPU so với float32,
    # độ chính xác giảm không đáng kể cho việc transcribe ref audio ngắn.
    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments, _ = model.transcribe(wav_path, language="vi", beam_size=5)
    return " ".join(seg.text.strip() for seg in segments).strip()


def transcribe_with_openai_whisper(wav_path: str, model_size: str = "medium") -> str:
    import whisper
    model = whisper.load_model(model_size)
    result = model.transcribe(wav_path, language="vi")
    return result["text"].strip()


def transcribe(wav_path: str, model_size: str) -> str:
    try:
        return transcribe_with_faster_whisper(wav_path, model_size)
    except ImportError:
        pass
    try:
        return transcribe_with_openai_whisper(wav_path, model_size)
    except ImportError:
        raise RuntimeError(
            "Chưa cài faster-whisper hoặc openai-whisper.\n"
            "Cài 1 trong 2:\n"
            "  pip install faster-whisper\n"
            "  pip install openai-whisper"
        )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--voices-dir", required=True,
                    help=r"Thư mục chứa voices (vd: D:\tool\tiktok\voices)")
    ap.add_argument("--model-size", default="medium",
                    help="Kích cỡ model Whisper: tiny/base/small/medium/large-v3 "
                         "(mặc định medium — cân bằng tốc độ/độ chính xác)")
    ap.add_argument("--force", action="store_true",
                    help="Ghi đè cả những .txt đã tồn tại (mặc định: bỏ qua)")
    args = ap.parse_args()

    voices_dir = args.voices_dir
    if not os.path.isdir(voices_dir):
        print(f"❌ Không tìm thấy thư mục: {voices_dir}")
        sys.exit(1)

    wav_files = sorted(f for f in os.listdir(voices_dir) if f.lower().endswith(".wav"))
    if not wav_files:
        print(f"⚠ Không có file .wav nào trong {voices_dir}")
        return

    print(f"Tìm thấy {len(wav_files)} file voice. Bắt đầu kiểm tra transcript...\n")

    done, skipped, failed = 0, 0, 0
    for wav_name in wav_files:
        wav_path = os.path.join(voices_dir, wav_name)
        txt_path = os.path.splitext(wav_path)[0] + ".txt"

        if os.path.exists(txt_path) and not args.force:
            existing = open(txt_path, "r", encoding="utf8").read().strip()
            if existing:
                print(f"⏭  {wav_name}: đã có .txt, bỏ qua.")
                skipped += 1
                continue

        print(f"🎙  {wav_name}: đang transcribe...", flush=True)
        try:
            text = transcribe(wav_path, args.model_size)
            if not text:
                print(f"   ⚠ Transcript rỗng — kiểm tra lại file audio này thủ công.")
                failed += 1
                continue
            with open(txt_path, "w", encoding="utf8") as f:
                f.write(text)
            print(f"   ✔ Đã lưu: {os.path.basename(txt_path)}")
            print(f"     \"{text[:80]}{'...' if len(text) > 80 else ''}\"")
            done += 1
        except Exception as e:
            print(f"   ❌ Lỗi: {e}")
            failed += 1

    print(f"\n== Xong == thành công: {done} | bỏ qua (đã có): {skipped} | lỗi: {failed}")
    if done:
        print("👉 Khởi động lại server OmniVoice để áp dụng transcript mới.")


if __name__ == "__main__":
    main()
