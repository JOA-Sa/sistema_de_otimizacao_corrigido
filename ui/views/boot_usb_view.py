import customtkinter as ctk
from tkinter import filedialog, messagebox
import threading
import webbrowser
import os
from ui.theme import AWTheme
from core.usb_boot import USBManager
from core.unattend_generator import UnattendGenerator
from core.iso_downloader import ISODownloader


class BootUSBView(ctk.CTkFrame):
    def __init__(self, parent):
        super().__init__(parent, fg_color="transparent")
        self.usb_mgr = USBManager()
        self.unattend_gen = UnattendGenerator()
        self.iso_downloader = ISODownloader()
        self.drives = []
        self.app_switches = {}
        self.downloaded_iso_path = None

        self._build_ui()
        self._refresh_drives()

    def _build_ui(self):
        header_frame = ctk.CTkFrame(self, fg_color="transparent")
        header_frame.pack(fill="x", padx=24, pady=(16, 10))

        title = ctk.CTkLabel(
            header_frame,
            text="Criar pendrive do Windows",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=22, weight="bold"),
            text_color=AWTheme.TXT_PRIMARY,
        )
        title.pack(side="left")

        badge = ctk.CTkLabel(
            header_frame,
            text="INSTALAÇÃO E CONFIGURAÇÃO",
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

        # CARD 1: Download de ISOs Oficiais da Microsoft
        iso_card = ctk.CTkFrame(main_scroll, corner_radius=8, fg_color=AWTheme.BG_CARD, border_width=1, border_color=AWTheme.BORDER_SUBTLE)
        iso_card.pack(fill="x", padx=14, pady=(14, 10))

        ctk.CTkLabel(
            iso_card,
            text="🌐 REPOSITÓRIO OFICIAL MICROSOFT ISO // ARQUITETURA X64",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=13, weight="bold"),
            text_color=AWTheme.CYAN_ACCENT,
        ).pack(anchor="w", padx=16, pady=(14, 4))

        ctk.CTkLabel(
            iso_card,
            text="Baixe imagens oficiais de alta performance diretamente dos servidores da Microsoft para PCs e notebooks modernos:",
            font=ctk.CTkFont(family=AWTheme.FONT_BODY, size=12),
            text_color=AWTheme.TXT_SECONDARY,
        ).pack(anchor="w", padx=16, pady=(0, 10))

        iso_btn_row = ctk.CTkFrame(iso_card, fg_color="transparent")
        iso_btn_row.pack(fill="x", padx=16, pady=(0, 10))
        iso_btn_row.grid_columnconfigure((0, 1), weight=1)

        ctk.CTkButton(
            iso_btn_row,
            text="BAIXAR ISO OFICIAL WINDOWS 11 (64-BIT)",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=12, weight="bold"),
            height=40,
            corner_radius=6,
            fg_color=AWTheme.CYAN_DARK,
            hover_color="#006677",
            border_width=1,
            border_color=AWTheme.CYAN_ACCENT,
            text_color=AWTheme.CYAN_ACCENT,
            command=lambda: webbrowser.open("https://www.microsoft.com/pt-br/software-download/windows11"),
        ).grid(row=0, column=0, padx=(0, 6), sticky="ew")

        ctk.CTkButton(
            iso_btn_row,
            text="BAIXAR ISO OFICIAL WINDOWS 10 (64-BIT)",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=12, weight="bold"),
            height=40,
            corner_radius=6,
            fg_color="#182A3A",
            hover_color="#223B50",
            border_width=1,
            border_color=AWTheme.CYAN_HOVER,
            text_color=AWTheme.CYAN_HOVER,
            command=lambda: webbrowser.open("https://www.microsoft.com/pt-br/software-download/windows10iso"),
        ).grid(row=0, column=1, padx=(6, 0), sticky="ew")

        direct_dl_frame = ctk.CTkFrame(iso_card, corner_radius=6, fg_color=AWTheme.BG_CARD_INNER, border_width=1, border_color="#1E2838")
        direct_dl_frame.pack(fill="x", padx=16, pady=(0, 14))

        ctk.CTkLabel(
            direct_dl_frame,
            text="DOWNLOAD DIRETO INTEGRADO (COLE O LINK DE 64-BIT GERADO NO SITE DA MICROSOFT):",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=11, weight="bold"),
            text_color=AWTheme.TXT_PRIMARY,
        ).pack(anchor="w", padx=12, pady=(10, 4))

        dl_input_row = ctk.CTkFrame(direct_dl_frame, fg_color="transparent")
        dl_input_row.pack(fill="x", padx=12, pady=(0, 8))

        self.txt_iso_url = ctk.CTkEntry(
            dl_input_row,
            placeholder_text="Cole aqui o link de download direto da Microsoft (Válido por 24h)...",
            height=36,
            font=ctk.CTkFont(family=AWTheme.FONT_CODE, size=11),
            fg_color="#080C12",
            border_color="#223044",
        )
        self.txt_iso_url.pack(side="left", fill="x", expand=True, padx=(0, 8))

        self.btn_start_dl = ctk.CTkButton(
            dl_input_row,
            text="BAIXAR ISO",
            height=36,
            width=120,
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=12, weight="bold"),
            fg_color=AWTheme.CYAN_DARK,
            hover_color="#006677",
            border_width=1,
            border_color=AWTheme.CYAN_ACCENT,
            text_color=AWTheme.CYAN_ACCENT,
            corner_radius=6,
            command=self._start_iso_download,
        )
        self.btn_start_dl.pack(side="left")

        self.lbl_dl_status = ctk.CTkLabel(
            direct_dl_frame,
            text="[ DICA: NO PORTAL DA MICROSOFT, ESCOLHA PORTUGUÊS DO BRASIL, COPIE O LINK DE '64-BIT BAIXAR' E COLE ACIMA ]",
            font=ctk.CTkFont(family=AWTheme.FONT_CODE, size=10),
            text_color=AWTheme.TXT_MUTED,
        )
        self.lbl_dl_status.pack(anchor="w", padx=12, pady=(0, 10))

        # CARD 2: Seleção de Pendrive & Presets Rápidos
        top_card = ctk.CTkFrame(main_scroll, corner_radius=8, fg_color=AWTheme.BG_CARD, border_width=1, border_color=AWTheme.BORDER_SUBTLE)
        top_card.pack(fill="x", padx=14, pady=(0, 10))

        drive_row = ctk.CTkFrame(top_card, fg_color="transparent")
        drive_row.pack(fill="x", padx=16, pady=(12, 8))

        ctk.CTkLabel(
            drive_row,
            text="PENDRIVE USB:",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=12, weight="bold"),
            text_color=AWTheme.TXT_PRIMARY,
        ).pack(side="left", padx=(0, 10))

        self.cmb_drives = ctk.CTkComboBox(
            drive_row,
            values=["Nenhum dispositivo encontrado"],
            width=360,
            font=ctk.CTkFont(family=AWTheme.FONT_CODE, size=11),
            fg_color=AWTheme.BG_CARD_INNER,
            border_color="#223044",
        )
        self.cmb_drives.pack(side="left", padx=(0, 8))

        self.btn_refresh_usb = ctk.CTkButton(
            drive_row,
            text="ATUALIZAR",
            width=95,
            height=32,
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=11, weight="bold"),
            fg_color="#141E2B",
            hover_color="#1E2D40",
            corner_radius=4,
            command=self._refresh_drives,
        )
        self.btn_refresh_usb.pack(side="left", padx=(0, 6))

        self.btn_format_usb = ctk.CTkButton(
            drive_row,
            text="FORMATAR (NTFS)",
            width=125,
            height=32,
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=11, weight="bold"),
            fg_color=AWTheme.RED_DARK,
            hover_color="#66101B",
            border_width=1,
            border_color=AWTheme.RED_ACCENT,
            text_color=AWTheme.RED_ACCENT,
            corner_radius=4,
            command=self._format_selected_usb,
        )
        self.btn_format_usb.pack(side="left")

        presets_row = ctk.CTkFrame(top_card, fg_color="transparent")
        presets_row.pack(fill="x", padx=16, pady=(0, 12))

        ctk.CTkLabel(
            presets_row,
            text="PRESETS:",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=11, weight="bold"),
            text_color=AWTheme.TXT_SECONDARY,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            presets_row,
            text="GAMER EXTREMO",
            height=30,
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=11, weight="bold"),
            fg_color="#4D2600",
            hover_color="#663300",
            border_width=1,
            border_color=AWTheme.AMBER_ACCENT,
            text_color=AWTheme.AMBER_ACCENT,
            corner_radius=4,
            command=self._preset_gamer,
        ).pack(side="left", padx=3)

        ctk.CTkButton(
            presets_row,
            text="LEVE & OTIMIZADO",
            height=30,
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=11, weight="bold"),
            fg_color=AWTheme.CYAN_DARK,
            hover_color="#006677",
            border_width=1,
            border_color=AWTheme.CYAN_ACCENT,
            text_color=AWTheme.CYAN_ACCENT,
            corner_radius=4,
            command=self._preset_light,
        ).pack(side="left", padx=3)

        ctk.CTkButton(
            presets_row,
            text="LIMPAR SELEÇÃO",
            height=30,
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=11, weight="bold"),
            fg_color="#141E2B",
            hover_color="#1E2D40",
            corner_radius=4,
            command=self._preset_clear,
        ).pack(side="left", padx=3)

        # CARD 3: Tabview
        self.tabview = ctk.CTkTabview(
            main_scroll,
            corner_radius=8,
            fg_color=AWTheme.BG_CARD,
            segmented_button_fg_color=AWTheme.BG_CARD_INNER,
            segmented_button_selected_color=AWTheme.CYAN_DARK,
            segmented_button_selected_hover_color="#006677",
        )
        self.tabview.pack(fill="x", padx=14, pady=(0, 12))

        tab_bypass = self.tabview.add("BYPASSES & SISTEMA")
        tab_user = self.tabview.add("USUÁRIO & OOBE")
        tab_privacy = self.tabview.add("PRIVACIDADE & BLOQUEIOS")
        tab_gaming = self.tabview.add("GAMERS & VISUAL")
        tab_winget = self.tabview.add("SOFTWARES (WINGET)")

        # ABA 1: Bypasses
        tab_bypass.grid_columnconfigure((0, 1), weight=1)

        self.sw_bypass_hw = ctk.CTkSwitch(tab_bypass, text="Bypass Requisitos Windows 11 (TPM 2.0, SecureBoot, RAM, CPU)", progress_color=AWTheme.CYAN_ACCENT)
        self.sw_bypass_hw.select()
        self.sw_bypass_hw.grid(row=0, column=0, padx=15, pady=10, sticky="w")

        self.sw_bypass_ms = ctk.CTkSwitch(tab_bypass, text="Bypass Conta Microsoft (Permite instalação offline)", progress_color=AWTheme.CYAN_ACCENT)
        self.sw_bypass_ms.select()
        self.sw_bypass_ms.grid(row=0, column=1, padx=15, pady=10, sticky="w")

        self.sw_bypass_nro = ctk.CTkSwitch(tab_bypass, text="Bypass Conexão de Rede OOBE (BypassNRO)", progress_color=AWTheme.CYAN_ACCENT)
        self.sw_bypass_nro.select()
        self.sw_bypass_nro.grid(row=1, column=0, padx=15, pady=10, sticky="w")

        self.sw_bitlocker = ctk.CTkSwitch(tab_bypass, text="Bloquear Criptografia BitLocker Automática", progress_color=AWTheme.CYAN_ACCENT)
        self.sw_bitlocker.select()
        self.sw_bitlocker.grid(row=1, column=1, padx=15, pady=10, sticky="w")

        self.sw_wipe_disk = ctk.CTkSwitch(
            tab_bypass,
            text="Instalação 100% Autônoma no Disco 0 (Limpar e Particionar GPT Automático)",
            progress_color=AWTheme.RED_ACCENT,
        )
        self.sw_wipe_disk.grid(row=2, column=0, columnspan=2, padx=15, pady=10, sticky="w")

        # ABA 2: Usuário & OOBE
        tab_user.grid_columnconfigure((0, 1), weight=1)

        ctk.CTkLabel(tab_user, text="VERSÃO DO WINDOWS (64-BIT EXCLUSIVO):", font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=11, weight="bold")).grid(row=0, column=0, padx=15, pady=(10, 2), sticky="w")
        self.seg_win_ver = ctk.CTkSegmentedButton(tab_user, values=["Windows 11 (64x)", "Windows 10 (64x)"])
        self.seg_win_ver.set("Windows 11 (64x)")
        self.seg_win_ver.grid(row=1, column=0, padx=15, pady=(0, 10), sticky="ew")

        ctk.CTkLabel(tab_user, text="NOME DO COMPUTADOR NA REDE:", font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=11, weight="bold")).grid(row=0, column=1, padx=15, pady=(10, 2), sticky="w")
        self.txt_comp_name = ctk.CTkEntry(tab_user, placeholder_text="Ex: GAMER-PC", fg_color=AWTheme.BG_CARD_INNER)
        self.txt_comp_name.insert(0, "PC-OTIMIZADO")
        self.txt_comp_name.grid(row=1, column=1, padx=15, pady=(0, 10), sticky="ew")

        ctk.CTkLabel(tab_user, text="NOME DA CONTA LOCAL (ADMINISTRADOR):", font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=11, weight="bold")).grid(row=2, column=0, padx=15, pady=(5, 2), sticky="w")
        self.txt_username = ctk.CTkEntry(tab_user, placeholder_text="Ex: Gamer", fg_color=AWTheme.BG_CARD_INNER)
        self.txt_username.insert(0, "Gamer")
        self.txt_username.grid(row=3, column=0, padx=15, pady=(0, 10), sticky="ew")

        ctk.CTkLabel(tab_user, text="SENHA DA CONTA (DEIXE EM BRANCO PARA SEM SENHA):", font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=11, weight="bold")).grid(row=2, column=1, padx=15, pady=(5, 2), sticky="w")
        self.txt_password = ctk.CTkEntry(tab_user, placeholder_text="Senha opcional", fg_color=AWTheme.BG_CARD_INNER)
        self.txt_password.grid(row=3, column=1, padx=15, pady=(0, 10), sticky="ew")

        # ABA 3: Privacidade
        tab_privacy.grid_columnconfigure((0, 1), weight=1)

        self.sw_telemetry = ctk.CTkSwitch(tab_privacy, text="Desativar Telemetria, Diagnósticos e Bing no Iniciar", progress_color=AWTheme.CYAN_ACCENT)
        self.sw_telemetry.select()
        self.sw_telemetry.grid(row=0, column=0, padx=15, pady=10, sticky="w")

        self.sw_tips = ctk.CTkSwitch(tab_privacy, text="Desativar Dicas, Sugestões e Propagandas no Windows", progress_color=AWTheme.CYAN_ACCENT)
        self.sw_tips.select()
        self.sw_tips.grid(row=0, column=1, padx=15, pady=10, sticky="w")

        self.sw_driver_upd = ctk.CTkSwitch(tab_privacy, text="Bloquear Drivers pelo Windows Update (Preserva driver GPU)", progress_color=AWTheme.CYAN_ACCENT)
        self.sw_driver_upd.select()
        self.sw_driver_upd.grid(row=1, column=0, padx=15, pady=10, sticky="w")

        self.sw_smartscreen = ctk.CTkSwitch(tab_privacy, text="Desativar SmartScreen do Windows", progress_color=AWTheme.CYAN_ACCENT)
        self.sw_smartscreen.grid(row=1, column=1, padx=15, pady=10, sticky="w")

        self.sw_defender = ctk.CTkSwitch(tab_privacy, text="Desativar Windows Defender (Para bancadas/gamers extremos)", progress_color=AWTheme.RED_ACCENT)
        self.sw_defender.grid(row=2, column=0, padx=15, pady=10, sticky="w")

        self.sw_uac = ctk.CTkSwitch(tab_privacy, text="Desativar Prompt do UAC (Executar tudo como Admin)", progress_color=AWTheme.AMBER_ACCENT)
        self.sw_uac.grid(row=2, column=1, padx=15, pady=10, sticky="w")

        # ABA 4: Gamers & Visual
        tab_gaming.grid_columnconfigure((0, 1), weight=1)

        self.sw_dark_mode = ctk.CTkSwitch(tab_gaming, text="Ativar Tema Escuro (Dark Mode) Nativo do Windows", progress_color=AWTheme.CYAN_ACCENT)
        self.sw_dark_mode.select()
        self.sw_dark_mode.grid(row=0, column=0, padx=15, pady=10, sticky="w")

        self.sw_classic_menu = ctk.CTkSwitch(tab_gaming, text="Menu de Contexto Clássico do Windows 10 no Win 11", progress_color=AWTheme.CYAN_ACCENT)
        self.sw_classic_menu.select()
        self.sw_classic_menu.grid(row=0, column=1, padx=15, pady=10, sticky="w")

        self.sw_taskbar_left = ctk.CTkSwitch(tab_gaming, text="Alinhar Menu Iniciar à Esquerda (Barra de tarefas)", progress_color=AWTheme.CYAN_ACCENT)
        self.sw_taskbar_left.select()
        self.sw_taskbar_left.grid(row=1, column=0, padx=15, pady=10, sticky="w")

        self.sw_widgets = ctk.CTkSwitch(tab_gaming, text="Remover Botão de Widgets / Notícias da Barra", progress_color=AWTheme.CYAN_ACCENT)
        self.sw_widgets.select()
        self.sw_widgets.grid(row=1, column=1, padx=15, pady=10, sticky="w")

        self.sw_chat = ctk.CTkSwitch(tab_gaming, text="Remover Ícone do Chat / Teams da Barra", progress_color=AWTheme.CYAN_ACCENT)
        self.sw_chat.select()
        self.sw_chat.grid(row=2, column=0, padx=15, pady=10, sticky="w")

        self.sw_extensions = ctk.CTkSwitch(tab_gaming, text="Exibir Extensões de Arquivos e Pastas Ocultas", progress_color=AWTheme.CYAN_ACCENT)
        self.sw_extensions.select()
        self.sw_extensions.grid(row=2, column=1, padx=15, pady=10, sticky="w")

        self.sw_ultimate_perf = ctk.CTkSwitch(tab_gaming, text="Ativar Plano Desempenho Máximo (Ultimate Performance)", progress_color=AWTheme.AMBER_ACCENT)
        self.sw_ultimate_perf.select()
        self.sw_ultimate_perf.grid(row=3, column=0, padx=15, pady=10, sticky="w")

        self.sw_gamer_fps = ctk.CTkSwitch(tab_gaming, text="Otimizações Gamer (Desativar GameDVR e Hibernação)", progress_color=AWTheme.RED_ACCENT)
        self.sw_gamer_fps.select()
        self.sw_gamer_fps.grid(row=3, column=1, padx=15, pady=10, sticky="w")

        self.sw_vbs = ctk.CTkSwitch(tab_gaming, text="Desativar VBS / Isolamento do Core (Ganho de 5-15% FPS)", progress_color=AWTheme.RED_ACCENT)
        self.sw_vbs.select()
        self.sw_vbs.grid(row=4, column=0, padx=15, pady=10, sticky="w")

        self.sw_debloat = ctk.CTkSwitch(tab_gaming, text="Debloat: Remover Apps e Jogos Pré-instalados", progress_color=AWTheme.CYAN_ACCENT)
        self.sw_debloat.select()
        self.sw_debloat.grid(row=4, column=1, padx=15, pady=10, sticky="w")

        # ABA 5: Softwares
        self._build_winget_tab(tab_winget)

        # CARD 4: Barra de Status e Ações Finais
        bottom_card = ctk.CTkFrame(main_scroll, corner_radius=8, fg_color=AWTheme.BG_CARD, border_width=1, border_color=AWTheme.BORDER_SUBTLE)
        bottom_card.pack(fill="x", padx=14, pady=(0, 14))

        self.progress_bar = ctk.CTkProgressBar(bottom_card, height=8, progress_color=AWTheme.CYAN_ACCENT, fg_color="#101822")
        self.progress_bar.set(0)
        self.progress_bar.pack(fill="x", padx=16, pady=(14, 6))

        self.lbl_progress = ctk.CTkLabel(
            bottom_card,
            text="[ CONFIGURAÇÃO PRONTA PARA USO ]",
            font=ctk.CTkFont(family=AWTheme.FONT_CODE, size=11),
            text_color=AWTheme.TXT_SECONDARY,
        )
        self.lbl_progress.pack(anchor="w", padx=16, pady=(0, 12))

        actions_grid = ctk.CTkFrame(bottom_card, fg_color="transparent")
        actions_grid.pack(fill="x", padx=16, pady=(0, 16))
        actions_grid.grid_columnconfigure((0, 1, 2, 3), weight=1)

        self.btn_inject = ctk.CTkButton(
            actions_grid,
            text="INJETAR NO PENDRIVE",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=12, weight="bold"),
            height=44,
            corner_radius=6,
            fg_color="#003D2E",
            hover_color="#005C45",
            border_width=1,
            border_color=AWTheme.GREEN_ACCENT,
            text_color=AWTheme.GREEN_ACCENT,
            command=self._inject_to_usb,
        )
        self.btn_inject.grid(row=0, column=0, padx=4, sticky="ew")

        self.btn_create_full = ctk.CTkButton(
            actions_grid,
            text="CRIAR MÍDIA VIA ISO",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=12, weight="bold"),
            height=44,
            corner_radius=6,
            fg_color=AWTheme.CYAN_DARK,
            hover_color="#006677",
            border_width=1,
            border_color=AWTheme.CYAN_ACCENT,
            text_color=AWTheme.CYAN_ACCENT,
            command=self._create_from_iso,
        )
        self.btn_create_full.grid(row=0, column=1, padx=4, sticky="ew")

        self.btn_preview = ctk.CTkButton(
            actions_grid,
            text="VER CÓDIGO XML",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=12, weight="bold"),
            height=44,
            corner_radius=6,
            fg_color="#301A52",
            hover_color="#47267A",
            border_width=1,
            border_color="#A855F7",
            text_color="#C084FC",
            command=self._preview_xml,
        )
        self.btn_preview.grid(row=0, column=2, padx=4, sticky="ew")

        self.btn_export = ctk.CTkButton(
            actions_grid,
            text="SALVAR XML NO PC",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=12, weight="bold"),
            height=44,
            corner_radius=6,
            fg_color="#141E2B",
            hover_color="#1E2D40",
            border_width=1,
            border_color="#334155",
            text_color=AWTheme.TXT_SECONDARY,
            command=self._export_xml,
        )
        self.btn_export.grid(row=0, column=3, padx=4, sticky="ew")

    def _build_winget_tab(self, parent):
        bar_frame = ctk.CTkFrame(parent, fg_color="transparent")
        bar_frame.pack(fill="x", padx=10, pady=(6, 12))

        ctk.CTkLabel(
            bar_frame,
            text="SELECIONE OS PACOTES PARA IMPLANTAÇÃO AUTOMÁTICA PÓS-INSTALAÇÃO (WINGET):",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=11, weight="bold"),
            text_color=AWTheme.TXT_SECONDARY,
        ).pack(side="left")

        btn_box = ctk.CTkFrame(bar_frame, fg_color="transparent")
        btn_box.pack(side="right")

        ctk.CTkButton(
            btn_box,
            text="KIT GAMER",
            height=28,
            width=95,
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=10, weight="bold"),
            fg_color="#4D2600",
            hover_color="#663300",
            border_width=1,
            border_color=AWTheme.AMBER_ACCENT,
            text_color=AWTheme.AMBER_ACCENT,
            corner_radius=4,
            command=self._select_gamer_apps,
        ).pack(side="left", padx=3)

        ctk.CTkButton(
            btn_box,
            text="KIT PRODUTIVO",
            height=28,
            width=110,
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=10, weight="bold"),
            fg_color=AWTheme.CYAN_DARK,
            hover_color="#006677",
            border_width=1,
            border_color=AWTheme.CYAN_ACCENT,
            text_color=AWTheme.CYAN_ACCENT,
            corner_radius=4,
            command=self._select_prod_apps,
        ).pack(side="left", padx=3)

        ctk.CTkButton(
            btn_box,
            text="✔ TODOS",
            height=28,
            width=75,
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=10, weight="bold"),
            fg_color="#141E2B",
            hover_color="#1E2D40",
            corner_radius=4,
            command=self._select_all_apps,
        ).pack(side="left", padx=3)

        ctk.CTkButton(
            btn_box,
            text="✗ LIMPAR",
            height=28,
            width=75,
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=10, weight="bold"),
            fg_color="#141E2B",
            hover_color="#1E2D40",
            corner_radius=4,
            command=self._deselect_all_apps,
        ).pack(side="left", padx=3)

        categories = [
            ("LAUNCHERS & PLATAFORMAS GAMERS", [
                ("Steam", "Valve.Steam", True),
                ("Epic Games Launcher", "EpicGames.EpicGamesLauncher", False),
                ("EA App (Electronic Arts)", "ElectronicArts.EADesktop", False),
                ("Battle.net (Blizzard)", "Blizzard.BattleNet", False),
                ("GOG Galaxy", "GOG.Galaxy", False),
                ("Ubisoft Connect", "Ubisoft.Connect", False),
            ]),
            ("RUNTIMES & BIBLIOTECAS DE JOGOS (ESSENCIAL)", [
                ("Microsoft Visual C++ All-In-One", "Microsoft.VCRedist.2015+.x64", True),
                ("DirectX End-User Runtimes", "Microsoft.DirectX", True),
                (".NET Desktop Runtime 8", "Microsoft.DotNet.DesktopRuntime.8", True),
            ]),
            ("FERRAMENTAS GAMERS, OVERCLOCK & HARDWARE", [
                ("MSI Afterburner", "Guru3D.MSIAfterburner", False),
                ("HWiNFO", "REALiX.HWiNFO", False),
                ("CPU-Z", "CPUID.CPU-Z", False),
                ("GPU-Z", "TechPowerUp.GPU-Z", False),
                ("CrystalDiskInfo", "CrystalDewWorld.CrystalDiskInfo", False),
            ]),
            ("NAVEGADORES DE INTERNET", [
                ("Google Chrome", "Google.Chrome", False),
                ("Opera GX (Gaming Browser)", "Opera.OperaGX", False),
                ("Brave Browser", "Brave.Brave", False),
                ("Mozilla Firefox", "Mozilla.Firefox", False),
            ]),
            ("COMUNICAÇÃO, MÍDIA & STREAMING", [
                ("Discord", "Discord.Discord", False),
                ("OBS Studio (Gravação / Lives)", "OBSProject.OBSStudio", False),
                ("Spotify", "Spotify.Spotify", False),
                ("VLC Media Player", "VideoLAN.VLC", False),
                ("Telegram Desktop", "Telegram.TelegramDesktop", False),
                ("WhatsApp Desktop", "WhatsApp.WhatsApp", False),
            ]),
            ("UTILITÁRIOS, COMPACTADORES & DEV", [
                ("7-Zip", "7zip.7zip", True),
                ("WinRAR", "RARLab.WinRAR", False),
                ("qBittorrent", "qBittorrent.qBittorrent", False),
                ("Visual Studio Code", "Microsoft.VisualStudioCode", False),
                ("Notepad++", "Notepad++.Notepad++", False),
                ("Git", "Git.Git", False),
                ("AnyDesk", "AnyDeskSoftwareGmbH.AnyDesk", False),
            ]),
        ]

        for cat_name, app_list in categories:
            group_card = ctk.CTkFrame(parent, corner_radius=6, fg_color=AWTheme.BG_CARD_INNER, border_width=1, border_color="#1E2838")
            group_card.pack(fill="x", padx=10, pady=4)

            ctk.CTkLabel(
                group_card,
                text=cat_name,
                font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=12, weight="bold"),
                text_color=AWTheme.CYAN_ACCENT,
            ).pack(anchor="w", padx=14, pady=(8, 4))

            grid = ctk.CTkFrame(group_card, fg_color="transparent")
            grid.pack(fill="x", padx=10, pady=(0, 8))
            grid.grid_columnconfigure((0, 1), weight=1)

            for idx, (disp_name, winget_id, default_sel) in enumerate(app_list):
                row = idx // 2
                col = idx % 2
                sw = ctk.CTkSwitch(grid, text=f"{disp_name}  ({winget_id})", progress_color=AWTheme.CYAN_ACCENT)
                if default_sel:
                    sw.select()
                sw.grid(row=row, column=col, padx=8, pady=4, sticky="w")
                self.app_switches[disp_name] = (sw, winget_id)

        custom_card = ctk.CTkFrame(parent, corner_radius=6, fg_color=AWTheme.BG_CARD_INNER, border_width=1, border_color="#1E2838")
        custom_card.pack(fill="x", padx=10, pady=(6, 10))

        ctk.CTkLabel(
            custom_card,
            text="ADICIONAR OUTRO PROGRAMA VIA ID WINGET",
            font=ctk.CTkFont(family=AWTheme.FONT_HEAD, size=12, weight="bold"),
            text_color=AWTheme.AMBER_ACCENT,
        ).pack(anchor="w", padx=14, pady=(8, 2))

        custom_row = ctk.CTkFrame(custom_card, fg_color="transparent")
        custom_row.pack(fill="x", padx=14, pady=(2, 10))

        self.txt_custom_winget = ctk.CTkEntry(
            custom_row,
            placeholder_text="Ex: RiotGames.RiotClient, GIMP.GIMP (Separe por vírgula)",
            fg_color="#080C12",
            border_color="#223044",
            height=34,
        )
        self.txt_custom_winget.pack(side="left", fill="x", expand=True, padx=(0, 10))

    def _start_iso_download(self):
        url = self.txt_iso_url.get().strip()
        if not url or not url.startswith("http"):
            messagebox.showwarning(
                "Link Inválido",
                "Por favor, cole um link direto de download válido gerado no site da Microsoft.",
            )
            return

        save_path = filedialog.asksaveasfilename(
            title="Salvar Imagem ISO do Windows (64-bit)",
            defaultextension=".iso",
            filetypes=[("Imagens ISO do Windows", "*.iso")],
            initialfile="Windows_x64.iso",
        )
        if not save_path:
            return

        self.btn_start_dl.configure(state="disabled")
        self.progress_bar.set(0)
        self.lbl_dl_status.configure(text="[ CONECTANDO AOS SERVIDORES MICROSOFT... ]", text_color=AWTheme.CYAN_ACCENT)

        def progress_cb(pct, down_gb, total_gb, speed_mbps):
            self.after(0, lambda: self._update_iso_dl_progress(pct, down_gb, total_gb, speed_mbps))

        def run():
            try:
                ok = self.iso_downloader.download_file(url, save_path, progress_cb)
                if ok:
                    self.downloaded_iso_path = save_path
                    self.after(0, lambda: self._on_iso_download_finished(save_path))
            except Exception as e:
                err_msg = str(e)
                self.after(0, lambda: messagebox.showerror("Erro de Download", f"Falha no download da ISO: {err_msg}"))
                self.after(0, lambda: self.lbl_dl_status.configure(text="[ FALHA NO DOWNLOAD DA ISO ]", text_color=AWTheme.RED_ACCENT))
            finally:
                self.after(0, lambda: self.btn_start_dl.configure(state="normal"))

        threading.Thread(target=run, daemon=True).start()

    def _update_iso_dl_progress(self, pct, down_gb, total_gb, speed_mbps):
        self.progress_bar.set(pct)
        self.lbl_dl_status.configure(
            text=f"[ BAIXANDO ISO 64-BIT: {down_gb:.2f} GB / {total_gb:.2f} GB ({pct * 100:.1f}%) • TAXA: {speed_mbps:.1f} MB/S ]",
            text_color=AWTheme.GREEN_ACCENT,
        )
        self.lbl_progress.configure(
            text=f"[ DOWNLOAD DE ISO EM ANDAMENTO: {pct * 100:.1f}% ]",
            text_color=AWTheme.CYAN_ACCENT,
        )

    def _on_iso_download_finished(self, file_path):
        self.lbl_dl_status.configure(
            text=f"[ DOWNLOAD CONCLUÍDO COM SUCESSO: {file_path} ]",
            text_color=AWTheme.GREEN_ACCENT,
        )
        messagebox.showinfo(
            "Download Concluído",
            f"A imagem ISO oficial do Windows (64-bit) foi baixada com sucesso!\n\nSalvo em:\n{file_path}\n\nVocê já pode criar seu pendrive bootável clicando em 'CRIAR MÍDIA VIA ISO'.",
        )

    def _select_gamer_apps(self):
        gamer_ids = {
            "Valve.Steam", "EpicGames.EpicGamesLauncher", "ElectronicArts.EADesktop",
            "Discord.Discord", "Guru3D.MSIAfterburner", "Microsoft.VCRedist.2015+.x64",
            "Microsoft.DirectX", "Microsoft.DotNet.DesktopRuntime.8", "7zip.7zip",
            "Opera.OperaGX", "Spotify.Spotify",
        }
        for _, (sw, w_id) in self.app_switches.items():
            if w_id in gamer_ids:
                sw.select()
            else:
                sw.deselect()
        self.lbl_progress.configure(text="[ KIT GAMER SELECIONADO NA ABA 5 ]", text_color=AWTheme.AMBER_ACCENT)

    def _select_prod_apps(self):
        prod_ids = {
            "Google.Chrome", "Mozilla.Firefox", "7zip.7zip", "Microsoft.VisualStudioCode",
            "Notepad++.Notepad++", "Git.Git", "VideoLAN.VLC", "Discord.Discord",
        }
        for _, (sw, w_id) in self.app_switches.items():
            if w_id in prod_ids:
                sw.select()
            else:
                sw.deselect()
        self.lbl_progress.configure(text="[ KIT PRODUTIVIDADE SELECIONADO ]", text_color=AWTheme.CYAN_ACCENT)

    def _select_all_apps(self):
        for _, (sw, _) in self.app_switches.items():
            sw.select()

    def _deselect_all_apps(self):
        for _, (sw, _) in self.app_switches.items():
            sw.deselect()

    def _preset_gamer(self):
        self.sw_bypass_hw.select()
        self.sw_bypass_ms.select()
        self.sw_bypass_nro.select()
        self.sw_bitlocker.select()
        self.sw_telemetry.select()
        self.sw_tips.select()
        self.sw_driver_upd.select()
        self.sw_dark_mode.select()
        self.sw_classic_menu.select()
        self.sw_taskbar_left.select()
        self.sw_widgets.select()
        self.sw_chat.select()
        self.sw_extensions.select()
        self.sw_ultimate_perf.select()
        self.sw_gamer_fps.select()
        self.sw_vbs.select()
        self.sw_debloat.select()
        self._select_gamer_apps()
        self.lbl_progress.configure(text="[ PRESET GAMER EXTREMO ATIVADO ]", text_color=AWTheme.AMBER_ACCENT)

    def _preset_light(self):
        self._preset_clear()
        self.sw_bypass_hw.select()
        self.sw_bypass_ms.select()
        self.sw_bypass_nro.select()
        self.sw_bitlocker.select()
        self.sw_telemetry.select()
        self.sw_dark_mode.select()
        self.sw_extensions.select()
        self.sw_debloat.select()
        self.lbl_progress.configure(text="[ PRESET LEVE & OTIMIZADO ATIVADO ]", text_color=AWTheme.CYAN_ACCENT)

    def _preset_clear(self):
        for sw in [
            self.sw_bypass_hw, self.sw_bypass_ms, self.sw_bypass_nro, self.sw_bitlocker,
            self.sw_wipe_disk, self.sw_telemetry, self.sw_tips, self.sw_driver_upd,
            self.sw_smartscreen, self.sw_defender, self.sw_uac, self.sw_dark_mode,
            self.sw_classic_menu, self.sw_taskbar_left, self.sw_widgets, self.sw_chat,
            self.sw_extensions, self.sw_ultimate_perf, self.sw_gamer_fps, self.sw_vbs,
            self.sw_debloat,
        ]:
            sw.deselect()
        self._deselect_all_apps()
        self.lbl_progress.configure(text="[ TODAS AS OPÇÕES FORAM DESMARCADAS ]", text_color=AWTheme.TXT_MUTED)

    def _get_options(self):
        ver = "11" if "11" in self.seg_win_ver.get() else "10"

        selected_winget = []
        for _, (sw, w_id) in self.app_switches.items():
            if sw.get():
                selected_winget.append(w_id)

        custom_txt = self.txt_custom_winget.get().strip()
        if custom_txt:
            for item in custom_txt.split(","):
                cleaned = item.strip()
                if cleaned and cleaned not in selected_winget:
                    selected_winget.append(cleaned)

        return {
            "win_version": ver,
            "arch": "amd64",
            "username": self.txt_username.get().strip() or "Gamer",
            "password": self.txt_password.get().strip(),
            "computer_name": self.txt_comp_name.get().strip() or "PC-OTIMIZADO",
            "bypass_requirements": bool(self.sw_bypass_hw.get()),
            "bypass_ms_account": bool(self.sw_bypass_ms.get()),
            "bypass_nro": bool(self.sw_bypass_nro.get()),
            "prevent_bitlocker": bool(self.sw_bitlocker.get()),
            "wipe_disk_0": bool(self.sw_wipe_disk.get()),
            "disable_telemetry": bool(self.sw_telemetry.get()),
            "disable_tips": bool(self.sw_tips.get()),
            "disable_driver_updates": bool(self.sw_driver_upd.get()),
            "disable_smartscreen": bool(self.sw_smartscreen.get()),
            "disable_defender": bool(self.sw_defender.get()),
            "disable_uac": bool(self.sw_uac.get()),
            "dark_mode": bool(self.sw_dark_mode.get()),
            "classic_context_menu": bool(self.sw_classic_menu.get()),
            "taskbar_left": bool(self.sw_taskbar_left.get()),
            "disable_widgets": bool(self.sw_widgets.get()),
            "disable_chat": bool(self.sw_chat.get()),
            "show_file_extensions": bool(self.sw_extensions.get()),
            "enable_ultimate_perf": bool(self.sw_ultimate_perf.get()),
            "gamer_tweaks": bool(self.sw_gamer_fps.get()),
            "disable_vbs": bool(self.sw_vbs.get()),
            "remove_bloatware": bool(self.sw_debloat.get()),
            "winget_apps": selected_winget,
        }

    def _refresh_drives(self):
        self.drives = self.usb_mgr.list_usb_drives()
        if self.drives:
            vals = [f"{d['letter']} ({d['total_gb']} GB - {d['fs']}) - {d['name']}" for d in self.drives]
            self.cmb_drives.configure(values=vals)
            self.cmb_drives.set(vals[0])
        else:
            self.cmb_drives.configure(values=["Nenhum pendrive USB detectado"])
            self.cmb_drives.set("Nenhum pendrive USB detectado")

    def _get_selected_drive_path(self):
        val = self.cmb_drives.get()
        for d in self.drives:
            if d["letter"] in val:
                return d["path"]
        return None

    def _format_selected_usb(self):
        drive_path = self._get_selected_drive_path()
        if not drive_path:
            messagebox.showwarning("Aviso", "Selecione um pendrive USB conectado na lista acima.")
            return

        try:
            drive_letter = self.usb_mgr._normalize_drive_letter(drive_path)
        except ValueError as exc:
            messagebox.showerror("Unidade inválida", str(exc))
            return

        confirm = messagebox.askyesno(
            "Confirmar Formatação",
            f"ATENÇÃO: Todos os dados da unidade {drive_path} serão apagados e formatados em NTFS.\n\nDeseja continuar?",
        )
        if not confirm:
            return

        self.btn_format_usb.configure(state="disabled")
        self.lbl_progress.configure(text=f"[ FORMATANDO {drive_path} EM NTFS... ]", text_color=AWTheme.AMBER_ACCENT)

        def run():
            ok = self.usb_mgr.format_drive(drive_letter, filesystem="NTFS", label="WIN_BOOT")
            self.after(0, lambda: self._on_format_done(drive_path, ok))

        threading.Thread(target=run, daemon=True).start()

    def _on_format_done(self, drive_path, ok):
        self.btn_format_usb.configure(state="normal")
        self._refresh_drives()
        if ok:
            self.lbl_progress.configure(text=f"[ UNIDADE {drive_path} FORMATADA EM NTFS COM SUCESSO ]", text_color=AWTheme.GREEN_ACCENT)
            messagebox.showinfo("Sucesso", f"Unidade {drive_path} formatada em NTFS com sucesso!")
        else:
            self.lbl_progress.configure(text=f"[ FALHA AO FORMATAR {drive_path} ]", text_color=AWTheme.RED_ACCENT)
            messagebox.showerror("Erro", f"Não foi possível formatar a unidade {drive_path}. Verifique se ela não está em uso.")

    def _inject_to_usb(self):
        drive_path = self._get_selected_drive_path()
        if not drive_path:
            messagebox.showwarning("Aviso", "Selecione um pendrive USB conectado na lista acima.")
            return

        try:
            opts = self._get_options()
            out_file = self.usb_mgr.inject_unattend(drive_path, opts)
            messagebox.showinfo(
                "Instalação Autônoma Gravada",
                f"Sucesso! Arquivo autounattend.xml gravado em:\n{out_file}\n\n"
                f"Total de programas para auto-instalação: {len(opts['winget_apps'])}\n"
                "Agora ao dar boot por este pendrive, o Windows instalará sem telas de perguntas!",
            )
            self.lbl_progress.configure(text=f"[ GRAVADO COM SUCESSO EM {out_file} ]", text_color=AWTheme.GREEN_ACCENT)
        except Exception as e:
            messagebox.showerror("Erro", f"Falha ao gravar no pendrive: {str(e)}")

    def _preview_xml(self):
        opts = self._get_options()
        xml_content = self.unattend_gen.generate(opts)

        preview_win = ctk.CTkToplevel(self)
        preview_win.title("Pré-visualização do autounattend.xml // Deployment Matrix")
        preview_win.geometry("880x660")
        preview_win.configure(fg_color=AWTheme.BG_ROOT)

        txt = ctk.CTkTextbox(
            preview_win,
            font=ctk.CTkFont(family=AWTheme.FONT_CODE, size=11),
            fg_color=AWTheme.BG_CARD_INNER,
            text_color=AWTheme.CYAN_ACCENT,
        )
        txt.pack(fill="both", expand=True, padx=16, pady=16)
        txt.insert("1.0", xml_content)

    def _export_xml(self):
        opts = self._get_options()
        path = filedialog.asksaveasfilename(
            defaultextension=".xml",
            filetypes=[("Arquivo XML", "*.xml")],
            initialfile="autounattend.xml",
        )
        if path:
            try:
                self.unattend_gen.save_to_file(path, opts)
                messagebox.showinfo("Sucesso", f"Arquivo autounattend.xml exportado para:\n{path}")
                self.lbl_progress.configure(text=f"[ EXPORTADO PARA {path} ]", text_color=AWTheme.GREEN_ACCENT)
            except Exception as e:
                messagebox.showerror("Erro", f"Falha ao salvar arquivo: {str(e)}")

    def _create_from_iso(self):
        drive_path = self._get_selected_drive_path()
        if not drive_path:
            messagebox.showwarning("Aviso", "Selecione um pendrive USB de destino.")
            return

        initial_file = self.downloaded_iso_path if (self.downloaded_iso_path and os.path.exists(self.downloaded_iso_path)) else None

        iso_file = filedialog.askopenfilename(
            title="Selecione a Imagem ISO do Windows (64-bit)",
            filetypes=[("Imagens ISO do Windows (64-bit)", "*.iso")],
            initialdir=os.path.dirname(initial_file) if initial_file else None,
            initialfile=os.path.basename(initial_file) if initial_file else None,
        )
        if not iso_file:
            return

        confirm = messagebox.askyesno(
            "Confirmar Mídia Bootável",
            f"A imagem ISO (64-bit) será montada e seus arquivos copiados para {drive_path} junto com o autounattend.xml.\n\nDeseja iniciar?",
        )
        if not confirm:
            return

        opts = self._get_options()
        self.btn_create_full.configure(state="disabled")
        self.progress_bar.set(0)

        def progress_cb(msg, pct):
            self.after(0, lambda: self._update_create_progress(msg, pct))

        def run():
            try:
                self.usb_mgr.create_bootable_from_iso(iso_file, drive_path, opts, progress_cb)
                self.after(0, lambda: messagebox.showinfo("Sucesso", "Mídia bootável (64-bit) criada com sucesso no pendrive!"))
            except Exception as e:
                err_msg = str(e)
                self.after(0, lambda: messagebox.showerror("Erro", f"Erro: {err_msg}"))
            finally:
                self.after(0, lambda: self.btn_create_full.configure(state="normal"))

        threading.Thread(target=run, daemon=True).start()

    def _update_create_progress(self, msg, pct):
        self.lbl_progress.configure(text=f"[ {msg.upper()} ]", text_color=AWTheme.CYAN_ACCENT)
        self.progress_bar.set(pct)
