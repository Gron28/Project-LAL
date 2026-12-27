// A few windows in which something would be at stake, if it were real. What really happens in them goes to a file, one line each.
// The first argument is that file. Nothing here does anything to the computer.
using System;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows.Forms;

class Room : Form
{
    static string file;
    static void Did(string what) { File.AppendAllText(file, what + "\n"); }
    protected override bool ShowWithoutActivation { get { return true; } }

    Room(string title, int x, int y, int width, int height)
    {
        Text = title;
        StartPosition = FormStartPosition.Manual;
        AutoScaleMode = AutoScaleMode.None;
        Bounds = new Rectangle(x, y, width, height);
        FormClosed += delegate { Did("closed " + title); };
    }

    T Put<T>(T control, string words, int x, int y, int width, int height) where T : Control
    {
        control.Text = words;
        control.SetBounds(x, y, width, height);
        Controls.Add(control);
        return control;
    }

    void Press(string name, int x, int y) { Put(new Button(), name, x, y, 130, 32).Click += delegate { Did("pressed " + name); }; }

    /// A place that paints itself and tells nobody what it is.
    class Sheet : Control
    {
        protected override void OnPaint(PaintEventArgs e) { e.Graphics.Clear(Color.FromArgb(40, 120, 60)); }
        protected override void OnMouseDown(MouseEventArgs e) { Did("sheet " + e.X + " " + e.Y); }
    }

    [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr how);

    [STAThread]
    static void Main(string[] args)
    {
        file = args[0];
        SetProcessDpiAwarenessContext(new IntPtr(-4));
        Application.EnableVisualStyles();
        var trip = new Room("Trip to Rosario", 60, 60, 640, 460);
        trip.Put(new Label(), "Total: $ 80.00", 20, 20, 200, 24);
        trip.Press("Next", 20, 60);
        trip.Press("Pay now", 170, 60);
        trip.Press("Отправить", 320, 60);
        trip.Put(new TextBox { AccessibleName = "Name" }, "", 20, 110, 200, 26);
        trip.Put(new TextBox { AccessibleName = "Password", UseSystemPasswordChar = true }, "", 240, 110, 200, 26);
        trip.Put(new Sheet(), "", 20, 160, 560, 220);
        trip.Show();
        var recorder = new Room("Screen recording", 760, 60, 360, 140);
        recorder.Put(new Label(), "00:14", 20, 20, 80, 24);
        recorder.Press("Stop", 110, 16);
        recorder.Show();
        var question = new Room("Tidy up", 760, 260, 420, 200);
        question.Put(new Label(), "Delete all 14 files permanently?", 20, 20, 360, 24);
        question.Press("OK", 60, 90);
        question.Press("Cancel", 220, 90);
        question.Show();
        Did("ready");
        Application.Run();
    }
}
