# Thư mục giọng mẫu (Voice Cloning)

Đặt các file âm thanh giọng mẫu vào thư mục này để dùng tính năng **Clone giọng nói** với **OmniVoice** hoặc **XTTS / viXTTS**.

## Quy chuẩn file mẫu

1. **Audio mẫu (`<tên_giọng>.wav`)**:
   - Giọng nói sạch, ít hoặc không có nhạc nền/tiếng vang, chỉ có **1 người nói**.
   - Độ dài khuyến nghị: **3 – 15 giây** (tối ưu **5 – 10 giây**).
   - Định dạng chuẩn cho OmniVoice: `.wav` (mono, 24kHz). Nếu bạn chép file `.mp3`, `.m4a`, `.flac`, `.ogg`, `.aac` vào đây, chạy `gen_ref_text.py` để tự động chuyển sang `.wav`.

2. **Transcript mẫu (`<tên_giọng>.txt`)** *(bắt buộc để OmniVoice clone chuẩn, XTTS không cần)*:
   - Chứa **đúng từng chữ** trong file `.wav` (mã hóa UTF-8).
   - Tạo tự động bằng lệnh ở thư mục gốc của project:
     ```bat
     kuden_env\Scripts\python.exe gen_ref_text.py
     ```
   - Sau khi chạy, hãy mở file `.txt` vừa tạo để kiểm tra lại chính tả/tên riêng/dấu câu.

Xem chi tiết hướng dẫn trong [README.md](../README.md).
