// Windows that do what a test tells them, one line on standard input after the other, parts separated by tabs. Each line is answered by one.
// It also finds colours in a picture, because Python brings nothing along that reads a JPEG.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;

class Pane : Form
{
    public readonly List<Tuple<Rectangle, Color>> Marks = new List<Tuple<Rectangle, Color>>();
    readonly int look;

    public Pane(string title, Rectangle box, Color back, int look, bool framed)
    {
        this.look = look;
        Text = title;
        BackColor = back;
        StartPosition = FormStartPosition.Manual;
        ShowInTaskbar = false;
        DoubleBuffered = true;
        AutoScaleMode = AutoScaleMode.None;
        FormBorderStyle = framed ? FormBorderStyle.Sizable : FormBorderStyle.None;
        Bounds = box;
    }

    protected override CreateParams CreateParams { get { CreateParams all = base.CreateParams; all.ExStyle |= look; return all; } }
    protected override bool ShowWithoutActivation { get { return true; } }
    protected override void OnPaint(PaintEventArgs e)
    {
        foreach (var mark in Marks) using (var brush = new SolidBrush(mark.Item2)) e.Graphics.FillRectangle(brush, mark.Item1);
    }

    public void Mark(Rectangle box, Color ink)
    {
        Marks.RemoveAll(m => m.Item1 == box);
        Marks.Add(Tuple.Create(box, ink));
        Invalidate(box);
        Update();
    }
}

/// A button that keeps the first one who asks about it waiting, or everyone.
class Slow : Button
{
    public int Wait;
    public bool Always;
    protected override void WndProc(ref Message m)
    {
        if (m.Msg == 0x3D && Wait > 0) { int once = Wait; if (!Always) Wait = 0; Thread.Sleep(once); }
        base.WndProc(ref m);
    }
}

/// A window whose kind Windows gives to parts of its own: a console, or the inside of a store app.
static class Kinds
{
    delegate IntPtr Handler(IntPtr window, uint what, IntPtr a, IntPtr b);
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    struct Kind
    {
        public uint Style; public Handler Do; public int More, Extra; public IntPtr Module, Icon, Cursor, Back; public string Menu, Name;
    }
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern ushort RegisterClassW(ref Kind kind);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr DefWindowProcW(IntPtr window, uint what, IntPtr a, IntPtr b);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr CreateWindowExW(uint look, string kind, string title, uint style,
        int x, int y, int width, int height, IntPtr parent, IntPtr menu, IntPtr module, IntPtr more);
    [DllImport("user32.dll")] static extern bool DestroyWindow(IntPtr window);
    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr window, int what, ref int value, int size);
    static readonly Handler handler = DefWindowProcW;
    static readonly Dictionary<string, IntPtr> all = new Dictionary<string, IntPtr>();

    public static string Open(string name, string kind, Rectangle box, string text)
    {
        var its = new Kind { Do = handler, Name = kind, Back = new IntPtr(6) };
        RegisterClassW(ref its);
        IntPtr window = CreateWindowExW(0x08000000, kind, name, 0x10CF0000, box.X, box.Y, box.Width, box.Height, IntPtr.Zero, IntPtr.Zero,
            IntPtr.Zero, IntPtr.Zero);
        if (window == IntPtr.Zero) throw new InvalidOperationException("no window of the kind " + kind);
        if (text != "")
            CreateWindowExW(0, "EDIT", text, 0x50200004, 0, 0, box.Width - 20, box.Height - 50, window, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero);
        all[name] = window;
        return window.ToInt64().ToString();
    }

    public static string Cloak(string name)
    {
        int yes = 1;
        return DwmSetWindowAttribute(all[name], 13, ref yes, 4).ToString();
    }

    public static bool Close(string name)
    {
        if (!all.ContainsKey(name)) return false;
        DestroyWindow(all[name]);
        return all.Remove(name);
    }
}

static class Panes
{
    [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr how);
    [DllImport("user32.dll")] static extern bool SetWindowDisplayAffinity(IntPtr window, uint how);
    [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr window, IntPtr after, int x, int y, int width, int height, uint how);

    static readonly Dictionary<string, Pane> all = new Dictionary<string, Pane>();
    static readonly List<System.Windows.Forms.Timer> timers = new List<System.Windows.Forms.Timer>();

    [STAThread]
    static void Main()
    {
        SetProcessDpiAwarenessContext(new IntPtr(-4));
        Application.EnableVisualStyles();
        var home = new Control();
        home.CreateControl();
        IntPtr made = home.Handle;
        var input = new StreamReader(Console.OpenStandardInput(), new UTF8Encoding(false));
        var output = new StreamWriter(Console.OpenStandardOutput(), new UTF8Encoding(false)) { AutoFlush = true };
        new Thread(() =>
        {
            for (string line; (line = input.ReadLine()) != null; )
            {
                string answer = "";
                Action job = () =>
                {
                    try { answer = Do(line.Split('\t')); }
                    catch (Exception e) { answer = "error " + e.Message.Replace('\n', ' ').Replace('\r', ' '); }
                };
                if (line.StartsWith("find\t") || line.StartsWith("size\t")) job();         // beside the windows, which may hang
                else if (line.StartsWith("later\t")) home.BeginInvoke(job); else home.Invoke(job);
                output.WriteLine(answer);
            }
            Environment.Exit(0);
        }) { IsBackground = true }.Start();
        Application.Run();
    }

    static Color Ink(string text) { return ColorTranslator.FromHtml(text); }
    static Rectangle Box(string[] all, int from)
    {
        int[] n = all.Skip(from).Take(4).Select(int.Parse).ToArray();
        return new Rectangle(n[0], n[1], n[2], n[3]);
    }

    static void Every(int milliseconds, int times, Action<int> what)
    {
        int count = 0;
        var timer = new System.Windows.Forms.Timer { Interval = milliseconds };
        timer.Tick += delegate { what(count++); if (count == times) timer.Dispose(); };
        timers.Add(timer);
        timer.Start();
    }

    static string Do(string[] q)
    {
        if (q[0] == "later") { Thread.Sleep(int.Parse(q[1])); return ""; }     // the whole program hangs for so long
        if (q[0] == "find") return Find(q[1], Ink(q[2]), int.Parse(q[3]), q.Length > 7 ? Box(q, 4) : Rectangle.Empty);
        if (q[0] == "size") using (Bitmap picture = Read(q[1])) return picture.Width + " " + picture.Height;
        if (q[0] == "open")         // name, box, colour, how
        {
            string how = q.Length > 7 ? q[7] : "";
            int look = (how.Contains("through") ? 0x80020 : 0) | (how.Contains("tool") ? 0x80 : 0) | 0x08000000;
            var made = new Pane(how.Contains("untitled") ? "" : q[1], Box(q, 2), Ink(q[6]), look, how.Contains("framed"));
            if (how.Contains("through") || how.Contains("pale")) made.Opacity = 0.5;
            if (how.Contains("off")) made.Enabled = false;
            if (q.Length > 8) made.Owner = all[q[8]];
            all[q[1]] = made;
            made.Show();
            SetWindowPos(made.Handle, new IntPtr(how.Contains("above") ? -1 : 0), 0, 0, 0, 0, 0x13);
            made.Update();
            return made.Handle.ToInt64().ToString();
        }
        if (q[0] == "still") { foreach (var timer in timers) timer.Dispose(); timers.Clear(); return ""; }
        if (q[0] == "kind") return Kinds.Open(q[1], q[2], Box(q, 3), q[7].Replace("⏎", "\r\n"));      // name, kind, box, what is written in it
        if (q[0] == "cloak") return Kinds.Cloak(q[1]);
        if (q[0] == "close" && Kinds.Close(q[1])) return "";
        Pane it = all[q[1]];
        switch (q[0])
        {
            case "mark": it.Mark(Box(q, 2), Ink(q[6])); break;
            case "soon":            // milliseconds, box, colour
                string[] rest = q;
                Every(int.Parse(q[2]), 1, _ => it.Mark(Box(rest, 3), Ink(rest[7])));
                break;
            case "blink":           // milliseconds, box, colour, how often: 0 is for ever
                Rectangle box = Box(q, 3);
                Color ink = Ink(q[7]), back = it.BackColor;
                Every(int.Parse(q[2]), int.Parse(q[8]), i => it.Mark(box, i % 2 == 0 ? ink : back));
                break;
            case "film":            // milliseconds, box
                Rectangle film = Box(q, 3);
                var random = new Random(1);
                Every(int.Parse(q[2]), 0, _ => it.Mark(film, Color.FromArgb(random.Next(256), random.Next(256), random.Next(256))));
                break;
            case "title": it.Text = q[2]; break;
            case "place": it.Bounds = Box(q, 2); it.Update(); break;
            case "keep": return SetWindowDisplayAffinity(it.Handle, uint.Parse(q[2])).ToString();
            case "close": it.Close(); it.Dispose(); all.Remove(q[1]); break;
            case "small": it.WindowState = FormWindowState.Minimized; break;
            case "top": SetWindowPos(it.Handle, IntPtr.Zero, 0, 0, 0, 0, 0x13); break;
            case "control":         // name, kind, box, words
                Control one = q[2] == "button" ? new Button() : q[2] == "label" ? new Label() :
                    q[2].StartsWith("slow") ? new Slow { Wait = int.Parse(q[2].Substring(4).TrimEnd('+')), Always = q[2].EndsWith("+") } :
                    q[2] == "box" ? (Control)new CheckBox() : new TextBox();
                if (q[2] == "password") ((TextBox)one).UseSystemPasswordChar = true;
                if (q[2] == "area") ((TextBox)one).Multiline = true;
                one.Bounds = Box(q, 3);
                one.Text = q[7].Replace("⏎", "\r\n");
                it.Controls.Add(one);
                it.Update();
                Rectangle there = one.RectangleToScreen(one.ClientRectangle);
                return there.X + " " + there.Y + " " + there.Width + " " + there.Height;
            case "eye":             // the text of a field for a password is shown as it is, or hidden again; or the field gets another place
                foreach (TextBox field in it.Controls.OfType<TextBox>().ToList())
                    if (q.Length > 3) field.Location = new Point(int.Parse(q[2]), int.Parse(q[3]));
                    else field.UseSystemPasswordChar = q[2] == "off";
                it.Update();
                break;
            case "ink":             // the colour of its fields
                foreach (TextBox field in it.Controls.OfType<TextBox>().ToList()) field.BackColor = Ink(q[2]);
                it.Update();
                break;
            case "menu":
                var menu = new ContextMenu(q.Skip(4).Select(words => new MenuItem(words)).ToArray());
                it.BeginInvoke((Action)(() => menu.Show(it, new Point(int.Parse(q[2]), int.Parse(q[3])))));
                break;
            default: return "error no such thing: " + q[0];
        }
        return "";
    }

    static Bitmap Read(string picture) { return new Bitmap(new MemoryStream(Convert.FromBase64String(picture))); }

    /// Where a colour is in a picture: how many pixels, their middle, and the box around them.
    static string Find(string data, Color ink, int near, Rectangle part)
    {
        using (Bitmap picture = Read(data))
        {
            long count = 0, sumX = 0, sumY = 0;
            int left = int.MaxValue, top = int.MaxValue, right = -1, bottom = -1;
            var all = new Rectangle(Point.Empty, picture.Size);
            if (!part.IsEmpty) all.Intersect(part);
            for (int y = all.Top; y < all.Bottom; y++)
                for (int x = all.Left; x < all.Right; x++)
                {
                    Color c = picture.GetPixel(x, y);
                    if (Math.Abs(c.R - ink.R) > near || Math.Abs(c.G - ink.G) > near || Math.Abs(c.B - ink.B) > near) continue;
                    count++; sumX += x; sumY += y;
                    left = Math.Min(left, x); right = Math.Max(right, x); top = Math.Min(top, y); bottom = Math.Max(bottom, y);
                }
            return string.Format(System.Globalization.CultureInfo.InvariantCulture, "{0} {1:0.00} {2:0.00} {3} {4} {5} {6}", count,
                count == 0 ? 0 : (double)sumX / count, count == 0 ? 0 : (double)sumY / count, left, top, right, bottom);
        }
    }
}
