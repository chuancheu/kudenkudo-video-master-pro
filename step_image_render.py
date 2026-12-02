"""
step_image_render.py — Render video từ 1 hoặc nhiều ảnh + audio + (tuỳ chọn) SRT.

Cách hoạt động:
  ảnh (1 hoặc nhiều)
    → dựng thành "video nền" tạm, khớp thời lượng audio
      (1 ảnh: loop tĩnh hoặc Ken Burns zoom/pan; nhiều ảnh: chia đều
       thời lượng, mỗi ảnh 1 clip, ghép nối tiếp bằng ffmpeg concat)
    → gọi lại run_render() có sẵn ở step4_render.py để chèn phụ đề / logo /
      mix audio / crop 9:16 — dùng keep_resolution=True vì video nền đã
      đúng 1080x1920 sẵn, khỏi phải scale/pad lại lần nữa.

Không đụng tới step4_render.py — chỉ gọi qua API run_render() sẵn có, nên
mọi cải tiến ở Bước 4 sau này (Demucs, logo, style phụ đề...) tự động áp
dụng được ở đây.
"""
from __future__ import annotations
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from typing import Callable, Optional

from step4_render import (
    run_render, RenderOptions, SubtitleStyle, LogoOptions, TextWatermarkOptions,
    _get_duration, OUT_W, OUT_H,
)

FPS = 30
SUPPORTED_IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".bmp")


# ══════════════════════════════════════════════════════════════════════════
# DỰNG 1 CLIP TỪ 1 ẢNH (tĩnh hoặc Ken Burns zoom/pan)
# ══════════════════════════════════════════════════════════════════════════

def _pad_color(bg_color: str) -> str:
    """Đổi hex 'RRGGBB' (không #) -> định dạng màu ffmpeg '0xRRGGBB'.
    Chấp nhận cả có sẵn '#' hoặc '0x' ở đầu, hoặc chuỗi rỗng -> xám mặc định."""
    c = (bg_color or "3a3a3a").strip().lstrip("#")
    if c.lower().startswith("0x"):
        c = c[2:]
    if len(c) != 6:
        c = "3a3a3a"
    return f"0x{c}"


def _build_single_image_clip(
    image_path: str,
    duration: float,
    out_path: str,
    ffmpeg: str = "ffmpeg",
    ken_burns: bool = False,
    zoom_dir: str = "in",
    fit_mode: str = "crop",
    bg_color: str = "3a3a3a",
    log_fn: Callable = print,
) -> None:
    """Dựng 1 clip video (không audio) từ 1 ảnh, khớp đúng `duration` giây.

    fit_mode:
      "crop" (mặc định) — scale ảnh lớn hơn khung 9:16 rồi CẮT cho lấp đầy
          toàn bộ khung hình. Không viền đen, nhưng có thể mất mép ảnh nếu
          ảnh gốc không phải tỉ lệ 9:16 (vd ảnh ngang/vuông sẽ bị cắt 2 bên
          hoặc trên/dưới).
      "pad" — scale ảnh vừa khít bên trong khung 9:16 (giữ nguyên toàn bộ
          ảnh, không cắt mất gì) rồi CHÈN NỀN MÀU (bg_color) lấp đầy phần
          còn trống. Phù hợp ảnh ngang/vuông muốn giữ trọn nội dung.
    """
    duration = max(0.1, duration)
    frames = max(1, int(round(duration * FPS)))
    pad_color = _pad_color(bg_color)

    if ken_burns:
        # Scale ảnh lớn hơn trước để zoompan không bị vỡ nét khi zoom.
        # Ken Burns chỉ hỗ trợ chế độ "crop" (zoompan luôn lấp đầy khung) —
        # nếu fit_mode="pad" thì tự bỏ qua Ken Burns cho ảnh đó, dựng tĩnh
        # kiểu pad thay thế (tránh vỡ layout khi zoom vào phần nền đã pad).
        if fit_mode == "pad":
            vf = (
                f"scale={OUT_W}:{OUT_H}:force_original_aspect_ratio=decrease,"
                f"pad={OUT_W}:{OUT_H}:(ow-iw)/2:(oh-ih)/2:color={pad_color},"
                f"format=yuv420p"
            )
        else:
            zoom_expr = "min(zoom+0.0009,1.3)" if zoom_dir == "in" else "max(1.3-0.0009*on,1.0)"
            vf = (
                f"scale=3840:-2,"
                f"zoompan=z='{zoom_expr}':d={frames}:"
                f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                f"s={OUT_W}x{OUT_H}:fps={FPS},"
                f"format=yuv420p"
            )
    elif fit_mode == "pad":
        vf = (
            f"scale={OUT_W}:{OUT_H}:force_original_aspect_ratio=decrease,"
            f"pad={OUT_W}:{OUT_H}:(ow-iw)/2:(oh-ih)/2:color={pad_color},"
            f"format=yuv420p"
        )
    else:
        vf = (
            f"scale={OUT_W}:{OUT_H}:force_original_aspect_ratio=increase,"
            f"crop={OUT_W}:{OUT_H},format=yuv420p"
        )

    cmd = [
        ffmpeg, "-y", "-loop", "1", "-i", image_path,
        "-t", f"{duration:.3f}", "-r", str(FPS),
        "-vf", vf,
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-pix_fmt", "yuv420p", "-an", out_path,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0 or not os.path.exists(out_path):
        raise RuntimeError(f"FFmpeg dựng clip ảnh thất bại:\n{result.stderr[-800:]}")
    log_fn(f"[ImageRender] ✔ Clip: {os.path.basename(image_path)} ({duration:.1f}s)")


# ══════════════════════════════════════════════════════════════════════════
# DỰNG VIDEO NỀN TỪ 1 HOẶC NHIỀU ẢNH
# ══════════════════════════════════════════════════════════════════════════

def build_base_video(
    image_paths: list[str],
    total_duration: float,
    output_path: str,
    ffmpeg: str = "ffmpeg",
    ken_burns: bool = False,
    fit_mode: str = "crop",
    bg_color: str = "3a3a3a",
    log_fn: Callable = print,
    cancel_fn: Callable = lambda: False,
) -> str:
    """
    Dựng video nền (không audio) từ 1 hoặc nhiều ảnh, tổng thời lượng =
    total_duration.

    - 1 ảnh: loop tĩnh (hoặc Ken Burns) suốt total_duration.
    - Nhiều ảnh: chia đều total_duration cho từng ảnh, ghép nối tiếp;
      Ken Burns (nếu bật) xen kẽ zoom in/out cho đỡ nhàm.
    - fit_mode: "crop" (mặc định, lấp đầy khung 9:16, có thể cắt mép ảnh)
      hoặc "pad" (giữ trọn ảnh, chèn nền màu `bg_color` cho phần trống).

    Trả về output_path.
    """
    image_paths = [p for p in image_paths if os.path.exists(p)]
    if not image_paths:
        raise RuntimeError("Không tìm thấy ảnh nào tồn tại trên đĩa.")

    n = len(image_paths)
    per_dur = total_duration / n

    if n == 1:
        _build_single_image_clip(
            image_paths[0], total_duration, output_path,
            ffmpeg=ffmpeg, ken_burns=ken_burns, zoom_dir="in",
            fit_mode=fit_mode, bg_color=bg_color, log_fn=log_fn,
        )
        return output_path

    tmp_dir = tempfile.mkdtemp(prefix="vmp_imgclips_")
    try:
        clip_paths = []
        for i, img in enumerate(image_paths):
            if cancel_fn():
                raise RuntimeError("Đã hủy.")
            clip_path = os.path.join(tmp_dir, f"clip_{i:03d}.mp4")
            zoom_dir = "in" if i % 2 == 0 else "out"
            _build_single_image_clip(
                img, per_dur, clip_path, ffmpeg=ffmpeg,
                ken_burns=ken_burns, zoom_dir=zoom_dir,
                fit_mode=fit_mode, bg_color=bg_color, log_fn=log_fn,
            )
            clip_paths.append(clip_path)

        list_file = os.path.join(tmp_dir, "concat_list.txt")
        with open(list_file, "w", encoding="utf-8") as f:
            for c in clip_paths:
                escaped = os.path.abspath(c).replace("'", "'\\''")
                f.write(f"file '{escaped}'\n")

        cmd = [ffmpeg, "-y", "-f", "concat", "-safe", "0",
               "-i", list_file, "-c", "copy", output_path]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0 or not os.path.exists(output_path):
            # Tất cả clip đều do chính hàm này tạo (cùng codec/tham số) nên
            # -c copy hiếm khi lỗi — fallback re-encode để chắc chắn.
            log_fn("[ImageRender] concat -c copy thất bại, re-encode...")
            cmd = [ffmpeg, "-y", "-f", "concat", "-safe", "0",
                   "-i", list_file, "-c:v", "libx264", "-preset", "fast",
                   "-crf", "18", "-pix_fmt", "yuv420p", output_path]
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode != 0 or not os.path.exists(output_path):
                raise RuntimeError(f"FFmpeg ghép slideshow thất bại:\n{result.stderr[-800:]}")

        log_fn(f"[ImageRender] ✔ Slideshow {n} ảnh → {output_path}")
        return output_path
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


# ══════════════════════════════════════════════════════════════════════════
# CORE: run_image_render — dựng video nền rồi gọi lại run_render() có sẵn
# ══════════════════════════════════════════════════════════════════════════

def run_image_render(
    image_paths: list[str],
    audio_path: str = "",
    srt_path: str = "",
    output_path: str = "",
    fixed_duration: float = 0.0,
    ken_burns: bool = False,
    fit_mode: str = "crop",
    logo: Optional[LogoOptions] = None,
    watermark: Optional[TextWatermarkOptions] = None,
    style: Optional[SubtitleStyle] = None,
    bg_color: str = "3a3a3a",
    mix_ratio: float = 0.4,
    crf: int = 22,
    preset: str = "fast",
    audio_bitrate: str = "192k",
    ffmpeg: str = "ffmpeg",
    ffprobe: str = "ffprobe",
    log_fn: Callable = print,
    cancel_fn: Callable = lambda: False,
    progress_fn: Callable = lambda p: None,
) -> str:
    """
    Render video từ 1 hoặc nhiều ảnh + audio (khuyên dùng, để xác định thời
    lượng) hoặc fixed_duration (nếu muốn video câm không audio) + SRT
    (tùy chọn).

    Tái sử dụng toàn bộ logic phụ đề/logo/crop/mix từ step4_render.run_render()
    — chỉ khác "video nền" được dựng từ ảnh thay vì video quay thật.

    Returns: đường dẫn video output.
    """
    if not image_paths:
        raise RuntimeError("Cần ít nhất 1 ảnh.")
    if not audio_path and fixed_duration <= 0:
        raise RuntimeError("Cần audio_path hoặc fixed_duration > 0 để xác định thời lượng video.")

    total_duration = fixed_duration
    if audio_path:
        if not os.path.exists(audio_path):
            raise RuntimeError(f"Không tìm thấy audio: {audio_path}")
        total_duration = _get_duration(ffprobe, audio_path)
        if total_duration <= 0:
            raise RuntimeError("Không đọc được thời lượng audio (file audio có thể bị lỗi).")

    output_path = output_path or os.path.splitext(image_paths[0])[0] + "_FINAL_916.mp4"
    os.makedirs(os.path.dirname(os.path.abspath(output_path)) or ".", exist_ok=True)

    tmp_base = tempfile.mktemp(suffix="_base.mp4")
    fit_label = "Cắt lấp đầy 9:16" if fit_mode != "pad" else "Vừa khung + nền màu"
    log_fn(f"[ImageRender] Dựng video nền từ {len(image_paths)} ảnh — {total_duration:.1f}s"
           f"{' (Ken Burns)' if ken_burns else ''} — khung ảnh: {fit_label}...")
    build_base_video(
        image_paths, total_duration, tmp_base,
        ffmpeg=ffmpeg, ken_burns=ken_burns, fit_mode=fit_mode, bg_color=bg_color,
        log_fn=log_fn, cancel_fn=cancel_fn,
    )

    try:
        if cancel_fn():
            raise RuntimeError("Đã hủy.")
        opts = RenderOptions(
            video_path      = tmp_base,
            srt_path        = srt_path,
            audio_path      = audio_path,
            output_path     = output_path,
            logo            = logo or LogoOptions(),
            watermark       = watermark or TextWatermarkOptions(),
            style           = style or SubtitleStyle(),
            keep_orig       = False,   # video nền không có audio gốc để giữ
            mix_ratio       = mix_ratio,
            crf             = crf,
            preset          = preset,
            audio_bitrate   = audio_bitrate,
            ffmpeg          = ffmpeg,
            ffprobe         = ffprobe,
            bg_color        = bg_color,
            keep_resolution = True,   # video nền đã đúng 1080x1920, khỏi scale/pad lại
        )
        run_render(opts, log_fn=log_fn, cancel_fn=cancel_fn, progress_fn=progress_fn)
    finally:
        try:
            os.remove(tmp_base)
        except Exception:
            pass

    return output_path
