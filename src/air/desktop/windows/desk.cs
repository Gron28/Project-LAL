// The windows on the screen: which ones there are, which one the work happens in, whose they are, and what must be left alone.
using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;

namespace Air
{
    class Window
    {
        public IntPtr Handle;
        public string Title, App;
        public Rectangle Box;           // as it is seen, without the invisible border
        public bool Own, Private, Minimised, Topmost, Covered;
    }

    /// Whatever has a place of its own on the screen, also what its owner would not call a window. See core/kinds.py.
    class Pane
    {
        public IntPtr Handle, Owner;
        public string Title = "", App = "", Kind = "window";
        public Rectangle Box;               // empty while it is minimised
        public bool Private, Higher, Away, Unseen;
        public bool Solid = true;           // nothing behind it shows through
        public bool Square;                 // its corners are not round
        public bool Tells;                  // the system shows parts of other windows in it: a preview, a notification, the switcher
        public bool Secret;                 // one of ours that wishes to stay out of pictures

        public Answer Told(IntPtr front)
        {
            return new Answer { { "id", Handle.ToInt64().ToString() }, { "title", Private ? "private" : Title }, { "app", Private ? "" : App },
                { "box", Desk.Numbers(Box) }, { "front", Handle == front }, { "own", Kind == "terminal" }, { "kind", Kind }, { "private", Private },
                { "higher", Higher }, { "away", Away }, { "owner", Owner == IntPtr.Zero ? "" : Owner.ToInt64().ToString() }, { "unseen", Unseen } };
        }
    }

    static class Desk
    {
        static IntPtr own, last;        // our terminal; the window of another program that had the keyboard last
        static IntPtr before;           // the one that had it before that, until `gone`
        static int gone;
        static string[] avoid = new string[0];
        static readonly uint me = (uint)Process.GetCurrentProcess().Id;
        static readonly int level = Level(me);
        static readonly ConcurrentDictionary<uint, string> programs = new ConcurrentDictionary<uint, string>(),
            about = new ConcurrentDictionary<uint, string>();
        static readonly ConcurrentDictionary<uint, bool> higher = new ConcurrentDictionary<uint, bool>();

        public static IntPtr Root(IntPtr window) { return Win.GetAncestor(window, 2); }
        static IntPtr Owner(IntPtr window) { return Win.GetWindow(window, 4); }
        public static bool IsOwn(IntPtr window) { return own != IntPtr.Zero && Root(window) == own; }
        public static bool IsOurs(IntPtr window) { return Win.Process(window) == me; }
        public static bool IsBar(IntPtr window)
        {
            string kind = Win.Class(window);
            return kind == "Shell_TrayWnd" || kind == "Shell_SecondaryTrayWnd" || kind == "TopLevelWindowForOverflowXamlIsland" || IsDesktop(kind);
        }
        public static bool IsDesktop(string kind) { return kind == "Progman" || kind == "WorkerW"; }

        // Our own terminal ------------------------------------------------------------------------------------------------------

        public static Answer Mine(Map q)
        {
            own = Root(Win.GetForegroundWindow());
            return new Answer { { "window", own.ToInt64().ToString() } };
        }

        /// A first guess, before the owner has typed anything: the highest window of the program that started us, or of one that started that.
        public static void Terminal(uint program, IntPtr known)
        {
            if (known != IntPtr.Zero) own = known;
            var parents = new Dictionary<uint, uint>();
            IntPtr all = Win.CreateToolhelp32Snapshot(2, 0);
            var one = new Win.ProcessEntry { Size = Marshal.SizeOf(typeof(Win.ProcessEntry)) };
            for (bool more = Win.Process32FirstW(all, ref one); more; more = Win.Process32NextW(all, ref one)) parents[one.Id] = one.Parent;
            Win.CloseHandle(all);
            var family = new HashSet<uint>();
            while (program != 0 && Named(program) != "explorer" && family.Add(program) && parents.TryGetValue(program, out program)) { }
            Window mine = Every().Find(w => family.Contains(Win.Process(w.Handle)));
            if (own == IntPtr.Zero && mine != null) own = mine.Handle;
        }

        /// Then Windows shows a screen of its own, which no program may see or touch.
        public static bool IsLocked()
        {
            IntPtr shown = Win.OpenInputDesktop(0, false, 1);
            if (shown != IntPtr.Zero) Win.CloseDesktop(shown);
            return shown == IntPtr.Zero;
        }

        public static Refused Locked()
        {
            return new Refused("blocked", "The screen is locked, or Windows is asking something that only you can answer.");
        }

        // Windows ---------------------------------------------------------------------------------------------------------------

        /// The title of a window, or nothing for one that is only a part of another. The menus and floating toolbars of newer programs have a title
        /// that nobody ever sees, and it is always the same.
        public static string Called(IntPtr window)
        {
            string title = Clean(Win.Title(window));
            return title == "PopupHost" ? "" : title;
        }

        /// The window that has the keyboard. For a menu or a message without a title it is the window that they belong to.
        static IntPtr Now()
        {
            IntPtr now = Root(Win.GetForegroundWindow()), main = Win.GetAncestor(now, 3);
            return Called(now) == "" && main != IntPtr.Zero && Shown(main) && Called(main) != "" ? main : now;
        }

        /// Every window that its owner would call one, the highest first.
        public static List<Window> Every()
        {
            var found = new List<Window>();
            IntPtr now = Now();
            foreach (IntPtr w in Top())
            {
                string title = Called(w), kind = Win.Class(w);
                bool desktop = IsDesktop(kind);     // the desktop itself is a window only while nothing else is in front
                if (w != now && (desktop || title == "" || (Win.GetWindowLong(w, -20) & 0x80) != 0) || IsBar(w) && !desktop) continue;
                var one = new Window { Handle = w, Title = desktop ? "Desktop" : title, App = Named(Program(w)), Own = w == own,
                    Minimised = Win.IsIconic(w), Topmost = (Win.GetWindowLong(w, -20) & 8) != 0 };
                one.Private = IsPrivate(w);
                one.Box = one.Minimised ? Rectangle.Empty : Frame(w);
                one.Covered = !one.Minimised && IsCovered(one.Box, found.Where(above => !above.Own && !above.Minimised));
                found.Add(one);
            }
            return found;
        }

        /// All that is shown, the highest first.
        static List<IntPtr> Top()
        {
            var all = new List<IntPtr>();
            Win.EnumWindows(delegate(IntPtr w, IntPtr _) { if (Shown(w)) all.Add(w); return true; }, IntPtr.Zero);
            return all;
        }

        /// How many windows of any kind there are, to notice that one was opened.
        public static int Count() { return Top().Count; }

        /// Visible for Windows, neither suspended nor on another virtual desktop, and not one of our own drawings.
        static bool Shown(IntPtr window)
        {
            int cloaked;
            return Win.IsWindowVisible(window) && !IsOurs(window) && (Win.DwmGetWindowAttribute(window, 14, out cloaked, 4) != 0 || cloaked == 0);
        }

        static bool IsCovered(Rectangle box, IEnumerable<Window> above)
        {
            using (var rest = new Region(box)) using (Graphics any = Graphics.FromHwnd(IntPtr.Zero))
            {
                foreach (Window w in above) rest.Exclude(w.Box);
                return rest.IsEmpty(any);
            }
        }

        /// The one the work happens in: the window that has the keyboard, or behind our own terminal the highest one. A window that always
        /// stays on top, such as a clock, only counts there when it was used last.
        public static Window Front(List<Window> all)
        {
            IntPtr now = Now();
            List<Window> open = all.FindAll(w => !w.Own && !w.Minimised);
            return open.Find(w => w.Handle == now) ?? open.Find(w => !w.Topmost || w.Handle == last) ?? open.FirstOrDefault();
        }

        /// Called whenever another window gets the keyboard.
        public static void Came(IntPtr window)
        {
            window = Root(window);
            if (window == own || IsOurs(window) || IsBar(window)) return;
            if (window != last) { before = last; gone = Environment.TickCount; }
            last = window;
        }

        // For work behind the owner's windows --------------------------------------------------------------------------------------

        /// Seconds since the owner may have used this window with the keyboard. Large when nobody knows.
        public static double Left(IntPtr window)
        {
            return last != IntPtr.Zero && Belongs(last, window) ? Air.Owner.Acted()
                : before != IntPtr.Zero && Belongs(before, window) ? unchecked(Environment.TickCount - gone) / 1000.0 : 1000;
        }

        /// A window with all that it has opened, the highest first: its dialogs, menus and lists. Unlike Popups() it is for one that lies behind
        /// others, so something without a title only counts when it says whose it is, or when its program has no other window.
        public static List<Pane> Parts(IntPtr window)
        {
            uint process, thread = Win.GetWindowThreadProcessId(window, out process);
            List<IntPtr> all = Top();
            bool alone = !all.Exists(w => w != window && Win.GetWindowThreadProcessId(w, IntPtr.Zero) == thread && Called(w) != ""
                && !Owners(w).Contains(window));
            return all.Where(delegate(IntPtr w)
            {
                string kind = Win.Class(w);
                if (w == window) return true;
                if (kind == "tooltips_class32" || kind == "SysShadow" || Win.IsIconic(w)) return false;
                if (Owners(w).Contains(window)) return true;
                if (Win.GetWindowThreadProcessId(w, IntPtr.Zero) != thread || Called(w) != "" || Owner(w) != IntPtr.Zero) return false;
                IntPtr whose = Root(Win.Menu(window));
                return alone || kind == "#32768" && (whose == window || Owners(whose).Contains(window));
            }).Select(w => Told(w, window)).Where(p => p != null && (p.Handle == window || p.Box.Width > 7 && p.Box.Height > 7)).ToList();
        }

        /// The windows that lie above this one and cover some of it, the highest first.
        public static List<IntPtr> Over(IntPtr window)
        {
            Rectangle box = Frame(window);
            return Top().TakeWhile(w => w != window).Where(w => !Owners(w).Contains(window) && !Win.IsIconic(w) && Frame(w).IntersectsWith(box)).ToList();
        }

        /// Whether the first of two windows lies above the second.
        public static bool Order(IntPtr one, IntPtr other)
        {
            foreach (IntPtr w in Top()) if (w == one) return one != other; else if (w == other) return false;
            return false;
        }

        /// Puts a window back below what it has lain under, when its program has raised it. The keyboard stays where it is.
        public static bool Lower(IntPtr window, List<IntPtr> above)
        {
            IntPtr lowest = above.FindLast(w => Win.IsWindow(w) && Win.IsWindowVisible(w));
            if (lowest == IntPtr.Zero || !Order(window, lowest)) return false;
            return Win.SetWindowPos(window, lowest, 0, 0, 0, 0, 0x4013);       // no size, no move, no activation, without waiting for its program
        }

        /// What a window has opened above itself: menus and lists, which have no title, and its own dialogs and tool windows.
        public static List<IntPtr> Popups(Window front, List<Window> all)
        {
            uint process, thread = Win.GetWindowThreadProcessId(front.Handle, out process), program = Program(front.Handle);
            return Top().TakeWhile(w => w != front.Handle).Where(delegate(IntPtr w)
            {
                uint its, line = Win.GetWindowThreadProcessId(w, out its);
                string kind = Win.Class(w);
                if (line != thread && (its != program || program == process) || kind == "tooltips_class32" || kind == "SysShadow" || IsBar(w)
                    || Win.IsIconic(w))
                    return false;
                Rectangle box = Frame(w);
                return box.Width > 7 && box.Height > 7 && (Called(w) == "" || Owners(w).Contains(front.Handle)) && !IsPrivate(w);
            }).ToList();
        }

        static IEnumerable<IntPtr> Owners(IntPtr window) { for (IntPtr o = Owner(window); o != IntPtr.Zero; o = Owner(o)) yield return o; }

        /// The windows that a dialog in front belongs to, when they can still be used beside it.
        public static List<Window> Behind(Window front, List<Window> all)
        {
            return Owners(front.Handle).Select(o => all.Find(w => w.Handle == o))
                .Where(w => w != null && !w.Minimised && !w.Private && !w.Own && Win.IsWindowEnabled(w.Handle)).ToList();
        }

        /// The places where something of another program, or our own terminal, lies above this window. All there is when the window is gone.
        public static List<Rectangle> Above(IntPtr window, List<IntPtr> popups, Rectangle area)
        {
            return Top().TakeWhile(w => w != window).Where(w => !popups.Contains(w)).Select(Frame).Where(box => box.IntersectsWith(area)).ToList();
        }

        /// Whether what is in front now is this window or something that it has opened.
        public static bool Belongs(IntPtr now, IntPtr window)
        {
            now = Root(now);
            if (now == window) return true;
            if (now == IntPtr.Zero || IsBar(now)) return false;
            return Win.GetAncestor(now, 3) == Win.GetAncestor(window, 3)
                || Program(now) == Program(window) && (Called(now) == "" || Owner(now) != IntPtr.Zero);
        }

        public static bool Answers(IntPtr window, uint most)
        {
            IntPtr answer;
            return !Win.IsHungAppWindow(Content(window))
                && Win.SendMessageTimeoutW(Content(window), 0, IntPtr.Zero, IntPtr.Zero, 2, most, out answer) != IntPtr.Zero;
        }

        public static Rectangle Frame(IntPtr window)
        {
            Rect box;
            if (Win.DwmGetWindowAttribute(window, 9, out box, 16) != 0) Win.GetWindowRect(window, out box);
            return box.Box;
        }

        // Everything on the screen, for the bare eyes and hands --------------------------------------------------------------------

        /// The window that a press at this place goes to, as if none of ours lay there. The picture, the question about a place and the hand all ask
        /// here, or one of them would judge a window and another press the next.
        public static IntPtr At(Point at)
        {
            IntPtr there = Root(Win.WindowFromPoint(at));
            if (there == IntPtr.Zero || !IsOurs(there)) return there;
            var below = new List<IntPtr>();
            bool passed = false;
            Win.EnumWindows(delegate(IntPtr w, IntPtr _) { if (passed) below.Add(w); passed |= w == there; return true; }, IntPtr.Zero);
            return below.Find(w => Shown(w) && Takes(w, at));
        }
        public static IntPtr At(int x, int y) { return At(new Point(x, y)); }

        /// Whether a window has something at a place that takes a press there. Where it is cut out or lets presses through, it has not.
        static bool Takes(IntPtr window, Point at)
        {
            if (Win.IsIconic(window) || (Win.GetWindowLong(window, -20) & 0x80020) == 0x80020 || !Frame(window).Contains(at)) return false;
            Rect whole;
            Win.GetWindowRect(window, out whole);
            IntPtr shape = Win.CreateRectRgn(0, 0, 0, 0);
            try { return Win.GetWindowRgn(window, shape) == 0 || Win.PtInRegion(shape, at.X - whole.Left, at.Y - whole.Top); }
            finally { Win.DeleteObject(shape); }
        }

        /// The window that has the keyboard, a menu included; the desktop while there is no other.
        public static IntPtr Keyboard()
        {
            IntPtr now = Root(Win.GetForegroundWindow());
            return now != IntPtr.Zero ? now : Top().Find(w => IsDesktop(Win.Class(w)));
        }

        /// Whether there is anything at all that must be left alone. After the last window with passwords has gone, its picture still fades.
        public static bool IsCareful { get { return avoid.Length > 0 || keeps && unchecked(Environment.TickCount - kept) < 2000; } }

        /// Everything that lies on the screen, the highest first, and what is put away.
        public static List<Pane> Panes()
        {
            var found = new List<Pane>();
            IntPtr now = Keyboard();
            var all = new List<IntPtr>();
            Win.EnumWindows(delegate(IntPtr w, IntPtr _) { if (Win.IsWindowVisible(w)) all.Add(w); return true; }, IntPtr.Zero);
            foreach (IntPtr w in all)
            {
                Pane one = Told(w, now);
                if (one != null) found.Add(one);
            }
            return found;
        }

        /// The places of all windows that are shown. As cheap as it can be, because it is asked while the screen is watched.
        public static Dictionary<IntPtr, Rectangle> Places()
        {
            return Top().Where(w => !Win.IsIconic(w) && (Win.GetWindowLong(w, -20) & 0x80020) != 0x80020).Select(w => Tuple.Create(w, Frame(w)))
                .Where(p => p.Item2.Width > 3 && p.Item2.Height > 3).ToDictionary(p => p.Item1, p => p.Item2);
        }

        /// Our own windows that are shown now.
        public static List<Pane> Ours()
        {
            var all = new List<IntPtr>();
            Win.EnumWindows(delegate(IntPtr w, IntPtr _) { if (IsOurs(w) && Win.IsWindowVisible(w)) all.Add(w); return true; }, IntPtr.Zero);
            return all.Select(w => Told(w, IntPtr.Zero)).Where(p => p != null).ToList();
        }

        /// One window as it is now, or null when it is nothing that anybody sees.
        public static Pane Told(IntPtr w, IntPtr front)
        {
            string kind = Win.Class(w), title = Called(w);
            int look = Win.GetWindowLong(w, -20), cloaked;
            // Windows itself puts small windows into our process, for the keyboard. They show nothing, and are no windows of ours.
            if (IsOurs(w) && !kind.StartsWith("WindowsForms") && kind != "#32768") return null;
            bool ours = IsOurs(w), bar = IsBar(w) && !IsDesktop(kind), small = Win.IsIconic(w),
                gone = Win.DwmGetWindowAttribute(w, 14, out cloaked, 4) == 0 && cloaked != 0;
            var one = new Pane { Handle = w, Title = title, Away = small || gone, Private = !ours && IsPrivate(w) };
            // What is on another virtual desktop is hidden in the same way as much that Windows only keeps ready. The inside of a store app is one of
            // these when it stands alone; an app that runs is told by its frame.
            if (one.Away && (ours || bar || title == "" || (look & 0x80) != 0 || IsDesktop(kind)
                || gone && !small && (IsHollow(w) || kind == "Windows.UI.Core.CoreWindow"))) return null;
            one.Box = small ? Rectangle.Empty : Frame(w);
            if (!one.Away && (one.Box.Width < 4 || one.Box.Height < 4)) return null;
            bool through = (look & 0x80020) == 0x80020;         // it lies over everything and lets all presses through
            if (through && !ours && !one.Private) return null;
            one.Kind = ours ? "ours" : w == own ? "terminal" : IsDesktop(kind) ? "desktop" : bar ? "taskbar"
                : title == "" || kind == "#32768" || kind == "tooltips_class32" ? "menu" : "window";
            if (one.Kind == "menu" && kind == "SysShadow") return null;
            if (one.Kind == "desktop") one.Title = "Desktop";
            uint hidden;
            bool kept = Win.GetWindowDisplayAffinity(w, out hidden) && hidden != 0;
            one.Unseen = kept && !ours;
            one.Secret = kept && ours && hidden == 0x11;
            one.Solid = !ours && !through && (look & 0x80000) == 0 && !one.Unseen;
            one.Square = Win.IsZoomed(w) || one.Kind == "desktop" || one.Kind == "taskbar";
            one.Tells = kind == "TaskListThumbnailWnd" || kind == "MultitaskingViewFrame" || kind == "XamlExplorerHostIslandWindow"
                || kind == "Windows.UI.Core.CoreWindow" && Named(Win.Process(w)) == "shellexperiencehost";
            if (ours) return one;
            one.App = Named(Program(w));
            one.Higher = IsHigher(w);
            one.Owner = Owner(w);
            if (!Win.IsWindowVisible(one.Owner)) one.Owner = IntPtr.Zero;       // toolkits have windows that nobody sees
            // An old menu does not say whose it is, but it always belongs to the window that has the keyboard.
            if (one.Owner == IntPtr.Zero && one.Kind == "menu" && w != front && front != IntPtr.Zero && Belongs(w, front)) one.Owner = front;
            return one;
        }

        // Programs --------------------------------------------------------------------------------------------------------------

        /// Store apps all live in frames of one and the same process. The window of the app itself is inside.
        static IntPtr Content(IntPtr window)
        {
            IntPtr inside = window;
            if (Win.Class(window) == "ApplicationFrameWindow")
                Win.EnumChildWindows(window,
                    delegate(IntPtr child, IntPtr _) { if (Win.Process(child) != Win.Process(window)) inside = child; return inside == window; },
                    IntPtr.Zero);
            return inside;
        }

        /// The frame of a store app comes before the app itself.
        public static bool IsHollow(IntPtr window) { return Win.Class(window) == "ApplicationFrameWindow" && Content(window) == window; }

        static uint Program(IntPtr window) { return Win.Process(Content(window)); }

        /// Seconds since the program of a window was started. One that Windows tells nothing about counts as old.
        public static double Age(IntPtr window)
        {
            try { using (Process its = Process.GetProcessById((int)Program(window))) return (DateTime.Now - its.StartTime).TotalSeconds; }
            catch (Exception) { return double.MaxValue; }
        }

        static string PathOf(uint program)
        {
            IntPtr process = Win.OpenProcess(0x1000, false, program);
            if (process == IntPtr.Zero) return "";
            var path = new StringBuilder(1024);
            uint size = 1024;
            bool good = Win.QueryFullProcessImageNameW(process, 0, path, ref size);
            Win.CloseHandle(process);
            return good ? path.ToString() : "";
        }

        /// Such as "firefox".
        static string Named(uint program)
        {
            return programs.GetOrAdd(program, id => Path.GetFileNameWithoutExtension(PathOf(id)).ToLowerInvariant());
        }

        /// Such as "Mozilla Firefox". Not every program says it.
        static string About(uint program)
        {
            return about.GetOrAdd(program, delegate(uint id)
            {
                try { return FileVersionInfo.GetVersionInfo(PathOf(id)).FileDescription ?? ""; }
                catch (Exception e) { if (e is FileNotFoundException || e is ArgumentException) return ""; throw; }
            });
        }

        // What must be left alone -------------------------------------------------------------------------------------------------

        public static void Avoid(object[] words) { avoid = words.Select(w => Plain(Convert.ToString(w))).Where(w => w != "").ToArray(); }

        /// Programs that keep passwords are left alone always, without a word on the owner's list: known by the name of the program or by what it
        /// says about itself, and the pages and small windows of their add-ons in a browser by a title that says nothing else.
        const string Brands = @"1password|bitwarden|keepass\w*|lastpass|dashlane|nordpass|enpass|roboform|keeper ?password ?manager|proton ?pass"
            + @"|sticky ?password|safeincloud|passbolt|pwsafe|authy(?: desktop)?|winauth|\w* ?authenticator"
            + @"|(?:\w+ )?password ?(?:manager|safe|vault|depot)|credential manager"
            + @"|(?:gestor|administrador) de (?:contrasenas|credenciales)(?: de \w+)?";
        static readonly Regex keeper = new Regex(@"\b(?:" + Brands + @"|passwords?|contrasenas?)\b"), page = new Regex("^(?:" + Brands + ")$");
        static readonly ConcurrentDictionary<uint, bool> keepers = new ConcurrentDictionary<uint, bool>();
        static volatile bool keeps;
        static volatile int kept;

        static bool IsKeeper(IntPtr window, uint program)
        {
            string[] title = Regex.Split(Plain(Win.Title(window)), " [-–—] ");
            bool one = keepers.GetOrAdd(program, id => keeper.IsMatch(Named(id)) || keeper.IsMatch(Plain(About(id))))
                || title.Length < 3 && page.IsMatch(title[0].Trim());
            if (!one) return false;
            kept = Environment.TickCount;
            if (!keeps) { keeps = true; Moves.Start(); }        // from now on, what comes and goes has to be known
            return true;
        }

        public static bool IsPrivate(IntPtr window)
        {
            uint program = Program(window);
            if (IsKeeper(window, program)) return true;
            if (avoid.Length == 0) return false;
            string all = Plain(Win.Title(window) + "\n" + Win.Title(Win.GetAncestor(window, 3)) + "\n" + Named(program) + "\n" + About(program));
            return avoid.Any(all.Contains);
        }

        public static Refused LeftAlone()
        {
            return new Refused("blocked", "This window is left alone: it is on your list, or it keeps passwords.",
                "If it is on the list “avoid” in the settings, take it off there.");
        }

        /// Windows ignores everything that is sent to a program with higher rights than ours, and does not say so.
        public static bool IsHigher(IntPtr window)
        {
            return higher.GetOrAdd(Program(window), id => { int its = Level(id); return its < 0 || its > level; });
        }

        public static Refused NoRights()
        {
            return new Refused("blocked", "This program runs with higher rights, so Windows lets only you operate it.",
                "Start the program without administrator rights.");
        }

        static int Level(uint program)
        {
            IntPtr process = Win.OpenProcess(0x1000, false, program), token = IntPtr.Zero, data = Marshal.AllocHGlobal(256);
            int size;
            try
            {
                if (process == IntPtr.Zero || !Win.OpenProcessToken(process, 8, out token)
                    || !Win.GetTokenInformation(token, 25, data, 256, out size))
                    return -1;
                IntPtr sid = Marshal.ReadIntPtr(data);
                return Marshal.ReadInt32(Win.GetSidSubAuthority(sid, (uint)Marshal.ReadByte(Win.GetSidSubAuthorityCount(sid)) - 1));
            }
            finally
            {
                Marshal.FreeHGlobal(data);
                if (token != IntPtr.Zero) Win.CloseHandle(token);
                if (process != IntPtr.Zero) Win.CloseHandle(process);
            }
        }

        // Screens ------------------------------------------------------------------------------------------------------------------

        public static Answer Screens(Map q)
        {
            return new Answer { { "screens",
                Monitors().Select(m => new Answer { { "box", Numbers(m.Item1) }, { "scale", m.Item2 }, { "main", m.Item3 } }).ToList() } };
        }

        /// Place, scaling, and whether it is the main one.
        public static List<Tuple<Rectangle, double, bool>> Monitors()
        {
            var found = new List<Tuple<Rectangle, double, bool>>();
            Win.EnumDisplayMonitors(IntPtr.Zero, IntPtr.Zero, delegate(IntPtr monitor, IntPtr dc, ref Rect box, IntPtr data)
            {
                var info = new Win.MonitorInfo { Size = Marshal.SizeOf(typeof(Win.MonitorInfo)) };
                uint x, y;
                Win.GetMonitorInfoW(monitor, ref info);
                double scale = Win.GetDpiForMonitor(monitor, 0, out x, out y) == 0 ? x / 96.0 : 1;
                found.Add(Tuple.Create(info.Box.Box, scale, (info.Flags & 1) != 0));
                return true;
            }, IntPtr.Zero);
            return found;
        }

        /// The monitor that shows most of a place, or the main one.
        public static Tuple<Rectangle, double, bool> Monitor(Rectangle box)
        {
            return Monitors().OrderByDescending(m => { Rectangle part = Rectangle.Intersect(m.Item1, box); return (long)part.Width * part.Height; })
                .ThenByDescending(m => m.Item3).First();
        }

        public static int[] Numbers(Rectangle box) { return new[] { box.X, box.Y, box.Width, box.Height }; }

        // Words --------------------------------------------------------------------------------------------------------------------

        /// On one line, without marks that nobody sees: control characters, zero-width spaces, writing directions.
        public static string Clean(string text)
        {
            if (string.IsNullOrEmpty(text)) return "";
            var seen = new StringBuilder(text.Length);
            foreach (char c in text)
                if (char.IsWhiteSpace(c) || char.IsControl(c)) { if (seen.Length > 0 && seen[seen.Length - 1] != ' ') seen.Append(' '); }
                else if (char.GetUnicodeCategory(c) != UnicodeCategory.Format && c != '\uFFFC') seen.Append(c);
            return seen.ToString().Trim();
        }

        /// For comparing: small letters without accents.
        static string Plain(string text)
        {
            var letters = text.Normalize(NormalizationForm.FormKD).Where(c => char.GetUnicodeCategory(c) != UnicodeCategory.NonSpacingMark);
            return Clean(new string(letters.ToArray())).ToLowerInvariant();
        }
    }
}
