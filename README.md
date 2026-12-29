# ⚡ KUDENKUDO VIDEO MASTER PRO

**Phần mềm tự động hóa sản xuất video ngắn All-in-One (TikTok / Reels / YouTube Shorts) viết bằng Python \& CustomTkinter.**

Quy trình khép kín từ A–Z: **Tải video không logo → Tách lời/giữ BGM gốc (Demucs) → STT Whisper chính xác cao → Dịch thuật \& Viết lại kịch bản AI → Lồng tiếng AI đa nền tảng → Cắt video dài thành nhiều Short 9:16 → Phụ đề CapCut Pro \& Live Preview Timeline → Anti-Copyright → Auto BGM \& Smart Ducking → AI tạo Title/Caption/Hashtag \& Ảnh bìa → Xử lý hàng loạt (Batch + Profile Kênh 1-Click).**

> ⚠️ \*\*THÔNG BÁO CHIA SẺ:\*\*
> Dự án được phát triển và chia sẻ \*\*miễn phí\*\* cho cộng đồng theo giấy phép \*\*MIT\*\* (\[LICENSE](LICENSE)).
> - \*\*Facebook:\*\* CHUANCHEU
> - \*\*TikTok / YouTube / Telegram:\*\* KUDENKUDO

\---

## ✨ Tính năng nổi bật

### 1\. 🎙️ Nhận diện giọng nói (STT) chính xác cao \& Tách nhạc nền Demucs

* **Tiền xử lý âm thanh FFmpeg**: Tự động trích WAV 16 kHz mono, lọc dải tần giọng nói (`80–8000 Hz`), khử nhiễu (`afftdn`) và chuẩn hoá âm lượng (`loudnorm`) trước khi đưa vào Faster-Whisper.
* **Tách câu thông minh (`word\_timestamps`)**: Tự động ngắt dòng SRT theo dấu câu, khoảng lặng và giới hạn từ/dòng chuẩn TikTok/Shorts.
* **AI hậu kiểm chính tả \& đồng âm**: Dùng Gemini hoặc DeepSeek rà soát lỗi đồng âm, tên riêng và dấu câu trên bản SRT thô.
* **1-Click Tách lời / Giữ nhạc nền \& SFX gốc (`demucs\_wrapper.py`)**: Chạy Demucs qua subprocess an toàn (hỗ trợ `htdemucs`, `htdemucs\_ft`, `mdx\_extra`, tự nhận GPU CUDA), giữ lại toàn bộ nhạc nền \& tiếng động gốc để mix cùng giọng lồng tiếng Việt.

### 2\. 🤖 Nhóm AI \& Tự động hóa hàng loạt

* **✂️ Long-to-Short Auto Clipper (`long\_to\_short.py`)**: Đưa video podcast / livestream / review dài vào → Whisper nhận diện → AI (Gemini / DeepSeek / Heuristic) chọn các đoạn cao trào 30–60s → tự cắt clip, dịch chuyển timestamp SRT và render chuẩn 9:16 kèm phụ đề.
* **📺 Profile Kênh 1-Click (`channel\_presets.py`)**: Lưu và chuyển đổi trọn bộ cấu hình (Logo, vị trí/font/màu phụ đề, giọng TTS, BGM \& Ducking, Demucs, Anti-Copyright, Watermark) cho từng kênh (VD: *Kênh Tin Tức*, *Kênh Review*, *Kênh Kể Chuyện*), dùng chung cho cả **Pipeline** và **Batch**.
* **🏷️ AI SEO \& Ảnh bìa (`ai\_metadata.py`)**: Từ kịch bản/SRT, AI sinh bộ **Title + Caption + Hashtag** tối ưu riêng cho **TikTok**, **Facebook/IG Reels**, **YouTube Shorts** và tự động chọn frame nét/sáng đẹp nhất để vẽ chữ **Hook** xuất ảnh bìa (`\_thumb.jpg`).
* **📋 Bulk Automation Engine (`batch\_engine.py`)**: Quét thư mục hàng loạt, hỗ trợ 1-Click Profile Kênh, 1-Click Demucs, tự động sinh AI SEO \& Thumbnail sau mỗi video, chịu lỗi an toàn và ước tính ETA.

### 3\. 🎬 Dựng Video, Phụ đề \& Live Preview

* **Live Preview \& Timeline đa tầng**: Kéo thả Logo PNG và Phụ đề SRT trực tiếp trên Canvas; hỗ trợ Zoom/Pan, Fit/Fill 9:16, Chế độ Rạp phim, Pop-out Window, Auto Captions trên Timeline.
* **Phụ đề CapCut Pro**: Tự động quét font hệ thống Windows, tuỳ chỉnh màu chữ/viền, hộp nền màu có độ mờ (`BorderStyle=3`), 7 preset thịnh hành, Karaoke word-by-word.
* **Anti-Copyright Engine \& Auto BGM Ducking**: Lật ngang, zoom, speed, lệch màu, micro-noise, pitch shift; tự động chèn nhạc nền từ `bgm/` với `sidechaincompress` tự hạ nhạc khi có thoại.
* **Đa dạng Engine Dịch \& TTS**:

  * *Dịch*: Gemini AI, DeepSeek, Microsoft Translator, M2M100 (offline), Zipu AI, Google Translate.
  * *TTS*: Edge-TTS, Azure Neural TTS, ElevenLabs, VieNeu-TTS (offline/clone), OmniVoice (local server), Piper TTS, Vbee, VITS.

\---

## 🖥️ Yêu cầu hệ thống

|Thành phần|Tối thiểu|Khuyến nghị|
|-|-|-|
|**Hệ điều hành**|Windows 10 / 11 (64-bit)|Windows 11 (64-bit)|
|**Python**|3.10 – 3.13|3.11 hoặc 3.12|
|**RAM**|4 GB|8 GB – 16 GB|
|**GPU**|Không bắt buộc (CPU)|NVIDIA CUDA (tăng tốc Whisper, Demucs \& Render)|
|**FFmpeg**|`ffmpeg` \& `ffprobe` trong thư mục tool hoặc PATH|Đã tích hợp sẵn cấu hình|

\---

## 🚀 Cài đặt \& Khởi chạy

### Từ GitHub

```bash
git clone https://github.com/<your-username>/<your-repo>.git
cd <your-repo>
```

1. **Cài đặt tự động (Windows)**:
Chạy `setup.bat` để tự tạo môi trường ảo `kuden\_env` và cài đặt các thư viện trong `requirements.txt`.
*(Lưu ý: nếu tải từ Google Drive dưới dạng `setup.txt` / `run.txt`, hãy đổi đuôi `.txt` thành `.bat` trước khi chạy).*
2. **Cài thủ công bằng pip**:

```bash
   python -m venv kuden\_env
   kuden\_env\\Scripts\\activate
   pip install -r requirements.txt
   ```

3. **Bổ sung FFmpeg**:
Đặt `ffmpeg.exe` và `ffprobe.exe` vào thư mục gốc dự án (hoặc thêm vào `PATH` hệ thống).
4. **Khởi chạy ứng dụng**:

```bash
   run.bat
   # hoặc:
   kuden\_env\\Scripts\\python.exe app.py
   ```

\---

## 📁 Cấu trúc 

## Các file mã nguồn và tài liệu được theo dõi trên Git (`.gitignore` tự động loại trừ `kuden\_env/`, `models/`, `outputs/`, `\*.exe`, `\*.rar`, `vmp\_config.json`, `channel\_presets.json`... để repo nhẹ và không lộ API key):

```text
tiktok/
├── LICENSE                    ← Giấy phép MIT
├── README.md                  ← Tài liệu hướng dẫn \& kiến trúc dự án
├── .gitignore                 ← Loại trừ venv, models, outputs, binary .exe, config cá nhân
├── requirements.txt           ← Danh sách thư viện Python
├── env.example                ← Mẫu biến môi trường (nếu dùng)
├── setup.bat / run.bat        ← Script cài đặt \& khởi chạy nhanh trên Windows
├── app.py                     ← Giao diện đồ họa chính (CustomTkinter)
├── config.py                  ← Cấu hình mặc định, quét font hệ thống, helper màu sắc
├── pipeline.py                ← Điều phối Pipeline 4 bước (Demucs → STT → Dịch → TTS → Render)
├── batch\_engine.py            ← Bộ xử lý hàng loạt (Bulk Automation Engine)
├── channel\_presets.py         ← Quản lý Profile Kênh 1-Click
├── long\_to\_short.py           ← Tự động cắt video dài thành nhiều Short 9:16
├── ai\_metadata.py             ← AI tạo Title, Caption, Hashtag \& Ảnh bìa (Thumbnail Hook)
├── demucs\_wrapper.py          ← Wrapper chạy Demucs qua subprocess an toàn trên Windows
├── step1\_stt.py               ← Bước 1: Whisper STT + Tiền xử lý FFmpeg + Tách câu + AI sửa lỗi
├── step2\_translate.py         ← Bước 2: Dịch phụ đề đa engine \& viết lại kịch bản
├── step3\_voiceover.py         ← Bước 3: Lồng tiếng AI đa nền tảng
├── step4\_render.py            ← Bước 4: FFmpeg Render 9:16, ASS Subtitle, BGM Ducking, Anti-CP
├── subtitle\_effects.py        ← Preset phụ đề CapCut Pro \& chèn Emoji
├── karaoke\_align.py           ← Căn chỉnh timing từng từ cho hiệu ứng Karaoke
├── timeline\_widget.py         ← Widget Timeline đa tầng
├── live\_preview\_panel.py      ← Khung Live Preview kéo thả thời gian thực
├── media\_panel.py             ← Quản lý tài nguyên Media
├── video\_player\_widget.py     ← Trình phát video xem trước (VLC / Canvas)
├── step\_image\_render.py       ← Dựng video từ nhiều ảnh (Ken Burns)
├── step\_story\_reader.py       ← Đọc Story/Sách nói từ text/docx
├── step\_story\_video.py        ← Tạo video Story từ text + ảnh + phụ đề
├── sfx\_library.py             ← Thư viện hiệu ứng âm thanh (SFX)
├── server\_manager.py          ← Quản lý server TTS local
├── tts\_server\_panel.py        ← Giao diện điều khiển server TTS
├── omnivoice\_server.py        ← Server OmniVoice local
├── xtts\_server.py             ← Server XTTS local
├── updater.py \& version.json  ← Kiểm tra phiên bản cập nhật
├── assets/                    ← Logo \& ảnh tài nguyên giao diện
└── engines/                   ← Các adapter engine (Demucs, Edge, Azure, ElevenLabs, Piper, VieNeu...)
```

\---

## 💻 Sử dụng qua dòng lệnh (CLI)

```bash
# Bước 1: STT với tiền xử lý âm thanh + tách câu thông minh
python step1\_stt.py video.mp4 -m small -l zh

# Bước 2: Dịch thuật bằng Gemini AI
python step2\_translate.py raw.srt --engine gemini -k YOUR\_GEMINI\_KEY

# Bước 3: Lồng tiếng bằng Edge-TTS
python step3\_voiceover.py vi.srt --voice vi-VN-NamMinhNeural

# Bước 4: Render 9:16 kèm phụ đề \& Anti-Copyright
python step4\_render.py video.mp4 vi.srt voice.mp3 --anti-copyright --sub-preset capcut\_yellow
```

\---

## 📄 Giấy phép (License)

Dự án được phát hành theo giấy phép **MIT License** — xem chi tiết tại file [LICENSE](LICENSE).

#   k u d e n k u d o - v i d e o - m a s t e r - p r o  
 