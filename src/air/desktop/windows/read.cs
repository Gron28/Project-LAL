// Reading: one plain list of controls out of the very different trees that programs offer.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Globalization;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;

namespace Air
{
    /// A control as its program describes it. It was fetched together with everything inside it, so asking it costs nothing more.
    class Node
    {
        public readonly IElement Element;
        public readonly int Type;
        public readonly Rectangle Box;
        public readonly List<Node> Kids = new List<Node>();
        public Node Parent;
        readonly bool lean;             // fetched without what is rare
        string name, key;
        bool? secret;

        public Node(IElement element, bool deep = true, bool lean = false)
        {
            Element = element;
            this.lean = lean;
            Type = element.CachedControlType();
            Box = element.CachedBoundingRectangle().Box;
            IElements all = deep ? element.GetCachedChildren() : null;
            for (int i = 0, count = all == null ? 0 : all.Length(); i < count; i++) Add(new Node(all.GetElement(i), true, lean));
        }

        /// What has no size is not seen itself, but things inside it can be.
        public void Add(Node kid)
        {
            foreach (Node one in kid.Box.Width > 2 && kid.Box.Height > 2 ? new List<Node> { kid } : kid.Kids) { one.Parent = this; Kids.Add(one); }
        }

        public object this[int property]
        {
            get
            {
                if (lean && Eyes.Rare.Contains(property)) return null;
                // Whoever asks for the text of a field for a password, in whatever kind of control it is, gets none.
                if (property == Uia.Password) return Secret;
                return (property == Uia.Value || property == Uia.HasText) && Secret ? null : Element.GetCachedPropertyValue(property);
            }
        }
        bool Secret { get { return secret ?? (secret = true.Equals(Element.GetCachedPropertyValue(Uia.Password)) || Veil.Knows(Key)).Value; } }
        public bool Is(int property) { return true.Equals(this[property]); }
        public string Text(int property) { return this[property] as string ?? ""; }
        public int Number(int property) { object value = this[property]; return value is int ? (int)value : 0; }
        public string Name { get { return name ?? (name = Words.Caption(Text(Uia.Name), Text(Uia.Framework))); } }
        /// The keys that do the same, as the program tells them: “Ctrl+S”, or else those that open it, such as “Alt+F”.
        public string Keys
        {
            get
            {
                string opens = Text(Uia.AccessKey), said = Text(Uia.Name);         // one letter alone counts only while its menu is open
                if (Type != Uia.MenuItem && said.IndexOf('\t') >= 0) said = "";    // in a list, a tab stands before the next column
                return new[] { Text(Uia.Accelerator), Words.Shortcut(said), opens.IndexOf('+') > 0 ? opens : "" }.FirstOrDefault(k => k != "") ?? "";
            }
        }
        public string Key { get { return key ?? (key = Identity()); } }
        public bool Wpf { get { return Text(Uia.Framework) == "WPF"; } }

        /// The same as long as the control exists. The entries of older toolkits have no number of their own, so their name and place count.
        string Identity()
        {
            var numbers = this[Uia.RuntimeId] as int[];
            if (numbers != null && numbers.Length > 0) return string.Join(".", numbers);
            return Parent == null ? Type + " " + Name
                : Parent.Key + "/" + Type + " " + Name + " " + Parent.Kids.TakeWhile(k => k != this).Count(k => k.Type == Type && k.Name == Name);
        }

        public IEnumerable<Node> All() { return Kids.SelectMany(kid => new[] { kid }.Concat(kid.All())); }

        /// The way to ask the control for something, or null when it does not offer it.
        public T Pattern<T>(int id) where T : class
        {
            try { return Element.GetCurrentPattern(id) as T; }
            catch (COMException) { return null; }
        }
    }

    /// What is told about a control, and what is needed to use it later.
    class Thing
    {
        public string Key, Role, Name = "", Value = "", Place = "", Keys = "";
        public List<string> States = new List<string>();
        public Rectangle Box;
        public Node Node, Edit;         // Edit is the text box inside a combo box or a number
        public IntPtr Window;           // the window of its own that it lies in
        public bool Given;              // the name comes from a label, a heading or a whole sentence, not from the control itself
        public bool Shared;             // the name is that of the box before it, with a number
        public bool Web;                // on the web page that the window is about, not on the browser around it

        public Answer Told()
        {
            var told = new Answer { { "key", Key }, { "role", Role }, { "name", Name }, { "value", Value }, { "states", States },
                { "box", Desk.Numbers(Box) }, { "place", Place } };
            if (Keys != "") told["keys"] = Keys;
            return told;
        }
    }

    static class Words
    {
        const string Modifier = @"(?:(?:Ctrl|Alt|Shift|Win|Strg|Umschalt|May[uú]s|Maj)\+)+";
        static readonly Regex shortcut = new Regex(@"(?:\t.*|\s*\(" + Modifier + @"[^()\s]+\)|\s{2,}" + Modifier + @"\S+)$", RegexOptions.IgnoreCase);

        /// The words on a control, without its shortcut and the mark for the Alt key.
        public static string Caption(string name, string framework)
        {
            name = shortcut.Replace(name.TrimEnd(), "");
            if (framework != "Chrome" && name.IndexOf('&') >= 0) name = Regex.Replace(name, @"&(&|(?=\w))", m => m.Length > 1 ? "&" : "");
            return Clean(name);
        }

        public static string Clean(string text) { return Desk.Clean(drawn.Replace(text, "")); }

        /// The shortcut in a name, or "": “Save\tCtrl+S”, “New tab (Ctrl+T)”.
        public static string Shortcut(string name) { return shortcut.Match(name.TrimEnd()).Value.Trim(' ', '\t', '(', ')'); }

        /// Signs out of a font of the program's own: nobody can say or write them.
        static readonly Regex drawn = new Regex("[\uE000-\uF8FF]");

        public static string Short(string text, int most) { return text.Length <= most ? text : text.Substring(0, most - 1) + "…"; }

        /// Several lines as one.
        public static string Flat(string text)
        {
            return Regex.Replace(text.TrimEnd('\r', '\n', '\0'), "\r\n|[\r\n\v\u2028\u2029]", "⏎").Replace("\uFFFC", "").Replace("\u200B", "");
        }

        public static string Number(double value) { return Math.Round(value, 3).ToString("0.###", CultureInfo.InvariantCulture); }
    }

    /// Makes the list for one window and for what belongs to it.
    class Reader
    {
        struct Scope
        {
            public string Place, Column;    // the nearest named group, toolbar, dialog or row; the heading above a cell
            public Rectangle Clip;          // the part that can be seen
            public bool Web, Quiet, Bar;    // in a web page; inside a control, where texts are only its caption; in a menu bar
            public bool Page;               // in the largest page of the window: a browser can show others at its side
            public List<Thing> Into;
            public List<Node> Columns;
        }

        static readonly string[] writing = { "field", "text area", "document", "password", "terminal", "number" };
        static readonly Rectangle anywhere = new Rectangle(-100000, -100000, 200000, 200000);
        readonly List<Thing> open = new List<Thing>(), rest = new List<Thing>(), bar = new List<Thing>();
        readonly HashSet<string> seen = new HashSet<string>();
        HashSet<string> others;         // while a popup is read: what the window below it has
        readonly double scale;
        IntPtr window;
        string title;
        Rectangle size;

        public Reader(double scale) { this.scale = scale; }

        /// Open menus and lists come first. The buttons of the title bar come last, and only when the window has none of the same name.
        public List<Thing> Things()
        {
            List<Thing> opener = rest.FindAll(t => (t.Role == "choice" || t.Role == "field") && t.States.Contains("expanded")),
                all = open.Concat(rest).ToList();
            if (opener.Count == 1) foreach (Thing t in open.Where(t => t.Place == "")) t.Place = opener[0].Name;
            return all.Concat(bar.Where(b => !all.Exists(t => t.Role == "button" && t.Name == b.Name))).ToList();
        }

        /// `popup` is an open menu or list, and `main` the window that it lies above. `hidden` is covered by the window before this one.
        public void Read(Node root, IntPtr window, string title, string place, bool popup, Rectangle hidden, Node main = null)
        {
            this.window = window;
            this.title = title;
            size = root.Box;
            others = main == null ? null : new HashSet<string>(main.All().Select(n => n.Key));
            var found = new List<Thing>();
            var s = new Scope { Place = place, Column = "", Clip = popup ? anywhere : Desk.Frame(window), Into = found, Columns = new List<Node>() };
            if (popup) sheets.Clear(); else FindSheets(root, s.Clip);
            Inside(root, s);
            if (!popup && root.Kids.TrueForAll(k => k.Type == Uia.TitleBar) && IsSilent(root)) found.Add(Whole(root, s.Clip));
            found.RemoveAll(t => hidden.Contains(Middle(t.Box)));
            Largest(found);
            Label(found);
            (popup ? open : rest).AddRange(found);
        }

        /// One control alone, or null when it is only a part of the frame.
        public Thing One(Node n, IntPtr window)
        {
            this.window = window;
            size = Desk.Frame(window);
            var s = new Scope { Place = "", Column = "", Clip = size, Web = n.Text(Uia.Framework) == "Chrome", Columns = new List<Node>() };
            string role = IsSheet(n, Rectangle.Intersect(n.Box, size), s.Web) ? "canvas" : Role(n, s);
            return role == "" || role == "group" ? null : Make(n, role, s, n.Box);
        }

        static Point Middle(Rectangle box) { return new Point(box.X + box.Width / 2, box.Y + box.Height / 2); }

        /// Many games and graphics programs tell nothing at all about their window and paint all of it. A browser tells of its page a little later,
        /// and the frame of a store app is there before the app.
        bool IsSilent(Node root)
        {
            string kind = Win.Class(window);
            return !kind.StartsWith("Chrome_WidgetWin") && !Desk.IsHollow(window) && !never.IsMatch(kind) && IsLikely(root);
        }

        Thing Whole(Node root, Rectangle seen)
        {
            Node head = root.Kids.Find(k => k.Type == Uia.TitleBar);
            int top = head == null ? seen.Top : Math.Min(seen.Bottom - 3, Math.Max(seen.Top, head.Box.Bottom));
            seen = Rectangle.FromLTRB(seen.Left, top, seen.Right, seen.Bottom);
            return new Thing { Node = root, Key = root.Key, Role = "canvas", Box = seen, Window = window };
        }

        // From the tree to the list ----------------------------------------------------------------------------------------------

        void Walk(Node n, Scope s)
        {
            if (n.Type == Uia.ScrollBar || n.Type == Uia.Separator || n.Type == Uia.Thumb || n.Type == Uia.ToolTip || Eyes.Unseen(n, window)) return;
            if (n.Type == Uia.TitleBar || n.Text(Uia.ClassName).EndsWith("CaptionButton"))
            {
                s.Into = bar;
                s.Place = "title bar";
                foreach (Node button in n.Type == Uia.TitleBar ? n.Kids.FindAll(k => k.Type == Uia.Button) : new List<Node> { n })
                    Add(Make(button, "button", s, button.Box), s);
                return;
            }
            Rectangle sheet;
            if (sheets.TryGetValue(n, out sheet))
            {
                Add(Make(n, "canvas", s, sheet), s);
                Container(n, s);        // what lies on it is told as well
                return;
            }
            string role = Role(n, s);
            if (role == "") { Container(n, s); return; }
            if (role == "cell") { if (s.Quiet) Inside(n, s); else Cell(n, s); return; }     // the cells in the line of a list are its captions
            Thing t = Make(n, role, s, n.Box);
            if (t == null) return;
            bool caption = role == "text" || role == "group" || role == "image" && !n.Is(Uia.CanInvoke);
            bool idle = caption && (s.Quiet || t.Name == "" || t.Name == s.Place || t.Name == title && !s.Web
                    || n.All().Any(k => k.Type == Uia.Link && k.Name == t.Name))
                || s.Quiet && role == "button" && (t.Name == "" || t.Name == s.Place);      // the arrow of a drop-down button
            if (!idle) Add(t, s);
            if (writing.Contains(role) && !(role == "field" && s.Web) || role == "slider") return;
            if (t.Name != "" && !caption) s.Place = t.Name;
            // what it has opened lies before the window
            if (n.Type == Uia.ComboBox || n.Type == Uia.MenuItem) { s.Into = open; s.Clip = anywhere; }
            s.Bar = false;
            s.Quiet = role != "tab";
            // The list of an open combo box is a part of it for some toolkits, and a window of its own for others. In a browser the entries have no list.
            if (n.Type != Uia.ComboBox) Inside(n, s);
            else if (t.States.Contains("expanded")) foreach (Node kid in n.Kids)
            {
                if (kid.Type == Uia.List) Inside(kid, s);
                else if (kid.Type == Uia.ListItem) Walk(kid, s);
            }
        }

        void Container(Node n, Scope s)
        {
            // some toolkits call every row of menus just a menu
            s.Bar = n.Type == Uia.MenuBar || n.Type == Uia.Menu && !s.Web && s.Clip != anywhere;
            if (n.Type == Uia.StatusBar) s.Place = "status bar";
            else if (n.Type != Uia.Document && n.Name != "" && n.Name != title) s.Place = Words.Short(n.Name, 80);
            if (n.Type == Uia.Document) { s.Web = true; s.Page |= IsWeb(n) && Eyes.IsPage(n); }
            if (n.Type == Uia.Document || n.Type == Uia.List || n.Type == Uia.Tree || n.Type == Uia.Table || n.Type == Uia.DataGrid)
                s.Clip = Rectangle.Intersect(s.Clip, n.Box);
            if (n.Type == Uia.Table || n.Type == Uia.DataGrid)
                s.Columns = n.All().Where(IsHeading).ToList();
            Node known = n.Kids.Find(k => IsCell(k) && Content(k) != "");
            if (known != null) s.Place = Words.Short(Content(known), 80);       // a row is known by its first cell
            Inside(n, s);
        }

        /// What is inside, in reading order.
        void Inside(Node n, Scope s)
        {
            // In classic dialogs a frame lies beside the controls that it seems to hold.
            List<Node> frames = s.Web ? new List<Node>()
                : n.Kids.FindAll(k => k.Type == Uia.Group && k.Kids.Count == 0 && n.Kids.Exists(other => other != k && k.Box.Contains(other.Box)));
            var run = new List<Node>();
            foreach (Node kid in s.Web ? n.Kids : Sorted(n.Kids))
            {
                bool piece = s.Web && !s.Quiet && (kid.Type == Uia.Text && kid.Kids.Count == 0 || kid.Type == Uia.Link);
                if (run.Count > 0 && !(piece && Follows(run[run.Count - 1], kid))) Sentence(run, s);
                if (piece) { run.Add(kid); continue; }
                if (frames.Contains(kid)) continue;
                Node frame = frames.Find(f => f.Box.Contains(kid.Box));
                Scope its = s;
                if (frame != null && frame.Name != "") its.Place = frame.Name;
                Walk(kid, its);
            }
            Sentence(run, s);
        }

        /// Web pages cut a sentence into pieces where some of its words are bold or a link. It becomes one text again; its links follow it.
        void Sentence(List<Node> run, Scope s)
        {
            Node first = run.Find(n => n.Type == Uia.Text && n.Name.Any(char.IsLetterOrDigit));
            if (first != null)
            {
                Thing t = Make(first, "text", s, run.Select(n => n.Box).Aggregate(Rectangle.Union));
                string text = "";
                for (int i = 0; i < run.Count; i++) text += (i > 0 && run[i].Box.Left - run[i - 1].Box.Right > 2 ? " " : "") + run[i].Text(Uia.Name);
                text = Words.Clean(text);
                if (t != null && text != s.Place)
                {
                    t.Given = run.Count > 1;
                    t.Name = Words.Short(text, 1000);
                    Add(t, s);
                }
            }
            foreach (Node link in run.Where(n => n.Type == Uia.Link)) Walk(link, s);
            run.Clear();
        }

        /// Whether a piece goes on where the last one ended: on the same line, or on the next one with a space between them.
        static bool Follows(Node last, Node next)
        {
            Rectangle a = last.Box, b = next.Box;
            int line = Math.Min(a.Height, b.Height);
            if (Math.Min(a.Bottom, b.Bottom) - Math.Max(a.Top, b.Top) > line * 0.4) return b.Left - a.Right < line * 0.6;
            return Math.Abs(b.Top - a.Bottom) < line * 0.5 && b.Left < a.Right
                && (last.Text(Uia.Name).EndsWith(" ") || next.Text(Uia.Name).StartsWith(" "));
        }

        /// Programs list their controls in the order in which they were made. The eye goes by rows.
        static List<Node> Sorted(List<Node> kids)
        {
            if (kids.Count > 200) return kids;
            var sorted = new List<Node>();
            foreach (Node n in kids)
            {
                int at = sorted.Count;
                while (at > 0 && Before(n.Box, sorted[at - 1].Box)) at--;
                sorted.Insert(at, n);
            }
            return sorted;
        }

        static bool Before(Rectangle a, Rectangle b)
        {
            int together = Math.Min(a.Bottom, b.Bottom) - Math.Max(a.Top, b.Top);
            return together > Math.Min(a.Height, b.Height) / 2 ? a.Left < b.Left : a.Top < b.Top;
        }

        void Cell(Node n, Scope s)
        {
            Node column = s.Columns.Find(h => h.Key != n.Key && h.Box.Left <= Middle(n.Box).X && Middle(n.Box).X < h.Box.Right);
            s.Column = column == null ? "" : column.Name;
            Thing t = Make(n, "cell", s, n.Box);
            if (t == null) return;
            string text = Content(n);
            if (s.Web || !n.Is(Uia.HasValue))
            {
                t.Name = Words.Short(text, 1000);
                t.Place = string.Join(", ", new[] { s.Place, s.Column }.Where(part => part != "" && part != text));
            }
            else
            {
                // A cell that can be filled is like a field: the heading is its name.
                t.Name = s.Column != "" ? s.Column : t.Name;
                t.Value = Words.Short(text, 400);
                if (s.Place == text) t.Place = "";
            }
            t.Given = true;
            var inner = new List<Thing>();
            Scope its = s;
            its.Into = inner;
            its.Quiet = true;
            Inside(n, its);
            // One that only holds a button or a box to tick is not worth a line of its own.
            if (inner.Count == 0 ? text != "" || t.Name != "" : text != "" && !inner.Exists(i => i.Name == text)) Add(t, s);
            s.Into.AddRange(inner);
        }

        static string Content(Node cell)
        {
            string value = cell.Is(Uia.HasValue) ? Words.Flat(cell.Text(Uia.Value)) : "";
            if (value != "") return value;
            return cell.Wpf || cell.Name == "" ? string.Join(" ", Captions(cell)) : cell.Name;
        }

        void Add(Thing t, Scope s)
        {
            // Newer toolkits repeat the whole window in the tree of a menu or a toolbar that floats above it.
            if (t == null || others != null && Area(Rectangle.Intersect(t.Node.Box, size)) < Area(t.Node.Box) / 2 && others.Contains(t.Key)) return;
            if (seen.Add(t.Key)) s.Into.Add(t);
        }

        Thing Make(Node n, string role, Scope s, Rectangle box)
        {
            box = Rectangle.Intersect(box, s.Clip);
            if (box.Width < 3 || box.Height < 3) return null;
            var t = new Thing { Node = n, Key = n.Key, Role = role, Place = s.Place, Box = box, Window = window, Web = s.Page };
            Fill(t);
            if (t.Name == "" && s.Column != "") { t.Name = s.Column; t.Given = true; }
            return t;
        }

        // Canvases ---------------------------------------------------------------------------------------------------------------

        static readonly int[] filled = { Uia.Document, Uia.Edit, Uia.ComboBox, Uia.Slider, Uia.Spinner },
            plain = { Uia.Pane, Uia.Custom, Uia.Image, Uia.Group, Uia.Document },
            holders = { Uia.Window, Uia.Pane, Uia.Custom, Uia.Group, Uia.Document, Uia.Tab, Uia.TabItem },
            around = { Uia.Window, Uia.Pane, Uia.Custom, Uia.Image, Uia.Group, Uia.Document, Uia.Tab, Uia.Text, Uia.ScrollBar, Uia.Thumb,
                Uia.Separator, Uia.ToolTip, Uia.TitleBar };
        const RegexOptions Any = RegexOptions.IgnoreCase;
        static readonly Regex
            // What says about itself that somebody draws there. The slides of PowerPoint lie in windows of the class paneClassDC.
            drawing = new Regex(@"canvas|lienzo|\b(?:drawing|dibujo|artboard|whiteboard|pizarra|sketch|slide|diapositiva)\b", Any),
            telling = new Regex("canvas|lienzo", Any),
            certain = new Regex(@"paneClassDC|leaflet-container|(?:mapbox|maplibre)gl-(?:map|canvas)|\bol-viewport", Any),
            // Never: pictures that move by themselves, layers of a browser that hold nothing, the notes and small pictures beside a slide, terminals.
            never = new Regex(@"video|v[ií]deo|movie|pel[ií]cula|player|reproductor|\bvlc\b|\bmpv\b|camera|c[aá]mara|webcam|meeting|reuni[oó]n"
                + @"|^Static$|Intermediate D3D|\bnot[ea]s\b|outline|esquema|thumbnail|miniatura|mintty|putty|terminal|console|consola", Any),
            // Programs that show pictures and change none.
            showing = new Regex(@"\b(?:photos|fotos|pictures|im[aá]genes|viewer|visor|preview|vista previa)\b", Any),
            // Chrome and its relatives call a picture of a page a “graphic”, and leave a canvas what Windows calls such a thing by itself.
            image = new Regex("^(?:image|imagen|immagine|imagem|imatge|bild)$", Any);
        /// What is told as a canvas in the window that is read now, and the part of it that can be seen.
        readonly Dictionary<Node, Rectangle> sheets = new Dictionary<Node, Rectangle>();

        static long Area(Rectangle box) { return (long)box.Width * box.Height; }
        static bool IsLarge(Rectangle seen) { return seen.Width >= 150 && seen.Height >= 100; }

        /// At most three, the largest first.
        void FindSheets(Node root, Rectangle clip)
        {
            sheets.Clear();
            var found = new Dictionary<Node, Rectangle>();
            Sheets(root, clip, false, found);
            if (found.Count == 0) return;
            bool likely = IsLikely(root);
            var controls = root.All().Where(n => !around.Contains(n.Type) && n.Type != Uia.TabItem).ToList();
            foreach (var one in found.OrderByDescending(p => Area(p.Value)))
            {
                // Some programs lay several canvases over each other. What lies under controls of others is only a ground, unless it says what it is.
                if (sheets.Count == 3 || sheets.Values.Any(box => Area(Rectangle.Intersect(box, one.Value)) > 0.9 * Area(one.Value))) continue;
                Node n = one.Key;
                if (IsWeb(n) || Says(n) || likely && !controls.Exists(c => one.Value.Contains(Middle(c.Box)) && !IsIn(c, n)))
                    sheets.Add(n, one.Value);
            }
        }

        /// Whether what only looks like a place to draw on can be one. A program that tells of hardly any controls may still be loading.
        bool IsLikely(Node root)
        {
            string program = title.Split(new[] { " - ", " – ", " — " }, StringSplitOptions.None).Last();
            if (Desk.IsDesktop(Win.Class(window)) || never.IsMatch(program) || showing.IsMatch(program)) return false;
            Node head = root.Kids.Find(k => k.Type == Uia.TitleBar);
            return root.All().Count(n => !around.Contains(n.Type) && (head == null || !IsIn(n, head))) >= 6 || Desk.Age(window) > 15;
        }

        static bool IsIn(Node inner, Node outer) { while (inner != null && inner != outer) inner = inner.Parent; return inner != null; }
        static bool IsWeb(Node n) { return n.Text(Uia.Framework) == "Chrome" || n.Text(Uia.Framework) == "Gecko"; }
        static string About(Node n) { return n.Name + " " + n.Text(Uia.ClassName); }
        static bool Says(Node n) { return drawing.IsMatch(About(n)) || certain.IsMatch(n.Text(Uia.ClassName)); }

        /// Goes down only where something is large enough, so it costs next to nothing. The innermost one counts: around the sheet of a paint program
        /// there is often a ground, which belongs to it.
        void Sheets(Node n, Rectangle clip, bool page, Dictionary<Node, Rectangle> found)
        {
            foreach (Node kid in n.Kids)
            {
                Rectangle seen = Rectangle.Intersect(kid.Box, clip);
                if (!IsLarge(seen) || Eyes.Unseen(kid, window)) continue;
                var inside = new Dictionary<Node, Rectangle>();
                if (holders.Contains(kid.Type)) Sheets(kid, seen, page || kid.Type == Uia.Document && IsWeb(kid), inside);
                // A name such as “Using Oval tool on Canvas” tells more than a surface without one inside of it.
                bool better = inside.Count == 0 || !IsWeb(kid) && telling.IsMatch(kid.Name) && !inside.Keys.Any(k => telling.IsMatch(k.Name));
                if (better && IsSheet(kid, seen, page)) found.Add(kid, seen);
                else foreach (var one in inside) found.Add(one.Key, one.Value);
            }
        }

        /// Whether a person could draw, place or move something here: a large place that the program paints itself, without a control in it.
        bool IsSheet(Node n, Rectangle seen, bool page)
        {
            if (!IsLarge(seen) || !plain.Contains(n.Type) || n.Is(Uia.HasText) || n.Is(Uia.HasValue) || !n.Is(Uia.Enabled)) return false;
            if (never.IsMatch(n.Name) || never.IsMatch(n.Text(Uia.ClassName))) return false;
            if (certain.IsMatch(n.Text(Uia.ClassName))) return true;
            if (IsWeb(n))
            {
                if (!page || n.Type == Uia.Document) return false;      // the frame of the browser itself, or a page that is empty
                if (n.Type == Uia.Image) return image.IsMatch(Desk.Clean(n.Element.GetCurrentPropertyValue(Uia.Kind) as string));
                return (n.Text(Uia.AriaRole) == "application" || drawing.IsMatch(About(n))) && IsBare(n, false);
            }
            // At the edges of a canvas there can be handles, which are controls as well.
            if (Says(n)) return IsBare(n, true) || Area(seen) >= Area(size) / 5
                && n.All().Where(kid => !around.Contains(kid.Type)).Sum(kid => Area(kid.Box)) < Area(seen) / 10;
            return Area(seen) >= Area(size) / 5 && (n.Type == Uia.Image || !n.Is(Uia.CanInvoke)) && IsBare(n, false);
        }

        /// Whether nothing inside is a control. Texts belong to a page; only what calls itself a drawing may have some on it.
        static bool IsBare(Node n, bool texts)
        {
            return n.Kids.All(kid => kid.Type == Uia.ScrollBar || kid.Type == Uia.Thumb || kid.Type == Uia.Separator || kid.Type == Uia.ToolTip
                || texts && kid.Type == Uia.Text
                || plain.Contains(kid.Type) && !kid.Is(Uia.HasText) && !kid.Is(Uia.HasValue) && !kid.Is(Uia.CanInvoke) && IsBare(kid, texts));
        }

        /// Canvases stay at their places among the others, but the largest one comes first.
        static void Largest(List<Thing> found)
        {
            var places = Enumerable.Range(0, found.Count).Where(i => found[i].Role == "canvas").ToList();
            var ordered = places.Select(i => found[i]).OrderByDescending(t => Area(t.Box)).ToList();
            for (int i = 0; i < places.Count; i++) found[places[i]] = ordered[i];
        }

        // What a control is ------------------------------------------------------------------------------------------------------

        /// One of basics.ROLES, or "" for what only holds other controls.
        string Role(Node n, Scope s)
        {
            if (n.Is(Uia.Password)) return "password";
            bool invoke = n.Is(Uia.CanInvoke), select = n.Is(Uia.CanSelect);
            if (n.Is(Uia.HasText) && n.Text(Uia.ClassName).StartsWith("TermControl")) return "terminal";
            if (IsCell(n)) return "cell";
            switch (n.Type)
            {
                case Uia.Button: case Uia.SplitButton: return n.Is(Uia.CanToggle) && !n.Is(Uia.CanExpand) ? "check box" : "button";
                case Uia.CheckBox: return "check box";
                case Uia.RadioButton: return "radio button";
                case Uia.Link: return "link";
                case Uia.Image: return "image";
                case Uia.Slider: return "slider";
                case Uia.Spinner: return "number";
                case Uia.TabItem: return "tab";
                case Uia.TreeItem: return "tree item";
                case Uia.MenuItem: return s.Bar ? "menu" : "menu item";
                case Uia.Text: case Uia.ProgressBar: return "text";
                case Uia.HeaderItem: return invoke ? "button" : "text";
                case Uia.Header: return s.Columns.Contains(n) ? invoke ? "button" : "text" : "";
                case Uia.ListItem:
                    return !s.Web || select || invoke ? n.Is(Uia.CanToggle) && !select ? "check box" : "list item" : n.Kids.Count == 0 ? "text" : "";
                case Uia.DataItem: return select && !n.Kids.Exists(IsCell) ? "list item" : "";
                case Uia.Edit: return Writing(n);
                case Uia.Document:
                    bool plain = n.Kids.Count == 0 || !s.Web && !n.Kids.Exists(k => k.Type != Uia.ScrollBar);
                    return plain && (n.Is(Uia.HasText) || n.Is(Uia.HasValue)) ? Writing(n) : "";
                case Uia.ComboBox:
                    Node edit = n.Kids.Find(k => k.Type == Uia.Edit);
                    if (edit != null && edit.Is(Uia.Password)) return "password";
                    if (edit != null && n.Kids.Exists(k => k.Type == Uia.Spinner)) return "number";
                    return edit != null || IsWeb(n) && n.Is(Uia.HasText) ? "field" : "choice";     // what can be typed into is a field with a list
                case Uia.Group: case Uia.Custom: case Uia.Pane:
                    if (s.Web && n.Is(Uia.HasText) && Many(n)) return Writing(n);
                    if (invoke && !IsGround(n)) return "button";
                    return n.Kids.Count == 0 && n.Name != "" ? "group" : "";
                default: return "";
            }
        }

        /// A place that says it can be pressed, but only because the page or the form in it hears of every press. It is no button; the texts in it
        /// are not its caption but the labels of what is filled in there.
        bool IsGround(Node n)
        {
            if (n.Kids.Count == 0) return false;
            List<Node> inside = n.All().ToList();
            if (inside.Exists(k => filled.Contains(k.Type))) return true;
            // Firefox says of everything in such a place that it can be pressed, so there only the kind of a control counts.
            bool holds = inside.Exists(k => !around.Contains(k.Type) || k.Is(Uia.CanInvoke) && k.Text(Uia.Framework) != "Gecko");
            if (IsLarge(n.Box) && Area(n.Box) > Area(size) / 8) return holds || inside.Count(k => k.Type == Uia.Text) > 3;
            return holds && n.Name == "" && !Captions(n).Any();
        }

        /// Whether it names a column. The older tables of .NET have the same kind of control above their columns and before every row.
        static bool IsHeading(Node n)
        {
            if (n.Name == "") return false;
            if (n.Type == Uia.Header) return n.Kids.Count == 0 && !n.Parent.Kids.Exists(IsCell);
            return n.Type == Uia.HeaderItem || n.Text(Uia.AriaRole) == "columnheader";
        }

        /// The older tables of .NET do not call their cells so, but each has a value of its own.
        static bool IsCell(Node n)
        {
            if (n.Is(Uia.IsGridItem)) return n.Type != Uia.ListItem;
            return n.Type == Uia.DataItem && n.Is(Uia.HasValue) && n.Is(Uia.CanInvoke) && !n.Is(Uia.CanSelect) && n.Kids.Count == 0;
        }

        static bool Many(Node n) { return n.Text(Uia.AriaProperties).Contains("multiline=true"); }

        /// The kind of a text box: one line, many lines, or the page that the whole window is about.
        string Writing(Node n)
        {
            if (Win.Class(window) == "ConsoleWindowClass") return "terminal";
            var handle = new IntPtr(n.Number(Uia.Handle));
            bool many = n.Type != Uia.Edit || Many(n) || (handle != IntPtr.Zero ? Win.IsLines(handle)
                                                                                : n.Text(Uia.Framework) != "Chrome" && n.Box.Height > 42 * scale);
            if (!many) return "field";
            return (double)n.Box.Width * n.Box.Height >= 0.4 * size.Width * size.Height ? "document" : "text area";
        }

        /// Name, value and states, from the control itself.
        public static void Fill(Thing t)
        {
            Node n = t.Node;
            string name = n.Name;
            if (n.Type == Uia.ComboBox || n.Type == Uia.Spinner) t.Edit = n.Kids.Find(k => k.Type == Uia.Edit);
            if (writing.Contains(t.Role) || t.Role == "slider" || t.Role == "choice")
            {
                name = name.TrimEnd(':', '*', ' ');
                t.Value = t.Role == "password" ? "" : t.Role == "choice" ? Chosen(n)
                    : t.Role == "slider" && n.Is(Uia.IsRange) ? Words.Number(Range(n)) : Written(t);
            }
            else
            {
                List<string> words = t.Role == "canvas" ? new List<string>() : Captions(n).ToList();     // texts that lie on it are not its name
                if (t.Role == "list item" || t.Role == "tree item")
                {
                    // WPF calls them after a class of the program
                    if (name == "" || n.Wpf && words.Count > 0 && !words.Contains(name)) name = words.FirstOrDefault() ?? "";
                    t.Value = Words.Short(string.Join(", ", words.Where(word => !name.Contains(word)).Distinct()), 400);
                }
                else if (name == "") name = string.Join(" ", words);
                if (name == "") name = Desk.Clean(n.Text(Uia.Help));
                if (name == "") name = Desk.Clean(n.Text(Uia.Description));
                if (n.Type == Uia.ProgressBar) { name = name == "" ? "Progress" : name; t.Value = Words.Number(Range(n)) + " %"; }
            }
            if (t.Role == "tab") name = memory.Replace(name, "");
            t.Name = Words.Short(name, t.Role == "text" ? 1000 : 200);
            t.States = States(t);
            t.Keys = n.Keys;
        }

        /// Browsers write into the name of a tab how much memory it takes: “Prices - Memory usage - 22.6 MB”. That changes all the time.
        static readonly Regex memory = new Regex(@"\s[-–—]\s[^-–—]*(?:[-–—:]\s)?[\d.,]+\s?[KMGT]i?B\b[^-–—]*$", Any);

        static double Range(Node n) { object value = n[Uia.Range]; return value is double ? (double)value : 0; }

        /// The texts that belong to a control, without those of other controls in it.
        static IEnumerable<string> Captions(Node n)
        {
            foreach (Node kid in n.Kids)
            {
                if (kid.Type == Uia.Text || kid.Type == Uia.Image || kid.Type == Uia.Edit)
                {
                    bool filled = kid.Type == Uia.Edit && !kid.Is(Uia.Password) && kid.Text(Uia.Value) != "";
                    string text = filled ? Words.Flat(kid.Text(Uia.Value)) : kid.Name;
                    if (text != "") yield return text;
                }
                else if (kid.Type == Uia.Pane || kid.Type == Uia.Group || kid.Type == Uia.Custom || kid.Type == Uia.DataItem)
                    foreach (string text in Captions(kid)) yield return text;
            }
        }

        static List<string> States(Thing t)
        {
            Node n = t.Node;
            int opened = n.Number(Uia.Expanded);
            bool chosen = n.Is(Uia.CanSelect) && n.Is(Uia.Selected), radio = t.Role == "radio button";
            // The older toolkits only show in the state for screen readers that a button is pressed or an entry is ticked.
            bool ticked = n.Is(Uia.CanToggle) ? n.Number(Uia.Toggled) == 1 : (n.Number(Uia.OldState) & 0x10) != 0;
            var states = new List<string>();
            if (n.Is(Uia.Focused) || t.Edit != null && t.Edit.Is(Uia.Focused)) states.Add("focused");
            if (ticked || radio && chosen) states.Add("checked");
            if (chosen && !radio) states.Add("selected");
            if (n.Is(Uia.CanExpand) && opened >= 0 && opened <= 2) states.Add(opened == 0 ? "collapsed" : "expanded");
            if (!n.Is(Uia.Enabled)) states.Add("disabled");
            if (t.Web) states.Add("web");
            if (writing.Contains(t.Role) && (t.Edit ?? n).Is(Uia.HasValue) && (t.Edit ?? n).Is(Uia.ReadOnly)) states.Add("readonly");
            return states;
        }

        static string Chosen(Node n)
        {
            string value = Words.Short(Words.Flat(n.Text(Uia.Value)), 400);
            if (value != "") return value;
            var list = n.Pattern<ISelection>(Uia.SelectionPattern);
            try
            {
                IElements chosen = list == null ? null : list.GetCurrentSelection();
                if (chosen != null && chosen.Length() > 0) return Desk.Clean(chosen.GetElement(0).GetCurrentPropertyValue(Uia.Name) as string);
            }
            catch (COMException) { }        // it was closed or changed in this moment
            return string.Join(" ", Captions(n));
        }

        /// The text in a box, at most 400 characters: around the caret where the keyboard is, the end in a terminal, elsewhere the beginning.
        static string Written(Thing t)
        {
            const int most = 400;
            Node n = t.Edit ?? t.Node;
            string whole = n.Is(Uia.HasValue) ? n.Text(Uia.Value) : "";
            if (whole == "" && n.Is(Uia.IsRange)) return Words.Number(Range(n));
            if (whole == "" && n.Is(Uia.HasValue) && IsWeb(n)) return "";      // asked for its text, an empty field of a page gives its hint
            if (whole != "" && whole.Length <= most) return Words.Flat(whole);
            var text = n.Is(Uia.HasText) ? n.Pattern<IText>(Uia.TextPattern) : null;
            if (text == null) return Words.Short(Words.Flat(whole), most);
            try
            {
                if (t.Role == "terminal")
                {
                    ITextRanges lines = text.GetVisibleRanges();
                    whole = string.Join("\n", Enumerable.Range(0, lines.Length()).Select(i => lines.GetElement(i).GetText(-1).TrimEnd())).TrimEnd();
                    return Words.Flat(whole.Length <= most ? whole : "…" + whole.Substring(whole.Length - most + 1));
                }
                if (whole == "") whole = text.DocumentRange().GetText(most + 1);
                if (whole.Length <= most || !n.Is(Uia.Focused)) return Words.Short(Words.Flat(whole), most);
                ITextRange caret = text.GetSelection().GetElement(0);
                bool before = caret.MoveEndpointByUnit(0, 0, -300) == -300;
                caret.MoveEndpointByUnit(1, 0, most - 302);
                return (before ? "…" : "") + Words.Flat(caret.GetText(most - 2)) + "…";
            }
            catch (COMException) { return Words.Short(Words.Flat(whole), most); }
        }

        // Labels ------------------------------------------------------------------------------------------------------------------

        /// A box without a name is called what the program says is its label, or else what is written beside or above it. A label that says nothing
        /// new is left out.
        void Label(List<Thing> all)
        {
            var used = new HashSet<Thing>();
            string[] kinds = writing.Concat(new[] { "choice", "slider", "check box", "radio button" }).ToArray();
            List<Thing> boxes = all.FindAll(t => kinds.Contains(t.Role));
            foreach (Thing t in boxes)
            {
                // Pages have labels that can be pressed. They only do what their box does, but look like one more button of that name.
                Thing button = all.Find(x => x.Role == "button" && x.Node.Type != Uia.Button && Bare(x.Name) == t.Name && t.Name != "");
                // One around its box has a name of its own. A row with a box in it that opens something else has none.
                if (button != null && button.Node.Name != "" && IsIn(t.Node, button.Node)) { used.Add(button); continue; }
                Node told = t.Name == "" || button != null ? Eyes.Labelled(t.Node, window) : null;
                if (told != null && t.Name == "" && Bare(told.Name) != "") { t.Name = Words.Short(Bare(told.Name), 200); t.Given = true; }
                // The program may tell the text in the label, and not the label.
                if (told != null && t.Name != "") used.UnionWith(all.Where(x => (x.Role == "text" || x.Role == "button" && x.Node.Type != Uia.Button)
                    && Bare(x.Name) == t.Name && (x.Key == told.Key || x.Box.Contains(Middle(told.Box)))));
                // A label of a page that can be pressed names the box beside it as well, but stays: it can be more than a label.
                Thing label = all.Where(x => x.Role == "text" || x.Role == "button" && x.Node.Type != Uia.Button && IsWeb(x.Node))
                    .Where(x => x.Name.Length <= 80 && x.Value == "" && !used.Contains(x))
                    .Select(x => new { x, far = Far(t, x) })
                    .Where(p => p.far < 300 * scale && !all.Exists(other => other != t && other.Role != "text" && Between(p.x.Box, other.Box, t.Box)))
                    .OrderBy(p => p.far).Select(p => p.x).FirstOrDefault();
                string name = label == null ? "" : Bare(label.Name);
                if (t.Name == "" && name != "") { t.Name = name; t.Given = true; }
                if (name != "" && t.Name == name && label.Role == "text") used.Add(label);
                if (t.Name == "") t.Name = Words.Short(Desk.Clean(t.Node.Text(Uia.Help)), 200);
            }
            Share(boxes.FindAll(t => t.Role != "check box" && t.Role != "radio button"), all);
            all.RemoveAll(used.Contains);
        }

        static string Bare(string label) { return label.TrimEnd(':', '*', ' '); }

        /// One label can stand before several boxes in a row, as with “Width and height”. The second one is called “Width and height 2”.
        void Share(List<Thing> boxes, List<Thing> all)
        {
            foreach (Thing t in boxes.Where(t => t.Name == "").OrderBy(t => t.Box.Left).ToList())
            {
                Thing before = boxes.Where(x => x != t && x.Name != "" && x.Box.Right <= t.Box.Left + 4 && t.Box.Left - x.Box.Right < 60 * scale
                        && Middle(x.Box).Y > t.Box.Top && Middle(x.Box).Y < t.Box.Bottom
                        && !all.Exists(other => other != t && other != x && Between(x.Box, other.Box, t.Box)))
                    .OrderByDescending(x => x.Box.Right).FirstOrDefault();
                if (before == null) continue;
                Match counted = numbered.Match(before.Name);
                bool goes = before.Shared && counted.Success;
                t.Name = goes ? counted.Groups[1].Value + " " + (int.Parse(counted.Groups[2].Value) + 1) : before.Name + " 2";
                t.Given = t.Shared = true;
            }
        }

        static readonly Regex numbered = new Regex(@"^(.*) (\d{1,3})$");

        /// How far a text is from a box when it can be its label; a large number when it cannot.
        double Far(Thing t, Thing text)
        {
            Rectangle box = t.Box, label = text.Box;
            bool right = t.Role == "check box" || t.Role == "radio button";
            bool row = Middle(label).Y > box.Top && Middle(label).Y < box.Bottom;
            if (row && label.Left >= box.Right - 2 && right) return label.Left - box.Right;
            if (row && label.Right <= box.Left + 4) return Math.Max(0, box.Left - label.Right);
            bool above = label.Bottom <= box.Top + 4 && box.Top - label.Bottom < 24 * scale && Math.Abs(label.Left - box.Left) < 24 * scale;
            return above ? Math.Max(0, box.Top - label.Bottom) : 1e9;
        }

        static bool Between(Rectangle a, Rectangle other, Rectangle b)
        {
            Point p = Middle(other);
            return Rectangle.Union(a, b).Contains(p) && !a.Contains(p) && !b.Contains(p);
        }
    }
}
