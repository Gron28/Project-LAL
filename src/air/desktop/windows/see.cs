// The bare eyes: a whole monitor with every window on it, what lies at a place, and (stir.cs) whether anything stirs. See core/kinds.py and
// desktop/port.py. What is told is what the system says; nothing here judges.
using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace Air
{
    /// The pixels of a part of the screen. The memory is kept, so that the next copy costs only the copying.
    sealed class Copy : IDisposable
    {
        public readonly Rectangle Area;
        public readonly Bitmap Picture;
        public readonly IntPtr Bits;
        public readonly int Stride;
        readonly IntPtr memory, surface, old;

        public Copy(Rectangle area)
        {
            Area = area;
            Stride = area.Width * 4;
            var header = new Win.BitmapHeader { Size = 40, Width = area.Width, Height = -area.Height, Planes = 1, Bits = 32 };
            memory = Win.CreateCompatibleDC(IntPtr.Zero);
            surface = Win.CreateDIBSection(memory, ref header, 0, out Bits, IntPtr.Zero, 0);
            if (surface == IntPtr.Zero)
            { Win.DeleteDC(memory); throw new Refused("failed", "There is not enough memory for a picture of the screen."); }
            old = Win.SelectObject(memory, surface);
            Picture = new Bitmap(area.Width, area.Height, Stride, PixelFormat.Format32bppRgb, Bits);
        }

        /// False when the screen gives nothing.
        public bool Take(bool layered)
        {
            IntPtr screen = Win.GetDC(IntPtr.Zero);
            try
            {
                bool good = Win.BitBlt(memory, 0, 0, Area.Width, Area.Height, screen, Area.X, Area.Y, layered ? 0x40CC0020u : 0x00CC0020u);
                Win.GdiFlush();
                return good;
            }
            finally { Win.ReleaseDC(IntPtr.Zero, screen); }
        }

        public void Same(Copy other)
        {
            Win.BitBlt(memory, 0, 0, Area.Width, Area.Height, other.memory, 0, 0, 0x00CC0020);
            Win.GdiFlush();
        }

        public void Dispose()
        {
            Picture.Dispose();
            Win.SelectObject(memory, old);
            Win.DeleteObject(surface);
            Win.DeleteDC(memory);
        }
    }

    /// What the eyes ask the system for. The tests put a made-up screen in its place.
    class Sight
    {
        const int Limit = 300;          // milliseconds that a window may take to draw itself
        static int hanging;             // windows that have not finished drawing themselves

        public virtual bool Locked { get { return Desk.IsLocked(); } }
        public virtual bool Careful { get { return Desk.IsCareful; } }
        public virtual int Now { get { return Environment.TickCount; } }
        public virtual void Wait(int milliseconds) { Thread.Sleep(milliseconds); }
        public virtual List<Tuple<Rectangle, double, bool>> Monitors() { return Desk.Monitors(); }
        public virtual List<Pane> Panes() { return Desk.Panes(); }
        public virtual IntPtr Keyboard() { return Desk.Keyboard(); }
        public virtual int Moved { get { return Moves.Last; } }         // when something private last came, went or moved
        public virtual bool Settled(IntPtr window) { return Moves.Settled(window); }
        public virtual void Ask(List<Pane> panes) { Veil.Ask(panes); }          // a picture begins: where are the fields for passwords?
        public virtual List<Tuple<IntPtr, Rectangle>> Fields(List<Pane> panes) { return Veil.Fields(panes); }

        /// The screen as it is now. False when it gives nothing.
        public virtual bool Take(Copy onto, bool layered)
        {
            if (layered) Win.DwmFlush();        // what a program has just drawn is on the screen with the next frame
            return onto.Take(layered);
        }

        /// Where the pointer is, and its shape: zero while it is hidden.
        public virtual Point Pointer(out IntPtr shape)
        {
            var now = new Win.CursorNow { Size = System.Runtime.InteropServices.Marshal.SizeOf(typeof(Win.CursorNow)) };
            if (!Win.GetCursorInfo(ref now)) Win.GetCursorPos(out now.At);
            shape = now.Flags == 1 ? now.Shape : IntPtr.Zero;
            return now.At;
        }

        /// The places of our own windows that show in a copy of the screen. Windows leaves them out where it can.
        public virtual List<Rectangle> Ours()
        {
            return Desk.Ours().Where(p => !(p.Secret && Board.Secret())).Select(p => p.Box).ToList();
        }

        /// The windows that lie somewhere else than on this monitor.
        public virtual Dictionary<IntPtr, Rectangle> Elsewhere(Rectangle monitor)
        {
            return Desk.Monitors().Count < 2 ? new Dictionary<IntPtr, Rectangle>()
                : Desk.Places().Where(p => !p.Value.IntersectsWith(monitor)).ToDictionary(p => p.Key, p => p.Value);
        }

        /// Whether the window that has the keyboard is still at work with something.
        public virtual bool IsBusy(IntPtr window)
        {
            IntPtr shape;
            Pointer(out shape);
            // The second one is an arrow with a wheel: a program is being started, and its window comes in a moment.
            return shape != IntPtr.Zero && new[] { 32514, 32650 }.Any(wait => shape == Win.LoadCursor(IntPtr.Zero, new IntPtr(wait)))
                || window != IntPtr.Zero && (!Desk.Answers(window, 60) || Desk.IsHollow(window));
        }

        /// Puts a part of the picture together from the windows there, each of which draws itself, the lowest first. Returns those that did not.
        public virtual List<Pane> Fill(Copy onto, List<Pane> panes, Region part)
        {
            var missing = new List<Pane>();
            using (Graphics g = Graphics.FromImage(onto.Picture))
            {
                g.TranslateTransform(-onto.Area.X, -onto.Area.Y);
                g.InterpolationMode = InterpolationMode.NearestNeighbor;
                g.FillRegion(See.Nothing, part);
                g.Clip = part;
                for (int i = panes.Count - 1; i >= 0; i--)
                {
                    Pane one = panes[i];
                    if (one.Away || one.Kind == "ours" || one.Private || one.Unseen || !part.IsVisible(one.Box, g)
                        || panes.Take(i).Any(above => above.Solid && !above.Away && above.Box.Contains(one.Box))) continue;
                    if (!Drawn(one, g)) missing.Add(one);
                }
                g.Flush(FlushIntention.Sync);
            }
            return missing;
        }

        /// A window that hangs holds up whoever asks it to draw itself, for many seconds. So this runs beside us, and is given up after a moment.
        static bool Drawn(Pane one, Graphics onto)
        {
            if (hanging > 3 || !Desk.Answers(one.Handle, 150)) return false;
            Rect whole;
            Win.GetWindowRect(one.Handle, out whole);
            Rectangle box = whole.Box;
            if (box.IsEmpty) return true;
            Task<Bitmap> drawing = Task.Run(() =>
            {
                var own = new Bitmap(box.Width, box.Height, PixelFormat.Format32bppRgb);
                using (Graphics g = Graphics.FromImage(own))
                {
                    IntPtr dc = g.GetHdc();
                    try { Win.PrintWindow(one.Handle, dc, 2); }
                    finally { g.ReleaseHdc(dc); }
                }
                return own;
            });
            Interlocked.Increment(ref hanging);
            drawing.ContinueWith(d => { Interlocked.Decrement(ref hanging); if (d.IsFaulted) Program.Log(d.Exception.InnerException); });
            try
            {
                if (!drawing.Wait(Limit)) { drawing.ContinueWith(d => { if (!d.IsFaulted) d.Result.Dispose(); }); return false; }
            }
            catch (AggregateException) { return false; }
            using (Bitmap own = drawing.Result)
                onto.DrawImage(own, one.Box, new Rectangle(one.Box.X - box.X, one.Box.Y - box.Y, one.Box.Width, one.Box.Height), GraphicsUnit.Pixel);
            return true;
        }
    }

    /// When windows last came, went or moved. Needed only while something must be left alone: a window that closes fades for a moment in which no
    /// list has it any more, and one that opens lets through what is behind it.
    static class Moves
    {
        const int Fading = 500;         // milliseconds
        static readonly Win.Changed onChange = OnChange;        // Windows calls it, so it must not be collected
        static readonly ConcurrentDictionary<IntPtr, int> moved = new ConcurrentDictionary<IntPtr, int>();
        static readonly ConcurrentDictionary<IntPtr, bool> secret = new ConcurrentDictionary<IntPtr, bool>();
        static int started;
        static volatile int last = unchecked(Environment.TickCount - 60000);
        public static int Last { get { return last; } }

        public static void Start()
        {
            if (Interlocked.Exchange(ref started, 1) == 1) return;
            Program.Start("moves", () =>
            {
                // destroyed, shown, hidden; moved, renamed; hidden and shown by the system; minimised and back
                foreach (uint[] kinds in new[] { new uint[] { 0x8001, 0x8003 }, new uint[] { 0x800B, 0x800C }, new uint[] { 0x8017, 0x8018 },
                    new uint[] { 0x16, 0x17 } }) Win.SetWinEventHook(kinds[0], kinds[1], IntPtr.Zero, onChange, 0, 0, 2);
                Application.Run();
            }, ApartmentState.STA);
        }

        static void OnChange(IntPtr hook, uint kind, IntPtr window, int thing, int child, uint thread, uint time)
        {
            if (thing != 0 || child != 0 || window == IntPtr.Zero) return;
            bool known = secret.ContainsKey(window), gone = kind == 0x8001;
            if (!known && !gone && Desk.Root(window) != window) return;     // a part of a window
            if (gone) { int _; moved.TryRemove(window, out _); }
            else if (kind != 0x800C) moved[window] = Environment.TickCount;
            bool now = !gone && Desk.IsPrivate(window);
            // What was private and still is may have another title all the time, such as the name of a song. It is painted over all the same.
            if (kind == 0x800C ? known != now : known || now) last = Environment.TickCount;
            if (now) secret[window] = true; else if (known) secret.TryRemove(window, out known);
        }

        public static bool Settled(IntPtr window)
        {
            int when;
            return !moved.TryGetValue(window, out when) || unchecked(Environment.TickCount - when) > Fading;
        }
    }

    static partial class See
    {
        const int Calm = 400, Patience = 1500;      // milliseconds: nothing private may have moved for so long; so long is that waited for
        const string Moving = "A window that is left alone was moving, so there is no picture. Take another one in a moment.",
            Asleep = "The screen is locked, or Windows is asking something that only you can answer.";
        public static readonly Brush Nothing = new SolidBrush(Color.FromArgb(128, 128, 128));       // where there is no picture of something
        public static volatile int Halts;
        public static Sight Sight = new Sight();
        static Copy kept;                           // for the next picture of the same monitor

        /// Ends a watching that runs. Called on the thread that reads the requests.
        public static void Halt() { Halts++; }

        // A picture ---------------------------------------------------------------------------------------------------------------

        public static Answer Shot(Map q)
        {
            List<Tuple<Rectangle, double, bool>> monitors = Sight.Monitors();
            if (monitors.Count == 0) throw new Refused("gone", "This computer has no screen.");
            var asked = q.List("box").Select(Convert.ToInt32).ToArray();
            bool closer = asked.Length == 4;
            Rectangle part = closer ? new Rectangle(asked[0], asked[1], asked[2], asked[3]) : Rectangle.Empty;
            List<Pane> panes = Sight.Locked ? null : Sight.Panes();
            IntPtr front = panes == null ? IntPtr.Zero : Sight.Keyboard();
            Pane first = panes == null ? null : panes.Find(p => p.Handle == front);
            int screen = !closer && q.Has("screen") ? q.Int("screen") : Most(monitors, closer ? part : first == null ? Rectangle.Empty : first.Box);
            if (screen < 0 || screen >= monitors.Count) throw new Refused("gone", "There is no such screen any more.");
            Rectangle area = closer ? Rectangle.Intersect(part, monitors[screen].Item1) : monitors[screen].Item1;
            if (area.Width < 1 || area.Height < 1) throw new Refused("gone", "This place is not on the screen.");
            var answer = new Answer { { "area", Desk.Numbers(area) }, { "screen", screen } };
            if (panes == null) { answer["why"] = Asleep; return answer; }
            int longest = q.Int("longest", 1280), began = Sight.Now;
            while (longest > 0)
            {
                int stirred = Sight.Moved, calm = Sight.Careful ? unchecked(Sight.Now - stirred) : Calm;
                if (calm >= Calm || calm < 0)
                {
                    Answer made = Taken(area, panes, longest, closer, monitors[screen].Item2, !q.Has("pointer") || q.Flag("pointer"));
                    // Only now, after all that takes time: a page changes a little before the title that tells what it is.
                    List<Pane> after = Sight.Panes();
                    bool same = Sight.Moved == stirred && Hides(panes, area).SequenceEqual(Hides(after, area));
                    panes = after;
                    if (same) { foreach (var one in made) answer[one.Key] = one.Value; break; }
                }
                else { Sight.Wait(Math.Min(100, Calm - calm)); panes = Sight.Panes(); }
                if (unchecked(Sight.Now - began) > Patience) { answer["why"] = Moving; break; }
            }
            front = Sight.Keyboard();
            answer["panes"] = panes.Select(p => p.Told(front)).ToList();
            answer["front"] = front == IntPtr.Zero ? "" : front.ToInt64().ToString();
            if (!answer.ContainsKey("pointer"))
            {
                IntPtr shape;
                Point at = Sight.Pointer(out shape);
                answer["pointer"] = new[] { at.X, at.Y };
                answer["cursor"] = Shape(shape);
            }
            return answer;
        }

        /// The monitor that shows most of a place, or the main one.
        static int Most(List<Tuple<Rectangle, double, bool>> monitors, Rectangle box)
        {
            return Enumerable.Range(0, monitors.Count).OrderByDescending(i =>
            {
                Rectangle part = Rectangle.Intersect(monitors[i].Item1, box);
                return (long)part.Width * part.Height;
            }).ThenByDescending(i => monitors[i].Item3).First();
        }

        static Answer Taken(Rectangle area, List<Pane> panes, int longest, bool closer, double scale, bool pointer)
        {
            var why = new List<string>();
            Copy copy = !closer && kept != null && kept.Area == area ? kept : new Copy(area);
            try
            {
                if (!closer && copy != kept) { if (kept != null) kept.Dispose(); kept = copy; }
                Sight.Ask(panes);
                // What will be compared with later is copied first: what changes between the two is told as a change, and not missed.
                Copy before = closer ? null : Spare(area);
                List<Rectangle> ours = Sight.Ours();
                bool real = (closer || Sight.Take(before, false)) && Sight.Take(copy, true);
                IntPtr shape;
                Point at = Sight.Pointer(out shape);
                // One of them may have moved meanwhile.
                ours = real ? ours.Union(Sight.Ours()).ToList() : new List<Rectangle>();
                using (var fill = real ? Union(ours, area) : new Region(area))
                {
                    var missing = real && ours.Count == 0 ? new List<Pane>() : Sight.Fill(copy, panes, fill);
                    if (!real)
                        why.Add("The screen itself gives no picture, so this one is put together from its windows, and something may be missing.");
                    foreach (Pane one in missing) why.Add("“" + one.Title + "” does not answer, so there is only a grey area.");
                }
                if (!closer) Remember(before, copy, real, ours);
                Paint(copy, panes, why);
                double most = (double)longest / Math.Max(area.Width, area.Height), by = Math.Min(most, closer ? 4 : 1);
                var size = new Size(Math.Max(1, (int)Math.Round(area.Width * by)), Math.Max(1, (int)Math.Round(area.Height * by)));
                using (Bitmap small = Small(copy.Picture, size))
                {
                    if (panes.Count > 0 && IsBlack(small))
                        why.Add("All of it is black: something on the screen keeps itself out of pictures, or shows nothing.");
                    if (pointer && shape != IntPtr.Zero && area.Contains(at)) Draw(small, shape, at, area, (float)by);
                    return new Answer { { "picture", Convert.ToBase64String(Jpeg(small)) }, { "size", new[] { size.Width, size.Height } },
                        { "pointer", new[] { at.X, at.Y } }, { "cursor", Shape(shape) }, { "why", string.Join(" ", why) } };
                }
            }
            finally { if (closer) copy.Dispose(); }
        }

        static Region Union(List<Rectangle> boxes, Rectangle inside)
        {
            var all = new Region();
            all.MakeEmpty();
            foreach (Rectangle box in boxes) all.Union(box);
            all.Intersect(inside);
            return all;
        }

        // What must not be seen ---------------------------------------------------------------------------------------------------

        static bool IsHidden(Pane one) { return !one.Away && (one.Private || one.Unseen || one.Tells && Sight.Careful); }

        /// Where something is painted over, and what lies above that. When this is the same before and after a picture, it was so in between.
        static List<Rectangle> Hides(List<Pane> panes, Rectangle area)
        {
            var all = new List<Rectangle>();
            for (int i = 0; i < panes.Count; i++)
            {
                if (!IsHidden(panes[i]) || !panes[i].Box.IntersectsWith(area)) continue;
                all.Add(panes[i].Box);
                all.AddRange(panes.Take(i).Where(above => above.Solid && !above.Away && above.Box.IntersectsWith(panes[i].Box))
                    .Select(above => above.Box));
                all.Add(Rectangle.Empty);
            }
            return all;
        }

        /// Paints over what is private and what no picture shows, except where another window has been hiding it for a while anyway.
        static void Paint(Copy copy, List<Pane> panes, List<string> why)
        {
            bool secret = false, tells = false;
            List<Rectangle> monitors = Sight.Monitors().Select(m => m.Item1).ToList();
            var unseen = new List<string>();
            using (Graphics g = Graphics.FromImage(copy.Picture))
            {
                g.TranslateTransform(-copy.Area.X, -copy.Area.Y);
                for (int i = 0; i < panes.Count; i++)
                {
                    Pane one = panes[i];
                    if (!IsHidden(one) || !one.Box.IntersectsWith(copy.Area)) continue;
                    using (var region = new Region(one.Box))
                    {
                        foreach (Pane above in panes.Take(i))
                            if (above.Solid && !above.Away && above.Box.IntersectsWith(one.Box) && Sight.Settled(above.Handle))
                                Except(region, above, monitors);
                        region.Intersect(copy.Area);
                        if (region.IsEmpty(g)) continue;
                        g.FillRegion(Nothing, region);
                    }
                    if (one.Private) secret = true;
                    else if (one.Unseen) unseen.Add(one.Title == "" ? "A window" : "“" + one.Title + "”"); else tells = true;
                }
                if (Cover(g, copy.Area, panes, monitors)) why.Add(Covered);
                g.Flush(FlushIntention.Sync);
            }
            if (secret) why.Add("What is left alone is painted over in grey.");
            if (tells) why.Add("Previews and notifications are painted over in grey, because they can show what is left alone.");
            foreach (string name in unseen.Distinct())
                why.Add(name + " keeps itself out of pictures, so there is only a grey area. It is there all the same.");
        }

        public const string Covered = "A field for a password is painted over in grey. It is there and works.";

        /// Paints over the fields for passwords, as far as they can be seen. The places are those of the desktop.
        public static bool Cover(Graphics g, Rectangle area, List<Pane> panes, List<Rectangle> monitors)
        {
            bool any = false;
            foreach (var field in Sight.Fields(panes))
            {
                int i = panes.FindIndex(p => p.Handle == field.Item1);
                if (i < 0 || panes[i].Away || IsHidden(panes[i])) continue;
                using (var region = new Region(Rectangle.Intersect(field.Item2, panes[i].Box)))
                {
                    foreach (Pane above in panes.Take(i))
                        if (above.Solid && !above.Away && above.Box.IntersectsWith(field.Item2)) Except(region, above, monitors);
                    region.Intersect(area);
                    if (region.IsEmpty(g)) continue;
                    g.FillRegion(Nothing, region);
                    any = true;
                }
            }
            return any;
        }

        /// Windows cuts the corners of a window round, and what is behind shows there. Not when it fills a monitor.
        static void Except(Region region, Pane above, List<Rectangle> monitors)
        {
            const int round = 20;       // more than the largest of them has
            Rectangle box = above.Box;
            if (above.Square || monitors.Any(box.Contains)) { region.Exclude(box); return; }
            if (box.Width <= 2 * round || box.Height <= 2 * round) return;
            region.Exclude(new Rectangle(box.X + round, box.Y, box.Width - 2 * round, box.Height));
            region.Exclude(new Rectangle(box.X, box.Y + round, box.Width, box.Height - 2 * round));
        }

        // The picture -------------------------------------------------------------------------------------------------------------

        static Bitmap Small(Bitmap picture, Size size)
        {
            var small = new Bitmap(size.Width, size.Height, PixelFormat.Format24bppRgb);
            using (Graphics g = Graphics.FromImage(small)) using (var edges = new ImageAttributes())
            {
                g.CompositingMode = CompositingMode.SourceCopy;
                g.PixelOffsetMode = PixelOffsetMode.HighQuality;
                g.InterpolationMode = size == picture.Size ? InterpolationMode.NearestNeighbor : InterpolationMode.HighQualityBicubic;
                edges.SetWrapMode(WrapMode.TileFlipXY);         // otherwise the outermost pixels are mixed with black
                g.DrawImage(picture, new Rectangle(Point.Empty, size), 0, 0, picture.Width, picture.Height, GraphicsUnit.Pixel, edges);
            }
            return small;
        }

        static bool IsBlack(Bitmap small)
        {
            for (int y = 0; y < small.Height; y += Math.Max(1, small.Height / 40))
                for (int x = 0; x < small.Width; x += Math.Max(1, small.Width / 60))
                    if ((small.GetPixel(x, y).ToArgb() & 0xF8F8F8) != 0) return false;
            return true;
        }

        static byte[] Jpeg(Bitmap picture)
        {
            using (var data = new MemoryStream()) using (var quality = new EncoderParameters(1))
            {
                quality.Param[0] = new EncoderParameter(System.Drawing.Imaging.Encoder.Quality, 90L);
                picture.Save(data, ImageCodecInfo.GetImageEncoders().First(c => c.MimeType == "image/jpeg"), quality);
                return data.ToArray();
            }
        }

        // The pointer -------------------------------------------------------------------------------------------------------------

        static readonly Dictionary<int, string> shapes = new Dictionary<int, string>
        {
            { 32512, "arrow" }, { 32513, "text" }, { 32514, "wait" }, { 32515, "cross" }, { 32642, "resize ⤡" }, { 32643, "resize ⤢" },
            { 32644, "resize ↔" }, { 32645, "resize ↕" }, { 32646, "move" }, { 32648, "no" }, { 32649, "hand" }, { 32650, "wait" }, { 32651, "help" },
        };

        static string Shape(IntPtr shape)
        {
            if (shape == IntPtr.Zero) return "hidden";
            return shapes.Where(s => Win.LoadCursor(IntPtr.Zero, new IntPtr(s.Key)) == shape).Select(s => s.Value).FirstOrDefault() ?? "";
        }

        /// At its place in the small picture, and large enough to be found there.
        static void Draw(Bitmap small, IntPtr shape, Point at, Rectangle area, float by)
        {
            Win.CursorShape parts;
            if (!Win.GetIconInfo(shape, out parts)) return;
            Size size;
            try
            {
                using (Bitmap own = Image.FromHbitmap(parts.Colour != IntPtr.Zero ? parts.Colour : parts.Mask))
                    size = new Size(own.Width, parts.Colour != IntPtr.Zero ? own.Height : own.Height / 2);
            }
            finally
            {
                Win.DeleteObject(parts.Mask);
                if (parts.Colour != IntPtr.Zero) Win.DeleteObject(parts.Colour);
            }
            float grown = Math.Max(by, 30f / size.Height);
            var tip = new PointF((at.X - area.X + 0.5f) * by, (at.Y - area.Y + 0.5f) * by);
            using (Graphics g = Graphics.FromImage(small))
            {
                IntPtr dc = g.GetHdc();
                try
                {
                    Win.DrawIconEx(dc, (int)Math.Round(tip.X - (parts.X + 0.5f) * grown), (int)Math.Round(tip.Y - (parts.Y + 0.5f) * grown), shape,
                        (int)Math.Round(size.Width * grown), (int)Math.Round(size.Height * grown), 0, IntPtr.Zero, 3);
                }
                finally { g.ReleaseHdc(dc); }
            }
        }

        // What lies at a place ----------------------------------------------------------------------------------------------------

        // Milliseconds: for one question; when its window was slow before; until a window that never answers is waited for again.
        const int Limit = 300, Long = 2500, Rest = 5000;
        static readonly Dictionary<IntPtr, Question> slow = new Dictionary<IntPtr, Question>();     // what each window has not answered in time
        static int stuck;                       // questions that nobody has answered yet

        class Question { public Task<Thing> Answer; public int Began, Turns; }

        /// Which window and which control lie there. Without a place: which have the keyboard.
        public static Answer Spot(Map q)
        {
            if (Desk.IsLocked()) throw Desk.Locked();
            Point? at = q.Has("x") ? new Point(q.Int("x"), q.Int("y")) : (Point?)null;
            Pane pane = null;
            IntPtr front = IntPtr.Zero;
            bool late = false;
            for (int turn = 0; turn < 3; turn++)
            {
                front = Desk.Keyboard();
                IntPtr window = at == null ? front : Desk.At(at.Value);
                pane = window == IntPtr.Zero ? null : Desk.Told(window, front);
                late = false;
                if (pane == null || pane.Private || pane.Higher || pane.Kind == "ours" || pane.Kind == "terminal") break;
                Thing found = Control(window, at, out late);
                // The window may have become private, or another one, while its program was asked.
                if (Desk.IsPrivate(window) || (at == null ? Desk.Keyboard() : Desk.At(at.Value)) != window) { late = true; continue; }
                return new Answer { { "pane", pane.Told(front) }, { "element", found == null ? null : found.Told() },
                    { "late", late } };
            }
            return new Answer { { "pane", pane == null ? null : pane.Told(front) }, { "element", null }, { "late", late } };
        }

        /// `late`: nobody knows, because the program did not answer in time. Whoever asks again waits until the question before
        /// has ended, and then the window has more time. It may have changed since, so its old answer is not used.
        static Thing Control(IntPtr window, Point? at, out bool late)
        {
            late = true;
            Question old;
            bool again = slow.TryGetValue(window, out old);
            if (again && !old.Answer.IsCompleted)
            {
                if (++old.Turns > 2 && unchecked(Environment.TickCount - old.Began) < Rest) return null;
                if (Task.WaitAny(new Task[] { old.Answer }, Long) < 0) return null;
            }
            if (stuck > 3 || !Desk.Answers(window, 100)) return null;
            bool covered = at != null && Desk.IsOurs(Win.WindowFromPoint(at.Value));
            if (covered && !Call.Aside(at.Value)) return null;
            int began = Environment.TickCount;
            try
            {
                bool first = Eyes.IsNew(window);
                Task<Thing> asking = Task.Run(() => Eyes.Named(window, at));
                Interlocked.Increment(ref stuck);
                asking.ContinueWith(t => { Interlocked.Decrement(ref stuck); if (t.IsFaulted) Program.Reason(t.Exception.InnerException); });
                if (asking.Wait(again ? Long : first ? 3 * Limit : Limit)) { late = false; return asking.Result; }
                slow[window] = new Question { Answer = asking, Began = Environment.TickCount };
                return null;
            }
            catch (AggregateException e)        // it was closed in this moment, or says nothing about itself
            {
                // One that is slow fails in several ways, and each of them only after a while. One that never says anything fails at once.
                late = Program.Reason(e.InnerException).Kind == "timeout" || unchecked(Environment.TickCount - began) > 40;
                return null;
            }
            finally { if (covered) Call.Solid(); }
        }
    }
}
