// What the owner sees of Sky on Windows: a small panel to speak or type tasks, pause and cancel, and Sky's own pointer.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.Threading;
using System.Windows.Forms;

namespace LalSky
{
    /// What the panel needs from this computer besides the screen work; tests supply their own.
    public interface IHere
    {
        void Dress(IntPtr window);                    // round corners, and invisible in the pictures Sky takes
        void Panel(IntPtr window, Rectangle place);   // where the panel is, so Sky never presses it
        void Note();                                  // remember the window in front
        void Connected();                             // the window that asked for the password is no longer needed
        void GiveBack();                              // and return to it after typing in the panel
        bool Hotkey(IntPtr window);                   // Ctrl+Alt+Space
        void Open(Action<byte[]> sound, Action<string> broken);  // the microphone, until Shut
        void Shut();
    }

    static class Look
    {
        public static readonly Color Back = Color.FromArgb(24, 26, 32), Field = Color.FromArgb(38, 41, 50), Text = Color.FromArgb(240, 242, 246),
            Quiet = Color.FromArgb(160, 167, 180), Blue = Color.FromArgb(64, 132, 255), Amber = Color.FromArgb(255, 184, 48), Red = Color.FromArgb(232, 72, 72),
            Green = Color.FromArgb(56, 178, 108), Plain = Color.FromArgb(58, 62, 74), Dark = Color.FromArgb(24, 26, 32);

        public static GraphicsPath Round(RectangleF r, float radius)
        {
            var p = new GraphicsPath(); float d = Math.Min(radius * 2, Math.Min(r.Width, r.Height));
            p.AddArc(r.X, r.Y, d, d, 180, 90); p.AddArc(r.Right - d, r.Y, d, d, 270, 90);
            p.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90); p.AddArc(r.X, r.Bottom - d, d, d, 90, 90); p.CloseFigure();
            return p;
        }

        /// Sky's pointer. Its tip is at (14, 14) times the scale.
        public static Bitmap Pointer(float s, bool pressing, bool paused)
        {
            var image = new Bitmap((int)(110 * s), (int)(64 * s), PixelFormat.Format32bppPArgb);
            Color color = paused ? Amber : Blue;
            using (Graphics g = Graphics.FromImage(image)) using (var fill = new SolidBrush(color)) using (var edge = new Pen(Color.White, 2.2f))
            using (var font = new Font("Segoe UI", 12, FontStyle.Bold, GraphicsUnit.Pixel)) using (var ink = new SolidBrush(paused ? Dark : Color.White))
            {
                g.SmoothingMode = SmoothingMode.AntiAlias; g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit; g.ScaleTransform(s, s);
                if (pressing) using (var ring = new Pen(Color.FromArgb(200, color), 3)) g.DrawEllipse(ring, 3, 3, 22, 22);
                edge.LineJoin = LineJoin.Round;
                var arrow = new[] { new PointF(14, 14), new PointF(14, 38), new PointF(20.5f, 32), new PointF(30, 31) };
                g.FillPolygon(fill, arrow); g.DrawPolygon(edge, arrow);
                string label = paused ? "Paused" : "Sky"; float wide = g.MeasureString(label, font).Width + 10;
                using (GraphicsPath pill = Round(new RectangleF(30, 38, wide, 21), 10)) { g.FillPath(fill, pill); g.DrawPath(edge, pill); }
                g.DrawString(label, font, ink, 35, 40.5f);
            }
            return image;
        }
    }

    /// A flat button that never takes the keyboard away from the program being used.
    class Chip : Control
    {
        public Color Color = Look.Plain, Ink = Look.Text; public bool Circle, Microphone; public double Level; bool over;

        /// On the way down, not up: pausing and cancelling should not wait, and two quick presses are two presses.
        public event Action Pressed = delegate { };
        protected override void OnMouseDown(MouseEventArgs e) { base.OnMouseDown(e); if (e.Button == MouseButtons.Left) Pressed(); }

        public Chip()
        {
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint | ControlStyles.ResizeRedraw, true);
            SetStyle(ControlStyles.Selectable | ControlStyles.StandardDoubleClick, false); Cursor = Cursors.Hand; AccessibleRole = AccessibleRole.PushButton;
        }

        public void Set(string text, Color color, Color ink) { if (Text == text && Color == color) return; Text = text; AccessibleName = text; Color = color; Ink = ink; Invalidate(); }
        protected override void OnMouseEnter(EventArgs e) { over = true; Invalidate(); base.OnMouseEnter(e); }
        protected override void OnMouseLeave(EventArgs e) { over = false; Invalidate(); base.OnMouseLeave(e); }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics; g.SmoothingMode = SmoothingMode.AntiAlias; g.Clear(Look.Back);
            var area = new RectangleF(0.5f, 0.5f, Width - 1.5f, Height - 1.5f);
            if (Circle)
            {
                // The ring grows with the voice, so that its owner sees at once whether Sky hears anything.
                float ring = Height * 0.12f, grow = (float)(ring * (1 - Level));
                using (var glow = new SolidBrush(Color.FromArgb(110, Color))) if (Level > 0.02) g.FillEllipse(glow, area.X + grow, area.Y + grow, area.Width - 2 * grow, area.Height - 2 * grow);
                area.Inflate(-ring, -ring);
            }
            using (GraphicsPath shape = Look.Round(area, Circle ? Height : Height * 0.25f)) using (var fill = new SolidBrush(over ? ControlPaint.Light(Color, 0.25f) : Color)) g.FillPath(fill, shape);
            if (Microphone)
            {
                float u = Height / 40f; g.ScaleTransform(u, u);
                using (var ink = new SolidBrush(Ink)) using (var line = new Pen(Ink, 2.2f)) using (GraphicsPath body = Look.Round(new RectangleF(16, 9, 8, 14), 4))
                { g.FillPath(ink, body); g.DrawArc(line, 12, 13, 16, 14, 0, 180); g.DrawLine(line, 20, 27, 20, 31); }
            }
            else using (var ink = new SolidBrush(Ink)) using (var middle = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
                g.DrawString(Text, Font, ink, new RectangleF(0, 0, Width, Height), middle);
        }
    }

    public class Widget : Form
    {
        enum Stage { Connecting, Ready, Confirm, Working, Asking, Question, Closed }

        readonly Client client; readonly IHere here; readonly string language, server;
        readonly TextBox field = new TextBox(); readonly Label status = new Label(), step = new Label();
        readonly Chip microphone = new Chip(), close = new Chip(), left = new Chip(), right = new Chip(), allow = new Chip(), refuse = new Chip();
        readonly System.Windows.Forms.Timer second = new System.Windows.Forms.Timer(), often = new System.Windows.Forms.Timer();
        Stage stage = Stage.Connecting; bool listening, filling, paused, placed, later, partly; int count, sentence, waiting; float s = 1; string doing = "", said = "", live = ""; Point grip; Ear ear = new Ear();

        public Widget(Client client, IHere here, string language, string server)
        {
            this.client = client; this.here = here; this.language = language; this.server = server;
            Text = "Sky"; FormBorderStyle = FormBorderStyle.None; ShowInTaskbar = true; TopMost = true; StartPosition = FormStartPosition.Manual; BackColor = Look.Back;
            AutoScaleMode = AutoScaleMode.None; DoubleBuffered = true;
            using (Graphics g = CreateGraphics()) s = Math.Max(1, g.DpiX / 96);
            var normal = new Font("Segoe UI", 14 * s, GraphicsUnit.Pixel); var strong = new Font("Segoe UI", 15 * s, FontStyle.Bold, GraphicsUnit.Pixel);
            Font = normal; allow.Font = refuse.Font = left.Font = right.Font = strong; status.Font = strong; step.Font = normal;
            field.BorderStyle = BorderStyle.None; field.BackColor = Look.Field; field.ForeColor = Look.Text; field.Font = new Font("Segoe UI", 16 * s, GraphicsUnit.Pixel);
            field.AccessibleName = "Task for Sky"; field.MaxLength = 4000;
            status.ForeColor = Look.Text; step.ForeColor = Look.Quiet; status.UseMnemonic = step.UseMnemonic = false; status.AutoSize = step.AutoSize = false;
            microphone.Circle = microphone.Microphone = true; close.Set("\u00d7", Look.Back, Look.Quiet); close.AccessibleName = "Close Sky";
            close.Font = new Font("Segoe UI", 20 * s, GraphicsUnit.Pixel);
            Controls.AddRange(new Control[] { field, status, step, microphone, close, allow, refuse, left, right });

            microphone.Pressed += delegate { Microphone(); }; close.Pressed += delegate { Close(); };
            left.Pressed += delegate { Proceed(); }; right.Pressed += delegate { Cancel(); };
            allow.Pressed += delegate { Permit(true); }; refuse.Pressed += delegate { Permit(false); };
            // The panel never takes the keyboard by itself; clicking the text field asks for it.
            field.MouseDown += delegate { Halt(); Activate(); field.Focus(); };
            field.TextChanged += delegate { if (!filling) Halt(); };
            field.KeyDown += delegate(object o, KeyEventArgs e)
            {
                if (e.KeyCode == Keys.Return) { e.SuppressKeyPress = true; Submit(); }
                else if (e.KeyCode == Keys.Escape) { e.SuppressKeyPress = true; Cancel(); }
            };
            foreach (Control c in new Control[] { this, status, step })
            {
                c.MouseDown += delegate(object o, MouseEventArgs e) { grip = Cursor.Position; };
                c.MouseMove += delegate(object o, MouseEventArgs e)
                {
                    if (e.Button != MouseButtons.Left) return;
                    Point now = Cursor.Position; Location = new Point(Left + now.X - grip.X, Top + now.Y - grip.Y); grip = now;
                };
            }
            second.Interval = 1000; second.Tick += delegate { Tick(); };
            often.Interval = 250; often.Tick += delegate { here.Note(); };
            client.Seen = delegate(Map e) { Later(delegate { Event(e); }); };
            Render();
        }

        protected override bool ShowWithoutActivation { get { return true; } }
        protected override CreateParams CreateParams { get { CreateParams p = base.CreateParams; p.ExStyle |= 0x08000000 | 8; return p; } }

        void Later(Action what) { try { if (IsHandleCreated && !IsDisposed) BeginInvoke(what); } catch (InvalidOperationException) { } }

        protected override void OnShown(EventArgs e)
        {
            base.OnShown(e); here.Dress(Handle);
            try { Win.SendMessageW(field.Handle, 0x1501, new IntPtr(1), "Say or type a task"); } catch (Exception) { }  // grey hint text
            if (!here.Hotkey(Handle)) said = "Ctrl+Alt+Space is used by another program; click the microphone instead.";
            often.Start();
            var wait = new Thread(delegate() { client.Ready.WaitOne(); Later(delegate { if (client.Closed) Lost(); else { here.Connected(); stage = Stage.Ready; Render(); } }); });
            wait.IsBackground = true; wait.Start(); Render();
        }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            listening = false; here.Shut(); client.Stop(); often.Stop(); second.Stop(); base.OnFormClosing(e);
        }

        protected override void WndProc(ref Message m) { if (m.Msg == 0x312) Microphone(); base.WndProc(ref m); }

        // Speaking ------------------------------------------------------------------

        /// One press opens the microphone and it stays open: every sentence is understood when its speaker pauses. Another press closes it.
        public void Microphone()
        {
            if (listening) { listening = false; here.Shut(); ear.End(); live = ""; Render(); return; }
            if (stage == Stage.Connecting || stage == Stage.Closed) return;
            said = live = ""; var mine = ear = new Ear(); mine.Said = Sentence; listening = true;
            // An empty request loads the recogniser, so that the first sentence is not slower than the others.
            Hear(new byte[0], false, 0);
            try
            {
                here.Open(delegate(byte[] sound) { Later(delegate { if (listening && ear == mine) Sound(sound); }); },
                    delegate(string problem) { Later(delegate { if (ear == mine) Broken(problem); }); });
            }
            catch (Exception error) { Broken(error.Message); }
            Render();
        }

        void Broken(string problem) { listening = false; here.Shut(); live = ""; said = problem + ". Check Settings > Privacy > Microphone."; Render(); }

        void Sound(byte[] sound)
        {
            bool before = ear.Speaking; ear.Quick = client.Working && stage != Stage.Question; ear.Feed(sound);
            microphone.Level = ear.Level; microphone.Invalidate();
            if (ear.Frames >= 150 && ear.Nothing == ear.Frames && said.Length == 0) { said = "Your microphone sends no sound. Is it muted, or is another one selected in Windows?"; Render(); }
            else if (ear.Speaking != before) Render();
        }

        void Hear(byte[] sound, bool whole, int number)
        {
            client.Send(new Map().With("cmd", "hear").With("lang", language).With("pcm", Convert.ToBase64String(sound)).With("part", !whole).With("id", number));
        }

        void Sentence(byte[] sound, bool whole)
        {
            // While someone still speaks, one request at a time shows the words so far.
            if (!whole) { if (!partly && waiting == 0) { partly = true; Hear(sound, false, sentence); } return; }
            Hear(sound, true, sentence++); waiting++; Render();
        }

        void Words(Map e)
        {
            string text = e.Text("text").Trim();
            if (e.Text("part") == "True")
            {
                partly = false;
                if (e.Int("id") == sentence && ear.Speaking && listening) { live = text; Render(); }
                return;
            }
            waiting = Math.Max(0, waiting - 1); live = "";
            Understood(text, e.Text("problem")); Render();
        }

        static bool Any(string plain, params string[] words) { return Array.IndexOf(words, plain) >= 0; }

        void Understood(string text, string problem)
        {
            bool busy = client.Working;
            foreach (string name in new[] { "hey sky", "ok sky", "okay sky", "sky" })
                if (text.StartsWith(name, StringComparison.OrdinalIgnoreCase) && (text.Length == name.Length || !char.IsLetterOrDigit(text[name.Length])))
                { text = text.Substring(name.Length).TrimStart(' ', ',', '.', '!', '?'); break; }
            string plain = text.Trim(' ', '.', ',', '!', '?').ToLowerInvariant();
            // A noise is not worth a message, but a broken recogniser is.
            if (plain.Length == 0) { if (problem.Length > 0 && !Any(problem, "quiet", "short", "loaded")) said = "I could not understand: " + Short(problem, 160); return; }
            bool end = Any(plain, "stop", "cancel", "stop it", "cancel it", "cancel that", "stop that", "never mind", "para", "cancela");
            if (end && (busy || stage == Stage.Confirm)) { Cancel(); return; }
            // A quiet "stop" is sometimes understood as "so"; waiting is the safe side.
            if (plain == "so") { if (busy && stage != Stage.Question) Hold(true); else Halt(); return; }
            if (busy && Any(plain, "pause", "wait", "hold on", "pausa", "espera")) { Hold(true); return; }
            if (busy && Any(plain, "continue", "resume", "go on", "contin\u00faa", "sigue")) { Hold(false); return; }
            // Speech may refuse, but permission is never given by voice.
            if (stage == Stage.Asking) { if (Any(plain, "no", "don't", "don't allow", "do not allow")) Permit(false); else said = "Please answer with the buttons."; return; }
            if (stage == Stage.Confirm && Any(plain, "start", "start now", "go", "go ahead", "do it", "yes")) { Submit(); return; }
            if (Any(plain, "uh", "um", "hmm", "mm", "oh", "ah", "huh", "you", "thank you", "thanks") || end) return;
            if (stage == Stage.Question) { Fill(Joined(text)); Count(); return; }
            if (busy) { Fill(text); later = true; said = "Kept for when this is done: " + Short(text, 120); return; }
            if (stage == Stage.Ready && Any(plain, "yes", "yeah", "yep", "no", "okay", "ok", "right", "start", "go")) return;
            // More words before the start belong to the same task. A text being corrected by hand is not started by itself.
            bool alone = stage == Stage.Ready || count > 0; Fill(Joined(text)); stage = Stage.Confirm; said = "";
            if (alone) Count();
        }

        string Joined(string text) { string have = field.Text.Trim(); return (stage == Stage.Confirm || stage == Stage.Question) && have.Length > 0 ? have + " " + text : text; }

        void Count() { count = 3; second.Stop(); second.Start(); }

        void Fill(string text) { filling = true; field.Text = text; field.SelectionStart = text.Length; filling = false; }

        void Tick()
        {
            // It waits while its owner is still speaking.
            if ((stage == Stage.Confirm || stage == Stage.Question) && count > 0) { if (ear.Speaking && listening || waiting > 0) return; if (--count == 0) Submit(); else Render(); }
            else second.Stop();
        }

        /// Touching the text stops the countdown, so that it can be corrected in peace.
        void Halt() { if (count > 0) { count = 0; second.Stop(); Render(); } }

        // Tasks -----------------------------------------------------------------------

        void Submit()
        {
            string text = field.Text.Trim();
            if (text.Length == 0) return;
            count = 0; second.Stop(); later = false;
            if (stage == Stage.Question) { Fill(""); stage = Stage.Working; here.GiveBack(); client.Reply(text); Render(); return; }
            if (stage != Stage.Ready && stage != Stage.Confirm) { said = "Sky is still busy. Cancel first, or wait."; Render(); return; }
            Fill(""); said = ""; doing = "Thinking about: " + text; stage = Stage.Working; paused = false;
            here.GiveBack(); client.Task(text); Render();
        }

        void Proceed()
        {
            if (stage == Stage.Confirm) Submit();
            else if (client.Working) Hold(!paused);
        }

        void Hold(bool on) { paused = on; client.Pause(on); Render(); }

        void Permit(bool yes) { if (stage != Stage.Asking) return; stage = Stage.Working; doing = yes ? "Allowed once." : "Not allowed."; client.Reply(yes); Render(); }

        public void Cancel()
        {
            second.Stop(); count = 0; said = "";
            if (client.Working) { later = false; Fill(""); doing = "Stopping..."; paused = false; client.Stop(); }
            else if (stage == Stage.Confirm) { stage = Stage.Ready; Fill(""); }
            Render();
        }

        void Lost()
        {
            stage = Stage.Closed; second.Stop(); listening = false; here.Shut();
            said = "No connection to " + server + ". Check that it is on and that Tailscale says Connected, then open Sky again."; Render();
        }

        static string Short(string text, int most) { text = string.Join(" ", text.Split((char[])null, StringSplitOptions.RemoveEmptyEntries)); return text.Length > most ? text.Substring(0, most) + "..." : text; }

        void Event(Map e)
        {
            string kind = e.Text("type");
            if (kind == "heard") { Words(e); return; }
            if (kind == "closed") { Lost(); return; }
            if (kind == "fatal") said = Short(e.Text("text"), 220);
            else if (kind == "action") { doing = "Step " + e.Text("step") + ": " + Short(e.Text("thought").Length > 0 ? e.Text("thought") : e.Text("action").Replace('_', ' '), 150); said = ""; }
            else if (kind == "status") doing = Short(e.Text("text"), 150);
            else if (kind == "approval") { stage = Stage.Asking; doing = Short(e.Text("text"), 260); said = ""; }
            else if (kind == "question") { stage = Stage.Question; doing = Short(e.Text("text"), 260); said = ""; }
            else if (kind == "finished")
            {
                string outcome = e.Text("outcome"); stage = Stage.Ready; paused = false;
                said = (outcome == "completed" ? "Done. " : outcome == "stopped" ? "Cancelled. " : outcome == "unconfirmed" ? "Finished, but not confirmed. " : "Not finished. ")
                    + (outcome == "stopped" ? "" : Short(e.Text("answer"), 260));
                // Said while Sky was busy, so it may have been meant for someone else: it is offered, never started by itself.
                if (later && field.Text.Trim().Length > 0) { stage = Stage.Confirm; count = 0; } later = false;
            }
            else return;
            Render();
        }

        // Appearance --------------------------------------------------------------------

        int P(double logical) { return (int)Math.Round(logical * s); }

        void Render()
        {
            string head, more = said; bool busy = client.Working && stage != Stage.Closed; Color dot = Look.Green;
            bool talking = listening && ear.Speaking;
            if (stage == Stage.Connecting) { head = "Connecting to " + server; more = "If it asks for a password, type it in the other window."; dot = Look.Amber; }
            else if (stage == Stage.Closed) { head = "Not connected"; dot = Look.Red; }
            else if (stage == Stage.Confirm) { head = count == 0 ? "Start this?" : talking || waiting > 0 ? "Listening..." : "Starting in " + count + "..."; more = count == 0 ? (said + "\nSay \u201cstart\u201d or press Start now.").Trim() : "Keep talking to add to it, say \u201ccancel\u201d, or click the text to correct it."; dot = Look.Blue; }
            else if (stage == Stage.Asking) { head = "Allow this once?"; more = doing; dot = Look.Amber; }
            else if (stage == Stage.Question) { head = count > 0 && !talking && waiting == 0 ? "Answering in " + count + "..." : "Sky asks"; more = doing + (said.Length > 0 ? "\n" + said : ""); dot = Look.Amber; }
            else if (busy) { head = paused ? "Paused" : "Sky is working"; more = doing + (said.Length > 0 ? "\n" + said : ""); dot = paused ? Look.Amber : Look.Blue; }
            else if (listening) { head = talking ? "Listening..." : waiting > 0 ? "One moment..." : "Listening: just talk"; dot = Look.Red; if (more.Length == 0) more = "Say a task. Click the microphone to stop listening."; }
            else { head = "Ready"; if (more.Length == 0) more = "Click the microphone once (or Ctrl+Alt+Space), then just talk."; }
            if (talking && live.Length > 0) more = (stage == Stage.Ready ? "" : more + "\n") + "\u201c" + Short(live, 200) + "\u201d";

            const int wide = 420; int y = P(12);
            microphone.Set(listening ? "Stop listening" : "Start listening", listening ? Look.Red : Look.Blue, Color.White); if (!listening) microphone.Level = 0;
            close.SetBounds(P(wide - 36), P(6), P(30), P(30));
            status.SetBounds(P(32), y, P(wide - 72), P(22)); status.Text = head; y += P(24);
            int tall = more.Length == 0 ? 0 : TextRenderer.MeasureText(more, step.Font, new Size(P(wide - 40), 0), TextFormatFlags.WordBreak | TextFormatFlags.NoPrefix).Height + P(4);
            step.SetBounds(P(14), y, P(wide - 28), tall); step.Text = more; y += tall + P(8);

            bool ask = stage == Stage.Asking, two = busy || stage == Stage.Confirm; int half = P((wide - 36) / 2.0);
            allow.Visible = refuse.Visible = ask;
            if (ask)
            {
                allow.SetBounds(P(12), y, half, P(42)); allow.Set("Allow once", Look.Green, Color.White);
                refuse.SetBounds(P(24) + half, y, half, P(42)); refuse.Set("Don't allow", Look.Plain, Look.Text); y += P(50);
            }
            left.Visible = two && !ask; right.Visible = two;
            if (two)
            {
                left.SetBounds(P(12), y, half, P(46));
                if (busy) left.Set(paused ? "Continue" : "Pause", paused ? Look.Green : Look.Amber, paused ? Color.White : Look.Dark);
                else left.Set("Start now", Look.Green, Color.White);
                if (ask) right.SetBounds(P(12), y, P(wide - 24), P(46)); else right.SetBounds(P(24) + half, y, half, P(46));
                right.Set(busy ? "Cancel task" : "Cancel", Look.Red, Color.White); y += P(54);
            }
            lamp = dot;
            // It grows upwards and everything to press is measured from the bottom, so nothing moves away under the mouse.
            row = y; microphone.SetBounds(P(9), y - P(3), P(48), P(48)); field.SetBounds(P(76), y + P(21) - field.Height / 2, P(wide - 76 - 26), field.Height); y += P(50);
            Rectangle work = Screen.FromPoint(placed ? new Point(Left + Width / 2, Top + Height / 2) : Cursor.Position).WorkingArea; int height = y + P(4);
            int x = placed ? Left : work.X + (work.Width - P(wide)) / 2, top = placed ? Bottom - height : work.Bottom - height - P(16);
            SetBounds(x, Math.Max(work.Y, top), P(wide), height); placed = true; Invalidate();
            if (IsHandleCreated) here.Panel(Handle, Bounds);
        }

        Color lamp = Look.Amber; int row;
        protected override void OnMove(EventArgs e) { base.OnMove(e); if (placed && IsHandleCreated) here.Panel(Handle, Bounds); }

        protected override void OnPaint(PaintEventArgs e)
        {
            base.OnPaint(e); Graphics g = e.Graphics; g.SmoothingMode = SmoothingMode.AntiAlias;
            using (var fill = new SolidBrush(Look.Field)) using (GraphicsPath box = Look.Round(new RectangleF(P(62), row, P(420 - 62 - 12), P(42)), P(10))) g.FillPath(fill, box);
            using (var fill = new SolidBrush(lamp)) g.FillEllipse(fill, P(16), P(18), P(10), P(10));
            using (var edge = new Pen(Look.Plain)) g.DrawRectangle(edge, 0, 0, Width - 1, Height - 1);
        }
    }

    /// Sky's pointer on the screen: a picture that lets every click through and never moves the owner's mouse.
    class Pointer : Form
    {
        IntPtr window; Bitmap normal, pressing, paused; readonly float s; Point at; bool shown, held;

        public Pointer()
        {
            FormBorderStyle = FormBorderStyle.None; ShowInTaskbar = false; StartPosition = FormStartPosition.Manual;
            using (Graphics g = Graphics.FromHwnd(IntPtr.Zero)) s = Math.Max(1, g.DpiX / 96);
            normal = Look.Pointer(s, false, false); pressing = Look.Pointer(s, true, false); paused = Look.Pointer(s, false, true); window = Handle;
        }

        public IntPtr Window { get { return window; } }
        // Layered, click-through, not in the task switcher, always on top, never active.
        protected override CreateParams CreateParams { get { CreateParams p = base.CreateParams; p.ExStyle |= 0x80000 | 0x20 | 0x80 | 8 | 0x08000000; return p; } }

        void Draw(Bitmap image)
        {
            IntPtr screen = Win.GetDC(IntPtr.Zero), memory = Win.CreateCompatibleDC(screen), bits = image.GetHbitmap(Color.FromArgb(0)), old = Win.SelectObject(memory, bits);
            try
            {
                var place = new Point(at.X - (int)(14 * s), at.Y - (int)(14 * s)); var size = image.Size; var from = new Point(0, 0); var blend = new Win.Blend { Alpha = 255, Format = 1 };
                Win.UpdateLayeredWindow(window, screen, ref place, ref size, memory, ref from, 0, ref blend, 2);
            }
            finally { Win.SelectObject(memory, old); Win.DeleteObject(bits); Win.DeleteDC(memory); Win.ReleaseDC(IntPtr.Zero, screen); }
        }

        void Appear() { Win.SetWindowPos(window, new IntPtr(-1), 0, 0, 0, 0, 0x13); if (!shown) { shown = true; Win.ShowWindow(window, 4); } }

        /// Moves in at most a quarter of a second, so that its owner can see where the next press will land.
        public void Glide(Point target)
        {
            lock (this)
            {
                if (!shown) Win.GetCursorPos(out at);
                Point start = at; double far = Math.Sqrt(Math.Pow(target.X - start.X, 2) + Math.Pow(target.Y - start.Y, 2));
                var clock = System.Diagnostics.Stopwatch.StartNew(); double lasts = far < 3 ? 0 : Math.Min(250, 90 + far / 6); Draw(normal); Appear();
                while (clock.ElapsedMilliseconds < lasts)
                {
                    double t = 1 - Math.Pow(1 - clock.ElapsedMilliseconds / lasts, 3);
                    at = new Point((int)(start.X + (target.X - start.X) * t), (int)(start.Y + (target.Y - start.Y) * t)); Draw(normal); Thread.Sleep(8);
                }
                at = target; Draw(normal);
            }
        }

        public void Jump(Point p) { lock (this) { at = p; Draw(pressing); } }

        public void Press() { lock (this) { Draw(pressing); Thread.Sleep(90); Draw(held ? paused : normal); } }

        public void Mood(string mood)
        {
            lock (this)
            {
                held = mood == "paused";
                if (mood == "rest") { shown = false; Win.ShowWindow(window, 0); }
                else if (shown) Draw(held ? paused : normal);
            }
        }
    }
}
