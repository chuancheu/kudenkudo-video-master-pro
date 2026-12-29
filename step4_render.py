"""
step4_render.py — Bước 4: Render video 9:16 nền xám

Giải pháp subtitle Windows-safe:
  - Convert SRT → ASS tạm với style nhúng sẵn
  - Dùng filter "ass=<path>" thay vì "subtitles=...:force_style=..."
  - Tránh hoàn toàn vấn đề escape ký tự đặc biệt trên Windows

CLI:
  python step4_render.py video.mp4 vi.srt voiceover.mp3
  python step4_render.py video.mp4 vi.srt voice.mp3 --bg 2d2d2d --logo logo.png
  python step4_render.py video.mp4 vi.srt voice.mp3 --font-size 32 --no-orig-audio -o out.mp4
"""
from __future__ import annotations
import os, sys, re, time, subprocess, tempfile, shutil
from dataclasses import dataclass, field
from typing import Callable

OUT_W = 1080
OUT_H = 1920


def set_output_size(w: int, h: int) -> None:
    """Đổi khung xuất (mặc định 1080x1920 = 9:16; 1920x1080 = 16:9).
    app.py gọi trước khi render và trả về mặc định sau khi xong."""
    global OUT_W, OUT_H
    OUT_W, OUT_H = int(w), int(h)


# ── Fontconfig fix (Windows) ────────────────────────────────────────────────
# Các bản FFmpeg "full_build" của gyan.dev được build với --enable-fontconfig.
# Trên Windows không có fontconfig hệ thống -> "Fontconfig error: Cannot load
# default config file: No such file: (null)" -> một số bản FFmpeg không chỉ
# in cảnh báo mà CRASH (access violation, exit code 3221225477 = 0xC0000005)
# ngay khi filter ass=/subtitles= cần khởi tạo fontconfig.
# Khắc phục: tự tạo 1 file fonts.conf tối thiểu hợp lệ và trỏ FONTCONFIG_FILE/
# FONTCONFIG_PATH tới đó trước khi gọi FFmpeg, để nó load được config thay vì
# crash khi tìm "(null)".
_FONTCONFIG_DIR: str | None = None


def _get_fontconfig_env() -> dict:
    """Trả về os.environ đã được bổ sung FONTCONFIG_FILE/FONTCONFIG_PATH
    trỏ tới 1 fonts.conf tối thiểu (tạo 1 lần, tái sử dụng), tránh FFmpeg
    crash vì thiếu config fontconfig trên Windows."""
    global _FONTCONFIG_DIR
    env = os.environ.copy()
    if os.name != "nt":
        return env  # Linux/macOS thường đã có fontconfig hệ thống hợp lệ

    if _FONTCONFIG_DIR is None or not os.path.isdir(_FONTCONFIG_DIR):
        _FONTCONFIG_DIR = tempfile.mkdtemp(prefix="ffmpeg_fontconfig_")
        conf_path = os.path.join(_FONTCONFIG_DIR, "fonts.conf")
        # Lấy thư mục font Windows (và font người dùng) để fontconfig có gì đó để quét
        win_fonts = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
        local_fonts = os.path.join(
            os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts"
        )
        dirs_xml = f'<dir>{win_fonts}</dir>'
        if os.path.isdir(local_fonts):
            dirs_xml += f'\n  <dir>{local_fonts}</dir>'
        cache_dir = os.path.join(_FONTCONFIG_DIR, "cache")
        os.makedirs(cache_dir, exist_ok=True)
        conf_xml = f"""<?xml version="1.0"?>
<!DOCTYPE fontconfig SYSTEM "fonts.dtd">
<fontconfig>
  {dirs_xml}
  <cachedir>{cache_dir}</cachedir>
</fontconfig>
"""
        with open(conf_path, "w", encoding="utf-8") as f:
            f.write(conf_xml)
    else:
        conf_path = os.path.join(_FONTCONFIG_DIR, "fonts.conf")

    env["FONTCONFIG_FILE"] = conf_path
    env["FONTCONFIG_PATH"] = _FONTCONFIG_DIR
    return env


# ── Data classes ──────────────────────────────────────────────────────────────
@dataclass
class SubtitleStyle:
    font_name:     str  = "Cordelia"
    font_size:     int  = 28
    bold:          bool = True
    primary_color: str  = "&H00FFFFFF"  # ASS: &H00BBGGRR
    outline_color: str  = "&H00000000"
    shadow:        int  = 2
    outline:       int  = 2
    alignment:     int  = 2             # 2 = giữa dưới
    margin_v:      int  = 80
    free_pos:      bool  = False        # True = dùng pos_x_pct/pos_y_pct (kéo thả tự do) thay vì alignment+margin_v
    pos_x_pct:     float = 50.0         # % chiều ngang (0-100), tính từ trái, mốc theo anchor của alignment
    pos_y_pct:     float = 92.0         # % chiều dọc (0-100), tính từ trên
    karaoke:       bool  = False        # True = tô màu từng từ theo đúng lúc audio đọc tới (cần karaoke_words)
    karaoke_color: str   = "&H0000D7FF" # ASS &H00BBGGRR — màu chữ ĐÃ đọc (mặc định vàng gold); primary_color = màu CHƯA đọc
    # Nền (hộp màu) phía sau chữ phụ đề — kiểu caption CapCut/TikTok
    bg_box:        bool  = False        # True = bật hộp nền màu phía sau chữ
    bg_color:      str   = "000000"     # Màu nền hex RRGGBB (không có #, không phải định dạng ASS)
    bg_opacity:    float = 0.5          # Độ trong suốt nền: 0.0 = trong suốt hoàn toàn, 1.0 = đục hoàn toàn
    bg_margin_v:   int   = 40           # Khoảng cách từ đáy khung hình tới hộp nền — CHỈ áp dụng khi bg_box=True
                                         # (độc lập với margin_v ở trên, vì hộp nền thường cần khoảng cách đáy khác với chữ không có nền)


@dataclass
class LogoOptions:
    path:     str   = ""
    scale:    float = 0.25
    position: str   = "bottom"  # bottom | top | top-right | top-left | custom
    margin_x: int   = 20
    margin_y: int   = 40
    pos_x_pct: float = 50.0     # dùng khi position == "custom": % chiều ngang tâm logo (0-100)
    pos_y_pct: float = 90.0     # dùng khi position == "custom": % chiều dọc tâm logo (0-100)
    start_sec: float | None = None  # thời điểm bắt đầu hiện logo (giây), None = từ đầu
    end_sec:   float | None = None  # thời điểm kết thúc hiện logo (giây), None = đến hết
    anim:      str   = "none"   # none | fade | slide_up | slide_down | slide_left | slide_right | bounce
    anim_dur:  float = 0.4      # thời lượng hiệu ứng chuyển động (giây)


@dataclass
class TextWatermarkOptions:
    text:        str   = ""       # bỏ trống = không chèn watermark chữ
    font_path:   str   = ""       # đường dẫn .ttf/.otf — để trống = tự dò font hệ thống
    font_size:   int   = 24
    color:       str   = "FFFFFF" # hex RRGGBB (không có #)
    opacity:     float = 0.6      # 0.0 - 1.0
    position:    str   = "bottom-right"  # bottom-right|bottom-left|top-right|top-left|center
    margin_x:    int   = 20
    margin_y:    int   = 20
    box:         bool  = False    # có nền hộp mờ phía sau chữ (dễ đọc trên nền sáng)
    box_opacity: float = 0.4


@dataclass
class TextOverlayStyle:
    """Style DÙNG CHUNG cho mọi item trong text_overlays — cùng cách thiết kế
    với SubtitleStyle (1 style áp cho nhiều dòng SRT khác nhau), tránh phải
    lưu style riêng cho từng item khi chưa cần thiết."""
    font_path:    str   = ""       # để trống = tự dò font hệ thống (find_default_watermark_font)
    font_size:    int   = 32
    color:        str   = "FFFFFF" # hex RRGGBB
    opacity:      float = 1.0
    box:          bool  = False
    box_opacity:  float = 0.4
    fade_in_sec:  float = 0.3
    fade_out_sec: float = 0.3
    pos_x_pct:    float = 50.0     # % chiều rộng — neo giữa theo chiều ngang
    pos_y_pct:    float = 15.0     # % chiều cao — mặc định gần đỉnh, khác watermark góc
    anim:         str   = "fade"   # none | fade | slide_up | slide_down | slide_left | bounce


@dataclass
class TextOverlayItem:
    text:  str
    start: float   # giây
    end:   float   # giây


@dataclass
class AntiCopyrightOptions:
    """Tùy chọn cho Bộ công cụ Lách bản quyền (Anti-Copyright Engine & Video Reup Tools).
    Tự động biến đổi pixel, ma trận pHash, tần số âm thanh & tốc độ để vượt qua hệ
    thống quét bản quyền (Content ID, Copyright Matched) của TikTok, Reels, Shorts.
    """
    enabled:         bool  = False
    hflip:           bool  = False        # Lật gương ngang video (đảo hướng trái/phải)
    zoom_pct:        float = 0.0          # Cắt viền / micro zoom (0.0 -> 8.0%, vd 3.0 = cắt 3% viền)
    speed:           float = 1.0          # Tốc độ phát video & âm thanh (vd 1.03 = +3%)
    color_shift:     bool  = False        # Lệch màu nhẹ (tương phản +4%, bão hòa +5%, gamma 1.02)
    noise_overlay:   bool  = False        # Hạt nhiễu vi mô phá pHash pixel
    pitch_shift_pct: float = 0.0          # Đổi cao độ âm thanh gốc (-5.0% -> +5.0%)


@dataclass
class BgmOptions:
    """Tùy chọn cho Nhạc nền tự động (Auto BGM) & Tự né tiếng thông minh (Smart Audio Ducking).
    Cho phép chọn 1 file nhạc hoặc cả thư mục BGM (tự shuffle ngẫu nhiên bài nhạc),
    tự động lặp lại (loop) khi video dài, làm mờ dần ở cuối video (fade out),
    và tự động hạ âm lượng nhạc nền khi có giọng nói phát ra (Smart Ducking).
    """
    enabled:         bool  = False
    file_path:       str   = ""       # Đường dẫn file nhạc (.mp3, .wav, .m4a, .aac, .ogg)
    folder_path:     str   = ""       # Thư mục chứa nhiều bài BGM (tự pick ngẫu nhiên)
    shuffle:         bool  = True     # Lấy ngẫu nhiên từ thư mục
    volume:          float = 0.25     # Âm lượng nhạc nền bình thường (0.01 - 1.0, mặc định 25%)
    ducking:         bool  = True     # Tự né tiếng (giảm âm lượng khi có giọng nói)
    duck_volume:     float = 0.08     # Âm lượng nhạc nền khi có giọng nói (mặc định 8%)
    loop:            bool  = True     # Lặp lại nếu video dài hơn bài nhạc
    fade_out_sec:    float = 2.0      # Giây mờ dần (fade out) ở cuối video


@dataclass
class RenderOptions:
    video_path:    str
    srt_path:      str   = ""   # Bỏ trống = render không có phụ đề
    audio_path:    str   = ""   # Bỏ trống = giữ audio gốc hoặc mute nếu video không có audio
    output_path:   str   = ""
    logo:          LogoOptions          = field(default_factory=LogoOptions)
    watermark:     TextWatermarkOptions = field(default_factory=TextWatermarkOptions)
    text_overlay_style: TextOverlayStyle       = field(default_factory=TextOverlayStyle)
    text_overlays:      list[TextOverlayItem]  = field(default_factory=list)
    style:         SubtitleStyle = field(default_factory=SubtitleStyle)
    anti_copyright: AntiCopyrightOptions = field(default_factory=AntiCopyrightOptions)
    bgm:           BgmOptions           = field(default_factory=BgmOptions)
    karaoke_words: dict          = field(default_factory=dict)  # {event_index: [(text,start,end),...]} — xem karaoke_align.py
    keep_orig:     bool          = True
    mix_ratio:     float         = 0.4
    orig_volume:   float | None  = None  # Âm lượng video gốc (0.0 -> 2.0); None = dùng mix_ratio
    voice_volume:  float         = 1.0   # Âm lượng giọng đọc/voiceover (0.0 -> 2.0)
    duck_mode:     bool          = False  # True = TỰ ĐỘNG hạ âm lượng audio gốc/nhạc nền
                                            # CHỈ lúc giọng thuyết minh đang phát ra tiếng
                                            # (sidechaincompress — nghe theo năng lượng thực
                                            # tế của track voice, không cần biết trước SRT
                                            # timestamp), rồi tự tăng lại khi thuyết minh im
                                            # lặng. Khi True, mix_ratio KHÔNG được dùng nữa
                                            # (thay bằng 4 tham số duck_* bên dưới).
    duck_threshold: float        = 0.05   # Ngưỡng năng lượng (0-1) để bắt đầu duck — thấp
                                            # hơn = nhạy hơn, duck cả tiếng nói nhỏ.
    duck_ratio:     float        = 8.0    # Tỉ lệ nén — cao hơn = hạ âm nền nhiều hơn khi
                                            # có giọng thuyết minh đang nói.
    duck_attack:    float        = 5.0    # ms — thời gian hạ âm nền xuống khi giọng vừa
                                            # bắt đầu nói (nhỏ = phản ứng nhanh).
    duck_release:   float        = 300.0  # ms — thời gian âm nền tăng trở lại sau khi
                                            # giọng dứt câu (lớn hơn = mượt hơn, tránh giật).
    crf:           int           = 22
    preset:        str           = "fast"
    audio_bitrate: str           = "192k"
    ffmpeg:        str           = "ffmpeg"
    ffprobe:       str           = "ffprobe"
    bg_color:      str           = "3a3a3a"
    keep_resolution: bool        = False  # True = giữ nguyên tỉ lệ gốc, không chuyển 9:16
    video_fit_mode:  str         = "fit"  # "fit" (vừa khung hình + nền) | "fill" (lấp đầy 9:16)
    video_zoom:      float       = 1.0    # Tỉ lệ phóng to (1.0x -> 3.0x, mặc định 1.0)
    video_pan_x:     float       = 50.0   # % dịch tâm theo chiều ngang (0=trái, 50=giữa, 100=phải)
    video_pan_y:     float       = 50.0   # % dịch tâm theo chiều dọc (0=trên, 50=giữa, 100=dưới)
    separate_vocals: bool        = False  # True = tách vocal trước khi mix (dùng Demucs)
    demucs_model:    str         = "htdemucs"  # Model Demucs
    pre_separated_bg_audio: str  = ""     # Đường dẫn no_vocals.wav đã tách sẵn từ Pipeline (tránh tách lại)
    auto_trim_to_audio: bool     = False  # True = tự động cắt bớt video nếu DÀI HƠN audio TTS,
                                            # để độ dài video output khớp đúng với voiceover
                                            # (chỉ cắt bớt — không kéo dài video nếu video ngắn hơn audio)
    use_gpu:         bool        = False  # True = encode bằng GPU NVIDIA (NVENC) thay vì CPU (libx264)
    gpu_encoder:     str         = "h264_nvenc"  # h264_nvenc | hevc_nvenc (RTX 3050 hỗ trợ cả hai)
    jump_cut:        bool        = False  # True = tự động cắt bỏ khoảng lặng thừa (Smart Jump-Cut)
    jump_cut_silence_thresh: float = -30.0  # dB (ngưỡng âm lượng để coi là im lặng)
    jump_cut_min_duration:   float = 0.4   # giây (thời gian im lặng tối thiểu để cắt)
    jump_cut_margin:         float = 0.05  # giây (khoảng đệm trước và sau mỗi đoạn nói)
    video_clips:             list[dict] = field(default_factory=list)  # Multi-clip / B-roll & xfade
    sfx_clips:               list[dict] = field(default_factory=list)  # Hiệu ứng âm thanh SFX trên timeline


# ── Helpers ───────────────────────────────────────────────────────────────────
def resolve_bgm_file(opts_bgm: BgmOptions) -> str | None:
    """Xác định đường dẫn file nhạc nền BGM dựa trên file_path hoặc folder_path."""
    if not opts_bgm or not opts_bgm.enabled:
        return None
    if opts_bgm.file_path and os.path.isfile(opts_bgm.file_path):
        return opts_bgm.file_path
    if opts_bgm.folder_path and os.path.isdir(opts_bgm.folder_path):
        valid_exts = {".mp3", ".wav", ".aac", ".m4a", ".ogg", ".flac", ".wma"}
        files = [
            os.path.join(opts_bgm.folder_path, f)
            for f in os.listdir(opts_bgm.folder_path)
            if os.path.splitext(f)[1].lower() in valid_exts and os.path.isfile(os.path.join(opts_bgm.folder_path, f))
        ]
        if files:
            import random
            return random.choice(files) if opts_bgm.shuffle else sorted(files)[0]
    return None


def _get_duration(ffprobe: str, path: str) -> float:
    cmd = [ffprobe, "-v", "error", "-show_entries", "format=duration",
           "-of", "default=noprint_wrappers=1:nokey=1", path]
    try:
        return float(subprocess.check_output(cmd, stderr=subprocess.DEVNULL).strip())
    except Exception:
        return 0.0


def extract_frame(ffmpeg: str, video_path: str, t: float, out_path: str, timeout: float = 15.0) -> bool:
    """Trích 1 khung hình từ video tại giây t, lưu ra out_path (.jpg/.png).

    Dùng cho khung "Xem trước" ở tab Bước 4 · Render & Timeline — cho phép
    hiển thị đúng khung hình thật của video tại thời điểm đang chọn trên
    Timeline, thay vì chỉ vẽ nền màu đặc.

    -ss đặt TRƯỚC -i để dùng seek nhanh (input seeking) của FFmpeg, tránh
    phải decode từ đầu file mỗi lần trích — quan trọng khi video dài hoặc
    khi preview cần trích lại nhiều lần lúc kéo playhead.
    """
    cmd = [ffmpeg, "-y", "-ss", f"{max(0.0, t):.3f}", "-i", video_path,
           "-frames:v", "1", "-q:v", "3", out_path]
    try:
        result = subprocess.run(cmd, capture_output=True, timeout=timeout)
        return result.returncode == 0 and os.path.isfile(out_path) and os.path.getsize(out_path) > 0
    except Exception:
        return False


def _has_audio(ffprobe: str, path: str) -> bool:
    cmd = [ffprobe, "-v", "error", "-select_streams", "a:0",
           "-show_entries", "stream=codec_type",
           "-of", "default=noprint_wrappers=1:nokey=1", path]
    try:
        out = subprocess.check_output(cmd, stderr=subprocess.DEVNULL).strip()
        return bool(out)
    except Exception:
        return True


# ── GPU (NVENC) helpers ──────────────────────────────────────────────────────
# libx264 dùng thang preset ultrafast..veryslow, nhưng h264_nvenc/hevc_nvenc
# dùng thang riêng (p1=nhanh nhất .. p7=chất lượng nhất trên các bản FFmpeg mới,
# hoặc default/slow/medium/fast/hp/hq trên bản cũ). Map preset người dùng chọn
# (theo thang libx264 quen thuộc trong UI) sang preset NVENC tương ứng.
_NVENC_PRESET_MAP = {
    "ultrafast": "p1", "superfast": "p1", "veryfast": "p2",
    "faster": "p3", "fast": "p4", "medium": "p4",
    "slow": "p6", "slower": "p6", "veryslow": "p7",
}


def _nvenc_preset(preset: str) -> str:
    return _NVENC_PRESET_MAP.get(preset, "p4")


def check_nvenc_available(ffmpeg: str = "ffmpeg", encoder: str = "h264_nvenc") -> bool:
    """Kiểm tra FFmpeg hiện tại có build kèm encoder NVENC hay không (không kiểm
    tra driver GPU thực tế — chỉ kiểm tra encoder có được liệt kê trong
    `ffmpeg -encoders`). Dùng để UI báo trước cho người dùng thay vì để lỗi
    xảy ra giữa lúc render (tốn thời gian hơn nhiều)."""
    try:
        out = subprocess.check_output(
            [ffmpeg, "-hide_banner", "-encoders"],
            stderr=subprocess.STDOUT, timeout=10,
        ).decode(errors="ignore")
        return encoder in out
    except Exception:
        return False


def _get_video_size(ffprobe: str, path: str) -> tuple[int, int]:
    """Trả về (width, height) thật của video. Fallback (0, 0) nếu không đọc được."""
    cmd = [ffprobe, "-v", "error", "-select_streams", "v:0",
           "-show_entries", "stream=width,height",
           "-of", "csv=p=0", path]
    try:
        out = subprocess.check_output(cmd, stderr=subprocess.DEVNULL).strip().decode()
        parts = out.split(",")
        return int(parts[0]), int(parts[1])
    except Exception:
        return 0, 0


def _ass_color(ass: str) -> str:
    """Giữ nguyên màu ASS format &H00BBGGRR."""
    return ass if ass.startswith("&H") else "&H00FFFFFF"


def _rgb_opacity_to_ass_color(rgb_hex: str, opacity: float):
    """Chuyển màu hex RRGGBB thường (không phải định dạng ASS &H..) + opacity (0.0-1.0)
    thành pysubs2.Color. Lưu ý: alpha trong ASS bị ĐẢO NGƯỢC so với trực giác —
    0x00 = đục hoàn toàn (opaque), 0xFF = trong suốt hoàn toàn. Vì vậy
    opacity=1.0 (đục hoàn toàn) phải map về alpha=0x00.
    """
    import pysubs2
    h = (rgb_hex or "000000").strip().lstrip("#").replace("&H", "").replace("&h", "")
    if len(h) < 6:
        h = h.zfill(6)
    try:
        r = int(h[0:2], 16); g = int(h[2:4], 16); b = int(h[4:6], 16)
    except ValueError:
        r = g = b = 0
    opacity = max(0.0, min(1.0, opacity))
    alpha = int(round((1.0 - opacity) * 255))
    return pysubs2.Color(r, g, b, alpha)


def _srt_to_ass_tempfile(
    srt_path: str,
    style: SubtitleStyle,
    karaoke_words: dict | None = None,
    target_w: int = OUT_W,
    target_h: int = OUT_H,
) -> str:
    """
    Chuyển SRT → file ASS tạm với style nhúng sẵn.
    Lưu vào thư mục temp của Windows — tên ngắn, không dấu, không ký tự đặc biệt.
    Trả về đường dẫn file ASS.

    karaoke_words (tuỳ chọn): {event_index: [(text, start_sec, end_sec), ...]}
    do karaoke_align.assign_karaoke_timing() trả về — CHỈ áp dụng khi
    style.karaoke=True. Nếu style.karaoke=True nhưng thiếu dữ liệu cho 1 dòng
    cụ thể (dict không có key đó), dòng đó render bình thường (không có hiệu
    ứng karaoke) thay vì lỗi — tránh 1 dòng thiếu dữ liệu làm hỏng cả video.
    """
    try:
        import pysubs2
    except ImportError:
        raise RuntimeError("Thiếu thư viện: pip install pysubs2")

    try:
        subs = pysubs2.load(srt_path, encoding="utf-8")
    except Exception:
        try:
            subs = pysubs2.load(srt_path, encoding="utf-8-sig")
        except Exception:
            subs = pysubs2.load(srt_path)

    # Đặt độ phân giải hệ toạ độ khớp chuẩn xác với kích thước render thực tế (tránh lệch \pos)
    subs.info["PlayResX"] = str(target_w)
    subs.info["PlayResY"] = str(target_h)

    # Hệ số quy đổi cỡ chữ & viền/bóng sang không gian target_h (chuẩn CapCut 9:16 = 1920px)
    scale_v = (target_h / 1920.0) * 2.5

    # Ghi style vào Default track
    s = subs.styles.get("Default", pysubs2.SSAStyle())
    s.fontname   = style.font_name
    s.fontsize   = max(12, round(style.font_size * scale_v))
    s.bold       = style.bold
    s.alignment  = style.alignment
    s.outline    = max(1, round(style.outline * scale_v))
    s.shadow     = max(0, round(style.shadow * scale_v))

    # Nền (hộp màu) phía sau chữ: BorderStyle=3 = ASS vẽ hộp đục thay vì viền+bóng đổ.
    # QUAN TRỌNG trong chuẩn ASS (libass): với BorderStyle=3, màu của hộp nền
    # được lấy từ OutlineColour (KHÔNG phải BackColour — BackColour chỉ là bóng đổ).
    if style.bg_box:
        box_col = _rgb_opacity_to_ass_color(style.bg_color, style.bg_opacity)
        s.borderstyle  = 3
        s.outlinecolor = box_col
        s.backcolor    = box_col
        s.outline      = max(6, round(style.outline * scale_v))
        s.marginv      = round(style.bg_margin_v * (target_h / 1080.0))
    else:
        s.borderstyle  = 1
        s.outlinecolor = _to_color(style.outline_color)
        s.marginv      = round(style.margin_v * (target_h / 1080.0))

    # Chuyển màu ASS → pysubs2.Color
    def _to_color(ass_hex: str) -> pysubs2.Color:
        h = ass_hex.replace("&H", "").replace("&h", "")
        if len(h) == 8:
            alpha = int(h[0:2], 16)
            b     = int(h[2:4], 16)
            g     = int(h[4:6], 16)
            r     = int(h[6:8], 16)
            return pysubs2.Color(r, g, b, alpha)
        return pysubs2.Color(255, 255, 255, 0)

    if style.karaoke:
        # \k dùng SecondaryColour cho phần CHƯA đọc, chuyển sang PrimaryColour
        # khi karaoke-timer chạy tới — nghĩa là PrimaryColour phải là màu ĐÃ
        # đọc (nổi bật), SecondaryColour là màu CHƯA đọc (giống style thường).
        s.primarycolor   = _to_color(style.karaoke_color)
        s.secondarycolor = _to_color(style.primary_color)
    else:
        s.primarycolor = _to_color(style.primary_color)
    subs.styles["Default"] = s

    # Kéo thả tự do: chèn override \pos(x,y) vào đầu MỖI dòng thoại.
    # \pos ghi đè hoàn toàn margin_v/alignment-based layout của ASS, nhưng
    # vẫn dùng "alignment" hiện tại của style làm mốc neo (anchor) — ví dụ
    # alignment=2 (giữa-dưới, mặc định) thì (x,y) là điểm giữa-dưới của chữ,
    # đúng với những gì người dùng thấy khi kéo trên khung preview.
    pos_tag = ""
    if style.free_pos:
        abs_x = round(target_w * max(0.0, min(100.0, style.pos_x_pct)) / 100.0)
        abs_y = round(target_h * max(0.0, min(100.0, style.pos_y_pct)) / 100.0)
        pos_tag = f"{{\\pos({abs_x},{abs_y})}}"

    karaoke_words = karaoke_words or {}
    for i, ev in enumerate(subs.events):
        if style.karaoke and i in karaoke_words:
            line_start_sec = ev.start / 1000.0
            prev_boundary  = line_start_sec
            k_tags = []
            for word_text, w_start, w_end in karaoke_words[i]:
                # Gộp khoảng lặng trước từ (nếu có) vào chính \k của từ đó —
                # đảm bảo tổng \k luôn khớp đúng mốc kết thúc thật của từ,
                # tránh lệch dồn qua các từ sau nếu có khoảng lặng giữa chừng.
                dur_cs = max(1, round((w_end - prev_boundary) * 100))
                k_tags.append(f"{{\\k{dur_cs}}}{word_text} ")
                prev_boundary = w_end
            ev.text = pos_tag + "".join(k_tags).rstrip()
        elif pos_tag:
            ev.text = pos_tag + ev.text

    # Lưu vào temp dir với tên ngắn ASCII
    tmp_dir  = tempfile.gettempdir()
    tmp_path = os.path.join(tmp_dir, "vmp_sub_tmp.ass")
    subs.save(tmp_path, encoding="utf-8")
    return tmp_path


def _escape_ass_path(path: str) -> str:
    """
    Escape đường dẫn cho FFmpeg ass= filter trên Windows.
    Chỉ cần xử lý drive letter colon: C:/... → C\\:/...
    """
    p = path.replace("\\", "/")
    if sys.platform == "win32":
        # C:/path/file.ass → C\\:/path/file.ass
        p = re.sub(r"^([A-Za-z]):/", lambda m: m.group(1) + "\\:/", p)
    return p


def _logo_filter(logo: LogoOptions, logo_idx: int, src: str,
                 video_w: int = OUT_W) -> tuple[str, str]:
    logo_w = int(video_w * logo.scale)
    mx, my = logo.margin_x, logo.margin_y

    if logo.position == "custom":
        # Kéo thả tự do: (pos_x_pct, pos_y_pct) là % vị trí TÂM logo trên
        # khung hình. "w"/"h" trong biểu thức FFmpeg là kích thước logo sau
        # scale, nên lấy tâm rồi trừ nửa w/h để ra góc trên-trái cho overlay.
        xp = max(0.0, min(100.0, logo.pos_x_pct)) / 100.0
        yp = max(0.0, min(100.0, logo.pos_y_pct)) / 100.0
        x = f"(W*{xp:.4f})-w/2"
        y = f"(H*{yp:.4f})-h/2"
    else:
        pos_map = {
            "bottom":    ("(W-w)/2",  f"H-h-{my}"),
            "top":       ("(W-w)/2",  str(my)),
            "top-right": (f"W-w-{mx}", str(my)),
            "top-left":  (str(mx),    str(my)),
        }
        x, y = pos_map.get(logo.position, pos_map["bottom"])

    scale_chain = f"[{logo_idx}:v]scale={logo_w}:-1"
    anim = (getattr(logo, "anim", "none") or "none").lower()
    d = max(0.1, float(getattr(logo, "anim_dur", 0.4) or 0.4))
    t0 = float(logo.start_sec) if logo.start_sec is not None else 0.0

    if anim == "fade":
        scale_chain += f",format=rgba,fade=t=in:st={t0:.3f}:d={d:.3f}:alpha=1"
        if logo.end_sec is not None and logo.end_sec > t0 + d:
            scale_chain += f",fade=t=out:st={max(t0, logo.end_sec - d):.3f}:d={d:.3f}:alpha=1"
    elif anim in ("slide_up", "slide_down", "slide_left", "slide_right", "bounce"):
        ease = f"(1-pow(1-min(1,max(0,(t-{t0:.3f})/{d:.3f})),3))"
        if anim == "slide_up":
            y = f"({y})+(1-{ease})*120"
        elif anim == "slide_down":
            y = f"({y})-(1-{ease})*120"
        elif anim == "slide_left":
            x = f"({x})+(1-{ease})*160"
        elif anim == "slide_right":
            x = f"({x})-(1-{ease})*160"
        elif anim == "bounce":
            y = f"({y})-abs(sin((t-{t0:.3f})*10))*max(0,1-(t-{t0:.3f})/{d:.3f})*45"

    scale_f = f"{scale_chain}[logo_s]"
    enable_clause = ""
    if logo.start_sec is not None and logo.end_sec is not None:
        enable_clause = f":enable='between(t,{logo.start_sec:.3f},{logo.end_sec:.3f})'"
    elif logo.start_sec is not None:
        enable_clause = f":enable='gte(t,{logo.start_sec:.3f})'"
    elif logo.end_sec is not None:
        enable_clause = f":enable='lte(t,{logo.end_sec:.3f})'"
    overlay = f"{src}[logo_s]overlay=x='{x}':y='{y}'{enable_clause}[logo_out]"
    return f"{scale_f};{overlay}", "[logo_out]"


# ── Watermark chữ (drawtext) ──────────────────────────────────────────────────
# LƯU Ý: nhiều bản FFmpeg build sẵn cho Windows (vd BtbN builds trong build.bat)
# KHÔNG có fontconfig, nên tham số `font=<tên font>` của drawtext sẽ không tìm
# thấy font theo tên. Phải dùng `fontfile=<đường dẫn .ttf/.otf>` — luôn hoạt
# động vì không phụ thuộc fontconfig.
_WINDOWS_FONT_CANDIDATES = [
    r"C:\Windows\Fonts\arial.ttf",
    r"C:\Windows\Fonts\segoeui.ttf",
    r"C:\Windows\Fonts\tahoma.ttf",
]
_LINUX_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
]


def find_default_watermark_font() -> str:
    """
    Tự dò 1 font .ttf/.otf hệ thống làm mặc định cho watermark khi người dùng
    không chỉ định font_path. Trả về "" nếu không tìm thấy candidate nào —
    lúc đó bắt buộc người dùng phải tự chọn file font.
    """
    candidates = _WINDOWS_FONT_CANDIDATES if sys.platform == "win32" else _LINUX_FONT_CANDIDATES
    for c in candidates:
        if os.path.exists(c):
            return c
    return ""


def _escape_drawtext_text(text: str) -> str:
    """Escape ký tự đặc biệt cho tham số text= của drawtext filter."""
    text = text.replace("\\", "\\\\")
    text = text.replace(":", "\\:")
    text = text.replace("'", "\u2019")   # drawtext không escape nháy đơn tốt -> đổi thành nháy chữ
    text = text.replace("%", "\\%")
    text = text.replace("\n", " ")
    return text


def _escape_drawtext_path(path: str) -> str:
    """Escape đường dẫn file font cho drawtext filter (giống cách xử lý ass= filter)."""
    p = path.replace("\\", "/")
    if sys.platform == "win32":
        p = re.sub(r"^([A-Za-z]):/", lambda m: m.group(1) + "\\:/", p)
    return p


def _watermark_filter(wm: TextWatermarkOptions, src: str, out_label: str) -> str:
    """Build đoạn filter drawtext cho watermark chữ. Trả về chuỗi filter (có src/out_label)."""
    font_path = wm.font_path or find_default_watermark_font()
    if not font_path or not os.path.exists(font_path):
        raise RuntimeError(
            "Không tìm thấy font .ttf/.otf để vẽ watermark chữ.\n"
            "Chọn file font thủ công ở phần Watermark (vd: C:\\Windows\\Fonts\\arial.ttf)."
        )
    fontfile_escaped = _escape_drawtext_path(font_path)
    text_escaped = _escape_drawtext_text(wm.text)

    opacity = max(0.0, min(1.0, wm.opacity))
    color_hex = wm.color.lstrip("#") or "FFFFFF"
    color_str = f"0x{color_hex}@{opacity}"

    mx, my = wm.margin_x, wm.margin_y
    pos_map = {
        "bottom-right": (f"w-tw-{mx}", f"h-th-{my}"),
        "bottom-left":  (str(mx),      f"h-th-{my}"),
        "top-right":    (f"w-tw-{mx}", str(my)),
        "top-left":     (str(mx),      str(my)),
        "center":       ("(w-tw)/2",   "(h-th)/2"),
    }
    x, y = pos_map.get(wm.position, pos_map["bottom-right"])

    box_part = ""
    if wm.box:
        box_opacity = max(0.0, min(1.0, wm.box_opacity))
        box_part = f":box=1:boxcolor=0x000000@{box_opacity}:boxborderw=10"

    filt = (
        f"drawtext=fontfile='{fontfile_escaped}':text='{text_escaped}':"
        f"fontsize={wm.font_size}:fontcolor={color_str}:x={x}:y={y}{box_part}"
    )
    return f"{src}{filt}{out_label}"


# ── Chữ overlay đa dòng (nhiều item, mỗi item có khung thời gian riêng) ────────
def _text_overlay_item_filter(style: TextOverlayStyle, item: TextOverlayItem) -> str:
    """Build 1 đoạn drawtext= (KHÔNG có src/out_label, dùng để nối chuỗi comma
    với các item khác trong _text_overlays_filter). Dùng enable='between(t,..)'
    để chỉ hiện đúng khung thời gian, và alpha= biến thiên theo t để tạo hiệu
    ứng fade vào/ra — drawtext không hỗ trợ animation trượt/zoom thật sự, nhưng
    fade alpha là cách nhẹ và ổn định nhất không cần overlay PNG động."""
    font_path = style.font_path or find_default_watermark_font()
    if not font_path or not os.path.exists(font_path):
        raise RuntimeError(
            "Không tìm thấy font .ttf/.otf để vẽ chữ overlay.\n"
            "Chọn file font thủ công ở panel Chữ overlay."
        )
    fontfile_escaped = _escape_drawtext_path(font_path)
    text_escaped = _escape_drawtext_text(item.text)

    opacity = max(0.0, min(1.0, style.opacity))
    color_hex = style.color.lstrip("#") or "FFFFFF"

    st, et = float(item.start), float(item.end)
    dur_clip = max(0.05, et - st)
    # Không cho fade dài hơn nửa thời lượng clip — tránh biểu thức alpha sai
    # (âm/định nghĩa chồng lấn) nếu người dùng đặt fade dài hơn cả clip.
    fi = min(max(0.0, style.fade_in_sec), dur_clip / 2)
    fo = min(max(0.0, style.fade_out_sec), dur_clip / 2)

    anim = (getattr(style, "anim", "fade") or "fade").lower()
    if anim == "none":
        fi, fo = 0.0, 0.0

    if fi > 0 or fo > 0:
        alpha_expr = (
            f"if(lt(t,{st}+{fi}),(t-{st})/{max(fi,0.001)},"
            f"if(lt(t,{et}-{fo}),1,({et}-t)/{max(fo,0.001)}))"
        )
        alpha_part = f":alpha='{alpha_expr}'"
    else:
        alpha_part = ""

    fontcolor = f"0x{color_hex}@{opacity}"
    x = f"(w*{style.pos_x_pct}/100)-text_w/2"
    y = f"(h*{style.pos_y_pct}/100)-text_h/2"
    ad = min(0.45, dur_clip / 2)
    if anim == "slide_up":
        y = f"({y})+pow(max(0,1-(t-{st})/{ad:.3f}),2)*60"
    elif anim == "slide_down":
        y = f"({y})-pow(max(0,1-(t-{st})/{ad:.3f}),2)*60"
    elif anim == "slide_left":
        x = f"({x})+pow(max(0,1-(t-{st})/{ad:.3f}),2)*120"
    elif anim == "bounce":
        y = f"({y})-abs(sin((t-{st})*12))*max(0,1-(t-{st})/{ad:.3f})*28"

    box_part = ""
    if style.box:
        box_opacity = max(0.0, min(1.0, style.box_opacity))
        box_part = f":box=1:boxcolor=0x000000@{box_opacity}:boxborderw=10"

    enable_part = f":enable='between(t,{st},{et})'"

    return (
        f"drawtext=fontfile='{fontfile_escaped}':text='{text_escaped}':"
        f"fontsize={style.font_size}:fontcolor={fontcolor}:x={x}:y={y}"
        f"{box_part}{alpha_part}{enable_part}"
    )


def _text_overlays_filter(style: TextOverlayStyle, items: list,
                          src: str, out_label: str) -> str:
    """Nối nhiều drawtext= bằng dấu phẩy trong CÙNG 1 node filter_complex —
    FFmpeg cho phép chain nhiều drawtext liên tiếp mà không cần label trung
    gian giữa mỗi item, gọn hơn nhiều so với tạo N label riêng."""
    if not items:
        return f"{src}copy{out_label}"
    chained = ",".join(_text_overlay_item_filter(style, it) for it in items)
    return f"{src}{chained}{out_label}"


# ── Bộ công cụ Lách Bản Quyền (Anti-Copyright Engine) ─────────────────────────
def _anti_copyright_video_filters(opts: AntiCopyrightOptions) -> list[str]:
    """Tạo danh sách FFmpeg video filters để lách quét bản quyền hình ảnh."""
    filters = []
    if not opts.enabled:
        return filters
    if opts.hflip:
        filters.append("hflip")
    if opts.zoom_pct > 0.05:
        # Cắt viền đều 4 cạnh theo % (vd: zoom 3% -> crop 97%)
        ratio = max(0.80, min(0.995, 1.0 - (opts.zoom_pct / 100.0)))
        filters.append(f"crop=iw*{ratio:.4f}:ih*{ratio:.4f}")
    if opts.color_shift:
        # Lệch màu nhẹ: tương phản +4%, bão hòa +5%, gamma 1.02
        filters.append("eq=contrast=1.04:brightness=0.01:saturation=1.05:gamma=1.02")
    if opts.noise_overlay:
        # Hạt nhiễu vi mô động phá vỡ perceptual hash (pHash)
        filters.append("noise=alls=3:allf=t+u")
    if abs(opts.speed - 1.0) >= 0.005:
        spd = max(0.5, min(2.0, opts.speed))
        filters.append(f"setpts=PTS/{spd:.4f}")
    return filters


def _anti_copyright_audio_filters(opts: AntiCopyrightOptions) -> list[str]:
    """Tạo danh sách FFmpeg audio filters để lách quét bản quyền âm thanh gốc."""
    filters = []
    if not opts.enabled:
        return filters
    spd = opts.speed if abs(opts.speed - 1.0) >= 0.005 else 1.0
    pitch_pct = opts.pitch_shift_pct if abs(opts.pitch_shift_pct) >= 0.1 else 0.0

    if pitch_pct != 0.0:
        pitch_factor = max(0.8, min(1.3, 1.0 + (pitch_pct / 100.0)))
        filters.append(f"asetrate=44100*{pitch_factor:.4f}")
        filters.append("aresample=44100")
        tempo = spd / pitch_factor
        if abs(tempo - 1.0) >= 0.005:
            filters.append(f"atempo={tempo:.4f}")
    elif abs(spd - 1.0) >= 0.005:
        filters.append(f"atempo={spd:.4f}")
    return filters


# ── Main render function ──────────────────────────────────────────────────────
def _duck_filter(main_ref: str, voice_ref: str, opts: "RenderOptions", out_label: str) -> str:
    """Tạo đoạn filter_complex auto-duck: hạ âm lượng `main_ref` (audio gốc
    của video / nhạc nền no-vocals) TỰ ĐỘNG chỉ trong lúc `voice_ref`
    (giọng thuyết minh) đang phát ra tiếng, rồi tự tăng lại khi thuyết minh
    im lặng — dùng sidechaincompress, kỹ thuật ducking chuẩn trong xử lý âm
    thanh. main_ref/voice_ref phải là label filter_complex kiểu "[0:a]"
    hoặc "[2:a]" (kèm ngoặc vuông), CHƯA từng được dùng ở chỗ khác trong
    cùng filter_complex (nếu cần dùng lại thì phải asplit trước khi gọi).

    Khác với mix cố định tỉ lệ (mix_ratio) trước đây: cách cũ hạ âm nền
    ĐỀU 100% thời lượng dù thuyết minh có đang nói hay không, nên đoạn nào
    thuyết minh ngừng nói thì nhạc/tiếng động nền bị nhỏ tiếng vô lý. Duck
    tự nghe theo NĂNG LƯỢNG THỰC TẾ của track voice — không cần biết trước
    timestamp câu thoại (khác cách dựa vào mốc SRT), nên vẫn đúng ngay cả
    khi TTS engine tạo khoảng lặng/độ dài không khớp 100% với SRT gốc.

    normalize=0 trong amix cuối: KHÔNG dùng normalize mặc định của amix
    (mặc định chia đều volume theo số input, tức tự động giảm ~50% cả 2
    track) — vì track nền đã được sidechaincompress hạ âm sẵn theo lúc có
    giọng nói, và track voice cần giữ nguyên độ rõ, không nên bị amix hạ
    thêm 1 lần nữa.
    """
    return (
        f"{voice_ref}asplit=2[duck_voice_a][duck_voice_sc];"
        f"{main_ref}[duck_voice_sc]sidechaincompress="
        f"threshold={opts.duck_threshold}:ratio={opts.duck_ratio}:"
        f"attack={opts.duck_attack}:release={opts.duck_release}:makeup=1"
        f"[duck_bg];"
        f"[duck_bg][duck_voice_a]amix=inputs=2:duration=first:"
        f"dropout_transition=2:normalize=0"
        f"{out_label}"
    )


def _video_layout_filter(opts: "RenderOptions", in_v: str, bg: str) -> str:
    """Tạo filter scale, zoom, pan và fit/fill cho video sang kích thước OUT_W x OUT_H."""
    pan_x = max(0.0, min(1.0, getattr(opts, "video_pan_x", 50.0) / 100.0))
    pan_y = max(0.0, min(1.0, getattr(opts, "video_pan_y", 50.0) / 100.0))
    zoom = max(1.0, min(4.0, getattr(opts, "video_zoom", 1.0)))
    fit_mode = getattr(opts, "video_fit_mode", "fit")

    if fit_mode == "fill":
        # Chế độ lấp đầy toàn màn hình (Crop to Fill 9:16)
        if zoom > 1.01:
            scale_part = f"scale={OUT_W}:{OUT_H}:force_original_aspect_ratio=increase:flags=lanczos,scale=w='trunc(iw*{zoom:.3f}/2)*2':h='trunc(ih*{zoom:.3f}/2)*2':flags=lanczos"
        else:
            scale_part = f"scale={OUT_W}:{OUT_H}:force_original_aspect_ratio=increase:flags=lanczos"
        crop_part = f"crop={OUT_W}:{OUT_H}:'(iw-ow)*{pan_x:.4f}':'(ih-oh)*{pan_y:.4f}'"
        return f"{in_v}{scale_part},{crop_part}[padded]"
    else:
        # Chế độ Fit (Vừa khung hình + nền màu)
        if zoom > 1.01:
            # Phóng to từ chế độ fit
            scale_base = f"scale={OUT_W}:{OUT_H}:force_original_aspect_ratio=decrease:flags=lanczos,scale=w='trunc(iw*{zoom:.3f}/2)*2':h='trunc(ih*{zoom:.3f}/2)*2':flags=lanczos"
            pad_crop = (
                f"crop=w='min(iw,{OUT_W})':h='min(ih,{OUT_H})':x='max(0,(iw-{OUT_W})*{pan_x:.4f})':y='max(0,(ih-{OUT_H})*{pan_y:.4f})',"
                f"pad={OUT_W}:{OUT_H}:max(0,({OUT_W}-iw)/2):max(0,({OUT_H}-ih)/2):color=0x{bg}"
            )
            return f"{in_v}{scale_base},{pad_crop}[padded]"
        else:
            return (
                f"{in_v}"
                f"scale={OUT_W}:{OUT_H}:force_original_aspect_ratio=decrease:flags=lanczos,"
                f"pad={OUT_W}:{OUT_H}:(ow-iw)/2:(oh-ih)/2:color=0x{bg}"
                f"[padded]"
            )


def apply_smart_jumpcut(
    ffmpeg: str,
    ffprobe: str,
    video_path: str,
    out_path: str,
    silence_thresh: float = -30.0,
    min_silence_dur: float = 0.4,
    margin: float = 0.05,
    log_fn: Callable = print,
) -> str:
    """Tự động phát hiện và cắt bỏ các khoảng lặng (Smart Jump-Cut) trong video.
    Giúp video ngắn đạt nhịp điệu dồn dập, loại bỏ đoạn thở dài, ậm ừ, giữ chân người xem."""
    if not os.path.exists(video_path):
        return video_path

    total_dur = _get_duration(ffprobe, video_path)
    if total_dur <= 0:
        return video_path

    log_fn(f"[JUMP-CUT] 🔍 Đang quét khoảng lặng âm thanh (ngưỡng {silence_thresh}dB, độ dài > {min_silence_dur}s)...")
    cmd = [
        ffmpeg, "-y", "-i", video_path, "-vn",
        "-af", f"silencedetect=noise={silence_thresh}dB:d={min_silence_dur}",
        "-f", "null", "-"
    ]
    try:
        proc = subprocess.run(cmd, stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, timeout=120)
        stderr_text = proc.stderr.decode("utf-8", errors="ignore")
    except Exception as e:
        log_fn(f"[JUMP-CUT] ⚠️ Lỗi quét khoảng lặng: {e}. Giữ nguyên video gốc.")
        return video_path

    silences = []
    cur_start = None
    for line in stderr_text.splitlines():
        if "silence_start:" in line:
            m = re.search(r"silence_start:\s*([0-9.]+)", line)
            if m: cur_start = float(m.group(1))
        elif "silence_end:" in line:
            m = re.search(r"silence_end:\s*([0-9.]+)", line)
            if m:
                end = float(m.group(1))
                start = cur_start if cur_start is not None else 0.0
                if end > start:
                    silences.append((start, end))
                cur_start = None

    if not silences:
        log_fn("[JUMP-CUT] ℹ️ Video không có khoảng lặng nào vượt ngưỡng. Giữ nguyên video gốc.")
        return video_path

    keep_segments = []
    cur_pos = 0.0
    for s_start, s_end in silences:
        seg_start = cur_pos
        seg_end = max(seg_start, s_start + margin)
        if seg_end - seg_start > 0.1:
            keep_segments.append((seg_start, seg_end))
        cur_pos = max(seg_end, s_end - margin)

    if cur_pos < total_dur:
        if total_dur - cur_pos > 0.1:
            keep_segments.append((cur_pos, total_dur))

    if not keep_segments or len(keep_segments) <= 1:
        log_fn("[JUMP-CUT] ℹ️ Không có đủ khoảng lặng phân cách để cắt. Giữ nguyên video gốc.")
        return video_path

    total_silence = sum(end - start for start, end in silences)
    log_fn(f"[JUMP-CUT] ✂️ Phát hiện {len(silences)} khoảng lặng (tổng {total_silence:.2f}s). Đang ghép {len(keep_segments)} phân đoạn...")

    filter_parts = []
    concat_inputs = []
    for i, (start, end) in enumerate(keep_segments):
        filter_parts.append(f"[0:v]trim=start={start:.3f}:end={end:.3f},setpts=PTS-STARTPTS[v{i}]")
        filter_parts.append(f"[0:a]atrim=start={start:.3f}:end={end:.3f},asetpts=PTS-STARTPTS[a{i}]")
        concat_inputs.append(f"[v{i}][a{i}]")

    concat_filter = f"{''.join(concat_inputs)}concat=n={len(keep_segments)}:v=1:a=1[outv][outa]"
    full_filter = f"{';'.join(filter_parts)};{concat_filter}"

    concat_cmd = [
        ffmpeg, "-y", "-i", video_path,
        "-filter_complex", full_filter,
        "-map", "[outv]", "-map", "[outa]",
        "-c:v", "libx264", "-preset", "fast", "-crf", "20",
        "-c:a", "aac", "-b:a", "192k",
        out_path
    ]

    try:
        res = subprocess.run(concat_cmd, capture_output=True, timeout=300)
        if res.returncode == 0 and os.path.isfile(out_path) and os.path.getsize(out_path) > 0:
            new_dur = _get_duration(ffprobe, out_path)
            saved = total_dur - new_dur
            log_fn(f"[JUMP-CUT] ✅ Cắt thành công! Đã rút ngắn từ {total_dur:.1f}s còn {new_dur:.1f}s (tiết kiệm {saved:.1f}s khoảng lặng chết).")
            return out_path
    except Exception as e:
        log_fn(f"[JUMP-CUT] ⚠️ Lỗi khi ghép Jump-Cut: {e}")

    return video_path


def _build_multiclip_sequence(
    clips: list[dict],
    opts: RenderOptions,
    log_fn: Callable = print,
    cancel_fn: Callable = lambda: False,
) -> str:
    """Ghép nhiều clip video / B-roll kèm chuyển cảnh xfade thành 1 file tạm."""
    valid = []
    for c in clips:
        p = c.get("path") or opts.video_path
        if p and os.path.exists(p):
            dur = max(0.2, float(c.get("end", 0.0)) - float(c.get("start", 0.0)))
            valid.append({
                "path": p,
                "src_start": max(0.0, float(c.get("src_start", 0.0))),
                "dur": dur,
                "transition": c.get("transition", "none") or "none",
                "transition_dur": float(c.get("transition_dur", 0.5) or 0.5),
            })
    if not valid:
        return opts.video_path

    w0, h0 = _get_video_size(opts.ffprobe, valid[0]["path"])
    if opts.keep_resolution and w0 > 0 and h0 > 0:
        tw, th = w0 - (w0 % 2), h0 - (h0 % 2)
    else:
        tw, th = OUT_W, OUT_H
    bg = opts.bg_color.lstrip("#") or "3a3a3a"

    out_tmp = os.path.join(tempfile.gettempdir(), f"multiclip_{int(time.time() * 1000)}.mp4")
    cmd = [opts.ffmpeg, "-y"]
    fc_parts: list[str] = []

    for i, c in enumerate(valid):
        cmd += ["-ss", f"{c['src_start']:.3f}", "-t", f"{c['dur']:.3f}", "-i", c["path"]]
        fc_parts.append(
            f"[{i}:v]scale={tw}:{th}:force_original_aspect_ratio=decrease,"
            f"pad={tw}:{th}:(ow-iw)/2:(oh-ih)/2:color=#{bg},setsar=1,fps=30,format=yuv420p,"
            f"setpts=PTS-STARTPTS[v{i}]"
        )
        if _has_audio(opts.ffprobe, c["path"]):
            fc_parts.append(
                f"[{i}:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                f"atrim=0:{c['dur']:.3f},asetpts=PTS-STARTPTS[a{i}]"
            )
        else:
            fc_parts.append(f"aevalsrc=0:d={c['dur']:.3f}:s=44100:c=stereo[a{i}]")

    cur_v, cur_a = "[v0]", "[a0]"
    cum_dur = valid[0]["dur"]
    for i in range(1, len(valid)):
        c = valid[i]
        trans = c["transition"]
        td = c["transition_dur"]
        if trans == "none" or td <= 0.05:
            fc_parts.append(f"{cur_v}{cur_a}[v{i}][a{i}]concat=n=2:v=1:a=1[xv{i}][xa{i}]")
            cum_dur += c["dur"]
        else:
            td = min(td, cum_dur * 0.45, c["dur"] * 0.45)
            offset = max(0.0, cum_dur - td)
            fc_parts.append(f"{cur_v}[v{i}]xfade=transition={trans}:duration={td:.3f}:offset={offset:.3f}[xv{i}]")
            fc_parts.append(f"{cur_a}[a{i}]acrossfade=d={td:.3f}:c1=tri:c2=tri[xa{i}]")
            cum_dur = offset + c["dur"]
        cur_v, cur_a = f"[xv{i}]", f"[xa{i}]"

    cmd += [
        "-filter_complex", ";".join(fc_parts),
        "-map", cur_v, "-map", cur_a,
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16",
        "-c:a", "aac", "-b:a", "192k", out_tmp,
    ]
    log_fn(f"[RENDER] 🎞 Đang ghép {len(valid)} clip video & hiệu ứng chuyển cảnh...")
    kw: dict = dict(stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    proc = subprocess.Popen(cmd, **kw)
    while proc.poll() is None:
        if cancel_fn():
            proc.terminate()
            raise RuntimeError("Đã hủy quá trình ghép multi-clip.")
        time.sleep(0.2)
    if proc.returncode != 0 or not os.path.exists(out_tmp):
        err_tail = (proc.stdout.read() if proc.stdout else "")[-600:]
        raise RuntimeError(f"Ghép multi-clip thất bại (code {proc.returncode}): {err_tail}")
    return out_tmp


def run_render(
    opts:        RenderOptions,
    log_fn:      Callable = print,
    cancel_fn:   Callable = lambda: False,
    progress_fn: Callable = lambda p: None,
) -> None:

    # ── Kiểm tra file đầu vào ─────────────────────────────────────────────────
    if not os.path.exists(opts.video_path):
        raise RuntimeError(f"Không tìm thấy Video: {opts.video_path}")

    # Ghép Multi-clip / B-roll & Chuyển cảnh (xfade) nếu có >1 clip hoặc clip đã cắt/trim
    working_video = opts.video_path
    _multiclip_tmp = None
    _vclips = getattr(opts, "video_clips", None) or []
    if _vclips:
        _orig_dur = _get_duration(opts.ffprobe, opts.video_path)
        _need_assemble = (
            len(_vclips) > 1
            or float(_vclips[0].get("src_start", 0.0)) > 0.05
            or (_orig_dur > 0 and abs((float(_vclips[0].get("end", 0.0)) - float(_vclips[0].get("start", 0.0))) - _orig_dur) > 0.25)
        )
        if _need_assemble:
            _multiclip_tmp = _build_multiclip_sequence(_vclips, opts, log_fn=log_fn, cancel_fn=cancel_fn)
            working_video = _multiclip_tmp

    # Áp dụng Smart Jump-Cut nếu được kích hoạt
    if getattr(opts, "jump_cut", False):
        jc_tmp = os.path.join(tempfile.gettempdir(), f"jumpcut_{int(time.time())}.mp4")
        working_video = apply_smart_jumpcut(
            ffmpeg=opts.ffmpeg,
            ffprobe=opts.ffprobe,
            video_path=working_video,
            out_path=jc_tmp,
            silence_thresh=getattr(opts, "jump_cut_silence_thresh", -30.0),
            min_silence_dur=getattr(opts, "jump_cut_min_duration", 0.4),
            margin=getattr(opts, "jump_cut_margin", 0.05),
            log_fn=log_fn,
        )

    has_srt   = bool(opts.srt_path and os.path.exists(opts.srt_path))
    has_voice = bool(opts.audio_path and os.path.exists(opts.audio_path))

    if not has_srt:
        log_fn("[RENDER] ℹ️ Không có file SRT — render không có phụ đề.")
    if not has_voice:
        log_fn("[RENDER] ℹ️ Không có file voiceover — dùng audio gốc của video.")

    dur      = _get_duration(opts.ffprobe, working_video)
    w, h     = _get_video_size(opts.ffprobe, working_video)  # kích thước gốc của video
    bg       = opts.bg_color.lstrip("#") or "3a3a3a"
    has_logo = bool(opts.logo.path and os.path.exists(opts.logo.path))
    has_watermark = bool(opts.watermark.text.strip())
    has_text_overlays = bool(opts.text_overlays)
    has_orig = _has_audio(opts.ffprobe, working_video)
    keep_orig = opts.keep_orig and has_orig

    if opts.keep_orig and not has_orig:
        log_fn("[RENDER] ⚠ Video không có audio — dùng voiceover only")

    # Nếu không có voice thì bắt buộc giữ audio gốc (nếu có)
    if not has_voice:
        keep_orig = has_orig

    # ── Tự động cắt video khớp độ dài audio TTS ──────────────────────────────
    # Chỉ CẮT BỚT khi video DÀI HƠN audio (không kéo dài video nếu ngắn hơn).
    # trim_target_dur > 0 nghĩa là sẽ áp -t vào lệnh FFmpeg cuối cùng — điều
    # này cắt luôn cả stream video (đọc vào từ input gốc) lẫn container output,
    # nên đảm bảo khớp ở cả hai đầu: video gốc trước khi ghép và video output
    # sau khi render.
    trim_target_dur = 0.0
    if opts.auto_trim_to_audio and has_voice:
        _voice_dur = _get_duration(opts.ffprobe, opts.audio_path)
        if _voice_dur > 0 and dur > 0 and _voice_dur < dur:
            trim_target_dur = _voice_dur
            log_fn(
                f"[RENDER] ✂️ Video ({dur:.2f}s) dài hơn audio TTS ({_voice_dur:.2f}s) "
                f"→ tự động cắt bớt video còn {trim_target_dur:.2f}s cho khớp voiceover."
            )
        elif _voice_dur > 0:
            log_fn(
                f"[RENDER] ℹ️ Audio TTS ({_voice_dur:.2f}s) không dài hơn video ({dur:.2f}s) "
                f"— không cần cắt."
            )

    # ── Tách vocal (Demucs) nếu được bật (hoặc dùng bản đã tách sẵn từ Pipeline) ─
    _demucs_tmp_dir = None
    _pre_bg = getattr(opts, "pre_separated_bg_audio", "") or ""
    if _pre_bg and os.path.exists(_pre_bg) and has_orig:
        _bg_audio = _pre_bg
        log_fn(f"[RENDER] 🎵 Dùng nhạc nền Demucs đã tách sẵn: {os.path.basename(_bg_audio)}")
    elif opts.separate_vocals and has_orig:
        try:
            from engines.demucs_engine import (  # type: ignore
                extract_audio_from_video, separate_vocals as _demucs_sep
            )
            import tempfile as _tmp
            _demucs_tmp_dir = _tmp.mkdtemp(prefix="demucs_render_")

            # Trích audio từ video
            extracted_wav = extract_audio_from_video(
                working_video, ffmpeg=opts.ffmpeg, log_fn=log_fn
            )

            # Tách vocal / no_vocals
            stems = _demucs_sep(
                extracted_wav,
                output_dir=_demucs_tmp_dir,
                model=opts.demucs_model,
                log_fn=log_fn,
            )

            # Dùng no_vocals làm nguồn âm nền thay vì audio gốc của video
            _bg_audio = stems["no_vocals"]
            log_fn(f"[RENDER] 🎵 Nhạc nền (no vocals): {_bg_audio}")
        except Exception as e:
            log_fn(f"[RENDER] ⚠ Demucs tách vocal thất bại: {e} — dùng audio gốc.")
            _bg_audio = None
    else:
        _bg_audio = None

    # ── Tạo ASS temp file (chỉ khi có SRT) ───────────────────────────────────
    ass_tmp = None
    if has_srt:
        try:
            render_w = w if (opts.keep_resolution and w > 0) else OUT_W
            render_h = h if (opts.keep_resolution and h > 0) else OUT_H
            ass_tmp     = _srt_to_ass_tempfile(
                opts.srt_path, opts.style, opts.karaoke_words,
                target_w=render_w, target_h=render_h
            )
            ass_escaped = _escape_ass_path(ass_tmp)
            log_fn(f"[RENDER] Subtitle: ASS temp ({render_w}x{render_h}) → {ass_tmp}")
        except Exception as e:
            raise RuntimeError(f"Không thể tạo ASS temp file: {e}")

    # ── Build inputs ──────────────────────────────────────────────────────────
    inputs    = [opts.ffmpeg, "-y", "-i", working_video]
    if has_logo:
        inputs += ["-i", opts.logo.path]
    audio_idx = None
    if has_voice:
        audio_idx = inputs.count("-i")
        inputs += ["-i", opts.audio_path]

    # Kiểm tra BGM
    bgm_file = resolve_bgm_file(opts.bgm) if hasattr(opts, "bgm") and opts.bgm.enabled else None
    has_bgm = bool(bgm_file and os.path.isfile(bgm_file))
    bgm_idx = None
    if has_bgm:
        bgm_idx = inputs.count("-i")
        if opts.bgm.loop:
            inputs += ["-stream_loop", "-1", "-i", bgm_file]
        else:
            inputs += ["-i", bgm_file]
        log_fn(f"[BGM] 🎵 Nhạc nền tự động: {os.path.basename(bgm_file)} "
               f"(loop={opts.bgm.loop}, ducking={opts.bgm.ducking}, "
               f"vol={int(opts.bgm.volume * 100)}%, duck_vol={int(opts.bgm.duck_volume * 100)}%)")

    # ── Build filter_complex ──────────────────────────────────────────────────
    parts = []

    # 1: Tiền xử lý lách bản quyền video (nếu bật) TRƯỚC khi scale/pad hoặc vẽ phụ đề/logo
    ac_v_filters = _anti_copyright_video_filters(opts.anti_copyright)
    if ac_v_filters:
        v_prep = ",".join(ac_v_filters)
        parts.append(f"[0:v]{v_prep}[v_prepped]")
        in_v = "[v_prepped]"
        log_fn(f"[ANTI-CP] 🛡️ Áp dụng bộ lọc lách bản quyền video: {v_prep}")
    else:
        in_v = "[0:v]"

    if opts.keep_resolution:
        # Giữ nguyên tỉ lệ và độ phân giải gốc — chỉ đưa video stream qua
        # (không scale, không pad, không đổi kích thước)
        log_fn(f"[RENDER] Giữ nguyên độ phân giải gốc: {w}x{h}")

        # Vẫn cần ít nhất 1 filter để FFmpeg chấp nhận filter_complex
        # → dùng "null" (no-op filter) làm điểm đi vào
        parts.append(f"{in_v}null[padded]")
        cur = "[padded]"
    else:
        # Scale, Zoom, Pan và Fit/Fill theo cấu hình người dùng
        parts.append(_video_layout_filter(opts, in_v, bg))
        cur = "[padded]"

    # 3: logo overlay (nếu có)
    if has_logo:
        lo_w = w if opts.keep_resolution and w > 0 else OUT_W
        lo_f, cur = _logo_filter(opts.logo, 1, cur, video_w=lo_w)
        parts.append(lo_f)

    # 4: ASS subtitle burn-in (chỉ khi có SRT)
    if has_text_overlays:
        sub_label = "[preoverlay_out]"
    elif has_watermark:
        sub_label = "[presub_out]"
    else:
        sub_label = "[v_out]"
    if has_srt:
        parts.append(f"{cur}ass='{ass_escaped}'{sub_label}")
    else:
        parts.append(f"{cur}copy{sub_label}")
    cur = sub_label

    # 4a2: Chữ overlay đa dòng — vẽ SAU phụ đề, TRƯỚC watermark (watermark
    # luôn nổi trên cùng theo đúng thiết kế đã có của Watermark chữ).
    if has_text_overlays:
        overlay_label = "[presub_out]" if has_watermark else "[v_out]"
        parts.append(_text_overlays_filter(opts.text_overlay_style, opts.text_overlays, cur, overlay_label))
        cur = overlay_label

    # 4b: Watermark chữ (drawtext) — vẽ sau cùng để luôn nổi trên phụ đề/logo
    if has_watermark:
        parts.append(_watermark_filter(opts.watermark, cur, "[v_out]"))

    # 5: audio mix — hỗ trợ kết hợp Voiceover, Audio gốc/Demucs và Nhạc nền (Auto BGM + Smart Ducking)
    ac_a_filters = _anti_copyright_audio_filters(opts.anti_copyright)
    if ac_a_filters and has_orig:
        a_prep = ",".join(ac_a_filters)
        parts.append(f"[0:a]{a_prep}[orig_a_prepped]")
        orig_a_tag = "[orig_a_prepped]"
        log_fn(f"[ANTI-CP] 🛡️ Áp dụng bộ lọc lách bản quyền âm thanh gốc: {a_prep}")
    else:
        orig_a_tag = "[0:a]"

    if _bg_audio and has_voice:
        # Có Demucs no_vocals + voiceover → nhập no_vocals như input mới
        demucs_idx = inputs.count("-i")
        inputs += ["-i", _bg_audio]
        orig_a_tag = f"[{demucs_idx}:a]"

    # Chuẩn hoá âm lượng video gốc & voiceover (0.0 -> 2.0)
    eff_orig_vol = max(0.0, min(2.0, float(opts.mix_ratio if opts.orig_volume is None else opts.orig_volume)))
    eff_voice_vol = max(0.0, min(2.0, float(opts.voice_volume)))
    log_fn(f"[AUDIO] 🔊 Âm lượng: Video={eff_orig_vol:.0%} · Voice={eff_voice_vol:.0%}")

    # Tạo stream voiceover đã chỉnh âm lượng (nếu có voice)
    voice_a_tag = ""
    if has_voice:
        if abs(eff_voice_vol - 1.0) > 0.005:
            parts.append(f"[{audio_idx}:a]volume={eff_voice_vol:.3f}[voice_vol]")
            voice_a_tag = "[voice_vol]"
        else:
            voice_a_tag = f"[{audio_idx}:a]"

    # Chuẩn bị BGM stream (nếu có)
    if has_bgm and bgm_idx is not None:
        dur_target = trim_target_dur if trim_target_dur > 0 else dur
        bgm_filters = [f"volume={max(0.01, min(2.0, opts.bgm.volume)):.3f}"]
        if opts.bgm.fade_out_sec > 0 and dur_target > opts.bgm.fade_out_sec:
            fo_st = dur_target - opts.bgm.fade_out_sec
            bgm_filters.append(f"afade=t=out:st={fo_st:.2f}:d={opts.bgm.fade_out_sec:.2f}")
        parts.append(f"[{bgm_idx}:a]{','.join(bgm_filters)}[bgm_base]")
        duck_ratio = max(3.0, min(20.0, opts.bgm.volume / max(0.005, opts.bgm.duck_volume) * 2.2))

        # Phân nhánh theo sự hiện diện của Voiceover và Audio gốc (hoặc Demucs no_vocals):
        _keep_orig_or_demucs = keep_orig or bool(_bg_audio)
        if has_voice and _keep_orig_or_demucs:
            # Có cả 3 luồng: Voiceover, Nhạc nền BGM, Audio gốc
            if opts.bgm.ducking:
                parts.append(f"{voice_a_tag}asplit=3[v_main][v_bgm_sc][v_orig_sc]")
                parts.append(f"[bgm_base][v_bgm_sc]sidechaincompress=threshold=0.03:ratio={duck_ratio:.1f}:attack=15:release=350:makeup=1[bgm_ducked]")
                if opts.duck_mode:
                    parts.append(f"{orig_a_tag}[v_orig_sc]sidechaincompress=threshold={opts.duck_threshold}:ratio={opts.duck_ratio}:attack={opts.duck_attack}:release={opts.duck_release}:makeup=1[orig_ducked]")
                    parts.append("[v_main][bgm_ducked][orig_ducked]amix=inputs=3:duration=first:dropout_transition=2:normalize=0[a_out]")
                else:
                    parts.append(f"{orig_a_tag}volume={eff_orig_vol:.3f}[orig_vol]")
                    parts.append("[v_main][bgm_ducked][orig_vol]amix=inputs=3:duration=first:dropout_transition=2:normalize=0[a_out]")
            else:
                parts.append(f"{orig_a_tag}volume={eff_orig_vol:.3f}[orig_vol]")
                parts.append(f"{voice_a_tag}[bgm_base][orig_vol]amix=inputs=3:duration=first:dropout_transition=2:normalize=0[a_out]")
            map_args = ["-map", "[v_out]", "-map", "[a_out]"]

        elif has_voice:
            # Có Voiceover + Nhạc nền BGM (không giữ audio gốc)
            if opts.bgm.ducking:
                parts.append(f"{voice_a_tag}asplit=2[v_main][v_bgm_sc]")
                parts.append(f"[bgm_base][v_bgm_sc]sidechaincompress=threshold=0.03:ratio={duck_ratio:.1f}:attack=15:release=350:makeup=1[bgm_ducked]")
                parts.append("[v_main][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[a_out]")
            else:
                parts.append(f"{voice_a_tag}[bgm_base]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[a_out]")
            map_args = ["-map", "[v_out]", "-map", "[a_out]"]

        elif keep_orig:
            # Không có Voiceover, có Audio gốc + Nhạc nền BGM
            parts.append(f"{orig_a_tag}volume={eff_orig_vol:.3f}[orig_vol]")
            if opts.bgm.ducking:
                parts.append("[orig_vol]asplit=2[orig_play][orig_sc]")
                parts.append(f"[bgm_base][orig_sc]sidechaincompress=threshold=0.03:ratio={duck_ratio:.1f}:attack=15:release=350:makeup=1[bgm_ducked]")
                parts.append("[orig_play][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[a_out]")
            else:
                parts.append("[orig_vol][bgm_base]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[a_out]")
            map_args = ["-map", "[v_out]", "-map", "[a_out]"]

        else:
            # Chỉ có duy nhất Nhạc nền BGM
            parts.append("[bgm_base]anull[a_out]")
            map_args = ["-map", "[v_out]", "-map", "[a_out]"]

    elif _bg_audio and has_voice:
        # Không có BGM: Có Demucs no_vocals + voiceover
        if opts.duck_mode:
            parts.append(_duck_filter(orig_a_tag, voice_a_tag, opts, "[a_out]"))
        else:
            parts.append(f"{orig_a_tag}volume={eff_orig_vol:.3f}[orig_vol]")
            parts.append(
                f"{voice_a_tag}[orig_vol]"
                f"amix=inputs=2:duration=first:dropout_transition=2:normalize=0[a_out]"
            )
        map_args = ["-map", "[v_out]", "-map", "[a_out]"]
    elif has_voice and keep_orig:
        # Không có BGM: Có voice + giữ audio gốc → mix 2 luồng
        if opts.duck_mode:
            parts.append(_duck_filter(orig_a_tag, voice_a_tag, opts, "[a_out]"))
        else:
            parts.append(f"{orig_a_tag}volume={eff_orig_vol:.3f}[orig_vol]")
            parts.append(
                f"[orig_vol]{voice_a_tag}"
                f"amix=inputs=2:duration=first:dropout_transition=2:normalize=0[a_out]"
            )
        map_args = ["-map", "[v_out]", "-map", "[a_out]"]
    elif has_voice:
        # Chỉ có voice, không giữ audio gốc
        if voice_a_tag != f"[{audio_idx}:a]":
            map_args = ["-map", "[v_out]", "-map", voice_a_tag]
        else:
            map_args = ["-map", "[v_out]", "-map", f"{audio_idx}:a"]
    elif keep_orig:
        # Không có voice, giữ audio gốc
        if abs(eff_orig_vol - 1.0) > 0.005:
            parts.append(f"{orig_a_tag}volume={eff_orig_vol:.3f}[orig_vol]")
            map_args = ["-map", "[v_out]", "-map", "[orig_vol]"]
        elif ac_a_filters:
            map_args = ["-map", "[v_out]", "-map", "[orig_a_prepped]"]
        else:
            map_args = ["-map", "[v_out]", "-map", "0:a"]
    else:
        # Không có voice, không có audio gốc → render mute
        log_fn("[RENDER] ⚠ Không có audio nào — render mute.")
        map_args = ["-map", "[v_out]", "-an"]

    # 5b: Mix các hiệu ứng âm thanh (SFX) từ Timeline nếu có
    valid_sfx = [
        s for s in (getattr(opts, "sfx_clips", None) or [])
        if s.get("path") and os.path.exists(s["path"]) and float(s.get("volume", 1.0)) > 0.0
    ]
    if valid_sfx:
        sfx_tags: list[str] = []
        for j, s in enumerate(valid_sfx):
            sfx_idx = inputs.count("-i")
            inputs += ["-i", s["path"]]
            st_ms = max(0, int(round(float(s.get("start", 0.0)) * 1000)))
            svol = max(0.01, min(2.0, float(s.get("volume", 1.0))))
            parts.append(
                f"[{sfx_idx}:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                f"volume={svol:.3f},adelay={st_ms}|{st_ms}[sfx_{j}]"
            )
            sfx_tags.append(f"[sfx_{j}]")
        if "-an" in map_args:
            if len(sfx_tags) == 1:
                map_args = ["-map", "[v_out]", "-map", sfx_tags[0]]
            else:
                parts.append(
                    f"{''.join(sfx_tags)}amix=inputs={len(sfx_tags)}:duration=longest:normalize=0[a_sfx_out]"
                )
                map_args = ["-map", "[v_out]", "-map", "[a_sfx_out]"]
        else:
            base_a = map_args[3]
            parts.append(
                f"{base_a}{''.join(sfx_tags)}amix=inputs={1 + len(sfx_tags)}:duration=first:dropout_transition=2:normalize=0[a_sfx_out]"
            )
            map_args = ["-map", "[v_out]", "-map", "[a_sfx_out]"]
        log_fn(f"[AUDIO] 🔊 Đã mix {len(valid_sfx)} hiệu ứng SFX vào timeline.")

    fc = ";".join(parts)

    # ── Chọn encoder: GPU (NVENC) hoặc CPU (libx264) ─────────────────────────
    use_gpu = opts.use_gpu
    if use_gpu and not check_nvenc_available(opts.ffmpeg, opts.gpu_encoder):
        log_fn(f"[RENDER] ⚠ Không tìm thấy encoder {opts.gpu_encoder} trong FFmpeg "
               f"(thiếu driver NVIDIA hoặc bản FFmpeg không hỗ trợ) — chuyển về CPU (libx264).")
        use_gpu = False

    if use_gpu:
        video_codec_args = [
            "-c:v", opts.gpu_encoder,
            "-preset", _nvenc_preset(opts.preset),
            "-rc", "vbr",
            "-cq", str(opts.crf),
            "-b:v", "0",
        ]
    else:
        video_codec_args = ["-c:v", "libx264", "-preset", opts.preset, "-crf", str(opts.crf)]

    # ── Build full command ────────────────────────────────────────────────────
    out_args = video_codec_args + [
        "-c:a", "aac",
        "-b:a", opts.audio_bitrate,
        "-movflags", "+faststart",
    ]
    if trim_target_dur > 0:
        # -t đặt ở output: giới hạn thời lượng cả video lẫn audio của file
        # xuất ra đúng bằng độ dài audio TTS (cắt phần dư nếu video dài hơn).
        out_args += ["-t", f"{trim_target_dur:.3f}"]
    out_args.append(opts.output_path)

    cmd = (
        inputs
        + ["-filter_complex", fc]
        + map_args
        + out_args
    )

    mode_str = f"GIỮ NGUYÊN ({w}x{h})" if opts.keep_resolution else f"{OUT_W}x{OUT_H} {'16:9' if OUT_W > OUT_H else '9:16'}"
    log_fn(f"[RENDER] Mode: {mode_str} | bg=#{bg} | "
           f"{opts.style.font_name} {opts.style.font_size}px")
    log_fn(f"[RENDER] Encoder: {'GPU - ' + opts.gpu_encoder if use_gpu else 'CPU - libx264'}")
    log_fn(f"[RENDER] Logo:     {'OK - ' + os.path.basename(opts.logo.path) if has_logo else 'khong co'}")
    log_fn(f"[RENDER] Watermark:{' OK - ' + repr(opts.watermark.text) if has_watermark else ' khong co'}")
    log_fn(f"[RENDER] Text overlay:{f' {len(opts.text_overlays)} item' if has_text_overlays else ' khong co'}")
    if opts.style.karaoke:
        n_lines = len(opts.karaoke_words)
        log_fn(f"[RENDER] Karaoke: BAT — {n_lines} dong co du lieu timing"
               + (" (CANH BAO: 0 dong co du lieu — se hien phu de binh thuong, khong co hieu ung)" if n_lines == 0 else ""))
    log_fn(f"[RENDER] Subtitle: {'OK - ' + os.path.basename(opts.srt_path) if has_srt else 'khong co (render khong phu de)'}")
    _audio_mode = "mix goc+voice"
    if has_voice and keep_orig:
        _audio_mode = f"auto-duck (threshold={opts.duck_threshold}, ratio={opts.duck_ratio}x)" if opts.duck_mode else f"mix co dinh {int(opts.mix_ratio*100)}%"
    elif has_voice:
        _audio_mode = "voiceover only"
    elif keep_orig:
        _audio_mode = "audio goc"
    else:
        _audio_mode = "mute"
    if has_bgm and bgm_file:
        duck_info = f"ducking={int(opts.bgm.duck_volume*100)}%" if opts.bgm.ducking else "no-duck"
        _audio_mode += f" + BGM ({os.path.basename(bgm_file)}, vol={int(opts.bgm.volume*100)}%, {duck_info})"
    log_fn(f"[RENDER] Audio:    {_audio_mode}")
    if trim_target_dur > 0:
        log_fn(f"[RENDER] Cat video: BAT — output se dai {trim_target_dur:.2f}s (khop audio TTS)")
    log_fn(f"[RENDER] FFmpeg: {' '.join(cmd[:6])} ...")

    # ── Chạy FFmpeg ───────────────────────────────────────────────────────────
    stderr_lines: list[str] = []
    try:
        proc = subprocess.Popen(
            cmd,
            stderr=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            universal_newlines=True,
            encoding="utf-8",
            errors="replace",
            env=_get_fontconfig_env(),
        )
        time_re = re.compile(r"time=(\d+):(\d+):([\d.]+)")

        for line in proc.stderr:
            line = line.rstrip()
            stderr_lines.append(line)

            if cancel_fn():
                proc.terminate()
                raise RuntimeError("Render bị huỷ.")

            # In dòng lỗi quan trọng ngay lập tức
            low = line.lower()
            if any(k in low for k in (
                "error", "invalid", "no such", "not found",
                "failed", "unable", "cannot", "undefined",
                "conversion failed", "no streams"
            )):
                log_fn(f"[FFMPEG ERR] {line}")

            # Cập nhật progress
            m = time_re.search(line)
            effective_dur = trim_target_dur if trim_target_dur > 0 else (
                (dur / opts.anti_copyright.speed)
                if (opts.anti_copyright.enabled and opts.anti_copyright.speed > 0)
                else dur
            )
            if m and effective_dur > 0:
                h, mn, s = int(m.group(1)), int(m.group(2)), float(m.group(3))
                progress_fn(min((h * 3600 + mn * 60 + s) / effective_dur, 1.0))

        proc.wait()

        if proc.returncode not in (0, None):
            # In 40 dòng stderr cuối để debug
            log_fn(f"[RENDER] ❌ FFmpeg exit code {proc.returncode}")
            log_fn("[RENDER] === STDERR (40 dong cuoi) ===")
            for l in stderr_lines[-40:]:
                log_fn(f"  {l}")
            log_fn("[RENDER] ===========================")
            raise RuntimeError(
                f"FFmpeg lỗi (code {proc.returncode}). "
                f"Kiểm tra LOG để xem chi tiết lỗi."
            )

    finally:
        # Dọn file ASS tạm dù thành công hay thất bại
        if ass_tmp and os.path.exists(ass_tmp):
            try:
                os.remove(ass_tmp)
            except Exception:
                pass
        # Dọn thư mục Demucs temp
        if _demucs_tmp_dir and os.path.isdir(_demucs_tmp_dir):
            try:
                import shutil as _shutil
                _shutil.rmtree(_demucs_tmp_dir, ignore_errors=True)
            except Exception:
                pass
        # Dọn file multi-clip temp
        if _multiclip_tmp and os.path.exists(_multiclip_tmp):
            try:
                os.remove(_multiclip_tmp)
            except Exception:
                pass

    progress_fn(1.0)
    log_fn(f"[RENDER] ✅ Hoàn tất → {opts.output_path}")


# ── CLI ────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser(
        description="Bước 4 — Render video 9:16 nền xám với phụ đề & logo.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Vi du:
  python step4_render.py video.mp4 vi.srt voice.mp3
  python step4_render.py video.mp4 vi.srt voice.mp3 --bg 2d2d2d
  python step4_render.py video.mp4 vi.srt voice.mp3 --logo logo.png --logo-pos top-right
  python step4_render.py video.mp4 vi.srt voice.mp3 --font Cordelia --font-size 32 -o out.mp4
""")
    p.add_argument("video")
    p.add_argument("srt")
    p.add_argument("audio")
    p.add_argument("-o", "--output",      default="")
    p.add_argument("--bg",               default="3a3a3a")
    p.add_argument("--logo",             default="")
    p.add_argument("--logo-scale",       default=0.25,  type=float)
    p.add_argument("--logo-pos",         default="bottom",
                   choices=["bottom","top","top-left","top-right"])
    p.add_argument("--watermark-text",   default="")
    p.add_argument("--watermark-font",   default="")
    p.add_argument("--watermark-size",   default=24,    type=int)
    p.add_argument("--watermark-color",  default="FFFFFF")
    p.add_argument("--watermark-opacity",default=0.6,   type=float)
    p.add_argument("--watermark-pos",    default="bottom-right",
                   choices=["bottom-right","bottom-left","top-right","top-left","center"])
    p.add_argument("--font",             default="Cordelia")
    p.add_argument("--font-size",        default=28,    type=int)
    p.add_argument("--margin-v",         default=80,    type=int)
    p.add_argument("--sub-bg-box",       action="store_true",
                   help="Bật hộp nền màu phía sau chữ phụ đề")
    p.add_argument("--sub-bg-color",     default="000000",
                   help="Màu nền hộp phụ đề, hex RRGGBB (không #)")
    p.add_argument("--sub-bg-opacity",   default=0.5,   type=float,
                   help="Độ trong suốt nền phụ đề: 0.0 (trong suốt) - 1.0 (đục)")
    p.add_argument("--sub-bg-margin-v",  default=40,    type=int,
                   help="Khoảng cách từ đáy khung hình tới hộp nền (chỉ dùng khi --sub-bg-box bật)")
    p.add_argument("--mix",              default=0.4,   type=float)
    p.add_argument("--duck-mode",        action="store_true",
                   help="Tự động hạ âm lượng audio gốc CHỈ lúc thuyết minh đang nói (thay vì mix cố định --mix)")
    p.add_argument("--duck-threshold",   default=0.05,  type=float)
    p.add_argument("--duck-ratio",       default=8.0,   type=float)
    p.add_argument("--duck-attack",      default=5.0,   type=float, help="ms")
    p.add_argument("--duck-release",     default=300.0, type=float, help="ms")
    p.add_argument("--no-orig-audio",    action="store_true")
    p.add_argument("--auto-trim-to-audio", action="store_true",
                   help="Tự động cắt bớt video nếu dài hơn audio TTS, cho khớp độ dài voiceover")
    p.add_argument("--gpu",              action="store_true",
                   help="Encode bằng GPU NVIDIA (NVENC) thay vì CPU")
    p.add_argument("--gpu-encoder",      default="h264_nvenc",
                   choices=["h264_nvenc", "hevc_nvenc"])
    p.add_argument("--crf",              default=22,    type=int)
    p.add_argument("--preset",           default="fast")
    p.add_argument("--ffmpeg",           default="ffmpeg")
    p.add_argument("--ffprobe",          default="ffprobe")
    args = p.parse_args()

    for f, label in [(args.video,"video"),(args.srt,"SRT"),(args.audio,"audio")]:
        if not os.path.exists(f):
            print(f"Khong tim thay {label}: {f}"); __import__("sys").exit(1)

    out  = args.output or os.path.splitext(args.video)[0] + "_FINAL_916.mp4"
    opts = RenderOptions(
        video_path  = args.video,
        srt_path    = args.srt,
        audio_path  = args.audio,
        output_path = out,
        logo        = LogoOptions(path=args.logo, scale=args.logo_scale,
                                   position=args.logo_pos),
        watermark   = TextWatermarkOptions(
            text=args.watermark_text, font_path=args.watermark_font,
            font_size=args.watermark_size, color=args.watermark_color,
            opacity=args.watermark_opacity, position=args.watermark_pos,
        ),
        style       = SubtitleStyle(font_name=args.font, font_size=args.font_size,
                                     margin_v=args.margin_v,
                                     bg_box=args.sub_bg_box, bg_color=args.sub_bg_color,
                                     bg_opacity=args.sub_bg_opacity, bg_margin_v=args.sub_bg_margin_v),
        keep_orig   = not args.no_orig_audio,
        mix_ratio   = args.mix,
        duck_mode      = args.duck_mode,
        duck_threshold = args.duck_threshold,
        duck_ratio     = args.duck_ratio,
        duck_attack    = args.duck_attack,
        duck_release   = args.duck_release,
        crf         = args.crf,
        preset      = args.preset,
        bg_color    = args.bg,
        ffmpeg      = args.ffmpeg,
        ffprobe     = args.ffprobe,
        auto_trim_to_audio = args.auto_trim_to_audio,
        use_gpu     = args.gpu,
        gpu_encoder = args.gpu_encoder,
    )
    try:
        run_render(opts)
    except Exception as e:
        print(f"LOI: {e}"); __import__("sys").exit(1)