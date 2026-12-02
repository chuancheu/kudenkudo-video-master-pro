"""
================================================================================
KUDENKUDO VIDEO MASTER PRO — GRAPHICAL USER INTERFACE (GUI)
================================================================================
Phiên bản: v6.2.1.7 
Tác giả: Phan Huỳnh Long - Kudenkudo
"""
from __future__ import annotations
import os, sys, re, shutil, asyncio, threading, time, subprocess, tempfile, multiprocessing
import customtkinter as ctk
import tkinter as tk
from tkinter import filedialog, messagebox, colorchooser
from PIL import Image, ImageTk
import yt_dlp

# Patch tương thích PyAV >= 19.0.0 với faster-whisper (sửa lỗi 'metadata_errors')
try:
    import av
    _orig_av_open = av.open
    def _safe_av_open(*args, **kwargs):
        if "metadata_errors" in kwargs:
            try:
                return _orig_av_open(*args, **kwargs)
            except TypeError:
                kwargs.pop("metadata_errors", None)
                return _orig_av_open(*args, **kwargs)
        return _orig_av_open(*args, **kwargs)
    av.open = _safe_av_open
except Exception:
    pass

sys.path.insert(0, os.path.dirname(__file__))
from config import (load_config, save_config, LANG_MAP, LANG_LABELS,
                    label_from_google_code, hex_to_ass, ass_to_hex,
                    LOGO_POSITIONS, GEMINI_MODELS, FONTS)
from pipeline import Pipeline, PipelineConfig, PipelineResult
from step1_stt import run_stt, _MODELS_DIR, _MODEL_REPO, _is_model_cached, _get_model_size_mb, delete_model_cache, load_whisper_model

# Import an toàn từ step2_translate
try:
    from step2_translate import run_translate, ENGINES, ENGINE_LABELS
except ImportError:
    ENGINES = ["gemini", "microsoft", "deepseek", "zipu", "google"]
    ENGINE_LABELS = {
        "gemini": "Gemini AI (Google)", "microsoft": "Microsoft Translator",
        "deepseek": "DeepSeek AI", "zipu": "Zipu AI",
        "google": "Google Translate (miễn phi)"
    }

# Import an toàn từ step3_voiceover
from step3_voiceover import run_voiceover, preview_voice, preview_voice_async, TTS_ENGINES, DEFAULT_VOICES
try:
    from step3_voiceover import (VOICES_PER_ENGINE, VIENEU_PRESET_VOICES,
                                  detect_speakers, parse_srt_conversation,
                                  DEFAULT_BATCH_VOICES, REALTIME_VOICE_LABEL,
                                  list_vbee_voices)
except ImportError:
    VOICES_PER_ENGINE = {
        "edge":      ["vi-VN-HoaiMyNeural", "vi-VN-NamMinhNeural"],
        "vieneu":    ["Bình An", "Ngọc Lan", "Gia Bảo", "Thái Sơn", "Đức Trí",
                      "Mỹ Duyên", "Trúc Ly", "Xuân Vĩnh", "Trọng Hữu", "Ngọc Linh"],
        "piper":     ["(Chọn file .onnx)"],
        "omnivoice": ["(Kết nối server để lấy danh sách)"],
    }
    VIENEU_PRESET_VOICES = ["Bình An", "Ngọc Lan", "Gia Bảo", "Thái Sơn", "Đức Trí",
                             "Mỹ Duyên", "Trúc Ly", "Xuân Vĩnh", "Trọng Hữu", "Ngọc Linh"]
    DEFAULT_BATCH_VOICES  = {"HN - Ngọc Huyền": "hn_female_ngochuyen_full_48k-fhg"}
    REALTIME_VOICE_LABEL  = "Ngọc Huyền (duy nhất hỗ trợ Realtime)"
    def list_vbee_voices(*a, **kw): return []
    def detect_speakers(*a, **kw): return []
    def parse_srt_conversation(*a, **kw): return []

# ── Hằng số engine bổ sung (Piper / OmniVoice) ───────────────────────────────
try:
    from engines.piper_engine import DEFAULT_PIPER_EXE, PIPER_VI_MODELS
except ImportError:
    DEFAULT_PIPER_EXE = "piper"
    PIPER_VI_MODELS   = {
        "vi_VN-vais1000-medium": "~63 MB",
        "vi_VN-vivos-x_low":     "~5 MB",
        "vi_VN-25hours-single":  "~63 MB",
    }

try:
    from engines.omnivoice_engine import DEFAULT_OMNIVOICE_URL, OMNIVOICE_SAMPLE_VOICES
except ImportError:
    DEFAULT_OMNIVOICE_URL   = "http://localhost:8090"
    OMNIVOICE_SAMPLE_VOICES = []

OMNIVOICE_AUTO_VOICE_LABEL = "(để trống = auto voice)"

try:
    from engines.piper_engine import DEFAULT_PIPER_EXE, PIPER_VI_MODELS
except ImportError:
    DEFAULT_PIPER_EXE = "piper"
    PIPER_VI_MODELS   = {
        "vi_VN-vais1000-medium": "~63 MB",
        "vi_VN-vivos-x_low":     "~5 MB",
        "vi_VN-25hours-single":  "~63 MB",
    }

from step4_render import run_render, RenderOptions, SubtitleStyle, LogoOptions, TextWatermarkOptions, TextOverlayStyle, TextOverlayItem, AntiCopyrightOptions, BgmOptions, _get_duration, extract_frame, check_nvenc_available
try:
    from step_music import run_music, MusicOptions
except ImportError:
    run_music = None
    MusicOptions = None
try:
    from step_story_reader import run_story_reader, load_text_from_file, SUPPORTED_EXTS as STORY_EXTS
except ImportError:
    run_story_reader = None
    load_text_from_file = None
    STORY_EXTS = (".txt", ".docx")
try:
    from step_image_render import run_image_render, SUPPORTED_IMAGE_EXTS
except ImportError:
    run_image_render = None
    SUPPORTED_IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".bmp")
try:
    from step_story_video import run_story_to_video, split_text_to_lines
except ImportError:
    run_story_to_video = None
    split_text_to_lines = None
try:
    from video_player_widget import open_preview_window, vlc_available
except ImportError:
    open_preview_window = None
    vlc_available = lambda: False
from timeline_widget import TimelineWidget, _ts_short as _tl_ts_short
from live_preview_panel import LivePreviewPanel
import step4_render as _s4mod
from media_panel import MediaPanel
from ads_config import load_ads_config, save_ads_config, open_landing_page
from tts_server_panel import TTSServerControlPanel
import pysubs2
from subtitle_effects import CAPCUT_SUBTITLE_PRESETS, split_srt_to_short_phrases, add_auto_emojis_to_srt, apply_preset_to_style
from batch_engine import BatchRunner, BatchMode, BatchItem, BatchSummary, scan_video_files

APP_NAME = "KUDENKUDO VIDEO MASTER PRO"
APP_VERSION = "6.2.1.7"

ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

C = {
    "bg":      "#0e0e10", "panel":  "#0a0a0b", "card":   "#18181a",
    "card2":   "#1d1d20",
    "border":  "#2a2a2e", "blue":   "#00d9c0", "blue_h": "#2ef0d6",
    "green":   "#3fb950", "green_h":"#56d364", "red":    "#f85149",
    "red_h":   "#ff6b64", "amber":  "#e3b341", "purple": "#a685f5",
    "pink":    "#e3427a",
    "muted":   "#8b949e", "text":   "#e8e8ec", "text2":  "#c9d1d9",
    "accent":  "#00d9c0", "dim":    "#6b6b70",
    # Màu riêng theo yêu cầu: nút "Chọn file" (browse) và nút "Chạy lệnh" (run)
    "pick":    "#337196", "pick_h": "#3d84ad",
    "run":     "#5d8aa8", "run_h":  "#729bb7",
}

# Các điểm dừng màu cho dải gradient phát sáng dưới top bar (RGB)
GRADIENT_STOPS = [(31, 111, 235), (163, 113, 247), (227, 66, 122)]

VOICES = [
    "vi-VN-HoaiMyNeural","vi-VN-NamMinhNeural",
    "en-US-JennyNeural","en-US-GuyNeural",
    "zh-CN-XiaoxiaoNeural","zh-CN-YunxiNeural",
    "ja-JP-NanamiNeural","ko-KR-SunHiNeural",
]
STEP_NAMES = ["1·STT","2·Dịch","3·Voice","4·Render"]

# ══════════════════════════════════════════════════════════════════════════════
# SHARED WIDGETS
# ══════════════════════════════════════════════════════════════════════════════
def _card(p, **kw):
    kw.setdefault("fg_color", C["card"])
    kw.setdefault("corner_radius", 14)
    kw.setdefault("border_width", 1)
    kw.setdefault("border_color", C["border"])
    return ctk.CTkFrame(p, **kw)

def _sec(p, t):
    row = ctk.CTkFrame(p, fg_color="transparent")
    row.pack(fill="x", padx=12, pady=(12, 6))
    ctk.CTkLabel(row, text=t, font=("Courier New", 11, "bold"),
                 text_color=C["accent"]).pack(side="left")
    ctk.CTkFrame(row, fg_color=C["border"], height=1).pack(
        side="left", fill="x", expand=True, padx=(10, 0), pady=(2, 0))

def _make_scrollable_frame(parent, fg_color="transparent"):
    """Khung cuộn dọc dựng thủ công bằng Canvas + CTkScrollbar."""
    outer = ctk.CTkFrame(parent, fg_color=fg_color)

    canvas = tk.Canvas(outer, highlightthickness=0, borderwidth=0, bg=C["bg"])
    vsb = ctk.CTkScrollbar(outer, orientation="vertical", command=canvas.yview)
    canvas.configure(yscrollcommand=vsb.set)
    canvas.pack(side="left", fill="both", expand=True)
    vsb.pack(side="right", fill="y")

    inner = ctk.CTkFrame(canvas, fg_color=fg_color)
    inner_id = canvas.create_window((0, 0), window=inner, anchor="nw")

    def _on_inner_configure(_e=None):
        canvas.configure(scrollregion=canvas.bbox("all"))
    inner.bind("<Configure>", _on_inner_configure)

    def _on_canvas_configure(event):
        canvas.itemconfig(inner_id, width=event.width)
    canvas.bind("<Configure>", _on_canvas_configure)

    def _on_mousewheel(event):
        canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
    def _bind_wheel(_e=None):
        canvas.bind_all("<MouseWheel>", _on_mousewheel)
    def _unbind_wheel(_e=None):
        canvas.unbind_all("<MouseWheel>")
    canvas.bind("<Enter>", _bind_wheel)
    canvas.bind("<Leave>", _unbind_wheel)

    outer._vmp_scroll_canvas = canvas  # lưu ref để _show_page refresh khi trang hiện ra
    return outer, inner

def _toggle_pills(parent, values, initial=None, selected_color=None, command=None, **kw):
    
    kw.setdefault("fg_color", C["bg"])
    kw.setdefault("selected_color", selected_color or C["green"])
    kw.setdefault("selected_hover_color", selected_color or C["green_h"])
    kw.setdefault("unselected_color", C["card2"])
    kw.setdefault("unselected_hover_color", C["border"])
    kw.setdefault("text_color", C["text2"])
    kw.setdefault("corner_radius", 18)
    kw.setdefault("height", 30)
    kw.setdefault("font", ("Arial", 11))
    sb = ctk.CTkSegmentedButton(parent, values=values, command=command, **kw)
    if initial is not None:
        sb.set(initial)
    return sb

def _blend_hex_preview(fg_hex: str, bg_hex: str, opacity: float) -> str:
    
    try:
        fg = fg_hex.lstrip("#"); bg = bg_hex.lstrip("#")
        fr, fgn, fb = int(fg[0:2], 16), int(fg[2:4], 16), int(fg[4:6], 16)
        br, bgn, bb = int(bg[0:2], 16), int(bg[2:4], 16), int(bg[4:6], 16)
        opacity = max(0.0, min(1.0, opacity))
        r = round(fr * opacity + br * (1 - opacity))
        g = round(fgn * opacity + bgn * (1 - opacity))
        b = round(fb * opacity + bb * (1 - opacity))
        return f"#{r:02x}{g:02x}{b:02x}"
    except Exception:
        return fg_hex if fg_hex.startswith("#") else f"#{fg_hex}"

def _slider_card(parent, label, from_, to, initial, number_of_steps=None,
                  fmt="{:.0f}", value_scale=1.0, color=None, on_change=None, **kw):
    
    color = color or C["green"]
    card = ctk.CTkFrame(parent, fg_color=C["card2"], corner_radius=12,
                         border_width=1, border_color=C["border"])
    card.pack(fill="x", pady=(0, 8), padx=2)
    top = ctk.CTkFrame(card, fg_color="transparent")
    top.pack(fill="x", padx=14, pady=(10, 2))
    ctk.CTkLabel(top, text=label, font=("Arial", 11), text_color=C["muted"]).pack(side="left")
    val_lbl = ctk.CTkLabel(
        top, text=fmt.format(initial * value_scale), font=("Consolas", 11, "bold"),
        text_color=C["text"], fg_color=C["bg"], corner_radius=8, padx=8, pady=2,
    )
    val_lbl.pack(side="right")

    def _on_move(v):
        val_lbl.configure(text=fmt.format(v * value_scale))
        if on_change:
            on_change(v)

    sl = ctk.CTkSlider(
        card, from_=from_, to=to, number_of_steps=number_of_steps,
        button_color=color, progress_color=color, fg_color=C["bg"],
        button_hover_color=color, height=16, command=_on_move, **kw,
    )
    sl.set(initial)
    sl.pack(fill="x", padx=14, pady=(2, 12))
    return card, sl, val_lbl

def _pill(parent, text, color, fg_color=None, font_size=10):
    """Badge bo tròn nhỏ kiểu pill (vd: trạng thái, số đếm)."""
    return ctk.CTkLabel(
        parent, text=text, font=("Consolas", font_size, "bold"),
        text_color=color, fg_color=fg_color or C["card2"],
        corner_radius=10, padx=8, pady=1,
    )

def _lbl(p, t):
    ctk.CTkLabel(p, text=t, font=("Arial",11),
                 text_color=C["muted"]).pack(anchor="w", padx=12)

def _get_real_python_exe() -> str:
    
    if not getattr(sys, "frozen", False):
        return sys.executable  # chạy từ source -> sys.executable là python thật

    candidates = []
    found = shutil.which("python") or shutil.which("python3")
    if found:
        candidates.append(found)
    # kuden_env có thể vẫn còn cạnh file .exe nếu người dùng từng chạy bản source
    exe_dir = os.path.dirname(sys.executable)
    candidates.append(os.path.join(exe_dir, "kuden_env", "Scripts", "python.exe"))
    candidates.append(os.path.join(exe_dir, "..", "kuden_env", "Scripts", "python.exe"))

    for c in candidates:
        if c and os.path.exists(c):
            return c
    return ""

def _focus_after(widget):
    
    try:
        root = widget.winfo_toplevel()
        root.focus_force()
        root.lift()
    except Exception:
        pass


def _file_row(parent, label, var, exts, log_fn=None, btn_text="📂 Chọn"):
    f = ctk.CTkFrame(parent, fg_color=C["card2"], corner_radius=12,
                      border_width=1, border_color=C["border"])
    f.pack(fill="x", padx=8, pady=3)
    ctk.CTkLabel(f, text=label, font=("Courier New",10,"bold"),
                 text_color=C["accent"], width=105).pack(side="left", padx=8, pady=7)
    ent = ctk.CTkEntry(f, textvariable=var,
                        fg_color=C["bg"], border_color=C["border"], corner_radius=8,
                        font=("Consolas",11))
    ent.pack(side="left", fill="x", expand=True, padx=4)
    def _pick():
        root = f.winfo_toplevel()
        path = filedialog.askopenfilename(filetypes=exts, parent=root)
        try: root.focus_force(); root.lift()
        except Exception: pass
        if path:
            var.set(path)
            if log_fn: log_fn(f"✔ {label}: {os.path.basename(path)}")
    ctk.CTkButton(f, text=btn_text, width=85, corner_radius=9,
                  fg_color=C["pick"], hover_color=C["pick_h"],
                  command=_pick).pack(side="right", padx=6)
    return ent

def _out_row(parent, label, var):
    f = ctk.CTkFrame(parent, fg_color=C["card2"], corner_radius=12,
                      border_width=1, border_color=C["border"])
    f.pack(fill="x", padx=8, pady=3)
    ctk.CTkLabel(f, text=label, font=("Courier New",10,"bold"),
                 text_color=C["dim"], width=105).pack(side="left", padx=8, pady=7)
    ent = ctk.CTkEntry(f, textvariable=var,
                        placeholder_text="(tự động nếu để trống)",
                        fg_color=C["bg"], border_color=C["border"], corner_radius=8,
                        font=("Consolas",11))
    ent.pack(side="left", fill="x", expand=True, padx=4)
    def _pick():
        root = f.winfo_toplevel()
        path = filedialog.asksaveasfilename(defaultextension=".srt", parent=root)
        try: root.focus_force(); root.lift()
        except Exception: pass
        if path: var.set(path)
    ctk.CTkButton(f, text="💾", width=36, corner_radius=9,
                  fg_color=C["border"], hover_color=C["card"],
                  command=_pick).pack(side="right", padx=6)
    return ent

def _mini_file_row(parent, icon, var, exts, row, col, log_fn=None, on_pick=None,
                    btn_text="📂", save_mode=False, placeholder=""):
    """Ô nhập file compact dùng grid — dùng cho khung Render & Timeline gộp."""
    f = ctk.CTkFrame(parent, fg_color=C["card2"], corner_radius=10,
                      border_width=1, border_color=C["border"])
    f.grid(row=row, column=col, sticky="ew", padx=3, pady=2)
    ctk.CTkLabel(f, text=icon, font=("Arial", 13), width=22).pack(side="left", padx=(6, 0), pady=5)
    ent = ctk.CTkEntry(f, textvariable=var, placeholder_text=placeholder,
                        fg_color=C["bg"], border_color=C["border"], corner_radius=7,
                        font=("Consolas", 10), height=26)
    ent.pack(side="left", fill="x", expand=True, padx=4)

    def _pick():
        # Lấy root window để trả focus về sau khi dialog đóng
        root = f.winfo_toplevel()
        if save_mode:
            path = filedialog.asksaveasfilename(defaultextension=".mp4", filetypes=exts,
                                                 parent=root)
        else:
            path = filedialog.askopenfilename(filetypes=exts, parent=root)
        
        try:
            root.focus_force()
            root.lift()
        except Exception:
            pass
        if path:
            var.set(path)
            if log_fn:
                log_fn(f"✔ {os.path.basename(path)}")
            if on_pick:
                on_pick(path)

    ctk.CTkButton(f, text=btn_text, width=30, height=26, corner_radius=8,
                  fg_color=C["pick"], hover_color=C["pick_h"],
                  command=_pick).pack(side="right", padx=5, pady=4)
    return ent


def _run_btn(parent, text, command):
    return ctk.CTkButton(parent, text=text, height=44, corner_radius=12,
                          font=("Arial",13,"bold"),
                          fg_color=C["run"], hover_color=C["run_h"],
                          text_color="#ffffff",
                          command=command)

def _log_widget(parent, side="top"):
    f = ctk.CTkFrame(parent, fg_color="transparent")
    f.pack(fill="both", expand=True, padx=8, pady=(2,8), side=side)
    hdr = ctk.CTkFrame(f, fg_color="transparent")
    hdr.pack(fill="x")
    ctk.CTkLabel(hdr, text="LOG", font=("Courier New",10,"bold"),
                 text_color=C["dim"]).pack(side="left")
    box = ctk.CTkTextbox(f, font=("Consolas",11), fg_color=C["bg"],
                          text_color=C["text2"], corner_radius=10,
                          border_color=C["border"], border_width=1)
    box.pack(fill="both", expand=True, pady=(2,0))
    ctk.CTkButton(hdr, text="xoá", width=38, height=20, corner_radius=10,
                  fg_color=C["border"], hover_color=C["card"],
                  font=("Arial",10),
                  command=lambda: box.delete("1.0","end")).pack(side="right")
    return box

def _progress_row(parent, side="top"):
    f = ctk.CTkFrame(parent, fg_color="transparent")
    f.pack(fill="x", padx=8, pady=2, side=side)
    bar = ctk.CTkProgressBar(f, height=8, progress_color=C["blue"], corner_radius=6)
    bar.pack(side="left", fill="x", expand=True)
    bar.set(0)
    pct = ctk.CTkLabel(f, text="0%", font=("Consolas",11),
                        text_color=C["muted"], width=38)
    pct.pack(side="right", padx=4)
    return bar, pct


# ══════════════════════════════════════════════════════════════════════════════
class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("KUDENKUDO VIDEO MASTER PRO  v6.2.1.7")
        self.geometry("1300x960")
        self.minsize(1100,800)
        
        self.after(50, self._maximize_window)
        self.configure(fg_color=C["bg"])
        
        icon_path = os.path.join(os.path.dirname(__file__), "app_icon.ico")
        if os.path.exists(icon_path):
            try:
                self.iconbitmap(icon_path)
            except Exception:
                pass

        self.cfg      = load_config()
        self._pipeline: Pipeline | None = None
        self._batch_queue: list[str] = []
        self._log_buffers: dict = {"pl": [], "s1": [], "s2": [], "s3": [], "s4": [], "tl": [], "story": [], "img": [], "sv": [], "batch": []}

        def _buf_log(key: str):
            def _log(msg: str):
                ts = time.strftime("%H:%M:%S")
                line = f"[{ts}]  {msg}\n"
                box_attr = f"_{key}_log_box"
                box = self.__dict__.get(box_attr)
                if box is not None:
                    self.after(0, lambda l=line: (box.insert("end", l), box.see("end")))
                else:
                    self._log_buffers[key].append(line)
                try:
                    self.after(0, lambda m=msg: self.sb_lbl.configure(text=f"● {m[:80]}"))
                except Exception:
                    pass
            return _log

        self._pl_log = _buf_log("pl")
        self._s1_log = _buf_log("s1")
        self._s2_log = _buf_log("s2")
        self._s3_log = _buf_log("s3")
        self._s4_log = _buf_log("s4")
        self._story_log = _buf_log("story")
        self._img_log = _buf_log("img")
        self._sv_log = _buf_log("sv")
        self._batch_log = _buf_log("batch")

        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    
    _PAGE_ORDER = [
        "⬇️ Download", "🚀 Pipeline", "🎤 Bước 1 · STT", "✨ Bước 2 · Dịch",
        "🎙 Bước 3 · Voice", "📖 Đọc Story", "🎬 Bước 4 · Render & Timeline",
        "🖼️ Ảnh → Video", "📽️ Story → Video", "📋 Batch", "⚙️ Config", "🗂️ Models", "ℹ️ Về Tool",
    ]
    _PAGE_ICONS = {
        "⬇️ Download": "⬇",
        "🚀 Pipeline": "🚀",
        "🎤 Bước 1 · STT": "🎤",
        "✨ Bước 2 · Dịch": "🌐",
        "🎙 Bước 3 · Voice": "🎙",
        "📖 Đọc Story": "📖",
        "🎬 Bước 4 · Render & Timeline": "🎬",
        "🖼️ Ảnh → Video": "🖼",
        "📽️ Story → Video": "📽",
        "📋 Batch": "📋",
        "⚙️ Config": "⚙",
        "🗂️ Models": "🗂",
        "ℹ️ Về Tool": "ℹ",
    }
    _PAGE_TOOLTIPS = {
        "⬇️ Download": "Download video",
        "🚀 Pipeline": "Pipeline tự động",
        "🎤 Bước 1 · STT": "Bước 1 · STT",
        "✨ Bước 2 · Dịch": "Bước 2 · Dịch",
        "🎙 Bước 3 · Voice": "Bước 3 · Voice",
        "📖 Đọc Story": "Đọc Story — TTS văn bản dài thành audio",
        "🎬 Bước 4 · Render & Timeline": "Dựng: STT · Dịch · Giọng · Render & Timeline · Ảnh → Video · Story · Đọc truyện",
        "🖼️ Ảnh → Video": "Dựng video từ 1 hoặc nhiều ảnh + audio/phụ đề",
        "📽️ Story → Video": "Story → Video: Nhập text → Giọng TTS → Xuất video ảnh + voice + phụ đề",
        "📋 Batch": "Batch",
        "⚙️ Config": "Config",
        "🗂️ Models": "Models",
        "ℹ️ Về Tool": "Về Tool & Tác giả",
    }

    # ── GỘP TAB: "Ảnh → Video" nằm chung trang "Dựng"; "Đọc Story" nằm chung trang
    
    _SUBPAGE_HOST = {
        "🎤 Bước 1 · STT": "🎬 Bước 4 · Render & Timeline",
        "✨ Bước 2 · Dịch": "🎬 Bước 4 · Render & Timeline",
        "🎙 Bước 3 · Voice": "🎬 Bước 4 · Render & Timeline",
        "🖼️ Ảnh → Video": "🎬 Bước 4 · Render & Timeline",
        "📽️ Story → Video": "🎬 Bước 4 · Render & Timeline",
        "📖 Đọc Story": "🎬 Bước 4 · Render & Timeline",
    }
    _HOST_MODES = {
        "🎬 Bước 4 · Render & Timeline": [
            ("🎤  STT", "🎤 Bước 1 · STT"),
            ("🌐  Dịch", "✨ Bước 2 · Dịch"),
            ("🎙  Giọng", "🎙 Bước 3 · Voice"),
            ("🎬  Dựng video", None),
            ("🖼️  Ảnh → Video", "🖼️ Ảnh → Video"),
            ("📽️  Story → Video", "📽️ Story → Video"),
            ("📖  Đọc truyện", "📖 Đọc Story"),
        ],
    }
    _HOST_DEFAULT = {"🎬 Bước 4 · Render & Timeline": None}   # chế độ mở sẵn (None = trang chủ)
    # Nút ⬆ Xuất trên top bar chạy hàm "chạy chính" của chế độ đang mở
    _MODE_RUN = {
        "🎤 Bước 1 · STT": "_s1_run", "✨ Bước 2 · Dịch": "_s2_run",
        "🎙 Bước 3 · Voice": "_s3_run", "🖼️ Ảnh → Video": "_img_run",
        "📽️ Story → Video": "_sv_run", "📖 Đọc Story": "_story_run",
        "🎬 Bước 4 · Render & Timeline": "_s4_run",
    }

    def _page(self, name):
        """Trả về frame của 1 trang (hoặc khung con nếu trang đó đã gộp vào trang khác)."""
        sub = getattr(self, "_subframes", {}).get(name)
        return sub if sub is not None else self._pages[name]

    def _maximize_window(self):
        try:
            self.state("zoomed")  # Windows
        except Exception:
            try:
                self.attributes("-zoomed", True)  # Linux (một số WM)
            except Exception:
                try:
                    w = self.winfo_screenwidth(); h = self.winfo_screenheight()
                    self.geometry(f"{w}x{h}+0+0")
                except Exception:
                    pass

    def _build_ui(self):
        # ── Top bar đen tuyệt đối ────────────────────────────────────────────
        bar = ctk.CTkFrame(self, height=44, fg_color=C["panel"], corner_radius=0)
        bar.pack(fill="x")
        bar.pack_propagate(False)

        left_bar = ctk.CTkFrame(bar, fg_color="transparent")
        left_bar.pack(side="left", fill="y", padx=(16, 0))
        ctk.CTkLabel(left_bar, text="●", font=("Consolas", 13), text_color=C["amber"]
                     ).pack(side="left", padx=(0, 6))
        ctk.CTkLabel(left_bar, text="KUDENKUDO", font=("Courier New", 13, "bold"),
                     text_color=C["text"]).pack(side="left")

        center_bar = ctk.CTkFrame(bar, fg_color="transparent")
        center_bar.place(relx=0.5, rely=0.5, anchor="center")
        ctk.CTkLabel(center_bar, text="◉", font=("Consolas", 14), text_color=C["purple"]
                     ).pack(side="left", padx=(0, 6))
        ctk.CTkLabel(center_bar, text="VIDEO MASTER PRO", font=("Courier New", 13, "bold"),
                     text_color=C["text"]).pack(side="left")
        ctk.CTkLabel(center_bar, text="  v6.2.1.7", font=("Courier New", 9),
                     text_color=C["dim"]).pack(side="left")

        right_bar = ctk.CTkFrame(bar, fg_color="transparent")
        right_bar.pack(side="right", fill="y", padx=(0, 14))

        self._tv = ctk.StringVar(value="Dark")
        ctk.CTkSwitch(right_bar, text="Light", variable=self._tv,
                      onvalue="Light", offvalue="Dark",
                      command=lambda: ctk.set_appearance_mode(self._tv.get()),
                      width=44, font=("Arial", 10)).pack(side="right", padx=(10, 0))

        self.sb_lbl = _pill(right_bar, "● Sẵn sàng", C["green"])
        self.sb_lbl.pack(side="right", padx=(0, 10))

        # Nút "Xuất video" nổi bật góc phải trên cùng — chuẩn phong cách CapCut Pro.
        self._export_btn = ctk.CTkButton(
            right_bar, text="⬆  Xuất video", width=108, height=30, corner_radius=8,
            font=("Arial", 12, "bold"), fg_color=C["accent"], hover_color=C["blue_h"],
            text_color="#06232A", text_color_disabled=C["accent"],
            command=self._topbar_export,
        )
        self._export_btn.pack(side="right", padx=(0, 12))
        # Nút Dừng chỉ hiện trong lúc đang xuất (nằm ngay bên trái nút Xuất)
        self._export_stop = ctk.CTkButton(
            right_bar, text="■", width=28, height=28, corner_radius=8,
            font=("Arial", 12, "bold"), fg_color=C["red"], hover_color=C["red_h"],
            command=lambda: setattr(self, "_s4_cancel", True),
        )

        self._build_sponsor_banner(right_bar)

        # ── Dải gradient phát sáng dưới top bar ──────────────────────────────
        self._gradient_cv = tk.Canvas(self, height=3, bg=C["bg"], highlightthickness=0)
        self._gradient_cv.pack(fill="x")
        self._gradient_cv.bind("<Configure>", lambda e: self._render_gradient_line())
        self.after(80, self._render_gradient_line)

        # ── Body: icon sidebar (trái) + content area (phải) ──────────────────
        body = ctk.CTkFrame(self, fg_color=C["bg"], corner_radius=0)
        body.pack(fill="both", expand=True)

        self._build_icon_sidebar(body)

        self._content = ctk.CTkFrame(body, fg_color=C["panel"], corner_radius=0)
        self._content.pack(side="left", fill="both", expand=True)

        self._pages = {}
        self._scrollable_canvases = []  # canvas của _make_scrollable_frame -> refresh khi hiện trang
        self._subframes = {}     # tên trang cũ (đã gộp) -> khung con nằm trong trang chủ
        self._host_mode = {}     # trang chủ -> tên trang con đang hiện (hoặc chính nó)
        self._host_seg = {}
        for name in self._PAGE_ORDER:
            if name in self._SUBPAGE_HOST:
                continue          # trang con: không có khung cấp cao nhất, xem bên dưới
            self._pages[name] = ctk.CTkFrame(self._content, fg_color="transparent")
        for host, modes in self._HOST_MODES.items():
            hf = self._pages[host]
            seg = ctk.CTkSegmentedButton(
                hf, values=[m[0] for m in modes], height=26, font=("Arial", 11, "bold"),
                selected_color="#134e4a", selected_hover_color="#115e59",
                unselected_color=C["card2"], unselected_hover_color=C["border"],
                text_color=C["text"],
                command=lambda v, h=host: self._switch_mode(h, v),
            )
            seg.set(modes[0][0])
            seg.pack(anchor="w", padx=4, pady=(0, 3))
            self._host_seg[host] = seg
            body_f = ctk.CTkFrame(hf, fg_color="transparent")
            body_f.pack(fill="both", expand=True)
            for lab, sub in modes:
                self._subframes[sub or host] = ctk.CTkFrame(body_f, fg_color="transparent")
            first = self._HOST_DEFAULT.get(host) or host
            self._subframes[first].pack(fill="both", expand=True)
            self._host_mode[host] = first
            seg.set(next((lab for lab, sub in modes if (sub or host) == first), modes[0][0]))

        self._build_download_tab()
        self._build_pipeline_tab()
        self._build_step1_tab()
        self._build_step2_tab()
        self._build_step3_tab()
        self._build_story_tab()
        self._build_render_timeline_tab()
        self._build_image_render_tab()
        self._build_story_video_tab()
        self._build_batch_tab()
        self._build_config_tab()
        self._build_models_tab()
        self._build_about_tab()

        self.update_idletasks()
        self._show_page("🚀 Pipeline")

        # ── Status bar dưới cùng ──────────────────────────────────────────────
        sb = ctk.CTkFrame(self, height=24, fg_color=C["panel"], corner_radius=0)
        sb.pack(fill="x", side="bottom")
        self.sb_file = ctk.CTkLabel(sb, text="", font=("Consolas", 10),
                                     text_color=C["dim"])
        self.sb_file.pack(side="right", padx=10)

    # Nhãn ngắn dưới icon (rail kiểu CapCut: icon trên, chữ nhỏ dưới) và các
    # điểm ngắt nhóm — thêm 1 vạch mảnh TRƯỚC trang có tên trong _RAIL_GROUP_BREAK.
    _PAGE_SHORT = {
        "⬇️ Download": "Tải về", "🚀 Pipeline": "Tự động", "🎤 Bước 1 · STT": "STT",
        "✨ Bước 2 · Dịch": "Dịch", "🎙 Bước 3 · Voice": "Giọng", "📖 Đọc Story": "Đọc truyện",
        "🎬 Bước 4 · Render & Timeline": "Dựng", "🖼️ Ảnh → Video": "Ảnh",
        "📽️ Story → Video": "Story", "✂️ Chia/Gộp SRT": "SRT",
        "📋 Batch": "Batch", "⚙️ Config": "Cài đặt", "🗂️ Models": "Models", "ℹ️ Về Tool": "Về tool",
    }
    _RAIL_GROUP_BREAK = {"🎤 Bước 1 · STT", "🎬 Bước 4 · Render & Timeline", "📋 Batch"}
    _EDITOR_PAGE = "🎬 Bước 4 · Render & Timeline"

    def _topbar_export(self):
        cur = getattr(self, "_current_page", "")
        if cur == self._EDITOR_PAGE:
            mode = self._host_mode.get(cur, cur)
            fn = getattr(self, self._MODE_RUN.get(mode, "_s4_run"), None)
            if fn is not None:
                fn()
        else:
            self._show_page(self._EDITOR_PAGE)

    def _s4_export_state(self, running: bool, pct: float | None = None):
        """Nút "Xuất video" trên top bar thay cho cả nút Render + thanh tiến độ cũ:
        đang xuất -> hiện % ngay trên nút (khoá lại) + hiện nút ■ Dừng."""
        b = self._export_btn
        if running:
            b.configure(text="⏳  Đang xuất…" if pct is None else f"⏳  {pct:.0%}",
                        state="disabled", width=128, fg_color="#0e3f3a")
            if not self._export_stop.winfo_ismapped():
                self._export_stop.pack(side="right", padx=(0, 6), after=b)
        else:
            b.configure(text="⬆  Xuất video", state="normal", width=108, fg_color=C["accent"])
            self._export_stop.pack_forget()

    def _build_icon_sidebar(self, parent):
        # Thanh tab NGANG ở trên cùng khu nội dung (kiểu CapCut: Media / Âm thanh /
        # Văn bản...). Phải pack TRƯỚC self._content (side="left") để chiếm dải trên.
        rail = ctk.CTkFrame(parent, height=58, fg_color=C["bg"], corner_radius=0)
        rail.pack(side="top", fill="x")
        rail.pack_propagate(False)
        ctk.CTkFrame(parent, height=1, fg_color=C["border"], corner_radius=0).pack(side="top", fill="x")

        self._sidebar_buttons = {}
        for name in self._PAGE_ORDER:
            if name in self._SUBPAGE_HOST:
                continue          # đã gộp vào trang chủ
            if name in self._RAIL_GROUP_BREAK:
                ctk.CTkFrame(rail, width=1, fg_color=C["border"]).pack(side="left", fill="y", padx=6, pady=10)
            icon = self._PAGE_ICONS.get(name, "•")
            short = self._PAGE_SHORT.get(name, "")
            btn = ctk.CTkButton(
                rail, text=f"{icon}\n{short}", width=72, height=50, corner_radius=8,
                font=("Segoe UI Emoji", 11), fg_color="transparent",
                hover_color=C["card"], text_color=C["dim"], anchor="center",
                command=lambda n=name: self._show_page(n),
            )
            btn.pack(side="left", padx=2, pady=4)
            self._attach_tooltip(btn, self._PAGE_TOOLTIPS.get(name, name))
            self._sidebar_buttons[name] = btn

    def _attach_tooltip(self, widget, text):
        state = {"win": None}
        def show(_e):
            if state["win"] is not None:
                return
            x = widget.winfo_rootx()
            y = widget.winfo_rooty() + widget.winfo_height() + 4
            win = tk.Toplevel(widget)
            win.wm_overrideredirect(True)
            win.wm_geometry(f"+{x}+{y}")
            try:
                win.attributes("-topmost", True)
            except Exception:
                pass
            tk.Label(win, text=text, bg=C["card2"], fg=C["text2"],
                     font=("Arial", 9), padx=8, pady=4, bd=0).pack()
            state["win"] = win
        def hide(_e):
            if state["win"] is not None:
                state["win"].destroy()
                state["win"] = None
        widget.bind("<Enter>", show)
        widget.bind("<Leave>", hide)

    def _refresh_scrollables(self):
        # Refresh scrollregion của mọi khung cuộn thủ công (_make_scrollable_frame) —
        # bbox("all") tính đúng chỉ khi widget đã thực sự được map/hiện ra trên
        # màn hình, nên phải làm lại mỗi lần chuyển trang/chế độ, không chỉ lúc build.
        for cv in list(self._scrollable_canvases):
            try:
                cv.configure(scrollregion=cv.bbox("all"))
            except Exception:
                pass

    def _pause_editor_preview(self):
        p = getattr(self, "_tl_panel", None)
        if p is not None:
            try:
                p.pause()
            except Exception:
                pass

    def _switch_mode(self, host: str, label: str):
        """Chuyển chế độ trong trang gộp (vd Dựng video <-> Ảnh → Video)."""
        modes = self._HOST_MODES.get(host)
        if not modes:
            return
        cur = None
        for lab, sub in modes:
            f = self._subframes[sub or host]
            if lab == label:
                cur = sub or host
                f.pack(fill="both", expand=True)
            else:
                f.pack_forget()
        if cur is None:
            return
        self._host_mode[host] = cur
        if host == self._EDITOR_PAGE and cur != host:
            self._pause_editor_preview()     # rời chế độ Dựng video -> dừng video đang phát
        try:
            self._host_seg[host].set(label)
        except Exception:
            pass
        self.update_idletasks()
        self._refresh_scrollables()

    def _show_page(self, name):
        host = self._SUBPAGE_HOST.get(name)
        if host is not None:      # gọi bằng tên trang con -> mở trang chủ + chọn đúng chế độ
            self._show_page(host)
            for lab, sub in self._HOST_MODES[host]:
                if sub == name:
                    self._switch_mode(host, lab)
            return
        if name not in self._pages:
            return
        if name != self._EDITOR_PAGE:
            self._pause_editor_preview()     # rời trang Dựng -> dừng video (khỏi chạy tiếng nền)
        for n, f in self._pages.items():
            f.pack_forget()
        self._pages[name].pack(fill="both", expand=True, padx=8, pady=6)
        self._current_page = name
        self.update_idletasks()
        self._refresh_scrollables()
        for n, btn in self._sidebar_buttons.items():
            if n == name:
                btn.configure(fg_color="#182c28", border_width=1, border_color=C["accent"], text_color=C["accent"])
            else:
                btn.configure(fg_color="transparent", border_width=0, text_color=C["dim"])

    def _render_gradient_line(self):
        cv = self._gradient_cv
        cv.delete("all")
        w = cv.winfo_width()
        if w < 10:
            return
        stops = GRADIENT_STOPS
        n = len(stops) - 1
        step = 2
        for x in range(0, w, step):
            t = x / w
            seg = min(int(t * n), n - 1)
            local_t = (t * n) - seg
            c0, c1 = stops[seg], stops[seg + 1]
            r = int(c0[0] + (c1[0] - c0[0]) * local_t)
            g = int(c0[1] + (c1[1] - c0[1]) * local_t)
            b = int(c0[2] + (c1[2] - c0[2]) * local_t)
            cv.create_line(x, 0, x, 3, fill=f"#{r:02x}{g:02x}{b:02x}")

    def _build_sponsor_banner(self, parent):
        
        ads_cfg = load_ads_config()
        self._ads_cfg = ads_cfg
        if not ads_cfg.get("enabled", True):
            return
        if ads_cfg.get("position", "topbar") != "topbar":
            return

        banner_path = ads_cfg.get("banner_image", "")
        frame = ctk.CTkFrame(parent, fg_color="transparent", cursor="hand2")

        if banner_path and os.path.exists(banner_path):
            try:
                from PIL import Image
                img = Image.open(banner_path)
                ctk_img = ctk.CTkImage(light_image=img, dark_image=img,
                                        size=(img.width, img.height))
                lbl = ctk.CTkLabel(frame, image=ctk_img, text="", cursor="hand2")
                lbl.pack()
                lbl.bind("<Button-1>", lambda e: self._on_banner_click())
            except Exception:
                self._build_banner_fallback(frame)
        else:
            self._build_banner_fallback(frame)

        frame.bind("<Button-1>", lambda e: self._on_banner_click())
        frame.pack(side="right", padx=(0, 14))
        self._sponsor_banner_frame = frame

    def _build_banner_fallback(self, frame):
        """Banner chữ đơn giản nếu không tìm thấy ảnh."""
        lbl = ctk.CTkLabel(frame, text=r"🔗 tiktok.com\kudenkudo",
                            font=("Consolas", 11), text_color=C["accent"],
                            cursor="hand2")
        lbl.pack()
        lbl.bind("<Button-1>", lambda e: self._on_banner_click())

    def _on_banner_click(self):
        cfg = getattr(self, "_ads_cfg", None) or load_ads_config()
        open_landing_page(cfg.get("banner_url", ""), log_fn=lambda m: None)

    def _build_download_tab(self):
        tab = self._page("⬇️ Download")
        self._dl_mode = ctk.StringVar(value="single")
        self._dl_url = ctk.StringVar()
        self._dl_output = ctk.StringVar(value=os.path.join(os.getcwd(), "downloads"))
        self._dl_no_wm = ctk.BooleanVar(value=True)
        self._dl_audio_only = ctk.BooleanVar(value=False)
        self._dl_quality = ctk.StringVar(value="Tốt nhất (Best)")
        self._dl_cancel = False
        self._dl_last_downloaded_video = ""

        ctk.CTkLabel(
            tab,
            text="Tự động tải video sạch không dính logo từ TikTok / Douyin / YouTube Shorts / Facebook Reels / Kuaishou.",
            font=("Arial", 12), text_color=C["muted"]
        ).pack(anchor="w", padx=10, pady=(8, 4))

        # Mode Selector: 1 Link vs Nhiều Link
        top_sw = ctk.CTkFrame(tab, fg_color="transparent")
        top_sw.pack(fill="x", padx=8, pady=(0, 4))
        self._dl_mode_seg = ctk.CTkSegmentedButton(
            top_sw, values=["🔗 Tải 1 Link URL", "📋 Tải hàng loạt (Nhiều Link)"],
            selected_color=C["accent"], height=28, font=("Arial", 10, "bold"),
            command=self._dl_toggle_mode
        )
        self._dl_mode_seg.set("🔗 Tải 1 Link URL")
        self._dl_mode_seg.pack(side="left")

        # 1. Khung nhập 1 Link
        self._dl_single_frame = ctk.CTkFrame(tab, fg_color=C["border"], corner_radius=6)
        self._dl_single_frame.pack(fill="x", padx=8, pady=4)
        ctk.CTkLabel(self._dl_single_frame, text="🔗 URL", width=80, font=("Courier New", 10, "bold"), text_color=C["accent"]).pack(side="left", padx=8)
        self._dl_url_entry = ctk.CTkEntry(
            self._dl_single_frame, textvariable=self._dl_url,
            placeholder_text="Dán link Douyin, TikTok, YouTube Shorts, Facebook Reels...",
            fg_color=C["bg"], border_color=C["border"], font=("Consolas", 11)
        )
        self._dl_url_entry.pack(side="left", fill="x", expand=True, padx=4, pady=6)
        def _paste_url():
            try:
                clip = self.clipboard_get().strip()
                if clip: self._dl_url.set(clip)
            except Exception: pass
        ctk.CTkButton(self._dl_single_frame, text="📋 Dán", width=48, fg_color=C["blue"], hover_color=C["blue_h"], command=_paste_url).pack(side="right", padx=(2, 6))
        ctk.CTkButton(self._dl_single_frame, text="✕", width=28, fg_color=C["border"], hover_color=C["card"], command=lambda: self._dl_url.set("")).pack(side="right", padx=(0, 2))

        # 2. Khung nhập Nhiều Link
        self._dl_batch_frame = ctk.CTkFrame(tab, fg_color=C["border"], corner_radius=6)
        ctk.CTkLabel(self._dl_batch_frame, text="📋 Danh sách URL (mỗi dòng 1 link):", font=("Courier New", 10, "bold"), text_color=C["accent"]).pack(anchor="w", padx=10, pady=(6, 2))
        self._dl_batch_box = ctk.CTkTextbox(
            self._dl_batch_frame, height=90, fg_color=C["bg"], border_color=C["border"],
            border_width=1, font=("Consolas", 10)
        )
        self._dl_batch_box.pack(fill="x", padx=8, pady=(0, 4))
        b_btn_row = ctk.CTkFrame(self._dl_batch_frame, fg_color="transparent")
        b_btn_row.pack(fill="x", padx=8, pady=(0, 6))
        def _paste_batch():
            try:
                clip = self.clipboard_get().strip()
                if clip:
                    cur = self._dl_batch_box.get("1.0", "end").strip()
                    new_val = (cur + "\n" + clip) if cur else clip
                    self._dl_batch_box.delete("1.0", "end")
                    self._dl_batch_box.insert("1.0", new_val)
            except Exception: pass
        ctk.CTkButton(b_btn_row, text="📋 Dán thêm link", width=110, height=24, fg_color=C["blue"], hover_color=C["blue_h"], font=("Arial", 9), command=_paste_batch).pack(side="left", padx=(0, 6))
        ctk.CTkButton(b_btn_row, text="🗑 Xoá trắng danh sách", width=130, height=24, fg_color=C["border"], hover_color=C["card"], font=("Arial", 9), command=lambda: self._dl_batch_box.delete("1.0", "end")).pack(side="left")

        # Cài đặt tải
        opt_f = ctk.CTkFrame(tab, fg_color="transparent")
        opt_f.pack(fill="x", padx=8, pady=2)
        ctk.CTkCheckBox(opt_f, text="Bỏ Watermark logo gốc (Tự động)", variable=self._dl_no_wm, fg_color=C["accent"], font=("Arial", 10, "bold")).pack(side="left", padx=(4, 14))
        ctk.CTkCheckBox(opt_f, text="Chỉ tải Audio (.mp3)", variable=self._dl_audio_only, fg_color=C["purple"], font=("Arial", 10)).pack(side="left", padx=(0, 14))
        ctk.CTkLabel(opt_f, text="Chất lượng:", font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(0, 4))
        self._dl_quality_cb = ctk.CTkComboBox(opt_f, values=["Tốt nhất (Best)", "1080p", "720p", "480p"], variable=self._dl_quality, width=120, height=24, fg_color=C["bg"], border_color=C["border"])
        self._dl_quality_cb.pack(side="left")

        # Thư mục lưu
        f2 = ctk.CTkFrame(tab, fg_color=C["border"], corner_radius=6)
        f2.pack(fill="x", padx=8, pady=4)
        ctk.CTkLabel(f2, text="📁 OUTPUT", width=80, font=("Courier New", 10, "bold"), text_color=C["dim"]).pack(side="left", padx=8)
        ctk.CTkEntry(f2, textvariable=self._dl_output, fg_color=C["bg"], border_color=C["border"], font=("Consolas", 10)).pack(side="left", fill="x", expand=True, padx=4, pady=6)
        def _pick_dl_out():
            d = filedialog.askdirectory(parent=self)
            _focus_after(self)
            if d: self._dl_output.set(d)
        ctk.CTkButton(f2, text="📂", width=36, fg_color=C["border"], hover_color=C["card"], command=_pick_dl_out).pack(side="right", padx=6)

        # Progress bar
        self._dl_bar, self._dl_pct = _progress_row(tab)
        self._dl_status_lbl = ctk.CTkLabel(tab, text="Sẵn sàng tải video...", font=("Arial", 9), text_color=C["dim"])
        self._dl_status_lbl.pack(anchor="w", padx=10, pady=(0, 2))

        # Nút Bắt đầu tải / Dừng
        br = ctk.CTkFrame(tab, fg_color="transparent")
        br.pack(fill="x", padx=8, pady=4)
        self._dl_btn = ctk.CTkButton(br, text="⬇️ BẮT ĐẦU TẢI VIDEO", height=38, fg_color=C["run"], hover_color=C["run_h"], text_color="#ffffff", font=("Arial", 11, "bold"), command=self._download_video)
        self._dl_btn.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self._dl_stop_btn = ctk.CTkButton(br, text="⏹ DỪNG", width=70, height=38, fg_color=C["border"], hover_color=C["red_h"], state="disabled", command=self._dl_cancel_download)
        self._dl_stop_btn.pack(side="right")

        # Hàng nút tiện ích sau khi tải: Đẩy vào Pipeline / Bước 1 / Mở thư mục
        action_row = ctk.CTkFrame(tab, fg_color="transparent")
        action_row.pack(fill="x", padx=8, pady=(2, 4))
        ctk.CTkButton(
            action_row, text="🚀 Đẩy video vừa tải vào Pipeline", height=28,
            fg_color="#182c28", hover_color="#224843", text_color=C["accent"],
            font=("Arial", 10, "bold"), border_width=1, border_color="#1d5c54",
            command=self._dl_send_to_pipeline
        ).pack(side="left", fill="x", expand=True, padx=(0, 4))
        ctk.CTkButton(
            action_row, text="🎬 Đẩy vào Bước 1 · STT", height=28,
            fg_color="#1a2536", hover_color="#243850", text_color=C["blue"],
            font=("Arial", 10, "bold"), border_width=1, border_color="#1e3e60",
            command=self._dl_send_to_step1
        ).pack(side="left", fill="x", expand=True, padx=(0, 4))
        ctk.CTkButton(
            action_row, text="📂 Mở thư mục", width=95, height=28,
            fg_color=C["border"], hover_color=C["card"], font=("Arial", 10),
            command=self._dl_open_output_folder
        ).pack(side="right")

        self._dl_log_box = _log_widget(tab)
        def _log(msg):
            ts = time.strftime("%H:%M:%S")
            self.after(0, lambda: (self._dl_log_box.insert("end", f"[{ts}] {msg}\n"), self._dl_log_box.see("end")))
        self._dl_log = _log

    def _dl_toggle_mode(self, val=None):
        mode_str = self._dl_mode_seg.get()
        if "Nhiều Link" in mode_str:
            self._dl_single_frame.pack_forget()
            self._dl_batch_frame.pack(fill="x", padx=8, pady=4, after=self._dl_mode_seg.master)
            self._dl_mode.set("batch")
        else:
            self._dl_batch_frame.pack_forget()
            self._dl_single_frame.pack(fill="x", padx=8, pady=4, after=self._dl_mode_seg.master)
            self._dl_mode.set("single")

    def _dl_cancel_download(self):
        self._dl_cancel = True
        self._dl_log("⏹ Đang yêu cầu dừng tiến trình tải...")

    def _dl_send_to_pipeline(self):
        v = self._dl_last_downloaded_video
        if not v or not os.path.isfile(v):
            messagebox.showwarning("Chưa có video", "Hãy tải xong video trước khi đẩy vào Pipeline!")
            return
        self._pl_video.set(v)
        self._show_page("🚀 Pipeline")
        self._s4_log(f"🚀 Đã nhận video từ Downloader: {os.path.basename(v)}")

    def _dl_send_to_step1(self):
        v = self._dl_last_downloaded_video
        if not v or not os.path.isfile(v):
            messagebox.showwarning("Chưa có video", "Hãy tải xong video trước khi đẩy vào Bước 1!")
            return
        self._s1_video.set(v)
        self._show_page("🎤 Bước 1 · STT")
        self._s4_log(f"🎤 Đã nhận video từ Downloader: {os.path.basename(v)}")

    def _dl_open_output_folder(self):
        outdir = self._dl_output.get().strip() or os.path.join(os.getcwd(), "downloads")
        os.makedirs(outdir, exist_ok=True)
        try:
            if sys.platform == "win32": os.startfile(outdir)
            else: subprocess.Popen(["xdg-open", outdir])
        except Exception as e:
            messagebox.showerror("Lỗi", f"Không mở được thư mục: {e}")

    def _download_video(self):
        is_batch = (self._dl_mode.get() == "batch")
        if is_batch:
            raw_text = self._dl_batch_box.get("1.0", "end").strip()
            urls = [line.strip() for line in raw_text.splitlines() if line.strip() and line.strip().startswith("http")]
            if not urls:
                messagebox.showwarning("Thiếu link", "Hãy nhập ít nhất 1 link video hợp lệ (bắt đầu bằng http) vào danh sách!")
                return
        else:
            url = self._dl_url.get().strip()
            if not url or not url.startswith("http"):
                messagebox.showwarning("Thiếu link", "Nhập link video hợp lệ (bắt đầu bằng http)!")
                return
            urls = [url]

        outdir = self._dl_output.get().strip() or os.path.join(os.getcwd(), "downloads")
        os.makedirs(outdir, exist_ok=True)

        self._dl_cancel = False
        self._dl_btn.configure(state="disabled")
        self._dl_stop_btn.configure(state="normal")

        audio_only = bool(self._dl_audio_only.get())
        quality = self._dl_quality.get()

        def hook(d):
            if self._dl_cancel:
                raise RuntimeError("Hủy tải bởi người dùng.")
            if d["status"] == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate")
                if total:
                    downloaded = d.get("downloaded_bytes", 0)
                    p = downloaded / total
                    self.after(0, lambda: self._dl_bar.set(p))
                    self.after(0, lambda: self._dl_pct.configure(text=f"{int(p*100)}%"))
            elif d["status"] == "finished":
                fn = d.get("filename", "")
                if fn:
                    self._dl_last_downloaded_video = fn
                    self.after(0, lambda: self._pl_video.set(fn))
                    self.after(0, lambda: self._s1_video.set(fn))

        def run():
            total_urls = len(urls)
            success_count = 0
            self.after(0, lambda: self._dl_log(f"🚀 Bắt đầu tải {total_urls} video vào: {outdir}"))

            for idx, u in enumerate(urls, 1):
                if self._dl_cancel:
                    self.after(0, lambda: self._dl_log("⏹ Tiến trình tải đã được người dùng dừng lại."))
                    break

                self.after(0, lambda i=idx, tot=total_urls, cur_u=u: self._dl_status_lbl.configure(text=f"[{i}/{tot}] Đang tải: {cur_u[:60]}..."))
                self.after(0, lambda i=idx, tot=total_urls: self._dl_log(f"⬇️ [{i}/{tot}] Đang tải: {u}"))

                ydl_opts = {
                    "outtmpl": os.path.join(outdir, "%(title).80s_%(id)s.%(ext)s"),
                    "progress_hooks": [hook],
                    "quiet": True,
                    "merge_output_format": "mp4",
                    "nocheckcertificate": True,
                    "ignoreerrors": True,
                }

                if audio_only:
                    ydl_opts.update({
                        "format": "bestaudio/best",
                        "postprocessors": [{
                            "key": "FFmpegExtractAudio",
                            "preferredcodec": "mp3",
                            "preferredquality": "192",
                        }],
                    })
                else:
                    if "1080" in quality:
                        ydl_opts["format"] = "bestvideo[height<=1080]+bestaudio/best[height<=1080]/best"
                    elif "720" in quality:
                        ydl_opts["format"] = "bestvideo[height<=720]+bestaudio/best[height<=720]/best"
                    elif "480" in quality:
                        ydl_opts["format"] = "bestvideo[height<=480]+bestaudio/best[height<=480]/best"
                    else:
                        ydl_opts["format"] = "bestvideo+bestaudio/best"

                douyin_domains = ("douyin.com", "tiktok.com", "iesdouyin.com", "kuaishou.com")
                if any(d in u for d in douyin_domains):
                    for browser in ("chrome", "edge", "firefox"):
                        try:
                            ydl_opts["cookiesfrombrowser"] = (browser,)
                            break
                        except Exception:
                            continue

                try:
                    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                        ydl.download([u])
                    success_count += 1
                    self.after(0, lambda: self._dl_log(f"✅ Đã tải xong video [{idx}/{total_urls}]"))
                except Exception as e:
                    self.after(0, lambda err=e: self._dl_log(f"❌ Lỗi tải link {idx}: {err}"))

            self.after(0, lambda: self._dl_bar.set(1.0))
            self.after(0, lambda: self._dl_pct.configure(text="100%"))
            self.after(0, lambda sc=success_count, tot=total_urls: self._dl_status_lbl.configure(text=f"Hoàn thành {sc}/{tot} video!"))
            self.after(0, lambda sc=success_count, tot=total_urls: self._dl_log(f"🎉 HOÀN TẤT: Đã tải thành công {sc}/{tot} video sạch không logo!"))
            self.after(0, lambda: self._dl_btn.configure(state="normal"))
            self.after(0, lambda: self._dl_stop_btn.configure(state="disabled"))

        threading.Thread(target=run, daemon=True).start()

    def _build_pipeline_tab(self):
        tab = self._page("🚀 Pipeline")
        self._pl_video = ctk.StringVar()
        _file_row(tab, "VIDEO GỐC", self._pl_video, [("Video","*.mp4 *.mkv *.avi *.mov *.webm")], log_fn=self._pl_log)

        cols = ctk.CTkFrame(tab, fg_color="transparent")
        cols.pack(fill="x", padx=8, pady=4)
        cols.columnconfigure((0,1,2), weight=1, uniform="c")

        # col 1: STT settings
        c1 = _card(cols); c1.grid(row=0,column=0,sticky="nsew",padx=(0,4),pady=4)
        _sec(c1,"🤖  STT")
        _lbl(c1,"Ngôn ngữ gốc:")
        self._pl_lang = ctk.CTkComboBox(c1, values=LANG_LABELS, width=200, fg_color=C["bg"], border_color=C["border"])
        self._pl_lang.set(label_from_google_code(self.cfg.get("source_lang","zh-CN")))
        self._pl_lang.pack(pady=3,padx=12,fill="x")
        _lbl(c1,"Whisper model:")
        self._pl_model = ctk.CTkComboBox(c1,values=["tiny","base","small","medium","large"], width=120, fg_color=C["bg"], border_color=C["border"])
        self._pl_model.set(self.cfg.get("whisper_model","base"))
        self._pl_model.pack(pady=3,padx=12)
        _lbl(c1,"Gợi ý ngữ cảnh (tên riêng, thuật ngữ — tuỳ chọn):")
        self._pl_prompt = ctk.CTkTextbox(c1, height=48, fg_color=C["bg"], border_color=C["border"], border_width=1, font=("Consolas",11))
        self._pl_prompt.insert("1.0", self.cfg.get("whisper_prompt",""))
        self._pl_prompt.pack(pady=(0,6),padx=12,fill="x")
        self._pl_caps = ctk.CTkCheckBox(c1, text="Viết hoa đầu dòng", fg_color=C["blue"])
        if self.cfg.get("capitalize",True): self._pl_caps.select()
        self._pl_caps.pack(pady=6,padx=12,anchor="w")

        # col 2: Engine dịch
        c2 = _card(cols); c2.grid(row=0,column=1,sticky="nsew",padx=4,pady=4)
        _sec(c2,"✨  DỊCH THUẬT")
        _lbl(c2,"Engine:")
        eng_labels = [ENGINE_LABELS[e] for e in ENGINES]
        self._pl_engine_map = {ENGINE_LABELS[e]: e for e in ENGINES}
        saved_eng = self.cfg.get("translate_engine","gemini")
        self._pl_engine_var = ctk.StringVar(value=ENGINE_LABELS.get(saved_eng, ENGINE_LABELS["gemini"]))
        self._pl_engine_cb = ctk.CTkComboBox(c2, values=eng_labels, variable=self._pl_engine_var, fg_color=C["bg"], border_color=C["border"], command=self._pl_on_engine_change)
        self._pl_engine_cb.pack(pady=3,padx=12,fill="x")
        _lbl(c2,"API Key:")
        self._pl_gkey = ctk.CTkEntry(c2, show="*", placeholder_text="Key cho engine...", fg_color=C["bg"], border_color=C["border"])
        self._pl_gkey.insert(0, self.cfg.get("gemini_key",""))
        self._pl_gkey.pack(pady=3,padx=12,fill="x")
        _lbl(c2,"Model (Gemini/DeepSeek):")
        self._pl_gmodel = ctk.CTkComboBox(c2, values=["gemini-2.0-flash","gemini-1.5-flash","gemini-1.5-pro","deepseek-chat","deepseek-reasoner"], fg_color=C["bg"], border_color=C["border"])
        self._pl_gmodel.set(self.cfg.get("gemini_model","gemini-2.0-flash"))
        self._pl_gmodel.pack(pady=3,padx=12,fill="x")
        _lbl(c2,"Azure Region (Microsoft):")
        self._pl_az_region = ctk.CTkComboBox(c2, values=["eastasia","southeastasia","eastus","westeurope"], fg_color=C["bg"], border_color=C["border"])
        self._pl_az_region.set("eastasia")
        self._pl_az_region.pack(pady=3,padx=12,fill="x")
        self._pl_engine_info = ctk.CTkLabel(c2, text="", font=("Arial",9), text_color=C["dim"], wraplength=180)
        self._pl_engine_info.pack(pady=2,padx=12)
        self._pl_on_engine_change(self._pl_engine_var.get())

        # col 3: voice + export
        c3 = _card(cols); c3.grid(row=0,column=2,sticky="nsew",padx=(4,0),pady=4)
        _sec(c3,"🎙  VOICE & XUẤT")
        _lbl(c3,"TTS Engine:")
        tts_eng_labels = list(TTS_ENGINES.keys())
        self._pl_tts_engine = ctk.CTkComboBox(c3, values=tts_eng_labels, width=200, fg_color=C["bg"], border_color=C["border"], command=self._pl_on_tts_change)
        self._pl_tts_engine.set(self.cfg.get("tts_engine","edge"))
        self._pl_tts_engine.pack(pady=3,padx=12,fill="x")
        _lbl(c3,"Giọng / Voice ID:")
        self._pl_voice = ctk.CTkComboBox(c3, values=VOICES, width=200, fg_color=C["bg"], border_color=C["border"])
        self._pl_voice.set(self.cfg.get("voice_id","vi-VN-HoaiMyNeural"))
        self._pl_voice.pack(pady=3,padx=12,fill="x")
        _lbl(c3,"Tốc độ / Length:")
        self._pl_speed = ctk.CTkComboBox(c3,values=["-30%","-20%","-10%","+0%","+10%","+20%","+30%"], width=100, fg_color=C["bg"], border_color=C["border"])
        self._pl_speed.set(self.cfg.get("voice_speed","+0%"))
        self._pl_speed.pack(pady=3,padx=12)
        _lbl(c3,"TTS API Key:")
        self._pl_tts_key = ctk.CTkEntry(c3, show="*", placeholder_text="Key (azure/elevenlabs/vbee/omni)…", fg_color=C["bg"], border_color=C["border"])
        self._pl_tts_key.insert(0, self.cfg.get("tts_api_key",""))
        self._pl_tts_key.pack(pady=3,padx=12,fill="x")
        self._pl_tts_info = ctk.CTkLabel(c3, text="", font=("Arial",9), text_color=C["dim"], wraplength=180)
        self._pl_tts_info.pack(padx=12,pady=2)
        self._pl_on_tts_change(self._pl_tts_engine.get())
        self._pl_logo_path = ctk.StringVar(value=self.cfg.get("logo_path",""))
        ctk.CTkButton(c3, text="📂 Logo PNG", height=28, fg_color=C["border"], hover_color=C["card"], command=lambda: self._pick_logo(self._pl_logo_path, self._pl_logo_lbl)).pack(pady=6,padx=12,fill="x")
        self._pl_logo_lbl = ctk.CTkLabel(c3, text=self._logo_name(self._pl_logo_path.get()), font=("Consolas",10), text_color=C["dim"])
        self._pl_logo_lbl.pack(padx=12)

        # ── Style phụ đề & Render — kiểu chữ, màu chữ, khoảng cách đáy, logo, nền, mix ──
        style_card = _card(tab); style_card.pack(fill="x", padx=8, pady=4)
        _sec(style_card, "📝 STYLE PHỤ ĐỀ & RENDER")

        sr1 = ctk.CTkFrame(style_card, fg_color="transparent"); sr1.pack(fill="x", padx=10, pady=3)
        ctk.CTkLabel(sr1, text="Font:", font=("Arial",10), text_color=C["muted"]).pack(side="left")
        self._pl_font = ctk.CTkComboBox(sr1, values=FONTS, width=110, height=26,
                                          fg_color=C["bg"], border_color=C["border"])
        self._pl_font.set(self.cfg.get("font_name","Cordelia"))
        self._pl_font.pack(side="left", padx=(4,14))

        ctk.CTkLabel(sr1, text="Cỡ:", font=("Arial",10), text_color=C["muted"]).pack(side="left")
        sz_f = ctk.CTkFrame(sr1, fg_color="transparent"); sz_f.pack(side="left", padx=(4,14))
        ctk.CTkButton(sz_f, text="−", width=22, height=22, fg_color=C["border"], hover_color=C["card"],
                      command=lambda: self._adj_pl_size(-1)).pack(side="left")
        self._pl_size_var = ctk.StringVar(value=self.cfg.get("font_size","28"))
        ctk.CTkEntry(sz_f, width=36, height=22, textvariable=self._pl_size_var,
                     fg_color=C["bg"], border_color=C["border"], font=("Consolas",10), justify="center").pack(side="left", padx=2)
        ctk.CTkButton(sz_f, text="+", width=22, height=22, fg_color=C["border"], hover_color=C["card"],
                      command=lambda: self._adj_pl_size(1)).pack(side="left")

        self._pl_pc = ctk.StringVar(value=ass_to_hex(self.cfg.get("primary_color","&H00FFFFFF")))
        self._pl_oc = ctk.StringVar(value=ass_to_hex(self.cfg.get("outline_color","&H00000000")))
        for label, var, attr in [("Chữ:", self._pl_pc, "_pl_pc_btn"), ("Viền:", self._pl_oc, "_pl_oc_btn")]:
            ctk.CTkLabel(sr1, text=label, font=("Arial",10), text_color=C["muted"]).pack(side="left", padx=(0,3))
            btn = ctk.CTkButton(sr1, text="", width=26, height=22, fg_color=var.get())
            btn.pack(side="left", padx=(0,12))
            _v, _b = var, btn
            btn.configure(command=lambda v=_v,b=_b: self._pick_any_color(v,b))
            setattr(self, attr, btn)

        self._pl_bold = ctk.CTkCheckBox(sr1, text="Bold", fg_color=C["blue"], width=16)
        if self.cfg.get("bold", True): self._pl_bold.select()
        self._pl_bold.pack(side="left")

        sr2 = ctk.CTkFrame(style_card, fg_color="transparent"); sr2.pack(fill="x", padx=10, pady=3)
        ctk.CTkLabel(sr2, text="Vị trí:", font=("Arial",10), text_color=C["muted"]).pack(side="left", padx=(0,3))
        self._pl_align = ctk.CTkComboBox(sr2, values=["2·Giữa-dưới","8·Giữa-trên","1·Trái-dưới","3·Phải-dưới"],
                                           width=130, height=24, fg_color=C["bg"], border_color=C["border"])
        self._pl_align.set("2·Giữa-dưới")
        self._pl_align.pack(side="left", padx=(0,14))

        ctk.CTkLabel(sr2, text="Cách đáy:", font=("Arial",10), text_color=C["muted"]).pack(side="left", padx=(0,3))
        self._pl_margin = ctk.CTkEntry(sr2, width=44, fg_color=C["bg"], border_color=C["border"],
                                         font=("Consolas",10), height=24)
        self._pl_margin.insert(0, self.cfg.get("margin_v","80"))
        self._pl_margin.pack(side="left", padx=(0,14))

        ctk.CTkLabel(sr2, text="Shadow:", font=("Arial",10), text_color=C["muted"]).pack(side="left", padx=(0,3))
        self._pl_shadow = ctk.CTkEntry(sr2, width=36, fg_color=C["bg"], border_color=C["border"],
                                         font=("Consolas",10), height=24)
        self._pl_shadow.insert(0, self.cfg.get("shadow","2"))
        self._pl_shadow.pack(side="left", padx=(0,14))

        ctk.CTkLabel(sr2, text="Nền hex:", font=("Arial",10), text_color=C["muted"]).pack(side="left", padx=(0,3))
        self._pl_bg = ctk.CTkEntry(sr2, width=70, fg_color=C["bg"], border_color=C["border"],
                                     font=("Consolas",10), height=24)
        self._pl_bg.insert(0, self.cfg.get("bg_color","3a3a3a"))
        self._pl_bg.pack(side="left", padx=(0,4))
        self._pl_bg_prev = ctk.CTkFrame(sr2, width=20, height=20, corner_radius=4, fg_color=f"#{self._pl_bg.get()}")
        self._pl_bg_prev.pack(side="left", padx=(0,4))
        ctk.CTkButton(sr2, text="🎨", width=24, height=24, fg_color=C["border"], hover_color=C["card"],
                      command=self._pl_pick_bg).pack(side="left")

        sr3 = ctk.CTkFrame(style_card, fg_color="transparent"); sr3.pack(fill="x", padx=10, pady=(3,8))
        ctk.CTkLabel(sr3, text="Logo:", font=("Arial",10), text_color=C["muted"]).pack(side="left", padx=(0,4))
        self._pl_logo_sl = ctk.CTkSlider(sr3, from_=0.05, to=0.6, number_of_steps=55, width=100,
                                           button_color=C["amber"], progress_color=C["amber"], height=14)
        self._pl_logo_sl.set(float(self.cfg.get("logo_scale","0.25")))
        self._pl_logo_sl.pack(side="left", padx=4)
        self._pl_logo_sl_lbl = ctk.CTkLabel(sr3, text=f"{self._pl_logo_sl.get():.0%}", font=("Consolas",10), width=34)
        self._pl_logo_sl_lbl.pack(side="left", padx=(0,8))
        self._pl_logo_sl.configure(command=lambda v: self._pl_logo_sl_lbl.configure(text=f"{v:.0%}"))

        self._pl_logo_pos = _toggle_pills(
            sr3, ["bottom", "top", "top-left", "top-right"],
            initial=self.cfg.get("logo_position", "bottom"), selected_color=C["amber"],
            height=22, corner_radius=11, font=("Arial", 9),
        )
        self._pl_logo_pos.pack(side="left", padx=(0,16))

        ctk.CTkLabel(sr3, text="Mix:", font=("Arial",10), text_color=C["muted"]).pack(side="left", padx=(0,4))
        self._pl_mix = ctk.CTkSlider(sr3, from_=0.0, to=1.0, number_of_steps=20, width=100,
                                       button_color=C["blue"], progress_color=C["blue"], height=14)
        self._pl_mix.set(float(self.cfg.get("mix_ratio","0.4")))
        self._pl_mix.pack(side="left", padx=4)
        self._pl_mix_lbl = ctk.CTkLabel(sr3, text=f"{self._pl_mix.get():.0%}", font=("Consolas",10), width=32)
        self._pl_mix_lbl.pack(side="left", padx=(0,14))
        self._pl_mix.configure(command=lambda v: self._pl_mix_lbl.configure(text=f"{v:.0%}"))

        self._pl_keep = ctk.CTkCheckBox(sr3, text="Giữ âm gốc", fg_color=C["blue"], font=("Arial",10))
        if self.cfg.get("keep_orig_audio", True): self._pl_keep.select()
        self._pl_keep.pack(side="left")

        self._pl_keep_res = ctk.CTkCheckBox(sr3, text="Giữ tỉ lệ gốc (không 9:16)",
                                              fg_color=C["amber"], text_color=C["amber"], font=("Arial",10))
        self._pl_keep_res.pack(side="left", padx=(12,0))

        # step indicators
        sf = ctk.CTkFrame(tab, fg_color=C["card"], corner_radius=6, height=38)
        sf.pack(fill="x", padx=8, pady=(6,2))
        sf.pack_propagate(False)
        self._pl_step_lbls = []
        for i, n in enumerate(["1·STT","2·Gemini","3·Voice","4·Render 9:16"]):
            l = ctk.CTkLabel(sf, text=f"○  {n}", font=("Consolas",11), text_color=C["muted"])
            l.grid(row=0,column=i,sticky="nsew",padx=4,pady=8)
            sf.columnconfigure(i,weight=1)
            self._pl_step_lbls.append(l)

        self._pl_bar, self._pl_pct = _progress_row(tab)

        bf = ctk.CTkFrame(tab, fg_color="transparent")
        bf.pack(fill="x",padx=8,pady=4)
        self._pl_btn_start = ctk.CTkButton(bf,text="🚀  BẮT ĐẦU  (4 bước tự động)", height=46, font=("Arial",13,"bold"), fg_color=C["run"], hover_color=C["run_h"], text_color="#ffffff", command=self._pl_start)
        self._pl_btn_start.pack(side="left",fill="x",expand=True,padx=(0,6))
        self._pl_btn_cancel = ctk.CTkButton(bf,text="⛔ Dừng",height=46,width=95, fg_color=C["red"], hover_color=C["red_h"], state="disabled", command=self._pl_cancel)
        self._pl_btn_cancel.pack(side="right")

        self._pl_log_box = _log_widget(tab)
        self._wire_log_box("pl", self._pl_log_box)
        self._pl_log(">>> Pipeline sẵn sàng.")

    def _build_step1_tab(self):
        tab = self._page("🎤 Bước 1 · STT")
        self._s1_video  = ctk.StringVar()
        self._s1_output = ctk.StringVar()
        self._s1_running = False

        ctk.CTkLabel(tab, text="Trích xuất phụ đề từ video bằng Whisper AI.  Đầu ra: file .srt", font=("Arial",12), text_color=C["muted"]).pack(anchor="w",padx=10,pady=(10,4))
        _file_row(tab,"📹 VIDEO ĐẦU VÀO", self._s1_video, [("Video","*.mp4 *.mkv *.avi *.mov *.webm")], log_fn=self._s1_log)

        out_f = ctk.CTkFrame(tab, fg_color=C["border"], corner_radius=6)
        out_f.pack(fill="x",padx=8,pady=3)
        ctk.CTkLabel(out_f, text="📄 SRT ĐẦU RA", font=("Courier New",10,"bold"), text_color=C["dim"], width=105).pack(side="left",padx=8,pady=7)
        ctk.CTkEntry(out_f, textvariable=self._s1_output, placeholder_text="(tự động: <video>_raw.srt)", fg_color=C["bg"], border_color=C["border"], font=("Consolas",11)).pack(side="left",fill="x",expand=True,padx=4)
        ctk.CTkButton(out_f, text="💾", width=36, fg_color=C["border"], hover_color=C["card"], command=lambda: (self._s1_output.set(filedialog.asksaveasfilename(defaultextension=".srt", filetypes=[("SRT","*.srt")], parent=self) or self._s1_output.get()), _focus_after(self))).pack(side="right",padx=6)

        sf = _card(tab); sf.pack(fill="x",padx=8,pady=6)
        _sec(sf,"Cài đặt Whisper")
        row = ctk.CTkFrame(sf, fg_color="transparent"); row.pack(fill="x",padx=12,pady=8)
        ctk.CTkLabel(row,text="Model:",font=("Arial",11),text_color=C["muted"]).pack(side="left",padx=(0,4))
        self._s1_model = ctk.CTkComboBox(row,values=["tiny","base","small","medium","large"], width=120, fg_color=C["bg"], border_color=C["border"])
        self._s1_model.set(self.cfg.get("whisper_model","base"))
        self._s1_model.pack(side="left",padx=(0,20))
        ctk.CTkLabel(row,text="Ngôn ngữ:",font=("Arial",11),text_color=C["muted"]).pack(side="left",padx=(0,4))
        self._s1_lang = ctk.CTkComboBox(row, values=LANG_LABELS, width=200, fg_color=C["bg"], border_color=C["border"])
        self._s1_lang.set(label_from_google_code(self.cfg.get("source_lang","zh-CN")))
        self._s1_lang.pack(side="left")

        prow = ctk.CTkFrame(sf, fg_color="transparent"); prow.pack(fill="x",padx=12,pady=(0,10))
        ctk.CTkLabel(prow,text="Gợi ý ngữ cảnh (tên riêng, thương hiệu, thuật ngữ hay gặp — tuỳ chọn):",
                     font=("Arial",11),text_color=C["muted"]).pack(anchor="w",pady=(0,4))
        self._s1_prompt = ctk.CTkTextbox(prow, height=54, fg_color=C["bg"], border_color=C["border"], border_width=1, font=("Consolas",11))
        self._s1_prompt.insert("1.0", self.cfg.get("whisper_prompt",""))
        self._s1_prompt.pack(fill="x")

        self._s1_bar, self._s1_pct = _progress_row(tab)

        btn_row = ctk.CTkFrame(tab,fg_color="transparent")
        btn_row.pack(fill="x",padx=8,pady=4)
        self._s1_btn = _run_btn(btn_row,"🎤  Chạy STT — Trích xuất phụ đề", self._s1_run)
        self._s1_btn.pack(side="left",fill="x",expand=True,padx=(0,6))
        self._s1_stop = ctk.CTkButton(btn_row,text="⛔",width=48,height=44, fg_color=C["red"],hover_color=C["red_h"],state="disabled", command=lambda: setattr(self,"_s1_cancel",True))
        self._s1_stop.pack(side="right")

        self._s1_log_box = _log_widget(tab)
        self._wire_log_box("s1", self._s1_log_box)
        self._s1_cancel  = False
        self._s1_log(">>> Bước 1 sẵn sàng. Chọn video và nhấn Chạy STT.")

    def _build_step2_tab(self):
        tab = self._page("✨ Bước 2 · Dịch")
        self._s2_input  = ctk.StringVar()
        self._s2_output = ctk.StringVar()
        self._s2_cancel = False

        ctk.CTkLabel(tab, text="Dịch file SRT sang Tiếng Việt — 6 engine: Gemini, Microsoft, DeepSeek, M2M100, Zipu, Google.", font=("Arial",12), text_color=C["muted"]).pack(anchor="w",padx=10,pady=(10,4))
        _file_row(tab,"📄 SRT ĐẦU VÀO", self._s2_input, [("SRT","*.srt *.ass *.ssa")], log_fn=self._s2_log)

        out_f = ctk.CTkFrame(tab,fg_color=C["border"],corner_radius=6)
        out_f.pack(fill="x",padx=8,pady=3)
        ctk.CTkLabel(out_f,text="📄 SRT ĐẦU RA",font=("Courier New",10,"bold"), text_color=C["dim"],width=105).pack(side="left",padx=8,pady=7)
        ctk.CTkEntry(out_f, textvariable=self._s2_output, placeholder_text="(tự động: <input>_vi.srt)", fg_color=C["bg"],border_color=C["border"], font=("Consolas",11)).pack(side="left",fill="x",expand=True,padx=4)
        ctk.CTkButton(out_f,text="💾",width=36, fg_color=C["border"],hover_color=C["card"], command=lambda: (self._s2_output.set(filedialog.asksaveasfilename(defaultextension=".srt", filetypes=[("SRT","*.srt")], parent=self) or self._s2_output.get()), _focus_after(self))).pack(side="right",padx=6)

        sf = _card(tab); sf.pack(fill="x",padx=8,pady=6)
        _sec(sf,"Cài đặt Dịch thuật")
        r0 = ctk.CTkFrame(sf,fg_color="transparent"); r0.pack(fill="x",padx=12,pady=4)
        ctk.CTkLabel(r0,text="Engine:",font=("Arial",11), text_color=C["muted"],width=80).pack(side="left",padx=(0,4))
        
        eng_labels_s2 = [ENGINE_LABELS[e] for e in ENGINES]
        saved_e = ENGINE_LABELS.get(self.cfg.get("translate_engine","gemini"), ENGINE_LABELS["gemini"])
        self._s2_engine_var = ctk.StringVar(value=saved_e)
        self._s2_engine_map = {ENGINE_LABELS[e]: e for e in ENGINES}
        ctk.CTkComboBox(r0, values=eng_labels_s2, variable=self._s2_engine_var, fg_color=C["bg"], border_color=C["border"], width=220).pack(side="left")

        r1 = ctk.CTkFrame(sf,fg_color="transparent"); r1.pack(fill="x",padx=12,pady=6)
        ctk.CTkLabel(r1,text="API Key:",font=("Arial",11), text_color=C["muted"],width=80).pack(side="left",padx=(0,4))
        self._s2_key = ctk.CTkEntry(r1,show="*",width=260,placeholder_text="Key cho engine (để trống nếu offline/free)…", fg_color=C["bg"],border_color=C["border"])
        self._s2_key.insert(0,self.cfg.get("gemini_key",""))
        self._s2_key.pack(side="left",padx=(0,8))
        ctk.CTkButton(r1,text="👁",width=32,height=28, fg_color=C["border"],hover_color=C["card"], command=lambda: self._s2_key.configure(show="" if self._s2_key.cget("show")=="*" else "*")).pack(side="left")

        r2 = ctk.CTkFrame(sf,fg_color="transparent"); r2.pack(fill="x",padx=12,pady=4)
        ctk.CTkLabel(r2,text="Model:",font=("Arial",11), text_color=C["muted"],width=80).pack(side="left",padx=(0,4))
        self._s2_gmodel = ctk.CTkComboBox(r2,values=["gemini-2.0-flash","gemini-1.5-flash","deepseek-chat","deepseek-reasoner"],width=200, fg_color=C["bg"],border_color=C["border"])
        self._s2_gmodel.set(self.cfg.get("gemini_model","gemini-2.0-flash"))
        self._s2_gmodel.pack(side="left",padx=(0,20))
        ctk.CTkLabel(r2,text="Ngôn ngữ gốc:",font=("Arial",11), text_color=C["muted"]).pack(side="left",padx=(0,4))
        self._s2_lang = ctk.CTkComboBox(r2,values=LANG_LABELS,width=200, fg_color=C["bg"],border_color=C["border"])
        self._s2_lang.set(label_from_google_code(self.cfg.get("source_lang","zh-CN")))
        self._s2_lang.pack(side="left",padx=(0,20))
        self._s2_caps = ctk.CTkCheckBox(r2,text="Viết hoa đầu dòng", fg_color=C["blue"])
        if self.cfg.get("capitalize",True): self._s2_caps.select()
        self._s2_caps.pack(side="left")

        # Hàng Phong cách kịch bản & Công cụ AI
        r3 = ctk.CTkFrame(sf, fg_color="transparent"); r3.pack(fill="x", padx=12, pady=(4, 8))
        ctk.CTkLabel(r3, text="Phong cách:", font=("Arial", 11), text_color=C["muted"], width=80).pack(side="left", padx=(0, 4))
        self._s2_style_map = {
            "Chuẩn 1:1": "standard",
            "🔥 Viral Hook 3s đầu": "viral_hook",
            "⚡ Rút gọn súc tích": "concise",
            "📖 Kể chuyện kịch tính": "storytelling",
            "😄 Hài hước hóm hỉnh": "humorous",
        }
        self._s2_style_cb = ctk.CTkComboBox(
            r3, values=list(self._s2_style_map.keys()), width=180,
            fg_color=C["bg"], border_color=C["border"]
        )
        self._s2_style_cb.set("Chuẩn 1:1")
        self._s2_style_cb.pack(side="left", padx=(0, 10))

        def _on_ai_hook_click():
            srt_f = self._s2_output.get().strip() or self._s2_input.get().strip()
            if not srt_f or not os.path.isfile(srt_f):
                messagebox.showwarning("Thiếu file", "Hãy chọn file SRT đã có (hoặc chạy dịch trước) để tạo Hook!"); return
            def _worker():
                self._s2_log("🔥 Đang phân tích và tạo Viral Hook 3 giây đầu bằng AI...")
                try:
                    import pysubs2
                    from step2_translate import generate_viral_hook
                    subs = pysubs2.load(srt_f, encoding="utf-8")
                    if not subs:
                        self._s2_log("❌ File SRT rỗng!"); return
                    first_text = subs[0].text
                    context = " ".join(s.text for s in subs[:5])
                    eng = self._s2_engine_map.get(self._s2_engine_var.get(), "gemini")
                    hook = generate_viral_hook(first_text, context, engine=eng, api_key=self._s2_key.get().strip(), model=self._s2_gmodel.get())
                    if hook and hook != first_text:
                        subs[0].text = hook
                        subs.save(srt_f, encoding="utf-8")
                        self._s2_log(f"✅ Đã đổi câu mở đầu thành Hook giật gân: \"{hook}\"")
                        self.after(0, lambda: messagebox.showinfo("AI Hook", f"Đã tối ưu Hook 3s đầu thành công!\n\n\"{hook}\""))
                    else:
                        self._s2_log("ℹ️ Giữ nguyên câu mở đầu.")
                except Exception as e:
                    self._s2_log(f"❌ Lỗi tạo Hook: {e}")
            threading.Thread(target=_worker, daemon=True).start()

        ctk.CTkButton(
            r3, text="🔥 Tạo Hook 3s đầu (AI)", height=26, fg_color="#2d2218",
            hover_color="#45321f", text_color="#f59e0b", font=("Arial", 10, "bold"),
            border_width=1, border_color="#634416", command=_on_ai_hook_click
        ).pack(side="left", padx=(0, 6))

        def _on_ai_rewrite_click():
            srt_f = self._s2_output.get().strip() or self._s2_input.get().strip()
            if not srt_f or not os.path.isfile(srt_f):
                messagebox.showwarning("Thiếu file", "Hãy chọn file SRT đã có để viết lại kịch bản!"); return
            def _worker():
                self._s2_log("🪄 Đang viết lại kịch bản bằng AI để tối ưu câu ngắn, chuẩn nhịp video...")
                try:
                    import pysubs2
                    from step2_translate import rewrite_script_lines
                    subs = pysubs2.load(srt_f, encoding="utf-8")
                    lines = [s.text.replace("\\N", " ").strip() for s in subs]
                    eng = self._s2_engine_map.get(self._s2_engine_var.get(), "gemini")
                    style_key = self._s2_style_map.get(self._s2_style_cb.get(), "concise")
                    rewritten = rewrite_script_lines(lines, style=style_key, engine=eng, api_key=self._s2_key.get().strip(), model=self._s2_gmodel.get(), log_fn=self._s2_log)
                    if rewritten and len(rewritten) == len(subs):
                        for s, r in zip(subs, rewritten):
                            s.text = r
                        subs.save(srt_f, encoding="utf-8")
                        self._s2_log("✅ Đã viết lại toàn bộ kịch bản SRT thành công!")
                        self.after(0, lambda: messagebox.showinfo("AI Rewriter", "Đã viết lại kịch bản SRT thành công theo phong cách đã chọn!"))
                except Exception as e:
                    self._s2_log(f"❌ Lỗi viết lại kịch bản: {e}")
            threading.Thread(target=_worker, daemon=True).start()

        ctk.CTkButton(
            r3, text="🪄 Viết lại kịch bản (AI)", height=26, fg_color="#182c28",
            hover_color="#224843", text_color=C["accent"], font=("Arial", 10, "bold"),
            border_width=1, border_color="#1d5c54", command=_on_ai_rewrite_click
        ).pack(side="left")

        self._s2_bar, self._s2_pct = _progress_row(tab)

        br = ctk.CTkFrame(tab,fg_color="transparent")
        br.pack(fill="x",padx=8,pady=4)
        self._s2_btn = _run_btn(br,"✨  Chạy Dịch thuật (Gemini / Google Translate)",self._s2_run)
        self._s2_btn.pack(side="left",fill="x",expand=True,padx=(0,6))
        self._s2_stop = ctk.CTkButton(br,text="⛔",width=48,height=44, fg_color=C["red"],hover_color=C["red_h"],state="disabled", command=lambda: setattr(self,"_s2_cancel",True))
        self._s2_stop.pack(side="right")

        self._s2_log_box = _log_widget(tab)
        self._wire_log_box("s2", self._s2_log_box)
        self._s2_log(">>> Bước 2 sẵn sàng. Chọn file SRT và nhấn Chạy Dịch.")

    def _build_step3_tab(self):
        tab = self._page("🎙 Bước 3 · Voice")
        self._s3_input  = ctk.StringVar()
        self._s3_output = ctk.StringVar()
        self._s3_cancel = False

        ctk.CTkLabel(tab, text="Tạo giọng đọc AI (Edge-TTS) khớp timeline từ file SRT.  Đầu ra: .mp3", font=("Arial",12),text_color=C["muted"]).pack(anchor="w",padx=10,pady=(10,4))
        _file_row(tab,"📄 SRT ĐẦU VÀO",self._s3_input, [("SRT","*.srt *.ass *.ssa")],log_fn=self._s3_log)

        out_f = ctk.CTkFrame(tab,fg_color=C["border"],corner_radius=6)
        out_f.pack(fill="x",padx=8,pady=3)
        ctk.CTkLabel(out_f,text="🎵 MP3 ĐẦU RA",font=("Courier New",10,"bold"), text_color=C["dim"],width=105).pack(side="left",padx=8,pady=7)
        ctk.CTkEntry(out_f,textvariable=self._s3_output, placeholder_text="⚙️ Tự động nếu trống", fg_color=C["bg"],border_color=C["border"], font=("Consolas",11)).pack(side="left",fill="x",expand=True,padx=4)
        ctk.CTkButton(out_f,text="💾",width=36, fg_color=C["border"],hover_color=C["card"], command=lambda: (self._s3_output.set(filedialog.asksaveasfilename(defaultextension=".mp3", filetypes=[("MP3","*.mp3")], parent=self) or self._s3_output.get()), _focus_after(self))).pack(side="right",padx=6)

        # ── Hàng ngang: Server Local (trái) + Cài đặt TTS Engine (phải) ─────────
        # Gộp ngang thay vì xếp chồng dọc để tiết kiệm chiều cao, tránh đẩy
        # khung LOG phía dưới ra ngoài vùng nhìn thấy.
        # row_top giờ là khung CUỘN ĐƯỢC (bọc bằng _make_scrollable_frame) thay
        # vì CTkFrame thường như trước. Lý do: TTSServerControlPanel (cột
        # "Server Local") hiện thêm PID/Uptime/trạng thái khi server ĐANG CHẠY,
        # làm srv_card cao lên — trước đây row_top không cuộn được nên phần
        # "🗑 Dọn cache & segment" bị đẩy khuất khỏi cửa sổ cố định, không cách
        # nào cuộn tới ("khi chạy server thì mất khung xóa cache"). Bọc scroll
        # đảm bảo LUÔN cuộn tới được, bất kể panel nào cao lên bao nhiêu — mọi
        # widget con vẫn add vào row_top (chính là `inner` trả về) y hệt code
        # cũ, không đổi cấu trúc bên trong.
        _s3_rowtop_outer, row_top = _make_scrollable_frame(tab)
        # QUAN TRỌNG: KHÔNG pack(_s3_rowtop_outer) ở đây — xem giải thích ở
        # chỗ pack cuối hàm (dưới), cùng lý do như trước: phải nhường chỗ cho
        # Log/nút Chạy/Progress (side="bottom") giành chỗ trước.
        row_top.grid_columnconfigure(0, weight=0)
        row_top.grid_columnconfigure(1, weight=1)
        row_top.grid_columnconfigure(2, weight=1)

        # -- Cột trái: Server Local (OmniVoice bật-tắt) --
        # LƯU Ý: omnivoice-demo.exe là Gradio demo có sẵn trong package `omnivoice`,
        # KHÔNG PHẢI server mà engines/omnivoice_engine.py gọi tới (route /health,
        # /voices, /tts). Server thật là script Flask omnivoice_server.py, phải
        # chạy bằng đúng python của kuden_env -> trỏ tới script, không trỏ tới exe.
        omni_script_path = os.path.join(os.path.dirname(__file__), "omnivoice_server.py")
        srv_card = _card(row_top)
        srv_card.grid(row=0, column=0, sticky="new", padx=(0, 4))
        _sec(srv_card, "🖥 Server Local")

        # ── Chọn CPU / GPU cho OmniVoice server (trước khi bấm Bật server) ──
        # LƯU Ý QUAN TRỌNG: lựa chọn ở đây hiện CHỈ được lưu vào self.cfg
        # ("omnivoice_device") — TTSServerControlPanel (tts_server_panel.py)
        # là nơi THẬT SỰ build dòng lệnh chạy server (đã thấy trong log:
        # "--device cuda:0 --dtype auto" bị hardcode ở đó), nhưng lớp này
        # hiện chỉ nhận đúng 2 tham số (log_fn, omnivoice_script_path) —
        # không có cách nào truyền device vào từ đây. Cần sửa thêm
        # tts_server_panel.py để đọc self.cfg["omnivoice_device"] và build
        # đúng cờ --device khi bấm "Bật server", nếu không nút này sẽ không
        # có tác dụng thật khi khởi động server.
        dev_row = ctk.CTkFrame(srv_card, fg_color="transparent")
        dev_row.pack(fill="x", padx=10, pady=(0, 6))
        ctk.CTkLabel(
            dev_row, text="Chạy trên:", font=("Arial", 11),
            text_color=C["muted"], width=70
        ).pack(side="left")
        self._srv_device = _toggle_pills(
            dev_row, values=["GPU (cuda)", "CPU"],
            initial=("CPU" if self.cfg.get("omnivoice_device", "cuda:0") == "cpu" else "GPU (cuda)"),
            command=self._on_srv_device_change
        )
        self._srv_device.pack(side="left", padx=6)

        self._srv_panel = TTSServerControlPanel(
            srv_card, log_fn=self._s3_log, omnivoice_script_path=omni_script_path,
            omnivoice_device=self.cfg.get("omnivoice_device", "cuda:0")
        )
        self._srv_panel.pack(fill="x", padx=10, pady=(0, 10))

        # ── Dọn cache & segment OmniVoice ────────────────────────────────
        # Đặt ở đây (panel Server Local, luôn hiển thị) thay vì trong panel
        # "🌐 OmniVoice — Server/Cloud" bên cột giữa, vì panel đó bị tràn/che
        # khuất khi nhiều dòng cài đặt (API Key, Giọng, Clone ref...) đã
        # chiếm hết chỗ hiển thị — 2 nút nằm cuối cùng sẽ không lọt vào
        # khung nhìn dù engine=omnivoice đang được chọn.
        cleanup_frame = ctk.CTkFrame(srv_card, fg_color="transparent")
        cleanup_frame.pack(fill="x", padx=10, pady=(0, 10))
        ctk.CTkButton(
            cleanup_frame, text="🗑 Dọn cache & segment (server)", height=28,
            fg_color=C["border"], hover_color=C["card"],
            command=self._s3_omni_cleanup
        ).pack(fill="x", pady=(0, 4))
        ctk.CTkButton(
            cleanup_frame, text="🗑 Dọn segment cũ (chọn thư mục)", height=28,
            fg_color=C["border"], hover_color=C["card"],
            command=self._s3_local_segments_cleanup
        ).pack(fill="x")
        ctk.CTkLabel(
            cleanup_frame,
            text="Nút trên: xóa cache/segment TRÊN SERVER. Nút dưới: xóa\n"
                 "thư mục *_segments lưu CẠNH file audio đã xuất trên máy.",
            font=("Arial", 9), text_color=C["dim"], justify="left"
        ).pack(anchor="w", pady=(4, 0))

        # ── Tự tăng tốc khớp khung thời gian (chỉ OmniVoice) ────────────────
        # ĐẶT Ở ĐÂY (panel "Server Local", khung THƯỜNG không cuộn) — đã dời
        # qua 2 chỗ trước (bên trong panel OmniVoice, rồi bên trong Voice
        # Settings) và cả 2 đều là khung CUỘN với chiều cao cố định, liên
        # tục bị phản ánh "mất khung"/"không thấy nút" vì khung cuộn tràn ra
        # ngoài vùng nhìn thấy tùy độ phân giải màn hình. srv_card KHÔNG bao
        # giờ bị báo lỗi này qua nhiều lần chụp màn hình trước đó — dời hẳn
        # về đây, luôn hiển thị đủ, không phụ thuộc cuộn/chiều cao cửa sổ.
        self._s3_omni_fit_frame = ctk.CTkFrame(srv_card, fg_color="transparent")
        self._s3_omni_fit_frame.pack(fill="x", padx=10, pady=(0, 10))
        ctk.CTkLabel(
            self._s3_omni_fit_frame, text="⏩ Tự tăng tốc khớp khung thời gian",
            font=("Courier New", 11, "bold"), text_color=C["text"]
        ).pack(anchor="w", pady=(0, 2))
        ctk.CTkLabel(
            self._s3_omni_fit_frame,
            text="Chỉ áp dụng cho OmniVoice, khi KHÔNG bật \"Đọc nối tiếp\".",
            font=("Arial", 9), text_color=C["dim"], justify="left"
        ).pack(anchor="w", pady=(0, 4))
        self._s3_omni_fit_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            self._s3_omni_fit_frame, text="Bật tự tăng tốc nếu audio dài hơn khung SRT",
            variable=self._s3_omni_fit_var,
            font=("Arial", 11), text_color=C["muted"]
        ).pack(anchor="w", pady=(0, 6))
        of_speed_row = ctk.CTkFrame(self._s3_omni_fit_frame, fg_color="transparent")
        of_speed_row.pack(fill="x", pady=(0, 4))
        ctk.CTkLabel(of_speed_row, text="Tăng tốc tối đa:", font=("Arial", 11),
                     text_color=C["muted"]).pack(side="left")
        self._s3_omni_max_speed = ctk.CTkComboBox(
            of_speed_row, values=["1.3x", "1.5x", "1.8x", "2.0x", "2.5x", "3.0x"],
            width=90, fg_color=C["bg"], border_color=C["border"]
        )
        self._s3_omni_max_speed.set("2.0x")
        self._s3_omni_max_speed.pack(side="left", padx=6)
        ctk.CTkLabel(
            self._s3_omni_fit_frame,
            text="Vượt mức này giọng dễ méo — chỉ tăng tới đây rồi dừng, "
                 "audio có thể lấn nhẹ dòng kế tiếp.",
            font=("Arial", 9), text_color=C["dim"], justify="left"
        ).pack(anchor="w", pady=(0, 0))
        # Ẩn mặc định — chỉ hiện khi chọn engine omnivoice (xem _s3_on_engine)
        self._s3_omni_fit_frame.pack_forget()

        # -- Cột giữa: Cài đặt TTS Engine --
        sf = _card(row_top)
        sf.grid(row=0, column=1, sticky="new", padx=4)
        _sec(sf,"Cài đặt TTS Engine")
        r0 = ctk.CTkFrame(sf,fg_color="transparent"); r0.pack(fill="x",padx=12,pady=4)
        ctk.CTkLabel(r0,text="Engine:",font=("Arial",11),text_color=C["muted"],width=72).pack(side="left")
        self._s3_engine = ctk.CTkComboBox(r0, values=list(TTS_ENGINES.keys()), width=180, fg_color=C["bg"], border_color=C["border"], command=self._s3_on_engine)
        self._s3_engine.set(self.cfg.get("tts_engine","edge"))
        self._s3_engine.pack(side="left",padx=4)
        self._s3_engine_lbl = ctk.CTkLabel(r0, text=TTS_ENGINES.get("edge",""), font=("Arial",9), text_color=C["dim"])
        self._s3_engine_lbl.pack(side="left",padx=6)

        r1 = ctk.CTkFrame(sf,fg_color="transparent"); r1.pack(fill="x",padx=12,pady=4)
        ctk.CTkLabel(r1,text="Giọng/ID:",font=("Arial",11),text_color=C["muted"],width=72).pack(side="left")
        self._s3_voice = ctk.CTkComboBox(r1,values=VOICES,width=200, fg_color=C["bg"],border_color=C["border"])
        self._s3_voice.set(self.cfg.get("voice_id","vi-VN-HoaiMyNeural"))
        self._s3_voice.pack(side="left",padx=(0,12))
        ctk.CTkLabel(r1,text="Speed:",font=("Arial",11),text_color=C["muted"]).pack(side="left",padx=(0,4))
        self._s3_speed = ctk.CTkComboBox(r1,values=["-30%","-20%","-10%","+0%","+10%","+20%","+30%"], width=90, fg_color=C["bg"],border_color=C["border"])
        self._s3_speed.set(self.cfg.get("voice_speed","+0%"))
        self._s3_speed.pack(side="left")

        r2 = ctk.CTkFrame(sf,fg_color="transparent"); r2.pack(fill="x",padx=12,pady=4)
        ctk.CTkLabel(r2,text="API Key:",font=("Arial",11),text_color=C["muted"],width=72).pack(side="left")
        self._s3_tts_key = ctk.CTkEntry(r2, show="*", width=240, placeholder_text="Key hoặc URL/path", fg_color=C["bg"], border_color=C["border"])
        self._s3_tts_key.insert(0, self.cfg.get("tts_api_key",""))
        self._s3_tts_key.pack(side="left",padx=4)
        ctk.CTkButton(r2,text="👁",width=28,height=28, fg_color=C["border"],hover_color=C["card"], command=lambda: self._s3_tts_key.configure(show="" if self._s3_tts_key.cget("show")=="*" else "*")).pack(side="left",padx=2)
        # Nút chọn file giọng mẫu (chỉ có ý nghĩa khi engine=vieneu, dùng để clone
        # giọng — ô "API Key" ở trên thực ra đang được dùng chung để chứa
        # đường dẫn ref_audio cho VieNeu).
        self._s3_tts_key_browse_btn = ctk.CTkButton(
            r2, text="📂", width=28, height=28,
            fg_color=C["border"], hover_color=C["card"],
            command=lambda: [
                self._s3_tts_key.configure(show=""),
                self._s3_tts_key.delete(0, "end"),
                self._s3_tts_key.insert(0, filedialog.askopenfilename(
                    title="Chọn file audio mẫu để Clone giọng (3-10s, ít nhạc nền)",
                    filetypes=[("Audio", "*.wav *.mp3 *.flac"), ("Tất cả file", "*.*")],
                    parent=self) or ""),
                _focus_after(self),
            ]
        )
        self._s3_tts_key_browse_btn.pack(side="left",padx=2)
        self._s3_tts_key_browse_btn.pack_forget()  # ẩn mặc định, chỉ hiện khi engine=vieneu

        r3 = ctk.CTkFrame(sf,fg_color="transparent"); r3.pack(fill="x",padx=12,pady=4)
        ctk.CTkButton(r3,text="▶ Nghe thử",height=32, width=120, fg_color="#3d3010",hover_color="#5a4518",text_color=C["amber"], command=self._s3_preview).pack(side="left")
        ctk.CTkButton(r3,text="📋 Xem voice list",height=32, fg_color=C["border"],hover_color=C["card"], command=self._s3_list_voices).pack(side="left",padx=8)

        # ── Panel hội thoại (chỉ hiện khi engine=vieneu_conv) ──────────────────
        self._s3_conv_frame = ctk.CTkFrame(sf, fg_color=C["card"], corner_radius=6)
        self._s3_conv_frame.pack(fill="x", padx=12, pady=(0,6))
        _sec(self._s3_conv_frame, "🎭 Gán giọng theo nhân vật")
        ctk.CTkLabel(
            self._s3_conv_frame,
            text="Nhấn '🔍 Detect' sau khi chọn file SRT để tự nhận diện nhân vật.",
            font=("Arial", 9), text_color=C["dim"]
        ).pack(anchor="w", padx=12, pady=(0, 4))
        self._s3_conv_detect_btn = ctk.CTkButton(
            self._s3_conv_frame, text="🔍 Detect nhân vật từ SRT",
            height=30, fg_color=C["border"], hover_color=C["card"],
            command=self._s3_conv_detect
        )
        self._s3_conv_detect_btn.pack(anchor="w", padx=12, pady=(0, 6))
        # Scrollable frame chứa các row gán giọng động
        self._s3_conv_rows_frame = ctk.CTkScrollableFrame(
            self._s3_conv_frame, height=160, fg_color=C["bg"]
        )
        self._s3_conv_rows_frame.pack(fill="x", padx=12, pady=(0, 8))
        self._s3_conv_speaker_widgets: dict = {}  # {speaker: (voice_combo, ref_entry)}
        self._s3_conv_frame.pack_forget()          # ẩn mặc định

        # ── Panel PIPER ───────────────────────────────────────────────────────
        self._s3_piper_frame = ctk.CTkFrame(sf, fg_color=C["card"], corner_radius=6)
        self._s3_piper_frame.pack(fill="x", padx=12, pady=(0, 6))
        _sec(self._s3_piper_frame, "🔈 Piper TTS — Offline / Model .onnx")
        pf1 = ctk.CTkFrame(self._s3_piper_frame, fg_color="transparent")
        pf1.pack(fill="x", padx=12, pady=2)
        ctk.CTkLabel(pf1, text="piper.exe:", font=("Arial", 11), text_color=C["muted"], width=80).pack(side="left")
        self._s3_piper_exe = ctk.CTkEntry(
            pf1, placeholder_text=f"{DEFAULT_PIPER_EXE}  (để trống = tìm trong PATH)",
            fg_color=C["bg"], border_color=C["border"], font=("Consolas", 10)
        )
        self._s3_piper_exe.pack(side="left", fill="x", expand=True, padx=4)
        ctk.CTkButton(
            pf1, text="📂", width=30, height=26,
            fg_color=C["pick"], hover_color=C["pick_h"],
            command=lambda: (
                self._s3_piper_exe.delete(0, "end"),
                self._s3_piper_exe.insert(0, filedialog.askopenfilename(
                    filetypes=[("Piper exe", "*.exe piper *")], parent=self) or ""),
                _focus_after(self)
            )
        ).pack(side="right", padx=4)

        pf2 = ctk.CTkFrame(self._s3_piper_frame, fg_color="transparent")
        pf2.pack(fill="x", padx=12, pady=2)
        ctk.CTkLabel(pf2, text="Model .onnx:", font=("Arial", 11), text_color=C["muted"], width=80).pack(side="left")
        self._s3_piper_model = ctk.CTkEntry(
            pf2, placeholder_text="Đường dẫn file .onnx  (vd: vi_VN-vais1000-medium.onnx)",
            fg_color=C["bg"], border_color=C["border"], font=("Consolas", 10)
        )
        self._s3_piper_model.pack(side="left", fill="x", expand=True, padx=4)
        ctk.CTkButton(
            pf2, text="📂", width=30, height=26,
            fg_color=C["pick"], hover_color=C["pick_h"],
            command=lambda: (
                self._s3_piper_model.delete(0, "end"),
                self._s3_piper_model.insert(0, filedialog.askopenfilename(
                    filetypes=[("ONNX model", "*.onnx")], parent=self) or ""),
                _focus_after(self)
            )
        ).pack(side="right", padx=4)

        pf3 = ctk.CTkFrame(self._s3_piper_frame, fg_color="transparent")
        pf3.pack(fill="x", padx=12, pady=(2, 4))
        ctk.CTkLabel(
            pf3,
            text="💡 Model tiếng Việt: vào tab 🗂 Models → PIPER TTS → Tải về",
            font=("Arial", 9), text_color=C["dim"]
        ).pack(side="left")
        ctk.CTkButton(
            pf3, text="🗂 Mở Models", width=100, height=24,
            fg_color=C["border"], hover_color=C["card"],
            command=lambda: self._show_page("🗂️ Models")
        ).pack(side="right", padx=4)
        self._s3_piper_frame.pack_forget()

        # ── Panel OMNIVOICE ───────────────────────────────────────────────────
        # ScrollableFrame (không phải CTkFrame thường) với height CỐ ĐỊNH —
        # panel này đã nhiều lần bị phình to (Server URL, API Key, Giọng,
        # Clone ref, rồi thêm panel Đa giọng theo nhân vật, Tự tăng tốc...)
        # và từng bị CẮT/CHE KHUẤT hoàn toàn dưới khung nhìn vì CTkFrame
        # thường không tự cuộn — đã từng phải dời nút "Dọn cache" ra ngoài
        # panel này để khắc phục. Lần này sửa TẬN GỐC: panel tự cuộn được,
        # nên mọi nội dung thêm sau này (bất kể dài bao nhiêu) đều LUÔN xem
        # được qua thanh cuộn riêng của nó, không cần dời nữa.
        self._s3_omni_frame = ctk.CTkScrollableFrame(
            sf, fg_color=C["card"], corner_radius=6, height=280
        )
        self._s3_omni_frame.pack(fill="x", padx=12, pady=(0, 6))
        _sec(self._s3_omni_frame, "🌐 OmniVoice — Server / Cloud")
        of1 = ctk.CTkFrame(self._s3_omni_frame, fg_color="transparent")
        of1.pack(fill="x", padx=12, pady=2)
        ctk.CTkLabel(of1, text="Server URL:", font=("Arial", 11), text_color=C["muted"], width=86).pack(side="left")
        self._s3_omni_url = ctk.CTkEntry(
            of1, placeholder_text=DEFAULT_OMNIVOICE_URL,
            fg_color=C["bg"], border_color=C["border"], font=("Consolas", 10), width=220
        )
        # QUAN TRỌNG: nạp sẵn giá trị đã lưu (self.cfg["omnivoice_url"]) vào ô này.
        # Trước đây ô luôn để trống lúc mở app (chỉ có placeholder mờ gợi ý DEFAULT
        # 8090) — khiến người dùng tưởng đang dùng đúng cổng, trong khi giá trị
        # THẬT SỰ dùng lúc chạy TTS (run_voiceover đọc thẳng self.cfg.get(
        # "omnivoice_url", ...)) có thể vẫn là URL/cổng cũ đã lưu trong
        # vmp_config.json từ lần trước, không đồng bộ với những gì hiển thị.
        _saved_omni_url = self.cfg.get("omnivoice_url", "")
        if _saved_omni_url:
            self._s3_omni_url.insert(0, _saved_omni_url)
        self._s3_omni_url.pack(side="left", padx=4)
        ctk.CTkButton(
            of1, text="🔌 Kết nối", width=90, height=28,
            fg_color=C["blue"], hover_color=C["blue_h"],
            command=self._s3_omni_connect
        ).pack(side="left", padx=6)

        of2 = ctk.CTkFrame(self._s3_omni_frame, fg_color="transparent")
        of2.pack(fill="x", padx=12, pady=2)
        ctk.CTkLabel(of2, text="API Key:", font=("Arial", 11), text_color=C["muted"], width=86).pack(side="left")
        self._s3_omni_key = ctk.CTkEntry(
            of2, show="*", placeholder_text="API key (nếu có)",
            fg_color=C["bg"], border_color=C["border"], font=("Consolas", 10), width=220
        )
        self._s3_omni_key.pack(side="left", padx=4)
        ctk.CTkButton(
            of2, text="👁", width=28, height=28,
            fg_color=C["border"], hover_color=C["card"],
            command=lambda: self._s3_omni_key.configure(
                show="" if self._s3_omni_key.cget("show") == "*" else "*")
        ).pack(side="left", padx=2)

        of3 = ctk.CTkFrame(self._s3_omni_frame, fg_color="transparent")
        of3.pack(fill="x", padx=12, pady=2)
        ctk.CTkLabel(of3, text="Giọng:", font=("Arial", 11), text_color=C["muted"], width=86).pack(side="left")
        self._s3_omni_voice = ctk.CTkComboBox(
            of3, values=[OMNIVOICE_AUTO_VOICE_LABEL] + list(OMNIVOICE_SAMPLE_VOICES), width=200,
            fg_color=C["bg"], border_color=C["border"]
        )
        self._s3_omni_voice.set(OMNIVOICE_AUTO_VOICE_LABEL)
        self._s3_omni_voice.pack(side="left", padx=4)

        of4 = ctk.CTkFrame(self._s3_omni_frame, fg_color="transparent")
        of4.pack(fill="x", padx=12, pady=2)
        ctk.CTkLabel(of4, text="Clone ref:", font=("Arial", 11), text_color=C["muted"], width=86).pack(side="left")
        self._s3_omni_ref = ctk.CTkEntry(
            of4, placeholder_text="File audio mẫu để clone giọng (tuỳ chọn)",
            fg_color=C["bg"], border_color=C["border"], font=("Consolas", 10)
        )
        self._s3_omni_ref.pack(side="left", fill="x", expand=True, padx=4)
        ctk.CTkButton(
            of4, text="📂", width=30, height=26,
            fg_color=C["pick"], hover_color=C["pick_h"],
            command=lambda: (
                self._s3_omni_ref.delete(0, "end"),
                self._s3_omni_ref.insert(0, filedialog.askopenfilename(
                    filetypes=[("Audio", "*.wav *.mp3 *.flac")], parent=self) or ""),
                _focus_after(self)
            )
        ).pack(side="right", padx=4)

        # ── Panel đa giọng theo nhân vật cho OmniVoice (tùy chọn) ───────────
        # Nằm LUÔN bên trong _s3_omni_frame (đã là CTkScrollableFrame, tự
        # cuộn được — xem ghi chú ở chỗ khai báo self._s3_omni_frame) nên
        # không cần lo tràn/che khuất như trước nữa.
        # Gợi ý rõ ràng còn nội dung bên dưới cần cuộn — khung này đã nhiều
        # lần bị phản ánh "mất khung"/"không thấy" dù đúng ra chỉ cần cuộn,
        # vì thanh cuộn của CTkScrollableFrame khá mảnh, dễ bỏ sót.
        ctk.CTkLabel(
            self._s3_omni_frame, text="▼ Cuộn xuống để xem thêm (Đa giọng theo nhân vật...)",
            font=("Arial", 9, "italic"), text_color=C["blue"]
        ).pack(anchor="w", padx=12, pady=(2, 8))

        _sec(self._s3_omni_frame, "🎭 Đa giọng theo nhân vật (tùy chọn)")
        ctk.CTkLabel(
            self._s3_omni_frame,
            text="Dòng SRT dạng \"Tên: lời thoại\" sẽ tự đổi giọng theo nhân vật.\n"
                 "Nhấn 'Detect' sau khi chọn file SRT ở trên.",
            font=("Arial", 9), text_color=C["dim"], justify="left"
        ).pack(anchor="w", padx=12, pady=(0, 4))

        # Giọng mặc định Nam/Nữ — dùng để TỰ ĐỘNG tiền-chọn khi Detect đoán
        # được giới tính từ tên (guess_gender_from_name trong
        # omnivoice_engine.py). Đoán KHÔNG chính xác 100% (nhiều tên tiếng
        # Việt dùng chung cho cả 2 giới) — luôn có thể sửa tay từng dòng ở
        # bảng bên dưới nếu đoán sai.
        of_gender = ctk.CTkFrame(self._s3_omni_frame, fg_color="transparent")
        of_gender.pack(fill="x", padx=12, pady=(0, 4))
        ctk.CTkLabel(of_gender, text="Giọng nam mặc định:", font=("Arial", 10),
                     text_color=C["muted"], width=120).pack(side="left")
        self._s3_omni_male_voice = ctk.CTkComboBox(
            of_gender, values=[OMNIVOICE_AUTO_VOICE_LABEL] + list(OMNIVOICE_SAMPLE_VOICES),
            width=160, fg_color=C["bg"], border_color=C["border"],
            command=self._s3_omni_default_voice_changed
        )
        self._s3_omni_male_voice.set(OMNIVOICE_AUTO_VOICE_LABEL)
        self._s3_omni_male_voice.pack(side="left", padx=(4, 12))

        ctk.CTkLabel(of_gender, text="Giọng nữ mặc định:", font=("Arial", 10),
                     text_color=C["muted"], width=120).pack(side="left")
        self._s3_omni_female_voice = ctk.CTkComboBox(
            of_gender, values=[OMNIVOICE_AUTO_VOICE_LABEL] + list(OMNIVOICE_SAMPLE_VOICES),
            width=160, fg_color=C["bg"], border_color=C["border"],
            command=self._s3_omni_default_voice_changed
        )
        self._s3_omni_female_voice.set(OMNIVOICE_AUTO_VOICE_LABEL)
        self._s3_omni_female_voice.pack(side="left", padx=4)

        self._s3_omni_conv_detect_btn = ctk.CTkButton(
            self._s3_omni_frame, text="🔍 Detect nhân vật từ SRT",
            height=30, fg_color=C["border"], hover_color=C["card"],
            command=self._s3_omni_conv_detect
        )
        self._s3_omni_conv_detect_btn.pack(anchor="w", padx=12, pady=(2, 6))
        self._s3_omni_conv_rows_frame = ctk.CTkScrollableFrame(
            self._s3_omni_frame, height=140, fg_color=C["bg"]
        )
        self._s3_omni_conv_rows_frame.pack(fill="x", padx=12, pady=(0, 8))
        self._s3_omni_conv_speaker_widgets: dict = {}  # {speaker: voice_combo}
        self._s3_omni_conv_speaker_gender: dict = {}   # {speaker: "male"/"female"/None} — lưu lại lúc Detect để dùng khi đổi giọng mặc định sau đó

        # ── Tự tăng tốc khớp khung thời gian (tùy chọn) ─────────────────────
        # Chỉ có tác dụng khi KHÔNG tick "Đọc nối tiếp" (sequential=False,
        # tức chế độ khớp video/phụ đề gốc) — vì sequential=True đã bỏ hẳn
        # timestamp SRT, không có "khung" nào để khớp vào.
        ctk.CTkLabel(
            self._s3_omni_frame,
            text="💡 Cần chạy OmniVoice server cục bộ hoặc dùng API cloud.",
            font=("Arial", 9), text_color=C["dim"]
        ).pack(anchor="w", padx=14, pady=(0, 8))
        # Đệm đáy trống — CTkScrollableFrame có xu hướng cắt sát/không hiện
        # trọn dòng cuối cùng khi nội dung gần chạm đúng mép height khung
        # cuộn. Thêm 1 spacer rỗng để dòng tip phía trên luôn có khoảng
        # trống an toàn bên dưới, không bị hụt chữ khi cuộn tới cuối.
        ctk.CTkLabel(self._s3_omni_frame, text="", height=24).pack()
        self._s3_omni_frame.pack_forget()

        # ── Cột phải: VOICE SETTINGS — Speed / Stability / Similarity ──────────
        # Áp dụng cho MỌI engine (không ẩn/hiện theo engine). Engine nào chưa hỗ
        # trợ stability/similarity (vd Edge, Piper, VieNeu...) sẽ tự bỏ qua các
        # giá trị này ở tầng run_voiceover() — không lỗi, chỉ đơn giản không có
        # tác dụng. Speed ở đây tách biệt với ô "Speed:" (%) ở trên — ô đó dùng
        # time-stretch khớp khung phụ đề, còn slider Speed này là voice_speed
        # gốc của chính engine (hiện chỉ ElevenLabs dùng).
        # Đặt CẠNH "Cài đặt TTS Engine" (cột 3) thay vì xếp chồng bên dưới —
        # tránh đẩy nút "Chạy Voiceover" ra khỏi màn hình khi không đủ chiều cao.
        #
        # ScrollableFrame (không phải CTkFrame thường qua _card()) — panel
        # "🎭 OmniVoice" cạnh bên đã nhiều lần bị nội dung tràn/che khuất vì
        # dùng khung thường không cuộn được, và khi dời panel "⏩ Tự tăng tốc
        # khớp khung thời gian" sang ĐÚNG CỘT NÀY để tránh lỗi đó, cột này
        # lại tự dính CÙNG một lỗi (nội dung cao hơn khung nhìn -> phần dư
        # bị cắt mất hẳn, không có cách nào cuộn tới). Sửa tận gốc bằng cách
        # luôn dùng ScrollableFrame cho MỌI card có khả năng phình to theo
        # thời gian, thay vì q_card() thường.
        vs_card = ctk.CTkScrollableFrame(
            row_top, fg_color=C["card"], corner_radius=14,
            border_width=1, border_color=C["border"], height=280
        )
        vs_card.grid(row=0, column=2, sticky="new", padx=(4, 0))
        self._s3_voice_settings_frame = vs_card
        _sec(vs_card, "🎚️ Voice Settings")

        _, self._s3_vs_speed, self._s3_vs_speed_lbl = _slider_card(
            vs_card, "Speed", from_=0.7, to=1.2, initial=1.0,
            number_of_steps=50, fmt="{:.2f}x", color=C["blue"],
        )
        _, self._s3_vs_stability, self._s3_vs_stability_lbl = _slider_card(
            vs_card, "Stability", from_=0.0, to=1.0, initial=0.5,
            number_of_steps=100, fmt="{:.0f}%", value_scale=100, color=C["purple"],
        )
        _, self._s3_vs_similarity, self._s3_vs_similarity_lbl = _slider_card(
            vs_card, "Similarity", from_=0.0, to=1.0, initial=0.75,
            number_of_steps=100, fmt="{:.0f}%", value_scale=100, color=C["green"],
        )
        ctk.CTkLabel(
            vs_card,
            text="💡 Hiện chỉ ElevenLabs áp dụng đủ 3 giá trị này.",
            font=("Arial", 9), text_color=C["dim"], justify="left", wraplength=200,
        ).pack(anchor="w", padx=12, pady=(0, 10))

        # ── Panel VBEE ────────────────────────────────────────────────────────
        self._s3_vbee_frame = ctk.CTkFrame(sf, fg_color=C["card"], corner_radius=6)
        self._s3_vbee_frame.pack(fill="x", padx=12, pady=(0, 6))
        _sec(self._s3_vbee_frame, "🇻🇳 Vbee TTS — App-Id & Token")

        vb1 = ctk.CTkFrame(self._s3_vbee_frame, fg_color="transparent")
        vb1.pack(fill="x", padx=12, pady=2)
        ctk.CTkLabel(vb1, text="App-Id:", font=("Arial", 11), text_color=C["muted"], width=70).pack(side="left")
        self._s3_vbee_appid = ctk.CTkEntry(
            vb1, placeholder_text="Lấy tại studio.vbee.vn/apps",
            fg_color=C["bg"], border_color=C["border"], font=("Consolas", 10)
        )
        self._s3_vbee_appid.insert(0, self.cfg.get("vbee_app_id", ""))
        self._s3_vbee_appid.pack(side="left", fill="x", expand=True, padx=4)

        vb2 = ctk.CTkFrame(self._s3_vbee_frame, fg_color="transparent")
        vb2.pack(fill="x", padx=12, pady=2)
        ctk.CTkLabel(vb2, text="Token:", font=("Arial", 11), text_color=C["muted"], width=70).pack(side="left")
        self._s3_vbee_token = ctk.CTkEntry(
            vb2, show="*", placeholder_text="Access Token",
            fg_color=C["bg"], border_color=C["border"], font=("Consolas", 10)
        )
        self._s3_vbee_token.insert(0, self.cfg.get("vbee_token", ""))
        self._s3_vbee_token.pack(side="left", fill="x", expand=True, padx=4)
        ctk.CTkButton(
            vb2, text="👁", width=28, height=26, fg_color=C["border"], hover_color=C["card"],
            command=lambda: self._s3_vbee_token.configure(
                show="" if self._s3_vbee_token.cget("show") == "*" else "*")
        ).pack(side="left", padx=2)

        vb3 = ctk.CTkFrame(self._s3_vbee_frame, fg_color="transparent")
        vb3.pack(fill="x", padx=12, pady=(2, 4))
        ctk.CTkLabel(vb3, text="Chế độ:", font=("Arial", 11), text_color=C["muted"], width=70).pack(side="left")
        self._s3_vbee_mode = _toggle_pills(
            vb3, ["Realtime", "Batch"], command=self._s3_vbee_on_mode,
            height=26, corner_radius=13,
        )
        self._s3_vbee_mode.set("Realtime" if self.cfg.get("vbee_mode", "realtime") == "realtime" else "Batch")
        self._s3_vbee_mode.pack(side="left", padx=4)

        self._s3_vbee_hint = ctk.CTkLabel(
            self._s3_vbee_frame,
            text="Realtime: nhanh, chỉ giọng Ngọc Huyền. Batch: chọn giọng ở ô 'Giọng/ID' phía trên "
                 "(nhiều giọng hơn), chậm hơn vì phải chờ xử lý ~vài giây/đoạn.",
            font=("Arial", 9), text_color=C["dim"], wraplength=280, justify="left"
        )
        self._s3_vbee_hint.pack(anchor="w", padx=14, pady=(0, 8))
        self._s3_vbee_frame.pack_forget()

        # ── Log / Nút chạy / Progress bar — ghim xuống ĐÁY (side="bottom"),
        # đóng gói TRƯỚC khi row_top mở rộng ra phía trên, y hệt cách làm ở
        # Bước 4. Lý do: row_top (Server Local + Cài đặt TTS Engine + Voice
        # Settings) có thể rất cao khi hiện các panel riêng của từng engine
        # (OmniVoice, Vbee, Piper...) — nếu Log/nút Chạy đóng gói theo dòng
        # chảy bình thường (side="top", sau row_top), chúng sẽ bị đẩy khuất
        # phía dưới màn hình, không bấm được, y hệt lỗi đã gặp ("không có nút
        # chạy"). Ghim side="bottom" đảm bảo 3 thứ này LUÔN có chỗ và luôn
        # hiển thị, bất kể row_top cao bao nhiêu.
        self._s3_log_box = _log_widget(tab, side="bottom")
        self._wire_log_box("s3", self._s3_log_box)
        self._s3_log(">>> Bước 3 sẵn sàng. Chọn file SRT_vi và nhấn Chạy Voiceover.")

        br = ctk.CTkFrame(tab,fg_color="transparent")
        br.pack(fill="x",padx=8,pady=4,side="bottom")
        self._s3_btn = _run_btn(br,"🎙  Chạy Voiceover — Tạo giọng AI",self._s3_run)
        self._s3_btn.pack(side="left",fill="x",expand=True,padx=(0,6))
        self._s3_stop = ctk.CTkButton(br,text="⛔",width=48,height=44, fg_color=C["red"],hover_color=C["red_h"],state="disabled", command=lambda: setattr(self,"_s3_cancel",True))
        self._s3_stop.pack(side="right")

        self._s3_bar, self._s3_pct = _progress_row(tab, side="bottom")

        # _s3_rowtop_outer.pack() SAU CÙNG — xem giải thích ở chỗ tạo row_top
        # phía trên. fill="both"+expand=True để chiếm hết chỗ còn lại VÀ cho
        # phép cuộn khi nội dung bên trong cao hơn chỗ đó.
        _s3_rowtop_outer.pack(side="top", fill="both", expand=True, padx=8, pady=(6, 0))

    # ══════════════════════════════════════════════════════════════════════
    # 📖 ĐỌC STORY — dán/tải văn bản dài, TTS đọc thành audio (mp3/wav)
    # ══════════════════════════════════════════════════════════════════════
    def _build_story_tab(self):
        tab = self._page("📖 Đọc Story")
        self._story_cancel = False
        self._story_file_path = ""

        ctk.CTkLabel(
            tab, text="Dán văn bản (truyện, kịch bản...) hoặc tải file .txt/.docx → TTS đọc thành audio.",
            font=("Arial", 12), text_color=C["muted"]
        ).pack(anchor="w", padx=10, pady=(10, 4))

        # ── Hàng ngang: khung văn bản (trái, rộng) + cài đặt (phải) ─────────
        row = ctk.CTkFrame(tab, fg_color="transparent")
        row.pack(fill="both", expand=True, padx=8, pady=(2, 0))
        row.grid_columnconfigure(0, weight=3)
        row.grid_columnconfigure(1, weight=2)
        row.grid_rowconfigure(0, weight=1)

        # -- Cột trái: textbox văn bản --
        txt_card = _card(row)
        txt_card.grid(row=0, column=0, sticky="nsew", padx=(0, 4))
        txt_hdr = ctk.CTkFrame(txt_card, fg_color="transparent")
        txt_hdr.pack(fill="x", padx=10, pady=(8, 2))
        ctk.CTkLabel(txt_hdr, text="VĂN BẢN", font=("Courier New", 11, "bold"),
                     text_color=C["accent"]).pack(side="left")
        self._story_wordcount_lbl = ctk.CTkLabel(
            txt_hdr, text="0 ký tự", font=("Consolas", 10), text_color=C["dim"])
        self._story_wordcount_lbl.pack(side="right")
        ctk.CTkButton(
            txt_hdr, text="📂 Tải file .txt/.docx", height=26, width=150,
            fg_color=C["pick"], hover_color=C["pick_h"],
            command=self._story_pick_file
        ).pack(side="right", padx=(0, 10))
        ctk.CTkButton(
            txt_hdr, text="🗑 Xoá", height=26, width=56,
            fg_color=C["border"], hover_color=C["card"],
            command=self._story_clear_text
        ).pack(side="right", padx=(0, 6))

        self._story_text = ctk.CTkTextbox(
            txt_card, font=("Arial", 12), fg_color=C["bg"],
            text_color=C["text2"], border_color=C["border"], border_width=1,
            wrap="word",
        )
        self._story_text.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self._story_text.bind("<KeyRelease>", self._story_update_wordcount)

        # -- Cột phải: cài đặt output + TTS --
        sf = _card(row)
        sf.grid(row=0, column=1, sticky="nsew", padx=(4, 0))

        _sec(sf, "📤 Đầu ra")
        self._story_outdir = ctk.StringVar()
        odf = ctk.CTkFrame(sf, fg_color=C["border"], corner_radius=6)
        odf.pack(fill="x", padx=10, pady=3)
        ctk.CTkLabel(odf, text="Thư mục:", font=("Courier New", 10, "bold"),
                     text_color=C["dim"], width=70).pack(side="left", padx=8, pady=7)
        ctk.CTkEntry(odf, textvariable=self._story_outdir,
                     placeholder_text="⚙️ Tự động (thư mục tạm) nếu để trống",
                     fg_color=C["bg"], border_color=C["border"],
                     font=("Consolas", 10)).pack(side="left", fill="x", expand=True, padx=4)
        ctk.CTkButton(
            odf, text="📂", width=36, fg_color=C["border"], hover_color=C["card"],
            command=self._story_pick_outdir
        ).pack(side="right", padx=6)

        namef = ctk.CTkFrame(sf, fg_color="transparent")
        namef.pack(fill="x", padx=10, pady=3)
        ctk.CTkLabel(namef, text="Tên file:", font=("Arial", 11), text_color=C["muted"],
                     width=70).pack(side="left")
        self._story_outname = ctk.CTkEntry(namef, fg_color=C["bg"], border_color=C["border"],
                                            font=("Consolas", 11))
        self._story_outname.insert(0, "story")
        self._story_outname.pack(side="left", fill="x", expand=True, padx=4)

        optf = ctk.CTkFrame(sf, fg_color="transparent")
        optf.pack(fill="x", padx=10, pady=(4, 2))
        self._story_wav = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(optf, text="Xuất .wav (thay vì .mp3)", variable=self._story_wav,
                         font=("Arial", 11)).pack(side="left")

        chapf = ctk.CTkFrame(sf, fg_color="transparent")
        chapf.pack(fill="x", padx=10, pady=(2, 2))
        self._story_split_chapter = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(chapf, text="Chia theo chương (mỗi chương 1 file)",
                         variable=self._story_split_chapter,
                         command=self._story_on_split_toggle,
                         font=("Arial", 11)).pack(side="left")
        ctk.CTkLabel(chapf, text="  Đoạn tối đa:", font=("Arial", 10), text_color=C["dim"]).pack(side="left")
        self._story_max_chars = ctk.CTkEntry(chapf, width=52, fg_color=C["bg"],
                                              border_color=C["border"], font=("Consolas", 10))
        self._story_max_chars.insert(0, "220")
        self._story_max_chars.pack(side="left", padx=4)
        ctk.CTkLabel(chapf, text="ký tự", font=("Arial", 10), text_color=C["dim"]).pack(side="left")

        # -- Panel ghép file (chỉ hiện khi bật "Chia theo chương") --
        self._story_merge_frame = ctk.CTkFrame(sf, fg_color="transparent")
        self._story_merge_frame.pack(fill="x", padx=10, pady=(0, 6))
        self._story_merge = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(self._story_merge_frame, text="🔗 Ghép tất cả chương thành 1 file",
                         variable=self._story_merge, font=("Arial", 11)).pack(anchor="w")
        self._story_keep_chapters = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(self._story_merge_frame, text="   Giữ lại file từng chương sau khi ghép",
                         variable=self._story_keep_chapters, font=("Arial", 10),
                         text_color=C["dim"]).pack(anchor="w", pady=(2, 0))
        self._story_merge_frame.pack_forget()  # ẩn mặc định vì split_chapter=False

        _sec(sf, "🎙 Cài đặt TTS")
        ctk.CTkLabel(
            sf, text="Dùng chung engine với Bước 3 · Voice (server/API key đã cấu hình).",
            font=("Arial", 9), text_color=C["dim"], wraplength=280, justify="left"
        ).pack(anchor="w", padx=12, pady=(0, 4))

        er = ctk.CTkFrame(sf, fg_color="transparent"); er.pack(fill="x", padx=10, pady=4)
        ctk.CTkLabel(er, text="Engine:", font=("Arial", 11), text_color=C["muted"], width=70).pack(side="left")
        self._story_engine = ctk.CTkComboBox(
            er, values=list(TTS_ENGINES.keys()), width=160,
            fg_color=C["bg"], border_color=C["border"], command=self._story_on_engine
        )
        self._story_engine.set(self.cfg.get("tts_engine", "edge"))
        self._story_engine.pack(side="left", padx=4)

        vr = ctk.CTkFrame(sf, fg_color="transparent"); vr.pack(fill="x", padx=10, pady=4)
        ctk.CTkLabel(vr, text="Giọng/ID:", font=("Arial", 11), text_color=C["muted"], width=70).pack(side="left")
        _default_eng = self.cfg.get("tts_engine", "edge")
        self._story_voice = ctk.CTkComboBox(
            vr, values=VOICES_PER_ENGINE.get(_default_eng, VOICES), width=190,
            fg_color=C["bg"], border_color=C["border"]
        )
        self._story_voice.set(self.cfg.get("voice_id", "vi-VN-HoaiMyNeural"))
        self._story_voice.pack(side="left", padx=4)

        sr = ctk.CTkFrame(sf, fg_color="transparent"); sr.pack(fill="x", padx=10, pady=4)
        ctk.CTkLabel(sr, text="Speed:", font=("Arial", 11), text_color=C["muted"], width=70).pack(side="left")
        self._story_speed = ctk.CTkComboBox(
            sr, values=["-30%", "-20%", "-10%", "+0%", "+10%", "+20%", "+30%"],
            width=100, fg_color=C["bg"], border_color=C["border"]
        )
        self._story_speed.set(self.cfg.get("voice_speed", "+0%"))
        self._story_speed.pack(side="left", padx=4)

        pr = ctk.CTkFrame(sf, fg_color="transparent"); pr.pack(fill="x", padx=10, pady=(0, 4))
        ctk.CTkButton(
            pr, text="▶ Nghe thử", height=30, width=120,
            fg_color="#3d3010", hover_color="#5a4518", text_color=C["amber"],
            command=self._story_preview
        ).pack(side="left")
        ctk.CTkLabel(
            pr, text="(đọc ~150 ký tự đầu văn bản)", font=("Arial", 9), text_color=C["dim"]
        ).pack(side="left", padx=8)

        self._story_bar, self._story_pct = _progress_row(sf)

        br = ctk.CTkFrame(sf, fg_color="transparent")
        br.pack(fill="x", padx=10, pady=(6, 4))
        self._story_btn = _run_btn(br, "📖  Đọc Story — Tạo audio", self._story_run)
        self._story_btn.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self._story_stop = ctk.CTkButton(
            br, text="⛔", width=48, height=44, fg_color=C["red"], hover_color=C["red_h"],
            state="disabled", command=lambda: setattr(self, "_story_cancel", True)
        )
        self._story_stop.pack(side="right")

        self._story_log_box = _log_widget(sf)
        self._wire_log_box("story", self._story_log_box)
        self._story_log(">>> Đọc Story sẵn sàng. Dán văn bản hoặc tải file, rồi nhấn Đọc Story.")

    def _story_update_wordcount(self, _e=None):
        n = len(self._story_text.get("1.0", "end-1c"))
        self._story_wordcount_lbl.configure(text=f"{n:,} ký tự")

    def _story_clear_text(self):
        self._story_text.delete("1.0", "end")
        self._story_file_path = ""
        self._story_update_wordcount()

    def _story_pick_file(self):
        root = self.winfo_toplevel()
        path = filedialog.askopenfilename(
            filetypes=[("Văn bản", "*.txt *.docx"), ("Text", "*.txt"), ("Word", "*.docx")],
            parent=root
        )
        _focus_after(self)
        if not path:
            return
        if load_text_from_file is None:
            messagebox.showerror("Lỗi", "Thiếu module step_story_reader.py — không đọc được file.")
            return

        def _run():
            try:
                text = load_text_from_file(path)
                def _fill():
                    self._story_text.delete("1.0", "end")
                    self._story_text.insert("1.0", text)
                    self._story_update_wordcount()
                    if not self._story_outname.get().strip():
                        self._story_outname.insert(0, os.path.splitext(os.path.basename(path))[0])
                self.after(0, _fill)
                self._story_file_path = path
                self._story_log(f"✔ Đã tải: {os.path.basename(path)}")
            except Exception as e:
                self.after(0, lambda: messagebox.showerror("Lỗi đọc file", str(e)))
                self._story_log(f"❌ {e}")
        threading.Thread(target=_run, daemon=True).start()

    def _story_pick_outdir(self):
        root = self.winfo_toplevel()
        path = filedialog.askdirectory(parent=root)
        _focus_after(self)
        if path:
            self._story_outdir.set(path)

    def _story_on_engine(self, value=""):
        eng = self._story_engine.get()
        voices = VOICES_PER_ENGINE.get(eng, VOICES)
        self._story_voice.configure(values=voices)
        if voices:
            self._story_voice.set(voices[0])

        if eng == "omnivoice":
            # Danh sách tĩnh ở trên chỉ là placeholder — tải danh sách giọng
            # THẬT từ server OmniVoice (dùng chung URL/API key đã kết nối ở
            # Bước 3), chạy nền để không treo UI.
            url = self.cfg.get("omnivoice_url", DEFAULT_OMNIVOICE_URL)
            key = self.cfg.get("omnivoice_api_key", "")
            self._story_log(f"[OmniVoice] Đang tải danh sách giọng từ {url}...")

            def _fetch():
                err = f"Không kết nối được tới {url} — server chạy chưa?"
                try:
                    from engines.omnivoice_engine import list_omnivoice_voices
                    real_voices = list_omnivoice_voices(url, key)
                except Exception as e:
                    real_voices = None
                    err = str(e)
                def _apply():
                    if self._story_engine.get() != "omnivoice":
                        return  # người dùng đã đổi engine khác trong lúc chờ
                    if real_voices:
                        self._story_voice.configure(values=real_voices)
                        self._story_voice.set(real_voices[0])
                        self._story_log(f"[OmniVoice] ✅ {len(real_voices)} giọng: {', '.join(real_voices[:8])}")
                    elif real_voices == []:
                        self._story_log("[OmniVoice] ✅ Server chạy nhưng chưa có giọng nào trong voices/.")
                    else:
                        self._story_log(
                            f"[OmniVoice] ❌ Không tải được danh sách giọng từ {url} — "
                            "kiểm tra đã bật server & kết nối ở tab Bước 3 chưa."
                        )
                self.after(0, _apply)

            threading.Thread(target=_fetch, daemon=True, name="story-omni-voices").start()

    def _story_on_split_toggle(self):
        if self._story_split_chapter.get():
            self._story_merge_frame.pack(fill="x", padx=10, pady=(0, 6))
        else:
            self._story_merge_frame.pack_forget()

    def _story_preview(self):
        eng = self._story_engine.get() if hasattr(self, "_story_engine") else "edge"
        voice = self._story_voice.get() if hasattr(self, "_story_voice") else ""
        rate = self._story_speed.get() if hasattr(self, "_story_speed") else "+0%"
        key = self.cfg.get("tts_api_key", "")

        raw = self._story_text.get("1.0", "end-1c").strip()
        sample_text = raw[:150].strip() if raw else "Đây là giọng đọc thử nghiệm cho tính năng Đọc Story."
        self._story_log(f"▶ Nghe thử [{eng}]: {voice}")

        async def _run():
            try:
                tmp = await preview_voice_async(
                    text=sample_text, engine=eng, voice=voice, rate=rate,
                    az_key=key if eng == "azure" else "",
                    az_voice=voice,
                    el_key=key if eng == "elevenlabs" else "",
                    el_voice_id=voice if eng == "elevenlabs" else "",
                    vieneu_ref=key if eng == "vieneu" else "",
                    omnivoice_url=self.cfg.get("omnivoice_url", DEFAULT_OMNIVOICE_URL) if eng == "omnivoice" else DEFAULT_OMNIVOICE_URL,
                    piper_exe=key if eng == "piper" else DEFAULT_PIPER_EXE,
                    vbee_app_id=self._s3_vbee_appid.get().strip() if eng == "vbee" and hasattr(self, "_s3_vbee_appid") else "",
                    vbee_token=self._s3_vbee_token.get().strip() if eng == "vbee" and hasattr(self, "_s3_vbee_token") else "",
                    vbee_mode=("realtime" if getattr(self, "_s3_vbee_mode", None) and self._s3_vbee_mode.get() == "Realtime" else "batch") if eng == "vbee" else "realtime",
                )
                if sys.platform == "win32":
                    os.startfile(tmp)
                else:
                    subprocess.Popen(["xdg-open", tmp])
            except Exception as e:
                self._story_log(f"⚠ Preview lỗi: {e}")
        threading.Thread(target=lambda: asyncio.run(_run()), daemon=True).start()

    def _build_tts_kwargs(self, eng: str, voice: str) -> dict:
        """Tham số riêng từng TTS engine cho các tab dùng chung cấu hình Bước 3
        (Đọc Story, Story → Video). Lấy mặc định từ self.cfg và panel Vbee ở
        Bước 3, nên không phải lặp lại panel cấu hình ở từng tab."""
        cfg = self.cfg
        vkey = cfg.get("tts_api_key", "")
        is_vbee = (eng == "vbee")
        vbee_mode_widget = getattr(self, "_s3_vbee_mode", None)
        return dict(
            az_key=vkey if eng == "azure" else "",
            az_voice=voice,
            el_key=vkey if eng == "elevenlabs" else "",
            el_voice_id=voice,
            omnivoice_url=cfg.get("omnivoice_url", DEFAULT_OMNIVOICE_URL) if eng == "omnivoice" else DEFAULT_OMNIVOICE_URL,
            api_key=cfg.get("omnivoice_api_key", "") if eng == "omnivoice" else "",
            piper_exe=vkey if eng == "piper" else DEFAULT_PIPER_EXE,
            vbee_app_id=self._s3_vbee_appid.get().strip() if is_vbee and hasattr(self, "_s3_vbee_appid") else "",
            vbee_token=self._s3_vbee_token.get().strip() if is_vbee and hasattr(self, "_s3_vbee_token") else "",
            vbee_mode=("realtime" if vbee_mode_widget and vbee_mode_widget.get() == "Realtime" else "batch") if is_vbee else "realtime",
        )

    def _story_run(self):
        if run_story_reader is None:
            messagebox.showerror("Lỗi", "Thiếu module step_story_reader.py.")
            return
        text = self._story_text.get("1.0", "end-1c").strip()
        if not text:
            messagebox.showwarning("Thiếu", "Dán văn bản hoặc tải file trước!")
            return

        eng = self._story_engine.get() if hasattr(self, "_story_engine") else "edge"
        voice = self._story_voice.get() if hasattr(self, "_story_voice") else ""
        rate = self._story_speed.get() if hasattr(self, "_story_speed") else "+0%"
        outdir = self._story_outdir.get().strip()
        outname = self._story_outname.get().strip() or "story"
        split_chapter = self._story_split_chapter.get()
        merge_output = self._story_merge.get() if hasattr(self, "_story_merge") else False
        keep_chapters = self._story_keep_chapters.get() if hasattr(self, "_story_keep_chapters") else True
        prefer_wav = self._story_wav.get()
        try:
            max_chars = int(self._story_max_chars.get().strip() or "220")
        except ValueError:
            max_chars = 220

        # ── Tham số riêng từng engine — lấy mặc định từ cfg đã cấu hình ở
        # Bước 3 · Voice, để không phải lặp lại toàn bộ panel cấu hình. ──────
        engine_kwargs = self._build_tts_kwargs(eng, voice)

        self._story_cancel = False
        self._story_btn.configure(state="disabled")
        self._story_stop.configure(state="normal")
        self._story_bar.set(0); self._story_pct.configure(text="0%")

        def _run():
            try:
                outputs = run_story_reader(
                    text=text,
                    output_dir=outdir,
                    output_name=outname,
                    engine=eng,
                    voice=voice,
                    rate=rate,
                    split_by_chapter=split_chapter,
                    max_chars_per_seg=max_chars,
                    prefer_wav=prefer_wav,
                    merge_output=merge_output,
                    keep_chapter_files=keep_chapters,
                    ffmpeg_path=self.cfg.get("ffmpeg_path", "ffmpeg"),
                    log_fn=self._story_log,
                    cancel_fn=lambda: self._story_cancel,
                    progress_fn=lambda p: (
                        self.after(0, lambda: self._story_bar.set(p)),
                        self.after(0, lambda p2=p: self._story_pct.configure(text=f"{p2:.0%}")),
                    ),
                    **engine_kwargs,
                )
                if outputs:
                    msg = "\n".join(outputs) if len(outputs) <= 5 else f"{len(outputs)} file → {outdir or '(thư mục tạm)'}"
                    self.after(0, lambda: messagebox.showinfo("Đọc Story", f"✅ Xong!\n\n{msg}"))
                else:
                    self.after(0, lambda: messagebox.showwarning("Đọc Story", "Không tạo được audio nào."))
            except Exception as e:
                self._story_log(f"❌ {e}")
                self.after(0, lambda err=str(e): messagebox.showerror("Lỗi", err))
            finally:
                self.after(0, lambda: self._story_btn.configure(state="normal"))
                self.after(0, lambda: self._story_stop.configure(state="disabled"))
        threading.Thread(target=_run, daemon=True).start()

    def _build_render_timeline_tab(self):
        tab = self._page("🎬 Bước 4 · Render & Timeline")
        self._s4_video  = ctk.StringVar()
        self._s4_srt    = ctk.StringVar()
        self._s4_audio  = ctk.StringVar()
        self._s4_logo   = ctk.StringVar(value=self.cfg.get("logo_path", ""))
        self._s4_output = ctk.StringVar()
        self._s4_cancel = False
        self._tl_preview_clip = None
        self._tl_frame_cache_key = None   # (video_path, timestamp làm tròn) đã trích
        self._tl_frame_img = None          # ảnh PIL gốc đã trích (để resize lại khi cần)
        self._tl_frame_photo = None        # PhotoImage đang hiển thị - PHẢI giữ ref, không thì bị GC mất ảnh
        self._tl_frame_busy = False        # true khi đang trích khung hình nền, tránh chồng lệnh

        # ── Kéo thả tự do (Giai đoạn 3): vị trí % (0-100) của phụ đề & logo
        # trên khung preview, lưu độc lập với alignment/logo_position preset.
        self._tl_sub_pos = {
            "x": float(self.cfg.get("sub_pos_x_pct", 50.0)),
            "y": float(self.cfg.get("sub_pos_y_pct", 92.0)),
        }
        self._tl_logo_pos_free = {
            "x": float(self.cfg.get("logo_pos_x_pct", 50.0)),
            "y": float(self.cfg.get("logo_pos_y_pct", 90.0)),
        }
        self._tl_drag_target = None   # None | "sub" | "logo" — đang kéo cái gì
        self._tl_sub_bbox  = None     # bbox (x0,y0,x1,y1) của text lần vẽ gần nhất, để hit-test
        self._tl_logo_bbox = None     # bbox placeholder logo lần vẽ gần nhất, để hit-test
        self._s4_last_output = ""          # đường dẫn video vừa render xong (để nút Play mở)

        # (đã bỏ dòng mô tả đầu trang để dành chiều cao cho Preview/Timeline —
        #  hướng dẫn thao tác nằm ở tooltip + thanh công cụ Timeline)

        # ── Bố cục 4 vùng kiểu CapCut ────────────────────────────────────────
        #   upper (trên): [Media | Preview | Cài đặt]     lower (dưới): Timeline
        main = ctk.CTkFrame(tab, fg_color="transparent")
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(0, weight=5, minsize=340)   # Preview/Media/Properties: ăn gần hết phần dư
        main.grid_rowconfigure(1, weight=1, minsize=170)   # Timeline gọn (3 track thấp)
        upper = ctk.CTkFrame(main, fg_color="transparent")
        upper.grid(row=0, column=0, sticky="nsew")
        lower = ctk.CTkFrame(main, fg_color="transparent")
        lower.grid(row=1, column=0, sticky="nsew", pady=(6, 0))

        self._tl_main = main
        self._tl_upper = upper
        self._tl_lower = lower
        self._media_panel_visible = True
        self._settings_panel_visible = True
        self._cinema_mode = False
        self._popout_win = None
        self._popout_canvas = None
        self._popout_stage = None
        self._popout_stage_area = None
        self._popout_sub_bbox = None
        self._popout_logo_bbox = None
        self._popout_frame_photo = None
        self._popout_logo_photo = None
        self._popout_drag_target = None

        # ── Vùng 1: Media — 1 nút "＋ Nhập" cho mọi nguồn, file hiện dạng lưới thẻ
        #    (kiểu CapCut). Kéo thanh dọc giữa Media và Preview để mở rộng/thu hẹp.
        media_card = _card(upper, corner_radius=8,
                           width=int(self.cfg.get("media_panel_w", 300)))
        media_card.pack(side="left", fill="y")
        media_card.pack_propagate(False)
        self._tl_media_card = media_card
        _sec(media_card, "📁 MEDIA")

        # Ô Output đóng gói TRƯỚC (side=bottom) để luôn có chỗ; lưới Media chiếm phần còn lại.
        out_wrap = ctk.CTkFrame(media_card, fg_color="transparent")
        out_wrap.pack(side="bottom", fill="x", padx=6, pady=(0, 6))
        out_wrap.columnconfigure(0, weight=1)
        _mini_file_row(out_wrap, "💾", self._s4_output, [("MP4", "*.mp4")],
                       row=0, col=0, save_mode=True,
                       placeholder="Output (tự động nếu để trống)")
        self._s4_play_btn = ctk.CTkButton(
            out_wrap, text="▶", width=34, height=34, corner_radius=8,
            fg_color="#3d3010", hover_color="#5a4518", text_color=C["amber"],
            state="disabled", command=self._s4_play_output,
        )
        self._s4_play_btn.grid(row=0, column=1, padx=(2, 3))
        self._s4_output.trace_add("write", lambda *_a: self._s4_update_play_state())

        self._media = MediaPanel(media_card, colors=C,
                                 on_activate=self._media_activate,
                                 on_remove=self._media_remove,
                                 probe_fn=self._media_probe)
        self._media.pack(fill="both", expand=True, padx=6, pady=(0, 4))
        self._scrollable_canvases.append(self._media.scroll_canvas)
        # Biến nguồn đổi từ nơi khác (vd gửi từ Bước 3 sang) -> thẻ tương ứng tự sáng viền
        for _k, _a in (("video", "_s4_video"), ("audio", "_s4_audio"),
                       ("sub", "_s4_srt"), ("logo", "_s4_logo")):
            getattr(self, _a).trace_add(
                "write", lambda *_x, k=_k, a=_a: self._media.set_active(k, getattr(self, a).get()))

        # Thanh kéo ngang (sash) giữa Media và Preview
        sash = tk.Frame(upper, width=10, bg=C["panel"], cursor="sb_h_double_arrow")
        sash.pack(side="left", fill="y")
        self._tl_media_sash = sash
        tk.Frame(sash, width=2, bg=C["border"]).place(relx=0.5, rely=0.5, relheight=0.5, anchor="center")
        _sx = {"x0": 0, "w0": 0}
        def _sash_press(e):
            _sx["x0"], _sx["w0"] = e.x_root, media_card.winfo_width()
        def _sash_drag(e):
            # chừa tối thiểu 340px cho cột Properties + 200px cho Preview
            max_w = max(260, upper.winfo_width() - 340 - 10 - 200)
            media_card.configure(width=int(max(230, min(max_w, _sx["w0"] + e.x_root - _sx["x0"]))))
        def _sash_release(_e):
            self.cfg["media_panel_w"] = media_card.winfo_width()
            try:
                save_config(self.cfg)
            except Exception:
                pass
        sash.bind("<ButtonPress-1>", _sash_press)
        sash.bind("<B1-Motion>", _sash_drag)
        sash.bind("<ButtonRelease-1>", _sash_release)

        # ── Khu vực chính (main đã tạo ở trên) ───────────────────────────────

        # Đóng gói Log box / Run button / Progress bar TRƯỚC (side="bottom"),
        # để chúng LUÔN được dành chỗ trước — Timeline (main, expand=True) chỉ
        # chiếm phần còn lại, không bao giờ đẩy các nút quan trọng ra ngoài
        # cửa sổ dù nội dung Timeline có cao đến đâu.
        # LOG mặc định GẬP (24px) để dành chiều cao cho Preview/Timeline; bấm "▸ LOG" để mở.
        # Dòng log mới nhất vẫn hiện ở pill trạng thái trên thanh top.
        log_wrap = ctk.CTkFrame(tab, height=24, fg_color="transparent")
        log_wrap.pack(fill="x", padx=8, pady=(2, 4), side="bottom")
        log_wrap.pack_propagate(False)
        hdr = ctk.CTkFrame(log_wrap, fg_color="transparent"); hdr.pack(fill="x")
        self._s4_log_box = ctk.CTkTextbox(log_wrap, font=("Consolas", 10), fg_color=C["bg"],
                                            text_color=C["text2"], border_color=C["border"], border_width=1)
        _log_open = {"v": False}
        def _toggle_log():
            if _log_open["v"]:
                self._s4_log_box.pack_forget()
                log_wrap.configure(height=24)
                _log_tg.configure(text="▸ LOG")
            else:
                log_wrap.configure(height=130)
                self._s4_log_box.pack(fill="both", expand=True, pady=(2, 0))
                _log_tg.configure(text="▾ LOG")
                self._s4_log_box.see("end")
            _log_open["v"] = not _log_open["v"]
        _log_tg = ctk.CTkButton(hdr, text="▸ LOG", width=60, height=20, fg_color="transparent",
                                hover_color=C["card"], text_color=C["dim"],
                                font=("Courier New", 10, "bold"), command=_toggle_log)
        _log_tg.pack(side="left")
        ctk.CTkButton(hdr, text="xoá", width=38, height=20, fg_color=C["border"], hover_color=C["card"],
                      font=("Arial", 10), command=lambda: self._s4_log_box.delete("1.0", "end")).pack(side="right")
        self._wire_log_box("s4", self._s4_log_box)
        self._tl_log = self._s4_log  # gộp chung log Timeline vào cùng box với Render

        # (Nút Render / Dừng / thanh tiến độ đã gộp vào nút ⬆ Xuất trên top bar;
        #  nút ▶ Play output nằm cạnh ô Output trong khung Media.)

        self._s4_log(">>> Sẵn sàng. Chọn Video/SRT/Voice ở trên — Timeline tự đồng bộ. Kéo thả clip để chỉnh timestamp.")

        main.pack(fill="both", expand=True, padx=8, pady=4)
        self._s4_update_play_state()

        left = ctk.CTkFrame(upper, fg_color="transparent")
        left.pack(side="left", fill="both", expand=True)
        self._tl_left_panel = left

        right = ctk.CTkFrame(lower, fg_color="transparent")
        right.pack(fill="both", expand=True)

        # ── Preview + Cài đặt: đặt CẠNH NHAU (preview trái, khung Subtitle/Logo/... phải) ──
        top_row = ctk.CTkFrame(left, fg_color="transparent")
        top_row.pack(fill="both", expand=True)
        self._tl_top_row = top_row

        # ── Preview panel ─────────────────────────────────────────────────────
        center = ctk.CTkFrame(top_row, fg_color="transparent")
        center.pack(side="left", fill="both", expand=True)
        self._tl_center = center

        # Khung preview LỚN (co theo chiều cao còn trống, giữ tỉ lệ 9:16):
        #   - có VLC: phát video thật + seek; nút "📍 Chỉnh vị trí / kiểu chữ" tạm dừng
        #     và hiện canvas để kéo thả phụ đề/logo (VLC không vẽ đè canvas được).
        #   - không có VLC: luôn ở chế độ canvas (như bản cũ nhưng to hơn).
        prev_card = ctk.CTkFrame(center, fg_color=C["card"], corner_radius=6)
        prev_card.pack(fill="both", expand=True, padx=(0, 6))
        self._tl_prev_card = prev_card

        # Header bar của Xem trước: tiêu đề + nhóm nút mở rộng khung nhìn & rạp phim
        prev_hdr = ctk.CTkFrame(prev_card, fg_color="transparent")
        prev_hdr.pack(fill="x", padx=8, pady=(6, 2))

        prev_hdr_left = ctk.CTkFrame(prev_hdr, fg_color="transparent")
        prev_hdr_left.pack(side="left", fill="x", expand=True)
        lbl_prev_title = ctk.CTkLabel(
            prev_hdr_left, text="👁 XEM TRƯỚC", font=("Arial", 11, "bold"), text_color=C["accent"]
        )
        lbl_prev_title.pack(side="left", padx=(0, 6))
        self._tl_preview_info = ctk.CTkLabel(
            prev_hdr_left, text="(click clip / playhead)",
            font=("Arial", 9), text_color=C["dim"], anchor="w"
        )
        self._tl_preview_info.pack(side="left", fill="x", expand=True)

        prev_hdr_tools = ctk.CTkFrame(prev_hdr, fg_color="transparent")
        prev_hdr_tools.pack(side="right")

        self._btn_toggle_media = ctk.CTkButton(
            prev_hdr_tools, text="◀ Ẩn Media", width=74, height=24, corner_radius=6,
            fg_color=C["card2"], hover_color=C["border"], text_color=C["text2"],
            font=("Arial", 10), command=self._toggle_media_panel
        )
        self._btn_toggle_media.pack(side="left", padx=2)

        self._btn_cinema = ctk.CTkButton(
            prev_hdr_tools, text="🎬 Rạp phim", width=78, height=24, corner_radius=6,
            fg_color=C["card2"], hover_color=C["border"], text_color=C["text"],
            font=("Arial", 10, "bold"), command=self._toggle_cinema_mode
        )
        self._btn_cinema.pack(side="left", padx=2)

        self._btn_toggle_settings = ctk.CTkButton(
            prev_hdr_tools, text="Ẩn Cài đặt ▶", width=78, height=24, corner_radius=6,
            fg_color=C["card2"], hover_color=C["border"], text_color=C["text2"],
            font=("Arial", 10), command=self._toggle_settings_panel
        )
        self._btn_toggle_settings.pack(side="left", padx=2)

        self._btn_popout_prev = ctk.CTkButton(
            prev_hdr_tools, text="⛶ Cửa sổ lớn", width=84, height=24, corner_radius=6,
            fg_color="#184a45", hover_color="#21645e", text_color=C["accent"],
            font=("Arial", 10, "bold"), command=self._open_popout_preview
        )
        self._btn_popout_prev.pack(side="left", padx=(2, 0))

        self._tl_panel = LivePreviewPanel(
            prev_card, colors=C,
            on_time=self._tl_on_play_time,
            on_mode=self._tl_on_preview_mode,
            on_resize=self._tl_redraw_canvas,
            on_log=lambda m: self._s4_log(m),
            on_aspect=self._tl_on_aspect,
            on_popout=self._open_popout_preview,
            aspect=self.cfg.get("preview_aspect", "9:16"),
        )
        self._tl_panel.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self._tl_preview_cv = self._tl_panel.canvas
        self._tl_preview_cv.bind("<ButtonPress-1>", self._tl_drag_start)
        self._tl_preview_cv.bind("<B1-Motion>",     self._tl_drag_move)
        self._tl_preview_cv.bind("<ButtonRelease-1>", self._tl_drag_end)
        self._tl_preview_cv.bind("<Motion>",        self._tl_canvas_motion)

        # ── Cài đặt Subtitle/Logo (nằm dưới Preview) ─────────────────────────────
        # Dùng khung cuộn thủ công (_make_scrollable_frame) — sửa lỗi cũ: trước
        # đây cố tình dùng frame thường (không cuộn được) để né bug
        # CTkScrollableFrame khi build lúc trang đang ẩn, nhưng hệ quả là phần
        # nội dung dài hơn khung hiển thị (vd Font/Cỡ chữ nếu màn hình thấp)
        # bị cắt và không kéo xuống được. _make_scrollable_frame tự refresh lại
        # ở _show_page mỗi lần chuyển trang nên không còn bị lỗi này nữa.
        settings_scroll_outer, settings_scroll = _make_scrollable_frame(top_row)
        # Vùng 3: Properties — cột phải rộng cố định, luôn được dành chỗ trước vùng Preview
        settings_scroll_outer.configure(width=340)
        settings_scroll_outer.pack_propagate(False)
        settings_scroll_outer.pack(side="right", fill="y", before=center)
        self._tl_settings_outer = settings_scroll_outer
        self._scrollable_canvases.append(settings_scroll_outer._vmp_scroll_canvas)

        ss = _card(settings_scroll); ss.pack(fill="x", pady=(0, 6))
        _sec(ss, "📝 SUBTITLE")

        # Nút Tạo Phụ Đề Tự Động (Auto Captions & Kịch Bản)
        ctk.CTkButton(
            ss, text="✨ TẠO PHỤ ĐỀ CAPCUT (AI & KỊCH BẢN)", height=32, corner_radius=8,
            fg_color="#0e443e", hover_color="#14665d", text_color=C["accent"],
            font=("Arial", 11, "bold"), border_width=1, border_color="#1a6b60",
            command=self._open_auto_sub_dialog,
        ).pack(fill="x", padx=10, pady=(4, 6))

        # ── Preset CapCut Style 1-Click ──────────────────────────────────────
        r_preset = ctk.CTkFrame(ss, fg_color="transparent"); r_preset.pack(fill="x", padx=10, pady=(2, 4))
        ctk.CTkLabel(r_preset, text="Mẫu CapCut:", font=("Arial", 10, "bold"), text_color=C["accent"]).pack(side="left")
        self._s4_preset = ctk.CTkComboBox(
            r_preset, values=list(CAPCUT_SUBTITLE_PRESETS.keys()), width=160, height=26,
            fg_color=C["bg"], border_color=C["border"], text_color=C["text"],
            command=self._s4_apply_preset
        )
        self._s4_preset.set("Tùy chỉnh")
        self._s4_preset.pack(side="right", fill="x", expand=True, padx=(8, 0))

        r1 = ctk.CTkFrame(ss, fg_color="transparent"); r1.pack(fill="x", padx=10, pady=3)
        ctk.CTkLabel(r1, text="Font:", font=("Arial", 10), text_color=C["muted"]).pack(side="left")
        self._s4_font = ctk.CTkComboBox(
            r1, values=FONTS, width=110, height=26,
            fg_color=C["bg"], border_color=C["border"],
            command=lambda *_: self._tl_render_preview()
        )
        self._s4_font.set(self.cfg.get("font_name", "Cordelia"))
        self._s4_font.pack(side="right")

        r1b = ctk.CTkFrame(ss, fg_color="transparent"); r1b.pack(fill="x", padx=10, pady=3)
        ctk.CTkLabel(r1b, text="Cỡ:", font=("Arial", 10), text_color=C["muted"]).pack(side="left")
        sz_f = ctk.CTkFrame(r1b, fg_color="transparent"); sz_f.pack(side="right")
        ctk.CTkButton(sz_f, text="−", width=24, height=24, fg_color=C["border"], hover_color=C["card"],
                      command=lambda: self._adj_s4_size(-1)).pack(side="left")
        self._s4_size_var = ctk.StringVar(value=self.cfg.get("font_size", "28"))
        self._s4_size_ent = ctk.CTkEntry(
            sz_f, width=40, height=24, textvariable=self._s4_size_var,
            fg_color=C["bg"], border_color=C["border"], font=("Consolas", 11), justify="center"
        )
        self._s4_size_ent.pack(side="left", padx=2)
        self._s4_size_ent.bind("<KeyRelease>", lambda e: self._tl_render_preview())
        ctk.CTkButton(sz_f, text="+", width=24, height=24, fg_color=C["border"], hover_color=C["card"],
                      command=lambda: self._adj_s4_size(1)).pack(side="left")

        r2 = ctk.CTkFrame(ss, fg_color="transparent"); r2.pack(fill="x", padx=10, pady=3)
        self._s4_pc = ctk.StringVar(value=ass_to_hex(self.cfg.get("primary_color", "&H00FFFFFF")))
        self._s4_oc = ctk.StringVar(value=ass_to_hex(self.cfg.get("outline_color", "&H00000000")))
        for label, var, attr in [("Chữ:", self._s4_pc, "_s4_pc_btn"), ("Viền:", self._s4_oc, "_s4_oc_btn")]:
            ctk.CTkLabel(r2, text=label, font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(0, 3))
            btn = ctk.CTkButton(r2, text="", width=26, height=22, fg_color=var.get())
            btn.pack(side="left", padx=(0, 10))
            _v, _b = var, btn
            btn.configure(command=lambda v=_v, b=_b: self._pick_any_color(v, b))
            setattr(self, attr, btn)
        self._s4_bold = ctk.CTkCheckBox(r2, text="Bold", fg_color=C["blue"], width=16,
                                          command=lambda: self._tl_render_preview())
        if self.cfg.get("bold", True): self._s4_bold.select()
        self._s4_bold.pack(side="left", padx=4)

        r3 = ctk.CTkFrame(ss, fg_color="transparent"); r3.pack(fill="x", padx=10, pady=3)
        ctk.CTkLabel(r3, text="Cách đáy:", font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(0, 3))
        self._s4_margin = ctk.CTkEntry(r3, width=44, fg_color=C["bg"], border_color=C["border"],
                                         font=("Consolas", 10), height=24)
        self._s4_margin.insert(0, self.cfg.get("margin_v", "80"))
        self._s4_margin.pack(side="left", padx=(0, 8))
        ctk.CTkLabel(r3, text="Shadow:", font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(0, 3))
        self._s4_shadow = ctk.CTkEntry(r3, width=36, fg_color=C["bg"], border_color=C["border"],
                                         font=("Consolas", 10), height=24)
        self._s4_shadow.insert(0, self.cfg.get("shadow", "2"))
        self._s4_shadow.pack(side="left")

        r4 = ctk.CTkFrame(ss, fg_color="transparent"); r4.pack(fill="x", padx=10, pady=(3, 8))
        ctk.CTkLabel(r4, text="Vị trí:", font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(0, 3))
        self._s4_align = ctk.CTkComboBox(
            r4, values=["2·Giữa-dưới", "8·Giữa-trên", "1·Trái-dưới", "3·Phải-dưới", "5·Tự do (kéo thả)"],
            width=140, height=24, fg_color=C["bg"], border_color=C["border"],
            command=lambda *_: self._tl_render_preview()
        )
        self._s4_align.set(
            "5·Tự do (kéo thả)" if self.cfg.get("sub_free_pos") else "2·Giữa-dưới"
        )
        self._s4_align.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(
            ss, text="💡 Chọn \"Tự do (kéo thả)\" rồi kéo trực tiếp chữ phụ đề trên khung xem trước phía trên.",
            font=("Arial", 9), text_color=C["dim"], justify="left", wraplength=280
        ).pack(anchor="w", padx=10, pady=(0, 6))

        # ── Karaoke (tô màu từng từ theo đúng lúc audio đọc tới) ─────────────────
        kr_sep = ctk.CTkFrame(ss, fg_color=C["border"], height=1); kr_sep.pack(fill="x", padx=10, pady=(2, 6))
        kr1 = ctk.CTkFrame(ss, fg_color="transparent"); kr1.pack(fill="x", padx=10, pady=(0, 3))
        self._s4_karaoke = ctk.CTkCheckBox(
            kr1, text="🎤 Karaoke (tô màu từng từ theo giọng đọc)",
            fg_color=C["blue"], font=("Arial", 10),
            command=lambda: self._s4_karaoke_toggle()
        )
        self._s4_karaoke.pack(side="left")
        self._s4_karaoke_row2 = ctk.CTkFrame(ss, fg_color="transparent")
        ctk.CTkLabel(self._s4_karaoke_row2, text="Màu đã đọc:", font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(0, 3))
        self._s4_karaoke_color = ctk.StringVar(value="#FFD700")
        self._s4_karaoke_color_btn = ctk.CTkButton(
            self._s4_karaoke_row2, text="", width=26, height=22, fg_color="#FFD700",
            command=lambda: self._pick_any_color(self._s4_karaoke_color, self._s4_karaoke_color_btn)
        )
        self._s4_karaoke_color_btn.pack(side="left", padx=(0, 14))
        ctk.CTkLabel(self._s4_karaoke_row2, text="Model:", font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(0, 3))
        self._s4_karaoke_model = ctk.CTkComboBox(
            self._s4_karaoke_row2, values=["tiny", "base", "small", "medium"],
            width=90, height=24, fg_color=C["bg"], border_color=C["border"]
        )
        self._s4_karaoke_model.set("base")
        self._s4_karaoke_model.pack(side="left")
        ctk.CTkLabel(
            ss, text="💡 Chạy Whisper lần 2 trên audio giọng đọc để lấy đúng thời điểm từng từ "
                      "— cộng thêm ~10-30s xử lý mỗi video. Cần có SRT + Voiceover.",
            font=("Arial", 9), text_color=C["dim"], justify="left", wraplength=280
        ).pack(anchor="w", padx=10, pady=(4, 6))

        # ── Nền cho chữ (hộp màu phía sau phụ đề, kiểu caption CapCut/TikTok) ────
        bb_sep = ctk.CTkFrame(ss, fg_color=C["border"], height=1); bb_sep.pack(fill="x", padx=10, pady=(2, 6))
        bb1 = ctk.CTkFrame(ss, fg_color="transparent"); bb1.pack(fill="x", padx=10, pady=(0, 3))
        self._s4_bgbox = ctk.CTkCheckBox(
            bb1, text="🎨 Nền cho chữ (hộp màu phía sau phụ đề)",
            fg_color=C["blue"], font=("Arial", 10),
            command=lambda: self._s4_bgbox_toggle()
        )
        if self.cfg.get("sub_bg_box", False): self._s4_bgbox.select()
        self._s4_bgbox.pack(side="left")

        self._s4_bgbox_row2 = ctk.CTkFrame(ss, fg_color="transparent")
        bb2 = ctk.CTkFrame(self._s4_bgbox_row2, fg_color="transparent"); bb2.pack(fill="x", pady=(0, 3))
        ctk.CTkLabel(bb2, text="Màu nền:", font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(0, 3))
        self._s4_bgbox_color = ctk.StringVar(value="#" + self.cfg.get("sub_bg_color", "000000").lstrip("#"))
        self._s4_bgbox_color_btn = ctk.CTkButton(
            bb2, text="", width=26, height=22, fg_color=self._s4_bgbox_color.get(),
            command=lambda: self._pick_any_color(self._s4_bgbox_color, self._s4_bgbox_color_btn)
        )
        self._s4_bgbox_color_btn.pack(side="left", padx=(0, 14))
        ctk.CTkLabel(bb2, text="Cách đáy:", font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(0, 3))
        self._s4_bgbox_margin = ctk.CTkEntry(bb2, width=44, fg_color=C["bg"], border_color=C["border"],
                                               font=("Consolas", 10), height=24)
        self._s4_bgbox_margin.insert(0, self.cfg.get("sub_bg_margin_v", "40"))
        self._s4_bgbox_margin.pack(side="left")
        self._s4_bgbox_margin.bind("<KeyRelease>", lambda e: self._tl_render_preview())
        _bb_op_wrap = ctk.CTkFrame(self._s4_bgbox_row2, fg_color="transparent"); _bb_op_wrap.pack(fill="x", pady=(3, 6))
        _, self._s4_bgbox_opacity_sl, self._s4_bgbox_opacity_lbl = _slider_card(
            _bb_op_wrap, "Độ trong suốt nền", 0.0, 1.0,
            float(self.cfg.get("sub_bg_opacity", 0.5)),
            number_of_steps=20, fmt="{:.0%}", color=C["blue"],
            on_change=lambda v: self._tl_render_preview(),
        )
        # Chỉ pack trực tiếp theo trạng thái ban đầu — KHÔNG gọi _s4_bgbox_toggle()
        # ở đây, vì hàm đó trigger _tl_render_preview() và lúc này self._s4_bg
        # (ô "Nền hex" ở card LOGO & NỀN) CHƯA được tạo (card đó build sau card
        # này) → AttributeError: '_tkinter.tkapp' object has no attribute '_s4_bg'.
        if self.cfg.get("sub_bg_box", False):
            self._s4_bgbox_row2.pack(fill="x", padx=10, pady=(0, 6))

        # ── Công cụ Phụ đề Thông minh (Smart Caption Tools) ─────────────────
        tool_sep = ctk.CTkFrame(ss, fg_color=C["border"], height=1); tool_sep.pack(fill="x", padx=10, pady=(6, 6))
        ctk.CTkLabel(ss, text="⚡ CÔNG CỤ TỰ ĐỘNG", font=("Arial", 9, "bold"), text_color=C["dim"]).pack(anchor="w", padx=10, pady=(0, 3))
        tool_f = ctk.CTkFrame(ss, fg_color="transparent"); tool_f.pack(fill="x", padx=10, pady=(0, 8))
        ctk.CTkButton(
            tool_f, text="✂️ Ngắt ngắn (2-4 từ)", height=26, corner_radius=6,
            fg_color="#182c28", hover_color="#224843", text_color=C["accent"],
            font=("Arial", 10, "bold"), border_width=1, border_color="#1d5c54",
            command=self._s4_split_short_captions
        ).pack(side="left", fill="x", expand=True, padx=(0, 4))
        ctk.CTkButton(
            tool_f, text="✨ Chèn Emoji", height=26, corner_radius=6,
            fg_color="#2d2218", hover_color="#45321f", text_color="#f59e0b",
            font=("Arial", 10, "bold"), border_width=1, border_color="#634416",
            command=self._s4_add_auto_emojis
        ).pack(side="left", fill="x", expand=True)

        ls = _card(settings_scroll); ls.pack(fill="x", pady=(0, 6))
        _sec(ls, "🖼 KHUNG HÌNH, LOGO & NỀN")

        # ── 1. Bố cục & Phóng to video (Fit / Fill / Zoom / Pan) ─────────────
        vf_hdr = ctk.CTkFrame(ls, fg_color="transparent"); vf_hdr.pack(fill="x", padx=10, pady=(2, 2))
        ctk.CTkLabel(vf_hdr, text="Khung hình video:", font=("Arial", 10, "bold"), text_color=C["accent"]).pack(side="left")

        def _reset_video_transform():
            self._s4_video_fit.set("🔲 Vừa khung (Fit)")
            self._s4_video_zoom_sl.set(1.0)
            self._s4_video_zoom_lbl.configure(text="1.00x")
            self._s4_video_pan_x_sl.set(50.0)
            self._s4_video_pan_x_lbl.configure(text="50%")
            self._s4_video_pan_y_sl.set(50.0)
            self._s4_video_pan_y_lbl.configure(text="50%")
            self.cfg["video_fit_mode"] = "fit"
            self.cfg["video_zoom"] = 1.0
            self.cfg["video_pan_x"] = 50.0
            self.cfg["video_pan_y"] = 50.0
            try: save_config(self.cfg)
            except Exception: pass
            self._tl_redraw_canvas()

        ctk.CTkButton(
            vf_hdr, text="↺ Đặt lại", width=55, height=20, fg_color=C["border"],
            hover_color=C["card"], font=("Arial", 9), command=_reset_video_transform
        ).pack(side="right")

        vf_mode_wrap = ctk.CTkFrame(ls, fg_color="transparent"); vf_mode_wrap.pack(fill="x", padx=10, pady=(0, 4))
        cur_fit = self.cfg.get("video_fit_mode", "fit")
        init_fit_str = "🔳 Lấp đầy (Fill 9:16)" if cur_fit == "fill" else "🔲 Vừa khung (Fit)"
        self._s4_video_fit = ctk.CTkSegmentedButton(
            vf_mode_wrap, values=["🔲 Vừa khung (Fit)", "🔳 Lấp đầy (Fill 9:16)"],
            selected_color=C["accent"], height=26, font=("Arial", 10, "bold"),
            command=lambda v: (self._on_video_layout_change(), self._tl_redraw_canvas())
        )
        self._s4_video_fit.set(init_fit_str)
        self._s4_video_fit.pack(fill="x")

        _vzoom_wrap = ctk.CTkFrame(ls, fg_color="transparent"); _vzoom_wrap.pack(fill="x", padx=10, pady=(1, 2))
        _, self._s4_video_zoom_sl, self._s4_video_zoom_lbl = _slider_card(
            _vzoom_wrap, "🔍 Phóng to video (Zoom)", 1.0, 3.0,
            float(self.cfg.get("video_zoom", 1.0)),
            number_of_steps=40, fmt="{:.2f}x", color=C["accent"],
            on_change=lambda v: (self._on_video_layout_change(), self._tl_redraw_canvas()),
        )

        _pan_wrap = ctk.CTkFrame(ls, fg_color="transparent"); _pan_wrap.pack(fill="x", padx=10, pady=(1, 4))
        _, self._s4_video_pan_x_sl, self._s4_video_pan_x_lbl = _slider_card(
            _pan_wrap, "↔ Dịch tâm ngang (Pan X)", 0.0, 100.0,
            float(self.cfg.get("video_pan_x", 50.0)),
            number_of_steps=100, fmt="{:.0f}%", color=C["blue"],
            on_change=lambda v: (self._on_video_layout_change(), self._tl_redraw_canvas()),
        )
        _pany_wrap = ctk.CTkFrame(ls, fg_color="transparent"); _pany_wrap.pack(fill="x", padx=10, pady=(1, 4))
        _, self._s4_video_pan_y_sl, self._s4_video_pan_y_lbl = _slider_card(
            _pany_wrap, "↕ Dịch tâm dọc (Pan Y)", 0.0, 100.0,
            float(self.cfg.get("video_pan_y", 50.0)),
            number_of_steps=100, fmt="{:.0f}%", color=C["blue"],
            on_change=lambda v: (self._on_video_layout_change(), self._tl_redraw_canvas()),
        )

        ls_sep = ctk.CTkFrame(ls, fg_color=C["border"], height=1); ls_sep.pack(fill="x", padx=10, pady=(4, 6))

        # ── 1b. Cắt khoảng lặng thừa (Smart Jump-Cut) ────────────────────────
        jc_hdr = ctk.CTkFrame(ls, fg_color="transparent"); jc_hdr.pack(fill="x", padx=10, pady=(0, 2))
        self._s4_jump_cut = ctk.CTkCheckBox(
            jc_hdr, text="✂️ Cắt khoảng lặng thừa (Jump-Cut)",
            fg_color=C["accent"], font=("Arial", 10, "bold")
        )
        if self.cfg.get("jump_cut_enabled", False): self._s4_jump_cut.select()
        self._s4_jump_cut.pack(side="left")

        def _run_instant_jumpcut():
            v = self._s4_video.get().strip()
            if not v or not os.path.isfile(v):
                messagebox.showwarning("Thiếu video", "Hãy chọn video đầu vào trước!"); return
            def _worker():
                self._s4_log(f"✂️ Bắt đầu quét và cắt khoảng lặng: {os.path.basename(v)}...")
                base_name, ext = os.path.splitext(v)
                out_jc = f"{base_name}_jumpcut{ext}"
                try:
                    ffmpeg = self.cfg.get("ffmpeg_path", "ffmpeg")
                    ffprobe = self.cfg.get("ffprobe_path", "ffprobe")
                    from step4_render import apply_smart_jumpcut
                    res = apply_smart_jumpcut(
                        ffmpeg=ffmpeg, ffprobe=ffprobe, video_path=v, out_path=out_jc,
                        silence_thresh=float(self._s4_jc_thresh_sl.get()),
                        min_silence_dur=float(self._s4_jc_dur_sl.get()),
                        log_fn=lambda m: self._s4_log(m)
                    )
                    if res and os.path.isfile(res) and res != v:
                        self.after(0, lambda: self._s4_video.set(res))
                        self.after(0, lambda: self._tl_load_video(res))
                        self.after(0, lambda: messagebox.showinfo("Jump-Cut", f"Đã cắt bỏ khoảng lặng thừa thành công!\nFile mới: {os.path.basename(res)}"))
                except Exception as e:
                    self.after(0, lambda err=e: self._s4_log(f"❌ Lỗi Jump-Cut: {err}"))
            threading.Thread(target=_worker, daemon=True).start()

        ctk.CTkButton(
            jc_hdr, text="✂️ Cắt ngay", width=70, height=20, fg_color=C["border"],
            hover_color=C["card"], font=("Arial", 9, "bold"), command=_run_instant_jumpcut
        ).pack(side="right")

        _jc_wrap = ctk.CTkFrame(ls, fg_color="transparent"); _jc_wrap.pack(fill="x", padx=10, pady=(2, 2))
        _, self._s4_jc_thresh_sl, self._s4_jc_thresh_lbl = _slider_card(
            _jc_wrap, "Ngưỡng im lặng (dB)", -40.0, -15.0,
            float(self.cfg.get("jump_cut_silence_thresh", -30.0)),
            number_of_steps=25, fmt="{:.0f} dB", color=C["accent"],
        )
        _jcd_wrap = ctk.CTkFrame(ls, fg_color="transparent"); _jcd_wrap.pack(fill="x", padx=10, pady=(1, 4))
        _, self._s4_jc_dur_sl, self._s4_jc_dur_lbl = _slider_card(
            _jcd_wrap, "Thời gian lặng tối thiểu (s)", 0.2, 1.2,
            float(self.cfg.get("jump_cut_min_duration", 0.4)),
            number_of_steps=20, fmt="{:.2f}s", color=C["blue"],
        )

        ls_sep2 = ctk.CTkFrame(ls, fg_color=C["border"], height=1); ls_sep2.pack(fill="x", padx=10, pady=(4, 6))

        # ── 2. Logo thương hiệu (Xem trước & Kéo thả trực quan) ─────────────

        # Hàng chọn file Logo trực tiếp
        l_row = ctk.CTkFrame(ls, fg_color="transparent"); l_row.pack(fill="x", padx=10, pady=(0, 4))
        ctk.CTkLabel(l_row, text="File Logo:", font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(0, 4))
        self._s4_logo_entry = ctk.CTkEntry(
            l_row, textvariable=self._s4_logo, placeholder_text="Chọn ảnh logo PNG (nền trong suốt)...",
            fg_color=C["bg"], border_color=C["border"], font=("Consolas", 10), height=24
        )
        self._s4_logo_entry.pack(side="left", fill="x", expand=True, padx=(0, 4))
        def _pick_logo_btn():
            p = filedialog.askopenfilename(
                filetypes=[("Hình ảnh", "*.png *.jpg *.jpeg *.webp *.bmp")], parent=self)
            _focus_after(self)
            if p:
                self._s4_logo.set(p)
                self.cfg["logo_path"] = p
                try: save_config(self.cfg)
                except Exception: pass
                if hasattr(self, "_tl_load_logo"):
                    self._tl_load_logo(p)
                self._tl_render_preview()
        ctk.CTkButton(
            l_row, text="📂", width=28, height=24, fg_color=C["border"],
            hover_color=C["card"], command=_pick_logo_btn
        ).pack(side="right")
        def _clear_logo_btn():
            self._s4_logo.set("")
            self.cfg["logo_path"] = ""
            try: save_config(self.cfg)
            except Exception: pass
            if hasattr(self, "_tl_widget"):
                self._tl_widget._clips = [c for c in self._tl_widget._clips if c.track != "image"]
                self._tl_widget._redraw()
            self._tl_render_preview()
        ctk.CTkButton(
            l_row, text="✕", width=24, height=24, fg_color=C["border"],
            hover_color=C["card"], command=_clear_logo_btn
        ).pack(side="right", padx=(0, 2))

        _slc_wrap = ctk.CTkFrame(ls, fg_color="transparent"); _slc_wrap.pack(fill="x", padx=10)
        _, self._s4_logo_sl, self._s4_logo_sl_lbl = _slider_card(
            _slc_wrap, "Kích thước logo", 0.05, 0.6,
            float(self.cfg.get("logo_scale", "0.25")),
            number_of_steps=55, fmt="{:.0%}", color=C["amber"],
            on_change=lambda v: self._tl_render_preview(),
        )

        rp = ctk.CTkFrame(ls, fg_color="transparent"); rp.pack(fill="x", padx=10, pady=3)
        self._s4_logo_pos = _toggle_pills(
            rp, ["bottom", "top", "top-left", "top-right", "custom"],
            initial=self.cfg.get("logo_position", "bottom"), selected_color=C["amber"],
            command=lambda *_: self._tl_render_preview(),
        )
        self._s4_logo_pos.pack(fill="x")
        ctk.CTkLabel(
            ls, text="💡 \"custom\" = kéo trực tiếp khung logo trên khung xem trước phía trên.",
            font=("Arial", 9), text_color=C["dim"], justify="left", wraplength=280
        ).pack(anchor="w", padx=10, pady=(0, 4))

        rb = ctk.CTkFrame(ls, fg_color="transparent"); rb.pack(fill="x", padx=10, pady=3)
        ctk.CTkLabel(rb, text="Nền hex:", font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(0, 4))
        self._s4_bg = ctk.CTkEntry(rb, width=70, fg_color=C["bg"], border_color=C["border"], font=("Consolas", 10), height=24)
        self._s4_bg.insert(0, self.cfg.get("bg_color", "3a3a3a"))
        self._s4_bg.pack(side="left", padx=(0, 4))
        self._s4_bg_prev = ctk.CTkFrame(rb, width=22, height=22, corner_radius=4, fg_color=f"#{self._s4_bg.get()}")
        self._s4_bg_prev.pack(side="left", padx=(0, 4))
        ctk.CTkButton(rb, text="🎨", width=26, height=24, fg_color=C["border"], hover_color=C["card"],
                      command=self._s4_pick_bg).pack(side="left")

        def _bg_key(e):
            ok = len(self._s4_bg.get()) == 6
            self._s4_bg_prev.configure(fg_color=f"#{self._s4_bg.get()}" if ok else C["border"])
            self._tl_render_preview()
        self._s4_bg.bind("<KeyRelease>", _bg_key)

        _mix_wrap = ctk.CTkFrame(ls, fg_color="transparent"); _mix_wrap.pack(fill="x", padx=10)
        _, self._s4_mix, self._s4_mix_lbl = _slider_card(
            _mix_wrap, "Tỉ lệ trộn âm gốc", 0.0, 1.0,
            float(self.cfg.get("mix_ratio", "0.4")),
            number_of_steps=20, fmt="{:.0%}", color=C["blue"],
        )
        self._s4_keep = ctk.CTkCheckBox(ls, text="Giữ âm gốc", fg_color=C["blue"], font=("Arial", 10))
        if self.cfg.get("keep_orig_audio", True): self._s4_keep.select()
        self._s4_keep.pack(padx=10, pady=(2, 2), anchor="w")

        self._s4_trim_audio = ctk.CTkCheckBox(
            ls, text="✂️ Tự động cắt video khớp độ dài audio TTS",
            fg_color=C["blue"], font=("Arial", 10)
        )
        if self.cfg.get("auto_trim_to_audio", False): self._s4_trim_audio.select()
        self._s4_trim_audio.pack(padx=10, pady=(0, 2), anchor="w")
        ctk.CTkLabel(
            ls, text="💡 Chỉ cắt bớt khi video dài hơn audio — không kéo dài nếu video ngắn hơn.",
            font=("Arial", 9), text_color=C["dim"], justify="left", wraplength=280
        ).pack(anchor="w", padx=10, pady=(0, 4))

        self._s4_keep_res = ctk.CTkCheckBox(
            ls, text="Giữ nguyên tỉ lệ gốc (không chuyển 9:16)",
            fg_color=C["amber"], text_color=C["amber"],
            font=("Arial", 10)
        )
        self._s4_keep_res.pack(padx=10, pady=(0, 4), anchor="w")

        self._s4_sep_vocals = ctk.CTkCheckBox(
            ls, text="🎵 Tách vocal trước khi mix (Demucs — cần pip install demucs)",
            fg_color=C["purple"], text_color=C["purple"],
            font=("Arial", 10)
        )
        self._s4_sep_vocals.pack(padx=10, pady=(0, 2), anchor="w")

        dm_row = ctk.CTkFrame(ls, fg_color="transparent"); dm_row.pack(fill="x", padx=10, pady=(0,8))
        ctk.CTkLabel(dm_row, text="Model:", font=("Arial",10), text_color=C["muted"]).pack(side="left", padx=(0,4))
        self._s4_demucs_model = ctk.CTkComboBox(
            dm_row, values=["htdemucs", "htdemucs_ft", "mdx_extra"],
            width=130, height=24, fg_color=C["bg"], border_color=C["border"]
        )
        self._s4_demucs_model.set("htdemucs")
        self._s4_demucs_model.pack(side="left")

        # ── Nhạc nền tự động (Auto BGM) & Smart Ducking (v6.2.0.1) ──────────
        bgm_card = _card(settings_scroll); bgm_card.pack(fill="x", pady=(0, 6))
        _sec(bgm_card, "🎵 NHẠC NỀN & SMART DUCKING")
        ctk.CTkLabel(
            bgm_card,
            text="Tự động lặp lại (loop), mờ dần cuối video (fade out) và tự động né tiếng "
                 "(Smart Ducking) khi có giọng thuyết minh để video sống động.",
            font=("Arial", 9), text_color=C["dim"], justify="left", wraplength=280
        ).pack(anchor="w", padx=10, pady=(0, 4))

        self._s4_bgm_on = ctk.CTkCheckBox(
            bgm_card, text="Bật nhạc nền (Auto BGM)",
            fg_color=C["amber"], text_color=C["text"], font=("Arial", 11, "bold")
        )
        if self.cfg.get("bgm_enabled", False): self._s4_bgm_on.select()
        self._s4_bgm_on.pack(padx=10, pady=(2, 4), anchor="w")

        bg_r1 = ctk.CTkFrame(bgm_card, fg_color="transparent"); bg_r1.pack(fill="x", padx=10, pady=(0, 3))
        ctk.CTkLabel(bg_r1, text="Nguồn:", font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(0, 4))
        self._s4_bgm_engine = ctk.CTkComboBox(
            bg_r1, values=["Thư mục BGM (Ngẫu nhiên)", "Tệp có sẵn", "ElevenLabs Music (AI)"],
            width=185, height=24, fg_color=C["bg"], border_color=C["border"],
            command=lambda _v: self._s4_bgm_refresh()
        )
        self._s4_bgm_engine.set(self.cfg.get("bgm_engine_label", "Thư mục BGM (Ngẫu nhiên)"))
        self._s4_bgm_engine.pack(side="left")

        # Hàng chọn thư mục BGM
        self._s4_bgm_folder_row = ctk.CTkFrame(bgm_card, fg_color="transparent")
        self._s4_bgm_folder_entry = ctk.CTkEntry(
            self._s4_bgm_folder_row, placeholder_text="Thư mục BGM (mặc định: ./bgm)",
            fg_color=C["bg"], border_color=C["border"], font=("Consolas", 10), height=24
        )
        _default_bgm_dir = self.cfg.get("bgm_folder", os.path.join(os.path.dirname(__file__), "bgm"))
        self._s4_bgm_folder_entry.insert(0, _default_bgm_dir)
        self._s4_bgm_folder_entry.pack(side="left", fill="x", expand=True, padx=(0, 4))
        ctk.CTkButton(
            self._s4_bgm_folder_row, text="📂", width=28, height=24, fg_color=C["border"],
            hover_color=C["card"], command=self._s4_bgm_pick_folder
        ).pack(side="right")

        # Hàng chọn file lẻ
        self._s4_bgm_file_row = ctk.CTkFrame(bgm_card, fg_color="transparent")
        self._s4_bgm_file = ctk.CTkEntry(
            self._s4_bgm_file_row, placeholder_text="File nhạc (mp3/wav/m4a/aac)",
            fg_color=C["bg"], border_color=C["border"], font=("Consolas", 10), height=24
        )
        self._s4_bgm_file.insert(0, self.cfg.get("bgm_file", ""))
        self._s4_bgm_file.pack(side="left", fill="x", expand=True, padx=(0, 4))
        ctk.CTkButton(
            self._s4_bgm_file_row, text="📂", width=28, height=24, fg_color=C["border"],
            hover_color=C["card"], command=self._s4_bgm_pick
        ).pack(side="right")

        # Hàng AI ElevenLabs
        self._s4_bgm_ai_row = ctk.CTkFrame(bgm_card, fg_color="transparent")
        self._s4_bgm_key = ctk.CTkEntry(
            self._s4_bgm_ai_row, placeholder_text="ElevenLabs API key", show="•",
            fg_color=C["bg"], border_color=C["border"], font=("Consolas", 10), height=24
        )
        self._s4_bgm_key.insert(0, self.cfg.get("bgm_elevenlabs_key", ""))
        self._s4_bgm_key.pack(fill="x", pady=(0, 3))
        self._s4_bgm_prompt = ctk.CTkEntry(
            self._s4_bgm_ai_row,
            placeholder_text="Prompt nhạc (để trống = Gemini tự phân tích mood từ SRT)",
            fg_color=C["bg"], border_color=C["border"], font=("Consolas", 10), height=24
        )
        self._s4_bgm_prompt.pack(fill="x")

        # Tùy chọn Ducking & Loop & Shuffle
        _bgm_opts_row = ctk.CTkFrame(bgm_card, fg_color="transparent"); _bgm_opts_row.pack(fill="x", padx=10, pady=(2, 2))
        self._s4_bgm_duck = ctk.CTkCheckBox(
            _bgm_opts_row, text="🤫 Smart Ducking (né tiếng khi nói)",
            fg_color=C["blue"], font=("Arial", 10)
        )
        if self.cfg.get("bgm_ducking", True): self._s4_bgm_duck.select()
        self._s4_bgm_duck.pack(side="left", padx=(0, 6))

        self._s4_bgm_loop = ctk.CTkCheckBox(
            _bgm_opts_row, text="🔁 Loop bài",
            fg_color=C["accent"], font=("Arial", 10)
        )
        if self.cfg.get("bgm_loop", True): self._s4_bgm_loop.select()
        self._s4_bgm_loop.pack(side="left")

        _bgm_opts_row2 = ctk.CTkFrame(bgm_card, fg_color="transparent"); _bgm_opts_row2.pack(fill="x", padx=10, pady=(0, 4))
        self._s4_bgm_shuffle = ctk.CTkCheckBox(
            _bgm_opts_row2, text="🎲 Ngẫu nhiên (Shuffle từ thư mục)",
            fg_color=C["purple"], font=("Arial", 10)
        )
        if self.cfg.get("bgm_shuffle", True): self._s4_bgm_shuffle.select()
        self._s4_bgm_shuffle.pack(side="left")

        # Sliders điều khiển âm lượng và hiệu ứng
        _bgm_wrap = ctk.CTkFrame(bgm_card, fg_color="transparent"); _bgm_wrap.pack(fill="x", padx=10)
        self._s4_bgm_wrap = _bgm_wrap
        _, self._s4_bgm_vol, self._s4_bgm_vol_lbl = _slider_card(
            _bgm_wrap, "🔊 Âm lượng nhạc nền", 0.05, 1.0,
            float(self.cfg.get("bgm_volume", 0.25)),
            number_of_steps=19, fmt="{:.0%}", color=C["amber"],
        )
        _, self._s4_bgm_duck_vol, self._s4_bgm_duck_vol_lbl = _slider_card(
            _bgm_wrap, "🔉 Âm lượng khi nói (Ducking)", 0.01, 0.35,
            float(self.cfg.get("bgm_duck_volume", 0.08)),
            number_of_steps=34, fmt="{:.0%}", color=C["blue"],
        )
        _, self._s4_bgm_fade, self._s4_bgm_fade_lbl = _slider_card(
            _bgm_wrap, "⏳ Fade-out cuối video", 0.0, 5.0,
            float(self.cfg.get("bgm_fade_out", 2.0)),
            number_of_steps=10, fmt="{:.1f}s", color=C["purple"],
        )

        ctk.CTkLabel(
            bgm_card,
            text="💡 Khi bật Smart Ducking: Âm lượng nhạc sẽ tự động hạ nhỏ êm ái khi có tiếng nói "
                 "và tự tăng lại khi dứt câu, giúp video hấp dẫn mà không át lời thoại.",
            font=("Arial", 9), text_color=C["dim"], justify="left", wraplength=280
        ).pack(anchor="w", padx=10, pady=(2, 6))

        self._s4_bgm_refresh()

        # ── Lách bản quyền (Anti-Copyright Engine & Video Reup) ─────────────
        ac_card = _card(settings_scroll); ac_card.pack(fill="x", pady=(0, 6))
        _sec(ac_card, "🛡️ LÁCH BẢN QUYỀN (ANTI-COPYRIGHT)")
        ctk.CTkLabel(
            ac_card,
            text="Biến đổi pixel, ma trận pHash, tốc độ & cao độ âm thanh để lách bản quyền "
                 "Content ID khi reup video lên TikTok, Reels, Shorts.",
            font=("Arial", 9), text_color=C["dim"], justify="left", wraplength=280
        ).pack(anchor="w", padx=10, pady=(0, 4))

        # Checkbox kích hoạt chính
        ac_top = ctk.CTkFrame(ac_card, fg_color="transparent"); ac_top.pack(fill="x", padx=10, pady=(2, 4))
        self._s4_anticp_enabled = ctk.CTkCheckBox(
            ac_top, text="Bật bộ lọc Lách Bản Quyền",
            fg_color=C["accent"], font=("Arial", 11, "bold"), text_color=C["text"],
            command=self._s4_anticp_toggle
        )
        if self.cfg.get("anti_cp_enabled", False):
            self._s4_anticp_enabled.select()
        self._s4_anticp_enabled.pack(side="left")

        # Nút Preset 1-click
        preset_f = ctk.CTkFrame(ac_card, fg_color="transparent"); preset_f.pack(fill="x", padx=10, pady=(0, 6))
        ctk.CTkButton(
            preset_f, text="🛡 Khuyên dùng", height=24, corner_radius=6,
            fg_color="#182c28", hover_color="#224843", text_color=C["accent"],
            font=("Arial", 9, "bold"), border_width=1, border_color="#1d5c54",
            command=lambda: self._s4_anticp_apply_preset("safe")
        ).pack(side="left", fill="x", expand=True, padx=(0, 2))
        ctk.CTkButton(
            preset_f, text="⚡ Siêu lách", height=24, corner_radius=6,
            fg_color="#2d1d28", hover_color="#45263a", text_color="#ec4899",
            font=("Arial", 9, "bold"), border_width=1, border_color="#701a4e",
            command=lambda: self._s4_anticp_apply_preset("super")
        ).pack(side="left", fill="x", expand=True, padx=(0, 2))
        ctk.CTkButton(
            preset_f, text="🔄 Mặc định", height=24, corner_radius=6,
            fg_color=C["card2"], hover_color=C["card"], text_color=C["muted"],
            font=("Arial", 9), border_width=1, border_color=C["border"],
            command=lambda: self._s4_anticp_apply_preset("reset")
        ).pack(side="left", fill="x", expand=True)

        # Khung chi tiết các bộ lọc
        self._s4_anticp_body = ctk.CTkFrame(ac_card, fg_color="transparent")

        self._s4_anticp_hflip = ctk.CTkCheckBox(
            self._s4_anticp_body, text="🪞 Lật gương ngang (Horizontal Flip)",
            fg_color=C["blue"], font=("Arial", 10), command=self._tl_redraw_canvas
        )
        if self.cfg.get("anti_cp_hflip", False): self._s4_anticp_hflip.select()
        self._s4_anticp_hflip.pack(padx=10, pady=(2, 4), anchor="w")

        ac_chk_row = ctk.CTkFrame(self._s4_anticp_body, fg_color="transparent")
        ac_chk_row.pack(fill="x", padx=10, pady=(0, 4))
        self._s4_anticp_color = ctk.CTkCheckBox(
            ac_chk_row, text="🎨 Lệch màu vi mô", fg_color=C["blue"], font=("Arial", 10)
        )
        if self.cfg.get("anti_cp_color", False): self._s4_anticp_color.select()
        self._s4_anticp_color.pack(side="left", padx=(0, 10))

        self._s4_anticp_noise = ctk.CTkCheckBox(
            ac_chk_row, text="✨ Hạt nhiễu (pHash)", fg_color=C["purple"], font=("Arial", 10)
        )
        if self.cfg.get("anti_cp_noise", False): self._s4_anticp_noise.select()
        self._s4_anticp_noise.pack(side="left")

        ac_sl_wrap = ctk.CTkFrame(self._s4_anticp_body, fg_color="transparent")
        ac_sl_wrap.pack(fill="x", padx=10, pady=(2, 0))

        _, self._s4_anticp_zoom_sl, self._s4_anticp_zoom_lbl = _slider_card(
            ac_sl_wrap, "🔍 Micro Zoom / Cắt viền", 0.0, 8.0,
            float(self.cfg.get("anti_cp_zoom", 0.0)),
            number_of_steps=16, fmt="{:.1f}%", color=C["blue"]
        )
        _, self._s4_anticp_speed_sl, self._s4_anticp_speed_lbl = _slider_card(
            ac_sl_wrap, "⏩ Tốc độ video & audio", 0.95, 1.08,
            float(self.cfg.get("anti_cp_speed", 1.0)),
            number_of_steps=13, fmt="{:.2f}x", color=C["accent"]
        )
        _, self._s4_anticp_pitch_sl, self._s4_anticp_pitch_lbl = _slider_card(
            ac_sl_wrap, "🎵 Đổi cao độ âm thanh gốc", -5.0, 5.0,
            float(self.cfg.get("anti_cp_pitch", 0.0)),
            number_of_steps=20, fmt="{:+.1f}%", color=C["purple"]
        )

        ctk.CTkLabel(
            self._s4_anticp_body,
            text="💡 Lưu ý: Phụ đề, logo và watermark được chèn SAU KHI lật video nên sẽ luôn giữ nguyên chiều đọc chuẩn, không bị ngược chữ.",
            font=("Arial", 9), text_color=C["dim"], justify="left", wraplength=280
        ).pack(anchor="w", padx=10, pady=(2, 6))

        if self.cfg.get("anti_cp_enabled", False):
            self._s4_anticp_body.pack(fill="x", pady=(0, 4))

        # ── Watermark chữ ─────────────────────────────────────────────────────
        wmc = _card(settings_scroll); wmc.pack(fill="x", pady=(0, 6))
        _sec(wmc, "✍️ WATERMARK CHỮ")
        wr1 = ctk.CTkFrame(wmc, fg_color="transparent"); wr1.pack(fill="x", padx=10, pady=3)
        ctk.CTkLabel(wr1, text="Text:", font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(0, 4))
        self._s4_wm_text = ctk.CTkEntry(
            wr1, placeholder_text="Để trống = không chèn watermark (vd: @kudenkudo.tiktok)",
            fg_color=C["bg"], border_color=C["border"], font=("Consolas", 10), height=26
        )
        self._s4_wm_text.pack(side="left", fill="x", expand=True)

        wr2 = ctk.CTkFrame(wmc, fg_color="transparent"); wr2.pack(fill="x", padx=10, pady=3)
        ctk.CTkLabel(wr2, text="Font:", font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(0, 4))
        self._s4_wm_font = ctk.StringVar()
        self._s4_wm_font_lbl = ctk.CTkLabel(
            wr2, text="(tự dò Arial hệ thống)", font=("Consolas", 9), text_color=C["dim"]
        )
        self._s4_wm_font_lbl.pack(side="left", fill="x", expand=True, padx=(0, 4))
        ctk.CTkButton(
            wr2, text="📂", width=28, height=24, fg_color=C["border"], hover_color=C["card"],
            command=self._s4_wm_pick_font
        ).pack(side="right")

        wr3 = ctk.CTkFrame(wmc, fg_color="transparent"); wr3.pack(fill="x", padx=10, pady=3)
        ctk.CTkLabel(wr3, text="Cỡ:", font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(0, 3))
        self._s4_wm_size = ctk.CTkEntry(wr3, width=44, fg_color=C["bg"], border_color=C["border"],
                                         font=("Consolas", 10), height=24)
        self._s4_wm_size.insert(0, "24")
        self._s4_wm_size.pack(side="left", padx=(0, 10))
        ctk.CTkLabel(wr3, text="Màu:", font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(0, 3))
        self._s4_wm_color = ctk.StringVar(value="FFFFFF")
        self._s4_wm_color_btn = ctk.CTkButton(wr3, text="", width=26, height=22, fg_color="#FFFFFF",
                                               command=lambda: self._pick_any_color(self._s4_wm_color, self._s4_wm_color_btn))
        self._s4_wm_color_btn.pack(side="left", padx=(0, 10))
        self._s4_wm_box = ctk.CTkCheckBox(wr3, text="Nền mờ", fg_color=C["blue"], font=("Arial", 10))
        self._s4_wm_box.pack(side="left")

        _wo_wrap = ctk.CTkFrame(wmc, fg_color="transparent"); _wo_wrap.pack(fill="x", padx=10)
        _, self._s4_wm_opacity, self._s4_wm_opacity_lbl = _slider_card(
            _wo_wrap, "Độ mờ watermark", 0.1, 1.0, 0.6,
            number_of_steps=18, fmt="{:.0%}", color=C["amber"],
        )

        wr5 = ctk.CTkFrame(wmc, fg_color="transparent"); wr5.pack(fill="x", padx=10, pady=(3, 8))
        ctk.CTkLabel(wr5, text="Vị trí:", font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(0, 3))
        self._s4_wm_pos = _toggle_pills(
            wr5, ["bottom-right", "bottom-left", "top-right", "top-left", "center"],
            initial="bottom-right", selected_color=C["amber"],
            height=24, corner_radius=12, font=("Arial", 8),
        )
        self._s4_wm_pos.pack(fill="x")

        # ── Chữ overlay đa dòng (nhiều dòng, mỗi dòng có khung thời gian riêng) ──
        self._s4_text_overlays: list[dict] = []   # [{"text":str,"start":float,"end":float}, ...]
        toc = _card(settings_scroll); toc.pack(fill="x", pady=(0, 6))
        _sec(toc, "🔤 CHỮ OVERLAY")
        ctk.CTkLabel(
            toc, text="Nhiều dòng chữ, mỗi dòng hiện đúng khoảng thời gian riêng\n"
                      "(vd: intro, call-to-action giữa video...). Style dùng chung cho mọi dòng.",
            font=("Arial", 9), text_color=C["dim"], justify="left", wraplength=280
        ).pack(anchor="w", padx=10, pady=(0, 4))

        tor2 = ctk.CTkFrame(toc, fg_color="transparent"); tor2.pack(fill="x", padx=10, pady=3)
        ctk.CTkLabel(tor2, text="Font:", font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(0, 4))
        self._s4_to_font = ctk.StringVar()
        self._s4_to_font_lbl = ctk.CTkLabel(
            tor2, text="(tự dò Arial hệ thống)", font=("Consolas", 9), text_color=C["dim"]
        )
        self._s4_to_font_lbl.pack(side="left", fill="x", expand=True, padx=(0, 4))
        ctk.CTkButton(
            tor2, text="📂", width=28, height=24, fg_color=C["border"], hover_color=C["card"],
            command=self._s4_to_pick_font
        ).pack(side="right")

        tor3 = ctk.CTkFrame(toc, fg_color="transparent"); tor3.pack(fill="x", padx=10, pady=3)
        ctk.CTkLabel(tor3, text="Cỡ:", font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(0, 3))
        self._s4_to_size = ctk.CTkEntry(tor3, width=44, fg_color=C["bg"], border_color=C["border"],
                                         font=("Consolas", 10), height=24)
        self._s4_to_size.insert(0, "32")
        self._s4_to_size.pack(side="left", padx=(0, 10))
        ctk.CTkLabel(tor3, text="Màu:", font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(0, 3))
        self._s4_to_color = ctk.StringVar(value="FFFFFF")
        self._s4_to_color_btn = ctk.CTkButton(tor3, text="", width=26, height=22, fg_color="#FFFFFF",
                                               command=lambda: self._pick_any_color(self._s4_to_color, self._s4_to_color_btn))
        self._s4_to_color_btn.pack(side="left", padx=(0, 10))
        self._s4_to_box = ctk.CTkCheckBox(tor3, text="Nền mờ", fg_color=C["blue"], font=("Arial", 10))
        self._s4_to_box.pack(side="left")

        _too_wrap = ctk.CTkFrame(toc, fg_color="transparent"); _too_wrap.pack(fill="x", padx=10)
        _, self._s4_to_opacity, self._s4_to_opacity_lbl = _slider_card(
            _too_wrap, "Độ mờ chữ", 0.1, 1.0, 1.0,
            number_of_steps=18, fmt="{:.0%}", color=C["blue"],
        )

        tor4 = ctk.CTkFrame(toc, fg_color="transparent"); tor4.pack(fill="x", padx=10, pady=3)
        ctk.CTkLabel(tor4, text="Fade-in (s):", font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(0, 4))
        self._s4_to_fadein = ctk.CTkEntry(tor4, width=50, fg_color=C["bg"], border_color=C["border"],
                                           font=("Consolas", 10), height=24)
        self._s4_to_fadein.insert(0, "0.3")
        self._s4_to_fadein.pack(side="left", padx=(0, 14))
        ctk.CTkLabel(tor4, text="Fade-out (s):", font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(0, 4))
        self._s4_to_fadeout = ctk.CTkEntry(tor4, width=50, fg_color=C["bg"], border_color=C["border"],
                                            font=("Consolas", 10), height=24)
        self._s4_to_fadeout.insert(0, "0.3")
        self._s4_to_fadeout.pack(side="left")

        _tox_wrap = ctk.CTkFrame(toc, fg_color="transparent"); _tox_wrap.pack(fill="x", padx=10)
        _, self._s4_to_x, self._s4_to_x_lbl = _slider_card(
            _tox_wrap, "Vị trí ngang (%)", 0.0, 100.0, 50.0,
            number_of_steps=100, fmt="{:.0f}%", color=C["purple"],
        )
        _toy_wrap = ctk.CTkFrame(toc, fg_color="transparent"); _toy_wrap.pack(fill="x", padx=10)
        _, self._s4_to_y, self._s4_to_y_lbl = _slider_card(
            _toy_wrap, "Vị trí dọc (%)", 0.0, 100.0, 15.0,
            number_of_steps=100, fmt="{:.0f}%", color=C["purple"],
        )

        ctk.CTkButton(
            toc, text="➕ Thêm dòng chữ", height=28, fg_color=C["blue"], hover_color=C["blue_h"],
            command=self._s4_to_add_item
        ).pack(fill="x", padx=10, pady=(6, 4))

        self._s4_to_list_frame = ctk.CTkFrame(toc, fg_color="transparent")
        self._s4_to_list_frame.pack(fill="x", padx=10, pady=(0, 10))
        self._s4_to_refresh_list()

        # ── Timeline widget (chiếm phần lớn không gian bên phải) ────────────────
        self._tl_widget = TimelineWidget(right, on_change=self._tl_on_change,
                                         on_select=self._tl_on_select, on_seek=self._tl_on_seek,
                                         on_auto_sub=self._open_auto_sub_dialog)
        self._tl_widget.pack(fill="both", expand=True)

        # Nút "Lưu SRT đã chỉnh" chuyển lên thanh công cụ Timeline (bỏ hàng riêng ~36px)
        self._tl_widget.add_toolbar_button("✅ Lưu SRT", self._tl_apply_to_step4, width=84,
                                           fg_color=C["green"], hover_color=C["green_h"],
                                           text_color="#06240f")

        self._tl_render_preview()

    # ── Render & Timeline tab logic ──────────────────────────────────────────

    def _tl_on_change(self, clips):
        n_sub = sum(1 for c in clips if c.track == "subtitle")
        self._s4_log(f"✎ Timeline thay đổi — {n_sub} dòng phụ đề.")
        self._tl_sync_sub_to_player()
        if hasattr(self, "_tl_redraw_canvas"):
            self._tl_redraw_canvas()

    def _tl_on_select(self, clip):
        """Callback từ TimelineWidget khi chọn clip hoặc dời playhead — cập nhật preview."""
        self._tl_preview_clip = clip
        p = getattr(self, "_tl_panel", None)
        if p is not None:
            if not p._is_playing and not p.edit_mode:
                p.set_edit_mode(True)
            elif p._is_playing:
                # Chế độ phát video: click clip phụ đề -> tua tới đầu clip
                if (clip is not None and clip.track == "subtitle"
                        and not getattr(self._tl_widget, "_scrubbing", False)):
                    p.seek_seconds(clip.start)
                    self._tl_widget.move_playhead(clip.start)
                return
        self._tl_render_preview()

    # ── Media panel: chọn file nguồn ─────────────────────────────────────────
    def _media_activate(self, kind: str, path: str):
        """Bấm 1 thẻ trong Media -> đặt làm nguồn đang dùng + nạp vào Timeline/Preview."""
        var = {"video": self._s4_video, "audio": self._s4_audio,
               "sub": self._s4_srt, "logo": self._s4_logo}[kind]
        var.set(path)
        if kind == "video":
            self._tl_load_video(path)
        elif kind == "audio":
            self._tl_load_audio(path)
        elif kind == "sub":
            self._tl_load_srt(path)
        elif kind == "logo":
            if hasattr(self, "_tl_load_logo"):
                self._tl_load_logo(path)
            self._tl_render_preview()
        self._s4_log(f"📥 {kind}: {os.path.basename(path)}")

    def _media_remove(self, kind: str, path: str):
        """Khi người dùng xóa 1 tài nguyên đang dùng trong Media -> gỡ khỏi Timeline & Preview."""
        name = os.path.basename(path)
        var = {"video": self._s4_video, "audio": self._s4_audio,
               "sub": self._s4_srt, "logo": self._s4_logo}.get(kind)
        if var is not None and var.get() == path:
            var.set("")

        if kind == "video":
            if hasattr(self, "_tl_widget"):
                self._tl_widget.clear_track("video")
            if getattr(self, "_tl_panel", None) is not None:
                self._tl_panel.unload()
            self._tl_frame_img = None
            self._tl_frame_cache_key = None
            if hasattr(self, "_tl_redraw_canvas"):
                self._tl_redraw_canvas()
            self._s4_log(f"🗑 Đã gỡ video: {name}")

        elif kind == "audio":
            if hasattr(self, "_tl_widget"):
                self._tl_widget.clear_track("audio")
            self._s4_log(f"🗑 Đã gỡ audio giọng đọc: {name}")

        elif kind == "sub":
            if hasattr(self, "_tl_widget"):
                self._tl_widget.clear_track("subtitle")
            if hasattr(self, "_tl_sync_sub_to_player"):
                self._tl_sync_sub_to_player()
            if hasattr(self, "_tl_redraw_canvas"):
                self._tl_redraw_canvas()
            self._s4_log(f"🗑 Đã gỡ phụ đề SRT: {name}")

        elif kind == "logo":
            if hasattr(self, "_tl_widget"):
                self._tl_widget.clear_track("image")
            if hasattr(self, "_tl_logo_img"):
                self._tl_logo_img = None
            if hasattr(self, "_tl_redraw_canvas"):
                self._tl_redraw_canvas()
            self._s4_log(f"🗑 Đã gỡ logo/hình ảnh: {name}")

    def _media_probe(self, path: str, kind: str):
        """Chạy NỀN (thread của MediaPanel): trả (ảnh thu nhỏ PIL | None, thời lượng giây)."""
        ffprobe = self.cfg.get("ffprobe_path", "ffprobe")
        dur = 0.0
        try:
            dur = float(_get_duration(ffprobe, path) or 0.0)
        except Exception:
            dur = 0.0
        img = None
        if kind == "video":
            tmp = os.path.join(tempfile.gettempdir(), f"vmp_media_{abs(hash(path)) % 10**9}.jpg")
            try:
                t = 1.0 if dur > 2 else 0.0
                if extract_frame(self.cfg.get("ffmpeg_path", "ffmpeg"), path, t, tmp):
                    img = Image.open(tmp).convert("RGB")
                    img.load()
            except Exception:
                img = None
            try:
                os.remove(tmp)
            except Exception:
                pass
        return img, dur

    # ── Nối Timeline <-> player (LivePreviewPanel) ───────────────────────────
    def _tl_on_seek(self, t: float):
        """Click/kéo playhead trên ruler -> tua video."""
        p = getattr(self, "_tl_panel", None)
        if p is not None:
            p.seek_seconds(t)
            if not p._is_playing:
                if not p.edit_mode:
                    p.set_edit_mode(True)
                else:
                    self._tl_render_preview()

    def _tl_on_play_time(self, t: float):
        """Player đang phát -> playhead chạy theo (cập nhật nhẹ, không vẽ lại cả timeline)."""
        # Đang kéo playhead bằng chuột thì KHÔNG để nhịp phát ghi đè (VLC tua trễ vài
        # chục ms -> playhead bị giật về chỗ cũ, tưởng như không kéo về trước được).
        if getattr(self._tl_widget, "_scrubbing", False):
            return
        self._tl_widget.move_playhead(t)

        # Cập nhật thanh điều khiển trên Cửa sổ lớn (Popout Window) nếu đang mở
        if getattr(self, "_popout_win", None) is not None:
            try:
                if self._popout_win.winfo_exists():
                    p = getattr(self, "_tl_panel", None)
                    dur = getattr(p, "_duration_ms", 0) if p else 0
                    cur_ms = int(t * 1000)
                    if dur > 0 and hasattr(self, "_popout_slider"):
                        self._popout_slider.set(max(0, min(1000, cur_ms / dur * 1000)))
                    if hasattr(self, "_popout_lbl_time"):
                        from live_preview_panel import _fmt
                        self._popout_lbl_time.configure(text=f"{_fmt(cur_ms)} / {_fmt(dur)}")
                    if hasattr(self, "_popout_btn_play") and p:
                        self._popout_btn_play.configure(text="⏸" if p._is_playing else "▶")
            except Exception:
                pass

    def _tl_out_size(self):
        """Kích thước khung xuất theo nút 9:16 / 16:9 của Preview."""
        p = getattr(self, "_tl_panel", None)
        return (1920, 1080) if (p is not None and p.aspect_str == "16:9") else (1080, 1920)

    def _tl_on_aspect(self, ratio: str):
        self.cfg["preview_aspect"] = ratio
        try:
            save_config(self.cfg)
        except Exception:
            pass
        self._s4_update_play_state()
        self._tl_redraw_canvas()
        if getattr(self, "_popout_win", None) is not None:
            self._popout_relayout()
        self._s4_log(f"🖼 Khung xuất: {ratio} ({'1920x1080' if ratio == '16:9' else '1080x1920'})"
                     + (" — đang bật 'Giữ nguyên tỉ lệ gốc' nên tỉ lệ này không áp dụng."
                        if bool(self._s4_keep_res.get()) else ""))

    # ── Mở rộng Live Preview: Gập/mở panels & Chế độ Rạp phim ─────────────────
    def _toggle_media_panel(self):
        """Gập / Mở cột Media để tăng diện tích hiển thị cho Live Preview."""
        if getattr(self, "_media_panel_visible", True):
            if hasattr(self, "_tl_media_card"):
                self._tl_media_card.pack_forget()
            if hasattr(self, "_tl_media_sash"):
                self._tl_media_sash.pack_forget()
            self._media_panel_visible = False
            if hasattr(self, "_btn_toggle_media"):
                self._btn_toggle_media.configure(text="▶ Hiện Media")
        else:
            if hasattr(self, "_tl_media_card") and hasattr(self, "_tl_left_panel"):
                self._tl_media_card.pack(side="left", fill="y", before=self._tl_left_panel)
            if hasattr(self, "_tl_media_sash") and hasattr(self, "_tl_left_panel"):
                self._tl_media_sash.pack(side="left", fill="y", before=self._tl_left_panel)
            self._media_panel_visible = True
            if hasattr(self, "_btn_toggle_media"):
                self._btn_toggle_media.configure(text="◀ Ẩn Media")
        self.update_idletasks()
        if hasattr(self, "_tl_panel"):
            self._tl_panel._relayout_stage()
        self._tl_redraw_canvas()

    def _toggle_settings_panel(self):
        """Gập / Mở cột Cài đặt để tăng diện tích hiển thị cho Live Preview."""
        if getattr(self, "_settings_panel_visible", True):
            if hasattr(self, "_tl_settings_outer"):
                self._tl_settings_outer.pack_forget()
            self._settings_panel_visible = False
            if hasattr(self, "_btn_toggle_settings"):
                self._btn_toggle_settings.configure(text="◀ Hiện Cài đặt")
        else:
            if hasattr(self, "_tl_settings_outer") and hasattr(self, "_tl_center"):
                self._tl_settings_outer.pack(side="right", fill="y", before=self._tl_center)
            self._settings_panel_visible = True
            if hasattr(self, "_btn_toggle_settings"):
                self._btn_toggle_settings.configure(text="Ẩn Cài đặt ▶")
        self.update_idletasks()
        if hasattr(self, "_tl_panel"):
            self._tl_panel._relayout_stage()
        self._tl_redraw_canvas()

    def _toggle_cinema_mode(self):
        """Chế độ Rạp phim: Ẩn cột Media & Cài đặt, thu gọn Timeline để Preview to cực đại."""
        is_cinema = not getattr(self, "_cinema_mode", False)
        self._cinema_mode = is_cinema
        if is_cinema:
            self._saved_media_visible = getattr(self, "_media_panel_visible", True)
            self._saved_settings_visible = getattr(self, "_settings_panel_visible", True)
            if self._media_panel_visible:
                self._toggle_media_panel()
            if self._settings_panel_visible:
                self._toggle_settings_panel()
            if hasattr(self, "_tl_lower"):
                self._tl_lower.grid_remove()
            if hasattr(self, "_tl_main"):
                self._tl_main.grid_rowconfigure(0, weight=10, minsize=400)
                self._tl_main.grid_rowconfigure(1, weight=0, minsize=0)
            if hasattr(self, "_btn_cinema"):
                self._btn_cinema.configure(text="🎬 Thoát Rạp phim", fg_color=C["amber"], text_color="#000000")
        else:
            if hasattr(self, "_tl_lower"):
                self._tl_lower.grid(row=1, column=0, sticky="nsew", pady=(6, 0))
            if hasattr(self, "_tl_main"):
                self._tl_main.grid_rowconfigure(0, weight=5, minsize=340)
                self._tl_main.grid_rowconfigure(1, weight=1, minsize=170)
            if getattr(self, "_saved_media_visible", True) and not self._media_panel_visible:
                self._toggle_media_panel()
            if getattr(self, "_saved_settings_visible", True) and not self._settings_panel_visible:
                self._toggle_settings_panel()
            if hasattr(self, "_btn_cinema"):
                self._btn_cinema.configure(text="🎬 Rạp phim", fg_color=C["card2"], text_color=C["text"])
        self.update_idletasks()
        if hasattr(self, "_tl_panel"):
            self._tl_panel._relayout_stage()
        self._tl_redraw_canvas()

    # ── Cửa sổ xem trước nổi lớn (Pop-out Window) ────────────────────────────
    def _open_popout_preview(self):
        """Mở cửa sổ xem trước nổi kích thước lớn (Pop-out Window)."""
        if getattr(self, "_popout_win", None) is not None:
            try:
                if self._popout_win.winfo_exists():
                    self._popout_win.lift()
                    self._popout_win.focus_force()
                    return
            except Exception:
                self._popout_win = None

        win = ctk.CTkToplevel(self)
        self._popout_win = win
        win.title(f"🎬 Xem trước Video lớn - {APP_NAME} v{APP_VERSION}")

        sh = win.winfo_screenheight()
        init_h = min(880, max(560, int(sh * 0.82)))
        init_w = int(init_h * 9 / 16) + 30
        win.geometry(f"{init_w}x{init_h}+80+40")
        win.minsize(360, 500)
        win.protocol("WM_DELETE_WINDOW", self._close_popout_preview)

        # Header bar của Popout
        pop_hdr = ctk.CTkFrame(win, fg_color=C["panel"], height=32, corner_radius=0)
        pop_hdr.pack(fill="x", side="top")
        pop_hdr.pack_propagate(False)

        lbl_t = ctk.CTkLabel(
            pop_hdr, text="⛶ CỬA SỔ XEM TRƯỚC LỚN (ĐỒNG BỘ)",
            font=("Arial", 11, "bold"), text_color=C["accent"]
        )
        lbl_t.pack(side="left", padx=12)

        btn_close = ctk.CTkButton(
            pop_hdr, text="✕ Đóng", width=60, height=22, corner_radius=4,
            fg_color=C["card2"], hover_color=C["border"], text_color=C["dim"],
            font=("Arial", 10), command=self._close_popout_preview
        )
        btn_close.pack(side="right", padx=8, pady=4)

        self._popout_fullscreen = False
        def _toggle_fs():
            self._popout_fullscreen = not self._popout_fullscreen
            win.attributes("-fullscreen", self._popout_fullscreen)
            btn_fs.configure(text="🗗 Thu nhỏ" if self._popout_fullscreen else "⛶ Toàn màn hình")

        btn_fs = ctk.CTkButton(
            pop_hdr, text="⛶ Toàn màn hình", width=96, height=22, corner_radius=4,
            fg_color=C["card2"], hover_color=C["border"], text_color=C["text2"],
            font=("Arial", 10), command=_toggle_fs
        )
        btn_fs.pack(side="right", padx=4, pady=4)

        # Footer điều khiển của Popout
        pop_ctrl = ctk.CTkFrame(win, fg_color=C["panel"], height=42, corner_radius=0)
        pop_ctrl.pack(fill="x", side="bottom")
        pop_ctrl.pack_propagate(False)

        self._popout_btn_play = ctk.CTkButton(
            pop_ctrl, text="▶", width=36, height=28, corner_radius=6,
            fg_color=C["accent"], hover_color=C.get("blue_h", C["accent"]),
            text_color="#06232A", font=("Arial", 12, "bold"),
            command=self._popout_toggle_play
        )
        self._popout_btn_play.pack(side="left", padx=(10, 6), pady=6)

        self._popout_lbl_time = ctk.CTkLabel(
            pop_ctrl, text="00:00 / 00:00", width=88, font=("Consolas", 10), text_color=C["dim"]
        )
        self._popout_lbl_time.pack(side="left", padx=2)

        self._popout_slider = ctk.CTkSlider(
            pop_ctrl, from_=0, to=1000, number_of_steps=1000, height=14,
            progress_color=C["accent"], button_color=C["accent"], command=self._popout_on_slider
        )
        self._popout_slider.set(0)
        self._popout_slider.pack(side="left", fill="x", expand=True, padx=(8, 10))

        # Khu vực Canvas trung tâm
        self._popout_stage_area = tk.Frame(win, bg="#0a0a0c", highlightthickness=0)
        self._popout_stage_area.pack(fill="both", expand=True)

        self._popout_stage = tk.Frame(self._popout_stage_area, bg="#000000", highlightthickness=0)
        self._popout_canvas = tk.Canvas(self._popout_stage, bg="#000000", highlightthickness=0)
        self._popout_canvas.pack(fill="both", expand=True)

        # Mouse handlers cho popout canvas (kéo thả tương tự canvas chính)
        self._popout_canvas.bind("<ButtonPress-1>", self._popout_drag_start)
        self._popout_canvas.bind("<B1-Motion>", self._popout_drag_move)
        self._popout_canvas.bind("<ButtonRelease-1>", self._popout_drag_end)
        self._popout_canvas.bind("<Motion>", self._popout_canvas_motion)

        self._popout_stage_area.bind("<Configure>", self._popout_on_area_configure)

        win.after(100, self._popout_relayout)
        win.after(150, self._tl_redraw_canvas)

    def _close_popout_preview(self):
        if getattr(self, "_popout_win", None) is not None:
            try:
                self._popout_win.destroy()
            except Exception:
                pass
            self._popout_win = None
            self._popout_canvas = None
            self._popout_stage = None
            self._popout_stage_area = None

    def _popout_on_area_configure(self, _e):
        self._popout_relayout()

    def _popout_relayout(self):
        if not getattr(self, "_popout_win", None) or not getattr(self, "_popout_stage_area", None):
            return
        try:
            aw = self._popout_stage_area.winfo_width()
            ah = self._popout_stage_area.winfo_height()
            if aw <= 10 or ah <= 10:
                return
            rw, rh = self._tl_panel._aspect if hasattr(self, "_tl_panel") else (9, 16)
            h = max(60, ah - 4)
            w = int(h * rw / rh)
            if w > aw - 4:
                w = max(60, aw - 4)
                h = int(w * rh / rw)
            self._popout_stage.place(relx=0.5, rely=0.5, anchor="center", width=w, height=h)
            self._popout_canvas.configure(width=w, height=h)
            self._tl_redraw_canvas()
        except Exception:
            pass

    def _popout_toggle_play(self):
        p = getattr(self, "_tl_panel", None)
        if p is not None:
            p.toggle_play()
            if hasattr(self, "_popout_btn_play"):
                self._popout_btn_play.configure(text="⏸" if p._is_playing else "▶")

    def _popout_on_slider(self, value):
        p = getattr(self, "_tl_panel", None)
        if p is not None and getattr(p, "_duration_ms", 0) > 0:
            secs = (value / 1000.0) * (p._duration_ms / 1000.0)
            p.seek_seconds(secs)
            if hasattr(self, "_tl_widget"):
                self._tl_widget.move_playhead(secs)

    def _tl_on_preview_mode(self, edit: bool, t: float):
        """Đổi giữa PLAY <-> EDIT. Vào EDIT: dời playhead tới đúng thời điểm đang xem,
        chọn clip phụ đề tại đó rồi vẽ canvas (frame + chữ đúng style)."""
        if not edit:
            return
        w = self._tl_widget
        w.move_playhead(t)
        hit = next((c for c in w.get_subtitle_clips() if c.start <= t < c.end), None)
        if hit is not None:
            self._tl_preview_clip = hit
        self._tl_render_preview()

    def _tl_sync_sub_to_player(self):
        """Xuất phụ đề hiện tại của Timeline ra file ASS/SRT tạm cho VLC hiển thị khi phát
        (đồng bộ font chữ, màu sắc, cỡ chữ chuẩn CapCut)."""
        p = getattr(self, "_tl_panel", None)
        if p is None or not p.can_play:
            return
        job = getattr(self, "_tl_sub_sync_job", None)
        if job is not None:
            try:
                self.after_cancel(job)
            except Exception:
                pass
        def _do():
            self._tl_sub_sync_job = None
            try:
                self._tl_sub_sync_n = (getattr(self, "_tl_sub_sync_n", 0) + 1) % 4
                tmp_ass = os.path.join(tempfile.gettempdir(), f"vmp_tl_sub_preview_{self._tl_sub_sync_n}.ass")
                tmp_srt = os.path.join(tempfile.gettempdir(), f"vmp_tl_sub_preview_{self._tl_sub_sync_n}.srt")

                sub_clips = self._tl_widget.get_subtitle_clips() if hasattr(self, "_tl_widget") else []
                if not sub_clips:
                    p.set_subtitle_file("")
                    return

                # Ưu tiên xuất ASS để VLC render đúng font, cỡ chữ, màu sắc và vị trí CapCut
                try:
                    ssa = pysubs2.SSAFile()
                    ssa.info["PlayResX"] = "1080"
                    ssa.info["PlayResY"] = "1920"
                    font_name = self._s4_font.get().strip() if hasattr(self, "_s4_font") else "Arial"
                    try:
                        font_size_val = int(self._s4_size_var.get().strip())
                    except Exception:
                        font_size_val = 28
                    bold = bool(self._s4_bold.get()) if hasattr(self, "_s4_bold") else True
                    primary_hex = (self._s4_pc.get().strip() if hasattr(self, "_s4_pc") else "FFFFFF").lstrip("#")
                    outline_hex = (self._s4_oc.get().strip() if hasattr(self, "_s4_oc") else "000000").lstrip("#")

                    st = pysubs2.SSAStyle()
                    st.fontname = font_name
                    st.fontsize = max(12, round(font_size_val * 2.5))
                    st.bold = bold
                    try:
                        r = int(primary_hex[0:2], 16); g = int(primary_hex[2:4], 16); b = int(primary_hex[4:6], 16)
                        st.primarycolor = pysubs2.Color(r, g, b)
                    except Exception:
                        st.primarycolor = pysubs2.Color(255, 255, 255)
                    try:
                        or_ = int(outline_hex[0:2], 16); og = int(outline_hex[2:4], 16); ob = int(outline_hex[4:6], 16)
                        st.outlinecolor = pysubs2.Color(or_, og, ob)
                    except Exception:
                        st.outlinecolor = pysubs2.Color(0, 0, 0)
                    st.outline = 3.0
                    st.shadow = 2.0
                    st.alignment = 2
                    try:
                        st.marginv = round(int(self._s4_margin.get()) * (1920.0 / 1080.0))
                    except Exception:
                        st.marginv = 140

                    ssa.styles["Default"] = st

                    # Vị trí kéo thả nếu có
                    align_str = self._s4_align.get().strip() if hasattr(self, "_s4_align") else "2"
                    free_mode = align_str.startswith("5")
                    pos_tag = ""
                    if free_mode:
                        abs_x = round(1080 * self._tl_sub_pos.get("x", 50.0) / 100.0)
                        abs_y = round(1920 * self._tl_sub_pos.get("y", 92.0) / 100.0)
                        pos_tag = f"{{\\pos({abs_x},{abs_y})}}"

                    for c in sub_clips:
                        ssa.append(pysubs2.SSAEvent(start=int(c.start * 1000), end=int(c.end * 1000), text=pos_tag + c.text))
                    ssa.save(tmp_ass, encoding="utf-8")
                    p.set_subtitle_file(tmp_ass)
                except Exception:
                    if self._tl_widget.export_srt(tmp_srt):
                        p.set_subtitle_file(tmp_srt)
            except Exception:
                pass
        self._tl_sub_sync_job = self.after(300, _do)

    def _tl_load_video(self, path: str):
        if not path or not os.path.isfile(path):
            return
        if getattr(self, "_tl_panel", None) is not None:
            # player phát video thật (nếu có VLC); lỗi (nếu có) được panel tự ghi vào Log
            self._tl_panel.load(path)
        # Video moi -> xoa cache khung hinh cu, tranh hien nham anh cua video truoc
        # trong luc cho trich khung hinh moi tu ffmpeg.
        self._tl_frame_img = None
        self._tl_frame_cache_key = None
        if hasattr(self, "_tl_render_preview"):
            self._tl_render_preview()
        self._s4_log(f"⏳ Đang lấy thời lượng video: {os.path.basename(path)}...")
        def _run():
            ffprobe = self.cfg.get("ffprobe_path", "ffprobe")
            dur = _get_duration(ffprobe, path)
            if dur <= 0:
                self._s4_log("⚠ Không lấy được thời lượng video (kiểm tra ffprobe).")
                dur = 60.0
            def _on_loaded():
                self._tl_widget.set_video(os.path.basename(path), dur)
                self._s4_log(f"✔ Video: {os.path.basename(path)} ({dur:.1f}s)")
                logo_file = self._s4_logo.get().strip() if hasattr(self, "_s4_logo") else ""
                if logo_file and os.path.isfile(logo_file):
                    self._tl_widget.set_image(os.path.basename(logo_file), dur)
                if hasattr(self, "_tl_render_preview"):
                    self._tl_render_preview()
            self.after(0, _on_loaded)
        threading.Thread(target=_run, daemon=True).start()

    def _tl_load_audio(self, path: str):
        if not path or not os.path.isfile(path):
            return
        self._s4_log(f"⏳ Đang lấy thời lượng audio: {os.path.basename(path)}...")
        def _run():
            ffprobe = self.cfg.get("ffprobe_path", "ffprobe")
            dur = _get_duration(ffprobe, path)
            if dur <= 0:
                self._s4_log("⚠ Không lấy được thời lượng audio (kiểm tra ffprobe).")
                dur = 60.0
            self.after(0, lambda: (
                self._tl_widget.set_audio(os.path.basename(path), dur),
                self._s4_log(f"✔ Audio: {os.path.basename(path)} ({dur:.1f}s)")
            ))
        threading.Thread(target=_run, daemon=True).start()

    def _tl_load_bgm(self, path: str):
        if not path or not os.path.isfile(path):
            return
        self._s4_log(f"⏳ Đang lấy thời lượng BGM: {os.path.basename(path)}...")
        def _run():
            ffprobe = self.cfg.get("ffprobe_path", "ffprobe")
            dur = _get_duration(ffprobe, path)
            if dur <= 0:
                dur = 60.0
            self.after(0, lambda: (
                self._tl_widget.set_bgm(os.path.basename(path), dur),
                self._s4_log(f"✔ Nhạc nền BGM: {os.path.basename(path)} ({dur:.1f}s)")
            ))
        threading.Thread(target=_run, daemon=True).start()

    def _tl_load_srt(self, path: str):
        if not path or not os.path.isfile(path):
            return
        try:
            self._tl_widget.load_srt(path)
            n = len(self._tl_widget.get_subtitle_clips())
            self._s4_log(f"✔ SRT: {os.path.basename(path)} ({n} dòng)")
            self._tl_sync_sub_to_player()
            if hasattr(self, "_tl_render_preview"):
                self._tl_render_preview()
        except Exception as e:
            self._s4_log(f"❌ Lỗi đọc SRT: {e}")

    # ── Tạo Phụ Đề Tự Động (Auto Captions & Kịch Bản) kiểu CapCut ─────────────
    def _open_auto_sub_dialog(self):
        """Mở hộp thoại Tạo Phụ Đề CapCut Pro (Auto Captions & Kịch Bản)."""
        if getattr(self, "_auto_sub_win", None) is not None:
            try:
                if self._auto_sub_win.winfo_exists():
                    self._auto_sub_win.lift()
                    self._auto_sub_win.focus_force()
                    return
            except Exception:
                self._auto_sub_win = None

        win = ctk.CTkToplevel(self)
        self._auto_sub_win = win
        win.title(f"🎬 Tạo Phụ Đề Tự Động (Auto Captions & Kịch Bản) — CapCut Pro")
        win.geometry("560x650")
        win.minsize(500, 560)
        win.transient(self)

        # Header bar
        hdr = ctk.CTkFrame(win, fg_color=C["panel"], height=38, corner_radius=0)
        hdr.pack(fill="x", side="top")
        hdr.pack_propagate(False)

        ctk.CTkLabel(
            hdr, text="  🎙️  TẠO PHỤ ĐỀ CAPCUT PRO (AUTO CAPTIONS & KỊCH BẢN)",
            font=("Arial", 11, "bold"), text_color=C["accent"]
        ).pack(side="left", padx=10)

        ctk.CTkButton(
            hdr, text="✕", width=32, height=24, corner_radius=4,
            fg_color="transparent", hover_color=C["border"], text_color=C["dim"],
            font=("Arial", 12, "bold"), command=win.destroy
        ).pack(side="right", padx=8, pady=7)

        # Tabview 2 tabs
        tabview = ctk.CTkTabview(win, fg_color=C["bg"])
        tabview.pack(fill="both", expand=True, padx=12, pady=(6, 12))

        tab_whisper = tabview.add("🎙️ Auto Captions (Từ Âm Thanh)")
        tab_text = tabview.add("📝 Nhập Kịch Bản (Text to Subtitles)")

        # ── TAB 1: Auto Captions từ âm thanh (Whisper) ───────────────────────
        scroll1 = ctk.CTkScrollableFrame(tab_whisper, fg_color="transparent")
        scroll1.pack(fill="both", expand=True)

        # 1. Nguồn âm thanh
        f_src = _card(scroll1)
        f_src.pack(fill="x", pady=(0, 10))
        _sec(f_src, "📁 NGUỒN ÂM THANH PHÂN TÍCH")

        src_choice = tk.StringVar(value="video")
        cur_vid = self._s4_video.get().strip() if hasattr(self, "_s4_video") else ""
        cur_aud = self._s4_audio.get().strip() if hasattr(self, "_s4_audio") else ""
        custom_file = tk.StringVar(value="")

        row_src = ctk.CTkFrame(f_src, fg_color="transparent")
        row_src.pack(fill="x", padx=14, pady=(4, 8))

        lbl_v_text = f"Video trên Timeline ({os.path.basename(cur_vid) if cur_vid else 'Chưa nạp video'})"
        rb_vid = ctk.CTkRadioButton(
            row_src, text=lbl_v_text, variable=src_choice, value="video", font=("Arial", 11)
        )
        rb_vid.pack(anchor="w", pady=3)

        lbl_a_text = f"Audio Lồng tiếng ({os.path.basename(cur_aud) if cur_aud else 'Chưa nạp audio'})"
        rb_aud = ctk.CTkRadioButton(
            row_src, text=lbl_a_text, variable=src_choice, value="audio", font=("Arial", 11)
        )
        rb_aud.pack(anchor="w", pady=3)

        row_custom = ctk.CTkFrame(row_src, fg_color="transparent")
        row_custom.pack(fill="x", pady=3)
        rb_custom = ctk.CTkRadioButton(
            row_custom, text="File khác:", variable=src_choice, value="custom", font=("Arial", 11)
        )
        rb_custom.pack(side="left")

        lbl_custom_name = ctk.CTkLabel(
            row_custom, text="(Chưa chọn)", font=("Arial", 10), text_color=C["dim"]
        )
        lbl_custom_name.pack(side="left", padx=6)

        def _browse_custom():
            p = filedialog.askopenfilename(
                title="Chọn file Video hoặc Audio",
                filetypes=[("Media files", "*.mp4 *.mkv *.avi *.mp3 *.wav *.m4a *.aac *.flac *.webm"), ("All files", "*.*")]
            )
            if p:
                custom_file.set(p)
                lbl_custom_name.configure(text=os.path.basename(p))
                src_choice.set("custom")

        btn_browse = ctk.CTkButton(
            row_custom, text="📂 Duyệt...", width=70, height=22, corner_radius=6,
            fg_color=C["card2"], hover_color=C["border"], text_color=C["text2"],
            font=("Arial", 10), command=_browse_custom
        )
        btn_browse.pack(side="right")

        # 2. Cài đặt nhận diện
        f_stt = _card(scroll1)
        f_stt.pack(fill="x", pady=(0, 10))
        _sec(f_stt, "⚙️ CẤU HÌNH NHẬN DIỆN WHISPER AI")

        grid_stt = ctk.CTkFrame(f_stt, fg_color="transparent")
        grid_stt.pack(fill="x", padx=14, pady=6)
        grid_stt.columnconfigure(1, weight=1)

        ctk.CTkLabel(grid_stt, text="Ngôn ngữ:", font=("Arial", 11)).grid(row=0, column=0, sticky="w", pady=4)
        lang_var = tk.StringVar(value="vi · Tiếng Việt")
        lang_menu = ctk.CTkOptionMenu(
            grid_stt, variable=lang_var,
            values=[
                "auto · Tự động nhận diện",
                "vi · Tiếng Việt",
                "zh · Tiếng Trung",
                "en · Tiếng Anh",
                "ko · Tiếng Hàn",
                "ja · Tiếng Nhật",
                "ru · Tiếng Nga",
                "th · Tiếng Thái",
            ],
            height=28
        )
        lang_menu.grid(row=0, column=1, sticky="ew", padx=(8, 0), pady=4)

        ctk.CTkLabel(grid_stt, text="Model Whisper:", font=("Arial", 11)).grid(row=1, column=0, sticky="w", pady=4)
        model_var = tk.StringVar(value="small · Chuẩn & Cân bằng (Khuyên dùng)")
        model_menu = ctk.CTkOptionMenu(
            grid_stt, variable=model_var,
            values=[
                "base · Rất nhanh (~vài giây)",
                "small · Chuẩn & Cân bằng (Khuyên dùng)",
                "medium · Chính xác cao",
                "large-v3 · Tốt nhất (Cần GPU)",
                "tiny · Siêu nhẹ",
            ],
            height=28
        )
        model_menu.grid(row=1, column=1, sticky="ew", padx=(8, 0), pady=4)

        # 3. Tùy chọn phong cách CapCut
        f_opt = _card(scroll1)
        f_opt.pack(fill="x", pady=(0, 10))
        _sec(f_opt, "✨ TÙY CHỌN PHONG CÁCH CAPCUT VIRAL")

        opt_short_var = tk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            f_opt, text="Tự động ngắt dòng ngắn 2–4 từ/dòng (Chuẩn phong cách TikTok/Shorts)",
            variable=opt_short_var, font=("Arial", 11)
        ).pack(anchor="w", padx=14, pady=4)

        opt_emoji_var = tk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            f_opt, text="Tự động chèn Emoji sinh động theo ngữ cảnh câu",
            variable=opt_emoji_var, font=("Arial", 11)
        ).pack(anchor="w", padx=14, pady=4)

        # Thanh tiến độ và log
        bar_stt = ctk.CTkProgressBar(scroll1, height=8, progress_color=C["accent"])
        bar_stt.set(0)
        bar_stt.pack(fill="x", padx=4, pady=(6, 2))

        lbl_status = ctk.CTkLabel(
            scroll1, text="Sẵn sàng tạo phụ đề...", font=("Arial", 10), text_color=C["dim"], anchor="w"
        )
        lbl_status.pack(fill="x", padx=6, pady=(0, 8))

        btn_run_stt = ctk.CTkButton(
            scroll1, text="🚀 BẮT ĐẦU TẠO PHỤ ĐỀ (AUTO CAPTIONS)", height=36, corner_radius=8,
            fg_color=C["accent"], hover_color=C.get("blue_h", C["accent"]), text_color="#06232A",
            font=("Arial", 12, "bold")
        )
        btn_run_stt.pack(fill="x", pady=(2, 8))

        def _on_run_stt():
            chosen = src_choice.get()
            if chosen == "video":
                target_file = self._s4_video.get().strip() if hasattr(self, "_s4_video") else ""
            elif chosen == "audio":
                target_file = self._s4_audio.get().strip() if hasattr(self, "_s4_audio") else ""
            else:
                target_file = custom_file.get().strip()

            if not target_file or not os.path.isfile(target_file):
                messagebox.showwarning(
                    "Thiếu file nguồn",
                    f"Chưa có file nguồn hợp lệ để nhận diện! Vui lòng chọn file video hoặc audio."
                )
                return

            btn_run_stt.configure(state="disabled", text="⏳ Đang phân tích âm thanh & nhận diện...")
            bar_stt.set(0.15)
            lbl_status.configure(text="Đang nạp mô hình Faster-Whisper...")

            raw_model = model_var.get().split()[0]
            raw_lang = lang_var.get().split()[0]
            lang_code = None if raw_lang == "auto" else raw_lang
            do_short = opt_short_var.get()
            do_emoji = opt_emoji_var.get()

            def _worker():
                try:
                    stem = os.path.splitext(target_file)[0]
                    out_srt = f"{stem}_autocap.srt"

                    def _log(msg):
                        self.after(0, lambda m=msg: lbl_status.configure(text=m))

                    self.after(0, lambda: bar_stt.set(0.35))
                    subs, detected_lang = run_stt(
                        target_file, out_srt,
                        whisper_model=raw_model,
                        language=lang_code,
                        log_fn=_log,
                    )

                    self.after(0, lambda: bar_stt.set(0.75))
                    if do_short and os.path.isfile(out_srt):
                        _log("Đang ngắt dòng ngắn 2-4 từ phong cách CapCut...")
                        out_srt, _, _ = split_srt_to_short_phrases(out_srt, out_srt)

                    if do_emoji and os.path.isfile(out_srt):
                        _log("Đang chèn Emoji sinh động...")
                        out_srt, _ = add_auto_emojis_to_srt(out_srt, out_srt)

                    self.after(0, lambda: bar_stt.set(1.0))

                    def _done():
                        self._tl_load_srt(out_srt)
                        self._s4_srt.set(out_srt)
                        self._tl_redraw_canvas()
                        lbl_status.configure(text=f"✅ Hoàn tất! Đã nạp {len(subs)} câu phụ đề.")
                        btn_run_stt.configure(state="normal", text="🚀 BẮT ĐẦU TẠO PHỤ ĐỀ (AUTO CAPTIONS)")
                        messagebox.showinfo(
                            "Thành công",
                            f"✅ Đã tạo thành công phụ đề từ âm thanh và nạp lên Timeline!\n"
                            f"• Số câu: {len(subs)}\n"
                            f"• Ngôn ngữ: {detected_lang}\n"
                            f"• File SRT: {os.path.basename(out_srt)}"
                        )
                        win.destroy()

                    self.after(0, _done)

                except Exception as ex:
                    def _err(e=ex):
                        btn_run_stt.configure(state="normal", text="🚀 BẮT ĐẦU TẠO PHỤ ĐỀ (AUTO CAPTIONS)")
                        lbl_status.configure(text=f"❌ Lỗi: {e}")
                        messagebox.showerror("Lỗi nhận diện", f"Không thể tạo phụ đề: {e}")
                    self.after(0, _err)

            threading.Thread(target=_worker, daemon=True).start()

        btn_run_stt.configure(command=_on_run_stt)

        # ── TAB 2: Text to Subtitles (Dán kịch bản) ───────────────────────────
        scroll2 = ctk.CTkFrame(tab_text, fg_color="transparent")
        scroll2.pack(fill="both", expand=True)

        ctk.CTkLabel(
            scroll2, text="Dán kịch bản văn bản vào ô dưới (mỗi dòng là một câu phụ đề):",
            font=("Arial", 11), text_color=C["text2"]
        ).pack(anchor="w", pady=(0, 4))

        txt_script = ctk.CTkTextbox(
            scroll2, height=180, font=("Arial", 11), fg_color=C["card2"],
            border_color=C["border"], border_width=1
        )
        txt_script.pack(fill="both", expand=True, pady=(0, 6))

        lbl_count = ctk.CTkLabel(
            scroll2, text="Số câu phát hiện: 0 câu", font=("Arial", 10), text_color=C["dim"], anchor="w"
        )
        lbl_count.pack(fill="x", pady=(0, 6))

        def _update_script_count(_e=None):
            raw = txt_script.get("1.0", "end")
            lines = [l.strip() for l in raw.splitlines() if l.strip()]
            lbl_count.configure(text=f"Số câu phát hiện: {len(lines)} câu")

        txt_script.bind("<KeyRelease>", _update_script_count)

        # Cấu hình mốc thời gian
        f_timing = _card(scroll2)
        f_timing.pack(fill="x", pady=(0, 8))
        _sec(f_timing, "⏱ CÁCH CHIA MỐC THỜI GIAN")

        time_mode_var = tk.StringVar(value="even")

        rb_even = ctk.CTkRadioButton(
            f_timing, text="Chia đều theo tổng thời lượng Video trên Timeline",
            variable=time_mode_var, value="even", font=("Arial", 11)
        )
        rb_even.pack(anchor="w", padx=14, pady=3)

        row_fixed = ctk.CTkFrame(f_timing, fg_color="transparent")
        row_fixed.pack(fill="x", padx=14, pady=3)

        rb_fixed = ctk.CTkRadioButton(
            row_fixed, text="Thời lượng cố định mỗi câu:",
            variable=time_mode_var, value="fixed", font=("Arial", 11)
        )
        rb_fixed.pack(side="left")

        sp_dur = ctk.CTkEntry(row_fixed, width=54, height=24, font=("Consolas", 11))
        sp_dur.insert(0, "2.5")
        sp_dur.pack(side="left", padx=6)

        ctk.CTkLabel(row_fixed, text="giây/câu (bắt đầu từ Playhead)", font=("Arial", 10), text_color=C["dim"]).pack(side="left")

        opt_txt_emoji = tk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            scroll2, text="Tự động chèn Emoji sinh động theo ngữ cảnh",
            variable=opt_txt_emoji, font=("Arial", 11)
        ).pack(anchor="w", padx=4, pady=3)

        btn_apply_script = ctk.CTkButton(
            scroll2, text="✨ CHÈN PHỤ ĐỀ VÀO TIMELINE", height=36, corner_radius=8,
            fg_color=C["accent"], hover_color=C.get("blue_h", C["accent"]), text_color="#06232A",
            font=("Arial", 12, "bold")
        )
        btn_apply_script.pack(fill="x", pady=(6, 8))

        def _on_apply_script():
            raw = txt_script.get("1.0", "end")
            lines = [l.strip() for l in raw.splitlines() if l.strip()]
            if not lines:
                messagebox.showwarning("Chưa nhập văn bản", "Vui lòng nhập hoặc dán ít nhất 1 dòng kịch bản!")
                return

            mode = time_mode_var.get()
            items = []

            if mode == "even":
                vid_dur = 0.0
                if hasattr(self, "_tl_widget"):
                    v_clips = [c for c in self._tl_widget._clips if c.track == "video"]
                    if v_clips:
                        vid_dur = max(c.end for c in v_clips)
                    else:
                        vid_dur = self._tl_widget._total

                if vid_dur <= 0.0:
                    vid_dur = len(lines) * 2.5

                step = vid_dur / len(lines)
                for i, text in enumerate(lines):
                    s = i * step
                    e = (i + 1) * step - 0.05
                    items.append((s, max(s + 0.5, e), text))
            else:
                try:
                    dur_val = float(sp_dur.get().strip())
                except Exception:
                    dur_val = 2.5
                start_p = getattr(self._tl_widget, "_playhead", 0.0) if hasattr(self, "_tl_widget") else 0.0
                cur_t = start_p
                for text in lines:
                    s = cur_t
                    e = s + dur_val
                    items.append((s, e, text))
                    cur_t = e + 0.05

            temp_srt = os.path.join(tempfile.gettempdir(), f"script_sub_{int(time.time())}.srt")
            subs = pysubs2.SSAFile()
            for s, e, txt in items:
                subs.append(pysubs2.SSAEvent(start=int(s * 1000), end=int(e * 1000), text=txt))
            subs.save(temp_srt, encoding="utf-8")

            if opt_txt_emoji.get():
                try:
                    temp_srt, _ = add_auto_emojis_to_srt(temp_srt, temp_srt)
                except Exception:
                    pass

            self._tl_load_srt(temp_srt)
            self._s4_srt.set(temp_srt)
            self._tl_redraw_canvas()

            messagebox.showinfo(
                "Thành công",
                f"✅ Đã tạo {len(items)} câu phụ đề từ kịch bản và nạp lên Timeline!"
            )
            win.destroy()

        btn_apply_script.configure(command=_on_apply_script)

    def _tl_load_logo(self, path: str):
        if not path or not os.path.isfile(path):
            return
        dur = 60.0
        if hasattr(self, "_tl_widget"):
            vid_clips = [c for c in self._tl_widget._clips if c.track == "video"]
            if vid_clips:
                dur = max(c.end for c in vid_clips)
            else:
                video_p = self._s4_video.get().strip() if hasattr(self, "_s4_video") else ""
                if video_p and os.path.isfile(video_p):
                    ffprobe = self.cfg.get("ffprobe_path", "ffprobe")
                    vdur = _get_duration(ffprobe, video_p)
                    if vdur > 0:
                        dur = vdur
                else:
                    sub_clips = self._tl_widget.get_subtitle_clips()
                    if sub_clips:
                        dur = max(c.end for c in sub_clips)
            self._tl_widget.set_image(os.path.basename(path), dur)
            self._s4_log(f"✔ Logo/Ảnh: {os.path.basename(path)} ({dur:.1f}s)")
        if hasattr(self, "_tl_render_preview"):
            self._tl_render_preview()
        elif hasattr(self, "_tl_redraw_canvas"):
            self._tl_redraw_canvas()

    def _tl_sync_all(self):
        """Đồng bộ lại Timeline từ các ô Video/SRT/Audio/BGM/Logo hiện tại."""
        video = self._s4_video.get().strip()
        srt   = self._s4_srt.get().strip()
        audio = self._s4_audio.get().strip()
        bgm   = getattr(self, "_s4_bgm_file", None)
        bgm_p = bgm.get().strip() if bgm else ""
        logo  = self._s4_logo.get().strip() if hasattr(self, "_s4_logo") else ""
        if not any([video, srt, audio, bgm_p, logo]):
            self._s4_log("⚠ Chưa có video/SRT/audio/BGM/Logo nào để đồng bộ.")
            return
        if video: self._tl_load_video(video)
        if audio: self._tl_load_audio(audio)
        if srt:   self._tl_load_srt(srt)
        if bgm_p: self._tl_load_bgm(bgm_p)
        if logo:  self._tl_load_logo(logo)

    def _tl_apply_to_step4(self):
        """Export SRT đã chỉnh trên Timeline, ghi ra file mới, rồi điền lại vào ô SRT."""
        subs = self._tl_widget.get_subtitle_clips()
        if not subs:
            self._s4_log("⚠ Timeline chưa có phụ đề nào để lưu.")
            return

        base_srt = self._s4_srt.get().strip()
        if base_srt:
            out_path = os.path.splitext(base_srt)[0] + "_edited.srt"
        else:
            out_path = filedialog.asksaveasfilename(
                defaultextension=".srt", filetypes=[("SRT", "*.srt")],
                title="Lưu SRT đã chỉnh từ Timeline", parent=self,
            )
            if not out_path:
                return
            _focus_after(self)

        n = self._tl_widget.export_srt(out_path)
        self._s4_srt.set(out_path)
        self._s4_log(f"✅ Đã ghi {n} dòng → {out_path} và cập nhật vào ô SRT.")

    def _tl_render_preview(self):
        """Vẽ lại khung xem trước (preview): trích khung hình thật từ video tại
        thời điểm đang chọn trên Timeline, rồi vẽ đè style phụ đề hiện tại lên trên.

        Việc trích khung hình (gọi ffmpeg) luôn chạy NỀN — không block UI —
        và được cache theo (video_path, timestamp) để tránh gọi ffmpeg lặp lại
        mỗi khi người dùng chỉ đổi màu chữ/font (không đổi thời điểm xem)."""
        if not hasattr(self, "_tl_preview_cv"):
            return
        # Đang ở chế độ PLAY (canvas bị ẩn) -> khỏi tốn ffmpeg trích khung hình;
        # vào lại chế độ EDIT sẽ vẽ ngay (_tl_on_preview_mode).
        _p = getattr(self, "_tl_panel", None)
        if _p is not None and not _p.edit_mode:
            return

        clip = self._tl_preview_clip
        video_path = self._s4_video.get().strip()

        # Xác định thời điểm cần xem: ưu tiên clip phụ đề đang chọn,
        # nếu không thì dùng vị trí playhead hiện tại trên Timeline.
        if clip is not None and clip.track == "subtitle":
            t = clip.start
            info_text = f"⏱ {_tl_ts_short(clip.start)} → {_tl_ts_short(clip.end)}"
        elif hasattr(self, "_tl_widget"):
            t = self._tl_widget._playhead
            info_text = f"⏱ {_tl_ts_short(t)} (playhead)"
        else:
            t = 0.0
            info_text = "(click vào clip hoặc playhead trên Timeline)"

        self._tl_preview_info.configure(text=info_text)

        # Trích khung hình nền nếu: có video hợp lệ + timestamp đổi so với
        # lần trích trước + không có lệnh trích nào đang chạy dở.
        cache_key = (video_path, round(t, 1))
        if (video_path and os.path.isfile(video_path)
                and cache_key != self._tl_frame_cache_key
                and not self._tl_frame_busy):
            self._tl_frame_busy = True
            threading.Thread(
                target=self._tl_extract_frame_bg, args=(video_path, t, cache_key),
                daemon=True, name="tl-frame-extract"
            ).start()

        self._tl_redraw_canvas()

    def _tl_extract_frame_bg(self, video_path, t, cache_key):
        """Chạy NỀN: gọi ffmpeg trích khung hình, load bằng PIL. Không đụng UI trực tiếp."""
        tmp_path = os.path.join(tempfile.gettempdir(), "vmp_preview_frame.jpg")
        ffmpeg = self.cfg.get("ffmpeg_path", "ffmpeg")
        img = None
        try:
            if extract_frame(ffmpeg, video_path, t, tmp_path):
                img = Image.open(tmp_path).convert("RGB")
                img.load()  # đọc hết dữ liệu ngay, tránh lazy-load lỗi sau khi file tạm bị ghi đè
        except Exception:
            img = None
        self.after(0, self._tl_apply_frame, img, cache_key)

    def _tl_apply_frame(self, img, cache_key):
        """Chạy trên main thread (qua self.after): cập nhật ảnh đã trích + vẽ lại."""
        self._tl_frame_busy = False
        if img is not None:
            self._tl_frame_img = img
            self._tl_frame_cache_key = cache_key
        self._tl_redraw_canvas()

    def _on_video_layout_change(self):
        if not hasattr(self, "_s4_video_fit"):
            return
        val = self._s4_video_fit.get()
        fit_m = "fill" if ("Fill" in val or "Lấp đầy" in val or val == "fill") else "fit"
        self.cfg["video_fit_mode"] = fit_m
        try:
            if hasattr(self, "_s4_video_zoom_sl"):
                self.cfg["video_zoom"] = round(float(self._s4_video_zoom_sl.get()), 2)
            if hasattr(self, "_s4_video_pan_x_sl"):
                self.cfg["video_pan_x"] = round(float(self._s4_video_pan_x_sl.get()), 1)
            if hasattr(self, "_s4_video_pan_y_sl"):
                self.cfg["video_pan_y"] = round(float(self._s4_video_pan_y_sl.get()), 1)
            save_config(self.cfg)
        except Exception:
            pass

    def _tl_canvas_motion(self, event):
        """Khi rê chuột qua Subtitle hoặc Logo, đổi con trỏ thành mũi tên 4 chiều (fleur) báo hiệu kéo thả được."""
        if getattr(self, "_tl_drag_target", None):
            return
        cv = getattr(self, "_tl_preview_cv", None)
        if not cv:
            return
        on_target = False
        if getattr(self, "_tl_sub_bbox", None):
            x0, y0, x1, y1 = self._tl_sub_bbox
            if x0 <= event.x <= x1 and y0 <= event.y <= y1:
                on_target = True
        if not on_target and getattr(self, "_tl_logo_bbox", None):
            x0, y0, x1, y1 = self._tl_logo_bbox
            if x0 <= event.x <= x1 and y0 <= event.y <= y1:
                on_target = True
        try:
            cv.configure(cursor="fleur" if on_target else "")
        except Exception:
            pass

    def _tl_redraw_canvas(self):
        """Vẽ canvas xem trước trực quan (Live Preview):
        - Video: hiển thị khung hình thật theo chế độ Vừa khung (fit) / Lấp đầy (fill), kèm Zoom và Pan X/Y.
        - Logo: hiển thị ảnh logo thật (hoặc placeholder) kèm khung kéo thả trực quan.
        - Subtitle: hiển thị phụ đề với font, màu, viền, nền box và khung kéo thả tự do.
        Đồng bộ cho cả Canvas chính và Cửa sổ Pop-out lớn (nếu đang mở).
        """
        if getattr(self, "_tl_preview_cv", None):
            self._draw_preview_surface(self._tl_preview_cv, is_popout=False)
        if getattr(self, "_popout_canvas", None) and getattr(self, "_popout_win", None):
            try:
                if self._popout_win.winfo_exists():
                    self._draw_preview_surface(self._popout_canvas, is_popout=True)
            except Exception:
                pass

    def _draw_preview_surface(self, cv, is_popout=False):
        cv.delete("all")
        PW = cv.winfo_width()
        PH = cv.winfo_height()
        if PW <= 1 or PH <= 1:
            try:
                PW = int(cv.cget("width"))
                PH = int(cv.cget("height"))
            except Exception:
                PW, PH = 0, 0
        if PW <= 1 or PH <= 1:
            return

        bg_hex = (self._s4_bg.get().strip() or "3a3a3a").lstrip("#") if hasattr(self, "_s4_bg") else "3a3a3a"
        bg_color = f"#{bg_hex}" if len(bg_hex) == 6 else "#3a3a3a"
        try:
            cv.create_rectangle(0, 0, PW, PH, fill=bg_color, outline="")
        except Exception:
            cv.create_rectangle(0, 0, PW, PH, fill="#3a3a3a", outline="")

        # ── 1. Khung hình video (Fit / Fill / Zoom / Pan) ─────────────────────
        if self._tl_frame_img is not None:
            try:
                img = self._tl_frame_img
                iw, ih = img.size
                fit_val = self._s4_video_fit.get() if hasattr(self, "_s4_video_fit") else "fit"
                is_fill = ("Fill" in fit_val or "Lấp đầy" in fit_val or fit_val == "fill")
                zoom = float(self._s4_video_zoom_sl.get()) if hasattr(self, "_s4_video_zoom_sl") else 1.0
                pan_x = float(self._s4_video_pan_x_sl.get()) if hasattr(self, "_s4_video_pan_x_sl") else 50.0
                pan_y = float(self._s4_video_pan_y_sl.get()) if hasattr(self, "_s4_video_pan_y_sl") else 50.0

                if is_fill:
                    base_scale = max(PW / iw, PH / ih)
                else:
                    base_scale = min(PW / iw, PH / ih)

                scale = max(0.01, base_scale * zoom)
                nw, nh = max(1, int(iw * scale)), max(1, int(ih * scale))
                resized = img.resize((nw, nh), Image.LANCZOS)

                # Live Preview: Mô phỏng lật gương ngang nếu bật Anti-Copyright Hflip
                if hasattr(self, "_s4_anticp_enabled") and bool(self._s4_anticp_enabled.get()):
                    if hasattr(self, "_s4_anticp_hflip") and bool(self._s4_anticp_hflip.get()):
                        resized = resized.transpose(Image.FLIP_LEFT_RIGHT)

                # Ghép chính xác vào khung canvas (PW, PH) theo pan_x, pan_y
                canvas_frame = Image.new("RGB", (PW, PH), bg_color)
                cx = int(PW / 2.0 - (pan_x / 100.0 - 0.5) * max(0, nw - PW))
                cy = int(PH / 2.0 - (pan_y / 100.0 - 0.5) * max(0, nh - PH))
                paste_x = cx - nw // 2
                paste_y = cy - nh // 2
                canvas_frame.paste(resized, (paste_x, paste_y))
                photo = ImageTk.PhotoImage(canvas_frame)
                if is_popout:
                    self._popout_frame_photo = photo
                else:
                    self._tl_frame_photo = photo
                cv.create_image(0, 0, image=photo, anchor="nw")
            except Exception:
                pass

        # ── 2. Logo: Ảnh thật hoặc khung viền kéo thả ─────────────────────────
        if is_popout:
            self._popout_logo_bbox = None
        else:
            self._tl_logo_bbox = None
        logo_path = self._s4_logo.get().strip() if hasattr(self, "_s4_logo") else ""
        has_logo_file = bool(logo_path and os.path.isfile(logo_path))

        pos_mode = self._s4_logo_pos.get() if hasattr(self, "_s4_logo_pos") else "bottom"

        try:
            scale_logo = float(self._s4_logo_sl.get())
        except Exception:
            scale_logo = 0.25
        lw = max(24, int(PW * scale_logo))
        lh = max(18, int(lw * 0.5))

        loaded_logo_img = None
        if has_logo_file:
            try:
                loaded_logo_img = Image.open(logo_path).convert("RGBA")
                orig_w, orig_h = loaded_logo_img.size
                if orig_w > 0 and orig_h > 0:
                    lh = max(12, int(lw * (orig_h / orig_w)))
            except Exception:
                loaded_logo_img = None

        if pos_mode == "custom":
            lx = self._tl_logo_pos_free["x"] / 100.0 * PW
            ly = self._tl_logo_pos_free["y"] / 100.0 * PH
        elif pos_mode == "top":
            lx = PW / 2.0
            ly = lh / 2.0 + 12
        elif pos_mode == "top-left":
            lx = lw / 2.0 + 12
            ly = lh / 2.0 + 12
        elif pos_mode == "top-right":
            lx = PW - lw / 2.0 - 12
            ly = lh / 2.0 + 12
        else:  # bottom
            lx = PW / 2.0
            ly = PH - lh / 2.0 - 18

        x0, y0, x1, y1 = lx - lw / 2.0, ly - lh / 2.0, lx + lw / 2.0, ly + lh / 2.0
        lpad = 6
        if is_popout:
            self._popout_logo_bbox = (x0 - lpad, y0 - lpad, x1 + lpad, y1 + lpad)
        else:
            self._tl_logo_bbox = (x0 - lpad, y0 - lpad, x1 + lpad, y1 + lpad)

        # Vẽ ảnh logo thật nếu có
        if loaded_logo_img is not None:
            try:
                resized_logo = loaded_logo_img.resize((lw, lh), Image.LANCZOS)
                photo_logo = ImageTk.PhotoImage(resized_logo)
                if is_popout:
                    self._popout_logo_photo = photo_logo
                else:
                    self._tl_logo_photo = photo_logo
                cv.create_image(lx, ly, image=photo_logo, anchor="center")
            except Exception:
                pass
        elif pos_mode == "custom" or not has_logo_file:
            cv.create_text(lx, ly, text="LOGO", fill=C["amber"], font=("Arial", 9, "bold"))

        cv.create_rectangle(x0, y0, x1, y1, outline=C["amber"], width=1, dash=(4, 3))
        for hx, hy in [(x0, y0), (x1, y0), (x0, y1), (x1, y1)]:
            cv.create_rectangle(hx - 3, hy - 3, hx + 3, hy + 3, fill=C["amber"], outline="")

        # ── 3. Subtitle: Phụ đề & Kéo thả tự do ──────────────────────────────
        clip = self._tl_preview_clip
        sample_text = "Phụ đề mẫu (Kéo thả tự do)"
        sub_text = None
        if clip and getattr(clip, "track", "") == "subtitle" and getattr(clip, "text", ""):
            sub_text = clip.text
        elif hasattr(self, "_tl_widget"):
            sub_clips = self._tl_widget.get_subtitle_clips()
            if sub_clips:
                cur_t = getattr(self._tl_widget, "_playhead", 0.0)
                hit = next((c for c in sub_clips if c.start <= cur_t <= c.end), None)
                if hit and hit.text:
                    sub_text = hit.text
                elif not sub_text and sub_clips[0].text:
                    sub_text = sub_clips[0].text
        text = sub_text or sample_text

        font_name = self._s4_font.get() or "Cordelia" if hasattr(self, "_s4_font") else "Cordelia"
        try:
            size_pt = int(self._s4_size_var.get())
        except Exception:
            size_pt = 28
        scale = PW / float(self._tl_out_size()[0])
        px_size = max(8, int(size_pt * scale * 2.0))

        primary = self._s4_pc.get() or "#FFFFFF" if hasattr(self, "_s4_pc") else "#FFFFFF"
        outline = self._s4_oc.get() or "#000000" if hasattr(self, "_s4_oc") else "#000000"
        bold = bool(self._s4_bold.get()) if hasattr(self, "_s4_bold") else False

        align_label = self._s4_align.get() if hasattr(self, "_s4_align") else "2·Giữa-dưới"
        free_mode = align_label.startswith("5")
        if free_mode:
            anchor = "s"
            x = self._tl_sub_pos["x"] / 100.0 * PW
            y = self._tl_sub_pos["y"] / 100.0 * PH
            justify = "center"
        elif align_label.startswith("8"):
            anchor, x, y, justify = "n", PW // 2, 10, "center"
        elif align_label.startswith("1"):
            anchor, x, y, justify = "sw", 10, PH - 12, "left"
        elif align_label.startswith("3"):
            anchor, x, y, justify = "se", PW - 10, PH - 12, "right"
        else:
            anchor, x, y, justify = "s", PW // 2, PH - 12, "center"

        fnt = (font_name, px_size, "bold" if bold else "normal")

        if hasattr(self, "_s4_bgbox") and bool(self._s4_bgbox.get()):
            _probe_id = cv.create_text(x, y, text=text, font=fnt, anchor=anchor,
                                        width=PW - 16, justify=justify)
            probe_bbox = cv.bbox(_probe_id)
            cv.delete(_probe_id)
            if probe_bbox:
                pad = max(4, int(px_size * 0.25))
                bx0, by0, bx1, by1 = probe_bbox[0] - pad, probe_bbox[1] - pad, probe_bbox[2] + pad, probe_bbox[3] + pad
                bb_hex = "#" + (self._s4_bgbox_color.get() or "#000000").lstrip("#")
                try:
                    bb_opacity = float(self._s4_bgbox_opacity_sl.get())
                except Exception:
                    bb_opacity = 0.5
                blended = _blend_hex_preview(bb_hex, bg_color, bb_opacity)
                cv.create_rectangle(bx0, by0, bx1, by1, fill=blended, outline="")

        for dx, dy in [(-1, -1), (1, -1), (-1, 1), (1, 1), (0, -1), (0, 1), (-1, 0), (1, 0)]:
            cv.create_text(x + dx, y + dy, text=text, fill=outline, font=fnt,
                           anchor=anchor, width=PW - 16, justify=justify)
        text_id = cv.create_text(x, y, text=text, fill=primary, font=fnt,
                                  anchor=anchor, width=PW - 16, justify=justify)

        bbox = cv.bbox(text_id)
        if bbox:
            spad = 10
            sx0, sy0, sx1, sy1 = bbox[0] - spad, bbox[1] - spad, bbox[2] + spad, bbox[3] + spad
            if is_popout:
                self._popout_sub_bbox = (sx0, sy0, sx1, sy1)
            else:
                self._tl_sub_bbox = (sx0, sy0, sx1, sy1)
            if free_mode:
                cv.create_rectangle(sx0, sy0, sx1, sy1, outline=C["purple"], width=1, dash=(4, 3))
                for hx, hy in [(sx0, sy0), (sx1, sy0), (sx0, sy1), (sx1, sy1)]:
                    cv.create_oval(hx - 3, hy - 3, hx + 3, hy + 3, fill=C["purple"], outline="")

    # ── Kéo thả tự do (Live Preview): mouse handlers cho self._tl_preview_cv ──
    def _tl_drag_start(self, event):
        self._tl_drag_target = None
        cv = getattr(self, "_tl_preview_cv", None)
        if not cv:
            return
        PW = cv.winfo_width()
        PH = cv.winfo_height()
        if PW <= 1 or PH <= 1:
            try:
                PW = int(cv.cget("width"))
                PH = int(cv.cget("height"))
            except Exception:
                PW, PH = 0, 0

        # Ưu tiên Subtitle:
        if getattr(self, "_tl_sub_bbox", None):
            x0, y0, x1, y1 = self._tl_sub_bbox
            if x0 <= event.x <= x1 and y0 <= event.y <= y1:
                self._tl_drag_target = "sub"
                if hasattr(self, "_s4_align") and not self._s4_align.get().startswith("5"):
                    self._s4_align.set("5·Tự do (kéo thả)")
                if PW > 1 and PH > 1:
                    self._tl_sub_pos["x"] = max(0.0, min(100.0, event.x / PW * 100.0))
                    self._tl_sub_pos["y"] = max(0.0, min(100.0, event.y / PH * 100.0))
                cv.configure(cursor="fleur")
                self._tl_redraw_canvas()
                return

        # Hit-test Logo:
        if getattr(self, "_tl_logo_bbox", None):
            x0, y0, x1, y1 = self._tl_logo_bbox
            if x0 <= event.x <= x1 and y0 <= event.y <= y1:
                self._tl_drag_target = "logo"
                if hasattr(self, "_s4_logo_pos") and self._s4_logo_pos.get() != "custom":
                    self._s4_logo_pos.set("custom")
                PW = cv.winfo_width()
                PH = cv.winfo_height()
                if PW > 1 and PH > 1:
                    self._tl_logo_pos_free["x"] = max(0.0, min(100.0, event.x / PW * 100.0))
                    self._tl_logo_pos_free["y"] = max(0.0, min(100.0, event.y / PH * 100.0))
                cv.configure(cursor="fleur")
                self._tl_redraw_canvas()
                return

    def _tl_drag_move(self, event):
        if not getattr(self, "_tl_drag_target", None):
            return
        cv = self._tl_preview_cv
        PW = cv.winfo_width()
        PH = cv.winfo_height()
        if PW <= 1 or PH <= 1:
            try:
                PW = int(cv.cget("width"))
                PH = int(cv.cget("height"))
            except Exception:
                return
        if PW <= 1 or PH <= 1:
            return
        x_pct = max(0.0, min(100.0, event.x / PW * 100.0))
        y_pct = max(0.0, min(100.0, event.y / PH * 100.0))
        if self._tl_drag_target == "sub":
            self._tl_sub_pos["x"] = x_pct
            self._tl_sub_pos["y"] = y_pct
        elif self._tl_drag_target == "logo":
            self._tl_logo_pos_free["x"] = x_pct
            self._tl_logo_pos_free["y"] = y_pct
        self._tl_redraw_canvas()

    def _tl_drag_end(self, event):
        if not getattr(self, "_tl_drag_target", None):
            return
        target = self._tl_drag_target
        self._tl_drag_target = None
        try:
            self._tl_preview_cv.configure(cursor="")
        except Exception:
            pass
        if target == "sub":
            self.cfg["sub_pos_x_pct"] = self._tl_sub_pos["x"]
            self.cfg["sub_pos_y_pct"] = self._tl_sub_pos["y"]
            self.cfg["sub_free_pos"]  = True
        elif target == "logo":
            self.cfg["logo_pos_x_pct"] = self._tl_logo_pos_free["x"]
            self.cfg["logo_pos_y_pct"] = self._tl_logo_pos_free["y"]
            self.cfg["logo_position"] = "custom"
        try:
            save_config(self.cfg)
        except Exception:
            pass
        self._tl_redraw_canvas()

    # ── Kéo thả tự do trên Cửa sổ lớn (Pop-out Canvas mouse handlers) ──────────
    def _popout_drag_start(self, event):
        self._popout_drag_target = None
        cv = getattr(self, "_popout_canvas", None)
        PW = cv.winfo_width() if cv else 0
        PH = cv.winfo_height() if cv else 0
        if PW <= 1 or PH <= 1:
            try:
                PW = int(cv.cget("width")) if cv else 0
                PH = int(cv.cget("height")) if cv else 0
            except Exception:
                PW, PH = 0, 0
        if getattr(self, "_popout_sub_bbox", None):
            x0, y0, x1, y1 = self._popout_sub_bbox
            if x0 <= event.x <= x1 and y0 <= event.y <= y1:
                self._popout_drag_target = "sub"
                if hasattr(self, "_s4_align") and not self._s4_align.get().startswith("5"):
                    self._s4_align.set("5·Tự do (kéo thả)")
                if PW > 1 and PH > 1:
                    self._tl_sub_pos["x"] = max(0.0, min(100.0, event.x / PW * 100.0))
                    self._tl_sub_pos["y"] = max(0.0, min(100.0, event.y / PH * 100.0))
                if cv:
                    cv.configure(cursor="fleur")
                self._tl_redraw_canvas()
                return
        if getattr(self, "_popout_logo_bbox", None):
            x0, y0, x1, y1 = self._popout_logo_bbox
            if x0 <= event.x <= x1 and y0 <= event.y <= y1:
                self._popout_drag_target = "logo"
                if hasattr(self, "_s4_logo_pos") and self._s4_logo_pos.get() != "custom":
                    self._s4_logo_pos.set("custom")
                if PW > 1 and PH > 1:
                    self._tl_logo_pos_free["x"] = max(0.0, min(100.0, event.x / PW * 100.0))
                    self._tl_logo_pos_free["y"] = max(0.0, min(100.0, event.y / PH * 100.0))
                if cv:
                    cv.configure(cursor="fleur")
                self._tl_redraw_canvas()
                return

    def _popout_drag_move(self, event):
        if not getattr(self, "_popout_drag_target", None):
            return
        cv = getattr(self, "_popout_canvas", None)
        if not cv:
            return
        PW = cv.winfo_width()
        PH = cv.winfo_height()
        if PW <= 1 or PH <= 1:
            try:
                PW = int(cv.cget("width"))
                PH = int(cv.cget("height"))
            except Exception:
                return
        if PW <= 1 or PH <= 1:
            return
        x_pct = max(0.0, min(100.0, event.x / PW * 100.0))
        y_pct = max(0.0, min(100.0, event.y / PH * 100.0))
        if self._popout_drag_target == "sub":
            self._tl_sub_pos["x"] = x_pct
            self._tl_sub_pos["y"] = y_pct
        elif self._popout_drag_target == "logo":
            self._tl_logo_pos_free["x"] = x_pct
            self._tl_logo_pos_free["y"] = y_pct
        self._tl_redraw_canvas()

    def _popout_drag_end(self, event):
        if not getattr(self, "_popout_drag_target", None):
            return
        target = self._popout_drag_target
        self._popout_drag_target = None
        if getattr(self, "_popout_canvas", None):
            try:
                self._popout_canvas.configure(cursor="")
            except Exception:
                pass
        if target == "sub":
            self.cfg["sub_pos_x_pct"] = self._tl_sub_pos["x"]
            self.cfg["sub_pos_y_pct"] = self._tl_sub_pos["y"]
            self.cfg["sub_free_pos"]  = True
        elif target == "logo":
            self.cfg["logo_pos_x_pct"] = self._tl_logo_pos_free["x"]
            self.cfg["logo_pos_y_pct"] = self._tl_logo_pos_free["y"]
            self.cfg["logo_position"] = "custom"
        try:
            save_config(self.cfg)
        except Exception:
            pass
        self._tl_redraw_canvas()

    # ══════════════════════════════════════════════════════════════════════
    # 🖼️ ẢNH → VIDEO — dựng video từ 1/nhiều ảnh + audio + (tuỳ chọn) SRT
    # ══════════════════════════════════════════════════════════════════════
    def _build_image_render_tab(self):
        tab = self._page("🖼️ Ảnh → Video")
        self._img_list: list[str] = []
        self._img_cancel = False

        ctk.CTkLabel(
            tab, text="Dựng video từ 1 hoặc nhiều ảnh + audio (voiceover/Đọc Story) + phụ đề (tuỳ chọn).",
            font=("Arial", 12), text_color=C["muted"]
        ).pack(anchor="w", padx=10, pady=(10, 4))

        row = ctk.CTkFrame(tab, fg_color="transparent")
        row.pack(fill="both", expand=True, padx=8, pady=(2, 0))
        row.grid_columnconfigure(0, weight=2)
        row.grid_columnconfigure(1, weight=3)
        row.grid_rowconfigure(0, weight=1)

        # -- Cột trái: danh sách ảnh --
        imf = _card(row)
        imf.grid(row=0, column=0, sticky="nsew", padx=(0, 4))
        ihdr = ctk.CTkFrame(imf, fg_color="transparent")
        ihdr.pack(fill="x", padx=10, pady=(8, 2))
        ctk.CTkLabel(ihdr, text="ẢNH (1 hoặc nhiều)", font=("Courier New", 11, "bold"),
                     text_color=C["accent"]).pack(side="left")

        ibtns = ctk.CTkFrame(imf, fg_color="transparent")
        ibtns.pack(fill="x", padx=10, pady=(0, 6))
        ctk.CTkButton(ibtns, text="➕ Thêm ảnh", height=28, fg_color=C["blue"], hover_color=C["blue_h"],
                      command=self._img_add).pack(side="left", padx=(0, 6))
        ctk.CTkButton(ibtns, text="❌ Xoá cuối", height=28, fg_color=C["red"], hover_color=C["red_h"],
                      command=self._img_remove_last).pack(side="left", padx=6)
        ctk.CTkButton(ibtns, text="🗑 Xoá tất", height=28, fg_color=C["border"],
                      command=self._img_clear).pack(side="left", padx=6)

        self._img_box = ctk.CTkTextbox(imf, font=("Consolas", 11), fg_color=C["bg"],
                                        text_color=C["text2"], border_color=C["border"], border_width=1)
        self._img_box.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self._img_refresh_list()

        # -- Cột phải: audio/srt + cài đặt + chạy --
        sf = _card(row)
        sf.grid(row=0, column=1, sticky="nsew", padx=(4, 0))

        _sec(sf, "🎵 Audio & Phụ đề")
        self._img_audio = ctk.StringVar()
        af = ctk.CTkFrame(sf, fg_color=C["border"], corner_radius=6)
        af.pack(fill="x", padx=10, pady=3)
        ctk.CTkLabel(af, text="Audio:", font=("Courier New", 10, "bold"),
                     text_color=C["dim"], width=60).pack(side="left", padx=8, pady=7)
        ctk.CTkEntry(af, textvariable=self._img_audio,
                     placeholder_text="Chọn file .mp3/.wav (bắt buộc, hoặc để trống nếu dùng thời lượng cố định)",
                     fg_color=C["bg"], border_color=C["border"],
                     font=("Consolas", 10)).pack(side="left", fill="x", expand=True, padx=4)
        ctk.CTkButton(af, text="📂", width=36, fg_color=C["border"], hover_color=C["card"],
                      command=self._img_pick_audio).pack(side="right", padx=6)

        self._img_srt = ctk.StringVar()
        sf2 = ctk.CTkFrame(sf, fg_color=C["border"], corner_radius=6)
        sf2.pack(fill="x", padx=10, pady=3)
        ctk.CTkLabel(sf2, text="SRT:", font=("Courier New", 10, "bold"),
                     text_color=C["dim"], width=60).pack(side="left", padx=8, pady=7)
        ctk.CTkEntry(sf2, textvariable=self._img_srt,
                     placeholder_text="(Tuỳ chọn) — để trống nếu không cần phụ đề",
                     fg_color=C["bg"], border_color=C["border"],
                     font=("Consolas", 10)).pack(side="left", fill="x", expand=True, padx=4)
        ctk.CTkButton(sf2, text="📂", width=36, fg_color=C["border"], hover_color=C["card"],
                      command=self._img_pick_srt).pack(side="right", padx=6)
        ctk.CTkButton(sf2, text="✕", width=28, fg_color=C["border"], hover_color=C["card"],
                      command=lambda: self._img_srt.set("")).pack(side="right", padx=(0, 2))

        durf = ctk.CTkFrame(sf, fg_color="transparent")
        durf.pack(fill="x", padx=10, pady=(4, 2))
        ctk.CTkLabel(durf, text="Thời lượng cố định (giây, chỉ dùng khi KHÔNG có audio):",
                     font=("Arial", 9), text_color=C["dim"], wraplength=280, justify="left").pack(anchor="w")
        self._img_fixed_dur = ctk.CTkEntry(durf, width=80, fg_color=C["bg"],
                                            border_color=C["border"], font=("Consolas", 10))
        self._img_fixed_dur.insert(0, "0")
        self._img_fixed_dur.pack(anchor="w", pady=(2, 0))

        _sec(sf, "🎨 Hiệu ứng & Đầu ra")
        fmf = ctk.CTkFrame(sf, fg_color="transparent")
        fmf.pack(fill="x", padx=10, pady=(0, 4))
        ctk.CTkLabel(fmf, text="Khung ảnh:", font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(0, 6))
        self._img_fit_mode = ctk.CTkComboBox(
            fmf, values=["Cắt lấp đầy (Crop 9:16)", "Vừa khung + nền màu (Pad)"],
            width=200, height=26, fg_color=C["bg"], border_color=C["border"]
        )
        self._img_fit_mode.set("Cắt lấp đầy (Crop 9:16)")
        self._img_fit_mode.pack(side="left")
        kbf = ctk.CTkFrame(sf, fg_color="transparent")
        kbf.pack(fill="x", padx=10, pady=(0, 2))
        self._img_ken_burns = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(kbf, text="Ken Burns (zoom/pan nhẹ, đỡ tĩnh nhàm)",
                         variable=self._img_ken_burns, font=("Arial", 11)).pack(anchor="w")

        # -- Style phụ đề riêng cho tab này (font / cỡ chữ / khoảng cách đáy...) --
        _sec(sf, "📝 Style phụ đề")
        isr1 = ctk.CTkFrame(sf, fg_color="transparent"); isr1.pack(fill="x", padx=10, pady=3)
        ctk.CTkLabel(isr1, text="Font:", font=("Arial", 10), text_color=C["muted"]).pack(side="left")
        self._img_font = ctk.CTkComboBox(isr1, values=FONTS, width=110, height=26,
                                          fg_color=C["bg"], border_color=C["border"])
        self._img_font.set(self.cfg.get("font_name", "Cordelia"))
        self._img_font.pack(side="left", padx=(4, 14))

        ctk.CTkLabel(isr1, text="Cỡ:", font=("Arial", 10), text_color=C["muted"]).pack(side="left")
        isz_f = ctk.CTkFrame(isr1, fg_color="transparent"); isz_f.pack(side="left", padx=(4, 0))
        ctk.CTkButton(isz_f, text="−", width=22, height=22, fg_color=C["border"], hover_color=C["card"],
                      command=lambda: self._adj_img_size(-1)).pack(side="left")
        self._img_size_var = ctk.StringVar(value=self.cfg.get("font_size", "28"))
        ctk.CTkEntry(isz_f, width=36, height=22, textvariable=self._img_size_var,
                     fg_color=C["bg"], border_color=C["border"], font=("Consolas", 10),
                     justify="center").pack(side="left", padx=2)
        ctk.CTkButton(isz_f, text="+", width=22, height=22, fg_color=C["border"], hover_color=C["card"],
                      command=lambda: self._adj_img_size(1)).pack(side="left")

        isr2 = ctk.CTkFrame(sf, fg_color="transparent"); isr2.pack(fill="x", padx=10, pady=3)
        ctk.CTkLabel(isr2, text="Cách đáy:", font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(0, 3))
        self._img_margin = ctk.CTkEntry(isr2, width=44, fg_color=C["bg"], border_color=C["border"],
                                         font=("Consolas", 10), height=24)
        self._img_margin.insert(0, self.cfg.get("margin_v", "80"))
        self._img_margin.pack(side="left", padx=(0, 14))
        self._img_bold = ctk.CTkCheckBox(isr2, text="Bold", fg_color=C["blue"], width=16)
        if self.cfg.get("bold", True): self._img_bold.select()
        self._img_bold.pack(side="left")

        isr3 = ctk.CTkFrame(sf, fg_color="transparent"); isr3.pack(fill="x", padx=10, pady=(3, 4))
        ctk.CTkLabel(isr3, text="Vị trí:", font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(0, 3))
        self._img_align = ctk.CTkComboBox(
            isr3, values=["2·Giữa-dưới", "8·Giữa-trên", "1·Trái-dưới", "3·Phải-dưới"],
            width=130, height=24, fg_color=C["bg"], border_color=C["border"]
        )
        self._img_align.set("2·Giữa-dưới")
        self._img_align.pack(side="left")

        ctk.CTkButton(
            sf, text="↺ Khôi phục mặc định (theo Bước 4)", height=24, font=("Arial", 10),
            fg_color=C["border"], hover_color=C["card"], command=self._img_reset_style_defaults
        ).pack(anchor="w", padx=10, pady=(2, 6))

        ctk.CTkLabel(
            sf, text="Logo/nền/bitrate vẫn dùng chung cấu hình đã đặt ở Bước 4 · Render.",
            font=("Arial", 9), text_color=C["dim"], wraplength=280, justify="left"
        ).pack(anchor="w", padx=12, pady=(0, 6))

        odf = ctk.CTkFrame(sf, fg_color=C["border"], corner_radius=6)
        odf.pack(fill="x", padx=10, pady=3)
        self._img_outdir = ctk.StringVar()
        ctk.CTkLabel(odf, text="Thư mục:", font=("Courier New", 10, "bold"),
                     text_color=C["dim"], width=70).pack(side="left", padx=8, pady=7)
        ctk.CTkEntry(odf, textvariable=self._img_outdir,
                     placeholder_text="⚙️ Cùng thư mục ảnh đầu tiên nếu để trống",
                     fg_color=C["bg"], border_color=C["border"],
                     font=("Consolas", 10)).pack(side="left", fill="x", expand=True, padx=4)
        ctk.CTkButton(odf, text="📂", width=36, fg_color=C["border"], hover_color=C["card"],
                      command=self._img_pick_outdir).pack(side="right", padx=6)

        namef = ctk.CTkFrame(sf, fg_color="transparent")
        namef.pack(fill="x", padx=10, pady=3)
        ctk.CTkLabel(namef, text="Tên file:", font=("Arial", 11), text_color=C["muted"],
                     width=70).pack(side="left")
        self._img_outname = ctk.CTkEntry(namef, fg_color=C["bg"], border_color=C["border"],
                                          font=("Consolas", 11))
        self._img_outname.insert(0, "anh_video_FINAL_916")
        self._img_outname.pack(side="left", fill="x", expand=True, padx=4)

        self._img_bar, self._img_pct = _progress_row(sf)

        br = ctk.CTkFrame(sf, fg_color="transparent")
        br.pack(fill="x", padx=10, pady=(6, 4))
        self._img_btn = _run_btn(br, "🖼️  Dựng Video từ Ảnh", self._img_run)
        self._img_btn.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self._img_stop = ctk.CTkButton(
            br, text="⛔", width=48, height=44, fg_color=C["red"], hover_color=C["red_h"],
            state="disabled", command=lambda: setattr(self, "_img_cancel", True)
        )
        self._img_stop.pack(side="right")
        self._img_play_btn = ctk.CTkButton(
            br, text="▶ Play", width=90, height=44, fg_color="#3d3010", hover_color="#5a4518",
            text_color=C["amber"], state="disabled", command=self._img_play_output
        )
        self._img_play_btn.pack(side="right", padx=(0, 6))
        self._img_last_output = ""

        self._img_log_box = _log_widget(sf)
        self._wire_log_box("img", self._img_log_box)
        self._img_log(">>> Ảnh → Video sẵn sàng. Thêm ảnh, chọn audio, rồi nhấn Dựng Video.")

    def _img_refresh_list(self):
        self._img_box.configure(state="normal")
        self._img_box.delete("1.0", "end")
        if not self._img_list:
            self._img_box.insert("end", "(Chưa có ảnh nào — bấm '➕ Thêm ảnh')\n")
        else:
            for i, p in enumerate(self._img_list, 1):
                self._img_box.insert("end", f"{i:02d}. {os.path.basename(p)}\n")
        self._img_box.configure(state="disabled")

    def _img_add(self):
        root = self.winfo_toplevel()
        paths = filedialog.askopenfilenames(
            filetypes=[("Ảnh", "*.jpg *.jpeg *.png *.webp *.bmp")], parent=root
        )
        _focus_after(self)
        if paths:
            for p in paths:
                if p not in self._img_list:
                    self._img_list.append(p)
            self._img_refresh_list()
            self._img_log(f"✔ Đã thêm {len(paths)} ảnh — tổng: {len(self._img_list)}")

    def _img_remove_last(self):
        if self._img_list:
            removed = self._img_list.pop()
            self._img_refresh_list()
            self._img_log(f"❌ Đã xoá: {os.path.basename(removed)}")

    def _img_clear(self):
        self._img_list.clear()
        self._img_refresh_list()

    def _img_pick_audio(self):
        root = self.winfo_toplevel()
        path = filedialog.askopenfilename(
            filetypes=[("Audio", "*.mp3 *.wav"), ("MP3", "*.mp3"), ("WAV", "*.wav")], parent=root
        )
        _focus_after(self)
        if path:
            self._img_audio.set(path)

    def _img_pick_srt(self):
        root = self.winfo_toplevel()
        path = filedialog.askopenfilename(filetypes=[("SRT", "*.srt")], parent=root)
        _focus_after(self)
        if path:
            self._img_srt.set(path)

    def _img_pick_outdir(self):
        root = self.winfo_toplevel()
        path = filedialog.askdirectory(parent=root)
        _focus_after(self)
        if path:
            self._img_outdir.set(path)

    def _img_play_output(self):
        path = self._img_last_output
        if not path or not os.path.exists(path):
            messagebox.showwarning("Không tìm thấy", "Chưa có video output để phát — dựng video trước đã.")
            return
        self._img_log(f"▶ Đang mở preview: {os.path.basename(path)}")
        self._open_preview(path)

    def _img_run(self):
        if run_image_render is None:
            messagebox.showerror("Lỗi", "Thiếu module step_image_render.py.")
            return
        if not self._img_list:
            messagebox.showwarning("Thiếu", "Thêm ít nhất 1 ảnh trước!")
            return

        audio_path = self._img_audio.get().strip()
        srt_path = self._img_srt.get().strip()
        try:
            fixed_dur = float(self._img_fixed_dur.get().strip() or "0")
        except ValueError:
            fixed_dur = 0.0

        if not audio_path and fixed_dur <= 0:
            messagebox.showwarning(
                "Thiếu", "Cần chọn file Audio, hoặc nhập Thời lượng cố định > 0 nếu muốn video câm."
            )
            return

        outdir = self._img_outdir.get().strip() or os.path.dirname(self._img_list[0])
        outname = self._img_outname.get().strip() or "anh_video_FINAL_916"
        out_path = os.path.join(outdir, f"{outname}.mp4")
        ken_burns = self._img_ken_burns.get()
        fit_mode = "pad" if self._img_fit_mode.get().startswith("Vừa khung") else "crop"

        # Font/cỡ chữ/khoảng cách đáy/vị trí/bold lấy từ control riêng của tab này;
        # màu chữ/viền/shadow vẫn dùng chung cấu hình ở Bước 4 · Render.
        try:
            img_fsize = int(self._img_size_var.get())
        except ValueError:
            img_fsize = 28
        try:
            img_margin = int(self._img_margin.get())
        except ValueError:
            img_margin = 80
        try:
            img_align = int(self._img_align.get().split("·")[0].strip())
        except ValueError:
            img_align = 2

        style = SubtitleStyle(
            font_name=self._img_font.get() or "Cordelia",
            font_size=img_fsize,
            bold=bool(self._img_bold.get()),
            primary_color=self.cfg.get("primary_color", "&H00FFFFFF"),
            outline_color=self.cfg.get("outline_color", "&H00000000"),
            shadow=int(self.cfg.get("shadow", 2)),
            outline=int(self.cfg.get("outline_w", 2)),
            alignment=img_align,
            margin_v=img_margin,
        )
        logo = LogoOptions(
            path=self.cfg.get("logo_path", ""),
            scale=float(self.cfg.get("logo_scale", 0.25)),
            position=self.cfg.get("logo_position", "bottom"),
            margin_y=int(self.cfg.get("logo_margin_y", 40)),
        )
        watermark = self._get_watermark_options()

        self._img_cancel = False
        self._img_btn.configure(state="disabled")
        self._img_stop.configure(state="normal")
        self._img_bar.set(0); self._img_pct.configure(text="0%")

        def _run():
            try:
                result = run_image_render(
                    image_paths=list(self._img_list),
                    audio_path=audio_path,
                    srt_path=srt_path,
                    output_path=out_path,
                    fixed_duration=fixed_dur,
                    ken_burns=ken_burns,
                    fit_mode=fit_mode,
                    logo=logo,
                    watermark=watermark,
                    style=style,
                    bg_color=self.cfg.get("bg_color", "3a3a3a"),
                    mix_ratio=float(self.cfg.get("mix_ratio", 0.4)),
                    crf=int(self.cfg.get("crf", 22)),
                    preset=self.cfg.get("video_preset", "fast"),
                    audio_bitrate=self.cfg.get("audio_bitrate", "192k"),
                    ffmpeg=self.cfg.get("ffmpeg_path", "ffmpeg"),
                    ffprobe=self.cfg.get("ffprobe_path", "ffprobe"),
                    log_fn=self._img_log,
                    cancel_fn=lambda: self._img_cancel,
                    progress_fn=lambda p: (
                        self.after(0, lambda: self._img_bar.set(p)),
                        self.after(0, lambda p2=p: self._img_pct.configure(text=f"{p2:.0%}")),
                    ),
                )
                self._img_last_output = result
                self.after(0, lambda: self._img_play_btn.configure(state="normal"))
                self.after(0, lambda: messagebox.showinfo("Ảnh → Video", f"✅ Xong!\n\n{result}"))
            except Exception as e:
                self._img_log(f"❌ {e}")
                self.after(0, lambda err=str(e): messagebox.showerror("Lỗi", err))
            finally:
                self.after(0, lambda: self._img_btn.configure(state="normal"))
                self.after(0, lambda: self._img_stop.configure(state="disabled"))
        threading.Thread(target=_run, daemon=True).start()

    # ══════════════════════════════════════════════════════════════════
    # 📽️ Story → Video — pipeline 3 bước: text → giọng TTS → video ảnh+sub
    # ══════════════════════════════════════════════════════════════════

    def _build_story_video_tab(self):
        tab = self._page("📽️ Story → Video")
        self._sv_img_list: list[str] = []
        self._sv_cancel = False
        self._sv_last_output = ""

        ctk.CTkLabel(
            tab, text="3 bước gộp làm 1: Nhập nội dung → Chọn giọng đọc TTS → Xuất video (ảnh + voice + phụ đề).",
            font=("Arial", 12), text_color=C["muted"]
        ).pack(anchor="w", padx=10, pady=(10, 4))

        outer, sf = _make_scrollable_frame(tab)
        outer.pack(fill="both", expand=True, padx=8, pady=(2, 8))
        self._scrollable_canvases.append(outer._vmp_scroll_canvas)

        # ── ① Nhập nội dung ──────────────────────────────────────────────
        c1 = _card(sf); c1.pack(fill="x", pady=(0, 8))
        _sec(c1, "① Nhập nội dung (text/story)")
        hdr1 = ctk.CTkFrame(c1, fg_color="transparent")
        hdr1.pack(fill="x", padx=10, pady=(0, 4))
        self._sv_wordcount_lbl = ctk.CTkLabel(hdr1, text="0 ký tự", font=("Consolas", 10), text_color=C["dim"])
        self._sv_wordcount_lbl.pack(side="right")
        ctk.CTkButton(hdr1, text="📂 Tải từ file", height=26, width=110, fg_color=C["border"],
                      hover_color=C["card"], command=self._sv_pick_file).pack(side="left", padx=(0, 6))
        ctk.CTkButton(hdr1, text="🗑 Xoá", height=26, width=70, fg_color=C["border"],
                      hover_color=C["card"], command=self._sv_clear_text).pack(side="left")

        self._sv_text = ctk.CTkTextbox(c1, font=("Consolas", 12), fg_color=C["bg"],
                                        text_color=C["text2"], border_color=C["border"],
                                        border_width=1, height=160)
        self._sv_text.pack(fill="x", padx=10, pady=(0, 10))
        self._sv_text.bind("<KeyRelease>", self._sv_update_wordcount)

        # ── ② Chọn giọng đọc (TTS) ───────────────────────────────────────
        c2 = _card(sf); c2.pack(fill="x", pady=(0, 8))
        _sec(c2, "② Chọn giọng đọc (TTS)")
        ctk.CTkLabel(
            c2, text="Dùng chung engine với Bước 3 · Voice (server/API key đã cấu hình).",
            font=("Arial", 9), text_color=C["dim"], wraplength=700, justify="left"
        ).pack(anchor="w", padx=12, pady=(0, 4))

        er = ctk.CTkFrame(c2, fg_color="transparent"); er.pack(fill="x", padx=10, pady=4)
        ctk.CTkLabel(er, text="Engine:", font=("Arial", 11), text_color=C["muted"], width=70).pack(side="left")
        self._sv_engine = ctk.CTkComboBox(
            er, values=list(TTS_ENGINES.keys()), width=160,
            fg_color=C["bg"], border_color=C["border"], command=self._sv_on_engine
        )
        self._sv_engine.set(self.cfg.get("tts_engine", "edge"))
        self._sv_engine.pack(side="left", padx=4)

        _default_eng = self.cfg.get("tts_engine", "edge")
        ctk.CTkLabel(er, text="Giọng/ID:", font=("Arial", 11), text_color=C["muted"]).pack(side="left", padx=(14, 4))
        self._sv_voice = ctk.CTkComboBox(
            er, values=VOICES_PER_ENGINE.get(_default_eng, VOICES), width=190,
            fg_color=C["bg"], border_color=C["border"]
        )
        self._sv_voice.set(self.cfg.get("voice_id", "vi-VN-HoaiMyNeural"))
        self._sv_voice.pack(side="left", padx=4)

        ctk.CTkLabel(er, text="Speed:", font=("Arial", 11), text_color=C["muted"]).pack(side="left", padx=(14, 4))
        self._sv_speed = ctk.CTkComboBox(
            er, values=["-30%", "-20%", "-10%", "+0%", "+10%", "+20%", "+30%"],
            width=90, fg_color=C["bg"], border_color=C["border"]
        )
        self._sv_speed.set(self.cfg.get("voice_speed", "+0%"))
        self._sv_speed.pack(side="left", padx=4)

        # Tự kích hoạt load danh sách giọng ngay khi build tab — nếu không gọi
        # tay ở đây, combobox chỉ hiện danh sách TĨNH mặc định (không phải
        # danh sách giọng THẬT từ OmniVoice server) cho tới khi người dùng tự
        # tay bấm lại vào ô Engine, vì CTkComboBox chỉ fire `command` khi
        # NGƯỜI DÙNG chọn lại, không fire khi code tự gọi .set().
        self._sv_on_engine()

        mc = ctk.CTkFrame(c2, fg_color="transparent"); mc.pack(fill="x", padx=10, pady=(2, 10))
        ctk.CTkLabel(mc, text="Độ dài tối đa 1 dòng phụ đề (ký tự):", font=("Arial", 10),
                     text_color=C["muted"]).pack(side="left")
        self._sv_max_chars = ctk.CTkEntry(mc, width=52, fg_color=C["bg"], border_color=C["border"],
                                           font=("Consolas", 10))
        self._sv_max_chars.insert(0, "100")
        self._sv_max_chars.pack(side="left", padx=6)
        ctk.CTkLabel(mc, text="Khoảng lặng giữa câu (ms):", font=("Arial", 10),
                     text_color=C["muted"]).pack(side="left", padx=(14, 0))
        self._sv_gap_ms = ctk.CTkEntry(mc, width=52, fg_color=C["bg"], border_color=C["border"],
                                        font=("Consolas", 10))
        self._sv_gap_ms.insert(0, "300")
        self._sv_gap_ms.pack(side="left", padx=6)

        # ── ③ Ảnh + Xuất video ───────────────────────────────────────────
        c3 = _card(sf); c3.pack(fill="x", pady=(0, 8))
        _sec(c3, "③ Ảnh + Xuất video")

        ibtns = ctk.CTkFrame(c3, fg_color="transparent")
        ibtns.pack(fill="x", padx=10, pady=(0, 4))
        ctk.CTkButton(ibtns, text="➕ Thêm ảnh", height=28, fg_color=C["blue"], hover_color=C["blue_h"],
                      command=self._sv_img_add).pack(side="left", padx=(0, 6))
        ctk.CTkButton(ibtns, text="❌ Xoá cuối", height=28, fg_color=C["red"], hover_color=C["red_h"],
                      command=self._sv_img_remove_last).pack(side="left", padx=6)
        ctk.CTkButton(ibtns, text="🗑 Xoá tất", height=28, fg_color=C["border"],
                      command=self._sv_img_clear).pack(side="left", padx=6)

        self._sv_img_box = ctk.CTkTextbox(c3, font=("Consolas", 11), fg_color=C["bg"],
                                           text_color=C["text2"], border_color=C["border"],
                                           border_width=1, height=80)
        self._sv_img_box.pack(fill="x", padx=10, pady=(0, 6))
        self._sv_img_refresh_list()

        fmf = ctk.CTkFrame(c3, fg_color="transparent")
        fmf.pack(fill="x", padx=10, pady=(0, 4))
        ctk.CTkLabel(fmf, text="Khung ảnh:", font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(0, 6))
        self._sv_fit_mode = ctk.CTkComboBox(
            fmf, values=["Cắt lấp đầy (Crop 9:16)", "Vừa khung + nền màu (Pad)"],
            width=200, height=26, fg_color=C["bg"], border_color=C["border"]
        )
        self._sv_fit_mode.set("Cắt lấp đầy (Crop 9:16)")
        self._sv_fit_mode.pack(side="left")
        self._sv_ken_burns = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(fmf, text="Ken Burns (zoom/pan nhẹ)", variable=self._sv_ken_burns,
                         font=("Arial", 11)).pack(side="left", padx=(16, 0))

        ctk.CTkLabel(
            c3, text="Style phụ đề / logo / bitrate dùng chung cấu hình đã đặt ở Bước 4 · Render.",
            font=("Arial", 9), text_color=C["dim"], wraplength=700, justify="left"
        ).pack(anchor="w", padx=12, pady=(2, 6))

        odf = ctk.CTkFrame(c3, fg_color=C["border"], corner_radius=6)
        odf.pack(fill="x", padx=10, pady=3)
        self._sv_outdir = ctk.StringVar()
        ctk.CTkLabel(odf, text="Thư mục:", font=("Courier New", 10, "bold"),
                     text_color=C["dim"], width=70).pack(side="left", padx=8, pady=7)
        ctk.CTkEntry(odf, textvariable=self._sv_outdir,
                     placeholder_text="⚙️ Cùng thư mục ảnh đầu tiên nếu để trống",
                     fg_color=C["bg"], border_color=C["border"],
                     font=("Consolas", 10)).pack(side="left", fill="x", expand=True, padx=4)
        ctk.CTkButton(odf, text="📂", width=36, fg_color=C["border"], hover_color=C["card"],
                      command=self._sv_pick_outdir).pack(side="right", padx=6)

        namef = ctk.CTkFrame(c3, fg_color="transparent")
        namef.pack(fill="x", padx=10, pady=3)
        ctk.CTkLabel(namef, text="Tên file:", font=("Arial", 11), text_color=C["muted"],
                     width=70).pack(side="left")
        self._sv_outname = ctk.CTkEntry(namef, fg_color=C["bg"], border_color=C["border"],
                                         font=("Consolas", 11))
        self._sv_outname.insert(0, "story_video_FINAL_916")
        self._sv_outname.pack(side="left", fill="x", expand=True, padx=4)

        self._sv_bar, self._sv_pct = _progress_row(c3)

        br = ctk.CTkFrame(c3, fg_color="transparent")
        br.pack(fill="x", padx=10, pady=(6, 4))
        self._sv_btn = _run_btn(br, "📽️  Xuất Video (Voice + Ảnh + Phụ đề)", self._sv_run)
        self._sv_btn.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self._sv_stop = ctk.CTkButton(
            br, text="⛔", width=48, height=44, fg_color=C["red"], hover_color=C["red_h"],
            state="disabled", command=lambda: setattr(self, "_sv_cancel", True)
        )
        self._sv_stop.pack(side="right")
        self._sv_play_btn = ctk.CTkButton(
            br, text="▶ Play", width=90, height=44, fg_color="#3d3010", hover_color="#5a4518",
            text_color=C["amber"], state="disabled", command=self._sv_play_output
        )
        self._sv_play_btn.pack(side="right", padx=(0, 6))

        self._sv_log_box = _log_widget(c3)
        self._wire_log_box("sv", self._sv_log_box)
        self._sv_log(">>> Story → Video sẵn sàng. Nhập nội dung, chọn giọng, thêm ảnh rồi nhấn Xuất Video.")

    def _sv_update_wordcount(self, _e=None):
        n = len(self._sv_text.get("1.0", "end-1c"))
        self._sv_wordcount_lbl.configure(text=f"{n:,} ký tự")

    def _sv_clear_text(self):
        self._sv_text.delete("1.0", "end")
        self._sv_update_wordcount()

    def _sv_pick_file(self):
        root = self.winfo_toplevel()
        path = filedialog.askopenfilename(
            filetypes=[("Văn bản", " ".join(f"*{e}" for e in STORY_EXTS))], parent=root
        )
        _focus_after(self)
        if not path:
            return
        if load_text_from_file is None:
            messagebox.showerror("Lỗi", "Thiếu module step_story_reader.py — không đọc được file.")
            return
        try:
            text = load_text_from_file(path)
            self._sv_text.delete("1.0", "end")
            self._sv_text.insert("1.0", text)
            self._sv_update_wordcount()
            if not self._sv_outname.get().strip():
                self._sv_outname.insert(0, os.path.splitext(os.path.basename(path))[0])
            self._sv_log(f"✔ Đã tải: {os.path.basename(path)}")
        except Exception as e:
            self._sv_log(f"❌ {e}")
            messagebox.showerror("Lỗi", str(e))

    def _sv_on_engine(self, value=""):
        eng = self._sv_engine.get()
        voices = VOICES_PER_ENGINE.get(eng, VOICES)
        self._sv_voice.configure(values=voices)
        if voices:
            self._sv_voice.set(voices[0])

        if eng == "omnivoice":
            url = self.cfg.get("omnivoice_url", DEFAULT_OMNIVOICE_URL)
            key = self.cfg.get("omnivoice_api_key", "")
            self._sv_log(f"[OmniVoice] Đang tải danh sách giọng từ {url}...")

            def _fetch():
                err = f"Không kết nối được tới {url} — server chạy chưa?"
                try:
                    from engines.omnivoice_engine import list_omnivoice_voices
                    real_voices = list_omnivoice_voices(url, key)
                except Exception as e:
                    real_voices = None
                    err = str(e)
                def _apply():
                    if self._sv_engine.get() != "omnivoice":
                        return
                    if real_voices:
                        self._sv_voice.configure(values=real_voices)
                        self._sv_voice.set(real_voices[0])
                        self._sv_log(f"[OmniVoice] ✅ {len(real_voices)} giọng: {', '.join(real_voices[:8])}")
                    elif real_voices == []:
                        self._sv_log("[OmniVoice] ✅ Server chạy nhưng chưa có giọng nào trong voices/.")
                    else:
                        self._sv_log(f"[OmniVoice] ❌ Không kết nối được: {err}")
                self.after(0, _apply)
            threading.Thread(target=_fetch, daemon=True).start()

    def _sv_img_refresh_list(self):
        self._sv_img_box.configure(state="normal")
        self._sv_img_box.delete("1.0", "end")
        if not self._sv_img_list:
            self._sv_img_box.insert("end", "(Chưa có ảnh nào — bấm '➕ Thêm ảnh')\n")
        else:
            for i, p in enumerate(self._sv_img_list, 1):
                self._sv_img_box.insert("end", f"{i:02d}. {os.path.basename(p)}\n")
        self._sv_img_box.configure(state="disabled")

    def _sv_img_add(self):
        root = self.winfo_toplevel()
        paths = filedialog.askopenfilenames(
            filetypes=[("Ảnh", "*.jpg *.jpeg *.png *.webp *.bmp")], parent=root
        )
        _focus_after(self)
        if paths:
            for p in paths:
                if p not in self._sv_img_list:
                    self._sv_img_list.append(p)
            self._sv_img_refresh_list()
            self._sv_log(f"✔ Đã thêm {len(paths)} ảnh — tổng: {len(self._sv_img_list)}")

    def _sv_img_remove_last(self):
        if self._sv_img_list:
            removed = self._sv_img_list.pop()
            self._sv_img_refresh_list()
            self._sv_log(f"❌ Đã xoá: {os.path.basename(removed)}")

    def _sv_img_clear(self):
        self._sv_img_list.clear()
        self._sv_img_refresh_list()

    def _sv_pick_outdir(self):
        root = self.winfo_toplevel()
        path = filedialog.askdirectory(parent=root)
        _focus_after(self)
        if path:
            self._sv_outdir.set(path)

    def _sv_play_output(self):
        path = self._sv_last_output
        if not path or not os.path.exists(path):
            messagebox.showwarning("Không tìm thấy", "Chưa có video output để phát — dựng video trước đã.")
            return
        self._sv_log(f"▶ Đang mở preview: {os.path.basename(path)}")
        self._open_preview(path)

    def _sv_run(self):
        if run_story_to_video is None:
            messagebox.showerror("Lỗi", "Thiếu module step_story_video.py.")
            return
        text = self._sv_text.get("1.0", "end-1c").strip()
        if not text:
            messagebox.showwarning("Thiếu", "Nhập nội dung text/story trước!")
            return
        if not self._sv_img_list:
            messagebox.showwarning("Thiếu", "Thêm ít nhất 1 ảnh trước!")
            return

        eng = self._sv_engine.get() if hasattr(self, "_sv_engine") else "edge"
        voice = self._sv_voice.get() if hasattr(self, "_sv_voice") else ""
        rate = self._sv_speed.get() if hasattr(self, "_sv_speed") else "+0%"
        try:
            max_chars = int(self._sv_max_chars.get().strip() or "100")
        except ValueError:
            max_chars = 100
        try:
            gap_ms = int(self._sv_gap_ms.get().strip() or "300")
        except ValueError:
            gap_ms = 300

        # Tham số riêng từng engine — lấy mặc định từ cfg đã cấu hình ở
        # Bước 3 · Voice, cùng cách "Đọc Story" đã làm — không lặp lại panel.
        engine_kwargs = self._build_tts_kwargs(eng, voice)

        outdir = self._sv_outdir.get().strip() or os.path.dirname(self._sv_img_list[0])
        outname = self._sv_outname.get().strip() or "story_video_FINAL_916"
        out_path = os.path.join(outdir, f"{outname}.mp4")
        ken_burns = self._sv_ken_burns.get()
        fit_mode = "pad" if self._sv_fit_mode.get().startswith("Vừa khung") else "crop"

        style = SubtitleStyle(
            font_name=self.cfg.get("font_name", "Cordelia"),
            font_size=int(self.cfg.get("font_size", 28)),
            bold=bool(self.cfg.get("bold", True)),
            primary_color=self.cfg.get("primary_color", "&H00FFFFFF"),
            outline_color=self.cfg.get("outline_color", "&H00000000"),
            shadow=int(self.cfg.get("shadow", 2)),
            outline=int(self.cfg.get("outline_w", 2)),
            alignment=int(self.cfg.get("alignment", 2)),
            margin_v=int(self.cfg.get("margin_v", 80)),
        )
        logo = LogoOptions(
            path=self.cfg.get("logo_path", ""),
            scale=float(self.cfg.get("logo_scale", 0.25)),
            position=self.cfg.get("logo_position", "bottom"),
            margin_y=int(self.cfg.get("logo_margin_y", 40)),
        )
        watermark = self._get_watermark_options()

        self._sv_cancel = False
        self._sv_btn.configure(state="disabled")
        self._sv_stop.configure(state="normal")
        self._sv_bar.set(0); self._sv_pct.configure(text="0%")

        def _run():
            try:
                result = run_story_to_video(
                    text=text,
                    image_paths=list(self._sv_img_list),
                    output_path=out_path,
                    engine=eng,
                    voice=voice,
                    rate=rate,
                    max_chars=max_chars,
                    gap_ms=gap_ms,
                    ken_burns=ken_burns,
                    fit_mode=fit_mode,
                    logo=logo,
                    watermark=watermark,
                    style=style,
                    bg_color=self.cfg.get("bg_color", "3a3a3a"),
                    mix_ratio=float(self.cfg.get("mix_ratio", 0.4)),
                    crf=int(self.cfg.get("crf", 22)),
                    preset=self.cfg.get("video_preset", "fast"),
                    audio_bitrate=self.cfg.get("audio_bitrate", "192k"),
                    ffmpeg=self.cfg.get("ffmpeg_path", "ffmpeg"),
                    ffprobe=self.cfg.get("ffprobe_path", "ffprobe"),
                    log_fn=self._sv_log,
                    cancel_fn=lambda: self._sv_cancel,
                    progress_fn=lambda p: (
                        self.after(0, lambda: self._sv_bar.set(p)),
                        self.after(0, lambda p2=p: self._sv_pct.configure(text=f"{p2:.0%}")),
                    ),
                    **engine_kwargs,
                )
                self._sv_last_output = result
                self.after(0, lambda: self._sv_play_btn.configure(state="normal"))
                self.after(0, lambda: messagebox.showinfo("Story → Video", f"✅ Xong!\n\n{result}"))
            except Exception as e:
                self._sv_log(f"❌ {e}")
                self.after(0, lambda err=str(e): messagebox.showerror("Lỗi", err))
            finally:
                self.after(0, lambda: self._sv_btn.configure(state="normal"))
                self.after(0, lambda: self._sv_stop.configure(state="disabled"))
        threading.Thread(target=_run, daemon=True).start()

    def _build_batch_tab(self):
        tab = self._page("📋 Batch")

        # ── Khởi tạo biến Batch ───────────────────────────────────────────────
        self._batch_items: list[BatchItem] = []
        self._batch_runner: Optional[BatchRunner] = None
        self._batch_is_running = False
        self._batch_row_widgets = {}

        # Container chính
        main = ctk.CTkFrame(tab, fg_color="transparent")
        main.pack(fill="both", expand=True, padx=8, pady=6)
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(1, weight=1)

        # ── PHẦN 1: CÀI ĐẶT CHẾ ĐỘ & TEMPLATE ─────────────────────────────────
        cfg_card = _card(main)
        cfg_card.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        _sec(cfg_card, "⚡ CHẾ ĐỘ XỬ LÝ & MẪU TỰ ĐỘNG (TEMPLATE)")

        c_grid = ctk.CTkFrame(cfg_card, fg_color="transparent")
        c_grid.pack(fill="x", padx=10, pady=(2, 6))
        c_grid.columnconfigure(0, weight=1)
        c_grid.columnconfigure(1, weight=1)

        # Cột 1: Chế độ & Lách bản quyền
        col1 = ctk.CTkFrame(c_grid, fg_color="transparent")
        col1.grid(row=0, column=0, sticky="nsew", padx=(0, 6))

        r_mode = ctk.CTkFrame(col1, fg_color="transparent"); r_mode.pack(fill="x", pady=2)
        ctk.CTkLabel(r_mode, text="Chế độ:", width=75, anchor="w", font=("Arial", 10, "bold"), text_color=C["muted"]).pack(side="left")
        self._batch_mode_combo = ctk.CTkComboBox(
            r_mode,
            values=[
                "🚀 Full Pipeline (STT + Dịch + Giọng AI + 9:16)",
                "🛡️ Reup & Lách bản quyền (Anti-Copyright 9:16)",
                "🎬 Ghép phụ đề SRT sẵn có (Burn-in Subtitle)"
            ],
            width=260, height=26, fg_color=C["bg"], border_color=C["border"]
        )
        self._batch_mode_combo.set("🚀 Full Pipeline (STT + Dịch + Giọng AI + 9:16)")
        self._batch_mode_combo.pack(side="left", fill="x", expand=True)

        r_ac = ctk.CTkFrame(col1, fg_color="transparent"); r_ac.pack(fill="x", pady=2)
        ctk.CTkLabel(r_ac, text="Lách bản quyền:", width=75, anchor="w", font=("Arial", 10, "bold"), text_color=C["muted"]).pack(side="left")
        self._batch_anticp_combo = ctk.CTkComboBox(
            r_ac,
            values=[
                "🛡 Khuyên dùng (Lật + Zoom 3% + 1.03x + Màu)",
                "⚡ Siêu lách (Lật + Zoom 5% + 1.05x + Màu + Nhiễu + Pitch)",
                "❌ Tắt lách bản quyền"
            ],
            width=260, height=26, fg_color=C["bg"], border_color=C["border"]
        )
        self._batch_anticp_combo.set("🛡 Khuyên dùng (Lật + Zoom 3% + 1.03x + Màu)")
        self._batch_anticp_combo.pack(side="left", fill="x", expand=True)

        # Cột 2: Mẫu phụ đề & Giọng đọc
        col2 = ctk.CTkFrame(c_grid, fg_color="transparent")
        col2.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        r_sub = ctk.CTkFrame(col2, fg_color="transparent"); r_sub.pack(fill="x", pady=2)
        ctk.CTkLabel(r_sub, text="Mẫu phụ đề:", width=75, anchor="w", font=("Arial", 10, "bold"), text_color=C["muted"]).pack(side="left")
        self._batch_sub_combo = ctk.CTkComboBox(
            r_sub,
            values=list(CAPCUT_SUBTITLE_PRESETS.keys()),
            width=260, height=26, fg_color=C["bg"], border_color=C["border"]
        )
        self._batch_sub_combo.set(list(CAPCUT_SUBTITLE_PRESETS.keys())[0])
        self._batch_sub_combo.pack(side="left", fill="x", expand=True)

        r_voice = ctk.CTkFrame(col2, fg_color="transparent"); r_voice.pack(fill="x", pady=2)
        ctk.CTkLabel(r_voice, text="Giọng đọc AI:", width=75, anchor="w", font=("Arial", 10, "bold"), text_color=C["muted"]).pack(side="left")
        self._batch_voice_combo = ctk.CTkComboBox(
            r_voice,
            values=["vi-VN-HoaiMyNeural (Nữ)", "vi-VN-NamMinhNeural (Nam)"],
            width=260, height=26, fg_color=C["bg"], border_color=C["border"]
        )
        self._batch_voice_combo.set("vi-VN-HoaiMyNeural (Nữ)")
        self._batch_voice_combo.pack(side="left", fill="x", expand=True)

        # Hàng thư mục xuất
        r_out = ctk.CTkFrame(cfg_card, fg_color="transparent"); r_out.pack(fill="x", padx=10, pady=(0, 6))
        ctk.CTkLabel(r_out, text="Thư mục xuất:", width=75, anchor="w", font=("Arial", 10, "bold"), text_color=C["muted"]).pack(side="left")
        self._batch_outdir = ctk.CTkEntry(
            r_out, height=26, fg_color=C["bg"], border_color=C["border"], font=("Consolas", 10),
            placeholder_text="(Để trống = tự lưu cùng thư mục với video gốc)"
        )
        self._batch_outdir.insert(0, self.cfg.get("output_dir", ""))
        self._batch_outdir.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkButton(
            r_out, text="📂 Chọn", width=60, height=26, fg_color=C["border"], hover_color=C["card"],
            command=self._batch_pick_outdir
        ).pack(side="left", padx=(0, 4))
        ctk.CTkButton(
            r_out, text="📁 Mở", width=50, height=26, fg_color=C["border"], hover_color=C["card"],
            command=self._batch_open_outdir
        ).pack(side="left")

        # ── PHẦN 2: HÀNG ĐỢI VIDEO & TIẾN ĐỘ ──────────────────────────────────
        queue_card = _card(main)
        queue_card.grid(row=1, column=0, sticky="nsew", pady=(0, 6))
        queue_card.grid_columnconfigure(0, weight=1)
        queue_card.grid_rowconfigure(1, weight=1)

        # Toolbar hàng đợi
        tb = ctk.CTkFrame(queue_card, fg_color="transparent")
        tb.grid(row=0, column=0, sticky="ew", padx=10, pady=(6, 4))
        ctk.CTkButton(
            tb, text="➕ Thêm tệp video", height=28, corner_radius=6,
            fg_color=C["blue"], hover_color=C["blue_h"], text_color="#0e0e10",
            font=("Arial", 10, "bold"), command=self._batch_add_files
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            tb, text="📁 Thêm cả thư mục", height=28, corner_radius=6,
            fg_color="#182c28", hover_color="#224843", text_color=C["accent"],
            font=("Arial", 10, "bold"), border_width=1, border_color="#1d5c54",
            command=self._batch_add_folder
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            tb, text="🗑 Xóa cuối", height=28, corner_radius=6,
            fg_color=C["card2"], hover_color=C["card"], text_color=C["muted"],
            font=("Arial", 10), command=self._batch_remove_last
        ).pack(side="left", padx=(0, 4))
        ctk.CTkButton(
            tb, text="🧹 Xóa tất cả", height=28, corner_radius=6,
            fg_color=C["card2"], hover_color=C["card"], text_color="#f85149",
            font=("Arial", 10), command=self._batch_clear_all
        ).pack(side="left")

        self._batch_count_lbl = ctk.CTkLabel(
            tb, text="Hàng đợi: 0 video", font=("Consolas", 10, "bold"), text_color=C["accent"]
        )
        self._batch_count_lbl.pack(side="right")

        # Khung cuộn chứa danh sách video
        self._batch_queue_scroll = ctk.CTkScrollableFrame(
            queue_card, fg_color=C["bg"], corner_radius=8,
            border_width=1, border_color=C["border"]
        )
        self._batch_queue_scroll.grid(row=1, column=0, sticky="nsew", padx=10, pady=4)
        self._scrollable_canvases.append(self._batch_queue_scroll._parent_canvas)

        self._batch_empty_lbl = ctk.CTkLabel(
            self._batch_queue_scroll,
            text="✨ Hàng đợi trống. Nhấn \"➕ Thêm tệp video\" hoặc \"📁 Thêm cả thư mục\" để bắt đầu.",
            font=("Arial", 11), text_color=C["dim"]
        )
        self._batch_empty_lbl.pack(pady=40)

        # ── PHẦN 3: ĐIỀU KHIỂN & TIẾN ĐỘ TỔNG THỂ ────────────────────────────
        ctrl_card = _card(main)
        ctrl_card.grid(row=2, column=0, sticky="ew")

        c_top = ctk.CTkFrame(ctrl_card, fg_color="transparent")
        c_top.pack(fill="x", padx=10, pady=(6, 4))

        self._batch_start_btn = ctk.CTkButton(
            c_top, text="🚀 BẮT ĐẦU CHẠY HÀNG LOẠT", height=32, corner_radius=8,
            fg_color=C["accent"], hover_color="#2ef0d6", text_color="#0e0e10",
            font=("Arial", 11, "bold"), command=self._batch_start
        )
        self._batch_start_btn.pack(side="left", padx=(0, 8))

        self._batch_stop_btn = ctk.CTkButton(
            c_top, text="■ DỪNG LẠI", height=32, corner_radius=8,
            fg_color="#3a1c1c", hover_color="#542424", text_color="#ef4444",
            font=("Arial", 11, "bold"), state="disabled", command=self._batch_stop
        )
        self._batch_stop_btn.pack(side="left", padx=(0, 12))

        self._batch_stat_lbl = ctk.CTkLabel(
            c_top, text="📊 Tiến độ: 0/0 (0%) • Ước tính: --:--",
            font=("Consolas", 10, "bold"), text_color=C["text2"]
        )
        self._batch_stat_lbl.pack(side="left")

        self._batch_log_toggle_btn = ctk.CTkButton(
            c_top, text="▸ LOG", width=55, height=24, corner_radius=6,
            fg_color=C["card2"], hover_color=C["card"], text_color=C["muted"],
            font=("Arial", 9), command=self._batch_toggle_log
        )
        self._batch_log_toggle_btn.pack(side="right")

        self._batch_overall_prog = ctk.CTkProgressBar(
            ctrl_card, height=8, corner_radius=4, progress_color=C["accent"], fg_color=C["bg"]
        )
        self._batch_overall_prog.pack(fill="x", padx=10, pady=(0, 6))
        self._batch_overall_prog.set(0)

        # Khung log gập gọn
        self._batch_log_wrap = ctk.CTkFrame(ctrl_card, height=0, fg_color="transparent")
        self._batch_log_wrap.pack(fill="x", padx=10, pady=(0, 4))
        self._batch_log_wrap.pack_propagate(False)
        self._batch_log_box = ctk.CTkTextbox(
            self._batch_log_wrap, font=("Consolas", 10), fg_color=C["bg"],
            text_color=C["text2"], border_color=C["border"], border_width=1
        )
        self._batch_log_box.pack(fill="both", expand=True)
        self._batch_log_open = False

    def _build_config_tab(self):
        tab = self._page("⚙️ Config")
        sc = ctk.CTkScrollableFrame(tab,fg_color="transparent", height=600)
        sc.pack(fill="both",expand=True,padx=10,pady=8)

        _sec(sc,"ĐƯỜNG DẪN")
        ff = _card(sc); ff.pack(fill="x",pady=4)
        self._cfg_ffmpeg  = _kv_entry(ff,"FFmpeg:",  self.cfg.get("ffmpeg_path","ffmpeg"))
        self._cfg_ffprobe = _kv_entry(ff,"FFprobe:", self.cfg.get("ffprobe_path","ffprobe"))

        _sec(sc,"THƯ MỤC XUẤT")
        of = _card(sc); of.pack(fill="x",pady=4)
        r = ctk.CTkFrame(of,fg_color="transparent"); r.pack(fill="x",padx=12,pady=6)
        ctk.CTkLabel(r,text="Thư mục:",width=90,anchor="w", font=("Arial",11),text_color=C["muted"]).pack(side="left")
        self._cfg_outdir = ctk.CTkEntry(r,fg_color=C["bg"],border_color=C["border"], placeholder_text="(cùng thư mục video)")
        self._cfg_outdir.insert(0,self.cfg.get("output_dir",""))
        self._cfg_outdir.pack(side="left",fill="x",expand=True,padx=6)
        ctk.CTkButton(r,text="📂",width=34,fg_color=C["border"],hover_color=C["card"], command=lambda: (d := filedialog.askdirectory(parent=self)) and (_focus_after(self), self._cfg_outdir.delete(0,"end"),self._cfg_outdir.insert(0,d))).pack(side="right")

        _sec(sc,"CHẤT LƯỢNG")
        qf = _card(sc); qf.pack(fill="x",pady=4)
        qr = ctk.CTkFrame(qf,fg_color="transparent"); qr.pack(fill="x",padx=12,pady=6)
        ctk.CTkLabel(qr,text="CRF:",font=("Arial",11),text_color=C["muted"]).pack(side="left",padx=(0,4))
        self._cfg_crf = ctk.CTkComboBox(qr,values=["18","20","22","24","26","28"], width=80,fg_color=C["bg"])
        self._cfg_crf.set(str(self.cfg.get("crf","22"))); self._cfg_crf.pack(side="left",padx=(0,16))
        ctk.CTkLabel(qr,text="Preset:",font=("Arial",11),text_color=C["muted"]).pack(side="left",padx=(0,4))
        self._cfg_preset = ctk.CTkComboBox(qr,values=["ultrafast","superfast","veryfast","faster","fast","medium","slow"], width=120,fg_color=C["bg"])
        self._cfg_preset.set(self.cfg.get("video_preset","fast")); self._cfg_preset.pack(side="left")

        qr2 = ctk.CTkFrame(qf,fg_color="transparent"); qr2.pack(fill="x",padx=12,pady=(0,8))
        self._cfg_use_gpu = ctk.CTkCheckBox(
            qr2, text="🚀 Encode bằng GPU (NVIDIA NVENC) thay vì CPU",
            fg_color=C["green"], font=("Arial", 11)
        )
        if self.cfg.get("use_gpu", False): self._cfg_use_gpu.select()
        self._cfg_use_gpu.pack(side="left", padx=(0, 12))
        ctk.CTkLabel(qr2, text="Encoder:", font=("Arial",11), text_color=C["muted"]).pack(side="left", padx=(0,4))
        self._cfg_gpu_encoder = ctk.CTkComboBox(qr2, values=["h264_nvenc","hevc_nvenc"], width=130, fg_color=C["bg"])
        self._cfg_gpu_encoder.set(self.cfg.get("gpu_encoder","h264_nvenc"))
        self._cfg_gpu_encoder.pack(side="left", padx=(0, 12))
        self._cfg_gpu_check_btn = ctk.CTkButton(
            qr2, text="Kiểm tra GPU", width=100, height=24,
            fg_color=C["border"], hover_color=C["card"],
            command=self._check_gpu_nvenc
        )
        self._cfg_gpu_check_btn.pack(side="left")
        self._cfg_gpu_status = ctk.CTkLabel(qf, text="", font=("Arial", 10), text_color=C["dim"])
        self._cfg_gpu_status.pack(anchor="w", padx=12, pady=(0, 6))

        _sec(sc,"KIỂM TRA")
        ck = ctk.CTkTextbox(sc,height=80,font=("Consolas",11),fg_color=C["bg"])
        ck.pack(fill="x",pady=4)
        for t in ["ffmpeg","ffprobe","python"]:
            found = shutil.which(t) or (sys.executable if t=="python" else None)
            ck.insert("end",f"  {'✅' if found else '❌'}  {t:10s} {found or 'Không tìm thấy'}\n")
        ck.configure(state="disabled")

        _sec(sc,"BANNER TÀI TRỢ")
        bf = _card(sc); bf.pack(fill="x",pady=4)
        br = ctk.CTkFrame(bf,fg_color="transparent"); br.pack(fill="x",padx=12,pady=10)
        ads_cfg = load_ads_config()
        self._cfg_ads_enabled = ctk.BooleanVar(value=ads_cfg.get("enabled", True))
        ctk.CTkCheckBox(br, text="Hiện banner ở thanh trên (click mở trang hỗ trợ)",
                         variable=self._cfg_ads_enabled,
                         font=("Arial",12), text_color=C["text2"]).pack(anchor="w")
        ctk.CTkLabel(bf, text="Banner không thu thập dữ liệu, không theo dõi hành vi —\nchỉ là ảnh tĩnh dẫn đến trang hỗ trợ.",
                     font=("Arial",10), text_color=C["muted"], justify="left").pack(anchor="w",padx=12,pady=(0,10))

        ctk.CTkButton(sc,text="💾  Lưu cấu hình", fg_color=C["blue"],hover_color=C["blue_h"], command=self._save_config).pack(pady=12,anchor="w")

    def _s1_run(self):
        if not self._s1_video.get():
            messagebox.showwarning("Thiếu","Chọn video trước!"); return
        wc, _ = LANG_MAP.get(self._s1_lang.get(), ("zh","zh-CN"))
        out = self._s1_output.get() or os.path.splitext(self._s1_video.get())[0] + "_raw.srt"
        prompt = self._s1_prompt.get("1.0","end").strip() or None
        self.cfg["whisper_prompt"] = prompt or ""
        try:
            save_config(self.cfg)
        except Exception:
            pass
        self._s1_cancel = False
        self._s1_btn.configure(state="disabled")
        self._s1_stop.configure(state="normal")
        self._s1_bar.set(0); self._s1_pct.configure(text="0%")
        def _run():
            try:
                run_stt(self._s1_video.get(), out, whisper_model=self._s1_model.get(), language=None if wc=="auto" else wc, initial_prompt=prompt, log_fn=self._s1_log, cancel_fn=lambda: self._s1_cancel)
                self.after(0, lambda: self._s1_bar.set(1.0))
                self.after(0, lambda: self._s1_pct.configure(text="100%"))
                self._s1_log(f"✅ Xong → {out}")
                self.after(0, lambda: messagebox.showinfo("Bước 1","✅ STT hoàn tất!\n→ "+out))
                self.after(0, lambda: self._s2_input.set(out))
            except Exception as e:
                self._s1_log(f"❌ {e}")
            finally:
                self.after(0, lambda: self._s1_btn.configure(state="normal"))
                self.after(0, lambda: self._s1_stop.configure(state="disabled"))
        threading.Thread(target=_run, daemon=True).start()

    def _s2_run(self):
        if not self._s2_input.get():
            messagebox.showwarning("Thiếu","Chọn file SRT trước!"); return
        _, gc = LANG_MAP.get(self._s2_lang.get(), ("zh","zh-CN"))
        out = self._s2_output.get() or os.path.splitext(self._s2_input.get())[0] + "_vi.srt"
        style_name = self._s2_style_map.get(self._s2_style_cb.get(), "standard") if hasattr(self, "_s2_style_cb") else "standard"
        self._s2_cancel = False
        self._s2_btn.configure(state="disabled")
        self._s2_stop.configure(state="normal")
        self._s2_bar.set(0); self._s2_pct.configure(text="0%")
        def _run():
            try:
                run_translate(self._s2_input.get(), out, source_lang=gc, capitalize=bool(self._s2_caps.get()), engine=self._s2_engine_var.get() if hasattr(self,"_s2_engine_var") else "google", gemini_key=self._s2_key.get().strip(), gemini_model=self._s2_gmodel.get() if hasattr(self,"_s2_gmodel") else "gemini-2.0-flash", ms_key=self._s2_key.get().strip(), ms_region="eastasia", deepseek_key=self._s2_key.get().strip(), zipu_key=self._s2_key.get().strip(), style=style_name, log_fn=self._s2_log, cancel_fn=lambda: self._s2_cancel, progress_fn=lambda p: (self.after(0, lambda: self._s2_bar.set(p)), self.after(0, lambda: self._s2_pct.configure(text=f"{p:.0%}"))))
                self._s2_log(f"✅ Xong → {out}")
                self.after(0, lambda: messagebox.showinfo("Bước 2","✅ Dịch hoàn tất!\n→ "+out))
                self.after(0, lambda: self._s3_input.set(out))
            except Exception as e:
                self._s2_log(f"❌ {e}")
            finally:
                self.after(0, lambda: self._s2_btn.configure(state="normal"))
                self.after(0, lambda: self._s2_stop.configure(state="disabled"))
        threading.Thread(target=_run, daemon=True).start()

    def _s3_run(self):
        if not self._s3_input.get():
            messagebox.showwarning("Thiếu","Chọn file SRT trước!"); return
        out = self._s3_output.get() or os.path.splitext(self._s3_input.get())[0] + "_voiceover.mp3"
        self._s3_cancel = False
        self._s3_btn.configure(state="disabled")
        self._s3_stop.configure(state="normal")
        self._s3_bar.set(0); self._s3_pct.configure(text="0%")
        def _run():
            try:
                eng = self._s3_engine.get() if hasattr(self,"_s3_engine") else "edge"
                vkey = self._s3_tts_key.get().strip() if hasattr(self,"_s3_tts_key") else ""

                # Build speaker_map từ panel hội thoại nếu engine=vieneu_conv
                speaker_map = {}
                if eng == "vieneu_conv" and hasattr(self, "_s3_conv_speaker_widgets"):
                    for sp, (voice_cb, ref_entry) in self._s3_conv_speaker_widgets.items():
                        ref = ref_entry.get().strip()
                        voice = voice_cb.get().strip()
                        if ref and os.path.isfile(ref):
                            speaker_map[sp] = {"ref_audio": ref}
                        elif voice and voice != "(giọng mặc định)":
                            speaker_map[sp] = {"voice": voice}
                        else:
                            speaker_map[sp] = {}

                # ── Lấy tham số riêng từng engine panel ───────────────────────
                piper_exe   = ""
                piper_model = ""
                omni_url    = ""
                omni_key    = ""
                omni_voice  = ""
                omni_ref    = ""
                omni_speaker_map = {}
                omni_fit_to_timing = False
                omni_max_speed_ratio = 2.0

                if eng == "piper":
                    piper_exe   = self._s3_piper_exe.get().strip()   if hasattr(self, "_s3_piper_exe")   else DEFAULT_PIPER_EXE
                    piper_model = self._s3_piper_model.get().strip()  if hasattr(self, "_s3_piper_model") else ""
                    if not piper_exe:
                        piper_exe = DEFAULT_PIPER_EXE
                    self._s3_log(f"[Piper] exe={piper_exe}  model={piper_model or '(chưa chọn)'}")

                elif eng == "omnivoice":
                    omni_url   = self._s3_omni_url.get().strip()   if hasattr(self, "_s3_omni_url")   else DEFAULT_OMNIVOICE_URL
                    omni_key   = self._s3_omni_key.get().strip()   if hasattr(self, "_s3_omni_key")   else ""
                    # ƯU TIÊN đọc từ "Giọng/ID:" (self._s3_voice) — đây là ô được
                    # đồng bộ với danh sách giọng THẬT lấy từ /voices mỗi khi bấm
                    # "Kết nối"/"Xem voice list" (xem _s3_omni_connect và chỗ đồng
                    # bộ "all_values"/"self._s3_voice.configure(values=voices)"),
                    # và cũng là ô người dùng thực sự nhìn thấy + chọn trong panel
                    # "Cài đặt TTS Engine". self._s3_omni_voice là 1 combobox KHÁC
                    # nằm trong panel phụ "OmniVoice — Server / Cloud", mặc định
                    # luôn là OMNIVOICE_AUTO_VOICE_LABEL và KHÔNG bao giờ được nạp
                    # lại danh sách giọng thật -> nếu ưu tiên đọc nó như code cũ,
                    # giá trị người dùng chọn ở "Giọng/ID:" bị bỏ qua hoàn toàn,
                    # luôn gửi voice="" (auto) dù dropdown đang hiển thị đúng tên.
                    omni_voice = self._s3_voice.get().strip() if hasattr(self, "_s3_voice") else ""
                    if omni_voice.startswith("(Kết nối server"):
                        omni_voice = ""  # placeholder chưa kết nối -> auto voice
                    if omni_voice in ("", OMNIVOICE_AUTO_VOICE_LABEL):
                        # Ô chính trống/đang ở auto -> thử ô phụ (tương thích ngược
                        # cho trường hợp cũ chỉ cấu hình giọng ở panel dưới).
                        omni_voice = self._s3_omni_voice.get().strip() if hasattr(self, "_s3_omni_voice") else ""
                    if omni_voice == OMNIVOICE_AUTO_VOICE_LABEL:
                        omni_voice = ""  # để trống -> server dùng Auto Voice (model.generate không kèm ref_audio)
                    omni_ref   = self._s3_omni_ref.get().strip()    if hasattr(self, "_s3_omni_ref")   else ""
                    if not omni_url:
                        omni_url = DEFAULT_OMNIVOICE_URL

                    # Đa giọng theo nhân vật (panel "🎭 Đa giọng theo nhân vật")
                    if hasattr(self, "_s3_omni_conv_speaker_widgets"):
                        for sp, voice_cb in self._s3_omni_conv_speaker_widgets.items():
                            v = voice_cb.get().strip()
                            if v and v != "(giọng mặc định)":
                                omni_speaker_map[sp] = {"voice": v}
                    if omni_speaker_map:
                        self._s3_log(f"[OmniVoice] Đa giọng theo nhân vật: "
                                      f"{', '.join(omni_speaker_map.keys())}")
                    elif hasattr(self, "_s3_omni_conv_speaker_widgets") and self._s3_omni_conv_speaker_widgets:
                        # Đã Detect ra nhân vật (rows tồn tại) nhưng CHƯA gán
                        # giọng riêng cho ai (tất cả vẫn "(giọng mặc định)")
                        # -> cảnh báo rõ để không tưởng nhầm là đang chạy đa
                        # giọng trong khi thực ra sẽ dùng CHUNG 1 giọng.
                        self._s3_log("⚠ [OmniVoice] Đã Detect nhân vật nhưng CHƯA chọn giọng "
                                      "riêng cho ai (mọi row vẫn \"(giọng mặc định)\") — toàn bộ "
                                      "file sẽ dùng CHUNG 1 giọng, KHÔNG phân biệt nhân vật.")

                    # Tự tăng tốc khớp khung thời gian
                    omni_fit_to_timing = self._s3_omni_fit_var.get() if hasattr(self, "_s3_omni_fit_var") else False
                    omni_max_speed_str = self._s3_omni_max_speed.get().strip() if hasattr(self, "_s3_omni_max_speed") else "2.0x"
                    try:
                        omni_max_speed_ratio = float(omni_max_speed_str.rstrip("xX")) if omni_max_speed_str else 2.0
                    except ValueError:
                        omni_max_speed_ratio = 2.0
                    if omni_fit_to_timing:
                        self._s3_log(f"[OmniVoice] Tự tăng tốc khớp khung thời gian: BẬT "
                                      f"(tối đa {omni_max_speed_ratio:.1f}x)")

                    self._s3_log(f"[OmniVoice] url={omni_url}  voice={omni_voice or '(auto)'}  ref={omni_ref or '(none)'}")

                run_voiceover(
                    self._s3_input.get(), out,
                    engine=eng,
                    voice=(
                        piper_model if eng == "piper"
                        else omni_voice if eng == "omnivoice"
                        else self._s3_voice.get()
                    ),
                    rate=self._s3_speed.get(),
                    az_key=vkey if eng == "azure" else "",
                    az_voice=self._s3_voice.get(),
                    el_key=vkey if eng == "elevenlabs" else "",
                    el_voice_id=self._s3_voice.get(),
                    vieneu_ref=vkey if eng == "vieneu" else "",
                    vieneu_speaker_map=speaker_map if eng == "vieneu_conv" else {},
                    piper_exe=piper_exe if eng == "piper" else "",
                    omnivoice_url=omni_url if eng == "omnivoice" else "",
                    omnivoice_speaker_map=omni_speaker_map if eng == "omnivoice" else {},
                    omnivoice_fit_to_timing=omni_fit_to_timing if eng == "omnivoice" else False,
                    omnivoice_max_speed_ratio=omni_max_speed_ratio if eng == "omnivoice" else 2.0,
                    api_key=omni_key if eng == "omnivoice" else (vkey if eng not in ("piper","vieneu","vieneu_conv","edge","vbee","omnivoice") else ""),
                    vbee_app_id=self._s3_vbee_appid.get().strip() if eng == "vbee" and hasattr(self, "_s3_vbee_appid") else "",
                    vbee_token=self._s3_vbee_token.get().strip()  if eng == "vbee" and hasattr(self, "_s3_vbee_token") else "",
                    vbee_mode=("realtime" if getattr(self, "_s3_vbee_mode", None) and self._s3_vbee_mode.get() == "Realtime" else "batch") if eng == "vbee" else "realtime",
                    # Voice Settings (panel chung mọi engine) — engine chưa hỗ trợ sẽ tự bỏ qua.
                    el_stability=self._s3_vs_stability.get() if hasattr(self, "_s3_vs_stability") else 0.5,
                    el_similarity=self._s3_vs_similarity.get() if hasattr(self, "_s3_vs_similarity") else 0.75,
                    el_speed=self._s3_vs_speed.get() if hasattr(self, "_s3_vs_speed") else 1.0,
                    log_fn=self._s3_log,
                    cancel_fn=lambda: self._s3_cancel,
                    progress_fn=lambda p: (self.after(0, lambda: self._s3_bar.set(p)), self.after(0, lambda p2=p: self._s3_pct.configure(text=f"{p2:.0%}")))
                )
                self._s3_log(f"✅ Xong → {out}")
                self.after(0, lambda: messagebox.showinfo("Bước 3","✅ Voiceover xong!\n→ "+out))
                self.after(0, lambda: self._s4_audio.set(out))
            except Exception as e:
                self._s3_log(f"❌ {e}")
            finally:
                self.after(0, lambda: self._s3_btn.configure(state="normal"))
                self.after(0, lambda: self._s3_stop.configure(state="disabled"))
        threading.Thread(target=_run, daemon=True).start()

    def _s3_conv_detect(self):
        """Đọc file SRT đang chọn, tự detect nhân vật và render rows gán giọng."""
        srt = self._s3_input.get().strip() if hasattr(self, "_s3_input") else ""
        if not srt or not os.path.isfile(srt):
            self._s3_log("⚠ Chọn file SRT trước khi detect nhân vật.")
            return
        def _run():
            try:
                from step3_voiceover import detect_speakers, parse_srt_conversation
                if detect_speakers is None:
                    self._s3_log("⚠ Chưa cài package 'vieneu'.")
                    return
                speakers = detect_speakers(srt)
                if not speakers:
                    self._s3_log("⚠ Không tìm thấy tag nhân vật trong file SRT này.")
                    self._s3_log("   Định dạng hỗ trợ: '[Tên]: text', '[Tên] : text', 'Tên: text', 'Tên - text'.")
                    if parse_srt_conversation:
                        try:
                            sample = parse_srt_conversation(srt)[:3]
                            for i, e in enumerate(sample, 1):
                                self._s3_log(f"   Dòng {i} đọc được: \"{e['text'][:60]}\" (speaker={e['speaker']})")
                        except Exception:
                            pass
                    return
                self._s3_log(f"🎭 Phát hiện {len(speakers)} nhân vật: {', '.join(speakers)}")
                self.after(0, lambda: self._s3_conv_build_rows(speakers))
            except Exception as e:
                self._s3_log(f"❌ Detect lỗi: {e}")
        threading.Thread(target=_run, daemon=True).start()

    def _s3_conv_build_rows(self, speakers: list):
        """Render động các row [Nhân vật | Dropdown giọng | Ô ref audio] vào panel hội thoại."""
        frame = self._s3_conv_rows_frame
        for w in frame.winfo_children():
            w.destroy()
        self._s3_conv_speaker_widgets = {}

        preset_voices = ["(giọng mặc định)"] + VIENEU_PRESET_VOICES

        for sp in speakers:
            row = ctk.CTkFrame(frame, fg_color="transparent")
            row.pack(fill="x", pady=3)

            ctk.CTkLabel(row, text=sp, width=90, font=("Arial", 11, "bold"),
                         text_color=C["text"], anchor="w").pack(side="left", padx=(0, 6))

            voice_cb = ctk.CTkComboBox(row, values=preset_voices, width=160,
                                        fg_color=C["bg"], border_color=C["border"])
            voice_cb.set("(giọng mặc định)")
            voice_cb.pack(side="left", padx=(0, 6))

            ref_entry = ctk.CTkEntry(row, placeholder_text="ref audio (clone giọng, bỏ trống = dùng preset)",
                                     width=280, fg_color=C["bg"], border_color=C["border"])
            ref_entry.pack(side="left", padx=(0, 4))

            ctk.CTkButton(row, text="📂", width=28, height=28,
                          fg_color=C["border"], hover_color=C["card"],
                          command=lambda e=ref_entry: [
                              e.delete(0, "end"),
                              e.insert(0, filedialog.askopenfilename(
                                  filetypes=[("Audio", "*.wav *.mp3 *.flac")],
                                  parent=self) or ""),
                              _focus_after(self),
                          ]).pack(side="left")

            self._s3_conv_speaker_widgets[sp] = (voice_cb, ref_entry)

        self._s3_log(f"✅ Đã tạo {len(speakers)} row gán giọng. Chỉnh preset/ref audio rồi nhấn Chạy.")

    def _s3_omni_default_voice_changed(self, value=""):
        """Gọi khi đổi 'Giọng nam mặc định:' hoặc 'Giọng nữ mặc định:' —
        TỰ ÁP DỤNG ngay cho các row nhân vật ĐÃ Detect từ trước mà CHƯA bị
        chỉnh tay (còn đúng '(giọng mặc định)'), không cần bấm Detect lại
        từ đầu. Row nào anh đã tự tay đổi giọng khác thì GIỮ NGUYÊN, không
        ghi đè — tránh mất lựa chọn thủ công.

        BUG ĐÃ SỬA: trước đây đổi 2 ô mặc định này SAU KHI Detect không có
        tác dụng gì lên các row đã tạo — khiến người dùng tưởng đã gán
        giọng riêng nhưng thực ra speaker_map vẫn rỗng lúc Chạy, chạy ra
        1 giọng chung không phân biệt nhân vật."""
        if not hasattr(self, "_s3_omni_conv_speaker_widgets") or not self._s3_omni_conv_speaker_widgets:
            return

        male_default = self._s3_omni_male_voice.get().strip() if hasattr(self, "_s3_omni_male_voice") else ""
        female_default = self._s3_omni_female_voice.get().strip() if hasattr(self, "_s3_omni_female_voice") else ""
        if male_default == OMNIVOICE_AUTO_VOICE_LABEL:
            male_default = ""
        if female_default == OMNIVOICE_AUTO_VOICE_LABEL:
            female_default = ""

        updated = 0
        for sp, voice_cb in self._s3_omni_conv_speaker_widgets.items():
            if voice_cb.get().strip() != "(giọng mặc định)":
                continue  # đã chỉnh tay riêng cho nhân vật này -> không đụng vào
            gender = self._s3_omni_conv_speaker_gender.get(sp) if hasattr(self, "_s3_omni_conv_speaker_gender") else None
            preset = male_default if gender == "male" else (female_default if gender == "female" else "")
            if preset:
                voice_cb.set(preset)
                updated += 1

        if updated:
            self._s3_log(f"🔮 [OmniVoice] Đã tự áp dụng giọng mặc định mới cho "
                          f"{updated} nhân vật (chưa chỉnh tay riêng).")

    def _s3_omni_conv_detect(self):
        """Đọc file SRT đang chọn, tự detect nhân vật theo định dạng
        "Tên: lời thoại" và render rows gán giọng cho OmniVoice. Độc lập
        với _s3_conv_detect() (của vieneu_conv) — 2 engine dùng 2 định
        dạng nhận diện + 2 nguồn danh sách giọng khác nhau, không tái
        dùng chung state để tránh set nhầm giọng vieneu vào omnivoice
        hoặc ngược lại."""
        srt = self._s3_input.get().strip() if hasattr(self, "_s3_input") else ""
        if not srt or not os.path.isfile(srt):
            self._s3_log("⚠ Chọn file SRT trước khi detect nhân vật.")
            return

        def _run():
            try:
                from engines.omnivoice_engine import detect_speakers_omnivoice
                speakers = detect_speakers_omnivoice(srt)
                if not speakers:
                    self._s3_log("⚠ Không tìm thấy dòng nào theo định dạng "
                                  "\"Tên: lời thoại\" trong SRT này — file này "
                                  "dùng 1 giọng duy nhất là đủ, không cần gán "
                                  "theo nhân vật.")
                    return
                self._s3_log(f"🎭 [OmniVoice] Phát hiện {len(speakers)} nhân vật: "
                              f"{', '.join(speakers)}")
                self.after(0, lambda: self._s3_omni_conv_build_rows(speakers))
            except Exception as e:
                self._s3_log(f"❌ Detect lỗi: {e}")

        threading.Thread(target=_run, daemon=True).start()

    def _s3_omni_conv_build_rows(self, speakers: list):
        """Render động các row [👤/♀️/♂️ Nhân vật | Dropdown giọng OmniVoice].

        Dùng LẠI danh sách giọng THẬT đã nạp vào ô "Giọng/ID:" chính
        (self._s3_voice) sau khi bấm "🔌 Kết nối"/"📋 Xem voice list" —
        không gọi lại server thêm lần nữa chỉ để lấy list giọng cho panel
        này. Nếu ô đó chưa từng nạp giọng thật (còn giá trị mẫu/mặc định),
        cảnh báo để anh biết cần bấm "Kết nối" trước.

        TỰ ĐỘNG ĐOÁN GIỚI TÍNH theo tên (guess_gender_from_name trong
        omnivoice_engine.py) để tiền-chọn giọng nam/nữ mặc định (2 ô
        "Giọng nam/nữ mặc định:" phía trên) — CHỈ là gợi ý, luôn sửa được
        tay qua dropdown của từng dòng nếu đoán sai (tên tiếng Việt nhiều
        trường hợp dùng chung cho cả 2 giới, không đoán chắc được)."""
        frame = self._s3_omni_conv_rows_frame
        for w in frame.winfo_children():
            w.destroy()
        self._s3_omni_conv_speaker_widgets = {}
        self._s3_omni_conv_speaker_gender = {}

        try:
            all_values = list(self._s3_voice.cget("values")) if hasattr(self, "_s3_voice") else []
        except Exception:
            all_values = []
        real_voices = [v for v in all_values if v and v != OMNIVOICE_AUTO_VOICE_LABEL]
        voice_choices = ["(giọng mặc định)"] + (real_voices or list(OMNIVOICE_SAMPLE_VOICES))

        male_default = self._s3_omni_male_voice.get().strip() if hasattr(self, "_s3_omni_male_voice") else ""
        female_default = self._s3_omni_female_voice.get().strip() if hasattr(self, "_s3_omni_female_voice") else ""
        if male_default == OMNIVOICE_AUTO_VOICE_LABEL:
            male_default = ""
        if female_default == OMNIVOICE_AUTO_VOICE_LABEL:
            female_default = ""

        try:
            from engines.omnivoice_engine import guess_gender_from_name
        except Exception:
            guess_gender_from_name = lambda name: None

        guessed_count = 0

        for sp in speakers:
            gender = guess_gender_from_name(sp)
            self._s3_omni_conv_speaker_gender[sp] = gender
            icon = "♂️ " if gender == "male" else ("♀️ " if gender == "female" else "❔ ")

            row = ctk.CTkFrame(frame, fg_color="transparent")
            row.pack(fill="x", pady=3)

            ctk.CTkLabel(row, text=f"{icon}{sp}", width=130, font=("Arial", 11, "bold"),
                         text_color=C["text"], anchor="w").pack(side="left", padx=(0, 6))

            voice_cb = ctk.CTkComboBox(row, values=voice_choices, width=200,
                                        fg_color=C["bg"], border_color=C["border"])

            # Tiền-chọn giọng theo giới tính đoán được, NẾU anh đã set giọng
            # mặc định nam/nữ tương ứng ở 2 ô phía trên (khác trống/auto).
            # Không đoán được (gender=None) hoặc chưa set giọng mặc định
            # tương ứng -> vẫn để "(giọng mặc định)", không ép chọn bừa.
            preset = male_default if gender == "male" else (female_default if gender == "female" else "")
            if preset:
                voice_cb.set(preset)
                guessed_count += 1
            else:
                voice_cb.set("(giọng mặc định)")

            voice_cb.pack(side="left")

            self._s3_omni_conv_speaker_widgets[sp] = voice_cb

        if not real_voices:
            self._s3_log("⚠ Chưa có danh sách giọng thật từ server — bấm \"🔌 Kết nối\" "
                          "ở panel bên dưới trước, rồi Detect lại để panel này hiện đúng "
                          "tên giọng thật trên server (đang tạm hiện giọng mẫu).")

        if guessed_count:
            self._s3_log(f"🔮 [OmniVoice] Tự đoán + tiền-chọn giọng cho {guessed_count}/"
                          f"{len(speakers)} nhân vật theo tên (❔ = không đoán được, cần "
                          f"chọn tay). Kiểm tra lại trước khi Chạy — đoán có thể sai.")
        elif male_default or female_default:
            self._s3_log("🔮 [OmniVoice] Không đoán được giới tính nhân vật nào từ tên — "
                          "tất cả để \"(giọng mặc định)\", chọn tay từng dòng nếu cần.")

        self._s3_log(f"✅ [OmniVoice] Đã tạo {len(speakers)} row gán giọng. "
                      f"Chỉnh giọng rồi nhấn Chạy.")

    def _s3_omni_connect(self):
        """Kết nối OmniVoice server và tải danh sách giọng."""
        url = self._s3_omni_url.get().strip() if hasattr(self, "_s3_omni_url") else ""
        url = url or DEFAULT_OMNIVOICE_URL
        omni_key = self._s3_omni_key.get().strip() if hasattr(self, "_s3_omni_key") else ""
        # Lưu vào cfg để các tab khác (vd "Đọc Story") biết đúng URL/API key
        # thật của OmniVoice thay vì lẫn với "tts_api_key" chung.
        self.cfg["omnivoice_url"] = url
        self.cfg["omnivoice_api_key"] = omni_key
        try:
            save_config(self.cfg)
        except Exception:
            pass
        self._s3_log(f"[OmniVoice] Đang kết nối {url}...")
        def _run():
            try:
                from engines.omnivoice_engine import list_omnivoice_voices, is_omnivoice_running
                voices = list_omnivoice_voices(url, omni_key)
                if voices is None:
                    # Không lấy được /voices — kiểm tra thêm /health để biết
                    # là server chết hẳn hay chỉ mỗi endpoint /voices bị lỗi.
                    if is_omnivoice_running(url):
                        self._s3_log("[OmniVoice] ⚠ Server đang chạy (đã qua /health) "
                                      "nhưng /voices bị lỗi — xem log server để biết chi tiết.")
                    else:
                        self._s3_log(f"[OmniVoice] ❌ Không kết nối được tới {url} — server chạy chưa?")
                        self._s3_log("  Bật server ở panel 'Server Local' bên trái, "
                                      "hoặc chạy: kuden_env\\Scripts\\python.exe omnivoice_server.py "
                                      "(KHÔNG dùng lệnh 'python' trần — có thể trỏ nhầm sang "
                                      "python hệ thống/miniconda thay vì venv của app).")
                    return
                if voices:
                    self._s3_log(f"[OmniVoice] ✅ {len(voices)} giọng: {', '.join(voices[:8])}")
                    def _update():
                        if hasattr(self, "_s3_omni_voice"):
                            all_values = [OMNIVOICE_AUTO_VOICE_LABEL] + voices
                            self._s3_omni_voice.configure(values=all_values)
                            if self._s3_omni_voice.get() not in all_values:
                                self._s3_omni_voice.set(voices[0])
                        # Đồng bộ ngược lên ô "Giọng/ID:" phía trên (self._s3_voice) để
                        # nó cũng hiện đúng danh sách ID thật thay vì chỉ có placeholder.
                        if hasattr(self, "_s3_voice") and self._s3_engine.get() == "omnivoice":
                            self._s3_voice.configure(state="normal", values=voices)
                            if self._s3_voice.get() not in voices:
                                self._s3_voice.set(voices[0])
                        # Đồng bộ luôn 2 dropdown "Giọng nam/nữ mặc định:" trong panel
                        # "🎭 Đa giọng theo nhân vật" — BUG CŨ: chỉ nút "🔄 Nạp lại giọng"
                        # cập nhật 2 ô này, còn "🔌 Kết nối" (nút hay dùng hơn) bỏ quên,
                        # khiến 2 dropdown mãi mãi chỉ có mỗi placeholder auto-voice nếu
                        # người dùng chưa từng bấm "Nạp lại giọng" riêng.
                        all_values_gender = [OMNIVOICE_AUTO_VOICE_LABEL] + voices
                        if hasattr(self, "_s3_omni_male_voice"):
                            self._s3_omni_male_voice.configure(values=all_values_gender)
                        if hasattr(self, "_s3_omni_female_voice"):
                            self._s3_omni_female_voice.configure(values=all_values_gender)
                    self.after(0, _update)
                else:
                    # Kết nối OK, chỉ là chưa có file giọng nào trong voices/
                    self._s3_log("[OmniVoice] ✅ Server đang chạy — nhưng thư mục voices/ "
                                  "chưa có giọng nào để clone.")
                    self._s3_log("  Để trống ô 'Giọng' để dùng chế độ Auto Voice, "
                                  "hoặc thêm file .wav mẫu (3-10s) vào thư mục voices/ rồi bấm Kết nối lại.")
                    def _reset_to_auto():
                        if hasattr(self, "_s3_omni_voice"):
                            self._s3_omni_voice.configure(values=[OMNIVOICE_AUTO_VOICE_LABEL])
                            self._s3_omni_voice.set(OMNIVOICE_AUTO_VOICE_LABEL)
                        if hasattr(self, "_s3_voice") and self._s3_engine.get() == "omnivoice":
                            self._s3_voice.configure(state="normal", values=[OMNIVOICE_AUTO_VOICE_LABEL])
                            self._s3_voice.set(OMNIVOICE_AUTO_VOICE_LABEL)
                    self.after(0, _reset_to_auto)
            except ImportError:
                self._s3_log("[OmniVoice] ⚠ Chưa có engines/omnivoice_engine.py — cài engine trước.")
            except Exception as e:
                self._s3_log(f"[OmniVoice] ❌ Lỗi kết nối: {e}")
        threading.Thread(target=_run, daemon=True).start()

    def _on_srv_device_change(self, value=""):
        """Lưu lựa chọn CPU/GPU cho OmniVoice server vào config.

        ĐÃ XÁC NHẬN hoạt động thật (đã xem server_manager.py): giá trị này
        được đọc lại và truyền vào TTSServerControlPanel(...) ngay lúc dựng
        UI Bước 3 (xem chỗ tạo self._srv_panel), rồi OmniVoiceServerManager
        lưu vào self.device và DÙNG THẬT khi build dòng lệnh khởi động
        (cmd = [..., "--device", self.device, ...] trong start()). Vì được
        đọc lúc dựng UI (không phải lúc bấm nút "Bật server"), đổi lựa chọn
        chỉ có tác dụng từ LẦN MỞ APP TIẾP THEO — nếu server đang chạy
        trong phiên hiện tại, cần tắt app và mở lại (không chỉ tắt/bật
        server) để áp dụng thiết bị mới."""
        device = "cpu" if value == "CPU" else "cuda:0"
        self.cfg["omnivoice_device"] = device
        try:
            save_config(self.cfg)
        except Exception:
            pass

        self._s3_log(f"[OmniVoice] Đã lưu lựa chọn chạy trên: {value} "
                      f"(--device {device}). Khởi động lại APP (đóng và mở "
                      f"lại KUDENKUDO VIDEO MASTER PRO) để server dùng đúng "
                      f"thiết bị mới khi bấm 'Bật server'.")

    def _s3_omni_cleanup(self):
        """Xóa thủ công toàn bộ cache audio + segment (từng chunk) đã lưu
        TRÊN SERVER (CACHE_DIR + SEGMENTS_DIR trong omnivoice_server.py).
        Server tự chối (409) nếu đang có job queued/processing để tránh
        xóa file đang dùng dở, lúc đó chỉ cần đợi job hiện tại xong rồi
        bấm lại. Không đụng tới thư mục "*_segments" cục bộ trên máy —
        xem _s3_local_segments_cleanup() cho việc đó."""
        url = self._s3_omni_url.get().strip() if hasattr(self, "_s3_omni_url") else ""
        url = url or DEFAULT_OMNIVOICE_URL
        omni_key = self._s3_omni_key.get().strip() if hasattr(self, "_s3_omni_key") else ""

        if not messagebox.askyesno(
            "Xác nhận",
            f"Xóa TOÀN BỘ cache + segment trên server ({url})?\n"
            "Không ảnh hưởng video/audio đã xuất, chỉ xóa file tạm dùng để cache lại."
        ):
            return

        self._s3_log(f"[OmniVoice] 🗑 Đang dọn cache & segment trên server {url}...")

        def _run():
            try:
                from engines.omnivoice_engine import cleanup_server
                data = cleanup_server(url, omni_key)

                if data.get("error"):
                    msg = data["error"]
                    self._s3_log(f"[OmniVoice] ⚠ {msg}")
                    self.after(0, lambda: messagebox.showwarning("Server đang bận", msg))
                    return

                summary = (
                    f"Đã xóa {data.get('cache_removed', 0)} file cache, "
                    f"{data.get('segments_removed', 0)} thư mục segment, "
                    f"{data.get('jobs_cleared', 0)} job cũ trên server."
                )
                self._s3_log(f"[OmniVoice] ✅ {summary}")
                self.after(0, lambda: messagebox.showinfo("Đã dọn xong", summary))

            except ImportError:
                self._s3_log("[OmniVoice] ⚠ Chưa có engines/omnivoice_engine.py — cài engine trước.")
            except Exception as e:
                import requests
                if isinstance(e, requests.exceptions.ConnectionError):
                    err = f"Không kết nối được tới {url} — server chạy chưa?"
                else:
                    err = str(e)
                self._s3_log(f"[OmniVoice] ❌ Lỗi khi dọn cache: {err}")
                self.after(0, lambda: messagebox.showerror("Lỗi", err))

        threading.Thread(target=_run, daemon=True).start()

    def _s3_local_segments_cleanup(self):
        """Xóa thủ công các thư mục "<tên>_segments" được tạo CẠNH file
        audio/video đã xuất trên máy Long (khi voiceover/story chạy với
        keep_segments=True). KHÁC HOÀN TOÀN với cache/segment trên server —
        xem _s3_omni_cleanup() cho việc đó. Cho phép chọn thư mục để quét
        vì các file export có thể nằm ở nhiều nơi khác nhau tùy dự án."""
        folder = filedialog.askdirectory(
            title="Chọn thư mục chứa file audio/video đã xuất để dọn segment cũ",
            parent=self
        )
        if not folder:
            return

        recursive = messagebox.askyesno(
            "Quét thư mục con?",
            "Quét luôn TẤT CẢ thư mục con bên trong (recursive)?\n\n"
            "Có: tìm khắp mọi cấp thư mục con — kỹ hơn nhưng có thể chậm nếu "
            "thư mục lớn.\n"
            "Không: chỉ tìm thư mục *_segments nằm trực tiếp trong thư mục đã chọn."
        )

        if not messagebox.askyesno(
            "Xác nhận",
            f"Xóa toàn bộ thư mục *_segments trong:\n{folder}\n"
            f"({'có' if recursive else 'không'} quét thư mục con)?\n\n"
            "Không ảnh hưởng file audio/video đã xuất, chỉ xóa bản sao từng "
            "dòng đã lưu để debug."
        ):
            return

        self._s3_log(f"[OmniVoice] 🗑 Đang quét & xóa segment cục bộ trong {folder}...")

        def _run():
            try:
                from engines.omnivoice_engine import cleanup_local_segments
                count, removed = cleanup_local_segments(
                    folder, recursive=recursive, log_fn=self._s3_log
                )
                summary = f"Đã xóa {count} thư mục segment cục bộ."
                self._s3_log(f"[OmniVoice] ✅ {summary}")
                self.after(0, lambda: messagebox.showinfo("Đã dọn xong", summary))
            except ImportError:
                self._s3_log("[OmniVoice] ⚠ Chưa có engines/omnivoice_engine.py — cài engine trước.")
            except Exception as e:
                err = str(e)
                self._s3_log(f"[OmniVoice] ❌ Lỗi khi dọn segment cục bộ: {err}")
                self.after(0, lambda: messagebox.showerror("Lỗi", err))

        threading.Thread(target=_run, daemon=True).start()

    def _s3_on_engine(self, value=""):
        desc = TTS_ENGINES.get(value, "")
        if hasattr(self,"_s3_engine_lbl"):
            self._s3_engine_lbl.configure(text=desc)

        voices = VOICES_PER_ENGINE.get(value, ["(Xem docs engine nay)"])
        # Đảm bảo VieNeu dùng đúng 10 giọng hardcode làm baseline ngay lập tức
        if value in ("vieneu", "vieneu_conv") and not voices:
            voices = list(VIENEU_PRESET_VOICES)
        if hasattr(self, "_s3_voice"):
            # FIX: Vbee Realtime để lại state="disabled" -> mọi engine khác
            # (OmniVoice...) không chọn được giọng. Luôn mở lại khi không phải vbee.
            if value != "vbee":
                self._s3_voice.configure(state="normal")
            self._s3_voice.configure(values=voices)
            cur = self._s3_voice.get()
            if cur not in voices:
                self._s3_voice.set(voices[0] if voices else "")

        # VieNeu: tải danh sách giọng thực từ SDK bất đồng bộ để không block UI
        if value == "vieneu":
            def _load_vieneu_voices():
                try:
                    from engines.vieneu_engine import list_preset_voices
                    real_voices = list_preset_voices()
                    if real_voices and len(real_voices) > 2:
                        def _update():
                            if hasattr(self, "_s3_voice") and self._s3_engine.get() == "vieneu":
                                cur = self._s3_voice.get()
                                self._s3_voice.configure(values=real_voices)
                                if cur not in real_voices:
                                    self._s3_voice.set(real_voices[0])
                        self.after(0, _update)
                except Exception:
                    pass
            import threading
            threading.Thread(target=_load_vieneu_voices, daemon=True).start()

        hints = {
            "edge":        "Khong can key.",
            "azure":       "Nhap Azure Speech key. Region o cot ben canh.",
            "elevenlabs":  "Nhap ElevenLabs API key. Voice ID vao o Giong.",
            "vbee":        "Cau hinh App-Id + Token o panel ben duoi. Khong dung o nay.",
            "vieneu":      "Offline. De trong = giong mac dinh. Hoac nhap duong dan file audio mau (3-5s) de Clone giong.",
            "vieneu_conv": "Offline. Khong can key. Gan giong cho tung nhan vat o panel ben duoi.",
            "piper":       "Offline. De trong hoac nhap duong dan piper.exe. O 'Voice': nhap duong dan file .onnx.",
            "omnivoice":   "Nhap URL OmniVoice server (vd: http://localhost:8090). De trong = dung cong mac dinh.",
        }
        if hasattr(self, "_s3_tts_key"):
            self._s3_tts_key.configure(placeholder_text=hints.get(value, "API key hoac duong dan model"))

        # Nút 📂 chọn file giọng mẫu chỉ có ý nghĩa với VieNeu đơn giọng
        # (vieneu_conv có panel riêng theo từng nhân vật rồi, không cần nút này).
        if hasattr(self, "_s3_tts_key_browse_btn"):
            if value == "vieneu":
                self._s3_tts_key_browse_btn.pack(side="left", padx=2)
                self._s3_tts_key.configure(show="")  # path dễ đọc hơn khi để dạng "*"
            else:
                self._s3_tts_key_browse_btn.pack_forget()

        # Ẩn/hiện panel hội thoại
        if hasattr(self, "_s3_conv_frame"):
            if value == "vieneu_conv":
                self._s3_conv_frame.pack(fill="x", padx=12, pady=(0, 6))
            else:
                self._s3_conv_frame.pack_forget()

        # Ẩn/hiện panel Piper
        if hasattr(self, "_s3_piper_frame"):
            if value == "piper":
                self._s3_piper_frame.pack(fill="x", padx=12, pady=(0, 6))
            else:
                self._s3_piper_frame.pack_forget()

        # Ẩn/hiện panel OmniVoice
        if hasattr(self, "_s3_omni_frame"):
            if value == "omnivoice":
                self._s3_omni_frame.pack(fill="x", padx=12, pady=(0, 6))
                # Tự động thử nạp danh sách giọng thật ngay khi chọn engine này,
                # tránh tình huống combobox còn giữ giá trị mặc định/cũ không
                # khớp với server đang chạy (nguồn gốc lỗi 404 "speaker_0" trước đây).
                self._s3_omni_connect()
            else:
                self._s3_omni_frame.pack_forget()

        # Ẩn/hiện panel "⏩ Tự tăng tốc khớp khung thời gian" — nằm trong
        # panel "Server Local" (srv_card, khung thường không cuộn), tách
        # khỏi _s3_omni_frame để luôn thấy ngay không phụ thuộc cuộn/chiều
        # cao cửa sổ (xem ghi chú lúc khai báo self._s3_omni_fit_frame).
        if hasattr(self, "_s3_omni_fit_frame"):
            if value == "omnivoice":
                self._s3_omni_fit_frame.pack(fill="x", padx=10, pady=(0, 10))
            else:
                self._s3_omni_fit_frame.pack_forget()

        # Ẩn/hiện panel Vbee
        if hasattr(self, "_s3_vbee_frame"):
            if value == "vbee":
                self._s3_vbee_frame.pack(fill="x", padx=12, pady=(0, 6))
                self._s3_vbee_on_mode()
            else:
                self._s3_vbee_frame.pack_forget()

    def _s3_vbee_on_mode(self, value=None):
        """Realtime chỉ có 1 giọng (Ngọc Huyền, khoá combobox); Batch cho chọn
        trong danh sách giọng phổ biến (gõ tay voiceCode khác cũng được)."""
        if not hasattr(self, "_s3_vbee_mode") or not hasattr(self, "_s3_voice"):
            return
        mode = "realtime" if self._s3_vbee_mode.get() == "Realtime" else "batch"
        if mode == "realtime":
            self._s3_voice.configure(values=[REALTIME_VOICE_LABEL], state="disabled")
            self._s3_voice.set(REALTIME_VOICE_LABEL)
        else:
            voices = list(DEFAULT_BATCH_VOICES.keys())
            self._s3_voice.configure(values=voices, state="normal")
            if self._s3_voice.get() not in voices:
                self._s3_voice.set(voices[0])

    def _s3_list_voices(self):
        eng = self._s3_engine.get() if hasattr(self,"_s3_engine") else "edge"
        key = self._s3_tts_key.get().strip() if hasattr(self,"_s3_tts_key") else ""
        def _run():
            try:
                if eng == "elevenlabs" and key:
                    from step3_voiceover import get_elevenlabs_voices
                    voices = get_elevenlabs_voices(key)
                    txt = "\n".join(f"  {v['name']:30s} {v['id']}" for v in voices)
                    self._s3_log(f"[VOICE] ElevenLabs voices:\n{txt}")
                elif eng == "edge":
                    import edge_tts
                    async def _get():
                        mgr = edge_tts.VoicesManager()
                        await mgr.create()
                        return [v for v in mgr.voices if "vi" in v["Locale"].lower()]
                    vi = asyncio.run(_get())
                    for v in vi:
                        self._s3_log(f"  {v['FriendlyName']:40s} {v['ShortName']}")
                elif eng == "vieneu":
                    from engines.vieneu_engine import list_preset_voices
                    names = list_preset_voices()
                    if names:
                        self._s3_log(f"[VieNeu] {len(names)} giọng:")
                        for n in names:
                            self._s3_log(f"  • {n}")
                        # Cập nhật dropdown với danh sách thực từ SDK
                        self.after(0, lambda v=names: (
                            self._s3_voice.configure(values=v),
                            self._s3_voice.set(v[0]) if self._s3_voice.get() not in v else None,
                        ))
                    else:
                        self._s3_log("[VieNeu] Không lấy được danh sách giọng.")
                elif eng == "piper":
                    self._s3_log("[Piper] Model tiếng Việt (tải từ HuggingFace):")
                    self._s3_log("  vi_VN-vivos-x_low  → chất lượng thấp, nhanh")
                    self._s3_log("  vi_VN-vivos-low    → chất lượng trung bình")
                    self._s3_log("Tải: https://huggingface.co/rhasspy/piper-voices/tree/main/vi/vi_VN")
                    self._s3_log("Nhập đường dẫn .onnx vào ô 'Voice / Model ID'.")
                elif eng == "omnivoice":
                    from engines.omnivoice_engine import list_omnivoice_voices, is_omnivoice_running, DEFAULT_OMNIVOICE_URL
                    url = self._s3_omni_url.get().strip() if hasattr(self, "_s3_omni_url") else ""
                    url = url or DEFAULT_OMNIVOICE_URL
                    omni_key = self._s3_omni_key.get().strip() if hasattr(self, "_s3_omni_key") else ""
                    self.cfg["omnivoice_url"] = url
                    self.cfg["omnivoice_api_key"] = omni_key
                    try: save_config(self.cfg)
                    except Exception: pass
                    self._s3_log(f"[OmniVoice] Lấy danh sách giọng từ {url}...")
                    voices = list_omnivoice_voices(url, omni_key)
                    if voices:
                        self._s3_log(f"[OmniVoice] {len(voices)} giọng:")
                        for v in voices:
                            self._s3_log(f"  {v}")
                        def _update_omni(v=voices):
                            if hasattr(self, "_s3_omni_voice"):
                                all_values = [OMNIVOICE_AUTO_VOICE_LABEL] + v
                                self._s3_omni_voice.configure(values=all_values)
                                if self._s3_omni_voice.get() not in all_values:
                                    self._s3_omni_voice.set(v[0])
                            # Đồng bộ ngược lên ô "Giọng/ID:" phía trên.
                            if hasattr(self, "_s3_voice") and self._s3_engine.get() == "omnivoice":
                                self._s3_voice.configure(values=v)
                                if self._s3_voice.get() not in v:
                                    self._s3_voice.set(v[0])
                        self.after(0, _update_omni)
                    elif voices is None:
                        if is_omnivoice_running(url):
                            self._s3_log("[OmniVoice] ⚠ Server chạy nhưng /voices lỗi — xem log server.")
                        else:
                            self._s3_log("[OmniVoice] Không kết nối được — server chưa chạy?")
                            self._s3_log("Bật ở panel 'Server Local', hoặc chạy: "
                                          "kuden_env\\Scripts\\python.exe omnivoice_server.py "
                                          "(không dùng lệnh 'python' trần).")
                    else:
                        self._s3_log("[OmniVoice] ✅ Server đang chạy, nhưng chưa có giọng nào trong voices/.")
                        self._s3_log("Để trống 'Giọng' để dùng Auto Voice, hoặc thêm .wav mẫu vào thư mục voices/.")
                        def _reset_omni_auto():
                            if hasattr(self, "_s3_omni_voice"):
                                self._s3_omni_voice.configure(values=[OMNIVOICE_AUTO_VOICE_LABEL])
                                self._s3_omni_voice.set(OMNIVOICE_AUTO_VOICE_LABEL)
                        self.after(0, _reset_omni_auto)
                elif eng == "vbee":
                    app_id = self._s3_vbee_appid.get().strip() if hasattr(self, "_s3_vbee_appid") else ""
                    token  = self._s3_vbee_token.get().strip()  if hasattr(self, "_s3_vbee_token")  else ""
                    if not app_id or not token:
                        self._s3_log("[Vbee] Nhập App-Id + Token ở panel bên dưới trước đã.")
                    else:
                        self._s3_log("[Vbee] Đang lấy toàn bộ danh sách giọng từ API...")
                        voices = list_vbee_voices(app_id, token)
                        if voices:
                            self._s3_log(f"[Vbee] {len(voices)} giọng (chế độ Batch mới dùng được đầy đủ):")
                            for v in voices:
                                self._s3_log(f"  {v.get('code', '?'):40s} {v.get('name', '')} ({v.get('gender', '')})")
                            self._s3_log("Muốn dùng giọng không có trong danh sách nhanh (dropdown 'Giọng/ID')? "
                                         "Gõ thẳng voiceCode ở trên vào ô đó, vẫn hoạt động bình thường.")
                        else:
                            self._s3_log("[Vbee] Không lấy được danh sách — kiểm tra lại App-Id/Token, "
                                         "hoặc dùng 10 giọng phổ biến có sẵn trong dropdown 'Giọng/ID'.")
                else:
                    self._s3_log(f"[VOICE] Xem docs engine {eng} để biết danh sách giọng.")
            except Exception as e:
                self._s3_log(f"⚠ {e}")
        threading.Thread(target=_run, daemon=True).start()

    def _s3_preview(self):
        eng = self._s3_engine.get() if hasattr(self,"_s3_engine") else "edge"
        v   = self._s3_voice.get()
        r   = self._s3_speed.get()
        key = self._s3_tts_key.get().strip() if hasattr(self,"_s3_tts_key") else ""
        self._s3_log(f"▶ Nghe thử [{eng}]: {v}")
        async def _run():
            try:
                tmp = await preview_voice_async(
                    text="Đây là giọng đọc thử nghiệm. Kudenkudo Video Master Pro.",
                    engine=eng, voice=v, rate=r,
                    az_key=key if eng=="azure" else "", el_key=key if eng=="elevenlabs" else "",
                    el_voice_id=v if eng=="elevenlabs" else "",
                    piper_model=v if eng=="piper" else "", vits_model=v if eng=="vits" else "",
                    vieneu_ref=key if eng=="vieneu" else "",
                    vbee_app_id=self._s3_vbee_appid.get().strip() if eng == "vbee" and hasattr(self, "_s3_vbee_appid") else "",
                    vbee_token=self._s3_vbee_token.get().strip()  if eng == "vbee" and hasattr(self, "_s3_vbee_token") else "",
                    vbee_mode=("realtime" if getattr(self, "_s3_vbee_mode", None) and self._s3_vbee_mode.get() == "Realtime" else "batch") if eng == "vbee" else "realtime",
                    el_stability=self._s3_vs_stability.get() if hasattr(self, "_s3_vs_stability") else 0.5,
                    el_similarity=self._s3_vs_similarity.get() if hasattr(self, "_s3_vs_similarity") else 0.75,
                    el_speed=self._s3_vs_speed.get() if hasattr(self, "_s3_vs_speed") else 1.0,
                )
                if sys.platform=="win32": os.startfile(tmp)
                else: subprocess.Popen(["xdg-open",tmp])
            except Exception as e:
                self._s3_log(f"⚠ Preview lỗi: {e}")
        threading.Thread(target=lambda: asyncio.run(_run()), daemon=True).start()

    def _s4_default_out(self) -> str:
        suffix = "_FINAL_169" if self._tl_out_size()[0] > self._tl_out_size()[1] else "_FINAL_916"
        return os.path.splitext(self._s4_video.get())[0] + suffix + ".mp4"

    def _s4_update_play_state(self):
        """Bật/tắt nút ▶ Play tuỳ theo output hiện tại có tồn tại trên đĩa không."""
        out = self._s4_output.get().strip()
        if not out and self._s4_video.get().strip():
            out = self._s4_default_out()
        if out and os.path.exists(out):
            self._s4_last_output = out
            self._s4_play_btn.configure(state="normal")
        else:
            self._s4_last_output = ""
            self._s4_play_btn.configure(state="disabled")

    def _open_preview(self, path: str):
        """Mở cửa sổ preview nhúng (VLC) cho video/audio; fallback trình phát ngoài nếu chưa cài VLC."""
        if open_preview_window is not None and vlc_available():
            open_preview_window(self, path, C, title="Xem trước")
            return
        # Fallback: chưa cài VLC hoặc thiếu module -> mở bằng trình phát mặc định
        try:
            if sys.platform == "win32":
                os.startfile(path)
            else:
                subprocess.Popen(["xdg-open", path])
            if open_preview_window is not None:
                messagebox.showinfo(
                    "Gợi ý",
                    "Đã mở bằng trình phát mặc định.\n\n"
                    "Cài VLC Media Player (videolan.org) để xem preview ngay trong app "
                    "với Play/Pause/Seek, không cần mở app ngoài."
                )
        except Exception as e:
            messagebox.showerror("Lỗi", f"Không mở được video:\n{e}")

    def _s4_play_output(self):
        path = self._s4_last_output
        if not path or not os.path.exists(path):
            messagebox.showwarning("Không tìm thấy", "Chưa có video output để phát — render trước đã.")
            self._s4_update_play_state()
            return
        self._s4_log(f"▶ Đang mở preview: {os.path.basename(path)}")
        self._open_preview(path)

    def _s4_bgm_refresh(self):
        """Hiện đúng hàng nhập theo nguồn nhạc; pack(before=) để giữ vị trí ổn định."""
        anchor = getattr(self, "_s4_bgm_wrap", None)
        if hasattr(self, "_s4_bgm_file_row"): self._s4_bgm_file_row.pack_forget()
        if hasattr(self, "_s4_bgm_folder_row"): self._s4_bgm_folder_row.pack_forget()
        if hasattr(self, "_s4_bgm_ai_row"): self._s4_bgm_ai_row.pack_forget()

        eng = self._s4_bgm_engine.get() if hasattr(self, "_s4_bgm_engine") else "Thư mục BGM (Ngẫu nhiên)"
        if eng.startswith("ElevenLabs"):
            row = self._s4_bgm_ai_row
        elif "Thư mục" in eng:
            row = self._s4_bgm_folder_row
        else:
            row = self._s4_bgm_file_row

        kw = dict(fill="x", padx=10, pady=(0, 3))
        try:
            row.pack(before=anchor, **kw) if anchor is not None else row.pack(**kw)
        except Exception:
            row.pack(**kw)

    def _s4_bgm_pick(self):
        p = filedialog.askopenfilename(
            filetypes=[("Audio", "*.mp3 *.wav *.m4a *.aac *.flac *.ogg")], parent=self)
        _focus_after(self)
        if p:
            self._s4_bgm_file.delete(0, "end"); self._s4_bgm_file.insert(0, p)
            self._tl_load_bgm(p)

    def _s4_bgm_pick_folder(self):
        d = filedialog.askdirectory(parent=self, title="Chọn thư mục chứa nhạc nền BGM")
        _focus_after(self)
        if d:
            self._s4_bgm_folder_entry.delete(0, "end")
            self._s4_bgm_folder_entry.insert(0, d)

    def _get_bgm_options(self) -> BgmOptions:
        """Đọc toàn bộ cấu hình từ giao diện trả về instance BgmOptions chuẩn."""
        if not hasattr(self, "_s4_bgm_on") or not self._s4_bgm_on.get():
            return BgmOptions(enabled=False)
        eng = self._s4_bgm_engine.get() if hasattr(self, "_s4_bgm_engine") else "Thư mục BGM (Ngẫu nhiên)"
        if eng.startswith("ElevenLabs"):
            # ElevenLabs dùng AI generation qua step_music riêng
            return BgmOptions(enabled=False)

        is_folder = "Thư mục" in eng
        vol = float(self._s4_bgm_vol.get()) if hasattr(self, "_s4_bgm_vol") else 0.25
        duck_vol = float(self._s4_bgm_duck_vol.get()) if hasattr(self, "_s4_bgm_duck_vol") else 0.08
        fade = float(self._s4_bgm_fade.get()) if hasattr(self, "_s4_bgm_fade") else 2.0
        ducking = bool(self._s4_bgm_duck.get()) if hasattr(self, "_s4_bgm_duck") else True
        loop = bool(self._s4_bgm_loop.get()) if hasattr(self, "_s4_bgm_loop") else True
        shuffle = bool(self._s4_bgm_shuffle.get()) if hasattr(self, "_s4_bgm_shuffle") else True

        if is_folder:
            f_path = self._s4_bgm_folder_entry.get().strip() if hasattr(self, "_s4_bgm_folder_entry") else ""
            if not f_path or not os.path.isdir(f_path):
                f_path = os.path.join(os.path.dirname(__file__), "bgm")
            return BgmOptions(
                enabled=True,
                folder_path=f_path,
                shuffle=shuffle,
                volume=vol,
                ducking=ducking,
                duck_volume=duck_vol,
                loop=loop,
                fade_out_sec=fade,
            )
        else:
            p_file = self._s4_bgm_file.get().strip() if hasattr(self, "_s4_bgm_file") else ""
            return BgmOptions(
                enabled=bool(p_file and os.path.isfile(p_file)),
                file_path=p_file,
                volume=vol,
                ducking=ducking,
                duck_volume=duck_vol,
                loop=loop,
                fade_out_sec=fade,
            )

    def _s4_run(self):
        if not self._s4_video.get():
            messagebox.showwarning("Thiếu", "Chọn video trước!"); return

        # ── 1. Tự động đồng bộ phụ đề từ Timeline sang bộ Render ─────────────
        # Đảm bảo tất cả phụ đề hiện có trên Timeline (tạo tự động / kịch bản / tải file / cắt chỉnh)
        # luôn luôn được ghi ra SRT và xuất thành video mà không cần bấm thủ công "Lưu SRT".
        if hasattr(self, "_tl_widget"):
            tl_subs = self._tl_widget.get_subtitle_clips()
            if tl_subs:
                try:
                    export_dir = tempfile.gettempdir()
                    tmp_export_srt = os.path.join(export_dir, f"vmp_render_active_{int(time.time())}.srt")
                    n_written = self._tl_widget.export_srt(tmp_export_srt)
                    if n_written > 0 and os.path.isfile(tmp_export_srt):
                        self._s4_srt.set(tmp_export_srt)
                        self._s4_log(f"🎬 Đã tự động đồng bộ {n_written} câu phụ đề từ Timeline sang bộ Render.")
                except Exception as e:
                    self._s4_log(f"⚠️ Tự động xuất phụ đề từ Timeline gặp lỗi: {e}")

        if not self._s4_srt.get():
            self._s4_log("ℹ️ Không có SRT — sẽ render không có phụ đề.")
        if not self._s4_audio.get():
            self._s4_log("ℹ️ Không có voiceover — sẽ giữ audio gốc của video.")
        out = self._s4_output.get() or self._s4_default_out()

        align_str = self._s4_align.get().strip() if hasattr(self, "_s4_align") else "2"
        free_pos_sub = align_str.startswith("5")
        m_align = re.match(r"^(\d+)", align_str)
        try:
            align = int(m_align.group(1)) if m_align else 2
        except Exception:
            align = 2
        if free_pos_sub:
            # "5·Tự do" không phải mã ASS hợp lệ — dùng alignment=2 (giữa-dưới)
            # làm mốc neo cho \pos(), khớp với anchor="s" đang dùng ở preview.
            align = 2
        try: fsize = int(self._s4_size_var.get())
        except ValueError: fsize = 28
        try: mv = int(self._s4_margin.get())
        except ValueError: mv = 80
        try: bgbox_mv = int(self._s4_bgbox_margin.get()) if hasattr(self, "_s4_bgbox_margin") else 40
        except ValueError: bgbox_mv = 40

        logo_pos_name = self._s4_logo_pos.get()
        logo_start_sec = None
        logo_end_sec = None
        if hasattr(self, "_tl_widget"):
            img_clips = self._tl_widget.get_image_clips()
            vid_clips = [c for c in self._tl_widget._clips if c.track == "video"]
            if img_clips:
                logo_start_sec = img_clips[0].start
                if vid_clips and img_clips[0].end >= vid_clips[0].end - 0.5:
                    logo_end_sec = None
                else:
                    logo_end_sec = img_clips[0].end
        logo_opts = LogoOptions(
            path=self._s4_logo.get(), scale=round(self._s4_logo_sl.get(), 2), position=logo_pos_name,
            pos_x_pct=self._tl_logo_pos_free["x"] if logo_pos_name == "custom" else 50.0,
            pos_y_pct=self._tl_logo_pos_free["y"] if logo_pos_name == "custom" else 90.0,
            start_sec=logo_start_sec,
            end_sec=logo_end_sec,
        )
        sub_style = SubtitleStyle(
            font_name=self._s4_font.get(), font_size=fsize, bold=bool(self._s4_bold.get()),
            primary_color=hex_to_ass(self._s4_pc.get()), outline_color=hex_to_ass(self._s4_oc.get()),
            shadow=int(self._s4_shadow.get() or 2), alignment=align, margin_v=mv,
            free_pos=free_pos_sub,
            pos_x_pct=self._tl_sub_pos["x"] if free_pos_sub else 50.0,
            pos_y_pct=self._tl_sub_pos["y"] if free_pos_sub else 92.0,
            karaoke=bool(self._s4_karaoke.get()) if hasattr(self, "_s4_karaoke") else False,
            karaoke_color=hex_to_ass(self._s4_karaoke_color.get()) if hasattr(self, "_s4_karaoke_color") else "&H0000D7FF",
            bg_box=bool(self._s4_bgbox.get()) if hasattr(self, "_s4_bgbox") else False,
            bg_color=(self._s4_bgbox_color.get().lstrip("#") if hasattr(self, "_s4_bgbox_color") else "000000"),
            bg_opacity=float(self._s4_bgbox_opacity_sl.get()) if hasattr(self, "_s4_bgbox_opacity_sl") else 0.5,
            bg_margin_v=bgbox_mv,
        )
        to_style, to_items = self._get_text_overlay_options()
        fit_val = self._s4_video_fit.get() if hasattr(self, "_s4_video_fit") else "fit"
        video_fit = "fill" if ("Fill" in fit_val or "Lấp đầy" in fit_val or fit_val == "fill") else "fit"
        video_zoom = float(self._s4_video_zoom_sl.get()) if hasattr(self, "_s4_video_zoom_sl") else 1.0
        video_pan_x = float(self._s4_video_pan_x_sl.get()) if hasattr(self, "_s4_video_pan_x_sl") else 50.0
        video_pan_y = float(self._s4_video_pan_y_sl.get()) if hasattr(self, "_s4_video_pan_y_sl") else 50.0
        jc_on = bool(self._s4_jump_cut.get()) if hasattr(self, "_s4_jump_cut") else False
        jc_thresh = float(self._s4_jc_thresh_sl.get()) if hasattr(self, "_s4_jc_thresh_sl") else -30.0
        jc_dur = float(self._s4_jc_dur_sl.get()) if hasattr(self, "_s4_jc_dur_sl") else 0.4
        self.cfg["video_fit_mode"] = video_fit
        self.cfg["video_zoom"] = video_zoom
        self.cfg["video_pan_x"] = video_pan_x
        self.cfg["video_pan_y"] = video_pan_y
        self.cfg["jump_cut_enabled"] = jc_on
        self.cfg["jump_cut_silence_thresh"] = jc_thresh
        self.cfg["jump_cut_min_duration"] = jc_dur

        opts = RenderOptions(
            video_path=self._s4_video.get(), srt_path=self._s4_srt.get(), audio_path=self._s4_audio.get(), output_path=out,
            video_fit_mode=video_fit, video_zoom=video_zoom, video_pan_x=video_pan_x, video_pan_y=video_pan_y,
            jump_cut=jc_on, jump_cut_silence_thresh=jc_thresh, jump_cut_min_duration=jc_dur,
            logo=logo_opts,
            watermark=self._get_watermark_options(),
            text_overlay_style=to_style, text_overlays=to_items,
            style=sub_style,
            anti_copyright=self._get_anti_copyright_options(),
            bgm=self._get_bgm_options(),
            keep_orig=bool(self._s4_keep.get()), mix_ratio=self._s4_mix.get(), crf=int(self.cfg.get("crf",22)), preset=self.cfg.get("video_preset","fast"), bg_color=self._s4_bg.get().lstrip("#") or "3a3a3a", ffmpeg=self.cfg.get("ffmpeg_path","ffmpeg"), ffprobe=self.cfg.get("ffprobe_path","ffprobe"),
            keep_resolution=bool(self._s4_keep_res.get() if hasattr(self, "_s4_keep_res") else False),
            separate_vocals=bool(self._s4_sep_vocals.get() if hasattr(self, "_s4_sep_vocals") else False),
            demucs_model=self._s4_demucs_model.get() if hasattr(self, "_s4_demucs_model") else "htdemucs",
            auto_trim_to_audio=bool(self._s4_trim_audio.get() if hasattr(self, "_s4_trim_audio") else False),
            use_gpu=bool(self.cfg.get("use_gpu", False)),
            gpu_encoder=self.cfg.get("gpu_encoder", "h264_nvenc"),
        )
        bgm_opts = None
        if hasattr(self, "_s4_bgm_on") and self._s4_bgm_on.get():
            use_ai = self._s4_bgm_engine.get().startswith("ElevenLabs") if hasattr(self, "_s4_bgm_engine") else False
            self.cfg.update({
                "bgm_enabled": True,
                "bgm_engine_label": self._s4_bgm_engine.get() if hasattr(self, "_s4_bgm_engine") else "",
                "bgm_file": self._s4_bgm_file.get().strip() if hasattr(self, "_s4_bgm_file") else "",
                "bgm_folder": self._s4_bgm_folder_entry.get().strip() if hasattr(self, "_s4_bgm_folder_entry") else "",
                "bgm_elevenlabs_key": self._s4_bgm_key.get().strip() if hasattr(self, "_s4_bgm_key") else "",
                "bgm_volume": round(self._s4_bgm_vol.get(), 2) if hasattr(self, "_s4_bgm_vol") else 0.25,
                "bgm_duck_volume": round(self._s4_bgm_duck_vol.get(), 2) if hasattr(self, "_s4_bgm_duck_vol") else 0.08,
                "bgm_fade_out": round(self._s4_bgm_fade.get(), 1) if hasattr(self, "_s4_bgm_fade") else 2.0,
                "bgm_ducking": bool(self._s4_bgm_duck.get()) if hasattr(self, "_s4_bgm_duck") else True,
                "bgm_loop": bool(self._s4_bgm_loop.get()) if hasattr(self, "_s4_bgm_loop") else True,
                "bgm_shuffle": bool(self._s4_bgm_shuffle.get()) if hasattr(self, "_s4_bgm_shuffle") else True,
            })
            save_config(self.cfg)
            if use_ai:
                if run_music is None:
                    messagebox.showwarning("Nhạc nền", "Thiếu step_music.py — bỏ qua nhạc nền AI.")
                elif not self._s4_bgm_key.get().strip():
                    messagebox.showwarning("Nhạc nền", "Nhập ElevenLabs API key (hoặc chuyển sang 'Tệp có sẵn / Thư mục BGM')."); return
                else:
                    bgm_opts = MusicOptions(
                        video_path=out, srt_path=self._s4_srt.get(),
                        engine="elevenlabs",
                        bgm_file="",
                        elevenlabs_key=self._s4_bgm_key.get().strip(),
                        gemini_key=self.cfg.get("gemini_key", ""),
                        gemini_model=self.cfg.get("gemini_model", "gemini-2.0-flash"),
                        manual_prompt=self._s4_bgm_prompt.get().strip(),
                        volume=float(self._s4_bgm_vol.get()), duck=bool(self._s4_bgm_duck.get()),
                        ffmpeg=self.cfg.get("ffmpeg_path", "ffmpeg"), ffprobe=self.cfg.get("ffprobe_path", "ffprobe"),
                    )
        else:
            if self.cfg.get("bgm_enabled"):
                self.cfg["bgm_enabled"] = False; save_config(self.cfg)
        self._s4_cancel = False
        self._s4_export_state(True, 0.0)
        _out_w, _out_h = self._tl_out_size()
        def _run():
            try:
                _s4mod.set_output_size(_out_w, _out_h)   # 9:16 hoặc 16:9 theo nút ở Preview
                if opts.style.karaoke:
                    if not opts.srt_path or not opts.audio_path:
                        self._s4_log("⚠ Karaoke cần cả SRT và Voiceover — bỏ qua hiệu ứng karaoke, render phụ đề bình thường.")
                        opts.style.karaoke = False
                    else:
                        try:
                            import karaoke_align
                            k_model = self._s4_karaoke_model.get() if hasattr(self, "_s4_karaoke_model") else "base"
                            opts.karaoke_words = karaoke_align.build_karaoke_words(
                                opts.srt_path, opts.audio_path, whisper_model=k_model,
                                log_fn=self._s4_log, cancel_fn=lambda: self._s4_cancel,
                            )
                        except Exception as e:
                            self._s4_log(f"⚠ Lỗi phân tích karaoke: {e} — render phụ đề bình thường (không có hiệu ứng).")
                            opts.style.karaoke = False
                run_render(opts, log_fn=self._s4_log, cancel_fn=lambda: self._s4_cancel, progress_fn=lambda p: self.after(0, lambda p=p: self._s4_export_state(True, p)))
                bgm_note = ""
                if bgm_opts is not None and not self._s4_cancel:
                    try:
                        self._s4_log("── Nhạc nền (BGM) ──")
                        run_music(bgm_opts, log_fn=self._s4_log, cancel_fn=lambda: self._s4_cancel)
                        bgm_note = "\n🎼 Đã thêm nhạc nền."
                    except Exception as e:
                        # Render đã xong — lỗi nhạc không được làm mất video đã render.
                        self._s4_log(f"⚠ Không thêm được nhạc nền: {e}")
                        bgm_note = "\n⚠ Nhạc nền lỗi (video vẫn giữ nguyên, xem log)."
                self.after(0, lambda: self._s4_update_play_state())
                self.after(0, lambda: messagebox.showinfo("Bước 4","✅ Render xong!\n→ "+out+bgm_note))
            except Exception as e:
                self._s4_log(f"❌ {e}")
            finally:
                _s4mod.set_output_size(1080, 1920)       # trả về mặc định cho Pipeline/tab khác
                self.after(0, lambda: self._s4_export_state(False))
        threading.Thread(target=_run, daemon=True).start()

    def _batch_pick_outdir(self):
        d = filedialog.askdirectory(parent=self, title="Chọn thư mục xuất video hàng loạt")
        _focus_after(self)
        if d:
            self._batch_outdir.delete(0, "end")
            self._batch_outdir.insert(0, d)
            self.cfg["output_dir"] = d
            try: save_config(self.cfg)
            except Exception: pass

    def _batch_open_outdir(self):
        d = self._batch_outdir.get().strip()
        if not d and self._batch_items:
            d = os.path.dirname(self._batch_items[0].video_path)
        if not d:
            d = self.cfg.get("output_dir", "")
        if os.path.isdir(d):
            if sys.platform == "win32":
                os.startfile(d)
            else:
                subprocess.run(["xdg-open", d])
        else:
            messagebox.showinfo("Thư mục", f"Chưa tồn tại thư mục xuất:\n{d or '(Chưa chọn)'}")

    def _batch_toggle_log(self):
        self._batch_log_open = not self._batch_log_open
        if self._batch_log_open:
            self._batch_log_wrap.configure(height=120)
            self._batch_log_toggle_btn.configure(text="▾ LOG")
        else:
            self._batch_log_wrap.configure(height=0)
            self._batch_log_toggle_btn.configure(text="▸ LOG")

    def _batch_add_files(self):
        files = filedialog.askopenfilenames(
            filetypes=[("Video", "*.mp4 *.mkv *.mov *.avi *.webm *.flv *.ts")], parent=self
        )
        _focus_after(self)
        if not files:
            return
        added = 0
        existing_paths = {it.video_path for it in self._batch_items}
        for f in files:
            if f not in existing_paths:
                idx = len(self._batch_items) + 1
                item = BatchItem(index=idx, video_path=f, filename=os.path.basename(f))
                self._batch_items.append(item)
                existing_paths.add(f)
                added += 1
        if added > 0:
            self._batch_queue = [it.video_path for it in self._batch_items]
            self._batch_refresh_ui_list()
            self._batch_log(f"➕ Đã thêm {added} video vào hàng đợi.")

    def _batch_add_folder(self):
        d = filedialog.askdirectory(parent=self, title="Chọn thư mục chứa video cần xử lý hàng loạt")
        _focus_after(self)
        if not d:
            return
        found = scan_video_files(d, recursive=False)
        if not found:
            messagebox.showinfo("Quét thư mục", f"Không tìm thấy video hợp lệ nào trong:\n{d}")
            return
        existing_paths = {it.video_path for it in self._batch_items}
        added = 0
        for f in found:
            if f not in existing_paths:
                idx = len(self._batch_items) + 1
                item = BatchItem(index=idx, video_path=f, filename=os.path.basename(f))
                self._batch_items.append(item)
                existing_paths.add(f)
                added += 1
        self._batch_queue = [it.video_path for it in self._batch_items]
        self._batch_refresh_ui_list()
        self._batch_log(f"📁 Đã quét thư mục '{os.path.basename(d)}': thêm {added} video.")
        messagebox.showinfo("Quét thư mục", f"Đã thêm {added} video từ thư mục:\n{d}")

    def _batch_remove_last(self):
        if self._batch_items:
            removed = self._batch_items.pop()
            self._batch_queue = [it.video_path for it in self._batch_items]
            self._batch_refresh_ui_list()
            self._batch_log(f"🗑 Đã xóa video: {removed.filename}")

    def _batch_clear_all(self):
        if not self._batch_items:
            return
        if self._batch_is_running:
            messagebox.showwarning("Đang chạy", "Không thể xóa hàng đợi khi đang xử lý! Nhấn 'Dừng lại' trước.")
            return
        self._batch_items.clear()
        self._batch_queue.clear()
        self._batch_refresh_ui_list()
        self._batch_log("🧹 Đã làm trống toàn bộ hàng đợi.")

    def _batch_refresh_ui_list(self):
        for w in self._batch_queue_scroll.winfo_children():
            w.destroy()
        self._batch_row_widgets.clear()

        total = len(self._batch_items)
        self._batch_count_lbl.configure(text=f"Hàng đợi: {total} video")

        if not self._batch_items:
            empty = ctk.CTkLabel(
                self._batch_queue_scroll,
                text="✨ Hàng đợi trống. Nhấn \"➕ Thêm tệp video\" hoặc \"📁 Thêm cả thư mục\" để bắt đầu.",
                font=("Arial", 11), text_color=C["dim"]
            )
            empty.pack(pady=40)
            return

        for idx, item in enumerate(self._batch_items, 1):
            item.index = idx
            row = ctk.CTkFrame(self._batch_queue_scroll, fg_color=C["card2"], corner_radius=6, height=36)
            row.pack(fill="x", pady=2, padx=4)
            row.pack_propagate(False)

            ctk.CTkLabel(row, text=f"#{idx:02d}", width=34, font=("Consolas", 10, "bold"), text_color=C["muted"]).pack(side="left", padx=(6, 2))

            name_lbl = ctk.CTkLabel(row, text=item.filename, font=("Arial", 10), text_color=C["text"], anchor="w")
            name_lbl.pack(side="left", fill="x", expand=True, padx=(2, 6))

            step_lbl = ctk.CTkLabel(row, text=f"[{item.step_name}]", font=("Arial", 9), text_color=C["dim"], width=130, anchor="e")
            step_lbl.pack(side="left", padx=(0, 6))

            status_lbl = ctk.CTkLabel(
                row, text="⏳ Chờ", width=80, height=22, corner_radius=4,
                fg_color="#2a2a2e", font=("Consolas", 9, "bold"), text_color="#a0a0a0"
            )
            status_lbl.pack(side="left", padx=(0, 6))

            play_btn = ctk.CTkButton(
                row, text="▶ Mở", width=48, height=22, corner_radius=4,
                fg_color="#182c28", hover_color="#224843", text_color=C["accent"],
                font=("Arial", 9, "bold"), state="disabled"
            )
            play_btn.pack(side="left", padx=(0, 4))

            del_btn = ctk.CTkButton(
                row, text="✕", width=24, height=22, corner_radius=4,
                fg_color="transparent", hover_color=C["card"], text_color=C["muted"],
                command=lambda i=item: self._batch_delete_single(i)
            )
            del_btn.pack(side="left", padx=(0, 6))

            self._batch_row_widgets[item.index] = {
                "status_lbl": status_lbl,
                "step_lbl": step_lbl,
                "play_btn": play_btn,
                "del_btn": del_btn,
            }

    def _batch_delete_single(self, target_item: BatchItem):
        if self._batch_is_running:
            messagebox.showwarning("Đang chạy", "Không thể xóa video khi batch đang chạy!")
            return
        if target_item in self._batch_items:
            self._batch_items.remove(target_item)
            self._batch_queue = [it.video_path for it in self._batch_items]
            self._batch_refresh_ui_list()

    def _batch_start(self):
        if not self._batch_items:
            messagebox.showwarning("Hàng đợi trống", "Vui lòng thêm ít nhất 1 video vào hàng đợi trước khi chạy!"); return
        if self._batch_is_running:
            return

        mode_str = self._batch_mode_combo.get()
        if "Full Pipeline" in mode_str:
            mode = BatchMode.FULL_PIPELINE
        elif "Anti-Copyright" in mode_str:
            mode = BatchMode.ANTI_COPYRIGHT
        else:
            mode = BatchMode.SUB_BURNIN

        # Anti-copyright preset
        ac_str = self._batch_anticp_combo.get()
        if "Khuyên dùng" in ac_str:
            ac_opts = AntiCopyrightOptions(enabled=True, hflip=True, zoom_pct=3.0, speed=1.03, color_shift=True)
        elif "Siêu lách" in ac_str:
            ac_opts = AntiCopyrightOptions(enabled=True, hflip=True, zoom_pct=5.0, speed=1.05, color_shift=True, noise_overlay=True, pitch_shift_pct=2.0)
        else:
            ac_opts = AntiCopyrightOptions(enabled=False)

        # Subtitle style
        sub_preset = self._batch_sub_combo.get()
        base_style = SubtitleStyle(
            font_name=self.cfg.get("font_name", "Cordelia"),
            font_size=int(self.cfg.get("font_size", "28")),
            margin_v=int(self.cfg.get("margin_v", "80")),
        )
        sub_style = apply_preset_to_style(sub_preset, base_style)

        # Voice
        raw_v = self._batch_voice_combo.get().split()[0]

        # Pipeline config base
        pl_base = PipelineConfig(
            video_path="",
            whisper_model=self.cfg.get("whisper_model", "base"),
            lang_label=self.cfg.get("source_lang", "Trung Quốc (zh-CN)"),
            engine=self.cfg.get("translate_engine", "gemini"),
            gemini_key=self.cfg.get("gemini_key", ""),
            gemini_model=self.cfg.get("gemini_model", "gemini-2.0-flash"),
            tts_engine=self.cfg.get("tts_engine", "edge"),
            voice_id=raw_v,
            voice_speed=self.cfg.get("voice_speed", "+0%"),
            style=sub_style,
            anti_copyright=ac_opts,
            bgm=self._get_bgm_options(),
        )

        out_d = self._batch_outdir.get().strip()

        runner = BatchRunner(
            mode=mode,
            items=self._batch_items,
            output_dir=out_d,
            pipeline_cfg_base=pl_base,
            anti_cp_opts=ac_opts,
            subtitle_style=sub_style,
            bgm_opts=self._get_bgm_options(),
            ffmpeg_path=self.cfg.get("ffmpeg_path", "ffmpeg"),
            ffprobe_path=self.cfg.get("ffprobe_path", "ffprobe"),
        )
        self._batch_runner = runner
        self._batch_is_running = True

        runner.on_log = self._batch_log
        runner.on_item_update = lambda it: self.after(0, lambda it=it: self._batch_on_item_update(it))
        runner.on_overall_progress = lambda p, eta: self.after(0, lambda p=p, eta=eta: self._batch_on_overall_progress(p, eta))
        runner.on_complete = lambda s: self.after(0, lambda s=s: self._batch_on_complete(s))

        self._batch_start_btn.configure(state="disabled", text="⏳ ĐANG CHẠY BATCH...")
        self._batch_stop_btn.configure(state="normal")
        self._batch_overall_prog.set(0)

        runner.start_async()

    def _batch_stop(self):
        if self._batch_runner and self._batch_is_running:
            self._batch_runner.cancel()
            self._batch_log("⏸ Đã yêu cầu dừng Batch... Đang đợi tiến trình hiện tại dừng an toàn.")
            self._batch_stop_btn.configure(state="disabled", text="ĐANG DỪNG...")

    def _batch_on_item_update(self, item: BatchItem):
        w = self._batch_row_widgets.get(item.index)
        if not w:
            return
        status_lbl = w["status_lbl"]
        step_lbl = w["step_lbl"]
        play_btn = w["play_btn"]

        step_lbl.configure(text=f"[{item.step_name}]")

        if item.status == "pending":
            status_lbl.configure(text="⏳ Chờ", fg_color="#2a2a2e", text_color="#a0a0a0")
        elif item.status == "running":
            pct = int(item.progress * 100)
            status_lbl.configure(text=f"🔄 {pct}%", fg_color="#182c28", text_color=C["accent"])
        elif item.status == "done":
            status_lbl.configure(text="✅ Xong", fg_color="#122c1e", text_color="#10b981")
            play_btn.configure(
                state="normal",
                command=lambda p=item.output_path: os.startfile(p) if sys.platform == "win32" and os.path.isfile(p) else None
            )
        elif item.status == "error":
            status_lbl.configure(text="❌ Lỗi", fg_color="#361818", text_color="#ef4444")
        elif item.status == "cancelled":
            status_lbl.configure(text="⏸ Đã huỷ", fg_color="#362912", text_color="#f59e0b")

    def _batch_on_overall_progress(self, pct: float, eta: str):
        self._batch_overall_prog.set(pct)
        done_cnt = sum(1 for it in self._batch_items if it.status == "done")
        total = len(self._batch_items)
        pct_int = int(pct * 100)
        self._batch_stat_lbl.configure(
            text=f"📊 Tiến độ: {done_cnt}/{total} ({pct_int}%) • Ước tính: {eta}"
        )

    def _batch_on_complete(self, summary: BatchSummary):
        self._batch_is_running = False
        self._batch_start_btn.configure(state="normal", text="🚀 BẮT ĐẦU CHẠY HÀNG LOẠT")
        self._batch_stop_btn.configure(state="disabled", text="■ DỪNG LẠI")
        self._batch_overall_prog.set(1.0)
        self._batch_stat_lbl.configure(
            text=f"🏁 Xong: {summary.completed}/{summary.total} ✅ • Lỗi: {summary.failed} ❌ • {summary.total_time_s:.0f}s"
        )
        msg = (
            f"🎉 Hoàn thành xử lý hàng loạt!\n\n"
            f"• Tổng số video:   {summary.total}\n"
            f"• Thành công:      {summary.completed} ✅\n"
            f"• Thất bại:        {summary.failed} ❌\n"
            f"• Thời gian chạy:  {summary.total_time_s:.1f} giây\n\n"
            f"Bạn có muốn mở thư mục chứa video kết quả ngay bây giờ?"
        )
        if messagebox.askyesno("Batch hoàn tất", msg):
            self._batch_open_outdir()

    # Tương thích với các gọi cũ
    def _batch_add(self):
        self._batch_add_files()

    def _batch_remove(self):
        self._batch_remove_last()

    def _batch_clear(self):
        self._batch_clear_all()

    def _batch_run(self):
        self._batch_start()

    def _build_pipeline(self, video_path):
        # Đọc style/logo/nền/mix từ widget tab Pipeline nếu đã build, nếu chưa thì fallback cfg mặc định
        if hasattr(self, "_pl_align"):
            align_raw = self._pl_align.get().split("·")[0].strip()
            try: align = int(align_raw)
            except ValueError: align = 2
            try: fsize = int(self._pl_size_var.get())
            except ValueError: fsize = 28
            try: mv = int(self._pl_margin.get())
            except ValueError: mv = 80
            try: shadow = int(self._pl_shadow.get() or 2)
            except ValueError: shadow = 2
            style = SubtitleStyle(
                font_name=self._pl_font.get(), font_size=fsize, bold=bool(self._pl_bold.get()),
                primary_color=hex_to_ass(self._pl_pc.get()), outline_color=hex_to_ass(self._pl_oc.get()),
                shadow=shadow, alignment=align, margin_v=mv,
                # Karaoke chưa có widget riêng ở tab Pipeline — dùng chung cấu hình
                # đã bật ở Bước 4 (giống cách watermark/text overlay dùng chung).
                karaoke=bool(self._s4_karaoke.get()) if hasattr(self, "_s4_karaoke") else False,
                karaoke_color=hex_to_ass(self._s4_karaoke_color.get()) if hasattr(self, "_s4_karaoke_color") else "&H0000D7FF",
            )
            logo_scale = round(self._pl_logo_sl.get(), 2)
            logo_pos   = self._pl_logo_pos.get()
            bg_color   = self._pl_bg.get().lstrip("#") or "3a3a3a"
            mix_ratio  = self._pl_mix.get()
            keep_orig  = bool(self._pl_keep.get())
        else:
            style = SubtitleStyle(font_name=self.cfg.get("font_name","Cordelia"), font_size=int(self.cfg.get("font_size",28)), bold=self.cfg.get("bold",True), primary_color=self.cfg.get("primary_color","&H00FFFFFF"), outline_color=self.cfg.get("outline_color","&H00000000"), shadow=int(self.cfg.get("shadow",2)), alignment=int(self.cfg.get("alignment",2)), margin_v=int(self.cfg.get("margin_v",80)))
            logo_scale = float(self.cfg.get("logo_scale","0.25"))
            logo_pos   = self.cfg.get("logo_position","bottom")
            bg_color   = self.cfg.get("bg_color","3a3a3a")
            mix_ratio  = float(self.cfg.get("mix_ratio","0.4"))
            keep_orig  = self.cfg.get("keep_orig_audio",True)
        to_style, to_items = self._get_text_overlay_options()
        whisper_prompt = self._pl_prompt.get("1.0","end").strip() if hasattr(self,"_pl_prompt") else ""
        self.cfg["whisper_prompt"] = whisper_prompt
        try:
            save_config(self.cfg)
        except Exception:
            pass
        cfg = PipelineConfig(
            video_path=video_path, output_dir=self.cfg.get("output_dir",""), logo=LogoOptions(path=self._pl_logo_path.get(), scale=logo_scale, position=logo_pos), watermark=self._get_watermark_options(), text_overlay_style=to_style, text_overlays=to_items, whisper_model=self._pl_model.get(), whisper_prompt=whisper_prompt, lang_label=self._pl_lang.get(), capitalize=bool(self._pl_caps.get()), engine=self._pl_engine_map.get(self._pl_engine_var.get(),"gemini") if hasattr(self,"_pl_engine_map") else "gemini", gemini_key=self._pl_gkey.get().strip(), ms_key=self._pl_gkey.get().strip(), ms_region=self._pl_az_region.get() if hasattr(self,"_pl_az_region") else "eastasia", deepseek_key=self._pl_gkey.get().strip(), zipu_key=self._pl_gkey.get().strip(), gemini_model=self._pl_gmodel.get(), tts_engine=self._pl_tts_engine.get() if hasattr(self,"_pl_tts_engine") else "edge", voice_id=(self._pl_omni_voice_value() if (hasattr(self,"_pl_tts_engine") and self._pl_tts_engine.get()=="omnivoice") else self._pl_voice.get()), omni_voice=self._pl_omni_voice_value(), omni_url=(self.cfg.get("omnivoice_url") or ""), omni_api_key=self.cfg.get("omnivoice_api_key",""), voice_speed=self._pl_speed.get(), tts_api_key=self._pl_tts_key.get().strip() if hasattr(self,"_pl_tts_key") else "", style=style, keep_orig=keep_orig, mix_ratio=mix_ratio, crf=int(self.cfg.get("crf",22)), preset=self.cfg.get("video_preset","fast"), bg_color=bg_color, ffmpeg=self.cfg.get("ffmpeg_path","ffmpeg"), ffprobe=self.cfg.get("ffprobe_path","ffprobe"),
            keep_resolution=bool(self._pl_keep_res.get() if hasattr(self, "_pl_keep_res") else False)
        )
        p = Pipeline(cfg)
        p.on_log      = self._pl_log
        p.on_step     = self._pl_on_step
        p.on_progress = self._pl_on_progress
        p.on_done     = self._pl_on_done
        self._pipeline = p
        return p

    def _pl_start(self):
        if not self._pl_video.get():
            messagebox.showwarning("Thiếu","Chọn video!"); return
        for lbl in self._pl_step_lbls:
            lbl.configure(text=f"○  {lbl.cget('text').split('·')[1] if '·' in lbl.cget('text') else ''}", text_color=C["muted"])
        self._pl_bar.set(0); self._pl_pct.configure(text="0%")
        self._pl_btn_start.configure(state="disabled",text="⏳ ĐANG XỬ LÝ…")
        self._pl_btn_cancel.configure(state="normal")
        self._build_pipeline(self._pl_video.get()).run_async()

    def _pl_on_engine_change(self, value=""):
        info_map = {
            "Gemini AI (Google)":     "Key: Google AI Studio (aistudio.google.com)",
            "Microsoft Translator":   "Key: Azure Portal + Region ben duoi",
            "DeepSeek AI":            "Key: platform.deepseek.com",
            "M2M100 (Offline)":       "Khong can key. Lan dau tai ~500MB.",
            "Zipu AI":                "Key: zipu.ai",
            "Google Translate (mien phi)": "Khong can key.",
        }
        if hasattr(self, "_pl_engine_info"):
            self._pl_engine_info.configure(text=info_map.get(self._pl_engine_var.get(),""))

    def _pl_on_tts_change(self, value=""):
        info_map = {
            "edge":       "Mien phi. Khong can key.",
            "azure":      "Can Azure key. Region: eastasia",
            "elevenlabs": "Can API Key. Nhap voice_id vao o Giong.",
            "vbee":       "Can App-Id + Token (studio.vbee.vn/apps). Cau hinh o Buoc 3.",
            "vits":       "Offline. Nhap duong dan .pth vao o Giong.",
            "piper":      "Offline. Nhap duong dan piper.exe (hoac de trong neu trong PATH). O 'Voice': nhap .onnx path.",
            "vieneu":     "Offline. De trong = giong mac dinh, hoac nhap duong dan audio mau vao 'TTS API Key' de clone.",
            "omnivoice":  "Nhap URL OmniVoice server (vd: http://localhost:8090). De trong = cong mac dinh.",
        }
        if hasattr(self, "_pl_tts_info"):
            self._pl_tts_info.configure(text=info_map.get(value,""))

        voices = VOICES_PER_ENGINE.get(value, ["(Xem docs)"])
        if hasattr(self, "_pl_voice"):
            self._pl_voice.configure(values=voices)
            self._pl_voice.configure(state="normal")
            cur = self._pl_voice.get()
            if cur not in voices:
                self._pl_voice.set(voices[0])

        # OmniVoice: lấy danh sách giọng thật từ server (nền) như Bước 3
        if value == "omnivoice":
            url = (self.cfg.get("omnivoice_url") or DEFAULT_OMNIVOICE_URL).strip()
            key = self.cfg.get("omnivoice_api_key", "")
            def _load():
                try:
                    from engines.omnivoice_engine import list_omnivoice_voices
                    vs = list_omnivoice_voices(url, key)
                except Exception:
                    vs = None
                if not vs:
                    return
                def _upd():
                    if hasattr(self, "_pl_voice") and self._pl_tts_engine.get() == "omnivoice":
                        self._pl_voice.configure(values=vs)
                        if self._pl_voice.get() not in vs:
                            self._pl_voice.set(vs[0])
                self.after(0, _upd)
            threading.Thread(target=_load, daemon=True).start()

    def _pl_omni_voice_value(self):
        """Giọng gửi cho OmniVoice từ tab Pipeline ('' = auto voice)."""
        v = self._pl_voice.get().strip() if hasattr(self, "_pl_voice") else ""
        if v.startswith("(") or v == OMNIVOICE_AUTO_VOICE_LABEL:
            return ""
        return v

    def _pl_cancel(self):
        if self._pipeline: self._pipeline.cancel()

    def _pl_on_step(self, idx, name):
        def _u():
            labels = ["1·STT","2·Gemini","3·Voice","4·Render 9:16"]
            for i,l in enumerate(self._pl_step_lbls):
                if i < idx:   l.configure(text=f"✅  {labels[i]}", text_color=C["green"])
                elif i == idx: l.configure(text=f"⟳  {labels[i]}", text_color=C["amber"])
                else:          l.configure(text=f"○  {labels[i]}", text_color=C["muted"])
        self.after(0,_u)

    def _pl_on_progress(self, p):
        self.after(0, lambda: (self._pl_bar.set(p), self._pl_pct.configure(text=f"{p:.0%}")))

    def _pl_on_done(self, result):
        def _u():
            self._pl_btn_start.configure(state="normal",text="🚀  BẮT ĐẦU  (4 bước tự động)")
            self._pl_btn_cancel.configure(state="disabled")
            if result.success:
                labels = ["1·STT","2·Gemini","3·Voice","4·Render 9:16"]
                for l,n in zip(self._pl_step_lbls,labels):
                    l.configure(text=f"✅  {n}",text_color=C["green"])
                messagebox.showinfo("🎉 Hoàn tất!",f"→ {result.output_path}")
            else:
                messagebox.showerror("Lỗi",result.error)
        self.after(0,_u)

    def _get_watermark_options(self) -> TextWatermarkOptions:
        """Đọc cấu hình Watermark chữ từ panel ở Bước 4 (dùng chung cho mọi nơi gọi render:
        Bước 4, Ảnh→Video, Pipeline...) — panel này luôn được build trước các tab khác."""
        if not hasattr(self, "_s4_wm_text"):
            return TextWatermarkOptions()
        text = self._s4_wm_text.get().strip()
        if not text:
            return TextWatermarkOptions()
        try:
            size = int(self._s4_wm_size.get().strip() or "24")
        except ValueError:
            size = 24
        return TextWatermarkOptions(
            text=text,
            font_path=self._s4_wm_font.get().strip(),
            font_size=size,
            color=self._s4_wm_color.get().strip() or "FFFFFF",
            opacity=float(self._s4_wm_opacity.get()),
            position=self._s4_wm_pos.get() or "bottom-right",
            box=bool(self._s4_wm_box.get()),
        )

    def _get_text_overlay_options(self) -> tuple[TextOverlayStyle, list]:
        """Đọc cấu hình Chữ overlay đa dòng từ panel Bước 4 (dùng chung cho mọi nơi
        gọi render: Bước 4, Pipeline...) — giống hệt cách _get_watermark_options() hoạt động."""
        if not hasattr(self, "_s4_to_font") or not self._s4_text_overlays:
            return TextOverlayStyle(), []
        try:
            size = int(self._s4_to_size.get().strip() or "32")
        except ValueError:
            size = 32
        try:
            fade_in = float(self._s4_to_fadein.get().strip() or "0.3")
        except ValueError:
            fade_in = 0.3
        try:
            fade_out = float(self._s4_to_fadeout.get().strip() or "0.3")
        except ValueError:
            fade_out = 0.3
        style = TextOverlayStyle(
            font_path=self._s4_to_font.get().strip(),
            font_size=size,
            color=self._s4_to_color.get().strip() or "FFFFFF",
            opacity=float(self._s4_to_opacity.get()),
            box=bool(self._s4_to_box.get()),
            fade_in_sec=fade_in, fade_out_sec=fade_out,
            pos_x_pct=float(self._s4_to_x.get()), pos_y_pct=float(self._s4_to_y.get()),
        )
        items = [
            TextOverlayItem(text=it["text"], start=it["start"], end=it["end"])
            for it in self._s4_text_overlays
        ]
        return style, items

    def _s4_anticp_toggle(self):
        """Bật/tắt hiển thị chi tiết các bộ lọc lách bản quyền."""
        if not hasattr(self, "_s4_anticp_body"):
            return
        if self._s4_anticp_enabled.get():
            self._s4_anticp_body.pack(fill="x", pady=(0, 4))
        else:
            self._s4_anticp_body.pack_forget()
        try:
            self._tl_redraw_canvas()
        except Exception:
            pass

    def _s4_anticp_apply_preset(self, mode: str):
        """Áp dụng cấu hình lách bản quyền nhanh 1-click."""
        if not hasattr(self, "_s4_anticp_enabled"):
            return
        if mode == "safe":
            self._s4_anticp_enabled.select()
            self._s4_anticp_hflip.select()
            self._s4_anticp_color.select()
            self._s4_anticp_noise.deselect()
            self._s4_anticp_zoom_sl.set(3.0)
            self._s4_anticp_zoom_lbl.configure(text="3.0%")
            self._s4_anticp_speed_sl.set(1.03)
            self._s4_anticp_speed_lbl.configure(text="1.03x")
            self._s4_anticp_pitch_sl.set(0.0)
            self._s4_anticp_pitch_lbl.configure(text="+0.0%")
            self._s4_log("🛡️ Đã áp dụng preset Lách bản quyền: Khuyên dùng (Lật + Zoom 3% + 1.03x + Lệch màu).")
        elif mode == "super":
            self._s4_anticp_enabled.select()
            self._s4_anticp_hflip.select()
            self._s4_anticp_color.select()
            self._s4_anticp_noise.select()
            self._s4_anticp_zoom_sl.set(5.0)
            self._s4_anticp_zoom_lbl.configure(text="5.0%")
            self._s4_anticp_speed_sl.set(1.05)
            self._s4_anticp_speed_lbl.configure(text="1.05x")
            self._s4_anticp_pitch_sl.set(2.0)
            self._s4_anticp_pitch_lbl.configure(text="+2.0%")
            self._s4_log("⚡ Đã áp dụng preset Lách bản quyền: Siêu lách (Lật + Zoom 5% + 1.05x + Màu + Nhiễu + Pitch +2%).")
        elif mode == "reset":
            self._s4_anticp_enabled.deselect()
            self._s4_anticp_hflip.deselect()
            self._s4_anticp_color.deselect()
            self._s4_anticp_noise.deselect()
            self._s4_anticp_zoom_sl.set(0.0)
            self._s4_anticp_zoom_lbl.configure(text="0.0%")
            self._s4_anticp_speed_sl.set(1.0)
            self._s4_anticp_speed_lbl.configure(text="1.00x")
            self._s4_anticp_pitch_sl.set(0.0)
            self._s4_anticp_pitch_lbl.configure(text="+0.0%")
            self._s4_log("🔄 Đã tắt và reset bộ lọc Lách bản quyền về mặc định.")
        self._s4_anticp_toggle()

    def _get_anti_copyright_options(self) -> AntiCopyrightOptions:
        """Đọc cấu hình Anti-Copyright từ panel Bước 4 để truyền vào RenderOptions."""
        if not hasattr(self, "_s4_anticp_enabled") or not self._s4_anticp_enabled.get():
            self.cfg["anti_cp_enabled"] = False
            try:
                save_config(self.cfg)
            except Exception:
                pass
            return AntiCopyrightOptions(enabled=False)

        opts = AntiCopyrightOptions(
            enabled=True,
            hflip=bool(self._s4_anticp_hflip.get()),
            zoom_pct=round(float(self._s4_anticp_zoom_sl.get()), 2),
            speed=round(float(self._s4_anticp_speed_sl.get()), 2),
            color_shift=bool(self._s4_anticp_color.get()),
            noise_overlay=bool(self._s4_anticp_noise.get()),
            pitch_shift_pct=round(float(self._s4_anticp_pitch_sl.get()), 1),
        )
        self.cfg.update({
            "anti_cp_enabled": True,
            "anti_cp_hflip": opts.hflip,
            "anti_cp_zoom": opts.zoom_pct,
            "anti_cp_speed": opts.speed,
            "anti_cp_color": opts.color_shift,
            "anti_cp_noise": opts.noise_overlay,
            "anti_cp_pitch": opts.pitch_shift_pct,
        })
        try:
            save_config(self.cfg)
        except Exception:
            pass
        return opts

    def _s4_to_pick_font(self):
        p = filedialog.askopenfilename(filetypes=[("Font", "*.ttf *.otf")], parent=self)
        _focus_after(self)
        if p:
            self._s4_to_font.set(p)
            self._s4_to_font_lbl.configure(text=os.path.basename(p))

    def _s4_to_refresh_list(self):
        """Vẽ lại danh sách dòng chữ đã thêm (mỗi dòng: preview text + thời gian + nút sửa/xoá)."""
        for w in self._s4_to_list_frame.winfo_children():
            w.destroy()
        if not self._s4_text_overlays:
            ctk.CTkLabel(
                self._s4_to_list_frame, text="(Chưa có dòng chữ nào)",
                font=("Arial", 9), text_color=C["dim"]
            ).pack(anchor="w", pady=2)
            return
        for i, item in enumerate(self._s4_text_overlays):
            row = ctk.CTkFrame(self._s4_to_list_frame, fg_color=C["bg"], corner_radius=6)
            row.pack(fill="x", pady=2)
            preview = item["text"].replace("\n", " ")
            if len(preview) > 22:
                preview = preview[:22] + "…"
            ctk.CTkLabel(
                row, text=f"{preview}", font=("Arial", 10), text_color=C["text"], anchor="w"
            ).pack(side="left", fill="x", expand=True, padx=(8, 4), pady=4)
            ctk.CTkLabel(
                row, text=f"{item['start']:.1f}s→{item['end']:.1f}s",
                font=("Consolas", 9), text_color=C["dim"]
            ).pack(side="left", padx=4)
            ctk.CTkButton(
                row, text="✏", width=26, height=22, fg_color=C["border"], hover_color=C["card"],
                command=lambda idx=i: self._s4_to_edit_item(idx)
            ).pack(side="left", padx=(4, 2), pady=4)
            ctk.CTkButton(
                row, text="🗑", width=26, height=22, fg_color=C["border"], hover_color="#a83232",
                command=lambda idx=i: self._s4_to_delete_item(idx)
            ).pack(side="left", padx=(0, 6), pady=4)

    def _s4_to_delete_item(self, idx: int):
        if 0 <= idx < len(self._s4_text_overlays):
            del self._s4_text_overlays[idx]
            self._s4_to_refresh_list()

    def _s4_to_add_item(self):
        self._s4_to_open_dialog(None)

    def _s4_to_edit_item(self, idx: int):
        self._s4_to_open_dialog(idx)

    def _s4_to_open_dialog(self, idx):
        """Popup thêm/sửa 1 dòng chữ overlay. idx=None -> thêm mới, ngược lại sửa item[idx]."""
        is_edit = idx is not None
        existing = self._s4_text_overlays[idx] if is_edit else None

        # Mặc định: bắt đầu từ playhead hiện tại trên Timeline (nếu có), dài 3s
        default_start = 0.0
        if hasattr(self, "_tl_widget"):
            try: default_start = float(self._tl_widget._playhead)
            except Exception: default_start = 0.0

        dlg = ctk.CTkToplevel(self)
        dlg.title("Sửa dòng chữ" if is_edit else "Thêm dòng chữ")
        dlg.geometry("380x300")
        dlg.attributes("-topmost", True)
        dlg.transient(self)

        ctk.CTkLabel(dlg, text="Nội dung:", font=("Arial", 11), text_color=C["muted"]).pack(anchor="w", padx=14, pady=(14, 2))
        txt_box = ctk.CTkTextbox(dlg, height=80, fg_color=C["bg"], border_color=C["border"], border_width=1)
        txt_box.pack(fill="x", padx=14)
        txt_box.insert("1.0", existing["text"] if existing else "")

        trow = ctk.CTkFrame(dlg, fg_color="transparent"); trow.pack(fill="x", padx=14, pady=(12, 4))
        ctk.CTkLabel(trow, text="Bắt đầu (s):", font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(0, 4))
        start_ent = ctk.CTkEntry(trow, width=70, fg_color=C["bg"], border_color=C["border"])
        start_ent.insert(0, f"{existing['start']:.1f}" if existing else f"{default_start:.1f}")
        start_ent.pack(side="left", padx=(0, 16))
        ctk.CTkLabel(trow, text="Kết thúc (s):", font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(0, 4))
        end_ent = ctk.CTkEntry(trow, width=70, fg_color=C["bg"], border_color=C["border"])
        end_ent.insert(0, f"{existing['end']:.1f}" if existing else f"{default_start + 3.0:.1f}")
        end_ent.pack(side="left")

        err_lbl = ctk.CTkLabel(dlg, text="", font=("Arial", 9), text_color="#e05c5c")
        err_lbl.pack(anchor="w", padx=14, pady=(4, 0))

        def _save():
            text = txt_box.get("1.0", "end").strip()
            if not text:
                err_lbl.configure(text="⚠ Nội dung không được để trống."); return
            try:
                st = float(start_ent.get().strip())
                et = float(end_ent.get().strip())
            except ValueError:
                err_lbl.configure(text="⚠ Thời gian phải là số."); return
            if et <= st:
                err_lbl.configure(text="⚠ Kết thúc phải sau bắt đầu."); return
            item = {"text": text, "start": st, "end": et}
            if is_edit:
                self._s4_text_overlays[idx] = item
            else:
                self._s4_text_overlays.append(item)
            self._s4_to_refresh_list()
            dlg.destroy()

        btn_row = ctk.CTkFrame(dlg, fg_color="transparent"); btn_row.pack(fill="x", padx=14, pady=(14, 14))
        ctk.CTkButton(btn_row, text="Huỷ", fg_color=C["border"], hover_color=C["card"],
                      command=dlg.destroy).pack(side="right", padx=(6, 0))
        ctk.CTkButton(btn_row, text="💾 Lưu", fg_color=C["blue"], hover_color=C["blue_h"],
                      command=_save).pack(side="right")
        _focus_after(dlg)

    def _s4_karaoke_toggle(self):
        if bool(self._s4_karaoke.get()):
            self._s4_karaoke_row2.pack(fill="x", padx=10, pady=(0, 3))
        else:
            self._s4_karaoke_row2.pack_forget()

    def _s4_bgbox_toggle(self):
        if bool(self._s4_bgbox.get()):
            self._s4_bgbox_row2.pack(fill="x", padx=10, pady=(0, 6))
        else:
            self._s4_bgbox_row2.pack_forget()
        if hasattr(self, "_tl_render_preview"):
            self._tl_render_preview()

    def _s4_apply_preset(self, preset_name: str):
        preset = CAPCUT_SUBTITLE_PRESETS.get(preset_name)
        if not preset:
            return
        if "primary_color" in preset:
            self._s4_pc.set(preset["primary_color"])
            if hasattr(self, "_s4_pc_btn"):
                self._s4_pc_btn.configure(fg_color=preset["primary_color"])
        if "outline_color" in preset:
            self._s4_oc.set(preset["outline_color"])
            if hasattr(self, "_s4_oc_btn"):
                self._s4_oc_btn.configure(fg_color=preset["outline_color"])
        if "font_size" in preset:
            self._s4_size_var.set(str(preset["font_size"]))
        if "bold" in preset:
            if preset["bold"]:
                self._s4_bold.select()
            else:
                self._s4_bold.deselect()
        if "shadow" in preset:
            self._s4_shadow.delete(0, "end")
            self._s4_shadow.insert(0, str(preset["shadow"]))
        if "bg_box" in preset:
            if preset["bg_box"]:
                self._s4_bgbox.select()
            else:
                self._s4_bgbox.deselect()
            if hasattr(self, "_s4_bgbox_toggle"):
                self._s4_bgbox_toggle()
        if "bg_color" in preset:
            self._s4_bgbox_color.set(preset["bg_color"])
            if hasattr(self, "_s4_bgbox_color_btn"):
                self._s4_bgbox_color_btn.configure(fg_color=preset["bg_color"])
        if "bg_opacity" in preset and hasattr(self, "_s4_bgbox_opacity_sl"):
            self._s4_bgbox_opacity_sl.set(preset["bg_opacity"])
            if hasattr(self, "_s4_bgbox_opacity_lbl"):
                self._s4_bgbox_opacity_lbl.configure(text=f"{preset['bg_opacity']:.0%}")
        if "bg_margin_v" in preset and hasattr(self, "_s4_bgbox_margin"):
            self._s4_bgbox_margin.delete(0, "end")
            self._s4_bgbox_margin.insert(0, str(preset["bg_margin_v"]))
        
        self._s4_log(f"✔ Đã áp dụng mẫu phụ đề CapCut: {preset_name}")
        if hasattr(self, "_tl_render_preview"):
            self._tl_render_preview()

    def _s4_split_short_captions(self):
        srt = self._s4_srt.get().strip()
        if not srt or not os.path.isfile(srt):
            messagebox.showwarning("Chưa có phụ đề", "Vui lòng chọn hoặc nạp file phụ đề SRT trước khi ngắt ngắn dòng.", parent=self)
            return
        try:
            self._s4_log(f"⏳ Đang chia phụ đề thành các câu ngắn (2-4 từ/câu)...")
            new_path, old_cnt, new_cnt = split_srt_to_short_phrases(srt)
            self._s4_srt.set(new_path)
            self._tl_load_srt(new_path)
            self._s4_log(f"✔ Đã ngắt ngắn phụ đề: {old_cnt} dòng ➔ {new_cnt} dòng ngắn! ({os.path.basename(new_path)})")
            messagebox.showinfo("Thành công", f"Đã chia ngắn phụ đề thành công!\nTừ {old_cnt} dòng ➔ {new_cnt} dòng ngắn (2-4 từ/câu).\nĐã lưu: {os.path.basename(new_path)}", parent=self)
        except Exception as e:
            self._s4_log(f"❌ Lỗi chia phụ đề: {e}")
            messagebox.showerror("Lỗi", str(e), parent=self)

    def _s4_add_auto_emojis(self):
        srt = self._s4_srt.get().strip()
        if not srt or not os.path.isfile(srt):
            messagebox.showwarning("Chưa có phụ đề", "Vui lòng chọn hoặc nạp file phụ đề SRT trước khi chèn Emoji.", parent=self)
            return
        try:
            self._s4_log(f"⏳ Đang phân tích ngữ cảnh và tự động chèn Emoji...")
            new_path, count = add_auto_emojis_to_srt(srt)
            self._s4_srt.set(new_path)
            self._tl_load_srt(new_path)
            self._s4_log(f"✔ Đã chèn Emoji thông minh vào {count} dòng phụ đề! ({os.path.basename(new_path)})")
            messagebox.showinfo("Thành công", f"Đã chèn Emoji thành công!\nTổng cộng {count} dòng phụ đề được gắn Emoji phù hợp.\nĐã lưu: {os.path.basename(new_path)}", parent=self)
        except Exception as e:
            self._s4_log(f"❌ Lỗi chèn Emoji: {e}")
            messagebox.showerror("Lỗi", str(e), parent=self)

    def _logo_name(self, p): return os.path.basename(p) if p else "(chưa chọn)"
    def _pick_logo(self, var, label=None):
        p = filedialog.askopenfilename(filetypes=[("PNG","*.png")], parent=self)
        _focus_after(self)
        if p:
            var.set(p)
            if label is not None:
                label.configure(text=self._logo_name(p))
    def _s4_wm_pick_font(self):
        p = filedialog.askopenfilename(filetypes=[("Font", "*.ttf *.otf")], parent=self)
        _focus_after(self)
        if p:
            self._s4_wm_font.set(p)
            self._s4_wm_font_lbl.configure(text=os.path.basename(p))
    def _pick_any_color(self, var, btn):
        color = colorchooser.askcolor(color=var.get())[1]
        if color: var.set(color); btn.configure(fg_color=color)
        self._tl_refresh_preview_if_ready()
    def _adj_img_size(self, delta):
        try: cur = int(self._img_size_var.get())
        except ValueError: cur = 28
        self._img_size_var.set(str(max(8, min(cur + delta, 120))))

    def _img_reset_style_defaults(self):
        """Khôi phục style phụ đề của tab Ảnh → Video về mặc định đang cấu hình ở Bước 4."""
        self._img_font.set(self.cfg.get("font_name", "Cordelia"))
        self._img_size_var.set(str(self.cfg.get("font_size", "28")))
        self._img_margin.delete(0, "end")
        self._img_margin.insert(0, self.cfg.get("margin_v", "80"))
        self._img_align.set("2·Giữa-dưới")
        if self.cfg.get("bold", True):
            self._img_bold.select()
        else:
            self._img_bold.deselect()
        self._img_log("↺ Đã khôi phục style phụ đề về mặc định (Bước 4).")

    def _adj_s4_size(self, delta):
        try: cur = int(self._s4_size_var.get())
        except ValueError: cur = 28
        self._s4_size_var.set(str(max(8, min(cur+delta,120))))
        self._tl_refresh_preview_if_ready()
    def _s4_pick_bg(self):
        raw = self._s4_bg.get().lstrip("#")
        color = colorchooser.askcolor(color=f"#{raw}" if len(raw)==6 else "#3a3a3a")[1]
        if color:
            self._s4_bg.delete(0,"end"); self._s4_bg.insert(0,color.lstrip("#"))
            self._s4_bg_prev.configure(fg_color=color)
        self._tl_refresh_preview_if_ready()

    def _tl_refresh_preview_if_ready(self):
        if hasattr(self, "_tl_render_preview"):
            self._tl_render_preview()

    def _adj_pl_size(self, delta):
        try: cur = int(self._pl_size_var.get())
        except ValueError: cur = 28
        self._pl_size_var.set(str(max(8, min(cur+delta,120))))

    def _pl_pick_bg(self):
        raw = self._pl_bg.get().lstrip("#")
        color = colorchooser.askcolor(color=f"#{raw}" if len(raw)==6 else "#3a3a3a")[1]
        if color:
            self._pl_bg.delete(0,"end"); self._pl_bg.insert(0,color.lstrip("#"))
            self._pl_bg_prev.configure(fg_color=color)

    def _wire_log_box(self, key, box):
        for line in self._log_buffers.get(key, []):
            box.insert('end', line)
        self._log_buffers[key] = []
        box.see('end')

    def _check_gpu_nvenc(self):
        """Kiểm tra FFmpeg hiện tại có hỗ trợ encoder NVENC đã chọn hay không,
        chạy trên thread riêng vì gọi subprocess ra ngoài (tránh treo UI)."""
        ffmpeg = self._cfg_ffmpeg.get() or self.cfg.get("ffmpeg_path", "ffmpeg")
        encoder = self._cfg_gpu_encoder.get()
        self._cfg_gpu_status.configure(text="Đang kiểm tra...", text_color=C["muted"])

        def _run():
            ok = check_nvenc_available(ffmpeg, encoder)
            def _update():
                if ok:
                    self._cfg_gpu_status.configure(
                        text=f"✅ {encoder} khả dụng — GPU render sẵn sàng.",
                        text_color=C["green"],
                    )
                else:
                    self._cfg_gpu_status.configure(
                        text=f"❌ Không tìm thấy {encoder} trong FFmpeg (thiếu driver NVIDIA "
                             f"hoặc bản FFmpeg không hỗ trợ). Render sẽ tự động dùng CPU.",
                        text_color=C["red"],
                    )
            self.after(0, _update)

        threading.Thread(target=_run, daemon=True).start()

    def _save_config(self):
        self.cfg["ffmpeg_path"]  = self._cfg_ffmpeg.get()
        self.cfg["ffprobe_path"] = self._cfg_ffprobe.get()
        self.cfg["output_dir"]   = self._cfg_outdir.get()
        self.cfg["crf"]          = self._cfg_crf.get()
        self.cfg["video_preset"] = self._cfg_preset.get()
        self.cfg["use_gpu"]      = bool(self._cfg_use_gpu.get())
        self.cfg["gpu_encoder"]  = self._cfg_gpu_encoder.get()
        save_config(self.cfg)

        ads_cfg = load_ads_config()
        was_enabled = ads_cfg.get("enabled", True)
        now_enabled = bool(self._cfg_ads_enabled.get())
        ads_cfg["enabled"] = now_enabled
        save_ads_config(ads_cfg)

        if was_enabled != now_enabled:
            messagebox.showinfo("Config","✅ Đã lưu! (Khởi động lại app để áp dụng thay đổi banner)")
        else:
            messagebox.showinfo("Config","✅ Đã lưu!")

    def _build_models_tab(self):
        tab = self._page("🗂️ Models")
        ctk.CTkLabel(
            tab,
            text="Quản lý model OFFLINE — Whisper (STT) · Demucs (tách vocal) · Piper TTS · VieNeu-TTS · OmniVoice. Tải 1 lần, dùng mãi.",
            font=("Arial", 12), text_color=C["muted"]
        ).pack(anchor="w", padx=12, pady=(10, 2))

        def _build_section(parent, title, items, start_row):
            ctk.CTkLabel(parent, text=title, font=("Courier New", 11, "bold"), text_color=C["accent"]).grid(row=start_row, column=0, columnspan=5, padx=10, pady=(12,4), sticky="w")
            next_row = start_row + 1

            for item in items:
                name   = item["name"]
                size   = item["size"]
                try:
                    cached = item["cached_fn"]()
                except Exception:
                    cached = False   # lỗi bất kỳ (chưa cài, permission...) → "Chưa tải"
                s_text = "OK (offline)" if cached else "Chua tai"
                s_col  = C["green"]     if cached else C["amber"]

                ctk.CTkLabel(parent, text=name, font=("Consolas", 11, "bold"), width=180, anchor="w").grid(row=next_row, column=0, padx=10, pady=5, sticky="w")
                ctk.CTkLabel(parent, text=size, font=("Consolas", 10), text_color=C["muted"], width=80).grid(row=next_row, column=1, padx=4, sticky="w")
                lbl = ctk.CTkLabel(parent, text=s_text, font=("Arial",11), text_color=s_col, width=120)
                lbl.grid(row=next_row, column=2, padx=4, sticky="w")

                prog = ctk.CTkProgressBar(parent, width=100, height=6, progress_color=C["blue"])

                def _mk_dl(dl_fn=item["dl_fn"], n=name, lbl_=lbl, prog_=prog, row_=next_row):
                    def _go():
                        lbl_.configure(text="Dang tai...", text_color=C["amber"])
                        prog_.configure(mode="indeterminate")
                        prog_.grid(row=row_+1, column=0, columnspan=5, padx=12, pady=(0,4), sticky="ew")
                        prog_.start()
                        def _run():
                            try:
                                dl_fn(self._m_log)
                                def _ok():
                                    try:
                                        lbl_.configure(text="OK (offline)", text_color=C["green"])
                                        prog_.stop(); prog_.grid_remove()
                                        self._m_log(n + " da san sang (offline).")
                                    except Exception:
                                        pass  # widget bi destroy (Lam moi)
                                self.after(0, _ok)
                            except Exception as e:
                                import traceback
                                full = traceback.format_exc()
                                def _err(err=str(e), tb=full):
                                    try:
                                        lbl_.configure(text="Loi", text_color=C["red"])
                                        prog_.stop(); prog_.grid_remove()
                                        self._m_log("LOI " + n + ": " + err)
                                        self._m_log(tb)
                                    except Exception:
                                        pass  # widget bi destroy
                                self.after(0, _err)
                        threading.Thread(target=_run, daemon=True).start()
                    return _go

                def _mk_del(del_fn=item["del_fn"], n=name, lbl_=lbl):
                    def _go():
                        if messagebox.askyesno("Xóa", "Xóa cache " + n + "?"):
                            del_fn()
                            lbl_.configure(text="Chua tai", text_color=C["amber"])
                            self._m_log("Da xoa: " + n)
                    return _go

                if not cached:
                    ctk.CTkButton(parent, text="Tai ve", width=80, height=26, fg_color=C["blue"], hover_color=C["blue_h"], command=_mk_dl()).grid(row=next_row, column=3, padx=4)
                    ctk.CTkLabel(parent, text="—", text_color=C["dim"], width=70).grid(row=next_row, column=4, padx=4)
                else:
                    ctk.CTkLabel(parent, text="—", text_color=C["dim"], width=80).grid(row=next_row, column=3, padx=4)
                    ctk.CTkButton(parent, text="Xoa", width=80, height=26, fg_color=C["red"], hover_color=C["red_h"], command=_mk_del()).grid(row=next_row, column=4, padx=4)
                next_row += 2
            return next_row

        scroll = ctk.CTkScrollableFrame(tab, fg_color=C["card"], corner_radius=8, height=500)
        scroll.pack(fill="both", expand=True, padx=12, pady=4)
        scroll.columnconfigure((0,1,2,3,4), weight=1)

        def refresh_all():
            for w in scroll.winfo_children():
                w.destroy()
            for col, txt in enumerate(["Model", "Kich thuoc", "Trang thai", "Tai ve", "Xoa"]):
                ctk.CTkLabel(scroll, text=txt, font=("Courier New",10,"bold"), text_color=C["accent"]).grid(row=0, column=col, padx=10, pady=6, sticky="w")

            whisper_items = []
            for name in list(_MODEL_REPO.keys()):
                n = name
                whisper_items.append({
                    "name":      "Whisper " + name,
                    "size":      _get_model_size_mb(name),
                    "cached_fn": lambda n=n: _is_model_cached(n),
                    "dl_fn":     lambda log, n=n: load_whisper_model(n, log_fn=log),
                    "del_fn":    lambda n=n: delete_model_cache(n),
                })
            next_r = _build_section(scroll, "WHISPER STT", whisper_items, 1)

            # ── Demucs tách vocal ───────────────────────────────────────────
            demucs_items = []
            _DEMUCS_SIG = {
                "htdemucs":    "htdemucs-",
                "htdemucs_ft": "htdemucs_ft-",
                "mdx_extra":   "mdx_extra-",
            }
            def _torch_cache() -> str:
                return os.path.join(os.path.expanduser("~"), ".cache", "torch", "hub", "checkpoints")

            for mname, msize in [("htdemucs", "~320 MB"), ("htdemucs_ft", "~360 MB"), ("mdx_extra", "~400 MB")]:
                def _demucs_cached(m=mname):
                    """Kiểm tra file model trong torch cache — KHÔNG import/download."""
                    try:
                        cache = _torch_cache()
                        if not os.path.isdir(cache):
                            return False
                        prefix = _DEMUCS_SIG.get(m, m + "-")
                        return any(
                            f.startswith(prefix) and f.endswith(".th")
                            for f in os.listdir(cache)
                        )
                    except Exception:
                        return False  # Bất kỳ lỗi nào → coi như chưa có

                def _demucs_dl(log, m=mname):
                    import sys, subprocess
                    py = _get_real_python_exe()
                    if not py:
                        raise RuntimeError(
                            "Không tìm thấy Python thật trên máy để cài Demucs.\n"
                            "Bản .exe đã đóng gói không có sẵn Python interpreter — "
                            "cần cài Python (python.org) rồi thử lại, hoặc cài Demucs "
                            "thủ công trong 1 Python riêng: pip install demucs"
                        )
                    # ── Bước 1: Kiểm tra / cài demucs qua subprocess ─────────
                    check = subprocess.run(
                        [py, "-c", "import demucs; print('ok')"],
                        capture_output=True, text=True
                    )
                    if check.returncode != 0:
                        log("[Demucs] Chưa cài demucs. Đang cài tự động...")
                        log(f"[Demucs] Python: {py}")
                        inst = subprocess.run(
                            [py, "-m", "pip", "install", "demucs"],
                            capture_output=True, text=True
                        )
                        log(inst.stdout[-500:] if inst.stdout else "")
                        if inst.returncode != 0:
                            raise RuntimeError(
                                f"Cài demucs thất bại (code {inst.returncode}).\n"
                                f"Lỗi: {inst.stderr[-300:]}\n\n"
                                f"Thử chạy thủ công trong CMD:\n"
                                f'  "{py}" -m pip install demucs'
                            )
                        log("[Demucs] ✅ Đã cài demucs.")

                    # ── Bước 2: Tải model qua subprocess (tránh import torchaudio trong-process) ─
                    log(f"[Demucs] Đang tải model {m} ({msize}), vui lòng chờ...")
                    script = (
                        f"from demucs.pretrained import get_model; "
                        f"get_model({m!r}); "
                        f"print('[Demucs] OK')"
                    )
                    result = subprocess.run(
                        [py, "-c", script],
                        capture_output=True, text=True, timeout=600
                    )
                    out = (result.stdout + result.stderr).strip()
                    if out:
                        log(out[-800:])
                    if result.returncode != 0:
                        raise RuntimeError(
                            f"Tải model {m} thất bại (code {result.returncode}).\n"
                            f"{result.stderr[-500:]}"
                        )
                    log(f"[Demucs] ✅ {m} đã sẵn sàng.")

                def _demucs_del(m=mname):
                    try:
                        cache = _torch_cache()
                        prefix = _DEMUCS_SIG.get(m, m + "-")
                        for fname in os.listdir(cache):
                            if fname.startswith(prefix) and fname.endswith(".th"):
                                os.remove(os.path.join(cache, fname))
                    except Exception:
                        pass

                demucs_items.append({
                    "name": mname, "size": msize,
                    "cached_fn": _demucs_cached,
                    "dl_fn":     _demucs_dl,
                    "del_fn":    _demucs_del,
                })
            _build_section(scroll, "DEMUCS TACH VOCAL (OFFLINE)", demucs_items, next_r)

            # ── Piper TTS — model .onnx ────────────────────────────────────────
            _PIPER_DIR = os.path.join(os.path.expanduser("~"), ".local", "share", "piper-voices")
            piper_items = []
            for mname, msize in PIPER_VI_MODELS.items():
                def _piper_cached(m=mname):
                    try:
                        onnx = os.path.join(_PIPER_DIR, m + ".onnx")
                        return os.path.isfile(onnx)
                    except Exception:
                        return False

                def _piper_dl(log, m=mname, sz=msize):
                    import urllib.request
                    os.makedirs(_PIPER_DIR, exist_ok=True)
                    base_url = "https://huggingface.co/rhasspy/piper-voices/resolve/main/vi/vi_VN"
                    for ext in (".onnx", ".onnx.json"):
                        fname = m + ext
                        dest  = os.path.join(_PIPER_DIR, fname)
                        url   = f"{base_url}/{m.split('vi_VN-')[1].replace('-', '/') if 'vi_VN-' in m else m}/{fname}"
                        # Thử URL chuẩn HuggingFace trước
                        alt_url = f"https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/vi/vi_VN/{fname}"
                        for try_url in (url, alt_url):
                            try:
                                log(f"[Piper] Đang tải {fname} ({sz}) ...")
                                log(f"  URL: {try_url}")
                                urllib.request.urlretrieve(try_url, dest)
                                log(f"[Piper] ✅ {fname}")
                                break
                            except Exception as e:
                                log(f"[Piper] ⚠ {try_url}: {e}")
                        if not os.path.isfile(dest):
                            raise RuntimeError(
                                f"Không tải được {fname}.\n"
                                f"Tải thủ công tại:\n"
                                f"  https://huggingface.co/rhasspy/piper-voices/tree/main/vi/vi_VN\n"
                                f"Lưu vào: {_PIPER_DIR}"
                            )

                def _piper_del(m=mname):
                    for ext in (".onnx", ".onnx.json"):
                        p = os.path.join(_PIPER_DIR, m + ext)
                        try:
                            if os.path.isfile(p): os.remove(p)
                        except Exception:
                            pass

                piper_items.append({
                    "name": "Piper " + mname, "size": msize,
                    "cached_fn": _piper_cached,
                    "dl_fn":     _piper_dl,
                    "del_fn":    _piper_del,
                })

            next_r2 = _build_section(scroll, "PIPER TTS — MODEL OFFLINE (.onnx)", piper_items, next_r + 2)

            # ── OmniVoice — k2-fsa/OmniVoice (pip install omnivoice) ──────────
            # Yêu cầu: transformers>=5.3.0 + huggingface-hub>=1.0
            # Có thể conflict với các package cũ hơn trong môi trường hiện tại
            def _omni_cached():
                try:
                    py = _get_real_python_exe()
                    if not py:
                        return False
                    r = subprocess.run(
                        [py, "-c", "from omnivoice import OmniVoice; print('ok')"],
                        capture_output=True, text=True, timeout=10
                    )
                    return r.returncode == 0
                except Exception:
                    return False

            def _omni_check_conflicts(log) -> list[str]:
                """Kiểm tra các package conflict với omnivoice trước khi cài."""
                conflicts = []
                py = _get_real_python_exe()
                if not py:
                    return conflicts
                checks = [
                    ("transformers", "5.3.0",       ">="),
                    ("huggingface-hub", "1.0.0",    ">="),
                ]
                for pkg, req_ver, op in checks:
                    try:
                        r = subprocess.run(
                            [py, "-c",
                             f"import importlib.metadata; print(importlib.metadata.version('{pkg}'))"],
                            capture_output=True, text=True, timeout=5
                        )
                        if r.returncode == 0:
                            installed = r.stdout.strip()
                            from packaging.version import Version
                            inst_v = Version(installed)
                            req_v  = Version(req_ver)
                            if op == ">=" and inst_v < req_v:
                                conflicts.append(
                                    f"{pkg} hiện tại {installed} < yêu cầu {req_ver}"
                                )
                    except Exception:
                        pass
                return conflicts

            def _omni_dl(log):
                log("[OmniVoice] Kiểm tra môi trường...")
                py = _get_real_python_exe()
                if not py:
                    raise RuntimeError(
                        "Không tìm thấy Python thật trên máy để cài OmniVoice.\n"
                        "Bản .exe đã đóng gói không có sẵn Python interpreter — "
                        "cần cài Python (python.org) rồi thử lại, hoặc cài OmniVoice "
                        "thủ công trong 1 Python riêng: pip install omnivoice"
                    )
                # Kiểm tra conflict
                try:
                    from packaging.version import Version
                    conflicts = _omni_check_conflicts(log)
                except ImportError:
                    conflicts = []   # packaging chưa cài → bỏ qua check

                if conflicts:
                    log("[OmniVoice] ⚠ PHÁT HIỆN CONFLICT:")
                    for c in conflicts:
                        log(f"   • {c}")
                    log("")
                    log("[OmniVoice] OmniVoice cần transformers>=5.3.0 + huggingface-hub>=1.0")
                    log("Nếu cài thẳng sẽ break các engine khác (VieNeu...).")
                    log("")
                    log("═══ CÁCH CÀI AN TOÀN (venv riêng) ═══")
                    log("1. Mở CMD tại thư mục dự án:")
                    log("   python -m venv venv_omnivoice")
                    log("   venv_omnivoice\\Scripts\\activate     # Windows")
                    log("2. Cài OmniVoice:")
                    log("   pip install omnivoice")
                    log("3. Tải model (~2 GB, tự động khi chạy lần đầu):")
                    log("   python -c \"from omnivoice import OmniVoice; OmniVoice.from_pretrained('k2-fsa/OmniVoice')\"")
                    log("4. Nhập URL server vào ô Server URL ở Bước 3 → OmniVoice.")
                    log("")
                    log("Hoặc dùng OmniVoice qua Docker (không conflict):")
                    log("  docker pull ghcr.io/k2-fsa/omnivoice:latest")
                    log("  docker run -p 8090:8080 ghcr.io/k2-fsa/omnivoice")
                    raise RuntimeError(
                        "Dừng cài để tránh phá môi trường hiện tại.\n"
                        "Xem hướng dẫn venv trong LOG phía trên."
                    )

                # Không conflict → cài thẳng
                log("[OmniVoice] Môi trường OK. Đang cài: pip install omnivoice ...")
                r = subprocess.run(
                    [py, "-m", "pip", "install", "omnivoice"],
                    capture_output=True, text=True
                )
                if r.stdout:
                    log(r.stdout[-800:])
                if r.returncode != 0:
                    log(r.stderr[-500:] if r.stderr else "")
                    raise RuntimeError(
                        "Cài omnivoice thất bại.\n"
                        "Thử thủ công: pip install omnivoice\n"
                        "Repo: https://github.com/k2-fsa/OmniVoice"
                    )
                log("[OmniVoice] ✅ Đã cài xong! Model ~2 GB tự tải từ HuggingFace lần đầu dùng.")
                log("  Dùng trong Bước 3 → chọn engine OmniVoice.")

            def _omni_del():
                py = _get_real_python_exe()
                if not py:
                    return
                subprocess.run(
                    [py, "-m", "pip", "uninstall", "-y", "omnivoice"],
                    capture_output=True, text=True
                )

            omni_items = [{
                "name": "OmniVoice (k2-fsa)", "size": "~2 GB",
                "cached_fn": _omni_cached,
                "dl_fn":     _omni_dl,
                "del_fn":    _omni_del,
            }]
            next_r4 = _build_section(scroll, "OMNIVOICE TTS — 600+ NGÔN NGỮ (pip install omnivoice)", omni_items, next_r2 + 2)

            # Note conflict warning cho OmniVoice
            ctk.CTkLabel(
                scroll,
                text=(
                    "⚠ OmniVoice cần transformers≥5.3.0 + huggingface-hub≥1.0 — có thể conflict với VieNeu.\n"
                    "   Khuyến nghị: cài trong venv riêng  hoặc dùng Docker. Xem LOG khi nhấn 'Tai ve' để biết chi tiết.\n"
                    "   Nguồn: github.com/k2-fsa/OmniVoice  ·  Model: k2-fsa/OmniVoice (~2 GB VRAM 6GB+)"
                ),
                font=("Consolas", 9), text_color=C["amber"], justify="left", anchor="w"
            ).grid(row=next_r4, column=0, columnspan=5, padx=14, pady=(2, 10), sticky="w")

        refresh_all()

        bf = ctk.CTkFrame(tab, fg_color="transparent")
        bf.pack(fill="x", padx=12, pady=6)
        ctk.CTkButton(bf, text="🔄 Làm mới", fg_color=C["border"], hover_color=C["card"],
                      command=refresh_all).pack(side="left", padx=(0, 6))
        ctk.CTkButton(bf, text="⬇ Whisper tiny+base+small", fg_color=C["blue"], hover_color=C["blue_h"],
                      command=lambda: self._m_preload_whisper(["tiny", "base", "small"])).pack(side="left", padx=(0, 6))
        ctk.CTkButton(bf, text="⬇ Piper vi_VN-vivos-x_low", fg_color=C["purple"], hover_color="#b589ff",
                      command=lambda: self._m_preload_piper("vi_VN-vivos-x_low")).pack(side="left", padx=(0, 6))
        ctk.CTkButton(bf, text="📂 Mở thư mục cache", fg_color=C["border"], hover_color=C["card"],
                      command=self._m_open_cache).pack(side="right")

        ctk.CTkLabel(tab, text="LOG:", font=("Courier New",10,"bold"), text_color=C["dim"]).pack(anchor="w", padx=12)
        self._m_log_box = ctk.CTkTextbox(tab, height=90, font=("Consolas",11), fg_color=C["bg"], text_color=C["text2"])
        self._m_log_box.pack(fill="x", padx=12, pady=(2,8))
        self._m_log(">>> Model Manager san sang.")

    def _m_log(self, msg: str):
        ts = time.strftime("%H:%M:%S")
        line = "[" + ts + "]  " + str(msg) + "\n"
        self.after(0, lambda l=line: (self._m_log_box.insert("end", l), self._m_log_box.see("end")))

    def _m_preload_whisper(self, models: list):
        def _run():
            for name in models:
                if _is_model_cached(name):
                    self._m_log("[Whisper " + name + "] Da co trong cache.")
                else:
                    self._m_log("[Whisper " + name + "] Dang tai...")
                    try:
                        load_whisper_model(name, log_fn=self._m_log)
                        self._m_log("[Whisper " + name + "] Xong!")
                    except Exception as e:
                        self._m_log("[Whisper " + name + "] Loi: " + str(e))
        threading.Thread(target=_run, daemon=True).start()

    def _m_preload_piper(self, model_name: str):
        """Tải nhanh 1 model Piper từ HuggingFace."""
        import urllib.request
        _PIPER_DIR = os.path.join(os.path.expanduser("~"), ".local", "share", "piper-voices")
        def _run():
            try:
                os.makedirs(_PIPER_DIR, exist_ok=True)
                size = PIPER_VI_MODELS.get(model_name, "?")
                self._m_log(f"[Piper] Bắt đầu tải {model_name} ({size})...")
                base = "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/vi/vi_VN"
                for ext in (".onnx", ".onnx.json"):
                    fname = model_name + ext
                    dest  = os.path.join(_PIPER_DIR, fname)
                    url   = f"{base}/{fname}"
                    self._m_log(f"  ↓ {fname}")
                    try:
                        urllib.request.urlretrieve(url, dest)
                        self._m_log(f"  ✅ {fname}")
                    except Exception as e:
                        self._m_log(f"  ❌ {e}")
                self._m_log(f"[Piper] Xong! Model lưu tại: {_PIPER_DIR}")
            except Exception as e:
                self._m_log(f"[Piper] Lỗi: {e}")
        threading.Thread(target=_run, daemon=True).start()

    def _m_open_cache(self):
        parent = os.path.dirname(_MODELS_DIR)
        os.makedirs(parent, exist_ok=True)
        if sys.platform == "win32":
            subprocess.Popen(["explorer", parent])
        else:
            subprocess.Popen(["xdg-open", parent])

    # ══════════════════════════════════════════════════════════════════════════
    # TAB: VE TOOL & TAC GIA
    # ══════════════════════════════════════════════════════════════════════════
    def _build_about_tab(self):
        tab = self._page("ℹ️ Về Tool")

        # ── Wrapper scroll ────────────────────────────────────────────────────
        scroll = ctk.CTkScrollableFrame(tab, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=16, pady=12)

        # ── Logo / Tên tool ───────────────────────────────────────────────────
        logo_frame = ctk.CTkFrame(scroll, fg_color=C["card"], corner_radius=12)
        logo_frame.pack(fill="x", pady=(0, 14))

        ctk.CTkLabel(
            logo_frame,
            text="◉  KUDENKUDO",
            font=("Courier New", 28, "bold"),
            text_color=C["purple"],
        ).pack(pady=(22, 0))

        ctk.CTkLabel(
            logo_frame,
            text="VIDEO MASTER PRO",
            font=("Courier New", 20, "bold"),
            text_color=C["text"],
        ).pack()

        ctk.CTkLabel(
            logo_frame,
            text="v6.2.1.7",
            font=("Courier New", 13),
            text_color=C["amber"],
        ).pack(pady=(2, 0))

        # ── Tagline ───────────────────────────────────────────────────────────
        ctk.CTkLabel(
            logo_frame,
            text="🎬  AI Dubbing · Phụ Đề · Lồng Tiếng · Render",
            font=("Arial", 12),
            text_color=C["muted"],
        ).pack(pady=(6, 22))

        # ── Separator ─────────────────────────────────────────────────────────
        sep = ctk.CTkFrame(logo_frame, height=2, fg_color=C["border"])
        sep.pack(fill="x", padx=24, pady=(0, 16))

        # ── Phần: Thông tin phân phối ─────────────────────────────────────────
        info_frame = ctk.CTkFrame(scroll, fg_color=C["card"], corner_radius=10)
        info_frame.pack(fill="x", pady=(0, 14))

        ctk.CTkLabel(
            info_frame,
            text="📢  THÔNG TIN PHÂN PHỐI",
            font=("Courier New", 12, "bold"),
            text_color=C["accent"],
        ).pack(anchor="w", padx=18, pady=(16, 8))

        _dist_lines = [
            ("🎁", "TOOL ĐƯỢC PHÁT TRIỂN VÀ PHÂN PHỐI MIỄN PHÍ", C["green"]),
            ("🚫", "XIN ĐỪNG MUA BÁN HOẶC GIAO DỊCH TOOL NÀY",   C["red"]),
        ]
        for icon, txt, color in _dist_lines:
            row = ctk.CTkFrame(info_frame, fg_color=C["card2"], corner_radius=7)
            row.pack(fill="x", padx=14, pady=4)
            ctk.CTkLabel(row, text=icon, font=("Segoe UI Emoji", 16),
                         width=32).pack(side="left", padx=(12, 4), pady=10)
            ctk.CTkLabel(row, text=txt, font=("Courier New", 11, "bold"),
                         text_color=color, anchor="w").pack(side="left", padx=4, pady=10)

        # Khoảng cách dưới
        ctk.CTkLabel(info_frame, text="", height=6, fg_color="transparent").pack()

        # ── Phần: Danh mục toàn bộ tính năng ──────────────────────────────────
        feat_frame = ctk.CTkFrame(scroll, fg_color=C["card"], corner_radius=10)
        feat_frame.pack(fill="x", pady=(0, 14))

        ctk.CTkLabel(
            feat_frame,
            text="✨  DANH MỤC TOÀN BỘ TÍNH NĂNG (PHIÊN BẢN v6.2.1.7)",
            font=("Courier New", 12, "bold"),
            text_color=C["accent"],
        ).pack(anchor="w", padx=18, pady=(16, 10))

        features_list = [
            (
                "📥  TỰ ĐỘNG TẢI VIDEO SẠCH & TẢI HÀNG LOẠT (AUTO DOWNLOADER)",
                C["blue"],
                [
                    "Hỗ trợ đa nền tảng: Douyin (抖音), TikTok, YouTube Shorts, Facebook Reels, Kuaishou (快手), Bilibili, Instagram...",
                    "Tự động loại bỏ hoàn toàn logo và watermark bản quyền độc quyền của nền tảng.",
                    "Chế độ Tải hàng loạt (Batch URL): Dán danh sách link (mỗi dòng 1 URL) để tải liên tục tự động.",
                    "Tùy chọn độ phân giải: 1080p, 720p, 480p hoặc Chất lượng gốc tốt nhất (Best); tùy chọn chỉ tải file MP3.",
                    "Thanh điều phối 1-Click: Đẩy ngay video vừa tải vào Pipeline tự động hoặc chuyển sang Bước 1 · STT.",
                ]
            ),
            (
                "✂️  TỰ ĐỘNG CẮT BỎ KHOẢNG LẶNG THỪA (SMART JUMP-CUT)",
                C["purple"],
                [
                    "Thuật toán FFmpeg silencedetect chuyên sâu tự động rà soát và phát hiện các đoạn im lặng, ngắt nghỉ thừa.",
                    "Cắt ghép dồn dập (Jump-Cut), tăng nhịp độ video và nâng cao chỉ số giữ chân người xem (Retention Rate).",
                    "Bộ điều khiển tinh chỉnh linh hoạt: Ngưỡng âm lượng lặng (dB), Thời gian lặng tối thiểu (s) và Biên độ an toàn (Margin).",
                    "Nút '✂️ Cắt ngay' hỗ trợ xử lý và kiểm tra video độc lập trước khi tiến hành render phụ đề.",
                ]
            ),
            (
                "🎤  BƯỚC 1 · NHẬN DIỆN GIỌNG NÓI SIÊU TỐC (FASTER-WHISPER STT)",
                C["amber"],
                [
                    "Tích hợp mô hình Faster-Whisper chạy offline siêu nhanh: Tiny, Base, Small, Medium, Large-v3.",
                    "Nhận diện chuẩn xác đa ngôn ngữ: tiếng Trung, tiếng Anh, tiếng Hàn, tiếng Nhật, tiếng Việt...",
                    "Hỗ trợ tăng tốc phần cứng GPU NVIDIA (CUDA) giúp trích xuất phụ đề nhanh gấp 5–10 lần.",
                    "Xuất file phụ đề chuẩn định dạng SRT kèm mốc thời gian (timestamps) chính xác từng mili-giây.",
                ]
            ),
            (
                "🧠  BƯỚC 2 · DỊCH THUẬT AI & BIÊN KỊCH KỊCH BẢN (AI SCRIPT ENGINE)",
                C["green"],
                [
                    "Tích hợp 6 bộ máy dịch thuật hàng đầu: Gemini AI, DeepSeek AI, Microsoft Translator, M2M100 (Meta offline), Zipu AI, Google Translate.",
                    "🔥 AI Viral Hook Generator: Phân tích video và tự động sáng tạo câu mở đầu giật gân, cuốn hút người xem trong 3 giây vàng đầu tiên.",
                    "🪄 AI Script Rewriter: Tự động tối ưu toàn bộ kịch bản SRT theo 5 phong cách: Chuẩn 1:1, Viral Hook 3s, Rút gọn súc tích, Kể chuyện kịch tính, Hài hước hóm hỉnh.",
                    "Tự động chuẩn hóa câu từ phù hợp nhịp đọc của video ngắn, loại bỏ từ ngữ dịch máy khô cứng.",
                ]
            ),
            (
                "🎙️  BƯỚC 3 · LỒNG TIẾNG AI ĐA NỀN TẢNG (TTS VOICEOVER)",
                C["pink"],
                [
                    "Kho giọng đọc khổng lồ từ hơn 8 Engine: Edge-TTS (miễn phí), Azure Neural TTS, ElevenLabs, VieNeu-TTS, VieNeu Hội thoại, OmniVoice, Piper TTS, Vbee, VITS.",
                    "VieNeu Hội thoại: Tự động phân vai đa nhân vật theo nhãn kịch bản [Tên nhân vật]:.",
                    "Tách lời thoại và nhạc nền tự động (Vocal / BGM Separation qua Demucs AI) để giữ nguyên âm thanh nền của video gốc.",
                    "Tùy chỉnh tốc độ đọc (Speed), cao độ (Pitch), âm lượng (Volume) và cài đặt cảm xúc giọng đọc (Voice Settings).",
                ]
            ),
            (
                "🎬  BƯỚC 4 · DỰNG VIDEO PHỤ ĐỀ CAPCUT PRO & TIMELINE CHUYÊN NGHIỆP",
                C["blue"],
                [
                    "🎙️ Tạo Phụ Đề Tự Động (Auto Captions & Kịch Bản) trực tiếp trên Timeline: Nhận diện giọng nói từ Video/Audio bằng Whisper AI, tự động ngắt dòng ngắn 2-4 từ/dòng chuẩn TikTok, chèn Emoji và nạp thẳng lên Timeline; hoặc dán kịch bản văn bản chia đều thời gian tự động.",
                    "⚡ Bản vá tương thích PyAV 2 tầng: Tự động xử lý tương thích container decode, loại bỏ hoàn toàn lỗi metadata_errors của Faster-Whisper.",
                    "📺 Mở rộng khung Live Preview cực đại: Nút '◀ Ẩn Media', 'Ẩn Cài đặt ▶', và chế độ '🎬 Rạp phim' thu gọn toàn bộ thanh công cụ để video preview 9:16 bung to tối đa.",
                    "⛶ Cửa sổ xem trước nổi lớn (Pop-out Window): Bật riêng cửa sổ preview lớn độc lập, phóng to toàn màn hình hoặc kéo sang màn hình phụ, đồng bộ thời gian thực 100% với Playhead và Canvas chính.",
                    "🎞️ Hàng hình ảnh / logo trên Timeline: Tự do kéo dài ngắn thời lượng hiển thị logo, dịch chuyển thời điểm xuất hiện theo ý muốn.",
                    "➕ Nút 'Thêm Text' trên Timeline: Hộp thoại nhập nội dung chữ, chèn trực tiếp vào Timeline tại vị trí con trỏ Playhead.",
                    "7 Preset phụ đề CapCut thịnh hành: CapCut Yellow, White Stroke, Hormozi Bold, Neon Glow, Cyberpunk Blue, Cinema Minimalist, Pastel Pink.",
                    "Tự động ngắt dòng ngắn 2–4 từ/dòng chuẩn phong cách TikTok/Shorts và tự động chèn Emoji sinh động theo ngữ cảnh.",
                    "Hiệu ứng chữ: Từng dòng (Line-by-line) hoặc Từng từ nổi bật (Word-by-word Highlight / Karaoke).",
                    "🔍 Phóng to video (Zoom 1.0x – 3.0x), Dịch tâm lia máy (Pan X/Pan Y 0% – 100%), Chế độ Lấp đầy tràn viền 9:16 (Fill) hoặc Vừa khung (Fit).",
                    "🖐️ Kéo thả Logo PNG thật và Phụ đề SRT tự do trực quan ngay trên Canvas xem trước (cả trên app chính lẫn cửa sổ lớn).",
                    "🪞 Mô phỏng trực quan hiệu ứng Lật gương ngang (Horizontal Flip) theo thời gian thực trên màn hình xem trước.",
                ]
            ),
            (
                "🛡️  BỘ LỌC LÁCH BẢN QUYỀN CHUYÊN SÂU (ANTI-COPYRIGHT ENGINE)",
                C["red"],
                [
                    "Preset 1-Click: '🛡 Khuyên dùng' và '⚡ Siêu lách' tối ưu hóa thuật toán lách reup.",
                    "Video DSP: Lật ngang (Hflip), Micro-Crop 1–5%, biến thiên vi mô tốc độ phát (setpts), cân chỉnh dải màu/tương phản (eq), chèn hạt nhiễu vi mô pHash (noise).",
                    "Audio DSP: Pitch Shift vi mô (asetrate + aresample) và Audio Tempo (atempo), đánh lừa hệ thống nhận diện Content ID âm thanh mà vẫn giữ giọng tự nhiên.",
                ]
            ),
            (
                "🎵  LỒNG NHẠC NỀN TỰ ĐỘNG & NÉ TIẾNG THÔNG MINH (AUTO BGM & SMART DUCKING)",
                C["amber"],
                [
                    "Nguồn nhạc linh hoạt: Chọn 1 bản nhạc cố định hoặc chọn cả thư mục BGM (bgm/) với cơ chế Shuffle ngẫu nhiên cho mỗi video.",
                    "Tự động lặp lại (Loop) khi video dài và làm mờ âm lượng (Fade-out) êm ái ở 2-3s cuối.",
                    "Smart Audio Ducking (FFmpeg sidechaincompress): Tự động giảm âm lượng nhạc nền khi có tiếng nói và nâng êm ái ở các khoảng lặng ngắt câu.",
                    "Xử lý Single-Pass trong 1 lượt render duy nhất, tăng tốc độ xuất video gấp đôi.",
                ]
            ),
            (
                "📋  XỬ LÝ HÀNG LOẠT CÔNG SUẤT CAO (BULK AUTOMATION ENGINE)",
                C["green"],
                [
                    "3 Chế độ xử lý hàng loạt: Full Pipeline 4 Bước, Anti-Copyright Reup siêu tốc, Ghép Sub & Voiceover có sẵn.",
                    "Quét thư mục thông minh, tính toán tiến độ và thời gian hoàn thành (ETA) thời gian thực.",
                    "Cơ chế chịu lỗi (Fault-Tolerant): Tự động ghi log và bỏ qua file lỗi, không làm gián đoạn toàn bộ hàng đợi.",
                    "Tích hợp tự động gán nhạc nền ngẫu nhiên (BGM Shuffle) cho từng video trong danh sách xử lý.",
                ]
            ),
            (
                "📖  MODULE ĐỌC STORY & DỰNG VIDEO TỪ ALBUM ẢNH",
                C["purple"],
                [
                    "Đọc Story: Dán văn bản hoặc nạp file .txt, .docx để chuyển đổi thành audio/video chương hồi tự động, đo timestamp chuẩn xác bằng ffprobe.",
                    "Dựng video từ Album ảnh: Tự động ghép chuỗi ảnh thành video 9:16 với hiệu ứng chuyển động Ken Burns mượt mà và phụ đề đồng bộ.",
                ]
            ),
            (
                "🖥️  TIỆN ÍCH HỆ THỐNG & TỐI ƯU CÀI ĐẶT",
                C["muted"],
                [
                    "Bảng điều khiển Server TTS Local (OmniVoice): Quản lý PID, Uptime, Start/Stop trực tiếp trên giao diện.",
                    "Cơ chế chống quét virus Google Drive: Đổi đuôi file .txt ➔ .bat (setup.txt & run.txt) an toàn tuyệt đối.",
                    "Môi trường ảo kuden_env độc lập: Đảm bảo không xung đột thư viện với hệ thống.",
                ]
            ),
        ]

        for group_title, color, items in features_list:
            g_box = ctk.CTkFrame(feat_frame, fg_color=C["card2"], corner_radius=8)
            g_box.pack(fill="x", padx=14, pady=5)

            g_hdr = ctk.CTkFrame(g_box, fg_color="transparent")
            g_hdr.pack(fill="x", padx=12, pady=(10, 6))
            ctk.CTkLabel(
                g_hdr, text=group_title,
                font=("Arial", 11, "bold"), text_color=color, anchor="w"
            ).pack(side="left")

            for it in items:
                i_row = ctk.CTkFrame(g_box, fg_color="transparent")
                i_row.pack(fill="x", padx=14, pady=2)
                ctk.CTkLabel(
                    i_row, text="•", font=("Arial", 12, "bold"),
                    text_color=color, width=16, anchor="n"
                ).pack(side="left", anchor="n", pady=(1, 0))
                ctk.CTkLabel(
                    i_row, text=it, font=("Arial", 10),
                    text_color=C["text2"], anchor="w", justify="left",
                    wraplength=880
                ).pack(side="left", fill="x", expand=True, pady=1)

            ctk.CTkLabel(g_box, text="", height=4, fg_color="transparent").pack()

        ctk.CTkLabel(feat_frame, text="", height=8, fg_color="transparent").pack()

        # ── Phần: Mạng xã hội ────────────────────────────────────────────────
        social_frame = ctk.CTkFrame(scroll, fg_color=C["card"], corner_radius=10)
        social_frame.pack(fill="x", pady=(0, 14))

        ctk.CTkLabel(
            social_frame,
            text="🌐  THEO DÕI TÁC GIẢ",
            font=("Courier New", 12, "bold"),
            text_color=C["accent"],
        ).pack(anchor="w", padx=18, pady=(16, 8))

        _socials = [
            ("🔵", "FACEBOOK",  "CHUANCHEU",  C["blue"],   "https://facebook.com/chuancheu"),
            ("🎵", "TIKTOK",    "KUDENKUDO",  C["pink"],   "https://tiktok.com/@kudenkudo"),
            ("🔴", "YOUTUBE",   "KUDENKUDO",  C["red"],    "https://youtube.com/@kudenkudo"),
            ("✈️",  "TELEGRAM",  "KUDENKUDO",  C["accent"], "https://t.me/kudenkudo"),
        ]

        def _open_url(url):
            import webbrowser
            try:
                webbrowser.open(url)
            except Exception:
                pass

        for icon, platform, handle, color, url in _socials:
            row = ctk.CTkFrame(social_frame, fg_color=C["card2"], corner_radius=7)
            row.pack(fill="x", padx=14, pady=4)

            ctk.CTkLabel(row, text=icon, font=("Segoe UI Emoji", 17),
                         width=34).pack(side="left", padx=(12, 4), pady=10)

            ctk.CTkLabel(row, text=platform, font=("Courier New", 11, "bold"),
                         text_color=C["muted"], width=86, anchor="w").pack(side="left", pady=10)

            ctk.CTkLabel(row, text=":  " + handle, font=("Courier New", 12, "bold"),
                         text_color=color, anchor="w").pack(side="left", pady=10)

            ctk.CTkButton(
                row, text="🔗 Mở", width=72, height=28,
                fg_color=C["border"], hover_color=C["card"],
                font=("Arial", 10),
                command=lambda u=url: _open_url(u),
            ).pack(side="right", padx=12)

        ctk.CTkLabel(social_frame, text="", height=6, fg_color="transparent").pack()

        # ── Phần: Tác giả ─────────────────────────────────────────────────────
        author_frame = ctk.CTkFrame(scroll, fg_color=C["card"], corner_radius=10)
        author_frame.pack(fill="x", pady=(0, 14))

        ctk.CTkLabel(
            author_frame,
            text="👤  TÁC GIẢ",
            font=("Courier New", 12, "bold"),
            text_color=C["accent"],
        ).pack(anchor="w", padx=18, pady=(16, 8))

        ctk.CTkLabel(
            author_frame,
            text="Phan Huỳnh Long  ·  Kudenkudo",
            font=("Arial", 13, "bold"),
            text_color=C["text"],
        ).pack(anchor="w", padx=22, pady=(0, 4))

        ctk.CTkLabel(
            author_frame,
            text="Phát triển độc lập — AI Video Dubbing Tools cho cộng đồng Việt",
            font=("Arial", 11),
            text_color=C["muted"],
        ).pack(anchor="w", padx=22, pady=(0, 18))

        # ── Footer ────────────────────────────────────────────────────────────
        ctk.CTkLabel(
            scroll,
            text="© 2026 Kudenkudo · Miễn phí · Không thương mại",
            font=("Consolas", 10),
            text_color=C["dim"],
        ).pack(pady=(4, 8))

    def _on_close(self):
        if self._pipeline and not self._pipeline._cancel_event.is_set():
            if not messagebox.askyesno("Thoát","Pipeline đang chạy. Vẫn thoát?"): return
            self._pipeline.cancel()
        try:
            self._tl_panel.shutdown()   # nhả libvlc trước khi đóng cửa sổ
        except Exception:
            pass
        self.destroy()

def _kv_entry(parent, label, default):
    r = ctk.CTkFrame(parent,fg_color="transparent")
    r.pack(fill="x",padx=12,pady=4)
    ctk.CTkLabel(r,text=label,width=80,anchor="w", font=("Arial",11),text_color=C["muted"]).pack(side="left")
    e = ctk.CTkEntry(r,fg_color=C["bg"],border_color=C["border"])
    e.insert(0,default); e.pack(side="left",fill="x",expand=True,padx=6)
    return e

if __name__ == "__main__":
    # BẮT BUỘC gọi TRƯỚC MỌI THỨ KHÁC khi build bằng PyInstaller trên Windows.
    # Thiếu dòng này: nếu bất kỳ thư viện nào trong dependency tree (thường gặp
    # nhất là Demucs/PyTorch DataLoader dùng nhiều worker khi tách vocal) gọi
    # multiprocessing để spawn tiến trình con, bản .exe đã đóng gói sẽ hiểu
    # nhầm tiến trình con đó là lần chạy app bình thường -> tự mở lại toàn bộ
    # GUI -> cửa sổ đó lại spawn thêm -> nhân bản liên tục, không đóng được.
    multiprocessing.freeze_support()

    if sys.platform == "win32":
        import ctypes
        try:
            myappid = "kudenkudo.videomaster.pro.41"
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
        except Exception:
            pass

    app = App()
    app.mainloop()