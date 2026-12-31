"""
================================================================================
KUDENKUDO VIDEO MASTER PRO — GRAPHICAL USER INTERFACE (GUI)
================================================================================
Phiên bản: v0.0.1
Tác giả: Phan Huỳnh Long - Kudenkudo
"""
from __future__ import annotations
import os, sys, glob, shutil, asyncio, threading, time, subprocess, tempfile, multiprocessing
import customtkinter as ctk
import tkinter as tk
from tkinter import filedialog, messagebox, colorchooser
from PIL import Image, ImageTk
import yt_dlp

sys.path.insert(0, os.path.dirname(__file__))
import i18n
i18n.install(ctk, messagebox)   # phải chạy trước khi tạo widget
from config import (load_config, save_config, LANG_MAP, LANG_LABELS,
                    label_from_google_code, hex_to_ass, ass_to_hex,
                    LOGO_POSITIONS, GEMINI_MODELS, FONTS)
from pipeline import Pipeline, PipelineConfig, PipelineResult
from step1_stt import run_stt, _MODELS_DIR, _MODEL_REPO, _is_model_cached, _get_model_size_mb, delete_model_cache, load_whisper_model

# STT tiếng Việt tuỳ chọn (QUAN-Transcribe)
try:
    import step1_quan
except ImportError:
    step1_quan = None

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
    # LƯU Ý: OmniVoice (omnivoice_server.py) là model zero-shot voice cloning —
    # không có giọng "có sẵn" cố định như speaker_0/1/2 (đó là tên giả từ bản
    # Gradio demo cũ, không tồn tại trong server Flask thật). Để trống danh sách
    # mặc định; combobox sẽ luôn hiển thị lựa chọn "(để trống = auto voice)"
    # và được nạp lại từ /voices thật ngay khi kết nối server hoặc bấm "Xem voice list".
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

from step4_render import run_render, RenderOptions, SubtitleStyle, LogoOptions, TextWatermarkOptions, TextOverlayStyle, TextOverlayItem, _get_duration, extract_frame, check_nvenc_available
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
import channel_presets
import long_to_short
import ai_metadata
import batch_engine
try:
    from updater import CURRENT_VERSION
except ImportError:
    CURRENT_VERSION = "0.0.1"

ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

C = {
    # Nền tối hiện đại kết hợp nút bấm sáng nổi bật (tông xanh da trời chủ đạo)
    "bg":      "#121316", "panel":  "#0B0C0E", "card":   "#181A1F",
    "card2":   "#20232A",
    "border":  "#2D3039", "blue":   "#0EA5E9", "blue_h": "#38BDF8",
    "green":   "#10B981", "green_h":"#34D399", "red":    "#FF4757",
    "red_h":   "#FF6B78", "amber":  "#F59E0B", "purple": "#A855F7",
    "pink":    "#F472B6",
    "muted":   "#8B92A5", "text":   "#F4F6FA", "text2":  "#C8CDD8",
    "accent":  "#38BDF8", "dim":    "#5E6475",
    # Màu nút "Chọn file" và nút "Chạy lệnh" tông xanh da trời sáng rõ
    "pick":    "#1D4ED8", "pick_h": "#3B82F6",
    "run":     "#0284C7", "run_h":  "#0EA5E9",
}

# Dải gradient phát sáng dưới top bar tông xanh da trời
GRADIENT_STOPS = [(56, 189, 248), (14, 165, 233), (2, 132, 199)]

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
    kw.setdefault("corner_radius", 10)
    kw.setdefault("border_width", 1)
    kw.setdefault("border_color", C["border"])
    return ctk.CTkFrame(p, **kw)

def _sec(p, t):
    row = ctk.CTkFrame(p, fg_color="transparent")
    row.pack(fill="x", padx=12, pady=(12, 6))
    ctk.CTkLabel(row, text=t, font=("Segoe UI", 11, "bold"),
                 text_color=C["accent"]).pack(side="left")
    ctk.CTkFrame(row, fg_color=C["border"], height=1).pack(
        side="left", fill="x", expand=True, padx=(10, 0), pady=(2, 0))

def _make_scrollable_frame(parent, fg_color="transparent"):
    """Khung cuộn dọc dựng thủ công bằng Canvas + CTkScrollbar.

    KHÔNG dùng CTkScrollableFrame: đã xác nhận nó tính sai kích thước khi được
    build lúc trang (page) đang ẩn/pack_forget (toàn bộ trang của app này được
    build 1 lần lúc khởi động, chỉ trang "Pipeline" hiện ra đầu tiên — các
    trang còn lại build trong lúc ẩn). Hệ quả: nội dung dài hơn khung hiển thị
    bị cắt cụt và không cuộn xuống được để thấy/bấm phần bị che.

    Cách này tự quản lý Canvas + scrollregion, và refresh lại scrollregion
    mỗi khi trang được hiện ra thật (xem self._show_page) — sửa tận gốc vấn đề
    thay vì né bằng cách không cho cuộn (như code cũ đã làm).

    Trả về (outer, inner) — đặt mọi widget con vào `inner`, pack `outer` vào
    layout như một Frame bình thường.
    """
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
    """Segmented-button bo tròn kiểu 'pill' (thay combobox/segmented vuông cũ).
    Dùng cho nhóm lựa chọn ngắn (2-5 mục) — vd vị trí, chế độ, on/off."""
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
    """Trộn màu fg (nền hộp phụ đề) lên trên bg (màu nền canvas) theo opacity —
    chỉ dùng để MÔ PHỎNG độ trong suốt trên khung xem trước (Tkinter Canvas
    không hỗ trợ alpha thật cho hình chữ nhật). Render thật (FFmpeg/ASS) dùng
    alpha thật qua BackColour, xem step4_render.py."""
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
    """Mini-card chứa 1 slider + badge giá trị bên phải (kiểu mockup web).
    Trả về (card_frame, slider_widget, value_label) — value_label tự cập nhật
    theo slider, gọi thêm on_change(v) nếu có (vd để redraw preview)."""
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
    """
    Trả về đường dẫn Python THẬT để gọi subprocess (pip install, import
    check...) — KHÔNG được dùng sys.executable trực tiếp cho việc này.

    Lý do: khi chạy từ source (python app.py / run.bat), sys.executable trỏ
    đúng vào python.exe của kuden_env, dùng bình thường được. NHƯNG trong bản
    .exe đã đóng gói bằng PyInstaller, sys.executable trỏ vào chính file
    VideoMasterPro.exe — gọi thẳng [sys.executable, "-m", "pip", "install", X]
    trong bản exe sẽ khiến app TỰ MỞ LẠI CHÍNH NÓ (vì exe không hiểu tham số
    "-m pip install"), gây lỗi y hệt lỗi thiếu multiprocessing.freeze_support()
    (nhân bản cửa sổ, không đóng được).

    Trả về "" nếu không tìm thấy Python thật nào trên máy — nơi gọi PHẢI tự
    kiểm tra và báo lỗi rõ ràng thay vì âm thầm gọi nhầm vào chính file exe.
    """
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
    """Trả focus về cửa sổ chính sau khi filedialog đóng — fix bug Windows
    không tự trả focus về app, khiến chuột không click được vào widgets."""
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
        # Trả focus về cửa sổ chính — bắt buộc trên Windows vì filedialog
        # không tự trả focus, khiến click chuột không hoạt động cho đến khi
        # người dùng click vào titlebar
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

def _log_widget(parent, side="top", height: int | None = None):
    f = ctk.CTkFrame(parent, fg_color="transparent")
    f.pack(fill="x" if height else "both", expand=not bool(height), padx=8, pady=(2,8), side=side)
    hdr = ctk.CTkFrame(f, fg_color="transparent")
    hdr.pack(fill="x")
    ctk.CTkLabel(hdr, text="LOG", font=("Segoe UI", 10, "bold"),
                 text_color=C["dim"]).pack(side="left")
    box_kw = dict(font=("Consolas",11), fg_color=C["bg"],
                  text_color=C["text2"], corner_radius=10,
                  border_color=C["border"], border_width=1)
    if height:
        box_kw["height"] = height
    box = ctk.CTkTextbox(f, **box_kw)
    box.pack(fill="x" if height else "both", expand=not bool(height), pady=(2,0))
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
        self.title(f"KUDENKUDO VIDEO MASTER PRO  v{CURRENT_VERSION}")
        self.geometry("1300x960")
        self.minsize(1100,800)
        # Trì hoãn maximize bằng after() — gọi state("zoomed") ngay trong __init__
        # (trước khi cửa sổ thực sự được window manager tạo ra) thường bị bỏ qua.
        self.after(50, self._maximize_window)
        self.configure(fg_color=C["bg"])
        self._apply_app_icon()
        self.after(200, self._apply_app_icon)

        self.cfg      = load_config()
        self._pipeline: Pipeline | None = None
        self._batch_queue: list[str] = []
        self._log_buffers: dict = {"pl": [], "s1": [], "s2": [], "s3": [], "s4": [], "tl": [], "story": [], "img": [], "sv": []}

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

        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _apply_app_icon(self):
        """Gán icon cho cửa sổ và taskbar (cả .ico lẫn .png để không bị CTk ghi đè)."""
        base_dir = os.path.dirname(__file__)
        for ico_name in ("app_icon.ico", "icon.ico"):
            ico_path = os.path.join(base_dir, ico_name)
            if os.path.exists(ico_path):
                try:
                    self.iconbitmap(ico_path)
                    break
                except Exception:
                    pass
        png_path = os.path.join(base_dir, "icon.png")
        if os.path.exists(png_path):
            try:
                _img = Image.open(png_path).convert("RGBA")
                self._tk_app_icon = ImageTk.PhotoImage(_img)
                self.wm_iconphoto(True, self._tk_app_icon)
            except Exception:
                pass

    # Thứ tự các "trang" — giữ nguyên tên cũ để không phá các hàm self._page(...) cũ
    # (đã được thay bằng self._page(...) ở các hàm _build_xxx_tab bên dưới).
    _PAGE_ORDER = [
        "⬇️ Download", "🚀 Pipeline",
        "🎤 Bước 1 · STT", "✨ Bước 2 · Dịch", "🎙 Bước 3 · Voice", "🎬 Bước 4 · Render & Timeline",
        "🖼️ Ảnh & Story", "🖼️ Ảnh → Video", "📽️ Story → Video", "📖 Đọc Story",
        "✂️ Cắt Short", "🏷️ AI SEO & Bìa", "📋 Batch", "⚙️ Config", "🗂️ Models", "ℹ️ Về Tool",
    ]
    _PAGE_ICONS = {
        "⬇️ Download": "⬇",
        "🚀 Pipeline": "🚀",
        "🎤 Bước 1 · STT": "🎤",
        "✨ Bước 2 · Dịch": "🌐",
        "🎙 Bước 3 · Voice": "🎙",
        "📖 Đọc Story": "📖",
        "🎬 Bước 4 · Render & Timeline": "🎬",
        "🖼️ Ảnh & Story": "🖼",
        "🖼️ Ảnh → Video": "🖼",
        "📽️ Story → Video": "📽",
        "✂️ Cắt Short": "✂",
        "🏷️ AI SEO & Bìa": "🏷",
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
        "🎬 Bước 4 · Render & Timeline": "Dựng: STT · Dịch · Giọng · Dựng video (Render & Timeline)",
        "🖼️ Ảnh & Story": "Ảnh & Story: Ảnh → Video · Story → Video · Đọc truyện",
        "🖼️ Ảnh → Video": "Dựng video từ 1 hoặc nhiều ảnh + audio/phụ đề",
        "📽️ Story → Video": "Story → Video: Nhập text → Giọng TTS → Xuất video ảnh + voice + phụ đề",
        "✂️ Cắt Short": "Long-to-Short Auto Clipper — Tự động cắt video dài thành nhiều Short 9:16",
        "🏷️ AI SEO & Bìa": "AI tạo Tiêu đề, Mô tả, Hashtag & Ảnh bìa (Thumbnail)",
        "📋 Batch": "Batch — Xử lý hàng loạt",
        "⚙️ Config": "Config",
        "🗂️ Models": "Models",
        "ℹ️ Về Tool": "Về Tool & Tác giả",
    }

    # ── GỘP TAB:
    #    1) "Dựng": gồm STT · Dịch · Giọng · Dựng video (Render & Timeline)
    #    2) "Ảnh & Story": gồm Ảnh → Video · Story → Video · Đọc truyện
    #    Mỗi trang gộp có thanh tab ngang chuyển chế độ ở trên cùng. Các hàm
    #    _build_xxx_tab vẫn gọi self._page(<tên cũ>) và nhận được khung con tương ứng.
    _SUBPAGE_HOST = {
        "🎤 Bước 1 · STT": "🎬 Bước 4 · Render & Timeline",
        "✨ Bước 2 · Dịch": "🎬 Bước 4 · Render & Timeline",
        "🎙 Bước 3 · Voice": "🎬 Bước 4 · Render & Timeline",
        "🖼️ Ảnh → Video": "🖼️ Ảnh & Story",
        "📽️ Story → Video": "🖼️ Ảnh & Story",
        "📖 Đọc Story": "🖼️ Ảnh & Story",
    }
    _HOST_MODES = {
        "🎬 Bước 4 · Render & Timeline": [
            ("🎤  STT", "🎤 Bước 1 · STT"),
            ("🌐  Dịch", "✨ Bước 2 · Dịch"),
            ("🎙  Giọng", "🎙 Bước 3 · Voice"),
            ("🎬  Dựng video", None),
        ],
        "🖼️ Ảnh & Story": [
            ("🖼️  Ảnh → Video", "🖼️ Ảnh → Video"),
            ("📽️  Story → Video", "📽️ Story → Video"),
            ("📖  Đọc truyện", "📖 Đọc Story"),
        ],
    }
    _HOST_DEFAULT = {
        "🎬 Bước 4 · Render & Timeline": None,             # mở sẵn Dựng video (Render & Timeline)
        "🖼️ Ảnh & Story": "🖼️ Ảnh → Video",              # mở sẵn Ảnh → Video
    }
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
        left_bar.pack(side="left", fill="y", padx=(14, 0))
        _logo_mini_path = os.path.join(os.path.dirname(__file__), "assets", "kudenkudo_logo_trim.png")
        if os.path.exists(_logo_mini_path):
            try:
                _li = Image.open(_logo_mini_path).convert("RGBA")
                self._topbar_logo_img = ctk.CTkImage(light_image=_li, dark_image=_li, size=(30, 28))
                ctk.CTkLabel(left_bar, image=self._topbar_logo_img, text="").pack(side="left", padx=(0, 6))
            except Exception:
                ctk.CTkLabel(left_bar, text="●", font=("Consolas", 13), text_color=C["amber"]).pack(side="left", padx=(0, 6))
        else:
            ctk.CTkLabel(left_bar, text="●", font=("Consolas", 13), text_color=C["amber"]).pack(side="left", padx=(0, 6))
        ctk.CTkLabel(left_bar, text="Kuden", font=("Segoe UI", 14, "bold"),
                     text_color=C["accent"]).pack(side="left")
        ctk.CTkLabel(left_bar, text="Kudo", font=("Segoe UI", 14, "bold"),
                     text_color=C["pink"]).pack(side="left")

        center_bar = ctk.CTkFrame(bar, fg_color="transparent")
        center_bar.place(relx=0.5, rely=0.5, anchor="center")
        ctk.CTkLabel(center_bar, text="✦", font=("Segoe UI", 13, "bold"), text_color=C["accent"]
                     ).pack(side="left", padx=(0, 6))
        ctk.CTkLabel(center_bar, text="VIDEO MASTER PRO", font=("Segoe UI", 13, "bold"),
                     text_color=C["text"]).pack(side="left")
        ctk.CTkLabel(center_bar, text=f"  v{CURRENT_VERSION}", font=("Consolas", 10, "bold"),
                     text_color=C["muted"]).pack(side="left")

        right_bar = ctk.CTkFrame(bar, fg_color="transparent")
        right_bar.pack(side="right", fill="y", padx=(0, 14))

        self._tv = ctk.StringVar(value="Dark")
        ctk.CTkSwitch(right_bar, text="Light", variable=self._tv,
                      onvalue="Light", offvalue="Dark",
                      command=lambda: ctk.set_appearance_mode(self._tv.get()),
                      width=44, font=("Arial", 10)).pack(side="right", padx=(10, 0))

        lang_menu = ctk.CTkOptionMenu(right_bar, values=list(i18n.LANGS.values()), width=108, height=28,
                                      font=("Arial", 11), command=self._change_ui_lang)
        lang_menu.set(i18n.LANGS[i18n.LANG])
        lang_menu.pack(side="right", padx=(8, 0))

        self.sb_lbl = _pill(right_bar, "● Sẵn sàng", C["green"])
        self.sb_lbl.pack(side="right", padx=(0, 10))

        # Nút "Xuất" nổi bật góc phải trên cùng — giống CapCut. Đang ở trang Dựng
        # thì chạy render luôn; ở trang khác thì chuyển sang trang Dựng trước.
        self._export_btn = ctk.CTkButton(
            right_bar, text="⬆  Xuất", width=84, height=28, corner_radius=8,
            font=("Arial", 12, "bold"), fg_color=C["accent"], hover_color=C["blue_h"],
            text_color="#06232A", text_color_disabled=C["accent"],
            command=self._topbar_export,
        )
        self._export_btn.pack(side="right", padx=(0, 10))
        # Nút Donate màu hồng coral theo logo Kudo — mở nhanh tab Về Tool / Donate
        ctk.CTkButton(
            right_bar, text="💖 Donate", width=86, height=28, corner_radius=8,
            font=("Segoe UI", 11, "bold"), fg_color="#3A1F26", hover_color="#522B35",
            border_width=1, border_color=C["pink"], text_color=C["pink"],
            command=lambda: self._show_page("ℹ️ Về Tool"),
        ).pack(side="right", padx=(0, 8))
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

        # ── Body: thanh tab ngang (trên) + content area (dưới) ────────────────
        body = ctk.CTkFrame(self, fg_color=C["bg"], corner_radius=0)
        body.pack(fill="both", expand=True)

        self._build_icon_sidebar(body)

        self._content = ctk.CTkFrame(body, fg_color=C["panel"], corner_radius=0)
        self._content.pack(fill="both", expand=True)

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
            subbar = ctk.CTkFrame(hf, fg_color=C["bg"], corner_radius=0, height=38)
            subbar.pack(fill="x", pady=(0, 4))
            subbar.pack_propagate(False)
            seg = ctk.CTkSegmentedButton(
                subbar, values=[m[0] for m in modes], height=28,
                font=("Segoe UI", 11, "bold"),
                corner_radius=8,
                fg_color=C["panel"],
                selected_color="#1C6E5B", selected_hover_color="#248770",
                unselected_color=C["card2"], unselected_hover_color=C["border"],
                text_color=C["text"],
                command=lambda v, h=host: self._switch_mode(h, v),
            )
            seg.set(modes[0][0])
            seg.pack(side="left", padx=8, pady=5)
            ctk.CTkFrame(hf, height=1, fg_color=C["border"], corner_radius=0).pack(fill="x", pady=(0, 4))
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
        self._build_long_to_short_tab()
        self._build_ai_seo_tab()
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
        "🎬 Bước 4 · Render & Timeline": "Dựng", "🖼️ Ảnh & Story": "Ảnh & Story",
        "🖼️ Ảnh → Video": "Ảnh", "📽️ Story → Video": "Story", "✂️ Chia/Gộp SRT": "SRT",
        "✂️ Cắt Short": "Cắt Short", "🏷️ AI SEO & Bìa": "AI SEO",
        "📋 Batch": "Batch", "⚙️ Config": "Cài đặt", "🗂️ Models": "Models", "ℹ️ Về Tool": "Về tool",
    }
    _RAIL_GROUP_BREAK = {"🎬 Bước 4 · Render & Timeline", "✂️ Cắt Short"}
    _EDITOR_PAGE = "🎬 Bước 4 · Render & Timeline"
    _MEDIA_PAGE = "🖼️ Ảnh & Story"

    def _change_ui_lang(self, label):
        code = next(c for c, n in i18n.LANGS.items() if n == label)
        try:
            i18n.save_lang(code)
        except OSError as e:
            messagebox.showerror("Lỗi", str(e)); return
        msg = {"vi": "Đóng và mở lại app để áp dụng ngôn ngữ.",
               "en": "Close and reopen the app to apply the language.",
               "zh": "请关闭并重新打开应用以应用语言。",
               "th": "ปิดแล้วเปิดแอปใหม่เพื่อใช้ภาษา",
               "ru": "Перезапустите приложение, чтобы применить язык."}[code]
        messagebox.showinfo(label, msg)

    def _topbar_export(self):
        cur = getattr(self, "_current_page", "")
        if cur in (self._EDITOR_PAGE, self._MEDIA_PAGE):
            mode = self._host_mode.get(cur, cur)
            fn = getattr(self, self._MODE_RUN.get(mode, "_s4_run"), None)
            if fn is not None:
                fn()
        else:
            self._show_page(self._EDITOR_PAGE)

    def _s4_export_state(self, running: bool, pct: float | None = None):
        """Nút "Xuất" trên top bar thay cho cả nút Render + thanh tiến độ cũ:
        đang xuất -> hiện % ngay trên nút (khoá lại) + hiện nút ■ Dừng."""
        b = self._export_btn
        if running:
            b.configure(text="⏳  Đang xuất…" if pct is None else f"⏳  {pct:.0%}",
                        state="disabled", width=112, fg_color="#0e3f3a")
            if not self._export_stop.winfo_ismapped():
                self._export_stop.pack(side="right", padx=(0, 6), after=b)
        else:
            b.configure(text="⬆  Xuất", state="normal", width=84, fg_color=C["accent"])
            self._export_stop.pack_forget()

    def _build_icon_sidebar(self, parent):
        # Thanh tab NGANG gọn 1 hàng trên cùng khu nội dung (icon + nhãn cạnh nhau).
        # Phải pack TRƯỚC self._content để chiếm dải ngang trên cùng.
        rail = ctk.CTkFrame(parent, height=44, fg_color=C["bg"], corner_radius=0)
        rail.pack(side="top", fill="x")
        rail.pack_propagate(False)
        ctk.CTkFrame(parent, height=1, fg_color=C["border"], corner_radius=0).pack(side="top", fill="x")

        inner = ctk.CTkFrame(rail, fg_color="transparent")
        inner.pack(side="left", fill="y", padx=8, pady=4)

        self._sidebar_buttons = {}
        for name in self._PAGE_ORDER:
            if name in self._SUBPAGE_HOST:
                continue          # đã gộp vào trang chủ
            if name in self._RAIL_GROUP_BREAK:
                ctk.CTkFrame(inner, width=1, fg_color=C["border"]).pack(side="left", fill="y", padx=8, pady=5)
            icon = self._PAGE_ICONS.get(name, "•")
            short = self._PAGE_SHORT.get(name, "")
            label = f"{icon}  {short}"
            btn_w = max(84, len(short) * 8 + 44)
            btn = ctk.CTkButton(
                inner, text=label, width=btn_w, height=34, corner_radius=8,
                font=("Segoe UI", 12, "bold"), fg_color="transparent",
                hover_color=C["card"], text_color=C["dim"], anchor="center",
                command=lambda n=name: self._show_page(n),
            )
            btn.pack(side="left", padx=2, pady=1)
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
                btn.configure(fg_color=C["card2"], text_color=C["accent"])
            else:
                btn.configure(fg_color="transparent", text_color=C["dim"])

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
        """
        Banner tài trợ tĩnh — KHÔNG phải Google AdSense.
        AdSense chỉ hợp lệ trên website crawl được; nhúng vào app desktop
        vi phạm chính sách Invalid Traffic. Banner này tự host, click sẽ
        mở landing page (nơi AdSense thật chạy đúng chuẩn).
        Người dùng có thể tắt trong tab Config.
        """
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
        self._dl_url = ctk.StringVar()
        self._dl_output = ctk.StringVar()

        ctk.CTkLabel(tab, text="Tải video từ TikTok / YouTube / Facebook / Douyin...",
                     font=("Arial", 12), text_color=C["muted"]).pack(anchor="w", padx=10, pady=(10,4))

        f1 = ctk.CTkFrame(tab, fg_color=C["border"], corner_radius=6)
        f1.pack(fill="x", padx=8, pady=4)
        ctk.CTkLabel(f1, text="🔗 URL", width=100, font=("Courier New",10,"bold"), text_color=C["accent"]).pack(side="left", padx=8)
        ctk.CTkEntry(f1, textvariable=self._dl_url, fg_color=C["bg"], border_color=C["border"], font=("Consolas",11)).pack(side="left", fill="x", expand=True, padx=4, pady=6)

        f2 = ctk.CTkFrame(tab, fg_color=C["border"], corner_radius=6)
        f2.pack(fill="x", padx=8, pady=4)
        ctk.CTkLabel(f2, text="📁 OUTPUT", width=100, font=("Courier New",10,"bold"), text_color=C["dim"]).pack(side="left", padx=8)
        ctk.CTkEntry(f2, textvariable=self._dl_output, fg_color=C["bg"], border_color=C["border"]).pack(side="left", fill="x", expand=True, padx=4, pady=6)
        ctk.CTkButton(f2, text="📂", width=40, command=lambda: (self._dl_output.set(filedialog.askdirectory(parent=self) or self._dl_output.get()), _focus_after(self))).pack(side="right", padx=6)

        self._dl_bar, self._dl_pct = _progress_row(tab)

        br = ctk.CTkFrame(tab, fg_color="transparent")
        br.pack(fill="x", padx=8, pady=6)
        self._dl_btn = ctk.CTkButton(br, text="⬇️ TẢI VIDEO", height=44, fg_color=C["run"], hover_color=C["run_h"], text_color="#ffffff", command=self._download_video)
        self._dl_btn.pack(side="left", fill="x", expand=True)

        self._dl_log_box = _log_widget(tab)
        def _log(msg):
            ts = time.strftime("%H:%M:%S")
            self.after(0, lambda: (self._dl_log_box.insert("end", f"[{ts}] {msg}\n"), self._dl_log_box.see("end")))
        self._dl_log = _log

    def _download_video(self):
        url = self._dl_url.get().strip()
        if not url:
            messagebox.showwarning("Thiếu", "Nhập link video!")
            return
        outdir = self._dl_output.get().strip()
        if not outdir:
            outdir = os.path.join(os.getcwd(), "downloads")
        os.makedirs(outdir, exist_ok=True)
        self._dl_btn.configure(state="disabled")

        def hook(d):
            if d["status"] == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate")
                if total:
                    downloaded = d.get("downloaded_bytes", 0)
                    p = downloaded / total
                    self.after(0, lambda: self._dl_bar.set(p))
                    self.after(0, lambda: self._dl_pct.configure(text=f"{int(p*100)}%"))
            elif d["status"] == "finished":
                filename = d["filename"]
                self.after(0, lambda: self._dl_log(f"✅ Xong: {filename}"))
                self.after(0, lambda: self._pl_video.set(filename))
                self.after(0, lambda: self._s1_video.set(filename))

        def run():
            try:
                self.after(0, lambda: self._dl_log("🚀 Bắt đầu tải..."))
                ydl_opts = {
                    "outtmpl": os.path.join(outdir, "%(title)s.%(ext)s"),
                    "progress_hooks": [hook],
                    "quiet": True,
                    "merge_output_format": "mp4",
                }
                # Douyin/TikTok: lỗi đọc cookies chỉ xảy ra khi yt-dlp chạy thật,
                # nên phải thử tải lần lượt từng nguồn cookies cho tới khi được.
                attempts = [("không cookies", {})]
                if any(d in url for d in ("douyin.com", "tiktok.com", "iesdouyin.com")):
                    app_dir = os.path.dirname(sys.executable if getattr(sys, "frozen", False)
                                              else os.path.abspath(__file__))
                    cookie_file = os.path.join(app_dir, "cookies.txt")
                    if os.path.isfile(cookie_file):
                        attempts.insert(0, ("cookies.txt", {"cookiefile": cookie_file}))
                    # Herond (nhân Chromium): yt-dlp chưa có sẵn tên này, nên mượn
                    # "chrome" và trỏ thẳng vào thư mục profile của Herond.
                    local = os.environ.get("LOCALAPPDATA", "")
                    if local:
                        base = glob.escape(local)
                        for pattern in (("*erond*", "User Data"), ("*erond*", "*", "User Data")):
                            for user_data in glob.glob(os.path.join(base, *pattern)):
                                for profile in ["Default"] + sorted(
                                        p for p in os.listdir(user_data) if p.startswith("Profile ")):
                                    path = os.path.join(user_data, profile)
                                    if os.path.isdir(path):
                                        attempts.append((f"cookies Herond ({profile})",
                                                         {"cookiesfrombrowser": ("chrome", path)}))
                    for browser in ("firefox", "edge", "chrome"):
                        attempts.append((f"cookies {browser}", {"cookiesfrombrowser": (browser,)}))

                errors = []
                for name, extra in attempts:
                    self.after(0, lambda n=name: self._dl_log(f"🍪 Thử tải với {n}..."))
                    try:
                        with yt_dlp.YoutubeDL({**ydl_opts, **extra}) as ydl:
                            ydl.download([url])
                        break
                    except Exception as e:
                        errors.append(f"{name}: {e}")
                        self.after(0, lambda n=name, e=e: self._dl_log(f"⚠ {n}: {e}"))
                else:
                    raise RuntimeError(
                        "Không tải được bằng cách nào. Hãy xuất cookies.txt (định dạng Netscape) "
                        f"từ trang video rồi đặt cạnh app. Lỗi đầu tiên: {errors[0]}")
                self.after(0, lambda: self._dl_log("🎉 Hoàn tất"))
            except Exception as e:
                self.after(0, lambda e=e: self._dl_log(f"❌ {e}"))
            finally:
                self.after(0, lambda: self._dl_btn.configure(state="normal"))
        threading.Thread(target=run, daemon=True).start()

    def _build_pipeline_tab(self):
        tab = self._page("🚀 Pipeline")

        # ── Thanh 1-Click Profile Kênh (Channel Presets) ──
        pbar = _card(tab)
        pbar.pack(fill="x", padx=8, pady=(6, 2))
        pr = ctk.CTkFrame(pbar, fg_color="transparent")
        pr.pack(fill="x", padx=10, pady=6)
        ctk.CTkLabel(pr, text="📺 Profile Kênh:", font=("Arial", 11, "bold"), text_color=C["accent"]).pack(side="left", padx=(0, 6))
        preset_names = channel_presets.list_preset_names() or ["Kênh Tin Tức"]
        self._pl_preset_var = ctk.StringVar(value=preset_names[0])
        self._pl_preset_cb = ctk.CTkComboBox(
            pr, values=preset_names, variable=self._pl_preset_var, width=190, height=26,
            fg_color=C["bg"], border_color=C["border"], font=("Arial", 11),
        )
        self._pl_preset_cb.pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            pr, text="⚡ Áp dụng 1-Click", width=118, height=26, corner_radius=6,
            fg_color=C["blue"], hover_color=C["blue_h"], font=("Arial", 10, "bold"),
            command=lambda: self._apply_channel_preset(self._pl_preset_var.get()),
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            pr, text="💾 Lưu Profile", width=96, height=26, corner_radius=6,
            fg_color=C["green"], hover_color=C["green_h"], font=("Arial", 10, "bold"),
            command=self._save_channel_preset,
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            pr, text="🗑 Xoá", width=62, height=26, corner_radius=6,
            fg_color=C["border"], hover_color=C["red"], font=("Arial", 10),
            command=lambda: self._delete_channel_preset(self._pl_preset_var.get()),
        ).pack(side="left")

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
        _lbl(c1,"Engine STT:")
        self._pl_stt_engine = self._make_stt_engine_box(c1, 230)
        self._pl_stt_engine.pack(pady=3,padx=12)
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

        sr4 = ctk.CTkFrame(style_card, fg_color="transparent"); sr4.pack(fill="x", padx=10, pady=(0,8))
        self._pl_sep_vocals = ctk.CTkCheckBox(
            sr4, text="🎵 1-Click Tách lời gốc, giữ BGM & SFX (Demucs)",
            fg_color=C["blue"], font=("Arial", 10),
        )
        if self.cfg.get("separate_vocals", False):
            self._pl_sep_vocals.select()
        self._pl_sep_vocals.pack(side="left")
        ctk.CTkLabel(sr4, text="Model:", font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(8, 4))
        self._pl_demucs_model = ctk.CTkComboBox(
            sr4, values=["htdemucs", "htdemucs_ft", "mdx_extra"],
            width=115, height=24, fg_color=C["bg"], border_color=C["border"], font=("Consolas", 10),
        )
        self._pl_demucs_model.set(self.cfg.get("demucs_model", "htdemucs"))
        self._pl_demucs_model.pack(side="left", padx=(0, 14))

        self._pl_auto_seo = ctk.CTkCheckBox(
            sr4, text="✨ Tự tạo Title/Caption/Hashtag & Ảnh bìa sau khi xong",
            fg_color=C["amber"], text_color=C["amber"], font=("Arial", 10),
        )
        self._pl_auto_seo.pack(side="left")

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

    def _make_stt_engine_box(self, parent, width):
        values = ["Whisper"] + (["QUAN-Transcribe (chỉ tiếng Việt)"] if step1_quan else [])
        box = ctk.CTkComboBox(parent, values=values, width=width, state="readonly", fg_color=C["bg"], border_color=C["border"])
        box.set(values[-1] if self.cfg.get("stt_engine") == "quan" else values[0])
        return box

    def _lock_whisper_model(self, engine_box, model_box):
        """QUAN chỉ có 1 model: khoá ô chọn model Whisper khi đang chọn QUAN."""
        def _sync(value=None):
            model_box.configure(state="disabled" if engine_box.get().startswith("QUAN") else "normal")
        engine_box.configure(command=_sync)
        _sync()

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
        erow = ctk.CTkFrame(sf, fg_color="transparent"); erow.pack(fill="x",padx=12,pady=(6,0))
        ctk.CTkLabel(erow,text="Engine:",font=("Arial",11),text_color=C["muted"]).pack(side="left",padx=(0,4))
        engines = ["Whisper"] + (["QUAN-Transcribe (chỉ tiếng Việt)"] if step1_quan else [])
        self._s1_engine = ctk.CTkComboBox(erow, values=engines, width=260, state="readonly", fg_color=C["bg"], border_color=C["border"])
        saved = self.cfg.get("stt_engine", "whisper")
        self._s1_engine.set(engines[1] if saved == "quan" and step1_quan else engines[0])
        self._s1_engine.pack(side="left",padx=(0,20))
        ctk.CTkLabel(erow,text="HF token (QUAN, lần đầu):",font=("Arial",11),text_color=C["muted"]).pack(side="left",padx=(0,4))
        self._s1_hf = ctk.CTkEntry(erow, show="*", width=220, fg_color=C["bg"], border_color=C["border"])
        self._s1_hf.insert(0, self.cfg.get("hf_token", ""))
        self._s1_hf.pack(side="left")
        for ev in ("<KeyRelease>", "<<Paste>>", "<FocusOut>"):
            self._s1_hf.bind(ev, lambda _e: self.after(10, lambda: self.cfg.__setitem__("hf_token", self._s1_hf.get().strip())), add="+")
        row = ctk.CTkFrame(sf, fg_color="transparent"); row.pack(fill="x",padx=12,pady=8)
        ctk.CTkLabel(row,text="Model:",font=("Arial",11),text_color=C["muted"]).pack(side="left",padx=(0,4))
        self._s1_model = ctk.CTkComboBox(row,values=["tiny","base","small","medium","large"], width=120, fg_color=C["bg"], border_color=C["border"])
        self._s1_model.set(self.cfg.get("whisper_model","base"))
        self._s1_model.pack(side="left",padx=(0,20))
        self._lock_whisper_model(self._s1_engine, self._s1_model)
        ctk.CTkLabel(row,text="Ngôn ngữ:",font=("Arial",11),text_color=C["muted"]).pack(side="left",padx=(0,4))
        self._s1_lang = ctk.CTkComboBox(row, values=LANG_LABELS, width=200, fg_color=C["bg"], border_color=C["border"])
        self._s1_lang.set(label_from_google_code(self.cfg.get("source_lang","zh-CN")))
        self._s1_lang.pack(side="left")

        prow = ctk.CTkFrame(sf, fg_color="transparent"); prow.pack(fill="x",padx=12,pady=(0,8))
        ctk.CTkLabel(prow,text="Gợi ý ngữ cảnh (tên riêng, thương hiệu, thuật ngữ hay gặp — tuỳ chọn):",
                     font=("Arial",11),text_color=C["muted"]).pack(anchor="w",pady=(0,4))
        self._s1_prompt = ctk.CTkTextbox(prow, height=54, fg_color=C["bg"], border_color=C["border"], border_width=1, font=("Consolas",11))
        self._s1_prompt.insert("1.0", self.cfg.get("whisper_prompt",""))
        self._s1_prompt.pack(fill="x")

        # ── Tuỳ chọn tăng độ chính xác STT ──
        acc1 = ctk.CTkFrame(sf, fg_color="transparent"); acc1.pack(fill="x", padx=12, pady=(2, 4))
        self._s1_preprocess = ctk.CTkCheckBox(acc1, text="🎙 Lọc tạp âm & Chuẩn hoá giọng nói (FFmpeg)", fg_color=C["blue"], font=("Arial", 10))
        if self.cfg.get("stt_preprocess", True): self._s1_preprocess.select()
        self._s1_preprocess.pack(side="left", padx=(0, 14))

        self._s1_smart_split = ctk.CTkCheckBox(acc1, text="✂️ Tách câu thông minh theo dấu câu/từ", fg_color=C["blue"], font=("Arial", 10))
        if self.cfg.get("stt_smart_split", True): self._s1_smart_split.select()
        self._s1_smart_split.pack(side="left", padx=(0, 14))

        self._s1_cond_prev = ctk.CTkCheckBox(acc1, text="🔗 Giữ ngữ cảnh câu trước", fg_color=C["blue"], font=("Arial", 10))
        if self.cfg.get("stt_condition_prev", False): self._s1_cond_prev.select()
        self._s1_cond_prev.pack(side="left")

        acc2 = ctk.CTkFrame(sf, fg_color="transparent"); acc2.pack(fill="x", padx=12, pady=(2, 10))
        self._s1_ai_correct = ctk.CTkCheckBox(acc2, text="✨ AI hậu kiểm chính tả & đồng âm", fg_color=C["amber"], text_color=C["amber"], font=("Arial", 10))
        if self.cfg.get("stt_ai_correct", False): self._s1_ai_correct.select()
        self._s1_ai_correct.pack(side="left", padx=(0, 14))

        ctk.CTkLabel(acc2, text="Tối đa từ/dòng:", font=("Arial", 10), text_color=C["muted"]).pack(side="left")
        self._s1_max_words = ctk.CTkEntry(acc2, width=42, height=24, fg_color=C["bg"], border_color=C["border"], font=("Consolas", 10))
        self._s1_max_words.insert(0, str(self.cfg.get("stt_max_words", 12)))
        self._s1_max_words.pack(side="left", padx=(4, 12))

        ctk.CTkLabel(acc2, text="VAD khoảng lặng (ms):", font=("Arial", 10), text_color=C["muted"]).pack(side="left")
        self._s1_min_sil = ctk.CTkEntry(acc2, width=52, height=24, fg_color=C["bg"], border_color=C["border"], font=("Consolas", 10))
        self._s1_min_sil.insert(0, str(self.cfg.get("stt_min_silence_ms", 500)))
        self._s1_min_sil.pack(side="left", padx=(4, 12))

        ctk.CTkLabel(acc2, text="Đệm giọng (ms):", font=("Arial", 10), text_color=C["muted"]).pack(side="left")
        self._s1_pad_ms = ctk.CTkEntry(acc2, width=48, height=24, fg_color=C["bg"], border_color=C["border"], font=("Consolas", 10))
        self._s1_pad_ms.insert(0, str(self.cfg.get("stt_speech_pad_ms", 200)))
        self._s1_pad_ms.pack(side="left", padx=(4, 0))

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
        row_top.grid_columnconfigure(0, weight=0, minsize=310)
        row_top.grid_columnconfigure(1, weight=2, minsize=380)
        row_top.grid_columnconfigure(2, weight=1, minsize=260)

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
        self._s3_detect_btn = ctk.CTkButton(
            r3, text="🎭 Detect đa giọng", height=32,
            fg_color="#1f4e5f", hover_color="#2a687e", text_color=C["text"],
            command=self._s3_detect_multivoice
        )
        self._s3_detect_btn.pack(side="left", padx=(0, 8))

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
            sf, fg_color=C["card"], corner_radius=6, height=400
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
        self._s3_log_box = _log_widget(tab, side="bottom", height=110)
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
        vkey = self.cfg.get("tts_api_key", "")
        engine_kwargs = dict(
            az_key=vkey if eng == "azure" else "",
            az_voice=voice,
            el_key=vkey if eng == "elevenlabs" else "",
            el_voice_id=voice,
            omnivoice_url=self.cfg.get("omnivoice_url", DEFAULT_OMNIVOICE_URL) if eng == "omnivoice" else DEFAULT_OMNIVOICE_URL,
            api_key=self.cfg.get("omnivoice_api_key", "") if eng == "omnivoice" else "",
            piper_exe=self.cfg.get("tts_api_key", "") if eng == "piper" else DEFAULT_PIPER_EXE,
            vbee_app_id=self._s3_vbee_appid.get().strip() if eng == "vbee" and hasattr(self, "_s3_vbee_appid") else "",
            vbee_token=self._s3_vbee_token.get().strip() if eng == "vbee" and hasattr(self, "_s3_vbee_token") else "",
            vbee_mode=("realtime" if getattr(self, "_s3_vbee_mode", None) and self._s3_vbee_mode.get() == "Realtime" else "batch") if eng == "vbee" else "realtime",
        )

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
        self._s4_logo   = ctk.StringVar()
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
        lower = _card(main, fg_color="#131116", corner_radius=8, border_color="#322c39")
        lower.grid(row=1, column=0, sticky="nsew", pady=(6, 0))

        # ── Vùng 1: Media — 1 nút "＋ Nhập" cho mọi nguồn, file hiện dạng lưới thẻ
        #    (kiểu CapCut). Kéo thanh dọc giữa Media và Preview để mở rộng/thu hẹp.
        media_card = _card(upper, corner_radius=8, fg_color="#151318", border_color="#322c39",
                           width=int(self.cfg.get("media_panel_w", 300)))
        media_card.pack(side="left", fill="y")
        media_card.pack_propagate(False)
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

        right = ctk.CTkFrame(lower, fg_color="transparent")
        right.pack(fill="both", expand=True, padx=2, pady=2)

        # ── Preview + Cài đặt: đặt CẠNH NHAU (preview trái, khung Subtitle/Logo/... phải) ──
        top_row = ctk.CTkFrame(left, fg_color="transparent")
        top_row.pack(fill="both", expand=True)

        # ── Preview panel ─────────────────────────────────────────────────────
        center = ctk.CTkFrame(top_row, fg_color="transparent")
        center.pack(side="left", fill="both", expand=True)
        # Khung preview LỚN (co theo chiều cao còn trống, giữ tỉ lệ 9:16):
        #   - có VLC: phát video thật + seek; nút "📍 Chỉnh vị trí / kiểu chữ" tạm dừng
        #     và hiện canvas để kéo thả phụ đề/logo (VLC không vẽ đè canvas được).
        #   - không có VLC: luôn ở chế độ canvas (như bản cũ nhưng to hơn).
        prev_card = _card(center, fg_color="#151318", corner_radius=8, border_color="#322c39")
        prev_card.pack(fill="both", expand=True, padx=(0, 6))
        prev_hdr = ctk.CTkFrame(prev_card, fg_color="transparent", height=28)
        prev_hdr.pack(fill="x", padx=10, pady=(4, 2))
        prev_hdr.pack_propagate(False)
        ctk.CTkLabel(prev_hdr, text="👁 XEM TRƯỚC", font=("Courier New", 10, "bold"),
                     text_color=C["accent"]).pack(side="left")
        self._tl_preview_info = ctk.CTkLabel(
            prev_hdr, text="(click clip phụ đề hoặc playhead)",
            font=("Segoe UI", 9), text_color=C["dim"]
        )
        self._tl_preview_info.pack(side="right")
        self._tl_panel = LivePreviewPanel(
            prev_card, colors=C,
            on_time=self._tl_on_play_time,
            on_mode=self._tl_on_preview_mode,
            on_resize=self._tl_redraw_canvas,
            on_log=lambda m: self._s4_log(m),
            on_aspect=self._tl_on_aspect,
            aspect=self.cfg.get("preview_aspect", "9:16"),
        )
        self._tl_panel.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self._tl_preview_cv = self._tl_panel.canvas
        self._tl_preview_cv.bind("<ButtonPress-1>", self._tl_drag_start)
        self._tl_preview_cv.bind("<B1-Motion>",     self._tl_drag_move)
        self._tl_preview_cv.bind("<ButtonRelease-1>", self._tl_drag_end)

        # ── Vùng 3: Properties / Inspector kiểu CapCut (có tab ngang chuyển mục) ──
        # Tách 4 card (Phụ đề / Logo & Nền / Watermark / Overlay) thành 4 tab ngang
        # giống bảng Inspector của CapCut Desktop: không phải cuộn dài, không bị
        # cắt checkbox ở đáy màn hình thấp.
        insp_card = _card(top_row, corner_radius=8, width=352,
                          fg_color="#151318", border_color="#322c39")
        insp_card.pack_propagate(False)
        insp_card.pack(side="right", fill="y", before=center)

        insp_bar = ctk.CTkFrame(insp_card, fg_color="#100e12", corner_radius=0, height=36)
        insp_bar.pack(fill="x")
        insp_bar.pack_propagate(False)
        self._s4_insp_tabs = {}
        self._s4_insp_seg = ctk.CTkSegmentedButton(
            insp_bar, values=["Phụ đề", "Âm lượng", "Logo/Nền", "Watermark", "Overlay"],
            height=26, corner_radius=7, font=("Segoe UI", 9, "bold"),
            fg_color="#1b181f",
            selected_color="#1C6E5B", selected_hover_color="#248770",
            unselected_color="#1b181f", unselected_hover_color="#2b2632",
            text_color=C["text"],
            command=self._s4_switch_inspector,
        )
        self._s4_insp_seg.pack(fill="x", padx=6, pady=5)
        ctk.CTkFrame(insp_card, height=1, fg_color=C["border"], corner_radius=0).pack(fill="x")

        settings_scroll_outer, settings_scroll = _make_scrollable_frame(insp_card, fg_color="transparent")
        settings_scroll_outer.pack(fill="both", expand=True, padx=4, pady=4)
        self._s4_insp_canvas = settings_scroll_outer._vmp_scroll_canvas
        self._scrollable_canvases.append(settings_scroll_outer._vmp_scroll_canvas)

        ss = ctk.CTkFrame(settings_scroll, fg_color="transparent")
        ss.pack(fill="x", pady=(0, 4))
        self._s4_insp_tabs["Phụ đề"] = ss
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

        # ── Tab Inspector: 🔊 Âm lượng (độc lập cho Video gốc & Voiceover) ─────
        vol_tab = ctk.CTkFrame(settings_scroll, fg_color="transparent")
        self._s4_insp_tabs["Âm lượng"] = vol_tab
        _sec(vol_tab, "🔊 ÂM LƯỢNG VIDEO & VOICE")

        # — Khối 1: Âm lượng Video (âm gốc) —
        orig_box = _card(vol_tab, corner_radius=10, fg_color=C["card2"], border_color=C["border"])
        orig_box.pack(fill="x", padx=6, pady=(0, 8))
        orig_hdr = ctk.CTkFrame(orig_box, fg_color="transparent")
        orig_hdr.pack(fill="x", padx=10, pady=(8, 2))
        self._s4_orig_muted = False
        def _toggle_orig_mute():
            self._s4_orig_muted = not self._s4_orig_muted
            self._s4_orig_mute_btn.configure(
                text="🔇" if self._s4_orig_muted else "🔊",
                fg_color="#4a232b" if self._s4_orig_muted else C["card"],
                text_color=C["red"] if self._s4_orig_muted else C["accent"],
            )
            if hasattr(self, "_tl_panel"):
                self._tl_panel.set_volume(0.0 if self._s4_orig_muted else self._s4_mix.get())
            if hasattr(self, "_tl_widget"):
                self._tl_widget.set_track_mixer("video", muted=self._s4_orig_muted)
        self._s4_orig_mute_btn = ctk.CTkButton(
            orig_hdr, text="🔊", width=30, height=24, corner_radius=6,
            fg_color=C["card"], hover_color=C["border"], text_color=C["accent"],
            font=("Segoe UI", 12), command=_toggle_orig_mute,
        )
        self._s4_orig_mute_btn.pack(side="left", padx=(0, 6))
        ctk.CTkLabel(orig_hdr, text="Video (âm gốc)", font=("Segoe UI", 11, "bold"),
                     text_color=C["text"]).pack(side="left")
        _init_orig_vol = float(self.cfg.get("orig_volume", self.cfg.get("mix_ratio", 0.4)))
        def _on_orig_vol(v):
            if self._s4_orig_muted and v > 0:
                self._s4_orig_muted = False
                self._s4_orig_mute_btn.configure(text="🔊", fg_color=C["card"], text_color=C["accent"])
            if hasattr(self, "_tl_panel"):
                self._tl_panel.set_volume(float(v))
            if hasattr(self, "_tl_widget"):
                self._tl_widget.set_track_mixer("video", volume=float(v), muted=self._s4_orig_muted)
        _orig_sl_wrap = ctk.CTkFrame(orig_box, fg_color="transparent")
        _orig_sl_wrap.pack(fill="x", padx=10)
        _, self._s4_mix, self._s4_mix_lbl = _slider_card(
            _orig_sl_wrap, "Âm lượng gốc", 0.0, 2.0, _init_orig_vol,
            number_of_steps=40, fmt="{:.0%}", color=C["blue"],
            on_change=_on_orig_vol,
        )
        orig_presets = ctk.CTkFrame(orig_box, fg_color="transparent")
        orig_presets.pack(fill="x", padx=10, pady=(0, 8))
        for p in (0, 20, 40, 100, 150):
            ctk.CTkButton(
                orig_presets, text=f"{p}%", width=48, height=22, corner_radius=6,
                fg_color=C["card"], hover_color=C["border"],
                text_color=C["text2"], font=("Consolas", 9, "bold"),
                command=lambda pv=p/100.0: (
                    self._s4_mix.set(pv),
                    self._s4_mix_lbl.configure(text=f"{pv:.0%}"),
                    _on_orig_vol(pv),
                ),
            ).pack(side="left", padx=(0, 4))

        # — Khối 2: Âm lượng Voice (lồng tiếng / TTS) —
        voice_box = _card(vol_tab, corner_radius=10, fg_color=C["card2"], border_color=C["border"])
        voice_box.pack(fill="x", padx=6, pady=(0, 8))
        voice_hdr = ctk.CTkFrame(voice_box, fg_color="transparent")
        voice_hdr.pack(fill="x", padx=10, pady=(8, 2))
        self._s4_voice_muted = False
        def _toggle_voice_mute():
            self._s4_voice_muted = not self._s4_voice_muted
            self._s4_voice_mute_btn.configure(
                text="🔇" if self._s4_voice_muted else "🔊",
                fg_color="#4a232b" if self._s4_voice_muted else C["card"],
                text_color=C["red"] if self._s4_voice_muted else C["pink"],
            )
            if hasattr(self, "_tl_widget"):
                self._tl_widget.set_track_mixer("audio", muted=self._s4_voice_muted)
        self._s4_voice_mute_btn = ctk.CTkButton(
            voice_hdr, text="🔊", width=30, height=24, corner_radius=6,
            fg_color=C["card"], hover_color=C["border"], text_color=C["pink"],
            font=("Segoe UI", 12), command=_toggle_voice_mute,
        )
        self._s4_voice_mute_btn.pack(side="left", padx=(0, 6))
        ctk.CTkLabel(voice_hdr, text="Voice (lồng tiếng)", font=("Segoe UI", 11, "bold"),
                     text_color=C["text"]).pack(side="left")
        _init_voice_vol = float(self.cfg.get("voice_volume", 1.0))
        def _on_voice_vol(v):
            if self._s4_voice_muted and v > 0:
                self._s4_voice_muted = False
                self._s4_voice_mute_btn.configure(text="🔊", fg_color=C["card"], text_color=C["pink"])
            if hasattr(self, "_tl_widget"):
                self._tl_widget.set_track_mixer("audio", volume=float(v), muted=self._s4_voice_muted)
        _voice_sl_wrap = ctk.CTkFrame(voice_box, fg_color="transparent")
        _voice_sl_wrap.pack(fill="x", padx=10)
        _, self._s4_voice_vol, self._s4_voice_vol_lbl = _slider_card(
            _voice_sl_wrap, "Âm lượng giọng đọc", 0.0, 2.0, _init_voice_vol,
            number_of_steps=40, fmt="{:.0%}", color=C["pink"],
            on_change=_on_voice_vol,
        )
        voice_presets = ctk.CTkFrame(voice_box, fg_color="transparent")
        voice_presets.pack(fill="x", padx=10, pady=(0, 8))
        for p in (50, 80, 100, 130, 160):
            ctk.CTkButton(
                voice_presets, text=f"{p}%", width=48, height=22, corner_radius=6,
                fg_color=C["card"], hover_color=C["border"],
                text_color=C["text2"], font=("Consolas", 9, "bold"),
                command=lambda pv=p/100.0: (
                    self._s4_voice_vol.set(pv),
                    self._s4_voice_vol_lbl.configure(text=f"{pv:.0%}"),
                    _on_voice_vol(pv),
                ),
            ).pack(side="left", padx=(0, 4))

        self._s4_keep = ctk.CTkCheckBox(vol_tab, text="Giữ âm gốc của video khi xuất", fg_color=C["blue"], font=("Arial", 10))
        if self.cfg.get("keep_orig_audio", True): self._s4_keep.select()
        self._s4_keep.pack(padx=10, pady=(2, 4), anchor="w")
        ctk.CTkLabel(
            vol_tab,
            text="💡 Kéo lên trên 100% để khuếch đại (tối đa 200%), hoặc bấm 🔊 để tắt tiếng nhanh.\n"
                 "Âm lượng áp dụng chính xác khi bấm Xuất video (không bị tự giảm nhỏ khi trộn).",
            font=("Arial", 9), text_color=C["dim"], justify="left", wraplength=310,
        ).pack(anchor="w", padx=10, pady=(0, 6))

        ls = ctk.CTkFrame(settings_scroll, fg_color="transparent")
        self._s4_insp_tabs["Logo/Nền"] = ls
        _sec(ls, "🖼 LOGO & NỀN")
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
        ra = ctk.CTkFrame(ls, fg_color="transparent"); ra.pack(fill="x", padx=10, pady=(2, 3))
        ctk.CTkLabel(ra, text="Hiệu ứng Logo:", font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(0, 6))
        self._s4_logo_anim = ctk.CTkOptionMenu(
            ra, values=["none", "fade", "slide_up", "slide_down", "slide_left", "slide_right", "bounce"],
            width=125, height=24, font=("Segoe UI", 10),
            fg_color=C["card2"], button_color=C["border"],
        )
        self._s4_logo_anim.set(self.cfg.get("logo_anim", "none"))
        self._s4_logo_anim.pack(side="left")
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

        # ── Watermark chữ ─────────────────────────────────────────────────────
        wmc = ctk.CTkFrame(settings_scroll, fg_color="transparent")
        self._s4_insp_tabs["Watermark"] = wmc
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
        toc = ctk.CTkFrame(settings_scroll, fg_color="transparent")
        self._s4_insp_tabs["Overlay"] = toc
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

        tor5 = ctk.CTkFrame(toc, fg_color="transparent"); tor5.pack(fill="x", padx=10, pady=3)
        ctk.CTkLabel(tor5, text="Chuyển động:", font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(0, 6))
        self._s4_to_anim = ctk.CTkOptionMenu(
            tor5, values=["fade", "none", "slide_up", "slide_down", "slide_left", "bounce"],
            width=125, height=24, font=("Segoe UI", 10),
            fg_color=C["card2"], button_color=C["border"],
        )
        self._s4_to_anim.set("fade")
        self._s4_to_anim.pack(side="left")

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

        # Mở mặc định tab Inspector "Phụ đề"
        self._s4_insp_seg.set("Phụ đề")
        self._s4_switch_inspector("Phụ đề")

        # ── Timeline widget (chiếm phần lớn không gian bên dưới) ────────────────
        self._tl_widget = TimelineWidget(
            right, on_change=self._tl_on_change,
            on_select=self._tl_on_select, on_seek=self._tl_on_seek,
            on_mixer_change=self._tl_on_mixer_change,
            ffmpeg_path=self.cfg.get("ffmpeg_path", "ffmpeg"),
        )
        self._tl_widget.pack(fill="both", expand=True)
        self._tl_widget.set_track_mixer("video", volume=float(self._s4_mix.get()), muted=self._s4_orig_muted)
        self._tl_widget.set_track_mixer("audio", volume=float(self._s4_voice_vol.get()), muted=self._s4_voice_muted)

        # Nút "Lưu SRT đã chỉnh" & "Thêm Clip B-roll" trên thanh công cụ Timeline
        self._tl_widget.add_toolbar_button("✓ Lưu SRT", self._tl_apply_to_step4, width=88,
                                           fg_color="#2C2F36", hover_color="#3A3E47",
                                           text_color="#E5E7EB", border_width=1,
                                           border_color="#4A4E58")
        self._tl_widget.add_toolbar_button("＋ Thêm Clip", self._tl_add_video_clips, width=96,
                                           fg_color="#2C2F36", hover_color="#3A3E47",
                                           text_color="#CCCCCC", border_width=1,
                                           border_color="#4A4E58")
        self._tl_widget.add_toolbar_button("🔊 +SFX", self._tl_open_sfx_dialog, width=78,
                                           fg_color="#2C2F36", hover_color="#3A3E47",
                                           text_color="#CCCCCC", border_width=1,
                                           border_color="#4A4E58")

        self._tl_render_preview()

    # ── Render & Timeline tab logic ──────────────────────────────────────────

    def _s4_switch_inspector(self, tab_name: str):
        """Chuyển tab Inspector bên phải kiểu CapCut (Phụ đề / Logo/Nền / Watermark / Overlay)."""
        tabs = getattr(self, "_s4_insp_tabs", {})
        for k, f in tabs.items():
            if k == tab_name:
                f.pack(fill="x", pady=(0, 4))
            else:
                f.pack_forget()
        cv = getattr(self, "_s4_insp_canvas", None)
        if cv is not None:
            try:
                cv.update_idletasks()
                cv.yview_moveto(0)
                cv.configure(scrollregion=cv.bbox("all"))
            except Exception:
                pass

    def _tl_on_change(self, clips):
        n_sub = sum(1 for c in clips if c.track == "subtitle")
        self._s4_log(f"✎ Timeline thay đổi — {n_sub} dòng phụ đề.")
        self._tl_sync_sub_to_player()

    def _tl_on_mixer_change(self, track: str, volume: float, muted: bool):
        """Đồng bộ Mixer trên Timeline sang Inspector Âm lượng & VLC Preview."""
        if track == "video":
            self._s4_orig_muted = muted
            self._s4_orig_mute_btn.configure(
                text="🔇" if muted else "🔊",
                fg_color="#4a232b" if muted else C["card"],
                text_color=C["red"] if muted else C["accent"],
            )
            self._s4_mix.set(volume)
            self._s4_mix_lbl.configure(text=f"{volume:.0%}")
            if hasattr(self, "_tl_panel"):
                self._tl_panel.set_volume(0.0 if muted else volume)
        elif track == "audio":
            self._s4_voice_muted = muted
            self._s4_voice_mute_btn.configure(
                text="🔇" if muted else "🔊",
                fg_color="#4a232b" if muted else C["card"],
                text_color=C["red"] if muted else C["pink"],
            )
            self._s4_voice_vol.set(volume)
            self._s4_voice_vol_lbl.configure(text=f"{volume:.0%}")
        elif track == "bgm":
            self.cfg["bgm_volume"] = round(0.0 if muted else volume, 2)

    def _tl_add_video_clips(self):
        """Thêm một hoặc nhiều clip Video / B-roll nối tiếp vào Timeline."""
        paths = filedialog.askopenfilenames(
            title="Chọn clip Video / B-roll để ghép",
            filetypes=[("Video", "*.mp4 *.mkv *.mov *.avi *.webm")],
            parent=self,
        )
        _focus_after(self)
        if not paths:
            return
        if not self._s4_video.get().strip():
            self._s4_video.set(paths[0])
            self._tl_load_video(paths[0])
            paths = paths[1:]
        if not paths:
            return
        def _run():
            ffprobe = self.cfg.get("ffprobe_path", "ffprobe")
            for p in paths:
                dur = _get_duration(ffprobe, p)
                if dur <= 0:
                    dur = 5.0
                self.after(0, lambda p=p, dur=dur: (
                    self._tl_widget.add_video_clip(
                        os.path.basename(p), dur, path=p,
                        transition="fade", transition_dur=0.5,
                    ),
                    self._s4_log(f"➕ Đã thêm clip: {os.path.basename(p)} ({dur:.1f}s)")
                ))
        threading.Thread(target=_run, daemon=True).start()

    def _tl_open_sfx_dialog(self):
        """Mở hộp thoại Kho hiệu ứng âm thanh (SFX) để nghe thử và chèn vào Timeline."""
        import sfx_library
        items = sfx_library.list_sfx_files()
        dlg = ctk.CTkToplevel(self)
        dlg.title("Kho Hiệu Ứng Âm Thanh (SFX)")
        dlg.geometry("460x380")
        dlg.configure(fg_color=C["bg"])
        dlg.grab_set()

        ctk.CTkLabel(
            dlg, text=f"🔊  Chọn SFX chèn tại Playhead ({_tl_ts_short(self._tl_widget._playhead)})",
            font=("Segoe UI", 12, "bold"), text_color=C["text"],
        ).pack(anchor="w", padx=14, pady=(12, 6))

        lst_frame = ctk.CTkScrollableFrame(dlg, fg_color=C["card"], corner_radius=8,
                                           border_width=1, border_color=C["border"])
        lst_frame.pack(fill="both", expand=True, padx=14, pady=(0, 10))

        def _insert_sfx(sfx_name: str, sfx_path: str):
            def _work():
                dur = _get_duration(self.cfg.get("ffprobe_path", "ffprobe"), sfx_path)
                if dur <= 0:
                    dur = 0.5
                self.after(0, lambda: (
                    self._tl_widget.add_sfx_clip(sfx_name, dur, sfx_path),
                    self._s4_log(f"🔊 Đã chèn SFX: {sfx_name} ({dur:.2f}s)"),
                    dlg.destroy(),
                ))
            threading.Thread(target=_work, daemon=True).start()

        for s_name, s_path in items:
            row = ctk.CTkFrame(lst_frame, fg_color=C["card2"], corner_radius=6)
            row.pack(fill="x", padx=6, pady=3)
            ctk.CTkLabel(row, text=f"🎵  {s_name}", font=("Segoe UI", 11),
                         text_color=C["text"]).pack(side="left", padx=10, pady=6)
            ctk.CTkButton(
                row, text="➕ Chèn", width=70, height=26, corner_radius=6,
                fg_color=C["run"], hover_color=C["run_h"], text_color="#ffffff",
                command=lambda n=s_name, p=s_path: _insert_sfx(n, p),
            ).pack(side="right", padx=(4, 8), pady=4)
            ctk.CTkButton(
                row, text="▶ Nghe", width=64, height=26, corner_radius=6,
                fg_color=C["pick"], hover_color=C["pick_h"], text_color=C["text2"],
                command=lambda p=s_path: sfx_library.preview_sfx(p),
            ).pack(side="right", padx=2, pady=4)

        def _pick_custom():
            p = filedialog.askopenfilename(
                title="Chọn file SFX",
                filetypes=[("Audio", "*.wav *.mp3 *.ogg *.m4a *.aac")],
                parent=dlg,
            )
            if p:
                _insert_sfx(os.path.basename(p), p)

        bot = ctk.CTkFrame(dlg, fg_color="transparent")
        bot.pack(fill="x", padx=14, pady=(0, 12))
        ctk.CTkButton(bot, text="📂 Chọn file ngoài...", height=30,
                      fg_color=C["pick"], hover_color=C["pick_h"],
                      command=_pick_custom).pack(side="left")
        ctk.CTkButton(bot, text="Đóng", width=80, height=30,
                      fg_color=C["card2"], hover_color=C["border"],
                      command=dlg.destroy).pack(side="right")

    def _tl_on_select(self, clip):
        """Callback từ TimelineWidget khi chọn clip hoặc dời playhead — cập nhật preview."""
        self._tl_preview_clip = clip
        p = getattr(self, "_tl_panel", None)
        if p is not None and not p.edit_mode:
            # Chế độ phát video: click clip phụ đề -> tua tới đầu clip
            # (bỏ qua khi đang kéo ruler — lúc đó on_seek đã tua đúng chỗ).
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
            self._tl_render_preview()
        self._s4_log(f"📥 {kind}: {os.path.basename(path)}")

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

    def _tl_on_play_time(self, t: float):
        """Player đang phát -> playhead chạy theo (cập nhật nhẹ, không vẽ lại cả timeline)."""
        # Đang kéo playhead bằng chuột thì KHÔNG để nhịp phát ghi đè (VLC tua trễ vài
        # chục ms -> playhead bị giật về chỗ cũ, tưởng như không kéo về trước được).
        if getattr(self._tl_widget, "_scrubbing", False):
            return
        self._tl_widget.move_playhead(t)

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
        self._s4_log(f"🖼 Khung xuất: {ratio} ({'1920x1080' if ratio == '16:9' else '1080x1920'})"
                     + (" — đang bật 'Giữ nguyên tỉ lệ gốc' nên tỉ lệ này không áp dụng."
                        if bool(self._s4_keep_res.get()) else ""))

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
        """Xuất phụ đề hiện tại của Timeline ra SRT tạm cho VLC hiển thị khi phát
        (debounce 0.5s; đổi tên file mỗi lần để VLC không dùng bản cache cũ)."""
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
                tmp = os.path.join(tempfile.gettempdir(), f"vmp_tl_sub_preview_{self._tl_sub_sync_n}.srt")
                if self._tl_widget.export_srt(tmp):
                    p.set_subtitle_file(tmp)
            except Exception:
                pass
        self._tl_sub_sync_job = self.after(500, _do)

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
            self.after(0, lambda: (
                self._tl_widget.set_video(os.path.basename(path), dur, path=path),
                self._s4_log(f"✔ Video: {os.path.basename(path)} ({dur:.1f}s)")
            ))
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
                self._tl_widget.set_audio(os.path.basename(path), dur, path=path),
                self._s4_log(f"✔ Audio: {os.path.basename(path)} ({dur:.1f}s)")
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
        except Exception as e:
            self._s4_log(f"❌ Lỗi đọc SRT: {e}")

    def _tl_sync_all(self):
        """Đồng bộ lại Timeline từ các ô Video/SRT/Audio hiện tại (phòng khi gõ tay path)."""
        video = self._s4_video.get().strip()
        srt   = self._s4_srt.get().strip()
        audio = self._s4_audio.get().strip()
        if not any([video, srt, audio]):
            self._s4_log("⚠ Chưa có video/SRT/audio nào để đồng bộ.")
            return
        if video: self._tl_load_video(video)
        if audio: self._tl_load_audio(audio)
        if srt:   self._tl_load_srt(srt)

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

    def _tl_redraw_canvas(self):
        """Vẽ canvas: nền màu / khung hình video (nếu đã có) + chữ phụ đề đè lên.
        Hàm này KHÔNG gọi ffmpeg — chỉ vẽ lại từ dữ liệu đã có sẵn, nên gọi
        thoải mái mỗi khi đổi font/màu/vị trí mà không lo giật lag."""
        cv = self._tl_preview_cv
        cv.delete("all")
        PW = int(cv["width"]); PH = int(cv["height"])

        bg_hex = (self._s4_bg.get().strip() or "3a3a3a").lstrip("#")
        bg_color = f"#{bg_hex}" if len(bg_hex) == 6 else "#3a3a3a"
        try:
            cv.create_rectangle(0, 0, PW, PH, fill=bg_color, outline="")
        except Exception:
            cv.create_rectangle(0, 0, PW, PH, fill="#3a3a3a", outline="")

        # Vẽ khung hình video thật (nếu đã trích được) - fit-contain giữ tỉ lệ
        # gốc, letterbox 2 bên nếu video không đúng 9:16.
        if self._tl_frame_img is not None:
            try:
                img = self._tl_frame_img
                iw, ih = img.size
                scale = min(PW / iw, PH / ih)
                nw, nh = max(1, int(iw * scale)), max(1, int(ih * scale))
                resized = img.resize((nw, nh), Image.LANCZOS)
                self._tl_frame_photo = ImageTk.PhotoImage(resized)
                cv.create_image(PW // 2, PH // 2, image=self._tl_frame_photo, anchor="center")
            except Exception:
                pass  # anh loi thi cu hien nen mau, khong crash UI

        # ── Logo: khung placeholder kéo thả (Giai đoạn 3) ───────────────────
        # Vẽ độc lập với việc có đang chọn clip phụ đề hay không, để có thể
        # kéo vị trí logo bất cứ lúc nào đang ở preset "custom".
        self._tl_logo_bbox = None
        if hasattr(self, "_s4_logo_pos") and self._s4_logo_pos.get() == "custom":
            lx = self._tl_logo_pos_free["x"] / 100.0 * PW
            ly = self._tl_logo_pos_free["y"] / 100.0 * PH
            try:
                lw = max(24, int(PW * float(self._s4_logo_sl.get())))
            except Exception:
                lw = 60
            lh = max(18, int(lw * 0.5))
            x0, y0, x1, y1 = lx - lw / 2, ly - lh / 2, lx + lw / 2, ly + lh / 2
            self._tl_logo_bbox = (x0, y0, x1, y1)
            cv.create_rectangle(x0, y0, x1, y1, outline=C["purple"], width=2, dash=(4, 3), fill="")
            cv.create_text(lx, ly, text="LOGO", fill=C["purple"], font=("Arial", 9, "bold"))
            for hx, hy in [(x0, y0), (x1, y0), (x0, y1), (x1, y1)]:
                cv.create_oval(hx - 4, hy - 4, hx + 4, hy + 4, fill=C["purple"], outline="")

        clip = self._tl_preview_clip
        self._tl_sub_bbox = None
        if clip is None or clip.track != "subtitle":
            return

        font_name = self._s4_font.get() or "Cordelia"
        try:
            size_pt = int(self._s4_size_var.get())
        except Exception:
            size_pt = 28
        scale   = PW / float(self._tl_out_size()[0])
        px_size = max(8, int(size_pt * scale * 2.0))

        primary = self._s4_pc.get() or "#FFFFFF"
        outline = self._s4_oc.get() or "#000000"
        bold    = bool(self._s4_bold.get())

        align_label = self._s4_align.get()
        free_mode = align_label.startswith("5")
        if free_mode:               # tự do (kéo thả) — neo giữa-dưới tại điểm đã kéo
            anchor  = "s"
            x       = self._tl_sub_pos["x"] / 100.0 * PW
            y       = self._tl_sub_pos["y"] / 100.0 * PH
            justify = "center"
        elif align_label.startswith("8"):       # giữa - trên
            anchor, x, y, justify = "n", PW // 2, 8, "center"
        elif align_label.startswith("1"):     # trái - dưới
            anchor, x, y, justify = "sw", 6, PH - 8, "left"
        elif align_label.startswith("3"):     # phải - dưới
            anchor, x, y, justify = "se", PW - 6, PH - 8, "right"
        else:                                  # giữa - dưới (mặc định)
            anchor, x, y, justify = "s", PW // 2, PH - 8, "center"

        fnt  = (font_name, px_size, "bold" if bold else "normal")
        text = clip.text or "(trống)"

        # Đo bbox chữ trước (item tạm, xoá ngay) để vẽ nền phía sau đúng thứ tự
        # (nền dưới cùng → viền chữ → chữ chính đè lên trên).
        if hasattr(self, "_s4_bgbox") and bool(self._s4_bgbox.get()):
            _probe_id = cv.create_text(x, y, text=text, font=fnt, anchor=anchor,
                                        width=PW - 12, justify=justify)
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
                           anchor=anchor, width=PW - 12, justify=justify)
        text_id = cv.create_text(x, y, text=text, fill=primary, font=fnt,
                       anchor=anchor, width=PW - 12, justify=justify)

        if free_mode:
            bbox = cv.bbox(text_id)
            if bbox:
                pad = 6
                x0, y0, x1, y1 = bbox[0] - pad, bbox[1] - pad, bbox[2] + pad, bbox[3] + pad
                self._tl_sub_bbox = (x0, y0, x1, y1)
                cv.create_rectangle(x0, y0, x1, y1, outline=C["purple"], width=2, dash=(4, 3), fill="")
                for hx, hy in [(x0, y0), (x1, y0), (x0, y1), (x1, y1)]:
                    cv.create_oval(hx - 4, hy - 4, hx + 4, hy + 4, fill=C["purple"], outline="")

    # ── Kéo thả tự do (Giai đoạn 3): mouse handlers cho self._tl_preview_cv ──
    def _tl_drag_start(self, event):
        self._tl_drag_target = None
        if self._tl_sub_bbox:
            x0, y0, x1, y1 = self._tl_sub_bbox
            if x0 <= event.x <= x1 and y0 <= event.y <= y1:
                self._tl_drag_target = "sub"
                return
        if self._tl_logo_bbox:
            x0, y0, x1, y1 = self._tl_logo_bbox
            if x0 <= event.x <= x1 and y0 <= event.y <= y1:
                self._tl_drag_target = "logo"
                return

    def _tl_drag_move(self, event):
        if not self._tl_drag_target:
            return
        cv = self._tl_preview_cv
        PW = int(cv["width"]); PH = int(cv["height"])
        x_pct = max(0.0, min(100.0, event.x / PW * 100.0))
        y_pct = max(0.0, min(100.0, event.y / PH * 100.0))
        if self._tl_drag_target == "sub":
            self._tl_sub_pos["x"] = x_pct
            self._tl_sub_pos["y"] = y_pct
        else:
            self._tl_logo_pos_free["x"] = x_pct
            self._tl_logo_pos_free["y"] = y_pct
        self._tl_redraw_canvas()

    def _tl_drag_end(self, event):
        if not self._tl_drag_target:
            return
        target = self._tl_drag_target
        self._tl_drag_target = None
        # Lưu vào config: dùng lúc render (_s4_run) + giữ lại giữa các lần mở app.
        if target == "sub":
            self.cfg["sub_pos_x_pct"] = self._tl_sub_pos["x"]
            self.cfg["sub_pos_y_pct"] = self._tl_sub_pos["y"]
            self.cfg["sub_free_pos"]  = True
        else:
            self.cfg["logo_pos_x_pct"] = self._tl_logo_pos_free["x"]
            self.cfg["logo_pos_y_pct"] = self._tl_logo_pos_free["y"]
        try:
            save_config(self.cfg)
        except Exception:
            pass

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

        # ── Bố cục ngang 2 cột: trái (① Nội dung + ② Giọng TTS), phải (③ Ảnh + Xuất video)
        cols = ctk.CTkFrame(tab, fg_color="transparent")
        cols.pack(fill="both", expand=True, padx=8, pady=(2, 8))
        cols.grid_columnconfigure(0, weight=1, uniform="sv")
        cols.grid_columnconfigure(1, weight=1, uniform="sv")
        cols.grid_rowconfigure(0, weight=1)

        left_col = ctk.CTkFrame(cols, fg_color="transparent")
        left_col.grid(row=0, column=0, sticky="nsew", padx=(0, 4))
        left_col.grid_rowconfigure(0, weight=1)
        left_col.grid_rowconfigure(1, weight=0)
        left_col.grid_columnconfigure(0, weight=1)

        # ── ① Nhập nội dung ──────────────────────────────────────────────
        c1 = _card(left_col); c1.grid(row=0, column=0, sticky="nsew", pady=(0, 6))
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
                                        border_width=1, wrap="word")
        self._sv_text.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self._sv_text.bind("<KeyRelease>", self._sv_update_wordcount)

        # ── ② Chọn giọng đọc (TTS) ───────────────────────────────────────
        c2 = _card(left_col); c2.grid(row=1, column=0, sticky="ew")
        _sec(c2, "② Chọn giọng đọc (TTS)")
        ctk.CTkLabel(
            c2, text="Dùng chung engine với Dựng → Giọng (server/API key đã cấu hình).",
            font=("Arial", 9), text_color=C["dim"], wraplength=520, justify="left"
        ).pack(anchor="w", padx=12, pady=(0, 4))

        er = ctk.CTkFrame(c2, fg_color="transparent"); er.pack(fill="x", padx=10, pady=4)
        ctk.CTkLabel(er, text="Engine:", font=("Arial", 11), text_color=C["muted"], width=58).pack(side="left")
        self._sv_engine = ctk.CTkComboBox(
            er, values=list(TTS_ENGINES.keys()), width=130,
            fg_color=C["bg"], border_color=C["border"], command=self._sv_on_engine
        )
        self._sv_engine.set(self.cfg.get("tts_engine", "edge"))
        self._sv_engine.pack(side="left", padx=4)

        _default_eng = self.cfg.get("tts_engine", "edge")
        ctk.CTkLabel(er, text="Giọng:", font=("Arial", 11), text_color=C["muted"]).pack(side="left", padx=(10, 4))
        self._sv_voice = ctk.CTkComboBox(
            er, values=VOICES_PER_ENGINE.get(_default_eng, VOICES), width=165,
            fg_color=C["bg"], border_color=C["border"]
        )
        self._sv_voice.set(self.cfg.get("voice_id", "vi-VN-HoaiMyNeural"))
        self._sv_voice.pack(side="left", fill="x", expand=True, padx=4)

        mc = ctk.CTkFrame(c2, fg_color="transparent"); mc.pack(fill="x", padx=10, pady=(2, 10))
        ctk.CTkLabel(mc, text="Speed:", font=("Arial", 10), text_color=C["muted"]).pack(side="left")
        self._sv_speed = ctk.CTkComboBox(
            mc, values=["-30%", "-20%", "-10%", "+0%", "+10%", "+20%", "+30%"],
            width=82, fg_color=C["bg"], border_color=C["border"]
        )
        self._sv_speed.set(self.cfg.get("voice_speed", "+0%"))
        self._sv_speed.pack(side="left", padx=(4, 12))

        # Tự kích hoạt load danh sách giọng ngay khi build tab — nếu không gọi
        # tay ở đây, combobox chỉ hiện danh sách TĨNH mặc định (không phải
        # danh sách giọng THẬT từ OmniVoice server) cho tới khi người dùng tự
        # tay bấm lại vào ô Engine, vì CTkComboBox chỉ fire `command` khi
        # NGƯỜI DÙNG chọn lại, không fire khi code tự gọi .set().
        self._sv_on_engine()

        ctk.CTkLabel(mc, text="Tối đa ký tự/dòng:", font=("Arial", 10),
                     text_color=C["muted"]).pack(side="left")
        self._sv_max_chars = ctk.CTkEntry(mc, width=48, fg_color=C["bg"], border_color=C["border"],
                                           font=("Consolas", 10))
        self._sv_max_chars.insert(0, "100")
        self._sv_max_chars.pack(side="left", padx=(4, 12))
        ctk.CTkLabel(mc, text="Lặng (ms):", font=("Arial", 10),
                     text_color=C["muted"]).pack(side="left")
        self._sv_gap_ms = ctk.CTkEntry(mc, width=48, fg_color=C["bg"], border_color=C["border"],
                                        font=("Consolas", 10))
        self._sv_gap_ms.insert(0, "300")
        self._sv_gap_ms.pack(side="left", padx=4)

        # ── ③ Ảnh + Xuất video (cột phải) ────────────────────────────────
        c3 = _card(cols); c3.grid(row=0, column=1, sticky="nsew", padx=(4, 0))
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
                                           border_width=1, height=90)
        self._sv_img_box.pack(fill="x", padx=10, pady=(0, 6))
        self._sv_img_refresh_list()

        fmf = ctk.CTkFrame(c3, fg_color="transparent")
        fmf.pack(fill="x", padx=10, pady=(0, 4))
        ctk.CTkLabel(fmf, text="Khung ảnh:", font=("Arial", 10), text_color=C["muted"]).pack(side="left", padx=(0, 6))
        self._sv_fit_mode = ctk.CTkComboBox(
            fmf, values=["Cắt lấp đầy (Crop 9:16)", "Vừa khung + nền màu (Pad)"],
            width=195, height=26, fg_color=C["bg"], border_color=C["border"]
        )
        self._sv_fit_mode.set("Cắt lấp đầy (Crop 9:16)")
        self._sv_fit_mode.pack(side="left")
        self._sv_ken_burns = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(fmf, text="Ken Burns", variable=self._sv_ken_burns,
                         font=("Arial", 11)).pack(side="left", padx=(12, 0))

        ctk.CTkLabel(
            c3, text="Style phụ đề / logo / bitrate dùng chung cấu hình đã đặt ở Dựng → Dựng video.",
            font=("Arial", 9), text_color=C["dim"], wraplength=520, justify="left"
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
        vkey = self.cfg.get("tts_api_key", "")
        engine_kwargs = dict(
            az_key=vkey if eng == "azure" else "",
            az_voice=voice,
            el_key=vkey if eng == "elevenlabs" else "",
            el_voice_id=voice,
            omnivoice_url=self.cfg.get("omnivoice_url", DEFAULT_OMNIVOICE_URL) if eng == "omnivoice" else DEFAULT_OMNIVOICE_URL,
            api_key=self.cfg.get("omnivoice_api_key", "") if eng == "omnivoice" else "",
            piper_exe=self.cfg.get("tts_api_key", "") if eng == "piper" else DEFAULT_PIPER_EXE,
            vbee_app_id=self._s3_vbee_appid.get().strip() if eng == "vbee" and hasattr(self, "_s3_vbee_appid") else "",
            vbee_token=self._s3_vbee_token.get().strip() if eng == "vbee" and hasattr(self, "_s3_vbee_token") else "",
            vbee_mode=("realtime" if getattr(self, "_s3_vbee_mode", None) and self._s3_vbee_mode.get() == "Realtime" else "batch") if eng == "vbee" else "realtime",
        )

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

    # ══════════════════════════════════════════════════════════════════
    # ✂️ Cắt Short — Long-to-Short Auto Clipper
    # ══════════════════════════════════════════════════════════════════

    def _build_long_to_short_tab(self):
        tab = self._page("✂️ Cắt Short")
        self._l2s_video = ctk.StringVar()
        self._l2s_srt = ctk.StringVar()
        self._l2s_outdir = ctk.StringVar()
        self._l2s_highlights: list[long_to_short.HighlightSegment] = []
        self._l2s_full_srt = ""
        self._l2s_cancel = False
        self._l2s_last_outdir = ""
        self._l2s_row_vars: list[tuple[ctk.BooleanVar, long_to_short.HighlightSegment]] = []

        ctk.CTkLabel(
            tab,
            text="Đưa video Podcast / Livestream / Review dài vào → Whisper nhận diện → AI chọn cao trào → Tự cắt nhiều clip 30–60s chuẩn 9:16 kèm phụ đề.",
            font=("Arial", 12), text_color=C["muted"],
        ).pack(anchor="w", padx=10, pady=(8, 4))

        _file_row(tab, "VIDEO DÀI", self._l2s_video, [("Video", "*.mp4 *.mkv *.mov *.avi *.webm")], log_fn=lambda m: self._l2s_log(m))

        # Tuỳ chọn SRT sẵn có + thư mục xuất
        io_card = _card(tab); io_card.pack(fill="x", padx=8, pady=4)
        r_srt = ctk.CTkFrame(io_card, fg_color="transparent"); r_srt.pack(fill="x", padx=10, pady=(6, 3))
        ctk.CTkLabel(r_srt, text="SRT có sẵn (tuỳ chọn):", width=140, anchor="w", font=("Arial", 11), text_color=C["muted"]).pack(side="left")
        ctk.CTkEntry(r_srt, textvariable=self._l2s_srt, fg_color=C["bg"], border_color=C["border"],
                     placeholder_text="Để trống để tự chạy Whisper STT").pack(side="left", fill="x", expand=True, padx=6)
        ctk.CTkButton(r_srt, text="📂", width=34, fg_color=C["border"], hover_color=C["card"],
                      command=lambda: (p := filedialog.askopenfilename(filetypes=[("SRT", "*.srt")], parent=self)) and (_focus_after(self), self._l2s_srt.set(p))).pack(side="left")

        r_out = ctk.CTkFrame(io_card, fg_color="transparent"); r_out.pack(fill="x", padx=10, pady=(3, 6))
        ctk.CTkLabel(r_out, text="Thư mục xuất:", width=140, anchor="w", font=("Arial", 11), text_color=C["muted"]).pack(side="left")
        ctk.CTkEntry(r_out, textvariable=self._l2s_outdir, fg_color=C["bg"], border_color=C["border"],
                     placeholder_text="(Mặc định: <tên_video>_shorts/)").pack(side="left", fill="x", expand=True, padx=6)
        ctk.CTkButton(r_out, text="📂", width=34, fg_color=C["border"], hover_color=C["card"],
                      command=lambda: (d := filedialog.askdirectory(parent=self)) and (_focus_after(self), self._l2s_outdir.set(d))).pack(side="left")

        # Tham số cắt & AI
        opt_card = _card(tab); opt_card.pack(fill="x", padx=8, pady=4)
        or1 = ctk.CTkFrame(opt_card, fg_color="transparent"); or1.pack(fill="x", padx=10, pady=6)
        ctk.CTkLabel(or1, text="Số clip:", font=("Arial", 11), text_color=C["muted"]).pack(side="left")
        self._l2s_num = ctk.CTkComboBox(or1, values=["3", "5", "8", "10", "15"], width=65, fg_color=C["bg"], border_color=C["border"])
        self._l2s_num.set("5"); self._l2s_num.pack(side="left", padx=(4, 12))

        ctk.CTkLabel(or1, text="Độ dài (giây):", font=("Arial", 11), text_color=C["muted"]).pack(side="left")
        self._l2s_min = ctk.CTkEntry(or1, width=48, fg_color=C["bg"], border_color=C["border"]); self._l2s_min.insert(0, "30")
        self._l2s_min.pack(side="left", padx=4)
        ctk.CTkLabel(or1, text="→", font=("Arial", 11), text_color=C["muted"]).pack(side="left")
        self._l2s_max = ctk.CTkEntry(or1, width=48, fg_color=C["bg"], border_color=C["border"]); self._l2s_max.insert(0, "60")
        self._l2s_max.pack(side="left", padx=(4, 12))

        ctk.CTkLabel(or1, text="Whisper:", font=("Arial", 11), text_color=C["muted"]).pack(side="left")
        self._l2s_whisper = ctk.CTkComboBox(or1, values=["tiny", "base", "small", "medium", "large"], width=95, fg_color=C["bg"], border_color=C["border"])
        self._l2s_whisper.set(self.cfg.get("whisper_model", "base")); self._l2s_whisper.pack(side="left", padx=(4, 12))
        self._l2s_stt_engine = self._make_stt_engine_box(or1, 230)
        self._l2s_stt_engine.pack(side="left", padx=(0, 12))
        self._lock_whisper_model(self._l2s_stt_engine, self._l2s_whisper)

        ctk.CTkLabel(or1, text="AI chọn cao trào:", font=("Arial", 11), text_color=C["muted"]).pack(side="left")
        self._l2s_ai = ctk.CTkComboBox(or1, values=["gemini", "deepseek", "heuristic"], width=105, fg_color=C["bg"], border_color=C["border"])
        self._l2s_ai.set("gemini"); self._l2s_ai.pack(side="left", padx=(4, 12))

        self._l2s_916 = ctk.CTkCheckBox(or1, text="Render 9:16 + Phụ đề (theo Style hiện tại)", fg_color=C["blue"], font=("Arial", 10))
        self._l2s_916.select(); self._l2s_916.pack(side="left")

        # Nút hành động
        bf = ctk.CTkFrame(tab, fg_color="transparent"); bf.pack(fill="x", padx=8, pady=4)
        self._l2s_btn_analyze = ctk.CTkButton(
            bf, text="🔍 1. Phân tích & Chọn cao trào", height=36, font=("Arial", 12, "bold"),
            fg_color=C["blue"], hover_color=C["blue_h"], command=self._l2s_analyze,
        )
        self._l2s_btn_analyze.pack(side="left", padx=(0, 6))
        self._l2s_btn_cut = ctk.CTkButton(
            bf, text="✂️ 2. Cắt các đoạn đã chọn", height=36, font=("Arial", 12, "bold"),
            fg_color=C["green"], hover_color=C["green_h"], command=self._l2s_cut_selected,
        )
        self._l2s_btn_cut.pack(side="left", padx=(0, 6))
        self._l2s_btn_auto = ctk.CTkButton(
            bf, text="🚀 Tự động Phân tích & Cắt tất cả (1-Click)", height=36, font=("Arial", 12, "bold"),
            fg_color=C["run"], hover_color=C["run_h"], command=self._l2s_auto_all,
        )
        self._l2s_btn_auto.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self._l2s_btn_stop = ctk.CTkButton(
            bf, text="⛔ Dừng", height=36, width=85, fg_color=C["red"], hover_color=C["red_h"],
            state="disabled", command=lambda: setattr(self, "_l2s_cancel", True),
        )
        self._l2s_btn_stop.pack(side="right")

        # 2 cột: Trái (Danh sách đoạn cao trào) | Phải (Log)
        split = ctk.CTkFrame(tab, fg_color="transparent"); split.pack(fill="both", expand=True, padx=8, pady=4)
        split.columnconfigure(0, weight=3); split.columnconfigure(1, weight=2)
        split.rowconfigure(0, weight=1)

        left_box = _card(split); left_box.grid(row=0, column=0, sticky="nsew", padx=(0, 4))
        _sec(left_box, "📋 DANH SÁCH ĐOẠN CAO TRÀO AI CHỌN")
        self._l2s_list_scroll = ctk.CTkScrollableFrame(left_box, fg_color=C["bg"])
        self._l2s_list_scroll.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        ctk.CTkLabel(self._l2s_list_scroll, text="(Chưa phân tích — bấm 'Phân tích & Chọn cao trào')",
                     font=("Arial", 11), text_color=C["dim"]).pack(pady=20)

        right_box = _card(split); right_box.grid(row=0, column=1, sticky="nsew", padx=(4, 0))
        _sec(right_box, "📜 NHẬT KÝ XỬ LÝ")
        self._l2s_log_box = _log_widget(right_box)
        self._l2s_log(">>> Sẵn sàng cắt Video dài thành Short 9:16.")

        self._l2s_bar, self._l2s_pct = _progress_row(tab)

    def _l2s_log(self, msg: str):
        def _w():
            self._l2s_log_box.configure(state="normal")
            self._l2s_log_box.insert("end", msg + "\n")
            self._l2s_log_box.see("end")
            self._l2s_log_box.configure(state="disabled")
        self.after(0, _w)

    def _l2s_refresh_highlights(self):
        for w in self._l2s_list_scroll.winfo_children():
            w.destroy()
        self._l2s_row_vars.clear()
        if not self._l2s_highlights:
            ctk.CTkLabel(self._l2s_list_scroll, text="Không tìm thấy đoạn cao trào nào.",
                         font=("Arial", 11), text_color=C["dim"]).pack(pady=20)
            return
        for seg in self._l2s_highlights:
            row = ctk.CTkFrame(self._l2s_list_scroll, fg_color=C["card"], corner_radius=6)
            row.pack(fill="x", padx=4, pady=3)
            var = ctk.BooleanVar(value=seg.selected)
            cb = ctk.CTkCheckBox(row, text="", variable=var, width=24, fg_color=C["green"])
            cb.pack(side="left", padx=(8, 4), pady=6)
            info = ctk.CTkFrame(row, fg_color="transparent")
            info.pack(side="left", fill="x", expand=True, pady=4, padx=(0, 8))
            ctk.CTkLabel(
                info,
                text=f"#{seg.index}  [{seg.time_range_str}]  ⭐ {seg.score:.1f}/10 — {seg.title}",
                font=("Arial", 11, "bold"), text_color=C["text"], anchor="w",
            ).pack(fill="x")
            if seg.reason or seg.hook_text:
                sub = f"Hook: {seg.hook_text}  |  {seg.reason}" if seg.hook_text else seg.reason
                ctk.CTkLabel(info, text=sub, font=("Arial", 10), text_color=C["muted"], anchor="w").pack(fill="x")
            self._l2s_row_vars.append((var, seg))

    def _l2s_set_busy(self, busy: bool):
        st = "disabled" if busy else "normal"
        self._l2s_btn_analyze.configure(state=st)
        self._l2s_btn_cut.configure(state=st)
        self._l2s_btn_auto.configure(state=st)
        self._l2s_btn_stop.configure(state="normal" if busy else "disabled")

    def _l2s_get_ai_creds(self, eng: str) -> tuple[str, str]:
        if eng == "gemini":
            key = (self._pl_gkey.get().strip() if hasattr(self, "_pl_gkey") else "") or self.cfg.get("gemini_key", "")
            return key, self.cfg.get("gemini_model", "gemini-2.0-flash")
        if eng == "deepseek":
            key = self.cfg.get("deepseek_key", "") or (self._pl_gkey.get().strip() if hasattr(self, "_pl_gkey") else "")
            return key, self.cfg.get("deepseek_model", "deepseek-chat")
        return "", ""

    def _l2s_analyze(self, auto_cut: bool = False):
        vp = self._l2s_video.get().strip()
        if not vp or not os.path.isfile(vp):
            messagebox.showwarning("Thiếu", "Chọn Video dài hợp lệ trước!")
            return
        self._l2s_cancel = False
        self._l2s_set_busy(True)
        self._l2s_bar.set(0.1); self._l2s_pct.configure(text="10%")

        eng = self._l2s_ai.get()
        api_key, model_name = self._l2s_get_ai_creds(eng)
        try: num_clips = int(self._l2s_num.get())
        except Exception: num_clips = 5
        try: min_s = int(self._l2s_min.get())
        except Exception: min_s = 30
        try: max_s = int(self._l2s_max.get())
        except Exception: max_s = 60

        stt_engine = "quan" if self._l2s_stt_engine.get().startswith("QUAN") else "whisper"
        hf_token = self.cfg.get("hf_token", "")

        def _worker():
            try:
                hl, full_srt = long_to_short.analyze_highlights(
                    video_path=vp,
                    srt_path=self._l2s_srt.get().strip(),
                    whisper_model=self._l2s_whisper.get(),
                    stt_engine=stt_engine,
                    hf_token=hf_token,
                    ffmpeg=self.cfg.get("ffmpeg_path", "ffmpeg"),
                    num_clips=num_clips,
                    min_sec=min_s,
                    max_sec=max_s,
                    engine=eng,
                    api_key=api_key,
                    model_name=model_name,
                    ffprobe=self.cfg.get("ffprobe_path", "ffprobe"),
                    log_fn=self._l2s_log,
                    cancel_fn=lambda: self._l2s_cancel,
                )
                self._l2s_highlights = hl
                self._l2s_full_srt = full_srt
                self.after(0, self._l2s_refresh_highlights)
                if auto_cut and hl:
                    self.after(0, self._l2s_cut_selected)
                else:
                    self.after(0, lambda: (self._l2s_bar.set(1.0), self._l2s_pct.configure(text="100%")))
                    self.after(0, lambda: self._l2s_set_busy(False))
            except Exception as e:
                self._l2s_log(f"❌ Lỗi: {e}")
                self.after(0, lambda: self._l2s_set_busy(False))
                self.after(0, lambda err=str(e): messagebox.showerror("Lỗi", err))

        threading.Thread(target=_worker, daemon=True).start()

    def _l2s_auto_all(self):
        self._l2s_analyze(auto_cut=True)

    def _l2s_cut_selected(self):
        vp = self._l2s_video.get().strip()
        if not vp or not os.path.isfile(vp):
            messagebox.showwarning("Thiếu", "Chọn Video dài trước!")
            return
        for var, seg in self._l2s_row_vars:
            seg.selected = bool(var.get())
        if not any(h.selected for h in self._l2s_highlights):
            messagebox.showwarning("Chưa chọn", "Hãy tích chọn ít nhất 1 đoạn cao trào!")
            return

        self._l2s_cancel = False
        self._l2s_set_busy(True)
        self._l2s_bar.set(0); self._l2s_pct.configure(text="0%")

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
        render_916 = bool(self._l2s_916.get())

        def _worker():
            try:
                outs = long_to_short.cut_and_render_clips(
                    video_path=vp,
                    full_srt=self._l2s_full_srt,
                    highlights=self._l2s_highlights,
                    output_dir=self._l2s_outdir.get().strip(),
                    render_916=render_916,
                    style=style,
                    logo=logo,
                    watermark=watermark,
                    bg_color=self.cfg.get("bg_color", "3a3a3a"),
                    crf=int(self.cfg.get("crf", 22)),
                    preset=self.cfg.get("video_preset", "fast"),
                    ffmpeg=self.cfg.get("ffmpeg_path", "ffmpeg"),
                    ffprobe=self.cfg.get("ffprobe_path", "ffprobe"),
                    log_fn=self._l2s_log,
                    cancel_fn=lambda: self._l2s_cancel,
                    progress_fn=lambda p: self.after(0, lambda v=p: (self._l2s_bar.set(v), self._l2s_pct.configure(text=f"{v:.0%}"))),
                )
                out_dir = os.path.dirname(outs[0]) if outs else ""
                self._l2s_last_outdir = out_dir
                self.after(0, lambda: messagebox.showinfo("Cắt Short", f"✅ Đã xuất {len(outs)} clip Short!\n\nThư mục: {out_dir}"))
            except Exception as e:
                self._l2s_log(f"❌ Lỗi cắt clip: {e}")
                self.after(0, lambda err=str(e): messagebox.showerror("Lỗi", err))
            finally:
                self.after(0, lambda: self._l2s_set_busy(False))

        threading.Thread(target=_worker, daemon=True).start()

    # ══════════════════════════════════════════════════════════════════
    # 🏷️ AI SEO & Bìa — Sinh Title, Caption, Hashtag & Thumbnail Hook
    # ══════════════════════════════════════════════════════════════════

    def _build_ai_seo_tab(self):
        tab = self._page("🏷️ AI SEO & Bìa")
        self._seo_video = ctk.StringVar()
        self._seo_srt = ctk.StringVar()
        self._seo_thumb_path = ""

        ctk.CTkLabel(
            tab,
            text="Từ Video + Kịch bản/SRT → AI sinh Title + Caption + Hashtag tối ưu cho TikTok/Reels/Shorts & tự xuất Ảnh bìa từ frame đẹp nhất kèm chữ Hook.",
            font=("Arial", 12), text_color=C["muted"],
        ).pack(anchor="w", padx=10, pady=(8, 4))

        _file_row(tab, "VIDEO", self._seo_video, [("Video", "*.mp4 *.mkv *.mov *.avi *.webm")], log_fn=lambda m: None)

        r_card = _card(tab); r_card.pack(fill="x", padx=8, pady=4)
        r1 = ctk.CTkFrame(r_card, fg_color="transparent"); r1.pack(fill="x", padx=10, pady=6)
        ctk.CTkLabel(r1, text="File SRT / Kịch bản:", width=130, anchor="w", font=("Arial", 11), text_color=C["muted"]).pack(side="left")
        ctk.CTkEntry(r1, textvariable=self._seo_srt, fg_color=C["bg"], border_color=C["border"],
                     placeholder_text="Chọn file .srt hoặc .txt...").pack(side="left", fill="x", expand=True, padx=6)
        ctk.CTkButton(r1, text="📂", width=34, fg_color=C["border"], hover_color=C["card"],
                      command=lambda: (p := filedialog.askopenfilename(filetypes=[("SRT / Text", "*.srt *.txt")], parent=self)) and (_focus_after(self), self._seo_srt.set(p))).pack(side="left", padx=(0, 10))
        ctk.CTkLabel(r1, text="AI:", font=("Arial", 11), text_color=C["muted"]).pack(side="left")
        self._seo_ai = ctk.CTkComboBox(r1, values=["gemini", "deepseek", "offline"], width=105, fg_color=C["bg"], border_color=C["border"])
        self._seo_ai.set("gemini"); self._seo_ai.pack(side="left", padx=(4, 10))
        self._seo_btn = ctk.CTkButton(
            r1, text="✨ Tạo Title, Caption, Hashtag & Ảnh bìa", height=32,
            fg_color=C["run"], hover_color=C["run_h"], font=("Arial", 11, "bold"),
            command=self._seo_run,
        )
        self._seo_btn.pack(side="right")

        split = ctk.CTkFrame(tab, fg_color="transparent"); split.pack(fill="both", expand=True, padx=8, pady=4)
        split.columnconfigure(0, weight=3); split.columnconfigure(1, weight=2)
        split.rowconfigure(0, weight=1)

        left_box = _card(split); left_box.grid(row=0, column=0, sticky="nsew", padx=(0, 4))
        _sec(left_box, "📝 TITLE · CAPTION · HASHTAGS")
        hr = ctk.CTkFrame(left_box, fg_color="transparent"); hr.pack(fill="x", padx=10, pady=(0, 4))
        ctk.CTkLabel(hr, text="Hook Ảnh Bìa:", font=("Arial", 11, "bold"), text_color=C["amber"]).pack(side="left")
        self._seo_hook_entry = ctk.CTkEntry(hr, fg_color=C["bg"], border_color=C["border"], font=("Arial", 11, "bold"))
        self._seo_hook_entry.pack(side="left", fill="x", expand=True, padx=6)
        ctk.CTkButton(hr, text="🎨 Vẽ lại bìa", width=95, height=26, fg_color=C["blue"], hover_color=C["blue_h"],
                      command=self._seo_redraw_thumb).pack(side="right")

        self._seo_out_box = ctk.CTkTextbox(left_box, font=("Consolas", 11), fg_color=C["bg"], text_color=C["text2"])
        self._seo_out_box.pack(fill="both", expand=True, padx=10, pady=(0, 6))
        cr = ctk.CTkFrame(left_box, fg_color="transparent"); cr.pack(fill="x", padx=10, pady=(0, 8))
        ctk.CTkButton(cr, text="📋 Copy toàn bộ", height=28, fg_color=C["border"], hover_color=C["card"],
                      command=self._seo_copy_all).pack(side="left")

        right_box = _card(split); right_box.grid(row=0, column=1, sticky="nsew", padx=(4, 0))
        _sec(right_box, "🖼 ẢNH BÌA (THUMBNAIL)")
        self._seo_thumb_lbl = ctk.CTkLabel(right_box, text="(Chưa có ảnh bìa)", fg_color=C["bg"], corner_radius=8)
        self._seo_thumb_lbl.pack(fill="both", expand=True, padx=10, pady=6)
        tr = ctk.CTkFrame(right_box, fg_color="transparent"); tr.pack(fill="x", padx=10, pady=(0, 8))
        ctk.CTkButton(tr, text="📂 Mở thư mục", height=28, fg_color=C["border"], hover_color=C["card"],
                      command=self._seo_open_dir).pack(side="right")

    def _seo_run(self):
        vp = self._seo_video.get().strip()
        if not vp or not os.path.isfile(vp):
            messagebox.showwarning("Thiếu", "Chọn Video trước!")
            return
        srt_p = self._seo_srt.get().strip()
        eng = self._seo_ai.get()
        api_key, model_name = self._l2s_get_ai_creds(eng)
        self._seo_btn.configure(state="disabled", text="⏳ Đang tạo...")

        def _worker():
            try:
                res = ai_metadata.generate_metadata_and_thumbnail(
                    video_path=vp,
                    srt_or_script_path=srt_p,
                    platform="all",
                    engine=eng,
                    api_key=api_key,
                    model_name=model_name,
                    ffmpeg=self.cfg.get("ffmpeg_path", "ffmpeg"),
                    ffprobe=self.cfg.get("ffprobe_path", "ffprobe"),
                )
                self.after(0, lambda r=res: self._seo_show_result(r))
            except Exception as e:
                self.after(0, lambda err=str(e): messagebox.showerror("Lỗi AI SEO", err))
            finally:
                self.after(0, lambda: self._seo_btn.configure(state="normal", text="✨ Tạo Title, Caption, Hashtag & Ảnh bìa"))

        threading.Thread(target=_worker, daemon=True).start()

    def _seo_show_result(self, res: dict):
        meta = res.get("metadata", {})
        self._seo_hook_entry.delete(0, "end")
        self._seo_hook_entry.insert(0, meta.get("hook_text", ""))

        self._seo_out_box.delete("1.0", "end")
        for key, label in [("tiktok", "TIKTOK"), ("reels", "FACEBOOK / IG REELS"), ("shorts", "YOUTUBE SHORTS")]:
            p = meta.get(key, {})
            self._seo_out_box.insert("end", f"═══ {label} ═══\n")
            self._seo_out_box.insert("end", f"Tiêu đề : {p.get('title', '')}\n")
            self._seo_out_box.insert("end", f"Mô tả   : {p.get('caption', '')}\n")
            self._seo_out_box.insert("end", f"Hashtag : {p.get('hashtags', '')}\n\n")

        tp = res.get("thumbnail_path", "")
        self._seo_thumb_path = tp
        self._seo_render_thumb_preview(tp)

    def _seo_render_thumb_preview(self, tp: str):
        if tp and os.path.isfile(tp):
            try:
                im = Image.open(tp)
                im.thumbnail((320, 460))
                ctk_im = ctk.CTkImage(light_image=im, dark_image=im, size=im.size)
                self._seo_thumb_img = ctk_im
                self._seo_thumb_lbl.configure(image=ctk_im, text="")
            except Exception:
                pass

    def _seo_redraw_thumb(self):
        vp = self._seo_video.get().strip()
        if not vp or not os.path.isfile(vp):
            return
        hook = self._seo_hook_entry.get().strip()
        out = self._seo_thumb_path or (os.path.splitext(vp)[0] + "_thumb.jpg")
        try:
            ai_metadata.generate_thumbnail(
                video_path=vp, hook_text=hook, output_path=out,
                ffmpeg=self.cfg.get("ffmpeg_path", "ffmpeg"),
                ffprobe=self.cfg.get("ffprobe_path", "ffprobe"),
            )
            self._seo_thumb_path = out
            self._seo_render_thumb_preview(out)
        except Exception as e:
            messagebox.showerror("Lỗi", str(e))

    def _seo_copy_all(self):
        txt = self._seo_out_box.get("1.0", "end-1c")
        self.clipboard_clear()
        self.clipboard_append(txt)
        messagebox.showinfo("Đã copy", "Đã copy toàn bộ Title, Caption & Hashtags vào Clipboard!")

    def _seo_open_dir(self):
        p = self._seo_thumb_path or self._seo_video.get().strip()
        if p:
            d = os.path.dirname(p)
            if os.path.isdir(d):
                os.startfile(d)

    def _build_batch_tab(self):
        tab = self._page("📋 Batch")
        ctk.CTkLabel(tab, text="Chạy pipeline hàng loạt cho nhiều video liên tiếp — hỗ trợ 1-Click Profile Kênh & Demucs.",
                     font=("Arial", 12), text_color=C["muted"]).pack(anchor="w", padx=10, pady=(8, 4))

        # Thanh cấu hình nhanh cho Batch: Profile Kênh + Demucs + Auto AI SEO
        cfg_card = _card(tab); cfg_card.pack(fill="x", padx=10, pady=4)
        cr1 = ctk.CTkFrame(cfg_card, fg_color="transparent"); cr1.pack(fill="x", padx=10, pady=(6, 3))
        ctk.CTkLabel(cr1, text="📺 Profile Kênh:", font=("Arial", 11, "bold"), text_color=C["accent"]).pack(side="left", padx=(0, 6))
        pnames = channel_presets.list_preset_names() or ["Kênh Tin Tức"]
        self._batch_preset_var = ctk.StringVar(value=pnames[0])
        self._batch_preset_cb = ctk.CTkComboBox(
            cr1, values=pnames, variable=self._batch_preset_var, width=190, height=26,
            fg_color=C["bg"], border_color=C["border"], font=("Arial", 11),
        )
        self._batch_preset_cb.pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            cr1, text="⚡ Áp dụng 1-Click", width=118, height=26, corner_radius=6,
            fg_color=C["blue"], hover_color=C["blue_h"], font=("Arial", 10, "bold"),
            command=lambda: self._apply_channel_preset(self._batch_preset_var.get()),
        ).pack(side="left", padx=(0, 14))

        self._batch_sep_vocals = ctk.CTkCheckBox(
            cr1, text="🎵 1-Click Tách lời gốc, giữ BGM & SFX (Demucs)",
            fg_color=C["blue"], font=("Arial", 10),
        )
        if self.cfg.get("separate_vocals", False):
            self._batch_sep_vocals.select()
        self._batch_sep_vocals.pack(side="left", padx=(0, 10))
        self._batch_demucs_model = ctk.CTkComboBox(
            cr1, values=["htdemucs", "htdemucs_ft", "mdx_extra"],
            width=110, height=24, fg_color=C["bg"], border_color=C["border"], font=("Consolas", 10),
        )
        self._batch_demucs_model.set(self.cfg.get("demucs_model", "htdemucs"))
        self._batch_demucs_model.pack(side="left")

        cr2 = ctk.CTkFrame(cfg_card, fg_color="transparent"); cr2.pack(fill="x", padx=10, pady=(2, 6))
        self._batch_auto_seo = ctk.CTkCheckBox(
            cr2, text="✨ Tự động tạo Title, Caption, Hashtag & Ảnh bìa cho mỗi video xong",
            fg_color=C["amber"], text_color=C["amber"], font=("Arial", 10),
        )
        self._batch_auto_seo.pack(side="left")

        br = ctk.CTkFrame(tab, fg_color="transparent"); br.pack(fill="x", padx=10, pady=4)
        ctk.CTkButton(br, text="➕ Thêm file", fg_color=C["blue"], hover_color=C["blue_h"], command=self._batch_add).pack(side="left", padx=(0, 6))
        ctk.CTkButton(br, text="📂 Quét thư mục", fg_color=C["blue"], hover_color=C["blue_h"], command=self._batch_add_folder).pack(side="left", padx=(0, 6))
        ctk.CTkButton(br, text="❌ Xoá cuối", fg_color=C["red"], hover_color=C["red_h"], command=self._batch_remove).pack(side="left", padx=6)
        ctk.CTkButton(br, text="🗑 Xoá tất", fg_color=C["border"], command=self._batch_clear).pack(side="left", padx=6)
        ctk.CTkButton(br, text="⛔ Dừng", fg_color=C["red"], hover_color=C["red_h"], width=80,
                      command=lambda: setattr(self, "_batch_cancel_flag", True)).pack(side="right", padx=(6, 0))
        ctk.CTkButton(br, text="🚀 Chạy Batch", fg_color=C["green"], hover_color=C["green_h"], command=self._batch_run).pack(side="right")

        self._batch_box = ctk.CTkTextbox(tab, font=("Consolas", 11), fg_color=C["bg"], text_color=C["text2"])
        self._batch_box.pack(fill="both", expand=True, padx=10, pady=8)
        self._batch_box.insert("end", "(Queue trống)\n")
        self._batch_box.configure(state="disabled")
        self._batch_prog = ctk.CTkProgressBar(tab, progress_color=C["green"])
        self._batch_prog.pack(fill="x", padx=10, pady=(0, 8))
        self._batch_prog.set(0)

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
        prep_audio = bool(self._s1_preprocess.get()) if hasattr(self, "_s1_preprocess") else True
        smart_sp = bool(self._s1_smart_split.get()) if hasattr(self, "_s1_smart_split") else True
        cond_prev = bool(self._s1_cond_prev.get()) if hasattr(self, "_s1_cond_prev") else False
        ai_corr = bool(self._s1_ai_correct.get()) if hasattr(self, "_s1_ai_correct") else False
        try: max_w = int(self._s1_max_words.get() or 12)
        except ValueError: max_w = 12
        try: min_sil = int(self._s1_min_sil.get() or 500)
        except ValueError: min_sil = 500
        try: pad_ms = int(self._s1_pad_ms.get() or 200)
        except ValueError: pad_ms = 200

        use_quan = bool(step1_quan) and self._s1_engine.get().startswith("QUAN")
        hf_token = self._s1_hf.get().strip()
        self.cfg["stt_engine"] = "quan" if use_quan else "whisper"
        self.cfg["hf_token"] = hf_token
        self.cfg["whisper_prompt"] = prompt or ""
        self.cfg["stt_preprocess"] = prep_audio
        self.cfg["stt_smart_split"] = smart_sp
        self.cfg["stt_condition_prev"] = cond_prev
        self.cfg["stt_ai_correct"] = ai_corr
        self.cfg["stt_max_words"] = max_w
        self.cfg["stt_min_silence_ms"] = min_sil
        self.cfg["stt_speech_pad_ms"] = pad_ms
        try:
            save_config(self.cfg)
        except Exception:
            pass
        ai_eng = self._pl_engine_map.get(self._pl_engine_var.get(), "gemini") if hasattr(self, "_pl_engine_map") else "gemini"
        if ai_eng not in ("gemini", "deepseek"):
            ai_eng = "gemini"
        ai_key = (self._pl_gkey.get().strip() if hasattr(self, "_pl_gkey") else "") or self.cfg.get("gemini_key", "")
        ai_model = (self._pl_gmodel.get() if hasattr(self, "_pl_gmodel") else "") or self.cfg.get("gemini_model", "gemini-2.0-flash")

        self._s1_cancel = False
        self._s1_btn.configure(state="disabled")
        self._s1_stop.configure(state="normal")
        self._s1_bar.set(0); self._s1_pct.configure(text="0%")
        video = self._s1_video.get()
        def _run():
            try:
                if use_quan:
                    self._s1_log("ℹ QUAN chỉ nhận tiếng Việt: bỏ qua Model, Ngôn ngữ, Gợi ý ngữ cảnh và AI hậu kiểm.")
                    step1_quan.run_quan_stt(
                        video, out,
                        ffmpeg=self.cfg.get("ffmpeg_path", "ffmpeg"),
                        preprocess_audio=prep_audio,
                        max_words_per_line=max_w,
                        min_silence_ms=min_sil,
                        speech_pad_ms=pad_ms,
                        hf_token=hf_token,
                        log_fn=self._s1_log,
                        cancel_fn=lambda: self._s1_cancel,
                    )
                else:
                    run_stt(
                        self._s1_video.get(), out,
                        whisper_model=self._s1_model.get(),
                        language=None if wc=="auto" else wc,
                        initial_prompt=prompt,
                        preprocess_audio=prep_audio,
                        ffmpeg=self.cfg.get("ffmpeg_path", "ffmpeg"),
                        smart_split=smart_sp,
                        max_words_per_line=max_w,
                        condition_on_previous_text=cond_prev,
                        min_silence_duration_ms=min_sil,
                        speech_pad_ms=pad_ms,
                        ai_correct=ai_corr,
                        ai_engine=ai_eng,
                        ai_key=ai_key,
                        ai_model=ai_model,
                        log_fn=self._s1_log,
                        cancel_fn=lambda: self._s1_cancel,
                    )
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
        self._s2_cancel = False
        self._s2_btn.configure(state="disabled")
        self._s2_stop.configure(state="normal")
        self._s2_bar.set(0); self._s2_pct.configure(text="0%")
        def _run():
            try:
                run_translate(self._s2_input.get(), out, source_lang=gc, capitalize=bool(self._s2_caps.get()), engine=self._s2_engine_var.get() if hasattr(self,"_s2_engine_var") else "google", gemini_key=self._s2_key.get().strip(), gemini_model=self._s2_gmodel.get() if hasattr(self,"_s2_gmodel") else "gemini-2.0-flash", ms_key=self._s2_key.get().strip(), ms_region="eastasia", deepseek_key=self._s2_key.get().strip(), zipu_key=self._s2_key.get().strip(), log_fn=self._s2_log, cancel_fn=lambda: self._s2_cancel, progress_fn=lambda p: (self.after(0, lambda: self._s2_bar.set(p)), self.after(0, lambda: self._s2_pct.configure(text=f"{p:.0%}"))))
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

    def _s3_detect_multivoice(self):
        """Nút '🎭 Detect đa giọng' luôn hiển thị ở thanh công cụ TTS (tab Dựng → Giọng).
        Tự động gọi đúng bộ detect theo engine đang chọn (omnivoice / vieneu_conv)
        và cuộn thẳng tới bảng gán giọng; nếu đang chọn engine đơn giọng thì vẫn
        quét thử SRT để báo danh sách nhân vật và nhắc chuyển sang omnivoice/vieneu_conv."""
        srt = self._s3_input.get().strip() if hasattr(self, "_s3_input") else ""
        if not srt or not os.path.isfile(srt):
            self._s3_log("⚠ Chọn file SRT trước khi detect đa giọng.")
            messagebox.showwarning("Thiếu SRT", "Vui lòng chọn file SRT đầu vào trước khi Detect đa giọng.")
            return

        eng = self._s3_engine.get() if hasattr(self, "_s3_engine") else "edge"
        if eng == "vieneu_conv":
            if hasattr(self, "_s3_conv_frame"):
                self._s3_conv_frame.pack(fill="x", padx=12, pady=(0, 6))
            self._s3_conv_detect()
            return
        if eng == "omnivoice":
            if hasattr(self, "_s3_omni_frame"):
                self._s3_omni_frame.pack(fill="x", padx=12, pady=(0, 6))
                try:
                    self._s3_omni_frame._parent_canvas.yview_moveto(1.0)
                except Exception:
                    pass
            self._s3_omni_conv_detect()
            return

        # Engine hiện tại không hỗ trợ đa giọng -> vẫn quét thử để user biết SRT có hội thoại không
        def _probe():
            try:
                from engines.omnivoice_engine import detect_speakers_omnivoice
                speakers = detect_speakers_omnivoice(srt)
            except Exception:
                speakers = []
            if not speakers:
                try:
                    from step3_voiceover import detect_speakers
                    speakers = detect_speakers(srt) if detect_speakers else []
                except Exception:
                    speakers = []
            if speakers:
                msg = (
                    f"Phát hiện {len(speakers)} nhân vật: {', '.join(speakers)}\n\n"
                    f"Engine hiện tại ({eng}) không hỗ trợ gán đa giọng theo nhân vật.\n"
                    "Hãy chuyển Engine sang 'omnivoice' hoặc 'vieneu_conv' rồi bấm lại nút này!"
                )
                self._s3_log(f"🎭 Phát hiện {len(speakers)} nhân vật ({', '.join(speakers)}) — "
                              f"chuyển Engine sang 'omnivoice' hoặc 'vieneu_conv' để gán giọng riêng.")
                self.after(0, lambda m=msg: messagebox.showinfo("Detect đa giọng", m))
            else:
                msg = ("Không tìm thấy dòng hội thoại dạng \"Tên: lời thoại\" trong SRT này.\n"
                       "Bạn có thể dùng 1 giọng đọc như bình thường.")
                self._s3_log("ℹ Không phát hiện hội thoại đa giọng trong SRT này.")
                self.after(0, lambda m=msg: messagebox.showinfo("Detect đa giọng", m))

        threading.Thread(target=_probe, daemon=True).start()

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
        if hasattr(self, "_s3_omni_frame"):
            try:
                self._s3_omni_frame.update_idletasks()
                self._s3_omni_frame._parent_canvas.yview_moveto(1.0)
            except Exception:
                pass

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
                            self._s3_voice.configure(values=voices)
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
                    self.after(0, _reset_to_auto)
            except ImportError as e:
                self._s3_log(f"[OmniVoice] ⚠ Lỗi import omnivoice_engine: {e}")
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

            except ImportError as e:
                self._s3_log(f"[OmniVoice] ⚠ Lỗi import omnivoice_engine: {e}")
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
            except ImportError as e:
                self._s3_log(f"[OmniVoice] ⚠ Lỗi import omnivoice_engine: {e}")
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

    def _s4_run(self):
        if not self._s4_video.get():
            messagebox.showwarning("Thiếu", "Chọn video trước!"); return
        if not self._s4_srt.get():
            self._s4_log("ℹ️ Không có SRT — sẽ render không có phụ đề.")
        if not self._s4_audio.get():
            self._s4_log("ℹ️ Không có voiceover — sẽ giữ audio gốc của video.")
        out = self._s4_output.get() or self._s4_default_out()
        align_raw = self._s4_align.get().split("·")[0].strip()
        free_pos_sub = (align_raw == "5")
        try: align = int(align_raw)
        except ValueError: align = 2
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
        logo_opts = LogoOptions(
            path=self._s4_logo.get(), scale=round(self._s4_logo_sl.get(), 2), position=logo_pos_name,
            pos_x_pct=self._tl_logo_pos_free["x"] if logo_pos_name == "custom" else 50.0,
            pos_y_pct=self._tl_logo_pos_free["y"] if logo_pos_name == "custom" else 90.0,
            anim=self._s4_logo_anim.get() if hasattr(self, "_s4_logo_anim") else "none",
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
        eff_orig_vol = 0.0 if getattr(self, "_s4_orig_muted", False) else float(self._s4_mix.get())
        eff_voice_vol = 0.0 if getattr(self, "_s4_voice_muted", False) else float(self._s4_voice_vol.get()) if hasattr(self, "_s4_voice_vol") else 1.0
        self.cfg["orig_volume"] = round(eff_orig_vol, 2)
        self.cfg["voice_volume"] = round(eff_voice_vol, 2)
        self.cfg["mix_ratio"] = str(round(eff_orig_vol, 2))
        self.cfg["font_name"] = sub_style.font_name
        self.cfg["font_size"] = str(sub_style.font_size)
        self.cfg["margin_v"] = str(sub_style.margin_v)
        self.cfg["shadow"] = str(sub_style.shadow)
        self.cfg["bold"] = sub_style.bold
        self.cfg["primary_color"] = sub_style.primary_color
        self.cfg["outline_color"] = sub_style.outline_color
        self.cfg["sub_bg_box"] = sub_style.bg_box
        self.cfg["sub_bg_color"] = sub_style.bg_color
        self.cfg["sub_bg_opacity"] = sub_style.bg_opacity
        self.cfg["sub_bg_margin_v"] = str(sub_style.bg_margin_v)
        self.cfg["bg_color"] = self._s4_bg.get().lstrip("#") or "3a3a3a"
        try:
            save_config(self.cfg)
        except Exception:
            pass
        opts = RenderOptions(
            video_path=self._s4_video.get(), srt_path=self._s4_srt.get(), audio_path=self._s4_audio.get(), output_path=out,
            logo=logo_opts,
            watermark=self._get_watermark_options(),
            text_overlay_style=to_style, text_overlays=to_items,
            style=sub_style,
            keep_orig=bool(self._s4_keep.get()) and eff_orig_vol > 0.0,
            mix_ratio=eff_orig_vol,
            orig_volume=eff_orig_vol,
            voice_volume=eff_voice_vol,
            crf=int(self.cfg.get("crf",22)), preset=self.cfg.get("video_preset","fast"), bg_color=self._s4_bg.get().lstrip("#") or "3a3a3a", ffmpeg=self.cfg.get("ffmpeg_path","ffmpeg"), ffprobe=self.cfg.get("ffprobe_path","ffprobe"),
            keep_resolution=bool(self._s4_keep_res.get() if hasattr(self, "_s4_keep_res") else False),
            separate_vocals=bool(self._s4_sep_vocals.get() if hasattr(self, "_s4_sep_vocals") else False),
            demucs_model=self._s4_demucs_model.get() if hasattr(self, "_s4_demucs_model") else "htdemucs",
            auto_trim_to_audio=bool(self._s4_trim_audio.get() if hasattr(self, "_s4_trim_audio") else False),
            use_gpu=bool(self.cfg.get("use_gpu", False)),
            gpu_encoder=self.cfg.get("gpu_encoder", "h264_nvenc"),
            video_clips=[
                {
                    "path": c.path or self._s4_video.get(),
                    "start": c.start,
                    "end": c.end,
                    "src_start": c.src_start,
                    "transition": c.transition,
                    "transition_dur": c.transition_dur,
                }
                for c in self._tl_widget.get_video_clips()
            ] if hasattr(self, "_tl_widget") else [],
            sfx_clips=[
                {
                    "path": c.path,
                    "start": c.start,
                    "volume": 0.0 if self._tl_widget.get_track_mixer("sfx")[1] else self._tl_widget.get_track_mixer("sfx")[0],
                }
                for c in self._tl_widget.get_sfx_clips()
                if c.path
            ] if hasattr(self, "_tl_widget") else [],
        )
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
                self.after(0, lambda: self._s4_update_play_state())
                self.after(0, lambda: messagebox.showinfo("Bước 4","✅ Render xong!\n→ "+out))
            except Exception as e:
                self._s4_log(f"❌ {e}")
            finally:
                _s4mod.set_output_size(1080, 1920)       # trả về mặc định cho Pipeline/tab khác
                self.after(0, lambda: self._s4_export_state(False))
        threading.Thread(target=_run, daemon=True).start()

    def _batch_add(self):
        files = filedialog.askopenfilenames(
            filetypes=[("Video","*.mp4 *.mkv *.avi *.mov")], parent=self)
        _focus_after(self)
        for f in files:
            if f not in self._batch_queue: self._batch_queue.append(f)
        self._batch_refresh()
        
    def _batch_remove(self):
        if self._batch_queue: self._batch_queue.pop(); self._batch_refresh()
        
    def _batch_clear(self):
        self._batch_queue.clear(); self._batch_refresh()
        
    def _batch_refresh(self):
        self._batch_box.configure(state="normal")
        self._batch_box.delete("1.0","end")
        if not self._batch_queue: self._batch_box.insert("end","(Queue trống)\n")
        else:
            for i,p in enumerate(self._batch_queue,1):
                self._batch_box.insert("end",f"  {i:02d}.  {p}\n")
        self._batch_box.configure(state="disabled")
        
    def _batch_add_folder(self):
        root = self.winfo_toplevel()
        d = filedialog.askdirectory(parent=root)
        _focus_after(self)
        if not d:
            return
        files = batch_engine.scan_video_files(d, recursive=False)
        added = 0
        for f in files:
            if f not in self._batch_queue:
                self._batch_queue.append(f)
                added += 1
        self._batch_refresh()
        messagebox.showinfo("Quét thư mục", f"Đã thêm {added} video mới vào hàng đợi.")

    def _batch_run(self):
        if not self._batch_queue:
            messagebox.showwarning("Batch","Queue trống!"); return
        # Đồng bộ tuỳ chọn Demucs từ tab Batch sang Pipeline
        if hasattr(self, "_batch_sep_vocals") and hasattr(self, "_pl_sep_vocals"):
            if self._batch_sep_vocals.get():
                self._pl_sep_vocals.select()
            else:
                self._pl_sep_vocals.deselect()
        if hasattr(self, "_batch_demucs_model") and hasattr(self, "_pl_demucs_model"):
            self._pl_demucs_model.set(self._batch_demucs_model.get())
        auto_seo = bool(self._batch_auto_seo.get()) if hasattr(self, "_batch_auto_seo") else False
        self._batch_cancel_flag = False

        def _run():
            total = len(self._batch_queue)
            for idx,path in enumerate(list(self._batch_queue)):
                if getattr(self, "_batch_cancel_flag", False):
                    self._pl_log("⛔ Batch đã dừng theo yêu cầu.")
                    break
                self._pl_log(f"\n── Batch {idx+1}/{total}: {os.path.basename(path)}")
                self.after(0, lambda i=idx,t=total: self._batch_prog.set(i/t))
                self._pl_video.set(path)
                p = self._build_pipeline(path)
                res = p.run()
                if auto_seo and res.success:
                    try:
                        eng = p.cfg.engine if p.cfg.engine in ("gemini", "deepseek") else "gemini"
                        akey = p.cfg.gemini_key if eng == "gemini" else p.cfg.deepseek_key
                        mname = p.cfg.gemini_model if eng == "gemini" else p.cfg.deepseek_model
                        ai_metadata.generate_metadata_and_thumbnail(
                            video_path=res.output_path,
                            srt_or_script_path=res.srt_translated or res.srt_raw,
                            platform="all",
                            engine=eng,
                            api_key=akey,
                            model_name=mname,
                            ffmpeg=p.cfg.ffmpeg,
                            ffprobe=p.cfg.ffprobe,
                            log_fn=self._pl_log,
                        )
                    except Exception as e:
                        self._pl_log(f"⚠ AI SEO lỗi ở {os.path.basename(path)}: {e}")
            self.after(0, lambda: self._batch_prog.set(1.0))
            self._pl_log("🏁 Batch hoàn tất.")
        self._show_page("🚀 Pipeline")
        threading.Thread(target=_run,daemon=True).start()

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
                karaoke=bool(self._s4_karaoke.get()) if hasattr(self, "_s4_karaoke") else False,
                karaoke_color=hex_to_ass(self._s4_karaoke_color.get()) if hasattr(self, "_s4_karaoke_color") else "&H0000D7FF",
                bg_box=bool(self._s4_bgbox.get()) if hasattr(self, "_s4_bgbox") else bool(self.cfg.get("sub_bg_box", False)),
                bg_color=(self._s4_bgbox_color.get().lstrip("#") if hasattr(self, "_s4_bgbox_color") else str(self.cfg.get("sub_bg_color", "000000")).lstrip("#")),
                bg_opacity=float(self._s4_bgbox_opacity_sl.get()) if hasattr(self, "_s4_bgbox_opacity_sl") else float(self.cfg.get("sub_bg_opacity", 0.5)),
                bg_margin_v=int(self._s4_bgbox_margin.get() or 40) if hasattr(self, "_s4_bgbox_margin") else int(self.cfg.get("sub_bg_margin_v", 40)),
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
        sep_vocals = bool(self._pl_sep_vocals.get()) if hasattr(self, "_pl_sep_vocals") else bool(self.cfg.get("separate_vocals", False))
        dem_model  = self._pl_demucs_model.get() if hasattr(self, "_pl_demucs_model") else self.cfg.get("demucs_model", "htdemucs")
        self.cfg["separate_vocals"] = sep_vocals
        self.cfg["demucs_model"]    = dem_model
        try:
            save_config(self.cfg)
        except Exception:
            pass
        cfg = PipelineConfig(
            video_path=video_path, output_dir=self.cfg.get("output_dir",""), logo=LogoOptions(path=self._pl_logo_path.get(), scale=logo_scale, position=logo_pos), watermark=self._get_watermark_options(), text_overlay_style=to_style, text_overlays=to_items, whisper_model=self._pl_model.get(), whisper_prompt=whisper_prompt, lang_label=self._pl_lang.get(), capitalize=bool(self._pl_caps.get()), engine=self._pl_engine_map.get(self._pl_engine_var.get(),"gemini") if hasattr(self,"_pl_engine_map") else "gemini", gemini_key=self._pl_gkey.get().strip(), ms_key=self._pl_gkey.get().strip(), ms_region=self._pl_az_region.get() if hasattr(self,"_pl_az_region") else "eastasia", deepseek_key=self._pl_gkey.get().strip(), zipu_key=self._pl_gkey.get().strip(), gemini_model=self._pl_gmodel.get(), tts_engine=self._pl_tts_engine.get() if hasattr(self,"_pl_tts_engine") else "edge", voice_id=self._pl_voice.get(), voice_speed=self._pl_speed.get(), tts_api_key=self._pl_tts_key.get().strip() if hasattr(self,"_pl_tts_key") else "", style=style, keep_orig=keep_orig, mix_ratio=mix_ratio, crf=int(self.cfg.get("crf",22)), preset=self.cfg.get("video_preset","fast"), bg_color=bg_color, ffmpeg=self.cfg.get("ffmpeg_path","ffmpeg"), ffprobe=self.cfg.get("ffprobe_path","ffprobe"),
            keep_resolution=bool(self._pl_keep_res.get() if hasattr(self, "_pl_keep_res") else False),
            separate_vocals=sep_vocals, demucs_model=dem_model,
            stt_preprocess=bool(self.cfg.get("stt_preprocess", True)),
            stt_smart_split=bool(self.cfg.get("stt_smart_split", True)),
            stt_max_words=int(self.cfg.get("stt_max_words", 12)),
            stt_ai_correct=bool(self.cfg.get("stt_ai_correct", False)),
            stt_min_silence_ms=int(self.cfg.get("stt_min_silence_ms", 500)),
            stt_speech_pad_ms=int(self.cfg.get("stt_speech_pad_ms", 200)),
            stt_condition_prev=bool(self.cfg.get("stt_condition_prev", False)),
            stt_engine="quan" if self._pl_stt_engine.get().startswith("QUAN") else "whisper",
            hf_token=self.cfg.get("hf_token", ""),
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
            cur = self._pl_voice.get()
            if cur not in voices:
                self._pl_voice.set(voices[0])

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
        def _run_auto_seo(res):
            try:
                eng = self._pl_engine_map.get(self._pl_engine_var.get(), "gemini") if hasattr(self, "_pl_engine_map") else "gemini"
                if eng not in ("gemini", "deepseek"):
                    eng = "gemini"
                akey = self._pl_gkey.get().strip() if hasattr(self, "_pl_gkey") else self.cfg.get("gemini_key", "")
                mname = self._pl_gmodel.get() if hasattr(self, "_pl_gmodel") else self.cfg.get("gemini_model", "gemini-2.0-flash")
                ai_metadata.generate_metadata_and_thumbnail(
                    video_path=res.output_path,
                    srt_or_script_path=res.srt_translated or res.srt_raw,
                    platform="all",
                    engine=eng,
                    api_key=akey,
                    model_name=mname,
                    ffmpeg=self.cfg.get("ffmpeg_path", "ffmpeg"),
                    ffprobe=self.cfg.get("ffprobe_path", "ffprobe"),
                    log_fn=self._pl_log,
                )
            except Exception as e:
                self._pl_log(f"⚠ AI SEO lỗi: {e}")

        if result.success and hasattr(self, "_pl_auto_seo") and self._pl_auto_seo.get():
            threading.Thread(target=_run_auto_seo, args=(result,), daemon=True).start()

        def _u():
            self._pl_btn_start.configure(state="normal",text="🚀  BẮT ĐẦU  (4 bước tự động)")
            self._pl_btn_cancel.configure(state="disabled")
            if result.success:
                labels = ["1·STT","2·Gemini","3·Voice","4·Render 9:16"]
                for l,n in zip(self._pl_step_lbls,labels):
                    l.configure(text=f"✅  {n}",text_color=C["green"])
                # Tự điền sẵn vào tab AI SEO & Bìa để người dùng xem ngay nếu muốn
                if hasattr(self, "_seo_video"):
                    self._seo_video.set(result.output_path)
                if hasattr(self, "_seo_srt") and (result.srt_translated or result.srt_raw):
                    self._seo_srt.set(result.srt_translated or result.srt_raw)
                messagebox.showinfo("🎉 Hoàn tất!",f"→ {result.output_path}")
            else:
                messagebox.showerror("Lỗi",result.error)
        self.after(0,_u)

    # ── Profile Kênh (Channel Presets) ────────────────────────────────────────

    def _refresh_preset_combos(self, select_name: str | None = None):
        names = channel_presets.list_preset_names() or ["Kênh Tin Tức"]
        for attr_cb, attr_var in [("_pl_preset_cb", "_pl_preset_var"), ("_batch_preset_cb", "_batch_preset_var")]:
            cb = getattr(self, attr_cb, None)
            var = getattr(self, attr_var, None)
            if cb is not None:
                cb.configure(values=names)
            if var is not None:
                if select_name and select_name in names:
                    var.set(select_name)
                elif var.get() not in names:
                    var.set(names[0])

    def _apply_channel_preset(self, name: str):
        data = channel_presets.get_preset(name)
        if not data:
            messagebox.showwarning("Profile Kênh", f"Không tìm thấy profile '{name}'.")
            return
        channel_presets.apply_preset_to_cfg(self.cfg, data)
        try:
            save_config(self.cfg)
        except Exception:
            pass

        # Đồng bộ các widget ở Pipeline
        if hasattr(self, "_pl_font"): self._pl_font.set(self.cfg.get("font_name", "Cordelia"))
        if hasattr(self, "_pl_size_var"): self._pl_size_var.set(str(self.cfg.get("font_size", "28")))
        if hasattr(self, "_pl_margin"):
            self._pl_margin.delete(0, "end"); self._pl_margin.insert(0, str(self.cfg.get("margin_v", "80")))
        if hasattr(self, "_pl_shadow"):
            self._pl_shadow.delete(0, "end"); self._pl_shadow.insert(0, str(self.cfg.get("shadow", "2")))
        if hasattr(self, "_pl_bold"):
            if self.cfg.get("bold", True): self._pl_bold.select()
            else: self._pl_bold.deselect()
        if hasattr(self, "_pl_caps"):
            if self.cfg.get("capitalize", True): self._pl_caps.select()
            else: self._pl_caps.deselect()
        if hasattr(self, "_pl_pc"):
            hx = ass_to_hex(self.cfg.get("primary_color", "&H00FFFFFF"))
            self._pl_pc.set(hx)
            if hasattr(self, "_pl_pc_btn"): self._pl_pc_btn.configure(fg_color=hx)
        if hasattr(self, "_pl_oc"):
            hx = ass_to_hex(self.cfg.get("outline_color", "&H00000000"))
            self._pl_oc.set(hx)
            if hasattr(self, "_pl_oc_btn"): self._pl_oc_btn.configure(fg_color=hx)
        if hasattr(self, "_pl_bg"):
            self._pl_bg.delete(0, "end"); self._pl_bg.insert(0, str(self.cfg.get("bg_color", "3a3a3a")))
        if hasattr(self, "_pl_logo_path"):
            lp = self.cfg.get("logo_path", "")
            self._pl_logo_path.set(lp)
            if hasattr(self, "_pl_logo_lbl"): self._pl_logo_lbl.configure(text=self._logo_name(lp))
        if hasattr(self, "_pl_logo_sl"):
            val = float(self.cfg.get("logo_scale", 0.25))
            self._pl_logo_sl.set(val)
            if hasattr(self, "_pl_logo_sl_lbl"): self._pl_logo_sl_lbl.configure(text=f"{val:.0%}")
        if hasattr(self, "_pl_logo_pos"):
            self._pl_logo_pos.set(self.cfg.get("logo_position", "bottom"))
        if hasattr(self, "_pl_mix"):
            mr = float(self.cfg.get("mix_ratio", 0.4))
            self._pl_mix.set(mr)
            if hasattr(self, "_pl_mix_lbl"): self._pl_mix_lbl.configure(text=f"{mr:.0%}")
        if hasattr(self, "_pl_keep"):
            if self.cfg.get("keep_orig_audio", True): self._pl_keep.select()
            else: self._pl_keep.deselect()
        if hasattr(self, "_pl_tts_engine"):
            eng = self.cfg.get("tts_engine", "edge")
            self._pl_tts_engine.set(eng)
            self._pl_on_tts_change(eng)
        if hasattr(self, "_pl_voice"): self._pl_voice.set(self.cfg.get("voice_id", "vi-VN-HoaiMyNeural"))
        if hasattr(self, "_pl_speed"): self._pl_speed.set(self.cfg.get("voice_speed", "+0%"))
        if hasattr(self, "_pl_sep_vocals"):
            if self.cfg.get("separate_vocals", False): self._pl_sep_vocals.select()
            else: self._pl_sep_vocals.deselect()
        if hasattr(self, "_pl_demucs_model"):
            self._pl_demucs_model.set(self.cfg.get("demucs_model", "htdemucs"))

        # Đồng bộ sang tab Batch & Bước 4 Watermark
        if hasattr(self, "_batch_sep_vocals"):
            if self.cfg.get("separate_vocals", False): self._batch_sep_vocals.select()
            else: self._batch_sep_vocals.deselect()
        if hasattr(self, "_batch_demucs_model"):
            self._batch_demucs_model.set(self.cfg.get("demucs_model", "htdemucs"))
        if hasattr(self, "_s4_wm_text"):
            self._s4_wm_text.delete(0, "end"); self._s4_wm_text.insert(0, str(self.cfg.get("watermark_text", "")))
        if hasattr(self, "_s4_wm_size"):
            self._s4_wm_size.delete(0, "end"); self._s4_wm_size.insert(0, str(self.cfg.get("watermark_size", "24")))
        if hasattr(self, "_s4_wm_color"):
            wc = str(self.cfg.get("watermark_color", "FFFFFF")).lstrip("#")
            self._s4_wm_color.set(wc)
            if hasattr(self, "_s4_wm_color_btn"): self._s4_wm_color_btn.configure(fg_color=f"#{wc}")
        if hasattr(self, "_s4_wm_opacity"):
            self._s4_wm_opacity.set(float(self.cfg.get("watermark_opacity", 0.6)))
        if hasattr(self, "_s4_wm_pos"):
            self._s4_wm_pos.set(self.cfg.get("watermark_position", "bottom-right"))

        self._refresh_preset_combos(name)
        self._pl_log(f"📺 Đã áp dụng Profile Kênh: '{name}'")
        messagebox.showinfo("Profile Kênh", f"✅ Đã áp dụng cấu hình kênh '{name}'!")

    def _save_channel_preset(self):
        cur = self._pl_preset_var.get() if hasattr(self, "_pl_preset_var") else ""
        dlg = ctk.CTkInputDialog(text="Nhập tên Profile Kênh (vd: Kênh Review, Kênh Tin Tức):", title="Lưu Profile Kênh")
        name = dlg.get_input()
        if not name or not name.strip():
            return
        name = name.strip()

        # Cập nhật cfg từ widget Pipeline + Watermark hiện tại trước khi lưu
        if hasattr(self, "_pl_font"): self.cfg["font_name"] = self._pl_font.get()
        if hasattr(self, "_pl_size_var"): self.cfg["font_size"] = self._pl_size_var.get()
        if hasattr(self, "_pl_margin"): self.cfg["margin_v"] = self._pl_margin.get()
        if hasattr(self, "_pl_shadow"): self.cfg["shadow"] = self._pl_shadow.get()
        if hasattr(self, "_pl_bold"): self.cfg["bold"] = bool(self._pl_bold.get())
        if hasattr(self, "_pl_caps"): self.cfg["capitalize"] = bool(self._pl_caps.get())
        if hasattr(self, "_pl_pc"): self.cfg["primary_color"] = hex_to_ass(self._pl_pc.get())
        if hasattr(self, "_pl_oc"): self.cfg["outline_color"] = hex_to_ass(self._pl_oc.get())
        if hasattr(self, "_pl_bg"): self.cfg["bg_color"] = self._pl_bg.get().lstrip("#") or "3a3a3a"
        if hasattr(self, "_pl_logo_path"): self.cfg["logo_path"] = self._pl_logo_path.get()
        if hasattr(self, "_pl_logo_sl"): self.cfg["logo_scale"] = str(round(self._pl_logo_sl.get(), 2))
        if hasattr(self, "_pl_logo_pos"): self.cfg["logo_position"] = self._pl_logo_pos.get()
        if hasattr(self, "_pl_mix"): self.cfg["mix_ratio"] = str(round(self._pl_mix.get(), 2))
        if hasattr(self, "_pl_keep"): self.cfg["keep_orig_audio"] = bool(self._pl_keep.get())
        if hasattr(self, "_pl_tts_engine"): self.cfg["tts_engine"] = self._pl_tts_engine.get()
        if hasattr(self, "_pl_voice"): self.cfg["voice_id"] = self._pl_voice.get()
        if hasattr(self, "_pl_speed"): self.cfg["voice_speed"] = self._pl_speed.get()
        if hasattr(self, "_pl_sep_vocals"): self.cfg["separate_vocals"] = bool(self._pl_sep_vocals.get())
        if hasattr(self, "_pl_demucs_model"): self.cfg["demucs_model"] = self._pl_demucs_model.get()

        extra = {}
        if hasattr(self, "_s4_wm_text"):
            extra = {
                "watermark_text": self._s4_wm_text.get().strip(),
                "watermark_font": self._s4_wm_font.get().strip(),
                "watermark_size": self._s4_wm_size.get().strip() or "24",
                "watermark_color": self._s4_wm_color.get().strip() or "FFFFFF",
                "watermark_opacity": float(self._s4_wm_opacity.get()),
                "watermark_position": self._s4_wm_pos.get() or "bottom-right",
                "watermark_box": bool(self._s4_wm_box.get()),
            }
        preset_data = channel_presets.extract_preset_from_cfg(self.cfg, extra=extra)
        channel_presets.save_preset(name, preset_data)
        self._refresh_preset_combos(name)
        self._pl_log(f"💾 Đã lưu Profile Kênh: '{name}'")
        messagebox.showinfo("Profile Kênh", f"✅ Đã lưu Profile '{name}'!")

    def _delete_channel_preset(self, name: str):
        if not name:
            return
        if not messagebox.askyesno("Xoá Profile", f"Bạn có chắc muốn xoá Profile '{name}'?"):
            return
        channel_presets.delete_preset(name)
        self._refresh_preset_combos()
        self._pl_log(f"🗑 Đã xoá Profile Kênh: '{name}'")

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
            anim=self._s4_to_anim.get() if hasattr(self, "_s4_to_anim") else "fade",
        )
        items = [
            TextOverlayItem(text=it["text"], start=it["start"], end=it["end"])
            for it in self._s4_text_overlays
        ]
        return style, items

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
                row, text=f"{preview}", font=("Arial", 10), text_color=C["fg"], anchor="w"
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

            # ── QUAN-Transcribe (STT tiếng Việt, môi trường riêng) ──────────
            if step1_quan:
                quan_items = [{
                    "name":      "QUAN-Transcribe (vi)",
                    "size":      "vài GB",
                    "cached_fn": step1_quan.is_installed,
                    "dl_fn":     lambda log: step1_quan.install(_get_real_python_exe(), log_fn=log, hf_token=self.cfg.get("hf_token", "")),
                    "del_fn":    step1_quan.uninstall,
                }]
                next_r = _build_section(scroll, "QUAN-TRANSCRIBE STT", quan_items, next_r)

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
        assets_dir = os.path.join(os.path.dirname(__file__), "assets")
        self._about_imgs = []  # giữ reference ảnh CTkImage tránh bị GC

        def _open_qr_popup(title: str, path: str, note: str):
            if not os.path.exists(path):
                return
            dlg = ctk.CTkToplevel(self)
            dlg.title(title)
            dlg.configure(fg_color=C["bg"])
            dlg.resizable(False, False)
            dlg.grab_set()
            try:
                raw = Image.open(path).convert("RGB")
                max_h = 560
                scale = min(1.0, max_h / raw.height)
                sz = (int(raw.width * scale), int(raw.height * scale))
                cimg = ctk.CTkImage(light_image=raw, dark_image=raw, size=sz)
                dlg._qr_img = cimg
                ctk.CTkLabel(dlg, text=title, font=("Segoe UI", 14, "bold"),
                             text_color=C["pink"]).pack(pady=(14, 6))
                ctk.CTkLabel(dlg, image=cimg, text="").pack(padx=18, pady=4)
                ctk.CTkLabel(dlg, text=note, font=("Arial", 11),
                             text_color=C["muted"]).pack(pady=(4, 14))
            except Exception as e:
                ctk.CTkLabel(dlg, text=f"Không mở được ảnh QR: {e}",
                             text_color=C["red"]).pack(padx=20, pady=20)

        # ── Wrapper scroll ────────────────────────────────────────────────────
        scroll = ctk.CTkScrollableFrame(tab, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=16, pady=12)

        # ── Logo / Tên tool ───────────────────────────────────────────────────
        logo_frame = _card(scroll, corner_radius=14)
        logo_frame.pack(fill="x", pady=(0, 14))

        top_hero = ctk.CTkFrame(logo_frame, fg_color="transparent")
        top_hero.pack(pady=(18, 12))

        logo_path = os.path.join(assets_dir, "kudenkudo_logo_trim.png")
        if os.path.exists(logo_path):
            try:
                lim = Image.open(logo_path).convert("RGBA")
                limg = ctk.CTkImage(light_image=lim, dark_image=lim, size=(158, 150))
                self._about_imgs.append(limg)
                ctk.CTkLabel(top_hero, image=limg, text="").pack(side="left", padx=(0, 22))
            except Exception:
                pass

        hero_txt = ctk.CTkFrame(top_hero, fg_color="transparent")
        hero_txt.pack(side="left")
        name_row = ctk.CTkFrame(hero_txt, fg_color="transparent")
        name_row.pack(anchor="w")
        ctk.CTkLabel(name_row, text="Kuden", font=("Segoe UI", 34, "bold"),
                     text_color=C["accent"]).pack(side="left")
        ctk.CTkLabel(name_row, text="Kudo", font=("Segoe UI", 34, "bold"),
                     text_color=C["pink"]).pack(side="left")
        ctk.CTkLabel(hero_txt, text=f"VIDEO MASTER PRO  ·  v{CURRENT_VERSION}",
                     font=("Segoe UI", 15, "bold"), text_color=C["amber"]).pack(anchor="w", pady=(2, 4))
        ctk.CTkLabel(hero_txt, text="🎬  AI Dubbing · Phụ Đề · Lồng Tiếng · Render",
                     font=("Arial", 12), text_color=C["muted"]).pack(anchor="w")

        # ── Phần: DONATE / ỦNG HỘ TÁC GIẢ (2 QR cạnh nhau) ────────────────────
        donate_frame = _card(scroll, corner_radius=14, border_color="#4D2D36")
        donate_frame.pack(fill="x", pady=(0, 14))

        dh = ctk.CTkFrame(donate_frame, fg_color="transparent")
        dh.pack(fill="x", padx=18, pady=(16, 4))
        ctk.CTkLabel(
            dh, text="💖  ỦNG HỘ TÁC GIẢ (DONATE)",
            font=("Courier New", 13, "bold"), text_color=C["pink"],
        ).pack(side="left")
        ctk.CTkLabel(
            dh, text="Bấm vào mã QR để phóng to khi quét",
            font=("Arial", 10, "italic"), text_color=C["dim"],
        ).pack(side="right")

        ctk.CTkLabel(
            donate_frame,
            text="Tool hoàn toàn miễn phí! Nếu thấy hữu ích, bạn có thể mời KudenKudo một ly cà phê ☕ — cảm ơn bạn rất nhiều!",
            font=("Arial", 11), text_color=C["text2"], justify="left",
        ).pack(anchor="w", padx=18, pady=(0, 10))

        qr_grid = ctk.CTkFrame(donate_frame, fg_color="transparent")
        qr_grid.pack(fill="x", padx=14, pady=(0, 16))
        qr_grid.grid_columnconfigure((0, 1), weight=1, uniform="qr")

        _qrs = [
            (
                0,
                "🏦  ZaloPay · VietQR (50+ ngân hàng)",
                "PHAN HUYNH LONG",
                "Quét bằng mọi app ngân hàng / ZaloPay",
                os.path.join(assets_dir, "donate_zalopay.jpg"),
                C["accent"],
            ),
            (
                1,
                "💜  MoMo · VietQR / Napas 247",
                "PHAN HUYNH LONG  ·  *******271",
                "Quét bằng MoMo hoặc app ngân hàng",
                os.path.join(assets_dir, "donate_momo.jpg"),
                C["pink"],
            ),
        ]

        for col, title, owner, sub, qpath, accent_col in _qrs:
            qcard = ctk.CTkFrame(qr_grid, fg_color=C["card2"], corner_radius=12,
                                 border_width=1, border_color=C["border"])
            qcard.grid(row=0, column=col, sticky="nsew", padx=8, pady=4)

            ctk.CTkLabel(qcard, text=title, font=("Segoe UI", 12, "bold"),
                         text_color=accent_col).pack(pady=(12, 8))

            if os.path.exists(qpath):
                try:
                    raw = Image.open(qpath).convert("RGB")
                    max_h = 260
                    scale = min(1.0, max_h / raw.height)
                    sz = (int(raw.width * scale), int(raw.height * scale))
                    qimg = ctk.CTkImage(light_image=raw, dark_image=raw, size=sz)
                    self._about_imgs.append(qimg)
                    qlbl = ctk.CTkLabel(qcard, image=qimg, text="", cursor="hand2")
                    qlbl.pack(pady=4)
                    qlbl.bind(
                        "<Button-1>",
                        lambda _e, t=title, p=qpath, n=f"{owner} — {sub}": _open_qr_popup(t, p, n),
                    )
                except Exception as e:
                    ctk.CTkLabel(qcard, text=f"Lỗi tải QR: {e}", text_color=C["red"]).pack(pady=20)
            else:
                ctk.CTkLabel(qcard, text="(Chưa tìm thấy ảnh QR)", text_color=C["dim"]).pack(pady=20)

            ctk.CTkLabel(qcard, text=owner, font=("Segoe UI", 12, "bold"),
                         text_color=C["text"]).pack(pady=(6, 0))
            ctk.CTkLabel(qcard, text=sub, font=("Arial", 10),
                         text_color=C["muted"]).pack(pady=(2, 8))
            ctk.CTkButton(
                qcard, text="🔍 Phóng to mã QR", height=26, width=140, corner_radius=7,
                fg_color=C["card"], hover_color=C["border"], text_color=accent_col,
                font=("Arial", 10, "bold"),
                command=lambda t=title, p=qpath, n=f"{owner} — {sub}": _open_qr_popup(t, p, n),
            ).pack(pady=(0, 12))

        # ── Phần: Thông tin phân phối ─────────────────────────────────────────
        info_frame = _card(scroll, corner_radius=12)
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
            text="© 2025 Kudenkudo · Miễn phí · Không thương mại",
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