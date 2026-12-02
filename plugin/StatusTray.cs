using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;

namespace RhinoMCPPlugin
{
    /// <summary>
    /// Starts RhinoMCPTray.exe, shipped next to the plug-in: one tray icon and
    /// window for all running Rhino instances. A second launch only signals the
    /// running copy, so every Rhino can call this.
    /// </summary>
    static class StatusTray
    {
        private const string ExeName = "RhinoMCPTray.exe";

        public static string ExePath =>
            Path.Combine(Path.GetDirectoryName(typeof(StatusTray).Assembly.Location) ?? "", ExeName);

        /// <returns>false on macOS, or when the exe is missing or cannot start.</returns>
        public static bool Launch(bool showWindow)
        {
            if (!OperatingSystem.IsWindows() || !File.Exists(ExePath)) return false;

            // Process.Start lets the child inherit every inheritable handle Rhino
            // holds, the open .3dm among them, and the tray outlives this Rhino:
            // the document stayed locked (#81). CreateProcess can refuse them.
            var commandLine = new StringBuilder($"\"{ExePath}\"{(showWindow ? " --show" : "")}");
            var startup = new STARTUPINFO { cb = Marshal.SizeOf<STARTUPINFO>() };
            if (!CreateProcess(null, commandLine, IntPtr.Zero, IntPtr.Zero, bInheritHandles: false, 0, IntPtr.Zero,
                    Path.GetDirectoryName(ExePath), ref startup, out PROCESS_INFORMATION process))
            {
                return false;
            }
            CloseHandle(process.hThread);
            CloseHandle(process.hProcess);
            return true;
        }

        [DllImport("kernel32.dll", EntryPoint = "CreateProcessW", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern bool CreateProcess(string lpApplicationName, StringBuilder lpCommandLine,
            IntPtr lpProcessAttributes, IntPtr lpThreadAttributes, bool bInheritHandles, uint dwCreationFlags,
            IntPtr lpEnvironment, string lpCurrentDirectory, ref STARTUPINFO lpStartupInfo,
            out PROCESS_INFORMATION lpProcessInformation);

        [DllImport("kernel32.dll")]
        private static extern bool CloseHandle(IntPtr handle);

        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        private struct STARTUPINFO
        {
            public int cb;
            public string lpReserved, lpDesktop, lpTitle;
            public int dwX, dwY, dwXSize, dwYSize, dwXCountChars, dwYCountChars, dwFillAttribute, dwFlags;
            public short wShowWindow, cbReserved2;
            public IntPtr lpReserved2, hStdInput, hStdOutput, hStdError;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct PROCESS_INFORMATION
        {
            public IntPtr hProcess, hThread;
            public int dwProcessId, dwThreadId;
        }
    }
}
