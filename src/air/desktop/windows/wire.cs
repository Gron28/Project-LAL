// The screen helper of LAL Air for Windows: one JSON request per line on standard input, one answer per line on standard output.
// docs/air/design.md describes them. Written for C# 5, because every Windows brings its compiler along.
using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Web.Script.Serialization;

namespace Air
{
    /// A request, or a part of one. What is missing counts as empty.
    class Map
    {
        readonly IDictionary<string, object> parts;
        public readonly int Halts = See.Halts;      // how often a watching of the screen had been ended when this request came in
        public Map(object parts) { this.parts = parts as IDictionary<string, object> ?? new Dictionary<string, object>(); }
        public object this[string name] { get { object value; return parts.TryGetValue(name, out value) ? value : null; } }
        public bool Has(string name) { return this[name] != null; }
        public string Text(string name) { return Convert.ToString(this[name], CultureInfo.InvariantCulture); }
        public bool Flag(string name) { return true.Equals(this[name]); }
        public double Number(string name, double other = 0) { return Has(name) ? Convert.ToDouble(this[name], CultureInfo.InvariantCulture) : other; }
        public int Int(string name, int other = 0) { return (int)Math.Round(Number(name, other)); }
        public object[] List(string name) { return this[name] as object[] ?? new object[0]; }
        public IntPtr Window(string name) { long id; return long.TryParse(Text(name), out id) ? new IntPtr(id) : IntPtr.Zero; }
        public Point Place(string name) { return At(this[name]); }
        public static Point At(object place) { var at = (object[])place; return new Point(Convert.ToInt32(at[0]), Convert.ToInt32(at[1])); }
    }

    class Answer : Dictionary<string, object> { }

    /// Something was not done. The kinds are those of port.Refused.
    class Refused : Exception
    {
        public readonly string Kind, Fix;
        public Refused(string kind, string text, string fix = "") : base(text) { Kind = kind; Fix = fix; }
    }

    static class Program
    {
        static readonly Dictionary<string, Action<Map>> jobs = new Dictionary<string, Action<Map>>();
        static readonly JavaScriptSerializer json = new JavaScriptSerializer { MaxJsonLength = int.MaxValue };
        static readonly object writing = new object();
        static Stream output;

        /// The argument is a folder for the list of programs.
        [MTAThread]
        static void Main(string[] args)
        {
            AppDomain.CurrentDomain.UnhandledException += delegate(object _, UnhandledExceptionEventArgs e) { Log(e.ExceptionObject); End(1); };
            var input = new StreamReader(Console.OpenStandardInput(), new UTF8Encoding(false));
            output = Console.OpenStandardOutput();
            Console.SetOut(TextWriter.Null);

            // Looking, acting and drawing each have their own thread, so that none waits for another.
            Action<Action> at_once = job => job(), eyes = Queue("eyes"), hand = Queue("hand"), shop = Queue("shop");
            On(at_once, "begin", Begin);
            On(at_once, "mine", Desk.Mine);
            On(at_once, "screens", Desk.Screens);
            On(at_once, "idle", q => new Answer { { "seconds", Owner.Idle() }, { "acted", Owner.Acted() }, { "clicked", Owner.Clicked() },
                { "pointer", Owner.Pointer() } });
            On(shop, "apps", q => Shop.List());
            On(eyes, "look", Eyes.Look);
            On(eyes, "settle", Eyes.Settle);
            On(eyes, "reread", Eyes.Reread);
            On(eyes, "under", Eyes.Under);
            On(eyes, "text", Eyes.Text);
            On(eyes, "shot", See.Shot);
            On(eyes, "spot", See.Spot);
            On(eyes, "stir", See.Stir);
            On(eyes, "behind look", Behind.Look);
            On(eyes, "behind spot", Behind.Spot);
            On(eyes, "snap", Camera.Snap);
            On(eyes, "differ", Camera.Compare);
            On(hand, "press", Hand.Press);
            On(hand, "put", Hand.Put);
            On(hand, "type", Hand.Type);
            On(hand, "keys", Hand.Keys);
            On(hand, "scroll", Hand.Scroll);
            On(hand, "drag", Hand.Drag);
            On(hand, "stroke", Hand.Stroke);
            On(hand, "hover", Hand.Hover);
            On(hand, "play", Play.Events);
            jobs["aim"] = Play.Aim;                                         // without an answer, and at once
            On(hand, "release", Play.Release);
            On(hand, "behind act", Behind.Act);
            On(hand, "open", Shop.Open);
            On(hand, "openfile", Shop.OpenFile);
            On(hand, "bring", Hand.Bring);
            On(hand, "shut", Hand.Shut);
            On(hand, "arrange", Hand.Arrange);
            On(Board.Post, "draw", Board.Draw);
            On(Board.Post, "wipe", Board.Wipe);
            On(Board.Post, "measure", Board.Measure);
            On(Board.Post, "paint", Board.Paint);
            On(Board.Post, "listen", Bar.Listen);
            On(Board.Post, "bar", Bar.Open);
            On(Board.Post, "question", Bar.Question);
            On(Board.Post, "unask", Bar.Unask);
            On(Board.Post, "answer", Bar.Tell);
            On(Call.Post, "call", Call.Open);
            On(Call.Post, "call state", Call.State);
            jobs["call level"] = q => Call.Post(() => Call.Level(q));       // without an answer
            jobs["call sound"] = Spoken.Is;                                 // the same
            On(Call.Post, "call line", Call.Line);
            On(Call.Post, "call ask", Call.Ask);
            On(Call.Post, "call left", Call.Left);
            On(Call.Post, "call models", Call.Models);
            On(Call.Post, "call unask", Call.Unask);
            On(Call.Post, "call cards", Call.Cards);

            Shop.Folder = args.Length > 0 ? args[0] : "";
            var notes = new List<string>();
            var able = new List<string>();
            var parts = new[]
            {
                Tuple.Create("look", (Func<string>)Eyes.Start), Tuple.Create("act", (Func<string>)Hand.Start),
                Tuple.Create("draw", (Func<string>)Board.Start), Tuple.Create("watch", (Func<string>)Owner.Start),
            };
            var problems = new string[parts.Length];
            var starting = new List<Thread>();
            for (int i = 0; i < parts.Length; i++)
            {
                int at = i;
                starting.Add(Start(parts[i].Item1, () =>
                {
                    try { problems[at] = parts[at].Item2(); }
                    catch (Exception e) { problems[at] = Reason(e).Message; }
                }));
            }
            for (int i = 0; i < parts.Length; i++)
            {
                if (!starting[i].Join(8000)) problems[i] = "Windows did not answer while “" + parts[i].Item1 + "” was started.";
                if (problems[i] == "") able.Add(parts[i].Item1); else notes.Add(problems[i]);
            }
            if (able.Contains("look") && able.Contains("act")) able.AddRange(new[] { "behind", "answers" });
            Say(new Answer { { "event", "hello" }, { "protocol", 1 }, { "system", "windows" }, { "able", able }, { "notes", notes } });

            string line;
            while ((line = input.ReadLine()) != null) if (line.Trim().Length > 0) Take(line);
            End(0);
        }

        static Answer Begin(Map q)
        {
            Desk.Avoid(q.List("avoid"));
            if (Desk.IsCareful) Moves.Start();
            Hand.Show = q.Flag("show");
            if (q.Flag("hurry")) Eyes.Hurry();
            Desk.Terminal((uint)q.Int("pid"), q.Window("terminal"));
            Start("programs", () => { try { Shop.List(); } catch (Exception e) { Log(e); } });       // it is ready when it is asked for
            Owner.Watch = true;
            // Another program may hold our end of the pipe, so the end of our own program is watched as well.
            IntPtr parent = Win.OpenProcess(0x100000, false, (uint)q.Int("pid"));
            if (parent != IntPtr.Zero)
                Start("parent", () =>
                {
                    using (var gone = new ManualResetEvent(false))
                    {
                        gone.SafeWaitHandle = new Microsoft.Win32.SafeHandles.SafeWaitHandle(parent, true);
                        gone.WaitOne();
                    }
                    End(0);
                });
            return null;
        }

        /// Lets go of everything. Drawings and hooks disappear with the process.
        static void End(int code) { Hand.Stop(); Environment.Exit(code); }

        // Requests and answers ------------------------------------------------------------------------------------------------

        static void On(Action<Action> lane, string name, Func<Map, Answer> what)
        {
            jobs[name] = q => lane(() =>
            {
                Answer answer;
                try { answer = what(q) ?? new Answer(); answer["ok"] = true; }
                catch (Exception e) { answer = Failure(Reason(e)); }
                answer["n"] = q["n"];
                Say(answer);
            });
        }

        static void Take(string line)
        {
            Map q;
            try { q = new Map(json.DeserializeObject(line)); }
            catch (Exception)
            {
                Match number = Regex.Match(line, "\"n\"\\s*:\\s*(\\d+)");
                Unknown(number.Success ? (object)long.Parse(number.Groups[1].Value) : null, "This request is no valid JSON.");
                return;
            }
            string what = q.Text("do");
            Action<Map> job;
            if (what == "stop") { Hand.Stop(); See.Halt(); }
            else if (what == "go") Hand.Go();
            else if (what == "cut") { Play.Cut(); See.Halt(); }     // as a stop, but the next one works at once
            else if (jobs.TryGetValue(what, out job)) job(q);
            else Unknown(q["n"], "There is no request “" + what + "”.");
        }

        static void Unknown(object number, string text)
        {
            Answer answer = Failure(new Refused("unsupported", text));
            answer["n"] = number;
            Say(answer);
        }

        static Answer Failure(Refused why)
        {
            return new Answer { { "ok", false }, { "kind", why.Kind }, { "error", why.Message }, { "fix", why.Fix } };
        }

        /// One line to the program that started us.
        public static void Say(Answer data)
        {
            byte[] line = Encoding.UTF8.GetBytes(json.Serialize(data) + "\n");
            try { lock (writing) { output.Write(line, 0, line.Length); output.Flush(); } }
            catch (IOException) { End(0); }
        }

        /// What went wrong, in words that help. Anything unexpected is also written to standard error; typed text never is.
        public static Refused Reason(Exception error)
        {
            var refused = error as Refused;
            if (refused != null) return refused;
            switch (unchecked((uint)Marshal.GetHRForException(error)))
            {
                case 0x80040201: case 0x800706BA: case 0x800706BE: case 0x80010108:
                    return new Refused("gone", "This control does not exist any more.");
                case 0x80040200: return new Refused("failed", "This control is switched off at the moment.");
                case 0x80131505: case 0x8001011F: case 0x800705B4: return new Refused("timeout", "The program does not answer.");
                case 0x80070005: return Desk.NoRights();
                case 0x80040204: case 0x80004001: case 0x80131509: return new Refused("unsupported", "This control cannot do that.");
            }
            Log(error);
            return new Refused("failed", "The screen helper could not do it: " + error.Message.Trim());
        }

        public static void Log(object what) { try { Console.Error.WriteLine(DateTime.Now.ToString("s") + " " + what); } catch (IOException) { } }

        public static Thread Start(string name, ThreadStart work, ApartmentState kind = ApartmentState.MTA)
        {
            var thread = new Thread(() =>
            {
                // Otherwise .NET shows a window of its own about an error on a thread with windows, in the middle of the screen.
                if (kind == ApartmentState.STA) System.Windows.Forms.Application.ThreadException += (_, e) => Log(e.Exception);
                work();
            }) { IsBackground = true, Name = name };
            thread.SetApartmentState(kind);
            thread.Start();
            return thread;
        }

        public static Action<Action> Queue(string name)
        {
            var waiting = new BlockingCollection<Action>();
            Start(name, () => { foreach (Action job in waiting.GetConsumingEnumerable()) job(); });
            return waiting.Add;
        }
    }
}
