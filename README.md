# ⚡ KUDENKUDO VIDEO MASTER PRO v6.2.1.7 (CapCut Pro Edition)

**Phần mềm xử lý, dịch thuật, lồng tiếng AI (kèm Clone giọng nói) và dựng video tự động đa năng dành cho nhà sáng tạo nội dung TikTok / Reels / YouTube Shorts.**

Quy trình tự động hóa khép kín: Tải video sạch không logo → Cắt khoảng lặng thông minh (Jump-Cut) → Nhận diện giọng nói (Faster-Whisper STT) → Dịch thuật AI & Tạo Hook 3s đầu → Tạo giọng đọc AI & **Clone giọng nói** (`OmniVoice`, `VieNeu-TTS`, `XTTS/viXTTS`) → Phụ đề CapCut Viral → Lách bản quyền video/audio (Anti-Copyright Engine) → Tự động lồng nhạc nền & né tiếng (Auto BGM & Smart Ducking) → Live Preview & Timeline đa tầng → Render 9:16 Full HD → Xử lý hàng loạt (Bulk Batch).

Kèm module **Đọc Story** & **Story → Video** độc lập để chuyển truyện/kịch bản dài thành audio/video cuốn hút.

> ⚠️ **THÔNG BÁO BẢN QUYỀN & CHIA SẺ:**
> Tool được phát triển và phân phối **hoàn toàn miễn phí**. Xin đừng mua bán hoặc thương mại hóa tool này dưới mọi hình thức!
> - **Facebook:** CHUANCHEU
> - **TikTok / YouTube / Telegram:** KUDENKUDO

---

## 📑 Mục lục

- [Tính năng nổi bật](#-tính-năng-nổi-bật-v6217)
- [Yêu cầu hệ thống](#-yêu-cầu-hệ-thống)
- [Cài đặt & Khởi động nhanh](#-cài-đặt-và-khởi-động-nhanh)
- [Hướng dẫn Clone Giọng Nói (Voice Cloning)](#-hướng-dẫn-clone-giọng-nói-voice-cloning)
- [Cấu trúc thư mục chuẩn](#-cấu-trúc-thư-mục-chuẩn)
- [Sử dụng qua dòng lệnh (CLI)](#-sử-dụng-qua-dòng-lệnh-cli)
- [Xử lý sự cố thường gặp](#-hướng-dẫn-xử-lý-sự-cố-thường-gặp)
- [Nhật ký thay đổi (Changelog)](#-nhật-ký-thay-đổi-changelog)

---

## ✨ Tính năng nổi bật (v6.2.1.7)

| Nhóm tính năng | Chi tiết tính năng |
|---|---|
| 🗣️ **Clone Giọng Nói & Đa TTS Engine** | • **OmniVoice (`k2-fsa/OmniVoice`, port `8090`)**: Server local hỗ trợ **clone giọng tiếng Việt chất lượng cao** từ file mẫu trong `voices/`, tích hợp `gen_ref_text.py` tự động tạo transcript bằng Whisper và **đa giọng theo nhân vật**.<br>• **VieNeu-TTS (`vieneu` / `vieneu_conv`)**: Chạy **offline 100%**, hỗ trợ sẵn 10+ giọng Việt và **clone giọng trực tiếp từ 1 file audio mẫu** (kể cả chế độ hội thoại đa nhân vật).<br>• **XTTS-v2 / viXTTS (`xtts_server.py`, port `8091`)**: Server local tùy chọn cho Coqui XTTS-v2 / checkpoint `viXTTS`.<br>• **Engine khác**: Edge-TTS (miễn phí), Azure Neural TTS, ElevenLabs (Speed/Stability/Similarity), Vbee TTS (Realtime & Batch), Piper TTS (`.onnx` offline), VITS. |
| 🎙️ **Auto Captions & Text to Subtitles trên Timeline** | • **Auto Captions từ Âm thanh**: 1-Click nhận diện giọng nói từ Video hoặc Audio lồng tiếng bằng Faster-Whisper (GPU/CPU), ngắt dòng ngắn 2–4 từ/dòng chuẩn TikTok/Shorts và chèn Emoji ngữ cảnh.<br>• **Text to Subtitles từ Kịch bản**: Dán kịch bản văn bản, tự phân bổ mốc thời gian đều theo video hoặc cố định theo câu.<br>• Nạp trực tiếp lên Timeline track `subtitle`, đồng bộ tức thì với Live Preview. |
| 📺 **Live Preview Cực Đại, Kéo Thả & Pop-out Window** | • Kéo thả trực quan **Logo PNG thật** và **Phụ đề SRT** trực tiếp trên Canvas (`5 · Tự do`), tự ghi nhớ tọa độ phần trăm `(pos_x_pct, pos_y_pct)`.<br>• Hỗ trợ `◀ Ẩn Media`, `Ẩn Cài đặt ▶`, **Chế độ Rạp phim (`🎬 Rạp phim`)**, và **Cửa sổ nổi (`⛶ Cửa sổ lớn`)** kéo sang màn hình phụ.<br>• Đồng bộ mô phỏng **Lật gương ngang (`hflip`)**, **Zoom 1.00x–3.00x** và **Pan X/Y** theo thời gian thực. |
| 🎞️ **Timeline Đa Tầng Kiểu CapCut** | • Hỗ trợ đầy đủ các track Video, Audio, Subtitle và **Image/Logo** (`✂ Tách`, `🗑 Xóa`, kéo giãn thời lượng, nút `➕ Thêm Text` phím tắt `Ctrl + Enter`). |
| 📥 **Auto Downloader (Tải video sạch)** | • Tải video không logo/watermark từ Douyin, TikTok, YouTube Shorts, Facebook Reels, Kuaishou, Bilibili, Instagram...<br>• Hỗ trợ tải hàng loạt nhiều link, chọn độ phân giải hoặc chỉ tải `.mp3`. |
| ✂️ **Smart Silence Removal (Jump-Cut)** | • Dùng FFmpeg `silencedetect` tự động cắt khoảng lặng thừa để tăng nhịp độ và giữ chân người xem. |
| 🧠 **AI Viral Hook 3s & Script Rewriter** | • Tạo câu mở đầu giật gân 3 giây đầu và viết lại kịch bản theo 5 phong cách: Chuẩn 1:1, Viral Hook 3s, Rút gọn súc tích, Kể chuyện kịch tính, Hài hước. |
| 🎵 **Auto BGM & Smart Audio Ducking** | • Chọn 1 file nhạc hoặc thư mục `bgm/` (tự động Shuffle, Loop, Fade-out cuối video).<br>• **Smart Ducking (`sidechaincompress`)**: tự hạ nhạc nền còn 8%–10% khi có lời thoại và nâng lên 25%–30% ở khoảng nghỉ. |
| 🎬 **Phụ đề CapCut Pro Viral** | • 7 Preset: `CapCut Yellow`, `White Stroke`, `Hormozi Bold`, `Neon Glow`, `Cyberpunk Blue`, `Cinema Minimalist`, `Pastel Pink`.<br>• Hỗ trợ ngắt dòng 2–4 từ, chèn Emoji tự động, hiệu ứng Line-by-line hoặc Karaoke từng từ. |
| 🛡️ **Anti-Copyright Engine** | • Preset 1-Click lách bản quyền: `hflip`, Micro-Crop, biến thiên tốc độ (`setpts`), chỉnh màu (`eq`), hạt nhiễu (`noise`), dịch cao độ âm thanh (`asetrate`/`atempo`). |
| 📋 **Bulk Automation Engine** | • Xử lý hàng loạt 3 chế độ: Full Pipeline 4 Bước, Anti-Copyright Reup siêu tốc, Ghép Sub & Voiceover hàng loạt. |
| 🎤 **STT Whisper & 6 Engine Dịch Thuật** | • Faster-Whisper offline (`tiny`, `base`, `small`, `medium`, `large-v3`).<br>• Dịch thuật qua Gemini AI, Microsoft Translator, DeepSeek AI, M2M100 (offline), Zipu AI, Google Translate. |

---

## 🖥️ Yêu cầu hệ thống

| Thành phần | Yêu cầu tối thiểu | Khuyến nghị |
|---|---|---|
| **Hệ điều hành** | Windows 10 / 11 (64-bit) | Windows 11 (64-bit) |
| **Python** | Python 3.10 – 3.13 (kèm Tcl/Tk) | Python 3.11 hoặc 3.12 |
| **Bộ nhớ (RAM)** | 4 GB RAM | 8 GB – 16 GB RAM (khi dùng Whisper Large / OmniVoice / VieNeu) |
| **Ổ cứng trống** | 3 GB trống | 10 GB+ trống (cho `kuden_env` và model AI) |
| **GPU** | Không bắt buộc (chạy CPU) | GPU NVIDIA hỗ trợ CUDA 12.6 (VRAM >= 4 GB cho OmniVoice & Whisper CUDA) |
| **Công cụ ngoài** | `ffmpeg.exe` & `ffprobe.exe` | Đặt trong thư mục gốc project hoặc thêm vào `PATH` |

---

## 🚀 Cài đặt và Khởi động nhanh

### Cách 1: Clone từ GitHub & Cài đặt 1-Click (Khuyến nghị)

1. Clone repository về máy:
   ```bash
   git clone <URL_REPO_CUA_BAN> tiktok
   cd tiktok
   ```
2. Double-click vào **`setup.bat`** để tự động:
   - Tạo môi trường ảo **`kuden_env`** (hỗ trợ Python 3.10–3.13, tránh xung đột thư viện).
   - Cài đặt **PyTorch CUDA 12.6** và toàn bộ thư viện trong `requirements.txt` (bao gồm `faster-whisper`, `vieneu`, `omnivoice`, `demucs`, `customtkinter`, `piper-tts`...).
   - Tạo các thư mục cần thiết (`temp`, `outputs`, `models`, `logs`).
3. Chuẩn bị **FFmpeg**:
   - Tải FFmpeg bản Windows (ví dụ `ffmpeg-release-essentials.zip` từ [ffmpeg.org](https://ffmpeg.org/download.html) hoặc [gyan.dev](https://www.gyan.dev/ffmpeg/builds/)).
   - Copy 2 file **`ffmpeg.exe`** và **`ffprobe.exe`** đặt trực tiếp vào thư mục gốc (cùng cấp với `app.py`) hoặc thêm vào `PATH`.
4. Khởi động ứng dụng:
   ```bat
   run.bat
   ```

> [!TIP]
> Nếu cài đặt thủ công không dùng `setup.bat`:
> ```bat
> python -m venv kuden_env
> kuden_env\Scripts\activate
> pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu126
> pip install -r requirements.txt
> python app.py
> ```
> *(Nếu máy không có GPU NVIDIA, bỏ qua dòng `--index-url .../cu126` và chạy thẳng `pip install -r requirements.txt`.)*

### Cách 2: Nếu tải bản chia sẻ qua Google Drive (`.txt` → `.bat`)

Google Drive thường gắn cờ cảnh báo bảo mật đối với file `.bat`, nên hai script cài đặt/chạy có bản dự phòng tên **`setup.txt`** và **`run.txt`**:
1. Trong File Explorer, bật **View → Show → File name extensions** (hiển thị đuôi file).
2. Đổi tên `setup.txt` ➔ **`setup.bat`** và `run.txt` ➔ **`run.bat`**.
3. Chạy **`setup.bat`** (1 lần đầu) rồi chạy **`run.bat`** mỗi khi sử dụng.

---

## 🗣️ Hướng dẫn Clone Giọng Nói (Voice Cloning)

Phần mềm hỗ trợ **3 phương pháp Clone giọng nói** chạy ngay trên máy cá nhân. Tùy vào phần cứng và nhu cầu, bạn chọn phương pháp phù hợp nhất:

| Engine | Yêu cầu mạng | Định dạng mẫu | Cần file `.txt` (`ref_text`)? | Khuyên dùng khi |
|---|---|---|---|---|
| **OmniVoice** *(Local Server `:8090`)* | Offline (sau khi tải model lần đầu) | `.wav` đặt trong `voices/` | **Có** (tự tạo bằng `gen_ref_text.py`) | Cần độ giống cao, đọc tự nhiên, hỗ trợ **đa giọng nhân vật** |
| **VieNeu-TTS** (`vieneu` / `vieneu_conv`) | Offline (sau khi tải model lần đầu) | `.wav` / `.mp3` / `.flac` | **Không cần** | Muốn clone nhanh từ 1 file mẫu ngay trong UI, không cần bật server |
| **XTTS-v2 / viXTTS** *(Server `:8091`)* | Offline (cần checkpoint `viXTTS` cho tiếng Việt) | `.wav` đặt trong `voices/` | **Không cần** | Người dùng nâng cao muốn dùng Coqui XTTS / checkpoint `viXTTS` riêng |

---

### 1. Chuẩn bị file âm thanh mẫu (Quan trọng nhất để clone giống)

Dù dùng engine nào, chất lượng giọng clone phụ thuộc 80% vào file mẫu đầu vào:
- **Độ dài lý tưởng:** **5 – 10 giây** (nằm trong khoảng **3 – 15 giây**). Quá ngắn (< 3s) model không đủ đặc trưng giọng; quá dài (> 15s) dễ chậm và nặng VRAM.
- **Âm thanh sạch:** Chỉ có **1 người nói**, phát âm rõ ràng, không dính tạp âm, không tiếng vang (echo) và **không có nhạc nền**.
- **Nếu file lấy từ video có nhạc nền:** Bạn có thể tách sạch giọng nói trước bằng **Demucs** tích hợp sẵn (module `engines/demucs_engine.py`) hoặc công cụ tách vocal trước khi cắt lấy đoạn 5–10 giây sạch nhất.
- **Đặt tên file không dấu/gọn gàng** (ví dụ: `giong_nam_tram.wav`, `mc_nu.wav`) để dễ quản lý và chọn trong danh sách.

---

### 2. Clone giọng bằng OmniVoice (Khuyến nghị)

OmniVoice chạy dưới dạng server Flask nội bộ (`omnivoice_server.py`, cổng `8090`). Khi khởi động, server quét toàn bộ cặp `<tên_giọng>.wav` + `<tên_giọng>.txt` trong thư mục `voices/`.

#### Bước 1: Đưa file giọng mẫu vào thư mục `voices/`
- Copy file âm thanh mẫu (`.wav`, `.mp3`, `.m4a`, `.flac`, `.ogg`, `.aac`...) vào thư mục **`voices/`**.
- **Lưu ý:** `omnivoice_server.py` chỉ đọc trực tiếp file `.wav`. Nếu bạn copy `.mp3`/`.m4a`/..., bước chạy `gen_ref_text.py` ở ngay dưới sẽ **tự động chuyển sang `.wav` mono 24kHz** và đổi tên file gốc thành `.orig` để lưu dự phòng.

#### Bước 2: Tạo transcript mẫu (`ref_text` — file `.txt`)
OmniVoice cần file `voices/<tên_giọng>.txt` chứa **chính xác lời thoại** có trong file `.wav` tương ứng để căn chỉnh nhịp điệu và điểm dừng câu (nếu thiếu `.txt`, câu dài có thể bị cắt cụt giữa chừng).

Mở terminal (CMD/PowerShell) tại thư mục gốc và chạy bằng Python của `kuden_env`:

```bat
:: 1. Tự động chuyển định dạng (nếu cần) & tạo .txt cho các giọng MỚI chưa clone
kuden_env\Scripts\python.exe gen_ref_text.py

:: 2. Xem trạng thái các giọng hiện có trong voices/
kuden_env\Scripts\python.exe gen_ref_text.py --status

:: 3. Tạo lại transcript cho 1 giọng cụ thể (tùy chọn)
kuden_env\Scripts\python.exe gen_ref_text.py --only giong_nam_tram --force
```

Các tùy chọn hữu ích khác của `gen_ref_text.py`:
- `--model medium` (mặc định `small`, có thể chọn `tiny` / `base` / `small` / `medium` / `large-v3` để nghe chuẩn hơn).
- `--language vi` (mặc định `vi`; dùng `auto`, `en`, `zh`... nếu giọng mẫu là ngôn ngữ khác).
- `--device cpu` nếu máy không có CUDA hoặc gặp lỗi cuBLAS/cuDNN khi chạy Whisper.

> [!IMPORTANT]
> Sau khi `gen_ref_text.py` chạy xong, hãy **mở file `voices/<tên_giọng>.txt`** để kiểm tra lại chính tả, dấu câu và tên riêng (lưu ở định dạng **UTF-8**). Nếu bạn tự sửa tay file `.txt`, script sẽ tự động ghi nhận vào `voices/.ref_manifest.json` và không ghi đè mất phần bạn đã chỉnh (trừ khi bạn dùng `--force`).

#### Bước 3: Bật OmniVoice Server & Clone trong giao diện App
1. Mở app bằng `run.bat`, chuyển sang tab **`🎙 Bước 3 · Voice`**.
2. Ở cột trái **`🖥 Server Local`**:
   - Chọn thiết bị chạy: **`GPU (cuda)`** (khuyên dùng nếu có card NVIDIA >= 4GB VRAM) hoặc **`CPU`**. *(Lưu ý: nếu thay đổi GPU/CPU, hãy tắt và mở lại app để áp dụng thiết bị mới khi bật server).*
   - Bấm nút **Bật server** và đợi trạng thái chuyển sang **`🟢 OmniVoice: Đang chạy`** (lần đầu tiên sẽ tự tải model `k2-fsa/OmniVoice` từ HuggingFace).
   - *(Hoặc chạy server thủ công từ terminal: `kuden_env\Scripts\python.exe omnivoice_server.py --device cuda:0 --port 8090`).*
3. Ở cột giữa **`Cài đặt TTS Engine`**:
   - Chọn **`Engine:`** là **`omnivoice`**.
   - Trong khung **`🌐 OmniVoice — Server / Cloud`**, giữ `Server URL` là `http://localhost:8090` và bấm **`🔌 Kết nối`** (hoặc **`📋 Xem voice list`**).
   - Toàn bộ các giọng trong `voices/` sẽ xuất hiện ở ô **`Giọng/ID:`** — chọn tên giọng bạn vừa tạo rồi bấm **`▶ Nghe thử`** hoặc **`🎙 Chạy Voiceover — Tạo giọng AI`**.

> [!TIP]
> **Mẹo dùng OmniVoice hiệu quả:**
> - **Thêm giọng mới khi server đang chạy:** `gen_ref_text.py` tự gọi `POST /voices/reload` để nạp giọng mới ngay. Nếu bạn tự tạo file `.wav` + `.txt` bằng tay mà không chạy `gen_ref_text.py`, hãy tắt và bật lại server OmniVoice rồi bấm **`🔌 Kết nối`**.
> - **Đa giọng theo nhân vật (Hội thoại / Review nhiều vai):** Viết phụ đề SRT theo dạng `Tên nhân vật: Lời thoại`, cuộn xuống phần **`🎭 Đa giọng theo nhân vật`** trong panel OmniVoice, bấm **`🔍 Detect nhân vật từ SRT`** rồi gán từng nhân vật với một giọng clone khác nhau trong `voices/`.
> - **Khớp thời lượng video:** Bật **`Bật tự tăng tốc nếu audio dài hơn khung SRT`** ở cột trái (khuyến nghị giới hạn `1.5x–2.0x`) để tránh lấn lời sang câu sau.
> - **Đọc truyện dài:** Tab **`📖 Đọc Story`** dùng chung cấu hình OmniVoice bạn vừa kết nối và tự động ghép nối tiếp tự nhiên (`sequential=True`).
> - **Dọn ổ cứng:** Dùng nút **`🗑 Dọn cache & segment (server)`** khi muốn giải phóng các đoạn audio cache/segment đã sinh trước đó.

---

### 3. Clone giọng nhanh bằng VieNeu-TTS (Không cần Server, Không cần `.txt`)

VieNeu-TTS (`vieneu` / `vieneu_conv`) chạy trực tiếp trong tiến trình Python của app, tối ưu cho tiếng Việt:

1. Ở tab **`🎙 Bước 3 · Voice`**, chọn **`Engine:`** là **`vieneu`**.
2. Dòng **`API Key:`** sẽ hiện thêm nút **`📂`** ở bên phải — bấm **`📂`** để chọn thẳng file audio mẫu (`.wav`, `.mp3`, `.flac`, dài 3–10 giây, ít nhạc nền).
3. Bấm **`▶ Nghe thử`** hoặc **`🎙 Chạy Voiceover — Tạo giọng AI`**. VieNeu sẽ gọi `encode_reference()` để trích xuất đặc trưng giọng từ file mẫu và đọc toàn bộ file SRT theo giọng đó.
4. Nếu muốn **hội thoại đa nhân vật bằng VieNeu**:
   - Viết SRT theo dạng `[Tên]: Lời thoại` hoặc `Tên: Lời thoại`.
   - Chọn **`Engine:`** là **`vieneu_conv`**.
   - Bấm **`🔍 Detect nhân vật từ SRT`**, sau đó với từng nhân vật có thể chọn giọng Preset có sẵn hoặc nhập/chọn đường dẫn `ref_audio` riêng cho từng người.

---

### 4. Clone giọng bằng XTTS-v2 / viXTTS Server (`xtts_server.py`, Tùy chọn nâng cao)

Dành cho người muốn chạy server local bằng Coqui XTTS-v2 hoặc checkpoint cộng đồng **viXTTS** (port `8091`, API tương thích chuẩn job queue):

1. Cài thêm thư viện `coqui-tts` vào `kuden_env`:
   ```bat
   kuden_env\Scripts\python.exe -m pip install "coqui-tts>=0.24.0"
   ```
2. Đặt các file giọng mẫu `.wav` (6–10 giây, sạch tiếng) vào thư mục `voices/` (XTTS **không** cần file `.txt`).
3. Khởi động server:
   - **Với tiếng Việt (bắt buộc dùng checkpoint `viXTTS`, vì XTTS-v2 gốc không hỗ trợ `vi`):**
     ```bat
     kuden_env\Scripts\python.exe xtts_server.py --model-path models/vixtts --config-path models/vixtts/config.json --port 8091
     ```
   - **Với tiếng Anh / Trung / Nhật / Hàn... (dùng XTTS-v2 mặc định):**
     ```bat
     kuden_env\Scripts\python.exe xtts_server.py --port 8091
     ```

---

## 📁 Cấu trúc thư mục chuẩn

```text
tiktok/
├── app.py                     ← Giao diện người dùng chính (CustomTkinter)
├── config.py                  ← Cấu hình mặc định, presets, danh sách giọng & engine
├── pipeline.py                ← Bộ điều phối quy trình tự động 4 bước
├── step1_stt.py               ← Bước 1: Nhận diện giọng nói Faster-Whisper
├── step2_translate.py         ← Bước 2: Dịch thuật AI (Gemini, DeepSeek, M2M100, Edge/Google...)
├── step3_voiceover.py         ← Bước 3: Điều phối TTS & Clone giọng
├── step4_render.py            ← Bước 4: FFmpeg Render 9:16 + Anti-Copyright + Auto BGM Ducking
├── subtitle_effects.py        ← Engine tạo phụ đề CapCut Pro & Viral Subtitles
├── karaoke_align.py           ← Căn chỉnh hiệu ứng Karaoke từng từ
├── batch_engine.py            ← Engine xử lý hàng loạt (Bulk Automation)
├── capcut_layout.py           ← Xử lý bố cục & tỷ lệ khung hình kiểu CapCut
├── media_panel.py             ← Panel quản lý Media trên Tab Dựng
├── live_preview_panel.py      ← Panel Live Preview Canvas & Pop-out
├── timeline_widget.py         ← Widget Timeline đa tầng (Video/Audio/Sub/Image)
├── video_player_widget.py     ← Widget phát video nhúng
├── video_preview_player.py    ← Trình phát preview (VLC)
├── step_story_reader.py       ← Module Đọc Story (.txt/.docx → Audio)
├── step_story_video.py        ← Module Story → Video TikTok
├── step_image_render.py       ← Module dựng video từ Album ảnh (Ken Burns)
├── step_music.py              ← Xử lý nhạc nền & âm thanh
├── demucs_wrapper.py          ← Wrapper tách giọng/nhạc nền bằng Demucs
├── omnivoice_server.py        ← Server Flask OmniVoice local (port 8090)
├── xtts_server.py             ← Server Flask XTTS-v2 / viXTTS local (port 8091)
├── gen_ref_text.py            ← Công cụ tự tạo ref_text (.txt) cho OmniVoice bằng Whisper
├── server_manager.py          ← Quản lý start/stop, PID, Uptime & log server local
├── tts_server_panel.py        ← Widget bật/tắt server local trong GUI
├── ads_config.py              ← Cấu hình banner tài trợ tĩnh
├── updater.py                 ← Kiểm tra phiên bản
├── version.json               ← Phiên bản hiện tại (6.2.1.7)
├── requirements.txt           ← Danh sách thư viện Python
├── setup.bat / setup.txt      ← Script cài đặt môi trường kuden_env
├── run.bat / run.txt          ← Script khởi chạy ứng dụng
├── build.bat                  ← Script đóng gói .exe (PyInstaller)
├── build_installer.bat        ← Script tạo bộ cài đặt Windows (Inno Setup)
├── Installer.iss              ← File cấu hình Inno Setup
├── Kudenkudo.spec             ← File cấu hình PyInstaller
├── voices/                    ← Thư mục chứa file giọng mẫu (.wav + .txt) để Clone giọng
│   ├── README.md
│   └── gen_ref_text.py
└── engines/                   ← Các module engine TTS & tách âm thanh
    ├── edge_engine.py
    ├── azure_engine.py
    ├── elevenlabs_engine.py
    ├── vbee_engine.py
    ├── vieneu_engine.py
    ├── piper_engine.py
    ├── omnivoice_engine.py
    ├── xtts_engine.py
    ├── demucs_engine.py
    ├── demucs_wrapper.py
    ├── eleven_flash_engine.py
    └── omnivoice/
```

---

## 💻 Sử dụng qua dòng lệnh (CLI)

```bash
# Bước 1: Nhận diện giọng nói STT
python step1_stt.py video.mp4 -m small -l zh

# Bước 2: Dịch thuật bằng Gemini AI
python step2_translate.py raw.srt --engine gemini -k AIzaSy...

# Bước 3: Lồng tiếng với Edge-TTS
python step3_voiceover.py vi.srt --voice vi-VN-NamMinhNeural

# Bước 4: Render video 9:16 với phụ đề CapCut, lách bản quyền và nhạc nền
python step4_render.py video.mp4 vi.srt voice.mp3 --anti-copyright --sub-preset capcut_yellow

# Chạy xử lý hàng loạt qua batch_engine.py
python batch_engine.py --mode full --input-dir "D:/videos/raw" --output-dir "D:/videos/output"
```

---

## 🛠️ Hướng dẫn xử lý sự cố thường gặp

1. **Lỗi `Không tìm thấy Python` hoặc `did not find executable at ...\python.exe`:**
   - Chạy lại **`setup.bat`** — script tự phát hiện venv hỏng, dọn sạch và tạo lại `kuden_env` mới tương thích với Python 3.10–3.13 trên máy.
2. **Lỗi `Không tìm thấy FFmpeg / ffprobe`:**
   - Tải FFmpeg bản Windows, giải nén và chép `ffmpeg.exe` + `ffprobe.exe` vào cùng thư mục với `run.bat`.
3. **Lỗi OmniVoice `Không kết nối được` hoặc không thấy giọng vừa thêm:**
   - Kiểm tra xem nút **Bật server** ở cột **`🖥 Server Local`** đã chuyển sang **`🟢 OmniVoice: Đang chạy`** (cổng `8090`) chưa.
   - Đảm bảo file trong `voices/` có đuôi **`.wav`** (không phải `.mp3`/`.m4a` chưa convert) và đã chạy `gen_ref_text.py` để tạo file `.txt` đi kèm. Sau đó bấm lại **`🔌 Kết nối`** (hoặc tắt/bật lại server).
4. **Lỗi CUDA / thiếu VRAM hoặc `cublas64_12.dll`:**
   - Với `gen_ref_text.py`: thêm cờ `--device cpu`.
   - Với OmniVoice Server: chuyển pill **Chạy trên:** sang **`CPU`**, sau đó khởi động lại app trước khi bấm **Bật server**.
5. **Windows SmartScreen chặn `setup.bat` / `run.bat`:**
   - Bấm **More info** ➔ chọn **Run anyway**.

---

## 📝 Nhật ký thay đổi (Changelog)

**v6.2.1.7**
- **⚡ Khắc phục triệt để lỗi liên kết Python & Tự động phục hồi môi trường `kuden_env`**:
  - Kiểm tra khả năng thực thi thực tế của Python venv trong `run.bat` và `setup.bat`, tự tạo lại môi trường nếu bị hỏng liên kết (`did not find executable`).
  - Dùng `--system-site-packages` và điều kiện cài `audioop-lts` chỉ cho Python `>= 3.13`.

**v6.2.1.6**
- **🎯 Khắc phục lỗi kéo thả phụ đề & hiển thị Logo trên Live Preview**:
  - Dùng kích thước Canvas thực tế (`winfo_width()` / `winfo_height()`), mở rộng hit-test padding, luôn giữ Logo/Phụ đề tương tác được trên Canvas và đồng bộ thời lượng Logo theo video.

**v6.2.1.5**
- **🎬 Tự động đồng bộ phụ đề từ Timeline sang Render & sửa tọa độ ASS (`PlayResX`/`PlayResY`)**.

**v6.2.1.4**
- **👁️ Đồng bộ hiển thị Logo & Phụ đề CapCut trên Live Preview Canvas & VLC**.

**v6.2.1.3**
- **🐛 Sửa lỗi khởi động `AttributeError: 'bind_all'` trên CustomTkinter**.

**v6.2.1.2**
- **🗑️ Bộ công cụ quản lý, xóa thẻ Media (Context Menu, phím `Delete`, Dọn sạch Media)**.

**v6.2.1.1**
- **🛡️ Sửa lỗi tương thích PyAV / Faster-Whisper (`metadata_errors` crash)**.

**v6.2.1.0**
- **🎙️ Auto Captions & Text to Subtitles trực tiếp trên Timeline (`🎙️ Auto Sub`)**.

**v6.2.0.9**
- **📺 Mở rộng Live Preview (`◀ Ẩn Media`, `🎬 Rạp phim`, `Ẩn Cài đặt ▶`, `⛶ Cửa sổ lớn` Pop-out)**.

**v6.2.0.8**
- **➕ Nút `➕ Thêm Text` trên Timeline (`Ctrl + Enter`)**.

**v6.2.0.7**
- **🎞️ Track `image` (Logo / Ảnh) trên Timeline đa tầng**.

**v6.2.0.6**
- **👁️ Mô phỏng Lật gương ngang (`hflip`) thời gian thực trên Live Preview**.

**v6.2.0.5**
- **🧠 AI Viral Hook 3s đầu & Script Rewriter (5 phong cách)**.

**v6.2.0.4**
- **✂️ Smart Silence Removal / Jump-Cut tự động**.

**v6.2.0.3**
- **📥 Auto Downloader tải video sạch không logo & tải hàng loạt URL**.

**v6.2.0.2**
- **🔍 Zoom & Pan 9:16 và Kéo thả Logo / Phụ đề trực quan trên Live Preview**.

**v6.2.0.1**
- **🎵 Auto BGM Shuffle & Smart Audio Ducking (`sidechaincompress`)**.

**v6.2.0**
- Ra mắt CapCut Pro Edition với 7 Preset phụ đề, Anti-Copyright Engine và Bulk Automation Engine.

---

*KUDENKUDO VIDEO MASTER PRO v6.2.1.7 (CapCut Pro Edition) — Biến ý tưởng thành video triệu view chỉ trong vài cú nhấp chuột!*
