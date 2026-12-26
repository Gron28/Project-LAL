"""A desktop of Windows that nobody sees, and a screen helper for it.

    unseen.run([script, ...], seconds)      runs a script there, with everything that it starts; returns (what it wrote, its status)
    unseen.build(folder, hands=False)       the helper as it is in the repository, only that it has no mouse and no keyboard: what it would press
                                            goes to the windows of that desktop as messages, and into the file that AIR_INPUT names
                                            hands=True: a mouse and a keyboard that do all that those of Windows do, see HANDS and order()
    unseen.take_mouse(folder)               with the next thing that this helper does, its owner moves the mouse

Nothing here can reach the real screen: Windows sends no input to a desktop that is not shown, and the helper made here cannot send any.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import msvcrt
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from unittest import mock

HANDLE, NUMBER, ANY = wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p

# What the helper asks Windows for, and what it gets here instead.
OWNER = "static void Theirs(string what)"
INSTEAD = {
    'public static extern uint SendInput(uint count, Input[] inputs, int size);':
        'public static uint SendInput(uint count, Input[] inputs, int size) { foreach (Input one in inputs) Pretend.Take(one); return count; }',
    'public static extern IntPtr GetForegroundWindow();': 'public static IntPtr GetForegroundWindow() { return Pretend.Front(); }',
    'public static extern bool GetCursorPos(out Point at);': 'public static bool GetCursorPos(out Point at) { at = Pretend.At; return true; }',
    'public static extern short GetAsyncKeyState(int key);': 'public static short GetAsyncKeyState(int key) { return 0; }',
    'public static extern bool GetLastInputInfo(ref LastInput last);': 'public static bool GetLastInputInfo(ref LastInput last) { return false; }',
    'public static extern IntPtr OpenInputDesktop(uint flags, bool inherit, uint rights);':
        'public static IntPtr OpenInputDesktop(uint flags, bool inherit, uint rights) { return new IntPtr(1); }',
    'public static extern bool CloseDesktop(IntPtr desktop);': 'public static bool CloseDesktop(IntPtr desktop) { return true; }',
    'public static extern bool GetCursorInfo(ref CursorNow now);':
        'public static bool GetCursorInfo(ref CursorNow now) '
        '{ now.Flags = 1; now.At = Pretend.At; now.Shape = LoadCursor(IntPtr.Zero, new IntPtr(32512)); return true; }',
}
PRETEND = """
// The mouse and the keyboard of a desktop that nobody sees.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;

namespace Air
{
    static class Pretend
    {
        public static Point At = new Point(700, 500);
        static readonly string file = Environment.GetEnvironmentVariable("AIR_INPUT"), hand = AppDomain.CurrentDomain.BaseDirectory + "hand";
        static IntPtr grabbed;
        static bool down;

        /// The highest window that is not one of ours. Windows says that a desktop which is not shown has none in front.
        public static IntPtr Front()
        {
            IntPtr found = IntPtr.Zero;
            Win.EnumWindows(delegate(IntPtr w, IntPtr _)
            {
                if (Win.IsWindowVisible(w) && Win.Title(w) != "" && !Desk.IsOurs(w)) found = w;
                return found == IntPtr.Zero;
            }, IntPtr.Zero);
            return found;
        }

        public static void Take(Win.Input one)
        {
            if (File.Exists(hand)) { File.Delete(hand); Owner.Theirs("mouse"); }
            string what;
            if (one.Kind == 1)
            {
                Win.KeyInput key = one.Data.Key;
                bool up = (key.Flags & 2) != 0;
                what = (up ? "key up " : "key down ") + key.Code;
                IntPtr target = Win.WindowFromPoint(At);
                Win.PostMessageW(target, up ? 0x101u : 0x100u, new IntPtr(key.Code), IntPtr.Zero);
            }
            else
            {
                Win.MouseInput mouse = one.Data.Mouse;
                bool placed = (mouse.Flags & 0x8000) != 0, moved = (mouse.Flags & 1) != 0 && (placed || mouse.X != 0 || mouse.Y != 0);
                // As Windows does it: the whole desktop is 65536 units wide.
                if (placed)
                    At = new Point(Win.GetSystemMetrics(76) + (int)((long)mouse.X * Win.GetSystemMetrics(78) >> 16),
                        Win.GetSystemMetrics(77) + (int)((long)mouse.Y * Win.GetSystemMetrics(79) >> 16));
                bool press = (mouse.Flags & 2) != 0, lift = (mouse.Flags & 4) != 0;
                what = press ? "down" : lift ? "up" : moved ? "move" : "nothing";
                if (press) grabbed = Win.WindowFromPoint(At);
                IntPtr target = down || press ? grabbed : Win.WindowFromPoint(At);
                Point inside = At;
                Win.ScreenToClient(target, ref inside);
                if (moved || press || lift)
                    Win.PostMessageW(target, press ? 0x201u : lift ? 0x202u : 0x200u, new IntPtr(down && !lift || press ? 1 : 0),
                        new IntPtr((inside.Y << 16) | (inside.X & 0xFFFF)));
                down = press || down && !lift;
            }
            if (!string.IsNullOrEmpty(file))
                File.AppendAllText(file, (Stopwatch.GetTimestamp() * 1000.0 / Stopwatch.Frequency).ToString("0.0",
                    System.Globalization.CultureInfo.InvariantCulture) + " " + At.X + " " + At.Y + " " + what + "\\n");
        }
    }
}
"""


# For play.cs, build(folder, hands=True): the same, but with a mouse and a keyboard that do what those of Windows do. Keys go to the control with the
# keyboard, with their place on it, and change what Windows says about Ctrl, Alt and Shift. Every button works, and the wheel. A letter without a key
# waits in a single place, where the next one overwrites it, for the windows that ask for that (the property AirSigns). All of it is written down, one
# line of JSON for each, in unseen/made/strokes.txt. What the owner does or has set is told with order().
HANDS = """
// The mouse and the keyboard of a desktop that nobody sees, for the bare hands.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;

namespace Air
{
    static class Pretend
    {
        [StructLayout(LayoutKind.Sequential)]
        struct Gui { public int Size, Flags; public IntPtr Active, Focus, Capture, Menu, Move, Caret; public int A, B, C, D; }
        [DllImport("user32.dll")] static extern bool GetGUIThreadInfo(uint thread, ref Gui info);
        [DllImport("user32.dll")] static extern int GetClassLongW(IntPtr window, int what);
        [DllImport("user32.dll")] static extern bool AttachThreadInput(uint a, uint b, bool on);
        [DllImport("user32.dll")] static extern bool SetKeyboardState(byte[] keys);
        [DllImport("user32.dll")] static extern bool GetKeyboardState(byte[] keys);
        [DllImport("user32.dll")] static extern IntPtr SetActiveWindow(IntPtr window);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr GetPropW(IntPtr window, string name);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern bool SetPropW(IntPtr window, string name, IntPtr value);
        [DllImport("user32.dll", EntryPoint = "SetForegroundWindow")] static extern bool Foreground(IntPtr window);
        [DllImport("user32.dll", EntryPoint = "GetKeyboardLayout")] static extern IntPtr RealLayout(uint thread);
        [DllImport("user32.dll", EntryPoint = "SystemParametersInfoW")] static extern bool RealSetting(uint what, uint a, ref uint value, uint b);
        [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr window, IntPtr after, int x, int y, int wide, int high, uint how);
        [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();

        static readonly string here = AppDomain.CurrentDomain.BaseDirectory;
        static readonly Stream strokes = new FileStream(here + "strokes.txt", FileMode.Append, FileAccess.Write, FileShare.ReadWrite);
        static readonly HashSet<int> down = new HashSet<int>();
        static readonly HashSet<Tuple<uint, uint>> joined = new HashSet<Tuple<uint, uint>>();
        static readonly Random dice = new Random(7);
        static Dictionary<string, string> orders = new Dictionary<string, string>();
        static DateTime read;
        static Point place = new Point(700, 500), pressed;
        static double before = -1000;
        static IntPtr grabbed;
        static int held;                // buttons, as messages tell them

        static Pretend()
        {
            var thread = new Thread(() =>
            {
                for (string last = Order("touch"); ; Thread.Sleep(3))
                {
                    string now = Order("touch");
                    if (now != last && now != "") Owner.Theirs("mouse");
                    last = now;
                }
            });
            thread.IsBackground = true;
            thread.Start();
        }

        static string Order(string name)
        {
            lock (down)
            {
                try
                {
                    DateTime then = File.GetLastWriteTimeUtc(here + "orders");
                    if (then != read)
                    {
                        var found = new Dictionary<string, string>();
                        foreach (string line in File.ReadAllLines(here + "orders")) found[line.Split('=')[0]] = line.Substring(line.IndexOf('=') + 1);
                        orders = found;
                        read = then;
                    }
                }
                catch (IOException) { }         // it is being written
                string value;
                return orders.TryGetValue(name, out value) ? value : "";
            }
        }

        static int Number(string name, int usual) { int value; return int.TryParse(Order(name), out value) ? value : usual; }

        public static Point At { get { return place; } }
        public static bool Swapped { get { return Number("swapped", 0) != 0; } }
        public static bool Caps { get { return Number("caps", 0) != 0; } }

        public static uint Setting(uint what, uint usual)
        {
            uint value = 0;
            return (uint)Number("setting" + what, RealSetting(what, 0, ref value, 0) ? (int)value : (int)usual);
        }

        public static IntPtr Layout(uint thread)
        {
            string wanted = Order("layout");
            return wanted == "" ? RealLayout(thread) : new IntPtr(unchecked((int)Convert.ToUInt32(wanted, 16)));
        }

        public static short State(int key)
        {
            if (Array.IndexOf(Order("holding").Split(','), key.ToString()) >= 0) return short.MinValue;
            int left = key >= 0x10 && key <= 0x12 ? 0xA0 + 2 * (key - 0x10) : key;
            lock (down) return down.Contains(key) || down.Contains(left) || left != key && down.Contains(left + 1) ? short.MinValue : (short)0;
        }

        public static IntPtr Front()
        {
            IntPtr found = IntPtr.Zero;
            Win.EnumWindows(delegate(IntPtr w, IntPtr _)
            {
                if (Win.IsWindowVisible(w) && Win.Title(w) != "" && !Desk.IsOurs(w)) found = w;
                return found == IntPtr.Zero;
            }, IntPtr.Zero);
            return found;
        }

        public static IntPtr Focus()
        {
            IntPtr front = Front();
            var info = new Gui { Size = Marshal.SizeOf(typeof(Gui)) };
            uint thread = front == IntPtr.Zero ? 0 : Win.GetWindowThreadProcessId(front, IntPtr.Zero);
            return thread != 0 && GetGUIThreadInfo(thread, ref info) && info.Focus != IntPtr.Zero ? info.Focus : front;
        }

        /// Windows does not change the order of windows on a desktop that is not shown when it is only asked for the one in front.
        public static bool Raise(IntPtr window)
        {
            Foreground(window);
            foreach (int above in new[] { -1, -2 }) SetWindowPos(window, new IntPtr(above), 0, 0, 0, 0, 1 | 2 | 0x10);
            uint other = Win.GetWindowThreadProcessId(window, IntPtr.Zero), mine = GetCurrentThreadId();
            AttachThreadInput(mine, other, true);       // only then may it be told that it has the keyboard
            SetActiveWindow(window);
            AttachThreadInput(mine, other, false);
            return true;
        }

        public static uint Take(Win.Input[] all)
        {
            if (Number("deaf", 0) != 0) return 0;
            foreach (Win.Input one in all)
                if (one.Kind == 1) Key(one.Data.Key); else Mouse(one.Data.Mouse, all.Length == 1);
            return (uint)all.Length;
        }

        static void Key(Win.KeyInput key)
        {
            bool up = (key.Flags & 2) != 0, sign = (key.Flags & 4) != 0;
            IntPtr target = Focus();
            if (sign)
            {
                Tell("sign " + (up ? "up" : "down"), key.Scan, 0, key.Flags);
                if (GetPropW(target, "AirSigns") != IntPtr.Zero)
                {
                    if (!up) SetPropW(target, "AirSign", new IntPtr(key.Scan));
                    Win.PostMessageW(target, up ? 0x101u : 0x100u, new IntPtr(0xE7), IntPtr.Zero);
                }
                else if (!up) Win.PostMessageW(target, 0x102u, new IntPtr(key.Scan), new IntPtr(1));
                return;
            }
            bool was;
            lock (down) { was = down.Contains(key.Code); if (up) down.Remove(key.Code); else down.Add(key.Code); }
            if (key.Code == 0xA5 && Number("altgr", 0) != 0) lock (down) if (up) down.Remove(0xA2); else down.Add(0xA2);      // Windows adds a Ctrl
            Tell("key " + (up ? "up" : "down"), key.Code, key.Scan, key.Flags);
            int code = key.Code >= 0xA0 && key.Code <= 0xA5 ? 0x10 + (key.Code - 0xA0) / 2 : key.Code;
            if (code >= 0x10 && code <= 0x12) Hold(target);
            bool alt = State(0x12) != 0 && State(0x11) == 0;
            int data = 1 | key.Scan << 16 | ((key.Flags & 1) != 0 ? 1 << 24 : 0) | (alt ? 1 << 29 : 0) | (up || was ? 1 << 30 : 0)
                | (up ? 1 << 31 : 0);
            Win.PostMessageW(target, (up ? 0x101u : 0x100u) + (alt || code == 0x12 ? 4u : 0), new IntPtr(code), new IntPtr(data));
        }

        /// What Windows says about Ctrl, Alt and Shift in the thread of the program. The two threads share it as long as one of them is down.
        static void Hold(IntPtr window)
        {
            uint other = Win.GetWindowThreadProcessId(window, IntPtr.Zero), mine = GetCurrentThreadId();
            var keys = new byte[256];
            lock (down)
            {
                if (AttachThreadInput(mine, other, true)) joined.Add(Tuple.Create(mine, other));
                GetKeyboardState(keys);
                foreach (int code in new[] { 0x10, 0x11, 0x12, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5 }) keys[code] = (byte)(State(code) != 0 ? 0x80 : 0);
                SetKeyboardState(keys);
                if (State(0x10) != 0 || State(0x11) != 0 || State(0x12) != 0) return;
                foreach (Tuple<uint, uint> pair in joined) AttachThreadInput(pair.Item1, pair.Item2, false);
                joined.Clear();
            }
        }

        static void Mouse(Win.MouseInput mouse, bool alone)
        {
            uint flags = mouse.Flags;
            if ((flags & 1) != 0)
            {
                bool placed = (flags & 0x8000) != 0;
                int left = Win.GetSystemMetrics(76), top = Win.GetSystemMetrics(77), wide = Win.GetSystemMetrics(78), high = Win.GetSystemMetrics(79);
                // As Windows does it: the whole desktop is 65536 units wide.
                Point to = placed ? new Point(left + (int)((long)mouse.X * wide >> 16), top + (int)((long)mouse.Y * high >> 16))
                    : new Point(place.X + mouse.X, place.Y + mouse.Y);
                int tremor = alone && placed ? Number("tremor", 0) : 0;
                to.Offset(dice.Next(-tremor, tremor + 1), dice.Next(-tremor, tremor + 1));
                string[] cage = Order("cage").Split(',');
                var room = cage.Length == 4 ? new Rectangle(int.Parse(cage[0]), int.Parse(cage[1]), int.Parse(cage[2]), int.Parse(cage[3]))
                    : new Rectangle(left, top, wide, high);
                place = new Point(Math.Max(room.Left, Math.Min(room.Right - 1, to.X)), Math.Max(room.Top, Math.Min(room.Bottom - 1, to.Y)));
                Tell(placed ? "move" : "push", mouse.X, mouse.Y, flags);
                Send(0x200, 0, held != 0 ? grabbed : Win.WindowFromPoint(place));
            }
            if ((flags & 0x1800) != 0)
            {
                int turn = unchecked((int)mouse.Data);
                Tell((flags & 0x800) != 0 ? "wheel" : "tilt", turn, 0, flags);
                Win.PostMessageW(Win.WindowFromPoint(place), (flags & 0x800) != 0 ? 0x20Au : 0x20Eu, new IntPtr(turn << 16),
                    new IntPtr(place.Y << 16 | place.X & 0xFFFF));
            }
            // The left button is 2 and 4, the right one 8 and 0x10, the middle one 0x20 and 0x40, the two at the side 0x80 and 0x100.
            for (int i = 0; i < 4; i++)
            {
                uint press = 2u << 2 * i, lift = 4u << 2 * i;
                if ((flags & (press | lift)) == 0) continue;
                bool goes = (flags & press) != 0;
                int button = i == 3 ? 2 + (int)mouse.Data : i, seen = i < 2 && Swapped ? 1 - i : button;      // Windows exchanges them, too
                int bit = new[] { 1, 2, 0x10, 0x20, 0x40 }[seen], code = new[] { 1, 2, 4, 5, 6 }[button];
                lock (down) if (goes) down.Add(code); else down.Remove(code);
                Tell((goes ? "down " : "up ") + new[] { "left", "right", "middle", "back", "forward" }[seen], (int)mouse.Data, 0, flags);
                if (goes)
                {
                    IntPtr under = Win.WindowFromPoint(place), root = Win.GetAncestor(under, 2);
                    if (root != Front() && Win.Title(root) != "" && !Desk.IsOurs(root)) Raise(root);        // a press brings its window to the front
                    if (held == 0) grabbed = under;
                    held |= bit;
                }
                else held &= ~bit;
                double now = Clock();
                bool twice = goes && now - before < 450 && Math.Abs(place.X - pressed.X) + Math.Abs(place.Y - pressed.Y) < 5
                    && (GetClassLongW(grabbed, -26) & 8) != 0;
                if (goes) { before = twice ? -1000 : now; pressed = place; }
                uint message = new uint[] { 0x201, 0x204, 0x207, 0x20B, 0x20B }[seen] + (goes ? twice ? 2u : 0 : 1);
                Send(message, seen > 2 ? seen - 2 << 16 : 0, grabbed);
            }
        }

        static void Send(uint message, int high, IntPtr target)
        {
            Point inside = place;
            Win.ScreenToClient(target, ref inside);
            int keys = held | (State(0x11) != 0 ? 8 : 0) | (State(0x10) != 0 ? 4 : 0);
            Win.PostMessageW(target, message, new IntPtr(keys | high), new IntPtr(inside.Y << 16 | inside.X & 0xFFFF));
        }

        static double Clock() { return Stopwatch.GetTimestamp() * 1000.0 / Stopwatch.Frequency; }

        static void Tell(string what, int a, int b, uint flags)
        {
            byte[] line = Encoding.UTF8.GetBytes(string.Format(System.Globalization.CultureInfo.InvariantCulture,
                "[{0:0.000}, \\"{1}\\", {2}, {3}, {4}, {5}, {6}]\\n", Clock(), what, place.X, place.Y, a, b, flags));
            strokes.Write(line, 0, line.Length);
            strokes.Flush();
        }
    }
}
"""
REAL = {        # file: {what is asked of Windows there: who answers here}
    "native.cs": {
        'public static extern uint SendInput(uint count, Input[] inputs, int size);':
            'public static uint SendInput(uint count, Input[] inputs, int size) { return Pretend.Take(inputs); }',
        'public static extern short GetAsyncKeyState(int key);': 'public static short GetAsyncKeyState(int key) { return Pretend.State(key); }',
        'public static extern bool SetForegroundWindow(IntPtr window);':
            'public static bool SetForegroundWindow(IntPtr window) { return Pretend.Raise(window); }',
        'public static extern IntPtr GetKeyboardLayout(uint thread);':
            'public static IntPtr GetKeyboardLayout(uint thread) { return Pretend.Layout(thread); }',
    },
    "letters.cs": {"(Win.GetKeyState(0x14) & 1) != 0": "Pretend.Caps",
                   "return ui.GetFocusedElement();": "return ui.ElementFromHandle(Pretend.Focus());"},
    "play.cs": {"Win.GetSystemMetrics(23) != 0": "Pretend.Swapped", "Win.Setting(": "Pretend.Setting("},
}


def order(folder, **orders):
    """What the owner of the pretended mouse does or has set: touch=NUMBER (another one than before: their hand comes), holding="17,1" (numbers of
    keys), tremor=PIXELS, cage="x,y,width,height" (a program holds the pointer there), swapped=1, caps=1, layout="080A080A",
    altgr=1, setting8220=0, deaf=1 (Windows takes nothing)."""
    made = Path(folder) / "unseen" / "made"
    (made / "orders.new").write_text("".join(f"{name}={value}\n" for name, value in orders.items()), encoding="ascii")
    # The clock of files is too coarse for two orders in a row.
    later = (made / "orders").stat().st_mtime + 1 if (made / "orders").exists() else 1_000_000_000
    os.utime(made / "orders.new", (later, later))
    for _ in range(200):
        try:
            return os.replace(made / "orders.new", made / "orders")
        except PermissionError:         # it is being read
            time.sleep(0.005)
    raise RuntimeError("the helper does not let go of its orders")


def build(folder, hands=False):
    """The helper for the unseen desktop, made from the sources as they are now."""
    from air.desktop import windows
    source = Path(folder) / "unseen"
    shutil.rmtree(source, ignore_errors=True)
    shutil.copytree(windows.HERE, source, ignore=shutil.ignore_patterns("__pycache__"))
    code = (source / "native.cs").read_text(encoding="utf-8")
    for line, instead in {**INSTEAD, **(REAL["native.cs"] if hands else {})}.items():
        start = code.find(line)
        if start < 0 or code.count(line) != 1:
            raise RuntimeError(f"native.cs has changed: {line}")
        attribute = code.rfind("[DllImport", 0, start)
        code = code[:attribute] + instead + code[start + len(line):]
    (source / "native.cs").write_text(code, encoding="utf-8")
    (source / "pretend.cs").write_text(HANDS if hands else PRETEND, encoding="utf-8")
    for name, lines in REAL.items() if hands else ():
        code = (source / name).read_text(encoding="utf-8")
        for asked, answers in lines.items():
            if name != "native.cs" and asked not in code:
                raise RuntimeError(f"{name} has changed: {asked}")
            code = code.replace(asked, answers)
        (source / name).write_text(code, encoding="utf-8")
    watch = (source / "watch.cs").read_text(encoding="utf-8")
    if watch.count(OWNER) != 1:
        raise RuntimeError(f"watch.cs has changed: {OWNER}")
    (source / "watch.cs").write_text(watch.replace(OWNER, "public " + OWNER), encoding="utf-8")
    with mock.patch.object(windows, "HERE", source):
        return windows.build(source / "made", home=source)          # never the one with the real mouse


def take_mouse(folder):
    (Path(folder) / "unseen" / "made" / "hand").touch()


def here():
    """Whether this process runs on a desktop that nobody sees."""
    return bool(os.environ.get("AIR_UNSEEN")) and desktop() == os.environ["AIR_UNSEEN"]


def desktop():
    user, name = ctypes.WinDLL("user32"), ctypes.create_unicode_buffer(200)
    user.GetThreadDesktop.restype = HANDLE
    user.GetUserObjectInformationW(HANDLE(user.GetThreadDesktop(ctypes.WinDLL("kernel32").GetCurrentThreadId())), 2, name, 400, None)
    return name.value


class Startup(ctypes.Structure):
    _fields_ = [("cb", NUMBER), ("a", wintypes.LPWSTR), ("desktop", wintypes.LPWSTR), ("title", wintypes.LPWSTR), ("numbers", NUMBER * 7),
                ("flags", NUMBER), ("show", wintypes.WORD), ("b", wintypes.WORD), ("c", ANY), ("stdin", HANDLE), ("stdout", HANDLE),
                ("stderr", HANDLE)]


class Started(ctypes.Structure):
    _fields_ = [("process", HANDLE), ("thread", HANDLE), ("pid", NUMBER), ("tid", NUMBER)]


def run(command, seconds, folder):
    """Runs a Python script on a new desktop. It ends with everything that it started when the time is over."""
    user, kernel = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    user.CreateDesktopW.restype, user.CreateDesktopW.argtypes = HANDLE, [wintypes.LPCWSTR, ANY, ANY, NUMBER, NUMBER, ANY]
    name = f"lal-air-{os.getpid()}"
    if not user.CreateDesktopW(name, None, None, 0, 0x10000000, None):
        raise ctypes.WinError(ctypes.get_last_error())
    said = Path(folder) / f"unseen-{os.getpid()}.txt"
    with open(said, "wb") as out, open(os.devnull, "r+b") as nothing:
        start = Startup(cb=ctypes.sizeof(Startup), desktop=f"winsta0\\{name}", flags=0x100, stdin=msvcrt.get_osfhandle(nothing.fileno()),
                        stdout=msvcrt.get_osfhandle(out.fileno()), stderr=msvcrt.get_osfhandle(out.fileno()))
        for handle in (start.stdin, start.stdout):
            os.set_handle_inheritable(handle, True)
        environment = "".join(f"{key}={value}\0" for key, value in
                              {**os.environ, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1", "AIR_UNSEEN": name}.items()) + "\0"
        started, line = Started(), ctypes.create_unicode_buffer(subprocess.list2cmdline([sys.executable, *map(str, command)]))
        if not kernel.CreateProcessW(None, line, None, None, True, 0x08000400, ctypes.create_unicode_buffer(environment), None, ctypes.byref(start),
                                     ctypes.byref(started)):
            raise ctypes.WinError(ctypes.get_last_error())
        late = kernel.WaitForSingleObject(HANDLE(started.process), int(seconds * 1000)) != 0
        if late:
            subprocess.run(["taskkill", "/PID", str(started.pid), "/T", "/F"], capture_output=True)
            kernel.WaitForSingleObject(HANDLE(started.process), 5000)
        status = NUMBER()
        kernel.GetExitCodeProcess(HANDLE(started.process), ctypes.byref(status))
        kernel.CloseHandle(HANDLE(started.process))
        kernel.CloseHandle(HANDLE(started.thread))
    text = said.read_text(encoding="utf-8", errors="replace") + ("[stopped: no time left]\n" if late else "")
    said.unlink()
    return text, status.value
