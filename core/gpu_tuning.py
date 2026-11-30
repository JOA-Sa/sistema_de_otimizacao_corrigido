"""Session-scoped NVML controls for the first NVIDIA adapter."""
import atexit
import ctypes as c
import os
from pathlib import Path
import threading


class ClockOffset(c.Structure):
    _fields_ = [("version", c.c_uint), ("domain", c.c_uint), ("pstate", c.c_uint),
                ("value", c.c_int), ("minimum", c.c_int), ("maximum", c.c_int)]


class GpuTuning:
    def __init__(self):
        self.lock = threading.RLock()
        self.fans = set()
        self.clock = False
        self.curve = None
        self.original_offsets = {}
        self.offsets = {}
        self.message = ""
        self.device = c.c_void_p()
        self.caps = {"name": "", "fans": 0, "max_clock": 0}
        try:
            self.lib = c.WinDLL(str(Path(os.environ["SystemRoot"]) / "System32" / "nvml.dll"))
            self.call("nvmlInit_v2")
            self.call("nvmlDeviceGetHandleByIndex_v2", 0, c.byref(self.device))
            name = c.create_string_buffer(96)
            self.call("nvmlDeviceGetName", self.device, name, len(name))
            self.caps["name"] = name.value.decode("utf8", "replace")
            if self.has("nvmlDeviceSetGpuLockedClocks", "nvmlDeviceResetGpuLockedClocks"):
                self.caps["max_clock"] = self.read("nvmlDeviceGetMaxClockInfo", 0)
        except (OSError, AttributeError):
            pass
        if self.caps["name"] and self.has("nvmlDeviceSetFanSpeed_v2", "nvmlDeviceSetDefaultFanSpeed_v2"):
            try:
                self.read("nvmlDeviceGetTemperature", 0)
                self.caps["fans"] = self.read("nvmlDeviceGetNumFans")
            except (AttributeError, OSError):
                pass
        if self.caps["name"] and self.has("nvmlDeviceGetClockOffsets", "nvmlDeviceSetClockOffsets"):
            for domain in ("core", "memory"):
                try:
                    self.read_offset(domain)
                except OSError:
                    pass
        atexit.register(self.restore)

    def has(self, *names):
        return all(hasattr(self.lib, name) for name in names)

    def call(self, name, *args):
        code = getattr(self.lib, name)(*args)
        if code:
            raise OSError(f"{name}: driver NVIDIA retornou código {code}.")

    def read(self, name, *args):
        value = c.c_uint()
        self.call(name, self.device, *args, c.byref(value))
        return value.value

    def status(self):
        with self.lock:
            return dict(self.caps, message=self.message, offsets=self.offsets.copy(), active=bool(self.fans or self.clock or self.original_offsets))

    def read_offset(self, domain):
        info = ClockOffset(c.sizeof(ClockOffset) | (1 << 24), {"core": 0, "memory": 2}[domain], 0)
        self.call("nvmlDeviceGetClockOffsets", self.device, c.byref(info))
        if not info.minimum <= info.value <= info.maximum or info.minimum == info.maximum:
            raise OSError("Faixa de offset indisponível.")
        self.offsets[domain] = dict(value=info.value, minimum=info.minimum, maximum=info.maximum)
        return info

    def write_offset(self, domain, value):
        info = self.read_offset(domain)
        if type(value) is not int or not info.minimum <= value <= info.maximum:
            raise ValueError("Offset fora da faixa informada pelo driver.")
        original = info.value
        info.value = value
        self.call("nvmlDeviceSetClockOffsets", self.device, c.byref(info))
        self.original_offsets.setdefault(domain, original)
        if self.read_offset(domain).value != value:
            raise OSError("O driver não confirmou o offset solicitado.")

    def set_offset(self, domain, value):
        with self.lock:
            try:
                if domain not in self.offsets:
                    raise ValueError("Offset indisponível nesta GPU.")
                self.write_offset(domain, value)
                self.message = f"Offset confirmado pelo driver: {value:+d} MHz."
            except (OSError, ValueError) as error:
                self.message = str(error)
            return self.status()

    def set_clock(self, mhz):
        with self.lock:
            try:
                if type(mhz) is not int or not 1 <= mhz <= self.caps["max_clock"]:
                    raise ValueError("Frequência fora da faixa disponível.")
                self.call("nvmlDeviceSetGpuLockedClocks", self.device, mhz, mhz)
                self.clock = True
                self.message = f"Frequência solicitada: {mhz} MHz."
            except (OSError, ValueError) as error:
                self.message = str(error)
            return self.status()

    def update_fans(self):
        temperature = self.read("nvmlDeviceGetTemperature", 0)
        if not 0 < temperature < 130:
            raise OSError("Sensor de temperatura indisponível.")
        low, high = self.curve
        # Interpolate at 40, 65 and 80 C, reaching full speed at the last point.
        speed = low + (high-low)*max(0, min(25, temperature-40))/25
        speed += (100-high)*max(0, min(15, temperature-65))/15
        for fan in range(self.caps["fans"]):
            self.call("nvmlDeviceSetFanSpeed_v2", self.device, fan, round(speed))
            self.fans.add(fan)

    def reset_fans(self):
        self.curve = None
        errors = []
        for fan in self.fans.copy():
            try:
                self.call("nvmlDeviceSetDefaultFanSpeed_v2", self.device, fan)
                self.fans.remove(fan)
            except OSError as error:
                errors.append(str(error))
        return errors

    def set_curve(self, low, high):
        with self.lock:
            if not self.caps["fans"] or not all(type(v) is int for v in (low, high)) or not 40 <= low <= high <= 100:
                self.message = "Verifique os pontos da curva e o suporte do driver."
            else:
                self.curve = (low, high)
                try:
                    self.update_fans()
                    self.message = "Curva ativa enquanto o painel estiver aberto."
                except OSError as error:
                    self.message = " ".join([str(error), *self.reset_fans()])
            return self.status()

    def tick(self):
        with self.lock:
            if self.curve:
                try:
                    self.update_fans()
                except OSError as error:
                    self.message = " ".join([str(error), *self.reset_fans()])

    def restore(self):
        with self.lock:
            errors = self.reset_fans()
            for domain, original in self.original_offsets.copy().items():
                try:
                    self.write_offset(domain, original)
                    del self.original_offsets[domain]
                except (OSError, ValueError) as error:
                    errors.append(str(error))
            if self.clock:
                try:
                    self.call("nvmlDeviceResetGpuLockedClocks", self.device)
                    self.clock = False
                except OSError as error:
                    errors.append(str(error))
            self.message = " ".join(errors) or "Controle automático do driver."
            return self.status()
