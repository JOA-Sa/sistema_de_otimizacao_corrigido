"""Leitura da utilização da GPU pelos contadores de desempenho do Windows."""

import ctypes
import math
import re
from ctypes import wintypes


_PDH_FMT_DOUBLE = 0x00000200
_PDH_CSTATUS_VALID_DATA = 0
_PDH_CSTATUS_NEW_DATA = 1


class _CounterInfoPrefix(ctypes.Structure):
    """Campos iniciais de PDH_COUNTER_INFO_W, até o caminho do contador."""

    _fields_ = [
        ("dwLength", wintypes.DWORD),
        ("dwType", wintypes.DWORD),
        ("CVersion", wintypes.DWORD),
        ("CStatus", wintypes.DWORD),
        ("lScale", wintypes.LONG),
        ("lDefaultScale", wintypes.LONG),
        ("dwUserData", ctypes.c_size_t),
        ("dwQueryUserData", ctypes.c_size_t),
        ("szFullPath", ctypes.c_wchar_p),
    ]


class _CounterValueUnion(ctypes.Union):
    _fields_ = [
        ("longValue", wintypes.LONG),
        ("doubleValue", ctypes.c_double),
        ("largeValue", ctypes.c_longlong),
    ]


class _CounterValue(ctypes.Structure):
    _fields_ = [("CStatus", wintypes.DWORD), ("value", _CounterValueUnion)]


class GPUUsageCounter:
    """Monitora a utilização da GPU sem depender do idioma do Windows."""

    _WILDCARD_PATH = r"\GPU Engine(*)\Utilization Percentage"

    def __init__(self):
        if not hasattr(ctypes, "WinDLL"):
            raise OSError("Os contadores de GPU estão disponíveis apenas no Windows.")

        self._pdh = ctypes.WinDLL("pdh")
        self._configure_functions()
        self._query = ctypes.c_void_p()
        self._counters = []
        self._sample_count = 0

        self._check(self._pdh.PdhOpenQueryW(None, 0, ctypes.byref(self._query)))
        try:
            wildcard_counter = ctypes.c_void_p()
            self._check(
                self._pdh.PdhAddEnglishCounterW(
                    self._query,
                    self._WILDCARD_PATH,
                    0,
                    ctypes.byref(wildcard_counter),
                )
            )
            localized_path = self._get_localized_path(wildcard_counter)
            self._pdh.PdhRemoveCounter(wildcard_counter)
            self._counters = self._expand_counters(localized_path)
            self._pdh.PdhCollectQueryData(self._query)
        except Exception:
            self.close()
            raise

    @staticmethod
    def _check(status):
        if status != 0:
            raise OSError(f"Falha ao consultar contador de desempenho ({status:#x}).")

    def _configure_functions(self):
        self._pdh.PdhOpenQueryW.argtypes = [
            ctypes.c_wchar_p,
            ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_void_p),
        ]
        self._pdh.PdhOpenQueryW.restype = wintypes.DWORD
        self._pdh.PdhAddEnglishCounterW.argtypes = [
            ctypes.c_void_p,
            ctypes.c_wchar_p,
            ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_void_p),
        ]
        self._pdh.PdhAddEnglishCounterW.restype = wintypes.DWORD
        self._pdh.PdhGetCounterInfoW.argtypes = [
            ctypes.c_void_p,
            wintypes.BOOL,
            ctypes.POINTER(wintypes.DWORD),
            ctypes.c_void_p,
        ]
        self._pdh.PdhGetCounterInfoW.restype = wintypes.DWORD
        self._pdh.PdhExpandWildCardPathW.argtypes = [
            ctypes.c_wchar_p,
            ctypes.c_wchar_p,
            ctypes.c_wchar_p,
            ctypes.POINTER(wintypes.DWORD),
            wintypes.DWORD,
        ]
        self._pdh.PdhExpandWildCardPathW.restype = wintypes.DWORD
        self._pdh.PdhAddCounterW.argtypes = [
            ctypes.c_void_p,
            ctypes.c_wchar_p,
            ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_void_p),
        ]
        self._pdh.PdhAddCounterW.restype = wintypes.DWORD
        self._pdh.PdhRemoveCounter.argtypes = [ctypes.c_void_p]
        self._pdh.PdhRemoveCounter.restype = wintypes.DWORD
        self._pdh.PdhCollectQueryData.argtypes = [ctypes.c_void_p]
        self._pdh.PdhCollectQueryData.restype = wintypes.DWORD
        self._pdh.PdhGetFormattedCounterValue.argtypes = [
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD),
            ctypes.POINTER(_CounterValue),
        ]
        self._pdh.PdhGetFormattedCounterValue.restype = wintypes.DWORD
        self._pdh.PdhCloseQuery.argtypes = [ctypes.c_void_p]
        self._pdh.PdhCloseQuery.restype = wintypes.DWORD

    def _get_localized_path(self, counter):
        size = wintypes.DWORD(0)
        self._pdh.PdhGetCounterInfoW(counter, False, ctypes.byref(size), None)
        if size.value == 0:
            raise OSError("Não foi possível localizar o contador de GPU.")

        buffer = ctypes.create_string_buffer(size.value)
        self._check(
            self._pdh.PdhGetCounterInfoW(
                counter,
                False,
                ctypes.byref(size),
                ctypes.cast(buffer, ctypes.c_void_p),
            )
        )
        info = ctypes.cast(buffer, ctypes.POINTER(_CounterInfoPrefix)).contents
        if not info.szFullPath:
            raise OSError("O Windows não retornou o caminho do contador de GPU.")
        return info.szFullPath

    def _expand_counters(self, localized_path):
        length = wintypes.DWORD(0)
        self._pdh.PdhExpandWildCardPathW(
            None, localized_path, None, ctypes.byref(length), 0
        )
        if length.value == 0:
            return []

        paths_buffer = (ctypes.c_wchar * length.value)()
        self._check(
            self._pdh.PdhExpandWildCardPathW(
                None,
                localized_path,
                ctypes.cast(paths_buffer, ctypes.c_wchar_p),
                ctypes.byref(length),
                0,
            )
        )

        paths = []
        offset = 0
        while offset < length.value:
            path = ctypes.wstring_at(ctypes.addressof(paths_buffer) + offset * ctypes.sizeof(ctypes.c_wchar))
            if not path:
                break
            paths.append(path)
            offset += len(path) + 1

        counters = []
        for path in paths:
            counter = ctypes.c_void_p()
            if self._pdh.PdhAddCounterW(
                self._query, path, 0, ctypes.byref(counter)
            ) == 0:
                match = re.search(r"(phys_\d+_eng_\d+_engtype_[^)]+)", path, re.IGNORECASE)
                group = match.group(1).lower() if match else path.lower()
                counters.append((counter, group))
        return counters

    def _refresh_counters(self):
        wildcard_counter = ctypes.c_void_p()
        status = self._pdh.PdhAddEnglishCounterW(
            self._query,
            self._WILDCARD_PATH,
            0,
            ctypes.byref(wildcard_counter),
        )
        if status != 0:
            return

        try:
            localized_path = self._get_localized_path(wildcard_counter)
            self._pdh.PdhRemoveCounter(wildcard_counter)
            new_counters = self._expand_counters(localized_path)
        except Exception:
            self._pdh.PdhRemoveCounter(wildcard_counter)
            return

        for counter, _ in self._counters:
            self._pdh.PdhRemoveCounter(counter)
        self._counters = new_counters

    def sample(self):
        """Retorna o uso máximo entre os mecanismos da GPU ou None sem leitura."""
        if not self._query:
            return None
        self._sample_count += 1
        if self._sample_count % 10 == 0:
            self._refresh_counters()
        if not self._counters:
            return None
        if self._pdh.PdhCollectQueryData(self._query) != 0:
            return None

        grouped_values = {}
        for counter, group in self._counters:
            value = _CounterValue()
            status = self._pdh.PdhGetFormattedCounterValue(
                counter, _PDH_FMT_DOUBLE, None, ctypes.byref(value)
            )
            if status != 0 or value.CStatus not in (
                _PDH_CSTATUS_VALID_DATA,
                _PDH_CSTATUS_NEW_DATA,
            ):
                continue
            number = value.value.doubleValue
            if math.isfinite(number):
                grouped_values[group] = grouped_values.get(group, 0.0) + max(0.0, number)

        if not grouped_values:
            return None
        return round(min(100.0, max(grouped_values.values())), 1)

    def close(self):
        if getattr(self, "_query", None) and self._query.value:
            self._pdh.PdhCloseQuery(self._query)
            self._query = ctypes.c_void_p()
            self._counters = []

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass
