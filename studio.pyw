#!/usr/bin/env python3
"""AORUS LCD Studio — Editor visual 320x170 + Subida directa por NVAPI (sin navegador ni software Gigabyte)."""

from __future__ import annotations

import json
import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, ttk

from PIL import Image, ImageDraw, ImageTk

from lcd_backend import (
    LCD_H,
    LCD_W,
    AorusLcdController,
    SourceMedia,
    build_gif_payload,
    build_image_payload,
    export_media,
    load_media_frames,
    render_frame_to_lcd,
    subsample_frames,
)

APP_DIR = (
    os.path.dirname(os.path.abspath(sys.executable))
    if getattr(sys, "frozen", False)
    else os.path.dirname(os.path.abspath(__file__))
)
SETTINGS_FILE = os.path.join(APP_DIR, "settings.json")

BG = "#12181B"
PANEL = "#1A2226"
PANEL_2 = "#202A2F"
BORDER = "#2B383E"
TEXT = "#EDF1F0"
MUTED = "#7C8C89"
GREEN = "#7CFFB2"
GREEN_DARK = "#0E1614"
AMBER = "#FFB454"
DANGER = "#FF6B6B"

STAGE_MAX_W = 420
STAGE_MAX_H = 215


def _hex_to_rgb(hex_str: str) -> tuple[int, int, int]:
    h = hex_str.lstrip("#")
    if len(h) != 6:
        return (0, 0, 0)
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"


def _fmt_bytes(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / (1024 * 1024):.2f} MB"


class AorusLcdStudioApp:
    def __init__(self, root: tk.Tk, initial_file: str | None = None) -> None:
        self.root = root
        self.root.title("AORUS LCD Studio · 320×170")
        self.root.configure(bg=BG)
        self.root.resizable(False, False)

        self.ui_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self.settings = self._load_settings()

        self.busy = False
        self.picking_color = False
        self._updating_controls = False

        self.media: SourceMedia | None = None
        self.stage_w = STAGE_MAX_W
        self.stage_h = STAGE_MAX_H
        self.stage_scale = 1.0
        self.source_photo: ImageTk.PhotoImage | None = None

        # Crop box in source pixel coordinates
        self.crop_x = 0.0
        self.crop_y = 0.0
        self.crop_w = float(LCD_W)
        self.crop_h = float(LCD_H)
        self.drag_start: tuple[int, int, float, float] | None = None

        # Processed output state
        self.processed_frames: list[Image.Image] = []
        self.processed_delays: list[int] = []
        self.preview_photos: list[ImageTk.PhotoImage] = []
        self.preview_idx = 0
        self.preview_after_id: str | None = None
        self.reprocess_timer: str | None = None
        self.reprocess_gen = 0

        # Tk Variables
        self.fit_var = tk.StringVar(value=self.settings.get("fit", "cover"))
        self.zoom_var = tk.DoubleVar(value=1.0)
        self.chroma_enabled_var = tk.BooleanVar(value=False)
        self.chroma_color: tuple[int, int, int] = (0, 255, 0)
        self.tolerance_var = tk.IntVar(value=25)
        self.bg_color: tuple[int, int, int] = _hex_to_rgb(self.settings.get("bg_color", "#000000"))
        self.speed_var = tk.DoubleVar(value=1.0)
        self.frame_start_var = tk.IntVar(value=0)
        self.frame_end_var = tk.IntVar(value=0)
        self.max_frames_var = tk.IntVar(value=int(self.settings.get("max_frames", 120)))
        self.save_flash_var = tk.BooleanVar(value=True)

        self._configure_styles()
        self._build_ui()
        self._poll_queue()

        if initial_file and os.path.isfile(initial_file):
            self.load_file(initial_file)

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ------------------------------------------------------------------ config
    def _load_settings(self) -> dict:
        try:
            if os.path.isfile(SETTINGS_FILE):
                with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
        except Exception:
            pass
        return {}

    def _save_settings(self) -> None:
        try:
            data = {
                "last_dir": self.settings.get("last_dir", os.path.expanduser("~")),
                "fit": self.fit_var.get(),
                "bg_color": _rgb_to_hex(self.bg_color),
                "max_frames": self.max_frames_var.get(),
                "restore_mode": self.settings.get("restore_mode", 6),
            }
            with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass

    def _configure_styles(self) -> None:
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "Studio.Horizontal.TProgressbar",
            troughcolor=PANEL_2,
            bordercolor=BORDER,
            background=GREEN,
            lightcolor=GREEN,
            darkcolor=GREEN,
            thickness=10,
        )

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        wrap = tk.Frame(self.root, bg=BG, padx=16, pady=10)
        wrap.pack(fill="both", expand=True)

        # Header
        hdr = tk.Frame(wrap, bg=BG)
        hdr.pack(fill="x", pady=(0, 8))

        title_box = tk.Frame(hdr, bg=BG)
        title_box.pack(side="left")
        tk.Label(
            title_box,
            text="AORUS LCD EDGE VIEW · 320×170 · SOLO NVAPI (100 KHZ)",
            font=("Consolas", 9, "bold"),
            fg=GREEN,
            bg=BG,
        ).pack(anchor="w")
        tk.Label(
            title_box,
            text="AORUS LCD Studio",
            font=("Segoe UI", 17, "bold"),
            fg=TEXT,
            bg=BG,
        ).pack(anchor="w")

        hw_btns = tk.Frame(hdr, bg=BG)
        hw_btns.pack(side="right", anchor="s")
        self.hw_buttons: list[tk.Button] = []
        for label, cmd in [
            ("Estado LCD", self._check_status),
            ("Prender", lambda: self._quick_action("on")),
            ("Apagar", lambda: self._quick_action("off")),
        ]:
            b = tk.Button(
                hw_btns,
                text=label,
                font=("Segoe UI", 9, "bold"),
                fg=TEXT,
                bg=PANEL_2,
                activebackground="#2b383e",
                activeforeground=TEXT,
                relief="flat",
                cursor="hand2",
                padx=10,
                pady=5,
                command=cmd,
            )
            b.pack(side="left", padx=(6, 0))
            self.hw_buttons.append(b)

        # Main 2-column grid
        grid = tk.Frame(wrap, bg=BG)
        grid.pack(fill="x")

        # LEFT COLUMN: Source stage + crop + zoom + file picker
        left_card = tk.Frame(
            grid, bg=PANEL, highlightbackground=BORDER, highlightthickness=1, padx=14, pady=12
        )
        left_card.pack(side="left", fill="both", expand=True, padx=(0, 12))

        top_left = tk.Frame(left_card, bg=PANEL)
        top_left.pack(fill="x", pady=(0, 8))
        tk.Label(
            top_left,
            text="ENCUADRE",
            font=("Consolas", 9, "bold"),
            fg=MUTED,
            bg=PANEL,
        ).pack(side="left")
        self.fit_label = tk.Label(
            top_left,
            text="Recortar",
            font=("Consolas", 9, "bold"),
            fg=GREEN,
            bg=PANEL,
        )
        self.fit_label.pack(side="right")

        # Segmented fit control
        seg = tk.Frame(left_card, bg=PANEL_2, highlightbackground=BORDER, highlightthickness=1, padx=3, pady=3)
        seg.pack(fill="x", pady=(0, 10))
        self.fit_buttons: dict[str, tk.Button] = {}
        for mode, label in [("cover", "Recortar"), ("contain", "Ajustar"), ("stretch", "Estirar")]:
            b = tk.Button(
                seg,
                text=label,
                font=("Segoe UI", 9, "bold"),
                relief="flat",
                cursor="hand2",
                pady=4,
                command=lambda m=mode: self._set_fit_mode(m),
            )
            b.pack(side="left", fill="x", expand=True, padx=1)
            self.fit_buttons[mode] = b
        self._refresh_fit_buttons()

        # Stage canvas
        stage_wrap = tk.Frame(left_card, bg="#171f22", width=STAGE_MAX_W, height=STAGE_MAX_H)
        stage_wrap.pack_propagate(False)
        stage_wrap.pack(pady=(0, 10))
        self.source_canvas = tk.Canvas(
            stage_wrap,
            width=STAGE_MAX_W,
            height=STAGE_MAX_H,
            bg="#171f22",
            highlightthickness=0,
        )
        self.source_canvas.place(relx=0.5, rely=0.5, anchor="center")
        self.source_placeholder = self.source_canvas.create_text(
            STAGE_MAX_W // 2,
            STAGE_MAX_H // 2,
            text="Elegí un GIF o imagen para editar",
            fill=MUTED,
            font=("Segoe UI", 10),
        )
        self.source_canvas.bind("<ButtonPress-1>", self._on_canvas_down)
        self.source_canvas.bind("<B1-Motion>", self._on_canvas_drag)
        self.source_canvas.bind("<ButtonRelease-1>", self._on_canvas_up)
        self.source_canvas.bind("<MouseWheel>", self._on_canvas_wheel)

        # Zoom row
        zoom_row = tk.Frame(left_card, bg=PANEL)
        zoom_row.pack(fill="x", pady=(0, 4))
        tk.Label(zoom_row, text="Zoom", font=("Segoe UI", 9), fg=TEXT, bg=PANEL, width=8, anchor="w").pack(
            side="left"
        )
        self.zoom_scale = tk.Scale(
            zoom_row,
            from_=1.0,
            to=4.0,
            resolution=0.05,
            orient="horizontal",
            variable=self.zoom_var,
            showvalue=False,
            bg=PANEL,
            fg=TEXT,
            troughcolor=BORDER,
            activebackground=GREEN,
            highlightthickness=0,
            bd=0,
            command=self._on_zoom_change,
        )
        self.zoom_scale.pack(side="left", fill="x", expand=True)
        self.zoom_val_lbl = tk.Label(
            zoom_row, text="1.00×", font=("Consolas", 9), fg=GREEN, bg=PANEL, width=6, anchor="e"
        )
        self.zoom_val_lbl.pack(side="right")

        tk.Label(
            left_card,
            text="Arrastrá el recuadro verde para encuadrar · Rueda o slider para zoom.",
            font=("Segoe UI", 8),
            fg=MUTED,
            bg=PANEL,
            anchor="w",
        ).pack(fill="x", pady=(0, 10))

        self.pick_file_btn = tk.Button(
            left_card,
            text="Elegir GIF o Imagen...",
            font=("Segoe UI", 10, "bold"),
            fg=GREEN_DARK,
            bg=GREEN,
            activebackground="#9affc5",
            activeforeground=GREEN_DARK,
            relief="flat",
            cursor="hand2",
            pady=7,
            command=self._choose_file,
        )
        self.pick_file_btn.pack(fill="x")

        # RIGHT COLUMN: Chroma + Speed/Frames + File info
        right_col = tk.Frame(grid, bg=BG, width=420)
        right_col.pack(side="right", fill="both")

        # Card 1: Chroma & Background
        c_chroma = tk.Frame(
            right_col, bg=PANEL, highlightbackground=BORDER, highlightthickness=1, padx=14, pady=10
        )
        c_chroma.pack(fill="x", pady=(0, 8))
        tk.Label(
            c_chroma, text="TRANSPARENCIA Y FONDO", font=("Consolas", 9, "bold"), fg=MUTED, bg=PANEL
        ).pack(anchor="w", pady=(0, 8))

        row1 = tk.Frame(c_chroma, bg=PANEL)
        row1.pack(fill="x", pady=2)
        self.chroma_chk = tk.Checkbutton(
            row1,
            text="Quitar color",
            variable=self.chroma_enabled_var,
            command=self._schedule_reprocess,
            bg=PANEL,
            fg=TEXT,
            selectcolor=PANEL_2,
            activebackground=PANEL,
            activeforeground=TEXT,
            font=("Segoe UI", 9),
            cursor="hand2",
        )
        self.chroma_chk.pack(side="left")
        self.pick_color_btn = tk.Button(
            row1,
            text="Elegir con clic",
            font=("Segoe UI", 8, "bold"),
            fg=TEXT,
            bg=PANEL_2,
            activebackground="#2e3b42",
            activeforeground=TEXT,
            relief="flat",
            cursor="hand2",
            padx=8,
            pady=3,
            command=self._toggle_eyedropper,
        )
        self.pick_color_btn.pack(side="left", padx=(8, 8))
        self.chroma_swatch = tk.Label(
            row1,
            text="  ",
            bg=_rgb_to_hex(self.chroma_color),
            width=3,
            highlightbackground=BORDER,
            highlightthickness=1,
            cursor="hand2",
        )
        self.chroma_swatch.pack(side="right")
        self.chroma_swatch.bind("<Button-1>", lambda _e: self._choose_chroma_dialog())

        row2 = tk.Frame(c_chroma, bg=PANEL)
        row2.pack(fill="x", pady=3)
        tk.Label(row2, text="Tolerancia", font=("Segoe UI", 9), fg=TEXT, bg=PANEL, width=11, anchor="w").pack(
            side="left"
        )
        self.tol_scale = tk.Scale(
            row2,
            from_=0,
            to=100,
            orient="horizontal",
            variable=self.tolerance_var,
            showvalue=False,
            bg=PANEL,
            fg=TEXT,
            troughcolor=BORDER,
            activebackground=GREEN,
            highlightthickness=0,
            bd=0,
            command=lambda _v: self._on_tol_change(),
        )
        self.tol_scale.pack(side="left", fill="x", expand=True)
        self.tol_val_lbl = tk.Label(row2, text="25", font=("Consolas", 9), fg=GREEN, bg=PANEL, width=4, anchor="e")
        self.tol_val_lbl.pack(side="right")

        row3 = tk.Frame(c_chroma, bg=PANEL)
        row3.pack(fill="x", pady=(3, 0))
        tk.Label(row3, text="Color fondo", font=("Segoe UI", 9), fg=TEXT, bg=PANEL, width=11, anchor="w").pack(
            side="left"
        )
        self.bg_swatch = tk.Label(
            row3,
            text="  ",
            bg=_rgb_to_hex(self.bg_color),
            width=3,
            highlightbackground=BORDER,
            highlightthickness=1,
            cursor="hand2",
        )
        self.bg_swatch.pack(side="left", padx=(0, 8))
        self.bg_swatch.bind("<Button-1>", lambda _e: self._choose_bg_color())
        tk.Button(
            row3,
            text="Cambiar fondo",
            font=("Segoe UI", 8, "bold"),
            fg=TEXT,
            bg=PANEL_2,
            activebackground="#2e3b42",
            activeforeground=TEXT,
            relief="flat",
            cursor="hand2",
            padx=8,
            pady=3,
            command=self._choose_bg_color,
        ).pack(side="left")

        # Card 2: Speed & Frame range
        c_time = tk.Frame(
            right_col, bg=PANEL, highlightbackground=BORDER, highlightthickness=1, padx=14, pady=10
        )
        c_time.pack(fill="x", pady=(0, 8))

        hdr_t = tk.Frame(c_time, bg=PANEL)
        hdr_t.pack(fill="x", pady=(0, 6))
        tk.Label(hdr_t, text="VELOCIDAD Y FRAMES", font=("Consolas", 9, "bold"), fg=MUTED, bg=PANEL).pack(
            side="left"
        )
        self.frames_badge = tk.Label(hdr_t, text="0 / 0", font=("Consolas", 9, "bold"), fg=GREEN, bg=PANEL)
        self.frames_badge.pack(side="right")

        s_row = tk.Frame(c_time, bg=PANEL)
        s_row.pack(fill="x", pady=2)
        tk.Label(s_row, text="Velocidad", font=("Segoe UI", 9), fg=TEXT, bg=PANEL, width=11, anchor="w").pack(
            side="left"
        )
        self.speed_scale = tk.Scale(
            s_row,
            from_=0.25,
            to=3.0,
            resolution=0.05,
            orient="horizontal",
            variable=self.speed_var,
            showvalue=False,
            bg=PANEL,
            fg=TEXT,
            troughcolor=BORDER,
            activebackground=GREEN,
            highlightthickness=0,
            bd=0,
            command=lambda _v: self._on_speed_change(),
        )
        self.speed_scale.pack(side="left", fill="x", expand=True)
        self.speed_lbl = tk.Label(s_row, text="1.00×", font=("Consolas", 9), fg=GREEN, bg=PANEL, width=6, anchor="e")
        self.speed_lbl.pack(side="right")

        r_start = tk.Frame(c_time, bg=PANEL)
        r_start.pack(fill="x", pady=2)
        tk.Label(r_start, text="Desde frame", font=("Segoe UI", 9), fg=TEXT, bg=PANEL, width=11, anchor="w").pack(
            side="left"
        )
        self.start_scale = tk.Scale(
            r_start,
            from_=0,
            to=0,
            orient="horizontal",
            variable=self.frame_start_var,
            showvalue=False,
            bg=PANEL,
            fg=TEXT,
            troughcolor=BORDER,
            activebackground=GREEN,
            highlightthickness=0,
            bd=0,
            command=lambda _v: self._on_frame_range_change("start"),
        )
        self.start_scale.pack(side="left", fill="x", expand=True)
        self.start_lbl = tk.Label(r_start, text="0", font=("Consolas", 9), fg=TEXT, bg=PANEL, width=5, anchor="e")
        self.start_lbl.pack(side="right")

        r_end = tk.Frame(c_time, bg=PANEL)
        r_end.pack(fill="x", pady=2)
        tk.Label(r_end, text="Hasta frame", font=("Segoe UI", 9), fg=TEXT, bg=PANEL, width=11, anchor="w").pack(
            side="left"
        )
        self.end_scale = tk.Scale(
            r_end,
            from_=0,
            to=0,
            orient="horizontal",
            variable=self.frame_end_var,
            showvalue=False,
            bg=PANEL,
            fg=TEXT,
            troughcolor=BORDER,
            activebackground=GREEN,
            highlightthickness=0,
            bd=0,
            command=lambda _v: self._on_frame_range_change("end"),
        )
        self.end_scale.pack(side="left", fill="x", expand=True)
        self.end_lbl = tk.Label(r_end, text="0", font=("Consolas", 9), fg=TEXT, bg=PANEL, width=5, anchor="e")
        self.end_lbl.pack(side="right")

        r_max = tk.Frame(c_time, bg=PANEL)
        r_max.pack(fill="x", pady=(2, 0))
        tk.Label(r_max, text="Máx. GPU", font=("Segoe UI", 9), fg=TEXT, bg=PANEL, width=11, anchor="w").pack(
            side="left"
        )
        self.max_scale = tk.Scale(
            r_max,
            from_=20,
            to=150,
            orient="horizontal",
            variable=self.max_frames_var,
            showvalue=False,
            bg=PANEL,
            fg=TEXT,
            troughcolor=BORDER,
            activebackground=GREEN,
            highlightthickness=0,
            bd=0,
            command=lambda _v: self._on_max_frames_change(),
        )
        self.max_scale.pack(side="left", fill="x", expand=True)
        self.max_lbl = tk.Label(r_max, text="120", font=("Consolas", 9), fg=TEXT, bg=PANEL, width=5, anchor="e")
        self.max_lbl.pack(side="right")

        # Card 3: Info
        c_info = tk.Frame(
            right_col, bg=PANEL, highlightbackground=BORDER, highlightthickness=1, padx=14, pady=9
        )
        c_info.pack(fill="x")
        tk.Label(c_info, text="ARCHIVO ORIGINAL", font=("Consolas", 9, "bold"), fg=MUTED, bg=PANEL).pack(
            anchor="w", pady=(0, 4)
        )
        self.info_label = tk.Label(
            c_info,
            text="Ningún archivo cargado",
            font=("Consolas", 9),
            fg="#b6c3c0",
            bg=PANEL,
            anchor="w",
            justify="left",
        )
        self.info_label.pack(fill="x")

        # BOTTOM BEZEL & ACTIONS
        bottom = tk.Frame(
            wrap, bg=PANEL, highlightbackground=BORDER, highlightthickness=1, padx=14, pady=10
        )
        bottom.pack(fill="x", pady=(8, 0))

        # Bezel mockup
        bezel = tk.Frame(
            bottom, bg="#252a2e", highlightbackground="#42494d", highlightthickness=2, padx=12, pady=10
        )
        bezel.pack(side="left", padx=(0, 18))
        bhdr = tk.Frame(bezel, bg="#252a2e")
        bhdr.pack(fill="x", pady=(0, 6))
        tk.Label(bhdr, text="LCD EDGE VIEW", font=("Consolas", 8, "bold"), fg="#9aa3a1", bg="#252a2e").pack(
            side="left"
        )
        tk.Label(bhdr, text="320×170", font=("Consolas", 8, "bold"), fg="#9aa3a1", bg="#252a2e").pack(
            side="right"
        )
        self.preview_canvas = tk.Canvas(bezel, width=LCD_W, height=LCD_H, bg="#000000", highlightthickness=0)
        self.preview_canvas.pack()
        self.preview_img_item = self.preview_canvas.create_image(0, 0, anchor="nw")
        self.preview_placeholder = self.preview_canvas.create_text(
            LCD_W // 2,
            LCD_H // 2,
            text="Vista previa en vivo",
            fill="#5f6c69",
            font=("Segoe UI", 9),
        )

        # Actions panel
        act = tk.Frame(bottom, bg=PANEL)
        act.pack(side="left", fill="both", expand=True)

        tk.Label(act, text="RESULTADO Y SUBIDA", font=("Consolas", 9, "bold"), fg=MUTED, bg=PANEL).pack(
            anchor="w"
        )
        self.summary_label = tk.Label(
            act,
            text="Cargá un GIF o imagen para previsualizar y enviar directo a la RTX 3070.",
            font=("Consolas", 9),
            fg="#c2cecb",
            bg=PANEL,
            anchor="w",
            wraplength=470,
            justify="left",
        )
        self.summary_label.pack(fill="x", pady=(6, 8))

        self.save_chk = tk.Checkbutton(
            act,
            text="Guardar en la GPU (arranca solo al prender la PC)",
            variable=self.save_flash_var,
            bg=PANEL,
            fg=TEXT,
            selectcolor=PANEL_2,
            activebackground=PANEL,
            activeforeground=TEXT,
            font=("Segoe UI", 9),
            cursor="hand2",
        )
        self.save_chk.pack(anchor="w", pady=(0, 10))

        btn_row = tk.Frame(act, bg=PANEL)
        btn_row.pack(fill="x", pady=(0, 10))
        self.upload_btn = tk.Button(
            btn_row,
            text="Subir directo al LCD",
            font=("Segoe UI", 10, "bold"),
            fg=GREEN_DARK,
            bg=GREEN,
            activebackground="#9affc5",
            activeforeground=GREEN_DARK,
            disabledforeground="#53635f",
            relief="flat",
            cursor="hand2",
            padx=16,
            pady=8,
            state="disabled",
            command=self._start_upload,
        )
        self.upload_btn.pack(side="left", padx=(0, 10))

        self.export_btn = tk.Button(
            btn_row,
            text="Exportar archivo...",
            font=("Segoe UI", 9, "bold"),
            fg=TEXT,
            bg=PANEL_2,
            activebackground="#2d3a40",
            activeforeground=TEXT,
            disabledforeground="#586663",
            relief="flat",
            cursor="hand2",
            padx=12,
            pady=8,
            state="disabled",
            command=self._export_file,
        )
        self.export_btn.pack(side="left")

        self.progress = ttk.Progressbar(
            act, style="Studio.Horizontal.TProgressbar", mode="determinate", maximum=100
        )
        self.progress.pack(fill="x", pady=(0, 6))

        self.status_label = tk.Label(
            act,
            text="Listo · Sin servicios en segundo plano.",
            font=("Consolas", 9),
            fg=MUTED,
            bg=PANEL,
            anchor="w",
        )
        self.status_label.pack(fill="x")

    # ------------------------------------------------------------------ fit/crop
    def _refresh_fit_buttons(self) -> None:
        cur = self.fit_var.get()
        names = {"cover": "Recortar", "contain": "Ajustar", "stretch": "Estirar"}
        self.fit_label.configure(text=names.get(cur, cur))
        for m, btn in self.fit_buttons.items():
            if m == cur:
                btn.configure(bg=GREEN, fg=GREEN_DARK, activebackground=GREEN)
            else:
                btn.configure(bg=PANEL_2, fg=MUTED, activebackground="#2a363c")

    def _set_fit_mode(self, mode: str) -> None:
        if self.busy:
            return
        self.fit_var.set(mode)
        self._refresh_fit_buttons()
        self.zoom_scale.configure(state="normal" if mode == "cover" else "disabled")
        self._save_settings()
        self._draw_source_stage()
        self._schedule_reprocess()

    def _compute_crop_size(self) -> tuple[float, float]:
        if not self.media:
            return float(LCD_W), float(LCD_H)
        sw, sh = self.media.width, self.media.height
        target_ratio = LCD_W / LCD_H
        src_ratio = sw / sh
        if src_ratio > target_ratio:
            base_h = float(sh)
            base_w = base_h * target_ratio
        else:
            base_w = float(sw)
            base_h = base_w / target_ratio
        z = max(1.0, min(4.0, float(self.zoom_var.get())))
        return base_w / z, base_h / z

    def _reset_crop_centered(self) -> None:
        if not self.media:
            return
        cw, ch = self._compute_crop_size()
        self.crop_w = cw
        self.crop_h = ch
        self.crop_x = (self.media.width - cw) / 2.0
        self.crop_y = (self.media.height - ch) / 2.0

    def _clamp_crop(self) -> None:
        if not self.media:
            return
        self.crop_x = max(0.0, min(self.media.width - self.crop_w, self.crop_x))
        self.crop_y = max(0.0, min(self.media.height - self.crop_h, self.crop_y))

    def _on_zoom_change(self, _val: str) -> None:
        if self._updating_controls:
            return
        z = float(self.zoom_var.get())
        self.zoom_val_lbl.configure(text=f"{z:.2f}×")
        if self.media and self.fit_var.get() == "cover":
            cx = self.crop_x + self.crop_w / 2.0
            cy = self.crop_y + self.crop_h / 2.0
            self.crop_w, self.crop_h = self._compute_crop_size()
            self.crop_x = cx - self.crop_w / 2.0
            self.crop_y = cy - self.crop_h / 2.0
            self._clamp_crop()
            self._draw_crop_overlay()
            self._schedule_reprocess(fast=True)

    # ------------------------------------------------------------------ stage canvas
    def _build_checkerboard(self, w: int, h: int) -> Image.Image:
        board = Image.new("RGB", (w, h), (26, 34, 38))
        draw = ImageDraw.Draw(board)
        tile = 10
        for y in range(0, h, tile):
            for x in range(0, w, tile):
                if ((x // tile) + (y // tile)) % 2 == 1:
                    draw.rectangle([x, y, x + tile - 1, y + tile - 1], fill=(35, 45, 50))
        return board

    def _draw_source_stage(self) -> None:
        self.source_canvas.delete("all")
        if not self.media:
            self.source_canvas.configure(width=STAGE_MAX_W, height=STAGE_MAX_H)
            self.source_canvas.create_text(
                STAGE_MAX_W // 2,
                STAGE_MAX_H // 2,
                text="Elegí un GIF o imagen para editar",
                fill=MUTED,
                font=("Segoe UI", 10),
            )
            return

        scale = min(STAGE_MAX_W / self.media.width, STAGE_MAX_H / self.media.height)
        self.stage_scale = scale
        self.stage_w = max(1, int(round(self.media.width * scale)))
        self.stage_h = max(1, int(round(self.media.height * scale)))
        self.source_canvas.configure(width=self.stage_w, height=self.stage_h)

        idx = min(len(self.media.frames) - 1, max(0, int(self.frame_start_var.get())))
        frame_rgba = self.media.frames[idx].resize((self.stage_w, self.stage_h), Image.Resampling.BILINEAR)
        comp = self._build_checkerboard(self.stage_w, self.stage_h)
        comp.paste(frame_rgba.convert("RGB"), (0, 0), frame_rgba.getchannel("A"))

        self.source_photo = ImageTk.PhotoImage(comp)
        self.source_canvas.create_image(0, 0, anchor="nw", image=self.source_photo)
        self._draw_crop_overlay()

    def _draw_crop_overlay(self) -> None:
        self.source_canvas.delete("crop_ui")
        if not self.media or self.fit_var.get() != "cover":
            return

        x0 = self.crop_x * self.stage_scale
        y0 = self.crop_y * self.stage_scale
        x1 = (self.crop_x + self.crop_w) * self.stage_scale
        y1 = (self.crop_y + self.crop_h) * self.stage_scale

        # Dimmed mask around crop area
        for rx0, ry0, rx1, ry1 in [
            (0, 0, self.stage_w, y0),
            (0, y1, self.stage_w, self.stage_h),
            (0, y0, x0, y1),
            (x1, y0, self.stage_w, y1),
        ]:
            if rx1 > rx0 and ry1 > ry0:
                self.source_canvas.create_rectangle(
                    rx0, ry0, rx1, ry1, fill="#000000", stipple="gray50", width=0, tags="crop_ui"
                )

        self.source_canvas.create_rectangle(
            x0, y0, x1, y1, outline=GREEN, width=2, tags="crop_ui"
        )
        self.source_canvas.create_text(
            max(30, x1 - 4),
            max(10, y1 - 4),
            text="320×170",
            anchor="se",
            fill=GREEN,
            font=("Consolas", 8, "bold"),
            tags="crop_ui",
        )

    def _on_canvas_down(self, event: tk.Event) -> None:
        if not self.media:
            return
        if self.picking_color:
            sx = int(max(0, min(self.media.width - 1, event.x / self.stage_scale)))
            sy = int(max(0, min(self.media.height - 1, event.y / self.stage_scale)))
            idx = min(len(self.media.frames) - 1, max(0, int(self.frame_start_var.get())))
            r, g, b, _a = self.media.frames[idx].getpixel((sx, sy))
            self.chroma_color = (r, g, b)
            self.chroma_swatch.configure(bg=_rgb_to_hex(self.chroma_color))
            self.chroma_enabled_var.set(True)
            self._toggle_eyedropper(force_off=True)
            self._schedule_reprocess()
            return

        if self.fit_var.get() == "cover":
            self.drag_start = (event.x, event.y, self.crop_x, self.crop_y)

    def _on_canvas_drag(self, event: tk.Event) -> None:
        if self.drag_start is None or not self.media or self.fit_var.get() != "cover":
            return
        sx, sy, ox, oy = self.drag_start
        dx = (event.x - sx) / self.stage_scale
        dy = (event.y - sy) / self.stage_scale
        self.crop_x = ox + dx
        self.crop_y = oy + dy
        self._clamp_crop()
        self._draw_crop_overlay()
        self._schedule_reprocess(fast=True)

    def _on_canvas_up(self, _event: tk.Event) -> None:
        self.drag_start = None

    def _on_canvas_wheel(self, event: tk.Event) -> None:
        if not self.media or self.fit_var.get() != "cover":
            return
        step = 0.15 if event.delta > 0 else -0.15
        new_z = max(1.0, min(4.0, float(self.zoom_var.get()) + step))
        self.zoom_var.set(round(new_z, 2))
        self._on_zoom_change(str(new_z))

    # ------------------------------------------------------------------ controls
    def _toggle_eyedropper(self, force_off: bool = False) -> None:
        if force_off or self.picking_color:
            self.picking_color = False
            self.pick_color_btn.configure(text="Elegir con clic", bg=PANEL_2, fg=TEXT)
            self.source_canvas.configure(cursor="")
        else:
            if not self.media:
                return
            self.picking_color = True
            self.pick_color_btn.configure(text="Hacé clic en el GIF", bg=AMBER, fg="#2b1c00")
            self.source_canvas.configure(cursor="crosshair")

    def _choose_chroma_dialog(self) -> None:
        chosen = colorchooser.askcolor(color=_rgb_to_hex(self.chroma_color), title="Color a quitar")
        if chosen and chosen[0]:
            self.chroma_color = tuple(int(c) for c in chosen[0])
            self.chroma_swatch.configure(bg=_rgb_to_hex(self.chroma_color))
            self.chroma_enabled_var.set(True)
            self._schedule_reprocess()

    def _choose_bg_color(self) -> None:
        chosen = colorchooser.askcolor(color=_rgb_to_hex(self.bg_color), title="Color de fondo")
        if chosen and chosen[0]:
            self.bg_color = tuple(int(c) for c in chosen[0])
            self.bg_swatch.configure(bg=_rgb_to_hex(self.bg_color))
            self._save_settings()
            self._schedule_reprocess()

    def _on_tol_change(self) -> None:
        if self._updating_controls:
            return
        self.tol_val_lbl.configure(text=str(int(self.tolerance_var.get())))
        self._schedule_reprocess(fast=True)

    def _on_speed_change(self) -> None:
        if self._updating_controls:
            return
        self.speed_lbl.configure(text=f"{float(self.speed_var.get()):.2f}×")
        self._schedule_reprocess(fast=True)

    def _on_frame_range_change(self, which: str) -> None:
        if self._updating_controls or not self.media:
            return
        s = int(self.frame_start_var.get())
        e = int(self.frame_end_var.get())
        if which == "start" and s > e:
            e = s
            self._updating_controls = True
            self.frame_end_var.set(e)
            self._updating_controls = False
        elif which == "end" and e < s:
            s = e
            self._updating_controls = True
            self.frame_start_var.set(s)
            self._updating_controls = False
        self.start_lbl.configure(text=str(s))
        self.end_lbl.configure(text=str(e))
        self.frames_badge.configure(text=f"{e - s + 1} / {len(self.media.frames)}")
        self._draw_source_stage()
        self._schedule_reprocess()

    def _on_max_frames_change(self) -> None:
        if self._updating_controls:
            return
        self.max_lbl.configure(text=str(int(self.max_frames_var.get())))
        self._save_settings()
        self._schedule_reprocess()

    # ------------------------------------------------------------------ media load & process
    def _choose_file(self) -> None:
        if self.busy:
            return
        init_dir = self.settings.get("last_dir", os.path.expanduser("~"))
        if not os.path.isdir(init_dir):
            init_dir = os.path.expanduser("~")
        path = filedialog.askopenfilename(
            title="Elegir GIF o imagen para AORUS LCD",
            initialdir=init_dir,
            filetypes=[
                ("GIF e imágenes", "*.gif;*.webp;*.png;*.jpg;*.jpeg;*.bmp"),
                ("Solo GIF", "*.gif"),
                ("Imágenes", "*.png;*.jpg;*.jpeg;*.bmp;*.webp"),
                ("Todos los archivos", "*.*"),
            ],
        )
        if path:
            self.settings["last_dir"] = os.path.dirname(path)
            self._save_settings()
            self.load_file(path)

    def load_file(self, path: str) -> None:
        self._toggle_eyedropper(force_off=True)
        self.status_label.configure(text="Cargando archivo...", fg=TEXT)
        self.upload_btn.configure(state="disabled")
        self.export_btn.configure(state="disabled")

        def worker() -> None:
            try:
                media = load_media_frames(path)
                self.ui_queue.put(("media_loaded", media))
            except Exception as exc:
                self.ui_queue.put(("op_error", str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    def _on_media_loaded(self, media: SourceMedia) -> None:
        self.media = media
        n = len(media.frames)
        self._updating_controls = True
        try:
            self.zoom_var.set(1.0)
            self.zoom_val_lbl.configure(text="1.00×")
            self.speed_var.set(1.0)
            self.speed_lbl.configure(text="1.00×")
            self.start_scale.configure(from_=0, to=max(0, n - 1), state="normal" if n > 1 else "disabled")
            self.end_scale.configure(from_=0, to=max(0, n - 1), state="normal" if n > 1 else "disabled")
            self.frame_start_var.set(0)
            self.frame_end_var.set(max(0, n - 1))
            self.start_lbl.configure(text="0")
            self.end_lbl.configure(text=str(max(0, n - 1)))
            self.frames_badge.configure(text=f"{n} / {n}")
        finally:
            self._updating_controls = False

        self.info_label.configure(
            text=(
                f"Archivo : {media.file_name}\n"
                f"Tamaño  : {media.width}×{media.height} px · {n} frame(s) · {_fmt_bytes(media.file_bytes)}"
            )
        )
        self._reset_crop_centered()
        self._draw_source_stage()
        self._schedule_reprocess()

    def _schedule_reprocess(self, fast: bool = False) -> None:
        if not self.media:
            return
        if self.reprocess_timer is not None:
            self.root.after_cancel(self.reprocess_timer)
        self.reprocess_timer = self.root.after(45 if fast else 110, self._run_reprocess)

    def _run_reprocess(self) -> None:
        self.reprocess_timer = None
        if not self.media or self.busy:
            return

        self.reprocess_gen += 1
        gen = self.reprocess_gen
        media = self.media
        fit = self.fit_var.get()
        crop_box = (self.crop_x, self.crop_y, self.crop_w, self.crop_h)
        bg_rgb = self.bg_color
        chroma_rgb = self.chroma_color if self.chroma_enabled_var.get() else None
        tol = int(self.tolerance_var.get())
        speed = max(0.25, float(self.speed_var.get()))
        s_idx = max(0, int(self.frame_start_var.get()))
        e_idx = min(len(media.frames) - 1, max(s_idx, int(self.frame_end_var.get())))
        max_f = int(self.max_frames_var.get())

        self.summary_label.configure(text="Procesando vista previa 320×170...", fg=MUTED)

        def worker() -> None:
            try:
                slice_frames = media.frames[s_idx : e_idx + 1]
                slice_delays = [max(20, min(255, int(round(d / speed)))) for d in media.delays_ms[s_idx : e_idx + 1]]
                sub_frames, sub_delays = subsample_frames(slice_frames, slice_delays, max_f)
                out_frames = [
                    render_frame_to_lcd(
                        f, fit=fit, crop_box=crop_box, bg_rgb=bg_rgb, chroma_rgb=chroma_rgb, tolerance=tol
                    )
                    for f in sub_frames
                ]
                self.ui_queue.put(("reprocessed", (gen, out_frames, sub_delays)))
            except Exception as exc:
                self.ui_queue.put(("prep_error", (gen, str(exc))))

        threading.Thread(target=worker, daemon=True).start()

    def _on_reprocessed(self, frames: list[Image.Image], delays: list[int]) -> None:
        if self.preview_after_id is not None:
            self.root.after_cancel(self.preview_after_id)
            self.preview_after_id = None

        self.processed_frames = frames
        self.processed_delays = delays
        self.preview_photos = [ImageTk.PhotoImage(im) for im in frames]
        self.preview_idx = 0
        self.preview_canvas.itemconfigure(self.preview_placeholder, text="")

        if len(frames) == 1:
            self.preview_canvas.itemconfigure(self.preview_img_item, image=self.preview_photos[0])
            self.summary_label.configure(
                text="Imagen fija 320×170 lista · Subida directa (~15s a 100 kHz).",
                fg="#c2cecb",
            )
        else:
            avg_d = max(20, min(255, int(round(sum(delays) / len(delays)))))
            fps = 1000.0 / avg_d
            self.summary_label.configure(
                text=f"GIF listo · {len(frames)} frames · {avg_d} ms/frame (~{fps:.1f} FPS) · Listo para subir o exportar.",
                fg="#c2cecb",
            )
            self._animate_preview()

        if not self.busy:
            self.upload_btn.configure(state="normal")
            self.export_btn.configure(state="normal")
        self.status_label.configure(text="Vista previa actualizada.", fg=MUTED)

    def _animate_preview(self) -> None:
        if not self.preview_photos:
            return
        idx = self.preview_idx % len(self.preview_photos)
        self.preview_canvas.itemconfigure(self.preview_img_item, image=self.preview_photos[idx])
        delay = self.processed_delays[idx] if idx < len(self.processed_delays) else 80
        self.preview_idx = (idx + 1) % len(self.preview_photos)
        self.preview_after_id = self.root.after(max(20, delay), self._animate_preview)

    # ------------------------------------------------------------------ GPU & export
    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        state = "disabled" if busy else "normal"
        self.pick_file_btn.configure(state=state)
        for b in self.hw_buttons:
            b.configure(state=state)
        has_out = bool(self.processed_frames)
        self.upload_btn.configure(state="disabled" if (busy or not has_out) else "normal")
        self.export_btn.configure(state="disabled" if (busy or not has_out) else "normal")

    def _start_upload(self) -> None:
        if self.busy or not self.processed_frames:
            return
        frames = list(self.processed_frames)
        delays = list(self.processed_delays)
        save = self.save_flash_var.get()

        self._set_busy(True)
        self.progress["value"] = 0
        self.status_label.configure(text="Codificando frames RGB565...", fg=TEXT)

        def progress_cb(pct: float, msg: str) -> None:
            self.ui_queue.put(("progress", (pct, msg)))

        def worker() -> None:
            try:
                if len(frames) == 1:
                    prep_img = build_image_payload(frames[0])
                    with AorusLcdController() as lcd:
                        lcd.upload_prepared_image(prep_img, save=save, progress_cb=progress_cb)
                    mode_used = 4
                else:
                    prep_gif = build_gif_payload(frames, delays)
                    self.ui_queue.put(
                        (
                            "summary_note",
                            f"GIF RLE: {prep_gif.frame_count} frames · {_fmt_bytes(prep_gif.payload_bytes)} · ~{prep_gif.estimated_total_s:.0f}s",
                        )
                    )
                    with AorusLcdController() as lcd:
                        lcd.upload_prepared_gif(prep_gif, save=save, progress_cb=progress_cb)
                    mode_used = 6
                self.ui_queue.put(("upload_done", mode_used))
            except Exception as exc:
                self.ui_queue.put(("op_error", str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    def _export_file(self) -> None:
        if self.busy or not self.processed_frames or not self.media:
            return
        base = os.path.splitext(self.media.file_name)[0]
        is_gif = len(self.processed_frames) > 1
        default_ext = ".gif" if is_gif else ".png"
        init_dir = self.settings.get("last_dir", os.path.expanduser("~"))
        out_path = filedialog.asksaveasfilename(
            title="Guardar archivo preparado 320×170",
            initialdir=init_dir,
            initialfile=f"{base}_320x170{default_ext}",
            defaultextension=default_ext,
            filetypes=[("GIF animado", "*.gif"), ("Imagen PNG", "*.png")],
        )
        if not out_path:
            return
        try:
            export_media(self.processed_frames, self.processed_delays, out_path)
            size_str = _fmt_bytes(os.path.getsize(out_path))
            self.status_label.configure(
                text=f"Exportado: {os.path.basename(out_path)} ({size_str})", fg=GREEN
            )
        except Exception as exc:
            messagebox.showerror("Error al exportar", str(exc))

    def _check_status(self) -> None:
        if self.busy:
            return
        self._set_busy(True)
        self.status_label.configure(text="Consultando estado del LCD por NVAPI...", fg=TEXT)

        def worker() -> None:
            try:
                with AorusLcdController() as lcd:
                    st = lcd.get_status()
                self.ui_queue.put(("status_done", st))
            except Exception as exc:
                self.ui_queue.put(("op_error", str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    def _quick_action(self, action: str) -> None:
        if self.busy:
            return
        self._set_busy(True)
        self.status_label.configure(
            text="Encendiendo LCD..." if action == "on" else "Apagando LCD...", fg=TEXT
        )
        restore_mode = self.settings.get("restore_mode", 6)

        def worker() -> None:
            try:
                with AorusLcdController() as lcd:
                    if action == "on":
                        active = lcd.turn_on(restore_mode=restore_mode, save=True)
                        self.ui_queue.put(("quick_done", ("on", active)))
                    else:
                        prev = lcd.turn_off(save=True)
                        self.ui_queue.put(("quick_done", ("off", prev)))
            except Exception as exc:
                self.ui_queue.put(("op_error", str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    # ------------------------------------------------------------------ event loop
    def _poll_queue(self) -> None:
        try:
            while True:
                kind, payload = self.ui_queue.get_nowait()
                if kind == "media_loaded":
                    self._on_media_loaded(payload)
                elif kind == "reprocessed":
                    gen, frames, delays = payload
                    if gen == self.reprocess_gen:
                        self._on_reprocessed(frames, delays)
                elif kind == "prep_error":
                    gen, msg = payload
                    if gen == self.reprocess_gen:
                        self.summary_label.configure(text=f"Error procesando: {msg}", fg=DANGER)
                elif kind == "summary_note":
                    self.summary_label.configure(text=str(payload), fg="#c2cecb")
                elif kind == "progress":
                    pct, msg = payload
                    self.progress["value"] = max(0, min(100, pct * 100))
                    self.status_label.configure(text=msg, fg=TEXT)
                elif kind == "upload_done":
                    self.progress["value"] = 100
                    self.settings["restore_mode"] = int(payload)
                    self._save_settings()
                    self.status_label.configure(
                        text="¡Listo! Cargado y guardado en la GPU. Podés cerrar cuando quieras.",
                        fg=GREEN,
                    )
                    self._set_busy(False)
                elif kind == "status_done":
                    st = payload
                    self._set_busy(False)
                    self.status_label.configure(
                        text=f"Firmware {st['fw_version']} · {st['power_state']} · {st['mode_name']}",
                        fg=GREEN,
                    )
                elif kind == "quick_done":
                    self._set_busy(False)
                    act, mode_val = payload
                    if act == "off" and mode_val != 8:
                        self.settings["restore_mode"] = mode_val
                        self._save_settings()
                    msg = "LCD encendido y guardado." if act == "on" else "LCD apagado y guardado."
                    self.status_label.configure(text=msg, fg=GREEN)
                elif kind == "op_error":
                    self._set_busy(False)
                    self.status_label.configure(text=f"Error: {payload}", fg=DANGER)
                    messagebox.showerror("Error", str(payload))
        except queue.Empty:
            pass
        self.root.after(70, self._poll_queue)

    def _on_close(self) -> None:
        if self.busy:
            if not messagebox.askyesno(
                "Subida en curso",
                "Hay una transferencia activa al LCD. Cerrar ahora puede dejar el envío incompleto.\n¿Querés cerrar igual?",
            ):
                return
        self.root.destroy()


def main() -> None:
    initial = sys.argv[1] if len(sys.argv) > 1 else None
    root = tk.Tk()
    AorusLcdStudioApp(root, initial_file=initial)
    root.mainloop()


if __name__ == "__main__":
    main()
