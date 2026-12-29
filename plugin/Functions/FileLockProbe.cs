using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;

namespace RhinoMCPPlugin.Functions;

/// <summary>
/// Best-effort identification of processes holding a file on Windows using the
/// Restart Manager. Failure to probe never replaces the original save error.
/// </summary>
internal static class FileLockProbe
{
    [StructLayout(LayoutKind.Sequential)]
    private struct FILETIME { public uint dwLowDateTime; public uint dwHighDateTime; }

    [StructLayout(LayoutKind.Sequential)]
    private struct RM_UNIQUE_PROCESS
    {
        public int dwProcessId;
        public FILETIME ProcessStartTime;
    }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private struct RM_PROCESS_INFO
    {
        public RM_UNIQUE_PROCESS Process;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 256)] public string strAppName;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 64)] public string strServiceShortName;
        public int ApplicationType;
        public uint AppStatus;
        public uint TSSessionId;
        [MarshalAs(UnmanagedType.Bool)] public bool bRestartable;
    }

    [DllImport("rstrtmgr.dll", CharSet = CharSet.Unicode)]
    private static extern int RmStartSession(out uint pSessionHandle, int dwSessionFlags, StringBuilder strSessionKey);

    [DllImport("rstrtmgr.dll")]
    private static extern int RmEndSession(uint pSessionHandle);

    [DllImport("rstrtmgr.dll", CharSet = CharSet.Unicode)]
    private static extern int RmRegisterResources(uint pSessionHandle, uint nFiles, string[] rgsFileNames,
        uint nApplications, IntPtr rgApplications, uint nServices, IntPtr rgsServiceNames);

    [DllImport("rstrtmgr.dll", CharSet = CharSet.Unicode)]
    private static extern int RmGetList(uint dwSessionHandle, out uint pnProcInfoNeeded,
        ref uint pnProcInfo, IntPtr rgAffectedApps, out uint lpdwRebootReasons);

    public static bool TryFindBlockingProcesses(string path, out List<(int Pid, string Name)> processes)
    {
        processes = new List<(int, string)>();
        if (!OperatingSystem.IsWindows() || string.IsNullOrWhiteSpace(path)) return false;
        uint session = 0;
        var key = new StringBuilder(64);
        try
        {
            if (RmStartSession(out session, 0, key) != 0) return false;
            if (RmRegisterResources(session, 1, new[] { path }, 0, IntPtr.Zero, 0, IntPtr.Zero) != 0) return false;
            uint needed = 0, count = 0, reasons;
            int result = RmGetList(session, out needed, ref count, IntPtr.Zero, out reasons);
            if (result == 234 && needed > 0)
            {
                count = needed;
                int size = Marshal.SizeOf<RM_PROCESS_INFO>();
                IntPtr buffer = Marshal.AllocHGlobal(size * (int)count);
                try
                {
                    result = RmGetList(session, out needed, ref count, buffer, out reasons);
                    if (result != 0) return false;
                    for (int i = 0; i < count; i++)
                    {
                        IntPtr item = IntPtr.Add(buffer, i * size);
                        var info = Marshal.PtrToStructure<RM_PROCESS_INFO>(item);
                        if (info.Process.dwProcessId <= 0 || info.Process.dwProcessId == Process.GetCurrentProcess().Id) continue;
                        string name = info.strAppName;
                        try
                        {
                            var proc = Process.GetProcessById(info.Process.dwProcessId);
                            if (!string.IsNullOrWhiteSpace(proc.ProcessName)) name = proc.ProcessName;
                        }
                        catch { /* process may have exited or be inaccessible */ }
                        processes.Add((info.Process.dwProcessId, string.IsNullOrWhiteSpace(name) ? "unknown" : name));
                    }
                }
                finally { Marshal.FreeHGlobal(buffer); }
            }
            return processes.Count > 0;
        }
        catch { return false; }
        finally
        {
            if (session != 0) { try { RmEndSession(session); } catch { } }
        }
    }
}
