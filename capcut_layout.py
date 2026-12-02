"""
Demo layout 4 vung kieu CapCut bang CustomTkinter.
Chay: pip install customtkinter  ->  python capcut_layout.py

Vung 1: Media / Am thanh / Van ban / Hieu ung (trai)
Vung 2: Preview 9:16 + dieu khien phat (giua)
Vung 3: Properties (phai)
Vung 4: Timeline (duoi): thuoc thoi gian, 4 track, keo clip, keo playhead, zoom
"""
import tkinter as tk
import customtkinter as ctk

# ---------- Theme ----------
BG = "#141414"
PANEL = "#1B1B1B"
PANEL2 = "#242424"
BORDER = "#2C2C2C"
ACCENT = "#22D3EE"
TEXT = "#E8E8E8"
MUTED = "#8C8C8C"

TRACKS = [
    ("Phụ đề", "#B8921F"),
    ("Video", "#2F7DD1"),
    ("Âm thanh", "#2FA36B"),
    ("Lồng tiếng", "#8E5BD6"),
]
RULER_H = 28
TRACK_H = 46
LABEL_W = 90


def fmt(t: float) -> str:
    return f"{int(t // 60):02d}:{t % 60:05.2f}"


# ---------- Timeline ----------
class Timeline(ctk.CTkFrame):
    def __init__(self, master, on_select, on_time):
        super().__init__(master, fg_color=PANEL, corner_radius=0)
        self.on_select = on_select
        self.on_time = on_time
        self.pps = 40  # pixel moi giay
        self.total = 120
        self.head = 0.0
        self.playing = False
        self.sel = None
        self.drag = None
        self.clips = [
            dict(track=1, start=0, dur=18, name="clip_goc_01.mp4"),
            dict(track=1, start=18, dur=24, name="clip_goc_02.mp4"),
            dict(track=1, start=42, dur=15, name="clip_goc_03.mp4"),
            dict(track=0, start=2, dur=10, name="Phụ đề VI"),
            dict(track=0, start=14, dur=12, name="Phụ đề VI"),
            dict(track=2, start=0, dur=40, name="nhac_nen.mp3"),
            dict(track=3, start=1, dur=16, name="TTS giọng nữ"),
            dict(track=3, start=19, dur=20, name="TTS giọng nữ"),
        ]

        # thanh cong cu
        bar = ctk.CTkFrame(self, fg_color=PANEL, height=38, corner_radius=0)
        bar.pack(fill="x")
        self.play_btn = ctk.CTkButton(bar, text="▶", width=34, height=26,
                                      fg_color=PANEL2, hover_color=BORDER,
                                      text_color=TEXT, command=self.toggle_play)
        self.play_btn.pack(side="left", padx=(10, 6), pady=6)
        self.time_lbl = ctk.CTkLabel(bar, text=f"{fmt(0)} / {fmt(self.total)}",
                                     text_color=TEXT, font=("Consolas", 13))
        self.time_lbl.pack(side="left", padx=6)
        for txt in ("✂ Cắt", "⧉ Nhân đôi", "🗑 Xóa"):
            ctk.CTkButton(bar, text=txt, width=78, height=26, fg_color="transparent",
                          hover_color=PANEL2, text_color=MUTED,
                          command=self.delete_sel if "Xóa" in txt else None
                          ).pack(side="left", padx=2)
        self.zoom = ctk.CTkSlider(bar, from_=10, to=120, width=130,
                                  progress_color=ACCENT, button_color=ACCENT,
                                  command=self.set_zoom)
        self.zoom.set(self.pps)
        self.zoom.pack(side="right", padx=12)
        ctk.CTkLabel(bar, text="🔍", text_color=MUTED).pack(side="right")

        # than timeline
        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True)
        h = RULER_H + len(TRACKS) * TRACK_H + 10
        self.labels = tk.Canvas(body, width=LABEL_W, height=h, bg=PANEL,
                                highlightthickness=0)
        self.labels.pack(side="left", fill="y")
        right = tk.Frame(body, bg=BG)
        right.pack(side="left", fill="both", expand=True)
        self.cv = tk.Canvas(right, bg=BG, highlightthickness=0, height=h)
        self.cv.pack(fill="both", expand=True)
        self.hbar = ctk.CTkScrollbar(right, orientation="horizontal",
                                     command=self.cv.xview, height=12)
        self.hbar.pack(fill="x")
        self.cv.configure(xscrollcommand=self.hbar.set)

        self.cv.bind("<ButtonPress-1>", self.press)
        self.cv.bind("<B1-Motion>", self.motion)
        self.cv.bind("<ButtonRelease-1>", lambda e: setattr(self, "drag", None))
        self.cv.bind("<MouseWheel>", self.wheel)
        self.cv.bind("<Configure>", lambda e: self.redraw())
        self.draw_labels()
        self.redraw()

    # --- ve ---
    def draw_labels(self):
        self.labels.delete("all")
        for i, (name, col) in enumerate(TRACKS):
            y = RULER_H + i * TRACK_H
            self.labels.create_rectangle(0, y, LABEL_W, y + TRACK_H,
                                         fill=PANEL if i % 2 else PANEL2,
                                         outline=BORDER)
            self.labels.create_oval(10, y + 19, 18, y + 27, fill=col, outline="")
            self.labels.create_text(26, y + TRACK_H / 2, text=name, anchor="w",
                                    fill=TEXT, font=("Segoe UI", 9))

    def x(self, s):
        return s * self.pps

    def redraw(self):
        c = self.cv
        c.delete("all")
        w = int(self.total * self.pps)
        h = RULER_H + len(TRACKS) * TRACK_H + 10
        c.configure(scrollregion=(0, 0, w + 200, h))
        # nen track
        for i in range(len(TRACKS)):
            y = RULER_H + i * TRACK_H
            c.create_rectangle(0, y, w + 200, y + TRACK_H,
                               fill=BG if i % 2 else "#181818", outline=BORDER)
        # thuoc
        c.create_rectangle(0, 0, w + 200, RULER_H, fill=PANEL, outline=BORDER)
        step = 1 if self.pps >= 60 else 5 if self.pps >= 20 else 10
        for s in range(0, self.total + 1):
            x = self.x(s)
            if s % step == 0:
                c.create_line(x, RULER_H - 12, x, RULER_H, fill=MUTED)
                c.create_text(x + 3, 8, text=f"{s // 60:02d}:{s % 60:02d}",
                              anchor="w", fill=MUTED, font=("Consolas", 8))
            elif self.pps >= 30:
                c.create_line(x, RULER_H - 5, x, RULER_H, fill=BORDER)
        # clip
        for i, k in enumerate(self.clips):
            col = TRACKS[k["track"]][1]
            x0, x1 = self.x(k["start"]), self.x(k["start"] + k["dur"])
            y0 = RULER_H + k["track"] * TRACK_H + 4
            y1 = y0 + TRACK_H - 8
            sel = i == self.sel
            c.create_rectangle(x0, y0, x1 - 1, y1, fill=col,
                               outline=ACCENT if sel else "", width=2 if sel else 0)
            c.create_text(x0 + 8, (y0 + y1) / 2, text=k["name"], anchor="w",
                          fill="white", font=("Segoe UI", 9),
                          width=max(10, x1 - x0 - 12))
        # playhead
        hx = self.x(self.head)
        c.create_line(hx, 0, hx, h, fill="white", width=2)
        c.create_polygon(hx - 6, 0, hx + 6, 0, hx, 12, fill="white", outline="")

    # --- tuong tac ---
    def press(self, e):
        x, y = self.cv.canvasx(e.x), e.y
        if y < RULER_H:
            self.drag = ("head", 0)
            self.set_head(x / self.pps)
            return
        for i in range(len(self.clips) - 1, -1, -1):
            k = self.clips[i]
            y0 = RULER_H + k["track"] * TRACK_H
            if (self.x(k["start"]) <= x <= self.x(k["start"] + k["dur"])
                    and y0 <= y <= y0 + TRACK_H):
                self.sel = i
                self.drag = ("clip", x / self.pps - k["start"])
                self.on_select(k)
                self.redraw()
                return
        self.sel = None
        self.on_select(None)
        self.redraw()

    def motion(self, e):
        if not self.drag:
            return
        x, y = self.cv.canvasx(e.x), e.y
        kind, off = self.drag
        if kind == "head":
            self.set_head(x / self.pps)
        elif kind == "clip" and self.sel is not None:
            k = self.clips[self.sel]
            k["start"] = max(0, min(self.total - k["dur"], round(x / self.pps - off, 1)))
            t = int((y - RULER_H) // TRACK_H)
            k["track"] = max(0, min(len(TRACKS) - 1, t))
            self.redraw()

    def wheel(self, e):
        if e.state & 0x4:  # Ctrl = zoom
            self.set_zoom(self.pps * (1.1 if e.delta > 0 else 0.9))
            self.zoom.set(self.pps)
        else:
            self.cv.xview_scroll(-1 if e.delta > 0 else 1, "units")

    def set_zoom(self, v):
        self.pps = max(10, min(120, float(v)))
        self.redraw()

    def set_head(self, t):
        self.head = max(0, min(self.total, t))
        self.time_lbl.configure(text=f"{fmt(self.head)} / {fmt(self.total)}")
        self.on_time(self.head)
        self.redraw()

    def delete_sel(self):
        if self.sel is not None:
            self.clips.pop(self.sel)
            self.sel = None
            self.on_select(None)
            self.redraw()

    def toggle_play(self):
        self.playing = not self.playing
        self.play_btn.configure(text="⏸" if self.playing else "▶")
        if self.playing:
            self.tick()

    def tick(self):
        if not self.playing:
            return
        if self.head >= self.total:
            self.toggle_play()
            return
        self.set_head(self.head + 0.033)
        self.after(33, self.tick)


# ---------- Panel helpers ----------
def tab_row(parent, names, on_change):
    row = ctk.CTkFrame(parent, fg_color="transparent")
    btns = {}

    def pick(n):
        for k, b in btns.items():
            b.configure(text_color=ACCENT if k == n else MUTED)
        on_change(n)

    for n in names:
        b = ctk.CTkButton(row, text=n, width=60, height=30, fg_color="transparent",
                          hover_color=PANEL2, text_color=MUTED, corner_radius=6,
                          font=("Segoe UI", 12, "bold"), command=lambda n=n: pick(n))
        b.pack(side="left", padx=2)
        btns[n] = b
    pick(names[0])
    return row


class LeftPanel(ctk.CTkFrame):
    def __init__(self, master):
        super().__init__(master, fg_color=PANEL, corner_radius=0)
        self.body = ctk.CTkFrame(self, fg_color="transparent")
        tab_row(self, ["Media", "Âm thanh", "Văn bản", "Hiệu ứng"],
                self.show).pack(fill="x", padx=6, pady=(8, 4))
        self.body.pack(fill="both", expand=True, padx=8, pady=4)
        self.show("Media")

    def show(self, name):
        for w in self.body.winfo_children():
            w.destroy()
        if name == "Media":
            ctk.CTkButton(self.body, text="＋  Nhập video", height=36, fg_color=ACCENT,
                          hover_color="#0EA5BD", text_color="#06232A",
                          font=("Segoe UI", 12, "bold")).pack(fill="x", pady=(2, 10))
            grid = ctk.CTkFrame(self.body, fg_color="transparent")
            grid.pack(fill="both", expand=True)
            for i in range(6):
                card = ctk.CTkFrame(grid, fg_color=PANEL2, corner_radius=8,
                                    width=130, height=90)
                card.grid(row=i // 2, column=i % 2, padx=4, pady=4)
                card.grid_propagate(False)
                ctk.CTkLabel(card, text=f"clip_{i + 1:02d}.mp4", text_color=MUTED,
                             font=("Segoe UI", 10)).place(relx=.5, rely=.5, anchor="center")
        else:
            for i in range(5):
                ctk.CTkButton(self.body, text=f"{name} mẫu {i + 1}", height=34,
                              anchor="w", fg_color=PANEL2, hover_color=BORDER,
                              text_color=TEXT).pack(fill="x", pady=3)


class Preview(ctk.CTkFrame):
    def __init__(self, master):
        super().__init__(master, fg_color=BG, corner_radius=0)
        self.holder = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        self.holder.pack(fill="both", expand=True)
        self.screen = ctk.CTkFrame(self.holder, fg_color="#0B0B0B", corner_radius=6,
                                   border_width=1, border_color=BORDER,
                                   width=250, height=444)
        self.screen.place(relx=.5, rely=.5, anchor="center")
        ctk.CTkLabel(self.screen, text="Xem trước\n9:16", text_color=MUTED,
                     font=("Segoe UI", 14)).place(relx=.5, rely=.4, anchor="center")
        self.sub = ctk.CTkLabel(self.screen, text="Phụ đề tiếng Việt ở đây",
                                text_color="white", fg_color="#000000",
                                font=("Segoe UI", 13, "bold"), corner_radius=4)
        self.sub.place(relx=.5, rely=.82, anchor="center")
        self.holder.bind("<Configure>", self.fit)
        self.time = ctk.CTkLabel(self, text="00:00.00", text_color=MUTED,
                                 font=("Consolas", 12))
        self.time.pack(pady=(0, 6))

    def fit(self, e):
        h = max(200, e.height - 24)
        w = int(h * 9 / 16)
        if w > e.width - 24:
            w = e.width - 24
            h = int(w * 16 / 9)
        self.screen.configure(width=w, height=h)

    def set_time(self, t):
        self.time.configure(text=fmt(t))


class RightPanel(ctk.CTkFrame):
    def __init__(self, master):
        super().__init__(master, fg_color=PANEL, corner_radius=0)
        tab_row(self, ["Video", "Âm thanh", "Tốc độ"], lambda n: None
                ).pack(fill="x", padx=6, pady=(8, 4))
        self.title = ctk.CTkLabel(self, text="Chưa chọn clip", text_color=TEXT,
                                  font=("Segoe UI", 13, "bold"), anchor="w")
        self.title.pack(fill="x", padx=14, pady=(8, 4))
        for name, lo, hi, v in [("Tỉ lệ", 10, 200, 100), ("Vị trí X", -100, 100, 0),
                                ("Vị trí Y", -100, 100, 0), ("Xoay", -180, 180, 0),
                                ("Độ mờ", 0, 100, 100), ("Âm lượng", 0, 200, 100)]:
            r = ctk.CTkFrame(self, fg_color="transparent")
            r.pack(fill="x", padx=14, pady=5)
            ctk.CTkLabel(r, text=name, text_color=MUTED, width=70, anchor="w").pack(side="left")
            s = ctk.CTkSlider(r, from_=lo, to=hi, progress_color=ACCENT,
                              button_color=ACCENT, height=14)
            s.set(v)
            s.pack(side="left", fill="x", expand=True)
        ctk.CTkSwitch(self, text="Làm mịn", progress_color=ACCENT,
                      text_color=TEXT).pack(anchor="w", padx=14, pady=(14, 4))
        ctk.CTkSwitch(self, text="Giữ tỉ lệ", progress_color=ACCENT,
                      text_color=TEXT).pack(anchor="w", padx=14, pady=4)

    def show_clip(self, k):
        self.title.configure(text=k["name"] if k else "Chưa chọn clip")


# ---------- App ----------
class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        self.title("Video Master Pro")
        self.geometry("1360x820")
        self.minsize(1100, 680)
        self.configure(fg_color=BG)

        self.grid_rowconfigure(1, weight=3)
        self.grid_rowconfigure(2, weight=2, minsize=270)
        self.grid_columnconfigure(0, weight=1)

        top = ctk.CTkFrame(self, fg_color=PANEL, height=48, corner_radius=0)
        top.grid(row=0, column=0, sticky="ew")
        ctk.CTkLabel(top, text="◧  VIDEO MASTER PRO", text_color=ACCENT,
                     font=("Segoe UI", 14, "bold")).pack(side="left", padx=16)
        ctk.CTkLabel(top, text="Dự án chưa đặt tên", text_color=MUTED
                     ).place(relx=.5, rely=.5, anchor="center")
        ctk.CTkButton(top, text="Xuất", width=90, height=30, fg_color=ACCENT,
                      hover_color="#0EA5BD", text_color="#06232A",
                      font=("Segoe UI", 12, "bold")).pack(side="right", padx=14, pady=9)

        main = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        main.grid(row=1, column=0, sticky="nsew", pady=2)
        main.grid_rowconfigure(0, weight=1)
        main.grid_columnconfigure(1, weight=1)

        self.left = LeftPanel(main)
        self.left.configure(width=320)
        self.left.grid(row=0, column=0, sticky="ns", padx=(0, 2))
        self.preview = Preview(main)
        self.preview.grid(row=0, column=1, sticky="nsew")
        self.right = RightPanel(main)
        self.right.configure(width=300)
        self.right.grid(row=0, column=2, sticky="ns", padx=(2, 0))
        self.left.grid_propagate(False)
        self.right.grid_propagate(False)

        self.timeline = Timeline(self, self.right.show_clip, self.preview.set_time)
        self.timeline.grid(row=2, column=0, sticky="nsew")


if __name__ == "__main__":
    App().mainloop()
