"""Small live charts for the performance dashboard."""

import math
import tkinter as tk
from collections import deque

import customtkinter as ctk

from ui.theme import AWTheme


class LiveChartCard(ctk.CTkFrame):
    """A compact 60-second trend chart with a current reading."""

    _WINDOW_SIZE = 60

    def __init__(self, parent, title, color, *, fixed_scale=100, detail=""):
        super().__init__(
            parent,
            corner_radius=12,
            fg_color=AWTheme.BG_CARD,
            border_width=1,
            border_color=AWTheme.BORDER_SUBTLE,
        )
        self.title = title
        self.color = color
        self.fixed_scale = fixed_scale
        self.values = deque([None] * self._WINDOW_SIZE, maxlen=self._WINDOW_SIZE)
        self.empty_message = "Aguardando leitura"

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=14, pady=(10, 0))

        self.lbl_title = ctk.CTkLabel(
            header,
            text=title,
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=12, weight="bold"),
            text_color=AWTheme.TXT_SECONDARY,
        )
        self.lbl_title.pack(side="left")

        self.lbl_value = ctk.CTkLabel(
            header,
            text="Aguardando...",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=18, weight="bold"),
            text_color=AWTheme.TXT_PRIMARY,
        )
        self.lbl_value.pack(side="right")

        self.lbl_detail = ctk.CTkLabel(
            self,
            text=detail or "Amostra a cada 1 s · últimos 60 s",
            font=ctk.CTkFont(family=AWTheme.FONT_BODY, size=10),
            text_color=AWTheme.TXT_MUTED,
        )
        self.lbl_detail.pack(anchor="w", padx=14, pady=(0, 1))

        self.canvas = tk.Canvas(
            self,
            height=78,
            bg=AWTheme.BG_CARD,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack(fill="both", expand=True, padx=(8, 8), pady=(0, 8))
        self.canvas.bind("<Configure>", self._on_resize)
        self._draw_chart()

    def set_sample(self, value, value_text, detail=None):
        self.values.append(value)
        self.empty_message = "Leitura indisponível" if value is None and value_text == "N/D" else "Aguardando leitura"
        self.lbl_value.configure(text=value_text)
        if detail is not None:
            self.lbl_detail.configure(text=detail)
        self._draw_chart()

    def _on_resize(self, _event):
        self._draw_chart()

    def _draw_chart(self):
        if not hasattr(self, "canvas"):
            return

        self.canvas.delete("all")
        width = max(100, self.canvas.winfo_width())
        height = max(55, self.canvas.winfo_height())
        left, right = 28, width - 8
        top, bottom = 7, height - 13
        usable_height = max(1, bottom - top)

        valid_values = [value for value in self.values if value is not None]
        if self.fixed_scale is None:
            peak = max(valid_values, default=0.0)
            scale_max = max(1.0, math.ceil(peak * 1.2))
        else:
            scale_max = float(self.fixed_scale)

        for fraction, label in ((0.0, "0"), (0.5, "50"), (1.0, "100")):
            y = bottom - usable_height * fraction
            self.canvas.create_line(
                left,
                y,
                right,
                y,
                fill=AWTheme.BORDER_SUBTLE,
                width=1,
            )
            if self.fixed_scale is None:
                label = f"{scale_max * fraction:.0f}"
            self.canvas.create_text(
                1,
                y,
                text=label,
                anchor="w",
                fill=AWTheme.TXT_MUTED,
                font=(AWTheme.FONT_BODY, 8),
            )

        if not valid_values:
            self.canvas.create_text(
                (left + right) / 2,
                (top + bottom) / 2,
                text=self.empty_message,
                fill=AWTheme.TXT_MUTED,
                font=(AWTheme.FONT_BODY, 9),
            )
            return

        scale_max = max(0.001, scale_max)
        segments = []
        current_segment = []
        for index, value in enumerate(self.values):
            if value is None:
                if current_segment:
                    segments.append(current_segment)
                    current_segment = []
                continue
            x = left + (right - left) * index / (self._WINDOW_SIZE - 1)
            clamped = max(0.0, min(scale_max, float(value)))
            y = bottom - usable_height * clamped / scale_max
            current_segment.extend((x, y))
        if current_segment:
            segments.append(current_segment)

        for points in segments:
            if len(points) >= 4:
                self.canvas.create_line(
                    *points,
                    fill=self._dim_color(self.color, 0.25),
                    width=6,
                    smooth=True,
                    splinesteps=14,
                    capstyle=tk.ROUND,
                    joinstyle=tk.ROUND,
                )
                self.canvas.create_line(
                    *points,
                    fill=self.color,
                    width=2,
                    smooth=True,
                    splinesteps=14,
                    capstyle=tk.ROUND,
                    joinstyle=tk.ROUND,
                )
            elif len(points) == 2:
                x, y = points
                self.canvas.create_oval(
                    x - 2,
                    y - 2,
                    x + 2,
                    y + 2,
                    fill=self.color,
                    outline=self.color,
                )

    @staticmethod
    def _dim_color(color, factor):
        color = color.lstrip("#")
        rgb = [int(color[i : i + 2], 16) for i in (0, 2, 4)]
        return "#" + "".join(f"{int(channel * factor):02X}" for channel in rgb)
