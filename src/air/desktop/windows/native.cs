// The functions of Windows itself that this program calls.
using System;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Text;

namespace Air
{
    static class Win
    {
        public delegate bool EachWindow(IntPtr window, IntPtr data);
        public delegate bool EachMonitor(IntPtr monitor, IntPtr dc, ref Rect box, IntPtr data);
        public delegate IntPtr Hook(int code, IntPtr kind, IntPtr data);
        public delegate void Changed(IntPtr hook, uint kind, IntPtr window, int thing, int child, uint thread, uint time);

        [StructLayout(LayoutKind.Sequential)] public struct MouseInput { public int X, Y; public uint Data, Flags, Time; public IntPtr Mark; }
        [StructLayout(LayoutKind.Sequential)] public struct KeyInput { public ushort Code, Scan; public uint Flags, Time; public IntPtr Mark; }
        [StructLayout(LayoutKind.Explicit)] public struct Either { [FieldOffset(0)] public MouseInput Mouse; [FieldOffset(0)] public KeyInput Key; }
        [StructLayout(LayoutKind.Sequential)] public struct Input { public uint Kind; public Either Data; }
        [StructLayout(LayoutKind.Sequential)] public struct KeyPressed { public int Code, Scan, Flags, Time; public IntPtr Mark; }
        [StructLayout(LayoutKind.Sequential)] public struct MouseMoved { public Point At; public int Data, Flags, Time; public IntPtr Mark; }
        [StructLayout(LayoutKind.Sequential)] public struct LastInput { public int Size; public uint Time; }
        [StructLayout(LayoutKind.Sequential, Pack = 1)] public struct Blend { public byte Op, Flags, Alpha, Format; }
        [StructLayout(LayoutKind.Sequential)]
        public struct BitmapHeader
        {
            public int Size, Width, Height;
            public short Planes, Bits;
            public int Compression, Bytes, X, Y, Used, Important;
        }
        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        public struct MonitorInfo { public int Size; public Rect Box, Work; public uint Flags; }

        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        public struct ProcessEntry
        {
            public int Size; public uint Usage, Id; public IntPtr Heap; public uint Module, Threads, Parent; public int Priority; public uint Flags;
            [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 260)] public string File;
        }

        // Windows
        [DllImport("user32.dll")] public static extern bool EnumWindows(EachWindow each, IntPtr data);
        [DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr window, EachWindow each, IntPtr data);
        [DllImport("user32.dll")] public static extern bool IsWindow(IntPtr window);
        [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr window);
        [DllImport("user32.dll")] public static extern bool IsWindowEnabled(IntPtr window);
        [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr window);
        [DllImport("user32.dll")] public static extern bool IsHungAppWindow(IntPtr window);
        [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
        [DllImport("user32.dll")] public static extern IntPtr OpenInputDesktop(uint flags, bool inherit, uint rights);
        [DllImport("user32.dll")] public static extern bool CloseDesktop(IntPtr desktop);
        [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr window);
        [DllImport("user32.dll")] public static extern IntPtr GetLastActivePopup(IntPtr window);
        [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr window, int how);
        [DllImport("user32.dll")] public static extern bool ShowWindowAsync(IntPtr window, int how);
        [DllImport("user32.dll")] public static extern IntPtr GetWindow(IntPtr window, uint which);
        [DllImport("user32.dll")] public static extern IntPtr GetAncestor(IntPtr window, uint which);
        [DllImport("user32.dll", EntryPoint = "GetWindowLongW")] public static extern int GetWindowLong(IntPtr window, int which);
        [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr window, out uint process);
        [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr window, IntPtr none);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetWindowTextW(IntPtr window, StringBuilder text, int most);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetClassNameW(IntPtr window, StringBuilder text, int most);
        [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr window, out Rect box);
        [DllImport("user32.dll")] public static extern int SetWindowLongW(IntPtr window, int which, int value);
        [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr window, IntPtr after, int x, int y, int width, int height, uint how);
        [DllImport("user32.dll")] public static extern IntPtr WindowFromPoint(Point at);
        [DllImport("user32.dll")] public static extern IntPtr ChildWindowFromPointEx(IntPtr window, Point at, uint skip);
        [DllImport("user32.dll")] public static extern bool ScreenToClient(IntPtr window, ref Point at);
        [DllImport("user32.dll")] public static extern IntPtr GetMenu(IntPtr window);
        [DllImport("user32.dll")] public static extern IntPtr GetSubMenu(IntPtr menu, int place);
        [DllImport("user32.dll")] public static extern uint GetMenuItemID(IntPtr menu, int place);
        [DllImport("user32.dll")] public static extern uint GetMenuState(IntPtr menu, uint place, uint how);
        [DllImport("user32.dll")] public static extern int MenuItemFromPoint(IntPtr window, IntPtr menu, Point at);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        public static extern int GetMenuStringW(IntPtr menu, uint place, StringBuilder text, int most, uint how);
        [DllImport("user32.dll", SetLastError = true)] public static extern bool PostMessageW(IntPtr window, uint message, IntPtr a, IntPtr b);
        [DllImport("user32.dll")] public static extern IntPtr SendMessageW(IntPtr window, uint message, IntPtr a, IntPtr b);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        public static extern IntPtr SendMessageW(IntPtr window, uint message, IntPtr a, string b);
        [DllImport("user32.dll")] public static extern IntPtr SendMessageW(IntPtr window, uint message, out int a, out int b);
        [DllImport("user32.dll", SetLastError = true)]
        public static extern IntPtr SendMessageTimeoutW(IntPtr window, uint message, IntPtr a, IntPtr b, uint how, uint limit, out IntPtr answer);
        [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr window, IntPtr dc, uint how);
        [DllImport("dwmapi.dll")] public static extern int DwmFlush();
        [DllImport("dwmapi.dll")] public static extern int DwmGetWindowAttribute(IntPtr window, int which, out int value, int size);
        [DllImport("dwmapi.dll")] public static extern int DwmGetWindowAttribute(IntPtr window, int which, out Rect value, int size);

        // Screens. A window that ignores the scaling of its screen counts in other pixels than we do.
        [DllImport("user32.dll")] public static extern bool EnumDisplayMonitors(IntPtr dc, IntPtr clip, EachMonitor each, IntPtr data);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern bool GetMonitorInfoW(IntPtr monitor, ref MonitorInfo info);
        [DllImport("shcore.dll")] public static extern int GetDpiForMonitor(IntPtr monitor, int kind, out uint x, out uint y);
        [DllImport("user32.dll")] public static extern IntPtr GetWindowDpiAwarenessContext(IntPtr window);
        [DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr context);
        [DllImport("user32.dll")] public static extern bool PhysicalToLogicalPointForPerMonitorDPI(IntPtr window, ref Point at);
        [DllImport("user32.dll")] public static extern int GetSystemMetrics(int which);

        // Mouse and keyboard
        [DllImport("user32.dll", SetLastError = true)] public static extern uint SendInput(uint count, Input[] inputs, int size);
        [DllImport("user32.dll")] public static extern bool GetCursorPos(out Point at);
        [DllImport("user32.dll")] public static extern short GetAsyncKeyState(int key);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern short VkKeyScanExW(char letter, IntPtr layout);
        [DllImport("user32.dll")] public static extern uint MapVirtualKeyW(uint code, uint how);
        [DllImport("user32.dll")] public static extern uint MapVirtualKeyExW(uint code, uint how, IntPtr layout);
        [DllImport("user32.dll")] public static extern IntPtr GetKeyboardLayout(uint thread);
        [DllImport("user32.dll")] public static extern short GetKeyState(int key);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        public static extern int ToUnicodeEx(uint code, uint scan, byte[] state, [Out] char[] letters, int most, uint how, IntPtr layout);
        [DllImport("user32.dll")] public static extern bool SystemParametersInfoW(uint what, uint a, ref uint value, uint how);
        [DllImport("user32.dll")] public static extern uint GetDoubleClickTime();
        [DllImport("winmm.dll")] public static extern uint timeBeginPeriod(uint milliseconds);
        [DllImport("winmm.dll")] public static extern uint timeEndPeriod(uint milliseconds);
        [DllImport("kernel32.dll", SetLastError = true)]
        public static extern IntPtr CreateWaitableTimerExW(IntPtr rights, IntPtr name, uint how, uint wanted);
        [DllImport("kernel32.dll", SetLastError = true)]
        public static extern bool SetWaitableTimer(IntPtr timer, ref long due, int again, IntPtr done, IntPtr data, bool wake);
        [DllImport("user32.dll")] public static extern bool GetLastInputInfo(ref LastInput last);
        [DllImport("user32.dll", SetLastError = true)] public static extern IntPtr SetWindowsHookExW(int kind, Hook hook, IntPtr module, uint thread);
        [DllImport("user32.dll")] public static extern bool UnhookWindowsHookEx(IntPtr hook);
        [DllImport("user32.dll")] public static extern IntPtr CallNextHookEx(IntPtr hook, int code, IntPtr kind, IntPtr data);
        [DllImport("user32.dll")]
        public static extern IntPtr SetWinEventHook(uint first, uint last, IntPtr module, Changed hook, uint process, uint thread, uint how);

        [DllImport("oleacc.dll")]
        public static extern int AccessibleObjectFromEvent(IntPtr window, int thing, int child,
            [MarshalAs(UnmanagedType.IDispatch)] out object found, [MarshalAs(UnmanagedType.Struct)] out object part);

        // Drawing
        [DllImport("user32.dll", SetLastError = true)]
        public static extern bool UpdateLayeredWindow(IntPtr window, IntPtr screen, ref Point at, ref Size size, IntPtr from, ref Point start,
            int key, ref Blend blend, int how);
        [DllImport("user32.dll")] public static extern bool SetWindowDisplayAffinity(IntPtr window, uint how);
        [DllImport("user32.dll")] static extern bool RedrawWindow(IntPtr window, IntPtr part, IntPtr region, uint how);
        /// All in it that waits to be drawn is drawn now.
        public static void Paint(IntPtr window) { RedrawWindow(window, IntPtr.Zero, IntPtr.Zero, 0x180); }
        [DllImport("user32.dll")] public static extern IntPtr GetDC(IntPtr window);
        [DllImport("user32.dll")] public static extern int ReleaseDC(IntPtr window, IntPtr dc);
        [DllImport("gdi32.dll")] public static extern IntPtr CreateCompatibleDC(IntPtr dc);
        [DllImport("gdi32.dll", SetLastError = true)]
        public static extern IntPtr CreateDIBSection(IntPtr dc, ref BitmapHeader header, uint use, out IntPtr bits, IntPtr section, uint offset);
        [DllImport("gdi32.dll")] public static extern IntPtr SelectObject(IntPtr dc, IntPtr thing);
        [DllImport("gdi32.dll")] public static extern bool DeleteObject(IntPtr thing);
        [DllImport("gdi32.dll")] public static extern bool DeleteDC(IntPtr dc);

        // Programs and their rights
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr GetModuleHandleW(string name);
        [DllImport("kernel32.dll", SetLastError = true)] public static extern IntPtr OpenProcess(uint rights, bool inherit, uint process);
        [DllImport("kernel32.dll")] public static extern bool CloseHandle(IntPtr handle);
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode)]
        public static extern bool QueryFullProcessImageNameW(IntPtr process, uint how, StringBuilder name, ref uint size);
        [DllImport("kernel32.dll")] public static extern IntPtr CreateToolhelp32Snapshot(uint what, uint process);
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] public static extern bool Process32FirstW(IntPtr all, ref ProcessEntry one);
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] public static extern bool Process32NextW(IntPtr all, ref ProcessEntry one);
        [DllImport("advapi32.dll", SetLastError = true)] public static extern bool OpenProcessToken(IntPtr process, uint rights, out IntPtr token);
        [DllImport("advapi32.dll")] public static extern bool GetTokenInformation(IntPtr token, int which, IntPtr data, int size, out int needed);
        [DllImport("advapi32.dll")] public static extern IntPtr GetSidSubAuthorityCount(IntPtr sid);
        [DllImport("advapi32.dll")] public static extern IntPtr GetSidSubAuthority(IntPtr sid, uint index);

        public static string Title(IntPtr window) { var text = new StringBuilder(512); GetWindowTextW(window, text, 512); return text.ToString(); }
        public static string Class(IntPtr window) { var text = new StringBuilder(256); GetClassNameW(window, text, 256); return text.ToString(); }
        [StructLayout(LayoutKind.Sequential)]
        struct Threads { public int Size, Flags; public IntPtr Active, Focus, Capture, Menu, Moving, Caret; public int Left, Top, Right, Bottom; }
        [DllImport("user32.dll")] static extern bool GetGUIThreadInfo(uint thread, ref Threads told);

        /// The control of a window that has the keyboard, or nothing.
        public static IntPtr Keyboard(IntPtr window) { bool taken; return Keyboard(window, out taken); }

        /// `taken`: a menu of it is open, or it is being moved, so that keys do something else than write.
        public static IntPtr Keyboard(IntPtr window, out bool taken)
        {
            uint process;
            var told = new Threads { Size = Marshal.SizeOf(typeof(Threads)) };
            bool good = GetGUIThreadInfo(GetWindowThreadProcessId(window, out process), ref told);
            taken = good && (told.Flags & 0x1E) != 0;
            return good ? told.Focus : IntPtr.Zero;
        }

        /// The window whose menu is open in the program of this one, or nothing.
        public static IntPtr Menu(IntPtr window)
        {
            uint process;
            var told = new Threads { Size = Marshal.SizeOf(typeof(Threads)) };
            return GetGUIThreadInfo(GetWindowThreadProcessId(window, out process), ref told) ? told.Menu : IntPtr.Zero;
        }

        /// One of the owner's settings that is a number, or this when Windows does not say.
        public static uint Setting(uint what, uint usual)
        {
            uint value = usual;
            return SystemParametersInfoW(what, 0, ref value, 0) ? value : usual;
        }

        /// Whether it is a classic text box with several lines.
        public static bool IsLines(IntPtr window)
        {
            return (GetWindowLong(window, -16) & 4) != 0 && Class(window).ToUpperInvariant().Contains("EDIT");
        }
        public static uint Process(IntPtr window) { uint process; GetWindowThreadProcessId(window, out process); return process; }

        // For the bare eyes: copies of the screen, the pointer, and which windows stay out of pictures
        [StructLayout(LayoutKind.Sequential)] public struct CursorNow { public int Size, Flags; public IntPtr Shape; public Point At; }
        [StructLayout(LayoutKind.Sequential)] public struct CursorShape { public int Icon, X, Y; public IntPtr Mask, Colour; }
        [DllImport("gdi32.dll", SetLastError = true)]
        public static extern bool BitBlt(IntPtr onto, int x, int y, int width, int height, IntPtr from, int left, int top, uint how);
        [DllImport("gdi32.dll")] public static extern bool GdiFlush();
        [DllImport("gdi32.dll")] public static extern IntPtr CreateRectRgn(int left, int top, int right, int bottom);
        [DllImport("gdi32.dll")] public static extern bool PtInRegion(IntPtr region, int x, int y);
        [DllImport("user32.dll")] public static extern int GetWindowRgn(IntPtr window, IntPtr region);
        [DllImport("user32.dll")] public static extern bool IsZoomed(IntPtr window);
        [DllImport("user32.dll")] public static extern bool GetWindowDisplayAffinity(IntPtr window, out uint how);
        [DllImport("user32.dll")] public static extern bool GetCursorInfo(ref CursorNow now);
        [DllImport("user32.dll")] public static extern bool GetIconInfo(IntPtr shape, out CursorShape parts);
        [DllImport("user32.dll", EntryPoint = "LoadCursorW")] public static extern IntPtr LoadCursor(IntPtr module, IntPtr name);
        [DllImport("user32.dll")]
        public static extern bool DrawIconEx(IntPtr dc, int x, int y, IntPtr shape, int width, int height, uint step, IntPtr brush, uint how);
        [DllImport("msvcrt.dll", EntryPoint = "memcmp", CallingConvention = CallingConvention.Cdecl)]
        public static extern int Differ(IntPtr a, IntPtr b, UIntPtr length);
    }
}
