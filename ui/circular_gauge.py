import math
import tkinter as tk
from PIL import Image, ImageDraw, ImageFont, ImageTk
import customtkinter as ctk


class CircularGaugeWidget(ctk.CTkFrame):
    """Tacometro Circular de Telemetria com Arco Iluminado."""

    def __init__(
        self,
        parent,
        size: int = 170,
        title: str = "CPU",
        subtitle: str = "UTILIZATION",
        unit: str = "%",
        arc_color: tuple = (0, 230, 118),
        track_color: tuple = (40, 43, 50),
        bg_color: str = "#18191B",
        min_val: float = 0,
        max_val: float = 100,
        current_val: float = 0,
        is_float: bool = False,
        **kwargs
    ):
        super().__init__(parent, fg_color="transparent", width=size, height=size + 20, **kwargs)
        self.size = size
        self.title = title
        self.subtitle = subtitle
        self.unit = unit
        self.arc_color = arc_color
        self.track_color = track_color
        self.bg_color = bg_color
        self.min_val = min_val
        self.max_val = max_val
        self.current_val = current_val
        self.is_float = is_float

        self.canvas = tk.Canvas(
            self,
            width=size,
            height=size + 20,
            bg=bg_color,
            highlightthickness=0,
        )
        self.canvas.pack(fill="both", expand=True)

        self._render()

    def set_value(self, val: float):
        if val is None:
            if self.current_val is not None:
                self.current_val = None
                self._render()
            return
        if self.current_val is None or abs(self.current_val - val) > 0.1:
            self.current_val = val
            self._render()

    def _render(self):
        scale = 3
        w = self.size * scale
        h = (self.size + 20) * scale
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        cx = w / 2
        cy = (self.size * scale) / 2
        radius = self.size * scale * 0.44
        thickness = int(7 * scale)

        start_angle = 135
        sweep_angle = 270
        span = max(0.001, self.max_val - self.min_val)
        pct = (
            max(0.0, min(1.0, (self.current_val - self.min_val) / span))
            if self.current_val is not None
            else 0.0
        )
        active_sweep = sweep_angle * pct

        tick_r_out = radius + (8 * scale)
        tick_r_in = radius + (4 * scale)
        for i in range(28):
            tick_ang = math.radians(start_angle + (i / 27.0) * sweep_angle)
            x1 = cx + tick_r_in * math.cos(tick_ang)
            y1 = cy + tick_r_in * math.sin(tick_ang)
            x2 = cx + tick_r_out * math.cos(tick_ang)
            y2 = cy + tick_r_out * math.sin(tick_ang)
            draw.line([x1, y1, x2, y2], fill=(55, 60, 70, 255), width=int(1.5 * scale))

        draw.arc(
            [cx - radius, cy - radius, cx + radius, cy + radius],
            start=start_angle,
            end=start_angle + sweep_angle,
            fill=self.track_color + (255,),
            width=thickness,
        )

        if active_sweep > 1.0:
            draw.arc(
                [cx - radius, cy - radius, cx + radius, cy + radius],
                start=start_angle,
                end=start_angle + active_sweep,
                fill=self.arc_color + (255,),
                width=thickness,
            )

        inner_r = radius - thickness - (3 * scale)
        draw.arc(
            [cx - inner_r, cy - inner_r, cx + inner_r, cy + inner_r],
            start=start_angle,
            end=start_angle + sweep_angle,
            fill=(30, 33, 40, 255),
            width=int(1.5 * scale),
        )

        try:
            val_font = ImageFont.truetype("bahnschrift.ttf", int(36 * scale))
            unit_font = ImageFont.truetype("bahnschrift.ttf", int(13 * scale))
            title_font = ImageFont.truetype("bahnschrift.ttf", int(14 * scale))
            sub_font = ImageFont.truetype("bahnschrift.ttf", int(10 * scale))
        except Exception:
            val_font = ImageFont.load_default()
            unit_font = ImageFont.load_default()
            title_font = ImageFont.load_default()
            sub_font = ImageFont.load_default()

        if self.current_val is None:
            val_str = "N/D"
        else:
            val_str = f"{self.current_val:.1f}" if self.is_float else f"{int(round(self.current_val))}"

        draw.text((cx, cy - (10 * scale)), val_str, font=val_font, fill=(255, 255, 255, 255), anchor="mm")
        draw.text((cx, cy + (22 * scale)), self.unit, font=unit_font, fill=(160, 165, 175, 255), anchor="mm")

        lbl_y = (self.size * scale) + (2 * scale)
        draw.text((cx, lbl_y), self.title, font=title_font, fill=self.arc_color + (255,), anchor="mm")
        draw.text((cx, lbl_y + (13 * scale)), self.subtitle, font=sub_font, fill=(130, 135, 145, 255), anchor="mm")

        final_img = img.resize((self.size, self.size + 20), Image.Resampling.LANCZOS)
        self.tk_img = ImageTk.PhotoImage(final_img)

        self.canvas.delete("all")
        self.canvas.create_image(self.size // 2, (self.size + 20) // 2, image=self.tk_img)
