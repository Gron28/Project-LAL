// Whether the screen changes, and whether it has come to rest: copies of it are compared in squares.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Imaging;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading;

namespace Air
{
    /// What happens on one monitor while it is watched. Its clock counts only that time.
    class Squares
    {
        const int Side = 32, Exact = 1000;          // pixels; more squares than this are not looked at pixel by pixel
        // Seconds: what changes in a third of the copies of so long never rests (many small pictures move only ten times a second); until it was
        // still for so long; and when it has not moved for so long, it does not count as moving now.
        const double Look = 1, Calm = 2, Pause = 0.5;
        public readonly Rectangle Area;
        readonly int across, down;
        readonly double scale;
        readonly bool[] restless, touched;          // moves by itself; has changed in this watching
        readonly double[] still, last;              // how long it has not changed; when it last changed in a way that is waited for
        readonly ulong[] other;                     // what it looked like before it became what it is now
        readonly Rectangle[] boxes;                 // around what has changed of it in this watching
        readonly Queue<Tuple<double, List<int>>> copies = new Queue<Tuple<double, List<int>>>();
        double clock;                               // seconds watched in all
        double gap;                                 // seconds between the last watching and this one
        double since;                               // on this clock, when the copies begin that are compared now

        public Squares(Rectangle area, double scale)
        {
            Area = area;
            this.scale = scale;
            across = (area.Width + Side - 1) / Side;
            down = (area.Height + Side - 1) / Side;
            int count = across * down;
            restless = new bool[count]; touched = new bool[count]; still = new double[count]; last = new double[count];
            other = new ulong[count]; boxes = new Rectangle[count];
        }

        Rectangle Square(int i)
        {
            return Rectangle.Intersect(new Rectangle(i % across * Side, i / across * Side, Side, Side), new Rectangle(Point.Empty, Area.Size));
        }


        /// A new watching, so many seconds after the last copy. How the squares behaved before is kept, unless that is long ago.
        public void Begin(double gap)
        {
            this.gap = gap;
            if (gap > 3) { copies.Clear(); since = clock; }
            for (int i = 0; i < last.Length; i++) { last[i] = -1000; touched[i] = false; other[i] = 0; boxes[i] = Rectangle.Empty; }
        }

        /// One more copy, taken `passed` seconds after the watching began and `step` seconds after the one before; 0 for the first, which may be
        /// compared with a very old one. `part`: only there; `blind`: not there. Both are pixels of the desktop.
        public void Add(Copy before, Copy now, double passed, double step, Rectangle part, List<Rectangle> blind)
        {
            clock += step;
            bool[] changed = Compare(before, now, part, blind);
            int many = changed.Count(c => c);
            var counted = new List<int>();
            foreach (List<int> group in Groups(changed))
            {
                foreach (int i in group) boxes[i] = Grown(boxes[i], many > Exact ? Square(i) : Differ(before, now, i));
                if (many <= Exact && IsCaret(group.Select(i => Differ(before, now, i)).Aggregate(Rectangle.Union)))
                {
                    foreach (int i in group) if (!touched[i]) boxes[i] = Rectangle.Empty;
                    continue;
                }
                counted.AddRange(group);
                // What goes back to what it was a moment ago, such as a blinking block or a button that is let go, is nothing more to wait for.
                bool back = false;
                if (group.Count <= 4)
                {
                    back = group.All(i => other[i] != 0 && other[i] == Hash(now, i));
                    foreach (int i in group) other[i] = Hash(before, i);
                }
                // A film moves in some of its squares only now and then.
                bool film = group.Count(i => restless[i]) * 2 >= group.Count;
                foreach (int i in group)
                {
                    touched[i] = true;
                    still[i] = 0;
                    if (!back) last[i] = passed;
                    if (film) restless[i] = true;
                }
            }
            for (int i = 0; i < still.Length; i++)
                // What looks the same after a break has not moved in it.
                if (!changed[i] && ((still[i] += step) >= Calm || step == 0 && gap > 0.3)) restless[i] = false;
            if (step > 0) copies.Enqueue(Tuple.Create(clock, counted));
            while (copies.Count > 5 && copies.Peek().Item1 <= clock - Look) copies.Dequeue();     // a slow computer needs longer for as many
            if (clock - since < Look || copies.Count < 5) return;
            var times = new int[restless.Length];
            foreach (var copy in copies) foreach (int i in copy.Item2) times[i]++;
            for (int i = 0; i < times.Length; i++) if (times[i] * 3 >= copies.Count) restless[i] = true;
        }

        static Rectangle Grown(Rectangle a, Rectangle b) { return a.IsEmpty ? b : b.IsEmpty ? a : Rectangle.Union(a, b); }

        bool Moves(int i) { return restless[i] && still[i] < Pause; }
        IEnumerable<int> Which(bool moving) { return Enumerable.Range(0, touched.Length).Where(i => touched[i] && Moves(i) == moving); }

        /// Around what has changed, in pixels of the desktop; without, or only, what moves by itself. Empty when there is nothing.
        public Rectangle Box(bool moving)
        {
            Rectangle all = Which(moving).Select(i => boxes[i]).Aggregate(Rectangle.Empty, Grown);
            if (!all.IsEmpty) all.Offset(Area.Location);
            return all;
        }

        /// The same without what moves by itself, a box for each group of squares that touch each other. Of very many only the box around all.
        public List<Rectangle> Parts()
        {
            var changed = new bool[touched.Length];
            foreach (int i in Which(false)) changed[i] = true;
            var parts = Groups(changed).Select(group => group.Select(i => boxes[i]).Aggregate(Grown)).Where(box => !box.IsEmpty)
                .Select(box => { box.Offset(Area.Location); return box; }).ToList();
            return parts.Count > 30 ? new List<Rectangle> { Box(false) } : parts;
        }

        /// When something last changed that is waited for, in seconds since the watching began.
        public double Last { get { return Enumerable.Range(0, last.Length).Where(i => !Moves(i)).Select(i => last[i]).DefaultIfEmpty(-1000).Max(); } }

        /// Whether all that has changed is a small part of the monitor.
        public bool IsSmall { get { return Which(false).Sum(i => (long)boxes[i].Width * boxes[i].Height) < 0.02 * Area.Width * Area.Height; } }

        /// Whether most of a window moves by itself.
        public bool Fills(Rectangle window)
        {
            window.Intersect(Area);
            window.Offset(-Area.X, -Area.Y);
            long moving = Which(true).Sum(i => { Rectangle part = Rectangle.Intersect(Square(i), window); return (long)part.Width * part.Height; });
            return moving > 0 && moving * 2 > (long)window.Width * window.Height;
        }

        /// Where it looks different now than in an earlier copy, in pixels of the desktop. A film is left out, and so is the line where text goes in,
        /// which blinks: only inside of `near`, where the event may have brought it, does it count.
        public List<Rectangle> Differences(Copy then, Copy now, Rectangle part, List<Rectangle> blind, Rectangle near)
        {
            bool[] changed = Compare(then, now, part, blind);
            if (changed.Count(c => c) > Exact) return new List<Rectangle> { Area };
            near.Offset(-Area.X, -Area.Y);
            var boxes = Groups(changed).Where(group => group.Count(Moves) * 2 < group.Count)
                .Select(group => group.Select(i => Differ(then, now, i)).Aggregate(Rectangle.Union))
                .Where(box => !IsCaret(box) || near.IntersectsWith(box)).Select(box => { box.Offset(Area.Location); return box; }).ToList();
            return boxes.Count > 30 ? new List<Rectangle> { boxes.Aggregate(Rectangle.Union) } : boxes;
        }

        /// Only the line where text goes in is so thin. A letter that was typed moves this line as well, and is wider with it.
        bool IsCaret(Rectangle box) { return box.Width <= Math.Ceiling(3 * scale) && box.Height > box.Width && box.Height <= 200 * scale; }

        // The pixels --------------------------------------------------------------------------------------------------------------

        bool[] Compare(Copy a, Copy b, Rectangle part, List<Rectangle> blind)
        {
            var changed = new bool[across * down];
            var skip = new bool[across * down];
            part.Offset(-Area.X, -Area.Y);
            for (int i = 0; i < skip.Length; i++) skip[i] = !Square(i).IntersectsWith(part);
            foreach (Rectangle one in blind)
            {
                Rectangle box = one;
                box.Offset(-Area.X, -Area.Y);
                for (int i = 0; i < skip.Length; i++) skip[i] |= Square(i).IntersectsWith(box);
            }
            for (int y = 0; y < Area.Height; y++)
            {
                IntPtr left = a.Bits + y * a.Stride, right = b.Bits + y * b.Stride;
                if (Win.Differ(left, right, new UIntPtr((uint)a.Stride)) == 0) continue;
                for (int x = 0, i = y / Side * across; x < across; x++, i++)
                    if (!changed[i] && !skip[i])
                        changed[i] = Win.Differ(left + x * Side * 4, right + x * Side * 4,
                            new UIntPtr((uint)Math.Min(Side, Area.Width - x * Side) * 4)) != 0;
            }
            return changed;
        }

        int[] Pixels(Copy copy, Rectangle box)
        {
            var pixels = new int[box.Width * box.Height];
            for (int y = 0; y < box.Height; y++) Marshal.Copy(copy.Bits + (box.Y + y) * copy.Stride + box.X * 4, pixels, y * box.Width, box.Width);
            return pixels;
        }

        /// Around the pixels of a square that are not the same in both.
        Rectangle Differ(Copy a, Copy b, int i)
        {
            Rectangle box = Square(i);
            int[] left = Pixels(a, box), right = Pixels(b, box);
            int x0 = box.Width, y0 = box.Height, x1 = -1, y1 = -1;
            for (int at = 0; at < left.Length; at++)
            {
                if (left[at] == right[at]) continue;
                int x = at % box.Width, y = at / box.Width;
                x0 = Math.Min(x0, x); x1 = Math.Max(x1, x); y0 = Math.Min(y0, y); y1 = Math.Max(y1, y);
            }
            return x1 < 0 ? Rectangle.Empty : new Rectangle(box.X + x0, box.Y + y0, x1 - x0 + 1, y1 - y0 + 1);
        }

        ulong Hash(Copy copy, int i)
        {
            ulong hash = 14695981039346656037;
            foreach (int pixel in Pixels(copy, Square(i))) hash = unchecked((hash ^ (uint)pixel) * 1099511628211);
            return hash;
        }

        /// Squares that touch each other belong together.
        IEnumerable<List<int>> Groups(bool[] changed)
        {
            var seen = new bool[changed.Length];
            for (int start = 0; start < changed.Length; start++)
            {
                if (!changed[start] || seen[start]) continue;
                var group = new List<int> { start };
                seen[start] = true;
                for (int at = 0; at < group.Count; at++)
                    for (int y = Math.Max(0, group[at] / across - 1); y <= Math.Min(down - 1, group[at] / across + 1); y++)
                        for (int x = Math.Max(0, group[at] % across - 1); x <= Math.Min(across - 1, group[at] % across + 1); x++)
                            if (changed[y * across + x] && !seen[y * across + x]) { seen[y * across + x] = true; group.Add(y * across + x); }
                yield return group;
            }
        }
    }

    static partial class See
    {
        const int Pace = 45;                    // milliseconds from one copy to the next
        static Copy known, spare;       // the monitor as it was at the newest of the last picture and the last watching; memory for the next one
        static Squares squares;
        static int seen;                        // when that was
        static bool real;                       // `known` is a copy of the screen, and not put together from windows
        static List<Rectangle> covered = new List<Rectangle>();             // where our own windows showed in it
        static Dictionary<IntPtr, Rectangle> elsewhere = new Dictionary<IntPtr, Rectangle>();   // the windows on the other monitors then

        static Copy Spare(Rectangle area)
        {
            if (spare != null && spare.Area != area) { spare.Dispose(); spare = null; }
            return spare ?? (spare = new Copy(area));
        }

        /// A picture was taken: from now on everything is compared with this moment.
        static void Remember(Copy before, Copy picture, bool good, List<Rectangle> ours)
        {
            if (!good) before.Same(picture);
            real = good;
            covered = ours;
            elsewhere = Sight.Elsewhere(before.Area);
            Swap();
        }

        static void Swap() { Copy old = known; known = spare; spare = old; seen = Sight.Now; }

        /// The screen right before an event of the hands went out. What is different from it is the answer to that event. What the way there did,
        /// such as a button that lights up under the pointer or looks pressed for a moment, is none.
        sealed class Moment
        {
            public Copy Screen;
            public bool Real;                   // as `real` above
            public List<Rectangle> Ours;        // where our own windows showed in it
            public Point? At;                   // the place of a press
            public Rectangle Near;              // where the line for text may come to because of this event
            public IntPtr Keyboard;             // the control that had it

            public static Moment Of(Moment memory, Rectangle area)
            {
                Moment now = memory ?? new Moment();
                if (now.Screen != null && now.Screen.Area != area) { now.Screen.Dispose(); now.Screen = null; }
                if (now.Screen == null) now.Screen = new Copy(area);
                now.Ours = Sight.Ours();
                now.Real = Sight.Take(now.Screen, false);
                if (!now.Real) using (var all = new Region(area)) Sight.Fill(now.Screen, Sight.Panes(), all);
                now.Keyboard = Win.Keyboard(Sight.Keyboard());
                return now;
            }
        }
        // The last one that nobody has compared with yet; what Answered() saw last; one whose memory can be used again.
        static Moment marked, looked, spent;
        static Point? last;                     // where the last press was

        /// Whether this is only the thing at that place: a button that lights up under the pointer, looks pressed, or is left again.
        static bool Lies(Rectangle box, Point? at, Rectangle area)
        {
            return at != null && box.Contains(at.Value) && (long)box.Width * box.Height <= 0.02 * area.Width * area.Height;
        }

        /// Called on the thread of the hands, right before an event that can change something. `at`: the place of a press; null for a key. False when
        /// the screen still moves somewhere else than where the pointer came from and where it is now. The hands may wait then and call this again.
        public static bool Mark(Point? at, bool again)
        {
            Copy before = known;
            if (before == null || Sight.Locked) return true;    // nobody has looked yet, so nobody compares either
            Moment now = Moment.Of(Interlocked.Exchange(ref spent, null), before.Area), seen = again ? marked : looked;
            now.At = at;
            // A press puts the line for text into its own row, and a key anywhere.
            now.Near = at == null ? before.Area : new Rectangle(before.Area.X, at.Value.Y - 30, before.Area.Width, 60);
            Squares all = squares;
            bool rests = all == null || all.Area != now.Screen.Area || (seen == null ? real : seen.Real) != now.Real;
            if (!rests)
            {
                List<Rectangle> ours = (seen == null ? covered : seen.Ours).Concat(now.Ours).ToList();
                rests = all.Differences(seen == null ? before : seen.Screen, now.Screen, all.Area, ours, Rectangle.Empty)
                    .All(box => Lies(box, at, all.Area) || Lies(box, last, all.Area));
            }
            Done(Interlocked.Exchange(ref marked, now));
            Done(Interlocked.Exchange(ref looked, null));
            if (rests && at != null) last = at;
            return rests;
        }

        const double Lets = 60;                 // milliseconds in which what was pressed stops looking pressed

        /// Whether this is an answer so many milliseconds after the press. What was pressed looks different for a moment by itself.
        /// `here`: where the pointer is meanwhile. What lights up there does so because of the pointer.
        static bool Answers(Moment then, List<Rectangle> effect, double since, Point? here = null)
        {
            Rectangle area = then.Screen.Area;
            return effect.Any(box => (since >= Lets || !Lies(box, then.At, area)) && (Lies(box, then.At, area) || !Lies(box, here, area)));
        }

        /// For the hands, between two events of one list: whether the last one, so many milliseconds ago, shows on the screen. True as well when
        /// nobody can know. Whether it has come to rest is seen right before the next one, see Mark.
        public static bool Answered(double since, Point? here = null)
        {
            Moment then = marked;
            Squares all = squares;
            if (then == null || all == null || all.Area != then.Screen.Area || Sight.Locked) return true;
            Moment now = Moment.Of(Interlocked.Exchange(ref spent, null), then.Screen.Area);
            bool answered = now.Real != then.Real || now.Keyboard != then.Keyboard
                || Answers(then, all.Differences(then.Screen, now.Screen, all.Area, then.Ours.Concat(now.Ours).ToList(), then.Near), since, here);
            Done(Interlocked.Exchange(ref looked, now));
            return answered;
        }

        static void Done(Moment then)
        {
            if (then != null && (then = Interlocked.Exchange(ref spent, then)) != null) then.Screen.Dispose();
        }

        /// Watches the screen until it has changed and come to rest. See desktop/port.py.
        public static Answer Stir(Map q)
        {
            if (Sight.Locked) throw Desk.Locked();
            double change = q.Number("change"), least = q.Number("still", 0.25), most = q.Number("most", 3);
            List<Pane> panes = null;
            IntPtr front = Sight.Keyboard();
            var monitors = Sight.Monitors();
            var monitor = monitors.Find(m => known != null && m.Item1 == known.Area);
            if (monitor == null)
            {
                Pane first = (panes = Sight.Panes()).Find(p => p.Handle == front);
                monitor = monitors[Most(monitors, first == null ? Rectangle.Empty : first.Box)];
                if (known != null) known.Dispose();
                known = null;
            }
            Rectangle area = monitor.Item1, part = area;
            int[] box = q.List("box").Select(Convert.ToInt32).ToArray();
            if (box.Length == 4) part = Rectangle.Intersect(area, new Rectangle(box[0], box[1], box[2], box[3]));
            Moment then = Interlocked.Exchange(ref marked, null);
            if (then != null && then.Screen.Area != area) { Done(then); then = null; }
            var effect = new List<Rectangle>();     // what is different from right before the event
            int pace = (int)Math.Min(Pace, 500 * least);        // who wants to go on quickly looks more often
            if (squares == null || squares.Area != area) squares = new Squares(area, monitor.Item2);
            squares.Begin(unchecked(Sight.Now - seen) / 1000.0);

            bool nobody = known == null, away = false, rests, start = true;
            int began = Sight.Now, copied = began;
            double busy = nobody ? 0 : -1000, passed;
            var moved = Rectangle.Empty;            // on the other monitors
            var there = new List<Rectangle>();
            while (true)
            {
                int now = Sight.Now;
                Copy fresh = Spare(area);
                List<Rectangle> ours = Sight.Ours();
                bool good = Sight.Take(fresh, false);
                // One of them may have moved while the copy was made. What is put together from windows never has them.
                ours = good ? ours.Union(Sight.Ours()).ToList() : new List<Rectangle>();
                if (!good) using (var all = new Region(area)) Sight.Fill(fresh, panes = Sight.Panes(), all);
                passed = unchecked(now - began) / 1000.0;
                // A copy and a picture that was put together never look the same.
                if (known != null && good != real) { nobody = true; known.Same(fresh); }
                if (known != null) squares.Add(known, fresh, passed, start ? 0 : unchecked(now - copied) / 1000.0, part,
                    covered.Concat(ours).ToList());
                real = good;
                covered = ours;
                copied = now;
                Swap();
                Dictionary<IntPtr, Rectangle> others = Sight.Elsewhere(area);
                if (!nobody || !start)
                    foreach (Rectangle one in others.Except(elsewhere).Concat(elsewhere.Except(others)).Select(p => p.Value))
                    {
                        moved = moved.IsEmpty ? one : Rectangle.Union(moved, one);
                        there.Add(one);
                        away = true;
                        busy = passed;
                    }
                elsewhere = others;
                start = false;
                if (Sight.IsBusy(front = Sight.Keyboard())) busy = passed;

                bool changed = nobody || away || !squares.Box(false).IsEmpty;
                if (then != null && then.Real == real && !nobody)
                {
                    effect = squares.Differences(then.Screen, known, part, then.Ours.Concat(covered).ToList(), then.Near);
                    changed = away || Win.Keyboard(front) != then.Keyboard || Answers(then, effect, 1000 * passed);
                }
                double quiet = passed - Math.Max(busy, squares.Last), wanted = !away && squares.IsSmall && squares.Last > -1 ? 2 * least : least;
                rests = quiet >= wanted;
                if (passed >= most || rests && (changed || passed >= change)) break;
                if (q.Halts != Halts) { rests = false; break; }
                if (passed >= least && squares.Fills(Place(front, ref panes))) { rests = false; break; }
                // At most half of the time goes into copying, unless somebody waits for the next copy.
                int took = unchecked(Sight.Now - now);
                Sight.Wait(Math.Max(pace < Pace ? 5 : Math.Max(1, Math.Min(took, 200)), pace - took));
            }
            bool told = then != null && then.Real == real && !nobody;
            Done(then);
            Rectangle here = squares.Box(false), moving = squares.Box(true);
            bool film = !moving.IsEmpty && squares.Fills(Place(front, ref panes));
            List<Rectangle> parts = squares.Parts().Concat(there.Distinct().Take(30)).ToList();
            if (film) parts.Add(moving);
            if (film) here = here.IsEmpty ? moving : Rectangle.Union(here, moving);
            if (away) here = here.IsEmpty ? moved : Rectangle.Union(here, moved);
            return new Answer { { "changed", nobody || !here.IsEmpty }, { "still", rests && !film },
                { "took", unchecked(Sight.Now - began) / 1000.0 },
                { "box", here.IsEmpty ? null : Desk.Numbers(here) }, { "parts", parts.Select(Desk.Numbers).ToList() },
                { "restless", moving.IsEmpty ? null : Desk.Numbers(moving) },
                { "effect", told ? effect.Concat(there.Distinct().Take(30)).Select(Desk.Numbers).ToList() : null } };
        }

        static Rectangle Place(IntPtr window, ref List<Pane> panes)
        {
            Pane one = (panes ?? (panes = Sight.Panes())).Find(p => p.Handle == window);
            return one == null ? Rectangle.Empty : one.Box;
        }
    }
}
