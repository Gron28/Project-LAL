// Acting: pressing, filling, typing, scrolling, dragging, and moving windows.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;
using System.Threading;

namespace Air
{
    static class Hand
    {
        public static bool Show;                                        // whether to mark the places that are pressed
        public static readonly IntPtr Mark = new IntPtr(0x4C414C41);    // is on all input that is made here, so that it never counts as the owner's
        public static int Asking;                                       // over 0 while a program carries out a press that it was asked for
        public static volatile uint Late;                               // the program that has not answered our last press yet, or never did
        static readonly ManualResetEvent stopped = new ManualResetEvent(false);
        static readonly List<Win.Input> held = new List<Win.Input>();   // what lets go of every key and button that is down
        static Point? grip;                                             // where a drag of `play` began, while its button is down
        static IntPtr asked;                                            // the window of the control that is used now
        const uint Up = 2, Extended = 1, Unicode = 4;

        public static string Start() { return ""; }

        // Stopping ---------------------------------------------------------------------------------------------------------------

        public static void Stop() { stopped.Set(); LetGo(); }
        public static void Go() { stopped.Reset(); }

        static void Check() { if (stopped.WaitOne(0)) throw new Refused("stopped", "The work was stopped."); }
        static void Rest(int milliseconds) { if (stopped.WaitOne(milliseconds)) Check(); }

        public static void LetGo()
        {
            lock (held)
            {
                if (held.Count == 0) return;
                // A drag that ends before its time goes back to where it began, or it would drop a file on whatever lies under it now.
                if (grip != null)
                {
                    try { Move(grip.Value); Thread.Sleep(20); }
                    catch (Refused) { }
                    grip = null;
                }
                held.Reverse();
                if (held.Any(h => h.Kind == 1 && h.Data.Key.Code == 0xA5)) wide = Environment.TickCount;
                Win.Input[] all = held.ToArray();
                held.Clear();
                if (Win.SendInput((uint)all.Length, all, Marshal.SizeOf(typeof(Win.Input))) != all.Length) Later(all);
            }
        }

        /// While Windows shows a question of its own, it takes nothing. A key that is still down then is let go of as soon as it does again.
        static void Later(Win.Input[] all)
        {
            Program.Start("let go", () =>
            {
                for (int i = 0; i < 2400; i++)
                {
                    Thread.Sleep(250);
                    if (Win.SendInput((uint)all.Length, all, Marshal.SizeOf(typeof(Win.Input))) == all.Length) return;
                }
            });
        }

        // What `play` uses of all this -------------------------------------------------------------------------------------------

        public static object Lock { get { return held; } }              // whoever has it can press without a stop coming in between
        public static WaitHandle Stopped { get { return stopped; } }
        public static bool IsStopped { get { return stopped.WaitOne(0); } }

        /// For AltGr Windows presses a left Ctrl of its own, which has no mark. It must not count as the owner's.
        public static bool IsWide { get { return unchecked(Environment.TickCount - wide) < 100; } }
        static volatile int wide = Environment.TickCount - 100000;

        /// Presses something. `up` is what lets go of it. With `at` the pointer goes there in the same moment, so that no hand on the mouse, however
        /// much it trembles, comes between the two.
        public static void Press(Win.Input down, Win.Input up, Point? at = null)
        {
            lock (held)
            {
                Check();
                if (down.Kind == 1 && down.Data.Key.Code == 0xA5) wide = Environment.TickCount;
                if (at != null) Send(Place(at.Value), down); else Send(down);
                held.Add(up);
            }
        }

        /// Lets go of one thing, if nothing has let go of it already.
        public static void Lift(Win.Input up, Point? at = null)
        {
            lock (held)
            {
                int found = held.FindLastIndex(h => h.Kind == up.Kind && (up.Kind == 1 ? h.Data.Key.Code == up.Data.Key.Code
                    && h.Data.Key.Scan == up.Data.Key.Scan : h.Data.Mouse.Flags == up.Data.Mouse.Flags && h.Data.Mouse.Data == up.Data.Mouse.Data));
                if (found < 0) return;
                held.RemoveAt(found);
                if (held.All(h => h.Kind == 1)) grip = null;
                if (up.Kind == 1 && up.Data.Key.Code == 0xA5) wide = Environment.TickCount;
                if (at != null) Send(Place(at.Value), up); else Send(up);
            }
        }

        /// Moves the pointer. When a button is down, `from` is where it went down.
        public static void Lead(Point to, Point? from)
        {
            lock (held)
            {
                Check();
                if (from != null && held.Any(h => h.Kind == 0)) grip = from;
                Move(to);
            }
        }

        // The window an action is meant for ----------------------------------------------------------------------------------------

        /// Makes sure that what follows reaches the right window. Behind our own terminal or the taskbar it is brought to the front.
        static IntPtr Ready(Map q)
        {
            Check();
            IntPtr window = q.Window("window");
            if (window == IntPtr.Zero)
            {
                Window front = Desk.Front(Desk.Every());
                if (front == null) throw new Refused("gone", "No window is open.");
                window = front.Handle;
            }
            Allowed(window);
            IntPtr now = Desk.Root(Win.GetForegroundWindow());
            if (Desk.Belongs(now, window)) return window;
            if (now != IntPtr.Zero && !Desk.IsOwn(now) && !Desk.IsOurs(now) && !Desk.IsBar(now)) throw Moved(now);
            if (!ToFront(window)) throw new Refused("moved", "The window did not come to the front.");
            return window;
        }

        public static void Allowed(IntPtr window)
        {
            if (!Win.IsWindow(window)) throw new Refused("gone", "This window is closed.");
            if (Desk.IsPrivate(window)) throw Desk.LeftAlone();
            if (Desk.IsHigher(window)) throw Desk.NoRights();
        }

        public static Refused Moved(IntPtr now)
        {
            string title = Desk.IsPrivate(now) ? "" : Words.Short(Desk.Clean(Win.Title(now)), 60);
            return new Refused("moved", title == "" ? "Another window came to the front." : "“" + title + "” came to the front.");
        }

        /// Windows lets a program change what is in front only when it had the last input. This input does nothing else.
        public static void TakeTurn()
        {
            Check();
            Send(new Win.Input { Data = new Win.Either { Mouse = new Win.MouseInput { Flags = 1, Mark = Mark } } });
        }

        static bool ToFront(IntPtr window)
        {
            if (Win.IsIconic(window)) Win.ShowWindowAsync(window, 9);
            for (int i = 0; i < 4; i++)
            {
                TakeTurn();
                IntPtr popup = Win.GetLastActivePopup(window);
                Win.SetForegroundWindow(Win.IsWindowVisible(popup) ? popup : window);
                for (int wait = 0; wait < 10; wait++)
                {
                    if (Desk.Belongs(Win.GetForegroundWindow(), window)) return true;
                    Thread.Sleep(20);
                }
            }
            return false;
        }

        public static Answer Bring(Map q)
        {
            IntPtr window = q.Window("window");
            if (!Desk.IsOwn(window))
            {
                Check();
                if (!Win.IsWindow(window)) throw new Refused("gone", "This window is closed.");
                if (Desk.IsPrivate(window)) throw Desk.LeftAlone();
            }
            return new Answer { { "front", ToFront(window) } };
        }

        public static Answer Shut(Map q)
        {
            IntPtr window = q.Window("window");
            Check();
            Allowed(window);
            if (!Win.IsWindowEnabled(window)) throw new Refused("blocked", "A question of this program is open in front of it.", "Answer it first.");
            Win.PostMessageW(window, 0x10, IntPtr.Zero, IntPtr.Zero);
            return null;
        }

        public static Answer Arrange(Map q)
        {
            IntPtr window = q.Window("window");
            string how = q.Text("how");
            Check();
            Allowed(window);
            if (how != "maximize" && how != "minimize" && how != "restore")
                throw new Refused("unsupported", "A window cannot be arranged as “" + how + "”.");
            Win.ShowWindowAsync(window, how == "maximize" ? 3 : how == "minimize" ? 6 : 9);
            return null;
        }

        // Pressing ----------------------------------------------------------------------------------------------------------------

        public static Answer Press(Map q)
        {
            IntPtr window = Ready(q);
            string way = q.Text("way"), button = q.Has("button") ? q.Text("button") : "left", how = "pointer";
            int times = Math.Max(1, q.Int("times", 1));
            if (!q.Has("key")) { Pointer(new Point(q.Int("x"), q.Int("y")), window, button, times); return new Answer { { "how", how } }; }
            Thing t = Usable(q);
            if (Show) Board.Mark(Middle(t));
            if (way == "" && t.Role == "canvas") way = "pointer";       // a program that paints something itself asks where the pointer is
            if ((way == "control" || way == "" && !IsLate(t)) && button == "left" && times == 1 && Ask(t)) how = "control";
            else if ((way == "message" || way == "") && Message(t, button, times)) how = "message";
            else if (way == "message" || way == "control") throw new Refused("unsupported", "This control cannot be pressed that way.");
            else Pointer(Spot(t), window, button, times);
            return new Answer { { "how", how } };
        }

        static Thing Usable(Map q)
        {
            Thing t = Eyes.Get(q.Text("key"));
            asked = t.Window;
            if (t.States.Contains("disabled")) throw new Refused("failed", "“" + t.Name + "” is switched off at the moment.");
            if (!Win.IsWindowEnabled(Desk.Root(t.Window))) throw new Refused("moved", "A question of the program is open in front of it.");
            return t;
        }

        static Point Middle(Thing t) { return new Point(t.Box.X + t.Box.Width / 2, t.Box.Y + t.Box.Height / 2); }

        /// Asks the program to do what a press does. False when the control cannot be asked.
        static bool Ask(Thing t)
        {
            Node n = t.Node, box = t.Edit ?? n;
            var expand = n.Is(Uia.CanExpand) ? n.Pattern<IExpandCollapse>(Uia.ExpandPattern) : null;
            var invoke = n.Is(Uia.CanInvoke) ? n.Pattern<IInvoke>(Uia.InvokePattern) : null;
            var toggle = n.Is(Uia.CanToggle) ? n.Pattern<IToggle>(Uia.TogglePattern) : null;
            var select = n.Is(Uia.CanSelect) ? n.Pattern<ISelectionItem>(Uia.SelectionItemPattern) : null;
            bool open = t.States.Contains("expanded");
            Action turn = expand == null ? (Action)null : open ? (Action)expand.Collapse : expand.Expand;
            switch (t.Role)
            {
                case "field": case "text area": case "document": case "terminal": case "password": case "number":
                    if (!Do(box.Element.SetFocus)) return false;
                    if (t.Edit != null && turn != null) Do(turn);       // a combo box that can be typed into also shows its list
                    return Has(box, Uia.Focused);
                case "choice": case "menu": return Do(turn ?? (invoke == null ? (Action)null : invoke.Invoke));
                case "check box": return Do(toggle != null ? toggle.Toggle : invoke == null ? (Action)null : invoke.Invoke);
                case "radio button": case "tab": case "list item": case "tree item":
                    // The older lists and rows of tabs only show another choice when asked, and their program never hears of it. A click tells it.
                    if (deaf.IsMatch(Win.Class(Child(t)))) return false;
                    Action start = invoke == null ? (Action)null : invoke.Invoke;
                    if (select == null) return Do(start);
                    if (Do(select.Select) && Has(n, Uia.Selected))
                    {
                        // A click also moves the keyboard there. An open list lies in a window that never gets the keyboard.
                        if (t.Role != "tab" && Desk.Root(Win.GetForegroundWindow()) == Desk.Root(t.Window)) Do(n.Element.SetFocus);
                        return true;
                    }
                    // Older controls say yes and do nothing. For an entry of a list, being started means being opened, which is more than was asked.
                    return (t.Role == "radio button" || t.Role == "tab") && Do(start) && Has(n, Uia.Selected);
                // Pressing the button of an open menu again closes it. When asked to be pressed, some buttons only open it once more.
                default: return Do(open || invoke == null ? turn ?? (select == null ? (Action)null : select.Select) : invoke.Invoke);
            }
        }

        /// Whether a control gets a property within a moment. One that disappears was a part of something that closed when it was used.
        static bool Has(Node n, int property)
        {
            for (int i = 0; i < 10; i++)
            {
                try { if (true.Equals(n.Element.GetCurrentPropertyValue(property))) return true; }
                catch (COMException) { return property == Uia.Selected; }
                Rest(20);
            }
            return false;
        }

        /// Lets the program do something without waiting for longer than a moment: a press that opens a dialog is only answered when the dialog
        /// is closed again. What is told is why the control cannot do it, or null.
        static Refused Try(Action what)
        {
            int windows = Desk.Count();
            Late = Win.Process(asked);
            Exception problem = Wait(() =>
            {
                bool answered = true;
                try { what(); }
                catch (TimeoutException) { answered = false; throw; }
                finally { if (answered) Late = 0; }
            }, 1500, () => Desk.Count() != windows);
            if (problem == null) return null;
            // Only here does this mean the control. Anywhere else it is a mistake of the helper, and belongs in the log.
            Refused why = problem is ArgumentException ? new Refused("failed", "This control does not take this value.") : Program.Reason(problem);
            if (why.Kind == "gone" || why.Kind == "blocked") throw why;
            return why.Kind == "timeout" ? null : why;      // it was asked, and is busy with it
        }

        /// False when the control cannot do it, so that another way can be tried.
        static bool Do(Action what) { return what != null && Try(what) == null; }

        /// Runs something that may take its time on a thread of its own. What went wrong until then is returned.
        public static Exception Wait(Action what, int most, Func<bool> enough = null, ApartmentState kind = ApartmentState.MTA)
        {
            Exception problem = null;
            var done = new ManualResetEvent(false);
            Interlocked.Increment(ref Asking);
            Program.Start("press", () =>
            {
                try { what(); }
                catch (Exception e) { problem = e; }
                done.Set();
                Thread.Sleep(300);
                Interlocked.Decrement(ref Asking);
            }, kind);
            var clock = Stopwatch.StartNew();
            while (WaitHandle.WaitAny(new WaitHandle[] { done, stopped }, 30) == WaitHandle.WaitTimeout)
                if (clock.ElapsedMilliseconds > most || enough != null && clock.ElapsedMilliseconds > 90 && enough()) return null;
            Check();
            return problem;
        }

        static readonly Regex deaf = new Regex("listbox|combolbox|systabcontrol32", RegexOptions.IgnoreCase);

        /// The older toolkit of .NET answers only when everything is over that a press has started. As long as a dialog is open because of it,
        /// Windows would let us read nothing of that program. Nobody has to answer a message.
        static bool IsLate(Thing t)
        {
            string kind = Win.Class(Child(t));
            return kind.StartsWith("WindowsForms") && !deaf.IsMatch(kind)
                && new[] { "button", "link", "check box", "radio button", "menu item" }.Contains(t.Role);
        }

        static IntPtr Child(Thing t) { Point at; return Child(t, out at); }

        /// The window that a control has for itself or lies in, and the place of its middle in there.
        static IntPtr Child(Thing t, out Point at)
        {
            at = Middle(t);
            IntPtr top = Desk.Root(t.Window), there = Desk.Root(Win.WindowFromPoint(at));
            // told as a part of the window, but in a menu of its own
            if (t.Role == "menu item" && there != top && Desk.Belongs(there, top)) top = there;
            IntPtr control = top, context = Win.SetThreadDpiAwarenessContext(Win.GetWindowDpiAwarenessContext(top));
            try
            {
                // Everything here is in the pixels of that window, which are not ours when it ignores the scaling of the screen.
                Win.PhysicalToLogicalPointForPerMonitorDPI(top, ref at);
                while (true)
                {
                    Point inside = at;
                    Win.ScreenToClient(control, ref inside);
                    IntPtr child = Win.ChildWindowFromPointEx(control, inside, 7);
                    if (child == IntPtr.Zero || child == control) { at = inside; return control; }
                    control = child;
                }
            }
            finally { Win.SetThreadDpiAwarenessContext(context); }
        }

        /// A click as a message. Only classic controls, which have a window each, take notice of it; it works where the pointer cannot go.
        static bool Message(Thing t, string button, int times)
        {
            Point at;
            IntPtr control = Child(t, out at);
            string toolkit = t.Node.Text(Uia.Framework);
            if (toolkit == "") toolkit = Eyes.Toolkit(control);
            if (toolkit != "Win32" && toolkit != "WinForm" || control == Desk.Root(t.Window) && !deaf.IsMatch(Win.Class(control))) return false;
            if (button == "left" && times == 1 && Win.Class(control).ToUpperInvariant().Contains("BUTTON"))
            {
                if (!Win.PostMessageW(control, 0xF5, IntPtr.Zero, IntPtr.Zero)) throw Desk.NoRights();
                return true;
            }
            uint down = button == "right" ? 0x204u : button == "middle" ? 0x207u : 0x201u;
            var pressed = new IntPtr(button == "right" ? 2 : button == "middle" ? 16 : 1);
            var place = new IntPtr((at.Y << 16) | (at.X & 0xFFFF));
            bool sent = Win.PostMessageW(control, 0x200, IntPtr.Zero, place);
            for (int i = 0; i < times; i++)
            {
                Check();
                sent &= Win.PostMessageW(control, i % 2 == 1 ? down + 2 : down, pressed, place)
                    && Win.PostMessageW(control, down + 1, IntPtr.Zero, place);
            }
            if (!sent) throw Desk.NoRights();
            return true;
        }

        /// Where the real pointer has to go.
        static Point Spot(Thing t)
        {
            Point at;
            int got;
            try
            {
                t.Node.Element.GetClickablePoint(out at, out got);
                if (got != 0 && t.Box.Contains(at)) return at;
            }
            catch (COMException) { }
            return Middle(t);
        }

        // The real pointer --------------------------------------------------------------------------------------------------------

        static void Pointer(Point at, IntPtr window, string button, int times)
        {
            Clear(at, window);
            Point home = Home();
            if (Show) Board.Mark(at);
            try
            {
                Move(at);
                Rest(20);
                for (int i = 0; i < times; i++)
                {
                    if (i > 0) Rest(50);
                    Down(button);
                    Rest(20);
                    LetGo();
                }
                Rest(60);       // some programs only look where the pointer is when they get to the click
            }
            finally { LetGo(); Return(at, home); }
        }

        static void Clear(Point at, IntPtr window)
        {
            IntPtr there = Win.WindowFromPoint(at);
            if (Desk.IsOurs(there) && Call.Aside(at)) there = Win.WindowFromPoint(at);
            if (!Desk.IsOurs(there) && Desk.Belongs(there, window)) return;
            Call.Solid();
            if (Desk.IsOurs(there)) throw new Refused("failed", "A drawing of LAL Air covers this place.");
            throw there == IntPtr.Zero ? new Refused("gone", "This place is not on the screen.") : Moved(Desk.Root(there));
        }

        /// Where the owner has the pointer. A button that they are holding is waited for.
        static Point Home()
        {
            for (int i = 0; new[] { 1, 2, 4 }.Any(b => Win.GetAsyncKeyState(b) < 0); i++)
            {
                if (i > 60) { Call.Solid(); throw new Refused("failed", "A mouse button is being held down."); }
                Rest(50);
            }
            Point home;
            Win.GetCursorPos(out home);
            return home;
        }

        /// Only when they have not moved it meanwhile. The window of the call takes presses again at once: “Stop” must not land on what lies behind it.
        static void Return(Point left, Point home)
        {
            Call.Solid();
            Point now;
            Win.GetCursorPos(out now);
            if (Math.Abs(now.X - left.X) < 3 && Math.Abs(now.Y - left.Y) < 3) Move(home);
        }

        /// Rests the pointer on a place without pressing, so that a hint pops up there. It stays until the next call without a place, or until the
        /// owner or another action moves it.
        public static Answer Hover(Map q)
        {
            if (!q.Has("x"))
            {
                if (hovering) Return(hovered, hoverHome);
                hovering = false;
                return new Answer();
            }
            IntPtr window = Ready(q);
            var at = new Point(q.Int("x"), q.Int("y"));
            Point home = Home();
            Clear(at, window);
            if (!hovering) hoverHome = home;
            Move(new Point(at.X - 3, at.Y));            // some programs only notice a pointer that moves
            Rest(20);
            Move(hovered = at);
            hovering = true;
            Call.Solid();
            return new Answer();
        }

        static bool hovering;
        static Point hovered, hoverHome;

        static void Move(Point to) { Send(Place(to)); }

        static Win.Input Place(Point to)
        {
            // The whole desktop is 65536 units wide, whatever its size.
            int left = Win.GetSystemMetrics(76), top = Win.GetSystemMetrics(77), width = Win.GetSystemMetrics(78), height = Win.GetSystemMetrics(79);
            return Mice(0xC001, (int)Math.Ceiling((to.X - left) * 65536.0 / width), (int)Math.Ceiling((to.Y - top) * 65536.0 / height));
        }

        static void Mouse(uint flags, int x = 0, int y = 0, int data = 0) { Send(Mice(flags, x, y, data)); }

        public static Win.Input Mice(uint flags, int x = 0, int y = 0, int data = 0)
        {
            var mouse = new Win.MouseInput { X = x, Y = y, Flags = flags, Data = unchecked((uint)data), Mark = Mark };
            return new Win.Input { Data = new Win.Either { Mouse = mouse } };
        }

        static void Hold(ushort code)
        {
            lock (held)
            {
                Check();
                Send(Key(code, '\0', 0));
                held.Add(Key(code, '\0', Up));
            }
        }

        /// Lets go of what was pressed last. After a stop nothing is pressed any more.
        static void Lift()
        {
            lock (held)
            {
                if (held.Count == 0) return;
                Send(held[held.Count - 1]);
                held.RemoveAt(held.Count - 1);
            }
        }

        static void Down(string button)
        {
            uint down = button == "right" ? 8u : button == "middle" ? 32u : 2u;
            lock (held)
            {
                Check();
                Mouse(down);
                held.Add(new Win.Input { Data = new Win.Either { Mouse = new Win.MouseInput { Flags = down * 2, Mark = Mark } } });
            }
        }

        public static Answer Drag(Map q)
        {
            IntPtr window = Ready(q);
            Point start = q.Place("start"), end = q.Place("end");
            Clear(start, window);
            Point home = Home(), at = start;
            try
            {
                Move(start);
                Rest(60);
                Down("left");
                Rest(60);
                int steps = Math.Max(12, Math.Min(60, (int)(Math.Sqrt(Math.Pow(end.X - start.X, 2) + Math.Pow(end.Y - start.Y, 2)) / 12)));
                for (int i = 1; i <= steps; i++)
                {
                    at = new Point(start.X + (end.X - start.X) * i / steps, start.Y + (end.Y - start.Y) * i / steps);
                    Move(at);
                    Rest(10);
                }
                Rest(120);      // what is under the pointer has to notice that something hangs over it
            }
            finally { LetGo(); Thread.Sleep(30); Return(at, home); }
            return null;
        }

        // Drawing with the pointer ------------------------------------------------------------------------------------------------

        const double Stride = 6.5;      // pixels that the pointer goes at once: in whole ones never more than 8
        const double Pace = 0.75;       // milliseconds for a pixel: a circle of 1000 pixels around takes three quarters of a second

        public static Answer Stroke(Map q)
        {
            List<Point[]> lines = q.List("lines").Select(line => ((object[])line).Select(Map.At).ToArray()).Where(line => line.Length > 0).ToList();
            List<string> keys = q.Text("hold").ToLowerInvariant().Split('+').Select(name => name.Trim()).Where(name => name != "").ToList();
            string strange = keys.Find(name => name != "shift" && name != "ctrl" && name != "alt");
            if (strange != null) throw new Refused("unsupported", "“" + strange + "” is no key to hold while something is drawn.");
            IntPtr window = Ready(q), front = Win.GetForegroundWindow();
            Free();
            Point home = Home(), at = home, first = new Point(int.MinValue / 2, 0);
            int began = Environment.TickCount, done = 0;
            long pressed = 0;
            var clock = Stopwatch.StartNew();
            double due = 0;             // when the pointer may go on; it does not matter how exactly Windows wakes us up
            Action<double> pause = milliseconds =>
            {
                due = Math.Max(due, clock.Elapsed.TotalMilliseconds - 20) + milliseconds;
                do
                {
                    Rest(Math.Max(0, (int)(due - clock.Elapsed.TotalMilliseconds)));
                    if (Owner.Since(began)) throw new Refused("stopped", "The work was stopped.");
                    IntPtr now = Win.GetForegroundWindow();
                    if (now != front && !Desk.Belongs(now, window)) throw Moved(Desk.Root(now));
                }
                while (due - clock.Elapsed.TotalMilliseconds >= 1);
            };
            Win.timeBeginPeriod(1);     // or every wait would take 16 milliseconds
            try
            {
                foreach (string name in keys) Hold(names[name]);
                foreach (Point[] line in lines)
                {
                    // Two lines that begin at the same place would be a double click.
                    if (Math.Abs(line[0].X - first.X) < 8 && Math.Abs(line[0].Y - first.Y) < 8)
                        pause(Math.Max(0, Win.GetDoubleClickTime() + 30 - (clock.ElapsedMilliseconds - pressed)));
                    Clear(line[0], window);
                    Move(at = first = line[0]);
                    pause(15);
                    pressed = clock.ElapsedMilliseconds;
                    Down("left");
                    pause(30);
                    for (int i = 1; i < line.Length; i++)
                    {
                        Point from = line[i - 1], to = line[i];
                        double far = Far(from, to);
                        int steps = Math.Max(1, (int)Math.Ceiling(far / Stride));
                        for (int step = 1; step <= steps; step++)
                        {
                            double part = (double)step / steps;
                            Move(at = new Point((int)Math.Round(from.X + (to.X - from.X) * part), (int)Math.Round(from.Y + (to.Y - from.Y) * part)));
                            pause(far / steps * Pace);
                        }
                        // A program that is busy for a moment sees only the last place of several, and would cut the corner.
                        if (i + 1 < line.Length && IsCorner(from, to, line[i + 1])) pause(30);
                    }
                    pause(30);
                    Lift();
                    done++;
                    pause(15);
                }
            }
            finally { LetGo(); Win.timeEndPeriod(1); Thread.Sleep(30); Return(at, home); }
            return new Answer { { "done", done } };
        }

        static double Far(Point a, Point b) { return Math.Sqrt(Math.Pow(b.X - a.X, 2) + Math.Pow(b.Y - a.Y, 2)); }

        /// Whether the way turns by more than about 35 degrees.
        static bool IsCorner(Point a, Point b, Point c)
        {
            double along = (b.X - a.X) * (double)(c.X - b.X) + (b.Y - a.Y) * (double)(c.Y - b.Y);
            return along < 0.8 * Far(a, b) * Far(b, c);
        }

        // Filling and setting --------------------------------------------------------------------------------------------------------

        public static Answer Put(Map q)
        {
            Ready(q);
            Thing t = Usable(q);
            string text = q.Text("text").Replace("\r\n", "\n");
            Node box = t.Edit ?? t.Node;
            if (t.States.Contains("readonly")) throw new Refused("failed", "“" + t.Name + "” can only be read.");
            bool slides = t.Node.Is(Uia.IsRange) && (t.Role == "slider" || !box.Is(Uia.HasValue));
            var range = slides ? t.Node.Pattern<IRangeValue>(Uia.RangePattern) : null;
            var value = range == null && box.Is(Uia.HasValue) ? box.Pattern<IValue>(Uia.ValuePattern) : null;
            Action set;
            if (range != null)
            {
                double number, least = range.CurrentMinimum(), most = range.CurrentMaximum();
                if (!Number(text, out number)) throw new Refused("failed", "“" + Words.Short(text, 40) + "” is not a number.");
                if (number < least || number > most)
                    throw new Refused("failed", "“" + t.Name + "” goes from " + Words.Number(least) + " to " + Words.Number(most) + ".");
                set = () => range.SetValue(number);
            }
            else if (value != null)
            {
                var edit = new IntPtr(box.Number(Uia.Handle));
                set = Win.IsLines(edit) ? (Action)(() => Replace(edit, text)) : () => value.SetValue(text);
            }
            else throw new Refused("unsupported", "This control cannot be filled directly.");
            if (Show) Board.Mark(Middle(t));
            Do(box.Element.SetFocus);       // keys that follow, such as Enter, belong to this control
            Refused why = Try(set);
            if (why != null) throw why;
            Rest(20);
            if (text != "" && t.Role != "password" && Eyes.Get(t.Key).Value == t.Value && Words.Flat(text) != t.Value)
                throw new Refused("unsupported", "This control did not take the text.");
            return new Answer { { "how", "control" } };
        }

        /// A box with several lines gets a new text without telling its program. It does tell it when what is selected is replaced.
        static void Replace(IntPtr edit, string text)
        {
            Win.SendMessageW(edit, 0xB1, IntPtr.Zero, new IntPtr(-1));
            Win.SendMessageW(edit, 0xC2, new IntPtr(1), text.Replace("\n", "\r\n"));
        }

        /// “1,5” and “1.5” are the same number, and “50 %” is 50.
        static bool Number(string text, out double number)
        {
            return double.TryParse(Regex.Replace(text, @"[\s%]", "").Replace(',', '.'), NumberStyles.Float, CultureInfo.InvariantCulture, out number);
        }

        // Typing ------------------------------------------------------------------------------------------------------------------

        public static Answer Type(Map q)
        {
            IntPtr window = Ready(q);
            string text = q.Text("text").Replace("\r\n", "\n").Replace('\r', '\n');
            Free();
            IntPtr front = Win.GetForegroundWindow(), box = Win.Keyboard(front);
            if (text.Length > 1 && Insert(box, text)) return null;
            // Programs of the newer kind take each letter from a place that the next one overwrites: “LAL dddddd”.
            string kind = Win.Class(box) + " " + Win.Class(front);
            int several = kind.Contains("RichEditD2D") || kind.Contains("Windows.UI") || kind.Contains("Microsoft.UI") || kind.Contains("WinUI") ? 1 : 16;
            for (int at = 0; at < text.Length; )
            {
                Check();
                if (Win.GetForegroundWindow() != front) throw Moved(Desk.Root(Win.GetForegroundWindow()));
                var batch = new List<Win.Input>();
                int most = Math.Min(text.Length, at + several);
                if (most < text.Length && char.IsHighSurrogate(text[most - 1])) most++;     // the two halves of an emoji
                while (at < most)
                {
                    char c = text[at++];
                    ushort code = c == '\n' ? (ushort)13 : c == '\t' ? (ushort)9 : (ushort)0;
                    batch.Add(Key(code, c, 0));
                    batch.Add(Key(code, c, Up));
                    if (c == '\n') break;       // what a line break sets off has to be over before the next letter
                }
                Send(batch.ToArray());
                // Letters that were sent cannot be taken back. A slow program gets no more than it can take, or it would write on after a stop.
                var clock = Stopwatch.StartNew();
                Desk.Answers(window, 300);
                double answer = clock.Elapsed.TotalMilliseconds;        // on average the program was asked in the middle of a letter
                Rest((int)Math.Max(12, Math.Min(500, answer * batch.Count)));
            }
            return null;
        }

        /// The boxes of Windows for longer texts, that of Notepad too, take a whole text at the place of the caret, exactly and at once.
        static bool Insert(IntPtr box, string text)
        {
            if (box == IntPtr.Zero || !Win.IsLines(box) || (Win.GetWindowLong(box, -16) & 0x800) != 0) return false;
            // What is selected may be as long as the text that replaces it, so the length alone does not tell whether the box has taken it.
            Func<Tuple<long, int, int>> state = () =>
            {
                int start, end;
                Win.SendMessageW(box, 0xB0, out start, out end);
                return Tuple.Create(Win.SendMessageW(box, 0x0E, IntPtr.Zero, IntPtr.Zero).ToInt64(), start, end);
            };
            Tuple<long, int, int> before = state();
            Win.SendMessageW(box, 0xC2, new IntPtr(1), text.Replace("\n", "\r\n"));
            Win.SendMessageW(box, 0xB7, IntPtr.Zero, IntPtr.Zero);          // the end of it comes into view
            Rest(30);
            return !state().Equals(before);
        }

        static Win.Input Key(ushort code, char letter, uint how)
        {
            bool wide = code == 0x21 || code >= 0x22 && code <= 0x28 || code == 0x2C || code == 0x2D || code == 0x2E || code == 0x5B || code == 0x5D
                || code == 0xA5 || code >= 0xAD && code <= 0xB7;
            var key = new Win.KeyInput { Code = code, Flags = how | (wide ? Extended : 0), Mark = Mark };
            if (code == 0) { key.Scan = letter; key.Flags |= Unicode; } else key.Scan = (ushort)Win.MapVirtualKeyW(code, 0);
            return new Win.Input { Kind = 1, Data = new Win.Either { Key = key } };
        }

        public static void Send(params Win.Input[] inputs)
        {
            Owner.Ours();
            if (Win.SendInput((uint)inputs.Length, inputs, Marshal.SizeOf(typeof(Win.Input))) != inputs.Length)
                throw Desk.IsLocked() ? Desk.Locked()
                    : new Refused("blocked", "Windows does not let LAL Air use the mouse and the keyboard right now.");
        }

        static readonly int[] modifiers = { 0x11, 0x12, 0x10, 0x5B, 0x5C };

        /// A Ctrl key that the owner still holds would turn letters into commands.
        static void Free()
        {
            for (int i = 0; modifiers.Any(m => Win.GetAsyncKeyState(m) < 0); i++)
            {
                if (i > 40) throw new Refused("failed", "A key such as Ctrl or Shift is being held down.");
                Rest(50);
            }
        }

        static readonly Dictionary<string, ushort> names = new Dictionary<string, ushort>
        {
            { "ctrl", 0x11 }, { "alt", 0x12 }, { "altgr", 0xA5 }, { "shift", 0x10 }, { "super", 0x5B }, { "enter", 0x0D }, { "escape", 0x1B },
            { "tab", 0x09 }, { "space", 0x20 }, { "backspace", 0x08 }, { "delete", 0x2E }, { "insert", 0x2D }, { "home", 0x24 }, { "end", 0x23 },
            { "pageup", 0x21 }, { "pagedown", 0x22 }, { "up", 0x26 }, { "down", 0x28 }, { "left", 0x25 }, { "right", 0x27 }, { "print", 0x2C },
            { "menu", 0x5D }, { "plus", 0xBB }, { "minus", 0xBD }, { "mute", 0xAD }, { "volumedown", 0xAE }, { "volumeup", 0xAF },
            { "nexttrack", 0xB0 }, { "previoustrack", 0xB1 }, { "stoptrack", 0xB2 }, { "playpause", 0xB3 },
        };

        public static Answer Keys(Map q)
        {
            Check();
            string wanted = q.Text("keys").ToLowerInvariant();
            IntPtr layout = Win.GetKeyboardLayout(Win.GetWindowThreadProcessId(Win.GetForegroundWindow(), IntPtr.Zero));
            var codes = new List<ushort>();
            foreach (string part in Regex.Replace(wanted, @"(^|\+)\+$", "$1plus").Split('+'))
            {
                string name = part.Trim();
                ushort code;
                Match function = Regex.Match(name, @"^f(\d{1,2})$");
                if (names.TryGetValue(name, out code)) codes.Add(code);
                else if (function.Success && int.Parse(function.Groups[1].Value) >= 1 && int.Parse(function.Groups[1].Value) <= 24)
                    codes.Add((ushort)(0x6F + int.Parse(function.Groups[1].Value)));
                else
                {
                    int found = name.Length == 1 ? Win.VkKeyScanExW(name[0], layout) : -1;
                    if (found == -1) throw new Refused("unsupported", "There is no key “" + part + "” on this keyboard.");
                    if ((found & 0x100) != 0) codes.Add(0x10);
                    if ((found & 0x200) != 0) codes.Add(0x11);
                    if ((found & 0x400) != 0) codes.Add(0x12);
                    codes.Add((ushort)(found & 0xFF));
                }
            }
            codes = codes.Distinct().OrderBy(c => modifiers.Contains(c) || c == 0xA5 ? 0 : 1).ToList();
            if (codes.Contains(0x11) && codes.Contains(0x12) && codes.Contains(0x2E))
                throw new Refused("blocked", "Only you can press Ctrl+Alt+Delete.");
            bool media = codes.Count == 1 && codes[0] >= 0xAD && codes[0] <= 0xB3;
            if (!media) Ready(q);
            Free();
            IntPtr front = Win.GetForegroundWindow();
            for (int i = 0; i < Math.Max(1, q.Int("times", 1)); i++)
            {
                if (i > 0) Rest(25);
                if (!media && Win.GetForegroundWindow() != front) throw Moved(Desk.Root(Win.GetForegroundWindow()));
                try
                {
                    foreach (ushort code in codes) Hold(code);
                    Rest(15);
                }
                finally { LetGo(); }
            }
            return null;
        }

        // Scrolling ---------------------------------------------------------------------------------------------------------------

        public static Answer Scroll(Map q)
        {
            IntPtr window = Ready(q);
            string way = q.Text("way");
            if (way != "up" && way != "down" && way != "left" && way != "right")
                throw new Refused("unsupported", "Scrolling goes up, down, left or right.");
            bool across = way == "left" || way == "right";
            double steps = Math.Max(1, q.Number("amount", 3)) * (way == "up" || way == "left" ? -1 : 1);     // one step is one notch of a mouse wheel
            Thing t = q.Has("key") ? Eyes.Get(q.Text("key")) : null;
            Rectangle frame = Rectangle.Intersect(Desk.Frame(window), Desk.Monitor(Desk.Frame(window)).Item1);
            Point at = t != null ? Middle(t) : new Point(frame.X + frame.Width / 2, frame.Y + frame.Height / 2);
            bool? moved = null;
            Node pane = Eyes.Scroller(t, at, across);
            var bar = pane == null ? null : pane.Pattern<IScroll>(Uia.ScrollPattern);
            if (bar != null)
            {
                try
                {
                    double before = across ? bar.AcrossPercent() : bar.DownPercent(), view = across ? bar.AcrossView() : bar.DownView();
                    int seen = across ? pane.Box.Width : pane.Box.Height;
                    double hidden = seen * 100 / view - seen, target = before + steps * 100 * Desk.Monitor(frame).Item2 / Math.Max(1, hidden) * 100;
                    if (steps < 0 ? before <= 0.05 : before >= 99.95) return new Answer { { "moved", false } };
                    target = Math.Max(0, Math.Min(100, target));
                    if (Do(() => bar.SetScrollPercent(across ? target : -1, across ? -1 : target)))
                        for (int i = 0; i < 12 && moved != true; i++)
                        {
                            Rest(25);
                            if (Math.Abs((across ? bar.AcrossPercent() : bar.DownPercent()) - before) > 0.01) moved = true;
                        }
                }
                catch (COMException) { }        // what offers it does not always do it
            }
            if (moved != true) moved = Wheel(at, window, across, steps);
            return new Answer { { "moved", moved } };
        }

        /// With the real wheel. Whether anything moved is seen in the picture.
        static bool Wheel(Point at, IntPtr window, bool across, double steps)
        {
            Clear(at, window);
            Point home = Home();
            Tuple<IntPtr, byte[]> before = Camera.Glance();
            try
            {
                Move(at);
                Rest(30);
                for (int i = 0; i < Math.Abs(steps); i++)
                {
                    Mouse(across ? 0x1000u : 0x800u, 0, 0, steps > 0 == across ? 120 : -120);
                    Rest(15);
                }
                Rest(150);
            }
            finally { Return(at, home); }
            return Camera.Differ(before.Item2, Camera.Glance().Item2);
        }
    }
}
