// Fields for passwords, which are painted over before a picture leaves the helper, and whose text is told to nobody.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading;

namespace Air
{
    /// Where the fields for passwords are. To look for them in a window can take longer than a picture may, so that runs beside the pictures: when
    /// a window is seen for the first time, when its title changes, when a field has gone, and else now and then. With every picture only the
    /// fields that are known and the one with the keyboard are asked where they are, and what answers late counts at its last place.
    /// A field that was one for a password stays one as long as it exists: the button with the eye makes a plain text of what is in it.
    static class Veil
    {
        const int Wait = 15,            // milliseconds that a picture waits for the places
            // From one search of a window to the next, at the least; and so many times as long as it took. In a window that is new it is sooner: a
            // page still loads then, and a browser begins to tell about it only when it is asked for the first time.
            Often = 2000,
            Share = 20,
            Slip = 6;                   // pixels: a field that was made anew for the eye lies where the old one was

        sealed class Field
        {
            public IntPtr Handle;       // a box of Windows itself, or zero
            public IElement Element;
            public string Key = "", Name = "";
            public Rectangle Box, Before;       // where it is, and where it was until `Moved`
            public int Moved;
            public bool Gone;           // it does not exist any more
        }

        sealed class Known
        {
            public readonly List<Field> Fields = new List<Field>();
            public string Title;
            public int Asked, Took, Came = Environment.TickCount;
            public bool Due = true;
        }

        static readonly Dictionary<IntPtr, Known> known = new Dictionary<IntPtr, Known>();         // by window; also what is locked
        static readonly Action<Action> soon = Program.Queue("veil"), later = Program.Queue("veil search");
        static readonly ManualResetEvent answered = new ManualResetEvent(true);
        static int asking, searching;
        static IAutomation ui;
        static ICacheRequest request;

        static bool Runs(Pane p) { return !p.Away && !p.Private && !p.Unseen && (p.Kind == "window" || p.Kind == "menu"); }

        /// Called when a picture begins. It takes no time: what does is done meanwhile.
        public static void Ask(List<Pane> panes)
        {
            List<IntPtr> windows = panes.Where((p, i) => Runs(p)
                && !panes.Take(i).Any(above => above.Solid && !above.Away && above.Box.Contains(p.Box))).Select(p => p.Handle).ToList();
            IntPtr front = Desk.Keyboard();
            lock (known)
            {
                foreach (IntPtr gone in known.Keys.Where(w => !Win.IsWindow(w)).ToList()) known.Remove(gone);
                foreach (IntPtr window in windows)
                {
                    Known one;
                    if (!known.TryGetValue(window, out one)) known[window] = one = new Known();
                    string title = Win.Title(window);
                    if (one.Title != title) one.Due = true;
                    one.Title = title;
                    Boxes(window, one);
                }
            }
            if (Interlocked.Exchange(ref asking, 1) == 0)
            {
                answered.Reset();
                soon(() => { try { Places(windows, front); } catch (Exception e) { Program.Log(e); } finally { asking = 0; answered.Set(); } });
            }
            if (Interlocked.Exchange(ref searching, 1) == 0)
                later(() =>
                {
                    try { foreach (IntPtr window in windows) Search(window); }
                    catch (Exception e) { Program.Log(e); }
                    finally { searching = 0; }
                });
        }

        /// The fields in these windows, each with its window. Called when the picture has been taken.
        public static List<Tuple<IntPtr, Rectangle>> Fields(List<Pane> panes)
        {
            answered.WaitOne(Wait);
            var all = new List<Tuple<IntPtr, Rectangle>>();
            lock (known)
                foreach (Pane pane in panes.Where(Runs))
                {
                    Known one;
                    if (!known.TryGetValue(pane.Handle, out one)) continue;
                    foreach (Field field in one.Fields)
                    {
                        all.Add(Tuple.Create(pane.Handle, field.Box));
                        // While something scrolls, nobody knows whether the picture is from before or after.
                        if (unchecked(Environment.TickCount - field.Moved) < 500) all.Add(Tuple.Create(pane.Handle, field.Before));
                    }
                }
            // What fills a window is no field. A program that says so must not make the whole of it grey.
            return all.Where(f => f.Item2.Width > 2 && f.Item2.Height > 2 && !(f.Item2.Height > 200
                && 2L * f.Item2.Width * f.Item2.Height > (long)Desk.Frame(f.Item1).Width * Desk.Frame(f.Item1).Height)).ToList();
        }

        /// Whether this control was once a field for a password, by the numbers that UI Automation gives it.
        public static bool Knows(string key)
        {
            if (known.Count == 0) return false;
            lock (known)
                return known.Values.Any(one => one.Fields.Any(f => f.Handle == IntPtr.Zero ? f.Key == key : key == "42." + f.Handle.ToInt64()));
        }

        /// A text of a whole page or window, without the passwords that it shows because somebody has pressed the eye.
        public static string Without(string text)
        {
            var plain = new List<IElement>();
            lock (known) plain.AddRange(known.Values.SelectMany(one => one.Fields).Where(f => !f.Gone && f.Element != null).Select(f => f.Element));
            foreach (IElement field in plain)
                try
                {
                    string secret = field.GetCurrentPropertyValue(Uia.Value) as string;
                    if (secret != null && secret.Length > 2) text = text.Replace(secret, "•••");
                }
                catch (COMException) { }        // it has just gone, and its text with it
            return text;
        }

        // The boxes of Windows say it themselves, at once -------------------------------------------------------------------------

        static void Boxes(IntPtr window, Known one)
        {
            var edits = new List<IntPtr>();
            Win.EnumChildWindows(window, delegate(IntPtr child, IntPtr _)
            {
                if (Win.IsWindowVisible(child) && Win.Class(child).ToUpperInvariant().Contains("EDIT")) edits.Add(child);
                return true;
            }, IntPtr.Zero);
            foreach (IntPtr edit in edits)
            {
                int style = Win.GetWindowLong(edit, -16);
                Field field = one.Fields.Find(f => f.Handle == edit);
                Rectangle box = Place(edit);
                if ((style & 0x20) != 0 && (style & 4) == 0)
                {
                    if (field == null) one.Fields.Add(field = new Field { Handle = edit });
                }
                // Some toolkits make a new box when the eye is pressed.
                else if (field == null && one.Fields.Exists(f => f.Handle != IntPtr.Zero && !edits.Contains(f.Handle) && Same(f.Box, box)))
                    one.Fields.Add(field = new Field { Handle = edit });
                if (field != null) Move(field, box);
            }
            one.Fields.RemoveAll(f => f.Handle != IntPtr.Zero && !edits.Contains(f.Handle));
        }

        static Rectangle Place(IntPtr window)
        {
            Rect box;
            return Win.GetWindowRect(window, out box) ? box.Box : Rectangle.Empty;
        }

        static bool Same(Rectangle a, Rectangle b)
        {
            return Math.Abs(a.X - b.X) <= Slip && Math.Abs(a.Y - b.Y) <= Slip && Math.Abs(a.Bottom - b.Bottom) <= Slip && a.Width > 0 && b.Width > 0;
        }

        static void Move(Field field, Rectangle box)
        {
            if (field.Box == box) return;
            if (!field.Box.IsEmpty) { field.Before = field.Box; field.Moved = Environment.TickCount; }
            field.Box = box;
        }

        // Everybody else is asked -------------------------------------------------------------------------------------------------

        static void Begin()
        {
            lock (answered)
            {
                if (ui != null) return;
                var made = (IAutomation)new CUIAutomation8();
                made.SetAutoSetFocus(0);
                made.SetConnectionTimeout(1000);
                made.SetTransactionTimeout(1000);
                request = made.CreateCacheRequest();
                foreach (int property in new[] { Uia.RuntimeId, Uia.Rectangle, Uia.ControlType, Uia.Name, Uia.Password, Uia.Offscreen, Uia.Handle })
                    request.AddProperty(property);
                ui = made;
            }
        }

        static bool Is(IElement element, int property) { return true.Equals(element.GetCachedPropertyValue(property)); }
        static Rectangle Shown(IElement element) { return Is(element, Uia.Offscreen) ? Rectangle.Empty : element.CachedBoundingRectangle().Box; }
        static string Key(IElement element)
        {
            var numbers = element.GetCachedPropertyValue(Uia.RuntimeId) as int[];
            return numbers == null ? "" : string.Join(".", numbers);
        }

        /// Where the known fields are now, and whether the one with the keyboard is one as well.
        static void Places(List<IntPtr> windows, IntPtr front)
        {
            Begin();
            List<Tuple<Known, Field>> all;
            lock (known) all = known.Where(k => windows.Contains(k.Key)).SelectMany(k => k.Value.Fields.Where(f => f.Element != null && !f.Gone)
                .Select(f => Tuple.Create(k.Value, f))).ToList();
            foreach (var one in all)
            {
                IElement now = null;
                try { now = one.Item2.Element.BuildUpdatedCache(request); }
                catch (Exception e) { if (Caret.IsLate(e)) continue; }           // where it was last is all that is known
                lock (known)
                    if (now == null) one.Item2.Gone = one.Item1.Due = true;     // it is painted over until the next search has told what is there
                    else Move(one.Item2, Shown(now));
            }
            if (!windows.Contains(front) || !Desk.Answers(front, 50)) return;
            IElement focused = null;
            try { focused = ui.GetFocusedElement(); if (focused != null) focused = focused.BuildUpdatedCache(request); }
            catch (Exception) { return; }           // nothing has the keyboard, or it says nothing
            if (focused != null && Is(focused, Uia.Password) && Desk.Keyboard() == front)
                lock (known) if (known.ContainsKey(front)) Learn(known[front], focused);
        }

        static void Learn(Known one, IElement found)
        {
            string key = Key(found);
            Field field = one.Fields.Find(f => f.Element != null && f.Key == key);
            if (field == null) one.Fields.Add(field = new Field { Element = found, Key = key });
            field.Name = found.GetCachedPropertyValue(Uia.Name) as string ?? "";
            field.Gone = false;
            Move(field, Shown(found));
        }

        static void Search(IntPtr window)
        {
            Known one;
            List<Field> gone;
            lock (known)
            {
                if (!known.TryGetValue(window, out one)) return;
                int since = unchecked(Environment.TickCount - one.Asked);
                int age = unchecked(Environment.TickCount - one.Came), least = age < 3 * Often ? age / 3 : Math.Max(Often, Share * one.Took);
                if (one.Asked != 0 && since < Math.Max(3 * one.Took, one.Due ? 0 : least)) return;
                one.Due = false;
                gone = one.Fields.Where(f => f.Gone).ToList();
            }
            if (!Desk.Answers(window, 100)) { lock (known) one.Due = true; return; }
            Begin();
            int began = Environment.TickCount;
            var found = new List<IElement>();
            bool over;
            try
            {
                ICondition what = ui.CreatePropertyCondition(Uia.Password, true);
                if (gone.Count > 0) what = ui.CreateOrCondition(what, ui.CreatePropertyCondition(Uia.ControlType, Uia.Edit));
                IElements all = ui.ElementFromHandleBuildCache(window, request).FindAllBuildCache(4, what, request);
                for (int i = 0, count = all == null ? 0 : all.Length(); i < count; i++) found.Add(all.GetElement(i));
                over = true;
            }
            catch (Exception e) { over = !Caret.IsLate(e); }        // it is too busy, or it closed or never says anything about itself
            lock (known)
            {
                foreach (IElement each in found)
                {
                    string name = each.GetCachedPropertyValue(Uia.Name) as string ?? "";
                    // A page that shows a password as plain text can have made another field for that, with the same name at the same place.
                    Rectangle box = each.CachedBoundingRectangle().Box;
                    if (Is(each, Uia.Password) || gone.Exists(f => f.Name == name && Same(f.Box, box))) Learn(one, each);
                }
                if (over) one.Fields.RemoveAll(f => f.Gone && gone.Contains(f)); else one.Due = true;
                one.Asked = Environment.TickCount | 1;
                one.Took = unchecked(Environment.TickCount - began);
            }
        }
    }
}
