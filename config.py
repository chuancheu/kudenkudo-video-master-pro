"""
config.py — Cấu hình toàn cục, load/save JSON, helpers chuyển đổi màu sắc.
"""

import os, json

BASE_DIR    = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(BASE_DIR, "vmp_config.json")

DEFAULT_CFG: dict = {
    # STT
    "source_lang":    "zh-CN",
    "whisper_model":  "base",
    "stt_preprocess": True,
    "stt_smart_split": True,
    "stt_max_words":  12,
    "stt_ai_correct": False,
    "stt_min_silence_ms": 500,
    "stt_speech_pad_ms":  200,
    "stt_condition_prev": False,
    # Gemini translate
    "gemini_key":     "",
    "gemini_model":   "gemini-2.0-flash",
    # Translate engine chọn
    "translate_engine": "gemini",
    # Microsoft Translator
    "ms_key":     "",
    "ms_region":  "eastasia",
    # DeepSeek
    "deepseek_key":   "",
    "deepseek_model": "deepseek-chat",
    # M2M100 offline
    "m2m_model":  "facebook/m2m100_418M",
    # Zipu
    "zipu_key":   "",
    # Voice / TTS
    "tts_engine":     "edge",
    "voice_id":       "vi-VN-HoaiMyNeural",
    "voice_speed":    "+0%",
    "tts_api_key":    "",
    # Azure TTS
    "az_tts_region":  "eastasia",
    # ElevenLabs
    "el_voice_id":    "",
    "el_model":       "eleven_multilingual_v2",
    "el_stability":   0.5,
    "el_similarity":  0.75,
    # Vbee TTS
    "vbee_app_id":    "",
    "vbee_token":     "",
    "vbee_mode":      "realtime",   # "realtime" (1 giọng, nhanh) hoặc "batch" (toàn bộ giọng)
    "vbee_voice":     "",
    # CosyVoice
    "cosy_url":       "http://localhost:9880",
    "cosy_voice":     "Vietnamese_Female",
    "cosy_ref_audio": "",
    # VITS
    "vits_model":     "",
    "vits_config":    "",
    "vits_speaker":   "0",
    # Piper
    "piper_model":    "",
    "piper_exe":      "piper",
    "piper_length":   1.0,
    # Subtitle style — Cordelia / 9:16
    "font_name":      "Cordelia",
    "font_size":      "28",
    "margin_v":       "80",
    "primary_color":  "&H00FFFFFF",
    "outline_color":  "&H00000000",
    "shadow":         "2",
    "outline_w":      "2",
    "alignment":      "2",
    "bold":           True,
    "capitalize":     True,
    # Render 9:16
    "bg_color":       "3a3a3a",
    # Logo
    "logo_path":      "",
    "logo_scale":     "0.25",
    "logo_position":  "bottom",
    "logo_margin_y":  "40",
    # Export
    "mix_ratio":      "0.4",
    "orig_volume":    0.4,
    "voice_volume":   1.0,
    "keep_orig_audio": True,
    "crf":            "22",
    "video_preset":   "fast",
    "audio_bitrate":  "192k",
    # Anti-Copyright / Reup Tools
    "anti_cp_enabled":   False,
    "anti_cp_hflip":     False,
    "anti_cp_zoom":      0.0,
    "anti_cp_speed":     1.0,
    "anti_cp_color":     False,
    "anti_cp_noise":     False,
    "anti_cp_pitch":     0.0,
    # Auto BGM & Smart Ducking
    "bgm_enabled":       False,
    "bgm_file":          "",
    "bgm_folder":        os.path.join(BASE_DIR, "bgm"),
    "bgm_shuffle":       True,
    "bgm_volume":        0.25,
    "bgm_ducking":       True,
    "bgm_duck_volume":   0.08,
    "bgm_loop":          True,
    "bgm_fade_out":      2.0,
    # Paths
    "ffmpeg_path":    "ffmpeg",
    "ffprobe_path":   "ffprobe",
    "output_dir":     "",
}

LANG_MAP: dict = {
    "Trung Quốc (zh-CN)":  ("zh",   "zh-CN"),
    "Anh (en)":             ("en",   "en"),
    "Nhật (ja)":            ("ja",   "ja"),
    "Hàn (ko)":             ("ko",   "ko"),
    "Pháp (fr)":            ("fr",   "fr"),
    "Đức (de)":             ("de",   "de"),
    "Tây Ban Nha (es)":     ("es",   "es"),
    "Ý (it)":               ("it",   "it"),
    "Nga (ru)":             ("ru",   "ru"),
    "Thái (th)":            ("th",   "th"),
    "Tự động (auto)":       ("auto", "auto"),
}

LANG_LABELS    = list(LANG_MAP.keys())
LOGO_POSITIONS = ["bottom", "top", "top-left", "top-right"]
GEMINI_MODELS    = ["gemini-2.0-flash", "gemini-1.5-flash", "gemini-1.5-pro"]
DEEPSEEK_MODELS  = ["deepseek-chat", "deepseek-reasoner"]
M2M_MODELS       = ["facebook/m2m100_418M", "facebook/m2m100_1.2B"]
TRANSLATE_ENGINES = {
    "gemini":    "Gemini AI (Google)",
    "microsoft": "Microsoft Translator",
    "deepseek":  "DeepSeek AI",
    "m2m100":    "M2M100 (Offline)",
    "zipu":      "Zipu AI",
    "google":    "Google Translate (miễn phí)",
}
def get_installed_fonts() -> list[str]:
    """Lấy danh sách font đã cài trên hệ thống (ưu tiên các font phổ biến lên đầu)."""
    base = [
        "Arial", "Tahoma", "Times New Roman", "Verdana", "Impact",
        "Georgia", "Calibri", "Segoe UI", "Trebuchet MS", "Courier New",
    ]
    found: set[str] = set()
    if os.name == "nt":
        try:
            import winreg
            for hive, sub in [
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"),
                (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"),
            ]:
                try:
                    with winreg.OpenKey(hive, sub) as k:
                        i = 0
                        while True:
                            try:
                                name, _, _ = winreg.EnumValue(k, i)
                                i += 1
                                clean = name.split("(")[0].strip()
                                if clean and not clean.startswith("@"):
                                    found.add(clean)
                            except OSError:
                                break
                except OSError:
                    pass
        except Exception:
            pass
    ordered = [f for f in base if not found or f in found or f in ("Arial", "Tahoma", "Impact", "Times New Roman")]
    for f in sorted(found):
        if f not in ordered:
            ordered.append(f)
    return ordered or base


FONTS = get_installed_fonts()

# TTS engines
TTS_ENGINE_LIST = ["edge", "azure", "cosyvoice", "elevenlabs", "vits", "piper"]
TTS_ENGINE_LABELS = {
    "edge":       "Edge-TTS (Microsoft, mien phi)",
    "azure":      "Azure Neural TTS (cao cap)",
    "cosyvoice":  "CosyVoice (Alibaba, clone giong)",
    "elevenlabs": "ElevenLabs (chat luong hang dau)",
    "vits":       "VITS (offline, local model .pth)",
    "piper":      "Piper (offline, nhanh, .onnx)",
}
AZURE_TTS_VOICES_VI = [
    "vi-VN-HoaiMyNeural", "vi-VN-NamMinhNeural",
    "vi-VN-HoaiMyNeural", "vi-VN-NamMinhNeural",
]
ELEVENLABS_MODELS = [
    "eleven_multilingual_v2", "eleven_turbo_v2_5",
    "eleven_monolingual_v1", "eleven_multilingual_v1",
]


def label_from_google_code(code: str) -> str:
    for label, (_, gc) in LANG_MAP.items():
        if gc == code:
            return label
    return LANG_LABELS[0]


def load_config() -> dict:
    cfg = dict(DEFAULT_CFG)
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, encoding="utf-8") as f:
                saved = json.load(f)
            cfg.update(saved)
        except Exception:
            pass
    return cfg


def save_config(cfg: dict) -> None:
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)


def hex_to_ass(hex_color: str) -> str:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return "&H00FFFFFF"
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H00{b}{g}{r}"


def ass_to_hex(ass: str) -> str:
    a = ass.replace("&H", "").replace("&h", "")
    if len(a) == 8:
        b, g, r = a[2:4], a[4:6], a[6:8]
        return f"#{r}{g}{b}"
    return "#FFFFFF"
