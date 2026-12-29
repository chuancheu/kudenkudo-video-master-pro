"""
timeline_widget.py — Widget timeline đa track kiểu CapCut
=========================================================
Nhúng vào app.py như một CTkFrame trong tab mới.

Tính năng:
  - 3 track: Video / Giọng đọc / Phụ đề
  - Ruler thời gian có ticks động theo zoom
  - Kéo thả clip để di chuyển
  - Kéo cạnh trái/phải để resize timestamp
  - Double-click chỉnh text phụ đề inline dialog
  - Zoom in/out + Fit to window
  - Playhead click-to-set trên ruler
  - Undo/redo (50 bước)
  - Xoá clip được chọn
  - Import từ SRT / Export ra SRT
  - Callback on_change(clips) khi có thay đổi
"""
from __future__ import annotations
import re, copy, os, time, subprocess, threading, array
import tkinter as tk
import customtkinter as ctk
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

# ── Layout ───────────────────────────────────────────────────────────────────
RULER_H  = 24
TRACK_H  = 36
LABEL_W  = 176
HANDLE_W = 9
MIN_DUR  = 0.08   # giây tối thiểu của một clip
BASE_PPS = 100.0  # pixels / giây tại zoom 100%
MIN_PPS  = 0.02   # zoom-out tối đa (~1 giờ vừa khung hình)
MAX_PPS  = 1000.0

# ── Track meta ────────────────────────────────────────────────────────────────
_TRACKS = [
    {"id": "video",    "label": "📹 Video"},
    {"id": "image",    "label": "🖼️ Logo / Ảnh"},
    {"id": "audio",    "label": "🎙 Giọng"},
    {"id": "bgm",      "label": "🎼 Nhạc"},
    {"id": "sfx",      "label": "🔊 SFX"},
    {"id": "subtitle", "label": "📝 Phụ đề"},
]
_AUDIO_TRACKS = ("video", "audio", "bgm", "sfx")
_WAVE_COL = {
    "video": "#92d0ff",
    "audio": "#dfd0ff",
    "bgm":   "#a6f7dc",
    "sfx":   "#f5f5f4",
}
_WAVE_MUTED_COL = "#575161"

# ── Colors (CapCut Desktop Studio Dark) ───────────────────────────────────────
_BG        = "#121316"
_RULER_BG  = "#0B0C0E"
_RULER_FG  = "#343944"
_RULER_TXT = "#8B92A5"
_TRACK_0   = "#16181D"
_TRACK_1   = "#1B1E24"
_BORDER    = "#2A2E37"
_TEXT      = "#F4F6FA"
_DIM       = "#5E6475"
_SEL       = "#CCCCCC"         # Xám 80% nổi bật
_PLAYHEAD  = "#FFFFFF"         # trắng sáng
_CLIP_RADIUS = 8              # bo góc clip kiểu thẻ CapCut

# Màu hài hòa tông xám 80% cho từng track trên Timeline
_CLIP_COL = {
    "video":    "#4B5563",   # xám slate
    "image":    "#6B7280",   # xám trung tính
    "audio":    "#52525B",   # xám kẽm
    "bgm":      "#64748B",   # xám xanh nhẹ
    "sfx":      "#78716C",   # xám ấm SFX
    "subtitle": "#71717A",   # xám sáng
}


# ── Data ─────────────────────────────────────────────────────────────────────
@dataclass
class Clip:
    id:             int
    track:          str    # "video" | "image" | "audio" | "bgm" | "subtitle"
    start:          float  # seconds
    end:            float  # seconds
    text:           str    = ""
    label:          str    = ""  # fallback display label (filename etc.)
    path:           str    = ""  # source file path (video/audio/bgm/image)
    src_start:      float  = 0.0 # trim offset inside source file (seconds)
    transition:     str    = "none"  # xfade transition into this clip
    transition_dur: float  = 0.5     # transition duration (seconds)

    @property
    def duration(self) -> float:
        return max(self.end - self.start, MIN_DUR)


# ── Widget ────────────────────────────────────────────────────────────────────
class TimelineWidget(ctk.CTkFrame):
    """
    Dùng:
        tl = TimelineWidget(parent, on_change=my_callback)
        tl.pack(fill="both", expand=True)

        tl.set_video("ten_video.mp4", duration=120.0)
        tl.set_audio("voice.mp3",    duration=118.5)
        tl.load_srt("vi.srt")

        srt_path = tl.export_srt("vi_edited.srt")
    """

    def __init__(self, master, on_change: Callable | None = None,
                 on_select: Callable | None = None,
                 on_seek: Callable | None = None,
                 on_auto_sub: Callable | None = None,
                 on_mixer_change: Callable | None = None,
                 ffmpeg_path: str = "ffmpeg", **kw):
        super().__init__(master, fg_color=_BG, **kw)
        self._clips:     list[Clip] = []
        self._next_id    = 0
        self._pps        = BASE_PPS       # pixels per second (zoom state)
        self._total      = 60.0           # tổng độ dài timeline (giây)
        self._playhead   = 0.0
        self._selected:  int | None = None
        self._selected_ids: set[int] = set()
        self._marquee:   tuple[float, float, float, float] | None = None
        self._marquee_add: bool = False
        self._drag:      dict | None = None
        self._history:   list        = []
        self._redo_stack: list       = []
        self._on_change  = on_change
        self._on_select  = on_select      # callback(Clip | None) khi chọn clip
        self._on_seek    = on_seek        # callback(seconds) khi click/kéo playhead trên ruler
        self._on_auto_sub = on_auto_sub   # callback mở hộp thoại Auto Subtitle (CapCut Auto Captions)
        self._on_mixer_change = on_mixer_change  # callback(track, volume, muted)
        self._ffmpeg_path = ffmpeg_path or "ffmpeg"
        self._track_waveforms: dict[str, tuple[list[float], float]] = {}  # track/path -> (peaks, dur)
        self._wave_req_seq: dict[str, int] = {}
        self._mixer: dict[str, dict] = {
            "video": {"vol": 1.0,  "muted": False, "max_vol": 2.0},
            "audio": {"vol": 1.0,  "muted": False, "max_vol": 2.0},
            "bgm":   {"vol": 0.25, "muted": False, "max_vol": 1.0},
            "sfx":   {"vol": 0.9,  "muted": False, "max_vol": 2.0},
        }
        self._mixer_drag_track: str | None = None
        self._scrubbing  = False          # đang kéo playhead trên ruler
        self._user_scroll_t = 0.0         # lần cuối người dùng tự cuộn timeline
        self._scrub_last = None
        self._pan: dict | None = None     # đang kéo nền timeline để cuộn ngang
        self._last_view = None
        self._sr = None                   # scrollregion đã đặt (tránh đặt lại vô ích)
        self._redraw_job = None
        self._build_ui()

    # ─────────────────────────────────────────────────── BUILD UI ────────────

    def _build_ui(self):
        # ── Toolbar ──────────────────────────────────────────────────────────
        tb = ctk.CTkFrame(self, fg_color="#100e12", height=38, corner_radius=0)
        self._tb = tb
        tb.pack(fill="x")
        tb.pack_propagate(False)

        ctk.CTkLabel(tb, text="  🎬  Timeline",
                     font=("Segoe UI", 12, "bold"), text_color="#f5f2f7").pack(side="left", padx=(0, 8))

        btn_kw = dict(height=26, fg_color="#201c26", hover_color="#2d2735",
                      text_color="#d8d1de", corner_radius=7, font=("Segoe UI", 11))

        # Nhóm 1: Điều khiển / chỉnh sửa
        for txt, cmd, w in [
            ("⏮ Đầu",   self._go_start,        64),
            ("✂ Tách",   self._split_selected,  64),
            ("✨ Chuyển cảnh", self._open_selected_transition, 102),
            ("⟲ Undo",   self._undo,            68),
            ("⟳ Redo",   self._redo,            68),
            ("🗑 Xóa",   self._delete_selected, 64),
        ]:
            ctk.CTkButton(tb, text=txt, width=w, command=cmd, **btn_kw).pack(
                side="left", padx=2, pady=6)

        ctk.CTkFrame(tb, width=1, fg_color="#322c39").pack(
            side="left", padx=8, fill="y", pady=8)

        # Nhóm 2: Tạo phụ đề / text (tông xám 80%)
        for txt, cmd, w, fg, hfg in [
            ("＋ Thêm Text", self._add_text_dialog, 96, "#2C2F36", "#3A3E47"),
            ("🎙 Auto Sub",  self._trigger_auto_sub, 92, "#2C2F36", "#3A3E47"),
        ]:
            ctk.CTkButton(tb, text=txt, width=w, command=cmd, height=26,
                          fg_color=fg, hover_color=hfg, text_color=_SEL,
                          border_width=1, border_color="#4A4E58",
                          corner_radius=7, font=("Segoe UI", 11, "bold")
                          ).pack(side="left", padx=2, pady=6)

        ctk.CTkFrame(tb, width=1, fg_color="#322c39").pack(
            side="left", padx=8, fill="y", pady=8)

        # Nhóm 3: Xuất / Lưu SRT (coral pink Kudo)
        ctk.CTkButton(tb, text="Export SRT", width=88, command=self._export_srt_dialog,
                      fg_color="#3a2128", hover_color="#4f2d37",
                      text_color="#F799A4", corner_radius=7, height=26,
                      border_width=1, border_color="#7a3e4d",
                      font=("Segoe UI", 11, "bold")
                      ).pack(side="left", padx=2, pady=6)

        # Zoom (right side)
        ctk.CTkButton(tb, text="⊡ Fit", width=54, command=self._fit_zoom,
                      **btn_kw).pack(side="right", padx=(2, 8), pady=6)
        ctk.CTkButton(tb, text="＋", width=30, command=lambda: self._zoom_by(1.4),
                      **btn_kw).pack(side="right", padx=2, pady=6)
        self._zoom_var = tk.StringVar(value="100%")
        ctk.CTkLabel(tb, textvariable=self._zoom_var, width=48,
                     text_color="#92929e", font=("Consolas", 10)
                     ).pack(side="right", padx=2)
        ctk.CTkButton(tb, text="－", width=30, command=lambda: self._zoom_by(1/1.4),
                      **btn_kw).pack(side="right", padx=2, pady=6)

        ctk.CTkFrame(self, height=1, fg_color=_BORDER, corner_radius=0).pack(fill="x")

        # ── Body: labels | canvas ─────────────────────────────────────────────
        body = tk.Frame(self, bg=_BG)
        body.pack(fill="both", expand=True)

        # Label column (fixed, không scroll)
        self._lbl_cv = tk.Canvas(body, width=LABEL_W, bg=_RULER_BG,
                                  highlightthickness=0)
        self._lbl_cv.pack(side="left", fill="y")
        self._lbl_cv.bind("<ButtonPress-1>",   self._on_lbl_press)
        self._lbl_cv.bind("<B1-Motion>",       self._on_lbl_drag)
        self._lbl_cv.bind("<ButtonRelease-1>", self._on_lbl_release)

        # Vạch ngăn rõ giữa cột tên track và vùng timeline
        tk.Frame(body, width=1, bg=_BORDER).pack(side="left", fill="y")

        # Main timeline canvas
        right = tk.Frame(body, bg=_BG)
        right.pack(side="left", fill="both", expand=True)

        self._cv   = tk.Canvas(right, bg=_TRACK_0, highlightthickness=0,
                                cursor="arrow",
                                height=RULER_H + len(_TRACKS) * TRACK_H + 4)
        self._hbar = ctk.CTkScrollbar(
            right, orientation="horizontal",
            command=self._on_hscroll,
            height=12, corner_radius=6,
            fg_color="#121216",
            button_color="#343442",
            button_hover_color=_SEL,
        )
        self._cv.configure(xscrollcommand=self._on_xscroll)
        self._hbar.pack(side="bottom", fill="x", padx=2, pady=(2, 2))
        self._cv.pack(fill="both", expand=True)

        # ── Bind events ───────────────────────────────────────────────────────
        self._cv.bind("<Configure>",       lambda e: self._redraw())
        self._cv.bind("<ButtonPress-1>",   self._on_press)
        self._cv.bind("<B1-Motion>",       self._on_drag)
        self._cv.bind("<ButtonRelease-1>", self._on_release)
        self._cv.bind("<Double-Button-1>", self._on_dbl)
        self._cv.bind("<MouseWheel>",      self._on_wheel)
        self._cv.bind("<ButtonPress-2>",   lambda e: setattr(self, "_pan", dict(x=e.x, left=self._cv.canvasx(0))))
        self._cv.bind("<B2-Motion>",       self._on_drag)
        self._cv.bind("<ButtonRelease-2>", lambda e: setattr(self, "_pan", None))
        self._cv.bind("<Delete>",          lambda e: self._delete_selected())
        self._cv.bind("<Control-a>",       self._select_all)
        self._cv.bind("<Button-4>",        lambda e: (setattr(self, "_user_scroll_t", time.time()), self._cv.xview_scroll(-1, "units")))
        self._cv.bind("<Button-5>",        lambda e: (setattr(self, "_user_scroll_t", time.time()), self._cv.xview_scroll(1,  "units")))

    # ─────────────────────────────────────────────────── PUBLIC API ──────────

    def load_srt(self, path: str) -> None:
        """Đọc file SRT, tạo subtitle clip, giữ nguyên video/audio clip."""
        entries = _parse_srt(path)
        self._clips = [c for c in self._clips if c.track != "subtitle"]
        for e in entries:
            self._new_clip("subtitle", e["start"], e["end"], e["text"])
        if entries:
            self._total = max(self._total, entries[-1]["end"] + 3.0)
        self._fit_zoom()
        self._redraw()

    def set_ffmpeg_path(self, path: str) -> None:
        self._ffmpeg_path = path or "ffmpeg"

    def set_track_mixer(self, track: str, volume: float | None = None,
                        muted: bool | None = None, notify: bool = False) -> None:
        """Cập nhật âm lượng / mute cho track âm thanh (video, audio, bgm)."""
        m = self._mixer.get(track)
        if m is None:
            return
        if volume is not None:
            m["vol"] = max(0.0, min(m["max_vol"], float(volume)))
        if muted is not None:
            m["muted"] = bool(muted)
        self._redraw()
        if notify and self._on_mixer_change:
            self._on_mixer_change(track, m["vol"], m["muted"])

    def get_track_mixer(self, track: str) -> tuple[float, bool]:
        m = self._mixer.get(track)
        if m is None:
            return 1.0, False
        return float(m["vol"]), bool(m["muted"])

    def _load_waveform_async(self, track: str, path: str | None, duration: float) -> None:
        key = path if path else track
        seq = self._wave_req_seq.get(key, 0) + 1
        self._wave_req_seq[key] = seq
        if key in self._track_waveforms:
            return
        if not path or not os.path.isfile(path):
            return

        def _worker():
            peaks = _extract_waveform_peaks(self._ffmpeg_path, path, num_bins=600)
            if not peaks:
                return
            def _apply():
                if self._wave_req_seq.get(key) != seq:
                    return
                self._track_waveforms[key] = (peaks, max(float(duration), 0.1))
                self._redraw()
            try:
                self.after(0, _apply)
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def set_video(self, label: str, duration: float, path: str | None = None) -> None:
        self._clips = [c for c in self._clips if c.track != "video"]
        self._new_clip("video", 0.0, duration, label=label, path=path or "")
        self._total = max(self._total, duration + 3.0)
        self._load_waveform_async("video", path, duration)
        self._fit_zoom()

    def add_video_clip(self, label: str, duration: float, path: str = "",
                       transition: str = "fade", transition_dur: float = 0.5) -> Clip:
        """Thêm một clip video / B-roll nối tiếp vào track Video."""
        self._push()
        v_clips = self.get_video_clips()
        start_t = v_clips[-1].end if v_clips else 0.0
        trans = transition if v_clips else "none"
        c = self._new_clip("video", start_t, start_t + max(duration, MIN_DUR),
                           label=label, path=path, transition=trans,
                           transition_dur=transition_dur)
        self._total = max(self._total, c.end + 3.0)
        self._load_waveform_async("video", path, duration)
        self._selected = c.id
        self._redraw()
        if self._on_change:
            self._on_change(self._clips)
        return c

    def get_video_clips(self) -> list[Clip]:
        return sorted((c for c in self._clips if c.track == "video"),
                      key=lambda c: c.start)

    def add_sfx_clip(self, label: str, duration: float, path: str,
                     start: float | None = None) -> Clip:
        """Chèn hiệu ứng âm thanh (SFX) tại playhead hoặc mốc `start`."""
        self._push()
        st = self._playhead if start is None else max(0.0, float(start))
        dur = max(float(duration), MIN_DUR)
        c = self._new_clip("sfx", st, st + dur, label=label, path=path)
        self._total = max(self._total, c.end + 3.0)
        self._load_waveform_async("sfx", path, dur)
        self._selected = c.id
        self._selected_ids = {c.id}
        self._redraw()
        if self._on_change:
            self._on_change(self._clips)
        return c

    def get_sfx_clips(self) -> list[Clip]:
        return sorted((c for c in self._clips if c.track == "sfx"),
                      key=lambda c: c.start)

    def set_audio(self, label: str, duration: float, path: str | None = None) -> None:
        self._clips = [c for c in self._clips if c.track != "audio"]
        self._new_clip("audio", 0.0, duration, label=label, path=path or "")
        self._total = max(self._total, duration + 3.0)
        self._load_waveform_async("audio", path, duration)
        if any(c.track in ("video", "subtitle") for c in self._clips):
            self._redraw()          # đã có video/phụ đề: giữ zoom, audio dài thì cuộn tiếp
        else:
            self._fit_zoom()

    def set_bgm(self, label: str, duration: float, path: str | None = None) -> None:
        """Nạp nhạc nền (BGM) vào track 3 trên Timeline kiểu CapCut."""
        self._clips = [c for c in self._clips if c.track != "bgm"]
        self._new_clip("bgm", 0.0, duration, label=label, path=path or "")
        self._total = max(self._total, duration + 3.0)
        self._load_waveform_async("bgm", path, duration)
        if any(c.track in ("video", "subtitle") for c in self._clips):
            self._redraw()
        else:
            self._fit_zoom()

    def set_image(self, label: str, duration: float, start: float = 0.0) -> None:
        """Nạp hình ảnh / Logo vào track 'image' trên Timeline."""
        self._clips = [c for c in self._clips if c.track != "image"]
        self._new_clip("image", start, start + max(duration, MIN_DUR), label=label)
        self._total = max(self._total, start + duration + 3.0)
        if any(c.track in ("video", "subtitle") for c in self._clips):
            self._redraw()
        else:
            self._fit_zoom()

    def get_image_clips(self) -> list[Clip]:
        return sorted((c for c in self._clips if c.track == "image"),
                      key=lambda c: c.start)

    def clear_track(self, track: str) -> None:
        """Xóa toàn bộ clip của một track cụ thể (video, audio, bgm, image, subtitle)."""
        self._push()
        self._clips = [c for c in self._clips if c.track != track]
        self._track_waveforms.pop(track, None)
        valid_ids = {c.id for c in self._clips}
        self._selected_ids &= valid_ids
        if self._selected is not None and self._selected not in valid_ids:
            self._selected = next(iter(self._selected_ids), None)
        rem_end = self._content_end()
        self._total = max(60.0, rem_end + 3.0) if rem_end > 0 else 60.0
        self._redraw()
        if self._on_change:
            self._on_change(self._clips)

    def export_srt(self, path: str) -> int:
        subs = sorted(
            (c for c in self._clips if c.track == "subtitle"),
            key=lambda c: c.start,
        )
        lines: list[str] = []
        for i, c in enumerate(subs, 1):
            lines += [str(i), f"{_ts(c.start)} --> {_ts(c.end)}", c.text, ""]
        Path(path).write_text("\n".join(lines), encoding="utf-8")
        return len(subs)

    def get_subtitle_clips(self) -> list[Clip]:
        return sorted((c for c in self._clips if c.track == "subtitle"),
                      key=lambda c: c.start)

    def add_toolbar_button(self, text: str, command, width: int = 110, **kw) -> "ctk.CTkButton":
        """Thêm nút vào thanh công cụ (bên trái, sau Export SRT)."""
        opts = dict(height=26, corner_radius=7, fg_color="#123a29", hover_color="#19523a",
                    text_color="#86efac", border_width=1, border_color="#1f6647",
                    font=("Segoe UI", 11, "bold"))
        opts.update(kw)
        b = ctk.CTkButton(self._tb, text=text, width=width, command=command, **opts)
        b.pack(side="left", padx=2, pady=6)
        return b

    def set_playhead(self, seconds: float) -> None:
        self._playhead = max(0.0, seconds)
        self._redraw()

    def _on_hscroll(self, *args):
        """Người dùng tự cuộn (kéo thanh cuộn) -> tạm ngừng tự đuổi theo playhead."""
        self._user_scroll_t = time.time()
        self._cv.xview(*args)

    def move_playhead(self, seconds: float, follow: bool = True) -> None:
        """Dời playhead NHẸ (chỉ vẽ lại playhead, không vẽ lại cả timeline) —
        dùng khi video đang phát. follow=True: tự cuộn ngang theo playhead."""
        self._playhead = max(0.0, seconds)
        self._cv.delete("playhead")
        self._draw_playhead(self._total_h())
        self._update_playhead_label()
        # Chỉ tự cuộn theo khi video đang phát và playhead chạy ra mép PHẢI khung nhìn;
        # nếu người dùng vừa tự cuộn (<3s) thì để yên — trước đây chỗ này giật view về
        # playhead liên tục nên không thể kéo timeline về phía trước (về đầu) khi đang phát.
        if follow and (time.time() - self._user_scroll_t) > 3.0:
            x = self._s2x(self._playhead)
            left = self._cv.canvasx(0)
            right = left + self._cv.winfo_width()
            if x > right - 24:
                self._cv.xview_moveto(max(0.0, (x - 40) / max(1, self._total_w())))

    def clear(self) -> None:
        self._push()
        self._clips.clear()
        self._track_waveforms.clear()
        self._selected = None
        self._selected_ids.clear()
        self._total = 60.0
        self._playhead = 0.0
        self._redraw()
        if self._on_change:
            self._on_change(self._clips)

    # ─────────────────────────────────────────────── CLIP INTERNALS ──────────

    def _new_clip(self, track: str, start: float, end: float,
                  text: str = "", label: str = "", path: str = "",
                  src_start: float = 0.0, transition: str = "none",
                  transition_dur: float = 0.5) -> Clip:
        c = Clip(id=self._next_id, track=track,
                 start=round(start, 3), end=round(end, 3),
                 text=text, label=label or text, path=path,
                 src_start=round(src_start, 3), transition=transition,
                 transition_dur=round(transition_dur, 2))
        self._next_id += 1
        self._clips.append(c)
        return c

    def _by_id(self, cid: int) -> Clip | None:
        return next((c for c in self._clips if c.id == cid), None)

    def _push(self):
        self._history.append(copy.deepcopy(self._clips))
        self._redo_stack.clear()
        if len(self._history) > 50:
            self._history.pop(0)

    def _undo(self):
        if not self._history:
            return
        self._redo_stack.append(copy.deepcopy(self._clips))
        self._clips    = self._history.pop()
        self._selected = None
        self._selected_ids.clear()
        self._redraw()
        if self._on_change:
            self._on_change(self._clips)

    def _redo(self):
        if not self._redo_stack:
            return
        self._history.append(copy.deepcopy(self._clips))
        self._clips    = self._redo_stack.pop()
        self._selected = None
        self._selected_ids.clear()
        self._redraw()
        if self._on_change:
            self._on_change(self._clips)

    def _select_all(self, _e=None):
        self._selected_ids = {c.id for c in self._clips}
        self._selected = self._clips[0].id if self._clips else None
        self._redraw()
        return "break"

    def _delete_selected(self):
        targets = set(self._selected_ids)
        if self._selected is not None:
            targets.add(self._selected)
        if not targets:
            return
        self._push()
        self._clips    = [c for c in self._clips if c.id not in targets]
        self._selected = None
        self._selected_ids.clear()
        self._redraw()
        if self._on_change:
            self._on_change(self._clips)

    def _split_selected(self):
        """Tách clip (Split kiểu CapCut) tại vị trí Playhead hiện tại."""
        if self._selected is None:
            return
        clip = self._by_id(self._selected)
        if not clip or clip.track not in ("subtitle", "image", "video"):
            return
        t = self._playhead
        if clip.start + 0.15 < t < clip.end - 0.15:
            self._push()
            old_end = clip.end
            clip.end = round(t, 3)
            new_src_start = clip.src_start + (t - clip.start) if clip.track == "video" else 0.0
            # Clip mới từ playhead tới end cũ
            new_c = self._new_clip(
                clip.track, round(t, 3), old_end,
                text=clip.text, label=clip.label, path=clip.path,
                src_start=new_src_start, transition="none",
                transition_dur=clip.transition_dur,
            )
            self._selected = new_c.id
            self._redraw()
            if self._on_change:
                self._on_change(self._clips)

    # ─────────────────────────────────────────── COORDINATE HELPERS ──────────

    def _s2x(self, s: float) -> float:
        return s * self._pps

    def _x2s(self, cx: float) -> float:
        return cx / self._pps

    def _track_y(self, tid: str) -> int:
        idx = next((i for i, t in enumerate(_TRACKS) if t["id"] == tid), 0)
        return RULER_H + idx * TRACK_H

    def _cx(self, ex: int) -> float:
        """event x → canvas x (scroll-adjusted)"""
        return self._cv.canvasx(ex)

    def _content_end(self) -> float:
        """Đầu cuối nội dung CHÍNH (video + phụ đề + ảnh); không có thì lấy audio."""
        ends = [c.end for c in self._clips if c.track in ("video", "subtitle", "image")]
        if not ends:
            ends = [c.end for c in self._clips]
        return max(ends) if ends else 0.0

    def _scroll_end(self) -> float:
        """Độ dài vùng CUỘN. Audio dài bất thường (vd nhạc 1 giờ 53 phút) KHÔNG được
        kéo giãn timeline theo (trước đây rộng ~680.000px -> Tk không vẽ nổi, thanh cuộn
        co về 1 điểm nên không kéo về đầu được); phần dư bị cắt, clip hiện mũi tên →."""
        ce = self._content_end()
        mx = max([c.end for c in self._clips] or [0.0])
        end = max(ce, min(mx, ce * 3 + 30)) if ce > 0 else mx
        return max(end + 3.0, 10.0)

    def _total_w(self) -> int:
        return max(int(self._s2x(self._scroll_end())) + 200,
                   self._cv.winfo_width() or 800)

    def _vis(self):
        """Khoảng x (canvas) đang nhìn thấy + đệm 300px: chỉ VẼ phần này."""
        l = self._cv.canvasx(0)
        w = max(self._cv.winfo_width(), 400)
        return max(0.0, l - 300), min(float(self._total_w()), l + w + 300)

    def _total_h(self) -> int:
        return RULER_H + len(_TRACKS) * TRACK_H + 6

    # ─────────────────────────────────────────────────── HIT TEST ────────────

    def _hit(self, cx: float, cy: float):
        """Return (clip_id, mode) — mode: 'left' | 'right' | 'move' | None"""
        if cy < RULER_H:
            return None, None
        for c in reversed(self._clips):
            ty = self._track_y(c.track)
            if not (ty <= cy < ty + TRACK_H - 2):
                continue
            x1, x2 = self._s2x(c.start), self._s2x(c.end)
            if x1 <= cx <= x1 + HANDLE_W:
                return c.id, "left"
            if x2 - HANDLE_W <= cx <= x2:
                return c.id, "right"
            if x1 < cx < x2:
                return c.id, "move"
        return None, None

    # ─────────────────────────────────────────────────────── EVENTS ──────────

    def _on_press(self, e):
        self._cv.focus_set()
        cx, cy = self._cx(e.x), e.y
        if cy < RULER_H:
            self._scrubbing = True
            t = max(0.0, self._x2s(cx))
            self._scrub_last = t
            self.move_playhead(t, follow=False)
            if self._on_seek:
                self._on_seek(t)
            self._fire_select_at_playhead()
            return
        ctrl = bool(e.state & 0x0004)
        cid, mode = self._hit(cx, cy)
        if cid is None:
            # Kéo trên nền trống: vẽ khung chọn nhiều clip (Marquee Select);
            # giữ Ctrl để cộng thêm vào vùng chọn hiện tại.
            self._marquee = (cx, cy, cx, cy)
            self._marquee_add = ctrl
            if not ctrl:
                self._selected = None
                self._selected_ids.clear()
                if self._on_select:
                    self._on_select(None)
            self._redraw()
            return

        if ctrl:
            if cid in self._selected_ids:
                self._selected_ids.discard(cid)
                self._selected = next(iter(self._selected_ids), None)
            else:
                self._selected_ids.add(cid)
                self._selected = cid
            clip = self._by_id(self._selected) if self._selected is not None else None
            if self._on_select:
                self._on_select(clip)
            self._redraw()
            return

        if cid not in self._selected_ids:
            self._selected_ids = {cid}
        self._selected = cid
        clip = self._by_id(cid)
        if self._on_select:
            self._on_select(clip)

        group_orig = {}
        if mode == "move" and len(self._selected_ids) > 1:
            for gc in self._clips:
                if gc.id in self._selected_ids:
                    group_orig[gc.id] = (gc.start, gc.end)

        self._drag = dict(cid=cid, mode=mode, start_cx=cx,
                          orig_s=clip.start, orig_e=clip.end,
                          orig_src=clip.src_start,
                          group_orig=group_orig)
        cursors = {"left": "sb_h_double_arrow",
                   "right": "sb_h_double_arrow", "move": "fleur"}
        self._cv.configure(cursor=cursors.get(mode, "arrow"))
        self._redraw()

    def _fire_select_at_playhead(self):
        """Khi click vào ruler để dời playhead, tự tìm clip phụ đề đang hiển thị
        tại thời điểm đó và báo cho on_select (phục vụ preview)."""
        if not self._on_select:
            return
        t = self._playhead
        hit = next((c for c in self._clips
                    if c.track == "subtitle" and c.start <= t < c.end), None)
        self._on_select(hit)

    def _on_drag(self, e):
        if self._pan is not None:
            self._user_scroll_t = time.time()
            new_left = self._pan["left"] - (e.x - self._pan["x"])
            self._cv.xview_moveto(max(0.0, new_left) / max(1, self._total_w()))
            return
        if self._marquee is not None:
            x0, y0, _, _ = self._marquee
            x1, y1 = self._cx(e.x), e.y
            self._marquee = (x0, y0, x1, y1)
            mx0, mx1 = min(x0, x1), max(x0, x1)
            my0, my1 = min(y0, y1), max(y0, y1)
            hits = set()
            for c in self._clips:
                ty0 = self._track_y(c.track) + 3
                ty1 = ty0 + TRACK_H - 6
                cx0, cx1 = self._s2x(c.start), self._s2x(c.end)
                if cx1 >= mx0 and cx0 <= mx1 and ty1 >= my0 and ty0 <= my1:
                    hits.add(c.id)
            if not self._marquee_add:
                self._selected_ids = hits
            else:
                self._selected_ids |= hits
            self._selected = next(iter(self._selected_ids), None)
            self._redraw()
            return
        if self._scrubbing:
            t = max(0.0, self._x2s(self._cx(e.x)))
            self.move_playhead(t, follow=False)
            if self._on_seek and (self._scrub_last is None or abs(t - self._scrub_last) >= 0.05):
                self._scrub_last = t
                self._on_seek(t)
            return
        if self._drag is None:
            return
        cx   = self._cx(e.x)
        ds   = self._x2s(cx - self._drag["start_cx"])
        clip = self._by_id(self._drag["cid"])
        if clip is None:
            return
        os_, oe = self._drag["orig_s"], self._drag["orig_e"]
        mode    = self._drag["mode"]

        if mode == "move":
            group_orig = self._drag.get("group_orig") or {}
            if len(group_orig) > 1:
                min_s = min(s for s, _ in group_orig.values())
                eff_ds = max(-min_s, ds)
                for gc in self._clips:
                    if gc.id in group_orig:
                        gs, ge = group_orig[gc.id]
                        gc.start = round(gs + eff_ds, 3)
                        gc.end   = round(ge + eff_ds, 3)
            else:
                dur        = oe - os_
                ns         = max(0.0, os_ + ds)
                clip.start = round(ns, 3)
                clip.end   = round(ns + dur, 3)
        elif mode == "left":
            clip.start = round(max(0.0, min(os_ + ds, oe - MIN_DUR)), 3)
            if clip.track == "video":
                clip.src_start = round(max(0.0, self._drag["orig_src"] + (clip.start - os_)), 3)
        elif mode == "right":
            ne = max(os_ + MIN_DUR, oe + ds)
            clip.end = round(ne, 3)
            if ne > self._total - 2:
                self._total = ne + 5.0

        self._redraw()

    def _on_release(self, e):
        if self._pan is not None:
            self._pan = None
            return
        if self._marquee is not None:
            self._marquee = None
            self._marquee_add = False
            if self._on_select:
                clip = self._by_id(self._selected) if self._selected is not None else None
                self._on_select(clip)
            self._redraw()
            return
        if self._scrubbing:
            t = max(0.0, self._x2s(self._cx(e.x)))
            self.move_playhead(t, follow=False)
            if self._on_seek:
                self._on_seek(t)
            self._fire_select_at_playhead()
            self._scrubbing = False
            return
        if self._drag:
            self._push()
            if self._on_change:
                self._on_change(self._clips)
            if self._on_select:
                clip = self._by_id(self._drag["cid"])
                if clip:
                    self._on_select(clip)
        self._drag = None
        self._cv.configure(cursor="arrow")

    def _on_dbl(self, e):
        cx, cy = self._cx(e.x), e.y
        cid, _ = self._hit(cx, cy)
        if cid is None:
            return
        clip = self._by_id(cid)
        if clip and clip.track == "subtitle":
            self._edit_dialog(clip)
        elif clip and clip.track == "video":
            self._video_transition_dialog(clip)

    def _open_selected_transition(self):
        if self._selected is not None:
            clip = self._by_id(self._selected)
            if clip and clip.track == "video":
                self._video_transition_dialog(clip)
                return
        v_clips = self.get_video_clips()
        if len(v_clips) >= 2:
            self._video_transition_dialog(v_clips[1])
        else:
            tk.messagebox.showinfo(
                "Chuyển cảnh",
                "Hãy chọn một clip Video (hoặc thêm/tách ít nhất 2 clip Video) để cài hiệu ứng chuyển cảnh (xfade).",
                parent=self,
            )

    def _on_wheel(self, e):
        self._user_scroll_t = time.time()
        if e.state & 4:  # Ctrl → zoom
            self._zoom_by(1.15 if e.delta > 0 else 1/1.15, anchor_px=e.x)
        else:
            self._cv.xview_scroll(-1 if e.delta > 0 else 1, "units")

    # ──────────────────────────────────────────────────────── ZOOM ───────────

    def _set_zoom_label(self):
        pct = self._pps / BASE_PPS * 100
        self._zoom_var.set(f"{int(pct)}%" if pct >= 1 else f"{pct:.1f}%")

    def _zoom_by(self, factor: float, anchor_px: float | None = None):
        """Zoom giữ nguyên điểm neo (chuột khi Ctrl+lăn; playhead/giữa khung khi bấm ＋ －)."""
        cv = self._cv
        left = cv.canvasx(0)
        w = cv.winfo_width() or 800
        if anchor_px is None:
            ph = self._s2x(self._playhead)
            anchor_px = (ph - left) if left <= ph <= left + w else w / 2
        anchor_t = self._x2s(left + anchor_px)
        self._pps = max(MIN_PPS, min(self._pps * factor, MAX_PPS))
        self._set_zoom_label()
        self._redraw()
        new_left = self._s2x(anchor_t) - anchor_px
        cv.xview_moveto(max(0.0, new_left) / max(1, self._total_w()))

    def _fit_zoom(self):
        """Vừa khít NỘI DUNG CHÍNH (video/phụ đề) vào khung nhìn và về đầu timeline."""
        w = self._cv.winfo_width() or 800
        end = self._content_end() or self._total
        if end > 0:
            self._pps = max(MIN_PPS, min(MAX_PPS, (w - 30) / (end + 0.5)))
        self._set_zoom_label()
        self._redraw()
        self._cv.xview_moveto(0)

    def _go_start(self):
        """⏮ Về đầu: cuộn về 0:00 và đưa playhead (và video) về 0."""
        self._cv.xview_moveto(0)
        self.move_playhead(0.0, follow=False)
        if self._on_seek:
            self._on_seek(0.0)
        self._fire_select_at_playhead()

    def _on_xscroll(self, a, b):
        self._hbar.set(a, b)
        key = (round(float(a), 6), round(float(b), 6))
        if key == self._last_view:
            return
        self._last_view = key
        if self._redraw_job is None:      # gộp nhiều sự kiện cuộn thành 1 lần vẽ
            self._redraw_job = self.after(25, self._redraw_scroll)

    def _redraw_scroll(self):
        self._redraw_job = None
        self._redraw()

    # ────────────────────────────────────────────────── ADD TEXT DIALOG ──────

    def _trigger_auto_sub(self):
        """Kích hoạt callback mở hộp thoại Tạo Phụ Đề Tự Động (Auto Captions & Kịch Bản)."""
        if self._on_auto_sub:
            try:
                self._on_auto_sub()
            except Exception:
                pass

    def _add_text_dialog(self):
        """Mở hộp thoại thêm phụ đề / đoạn text mới tại vị trí Playhead hiện tại."""
        dlg = tk.Toplevel(self)
        dlg.title("Thêm văn bản / Phụ đề vào Timeline")
        dlg.configure(bg=_BG)
        dlg.geometry("540x250")
        dlg.resizable(True, False)
        dlg.grab_set()

        start_t = round(self._playhead, 2)
        end_t = round(start_t + 3.0, 2)

        tf = tk.Frame(dlg, bg=_RULER_BG, padx=14, pady=8)
        tf.pack(fill="x")
        tk.Label(tf, text="Thời gian (s): Bắt đầu:", bg=_RULER_BG, fg=_RULER_TXT, font=("Arial", 10)).pack(side="left")
        
        start_entry = tk.Entry(tf, width=8, bg="#1d1d20", fg=_TEXT, font=("Consolas", 10), relief="flat")
        start_entry.insert(0, f"{start_t:.2f}")
        start_entry.pack(side="left", padx=(4, 14))

        tk.Label(tf, text="Kết thúc:", bg=_RULER_BG, fg=_RULER_TXT, font=("Arial", 10)).pack(side="left")
        end_entry = tk.Entry(tf, width=8, bg="#1d1d20", fg=_TEXT, font=("Consolas", 10), relief="flat")
        end_entry.insert(0, f"{end_t:.2f}")
        end_entry.pack(side="left", padx=4)

        tk.Label(dlg, text="Nội dung chữ / phụ đề:", bg=_BG, fg=_TEXT, font=("Arial", 10, "bold")).pack(anchor="w", padx=14, pady=(10, 2))

        txt = tk.Text(dlg, height=4, font=("Arial", 12), bg="#1d1d20",
                      fg=_TEXT, insertbackground=_SEL,
                      relief="flat", padx=10, pady=6, wrap="word")
        txt.pack(fill="both", expand=True, padx=14, pady=(0, 10))
        txt.focus_set()

        def _add():
            raw_text = txt.get("1.0", "end").strip()
            if not raw_text:
                tk.messagebox.showwarning("Thiếu nội dung", "Vui lòng nhập nội dung văn bản!", parent=dlg)
                return
            try:
                s_val = float(start_entry.get().strip())
                e_val = float(end_entry.get().strip())
                if e_val <= s_val:
                    e_val = s_val + 2.0
            except Exception:
                s_val = start_t
                e_val = end_t

            self._push()
            new_c = self._new_clip("subtitle", s_val, e_val, text=raw_text, label=raw_text)
            self._selected = new_c.id
            self.move_playhead(s_val, follow=True)
            self._redraw()
            if self._on_change:
                self._on_change(self._clips)
            if self._on_select:
                self._on_select(new_c)
            dlg.destroy()

        bf = tk.Frame(dlg, bg=_BG)
        bf.pack(fill="x", padx=14, pady=(0, 12))
        tk.Button(bf, text="➕  Thêm vào Timeline", command=_add,
                  bg="#0e3f3a", fg=_SEL, font=("Arial", 10, "bold"),
                  relief="flat", padx=16, pady=6,
                  activebackground="#125a52", activeforeground=_SEL
                  ).pack(side="right", padx=4)
        tk.Button(bf, text="✗  Hủy", command=dlg.destroy,
                  bg="#2a2a2e", fg=_TEXT, font=("Arial", 10),
                  relief="flat", padx=16, pady=6,
                  activebackground="#3a3a3e", activeforeground=_TEXT
                  ).pack(side="right")

        dlg.bind("<Control-Return>", lambda e: _add())
        dlg.bind("<Escape>", lambda e: dlg.destroy())

    # ────────────────────────────────────────────────── EDIT DIALOG ──────────

    def _edit_dialog(self, clip: Clip):
        dlg = tk.Toplevel(self)
        dlg.title("Chỉnh sửa phụ đề")
        dlg.configure(bg=_BG)
        dlg.geometry("520x190")
        dlg.resizable(True, False)
        dlg.grab_set()

        tk.Label(dlg, text=f"  {_ts_short(clip.start)}  →  {_ts_short(clip.end)}",
                 bg=_RULER_BG, fg=_RULER_TXT, font=("Consolas", 10), anchor="w",
                 height=2).pack(fill="x")

        txt = tk.Text(dlg, height=5, font=("Arial", 12), bg="#1d1d20",
                      fg=_TEXT, insertbackground=_SEL,
                      relief="flat", padx=10, pady=6, wrap="word")
        txt.insert("1.0", clip.text)
        txt.pack(fill="both", expand=True, padx=10, pady=6)
        txt.focus_set()
        txt.mark_set("insert", "end")

        def _save():
            self._push()
            clip.text  = txt.get("1.0", "end").strip()
            clip.label = clip.text
            self._redraw()
            if self._on_change:
                self._on_change(self._clips)
            if self._on_select:
                self._on_select(clip)
            dlg.destroy()

        bf = tk.Frame(dlg, bg=_BG)
        bf.pack(fill="x", padx=10, pady=(0, 10))
        tk.Button(bf, text="✓  Lưu", command=_save,
                  bg="#0e3f3a", fg=_SEL, font=("Arial", 10, "bold"),
                  relief="flat", padx=18, pady=5,
                  activebackground="#125a52", activeforeground=_SEL
                  ).pack(side="right", padx=4)
        tk.Button(bf, text="✗  Hủy", command=dlg.destroy,
                  bg="#2a2a2e", fg=_TEXT, font=("Arial", 10),
                  relief="flat", padx=18, pady=5,
                  activebackground="#3a3a3e", activeforeground=_TEXT
                  ).pack(side="right")

        dlg.bind("<Return>",  lambda e: _save())
        dlg.bind("<Escape>",  lambda e: dlg.destroy())

    _XFADE_OPTIONS = [
        ("none",       "Không (Cắt thẳng / Hard Cut)"),
        ("fade",       "Fade (Mờ dần)"),
        ("dissolve",   "Dissolve (Hòa tan)"),
        ("slideleft",  "Slide Left (Trượt trái)"),
        ("slideright", "Slide Right (Trượt phải)"),
        ("slideup",    "Slide Up (Trượt lên)"),
        ("wipeleft",   "Wipe Left (Quét trái)"),
        ("smoothleft", "Smooth Left (Lướt mượt)"),
        ("circleopen", "Circle Open (Mở tròn)"),
        ("radial",     "Radial (Xoay tròn)"),
    ]

    def _video_transition_dialog(self, clip: Clip):
        dlg = tk.Toplevel(self)
        dlg.title("Clip Video & Chuyển cảnh (xfade)")
        dlg.configure(bg=_BG)
        dlg.geometry("440x240")
        dlg.resizable(False, False)
        dlg.grab_set()

        tk.Label(dlg, text=f"  🎬  {clip.label or 'Video Clip'}  ({_ts_short(clip.start)} → {_ts_short(clip.end)})",
                 bg=_RULER_BG, fg=_TEXT, font=("Segoe UI", 10, "bold"), anchor="w",
                 height=2).pack(fill="x")

        body = tk.Frame(dlg, bg=_BG)
        body.pack(fill="both", expand=True, padx=16, pady=12)

        tk.Label(body, text="Hiệu ứng chuyển cảnh vào clip này:", bg=_BG, fg=_TEXT,
                 font=("Segoe UI", 10)).pack(anchor="w", pady=(0, 6))

        label_to_id = {lbl: tid for tid, lbl in self._XFADE_OPTIONS}
        id_to_label = {tid: lbl for tid, lbl in self._XFADE_OPTIONS}
        trans_var = tk.StringVar(value=id_to_label.get(clip.transition, self._XFADE_OPTIONS[0][1]))
        opt_menu = ctk.CTkOptionMenu(body, values=[lbl for _, lbl in self._XFADE_OPTIONS],
                                     variable=trans_var, width=380, height=30,
                                     fg_color="#201c26", button_color="#322c39")
        opt_menu.pack(anchor="w", pady=(0, 12))

        dur_row = tk.Frame(body, bg=_BG)
        dur_row.pack(fill="x")
        tk.Label(dur_row, text="Thời lượng chuyển cảnh (giây):", bg=_BG, fg=_TEXT,
                 font=("Segoe UI", 10)).pack(side="left")
        dur_var = tk.StringVar(value=f"{clip.transition_dur:.1f}")
        ctk.CTkOptionMenu(dur_row, values=["0.2", "0.3", "0.5", "0.8", "1.0", "1.5"],
                          variable=dur_var, width=90, height=28,
                          fg_color="#201c26", button_color="#322c39").pack(side="left", padx=10)

        def _save():
            self._push()
            clip.transition = label_to_id.get(trans_var.get(), "none")
            try:
                clip.transition_dur = max(0.1, min(2.0, float(dur_var.get())))
            except Exception:
                clip.transition_dur = 0.5
            self._redraw()
            if self._on_change:
                self._on_change(self._clips)
            dlg.destroy()

        bf = tk.Frame(dlg, bg=_BG)
        bf.pack(fill="x", padx=16, pady=(0, 12))
        tk.Button(bf, text="✓  Áp dụng", command=_save,
                  bg="#0e3f3a", fg=_SEL, font=("Arial", 10, "bold"),
                  relief="flat", padx=16, pady=5).pack(side="right", padx=4)
        tk.Button(bf, text="✗  Hủy", command=dlg.destroy,
                  bg="#2a2a2e", fg=_TEXT, font=("Arial", 10),
                  relief="flat", padx=16, pady=5).pack(side="right")
        dlg.bind("<Return>", lambda e: _save())
        dlg.bind("<Escape>", lambda e: dlg.destroy())

    # ──────────────────────────────────────────────── EXPORT DIALOG ──────────

    def _export_srt_dialog(self):
        from tkinter import filedialog, messagebox
        subs = self.get_subtitle_clips()
        if not subs:
            tk.messagebox.showwarning("Không có phụ đề",
                                      "Timeline chưa có clip phụ đề nào.")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".srt",
            filetypes=[("SRT", "*.srt"), ("All", "*.*")],
            title="Lưu SRT từ Timeline",
        )
        if not path:
            return
        n = self.export_srt(path)
        tk.messagebox.showinfo("Đã lưu", f"Đã ghi {n} dòng phụ đề → {path}")

    # ────────────────────────────────────────────────────── DRAW ─────────────

    def _redraw(self):
        cv = self._cv
        cv.delete("all")
        tw, th = self._total_w(), self._total_h()
        sr = (0, 0, tw, th)
        if sr != self._sr:
            cv.configure(scrollregion=sr)
            self._sr = sr
        self._draw_tracks(tw)
        self._draw_ruler(tw)
        self._draw_clips()
        self._draw_playhead(th)
        self._draw_labels()

    # ── Track backgrounds (chỉ vẽ phần đang nhìn thấy) ────────────────────────
    def _draw_tracks(self, tw: int):
        cv = self._cv
        vl, vr = self._vis()
        for i in range(len(_TRACKS)):
            y0 = RULER_H + i * TRACK_H
            y1 = y0 + TRACK_H
            bg = _TRACK_0 if i % 2 == 0 else _TRACK_1
            cv.create_rectangle(vl, y0, vr, y1, fill=bg, outline="")
            cv.create_line(vl, y1, vr, y1, fill=_BORDER, width=1)

    # ── Ruler (vạch chia tự chọn theo zoom, chỉ vẽ đoạn nhìn thấy) ───────────
    _TICK_STEPS = (0.1, 0.2, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900,
                   1800, 3600, 7200, 14400)

    def _draw_ruler(self, tw: int):
        cv = self._cv
        vl, vr = self._vis()
        cv.create_rectangle(vl, 0, vr, RULER_H, fill=_RULER_BG, outline="")
        cv.create_line(vl, RULER_H, vr, RULER_H, fill=_BORDER, width=1)

        major = next((st for st in self._TICK_STEPS if st * self._pps >= 110),
                     self._TICK_STEPS[-1])
        minor = major / 5
        if minor * self._pps < 7:
            minor = major / 2
        if minor * self._pps < 7:
            minor = major
        ratio = max(1, int(round(major / minor)))

        i = max(0, int(self._x2s(vl) / minor) - 1)
        end_t = self._x2s(vr) + minor
        while i * minor <= end_t:
            t = i * minor
            x = self._s2x(t)
            is_major = (i % ratio == 0)
            tick_h = 11 if is_major else 5
            col = "#6e6e7d" if is_major else _RULER_FG
            cv.create_line(x, RULER_H - tick_h, x, RULER_H, fill=col, width=1)
            if is_major:
                cv.create_text(x + 5, RULER_H - 9, anchor="w",
                               text=_ts_label(t, major), fill=_RULER_TXT,
                               font=("Consolas", 8))
            i += 1

    # ── Rounded rect helper ──────────────────────────────────────────────────
    def _round_rect(self, x1, y1, x2, y2, r, **kw):
        """Vẽ hình chữ nhật bo góc trên Canvas bằng polygon mượt (smooth=True).
        Tkinter không có primitive bo góc sẵn nên dùng 8 điểm neo góc + smooth."""
        r = min(r, (x2 - x1) / 2, (y2 - y1) / 2)
        if r <= 0:
            return self._cv.create_rectangle(x1, y1, x2, y2, **kw)
        pts = [
            x1 + r, y1,  x2 - r, y1,
            x2,     y1,  x2,     y1 + r,
            x2,     y2 - r,  x2, y2,
            x2 - r, y2,  x1 + r, y2,
            x1,     y2,  x1,     y2 - r,
            x1,     y1 + r,  x1, y1,
        ]
        return self._cv.create_polygon(pts, smooth=True, **kw)

    # ── Clips ─────────────────────────────────────────────────────────────────
    def _draw_clips(self):
        cv = self._cv
        vl, vr = self._vis()
        left_view = cv.canvasx(0)
        for clip in self._clips:
            x1r = self._s2x(clip.start)
            x2r = self._s2x(clip.end)
            if x2r < vl or x1r > vr:
                continue                      # ngoài khung nhìn: khỏi vẽ
            # Cắt theo vùng nhìn thấy: tránh toạ độ khổng lồ làm Tk/GDI không vẽ được
            x1, x2 = max(x1r, vl), min(x2r, vr)
            left_cut, right_cut = x1r < vl, x2r > vr
            ty = self._track_y(clip.track)
            y1 = ty + 3
            y2 = ty + TRACK_H - 3

            if x2 - x1 < 1:
                continue

            body_col = _CLIP_COL.get(clip.track, "#3a3a3f")
            mixer = self._mixer.get(clip.track)
            is_muted = bool(mixer and mixer["muted"])
            if is_muted:
                body_col = "#2b2833"
            is_sel   = (clip.id in self._selected_ids) or (clip.id == self._selected)
            brd_col  = _SEL if is_sel else "#000000"
            brd_w    = 2   if is_sel else 1

            self._round_rect(x1, y1, x2, y2, _CLIP_RADIUS,
                              fill=body_col, outline=brd_col, width=brd_w)

            # Vẽ waveform âm thanh cho video / audio / bgm
            w_key = clip.path if (clip.path and clip.path in self._track_waveforms) else clip.track
            if clip.track in _AUDIO_TRACKS and w_key in self._track_waveforms:
                self._draw_waveform_bars(clip, w_key, x1, x2, x1r, x2r, y1, y2, mixer)

            # Resize handles (chỉ ở đầu mút THẬT của clip, không vẽ ở chỗ bị cắt)
            if x2r - x1r > HANDLE_W * 3:
                hc = "#5a5a5a" if not is_sel else "#0c4d46"
                my = (y1 + y2) // 2
                if not left_cut:
                    cv.create_rectangle(x1, y1, x1 + HANDLE_W, y2, fill=hc, outline="")
                    hx = x1 + HANDLE_W // 2
                    for dy in (-5, 0, 5):
                        cv.create_oval(hx-1, my+dy-1, hx+1, my+dy+1, fill="#ffffff", outline="")
                if not right_cut:
                    cv.create_rectangle(x2 - HANDLE_W, y1, x2, y2, fill=hc, outline="")
                    hx = x2 - HANDLE_W // 2
                    for dy in (-5, 0, 5):
                        cv.create_oval(hx-1, my+dy-1, hx+1, my+dy+1, fill="#ffffff", outline="")

            # Nhãn: dính vào mép trái KHUNG NHÌN nếu đầu clip đã cuộn ra ngoài
            pad = HANDLE_W + 5
            lx = max(x1r, left_view) + pad
            avail = min(x2, x2r) - lx - 8
            if avail > 12:
                label = " ".join((clip.text or clip.label or clip.track).split())
                if clip.track == "video" and clip.transition and clip.transition != "none":
                    label = f"⚡ {clip.transition} {clip.transition_dur:.1f}s · {label}"
                max_ch = max(1, int(avail / 6.5))
                if len(label) > max_ch:
                    label = label[:max(1, max_ch - 1)] + "…"
                cv.create_text(lx, (y1 + y2) // 2 + 1,
                               text=label, fill="#ffffff",
                               font=("Arial", 9, "bold"), anchor="w")
            if right_cut and clip.end > self._scroll_end() - 3:
                cv.create_text(x2 - 6, (y1 + y2) // 2, text=f"→ {_ts_short(clip.end)}",
                               anchor="e", fill="#ffffff", font=("Consolas", 8, "bold"))

            if is_sel and not left_cut:
                ts = f"{_ts_short(clip.start)} – {_ts_short(clip.end)}"
                cv.create_text(x1 + 4, y1 - 1, text=ts, anchor="sw",
                               fill=_SEL, font=("Consolas", 7))

        if self._marquee is not None:
            x0, y0, x1, y1 = self._marquee
            cv.create_rectangle(
                min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1),
                outline=_SEL, dash=(4, 3), width=1, fill="",
            )

    # ── Playhead ──────────────────────────────────────────────────────────────
    def _draw_playhead(self, th: int):
        cv = self._cv
        x  = self._s2x(self._playhead)
        vl, vr = self._vis()
        if x < vl - 20 or x > vr + 20:
            return
        cv.create_line(x, 0, x, th, fill=_SEL, width=3, tags="playhead")          # glow teal mỏng
        cv.create_line(x, 0, x, th, fill=_PLAYHEAD, width=1, tags="playhead")     # lõi trắng sắc nét
        cv.create_polygon(x - 5, 0, x + 5, 0, x, 8,
                          fill=_PLAYHEAD, outline=_SEL, tags="playhead")

    def _update_playhead_label(self):
        lc = self._lbl_cv
        lc.delete("ph_time")
        lc.create_text(LABEL_W // 2, RULER_H // 2,
                       text=_ts_short(self._playhead),
                       fill=_SEL, font=("Consolas", 9, "bold"),
                       tags="ph_time")

    # ── Label column ──────────────────────────────────────────────────────────
    def _draw_labels(self):
        lc = self._lbl_cv
        lc.delete("all")
        lc.configure(height=self._total_h())

        # Ruler area — hiển thị timecode playhead trực tiếp (không đè lên 00:00 trên ruler)
        lc.create_rectangle(0, 0, LABEL_W, RULER_H, fill=_RULER_BG, outline="")
        lc.create_line(0, RULER_H, LABEL_W, RULER_H, fill=_BORDER, width=1)
        self._update_playhead_label()

        for i, t in enumerate(_TRACKS):
            y0 = RULER_H + i * TRACK_H
            y1 = y0 + TRACK_H
            my = (y0 + y1) // 2
            bg = _TRACK_0 if i % 2 == 0 else _TRACK_1
            dot_col = _CLIP_COL.get(t["id"], _SEL)
            lc.create_rectangle(0, y0, LABEL_W, y1, fill=bg, outline="")
            lc.create_line(0, y1, LABEL_W, y1, fill=_BORDER, width=1)
            # Chấm màu nhận diện từng track (giống CapCut)
            lc.create_oval(8, my - 4, 16, my + 4, fill=dot_col, outline="")
            lc.create_text(22, my,
                           text=t["label"], fill=_TEXT,
                           font=("Segoe UI", 9, "bold"), anchor="w")

            # Bộ Mixer trực tiếp (Mute + Thanh âm lượng + %) cho các track âm thanh
            tid = t["id"]
            if tid in _AUDIO_TRACKS:
                m = self._mixer[tid]
                muted = m["muted"]
                vol = m["vol"]
                max_v = m["max_vol"]

                # Nút Mute [82..100]
                m_bg = "#4a232b" if muted else "#282330"
                m_fg = "#ff758f" if muted else dot_col
                lc.create_rectangle(82, my - 9, 100, my + 9, fill=m_bg, outline=_BORDER, width=1)
                lc.create_text(91, my, text="🔇" if muted else "🔊", fill=m_fg, font=("Segoe UI", 8))

                # Thanh trượt âm lượng [104..142]
                sx0, sx1 = 104, 142
                ratio = 0.0 if muted else max(0.0, min(1.0, vol / max_v))
                kx = sx0 + ratio * (sx1 - sx0)
                lc.create_rectangle(sx0, my - 2, sx1, my + 2, fill="#352f3d", outline="")
                if kx > sx0:
                    lc.create_rectangle(sx0, my - 2, kx, my + 2, fill=dot_col, outline="")
                lc.create_oval(kx - 4, my - 4, kx + 4, my + 4,
                               fill="#ffffff" if not muted else "#7a7082", outline=dot_col, width=1)

                # Giá trị % [145..174]
                pct_txt = "MUTE" if muted else f"{int(round(vol * 100))}%"
                pct_col = "#ff758f" if muted else _RULER_TXT
                lc.create_text(172, my, text=pct_txt, fill=pct_col,
                               font=("Consolas", 8, "bold"), anchor="e")

    def _draw_waveform_bars(self, clip: Clip, w_key: str, x1: float, x2: float,
                            x1r: float, x2r: float, y1: int, y2: int,
                            mixer: dict | None):
        peaks, src_dur = self._track_waveforms[w_key]
        if not peaks or src_dur <= 0:
            return
        bx1 = max(x1 + 2, x1 + (HANDLE_W if x1r >= x1 - 1 and (x2r - x1r) > HANDLE_W * 3 else 0))
        bx2 = min(x2 - 2, x2 - (HANDLE_W if x2r <= x2 + 1 and (x2r - x1r) > HANDLE_W * 3 else 0))
        if bx2 - bx1 < 4:
            return
        muted = bool(mixer and mixer["muted"])
        vol = 0.0 if muted else float(mixer["vol"]) if mixer else 1.0
        amp_scale = 0.2 if muted else min(1.35, max(0.08, vol))
        col = _WAVE_MUTED_COL if muted else _WAVE_COL.get(clip.track, "#ffffff")
        my = (y1 + y2) / 2.0
        max_hh = max(2.0, (y2 - y1) * 0.42)
        n_peaks = len(peaks)
        clip_span = max(x2r - x1r, 1.0)
        cv = self._cv
        x = bx1
        while x < bx2 - 1:
            t_frac = (x - x1r) / clip_span
            t_sec = clip.src_start + t_frac * clip.duration
            p_idx = int((t_sec / src_dur) * n_peaks)
            if 0 <= p_idx < n_peaks:
                p = min(1.0, peaks[p_idx] * amp_scale)
                hh = max(1.5, p * max_hh)
                cv.create_line(x, my - hh, x, my + hh, fill=col, width=2)
            x += 3

    def _lbl_track_at_y(self, y: int) -> str | None:
        if y < RULER_H:
            return None
        idx = (y - RULER_H) // TRACK_H
        if 0 <= idx < len(_TRACKS):
            tid = _TRACKS[idx]["id"]
            if tid in _AUDIO_TRACKS:
                return tid
        return None

    def _set_mixer_from_x(self, tid: str, x: int):
        m = self._mixer[tid]
        sx0, sx1 = 104, 142
        ratio = max(0.0, min(1.0, (x - sx0) / float(sx1 - sx0)))
        vol = round(ratio * m["max_vol"], 2)
        m["vol"] = vol
        if vol > 0 and m["muted"]:
            m["muted"] = False
        self._redraw()
        if self._on_mixer_change:
            self._on_mixer_change(tid, m["vol"], m["muted"])

    def _on_lbl_press(self, e):
        tid = self._lbl_track_at_y(e.y)
        if not tid:
            return
        if 80 <= e.x <= 102:
            m = self._mixer[tid]
            m["muted"] = not m["muted"]
            self._redraw()
            if self._on_mixer_change:
                self._on_mixer_change(tid, m["vol"], m["muted"])
        elif 103 <= e.x <= 146:
            self._mixer_drag_track = tid
            self._set_mixer_from_x(tid, e.x)

    def _on_lbl_drag(self, e):
        if self._mixer_drag_track:
            self._set_mixer_from_x(self._mixer_drag_track, e.x)

    def _on_lbl_release(self, e):
        self._mixer_drag_track = None


def _extract_waveform_peaks(ffmpeg: str, path: str, num_bins: int = 600) -> list[float]:
    """Trích xuất biên độ waveform (0.0..1.0) bằng ffmpeg PCM s16le 8kHz mono."""
    if not path or not os.path.isfile(path):
        return []
    cmd = [
        ffmpeg or "ffmpeg", "-v", "error", "-i", path,
        "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le", "pipe:1",
    ]
    kw: dict = dict(stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    try:
        proc = subprocess.run(cmd, timeout=25, **kw)
        raw = proc.stdout
    except Exception:
        return []
    if not raw or len(raw) < 4:
        return []
    raw = raw[:len(raw) - (len(raw) % 2)]
    try:
        import numpy as np
        arr = np.frombuffer(raw, dtype=np.int16)
        n = len(arr)
        if n == 0:
            return []
        bins = min(num_bins, n)
        step = max(1, n // bins)
        usable = arr[:bins * step].reshape(bins, step)
        peaks = np.abs(usable).max(axis=1).astype(np.float32) / 32768.0
        mx = float(peaks.max()) if len(peaks) else 1.0
        if mx > 0.05:
            peaks = peaks / mx
        return [round(float(v), 3) for v in peaks]
    except Exception:
        samples = array.array("h")
        samples.frombytes(raw)
        n = len(samples)
        if n == 0:
            return []
        bins = min(num_bins, n)
        step = max(1, n // bins)
        peaks: list[float] = []
        mx = 0.0
        for i in range(bins):
            s0 = i * step
            s1 = min(n, s0 + step)
            pk = max((abs(samples[j]) for j in range(s0, s1)), default=0) / 32768.0
            peaks.append(pk)
            if pk > mx:
                mx = pk
        if mx > 0.05:
            peaks = [round(p / mx, 3) for p in peaks]
        return peaks


# ── SRT helpers (module-level, dùng chung với engine) ────────────────────────

_TS_RE = re.compile(r"(\d{2}):(\d{2}):(\d{2})[,\.](\d{3})")


def _parse_ts(s: str) -> float:
    m = _TS_RE.match(s.strip())
    if not m:
        return 0.0
    h, mn, sec, ms = map(int, m.groups())
    return h * 3600 + mn * 60 + sec + ms / 1000


def _parse_srt(path: str) -> list[dict]:
    raw    = Path(path).read_text(encoding="utf-8-sig")
    blocks = re.split(r"\n\s*\n", raw.strip())
    out    = []
    for b in blocks:
        lines = [l for l in b.splitlines() if l.strip()]
        ti    = next((i for i, l in enumerate(lines) if "-->" in l), None)
        if ti is None:
            continue
        ss, es = [p.strip() for p in lines[ti].split("-->")]
        text   = " ".join(lines[ti + 1:]).strip()
        text   = re.sub(r"<[^>]+>", "", text).strip()
        if text:
            out.append({"start": _parse_ts(ss), "end": _parse_ts(es), "text": text})
    return out


def _ts(s: float) -> str:
    s   = max(0.0, s)
    ms  = int(round(s * 1000)) % 1000
    sec = int(s) % 60
    mn  = (int(s) // 60) % 60
    h   = int(s) // 3600
    return f"{h:02d}:{mn:02d}:{sec:02d},{ms:03d}"


def _ts_label(t: float, major: float) -> str:
    """Nhãn ruler: giây lẻ khi vạch chia < 1s, còn lại như _ts_short."""
    if major >= 1:
        return _ts_short(t)
    return f"{int(t // 60):02d}:{t % 60:04.1f}"


def _ts_short(s: float) -> str:
    s   = max(0.0, s)
    sec = int(s) % 60
    mn  = (int(s) // 60) % 60
    h   = int(s) // 3600
    return f"{h}:{mn:02d}:{sec:02d}" if h else f"{mn:02d}:{sec:02d}"


# ── Quick test nếu chạy trực tiếp ────────────────────────────────────────────
if __name__ == "__main__":
    import sys

    ctk.set_appearance_mode("dark")
    root = ctk.CTk()
    root.title("Timeline Test")
    root.geometry("1100x400")

    tl = TimelineWidget(root, on_change=lambda clips: print(f"Changed: {len(clips)} clips"))
    tl.pack(fill="both", expand=True, padx=8, pady=8)

    # Dữ liệu giả
    tl.set_video("video_goc.mp4", 60.0)
    tl.set_audio("voiceover.mp3", 58.5)

    fake_srt = "/tmp/_test_timeline.srt"
    Path(fake_srt).write_text(
        "1\n00:00:01,000 --> 00:00:03,500\nXin chào bạn!\n\n"
        "2\n00:00:04,000 --> 00:00:07,000\nĐây là demo timeline.\n\n"
        "3\n00:00:08,500 --> 00:00:12,000\nKéo thả để chỉnh timestamp.\n\n"
        "4\n00:00:13,000 --> 00:00:18,000\nDouble-click để sửa văn bản.\n",
        encoding="utf-8",
    )
    tl.load_srt(fake_srt)

    root.mainloop()
