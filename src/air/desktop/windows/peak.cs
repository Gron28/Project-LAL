// The companion: the drop of the sign, at the place where Air works. There is only one drop: it comes out of the sign in the bar, which has none
// while it is out, and flows back into it. Its tip glides with the pointer, and a ring shows where it has clicked. While Air asks it is orange, and
// after a yes green. It never follows the owner's own hand: as soon as they move the mouse it is gone. How it looks is in sign.cs.
using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Linq;
using System.Threading;
using System.Windows.Forms;

namespace Air
{
    /// All windows here belong to a thread that does nothing else. Whoever calls gets no error and never waits, and nothing runs while nothing moves.
    static class Peak
    {
        const double Leaves = 1, Fades = 0.12, Forgotten = 20;  // seconds: after the work, to go away, and without any news
        const double Rings = 0.35, Shows = 0.08;                // the ring of a click, and until it is there
        const double Size = 13, Inside = 6;     // how long the drop is at work, and in the sign; for a screen without scaling
        const double Hangs = 1.75;              // so far below the middle of the sign the tip of it is there
        static readonly ConcurrentQueue<Action> waiting = new ConcurrentQueue<Action>();
        static volatile Turn thread;
        static int begun;
        static volatile bool seen;              // it is shown; for the thread that notices the owner's hand
        static volatile Tuple<PointF> home;     // where its tip is in the sign, or null when nobody sees that

        static Sheet sheet, ring;
        static List<Tuple<Rectangle, double, bool>> monitors;
        static double looked = -9;
        static readonly Drip drip = new Drip();
        static bool up, busy, asks, returns, running;       // busy: the window of the call says that the work goes on; returns: it goes home
        static PointF from, to;
        static double small, large, arc;        // how long it is where it comes from, and where it goes; how far its way bends
        static double seconds, began, born, last, gone = -1, leaves = -1;       // gone: since when it fades; leaves: when it goes home
        static double glad = -9;                // when the owner has said yes
        static Point hit;
        static double clicked = -9;
        static System.Windows.Forms.Timer later;

        /// Wakes the thread for the next picture. With BeginInvoke each picture would ask for the next one before Windows gets a word in, and whoever
        /// sends a message to these windows would wait until the movement is over.
        class Turn : Control
        {
            const int Next = 0x8001;
            public Turn() { CreateHandle(); }
            public void Ask() { Win.PostMessageW(Handle, Next, IntPtr.Zero, IntPtr.Zero); }
            protected override void WndProc(ref Message m) { if (m.Msg == Next) Peak.Next(); else base.WndProc(ref m); }
        }

        static double Now { get { return Stopwatch.GetTimestamp() / (double)Stopwatch.Frequency; } }

        /// How far the companion is after this part of the time. Whoever moves the pointer by it as well has the two in the same place all the way.
        public static double Eased(double part) { return part <= 0 ? 0 : part >= 1 ? 1 : part * part * (3 - 2 * part); }

        // What it is told -------------------------------------------------------------------------------------------------------------

        /// The pointer sets off now and is there after so many seconds.
        public static void Goes(Point from, Point to, double seconds)
        {
            double now = Now;
            if (!Hand.Show) return;
            Post(() =>
            {
                if (now - glad > 1) drip.Tint("on", !up);
                Go(from, to, seconds, now, false);
            });
        }

        /// A button went down here.
        public static void Clicked(Point at)
        {
            double now = Now;
            if (!Hand.Show) return;
            Post(() =>
            {
                hit = at;
                clicked = now;
                drip.Press();
                if (up && gone < 0) Rest(now + Forgotten);
            });
        }

        /// The work is over. While the window of the call says that more of it comes, the companion waits where it is.
        public static void Away() { Post(() => { if (up && !asks) Rest(Now + (busy ? Forgotten : Leaves)); }); }

        /// How the work stands, from the window of the call: see `phase` in port.py.
        public static void Works(string phase)
        {
            Post(() =>
            {
                busy = phase == "thinking" || phase == "working" || phase == "nearly";
                if (!busy && up && gone < 0 && !asks) Return();
            });
        }

        /// Where the middle of the sign is that it lives in, on the screen. Null: nobody sees it.
        public static void Lives(PointF? middle, float scale)
        {
            home = middle == null ? null : Tuple.Create(new PointF(middle.Value.X, middle.Value.Y + (float)(Hangs * scale)));
        }

        /// Air asks about what lies here, and goes there meanwhile.
        public static void Asks(Point at)
        {
            double now = Now;
            Point from;
            Win.GetCursorPos(out from);
            if (!Hand.Show) return;
            Post(() =>
            {
                drip.Tint("ask", !up);
                Flies(from, at, now, true);
            });
        }

        /// The question is over. After a yes it stays, because the press comes now; otherwise it goes home.
        public static void Answered(bool yes)
        {
            Post(() =>
            {
                if (!asks) return;
                asks = false;
                if (!up || gone >= 0) return;
                if (!yes) { Return(); return; }
                glad = Now;
                drip.Tint("done", false);
                Rest(Now + (busy ? Forgotten : Leaves));
            });
        }

        /// The owner moves the mouse themselves. Called for each of their movements, by a thread that must not wait.
        public static void Yields() { if (seen) Post(() => { if (up && gone < 0) Leave(); }); }

        /// The first time takes a moment, so it is spent before anything has to be shown.
        public static void Ready() { if (Hand.Show) Post(() => Board.Secret()); }

        static void Post(Action job)
        {
            try
            {
                waiting.Enqueue(job);
                if (Interlocked.Exchange(ref begun, 1) == 0) Program.Start("peak", Begin, ApartmentState.STA);
                Control its = thread;
                if (its != null) its.BeginInvoke((Action)Frame);
            }
            catch (Exception e) { Program.Log(e); }
        }

        static void Begin()
        {
            var made = new Turn();
            thread = made;
            made.BeginInvoke((Action)Frame);            // for what has come until now
            Application.Run();
        }

        // On its own thread -----------------------------------------------------------------------------------------------------------

        static void Go(PointF start, PointF end, double lasts, double at, bool question)
        {
            if (!Board.Secret()) return;                // it would be in every picture that Claude gets
            Tuple<PointF> its = home;
            bool fresh = !up || gone >= 0;
            small = !fresh ? Long(Math.Max(at, began)) : its != null ? Inside : Size;
            from = !fresh ? Place(Math.Max(at, began)) : its != null ? its.Item1 : start;
            large = Size;
            arc = 0;
            to = end;
            seconds = Stage.Moves ? lasts : 0;
            began = at;
            if (fresh)
            {
                born = last = at;
                drip.At(from.X, from.Y, small * Scale(Point.Round(from)));
                Call.Home(false);
            }
            up = true;
            gone = -1;
            asks = question;
            returns = false;
            Rest(question ? double.MaxValue : at + lasts + Forgotten);
        }

        /// By itself, and not together with the pointer: as quickly as the way is long, and in a bow.
        static void Flies(PointF start, PointF end, double at, bool question)
        {
            Go(start, end, 0, at, question);
            double far = Math.Sqrt(Math.Pow(to.X - from.X, 2) + Math.Pow(to.Y - from.Y, 2)) / Scale(Point.Round(end));
            if (!Stage.Moves) return;
            seconds = Math.Min(0.27, 0.13 + far * 0.0005);
            arc = Math.Min(14, far * 0.05) * Scale(Point.Round(end));
        }

        static void Rest(double until) { leaves = until; }

        /// Back into the sign. When nobody sees that, it fades where it is.
        static void Return()
        {
            Tuple<PointF> its = home;
            if (its == null || !Stage.Moves) { Leave(); return; }
            Flies(PointF.Empty, its.Item1, Now, false);
            large = Inside;
            returns = true;
        }

        static void Leave()
        {
            gone = Now;
            leaves = -1;
            Call.Home(true);                            // while it fades here, the sign has it again
        }

        static double Part(double now) { return Eased(seconds <= 0 ? 1 : (now - began) / seconds); }
        static double Long(double now) { return small + (large - small) * Part(now); }

        static PointF Place(double now)
        {
            double part = Part(now);
            return new PointF((float)(from.X + (to.X - from.X) * part), (float)(from.Y + (to.Y - from.Y) * part - arc * Math.Sin(Math.PI * part)));
        }

        /// The next picture, and as long as something moves the one after it: one for each that the screen shows.
        static void Frame()
        {
            Action job;
            while (waiting.TryDequeue(out job))
                try { job(); }
                catch (Exception e) { Program.Log(e); }
            if (running) return;                        // the next picture is on its way already
            Next();
        }

        static void Next()
        {
            running = false;
            try { running = Step(); }
            catch (Exception e) { Program.Log(e); Hide(); }
            if (!running) { Later(); return; }
            double before = Now;
            Win.DwmFlush();
            int rest = 7 - (int)((Now - before) * 1000);
            if (rest > 0) Thread.Sleep(rest);           // a screen that is off is not waited for, and a very quick one gets no more than it needs
            thread.Ask();
        }

        /// When nothing moves, it wakes up once: to go away, or to take away a ring that stands still.
        static void Later()
        {
            double next = up && leaves >= 0 ? leaves : double.MaxValue;
            if (ring != null && ring.Shown) next = Math.Min(next, clicked + Rings);
            if (later == null)
            {
                later = new System.Windows.Forms.Timer();
                later.Tick += delegate { later.Stop(); Frame(); };
            }
            later.Stop();
            if (next > Now + 86400) return;
            later.Interval = Math.Max(1, (int)((next - Now) * 1000) + 1);
            later.Start();
        }

        static bool Step()
        {
            double now = Now;
            bool moves = Stage.Moves, more = false;
            if (up && gone < 0 && leaves >= 0 && now >= leaves) Return();
            if (up && gone >= 0 && now >= gone + Fades) Hide();
            if (up && gone < 0 && returns && now >= began + seconds) Leave();
            if (up)
            {
                PointF at = Place(now);
                double scale = Scale(Point.Round(at)), size = Long(now) * scale, age = now - born;
                bool swings = drip.Step(at.X, at.Y, size, Math.Min(0.033, Math.Max(0.001, now - last)), !moves);
                last = now;
                int room = (int)Math.Ceiling(3 * size);
                if (sheet == null) sheet = new Sheet();
                sheet.Fade = (byte)(255 * (gone >= 0 ? Math.Max(0, 1 - (now - gone) / Fades) : Math.Max(0.02, Math.Min(1, age / Shows))));
                using (var leaf = new Leaf(new Rectangle((int)at.X - room, (int)at.Y - room, 2 * room, 2 * room)))
                {
                    drip.Draw(leaf.Pen, at.X, at.Y, size, scale);
                    leaf.Finish();
                    sheet.Put(leaf, Point.Empty);
                }
                seen = true;
                more = now < began + seconds || age < Shows || swings || gone >= 0;
            }
            double since = now - clicked;
            bool rings = since < Rings;
            if (rings && (moves || ring == null || !ring.Shown))
            {
                if (ring == null) ring = new Sheet();
                double scale = Scale(hit);
                int room = (int)Math.Ceiling(22 * scale);
                if (Board.Secret()) ring.Show(new Rectangle(hit.X - room, hit.Y - room, 2 * room, 2 * room),
                                              g => Circle(g, hit, scale, moves ? since / Rings : 0.3));
            }
            else if (!rings && ring != null && ring.Shown) ring.Hide();
            return more || rings && moves;
        }

        static void Hide()
        {
            up = seen = asks = returns = false;
            gone = leaves = -1;
            if (sheet != null) sheet.Hide();
        }

        static double Scale(Point at)
        {
            if (Now - looked > 2) { monitors = Desk.Monitors(); looked = Now; }
            var its = monitors.Find(m => m.Item1.Contains(at));
            return its == null ? monitors.Count > 0 ? monitors[0].Item2 : 1 : its.Item2;
        }

        /// One thin line that opens and fades. `part`: how much of its time is over.
        static void Circle(Graphics g, PointF at, double scale, double part)
        {
            double r = (4 + 15 * (1 - Math.Pow(1 - part, 3))) * scale, thick = 1.4 * scale;
            var box = new RectangleF((float)(at.X - r), (float)(at.Y - r), (float)(2 * r), (float)(2 * r));
            // The pale line below it keeps it visible on a dark ground, and on a yellow one.
            using (var pale = new Pen(Color.FromArgb((int)(110 * (1 - part)), Tone.Back), (float)(thick + 1.8 * scale))) g.DrawEllipse(pale, box);
            Color own = Tone.Strong ? Tone.Fill : clicked - glad < 1 ? Color.FromArgb(0x46, 0x8c, 0x3c) : Taste.Times(Taste.Main, 0.63);
            using (var pen = new Pen(Color.FromArgb((int)(217 * (1 - part)), own), (float)thick)) g.DrawEllipse(pen, box);
        }
    }
}
