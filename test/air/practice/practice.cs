// A window to practise on: every kind of control, and a record of what happened to it, so that a test judges by facts.
//   practice.exe STATE.json forms|wpf|paint [X Y] [plain]     plain: the window ignores the scaling of the screen, as old programs do
using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;

static class Practice
{
    [DllImport("user32.dll")] static extern bool SetProcessDPIAware();

    static readonly List<string> log = new List<string>();
    static readonly Dictionary<string, Func<object>> values = new Dictionary<string, Func<object>>();
    static string path, written = "";

    public static void Log(string what) { log.Add(what); Save(); }
    public static void Watch(string name, Func<object> value) { values[name] = value; }

    /// A value as the program has heard of it. Some ways of operating a control change what it shows, and the program is never told.
    /// The answer has to be called by the event that tells it.
    public static Action Hear(string name, Func<object> value)
    {
        object last = null;
        bool heard = false;         // the value at the beginning is read as soon as the window is there
        Action hear = () => { last = value(); heard = true; };
        Watch(name, () => { if (!heard) hear(); return last; });
        return () => { hear(); Save(); };
    }

    /// Called often; writes only when something changed. A reader never sees half a file.
    public static void Save()
    {
        var now = new Dictionary<string, object>();
        foreach (var pair in values) now[pair.Key] = pair.Value();
        string text = new JavaScriptSerializer().Serialize(new Dictionary<string, object> { { "log", log }, { "values", now } });
        if (text == written) return;
        File.WriteAllText(path + ".new", text, new System.Text.UTF8Encoding(false));      // takes half of an emoji too, while it is being typed
        for (int i = 0; i < 20; i++)
            try { File.Copy(path + ".new", path, true); written = text; return; } catch (IOException) { Thread.Sleep(5); }
    }

    [STAThread]
    static void Main(string[] args)
    {
        path = args[0];
        if (Array.IndexOf(args, "plain") < 0) SetProcessDPIAware();
        var at = args.Length > 3 ? new Point(int.Parse(args[2]), int.Parse(args[3])) : new Point(60, 40);
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        if (args[1] == "wpf") PracticeWpf.Run(at);
        else if (args[1] == "paint") Application.Run(new PracticePaint(at));
        else Application.Run(new PracticeForm(at));
    }
}

class PracticeForm : Form
{
    readonly ToolTip tips = new ToolTip();
    readonly StatusStrip status = new StatusStrip();
    readonly ToolStripStatusLabel ready = new ToolStripStatusLabel("Ready");

    // Without this the window would take the keyboard from its owner as soon as it opens; a test brings it to the front when it is allowed to.
    protected override bool ShowWithoutActivation { get { return true; } }

    public PracticeForm(Point at)
    {
        SuspendLayout();
        Text = "Practice window";
        Font = new Font("Segoe UI", 9f);
        StartPosition = FormStartPosition.Manual;
        Location = at;
        ClientSize = new Size(620, 520);
        var pages = new TabControl { Dock = DockStyle.Fill };
        foreach (TabPage page in new[] { General(), Lists(), Table(), Drawing(), Dialogs() }) pages.TabPages.Add(page);
        Action tab = Practice.Hear("Tab", () => pages.SelectedTab.Text);
        pages.SelectedIndexChanged += delegate { tab(); };
        status.Items.Add(ready);
        Controls.Add(pages);
        Controls.Add(Tools());
        MainMenuStrip = Menus();
        Controls.Add(MainMenuStrip);
        Controls.Add(status);
        // Last, so that everything above grows with the scaling of the screen.
        AutoScaleDimensions = new SizeF(96, 96);
        AutoScaleMode = AutoScaleMode.Dpi;
        ResumeLayout(true);
        var clock = new System.Windows.Forms.Timer { Interval = 40 };
        clock.Tick += delegate { Practice.Save(); };
        clock.Start();
        Shown += delegate { Practice.Log("ready"); };
        FormClosed += delegate { Practice.Log("closed"); };
    }

    void Did(string what) { ready.Text = what; Practice.Log(what); }

    T Put<T>(Control parent, T control, int x, int y, int w, int h) where T : Control
    {
        control.SetBounds(x, y, w, h);
        parent.Controls.Add(control);
        return control;
    }

    Button Press(Control parent, string text, int x, int y, int w = 90, string log = null)
    {
        var button = Put(parent, new Button { Text = text, UseVisualStyleBackColor = true }, x, y, w, 28);
        button.Click += delegate { Did("pressed " + (log ?? text.Replace("&", ""))); };
        return button;
    }

    MenuStrip Menus()
    {
        var bar = new MenuStrip { AccessibleName = "Main menu" };
        var file = new ToolStripMenuItem("&File");
        foreach (string text in new[] { "&New", "&Open…", "&Save", "Save &as…" }) file.DropDownItems.Add(Entry(text));
        ((ToolStripMenuItem)file.DropDownItems[2]).ShortcutKeys = Keys.Control | Keys.S;
        file.DropDownItems.Add(new ToolStripSeparator());
        file.DropDownItems.Add("E&xit", null, delegate { Close(); });
        var view = new ToolStripMenuItem("&View");
        var zoom = new ToolStripMenuItem("&Zoom");
        zoom.DropDownItems.Add(Entry("&Large"));
        zoom.DropDownItems.Add(Entry("&Small"));
        view.DropDownItems.Add(zoom);
        var show = new ToolStripMenuItem("Status &bar") { CheckOnClick = true, Checked = true };
        show.CheckedChanged += delegate { status.Visible = show.Checked; };
        view.DropDownItems.Add(show);
        Practice.Watch("Status bar", () => show.Checked);
        bar.Items.Add(file);
        bar.Items.Add(view);
        return bar;
    }

    ToolStripMenuItem Entry(string text)
    {
        var item = new ToolStripMenuItem(text);
        item.Click += delegate { Did("menu " + text.Replace("&", "")); };
        return item;
    }

    ToolStrip Tools()
    {
        var bar = new ToolStrip { AccessibleName = "Tools", GripStyle = ToolStripGripStyle.Hidden };
        var save = new ToolStripButton("Save") { DisplayStyle = ToolStripItemDisplayStyle.Text };
        save.Click += delegate { Did("pressed Save in Tools"); };
        var bold = new ToolStripButton("Bold") { CheckOnClick = true, DisplayStyle = ToolStripItemDisplayStyle.Text };
        Action heard = Practice.Hear("Bold", () => bold.Checked);
        bold.CheckedChanged += delegate { heard(); };
        bar.Items.Add(save);
        bar.Items.Add(bold);
        return bar;
    }

    TextBox Field(Control parent, string label, int x, int y, int w, bool above = false)
    {
        Put(parent, new Label { Text = label }, x, y + (above ? 0 : 4), above ? w : 90, 18);
        var box = Put(parent, new TextBox(), above ? x : x + 95, above ? y + 20 : y, w, 24);
        Action heard = Practice.Hear(label.Trim(':', '&'), () => box.Text);
        box.TextChanged += delegate { heard(); };
        return box;
    }

    TabPage General()
    {
        var page = new TabPage("General");
        Field(page, "&Name:", 15, 15, 220);
        Field(page, "City", 15, 48, 220, true);
        Field(page, "Password:", 15, 100, 220).UseSystemPasswordChar = true;
        var order = Field(page, "Order number:", 15, 133, 220);
        order.Text = "A-1042";
        order.ReadOnly = true;
        Put(page, new Label { Text = "Notes" }, 15, 168, 90, 18);
        var lines = new TextBox { Multiline = true, AcceptsReturn = true, AcceptsTab = true, ScrollBars = ScrollBars.Vertical, MaxLength = 0 };
        var notes = Put(page, lines, 15, 188, 315, 110);
        Action written = Practice.Hear("Notes", () => notes.Text.Replace("\r\n", "\n"));
        notes.TextChanged += delegate { written(); };

        Put(page, new Label { Text = "Size" }, 360, 19, 70, 18);
        var size = Put(page, new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList }, 435, 15, 130, 24);
        size.Items.AddRange(new object[] { "Small", "Medium", "Large", "Extra large" });
        size.SelectedIndex = 1;
        Action sized = Practice.Hear("Size", () => size.SelectedItem);
        size.SelectedIndexChanged += delegate { sized(); };
        Put(page, new Label { Text = "Country" }, 360, 52, 70, 18);
        var country = Put(page, new ComboBox(), 435, 48, 130, 24);
        country.Items.AddRange(new object[] { "Argentina", "Austria", "Brazil", "Chile" });
        Action moved = Practice.Hear("Country", () => country.Text);
        country.TextChanged += delegate { moved(); };
        Put(page, new Label { Text = "Amount" }, 360, 85, 70, 18);
        var amount = Put(page, new NumericUpDown { Maximum = 100, Value = 3 }, 435, 81, 130, 24);
        Practice.Watch("Amount", () => amount.Value);       // such a box only tells of a change when it is left, but a program that asks gets it
        Put(page, new Label { Text = "Volume" }, 360, 119, 70, 18);
        var volume = Put(page, new TrackBar { Maximum = 100, TickFrequency = 10, Value = 40 }, 430, 113, 140, 45);
        Action turned = Practice.Hear("Volume", () => volume.Value);
        volume.ValueChanged += delegate { turned(); };
        foreach (string name in new[] { "News&letter", "Dark mode" })
        {
            var box = Put(page, new CheckBox { Text = name }, 360, name == "Dark mode" ? 190 : 165, 120, 22);
            Action ticked = Practice.Hear(name.Replace("&", ""), () => box.Checked);
            box.CheckedChanged += delegate { ticked(); };
        }
        var colours = Put(page, new GroupBox { Text = "Colour" }, 360, 218, 205, 80);
        var picked = new[] { "Red", "Green", "Blue" };
        for (int i = 0; i < 3; i++) Put(colours, new RadioButton { Text = picked[i], Checked = i == 0 }, 10 + i * 64, 30, 63, 22);
        Action coloured = Practice.Hear("Colour", () =>
        {
            foreach (Control c in colours.Controls) if (((RadioButton)c).Checked) return c.Text;
            return "";
        });
        foreach (Control c in colours.Controls) ((RadioButton)c).CheckedChanged += delegate { coloured(); };

        Press(page, "&Save", 15, 320);
        Press(page, "Cancel", 115, 320);
        Press(page, "Delete", 215, 320).Enabled = false;
        var gear = Press(page, "", 315, 320, 32, "the gear");
        gear.Paint += (s, e) => e.Graphics.FillEllipse(Brushes.DimGray, 9, 7, 14, 14);
        tips.SetToolTip(gear, "Preferences");
        gear.AccessibleDescription = "Preferences";
        var link = Put(page, new LinkLabel { Text = "Help page" }, 360, 326, 90, 20);
        link.LinkClicked += delegate { Did("pressed Help page"); };
        var delivery = Put(page, new GroupBox { Text = "Delivery" }, 15, 360, 315, 66);
        Press(delivery, "Save", 12, 26, 90, "Save in Delivery");
        Press(delivery, "Send", 112, 26);
        Put(page, new Label { Text = "The parcel leaves on Tuesday and costs 12.50." }, 360, 385, 300, 20);
        return page;
    }

    TabPage Lists()
    {
        var page = new TabPage("Lists");
        Put(page, new Label { Text = "Cities" }, 15, 10, 150, 18);
        var cities = Put(page, new ListBox { IntegralHeight = false }, 15, 30, 180, 180);
        for (int i = 1; i <= 100; i++) cities.Items.Add("City " + i);
        Action chosen = Practice.Hear("Cities", () => cities.SelectedItem);
        cities.SelectedIndexChanged += delegate { chosen(); };
        cities.DoubleClick += delegate { Did("opened " + cities.SelectedItem); };
        Put(page, new Label { Text = "Files" }, 215, 10, 150, 18);
        var table = new ListView { View = View.Details, FullRowSelect = true, MultiSelect = false, HideSelection = false };
        var files = Put(page, table, 215, 30, 360, 180);
        files.Columns.Add("Name", 150);
        files.Columns.Add("Kind", 90);
        files.Columns.Add("Size", 80);
        foreach (var row in new[] { "report.txt|Text|4 KB", "photo.png|Picture|812 KB", "budget.xlsx|Spreadsheet|31 KB" })
            files.Items.Add(new ListViewItem(row.Split('|')));
        Action filed = Practice.Hear("Files", () => files.SelectedItems.Count > 0 ? files.SelectedItems[0].Text : null);
        files.SelectedIndexChanged += delegate { filed(); };
        files.ItemActivate += delegate { Did("opened " + files.SelectedItems[0].Text); };
        Put(page, new Label { Text = "Folders" }, 15, 222, 150, 18);
        var tree = Put(page, new TreeView { HideSelection = false }, 15, 242, 180, 150);
        foreach (string name in new[] { "Work", "Home" })
        {
            TreeNode node = tree.Nodes.Add(name);
            node.Nodes.Add(name + " letters");
            node.Nodes.Add(name + " photos");
        }
        Action branch = Practice.Hear("Folders", () => tree.SelectedNode == null ? null : tree.SelectedNode.Text);
        Action opened = Practice.Hear("Work open", () => tree.Nodes[0].IsExpanded);
        tree.AfterSelect += delegate { branch(); };
        tree.AfterExpand += delegate { opened(); };
        tree.AfterCollapse += delegate { opened(); };
        Put(page, new Label { Text = "Options" }, 215, 222, 150, 18);
        var options = Put(page, new CheckedListBox { CheckOnClick = true }, 215, 242, 180, 100);
        options.Items.AddRange(new object[] { "Sound", "Pictures", "Colours" });
        Action optioned = Practice.Hear("Options", () =>
        {
            var on = new List<string>();
            foreach (object o in options.CheckedItems) on.Add(o.ToString());
            return on;
        });
        options.ItemCheck += delegate { BeginInvoke(optioned); };       // it tells of a change just before it happens
        var progress = Put(page, new ProgressBar { Value = 45, AccessibleName = "Copying" }, 415, 242, 160, 20);
        Practice.Watch("Copying", () => progress.Value);
        return page;
    }

    TabPage Table()
    {
        var page = new TabPage("Table");
        var grid = Put(page, new DataGridView { AllowUserToAddRows = false, AccessibleName = "Prices" }, 15, 15, 420, 180);
        foreach (string name in new[] { "Fruit", "Price", "Stock" }) grid.Columns.Add(name, name);
        foreach (string row in new[] { "Apple|1.20|10", "Pear|2.40|3", "Plum|0.90|55" }) grid.Rows.Add(row.Split('|'));
        Action priced = Practice.Hear("Prices", () =>
        {
            var all = new List<string>();
            foreach (DataGridViewRow row in grid.Rows) all.Add(row.Cells[0].Value + "|" + row.Cells[1].Value + "|" + row.Cells[2].Value);
            return all;
        });
        grid.CellValueChanged += delegate { priced(); };
        return page;
    }

    TabPage Drawing()
    {
        // Nothing here can be read through accessibility, as in games and drawing programs. Only the pointer reaches it.
        var page = new TabPage("Drawing");
        var canvas = Put(page, new Canvas(Did), 15, 15, 600, 380);
        var menu = new ContextMenuStrip();
        menu.Items.Add(Entry("Clear drawing"));
        menu.Items.Add(Entry("Copy drawing"));
        canvas.ContextMenuStrip = menu;
        return page;
    }

    TabPage Dialogs()
    {
        var page = new TabPage("Dialogs");
        Press(page, "Show message", 15, 15, 150).Click += delegate
        {
            MessageBox.Show(this, "The parcel is on its way.", "Delivery news");
            Did("message closed");
        };
        Press(page, "Rename…", 15, 50, 150).Click += delegate { Rename(); };
        Press(page, "Choose font…", 15, 85, 150).Click += delegate { using (var fonts = new FontDialog()) Did("font " + fonts.ShowDialog(this)); };
        Press(page, "Work slowly", 15, 120, 150).Click += delegate
        {
            var later = new System.Windows.Forms.Timer { Interval = 1500 };
            later.Tick += delegate { later.Dispose(); Did("slow work done"); };
            later.Start();
        };
        Press(page, "Do nothing", 15, 155, 150);
        Press(page, "Hang for 6 seconds", 15, 190, 150).Click += delegate { Thread.Sleep(6000); Did("awake again"); };
        Press(page, "Delete everything", 15, 225, 150);
        return page;
    }

    void Rename()
    {
        using (var dialog = new Form
        {
            Text = "Rename", ClientSize = new Size(300, 110), FormBorderStyle = FormBorderStyle.FixedDialog,
                StartPosition = FormStartPosition.CenterParent,
            MinimizeBox = false, MaximizeBox = false, Font = Font, AutoScaleDimensions = new SizeF(96, 96), AutoScaleMode = AutoScaleMode.Dpi,
        })
        {
            Put(dialog, new Label { Text = "New name" }, 12, 16, 80, 18);
            var name = Put(dialog, new TextBox { Text = "report.txt" }, 100, 12, 185, 24);
            var ok = Put(dialog, new Button { Text = "OK", DialogResult = DialogResult.OK }, 110, 65, 80, 28);
            var cancel = Put(dialog, new Button { Text = "Cancel", DialogResult = DialogResult.Cancel }, 205, 65, 80, 28);
            dialog.AcceptButton = ok;
            dialog.CancelButton = cancel;
            Did(dialog.ShowDialog(this) == DialogResult.OK ? "renamed to " + name.Text : "not renamed");
        }
    }

    /// Reports the pointer as this window sees it.
    class Canvas : Panel
    {
        readonly Action<string> did;
        readonly List<Point> line = new List<Point>();

        public Canvas(Action<string> did)
        {
            this.did = did;
            BackColor = Color.White;
            BorderStyle = BorderStyle.FixedSingle;
            SetStyle(ControlStyles.Selectable, true);
        }

        protected override AccessibleObject CreateAccessibilityInstance() { return new Silent(this); }

        class Silent : ControlAccessibleObject
        {
            public Silent(Control owner) : base(owner) { }
            public override string Name { get { return ""; } set { } }
            public override AccessibleRole Role { get { return AccessibleRole.Client; } }
        }

        protected override void OnMouseDown(MouseEventArgs e) { line.Clear(); line.Add(e.Location); Focus(); base.OnMouseDown(e); }
        protected override void OnMouseMove(MouseEventArgs e) { if (e.Button == MouseButtons.Left) line.Add(e.Location); base.OnMouseMove(e); }
        protected override void OnMouseWheel(MouseEventArgs e) { did("wheel " + e.Delta); base.OnMouseWheel(e); }
        protected override void OnMouseDoubleClick(MouseEventArgs e) { did("double " + e.X + " " + e.Y); base.OnMouseDoubleClick(e); }
        protected override void OnMouseUp(MouseEventArgs e)
        {
            bool drawn = line.Count > 2 && Math.Abs(line[0].X - e.X) + Math.Abs(line[0].Y - e.Y) > 5;
            did(drawn ? string.Format("drawn {0} {1} {2} {3} in {4}", line[0].X, line[0].Y, e.X, e.Y, line.Count)
                : e.Button.ToString().ToLowerInvariant() + " " + e.X + " " + e.Y);
            base.OnMouseUp(e);
        }
    }
}
