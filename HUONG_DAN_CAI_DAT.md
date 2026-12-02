# HƯỚNG DẪN CÀI ĐẶT CHI TIẾT — KUDENKUDO VIDEO MASTER PRO v6.2.1.7

> ⚠️ **BẢN QUYỀN & CHIA SẺ:**
> Tool được phát triển và chia sẻ **hoàn toàn miễn phí** cho cộng đồng sáng tạo nội dung.
> Xin vui lòng không mua bán hoặc thương mại hóa tool này dưới mọi hình thức!
> - **Facebook:** CHUANCHEU
> - **TikTok / YouTube / Telegram:** KUDENKUDO

---

## 1. Yêu cầu hệ thống

- **Hệ điều hành:** Windows 10 hoặc Windows 11 (64-bit).
- **Kết nối mạng Internet:** Cần thiết trong lần cài đặt đầu tiên để tải môi trường Python, thư viện AI và các model hỗ trợ.
- **Dung lượng ổ đĩa:** Trống tối thiểu ~5–10 GB (để lưu trữ môi trường ảo `kuden_env` cùng các model AI nhận diện Whisper và giọng đọc TTS).
- **Card đồ họa (GPU):** Khuyến nghị máy có GPU NVIDIA (hỗ trợ CUDA) để tăng tốc độ nhận diện giọng nói và render video nhanh gấp 5–10 lần. Máy chỉ có CPU (không có card rời) vẫn sử dụng được hoàn toàn bình thường.

---

## 2. ⚠️ BƯỚC BẮT BUỘC TRƯỚC KHI CÀI: ĐỔI ĐUÔI FILE (TRÁNH GOOGLE DRIVE QUÉT VIRUS)

> [!WARNING]
> ### 🛑 TẠI SAO PHẢI ĐỔI ĐUÔI FILE?
> Khi tải file từ Google Drive, hệ thống quét bảo mật của Google Drive thường **tự động gắn cờ cảnh báo virus hoặc chặn tải xuống** đối với các file kịch bản thực thi có phần mở rộng `.bat` (`setup.bat`, `run.bat`).
> 
> Vì vậy, khi đóng gói chia sẻ qua link Google Drive, tác giả đã đổi sẵn đuôi của hai file này thành dạng văn bản:
> - **`setup.txt`**
> - **`run.txt`**

### 👉 Cách đổi đuôi file trên máy tính (Chỉ làm 1 lần):

#### Bước A: Bật hiển thị đuôi file trên Windows
1. Mở thư mục chứa tool bằng **File Explorer**.
2. **Trên Windows 11:** Nhấn vào menu **View** (Xem) ở thanh công cụ phía trên ➔ Chọn **Show** ➔ Tích chọn vào dòng **File name extensions** (Đuôi tên tệp).
3. **Trên Windows 10:** Nhấn vào tab **View** trên thanh ribbon ➔ Tích chọn vào ô **File name extensions**.

#### Bước B: Đổi tên file (Rename)
| Tên file lúc mới tải về | Đổi tên chính xác thành | Chức năng |
|---|---|---|
| **`setup.txt`** | **`setup.bat`** | Kịch bản tự động cài đặt môi trường & thư viện (chạy 1 lần đầu tiên) |
| **`run.txt`** | **`run.bat`** | Kịch bản khởi động giao diện phần mềm (chạy mỗi khi sử dụng) |

*Cách đổi:* Nhấp chuột phải vào file `setup.txt` ➔ Chọn **Rename** (hoặc phím F2) ➔ Xóa chữ `.txt` và thay bằng chữ `.bat` ➔ Nhấn **Enter**. Khi Windows hiện bảng hỏi xác nhận *"Are you sure you want to change it?"*, bạn hãy chọn **Yes**. Làm tương tự với file `run.txt`.

> 💡 **Lưu ý về Windows Defender / SmartScreen:**
> Khi double-click vào file `.bat` mới đổi tên, nếu màn hình Windows hiện thông báo xanh *"Windows protected your PC"* (hoặc SmartScreen chặn):
> ➔ Bạn chỉ cần bấm vào dòng chữ **More info** (Thông tin khác) ➔ Rồi chọn **Run anyway** (Vẫn chạy). Đây là cảnh báo tiêu chuẩn của Windows với các file script không có chữ ký chứng chỉ số, hoàn toàn không phải virus.

---

## 3. Cài đặt tự động 1-Click (Chạy `setup.bat`)

Sau khi đã đổi tên thành `setup.bat`, bạn chỉ cần:

```
Double-click vào file setup.bat
```

Cửa sổ dòng lệnh sẽ xuất hiện và tự động thực hiện hoàn toàn các công việc:
1. **Kiểm tra Python:** Tự động dò tìm Python có sẵn trên máy (hỗ trợ Python 3.10, 3.11, 3.12, 3.13). Nếu máy chưa có Python, script sẽ tự động tải và cài đặt Python bản chuẩn.
2. **Tạo môi trường ảo độc lập `kuden_env`:** Đảm bảo toàn bộ thư viện được đóng gói riêng biệt, không gây xung đột với bất kỳ ứng dụng nào khác trên máy tính của bạn.
3. **Cập nhật công cụ cài đặt:** Nâng cấp `pip`, `setuptools`, `wheel` lên phiên bản mới nhất.
4. **Cài đặt đầy đủ các thư viện bắt buộc:**
   - Giao diện: `customtkinter`, `pillow`
   - Nhận diện giọng nói & AI: `faster-whisper`, `google-genai`, `openai`, `deep-translator`
   - Xử lý âm thanh & video: `pydub`, `soundfile`, `numpy`, `demucs`
   - Phụ đề & tài liệu: `pysubs2`, `pysrt`, `python-docx`
   - Giọng đọc TTS: `edge-tts`, `piper-tts`
5. **Cài đặt Piper TTS Offline:** Nếu bạn chọn cài đặt Piper, script sẽ tự động tải file `piper.exe` và model giọng đọc tiếng Việt offline chuẩn `vi_VN-vais1000-medium`.
6. Khi hoàn tất, màn hình sẽ hiển thị thông báo màu xanh: **`CÀI ĐẶT HOÀN TẤT!`**.

---

## 4. Khởi chạy và sử dụng phần mềm (Chạy `run.bat`)

Mỗi khi muốn sử dụng phần mềm, bạn chỉ cần:

```
Double-click vào file run.bat
```

File `run.bat` sẽ tự động:
- Kết nối trực tiếp vào môi trường ảo `kuden_env`.
- Kiểm tra tính toàn vẹn của các file `ffmpeg.exe` và `ffprobe.exe`.
- Khởi động giao diện chính của **Kudenkudo Video Master Pro v6.2.0.1 (CapCut Edition)**.

---

## 5. Hướng dẫn chuẩn bị FFmpeg (Rất quan trọng cho Bước 4 Render)

Để render video và xử lý âm thanh tốc độ cao, phần mềm cần có công cụ **FFmpeg**:
- Hai file cần có trong thư mục tool là: **`ffmpeg.exe`** và **`ffprobe.exe`**.
- Nếu bạn tải bộ tool đầy đủ, 2 file này đã nằm sẵn trong thư mục `d:\tool\tiktok\`.
- Nếu tải bản rút gọn chưa kèm FFmpeg:
  1. Truy cập: https://ffmpeg.org/download.html (hoặc https://www.gyan.dev/ffmpeg/builds/).
  2. Tải bản nén `ffmpeg-release-essentials.zip`.
  3. Giải nén, vào thư mục `bin`, copy 2 file `ffmpeg.exe` và `ffprobe.exe` dán trực tiếp vào cùng thư mục với `run.bat`.

---

## 6. Hướng dẫn sửa lỗi thủ công nếu cần (Troubleshooting)

### Trường hợp 1: Chạy `run.bat` báo thiếu module cụ thể (Ví dụ: `No module named 'xxx'`)
Bạn có thể mở một cửa sổ Command Prompt (CMD) tại thư mục tool và gõ các lệnh sau để cài trực tiếp vào môi trường `kuden_env`:

```bat
d:
cd \tool\tiktok
kuden_env\Scripts\activate
pip install tên_module
```
*(Hoặc dùng lệnh ngắn: `kuden_env\Scripts\python.exe -m pip install tên_module`)*

### Trường hợp 2: Cài đặt bổ sung các engine giọng đọc nâng cao
- **VieNeu-TTS (Giọng đọc tiếng Việt offline & Clone giọng):**
  ```bat
  kuden_env\Scripts\python.exe -m pip install vieneu librosa
  ```
- **OmniVoice (Server local clone giọng):**
  ```bat
  kuden_env\Scripts\python.exe -m pip install omnivoice flask soundfile numpy torch
  ```
- **Azure Neural TTS:**
  ```bat
  kuden_env\Scripts\python.exe -m pip install azure-cognitiveservices-speech
  ```
- **ElevenLabs:**
  ```bat
  kuden_env\Scripts\python.exe -m pip install elevenlabs
  ```

---

## 7. Cấu hình API Key để sử dụng tính năng Dịch thuật & TTS cao cấp

1. **Gemini AI (Dịch thuật AI tốt nhất & Miễn phí):**
   - Vào trang: https://aistudio.google.com/apikey ➔ Đăng nhập tài khoản Google ➔ Nhấn **Create API key**.
   - Copy mã key dán vào ô **API Key** tại tab **Bước 2 · Dịch thuật** trong phần mềm.
2. **DeepSeek AI:**
   - Vào trang: https://platform.deepseek.com ➔ Tạo API key ➔ Dán vào cấu hình tab Dịch.
3. **ElevenLabs (Giọng đọc đỉnh cao thế giới):**
   - Đăng ký tài khoản tại: https://elevenlabs.io ➔ Vào mục Profile lấy API Key.

---

Chúc bạn tạo ra thật nhiều video triệu view với **KUDENKUDO VIDEO MASTER PRO v6.2.1.7**!
