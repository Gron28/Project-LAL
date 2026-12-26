// The settings: one small panel that grows out of the bar, with three pages: how Air looks, its voice, and who thinks. In the middle stands the sign
// itself, and round it a ring: the colours, the voices, or how much of the plan or the memory is used. Which voices and models there are it is told,
// see panel.py; it shows them and tells what was chosen, and what that means is decided there. Only the look is tried on here at once, see taste.cs.
//
// It is one picture (a Sheet, with its shadow), and above it lies a window that nobody sees: that one gets the mouse and the keyboard, and tells a
// screen reader what stands where. When nothing moves nothing is drawn, and no timer runs.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Globalization;
using System.Linq;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace Air
{
    class Settings : Form
    {
        // In pixels of a screen without scaling.
        const int Wide = 336, Side = 20, Inner = Wide - 2 * Side, Dial = 232, Out = 112, In = 78, Above = 40, Around = 56, Below = 84;
        const float Corner = 28, MidX = Wide / 2f, MidY = 174.5f, Under = 296.5f;       // the middle of the ring, and where the words below it begin
        const double Grows = 0.36, Folds = 0.16, Comes = 0.24, Glides = 0.34, Fills = 0.6, Tries = 2.6, Listens = 8;    // seconds
        const int Calm = 260;                   // milliseconds after the last change until it is told
        static readonly Color Ground = Color.FromArgb(0xf3, 0xf2, 0xe8), Way = Color.FromArgb(0xec, 0xeb, 0xdf),
            Off = Color.FromArgb(0xdf, 0xdd, 0xd0),
            Line = Color.FromArgb(0xe6, 0xe4, 0xd6), Lit = Color.FromArgb(0xea, 0xe8, 0xd8);
        // Two colours that go together: hue and strength of the first, and of the second one. The first pair is the usual one.
        static readonly string[] pairs = { "air", "mercury", "sea", "violet", "rose", "leaf" };
        static readonly double[][] colours = { new[] { 55, .88, 97, .585 }, new[] { 212, .1, 220, .3 }, new[] { 176, .72, 214, .68 },
                                               new[] { 264, .52, 228, .6 }, new[] { 342, .5, 292, .42 }, new[] { 92, .68, 160, .6 } };
        // The sliders for the look: which number of the taste, the words at both ends, from where to where it goes, and in how many steps.
        // The usual value has to be one of them, or nobody finds it again.
        static readonly object[][] looks = { new object[] { 4, "plain", "metal", 0.0, 1.0, 40 }, new object[] { 5, "calm", "lively", .4, 1.6, 40 },
                                             new object[] { 6, "crisp", "soft", 0.0, 1.0, 40 }, new object[] { 7, "small", "large", .8, 1.4, 30 } };

        enum Kind { Tab, Grip, Pair, Slide, Voice, Choice, Model, Flip, More, Text }

        /// Something that can be pressed or read. Its box is in pixels of the panel.
        class Part
        {
            public Kind Kind;
            public string Key, Name, Text = "", Help = "", From = "", To = "";      // Help: more about it, for a screen reader
            public Rectangle Box;
            public bool On;
            public double Value, Least, Most = 1, Step = 1;
            public Action<double> Moves;            // to this value, for a slider
            public Action Does = delegate { };
            public string Said;                     // the value as a screen reader says it
        }

        class Choice { public string What, Id, Name, Full, Text, Sign; public bool On; public double[] Ring; }
        class Tongue { public string Name; public List<Choice> Voices; }
        class Number { public string Id, Name, From, To, Unit; public double Value, Least, Most, Step; }
        class Switch { public string Id, Name, Text; public bool On; }
        class Place { public string Name, Title, Text; public List<Choice> Models; public List<Switch> Flips; }

        readonly Stage stage;                       // the sign in the bar: what goes on there is seen here, too
        readonly Action dressed, above, gone;       // the taste is another one; the bar shall lie above; the panel has closed
        readonly Sheet sheet = new Sheet();
        readonly Timer timer = new Timer(), tells = new Timer { Interval = Calm };
        readonly Stopwatch clock = Stopwatch.StartNew();
        readonly Sign sign = new Sign();
        readonly Pose pose = new Pose();
        readonly Dictionary<string, Glide> glides = new Dictionary<string, Glide>();
        readonly List<Part> parts = new List<Part>();
        Map words = new Map(null);
        List<Tongue> tongues;                       // null until it has been told
        List<Number> numbers = new List<Number>();
        List<Switch> flips = new List<Switch>(), always = new List<Switch>();
        List<Place> places;
        Choice more;
        string none = "";
        int page, tongue, place, first;             // which page, language and place are seen, and the first row of the models that is
        string focus = "tab0", over = "", held = "";
        bool keys;                                  // it is used with the keyboard, so the focus is seen
        bool closes, opens;
        Rectangle bar, work;
        float scale = 1;
        double larger = 1;
        int high;                                   // of this page, in pixels
        double tried, listens, heard, last, since;  // until then the sign shows a new look, or waits for a voice to try; until then it speaks
        Action later;                               // what is told as soon as nothing changes any more
        bool wore, wears;                           // the taste has changed and was not told yet; and the bar does not wear it yet
        IntPtr front;                               // the program that had the keyboard before
        bool hangs;                                 // below the bar, and not above it
        Leaf face, leaf, grown;                     // the panel; with its shadow; and on the way out of the bar
        Graphics pen;
        Bitmap ring;
        int[] below;                                // the shadow, for this height
        int belowHigh;

        public bool Stands { get; private set; }
        public bool Leaving { get { return closes; } }

        public Settings(Stage stage, Action dressed, Action above, Action gone)
        {
            this.stage = stage;
            this.dressed = dressed;
            this.above = above;
            this.gone = gone;
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.Manual;
            AutoScaleMode = AutoScaleMode.None;
            ShowInTaskbar = false;
            TopMost = true;
            SetStyle(ControlStyles.Selectable | ControlStyles.UserPaint, true);
            timer.Tick += delegate { Beat(); };
            tells.Tick += delegate { Settle(); };
            stage.Goes = () => { if (Stands && !closes) Wake(); };
        }

        protected override CreateParams CreateParams
        {
            get
            {
                CreateParams made = base.CreateParams;
                made.ExStyle |= 0x80000 | 0x80;         // layered, not in the task switcher
                return made;
            }
        }

        protected override void OnHandleCreated(EventArgs e)
        {
            base.OnHandleCreated(e);
            SetLayeredWindowAttributes(Handle, 0, 1, 2);    // as good as clear, and the mouse still finds it
            Win.SetWindowDisplayAffinity(Handle, 0x11);
        }

        // What it is told ----------------------------------------------------------------------------------------------------------

        public void Speaks(Map words)
        {
            this.words = words;
            Text = Word("title");
            if (Stands) Fresh();
        }

        /// The voices and the models, as panel.py puts them. What its owner looks at stays.
        public void Told(Map q)
        {
            Map voice = new Map(q["voice"]), mind = new Map(q["mind"]);
            bool begins = places == null;
            Func<object, Choice> choice = o =>
            {
                var m = new Map(o);
                return new Choice { What = m.Has("what") ? m.Text("what") : "model", Id = m.Text("id"), Name = m.Text("name"), Sign = m.Text("sign"),
                    Full = m.Has("full") ? m.Text("full") : m.Text("name"), Text = m.Text("text"), On = m.Flag("on"),
                    Ring = m.List("ring").Select(Convert.ToDouble).ToArray() };
            };
            Func<Map, List<Switch>> switches = m => m.List("flips").Select(o => new Map(o))
                .Select(f => new Switch { Id = f.Text("id"), Name = f.Text("name"), Text = f.Text("text"), On = f.Flag("on") }).ToList();
            List<Map> spoken = voice.List("languages").Select(o => new Map(o)).ToList(), found = mind.List("places").Select(o => new Map(o)).ToList();
            tongues = spoken.Select(m => new Tongue { Name = m.Text("name"), Voices = m.List("voices").Select(choice).ToList() }).ToList();
            if (begins || tongue >= tongues.Count) tongue = Math.Max(0, spoken.FindIndex(m => m.Flag("on")));
            numbers = voice.List("sliders").Select(o => new Map(o)).Select(m => new Number { Id = m.Text("id"), Name = m.Text("name"),
                From = m.Text("from"),
                To = m.Text("to"), Unit = m.Text("unit"), Value = m.Number("value"), Least = m.Number("least"), Most = m.Number("most", 100),
                Step = Math.Max(1, m.Number("step", 1)) }).ToList();
            flips = switches(voice);
            always = switches(mind);
            none = voice.Text("none");
            more = voice.Has("more") ? choice(voice["more"]) : null;
            places = found.Select(m => new Place { Name = m.Text("name"), Title = m.Text("title"), Text = m.Text("text"), Flips = switches(m),
                                                   Models = m.List("models").Select(choice).ToList() }).ToList();
            if (begins || place >= places.Count) place = Math.Max(0, found.FindIndex(m => m.Flag("on")));
            if (Stands) Fresh();
        }

        // Coming and going ---------------------------------------------------------------------------------------------------------

        double Now { get { return clock.Elapsed.TotalSeconds; } }
        string Word(string which) { return words.Text(which); }
        int Px(double size) { return (int)Math.Round(size * scale); }
        float S(double size) { return (float)(size * scale); }
        Font Face(double size, bool bold = false) { return Tone.Face(size * scale, Tone.Kind(size, bold)); }

        /// Below this place: the bar, or the button for it in the large window.
        public void Opens(Rectangle bar, double larger)
        {
            if (Stands && !closes) { Follows(bar); return; }
            double from = At("open");                               // it may still be on its way back into the bar
            front = Win.GetForegroundWindow();
            this.larger = larger;
            closes = false;
            Stands = opens = true;
            keys = false;
            over = held = "";
            tried = listens = heard = 0;
            first = 0;
            glides.Clear();
            focus = "tab" + page;
            Follows(bar);
            Win.SetWindowLongW(Handle, -20, Win.GetWindowLong(Handle, -20) & ~0x20);            // see Phone.Clears
            Go("open", from, 1, Grows, true);
            Show();
            Win.SetWindowPos(Handle, new IntPtr(-1), 0, 0, 0, 0, 0x13);
            Takes(0);
            Wake();
            Beat();
            above();
        }

        /// The bar is somewhere else now, or has another size.
        public void Follows(Rectangle bar)
        {
            if (!Stands || closes) return;
            this.bar = bar;
            var middle = new Point(bar.X + bar.Width / 2, bar.Y + bar.Height / 2);
            float wanted = Phone.Scaling(middle, larger, out work), room = Math.Max(work.Bottom - bar.Bottom, bar.Top - work.Top);
            wanted = Math.Min(wanted, Math.Min(room / 640f, work.Width / (float)(Wide + 16)));
            if (wanted != scale || face == null) { scale = wanted; Paper(); }
            Fresh(opens);
        }

        /// Above everything else. What is seen is the sheet, and the window that gets the presses lies right below it.
        public void Rises()
        {
            Win.SetWindowPos(Handle, new IntPtr(-1), 0, 0, 0, 0, 0x13);
            if (sheet.Shown) Win.SetWindowPos(sheet.Handle, new IntPtr(-1), 0, 0, 0, 0, 0x13);
        }

        /// Closed by its owner: whoever was written in before goes on being it.
        public void Leaves(bool back = true)
        {
            if (!Stands || closes) return;
            Settle();
            closes = true;
            held = "";
            if (back && front != IntPtr.Zero && Win.GetForegroundWindow() == Handle) Win.SetForegroundWindow(front);
            Hide();
            if (!Stage.Moves) { Gone(); return; }
            Go("open", At("open"), 0, Folds, false);
            Wake();
        }

        void Gone()
        {
            timer.Stop();
            sheet.Hide();
            Stands = closes = opens = false;
            glides.Clear();
            Drop();
            gone();
        }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            base.OnFormClosing(e);
            if (e.CloseReason == CloseReason.WindowsShutDown || e.CloseReason == CloseReason.ApplicationExitCall) return;
            e.Cancel = true;                                        // Alt+F4, or another program closes it: it is there again the next time
            Leaves();
        }

        /// Whoever presses something beside it is done with it.
        protected override void OnDeactivate(EventArgs e) { base.OnDeactivate(e); Leaves(false); }

        /// Windows gives the keyboard only to whoever had the last press.
        void Takes(int tries)
        {
            if (!Stands || closes || Win.GetForegroundWindow() == Handle) return;
            if (tries > 0) try { Hand.TakeTurn(); } catch (Refused) { }
            Win.SetForegroundWindow(Handle);
            if (Win.GetForegroundWindow() == Handle || tries > 5) return;
            var again = new Timer { Interval = 40 };
            again.Tick += delegate { again.Dispose(); Takes(tries + 1); };
            again.Start();
        }

        // How things move ----------------------------------------------------------------------------------------------------------

        class Glide { public double From, To, Began, Lasts; public bool Springs; }

        /// Goes there in this time. Where nothing shall move it is there at once.
        void Go(string which, double from, double to, double lasts, bool springs)
        {
            glides[which] = new Glide { From = from, To = to, Began = Now, Lasts = Stage.Moves ? lasts : 0, Springs = springs };
            Wake();
        }

        void To(string which, double to, double lasts = Glides, bool springs = true)
        {
            Glide old;
            if (glides.TryGetValue(which, out old) && old.To == to) return;
            if (old == null || opens) Jump(which, to); else Go(which, At(which), to, lasts, springs);
        }

        void Jump(string which, double to)
        {
            Glide old;
            if (!glides.TryGetValue(which, out old) || old.To != to) Go(which, to, to, 0, false);
        }

        double At(string which, double other = 0)
        {
            Glide g;
            if (!glides.TryGetValue(which, out g)) return other;
            double t = Math.Max(0, Now - g.Began);
            if (t >= g.Lasts * (g.Springs ? 1.7 : 1) || g.Lasts <= 0) return g.To;
            double part = g.Springs ? Spring.At(t, g.Lasts, 0.74) : 1 - (1 - t / g.Lasts) * (1 - t / g.Lasts);
            if (which == "open" && g.To == 0) part = t / g.Lasts * t / g.Lasts;
            return g.From + (g.To - g.From) * part;
        }

        bool Goes(Glide g) { return Now - g.Began < g.Lasts * (g.Springs ? 1.7 : 1); }

        void Wake()
        {
            if (timer.Enabled || !Stands) return;
            last = Now - 0.016;
            timer.Interval = 15;
            timer.Start();
        }

        /// One picture, of as little as has changed.
        void Beat()
        {
            double now = Now, passed = Math.Min(0.066, now - last);
            last = now;
            if (wears) { wears = false; dressed(); }                            // once for each picture, however fast the mouse is
            Glide open;
            bool folds = glides.TryGetValue("open", out open) && Goes(open), inner = glides.Values.Any(g => g != open && Goes(g)),
                all = dirty || inner || went,
                signs = !closes && Signs(now, passed);
            if (closes && !folds) { Gone(); return; }
            went = inner;                                                       // once more after the last movement, where it ends
            dirty = false;
            Tall = Math.Min(face.Box.Height, (int)Math.Round(Math.Max(Px(200), At("high", high))));
            if (!folds) opens = false;
            Rectangle part = all ? new Rectangle(0, 0, Px(Wide), Tall) : Middle;
            if (all) Draw();
            else if (signs) Spot(pen);
            if (all || signs) Join(part);
            if (folds) Scaled(At("open"));
            else if (all || folded) Put(leaf, 255);
            else if (signs) { part.Offset(Px(Around), Px(Above)); sheet.Change(leaf, part); }
            folded = folds;
            if (folds || inner || went) timer.Interval = 15;
            else if (signs || now < tried || now < listens) timer.Interval = sign.Fast ? 15 : 30;
            else timer.Stop();
        }
        bool dirty, went, folded;       // something is another one now; something moved, or it was on its way out of the bar, in the picture before

        void Put(Leaf one, double fade)
        {
            bool first = !sheet.Shown;
            sheet.Fade = (byte)fade;
            sheet.Put(one, new Point(Left - Px(Around), Top - Px(Above) + (hangs ? 0 : high - Tall)));
            if (first) above();
        }

        /// What the sign shows: a look that is being tried speaks without a sound, a voice that is tried moves it, and otherwise it does what the one
        /// in the bar does. True when it has to be drawn again.
        bool Signs(double now, double passed)
        {
            string mode = stage.Pose.Mode;
            pose.Hear = stage.Pose.Hear;
            pose.Out = stage.Pose.Out;
            double said;
            pose.Voice = Spoken.Now(out said);
            if (pose.Voice != null) { mode = "speaking"; pose.Out = false; }
            else if (mode != "speaking" && now < listens)
            {
                double loud = Meter.Loud();
                if (loud > 0.3) { if (heard == 0) listens = now + 6; heard = now + 0.45; }
                if (now < heard) { mode = "speaking"; pose.Hear = ahead => loud; pose.Out = false; }
                else if (heard > 0 && now > heard + 1) listens = 0;
            }
            if (now < tried && mode != "speaking") { mode = "speaking"; pose.Voice = Mute; pose.Out = false; }
            if (mode != pose.Mode) { pose.Mode = mode; since = now; }
            pose.Steps = stage.Pose.Steps;
            pose.Missed = stage.Pose.Missed;
            pose.Since = now - since;
            pose.Heard = pose.Voice == mute ? pose.Since % 3.4 : said;
            pose.Less = !Stage.Moves;
            return sign.Step(pose, passed) || now < tried;
        }

        static VoiceRows mute;

        /// A sentence that nobody hears: words of a few syllables, each a little different, and a pause at its end.
        static VoiceRows Mute
        {
            get
            {
                if (mute != null) return mute;
                var rows = new float[5][];
                for (int k = 0; k < 5; k++) rows[k] = new float[174];
                double at = 4;
                for (int n = 0; at < 160; n++)
                {
                    double strong = 0.42 + 0.58 * (n * 0.618 % 1), wide = 4 + 3 * (n * 0.382 % 1), dark = n * 0.71 % 1;
                    for (int i = 0; i < 174; i++)
                    {
                        double x = (i - at) / wide, loud = strong * Math.Exp(-x * x * (x < 0 ? 2.2 : 0.9));
                        rows[0][i] = (float)Math.Max(rows[0][i], loud);
                        rows[1][i] = (float)Math.Max(rows[1][i], loud * (0.5 + 0.5 * dark));
                        rows[2][i] = (float)Math.Max(rows[2][i], loud * (0.9 - 0.5 * dark));
                        rows[3][i] = (float)Math.Max(rows[3][i], loud * 0.7 * (1 - dark));
                        rows[4][i] = (float)(0.62 - 0.28 * i / 174 + 0.14 * Math.Sin(i * 0.11));
                    }
                    at += 9 + 5 * (n * 0.45 % 1) + (n % 4 == 3 ? 9 : 0);
                }
                return mute = VoiceRows.Made(rows);
            }
        }

        // What stands where --------------------------------------------------------------------------------------------------------

        int Tall;                                   // how high the panel is in this picture. It is asked for once, or its lower edge would be torn

        /// Everything anew, after something has changed.
        void Fresh(bool jumps = false)
        {
            if (!Stands || closes) return;
            Lay();
            if (jumps) glides.Remove("high");
            To("high", high);
            int wide = Px(Wide), gap = (int)Math.Round(8 * scale * Taste.Size), most = work.Bottom - high;
            bool under = bar.Bottom + gap <= most || work.Bottom - bar.Bottom >= bar.Top - work.Top;
            int x = Math.Max(work.Left, Math.Min(bar.X + bar.Width / 2 - wide / 2, work.Right - wide)),
                y = under ? Math.Min(bar.Bottom + gap, most) : Math.Max(work.Top, bar.Top - gap - high);
            Bounds = new Rectangle(x, y, wide, high);
            using (GraphicsPath path = Tone.Round(0, 0, wide, high, S(Corner))) Region = new Region(path);
            hangs = under;
            dirty = true;
            Wake();
        }

        /// New sheets for this scaling. They are as high as the highest page can be.
        void Paper()
        {
            Drop();
            int wide = Px(Wide), tall = Math.Min(Px(900), Math.Max(work.Height, Px(640)));
            face = new Leaf(new Rectangle(0, 0, wide, tall));
            pen = Graphics.FromHdc(face.Memory);
            leaf = new Leaf(new Rectangle(0, 0, wide + 2 * Px(Around), tall + Px(Above) + Px(Below)));
            grown = new Leaf(leaf.Box);
            glides.Remove("high");                                  // the only one in pixels of the screen
        }

        void Drop()
        {
            if (face == null) return;
            pen.Dispose();
            if (ring != null) ring.Dispose();
            ring = null;
            below = flat = small = null;
            foreach (Leaf one in new[] { face, leaf, grown }) one.Dispose();
            face = null;
        }

        protected override void Dispose(bool all)
        {
            if (all) { timer.Dispose(); tells.Dispose(); Drop(); sheet.Dispose(); }
            base.Dispose(all);
        }

        Part Add(Kind kind, string key, string name, double x, double y, double wide, double tall, Action does = null)
        {
            var part = new Part { Kind = kind, Key = key, Name = name, Does = does ?? delegate { },
                                  Box = Rectangle.Round(new RectangleF(S(x), S(y), S(wide), S(tall))) };
            parts.Add(part);
            return part;
        }

        double Long(string text, double size, bool bold = false) { return Tone.Long(text, Face(size, bold)) / (double)scale; }

        void Lay()
        {
            parts.Clear();
            string[] names = { "look", "voice", "mind" };
            double[] widths = names.Select(n => Long(Word(n), 15, true) + 30).ToArray();
            double x = MidX - (widths.Sum() + 8) / 2;
            for (int i = 0; i < 3; i++)
            {
                int to = i;
                Add(Kind.Tab, "tab" + i, Word(names[i]), x, 14, widths[i], 34, () => Turn(to)).On = i == page;
                if (i == page) { To("tab x", x); To("tab w", widths[i]); }
                x += widths[i] + 4;
                To(names[i], i == page ? 1 : 0, 0.2, false);
            }
            double y = page == 0 ? LayLook() : page == 1 ? LayVoice() : LayMind();
            high = Math.Min(face.Box.Height, Px(y + 18));
            if (parts.All(p => p.Key != focus)) focus = "tab" + page;
        }

        double LayLook()
        {
            double[] now = Taste.Now;
            for (int g = 0; g < 2; g++)
            {
                double h = now[g * 2], s = now[g * 2 + 1], a = (h - 90) / 180 * Math.PI, r = In + 7 + (Out - In - 14) * Sign.Cl((s - .08) / .92);
                int which = g, size = g == 0 ? 26 : 20;
                double x = MidX + Math.Cos(a) * r, y = MidY + Math.Sin(a) * r;
                foreach (var one in new[] { Tuple.Create("gx" + g, x), Tuple.Create("gy" + g, y) })
                    if (settles) To(one.Item1, one.Item2, 0.42); else Jump(one.Item1, one.Item2);
                Part grip = Add(Kind.Grip, "g" + g, Word(g == 0 ? "colour" : "second"), x - size / 2.0, y - size / 2.0, size, size);
                grip.Value = h;
                grip.Most = 359;
                grip.Said = Word("colour is").Replace("{hue}", Math.Round(h).ToString()).Replace("{strength}", Math.Round(s * 100).ToString());
            }
            settles = false;
            double at = MidX - (6 * 30 + 5 * 9) / 2.0;
            for (int i = 0; i < 6; i++, at += 39)
            {
                double[] c = colours[i];
                Part pair = Add(Kind.Pair, "pair" + i, Word(pairs[i]), at, Under, 30, 30, () => { settles = true; Wear(c, 0); });
                pair.On = Enumerable.Range(0, 4).All(k => Math.Abs(c[k] - now[k]) < 0.02);
                pair.Help = Word("pairs");
            }
            double y0 = 340.5;
            foreach (object[] one in looks)
            {
                int which = (int)one[0];
                Part slide = Add(Kind.Slide, "look" + which, Word("to").Replace("{from}", Word((string)one[1])).Replace("{to}", Word((string)one[2])),
                                 Side, y0, Inner, 34);
                slide.From = Word((string)one[1]);
                slide.To = Word((string)one[2]);
                slide.Least = (double)one[3];
                slide.Most = (double)one[4];
                slide.Step = (slide.Most - slide.Least) / (int)one[5];
                slide.Value = now[which];
                slide.Said = Math.Round((slide.Value - slide.Least) / (slide.Most - slide.Least) * 100) + " %";
                slide.Moves = v => Wear(new[] { v }, which);
                y0 += 34;
            }
            return y0;
        }
        bool settles;                               // the grips glide to their new places

        double LayVoice()
        {
            Tongue now = tongues == null || tongues.Count == 0 ? null : tongues[tongue];
            double y = Under;
            if (now == null || now.Voices.Count == 0) y = LayText("", now == null ? Word("asked") : none, y);
            else
            {
                int n = now.Voices.Count;
                double size = Math.Min(34, 2 * Math.PI * 97 / n - 4);
                for (int i = 0; i < n; i++)
                {
                    Choice one = now.Voices[i];
                    double a = (i / (double)n - .25) * 2 * Math.PI;
                    Part part = Add(Kind.Voice, "voice " + one.Id, one.Name, MidX + Math.Cos(a) * 97 - size / 2, MidY + Math.Sin(a) * 97 - size / 2,
                        size, size,
                                    () => Hear(now, one));
                    part.Text = one.Sign;
                    part.On = one.On;
                }
                Choice seen = now.Voices.Find(v => "voice " + v.Id == Pointed) ?? now.Voices.Find(v => v.On) ?? now.Voices[0];
                y = LayText(seen.Name, Word("press"), y);
            }
            if (tongues != null && tongues.Count > 1)
                y = LayRow("lang", Word("language"), tongues.Select(t => t.Name).ToList(), tongue, true, y, i => { tongue = i; Fresh(); });
            foreach (Number one in numbers)
            {
                Number it = one;
                Part slide = Add(Kind.Slide, "number " + it.Id, it.Name, Side, y, Inner, 34);
                slide.From = it.From; slide.To = it.To;
                slide.Least = it.Least; slide.Most = it.Most; slide.Step = it.Step; slide.Value = it.Value;
                slide.Said = (it.Least < 0 && it.Value > 0 ? "+" : "") + it.Value.ToString(CultureInfo.InvariantCulture)
                    + (it.Unit == "" ? "" : " " + it.Unit);
                slide.Moves = v =>
                {
                    it.Value = v;
                    later = () => { Call.Say("model", it.Id + " " + it.Value.ToString(CultureInfo.InvariantCulture)); Tried(); };
                    Later();
                    Fresh();
                };
                y += 34;
            }
            y = LayFlips(flips, y);
            if (more != null)
            {
                double wide = Math.Min(Inner, Long(more.Name, 14) + 28);
                Choice it = more;
                Add(Kind.More, "more", more.Name, MidX - wide / 2, y + 6, wide, 34, () => { Call.Say("model", it.Id); Leaves(); });
                y += 48;
            }
            return y;
        }

        double LayMind()
        {
            if (places == null || places.Count == 0) return LayFlips(always, LayText("", Word("asked"), Under));
            Place now = places[place];
            Choice seen = now.Models.Find(m => "model " + m.Id == Pointed) ?? now.Models.Find(m => m.On);
            double y = seen == null ? LayText(now.Title, now.Text, Under) : LayText(seen.Full, seen.Text, Under);
            double[] used = seen == null || seen.Ring.Length < 2 ? new double[2] : seen.Ring;
            To("p5", used[0], Fills, false);
            To("pw", used[1], Fills, false);
            if (places.Count > 1)
                y = LayRow("place", Word("where"), places.Select(p => p.Name).ToList(), place, false, y + 4, i => { place = i; first = 0; Fresh(); });
            List<Switch> below = now.Flips.Concat(always).ToList();
            y = LayModels(now, y, below.Sum(f => High(f)) + 22);
            return LayFlips(below, y);
        }

        /// The models, as many in a row as there is room for. When there are very many some rows stay hidden, and the wheel and the arrows bring
        /// them. `rest`: how high what comes below them is.
        double LayModels(Place now, double y, double rest)
        {
            rows = 0;
            if (now.Models.Count == 0) return y;
            var lines = new List<List<Choice>> { new List<Choice>() };
            Func<Choice, double> wide = m => Math.Min(Inner - 8, Long(m.Name, 14, true) + 26);
            double sum = 0;
            foreach (Choice one in now.Models)
            {
                if (lines.Last().Count > 0 && sum + wide(one) + 6 > Inner - 8) { lines.Add(new List<Choice>()); sum = 0; }
                sum += wide(one) + (lines.Last().Count > 0 ? 6 : 0);
                lines.Last().Add(one);
            }
            rows = lines.Count;
            double room = Math.Max(work.Bottom - bar.Bottom, bar.Top - work.Top) / scale - 8 * Taste.Size - y - rest;
            shownRows = Math.Min(rows, Math.Max(1, Math.Min(5, (int)(room / 40))));
            first = Math.Max(0, Math.Min(first, rows - shownRows));
            foreach (List<Choice> line in lines.Skip(first).Take(shownRows))
            {
                double x = MidX - (line.Sum(wide) + 6 * (line.Count - 1)) / 2;
                foreach (Choice one in line)
                {
                    Choice it = one;
                    Part part = Add(Kind.Model, "model " + it.Id, it.Full, x, y, wide(it), 34, () => Think(it));
                    part.Text = it.Name;
                    part.Help = it.Text.Replace("\n", " ");
                    part.On = it.On;
                    x += wide(it) + 6;
                }
                y += 40;
            }
            return y + 4;
        }
        int rows, shownRows;

        double LayText(string title, string text, double y)
        {
            Part part = Add(Kind.Text, "text", title + (title == "" || text == "" ? "" : ". ") + text.Replace("\n", " "), Side, y, Inner, 0);
            part.From = title;
            part.Text = text;
            double tall = (title == "" ? 0 : 21.6) + text.Split('\n').Sum(l => Lines(l, 13.5, Inner)) * 18.2;
            part.Box.Height = Px(tall);
            return y + Math.Max(44, tall) + 6;
        }

        int Lines(string text, double size, double wide) { Font f = Face(size);
            return Math.Max(1, (int)Math.Round(Tone.Tall(text, f, Px(wide)) / (double)Tone.Row(f))); }

        /// A few that stand in one row, of which one is on. They are only looked at, so an arrow key is enough.
        double LayRow(string key, string name, List<string> all, int on, bool even, double y, Action<int> does)
        {
            double[] wide = all.Select(t => even ? 0 : Long(t, 14, true) + 16).ToArray();
            double rest = (Inner - 6 - wide.Sum()) / all.Count, x = Side + 3;
            for (int i = 0; i < all.Count; i++)
            {
                int to = i;
                Part one = Add(Kind.Choice, key + i, all[i], x, y + 7, wide[i] + rest, 33, () => does(to));
                one.On = i == on;
                one.Help = name;
                if (i == on) { To(key + " x", x); To(key + " w", wide[i] + rest); }
                x += wide[i] + rest;
            }
            rowAt = y + 4;
            return y + 4 + 39 + 12;
        }
        double rowAt;

        double High(Switch one)
        {
            return 16 + Math.Max(25, Lines(one.Name, 15, Inner - 56) * 21 + (one.Text == "" ? 0 : Lines(one.Text, 13, Inner - 56)) * 17.6);
        }

        double LayFlips(List<Switch> all, double y)
        {
            foreach (Switch one in all)
            {
                Switch it = one;
                double tall = High(it);
                Part part = Add(Kind.Flip, "flip " + it.Id, it.Name, Side, y, Inner, tall, () =>
                {
                    it.On = !it.On;
                    Call.Say("model", it.Id);
                    Fresh();
                });
                part.Text = part.Help = it.Text;
                part.On = it.On;
                To("flip " + it.Id, it.On ? 1 : 0, 0.22);
                y += tall;
            }
            return y;
        }

        /// The one under the mouse, or the one that has the keyboard: it is told about before it is chosen.
        string Pointed { get { return over != "" ? over : keys ? focus : ""; } }

        // What is done -------------------------------------------------------------------------------------------------------------

        void Turn(int to)
        {
            if (to == page) return;
            Settle();
            page = to;
            over = "";
            first = 0;
            Go("come", 0, 1, Comes, false);
            Fresh();
            int nth = 0;
            foreach (Part one in parts.Where(p => p.Kind == Kind.Voice)) { Go(one.Key, 0, 1, Glides, true); glides[one.Key].Began += 0.018 * nth++; }
            AccessibilityNotifyClients(AccessibleEvents.Reorder, -1);
        }

        /// Another number of the taste, from this one on. It is seen at once, and told when its owner lets go.
        void Wear(double[] some, int from)
        {
            double[] all = Taste.Now;
            some.CopyTo(all, from);
            Taste.Is(all);
            wore = true;
            if (from < 6) tried = Now + Tries;                       // how soft or large it is can be seen while it rests
            wears = true;
            Later();
            Fresh();
        }

        void Later() { tells.Stop(); if (held == "") tells.Start(); }

        /// What has changed is told, once.
        void Settle()
        {
            tells.Stop();
            Action told = later;
            later = null;
            if (told != null) told();
            if (!wore) return;
            wore = false;
            Call.Say("taste", string.Join(" ", Taste.Now.Select(v => Math.Round(v, 3).ToString(CultureInfo.InvariantCulture))));
        }

        /// The main colour takes the second one along, so that a pair stays a pair. The second one can be moved alone.
        void Colour(int which, double hue, double strength)
        {
            double[] now = Taste.Now;
            hue = (hue % 360 + 360) % 360;
            strength = Math.Max(.08, Math.Min(1, strength));
            if (which == 1) Wear(new[] { hue, strength }, 2);
            else Wear(new[] { hue, strength, now[2] + hue - now[0], now[3] }, 0);
        }

        void Hear(Tongue now, Choice one)
        {
            foreach (Choice other in now.Voices) other.On = other == one;
            Call.Say(one.What, one.Id);
            Tried();
            Fresh();
        }

        /// A sentence comes soon, in the voice that was chosen, and the sign moves with it.
        void Tried() { listens = Now + Listens; heard = 0; tried = 0; Wake(); }

        /// It may take a while until it thinks, or it does not start. Then the panel is told anew what is on; see Phone.Told.
        void Think(Choice one)
        {
            if (one.On) return;
            foreach (Choice other in places.SelectMany(p => p.Models)) other.On = other == one;
            Asks = true;
            Call.Say("model", one.Id);
            Fresh();
        }
        public bool Asks;

        // The mouse ----------------------------------------------------------------------------------------------------------------

        Part Touched(Point at)
        {
            // What stands inside the ring's square lies over the ring, and the smaller grip over the larger one.
            return parts.LastOrDefault(p => p.Kind != Kind.Text && Rectangle.Inflate(p.Box, p.Kind == Kind.Grip ? Px(3) : 0,
                p.Kind == Kind.Grip ? Px(3) : 0).Contains(at));
        }

        /// How far this place is from the middle of the ring, and which hue and strength it has there.
        double Hue(Point at, out double hue, out double strength)
        {
            double x = at.X / scale - MidX, y = at.Y / scale - MidY, r = Math.Sqrt(x * x + y * y);
            hue = Math.Atan2(y, x) / Math.PI * 180 + 90;
            strength = .08 + .92 * (r - In - 7) / (Out - In - 14);
            return r;
        }

        protected override void OnMouseDown(MouseEventArgs e)
        {
            base.OnMouseDown(e);
            if (e.Button != MouseButtons.Left) return;
            keys = false;
            Part part = Touched(e.Location);
            double hue, strength, r = Hue(e.Location, out hue, out strength);
            if (page == 0 && r > In - 12 && r < Out + 10)
            {
                focus = held = part != null && part.Kind == Kind.Grip ? part.Key : "g0";
                Follow(e.Location);
                return;
            }
            if (part == null) return;
            focus = part.Key;
            held = part.Kind == Kind.Slide ? part.Key : "";
            if (held != "") Follow(e.Location);
            else part.Does();
            Tells(focus, AccessibleEvents.Focus);
        }

        void Follow(Point at)
        {
            Part part = parts.Find(p => p.Key == held);
            if (part == null) return;
            double hue, strength;
            if (part.Kind == Kind.Grip) { Hue(at, out hue, out strength); Colour(held == "g0" ? 0 : 1, hue, strength); return; }
            RectangleF way = Track(part);
            Slide(part, part.Least + (part.Most - part.Least) * Sign.Cl((at.X - way.X - S(10)) / (way.Width - S(20))));
        }

        void Slide(Part part, double to)
        {
            to = part.Least + Math.Round((to - part.Least) / part.Step) * part.Step;
            to = Math.Round(Math.Max(part.Least, Math.Min(part.Most, to)), 6);
            if (to == part.Value) return;
            string key = part.Key;
            part.Moves(to);
            Tells(key, AccessibleEvents.ValueChange);
        }

        protected override void OnMouseMove(MouseEventArgs e)
        {
            base.OnMouseMove(e);
            if (held != "") { Follow(e.Location); return; }
            Part part = Touched(e.Location);
            double hue, strength, r = Hue(e.Location, out hue, out strength);
            string now = part == null ? "" : part.Key;
            Cursor = part != null || page == 0 && r > In - 4 && r < Out + 4 ? Cursors.Hand : Cursors.Default;
            if (now == over) return;
            over = now;
            Fresh();
        }

        protected override void OnMouseUp(MouseEventArgs e) { base.OnMouseUp(e); if (held != "") { held = ""; Settle(); } }
        protected override void OnMouseCaptureChanged(EventArgs e) { base.OnMouseCaptureChanged(e);
            if (held != "" && !Capture) { held = ""; Settle(); } }
        protected override void OnMouseLeave(EventArgs e) { base.OnMouseLeave(e); if (over != "") { over = ""; Fresh(); } }

        protected override void OnMouseWheel(MouseEventArgs e)
        {
            Part part = Touched(PointToClient(MousePosition));
            int way = Math.Sign(e.Delta);
            if (part != null && part.Kind == Kind.Slide) Slide(part, part.Value + way * part.Step);
            else if (page == 2 && rows > shownRows) { first -= way; Fresh(); }
        }

        // The keyboard -------------------------------------------------------------------------------------------------------------

        /// Tab goes from one group to the next, and the arrows go about in a group.
        static string Group(Part part) { return part.Kind == Kind.Grip || part.Kind == Kind.Slide || part.Kind == Kind.Flip ? part.Key
            : part.Kind.ToString(); }

        protected override bool ProcessCmdKey(ref Message m, Keys key)
        {
            Part now = parts.Find(p => p.Key == focus) ?? parts[0];
            Keys bare = key & Keys.KeyCode;
            bool back = (key & Keys.Shift) != 0, fresh = !keys;
            if (bare == Keys.Escape) { Leaves(); return true; }
            if (bare == Keys.ShiftKey || bare == Keys.ControlKey || bare == Keys.Menu) return base.ProcessCmdKey(ref m, key);
            int way = bare == Keys.Right || bare == Keys.Down ? 1 : bare == Keys.Left || bare == Keys.Up ? -1 : 0;
            if (bare == Keys.Tab) { keys = true; Next(now, back ? -1 : 1, fresh); return true; }
            bool does = bare == Keys.Enter || bare == Keys.Space;
            if (way == 0 && !does && bare != Keys.Home && bare != Keys.End && bare != Keys.PageUp
                && bare != Keys.PageDown) return base.ProcessCmdKey(ref m, key);
            keys = true;
            if (does) { now.Does(); if (now.Kind == Kind.Flip) Tells(focus, AccessibleEvents.StateChange); Fresh(); return true; }
            if (now.Kind == Kind.Grip)
            {
                double[] c = Taste.Now;
                int g = now.Key == "g0" ? 0 : 1;
                double turn = bare == Keys.Right ? 4 : bare == Keys.Left ? -4 : bare == Keys.PageUp ? 30 : bare == Keys.PageDown ? -30 : 0,
                    more = bare == Keys.Up ? .05 : bare == Keys.Down ? -.05 : 0;
                if (turn != 0 || more != 0) Colour(g, c[g * 2] + turn, c[g * 2 + 1] + more);
                Tells(focus, AccessibleEvents.ValueChange);
                return true;
            }
            if (now.Kind == Kind.Slide)
            {
                double far = Math.Max(now.Step, (now.Most - now.Least) / 5);
                Slide(now, bare == Keys.Home ? now.Least : bare == Keys.End ? now.Most : bare == Keys.PageUp ? now.Value + far : bare == Keys.PageDown
                    ? now.Value - far : now.Value + (bare == Keys.Up || bare == Keys.Right ? 1 : -1) * now.Step);
                Fresh();
                return true;
            }
            List<Part> same = parts.Where(p => Group(p) == Group(now)).ToList();
            int at = same.IndexOf(now), to = bare == Keys.Home ? 0 : bare == Keys.End ? same.Count - 1 : at + way;
            if (now.Kind == Kind.Model && rows > shownRows && (to < 0 || to >= same.Count))
            {
                int before = first;
                first += Math.Sign(to < 0 ? -1 : 1);
                Lay();
                if (first != before) { to = to < 0 ? 0 : parts.Count(p => p.Kind == Kind.Model) - 1;
                    same = parts.Where(p => p.Kind == Kind.Model).ToList(); }
            }
            Part next = same[(to + same.Count) % same.Count];
            focus = next.Key;
            if (next.Kind == Kind.Tab || next.Kind == Kind.Choice) next.Does();
            else Fresh();
            Tells(focus, AccessibleEvents.Focus);
            return true;
        }

        /// To the next group, and there to what is on. The first key only shows where the keyboard is.
        void Next(Part now, int way, bool stays)
        {
            List<string> groups = parts.Where(p => p.Kind != Kind.Text).Select(Group).Distinct().ToList();
            int at = groups.IndexOf(Group(now));
            string to = groups[(at + (stays && at == 0 && way > 0 ? 0 : way) + groups.Count) % groups.Count];
            List<Part> there = parts.Where(p => p.Kind != Kind.Text && Group(p) == to).ToList();
            focus = (there.Find(p => p.On) ?? there[0]).Key;
            Fresh();
            Tells(focus, AccessibleEvents.Focus);
        }

        // How it looks -------------------------------------------------------------------------------------------------------------

        static Color Faint(Color c, double part) { return Color.FromArgb((int)(255 * Sign.Cl(part)), c); }
        static Color Ink { get { return Tone.Ink; } }

        RectangleF Track(Part part)
        {
            double side = Math.Max(52, parts.Where(p => p.Kind == Kind.Slide).Max(p => Math.Max(Long(p.From, 14), Long(p.To, 14))) + 2);
            return new RectangleF(part.Box.X + S(side + 10), part.Box.Y, part.Box.Width - 2 * S(side + 10), part.Box.Height);
        }

        void Write(Graphics g, string text, double size, bool bold, Color ink, RectangleF box, TextFormatFlags how)
        {
            TextRenderer.DrawText(g, text, Face(size, bold), Rectangle.Round(box), ink, how);
        }

        static void Fill(Graphics g, RectangleF box, float round, Color colour, Color? edge = null, float thick = 1)
        {
            using (GraphicsPath path = Tone.Round(box.X, box.Y, box.Width, box.Height, round))
            {
                using (var brush = new SolidBrush(colour)) g.FillPath(brush, path);
                if (edge != null) using (var line = new Pen(edge.Value, thick)) g.DrawPath(line, path);
            }
        }

        /// A soft shadow below something small, as many pixels wide.
        void Shade(Graphics g, RectangleF box, float round, double dark, double wide, double down)
        {
            if (Tone.Strong) return;
            for (int i = 3; i > 0; i--)
            {
                float more = S(wide) * i / 3;
                Fill(g, new RectangleF(box.X - more, box.Y - more + S(down), box.Width + 2 * more, box.Height + 2 * more), round + more,
                    Faint(Color.Black, dark / 5));
            }
        }

        void Draw()
        {
            Graphics g = pen;
            bool strong = Tone.Strong;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.PixelOffsetMode = PixelOffsetMode.HighQuality;
            using (var white = new SolidBrush(Tone.Back)) g.FillRectangle(white, 0, 0, Px(Wide), Tall + 1);
            Fill(g, new RectangleF(S(At("tab x")), S(14), S(At("tab w")), S(34)), S(17), strong ? Tone.Fill : Ground);
            foreach (Part p in parts.Where(p => p.Kind == Kind.Tab))
                Write(g, p.Name, 15, p.On, p.On ? strong ? Tone.OnFill : Ink : over == p.Key ? Ink : Tone.Soft, p.Box, Tone.Middle);
            Circle(g);
            Spot(g);
            foreach (Part p in parts) Draw(g, p);
            double come = At("come", 1);
            if (come < 1)                                   // the words below the ring come up a little, and out of the white
            {
                int from = Px(Under) - 1, up = Px(8 * (1 - come));
                g.Flush(FlushIntention.Sync);
                Win.BitBlt(face.Memory, 0, from + up, Px(Wide), Tall - from - up, face.Memory, 0, from, 0x00CC0020);
                using (var white = new SolidBrush(Tone.Back)) g.FillRectangle(white, 0, from, Px(Wide), up);
                using (var veil = new SolidBrush(Faint(Tone.Back, 1 - come))) g.FillRectangle(veil, 0, from, Px(Wide), Tall);
            }
            Part here = keys ? parts.Find(p => p.Key == focus) : null;
            if (here != null)
            {
                RectangleF box = RectangleF.Inflate(here.Box, S(3), S(3));
                if (here.Kind == Kind.Flip) box = RectangleF.Inflate(here.Box, S(8), S(0));
                if (here.Kind == Kind.Slide) box = RectangleF.Inflate(here.Box, S(6), -S(2));
                using (GraphicsPath path = Tone.Round(box.X, box.Y, box.Width, box.Height,
                    here.Kind == Kind.Flip || here.Kind == Kind.Slide ? S(12) : 999))
                using (var line = new Pen(strong ? Ink : Tone.Leaf, S(2))) g.DrawPath(line, path);
            }
            if (strong)
                using (GraphicsPath path = Tone.Round(S(1), S(1), Px(Wide) - S(2), Tall - S(2), S(Corner) - S(1)))
                using (var line = new Pen(Tone.Edge, S(2))) g.DrawPath(line, path);
            g.Flush(FlushIntention.Sync);
        }

        /// The ring of the page, and while it changes the one of the page before.
        void Circle(Graphics g)
        {
            double look = At("look"), mind = At("mind");
            var middle = new PointF(S(MidX), S(MidY));
            if (look > 0.01)
            {
                if (ring == null) ring = Wheel(Px(Dial));
                g.DrawImage(ring, new Rectangle((int)Math.Round(middle.X - ring.Width / 2f), (int)Math.Round(middle.Y - ring.Height / 2f),
                    ring.Width, ring.Height));
                if (look < 1) using (var veil = new SolidBrush(Faint(Tone.Back, 1 - look)))
                    g.FillEllipse(veil, middle.X - S(Out + 2), middle.Y - S(Out + 2), 2 * S(Out + 2), 2 * S(Out + 2));
            }
            if (mind > 0.01)
                foreach (int r in new[] { 104, 89 })
                {
                    double part = At(r == 104 ? "p5" : "pw") * mind;
                    var box = new RectangleF(middle.X - S(r), middle.Y - S(r), 2 * S(r), 2 * S(r));
                    using (var line = new Pen(Faint(Tone.Strong ? Tone.Edge : Color.FromArgb(0xef, 0xee, 0xe3), mind),
                        Tone.Strong ? S(1) : S(9))) g.DrawEllipse(line, box);
                    if (part < 0.5) continue;
                    Color colour = Tone.Strong ? r == 104 ? Tone.Fill : Ink : r == 104 ? Taste.Main : Taste.On();
                    using (var line = new Pen(Faint(colour, mind), S(9)) { StartCap = LineCap.Round, EndCap = LineCap.Round })
                        g.DrawArc(line, box, -90, (float)(3.6 * Math.Min(99.99, part)));
                }
        }

        Rectangle Middle { get { return Rectangle.Round(new RectangleF(S(MidX - 77), S(MidY - 77), S(154), S(154))); } }

        /// The sign in the middle, on a clean ground.
        void Spot(Graphics g)
        {
            using (var white = new SolidBrush(Tone.Back)) g.FillEllipse(white, S(MidX - 76.5), S(MidY - 76.5), S(153), S(153));
            sign.Draw(g, S(MidX), S(MidY), S(36), pose, true);
            g.Flush(FlushIntention.Sync);
        }

        void Draw(Graphics g, Part p)
        {
            bool strong = Tone.Strong, lit = over == p.Key || held == p.Key;
            RectangleF b = p.Box;
            Color main = strong ? Tone.Fill : Taste.Main, on = strong ? Tone.OnFill : Taste.On(Taste.Main, Ink);
            if (p.Kind == Kind.Grip)
            {
                int k = p.Key == "g0" ? 0 : 1;
                float size = S(k == 0 ? 26 : 20) * (held == p.Key ? 1.12f : 1), x = S(At("gx" + k)), y = S(At("gy" + k));
                var box = new RectangleF(x - size / 2, y - size / 2, size, size);
                Shade(g, box, size / 2, .3, 5, 1);
                Fill(g, box, size / 2, strong ? Ink : Color.White);
                Fill(g, RectangleF.Inflate(box, -S(3), -S(3)), size / 2, k == 0 ? Taste.Main : Taste.Touch);
            }
            else if (p.Kind == Kind.Pair)
            {
                double[] c = colours[int.Parse(p.Key.Substring(4))];
                if (lit) b = RectangleF.Inflate(b, S(1.8), S(1.8));
                if (p.On) using (var line = new Pen(strong ? Ink : Taste.Main, S(1.5))) g.DrawEllipse(line, RectangleF.Inflate(b, S(3.2), S(3.2)));
                using (var half = new SolidBrush(Taste.Of(c[0], c[1], .82 + .135 * c[1]))) g.FillPie(half, b.X, b.Y, b.Width, b.Height, 135, 180);
                using (var half = new SolidBrush(Taste.Of(c[2], c[3], .545 + .075 * c[3]))) g.FillPie(half, b.X, b.Y, b.Width, b.Height, -45, 180);
            }
            else if (p.Kind == Kind.Slide)
            {
                RectangleF way = Track(p);
                Color ink = strong || lit ? Ink : Tone.Soft;
                Write(g, p.From, 14, false, ink, new RectangleF(b.X, b.Y, way.X - b.X, b.Height), Tone.Plain | TextFormatFlags.VerticalCenter);
                Write(g, p.To, 14, false, ink, new RectangleF(way.Right, b.Y, b.Right - way.Right, b.Height),
                    Tone.Plain | TextFormatFlags.VerticalCenter | TextFormatFlags.Right);
                float y = b.Y + b.Height / 2, part = (float)((p.Value - p.Least) / Math.Max(1e-9, p.Most - p.Least)),
                    at = way.X + S(10) + part * (way.Width - S(20));
                Fill(g, new RectangleF(way.X, y - S(2.5), way.Width, S(5)), S(2.5), strong ? Tone.Back : Way, strong ? Tone.Edge : (Color?)null,
                    S(1));
                if (at - way.X > 1)
                    using (GraphicsPath path = Tone.Round(way.X, y - S(2.5), at - way.X, S(5), S(2.5)))
                    using (Brush brush = strong ? (Brush)new SolidBrush(Tone.Fill)
                        : new LinearGradientBrush(new RectangleF(way.X - 1, y - S(3), at - way.X + 2, S(6)), Taste.Main, Taste.On(),
                            0f)) g.FillPath(brush, path);
                var knob = new RectangleF(at - S(10), y - S(10), S(20), S(20));
                Shade(g, knob, S(10), .25, 3, 1);
                Fill(g, knob, S(10), strong ? Tone.Back : Color.White, strong ? Ink : Color.FromArgb(14, 0, 0, 0), S(strong ? 2 : 1));
            }
            else if (p.Kind == Kind.Voice)
            {
                double come = At(p.Key, 1);                             // out of the sign, to their places
                if (come < 0.03) return;
                float x = S(MidX) + (b.X + b.Width / 2 - S(MidX)) * (float)(.3 + .7 * come),
                    y = S(MidY) + (b.Y + b.Height / 2 - S(MidY)) * (float)(.3 + .7 * come),
                    size = b.Width * (float)(.3 + .7 * come);
                b = new RectangleF(x - size / 2, y - size / 2, size, size);
                if (p.On) Shade(g, b, size / 2, .12, 5, 2);
                Fill(g, b, size / 2, p.On ? main : strong ? Tone.Back : lit ? Lit : Ground, strong ? Ink : (Color?)null, S(1));
                if (come > 0.5) Write(g, p.Text, 12.5, true, p.On ? on : lit || strong ? Ink : Tone.Soft, b, Tone.Middle);
            }
            else if (p.Kind == Kind.Choice)
            {
                if (p.Key.EndsWith("0"))                                // the ground of all of them, and the light behind the one that is on
                {
                    Fill(g, new RectangleF(S(Side), S(rowAt), S(Inner), S(39)), S(19.5), strong ? Tone.Back : Ground, strong ? Ink : (Color?)null,
                        S(1));
                    string key = p.Key.Substring(0, p.Key.Length - 1);
                    var thumb = new RectangleF(S(At(key + " x")), S(rowAt + 3), S(At(key + " w")), S(33));
                    Shade(g, thumb, S(16.5), .12, 3, 1);
                    Fill(g, thumb, S(16.5), strong ? Tone.Fill : Color.White);
                }
                Color ink = p.On ? strong ? Tone.OnFill : Ink : lit || strong ? Ink : Tone.Soft;
                Write(g, Tone.Fit(p.Name, Face(14, p.On), (int)b.Width - 4), 14, p.On, ink, b, Tone.Middle);
            }
            else if (p.Kind == Kind.Model || p.Kind == Kind.More)
            {
                b.Inflate(-.5f, -.5f);
                Fill(g, b, S(17), p.On ? main : lit && !strong ? Ground : Tone.Back, p.On && !strong ? (Color?)null : strong ? Ink : Line, S(1));
                string text = p.Kind == Kind.More ? p.Name : p.Text;
                Write(g, Tone.Fit(text, Face(14, p.On), (int)(b.Width - S(16))), 14, p.On,
                    p.On ? on : lit || strong || p.Kind == Kind.More ? Ink : Tone.Soft, b, Tone.Middle);
            }
            else if (p.Kind == Kind.Flip)
            {
                int lines = p.Text == "" ? 0 : Lines(p.Text, 13, Inner - 56);
                float y = b.Y + S(8), wide = S(Inner - 56), tall = b.Height - S(16) - S(lines * 17.6);
                TextFormatFlags how = Tone.Plain | TextFormatFlags.WordBreak | TextFormatFlags.TextBoxControl;
                float name = Tone.Tall(p.Name, Face(15), (int)wide);
                Write(g, p.Name, 15, false, Ink, new RectangleF(b.X, y + Math.Max(0, (tall - name) / 2), wide, name + 2), how);
                if (lines > 0) Write(g, p.Text, 13, false, Tone.Soft, new RectangleF(b.X, y + tall, wide, S(lines * 17.6) + 4), how);
                double k = At("flip " + p.Key.Substring(5));
                var box = new RectangleF(b.Right - S(42), b.Y + (b.Height - S(25)) / 2, S(42), S(25));
                Color ground = strong ? k > .5 ? Tone.Fill : Tone.Back : Tone.Mix(Off, Taste.On(), Sign.Cl(k));
                Fill(g, box, S(12.5), ground, strong ? Ink : (Color?)null, S(1.4));
                var knob = new RectangleF(box.X + S(3 + 17 * k), box.Y + S(3), S(19), S(19));
                Shade(g, knob, S(9.5), .2, 2, 1);
                Fill(g, knob, S(9.5), strong ? k > .5 ? Tone.OnFill : Ink : Color.White);
            }
            else if (p.Kind == Kind.Text)
            {
                double y = Under;
                if (p.From != "") { Write(g, Tone.Fit(p.From, Face(16, true), Px(Inner)), 16, true, Ink, new RectangleF(b.X, S(y), b.Width, S(22)),
                    Tone.Middle); y += 21.6; }
                foreach (string line in p.Text.Split('\n'))
                {
                    int lines = Lines(line, 13.5, Inner);
                    Write(g, line, 13.5, false, Tone.Soft, new RectangleF(b.X, S(y), b.Width, S(lines * 18.2) + 3),
                        Tone.Wrapped | TextFormatFlags.HorizontalCenter);
                    y += lines * 18.2;
                }
            }
            if (p.Kind != Kind.Model || rows <= shownRows || parts.First(o => o.Kind == Kind.Model) != p) return;
            float all = S(shownRows * 40 - 6), one = all * shownRows / rows, from = p.Box.Y + all * first / rows;       // there are more of them
            Fill(g, new RectangleF(S(Wide - Side + 4), p.Box.Y, S(4), all), S(2), strong ? Tone.Track : Way);
            Fill(g, new RectangleF(S(Wide - Side + 4), from, S(4), one), S(2), strong ? Tone.Fill : Tone.Soft);
        }

        /// All hues around, and the strong ones outside.
        static Bitmap Wheel(int size)
        {
            float k = size / (float)Dial;
            var all = new int[size * size];
            for (int j = 0, o = 0; j < size; j++) for (int i = 0; i < size; i++, o++)
            {
                double x = (i + .5) / k - Dial / 2.0, y = (j + .5) / k - Dial / 2.0, r = Math.Sqrt(x * x + y * y),
                    a = Sign.Cl((Out - r) * k + .5) * Sign.Cl((r - In) * k + .5);
                if (a <= 0) continue;
                double s = .08 + .92 * Sign.Cl((r - In - 7) / (Out - In - 14)), dark = (1 - .1 * Math.Exp(-(r - In) / 3.2) - .07
                    * Math.Exp(-(Out - r) / 2.4)) * a;
                Color c = Taste.Of((Math.Atan2(y, x) / Math.PI * 180 + 450) % 360, s, .82 + .135 * s);
                all[o] = (int)(255 * a) << 24 | (int)(c.R * dark) << 16 | (int)(c.G * dark) << 8 | (int)(c.B * dark);
            }
            var made = new Bitmap(size, size, PixelFormat.Format32bppPArgb);
            BitmapData to = made.LockBits(new Rectangle(0, 0, size, size), ImageLockMode.WriteOnly, PixelFormat.Format32bppPArgb);
            Marshal.Copy(all, 0, to.Scan0, all.Length);
            made.UnlockBits(to);
            return made;
        }

        // The sheet that is seen ---------------------------------------------------------------------------------------------------

        /// One soft shadow, as from a lamp high above, for a panel of this height; and the thin edge.
        void Darken(int tall)
        {
            if (below != null && belowHigh == tall) return;
            int w = leaf.Box.Width, h = leaf.Box.Height, left = Px(Around), top = Px(Above), wide = Px(Wide);
            belowHigh = tall;
            if (below == null) { below = new int[w * h]; across = Falls(w, left, left + wide, S(37.5)); }
            float[] down = Falls(h, top + S(22), top + S(22) + tall, S(37.5));
            bool strong = Tone.Strong;
            var shades = new int[256];
            for (int a = 0; a < 256; a++) shades[a] = a << 24 | 47 * a / 255 << 16 | 59 * a / 255 << 8 | 32 * a / 255;
            for (int j = 0, o = 0; j < h; j++, o += w)
            {
                float line = strong ? 0 : (float)(.2 * 255 * down[j]);
                for (int i = 0; i < w; i++) below[o + i] = shades[(int)(line * across[i])];
                if (j < top - 2 || j > top + tall + 2) continue;
                bool bent = j < top + S(Corner) + 2 || j > top + tall - S(Corner) - 2;
                for (int i = -2; i <= wide + 2; i++)
                {
                    if (!bent && i == 4) { Array.Clear(below, o + left + i, wide - 8); i = wide - 4; }
                    double d = Far(i, j - top, wide, tall), a = below[o + left + i] >> 24 & 255;
                    if (!strong && d < 1.5) a = Math.Max(a, 13) + 10 * Sign.Cl(1.5 - d);
                    below[o + left + i] = d < -1.5 ? 0 : shades[(int)a];
                }
            }
        }
        float[] across;

        static float[] Falls(int count, double from, double to, double soft)
        {
            Func<double, double> part = x => 1 / (1 + Math.Exp(-2.0 * x / soft));
            return Enumerable.Range(0, count).Select(i => (float)(part(i + .5 - from) - part(i + .5 - to))).ToArray();
        }

        /// How far a pixel is from the edge of the panel; less than 0 inside.
        double Far(int i, int j, int wide, int tall)
        {
            double r = S(Corner), x = Math.Abs(i + .5 - wide / 2.0) - wide / 2.0 + r, y = Math.Abs(j + .5 - tall / 2.0) - tall / 2.0 + r;
            return (x > 0 && y > 0 ? Math.Sqrt(x * x + y * y) : Math.Max(x, y)) - r;
        }

        int[] row = new int[0];

        /// Puts this part of the panel onto its shadow.
        void Join(Rectangle part)
        {
            int tall = Tall, wide = Px(Wide), w = leaf.Box.Width, left = Px(Around), top = Px(Above), round = Px(Corner) + 2;
            Win.GdiFlush();
            Darken(tall);
            bool all = part.Height >= tall;
            if (row.Length < w) row = new int[w];
            if (all) { Marshal.Copy(below, 0, leaf.Bits, below.Length); }
            for (int j = part.Top; j < Math.Min(part.Bottom, tall); j++)
            {
                Marshal.Copy(face.Bits + (j * wide + part.Left) * 4, row, 0, part.Width);
                bool rounded = j < round || j >= tall - round;
                for (int i = 0; i < part.Width; i++)
                {
                    int x = part.Left + i;
                    if (!rounded || x > round && x < wide - round) { row[i] |= unchecked((int)0xff000000); continue; }
                    double c = Sign.Cl(.5 - Far(x, j, wide, tall));
                    int own = row[i], under = below[(top + j) * w + left + x];
                    if (c >= 1) { row[i] = own | unchecked((int)0xff000000); continue; }
                    Func<int, int> mix = s => (int)((own >> s & 255) * c + (under >> s & 255) * (1 - c));
                    row[i] = (int)(255 * c + (under >> 24 & 255) * (1 - c)) << 24 | mix(16) << 16 | mix(8) << 8 | mix(0);
                }
                Marshal.Copy(row, 0, leaf.Bits + ((top + j) * w + left + part.Left) * 4, part.Width);
            }
        }

        /// So far open, 0 to 1: it grows out of the middle of the bar, and goes back into it. The picture is made smaller here: GDI+ needs three
        /// times as long for that, and then it would stutter.
        void Scaled(double k)
        {
            int w = leaf.Box.Width, h = leaf.Box.Height, tall = Math.Min(h, Px(Above) + Tall + Px(Below));
            double x = Px(Around) + bar.X + bar.Width / 2.0 - Left, y = Px(Above) + bar.Y + bar.Height / 2.0 - Top - (hangs ? 0 : high - Tall),
                sx = .12 + .88 * k, sy = .08 + .92 * k;
            if (flat == null) { flat = new int[w * h]; small = new int[w * h]; }
            Marshal.Copy(leaf.Bits, flat, 0, w * tall);
            Array.Clear(small, 0, small.Length);
            int step = (int)(65536 / sx), first = Math.Max(0, (int)Math.Ceiling(x - x * sx)), last = Math.Min(w - 1, (int)(x + (w - 2 - x) * sx));
            for (int j = 0; j < h; j++)
            {
                double v = (j - y) / sy + y;
                if (v < 0 || v >= tall - 1) continue;
                int from = (int)v * w, low = (int)((v - (int)v) * 256), at = (int)(((first - x) / sx + x) * 65536);
                for (int i = first, o = j * w + first; i <= last; i++, o++, at += step)
                {
                    int s = from + (at >> 16), right = at >> 8 & 255, a = flat[s], b = flat[s + 1], c = flat[s + w], d = flat[s + w + 1];
                    if ((a | b | c | d) == 0) continue;
                    // Two of the four colours at a time: between left and right, and then between the upper and the lower ones.
                    uint a1 = (uint)a & 0xff00ff, a2 = (uint)a >> 8 & 0xff00ff, c1 = (uint)c & 0xff00ff, c2 = (uint)c >> 8 & 0xff00ff;
                    a1 = a1 * (uint)(256 - right) + ((uint)b & 0xff00ff) * (uint)right >> 8 & 0xff00ff;
                    a2 = a2 * (uint)(256 - right) + ((uint)b >> 8 & 0xff00ff) * (uint)right >> 8 & 0xff00ff;
                    c1 = c1 * (uint)(256 - right) + ((uint)d & 0xff00ff) * (uint)right >> 8 & 0xff00ff;
                    c2 = c2 * (uint)(256 - right) + ((uint)d >> 8 & 0xff00ff) * (uint)right >> 8 & 0xff00ff;
                    a1 = a1 * (uint)(256 - low) + c1 * (uint)low >> 8 & 0xff00ff;
                    a2 = a2 * (uint)(256 - low) + c2 * (uint)low & 0xff00ff00;
                    small[o] = (int)(a1 | a2);
                }
            }
            Win.GdiFlush();
            Marshal.Copy(small, 0, grown.Bits, small.Length);
            double t = Now - glides["open"].Began;
            Put(grown, 255 * (closes ? Sign.Cl(1 - t / .14) : Sign.Cl(t / .12)));
        }
        int[] flat, small;

        // What a screen reader finds -----------------------------------------------------------------------------------------------

        void Tells(string key, AccessibleEvents what)
        {
            int at = parts.FindIndex(p => p.Key == key);
            if (at >= 0) AccessibilityNotifyClients(what, at);
        }

        protected override AccessibleObject CreateAccessibilityInstance() { return new Reads(this); }

        class Reads : ControlAccessibleObject
        {
            readonly Settings its;
            public Reads(Settings its) : base(its) { this.its = its; }
            public override AccessibleRole Role { get { return AccessibleRole.Dialog; } }
            public override string Name { get { return its.Word("title"); } }
            public override int GetChildCount() { return its.parts.Count; }
            public override AccessibleObject GetChild(int index) { return index >= 0 && index < its.parts.Count ? new One(its, its.parts[index].Key)
                : null; }
            public override AccessibleObject GetFocused() { return its.Focused || its.ContainsFocus ? new One(its, its.focus) : null; }
            public override AccessibleObject HitTest(int x, int y)
            {
                Part part = its.parts.LastOrDefault(p => p.Box.Contains(its.PointToClient(new Point(x, y))));
                return part == null ? (AccessibleObject)this : new One(its, part.Key);
            }
        }

        class One : AccessibleObject
        {
            readonly Settings its;
            readonly string key;
            public One(Settings its, string key) { this.its = its; this.key = key; }
            Part Part { get { return its.parts.Find(p => p.Key == key) ?? new Part { Key = "", Name = "" }; } }
            public override AccessibleObject Parent { get { return its.AccessibilityObject; } }
            public override string Name { get { return Part.Name; } }
            public override string Description { get { return Part.Help == "" ? null : Part.Help; } }
            public override Rectangle Bounds { get { return its.RectangleToScreen(Part.Box); } }
            public override string Value
            {
                get { return Part.Said ?? ""; }
                set
                {
                    double to;
                    Part part = Part;
                    if (part.Kind == Kind.Slide && double.TryParse(value.TrimEnd('%', ' '), NumberStyles.Float, CultureInfo.InvariantCulture,
                        out to)) its.Slide(part, to);
                }
            }
            public override AccessibleRole Role
            {
                get
                {
                    Kind k = Part.Kind;
                    return k == Kind.Tab ? AccessibleRole.PageTab : k == Kind.Grip || k == Kind.Slide ? AccessibleRole.Slider : k == Kind.Flip
                        ? AccessibleRole.CheckButton
                        : k == Kind.Text ? AccessibleRole.StaticText : k == Kind.More ? AccessibleRole.PushButton : AccessibleRole.RadioButton;
                }
            }
            public override AccessibleStates State
            {
                get
                {
                    Part part = Part;
                    if (part.Kind == Kind.Text) return AccessibleStates.ReadOnly;
                    AccessibleStates now = AccessibleStates.Focusable;
                    if (its.focus == key && its.ContainsFocus) now |= AccessibleStates.Focused;
                    if (part.On) now |= part.Kind == Kind.Tab ? AccessibleStates.Selected : AccessibleStates.Checked;
                    return now | (part.Kind == Kind.Tab ? AccessibleStates.Selectable : 0);
                }
            }
            public override string DefaultAction { get { return Part.Kind == Kind.Text ? null : its.Word("press it"); } }
            public override void DoDefaultAction() { its.focus = key; Part.Does(); }
            public override void Select(AccessibleSelection how) { if ((how & AccessibleSelection.TakeFocus) != 0) { its.focus = key; its.Fresh();
                its.Tells(key, AccessibleEvents.Focus); } }
            public override AccessibleObject Navigate(AccessibleNavigation way)
            {
                int at = its.parts.FindIndex(p => p.Key == key);
                return way == AccessibleNavigation.Next || way == AccessibleNavigation.Down || way == AccessibleNavigation.Right
                    ? its.AccessibilityObject.GetChild(at + 1)
                    : way == AccessibleNavigation.Previous || way == AccessibleNavigation.Up || way == AccessibleNavigation.Left
                        ? its.AccessibilityObject.GetChild(at - 1) : null;
            }
        }

        protected override void OnPaint(PaintEventArgs e) { }
        protected override void OnSystemColorsChanged(EventArgs e) { base.OnSystemColorsChanged(e); if (Stands) { below = null; Fresh(); } }

        [DllImport("user32.dll")] static extern bool SetLayeredWindowAttributes(IntPtr window, uint key, byte alpha, uint how);
    }
}
