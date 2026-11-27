import customtkinter as ctk
from ui.theme import AWTheme
from ui.async_frame import AsyncCTkFrame
from core.disk_cleaner import DiskCleaner


class DiskView(AsyncCTkFrame):
    def __init__(self, parent, *, embedded=False):
        super().__init__(parent, fg_color="transparent")
        self.embedded = embedded
        self.cleaner = DiskCleaner()
        self.checkboxes = {}
        self.labels_size = {}

        self._build_ui()

    def _build_ui(self):
        if self.embedded:
            main_scroll = ctk.CTkFrame(self, fg_color="transparent")
            main_scroll.pack(fill="x", padx=0, pady=(0, 14))
        else:
            header_frame = ctk.CTkFrame(self, fg_color="transparent")
            header_frame.pack(fill="x", padx=24, pady=(16, 10))

            title = ctk.CTkLabel(
                header_frame,
                text="Limpeza de armazenamento",
                font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=22, weight="bold"),
                text_color=AWTheme.TXT_PRIMARY,
            )
            title.pack(side="left")

            badge = ctk.CTkLabel(
                header_frame,
                text="Arquivos temporários e caches",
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

        action_bar = ctk.CTkFrame(main_scroll, corner_radius=12, fg_color=AWTheme.BG_CARD, border_width=1, border_color=AWTheme.BORDER_SUBTLE)
        action_bar.pack(fill="x", padx=14, pady=(14, 12))

        inner_bar = ctk.CTkFrame(action_bar, fg_color="transparent")
        inner_bar.pack(fill="x", padx=16, pady=14)

        self.btn_scan = ctk.CTkButton(
            inner_bar,
            text="🔍 Analisar arquivos",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=12, weight="bold"),
            height=38,
            corner_radius=6,
            fg_color=AWTheme.CYAN_DARK,
            hover_color="#006677",
            border_width=1,
            border_color=AWTheme.CYAN_ACCENT,
            text_color=AWTheme.CYAN_ACCENT,
            command=self._start_scan,
        )
        self.btn_scan.pack(side="left", padx=(0, 8))

        self.btn_clean = ctk.CTkButton(
            inner_bar,
            text="🧹 Limpar selecionados",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=12, weight="bold"),
            height=38,
            corner_radius=6,
            fg_color=AWTheme.RED_DARK,
            hover_color="#66101B",
            border_width=1,
            border_color=AWTheme.RED_ACCENT,
            text_color=AWTheme.RED_ACCENT,
            command=self._start_clean,
        )
        self.btn_clean.pack(side="left", padx=(0, 16))

        ctk.CTkButton(
            inner_bar,
            text="✔ Marcar todos",
            height=32,
            width=120,
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=11, weight="bold"),
            fg_color="#141E2B",
            hover_color="#1E2D40",
            corner_radius=4,
            command=self._select_all,
        ).pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            inner_bar,
            text="✗ Desmarcar",
            height=32,
            width=100,
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=11, weight="bold"),
            fg_color="#141E2B",
            hover_color="#1E2D40",
            corner_radius=4,
            command=self._deselect_all,
        ).pack(side="left")

        status_bar = ctk.CTkFrame(action_bar, fg_color="transparent")
        status_bar.pack(fill="x", padx=16, pady=(0, 14))

        self.lbl_status = ctk.CTkLabel(
            status_bar,
            text="Selecione Analisar arquivos para ver quanto espaço os temporários e caches ocupam.",
            font=ctk.CTkFont(family=AWTheme.FONT_CODE, size=11),
            text_color=AWTheme.TXT_SECONDARY,
        )
        self.lbl_status.pack(anchor="w")

        list_container = ctk.CTkFrame(main_scroll, corner_radius=12, fg_color=AWTheme.BG_CARD, border_width=1, border_color=AWTheme.BORDER_SUBTLE)
        list_container.pack(fill="both", expand=True, padx=14, pady=(0, 14))

        for target in self.cleaner.targets:
            item_card = ctk.CTkFrame(list_container, corner_radius=6, fg_color=AWTheme.BG_CARD_INNER, border_width=1, border_color="#1E2838")
            item_card.pack(fill="x", padx=12, pady=4)

            cb = ctk.CTkCheckBox(
                item_card,
                text=target.name,
                font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=12, weight="bold"),
                fg_color=AWTheme.CYAN_DARK,
                hover_color=AWTheme.CYAN_HOVER,
            )
            if target.default_selected:
                cb.select()
            else:
                cb.deselect()
            cb.pack(side="left", padx=14, pady=10)
            self.checkboxes[target.key] = cb

            lbl = ctk.CTkLabel(
                item_card,
                text="-- MB · 0 arquivos",
                font=ctk.CTkFont(family=AWTheme.FONT_CODE, size=11),
                text_color=AWTheme.TXT_MUTED,
            )
            lbl.pack(side="right", padx=14)
            self.labels_size[target.key] = lbl

        recycle_card = ctk.CTkFrame(list_container, corner_radius=6, fg_color=AWTheme.BG_CARD_INNER, border_width=1, border_color="#1E2838")
        recycle_card.pack(fill="x", padx=12, pady=4)

        self.cb_recycle = ctk.CTkCheckBox(
            recycle_card,
                text="Esvaziar a Lixeira do Windows",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=12, weight="bold"),
            fg_color=AWTheme.RED_DARK,
            hover_color=AWTheme.RED_ACCENT,
        )
        self.cb_recycle.deselect()
        self.cb_recycle.pack(side="left", padx=14, pady=10)

    def _select_all(self):
        for cb in self.checkboxes.values():
            cb.select()
        self.cb_recycle.select()

    def _deselect_all(self):
        for cb in self.checkboxes.values():
            cb.deselect()
        self.cb_recycle.deselect()

    def _start_scan(self):
        self.btn_scan.configure(text="Analisando...", state="disabled")
        self.lbl_status.configure(text="Analisando caches do sistema e dos navegadores...", text_color=AWTheme.CYAN_ACCENT)

        started = self.run_in_background(
            self.cleaner.scan,
            self._on_scan_done,
            self._on_scan_error,
            key="disk_scan",
        )
        if not started:
            self.btn_scan.configure(text="🔍 Analisar arquivos", state="normal")

    def _on_scan_done(self, results):
        self.btn_scan.configure(text="🔍 Analisar arquivos", state="normal")
        total_mb = sum(r["mb"] for r in results.values())
        total_files = sum(r["files"] for r in results.values())

        for key, res in results.items():
            if key in self.labels_size:
                size_str = f"{res['gb']:.2f} GB" if res["gb"] >= 1.0 else f"{res['mb']:.1f} MB"
                self.labels_size[key].configure(
                    text=f"{size_str} · {res['files']} arquivos",
                    text_color=AWTheme.AMBER_ACCENT if res["mb"] > 0 else AWTheme.TXT_MUTED,
                )

        total_str = f"{total_mb / 1024:.2f} GB" if total_mb >= 1024 else f"{total_mb:.1f} MB"
        self.lbl_status.configure(
            text=f"Análise concluída: {total_str} em {total_files} arquivos.",
            text_color=AWTheme.GREEN_ACCENT,
        )

    def _on_scan_error(self, error):
        self.btn_scan.configure(text="🔍 Analisar arquivos", state="normal")
        self.lbl_status.configure(
            text=f"Não foi possível concluir a análise: {str(error)[:140]}",
            text_color=AWTheme.RED_ACCENT,
        )

    def _start_clean(self):
        selected_keys = [k for k, cb in self.checkboxes.items() if cb.get()]
        empty_recycle = bool(self.cb_recycle.get())

        if not selected_keys and not empty_recycle:
            self.lbl_status.configure(text="Selecione pelo menos um item para limpar.", text_color=AWTheme.RED_ACCENT)
            return

        self.btn_clean.configure(text="Limpando...", state="disabled")
        self.lbl_status.configure(text="Removendo arquivos temporários selecionados...", text_color=AWTheme.CYAN_ACCENT)

        started = self.run_in_background(
            lambda: self.cleaner.clean(
                selected_keys, empty_recycle_bin=empty_recycle
            ),
            self._on_clean_done,
            self._on_clean_error,
            key="disk_clean",
        )
        if not started:
            self.btn_clean.configure(text="🧹 Limpar selecionados", state="normal")

    def _on_clean_done(self, res):
        self.btn_clean.configure(text="🧹 Limpar selecionados", state="normal")
        freed = res.get("freed_mb", 0)
        freed_str = f"{freed / 1024:.2f} GB" if freed >= 1024 else f"{freed:.1f} MB"
        deleted = res.get("deleted_files", 0)
        failed = res.get("failed_files", 0)
        recycle_failed = res.get("recycle_bin_requested") and not res.get("recycle_bin_emptied")

        if failed or recycle_failed:
            details = []
            if failed:
                details.append(f"{failed} arquivo(s) não puderam ser removidos")
            if recycle_failed:
                details.append("a Lixeira não pôde ser esvaziada")
            message = (
                f"Limpeza parcial: {freed_str} liberados · {deleted} arquivos removidos. "
                + "; ".join(details)
                + "."
            )
            color = AWTheme.AMBER_ACCENT
        else:
            message = f"Limpeza concluída: {freed_str} liberados · {deleted} arquivos removidos."
            color = AWTheme.GREEN_ACCENT

        self.lbl_status.configure(
            text=message,
            text_color=color,
        )

    def _on_clean_error(self, error):
        self.btn_clean.configure(text="🧹 Limpar selecionados", state="normal")
        self.lbl_status.configure(
            text=f"Não foi possível concluir a limpeza: {str(error)[:140]}",
            text_color=AWTheme.RED_ACCENT,
        )
