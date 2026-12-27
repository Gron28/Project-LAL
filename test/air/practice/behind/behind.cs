// Windows for the work behind the owner's: one that is used from behind, and one that lies over it, in which the owner “works”.
//   behind.exe LOG work|cover|top      what happens to a window is written into LOG, one line each
using System;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows.Forms;

class Quiet : Form { protected override bool ShowWithoutActivation { get { return true; } } }

/// A place that its program draws itself. It says nothing about what is on it.
class Sheet : Panel
{
    readonly Action<string> tell;
    public Sheet(Action<string> tell) { this.tell = tell; DoubleBuffered = true; BackColor = Color.White; }
    protected override void OnMouseDown(MouseEventArgs e)
    {
        base.OnMouseDown(e);
        tell("sheet " + e.Button.ToString().ToLower() + " " + e.X + " " + e.Y);
        using (Graphics g = CreateGraphics()) g.FillEllipse(Brushes.Black, e.X - 6, e.Y - 6, 12, 12);
    }
}

static class Program
{
    [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr window);
    [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr window, IntPtr after, int x, int y, int width, int height, uint how);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr FindWindow(string kind, string title);
    [DllImport("user32.dll")] static extern IntPtr SetActiveWindow(IntPtr window);
    static string log;
    static Form form;

    static void Tell(string what) { File.AppendAllText(log, what + "\n"); form.Text = form.Name + " - " + what; }

    static T Put<T>(Control into, T control, int x, int y, int width, int height, string name = "") where T : Control
    {
        control.SetBounds(x, y, width, height);
        if (name != "") control.Text = name;
        into.Controls.Add(control);
        return control;
    }

    static Button Press(string name, int x, int y, Action what = null)
    {
        Button one = Put(form, new Button(), x, y, 110, 28, name);
        one.Click += delegate { if (what != null) what(); else Tell("pressed " + name); };
        return one;
    }

    static void Work()
    {
        form = new Quiet { Name = "Workshop", Text = "Workshop", StartPosition = FormStartPosition.Manual, Location = new Point(200, 120), ClientSize = new Size(760, 560) };
        // The old menus of Windows itself, and one that comes with the right button.
        var file = new MenuItem("&File", new[] { new MenuItem("&New", delegate { Tell("menu New"); }), new MenuItem("&Publish", delegate { Tell("menu Publish"); }) });
        form.Menu = new MainMenu(new[] { file });
        Press("Next", 20, 20);
        Press("Send", 140, 20);
        Press("Delete all", 260, 20);
        Press("Off", 380, 20).Enabled = false;
        Press("Idle", 500, 20, () => File.AppendAllText(log, "idle\n"));
        Press("Ask me", 20, 60, () => Tell("answered " + MessageBox.Show(form, "Shall the parcel go today?", "Parcel", MessageBoxButtons.OKCancel)));
        Press("Come up", 140, 60, () => { SetWindowPos(form.Handle, IntPtr.Zero, 0, 0, 0, 0, 3); SetForegroundWindow(form.Handle); Tell("came up"); });
        // Over all others, or right below the one that lies on top of everything.
        Press("Rise", 260, 60, () =>
        {
            IntPtr top = FindWindow(null, "On top");
            foreach (IntPtr after in top != IntPtr.Zero ? new[] { top } : new[] { new IntPtr(-1), new IntPtr(-2) })
                SetWindowPos(form.Handle, after, 0, 0, 0, 0, 0x13);
            Tell("rose");
        });
        Put(form, new Label(), 20, 104, 60, 20, "Name");
        Put(form, new TextBox(), 90, 100, 200, 24).TextChanged += (s, e) => Tell("name " + ((Control)s).Text);
        Put(form, new Label(), 300, 104, 70, 20, "Password");
        Put(form, new TextBox { UseSystemPasswordChar = true }, 380, 100, 200, 24).TextChanged += delegate { Tell("password"); };
        Put(form, new Label(), 20, 134, 60, 20, "Notes");
        var notes = Put(form, new TextBox { Multiline = true, AcceptsReturn = true, ScrollBars = ScrollBars.Vertical }, 90, 134, 200, 80);
        notes.TextChanged += delegate { Tell("notes " + notes.Text.Replace("\r\n", "|")); };
        Put(form, new CheckBox(), 320, 134, 120, 24, "Newsletter").CheckedChanged += (s, e) => Tell("newsletter " + ((CheckBox)s).Checked);
        Put(form, new RadioButton { Checked = true }, 320, 160, 60, 24, "Red");
        Put(form, new RadioButton(), 390, 160, 70, 24, "Green").CheckedChanged += delegate { Tell("green"); };
        Put(form, new Label(), 470, 138, 40, 20, "Size");
        var size = Put(form, new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList }, 520, 134, 120, 24);
        size.Items.AddRange(new object[] { "Small", "Medium", "Large" });
        size.SelectedIndexChanged += delegate { Tell("size " + size.Text); };
        Put(form, new LinkLabel(), 470, 164, 120, 20, "Help page").LinkClicked += delegate { Tell("pressed Help page"); };
        Put(form, new Label(), 20, 226, 60, 20, "Cities");
        var cities = Put(form, new ListBox { IntegralHeight = false }, 90, 226, 200, 120);
        for (int i = 1; i < 60; i++) cities.Items.Add("City " + i);
        cities.SelectedIndexChanged += delegate { Tell("city " + cities.SelectedItem); };
        cities.DoubleClick += delegate { Tell("opened " + cities.SelectedItem); };
        var tree = Put(form, new TreeView { HideSelection = false }, 320, 226, 160, 120);
        tree.Nodes.Add("Work").Nodes.Add("Letters");
        tree.Nodes.Add("Home");
        tree.AfterSelect += delegate { Tell("folder " + tree.SelectedNode.Text); };
        tree.AfterExpand += delegate { Tell("unfolded"); };
        var pages = Put(form, new TabControl(), 500, 226, 220, 120);
        pages.TabPages.Add("First");
        pages.TabPages.Add("Second");
        pages.SelectedIndexChanged += delegate { Tell("page " + pages.SelectedTab.Text); };
        var sheet = Put(form, new Sheet(Tell), 20, 370, 700, 150);
        sheet.ContextMenu = new ContextMenu(new[] { new MenuItem("Bigger", delegate { Tell("menu Bigger"); }) });
        form.Shown += delegate { Tell("ready"); form.Text = "Workshop"; };
    }

    static void Cover()
    {
        form = new Quiet { Name = "My letter", Text = "My letter", StartPosition = FormStartPosition.Manual, Location = new Point(180, 100), ClientSize = new Size(820, 640) };
        var box = Put(form, new TextBox { Multiline = true, Dock = DockStyle.Fill, Text = "Dear Ana, " }, 0, 0, 10, 10);
        box.TextChanged += delegate { File.AppendAllText(log, "changed\n"); };
        form.Activated += delegate { File.AppendAllText(log, "activated\n"); };
        form.Deactivate += delegate { File.AppendAllText(log, "deactivated\n"); };
        form.Shown += delegate { SetActiveWindow(form.Handle); box.Focus(); File.AppendAllText(log, "ready\n"); };
    }

    [STAThread]
    static void Main(string[] args)
    {
        log = args[0];
        SetProcessDPIAware();
        Application.EnableVisualStyles();
        if (args[1] == "work") Work(); else Cover();
        if (args[1] == "top") { form.TopMost = true; form.Text = "On top"; form.Bounds = new Rectangle(1100, 20, 200, 120); }
        Application.Run(form);
    }
}
