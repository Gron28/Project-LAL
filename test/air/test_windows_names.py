"""What the screen helper for Windows calls the things in a real window. The window and the helper live on a desktop that nobody sees.

    python test_windows_names.py --show         no tests, but everything that the helper told of the window
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)]

# Ground says of itself that it can be pressed, as a browser says of the pane around a page, and of labels and cards that hear of a press.
WINDOW = r"""
using System.Windows;
using System.Windows.Automation;
using System.Windows.Automation.Peers;
using System.Windows.Automation.Provider;
using System.Windows.Controls;

class Ground : Canvas
{
    class Peer : FrameworkElementAutomationPeer, IInvokeProvider
    {
        public Peer(Ground owner) : base(owner) { }
        protected override AutomationControlType GetAutomationControlTypeCore() { return AutomationControlType.Pane; }
        protected override bool IsControlElementCore() { return true; }
        public override object GetPattern(PatternInterface pattern) { return pattern == PatternInterface.Invoke ? this : base.GetPattern(pattern); }
        public void Invoke() { }
    }
    protected override AutomationPeer OnCreateAutomationPeer() { return new Peer(this); }
}

/// A box that knows its label and does not say its name.
class Mute : TextBox
{
    class Peer : TextBoxAutomationPeer
    {
        public Peer(Mute owner) : base(owner) { }
        protected override string GetNameCore() { return ""; }
        protected override string GetAccessKeyCore() { return "Alt+D"; }
    }
    protected override AutomationPeer OnCreateAutomationPeer() { return new Peer(this); }
}

static class Names
{
    static T At<T>(Canvas parent, T what, double x, double y, double wide, double high = 26) where T : FrameworkElement
    {
        Canvas.SetLeft(what, x); Canvas.SetTop(what, y);
        what.Width = wide; what.Height = high;
        parent.Children.Add(what);
        return what;
    }

    static TextBlock Say(Canvas parent, string text, double x, double y, double wide = 150)
    {
        return At(parent, new TextBlock { Text = text }, x, y, wide, 18);
    }

    static Ground Card(Canvas parent, string text, double x, double y)
    {
        Ground card = At(parent, new Ground(), x, y, 150);
        Say(card, text, 0, 4, 140);
        return card;
    }

    [System.STAThread]
    static void Main()
    {
        var page = new Ground { Width = 860, Height = 560 };
        Say(page, "Order of a tent", 20, 10);
        Say(page, "Street and hall:", 20, 54);
        At(page, new TextBox(), 180, 50, 300);
        Say(page, "Zip and place *", 20, 94);
        At(page, new TextBox(), 180, 90, 80);
        At(page, new TextBox(), 270, 90, 100);
        At(page, new TextBox(), 380, 90, 100);
        TextBlock far = Say(page, "Código de puerta", 560, 500);
        AutomationProperties.SetLabeledBy(At(page, new Mute(), 180, 170, 300), far);
        Ground label = Card(page, "Colour", 20, 210);
        TextBox colour = At(page, new TextBox(), 180, 210, 300);
        AutomationProperties.SetName(colour, "Colour");
        AutomationProperties.SetLabeledBy(colour, label);
        Card(page, "Look up", 20, 250);
        AutomationProperties.SetName(At(page, new TextBox(), 180, 250, 300), "Look up");
        Ground around = At(page, new Ground(), 560, 210, 200);
        At(around, new CheckBox { Content = "Wrap it up" }, 0, 4, 150);
        AutomationProperties.SetName(around, "Wrap it up");
        Ground row = Card(page, "Feed the cat", 560, 260);
        AutomationProperties.SetName(At(row, new CheckBox(), 130, 4, 18, 18), "Feed the cat");
        Ground mug = At(page, new Ground(), 20, 300, 200, 50);
        Say(mug, "Blue mug", 5, 5);
        Say(mug, "Four are left", 5, 25);
        AutomationProperties.SetAcceleratorKey(At(page, new Button { Content = "Keep" }, 20, 380, 100), "Ctrl+K");
        At(page, new Button { Content = "Pack (Ctrl+Shift+P)" }, 140, 380, 200);
        At(page, new Button { Content = "\uE921" }, 380, 380, 100);
        AutomationProperties.SetName(At(page, new Button(), 500, 380, 100), "Lima\tHome");
        At(page, new TextBox { AcceptsReturn = true }, 20, 430, 460, 100);
        new Application().Run(new Window { Title = "Tent order", Content = page, Width = 900, Height = 640, Left = 20, Top = 20 });
    }
}
"""

# Speaks as Firefox does: everything in a place that can be pressed can be pressed as well, and the field for the address calls itself a drop-down
# list. It is also a program that gives no answer when it is asked for the label of a box.
BROWSER = r"""
using System;
using System.Windows.Automation;
using System.Windows.Automation.Provider;
using System.Windows.Automation.Text;
using System.Windows.Forms;

class Told : Panel, IRawElementProviderSimple, IInvokeProvider, IValueProvider, ITextProvider
{
    ControlType type; string name; bool press;

    public Told(Control parent, ControlType type, string name, bool press, int x, int y, int wide, int high)
    {
        this.type = type; this.name = name; this.press = press;
        SetBounds(x, y, wide, high);
        parent.Controls.Add(this);
    }
    protected override void WndProc(ref Message m)
    {
        if (m.Msg == 0x3D && m.LParam.ToInt64() == AutomationInteropProvider.RootObjectId)
            m.Result = AutomationInteropProvider.ReturnRawElementProvider(Handle, m.WParam, m.LParam, this);
        else base.WndProc(ref m);
    }
    public ProviderOptions ProviderOptions { get { return ProviderOptions.ServerSideProvider; } }
    public IRawElementProviderSimple HostRawElementProvider { get { return AutomationInteropProvider.HostProviderFromHandle(Handle); } }
    public object GetPatternProvider(int id)
    {
        bool typed = type == ControlType.ComboBox || type == ControlType.Edit;
        return id == InvokePatternIdentifiers.Pattern.Id && press || id == ValuePatternIdentifiers.Pattern.Id && typed
            || id == TextPatternIdentifiers.Pattern.Id && typed ? this : null;
    }
    public object GetPropertyValue(int id)
    {
        if (id == AutomationElementIdentifiers.ControlTypeProperty.Id) return type.Id;
        if (id == AutomationElementIdentifiers.NameProperty.Id) return name;
        if (id == AutomationElementIdentifiers.FrameworkIdProperty.Id) return "Gecko";
        if (id == AutomationElementIdentifiers.LabeledByProperty.Id && name == "") System.Threading.Thread.Sleep(2500);
        return id == AutomationElementIdentifiers.IsControlElementProperty.Id ? (object)true : null;
    }
    void IInvokeProvider.Invoke() { }
    public bool IsReadOnly { get { return false; } }
    public string Value { get { return ""; } }
    public void SetValue(string value) { }
    public ITextRangeProvider DocumentRange { get { return null; } }
    public SupportedTextSelection SupportedTextSelection { get { return SupportedTextSelection.None; } }
    public ITextRangeProvider[] GetSelection() { return new ITextRangeProvider[0]; }
    public ITextRangeProvider[] GetVisibleRanges() { return new ITextRangeProvider[0]; }
    public ITextRangeProvider RangeFromChild(IRawElementProviderSimple child) { return null; }
    public ITextRangeProvider RangeFromPoint(System.Windows.Point at) { return null; }
}

static class Browser
{
    [STAThread]
    static void Main()
    {
        var window = new Form { Text = "Tent shop", Width = 520, Height = 520 };
        new Told(window, ControlType.ComboBox, "Type an address", false, 10, 10, 400, 24);
        var card = new Told(window, ControlType.Group, "", true, 10, 60, 300, 120);
        new Told(card, ControlType.Text, "Green tent", true, 10, 10, 200, 20);
        new Told(card, ControlType.Text, "For three people", true, 10, 50, 200, 20);
        var form = new Told(window, ControlType.Group, "", true, 10, 200, 460, 160);
        new Told(form, ControlType.Text, "How many", true, 10, 10, 100, 24);
        new Told(form, ControlType.Edit, "", true, 130, 10, 200, 24);
        var small = new Told(window, ControlType.Group, "", true, 320, 60, 190, 120);
        new Told(small, ControlType.Text, "Nick", true, 5, 10, 55, 24);
        new Told(small, ControlType.Edit, "", true, 70, 10, 110, 24);
        new Told(new Told(small, ControlType.Group, "", true, 5, 50, 55, 24), ControlType.Text, "Door", true, 0, 0, 55, 24);
        new Told(small, ControlType.Edit, "", true, 70, 50, 110, 24);
        var page = new Told(window, ControlType.Document, "", false, 10, 370, 460, 90);
        new Told(page, ControlType.Text, "\uF007 For whom", false, 10, 10, 150, 24);
        new Told(page, ControlType.Edit, "", false, 200, 10, 200, 24);
        Application.Run(window);
    }
}
"""


def opened(folder, name, source, options):
    """A window of its own program, made here."""
    frame = pathlib.Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319"
    (folder / f"{name}.cs").write_text(source, encoding="utf-8")
    wpf = [f"-r:{frame / 'WPF' / part}.dll" for part in ("PresentationCore", "PresentationFramework", "WindowsBase", "UIAutomationProvider",
                                                         "UIAutomationTypes")]
    subprocess.run([frame / "csc.exe", "-nologo", "-codepage:65001", "-target:winexe", f"-out:{folder / name}.exe", *options, *wpf,
                    folder / f"{name}.cs"], check=True, stdin=subprocess.DEVNULL)
    return subprocess.Popen([folder / f"{name}.exe"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def inside(folder):
    """On the unseen desktop: opens the windows, looks twice and tells what the helper said."""
    from practice import unseen
    from air.basics import View
    from air.desktop.link import Link
    link, windows = Link([unseen.build(folder), folder], threading.Event(), avoid=(), show=False, log=folder / "desk.log"), []

    def seen(name, source, *options, last):
        windows.append(opened(folder, name, source, options))
        end, view = time.monotonic() + 20, View()
        while time.monotonic() < end and not any(e.name == last for e in view.elements):
            time.sleep(0.3)
            view = link.look()
        return view, [[e.role, e.name, getattr(e, "keys", ""), e.place] for e in view.elements]
    try:
        view, things = seen("names", WINDOW, "-r:System.Xaml.dll", last="Pack")
        again = [link.reread(e) for e in view.elements if e.role == "field"]
        _, browser = seen("browser", BROWSER, last="Type an address")
        times = [time.monotonic()]
        for _ in range(3):
            link.look()
            times.append(time.monotonic())
        print(json.dumps({"things": things, "again": [e and e.name for e in again], "browser": browser,
                          "seconds": min(b - a for a, b in zip(times, times[1:]))}))
    finally:
        link.close()
        for window in windows:
            window.kill()
            window.wait(10)


def told():
    from practice import unseen
    with tempfile.TemporaryDirectory(prefix="lal-air-names-", ignore_cleanup_errors=True) as folder:
        text, status = unseen.run([pathlib.Path(__file__).resolve(), "--inside", folder], 80, folder)
    if status or not text.strip().startswith("{"):
        raise RuntimeError(f"{status}: {text[-2000:]}")
    return json.loads(text)


@unittest.skipUnless(sys.platform == "win32", "only for Windows")
class Names(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.told = told()
        cls.things = [(role, name) for role, name, _, place in cls.told["things"] if place != "title bar"]
        cls.fields = [name for role, name in cls.things if role == "field"]
        cls.keys = {name: keys for _, name, keys, _ in cls.told["things"]}

    def test_a_page_that_hears_of_every_press_is_no_button(self):
        self.assertIn(("text", "Order of a tent"), self.things)
        self.assertEqual(self.things.count(("button", "")), 1, "only the one with a sign on it")

    def test_a_field_is_called_by_the_text_beside_it(self):
        self.assertIn("Street and hall", self.fields)

    def test_the_label_that_the_program_tells_comes_first(self):
        self.assertIn("Código de puerta", self.fields)

    def test_several_fields_of_one_label_are_told_apart(self):
        self.assertEqual([name for name in self.fields if name.startswith("Zip")], ["Zip and place", "Zip and place 2", "Zip and place 3"])

    def test_the_names_stay_when_a_field_is_read_again(self):
        self.assertEqual(self.told["again"], self.fields)
        self.assertGreater(len(self.fields), 5)

    def test_a_label_that_can_be_pressed_is_no_button_beside_its_field(self):
        self.assertIn(("field", "Colour"), self.things)
        self.assertNotIn(("button", "Colour"), self.things)

    def test_a_label_around_its_box_is_no_button(self):
        self.assertEqual([role for role, name in self.things if name == "Wrap it up"], ["check box"])

    def test_a_row_with_a_box_to_tick_stays(self):
        self.assertEqual([role for role, name in self.things if name == "Feed the cat"], ["button", "check box"])

    def test_a_button_with_the_name_of_a_field_stays(self):
        self.assertIn(("button", "Look up"), self.things)
        self.assertIn(("field", "Look up"), self.things)

    def test_a_card_that_can_be_pressed_stays_one_thing(self):
        self.assertIn(("button", "Blue mug Four are left"), self.things)
        self.assertNotIn(("text", "Blue mug"), self.things)

    def test_shortcuts_are_told(self):
        wanted = {"Keep": "Ctrl+K", "Pack": "Ctrl+Shift+P", "Código de puerta": "Alt+D", "Look up": "", "Lima": ""}
        self.assertEqual({name: self.keys.get(name) for name in wanted}, wanted)

    def test_a_sign_out_of_a_font_is_no_name(self):
        self.assertFalse([name for _, name in self.things if any("\ue000" <= c <= "\uf8ff" for c in name)])

    def test_firefox(self):
        """The field for the address can be typed into, a card of texts stays one button, and a form that hears of every press is none, however
        small it is.
        A label that can be pressed names its box and stays."""
        things = [(role, name) for role, name, _, place in self.told["browser"] if place != "title bar"]
        self.assertEqual(things, [("field", "Type an address"), ("button", "Green tent For three people"), ("field", "Nick"), ("button", "Door"),
                                  ("field", "Door"), ("field", "How many"), ("field", "For whom")])

    def test_a_program_that_does_not_tell_its_labels_costs_no_time(self):
        """This browser needs seconds for that question, each time. It is asked once."""
        self.assertLess(self.told["seconds"], 0.25)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--inside"]:
        inside(pathlib.Path(sys.argv[2]))
    elif sys.argv[1:] == ["--show"]:
        for thing in sum((things for name, things in told().items() if name in ("things", "browser")), []):
            print(*map(repr, thing))
    else:
        unittest.main()
