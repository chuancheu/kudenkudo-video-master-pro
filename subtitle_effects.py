"""
subtitle_effects.py — Bộ công cụ xử lý phụ đề thông minh kiểu CapCut
===================================================================
1. Bộ Preset Style phụ đề CapCut 1-Click (Viral, Neon, Minimal Box, Alert...)
2. Tự động ngắt dòng ngắn (Short Captions 2-4 từ/dòng chuẩn TikTok/Shorts)
3. Tự động chèn Emoji thông minh theo ngữ cảnh (Auto-Emoji)
"""
from __future__ import annotations
import os, re
from pathlib import Path
import pysubs2

# ──────────────────────────────────────────────────────────────────────────────
# 1. BỘ PRESET PHỤ ĐỀ CAPCUT 1-CLICK
# ──────────────────────────────────────────────────────────────────────────────
CAPCUT_SUBTITLE_PRESETS: dict[str, dict] = {
    "Tùy chỉnh": {},
    "🟡 CapCut Vàng Viền Đen (Viral / Hormozi)": {
        "primary_color": "#FFE600",
        "outline_color": "#000000",
        "font_size": 30,
        "bold": True,
        "shadow": 2,
        "outline_w": 3,
        "bg_box": False,
        "bg_color": "#000000",
        "bg_opacity": 0.5,
        "bg_margin_v": 40,
    },
    "🟢 CapCut Xanh Neon (Cyberpunk / Tech)": {
        "primary_color": "#00FFCC",
        "outline_color": "#050B14",
        "font_size": 30,
        "bold": True,
        "shadow": 3,
        "outline_w": 3,
        "bg_box": False,
        "bg_color": "#000000",
        "bg_opacity": 0.5,
        "bg_margin_v": 40,
    },
    "⬛ CapCut Hộp Nền Đen (Minimal Box)": {
        "primary_color": "#FFFFFF",
        "outline_color": "#000000",
        "font_size": 26,
        "bold": True,
        "shadow": 0,
        "outline_w": 1,
        "bg_box": True,
        "bg_color": "#000000",
        "bg_opacity": 0.70,
        "bg_margin_v": 45,
    },
    "🔴 CapCut Đỏ Bùng Nổ (Breaking / Alert)": {
        "primary_color": "#FF2A4D",
        "outline_color": "#FFFFFF",
        "font_size": 32,
        "bold": True,
        "shadow": 2,
        "outline_w": 2,
        "bg_box": False,
        "bg_color": "#000000",
        "bg_opacity": 0.5,
        "bg_margin_v": 40,
    },
    "⚪ CapCut Trắng Tinh Tế (Clean Aesthetic)": {
        "primary_color": "#FFFFFF",
        "outline_color": "#141418",
        "font_size": 28,
        "bold": True,
        "shadow": 2,
        "outline_w": 2,
        "bg_box": False,
        "bg_color": "#000000",
        "bg_opacity": 0.5,
        "bg_margin_v": 40,
    },
    "🟣 CapCut Tím Mộng Mơ (Dreamy Aesthetic)": {
        "primary_color": "#E879F9",
        "outline_color": "#3B0764",
        "font_size": 28,
        "bold": True,
        "shadow": 2,
        "outline_w": 3,
        "bg_box": False,
        "bg_color": "#000000",
        "bg_opacity": 0.5,
        "bg_margin_v": 40,
    },
    "🔵 CapCut Xanh Dương (Ocean Vibes)": {
        "primary_color": "#38BDF8",
        "outline_color": "#082F49",
        "font_size": 29,
        "bold": True,
        "shadow": 2,
        "outline_w": 2,
        "bg_box": False,
        "bg_color": "#000000",
        "bg_opacity": 0.5,
        "bg_margin_v": 40,
    },
}


def apply_preset_to_style(preset_name: str, base_style: "SubtitleStyle") -> "SubtitleStyle":
    """Áp dụng các thông số từ preset CapCut vào SubtitleStyle."""
    import copy
    from config import hex_to_ass
    style = copy.copy(base_style)
    preset = CAPCUT_SUBTITLE_PRESETS.get(preset_name)
    if not preset:
        for k, v in CAPCUT_SUBTITLE_PRESETS.items():
            if preset_name.lower() in k.lower():
                preset = v
                break
    if not preset:
        return style
    if "primary_color" in preset:
        style.primary_color = hex_to_ass(preset["primary_color"])
    if "outline_color" in preset:
        style.outline_color = hex_to_ass(preset["outline_color"])
    if "font_size" in preset:
        style.font_size = int(preset["font_size"])
    if "bold" in preset:
        style.bold = bool(preset["bold"])
    if "shadow" in preset:
        style.shadow = int(preset["shadow"])
    if "outline_w" in preset:
        style.outline = int(preset["outline_w"])
    if "bg_box" in preset:
        style.bg_box = bool(preset["bg_box"])
    if "bg_color" in preset:
        style.bg_color = preset["bg_color"].lstrip("#")
    if "bg_opacity" in preset:
        style.bg_opacity = float(preset["bg_opacity"])
    if "bg_margin_v" in preset:
        style.bg_margin_v = int(preset["bg_margin_v"])
    return style


# ──────────────────────────────────────────────────────────────────────────────
# 2. TỰ ĐỘNG NGẮT DÒNG NGẮN (2-4 TỪ / CÂU)
# ──────────────────────────────────────────────────────────────────────────────
def split_srt_to_short_phrases(
    srt_path: str,
    output_path: str | None = None,
    max_words: int = 3,
    min_words: int = 2,
) -> tuple[str, int, int]:
    """
    Đọc file SRT, phân tách các câu dài thành các cụm từ ngắn 2-4 từ.
    Thời gian (start, end) được phân bổ theo tỷ lệ độ dài ký tự của từng cụm từ.
    
    Trả về: (đường dẫn file mới, số dòng cũ, số dòng mới)
    """
    if not os.path.isfile(srt_path):
        raise FileNotFoundError(f"Không tìm thấy file SRT: {srt_path}")

    subs = pysubs2.load(srt_path, encoding="utf-8")
    old_count = len(subs)
    new_events: list[pysubs2.SSAEvent] = []

    for ev in subs:
        raw_text = ev.plaintext.strip()
        if not raw_text:
            continue

        words = raw_text.split()
        if len(words) <= max_words:
            new_events.append(ev)
            continue

        # Gom nhóm từ: mỗi nhóm có khoảng max_words từ
        chunks: list[list[str]] = []
        i = 0
        n_words = len(words)
        while i < n_words:
            remaining = n_words - i
            # Nếu còn lại ít hơn hoặc bằng max_words, lấy hết
            if remaining <= max_words:
                chunks.append(words[i:])
                break
            # Nếu sau khi lấy max_words mà chỉ còn sót lại 1 từ thì lấy max_words - 1
            if remaining == max_words + 1:
                take = max(min_words, max_words - 1)
            else:
                take = max_words
            chunks.append(words[i:i + take])
            i += take

        chunk_texts = [" ".join(c) for c in chunks]
        total_chars = sum(max(1, len(t)) for t in chunk_texts)
        total_duration = max(100, ev.end - ev.start)

        cur_start = ev.start
        for idx, text in enumerate(chunk_texts):
            if idx == len(chunk_texts) - 1:
                cur_end = ev.end
            else:
                dur = int(round(total_duration * (len(text) / total_chars)))
                cur_end = min(ev.end, cur_start + max(100, dur))

            new_ev = pysubs2.SSAEvent(
                start=cur_start,
                end=cur_end,
                text=text,
                style=ev.style,
            )
            new_events.append(new_ev)
            cur_start = cur_end

    new_subs = pysubs2.SSAFile()
    new_subs.styles = subs.styles
    new_subs.events = new_events

    if not output_path:
        base, ext = os.path.splitext(srt_path)
        output_path = f"{base}_short{ext}"

    new_subs.save(output_path, encoding="utf-8")
    return output_path, old_count, len(new_events)


# ──────────────────────────────────────────────────────────────────────────────
# 3. TỰ ĐỘNG CHÈN EMOJI THÔNG MINH
# ──────────────────────────────────────────────────────────────────────────────
EMOJI_KEYWORDS: list[tuple[list[str], str]] = [
    # Tiền tệ, tài chính
    (["tiền", "money", "đô", "usd", "tài chính", "thu nhập", "lương", "tỷ", "triệu phú", "tỷ phú", "lợi nhuận", "giàu"], "💰"),
    # Nhiệt huyết, bùng nổ
    (["cháy", "lửa", "fire", "hot", "nóng", "bùng nổ", "sôi động"], "🔥"),
    # Thời gian, tốc độ
    (["thời gian", "time", "đồng hồ", "nhanh", "chậm", "chờ", "phút", "giây", "hôm nay", "ngày mai"], "⏰"),
    # Tình yêu, trái tim
    (["yêu", "love", "thương", "crush", "trái tim", "tình cảm", "hạnh phúc", "cưới"], "❤️"),
    # Ý tưởng, tư duy, trí tuệ
    (["ý tưởng", "idea", "suy nghĩ", "nghĩ", "não", "brain", "thông minh", "bí quyết", "mẹo", "chiến lược"], "💡"),
    # Cảnh báo, nguy hiểm
    (["nguy hiểm", "cảnh báo", "warning", "chú ý", "lưu ý", "cẩn thận", "tai nạn", "sai lầm", "đừng"], "⚠️"),
    # Thành công, chiến thắng
    (["thành công", "chiến thắng", "win", "vô địch", "top 1", "hạng nhất", "đỉnh", "xuất sắc", "thưởng"], "🏆"),
    # Tăng trưởng, mục tiêu
    (["tăng trưởng", "phát triển", "mục tiêu", "bay", "phóng", "vượt bậc", "tiến bộ"], "🚀"),
    # Sốc, bất ngờ
    (["sốc", "bất ngờ", "ngạc nhiên", "không thể tin", "kinh ngạc", "choáng"], "😱"),
    # Bí mật
    (["bí mật", "secret", "im lặng", "đừng nói", "riêng tư", "hé lộ"], "🤫"),
    # Sách vở, học tập
    (["học", "sách", "book", "nghiên cứu", "kiến thức", "đọc sách", "trường học"], "📚"),
    # Âm nhạc
    (["nhạc", "music", "hát", "bài hát", "giai điệu", "âm thanh"], "🎵"),
    # Đồ ăn, ăn uống
    (["ăn", "uống", "food", "món ngon", "nấu", "ẩm thực", "nhà hàng", "bánh"], "🍔"),
    # Nhà cửa, bất động sản
    (["nhà", "house", "phòng", "căn hộ", "biệt thự", "đất", "bất động sản"], "🏠"),
    # Công nghệ, điện thoại
    (["điện thoại", "phone", "app", "ứng dụng", "công nghệ", "máy tính", "ai", "robot"], "📱"),
    # Xe cộ
    (["xe", "car", "oto", "lái xe", "giao thông", "chạy xe"], "🚗"),
    # Sức khỏe, thể thao
    (["sức khỏe", "tập gym", "thể thao", "fitness", "bệnh", "thuốc", "bác sĩ"], "💪"),
    # Trẻ em, gia đình
    (["gia đình", "bố mẹ", "con", "trẻ em", "em bé", "baby"], "👶"),
    # Khóc, buồn
    (["buồn", "khóc", "đau", "thất bại", "mất mát", "tiếc"], "😭"),
    # Cười, vui vẻ
    (["cười", "vui", "hài", "funny", "vui vẻ", "thú vị"], "😂"),
    # Ngủ, mệt mỏi
    (["ngủ", "mệt", "mỏi", "nghỉ", "đêm", "khuya"], "😴"),
    # Mặt trời, buổi sáng
    (["sáng", "mặt trời", "nắng", "bình minh"], "☀️"),
    # Mặt trăng, bóng tối
    (["tối", "mặt trăng", "trăng", "sao", "bóng tối"], "🌙"),
    # Trái đất, thế giới
    (["thế giới", "world", "trái đất", "toàn cầu", "quốc tế"], "🌍"),
]


def add_auto_emojis_to_srt(
    srt_path: str,
    output_path: str | None = None,
) -> tuple[str, int]:
    """
    Quét nội dung SRT và tự động chèn Emoji thích hợp vào từng dòng phụ đề.
    Mỗi câu chỉ chèn tối đa 1-2 emoji phù hợp nhất để giữ phụ đề sạch đẹp.
    
    Trả về: (đường dẫn file mới, số dòng được thêm emoji)
    """
    if not os.path.isfile(srt_path):
        raise FileNotFoundError(f"Không tìm thấy file SRT: {srt_path}")

    subs = pysubs2.load(srt_path, encoding="utf-8")
    modified_count = 0

    for ev in subs:
        text = ev.plaintext.strip()
        if not text:
            continue

        lower = text.lower()
        matched_emoji: str | None = None

        # Kiểm tra nếu câu đã có emoji thì bỏ qua
        has_existing_emoji = any(ord(char) > 0x1F000 for char in text)
        if has_existing_emoji:
            continue

        for keywords, emoji in EMOJI_KEYWORDS:
            # So khớp từ nguyên vẹn hoặc cụm từ
            for kw in keywords:
                pattern = r"(?i)\b" + re.escape(kw) + r"\b"
                if re.search(pattern, lower):
                    matched_emoji = emoji
                    break
            if matched_emoji:
                break

        if matched_emoji:
            # Gắn emoji ở cuối câu kèm khoảng trắng
            ev.text = f"{text} {matched_emoji}"
            modified_count += 1

    if not output_path:
        base, ext = os.path.splitext(srt_path)
        output_path = f"{base}_emoji{ext}"

    subs.save(output_path, encoding="utf-8")
    return output_path, modified_count
