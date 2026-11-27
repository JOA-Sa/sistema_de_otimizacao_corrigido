import customtkinter as ctk
from tkinter import messagebox
from ui.theme import AWTheme
from ui.async_frame import AsyncCTkFrame
from ui.fan_widget import FanAnimationWidget
from core.hardware_control import HardwareController


class GamerOCView(AsyncCTkFrame):
    def __init__(self, parent, hw: HardwareController):
        super().__init__(parent, fg_color="transparent")
        self.hw = hw
        self._is_active = False
        self._gpu_limits_initialized = False
        self._profile_apply_pending = False
        self._telemetry_after_id = None

        self._build_ui()

    def on_show(self):
        if self._is_active:
            return
        self._is_active = True
        self.fan_oc_interactive.start()
        self._refresh_telemetry()
        self._schedule_telemetry()

    def on_hide(self):
        self._is_active = False
        if self._telemetry_after_id is not None:
            try:
                self.after_cancel(self._telemetry_after_id)
            except Exception:
                pass
            self._telemetry_after_id = None
        self.fan_oc_interactive.stop()

    def _schedule_telemetry(self):
        if self._is_active and self._telemetry_after_id is None:
            self._telemetry_after_id = self.after(2000, self._telemetry_tick)

    def _telemetry_tick(self):
        self._telemetry_after_id = None
        if self._is_active:
            self._refresh_telemetry()
            self._schedule_telemetry()

    def _apply_gpu_limits(self, gpu):
        try:
            if gpu["vendor"] == "NVIDIA" and gpu["power_max_watts"] > 0:
                min_w = max(25, int(gpu["power_min_watts"]))
                max_w = max(min_w + 5, int(gpu["power_max_watts"]))
                cur_w = int(gpu["power_limit_watts"]) or max_w
                cur_w = max(min_w, min(cur_w, max_w))
                self.slider_pl.configure(from_=min_w, to=max_w, number_of_steps=max(1, max_w - min_w))
                self.slider_pl.set(cur_w)
                self.lbl_slider_pl_val.configure(text=f"{cur_w}W")
            self._gpu_limits_initialized = True
        except Exception:
            pass

    def _build_ui(self):
        header_frame = ctk.CTkFrame(self, fg_color="transparent")
        header_frame.pack(fill="x", padx=24, pady=(16, 10))

        title = ctk.CTkLabel(
            header_frame,
            text="Ventoinhas e temperatura",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=22, weight="bold"),
            text_color=AWTheme.TXT_PRIMARY,
        )
        title.pack(side="left")

        badge = ctk.CTkLabel(
            header_frame,
            text="Ajustes da GPU",
            font=ctk.CTkFont(family=AWTheme.FONT_CODE, size=10, weight="bold"),
            text_color=AWTheme.RED_ACCENT,
            fg_color="#3B0B13",
            corner_radius=4,
        )
        badge.pack(side="left", padx=(14, 0), pady=(4, 0), ipadx=8, ipady=2)

        main_scroll = ctk.CTkScrollableFrame(
            self,
            corner_radius=10,
            fg_color=AWTheme.BG_PANEL,
            border_width=1,
            border_color=AWTheme.BORDER_SUBTLE,
        )
        main_scroll.pack(fill="both", expand=True, padx=24, pady=(5, 16))

        gauge_container = ctk.CTkFrame(
            main_scroll,
            corner_radius=8,
            fg_color=AWTheme.BG_CARD,
            border_width=1,
            border_color=AWTheme.BORDER_SUBTLE,
        )
        gauge_container.pack(fill="x", padx=14, pady=(14, 12))

        ctk.CTkLabel(
            gauge_container,
            text="Dados da GPU em tempo real",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=14, weight="bold"),
            text_color=AWTheme.RED_ACCENT,
        ).pack(anchor="w", padx=20, pady=(16, 8))

        gauges_grid = ctk.CTkFrame(gauge_container, fg_color="transparent")
        gauges_grid.pack(fill="x", padx=16, pady=(0, 16))
        gauges_grid.grid_columnconfigure((0, 1, 2, 3), weight=1)

        t_core = ctk.CTkFrame(gauges_grid, fg_color=AWTheme.BG_CARD_INNER, corner_radius=6, border_width=1, border_color="#223044")
        t_core.grid(row=0, column=0, padx=5, pady=4, sticky="nsew")
        ctk.CTkLabel(t_core, text="Frequência do núcleo", font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=12, weight="bold"), text_color=AWTheme.TXT_SECONDARY).pack(padx=12, pady=(10, 0))
        self.lbl_core_clk = ctk.CTkLabel(t_core, text="-- MHz", font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=26, weight="bold"), text_color=AWTheme.AMBER_ACCENT)
        self.lbl_core_clk.pack(padx=12, pady=(0, 10))

        t_mem = ctk.CTkFrame(gauges_grid, fg_color=AWTheme.BG_CARD_INNER, corner_radius=6, border_width=1, border_color="#223044")
        t_mem.grid(row=0, column=1, padx=5, pady=4, sticky="nsew")
        ctk.CTkLabel(t_mem, text="Frequência da memória", font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=12, weight="bold"), text_color=AWTheme.TXT_SECONDARY).pack(padx=12, pady=(10, 0))
        self.lbl_mem_clk = ctk.CTkLabel(t_mem, text="-- MHz", font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=26, weight="bold"), text_color=AWTheme.GREEN_ACCENT)
        self.lbl_mem_clk.pack(padx=12, pady=(0, 10))

        t_temp = ctk.CTkFrame(gauges_grid, fg_color=AWTheme.BG_CARD_INNER, corner_radius=6, border_width=1, border_color="#223044")
        t_temp.grid(row=0, column=2, padx=5, pady=4, sticky="nsew")
        ctk.CTkLabel(t_temp, text="Temperatura da GPU", font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=12, weight="bold"), text_color=AWTheme.TXT_SECONDARY).pack(padx=12, pady=(10, 0))
        self.lbl_gpu_temp = ctk.CTkLabel(t_temp, text="-- °C", font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=26, weight="bold"), text_color=AWTheme.RED_ACCENT)
        self.lbl_gpu_temp.pack(padx=12, pady=(0, 10))

        t_fan = ctk.CTkFrame(gauges_grid, fg_color=AWTheme.BG_CARD_INNER, corner_radius=6, border_width=1, border_color="#223044")
        t_fan.grid(row=0, column=3, padx=5, pady=4, sticky="nsew")
        ctk.CTkLabel(t_fan, text="Ventoinha", font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=12, weight="bold"), text_color=AWTheme.TXT_SECONDARY).pack(padx=12, pady=(10, 0))
        self.lbl_fan_spd = ctk.CTkLabel(t_fan, text="-- %", font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=26, weight="bold"), text_color=AWTheme.CYAN_ACCENT)
        self.lbl_fan_spd.pack(padx=12, pady=(0, 10))

        sliders_card = ctk.CTkFrame(
            main_scroll,
            corner_radius=8,
            fg_color=AWTheme.BG_CARD,
            border_width=1,
            border_color=AWTheme.BORDER_SUBTLE,
        )
        sliders_card.pack(fill="x", padx=14, pady=(0, 12))

        ctk.CTkLabel(
            sliders_card,
            text="Ajustes de energia e ventoinhas",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=14, weight="bold"),
            text_color=AWTheme.CYAN_ACCENT,
        ).pack(anchor="w", padx=20, pady=(16, 4))

        fan_oc_composite = ctk.CTkFrame(sliders_card, fg_color=AWTheme.BG_CARD_INNER, corner_radius=8, border_width=1, border_color="#1E2838")
        fan_oc_composite.pack(fill="x", padx=18, pady=(8, 12))

        fan_display_left = ctk.CTkFrame(fan_oc_composite, fg_color="transparent")
        fan_display_left.pack(side="left", padx=20, pady=14)

        self.fan_oc_interactive = FanAnimationWidget(
            fan_display_left,
            size=92,
            blade_color=AWTheme.CYAN_RGB,
            ring_color=(0, 102, 119),
            bg_color=AWTheme.BG_CARD_INNER,
            initial_speed=50.0,
        )
        self.fan_oc_interactive.pack()

        ctk.CTkLabel(
            fan_display_left,
            text="Ventoinha do gabinete",
            font=ctk.CTkFont(family=AWTheme.FONT_BODY, size=11, weight="bold"),
            text_color=AWTheme.CYAN_ACCENT,
        ).pack(pady=(4, 0))

        sliders_right = ctk.CTkFrame(fan_oc_composite, fg_color="transparent")
        sliders_right.pack(side="left", fill="x", expand=True, padx=(10, 20), pady=12)

        fan_header = ctk.CTkFrame(sliders_right, fg_color="transparent")
        fan_header.pack(fill="x", pady=(2, 2))

        ctk.CTkLabel(
            fan_header,
            text="Velocidade das ventoinhas",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=11, weight="bold"),
            text_color=AWTheme.TXT_PRIMARY,
        ).pack(side="left")

        self.lbl_slider_fan_val = ctk.CTkLabel(
            fan_header,
            text="50%",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=15, weight="bold"),
            text_color=AWTheme.CYAN_ACCENT,
        )
        self.lbl_slider_fan_val.pack(side="right")

        self.slider_fan = ctk.CTkSlider(
            sliders_right,
            from_=30,
            to=100,
            number_of_steps=70,
            progress_color=AWTheme.CYAN_ACCENT,
            button_color=AWTheme.CYAN_ACCENT,
            command=self._on_fan_slider_change,
        )
        self.slider_fan.set(50)
        self.slider_fan.pack(fill="x", pady=(2, 10))

        pl_header = ctk.CTkFrame(sliders_right, fg_color="transparent")
        pl_header.pack(fill="x", pady=(2, 2))

        ctk.CTkLabel(
            pl_header,
            text="Limite de energia da GPU",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=11, weight="bold"),
            text_color=AWTheme.TXT_PRIMARY,
        ).pack(side="left")

        self.lbl_slider_pl_val = ctk.CTkLabel(
            pl_header,
            text="150W",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=15, weight="bold"),
            text_color=AWTheme.AMBER_ACCENT,
        )
        self.lbl_slider_pl_val.pack(side="right")

        self.slider_pl = ctk.CTkSlider(
            sliders_right,
            from_=30,
            to=350,
            number_of_steps=64,
            progress_color=AWTheme.AMBER_ACCENT,
            button_color=AWTheme.AMBER_ACCENT,
            command=self._on_pl_slider_change,
        )
        self.slider_pl.set(150)
        self.slider_pl.pack(fill="x", pady=(2, 6))

        self.btn_apply_oc = ctk.CTkButton(
            sliders_card,
            text="⚡ Aplicar ajustes de energia e ventoinhas",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=13, weight="bold"),
            height=44,
            corner_radius=6,
            fg_color="#331A00",
            hover_color="#4D2600",
            border_width=1,
            border_color=AWTheme.AMBER_ACCENT,
            text_color=AWTheme.AMBER_ACCENT,
            command=self._apply_manual_oc,
        )
        self.btn_apply_oc.pack(fill="x", padx=18, pady=(0, 16))

        profiles_card = ctk.CTkFrame(
            main_scroll,
            corner_radius=8,
            fg_color=AWTheme.BG_CARD,
            border_width=1,
            border_color=AWTheme.BORDER_SUBTLE,
        )
        profiles_card.pack(fill="x", padx=14, pady=(0, 14))

        ctk.CTkLabel(
            profiles_card,
            text="Perfis de desempenho",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=13, weight="bold"),
            text_color=AWTheme.CYAN_ACCENT,
        ).pack(anchor="w", padx=20, pady=(16, 10))

        grid_profiles = ctk.CTkFrame(profiles_card, fg_color="transparent")
        grid_profiles.pack(fill="x", padx=16, pady=(0, 14))
        grid_profiles.grid_columnconfigure((0, 1, 2, 3), weight=1)

        c_eco = ctk.CTkFrame(grid_profiles, corner_radius=6, fg_color=AWTheme.BG_CARD_INNER, border_width=1, border_color="#223044")
        c_eco.grid(row=0, column=0, padx=4, pady=4, sticky="nsew")
        ctk.CTkLabel(c_eco, text="Economia", font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=13, weight="bold"), text_color=AWTheme.TXT_PRIMARY).pack(padx=10, pady=(10, 2))
        ctk.CTkLabel(c_eco, text="Menor consumo e ruído", font=ctk.CTkFont(family=AWTheme.FONT_BODY, size=10), text_color=AWTheme.TXT_MUTED).pack(padx=10, pady=(0, 8))
        ctk.CTkButton(c_eco, text="Ativar", height=32, corner_radius=6, fg_color="#141E2B", hover_color="#1E2D40", command=lambda: self._apply_profile("silent")).pack(fill="x", padx=8, pady=(0, 10))

        c_bal = ctk.CTkFrame(grid_profiles, corner_radius=6, fg_color=AWTheme.BG_CARD_INNER, border_width=1, border_color="#223044")
        c_bal.grid(row=0, column=1, padx=4, pady=4, sticky="nsew")
        ctk.CTkLabel(c_bal, text="Equilibrado", font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=13, weight="bold"), text_color=AWTheme.TXT_PRIMARY).pack(padx=10, pady=(10, 2))
        ctk.CTkLabel(c_bal, text="Uso diário", font=ctk.CTkFont(family=AWTheme.FONT_BODY, size=10), text_color=AWTheme.TXT_MUTED).pack(padx=10, pady=(0, 8))
        ctk.CTkButton(c_bal, text="Ativar", height=32, corner_radius=6, fg_color="#141E2B", hover_color="#1E2D40", command=lambda: self._apply_profile("balanced")).pack(fill="x", padx=8, pady=(0, 10))

        c_gamer = ctk.CTkFrame(grid_profiles, corner_radius=6, fg_color=AWTheme.BG_CARD_INNER, border_width=1, border_color=AWTheme.AMBER_ACCENT)
        c_gamer.grid(row=0, column=2, padx=4, pady=4, sticky="nsew")
        ctk.CTkLabel(c_gamer, text="Desempenho", font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=13, weight="bold"), text_color=AWTheme.AMBER_ACCENT).pack(padx=10, pady=(10, 2))
        ctk.CTkLabel(c_gamer, text="Ventoinhas mais rápidas", font=ctk.CTkFont(family=AWTheme.FONT_BODY, size=10), text_color=AWTheme.AMBER_ACCENT).pack(padx=10, pady=(0, 8))
        ctk.CTkButton(c_gamer, text="Ativar", height=32, corner_radius=6, fg_color="#4D2600", hover_color="#663300", text_color=AWTheme.AMBER_ACCENT, command=lambda: self._apply_profile("gamer")).pack(fill="x", padx=8, pady=(0, 10))

        c_turbo = ctk.CTkFrame(grid_profiles, corner_radius=6, fg_color=AWTheme.BG_CARD_INNER, border_width=1, border_color=AWTheme.RED_ACCENT)
        c_turbo.grid(row=0, column=3, padx=4, pady=4, sticky="nsew")
        ctk.CTkLabel(c_turbo, text="Máximo", font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=13, weight="bold"), text_color=AWTheme.RED_ACCENT).pack(padx=10, pady=(10, 2))
        ctk.CTkLabel(c_turbo, text="Ventoinhas a 100%", font=ctk.CTkFont(family=AWTheme.FONT_BODY, size=10), text_color=AWTheme.RED_ACCENT).pack(padx=10, pady=(0, 8))
        ctk.CTkButton(c_turbo, text="Ativar", height=32, corner_radius=6, fg_color=AWTheme.RED_DARK, hover_color="#66101B", text_color=AWTheme.RED_ACCENT, command=lambda: self._apply_profile("turbo")).pack(fill="x", padx=8, pady=(0, 10))

        self.lbl_profile_feedback = ctk.CTkLabel(
            profiles_card,
            text="",
            font=ctk.CTkFont(family=AWTheme.FONT_CODE, size=11),
            text_color=AWTheme.GREEN_ACCENT,
        )
        self.lbl_profile_feedback.pack(anchor="w", padx=20, pady=(0, 14))

    def _apply_profile(self, profile: str):
        if self._profile_apply_pending:
            return

        if profile == "silent":
            self.fan_oc_interactive.set_speed_level(25)
            self.fan_oc_interactive.update_palette(AWTheme.CYAN_RGB, (0, 68, 85))
            self.slider_fan.set(30)
            self.lbl_slider_fan_val.configure(text="30%")
        elif profile == "balanced":
            self.fan_oc_interactive.set_speed_level(50)
            self.fan_oc_interactive.update_palette(AWTheme.CYAN_RGB, (0, 85, 102))
            self.slider_fan.set(50)
            self.lbl_slider_fan_val.configure(text="50%")
        elif profile == "gamer":
            self.fan_oc_interactive.set_speed_level(80)
            self.fan_oc_interactive.update_palette(AWTheme.AMBER_RGB, (102, 51, 0))
            self.slider_fan.set(80)
            self.lbl_slider_fan_val.configure(text="80%")
        elif profile == "turbo":
            self.fan_oc_interactive.set_speed_level(100)
            self.fan_oc_interactive.update_palette(AWTheme.RED_RGB, (102, 16, 27))
            self.slider_fan.set(100)
            self.lbl_slider_fan_val.configure(text="100%")

        self._profile_apply_pending = True
        self.lbl_profile_feedback.configure(
            text="Aplicando perfil...", text_color=AWTheme.CYAN_ACCENT
        )
        started = self.run_in_background(
            lambda: self.hw.set_fan_and_power_profile(profile),
            lambda ok: self._on_profile_applied(profile, ok),
            self._on_profile_error,
            key="power_profile",
        )
        if not started:
            self._on_profile_error(RuntimeError("A tarefa já está em andamento."))

    def _on_profile_applied(self, profile, ok):
        self._profile_apply_pending = False
        desc = {
            "silent": "Perfil Economia ativado · menor consumo e ruído.",
            "balanced": "Perfil Equilibrado ativado.",
            "gamer": "Perfil Desempenho ativado · ventoinhas mais rápidas.",
            "turbo": "Perfil Máximo ativado · ventoinhas a 100%.",
        }
        if ok:
            self.lbl_profile_feedback.configure(
                text=desc.get(profile, "Perfil ativado."),
                text_color=AWTheme.GREEN_ACCENT,
            )
        else:
            self.lbl_profile_feedback.configure(
                text="O Windows aplicou as configurações disponíveis para este dispositivo.",
                text_color=AWTheme.CYAN_ACCENT,
            )

    def _on_profile_error(self, _error):
        self._profile_apply_pending = False
        self.lbl_profile_feedback.configure(
            text="Não foi possível aplicar o perfil.", text_color=AWTheme.RED_ACCENT
        )

    def _on_fan_slider_change(self, val):
        pct = int(val)
        self.lbl_slider_fan_val.configure(text=f"{pct}%")
        self.fan_oc_interactive.set_speed_level(pct)
        if pct >= 80:
            self.fan_oc_interactive.update_palette(AWTheme.RED_RGB, (102, 16, 27))
        elif pct >= 60:
            self.fan_oc_interactive.update_palette(AWTheme.AMBER_RGB, (102, 51, 0))
        else:
            self.fan_oc_interactive.update_palette(AWTheme.CYAN_RGB, (0, 102, 119))

    def _on_pl_slider_change(self, val):
        self.lbl_slider_pl_val.configure(text=f"{int(val)}W")

    def _apply_manual_oc(self):
        watts = int(self.slider_pl.get())
        if self.hw.has_nvidia:
            self.btn_apply_oc.configure(text="Aplicando...", state="disabled")
            started = self.run_in_background(
                lambda: self.hw.set_nvidia_power_limit(watts),
                lambda ok: self._on_manual_oc_done(watts, ok),
                lambda error: self._on_manual_oc_error(error),
                key="manual_overclock",
            )
            if not started:
                self._on_manual_oc_error(
                    RuntimeError("A tarefa já está em andamento.")
                )
        else:
            messagebox.showinfo(
                "Ajuste aplicado",
                "Em GPUs integradas Intel ou AMD, a ventoinha e a energia seguem as opções disponíveis no plano de energia do Windows.",
            )

    def _refresh_telemetry(self):
        if not self._is_active:
            return

        started = self.run_in_background(
            self.hw.get_gpu_info,
            self._apply_telemetry,
            self._on_telemetry_error,
            key="gpu_telemetry",
        )
        if not started:
            return

    def _apply_telemetry(self, gpu):
        if not self._is_active:
            return

        if gpu["vendor"] == "NVIDIA":
            self.lbl_gpu_temp.configure(text=f"{gpu['temp_c']} °C")
            fan_txt = f"{gpu['fan_pct']}%" if gpu["fan_pct"] >= 0 else "Automático"
            self.lbl_fan_spd.configure(text=fan_txt)
            self.lbl_mem_clk.configure(text=f"{gpu['mem_clock_mhz']} MHz")
            self.lbl_core_clk.configure(text=f"{gpu['gpu_clock_mhz']} MHz")
        else:
            self.lbl_gpu_temp.configure(text="N/D")
            self.lbl_fan_spd.configure(text="Automático")
            self.lbl_mem_clk.configure(text=f"{int(gpu['mem_total_mb'])} MB de vídeo")
            self.lbl_core_clk.configure(text="Dinâmico")

        if not self._gpu_limits_initialized:
            self._apply_gpu_limits(gpu)

    def _on_telemetry_error(self, _error):
        return

    def _on_manual_oc_done(self, watts, ok):
        self.btn_apply_oc.configure(
            text="⚡ Aplicar ajustes de energia e ventoinhas",
            state="normal",
        )
        if ok:
            messagebox.showinfo(
                "Sucesso", f"Limite de energia da GPU ajustado para {watts} W."
            )
        else:
            messagebox.showwarning(
                "Aviso",
                "O driver não permite alterar diretamente o limite de energia desta GPU. Isso é comum em placas de notebooks.",
            )

    def _on_manual_oc_error(self, _error):
        self.btn_apply_oc.configure(
            text="⚡ Aplicar ajustes de energia e ventoinhas",
            state="normal",
        )
        messagebox.showwarning(
            "Aviso", "Não foi possível aplicar o limite de energia da GPU."
        )

    def destroy(self):
        self.on_hide()
        super().destroy()
