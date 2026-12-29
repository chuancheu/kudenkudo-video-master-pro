"""
ai_metadata.py — AI tạo Tiêu đề, Mô tả, Hashtag tối ưu theo nền tảng & Ảnh bìa (Thumbnail) kèm chữ Hook.

Hỗ trợ:
  - Đọc kịch bản từ file SRT hoặc text thuần.
  - Sinh Title + Caption + Hashtags tối ưu cho TikTok, Facebook/IG Reels, YouTube Shorts (Gemini / DeepSeek / Fallback).
  - Tự động trích nhiều frame từ video, chấm điểm độ nét + ánh sáng bằng Pillow để chọn frame đẹp nhất.
  - Vẽ chữ Hook nổi bật (gradient scrim + viền đen dày) lên frame đẹp nhất -> xuất file ảnh bìa .jpg.
"""

from __future__ import annotations
import os
import re
import json
import shutil
import tempfile
import textwrap
import subprocess
import urllib.request
from typing import Callable, Optional, Any

import pysubs2
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageStat

from step4_render import _get_duration


def extract_script_text(path: str) -> str:
    """Đọc nội dung chữ từ file .srt hoặc .txt."""
    if not path or not os.path.isfile(path):
        return ""
    low = path.lower()
    if low.endswith(".srt") or low.endswith(".ass") or low.endswith(".vtt"):
        try:
            subs = pysubs2.load(path, encoding="utf-8")
            lines = [ev.plaintext.replace("\n", " ").strip() for ev in subs if not ev.is_comment]
            return " ".join(l for l in lines if l)
        except Exception:
            pass
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except Exception:
        return ""


def _offline_fallback_metadata(script_text: str) -> dict[str, Any]:
    words = [w.strip(".,!?:;\"'()[]") for w in script_text.split() if len(w.strip(".,!?:;\"'()[]")) > 1]
    snippet = " ".join(script_text.split()[:14]).strip()
    if not snippet:
        snippet = "Khoảnh khắc cực cuốn không thể bỏ qua"
    hook_words = " ".join(script_text.split()[:5]).upper() or "ĐỪNG BỎ LỠ ĐIỀU NÀY"
    top_kw = []
    for w in words:
        lw = w.lower()
        if len(lw) >= 4 and lw not in top_kw:
            top_kw.append(lw)
        if len(top_kw) >= 4:
            break
    extra_tags = " ".join(f"#{k}" for k in top_kw)
    return {
        "hook_text": hook_words,
        "tiktok": {
            "title": snippet[:80],
            "caption": f"{snippet}... Xem hết video để biết cái kết bất ngờ! 👇",
            "hashtags": f"#fyp #xuhuong #tiktokvietnam #viral {extra_tags}".strip(),
        },
        "reels": {
            "title": snippet[:80],
            "caption": f"🔥 {snippet}...\nLưu lại ngay nếu bạn thấy hữu ích!",
            "hashtags": f"#reels #reelsvietnam #trending #explore {extra_tags}".strip(),
        },
        "shorts": {
            "title": f"{snippet[:65]} | Shorts",
            "caption": f"{snippet}\nĐăng ký kênh để đón xem nhiều video hay mỗi ngày!",
            "hashtags": f"#shorts #youtubeshorts #trending {extra_tags}".strip(),
        },
    }


def generate_social_metadata(
    script_text: str,
    platform: str = "all",
    engine: str = "gemini",
    api_key: str = "",
    model_name: str = "gemini-2.0-flash",
    log_fn: Callable[[str], None] = print,
) -> dict[str, Any]:
    """
    Sinh Title + Caption + Hashtags + Hook text bằng AI (Gemini / DeepSeek).
    Fallback về template thông minh nếu không có API key hoặc lỗi mạng.
    """
    clean_script = (script_text or "").strip()
    if len(clean_script) > 6000:
        clean_script = clean_script[:6000] + "..."

    if not clean_script:
        return _offline_fallback_metadata("")

    use_ai = engine in ("gemini", "deepseek") and bool((api_key or "").strip())
    if not use_ai:
        log_fn("[AI SEO] ℹ Chưa có API key — dùng bộ sinh metadata nhanh offline.")
        return _offline_fallback_metadata(clean_script)

    prompt = (
        "Bạn là chuyên gia SEO & Content Viral cho video ngắn (TikTok, Facebook/IG Reels, YouTube Shorts) tại Việt Nam.\n"
        f"Dựa trên kịch bản dưới đây (mục tiêu nền tảng ưu tiên: {platform}), hãy tạo:\n"
        "1. hook_text: 3-6 từ tiếng Việt VIẾT HOA cực ngắn, giật gân/tò mò để in to lên ảnh bìa Thumbnail.\n"
        "2. tiktok: {title, caption, hashtags}\n"
        "3. reels: {title, caption, hashtags}\n"
        "4. shorts: {title, caption, hashtags}\n"
        "Yêu cầu:\n"
        "- Mỗi nền tảng tối ưu đúng văn phong (TikTok bắt trend + CTA comment; Reels chia sẻ/lưu bài; Shorts chuẩn SEO tìm kiếm).\n"
        "- hashtags là 1 chuỗi các hashtag cách nhau bằng dấu cách (5-8 hashtag phù hợp).\n"
        "- Trả về DUY NHẤT 1 JSON object hợp lệ với 4 keys: hook_text, tiktok, reels, shorts.\n\n"
        f"KỊCH BẢN:\n{clean_script}"
    )

    try:
        log_fn(f"[AI SEO] ✨ Đang sinh Title, Caption, Hashtags & Hook ({engine})...")
        raw = ""
        if engine == "gemini":
            from google import genai
            client = genai.Client(api_key=api_key.strip())
            resp = client.models.generate_content(
                model=model_name or "gemini-2.0-flash",
                contents=prompt,
            )
            raw = resp.text or ""
        elif engine == "deepseek":
            payload = json.dumps({
                "model": model_name or "deepseek-chat",
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.6,
            }).encode("utf-8")
            req = urllib.request.Request(
                "https://api.deepseek.com/chat/completions",
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {api_key.strip()}",
                },
            )
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read().decode("utf-8"))
            raw = data["choices"][0]["message"]["content"]

        clean = re.sub(r"^```(?:json)?\s*", "", raw.strip())
        clean = re.sub(r"\s*```$", "", clean)
        m = re.search(r"\{.*\}", clean, re.DOTALL)
        if m:
            clean = m.group(0)
        parsed = json.loads(clean)
        if isinstance(parsed, dict) and "tiktok" in parsed:
            return parsed
    except Exception as e:
        log_fn(f"[AI SEO] ⚠ AI lỗi ({e}) — dùng bản fallback.")

    return _offline_fallback_metadata(clean_script)


def _score_frame(img_path: str) -> float:
    """Chấm điểm độ nét (edges) và ánh sáng cân đối để chọn frame ảnh bìa đẹp nhất."""
    try:
        with Image.open(img_path) as im:
            rgb = im.convert("RGB")
            small = rgb.resize((360, int(360 * rgb.height / max(1, rgb.width))))
            gray = small.convert("L")
            # Độ sắc nét qua bộ lọc cạnh
            edges = gray.filter(ImageFilter.FIND_EDGES)
            edge_stat = ImageStat.Stat(edges)
            sharpness = edge_stat.mean[0] + edge_stat.stddev[0]

            # Độ sáng & tương phản
            g_stat = ImageStat.Stat(gray)
            mean_b = g_stat.mean[0]
            contrast = g_stat.stddev[0]
            # Phạt frame quá tối (<30) hoặc cháy sáng (>225)
            brightness_penalty = 0.0
            if mean_b < 30:
                brightness_penalty = (30 - mean_b) * 1.5
            elif mean_b > 225:
                brightness_penalty = (mean_b - 225) * 1.5

            return sharpness * 1.4 + contrast * 0.8 - brightness_penalty
    except Exception:
        return -999.0


def _find_bold_font(font_path: str = "", size: int = 64) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = []
    if font_path and os.path.isfile(font_path):
        candidates.append(font_path)
    win_fonts = os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts")
    for fname in ["arialbd.ttf", "impact.ttf", "tahomabd.ttf", "seguisb.ttf", "arial.ttf"]:
        p = os.path.join(win_fonts, fname)
        if os.path.isfile(p):
            candidates.append(p)
    for c in candidates:
        try:
            return ImageFont.truetype(c, size=size)
        except Exception:
            continue
    return ImageFont.load_default()


def generate_thumbnail(
    video_path: str,
    hook_text: str,
    output_path: str = "",
    ffmpeg: str = "ffmpeg",
    ffprobe: str = "ffprobe",
    font_path: str = "",
    text_color: str = "#FFD600",
    position: str = "bottom",
    log_fn: Callable[[str], None] = print,
) -> str:
    """
    Trích các frame ứng viên từ video, chọn frame đẹp nhất,
    vẽ dải gradient tối + chữ Hook to rõ và lưu ảnh bìa .jpg.
    """
    if not os.path.isfile(video_path):
        raise FileNotFoundError(f"Không tìm thấy video: {video_path}")

    if not output_path:
        base = os.path.splitext(video_path)[0]
        output_path = f"{base}_thumb.jpg"

    dur = _get_duration(video_path, ffprobe)
    if dur <= 0:
        dur = 10.0

    tmp_dir = tempfile.mkdtemp(prefix="thumb_frames_")
    best_frame = ""
    best_score = -1e9

    try:
        ratios = [0.12, 0.25, 0.40, 0.55, 0.70, 0.85]
        for i, r in enumerate(ratios):
            ts = max(0.2, min(dur - 0.2, dur * r))
            frame_p = os.path.join(tmp_dir, f"f_{i}.jpg")
            cmd = [
                ffmpeg, "-y", "-ss", f"{ts:.2f}", "-i", video_path,
                "-frames:v", "1", "-q:v", "2", frame_p,
            ]
            subprocess.run(cmd, capture_output=True, text=True)
            if os.path.isfile(frame_p):
                sc = _score_frame(frame_p)
                if sc > best_score:
                    best_score = sc
                    best_frame = frame_p

        if not best_frame:
            raise RuntimeError("Không trích xuất được frame nào từ video.")

        log_fn(f"[Thumbnail] 🖼 Đã chọn frame đẹp nhất (score={best_score:.1f}).")

        with Image.open(best_frame) as im:
            canvas = im.convert("RGBA")
            W, H = canvas.size

            # Vẽ lớp phủ tối nhẹ ở vùng đặt chữ để chữ Hook luôn nổi bật
            overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            ov_draw = ImageDraw.Draw(overlay)
            band_h = int(H * 0.34)
            if position == "top":
                for y in range(band_h):
                    alpha = int(195 * (1.0 - y / max(1, band_h)))
                    ov_draw.line([(0, y), (W, y)], fill=(0, 0, 0, alpha))
            else:
                start_y = H - band_h
                for y in range(start_y, H):
                    alpha = int(205 * ((y - start_y) / max(1, band_h)))
                    ov_draw.line([(0, y), (W, y)], fill=(0, 0, 0, alpha))
            canvas = Image.alpha_composite(canvas, overlay)

            # Vẽ chữ Hook
            hook = (hook_text or "").strip().upper()
            if hook:
                draw = ImageDraw.Draw(canvas)
                font_size = max(36, int(W * 0.068))
                font = _find_bold_font(font_path, size=font_size)
                max_chars = max(12, int(W / (font_size * 0.62)))
                lines = textwrap.wrap(hook, width=max_chars)[:3]

                line_heights = []
                line_widths = []
                for ln in lines:
                    bbox = draw.textbbox((0, 0), ln, font=font, stroke_width=5)
                    line_widths.append(bbox[2] - bbox[0])
                    line_heights.append(bbox[3] - bbox[1])

                gap = int(font_size * 0.25)
                total_h = sum(line_heights) + gap * max(0, len(lines) - 1)
                if position == "top":
                    cur_y = int(H * 0.07)
                elif position == "center":
                    cur_y = (H - total_h) // 2
                else:
                    cur_y = H - total_h - int(H * 0.08)

                tc = text_color if text_color.startswith("#") else f"#{text_color}"
                for idx, ln in enumerate(lines):
                    lw = line_widths[idx]
                    lh = line_heights[idx]
                    x = (W - lw) // 2
                    # Dòng đầu màu nhấn (vàng), các dòng sau màu trắng để tạo tương phản Hook
                    fill_c = tc if idx == 0 else "#FFFFFF"
                    draw.text(
                        (x, cur_y), ln, font=font,
                        fill=fill_c, stroke_width=max(4, font_size // 10),
                        stroke_fill="#000000",
                    )
                    cur_y += lh + gap

            os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
            canvas.convert("RGB").save(output_path, quality=95)
            log_fn(f"[Thumbnail] ✅ Đã xuất ảnh bìa: {output_path}")
            return output_path
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def generate_metadata_and_thumbnail(
    video_path: str,
    srt_or_script_path: str = "",
    raw_script_text: str = "",
    platform: str = "all",
    engine: str = "gemini",
    api_key: str = "",
    model_name: str = "gemini-2.0-flash",
    output_dir: str = "",
    ffmpeg: str = "ffmpeg",
    ffprobe: str = "ffprobe",
    log_fn: Callable[[str], None] = print,
) -> dict[str, Any]:
    """
    1-Click tạo trọn bộ: Title + Caption + Hashtag + Ảnh bìa (Thumbnail).
    Lưu file _metadata.json, _metadata.txt và _thumb.jpg.
    """
    script = raw_script_text.strip() or extract_script_text(srt_or_script_path)
    meta = generate_social_metadata(
        script_text=script,
        platform=platform,
        engine=engine,
        api_key=api_key,
        model_name=model_name,
        log_fn=log_fn,
    )

    base_name = os.path.splitext(os.path.basename(video_path))[0]
    out_folder = output_dir.strip() or os.path.dirname(video_path)
    os.makedirs(out_folder, exist_ok=True)

    thumb_path = os.path.join(out_folder, f"{base_name}_thumb.jpg")
    meta_json_path = os.path.join(out_folder, f"{base_name}_metadata.json")
    meta_txt_path = os.path.join(out_folder, f"{base_name}_metadata.txt")

    generate_thumbnail(
        video_path=video_path,
        hook_text=meta.get("hook_text", ""),
        output_path=thumb_path,
        ffmpeg=ffmpeg,
        ffprobe=ffprobe,
        log_fn=log_fn,
    )

    with open(meta_json_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2, ensure_ascii=False)

    with open(meta_txt_path, "w", encoding="utf-8") as f:
        f.write(f"HOOK ẢNH BÌA: {meta.get('hook_text', '')}\n\n")
        for plat_key, plat_label in [("tiktok", "TIKTOK"), ("reels", "FACEBOOK / IG REELS"), ("shorts", "YOUTUBE SHORTS")]:
            p = meta.get(plat_key, {})
            f.write(f"=== {plat_label} ===\n")
            f.write(f"Tiêu đề : {p.get('title', '')}\n")
            f.write(f"Mô tả   : {p.get('caption', '')}\n")
            f.write(f"Hashtag : {p.get('hashtags', '')}\n\n")

    log_fn(f"[AI SEO] ✅ Đã lưu metadata: {meta_txt_path}")
    return {
        "metadata": meta,
        "thumbnail_path": thumb_path,
        "metadata_json": meta_json_path,
        "metadata_txt": meta_txt_path,
    }
