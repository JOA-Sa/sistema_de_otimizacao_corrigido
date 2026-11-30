"""Bridge between the HTML interface and Windows optimization features."""

import hashlib
import json
import os
import re
import subprocess
import webbrowser
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
import threading
import time

import psutil

from core.gpu_tuning import GpuTuning
from core.disk_cleaner import DiskCleaner
from core.hardware_control import HardwareController
from core.memory_cleaner import WinMemoryCleanerNative, get_ram_status
from core.iso_catalog import CATALOG, resolve_iso
from core.iso_downloader import ISODownloader, is_allowed_microsoft_https_url
from core.usb_boot import USBManager


class SystemAPI:
    """Small JavaScript API backed by cached, once-per-second telemetry."""

    PROCESS_REFRESH_SECONDS = 5

    def __init__(self, user_profile_path=None):
        self.gpu_tuning = GpuTuning()
        self.hardware = HardwareController()
        self.memory_cleaner = WinMemoryCleanerNative()
        self.disk_cleaner = DiskCleaner(user_profile_path)
        self.usb_manager = USBManager()
        self.iso_downloader = ISODownloader()
        self._window = None
        self._usb_status_lock = threading.RLock()
        self._usb_status = {"busy": False, "operation": None, "message": "Pronto para criar sua mídia de instalação.", "percent": 0, "error": None, "result": None}
        self._lock = threading.RLock()
        self._cache_lock = threading.RLock()
        self._gpu_cache = {}
        self._process_cache = []
        self._components_cache = {"cpu_name": None, "gpus": [], "ram_modules": [], "ram_frequency_label": "Consultando módulos…"}
        self._snapshot = {
            "ready": False,
            "profile": None,
            "ram": {},
            "cpu": {},
            "gpu": {},
            "components": self._components_cache,
            "disk": {"read_mbps": 0, "write_mbps": 0},
            "processes": [],
            "updated_at": None,
            "error": None,
        }
        self._last_disk_io = None
        self._last_disk_sample_at = None
        psutil.cpu_percent(interval=None)
        threading.Thread(target=self._telemetry_loop, name="telemetry", daemon=True).start()
        threading.Thread(target=self._gpu_loop, name="gpu-telemetry", daemon=True).start()
        threading.Thread(target=self._process_loop, name="process-telemetry", daemon=True).start()
        threading.Thread(target=self._components_loop, name="hardware-identification", daemon=True).start()

    def apply_gpu_offset(self, domain, value):
        return self.gpu_tuning.set_offset(domain, value)

    def apply_gpu_clock(self, mhz):
        return self.gpu_tuning.set_clock(mhz)

    def apply_gpu_curve(self, low, high):
        return self.gpu_tuning.set_curve(low, high)

    def restore_gpu_controls(self):
        return self.gpu_tuning.restore()

    def get_snapshot(self):
        with self._lock:
            return dict(self._snapshot)

    def _telemetry_loop(self):
        while True:
            started = time.monotonic()
            try:
                snapshot = self._read_snapshot(started)
                with self._lock:
                    snapshot["profile"] = self._snapshot.get("profile")
                    self._snapshot = snapshot
            except Exception as exc:
                with self._lock:
                    self._snapshot["error"] = str(exc)[:180]
            time.sleep(max(0.05, 1 - (time.monotonic() - started)))

    def _gpu_loop(self):
        while True:
            started = time.monotonic()
            try:
                self.gpu_tuning.tick()
                gpu = self.hardware.get_gpu_info()
                gpu["tuning"] = self.gpu_tuning.status()
                with self._cache_lock:
                    self._gpu_cache = gpu
            except Exception:
                pass
            time.sleep(max(0.05, 1 - (time.monotonic() - started)))

    def _process_loop(self):
        while True:
            started = time.monotonic()
            try:
                processes = self._read_top_processes()
                with self._cache_lock:
                    self._process_cache = processes
            except Exception:
                pass
            time.sleep(max(0.1, self.PROCESS_REFRESH_SECONDS - (time.monotonic() - started)))

    def _components_loop(self):
        try:
            components = self._collect_hardware_components()
            with self._cache_lock:
                self._components_cache = components
        except Exception:
            with self._cache_lock:
                if not self._components_cache.get("cpu_name"):
                    self._components_cache["cpu_name"] = "Nome indisponível no Windows"
                self._components_cache["ram_frequency_label"] = "Frequência não informada pelo firmware"

    def _collect_hardware_components(self):
        script = r"""
$ErrorActionPreference = 'Stop'
$cpu = Get-CimInstance -ClassName Win32_Processor -ErrorAction Stop | Select-Object -First 1 -ExpandProperty Name
$video = @(Get-CimInstance -ClassName Win32_VideoController -ErrorAction SilentlyContinue | ForEach-Object {
  [PSCustomObject]@{ name = $_.Name; pnp_id = $_.PNPDeviceID; adapter_ram_bytes = $_.AdapterRAM }
})
$memory = @(Get-CimInstance -ClassName Win32_PhysicalMemory -ErrorAction SilentlyContinue | ForEach-Object {
  [PSCustomObject]@{ locator = $_.DeviceLocator; manufacturer = $_.Manufacturer; part_number = $_.PartNumber; speed = $_.Speed; configured_speed = $_.ConfiguredClockSpeed; capacity_bytes = $_.Capacity; memory_type = $_.SMBIOSMemoryType }
})
[PSCustomObject]@{ cpu_name = $cpu; gpus = $video; ram_modules = $memory } | ConvertTo-Json -Depth 4 -Compress
"""
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            text=True,
            check=True,
            timeout=15,
            creationflags=0x08000000,
        )
        payload = json.loads(result.stdout.lstrip("\ufeff"))
        raw_gpus = payload.get("gpus") or []
        raw_memory = payload.get("ram_modules") or []
        if isinstance(raw_gpus, dict):
            raw_gpus = [raw_gpus]
        if isinstance(raw_memory, dict):
            raw_memory = [raw_memory]

        gpus = []
        for item in raw_gpus:
            name = (item.get("name") or "Adaptador gráfico").strip()
            pnp_id = (item.get("pnp_id") or "").upper()
            lower_name = name.lower()
            adapter_ram = int(item.get("adapter_ram_bytes") or 0)
            if ("VEN_8086" in pnp_id or "intel" in lower_name) and "arc" not in lower_name:
                gpu_type = "Integrada"
            elif "VEN_10DE" in pnp_id or "nvidia" in lower_name or "geforce" in lower_name or "intel arc" in lower_name:
                gpu_type = "Dedicada"
            elif "VEN_1002" in pnp_id or "amd" in lower_name or "radeon" in lower_name:
                integrated_amd = any(label in lower_name for label in ("radeon(tm) graphics", "radeon graphics", "radeon 780m", "radeon 760m", "radeon 680m", "radeon 660m", "vega graphics"))
                discrete_amd = " rx " in " " + lower_name + " " or "radeon pro" in lower_name
                if discrete_amd or (adapter_ram >= 1024 ** 3 and not integrated_amd):
                    gpu_type = "Dedicada"
                elif integrated_amd or adapter_ram < 512 * 1024 ** 2:
                    gpu_type = "Integrada"
                else:
                    gpu_type = "Tipo não identificado"
            else:
                gpu_type = "Tipo não identificado"
            gpus.append({"name": name, "type": gpu_type})

        memory_types = {24: "DDR3", 26: "DDR4", 34: "DDR5", 35: "LPDDR5"}
        modules = []
        for item in raw_memory:
            speed = int(item.get("configured_speed") or item.get("speed") or 0)
            rated_speed = int(item.get("speed") or 0)
            capacity = int(item.get("capacity_bytes") or 0)
            memory_type = memory_types.get(int(item.get("memory_type") or 0), "RAM")
            modules.append({
                "name": (item.get("locator") or "Módulo de memória").strip(),
                "manufacturer": (item.get("manufacturer") or "").strip(),
                "part_number": (item.get("part_number") or "").strip(),
                "capacity_gb": round(capacity / (1024 ** 3), 1),
                "speed_mhz": speed,
                "rated_speed_mhz": rated_speed,
                "type": memory_type,
            })
        speeds = sorted({module["speed_mhz"] for module in modules if module["speed_mhz"] > 0})
        if speeds:
            speed_label = " / ".join(str(speed) for speed in speeds) + " MHz"
            frequency_label = (str(len(modules)) + (" módulos · " if len(modules) != 1 else " módulo · ")) + speed_label
        else:
            frequency_label = "Frequência não informada pelo firmware"
        return {
            "cpu_name": (payload.get("cpu_name") or "Processador não identificado").strip(),
            "gpus": gpus,
            "ram_modules": modules,
            "ram_frequency_label": frequency_label,
        }

    def _read_snapshot(self, now):
        disk_io = psutil.disk_io_counters()
        disk = {"read_mbps": 0.0, "write_mbps": 0.0}
        if disk_io is not None and self._last_disk_io is not None:
            elapsed = max(0.001, now - self._last_disk_sample_at)
            disk = {
                "read_mbps": max(0, disk_io.read_bytes - self._last_disk_io[0]) / elapsed / (1024 * 1024),
                "write_mbps": max(0, disk_io.write_bytes - self._last_disk_io[1]) / elapsed / (1024 * 1024),
            }
        if disk_io is not None:
            self._last_disk_io = (disk_io.read_bytes, disk_io.write_bytes)
            self._last_disk_sample_at = now

        with self._cache_lock:
            gpu = dict(self._gpu_cache)
            processes = list(self._process_cache)
            components = {
                **self._components_cache,
                "gpus": list(self._components_cache.get("gpus", [])),
                "ram_modules": list(self._components_cache.get("ram_modules", [])),
            }
        return {
            "ready": True,
            "profile": None,
            "ram": get_ram_status(),
            "cpu": self.hardware.get_cpu_info(),
            "gpu": gpu,
            "components": components,
            "disk": disk,
            "processes": processes,
            "updated_at": time.time(),
            "error": None,
        }

    @staticmethod
    def _read_top_processes():
        logical_cores = max(1, psutil.cpu_count(logical=True) or 1)
        processes = []
        for process in psutil.process_iter(["pid", "name"]):
            try:
                processes.append({
                    "pid": process.info["pid"],
                    "name": process.info.get("name") or "Processo sem nome",
                    "cpu_pct": max(0.0, process.cpu_percent(interval=None) / logical_cores),
                    "memory_mb": process.memory_info().rss / (1024 * 1024),
                })
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
        processes.sort(key=lambda item: (item["cpu_pct"], item["memory_mb"]), reverse=True)
        return processes[:5]
    def apply_profile(self, profile):
        if profile not in ("silent", "balanced", "gamer", "turbo"):
            return {"ok": False, "message": "Perfil inválido."}
        ok = self.hardware.set_fan_and_power_profile(profile)
        if ok:
            with self._lock:
                self._snapshot["profile"] = profile
            labels = {"silent": "Silencioso", "balanced": "Equilibrado", "gamer": "Desempenho", "turbo": "Máximo"}
            return {"ok": True, "profile": profile, "message": "Perfil " + labels[profile] + " aplicado."}
        return {"ok": False, "message": "O Windows não conseguiu aplicar este perfil de energia."}

    def set_gpu_power_limit(self, watts):
        if not self.hardware.has_nvidia:
            return {"ok": False, "message": "O limite manual de energia está disponível para placas NVIDIA compatíveis."}
        try:
            requested = int(watts)
        except (TypeError, ValueError):
            return {"ok": False, "message": "Valor de energia inválido."}
        ok = self.hardware.set_nvidia_power_limit(requested)
        if ok:
            return {"ok": True, "watts": int(self.hardware.get_gpu_info().get("power_limit_watts") or requested), "message": "Limite de energia da GPU aplicado."}
        return {"ok": False, "message": "O driver da GPU não aceitou a alteração."}

    def clean_memory(self, options):
        options = options or {}

        def clean():
            before = get_ram_status()
            details = []
            failures = []
            if options.get("processes"):
                result = self.memory_cleaner.process_results()
                details.append(f"Processos atendidos: {result.Completed}. Acesso negado: {result.Denied}. Outras falhas: {result.OtherFailures}.")
                if not result.Completed or result.OtherFailures:
                    failures.append("processos")
            if options.get("cache"):
                ok = self.memory_cleaner.empty_system_working_set()
                details.append("Cache do sistema " + ("limpo." if ok else "não pôde ser limpo."))
                if not ok:
                    failures.append("cache")
            if options.get("modified"):
                ok = self.memory_cleaner.flush_modified_list()
                details.append("Páginas modificadas " + ("descarregadas." if ok else "não puderam ser descarregadas."))
                if not ok:
                    failures.append("páginas modificadas")
            if options.get("standby"):
                ok = self.memory_cleaner.purge_standby_list()
                details.append("Lista em espera " + ("limpa." if ok else "não pôde ser limpa."))
                if not ok:
                    failures.append("lista em espera")
            if options.get("low_standby"):
                ok = self.memory_cleaner.purge_low_priority_standby_list()
                details.append("Lista de baixa prioridade " + ("limpa." if ok else "não pôde ser limpa."))
                if not ok:
                    failures.append("lista de baixa prioridade")
            after = get_ram_status()
            available_gain = max(0, round((after["raw_avail"] - before["raw_avail"]) / (1024 * 1024), 1))
            return {
                "ok": not failures,
                "available_gain_mb": available_gain,
                "delta_mb": round((after["raw_avail"] - before["raw_avail"]) / 1048576, 1),
                "before": before,
                "details": details,
                "failed_actions": failures,
                "ram": after,
            }

        return clean()

    def get_disk_targets(self):
        return [
            {
                "key": target.key,
                "name": target.name,
                "description": target.description,
                "default_selected": target.default_selected,
            }
            for target in self.disk_cleaner.targets
        ]

    def scan_disk(self):
        results = self.disk_cleaner.scan()
        return {
            "ok": True,
            "items": results,
            "total_bytes": sum(item["bytes"] for item in results.values()),
            "total_files": sum(item["files"] for item in results.values()),
        }

    def clean_disk(self, selected_keys, empty_recycle_bin=False):
        empty_recycle_bin = self._option_enabled(empty_recycle_bin, False)
        valid_keys = {target.key for target in self.disk_cleaner.targets}
        selected = [key for key in (selected_keys or []) if key in valid_keys]
        if not selected and not empty_recycle_bin:
            return {"ok": False, "message": "Selecione pelo menos um item para limpar."}
        names = [target.name for target in self.disk_cleaner.targets if target.key in selected]
        details = "Itens selecionados: " + (", ".join(names) if names else "nenhum")
        if empty_recycle_bin:
            details += ". A Lixeira será esvaziada permanentemente."
        if not self._confirm("Confirmar limpeza", details + " Deseja continuar?"):
            return {"ok": False, "cancelled": True, "message": "Limpeza cancelada."}
        result = self.disk_cleaner.clean(selected, empty_recycle_bin=bool(empty_recycle_bin))
        recycle_failed = result["recycle_bin_requested"] and not result["recycle_bin_emptied"]
        result["partial"] = bool(result["failed_files"] or recycle_failed)
        result["ok"] = not result["partial"]
        return result

    def _set_window(self, window):
        self._window = window

    @staticmethod
    def get_usb_schema():
        groups = [
            {"id": "install", "title": "Instalação e compatibilidade", "items": [
                {"key": "bypass_requirements", "label": "Ignorar requisitos do Windows 11 (TPM, Secure Boot e CPU)", "default": True},
                {"key": "bypass_ms_account", "label": "Permitir configurar uma conta local", "default": True},
                {"key": "bypass_nro", "label": "Permitir instalação sem conexão de rede", "default": True},
                {"key": "prevent_bitlocker", "label": "Evitar ativação automática do BitLocker", "default": True},
                {"key": "wipe_disk_0", "label": "Apagar automaticamente o Disco 0 durante a instalação", "default": False, "danger": True},
            ]},
            {"id": "privacy", "title": "Privacidade e segurança", "items": [
                {"key": "disable_telemetry", "label": "Reduzir telemetria e diagnósticos", "default": True},
                {"key": "disable_tips", "label": "Desativar dicas e sugestões", "default": True},
                {"key": "disable_driver_updates", "label": "Bloquear drivers pelo Windows Update", "default": True},
                {"key": "disable_smartscreen", "label": "Desativar SmartScreen", "default": False, "danger": True},
                {"key": "disable_defender", "label": "Desativar Windows Defender", "default": False, "danger": True},
                {"key": "disable_uac", "label": "Desativar avisos do UAC", "default": False, "danger": True},
            ]},
            {"id": "gaming", "title": "Visual e otimizações gamer", "items": [
                {"key": "dark_mode", "label": "Ativar tema escuro", "default": True},
                {"key": "classic_context_menu", "label": "Usar menu de contexto clássico", "default": True},
                {"key": "taskbar_left", "label": "Alinhar Iniciar à esquerda", "default": True},
                {"key": "disable_widgets", "label": "Ocultar Widgets", "default": True},
                {"key": "disable_chat", "label": "Ocultar Chat/Teams", "default": True},
                {"key": "show_file_extensions", "label": "Exibir extensões de arquivos", "default": True},
                {"key": "enable_ultimate_perf", "label": "Ativar plano de energia de alto desempenho", "default": True},
                {"key": "gamer_tweaks", "label": "Aplicar ajustes para jogos", "default": True},
                {"key": "disable_vbs", "label": "Desativar VBS / isolamento do núcleo", "default": False, "danger": True},
                {"key": "remove_bloatware", "label": "Remover aplicativos pré-instalados selecionados", "default": True},
            ]},
        ]
        apps = [
            {"category": "Launchers e plataformas gamer", "items": [("Steam", "Valve.Steam", True), ("Epic Games", "EpicGames.EpicGamesLauncher", False), ("EA App", "ElectronicArts.EADesktop", False), ("Battle.net", "Blizzard.BattleNet", False), ("GOG Galaxy", "GOG.Galaxy", False), ("Ubisoft Connect", "Ubisoft.Connect", False)]},
            {"category": "Runtimes de jogos", "items": [("Visual C++ Runtime", "Microsoft.VCRedist.2015+.x64", True), ("DirectX Runtime", "Microsoft.DirectX", True), (".NET Desktop Runtime 8", "Microsoft.DotNet.DesktopRuntime.8", True)]},
            {"category": "Ferramentas e hardware", "items": [("MSI Afterburner", "Guru3D.MSIAfterburner", False), ("HWiNFO", "REALiX.HWiNFO", False), ("CPU-Z", "CPUID.CPU-Z", False), ("GPU-Z", "TechPowerUp.GPU-Z", False), ("CrystalDiskInfo", "CrystalDewWorld.CrystalDiskInfo", False)]},
            {"category": "Navegadores", "items": [("Google Chrome", "Google.Chrome", False), ("Opera GX", "Opera.OperaGX", False), ("Brave", "Brave.Brave", False), ("Mozilla Firefox", "Mozilla.Firefox", False)]},
            {"category": "Comunicação e mídia", "items": [("Discord", "Discord.Discord", False), ("OBS Studio", "OBSProject.OBSStudio", False), ("Spotify", "Spotify.Spotify", False), ("VLC", "VideoLAN.VLC", False), ("Telegram", "Telegram.TelegramDesktop", False), ("WhatsApp", "WhatsApp.WhatsApp", False)]},
            {"category": "Utilitários e desenvolvimento", "items": [("7-Zip", "7zip.7zip", True), ("WinRAR", "RARLab.WinRAR", False), ("qBittorrent", "qBittorrent.qBittorrent", False), ("Visual Studio Code", "Microsoft.VisualStudioCode", False), ("Notepad++", "Notepad++.Notepad++", False), ("Git", "Git.Git", False), ("AnyDesk", "AnyDeskSoftwareGmbH.AnyDesk", False)]},
        ]
        return {"groups": groups, "apps": apps, "defaults": {"win_version": "11", "username": "Gamer", "password": "", "computer_name": "PC-OTIMIZADO"}}

    def get_usb_drives(self):
        return self.usb_manager.list_usb_drives()

    def _get_usb_drive(self, requested_path):
        requested = os.path.normcase(os.path.normpath(str(requested_path or "")))
        for drive in self.usb_manager.list_usb_drives():
            actual = os.path.normcase(os.path.normpath(drive.get("path", "")))
            if actual and actual == requested:
                return drive
        raise ValueError("O pendrive selecionado não está conectado ou não foi reconhecido como unidade USB.")

    def _revalidate_usb_drive(self, expected):
        current = self._get_usb_drive(expected.get("path"))
        fields = ("volume_id", "unique_id", "serial_number", "disk_number")
        compared = False
        for field in fields:
            expected_value = str(expected.get(field) or "").strip().casefold()
            current_value = str(current.get(field) or "").strip().casefold()
            if expected_value:
                compared = True
                if not current_value or expected_value != current_value:
                    raise RuntimeError("A unidade USB mudou desde a seleção. Atualize a lista e escolha o destino novamente.")
        if not compared:
            raise RuntimeError("Não foi possível confirmar a identidade da unidade USB com segurança.")
        return current

    def _confirm(self, title, message):
        if self._window is None:
            return False
        try:
            return bool(self._window.create_confirmation_dialog(title, message))
        except Exception:
            return False

    @staticmethod
    def open_external_url(url):
        try:
            parsed = urlparse(str(url or ""))
            host = (parsed.hostname or "").lower().rstrip(".")
            allowed = ("microsoft.com", "amd.com", "nvidia.com")
            trusted_host = any(host == domain or host.endswith("." + domain) for domain in allowed)
            if (
                parsed.scheme.lower() != "https"
                or not trusted_host
                or parsed.username is not None
                or parsed.password is not None
                or parsed.port not in (None, 443)
            ):
                return {"ok": False, "message": "Este link externo não foi permitido."}
            return {"ok": bool(webbrowser.open(parsed.geturl())), "message": "Link aberto no navegador padrão."}
        except (TypeError, ValueError):
            return {"ok": False, "message": "O link externo é inválido."}

    @staticmethod
    def _validated_sha256(value):
        expected = str(value or "").strip().lower()
        if not expected:
            return ""
        if not re.fullmatch(r"[0-9a-f]{64}", expected):
            raise ValueError("Informe um SHA-256 com exatamente 64 caracteres hexadecimais.")
        return expected

    @staticmethod
    def _option_enabled(value, default=False):
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)) and value in (0, 1):
            return bool(value)
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in ("true", "1", "yes", "sim"):
                return True
            if normalized in ("false", "0", "no", "não", "nao"):
                return False
        return default

    @staticmethod
    def _sha256_file(file_path, progress=None):
        digest = hashlib.sha256()
        size = os.path.getsize(file_path)
        read = 0
        with open(file_path, "rb") as stream:
            while True:
                chunk = stream.read(4 * 1024 * 1024)
                if not chunk:
                    break
                digest.update(chunk)
                read += len(chunk)
                if progress:
                    progress(read / size if size else 1.0)
        return digest.hexdigest()

    def _normalize_usb_options(self, values):
        if not isinstance(values, dict):
            raise ValueError("As opções da mídia são inválidas.")
        defaults = {
            "bypass_requirements": True, "bypass_ms_account": True, "bypass_nro": True,
            "prevent_bitlocker": True, "wipe_disk_0": False, "disable_telemetry": True,
            "disable_tips": True, "disable_driver_updates": True, "disable_smartscreen": False,
            "disable_defender": False, "disable_uac": False, "dark_mode": True,
            "classic_context_menu": True, "taskbar_left": True, "disable_widgets": True,
            "disable_chat": True, "show_file_extensions": True, "enable_ultimate_perf": True,
            "gamer_tweaks": True, "disable_vbs": False, "remove_bloatware": True,
            "install_network_driver": False, "install_video_driver": False,
        }
        options = {
            key: self._option_enabled(values.get(key), default)
            for key, default in defaults.items()
        }
        # The destructive install option must arrive as an actual checked boolean.
        options["wipe_disk_0"] = values.get("wipe_disk_0") is True
        username = str(values.get("username") or "").strip()
        computer_name = str(values.get("computer_name") or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,19}", username) or username.endswith((".", " ")):
            raise ValueError("O nome da conta deve ter de 1 a 20 caracteres; use letras, números, espaço, ponto, hífen ou sublinhado e não termine com ponto ou espaço.")
        if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,13}[A-Za-z0-9])?", computer_name):
            raise ValueError("O nome do computador deve ter de 1 a 15 letras, números ou hífens, sem hífen no início ou no fim.")
        password = str(values.get("password") or "")
        if len(password) > 128:
            raise ValueError("A senha pode ter no máximo 128 caracteres.")

        options.update({
            "win_version": "10" if str(values.get("win_version", "11")) == "10" else "11",
            "arch": "amd64",
            "username": username,
            "password": password,
            "computer_name": computer_name,
            "iso_sha256": self._validated_sha256(values.get("iso_sha256")),
        })
        app_ids = []
        for item in values.get("winget_apps", []):
            app_id = str(item).strip()
            if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,119}", app_id) and app_id not in app_ids:
                app_ids.append(app_id)
        custom = str(values.get("custom_winget") or "")
        for app_id in custom.split(","):
            app_id = app_id.strip()
            if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,119}", app_id) and app_id not in app_ids:
                app_ids.append(app_id)
        options["winget_apps"] = app_ids
        return options

    def select_usb_iso(self):
        if self._window is None:
            return None
        import webview
        paths = self._window.create_file_dialog(
            webview.FileDialog.OPEN,
            allow_multiple=False,
            file_types=("Windows ISO (*.iso)",),
        )
        return paths[0] if paths else None

    def choose_iso_save_path(self):
        return self._choose_iso_destination("Windows_x64.iso")

    def _choose_iso_destination(self, filename, file_filter="ISO image (*.iso)"):
        if self._window is None:
            return None
        import webview
        paths = self._window.create_file_dialog(
            webview.FileDialog.SAVE,
            save_filename=filename,
            file_types=(file_filter,),
        )
        return paths[0] if paths else None

    def choose_unattend_save_path(self):
        if self._window is None:
            return None
        import webview
        paths = self._window.create_file_dialog(
            webview.FileDialog.SAVE,
            save_filename="autounattend.xml",
            file_types=("XML file (*.xml)",),
        )
        return paths[0] if paths else None

    def select_usb_driver_folder(self):
        if self._window is None:
            return None
        import webview
        paths = self._window.create_file_dialog(webview.FileDialog.FOLDER)
        if not paths:
            return None
        return self.usb_manager.inspect_driver_folder(paths[0])

    def _get_usb_driver_sources(self, values, options):
        values = values or {}
        sources = {}
        for enabled_key, source_key, target_key, label in (
            ("install_network_driver", "network_driver_folder", "Network", "rede/Wi-Fi"),
            ("install_video_driver", "video_driver_folder", "Video", "vídeo AMD/NVIDIA"),
        ):
            if not options.get(enabled_key):
                continue
            folder = values.get(source_key)
            if not folder:
                raise ValueError("Selecione a pasta com arquivos .INF do driver de " + label + ".")
            info = self.usb_manager.inspect_driver_folder(folder)
            sources[target_key] = info["path"]
        return sources

    def get_usb_status(self):
        with self._usb_status_lock:
            return dict(self._usb_status)

    def _set_usb_status(self, **values):
        with self._usb_status_lock:
            self._usb_status.update(values)

    def _start_usb_task(self, operation, action, on_start=None, catalog_id=None):
        with self._usb_status_lock:
            if self._usb_status["busy"]:
                return {"ok": False, "message": "Outra operação de pendrive já está em andamento."}
            if on_start:
                on_start()
            task_id = self._usb_status.get("task_id", 0) + 1
            self._usb_status = {
                "task_id": task_id, "catalog_id": catalog_id, "busy": True,
                "operation": operation, "message": "Preparando operação…", "percent": 0,
                "indeterminate": operation == "download", "error": None, "result": None,
            }

        def progress(message, percent=None, *, receiving=False):
            self._set_usb_status(message=str(message), percent=max(0, min(1, float(percent or 0))),
                                 indeterminate=percent is None, receiving=receiving)

        def run():
            try:
                result = action(progress)
                message = result.get("message", "Operação concluída com sucesso.") if isinstance(result, dict) else "Operação concluída com sucesso."
                outcome = result if isinstance(result, dict) else {"ok": bool(result)}
                self._set_usb_status(busy=False, message=message, percent=int(bool(outcome.get("ok"))),
                                     indeterminate=False, result=outcome)
            except Exception as exc:
                self._set_usb_status(busy=False, message=str(exc)[:240], error=str(exc)[:240],
                                     indeterminate=False, percent=0)

        threading.Thread(target=run, name="usb-" + operation, daemon=True).start()
        return {"ok": True, "task_id": task_id, "message": "Operação iniciada."}

    def format_usb_drive(self, drive_path, filesystem="NTFS"):
        filesystem = str(filesystem).upper()
        if filesystem not in ("NTFS", "FAT32", "EXFAT"):
            return {"ok": False, "message": "Sistema de arquivos não permitido."}
        try:
            drive = self._get_usb_drive(drive_path)
        except ValueError as exc:
            return {"ok": False, "message": str(exc)}

        summary = (
            f"Formatar {drive.get('name') or 'unidade USB'} ({drive['letter']}, "
            f"{drive.get('total_gb', '?')} GB, {drive.get('fs') or 'sistema desconhecido'}) apagará todos os dados. "
            "Unidades USB também podem ser HDs externos. Deseja continuar?"
        )
        if not self._confirm("Confirmar formatação", summary):
            return {"ok": False, "cancelled": True, "message": "Formatação cancelada."}

        def action(progress):
            drive_now = self._revalidate_usb_drive(drive)
            progress("Formatando " + drive["letter"] + " em " + filesystem + "…", 0.2)
            if not self.usb_manager.format_drive(drive_now["letter"][0], filesystem=filesystem, label="CCB_WINDOWS"):
                raise RuntimeError("O Windows não conseguiu formatar o pendrive.")
            return {"ok": True, "message": "Pendrive formatado em " + filesystem + "."}
        return self._start_usb_task("format", action)

    def download_usb_iso(self, url, save_path, expected_sha256=""):
        url = str(url or "").strip()
        if not is_allowed_microsoft_https_url(url):
            return {"ok": False, "message": "Use um link HTTPS de download da Microsoft."}
        try:
            expected_sha256 = self._validated_sha256(expected_sha256)
        except ValueError as exc:
            return {"ok": False, "message": str(exc)}

        return self._download_iso(save_path, url=url, expected_sha256=expected_sha256)

    def download_catalog_iso(self, catalog_id):
        if not isinstance(catalog_id, str) or catalog_id not in CATALOG:
            return {"ok": False, "message": "Escolha um sistema da lista."}
        if self.get_usb_status()["busy"]:
            return {"ok": False, "message": "Aguarde a operação em andamento."}
        save_path = self._choose_iso_destination(CATALOG[catalog_id]["filename"])
        if not save_path:
            return {"ok": False, "cancelled": True, "message": "Download cancelado."}
        return self._download_iso(save_path, catalog_id=catalog_id)

    def download_windows_media_tool(self, catalog_id):
        if catalog_id not in ("windows10", "windows11"):
            return {"ok": False, "message": "Escolha uma versão do Windows."}
        if self.get_usb_status()["busy"]:
            return {"ok": False, "message": "Aguarde a operação em andamento."}
        name = CATALOG[catalog_id]["label"]
        save_path = self._choose_iso_destination("MediaCreationTool_" + catalog_id + ".exe",
                                                 "Aplicativo Windows (*.exe)")
        if not save_path:
            return {"ok": False, "cancelled": True}
        if not os.path.isabs(save_path) or not save_path.lower().endswith(".exe"):
            return {"ok": False, "message": "Escolha um destino .exe para a ferramenta."}

        def action(progress):
            def update(pct, downloaded, total, speed):
                progress(f"{downloaded * 1024:.1f} MB recebidos · {speed:.1f} MB/s", pct if total else None,
                         receiving=True)
            if not self.iso_downloader.download_media_tool(catalog_id, save_path, update):
                return {"ok": False, "cancelled": True, "message": "Download cancelado."}
            return {"ok": True, "message": f"Abra {save_path} e escolha a opção Arquivo ISO na ferramenta."}
        return self._start_usb_task("download", action, on_start=self.iso_downloader.prepare_download,
                                    catalog_id="tool-" + catalog_id)

    def _download_iso(self, save_path, *, catalog_id=None, url=None, expected_sha256=""):
        save_path = str(save_path or "").strip()
        if not os.path.isabs(save_path) or not save_path.lower().endswith(".iso"):
            return {"ok": False, "message": "Escolha um destino para o arquivo .iso."}
        entry = CATALOG.get(catalog_id, {})
        name = entry.get("label", "ISO")

        def action(progress):
            def update(pct, downloaded_gb, total_gb, speed_mbps):
                size = f"{downloaded_gb * 1024:.1f} MB" if downloaded_gb < 1 else f"{downloaded_gb:.2f} GB"
                if total_gb:
                    size += f" de {total_gb:.2f} GB"
                progress(f"{size} recebidos · {speed_mbps:.1f} MB/s", pct if total_gb else None, receiving=True)

            try:
                source, checksum = url, expected_sha256
                if catalog_id:
                    detail = " A Microsoft está preparando a imagem em português do Brasil." if entry["family"] == "windows" else ""
                    progress(f"Obtendo o link oficial de {name}…{detail}")
                    source, checksum = resolve_iso(catalog_id, self.iso_downloader.check_cancel)
                self.iso_downloader.check_cancel()
                ok = self.iso_downloader.download_file(
                    source, save_path, update, checksum, provider=catalog_id or "microsoft"
                )
            except InterruptedError:
                ok = False
            except (HTTPError, URLError, TimeoutError) as exc:
                if not self.iso_downloader.cancelled:
                    if isinstance(exc, TimeoutError) and catalog_id in ("windows10", "windows11"):
                        raise ValueError("A Microsoft demorou para responder. Tente novamente ou use a ferramenta oficial abaixo.") from exc
                    if isinstance(exc, HTTPError):
                        raise ValueError(f"O servidor recusou o download de {name} (HTTP {exc.code}).") from exc
                    raise ValueError("Falha na conexão com o servidor. Tente baixar novamente.") from exc
                ok = False
            if not ok:
                return {"ok": False, "cancelled": True, "message": "Download cancelado."}
            return {"ok": True, "path": save_path, "family": entry.get("family", "windows"),
                    "catalog_id": catalog_id, "sha256": checksum,
                    "version": {"windows10": "10", "windows11": "11"}.get(catalog_id),
                    "message": f"Download concluído. Arquivo salvo em {save_path}"}
        return self._start_usb_task("download", action, on_start=self.iso_downloader.prepare_download,
                                    catalog_id=catalog_id)

    def cancel_usb_download(self):
        with self._usb_status_lock:
            if self._usb_status.get("busy") and self._usb_status.get("operation") == "download":
                self.iso_downloader.cancel()
                return {"ok": True, "message": "Cancelamento solicitado."}
        return {"ok": False, "message": "Não há download em andamento."}

    def create_usb_media(self, iso_path, drive_path, values):
        iso_path = str(iso_path or "").strip()
        if not os.path.isfile(iso_path) or not iso_path.lower().endswith(".iso"):
            return {"ok": False, "message": "Selecione um arquivo ISO válido."}
        try:
            drive = self._get_usb_drive(drive_path)
            options = self._normalize_usb_options(values)
            driver_sources = self._get_usb_driver_sources(values, options)
        except ValueError as exc:
            return {"ok": False, "message": str(exc)}

        warnings = []
        warnings.append(
            f"A mídia será gravada em {drive.get('name') or 'unidade USB'} ({drive['letter']}, "
            f"{drive.get('total_gb', '?')} GB, {drive.get('fs') or 'sistema desconhecido'}). "
            "Arquivos com o mesmo nome serão substituídos; outros arquivos permanecerão."
        )
        if options["wipe_disk_0"]:
            warnings.append("A instalação automática apagará o Disco 0 do computador de destino.")
        if options["password"]:
            warnings.append("A senha será gravada em texto claro no autounattend.xml e ficará no pendrive.")
        else:
            warnings.append("Recomendamos definir uma senha; sem ela, a conta Administrators será criada sem senha.")
        if not self._confirm("Confirmar criação da mídia", " ".join(warnings) + " Deseja continuar?"):
            return {"ok": False, "cancelled": True, "message": "Criação da mídia cancelada."}

        def action(progress):
            expected_sha256 = options["iso_sha256"]
            if expected_sha256:
                progress("Verificando o SHA-256 da ISO…", 0.01)
                actual_sha256 = self._sha256_file(
                    iso_path,
                    lambda value: progress("Verificando SHA-256 · " + str(round(value * 100)) + "%", 0.01 + 0.08 * value),
                )
                if actual_sha256.lower() != expected_sha256:
                    raise ValueError("O SHA-256 da ISO não confere com o valor informado.")
            drive_now = self._revalidate_usb_drive(drive)
            self.usb_manager.create_bootable_from_iso(
                iso_path,
                drive_now["path"],
                options,
                progress,
                driver_sources=driver_sources,
                destination_validator=lambda: self._revalidate_usb_drive(drive),
            )
            return {"ok": True, "message": "Mídia do Windows criada no pendrive."}
        return self._start_usb_task("create", action)

    def inject_usb_unattend(self, drive_path, values):
        try:
            drive = self._get_usb_drive(drive_path)
            options = self._normalize_usb_options(values)
            driver_sources = self._get_usb_driver_sources(values, options)
        except ValueError as exc:
            return {"ok": False, "message": str(exc)}

        warnings = [
            f"A configuração será gravada em {drive.get('name') or 'unidade USB'} ({drive['letter']}, {drive.get('total_gb', '?')} GB)."
        ]
        if options["wipe_disk_0"]:
            warnings.append("A instalação automática apagará o Disco 0 do computador de destino.")
        if options["password"]:
            warnings.append("A senha ficará em texto claro no XML e no pendrive.")
        else:
            warnings.append("Recomendamos definir uma senha; sem ela, a conta Administrators será criada sem senha.")
        if not self._confirm("Confirmar gravação da configuração", " ".join(warnings) + " Deseja continuar?"):
            return {"ok": False, "cancelled": True, "message": "Gravação cancelada."}

        def action(progress):
            drive_now = self._revalidate_usb_drive(drive)
            if driver_sources:
                progress("Copiando drivers offline para o pendrive…", 0.05)
                self.usb_manager.copy_driver_packages(
                    drive_now["path"],
                    driver_sources,
                    lambda message, percent: progress(message, 0.05 + 0.75 * percent),
                )
            progress("Gerando autounattend.xml…", 0.85 if driver_sources else 0.25)
            self._revalidate_usb_drive(drive)
            path = self.usb_manager.inject_unattend(drive_now["path"], options)
            return {"ok": True, "path": path, "message": "Configuração autônoma gravada no pendrive."}
        return self._start_usb_task("inject", action)

    def preview_usb_unattend(self, values):
        options = self._normalize_usb_options(values)
        xml = self.usb_manager.unattend_gen.generate(options)
        if options["password"]:
            xml = re.sub(r"(<Password>\s*<Value>).*?(</Value>)", r"\1[oculta]\2", xml, count=1, flags=re.DOTALL)
        return xml

    def save_usb_unattend(self, values, file_path):
        file_path = str(file_path or "").strip()
        if not file_path.lower().endswith(".xml"):
            return {"ok": False, "message": "Escolha um destino para salvar o arquivo XML."}
        try:
            options = self._normalize_usb_options(values)
        except ValueError as exc:
            return {"ok": False, "message": str(exc)}
        warning = (
            "A senha será gravada em texto claro no arquivo XML. Guarde-o com segurança."
            if options["password"]
            else "Recomendamos definir uma senha; sem ela, a conta Administrators será criada sem senha."
        )
        if not self._confirm("Confirmar salvamento do XML", warning + " Deseja continuar?"):
            return {"ok": False, "cancelled": True, "message": "Salvamento cancelado."}
        path = self.usb_manager.unattend_gen.save_to_file(file_path, options)
        return {"ok": True, "path": path, "message": "Arquivo autounattend.xml salvo."}

