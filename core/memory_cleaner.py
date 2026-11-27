import ctypes
from ctypes import wintypes
import psutil
from core.admin_utils import enable_memory_privileges

NTSTATUS = ctypes.c_long
SYSTEM_INFORMATION_CLASS = ctypes.c_int

SYSTEM_MEMORY_LIST_INFORMATION = 80  # 0x50

MEMORY_FLUSH_MODIFIED_LIST = 3
MEMORY_PURGE_STANDBY_LIST = 4
MEMORY_PURGE_LOW_PRIORITY_STANDBY_LIST = 5

PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_SET_QUOTA = 0x0100


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", wintypes.DWORD),
        ("dwMemoryLoad", wintypes.DWORD),
        ("ullTotalPhys", ctypes.c_uint64),
        ("ullAvailPhys", ctypes.c_uint64),
        ("ullTotalPageFile", ctypes.c_uint64),
        ("ullAvailPageFile", ctypes.c_uint64),
        ("ullTotalVirtual", ctypes.c_uint64),
        ("ullAvailVirtual", ctypes.c_uint64),
        ("ullAvailExtendedVirtual", ctypes.c_uint64),
    ]


def get_ram_status() -> dict:
    """Retorna estatisticas detalhadas de memoria RAM."""
    stat = MEMORYSTATUSEX()
    stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))

    total_gb = stat.ullTotalPhys / (1024 ** 3)
    avail_gb = stat.ullAvailPhys / (1024 ** 3)
    used_gb = total_gb - avail_gb

    return {
        "total_gb": round(total_gb, 2),
        "used_gb": round(used_gb, 2),
        "free_gb": round(avail_gb, 2),
        "percent": stat.dwMemoryLoad,
        "raw_total": stat.ullTotalPhys,
        "raw_avail": stat.ullAvailPhys,
        "raw_used": stat.ullTotalPhys - stat.ullAvailPhys,
    }


class WinMemoryCleanerNative:
    """Implementacao nativa inspirada no WinMemoryCleaner."""

    def __init__(self):
        self._ntdll = ctypes.windll.ntdll
        self._kernel32 = ctypes.windll.kernel32
        self._psapi = ctypes.windll.psapi

        self._NtSetSystemInformation = self._ntdll.NtSetSystemInformation
        self._NtSetSystemInformation.argtypes = [
            SYSTEM_INFORMATION_CLASS,
            ctypes.c_void_p,
            ctypes.c_ulong,
        ]
        self._NtSetSystemInformation.restype = NTSTATUS

        self._SetSystemFileCacheSize = self._kernel32.SetSystemFileCacheSize
        self._SetSystemFileCacheSize.argtypes = [
            ctypes.c_size_t,
            ctypes.c_size_t,
            wintypes.DWORD,
        ]
        self._SetSystemFileCacheSize.restype = wintypes.BOOL

        self._EmptyWorkingSet = self._psapi.EmptyWorkingSet
        self._EmptyWorkingSet.argtypes = [wintypes.HANDLE]
        self._EmptyWorkingSet.restype = wintypes.BOOL

        self._kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        self._kernel32.OpenProcess.restype = wintypes.HANDLE
        self._kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        self._kernel32.CloseHandle.restype = wintypes.BOOL

    def _execute_memory_list_command(self, command: int) -> bool:
        enable_memory_privileges()
        cmd_val = ctypes.c_int(command)
        status = self._NtSetSystemInformation(
            SYSTEM_MEMORY_LIST_INFORMATION,
            ctypes.byref(cmd_val),
            ctypes.sizeof(cmd_val),
        )
        return status == 0

    def purge_standby_list(self) -> bool:
        return self._execute_memory_list_command(MEMORY_PURGE_STANDBY_LIST)

    def purge_low_priority_standby_list(self) -> bool:
        return self._execute_memory_list_command(MEMORY_PURGE_LOW_PRIORITY_STANDBY_LIST)

    def flush_modified_list(self) -> bool:
        return self._execute_memory_list_command(MEMORY_FLUSH_MODIFIED_LIST)

    def empty_system_working_set(self) -> bool:
        enable_memory_privileges()
        try:
            max_size_t = ctypes.c_size_t(-1).value
            res = self._SetSystemFileCacheSize(max_size_t, max_size_t, 0)
            return bool(res)
        except Exception:
            return False

    def empty_process_working_sets(self) -> int:
        enable_memory_privileges()
        cleaned_count = 0

        for proc in psutil.process_iter(["pid", "name"]):
            try:
                pid = proc.info["pid"]
                if pid <= 4:
                    continue
                h_process = self._kernel32.OpenProcess(
                    PROCESS_QUERY_INFORMATION | PROCESS_SET_QUOTA, False, pid
                )
                if h_process:
                    try:
                        if self._EmptyWorkingSet(h_process):
                            cleaned_count += 1
                    finally:
                        self._kernel32.CloseHandle(h_process)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        return cleaned_count

    def clean_all(self) -> dict:
        before = get_ram_status()

        proc_count = self.empty_process_working_sets()
        cache_ok = self.empty_system_working_set()
        modified_ok = self.flush_modified_list()
        standby_ok = self.purge_standby_list()
        low_standby_ok = self.purge_low_priority_standby_list()

        after = get_ram_status()
        available_gain_mb = max(0.0, round((after["raw_avail"] - before["raw_avail"]) / (1024 * 1024), 2))

        return {
            "processes_cleaned": proc_count,
            "cache_cleared": cache_ok,
            "modified_cleared": modified_ok,
            "standby_cleared": standby_ok,
            "low_standby_cleared": low_standby_ok,
            "before": before,
            "after": after,
            "available_gain_mb": available_gain_mb,
        }
