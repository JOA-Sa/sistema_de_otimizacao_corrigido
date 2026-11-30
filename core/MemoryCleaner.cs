using System;
using System.ComponentModel;
using System.Diagnostics;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;

namespace CommandCenterBoost.Memory
{
    public static class Cleaner
    {
        [StructLayout(LayoutKind.Sequential)]
        public struct MemoryStatus
        {
            internal uint Length;
            public uint Load;
            public ulong TotalPhysical;
            public ulong AvailablePhysical;
            private ulong totalPageFile, availablePageFile, totalVirtual,
                          availableVirtual, availableExtendedVirtual;
        }

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern bool GlobalMemoryStatusEx(ref MemoryStatus status);

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern SafeProcessHandle OpenProcess(uint access, bool inherit, int pid);

        [DllImport("psapi.dll", SetLastError = true)]
        private static extern bool EmptyWorkingSet(SafeProcessHandle process);

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern bool SetSystemFileCacheSize(UIntPtr minimum, UIntPtr maximum, uint flags);

        [DllImport("ntdll.dll")]
        private static extern int NtSetSystemInformation(int informationClass, ref int command, uint size);

        public static bool TrimCache()
        {
            var limit = UIntPtr.Size == 8 ? new UIntPtr(ulong.MaxValue) : new UIntPtr(uint.MaxValue);
            return SetSystemFileCacheSize(limit, limit, 0);
        }

        private static bool UpdateMemoryList(int command)
        {
            const int systemMemoryListInformation = 80;
            return NtSetSystemInformation(systemMemoryListInformation, ref command, sizeof(int)) == 0;
        }

        public static bool FlushModified() { return UpdateMemoryList(3); }
        public static bool PurgeStandby() { return UpdateMemoryList(4); }
        public static bool PurgeLowPriorityStandby() { return UpdateMemoryList(5); }

        public struct TrimResult
        {
            public int Completed, Denied, OtherFailures;
        }

        public static int TrimProcesses() { return TrimProcessesDetailed().Completed; }

        public static TrimResult TrimProcessesDetailed()
        {
            var result = new TrimResult();
            foreach (var process in Process.GetProcesses())
            {
                using (process)
                {
                    if (process.Id <= 4) continue;
                    int error = Trim(process.Id);
                    if (error == 0) result.Completed++;
                    else if (error == 5) result.Denied++;
                    else result.OtherFailures++;
                }
            }
            return result;
        }

        public static MemoryStatus Read()
        {
            var status = new MemoryStatus();
            status.Length = (uint)Marshal.SizeOf(typeof(MemoryStatus));
            if (!GlobalMemoryStatusEx(ref status))
                throw new Win32Exception(Marshal.GetLastWin32Error());
            return status;
        }

        // Zero means success. Otherwise return the Windows error for this PID.
        public static int Trim(int pid)
        {
            if (pid <= 4) throw new ArgumentOutOfRangeException("pid");
            const uint queryLimitedInformation = 0x1000, setQuota = 0x0100;
            using (var process = OpenProcess(queryLimitedInformation | setQuota, false, pid))
            {
                if (process.IsInvalid || !EmptyWorkingSet(process))
                    return Marshal.GetLastWin32Error();
                return 0;
            }
        }
    }
}
