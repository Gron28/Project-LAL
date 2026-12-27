// A window like those of every day, for the pace of the hands: a menu, a form, a list of files, pages to go through, a document and a board that the
// program draws itself. It writes down what reached it.
//   everyday.exe FOLDER [late=MS] (it answers a press only so long after it) [hover=1] (things light up under the pointer)
//                [poll=MS] (the board looks at the mouse only so often, as a game does) [stall=MS] (the board needs so long for each move)
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

static class Everyday
{
    [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
    static readonly Dictionary<string, int> options = new Dictionary<string, int>();
    static StreamWriter log;

    public static int Number(string name) { int value; return options.TryGetValue(name, out value) ? value : 0; }

    /// One line of JSON: when, who, what, and two numbers.
    public static void Log(string who, string what, int a = 0, int b = 0)
    {
        log.WriteLine(string.Format(System.Globalization.CultureInfo.InvariantCulture, "[{0:0.0}, \"{1}\", \"{2}\", {3}, {4}]",
            Stopwatch.GetTimestamp() * 1000.0 / Stopwatch.Frequency, who, what, a, b));
        log.Flush();
    }

    /// Does it as late as this program is.
    public static void Answer(Action what)
    {
        if (Number("late") == 0) { what(); return; }
        var timer = new System.Windows.Forms.Timer { Interval = Number("late") };
        timer.Tick += delegate { timer.Dispose(); what(); };
        timer.Start();
    }

    [STAThread]
    static void Main(string[] args)
    {
        SetProcessDPIAware();
        foreach (string one in args) if (one.Contains("=")) options[one.Split('=')[0]] = int.Parse(one.Substring(one.IndexOf('=') + 1));
        log = new StreamWriter(new FileStream(Path.Combine(args[0], "events.txt"), FileMode.Create, FileAccess.Write, FileShare.ReadWrite));
        Application.EnableVisualStyles();
        Application.Run(new Room());
    }
}

/// Something to press that looks pressed at once, and lights up under the pointer when the program is like that. What it does may come later.
class Press : Control
{
    bool over, down;
    public bool On;
    public Action Does = delegate { };
    public Press()
    {
        SetStyle(ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer, true);
        SetStyle(ControlStyles.StandardDoubleClick, false);
        AccessibleRole = AccessibleRole.PushButton;
    }
    protected override void OnMouseEnter(EventArgs e) { over = Everyday.Number("hover") > 0; Invalidate(); }
    protected override void OnMouseLeave(EventArgs e) { over = false; Invalidate(); }
    protected override void OnMouseDown(MouseEventArgs e) { down = true; Invalidate(); Everyday.Log(Name, "down"); }
    protected override void OnMouseUp(MouseEventArgs e)
    {
        down = false;
        Invalidate();
        Everyday.Answer(() => { On = !On; Invalidate(); Everyday.Log(Name, "done"); Does(); });
    }
    protected override void OnPaint(PaintEventArgs e)
    {
        e.Graphics.Clear(over ? Color.LightCyan : Color.White);
        e.Graphics.DrawRectangle(Pens.Gray, 0, 0, Width - 1, Height - 1);
        if (On) e.Graphics.FillRectangle(Brushes.SeaGreen, 6, Height / 2 - 6, 12, 12);
        TextRenderer.DrawText(e.Graphics, Text, Font, new Point(down ? 27 : 26, down ? 9 : 8), Color.Black);
    }
}

/// A place that the program draws itself: a map, a game, a sheet. What was done on it stands in the notes.
class Drawn : Control
{
    [StructLayout(LayoutKind.Sequential)]
    struct Message { public IntPtr Window; public uint What; public IntPtr Word, Long; public uint Time; public Point At; }
    [DllImport("user32.dll")] static extern bool PeekMessageW(out Message one, IntPtr window, uint from, uint to, uint how);

    readonly Bitmap picture = new Bitmap(420, 260);
    readonly System.Windows.Forms.Timer look = new System.Windows.Forms.Timer();
    Point at, last;
    bool down, was;

    public Drawn()
    {
        SetStyle(ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.Selectable, true);
        using (Graphics g = Graphics.FromImage(picture)) g.Clear(Color.Honeydew);
        if (Everyday.Number("poll") == 0) return;
        look.Interval = Everyday.Number("poll");
        look.Tick += delegate { Look(); };
        look.Start();
    }
    bool Asks { get { return Everyday.Number("poll") > 0; } }
    protected override void OnMouseMove(MouseEventArgs e)
    {
        at = e.Location;
        if (Everyday.Number("stall") > 0)
        {
            Thread.Sleep(Everyday.Number("stall"));
            Message one;                // Windows tells only the last of all the places that a busy program has missed
            while (PeekMessageW(out one, Handle, 0, 0, 0) && one.What == 0x200 && PeekMessageW(out one, Handle, 0x200, 0x200, 1))
                at = new Point((short)(one.Long.ToInt64() & 0xFFFF), (short)(one.Long.ToInt64() >> 16 & 0xFFFF));
        }
        if (!Asks) Look();
    }
    protected override void OnMouseDown(MouseEventArgs e) { at = e.Location; down = true; if (!Asks) Look(); }
    protected override void OnMouseUp(MouseEventArgs e) { at = e.Location; if (!Asks) Look(); down = false; if (!Asks) Look(); }

    void Look()
    {
        Point place = PointToScreen(at);
        if (down && !was) { last = at; Everyday.Log("Board", "begin", place.X, place.Y); }
        else if (down && at != last) Everyday.Log("Board", "to", place.X, place.Y);
        if (!down && was) Everyday.Log("Board", "end", place.X, place.Y);
        if (down)
        {
            using (Graphics g = Graphics.FromImage(picture)) using (var pen = new Pen(Color.Navy, 4))
            { g.DrawLine(pen, last, at); g.FillEllipse(Brushes.Navy, at.X - 3, at.Y - 3, 6, 6); }
            Invalidate();
        }
        was = down;
        last = at;
    }
    protected override void OnPaint(PaintEventArgs e) { e.Graphics.DrawImageUnscaled(picture, 0, 0); }
}

class Room : Form
{
    readonly Label page = new Label { Name = "Shown", Text = "Page 1", Bounds = new Rectangle(560, 296, 340, 22) };
    readonly List<Press> tabs = new List<Press>();
    readonly Press[] inside = new Press[2];

    T Put<T>(T one, string name, int x, int y, int wide, int high) where T : Control
    {
        one.Name = one.AccessibleName = name;
        one.Bounds = new Rectangle(x, y, wide, high);
        Controls.Add(one);
        return one;
    }

    public Room()
    {
        Text = "Everyday";
        StartPosition = FormStartPosition.Manual;
        FormBorderStyle = FormBorderStyle.FixedSingle;
        Location = new Point(200, 100);
        AutoScaleMode = AutoScaleMode.None;
        BackColor = Color.White;
        ClientSize = new Size(920, 640);

        var menu = new MenuStrip();
        var view = new ToolStripMenuItem("View");
        foreach (string name in new[] { "Large icons", "Details", "Tiles" })
        {
            var item = new ToolStripMenuItem(name);
            item.Click += delegate { Everyday.Log(item.Text, "done"); page.Text = item.Text; };
            view.DropDownItems.Add(item);
        }
        view.DropDownOpened += delegate { Everyday.Log("View", "open"); };
        menu.Items.Add(view);
        Controls.Add(menu);

        string[] things = { "Bread", "Cheese", "Coffee", "Flour", "Honey", "Lentils", "Rice", "Salt" };
        for (int i = 0; i < things.Length; i++) Put(new Press { Text = things[i] }, things[i], 20 + i % 4 * 130, 40 + i / 4 * 44, 120, 34);

        Put(new TextBox(), "Customer", 560, 40, 340, 26);
        Put(new TextBox(), "Street", 560, 80, 340, 26);
        Put(new TextBox { Multiline = true }, "Note", 560, 120, 340, 70);
        var slider = Put(new TrackBar { Maximum = 100 }, "Discount", 560, 200, 340, 45);
        slider.ValueChanged += delegate { Everyday.Log("Discount", "value", slider.Value); };

        for (int i = 0; i < 3; i++)
        {
            int number = i + 1;
            var tab = Put(new Press { Text = "Page " + number }, "Page " + number, 560 + i * 110, 256, 100, 34);
            tab.Does = () => Turn(number);
            tabs.Add(tab);
        }
        Controls.Add(page);
        for (int i = 0; i < 2; i++)
            inside[i] = Put(new Press { Text = "Option " + (i + 1), Visible = false }, "Option " + (i + 1), 560 + i * 130, 326, 120, 34);

        var files = Put(new ListView { View = View.Details, FullRowSelect = true, HideSelection = false, AllowDrop = true },
            "Files", 20, 140, 520, 180);
        files.Columns.Add("Name", 300);
        foreach (string name in new[] { "Invoices", "bill january.pdf", "bill february.pdf", "bill march.pdf", "letter.txt", "photo.png" })
            files.Items.Add(name);
        files.ItemDrag += (s, e) => files.DoDragDrop("files", DragDropEffects.Move);
        files.DragOver += (s, e) => { e.Effect = On(files, e) == files.Items[0] ? DragDropEffects.Move : DragDropEffects.None; };
        files.DragDrop += (s, e) => { Everyday.Log(On(files, e).Text, "dropped", files.SelectedItems.Count); };
        files.SelectedIndexChanged += delegate { Everyday.Log("Files", "marked", files.SelectedItems.Count); };

        Put(new Drawn { AccessibleRole = AccessibleRole.Graphic }, "", 20, 340, 420, 260).Name = "Board";
        Put(new TextBox { Multiline = true, AcceptsReturn = true, Text = "A document with a few words in it." }, "Document", 460, 370, 440, 230);
    }

    static ListViewItem On(ListView files, DragEventArgs e)
    {
        Point at = files.PointToClient(new Point(e.X, e.Y));
        return files.GetItemAt(at.X, at.Y);
    }

    /// Another page: its two options are only there on the second one.
    void Turn(int number)
    {
        page.Text = "Page " + number;
        foreach (Press one in inside) one.Visible = number == 2;
    }

    protected override void OnShown(EventArgs e)
    {
        base.OnShown(e);
        foreach (Control one in Controls) Everyday.Log(one.Name, "window", one.Handle.ToInt32());
        Everyday.Log("form", "window", Handle.ToInt32());
    }
}
