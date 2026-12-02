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
import re, copy, os, time
import tkinter as tk
import customtkinter as ctk
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

# ── Layout ───────────────────────────────────────────────────────────────────
RULER_H  = 24
TRACK_H  = 34
LABEL_W  = 118
HANDLE_W = 9
MIN_DUR  = 0.08   # giây tối thiểu của một clip
BASE_PPS = 100.0  # pixels / giây tại zoom 100%
MIN_PPS  = 0.02   # zoom-out tối đa (~1 giờ vừa khung hình)
MAX_PPS  = 1000.0

# ── Track meta ────────────────────────────────────────────────────────────────
_TRACKS = [
    {"id": "video",    "label": "📹  Video"},
    {"id": "image",    "label": "🖼️  Logo / Ảnh"},
    {"id": "audio",    "label": "🎙  Giọng đọc"},
    {"id": "bgm",      "label": "🎼  Nhạc nền"},
    {"id": "subtitle", "label": "📝  Phụ đề"},
]

# ── Colors ────────────────────────────────────────────────────────────────────
# Tông kiểu CapCut Pro: nền obsidian sâu, accent cyan teal dạ quang
_BG        = "#101014"
_RULER_BG  = "#15151a"
_RULER_FG  = "#343440"
_RULER_TXT = "#92929e"
_TRACK_0   = "#18181f"
_TRACK_1   = "#1d1d26"
_BORDER    = "#2c2c36"
_TEXT      = "#f0f0f5"
_DIM       = "#6b6b7a"
_SEL       = "#00e5c9"         # vibrant cyan teal — màu viền khi chọn (CapCut)
_PLAYHEAD  = "#ffffff"         # trắng sáng
_CLIP_RADIUS = 8              # bo góc clip kiểu thẻ CapCut

# Màu phẳng bão hòa cho từng track theo chuẩn CapCut
_CLIP_COL = {
    "video":    "#1e70bf",   # xanh dương đậm CapCut Video
    "image":    "#d946ef",   # hồng tím fuchsia CapCut Image/Logo
    "audio":    "#7c3aed",   # tím điện quang CapCut Voiceover
    "bgm":      "#10b981",   # xanh lục bảo CapCut Nhạc nền (BGM)
    "subtitle": "#f59e0b",   # hổ phách vàng cam CapCut Phụ đề
}


# ── Data ─────────────────────────────────────────────────────────────────────
@dataclass
class Clip:
    id:    int
    track: str    # "video" | "audio" | "bgm" | "subtitle"
    start: float  # seconds
    end:   float  # seconds
    text:  str    = ""
    label: str    = ""  # fallback display label (filename etc.)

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
                 on_auto_sub: Callable | None = None, **kw):
        super().__init__(master, fg_color=_BG, **kw)
        self._clips:     list[Clip] = []
        self._next_id    = 0
        self._pps        = BASE_PPS       # pixels per second (zoom state)
        self._total      = 60.0           # tổng độ dài timeline (giây)
        self._playhead   = 0.0
        self._selected:  int | None = None
        self._drag:      dict | None = None
        self._history:   list        = []
        self._redo_stack: list       = []
        self._on_change  = on_change
        self._on_select  = on_select      # callback(Clip | None) khi chọn clip
        self._on_seek    = on_seek        # callback(seconds) khi click/kéo playhead trên ruler
        self._on_auto_sub = on_auto_sub   # callback mở hộp thoại Auto Subtitle (CapCut Auto Captions)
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
        tb = ctk.CTkFrame(self, fg_color="#0a0a0b", height=34, corner_radius=0)
        self._tb = tb
        tb.pack(fill="x")
        tb.pack_propagate(False)

        ctk.CTkLabel(tb, text="  🎬  Timeline",
                     font=("Arial", 12, "bold"), text_color="#e8e8ec").pack(side="left")

        btn_kw = dict(height=24, fg_color="#1c1c1f", hover_color="#2a2a2e",
                      text_color="#c8c8cd", corner_radius=8)

        for txt, cmd, w in [
            ("⏮ Đầu",        self._go_start,        62),
            ("✂ Tách",        self._split_selected,  66),
            ("➕ Thêm Text",   self._add_text_dialog, 96),
            ("🎙️ Auto Sub",   self._trigger_auto_sub, 96),
            ("⟲ Undo",        self._undo,            70),
            ("⟳ Redo",        self._redo,            70),
            ("🗑 Xóa",        self._delete_selected, 64),
        ]:
            btn = ctk.CTkButton(tb, text=txt, width=w, command=cmd, **btn_kw)
            if txt == "➕ Thêm Text":
                btn.configure(fg_color="#182c28", hover_color="#224843", text_color=_SEL,
                              border_width=1, border_color="#1d5c54")
            elif txt == "🎙️ Auto Sub":
                btn.configure(fg_color="#0e3f3a", hover_color="#18635c", text_color=_SEL,
                              border_width=1, border_color="#1a6b60")
            btn.pack(side="left", padx=3, pady=5)

        ctk.CTkFrame(tb, width=1, fg_color="#2a2a2e", height=20).pack(
            side="left", padx=8, fill="y", pady=7)

        for txt, cmd, w in [
            ("Export SRT", self._export_srt_dialog, 104),
        ]:
            ctk.CTkButton(tb, text=txt, width=w, command=cmd,
                          fg_color="#0e3f3a", hover_color="#125a52",
                          text_color=_SEL, corner_radius=8, height=24,
                          border_width=1, border_color="#1a6b60"
                          ).pack(side="left", padx=3, pady=5)

        # Zoom (right side)
        ctk.CTkButton(tb, text="⊡ Fit", width=52, command=self._fit_zoom,
                      **btn_kw).pack(side="right", padx=4, pady=5)
        ctk.CTkButton(tb, text="＋", width=30, command=lambda: self._zoom_by(1.4),
                      **btn_kw).pack(side="right", padx=2, pady=5)
        self._zoom_var = tk.StringVar(value="100%")
        ctk.CTkLabel(tb, textvariable=self._zoom_var, width=52,
                     text_color="#8b8b93", font=("Consolas", 10)
                     ).pack(side="right", padx=2)
        ctk.CTkButton(tb, text="－", width=30, command=lambda: self._zoom_by(1/1.4),
                      **btn_kw).pack(side="right", padx=2, pady=5)

        # ── Body: labels | canvas ─────────────────────────────────────────────
        body = tk.Frame(self, bg=_BG)
        body.pack(fill="both", expand=True)

        # Label column (fixed, không scroll)
        self._lbl_cv = tk.Canvas(body, width=LABEL_W, bg=_RULER_BG,
                                  highlightthickness=0)
        self._lbl_cv.pack(side="left", fill="y")

        # Main timeline canvas
        right = tk.Frame(body, bg=_BG)
        right.pack(side="left", fill="both", expand=True)

        self._cv   = tk.Canvas(right, bg=_TRACK_0, highlightthickness=0,
                                cursor="arrow",
                                height=RULER_H + len(_TRACKS) * TRACK_H + 6)
        self._hbar = tk.Scrollbar(right, orient="horizontal",
                                   command=self._on_hscroll,
                                   bg="#252525", troughcolor="#1a1a1a")
        self._cv.configure(xscrollcommand=self._on_xscroll)
        self._hbar.pack(side="bottom", fill="x")
        self._cv.pack(fill="both", expand=True)

        # ── Bind events ───────────────────────────────────────────────────────
        self._cv.bind("<Configure>",       lambda e: self._redraw())
        self._cv.bind("<ButtonPress-1>",   self._on_press)
        self._cv.bind("<B1-Motion>",       self._on_drag)
        self._cv.bind("<ButtonRelease-1>", self._on_release)
        self._cv.bind("<Double-Button-1>", self._on_dbl)
        self._cv.bind("<MouseWheel>",      self._on_wheel)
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

    def set_video(self, label: str, duration: float) -> None:
        self._clips = [c for c in self._clips if c.track != "video"]
        self._new_clip("video", 0.0, duration, label=label)
        self._total = max(self._total, duration + 3.0)
        self._fit_zoom()

    def set_audio(self, label: str, duration: float) -> None:
        self._clips = [c for c in self._clips if c.track != "audio"]
        self._new_clip("audio", 0.0, duration, label=label)
        self._total = max(self._total, duration + 3.0)
        if any(c.track in ("video", "subtitle") for c in self._clips):
            self._redraw()          # đã có video/phụ đề: giữ zoom, audio dài thì cuộn tiếp
        else:
            self._fit_zoom()

    def set_bgm(self, label: str, duration: float) -> None:
        """Nạp nhạc nền (BGM) vào track 3 trên Timeline kiểu CapCut."""
        self._clips = [c for c in self._clips if c.track != "bgm"]
        self._new_clip("bgm", 0.0, duration, label=label)
        self._total = max(self._total, duration + 3.0)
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
        if self._selected is not None and not any(c.id == self._selected for c in self._clips):
            self._selected = None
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
        opts = dict(height=24, corner_radius=8, fg_color="#14532d", hover_color="#1a7a42",
                    text_color="#d1fae5")
        opts.update(kw)
        b = ctk.CTkButton(self._tb, text=text, width=width, command=command, **opts)
        b.pack(side="left", padx=3, pady=5)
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
        self._selected = None
        self._total = 60.0
        self._playhead = 0.0
        self._redraw()
        if self._on_change:
            self._on_change(self._clips)

    # ─────────────────────────────────────────────── CLIP INTERNALS ──────────

    def _new_clip(self, track: str, start: float, end: float,
                  text: str = "", label: str = "") -> Clip:
        c = Clip(id=self._next_id, track=track,
                 start=round(start, 3), end=round(end, 3),
                 text=text, label=label or text)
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
        self._redraw()
        if self._on_change:
            self._on_change(self._clips)

    def _redo(self):
        if not self._redo_stack:
            return
        self._history.append(copy.deepcopy(self._clips))
        self._clips    = self._redo_stack.pop()
        self._selected = None
        self._redraw()
        if self._on_change:
            self._on_change(self._clips)

    def _delete_selected(self):
        if self._selected is None:
            return
        self._push()
        self._clips    = [c for c in self._clips if c.id != self._selected]
        self._selected = None
        self._redraw()
        if self._on_change:
            self._on_change(self._clips)

    def _split_selected(self):
        """Tách clip (Split kiểu CapCut) tại vị trí Playhead hiện tại."""
        if self._selected is None:
            return
        clip = self._by_id(self._selected)
        if not clip or clip.track not in ("subtitle", "image"):
            return
        t = self._playhead
        if clip.start + 0.15 < t < clip.end - 0.15:
            self._push()
            old_end = clip.end
            clip.end = round(t, 3)
            # Clip mới từ playhead tới end cũ
            new_c = self._new_clip(clip.track, round(t, 3), old_end, text=clip.text, label=clip.label)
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
        cid, mode = self._hit(cx, cy)
        if cid is None:
            # Bấm vào nền trống: bỏ chọn + (nếu kéo) cuộn ngang timeline như kéo tay
            self._pan = dict(x=e.x, left=self._cv.canvasx(0))
            if self._selected is not None:
                self._selected = None
                if self._on_select:
                    self._on_select(None)
                self._redraw()
            return
        self._selected = cid
        clip = self._by_id(cid)
        if self._on_select:
            self._on_select(clip)
        self._drag = dict(cid=cid, mode=mode, start_cx=cx,
                          orig_s=clip.start, orig_e=clip.end)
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
            dur        = oe - os_
            ns         = max(0.0, os_ + ds)
            clip.start = round(ns, 3)
            clip.end   = round(ns + dur, 3)
        elif mode == "left":
            clip.start = round(max(0.0, min(os_ + ds, oe - MIN_DUR)), 3)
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
            tick_h = 14 if is_major else 6
            col = "#777" if is_major else _RULER_FG
            cv.create_line(x, RULER_H - tick_h, x, RULER_H, fill=col, width=1)
            if is_major:
                cv.create_text(x + 4, RULER_H // 2, anchor="w",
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
            is_sel   = clip.id == self._selected
            brd_col  = _SEL if is_sel else "#000000"
            brd_w    = 2   if is_sel else 1

            self._round_rect(x1, y1, x2, y2, _CLIP_RADIUS,
                              fill=body_col, outline=brd_col, width=brd_w)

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
                label = clip.text or clip.label or clip.track
                cv.create_text(lx, (y1 + y2) // 2 + 1,
                               text=label, fill="#ffffff",
                               font=("Arial", 9, "bold"), anchor="w",
                               width=int(min(avail, 600)))
            if right_cut and clip.end > self._scroll_end() - 3:
                cv.create_text(x2 - 6, (y1 + y2) // 2, text=f"→ {_ts_short(clip.end)}",
                               anchor="e", fill="#ffffff", font=("Consolas", 8, "bold"))

            if is_sel and not left_cut:
                ts = f"{_ts_short(clip.start)} – {_ts_short(clip.end)}"
                cv.create_text(x1 + 4, y1 - 1, text=ts, anchor="sw",
                               fill=_SEL, font=("Consolas", 7))

    # ── Playhead ──────────────────────────────────────────────────────────────
    def _draw_playhead(self, th: int):
        cv = self._cv
        x  = self._s2x(self._playhead)
        vl, vr = self._vis()
        if x < vl - 20 or x > vr + 20:
            return
        cv.create_line(x, 0, x, th, fill=_SEL, width=3, tags="playhead")          # glow teal mỏng
        cv.create_line(x, 0, x, th, fill=_PLAYHEAD, width=1, tags="playhead")     # lõi trắng sắc nét
        cv.create_polygon(x - 7, 0, x + 7, 0, x, 15,
                          fill=_PLAYHEAD, outline=_SEL, tags="playhead")
        cv.create_text(x + 4, 14, text=_ts_short(self._playhead),
                       fill=_PLAYHEAD, font=("Consolas", 7), anchor="w", tags="playhead")

    # ── Label column ──────────────────────────────────────────────────────────
    def _draw_labels(self):
        lc = self._lbl_cv
        lc.delete("all")
        lc.configure(height=self._total_h())

        # Ruler area
        lc.create_rectangle(0, 0, LABEL_W, RULER_H, fill=_RULER_BG, outline="")
        lc.create_text(LABEL_W // 2, RULER_H // 2, text="00:00",
                       fill=_DIM, font=("Consolas", 8))

        for i, t in enumerate(_TRACKS):
            y0 = RULER_H + i * TRACK_H
            y1 = y0 + TRACK_H
            bg = _TRACK_0 if i % 2 == 0 else _TRACK_1
            lc.create_rectangle(0, y0, LABEL_W, y1, fill=bg, outline=_BORDER)
            lc.create_text(LABEL_W // 2, (y0 + y1) // 2,
                           text=t["label"], fill=_TEXT,
                           font=("Arial", 10, "bold"))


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
