// The Windows screen: what is on it (UI Automation), the keyboard (SendInput), and presses that leave the mouse alone.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Automation;
using System.Windows.Forms;

namespace LalSky
{
    static class Win
    {
        public delegate bool EachWindow(IntPtr window, IntPtr data);
        public delegate IntPtr Hook(int code, IntPtr kind, IntPtr data);
        [StructLayout(LayoutKind.Sequential)] public struct Rect { public int Left, Top, Right, Bottom; }
        [StructLayout(LayoutKind.Sequential)] public struct Mouse { public int X, Y; public uint Data, Flags, Time; public IntPtr Extra; }
        [StructLayout(LayoutKind.Sequential)] public struct Key { public ushort Code, Scan; public uint Flags, Time; public IntPtr Extra; }
        [StructLayout(LayoutKind.Explicit)] public struct Either { [FieldOffset(0)] public Mouse Mouse; [FieldOffset(0)] public Key Key; }
        [StructLayout(LayoutKind.Sequential)] public struct Input { public uint Type; public Either Data; }
        [DllImport("user32.dll")] public static extern bool EnumWindows(EachWindow each, IntPtr data);
        [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr w);
        [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr w);
        [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
        [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr w);
        [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr w, int how);
        [DllImport("user32.dll")] public static extern IntPtr GetWindow(IntPtr w, uint which);
        [DllImport("user32.dll", EntryPoint = "GetWindowLongW")] public static extern int GetWindowLong(IntPtr w, int which);
        [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr w, out uint process);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetWindowTextW(IntPtr w, StringBuilder text, int most);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetClassNameW(IntPtr w, StringBuilder text, int most);
        [DllImport("user32.dll", SetLastError = true)] public static extern uint SendInput(uint count, Input[] inputs, int size);
        [DllImport("user32.dll")] public static extern bool ScreenToClient(IntPtr w, ref Point place);
        [DllImport("user32.dll")] public static extern IntPtr ChildWindowFromPointEx(IntPtr w, Point place, uint skip);
        [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr w, out Rect place);
        [DllImport("user32.dll", SetLastError = true)] public static extern bool PostMessageW(IntPtr w, uint message, IntPtr a, IntPtr b);
        [DllImport("user32.dll")] public static extern bool GetCursorPos(out Point place);
        [DllImport("user32.dll")] public static extern bool IsHungAppWindow(IntPtr w);
        [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr w, IntPtr after, int x, int y, int wide, int tall, uint how);
        [DllImport("user32.dll")] public static extern bool SetWindowDisplayAffinity(IntPtr w, uint how);
        [DllImport("user32.dll")] public static extern bool RegisterHotKey(IntPtr w, int id, uint with, uint key);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr SendMessageW(IntPtr w, int message, IntPtr a, string b);
        [DllImport("user32.dll")] public static extern IntPtr GetDC(IntPtr w);
        [DllImport("user32.dll")] public static extern int ReleaseDC(IntPtr w, IntPtr dc);
        [StructLayout(LayoutKind.Sequential, Pack = 1)] public struct Blend { public byte Op, Flags, Alpha, Format; }
        [DllImport("user32.dll", SetLastError = true)] public static extern bool UpdateLayeredWindow(IntPtr w, IntPtr screen, ref Point place, ref Size size, IntPtr from, ref Point start, int key, ref Blend blend, int how);
        [DllImport("gdi32.dll")] public static extern IntPtr CreateCompatibleDC(IntPtr dc);
        [DllImport("gdi32.dll")] public static extern IntPtr SelectObject(IntPtr dc, IntPtr thing);
        [DllImport("gdi32.dll")] public static extern bool DeleteObject(IntPtr thing);
        [DllImport("gdi32.dll")] public static extern bool DeleteDC(IntPtr dc);
        [DllImport("kernel32.dll")] public static extern IntPtr GetConsoleWindow();
        [DllImport("dwmapi.dll")] public static extern int DwmSetWindowAttribute(IntPtr w, int which, ref int value, int size);
        [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
        [DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr context);
        [DllImport("user32.dll")] public static extern IntPtr SetWindowsHookExW(int kind, Hook hook, IntPtr module, uint thread);
        [DllImport("user32.dll")] public static extern IntPtr CallNextHookEx(IntPtr hook, int code, IntPtr kind, IntPtr data);
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr GetModuleHandleW(string name);
        [DllImport("dwmapi.dll")] public static extern int DwmGetWindowAttribute(IntPtr w, int which, out int value, int size);
        [StructLayout(LayoutKind.Sequential, Pack = 1)] public struct WaveFormat { public ushort Tag, Channels; public uint Rate, BytesPerSecond; public ushort Block, Bits, Extra; }
        [StructLayout(LayoutKind.Sequential)] public struct WaveHeader { public IntPtr Data; public uint Length, Recorded; public IntPtr User; public uint Flags, Loops; public IntPtr Next, Reserved; }
        [DllImport("winmm.dll")] public static extern int waveInOpen(out IntPtr wave, IntPtr device, ref WaveFormat format, IntPtr signal, IntPtr instance, uint flags);
        [DllImport("winmm.dll")] public static extern int waveInPrepareHeader(IntPtr wave, IntPtr header, int size);
        [DllImport("winmm.dll")] public static extern int waveInUnprepareHeader(IntPtr wave, IntPtr header, int size);
        [DllImport("winmm.dll")] public static extern int waveInAddBuffer(IntPtr wave, IntPtr header, int size);
        [DllImport("winmm.dll")] public static extern int waveInStart(IntPtr wave);
        [DllImport("winmm.dll")] public static extern int waveInReset(IntPtr wave);
        [DllImport("winmm.dll")] public static extern int waveInClose(IntPtr wave);
        [DllImport("winmm.dll", CharSet = CharSet.Unicode)] public static extern int mciSendStringW(string command, StringBuilder reply, int size, IntPtr window);
    }

    public class Desk : IDesk, IHere
    {
        readonly Shared shared; readonly List<Map> apps = new List<Map>();
        readonly Dictionary<string, AutomationElement> known = new Dictionary<string, AutomationElement>();
        readonly CacheRequest cache; readonly IntPtr own; IntPtr before;
        Rectangle area = Screen.PrimaryScreen.Bounds;
        Win.Hook keyHook, mouseHook;  // kept here, or the garbage collector would free them while Windows still calls them
        long lastHuman; string lastKey = "";
        Pointer pointer; readonly ManualResetEvent watching = new ManualResetEvent(false);
        volatile IntPtr panel; Rectangle panelPlace; readonly List<IntPtr> inPictures = new List<IntPtr>();
        Action hold = delegate { };
        public Action Hold { set { hold = value; } }
        public Action Escape = delegate { };
        static readonly Dictionary<string, ushort> Keys = new Dictionary<string, ushort>(StringComparer.OrdinalIgnoreCase) {
            {"Return",13},{"KP_Enter",13},{"Escape",27},{"Tab",9},{"space",32},{"BackSpace",8},{"Delete",46},{"Insert",45},{"Up",38},{"Down",40},
            {"Left",37},{"Right",39},{"Home",36},{"End",35},{"Prior",33},{"Next",34},{"ctrl",17},{"alt",18},{"shift",16},{"super",91},{"plus",187},
            {"minus",189},{"period",190},{"comma",188}};

        /// programs: one "name TAB id" per line, as Get-StartApps lists them.
        public Desk(Shared shared, string programs)
        {
            this.shared = shared; own = Win.GetForegroundWindow();
            // Started from a shortcut the console is not in front, and the front window belongs to its owner.
            string front = Class(own); if (front != "ConsoleWindowClass" && !front.StartsWith("CASCADIA")) own = Win.GetConsoleWindow();
            Sharp();
            foreach (string line in programs.Split('\n'))
            {
                string[] parts = line.Trim('\r', ' ').Split('\t');
                if (parts.Length == 2 && parts[0].Length > 0) apps.Add(new Map().With("name", parts[0]).With("key", parts[1]));
            }
            cache = new CacheRequest(); cache.AutomationElementMode = AutomationElementMode.Full; cache.TreeScope = TreeScope.Element;
            foreach (AutomationProperty p in new[] { AutomationElement.NameProperty, AutomationElement.ControlTypeProperty, AutomationElement.BoundingRectangleProperty,
                AutomationElement.IsEnabledProperty, AutomationElement.IsOffscreenProperty, AutomationElement.HasKeyboardFocusProperty, AutomationElement.IsPasswordProperty,
                AutomationElement.RuntimeIdProperty, AutomationElement.HelpTextProperty, ValuePattern.ValueProperty, RangeValuePattern.ValueProperty,
                TogglePattern.ToggleStateProperty, SelectionItemPattern.IsSelectedProperty, ExpandCollapsePattern.ExpandCollapseStateProperty }) cache.Add(p);
            var watcher = new Thread(Watch); watcher.IsBackground = true; watcher.SetApartmentState(ApartmentState.STA); watcher.Start(); watching.WaitOne(5000);
        }

        /// Without this Windows reports scaled positions on high-resolution screens and clicks land beside their target.
        static void Sharp()
        {
            try { Win.SetThreadDpiAwarenessContext(new IntPtr(-4)); } catch (EntryPointNotFoundException) { Win.SetProcessDPIAware(); }
        }

        // The owner's own input, told apart from Sky's by the mark Windows puts on injected input.
        void Watch()
        {
            Sharp();
            try { pointer = new Pointer(); Dress(pointer.Window); } catch (Exception) { pointer = null; }  // Sky works without it
            keyHook = delegate(int code, IntPtr kind, IntPtr data)
            {
                if (code >= 0 && (Marshal.ReadInt32(data, 8) & 0x10) == 0)
                {
                    Interlocked.Exchange(ref lastHuman, Stopwatch.GetTimestamp());
                    if (Marshal.ReadInt32(data) == 27) ThreadPool.QueueUserWorkItem(delegate { Escape(); });
                }
                return Win.CallNextHookEx(IntPtr.Zero, code, kind, data);
            };
            mouseHook = delegate(int code, IntPtr kind, IntPtr data)
            {
                // Moving the mouse disturbs nothing, because Sky has its own pointer. Presses on the panel are meant for Sky.
                if (code >= 0 && (Marshal.ReadInt32(data, 12) & 1) == 0 && kind.ToInt64() != 0x200 && !OnPanel(new Point(Marshal.ReadInt32(data), Marshal.ReadInt32(data, 4))))
                    Interlocked.Exchange(ref lastHuman, Stopwatch.GetTimestamp());
                return Win.CallNextHookEx(IntPtr.Zero, code, kind, data);
            };
            IntPtr module = Win.GetModuleHandleW(null);
            Win.SetWindowsHookExW(13, keyHook, module, 0);
            Win.SetWindowsHookExW(14, mouseHook, module, 0);
            watching.Set();
            Application.Run();
        }

        double Idle()
        {
            long last = Interlocked.Read(ref lastHuman);
            return last == 0 ? 1000 : (Stopwatch.GetTimestamp() - last) / (double)Stopwatch.Frequency;
        }

        // Windows ---------------------------------------------------------------

        static string Title(IntPtr w) { var s = new StringBuilder(400); Win.GetWindowTextW(w, s, 400); return s.ToString(); }
        static string Class(IntPtr w) { var s = new StringBuilder(200); Win.GetClassNameW(w, s, 200); return s.ToString(); }

        static Map Describe(IntPtr w)
        {
            uint id; Win.GetWindowThreadProcessId(w, out id); string program = "";
            try { program = Process.GetProcessById((int)id).ProcessName; } catch (Exception) { }
            return new Map().With("id", w.ToInt64()).With("title", Title(w)).With("class", Class(w)).With("program", program);
        }

        bool Counts(IntPtr w)
        {
            int cloaked = 0;
            // Sky's own panel is never a program that was opened, and an open menu belongs to its window.
            if (w == own || w == panel || !Win.IsWindowVisible(w) || Title(w).Length == 0 || Class(w) == "Progman" || Class(w).Contains("PopupWindow")) return false;
            try { Win.DwmGetWindowAttribute(w, 14, out cloaked, 4); } catch (DllNotFoundException) { }
            return cloaked == 0 && (Win.GetWindowLong(w, -20) & 0x80) == 0;
        }

        Map Windows()
        {
            var found = new List<object>(); IntPtr front = Win.GetForegroundWindow();
            if (front == panel && panel != IntPtr.Zero) front = before;  // its owner is typing to Sky; the work is behind it
            Win.EnumWindows(delegate(IntPtr w, IntPtr _) { if (Counts(w)) found.Insert(0, Describe(w)); return true; }, IntPtr.Zero);
            return new Map().With("windows", found).With("active", Counts(front) ? front.ToInt64() : 0);
        }

        static void Front(IntPtr w)
        {
            if (Win.IsIconic(w)) Win.ShowWindow(w, 9);
            // Windows lets a program change the front window only right after a key press.
            Press(18, true); Press(18, false);
            Win.SetForegroundWindow(w);
        }

        public void ShowOwnWindow(bool front)
        {
            if (front) { before = Win.GetForegroundWindow(); if (own != IntPtr.Zero) Front(own); }
            else if (before != IntPtr.Zero && before != own) Front(before);
        }

        // The panel and the pointer ---------------------------------------------------

        public void Dress(IntPtr window)
        {
            // Windows before version 2004 cannot leave a window out of pictures; there it is hidden for a moment instead.
            if (!Win.SetWindowDisplayAffinity(window, 0x11)) lock (inPictures) inPictures.Add(window);
            int round = 2; try { Win.DwmSetWindowAttribute(window, 33, ref round, 4); } catch (Exception) { }
        }

        public void Panel(IntPtr window, Rectangle place) { lock (inPictures) { panel = window; panelPlace = place; } }
        bool OnPanel(Point p) { return panel != IntPtr.Zero && panelPlace.Contains(p); }
        public void Note() { IntPtr front = Win.GetForegroundWindow(); if (front != panel && Counts(front)) before = front; }
        public void GiveBack()
        {
            if (panel != IntPtr.Zero && Win.GetForegroundWindow() == panel && before != IntPtr.Zero) { Win.SetForegroundWindow(before); Thread.Sleep(60); }
            Interlocked.Exchange(ref lastHuman, 0);
        }
        public void Connected() { if (own != IntPtr.Zero) Win.ShowWindow(own, 6); }
        public bool Hotkey(IntPtr window) { return Win.RegisterHotKey(window, 1, 0x4003, 32); }
        Microphone open;
        public void Open(Action<byte[]> sound, Action<string> broken) { Shut(); open = new Microphone(sound, broken); }
        public void Shut() { if (open != null) open.Close(); open = null; }
        public void Mood(string mood) { if (pointer != null) pointer.Mood(mood); }

        // Presses without the mouse: nothing in this file may move the owner's mouse or press its buttons -----------

        /// The window that a click at this place is meant for. The panel is never one of them.
        IntPtr Under(Point p)
        {
            IntPtr front = Win.GetForegroundWindow(), hit = IntPtr.Zero; uint mine;
            if (front == panel) front = before;
            Win.GetWindowThreadProcessId(front, out mine);
            // From the top down: an open menu or list of the same program lies above its window.
            Win.EnumWindows(delegate(IntPtr w, IntPtr _)
            {
                uint process; Win.Rect r; Win.GetWindowThreadProcessId(w, out process);
                if (process != mine || !Win.IsWindowVisible(w) || (Win.GetWindowLong(w, -20) & 0x20) != 0 || !Win.GetWindowRect(w, out r)) return true;
                if (p.X < r.Left || p.X >= r.Right || p.Y < r.Top || p.Y >= r.Bottom) return true;
                hit = w; return false;
            }, IntPtr.Zero);
            if (hit == IntPtr.Zero) throw new InvalidOperationException("Nothing of the active program is at this place");
            while (true)
            {
                Point inside = p; Win.ScreenToClient(hit, ref inside);
                IntPtr child = Win.ChildWindowFromPointEx(hit, inside, 7);
                if (child == IntPtr.Zero || child == hit) return hit;
                hit = child;
            }
        }

        static IntPtr Pair(int low, int high) { return new IntPtr(unchecked((high << 16) | (low & 0xFFFF))); }

        static void Tell(IntPtr w, uint message, int held, Point screen)
        {
            Win.ScreenToClient(w, ref screen);
            if (!Win.PostMessageW(w, message, new IntPtr(held), Pair(screen.X, screen.Y)))
                throw new InvalidOperationException("Windows refused the click. A program run as administrator can only be operated by its owner.");
            Thread.Sleep(15);
        }

        /// The click goes to the program's window as a message.
        void Click(Point p, bool right, int count)
        {
            IntPtr w = Under(p); uint down = right ? 0x204u : 0x201u; int held = right ? 2 : 1;
            Tell(w, 0x200, 0, p);
            for (int i = 0; i < count; i++) { Tell(w, i % 2 == 1 ? down + 2 : down, held, p); Tell(w, down + 1, 0, p); }
        }

        void Drag(Point a, Point b)
        {
            IntPtr w = Under(a); Point p = a; Tell(w, 0x200, 0, a); Tell(w, 0x201, 1, a);
            try
            {
                for (int i = 1; i <= 16; i++)
                {
                    p = new Point(a.X + (b.X - a.X) * i / 16, a.Y + (b.Y - a.Y) * i / 16);
                    if (pointer != null) pointer.Jump(p);
                    hold(); Tell(w, 0x200, 1, p);
                }
            }
            finally { Tell(w, 0x202, 0, p); }
        }

        bool Known(string key, out AutomationElement e) { lock (known) return known.TryGetValue(key, out e); }

        void Scroll(Point p, string way, int amount)
        {
            bool upright = way == "up" || way == "down", back = way == "up" || way == "left";
            try
            {
                AutomationElement e = At(p);
                for (int i = 0; e != null && i < 15; i++, e = TreeWalker.ControlViewWalker.GetParent(e))
                {
                    object found; if (!e.TryGetCurrentPattern(ScrollPattern.Pattern, out found)) continue;
                    var pane = (ScrollPattern)found; if (!(upright ? pane.Current.VerticallyScrollable : pane.Current.HorizontallyScrollable)) continue;
                    ScrollAmount step = back ? ScrollAmount.LargeDecrement : ScrollAmount.LargeIncrement;
                    pane.Scroll(upright ? ScrollAmount.NoAmount : step, upright ? step : ScrollAmount.NoAmount); return;
                }
            }
            catch (Exception) { }  // not every program answers; the wheel message below remains
            IntPtr w = Under(p); int turn = way == "up" || way == "right" ? 120 : -120;
            for (int i = 0; i < amount; i++) { hold(); Win.PostMessageW(w, upright ? 0x20Au : 0x20Eu, Pair(0, turn), Pair(p.X, p.Y)); Thread.Sleep(20); }
        }

        static AutomationElement At(Point p)
        {
            AutomationElement e = AutomationElement.FromPoint(new System.Windows.Point(p.X, p.Y));
            return e == null || e.Current.ProcessId == Process.GetCurrentProcess().Id ? null : e;  // the panel may lie over it
        }

        /// Presses a control through the accessibility interface, so the owner's mouse stays where it is.
        bool Operate(string key, Point place, int count)
        {
            AutomationElement e = null; bool done = false;
            // The same control again right away: perhaps the first press was ignored, so it gets a click message instead.
            if (key.Length > 0 && (key == lastKey || !Known(key, out e))) return false;
            var press = new Thread(delegate() { try { e = e ?? At(place); done = e != null && Operate(e, count); } catch (Exception) { } });
            press.IsBackground = true; press.Start();
            // A press that opens a dialog may only return when the dialog closes.
            return !press.Join(1500) || done;
        }

        static bool Operate(AutomationElement e, int count)
        {
            ControlType kind = e.Current.ControlType; object p;
            if (!e.Current.IsEnabled) return false;
            if (kind == ControlType.Edit || kind == ControlType.Document) { e.SetFocus(); Thread.Sleep(30); return kind == ControlType.Edit && e.Current.HasKeyboardFocus; }
            bool item = kind == ControlType.ListItem || kind == ControlType.TreeItem || kind == ControlType.DataItem;
            if (kind == ControlType.MenuItem || kind == ControlType.ComboBox || kind == ControlType.TreeItem && count == 2)
                if (e.TryGetCurrentPattern(ExpandCollapsePattern.Pattern, out p))
                {
                    var list = (ExpandCollapsePattern)p; ExpandCollapseState state = list.Current.ExpandCollapseState;
                    if (state == ExpandCollapseState.Collapsed) { list.Expand(); return true; }
                    if (state == ExpandCollapseState.Expanded) { list.Collapse(); return true; }
                }
            // One click chooses an item of a list, two open it.
            if ((item && count == 1 || kind == ControlType.RadioButton || kind == ControlType.TabItem) && e.TryGetCurrentPattern(SelectionItemPattern.Pattern, out p))
            {
                ((SelectionItemPattern)p).Select();
                if (kind == ControlType.ListItem) Close(e);
                return true;
            }
            if (count == 2 && !item) return false;
            if (e.TryGetCurrentPattern(InvokePattern.Pattern, out p)) { ((InvokePattern)p).Invoke(); return true; }
            if (e.TryGetCurrentPattern(TogglePattern.Pattern, out p)) { ((TogglePattern)p).Toggle(); return true; }
            return false;
        }

        /// An open choice list closes after the choice, as it does after a click.
        static void Close(AutomationElement e)
        {
            for (int i = 0; e != null && i < 4; i++, e = TreeWalker.ControlViewWalker.GetParent(e))
            {
                object p; if (e.Current.ControlType != ControlType.ComboBox || !e.TryGetCurrentPattern(ExpandCollapsePattern.Pattern, out p)) continue;
                if (((ExpandCollapsePattern)p).Current.ExpandCollapseState == ExpandCollapseState.Expanded) ((ExpandCollapsePattern)p).Collapse();
                return;
            }
        }

        // Observation -------------------------------------------------------------

        static readonly Dictionary<ControlType, string> Roles = new Dictionary<ControlType, string> {
            {ControlType.Button,"button"},{ControlType.SplitButton,"split button"},{ControlType.CheckBox,"check box"},{ControlType.RadioButton,"radio button"},
            {ControlType.ComboBox,"combo box"},{ControlType.Edit,"entry"},{ControlType.Document,"document text"},{ControlType.Hyperlink,"link"},
            {ControlType.ListItem,"list item"},{ControlType.MenuItem,"menu item"},{ControlType.TabItem,"page tab"},{ControlType.TreeItem,"tree item"},
            {ControlType.Slider,"slider"},{ControlType.Spinner,"spin button"},{ControlType.DataItem,"table cell"},{ControlType.Text,"label"},
            {ControlType.StatusBar,"status bar"},{ControlType.HeaderItem,"button"}};

        List<object> Controls(IntPtr front)
        {
            var found = new List<object>(); var queue = new Queue<AutomationElement>(); var clock = Stopwatch.StartNew(); int seen = 0;
            uint mine; Win.GetWindowThreadProcessId(front, out mine);
            var roots = new List<IntPtr>(); Map open = null;
            // Open menus and lists are windows of their own.
            Win.EnumWindows(delegate(IntPtr w, IntPtr _)
            {
                uint process; Win.GetWindowThreadProcessId(w, out process); string kind = Class(w);
                if (w != front && w != own && process == mine && Win.IsWindowVisible(w) && (Title(w).Length == 0 || kind == "#32768" || kind.Contains("Popup")) ) roots.Add(w);
                return true;
            }, IntPtr.Zero);
            roots.Add(front);
            lock (known) if (known.Count > 6000) known.Clear();
            using (cache.Activate())
            {
                foreach (IntPtr w in roots) try { queue.Enqueue(AutomationElement.FromHandle(w)); } catch (Exception) { }
                int menus = roots.Count - 1;
                while (queue.Count > 0 && clock.ElapsedMilliseconds < 4000 && seen < 1500 && found.Count < 400)
                {
                    AutomationElementCollection children;
                    try { children = queue.Dequeue().FindAll(TreeScope.Children, Condition.TrueCondition); } catch (Exception) { continue; }
                    foreach (AutomationElement child in children)
                    {
                        seen++;
                        try
                        {
                            // The frame around an open menu can claim to be off the screen while its contents are on it.
                            if (child.Cached.IsOffscreen) { if (child.Cached.ControlType == ControlType.Window || child.Cached.ControlType == ControlType.Pane) queue.Enqueue(child); continue; }
                            Map item = Element(child);
                            if (item != null && ((List<object>)item["states"]).Contains("expanded") && item.Text("role") != "tree item") open = item;
                            if (item != null) found.Add(item);
                            ControlType kind = child.Cached.ControlType;
                            if (kind != ControlType.Button && kind != ControlType.CheckBox && kind != ControlType.Text) queue.Enqueue(child);
                        }
                        catch (ElementNotAvailableException) { }
                        catch (COMException) { }
                    }
                }
                if (open != null && menus == 0) Opened(open, found);
            }
            return found;
        }

        /// Some programs leave the contents of an open menu out of their list of controls. Asking what lies at each place around it finds them.
        void Opened(Map button, List<object> found)
        {
            var box = (List<object>)button["box"]; int left = (int)box[0] + area.X, top = (int)box[1] + area.Y, wide = (int)box[2], tall = (int)box[3];
            var have = new HashSet<string>(); foreach (Map m in found) have.Add(m.Text("key"));
            var covered = new List<Rectangle>(); var clock = Stopwatch.StartNew(); int step = Math.Max(12, area.Width / 110), side = area.Width / 5;
            for (int y = top + tall + step / 2; y < Math.Min(area.Bottom, top + tall + area.Height / 3); y += step)
                for (int x = Math.Max(area.Left, left + wide / 2 - side); x < Math.Min(area.Right, left + wide / 2 + side); x += step)
                {
                    if (clock.ElapsedMilliseconds > 1500) return;
                    var p = new Point(x, y); if (OnPanel(p) || covered.Exists(delegate(Rectangle r) { return r.Contains(p); })) continue;
                    try
                    {
                        AutomationElement e = AutomationElement.FromPoint(new System.Windows.Point(x, y)); if (e == null) continue;
                        System.Windows.Rect r = e.Cached.BoundingRectangle; if (r.IsEmpty) continue;
                        if (r.Width < side) covered.Add(new Rectangle((int)r.X, (int)r.Y, (int)r.Width, (int)r.Height));
                        Map item = Element(e); if (item == null || !have.Add(item.Text("key"))) continue;
                        ((List<object>)item["states"]).Add("in the open menu"); found.Add(item);
                    }
                    catch (Exception) { }
                }
        }

        static object Have(AutomationElement e, AutomationProperty p) { object v = e.GetCachedPropertyValue(p, true); return v == AutomationElement.NotSupported ? null : v; }

        Map Element(AutomationElement e)
        {
            string role; var info = e.Cached;
            if (!Roles.TryGetValue(info.ControlType, out role)) return null;
            System.Windows.Rect r = info.BoundingRectangle;
            if (r.IsEmpty || r.Width < 3 || r.Height < 3) return null;
            string name = info.Name ?? "", value = ""; if (name.Length == 0) name = info.HelpText ?? "";
            bool edit = role == "entry" || role == "document text" || role == "spin button";
            if (info.IsPassword) { role = "password text"; value = "(hidden)"; }
            else
            {
                object v = Have(e, ValuePattern.ValueProperty) ?? Have(e, RangeValuePattern.ValueProperty);
                if (v != null) value = Convert.ToString(v, System.Globalization.CultureInfo.InvariantCulture);
                if (value.Length > 400) value = value.Substring(0, 400);
                if (value == name) value = "";
            }
            if (name.Length == 0 && value.Length == 0 && !edit && role != "combo box" && role != "check box") return null;
            var states = new List<object>();
            object toggle = Have(e, TogglePattern.ToggleStateProperty), chosen = Have(e, SelectionItemPattern.IsSelectedProperty), open = Have(e, ExpandCollapsePattern.ExpandCollapseStateProperty);
            if (toggle != null && (ToggleState)toggle == ToggleState.On) states.Add("checked");
            if (chosen != null && (bool)chosen) states.Add(role == "radio button" ? "checked" : "selected");
            if (info.HasKeyboardFocus) states.Add("focused");
            if (open != null && (ExpandCollapseState)open == ExpandCollapseState.Expanded) states.Add("expanded");
            if (!info.IsEnabled) states.Add("disabled");
            string key = string.Join(".", Array.ConvertAll(e.GetRuntimeId(), Convert.ToString));
            lock (known) known[key] = e;
            return new Map().With("key", key).With("role", role).With("name", name.Length > 300 ? name.Substring(0, 300) : name).With("value", value).With("states", states)
                .With("box", new List<object> { (int)r.X - area.X, (int)r.Y - area.Y, (int)r.Width, (int)r.Height })
                .With("single", role == "entry" && r.Height < 60);
        }

        Bitmap Picture()
        {
            var image = new Bitmap(area.Width, area.Height, PixelFormat.Format24bppRgb);
            using (Graphics g = Graphics.FromImage(image)) g.CopyFromScreen(area.X, area.Y, 0, 0, area.Size);
            return image;
        }

        Map Observe()
        {
            Map result = Windows(); IntPtr front = new IntPtr(Convert.ToInt64(result["active"]));
            area = front == IntPtr.Zero ? Screen.PrimaryScreen.Bounds : Screen.FromHandle(front).Bounds;
            // A program that hangs must not make Sky hang with it.
            result["elements"] = new List<object>(); result["stuck"] = false;
            if (front != IntPtr.Zero)
            {
                List<object> found = null; var walk = new Thread(delegate() { try { Sharp(); found = Controls(front); } catch (Exception) { found = new List<object>(); } });
                walk.IsBackground = true; walk.Start();
                if (!Win.IsHungAppWindow(front) && walk.Join(7000)) result["elements"] = found; else result["stuck"] = true;
            }
            IntPtr[] hide; lock (inPictures) hide = inPictures.FindAll(Win.IsWindowVisible).ToArray();
            foreach (IntPtr w in hide) Win.ShowWindow(w, 0);
            if (hide.Length > 0) Thread.Sleep(40);
            Bitmap picture; try { picture = Picture(); } finally { foreach (IntPtr w in hide) Win.ShowWindow(w, 4); }
            using (Bitmap image = picture) using (var data = new MemoryStream())
            {
                image.Save(data, ImageFormat.Png);
                result["image"] = Convert.ToBase64String(data.ToArray());
            }
            return result;
        }

        byte[] Small()
        {
            using (Bitmap full = Picture()) using (var small = new Bitmap(64, 40, PixelFormat.Format24bppRgb))
            {
                using (Graphics g = Graphics.FromImage(small)) { g.InterpolationMode = System.Drawing.Drawing2D.InterpolationMode.HighQualityBilinear; g.DrawImage(full, 0, 0, 64, 40); }
                BitmapData bits = small.LockBits(new Rectangle(0, 0, 64, 40), ImageLockMode.ReadOnly, PixelFormat.Format24bppRgb);
                var data = new byte[bits.Stride * 40]; Marshal.Copy(bits.Scan0, data, 0, data.Length); small.UnlockBits(bits);
                return data;
            }
        }

        void Settle(double minimum, double maximum)
        {
            Thread.Sleep((int)(minimum * 1000)); byte[] last = Small(); var clock = Stopwatch.StartNew();
            while (clock.Elapsed.TotalSeconds < maximum)
            {
                Thread.Sleep(120); byte[] now = Small(); int changed = 0;
                for (int i = 0; i < now.Length; i++) if (Math.Abs(now[i] - last[i]) > 12) changed++;
                if (changed < now.Length * 0.002) return;
                last = now;
            }
        }

        Map Current(string key, string name)
        {
            AutomationElement e; var gone = new Map().With("place", null);
            if (!Known(key, out e)) return gone;
            try
            {
                var now = e.Current; System.Windows.Rect r = now.BoundingRectangle;
                string called = string.Join(" ", ((now.Name ?? "").Length == 0 ? now.HelpText ?? "" : now.Name).Split((char[])null, StringSplitOptions.RemoveEmptyEntries));
                if (called.Length > 300) called = called.Substring(0, 300);
                if (now.IsOffscreen || r.IsEmpty || called.Trim() != name.Trim()) return gone;
                return new Map().With("place", new List<object> { (int)(r.X + r.Width / 2) - area.X, (int)(r.Y + r.Height / 2) - area.Y });
            }
            catch (ElementNotAvailableException) { return gone; }
        }

        // Keyboard -----------------------------------------------------------------

        static void Send(params Win.Input[] inputs)
        {
            if (Win.SendInput((uint)inputs.Length, inputs, Marshal.SizeOf(typeof(Win.Input))) != inputs.Length)
                throw new InvalidOperationException("Windows refused the input. A program run as administrator can only be operated by its owner.");
        }

        static void Press(ushort code, bool down, bool letter = false)
        {
            var i = new Win.Input { Type = 1 };
            bool far = !letter && (code >= 33 && code <= 46 || code == 91);
            i.Data.Key = letter ? new Win.Key { Scan = code, Flags = 4u | (down ? 0u : 2u) } : new Win.Key { Code = code, Flags = (far ? 1u : 0u) | (down ? 0u : 2u) };
            Send(i);
        }

        Point Spot(Map q, string x, string y) { return new Point(area.X + q.Int(x), area.Y + q.Int(y)); }
        void Show(Point p) { if (pointer != null) pointer.Glide(p); hold(); }

        static void Chord(string keys)
        {
            var codes = new List<ushort>();
            foreach (string part in keys.Split('+'))
            {
                ushort code;
                if (!Keys.TryGetValue(part, out code))
                {
                    int number;
                    if (part.Length == 1 && char.IsLetterOrDigit(part[0]) && part[0] < 128) code = char.ToUpperInvariant(part[0]);
                    else if (part.Length > 1 && (part[0] == 'F' || part[0] == 'f') && int.TryParse(part.Substring(1), out number) && number <= 24) code = (ushort)(111 + number);
                    else throw new ArgumentException("Unknown key " + part);
                }
                codes.Add(code);
            }
            foreach (ushort code in codes) Press(code, true);
            Thread.Sleep(30); codes.Reverse();
            foreach (ushort code in codes) Press(code, false);
        }

        void Type(string text)
        {
            foreach (char c in text)
            {
                hold();
                if (c == '\r') continue;
                if (c == '\n' || c == '\t') { ushort key = (ushort)(c == '\n' ? 13 : 9); Press(key, true); Press(key, false); }
                else { Press(c, true, true); Press(c, false, true); }
                Thread.Sleep(6);
            }
        }

        void Open(string name, string key, string file)
        {
            // Only a program from the list made here is started by its path.
            bool direct = apps.Exists(delegate(Map m) { return m.Text("key") == key; }) && (key.StartsWith("steam://rungameid/") || (key.IndexOf(":\\") == 1 && key.EndsWith(".exe", StringComparison.OrdinalIgnoreCase)));
            if (file.Length == 0 && direct) { Process.Start(new ProcessStartInfo(key) { UseShellExecute = true }); return; }
            if (file.Length == 0) { Process.Start("explorer.exe", "shell:AppsFolder\\" + key); return; }
            string path = shared.Inside(file);
            // Windows would run a program or script on opening it, so only documents are opened by name.
            string kind = Path.GetExtension(path).ToLowerInvariant();
            if (Array.IndexOf(new[] { ".txt", ".csv", ".md", ".pdf", ".odt", ".ods", ".odp", ".docx", ".xlsx", ".pptx", ".rtf", ".png", ".jpg", ".jpeg", ".gif", ".bmp",
                ".svg", ".blend", ".html", ".json", ".xml", ".wav", ".mp3", ".mp4" }, kind) < 0) throw new ArgumentException("Files of type " + kind + " are not opened");
            if (direct && !key.StartsWith("steam:")) { Process.Start(new ProcessStartInfo(key, "\"" + path + "\"") { UseShellExecute = true }); return; }
            foreach (Environment.SpecialFolder start in new[] { Environment.SpecialFolder.CommonPrograms, Environment.SpecialFolder.Programs })
                foreach (string link in Links(Environment.GetFolderPath(start)))
                    if (string.Equals(Path.GetFileNameWithoutExtension(link), name, StringComparison.OrdinalIgnoreCase))
                    { Process.Start(new ProcessStartInfo(link, "\"" + path + "\"") { UseShellExecute = true }); return; }
            Process.Start(new ProcessStartInfo(path) { UseShellExecute = true });
        }

        static IEnumerable<string> Links(string folder)
        {
            try { return Directory.GetFiles(folder, "*.lnk", SearchOption.AllDirectories); } catch (Exception) { return new string[0]; }
        }

        public Map Do(string op, Map q)
        {
            Sharp(); Point a, b;
            if (op == "type" || op == "keys" || op == "click" || op == "drag" || op == "scroll")
                if (panel != IntPtr.Zero && Win.GetForegroundWindow() == panel) GiveBack();
            if (op != "click" && op != "settle" && op != "observe" && op != "current" && op != "windows" && op != "idle") lastKey = "";
            switch (op)
            {
                case "apps": return new Map().With("apps", apps);
                case "windows": return Windows();
                case "observe": return Observe();
                case "idle": return new Map().With("seconds", Idle());
                case "settle": Settle(q.Number("minimum"), q.Number("maximum")); break;
                case "current": return Current(q.Text("key"), q.Text("name"));
                case "click":
                    a = Spot(q, "x", "y"); Show(a); bool right = q.Int("button") == 3; string key = q.Text("key");
                    if (!right && q.Int("count") < 3 && Operate(key, a, q.Int("count"))) lastKey = key;
                    else { lastKey = ""; Click(a, right, q.Int("count")); }
                    if (pointer != null) pointer.Press();
                    break;
                case "drag": a = Spot(q, "x1", "y1"); b = Spot(q, "x2", "y2"); Show(a); Drag(a, b); break;
                case "scroll": a = Spot(q, "x", "y"); Show(a); Scroll(a, q.Text("direction"), q.Int("amount")); break;
                case "type": Type(q.Text("text")); break;
                case "keys": Chord(q.Text("keys")); break;
                case "open": Open(q.Text("name"), q.Text("key"), q.Text("file")); break;
                case "google":
                    // Only ever this one address: the other computer cannot open pages of its own choice.
                    string words = q.Text("text").Trim(); if (words.Length == 0 || words.Length > 300) throw new ArgumentException("Nothing to search for");
                    Process.Start(new ProcessStartInfo("https://www.google.com/search?q=" + Uri.EscapeDataString(words)) { UseShellExecute = true }); break;
                case "focus":
                    string wanted = q.Text("title").Trim().ToLowerInvariant(); IntPtr hit = IntPtr.Zero;
                    Win.EnumWindows(delegate(IntPtr w, IntPtr _) { if (hit == IntPtr.Zero && Counts(w) && w.ToInt64() == (long)q.Number("id")) hit = w; if (hit == IntPtr.Zero && Counts(w) && q.Number("id") == 0 && wanted.Length > 0 && Title(w).ToLowerInvariant().Contains(wanted)) hit = w; return true; }, IntPtr.Zero);
                    if (hit == IntPtr.Zero) return new Map().With("title", null);
                    Front(hit); Thread.Sleep(300); return new Map().With("title", Title(hit));
                default: throw new ArgumentException("Unknown request " + op);
            }
            return new Map();
        }

        // Voice in the text window (sky.ps1 -Text): the microphone is open only between the two calls, and the recording is deleted at once.

        public static void Record()
        {
            Mci("open new type waveaudio alias sky"); Mci("set sky time format ms bitspersample 16 channels 1 samplespersec 16000 bytespersec 32000 alignment 2"); Mci("record sky");
        }

        public static string Recorded()
        {
            string path = Path.Combine(Path.GetTempPath(), "sky-" + Guid.NewGuid().ToString("N") + ".wav");
            try { Mci("stop sky"); Mci("save sky \"" + path + "\""); Mci("close sky"); return Convert.ToBase64String(File.ReadAllBytes(path)); }
            finally { File.Delete(path); }
        }

        static void Mci(string command)
        {
            int error = Win.mciSendStringW(command, null, 0, IntPtr.Zero);
            if (error != 0) { Win.mciSendStringW("close sky", null, 0, IntPtr.Zero); throw new InvalidOperationException("The microphone could not be used (error " + error + ")"); }
        }
    }

    /// The open microphone: gives 16 kHz mono sound every 50 ms and keeps none of it.
    class Microphone
    {
        const int Count = 8, Bytes = 1600; readonly AutoResetEvent signal = new AutoResetEvent(false);
        readonly Action<byte[]> sound; readonly Action<string> broken; readonly Thread thread; volatile bool closing;

        public Microphone(Action<byte[]> sound, Action<string> broken)
        {
            this.sound = sound; this.broken = broken; thread = new Thread(Run); thread.IsBackground = true; thread.Priority = ThreadPriority.AboveNormal; thread.Start();
        }

        public void Close() { closing = true; signal.Set(); thread.Join(2000); }

        static void Good(int error) { if (error != 0) throw new InvalidOperationException(error == 2 || error == 6 ? "No microphone was found" : "The microphone could not be used (error " + error + ")"); }

        void Run()
        {
            IntPtr wave = IntPtr.Zero; int size = Marshal.SizeOf(typeof(Win.WaveHeader)); var headers = new List<IntPtr>(); string problem = null;
            try
            {
                var format = new Win.WaveFormat { Tag = 1, Channels = 1, Rate = 16000, BytesPerSecond = 32000, Block = 2, Bits = 16 };
                Good(Win.waveInOpen(out wave, new IntPtr(-1), ref format, signal.SafeWaitHandle.DangerousGetHandle(), IntPtr.Zero, 0x50000));
                for (int i = 0; i < Count; i++)
                {
                    IntPtr header = Marshal.AllocHGlobal(size + Bytes);
                    Marshal.StructureToPtr(new Win.WaveHeader { Data = IntPtr.Add(header, size), Length = Bytes }, header, false); headers.Add(header);
                    Good(Win.waveInPrepareHeader(wave, header, size)); Good(Win.waveInAddBuffer(wave, header, size));
                }
                Good(Win.waveInStart(wave));
                int next = 0; long last = Environment.TickCount;
                while (!closing)
                {
                    signal.WaitOne(500);
                    while (!closing)
                    {
                        var header = (Win.WaveHeader)Marshal.PtrToStructure(headers[next], typeof(Win.WaveHeader));
                        if ((header.Flags & 1) == 0) break;  // still being filled
                        var part = new byte[header.Recorded]; Marshal.Copy(header.Data, part, 0, part.Length);
                        Good(Win.waveInAddBuffer(wave, headers[next], size)); next = (next + 1) % Count; last = Environment.TickCount;
                        sound(part);
                    }
                    if (Environment.TickCount - last > 4000) throw new InvalidOperationException("The microphone stopped sending sound");
                }
            }
            catch (Exception error) { problem = error.Message; }
            finally
            {
                if (wave != IntPtr.Zero)
                {
                    Win.waveInReset(wave);
                    foreach (IntPtr header in headers) Win.waveInUnprepareHeader(wave, header, size);
                    Win.waveInClose(wave);
                }
                foreach (IntPtr header in headers) Marshal.FreeHGlobal(header);
            }
            if (problem != null && !closing) broken(problem);
        }
    }

    /// Programs that are installed but not in the Start menu: from Steam, or only unpacked and started once.
    public static class Elsewhere
    {
        static readonly System.Text.RegularExpressions.Regex Junk = new System.Text.RegularExpressions.Regex(
            @"setup|install|unins|updat|redist|runtime|driver|helper|crash|service|sdk|host\b", System.Text.RegularExpressions.RegexOptions.IgnoreCase);

        static string Value(Microsoft.Win32.RegistryKey key, string name) { return (key.GetValue(name) as string ?? "").Trim(); }

        static string Plain(string text) { var s = new StringBuilder(); foreach (char c in text.ToLowerInvariant()) if (char.IsLetterOrDigit(c)) s.Append(c); return s.ToString(); }

        static string Program(string icon, string folder, string name)
        {
            icon = icon.Trim('"'); int comma = icon.LastIndexOf(','); if (comma > 3) icon = icon.Substring(0, comma).Trim('"');
            if (icon.EndsWith(".exe", StringComparison.OrdinalIgnoreCase) && !Junk.IsMatch(Path.GetFileName(icon)) && File.Exists(icon)) return icon;
            folder = folder.Trim('"');
            if (folder.Length > 3 && Directory.Exists(folder))
                foreach (string file in Directory.GetFiles(folder, "*.exe"))
                    if (Plain(name).StartsWith(Plain(Path.GetFileNameWithoutExtension(file)))) return file;
            return "";
        }

        /// One "name TAB path or steam address" per line, without the names already known.
        public static string List(string known)
        {
            var names = new HashSet<string>(StringComparer.OrdinalIgnoreCase); var found = new List<string>();
            foreach (string line in known.Split('\n')) names.Add(line.Split('\t')[0].Trim());
            Action<string, string> add = delegate(string name, string key)
            {
                if (name.Length > 1 && name.Length < 80 && key.Length > 0 && !Junk.IsMatch(name) && names.Add(name)) found.Add(name + "\t" + key);
            };
            foreach (var root in new[] { Microsoft.Win32.Registry.LocalMachine, Microsoft.Win32.Registry.CurrentUser })
                foreach (string place in new[] { @"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall", @"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall" })
                    try
                    {
                        using (var all = root.OpenSubKey(place)) if (all != null) foreach (string id in all.GetSubKeyNames())
                            try
                            {
                                using (var one = all.OpenSubKey(id))
                                {
                                    string name = Value(one, "DisplayName").Replace('\t', ' '), key = Program(Value(one, "DisplayIcon"), Value(one, "InstallLocation"), name); int number;
                                    if (key.Length == 0 && id.StartsWith("Steam App ", StringComparison.OrdinalIgnoreCase) && int.TryParse(id.Substring(10), out number)) key = "steam://rungameid/" + number;
                                    add(name, key);
                                }
                            }
                            catch (Exception) { }  // one unreadable entry must not hide the others
                    }
                    catch (Exception) { }
            // Windows remembers the name of every program its owner has started, also of one that was only unpacked.
            try
            {
                using (var all = Microsoft.Win32.Registry.CurrentUser.OpenSubKey(@"Software\Classes\Local Settings\Software\Microsoft\Windows\Shell\MuiCache"))
                    if (all != null) foreach (string value in all.GetValueNames())
                    {
                        const string end = ".FriendlyAppName"; if (!value.EndsWith(end, StringComparison.OrdinalIgnoreCase)) continue;
                        string path = value.Substring(0, value.Length - end.Length), windows = Environment.GetFolderPath(Environment.SpecialFolder.Windows);
                        if (!path.EndsWith(".exe", StringComparison.OrdinalIgnoreCase) || Junk.IsMatch(Path.GetFileName(path)) || !File.Exists(path)) continue;
                        if (windows.Length > 0 && path.StartsWith(windows, StringComparison.OrdinalIgnoreCase)) continue;
                        add(Value(all, value).Replace('\t', ' '), path);
                    }
            }
            catch (Exception) { }
            return string.Join("\n", found.ToArray());
        }
    }
}
