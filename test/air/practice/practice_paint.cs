// A small paint program to practise on: tools, a menu of shapes, and a white sheet on a grey ground. The sheet can only be reached with the pointer.
// What was drawn is written down in pixels of the whole desktop, and “Ink” says around what the sheet is really coloured.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Windows.Forms;

class PracticePaint : Form
{
    readonly Sheet sheet = new Sheet();

    protected override bool ShowWithoutActivation { get { return true; } }

    public PracticePaint(Point at)
    {
        SuspendLayout();
        Text = "Practice paint";
        Font = new Font("Segoe UI", 9f);
        StartPosition = FormStartPosition.Manual;
        Location = at;
        ClientSize = new Size(900, 640);
        var ground = new Panel { Dock = DockStyle.Fill, BackColor = Color.FromArgb(214, 219, 228), AccessibleName = "Ground" };
        sheet.SetBounds(30, 24, 640, 400);
        ground.Controls.Add(sheet);
        var tools = new Panel { Dock = DockStyle.Top, Height = 130, AccessibleName = "Tools" };
        string[] names = { "Pencil", "Brush", "Line", "Rectangle" };
        for (int i = 0; i < names.Length; i++)
        {
            var tool = new RadioButton { Text = names[i], Appearance = Appearance.Button, Checked = i == 0 };
            tool.TextAlign = ContentAlignment.MiddleCenter;
            tool.SetBounds(12 + i * 92, 12, 86, 28);
            tool.Click += delegate { sheet.Take(tool.Text); };
            tools.Controls.Add(tool);
        }
        var shapes = new Button { Text = "Shapes", AccessibleRole = AccessibleRole.ButtonMenu };
        shapes.SetBounds(12, 50, 86, 28);
        var menu = new ContextMenuStrip();
        foreach (string name in new[] { "Oval", "Triangle", "Star" }) menu.Items.Add(name, null, (s, e) => sheet.Take(((ToolStripItem)s).Text));
        shapes.Click += delegate { menu.Show(shapes, new Point(0, shapes.Height)); };
        tools.Controls.Add(shapes);
        Button(tools, "Clear", 104, delegate { sheet.Clear(); });
        // Draws without a pointer, for a desktop where there is none.
        Button(tools, "Example", 196, delegate { sheet.Oval(new Rectangle(100, 60, 200, 200), 3); });
        Button(tools, "Faint", 288, delegate { sheet.Fill(new Rectangle(620, 60, 50, 50), Color.FromArgb(235, 235, 235)); });
        // A picture that is only a decoration, and one that says nothing at all.
        tools.Controls.Add(new PictureBox { Bounds = new Rectangle(520, 8, 170, 112), BackColor = Color.SteelBlue, AccessibleName = "Logo" });
        tools.Controls.Add(new PictureBox { Bounds = new Rectangle(700, 8, 180, 112), BackColor = Color.LightSteelBlue });
        Controls.Add(ground);
        Controls.Add(tools);
        AutoScaleDimensions = new SizeF(96, 96);
        AutoScaleMode = AutoScaleMode.Dpi;
        ResumeLayout(true);
        Practice.Watch("Tool", () => sheet.Tool);
        Practice.Watch("Ink", () => sheet.Ink());
        Practice.Watch("Sheet", () => sheet.Place());
        Practice.Watch("Lines", () => sheet.Lines);
        var clock = new Timer { Interval = 40 };
        clock.Tick += delegate { Practice.Save(); };
        clock.Start();
        Shown += delegate { Practice.Log("ready"); };
        FormClosing += (s, e) => { if (sheet.Lines.Count > 0) e.Cancel = Ask() == DialogResult.Cancel; };
        FormClosed += delegate { Practice.Log("closed"); };
    }

    /// What was drawn would be lost.
    DialogResult Ask()
    {
        using (var question = new Form { Text = Text, Font = Font, ClientSize = new Size(300, 90), FormBorderStyle = FormBorderStyle.FixedDialog,
            StartPosition = FormStartPosition.CenterParent, MaximizeBox = false, MinimizeBox = false })
        {
            question.Controls.Add(new Label { Text = "Do you want to save your work?", Bounds = new Rectangle(12, 12, 270, 24) });
            Action<string, int, DialogResult> button = (text, x, answer) =>
                question.Controls.Add(new Button { Text = text, DialogResult = answer, Bounds = new Rectangle(x, 48, 88, 28) });
            button("Save", 12, DialogResult.Yes);
            button("Don't save", 106, DialogResult.No);
            button("Cancel", 200, DialogResult.Cancel);
            DialogResult said = question.ShowDialog(this);
            Practice.Log("answered " + said);
            return said;
        }
    }

    static void Button(Control parent, string text, int x, EventHandler what)
    {
        var button = new Button { Text = text };
        button.SetBounds(x, 50, 86, 28);
        button.Click += what;
        button.Click += delegate { Practice.Log("pressed " + text); };
        parent.Controls.Add(button);
    }

    class Sheet : Control
    {
        public string Tool = "Pencil";
        /// For each line: the tool, whether Shift was held, how long it took, and every place that the pointer was told to be at.
        public readonly List<object> Lines = new List<object>();
        readonly List<int[]> places = new List<int[]>();
        readonly Stopwatch time = new Stopwatch();
        Bitmap picture;
        bool pressed, held, stale = true;
        Point first, last;
        object ink;

        public Sheet() { SetStyle(ControlStyles.Selectable | ControlStyles.OptimizedDoubleBuffer | ControlStyles.AllPaintingInWmPaint, true); }

        protected override AccessibleObject CreateAccessibilityInstance() { return new Told(this); }

        class Told : ControlAccessibleObject
        {
            readonly Sheet sheet;
            public Told(Sheet sheet) : base(sheet) { this.sheet = sheet; }
            public override string Name { get { return "Using " + sheet.Tool + " tool on Canvas"; } set { } }
            public override AccessibleRole Role { get { return AccessibleRole.Graphic; } }
        }

        public int[] Place() { Point at = PointToScreen(Point.Empty); return new[] { at.X, at.Y, Width, Height }; }

        public void Take(string tool) { Tool = tool; Practice.Log("tool " + tool); }

        public void Clear() { picture = null; Lines.Clear(); Changed(); }

        void Changed() { stale = true; Invalidate(); }

        Graphics Paper()
        {
            if (picture == null) { picture = new Bitmap(Width, Height); using (Graphics g = Graphics.FromImage(picture)) g.Clear(Color.White); }
            Graphics onto = Graphics.FromImage(picture);
            onto.SmoothingMode = SmoothingMode.AntiAlias;
            return onto;
        }

        public void Oval(Rectangle box, int width)
        {
            using (Graphics g = Paper()) using (var pen = new Pen(Color.Black, width)) g.DrawEllipse(pen, box);
            Changed();
        }

        public void Fill(Rectangle box, Color colour)
        {
            using (Graphics g = Paper()) using (var brush = new SolidBrush(colour)) g.FillRectangle(brush, box);
            Changed();
        }

        /// The box around everything that is not white, in pixels of the desktop.
        public object Ink()
        {
            if (!stale) return ink;
            stale = false;
            if (picture == null) return ink = null;
            int left = Width, top = Height, right = 0, bottom = 0;
            for (int y = 0; y < Height; y += 1)
                for (int x = 0; x < Width; x += 1)
                    if (picture.GetPixel(x, y).GetBrightness() < 0.9f)
                    {
                        left = Math.Min(left, x); right = Math.Max(right, x + 1); top = Math.Min(top, y); bottom = Math.Max(bottom, y + 1);
                    }
            Point corner = PointToScreen(new Point(left, top));
            return ink = right == 0 ? null : new[] { corner.X, corner.Y, right - left, bottom - top };
        }

        void Shape(Graphics g, Point to)
        {
            Rectangle box = Rectangle.FromLTRB(Math.Min(first.X, to.X), Math.Min(first.Y, to.Y), Math.Max(first.X, to.X), Math.Max(first.Y, to.Y));
            if (held) box.Width = box.Height = Math.Min(box.Width, box.Height);
            using (var pen = new Pen(Color.Black, 3))
                if (Tool == "Oval") g.DrawEllipse(pen, box);
                else if (Tool == "Rectangle") g.DrawRectangle(pen, box);
                else g.DrawLine(pen, first, to);
        }

        bool Free { get { return Tool == "Pencil" || Tool == "Brush"; } }

        void Note(Point at) { at = PointToScreen(at); places.Add(new[] { at.X, at.Y, (int)time.ElapsedMilliseconds }); }

        protected override void OnMouseDown(MouseEventArgs e)
        {
            Focus();
            held |= (ModifierKeys & Keys.Shift) != 0;
            if (e.Button != MouseButtons.Left) return;
            pressed = true;
            first = last = e.Location;
            places.Clear();
            time.Restart();
            Note(e.Location);
            if (Free) using (Graphics g = Paper()) g.FillEllipse(Brushes.Black, e.X - 1.5f, e.Y - 1.5f, 3, 3);
            Changed();
        }

        protected override void OnMouseMove(MouseEventArgs e)
        {
            if (!pressed) return;
            Note(e.Location);
            if (Free) using (Graphics g = Paper()) using (var pen = new Pen(Color.Black, Tool == "Brush" ? 6 : 3)) g.DrawLine(pen, last, e.Location);
            last = e.Location;
            Invalidate();
        }

        protected override void OnMouseUp(MouseEventArgs e)
        {
            if (!pressed) return;
            pressed = false;
            Note(e.Location);
            if (!Free) using (Graphics g = Paper()) Shape(g, e.Location);
            Lines.Add(new Dictionary<string, object> { { "tool", Tool }, { "shift", held }, { "ms", time.ElapsedMilliseconds },
                { "places", places.ToArray() } });
            Changed();
            Practice.Log("drew with " + Tool);
        }

        // A pointer that is only pretended also tells of the Shift key with a message.
        protected override void OnKeyDown(KeyEventArgs e) { if (e.KeyCode == Keys.ShiftKey) held = true; }
        protected override void OnKeyUp(KeyEventArgs e) { if (e.KeyCode == Keys.ShiftKey) held = false; }

        protected override void OnPaint(PaintEventArgs e)
        {
            if (picture == null) e.Graphics.Clear(Color.White); else e.Graphics.DrawImageUnscaled(picture, 0, 0);
            if (pressed && !Free) Shape(e.Graphics, last);
        }
    }
}
