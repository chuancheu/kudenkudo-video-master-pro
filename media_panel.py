"""
media_panel.py — Khung MEDIA kiểu CapCut cho tab "Dựng".

Một nút "＋ Nhập" duy nhất cho MỌI nguồn (video, giọng đọc/audio, phụ đề SRT/ASS,
logo ảnh). Phần mềm tự nhận loại theo đuôi file, rồi hiện thành lưới thẻ có
ảnh thu nhỏ + tên + thời lượng. Bấm 1 thẻ = chọn file đó làm nguồn đang dùng
cho loại của nó (mỗi loại có đúng 1 file "Đang dùng", viền teal).

Tính năng quản lý & xóa tài nguyên:
  - Nút [✕] trực quan trên từng thẻ (hỗ trợ xóa cả file đang dùng lẫn file chờ).
  - Menu chuột phải (Context menu): Đặt làm nguồn đang dùng / Xóa khỏi Media / Mở thư mục.
  - Phím Delete bàn phím khi chọn thẻ.
  - Nút [🗑] trên thanh tiêu đề để dọn sạch toàn bộ tài nguyên khi cần làm mới dự án.
  - Callback on_remove đồng bộ tự động gỡ clip trên Timeline và làm sạch Preview.

API cho app.py:
    mp = MediaPanel(parent, colors=C, on_activate=fn(kind, path),
                    on_remove=fn(kind, path),
                    probe_fn=fn(path, kind) -> (PIL.Image | None, duration_s))
    mp.add_files([...])              # nhập (cũng là việc nút "＋ Nhập" làm)
    mp.set_active(kind, path)        # đồng bộ từ biến ngoài, KHÔNG gọi on_activate
    mp.clear_all()                   # xóa toàn bộ tài nguyên
    mp.scroll_canvas                 # đăng ký vào self._scrollable_canvases

kind: "video" | "audio" | "sub" | "logo"
"""
from __future__ import annotations
import os
import queue
import subprocess
import threading
import tkinter as tk
from tkinter import filedialog, messagebox
import customtkinter as ctk
from PIL import Image

EXTS = {
    "video": (".mp4", ".mkv", ".avi", ".mov", ".webm", ".m4v"),
    "audio": (".mp3", ".wav", ".aac", ".m4a", ".flac", ".ogg"),
    "sub":   (".srt", ".ass"),
    "logo":  (".png", ".jpg", ".jpeg", ".webp"),
}
KIND_LABEL = {"video": "Video", "audio": "Giọng", "sub": "Phụ đề", "logo": "Logo"}
KIND_ICON = {"video": "🎬", "audio": "🎵", "sub": "📝", "logo": "🖼"}

TILE_W = 118          # bề rộng thẻ
CELL_W = TILE_W + 8   # + khoảng cách
THUMB_W, THUMB_H = 108, 62


def classify(path: str) -> str | None:
    ext = os.path.splitext(path)[1].lower()
    for kind, exts in EXTS.items():
        if ext in exts:
            return kind
    return None


def _fmt_dur(sec: float) -> str:
    s = int(max(0, sec))
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:d}:{s:02d}"


def _fit(img: Image.Image, w: int, h: int) -> Image.Image:
    """Co ảnh vừa khung w×h (giữ tỉ lệ), nền đen — video dọc 9:16 sẽ có 2 dải đen."""
    iw, ih = img.size
    sc = min(w / iw, h / ih)
    nw, nh = max(1, int(iw * sc)), max(1, int(ih * sc))
    out = Image.new("RGB", (w, h), (0, 0, 0))
    out.paste(img.resize((nw, nh), Image.LANCZOS), ((w - nw) // 2, (h - nh) // 2))
    return out


def _open_folder(path: str):
    """Mở thư mục chứa file trong File Explorer."""
    if not path:
        return
    try:
        folder = os.path.dirname(os.path.abspath(path)) if os.path.isfile(path) else os.path.abspath(path)
        if os.path.exists(folder):
            if os.name == "nt":
                os.startfile(folder)
            else:
                subprocess.Popen(["xdg-open", folder])
    except Exception:
        pass


def _attach_tooltip(widget, text: str, bg="#1d1d20", fg="#e8e8ec"):
    """Gắn tooltip nổi nhẹ khi rê chuột vào widget."""
    state = {"win": None}

    def show(_e):
        if state["win"] is not None:
            return
        try:
            x = widget.winfo_rootx() + widget.winfo_width() // 2
            y = widget.winfo_rooty() + widget.winfo_height() + 4
            win = tk.Toplevel(widget)
            win.wm_overrideredirect(True)
            win.wm_geometry(f"+{x}+{y}")
            try:
                win.attributes("-topmost", True)
            except Exception:
                pass
            tk.Label(win, text=text, bg=bg, fg=fg,
                     font=("Arial", 9), padx=8, pady=4, bd=0).pack()
            state["win"] = win
        except Exception:
            pass

    def hide(_e):
        if state["win"] is not None:
            try:
                state["win"].destroy()
            except Exception:
                pass
            state["win"] = None

    widget.bind("<Enter>", show)
    widget.bind("<Leave>", hide)


class MediaPanel(ctk.CTkFrame):
    def __init__(self, master, colors: dict, on_activate=None, on_remove=None, probe_fn=None, **kw):
        super().__init__(master, fg_color="transparent", **kw)
        self._C = colors
        self._on_activate = on_activate
        self._on_remove = on_remove
        self._probe_fn = probe_fn
        self._items: list[dict] = []
        self._active: dict[str, str] = {}
        self._selected_item: dict | None = None
        self._relayout_job = None
        self._cols = 0
        self._q: "queue.Queue" = queue.Queue()
        self._worker = None

        accent = colors.get("accent", "#00d9c0")

        # ── Thanh nút trên cùng: "+ Nhập file" & nút "🗑" Xóa tất cả ────────
        top_bar = ctk.CTkFrame(self, fg_color="transparent")
        top_bar.pack(fill="x", pady=(0, 2))

        btn_import = ctk.CTkButton(
            top_bar, text="＋  Nhập file", height=34, corner_radius=8,
            font=("Arial", 12, "bold"), fg_color=accent,
            hover_color=colors.get("blue_h", accent), text_color="#06232A",
            command=self.import_dialog,
        )
        btn_import.pack(side="left", fill="x", expand=True, padx=(0, 4))

        btn_clear = ctk.CTkButton(
            top_bar, text="🗑", width=34, height=34, corner_radius=8,
            font=("Segoe UI Emoji", 13), fg_color=colors.get("card2", "#1d1d20"),
            hover_color=colors.get("red", "#f85149"), text_color=colors.get("dim", "#8b8b92"),
            command=self.clear_all,
        )
        btn_clear.pack(side="right")
        _attach_tooltip(btn_clear, "Xóa tất cả tài nguyên trong Media & Timeline",
                        bg=colors.get("card2", "#1d1d20"), fg=colors.get("text", "#e8e8ec"))

        ctk.CTkLabel(
            self, text="Video · giọng đọc · phụ đề SRT · logo — chọn nhiều file cùng lúc",
            font=("Arial", 9), text_color=colors.get("dim", "#6b6b70"),
        ).pack(anchor="w", pady=(0, 4))

        # ── Vùng lưới cuộn ───────────────────────────────────────────────────
        wrap = tk.Frame(self, bg=colors.get("bg", "#0e0e10"), highlightthickness=0)
        wrap.pack(fill="both", expand=True)
        self.scroll_canvas = tk.Canvas(wrap, highlightthickness=0, borderwidth=0,
                                       bg=colors.get("bg", "#0e0e10"))
        vsb = ctk.CTkScrollbar(wrap, orientation="vertical", command=self.scroll_canvas.yview)
        self.scroll_canvas.configure(yscrollcommand=vsb.set)
        self.scroll_canvas.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        self._grid = tk.Frame(self.scroll_canvas, bg=colors.get("bg", "#0e0e10"))
        self._grid_id = self.scroll_canvas.create_window((0, 0), window=self._grid, anchor="nw")
        self._grid.bind("<Configure>", lambda _e: self.scroll_canvas.configure(
            scrollregion=self.scroll_canvas.bbox("all")))
        self.scroll_canvas.bind("<Configure>", self._on_canvas_configure)

        def _wheel(e):
            self.scroll_canvas.yview_scroll(int(-1 * (e.delta / 120)), "units")
        self.scroll_canvas.bind("<Enter>", lambda _e: self.scroll_canvas.bind_all("<MouseWheel>", _wheel))
        self.scroll_canvas.bind("<Leave>", lambda _e: self.scroll_canvas.unbind_all("<MouseWheel>"))

        self._empty = None
        self._show_empty()

        # Bắt phím Delete trên canvas cuộn khi chọn thẻ
        self.scroll_canvas.bind("<Delete>", self._on_key_delete)
        self.scroll_canvas.bind("<BackSpace>", self._on_key_delete)

    # ═════════════════════════════════════════════════════════ API
    def import_dialog(self):
        root = self.winfo_toplevel()
        allx = " ".join(f"*{e}" for exts in EXTS.values() for e in exts)
        types = [("Tất cả media", allx)]
        for kind, exts in EXTS.items():
            types.append((KIND_LABEL[kind], " ".join(f"*{e}" for e in exts)))
        paths = filedialog.askopenfilenames(filetypes=types, parent=root,
                                            title="Nhập file vào Media")
        try:   # Windows: filedialog không tự trả focus
            root.focus_force()
            root.lift()
        except Exception:
            pass
        if paths:
            self.add_files(list(paths))

    def add_files(self, paths, activate: bool = True):
        """Nhập file. Với mỗi loại: file đầu tiên nhập vào sẽ thành "Đang dùng"
        nếu loại đó chưa có file nào đang dùng."""
        known = {it["path"] for it in self._items}
        for p in paths:
            if not p or not os.path.isfile(p):
                continue
            kind = classify(p)
            if kind is None:
                continue
            if p not in known:
                self._add_item(p, kind)
                known.add(p)
            if activate and kind not in self._active:
                self._activate(kind, p, notify=True)
        self._refresh_all()
        self._relayout()

    def set_active(self, kind: str, path: str):
        """Đồng bộ từ ngoài (biến _s4_video... đổi). Không gọi on_activate."""
        path = (path or "").strip()
        if not path:
            self._active.pop(kind, None)
            self._refresh_all()
            return
        if os.path.isfile(path) and path not in {it["path"] for it in self._items}:
            self._add_item(path, kind)
            self._relayout()
        self._active[kind] = path
        self._refresh_all()

    def clear_all(self):
        """Xóa toàn bộ tài nguyên trong Media và gỡ khỏi Timeline sau khi xác nhận."""
        if not self._items:
            return
        n = len(self._items)
        ans = messagebox.askyesno(
            "Xác nhận dọn sạch Media",
            f"Bạn có chắc muốn xóa TOÀN BỘ ({n} tài nguyên) trong Media\n"
            "và thiết lập lại Timeline không?",
            parent=self.winfo_toplevel()
        )
        if not ans:
            return

        active_to_clear = list(self._active.items())
        for it in list(self._items):
            try:
                it["tile"].destroy()
            except Exception:
                pass
        self._items.clear()
        self._active.clear()
        self._selected_item = None

        if self._on_remove:
            for kind, path in active_to_clear:
                try:
                    self._on_remove(kind, path)
                except Exception:
                    pass

        self._show_empty()
        self._relayout()

    # ═════════════════════════════════════════════════════════ nội bộ
    def _show_empty(self):
        if self._empty is None:
            self._empty = ctk.CTkLabel(
                self._grid, text="Chưa có file nào.\nBấm  ＋ Nhập file  để bắt đầu.",
                font=("Arial", 11), text_color=self._C.get("dim", "#6b6b70"), justify="center")
        self._empty.grid(row=0, column=0, padx=20, pady=40)

    def _add_item(self, path: str, kind: str):
        C = self._C
        tile = ctk.CTkFrame(self._grid, width=TILE_W, fg_color=C.get("card2", "#1d1d20"),
                            corner_radius=8, border_width=2, border_color=C.get("border", "#2a2a2e"))
        thumb = ctk.CTkLabel(tile, text=KIND_ICON[kind], width=THUMB_W, height=THUMB_H,
                             fg_color="#000000", corner_radius=6, font=("Segoe UI Emoji", 22))
        thumb.pack(padx=4, pady=(4, 2))
        name = os.path.basename(path)
        short = name if len(name) <= 17 else name[:8] + "…" + name[-8:]
        lbl_name = ctk.CTkLabel(tile, text=short, font=("Arial", 10), anchor="w",
                                text_color=C.get("text", "#e8e8ec"))
        lbl_name.pack(fill="x", padx=6)
        lbl_meta = ctk.CTkLabel(tile, text=KIND_LABEL[kind], font=("Arial", 9), anchor="w",
                                text_color=C.get("dim", "#6b6b70"))
        lbl_meta.pack(fill="x", padx=6, pady=(0, 5))

        # Nút ✕ góc trên bên phải — LUÔN HIỂN THỊ để xóa bất cứ lúc nào
        btn_x = ctk.CTkButton(tile, text="✕", width=20, height=20, corner_radius=10,
                              fg_color="#18181c", hover_color=C.get("red", "#f85149"),
                              text_color="#ffffff", font=("Arial", 9, "bold"))
        btn_x.place(relx=1.0, x=-5, y=5, anchor="ne")
        _attach_tooltip(btn_x, "Xóa tài nguyên này",
                        bg=C.get("card2", "#1d1d20"), fg=C.get("text", "#e8e8ec"))

        it = dict(path=path, kind=kind, tile=tile, thumb=thumb, meta=lbl_meta,
                  btn_x=btn_x, dur=0.0, img=None)
        btn_x.configure(command=lambda it=it: self._remove(it))

        for w in (tile, thumb, lbl_name, lbl_meta):
            w.bind("<Button-1>", lambda _e, it=it: self._on_click(it))
            w.bind("<Button-3>", lambda _e, it=it: self._show_context_menu(_e, it))
            w.bind("<Button-2>", lambda _e, it=it: self._show_context_menu(_e, it))
            try:
                w.bind("<Delete>", self._on_key_delete)
                w.bind("<BackSpace>", self._on_key_delete)
            except Exception:
                pass

        self._items.append(it)
        if self._empty is not None:
            try:
                self._empty.grid_forget()
            except Exception:
                pass
            self._empty = None
        self._q.put(it)
        self._ensure_worker()

    def _show_context_menu(self, e, it):
        """Hiện menu ngữ cảnh chuột phải trên thẻ tài nguyên."""
        self._selected_item = it
        menu = tk.Menu(self, tearoff=0, bg=self._C.get("card2", "#1d1d20"),
                       fg=self._C.get("text", "#ffffff"),
                       activebackground=self._C.get("accent", "#00d9c0"),
                       activeforeground="#06232a", font=("Arial", 9))
        is_act = self._active.get(it["kind"]) == it["path"]
        if not is_act:
            menu.add_command(label="✓ Đặt làm nguồn đang dùng",
                             command=lambda: self._on_click(it))
            menu.add_separator()
        menu.add_command(label="🗑 Xóa khỏi Media",
                         command=lambda: self._remove(it))
        menu.add_separator()
        menu.add_command(label="📂 Mở thư mục chứa file",
                         command=lambda: _open_folder(it["path"]))
        try:
            menu.tk_popup(e.x_root, e.y_root)
        finally:
            menu.grab_release()

    def _on_key_delete(self, _e=None):
        """Xử lý phím Delete bàn phím khi chọn thẻ."""
        try:
            focus_widget = self.focus_get()
            if focus_widget is not None:
                cls_name = focus_widget.winfo_class().lower()
                if "entry" in cls_name or "text" in cls_name:
                    return
        except Exception:
            pass
        if getattr(self, "_selected_item", None) and self._selected_item in self._items:
            self._remove(self._selected_item)

    def _on_click(self, it):
        self._selected_item = it
        try:
            self.scroll_canvas.focus_set()
        except Exception:
            pass
        self._activate(it["kind"], it["path"], notify=True)
        self._refresh_all()

    def _activate(self, kind: str, path: str, notify: bool):
        self._active[kind] = path
        if notify and self._on_activate:
            try:
                self._on_activate(kind, path)
            except Exception:
                pass

    def _remove(self, it, confirm_if_active: bool = True):
        """Xóa tài nguyên khỏi Media bin. Nếu đang active -> xác nhận và dọn dẹp Timeline."""
        if not it:
            return
        is_act = self._active.get(it["kind"]) == it["path"]
        if is_act and confirm_if_active:
            name = os.path.basename(it["path"])
            kind_name = KIND_LABEL.get(it["kind"], "Tài nguyên")
            ans = messagebox.askyesno(
                "Xác nhận xóa tài nguyên",
                f"{kind_name} '{name}' đang được sử dụng trong Timeline.\n\n"
                "Bạn có chắc chắn muốn xóa tài nguyên này khỏi Media và gỡ khỏi Timeline không?",
                parent=self.winfo_toplevel()
            )
            if not ans:
                return

        try:
            it["tile"].destroy()
        except Exception:
            pass
        if it in self._items:
            self._items.remove(it)
        if getattr(self, "_selected_item", None) == it:
            self._selected_item = None

        if is_act:
            self._active.pop(it["kind"], None)
            if self._on_remove:
                try:
                    self._on_remove(it["kind"], it["path"])
                except Exception as err:
                    print(f"Lỗi khi gọi on_remove: {err}")

        if not self._items:
            self._show_empty()

        self._relayout()
        self._refresh_all()

    def _refresh_all(self):
        C = self._C
        for it in self._items:
            try:
                is_act = self._active.get(it["kind"]) == it["path"]
                it["tile"].configure(border_color=C.get("accent", "#00d9c0") if is_act
                                     else C.get("border", "#2a2a2e"))
                d = f" · {_fmt_dur(it['dur'])}" if it["dur"] > 0 else ""
                if is_act:
                    it["meta"].configure(text=f"✓ Đang dùng{d}", text_color=C.get("accent", "#00d9c0"))
                else:
                    it["meta"].configure(text=f"{KIND_LABEL[it['kind']]}{d}",
                                         text_color=C.get("dim", "#6b6b70"))
                # Luôn hiển thị nút ✕ để người dùng có thể xóa bất cứ lúc nào
                it["btn_x"].place(relx=1.0, x=-5, y=5, anchor="ne")
            except Exception:
                pass

    # ── bố cục lưới theo bề rộng ─────────────────────────────────────────────
    def _on_canvas_configure(self, e):
        self.scroll_canvas.itemconfig(self._grid_id, width=e.width)
        if self._relayout_job is not None:
            try:
                self.after_cancel(self._relayout_job)
            except Exception:
                pass
        self._relayout_job = self.after(60, self._relayout)

    def _relayout(self):
        self._relayout_job = None
        w = self.scroll_canvas.winfo_width()
        cols = max(1, (w - 4) // CELL_W)
        for i, it in enumerate(self._items):
            it["tile"].grid(row=i // cols, column=i % cols, padx=3, pady=3, sticky="n")
        self._cols = cols

    # ── ảnh thu nhỏ + thời lượng (1 thread nền, tuần tự — tránh nhiều ffmpeg cùng lúc) ──
    def _ensure_worker(self):
        if self._worker is None or not self._worker.is_alive():
            self._worker = threading.Thread(target=self._work, daemon=True, name="media-probe")
            self._worker.start()

    def _work(self):
        while True:
            try:
                it = self._q.get(timeout=2.0)
            except queue.Empty:
                return
            img, dur = None, 0.0
            try:
                if it["kind"] == "logo":
                    img = Image.open(it["path"]).convert("RGBA")
                    bg = Image.new("RGB", img.size, (40, 40, 44))
                    bg.paste(img, mask=img.split()[3])
                    img = bg
                elif self._probe_fn and it["kind"] in ("video", "audio"):
                    img, dur = self._probe_fn(it["path"], it["kind"])
            except Exception:
                img, dur = None, 0.0
            try:
                self.after(0, self._apply_probe, it, img, dur)
            except Exception:
                return

    def _apply_probe(self, it, img, dur):
        if it not in self._items:
            return
        it["dur"] = float(dur or 0.0)
        if img is not None:
            try:
                tw, th = THUMB_W * 2, THUMB_H * 2    # 2x cho màn hình DPI cao
                ci = ctk.CTkImage(light_image=_fit(img.convert("RGB"), tw, th),
                                  dark_image=_fit(img.convert("RGB"), tw, th),
                                  size=(THUMB_W, THUMB_H))
                it["img"] = ci   # giữ tham chiếu, không thì bị GC mất ảnh
                it["thumb"].configure(image=ci, text="")
            except Exception:
                pass
        self._refresh_all()
