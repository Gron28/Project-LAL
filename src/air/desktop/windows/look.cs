// One look at the screen: the windows, the controls of the front one, and its picture.
using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;

namespace Air
{
    static partial class Eyes
    {
        const int Limit = 2500;         // milliseconds, the longest that the controls of one look may take
        static IAutomation ui;
        static ICondition visible;
        static ICacheRequest deep, lean, flat;
        /// Newer toolkits say the same in other ways, and WPF needs as long for these as for all the rest.
        public static readonly int[] Rare = { Uia.OldState, Uia.AriaRole, Uia.AriaProperties };
        static ITreeWalker parents;
        static readonly ConcurrentDictionary<string, Thing> known = new ConcurrentDictionary<string, Thing>();
        static readonly HashSet<IntPtr> slow = new HashSet<IntPtr>(), unlabelled = new HashSet<IntPtr>();
        static readonly ConcurrentDictionary<IntPtr, bool> woken = new ConcurrentDictionary<IntPtr, bool>();    // browsers asked for their page
        static List<Thing> last = new List<Thing>();
        static bool hurry;              // a program is still busy with a press by the helper before this one
        static Node page;               // the page or document that the window of the last look is about
        static IntPtr about;            // that window

        public static string Start()
        {
            ui = (IAutomation)new CUIAutomation8();
            ui.SetAutoSetFocus(0);      // a look must not move the keyboard
            // Older toolkits call the entries of an open menu off screen, because they lie beside the bar that they belong to. Unseen sorts them out.
            visible = ui.CreateAndCondition(ui.ControlViewCondition(),
                ui.CreateOrCondition(ui.CreatePropertyCondition(Uia.Offscreen, false), ui.CreatePropertyCondition(Uia.ControlType, Uia.MenuItem)));
            deep = Request(7);
            lean = Request(7, false);
            flat = Request(1);
            parents = ui.CreateTreeWalker(ui.ControlViewCondition());
            return "";
        }

        /// Everything about the controls comes in one answer: with a filter, the program itself leaves out what cannot be seen.
        static ICacheRequest Request(int scope, bool rare = true)
        {
            ICacheRequest request = ui.CreateCacheRequest();
            foreach (int property in new[]
            {
                Uia.RuntimeId, Uia.Rectangle, Uia.ControlType, Uia.Name, Uia.Focused, Uia.Enabled, Uia.ClassName, Uia.Help, Uia.Password, Uia.Handle,
                Uia.Accelerator, Uia.AccessKey,
                Uia.Offscreen, Uia.Framework, Uia.CanExpand, Uia.IsGridItem, Uia.CanInvoke, Uia.IsRange, Uia.CanScroll, Uia.CanSelect, Uia.HasText,
                Uia.CanToggle, Uia.HasValue, Uia.Value, Uia.ReadOnly, Uia.Range, Uia.Expanded, Uia.Selected, Uia.Toggled, Uia.Description,
            }) request.AddProperty(property);
            if (rare) foreach (int property in Rare) request.AddProperty(property);
            request.SetTreeScope(scope);
            request.SetTreeFilter(visible);
            return request;
        }

        // Looking -----------------------------------------------------------------------------------------------------------------

        /// Some programs answer a press only when everything is over that it has started. While a dialog is open because of it, Windows lets the
        /// process that pressed read nothing of that program (“deaf”). A new process can, by another way that Windows takes after two time limits.
        public static void Hurry() { hurry = true; }

        public static Answer Look(Map q)
        {
            if (Desk.IsLocked()) throw Desk.Locked();
            IntPtr now = Win.GetForegroundWindow();
            Answer answer = Once(q);
            // Windows lists a question among the controls of the window that asks it. One that came up meanwhile would be taken for a part of that.
            return Win.GetForegroundWindow() == now ? answer : Once(q);
        }

        static Answer Once(Map q)
        {
            var clock = Stopwatch.StartNew();
            List<Window> all = Desk.Every();
            Window first = Desk.Front(all), front = q.Has("window") ? Asked(q.Window("window"), all) : first;       // front: what is looked at
            List<IntPtr> popups = front == null ? new List<IntPtr>() : Desk.Popups(front, all);
            var found = new List<Thing>();
            bool readable = front != null && !front.Private, cut = false;
            string stuck = readable && !Desk.Answers(front.Handle, 700) ? front.Title : "";
            bool late = readable && Hand.Late != 0 && Hand.Late == Win.Process(front.Handle);
            if (readable && stuck == "")
            {
                ui.SetConnectionTimeout(hurry || late ? 200u : 1500u);
                // On a thread of its own, because some programs hold up a question in spite of every time limit.
                var reading = Task.Run(() => Controls(front, popups, all));
                try
                {
                    if (reading.Wait(Limit + 1500)) { found = reading.Result.Item1; cut = reading.Result.Item2; }
                    else stuck = front.Title;
                }
                catch (AggregateException e)
                {
                    Refused why = Program.Reason(e.InnerException);
                    if (why.Kind == "timeout") cut = true; else if (why.Kind != "gone") throw why;
                }
            }
            if (found.Count > 0 && clock.ElapsedMilliseconds < 350) hurry = false;
            last = found;
            if (!readable) page = null;
            about = readable ? front.Handle : IntPtr.Zero;
            if (known.Count > 5000) known.Clear();
            foreach (Thing t in found) known[t.Key] = t;

            int limit = q.Int("limit", 300);
            var answer = new Answer
            {
                { "windows", all.OrderByDescending(w => w == first).Select(w => Told(w, w == first)).ToList() },
                { "elements", found.Take(limit).Select(t => t.Told()).ToList() },
                { "cut", cut || found.Count > limit },
                { "stuck", stuck },
                { "deaf", cut && found.Count == 0 && late },
            };
            Camera.Add(answer, front, popups, stuck != "", q.Int("picture"), q.Flag("whole"), q.List("part").Select(Convert.ToInt32).ToArray());
            return answer;
        }

        /// A window that was asked for by its id, whether or not it is in front.
        static Window Asked(IntPtr window, List<Window> all)
        {
            Pane there = Win.IsWindow(window) ? Desk.Told(window, IntPtr.Zero) : null;
            if (there == null) throw new Refused("gone", "This window is not open any more.");
            return all.Find(w => w.Handle == window) ?? new Window { Handle = window, Title = there.Title, App = there.App, Box = there.Box,
                Private = there.Private, Minimised = Win.IsIconic(window), Own = Desk.IsOwn(window) };
        }

        static Answer Told(Window w, bool front)
        {
            return new Answer { { "id", w.Handle.ToInt64().ToString() }, { "title", w.Private ? "private" : w.Title }, { "app", w.App },
                { "box", Desk.Numbers(w.Covered ? Rectangle.Empty : w.Box) },
                                { "front", front }, { "own", w.Own } };
        }

        static Tuple<List<Thing>, bool> Controls(Window front, List<IntPtr> popups, List<Window> all)
        {
            var clock = Stopwatch.StartNew();
            var reader = new Reader(Desk.Monitor(front.Box).Item2);
            bool cut = false;
            // While a dialog is open, what lies behind it cannot be used.
            Node root = popups.Count == 0 || Win.IsWindowEnabled(front.Handle) ? Tree(front.Handle, clock, ref cut) : null;
            foreach (IntPtr popup in popups)
            {
                string title = Desk.Called(popup);
                try { reader.Read(Tree(popup, clock, ref cut), popup, title, title, true, Rectangle.Empty, root); }
                catch (COMException e) { if (Program.Reason(e).Kind != "gone") throw; }      // it was closed in this moment
            }
            if (root != null)
            {
                // A browser describes its page only after somebody has asked for the first time, and needs a moment for it.
                bool page = !Win.Class(front.Handle).StartsWith("Chrome_WidgetWin") || HasPage(root);
                while (!page && !woken.ContainsKey(front.Handle) && clock.ElapsedMilliseconds < 1500)
                {
                    Thread.Sleep(70);
                    root = Tree(front.Handle, clock, ref cut);
                    page = HasPage(root);
                }
                woken[front.Handle] = true;
                cut |= !page;
                Eyes.page = root.All().Where(n => n.Type == Uia.Document && n.Is(Uia.HasText))
                    .OrderByDescending(n => (long)n.Box.Width * n.Box.Height).FirstOrDefault();
                reader.Read(root, front.Handle, front.Title, "", false, Rectangle.Empty);
            }
            foreach (Window w in Desk.Behind(front, all)) reader.Read(Tree(w.Handle, clock, ref cut), w.Handle, w.Title, w.Title, false, front.Box);
            ui.SetTransactionTimeout(3000);
            return Tuple.Create(reader.Things(), cut);
        }

        /// Whether this is the page itself, or one that has the same element (it was read again).
        public static bool IsPage(Node n) { return page != null && (n == page || n.Key == page.Key); }

        static bool HasPage(Node root)
        {
            return root.All().Any(n => n.Type == Uia.Document && (n.Kids.Count > 0 || n.Is(Uia.HasText) && n.Text(Uia.Name) != ""));
        }

        /// The visible controls of a window. One that has taken too long before is read level by level, until the time is up.
        static Node Tree(IntPtr window, Stopwatch clock, ref bool cut)
        {
            int left = Limit - (int)clock.ElapsedMilliseconds;
            if (!slow.Contains(window))
            {
                ui.SetTransactionTimeout((uint)Math.Max(200, Math.Min(left, 1500)));
                bool wpf = Win.Class(window).StartsWith("HwndWrapper") && Win.GetWindow(window, 5) == IntPtr.Zero;      // and nothing else inside
                for (int turn = 0; turn < 4; turn++)
                    try { return new Node(ui.ElementFromHandleBuildCache(window, wpf ? lean : deep), true, wpf); }
                    catch (Exception e)
                    {
                        string kind = Program.Reason(e).Kind;
                        if (kind == "timeout") { slow.Add(window); break; }
                        if (kind != "failed") throw;
                        Thread.Sleep(60);       // the window is changing: Paint while its toolbar folds up
                    }
            }
            ui.SetTransactionTimeout(500);
            var root = new Node(ui.ElementFromHandleBuildCache(window, flat), false);
            cut |= !Grow(root, clock);
            return root;
        }

        static bool Grow(Node n, Stopwatch clock)
        {
            if (n.Type == Uia.Text || n.Type == Uia.Image || n.Type == Uia.Edit || n.Type == Uia.ScrollBar) return true;
            if (clock.ElapsedMilliseconds > Limit) return false;
            bool all = true;
            try
            {
                IElements kids = n.Element.FindAllBuildCache(2, visible, flat);
                for (int i = 0, count = kids.Length(); i < count; i++) n.Add(new Node(kids.GetElement(i), false));
            }
            catch (Exception e) { Refused why = Program.Reason(e); if (why.Kind != "timeout" && why.Kind != "gone") throw; return false; }
            foreach (Node kid in n.Kids) all &= Grow(kid, clock);
            return all;
        }

        // One control -------------------------------------------------------------------------------------------------------------

        public static Answer Reread(Map q)
        {
            Thing old, now = known.TryGetValue(q.Text("key"), out old) ? Again(old) : null;
            return new Answer { { "element", now == null ? null : now.Told() } };
        }

        /// The control of a key as it is right now.
        public static Thing Get(string key)
        {
            Thing old, now = known.TryGetValue(key, out old) ? Again(old) : null;
            if (now == null) throw new Refused("gone", "This control is not there any more.");
            return now;
        }

        /// The entry of a menu can be seen when an open menu of the window lies at its place, whatever is said about it.
        public static bool Unseen(Node n, IntPtr window)
        {
            if (!n.Is(Uia.Offscreen)) return false;
            IntPtr there = n.Type != Uia.MenuItem ? window
                : Desk.Root(Win.WindowFromPoint(new Point(n.Box.X + n.Box.Width / 2, n.Box.Y + n.Box.Height / 2)));
            return there == window || !Desk.Belongs(there, window);
        }

        /// What the program itself calls the label of a control, or null. Only for the few that need it, and no more once an answer took long.
        public static Node Labelled(Node n, IntPtr window)
        {
            if (unlabelled.Contains(window)) return null;
            var clock = Stopwatch.StartNew();
            try
            {
                var label = n.Element.GetCurrentPropertyValue(Uia.LabeledBy) as IElement;
                return label == null ? null : new Node(label.BuildUpdatedCache(flat), false);
            }
            catch (COMException) { return null; }       // it was closed or changed in this moment, or the program hangs
            finally { if (clock.ElapsedMilliseconds > 200) unlabelled.Add(window); }
        }

        /// The toolkit that a window is made with, such as “Win32”. Parts of a control that have no window of their own do not say it.
        public static string Toolkit(IntPtr window) { return new Node(ui.ElementFromHandleBuildCache(window, flat), false).Text(Uia.Framework); }

        /// Null when it is gone or out of sight.
        static Thing Again(Thing old)
        {
            Node n;
            try { n = new Node(old.Node.Element.BuildUpdatedCache(deep)); }
            catch (Exception e)
            {
                Refused why = Program.Reason(e);
                if (why.Kind == "timeout") throw why;
                return null;
            }
            if (n.Box.Width < 3 || n.Box.Height < 3 || Unseen(n, old.Window)) return null;
            Rectangle inside = n.Box == old.Node.Box ? old.Box : Rectangle.Intersect(n.Box, Desk.Frame(old.Window));
            var now = new Thing { Key = old.Key, Role = old.Role, Place = old.Place, Window = old.Window, Node = n,
                Box = inside.Width > 2 && inside.Height > 2 ? inside : n.Box, Given = old.Given };
            Reader.Fill(now);
            if (old.Given && (old.Role != "text" || n.Name == old.Node.Name)) now.Name = old.Name;
            return now;
        }

        /// The whole text of a control, also what is out of view. Without a control: of the page or document that the window of the last look is
        /// about. `missing` says what of it lies beyond the limit: the end, or in a terminal the start.
        public static Answer Text(Map q)
        {
            int most = q.Int("limit", 40000);
            Thing t = q.Text("key") == "" ? null : Get(q.Text("key"));
            Node n = t == null ? page : t.Edit ?? t.Node;
            if (n == null || t != null && t.Role == "password") return new Answer { { "text", "" }, { "missing", "" } };
            string whole = n.Is(Uia.HasValue) && n.Type != Uia.Document ? n.Text(Uia.Value) : "";
            var text = whole == "" && n.Is(Uia.HasText) ? n.Pattern<IText>(Uia.TextPattern) : null;
            bool end = t != null ? t.Role == "terminal" : n.Text(Uia.ClassName).StartsWith("TermControl") || Win.Class(about) == "ConsoleWindowClass";
            if (text != null) whole = text.DocumentRange().GetText(end ? -1 : most + 1);
            whole = Veil.Without(whole);
            if (end) whole = whole.TrimEnd();                   // the newest is above all the lines that nothing was written into yet
            bool cut = whole.Length > most;
            if (cut) whole = end ? whole.Substring(whole.Length - most) : whole.Substring(0, most);
            return new Answer { { "text", whole.Replace("\r\n", "\n").Replace('\r', '\n').Replace("\uFFFC", "").TrimEnd('\0') },
                { "missing", !cut ? "" : end ? "start" : "end" } };
        }

        public static Answer Under(Map q)
        {
            Thing found = At(new Point(q.Int("x"), q.Int("y")));
            return new Answer { { "element", found == null ? null : found.Told() } };
        }

        /// The control at a place. Where our own terminal lies above it, the last look knows what is behind.
        static Thing At(Point at)
        {
            IntPtr window = Desk.Root(Win.WindowFromPoint(at));
            if (window == IntPtr.Zero || Desk.IsOwn(window) || Desk.IsOurs(window))
            {
                Thing there = last.Where(t => t.Box.Contains(at)).OrderBy(t => t.Role == "text").ThenBy(t => (long)t.Box.Width * t.Box.Height)
                    .FirstOrDefault();
                return there == null ? null : Again(there);
            }
            if (Desk.IsPrivate(window)) throw Desk.LeftAlone();
            Thing text = null;
            var reader = new Reader(1);
            for (IElement e = ui.ElementFromPointBuildCache(at, deep); e != null; e = parents.GetParentElementBuildCache(e, deep))
            {
                var n = new Node(e);
                Thing old =
                    last.Find(t => t.Role != "text" && t.Node.Type == n.Type && (t.Key == n.Key || t.Node.Box == n.Box && t.Node.Name == n.Name));
                if (old != null) return Again(old);
                if (n.Type == Uia.Document || n.Type == Uia.Window) break;
                Thing one = reader.One(n, window);
                if (one != null && one.Role != "text") { known[one.Key] = one; return one; }
                text = text ?? one;
            }
            return text;
        }

        /// Whether nobody has asked this browser for its page yet. It then needs a moment longer.
        public static bool IsNew(IntPtr window) { return Win.Class(window).StartsWith("Chrome_WidgetWin") && !woken.ContainsKey(window); }

        /// What the program itself says lies at a place, or has the keyboard: the smallest control there that is more than a text. Null when it says
        /// nothing. Unlike At() it fetches no more than it needs, asks whatever window lies there, and knows nothing of the last look.
        public static Thing Named(IntPtr window, Point? place)
        {
            var clock = Stopwatch.StartNew();
            while (true)
            {
                Thing found = Climbed(window, place);
                bool wait = found == null && IsNew(window) && clock.ElapsedMilliseconds < 500;
                if (!wait) { woken[window] = true; return found; }
                Thread.Sleep(70);
            }
        }

        static Thing Climbed(IntPtr window, Point? place)
        {
            IElement e = place == null ? ui.GetFocusedElement() : ui.ElementFromPointBuildCache(place.Value, flat);
            if (e != null && place == null) e = e.BuildUpdatedCache(flat);
            var reader = new Reader(1);
            Thing text = null;
            int left = 60;              // so many controls inside others are fetched at most, to know what these are
            for (int up = 0; e != null && up < 15; up++, e = parents.GetParentElementBuildCache(e, flat))
            {
                var n = new Node(e, false);
                if (n.Type == Uia.Window) break;
                Inside(n, up == 0 ? 3 : 1, ref left);
                Thing one = reader.One(n, window);
                if (one != null && one.Role != "text") { known[one.Key] = one; return one; }
                text = text ?? one;
                if (n.Type == Uia.Document) break;
            }
            if (text != null) known[text.Key] = text;
            return text;
        }

        static void Inside(Node n, int levels, ref int left)
        {
            if (levels == 0 || left <= 0 || n.Type == Uia.Text || n.Type == Uia.Edit || n.Type == Uia.ScrollBar) return;
            IElements kids = n.Element.FindAllBuildCache(2, visible, flat);
            for (int i = 0, count = kids.Length(); i < count && left > 0; i++, left--) n.Add(new Node(kids.GetElement(i), false));
            foreach (Node kid in n.Kids) Inside(kid, levels - 1, ref left);
        }

        /// What scrolls at a place or around a control, or null when nothing there says that it does.
        public static Node Scroller(Thing from, Point at, bool across)
        {
            try
            {
                IElement e = from != null ? from.Node.Element.BuildUpdatedCache(flat) : ui.ElementFromPointBuildCache(at, flat);
                for (; e != null; e = parents.GetParentElementBuildCache(e, flat))
                {
                    var n = new Node(e, false);
                    var bar = n.Is(Uia.CanScroll) ? n.Pattern<IScroll>(Uia.ScrollPattern) : null;
                    if (bar != null && (across ? bar.Across() : bar.Down()) != 0) return n;
                }
            }
            catch (COMException) { }
            return null;
        }

        // Waiting -----------------------------------------------------------------------------------------------------------------

        /// Until the front window has stopped changing.
        public static Answer Settle(Map q)
        {
            double least = q.Number("least", 0.1), most = q.Number("most", 2);
            var clock = Stopwatch.StartNew();
            double quiet = 0;           // when it last changed
            Tuple<IntPtr, byte[]> before = Camera.Glance();
            while (true)
            {
                Thread.Sleep(40);
                Tuple<IntPtr, byte[]> now = Camera.Glance();
                bool busy = now.Item1 != IntPtr.Zero && (!Desk.Answers(now.Item1, 100) || Desk.IsHollow(now.Item1));
                if (busy || now.Item1 != before.Item1 || Camera.Differ(before.Item2, now.Item2)) quiet = clock.Elapsed.TotalSeconds;
                before = now;
                double passed = clock.Elapsed.TotalSeconds;
                if (passed - quiet >= least && passed >= least) return new Answer { { "still", true } };
                if (passed >= most) return new Answer { { "still", false } };
            }
        }
    }

    /// Pictures of windows and monitors.
    static class Camera
    {
        const int Across = 64, Down = 40;

        public static void Add(Answer answer, Window front, List<IntPtr> popups, bool stuck, int longest, bool whole, int[] part)
        {
            Rectangle area = front == null || front.Box.IsEmpty ? Rectangle.Empty : front.Box;
            byte[] looks = new byte[0];
            try
            {
                if (front != null && !front.Private && !area.IsEmpty)
                    using (Bitmap window = Window(front, popups, stuck, out area))
                    {
                        looks = Grey(window);
                        if (longest > 0 && !whole)
                            using (Bitmap cut = Cut(window, area, part)) Encode(answer, cut ?? window, longest);
                    }
                if (whole && longest > 0)
                    using (Bitmap monitor = Monitor(front, popups, stuck, out area)) Encode(answer, monitor, longest);
            }
            catch (Win32Exception) { }      // the controls are known all the same
            answer["area"] = Desk.Numbers(area);
            answer["looks"] = Convert.ToBase64String(looks);
        }

        /// What a place of the screen shows of a picture of `area`: of a drawing program the sheet alone. Null without a place, or when too little of
        /// it is left.
        static Bitmap Cut(Bitmap picture, Rectangle area, int[] part)
        {
            if (part.Length != 4) return null;
            Rectangle box = Rectangle.Intersect(area, new Rectangle(part[0], part[1], part[2], part[3]));
            box.Offset(-area.X, -area.Y);
            box.Intersect(new Rectangle(Point.Empty, picture.Size));
            return box.Width < 60 || box.Height < 60 ? null : picture.Clone(box, picture.PixelFormat);
        }

        /// The front window with its open menus, or only a part of it, also where something else lies above it.
        static Bitmap Window(Window front, List<IntPtr> popups, bool stuck, out Rectangle area, Rectangle? part = null)
        {
            List<IntPtr> parts = popups.Where(p => !Desk.Frame(p).IsEmpty).Reverse().ToList();
            parts.Insert(0, front.Handle);
            area = Rectangle.Intersect(parts.Select(Desk.Frame).Aggregate(Rectangle.Union), SystemInformation());
            if (part != null) area = Rectangle.Intersect(area, part.Value);
            Bitmap seen = null;
            if (stuck || Desk.Above(front.Handle, popups, area).Count == 0)
                try { seen = Screen(area); }
                catch (Win32Exception) { if (stuck) throw; }    // there is no picture of a screen that is not shown, but a window can draw itself
            if (seen != null)
            {
                using (Graphics g = Graphics.FromImage(seen)) using (var others = new Region(area))
                {
                    // Other windows show beside it, where a menu sticks out, and above one that hangs. One may also have come up in this very moment.
                    foreach (IntPtr one in parts) others.Exclude(Desk.Frame(one));
                    foreach (Rectangle above in Desk.Above(front.Handle, popups, area)) others.Union(above);
                    others.Translate(-area.X, -area.Y);
                    g.FillRegion(Brushes.LightGray, others);
                }
                return seen;
            }
            var picture = new Bitmap(area.Width, area.Height, PixelFormat.Format32bppRgb);
            using (Graphics g = Graphics.FromImage(picture))
            {
                g.Clear(Color.LightGray);
                foreach (IntPtr one in parts) Print(one, g, area);
            }
            return picture;
        }

        /// Asks a window to draw itself, wherever it is.
        static void Print(IntPtr window, Graphics onto, Rectangle area)
        {
            Rect whole;
            Win.GetWindowRect(window, out whole);
            Rectangle box = whole.Box, frame = Desk.Frame(window);
            if (box.IsEmpty) return;
            using (var own = new Bitmap(box.Width, box.Height, PixelFormat.Format32bppRgb))
            {
                using (Graphics g = Graphics.FromImage(own))
                {
                    IntPtr dc = g.GetHdc();
                    try { Win.PrintWindow(window, dc, 2); }
                    finally { g.ReleaseHdc(dc); }
                }
                onto.DrawImage(own, new Rectangle(frame.X - area.X, frame.Y - area.Y, frame.Width, frame.Height),
                    new Rectangle(frame.X - box.X, frame.Y - box.Y, frame.Width, frame.Height), GraphicsUnit.Pixel);
            }
        }

        static Bitmap Monitor(Window front, List<IntPtr> popups, bool stuck, out Rectangle area)
        {
            area = Desk.Monitor(front == null ? Rectangle.Empty : front.Box).Item1;
            Bitmap picture = Screen(area);
            List<Window> all = Desk.Every();        // as they are now, because a private one may have come up in this very moment
            using (Graphics g = Graphics.FromImage(picture))
            {
                // What must stay private is painted over, except where another window hides it anyway.
                foreach (Window w in all.Where(w => w.Private && !w.Minimised))
                    using (var region = new Region(w.Box))
                    {
                        foreach (Window above in all.TakeWhile(a => a != w).Where(a => !a.Private && !a.Minimised)) region.Exclude(above.Box);
                        region.Translate(-area.X, -area.Y);
                        g.FillRegion(Brushes.Gray, region);
                    }
                Rectangle part;
                if (front != null && !front.Private && !stuck && Desk.Above(front.Handle, popups, front.Box).Count > 0)
                    using (Bitmap window = Window(front, popups, false, out part))
                        g.DrawImage(window, part.X - area.X, part.Y - area.Y, part.Width, part.Height);
            }
            return picture;
        }

        static Rectangle SystemInformation() { return Desk.Monitors().Select(m => m.Item1).Aggregate(Rectangle.Union); }

        static Bitmap Screen(Rectangle area)
        {
            var picture = new Bitmap(Math.Max(1, area.Width), Math.Max(1, area.Height), PixelFormat.Format32bppRgb);
            using (Board.Hidden()) using (Graphics g = Graphics.FromImage(picture)) g.CopyFromScreen(area.Location, Point.Empty, area.Size);
            return picture;
        }

        static void Encode(Answer answer, Bitmap picture, int longest)
        {
            double scale = Math.Min(1, (double)longest / Math.Max(picture.Width, picture.Height));
            var size = new Size(Math.Max(1, (int)Math.Round(picture.Width * scale)), Math.Max(1, (int)Math.Round(picture.Height * scale)));
            using (var small = new Bitmap(size.Width, size.Height, PixelFormat.Format24bppRgb))
            using (var data = new MemoryStream())
            using (var quality = new EncoderParameters(1))
            {
                using (Graphics g = Graphics.FromImage(small))
                {
                    g.InterpolationMode = InterpolationMode.HighQualityBicubic;
                    g.PixelOffsetMode = PixelOffsetMode.HighQuality;
                    g.DrawImage(picture, 0, 0, size.Width, size.Height);
                }
                quality.Param[0] = new EncoderParameter(Encoder.Quality, 85L);
                small.Save(data, ImageCodecInfo.GetImageEncoders().First(c => c.MimeType == "image/jpeg"), quality);
                answer["picture"] = Convert.ToBase64String(data.ToArray());
                answer["size"] = new[] { size.Width, size.Height };
            }
        }

        /// The average brightness of 64 × 40 fields.
        static byte[] Grey(Bitmap picture)
        {
            int width = picture.Width, height = picture.Height;
            var sums = new long[Across * Down];
            var counts = new int[Across * Down];
            var row = new int[width];
            BitmapData data = picture.LockBits(new Rectangle(0, 0, width, height), ImageLockMode.ReadOnly, PixelFormat.Format32bppRgb);
            try
            {
                for (int y = 0; y < height; y++)
                {
                    Marshal.Copy(data.Scan0 + y * data.Stride, row, 0, width);
                    int line = y * Down / height * Across;
                    for (int x = 0; x < width; x++)
                    {
                        int pixel = row[x], field = line + x * Across / width;
                        sums[field] += (pixel >> 16 & 255) * 3 + (pixel >> 8 & 255) * 6 + (pixel & 255);
                        counts[field]++;
                    }
                }
            }
            finally { picture.UnlockBits(data); }
            return sums.Select((sum, i) => (byte)(counts[i] == 0 ? 0 : sum / 10 / counts[i])).ToArray();
        }

        // Comparing ---------------------------------------------------------------------------------------------------------------

        const int Most = 8, Unlike = 24;        // so many pictures are kept; so far apart is a pixel that has changed

        /// How a part of a window looked, as one number for each pixel.
        class Shot
        {
            public int Number;
            public IntPtr Window;
            public Rectangle Frame, Box;        // the whole window, and the part
            public Size Grid;                   // the part is told in this many columns and rows
            public int[] Pixels;

            /// The pixels of one cell: from the first of them to the one after the last.
            public Rectangle Cell(int column, int row)
            {
                int left = column * Box.Width / Grid.Width, top = row * Box.Height / Grid.Height;
                return Rectangle.FromLTRB(left, top, Math.Max(left + 1, (column + 1) * Box.Width / Grid.Width),
                    Math.Max(top + 1, (row + 1) * Box.Height / Grid.Height));
            }
        }

        static readonly List<Shot> shots = new List<Shot>();
        static int taken;

        /// The front window alone, without its menus. `before`: the same part of the same window at the same place, or it cannot be compared.
        static Shot Take(Rectangle part, Shot before = null)
        {
            if (Desk.IsLocked()) throw Desk.Locked();
            Window front = Desk.Front(Desk.Every());
            if (front == null) throw new Refused("gone", "No window is open.");
            if (front.Private) throw Desk.LeftAlone();
            if (before != null && front.Handle != before.Window) throw new Refused("moved", "Another window came to the front.");
            if (before != null && front.Box != before.Frame) throw new Refused("moved", "The window is at another place now.");
            var now = new Shot { Window = front.Handle, Frame = front.Box };
            if (Rectangle.Intersect(part, front.Box).IsEmpty) throw new Refused("gone", "This place is not on the screen.");
            using (Bitmap picture = Window(front, new List<IntPtr>(), !Desk.Answers(front.Handle, 300), out now.Box, part))
            {
                if (now.Box.IsEmpty) throw new Refused("gone", "This place is not on the screen.");
                int width = picture.Width, height = picture.Height;
                now.Pixels = new int[width * height];
                BitmapData data = picture.LockBits(new Rectangle(0, 0, width, height), ImageLockMode.ReadOnly, PixelFormat.Format32bppRgb);
                try { for (int y = 0; y < height; y++) Marshal.Copy(data.Scan0 + y * data.Stride, now.Pixels, y * width, width); }
                finally { picture.UnlockBits(data); }
            }
            return now;
        }

        /// Keeps how a part of the front window looks now, and tells for each cell its colour and how plain it is.
        public static Answer Snap(Map q)
        {
            object[] part = q.List("box");
            Shot now = Take(new Rectangle(Map.At(part), new Size(Map.At(part.Skip(2).ToArray()))));
            Point grid = q.Has("grid") ? q.Place("grid") : new Point(48, 32);
            now.Grid = new Size(Math.Max(1, Math.Min(now.Box.Width, grid.X)), Math.Max(1, Math.Min(now.Box.Height, grid.Y)));
            now.Number = ++taken;
            var busy = new byte[now.Grid.Width * now.Grid.Height];
            var mean = new byte[busy.Length * 3];
            for (int i = 0; i < busy.Length; i++)
            {
                Rectangle cell = now.Cell(i % now.Grid.Width, i / now.Grid.Width);
                int least0 = 255, least1 = 255, least2 = 255, most0 = 0, most1 = 0, most2 = 0;
                long sum0 = 0, sum1 = 0, sum2 = 0;
                for (int y = cell.Top; y < cell.Bottom; y++)
                    for (int at = y * now.Box.Width + cell.Left, end = at + cell.Width; at < end; at++)
                    {
                        int pixel = now.Pixels[at], red = pixel >> 16 & 255, green = pixel >> 8 & 255, blue = pixel & 255;
                        sum0 += red; sum1 += green; sum2 += blue;
                        if (red < least0) least0 = red;
                        if (red > most0) most0 = red;
                        if (green < least1) least1 = green;
                        if (green > most1) most1 = green;
                        if (blue < least2) least2 = blue;
                        if (blue > most2) most2 = blue;
                    }
                int count = cell.Width * cell.Height;
                busy[i] = (byte)Math.Max(most0 - least0, Math.Max(most1 - least1, most2 - least2));
                mean[i * 3] = (byte)((sum0 + count / 2) / count);
                mean[i * 3 + 1] = (byte)((sum1 + count / 2) / count);
                mean[i * 3 + 2] = (byte)((sum2 + count / 2) / count);
            }
            shots.Add(now);
            if (shots.Count > Most) shots.RemoveAt(0);
            return new Answer { { "snap", now.Number }, { "box", Desk.Numbers(now.Box) }, { "grid", new[] { now.Grid.Width, now.Grid.Height } },
                { "busy", Convert.ToBase64String(busy) }, { "mean", Convert.ToBase64String(mean) } };
        }

        static bool Unlikely(int a, int b)
        {
            return a != b && (Math.Abs((a >> 16 & 255) - (b >> 16 & 255)) > Unlike || Math.Abs((a >> 8 & 255) - (b >> 8 & 255)) > Unlike
                || Math.Abs((a & 255) - (b & 255)) > Unlike);
        }

        /// What is different from a picture that was kept.
        public static Answer Compare(Map q)
        {
            int number = q.Int("snap"), near = q.Int("near", 4);
            Shot old = shots.Find(s => s.Number == number);
            if (old == null) throw new Refused("gone", "This picture is not kept any more.");
            Shot now = Take(old.Box, old);
            int width = old.Box.Width, height = old.Box.Height, columns = old.Grid.Width, all = 0, left = width, top = height, right = 0, bottom = 0;
            var cells = new byte[columns * old.Grid.Height];
            for (int i = 0; i < cells.Length; i++)
            {
                Rectangle cell = old.Cell(i % columns, i / columns);
                int count = 0;
                for (int y = cell.Top; y < cell.Bottom; y++)
                    for (int x = cell.Left, row = y * width; x < cell.Right; x++)
                        if (Unlikely(old.Pixels[row + x], now.Pixels[row + x]))
                        {
                            count++;
                            left = Math.Min(left, x);
                            right = Math.Max(right, x + 1);
                            top = Math.Min(top, y);
                            bottom = Math.Max(bottom, y + 1);
                        }
                all += count;
                cells[i] = (byte)Math.Ceiling(255.0 * count / (cell.Width * cell.Height));
            }
            Func<Point, bool> changed = delegate(Point at)
            {
                int x = at.X - old.Box.X, y = at.Y - old.Box.Y;
                for (int v = Math.Max(0, y - near); v <= Math.Min(height - 1, y + near); v++)
                    for (int u = Math.Max(0, x - near); u <= Math.Min(width - 1, x + near); u++)
                        if ((u - x) * (u - x) + (v - y) * (v - y) <= near * near && Unlikely(old.Pixels[v * width + u], now.Pixels[v * width + u]))
                            return true;
                return false;
            };
            return new Answer
            {
                { "box", all == 0 ? null : Desk.Numbers(new Rectangle(old.Box.X + left, old.Box.Y + top, right - left, bottom - top)) },
                { "share", (double)all / (width * height) },
                { "points", string.Concat(q.List("points").Select(at => changed(Map.At(at)) ? "1" : "0")) },
                { "cells", Convert.ToBase64String(cells) },
            };
        }

        /// The front window right now, only to notice that it changes.
        public static Tuple<IntPtr, byte[]> Glance()
        {
            Window front = Desk.Front(Desk.Every());
            if (front == null) return Tuple.Create(IntPtr.Zero, new byte[0]);
            if (front.Private || front.Box.IsEmpty || !Desk.Answers(front.Handle, 100)) return Tuple.Create(front.Handle, new byte[0]);
            Rectangle area;
            try { using (Bitmap picture = Window(front, new List<IntPtr>(), false, out area)) return Tuple.Create(front.Handle, Grey(picture)); }
            catch (Win32Exception) { return Tuple.Create(front.Handle, new byte[0]); }
        }

        /// More than a blinking caret or a small turning wheel.
        public static bool Differ(byte[] a, byte[] b) { return a.Length != b.Length || a.Zip(b, (x, y) => Math.Abs(x - y) > 5 ? 1 : 0).Sum() > 3; }
    }
}
