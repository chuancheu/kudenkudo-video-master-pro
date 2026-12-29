# ⚡ KUDENKUDO VIDEO MASTER PRO

**All-in-One Automated Short-Form Video Production Suite (TikTok / Reels / YouTube Shorts) built with Python & CustomTkinter.**

End-to-end automated workflow: **Watermark-Free Video Downloader → Vocal/BGM Separation (Demucs) → High-Accuracy Whisper STT → AI Translation & Script Rewriting → Multi-Engine AI Voiceover → Long-to-Short Auto Clipper (9:16) → CapCut Pro Subtitles & Live Preview Timeline → Anti-Copyright DSP → Auto BGM & Smart Audio Ducking → AI Title/Caption/Hashtag & Thumbnail Hook Generator → Bulk Batch Processing with 1-Click Channel Presets.**

> ⚠️ **COMMUNITY NOTICE:**
> This project is developed and shared **free of charge** for the community under the **MIT License** ([LICENSE](LICENSE)).
> - **Facebook:** CHUANCHEU
> - **TikTok / YouTube / Telegram:** KUDENKUDO

---

## ✨ Key Features

### 1. 🎙️ High-Accuracy Speech-to-Text (STT) & Demucs Vocal Separation
- **FFmpeg Audio Pre-processing**: Automatically extracts 16 kHz mono WAV, applies speech bandpass filtering (`80–8000 Hz`), light denoising (`afftdn`), and loudness normalization (`loudnorm`) before feeding into Faster-Whisper.
- **Smart Sentence Splitting (`word_timestamps`)**: Automatically splits long Whisper segments into concise SRT lines based on punctuation, natural pauses, and configurable max words/characters per line for TikTok/Shorts.
- **AI Post-Correction**: Uses Gemini or DeepSeek to proofread raw SRT transcripts for homophones, proper nouns, and punctuation while preserving exact timestamps.
- **1-Click Vocal Removal & Original BGM/SFX Retention (`demucs_wrapper.py`)**: Runs Demucs safely via subprocess (supports `htdemucs`, `htdemucs_ft`, `mdx_extra` with automatic CUDA detection), stripping original speech while keeping background music and sound effects intact for mixing with dubbed voiceovers.

### 2. 🤖 AI & Bulk Automation Suite
- **✂️ Long-to-Short Auto Clipper (`long_to_short.py`)**: Input long podcasts, livestreams, or review videos → Whisper transcribes the full audio → AI (Gemini / DeepSeek / Heuristic) selects top 30–60s climax segments → automatically cuts clips, shifts SRT timestamps to `00:00:00`, and renders 9:16 shorts with burned-in subtitles.
- **📺 1-Click Channel Presets (`channel_presets.py`)**: Save and switch complete channel profiles (Logo, subtitle position/font/colors, TTS voice, BGM & Ducking, Demucs, Anti-Copyright, Text Watermark) in 1 click (e.g., *News Channel*, *Review Channel*, *Storytelling Channel*), shared across **Pipeline** and **Batch**.
- **🏷️ AI SEO & Thumbnail Hook Generator (`ai_metadata.py`)**: Generates platform-optimized **Title + Caption + Hashtags** for **TikTok**, **Facebook/IG Reels**, and **YouTube Shorts** from your script/SRT, and automatically picks the sharpest, best-lit video frame to render a bold **Hook** thumbnail (`_thumb.jpg`).
- **📋 Bulk Automation Engine (`batch_engine.py`)**: Scans folders, supports 1-Click Channel Presets, 1-Click Demucs, optional automatic AI SEO & Thumbnail generation per video, fault-tolerant queue execution, and real-time ETA tracking.

### 3. 🎬 Video Editing, CapCut Pro Subtitles & Live Preview
- **Multi-Track Timeline & Live Preview**: Drag-and-drop PNG Logo and SRT Subtitles directly on the preview canvas; supports Zoom/Pan, 9:16 Fit/Fill modes, Cinema Mode, Pop-out Preview Window, and Timeline Auto Captions.
- **CapCut Pro Subtitles**: Automatically discovers installed Windows system fonts, supports custom text/outline colors, semi-transparent background boxes (`BorderStyle=3`), 7 built-in viral presets, and word-by-word Karaoke highlighting.
- **Anti-Copyright Engine & Auto BGM Ducking**: Horizontal flip, micro-crop/zoom, speed/color/noise adjustments, and pitch shifting; auto-loops background music from `bgm/` with FFmpeg `sidechaincompress` ducking during speech.
- **Multi-Engine Translation & TTS**:
  - *Translation*: Gemini AI, DeepSeek, Microsoft Translator, M2M100 (offline), Zipu AI, Google Translate.
  - *TTS*: Edge-TTS, Azure Neural TTS, ElevenLabs, VieNeu-TTS (offline/voice cloning), OmniVoice (local server), Piper TTS, Vbee, VITS.

---

## 🖥️ System Requirements

| Component | Minimum | Recommended |
|---|---|---|
| **OS** | Windows 10 / 11 (64-bit) | Windows 11 (64-bit) |
| **Python** | 3.10 – 3.13 | 3.11 or 3.12 |
| **RAM** | 4 GB | 8 GB – 16 GB |
| **GPU** | Optional (CPU supported) | NVIDIA CUDA GPU (accelerates Whisper, Demucs & Render) |
| **FFmpeg** | `ffmpeg` & `ffprobe` in project root or `PATH` | Included / configured |

---

## 🚀 Installation & Quick Start

### Clone from GitHub
```bash
git clone https://github.com/chuancheu/kudenkudo-video-master-pro.git
cd kudenkudo-video-master-pro
```

1. **Automated Setup (Windows)**:
   Run `setup.bat` to create the `kuden_env` virtual environment and install dependencies from `requirements.txt`.
   *(Note: If downloaded from Google Drive as `setup.txt` / `run.txt`, rename `.txt` back to `.bat` before running).*
2. **Manual Setup via pip**:
   ```bash
   python -m venv kuden_env
   kuden_env\Scripts\activate
   pip install -r requirements.txt
   ```
3. **FFmpeg Binaries**:
   Place `ffmpeg.exe` and `ffprobe.exe` in the project root directory (or ensure they are available in your system `PATH`).
4. **Launch the Application**:
   ```bash
   run.bat
   # or:
   kuden_env\Scripts\python.exe app.py
   ```

---

## 📁 Repository Structure



```text
kudenkudo-video-master-pro/
├── LICENSE                    ← MIT License
├── README.md                  ← Project documentation
├── .gitignore                 ← Excludes venv, models, outputs, binaries, and local configs
├── requirements.txt           ← Python dependencies
├── env.example                ← Environment variable template
├── setup.bat / run.bat        ← Windows setup & launch scripts
├── app.py                     ← Main GUI application (CustomTkinter)
├── config.py                  ← Default config, system font discovery, color helpers
├── pipeline.py                ← 4-step pipeline orchestrator (Demucs → STT → Translate → TTS → Render)
├── batch_engine.py            ← Bulk batch processing engine
├── channel_presets.py         ← 1-Click Channel Presets manager
├── long_to_short.py           ← Long-to-Short Auto Clipper
├── ai_metadata.py             ← AI Title, Caption, Hashtag & Hook Thumbnail generator
├── demucs_wrapper.py          ← Safe Windows subprocess wrapper for Demucs
├── step1_stt.py               ← Step 1: Whisper STT + FFmpeg pre-processing + Smart Split + AI Proofread
├── step2_translate.py         ← Step 2: Multi-engine translation & script rewriting
├── step3_voiceover.py         ← Step 3: Multi-engine AI voiceover
├── step4_render.py            ← Step 4: FFmpeg 9:16 render, ASS subtitles, BGM ducking, Anti-Copyright
├── subtitle_effects.py        ← CapCut Pro subtitle presets & emoji injection
├── karaoke_align.py           ← Word-level timing alignment for Karaoke
├── timeline_widget.py         ← Multi-track timeline widget
├── live_preview_panel.py      ← Real-time drag-and-drop Live Preview canvas
├── media_panel.py             ← Media asset manager
├── video_player_widget.py     ← Video preview player (VLC / Canvas)
├── step_image_render.py       ← Image slideshow to video (Ken Burns)
├── step_story_reader.py       ← Text/DOCX story reader to audio
├── step_story_video.py        ← Story text + images + subtitles to video
├── sfx_library.py             ← Sound effects (SFX) library helper
├── server_manager.py          ← Local TTS server manager
├── tts_server_panel.py        ← Local TTS server UI panel
├── omnivoice_server.py        ← Local OmniVoice server
├── xtts_server.py             ← Local XTTS server
├── updater.py & version.json  ← Version check & updater
├── assets/                    ← UI logos and image assets
└── engines/                   ← Engine adapters (Demucs, Edge, Azure, ElevenLabs, Piper, VieNeu, etc.)
```

---

## 💻 CLI Usage

```bash
# Step 1: Whisper STT with audio pre-processing & smart line splitting
python step1_stt.py video.mp4 -m small -l zh

# Step 2: Translate SRT using Gemini AI
python step2_translate.py raw.srt --engine gemini -k YOUR_GEMINI_KEY

# Step 3: Generate voiceover with Edge-TTS
python step3_voiceover.py vi.srt --voice vi-VN-NamMinhNeural

# Step 4: Render 9:16 video with CapCut subtitles & Anti-Copyright
python step4_render.py video.mp4 vi.srt voice.mp3 --anti-copyright --sub-preset capcut_yellow
```

---

## 📄 License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.
