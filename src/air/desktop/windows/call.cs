// The window of a call: one large button before it, and during it what is heard, said and done. While LAL Air works in another program the window is
// a small drop of glass at the top of the screen, which opens for words that tell something new; see pill.cs. It shows what it is told and decides
// nothing. What goes on has to be seen from the corner of an eye, because nothing of it is said aloud: only the mark says it, by its colour, its form
// and how it moves, so all the rest is white and still. See sign.cs.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;

namespace Air
{
    /// A window of LAL Air that its own hand works behind: presses that are meant for what lies there go through it.
    interface IGives
    {
        IntPtr Window { get; }
        bool Stays { get; set; }        // aside until the pointer that rests there has gone
        bool Covers(Point at);
        void Aside();
        void Solid();
        void Back();
    }

    static class Call
    {
        static Control thread;
        static Phone phone;
        static Deck deck;               // the cards that wait for a yes, see cards.cs

        static IEnumerable<IGives> Both { get { return new IGives[] { deck, phone }.Where(one => one != null && one.Window != IntPtr.Zero); } }

        /// The window has a thread of its own, so that no large drawing can make a voice look late.
        public static void Post(Action job)
        {
            if (thread == null)
            {
                var ready = new ManualResetEvent(false);
                Program.Start("call", () =>
                {
                    try
                    {
                        var made = new Control();
                        made.CreateControl();
                        if (made.Handle != IntPtr.Zero) thread = made;
                    }
                    finally { ready.Set(); }
                    Application.Run();
                }, ApartmentState.STA);
                ready.WaitOne();
            }
            thread.BeginInvoke(job);
        }

        static Phone Its
        {
            get
            {
                if (phone == null) throw new Refused("failed", "The window of the call is not open.");
                return phone;
            }
        }

        /// The answer says whether the shortcut works. Another program may have these keys, and the window is there all the same.
        public static Answer Open(Map q)
        {
            if (phone == null) phone = new Phone();
            var answer = new Answer { { "keys", phone.Open(q) } };
            if (deck != null) deck.Again(phone.Words);
            return answer;
        }

        public static Answer State(Map q) { Its.Told(q); return null; }
        public static Answer Line(Map q) { Its.Line(q); return null; }
        /// The answer says whether the question stands at the button that it is about.
        public static Answer Ask(Map q) { return new Answer { { "near", Its.Ask(q) } }; }
        public static Answer Left(Map q) { Its.Remains(q); return null; }
        public static Answer Models(Map q) { Its.Models(q); return null; }
        public static Answer Unask(Map q) { Its.Unask(q.Flag("yes")); return null; }

        /// The card that waits for its owner's yes. Without one that window goes.
        public static Answer Cards(Map q)
        {
            if (deck == null && !q.Has("card")) return null;
            if (deck == null) deck = new Deck(() => phone);
            deck.Told(q.Has("card") ? new Map(q["card"]) : null, Its.Words);
            Above();                                                    // a question about the work is the more urgent one
            return null;
        }

        /// The owner wants larger letters, or smaller ones.
        public static void Grown() { if (deck != null) deck.Again(null); }

        /// A drawing over the screen never lies over “Stop” or a question.
        public static void Above()
        {
            Phone it = phone;
            Deck cards = deck;
            if (cards != null) thread.BeginInvoke((Action)cards.Above);
            if (it != null) thread.BeginInvoke((Action)it.Above);
        }

        public static void Level(Map q) { if (phone != null) phone.Loud(q.Number("loud")); }

        /// Another taste of the owner, seen at once: `change` calls Taste.Is.
        public static void Dress(Action change) { Post(() => { change(); if (phone != null) phone.Dressed(); }); }

        /// The companion has come home into the mark, or has left it.
        public static void Home(bool there) { if (thread != null) Post(() => { if (phone != null) phone.Home(there); }); }

        public static void Say(string what, string text = "", int number = 0)
        {
            Program.Say(new Answer { { "event", "call" }, { "what", what }, { "text", text }, { "number", number } });
        }

        /// A press that is meant for what lies behind the window goes through it for a moment. False when the window is not at this place.
        public static bool Aside(Point at)
        {
            bool through = Board.Aside(at);
            Phone it = phone;
            if (it != null) through |= it.Clears(at);
            foreach (IGives one in Both)
            {
                if (Desk.Root(Win.WindowFromPoint(at)) != one.Window && !one.Covers(at)) continue;
                one.Aside();
                thread.BeginInvoke((Action)one.Back);
                through = true;
            }
            return through;
        }

        /// After that press nothing goes through any more: whoever sees something go wrong presses “Stop” here, and must not hit what lies behind.
        public static void Solid()
        {
            Board.Solid();
            foreach (IGives one in Both) if (!one.Stays) one.Solid();
        }

        /// The pointer of `play` stays where it is. While it rests over the window, what lies behind has it: a menu there would close otherwise.
        public static void Follow(Point at)
        {
            Board.Solid();
            Board.Aside(at);
            Phone it = phone;
            if (it != null) it.Clears(at);
            foreach (IGives one in Both)
                if (one.Covers(at)) { one.Stays = true; one.Aside(); }
                else Left(one);
        }

        /// The pointer has gone, or the owner's own hand has come. Called from the thread that watches it, so nobody waits here.
        public static void Return()
        {
            Board.Solid();
            foreach (IGives one in Both) Left(one);
        }

        static void Left(IGives it)
        {
            if (!it.Stays) return;
            it.Stays = false;
            thread.BeginInvoke((Action)(() => { if (!it.Stays) { it.Solid(); it.Back(); } }));
        }
    }

    /// The colours of the owner, see taste.cs, on a light ground. A question is orange. With “high contrast” Windows says which ones can be read.
    static class Tone
    {
        public static bool Strong { get { return SystemInformation.HighContrast; } }
        public static Color Back { get { return Strong ? SystemColors.Window : Color.White; } }
        public static Color Quiet { get { return Strong ? SystemColors.Window : Mix(Color.FromArgb(0xf5, 0xf5, 0xf4), Taste.Main, 0.04); } }
        public static Color Over { get { return Strong ? SystemColors.Highlight : Mix(Color.FromArgb(0xec, 0xec, 0xeb), Taste.Main, 0.08); } }
        public static Color Ink { get { return Strong ? SystemColors.WindowText : Color.FromArgb(0x1b, 0x1e, 0x1c); } }
        public static Color Soft { get { return Strong ? SystemColors.WindowText : Color.FromArgb(0x5a, 0x61, 0x5b); } }
        /// The same in the bar, where the letters are small and something else shines through.
        public static Color Firm { get { return Strong ? SystemColors.WindowText : Color.FromArgb(0x42, 0x48, 0x43); } }
        /// And below its buttons: one that is switched on, and one with the mouse over it.
        public static Color Set { get { return Strong ? SystemColors.Highlight : Mix(Color.FromArgb(0xe8, 0xe8, 0xe4), Taste.Main, 0.2); } }
        public static Color Lit { get { return Strong ? SystemColors.Highlight : Mix(Color.FromArgb(0xdc, 0xdc, 0xd4), Taste.Main, 0.45); } }
        public static Color Edge { get { return Strong ? SystemColors.WindowText : Mix(Color.FromArgb(0xc6, 0xc6, 0xc6), Taste.Main, 0.12); } }
        public static Color Accent { get { return Strong ? SystemColors.HotTrack : Taste.Times(Taste.Touch, 0.68); } }
        public static Color Fill { get { return Strong ? SystemColors.Highlight : Taste.Times(Taste.Main, 0.95); } }
        public static Color OnFill { get { return Strong ? SystemColors.HighlightText : Taste.On(Fill, Ink); } }
        public static Color Sky { get { return Strong ? SystemColors.Window : Taste.Pale(Taste.Main, 0.68); } }
        public static Color Track { get { return Strong ? SystemColors.GrayText : Mix(Color.FromArgb(0xe3, 0xe3, 0xe3), Taste.Main, 0.15); } }
        public static Color Good { get { return Strong ? SystemColors.Highlight : Color.FromArgb(0x23, 0x7f, 0x36); } }
        public static Color Bad { get { return Strong ? SystemColors.WindowText : Color.FromArgb(0xb0, 0x3c, 0x33); } }
        /// To end a call, as on every telephone. The white sign on it has a contrast of 5.
        public static Color End { get { return Strong ? SystemColors.Window : Color.FromArgb(0xc6, 0x38, 0x2c); } }
        /// Orange is for what needs its owner, and for nothing else: as a line, and where the light falls on it.
        public static Color Warn { get { return Asks(Color.FromArgb(0xdd, 0x7a, 0x1c), Color.FromArgb(0x3f, 0x80, 0xe2)); } }
        public static Color Warm { get { return Asks(Color.FromArgb(0xf7, 0xb4, 0x68), Color.FromArgb(0x8d, 0xba, 0xf9)); } }
        static Color Asks(Color orange, Color blue) { return Strong ? SystemColors.Highlight : Taste.Blue ? blue : orange; }
        /// The second colour, for lines that have to be seen on white and on the first one.
        public static Color Leaf { get { return Strong ? SystemColors.Highlight : Taste.Times(Taste.Touch, 0.84); } }

        public static Color Mix(Color a, Color b, double part)
        {
            return Color.FromArgb((int)(a.R + (b.R - a.R) * part), (int)(a.G + (b.G - a.G) * part), (int)(a.B + (b.B - a.B) * part));
        }

        public const TextFormatFlags Plain = TextFormatFlags.NoPrefix | TextFormatFlags.NoPadding,
            Wrapped = Plain | TextFormatFlags.WordBreak | TextFormatFlags.TextBoxControl,
            Middle = Plain | TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter;
        /// For a control that draws all of itself.
        public const ControlStyles Drawn = ControlStyles.OptimizedDoubleBuffer | ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint
                                           | ControlStyles.ResizeRedraw;
        static readonly Dictionary<string, Font> fonts = new Dictionary<string, Font>();
        static string signs;

        public static Font Face(double pixels, string name = "Segoe UI")
        {
            Font font;
            string key = name + pixels.ToString("0.0", CultureInfo.InvariantCulture);
            if (!fonts.TryGetValue(key, out font)) fonts[key] = font = new Font(name, (float)pixels, FontStyle.Regular, GraphicsUnit.Pixel);
            return font;
        }

        static bool? fresh;

        /// Windows 11 has a newer Segoe, with a form of its own for large letters.
        public static string Kind(double size, bool bold)
        {
            if (fresh == null)
                using (var all = new System.Drawing.Text.InstalledFontCollection())
                    fresh = all.Families.Any(f => f.Name == "Segoe UI Variable Text Semibold");
            if (fresh != true) return bold ? "Segoe UI Semibold" : "Segoe UI";
            if (size >= 20) return bold ? "Segoe UI Variable Display Semib" : "Segoe UI Variable Display";
            return bold ? "Segoe UI Variable Text Semibold" : "Segoe UI Variable Text";
        }

        /// The pictures on buttons come from a font of Windows. Windows 10 has only the older one.
        static Font Signs(double pixels)
        {
            if (signs == null)
                using (var all = new System.Drawing.Text.InstalledFontCollection())
                    signs = all.Families.Any(f => f.Name == "Segoe Fluent Icons") ? "Segoe Fluent Icons" : "Segoe MDL2 Assets";
            return Face(pixels, signs);
        }

        /// One of these pictures in the middle of a box, with smooth edges that have no colours of their own.
        public static void Sign(Graphics g, string sign, double pixels, RectangleF box, Color ink)
        {
            System.Drawing.Text.TextRenderingHint before = g.TextRenderingHint;         // the words beside it would change with it
            g.TextRenderingHint = System.Drawing.Text.TextRenderingHint.AntiAlias;
            using (var middle = new StringFormat(StringFormat.GenericTypographic))
            using (var brush = new SolidBrush(ink))
            {
                middle.Alignment = middle.LineAlignment = StringAlignment.Center;
                g.DrawString(sign, Signs(pixels), brush, box, middle);
            }
            g.TextRenderingHint = before;
        }

        static readonly Graphics paper = Graphics.FromHwnd(IntPtr.Zero);        // without one, Windows Forms measures more than it draws

        public static int Tall(string text, Font font, int wide)
        {
            return TextRenderer.MeasureText(paper, text == "" ? " " : text, font, new Size(wide, 0), Wrapped).Height;
        }

        /// The width in which this text has as many rows as in this one, but all about as long, and not a last one with a single word.
        public static int Even(string text, Font font, int wide)
        {
            int tall = Tall(text, font, wide), least = wide / 2;
            while (wide - least > 4)
            {
                int half = (least + wide) / 2;
                if (Tall(text, font, half) > tall) least = half; else wide = half;
            }
            return wide;
        }

        /// How high one line is when it is drawn. The height that the font itself gives is often a little less.
        public static int Row(Font font) { return Tall("", font, 999); }

        public static int Long(string text, Font font) { return TextRenderer.MeasureText(paper, text, font, Size.Empty, Plain).Width; }

        /// A text that is too long for its place loses its middle: files often differ only at the end.
        public static string Fit(string text, Font font, int wide)
        {
            string shown = text;
            for (int rest = text.Length - 1; rest > 2 && Long(shown, font) > wide; rest--)
                shown = text.Substring(0, rest / 3) + "…" + text.Substring(text.Length - rest + rest / 3);
            return shown;
        }

        public static GraphicsPath Round(float x, float y, float wide, float tall, float r)
        {
            var path = new GraphicsPath();
            r = 2 * Math.Min(r, Math.Min(wide, tall) / 2);
            path.AddArc(x, y, r, r, 180, 90);
            path.AddArc(x + wide - r, y, r, r, 270, 90);
            path.AddArc(x + wide - r, y + tall - r, r, r, 0, 90);
            path.AddArc(x, y + tall - r, r, r, 90, 90);
            path.CloseFigure();
            return path;
        }
    }

    /// The mark: who has the turn, and how the work stands. Its forms are in sign.cs; here is when a picture of them is due. At rest that is never,
    /// while it speaks sixty times a second, and otherwise thirty times at the most.
    class Stage : Control
    {
        static readonly Color Quiet = Color.FromArgb(0x77, 0x79, 0x76);
        readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer { Interval = 30 };
        readonly Stopwatch clock = Stopwatch.StartNew();
        readonly Sign sign = new Sign();
        readonly Pose pose = new Pose();
        string mood = "rest", brief = "", drawn = "";   // brief: what it shows for a moment, whatever the mood is; drawn: what it showed last
        double until, began, last, loud, part;  // of the brief one; when this one began, and its last picture; how loud it is; how much is done
        int heard;

        /// It draws the glass around itself. In the small window that is the edge of the window, and the colours are stronger.
        public bool Rings { get { return rings; } set { rings = value; sign.Rich = !value; } }
        bool rings;
        public float Much = 1;                  // how large everything is
        public Action Edge = delegate { };      // the glass around it is another one now
        public Action Goes = delegate { };      // something is shown, so the settings have to look again, see panel.cs
        public Pose Pose { get { return pose; } }

        public Stage()
        {
            SetStyle(Tone.Drawn | ControlStyles.Selectable, true);
            AccessibleRole = AccessibleRole.Graphic;
            pose.Hear = ahead => loud;
            timer.Tick += delegate { Step(); };
        }

        /// Whether the owner wants things to move.
        public static bool Moves { get { bool on; return !SystemParametersInfoW(0x1042, 0, out on, 0) || on; } }

        double Now { get { return clock.Elapsed.TotalSeconds; } }
        string State { get { return brief != "" ? brief : mood; } }

        /// What it shows from now on. How much is done: 0 to 1, or less than 0 when nobody knows.
        public void Shows(string mood, double part)
        {
            if (mood != this.mood && "hear ask trouble over rest".Contains(mood)) brief = "";
            this.mood = mood;
            this.part = part;
            Turn();
        }

        /// For a moment it shows this: that something is done or has failed, or that it was stopped.
        public void Briefly(string what, double seconds)
        {
            brief = what;
            until = Now + seconds;
            Turn();
        }

        /// It was not understood: a small shake.
        public void Lost() { pose.Missed++; Go(); }

        /// Whether the drop is in the sign, or out at work.
        public bool Home { set { if (pose.Out == !value) return; pose.Out = !value; Go(); } }

        /// The voice of the owner, as it is heard.
        public void Loud(double level)
        {
            heard = Environment.TickCount;
            if (drawn == "speak") return;
            loud = Math.Max(0, Math.Min(1, level));
            if (loud > 0) Go();
        }

        static string Mode(string state, bool counted)
        {
            switch (state)
            {
                case "rest": return "still";
                case "listen": case "hear": return "listening";
                case "work": return counted ? "working" : "thinking";
                case "think": return "thinking";
                case "speak": return "speaking";
                case "ask": case "done": return state;
                case "failed": case "trouble": return "failed";
                default: return "stopped";                      // also muted, paused and over
            }
        }

        void Turn()
        {
            string state = State, mode = Mode(state, part >= 0);
            if (state != drawn && (Sign(state) != "" || Sign(drawn) != "") || mode != pose.Mode) began = Now;
            if (drawn == "speak" && state != "speak") { Meter.End(); Spoken.Over(); pose.Voice = null; loud = 0; }
            drawn = state;
            pose.Mode = mode;
            pose.Steps = Math.Max(0, part);
            Go();
        }

        void Go()
        {
            Goes();
            if (timer.Enabled) return;
            last = Now - 0.03;
            timer.Start();
            Step();
        }

        void Step()
        {
            double now = Now, passed = Math.Min(0.066, now - last);
            last = now;
            if (brief != "" && now >= until) { brief = ""; Turn(); }
            if (drawn == "speak")
            {
                pose.Voice = Spoken.Now(out pose.Heard);
                if (pose.Voice == null) loud = Meter.Loud();
            }
            else if (unchecked(Environment.TickCount - heard) > 400) loud = 0;              // without news for a moment it is quiet
            pose.Since = now - began;
            pose.Less = !Moves;
            bool more = sign.Step(pose, passed) || pose.Since < 0.2;
            timer.Interval = sign.Fast ? 15 : 30;
            if (more) { Invalidate(); if (sign.Edges) Edge(); }
            else if (brief == "" && loud == 0 && drawn != "speak") timer.Stop();
        }

        /// The edge of the small window around this place.
        public void Glass(Graphics g, Rectangle box, float round, float scale)
        {
            sign.Glass(g, box.X + box.Width / 2.0, box.Y + box.Height / 2.0, box.Width, box.Height, round, scale, pose, true);
        }

        /// What says the state better than the sign: a sign of Windows that everybody knows.
        static string Sign(string state) { return state == "mute" ? "\uEC54" : state == "pause" ? "\uE769" : ""; }

        protected override void OnPaint(PaintEventArgs e) { Paints(e.Graphics); }

        /// The mark as it is right now.
        public void Paints(Graphics g)
        {
            g.Clear(Tone.Back);
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.PixelOffsetMode = PixelOffsetMode.HighQuality;
            double x = Width / 2.0, y = Height / 2.0, high = Math.Min(Width, Height);
            if (Rings) high = Math.Min(high - 18 * Much, high / (1 + 18 / 56.0));           // the rest is for the shadow, 9 on each side
            if (Rings) sign.Glass(g, x, y, high, high, high / 2, Math.Max(Much, high / 56), pose, false);
            if (Sign(drawn) == "") sign.Draw(g, x, y, high * (13.5 / 40), pose, Rings);
            else Tone.Sign(g, Sign(drawn), high * 0.42, new RectangleF(0, (float)(high * 0.01), Width, Height), Tone.Strong ? Tone.Ink
                           : Color.FromArgb((int)(255 * Math.Min(1, pose.Since / 0.14)), Rings ? Quiet : Tone.Firm));
            if (!Focused || !ShowFocusCues) return;
            using (var pen = new Pen(Tone.Ink, 1)) { pen.DashStyle = DashStyle.Dot; g.DrawRectangle(pen, 1, 1, Width - 3, Height - 3); }
        }

        protected override void OnGotFocus(EventArgs e) { Invalidate(); base.OnGotFocus(e); }
        protected override void OnLostFocus(EventArgs e) { Invalidate(); base.OnLostFocus(e); }

        [DllImport("user32.dll")] static extern bool SystemParametersInfoW(uint what, uint a, out bool on, uint how);
    }

    /// The request as it was understood, and its steps: a tick for those that are over, a dot at the one that runs, a circle for those that come.
    class Steps : Control
    {
        class Row
        {
            public string Mark, Text;
            public Font Font;
            public Color Ink;
            public int Most, High;              // how many lines it may take, and how high it is then
        }

        public bool Box;                        // it lies on a white card of its own
        readonly List<Row> rows = new List<Row>();
        int lead, pad, gap;

        public Steps()
        {
            SetStyle(Tone.Drawn, true);
            SetStyle(ControlStyles.Selectable, false);
            AccessibleRole = AccessibleRole.StaticText;
        }

        public void Begin(int lead, int pad, int gap) { rows.Clear(); this.lead = lead; this.pad = pad; this.gap = gap; }

        /// `mark`: "done", "failed", "now", "next", or "" for a text that is no step.
        public void Add(string mark, string text, Font font, Color ink, int most)
        {
            if (text != "") rows.Add(new Row { Mark = mark, Text = text.Replace("\r", "").Replace('\n', ' '), Font = font, Ink = ink, Most = most });
        }

        /// How high it has to be at this width.
        public int Tall(int wide)
        {
            int tall = 2 * pad - gap;
            foreach (Row row in rows)
            {
                int line = Tone.Row(row.Font);
                int needs = Tone.Tall(row.Text, row.Font, wide - 2 * pad - (row.Mark == "" ? 0 : lead));
                row.High = Math.Max(1, Math.Min(row.Most, (int)Math.Round((double)needs / line))) * line;
                tall += row.High + gap;
            }
            string[] marks = { "", "done", "failed", "now", "next" }, signs = { "", "\u2713 ", "\u2715 ", "\u25CF ", "\u25CB " };
            string all = string.Join("\n", rows.Select(r => signs[Array.IndexOf(marks, r.Mark)] + r.Text));
            if (all != Text) Text = all;                        // for screen readers
            Invalidate();
            return Math.Max(0, tall);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.Clear(Tone.Back);
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.PixelOffsetMode = PixelOffsetMode.HighQuality;
            if (Box)
                using (GraphicsPath card = Tone.Round(0.5f, 0.5f, Width - 1, Height - 1, pad))
                using (var paper = new SolidBrush(Tone.Back)) using (var edge = new Pen(Tone.Strong ? Tone.Edge : Tone.Track))
                {
                    g.FillPath(paper, card);
                    g.DrawPath(edge, card);
                }
            int y = pad;
            foreach (Row row in rows)
            {
                int left = pad + (row.Mark == "" ? 0 : lead), line = Tone.Row(row.Font);
                Sign(g, row.Mark, pad + lead * 0.36f, y + line / 2f, lead * 0.2f);
                TextFormatFlags how = row.Most == 1 ? Tone.Plain | TextFormatFlags.SingleLine : Tone.Wrapped;
                var place = new Rectangle(left, y, Width - pad - left, row.High);
                TextRenderer.DrawText(g, row.Text, row.Font, place, row.Ink, how | TextFormatFlags.EndEllipsis);
                y += row.High + gap;
            }
        }

        static void Sign(Graphics g, string mark, float x, float y, float r)
        {
            Color ink = mark == "done" ? Tone.Good : mark == "failed" ? Tone.Bad : mark == "now" ? Tone.Accent : Tone.Soft;
            using (var pen = new Pen(ink, r * 0.48f) { StartCap = LineCap.Round, EndCap = LineCap.Round, LineJoin = LineJoin.Round })
            using (var brush = new SolidBrush(ink))
                if (mark == "done")
                {
                    PointF low = new PointF(x - r * 0.25f, y + r * 0.75f), end = new PointF(x + r * 1.1f, y - r * 0.8f);
                    g.DrawLines(pen, new[] { new PointF(x - r, y), low, end });
                }
                else if (mark == "now") g.FillEllipse(brush, x - r, y - r, 2 * r, 2 * r);
                else if (mark == "next") { pen.Width = r * 0.3f; g.DrawEllipse(pen, x - r * 0.85f, y - r * 0.85f, 1.7f * r, 1.7f * r); }
                else if (mark == "failed")
                {
                    g.DrawLine(pen, x - r * 0.75f, y - r * 0.75f, x + r * 0.75f, y + r * 0.75f);
                    g.DrawLine(pen, x - r * 0.75f, y + r * 0.75f, x + r * 0.75f, y - r * 0.75f);
                }
        }
    }

    /// A text that is only read.
    class Caption : Control
    {
        public bool Middle, Tail;               // in the middle of its width; of a long one the last lines are shown, not the first

        public Caption()
        {
            SetStyle(Tone.Drawn, true);
            SetStyle(ControlStyles.Selectable, false);
            AccessibleRole = AccessibleRole.StaticText;
        }

        protected override void OnTextChanged(EventArgs e) { base.OnTextChanged(e); Invalidate(); }

        protected override void OnPaint(PaintEventArgs e)
        {
            e.Graphics.Clear(Tone.Back);
            TextFormatFlags how = Tone.Wrapped | (Middle ? TextFormatFlags.HorizontalCenter : 0) | (Tail ? 0 : TextFormatFlags.EndEllipsis);
            int tall = Tone.Tall(Text, Font, Width), y = Tail ? Height - tall : 0;
            TextRenderer.DrawText(e.Graphics, Text, Font, new Rectangle(0, y, Width, Tail ? tall : Height - y), ForeColor, how);
        }
    }

    [ComImport, ComVisible(true), Guid("d6dd68d1-86fd-4332-8666-9abedea2d24c"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IProvider
    {
        int Options();
        [return: MarshalAs(UnmanagedType.IUnknown)] object Pattern(int which);
        [return: MarshalAs(UnmanagedType.Struct)] object Property(int which);
        IProvider Host();
    }

    /// A text for screen readers alone: they say it whenever it changes. The Windows Forms of older systems cannot ask for that, UI Automation can.
    [ComVisible(true)]
    class News : Control, IProvider
    {
        public News() { SetStyle(ControlStyles.Selectable, false); }

        protected override void OnTextChanged(EventArgs e)
        {
            base.OnTextChanged(e);
            if (IsHandleCreated && Text != "") UiaRaiseAutomationEvent(this, 20024);        // live region changed
        }

        protected override void WndProc(ref Message m)
        {
            if (m.Msg == 0x3D && (int)m.LParam.ToInt64() == -25) m.Result = UiaReturnRawElementProvider(Handle, m.WParam, m.LParam, this);
            else base.WndProc(ref m);
        }

        int IProvider.Options() { return 1; }
        object IProvider.Pattern(int which) { return null; }
        /// Its live setting (polite: whatever is being said is finished first), its name, and that it is a text.
        object IProvider.Property(int which) { return which == 30135 ? 1 : which == 30005 ? Text : which == 30003 ? (object)50020 : null; }
        IProvider IProvider.Host() { return UiaHostProviderFromHwnd(Handle); }

        [DllImport("uiautomationcore.dll")] static extern int UiaRaiseAutomationEvent(IProvider provider, int what);
        [DllImport("uiautomationcore.dll")] static extern IntPtr UiaReturnRawElementProvider(IntPtr window, IntPtr a, IntPtr b, IProvider provider);
        [DllImport("uiautomationcore.dll", PreserveSig = false)] static extern IProvider UiaHostProviderFromHwnd(IntPtr window);
    }

    /// A button in one of five looks: a circle with its word below, the large one, an answer, and a small sign or word at the top of the window.
    class Push : Button
    {
        public enum Look { Round, Large, Answer, Bare, Small }
        public string Sign = "";
        public bool Brief;                      // in the small window, without its word and its circle; screen readers still find the word
        public bool On, Yes;                    // switched on; the answer that lets Air go on. For an answer On means: it has a ground of its own
        public bool Ends;                       // ends the call: red, so that nobody has to look for it
        readonly Look look;
        bool over, down;

        public Push(Look look, string sign, Action what)
        {
            this.look = look;
            Sign = sign;
            UseMnemonic = false;
            Cursor = Cursors.Hand;
            Click += delegate { what(); };
        }

        /// In the small window a press must not take the keyboard from the program in front.
        public bool TakesKeyboard { set { SetStyle(ControlStyles.Selectable, value); } }

        protected override void WndProc(ref Message m)
        {
            if (m.Msg == 0xF5) { if (Enabled) OnClick(EventArgs.Empty); }        // pressed by a screen reader, also when it never takes the keyboard
            else base.WndProc(ref m);
        }

        protected override void OnMouseEnter(EventArgs e) { over = true; Invalidate(); base.OnMouseEnter(e); }
        protected override void OnMouseLeave(EventArgs e) { over = down = false; Invalidate(); base.OnMouseLeave(e); }
        protected override void OnMouseDown(MouseEventArgs e) { down = e.Button == MouseButtons.Left; Invalidate(); base.OnMouseDown(e); }
        protected override void OnMouseUp(MouseEventArgs e) { down = false; Invalidate(); base.OnMouseUp(e); }

        /// The first colour nearly all the way, and the second only at its end.
        Brush Way()
        {
            Color gold = Tone.Fill, leaf = Taste.Touch;
            return new LinearGradientBrush(new RectangleF(0, 0, Width * 1.6f, Height), gold, leaf, 0f) { WrapMode = WrapMode.TileFlipXY,
                InterpolationColors = new ColorBlend { Positions = new[] { 0, 0.62f, 1 }, Colors = new[] { gold, gold, leaf } } };
        }

        /// Between two colours. A button that is pressed is a little darker.
        static Color Mix(Color a, Color b, double part)
        {
            return Color.FromArgb((int)(a.R + (b.R - a.R) * part), (int)(a.G + (b.G - a.G) * part), (int)(a.B + (b.B - a.B) * part));
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.Clear(Tone.Back);
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.PixelOffsetMode = PixelOffsetMode.HighQuality;
            bool strong = Tone.Strong, red = Ends && !strong && Enabled, lit = over && Enabled;
            bool filled = look == Look.Large || strong && (Yes || look == Look.Round && On);
            Color fill = filled ? Tone.Fill : Yes ? Tone.Mix(Tone.Warm, Tone.Warn, 0.35)
                : On && (look == Look.Round || look == Look.Small) ? Brief ? Tone.Set : Tone.Over
                : look == Look.Round && !Brief || On && look == Look.Answer ? Tone.Quiet : Tone.Back;
            Color ink = filled ? Tone.OnFill : Tone.Ink;
            Color word = look == Look.Round ? Tone.Ink : look != Look.Small || On && !strong ? ink : On ? Tone.OnFill : Tone.Soft;
            if (look == Look.Small && On && strong) fill = Tone.Fill;
            if (lit && strong) { fill = Tone.Fill; ink = Tone.OnFill; if (look != Look.Round) word = ink; }
            else if (lit && (filled || Yes)) fill = Mix(fill, Color.Black, down ? 0.14 : 0.06);
            else if (lit) fill = Mix(Brief ? Tone.Lit : Tone.Over, Color.Black, down ? 0.06 : 0);
            if (red) { fill = Mix(Tone.End, Color.Black, down ? 0.24 : lit ? 0.12 : 0); ink = Color.White; }
            if (!Enabled)
            {
                word = strong ? SystemColors.GrayText : look == Look.Small ? Mix(Tone.Soft, Tone.Back, 0.6) : Tone.Soft;
                ink = strong || filled ? word : Mix(word, Tone.Back, 0.35);
                if (filled) fill = Tone.Quiet;
            }

            int row = Tone.Row(Font);
            float edge = Font.Size / 12, size = look == Look.Round && !Brief ? Height - row - Font.Size * 0.35f : Height;
            RectangleF box = look == Look.Round ? new RectangleF((Width - size) / 2, 0, size, size) : new RectangleF(0, 0, Width, Height);
            bool focus = Focused && ShowFocusCues;
            if (!Brief) box.Inflate(-edge * 2.5f, -edge * 2.5f);
            else if (red) box.Inflate(-size * 0.1f, -size * 0.1f);
            bool square = !Brief && look == Look.Bare || look == Look.Small;
            if (look == Look.Answer || square) box.Inflate(edge * 1.5f, edge * 1.5f);
            using (GraphicsPath path = Tone.Round(box.X, box.Y, box.Width, box.Height, square ? Height / 5f : 999))
            {
                bool fresh = look == Look.Large && Enabled && !strong;
                using (Brush brush = fresh ? Way() : new SolidBrush(fill)) g.FillPath(brush, path);
                if (fresh || Yes && !strong)                    // glass, on which the light falls from above
                    using (var light = new LinearGradientBrush(new RectangleF(0, -1, Width, Height + 2), Color.FromArgb(lit ? 30 : 90, Color.White),
                                                               Color.FromArgb(0, Color.White), 90f)) g.FillPath(light, path);
                if (strong && !square) using (var pen = new Pen(Tone.Edge, edge)) g.DrawPath(pen, path);
            }
            if (focus)
            {
                float space = edge * (look == Look.Large || look == Look.Round ? 2 : -1);
                box.Inflate(space, space);
                using (GraphicsPath ring = Tone.Round(box.X, box.Y, box.Width, box.Height, square ? Height / 5f : 999))
                using (var pen = new Pen(filled || look == Look.Answer ? Tone.Ink : Tone.Accent, 1.6f * edge)) g.DrawPath(pen, ring);
            }

            if (look == Look.Round)
            {
                Tone.Sign(g, Sign, size * (Brief ? 0.46 : 0.4), new RectangleF((Width - size) / 2, 0, size, size), ink);
                if (!Brief) TextRenderer.DrawText(g, Text, Font, new Rectangle(0, Height - row, Width, row), word, Tone.Middle);
            }
            else if (look == Look.Bare) Tone.Sign(g, Sign, Height * (Brief ? 0.46 : 0.34), new RectangleF(0, 0, Width, Height), ink);
            else if (look == Look.Small) TextRenderer.DrawText(g, Text, Font, new Rectangle(0, 0, Width, Height), word, Tone.Middle);
            else if (look == Look.Large)
            {
                int wide = Tone.Long(Text, Font), sign = (int)(Font.Size * 1.15), gap = (int)(Font.Size * 0.6), x = (Width - wide - sign - gap) / 2;
                Tone.Sign(g, Sign, sign, new RectangleF(x, 0, sign, Height), ink);
                TextRenderer.DrawText(g, Text, Font, new Rectangle(x + sign + gap, 0, wide + 2, Height), word, Tone.Middle);
            }
            else
            {
                int pad = (int)(Font.Size * 0.8f);
                TextRenderer.DrawText(g, Tone.Fit(Text, Font, Width - 2 * pad), Font, new Rectangle(0, 0, Width, Height), word, Tone.Middle);
            }
        }

    }

    /// Its name stands in it in grey until something is written.
    class Field : TextBox
    {
        protected override void OnTextChanged(EventArgs e) { base.OnTextChanged(e); Invalidate(); }

        protected override void WndProc(ref Message m)
        {
            base.WndProc(ref m);
            if (m.Msg != 0x0F || Text != "") return;
            using (Graphics g = CreateGraphics())           // a little beside the text cursor, which would leave traces in it
                TextRenderer.DrawText(g, AccessibleName, Font, new Point((int)(Font.Size / 4), 0), Tone.Soft, Tone.Plain);
        }
    }

    /// A quiet ground for what would be sent.
    class Card : Panel
    {
        public Card() { SetStyle(Tone.Drawn, true); }

        protected override void OnPaint(PaintEventArgs e)
        {
            e.Graphics.Clear(Tone.Back);
            e.Graphics.SmoothingMode = SmoothingMode.AntiAlias;
            float round = Controls.Count > 0 ? Controls[0].Left : 0;
            using (GraphicsPath path = Tone.Round(0, 0, Width - 1, Height - 1, round)) using (var brush = new SolidBrush(BackColor))
                e.Graphics.FillPath(brush, path);
        }
    }

    /// What the owner writes on, with its edge.
    class Paper : Panel
    {
        public Paper() { SetStyle(Tone.Drawn, true); }

        protected override void OnPaint(PaintEventArgs e)
        {
            base.OnPaint(e);
            float thick = Math.Max(1, Height / 40);
            e.Graphics.SmoothingMode = SmoothingMode.AntiAlias;
            using (GraphicsPath path = Tone.Round(thick / 2, thick / 2, Width - thick - 1, Height - thick - 1, Height / 4f))
            using (var pen = new Pen(Tone.Accent, thick)) e.Graphics.DrawPath(pen, path);
        }
    }

    /// One line of the conversation.
    class Said
    {
        public int Number, Came;
        public string Who, Text, Kind;          // “done”, “failed”, “file”, “note”, “unused” for what was heard and not taken for a request, or “”
    }

    /// The conversation. Its text can be selected and copied, and a file in it can be opened with the mouse or with Enter.
    class Talk : RichTextBox
    {
        public Action<string> Open = delegate { };
        readonly List<string> filled = new List<string>();
        readonly List<Tuple<int, string>> files = new List<Tuple<int, string>>();      // where each of them begins, and its path

        public Talk()
        {
            ReadOnly = true;
            BorderStyle = BorderStyle.None;
            ScrollBars = RichTextBoxScrollBars.Vertical;
            DetectUrls = false;
        }

        /// The font of the lines. Set while there is text, Windows Forms would give it to the signs and the links as well.
        public void Take(Font font)
        {
            if (Font == font) return;
            Clear();
            filled.Clear();
            Font = font;
        }

        /// How high all of it is.
        public int Whole
        {
            get { return GetPositionFromCharIndex(TextLength).Y - GetPositionFromCharIndex(0).Y + Font.Height + (int)(Font.Size / 2) + 3; }
        }

        /// Where the next whole line begins below this height.
        public int LineAfter(int y)
        {
            int line = GetLineFromCharIndex(GetCharIndexFromPosition(new Point(1, y))), next = GetFirstCharIndexFromLine(line + 1);
            int top = GetPositionFromCharIndex(GetFirstCharIndexFromLine(line)).Y;
            return top >= y || next < 0 ? top : GetPositionFromCharIndex(next).Y;
        }

        public void Fill(IEnumerable<Said> lines, int indent)
        {
            var fresh = lines.Select(l => l.Who + "\u0001" + l.Kind + "\u0001" + l.Text + "\u0001" + Font.Size + Tone.Strong).ToList();
            if (fresh.SequenceEqual(filled)) return;
            int same = fresh.Take(filled.Count).SequenceEqual(filled) ? filled.Count : 0;       // usually there is only a new one at the end
            filled.Clear();
            filled.AddRange(fresh);
            Win.SendMessageW(Handle, 0x0B, IntPtr.Zero, IntPtr.Zero);
            ReadOnly = false;
            if (same == 0) { Clear(); files.Clear(); }
            foreach (Said line in lines.Skip(same))
            {
                Select(TextLength, 0);
                if (TextLength > 0) SelectedText = "\n";
                Select(TextLength, 0);
                bool file = line.Kind == "file";
                string sign = line.Kind == "done" ? "\u2713" : line.Kind == "failed" ? "\u2715" : file ? "\u2192" : "";
                SelectionHangingIndent = sign == "" ? 0 : indent;
                SelectionTabs = sign == "" ? new int[0] : new[] { indent };
                Space();
                Color made = file ? Tone.Accent : line.Kind == "done" ? Tone.Good : Tone.Bad;
                if (sign != "") Append(sign + "\t", Tone.Face(Font.Size * 0.9, "Segoe UI Symbol"), made);
                if (file) files.Add(Tuple.Create(TextLength, line.Text));
                string text = file ? Path.GetFileName(line.Text.TrimEnd('\\', '/')) : line.Text.Trim().Replace("\r", "").Replace('\n', '\v');
                Color ink = file ? Tone.Accent : line.Who == "you" || line.Kind == "note" ? Tone.Soft : Tone.Ink;
                using (var under = new Font(Font, FontStyle.Underline)) Append(text, file ? under : Font, ink);
            }
            ReadOnly = true;
            Win.SendMessageW(Handle, 0x0B, new IntPtr(1), IntPtr.Zero);
            Invalidate();
        }

        /// How far down it is scrolled, in pixels.
        public int Down
        {
            get { var at = new Point(); SendMessageW(Handle, 0x4DD, IntPtr.Zero, ref at); return at.Y; }
            set { var at = new Point(0, Math.Max(0, Math.Min(value, Whole - Height))); SendMessageW(Handle, 0x4DE, IntPtr.Zero, ref at); }
        }

        void Append(string words, Font font, Color ink)
        {
            Select(TextLength, 0);
            SelectionFont = font;
            SelectionColor = ink;
            SelectedText = words;
        }

        /// Half a line between two lines of the conversation, which are no empty lines for whoever copies them.
        void Space()
        {
            var format = new Paragraph { Size = Marshal.SizeOf(typeof(Paragraph)), Which = 0x80, Tabs = new int[32] };
            using (Graphics g = CreateGraphics()) format.After = (int)(Font.Size * 0.5 * 1440 / g.DpiY);
            SendMessageW(Handle, 0x447, IntPtr.Zero, ref format);
        }

        /// The file at this place of the text, or "".
        string At(int place)
        {
            var file = files.LastOrDefault(f => f.Item1 <= place);
            return file != null && Text.IndexOf('\n', file.Item1, place - file.Item1) < 0 ? file.Item2 : "";
        }

        string Under(Point at)
        {
            int place = GetCharIndexFromPosition(at);
            Point there = GetPositionFromCharIndex(place);
            return at.Y >= there.Y && at.Y < there.Y + Font.Height + 4 && at.X < there.X + 2 * Font.Size ? At(place) : "";
        }

        protected override void OnMouseUp(MouseEventArgs e)
        {
            base.OnMouseUp(e);
            string file = e.Button == MouseButtons.Left && SelectionLength == 0 ? Under(e.Location) : "";
            if (file != "") Open(file);
        }

        protected override void OnKeyDown(KeyEventArgs e)
        {
            string file = e.KeyCode == Keys.Enter ? At(SelectionStart) : "";
            if (file != "") { Open(file); e.Handled = true; }
            base.OnKeyDown(e);
        }

        protected override void WndProc(ref Message m)
        {
            if (m.Msg == 0x20 && Under(PointToClient(Cursor.Position)) != "") { Cursor.Current = Cursors.Hand; m.Result = new IntPtr(1); return; }
            base.WndProc(ref m);
        }

        [StructLayout(LayoutKind.Sequential, Pack = 4)]
        struct Paragraph
        {
            public int Size, Which; public short Numbering, Effects; public int Start, Right, Offset; public short Align, Count;
            [MarshalAs(UnmanagedType.ByValArray, SizeConst = 32)] public int[] Tabs;
            public int Before, After, Line; public short Style; public byte Rule, Level; public short A, B, C, D, E, F, G, H;
        }
        [DllImport("user32.dll")] static extern IntPtr SendMessageW(IntPtr window, uint message, IntPtr a, ref Paragraph b);
        [DllImport("user32.dll")] static extern IntPtr SendMessageW(IntPtr window, uint message, IntPtr a, ref Point b);
    }

    /// Where one is in the conversation: a thumb that can be dragged. The bar of Windows has a grey track, which looks like a mistake on white.
    class Slide : Control
    {
        readonly Talk talk;
        int held = -1;                  // how far below its upper end the mouse holds the thumb

        public Slide(Talk talk)
        {
            this.talk = talk;
            SetStyle(Tone.Drawn, true);
            TabStop = false;
            talk.VScroll += delegate { Invalidate(); };
        }

        int Hidden { get { return Math.Max(1, talk.Whole - Height); } }
        int Long { get { return Math.Min(Height, Math.Max(3 * Width, Height * Height / Math.Max(1, talk.Whole))); } }
        int From { get { return (int)((long)(Height - Long) * Math.Min(talk.Down, Hidden) / Hidden); } }

        protected override void OnPaint(PaintEventArgs e)
        {
            e.Graphics.SmoothingMode = SmoothingMode.AntiAlias;
            float wide = Width * (held < 0 ? 0.4f : 0.6f);
            using (GraphicsPath thumb = Tone.Round((Width - wide) / 2, From, wide, Long, 99))
            using (var ink = new SolidBrush(Tone.Soft)) e.Graphics.FillPath(ink, thumb);
        }

        protected override void OnMouseDown(MouseEventArgs e)
        {
            held = e.Y >= From && e.Y < From + Long ? e.Y - From : Long / 2;
            OnMouseMove(e);
        }

        protected override void OnMouseMove(MouseEventArgs e)
        {
            if (held >= 0) talk.Down = (int)((long)(e.Y - held) * Hidden / Math.Max(1, Height - Long));
            Invalidate();
        }

        protected override void OnMouseUp(MouseEventArgs e) { held = -1; Invalidate(); }
    }

    /// The window itself.
    class Phone : Form, IGives
    {
        // In pixels of a screen without scaling, as everything here. The small window is one Pill high, and with a question Broad at the most.
        const int Wide = 400, High = 560, Least = 440, Pill = 40, Slot = 42, Broad = 460, Edge = 16;
        const int Spread = 380;                 // how wide the small window is with words in it, as long as something goes on
        const int Pane = 246, Pale = 185;       // of 255: how much of the small window is seen, and while it lets presses through
        const int Rests = 2000, Reads = 60;     // milliseconds: words stay in the small window for so long, and so much longer for each letter
        const int Holds = 900;                  // milliseconds in which no other words take their place, or short news would flicker
        const double Largest = 2;
        const int Doubted = 20, Slow = 10;      // seconds that a sentence which was not used can still be taken; and after which thinking is long
        public const string Seen = "AIR_SEEN";         // set to 1, tests can take pictures of the window
        const int Rest = 700, Settled = 400;    // milliseconds in which a question, or buttons that have just changed, take no press
        static readonly string[] during = { "listening", "hearing", "thinking", "working", "speaking", "muted", "changing" };

        public IntPtr Window { get; private set; }
        public Map Words { get { return words; } }
        public double Larger { get { return larger; } }
        public bool Small { get { return small; } }
        readonly Stage stage = new Stage();
        readonly Caption name = new Caption(), time = new Caption(), head = new Caption(), body = new Caption(), more = new Caption(),
            foot = new Caption(), now = new Caption { Tail = true }, asked = new Caption(), about = new Caption(), missed = new Caption();
        readonly Steps steps = new Steps();
        readonly News news = new News();
        readonly Talk talk = new Talk();
        readonly Panel sheet = new Panel();             // what can be seen of the conversation: all but the scroll bar of Windows
        readonly Slide slide;
        readonly Glass glass;
        readonly Beside atButton;                       // the question right at the button that it is about; see pill.cs
        readonly Push fold, shut, large, anew, halt, mute, write, stop, end, log, smaller, bigger, mine, instead, gear;
        Settings panel;                                 // what the gear opens, from the first time on
        int wanted, left;                               // when the settings were asked for, and when the panel was closed
        bool stays;                                     // the gear was pressed while it was open, and closes it
        readonly ToolTip hints = new ToolTip { ShowAlways = true };      // also in the small window, which is never the active one
        readonly Field field = new Field { BorderStyle = BorderStyle.None };
        readonly TextBox detail;
        readonly Panel under, line = new Paper(), answers = new Panel();
        readonly List<Control> placed = new List<Control>();
        readonly List<Said> lines = new List<Said>();
        readonly Stopwatch clock = new Stopwatch();
        readonly System.Windows.Forms.Timer second = new System.Windows.Forms.Timer { Interval = 1000 };
        readonly List<string> sent = new List<string>();        // what was asked for; the arrow keys bring it back into the field
        int older;                                      // which of them stands there, counted from the end
        string draft = "";
        double larger = 1;                              // how much larger than usual the owner wants everything
        // The mouse has pressed A− or A+: at this place, and in this part of the button. Until it goes away the window changes its size around it.
        Push pressed;
        Point spot;
        PointF within;
        bool away;                                      // it has left the two buttons, and is still over the window
        bool telling;                                   // the bar stands open with words
        // Where the owner has put the lower right corner of the window, and the middle of the upper edge of the small one.
        readonly Point?[] places = new Point?[2];
        string kept = "";
        Map words = new Map(null), question;
        string state = "loading", caption = "", doing = "", shortcut = "";
        // The work: what was asked for, how far it is, how it goes or ended, what comes after it, and since when it goes on.
        string request = "", phase = "", went = "", tells = "", then = "";
        string[] deeds = new string[0], marks = new string[0];
        int at, of;
        double worked;
        readonly Stopwatch working = new Stopwatch();
        double seconds, share = -1;
        float scale = 1;
        Rectangle work, bar;                            // what the monitor has for windows; where the progress of a download is drawn
        Point first;                                    // the owner was here when they opened the window
        bool here, calling, muted, small, unfolded, writing, stops, open;       // stops: there is something to stop; open: the microphone is
        bool near, wasSmall;                            // near: the mouse is over the small window, so it shows its buttons
        string shown = "";                              // what stands in the small window, and since when
        int shownAt, gone, seen, stands, bare;          // stands: its left edge while the mouse is there; bare: its width without the mouse
        // How they are shown: the end of what is being heard, or all rows of an answer. lasting: they are true also after what they tell is over.
        bool ending, whole, lasting, fallen;            // fallen: it was stopped, and what it was doing is no news any more
        int broadest;                                   // how wide it has been since it opened: it does not become narrower before it closes
        int hit;                                        // when a button in it was pressed last
        volatile bool dim, unseen;                      // it lets a press through, or did a moment ago; only its picture is seen, see pill.cs
        readonly System.Windows.Forms.Timer leaving = new System.Windows.Forms.Timer { Interval = 120 }, closing = new System.Windows.Forms.Timer();
        int changed, put, aside;                        // when the buttons changed, when the question came, when the window stepped aside
        Keys taken;
        // Nobody reads aloud: then a screen reader says everything. writes: the call was begun to write in it.
        bool silent, writes, read;                      // read: the question that is open was, or is being, read aloud
        int typed, newsAt;                              // when it was last told that somebody writes, and when a screen reader got its last news
        string heard = "";                              // what was said aloud since the last news
        readonly List<string> coming = new List<string>();      // the news that wait until the voice is silent
        Control aims;                                   // gets the keyboard when the question was read aloud

        public Phone()
        {
            SetStyle(Tone.Drawn, true);
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.Manual;
            AutoScaleMode = AutoScaleMode.None;
            KeyPreview = TopMost = true;
            Text = "LAL Air";
            glass = new Glass(this, yes => { unseen = !yes; Glaze(); }, Marks, stage.Glass);
            stage.Edge = () => { if (small && Visible) glass.Again(); };
            atButton = new Beside(() => Visible ? Bounds : Rectangle.Empty, Elsewhere);
            fold = new Push(Push.Look.Bare, "\uE921", () => { small = true; unfolded = false; Lay(); });
            shut = new Push(Push.Look.Bare, "\uE8BB", Close);
            large = new Push(Push.Look.Large, "\uE717", () => Do("begin"));
            anew = new Push(Push.Look.Round, "\uE717", () => Do("begin"));
            halt = new Push(Push.Look.Answer, "", () => Do("stop")) { On = true };
            mute = new Push(Push.Look.Round, "\uE720", Mute);
            write = new Push(Push.Look.Round, "\uE765", () => { if (writing) { writing = false; Lay(); } else Type(); });
            stop = new Push(Push.Look.Round, "\uE71A", () => Do("stop"));
            end = new Push(Push.Look.Round, "\uE778", () => Do("end")) { Ends = true };
            log = new Push(Push.Look.Small, "", () => Call.Say("log"));
            gear = new Push(Push.Look.Bare, "\uE713", Gear);
            gear.MouseDown += delegate { stays = Set || unchecked(Environment.TickCount - left) < 300; };
            settled.Tick += delegate { Settles(); };
            smaller = new Push(Push.Look.Small, "", () => Pressed(smaller, -1)) { Text = "A−" };
            bigger = new Push(Push.Look.Small, "", () => Pressed(bigger, 1)) { Text = "A+" };
            mine = new Push(Push.Look.Answer, "", Meant) { On = true };
            instead = new Push(Push.Look.Small, "", () => { writes = true; Do("write"); });
            field.TextChanged += delegate { Typing(); };
            detail = new TextBox { BorderStyle = BorderStyle.None, Multiline = true, ReadOnly = true, ScrollBars = ScrollBars.Vertical };
            under = new Card();
            under.Controls.Add(detail);
            line.Controls.Add(field);
            sheet.Controls.Add(talk);
            slide = new Slide(talk);
            talk.Open = path => Call.Say("open", path);
            talk.MouseDown += delegate { ToFront(0); };
            second.Tick += delegate { Count(); };
            leaving.Tick += delegate { Far(); };
            closing.Tick += delegate { Lay(); };
            // The keyboard and screen readers go through them in this order.
            Controls.AddRange(new Control[] { name, time, stage, head, body, more, steps, about, asked, under, answers, sheet, slide, now, line,
                                              large, halt, instead, foot, missed, mine, mute, write, stop, end, gear, anew, log, smaller, bigger,
                                              fold, shut, news });
            foreach (Control part in new Control[] { this, stage, name, time, head, body, more, foot, now, asked, about, missed, steps })
                Movable(part);
            foreach (Control part in Controls.Cast<Control>().Concat(new Control[] { this })) part.MouseEnter += delegate { Near(); };
        }

        protected override CreateParams CreateParams
        {
            get
            {
                CreateParams made = base.CreateParams;
                // Or Windows would bring it to the front whenever another window is closed. It has a button in the task bar all the same.
                made.ExStyle |= 0x08000000 | 0x40000;
                made.ClassStyle |= 0x20000;             // a shadow
                return made;
            }
        }

        protected override bool ShowWithoutActivation { get { return true; } }

        protected override void OnHandleCreated(EventArgs e)
        {
            base.OnHandleCreated(e);
            Window = Handle;
            Framed();
            glass.Belongs();
            // Not in the pictures of the screen that a model looks at.
            if (Environment.GetEnvironmentVariable(Seen) != "1") Win.SetWindowDisplayAffinity(Handle, 0x11);
            Glaze();
        }

        /// The large window has the round corners and the thin edge of Windows, where there are some. The small one brings its own.
        void Framed()
        {
            int round = small ? 1 : 2, edge = small ? unchecked((int)0xfffffffe) : ColorTranslator.ToWin32(Tone.Edge), frame = small ? 1 : 0;
            DwmSetWindowAttribute(Handle, 33, ref round, 4);
            plain = DwmSetWindowAttribute(Handle, 34, ref edge, 4) != 0 && !small;
            DwmSetWindowAttribute(Handle, 2, ref frame, 4);             // without it a shadow of the old, square form would stay
        }
        bool plain, follow = true;      // follow: the end of the conversation is in view, whatever comes to it

        // What it is told ----------------------------------------------------------------------------------------------------------

        public bool Open(Map q)
        {
            bool again = q.Flag("again");               // a fresh helper goes on with the window of the one before
            words = new Map(q["words"]);
            sayings = new Map(q["panel"]);
            if (panel != null) panel.Speaks(sayings);
            else Taste.Is(q.List("taste").Select(Convert.ToDouble).ToArray());         // later it is the panel that changes it
            foreach (Push button in new[] { fold, shut, gear, mute, write, stop, end, halt, mine }) button.Text = "";
            log.Text = Word("history");
            log.AccessibleName = Word("log");
            smaller.AccessibleName = Word("smaller");
            bigger.AccessibleName = Word("larger");
            mine.Text = Word("mine");
            instead.Text = Word("instead");
            hints.SetToolTip(smaller, Word("smaller") + " (Ctrl −)");
            hints.SetToolTip(bigger, Word("larger") + " (Ctrl +)");
            hints.SetToolTip(log, Word("log"));
            hints.SetToolTip(fold, Word("small"));
            hints.SetToolTip(shut, Word("close"));
            gear.AccessibleName = Word("models");
            hints.SetToolTip(gear, Word("models"));
            hints.SetToolTip(write, Word("write") + " (Enter)");
            fold.AccessibleName = Word("small");
            shut.AccessibleName = Word("close");
            write.Text = Word("write");
            stop.Text = halt.Text = Word("stop");
            end.Text = Word("hang up");
            anew.Text = Word("again");
            hints.SetToolTip(anew, anew.Text);
            field.AccessibleName = Word("write here");
            talk.AccessibleName = Word("talk");
            if (File.Exists(q.Text("icon"))) Icon = new Icon(q.Text("icon"));
            if (!here)
            {
                Remembered(again);
                Win.GetCursorPos(out first);
                state = "loading";
                caption = doing = request = phase = "";
                muted = writing = silent = writes = false;
                coming.Clear();
                aims = null;
                calling = again;
                if (!again) small = unfolded = false;
                question = null;
                lines.Clear();
                here = true;
                changed = Environment.TickCount;
            }
            Lay();
            if (!Visible) Whole(Show);
            Win.SetWindowPos(Handle, new IntPtr(-1), 0, 0, 0, 0, 0x13);         // above the others that are always on top, too
            if (!again) ToFront(0);
            return Shortcut(q.Text("keys"), again ? 25 : 0);
        }

        public void Told(Map q)
        {
            string before = state, old = phase;
            bool was = calling;
            state = q.Text("state");
            caption = q.Text("caption").Trim();
            doing = q.Text("doing").Trim();
            if (Set && panel.Asks) { settled.Stop(); settled.Start(); }
            var work = new Map(q["work"]);
            request = work.Text("request").Trim();
            phase = work.Text("phase");
            tells = work.Text("text").Trim();
            then = work.Text("then").Trim();
            deeds = work.List("steps").Select(Convert.ToString).ToArray();
            marks = work.List("marks").Select(Convert.ToString).ToArray();
            at = work.Int("at");
            of = work.Int("of");
            worked = work.Number("seconds");
            if (phase == "done" || phase == "failed" || phase == "") working.Reset(); else working.Restart();
            calling = during.Contains(state) || state == "trouble" && calling;
            if (calling && !was) Peak.Ready();
            if (phase != went) Peak.Works(went = phase);
            // The answer is often spoken at once, and how it went is to be seen before that.
            if (was && phase != old && (phase == "done" || phase == "failed")) stage.Briefly(phase, phase == "done" ? 1.3 : 2);
            if (atButton.Stands && (!calling || state == "trouble")) { atButton.Ends(false); Elsewhere(); }
            if (calling && !was)
            {
                lines.Clear();
                unfolded = silent = false;              // a call that is begun in the small window stays there
                if (writes) small = false;
                writing = writes;
                older = 0;
                if (ContainsFocus) stage.Focus();       // or Enter would press the next button
            }
            if (state != "loading") writes = false;
            if (!calling) writing = false;
            if (!calling && state != "ended" && state != "loading") small = false;          // whoever ends a call there is not shown the large one
            muted = state == "muted" || muted && calling && state != "listening" && state != "hearing";
            if (state == "hearing" && doing == "") unfolded = false;            // the next work is a new one
            stops = Array.IndexOf(new[] { "thinking", "working", "speaking" }, state) >= 0      // and while it hears somebody or nobody, as before
                || stops && (state == "hearing" || state == "trouble") || phase != "" && phase != "done" && phase != "failed";
            if (state == "working" && doing != "" && !unfolded) small = true;
            if (q.Number("seconds") > 0 || !was) { seconds = q.Number("seconds"); clock.Restart(); }
            else if (!calling) seconds += clock.Elapsed.TotalSeconds;
            Match part = Regex.Match(caption, @"(\d+)\D{1,6}(\d+)\s*MB");
            share = state != "loading" || !part.Success ? -1
                : Math.Min(1, double.Parse(part.Groups[1].Value) / Math.Max(1, double.Parse(part.Groups[2].Value)));
            if (calling != was || (state == "ready" || state == "ended") && before != state) changed = Environment.TickCount;
            second.Enabled = calling && here;
            foreach (Push button in new[] { large, anew, halt, stop, end, mute, instead }) button.Enabled = true;
            Lay();
            if (calling && !was && writing) field.Focus();
            // Before a call the keyboard is on the one button that matters, and a screen reader says which it is.
            if (!calling && question == null && before != state && large.Visible && Win.GetForegroundWindow() == Handle) large.Focus();
            if (state == "speaking") { heard += " " + caption; read = true; }
            else if (aims != null && read) Aim();
            Announce();
        }

        public void Line(Map q)
        {
            if (q.Text("who") == "window") { Order(q.Text("text")); return; }
            Said line = lines.Find(l => l.Number == q.Int("number"));
            if (line == null) lines.Add(line = new Said { Number = q.Int("number") });
            line.Who = q.Text("who");
            line.Text = q.Text("text");
            line.Kind = q.Text("kind");
            line.Came = Environment.TickCount;
            if (line.Kind == "unused") stage.Lost();
            if (line.Who == "you") { sent.Remove(line.Text); sent.Add(line.Text); follow = true; }
            Lay();
            if (silent && line.Who == "air" && (line.Kind == "" || line.Kind == "note")) Tell(line.Text);
        }

        // The settings: see panel.cs -----------------------------------------------------------------------------------------------

        Map sayings = new Map(null);
        readonly System.Windows.Forms.Timer settled = new System.Windows.Forms.Timer { Interval = 700 };
        volatile object set;                            // the window of the settings, for other threads

        /// Whether they are open.
        bool Set { get { return panel != null && panel.Stands; } }

        void Gear()
        {
            bool open = stays || Set;
            stays = false;
            if (open) { panel.Leaves(); return; }
            Opened();
            Wanted();
        }

        /// What there is to choose from is asked for every time: another program may have brought a model, or the other computer is on now.
        void Wanted() { wanted = Environment.TickCount; Call.Say("models"); }

        void Opened()
        {
            if (panel == null)
            {
                panel = new Settings(stage, Dressed, Above, () => { left = Environment.TickCount; leaving.Start(); });
                panel.Speaks(sayings);
            }
            panel.Opens(Under(Bounds), larger);
            set = panel.Handle;
        }

        /// What the panel hangs from: the small window as it will be, or the gear in the large one.
        Rectangle Under(Rectangle bounds) { return small ? bounds : gear.RectangleToScreen(gear.ClientRectangle); }

        /// The voices and the models have come. When nobody has pressed the gear its owner has asked for them aloud.
        public void Models(Map q)
        {
            bool waits = wanted != 0 && unchecked(Environment.TickCount - wanted) < 20000;
            wanted = 0;
            if (!waits && (!Set || panel.Leaving)) Opened();
            if (panel != null) panel.Told(new Map(q["pages"]));
        }

        /// Another model may need a while, or it does not start. When that is known the panel is told anew which one is on.
        void Settles()
        {
            settled.Stop();
            if (!Set || !panel.Asks || state == "changing" || state == "loading") return;
            panel.Asks = false;
            Wanted();
        }

        /// The work needs the place where they stand, so they go. Called from other threads.
        public bool Clears(Point at)
        {
            object there = set;
            if (there == null || Desk.Root(Win.WindowFromPoint(at)) != (IntPtr)there) return false;
            SetWindowLongW((IntPtr)there, -20, Win.GetWindowLong((IntPtr)there, -20) | 0x20);
            BeginInvoke((Action)(() => panel.Leaves(false)));
            return true;
        }

        public void Home(bool there) { stage.Home = there; }

        /// It was stopped: the mark falls together, and the words with it.
        void Falls()
        {
            stage.Briefly("stop", 1.2);
            shown = Fresh();
            shownAt = Environment.TickCount - 1000000;
            fallen = true;
            Lay();
        }

        /// What its owner has said about the window itself. It is no line of the conversation.
        void Order(string what)
        {
            if (what == "voice off" || what == "voice on") silent = what == "voice off";
            else if (what == "larger") Enlarge(1);
            else if (what == "smaller") Enlarge(-1);
            else if (what == "large" && small) Unfold();
            else if (what == "small" && calling) { small = true; unfolded = writing = false; Lay(); }
            else if (what == "stopped" && calling) Falls();
        }

        /// The settings hang below the small window, and lie on the large one.
        public void Above()
        {
            if (!Visible) return;
            Win.SetWindowPos(Handle, new IntPtr(-1), 0, 0, 0, 0, 0x13);
            if (!small && Set) panel.Rises();
        }

        /// True when the question stands at the button that it is about. Then the small window only says so, and the large one shows it as well.
        public bool Ask(Map q)
        {
            question = q;
            if (Set) panel.Leaves();                                // nothing lies over a question
            put = Environment.TickCount;
            read = false;
            foreach (Control old in answers.Controls.Cast<Control>().ToList()) old.Dispose();
            string[] options = q.List("options").Select(Convert.ToString).ToArray(), labels = q.List("labels").Select(Convert.ToString).ToArray();
            // What changes nothing comes first, and the yes last.
            var all = options.Select((value, i) => Tuple.Create(value, labels.Length == options.Length ? labels[i] : value))
                .OrderBy(o => o.Item1 == "no" ? 0 : o.Item1 == "yes" ? 2 : 1).ToList();
            foreach (var one in all)
                answers.Controls.Add(new Push(Push.Look.Answer, "", () => Answer(one.Item1))
                    { Text = one.Item2, Yes = one.Item1 == "yes", On = one.Item1 != "no" && one.Item1 != "yes", Tag = one.Item1 });
            Stand(all);
            Lay();
            if (silent || !calling)
                Tell(q.Text("text") + " " + string.Join(", ", answers.Controls.Cast<Push>().Select(b => b.Text)) + "\n" + q.Text("detail"));
            if (writing && field.Focused) return atButton.Stands;     // or the next letter of whoever is writing would press an answer
            aims = answers.Controls.Cast<Push>().FirstOrDefault(b => (string)b.Tag == q.Text("default"))
                ?? answers.Controls.Cast<Control>().FirstOrDefault() ?? field;
            bool reader;                                            // it says at once what has the keyboard, into the question that is read aloud
            if (silent || !calling || !SystemParametersInfoW(0x46, 0, out reader, 0) || !reader) Aim();
            return atButton.Stands;
        }

        void Stand(List<Tuple<string, string>> all)
        {
            atButton.Gone();
            try
            {
                if (calling && state != "trouble" && question.Has("near"))
                    atButton.Ask(question, all.Select(o => Tuple.Create(o.Item2, o.Item1 == "yes", (Action)(() => Answer(o.Item1)))).ToList(),
                                 larger);
            }
            catch (Exception e) { Program.Log(e); atButton.Gone(); }          // then it stands where it always did
            if (!atButton.Stands) Peak.Answered(false);
        }

        /// Nobody can point at the button any more, so the question stands in this window.
        void Elsewhere()
        {
            Peak.Answered(false);
            if (question == null) return;
            Lay();
            Call.Say("elsewhere", "", question.Int("number"));
        }

        /// How long the question at the button still waits.
        public void Remains(Map q) { if (question != null) atButton.Remains(q.Number("seconds"), q.Number("whole")); }

        void Aim()
        {
            Control part = aims;
            aims = null;
            if (part != null && !part.IsDisposed && question != null && Win.GetForegroundWindow() == Handle) part.Focus();
        }

        /// The question is over. `yes`: Air may go on, and does it at this moment.
        public void Unask(bool yes)
        {
            if (question == null) return;
            question = null;
            aims = null;
            atButton.Ends(yes);
            Peak.Answered(yes);
            if (!calling) changed = Environment.TickCount;          // the large button comes to the place of the answers
            Lay();
        }

        public void Loud(double loud) { if (Visible) stage.Loud(loud); }

        // What the owner does ------------------------------------------------------------------------------------------------------

        bool TooSoon { get { return unchecked(Environment.TickCount - changed) < Settled; } }

        /// It is told, and the button waits until the window is told what came of it.
        void Do(string what)
        {
            if (TooSoon) return;
            (what == "begin" ? small ? anew : large : what == "write" ? instead : what == "end" ? end : large.Visible || halt.Visible ? halt : stop).Enabled = false;
            Call.Say(what);
            hit = Environment.TickCount;
            if (what == "stop" && calling) Falls();
        }

        void Mute()
        {
            if (TooSoon || !calling) return;
            muted = !muted;
            if (!muted && state == "muted") state = "listening";
            Lay();
            Call.Say(muted ? "mute" : "unmute");
        }

        /// False when it came too soon to be one.
        bool Answer(string value)
        {
            if (question == null || unchecked(Environment.TickCount - put) < Rest) return false;
            Call.Say("answered", value, question.Int("number"));        // first of all: the work does not wait for anything that is seen here
            Unask(value == "yes" || value == "always");
            return true;
        }

        /// Nobody is hurried while they write.
        void Typing()
        {
            if (!calling || field.Text == "" || typed != 0 && unchecked(Environment.TickCount - typed) < 3000) return;
            typed = Environment.TickCount;
            Call.Say("typing");
        }

        void Type()
        {
            writing = true;
            older = 0;
            Lay();
            ToFront(0);
            field.Focus();
        }

        void Send()
        {
            string text = field.Text.Trim();
            if (text == "") return;
            if (question != null && answers.Controls.Count == 0)
            {
                if (Answer(text)) { field.Text = ""; writing = false; Lay(); }
                return;
            }
            field.Text = "";
            writing = false;
            Lay();
            stage.Focus();
            Call.Say("written", text);
        }

        /// What was heard last and not used, as long as it is worth a question.
        Said Unused()
        {
            Said last = calling && question == null ? lines.LastOrDefault() : null;
            return last != null && last.Kind == "unused" && unchecked(Environment.TickCount - last.Came) < Doubted * 1000 ? last : null;
        }

        /// The small window has no room for the conversation. What was just said hangs below it for as long as it takes to read.
        Said Latest()
        {
            Said last = small && calling && question == null && Unused() == null ? lines.LastOrDefault() : null;
            if (last == null || last.Who != "air" || last.Kind != "" && last.Kind != "note" || state == "hearing" && caption != "") return null;
            if (state != "speaking" && unchecked(Environment.TickCount - last.Came) > Rests + last.Text.Length * Reads) return null;
            return Doing().Contains(last.Text.Trim()) || request != "" && tells.Contains(last.Text.Trim()) ? null : last;
        }

        /// “That was for you.”
        void Meant()
        {
            Said last = Unused();
            if (last == null) return;
            lines.Remove(last);
            Lay();
            Call.Say("meant", last.Text);
        }

        /// How much larger than usual the window can be on this monitor, in tenths.
        double Most(Point at)
        {
            Rectangle room;
            float usual = Scaling(at, 1, out room);
            return Math.Max(1, Math.Min(Largest, Math.Floor(10 * Fits(room) / usual + 0.001) / 10));
        }

        /// One step up or down, 0: the usual size. It goes back over the same sizes, also from the end, which is where the monitor ends.
        void Enlarge(int step)
        {
            double most = Most(Corner), steps = (Math.Min(larger, most) - 1) / 0.2;
            steps = step > 0 ? Math.Floor(steps + 1.001) : step < 0 ? Math.Ceiling(steps - 1.001) : 0;
            larger = Math.Round(Math.Max(1, Math.Min(most, 1 + 0.2 * steps)), 1);
            if (!small && Visible) Win.DwmFlush();      // it has the time of one whole picture of the screen, and needs less
            Lay();
            Call.Grown();
        }

        void Pressed(Push button, int step)
        {
            Rectangle box = button.RectangleToScreen(button.ClientRectangle);
            Point mouse = MousePosition;
            if (box.Contains(mouse))                    // and not the keyboard
            {
                pressed = button;
                spot = mouse;
                within = new PointF((mouse.X - box.X) / (float)box.Width, (mouse.Y - box.Y) / (float)box.Height);
                away = false;
                gone = 0;
                leaving.Start();
            }
            Enlarge(step);
        }

        /// The one that can do nothing is dimmed. If it had the keyboard, that goes to the other one.
        void Able(bool up, bool down)
        {
            if (up) bigger.Enabled = true;
            if (down) smaller.Enabled = true;
            if (!up && bigger.Focused) (down ? smaller : (Control)stage).Focus();
            if (!down && smaller.Focused) (up ? bigger : (Control)stage).Focus();
            bigger.Enabled = up;
            smaller.Enabled = down;
        }

        /// What was asked for before comes back into the field.
        void Earlier(int step)
        {
            if (older == 0) draft = field.Text;             // what was being written comes back below the newest one
            older = Math.Max(0, Math.Min(sent.Count, older + step));
            field.Text = older == 0 ? draft : sent[sent.Count - older];
            field.SelectionStart = field.TextLength;
        }

        void Turn()
        {
            if (calling) Do("end"); else if (state != "loading") Do("begin");
        }

        protected override bool ProcessCmdKey(ref Message m, Keys key)
        {
            bool held = (m.LParam.ToInt64() >> 30 & 1) != 0;        // it goes on being held down
            Keys plainly = key & Keys.KeyCode;
            if ((key & Keys.Modifiers) == Keys.Control || (key & Keys.Modifiers) == (Keys.Control | Keys.Shift))
            {
                if (plainly == Keys.Oemplus || plainly == Keys.Add) { Enlarge(1); return true; }
                if (plainly == Keys.OemMinus || plainly == Keys.Subtract) { Enlarge(-1); return true; }
                if (plainly == Keys.D0 || plainly == Keys.NumPad0) { Enlarge(0); return true; }
            }
            if (field.Focused)
            {
                if (key == Keys.Enter) { if (!held) Send(); return true; }
                if (key == Keys.Escape) { writing = false; Lay(); stage.Focus(); return true; }
                if ((key == Keys.Up || key == Keys.Down) && question == null) { Earlier(key == Keys.Up ? 1 : -1); return true; }
                return base.ProcessCmdKey(ref m, key);
            }
            if (held && (key == Keys.Space || key == Keys.Enter || key == Keys.M)) return true;
            if (key == Keys.M && calling) { Mute(); return true; }
            bool other = ActiveControl is Push && ActiveControl != large || talk.Focused;
            if (key == Keys.Escape && calling && stops) { if (!held) Do("stop"); return true; }
            if (key == Keys.Enter && calling && question == null && !small && !other && !writing) { Type(); return true; }
            if ((key == Keys.Space || key == Keys.Enter) && large.Visible && large.Enabled && !other)
            {
                Do("begin");
                return true;
            }
            return base.ProcessCmdKey(ref m, key);
        }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            base.OnFormClosing(e);
            if (e.CloseReason == CloseReason.WindowsShutDown || e.CloseReason == CloseReason.ApplicationExitCall) return;
            e.Cancel = true;
            if (!here) return;
            here = calling = second.Enabled = false;
            pressed = null;
            question = null;
            glass.Gone();
            atButton.Gone();
            if (Set) panel.Leaves(false);
            Peak.Works("");
            closing.Stop();
            Hide();
            Lives();
            Call.Say("closed");
        }

        /// With Alt+Tab or its button in the task bar the owner comes to the window itself. No click does that in the small one.
        protected override void OnActivated(EventArgs e)
        {
            base.OnActivated(e);
            if (small && !TooSoon && !Set) Unfold();
        }

        void Unfold()
        {
            if (Set) panel.Leaves(false);                   // it hangs from the small window
            small = false;
            unfolded = true;
            Lay();
        }

        protected override void WndProc(ref Message m)
        {
            if (m.Msg == 0x312) { Turn(); return; }
            base.WndProc(ref m);
            if ((m.Msg == 0x2E0 || m.Msg == 0x7E) && grabbed == null) Lay();        // another scaling, another monitor
        }

        protected override void OnSystemColorsChanged(EventArgs e) { base.OnSystemColorsChanged(e); Lay(); }

        // Its place ----------------------------------------------------------------------------------------------------------------

        Tuple<Point, Point> grabbed;            // where the mouse went down, and where the window was then

        void Movable(Control part)
        {
            part.MouseDown += delegate(object _, MouseEventArgs e)
            {
                if (e.Button != MouseButtons.Left) return;
                glass.Settle();
                grabbed = Tuple.Create(MousePosition, Location);
                if (!small) ToFront(0);
            };
            part.MouseMove += delegate
            {
                if (grabbed == null) return;
                Location = new Point(grabbed.Item2.X + MousePosition.X - grabbed.Item1.X, grabbed.Item2.Y + MousePosition.Y - grabbed.Item1.Y);
            };
            part.MouseUp += delegate
            {
                if (grabbed == null) return;
                Size most = SystemInformation.DragSize;
                bool moved = Math.Abs(Left - grabbed.Item2.X) > most.Width || Math.Abs(Top - grabbed.Item2.Y) > most.Height;
                grabbed = null;
                if (moved)
                {
                    pressed = null;
                    stands = Left;
                    Point put = small ? new Point(Left + (near ? bare : Width) / 2, Top) : new Point(Right, Bottom);
                    // Near its usual place it takes that again, so there is a way back.
                    places[small ? 1 : 0] = null;
                    Measure(Corner);
                    Point usual = small ? new Point(work.Left + work.Width / 2, work.Top + Px(8))
                        : new Point(work.Right - Px(Edge), work.Bottom - Px(Edge));
                    if (Math.Abs(put.X - usual.X) > Px(24) || Math.Abs(put.Y - usual.Y) > Px(24)) places[small ? 1 : 0] = put;
                    Lay();
                }
                // The second press of two on a button that has gone meanwhile is not meant for what lies there now.
                else if (small && unchecked(Environment.TickCount - hit) > SystemInformation.DoubleClickTime) { Unfold(); ToFront(0); }
            };
        }

        static string Memory { get { return Path.Combine(Shop.Folder, "call-place.txt"); } }

        void Remembered(bool again)
        {
            if (Shop.Folder == "" || !File.Exists(Memory)) return;
            int[] at = Regex.Matches(File.ReadAllText(Memory), @"-?\d+").Cast<Match>().Select(m => int.Parse(m.Value)).ToArray();
            for (int i = 0; i + 2 < at.Length; i += 3)
                if (at[i] == 0 || at[i] == 4) places[at[i] / 4] = new Point(at[i + 1], at[i + 2]);
                else if (at[i] == 1) continue;                  // where the strip was that came before the bar
                else if (at[i] == 3) larger = Math.Max(1, Math.Min(Largest, at[i + 1] / 100.0));
                else if (again) { small = at[i + 1] == 1; unfolded = at[i + 2] == 1; }
        }

        void Remember()
        {
            string all = "2 " + (small ? 1 : 0) + " " + (unfolded ? 1 : 0) + "\n" + (larger > 1 ? "3 " + (int)Math.Round(larger * 100) + " 0\n" : "");
            for (int i = 0; i < 2; i++) if (places[i] != null) all += 4 * i + " " + places[i].Value.X + " " + places[i].Value.Y + "\n";
            if (Shop.Folder == "" || all == kept) return;
            kept = all;
            try { File.WriteAllText(Memory, all); }
            catch (IOException e) { Program.Log(e); }
        }

        void ToFront(int tries) { Front(this, tries); }

        public static void Front(Form it, int tries)
        {
            if (!it.Visible || Win.GetForegroundWindow() == it.Handle) return;
            if (tries > 0) try { Hand.TakeTurn(); } catch (Refused) { }         // Windows allows it only to whoever had the last input
            Win.SetForegroundWindow(it.Handle);
            if (Win.GetForegroundWindow() != it.Handle && tries < 6) After(tries == 0 ? 1 : 50, () => Front(it, tries + 1));
        }

        public static void After(int milliseconds, Action what)
        {
            var timer = new System.Windows.Forms.Timer { Interval = milliseconds };
            timer.Tick += delegate { timer.Dispose(); what(); };
            timer.Start();
        }

        volatile bool rests;
        public bool Stays { get { return rests; } set { rests = value; } }

        public bool Covers(Point at)
        {
            Rect box;
            return Win.IsWindowVisible(Window) && Win.GetWindowRect(Window, out box) && box.Box.Contains(at);
        }

        /// Clicks go through it, and what is behind it can be seen a little. It can still be read: this happens with every press of the work.
        public void Aside()
        {
            aside = Environment.TickCount;
            dim = true;
            SetWindowLongW(Window, -20, Win.GetWindowLong(Window, -20) | 0x80020);
            if (!unseen) SetLayeredWindowAttributes(Window, 0, Pale, 2);
        }

        public void Solid() { SetWindowLongW(Window, -20, Win.GetWindowLong(Window, -20) & ~0x20); }

        /// It stays pale for a little longer than it lets presses through, so that it does not flicker.
        public void Back()
        {
            if (Stays) return;
            int rest = 1500 - unchecked(Environment.TickCount - aside);
            if (rest > 0) { After(rest + 10, Back); return; }
            dim = false;
            Glaze();
            Invalidate(true);
        }

        /// The small window is of glass until the mouse comes or there is something to read. What lies behind shows, but no press goes through.
        void Glaze()
        {
            if (!IsHandleCreated) return;
            // Also the large one is a window that can be seen through: whenever it changes from one kind to the other Windows draws all of it anew.
            int look = Win.GetWindowLong(Handle, -20), wanted = dim ? look : (look | 0x80000) & ~0x20;
            if (wanted != look) SetWindowLongW(Handle, -20, wanted);
            SetLayeredWindowAttributes(Handle, 0, (byte)(unseen ? 1 : dim ? Pale : small && !Tone.Strong ? Shows : 255), 2);
        }

        /// The mouse of the owner is over it. The pointer of LAL Air never is: presses go through the window then, and it hears of nothing.
        void Near()
        {
            if (!small || near || dim) return;
            near = true;
            stands = Left;
            gone = 0;
            leaving.Start();
            Lay();
        }

        void Far()
        {
            if (grabbed != null) return;
            if (pressed != null) { Lets(); return; }
            gone = small && (Bounds.Contains(MousePosition) || Set) ? 0 : gone + 1;
            if (small && gone < 4) return;
            leaving.Stop();
            near = false;
            Lay();
        }

        /// The mouse goes away from A− and A+, so the window needs to stay around it no more. First it comes back wholly onto the monitor, and to
        /// its own place only when the mouse has left it: nothing runs away from a hand that is on its way to another button.
        void Lets()
        {
            bool there = away ? Bounds.Contains(MousePosition)
                : new[] { smaller, bigger }.Any(b => b.RectangleToScreen(b.ClientRectangle).Contains(MousePosition));
            gone = there ? 0 : gone + 1;
            if (gone < 2) return;
            gone = 0;
            if (away || !Bounds.Contains(MousePosition)) { pressed = null; leaving.Stop(); }
            away = true;
            Lay();
        }

        /// Not for those who want nothing to move. And when it takes over from another helper, nobody shall notice.
        bool Jumps { get { return !Visible || unchecked(Environment.TickCount - seen) < 500 || grabbed != null || Tone.Strong || !Stage.Moves; } }

        /// From one size to the next without a jump. The small one opens from its mark.
        void Go(Rectangle to)
        {
            bool opens = small && !wasSmall;
            wasSmall = small;
            if (!small) { glass.Gone(); Bounds = to; if (Set) panel.Follows(Under(to)); return; }
            int dot = Math.Min(to.Height, Px(Pill));
            Wear();
            glass.Go(to, Jumps, opens ? new Rectangle(to.X + (to.Width - dot) / 2, to.Y, dot, dot) : (Rectangle?)null);
            if (Set) panel.Follows(to);
        }

        void Wear()
        {
            glass.Wear(Px(Pill), scale, Tone.Strong ? 255 : dim ? Pale : Shows);
        }

        /// What is read is less transparent than what is only there.
        int Shows { get { return near || placed.Contains(now) || placed.Contains(asked) ? 250 : Pane; } }

        protected override void OnSizeChanged(EventArgs e) { base.OnSizeChanged(e); Cut(); }
        protected override void OnLocationChanged(EventArgs e) { base.OnLocationChanged(e); Cut(); }
        protected override void OnVisibleChanged(EventArgs e) { base.OnVisibleChanged(e); seen = Environment.TickCount; Cut(); }

        /// The form of the window, and the rim around it.
        void Cut()
        {
            if (!IsHandleCreated) return;
            if (!small || !here || !Visible) { if (Region != null && !small) Region = null; glass.Gone(); return; }
            Wear();
            glass.Cut();
        }

        /// Whether these keys begin and end a call from now on. The helper before this one may still hold them for a moment.
        bool Shortcut(string keys, int tries)
        {
            if (taken != Keys.None) UnregisterHotKey(Handle, 2);
            taken = Keys.None;
            uint extra = 0x4000;                // held down, it counts once
            Keys code = Keys.None;
            foreach (string part in keys.ToLowerInvariant().Split('+').Select(p => p.Trim()))
                if (part == "ctrl") extra |= 2;
                else if (part == "alt") extra |= 1;
                else if (part == "shift") extra |= 4;
                else if (part == "win" || part == "super") extra |= 8;
                else if (!Enum.TryParse(part.Length == 1 && char.IsDigit(part[0]) ? "D" + part : part, true, out code)) return false;
            if (code == Keys.None || (extra & 15) == 0) return false;
            if (RegisterHotKey(Handle, 2, extra, (uint)code)) taken = code;
            else if (tries > 0) After(200, () => Shortcut(keys, tries - 1));
            shortcut = taken == Keys.None ? "" : CultureInfo.InvariantCulture.TextInfo.ToTitleCase(keys.Replace(" ", "").ToLowerInvariant());
            Lay();
            return taken != Keys.None;
        }

        // How it looks -------------------------------------------------------------------------------------------------------------

        string Word(string which) { return words.Text(which); }
        int Px(double size) { return (int)Math.Round(size * scale); }
        Font Face(double size, bool bold = false) { return Tone.Face(size * scale, Tone.Kind(size, bold)); }

        /// Everything that is not put anywhere is not seen.
        void Put(Control part, int x, int y, int wide, int tall) { part.SetBounds(x, y, wide, tall); placed.Add(part); }

        /// A text at this place. Returns where it ends.
        int Write(Caption part, string text, Font font, Color ink, int x, int y, int wide, bool middle = false, int most = 9999)
        {
            part.Font = font;
            part.ForeColor = ink;
            part.Middle = middle;
            part.Text = text;
            int row = Tone.Row(font), all = Tone.Tall(text, font, wide), tall = Math.Min(most / row * row, all);
            if (middle && all > row)
            {
                int even = Tone.Even(text, font, wide);
                x += (wide - even) / 2;
                wide = even;
            }
            Put(part, x, y, wide, tall);
            return y + tall;
        }

        void Lay()
        {
            if (!here) return;
            if (!small && wasSmall && Visible) { glass.Gone(); Whole(LayAll); } else LayAll();
        }

        /// The large window comes at once and not piece by piece: until all of it is drawn there is so little of it that nobody sees it.
        void Whole(Action comes)
        {
            unseen = true;
            Glaze();
            comes();
            Win.Paint(Handle);
            Win.DwmFlush();                             // the screen has it now
            unseen = false;
            Glaze();
        }

        void LayAll()
        {
            Remember();
            Push[] row = { stop, mute, end, gear, anew, shut };
            int[] were = row.Select(b => small && near && placed.Contains(b) ? Left + b.Left : -1).ToArray();
            int on = Array.FindIndex(row, b => small && near && placed.Contains(b) && b.RectangleToScreen(b.ClientRectangle).Contains(MousePosition));
            if (small && wasSmall && !Jumps) glass.Hold();
            if (small) pressed = null;
            Point corner = Corner;
            Measure(corner);
            bool other = BackColor != Tone.Back;
            BackColor = Tone.Back;
            placed.Clear();
            bar = Rectangle.Empty;
            Put(news, 0, 0, 1, 1);
            Font = Face(12);
            open = calling && !muted && state != "trouble" && state != "changing";
            stage.Rings = !small;
            stage.Much = scale;
            stage.Shows(Mood(), share >= 0 ? share : of > 1 ? Math.Max(0, (Math.Min(at, of) - 0.5) / of) : -1);
            stage.AccessibleName = Word(open ? "open" : "shut");
            stage.Text = stage.AccessibleDescription = Headline();          // it is seen there, and this is for whoever does not see it
            foreach (Push button in new[] { fold, shut, mute, write, stop, end, gear, anew })
            {
                button.TakesKeyboard = !small;
                button.Brief = small;
                button.Font = Face(12);
            }
            mute.On = muted;
            mute.Sign = muted ? "\uEC54" : "\uE720";
            mute.Text = Word(muted ? "unmute" : "mute");
            stop.Enabled = stop.Enabled && stops || question != null && calling;
            Hint(mute, mute.Text + " (M)");
            Hint(stop, stop.Text + " (Esc)");
            Hint(end, Word("end call"));
            Hint(stage, small ? Word("large") : "");
            foreach (Control part in new Control[] { stage, now, asked }) part.Cursor = small ? Cursors.Hand : Cursors.Default;    // a press opens it
            double most = Most(corner);
            Able(larger < most, larger > 1 && most > 1);
            int broad = Px(Wide), tall = small ? LayPill(out broad) : LayWindow();
            foreach (Control part in Controls) part.Visible = placed.Contains(part);
            // The button that the mouse is on stays there, whatever comes or goes beside it. When it goes itself, the next one keeps its place.
            if (on >= 0) on = Enumerable.Range(on, row.Length - on).Concat(Enumerable.Range(0, on))
                .Where(i => were[i] >= 0 && placed.Contains(row[i])).DefaultIfEmpty(-1).First();
            if (on >= 0) stands = were[on] - row[on].Left;
            bool free = places[small ? 1 : 0] == null;
            var size = new Size(broad, tall);
            int gap = Px(Edge), x = (free ? work.Right - gap : corner.X) - size.Width, y = (free ? work.Bottom - gap : corner.Y) - size.Height;
            if (small)                      // its words make it grow to both sides, and the mouse only to the right: what lies under it stays there
            {
                x = near ? stands : (free ? work.Left + work.Width / 2 : corner.X) - size.Width / 2;
                y = free ? work.Top + Px(8) : corner.Y;
            }
            if (pressed != null)
            {
                x = spot.X - pressed.Left - (int)(within.X * pressed.Width);
                y = spot.Y - pressed.Top - (int)(within.Y * pressed.Height);
            }
            if (pressed == null || away)
            {
                x = Math.Max(work.Left, Math.Min(x, work.Right - size.Width));
                y = Math.Max(work.Top, Math.Min(y, work.Bottom - size.Height));
            }
            if (grabbed != null) { x = Left; y = Top; }             // the owner is dragging it, and other words are no reason to go back
            if (small != wasSmall) { if (!small) Region = null; Framed(); }
            Go(new Rectangle(x, y, size.Width, size.Height));
            Cut();
            Glaze();
            Lives();
            Invalidate(other);
            if (!small && Visible) Win.Paint(Handle);
        }

        /// Which monitor it is on.
        Point Corner { get { return places[small ? 1 : 0] ?? places[0] ?? first; } }

        void Hint(Control part, string text) { if (hints.GetToolTip(part) != text) hints.SetToolTip(part, text); }

        /// While the glass moves, a picture of the window goes with its left end. Only the mark in it is drawn anew each time.
        void Marks(Graphics g)
        {
            if (!placed.Contains(stage)) return;
            g.TranslateTransform(stage.Left, stage.Top);
            g.SetClip(stage.ClientRectangle);
            stage.Paints(g);
        }

        /// The companion comes out of the mark, so it has to know where that is.
        void Lives()
        {
            bool seen = here && Visible && stage.Visible;
            Peak.Lives(seen ? new PointF(Left + stage.Left + stage.Width / 2f, Top + stage.Top + stage.Height / 2f) : (PointF?)null, scale);
        }

        /// What the mark shows. What the owner has to know at once comes first.
        string Mood()
        {
            if (state == "trouble") return "trouble";
            if (question != null && calling) return "ask";
            if (!calling) return state == "loading" ? share >= 0 ? "work" : "think" : state == "ended" ? "over" : "rest";
            if (state == "hearing") return "hear";
            if (state == "speaking") return "speak";
            if (phase == "done" || phase == "failed") return phase;
            if (state == "changing" || state == "thinking" || phase == "thinking") return "think";
            return phase == "paused" ? "pause" : phase != "" ? "work" : muted ? "mute" : "listen";
        }

        /// The monitor of a place, and how large everything has to be there. On a small screen that is smaller than the owner has chosen.
        /// The owner has chosen another taste.
        public void Dressed()
        {
            Lay();
            glass.Again();
            Invalidate(true);
        }

        void Measure(Point at)
        {
            float wanted = Scaling(at, larger, out work);
            scale = Math.Min(wanted, Fits(work));
            if (small) scale *= (float)Taste.Size;
        }

        static float Fits(Rectangle room) { return Math.Min(room.Height / (Least + 2f * Edge), room.Width / (Wide + 2f * Edge)); }

        /// How large everything should be at this place, and what its monitor has for windows.
        public static float Scaling(Point at, double larger, out Rectangle work)
        {
            IntPtr monitor = MonitorFromPoint(at, 2);
            var info = new Win.MonitorInfo { Size = Marshal.SizeOf(typeof(Win.MonitorInfo)) };
            Win.GetMonitorInfoW(monitor, ref info);
            work = info.Work.Box;
            uint x, y;
            object system = Microsoft.Win32.Registry.GetValue(@"HKEY_CURRENT_USER\Software\Microsoft\Accessibility", "TextScaleFactor", 100);
            float wanted = Win.GetDpiForMonitor(monitor, 0, out x, out y) == 0 ? x / 96f : 1;
            return wanted * (float)larger * (system is int ? Math.Max(100, Math.Min(225, (int)system)) / 100f : 1);
        }

        int Seconds { get { return (int)(worked + working.Elapsed.TotalSeconds); } }

        /// The request was heard, and nobody knows yet what the first step is. Until then its words are what there is to see.
        bool Unclear { get { return request != "" && marks.Length == 0 && doing == "" && (phase == "thinking" || phase == "working"); } }

        /// What is known about how it goes, beyond that it thinks.
        string Nears { get { return tells.Trim('.', '…', ' ') == Word("thinking") ? "" : tells; } }

        /// The state in one or two words, for whoever does not see the mark.
        string Headline()
        {
            string mood = Mood();
            if (mood == "ask") return Word("asks");
            if (mood == "done") return Word("finished");
            if (mood == "failed" || mood == "trouble" || state == "changing" || !calling) return Word(mood == "failed" ? "failed" : state);
            if (mood == "hear") return Word("hearing");
            if (mood == "speak") return Word("speaking");
            if (phase != "") return Word(!Unclear ? phase : Seconds >= Slow ? "long" : "thinking");
            return Word(muted ? "muted" : state);
        }

        /// “Step 2 of 3 · 0:14”
        string Beside()
        {
            if (phase == "") return "";
            int all = Seconds;
            var parts = new List<string>();
            if (of > 1 && phase != "done" && phase != "failed") parts.Add(Word("step").Replace("{at}", at.ToString()).Replace("{of}", of.ToString()));
            parts.Add(all / 60 + ":" + (all % 60).ToString("00"));
            if (muted) parts.Add(Word("off"));
            return string.Join(" · ", parts);
        }

        /// The words that are heard, said or wrong right now. What is done stands in the list of the steps.
        string Now()
        {
            return state == "working" && phase == "" && doing != "" ? doing : muted && caption == "" && phase == "" ? Word("deaf")
                : phase != "" && state != "hearing" && state != "speaking" && state != "trouble" && phase != "paused" ? "" : caption;
        }

        /// What it is doing, in one sentence for the small window.
        string Doing()
        {
            int here = Array.IndexOf(marks, "now");
            return Now() != "" ? Now() : phase == "done" || phase == "failed" ? tells : here >= 0 ? deeds[here]
                : Unclear ? "“" + request + "”" : doing != "" ? doing : tells;
        }

        void Count()
        {
            int all = (int)(seconds + clock.Elapsed.TotalSeconds);
            time.Text = (all >= 3600 ? all / 3600 + ":" : "") + (all / 60 % 60).ToString("00") + ":" + (all % 60).ToString("00");
            if (!small && placed.Contains(more) && question == null && calling) more.Text = Beside();
            if (placed.Contains(mine) && Unused() == null) Lay();
            if (aims != null && !read && unchecked(Environment.TickCount - put) > 4000) Aim();          // nobody reads it aloud
        }

        /// What there is to tell in the small window: nothing that the mark says as well.
        string Fresh()
        {
            if (question != null) return "";
            if (state == "ended") return Word("ended") + ". " + (caption != "" ? caption : Word("lasted").Replace("{time}", Lasted()));
            if (Unused() != null) return Word("unused").Replace("{what}", "“" + Unused().Text + "”");
            string text = Latest() != null ? Latest().Text.Trim() : request != "" ? Doing() : Now();
            return text.Trim('.', '…', ' ') == Headline() || text.Trim('.', '…', ' ') == Word("thinking") ? "" : text;
        }

        /// What was heard and not used, when that is what stands in the small window right now.
        Said Doubtful()
        {
            Said unused = Unused();
            return unused != null && shown.Contains(unused.Text) ? unused : null;
        }

        /// What stands in the small window from now on. Returns in how many milliseconds something else wants its place, or 0.
        int News(bool hears)
        {
            string text = Fresh();
            int now = Environment.TickCount, since = unchecked(now - shownAt);
            // Nothing new: what was heard, said or done may still be read. That the microphone is closed, for one, is not true any more.
            if (text == "" && lasting && telling && !fallen) return 0;
            if (text.Trim('“', '”') == shown) return 0;                             // what was heard is now what was asked for
            if (telling && shown != "" && text != "" && !hears && state != "trouble" && since < Holds) return Holds - since;
            shown = text;
            shownAt = now;
            fallen = false;
            ending = hears;
            // An answer is shown to its end, and so is what is wrong or that it waits for its name. Of a step one line is enough.
            whole = Unused() == null && !hears && (Latest() != null || request == "" && doing == "");
            lasting = hears || request != "" || Latest() != null;
            return 0;
        }

        /// The mark, and beside it for a while what is new. Hanging up and the like come with the mouse; “Stop” is there for as long as Air
        /// works. A press on the mark opens the whole window, where everything else is.
        int LayPill(out int broad)
        {
            int high = Px(Pill), each = Px(34), x = high;
            bool asks = question != null && !atButton.Stands, hears = Mood() == "hear";
            int waits = question == null ? News(hears) : 0;                         // a question is no reason to tell it again
            string text = shown;
            // As long as something goes on it stays open, and only the words in it change. It closes once, when they were read.
            bool busy = !fallen && (hears || stops || state == "speaking" || state == "thinking" || state == "working");
            int rest = Rests + text.Length * Reads - unchecked(Environment.TickCount - shownAt);
            telling = text != "" && (busy || rest > 0 || near && telling);          // the mouse keeps the words, and does not bring old ones back
            bool tells = telling;
            closing.Stop();
            if (tells && !near && !busy) waits = waits > 0 ? Math.Min(waits, rest) : rest;
            if (tells && waits > 0) { closing.Interval = waits + 1; closing.Start(); }
            if (!tells && !asks) broadest = 0;
            Put(stage, 0, 0, high, high);
            if (asks)
            {
                int tall = LayAsked(out bare);
                broad = bare;
                if (near && calling) { Put(end, broad, (high - each) / 2, each, each); broad += each + Px(3); }
                return tall;
            }
            if (tells) x = Px(Slot);
            var buttons = new List<Push>();
            if (stops && (question == null || near)) buttons.Add(stop);
            int always = buttons.Count;
            if (near) buttons.AddRange(calling ? new[] { mute, end, gear } : new[] { gear, anew, shut });
            int right = buttons.Count > 0 ? Px(5) + buttons.Count * each + Px(3) : 0, row = Tone.Row(Face(14)), low = high;
            if (tells)
            {
                Said unused = Doubtful();
                // Beside the words: their button, the one that stops, or only a little room.
                int beside = unused != null ? Px(6) + Tone.Long(mine.Text, Face(13.5, true)) + Px(28) + Px(5)
                    : always > 0 ? Px(8) + always * each : Px(18);
                int most = Px(Spread) - x - beside;
                string seen = ending ? Ending(text, Face(14), most) : whole ? text : text.Replace('\n', ' ');
                int wide = busy ? most : Math.Max(broadest - x - beside, Math.Min(most, Tone.Long(seen, Face(14)) + Px(2)));
                broadest = Math.Max(broadest, x + wide + beside);
                now.Tail = false;
                low = Write(now, seen, Face(14), Tone.Ink, x, (high - row) / 2, wide, false, (whole ? 8 : 1) * row) + (high - row) / 2;
                x = now.Right + (unused != null ? Px(6) : right > 0 ? 0 : Px(18));
                if (unused != null)
                {
                    mine.Font = Face(13.5, true);
                    Put(mine, x, Px(5), Tone.Long(mine.Text, mine.Font) + Px(28), high - 2 * Px(5));
                    x = mine.Right + (right > 0 ? 0 : Px(5));
                }
            }
            bare = always > 0 ? x + Px(8) + always * each : tells ? x + (near ? Px(Doubtful() != null ? 5 : 18) : 0) : high;
            if (right > 0) x += Px(5);
            foreach (Push button in buttons) { Put(button, x, (high - each) / 2, each, each); x += each; }
            broad = x + (right > 0 ? Px(3) : 0);
            return Math.Max(high, low);                 // half of an odd number is rounded, and the bar must not become lower by that
        }

        /// The question in the small window, in the form that it has beside a button: one line if it can be, no, and yes.
        int LayAsked(out int broad)
        {
            int high = Px(Pill), x = Px(Slot), end = Px(5), tall = high - 2 * end, all = 0;
            Font font = Face(14.5, true);
            List<Push> buttons = answers.Controls.Cast<Push>().ToList();
            foreach (Push button in buttons)
            {
                button.Font = font;
                button.SetBounds(all, 0, Math.Max(Px(48), Tone.Long(button.Text, font) + Px(28)), tall);
                all = button.Right + Px(4);
            }
            string text = question.Text("text");
            int wide = Tone.Long(text, font) + Px(2);
            if (question.Text("detail").Trim() != "" || buttons.Count == 0 || buttons.Count > 3 || text.Contains("\n")
                || x + wide + Px(10) + all > Px(Broad))
            {
                broad = Px(Broad);
                return LayQuestion(x, (high - Tone.Row(font)) / 2, broad - x - Px(16), work.Height - Px(2 * Edge), 0) + Px(6);
            }
            wide = Math.Max(wide, broadest - x - Px(10) - all + Px(4) - end);
            Write(asked, text, font, Tone.Ink, x, (high - Tone.Row(font)) / 2, wide);
            answers.AutoScroll = false;
            Put(answers, asked.Right + Px(10), end, all - Px(4), tall);
            broad = answers.Right + end;
            return high;
        }

        /// The last words of what is being said, as many as there is room for.
        static string Ending(string text, Font font, int wide)
        {
            string seen = text = text.Replace('\n', ' ');
            for (int cut = 0; Tone.Long(seen, font) > wide;)
            {
                int next = text.IndexOf(' ', cut);
                if (next < 0 || next + 1 >= text.Length) return Tone.Fit(text.Substring(cut), font, wide);
                cut = next + 1;
                seen = "… " + text.Substring(cut);
            }
            return seen;
        }

        /// What was heard and not used, and a button that says it was meant. Returns where it ends.
        int LayUnused(int x, int y, int wide)
        {
            mine.Font = Face(13);
            int button = Tone.Long(mine.Text, mine.Font) + Px(28), tall = Px(30), row = Tone.Row(Face(13));
            string text = Word("unused").Replace("{what}", "“" + Unused().Text + "”");
            Write(missed, text, Face(13), small ? Tone.Firm : Tone.Soft, x, y + (tall - row) / 2, wide - button - Px(8), false, row);
            Put(mine, x + wide - button, y, button, tall);
            return y + tall;
        }

        /// The request and its steps, as many of them as there is room for. Returns how high that is.
        int FillSteps(bool brief, int wide, int room)
        {
            bool ended = phase == "done" || phase == "failed";
            int begin = marks.TakeWhile(m => m != "now" && m != "next").Count();        // how many are over
            int here = ended ? -1 : Array.IndexOf(marks, "now");
            int before = brief ? Math.Min(begin, 2) : Math.Min(begin, 5), after = brief ? 0 : Math.Min(marks.Length - begin - (here >= 0 ? 1 : 0), 4);
            Font small = Face(brief ? 12.5 : 14), large = Face(15, true);
            while (true)
            {
                steps.Begin(Px(brief ? 16 : 22), brief ? 0 : Px(12), Px(brief ? 1 : 5));
                int hidden = begin - before, later = marks.Length - begin - (here >= 0 ? 1 : 0) - after;
                if (!Unclear) steps.Add("", "“" + request + "”", small, Tone.Soft, brief ? Math.Max(1, 3 - before - (then != "" ? 1 : 0)) : 2);
                else if (!brief) steps.Add("", "“" + request + "”", Face(18, true), Tone.Ink, 4);
                string earlier = Word("earlier").Replace("{count}", hidden.ToString());
                if (!brief && hidden > 0) steps.Add(marks.Take(hidden).Contains("failed") ? "" : "done", earlier, small, Tone.Soft, 1);
                for (int i = hidden; i < begin; i++) steps.Add(marks[i], deeds[i], small, Tone.Soft, 1);
                if (!brief)
                {
                    if (here >= 0) steps.Add("now", deeds[here], large, Tone.Ink, 3);
                    else if (Unclear) steps.Add("now", Nears, small, Tone.Soft, 2);
                    else if (tells != "") steps.Add(ended ? "" : "now", tells, large, Tone.Ink, ended ? 4 : 2);
                    for (int i = 0; i < after; i++) steps.Add("next", deeds[begin + (here >= 0 ? 1 : 0) + i], small, Tone.Soft, 1);
                    if (later > 0) steps.Add("next", Word("later").Replace("{count}", later.ToString()), small, Tone.Soft, 1);
                }
                else if (Unclear) steps.Add("now", Nears, small, Tone.Soft, 2);
                if (then != "") steps.Add("", Word("then").Replace("{what}", "“" + then + "”"), small, Tone.Soft, 1);
                int tall = steps.Tall(wide);
                if (tall <= room || before == 0 && after == 0) return tall;
                if (after > 1 || before == 0) after--; else before--;
            }
        }

        int LayWindow()
        {
            int tall = Math.Min(Px(High), work.Height - 2 * Px(Edge)), left = Px(28), wide = Px(Wide) - 2 * left, top = Px(11), row = Px(26);
            // Around the mouse it is a little lower rather than below the end of the monitor.
            if (pressed != null) tall = Math.Max(Px(Least), Math.Min(tall, work.Bottom - spot.Y + top + (int)(within.Y * row)));
            Write(name, "LAL Air", Face(14, true), Tone.Ink, Px(20), Px(14), Tone.Long("LAL Air", Face(14, true)) + Px(8));
            Put(shut, Px(Wide - 44), Px(8), Px(36), Px(32));
            log.Font = smaller.Font = bigger.Font = Face(12);
            Put(bigger, Px(Wide - (calling ? 80 : 44) - 40), top, Px(38), row);
            Put(smaller, bigger.Left - Px(38), top, Px(38), row);
            int name_ = Tone.Long(log.Text, log.Font) + Px(12);
            Put(log, smaller.Left - name_, top, name_, row);
            Put(gear, log.Left - Px(36), Px(8), Px(36), Px(32));
            if (calling)
            {
                Count();
                Write(time, time.Text, Face(14), Tone.Soft, name.Right + Px(6), Px(14), gear.Left - name.Right - Px(6));
                Put(fold, Px(Wide - 80), Px(8), Px(36), Px(32));
            }
            if (question != null && calling)
            {
                Put(stage, Px(11), Px(41), Px(58), Px(58));
                LayQuestion(Px(24), Px(56), Px(Wide - 48), tall - Px(98), Px(46));
                LayButtons(tall);
                return tall;
            }
            bool room = tall >= Px(500);                        // on a low screen the picture makes place for the words
            int big = room ? 116 : 84;
            Put(stage, Px((Wide - big) / 2) - Px(7), Px(41), Px(big + 14), Px(big + 14));       // with room for the shadow
            if (question != null) { LayQuestion(left, Px(182), wide, tall - Px(46), 0, true); return tall; }
            if (calling)
            {
                int down = Px(41 + big + 14 + 1);
                if (Beside() != "") down = Write(more, Beside(), Face(13), Tone.Soft, 0, down, Px(Wide), true) + Px(10);
                int low = tall - Px(98);
                if (writing) { low -= Px(48); LayField(left, low + Px(4), wide); }
                if (Unused() != null) { low -= Px(40); LayUnused(left, low + Px(6), wide); }
                if (request != "")
                {
                    int most = low - down - (Now() == "" ? 0 : Px(60));        // what is heard needs its place, too
                    int list = Math.Min(FillSteps(false, Px(Wide - 32), most), most);
                    steps.Box = true;
                    Put(steps, Px(16), down, Px(Wide - 32), list);
                    down += list + Px(8);
                }
                LayTalk(left, down, wide, low, false);
                LayButtons(tall);
                return tall;
            }
            int y = Write(head, Word(state), Face(24, true), Tone.Ink, Px(20), Px(188), Px(Wide - 40), true) + Px(6);
            int below = tall - Px(106);
            large.Font = Face(18, true);
            large.Text = Word(state == "trouble" ? "retry" : state == "ended" ? "again" : "start");
            large.Sign = state == "trouble" ? "\uE72C" : "\uE717";
            large.Enabled = large.Enabled && state != "loading";
            if (share < 0) Put(large, left, below, wide, Px(60));
            if (share < 0 && state != "loading")
            {
                instead.Font = Face(13);
                int long_ = Tone.Long(instead.Text, instead.Font) + Px(24);
                Put(instead, (Px(Wide) - long_) / 2, below + Px(shortcut == "" ? 66 : 61), long_, Px(shortcut == "" ? 30 : 22));
            }
            if (state == "ready")
            {
                y = Write(body, Word("can"), Face(15), Tone.Soft, left, y, wide, true) + Px(12);
                if (Tone.Tall(Word("example"), Face(15), wide) <= below - y - Px(48))
                    y = Write(asked, Word("example"), Face(15), Tone.Ink, left, y, wide, true) + Px(12);
                // What is still being fetched while the call can begin already takes the place of the sentence about the language.
                Write(more, caption != "" ? caption : Word("language"), Face(12.5), Tone.Soft, left, y, wide, true, below - y);
                string keys = Word("keys").Replace("{keys}", shortcut);
                if (shortcut != "") Write(foot, keys, Face(12.5), Tone.Soft, Px(10), tall - Px(21), Px(Wide - 20), true);
            }
            else if (state == "ended")
            {
                y = Write(body, Word("lasted").Replace("{time}", Lasted()), Face(15), Tone.Soft, left, y, wide, true) + Px(10);
                if (caption != "") y = Write(more, caption, Face(15), Tone.Ink, left, y, wide, true, Px(84)) + Px(10);
                LayTalk(left, y, wide, below - Px(14), true);
            }
            else if (caption != "")
            {
                y = Write(body, caption, Face(15), state == "trouble" ? Tone.Ink : Tone.Soft, left, y, wide, true, below - y - Px(8)) + Px(16);
                if (share >= 0)
                {
                    bar = new Rectangle(left + Px(28), y, wide - Px(56), Px(6));
                    halt.Font = Face(14);
                    Put(halt, (Px(Wide) - Px(110)) / 2, y + Px(24), Px(110), Px(38));
                }
            }
            return tall;
        }

        /// “4 min 12 s”
        string Lasted()
        {
            int all = (int)seconds;
            return all >= 3600 ? all / 3600 + " h " + all / 60 % 60 + " min" : all >= 60 ? all / 60 + " min " + all % 60 + " s" : all + " s";
        }

        void LayButtons(int tall)
        {
            int x = Px(Wide) / 2 - 2 * Px(84);
            foreach (Push button in new[] { mute, write, stop, end }) { Put(button, x, tall - Px(86), Px(84), Px(72)); x += Px(84); }
        }

        void LayField(int x, int y, int wide)
        {
            field.Font = Face(15);
            field.BackColor = line.BackColor = Tone.Back;
            field.ForeColor = Tone.Ink;
            Put(line, x, y, wide, Px(40));
            field.SetBounds(Px(12), (Px(40) - field.Height) / 2, wide - Px(24), field.Height);
        }

        /// The conversation from the bottom upwards, with what is being said now below it in large letters. After a call: what was done.
        void LayTalk(int x, int y, int wide, int low, bool over)
        {
            string text = over ? "" : Now();
            Font big = Face(20);
            if (text != "")
            {
                if (Tone.Tall(text, big, wide) > 5 * Tone.Row(big) || state == "trouble") big = Face(16);
                now.Tail = true;
                int end = Write(now, text, big, Tone.Ink, x, y, wide, state == "trouble", Math.Min(low - y, 6 * Tone.Row(big)));
                if (state == "trouble") y = end + Px(12);       // it belongs to the mark above it, and what is heard to the buttons below it
                else
                {
                    now.Top = low - now.Height;
                    low = now.Top - Px(2);
                }
            }
            // The sentence that is being said is already there in large letters, and the request that is being done above it.
            int mine = over || request == "" ? -1 : lines.FindLastIndex(l => l.Who == "you" && request.StartsWith(l.Text));
            bool ended = phase == "done" || phase == "failed";
            Said open = Unused();
            List<Said> shown = lines.Where((l, i) => l != open && !(i == lines.Count - 1 && text != "" && l.Text.Contains(text)) && i != mine
                                                     && !(ended && mine >= 0 && i > mine && (l.Kind == "done" || l.Kind == "failed"))).ToList();
            List<Said> done = lines.Where(l => l.Kind == "done" || l.Kind == "failed" || l.Kind == "file").ToList();
            if (over && done.Count > 0)
            {
                y = Write(asked, Word("done"), Face(15), Tone.Soft, x, y, wide) + Px(8);
                shown = done;
            }
            if (shown.Count == 0)
            {
                if (!over && text == "" && state == "listening" && request == "")
                    Write(body, Word("example"), Face(16), Tone.Ink, x, y + Px(20), wide, true, low - y - Px(20));
                return;
            }
            talk.Take(Face(15));
            talk.BackColor = Tone.Back;
            int room = low - y, outside = SystemInformation.VerticalScrollBarWidth;
            if (room < 2 * talk.Font.Height) return;
            // Whoever reads further up is not taken away from there by what is new.
            int down = talk.Down;
            if (talk.TextLength == 0 || talk.Whole - talk.Height - down < 2 * talk.Font.Height) follow = true;
            talk.SetBounds(0, 0, wide, room);
            talk.Fill(shown.Select(l => l.Kind != "unused" ? l : new Said
                { Number = l.Number, Who = l.Who, Kind = "note", Text = Word("unused").Replace("{what}", "“" + l.Text + "”") }), Px(20));
            bool longer = talk.Whole > room;
            if (longer) talk.Width = wide + outside;
            int tall = longer ? room : talk.Whole;
            talk.Height = tall;
            talk.Down = over ? 0 : talk.Whole;
            // A line of which only a half can be seen looks like a mistake.
            if (longer) tall = over ? talk.LineAfter(tall - talk.Font.Height) - 1 : tall - Math.Max(0, talk.LineAfter(0) - 1);
            talk.Height = tall;
            if (!over) { talk.Down = follow ? talk.Whole : down; y = low - tall; }
            follow = false;
            Put(sheet, x, y, wide, tall);
            if (longer) Put(slide, x + wide + Px(8), y, Px(10), tall);
            talk.Invalidate();
            slide.Invalidate();
        }

        /// The question, all of what it is about, and the answers. In the large window the first line is further right by `lead`, beside the mark.
        /// `alone`: before a call it stands in the middle, and its answers at the end. Returns where they end.
        int LayQuestion(int x, int y, int wide, int low, int lead, bool alone = false)
        {
            string text = question.Text("detail").Replace("\r\n", "\n").Trim('\n');
            bool own = writing && calling && !small && answers.Controls.Count > 0;      // the answer is written instead of pressed
            if (own) low -= Px(54);
            List<Push> buttons = answers.Controls.Cast<Push>().ToList();
            Font font = Face(small ? 14.5 : 15, true);
            int gap = Px(small ? 4 : 10), tall = Px(small ? 32 : 44), pad = Px(10);
            int each = buttons.Count == 0 ? 0 : (wide - (buttons.Count - 1) * gap) / buttons.Count;
            bool beside = buttons.Count > 0 && buttons.All(b => Tone.Long(b.Text, font) + Px(32) <= each);
            int needs = beside || buttons.Count == 0 ? tall : buttons.Count * (tall + Px(6));
            int most = low - y - Px(14), room = Math.Min(needs, text == "" ? most * 2 / 3 : most / 2);
            most -= room;
            if (request != "" && calling && !small)             // what it is about: the owner may have looked elsewhere for a while
                y = Write(about, "“" + request + "”", Face(12.5), Tone.Soft, x + lead, y, wide - lead, alone, Tone.Row(Face(12.5))) + Px(4);
            y = Write(asked, question.Text("text"), Face(small ? 14.5 : 17, true), Tone.Ink, x + lead, y, wide - lead, alone,
                      text == "" ? most : most / 2);
            y = Math.Max(y + Px(small ? 8 : 12), lead > 0 ? stage.Bottom + Px(8) : 0);
            if (text != "")
            {
                detail.Font = Face(14);
                detail.BackColor = under.BackColor = Tone.Quiet;
                detail.ForeColor = Tone.Ink;
                detail.Text = text.Replace("\n", "\r\n");
                int whole = Tone.Tall(text, detail.Font, wide - 2 * pad - Px(4)) + 2, free = Math.Max(Px(40), low - room - Px(14) - y - 2 * pad);
                detail.ScrollBars = whole > free ? ScrollBars.Vertical : ScrollBars.None;
                Put(under, x, y, wide, Math.Min(whole, free) + 2 * pad);
                detail.SetBounds(pad, pad, wide - pad - (whole > free ? Px(4) : pad), Math.Min(whole, free));
                y += under.Height + Px(small ? 6 : 14);
            }
            if (buttons.Count == 0) { LayField(x, y, wide); y += Px(44); }
            else
            {
                answers.AutoScroll = needs > room;
                int full = wide - (needs > room ? SystemInformation.VerticalScrollBarWidth + Px(4) : 0), at = 0;
                // In the small window they are as wide as their words and stand at the right. In the large one they are easy to hit.
                Func<Push, int> its = b => small ? Tone.Long(b.Text, font) + Px(28) : each;
                if (beside && small) at = wide - buttons.Sum(its) - (buttons.Count - 1) * gap;
                foreach (Push button in buttons)
                {
                    button.Font = font;
                    if (beside) button.SetBounds(at, 0, its(button), tall); else button.SetBounds(0, at, full, tall);
                    at += beside ? its(button) + gap : tall + Px(6);
                }
                if (alone) y = Math.Max(y, low - room);
                Put(answers, x, y, wide, room);
                y += room + Px(4);
            }
            if (own) { LayField(x, y + Px(6), wide); y += Px(54); }
            return y;
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            base.OnPaint(e);
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            if (bar.Width > 0)
                using (GraphicsPath all = Tone.Round(bar.X, bar.Y, bar.Width, bar.Height, 99),
                                    part = Tone.Round(bar.X, bar.Y, Math.Max(bar.Height, (float)(bar.Width * share)), bar.Height, 99))
                using (Brush edge = new SolidBrush(Tone.Edge), fill = new SolidBrush(Tone.Fill)) { g.FillPath(edge, all); g.FillPath(fill, part); }
            g.SmoothingMode = SmoothingMode.None;
            if (plain) using (var pen = new Pen(Tone.Edge)) g.DrawRectangle(pen, 0, 0, Width - 1, Height - 1);
        }

        /// What a screen reader says by itself: only what LAL Air does not say aloud, or everything would be heard twice.
        void Announce()
        {
            string fresh = "";
            if (phase == "done") fresh = Word("finished") + ". " + (heard.Contains(tells) ? "" : tells);
            else if (state == "working" && doing != "") fresh = doing;
            else if (state == "trouble" || state == "loading" && share < 0) fresh = Word(state) + ". " + caption;
            else if (state == "ready" || state == "muted" || state == "ended") fresh = Word(state);
            else if (request != "" && Unclear) fresh = Word("thinking");
            else if (state == "listening" && caption != "" && phase == "") fresh = caption;        // that it waits for its name
            else if (muted) return;
            if (fresh == told) { Pass(); return; }
            told = fresh;                                       // when there is none, the same news is told again next time
            if (phase == "" || phase == "thinking") heard = state == "speaking" ? heard : "";
            if (fresh != "") Tell(fresh); else Pass();
        }
        string told = "";

        /// One after the other, and never into the voice of LAL Air. Of news that were replaced meanwhile only the last few are worth it.
        void Tell(string text)
        {
            if (text.Trim() == "" || coming.LastOrDefault() == text) return;
            coming.Add(text.Trim());
            if (coming.Count > 3) coming.RemoveAt(0);
            Pass();
        }

        void Pass()
        {
            if (coming.Count == 0 || state == "speaking") return;
            int rest = 900 - unchecked(Environment.TickCount - newsAt);
            if (rest > 0 && rest <= 900) { After(rest + 10, Pass); return; }
            newsAt = Environment.TickCount;
            if (news.Text == coming[0]) news.Text = "";         // told again, it has to change
            news.Text = coming[0];
            coming.RemoveAt(0);
            if (coming.Count > 0) After(910, Pass);
        }

        [DllImport("user32.dll")] static extern bool SystemParametersInfoW(uint what, uint a, out bool on, uint how);
        [DllImport("user32.dll")] static extern bool RegisterHotKey(IntPtr window, int id, uint extra, uint key);
        [DllImport("user32.dll")] static extern bool UnregisterHotKey(IntPtr window, int id);
        [DllImport("user32.dll")] static extern IntPtr MonitorFromPoint(Point at, uint other);
        [DllImport("user32.dll")] static extern int SetWindowLongW(IntPtr window, int which, int value);
        [DllImport("user32.dll")] static extern bool SetLayeredWindowAttributes(IntPtr window, uint key, byte alpha, uint how);
        [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr window, int which, ref int value, int size);
    }
}
