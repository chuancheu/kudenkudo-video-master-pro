"""
================================================================================
tts_server_panel.py — Widget bật/tắt server OmniVoice trong GUI
================================================================================
Dùng trong app.py:
    from tts_server_panel import TTSServerControlPanel
    panel = TTSServerControlPanel(parent, log_fn=self._s3_log, omnivoice_script_path=...)
    panel.pack(fill="x", padx=10, pady=10)
"""
from __future__ import annotations
import threading
import customtkinter as ctk
from server_manager import OmniVoiceServerManager

STATUS_STYLE = {
    "stopped":  {"text": "⚪ {name}: Chưa chạy",         "fg_color": "#555555", "hover_color": "#666666"},
    "checking": {"text": "🔵 {name}: Đang kiểm tra...",   "fg_color": "#3a5f8a", "hover_color": "#4a70a0"},
    "starting": {"text": "🟡 {name}: Đang khởi động...", "fg_color": "#b8860b", "hover_color": "#c9950f"},
    "stopping": {"text": "🟡 {name}: Đang dừng...",       "fg_color": "#b8860b", "hover_color": "#c9950f"},
    "running":  {"text": "🟢 {name}: Đang chạy",          "fg_color": "#2e8b57", "hover_color": "#379966"},
    "error":    {"text": "🔴 {name}: Lỗi",                "fg_color": "#a83232", "hover_color": "#c23b3b"},
}

# Poll mỗi 15s (không phải 5s) — vì mỗi lần check với WSL có thể tốn 1-5s,
# poll dày quá dễ dồn thread khi WSL chậm. 15s vẫn đủ để cập nhật UI kịp thời.
POLL_INTERVAL_MS = 15000


class ServerToggleButton(ctk.CTkFrame):
    """Một dòng: nút toggle start/stop + nhãn PID/uptime + (tuỳ chọn) nút xem log.
    Toàn bộ I/O chạy nền — main thread chỉ update UI."""

    def __init__(self, master, name, manager, show_log_button=False, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.name = name
        self.manager = manager
        self.current_status = "stopped"
        self._poll_job = None
        self._busy = False          # True khi có 1 thao tác (check/start/stop) đang chạy nền
        self._destroyed = False

        self.toggle_btn = ctk.CTkButton(
            self, text=STATUS_STYLE["stopped"]["text"].format(name=name),
            fg_color=STATUS_STYLE["stopped"]["fg_color"],
            command=self._on_toggle, width=220,
        )
        self.toggle_btn.pack(side="left", padx=(0, 6))

        self.info_label = ctk.CTkLabel(
            self, text="PID: —   Uptime: —",
            text_color="#999999", font=("Consolas", 11),
        )
        self.info_label.pack(side="left", padx=(0, 6))

        if show_log_button:
            self.log_btn = ctk.CTkButton(
                self, text="📄 Xem log", width=90,
                fg_color="#3a3a3a", hover_color="#4a4a4a",
                command=self._on_view_log,
            )
            self.log_btn.pack(side="left")

        self.manager.status_callback = self._on_status_change

        # Refresh lần đầu SAU khi mainloop đã chạy ổn định (1s), tránh block lúc app vừa mở
        self.after(1000, self._schedule_background_check)
        self.bind("<Destroy>", self._on_destroy)

    # ------------------------------------------------------------------
    # TOGGLE (start/stop) — chạy nền, không bao giờ block main thread
    # ------------------------------------------------------------------
    def _on_toggle(self):
        if self._busy or self.current_status in ("starting", "stopping", "checking"):
            return  # đang bận, bỏ qua double-click

        is_stop = self.current_status == "running"
        self._busy = True
        self.toggle_btn.configure(state="disabled")
        self._set_style("stopping" if is_stop else "starting")

        def _worker():
            try:
                if is_stop:
                    self.manager.stop()
                else:
                    self.manager.start()
            except Exception as e:
                self.manager.log_callback(f"[{self.name}] Lỗi không mong muốn: {e}")
            finally:
                # Sau khi start()/stop() trả về (start() tự spawn thread riêng để
                # chờ server sẵn sàng — status_callback sẽ được gọi từ đó),
                # ta chỉ cần mở lại nút bấm.
                self._safe_after(0, self._on_action_done)

        threading.Thread(target=_worker, daemon=True, name=f"{self.name}-toggle").start()

    def _on_action_done(self):
        self._busy = False
        if not self._destroyed:
            self.toggle_btn.configure(state="normal")

    # ------------------------------------------------------------------
    # POLLING (kiểm tra trạng thái định kỳ) — luôn chạy trong thread riêng
    # ------------------------------------------------------------------
    def _schedule_background_check(self):
        if self._destroyed:
            return
        # Không check đè khi đang start/stop/checking dở, và không dồn thread
        # nếu lần check trước chưa xong (WSL chậm) — tránh tích lũy thread.
        if not self._busy and self.current_status not in ("starting", "stopping"):
            self._busy = True
            threading.Thread(
                target=self._background_check, daemon=True, name=f"{self.name}-poll"
            ).start()
        self._poll_job = self.after(POLL_INTERVAL_MS, self._schedule_background_check)

    def _background_check(self):
        try:
            running = self.manager.is_running()
            pid, uptime = self.manager.get_pid_uptime() if running else (None, "—")
        except Exception:
            running, pid, uptime = False, None, "—"
        self._safe_after(0, self._apply_check_result, running, pid, uptime)

    def _apply_check_result(self, running, pid, uptime):
        self._busy = False
        # Không ghi đè nếu người dùng vừa bấm start/stop trong lúc check đang chạy
        if self.current_status in ("starting", "stopping"):
            return
        self.current_status = "running" if running else "stopped"
        self._set_style(self.current_status)
        self.info_label.configure(
            text=f"PID: {pid or '—'}   Uptime: {uptime}" if running else "PID: —   Uptime: —"
        )

    # ------------------------------------------------------------------
    # status_callback do server_manager gọi (từ thread nền của start()/stop())
    # ------------------------------------------------------------------
    def _on_status_change(self, status):
        self._safe_after(0, self._update_ui_from_manager, status)

    def _update_ui_from_manager(self, status):
        self.current_status = status
        self._set_style(status)
        if status != "running":
            self.info_label.configure(text="PID: —   Uptime: —")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _set_style(self, status):
        if self._destroyed:
            return
        style = STATUS_STYLE.get(status, STATUS_STYLE["stopped"])
        try:
            self.toggle_btn.configure(
                text=style["text"].format(name=self.name),
                fg_color=style["fg_color"],
                hover_color=style["hover_color"],
            )
        except Exception:
            pass  # widget có thể đã bị huỷ giữa chừng

    def _safe_after(self, ms, fn, *args):
        """self.after() nhưng không crash nếu widget đã bị destroy."""
        if self._destroyed:
            return
        try:
            self.after(ms, fn, *args)
        except Exception:
            pass

    def _on_view_log(self):
        # Đọc log cũng là I/O tới WSL -> chạy nền, tránh treo khi bấm nút
        popup = ctk.CTkToplevel(self)
        popup.title(f"{self.name} — Log gần nhất")
        popup.geometry("700x400")
        popup.attributes("-topmost", True)
        box = ctk.CTkTextbox(popup, wrap="word", font=("Consolas", 11))
        box.pack(fill="both", expand=True, padx=10, pady=10)
        box.insert("1.0", "Đang tải log...")
        box.configure(state="disabled")

        def _worker():
            text = self.manager.view_log() if hasattr(self.manager, "view_log") else "(không hỗ trợ)"
            def _update():
                try:
                    box.configure(state="normal")
                    box.delete("1.0", "end")
                    box.insert("1.0", text)
                    box.configure(state="disabled")
                except Exception:
                    pass  # popup có thể đã bị đóng trước khi load xong
            self._safe_after(0, _update)

        threading.Thread(target=_worker, daemon=True, name=f"{self.name}-viewlog").start()

    def _on_destroy(self, event):
        if event.widget is not self:
            return
        self._destroyed = True
        if self._poll_job is not None:
            try:
                self.after_cancel(self._poll_job)
            except Exception:
                pass


class TTSServerControlPanel(ctk.CTkFrame):
    """Panel chứa hàng toggle bật/tắt server OmniVoice."""

    def __init__(self, master, log_fn, omnivoice_script_path=None,
                 omnivoice_exe_path=None, omnivoice_device="cuda:0", **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)

        # Tương thích ngược: nếu app.py cũ còn truyền omnivoice_exe_path,
        # vẫn nhận nhưng KHÔNG dùng để chạy server (exe đó là Gradio demo,
        # sai API) — chỉ omnivoice_script_path (omnivoice_server.py, Flask
        # thật có /health /voices /tts) mới được dùng để start server.
        #
        # omnivoice_device ("cuda:0" hoặc "cpu", từ nút chọn CPU/GPU trên UI):
        # ĐÃ XÁC NHẬN server_manager.py (OmniVoiceServerManager) nhận thẳng
        # qua constructor (device=...) và DÙNG THẬT khi build cmd khởi động
        # trong start() (--device {self.device}) — nhánh try dưới đây luôn
        # thành công với bản server_manager.py hiện tại. Vẫn giữ nhánh
        # except (TypeError) làm lưới an toàn phòng khi server_manager.py
        # được thay bằng bản khác không có tham số này trong tương lai —
        # server vẫn khởi động bình thường, không crash, chỉ mất tác dụng
        # chọn CPU/GPU (kèm cảnh báo log để dễ nhận ra).
        try:
            self.omnivoice_manager = OmniVoiceServerManager(
                script_path=omnivoice_script_path, log_callback=log_fn,
                device=omnivoice_device,
            )
        except TypeError:
            self.omnivoice_manager = OmniVoiceServerManager(
                script_path=omnivoice_script_path, log_callback=log_fn
            )
            if omnivoice_device:
                try:
                    self.omnivoice_manager.device = omnivoice_device
                except Exception:
                    pass
            if omnivoice_device and omnivoice_device not in ("cuda", "cuda:0"):
                log_fn(
                    "[OmniVoice] ⚠ server_manager.py hiện đang dùng KHÔNG hỗ trợ "
                    "tham số 'device' qua constructor — đã thử gán qua thuộc tính "
                    ".device nhưng KHÔNG chắc có tác dụng thật (tùy cách "
                    "server_manager.py build lệnh khởi động). Cần cập nhật "
                    "server_manager.py để nút chọn CPU/GPU hoạt động đúng."
                )

        self.omnivoice_toggle = ServerToggleButton(
            self, "OmniVoice", self.omnivoice_manager, show_log_button=True
        )
        self.omnivoice_toggle.pack(anchor="w", pady=2, fill="x")

        ctk.CTkLabel(
            self,
            text="💡 Bật server ở đây trước khi chọn engine OmniVoice bên dưới.\n"
                 "   Vietnamese TTS offline (không cần server): chọn engine VieNeu-TTS.",
            font=("Arial", 9), text_color="#5c6066", justify="left",
        ).pack(anchor="w", pady=(4, 0))
