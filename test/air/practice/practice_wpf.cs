// The same idea with WPF, where names, lists and drop-downs work differently from the older controls.
using System;
using System.Collections.Generic;
using System.Collections.ObjectModel;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Data;
using System.Windows.Documents;
using System.Windows.Shapes;
using System.Windows.Threading;

/// Has no ToString, so accessibility tools are told only the name of this type, as in many real programs.
public class Song { public string Title { get; set; } public string Artist { get; set; } public bool Liked { get; set; } }

static class PracticeWpf
{
    static readonly StackPanel form = new StackPanel { Margin = new Thickness(12), Width = 330 };

    static void Row(string label, FrameworkElement control)
    {
        var row = new DockPanel { Margin = new Thickness(0, 4, 0, 4) };
        row.Children.Add(new TextBlock { Text = label, Width = 90 });
        row.Children.Add(control);
        form.Children.Add(row);
    }

    static ButtonBase Press(ButtonBase button, object content, string log)
    {
        button.Content = content;
        button.Margin = new Thickness(0, 4, 8, 4);
        button.Padding = new Thickness(10, 3, 10, 3);
        button.Click += delegate { Practice.Log("pressed " + log); };
        return button;
    }

    static FrameworkElementFactory Bound(Type type, DependencyProperty property, string path)
    {
        var part = new FrameworkElementFactory(type);
        part.SetBinding(property, new Binding(path));
        part.SetValue(FrameworkElement.MarginProperty, new Thickness(0, 0, 10, 0));
        return part;
    }

    public static void Run(System.Drawing.Point at)
    {
        var name = new TextBox();
        Row("Name:", name);
        Practice.Watch("Name", () => name.Text);
        form.Children.Add(new TextBlock { Text = "City", Margin = new Thickness(0, 4, 0, 0) });
        var city = new TextBox();
        form.Children.Add(city);
        Practice.Watch("City", () => city.Text);
        var password = new PasswordBox();
        Row("Password", password);
        Practice.Watch("Password", () => password.Password);
        var notes = new TextBox { AcceptsReturn = true, Height = 70, VerticalScrollBarVisibility = ScrollBarVisibility.Auto };
        Row("Notes", notes);
        Practice.Watch("Notes", () => notes.Text.Replace("\r\n", "\n"));
        var letter = new RichTextBox { Height = 60 };
        letter.Document = new FlowDocument(new Paragraph(new Run("Dear Bob,")));
        Row("Letter", letter);
        Practice.Watch("Letter", () => new TextRange(letter.Document.ContentStart, letter.Document.ContentEnd).Text.Trim());
        var size = new ComboBox { ItemsSource = new[] { "Small", "Medium", "Large" }, SelectedIndex = 1 };
        Row("Size", size);
        Practice.Watch("Size", () => size.SelectedItem);
        var volume = new Slider { Maximum = 100, Value = 40 };
        Row("Volume", volume);
        Practice.Watch("Volume", () => volume.Value);
        var dark = new CheckBox { Content = "_Dark mode" };
        form.Children.Add(dark);
        Practice.Watch("Dark mode", () => dark.IsChecked);
        var colours = new StackPanel { Orientation = Orientation.Horizontal };
        foreach (string text in new[] { "Red", "Green", "Blue" })
            colours.Children.Add(new RadioButton { Content = text, Margin = new Thickness(0, 0, 12, 0), IsChecked = text == "Red" });
        form.Children.Add(new GroupBox { Header = "Colour", Content = colours });
        Practice.Watch("Colour", () => { foreach (RadioButton b in colours.Children) if (b.IsChecked == true) return b.Content; return ""; });

        var buttons = new WrapPanel();
        // The caption is a picture and a text inside the button, so the button itself has no name.
        var content = new StackPanel { Orientation = Orientation.Horizontal };
        content.Children.Add(new Ellipse { Width = 10, Height = 10, Fill = System.Windows.Media.Brushes.Green });
        content.Children.Add(new TextBlock { Text = " Send letter" });
        buttons.Children.Add(Press(new Button(), content, "Send letter"));
        buttons.Children.Add(Press(new Button(), "_Save", "Save"));
        var bold = (ToggleButton)Press(new ToggleButton(), "Bold", "Bold");
        buttons.Children.Add(bold);
        Practice.Watch("Bold", () => bold.IsChecked);
        form.Children.Add(buttons);
        var more = new Expander { Header = "More options", Content = new TextBlock { Text = "Nothing else here" } };
        form.Children.Add(more);
        Practice.Watch("More options", () => more.IsExpanded);

        var right = new StackPanel { Margin = new Thickness(12), Width = 330 };
        var songs = new ObservableCollection<Song>();
        for (int i = 1; i <= 60; i++) songs.Add(new Song { Title = "Song " + i, Artist = "Artist " + (i % 7 + 1), Liked = i == 2 });
        var template = new FrameworkElementFactory(typeof(StackPanel));
        template.SetValue(StackPanel.OrientationProperty, Orientation.Horizontal);
        template.AppendChild(Bound(typeof(TextBlock), TextBlock.TextProperty, "Title"));
        template.AppendChild(Bound(typeof(TextBlock), TextBlock.TextProperty, "Artist"));
        var list = new ListBox { Height = 150, ItemsSource = songs, ItemTemplate = new DataTemplate { VisualTree = template } };
        right.Children.Add(new TextBlock { Text = "Songs" });
        right.Children.Add(list);
        Practice.Watch("Songs", () => list.SelectedItem == null ? null : ((Song)list.SelectedItem).Title);
        list.MouseDoubleClick += delegate { Practice.Log("opened " + ((Song)list.SelectedItem).Title); };
        var few = new ObservableCollection<Song>(new List<Song>(songs).GetRange(0, 4));
        var table = new DataGrid { Height = 150, Margin = new Thickness(0, 10, 0, 0), ItemsSource = few, CanUserAddRows = false };
        right.Children.Add(table);
        Practice.Watch("Table", () =>
        {
            var all = new List<string>();
            foreach (Song s in table.Items) all.Add(s.Title + "|" + s.Artist + "|" + s.Liked);
            return all;
        });
        var tree = new TreeView { Height = 90, Margin = new Thickness(0, 10, 0, 0) };
        var work = new TreeViewItem { Header = "Work" };
        work.Items.Add(new TreeViewItem { Header = "Letters" });
        tree.Items.Add(work);
        tree.Items.Add(new TreeViewItem { Header = "Home" });
        right.Children.Add(tree);
        Practice.Watch("Work open", () => work.IsExpanded);

        var menu = new Menu();
        var file = new MenuItem { Header = "_File" };
        foreach (string text in new[] { "_New", "_Open…" })
        {
            var item = new MenuItem { Header = text, InputGestureText = text == "_New" ? "Ctrl+N" : "" };
            item.Click += delegate { Practice.Log("menu " + text.Replace("_", "")); };
            file.Items.Add(item);
        }
        menu.Items.Add(file);
        var all_ = new DockPanel();
        DockPanel.SetDock(menu, Dock.Top);
        all_.Children.Add(menu);
        all_.Children.Add(form);
        all_.Children.Add(right);

        var window = new Window
        {
            Title = "Practice window", Content = all_, SizeToContent = SizeToContent.WidthAndHeight, ShowActivated = false,
            WindowStartupLocation = WindowStartupLocation.Manual,
        };
        window.SourceInitialized += delegate
        {
            double scale = PresentationSource.FromVisual(window).CompositionTarget.TransformToDevice.M11;
            window.Left = at.X / scale;
            window.Top = at.Y / scale;
        };
        var clock = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(40) };
        clock.Tick += delegate { Practice.Save(); };
        clock.Start();
        window.ContentRendered += delegate { Practice.Log("ready"); };
        window.Closed += delegate { Practice.Log("closed"); };
        new Application().Run(window);
    }
}
