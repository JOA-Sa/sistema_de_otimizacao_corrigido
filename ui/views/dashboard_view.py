import time

import customtkinter as ctk
import psutil
from ui.theme import AWTheme
from ui.async_frame import AsyncCTkFrame
from ui.circular_gauge import CircularGaugeWidget
from ui.live_chart import LiveChartCard
from core.memory_cleaner import get_ram_status, WinMemoryCleanerNative
from core.hardware_control import HardwareController
from ui.views.memory_view import MemoryView
from ui.views.disk_view import DiskView


class DashboardView(AsyncCTkFrame):
    """Cockpit Unificado de Visao Geral, Telemetria e Overclock."""

    _TELEMETRY_INTERVAL_MS = 1000
    _PROCESS_REFRESH_SECONDS = 5

    def __init__(self, parent, cleaner: WinMemoryCleanerNative, hw: HardwareController):
        super().__init__(parent, fg_color="transparent")
        self.cleaner = cleaner
        self.hw = hw
        self._is_active = False
        self.active_mode = "Desempenho"
        self._gpu_limits_initialized = False
        self._profile_apply_pending = False
        self._last_disk_io = None
        self._last_disk_sample_at = None
        self._last_process_sample_at = 0.0
        self._process_cache = []
        self._telemetry_after_id = None
        self.memory_section = None
        self.disk_section = None

        psutil.cpu_percent(interval=None)

        self._build_ui()

    def on_show(self):
        if self._is_active:
            return
        self._is_active = True
        self.memory_section.on_show()
        self._update_telemetry()
        self._schedule_telemetry()

    def on_hide(self):
        self._is_active = False
        if self.memory_section is not None:
            self.memory_section.on_hide()
        if self._telemetry_after_id is not None:
            try:
                self.after_cancel(self._telemetry_after_id)
            except Exception:
                pass
            self._telemetry_after_id = None

    def _schedule_telemetry(self):
        if self._is_active and self._telemetry_after_id is None:
            self._telemetry_after_id = self.after(
                self._TELEMETRY_INTERVAL_MS, self._telemetry_tick
            )

    def _telemetry_tick(self):
        self._telemetry_after_id = None
        if self._is_active:
            self._update_telemetry()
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
                self.lbl_pl_slider_val.configure(text=f"{cur_w}W")
            self._gpu_limits_initialized = True
        except Exception:
            pass

    def _build_ui(self):
        main_scroll = ctk.CTkScrollableFrame(self, corner_radius=0, fg_color=AWTheme.BG_ROOT)
        main_scroll.pack(fill="both", expand=True, padx=20, pady=16)

        top_bar = ctk.CTkFrame(
            main_scroll,
            fg_color=AWTheme.BG_PANEL,
            corner_radius=10,
            border_width=1,
            border_color=AWTheme.BORDER_SUBTLE,
        )
        top_bar.pack(fill="x", pady=(0, 16))

        inner_top = ctk.CTkFrame(top_bar, fg_color="transparent")
        inner_top.pack(fill="x", padx=20, pady=14)

        active_box = ctk.CTkFrame(inner_top, fg_color="transparent")
        active_box.pack(side="left")

        ctk.CTkLabel(
            active_box,
            text="Modo ativo",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=18, weight="bold"),
            text_color=AWTheme.TXT_PRIMARY,
        ).pack(side="left")

        ctk.CTkLabel(
            active_box,
            text="  |  ",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=18),
            text_color=AWTheme.TXT_MUTED,
        ).pack(side="left")

        self.lbl_profile_title = ctk.CTkLabel(
            active_box,
            text="Alto desempenho",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=16, weight="bold"),
            text_color=AWTheme.ORANGE_ACCENT,
        )
        self.lbl_profile_title.pack(side="left")

        modes_box = ctk.CTkFrame(inner_top, fg_color="transparent")
        modes_box.pack(side="right")

        self.mode_buttons = {}
        modes = [
            ("Silencioso", "silent"),
            ("Equilibrado", "balanced"),
            ("Desempenho", "gamer"),
            ("Máximo", "turbo"),
        ]

        for label_text, mode_key in modes:
            btn = ctk.CTkButton(
                modes_box,
                text=label_text,
                font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=12, weight="bold"),
                height=32,
                corner_radius=8,
                fg_color="transparent",
                text_color=AWTheme.TXT_SECONDARY,
                hover_color="#24262C",
                command=lambda m_lbl=label_text, m_key=mode_key: self._on_mode_select(m_lbl, m_key),
            )
            btn.pack(side="left", padx=4)
            self.mode_buttons[label_text] = btn

        gauges_panel = ctk.CTkFrame(
            main_scroll,
            corner_radius=12,
            fg_color=AWTheme.BG_PANEL,
            border_width=1,
            border_color=AWTheme.BORDER_SUBTLE,
        )
        activity_panel = ctk.CTkFrame(main_scroll, fg_color="transparent")
        activity_panel.pack(fill="x", pady=(0, 16))

        activity_header = ctk.CTkFrame(activity_panel, fg_color="transparent")
        activity_header.pack(fill="x", padx=2, pady=(0, 8))

        ctk.CTkLabel(
            activity_header,
            text="Atividade em tempo real",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=16, weight="bold"),
            text_color=AWTheme.TXT_PRIMARY,
        ).pack(side="left")

        self.lbl_live_status = ctk.CTkLabel(
            activity_header,
            text="● AO VIVO · aguardando leituras",
            font=ctk.CTkFont(family=AWTheme.FONT_BODY, size=11, weight="bold"),
            text_color=AWTheme.GREEN_ACCENT,
        )
        self.lbl_live_status.pack(side="right")

        charts_grid = ctk.CTkFrame(activity_panel, fg_color="transparent")
        charts_grid.pack(fill="x")
        charts_grid.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="live-charts")

        self.chart_cpu = LiveChartCard(charts_grid, "Processador", AWTheme.GREEN_ACCENT)
        self.chart_cpu.grid(row=0, column=0, padx=(0, 6), sticky="nsew")

        self.chart_gpu = LiveChartCard(charts_grid, "Placa de vídeo", AWTheme.CYAN_ACCENT)
        self.chart_gpu.grid(row=0, column=1, padx=6, sticky="nsew")

        self.chart_memory = LiveChartCard(charts_grid, "Memória RAM", AWTheme.YELLOW_ACCENT)
        self.chart_memory.grid(row=0, column=2, padx=6, sticky="nsew")

        self.chart_disk = LiveChartCard(
            charts_grid,
            "Disco",
            AWTheme.ORANGE_ACCENT,
            fixed_scale=None,
            detail="Leitura e gravação · MB/s",
        )
        self.chart_disk.grid(row=0, column=3, padx=(6, 0), sticky="nsew")

        gauges_panel.pack(fill="x", pady=(0, 16))

        gauges_row = ctk.CTkFrame(gauges_panel, fg_color="transparent")
        gauges_row.pack(fill="x", padx=16, pady=20)
        gauges_row.grid_columnconfigure((0, 1, 2, 3), weight=1)

        self.gauge_cpu = CircularGaugeWidget(
            gauges_row,
            size=165,
            title="CPU",
            subtitle="Uso",
            unit="%",
            arc_color=AWTheme.GREEN_RGB,
            bg_color=AWTheme.BG_PANEL,
            min_val=0,
            max_val=100,
            current_val=None,
            is_float=True,
        )
        self.gauge_cpu.grid(row=0, column=0, padx=8, pady=4)

        self.gauge_gpu = CircularGaugeWidget(
            gauges_row,
            size=165,
            title="GPU",
            subtitle="Uso",
            unit="%",
            arc_color=(0, 220, 140),
            bg_color=AWTheme.BG_PANEL,
            min_val=0,
            max_val=100,
            current_val=None,
            is_float=True,
        )
        self.gauge_gpu.grid(row=0, column=1, padx=8, pady=4)

        self.gauge_mem = CircularGaugeWidget(
            gauges_row,
            size=165,
            title="Memória",
            subtitle="Uso",
            unit="GB",
            arc_color=AWTheme.YELLOW_RGB,
            bg_color=AWTheme.BG_PANEL,
            min_val=0,
            max_val=16,
            current_val=None,
            is_float=True,
        )
        self.gauge_mem.grid(row=0, column=2, padx=8, pady=4)

        self.gauge_fan = CircularGaugeWidget(
            gauges_row,
            size=165,
            title="Ventoinha",
            subtitle="Velocidade",
            unit="%",
            arc_color=AWTheme.ORANGE_RGB,
            bg_color=AWTheme.BG_PANEL,
            min_val=0,
            max_val=100,
            current_val=None,
        )
        self.gauge_fan.grid(row=0, column=3, padx=8, pady=4)

        self._add_section_heading(main_scroll, "Desempenho e hardware")
        control_card = ctk.CTkFrame(
            main_scroll,
            corner_radius=12,
            fg_color=AWTheme.BG_PANEL,
            border_width=1,
            border_color=AWTheme.BORDER_SUBTLE,
        )
        control_card.pack(fill="x", pady=(0, 16))

        self.dynamic_content = ctk.CTkFrame(control_card, fg_color="transparent")
        self.dynamic_content.pack(fill="x", padx=20, pady=18)

        self._build_perf_subpanel()
        self._build_oc_subpanel()
        self.panel_perf.pack(fill="x", pady=(0, 12))
        self._add_section_heading(self.dynamic_content, "Ventoinhas e temperatura")
        self.panel_oc.pack(fill="x")

        self._highlight_mode_button("Desempenho")

        self._add_section_heading(main_scroll, "Memória RAM")
        self.memory_section = MemoryView(main_scroll, self.cleaner, embedded=True)
        self.memory_section.pack(fill="x")

        self._add_section_heading(main_scroll, "Limpeza de armazenamento")
        self.disk_section = DiskView(main_scroll, embedded=True)
        self.disk_section.pack(fill="x")

    @staticmethod
    def _add_section_heading(parent, title):
        heading = ctk.CTkFrame(parent, fg_color="transparent")
        heading.pack(fill="x", padx=2, pady=(8, 10))

        ctk.CTkLabel(
            heading,
            text=title,
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=15, weight="bold"),
            text_color=AWTheme.TXT_PRIMARY,
        ).pack(side="left")

        ctk.CTkFrame(heading, height=1, fg_color=AWTheme.BORDER_SUBTLE).pack(
            side="left", fill="x", expand=True, padx=(12, 0), pady=(5, 0)
        )

    def _build_perf_subpanel(self):
        self.panel_perf = ctk.CTkFrame(self.dynamic_content, fg_color="transparent")

        grid = ctk.CTkFrame(self.panel_perf, fg_color="transparent")
        grid.pack(fill="x", pady=4)
        grid.grid_columnconfigure(0, weight=1)

        info_box = ctk.CTkFrame(
            grid,
            fg_color=AWTheme.BG_CARD_INNER,
            corner_radius=8,
            border_width=1,
            border_color=AWTheme.BORDER_SUBTLE,
        )
        info_box.grid(row=0, column=0, sticky="nsew")

        ctk.CTkLabel(
            info_box,
            text="Hardware em tempo real",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=11, weight="bold"),
            text_color=AWTheme.TXT_SECONDARY,
        ).pack(anchor="w", padx=16, pady=(12, 4))

        self.lbl_cpu_detail = ctk.CTkLabel(
            info_box,
            text="Processador: -- GHz  •  -- núcleos",
            font=ctk.CTkFont(family=AWTheme.FONT_CODE, size=11),
            text_color=AWTheme.TXT_PRIMARY,
        )
        self.lbl_cpu_detail.pack(anchor="w", padx=16, pady=2)

        self.lbl_gpu_detail = ctk.CTkLabel(
            info_box,
            text="GPU: detectando dispositivo gráfico...",
            font=ctk.CTkFont(family=AWTheme.FONT_CODE, size=11),
            text_color=AWTheme.TXT_PRIMARY,
        )
        self.lbl_gpu_detail.pack(anchor="w", padx=16, pady=(2, 12))

        ctk.CTkLabel(
            info_box,
            text="Processos mais ativos",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=11, weight="bold"),
            text_color=AWTheme.TXT_SECONDARY,
        ).pack(anchor="w", padx=16, pady=(0, 4))

        self.process_rows = []
        for _ in range(5):
            process_row = ctk.CTkFrame(info_box, fg_color="transparent")
            process_row.pack(fill="x", padx=16, pady=2)
            process_row.grid_columnconfigure(0, weight=1)

            name_label = ctk.CTkLabel(
                process_row,
                text="Aguardando processos...",
                font=ctk.CTkFont(family=AWTheme.FONT_BODY, size=10),
                text_color=AWTheme.TXT_PRIMARY,
                anchor="w",
            )
            name_label.grid(row=0, column=0, sticky="ew")

            usage_label = ctk.CTkLabel(
                process_row,
                text="CPU — · RAM —",
                font=ctk.CTkFont(family=AWTheme.FONT_CODE, size=9),
                text_color=AWTheme.TXT_SECONDARY,
                anchor="e",
            )
            usage_label.grid(row=0, column=1, sticky="e", padx=(10, 0))
            self.process_rows.append((name_label, usage_label))

    def _build_oc_subpanel(self):
        self.panel_oc = ctk.CTkFrame(self.dynamic_content, fg_color="transparent")

        gpu_stats = ctk.CTkFrame(
            self.panel_oc,
            fg_color=AWTheme.BG_CARD_INNER,
            corner_radius=8,
            border_width=1,
            border_color=AWTheme.BORDER_SUBTLE,
        )
        gpu_stats.pack(fill="x", pady=(4, 8))
        gpu_stats.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="gpu-details")

        gpu_metrics = [
            ("Frequência do núcleo", "lbl_core_clk", "-- MHz", AWTheme.AMBER_ACCENT),
            ("Frequência da memória", "lbl_mem_clk", "-- MHz", AWTheme.GREEN_ACCENT),
            ("Temperatura da GPU", "lbl_gpu_temp", "-- °C", AWTheme.RED_ACCENT),
            ("Ventoinha", "lbl_fan_spd", "-- %", AWTheme.CYAN_ACCENT),
        ]
        for column, (title, attr_name, initial_value, color) in enumerate(gpu_metrics):
            metric = ctk.CTkFrame(gpu_stats, fg_color="transparent")
            metric.grid(row=0, column=column, padx=6, pady=10, sticky="nsew")
            ctk.CTkLabel(
                metric,
                text=title,
                font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=10, weight="bold"),
                text_color=AWTheme.TXT_SECONDARY,
            ).pack(pady=(2, 0))
            value_label = ctk.CTkLabel(
                metric,
                text=initial_value,
                font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=20, weight="bold"),
                text_color=color,
            )
            value_label.pack(pady=(0, 2))
            setattr(self, attr_name, value_label)

        oc_box = ctk.CTkFrame(
            self.panel_oc,
            fg_color=AWTheme.BG_CARD_INNER,
            corner_radius=8,
            border_width=1,
            border_color=AWTheme.BORDER_SUBTLE,
        )
        oc_box.pack(fill="x", pady=4)

        fan_row = ctk.CTkFrame(oc_box, fg_color="transparent")
        fan_row.pack(fill="x", padx=18, pady=(14, 4))

        ctk.CTkLabel(
            fan_row,
            text="Velocidade das ventoinhas",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=11, weight="bold"),
            text_color=AWTheme.TXT_PRIMARY,
        ).pack(side="left")

        self.lbl_fan_slider_val = ctk.CTkLabel(
            fan_row,
            text="50%",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=14, weight="bold"),
            text_color=AWTheme.ORANGE_ACCENT,
        )
        self.lbl_fan_slider_val.pack(side="right")

        self.slider_fan = ctk.CTkSlider(
            oc_box,
            from_=30,
            to=100,
            number_of_steps=70,
            progress_color=AWTheme.ORANGE_ACCENT,
            button_color=AWTheme.ORANGE_ACCENT,
            command=self._on_fan_slider_change,
        )
        self.slider_fan.set(50)
        self.slider_fan.pack(fill="x", padx=18, pady=(2, 12))

        pl_row = ctk.CTkFrame(oc_box, fg_color="transparent")
        pl_row.pack(fill="x", padx=18, pady=(2, 4))

        ctk.CTkLabel(
            pl_row,
            text="Limite de energia da GPU",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=11, weight="bold"),
            text_color=AWTheme.TXT_PRIMARY,
        ).pack(side="left")

        self.lbl_pl_slider_val = ctk.CTkLabel(
            pl_row,
            text="150W",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=14, weight="bold"),
            text_color=AWTheme.CYAN_ACCENT,
        )
        self.lbl_pl_slider_val.pack(side="right")

        self.slider_pl = ctk.CTkSlider(
            oc_box,
            from_=30,
            to=350,
            number_of_steps=64,
            progress_color=AWTheme.CYAN_ACCENT,
            button_color=AWTheme.CYAN_ACCENT,
            command=self._on_pl_slider_change,
        )
        self.slider_pl.set(150)
        self.slider_pl.pack(fill="x", padx=18, pady=(2, 14))

        self.btn_apply_oc = ctk.CTkButton(
            oc_box,
            text="⚡ Aplicar ajustes de energia e ventoinhas",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=12, weight="bold"),
            height=38,
            corner_radius=4,
            fg_color="#331A00",
            hover_color="#4D2600",
            border_width=1,
            border_color=AWTheme.ORANGE_ACCENT,
            text_color=AWTheme.ORANGE_ACCENT,
            command=self._apply_manual_oc,
        )
        self.btn_apply_oc.pack(fill="x", padx=18, pady=(0, 16))

    def _highlight_mode_button(self, active_label: str):
        for lbl, btn in self.mode_buttons.items():
            if lbl == active_label:
                btn.configure(fg_color="#26282E", text_color=AWTheme.ORANGE_ACCENT)
            else:
                btn.configure(fg_color="transparent", text_color=AWTheme.TXT_SECONDARY)

    def _on_mode_select(self, mode_label: str, mode_key: str):
        if self._profile_apply_pending:
            return

        self.active_mode = mode_label
        self._highlight_mode_button(mode_label)
        self.lbl_profile_title.configure(text=f"Modo {mode_label} ativo")

        fan_speeds = {"silent": 30, "balanced": 50, "gamer": 75, "turbo": 100}
        new_fan_val = fan_speeds.get(mode_key, 50)
        self.slider_fan.set(new_fan_val)
        self.lbl_fan_slider_val.configure(text=f"{new_fan_val}%")

        self._profile_apply_pending = True
        for button in self.mode_buttons.values():
            button.configure(state="disabled")
        started = self.run_in_background(
            lambda: self.hw.set_fan_and_power_profile(mode_key),
            self._on_mode_profile_applied,
            self._on_mode_profile_error,
            key="power_profile",
        )
        if not started:
            self._on_mode_profile_error(RuntimeError("A tarefa já está em andamento."))

    def _on_mode_profile_applied(self, _result):
        self._profile_apply_pending = False
        for button in self.mode_buttons.values():
            button.configure(state="normal")

    def _on_mode_profile_error(self, _error):
        self._profile_apply_pending = False
        for button in self.mode_buttons.values():
            button.configure(state="normal")
        self.lbl_profile_title.configure(text=f"Modo {self.active_mode} ativo")

    def _on_fan_slider_change(self, val):
        pct = int(val)
        self.lbl_fan_slider_val.configure(text=f"{pct}%")

    def _on_pl_slider_change(self, val):
        self.lbl_pl_slider_val.configure(text=f"{int(val)}W")

    def _apply_manual_oc(self):
        watts = int(self.slider_pl.get())
        if self.hw.has_nvidia:
            fan_pct = int(self.slider_fan.get())
            self.btn_apply_oc.configure(text="Aplicando...", state="disabled")
            started = self.run_in_background(
                lambda: self.hw.set_nvidia_power_limit(watts),
                lambda ok: self._on_manual_oc_done(watts, fan_pct, ok),
                lambda error: self._on_manual_oc_error(watts, fan_pct, error),
                key="manual_overclock",
            )
            if not started:
                self._on_manual_oc_error(
                    watts, fan_pct, RuntimeError("A tarefa já está em andamento.")
                )
        else:
            self.lbl_profile_title.configure(
                text=f"Perfil personalizado · ventoinha a {int(self.slider_fan.get())}%"
            )

    def _on_manual_oc_done(self, watts, fan_pct, applied):
        self.btn_apply_oc.configure(
            text="⚡ Aplicar ajustes de energia e ventoinhas",
            state="normal",
        )
        status = "aplicado" if applied else "limitado pelo driver"
        self.lbl_profile_title.configure(
            text=f"Ajuste de energia: {watts} W ({status}) · ventoinha a {fan_pct}%"
        )

    def _on_manual_oc_error(self, watts, fan_pct, error):
        self.btn_apply_oc.configure(
            text="⚡ Aplicar ajustes de energia e ventoinhas",
            state="normal",
        )
        self.lbl_profile_title.configure(
            text=f"Não foi possível aplicar o ajuste de {watts} W · ventoinha a {fan_pct}%"
        )

    def _update_telemetry(self):
        if not self._is_active:
            return

        try:
            started = self.run_in_background(
                self._read_telemetry,
                self._apply_telemetry,
                self._on_telemetry_error,
                key="dashboard_telemetry",
            )
            if not started:
                return
        except Exception:
            return

    def _read_telemetry(self):
        now = time.monotonic()
        disk_io = psutil.disk_io_counters()
        disk_rates = None
        if disk_io is not None and self._last_disk_io is not None:
            elapsed = max(0.001, now - self._last_disk_sample_at)
            read_rate = max(0, disk_io.read_bytes - self._last_disk_io[0]) / elapsed
            write_rate = max(0, disk_io.write_bytes - self._last_disk_io[1]) / elapsed
            disk_rates = {
                "read_mbps": read_rate / (1024 * 1024),
                "write_mbps": write_rate / (1024 * 1024),
            }
        if disk_io is not None:
            self._last_disk_io = (disk_io.read_bytes, disk_io.write_bytes)
            self._last_disk_sample_at = now

        if now - self._last_process_sample_at >= self._PROCESS_REFRESH_SECONDS:
            self._process_cache = self._read_top_processes()
            self._last_process_sample_at = now

        return {
            "ram": get_ram_status(),
            "cpu": self.hw.get_cpu_info(),
            "gpu": self.hw.get_gpu_info(),
            "disk": disk_rates,
            "processes": self._process_cache,
        }

    def _read_top_processes(self):
        logical_cores = max(1, psutil.cpu_count(logical=True) or 1)
        processes = []
        for process in psutil.process_iter(["pid", "name"]):
            try:
                cpu_pct = max(0.0, process.cpu_percent(interval=None) / logical_cores)
                memory_mb = process.memory_info().rss / (1024 * 1024)
                processes.append(
                    {
                        "pid": process.info["pid"],
                        "name": process.info.get("name") or "Processo sem nome",
                        "cpu_pct": cpu_pct,
                        "memory_mb": memory_mb,
                    }
                )
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue

        processes.sort(key=lambda item: (item["cpu_pct"], item["memory_mb"]), reverse=True)
        return processes[:5]

    def _apply_telemetry(self, snapshot):
        if not self._is_active:
            return

        ram = snapshot["ram"]
        cpu = snapshot["cpu"]
        gpu = snapshot["gpu"]
        cpu_pct = max(0.0, min(100.0, float(cpu["percent"])))
        gpu_pct = gpu.get("utilization_pct")

        if ram["total_gb"] > 0:
            self.gauge_mem.max_val = ram["total_gb"]
        self.gauge_mem.set_value(ram["used_gb"])
        self.memory_section.apply_shared_stats(ram)
        self.lbl_cpu_detail.configure(
            text=f"Processador: {cpu['current_ghz']} GHz  •  {cpu['cores_physical']} núcleos / {cpu['cores_logical']} threads"
        )

        self.gauge_cpu.set_value(cpu_pct)
        self.chart_cpu.set_sample(cpu_pct, f"{cpu_pct:.1f}%")
        self.chart_memory.set_sample(ram["percent"], f"{ram['percent']}%")
        self.lbl_live_status.configure(
            text=f"● AO VIVO · a cada 1 s · {time.strftime('%H:%M:%S')}",
            text_color=AWTheme.GREEN_ACCENT,
        )

        if gpu["vendor"] == "NVIDIA":
            self.lbl_core_clk.configure(text=f"{gpu['gpu_clock_mhz']} MHz")
            self.lbl_mem_clk.configure(text=f"{gpu['mem_clock_mhz']} MHz")
            self.lbl_gpu_temp.configure(text=f"{gpu['temp_c']} °C")
            fan_text = f"{gpu['fan_pct']}%" if gpu.get("fan_pct", -1) >= 0 else "Automático"
            self.lbl_fan_spd.configure(text=fan_text)
            self.lbl_gpu_detail.configure(
                text=f"GPU: {gpu['name'][:24]}  •  {gpu['temp_c']} °C  •  {gpu['gpu_clock_mhz']} MHz"
            )
        else:
            self.lbl_core_clk.configure(text="Dinâmico")
            self.lbl_mem_clk.configure(text=f"{int(gpu['mem_total_mb'])} MB de vídeo")
            self.lbl_gpu_temp.configure(text="N/D")
            self.lbl_fan_spd.configure(text="Automático")
            self.lbl_gpu_detail.configure(
                text=f"GPU: {gpu['name'][:22]}  •  Vídeo: {int(gpu['mem_total_mb'])} MB"
            )

        self.gauge_gpu.set_value(gpu_pct)
        self.gauge_fan.set_value(gpu["fan_pct"] if gpu.get("fan_pct", -1) >= 0 else None)
        gpu_display = f"{gpu_pct:.1f}%" if gpu_pct is not None else "N/D"
        self.chart_gpu.set_sample(gpu_pct, gpu_display)

        disk = snapshot["disk"]
        if disk is None:
            self.chart_disk.set_sample(None, "Aguardando...", "Leitura e gravação · MB/s")
        else:
            read_mbps = disk["read_mbps"]
            write_mbps = disk["write_mbps"]
            total_mbps = read_mbps + write_mbps
            self.chart_disk.set_sample(
                total_mbps,
                f"{total_mbps:.1f} MB/s",
                f"Leitura {read_mbps:.1f} · gravação {write_mbps:.1f} MB/s",
            )

        processes = snapshot["processes"]
        for index, (name_label, usage_label) in enumerate(self.process_rows):
            if index >= len(processes):
                name_label.configure(text="Nenhum processo disponível")
                usage_label.configure(text="")
                continue

            process = processes[index]
            memory_mb = process["memory_mb"]
            memory_text = f"{memory_mb / 1024:.1f} GB" if memory_mb >= 1024 else f"{memory_mb:.0f} MB"
            name_label.configure(
                text=f"{process['name'][:32]}  ·  PID {process['pid']}"
            )
            usage_label.configure(
                text=f"CPU {process['cpu_pct']:.1f}%  ·  RAM {memory_text}"
            )

        if not self._gpu_limits_initialized:
            self._apply_gpu_limits(gpu)

    def _on_telemetry_error(self, _error):
        if self._is_active:
            self.lbl_live_status.configure(
                text="● Reconectando · leitura temporariamente indisponível",
                text_color=AWTheme.AMBER_ACCENT,
            )

    def destroy(self):
        self.on_hide()
        super().destroy()
