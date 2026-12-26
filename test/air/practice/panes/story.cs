// Made-up screens for the real code of the bare eyes. Compiled together with the helper; nothing here reads or touches the real screen.
//   story.exe secrets COUNT     private windows come, go, move and change their names while pictures are taken
//   story.exe stirs             what a screen does after a press, and what Stir says of it
//   story.exe sizes             the size of a picture for many screens
// Each line of the answer is one JSON object.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Web.Script.Serialization;

namespace Air
{
    /// A window of a story: what it is from one moment to another.
    class Actor
    {
        public int Number, From, Until = int.MaxValue;              // when it is on the list
        public Func<int, Rectangle> Box;
        public Func<int, bool> Secret = t => false;                 // whether its title gives it away
        public Func<int, Color> Colour;                             // what it shows
        public string Kind = "window";
        public bool Ours, Keeps;
    }

    /// A screen with a clock of its own. Every question takes a little of its time.
    class Tale : Sight
    {
        public static readonly Color Red = Color.FromArgb(230, 20, 20);
        public int Clock = 100000, Fade = 250, Work = 0;
        public List<Actor> Actors = new List<Actor>();              // the highest first
        public List<Rectangle> Screens = new List<Rectangle> { new Rectangle(0, 0, 320, 200) };
        public Random Chance = new Random(1);
        public Action<Graphics, int> More = (g, t) => { };          // what else is painted
        public Func<int, bool> Busy = t => false;
        public bool Blind, Shows = false, Slow = true;              // the screen gives nothing; our windows show in copies; questions take time
        public Dictionary<int, List<int>> Changes = new Dictionary<int, List<int>>();       // when each came, went or moved
        int behind;

        public override bool Locked { get { return false; } }
        public override bool Careful { get { return true; } }
        public override int Now { get { return Clock; } }
        public override void Wait(int milliseconds) { Clock += milliseconds; }
        void Pass(int least, int most) { if (Slow) Clock += Chance.Next(least, most); }
        public override List<Tuple<Rectangle, double, bool>> Monitors() { return Screens.Select((s, i) => Tuple.Create(s, 1.0, i == 0)).ToList(); }
        public override IntPtr Keyboard()
        {
            Actor first = Actors.Find(a => a.From <= Clock && Clock < a.Until && !a.Ours);
            return first == null ? IntPtr.Zero : new IntPtr(first.Number);
        }

        public override List<Pane> Panes()
        {
            int early = Clock;
            Pass(1, 12);
            Clock += behind;            // a picture was made meanwhile
            behind = 0;
            int at = Chance.Next(2) == 0 ? Clock : Math.Max(early, Clock - 1);
            return Actors.Where(a => a.From <= at && at < a.Until).Select(a => new Pane { Handle = new IntPtr(a.Number), Box = a.Box(at),
                Private = a.Secret(at), Title = a.Secret(at) ? "secret" : "window " + a.Number, Kind = a.Ours ? "ours" : a.Kind,
                Solid = !a.Ours && !a.Keeps, Square = true,
                Unseen = a.Keeps }).ToList();
        }

        public override int Moved
        {
            get
            {
                // The system tells of a change a moment later.
                IEnumerable<int> all = Actors.Where(a => Enumerable.Range(0, 60).Any(back => a.Secret(Clock - 50 * back)))
                    .SelectMany(a => Changes[a.Number]).Where(t => t <= Clock - 2);
                return all.DefaultIfEmpty(Clock - 60000).Max();
            }
        }

        // Fields for passwords are tested with real windows, in live_see.py.
        public override void Ask(List<Pane> panes) { }
        public override List<Tuple<IntPtr, Rectangle>> Fields(List<Pane> panes) { return new List<Tuple<IntPtr, Rectangle>>(); }

        public override bool Settled(IntPtr window)
        {
            return Changes[window.ToInt32()].Where(t => t <= Clock - 2).All(t => Clock - t > 500);
        }

        public override bool Take(Copy onto, bool layered)
        {
            Pass(1, 25);
            if (Blind) return false;
            Paint(onto, Clock, Shows);
            if (layered) behind = Work;
            return true;
        }

        void Paint(Copy onto, int at, bool ours)
        {
            using (Graphics g = Graphics.FromImage(onto.Picture))
            {
                g.TranslateTransform(-onto.Area.X, -onto.Area.Y);
                g.Clear(Color.FromArgb(40, 90, 60));
                foreach (Actor a in Enumerable.Reverse(Actors))
                {
                    if (a.Ours && !ours) continue;
                    // The system lets windows appear and disappear softly, also when no list has them any more.
                    float share = at < a.From || at > a.Until + (long)Fade ? 0 : at > a.Until ? 1 - (at - a.Until) / (float)Fade
                        : Fade == 0 ? 1 : Math.Min(1, (at - a.From) / (float)Fade);
                    int shown = Math.Min(at, a.Until - 1);
                    if (share <= 0) continue;
                    using (var brush = new SolidBrush(Color.FromArgb((int)(255 * share), a.Keeps ? Color.Black : a.Colour(shown))))
                        g.FillRectangle(brush, a.Box(shown));
                }
                More(g, at);
                g.Flush(System.Drawing.Drawing2D.FlushIntention.Sync);
            }
        }

        public override List<Pane> Fill(Copy onto, List<Pane> panes, Region part)
        {
            using (var whole = new Copy(onto.Area)) using (Graphics g = Graphics.FromImage(onto.Picture))
            {
                Paint(whole, Clock, false);
                g.TranslateTransform(-onto.Area.X, -onto.Area.Y);
                g.Clip = part;
                g.DrawImage(whole.Picture, onto.Area);
            }
            return new List<Pane>();
        }

        public override Point Pointer(out IntPtr shape) { shape = IntPtr.Zero; return new Point(5, 5); }
        public override List<Rectangle> Ours()
        {
            return Shows ? Actors.Where(a => a.Ours && a.From <= Clock && Clock < a.Until).Select(a => a.Box(Clock)).ToList() : new List<Rectangle>();
        }
        public override Dictionary<IntPtr, Rectangle> Elsewhere(Rectangle monitor)
        {
            return Actors.Where(a => a.From <= Clock && Clock < a.Until && !a.Box(Clock).IntersectsWith(monitor))
                .ToDictionary(a => new IntPtr(a.Number), a => a.Box(Clock));
        }
        public override bool IsBusy(IntPtr window) { return Busy(Clock); }
    }

    static partial class See
    {
        /// As if the helper had just been started.
        public static void Forget()
        {
            known = null; squares = null; elsewhere.Clear(); covered.Clear(); seen = 0;
            marked = looked = null; last = null;
        }
    }

    static class Story
    {
        static readonly JavaScriptSerializer json = new JavaScriptSerializer { MaxJsonLength = int.MaxValue };
        static void Say(object what) { Console.WriteLine(json.Serialize(what)); }
        static Map Ask(params object[] pairs)
        {
            var all = new Dictionary<string, object>();
            for (int i = 0; i < pairs.Length; i += 2) all[(string)pairs[i]] = pairs[i + 1];
            return new Map(all);
        }

        static void Main(string[] args)
        {
            if (args[0] == "secrets") Secrets(int.Parse(args[1]));
            else if (args[0] == "stirs") Stirs();
            else if (args[0] == "presses") Presses();
            else if (args[0] == "sizes") Sizes();
        }

        static Bitmap Picture(Answer shot)
        {
            string data = shot.ContainsKey("picture") ? (string)shot["picture"] : "";
            return data == "" ? null : new Bitmap(new MemoryStream(Convert.FromBase64String(data)));
        }

        /// How red the reddest place of a picture is. No other window of a story has anything of that colour.
        static int Redness(Bitmap picture)
        {
            int most = 0;
            BitmapData data = picture.LockBits(new Rectangle(Point.Empty, picture.Size), ImageLockMode.ReadOnly, PixelFormat.Format24bppRgb);
            var row = new byte[picture.Width * 3];
            for (int y = 0; y < picture.Height; y++)
            {
                System.Runtime.InteropServices.Marshal.Copy(data.Scan0 + y * data.Stride, row, 0, row.Length);
                for (int x = 0; x < row.Length; x += 3) most = Math.Max(most, row[x + 2] - Math.Max(row[x + 1], row[x]));
            }
            picture.UnlockBits(data);
            return most;
        }

        // What must not be seen ---------------------------------------------------------------------------------------------------

        static Rectangle Somewhere(Random chance)
            { return new Rectangle(chance.Next(-40, 220), chance.Next(-30, 130), chance.Next(60, 200), chance.Next(50, 150)); }

        static void Secrets(int count)
        {
            var calm = new[] { Color.FromArgb(30, 60, 160), Color.FromArgb(90, 160, 170), Color.FromArgb(120, 120, 120),
                Color.FromArgb(20, 140, 60) };
            int pictures = 0, none = 0, leaks = 0, longest = 0, showing = 0;
            var examples = new List<string>();
            for (int story = 0; story < count; story++)
            {
                var chance = new Random(story);
                var tale = new Tale { Chance = chance, Work = 35, Clock = 100000 + chance.Next(1000) };
                int start = tale.Clock;
                string told = "";
                for (int number = 1; number <= 4; number++)
                {
                    var a = new Actor { Number = number, From = start - 5000 };
                    var changes = new List<int>();
                    Color plain = calm[number - 1];
                    Rectangle first = Somewhere(chance), second = Somewhere(chance);
                    int when = start + chance.Next(-700, 900), kind = chance.Next(7);
                    bool secret = number == 2 || chance.Next(4) == 0;
                    a.Box = t => first;
                    a.Secret = t => secret;
                    a.Colour = t => secret ? Tale.Red : plain;
                    if (kind == 1) { a.From = when; changes.Add(when); }
                    if (kind == 2) { a.Until = when; changes.Add(when); }
                    if (kind == 3) { a.Box = t => t < when ? first : second; changes.Add(when); }
                    if (kind == 4)          // dragged for a while
                    {
                        a.Box = t => new Rectangle(first.X + Math.Max(0, Math.Min(t - when, 400)) / 4, first.Y, first.Width, first.Height);
                        for (int t = when; t < when + 400; t += 15) changes.Add(t);
                    }
                    if (kind == 5 && secret)    // a page that becomes private: first it shows it, and a little later its title says so
                    {
                        int late = chance.Next(30);
                        a.Secret = t => t >= when + late;
                        a.Colour = t => t >= when ? Tale.Red : plain;
                        changes.Add(when + late);
                    }
                    if (kind == 6 && secret)    // and one that stops to be private
                    {
                        a.Secret = t => t < when;
                        a.Colour = t => t < when - 1 ? Tale.Red : plain;
                        changes.Add(when);
                    }
                    told += " " + (secret ? "secret" : "plain") + kind + "@" + (when - start);
                    tale.Actors.Add(a);
                    tale.Changes[number] = changes;
                }
                See.Sight = tale;
                for (int look = 0; look < 3; look++)
                {
                    int began = tale.Clock;
                    Answer shot = See.Shot(Ask("longest", look == 1 ? 160 : 320));
                    longest = Math.Max(longest, tale.Clock - began);
                    using (Bitmap picture = Picture(shot))
                    {
                        if (picture == null) { none++; continue; }
                        pictures++;
                        if (((List<Answer>)shot["panes"]).Any(p => true.Equals(p["private"]))) showing++;
                        int red = Redness(picture);
                        if (red > 25) { leaks++;
                        if (examples.Count < 5) examples.Add("story " + story + " look " + look + ":" + told + " redness " + red); }
                    }
                    tale.Clock += chance.Next(200);
                }
            }
            Say(new { pictures, none, leaks, longest, showing, examples });
        }

        // What stirs --------------------------------------------------------------------------------------------------------------

        static void One(string name, Tale tale, double change = 0.7, double most = 3, int calls = 1, Action before = null, int pause = 0)
        {
            tale.Fade = 0;
            foreach (Actor a in tale.Actors) if (!tale.Changes.ContainsKey(a.Number)) tale.Changes[a.Number] = new List<int>();
            tale.Changes[1] = new List<int>();
            See.Forget();
            See.Sight = tale;
            Answer shot = See.Shot(Ask("longest", 320));
            for (int call = 0; call < calls; call++)
            {
                if (before != null && call == calls - 1) before();
                tale.Clock += pause;
                int began = tale.Clock;
                Answer stir = See.Stir(Ask("change", change, "still", 0.25, "most", most));
                Say(new { name = name, call, changed = stir["changed"], still = stir["still"],
                    took = (tale.Clock - began) / 1000.0, box = stir["box"], restless = stir["restless"] });
            }
        }

        /// A press at 150, 115, on a button that has lit up under the pointer. `more` paints so many milliseconds after it.
        static void Press(string name, Action<Graphics, int> more, double change = 0.25, double still = 0.015)
        {
            foreach (bool asks in new[] { false, true })
            {
                Tale tale = Plain();
                int press = tale.Clock + 1000;
                tale.Fade = 0;
                tale.More = (g, t) =>
                {
                    if (t > press - 50) Fill(g, Color.SkyBlue, 100, 100, 90, 30);
                    if (t > press && t <= press + 60) Fill(g, Color.SteelBlue, 102, 102, 86, 26);
                    more(g, t - press);
                };
                See.Forget();
                See.Sight = tale;
                See.Shot(Ask("longest", 320));
                See.Stir(Ask("change", 0.0, "still", 0.0, "most", 0.0));
                tale.Clock = press;
                See.Mark(new Point(150, 115), false);
                tale.Clock = press + 40;
                if (asks)               // as the hands do it between two presses of one list
                {
                    while (!See.Answered(tale.Clock - press - 40) && tale.Clock < press + 40 + 1000 * change) tale.Clock += 20;
                    Say(new { name = name, asks, took = (tale.Clock - press) / 1000.0, rests = Rests(tale, press) });
                    continue;
                }
                Answer stir = See.Stir(Ask("change", change, "still", still, "most", 0.6));
                Say(new { name = name, asks, took = (tale.Clock - press) / 1000.0, still = stir["still"], effect = stir["effect"],
                    parts = stir["parts"], rests = Rests(tale, press) });
            }
        }

        /// When the next press goes, at another place: the way there takes 0.12 seconds, and then the screen has to rest.
        static double Rests(Tale tale, int press)
        {
            tale.Clock += 120;
            for (bool again = false; !See.Mark(new Point(600, 700), again); again = true) tale.Clock += 20;
            return (tale.Clock - press) / 1000.0;
        }

        static void Presses()
        {
            Press("a page comes", (g, t) => { if (t > 160) Fill(g, Color.Navy, 200, 200, 800, 500); });
            Press("a box is ticked", (g, t) => { if (t > 45) Fill(g, Color.Black, 106, 108, 12, 12); });
            Press("nothing", (g, t) => { });
            Press("a field gets the line for text", (g, t) => { if (t > 45) Fill(g, Color.Black, 420, 106, 1, 18); });
            Press("a line blinks somewhere else", (g, t) => { if (t > 45 && t / 100 % 2 == 0) Fill(g, Color.Black, 420, 306, 1, 18); });
            Press("a page that scrolls", (g, t) => { int shift = Math.Max(0, Math.Min(300, t)); Fill(g, Color.Navy, 200, 600 - shift, 800, 150); });
            Press("late", (g, t) => { if (t > 400) Fill(g, Color.Navy, 200, 200, 800, 500); });
        }

        static Tale Plain(params Actor[] more)
        {
            var all = more.ToList();
            all.Add(new Actor { Number = 1, From = 0, Box = t => new Rectangle(0, 0, 1280, 800), Colour = t => Color.White });
            return new Tale { Actors = all, Slow = false, Screens = new List<Rectangle> { new Rectangle(0, 0, 1280, 800) } };
        }

        static void Fill(Graphics g, Color ink, int x, int y, int width, int height)
            { using (var brush = new SolidBrush(ink)) g.FillRectangle(brush, x, y, width, height); }

        static void Stirs()
        {
            const int start = 100000;
            Tale tale;
            One("nothing", Plain());

            tale = Plain();
            tale.More = (g, t) => { if (t / 530 % 2 == 0) Fill(g, Color.Black, 400, 300, 1, 20); };
            One("caret", tale);

            tale = Plain();
            tale.More = (g, t) =>
            {
                bool typed = t > start + 100;
                if (typed) Fill(g, Color.Black, 401, 302, 2, 14);
                if (t / 530 % 2 == 0 || typed && t < start + 600) Fill(g, Color.Black, typed ? 406 : 400, 300, 1, 20);
            };
            One("letter l", tale);

            tale = Plain();
            tale.More = (g, t) => { if (t / 530 % 2 == 0) Fill(g, Color.Black, 400, 300, 10, 20); };
            One("block", tale, 0.5);

            tale = Plain();
            tale.More = (g, t) => { if (t > start + 200) Fill(g, Color.SkyBlue, 100, 100, 90, 30); };
            One("light", tale);

            tale = Plain();         // the button lights up, and the slow program only answers after that
            tale.More = (g, t) => { if (t > start + 60) Fill(g, Color.SkyBlue, 100, 100, 90, 30);
                if (t > start + 480) Fill(g, Color.Navy, 200, 200, 800, 500); };
            One("slow program", tale);

            tale = Plain();
            tale.More = (g, t) =>
            {
                double turn = t / 80 * 0.7;
                if (t < start + 1900) for (int i = 0; i < 8; i++)
                    Fill(g, Color.FromArgb(255, 30 * i, 30 * i, 30 * i), 600 + (int)(12 * Math.Cos(turn + i * 0.785)),
                        400 + (int)(12 * Math.Sin(turn + i * 0.785)), 5, 5);
                else Fill(g, Color.Navy, 200, 200, 800, 500);
            };
            One("wheel, then the page", tale, 0.7, 3, 4);

            tale = Plain();
            tale.More = (g, t) =>
            {
                var random = new Random(t / 33);
                for (int y = 60; y < 420; y += 40) for (int x = 60; x < 700; x += 40)
                    if (random.Next(3) > 0) Fill(g, Color.FromArgb(random.Next(256), random.Next(256), random.Next(256)), x, y, 40, 40);
            };
            One("film beside a page", tale, 0.2, 3, 4);

            tale = Plain();
            tale.More = (g, t) =>
            {
                var random = new Random(t / 33);
                Fill(g, Color.FromArgb(random.Next(256), random.Next(256), random.Next(256)), 0, 0, 1280, 800);
            };
            One("film", tale, 0.7, 3, 4);

            tale = Plain();         // it stops because of a press, and that is a change of the page and not of the film
            bool stopped = false;
            int frozen = 0;
            Tale filmed = tale;
            tale.More = (g, t) =>
            {
                var random = new Random((stopped ? frozen : t) / 33);
                Fill(g, Color.FromArgb(random.Next(256), random.Next(256), random.Next(256)), 100, 100, 200, 150);
            };
            One("film that stops", tale, 0.2, 3, 3, () => { });
            stopped = true;
            frozen = filmed.Clock;
            for (int call = 0; call < 3; call++)
            {
                filmed.Clock += 600;
                Answer stir = See.Stir(Ask("change", 0.2, "still", 0.25, "most", 3.0));
                Say(new { name = "film that has stopped", call, changed = stir["changed"],
                    still = stir["still"], box = stir["box"], restless = stir["restless"] });
            }

            tale = Plain();
            tale.More = (g, t) => { int shift = Math.Max(0, Math.Min(900, t - start)); Fill(g, Color.Navy, 100, 600 - shift / 2, 900, 200); };
            One("scrolling for 0.9 s", tale);

            tale = Plain();
            tale.Busy = t => t < start + 1200;
            tale.More = (g, t) => { if (t > start + 1200) Fill(g, Color.Navy, 200, 200, 800, 500); };
            One("busy for 1.2 s", tale, 0.3);

            tale = Plain(new Actor { Number = 7, From = start + 300, Box = t => new Rectangle(1400, 100, 300, 200), Colour = t => Color.Navy });
            tale.Screens.Add(new Rectangle(1280, 0, 1280, 800));
            One("a window on the other monitor", tale);

            tale = Plain(new Actor { Number = 7, From = 0, Ours = true,
                Box = t => new Rectangle(t > start + 200 ? 300 : 100, 100, 300, 200), Colour = t => Color.Navy });
            tale.Shows = true;
            One("our own window moves", tale);

            tale = Plain(new Actor { Number = 7, From = 0, Ours = true, Box = t => new Rectangle(100, 100, 300, 200), Colour = t => Color.Navy });
            tale.Shows = true;
            tale.Changes[7] = tale.Changes[1] = new List<int>();
            tale.Fade = 0;
            See.Sight = tale;
            using (Bitmap picture = Picture(See.Shot(Ask("longest", 1280))))
                Say(new { name = "our own window in a picture", colour = picture.GetPixel(200, 200).ToArgb() & 0xFFFFFF });

            See.Halts++;
            tale = Plain();
            int halted = 0;
            tale.Busy = t => { if (t > start + 400 && halted++ == 0) See.Halt(); return true; };
            One("stopped after 0.4 s", tale, 3, 5);
        }

        static void Sizes()
        {
            var chance = new Random(7);
            for (int i = 0; i < 60; i++)
            {
                var area = new Rectangle(chance.Next(-3000, 3000), chance.Next(-2000, 2000), chance.Next(200, 2600), chance.Next(200, 1700));
                var other = new Rectangle(area.Right, area.Y, 300, 300);
                var box = new Rectangle(area.X + chance.Next(-20, 100), area.Y + chance.Next(-20, 100), chance.Next(25, 160), chance.Next(25, 160));
                See.Sight = new Tale { Screens = new List<Rectangle> { other, area }, Slow = false };
                int longest = chance.Next(64, 1600);
                Answer whole = See.Shot(Ask("longest", longest, "screen", 1)),
                    part = See.Shot(Ask("longest", longest, "box", new object[] { box.X, box.Y, box.Width, box.Height }));
                using (Bitmap a = Picture(whole)) using (Bitmap b = Picture(part))
                    Say(new { longest, box = Desk.Numbers(box), monitor = Desk.Numbers(area), whole = new[] { a.Width, a.Height },
                        told = whole["size"], area = whole["area"], screen = whole["screen"],
                        near = new[] { b.Width, b.Height }, part = part["area"], within = part["screen"] });
            }
        }
    }
}
