import math
import tkinter as tk
from PIL import Image, ImageDraw, ImageTk
import customtkinter as ctk


def _to_rgb_tuple(color) -> tuple:
    if isinstance(color, tuple) and len(color) >= 3:
        return (int(color[0]), int(color[1]), int(color[2]))
    if isinstance(color, str) and color.startswith("#") and len(color) >= 7:
        return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))
    return (0, 229, 255)


class FanAnimationWidget(ctk.CTkFrame):
    """Ventoinha Gamer com pre-renderizacao em memoria e anti-aliasing."""

    def __init__(
        self,
        parent,
        size: int = 120,
        blade_color=(0, 240, 255),
        ring_color=(0, 180, 210),
        hub_color=(18, 24, 34),
        bg_color: str = "#0D131C",
        num_blades: int = 9,
        num_frames: int = 36,
        initial_speed: float = 50.0,
        **kwargs
    ):
        super().__init__(parent, fg_color="transparent", width=size, height=size, **kwargs)
        self.size = size
        self.blade_color = _to_rgb_tuple(blade_color)
        self.ring_color = _to_rgb_tuple(ring_color)
        self.hub_color = _to_rgb_tuple(hub_color)
        self.bg_color = bg_color
        self.num_blades = num_blades
        self.num_frames = num_frames
        self.frame_idx = 0
        self.interval_ms = 25
        self.step_speed = 1
        self.is_running = True
        self._after_id = None

        self.canvas = tk.Canvas(
            self,
            width=size,
            height=size,
            bg=bg_color,
            highlightthickness=0,
        )
        self.canvas.pack(fill="both", expand=True)

        self.frames = self._pre_render_frames()
        self.img_item = self.canvas.create_image(size // 2, size // 2, image=self.frames[0])

        self.set_speed_level(initial_speed)
        self._animate()

    def _generate_base_fan_image(self) -> Image.Image:
        scale = 3
        dim = self.size * scale
        img = Image.new("RGBA", (dim, dim), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        cx, cy = dim / 2, dim / 2
        outer_r = (dim / 2) - (8 * scale)
        hub_r = outer_r * 0.32
        blade_r = outer_r * 0.94

        draw.ellipse(
            [cx - outer_r, cy - outer_r, cx + outer_r, cy + outer_r],
            outline=self.ring_color + (255,),
            width=int(3 * scale),
        )
        inner_ring_r = outer_r - (3 * scale)
        draw.ellipse(
            [cx - inner_ring_r, cy - inner_ring_r, cx + inner_ring_r, cy + inner_ring_r],
            outline=self.ring_color + (100,),
            width=int(2 * scale),
        )

        blade_step = 360.0 / self.num_blades
        for i in range(self.num_blades):
            base_angle = i * blade_step
            rad_base = math.radians(base_angle)

            p1_r = hub_r * 0.92
            p1_a = rad_base - 0.22
            p1 = (cx + p1_r * math.cos(p1_a), cy + p1_r * math.sin(p1_a))

            p2_r = blade_r * 0.65
            p2_a = rad_base + 0.15
            p2 = (cx + p2_r * math.cos(p2_a), cy + p2_r * math.sin(p2_a))

            p3_r = blade_r
            p3_a = rad_base + 0.52
            p3 = (cx + p3_r * math.cos(p3_a), cy + p3_r * math.sin(p3_a))

            p4_r = blade_r * 0.96
            p4_a = rad_base + 0.72
            p4 = (cx + p4_r * math.cos(p4_a), cy + p4_r * math.sin(p4_a))

            p5_r = blade_r * 0.60
            p5_a = rad_base + 0.45
            p5 = (cx + p5_r * math.cos(p5_a), cy + p5_r * math.sin(p5_a))

            p6_r = hub_r * 0.95
            p6_a = rad_base + 0.18
            p6 = (cx + p6_r * math.cos(p6_a), cy + p6_r * math.sin(p6_a))

            draw.polygon(
                [p1, p2, p3, p4, p5, p6],
                fill=self.blade_color + (225,),
                outline=self.ring_color + (255,),
            )

            p_highlight = [
                p1, p2, p3,
                (p3[0] * 0.9 + cx * 0.1, p3[1] * 0.9 + cy * 0.1),
                p6,
            ]
            draw.polygon(p_highlight, fill=self.blade_color + (255,))

        draw.ellipse(
            [cx - hub_r, cy - hub_r, cx + hub_r, cy + hub_r],
            fill=self.hub_color + (255,),
            outline=self.ring_color + (255,),
            width=int(2.5 * scale),
        )

        core_r = hub_r * 0.60
        draw.ellipse(
            [cx - core_r, cy - core_r, cx + core_r, cy + core_r],
            fill=(10, 14, 20, 255),
            outline=self.blade_color + (200,),
            width=int(1.5 * scale),
        )

        glow_r = core_r * 0.40
        draw.ellipse(
            [cx - glow_r, cy - glow_r, cx + glow_r, cy + glow_r],
            fill=self.blade_color + (255,),
            outline=None,
        )

        return img.resize((self.size, self.size), Image.Resampling.LANCZOS)

    def _pre_render_frames(self):
        base_img = self._generate_base_fan_image()
        frames = []
        angle_step = 360.0 / self.num_frames

        for i in range(self.num_frames):
            angle = -(i * angle_step)
            rotated = base_img.rotate(angle, resample=Image.Resampling.BICUBIC)
            frames.append(ImageTk.PhotoImage(rotated))

        return frames

    def set_speed_level(self, percent: float):
        pct = max(10.0, min(float(percent), 100.0))
        if pct <= 35:
            self.interval_ms = 40
            self.step_speed = 1
        elif pct <= 65:
            self.interval_ms = 28
            self.step_speed = 1
        elif pct <= 85:
            self.interval_ms = 20
            self.step_speed = 1
        else:
            self.interval_ms = 16
            self.step_speed = 2

    def update_palette(self, blade_color, ring_color=None):
        self.blade_color = _to_rgb_tuple(blade_color)
        if ring_color is not None:
            self.ring_color = _to_rgb_tuple(ring_color)
        self.frames = self._pre_render_frames()

    def _animate(self):
        self._after_id = None
        if not self.is_running:
            return

        self.frame_idx = (self.frame_idx + self.step_speed) % self.num_frames
        self.canvas.itemconfig(self.img_item, image=self.frames[self.frame_idx])
        self._after_id = self.after(self.interval_ms, self._animate)

    def start(self):
        if self.is_running:
            return
        self.is_running = True
        self._animate()

    def stop(self):
        self.is_running = False
        if self._after_id is not None:
            try:
                self.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None

    def destroy(self):
        self.stop()
        super().destroy()
