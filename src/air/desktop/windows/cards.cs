// The window of a card that waits for its owner's yes: how something is now and how it would be, what changes, what was checked, and the two answers.
// It lies above all others until it is answered, and can be made small. It shows what it is told, see approvals.py, and tells what was pressed there.
//
// It never takes the keyboard: whoever is writing somewhere else goes on writing when it comes and when a button in it is pressed. Only the field for
// the reason does, once it is clicked, and it gives the keyboard back.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Threading;
using System.Windows.Forms;

namespace Air
{
    /// One of the two pictures, whole or, when it is a long page, its beginning. Large it can be turned with the wheel.
    class Shot : Control
    {
        const long Most = 60000000;             // so many points a picture may have, and so much of it is kept: enough for a screen
        const double Keeps = 16000000, Broad = 2000;
        public string Label = "", Unseen = "";
        public bool Large;
        string path = "", key = "";
        Bitmap whole, fitted;                   // as it is in the file; as large as it is shown here
        bool over, failed;
        int down;                               // how far a long one is turned

        public Shot()
        {
            SetStyle(Tone.Drawn, true);
            SetStyle(ControlStyles.Selectable, false);
            AccessibleRole = AccessibleRole.PushButton;
        }

        /// Another file, or the same one with something else in it. It is read apart, because a large one takes a while.
        public void Shows(string path)
        {
            string now = path == "" ? "" : path + File.GetLastWriteTimeUtc(path).Ticks;
            if (now == key) return;
            key = now;
            this.path = path;
            Put(null, false);
            if (path == "") return;
            ThreadPool.QueueUserWorkItem(delegate
            {
                Bitmap made = null;
                try
                {
                    using (var data = new MemoryStream(File.ReadAllBytes(path))) using (Image image = Image.FromStream(data, false, false))
                        if ((long)image.Width * image.Height <= Most)
                        {
                            double part = Math.Min(1, Math.Min(Broad / image.Width, Math.Sqrt(Keeps / image.Width / image.Height)));
                            made = Sized(image, part);
                        }
                }
                catch (Exception) { }           // a half file, or no picture at all: that is told where it would stand
                try { BeginInvoke((Action)(() => { if (key == now) Put(made, made == null); else if (made != null) made.Dispose(); })); }
                catch (InvalidOperationException) { if (made != null) made.Dispose(); }
            });
        }

        void Put(Bitmap picture, bool failed)
        {
            if (whole != null) whole.Dispose();
            whole = picture;
            this.failed = failed;
            down = 0;
            Forget();
            Invalidate();
        }

        void Forget() { if (fitted != null) fitted.Dispose(); fitted = null; }

        protected override void OnSizeChanged(EventArgs e) { base.OnSizeChanged(e); down = 0; Forget(); Invalidate(); }
        protected override void OnMouseEnter(EventArgs e) { over = true; Invalidate(); base.OnMouseEnter(e); }
        protected override void OnMouseLeave(EventArgs e) { over = false; Invalidate(); base.OnMouseLeave(e); }

        protected override void WndProc(ref Message m)
        {
            if (m.Msg == 0xF5) OnClick(EventArgs.Empty);                // pressed by a screen reader
            else if (m.Msg == 0x20A) Turn((short)((long)m.WParam >> 16));
            else base.WndProc(ref m);
        }

        public void Turn(int wheel)
        {
            if (fitted == null || fitted.Height <= Height) return;
            down = Math.Max(0, Math.Min(fitted.Height - Height, down - wheel * Height / 480));
            Invalidate();
        }

        /// A page that is much higher than its place would be a thin strip there. It gets the whole width, and its beginning is shown.
        void Fit()
        {
            double wide = (double)Width / whole.Width, tall = (double)Height / whole.Height;
            double size = Math.Min(wide, tall);
            if (wide > tall * 1.7) size = wide;
            size = Math.Min(size, Large ? 2 : 1.5);
            fitted = Sized(whole, size);
        }

        static Bitmap Sized(Image image, double size)
        {
            var made = new Bitmap(Math.Max(1, (int)(image.Width * size)), Math.Max(1, (int)(image.Height * size)), PixelFormat.Format32bppPArgb);
            using (Graphics g = Graphics.FromImage(made)) using (var edges = new ImageAttributes())
            {
                edges.SetWrapMode(WrapMode.TileFlipXY);
                g.InterpolationMode = InterpolationMode.HighQualityBicubic;
                g.PixelOffsetMode = PixelOffsetMode.HighQuality;
                g.DrawImage(image, new Rectangle(Point.Empty, made.Size), 0, 0, image.Width, image.Height, GraphicsUnit.Pixel, edges);
            }
            return made;
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.Clear(Tone.Back);
            g.SmoothingMode = SmoothingMode.AntiAlias;
            if (whole != null && fitted == null) Fit();
            float thick = Math.Max(1, Font.Size / 12), round = Font.Size * 0.8f;
            using (GraphicsPath path = Tone.Round(thick / 2, thick / 2, Width - thick - 1, Height - thick - 1, round))
            {
                using (var ground = new SolidBrush(Tone.Quiet)) g.FillPath(ground, path);
                if (fitted != null)
                {
                    GraphicsState before = g.Save();
                    g.SetClip(path);
                    g.DrawImageUnscaled(fitted, (Width - fitted.Width) / 2, fitted.Height > Height ? -down : (Height - fitted.Height) / 2);
                    g.Restore(before);
                }
                using (var pen = new Pen(over ? Tone.Warn : Tone.Edge, thick * (over ? 1.6f : 1))) g.DrawPath(pen, path);
            }
            if (failed) TextRenderer.DrawText(g, Unseen, Font, ClientRectangle, Tone.Soft, Tone.Middle | TextFormatFlags.WordBreak);
            if (Label == "") return;
            int pad = (int)(Font.Size * 0.55f), wide = Tone.Long(Label, Font) + 2 * pad, tall = Tone.Row(Font) + pad / 2;
            using (GraphicsPath chip = Tone.Round(pad + 0.5f, pad + 0.5f, wide, tall, Font.Size * 0.45f))
            {
                using (var ground = new SolidBrush(Tone.Back)) g.FillPath(ground, chip);
                using (var pen = new Pen(Tone.Edge, thick)) g.DrawPath(pen, chip);
            }
            TextRenderer.DrawText(g, Label, Font, new Rectangle(pad, pad, wide + 1, tall + 1), Tone.Ink, Tone.Middle);
        }

        protected override void Dispose(bool all)
        {
            if (all) { Forget(); if (whole != null) whole.Dispose(); whole = null; }
            base.Dispose(all);
        }
    }

    /// A few short facts below their heading, each with a mark in front of it.
    class Facts : Control
    {
        public string Mark = "", Part = "";     // what stands before each; “1 of 3”, for when not all have room
        public Color Colour = Color.Empty;
        public Font Head;
        string[] rows = new string[0];

        public Facts() { SetStyle(Tone.Drawn, true); SetStyle(ControlStyles.Selectable, false); AccessibleRole = AccessibleRole.StaticText; }

        public void Says(string head, IEnumerable<string> rows)
        {
            Text = head;
            this.rows = rows.ToArray();
            AccessibleName = this.rows.Length == 0 ? "" : head + ": " + string.Join("; ", this.rows);
            Visible = this.rows.Length > 0;
            Invalidate();
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.Clear(Tone.Back);
            if (rows.Length == 0 || Head == null) return;
            int y = Tone.Row(Head), row = Tone.Row(Font), left = Mark == "" ? 0 : (int)(Font.Size * 1.25f), gap = (int)(Font.Size * 0.2f);
            y += gap;
            int shown = 0;
            foreach (string one in rows)
            {
                int room = Height - y;
                if (room < row) break;
                shown++;
                int needs = Math.Min(Tone.Tall(one, Font, Width - left), room / row * row);
                if (Mark != "") TextRenderer.DrawText(g, Mark, Font, new Point(0, y), Colour, Tone.Plain);
                TextRenderer.DrawText(g, one, Font, new Rectangle(left, y, Width - left, needs), Tone.Ink, Tone.Wrapped | TextFormatFlags.EndEllipsis);
                y += needs + gap;
            }
            string head = Text + (shown == rows.Length ? "" : " · " + Part.Replace("{at}", shown.ToString()).Replace("{of}", rows.Length.ToString()));
            TextRenderer.DrawText(g, head, Head, new Rectangle(0, 0, Width, Tone.Row(Head)), Tone.Soft, Tone.Plain | TextFormatFlags.EndEllipsis);
        }
    }

    /// How long an answer can still be taken back: a line that runs out.
    class Drain : Control
    {
        readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer { Interval = 33 };
        readonly Stopwatch clock = new Stopwatch();
        double whole = 1;

        public Drain()
        {
            SetStyle(Tone.Drawn, true);
            SetStyle(ControlStyles.Selectable, false);
            timer.Tick += delegate { Invalidate(); if (clock.Elapsed.TotalSeconds >= whole) timer.Stop(); };
        }

        public void Runs(double seconds) { whole = Math.Max(0.1, seconds); clock.Restart(); timer.Start(); Invalidate(); }
        public void Ends() { timer.Stop(); }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.Clear(Tone.Back);
            g.SmoothingMode = SmoothingMode.AntiAlias;
            float left = (float)(Width * Math.Max(0, 1 - clock.Elapsed.TotalSeconds / whole));
            using (GraphicsPath way = Tone.Round(0, 0, Width, Height, Height / 2f)) using (var ground = new SolidBrush(Tone.Track)) g.FillPath(ground, way);
            if (left > Height)
                using (GraphicsPath rest = Tone.Round(0, 0, left, Height, Height / 2f)) using (var ink = new SolidBrush(Tone.Good)) g.FillPath(ink, rest);
        }
    }

    class Deck : Form, IGives
    {
        const int Wide = 744, High = 524, Side = 20, Bar = 46, Foot = 76, Low = 44, Corner = 32;       // pixels of a screen without scaling
        const int Rest = 450;                   // milliseconds in which it takes no press: that one was meant for what stood here before
        const byte Pale = 120;                  // how much of it is seen while the pointer of LAL Air works behind it
        readonly Caption head = new Caption(), count = new Caption { Middle = true }, kind = new Caption(), title = new Caption(),
            hint = new Caption(), said = new Caption(), label = new Caption();
        readonly News news = new News { Size = new Size(1, 1) };        // for a screen reader: what has come
        readonly Push earlier, later, less, page, back, yes, cancel, send, undo, first, second, both;
        readonly Shot before = new Shot(), after = new Shot(), big = new Shot { Large = true };
        readonly Facts changes = new Facts(), done = new Facts { Mark = "✓" }, open = new Facts { Mark = "–" };
        readonly Field field = new Field { BorderStyle = BorderStyle.None };
        readonly Panel line = new Paper();
        readonly Drain drain = new Drain();
        readonly Glass glass;
        readonly Func<Phone> phone;
        Map card, words = new Map(null);
        Icon sign;
        Tuple<Point, Point> grabbed;            // where the mouse was, and the window
        Point? put;                             // where its owner has put its upper right corner
        Point corner;                           // and where that is now: it stays there as long as something waits
        IntPtr writes;                          // the window that had the keyboard before the field got it
        int number, stood;                      // of the card that is shown; when what can be pressed here changed last
        string look = "";
        float scale = 1;
        bool dim, unseen;
        volatile bool stays;
        int aside;

        public IntPtr Window { get; private set; }

        public Deck(Func<Phone> phone)
        {
            this.phone = phone;
            SetStyle(Tone.Drawn, true);
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.Manual;
            AutoScaleMode = AutoScaleMode.None;
            ShowInTaskbar = false;
            KeyPreview = TopMost = true;
            Text = "LAL Air";
            glass = new Glass(this, seen => { unseen = !seen; Glaze(); }, null, null, () => Is("done") ? Tone.Good : Tone.Warm);
            earlier = Button(Push.Look.Bare, "\uE76B", "previous");
            later = Button(Push.Look.Bare, "\uE76C", "next");
            less = Button(Push.Look.Bare, "\uE921", "less");
            page = Button(Push.Look.Small, "", "page");
            back = Button(Push.Look.Answer, "", "back");
            yes = Button(Push.Look.Answer, "", "approve");
            cancel = Button(Push.Look.Answer, "", "cancel");
            send = new Push(Push.Look.Answer, "", Send) { TakesKeyboard = false };
            undo = Button(Push.Look.Answer, "", "undo");
            first = Button(Push.Look.Small, "", "before");
            second = Button(Push.Look.Small, "", "after");
            both = Button(Push.Look.Small, "", "both");
            yes.Yes = send.Yes = back.On = cancel.On = undo.On = true;
            before.Click += delegate { Says("before"); };
            after.Click += delegate { Says("after"); };
            big.Click += delegate { Says("both"); };
            line.Controls.Add(field);
            field.MouseDown += delegate { Writes(); };
            line.MouseDown += delegate { Writes(); };
            line.Cursor = Cursors.IBeam;
            field.KeyDown += delegate(object _, KeyEventArgs e)
            {
                if (e.KeyCode != Keys.Enter && e.KeyCode != Keys.Escape) return;
                e.SuppressKeyPress = true;
                if (e.KeyCode == Keys.Enter) Send(); else Says("cancel");
            };
            Controls.AddRange(new Control[] { head, earlier, count, later, less, kind, page, title, before, after, first, second, both, big, changes, done, open,
                                              hint, back, yes, line, cancel, send, said, drain, undo, label, news });
            foreach (Control part in new Control[] { this, head, count, label }) Movable(part);
        }

        Push Button(Push.Look look, string sign, string what) { return new Push(look, sign, () => Says(what)) { TakesKeyboard = false }; }

        protected override CreateParams CreateParams
        {
            get
            {
                CreateParams made = base.CreateParams;
                made.ExStyle |= 0x08000000 | 0x80 | 0x80000;        // never active by itself, not in the task switcher, layered
                return made;
            }
        }

        protected override bool ShowWithoutActivation { get { return true; } }

        protected override void OnHandleCreated(EventArgs e)
        {
            base.OnHandleCreated(e);
            Window = Handle;
            glass.Belongs();
            // Not in the pictures of the screen that a model looks at.
            if (Environment.GetEnvironmentVariable(Phone.Seen) != "1") Win.SetWindowDisplayAffinity(Handle, 0x11);
            Glaze();
        }

        protected override void WndProc(ref Message m)
        {
            base.WndProc(ref m);
            if ((m.Msg == 0x2E0 || m.Msg == 0x7E) && grabbed == null) Again(null);          // another scaling, another monitor
        }

        protected override void OnSystemColorsChanged(EventArgs e) { base.OnSystemColorsChanged(e); Again(null); }
        protected override void OnFormClosing(FormClosingEventArgs e) { e.Cancel = e.CloseReason == CloseReason.UserClosing; base.OnFormClosing(e); }

        // What it is told -----------------------------------------------------------------------------------------------------------

        string Word(string name) { return words.Text("card " + name); }
        bool Is(string foot) { return card != null && card.Text("foot") == foot; }
        bool Small { get { return card != null && card.Flag("small"); } }

        /// Null: nothing waits any more.
        public void Told(Map card, Map words)
        {
            if (card == null)
            {
                if (this.card == null) return;
                drain.Ends();
                Returns();
                glass.Leaves(null);             // it fades as it was, so the card is forgotten only now
                this.card = null;
                look = "";
                number = 0;
                foreach (Shot one in new[] { before, after, big }) one.Shows("");
                return;
            }
            glass.Hold();                       // nobody sees its parts change one after the other
            bool another = number != card.Int("number"), came = this.card == null, narrow = Small;
            string was = came ? "" : this.card.Text("foot");
            this.card = card;
            this.words = words;
            number = card.Int("number");
            // Only what can be pressed at another place now makes a press wait: a picture that is made large does not.
            string now = number + card.Text("foot") + card.Flag("small");
            if (now != look) { look = now; stood = Environment.TickCount; }
            if (another || card.Text("foot") == "ask" && was != "why") field.Text = "";
            if (Is("why") && was == "done") field.Text = card.Text("why");
            if (!Is("why")) Returns();
            if (Is("done") && was != "done") drain.Runs(card.Number("seconds"));
            if (!Is("done")) drain.Ends();
            Lay(came, narrow != Small);
            if (another) news.Text = Word("head") + ": " + card.Text("title");
        }

        /// The letters are larger now, or another language is spoken.
        public void Again(Map words)
        {
            if (words != null) this.words = words;
            if (card == null) return;
            glass.Hold();
            Lay(false, false);
        }

        // What is pressed -----------------------------------------------------------------------------------------------------------

        void Says(string what)
        {
            if (card == null || unchecked(Environment.TickCount - stood) < Rest) return;
            Call.Say("card", what, number);
        }

        void Send() { Says("send " + field.Text.Trim()); }

        /// The one place that takes the keyboard, because somebody wants to write there.
        void Writes()
        {
            IntPtr front = Win.GetForegroundWindow();
            if (front != Handle) writes = front;
            Phone.Front(this, 0);
            field.Focus();
        }

        /// What was written is sent or taken back, and the keyboard goes back to where it was.
        void Returns()
        {
            IntPtr there = writes;
            writes = IntPtr.Zero;
            if (there != IntPtr.Zero && Win.IsWindow(there) && Win.GetForegroundWindow() == Handle) Win.SetForegroundWindow(there);
        }

        // Its form ------------------------------------------------------------------------------------------------------------------

        int Px(double size) { return (int)Math.Round(size * scale); }
        Font Face(double size, bool bold = false) { return Tone.Face(size * scale, Tone.Kind(size, bold)); }

        /// `opens`: it was not there before. `folds`: it changes between its two forms, which is seen.
        void Lay(bool opens, bool folds)
        {
            Phone call = phone();
            Rectangle work;
            Point near = !opens ? new Point(corner.X - 1, corner.Y) : put ?? new Point(call.Left + call.Width / 2, call.Top + 1);
            scale = Phone.Scaling(near, call.Larger, out work);
            scale = Math.Min(scale, Math.Min(work.Width / (Wide + 24f), work.Height / (High + 24f)));
            if (opens) corner = put ?? Usual(work, call);
            Size size = Words();
            int x = Math.Max(work.Left, Math.Min(work.Right, corner.X) - size.Width), y = Math.Max(work.Top, Math.Min(work.Bottom - size.Height, corner.Y));
            var to = new Rectangle(new Point(x, y), size);
            if (sign == null && call.Icon != null) sign = new Icon(call.Icon, 64, 64);
            glass.Wear(Px(Small ? Low : Corner), scale, 255);
            if (opens)
            {
                Bounds = to;
                SetLayeredWindowAttributes(Handle, 0, 1, 2);
                Show();
                glass.Go(to, Jumps, new Rectangle(to.X + Px(26), to.Y, to.Width, to.Height));
            }
            else if (Visible) glass.Go(to, Jumps || !folds);
            Win.SetWindowPos(Handle, new IntPtr(-1), 0, 0, 0, 0, 0x13);
            Invalidate(true);
            glass.Again();
        }

        static bool Jumps { get { return !Stage.Moves || Tone.Strong; } }

        /// In the upper right corner, below the small window of the call. Beside the large one when there is room for both.
        Point Usual(Rectangle work, Phone call)
        {
            bool beside = call.Visible && !call.Small && call.Left - Px(12) - Px(Wide) >= work.Left;
            return new Point(beside ? call.Left - Px(12) : work.Right - Px(16), work.Top + Px(64));
        }

        /// All parts for what it shows now, and how large it is.
        Size Words()
        {
            Font plain = Face(15), strong = Face(15, true), little = Face(13.5), heading = Face(12.5, true);
            bool small = Small, large = !small && card.Text("big") != "", asks = !small && Is("ask"), why = !small && Is("why"), done = !small && Is("done");
            Text = "LAL Air: " + (done ? Word("answered") : Word("head"));
            bool any = card.Text("before") + card.Text("after") != "", hears = card.Flag("hears");
            int of = card.Int("of"), at = card.Int("at");
            foreach (Control one in new Control[] { head, less, count, kind, title }) one.Visible = !small;
            earlier.Visible = later.Visible = count.Visible = !small && of > 1;
            label.Visible = small;
            foreach (Control one in new Control[] { hint, back, yes }) one.Visible = asks;
            foreach (Control one in new Control[] { line, cancel, send }) one.Visible = why;
            foreach (Control one in new Control[] { said, drain, undo }) one.Visible = done;
            both.Visible = big.Visible = large;
            first.Visible = large && card.Text("before") != "";
            second.Visible = large && card.Text("after") != "";
            page.Visible = !small && card.Text("page") != "";
            label.Font = strong;
            label.ForeColor = Tone.Ink;
            label.Text = of > 1 ? Word("more").Replace("{count}", of.ToString()) : Word("one");
            Cursor = label.Cursor = small ? Cursors.Hand : Cursors.Default;
            if (small)
            {
                foreach (Control one in new Control[] { before, after, changes, this.done, open }) one.Visible = false;
                int row = Tone.Row(strong), wide = Tone.Long(label.Text, strong) + 2;
                label.SetBounds(Px(48), (Px(Low) - row) / 2, wide, row);
                return new Size(Px(48) + wide + Px(18), Px(Low));
            }

            int left = Px(Side), right = Px(Wide - Side), icon = Px(34), y = (Px(Bar) - icon) / 2;
            head.Font = strong;
            head.ForeColor = Tone.Ink;
            head.Text = done ? Word("answered") : Word("head");
            head.SetBounds(Px(52), (Px(Bar) - Tone.Row(strong)) / 2, Px(300), Tone.Row(strong));
            less.SetBounds(Px(Wide - 8) - icon, y, icon, icon);
            later.SetBounds(less.Left - icon, y, icon, icon);
            count.Font = little;
            count.ForeColor = Tone.Soft;
            count.Text = words.Text("part").Replace("{at}", at.ToString()).Replace("{of}", of.ToString());
            count.SetBounds(later.Left - Px(52), (Px(Bar) - Tone.Row(little)) / 2, Px(52), Tone.Row(little));
            earlier.SetBounds(count.Left - icon, y, icon, icon);
            earlier.Enabled = at > 1 && !done;
            later.Enabled = at < of && !done;
            earlier.AccessibleName = Word("earlier");
            later.AccessibleName = Word("later");
            less.AccessibleName = words.Text("small");

            page.Font = little;
            page.Text = Word("page");
            page.SetBounds(right - Tone.Long(page.Text, little) - Px(14), Px(Bar - 3), Tone.Long(page.Text, little) + Px(20), Px(26));
            string stage = card.Text("stage");
            stage = stage == "mockup" || stage == "result" ? Word(stage) : stage;
            kind.Font = little;
            kind.ForeColor = Tone.Soft;
            kind.Text = string.Join(" · ", new[] { card.Text("project"), stage }.Where(one => one != ""));
            kind.SetBounds(left, Px(Bar), (page.Visible ? page.Left - Px(8) : right) - left, Tone.Row(little));
            title.Font = Face(21, true);
            title.ForeColor = Tone.Ink;
            title.Text = card.Text("title");
            int rows = Math.Min(2 * Tone.Row(title.Font), Tone.Tall(title.Text, title.Font, right - left));
            title.SetBounds(left, kind.Bottom + Px(1), right - left, rows);

            // The two pictures side by side, or the only one over the whole width. A long title takes its second row from them. Without a picture
            // the words have all the room.
            int up = title.Bottom + Px(9), low = Px(High - Foot), gap = Px(12), down = any ? low - Px(124) : up - gap, facts = low - Px(6) - down - gap;
            string old = card.Text("before"), fresh = card.Text("after");
            before.Visible = !large && old != "";
            after.Visible = !large && fresh != "";
            int half = old != "" && fresh != "" ? (right - left - gap) / 2 : right - left;
            foreach (Shot one in new[] { before, after, big }) { one.Font = Face(12.5, true); one.Unseen = Word("unseen"); one.Cursor = Cursors.Hand; }
            before.Label = Word("before");
            after.Label = Word("after");
            before.AccessibleName = Word("before") + ", " + Word("larger");
            after.AccessibleName = Word("after") + ", " + Word("larger");
            before.SetBounds(left, up, half, down - up);
            after.SetBounds(right - half, up, half, down - up);
            before.Shows(old);
            after.Shows(fresh);

            int column = (right - left - 2 * Px(18)) / 3, extra = Px(24);
            changes.Colour = open.Colour = Tone.Warn;
            this.done.Colour = Tone.Good;
            foreach (Facts one in new[] { changes, this.done, open }) { one.Font = little; one.Head = heading; one.Part = words.Text("part"); }
            string advice = string.Join(" ", card.List("advice").Select(Convert.ToString));
            changes.Says(Word("changes"), card.List("changes").Select(Convert.ToString)
                .Concat(advice == "" ? new string[0] : new[] { Word("advice").Replace("{what}", advice) }));
            this.done.Says(Word("checked"), card.List("checked").Select(Convert.ToString));
            open.Says(Word("unchecked"), card.List("unchecked").Select(Convert.ToString));
            changes.SetBounds(left, down + gap, column + extra, facts);
            this.done.SetBounds(changes.Right + Px(18), down + gap, column - extra / 2, facts);
            open.SetBounds(right - column + extra / 2, down + gap, column - extra / 2, facts);
            if (large) changes.Visible = this.done.Visible = open.Visible = false;

            if (large)
            {
                bool old_one = card.Text("big") == "before";
                int x = left, tall = Px(28);
                foreach (Push one in new[] { first, second, both })
                {
                    one.Font = Face(13.5, one != both);
                    one.Text = Word(one == first ? "before" : one == second ? "after" : "both");
                    one.On = one == (old_one ? first : second);
                    int wide = Tone.Long(one.Text, one.Font) + Px(26);
                    one.SetBounds(one == both ? right - wide : x, title.Bottom + Px(6), wide, tall);
                    if (one.Visible) x = one.Right + Px(4);
                    one.Invalidate();
                }
                big.AccessibleName = Word("both");
                big.SetBounds(left, first.Bottom + Px(8), right - left, low - first.Bottom - Px(16));
                big.Shows(card.Text(old_one ? "before" : "after"));
            }
            else big.Shows("");

            int height = Px(42), middle = low + (Px(Foot) - height) / 2, end = right;
            foreach (var one in new[] { Tuple.Create(yes, "yes"), Tuple.Create(back, "no"), Tuple.Create(send, "no"), Tuple.Create(cancel, "cancel"),
                                        Tuple.Create(undo, "undo") })
            {
                if (one.Item1 == yes || one.Item1 == send || one.Item1 == undo) end = right;
                one.Item1.Font = strong;
                one.Item1.Text = Word(one.Item2);
                int wide = Tone.Long(one.Item1.Text, strong) + Px(40);
                one.Item1.SetBounds(end - wide, middle, wide, height);
                end -= wide + Px(10);
            }
            hint.Font = little;
            hint.ForeColor = Tone.Soft;
            hint.Text = hears ? Word("hint") : "";
            int need = Tone.Tall(hint.Text, little, back.Left - left - gap);
            hint.SetBounds(left, low + (Px(Foot) - need) / 2, back.Left - left - gap, need);
            line.SetBounds(left, middle, cancel.Left - left - gap, height);
            field.Font = plain;
            field.BackColor = line.BackColor = Tone.Back;
            field.ForeColor = Tone.Ink;
            field.AccessibleName = Word(hears ? "write" : "type");
            field.SetBounds(Px(12), (height - field.PreferredHeight) / 2, line.Width - Px(24), field.PreferredHeight);
            string reason = card.Text("why");
            said.Font = strong;
            said.ForeColor = Tone.Ink;
            drain.SetBounds(undo.Left - Px(106), low + (Px(Foot) - Px(4)) / 2, Px(90), Px(4));
            said.Text = Word(card.Text("answer") == "approved" ? "approved" : "sent back") + (reason == "" ? "" : ": " + reason);
            int most = Math.Min(2 * Tone.Row(strong), Tone.Tall(said.Text, strong, drain.Left - left - gap));
            said.SetBounds(left, low + (Px(Foot) - most) / 2, drain.Left - left - gap, most);
            return new Size(Px(Wide), Px(High));
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.Clear(Tone.Back);
            if (card == null) return;
            int size = Px(30), tall = Px(Small ? Low : Bar);
            if (sign != null)
            {
                g.InterpolationMode = InterpolationMode.HighQualityBicubic;
                g.PixelOffsetMode = PixelOffsetMode.HighQuality;
                using (Bitmap picture = sign.ToBitmap()) g.DrawImage(picture, new Rectangle(Px(Small ? 11 : 14), (tall - size) / 2, size, size));
            }
            if (!Small) using (var pen = new Pen(Tone.Mix(Tone.Edge, Tone.Back, 0.45), Math.Max(1, Px(1)))) g.DrawLine(pen, 0, Px(High - Foot), Width, Px(High - Foot));
        }

        // Where it stands -----------------------------------------------------------------------------------------------------------

        void Movable(Control part)
        {
            part.MouseDown += delegate(object _, MouseEventArgs e)
            {
                if (e.Button != MouseButtons.Left) return;
                glass.Settle();
                grabbed = Tuple.Create(MousePosition, Location);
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
                bool moved = Math.Abs(Left - grabbed.Item2.X) > most.Width || Math.Abs(Location.Y - grabbed.Item2.Y) > most.Height;
                if (!moved) Location = grabbed.Item2;
                grabbed = null;
                if (moved) { put = corner = new Point(Right, Location.Y); Again(null); }       // on another screen it may have another size
                else if (Small) Says("more");
            };
        }

        protected override void OnLocationChanged(EventArgs e) { base.OnLocationChanged(e); if (grabbed != null) glass.Cut(); }

        /// Above drawings and other windows that are always on top.
        public void Above() { if (Visible) Win.SetWindowPos(Handle, new IntPtr(-1), 0, 0, 0, 0, 0x13); }

        // The hand of LAL Air works behind it: see Phone, which does the same -------------------------------------------------------

        public bool Stays { get { return stays; } set { stays = value; } }

        public bool Covers(Point at)
        {
            Rect box;
            return Window != IntPtr.Zero && Win.IsWindowVisible(Window) && Win.GetWindowRect(Window, out box) && box.Box.Contains(at);
        }

        public void Aside()
        {
            aside = Environment.TickCount;
            dim = true;
            Win.SetWindowLongW(Window, -20, Win.GetWindowLong(Window, -20) | 0x80020);
            if (!unseen) SetLayeredWindowAttributes(Window, 0, Pale, 2);
        }

        public void Solid() { if (Window != IntPtr.Zero) Win.SetWindowLongW(Window, -20, Win.GetWindowLong(Window, -20) & ~0x20); }

        public void Back()
        {
            if (Stays) return;
            int rest = 1500 - unchecked(Environment.TickCount - aside);
            if (rest > 0) { Phone.After(rest + 10, Back); return; }
            dim = false;
            Glaze();
        }

        void Glaze()
        {
            if (!IsHandleCreated) return;
            if (!dim) Solid();
            SetLayeredWindowAttributes(Handle, 0, (byte)(unseen ? 1 : dim ? Pale : 255), 2);
        }

        [System.Runtime.InteropServices.DllImport("user32.dll")]
        static extern bool SetLayeredWindowAttributes(IntPtr window, uint key, byte alpha, uint how);
    }
}
