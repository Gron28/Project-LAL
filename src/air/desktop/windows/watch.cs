// Noticing the owner's own mouse and keyboard, so that they always come first. Which keys they press is neither kept nor told.
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Drawing;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

namespace Air
{
    static class Owner
    {
        public static volatile bool Watch;
        const int Reach = 8, Moment = 250;      // pixels within milliseconds that count as a movement
        static readonly Win.Hook onKey = OnKey, onMouse = OnMouse;      // Windows calls these, so they must not be collected
        static readonly Win.Changed onChange = OnChange;
        static readonly Queue<Tuple<int, Point>> trail = new Queue<Tuple<int, Point>>();     // when the owner moved it, and how far
        static readonly Dictionary<string, int> told = new Dictionary<string, int>();
        static readonly Dictionary<IntPtr, Tuple<IntPtr, int, int>> focus = new Dictionary<IntPtr, Tuple<IntPtr, int, int>>();
        static IntPtr keys, mouse;
        static Action<Action> tell;
        static Point rest;                      // where the pointer was before it moved
        static volatile Tuple<Point, int> pressed;      // where the owner pressed a button last, and when
        static bool escapeDown;
        static volatile bool used;
        /// Is set when the owner does something. Whoever waits for it clears it first.
        public static readonly ManualResetEvent Came = new ManualResetEvent(false);
        static volatile int last, seen;         // the owner's last input and any input, in milliseconds since the computer started
        static volatile int acted;              // their last click, turn of the wheel or key, without mere movements of the mouse; 0: none
        static int escaped;

        static int Now { get { return Environment.TickCount; } }

        public static string Start()
        {
            var ready = new ManualResetEvent(false);
            string problem = "";
            tell = Program.Queue("events");
            // Windows takes a hook away from a thread that does not answer within a moment, so this one does nothing else.
            Program.Start("watch", () =>
            {
                try { Hook(); }
                catch (Win32Exception e) { problem = "LAL Air cannot notice when you use the mouse or the keyboard yourself: " + e.Message + "."; }
                ready.Set();
                if (problem != "") return;
                Win.SetWinEventHook(3, 3, IntPtr.Zero, onChange, 0, 0, 2);
                Win.SetWinEventHook(0x8005, 0x8005, IntPtr.Zero, onChange, 0, 0, 2);
                var timer = new System.Windows.Forms.Timer { Interval = 500 };
                timer.Tick += delegate { Missed(); };
                timer.Start();
                Application.Run();
            }, ApartmentState.STA);
            ready.WaitOne();
            return problem;
        }

        static void Hook()
        {
            if (keys != IntPtr.Zero) Win.UnhookWindowsHookEx(keys);
            if (mouse != IntPtr.Zero) Win.UnhookWindowsHookEx(mouse);
            IntPtr module = Win.GetModuleHandleW(null);
            keys = Win.SetWindowsHookExW(13, onKey, module, 0);
            if (keys == IntPtr.Zero) throw new Win32Exception();
            mouse = Win.SetWindowsHookExW(14, onMouse, module, 0);
            if (mouse == IntPtr.Zero) throw new Win32Exception();
            Win.GetCursorPos(out rest);
            seen = Now;
        }

        /// Windows drops a hook silently when it was late once, and does not call it for programs with higher rights. Then there is input here
        /// that no hook has told of. It counts as the owner's.
        static void Missed()
        {
            var input = new Win.LastInput { Size = 8 };
            if (!Win.GetLastInputInfo(ref input) || unchecked((int)input.Time - seen) < 300) return;
            Point at;
            bool moved = Win.GetCursorPos(out at) && at != rest;
            try { Hook(); }
            catch (Win32Exception e) { Program.Log(e); }
            if (!moved) acted = Now | 1;
            Theirs("mouse");
        }

        /// Whether the owner has done something themselves since then, in milliseconds since the computer started.
        public static bool Since(int then) { return used && unchecked(last - then) >= 0; }

        /// Seconds since the owner's own last input outside our terminal.
        public static double Idle() { return used ? unchecked(Now - last) / 1000.0 : 1000; }

        /// Seconds since they last pressed a button or a key or turned the wheel there. A mouse that was only moved does not count.
        public static double Acted() { return acted != 0 ? unchecked(Now - acted) / 1000.0 : 1000; }

        /// Where they pressed a mouse button last outside our terminal, and how many seconds ago.
        public static object Clicked()
        {
            Tuple<Point, int> it = pressed;
            return it == null ? null : new object[] { it.Item1.X, it.Item1.Y, unchecked(Now - it.Item2) / 1000.0 };
        }

        /// Where their pointer rests, or nothing while that is over a window of LAL Air.
        public static object Pointer()
        {
            Point at;
            if (!Win.GetCursorPos(out at)) return null;
            IntPtr there = Win.WindowFromPoint(at);
            return Desk.IsOwn(there) || Desk.IsOurs(there) ? null : new object[] { at.X, at.Y };
        }

        /// Input that the helper has just made is known here, even when no hook sees it.
        public static void Ours() { seen = Now; }

        static void Theirs(string what)
        {
            last = Now;
            used = true;
            Came.Set();
            Call.Return();          // the next press there is theirs, perhaps on “Stop”
            if (what != "keys") Peak.Yields();          // the companion is Air's own pointer and never follows theirs
            Tell(what, 250);
        }

        static void Tell(string what, int pause)
        {
            int before;
            if (!Watch || told.TryGetValue(what, out before) && unchecked(Now - before) < pause) return;
            told[what] = Now;
            tell(() => Program.Say(new Answer { { "event", "owner" }, { "what", what } }));
        }

        /// Not what the helper made itself, nor what a program makes up while it carries out one of our presses.
        static bool IsTheirs(IntPtr mark, int flags, int made) { return mark != Hand.Mark && !((flags & made) != 0 && Hand.Asking > 0); }

        static IntPtr OnKey(int code, IntPtr kind, IntPtr data)
        {
            if (code >= 0)
            {
                seen = Now;
                var key = (Win.KeyPressed)Marshal.PtrToStructure(data, typeof(Win.KeyPressed));
                bool down = kind.ToInt32() == 0x100 || kind.ToInt32() == 0x104, escape = key.Code == 0x1B;
                // For AltGr Windows presses a left Ctrl of its own, with this number and without our mark. The AltGr itself says whose it is.
                if (IsTheirs(key.Mark, key.Flags, 0x10) && !(key.Code == 0xA2 && (key.Scan == 0x21D || Hand.IsWide)))
                {
                    IntPtr front = Win.GetForegroundWindow();
                    if (down && !Desk.IsOwn(front) && !Desk.IsOurs(front)) { acted = Now | 1; Theirs("keys"); }
                    if (escape && down && !escapeDown) Escape();
                    if (escape) escapeDown = down; else if (down) escaped = 0;
                }
            }
            return Win.CallNextHookEx(IntPtr.Zero, code, kind, data);
        }

        static void Escape()
        {
            bool twice = escaped != 0 && unchecked(Now - escaped) < 1000;
            escaped = twice ? 0 : Now;
            Tell(twice ? "escape twice" : "escape", 0);
        }

        static IntPtr OnMouse(int code, IntPtr kind, IntPtr data)
        {
            if (code >= 0)
            {
                seen = Now;
                var now = (Win.MouseMoved)Marshal.PtrToStructure(data, typeof(Win.MouseMoved));
                int what = kind.ToInt32();
                IntPtr there = Win.WindowFromPoint(now.At);
                if (IsTheirs(now.Mark, now.Flags, 1) && (what == 0x200 ? Moved(now.At) && !Desk.IsOwn(there)
                    : !Desk.IsOwn(there) && !Desk.IsOurs(there) && what != 0x202 && what != 0x205 && what != 0x208 && what != 0x20C))
                {
                    bool click = what != 0x200 && what != 0x20A && what != 0x20E;
                    if (click) pressed = Tuple.Create(now.At, Now);
                    if (what != 0x200) acted = Now | 1;
                    Theirs(click ? "click" : "mouse");
                }
                rest = now.At;
            }
            return Win.CallNextHookEx(IntPtr.Zero, code, kind, data);
        }

        /// Their steps are added up, because the pointer can also be moved by the helper in between.
        static bool Moved(Point at)
        {
            while (trail.Count > 0 && unchecked(Now - trail.Peek().Item1) > Moment) trail.Dequeue();
            trail.Enqueue(Tuple.Create(Now, new Point(at.X - rest.X, at.Y - rest.Y)));
            int x = 0, y = 0;
            bool far = trail.Reverse().Any(t => { x += t.Item2.X; y += t.Item2.Y; return x * x + y * y >= Reach * Reach; });
            if (far) trail.Clear();
            return far;
        }

        // Which control had the keyboard ------------------------------------------------------------------------------------------

        static void OnChange(IntPtr hook, uint kind, IntPtr window, int thing, int child, uint thread, uint time)
        {
            if (kind == 3) { Desk.Came(window); return; }
            IntPtr root = Desk.Root(window);
            if (Desk.IsOwn(root) || Desk.IsOurs(root)) return;
            lock (focus)
            {
                if (focus.Count > 100) focus.Clear();
                focus[root] = Tuple.Create(window, thing, child);
            }
        }

        /// The control that had the keyboard last in a window, because Windows forgets it as soon as another window is in front.
        public static object Focus(IntPtr window, out object child)
        {
            Tuple<IntPtr, int, int> place;
            object found;
            child = null;
            lock (focus) if (!focus.TryGetValue(window, out place)) return null;
            return Win.AccessibleObjectFromEvent(place.Item1, place.Item2, place.Item3, out found, out child) == 0 ? found : null;
        }
    }
}
