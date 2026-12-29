"""
live_preview_panel.py — Khung preview lớn kiểu CapCut cho tab "Dựng".

Hai chế độ trong CÙNG một khung 9:16 (tự co giãn theo chiều cao còn trống):

  • PLAY  (mặc định khi đã nạp video): python-vlc phát video thật, có Play/Pause
          + thanh seek. Phụ đề hiển thị bằng sub-track của VLC (kiểu chữ mặc
          định của VLC — để xem NHỊP/ĐỔI TEXT, không phải kiểu chữ cuối cùng).
  • EDIT  ("📍 Chỉnh vị trí / kiểu chữ"): tạm dừng VLC, hiện canvas Tkinter
          (self.canvas) để app.py vẽ khung hình + phụ đề đúng style + kéo thả
          vị trí phụ đề/logo. VLC render bằng HWND nên KHÔNG thể vẽ canvas đè
          lên được — hai chế độ không cùng tồn tại, đúng như ghi chú cũ.

Không có VLC → khung luôn ở chế độ EDIT (hành vi y như bản cũ, chỉ to hơn).

API cho app.py:
    panel = LivePreviewPanel(parent, colors=C, on_time=..., on_mode=..., on_resize=...)
    panel.canvas                    # tk.Canvas dùng cho _tl_redraw_canvas
    panel.load(path)                # nạp video, tự hiện frame đầu
    panel.seek_seconds(s)           # từ Timeline (click/scrub ruler)
    panel.set_subtitle_file(path)   # srt tạm xuất từ Timeline
    panel.edit_mode                 # bool
    panel.set_edit_mode(bool)
    panel.shutdown()                # gọi khi đóng app (nhả libvlc)

Callback:
    on_time(seconds)      ~8 lần/giây khi đang phát  -> app dời playhead
    on_mode(edit, secs)   khi đổi chế độ             -> app vẽ lại canvas
    on_resize()           khi khung đổi kích thước   -> app vẽ lại canvas
"""
from __future__ import annotations
import os
import sys
import tkinter as tk
import customtkinter as ctk

try:
    import vlc
    _VLC_ERR = None
except Exception as e:  # noqa: BLE001 — cùng pattern lazy-import của dự án
    vlc = None
    _VLC_ERR = e

_TICK_MS = 120


def _fmt(ms: int) -> str:
    s = max(0, int(ms)) // 1000
    m, s = divmod(s, 60)
    return f"{m:02d}:{s:02d}"


class LivePreviewPanel(ctk.CTkFrame):
    def __init__(self, master, colors: dict, on_time=None, on_mode=None,
                 on_resize=None, on_log=None, on_aspect=None, on_popout=None,
                 aspect: str = "9:16", **kw):
        super().__init__(master, fg_color="transparent", **kw)
        self._C = colors
        self._on_time = on_time
        self._on_mode = on_mode
        self._on_resize = on_resize
        self._on_log = on_log
        self._on_aspect = on_aspect
        self._on_popout = on_popout
        self._aspect = (16, 9) if aspect == "16:9" else (9, 16)
        self._area_wh = (0, 0)
        self.last_error = ""

        self._path = ""
        self._duration_ms = 0
        self._is_playing = False
        self._dragging = False
        self._tick_job = None
        self._resize_job = None
        self._prime_job = None
        self._sub_path = ""
        self._player = None
        self._instance = None
        self._size = (0, 0)
        self._edit_mode = True   # chưa có video -> hiện canvas

        accent = colors.get("accent", "#00d9c0")
        dim = colors.get("dim", "#6b6b70")

        # ── Điều khiển kiểu CapCut (đóng gói TRƯỚC, side=bottom, để luôn có chỗ) ──
        ctrl = ctk.CTkFrame(self, fg_color="#151318", corner_radius=8,
                            border_width=1, border_color="#322c39", height=42)
        ctrl.pack(side="bottom", fill="x", pady=(6, 0))
        ctrl.pack_propagate(False)

        row = ctk.CTkFrame(ctrl, fg_color="transparent")
        row.pack(fill="both", expand=True, padx=8, pady=5)
        self._btn_play = ctk.CTkButton(
            row, text="▶", width=36, height=28, corner_radius=14,
            fg_color=accent, hover_color=colors.get("blue_h", accent),
            text_color="#0e1f1a", font=("Segoe UI", 12, "bold"),
            command=self.toggle_play, state="disabled",
        )
        self._btn_play.pack(side="left", padx=(0, 8))
        self._lbl_time = ctk.CTkLabel(
            row, text="00:00 / 00:00", width=90, font=("Consolas", 10),
            text_color=colors.get("text2", "#d8d1de"))
        self._lbl_time.pack(side="left")

        # Nút Cửa sổ lớn (Pop-out Window)
        self._btn_popout = ctk.CTkButton(
            row, text="⛶", width=32, height=26, corner_radius=7,
            fg_color="#201c26", hover_color="#2d2735",
            text_color=accent, font=("Segoe UI", 12, "bold"),
            command=self._handle_popout,
        )
        self._btn_popout.pack(side="right", padx=(6, 0))

        self._seg_aspect = ctk.CTkSegmentedButton(
            row, values=["9:16", "16:9"], width=92, height=26,
            font=("Segoe UI", 10, "bold"), corner_radius=7,
            fg_color="#1b181f",
            selected_color="#1C6E5B", selected_hover_color="#248770",
            unselected_color="#1b181f",
            unselected_hover_color="#2b2632",
            text_color=colors.get("text", "#f5f2f7"), command=self.set_aspect,
        )
        self._seg_aspect.set("16:9" if self._aspect == (16, 9) else "9:16")
        self._seg_aspect.pack(side="right", padx=(6, 0))
        # nút chế độ nằm CÙNG HÀNG (pack side=right TRƯỚC slider) để tiết kiệm chiều cao
        self._btn_mode = ctk.CTkButton(
            row, text="📍 Chỉnh chữ", height=26, width=102, corner_radius=7,
            fg_color="#201c26", hover_color="#2d2735",
            border_width=1, border_color="#322c39",
            text_color=colors.get("text2", "#d8d1de"), font=("Segoe UI", 10, "bold"),
            command=self._toggle_mode, state="disabled",
        )
        self._btn_mode.pack(side="right", padx=(6, 0))
        self._slider = ctk.CTkSlider(
            row, from_=0, to=1000, number_of_steps=1000, height=14,
            fg_color="#2b2632", progress_color=accent,
            button_color="#F27E8C", button_hover_color="#F799A4",
            button_length=12, command=self._on_slider_move)
        self._slider.set(0)
        self._slider.configure(state="disabled")
        self._slider.pack(side="left", fill="x", expand=True, padx=(8, 8))
        self._slider.bind("<ButtonPress-1>", lambda _e: setattr(self, "_dragging", True))
        self._slider.bind("<ButtonRelease-1>", self._on_slider_release)

        # ── Vùng hiển thị: stage 9:16 căn giữa trên nền obsidian sâu (giống CapCut) ──
        # width/height = kích thước YÊU CẦU tối thiểu (stage được place() nên không tự đòi chỗ);
        # thiếu dòng này thì hàng grid chứa preview bị co về gần 0.
        self._area = tk.Frame(self, bg="#0f0d12", highlightthickness=0,
                              width=150, height=230)
        self._area.pack(fill="both", expand=True)
        self._stage = tk.Frame(self._area, bg="#000000",
                               highlightthickness=1, highlightbackground="#322c39")
        self.surface = tk.Frame(self._stage, bg="#000000", highlightthickness=0)   # VLC vẽ vào đây
        self.canvas = tk.Canvas(self._stage, width=170, height=300, bg="#000000",
                                highlightthickness=0)
        self._area.bind("<Configure>", self._on_area_configure)
        self._show_edit(True)

        # ── Khởi tạo VLC ─────────────────────────────────────────────────────
        if vlc is None:
            self._btn_mode.configure(text="(chưa có VLC — chỉ xem khung tĩnh)")
            self._fail(f"Không nạp được python-vlc/libvlc: {_VLC_ERR}. "
                       "Cần cài VLC 64-bit (cùng bit với Python) từ videolan.org, "
                       "hoặc chép libvlc.dll + libvlccore.dll + plugins\\ vào thư mục vlc_libs\\.")
        else:
            try:
                self._instance = vlc.Instance("--quiet", "--no-video-title-show")
                self._player = self._instance.media_player_new()
            except Exception as e:
                self._instance = None
                self._player = None
                self._btn_mode.configure(text="(không khởi tạo được VLC)")
                self._fail(f"Không khởi tạo được VLC: {e!r}")

    def _fail(self, msg: str):
        self.last_error = msg
        if self._on_log:
            try:
                self._on_log(f"⚠ Preview: {msg}")
            except Exception:
                pass

    # ═════════════════════════════════════════════════════════ thuộc tính
    @property
    def edit_mode(self) -> bool:
        return self._edit_mode

    @property
    def can_play(self) -> bool:
        return self._player is not None

    # ═════════════════════════════════════════════════════════ bố cục
    @property
    def aspect_str(self) -> str:
        return f"{self._aspect[0]}:{self._aspect[1]}"

    def set_aspect(self, value: str, notify: bool = True):
        """Đổi khung preview giữa 9:16 và 16:9 (VLC tự letterbox video nguồn vào khung)."""
        new = (16, 9) if value == "16:9" else (9, 16)
        if new == self._aspect:
            return
        self._aspect = new
        try:
            self._seg_aspect.set(self.aspect_str)
        except Exception:
            pass
        self._relayout_stage()
        if notify and self._on_aspect:
            try:
                self._on_aspect(self.aspect_str)
            except Exception:
                pass

    def _calc_size(self, aw: int, ah: int):
        rw, rh = self._aspect
        h = max(60, ah - 4)
        w = int(h * rw / rh)
        if w > aw - 4:
            w = max(60, aw - 4)
            h = int(w * rh / rw)
        return max(60, w), max(60, h)

    def _on_area_configure(self, e):
        self._area_wh = (max(1, e.width), max(1, e.height))
        self._relayout_stage()

    def _relayout_stage(self):
        aw, ah = self._area_wh
        if aw <= 1 or ah <= 1:
            return
        w, h = self._calc_size(aw, ah)
        if (w, h) == self._size:
            return
        self._size = (w, h)
        self._stage.place(relx=0.5, rely=0.5, anchor="center", width=w, height=h)
        self.canvas.configure(width=w, height=h)
        # debounce: kéo cửa sổ sinh rất nhiều <Configure>
        if self._resize_job is not None:
            try:
                self.after_cancel(self._resize_job)
            except Exception:
                pass
        self._resize_job = self.after(80, self._fire_resize)

    def _fire_resize(self):
        self._resize_job = None
        if self._on_resize:
            try:
                self._on_resize()
            except Exception:
                pass

    def _show_edit(self, edit: bool):
        self._edit_mode = edit
        if edit:
            self.surface.place_forget()
            self.canvas.place(x=0, y=0, relwidth=1, relheight=1)
        else:
            self.canvas.place_forget()
            self.surface.place(x=0, y=0, relwidth=1, relheight=1)
            try:
                self.update_idletasks()
                if self._player is not None:
                    self._embed()
            except Exception:
                pass

    # ═════════════════════════════════════════════════════════ API công khai
    def load(self, path: str) -> bool:
        """Nạp video; hiện frame đầu (play-then-pause) và chuyển sang chế độ PLAY."""
        if self._player is None or not path or not os.path.exists(path):
            return False
        self._cancel_prime()
        try:
            self._player.stop()
        except Exception:
            pass
        self._is_playing = False
        self._path = path
        media = self._instance.media_new(path)
        self._player.set_media(media)
        self.update_idletasks()
        self._embed()
        try:
            media.parse()
            self._duration_ms = max(0, media.get_duration())
        except Exception:
            self._duration_ms = 0
        self._slider.configure(state="normal")
        self._slider.set(0)
        self._btn_play.configure(state="normal", text="▶")
        self._btn_mode.configure(state="normal")
        self._lbl_time.configure(text=f"00:00 / {_fmt(self._duration_ms)}")
        self._show_edit(True)
        self._btn_mode.configure(text="🎞 Quay lại xem video")
        self._prime()
        return True

    def unload(self):
        """Gỡ video, dừng phát và đưa preview về trạng thái ban đầu."""
        self._cancel_prime()
        if self._player is not None:
            try:
                self._player.stop()
                self._player.set_media(None)
            except Exception:
                pass
        self._is_playing = False
        self._path = ""
        self._duration_ms = 0
        try:
            self._slider.set(0)
            self._slider.configure(state="disabled")
            self._btn_play.configure(state="disabled", text="▶")
            self._btn_mode.configure(state="disabled")
            self._lbl_time.configure(text="00:00 / 00:00")
            self._show_edit(True)
            self.canvas.delete("all")
        except Exception:
            pass

    def play(self):
        if self._player is None or not self._path:
            return
        self._cancel_prime()
        if self._edit_mode:
            self.set_edit_mode(False)
        try:
            self._player.audio_set_mute(False)
            st = self._player.get_state()
            if st in (vlc.State.Ended, vlc.State.Error):
                self._player.stop()
                self._player.set_media(self._instance.media_new(self._path))
                self._embed()
            if st == vlc.State.Paused:
                self._player.set_pause(0)
                if self._player.get_state() not in (vlc.State.Playing, vlc.State.Buffering, vlc.State.Opening):
                    if self._player.play() == -1:
                        self._fail("VLC từ chối phát (play() trả về -1).")
                        return
            else:
                if self._player.play() == -1:
                    self._fail("VLC từ chối phát (play() trả về -1).")
                    return
        except Exception as e:
            self._fail(f"play() lỗi: {e!r}")
            return
        self._is_playing = True
        self._btn_play.configure(text="⏸")
        self.after(300, self._apply_subs)
        self.after(1500, self._check_started)
        self._schedule_tick()

    def _check_started(self):
        """Sau ~1.5s mà VLC vẫn không ở trạng thái đang phát -> báo lỗi rõ ràng."""
        if self._player is None or not self._is_playing:
            return
        try:
            st = self._player.get_state()
            if st in (vlc.State.Playing, vlc.State.Buffering, vlc.State.Opening, vlc.State.Paused,
                      vlc.State.Ended):
                return
            self._is_playing = False
            self._btn_play.configure(text="▶")
            self._fail(f"VLC không phát được file này (state={st}). Thử mở file bằng VLC để "
                       "kiểm tra codec, hoặc VLC/Python lệch 32/64-bit.")
        except Exception as e:
            self._fail(f"Lỗi kiểm tra trạng thái VLC: {e!r}")

    def pause(self):
        if self._player is None:
            return
        try:
            self._player.set_pause(1)
        except Exception:
            pass
        self._is_playing = False
        self._btn_play.configure(text="▶")
        self.set_edit_mode(True)

    def toggle_play(self):
        self.pause() if self._is_playing else self.play()

    def seek_seconds(self, seconds: float):
        if self._player is None or not self._path:
            return
        ms = max(0, int(seconds * 1000))
        if self._duration_ms > 0:
            ms = min(ms, self._duration_ms)
        try:
            self._player.set_time(ms)
        except Exception:
            return
        self._update_ui(ms)

    def current_seconds(self) -> float:
        if self._player is None:
            return 0.0
        try:
            return max(0, self._player.get_time()) / 1000.0
        except Exception:
            return 0.0

    def set_subtitle_file(self, path: str):
        """Đặt SRT cho VLC hiển thị (dùng file tạm xuất từ Timeline)."""
        self._sub_path = path or ""
        if self._path and self._player is not None:
            self._apply_subs()

    def set_edit_mode(self, edit: bool):
        if edit == self._edit_mode:
            return
        t = self.current_seconds()
        if edit:
            self._show_edit(True)
            self.pause()
            self._btn_mode.configure(text="🎞 Quay lại xem video")
        else:
            self._show_edit(False)
            self._btn_mode.configure(text="📍 Chỉnh vị trí / kiểu chữ")
            self.seek_seconds(t)
        if self._on_mode:
            try:
                self._on_mode(edit, t)
            except Exception:
                pass

    def shutdown(self):
        self._cancel_prime()
        if self._tick_job is not None:
            try:
                self.after_cancel(self._tick_job)
            except Exception:
                pass
            self._tick_job = None
        try:
            if self._player is not None:
                self._player.stop()
                self._player.release()
            if self._instance is not None:
                self._instance.release()
        except Exception:
            pass
        self._player = None
        self._instance = None

    # ═════════════════════════════════════════════════════════ nội bộ
    def _handle_popout(self):
        if self._on_popout:
            try:
                self._on_popout()
            except Exception:
                pass

    def _toggle_mode(self):
        if self._player is None or not self._path:
            return
        self.set_edit_mode(not self._edit_mode)

    def _embed(self):
        h = self.surface.winfo_id()
        if sys.platform.startswith("win"):
            self._player.set_hwnd(h)
        elif sys.platform == "darwin":
            self._player.set_nsobject(h)
        else:
            self._player.set_xwindow(h)

    def _prime(self):
        """Hiện frame đầu: phát câm ~350ms rồi pause + tua về 0."""
        try:
            self._player.audio_set_mute(True)
            self._player.play()
        except Exception:
            return
        self._prime_job = self.after(350, self._prime_done)

    def _prime_done(self):
        self._prime_job = None
        if self._player is None:
            return
        try:
            if not self._is_playing:
                self._apply_subs()
                self._player.set_pause(1)
                self._player.set_time(0)
                dur = self._player.get_length()
                if dur and dur > 0:
                    self._duration_ms = dur
                    self._lbl_time.configure(text=f"00:00 / {_fmt(dur)}")
            self._player.audio_set_mute(False)
        except Exception:
            pass

    def _cancel_prime(self):
        if self._prime_job is not None:
            try:
                self.after_cancel(self._prime_job)
            except Exception:
                pass
            self._prime_job = None

    def _apply_subs(self):
        if not self._sub_path or self._player is None:
            return
        try:
            self._player.video_set_subtitle_file(self._sub_path)
        except Exception:
            pass

    def _schedule_tick(self):
        if self._tick_job is not None:
            try:
                self.after_cancel(self._tick_job)
            except Exception:
                pass
        self._tick_job = self.after(_TICK_MS, self._tick)

    def _tick(self):
        self._tick_job = None
        if self._player is None or not self._is_playing:
            return
        try:
            if self._player.get_state() == vlc.State.Ended:
                self._is_playing = False
                self._btn_play.configure(text="▶")
                self._update_ui(self._duration_ms)
                self.set_edit_mode(True)
                return
            dur = self._player.get_length()
            if dur and dur > 0:
                self._duration_ms = dur
            cur = self._player.get_time()
            if cur >= 0:
                self._update_ui(cur)
                if self._on_time:
                    self._on_time(cur / 1000.0)
        except Exception:
            pass
        self._schedule_tick()

    def _update_ui(self, ms: int):
        self._lbl_time.configure(text=f"{_fmt(ms)} / {_fmt(self._duration_ms)}")
        if not self._dragging and self._duration_ms > 0:
            self._slider.set(max(0, min(1000, ms / self._duration_ms * 1000)))

    def _on_slider_move(self, value):
        if self._dragging and self._duration_ms > 0:
            ms = int(value / 1000 * self._duration_ms)
            self._lbl_time.configure(text=f"{_fmt(ms)} / {_fmt(self._duration_ms)}")

    def _on_slider_release(self, _e=None):
        self._dragging = False
        if self._player is None or self._duration_ms <= 0:
            return
        ms = int(self._slider.get() / 1000 * self._duration_ms)
        self.seek_seconds(ms / 1000.0)
        if self._on_time:
            self._on_time(ms / 1000.0)

    def set_volume(self, volume_0_to_2: float):
        """Cập nhật âm lượng phát xem trước VLC (0.0 -> 2.0, giới hạn 0..100%)."""
        if self._player is None:
            return
        try:
            pct = max(0, min(100, int(round(volume_0_to_2 * 100))))
            self._player.audio_set_volume(pct)
        except Exception:
            pass
