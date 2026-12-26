// Working in a window that lies behind those of the owner, who goes on with their mouse, their keyboard and the window in front. A press is asked of
// the program itself, or comes to the control as a window message. Nothing in this file makes input, moves the pointer or brings a window to the
// front. When a program does so by itself, it is told.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Threading.Tasks;

namespace Air
{
    static partial class Eyes
    {
        /// What lies at a place of a window, or has the keyboard in it, whatever covers that window: its own tree is searched, because Windows only
        /// answers for what lies on top of the screen. The names and roles are made as in Named(). Null when the program says nothing.
        public static Thing Within(IntPtr window, Point? place, IntPtr owner)
        {
            Thing entry = place != null && owner != IntPtr.Zero ? Entry(owner, place.Value) : null;
            if (entry != null) { known[entry.Key] = entry; return entry; }
            bool cut = false, menu = Win.Class(window) == "#32768";
            var clock = Stopwatch.StartNew();
            ui.SetConnectionTimeout(1500);
            Node root = Tree(window, clock, ref cut);
            // A browser describes its page only after somebody has asked for the first time.
            while (IsNew(window) && !HasPage(root) && clock.ElapsedMilliseconds < 1200) { Thread.Sleep(70); root = Tree(window, clock, ref cut); }
            woken[window] = true;
            IntPtr focus = place == null ? Win.Keyboard(window) : IntPtr.Zero;
            var there = root.All().Where(n => menu || !n.Is(Uia.Offscreen));
            Node found = place != null ? there.Where(n => n.Box.Contains(place.Value)).Reverse().OrderBy(n => (long)n.Box.Width * n.Box.Height).FirstOrDefault()
                : there.LastOrDefault(n => n.Is(Uia.Focused) && Holds(n, focus))
                    ?? there.FirstOrDefault(n => focus != IntPtr.Zero && focus != window && n.Number(Uia.Handle) == focus.ToInt32());
            var reader = new Reader(1);
            Thing text = null;
            for (Node n = found; n != null && n.Type != Uia.Window; n = n.Parent)
            {
                Thing one = reader.One(n, window);
                if (one != null && one.Role != "text") { known[one.Key] = one; return one; }
                text = text ?? one;
                if (n.Type == Uia.Document) break;
            }
            if (text != null) known[text.Key] = text;
            return text;
        }

        /// The entry of an open list or menu. Its window often tells nothing about it, or only a copy that cannot be chosen: the window that has opened
        /// it knows. Only what belongs to a list that opens, because something else can lie below it.
        static Thing Entry(IntPtr owner, Point place)
        {
            bool cut = false;
            foreach (Node n in Tree(owner, Stopwatch.StartNew(), ref cut).All().Reverse())
            {
                if (n.Type != Uia.ListItem && n.Type != Uia.MenuItem || !n.Box.Contains(place)) continue;
                for (Node up = n.Parent; up != null; up = up.Parent)
                    if (up.Type == Uia.ComboBox || up.Type == Uia.MenuItem) return new Reader(1).One(n, owner);
            }
            return null;
        }

        /// Whether the keyboard can really be there. Some controls go on saying that they have it after it has moved to another one.
        static bool Holds(Node n, IntPtr focus)
        {
            while (n != null && n.Number(Uia.Handle) == 0) n = n.Parent;
            if (n == null || focus == IntPtr.Zero) return true;
            var own = new IntPtr(n.Number(Uia.Handle));
            for (IntPtr one = focus; one != IntPtr.Zero; one = Win.GetAncestor(one, 1)) if (one == own) return true;
            return false;
        }
    }

    static class Behind
    {
        const int Recent = 3;           // seconds after which a window that the owner has used counts as left
        const int Unlike = 24;          // so far apart is a pixel that has changed
        static Kept last;               // the picture that the next one is compared with
        static int taken;

        class Kept
        {
            public int Number;
            public IntPtr Window;
            public List<Pane> Parts;
            public Copy Picture;
            public bool Missing;        // a part of it did not draw itself
        }

        // Which windows can be used -----------------------------------------------------------------------------------------------

        /// The window with what it has opened, the highest first. Refused when nobody may look at it or nothing of it can be seen.
        static List<Pane> Parts(IntPtr window)
        {
            if (Desk.IsLocked()) throw Desk.Locked();
            Hand.Allowed(window);
            Pane one = Desk.Told(window, IntPtr.Zero);
            if (one == null) throw new Refused("gone", "This window is not open any more.");
            if (one.Kind != "window") throw new Refused("unsupported", "Only the window of a program can be used from behind.");
            if (Win.IsIconic(window)) throw new Refused("unsupported", "This window is minimised, and then it shows nothing and takes nothing from behind.");
            return Desk.Parts(window);
        }

        /// The owner comes first: where they work themselves, nobody else does. Why this is so now, or "".
        static string Theirs(IntPtr window)
        {
            if (Desk.Belongs(Desk.Keyboard(), window)) return "This window is in front, so it belongs to the owner now.";
            object[] click = Owner.Clicked() as object[];
            bool pressed = click != null && Convert.ToDouble(click[2]) < Recent && Desk.Belongs(Desk.At((int)click[0], (int)click[1]), window);
            return pressed || Desk.Left(window) < Recent ? "The owner has used this window in the last seconds." : "";
        }

        static void Check() { if (Hand.IsStopped) throw new Refused("stopped", "The work was stopped."); }

        // Looking -----------------------------------------------------------------------------------------------------------------

        /// The window alone, with its menus and dialogs, as it draws itself. With `since`, the number of the picture before, it is waited up to
        /// `change` seconds for something to change, and then until it rests, and `changed` says whether something did.
        public static Answer Look(Map q)
        {
            IntPtr window = q.Window("window");
            var clock = Stopwatch.StartNew();
            double change = q.Number("change"), most = q.Number("most", 2);
            Kept before = last != null && last.Number == q.Int("since") && last.Window == window ? last : null;
            int longest = q.Int("longest");
            List<Pane> parts = Parts(window);
            var answer = new Answer();
            if (longest > 0)
            {
                Kept now = Take(window, parts);
                bool changed = before != null && Differ(before, now), still = before == null;
                while (!(changed ? still : clock.Elapsed.TotalSeconds >= change) && clock.Elapsed.TotalSeconds < most)
                {
                    Thread.Sleep(60);
                    Check();
                    Kept next = Take(window, Parts(window));
                    still = !Differ(now, next);
                    changed |= before != null && Differ(before, next);
                    now.Picture.Dispose();
                    now = next;
                }
                if (last != null) last.Picture.Dispose();
                last = now;
                parts = now.Parts;
                See.Sight.Ask(parts);       // not before: a program that answers questions draws later, and would seem to be at rest
                foreach (var one in See.Alone(now.Picture, longest, parts)) answer[one.Key] = one.Value;
                if (now.Missing) answer["blank"] = true;
                answer["number"] = now.Number = ++taken;
                answer["changed"] = changed;
            }
            IntPtr front = Desk.Keyboard();
            answer["area"] = Desk.Numbers(Around(parts));
            answer["panes"] = parts.Select(p => p.Told(IntPtr.Zero)).ToList();
            answer["taken"] = Desk.Belongs(front, window);
            answer["theirs"] = Theirs(window);
            answer["above"] = Desk.Order(parts[0].Handle, front) && parts[0].Box.IntersectsWith(Desk.Frame(front));
            return answer;
        }

        static Rectangle Around(List<Pane> parts) { return parts.Select(p => p.Box).Aggregate(Rectangle.Union); }

        static Kept Take(IntPtr window, List<Pane> parts)
        {
            Rectangle area = Around(parts);
            var picture = new Copy(area);
            using (var all = new Region(area))
                return new Kept { Window = window, Parts = parts, Picture = picture, Missing = See.Sight.Fill(picture, parts, all).Count > 0 };
        }

        /// Whether something else is seen than before. A caret that blinks is not.
        static bool Differ(Kept a, Kept b)
        {
            if (!a.Parts.Select(p => p.Handle).SequenceEqual(b.Parts.Select(p => p.Handle)) || a.Picture.Area.Size != b.Picture.Area.Size) return true;
            int width = a.Picture.Area.Width, height = a.Picture.Area.Height, left = width, right = -1, top = height, bottom = -1;
            var one = new int[width];
            var two = new int[width];
            for (int y = 0; y < height; y++)
            {
                IntPtr from = a.Picture.Bits + y * a.Picture.Stride, to = b.Picture.Bits + y * b.Picture.Stride;
                if (Win.Differ(from, to, new UIntPtr((uint)a.Picture.Stride)) == 0) continue;
                Marshal.Copy(from, one, 0, width);
                Marshal.Copy(to, two, 0, width);
                for (int x = 0; x < width; x++)
                    if (Math.Abs((one[x] >> 16 & 255) - (two[x] >> 16 & 255)) > Unlike || Math.Abs((one[x] >> 8 & 255) - (two[x] >> 8 & 255)) > Unlike
                        || Math.Abs((one[x] & 255) - (two[x] & 255)) > Unlike)
                    {
                        left = Math.Min(left, x); right = Math.Max(right, x);
                        top = Math.Min(top, y); bottom = Math.Max(bottom, y);
                    }
            }
            return right >= 0 && (right - left > 2 || bottom - top > 60);
        }

        // What lies there ---------------------------------------------------------------------------------------------------------

        /// As “spot”, but of this window alone, as if nothing covered it. Without a place: where the keys go that are sent to it.
        public static Answer Spot(Map q)
        {
            IntPtr window = q.Window("window");
            List<Pane> parts = Parts(window);
            Point? at = q.Has("x") ? new Point(q.Int("x"), q.Int("y")) : (Point?)null;
            Pane pane = at == null ? Keys(window, parts) : parts.Find(p => p.Box.Contains(at.Value));
            bool late = false;
            Thing found = pane == null || pane.Private || pane.Higher ? null : Asked(pane, window, at, out late);
            return new Answer { { "pane", pane == null ? null : pane.Told(IntPtr.Zero) }, { "element", found == null ? null : found.Told() },
                { "late", late } };
        }

        static Thing Asked(Pane pane, IntPtr owner, Point? at, out bool late)
        {
            late = !Desk.Answers(pane.Handle, 300);
            if (late) return null;
            Task<Thing> asking = Task.Run(() => Eyes.Within(pane.Handle, at,
                pane.Kind == "menu" && Win.Class(pane.Handle) != "#32768" ? owner : IntPtr.Zero));
            try { late = !asking.Wait(5000); return late ? null : asking.Result; }
            catch (AggregateException e) { late = Program.Reason(e.InnerException).Kind == "timeout"; return null; }
        }

        /// The part that keys go to: the one that holds the keyboard inside its program, or else an open menu or question, or the window itself.
        static Pane Keys(IntPtr window, List<Pane> parts)
        {
            bool menu;
            IntPtr focus = Desk.Root(Win.Keyboard(window, out menu));
            return (menu ? parts.Find(p => p.Kind == "menu") : null) ?? parts.Find(p => p.Handle == focus) ?? parts.Find(p => p.Kind == "window") ?? parts[0];
        }

        // Acting ------------------------------------------------------------------------------------------------------------------

        /// One press, text, key or turn of the wheel, for the control that was judged (`key` and `name`) and no other. `how` says which way it took:
        /// the program was asked (“control”), it got a message (“message”), or the place was only chosen for the text that follows (“chosen”).
        public static Answer Act(Map q)
        {
            Check();
            IntPtr window = q.Window("window"), front = Desk.Keyboard();
            List<Pane> parts = Parts(window);
            string theirs = Theirs(window), what = q.Text("act");
            if (theirs != "") throw new Refused("blocked", theirs);
            Point? at = q.Has("x") ? new Point(q.Int("x"), q.Int("y")) : (Point?)null;
            Pane part = at == null ? Keys(window, parts) : parts.Find(p => p.Box.Contains(at.Value));
            if (part == null || part.Handle != q.Window("pane")) throw new Refused("moved", "Something else lies there now.");
            if (part.Private) throw Desk.LeftAlone();
            if (part.Higher) throw Desk.NoRights();
            if (!Win.IsWindowEnabled(part.Handle)) throw new Refused("blocked", "A question of this program is open in front of it.", "Answer it first.");
            bool late;
            Thing t = Asked(part, window, at, out late);
            if (late) throw new Refused("timeout", "The program does not answer.");
            if ((t == null ? "" : t.Key) != q.Text("key") || t != null && q.Has("name") && t.Name != q.Text("name"))
                throw new Refused("moved", "Something else lies there now.");
            if (t != null && t.States.Contains("disabled") && what != "scroll")
                throw new Refused("failed", "“" + t.Name + "” is switched off at the moment.");
            if (what == "press" || what == "scroll") { if (at == null) throw new Refused("unsupported", "This needs a place."); }
            else if (at == null && t != null) at = new Point(t.Box.X + t.Box.Width / 2, t.Box.Y + t.Box.Height / 2);
            Check();
            List<IntPtr> above = Desk.Over(window);
            string how = what == "press" ? Press(part.Handle, t, at.Value, q.Text("button"), Math.Max(1, q.Int("times", 1)))
                : what == "type" ? Write(part.Handle, t, at ?? part.Box.Location, q.Text("text").Replace("\r\n", "\n").Replace('\r', '\n'), q.Flag("all"))
                : what == "key" ? Key(window, part.Handle, t, q.Has("x") ? at : null, q.Text("press"))
                : Scroll(part.Handle, t, at.Value, q.Int("across"), q.Int("down"));
            // Some programs raise their window when they get a click. It goes back to where it was, below what it has lain under.
            bool raised = false;
            for (int i = 0; i < 6; i++)
            {
                Thread.Sleep(25);
                if (!Desk.Belongs(Desk.Keyboard(), window)) raised |= Desk.Lower(window, above);
            }
            return new Answer { { "how", how }, { "raised", raised } };
        }

        static readonly string[] writable = { "field", "text area", "document", "number", "cell", "terminal" };

        static string Press(IntPtr part, Thing t, Point at, string button, int times)
        {
            if (Win.Class(part) == "#32768") { Choose(part, at); return "message"; }
            IntPtr where;
            Win.SendMessageTimeoutW(part, 0x84, IntPtr.Zero, new IntPtr((at.Y << 16) | (at.X & 0xFFFF)), 2, 500, out where);
            if (where.ToInt64() == 5) { Unfold(part, at); return "message"; }
            if (where.ToInt64() == 20 && button == "left") { Post(part, 0x112, new IntPtr(0xF060), IntPtr.Zero); return "message"; }     // its ×
            if (where.ToInt64() != 1 && (t == null || IsClassic(part, t)))
                throw new Refused("unsupported", "The frame of a window takes a click only from the real mouse.");
            Point inside = at;
            IntPtr control = Child(part, t, ref inside);
            string kind = Win.Class(control).ToUpperInvariant(), role = t == null ? "" : t.Role;
            bool classic = IsClassic(control, t), once = button == "left" && times == 1;
            if (once && classic && kind.Contains("BUTTON") && (role == "button" || role == "check box" || role == "radio button"))
            { Post(control, 0xF5, IntPtr.Zero, IntPtr.Zero); return "message"; }
            // The classic controls are never asked: Windows answers for them, and for some it moves the real mouse there to do it.
            if (once && t != null && !classic && Ask(part, t)) return "control";
            if (button == "left" && times == 2 && !classic && (role == "list item" || role == "tree item") && t.Node.Is(Uia.CanInvoke)
                && Do(part, t.Node.Pattern<IInvoke>(Uia.InvokePattern).Invoke)) return "control";
            if (once && !classic && (writable.Contains(role) || role == "password")) return "chosen";
            if (!classic) throw new Refused("unsupported", "This control takes a " + (button == "right" ? "right " : times > 1 ? "double " : "")
                + "click only from the real mouse.");
            uint down = button == "right" ? 0x204u : 0x201u;
            var place = new IntPtr((inside.Y << 16) | (inside.X & 0xFFFF));
            Post(control, 0x200, IntPtr.Zero, place);           // some controls only take a press where the pointer has been before
            for (int i = 0; i < times; i++)
            {
                Post(control, i % 2 == 1 ? down + 2 : down, new IntPtr(button == "right" ? 2 : 1), place);
                Post(control, down + 1, IntPtr.Zero, place);
            }
            return "message";
        }

        /// Opens a menu in the bar of a window with its letter, or with the arrows when it has none. An entry without a menu is an order by itself.
        static void Unfold(IntPtr window, Point at)
        {
            IntPtr menu = Win.GetMenu(window);
            int place = Win.MenuItemFromPoint(window, menu, at);
            if (place < 0) throw new Refused("moved", "Something else lies there now.");
            Usable(menu, place);
            if (Win.GetSubMenu(menu, place) == IntPtr.Zero) { Post(window, 0x111, new IntPtr(Win.GetMenuItemID(menu, place)), IntPtr.Zero); return; }
            var name = new StringBuilder(200);
            Win.GetMenuStringW(menu, (uint)place, name, 200, 0x400);
            string text = name.ToString().Replace("&&", "");
            int mark = text.IndexOf('&');
            Post(window, 0x112, new IntPtr(0xF100), new IntPtr(mark >= 0 && mark + 1 < text.Length ? char.ToLowerInvariant(text[mark + 1]) : 0));
            if (mark >= 0) return;
            for (int i = 0; i < place; i++) Stroke(window, 0x27);
            Stroke(window, 0x28);
        }

        /// Marks the entry of an open menu and presses enter. A menu takes a click only where the real pointer is.
        static void Choose(IntPtr window, Point at)
        {
            IntPtr menu = Win.SendMessageW(window, 0x1E1, IntPtr.Zero, IntPtr.Zero);
            int place = Win.MenuItemFromPoint(IntPtr.Zero, menu, at);
            if (place < 0) throw new Refused("moved", "Something else lies there now.");
            Usable(menu, place);
            Win.SendMessageW(window, 0x1E5, new IntPtr(place), IntPtr.Zero);
            Stroke(window, 0x0D);
        }

        static void Usable(IntPtr menu, int place)
        {
            if ((Win.GetMenuState(menu, (uint)place, 0x400) & 3) != 0) throw new Refused("failed", "This control is switched off at the moment.");
        }

        /// Asks the program to do what a click does, without giving the control the keyboard, which could bring its window up.
        static bool Ask(IntPtr part, Thing t)
        {
            Node n = t.Node;
            var expand = n.Is(Uia.CanExpand) ? n.Pattern<IExpandCollapse>(Uia.ExpandPattern) : null;
            var invoke = n.Is(Uia.CanInvoke) ? n.Pattern<IInvoke>(Uia.InvokePattern) : null;
            var toggle = n.Is(Uia.CanToggle) ? n.Pattern<IToggle>(Uia.TogglePattern) : null;
            var select = n.Is(Uia.CanSelect) ? n.Pattern<ISelectionItem>(Uia.SelectionItemPattern) : null;
            bool open = t.States.Contains("expanded");
            Action press = invoke == null ? (Action)null : invoke.Invoke, choose = select == null ? (Action)null : select.Select,
                turn = expand == null ? (Action)null : open ? (Action)expand.Collapse : expand.Expand;
            switch (t.Role)
            {
                case "field": case "text area": case "document": case "number": case "terminal": case "password": case "canvas": return false;
                case "choice": case "menu": return Do(part, turn ?? press);
                case "check box": return Do(part, toggle == null ? press : toggle.Toggle);
                case "radio button": case "tab": case "list item": case "tree item": return Do(part, choose ?? press);
                default: return Do(part, open || press == null ? turn ?? choose : press);
            }
        }

        /// False when the control cannot do it. A press that opens a dialog is often only answered when that is closed again, so nobody waits for it.
        static bool Do(IntPtr window, Action what)
        {
            if (what == null) return false;
            int windows = Desk.Count();
            Hand.Late = Win.Process(window);
            Exception problem = Hand.Wait(() =>
            {
                bool answered = true;
                try { what(); }
                catch (TimeoutException) { answered = false; throw; }
                finally { if (answered) Hand.Late = 0; }
            }, 1500, () => Desk.Count() != windows);
            if (problem == null) return true;
            Refused why = problem is ArgumentException ? new Refused("failed", "This control does not take this value.") : Program.Reason(problem);
            if (why.Kind == "gone" || why.Kind == "blocked") throw why;
            return why.Kind == "timeout";
        }

        /// Puts a text at the end of a field, or with `all` in place of what it holds.
        static string Write(IntPtr part, Thing t, Point at, string text, bool all)
        {
            Node box = t == null ? null : t.Edit ?? t.Node;
            IntPtr control = Child(part, t, ref at);
            if (box != null && box.Number(Uia.Handle) != 0) control = new IntPtr(box.Number(Uia.Handle));
            string kind = Win.Class(control).ToUpperInvariant();
            int style = Win.GetWindowLong(control, -16);
            bool edit = kind.Contains("EDIT") && !kind.StartsWith("HWNDWRAPPER");
            if (t != null && (t.Role == "password" || box.Is(Uia.Password)) || edit && (style & 0x20) != 0)
                throw new Refused("blocked", "The password is typed by the owner.");
            if (t != null && t.States.Contains("readonly") || edit && (style & 0x800) != 0)
                throw new Refused("failed", "“" + (t == null ? "" : t.Name) + "” can only be read.");
            if (edit)
            {
                Func<int> length = () => (int)Win.SendMessageW(control, 0x0E, IntPtr.Zero, IntPtr.Zero);
                int before = length();
                Win.SendMessageW(control, 0xB1, all ? IntPtr.Zero : new IntPtr(before), all ? new IntPtr(-1) : new IntPtr(before));
                Win.SendMessageW(control, 0xC2, new IntPtr(1), text.Replace("\n", "\r\n"));
                Win.SendMessageW(control, 0xB7, IntPtr.Zero, IntPtr.Zero);
                if (length() == before && !all && text != "") throw new Refused("unsupported", "This control did not take the text.");
                return "message";
            }
            var value = box != null && box.Is(Uia.HasValue) ? box.Pattern<IValue>(Uia.ValuePattern) : null;
            if (value != null && value.CurrentIsReadOnly() == 0)
            {
                string old = value.CurrentValue() ?? "", wanted = all ? text : old + text;
                if (Do(part, () => value.SetValue(wanted)))
                    for (int i = 0; i < 15; i++)
                    {
                        if (Plain(value.CurrentValue()) != Plain(old) || Plain(wanted) == Plain(old)) return "control";
                        Thread.Sleep(20);
                    }
                throw new Refused("unsupported", "This control did not take the text.");
            }
            if (!IsClassic(control, t) || all) throw new Refused("unsupported", "This control takes a text only from the real keyboard.");
            foreach (char c in text)
            {
                Check();
                Post(control, 0x102, new IntPtr(c == '\n' ? 13 : c), new IntPtr(1));
            }
            return "message";
        }

        static string Plain(string text) { return (text ?? "").Replace("\r\n", "\n").Replace('\r', '\n').TrimEnd('\n'); }

        /// One key alone. A message changes nothing about which keys are down, so one with Ctrl, Alt or Shift would arrive as the key without them.
        static string Key(IntPtr window, IntPtr part, Thing t, Point? at, string name)
        {
            List<int> keys = Letters.Of(part).Keys(name, false);
            if (keys == null) throw new Refused("unsupported", "There is no key called “" + name + "”.");
            if (keys.Count != 1) throw new Refused("unsupported", "Only single keys reach a window from behind.");
            IntPtr focus = Win.Keyboard(window);
            Point inside = at ?? Point.Empty;
            IntPtr control = at == null && Desk.Root(focus) == part ? focus : t != null || at != null ? Child(part, t, ref inside) : part;
            // Where one window holds all the controls, the key meets the one that has the keyboard. That has to be the one that was judged.
            if (!IsClassic(control, t) && (t == null || at != null)) throw new Refused("unsupported", "This program takes keys only from the real keyboard.");
            Stroke(control, keys[0] & 0xFF);
            return "message";
        }

        static void Stroke(IntPtr control, int code)
        {
            bool wide = code >= 0x21 && code <= 0x28 || code == 0x2D || code == 0x2E;
            long about = 1 | (long)Win.MapVirtualKeyW((uint)code, 0) << 16 | (wide ? 1L << 24 : 0);
            Post(control, 0x100, new IntPtr(code), new IntPtr((int)about));
            Post(control, 0x101, new IntPtr(code), new IntPtr(unchecked((int)(about | 0xC0000000L))));
        }

        /// Through what says that it scrolls there, or else with a turn of the wheel as a message. In notches; down and right are positive.
        static string Scroll(IntPtr part, Thing t, Point at, int across, int down)
        {
            bool side = across != 0;
            int steps = side ? across : down;
            Node pane = t == null ? null : Eyes.Scroller(t, at, side);
            var bar = pane == null ? null : pane.Pattern<IScroll>(Uia.ScrollPattern);
            if (bar != null)
                try
                {
                    double before = side ? bar.AcrossPercent() : bar.DownPercent(), view = side ? bar.AcrossView() : bar.DownView();
                    int seen = side ? pane.Box.Width : pane.Box.Height;
                    double hidden = seen * 100 / view - seen, to = before + steps * 100 * Desk.Monitor(pane.Box).Item2 / Math.Max(1, hidden) * 100;
                    to = Math.Max(0, Math.Min(100, to));
                    if (Do(part, () => bar.SetScrollPercent(side ? to : -1, side ? -1 : to)))
                        for (int i = 0; i < 10; i++)
                        {
                            if (Math.Abs((side ? bar.AcrossPercent() : bar.DownPercent()) - before) > 0.01) return "control";
                            Thread.Sleep(20);
                        }
                }
                catch (COMException) { }        // what offers it does not always do it
            Point inside = at;
            IntPtr control = Child(part, t, ref inside);
            var place = new IntPtr((at.Y << 16) | (at.X & 0xFFFF));
            for (int i = 0; i < Math.Min(30, Math.Abs(steps)); i++) Post(control, side ? 0x20Eu : 0x20Au, new IntPtr((steps > 0 == side ? 120 : -120) << 16), place);
            return "message";
        }

        // Messages ----------------------------------------------------------------------------------------------------------------

        static void Post(IntPtr window, uint message, IntPtr a, IntPtr b)
        {
            Check();
            if (!Win.PostMessageW(window, message, a, b)) throw Win.IsWindow(window) ? Desk.NoRights() : new Refused("gone", "This control does not exist any more.");
        }

        /// Whether a click that comes as a message means something there. Newer toolkits have one window for everything and ask Windows where the real
        /// pointer is, and some of them come to the front for it.
        static bool IsClassic(IntPtr control, Thing t)
        {
            string toolkit = t == null ? "" : t.Node.Text(Uia.Framework), kind = Win.Class(control);
            if (toolkit == "") try { toolkit = Eyes.Toolkit(control); } catch (COMException) { }
            return (toolkit == "Win32" || toolkit == "WinForm" || toolkit == "")
                && !kind.StartsWith("Chrome_") && !kind.StartsWith("HwndWrapper") && !kind.StartsWith("Windows.UI") && !kind.StartsWith("Mozilla");
        }

        /// The window that a control has for itself or lies in. `at` is a place of the screen before, and one inside of that window after.
        static IntPtr Child(IntPtr top, Thing t, ref Point at)
        {
            IntPtr control = t == null || t.Node.Number(Uia.Handle) == 0 ? IntPtr.Zero : new IntPtr(t.Node.Number(Uia.Handle)),
                context = Win.SetThreadDpiAwarenessContext(Win.GetWindowDpiAwarenessContext(top));
            try
            {
                Win.PhysicalToLogicalPointForPerMonitorDPI(top, ref at);        // the pixels of that window, when it ignores the scaling
                Point inside = at;
                if (control != IntPtr.Zero && Desk.Root(control) == top && !(control == top && t.Role == "canvas"))
                { Win.ScreenToClient(control, ref inside); at = inside; return control; }
                for (control = top; ; )
                {
                    inside = at;
                    Win.ScreenToClient(control, ref inside);
                    IntPtr child = Win.ChildWindowFromPointEx(control, inside, 7);
                    if (child == IntPtr.Zero || child == control) { at = inside; return control; }
                    control = child;
                }
            }
            finally { Win.SetThreadDpiAwarenessContext(context); }
        }
    }

    static partial class See
    {
        /// The picture of a window alone, no larger than asked for, and whether there is nothing in it but one colour.
        public static Answer Alone(Copy copy, int longest, List<Pane> panes)
        {
            Size full = copy.Area.Size;
            double by = Math.Min(1, (double)longest / Math.Max(full.Width, full.Height));
            var size = new Size(Math.Max(1, (int)Math.Round(full.Width * by)), Math.Max(1, (int)Math.Round(full.Height * by)));
            using (Bitmap small = Small(copy.Picture, size)) using (Graphics g = Graphics.FromImage(small))
            {
                // Only here: the picture itself is compared with the next one.
                g.ScaleTransform((float)size.Width / full.Width, (float)size.Height / full.Height);
                g.TranslateTransform(-copy.Area.X, -copy.Area.Y);
                string why = Cover(g, copy.Area, panes, new List<Rectangle>()) ? Covered : "";
                g.Flush(System.Drawing.Drawing2D.FlushIntention.Sync);
                int first = small.GetPixel(size.Width / 2, size.Height / 2).ToArgb();
                bool flat = true;
                for (int y = 0; flat && y < size.Height; y += Math.Max(1, size.Height / 40))
                    for (int x = 0; flat && x < size.Width; x += Math.Max(1, size.Width / 60)) flat = small.GetPixel(x, y).ToArgb() == first;
                return new Answer { { "picture", Convert.ToBase64String(Jpeg(small)) }, { "size", new[] { size.Width, size.Height } },
                    { "blank", flat }, { "why", why } };
            }
        }
    }
}
