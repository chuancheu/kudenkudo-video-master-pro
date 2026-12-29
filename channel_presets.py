"""
channel_presets.py — Quản lý Profile Kênh (Channel Presets) 1-Click.

Cho phép lưu trọn bộ cấu hình kênh:
  - Logo (đường dẫn, tỉ lệ, vị trí, lề)
  - Phụ đề (font, cỡ chữ, lề dưới, màu chữ, màu viền, đổ bóng, alignment, bold, viết hoa, nền 9:16)
  - Giọng TTS (engine, voice_id, tốc độ)
  - Nhạc nền & Âm thanh (BGM folder, âm lượng, ducking, tách vocal Demucs, mix ratio, giữ âm gốc)
  - Mức Anti-Copyright (bật/tắt, lật ngang, zoom, speed, lệch màu, noise, pitch)
  - Watermark chữ (nội dung, font, cỡ chữ, màu, độ mờ, vị trí, nền mờ)

Lưu tại: channel_presets.json trong thư mục tool.
"""

from __future__ import annotations
import os
import json
from copy import deepcopy
from typing import Any

from config import BASE_DIR

PRESETS_FILE = os.path.join(BASE_DIR, "channel_presets.json")

# Các key trong vmp_config.json thuộc về một Profile Kênh
PRESET_CFG_KEYS = [
    # Logo
    "logo_path", "logo_scale", "logo_position", "logo_margin_y",
    # Subtitle & Render 9:16
    "font_name", "font_size", "margin_v", "primary_color", "outline_color",
    "shadow", "outline_w", "alignment", "bold", "capitalize", "bg_color",
    # TTS Voice
    "tts_engine", "voice_id", "voice_speed",
    "el_voice_id", "vbee_voice", "cosy_voice",
    # BGM & Audio & Demucs
    "bgm_enabled", "bgm_folder", "bgm_shuffle", "bgm_volume",
    "bgm_ducking", "bgm_duck_volume", "bgm_loop", "bgm_fade_out",
    "keep_orig_audio", "mix_ratio", "separate_vocals", "demucs_model",
    # Anti-Copyright
    "anti_cp_enabled", "anti_cp_hflip", "anti_cp_zoom",
    "anti_cp_speed", "anti_cp_color", "anti_cp_noise", "anti_cp_pitch",
    # Watermark chữ
    "watermark_text", "watermark_font", "watermark_size",
    "watermark_color", "watermark_opacity", "watermark_position", "watermark_box",
]

DEFAULT_CHANNEL_PRESETS: dict[str, dict[str, Any]] = {
    "Kênh Tin Tức": {
        "description": "Phụ đề vàng nổi bật, giọng đọc nhanh rõ ràng, không lách bản quyền mạnh.",
        "logo_path": "",
        "logo_scale": "0.22",
        "logo_position": "top-right",
        "logo_margin_y": "35",
        "font_name": "Arial",
        "font_size": "30",
        "margin_v": "95",
        "primary_color": "&H0000FFFF",   # Vàng nổi bật
        "outline_color": "&H00000000",
        "shadow": "2",
        "outline_w": "3",
        "alignment": "2",
        "bold": True,
        "capitalize": True,
        "bg_color": "1a1a2e",
        "tts_engine": "edge",
        "voice_id": "vi-VN-NamMinhNeural",
        "voice_speed": "+10%",
        "bgm_enabled": True,
        "bgm_volume": 0.18,
        "bgm_ducking": True,
        "bgm_duck_volume": 0.06,
        "keep_orig_audio": True,
        "mix_ratio": "0.25",
        "separate_vocals": True,
        "demucs_model": "htdemucs",
        "anti_cp_enabled": False,
        "anti_cp_hflip": False,
        "anti_cp_zoom": 0.0,
        "anti_cp_speed": 1.0,
        "anti_cp_color": False,
        "anti_cp_noise": False,
        "anti_cp_pitch": 0.0,
        "watermark_text": "@KenhTinTuc",
        "watermark_size": "22",
        "watermark_color": "FFFFFF",
        "watermark_opacity": 0.55,
        "watermark_position": "top-left",
        "watermark_box": True,
    },
    "Kênh Review": {
        "description": "Phụ đề trắng viền đen chuẩn CapCut, tách lời giữ BGM gốc + Anti-Copyright vừa.",
        "logo_path": "",
        "logo_scale": "0.25",
        "logo_position": "bottom",
        "logo_margin_y": "40",
        "font_name": "Cordelia",
        "font_size": "28",
        "margin_v": "80",
        "primary_color": "&H00FFFFFF",
        "outline_color": "&H00000000",
        "shadow": "2",
        "outline_w": "2",
        "alignment": "2",
        "bold": True,
        "capitalize": True,
        "bg_color": "3a3a3a",
        "tts_engine": "edge",
        "voice_id": "vi-VN-HoaiMyNeural",
        "voice_speed": "+5%",
        "bgm_enabled": False,
        "bgm_volume": 0.22,
        "bgm_ducking": True,
        "bgm_duck_volume": 0.08,
        "keep_orig_audio": True,
        "mix_ratio": "0.45",
        "separate_vocals": True,
        "demucs_model": "htdemucs",
        "anti_cp_enabled": True,
        "anti_cp_hflip": True,
        "anti_cp_zoom": 0.05,
        "anti_cp_speed": 1.03,
        "anti_cp_color": True,
        "anti_cp_noise": False,
        "anti_cp_pitch": 0.0,
        "watermark_text": "@ReviewMoiNgay",
        "watermark_size": "24",
        "watermark_color": "FFFFFF",
        "watermark_opacity": 0.5,
        "watermark_position": "bottom-right",
        "watermark_box": False,
    },
    "Kênh Kể Chuyện": {
        "description": "Giọng trầm ấm chậm rãi, nhạc nền tự động ducking sâu, chữ lớn dễ đọc.",
        "logo_path": "",
        "logo_scale": "0.20",
        "logo_position": "top",
        "logo_margin_y": "40",
        "font_name": "Georgia",
        "font_size": "32",
        "margin_v": "110",
        "primary_color": "&H00E8F4FF",
        "outline_color": "&H00000000",
        "shadow": "3",
        "outline_w": "2",
        "alignment": "2",
        "bold": True,
        "capitalize": True,
        "bg_color": "121212",
        "tts_engine": "edge",
        "voice_id": "vi-VN-HoaiMyNeural",
        "voice_speed": "-5%",
        "bgm_enabled": True,
        "bgm_volume": 0.28,
        "bgm_ducking": True,
        "bgm_duck_volume": 0.07,
        "keep_orig_audio": False,
        "mix_ratio": "0.15",
        "separate_vocals": False,
        "demucs_model": "htdemucs",
        "anti_cp_enabled": False,
        "anti_cp_hflip": False,
        "anti_cp_zoom": 0.0,
        "anti_cp_speed": 1.0,
        "anti_cp_color": False,
        "anti_cp_noise": False,
        "anti_cp_pitch": 0.0,
        "watermark_text": "@KeChuyenDem",
        "watermark_size": "22",
        "watermark_color": "FFD580",
        "watermark_opacity": 0.6,
        "watermark_position": "bottom-center",
        "watermark_box": False,
    },
}


def load_presets() -> dict[str, dict[str, Any]]:
    """Đọc toàn bộ Channel Presets từ channel_presets.json (tạo mặc định nếu chưa có)."""
    if not os.path.exists(PRESETS_FILE):
        presets = deepcopy(DEFAULT_CHANNEL_PRESETS)
        save_presets(presets)
        return presets
    try:
        with open(PRESETS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and data:
            return data
    except Exception:
        pass
    return deepcopy(DEFAULT_CHANNEL_PRESETS)


def save_presets(presets: dict[str, dict[str, Any]]) -> None:
    """Lưu dictionary Channel Presets ra channel_presets.json."""
    with open(PRESETS_FILE, "w", encoding="utf-8") as f:
        json.dump(presets, f, indent=2, ensure_ascii=False)


def list_preset_names() -> list[str]:
    return list(load_presets().keys())


def get_preset(name: str) -> dict[str, Any] | None:
    return load_presets().get(name)


def save_preset(name: str, data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    name = name.strip()
    if not name:
        raise ValueError("Tên Profile kênh không được để trống.")
    presets = load_presets()
    presets[name] = deepcopy(data)
    save_presets(presets)
    return presets


def delete_preset(name: str) -> dict[str, dict[str, Any]]:
    presets = load_presets()
    if name in presets:
        del presets[name]
        save_presets(presets)
    return presets


def extract_preset_from_cfg(cfg: dict[str, Any], extra: dict[str, Any] | None = None, description: str = "") -> dict[str, Any]:
    """Trích xuất các thông số kênh từ dict config hiện tại."""
    out: dict[str, Any] = {}
    if description:
        out["description"] = description
    for k in PRESET_CFG_KEYS:
        if k in cfg:
            out[k] = deepcopy(cfg[k])
    if extra:
        for k, v in extra.items():
            out[k] = deepcopy(v)
    return out


def apply_preset_to_cfg(cfg: dict[str, Any], preset_data: dict[str, Any]) -> dict[str, Any]:
    """Áp dụng dữ liệu của 1 preset vào dict config (in-place và trả về cfg)."""
    for k in PRESET_CFG_KEYS:
        if k in preset_data:
            cfg[k] = deepcopy(preset_data[k])
    return cfg
