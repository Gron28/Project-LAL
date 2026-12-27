// What makes the small form of the window of a call a bar of glass: the rim around it. The bar itself is the window of call.cs, cut to a round
// form, and Windows can only cut it with hard edges. The rim is a sheet above it that hides them. In the bar it tells how the work stands, see
// sign.cs; the same glass beside a button that Air asks about has no colour. While the glass changes its size, all of it is on that sheet, words and
// edge in one picture, because Windows shows a window and what stands in it one after the other when they move.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Linq;
using System.Text.RegularExpressions;
using System.Windows.Forms;

namespace Air
{
    /// How something goes to its place like on a spring: a little too far, and back.
    static class Spring
    {
        /// Where it is after so many seconds: 0 at the beginning, 1 at the end. `period` in seconds; with `damping` 1 it never goes too far.
        public static double At(double t, double period, double damping)
        {
            if (t <= 0) return 0;
            double w = 2 * Math.PI / period, q = w * Math.Sqrt(1 - damping * damping);
            return 1 - Math.Exp(-damping * w * t) * (Math.Cos(q * t) + damping * w / q * Math.Sin(q * t));
        }

        /// After how many seconds less than half a pixel is left of a way of this length.
        public static double Rests(double far, double period, double damping)
        {
            return Math.Log(Math.Max(1.2, 2 * far)) / (damping * 2 * Math.PI / period);
        }

        /// The damping with which this way goes too far by `most` at the most: a short one swings, and a long one does not lurch.
        public static double Lively(double far, double most)
        {
            double part = Math.Log(Math.Max(0.0001, Math.Min(1, most / Math.Max(1, far))));
            return Math.Max(0.42, Math.Min(0.92, -part / Math.Sqrt(Math.PI * Math.PI + part * part)));
        }
    }

    /// Makes a window a piece of glass that goes from one size to the next. The window is at its new place at once, but hardly there: it only gets
    /// the mouse. What one sees until it rests is a picture of it on the rim, a whole one each time. The mark in it goes on living, and the old words
    /// fade into the new ones.
    class Glass
    {
        const double Grows = 0.18, Closes = 0.14, Fades = 0.6;  // seconds; and the part of them after which only the new words are left
        const double Period = 0.36, Over = 5;                   // it springs only when it comes: seconds, and pixels that it goes too far
        readonly Form window;
        readonly Action<bool> seen;                     // shows the window, or leaves so little of it that it still gets the mouse
        readonly Action<Graphics> lives;                // draws what moves by itself in it; null: the glass opens over words that stand still
        readonly Rim rim;
        readonly Timer timer = new Timer { Interval = 10 };
        readonly Stopwatch clock = new Stopwatch();
        Rectangle from, goal, now;              // as it is seen, on the screen
        Bitmap before, after, inside;           // the window as it was and as it will be, and the two in one
        double damping, lasts;
        bool springs, held, moves;              // held: its picture stands there while the window is changed
        float pill, scale = 1;
        int much = 255;
        Tuple<Rectangle, Rectangle> cut;

        /// `edge` draws the edge of it, when it has one that tells something.
        /// `line` is the colour of its edge when it is only a line, and white when nobody says so.
        public Glass(Form window, Action<bool> seen, Action<Graphics> lives = null, Action<Graphics, Rectangle, float, float> edge = null,
                     Func<Color> line = null)
        {
            rim = new Rim(edge, line);
            this.window = window;
            this.seen = seen;
            this.lives = lives;
            timer.Tick += delegate { Step(); };
        }

        public void Belongs() { rim.Above(window.Handle); }

        /// `pill`: how high it is as one row, which gives the form of its ends. `much`: how much of it is seen, of 255.
        public void Wear(float pill, float scale, int much)
        {
            this.pill = pill;
            this.scale = scale;
            this.much = much;
        }

        /// The window is about to be changed, and nobody shall see that piece by piece: its picture stands above it until Go has done its part.
        public void Hold()
        {
            if (held || moves || now.IsEmpty || !window.Visible) return;
            held = true;
            Keep(ref before, Picture());
            from = goal = now;
            Frame();
        }

        /// To this place. `opens`: where it comes from, when it was not there before.
        public void Go(Rectangle to, bool jumps, Rectangle? opens = null)
        {
            Rectangle start = opens ?? (now.IsEmpty ? window.Bounds : now);
            if (jumps || start == to && !moves) { goal = to; Rests(); return; }
            if (moves && to == goal) { Keep(ref after, Picture()); return; }       // it is on its way; only the words may be others
            if (moves) Keep(ref before, new Bitmap(inside));
            else if (opens != null) Keep(ref before, null);
            Keep(ref after, null);
            moves = true;
            held = false;
            from = now = start;
            goal = to;
            springs = opens != null;
            double far = new[] { from.Left - to.Left, from.Top - to.Top, from.Right - to.Right, from.Bottom - to.Bottom }.Max(d => Math.Abs(d));
            damping = Spring.Lively(far, Over * scale);
            lasts = springs ? Spring.Rests(far, Period, damping) : to.Width * to.Height < start.Width * start.Height ? Closes : Grows;
            clock.Reset();                              // it begins when all is ready
            Frame();
            Win.DwmFlush();                             // only when the picture is on the screen, the window below it goes
            seen(false);
            window.Bounds = to;
            Shape();
            Keep(ref after, Picture());
            clock.Start();
            timer.Start();
        }

        /// Whatever it was doing, it is there now.
        public void Rests()
        {
            timer.Stop();
            Rectangle there = goal;
            window.Bounds = there;
            if (window.Visible)
            {
                now = goal = there;
                Shape();
                Win.Paint(window.Handle);                   // before it is seen, all of it is drawn
            }
            bool below = moves;
            held = moves = false;
            seen(true);
            if (below) Win.DwmFlush();                  // and here the other way round
            if (window.Visible) Edge();                 // otherwise it gets its form and its edge when it is shown
            Keep(ref before, null);
            Keep(ref after, null);
            Keep(ref inside, null);
        }

        public void Settle() { if (held || moves) Rests(); }

        void Step()
        {
            Win.DwmFlush();                             // right after a picture of the screen, so that each of the next ones gets its own
            double t = clock.Elapsed.TotalSeconds;
            if (t >= lasts) { Rests(); return; }
            double part = springs ? Spring.At(t, Period, damping) : 1 - Math.Pow(1 - t / lasts, 3);
            Func<int, int, int> at = (a, b) => (int)Math.Round(a + (b - a) * part);
            now = Rectangle.FromLTRB(at(from.Left, goal.Left), at(from.Top, goal.Top), at(from.Right, goal.Right), at(from.Bottom, goal.Bottom));
            Frame();
        }

        float Round { get { return Math.Min(now.Height, pill) / 2f; } }

        GraphicsPath Form(int x, int y)     // its hard edge lies half a pixel further inside, below the line of the rim
        {
            return Tone.Round(x + 0.5f, y + 0.5f, now.Width - 1, now.Height - 1, Round);
        }

        /// The form of the window, which is that of the glass when it rests.
        void Shape()
        {
            Tuple<Rectangle, Rectangle> wanted = Tuple.Create(goal, window.Bounds);
            if (wanted.Equals(cut)) return;
            cut = wanted;
            Rectangle there = now;
            now = goal;
            using (GraphicsPath path = Form(now.X - window.Left, now.Y - window.Top)) window.Region = new Region(path);
            now = there;
        }

        void Edge() { rim.Around(now, Round, scale); }

        /// The glass as it is right now: its body, the words, the mark and the edge.
        void Frame()
        {
            Rectangle all = Rectangle.Union(from, goal);
            double part = !moves ? 0 : after == null ? 0 : Math.Min(1, clock.Elapsed.TotalSeconds / (lasts * Fades));
            Size room = new Size(Math.Max(now.Width, all.Width), Math.Max(now.Height, all.Height));
            if (inside == null || inside.Width < room.Width || inside.Height < room.Height)
                Keep(ref inside, new Bitmap(room.Width + 16, room.Height + 16, PixelFormat.Format32bppRgb));
            Point old = lives != null ? Point.Empty : new Point(from.X - now.X, from.Y - now.Y),
                fresh = lives != null ? Point.Empty : new Point(goal.X - now.X, goal.Y - now.Y);
            using (Graphics g = Graphics.FromImage(inside))
            {
                g.Clear(Tone.Back);
                if (before != null) Faint(g, before, old, 1);
                if (after != null) Faint(g, after, fresh, part);
                if (lives != null) lives(g);
            }
            rim.Shows(now, Round, scale, Rectangle.Inflate(all, 16, 16), g =>
            {
                GraphicsState saved = g.Save();
                using (GraphicsPath path = Form(now.X, now.Y)) g.SetClip(path, CombineMode.Intersect);
                Faint(g, inside, now.Location, much / 255.0);
                g.Restore(saved);
            });
        }

        static void Faint(Graphics g, Bitmap picture, Point at, double much)
        {
            if (much <= 0) return;
            g.InterpolationMode = InterpolationMode.NearestNeighbor;            // it is as large as it was
            using (var how = new ImageAttributes())
            {
                how.SetColorMatrix(new ColorMatrix { Matrix33 = (float)much });
                g.DrawImage(picture, new Rectangle(at, picture.Size), 0, 0, picture.Width, picture.Height, GraphicsUnit.Pixel, how);
            }
        }

        Bitmap Picture()
        {
            var picture = new Bitmap(Math.Max(1, window.Width), Math.Max(1, window.Height), PixelFormat.Format32bppRgb);
            window.DrawToBitmap(picture, new Rectangle(Point.Empty, picture.Size));
            return picture;
        }

        static void Keep(ref Bitmap place, Bitmap picture) { if (place != null) place.Dispose(); place = picture; }

        /// The owner may have moved it, or it has another edge.
        public void Cut()
        {
            if (held || moves) return;
            now = goal = window.Bounds;
            Shape();
            Edge();
        }

        /// The edge is another one now.
        public void Again() { if (rim.Shown && !moves && !held) rim.Again(); }

        /// It goes away: it fades where it is, or runs into this place. The window itself is gone at once, so it is in the way of no press.
        public void Leaves(Rectangle? into)
        {
            if (!window.Visible) { Gone(); return; }
            Settle();
            Rectangle room = rim.Room;
            var picture = new Bitmap(room.Width, room.Height, PixelFormat.Format32bppPArgb);
            using (Graphics g = Graphics.FromImage(picture)) using (Bitmap words = Picture())
            using (GraphicsPath path = Tone.Round(now.X, now.Y, now.Width, now.Height, Round))
            {
                g.TranslateTransform(-room.X, -room.Y);
                g.SetClip(path);
                Faint(g, words, now.Location, 1);
                g.ResetClip();
                rim.Draw(g);
            }
            window.Hide();
            now = Rectangle.Empty;
            cut = null;
            rim.Leaves(picture, Stage.Moves ? into : null);
        }

        /// It is no glass any more.
        public void Gone()
        {
            timer.Stop();
            if (held || moves) { held = moves = false; seen(true); }
            now = Rectangle.Empty;
            cut = null;
            rim.Gone();
        }
    }

    /// The edge of the glass: a thin bright line, a gloss, and one soft shadow.
    class Rim : Sheet
    {
        const int Space = 20;                   // around the window, for the shadow
        const double Fades = 0.14, Runs = 0.19;
        static readonly Color Shade = Color.FromArgb(0x22, 0x28, 0x26);
        readonly Timer timer = new Timer { Interval = 15 };         // only while it goes away
        readonly Stopwatch clock = new Stopwatch();
        Rectangle box;
        float round, scale = 1;
        Bitmap last;                            // how it looked when it began to go away
        Rectangle place;
        Rectangle? into;

        readonly Action<Graphics, Rectangle, float, float> edge;
        readonly Func<Color> line;

        public Rim(Action<Graphics, Rectangle, float, float> edge, Func<Color> line = null)
        {
            this.edge = edge;
            this.line = line ?? (() => Color.White);
            timer.Tick += delegate { Leave(); };
        }

        /// Its light is another one, at the same place: thirty times a second while it thinks. So the paper is kept, and Windows is not asked
        /// each time to put it above all others.
        public void Again()
        {
            if (last == null) Paint(Room, null);
        }
        Leaf paper;

        void Paint(Rectangle room, Action<Graphics> below)
        {
            if (paper == null || paper.Box != room) { Forget(); paper = new Leaf(room); }
            else paper.Pen.Clear(Color.Transparent);
            if (below != null) below(paper.Pen);
            Draw(paper.Pen);
            paper.Finish();
            Put(paper, Point.Empty);
        }

        void Forget() { if (paper != null) paper.Dispose(); paper = null; }

        /// It belongs to this window from now on, and Windows keeps it above.
        public void Above(IntPtr window) { if (IntPtr.Size == 8) SetWindowLongPtrW(Handle, -8, window); }
        [System.Runtime.InteropServices.DllImport("user32.dll")] static extern IntPtr SetWindowLongPtrW(IntPtr window, int which, IntPtr value);

        public Rectangle Room { get { return Rectangle.Inflate(box, (int)(Space * scale), (int)(Space * scale)); } }

        /// Only the edge; the glass is a window below it.
        public void Around(Rectangle box, float round, float scale)
        {
            if (Shown && last == null && !whole && box == this.box && round == this.round && scale == this.scale) return;
            Stays();
            this.box = box;
            this.round = round;
            this.scale = scale;
            whole = false;
            Show(Room, Draw);
        }

        /// One picture of a movement, with all that is inside of the edge. All of them have the same `room`, so only what is in it changes.
        public void Shows(Rectangle box, float round, float scale, Rectangle room, Action<Graphics> inside)
        {
            Stays();
            this.box = box;
            this.round = round;
            this.scale = scale;
            whole = true;
            Paint(Rectangle.Inflate(room, (int)(Space * scale), (int)(Space * scale)), inside);
        }
        bool whole;                             // it shows more than the edge

        public void Gone() { Stays(); Forget(); Hide(); }

        void Stays()
        {
            timer.Stop();
            if (last != null) last.Dispose();
            last = null;
            Fade = 255;
        }

        public void Leaves(Bitmap picture, Rectangle? into)
        {
            Stays();
            last = picture;
            place = Room;
            this.into = into;
            clock.Restart();
            timer.Start();
            Leave();
        }

        void Leave()
        {
            double part = clock.Elapsed.TotalSeconds / (into == null ? Fades : Runs), far = part * part;
            if (part >= 1) { Gone(); return; }
            Rectangle to = into ?? place;
            Func<int, int, int> at = (a, b) => (int)Math.Round(a + (b - a) * far);
            var all = Rectangle.FromLTRB(at(place.Left, to.Left), at(place.Top, to.Top), at(place.Right, to.Right), at(place.Bottom, to.Bottom));
            Fade = (byte)(255 * (into == null ? 1 - part : 1 - far * far));
            Show(all, g => g.DrawImage(last, all));
        }

        public void Draw(Graphics g)
        {
            if (edge != null) { edge(g, box, round, scale); return; }
            float thick = Math.Max(1.4f, 1.8f * scale), inset = thick / 4;
            using (GraphicsPath line = Tone.Round(box.X + inset, box.Y + inset, box.Width - 2 * inset, box.Height - 2 * inset, round))
            {
                GraphicsState before = g.Save();
                if (Tone.Strong) { using (var pen = new Pen(Tone.Edge, 1.2f * thick)) g.DrawPath(pen, line); return; }
                g.SetClip(line, CombineMode.Exclude);           // nothing of the shadow falls onto the glass itself
                using (var lower = (GraphicsPath)line.Clone()) using (var down = new Matrix(1, 0, 0, 1, 0, 3.5f * scale))
                {
                    lower.Transform(down);
                    for (int i = 8; i > 0; i--)
                        using (var pen = new Pen(Color.FromArgb(4, Shade), i * 3.4f * scale) { LineJoin = LineJoin.Round }) g.DrawPath(pen, lower);
                }
                using (var pen = new Pen(Color.FromArgb(34, Shade), 2.2f * Math.Max(1, scale))) g.DrawPath(pen, line);
                g.Restore(before);
                using (var pen = new Pen(this.line(), thick)) g.DrawPath(pen, line);
                Gloss(g);
            }
        }

        /// The upper part of the glass is a little lighter.
        void Gloss(Graphics g)
        {
            float inside = 2 * scale, high = Math.Min(box.Height, 40 * scale) * 0.46f;
            GraphicsState before = g.Save();
            using (GraphicsPath glass = Tone.Round(box.X + inside, box.Y + inside, box.Width - 2 * inside, box.Height - 2 * inside, round - inside))
            using (var light = new LinearGradientBrush(new RectangleF(box.X, box.Y - 1, box.Width, high + 2), Color.FromArgb(70, Color.White),
                                                       Color.FromArgb(0, Color.White), 90f))
            {
                g.SetClip(new RectangleF(box.X, box.Y, box.Width, high));
                g.FillPath(light, glass);
            }
            g.Restore(before);
        }
    }

    /// The frame around the button that a question is about. It is also the clock of the question: it drains, from the top on, until the time is up.
    /// With a yes it closes and turns green.
    class Frame : Sheet
    {
        const double Draws = 0.32, Closes = 0.16, Glad = 0.14, Sinks = 0.26, Fades = 0.14;
        readonly Timer timer = new Timer();
        readonly Stopwatch clock = new Stopwatch(), waits = new Stopwatch();
        Rectangle box;
        PointF[] way;
        double[] until;                         // how long the way is up to each of these points
        float scale;
        double left, whole, before;             // seconds that are left, of so many; without an end `whole` is 0. How full it was before the yes
        string state = "";                      // "comes", "stands", "yes" or "goes"

        public Frame() { timer.Tick += delegate { Paint(); }; }

        public void Around(Rectangle box, float scale)
        {
            this.box = box;
            this.scale = scale;
            float space = 5 * scale, round = 11 * scale;
            Path(RectangleF.Inflate(box, space, space), round);
            Begin(Stage.Moves ? "comes" : "stands");
        }

        /// So many seconds are left. 0: it waits without an end.
        public void Remains(double left, double whole)
        {
            this.left = left;
            this.whole = left <= 0 ? 0 : Math.Max(left, whole);
            waits.Restart();
            if (state == "stands") Begin("stands");
        }

        public void Yes() { if (Shown) { before = Part; Begin("yes"); } }
        public void Leaves() { if (Shown) Begin("goes"); }
        public void Gone() { state = ""; timer.Stop(); Hide(); }

        double Part { get { return whole <= 0 ? 1 : Math.Max(0, Math.Min(1, (left - waits.Elapsed.TotalSeconds) / whole)); } }

        void Begin(string how)
        {
            state = how;
            clock.Restart();
            // While it stands, four pictures a second at the most, and none that nobody could tell from the one before.
            timer.Interval = how != "stands" ? 15 : (int)Math.Max(250, Math.Min(2000, 1000 * whole / until.Last()));
            timer.Enabled = how != "stands" || whole > 0;
            Paint();
        }

        void Paint()
        {
            double t = clock.Elapsed.TotalSeconds, part = Part, seen = 1;
            Color ink = Tone.Strong ? Tone.Fill : Tone.Warn;
            if (state == "comes" && t >= Draws) { Begin("stands"); return; }
            if (state == "comes") part *= Peak.Eased(t / Draws);
            if (state == "yes")
            {
                double closed = Stage.Moves ? Math.Min(1, t / Closes) : 1;
                part = before + (1 - before) * closed;
                if (!Tone.Strong) ink = Tone.Mix(ink, Tone.Good, closed);
                seen = 1 - (t - Closes - Glad) / Sinks;
            }
            if (state == "goes") seen = 1 - t / Fades;
            if (seen <= 0) { Gone(); return; }
            Fade = (byte)(255 * Math.Min(1, seen));
            Rectangle all = box;
            all.Inflate((int)(10 * scale), (int)(10 * scale));
            Show(all, g => Draw(g, part, ink));
        }

        void Draw(Graphics g, double part, Color ink)
        {
            Color open = Tone.Strong ? Tone.Back : Color.FromArgb(225, Taste.Pale(Tone.Warm, 0.7));
            using (var track = new Pen(open, 3.4f * scale) { LineJoin = LineJoin.Round })
                g.DrawPolygon(track, way);
            if (part <= 0) return;
            using (var pen = new Pen(ink, 3.4f * scale) { StartCap = LineCap.Round, EndCap = LineCap.Round, LineJoin = LineJoin.Round })
                if (part >= 1) g.DrawPolygon(pen, way);
                else
                {
                    double from = (1 - part) * until.Last();
                    int i = Math.Max(1, Array.FindIndex(until, u => u >= from));
                    var share = (float)((from - until[i - 1]) / Math.Max(0.001, until[i] - until[i - 1]));
                    var first = new PointF(way[i - 1].X + share * (way[i].X - way[i - 1].X), way[i - 1].Y + share * (way[i].Y - way[i - 1].Y));
                    g.DrawLines(pen, new[] { first }.Concat(way.Skip(i)).ToArray());
                }
        }

        /// Once round, from the middle of the upper side on.
        void Path(RectangleF box, float round)
        {
            float r = 2 * Math.Min(round, box.Height / 2), middle = box.X + box.Width / 2;
            using (var path = new GraphicsPath())
            {
                path.AddLine(middle, box.Y, box.Right - r / 2, box.Y);
                path.AddArc(box.Right - r, box.Y, r, r, 270, 90);
                path.AddArc(box.Right - r, box.Bottom - r, r, r, 0, 90);
                path.AddArc(box.X, box.Bottom - r, r, r, 90, 90);
                path.AddArc(box.X, box.Y, r, r, 180, 90);
                path.AddLine(box.X + r / 2, box.Y, middle, box.Y);
                path.Flatten(null, 0.2f);
                way = path.PathPoints;
            }
            until = new double[way.Length];
            for (int i = 1; i < way.Length; i++)
                until[i] = until[i - 1] + Math.Sqrt(Math.Pow(way[i].X - way[i - 1].X, 2) + Math.Pow(way[i].Y - way[i - 1].Y, 2));
        }
    }

    /// What would be sent, on a card of its own.
    class Quote : Caption
    {
        public int Pad = 8;

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.Clear(Tone.Back);
            if (Height <= 2 * Pad) return;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            using (GraphicsPath card = Tone.Round(0.5f, 0.5f, Width - 1, Height - 1, Pad)) using (var paper = new SolidBrush(Tone.Quiet))
                g.FillPath(paper, card);
            TextRenderer.DrawText(g, Text, Font, new Rectangle(Pad, Pad, Width - 2 * Pad, Height - 2 * Pad), ForeColor, Tone.Wrapped);
        }
    }

    /// A question right at the button that it is about: a small pill of glass beside the button, never over it, and a frame around the button. It
    /// never takes the keyboard. When the button moves with its window, it goes along; when nobody knows any more whether the button is there, it
    /// goes away, and the question stands in the bar.
    class Beside : Form
    {
        const int Gap = 16, Widest = 440, Rows = 6;     // pixels without scaling; so many lines of a text can be shown here, or it is one for the bar
        const int Rest = 700;                   // milliseconds in which it takes no press: that one was meant for what lay here before
        const int Framed = 110, Opens = 230;    // milliseconds: the peak sets off first, then the frame comes, and then the pill
        readonly Caption asked = new Caption(), why = new Caption();
        readonly Quote detail = new Quote();
        readonly List<Push> buttons = new List<Push>();
        readonly Glass glass;
        readonly Frame frame = new Frame();
        readonly Timer watch = new Timer { Interval = 200 }, comes = new Timer();
        readonly Action lost;
        readonly Func<Rectangle> others;        // where the window of the call is
        IntPtr window;
        Rectangle box, place, goal;             // of the button, of its window, and of the pill
        Caret.Question named;
        string name;
        int looks, other, shown;                // other: so many times in a row something else had the button's place
        bool moved;
        float scale = 1;
        double larger = 1;

        public bool Stands { get; private set; }

        public Beside(Func<Rectangle> others, Action lost)
        {
            this.others = others;
            this.lost = lost;
            SetStyle(Tone.Drawn, true);
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.Manual;
            AutoScaleMode = AutoScaleMode.None;
            ShowInTaskbar = false;
            TopMost = true;
            BackColor = Tone.Back;
            glass = new Glass(this, yes => { if (IsHandleCreated) SetLayeredWindowAttributes(Handle, 0, (byte)(yes ? 250 : 1), 2); });
            watch.Tick += delegate { Watch(); };
            comes.Tick += delegate { Come(); };
            Controls.AddRange(new Control[] { asked, why, detail });
        }

        protected override CreateParams CreateParams
        {
            get
            {
                CreateParams made = base.CreateParams;
                made.ExStyle |= 0x08000000 | 0x80 | 0x80000;        // never active, not in the task switcher, layered
                return made;
            }
        }

        protected override bool ShowWithoutActivation { get { return true; } }

        protected override void OnHandleCreated(EventArgs e)
        {
            base.OnHandleCreated(e);
            glass.Belongs();
            Win.SetWindowDisplayAffinity(Handle, 0x11);
            SetLayeredWindowAttributes(Handle, 0, 250, 2);
        }
        [System.Runtime.InteropServices.DllImport("user32.dll")]
        static extern bool SetLayeredWindowAttributes(IntPtr window, uint key, byte alpha, uint how);

        protected override void OnPaintBackground(PaintEventArgs e) { e.Graphics.Clear(Tone.Back); }

        protected override void OnFormClosing(FormClosingEventArgs e) { e.Cancel = e.CloseReason == CloseReason.UserClosing; base.OnFormClosing(e); }

        /// Whether it can stand there: the place is seen, there is room beside it, and all of the question fits. `answers`: (what stands on it,
        /// whether it is the yes, what a press does), from left to right.
        public bool Ask(Map q, List<Tuple<string, bool, Action>> answers, double larger)
        {
            Gone();
            double[] near = q.List("near").Select(Convert.ToDouble).ToArray();
            if (near.Length != 4 || near[2] < 1 || near[3] < 1 || answers.Count < 1 || answers.Count > 3) return false;
            box = Rectangle.Round(new RectangleF((float)near[0], (float)near[1], (float)near[2], (float)near[3]));
            window = Desk.At(Middle);
            if (window == IntPtr.Zero || !Win.IsWindowVisible(window)) return false;
            place = Desk.Frame(window);
            this.larger = larger;
            string text = Desk.Clean(q.Text("text"));
            Match parts = Regex.Match(text, @"^(.*?\?)\s+(\S.*)$");           // the question itself, and what is to be known about it
            asked.Text = parts.Success ? parts.Groups[1].Value : text;
            why.Text = parts.Success ? parts.Groups[2].Value : "";
            detail.Text = q.Text("detail").Replace("\r\n", "\n").Trim('\n');
            Text = text;
            foreach (Push old in buttons) old.Dispose();
            buttons.Clear();
            foreach (var one in answers)
                buttons.Add(new Push(Push.Look.Answer, "", () => { if (unchecked(Environment.TickCount - shown) >= Rest) one.Item3(); })
                    { Text = one.Item1, Yes = one.Item2, TakesKeyboard = false });
            Controls.AddRange(buttons.ToArray());
            if (!Stand()) return false;
            frame.Remains(q.Number("seconds"), q.Number("seconds"));
            named = null;
            name = null;
            looks = other = 0;
            moved = false;
            watch.Start();
            return Stands = true;
        }

        /// So many seconds are left. 0: the question waits without an end.
        public void Remains(double seconds, double whole) { if (Stands) frame.Remains(seconds, whole); }

        /// It was answered, or nobody waits any more. With a yes everything runs into the button that is pressed now.
        public void Ends(bool yes)
        {
            if (!Stands) return;
            Stands = false;
            watch.Stop();
            comes.Stop();
            if (yes) frame.Yes(); else frame.Leaves();
            glass.Leaves(yes ? box : (Rectangle?)null);
        }

        public void Gone()
        {
            Stands = false;
            watch.Stop();
            Away();
        }

        void Away()
        {
            comes.Stop();
            frame.Gone();
            glass.Gone();
            if (Visible) Hide();
        }

        Point Middle { get { return new Point(box.X + box.Width / 2, box.Y + box.Height / 2); } }
        /// Where the drop points: the lower right part of the button, so that its word can still be read.
        Point Tip { get { return new Point(Math.Max(Middle.X, box.Right - Px(15)), Math.Max(Middle.Y, box.Bottom - Px(9))); } }

        bool Stand()
        {
            Rectangle work;
            float wanted = Phone.Scaling(Middle, larger, out work);
            if (!work.Contains(Middle)) { if (!Desk.Monitor(box).Item1.Contains(Middle)) return false; }
            scale = Math.Min(wanted, work.Width / (Widest + 4f * Gap));
            Size size = Lay();
            if (size.IsEmpty) return false;
            Rectangle? found = Room(box, size, work, others(), Px(Gap));
            if (found == null || Handle == IntPtr.Zero) return false;
            goal = found.Value;
            Peak.Asks(Tip);
            comes.Stop();
            if (Stage.Moves) { comes.Interval = Framed; comes.Start(); }
            else { frame.Around(box, scale); Open(); }
            return true;
        }

        /// First the frame, and a moment later the pill.
        void Come()
        {
            comes.Stop();
            if (comes.Interval == Opens - Framed) { Open(); return; }
            frame.Around(box, scale);
            comes.Interval = Opens - Framed;
            comes.Start();
        }

        /// It grows out of the peak that has just come there.
        void Open()
        {
            glass.Wear(Px(46), scale, 250);
            if (!Visible) { SetLayeredWindowAttributes(Handle, 0, 1, 2); Show(); }          // its glass is what one sees first
            glass.Go(goal, !Stage.Moves || Tone.Strong, new Rectangle(Tip.X, Tip.Y, Px(20), Px(20)));
            Win.SetWindowPos(Handle, new IntPtr(-1), 0, 0, 0, 0, 0x13);
            Invalidate(true);
            shown = Environment.TickCount;
        }

        /// Below the button, or above it, or at a side: where there is room, and never over it. Its yes comes to lie near the drop.
        public static Rectangle? Room(Rectangle box, Size size, Rectangle work, Rectangle other, int gap)
        {
            work.Inflate(-gap / 2, -gap / 2);
            if (size.Width > work.Width || size.Height > work.Height) return null;
            Func<int, int, int, int> within = (least, most, wanted) => Math.Max(least, Math.Min(most, wanted));
            int x = within(work.Left, work.Right - size.Width, box.Right + gap / 2 - size.Width);
            int y = within(work.Top, work.Bottom - size.Height, box.Y + (box.Height - size.Height) / 2);
            // A button in the taskbar lies outside of the room for windows, and the pill as near to it as that room allows.
            int below = Math.Max(work.Top, box.Bottom + gap), above = Math.Min(work.Bottom, box.Top - gap) - size.Height;
            Rectangle[] all = { new Rectangle(new Point(x, below), size), new Rectangle(new Point(x, above), size),
                new Rectangle(new Point(box.Right + gap, y), size), new Rectangle(new Point(box.Left - gap - size.Width, y), size) };
            foreach (Rectangle one in all) if (work.Contains(one) && !one.IntersectsWith(other)) return one;
            return null;
        }

        int Px(double size) { return (int)Math.Round(size * scale); }
        Font Face(double size, bool bold = false) { return Tone.Face(size * scale, Tone.Kind(size, bold)); }

        /// Everything in its place: one line if it can be, and otherwise the answers below the words. Returns how large it is, or nothing when the
        /// text is too long for here.
        Size Lay()
        {
            Font large = Face(15, true), little = Face(13);
            asked.Font = large;
            why.Font = detail.Font = little;
            asked.ForeColor = detail.ForeColor = Tone.Ink;
            why.ForeColor = Tone.Firm;
            int pad = Px(18), end = Px(5), tall = Px(36), space = Px(4), all = 0;
            foreach (Push button in buttons)
            {
                button.Font = large;
                button.SetBounds(0, 0, Math.Max(Px(52), Tone.Long(button.Text, large) + Px(32)), tall);
                all += button.Width + (all > 0 ? space : 0);
            }
            int natural = Math.Max(Tone.Long(asked.Text, large), why.Text == "" ? 0 : Tone.Long(why.Text, little)) + Px(3);
            Func<int, int> high = width => Tone.Tall(asked.Text, large, width) + (why.Text == "" ? 0 : Tone.Tall(why.Text, little, width));
            int wide = Math.Min(natural, Px(Widest) - pad - Px(12) - all - end);
            bool row = detail.Text == "" && wide >= Px(150) && high(wide) <= Px(62) || detail.Text == "" && wide == natural;
            if (!row) wide = Math.Min(Px(Widest) - 2 * pad, Math.Max(natural, all + end - pad));
            int rows = high(wide), whole = Math.Max(Px(46), rows + Px(18)), y = row ? (whole - rows) / 2 : Px(13);
            asked.SetBounds(pad, y, wide, Tone.Tall(asked.Text, large, wide));
            why.Visible = why.Text != "";
            why.SetBounds(pad, asked.Bottom, wide, why.Text == "" ? 0 : Tone.Tall(why.Text, little, wide));
            int right = pad + wide, down = y + rows;
            detail.Visible = detail.Text != "";
            if (detail.Text != "")          // what `Visible` says is about the whole window, and that one is not shown yet
            {
                detail.Pad = Px(10);
                int needs = Tone.Tall(detail.Text, little, wide + 2 * Px(6) - 2 * detail.Pad - 2);
                if (needs > Rows * Tone.Row(little) + 2) return Size.Empty;
                detail.SetBounds(pad - Px(6), down + Px(9), wide + 2 * Px(6), needs + 2 * detail.Pad + 2);
                down = detail.Bottom;
            }
            if (!row) { y = down + Px(6); whole = y + tall + end; }
            int x = row ? right + Px(12) : right + pad - end - all;
            foreach (Push button in buttons)
            {
                button.Location = new Point(x, row ? (whole - tall) / 2 : y);
                x += button.Width + space;
            }
            return new Size(x - space + end, whole);
        }

        /// Whether the button is still there. It goes along with its window, once that rests again.
        void Watch()
        {
            if (!Stands) return;
            if (!Win.IsWindowVisible(window) || Win.IsIconic(window)) { Lost(); return; }
            Rectangle now = Desk.Frame(window);
            if (now.Size != place.Size) { Lost(); return; }
            if (now.Location != place.Location)
            {
                if (!moved) Away();
                moved = true;
                box.Offset(now.X - place.X, now.Y - place.Y);
                place = now;
                return;
            }
            if (Desk.At(Middle) != window || moved && !Stand()) { Lost(); return; }
            moved = false;
            // What is inside of a window can go away as well: a page that is scrolled, a dialog in it that is closed.
            if (named != null && named.Done.WaitOne(0))
            {
                string its = named.Late ? null : Caret.Plain((string)named.Answer);
                named = null;
                bool same = its == null || name == null || its == name;
                other = same ? 0 : other + 1;
                if (other > 1) { Lost(); return; }          // once may be a program that was just drawing itself anew
                if (same) name = its ?? name;
            }
            if (named == null && (looks++ % 4 == 0 || other > 0)) named = Caret.Named(window, Middle);
        }

        void Lost() { Ends(false); lost(); }
    }
}
