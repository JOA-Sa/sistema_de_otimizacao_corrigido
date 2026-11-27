import csv
import io
import os
import subprocess
import psutil
import shutil
import json
import threading
import time
import re
from pathlib import Path
from typing import Dict, Any
from core.gpu_counter import GPUUsageCounter

NO_WINDOW = 0x08000000


def _parse_int(val: str, default: int = 0) -> int:
    try:
        return int(float(str(val).strip()))
    except (ValueError, TypeError):
        return default


def _parse_float(val: str, default: float = 0.0) -> float:
    try:
        return float(str(val).strip())
    except (ValueError, TypeError):
        return default


def _find_nvidia_smi():
    """Find NVSMI even when the NVIDIA driver folder is not on PATH."""
    candidates = [shutil.which("nvidia-smi"), shutil.which("nvidia-smi.exe")]
    for variable in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)"):
        root = os.environ.get(variable)
        if root:
            candidates.append(str(Path(root) / "NVIDIA Corporation" / "NVSMI" / "nvidia-smi.exe"))
    windows = os.environ.get("WINDIR") or os.environ.get("SystemRoot")
    if windows:
        candidates.append(str(Path(windows) / "System32" / "nvidia-smi.exe"))
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return str(Path(candidate))
    return None


class HardwareController:
    """Controlador de hardware, telemetria, modos gamers e limites termicos/energia."""

    def __init__(self):
        self.nvidia_smi_path = _find_nvidia_smi()
        self.has_nvidia = self.nvidia_smi_path is not None
        self._gpu_usage_counter = None
        self._gpu_usage_unavailable = False
        self._generic_gpu_info = None
        self._generic_gpu_retry_at = 0.0
        self._gpu_usage_lock = threading.Lock()
        self.ultimate_scheme_guid = self._ensure_power_schemes()

    def _get_gpu_usage(self):
        with self._gpu_usage_lock:
            if self._gpu_usage_unavailable:
                return None
            try:
                if self._gpu_usage_counter is None:
                    self._gpu_usage_counter = GPUUsageCounter()
                return self._gpu_usage_counter.sample()
            except Exception:
                self._gpu_usage_unavailable = True
                return None

    def _ensure_power_schemes(self):
        template = "e9a42b02-d5df-448d-aa00-03f14749eb61"
        marker_path = None
        try:
            program_data = os.environ.get("PROGRAMDATA")
            if program_data:
                marker_dir = Path(program_data) / "CommandCenterBoost"
                marker_path = marker_dir / "ultimate_power_scheme.txt"

            listed = self._run_powercfg("/list")
            if listed.returncode != 0:
                return None
            available = {value.lower() for value in re.findall(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", listed.stdout)}

            if marker_path and marker_path.is_file():
                saved = marker_path.read_text(encoding="ascii").strip().lower()
                if saved in available:
                    return saved

            if template in available:
                return template

            # Recover a previously-created copy if its marker was removed.
            known_names = ("ultimate performance", "desempenho máximo", "desempenho maximo")
            named_copies = []
            for line in listed.stdout.splitlines():
                guid_match = re.search(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", line)
                if guid_match and guid_match.group(0).lower() != template and any(name in line.casefold() for name in known_names):
                    named_copies.append(guid_match.group(0).lower())
            if named_copies:
                recovered = named_copies[0]
                if marker_path:
                    try:
                        marker_path.parent.mkdir(parents=True, exist_ok=True)
                        marker_path.write_text(recovered, encoding="ascii")
                    except OSError:
                        pass
                return recovered

            # Don't create a plan that can't be remembered across launches.
            if marker_path is None:
                return None

            duplicated = self._run_powercfg("-duplicatescheme", template)
            if duplicated.returncode != 0:
                return None

            candidates = re.findall(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", duplicated.stdout)
            after_result = self._run_powercfg("/list")
            after = {value.lower() for value in re.findall(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", after_result.stdout)} if after_result.returncode == 0 else set()
            created = next((value.lower() for value in reversed(candidates) if value.lower() in after), None)
            if created is None:
                created_values = after - available
                created = next(iter(created_values), None) if len(created_values) == 1 else None
            if created:
                try:
                    marker_path.parent.mkdir(parents=True, exist_ok=True)
                    marker_path.write_text(created, encoding="ascii")
                except OSError:
                    self._run_powercfg("/delete", created)
                    return None
            return created
        except Exception:
            return None

    @staticmethod
    def _run_powercfg(*arguments):
        return subprocess.run(
            ["powercfg", *arguments],
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=NO_WINDOW,
        )

    def get_cpu_info(self) -> Dict[str, Any]:
        freq = psutil.cpu_freq()
        current_mhz = round(freq.current, 0) if freq else 0
        max_mhz = round(freq.max, 0) if freq and freq.max else 0
        min_mhz = round(freq.min, 0) if freq and freq.min else 0

        return {
            "percent": psutil.cpu_percent(interval=None),
            "cores_physical": psutil.cpu_count(logical=False) or 1,
            "cores_logical": psutil.cpu_count(logical=True) or 1,
            "current_ghz": round(current_mhz / 1000, 2),
            "max_ghz": round(max_mhz / 1000, 2),
            "min_ghz": round(min_mhz / 1000, 2),
        }

    def get_gpu_info(self) -> Dict[str, Any]:
        if self.has_nvidia:
            full_fields = (
                "index", "name", "temperature.gpu", "utilization.gpu", "memory.used", "memory.total",
                "fan.speed", "clocks.current.graphics", "clocks.current.memory", "power.draw",
                "power.limit", "power.max_limit", "power.min_limit",
            )
            core_fields = (
                "index", "name", "temperature.gpu", "utilization.gpu", "memory.used", "memory.total", "fan.speed",
            )
            # Some driver/GPU combinations reject one of the optional clock or power fields.
            # Retry with the basic telemetry and, as a last resort, ask only for the fan sensor.
            for fields in (full_fields, core_fields, ("name", "fan.speed")):
                try:
                    res = subprocess.run(
                        [self.nvidia_smi_path, "--query-gpu=" + ",".join(fields), "--format=csv,noheader,nounits"],
                        capture_output=True,
                        text=True,
                        check=True,
                        timeout=4,
                        creationflags=NO_WINDOW,
                    )
                    rows = [row for row in csv.reader(io.StringIO(res.stdout)) if row]
                    if not rows:
                        continue
                    readings = dict(zip(fields, (value.strip() for value in rows[0])))
                    if len(readings) != len(fields):
                        continue
                    return {
                        "vendor": "NVIDIA",
                        "index": _parse_int(readings.get("index"), default=0),
                        "name": readings.get("name", "GPU NVIDIA"),
                        "temp_c": _parse_int(readings.get("temperature.gpu"), default=None),
                        "utilization_pct": _parse_int(readings.get("utilization.gpu"), default=None),
                        "mem_used_mb": _parse_int(readings.get("memory.used"), default=0),
                        "mem_total_mb": _parse_int(readings.get("memory.total"), default=0),
                        "fan_pct": _parse_int(readings.get("fan.speed"), default=-1),
                        "gpu_clock_mhz": _parse_int(readings.get("clocks.current.graphics"), default=None),
                        "mem_clock_mhz": _parse_int(readings.get("clocks.current.memory"), default=None),
                        "power_watts": _parse_float(readings.get("power.draw"), default=0.0),
                        "power_limit_watts": _parse_float(readings.get("power.limit"), default=0.0),
                        "power_max_watts": _parse_float(readings.get("power.max_limit"), default=300.0),
                        "power_min_watts": _parse_float(readings.get("power.min_limit"), default=30.0),
                        "supports_oc": fields == full_fields,
                    }
                except Exception:
                    continue

        now = time.monotonic()
        if self._generic_gpu_info is not None and now < self._generic_gpu_retry_at:
            return {
                **self._generic_gpu_info,
                "utilization_pct": self._get_gpu_usage(),
            }

        try:
            ps_cmd = "Get-CimInstance Win32_VideoController | Select-Object Name, AdapterRAM | ConvertTo-Json"
            res = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_cmd],
                capture_output=True,
                text=True,
                timeout=5,
                creationflags=NO_WINDOW,
            )
            if res.returncode != 0 or not res.stdout.strip():
                raise RuntimeError("O Windows não retornou dados de GPU.")
            data = json.loads(res.stdout)
            if isinstance(data, list):
                if not data:
                    raise ValueError("Nenhuma GPU foi retornada pelo Windows.")
                data = data[0]
            if not isinstance(data, dict):
                raise ValueError("Os dados da GPU retornados pelo Windows são inválidos.")
            name = data.get("Name", "Adaptador Gráfico Genérico")
            ram_bytes = data.get("AdapterRAM", 0) or 0
            self._generic_gpu_info = {
                "vendor": "Intel/AMD/Standard",
                "name": name,
                "temp_c": 0,
                "utilization_pct": None,
                "mem_used_mb": 0,
                "mem_total_mb": round(ram_bytes / (1024 * 1024), 0),
                "fan_pct": -1,
                "gpu_clock_mhz": 0,
                "mem_clock_mhz": 0,
                "power_watts": 0.0,
                "power_limit_watts": 0.0,
                "power_max_watts": 0.0,
                "power_min_watts": 0.0,
                "supports_oc": False,
            }
            self._generic_gpu_retry_at = time.monotonic() + 300
            return {
                **self._generic_gpu_info,
                "utilization_pct": self._get_gpu_usage(),
            }
        except Exception:
            self._generic_gpu_info = {
                "vendor": "Desconhecido",
                "name": "GPU Integrada / Não detectada",
                "temp_c": None,
                "utilization_pct": None,
                "mem_used_mb": 0,
                "mem_total_mb": 0,
                "fan_pct": -1,
                "gpu_clock_mhz": None,
                "mem_clock_mhz": None,
                "power_watts": 0.0,
                "power_limit_watts": 0.0,
                "power_max_watts": 0.0,
                "power_min_watts": 0.0,
                "supports_oc": False,
            }
            self._generic_gpu_retry_at = time.monotonic() + 60

        return {**self._generic_gpu_info, "utilization_pct": self._get_gpu_usage()}

    def set_fan_and_power_profile(self, profile: str) -> bool:
        try:
            HIGH = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
            BALANCED = "381b4222-f694-41f0-9685-ff5bb560df2e"
            SAVER = "a1841308-3541-4fab-bc81-f71556f20b4a"

            if profile == "silent":
                scheme = SAVER

            elif profile == "balanced":
                scheme = BALANCED

            elif profile in ("gamer", "turbo"):
                scheme = self.ultimate_scheme_guid or HIGH
                activated = self._run_powercfg("/setactive", scheme)
                if activated.returncode != 0 and scheme != HIGH:
                    scheme = HIGH
                    activated = self._run_powercfg("/setactive", scheme)
                if activated.returncode != 0:
                    return False
                for arguments in (
                    ("/setacvalueindex", "SCHEME_CURRENT", "SUB_PROCESSOR", "SYSCOOLPOL", "1"),
                    ("/setdcvalueindex", "SCHEME_CURRENT", "SUB_PROCESSOR", "SYSCOOLPOL", "1"),
                    ("/setacvalueindex", "SCHEME_CURRENT", "SUB_PROCESSOR", "PROCTHROTTLEMAX", "100"),
                    ("/setactive", "SCHEME_CURRENT"),
                ):
                    if self._run_powercfg(*arguments).returncode != 0:
                        return False

                if self.has_nvidia and profile == "turbo":
                    gpu = self.get_gpu_info()
                    max_w = int(gpu.get("power_max_watts", 0))
                    if gpu.get("supports_oc") and (max_w <= 0 or not self.set_nvidia_power_limit(max_w)):
                        return False

                return True
            else:
                return False

            if self._run_powercfg("/setactive", scheme).returncode != 0:
                return False
            for arguments in (
                ("/setacvalueindex", "SCHEME_CURRENT", "SUB_PROCESSOR", "SYSCOOLPOL", "0" if profile == "silent" else "1"),
                ("/setdcvalueindex", "SCHEME_CURRENT", "SUB_PROCESSOR", "SYSCOOLPOL", "0" if profile == "silent" else "1"),
                ("/setactive", "SCHEME_CURRENT"),
            ):
                if self._run_powercfg(*arguments).returncode != 0:
                    return False
            return True
        except Exception:
            return False

    def set_nvidia_power_limit(self, watts: int) -> bool:
        """Ajusta o Power Limit da GPU NVIDIA dentro dos limites reais suportados pela placa."""
        if not self.has_nvidia:
            return False
        try:
            gpu = self.get_gpu_info()
            if not gpu.get("supports_oc"):
                return False
            min_w = int(gpu.get("power_min_watts", 30)) or 30
            max_w = int(gpu.get("power_max_watts", 350)) or 350
            clamped_watts = max(min_w, min(watts, max_w))

            gpu_index = int(gpu.get("index", 0))
            res = subprocess.run(
                [self.nvidia_smi_path, "-i", str(gpu_index), "-pl", str(clamped_watts)],
                capture_output=True,
                text=True,
                timeout=10,
                creationflags=NO_WINDOW,
            )
            return res.returncode == 0
        except Exception:
            return False
