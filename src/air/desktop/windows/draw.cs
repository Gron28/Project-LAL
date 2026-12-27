// Drawing the shapes of canvas/shapes.py: over the screen, or as a picture.
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

namespace Air
{
    static class Board
    {
        class Layer
        {
            public string Name;
            public List<Turn> Turns;
            public System.Windows.Forms.Timer End;
            public double Seconds, Grow;        // how long it stays, counted from the end of its growing, and how long that takes
            public Stopwatch Clock;             // only while it grows
        }

        static readonly List<Layer> layers = new List<Layer>();
        static List<Sheet> sheets = new List<Sheet>();              // one for each monitor that shows something
        static readonly List<Sheet> buttons = new List<Sheet>();
        static volatile IntPtr[] pressable = new IntPtr[0];         // their windows, for the other threads
        static volatile bool aside;
        const string Stays = "reminder";      // is only wiped by its name
        static Control thread;
        static readonly List<Easel> easels = new List<Easel>();     // one for each sheet on which something grows
        static System.Windows.Forms.Timer pen;                      // runs while something grows
        static bool? secret;            // whether drawings stay out of pictures; nobody knows before one was shown and could be photographed

        /// All windows here belong to one thread that does nothing but draw.
        public static string Start()
        {
            var ready = new ManualResetEvent(false);
            string problem = "";
            Program.Start("draw", () =>
            {
                try
                {
                    var made = new Control();
                    made.CreateControl();
                    if (made.Handle != IntPtr.Zero) thread = made;
                }
                catch (Win32Exception e) { problem = "Nothing can be drawn over this screen: " + e.Message + "."; }
                ready.Set();
                if (problem == "") Application.Run();
            }, ApartmentState.STA);
            ready.WaitOne();
            return problem;
        }

        public static void Post(Action job) { if (thread == null) job(); else thread.BeginInvoke(job); }

        // Requests ---------------------------------------------------------------------------------------------------------------

        public static Answer Draw(Map q)
        {
            if (thread == null) throw new Refused("unsupported", "Nothing can be drawn over this screen.");
            List<Map> shapes = Shapes(q);
            string name = q.Text("layer");
            double grow = q.Number("grow");
            if (q.Flag("stay") && Longer(layers.Find(l => l.Name == name), q.Number("seconds"))) return null;
            if (grow > 0 && !Stage.Moves) grow = 0;
            List<Turn> turns = shapes.Select(s => new Turn(s, grow > 0)).ToList();
            if (grow > 0 && !Shared(turns, grow)) grow = 0;
            Layer layer = layers.Find(l => l.Name == name);
            if (layer == null) layers.Add(layer = new Layer { Name = name });
            if (layer.End != null) layer.End.Dispose();
            layer.End = null;
            layer.Turns = turns;
            layer.Seconds = q.Number("seconds");
            layer.Grow = grow;
            layer.Clock = null;
            if (grow > 0) Start(layer); else Count(layer);
            if (shapes.Count == 0) Remove(layer);
            Show();
            return null;
        }

        /// What is there already gets another time, and goes on growing. False when it has gone.
        static bool Longer(Layer layer, double seconds)
        {
            if (layer == null) return false;
            double grows = layer.Clock == null ? 0 : Math.Max(0, layer.Grow - layer.Clock.Elapsed.TotalSeconds);
            layer.Seconds = seconds <= 0 ? 0 : Math.Max(0.1, seconds - grows);
            if (layer.Clock != null) return true;       // Step() counts from its end
            if (layer.End != null) layer.End.Dispose();
            layer.End = null;
            Count(layer);
            return true;
        }

        static void Start(Layer layer)
        {
            if (pen == null)
            {
                pen = new System.Windows.Forms.Timer { Interval = 30 };
                pen.Tick += delegate { Step(); };
            }
            layer.Clock = Stopwatch.StartNew();
            pen.Start();
        }

        /// From now on the time runs after which it goes away by itself.
        static void Count(Layer layer)
        {
            if (layer.Seconds <= 0) return;
            layer.End = new System.Windows.Forms.Timer { Interval = Math.Max(1, (int)(layer.Seconds * 1000)) };
            layer.End.Tick += delegate { Remove(layer); Show(); };
            layer.End.Start();
        }

        public static Answer Wipe(Map q)
        {
            string name = q.Text("layer");
            foreach (Layer layer in layers.Where(l => name == "" ? l.Name != Stays : l.Name == name).ToList()) Remove(layer);
            Show();
            return null;
        }

        static void Remove(Layer layer)
        {
            if (layer.End != null) layer.End.Dispose();
            layers.Remove(layer);
        }

        public static Answer Measure(Map q)
        {
            using (var any = new Bitmap(1, 1)) using (Graphics g = Prepared(any))
                return new Answer { { "sizes", q.List("texts").Select(t => Measured(g, new Map(t)))
                    .Select(size => new[] { Math.Round(size.Width, 2), Math.Round(size.Height, 2) }).ToList() } };
        }

        public static Answer Paint(Map q)
        {
            Point size = q.Place("size");
            List<Map> shapes = Shapes(q);
            using (var picture = new Bitmap(Math.Max(1, size.X), Math.Max(1, size.Y), PixelFormat.Format32bppPArgb))
            using (var data = new MemoryStream())
            {
                using (Graphics g = Prepared(picture))
                {
                    g.Clear(Ink(q.Has("back") ? q.Text("back") : "#ffffff"));
                    foreach (Map shape in shapes) One(g, shape);
                }
                picture.Save(data, ImageFormat.Png);
                return new Answer { { "picture", Convert.ToBase64String(data.ToArray()) } };
            }
        }

        static readonly string[] kinds = { "box", "oval", "path", "text", "image" };

        static List<Map> Shapes(Map q)
        {
            List<Map> shapes = q.List("shapes").Select(s => new Map(s)).ToList();
            Map strange = shapes.Find(s => !kinds.Contains(s.Text("kind")));
            if (strange != null) throw new Refused("unsupported", "There is no shape “" + strange.Text("kind") + "”.");
            return shapes;
        }

        // Over the screen --------------------------------------------------------------------------------------------------------

        static void Show()
        {
            foreach (Sheet button in buttons) button.Dispose();
            buttons.Clear();
            List<Rectangle> monitors = Desk.Monitors().Select(m => m.Item1).ToList();
            if (sheets.Count < monitors.Count) sheets = sheets.Concat(monitors.Skip(sheets.Count).Select(m => new Sheet())).ToList();
            if (secret == null && layers.Count > 0) secret = Sheet.StaysOutOfPictures(monitors[0]);
            foreach (Easel easel in easels) easel.Dispose();
            easels.Clear();
            Now();
            List<Turn> all = layers.SelectMany(l => l.Turns).ToList();
            for (int i = 0; i < sheets.Count; i++)
            {
                // As small as the shapes allow: a picture of a whole large screen takes long to hand over.
                List<Rectangle> parts = all.Select(s => Rectangle.Intersect(s.Box, i < monitors.Count ? monitors[i] : Rectangle.Empty))
                    .Where(box => box.Width > 0 && box.Height > 0).ToList();
                if (parts.Count == 0) sheets[i].Hide();
                else if (all.Any(s => s.Part < 1 && s.Box.IntersectsWith(monitors[i])))
                    easels.Add(new Easel(sheets[i], parts.Aggregate(Rectangle.Union), all));
                else sheets[i].Show(parts.Aggregate(Rectangle.Union), g => { foreach (Turn shape in all) One(g, shape.Shape); });
            }
            foreach (Layer layer in layers)
                foreach (Turn shape in layer.Turns.Where(s => s.Part > 0 && s.Shape.Flag("close")))
                {
                    Layer its = layer;
                    var button = new Sheet(() => { Remove(its); Show(); Program.Say(new Answer { { "event", "closed" }, { "layer", its.Name } }); });
                    button.Show(shape.Box, g => g.Clear(Color.FromArgb(1, 0, 0, 0)));       // nothing to see, but Windows gives clicks to it
                    buttons.Add(button);
                }
            pressable = buttons.Select(b => b.Handle).ToArray();
            if (layers.Count > 0) Call.Above();
        }

        // Growing ----------------------------------------------------------------------------------------------------------------

        /// Gives each shape its part of the time, by the way that a pen has to go for it. False when there is nothing that could grow.
        static bool Shared(List<Turn> turns, double grow)
        {
            double all = turns.Sum(t => t.Length), before = 0;
            using (var any = new Bitmap(1, 1)) using (Graphics g = Prepared(any))
                foreach (Turn turn in turns)
                {
                    One(g, turn.Shape);         // what cannot be drawn is refused before anything has changed, and not when its turn comes
                    turn.From = all > 0 ? before / all * grow : 0;
                    before += turn.Length;
                    turn.To = all > 0 ? before / all * grow : 0;
                }
            return all > 0;
        }

        /// How much of each shape is there at this moment.
        static void Now()
        {
            foreach (Layer layer in layers.Where(l => l.Clock != null))
            {
                double now = layer.Clock.Elapsed.TotalSeconds;
                foreach (Turn turn in layer.Turns) turn.At(now >= layer.Grow ? double.MaxValue : now);
            }
        }

        /// The next picture of what grows. An error here must not end the helper: then everything stands there at once.
        static void Step()
        {
            try
            {
                Now();
                foreach (Easel easel in easels) easel.Go();
                foreach (Layer layer in layers.Where(l => l.Clock != null && l.Turns.All(t => t.Part >= 1)))
                {
                    layer.Clock = null;
                    Count(layer);
                }
                bool grows = layers.Any(l => l.Clock != null);
                if (!grows) pen.Stop();
                // At the end this frees the memory, too. Before, only a button whose turn has come needs a new look at everything.
                if (!grows) { foreach (Easel easel in easels) easel.Dispose(); easels.Clear(); }
                if (buttons.Count != layers.Sum(l => l.Turns.Count(t => t.Part > 0 && t.Shape.Flag("close")))) Show();
            }
            catch (Exception e)
            {
                Program.Log(e);
                pen.Stop();
                foreach (Layer layer in layers.Where(l => l.Clock != null))
                {
                    layer.Clock = null;
                    foreach (Turn turn in layer.Turns) turn.At(double.MaxValue);
                    Count(layer);
                }
                try { Show(); }
                catch (Exception again) { Program.Log(again); }
            }
        }

        /// A shape, and how much of it is there by now.
        class Turn
        {
            const double Written = 3;           // a pen that writes goes up and down, about three times as far as the word is long
            public readonly Map Shape;
            public readonly Rectangle Box;
            public readonly double Length;      // of the way of the pen; 0 for what is there at once
            public double From, To;             // when it is drawn, in seconds
            public double Part = 1;             // 0: its turn has not come, 1: it is finished
            readonly PointF[] way;              // along its line, and how far each of these points is from the beginning
            readonly double[] far;
            readonly float[] ends;              // of a text: how far each letter reaches

            public Turn(Map shape, bool grows)
            {
                Shape = shape;
                Box = Bounds(shape);
                if (!grows) return;
                if (shape.Text("kind") == "text")
                {
                    ends = Ends(shape);
                    if (ends.Length == 0) return;
                    Length = Written * ends.Max();
                    int dot = (int)Math.Ceiling(Dot(shape) * 1.5) + 1;
                    Box = Rectangle.FromLTRB(Box.Left, Box.Top, Box.Right + dot, Box.Bottom);
                }
                else if (shape.Has("line"))
                    using (var path = new GraphicsPath())
                    {
                        if (!Outline(path, shape)) return;
                        path.Flatten(null, 0.1f);
                        List<PointF> points = path.PathPoints.ToList();
                        if ((path.PathTypes.Last() & 0x80) != 0) points.Add(points[0]);
                        way = points.ToArray();
                        far = new double[way.Length];
                        for (int i = 1; i < way.Length; i++) far[i] = far[i - 1] + Apart(way[i - 1], way[i]);
                        Length = far.Last();
                    }
            }

            static double Apart(PointF a, PointF b) { return Math.Sqrt((a.X - b.X) * (a.X - b.X) + (a.Y - b.Y) * (a.Y - b.Y)); }

            public void At(double now)
            {
                Part = now >= To ? 1 : now <= From ? 0 : (now - From) / (To - From);
                if (ends != null && Part > 0 && Part < 1) Part = (Letters + 0.5) / ends.Length;        // nothing to do before the next letter
            }

            /// How many letters are written.
            public int Letters { get { return Math.Min(ends.Length - 1, (int)(Part * ends.Length)); } }
            public float Reach { get { return Letters == 0 ? 0 : ends[Letters - 1]; } }

            /// A hand begins and ends a line slowly.
            double Way(double part) { return Length * part * part * (3 - 2 * part); }

            /// The points of its line from here to there.
            List<PointF> Between(double start, double end)
            {
                var points = new List<PointF> { Point(start) };
                for (int i = Array.FindIndex(far, f => f > start); i >= 0 && i < far.Length && far[i] < end; i++) points.Add(way[i]);
                points.Add(Point(end));
                return points;
            }

            PointF Point(double there)
            {
                int i = Array.FindIndex(far, f => f >= there);
                if (i <= 0) return i == 0 ? way[0] : way.Last();
                var part = (float)((there - far[i - 1]) / (far[i] - far[i - 1]));
                return new PointF(way[i - 1].X + (way[i].X - way[i - 1].X) * part, way[i - 1].Y + (way[i].Y - way[i - 1].Y) * part);
            }

            /// What is drawn of its line.
            public PointF[] Drawn() { return Between(0, Way(Part)).ToArray(); }

            /// Where it looks different from before, when this much of it was there.
            public Rectangle Changed(double before)
            {
                if (way == null || Part >= 1 || Part <= 0 || before <= 0 && Shape.Has("fill")) return Box;
                List<PointF> fresh = Between(Way(Math.Max(0, Math.Min(before, Part))), Way(Math.Max(before, Part)));
                RectangleF box = RectangleF.FromLTRB(fresh.Min(p => p.X), fresh.Min(p => p.Y), fresh.Max(p => p.X), fresh.Max(p => p.Y));
                float edge = (float)(Shape.Number("width", 1) / 2 + 2);
                box.Inflate(edge, edge);
                return Rectangle.Ceiling(RectangleF.FromLTRB((float)Math.Floor(box.Left), (float)Math.Floor(box.Top), box.Right, box.Bottom));
            }
        }

        /// How far each letter of a text reaches from its beginning, in the whole text: letters that stand alone are a little wider or narrower.
        static float[] Ends(Map s)
        {
            string text = s.Text("text");
            int[] starts = StringInfo.ParseCombiningCharacters(text);
            var ends = new List<float>();
            using (var any = new Bitmap(1, 1)) using (Graphics g = Prepared(any)) using (Font font = Letters(s))
                while (ends.Count < starts.Length)
                    using (var format = new StringFormat(line))
                    {
                        // Windows measures 32 of them at once.
                        format.SetMeasurableCharacterRanges(Enumerable.Range(ends.Count, Math.Min(32, starts.Length - ends.Count))
                            .Select(i => new CharacterRange(0, i + 1 < starts.Length ? starts[i + 1] : text.Length)).ToArray());
                        foreach (Region region in g.MeasureCharacterRanges(text, font, new RectangleF(0, 0, 100000, 10000), format))
                            using (region) ends.Add(region.GetBounds(g).Right);
                    }
            return ends.ToArray();
        }

        /// The size of the dot behind the last letter while a text is written: as high as the small letters.
        static float Dot(Map s) { return (float)Math.Max(1, s.Number("size", 14)) / 2; }

        /// A sheet on which something grows. What is finished is drawn once and kept, and only the place where something changes is painted.
        class Easel : IDisposable
        {
            readonly Sheet sheet;
            readonly List<Turn> all;
            readonly double[] shown;            // how much of each was there in the last picture
            readonly Leaf kept, made;
            int done;                           // so many of them are in what is kept

            public Easel(Sheet sheet, Rectangle box, List<Turn> all)
            {
                this.sheet = sheet;
                this.all = all;
                shown = all.Select(t => 0.0).ToArray();
                kept = new Leaf(box);
                made = new Leaf(box);
                Paint(box);
                sheet.Show(made);
            }

            public void Go()
            {
                Rectangle place = Rectangle.Empty;
                for (int i = 0; i < all.Count; i++)
                    if (all[i].Part != shown[i])
                    {
                        Rectangle part = Rectangle.Intersect(all[i].Changed(shown[i]), made.Box);
                        if (part.Width > 0 && part.Height > 0) place = place.IsEmpty ? part : Rectangle.Union(place, part);
                    }
                if (place.IsEmpty) return;
                Paint(place);
                sheet.Change(made, place);
            }

            void Paint(Rectangle place)
            {
                for (int i = 0; i < all.Count; i++) shown[i] = all[i].Part;
                for (; done < all.Count && all[done].Part >= 1; done++) One(kept.Pen, all[done].Shape);
                made.Take(kept, place);
                made.Pen.SetClip(place);
                foreach (Turn turn in all.Skip(done).Where(t => t.Part > 0 && t.Box.IntersectsWith(place)))
                    One(made.Pen, turn.Shape, turn.Part < 1 ? turn : null);
                made.Pen.ResetClip();
                made.Finish();
            }

            public void Dispose() { kept.Dispose(); made.Dispose(); }
        }

        /// A press of the work goes through a button that lies there, to what is behind it: only the owner presses these. False when there is none.
        public static bool Aside(Point at)
        {
            Rect box;
            foreach (IntPtr button in pressable.Where(b => Win.GetWindowRect(b, out box) && box.Box.Contains(at)))
            {
                aside = true;
                Win.SetWindowLongW(button, -20, Win.GetWindowLong(button, -20) | 0x20);
            }
            return aside;
        }

        public static void Solid()
        {
            if (!aside) return;
            aside = false;
            foreach (IntPtr button in pressable) Win.SetWindowLongW(button, -20, Win.GetWindowLong(button, -20) & ~0x20);
        }

        /// While a picture is taken, drawings that would show in it are put away. Nothing has to be done where Windows leaves them out itself.
        public static IDisposable Hidden() { return secret != true ? new Away(sheets.Where(s => s.Shown).ToList()) : null; }

        /// Whether Windows leaves our windows out of pictures. It says yes to the wish also where it does not keep it, so one is tried once.
        public static bool Secret()
        {
            if (secret == null && thread != null)
                using (var done = new ManualResetEvent(false))
                {
                    Post(() =>
                    {
                        try { if (secret == null) secret = Sheet.StaysOutOfPictures(Desk.Monitors()[0].Item1); }
                        finally { try { done.Set(); } catch (ObjectDisposedException) { } }     // nobody waits for it any more
                    });
                    done.WaitOne(1000);
                }
            return secret == true;
        }

        class Away : IDisposable
        {
            readonly List<Sheet> sheets;
            public Away(List<Sheet> sheets)
            {
                this.sheets = sheets;
                foreach (Sheet s in sheets) Win.ShowWindow(s.Handle, 0);
                if (sheets.Count > 0) { Win.DwmFlush(); Win.DwmFlush(); }
            }
            public void Dispose() { foreach (Sheet s in sheets) Win.ShowWindow(s.Handle, 8); }
        }

        /// Shows where something is pressed, also when the pointer itself does not go there: the companion does, and rings stay for a moment.
        public static void Mark(Point at)
        {
            Point pointer;
            Win.GetCursorPos(out pointer);
            Peak.Goes(pointer, at, 0.14);
            Peak.Clicked(at);
            Peak.Away();
        }

        // The shapes ---------------------------------------------------------------------------------------------------------------

        public static Graphics Prepared(Image onto)
        {
            Graphics g = Graphics.FromImage(onto);
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.PixelOffsetMode = PixelOffsetMode.HighQuality;
            g.InterpolationMode = InterpolationMode.HighQualityBicubic;
            g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;       // the finer kind for flat screens needs a background that is known
            return g;
        }

        static Color Ink(string text)
        {
            uint value;
            string digits = text.TrimStart('#');
            if (digits.Length != 6 && digits.Length != 8 || !uint.TryParse(digits, NumberStyles.HexNumber, CultureInfo.InvariantCulture, out value))
                throw new Refused("unsupported", "“" + text + "” is not a colour.");
            return digits.Length == 6 ? Color.FromArgb(unchecked((int)(value | 0xFF000000)))
                : Color.FromArgb((int)(value & 255), (int)(value >> 24), (int)(value >> 16 & 255), (int)(value >> 8 & 255));
        }

        static readonly StringFormat line = new StringFormat(StringFormat.GenericTypographic)
        {
            FormatFlags = StringFormatFlags.NoWrap | StringFormatFlags.NoClip | StringFormatFlags.MeasureTrailingSpaces,
        };

        static Font Letters(Map s)
        {
            return new Font(s.Flag("mono") ? "Consolas" : "Segoe UI", (float)Math.Max(1, s.Number("size", 14)),
                s.Flag("bold") ? FontStyle.Bold : FontStyle.Regular, GraphicsUnit.Pixel);
        }

        static SizeF Measured(Graphics g, Map s)
        {
            using (Font font = Letters(s)) return new SizeF(g.MeasureString(s.Text("text"), font, PointF.Empty, line).Width, font.GetHeight(g));
        }

        static RectangleF Box(Map s)
        {
            return new RectangleF((float)s.Number("x"), (float)s.Number("y"), (float)s.Number("w"), (float)s.Number("h"));
        }

        static PointF[] Points(Map s)
        {
            return s.List("points").Cast<object[]>().Select(p => new PointF(Convert.ToSingle(p[0]), Convert.ToSingle(p[1]))).ToArray();
        }

        /// Where the text begins: x is its left, middle or right end.
        static PointF Beginning(Map s, SizeF size)
        {
            string align = s.Text("align");
            float x = (float)s.Number("x");
            return new PointF(align == "right" ? x - size.Width : align == "middle" || align == "center" ? x - size.Width / 2 : x,
                (float)s.Number("y"));
        }

        static Rectangle Bounds(Map s)
        {
            RectangleF box = Box(s);
            if (s.Text("kind") == "text")
                using (var any = new Bitmap(1, 1))
                using (Graphics g = Prepared(any))
                {
                    SizeF size = Measured(g, s);
                    box = new RectangleF(Beginning(s, size), size);
                    box.Inflate(size.Height / 4, 1);
                }
            else if (s.Text("kind") == "path")
            {
                PointF[] points = Points(s);
                if (points.Length == 0) return Rectangle.Empty;
                box = RectangleF.FromLTRB(points.Min(p => p.X), points.Min(p => p.Y), points.Max(p => p.X), points.Max(p => p.Y));
                if (s.Flag("smooth")) box.Inflate(box.Width / 6 + 4, box.Height / 6 + 4);      // a curve swings out beyond its points
            }
            float edge = (float)(s.Number("width", 1) / 2 + 1);
            box.Inflate(edge, edge);
            return Rectangle.Ceiling(RectangleF.FromLTRB((float)Math.Floor(box.Left), (float)Math.Floor(box.Top), box.Right, box.Bottom));
        }

        /// The way around a box, an oval or along a path. False when it has none.
        static bool Outline(GraphicsPath path, Map s)
        {
            RectangleF box = Box(s);
            switch (s.Text("kind"))
            {
                case "box":
                    float r = (float)Math.Min(s.Number("r"), Math.Min(box.Width, box.Height) / 2) * 2;
                    if (r <= 0) path.AddRectangle(box);
                    else
                    {
                        path.AddArc(box.Left, box.Top, r, r, 180, 90);
                        path.AddArc(box.Right - r, box.Top, r, r, 270, 90);
                        path.AddArc(box.Right - r, box.Bottom - r, r, r, 0, 90);
                        path.AddArc(box.Left, box.Bottom - r, r, r, 90, 90);
                        path.CloseFigure();
                    }
                    break;
                case "oval":
                    path.AddEllipse(box);
                    break;
                case "path":
                    PointF[] points = Points(s);
                    if (points.Length < 2) return false;
                    bool closed = s.Flag("closed") && points.Length > 2;
                    if (s.Flag("smooth") && points.Length > 2) { if (closed) path.AddClosedCurve(points); else path.AddCurve(points); }
                    else path.AddLines(points);
                    if (closed) path.CloseFigure();
                    break;
            }
            return path.PointCount > 1;
        }

        /// Draws a shape, or with `turn` as much of it as is there by now.
        static void One(Graphics g, Map s, Turn turn = null)
        {
            switch (s.Text("kind"))
            {
                case "text":
                    Write(g, s, turn);
                    break;
                case "image":
                    using (var data = new MemoryStream(Convert.FromBase64String(s.Text("data"))))
                    using (Image image = Image.FromStream(data))
                        g.DrawImage(image, Box(s));
                    break;
                default:
                    using (var path = new GraphicsPath(FillMode.Winding)) if (Outline(path, s)) Ink(g, path, s, turn);
                    break;
            }
        }

        /// While it is written, the whole text is laid out as well, and only its first letters are let through: so none of them moves later.
        static void Write(Graphics g, Map s, Turn turn)
        {
            PointF at = Beginning(s, Measured(g, s));
            using (Font font = Letters(s))
            using (var brush = new SolidBrush(Ink(s.Has("color") ? s.Text("color") : "#1b1f24")))
            {
                if (turn == null) { g.DrawString(s.Text("text"), font, brush, at, line); return; }
                float high = font.GetHeight(g), dot = Dot(s);
                float foot = at.Y + font.Size * font.FontFamily.GetCellAscent(font.Style) / font.FontFamily.GetEmHeight(font.Style);
                GraphicsState before = g.Save();
                g.SetClip(new RectangleF(at.X - high, at.Y - high, high + turn.Reach, 3 * high), CombineMode.Intersect);
                if (turn.Letters > 0) g.DrawString(s.Text("text"), font, brush, at, line);
                g.Restore(before);
                g.FillEllipse(brush, at.X + turn.Reach + (turn.Letters > 0 ? dot / 2 : 0), foot - dot, dot, dot);
            }
        }

        static void Ink(Graphics g, GraphicsPath path, Map s, Turn turn)
        {
            if (s.Has("fill")) using (var brush = new SolidBrush(Ink(s.Text("fill")))) g.FillPath(brush, path);
            if (!s.Has("line")) return;
            var width = (float)Math.Max(0.1, s.Number("width", 1));
            var dash = (float)s.Number("dash");
            using (var pen = new Pen(Ink(s.Text("line")), width) { LineJoin = LineJoin.Round, StartCap = LineCap.Round, EndCap = LineCap.Round })
            {
                if (dash > 0) { pen.StartCap = pen.EndCap = LineCap.Flat; pen.DashPattern = new[] { dash / width, dash / width }; }
                if (turn == null) g.DrawPath(pen, path);
                else g.DrawLines(pen, turn.Drawn());
            }
        }
    }

    /// A picture in the memory that a window can show. It is painted in the places of the desktop.
    class Leaf : IDisposable
    {
        public readonly Rectangle Box;
        public readonly Graphics Pen;
        public readonly IntPtr Memory, Bits;
        readonly IntPtr surface, old;
        readonly Bitmap picture;

        public Leaf(Rectangle box)
        {
            IntPtr bits;
            Box = box;
            Memory = Win.CreateCompatibleDC(IntPtr.Zero);
            var header = new Win.BitmapHeader { Size = 40, Width = box.Width, Height = -box.Height, Planes = 1, Bits = 32 };
            surface = Win.CreateDIBSection(Memory, ref header, 0, out bits, IntPtr.Zero, 0);
            if (surface == IntPtr.Zero) { Win.DeleteDC(Memory); throw new OutOfMemoryException(); }
            old = Win.SelectObject(Memory, surface);
            Bits = bits;
            picture = new Bitmap(box.Width, box.Height, box.Width * 4, PixelFormat.Format32bppPArgb, bits);
            Pen = Board.Prepared(picture);
            Pen.TranslateTransform(-box.X, -box.Y);
        }

        public void Finish() { Pen.Flush(FlushIntention.Sync); }

        /// Gets this part of another one of the same size, and forgets what was there.
        public void Take(Leaf other, Rectangle part)
        {
            Finish();
            other.Finish();
            Win.BitBlt(Memory, part.X - Box.X, part.Y - Box.Y, part.Width, part.Height, other.Memory, part.X - Box.X, part.Y - Box.Y, 0x00CC0020);
            Win.GdiFlush();
        }

        public void Dispose()
        {
            Pen.Dispose();
            picture.Dispose();
            Win.SelectObject(Memory, old);
            Win.DeleteObject(surface);
            Win.DeleteDC(Memory);
        }
    }

    /// A window that is nothing but a picture with see-through parts, above all others. It never gets the keyboard, and clicks go through it unless
    /// it is a button.
    class Sheet : NativeWindow, IDisposable
    {
        readonly Action pressed;
        public bool Shown;
        public byte Fade = 255;                 // how much of it is seen as a whole

        public Sheet(Action pressed = null)
        {
            this.pressed = pressed;
            // Layered, not in the task switcher, always on top, never active; without a button also transparent for the pointer.
            CreateHandle(new CreateParams { Style = unchecked((int)0x80000000),
                ExStyle = 0x80000 | 0x80 | 8 | 0x08000000 | (pressed == null ? 0x20 : 0) });
            Win.SetWindowDisplayAffinity(Handle, 0x11);
        }

        public void Show(Rectangle box, Action<Graphics> draw)
        {
            using (var leaf = new Leaf(box))
            {
                draw(leaf.Pen);
                leaf.Finish();
                Show(leaf);
            }
        }

        public void Show(Leaf leaf)
        {
            Update(leaf);
            Win.SetWindowPos(Handle, new IntPtr(-1), 0, 0, 0, 0, 0x53);     // on top of the others that are always on top, too
            Shown = true;
        }

        /// The same picture somewhere else: what was painted around 0, 0 is around this place now. That is cheap, so it can be done for every picture
        /// of a movement.
        public void Put(Leaf leaf, Point at)
        {
            Update(leaf, at);
            if (Shown) return;
            Win.SetWindowPos(Handle, new IntPtr(-1), 0, 0, 0, 0, 0x53);
            Shown = true;
        }

        void Update(Leaf leaf, Point by = default(Point))
        {
            Point at = leaf.Box.Location + new Size(by), start = Point.Empty;
            Size size = leaf.Box.Size;
            var blend = new Win.Blend { Alpha = Fade, Format = 1 };
            if (!Win.UpdateLayeredWindow(Handle, IntPtr.Zero, ref at, ref size, leaf.Memory, ref start, 0, ref blend, 2)) throw new Win32Exception();
        }

        [StructLayout(LayoutKind.Sequential)]
        struct Fresh
        {
            public int Size;
            public IntPtr Screen, At, Extent, From, Start;
            public int Key;
            public IntPtr Blend;
            public int How;
            public IntPtr Part;
        }
        [DllImport("user32.dll", SetLastError = true)] static extern bool UpdateLayeredWindowIndirect(IntPtr window, ref Fresh what);

        /// Only this part of the picture has changed. It stays hidden when it is put away for a picture of the screen at this moment.
        public void Change(Leaf leaf, Rectangle part)
        {
            IntPtr room = Marshal.AllocHGlobal(40);
            try
            {
                Marshal.StructureToPtr(Point.Empty, room, false);
                Marshal.StructureToPtr(new Win.Blend { Alpha = Fade, Format = 1 }, room + 8, false);
                int[] sides = { part.Left - leaf.Box.Left, part.Top - leaf.Box.Top, part.Right - leaf.Box.Left, part.Bottom - leaf.Box.Top };
                Marshal.Copy(sides, 0, room + 16, 4);
                Marshal.StructureToPtr(leaf.Box.Size, room + 32, false);        // without it Windows says yes and changes nothing
                var fresh = new Fresh { Size = Marshal.SizeOf(typeof(Fresh)), From = leaf.Memory, Start = room, Blend = room + 8, How = 2 };
                fresh.Part = room + 16;
                fresh.Extent = room + 32;
                if (!UpdateLayeredWindowIndirect(Handle, ref fresh)) Update(leaf);
            }
            finally { Marshal.FreeHGlobal(room); }
        }

        public void Hide() { if (Shown) Win.ShowWindow(Handle, 0); Shown = false; }
        public void Dispose() { DestroyHandle(); }

        protected override void WndProc(ref Message m)
        {
            if (m.Msg == 0x21) { m.Result = new IntPtr(3); return; }        // a click does not make it the active window
            if (m.Msg == 0x20 && pressed != null) { Cursor.Current = Cursors.Hand; m.Result = new IntPtr(1); return; }
            if (m.Msg == 0x202 && pressed != null) { pressed(); return; }
            base.WndProc(ref m);
        }

        /// Windows says yes to the wish to stay out of pictures also where it does not keep it, so one is taken of a tiny square. Null when there
        /// can be no pictures, as while the screen is locked.
        public static bool? StaysOutOfPictures(Rectangle monitor)
        {
            Color ink = Color.FromArgb(255, 251, 3, 247);
            using (var probe = new Sheet()) using (var seen = new Bitmap(3, 3, PixelFormat.Format32bppRgb))
            {
                probe.Show(new Rectangle(monitor.Right - 3, monitor.Bottom - 3, 3, 3), g => g.Clear(ink));
                for (int i = 0; i < 3; i++) Win.DwmFlush();
                try { using (Graphics g = Graphics.FromImage(seen)) g.CopyFromScreen(monitor.Right - 3, monitor.Bottom - 3, 0, 0, new Size(3, 3)); }
                catch (Win32Exception) { return null; }
                return seen.GetPixel(1, 1).ToArgb() != ink.ToArgb();
            }
        }
    }
}
