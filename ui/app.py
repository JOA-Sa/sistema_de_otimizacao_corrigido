import customtkinter as ctk
from ui.theme import AWTheme
from core.memory_cleaner import WinMemoryCleanerNative
from core.hardware_control import HardwareController

from ui.views.dashboard_view import DashboardView
from ui.views.boot_usb_view import BootUSBView


class MainWindow(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Otimizador Pro — Desempenho e manutenção")
        self.geometry("1280x780")
        self.minsize(1024, 680)

        ctk.set_appearance_mode("Dark")

        self.memory_cleaner = WinMemoryCleanerNative()
        self.hardware_controller = HardwareController()

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)

        self._build_sidebar()
        self._build_content_area()

        self.views = {}
        self.current_view = None
        self._navigate_to("dashboard")

    def _build_sidebar(self):
        self.sidebar_frame = ctk.CTkFrame(
            self,
            width=260,
            corner_radius=0,
            fg_color=AWTheme.BG_SIDEBAR,
            border_width=1,
            border_color=AWTheme.BORDER_SUBTLE,
        )
        self.sidebar_frame.grid(row=0, column=0, sticky="nsew")
        self.sidebar_frame.grid_rowconfigure(8, weight=1)

        brand_frame = ctk.CTkFrame(self.sidebar_frame, fg_color="transparent")
        brand_frame.grid(row=0, column=0, padx=22, pady=(26, 16), sticky="w")

        lbl_logo = ctk.CTkLabel(
            brand_frame,
            text="⚡ Otimizador Pro",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=18, weight="bold"),
            text_color=AWTheme.TXT_PRIMARY,
        )
        lbl_logo.pack(anchor="w")

        lbl_sub = ctk.CTkLabel(
            brand_frame,
            text="Desempenho do computador",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=9, weight="bold"),
            text_color=AWTheme.ORANGE_ACCENT,
        )
        lbl_sub.pack(anchor="w", pady=(2, 0))

        sep = ctk.CTkFrame(self.sidebar_frame, height=1, fg_color=AWTheme.BORDER_SUBTLE)
        sep.grid(row=1, column=0, padx=18, pady=(0, 16), sticky="ew")

        self.nav_buttons = {}

        nav_items = [
            ("dashboard", "⚡  Desempenho e manutenção"),
            ("boot_usb", "💿  Criar pendrive do Windows"),
        ]

        for idx, (view_id, label_text) in enumerate(nav_items, start=2):
            btn = ctk.CTkButton(
                self.sidebar_frame,
                text=label_text,
                anchor="w",
                font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=13, weight="bold"),
                height=48,
                corner_radius=10,
                fg_color="transparent",
                text_color=AWTheme.TXT_SECONDARY,
                hover_color="#1E2024",
                border_spacing=12,
                command=lambda v=view_id: self._navigate_to(v),
            )
            btn.grid(row=idx, column=0, padx=14, pady=3, sticky="ew")
            self.nav_buttons[view_id] = btn

        footer_frame = ctk.CTkFrame(
            self.sidebar_frame,
            fg_color=AWTheme.BG_CARD_INNER,
            corner_radius=6,
            border_width=1,
            border_color=AWTheme.BORDER_SUBTLE,
        )
        footer_frame.grid(row=9, column=0, padx=14, pady=18, sticky="s")

        lbl_status = ctk.CTkLabel(
            footer_frame,
            text="Windows\n64 bits",
            font=ctk.CTkFont(family=AWTheme.FONT_CODE, size=9),
            text_color=AWTheme.TXT_SECONDARY,
            justify="center",
        )
        lbl_status.pack(padx=14, pady=10)

    def _build_content_area(self):
        self.content_container = ctk.CTkFrame(
            self,
            corner_radius=0,
            fg_color=AWTheme.BG_ROOT,
        )
        self.content_container.grid(row=0, column=1, sticky="nsew")

    def _navigate_to(self, view_id: str):
        for vid, btn in self.nav_buttons.items():
            if vid == view_id:
                btn.configure(
                    fg_color="#29241F",
                    hover_color="#332B23",
                    text_color=AWTheme.ORANGE_ACCENT,
                    border_width=0,
                )
            else:
                btn.configure(
                    fg_color="transparent",
                    hover_color="#181A1D",
                    text_color=AWTheme.TXT_SECONDARY,
                    border_width=0,
                )

        if self.current_view is not None and self.current_view is self.views.get(view_id):
            return

        if self.current_view is not None:
            on_hide = getattr(self.current_view, "on_hide", None)
            if on_hide:
                on_hide()
            self.current_view.pack_forget()

        if view_id not in self.views:
            if view_id == "dashboard":
                view = DashboardView(self.content_container, self.memory_cleaner, self.hardware_controller)
            elif view_id == "boot_usb":
                view = BootUSBView(self.content_container)
            else:
                return
            self.views[view_id] = view

        self.current_view = self.views[view_id]
        self.current_view.pack(fill="both", expand=True)
        on_show = getattr(self.current_view, "on_show", None)
        if on_show:
            on_show()
