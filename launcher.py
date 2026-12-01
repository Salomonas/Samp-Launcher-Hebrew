"""ממשק המשתמש הגרפי של הלאנצ'ר - עיצוב גיימינג מודרני עם גלריית תמונות מתיקיית pictures."""

from __future__ import annotations

import ctypes
import os
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Optional
import webbrowser

import config
import core

try:
    from PIL import Image, ImageDraw, ImageOps, ImageTk
except ImportError:  # גיבוי אם Pillow לא מותקן
    Image = None  # type: ignore[assignment]
    ImageDraw = None  # type: ignore[assignment]
    ImageOps = None  # type: ignore[assignment]
    ImageTk = None  # type: ignore[assignment]


# --- פלטת צבעים מודרנית (Dark Gaming Theme) ---
BG_DARK = "#11111b"
BG_HEADER = "#161624"
BG_CARD = "#1e1e2e"
BG_INPUT = "#2a2b3d"
BORDER_COLOR = "#34364c"

TEXT_PRIMARY = "#edf2ff"
TEXT_SECONDARY = "#bac2de"
TEXT_MUTED = "#8c93b0"

ACCENT = "#89b4fa"
ACCENT_HOVER = "#74c7ec"
ACCENT_TEXT = "#0b0d17"

SUCCESS = "#a6e3a1"
SUCCESS_BG = "#1b2e26"
WARNING = "#f9e2af"
WARNING_BG = "#2e281b"
ERROR = "#f38ba8"
INFO_BG = "#1c263b"

BTN_SECONDARY = "#313244"
BTN_SECONDARY_HOVER = "#45475a"
BTN_DANGER = "#f38ba8"
BTN_DANGER_HOVER = "#eba0ac"

FONT_FAMILY = "Segoe UI"
IMAGE_EXTENSIONS = (".webp", ".png", ".jpg", ".jpeg")


def _enable_dpi_awareness() -> None:
    """משפר את חדות הטקסט במסכים עם קנה מידה (Scaling) ב-Windows."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _get_resource_path(*parts: str) -> str:
    """מאתר קבצי משאבים הן בהרצה רגילה והן מתוך PyInstaller EXE."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, *parts)


def _rtl(text: str) -> str:
    """מסדר כיוון כתיבה תקין מימין לשמאל ב-Tkinter עבור עברית משולבת באנגלית וסימנים."""
    if not text:
        return text
    cleaned = text.strip("\u202b\u202c\u200f")
    fixed = (
        cleaned.replace("ל-", "ל\u05be")
        .replace("ב-", "ב\u05be")
        .replace("● ", "●\u200f ")
        .replace(": ", ":\u200f ")
    )
    return f"\u202b\u200f{fixed}\u202c"


def _create_fallback_icon() -> Optional[tk.PhotoImage]:
    """יוצר אייקון חלון בסיסי בזיכרון אם app_icon.png לא נמצא."""
    try:
        size = 32
        img = tk.PhotoImage(width=size, height=size)
        rows = []
        for y in range(size):
            row_colors = []
            for x in range(size):
                dx = abs(x - 15.5)
                dy = abs(y - 15.5)
                in_rounded = (dx <= 13 and dy <= 13) and not (
                    dx > 10.5 and dy > 10.5 and (dx - 10.5) ** 2 + (dy - 10.5) ** 2 > 7
                )
                if not in_rounded:
                    row_colors.append(BG_DARK)
                elif 11 <= x <= 21 and 8 <= y <= 23 and (
                    (x - 11) * 1.4 <= (y - 8) if y < 16 else (x - 11) * 1.4 <= (23 - y)
                ):
                    row_colors.append("#ffffff")
                else:
                    row_colors.append("#3b6fd8")
            rows.append("{" + " ".join(row_colors) + "}")
        img.put(" ".join(rows))
        return img
    except Exception:
        return None


class SmoothProgressBar(tk.Canvas):
    """פס התקדמות מעוגל ומודרני המצויר על Canvas."""

    def __init__(self, parent: tk.Widget, height: int = 11, **kwargs) -> None:
        super().__init__(
            parent,
            height=height,
            bg=BG_CARD,
            highlightthickness=0,
            bd=0,
            **kwargs,
        )
        self._value = 0.0
        self._indeterminate = False
        self._pulse_pos = 0.0
        self._pulse_job: Optional[str] = None
        self.bind("<Configure>", lambda _e: self._redraw())

    def set_value(self, percent: float) -> None:
        self._stop_pulse()
        self._indeterminate = False
        self._value = max(0.0, min(100.0, float(percent)))
        self._redraw()

    def start_indeterminate(self) -> None:
        if self._indeterminate:
            return
        self._indeterminate = True
        self._pulse_pos = 0.0
        self._animate_pulse()

    def stop_indeterminate(self) -> None:
        self._stop_pulse()
        self._indeterminate = False
        self._redraw()

    def _stop_pulse(self) -> None:
        if self._pulse_job is not None:
            try:
                self.after_cancel(self._pulse_job)
            except tk.TclError:
                pass
            self._pulse_job = None

    def _animate_pulse(self) -> None:
        if not self._indeterminate:
            return
        self._pulse_pos = (self._pulse_pos + 0.04) % 1.3
        self._redraw()
        self._pulse_job = self.after(30, self._animate_pulse)

    def _draw_round_rect(self, x1: float, y1: float, x2: float, y2: float, r: float, fill: str) -> None:
        r = min(r, (x2 - x1) / 2, (y2 - y1) / 2)
        if r <= 0 or x2 <= x1:
            return
        pts = [
            x1 + r, y1,
            x2 - r, y1,
            x2, y1,
            x2, y1 + r,
            x2, y2 - r,
            x2, y2,
            x2 - r, y2,
            x1 + r, y2,
            x1, y2,
            x1, y2 - r,
            x1, y1 + r,
            x1, y1,
        ]
        self.create_polygon(pts, smooth=True, fill=fill, outline="")

    def _redraw(self) -> None:
        self.delete("all")
        w = max(self.winfo_width(), 20)
        h = max(self.winfo_height(), 8)
        r = h / 2
        self._draw_round_rect(0, 0, w, h, r, BG_INPUT)

        if self._indeterminate:
            seg_w = max(w * 0.28, 30)
            start = (self._pulse_pos * (w + seg_w)) - seg_w
            x1 = max(0.0, start)
            x2 = min(float(w), start + seg_w)
            if x2 - x1 > 4:
                self._draw_round_rect(x1, 0, x2, h, r, ACCENT_HOVER)
        elif self._value > 0:
            fill_w = max(h, (self._value / 100.0) * w)
            fill_color = SUCCESS if self._value >= 100.0 else ACCENT
            self._draw_round_rect(0, 0, min(float(w), fill_w), h, r, fill_color)


class ArtworkPanel(tk.Canvas):
    """פאנל תצוגת תמונות צידי מתיקיית pictures עם מעבר אוטומטי וכפתורי ניווט."""

    def __init__(self, parent: tk.Widget, width: int = 290, height: int = 540) -> None:
        super().__init__(
            parent,
            width=width,
            height=height,
            bg=BG_HEADER,
            highlightthickness=0,
            bd=0,
        )
        self.panel_w = width
        self.panel_h = height
        self.slides: list[object] = []
        self.current_idx = 0
        self._auto_job: Optional[str] = None
        self._dot_ids: list[int] = []

        self._load_slides()
        self._render_current()
        if len(self.slides) > 1:
            self._schedule_next()

    def _load_slides(self) -> None:
        pics_dir = _get_resource_path("pictures")
        if not os.path.isdir(pics_dir) or Image is None or ImageTk is None or ImageOps is None:
            return

        files = sorted(
            f for f in os.listdir(pics_dir)
            if f.lower().endswith(IMAGE_EXTENSIONS) and not f.lower().startswith("app_icon")
        )

        for fname in files:
            fpath = os.path.join(pics_dir, fname)
            try:
                img = Image.open(fpath).convert("RGBA")
                fitted = ImageOps.fit(
                    img,
                    (self.panel_w, self.panel_h),
                    method=Image.Resampling.LANCZOS,
                    centering=(0.5, 0.5),
                )
                # שכבת הצללה מדורגת בתחתית לקריאות הכיתוב והנקודות
                overlay = Image.new("RGBA", (self.panel_w, self.panel_h), (0, 0, 0, 0))
                draw = ImageDraw.Draw(overlay)
                grad_h = 150
                for dy in range(grad_h):
                    alpha = int(215 * ((dy / grad_h) ** 1.4))
                    y = self.panel_h - grad_h + dy
                    draw.line([(0, y), (self.panel_w, y)], fill=(17, 17, 27, alpha))
                # הצללה קלה למעלה
                for dy in range(50):
                    alpha = int(110 * (1.0 - dy / 50))
                    draw.line([(0, dy), (self.panel_w, dy)], fill=(17, 17, 27, alpha))

                combined = Image.alpha_composite(fitted, overlay)
                self.slides.append(ImageTk.PhotoImage(combined))
            except Exception:
                continue

    def _render_current(self) -> None:
        self.delete("all")
        self._dot_ids.clear()

        if not self.slides:
            self.create_rectangle(0, 0, self.panel_w, self.panel_h, fill=BG_HEADER, outline="")
            self.create_text(
                self.panel_w // 2,
                self.panel_h // 2,
                text="GTA:SA\nSA-MP",
                fill=ACCENT,
                font=(FONT_FAMILY, 22, "bold"),
                justify="center",
            )
            return

        self.create_image(0, 0, anchor="nw", image=self.slides[self.current_idx])

        # תגית עליונה נקייה
        self.create_text(
            self.panel_w - 16,
            24,
            anchor="e",
            text="SAN ANDREAS • VOICE READY",
            fill="#e2e8f0",
            font=(FONT_FAMILY, 8, "bold"),
        )

        # כותרת תחתונה מעל הגרדיאנט
        self.create_text(
            self.panel_w // 2,
            self.panel_h - 62,
            anchor="center",
            text="GTA San Andreas + SA-MP",
            fill="#ffffff",
            font=(FONT_FAMILY, 12, "bold"),
        )
        self.create_text(
            self.panel_w // 2,
            self.panel_h - 42,
            anchor="center",
            text="מוכן להורדה והפעלה מהירה",
            fill=TEXT_SECONDARY,
            font=(FONT_FAMILY, 8),
        )

        if len(self.slides) > 1:
            # נקודות מעבר לחיצות
            total = len(self.slides)
            spacing = 16
            start_x = (self.panel_w - (total - 1) * spacing) / 2
            y = self.panel_h - 18
            for i in range(total):
                cx = start_x + i * spacing
                is_active = (i == self.current_idx)
                r = 4.5 if is_active else 3.2
                color = ACCENT if is_active else "#7f849c"
                dot = self.create_oval(cx - r, y - r, cx + r, y + r, fill=color, outline="")
                self.tag_bind(dot, "<Button-1>", lambda _e, idx=i: self.show_slide(idx))
                self._dot_ids.append(dot)

            # חצי ניווט עדינים משמאל ומימין
            prev_btn = self.create_text(20, self.panel_h - 19, text="‹", fill=TEXT_PRIMARY, font=(FONT_FAMILY, 15, "bold"))
            next_btn = self.create_text(self.panel_w - 20, self.panel_h - 19, text="›", fill=TEXT_PRIMARY, font=(FONT_FAMILY, 15, "bold"))
            self.tag_bind(prev_btn, "<Button-1>", lambda _e: self.prev_slide())
            self.tag_bind(next_btn, "<Button-1>", lambda _e: self.next_slide())

    def show_slide(self, idx: int) -> None:
        if not self.slides:
            return
        self.current_idx = idx % len(self.slides)
        self._render_current()
        self._reset_timer()

    def next_slide(self) -> None:
        self.show_slide(self.current_idx + 1)

    def prev_slide(self) -> None:
        self.show_slide(self.current_idx - 1)

    def _schedule_next(self) -> None:
        self._auto_job = self.after(6000, self._auto_advance)

    def _auto_advance(self) -> None:
        if len(self.slides) > 1:
            self.current_idx = (self.current_idx + 1) % len(self.slides)
            self._render_current()
            self._schedule_next()

    def _reset_timer(self) -> None:
        self.stop_auto()
        if len(self.slides) > 1:
            self._schedule_next()

    def stop_auto(self) -> None:
        if self._auto_job is not None:
            try:
                self.after_cancel(self._auto_job)
            except tk.TclError:
                pass
            self._auto_job = None


class SampLauncherApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(config.SERVER_NAME)
        self.root.configure(bg=BG_DARK)
        self.root.resizable(False, False)

        self._icon_img: Optional[tk.PhotoImage] = None
        self._apply_window_icon()

        self.gta_dirs = core.get_saved_gta_dirs(config.DEFAULT_INSTALL_DIR)
        self.install_dir = core.get_saved_install_dir(config.DEFAULT_INSTALL_DIR)
        if not any(os.path.normcase(d) == os.path.normcase(self.install_dir) for d in self.gta_dirs):
            self.gta_dirs.insert(0, self.install_dir)

        self.is_busy = False
        self._closing = False
        self.cancel_event: Optional[threading.Event] = None
        self._toggle_labels: list[tk.Label] = []

        self._setup_styles()
        self._build_ui()
        self._center_window(1040, 545)

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._refresh_profile_combo()
        self._refresh_install_state()
        self._validate_nick_live()
        self._sync_server_entry_state()

    def _apply_window_icon(self) -> None:
        ico_path = _get_resource_path("pictures", "app_icon.ico")
        png_path = _get_resource_path("pictures", "app_icon.png")
        if os.path.isfile(ico_path):
            try:
                self.root.iconbitmap(ico_path)
            except Exception:
                pass
        if os.path.isfile(png_path):
            try:
                self._icon_img = tk.PhotoImage(file=png_path)
                self.root.iconphoto(True, self._icon_img)
                return
            except Exception:
                pass
        self._icon_img = _create_fallback_icon()
        if self._icon_img is not None:
            self.root.iconphoto(True, self._icon_img)

    def _setup_styles(self) -> None:
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "Launcher.TCombobox",
            fieldbackground=BG_INPUT,
            background=BTN_SECONDARY,
            foreground=TEXT_PRIMARY,
            arrowcolor=TEXT_PRIMARY,
            bordercolor=BORDER_COLOR,
            lightcolor=BG_INPUT,
            darkcolor=BG_INPUT,
            selectbackground=BG_INPUT,
            selectforeground=TEXT_PRIMARY,
            padding=4,
        )
        style.map(
            "Launcher.TCombobox",
            fieldbackground=[("readonly", BG_INPUT)],
            foreground=[("readonly", TEXT_PRIMARY)],
            selectbackground=[("readonly", BG_INPUT)],
            selectforeground=[("readonly", TEXT_PRIMARY)],
        )

    def _center_window(self, width: int, height: int) -> None:
        self.root.update_idletasks()
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        x = max(0, (screen_w - width) // 2)
        y = max(0, (screen_h - height) // 2)
        self.root.geometry(f"{width}x{height}+{x}+{y}")

    def _bind_hover(self, widget: tk.Button, normal_bg: str, hover_bg: str) -> None:
        def on_enter(_event):
            if str(widget["state"]) != "disabled":
                widget.configure(bg=hover_bg)

        def on_leave(_event):
            widget.configure(bg=normal_bg)

        widget.bind("<Enter>", on_enter)
        widget.bind("<Leave>", on_leave)

    def _make_card(self, parent: tk.Widget, padx: int = 14, pady: int = 10) -> tk.Frame:
        return tk.Frame(
            parent,
            bg=BG_CARD,
            highlightbackground=BORDER_COLOR,
            highlightthickness=1,
            padx=padx,
            pady=pady,
        )

    def _make_pill(self, parent: tk.Widget, text: str, fg: str, bg: str) -> tk.Label:
        return tk.Label(
            parent,
            text=_rtl(text),
            font=(FONT_FAMILY, 8, "bold"),
            fg=fg,
            bg=bg,
            padx=8,
            pady=3,
        )

    def _make_rtl_radio(
        self,
        parent: tk.Widget,
        text: str,
        variable: tk.StringVar,
        value: str,
        command: Callable[[], None],
        side: Optional[str] = None,
        font_size: int = 9,
    ) -> tk.Radiobutton:
        """בונה כפתור רדיו עם עיגול בחירה בצד ימין וטקסט עברי מיושר לימין."""
        row = tk.Frame(parent, bg=BG_CARD)
        if side:
            row.pack(side=side, padx=(4, 0) if side == "right" else (0, 4))
        else:
            row.pack(fill="x", pady=2)
        rb = tk.Radiobutton(
            row,
            text="",
            variable=variable,
            value=value,
            bg=BG_CARD,
            activebackground=BG_CARD,
            selectcolor=BG_INPUT,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
            command=command,
        )
        rb.pack(side="right", padx=(4, 0))
        lbl = tk.Label(
            row,
            text=_rtl(text),
            font=(FONT_FAMILY, font_size),
            bg=BG_CARD,
            fg=TEXT_PRIMARY,
            anchor="e",
            justify="right",
            cursor="hand2",
        )
        lbl.pack(side="right", fill="x" if not side else "none", expand=not bool(side))

        def on_label_click(_event) -> None:
            if str(rb["state"]) != "disabled":
                variable.set(value)
                command()

        lbl.bind("<Button-1>", on_label_click)
        self._toggle_labels.append(lbl)
        return rb

    def _make_rtl_check(
        self,
        parent: tk.Widget,
        text: str,
        variable: tk.BooleanVar,
    ) -> tuple[tk.Checkbutton, tk.Label]:
        """בונה תיבת סימון בצד ימין עם טקסט עברי מיושר לימין."""
        row = tk.Frame(parent, bg=BG_CARD)
        row.pack(fill="x", pady=(0, 7))
        chk = tk.Checkbutton(
            row,
            text="",
            variable=variable,
            bg=BG_CARD,
            activebackground=BG_CARD,
            selectcolor=BG_INPUT,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        chk.pack(side="right", padx=(4, 0))
        lbl = tk.Label(
            row,
            text=_rtl(text),
            font=(FONT_FAMILY, 8),
            bg=BG_CARD,
            fg=TEXT_SECONDARY,
            anchor="e",
            justify="right",
            cursor="hand2",
        )
        lbl.pack(side="right", fill="x", expand=True)

        def on_label_click(_event) -> None:
            if str(chk["state"]) != "disabled":
                variable.set(not variable.get())

        lbl.bind("<Button-1>", on_label_click)
        self._toggle_labels.append(lbl)
        return chk, lbl

    def _build_ui(self) -> None:
        shell = tk.Frame(self.root, bg=BG_DARK)
        shell.pack(fill="both", expand=True)

        # --- פאנל שמאלי: גלריית התמונות מתיקיית pictures ---
        self.artwork_panel = ArtworkPanel(shell, width=290, height=545)
        self.artwork_panel.pack(side="left", fill="y")

        tk.Frame(shell, bg=BORDER_COLOR, width=1).pack(side="left", fill="y")

        # --- פאנל ימני: כותרת, הגדרות, הפעלה והתקדמות ---
        main_pane = tk.Frame(shell, bg=BG_DARK)
        main_pane.pack(side="right", fill="both", expand=True)

        # Header Banner
        header = tk.Frame(main_pane, bg=BG_HEADER, padx=18, pady=12)
        header.pack(fill="x")

        header_left = tk.Frame(header, bg=BG_HEADER)
        header_left.pack(side="left", fill="y")

        self.header_status_pill = self._make_pill(header_left, "● בודק מצב...", ACCENT, INFO_BG)
        self.header_status_pill.pack(anchor="w", pady=(2, 4))

        self.credits_btn = tk.Label(
            header_left,
            text=f"▶ YouTube: {config.CREDITS_NAME}",
            font=(FONT_FAMILY, 8, "bold"),
            fg=ERROR,
            bg=BG_HEADER,
            cursor="hand2",
        )
        self.credits_btn.pack(anchor="w")
        self.credits_btn.bind("<Button-1>", lambda _e: webbrowser.open(config.CREDITS_YOUTUBE_URL))
        self.credits_btn.bind("<Enter>", lambda _e: self.credits_btn.config(fg="#ffffff", font=(FONT_FAMILY, 8, "bold", "underline")))
        self.credits_btn.bind("<Leave>", lambda _e: self.credits_btn.config(fg=ERROR, font=(FONT_FAMILY, 8, "bold")))

        header_right = tk.Frame(header, bg=BG_HEADER)
        header_right.pack(side="right", fill="y")

        tk.Label(
            header_right,
            text=_rtl(config.SERVER_NAME),
            font=(FONT_FAMILY, 15, "bold"),
            bg=BG_HEADER,
            fg="#ffffff",
            justify="right",
        ).pack(anchor="e")

        tk.Label(
            header_right,
            text=_rtl("מתקין חכם ל-GTA:SA, מעבר חופשי בין תיקיות ותמיכה ב-SAMP Voice"),
            font=(FONT_FAMILY, 8),
            bg=BG_HEADER,
            fg=TEXT_MUTED,
            justify="right",
        ).pack(anchor="e", pady=(2, 0))

        tk.Frame(main_pane, bg=BORDER_COLOR, height=1).pack(fill="x")

        # תוכן ראשי דו-עמודתי
        body = tk.Frame(main_pane, bg=BG_DARK, padx=16, pady=12)
        body.pack(fill="both", expand=True)

        columns = tk.Frame(body, bg=BG_DARK)
        columns.pack(fill="both", expand=True)
        columns.grid_columnconfigure(0, weight=1, uniform="col")
        columns.grid_columnconfigure(1, weight=1, uniform="col")
        columns.grid_rowconfigure(0, weight=1)

        left_col = tk.Frame(columns, bg=BG_DARK)
        left_col.grid(row=0, column=0, sticky="nsew", padx=(0, 6))

        right_col = tk.Frame(columns, bg=BG_DARK)
        right_col.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        # === עמודה ימנית: פרופיל שחקן + מצב הפעלה ===
        nick_card = self._make_card(right_col)
        nick_card.pack(fill="x", pady=(0, 8))

        tk.Label(
            nick_card,
            text="פרופיל שחקן",
            font=(FONT_FAMILY, 10, "bold"),
            bg=BG_CARD,
            fg="#ffffff",
            anchor="e",
        ).pack(fill="x")

        tk.Label(
            nick_card,
            text="כינוי במשחק (באנגלית בלבד, ללא רווחים)",
            font=(FONT_FAMILY, 8),
            bg=BG_CARD,
            fg=TEXT_MUTED,
            anchor="e",
        ).pack(fill="x", pady=(1, 5))

        self.nick_var = tk.StringVar(value=core.get_saved_nickname())
        self.nick_entry = tk.Entry(
            nick_card,
            textvariable=self.nick_var,
            font=(FONT_FAMILY, 11, "bold"),
            justify="center",
            bg=BG_INPUT,
            fg="#ffffff",
            insertbackground="#ffffff",
            relief="flat",
            highlightthickness=1,
            highlightbackground=BORDER_COLOR,
            highlightcolor=ACCENT,
        )
        self.nick_entry.pack(fill="x", ipady=5)
        self.nick_entry.bind("<KeyRelease>", lambda _e: self._validate_nick_live())
        self.nick_entry.bind("<Return>", lambda _e: self._on_primary_click())

        self.nick_hint_label = tk.Label(
            nick_card,
            text="",
            font=(FONT_FAMILY, 8),
            bg=BG_CARD,
            fg=TEXT_MUTED,
            anchor="e",
        )
        self.nick_hint_label.pack(fill="x", pady=(4, 0))

        # כרטיס מצב הפעלה
        mode_card = self._make_card(right_col)
        mode_card.pack(fill="both", expand=True)

        tk.Label(
            mode_card,
            text="מצב הפעלה וחיבור",
            font=(FONT_FAMILY, 10, "bold"),
            bg=BG_CARD,
            fg="#ffffff",
            anchor="e",
        ).pack(fill="x", pady=(0, 5))

        self.launch_mode_var = tk.StringVar(value=core.get_saved_launch_mode("client"))

        self.radio_client = self._make_rtl_radio(
            mode_card,
            text="פתיחת דפדפן השרתים (בחירת כל שרת)",
            variable=self.launch_mode_var,
            value="client",
            command=self._on_mode_change,
        )

        self.radio_direct = self._make_rtl_radio(
            mode_card,
            text="חיבור ישיר לשרת (IP:Port)",
            variable=self.launch_mode_var,
            value="direct",
            command=self._on_mode_change,
        )

        default_addr = f"{config.SERVER_IP}:{config.SERVER_PORT}"
        self.server_var = tk.StringVar(value=core.get_saved_server_address(default_addr))
        self.server_entry = tk.Entry(
            mode_card,
            textvariable=self.server_var,
            font=(FONT_FAMILY, 10),
            justify="center",
            bg=BG_INPUT,
            fg="#ffffff",
            disabledbackground=BG_HEADER,
            disabledforeground=TEXT_MUTED,
            insertbackground="#ffffff",
            relief="flat",
            highlightthickness=1,
            highlightbackground=BORDER_COLOR,
            highlightcolor=ACCENT,
        )
        self.server_entry.pack(fill="x", ipady=4)

        tk.Label(
            mode_card,
            text="ניתן להחליף מצב ושרת בכל עת",
            font=(FONT_FAMILY, 8),
            bg=BG_CARD,
            fg=TEXT_MUTED,
            anchor="e",
        ).pack(fill="x", pady=(5, 0))

        # === עמודה שמאלית: תיקיות GTA + Voice ודרייברים ===
        dir_card = self._make_card(left_col)
        dir_card.pack(fill="x", pady=(0, 8))

        dir_top = tk.Frame(dir_card, bg=BG_CARD)
        dir_top.pack(fill="x")

        self.install_badge = self._make_pill(dir_top, "", TEXT_MUTED, BG_INPUT)
        self.install_badge.pack(side="left")

        tk.Label(
            dir_top,
            text=_rtl("גרסה ותיקיית GTA:SA"),
            font=(FONT_FAMILY, 10, "bold"),
            bg=BG_CARD,
            fg="#ffffff",
            justify="right",
        ).pack(side="right")

        initial_edition = "clean" if core.is_clean_edition_dir(self.install_dir) else core.get_saved_edition("modded")
        self.edition_var = tk.StringVar(value=initial_edition)
        edition_row = tk.Frame(dir_card, bg=BG_CARD)
        edition_row.pack(fill="x", pady=(5, 2))

        self.radio_edition_modded = self._make_rtl_radio(
            edition_row,
            text="משופרת + Voice",
            variable=self.edition_var,
            value="modded",
            command=self._on_edition_change,
            side="right",
            font_size=8,
        )
        self.radio_edition_clean = self._make_rtl_radio(
            edition_row,
            text="נקייה (ללא Voice)",
            variable=self.edition_var,
            value="clean",
            command=self._on_edition_change,
            side="left",
            font_size=8,
        )

        self.dir_combo_var = tk.StringVar(value=self.install_dir)
        self.dir_combo = ttk.Combobox(
            dir_card,
            textvariable=self.dir_combo_var,
            style="Launcher.TCombobox",
            state="readonly",
            font=(FONT_FAMILY, 9),
        )
        self.dir_combo.pack(fill="x", pady=(6, 7))
        self.dir_combo.bind("<<ComboboxSelected>>", self._on_profile_selected)

        dir_btns = tk.Frame(dir_card, bg=BG_CARD)
        dir_btns.pack(fill="x")

        self.add_dir_btn = tk.Button(
            dir_btns,
            text=_rtl("הוסף תיקייה"),
            font=(FONT_FAMILY, 8, "bold"),
            bg=BTN_SECONDARY,
            fg=TEXT_PRIMARY,
            activebackground=BTN_SECONDARY_HOVER,
            activeforeground=TEXT_PRIMARY,
            relief="flat",
            cursor="hand2",
            padx=9,
            pady=4,
            command=self._choose_directory,
        )
        self.add_dir_btn.pack(side="right")
        self._bind_hover(self.add_dir_btn, BTN_SECONDARY, BTN_SECONDARY_HOVER)

        self.open_dir_btn = tk.Button(
            dir_btns,
            text="פתח",
            font=(FONT_FAMILY, 8),
            bg=BTN_SECONDARY,
            fg=TEXT_PRIMARY,
            activebackground=BTN_SECONDARY_HOVER,
            activeforeground=TEXT_PRIMARY,
            relief="flat",
            cursor="hand2",
            padx=8,
            pady=4,
            command=self._open_install_dir,
        )
        self.open_dir_btn.pack(side="right", padx=(0, 5))
        self._bind_hover(self.open_dir_btn, BTN_SECONDARY, BTN_SECONDARY_HOVER)

        self.remove_dir_btn = tk.Button(
            dir_btns,
            text="הסר",
            font=(FONT_FAMILY, 8),
            bg=BTN_SECONDARY,
            fg=TEXT_PRIMARY,
            activebackground=BTN_SECONDARY_HOVER,
            activeforeground=TEXT_PRIMARY,
            relief="flat",
            cursor="hand2",
            padx=8,
            pady=4,
            command=self._remove_current_dir,
        )
        self.remove_dir_btn.pack(side="right", padx=(0, 5))
        self._bind_hover(self.remove_dir_btn, BTN_SECONDARY, BTN_SECONDARY_HOVER)

        self.disk_space_label = tk.Label(
            dir_btns,
            text="",
            font=(FONT_FAMILY, 8),
            bg=BG_CARD,
            fg=TEXT_MUTED,
        )
        self.disk_space_label.pack(side="left")

        # כרטיס תוספים ודרייברים
        extras_card = self._make_card(left_col)
        extras_card.pack(fill="both", expand=True)

        tk.Label(
            extras_card,
            text=_rtl("תוסף Voice ודרייברי מערכת"),
            font=(FONT_FAMILY, 10, "bold"),
            bg=BG_CARD,
            fg="#ffffff",
            anchor="e",
            justify="right",
        ).pack(fill="x", pady=(0, 5))

        badges_row = tk.Frame(extras_card, bg=BG_CARD)
        badges_row.pack(fill="x", pady=(0, 5))

        self.drivers_badge = self._make_pill(badges_row, "", TEXT_MUTED, BG_INPUT)
        self.drivers_badge.pack(side="left")

        self.voice_badge = self._make_pill(badges_row, "", TEXT_MUTED, BG_INPUT)
        self.voice_badge.pack(side="right")

        self.include_voice_var = tk.BooleanVar(value=True)
        self.include_voice_chk, self.include_voice_label = self._make_rtl_check(
            extras_card,
            text="כלול SAMP Voice אוטומטית בהתקנת משחק",
            variable=self.include_voice_var,
        )

        extras_btns = tk.Frame(extras_card, bg=BG_CARD)
        extras_btns.pack(fill="x")

        self.install_voice_btn = tk.Button(
            extras_btns,
            text=_rtl("התקן Voice"),
            font=(FONT_FAMILY, 8, "bold"),
            bg=BTN_SECONDARY,
            fg=TEXT_PRIMARY,
            activebackground=BTN_SECONDARY_HOVER,
            activeforeground=TEXT_PRIMARY,
            relief="flat",
            cursor="hand2",
            padx=7,
            pady=5,
            command=self._on_install_voice_click,
        )
        self.install_voice_btn.pack(side="right", fill="x", expand=True, padx=(4, 0))
        self._bind_hover(self.install_voice_btn, BTN_SECONDARY, BTN_SECONDARY_HOVER)

        self.remove_voice_btn = tk.Button(
            extras_btns,
            text=_rtl("הסר Voice"),
            font=(FONT_FAMILY, 8, "bold"),
            bg=BTN_SECONDARY,
            fg=ERROR,
            activebackground=BTN_SECONDARY_HOVER,
            activeforeground=ERROR,
            relief="flat",
            cursor="hand2",
            padx=7,
            pady=5,
            command=self._on_remove_voice_click,
        )
        self.remove_voice_btn.pack(side="right", fill="x", expand=True, padx=(4, 0))
        self._bind_hover(self.remove_voice_btn, BTN_SECONDARY, BTN_SECONDARY_HOVER)

        self.install_drivers_btn = tk.Button(
            extras_btns,
            text="התקן דרייברים",
            font=(FONT_FAMILY, 8, "bold"),
            bg=BTN_SECONDARY,
            fg=TEXT_PRIMARY,
            activebackground=BTN_SECONDARY_HOVER,
            activeforeground=TEXT_PRIMARY,
            relief="flat",
            cursor="hand2",
            padx=7,
            pady=5,
            command=self._on_install_drivers_click,
        )
        self.install_drivers_btn.pack(side="left", fill="x", expand=True)
        self._bind_hover(self.install_drivers_btn, BTN_SECONDARY, BTN_SECONDARY_HOVER)

        # === אזור תחתון: פס התקדמות + כפתור הפעלה ===
        bottom_card = self._make_card(body, padx=14, pady=10)
        bottom_card.pack(fill="x", pady=(8, 0))

        status_row = tk.Frame(bottom_card, bg=BG_CARD)
        status_row.pack(fill="x")

        self.detail_label = tk.Label(
            status_row,
            text="",
            font=(FONT_FAMILY, 8),
            bg=BG_CARD,
            fg=TEXT_MUTED,
        )
        self.detail_label.pack(side="left")

        self.status_label = tk.Label(
            status_row,
            text="מוכן להפעלה",
            font=(FONT_FAMILY, 10, "bold"),
            bg=BG_CARD,
            fg=SUCCESS,
        )
        self.status_label.pack(side="right")

        self.progress = SmoothProgressBar(bottom_card, height=10)
        self.progress.pack(fill="x", pady=(7, 9))

        actions_row = tk.Frame(bottom_card, bg=BG_CARD)
        actions_row.pack(fill="x")

        self.play_btn = tk.Button(
            actions_row,
            text="התקן והיכנס למשחק",
            font=(FONT_FAMILY, 11, "bold"),
            bg=ACCENT,
            fg=ACCENT_TEXT,
            activebackground=ACCENT_HOVER,
            activeforeground=ACCENT_TEXT,
            relief="flat",
            cursor="hand2",
            pady=8,
            command=self._on_primary_click,
        )
        self.play_btn.pack(side="right", fill="x", expand=True)
        self._bind_hover(self.play_btn, ACCENT, ACCENT_HOVER)

        self.cancel_btn = tk.Button(
            actions_row,
            text="ביטול",
            font=(FONT_FAMILY, 10, "bold"),
            bg=BTN_DANGER,
            fg=ACCENT_TEXT,
            activebackground=BTN_DANGER_HOVER,
            activeforeground=ACCENT_TEXT,
            relief="flat",
            cursor="hand2",
            padx=16,
            pady=8,
            command=self._cancel_operation,
        )
        self._bind_hover(self.cancel_btn, BTN_DANGER, BTN_DANGER_HOVER)

        self.repair_btn = tk.Button(
            actions_row,
            text="תיקון / התקנה מחדש",
            font=(FONT_FAMILY, 8, "bold"),
            bg=BTN_SECONDARY,
            fg=TEXT_SECONDARY,
            activebackground=BTN_SECONDARY_HOVER,
            activeforeground=TEXT_PRIMARY,
            relief="flat",
            cursor="hand2",
            padx=10,
            pady=8,
            command=self._confirm_repair,
        )
        self._bind_hover(self.repair_btn, BTN_SECONDARY, BTN_SECONDARY_HOVER)

    # --- פעולות ממשק ---

    def _sync_server_entry_state(self) -> None:
        mode = self.launch_mode_var.get()
        self.server_entry.config(state="normal" if mode == "direct" else "disabled")

    def _on_mode_change(self) -> None:
        if self.is_busy:
            return
        self._sync_server_entry_state()
        try:
            core.save_launch_mode(self.launch_mode_var.get())
        except OSError:
            pass

    def _refresh_profile_combo(self) -> None:
        self.dir_combo["values"] = self.gta_dirs
        self.dir_combo_var.set(self.install_dir)
        can_remove = len(self.gta_dirs) > 1
        self.remove_dir_btn.config(state="normal" if (can_remove and not self.is_busy) else "disabled")

    def _is_clean_mode(self) -> bool:
        return (self.edition_var.get() == "clean") or core.is_clean_edition_dir(self.install_dir)

    def _on_edition_change(self) -> None:
        if self.is_busy:
            return
        edition = self.edition_var.get()
        try:
            core.save_edition(edition)
        except OSError:
            pass

        if edition == "clean" and os.path.normcase(self.install_dir) == os.path.normcase(os.path.normpath(config.DEFAULT_INSTALL_DIR)):
            self.install_dir = os.path.normpath(config.CLEAN_INSTALL_DIR)
        elif edition == "modded" and os.path.normcase(self.install_dir) == os.path.normcase(os.path.normpath(config.CLEAN_INSTALL_DIR)):
            self.install_dir = os.path.normpath(config.DEFAULT_INSTALL_DIR)

        try:
            core.save_install_dir(self.install_dir)
        except OSError:
            pass
        self._refresh_profile_combo()
        self._refresh_install_state()

    def _on_profile_selected(self, _event=None) -> None:
        if self.is_busy:
            self.dir_combo_var.set(self.install_dir)
            return
        chosen = self.dir_combo_var.get().strip()
        if not chosen:
            return
        self.install_dir = os.path.normpath(chosen)
        if core.is_clean_edition_dir(self.install_dir):
            self.edition_var.set("clean")
        elif os.path.normcase(self.install_dir) == os.path.normcase(os.path.normpath(config.DEFAULT_INSTALL_DIR)):
            self.edition_var.set("modded")
        try:
            core.save_install_dir(self.install_dir)
            core.save_edition(self.edition_var.get())
        except OSError:
            pass
        self._refresh_profile_combo()
        self._refresh_install_state()

    def _remove_current_dir(self) -> None:
        if self.is_busy or len(self.gta_dirs) <= 1:
            return
        self.gta_dirs = core.remove_gta_dir(self.install_dir, config.DEFAULT_INSTALL_DIR)
        self.install_dir = self.gta_dirs[0]
        try:
            core.save_install_dir(self.install_dir)
        except OSError:
            pass
        self._refresh_profile_combo()
        self._refresh_install_state()

    def _validate_nick_live(self) -> bool:
        ok, msg = core.validate_nickname(self.nick_var.get())
        if not self.nick_var.get().strip():
            self.nick_hint_label.config(
                text=_rtl("בחר כינוי בן 3-20 תווים באנגלית (לדוגמה: Israel_Player)"),
                fg=TEXT_MUTED,
            )
        elif ok:
            self.nick_hint_label.config(text=_rtl("✓ כינוי תקין"), fg=SUCCESS)
        else:
            self.nick_hint_label.config(text=_rtl(f"✗ {msg}"), fg=ERROR)
        return ok

    def _validate_inputs(self) -> Optional[tuple[str, Optional[str]]]:
        ok, err_msg = core.validate_nickname(self.nick_var.get())
        if not ok:
            messagebox.showerror("כינוי לא תקין", err_msg)
            self.nick_entry.focus_set()
            return None

        nick = self.nick_var.get().strip()
        if self.launch_mode_var.get() == "direct":
            ok_srv, srv_msg = core.validate_server_address(self.server_var.get())
            if not ok_srv:
                messagebox.showerror("כתובת שרת לא תקינה", srv_msg)
                self.server_entry.focus_set()
                return None
            return nick, srv_msg
        return nick, None

    def _choose_directory(self) -> None:
        if self.is_busy:
            return
        initial = self.install_dir if os.path.exists(self.install_dir) else os.path.dirname(self.install_dir)
        if not os.path.exists(initial):
            initial = "C:\\"
        selected = filedialog.askdirectory(
            title="בחר תיקיית GTA קיימת או תיקייה להתקנה חדשה",
            initialdir=initial,
        )
        if not selected:
            return

        selected_norm = os.path.normpath(selected)
        if (
            not core.is_gta_present(selected_norm)
            and not core.is_game_installed(selected_norm)
            and os.path.basename(selected_norm).lower() != config.APP_FOLDER_NAME.lower()
        ):
            selected_norm = os.path.join(selected_norm, config.APP_FOLDER_NAME)

        self.install_dir = selected_norm
        self.gta_dirs = core.add_gta_dir(self.install_dir)
        try:
            core.save_install_dir(self.install_dir)
        except OSError:
            pass
        self._refresh_profile_combo()
        self._refresh_install_state()

    def _open_install_dir(self) -> None:
        if os.path.exists(self.install_dir):
            try:
                os.startfile(self.install_dir)  # type: ignore[attr-defined]
            except Exception as err:
                messagebox.showerror("שגיאה", f"לא ניתן לפתוח את התיקייה:\n{err}")

    def _refresh_install_state(self) -> None:
        try:
            free_bytes = core.get_free_space_bytes(self.install_dir)
            self.disk_space_label.config(text=_rtl(f"פנוי: {core.format_bytes(free_bytes)}"))
        except Exception:
            self.disk_space_label.config(text="")

        self.open_dir_btn.config(state="normal" if (os.path.exists(self.install_dir) and not self.is_busy) else "disabled")

        installed = core.is_game_installed(self.install_dir)
        gta_only = core.is_gta_present(self.install_dir) and not installed
        partial = core.has_partial_download(self.install_dir)
        is_clean = self._is_clean_mode()
        voice_ok = core.is_voice_installed(self.install_dir)
        has_voice_files = core.has_any_voice_files(self.install_dir)
        drivers = core.check_system_drivers()

        self.remove_voice_btn.config(state="normal" if (has_voice_files and not self.is_busy) else "disabled")

        if is_clean:
            self.include_voice_var.set(False)
            self.include_voice_chk.config(state="disabled")
            self.include_voice_label.config(fg=TEXT_MUTED)
            self.install_voice_btn.config(state="disabled")
            self.voice_badge.config(text=_rtl("● Voice לא נתמך בגרסה נקייה"), fg=TEXT_MUTED, bg=BG_INPUT)
        else:
            self.include_voice_chk.config(state="disabled" if self.is_busy else "normal")
            self.include_voice_label.config(fg=TEXT_MUTED if self.is_busy else TEXT_SECONDARY)
            self.install_voice_btn.config(state="disabled" if self.is_busy else "normal")
            if voice_ok:
                self.voice_badge.config(text=_rtl("● Voice מותקן"), fg=SUCCESS, bg=SUCCESS_BG)
            else:
                self.voice_badge.config(text=_rtl("● Voice חסר"), fg=WARNING, bg=WARNING_BG)

        if drivers["all_ok"]:
            self.drivers_badge.config(text=_rtl("● דרייברים תקינים"), fg=SUCCESS, bg=SUCCESS_BG)
        else:
            missing = []
            if not drivers["vc_ok"]:
                missing.append("VC++")
            if not drivers["dx_ok"]:
                missing.append("DX9")
            self.drivers_badge.config(text=_rtl(f"● חסר: {'/'.join(missing)}"), fg=WARNING, bg=WARNING_BG)

        if installed:
            self.install_badge.config(text=_rtl("● מוכן"), fg=SUCCESS, bg=SUCCESS_BG)
            self.header_status_pill.config(text=_rtl("● המשחק מותקן ומוכן"), fg=SUCCESS, bg=SUCCESS_BG)
            self.play_btn.config(text=_rtl("היכנס למשחק"), bg=SUCCESS, activebackground="#94d88e")
            self._bind_hover(self.play_btn, SUCCESS, "#94d88e")
            self.repair_btn.pack(side="left", padx=(0, 8))
            if not self.is_busy:
                self._set_status("המשחק מוכן להפעלה", "לחץ 'היכנס למשחק' או בחר תיקייה אחרת", SUCCESS, 0)
        elif gta_only:
            self.install_badge.config(text=_rtl("● חסר samp.exe"), fg=WARNING, bg=WARNING_BG)
            self.header_status_pill.config(text=_rtl("● נמצא GTA ללא SA-MP"), fg=WARNING, bg=WARNING_BG)
            self.play_btn.config(text=_rtl("התקן את החבילה המלאה לתיקייה"), bg=ACCENT, activebackground=ACCENT_HOVER)
            self._bind_hover(self.play_btn, ACCENT, ACCENT_HOVER)
            self.repair_btn.pack_forget()
            if not self.is_busy:
                self._set_status("תיקיית GTA ללא SA-MP", "השלם התקנה או בחר תיקייה אחרת למעלה", WARNING, 0)
        elif partial:
            self.install_badge.config(text=_rtl("● חלקי"), fg=WARNING, bg=WARNING_BG)
            self.header_status_pill.config(text=_rtl("● התקנה חלקית"), fg=WARNING, bg=WARNING_BG)
            self.play_btn.config(text=_rtl("המשך התקנה והיכנס למשחק"), bg=ACCENT, activebackground=ACCENT_HOVER)
            self._bind_hover(self.play_btn, ACCENT, ACCENT_HOVER)
            self.repair_btn.pack(side="left", padx=(0, 8))
            if not self.is_busy:
                self._set_status("נמצאה הורדה חלקית", "לחץ כדי להמשיך מאיפה שעצר", WARNING, 0)
        else:
            req_gb = config.CLEAN_MIN_FREE_SPACE_GB if is_clean else config.MIN_FREE_SPACE_GB
            btn_lbl = "התקן גרסה נקייה והיכנס" if is_clean else "התקן גרסה משופרת והיכנס"
            self.install_badge.config(text=_rtl("● לא מותקן"), fg=TEXT_MUTED, bg=BG_INPUT)
            self.header_status_pill.config(text=_rtl("● ממתין להתקנה"), fg=ACCENT, bg=INFO_BG)
            self.play_btn.config(text=_rtl(btn_lbl), bg=ACCENT, activebackground=ACCENT_HOVER)
            self._bind_hover(self.play_btn, ACCENT, ACCENT_HOVER)
            self.repair_btn.pack_forget()
            if not self.is_busy:
                self._set_status("מוכן להתקנה", f"דרוש לפחות {req_gb} GB פנויים בכונן", TEXT_PRIMARY, 0)

    def _confirm_repair(self) -> None:
        if self.is_busy:
            return
        if not self._validate_inputs():
            return

        answer = messagebox.askyesno(
            "תיקון והתקנה מחדש",
            f"פעולה זו תוריד ותחלץ מחדש את קבצי המשחק לתיקייה:\n{self.install_dir}\nלהמשיך?",
        )
        if answer:
            self._start_install_worker(force_reinstall=True)

    def _on_primary_click(self) -> None:
        if self.is_busy:
            return
        validated = self._validate_inputs()
        if not validated:
            return

        nick, _ = validated
        if core.is_game_installed(self.install_dir):
            self._launch_now(nick)
        else:
            self._start_install_worker(force_reinstall=False)

    def _on_install_voice_click(self) -> None:
        if self.is_busy:
            return
        if self._is_clean_mode():
            messagebox.showwarning(
                "לא נתמך בגרסה נקייה",
                "לא ניתן להתקין SAMP Voice על הגרסה הנקייה כי התוסף יקרוס.\nבחר בגרסה המשופרת כדי להשתמש ב-Voice.",
            )
            return
        if not core.is_gta_present(self.install_dir):
            messagebox.showwarning(
                "לא נמצא GTA",
                "בתיקייה שנבחרה לא נמצא gta_sa.exe.\nהתקן קודם את המשחק או בחר את תיקיית ה-GTA האישית שלך.",
            )
            return
        self._start_generic_worker(
            title="מתקין SAMP Voice...",
            detail="מתחבר להורדת תוסף ה-Voice...",
            task=lambda on_stage, on_dl, on_ex, ce: core.install_voice_pack(
                install_dir=self.install_dir,
                on_stage=on_stage,
                on_download_progress=on_dl,
                on_extract_progress=on_ex,
                cancel_event=ce,
            ),
            success_title="SAMP Voice הותקן בהצלחה",
            success_detail="התוסף מוכן בתיקיית המשחק שנבחרה",
        )

    def _on_remove_voice_click(self) -> None:
        if self.is_busy:
            return
        if not core.has_any_voice_files(self.install_dir):
            messagebox.showinfo("SAMP Voice", "לא נמצאו קבצי Voice בתיקייה שנבחרה.")
            return
        answer = messagebox.askyesno(
            "הסרת SAMP Voice",
            f"פעולה זו תמחק את קבצי SAMP Voice ({', '.join(core.VOICE_PLUGIN_FILES)}) מתיקיית המשחק:\n{self.install_dir}\n\nלהמשיך?",
        )
        if not answer:
            return
        try:
            removed = core.uninstall_voice_pack(self.install_dir)
            self._refresh_install_state()
            self._set_status(
                "SAMP Voice הוסר בהצלחה",
                f"נמחקו {len(removed)} קבצים מתיקיית המשחק",
                SUCCESS,
                0,
            )
        except Exception as err:
            messagebox.showerror("שגיאה בהסרת Voice", str(err))
            self._refresh_install_state()

    def _on_install_drivers_click(self) -> None:
        if self.is_busy:
            return
        self._start_generic_worker(
            title="מכין התקנת דרייברים...",
            detail="מאמת קבצי Visual C++ ו-DirectX...",
            task=lambda on_stage, on_dl, on_ex, ce: core.install_drivers(
                on_stage=on_stage,
                on_download_progress=on_dl,
                on_extract_progress=on_ex,
                cancel_event=ce,
            ),
            success_title="התקנת הדרייברים הסתיימה",
            success_detail="רכיבי המערכת עודכנו",
        )

    def _launch_now(self, nick: str) -> None:
        try:
            mode = self.launch_mode_var.get()
            target_server = self.server_var.get().strip() if mode == "direct" else None
            if target_server:
                ok_srv, formatted = core.validate_server_address(target_server)
                if not ok_srv:
                    raise core.LauncherError(formatted)
                self._set_status("מפעיל את המשחק...", f"מתחבר ל-{formatted}", SUCCESS, 100)
                core.launch_game(self.install_dir, nick, server_address=formatted)
            else:
                self._set_status("פותח את SA-MP...", "בחר כל שרת מתוך רשימת השרתים", SUCCESS, 100)
                core.launch_game(self.install_dir, nick, server_address=None)
            self.root.after(1800, self._on_close)
        except Exception as err:
            messagebox.showerror("שגיאה בהפעלת המשחק", str(err))
            self._refresh_install_state()

    def _set_busy(self, busy: bool) -> None:
        self.is_busy = busy
        state = "disabled" if busy else "normal"
        for btn in (
            self.play_btn,
            self.nick_entry,
            self.add_dir_btn,
            self.repair_btn,
            self.radio_client,
            self.radio_direct,
            self.radio_edition_modded,
            self.radio_edition_clean,
            self.include_voice_chk,
            self.install_voice_btn,
            self.remove_voice_btn,
            self.install_drivers_btn,
        ):
            btn.config(state=state)
        self.dir_combo.config(state="disabled" if busy else "readonly")
        for lbl in self._toggle_labels:
            lbl.config(fg=TEXT_MUTED if busy else TEXT_PRIMARY)

        if busy:
            self.header_status_pill.config(text=_rtl("● פעולה בתהליך..."), fg=ACCENT, bg=INFO_BG)
            self.server_entry.config(state="disabled")
            self.open_dir_btn.config(state="disabled")
            self.remove_dir_btn.config(state="disabled")
            self.repair_btn.pack_forget()
            self.cancel_btn.pack(side="left", padx=(0, 8))
            self.cancel_btn.config(state="normal", text="ביטול")
        else:
            self._sync_server_entry_state()
            self._refresh_profile_combo()
            self.cancel_btn.pack_forget()

    def _cancel_operation(self) -> None:
        if self.cancel_event is not None and not self.cancel_event.is_set():
            self.cancel_event.set()
            self.cancel_btn.config(state="disabled", text="מבטל...")
            self._set_status("מבטל את הפעולה...", "עוצר בצורה מסודרת...", WARNING, None)

    def _safe_ui(self, fn: Callable[[], None]) -> None:
        if not self._closing:
            try:
                fn()
            except tk.TclError:
                pass

    def _set_status(self, title: str, detail: str, color: str, progress_val: Optional[float]) -> None:
        self.status_label.config(text=_rtl(title), fg=color, justify="right")
        self.detail_label.config(text=_rtl(detail), justify="right")
        if progress_val is None:
            return
        if progress_val < 0:
            self.progress.start_indeterminate()
        else:
            self.progress.set_value(progress_val)

    def _make_callbacks(self):
        stage_labels = {
            "downloading": ("מוריד את קבצי המשחק...", "מתחבר לשרת ההורדות...", 0),
            "verifying": ("מאמת תקינות קבצים...", "בודק חתימת SHA-256...", -1),
            "extracting": ("מחלץ ומתקין קבצים...", "אנא המתן...", 0),
            "voice_downloading": ("מוריד את SAMP Voice...", "מתחבר לשרת ההורדות...", 0),
            "voice_verifying": ("מאמת תוסף Voice...", "בודק חתימת SHA-256...", -1),
            "voice_extracting": ("מתקין את SAMP Voice...", "מחלץ קבצים לתיקיית המשחק...", 0),
            "drivers_downloading": ("מוריד דרייברים (VC++ / DirectX)...", "מתחבר לשרת ההורדות...", 0),
            "drivers_verifying": ("מאמת חבילת דרייברים...", "בודק חתימת SHA-256...", -1),
            "drivers_extracting": ("מחלץ מתקיני דרייברים...", "אנא המתן...", 0),
            "drivers_running": ("מפעיל התקנת VC++ ו-DirectX...", "אשר חלונות התקנה אם יופיעו...", -1),
        }

        def on_stage(stage: str) -> None:
            title, detail, val = stage_labels.get(stage, ("עובד...", "", -1))
            self.root.after(0, lambda t=title, d=detail, v=val: self._safe_ui(
                lambda: self._set_status(t, d, ACCENT, v)
            ))

        def on_dl_progress(downloaded: int, total: int, speed_bps: float, eta_sec: Optional[float]) -> None:
            speed_str = f"{core.format_bytes(speed_bps)}/s"
            if total > 0:
                pct = min((downloaded / total) * 100.0, 100.0)
                detail = (
                    f"{core.format_bytes(downloaded)} / {core.format_bytes(total)}  •  "
                    f"{speed_str}  •  נותר {core.format_eta(eta_sec)}"
                )
                title = f"מוריד קבצים... {pct:.0f}%"
                self.root.after(0, lambda t=title, d=detail, p=pct: self._safe_ui(
                    lambda: self._set_status(t, d, ACCENT, p)
                ))
            else:
                detail = f"ירדו {core.format_bytes(downloaded)}  •  {speed_str}"
                self.root.after(0, lambda d=detail: self._safe_ui(
                    lambda: self._set_status("מוריד קבצים...", d, ACCENT, -1)
                ))

        def on_extract_progress(extracted: int, total: int) -> None:
            if total > 0:
                pct = min((extracted / total) * 100.0, 100.0)
                title = f"מחלץ קבצים... {pct:.0f}%"
                detail = f"{core.format_bytes(extracted)} / {core.format_bytes(total)}"
                self.root.after(0, lambda t=title, d=detail, p=pct: self._safe_ui(
                    lambda: self._set_status(t, d, ACCENT, p)
                ))

        return on_stage, on_dl_progress, on_extract_progress

    def _start_install_worker(self, force_reinstall: bool) -> None:
        nick = self.nick_var.get().strip()
        edition = self.edition_var.get()
        include_voice = False if self._is_clean_mode() else self.include_voice_var.get()
        try:
            core.save_nickname(nick)
        except OSError:
            pass
        self.cancel_event = threading.Event()
        self._set_busy(True)
        self._set_status("מתחיל התקנה...", "בודק מקום פנוי ומתחבר לשרת ההורדות...", ACCENT, -1)

        def run():
            on_stage, on_dl, on_ex = self._make_callbacks()
            try:
                core.install_game(
                    install_dir=self.install_dir,
                    edition=edition,
                    install_voice=include_voice,
                    on_stage=on_stage,
                    on_download_progress=on_dl,
                    on_extract_progress=on_ex,
                    cancel_event=self.cancel_event,
                    force_reinstall=force_reinstall,
                )
                self.root.after(0, lambda: self._safe_ui(lambda: self._on_install_success(nick)))
            except core.DownloadCancelled:
                self.root.after(0, lambda: self._safe_ui(self._on_cancelled))
            except Exception as err:
                msg = str(err)
                self.root.after(0, lambda m=msg: self._safe_ui(lambda: self._on_error(m)))

        threading.Thread(target=run, daemon=True).start()

    def _start_generic_worker(
        self,
        title: str,
        detail: str,
        task: Callable,
        success_title: str,
        success_detail: str,
    ) -> None:
        self.cancel_event = threading.Event()
        self._set_busy(True)
        self._set_status(title, detail, ACCENT, -1)

        def run():
            on_stage, on_dl, on_ex = self._make_callbacks()
            try:
                task(on_stage, on_dl, on_ex, self.cancel_event)
                self.root.after(0, lambda: self._safe_ui(
                    lambda: self._on_generic_success(success_title, success_detail)
                ))
            except core.DownloadCancelled:
                self.root.after(0, lambda: self._safe_ui(self._on_cancelled))
            except Exception as err:
                msg = str(err)
                self.root.after(0, lambda m=msg: self._safe_ui(lambda: self._on_error(m)))

        threading.Thread(target=run, daemon=True).start()

    def _on_install_success(self, nick: str) -> None:
        self._set_busy(False)
        self._refresh_install_state()
        self._launch_now(nick)

    def _on_generic_success(self, title: str, detail: str) -> None:
        self._set_busy(False)
        self._refresh_install_state()
        self._set_status(title, detail, SUCCESS, 100)

    def _on_cancelled(self) -> None:
        self._set_busy(False)
        self._refresh_install_state()
        self._set_status("הפעולה בוטלה", "הורדה חלקית נשמרה כדי שתוכל להמשיך מאותה נקודה", WARNING, 0)

    def _on_error(self, message: str) -> None:
        self._set_busy(False)
        self._refresh_install_state()
        self._set_status("הפעולה נכשלה", "בדוק את הפרטים ונסה שוב", ERROR, 0)
        messagebox.showerror("שגיאה", message)

    def _on_close(self) -> None:
        if self.is_busy:
            if not messagebox.askyesno("יציאה", "התקנה פעילה מתבצעת כרגע. לעצור ולצאת?"):
                return
            if self.cancel_event is not None:
                self.cancel_event.set()
        self._closing = True
        self.artwork_panel.stop_auto()
        self.progress.stop_indeterminate()
        self.root.destroy()


def main() -> None:
    _enable_dpi_awareness()
    root = tk.Tk()
    SampLauncherApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
