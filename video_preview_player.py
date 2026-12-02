"""
video_preview_player.py — Widget preview PHÁT VIDEO THẬT (play/pause/seek),
dùng chung cho tab "Bước 4 · Render & Timeline" và tab Image-to-Video.

Khác với extract_frame() ở step4_render.py (chỉ trích 1 khung hình tĩnh tại
giây t), widget này dùng python-vlc để PHÁT liên tục ngay trong CTkFrame,
giống đúng UI mẫu: nút ▶ Phát thử / ↺ Từ đầu / thanh seek + nhãn mm:ss.

Dùng chung 1 API load() cho cả 2 trường hợp:
  - Video NỀN (trước khi chèn phụ đề/logo/mix) — để canh Timeline, xem Ken
    Burns/hiệu ứng chạy đúng chưa, TRƯỚC khi tốn thời gian render thật.
  - Video OUTPUT cuối cùng (sau khi run_render() / run_image_render() xong)
    — xem lại kết quả có phụ đề/logo đã chèn.

────────────────────────────────────────────────────────────────────────────
YÊU CẦU TRIỂN KHAI — ĐỌC TRƯỚC KHI BUILD .EXE:

  1) pip install python-vlc --break-system-packages   (chỉ là Python binding,
     KHÔNG chứa engine phát video thật)

  2) Máy chạy dev VÀ máy user cài .exe BẮT BUỘC có libvlc.dll +
     libvlccore.dll + thư mục plugins/ (lấy từ 1 bản cài VideoLAN VLC 64-bit,
     hoặc tải "VLC SDK"/nightly có kèm sẵn dll — không cần cài VLC đầy đủ,
     chỉ cần copy 3 thứ trên).

  3) Khi đóng gói PyInstaller + Inno Setup: copy libvlc.dll, libvlccore.dll,
     thư mục plugins/ vào 1 thư mục con cạnh .exe (vd "vlc_libs\\"), rồi gọi
     configure_vlc_dll_path() ở NGAY ĐẦU app.py — TRƯỚC bất kỳ chỗ nào
     `import video_preview_player` hoặc `import vlc`. Nếu bỏ qua bước này,
     máy user không có sẵn VLC sẽ lỗi "could not find module libvlc.dll".

     Trong build_installer.iss (Inno Setup) thêm:
         Source: "vlc_libs\\*"; DestDir: "{app}\\vlc_libs"; Flags: recursesubdirs

  4) Nếu KHÔNG muốn phụ thuộc VLC: phương án dự phòng là dùng OpenCV
     (cv2.VideoCapture) đọc frame rồi tự vẽ lên CTkLabel qua PhotoImage mỗi
     ~33ms — không cần dll ngoài, nhưng tốn CPU hơn và không có audio đồng
     bộ sẵn (phải tự mix qua pygame/sounddevice). Chỉ nên đi hướng này nếu
     việc bundle libvlc quá phiền cho bản cài đặt.
────────────────────────────────────────────────────────────────────────────
"""
from __future__ import annotations
import os
import sys
import customtkinter as ctk


def configure_vlc_dll_path(vlc_dir: str = "") -> None:
    """Gọi hàm này ở ĐẦU app.py, TRƯỚC khi import module này / import vlc,
    nếu bundle sẵn libvlc.dll cùng bản .exe (khuyên dùng cho bản đóng gói).

    vlc_dir: thư mục chứa libvlc.dll. Để trống -> tự dò thư mục "vlc_libs"
    cạnh file .exe (khi đã đóng gói) hoặc cạnh script (khi chạy từ source).
    """
    if os.name != "nt":
        return
    if not vlc_dir:
        base = os.path.dirname(
            sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__)
        )
        candidate = os.path.join(base, "vlc_libs")
        vlc_dir = candidate if os.path.isdir(candidate) else ""
    if vlc_dir and os.path.isdir(vlc_dir):
        os.environ["PYTHON_VLC_LIB_PATH"] = os.path.join(vlc_dir, "libvlc.dll")
        os.environ["PATH"] = vlc_dir + os.pathsep + os.environ.get("PATH", "")


try:
    import vlc
    _VLC_IMPORT_ERR = None
except Exception as e:  # noqa: BLE001 — giữ đúng pattern lazy-import + _ENGINE_IMPORT_ERR của dự án
    vlc = None
    _VLC_IMPORT_ERR = e


def _fmt_time(ms: int) -> str:
    if ms < 0:
        ms = 0
    s = ms // 1000
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    return f"{h:d}:{m:02d}:{s:02d}" if h else f"{m:d}:{s:02d}"


class VideoPreviewPlayer(ctk.CTkFrame):
    """
    Player preview dùng chung cho các tab render.

    Cách dùng:
        player = VideoPreviewPlayer(parent_tab, colors=C)
        player.pack(fill="both", expand=True)

        # canh Timeline video nền, TRƯỚC khi render thật:
        player.load(base_video_path)

        # xem lại kết quả SAU khi run_render()/run_image_render() xong:
        player.load(opts.output_path, autoplay=True)

    colors: truyền dict màu C[] hiện có của app.py để đồng bộ theme (vd
    C["accent"], C["text_muted"]...). Để None thì dùng màu mặc định.
    """

    def __init__(self, master, colors: dict | None = None, height: int = 360, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self._C = colors or {}
        self._path: str = ""
        self._duration_ms: int = 0
        self._is_playing = False
        self._user_is_dragging = False  # tránh vòng lặp update khi user đang kéo slider
        self._tick_job = None
        self._player = None
        self._instance = None

        accent   = self._C.get("accent", "#7C5CFC")
        muted    = self._C.get("text_muted", "#9A9A9A")

        # ── Khung hiển thị video (widget nền cho VLC vẽ đè lên qua HWND) ──
        self.video_surface = ctk.CTkFrame(self, fg_color="#000000", height=height, corner_radius=6)
        self.video_surface.pack(fill="both", expand=True, padx=0, pady=(0, 8))
        self.video_surface.pack_propagate(False)

        self._placeholder = ctk.CTkLabel(
            self.video_surface, text="Chưa có video để xem trước", text_color=muted,
        )
        self._placeholder.place(relx=0.5, rely=0.5, anchor="center")

        # ── Thanh thời gian + seek slider ──
        time_row = ctk.CTkFrame(self, fg_color="transparent")
        time_row.pack(fill="x", padx=4)
        self.lbl_cur = ctk.CTkLabel(time_row, text="0:00", text_color=muted, width=50)
        self.lbl_cur.pack(side="left")
        self.slider = ctk.CTkSlider(
            time_row, from_=0, to=1000, number_of_steps=1000,
            command=self._on_slider_drag, progress_color=accent, button_color=accent,
        )
        self.slider.set(0)
        self.slider.pack(side="left", fill="x", expand=True, padx=8)
        self.slider.bind("<ButtonPress-1>", self._on_slider_press)
        self.slider.bind("<ButtonRelease-1>", self._on_slider_release)
        self.lbl_total = ctk.CTkLabel(time_row, text="0:00", text_color=muted, width=50)
        self.lbl_total.pack(side="left")

        # ── Nút điều khiển ──
        btn_row = ctk.CTkFrame(self, fg_color="transparent")
        btn_row.pack(fill="x", pady=(8, 0))
        self.btn_play = ctk.CTkButton(
            btn_row, text="▶ Phát thử", width=120, fg_color=accent, command=self.toggle_play,
        )
        self.btn_play.pack(side="left", padx=(4, 6))
        self.btn_restart = ctk.CTkButton(
            btn_row, text="↺ Từ đầu", width=100, fg_color="transparent",
            border_width=1, border_color=muted, command=self.restart,
        )
        self.btn_restart.pack(side="left")

        if vlc is None:
            self._disable_all(f"Thiếu python-vlc / libvlc: {_VLC_IMPORT_ERR}")
        else:
            try:
                self._instance = vlc.Instance()
                self._player = self._instance.media_player_new()
            except Exception as e:
                self._disable_all(f"Không khởi tạo được VLC: {e}")

        self.bind("<Destroy>", self._on_destroy)

    # ══════════════════════════════════════════════════════════ Public API
    def load(self, path: str, autoplay: bool = False) -> bool:
        """Nạp 1 file video (nền HOẶC output cuối — API như nhau).
        Trả về True nếu nạp thành công, False nếu thiếu VLC hoặc file lỗi."""
        if self._player is None or not path or not os.path.exists(path):
            return False
        self.stop()
        self._path = path
        media = self._instance.media_new(path)
        self._player.set_media(media)
        self._embed_surface()
        self._placeholder.place_forget()

        try:
            media.parse()  # đủ nhanh với file local, lấy duration ngay
            self._duration_ms = media.get_duration()
        except Exception:
            self._duration_ms = 0
        self.lbl_total.configure(text=_fmt_time(self._duration_ms))
        self.slider.set(0)
        self.lbl_cur.configure(text="0:00")

        if autoplay:
            self.play()
        return True

    def play(self):
        if self._player is None or not self._path:
            return
        self._player.play()
        self._is_playing = True
        self.btn_play.configure(text="⏸ Tạm dừng")
        self._schedule_tick()

    def pause(self):
        if self._player is None:
            return
        self._player.pause()
        self._is_playing = False
        self.btn_play.configure(text="▶ Phát thử")

    def toggle_play(self):
        if not self._path:
            return
        self.pause() if self._is_playing else self.play()

    def stop(self):
        if self._player is not None:
            try:
                self._player.stop()
            except Exception:
                pass
        self._is_playing = False
        self.btn_play.configure(text="▶ Phát thử")
        if self._tick_job is not None:
            self.after_cancel(self._tick_job)
            self._tick_job = None

    def restart(self):
        if not self._path or self._player is None:
            return
        self._player.set_time(0)
        self.slider.set(0)
        self.lbl_cur.configure(text="0:00")
        self.play()

    def seek_seconds(self, seconds: float):
        """Cho phép app.py gọi từ Timeline hiện có (vd click 1 mốc thời gian)."""
        if self._player is None or self._duration_ms <= 0:
            return
        ms = max(0, min(self._duration_ms, int(seconds * 1000)))
        self._player.set_time(ms)
        self.slider.set(ms / self._duration_ms * 1000)
        self.lbl_cur.configure(text=_fmt_time(ms))

    # ══════════════════════════════════════════════════════════ Internal
    def _embed_surface(self):
        """Gán HWND/XID/NSObject của video_surface cho VLC vẽ đè lên. Phải
        gọi SAU khi widget đã render (winfo_id hợp lệ) và TRƯỚC play() đầu."""
        self.video_surface.update_idletasks()
        handle = self.video_surface.winfo_id()
        if sys.platform.startswith("win"):
            self._player.set_hwnd(handle)
        elif sys.platform.startswith("linux"):
            self._player.set_xwindow(handle)
        elif sys.platform == "darwin":
            self._player.set_nsobject(handle)

    def _schedule_tick(self):
        if self._tick_job is not None:
            self.after_cancel(self._tick_job)
        self._tick_job = self.after(200, self._tick)

    def _tick(self):
        """Chạy trên main thread (qua self.after) — an toàn đụng Tkinter,
        đúng nguyên tắc của dự án (không update UI từ thread lạ)."""
        if self._player is None or not self._is_playing:
            return
        # Phát hiện video kết thúc bằng State thay vì event callback của
        # libVLC (event chạy ở thread riêng của libVLC, không nên đụng
        # Tkinter trực tiếp từ đó) — poll ở đây luôn đã ở main thread rồi.
        if self._player.get_state() == vlc.State.Ended:
            self._is_playing = False
            self.btn_play.configure(text="▶ Phát thử")
            self.slider.set(1000)
            self.lbl_cur.configure(text=_fmt_time(self._duration_ms))
            return
        if not self._user_is_dragging:
            cur = self._player.get_time()
            if self._duration_ms > 0 and cur >= 0:
                self.slider.set(cur / self._duration_ms * 1000)
                self.lbl_cur.configure(text=_fmt_time(cur))
        self._schedule_tick()

    def _on_slider_press(self, _evt=None):
        self._user_is_dragging = True

    def _on_slider_release(self, _evt=None):
        self._user_is_dragging = False
        if self._player is not None and self._duration_ms > 0:
            ms = int(self.slider.get() / 1000 * self._duration_ms)
            self._player.set_time(ms)
            self.lbl_cur.configure(text=_fmt_time(ms))

    def _on_slider_drag(self, value):
        # command chạy cả lúc kéo lẫn khi set() bằng code — chỉ cập nhật
        # NHÃN thời gian ở đây, seek thật để dành lúc thả chuột
        # (_on_slider_release), tránh giật/lag khi đang kéo.
        if self._user_is_dragging and self._duration_ms > 0:
            ms = int(value / 1000 * self._duration_ms)
            self.lbl_cur.configure(text=_fmt_time(ms))

    def _disable_all(self, reason: str):
        self._placeholder.configure(text=f"⚠ Không dùng được player: {reason}")
        self.btn_play.configure(state="disabled")
        self.btn_restart.configure(state="disabled")
        self.slider.configure(state="disabled")

    def _on_destroy(self, _evt=None):
        if self._tick_job is not None:
            try:
                self.after_cancel(self._tick_job)
            except Exception:
                pass
        if self._player is not None:
            try:
                self._player.stop()
                self._player.release()
            except Exception:
                pass
        if self._instance is not None:
            try:
                self._instance.release()
            except Exception:
                pass
