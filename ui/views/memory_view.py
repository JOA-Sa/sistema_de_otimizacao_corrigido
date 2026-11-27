import customtkinter as ctk
from ui.theme import AWTheme
from ui.async_frame import AsyncCTkFrame
from core.memory_cleaner import get_ram_status, WinMemoryCleanerNative


class MemoryView(AsyncCTkFrame):
    def __init__(self, parent, cleaner: WinMemoryCleanerNative, *, embedded=False):
        super().__init__(parent, fg_color="transparent")
        self.cleaner = cleaner
        self.embedded = embedded
        self._is_active = False
        self._stats_after_id = None

        self._build_ui()

    def on_show(self):
        if self._is_active:
            return
        self._is_active = True
        if not self.embedded:
            self._refresh_stats()

    def on_hide(self):
        self._is_active = False
        if self._stats_after_id is not None:
            try:
                self.after_cancel(self._stats_after_id)
            except Exception:
                pass
            self._stats_after_id = None

    def _schedule_stats_refresh(self):
        if self._is_active and self._stats_after_id is None:
            self._stats_after_id = self.after(2000, self._run_scheduled_stats_refresh)

    def _run_scheduled_stats_refresh(self):
        self._stats_after_id = None
        self._refresh_stats()

    def _build_ui(self):
        if self.embedded:
            main_scroll = ctk.CTkFrame(self, fg_color="transparent")
            main_scroll.pack(fill="x", padx=0, pady=(0, 14))
        else:
            header_frame = ctk.CTkFrame(self, fg_color="transparent")
            header_frame.pack(fill="x", padx=24, pady=(16, 10))

            title = ctk.CTkLabel(
                header_frame,
                text="Memória RAM",
                font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=22, weight="bold"),
                text_color=AWTheme.TXT_PRIMARY,
            )
            title.pack(side="left")

            badge = ctk.CTkLabel(
                header_frame,
                text="Limpeza de cache",
                font=ctk.CTkFont(family=AWTheme.FONT_CODE, size=10, weight="bold"),
                text_color=AWTheme.CYAN_ACCENT,
                fg_color="#00353F",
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

        stats_frame = ctk.CTkFrame(main_scroll, corner_radius=8, fg_color=AWTheme.BG_CARD, border_width=1, border_color=AWTheme.BORDER_SUBTLE)
        stats_frame.pack(fill="x", padx=14, pady=(14, 12))

        top_stats = ctk.CTkFrame(stats_frame, fg_color="transparent")
        top_stats.pack(fill="x", padx=20, pady=(16, 10))
        top_stats.grid_columnconfigure((0, 1, 2, 3), weight=1)

        ctk.CTkLabel(top_stats, text="Uso da memória", font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=12, weight="bold"), text_color=AWTheme.TXT_SECONDARY).grid(row=0, column=0, sticky="w")
        self.lbl_usage_pct = ctk.CTkLabel(top_stats, text="--%", font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=30, weight="bold"), text_color=AWTheme.CYAN_ACCENT)
        self.lbl_usage_pct.grid(row=1, column=0, sticky="w")

        ctk.CTkLabel(top_stats, text="Em uso", font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=12, weight="bold"), text_color=AWTheme.TXT_SECONDARY).grid(row=0, column=1, sticky="w")
        self.lbl_used_gb = ctk.CTkLabel(top_stats, text="-- GB", font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=30, weight="bold"), text_color=AWTheme.TXT_PRIMARY)
        self.lbl_used_gb.grid(row=1, column=1, sticky="w")

        ctk.CTkLabel(top_stats, text="Disponível", font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=12, weight="bold"), text_color=AWTheme.TXT_SECONDARY).grid(row=0, column=2, sticky="w")
        self.lbl_free_gb = ctk.CTkLabel(top_stats, text="-- GB", font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=30, weight="bold"), text_color=AWTheme.GREEN_ACCENT)
        self.lbl_free_gb.grid(row=1, column=2, sticky="w")

        ctk.CTkLabel(top_stats, text="Total instalado", font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=12, weight="bold"), text_color=AWTheme.TXT_SECONDARY).grid(row=0, column=3, sticky="w")
        self.lbl_total_gb = ctk.CTkLabel(top_stats, text="-- GB", font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=30, weight="bold"), text_color=AWTheme.TXT_SECONDARY)
        self.lbl_total_gb.grid(row=1, column=3, sticky="w")

        self.ram_progress = ctk.CTkProgressBar(stats_frame, height=8, progress_color=AWTheme.CYAN_ACCENT, fg_color="#101822")
        self.ram_progress.set(0)
        self.ram_progress.pack(fill="x", padx=20, pady=(4, 16))

        config_frame = ctk.CTkFrame(main_scroll, corner_radius=8, fg_color=AWTheme.BG_CARD, border_width=1, border_color=AWTheme.BORDER_SUBTLE)
        config_frame.pack(fill="x", padx=14, pady=(0, 12))

        ctk.CTkLabel(
            config_frame,
            text="Escolha o que deseja limpar",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=14, weight="bold"),
            text_color=AWTheme.CYAN_ACCENT,
        ).pack(anchor="w", padx=20, pady=(16, 4))

        ctk.CTkLabel(
            config_frame,
            text="O Windows recria esses caches quando necessário. Selecione os itens que deseja limpar:",
            font=ctk.CTkFont(family=AWTheme.FONT_BODY, size=12),
            text_color=AWTheme.TXT_SECONDARY,
        ).pack(anchor="w", padx=20, pady=(0, 12))

        options_container = ctk.CTkFrame(config_frame, fg_color="transparent")
        options_container.pack(fill="x", padx=20, pady=(0, 16))
        options_container.grid_columnconfigure((0, 1), weight=1)

        self.sw_standby = ctk.CTkSwitch(options_container, text="Lista em espera (cache de memória)", progress_color=AWTheme.CYAN_ACCENT)
        self.sw_standby.select()
        self.sw_standby.grid(row=0, column=0, padx=8, pady=8, sticky="w")

        self.sw_low_standby = ctk.CTkSwitch(options_container, text="Lista em espera de baixa prioridade", progress_color=AWTheme.CYAN_ACCENT)
        self.sw_low_standby.select()
        self.sw_low_standby.grid(row=0, column=1, padx=8, pady=8, sticky="w")

        self.sw_modified = ctk.CTkSwitch(options_container, text="Gravar páginas modificadas em disco", progress_color=AWTheme.CYAN_ACCENT)
        self.sw_modified.select()
        self.sw_modified.grid(row=1, column=0, padx=8, pady=8, sticky="w")

        self.sw_cache = ctk.CTkSwitch(options_container, text="Cache de arquivos do Windows", progress_color=AWTheme.CYAN_ACCENT)
        self.sw_cache.select()
        self.sw_cache.grid(row=1, column=1, padx=8, pady=8, sticky="w")

        self.sw_processes = ctk.CTkSwitch(options_container, text="Memória em cache dos programas", progress_color=AWTheme.CYAN_ACCENT)
        self.sw_processes.select()
        self.sw_processes.grid(row=2, column=0, padx=8, pady=8, sticky="w")

        btn_frame = ctk.CTkFrame(config_frame, fg_color="transparent")
        btn_frame.pack(fill="x", padx=20, pady=(0, 20))

        self.btn_execute = ctk.CTkButton(
            btn_frame,
            text="🧹 Limpar itens selecionados",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=14, weight="bold"),
            height=46,
            corner_radius=6,
            fg_color=AWTheme.CYAN_DARK,
            hover_color="#006677",
            border_width=1,
            border_color=AWTheme.CYAN_ACCENT,
            text_color=AWTheme.CYAN_ACCENT,
            command=self._execute_clean,
        )
        self.btn_execute.pack(fill="x")

        log_frame = ctk.CTkFrame(main_scroll, corner_radius=8, fg_color=AWTheme.BG_CARD, border_width=1, border_color=AWTheme.BORDER_SUBTLE)
        log_frame.pack(fill="both", expand=True, padx=14, pady=(0, 14))

        ctk.CTkLabel(
            log_frame,
            text="Atividade de limpeza",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=13, weight="bold"),
            text_color=AWTheme.TXT_PRIMARY,
        ).pack(anchor="w", padx=16, pady=(12, 4))

        self.txt_log = ctk.CTkTextbox(
            log_frame,
            height=130,
            font=ctk.CTkFont(family=AWTheme.FONT_CODE, size=11),
            fg_color=AWTheme.BG_CARD_INNER,
            text_color=AWTheme.CYAN_ACCENT,
        )
        self.txt_log.pack(fill="both", expand=True, padx=16, pady=(0, 16))
        self._log("Monitoramento de memória iniciado.")

    def _log(self, msg: str):
        self.txt_log.insert("end", f"> {msg}\n")
        self.txt_log.see("end")

    def _refresh_stats(self):
        if not self._is_active:
            return

        started = self.run_in_background(
            get_ram_status,
            self._apply_stats,
            self._on_stats_error,
            key="ram_stats",
        )
        if not started:
            self._schedule_stats_refresh()

    def _apply_stats(self, ram):
        if not self._is_active:
            return

        self.apply_shared_stats(ram)
        if not self.embedded:
            self._schedule_stats_refresh()

    def apply_shared_stats(self, ram):
        if not self._is_active:
            return

        self.lbl_usage_pct.configure(text=f"{ram['percent']}%")
        self.lbl_used_gb.configure(text=f"{ram['used_gb']} GB")
        self.lbl_free_gb.configure(text=f"{ram['free_gb']} GB")
        self.lbl_total_gb.configure(text=f"{ram['total_gb']} GB")
        self.ram_progress.set(ram["percent"] / 100.0)

    def _on_stats_error(self, error):
        if self._is_active:
            self._schedule_stats_refresh()

    def _execute_clean(self):
        self.btn_execute.configure(text="Limpando memória...", state="disabled")
        self._log("Iniciando a limpeza dos itens selecionados.")

        def run():
            before = get_ram_status()
            log_entries = []

            if clean_processes:
                count = self.cleaner.empty_process_working_sets()
                log_entries.append(f"Memória em cache limpa em {count} programas.")

            if clean_cache:
                ok = self.cleaner.empty_system_working_set()
                log_entries.append(f"Cache de arquivos do sistema: {'concluído' if ok else 'não foi possível limpar'}.")

            if clean_modified:
                ok = self.cleaner.flush_modified_list()
                log_entries.append(f"Gravação das páginas modificadas: {'concluída' if ok else 'não foi possível concluir'}.")

            if clean_standby:
                ok = self.cleaner.purge_standby_list()
                log_entries.append(f"Lista em espera: {'limpa' if ok else 'não foi possível limpar'}.")

            if clean_low_standby:
                ok = self.cleaner.purge_low_priority_standby_list()
                log_entries.append(f"Lista em espera de baixa prioridade: {'limpa' if ok else 'não foi possível limpar'}.")

            after = get_ram_status()
            available_gain = max(0, round((after["raw_avail"] - before["raw_avail"]) / (1024 * 1024), 2))
            return log_entries, available_gain

        clean_processes = bool(self.sw_processes.get())
        clean_cache = bool(self.sw_cache.get())
        clean_modified = bool(self.sw_modified.get())
        clean_standby = bool(self.sw_standby.get())
        clean_low_standby = bool(self.sw_low_standby.get())

        started = self.run_in_background(
            run,
            self._on_clean_done,
            self._on_clean_error,
            key="memory_clean",
        )
        if not started:
            self.btn_execute.configure(
                text="🧹 Limpar itens selecionados",
                state="normal",
            )

    def _on_clean_done(self, result):
        log_entries, available_gain_mb = result
        self.btn_execute.configure(text="🧹 Limpar itens selecionados", state="normal")
        for entry in log_entries:
            self._log(entry)
        self._log(f"Limpeza concluída · disponibilidade aumentou {available_gain_mb:.1f} MB durante a medição; o valor pode variar novamente.")
        if not self.embedded:
            self._refresh_stats()

    def _on_clean_error(self, error):
        self.btn_execute.configure(
            text="🧹 Limpar itens selecionados",
            state="normal",
        )
        self._log(f"Falha ao concluir a limpeza: {str(error)[:160]}")

    def destroy(self):
        self.on_hide()
        super().destroy()
