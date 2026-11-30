from pathlib import Path

import clr
from core.admin_utils import enable_memory_privileges

clr.AddReference(str(Path(__file__).resolve().with_name("MemoryCleaner.dll")))
from CommandCenterBoost.Memory import Cleaner


def get_ram_status() -> dict:
    stat = Cleaner.Read()
    total_gb = stat.TotalPhysical / (1024 ** 3)
    avail_gb = stat.AvailablePhysical / (1024 ** 3)
    used_gb = total_gb - avail_gb

    return {
        "total_gb": round(total_gb, 2),
        "used_gb": round(used_gb, 2),
        "free_gb": round(avail_gb, 2),
        "percent": stat.Load,
        "raw_total": stat.TotalPhysical,
        "raw_avail": stat.AvailablePhysical,
        "raw_used": stat.TotalPhysical - stat.AvailablePhysical,
    }


class WinMemoryCleanerNative:
    """Implementacao nativa inspirada no WinMemoryCleaner."""

    def purge_standby_list(self) -> bool:
        enable_memory_privileges()
        return Cleaner.PurgeStandby()

    def purge_low_priority_standby_list(self) -> bool:
        enable_memory_privileges()
        return Cleaner.PurgeLowPriorityStandby()

    def flush_modified_list(self) -> bool:
        enable_memory_privileges()
        return Cleaner.FlushModified()

    def empty_system_working_set(self) -> bool:
        enable_memory_privileges()
        return Cleaner.TrimCache()

    def empty_process_working_sets(self) -> int:
        enable_memory_privileges()
        return Cleaner.TrimProcesses()

    def process_results(self):
        enable_memory_privileges()
        return Cleaner.TrimProcessesDetailed()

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
