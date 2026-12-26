// A window for the bare hands: it writes down every message of the mouse and the keyboard, and can be told to be late, forgetful or clever.
//   window.exe FOLDER [X Y] [stall=MS] [busy=MS] [eat=N] [number=1] [group=1] [correct=1] [popup=N] [layout=HEX] [cage=1] [title=TEXT]
//             [named=1] (controls that have their names from a label or a description) [hold=MS] [holds=N] (so late, so often, it says what it is)
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;

static class Hands
{
    [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr window, IntPtr after, int x, int y, int wide, int high, uint how);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr GetPropW(IntPtr window, string name);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern bool SetPropW(IntPtr window, string name, IntPtr value);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    public static extern int ToUnicodeEx(uint code, uint scan, byte[] state, [Out] char[] made, int size, uint how, IntPtr layout);

    static readonly Dictionary<string, string> options = new Dictionary<string, string>();
    static StreamWriter log;

    public static int Number(string name) { string value; return options.TryGetValue(name, out value) ? int.Parse(value) : 0; }
    public static string Option(string name) { string value; return options.TryGetValue(name, out value) ? value : ""; }

    /// One line of JSON: the control, the message, and two numbers.
    public static void Log(string who, string what, int a, int b)
    {
        log.WriteLine(string.Format(System.Globalization.CultureInfo.InvariantCulture, "[{0:0.0}, \"{1}\", \"{2}\", {3}, {4}]",
            Stopwatch.GetTimestamp() * 1000.0 / Stopwatch.Frequency, who, what, a, b));
        log.Flush();
    }

    [STAThread]
    static void Main(string[] args)
    {
        SetProcessDPIAware();
        var at = new Point(200, 120);
        foreach (string one in args) if (one.Contains("=")) options[one.Split('=')[0]] = one.Substring(one.IndexOf('=') + 1);
        if (args.Length > 2 && !args[1].Contains("=")) at = new Point(int.Parse(args[1]), int.Parse(args[2]));
        log = new StreamWriter(new FileStream(Path.Combine(args[0], "events.txt"), FileMode.Create, FileAccess.Write, FileShare.ReadWrite));
        Application.EnableVisualStyles();
        Application.Run(new HandsForm(at));
    }
}

/// Tells of the messages of the mouse and the keyboard, in places of the screen.
class Notes
{
    public static void Take(Control who, Message m)
    {
        if (m.Msg >= 0x200 && m.Msg <= 0x20E)
        {
            int data = unchecked((int)m.LParam.ToInt64());
            var at = new Point((short)(data & 0xFFFF), (short)(data >> 16));
            if (m.Msg != 0x20A && m.Msg != 0x20E) at = who.PointToScreen(at);
            string[] names = { "move", "left down", "left up", "left twice", "right down", "right up", "right twice",
                "middle down", "middle up", "middle twice", "wheel", "side down", "side up", "side twice", "tilt" };
            int more = m.Msg >= 0x20A ? unchecked((int)m.WParam.ToInt64()) >> 16 : 0;
            Hands.Log(who.Name, names[m.Msg - 0x200] + (more != 0 ? " " + more : ""), at.X, at.Y);
        }
        else if (m.Msg == 0x100 || m.Msg == 0x101 || m.Msg == 0x104 || m.Msg == 0x105)
            Hands.Log(who.Name, (m.Msg & 1) == 0 ? "key down" : "key up", m.WParam.ToInt32(), unchecked((int)m.LParam.ToInt64()) >> 16 & 0x1FF);
    }
}

/// A place to draw and to play: it only takes notes.
class Canvas : Control
{
    public Canvas() { SetStyle(ControlStyles.Selectable | ControlStyles.StandardDoubleClick, true); BackColor = Color.White; }
    protected override bool IsInputKey(Keys key) { return true; }
    protected override void WndProc(ref Message m)
    {
        Notes.Take(this, m);
        if (m.Msg == 0x201) Focus();
        base.WndProc(ref m);
    }
}

/// A box of Windows, with whims.
class Field : TextBox
{
    int letters;
    protected override void WndProc(ref Message m)
    {
        Notes.Take(this, m);
        if (m.Msg == 0x102 && m.WParam.ToInt32() >= 32)
        {
            letters++;
            if (Hands.Number("stall") > 0) Thread.Sleep(Hands.Number("stall"));
            if (Hands.Number("popup") == letters) ((HandsForm)FindForm()).Cover();
            // Three of so many get lost, as in a program that looks too rarely.
            if (Hands.Number("eat") > 0 && letters % Hands.Number("eat") < 3 && letters > 3) return;
            char typed = (char)m.WParam.ToInt32();
            if (Hands.Number("correct") > 0 && typed == ' ' && Text.EndsWith("colour"))
            {
                Select(TextLength - 2, 1);
                SelectedText = "";
                Select(TextLength, 0);
            }
            if (Hands.Number("capital") > 0 && TextLength == 0) m.WParam = new IntPtr(char.ToUpper(typed));
        }
        bool enter = m.Msg == 0x102 && m.WParam.ToInt32() == 13;
        base.WndProc(ref m);
        if (enter && Multiline && Hands.Number("number") > 0) SelectedText = Lines.Length + ". ";
    }

    protected override void OnTextChanged(EventArgs e)
    {
        base.OnTextChanged(e);
        decimal value;
        if (Multiline || Hands.Number("group") == 0 || !decimal.TryParse(Text.Replace(",", ""), out value)) return;
        string text = value.ToString("#,##0", System.Globalization.CultureInfo.InvariantCulture);
        if (text == Text) return;
        Text = text;
        Select(TextLength, 0);
    }
}

/// A program that reads the keys itself, late, and keeps to what Windows says at that moment: the state of Shift comes in the order of the keys, but
/// a letter without a key is looked up where the next one has perhaps already overwritten it.
class Scribe : Control
{
    readonly byte[] state = new byte[256];
    readonly IntPtr layout;
    string written = "";
    int asked;

    public Scribe()
    {
        SetStyle(ControlStyles.Selectable, true);
        BackColor = Color.LightYellow;
        string wanted = Hands.Option("layout");
        layout = wanted == "" ? InputLanguage.CurrentInputLanguage.Handle : new IntPtr(unchecked((int)Convert.ToUInt32(wanted, 16)));
    }
    protected override void OnHandleCreated(EventArgs e) { base.OnHandleCreated(e); Hands.SetPropW(Handle, "AirSigns", new IntPtr(1)); }
    protected override bool IsInputKey(Keys key) { return true; }
    public override bool PreProcessMessage(ref Message m) { return false; }

    protected override void WndProc(ref Message m)
    {
        // The question of the system what this control is.
        if (m.Msg == 0x3D && Hands.Number("hold") > 0 && asked++ < Hands.Number("holds")) Thread.Sleep(Hands.Number("hold"));
        bool down = m.Msg == 0x100 || m.Msg == 0x104, up = m.Msg == 0x101 || m.Msg == 0x105;
        if (m.Msg == 0x201) Focus();
        if (!down && !up) { base.WndProc(ref m); return; }
        int code = m.WParam.ToInt32();
        if (code == 0xE7)
        {
            if (up) return;
            Late();
            written += (char)Hands.GetPropW(Handle, "AirSign").ToInt32();
            Text = written;
            return;
        }
        state[code] = (byte)(down ? 0x80 : 0);
        if (code == 0x12) state[0x11] = state[code];        // the Ctrl that belongs to AltGr
        if (!down) return;
        if (code == 8 && written != "") written = written.Substring(0, written.Length - 1);
        else if (code == 13) written += "\n";
        else if (code != 8 && code != 0x10 && code != 0x11 && code != 0x12)
        {
            Late();
            var made = new char[8];
            int count = Hands.ToUnicodeEx((uint)code, (uint)(m.LParam.ToInt64() >> 16 & 0xFF), state, made, 8, 0, layout);
            if (count > 0) written += new string(made, 0, count);
        }
        Text = written;
    }

    static void Late() { if (Hands.Number("stall") > 0) Thread.Sleep(Hands.Number("stall")); }
}

class HandsForm : Form
{
    public HandsForm(Point at)
    {
        Text = Hands.Option("title") == "" ? "Hands" : Hands.Option("title");
        StartPosition = FormStartPosition.Manual;
        FormBorderStyle = FormBorderStyle.FixedSingle;
        Location = at;
        AutoScaleMode = AutoScaleMode.None;
        ClientSize = new Size(700, 520);
        Controls.Add(new Field { Name = "text", AccessibleName = "Text", Multiline = true, AcceptsReturn = true,
            Bounds = new Rectangle(10, 10, 680, 160), MaxLength = 100000, ScrollBars = ScrollBars.Vertical });
        Controls.Add(new Field { Name = "line", AccessibleName = "Line", Bounds = new Rectangle(10, 180, 300, 24) });
        Controls.Add(new Field { Name = "secret", AccessibleName = "Secret", UseSystemPasswordChar = true,
            Bounds = new Rectangle(330, 180, 300, 24) });
        Controls.Add(new Canvas { Name = "canvas", AccessibleName = "Canvas", Bounds = new Rectangle(10, 220, 330, 290) });
        Controls.Add(new Scribe { Name = "scribe", AccessibleName = "Scribe", Bounds = new Rectangle(350, 220, 340, 230) });
        var send = new Button { Name = "send", Text = "Send", Bounds = new Rectangle(350, 460, 100, 40) };
        send.Click += delegate { Hands.Log("send", "click", 0, 0); };
        Controls.Add(send);
        if (Hands.Number("named") > 0)
        {
            Controls.Add(new Label { Text = "Name:", Bounds = new Rectangle(470, 462, 45, 20) });
            Controls.Add(new Field { Name = "labelled", Bounds = new Rectangle(520, 460, 80, 24) });
            var icon = new Button { Name = "icon", AccessibleDescription = "Delete the message", Bounds = new Rectangle(610, 456, 30, 30) };
            icon.Click += delegate { Hands.Log("icon", "click", 0, 0); };
            Controls.Add(icon);
            var next = new Button { Name = "next", Text = "Next", Bounds = new Rectangle(645, 456, 50, 30) };
            next.Click += delegate { Hands.Log("next", "click", 0, 0); next.Text = "Install"; };
            Controls.Add(next);
        }
        if (Hands.Number("busy") > 0)
        {
            var timer = new System.Windows.Forms.Timer { Interval = 10 };
            timer.Tick += delegate { Thread.Sleep(Hands.Number("busy")); };
            timer.Start();
        }
    }

    protected override void OnShown(EventArgs e)
    {
        base.OnShown(e);
        foreach (Control one in Controls) Hands.Log(one.Name, "window", one.Handle.ToInt32(), 0);
        Hands.Log("form", "window", Handle.ToInt32(), 0);
    }

    /// Another window comes to the front, as a message does.
    public void Cover()
    {
        var other = new Form { Text = "Another window", StartPosition = FormStartPosition.Manual,
            Bounds = new Rectangle(Left + 40, Top + 40, 500, 300) };
        other.Controls.Add(new Field { Name = "other", Multiline = true, Dock = DockStyle.Fill });
        other.Show();
        Hands.SetWindowPos(other.Handle, IntPtr.Zero, 0, 0, 0, 0, 3);
        other.Activate();
        other.Controls[0].Focus();
        Hands.Log("other", "window", other.Controls[0].Handle.ToInt32(), 0);
    }
}
