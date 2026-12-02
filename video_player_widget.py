"""
video_player_widget.py — Widget trình phát video/audio NHÚNG trong giao diện
CustomTkinter, dùng python-vlc (bindings tới libvlc). Có Play/Pause/Stop/Seek
thật, không phải chỉ mở app ngoài.

YÊU CẦU: VLC Media Player phải được cài trên máy (cung cấp libvlc.dll +
plugin) — python-vlc chỉ là binding, không tự mang theo libvlc.

Nếu không tìm thấy VLC, `vlc_available()` trả về False và
`VideoPlayerWidget` tự chuyển sang chế độ thông báo (không nhúng được),
để code gọi nó (app.py) tự quyết định fallback (vd: mở bằng trình phát
mặc định của hệ điều hành qua os.startfile).
"""
from __future__ import annotations
import sys
import os
import tkinter as tk
import customtkinter as ctk

try:
    import vlc
    _VLC_IMPORT_OK = True
except Exception:
    vlc = None
    _VLC_IMPORT_OK = False

_vlc_probe_cache: bool | None = None


def vlc_available() -> bool:
    """
    True nếu import được `vlc` VÀ libvlc.dll thực sự nạp được (VLC đã cài).
    Kết quả được cache lại (libvlc không đổi trong 1 phiên chạy app).
    """
    global _vlc_probe_cache
    if _vlc_probe_cache is not None:
        return _vlc_probe_cache
    if not _VLC_IMPORT_OK:
        _vlc_probe_cache = False
        return False
    try:
        inst = vlc.Instance("--quiet")
        inst.release()
        _vlc_probe_cache = True
    except Exception:
        _vlc_probe_cache = False
    return _vlc_probe_cache


class VideoPlayerWidget(ctk.CTkFrame):
    """
    Widget nhúng video/audio player, điều khiển Play/Pause/Stop + thanh Seek.

    Cách dùng:
        player = VideoPlayerWidget(parent, colors=C, height=360)
        player.pack(fill="both", expand=True)
        if player.load("D:/video.mp4"):
            player.play()
        ...
        player.destroy()   # BẮT BUỘC gọi khi đóng cửa sổ để giải phóng libvlc
    """

    def __init__(self, master, colors: dict, height: int = 320, **kwargs):
        super().__init__(master, fg_color=colors.get("panel", "#0a0a0a"), **kwargs)
        self._C = colors
        self._path = ""
        self._is_playing = False
        self._duration_ms = 0
        self._seeking = False
        self._poll_job = None
        self._available = vlc_available()
        self._vlc_instance = None
        self._player = None

        self._video_frame = tk.Frame(self, bg="black", height=height, highlightthickness=0)
        self._video_frame.pack(fill="both", expand=True, padx=0, pady=0)
        self._video_frame.pack_propagate(False)

        if not self._available:
            tk.Label(
                self._video_frame, bg="black", fg="#999999",
                text=(
                    "Chưa tìm thấy VLC Media Player trên máy.\n"
                    "Cài tại videolan.org rồi mở lại app để xem preview ngay trong giao diện.\n"
                    "(Vẫn có thể mở bằng trình phát mặc định bên ngoài.)"
                ),
                font=("Arial", 12), justify="center",
            ).pack(expand=True)
        else:
            self._vlc_instance = vlc.Instance("--quiet", "--no-video-title-show")
            self._player = self._vlc_instance.media_player_new()

        ctrl = ctk.CTkFrame(self, fg_color="transparent")
        ctrl.pack(fill="x", padx=8, pady=(6, 8))

        self._play_btn = ctk.CTkButton(
            ctrl, text="▶", width=42, height=32,
            fg_color="#3d3010", hover_color="#5a4518", text_color=colors.get("amber", "#e3b341"),
            command=self.toggle_play_pause, state="disabled",
        )
        self._play_btn.pack(side="left", padx=(0, 6))

        self._stop_btn = ctk.CTkButton(
            ctrl, text="⏹", width=36, height=32,
            fg_color=colors["border"], hover_color=colors["card2"],
            command=self.stop, state="disabled",
        )
        self._stop_btn.pack(side="left", padx=(0, 10))

        self._time_lbl = ctk.CTkLabel(
            ctrl, text="00:00 / 00:00", font=("Consolas", 10), text_color=colors.get("dim", "#5c6066"), width=95
        )
        self._time_lbl.pack(side="left", padx=(0, 8))

        self._seek = ctk.CTkSlider(
            ctrl, from_=0, to=1000, number_of_steps=1000, command=self._on_seek_drag,
            progress_color=colors.get("accent", "#79c0ff"), button_color=colors.get("accent", "#79c0ff"),
        )
        self._seek.set(0)
        self._seek.pack(side="left", fill="x", expand=True, padx=4)
        self._seek.configure(state="disabled")
        self._seek.bind("<ButtonPress-1>", self._on_seek_press)
        self._seek.bind("<ButtonRelease-1>", self._on_seek_release)

    # ══════════════════════════════════════════════════════════════════════
    # API công khai
    # ══════════════════════════════════════════════════════════════════════
    def load(self, path: str) -> bool:
        """Nạp video/audio mới. Trả về True nếu nhúng được (VLC có sẵn)."""
        self._path = path
        if not self._available or not os.path.exists(path):
            return False

        media = self._vlc_instance.media_new(path)
        self._player.set_media(media)

        self.update_idletasks()
        handle = self._video_frame.winfo_id()
        if sys.platform.startswith("win"):
            self._player.set_hwnd(handle)
        elif sys.platform == "darwin":
            self._player.set_nsobject(handle)
        else:
            self._player.set_xwindow(handle)

        self._duration_ms = 0
        self._seek.set(0)
        self._play_btn.configure(state="normal", text="▶")
        self._stop_btn.configure(state="normal")
        self._seek.configure(state="normal")
        self._is_playing = False
        self._start_polling()
        return True

    def play(self):
        if not self._available or not self._player:
            return
        self._player.play()
        self._is_playing = True
        self._play_btn.configure(text="⏸")

    def pause(self):
        if not self._available or not self._player:
            return
        self._player.set_pause(1)
        self._is_playing = False
        self._play_btn.configure(text="▶")

    def toggle_play_pause(self):
        if self._is_playing:
            self.pause()
        else:
            self.play()

    def stop(self):
        if not self._available or not self._player:
            return
        self._player.stop()
        self._is_playing = False
        self._play_btn.configure(text="▶")
        self._seek.set(0)
        self._time_lbl.configure(text=f"00:00 / {self._fmt_ms(self._duration_ms)}")

    def destroy(self):
        if self._poll_job:
            try:
                self.after_cancel(self._poll_job)
            except Exception:
                pass
        try:
            if self._player:
                self._player.stop()
                self._player.release()
            if self._vlc_instance:
                self._vlc_instance.release()
        except Exception:
            pass
        super().destroy()

    # ══════════════════════════════════════════════════════════════════════
    # Nội bộ
    # ══════════════════════════════════════════════════════════════════════
    def _on_seek_press(self, _event=None):
        self._seeking = True

    def _on_seek_drag(self, _value):
        pass  # chỉ thực sự tua khi thả chuột — tránh giật video khi đang kéo

    def _on_seek_release(self, _event=None):
        self._seeking = False
        if not self._available or not self._player or self._duration_ms <= 0:
            return
        frac = self._seek.get() / 1000.0
        self._player.set_time(int(frac * self._duration_ms))

    def _fmt_ms(self, ms: int) -> str:
        s = max(0, int(ms)) // 1000
        return f"{s // 60:02d}:{s % 60:02d}"

    def _start_polling(self):
        if self._poll_job:
            try:
                self.after_cancel(self._poll_job)
            except Exception:
                pass
        self._poll()

    def _poll(self):
        if self._available and self._player:
            try:
                dur = self._player.get_length()
                if dur and dur > 0:
                    self._duration_ms = dur
                cur = self._player.get_time()
                if not self._seeking and self._duration_ms > 0 and cur >= 0:
                    frac = max(0, min(1000, int(cur / self._duration_ms * 1000)))
                    self._seek.set(frac)
                if cur >= 0:
                    self._time_lbl.configure(text=f"{self._fmt_ms(cur)} / {self._fmt_ms(self._duration_ms)}")
                state = self._player.get_state()
                if state == vlc.State.Ended:
                    self._is_playing = False
                    self._play_btn.configure(text="▶")
            except Exception:
                pass
        self._poll_job = self.after(300, self._poll)


def open_preview_window(root, path: str, colors: dict, title: str = "Xem trước"):
    """
    Mở 1 cửa sổ Toplevel chứa VideoPlayerWidget, tự play ngay khi mở.
    Trả về (window, widget) — hoặc (None, None) nếu path không tồn tại.
    Nếu VLC không có sẵn, cửa sổ vẫn mở với thông báo hướng dẫn cài VLC.
    """
    if not path or not os.path.exists(path):
        return None, None

    win = ctk.CTkToplevel(root)
    win.title(f"{title} — {os.path.basename(path)}")
    win.geometry("480x640")
    win.configure(fg_color=colors.get("bg", "#000000"))
    win.attributes("-topmost", True)
    win.after(200, lambda: win.attributes("-topmost", False))

    player = VideoPlayerWidget(win, colors=colors, height=520)
    player.pack(fill="both", expand=True, padx=8, pady=8)

    def _on_close():
        player.destroy()
        win.destroy()
    win.protocol("WM_DELETE_WINDOW", _on_close)

    if player.load(path):
        win.after(150, player.play)

    return win, player
