// The request bar: a line to write in, over whatever program is in front. A shortcut opens it from everywhere. Questions and answers have a
// window of their own each. What is said in them comes from the program that started us, in the language of its owner.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Linq;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace Air
{
    /// All of this lives on the drawing thread.
    static class Bar
    {
        static Ear ear;
        static Writing writing;
        static Asking asking;
        static Telling telling;
        static string hint = "";
        static readonly List<string> earlier = new List<string>();      // requests, the newest last
        static int sent;                                                // when the last one was sent

        // Requests ---------------------------------------------------------------------------------------------------------------

        /// Which keys open the bar, "" for none; what stands in it while it is empty; and what was asked in earlier sessions.
        public static Answer Listen(Map q)
        {
            if (ear == null) ear = new Ear();
            hint = q.Text("hint");
            if (q.Has("earlier")) { earlier.Clear(); earlier.AddRange(q.List("earlier").Select(Convert.ToString)); }
            // Requests come from the bar now. The terminal that started it is a window like any other.
            Desk.Terminal(0, ear.Handle);
            ear.Take(q.Text("keys"));
            return null;
        }

        public static Answer Open(Map q)
        {
            (writing ?? (writing = new Writing())).Open();
            return null;
        }

        /// A question with its buttons, or with a line to write in when there are none. The answer comes as an event.
        public static Answer Question(Map q)
        {
            string[] options = q.List("options").Select(Convert.ToString).ToArray(), labels = q.List("labels").Select(Convert.ToString).ToArray();
            if (labels.Length != options.Length) labels = options;
            (asking ?? (asking = new Asking())).Ask(q.Int("number"), q.Text("text"), q.Text("detail"), options, labels, q.Text("default"));
            return null;
        }

        /// Takes a question back that nobody has to answer any more.
        public static Answer Unask(Map q)
        {
            if (asking != null) asking.Go();
            return null;
        }

        /// A text to read and to copy. With the same number it is the same text, written further; without lines it goes away.
        public static Answer Tell(Map q)
        {
            if (telling == null) telling = new Telling();
            if (q.List("lines").Length > 0) telling.Tell(q); else telling.Go();
            return null;
        }

        static void Pressed()
        {
            if (asking != null && asking.Visible && !asking.IsFront) asking.ToFront();
            else if (writing != null && writing.Visible) writing.Go();
            else Open(null);
        }

        static void Say(string what, string text = "", int number = 0)
        {
            Program.Say(new Answer { { "event", "bar" }, { "what", what }, { "text", text }, { "number", number } });
        }

        /// Waits for the shortcut, whatever program is in front.
        class Ear : NativeWindow
        {
            const string Name = "LAL Air listens";
            string taken = "";

            public Ear() { CreateHandle(new CreateParams { Caption = Name, Parent = new IntPtr(-3) }); }

            public void Take(string keys)
            {
                if (keys == taken) return;
                if (taken != "") UnregisterHotKey(Handle, 1);
                taken = "";
                if (keys == "") return;
                uint extra = 0x4000, code = 0;          // held down, it counts once
                foreach (string part in keys.ToLowerInvariant().Split('+').Select(p => p.Trim()))
                {
                    Keys key;
                    if (part == "ctrl") extra |= 2;
                    else if (part == "alt") extra |= 1;
                    else if (part == "shift") extra |= 4;
                    else if (part == "win" || part == "super") extra |= 8;
                    else if (Enum.TryParse(part.Length == 1 && char.IsDigit(part[0]) ? "D" + part : part, true, out key)) code = (uint)key;
                    else throw new Refused("failed", "There is no key called “" + part + "”.");
                }
                if (code == 0 || (extra & 15) == 0)
                    throw new Refused("failed", "“" + keys + "” is no shortcut. It takes Ctrl, Alt or Shift and another key.");
                if (!RegisterHotKey(Handle, 1, extra, code))
                {
                    IntPtr other = IntPtr.Zero;
                    while ((other = FindWindowExW(new IntPtr(-3), other, null, Name)) != IntPtr.Zero)
                        if (other != Handle) throw new Refused("already", "The bar of LAL Air is running already.", "Press " + keys + ".");
                    throw new Refused("blocked", "Another program uses " + keys + " already.", "Choose other keys in the setting “shortcut”.");
                }
                taken = keys;
            }

            protected override void WndProc(ref Message m)
            {
                if (m.Msg == 0x312) Pressed();
                base.WndProc(ref m);
            }

            [DllImport("user32.dll")] static extern bool RegisterHotKey(IntPtr window, int id, uint extra, uint key);
            [DllImport("user32.dll")] static extern bool UnregisterHotKey(IntPtr window, int id);
            [DllImport("user32.dll", CharSet = CharSet.Unicode)]
            static extern IntPtr FindWindowExW(IntPtr parent, IntPtr after, string kind, string name);
        }

        // Colours. With “high contrast” Windows says which ones its owner can read.
        static bool Strong { get { return SystemInformation.HighContrast; } }
        static Color Back { get { return Strong ? SystemColors.Window : Color.White; } }
        static Color Quiet { get { return Strong ? SystemColors.Window : Color.FromArgb(0xf5, 0xf4, 0xea); } }
        static Color Ink { get { return Strong ? SystemColors.WindowText : Color.FromArgb(0x1b, 0x1e, 0x1c); } }
        static Color Soft { get { return Strong ? SystemColors.WindowText : Color.FromArgb(0x5a, 0x61, 0x5b); } }
        static Color Edge { get { return Strong ? SystemColors.WindowText : Color.FromArgb(0xcb, 0xc9, 0xb4); } }
        static Color Accent { get { return Strong ? SystemColors.HotTrack : Color.FromArgb(0x4f, 0x5e, 0x0c); } }

        /// What the three windows have in common.
        abstract class Pane : Form
        {
            static readonly Dictionary<string, Font> fonts = new Dictionary<string, Font>();
            protected static IntPtr before;     // the window of another program that had the keyboard, and gets it back
            protected Rectangle area;           // what the monitor has for windows
            float scale = 1;
            bool going;

            protected Pane()
            {
                FormBorderStyle = FormBorderStyle.None;
                ShowInTaskbar = false;
                TopMost = true;
                StartPosition = FormStartPosition.Manual;
                AutoScaleMode = AutoScaleMode.None;
                KeyPreview = true;
                Text = "LAL Air";
            }

            protected override CreateParams CreateParams
            {
                get
                {
                    CreateParams made = base.CreateParams;
                    made.ExStyle |= 0x80;           // no button in the task bar and none among the open windows
                    made.ClassStyle |= 0x20000;     // a shadow
                    return made;
                }
            }

            /// Only ToFront gives a window the keyboard.
            protected override bool ShowWithoutActivation { get { return true; } }

            protected override void OnHandleCreated(EventArgs e)
            {
                base.OnHandleCreated(e);
                int round = 2;
                DwmSetWindowAttribute(Handle, 33, ref round, 4);        // round corners, where Windows has them
                Win.SetWindowDisplayAffinity(Handle, 0x11);             // not in the pictures of the screen that a model looks at
            }

            // Sizes ----------------------------------------------------------------------------------------------------------------

            /// Empties the window, finds the monitor that the owner works on, and how large everything has to be there.
            protected void Begin()
            {
                IntPtr now = Win.GetForegroundWindow();
                if (now != IntPtr.Zero && !Desk.IsOurs(now)) before = now;
                IntPtr monitor = MonitorFromWindow(before, 1);
                var info = new Win.MonitorInfo { Size = Marshal.SizeOf(typeof(Win.MonitorInfo)) };
                Win.GetMonitorInfoW(monitor, ref info);
                area = info.Work.Box;
                uint x, y;
                scale = (Win.GetDpiForMonitor(monitor, 0, out x, out y) == 0 ? x / 96f : 1) * Larger();
                BackColor = Back;
                ForeColor = Ink;
                foreach (Control old in Controls.Cast<Control>().ToList()) old.Dispose();
            }

            /// The size of texts that the owner has chosen in the settings of Windows.
            static float Larger()
            {
                object percent = Microsoft.Win32.Registry.GetValue(@"HKEY_CURRENT_USER\Software\Microsoft\Accessibility", "TextScaleFactor", 100);
                return percent is int ? Math.Max(100, Math.Min(225, (int)percent)) / 100f : 1;
            }

            protected int Px(double size) { return (int)Math.Round(size * scale); }

            /// So wide, or as wide as the monitor allows.
            protected int Wide(double size) { return Math.Min(Px(size), area.Width - Px(24)); }

            protected Font Face(double size, bool bold = false, string name = "Segoe UI")
            {
                Font font;
                string key = name + (size * scale).ToString("0.0") + bold;
                if (!fonts.TryGetValue(key, out font))
                    fonts[key] = font = new Font(name, (float)(size * scale), bold ? FontStyle.Bold : FontStyle.Regular, GraphicsUnit.Pixel);
                return font;
            }

            protected static int Tall(string text, Font font, int wide)
            {
                const TextFormatFlags How = TextFormatFlags.WordBreak | TextFormatFlags.TextBoxControl | TextFormatFlags.NoPrefix;
                return TextRenderer.MeasureText(text == "" ? " " : text, font, new Size(wide, 0), How).Height;
            }

            // Parts ----------------------------------------------------------------------------------------------------------------

            /// The dot that says whose window this is.
            protected void Dot(int middle)
            {
                int size = Px(12);
                var dot = new Panel { Location = new Point(Px(18), middle - size / 2), Size = new Size(size, size) };
                dot.Paint += delegate(object _, PaintEventArgs e)
                {
                    e.Graphics.SmoothingMode = SmoothingMode.AntiAlias;
                    using (var brush = new SolidBrush(Accent)) e.Graphics.FillEllipse(brush, 0, 0, size - 1, size - 1);
                };
                Controls.Add(dot);
            }

            /// Text that can be selected. What takes more than `most` can be scrolled. Returns where it ends.
            protected int Passage(string text, Font font, Color back, int x, int y, int wide, int most, int pad)
            {
                text = text.Replace("\r\n", "\n").Trim('\n');
                int tall = Tall(text, font, wide - 2 * pad);
                bool more = tall + 2 * pad > most;
                if (more) tall = most - 2 * pad;
                var under = new Panel { BackColor = back, Location = new Point(x, y), Size = new Size(wide, tall + 2 * pad) };
                under.Controls.Add(new Field { ReadOnly = true, BackColor = back, ForeColor = Ink, Font = font, TabStop = false,
                                               Bounds = new Rectangle(pad, pad, wide - pad - (more ? 0 : pad), tall),
                                               ScrollBars = more ? ScrollBars.Vertical : ScrollBars.None, Text = text.Replace("\n", "\r\n") });
                Controls.Add(under);
                return under.Bottom;
            }

            // Coming and going -----------------------------------------------------------------------------------------------------

            public bool IsFront { get { return Win.GetForegroundWindow() == Handle; } }

            protected void Come(int x, int y, bool keyboard)
            {
                Location = new Point(Math.Max(area.Left, Math.Min(x, area.Right - Width)),
                                     Math.Max(area.Top, Math.Min(y, area.Bottom - Height - Px(8))));
                if (!Visible) Show();
                Win.SetWindowPos(Handle, new IntPtr(-1), 0, 0, 0, 0, 0x13);         // above the others that are always on top, too
                if (keyboard) ToFront();
            }

            /// The next key goes to this window. Windows allows that only to a program that had the last input, which the shortcut is; without it
            /// one is made that does nothing else.
            public void ToFront() { ToFront(0); }

            void ToFront(int tries)
            {
                if (!Visible || IsFront) return;
                if (tries > 0) try { Hand.TakeTurn(); } catch (Refused) { }         // stopped, which only the shortcut follows
                Win.SetForegroundWindow(Handle);
                if (!IsFront && tries < 6) After(tries == 0 ? 1 : 50, () => ToFront(tries + 1));
            }

            protected static void After(int milliseconds, Action what)
            {
                var timer = new Timer { Interval = milliseconds };
                timer.Tick += delegate { timer.Dispose(); what(); };
                timer.Start();
            }

            /// The keyboard goes back to where it was.
            public virtual void Go()
            {
                if (!Visible || going) return;
                going = true;
                if (IsFront && Win.IsWindow(before)) Win.SetForegroundWindow(before);
                Hide();
                going = false;
            }

            /// What the owner types here is no input for another program, which the work would wait for.
            protected override void OnActivated(EventArgs e)
            {
                Desk.Terminal(0, Handle);
                base.OnActivated(e);
            }

            protected override void OnFormClosing(FormClosingEventArgs e)
            {
                if (e.CloseReason == CloseReason.UserClosing) { e.Cancel = true; Dismiss(); }
                base.OnFormClosing(e);
            }

            /// The owner does not want this window any more.
            protected abstract void Dismiss();

            protected override bool ProcessCmdKey(ref Message m, Keys key)
            {
                if (key != Keys.Escape) return base.ProcessCmdKey(ref m, key);
                Dismiss();
                return true;
            }

            protected override void OnPaint(PaintEventArgs e)
            {
                base.OnPaint(e);
                using (var edge = new Pen(Edge)) e.Graphics.DrawRectangle(edge, 0, 0, Width - 1, Height - 1);
            }

            [DllImport("user32.dll")] static extern IntPtr MonitorFromWindow(IntPtr window, uint other);
            [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr window, int which, ref int value, int size);
        }

        /// A text box that says what it is for while it is empty.
        class Field : TextBox
        {
            public string Hint = "";
            bool empty = true;

            public Field() { Multiline = true; BorderStyle = BorderStyle.None; }

            /// How high one row is.
            public int Row { get { return TextRenderer.MeasureText("A", Font).Height; } }
            public int Rows { get { return Win.SendMessageW(Handle, 0xBA, IntPtr.Zero, IntPtr.Zero).ToInt32(); } }

            protected override void OnHandleCreated(EventArgs e)
            {
                base.OnHandleCreated(e);
                Win.SendMessageW(Handle, 0xD3, new IntPtr(3), IntPtr.Zero);     // no margins, so that it stands in line with what is around it
            }

            protected override void OnTextChanged(EventArgs e)
            {
                if (empty != (TextLength == 0)) { empty = !empty; Invalidate(); }
                base.OnTextChanged(e);
            }

            protected override void WndProc(ref Message m)
            {
                base.WndProc(ref m);
                if (m.Msg != 15 || TextLength > 0) return;
                var room = new Rectangle((int)Font.Size / 5, 0, Width - (int)Font.Size / 5, Height);
                using (Graphics g = CreateGraphics())
                    TextRenderer.DrawText(g, Hint, Font, room, Soft,
                                          TextFormatFlags.EndEllipsis | TextFormatFlags.NoPrefix | TextFormatFlags.NoPadding);
            }
        }

        /// A button that shows clearly whether the keyboard is on it.
        class Press : Button
        {
            readonly bool bare, left;
            bool over;

            /// `bare` ones have no edge and never take the keyboard.
            public Press(string text, Font font, bool bare, bool left, Action what)
            {
                this.bare = bare;
                this.left = left;
                Text = text;
                Font = font;
                UseMnemonic = false;
                Cursor = Cursors.Hand;
                SetStyle(ControlStyles.Selectable, !bare);
                Click += delegate { what(); };
            }

            protected override void WndProc(ref Message m)
            {
                if (m.Msg == 0xF5) OnClick(EventArgs.Empty);            // pressed by a screen reader, also when it never takes the keyboard
                else base.WndProc(ref m);
            }

            protected override void OnMouseEnter(EventArgs e) { over = true; Invalidate(); base.OnMouseEnter(e); }
            protected override void OnMouseLeave(EventArgs e) { over = false; Invalidate(); base.OnMouseLeave(e); }

            protected override void OnPaint(PaintEventArgs e)
            {
                Graphics g = e.Graphics;
                g.Clear(Parent.BackColor);
                g.SmoothingMode = SmoothingMode.AntiAlias;
                float line = Focused ? Font.Size / 7 : 1, r = Font.Size * 0.8f;
                var box = new RectangleF(line / 2, line / 2, Width - 1 - line, Height - 1 - line);
                using (var path = new GraphicsPath())
                {
                    path.AddArc(box.Left, box.Top, r, r, 180, 90);
                    path.AddArc(box.Right - r, box.Top, r, r, 270, 90);
                    path.AddArc(box.Right - r, box.Bottom - r, r, r, 0, 90);
                    path.AddArc(box.Left, box.Bottom - r, r, r, 90, 90);
                    path.CloseFigure();
                    if (over) using (var fill = new SolidBrush(Strong ? SystemColors.Highlight : Quiet)) g.FillPath(fill, path);
                    if (!bare || Strong && over) using (var pen = new Pen(Focused ? Accent : Edge, line)) g.DrawPath(pen, path);
                }
                int pad = left ? (int)Font.Size : 0;
                TextFormatFlags how = TextFormatFlags.VerticalCenter | TextFormatFlags.NoPrefix;
                how |= left ? TextFormatFlags.WordBreak | TextFormatFlags.TextBoxControl | TextFormatFlags.EndEllipsis
                            : TextFormatFlags.HorizontalCenter;
                var room = new Rectangle(pad, 0, Width - 2 * pad, Height);
                TextRenderer.DrawText(g, Text, Font, room, over && Strong ? SystemColors.HighlightText : Accent, how);
            }
        }

        /// Where a request is written.
        class Writing : Pane
        {
            const int Most = 8;         // rows; a longer text moves inside
            Field box;
            string draft = "", kept = "";
            int at;                     // which of the earlier requests is shown; behind the last one it is the new one
            bool had;                   // the keyboard

            public void Open()
            {
                if (Visible) { ToFront(); return; }
                Begin();
                had = false;
                at = earlier.Count;
                Width = Wide(660);
                box = new Field { Hint = hint, AccessibleName = hint, Font = Face(17), ForeColor = Ink, BackColor = Back,
                                  Location = new Point(Px(44), Px(16)), Width = Width - Px(62), Text = draft };
                Controls.Add(box);
                Dot(box.Top + box.Row / 2 + 1);
                Fit();
                box.TextChanged += delegate { Fit(); };
                box.SelectionStart = box.TextLength;
                ActiveControl = box;
                Come(area.Left + (area.Width - Width) / 2, area.Top + area.Height / 5, true);
                Say("opened");
            }

            void Fit()
            {
                int rows = Math.Max(1, Math.Min(Most, box.Rows));
                if (box.Height == rows * box.Row + 2) return;
                box.Height = rows * box.Row + 2;
                Height = box.Bottom + Px(16);
                Win.SendMessageW(box.Handle, 0xB6, IntPtr.Zero, new IntPtr(-box.Rows));     // it moved up when it was still too small
                box.ScrollToCaret();
                Invalidate();
            }

            public override void Go()
            {
                if (!Visible) return;
                draft = box.Text;
                base.Go();
                Say("closed");
            }

            protected override void Dismiss() { Go(); }

            protected override void OnActivated(EventArgs e) { base.OnActivated(e); had |= IsFront; }

            /// A request that is not finished waits for the next time.
            protected override void OnDeactivate(EventArgs e)
            {
                base.OnDeactivate(e);
                if (had) Go();
            }

            protected override bool ProcessCmdKey(ref Message m, Keys key)
            {
                if (key == Keys.Enter) { Send(); return true; }
                if (key == (Keys.Shift | Keys.Enter)) { box.SelectedText = "\r\n"; return true; }
                if ((key == Keys.Up || key == Keys.Down) && Earlier(key == Keys.Up ? -1 : 1)) return true;
                return base.ProcessCmdKey(ref m, key);
            }

            void Send()
            {
                string said = box.Text.Replace("\r\n", "\n").Trim();
                box.Text = "";
                sent = Environment.TickCount;
                Go();
                if (said == "") return;
                earlier.Remove(said);
                earlier.Add(said);
                Say("said", said);
            }

            /// Between the rows of a long text first, then through the earlier requests. What was being written is kept.
            bool Earlier(int way)
            {
                int row = box.GetLineFromCharIndex(box.SelectionStart);
                if (way < 0 ? row > 0 : row < box.Rows - 1) return false;
                if (at + way < 0 || at + way > earlier.Count) return true;
                if (at == earlier.Count) kept = box.Text;
                at += way;
                box.Text = at == earlier.Count ? kept : earlier[at].Replace("\n", "\r\n");
                box.SelectionStart = box.TextLength;
                return true;
            }
        }

        /// A question, and what can be answered.
        class Asking : Pane
        {
            const int Rest = 700;       // so long a question takes no answer, because its reader may be in the middle of typing something else
            int number, since;
            bool open;
            Field box;

            public void Ask(int number, string text, string detail, string[] options, string[] labels, string other)
            {
                Begin();
                this.number = number;
                open = true;
                AccessibleName = text;
                Width = Wide(560);
                int left = Px(44), wide = Width - left - Px(22), y = Px(16), most = (int)(area.Height * 0.85) - 2 * y;
                Control first, answers = options.Length == 0 ? Line(wide, out first) : Buttons(options, labels, other, wide, most / 2, out first);
                // The buttons are always in view, however long the rest is.
                most -= answers.Height + Px(20);
                bool more = detail.Trim() != "";
                Dot(y + Px(12));
                y = Passage(text, Face(16, true), Back, left, y, wide, more ? most / 2 : most, 0) + Px(12);
                if (more) y = Passage(detail, Face(14), Quiet, left, y, wide, Math.Max(Px(60), most - (y - Px(28))), Px(10)) + Px(14);
                answers.Location = new Point(left, y);
                Controls.Add(answers);
                Height = answers.Bottom + Px(18);
                since = Environment.TickCount;
                // The owner may be typing in another program right now, and those keys are not meant for this window. A click or the shortcut brings
                // the keyboard here.
                bool typing = Air.Owner.Idle() < 1 && Air.Owner.Idle() < unchecked(Environment.TickCount - sent) / 1000.0 - 0.3;
                ActiveControl = first;
                Come(area.Left + (area.Width - Width) / 2, area.Top + area.Height / 4, !typing);
            }

            Panel Line(int wide, out Control first)
            {
                box = new Field { Font = Face(15), ForeColor = Ink, BackColor = Back, Location = new Point(Px(10), Px(7)), Width = wide - Px(20) };
                first = box;
                box.Height = box.Row + 2;
                var under = new Panel { Size = new Size(wide, box.Height + Px(14)) };
                under.Paint += delegate(object _, PaintEventArgs e)
                {
                    using (var edge = new Pen(Accent)) e.Graphics.DrawRectangle(edge, 0, 0, under.Width - 1, under.Height - 1);
                };
                under.Controls.Add(box);
                return under;
            }

            /// Beside each other from the right, or below each other when they are long. The one that is safe has the keyboard.
            Panel Buttons(string[] options, string[] labels, string other, int wide, int most, out Control first)
            {
                Font font = Face(14);
                int[] wants = labels.Select(l => TextRenderer.MeasureText(l, font, Size.Empty, TextFormatFlags.NoPrefix).Width + Px(34)).ToArray();
                bool below = wants.Sum() + (wants.Length - 1) * Px(10) > wide;
                var under = new Panel { Width = wide };
                int x = wide, y = 0, room = wide;
                if (below && Heights(labels, font, wide).Sum() > most)
                {
                    under.AutoScroll = true;
                    room -= SystemInformation.VerticalScrollBarWidth + Px(4);
                }
                int[] heights = Heights(labels, font, room);
                box = null;
                first = null;
                for (int i = 0; i < options.Length; i++)
                {
                    string value = options[i];
                    var button = new Press(labels[i], font, false, below, () => Reply(value));
                    button.TabIndex = i;
                    button.Size = below ? new Size(room, heights[i] - Px(6)) : new Size(wants[i], Px(34));
                    if (below) { button.Location = new Point(0, y); y += heights[i]; }
                    else button.Location = new Point(wide - wants.Skip(i).Sum() - (options.Length - 1 - i) * Px(10), 0);
                    under.Controls.Add(button);
                    if (value == other || first == null) first = button;
                }
                under.Height = below ? Math.Min(y, most) : Px(34);
                return under;
            }

            int[] Heights(string[] labels, Font font, int wide)
            {
                return labels.Select(l => Math.Min(Tall(l, font, wide - 2 * (int)font.Size), 3 * font.Height) + Px(20)).ToArray();
            }

            /// "" when there is none.
            void Reply(string value)
            {
                if (!open || unchecked(Environment.TickCount - since) < Rest) return;
                Go();
                Say("answered", value, number);
            }

            public override void Go() { open = false; base.Go(); }

            protected override void Dismiss() { Reply(""); }

            protected override bool ProcessCmdKey(ref Message m, Keys key)
            {
                if (key != Keys.Enter || box == null) return base.ProcessCmdKey(ref m, key);
                Reply(box.Text.Trim());
                return true;
            }
        }

        /// An answer: it can be read, selected and copied, and never takes the keyboard by itself.
        class Telling : Pane
        {
            readonly List<string> filled = new List<string>();      // the lines that are shown, to change only what is new
            readonly List<int> starts = new List<int>();            // where each of them begins
            RichTextBox text;
            Panel under;
            Press copy;
            int number = -1, closed = -1;
            Point? place;               // where the owner has put it

            public void Tell(Map q)
            {
                if (q.Int("number") == closed) return;              // the owner has seen enough of it
                string[] words = q.List("labels").Select(Convert.ToString).ToArray();       // copy, copied, close
                if (q.Int("number") != number || !Visible) Make(q.Text("title"), words[2]);
                number = q.Int("number");
                Write(q.List("lines").Cast<object[]>().ToList());
                foreach (Control old in under.Controls.Cast<Control>().ToList()) old.Dispose();
                under.Height = 0;
                if (!q.Flag("more"))
                {
                    int x = under.Width;
                    foreach (object[] file in q.List("files").Cast<object[]>().Take(2))
                    {
                        string path = Convert.ToString(file[1]);
                        x = Beside(new Press(Convert.ToString(file[0]), Face(14), false, false, () => Say("open", path, number)), x);
                    }
                    copy = new Press(words[0], Face(14), false, false, () => Copy(words[0], words[1]));
                    Beside(copy, x);
                    under.Height = Px(48);
                }
                Fit();
            }

            void Make(string title, string close)
            {
                Begin();
                filled.Clear();
                starts.Clear();
                Width = Wide(520);
                AccessibleName = title;
                Dot(Px(27));
                var cross = new Press("×", Face(20), true, false, Dismiss) { AccessibleName = close };
                cross.SetBounds(Width - Px(44), Px(10), Px(34), Px(34));
                var head = new Label { Text = title, Font = Face(14, true), ForeColor = Soft, UseMnemonic = false, AutoEllipsis = true,
                                       Bounds = new Rectangle(Px(41), Px(17), Width - Px(90), Px(22)) };
                head.MouseDown += delegate { Drag(); };
                MouseDown += delegate { Drag(); };
                text = new RichTextBox { ReadOnly = true, BorderStyle = BorderStyle.None, BackColor = Back, ForeColor = Ink, Font = Face(15),
                                         TabStop = false, AccessibleName = title, ScrollBars = RichTextBoxScrollBars.Vertical };
                text.SetBounds(Px(44), Px(46), Width - Px(60), Px(24));
                text.LinkClicked += delegate(object _, LinkClickedEventArgs e) { Say("open", e.LinkText, number); };
                under = new Panel { Width = Width - Px(66), Left = Px(44) };
                Controls.AddRange(new Control[] { cross, head, text, under });
            }

            int Beside(Press button, int right)
            {
                int wide = Math.Min(TextRenderer.MeasureText(button.Text, button.Font, Size.Empty, TextFormatFlags.NoPrefix).Width + Px(30), Px(240));
                button.SetBounds(right - wide, Px(12), wide, Px(32));
                button.TabStop = false;
                under.Controls.Add(button);
                return right - wide - Px(10);
            }

            /// A line is a list of [words, look].
            void Write(List<object[]> lines)
            {
                var fresh = lines.Select(l => string.Join("\u0001", l.Cast<object[]>().SelectMany(p => p).Select(Convert.ToString))).ToList();
                int same = 0;
                while (same < fresh.Count && same < filled.Count && fresh[same] == filled[same]) same++;
                if (same == fresh.Count && same == filled.Count) return;
                Point seen = Point.Empty;
                SendMessageW(text.Handle, 0x4DD, IntPtr.Zero, ref seen);
                Win.SendMessageW(text.Handle, 0x0B, IntPtr.Zero, IntPtr.Zero);
                text.ReadOnly = false;                  // or nothing can be taken out of it
                text.Select(same < starts.Count ? starts[same] : text.TextLength, text.TextLength);
                text.SelectedText = "";
                starts.RemoveRange(Math.Min(same, starts.Count), starts.Count - Math.Min(same, starts.Count));
                for (int i = same; i < lines.Count; i++)
                {
                    starts.Add(text.TextLength);
                    if (i > 0) Append("\n", "");
                    object[][] parts = lines[i].Cast<object[]>().ToArray();
                    bool item = parts.Length > 0 && Convert.ToString(parts[0][1]) == "item";
                    int room = item ? Px(4 + 6 * Convert.ToString(parts[0][0]).Length) : 0;       // for the sign of a list and the tab behind it
                    text.SelectionHangingIndent = room;
                    text.SelectionTabs = item ? new[] { room } : new int[0];
                    if (parts.Length == 0) Append("", "gap");
                    foreach (object[] part in parts) Append(Convert.ToString(part[0]), Convert.ToString(part[1]));
                }
                text.ReadOnly = true;
                filled.Clear();
                filled.AddRange(fresh);
                text.Select(0, 0);
                SendMessageW(text.Handle, 0x4DE, IntPtr.Zero, ref seen);
                Win.SendMessageW(text.Handle, 0x0B, new IntPtr(1), IntPtr.Zero);
                text.Invalidate();
            }

            void Append(string words, string look)
            {
                text.Select(text.TextLength, 0);
                text.SelectionFont = look == "code" ? Face(13, false, "Consolas") : look == "gap" ? Face(7) : Face(15, look == "bold");
                text.SelectionColor = look == "dim" || look == "item" ? Soft : Ink;
                if (words != "") text.SelectedText = words;
            }

            void Fit()
            {
                int top = text.GetPositionFromCharIndex(0).Y, most = (int)(area.Height * 0.6);
                int tall = text.GetPositionFromCharIndex(text.TextLength).Y - top + Face(15).Height + 2;
                if (tall > most)
                {
                    // The window ends between two rows, not in the middle of one.
                    for (int row = 1, end = 0; end <= most; row++)
                    {
                        tall = end;
                        end = text.GetPositionFromCharIndex(text.GetFirstCharIndexFromLine(row)).Y - top;
                    }
                }
                text.Height = tall;
                under.Top = text.Bottom;
                Height = under.Bottom + Px(under.Height == 0 ? 18 : 10);
                Invalidate();
                Point to = place ?? new Point(area.Right - Width - Px(24), area.Top + area.Height / 8);
                Come(to.X, to.Y, false);
            }

            void Copy(string label, string done)
            {
                string words = text.SelectionLength > 0 ? text.SelectedText : text.Text;
                try { Clipboard.SetDataObject(words.Replace("\n", "\r\n"), true, 5, 60); }
                catch (ExternalException) { return; }           // another program holds the clipboard; the button goes on saying that it can copy
                Press pressed = copy;
                pressed.Text = done;
                After(1500, () => { if (!pressed.IsDisposed) pressed.Text = label; });
            }

            void Drag()
            {
                ReleaseCapture();
                Win.SendMessageW(Handle, 0xA1, new IntPtr(2), IntPtr.Zero);
                place = Location;
            }

            protected override void Dismiss() { closed = number; Go(); }

            protected override bool ProcessCmdKey(ref Message m, Keys key)
            {
                if (key != (Keys.Control | Keys.C) || text.SelectionLength > 0 || copy == null) return base.ProcessCmdKey(ref m, key);
                copy.PerformClick();
                return true;
            }

            protected override void WndProc(ref Message m)
            {
                if (m.Msg == 0x21)
                {
                    // Only a click into the text brings the keyboard here. After the others it is still in the owner's program, ready to paste.
                    if (!text.Bounds.Contains(PointToClient(Cursor.Position))) { m.Result = new IntPtr(3); return; }
                    IntPtr now = Win.GetForegroundWindow();
                    if (!Desk.IsOurs(now)) before = now;
                }
                base.WndProc(ref m);
            }

            [DllImport("user32.dll")] static extern bool ReleaseCapture();
            [DllImport("user32.dll")] static extern IntPtr SendMessageW(IntPtr window, uint message, IntPtr a, ref Point b);
        }
    }
}
