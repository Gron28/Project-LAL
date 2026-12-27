// The bare hands: input exactly as told, event after event, with one clock. See desktop/port.py. Nothing in here chooses, repeats or corrects, and
// nothing says that something worked. Whatever ends a list, every key and button that it pressed is let go.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.Linq;
using System.Threading;

namespace Air
{
    static class Play
    {
        static volatile Run now;
        static volatile Aimed ahead;

        /// A way that the companion makes already, while it is still being checked whether anything may be pressed at its end.
        sealed class Aimed { public Point To; public double Time; public Stopwatch Since; }

        public static void Aim(Map q)
        {
            try
            {
                Point from, to = new Point((int)q.Number("x", 0), (int)q.Number("y", 0));
                Aimed one = ahead;
                if (Owner.Idle() < 0.3 || !Win.GetCursorPos(out from) || one != null && one.To == to && one.Since.ElapsedMilliseconds < 1000) return;
                double time = Run.Glide(from, to);
                if (time == 0) return;
                ahead = new Aimed { To = to, Time = time, Since = Stopwatch.StartNew() };
                Peak.Goes(from, to, time / 1000);
            }
            catch (Exception e) { Program.Log(e); }     // it is only for the eye
        }

        /// How much of the way to this place the companion has done, in milliseconds. It counts for one way.
        public static double Ahead(Point to)
        {
            Aimed one = ahead;
            ahead = null;
            return one != null && one.To == to ? one.Since.Elapsed.TotalMilliseconds : 0;
        }

        public static Answer Events(Map q)
        {
            using (var run = new Run(q))
            {
                now = run;
                try { return run.Do(); }
                finally { now = null; }
            }
        }

        /// Ends the list that runs. Called on the thread that reads the requests.
        public static void Cut()
        {
            Run run = now;
            if (run != null && run.Cut()) Hand.LetGo();
        }

        /// Lets go of keys and buttons that a helper before this one may have left down, when it was ended while it pressed them.
        public static Answer Release(Map q)
        {
            Letters letters = Letters.Of(Win.GetForegroundWindow());
            var all = new List<Win.Input>();
            foreach (string name in q.List("keys").Select(Convert.ToString))
                foreach (int key in Enumerable.Reverse(letters.Keys(name, false) ?? new List<int>()))
                    if (Win.GetAsyncKeyState(key & 0xFF) < 0) all.Add(Letters.Stroke(key, letters.Layout, true));
            foreach (string name in q.List("buttons").Select(Convert.ToString))
            {
                MouseButton button = MouseButton.Of(name);
                if (button != null && Win.GetAsyncKeyState(button.Code) < 0) all.Add(button.Up);
            }
            if (all.Count > 0) Hand.Send(all.ToArray());
            return new Answer { { "released", all.Count } };
        }
    }

    /// A button of the mouse, as Windows wants it.
    class MouseButton
    {
        public Win.Input Down, Up;
        public int Code;            // its number among the keys

        public static readonly string[] Names = { "left", "right", "middle", "back", "forward" };

        public static MouseButton Of(string name)
        {
            int at = Array.IndexOf(Names, name);
            if (at < 0) return null;
            // An owner who works with the left hand has the two exchanged, and Windows does the same with what is sent to it.
            if (at < 2 && Win.GetSystemMetrics(23) != 0) at = 1 - at;
            uint down = new[] { 2u, 8u, 0x20u, 0x80u, 0x80u }[at];
            int which = at == 3 ? 1 : at == 4 ? 2 : 0;
            return new MouseButton { Down = Hand.Mice(down, 0, 0, which), Up = Hand.Mice(down * 2, 0, 0, which), Code = new[] { 1, 2, 4, 5, 6 }[at] };
        }

    }

    /// Why a list ended before its last event. The kinds are those of Sent.why.
    class Ended : Exception
    {
        public readonly string Why;
        public Ended(string why, string text) : base(text) { Why = why; }
    }

    /// One event of a list.
    class Step
    {
        public string What, Name = "", Text = "", Called = "";      // Called: the control that must lie under the pointer
        public Point At;
        public double Across, Down, Time;                           // Time: milliseconds
        public IntPtr Over;                                         // the window that must lie under the pointer
        public bool Free;                                           // ctrl, shift or alt, only held for the mouse: any window may have the keyboard
    }

    /// One list, from its first event to its last one.
    sealed class Run : IDisposable
    {
        const double Tick = 5, Look = 20;       // between two places of a way, and between two looks at the window in front while a key is held
        const double SignRest = 15, BreakRest = 30;     // after a letter without a key, and after Enter
        const int Ahead = 64;                   // so many letters may wait in a program that is late, and would still be written after a stop
        const int Most = 2000;                  // letters that are read back at once: the end of a text tells enough
        const int Near = 12;                    // pixels: farther than a hand trembles
        // How long an answer is waited for between two letters; for all of them together; and until the program counts as dead.
        const double Patience = 400, Budget = 5000, Silent = 5000;
        const double Secrecy = 3000;            // so long a program may take to say whether a field is for a password
        // The longest that an answer on the screen is waited for between two events, as LANDS in core/tools.py; how long after an event the screen
        // may still move before the next one goes all the same, because in a game or a film it never rests; and how long a drag waits at a corner for
        // a program that is behind with it.
        const double Answers = 250, Settles = 300, Behind = 300;
        // A glide to a place: at least, at most, and more for each pixel of the way.
        const double Quick = 80, Slow = 200, Way = 0.06;

        readonly Map q;
        readonly ManualResetEvent cut = new ManualResetEvent(false);
        readonly Alarm alarm = new Alarm();
        readonly Stopwatch clock = Stopwatch.StartNew();
        readonly Dictionary<string, List<Win.Input>> keys = new Dictionary<string, List<Win.Input>>();      // what is down for each name
        readonly Dictionary<string, MouseButton> buttons = new Dictionary<string, MouseButton>();
        List<Step> steps = new List<Step>();
        IntPtr window;                          // the keys are meant for this one
        double due, limit = double.MaxValue;    // when the next event is, and when all must be over, in milliseconds of `clock`
        Point? told, start;                     // where the pointer was sent; where a button went down
        IntPtr grabbed;                         // the window under the pointer then
        bool moved, printing;                   // the pointer was moved since then; printable keys are known to go into no field for a password
        bool hasty;                             // the program was late with saying so, and a series of keys does not wait for it again
        double pointed = double.MinValue;       // when a button was pressed last
        Step clicked;                           // the last press of a button, with its place
        Win.Input? again;                       // the key that repeats, because it is held
        double next;                            // when it does
        double looked;                          // when the window in front was looked at last
        string open = "";                       // what the program may not have answered yet: "mouse", "keys", or "" for nothing
        double opened = double.NegativeInfinity;    // when that went out
        bool marked;                            // the screen before what comes now is known, so that the answer to it can be told, see See.Mark
        static double copied = 15;              // how long the last copy of it took
        bool glided;                            // the last event was a way that took its time
        int at, part;                           // the event that is being done, and the letters of it that went out
        string heard = "";
        Caret.Question secret;                  // whether the control with the keyboard is a field for a password

        public Run(Map q) { this.q = q; }
        public bool Cut() { return cut.Set(); }
        public void Dispose() { alarm.Dispose(); }

        double Now { get { return clock.Elapsed.TotalMilliseconds; } }

        public Answer Do()
        {
            string why = "", text = "";
            Point? theirs = null;
            try
            {
                Read();
                Prepare();
                for (; at < steps.Count; at++)
                {
                    part = 0;
                    One(steps[at]);
                }
            }
            catch (Ended e) { why = e.Why; text = e.Message; }
            catch (Refused e)
            {
                if (e.Kind == "stopped") throw;
                why = e.Kind == "moved" ? "moved" : "refused";
                text = e.Message;
            }
            catch (Exception e) { why = "refused"; text = Program.Reason(e).Message; }
            finally
            {
                Point place;
                if (why == "owner" && start != null && moved && Win.GetCursorPos(out place)) theirs = place;
                Hand.LetGo();
                Peak.Away();
                // The end of a drag took the pointer away from the hand that has just come in.
                if (theirs != null) try { Hand.Lead(theirs.Value, null); } catch (Refused) { }
            }
            return new Answer { { "done", at }, { "why", why }, { "text", text }, { "took", Math.Round(clock.Elapsed.TotalSeconds, 3) },
                { "part", part }, { "heard", heard } };
        }

        // Reading the list ----------------------------------------------------------------------------------------------------------

        static Ended No(string text) { return new Ended("refused", text); }

        /// All of it before the first event: half a list is worse than none.
        void Read()
        {
            var over = new Dictionary<int, object[]>();
            foreach (object one in q.List("over"))
            {
                var parts = one as object[];
                if (parts == null || parts.Length < 2) throw No("An entry of “over” is a number, a window and a name.");
                over[Convert.ToInt32(parts[0], CultureInfo.InvariantCulture)] = parts;
            }
            window = q.Window("keys_to");
            List<Rectangle> monitors = Desk.Monitors().Select(m => m.Item1).ToList();
            Letters letters = null;
            var down = new HashSet<string>();
            bool dragged = false;
            double sum = 0;
            object[] events = q.List("events");
            for (int i = 0; i < events.Length; i++)
            {
                string where = "Event " + (i + 1) + ": ";
                var parts = events[i] as object[];
                if (parts == null || parts.Length == 0) throw No(where + "an event is a list that begins with what it does.");
                var step = new Step { What = Convert.ToString(parts[0]) };
                int count = step.What == "move" || step.What == "push" ? 4 : step.What == "wheel" ? 3 : 2;
                if (!new[] { "move", "push", "down", "up", "wheel", "press", "release", "text", "wait" }.Contains(step.What))
                    throw No(where + "there is no event “" + step.What + "”.");
                if (parts.Length != count) throw No(where + "“" + step.What + "” needs " + (count - 1) + (count == 2 ? " value." : " values."));
                bool bound = step.What == "down" || step.What == "wheel";
                switch (step.What)
                {
                    case "move":
                        step.At = new Point((int)Math.Round(Number(parts[1], where)), (int)Math.Round(Number(parts[2], where)));
                        step.Time = Seconds(parts[3], where);
                        if (!monitors.Any(m => m.Contains(step.At))) throw No(where + "this place is on no screen.");
                        dragged |= down.Any(name => name.StartsWith("button "));
                        sum += Slow;
                        break;
                    case "push":
                        step.Across = Number(parts[1], where);
                        step.Down = Number(parts[2], where);
                        step.Time = Seconds(parts[3], where);
                        break;
                    case "wheel":
                        step.Across = Number(parts[1], where);
                        step.Down = Number(parts[2], where);
                        if (Math.Abs(step.Across) + Math.Abs(step.Down) > 1000) throw No(where + "the wheel cannot turn that far at once.");
                        sum += 30 * (Math.Abs(step.Across) + Math.Abs(step.Down));
                        break;
                    case "wait": step.Time = Seconds(parts[1], where); break;
                    case "down": case "up":
                        sum += Answers;
                        step.Name = Convert.ToString(parts[1]);
                        if (!MouseButton.Names.Contains(step.Name)) throw No(where + "the mouse has no button “" + step.Name + "”.");
                        if (step.What == "down" ? !down.Add("button " + step.Name) : !down.Remove("button " + step.Name))
                            throw No(where + "this button is " + (step.What == "down" ? "down already." : "not down."));
                        bound |= step.What == "up" && dragged;
                        if (!down.Any(name => name.StartsWith("button "))) dragged = false;
                        break;
                    case "press": case "release":
                        step.Name = Convert.ToString(parts[1]);
                        if (step.What == "press" ? !down.Add(step.Name) : !down.Remove(step.Name))
                            throw No(where + "the key “" + step.Name + "” is " + (step.What == "press" ? "down already." : "not down."));
                        if (step.What == "release") break;
                        if (letters == null) letters = Letters.Of(Control());
                        if (letters.Layout == IntPtr.Zero) letters = new Letters(Win.GetKeyboardLayout(0), false);
                        if (letters.Keys(step.Name, false) == null)
                            throw No(where + "there is no key “" + Words.Short(step.Name, 20)
                                + "” on this keyboard. A letter can be typed as a text.");
                        if (step.Name == "delete" && (down.Contains("ctrl") || down.Contains("rightctrl")) && down.Contains("alt"))
                            throw No(where + "only the owner can press Ctrl+Alt+Delete.");
                        break;
                    case "text":
                        step.Text = Convert.ToString(parts[1]);
                        string led = down.FirstOrDefault(name => Letters.Names.ContainsKey(name) && Letters.IsModifier(Letters.Names[name]));
                        if (led != null) throw No(where + "a text cannot be typed while " + led + " is held.");
                        Sound(step.Text, where);
                        sum += 40 * step.Text.Length;
                        break;
                }
                object[] its;
                if (over.TryGetValue(i, out its))
                {
                    long id;
                    if (!long.TryParse(Convert.ToString(its[1]), out id) || id == 0) throw No(where + "“over” names no window.");
                    step.Over = new IntPtr(id);
                    if (its.Length > 2) step.Called = Convert.ToString(its[2]);
                }
                else if (bound) throw No(where + "“over” does not say which window must lie there.");
                sum += step.Time;
                steps.Add(step);
            }
            for (int i = 0; i < steps.Count; i++)
            {
                Step step = steps[i];
                if (step.What != "press" && step.What != "text") continue;
                step.Free = step.What == "press" && IsForMouse(i);
                if (window == IntPtr.Zero && !step.Free && !(step.What == "press" && IsMedia(step.Name)))
                    throw No("Event " + (i + 1) + ": “keys_to” does not say which window the keys are for.");
            }
            limit = sum + 10000;
            beat = steps.Sum(s => s.Text.Length) > 200 ? 2 : 4;
        }

        static double Number(object value, string where)
        {
            double number;
            try { number = Convert.ToDouble(value, CultureInfo.InvariantCulture); }
            catch (Exception) { throw No(where + "this is no number."); }
            if (double.IsNaN(number) || Math.Abs(number) > 1000000) throw No(where + "this is no number to work with.");
            return number;
        }

        static double Seconds(object value, string where)
        {
            double seconds = Number(value, where);
            if (seconds < 0 || seconds > 600) throw No(where + "a time is between 0 and 600 seconds.");
            return seconds * 1000;
        }

        static void Sound(string text, string where)
        {
            for (int i = 0; i < text.Length; i++)
            {
                if (char.IsControl(text[i]) && text[i] != '\n' && text[i] != '\r' && text[i] != '\t')
                    throw No(where + "the text has a control character, which is no letter.");
                if (char.IsHighSurrogate(text[i]) && i + 1 < text.Length && char.IsLowSurrogate(text[i + 1])) i++;
                else if (char.IsSurrogate(text[i])) throw No(where + "the text has half of a letter.");
            }
        }

        static bool IsMedia(string name) { return Letters.Names.ContainsKey(name) && Letters.IsMedia(Letters.Names[name]); }

        /// Whether ctrl, shift or alt is down only for what the mouse does: a click may bring another window to the front meanwhile.
        bool IsForMouse(int i)
        {
            string name = steps[i].Name;
            if (!Letters.Names.ContainsKey(name) || !Letters.IsModifier(Letters.Names[name]) || name == "super") return false;
            bool used = false;
            for (int k = i + 1; k < steps.Count; k++)
            {
                Step step = steps[k];
                if (step.What == "release" && step.Name == name) return used;
                if (step.What == "text" || step.What == "press" && (step.Name == "super" || !Letters.Names.ContainsKey(step.Name)
                    || !Letters.IsModifier(Letters.Names[step.Name]))) return false;
                used |= step.What == "down" || step.What == "wheel" || step.What == "push";
            }
            return used;
        }

        // Before the first event ---------------------------------------------------------------------------------------------------

        void Prepare()
        {
            int began = Environment.TickCount;
            Owner.Came.Reset();
            if (Hand.IsStopped) throw new Refused("stopped", "The work was stopped.");
            if (Desk.IsLocked()) throw Desk.Locked();
            if (Owner.Since(began) || Owner.Idle() < 0.3) throw TheirHand();
            due = Now;
            limit += Now;
            if (steps.Any(s => s.Called != "")) Caret.Warm();
            for (double until = Now + 2000; Held(); )
            {
                if (Now > until) throw new Ended("owner", "The owner is holding a key or a mouse button.");
                Pause(30);
            }
            if (window != IntPtr.Zero)
            {
                window = Desk.Root(window) == IntPtr.Zero ? window : Desk.Root(window);
                Allowed(window);
            }
            // A list whose first key would go wrong does not begin, unless something in it brings the window to the front before.
            Step first = steps.Find(s => (s.What == "press" || s.What == "text") && !s.Free || s.What == "down" || s.What == "wheel");
            if (first != null && (first.What == "press" || first.What == "text") && !IsMedia(first.Name)) Front();
            Step writes = steps.Find(s => s.What == "text" || s.What == "press" && s.Name.Length == 1);
            if (writes != null) secret = Caret.Read(1);
            due = Now;
        }

        static readonly int[] holdable = { 1, 2, 4, 5, 6, 0x10, 0x11, 0x12, 0x5B, 0x5C };
        static bool Held() { return holdable.Any(key => Win.GetAsyncKeyState(key) < 0); }

        static void Allowed(IntPtr window)
        {
            if (Desk.IsOurs(window) || Desk.IsOwn(window)) throw No("This is a window of LAL Air itself.");
            Hand.Allowed(window);
        }

        static Ended TheirHand() { return new Ended("owner", "The owner has used the mouse or the keyboard themselves."); }

        // Time ------------------------------------------------------------------------------------------------------------------------

        /// What ends everything: looked at before each event, and while nothing happens.
        void Check()
        {
            if (Hand.IsStopped) throw new Refused("stopped", "The work was stopped.");
            if (cut.WaitOne(0)) throw new Ended("cut", "This was ended before the rest was sent.");
            if (Owner.Came.WaitOne(0)) throw TheirHand();
            if (Now > limit) throw new Ended("refused", "This took much longer than it should, so the rest was not sent.");
        }

        void Pause(double milliseconds, WaitHandle also = null)
        {
            Check();
            if (milliseconds <= 0.2) return;
            if (also == null) alarm.Wait(milliseconds, Hand.Stopped, cut, Owner.Came);
            else alarm.Wait(milliseconds, Hand.Stopped, cut, Owner.Came, also);
            Check();
        }

        /// Lets so much time go by, counted from when the last event was due, so that small delays do not add up. A held key goes on meanwhile.
        void Go(double milliseconds)
        {
            due = Math.Max(due, Now - 20) + milliseconds;
            Check();
            while (due - Now > 0.2)
            {
                double left = due - Now;
                if (again != null) left = Math.Min(left, next - Now);
                Pause(Math.Min(left, keys.Count > 0 ? Look : left));
                if (keys.Count > 0) Keep();
            }
        }

        /// A key that is held: it repeats, and it does not go on in a window that has come between.
        void Keep()
        {
            if (Now - looked < Look && (again == null || Now < next)) return;
            looked = Now;
            if (steps.Take(at).Where(s => s.What == "press" && keys.ContainsKey(s.Name)).All(s => s.Free || IsMedia(s.Name))) return;
            IntPtr front = Desk.Root(Win.GetForegroundWindow());
            if (!IsRight(front))
            {
                again = null;
                // What only waits to be let go has done its work: ctrl+s has opened its window.
                bool more = steps.Skip(at + 1).Any(s => s.What != "release" && s.What != "up" && s.What != "wait");
                if (front != IntPtr.Zero && (more || due - Now > 150)) throw Elsewhere(front);
                return;
            }
            if (again == null || Now < next) return;
            Win.Input key = again.Value;
            Act(() => Hand.Send(key));
            next = Math.Max(next + Pace(), Now);
        }

        static double Pace() { return 1000 / (2.5 + 27.5 * Math.Min(31, Win.Setting(0x0A, 31)) / 31); }        // as the owner has set it
        static double Delay() { return 250 * (1 + Math.Min(3, Win.Setting(0x16, 1))); }

        /// Whatever goes out goes out here: not when something has ended the list since the last look.
        void Act(Action what)
        {
            lock (Hand.Lock)
            {
                Check();
                what();
            }
        }

        // The events ------------------------------------------------------------------------------------------------------------------

        void One(Step step)
        {
            Go(0);
            if (Needs(step))
            {
                // The pointer sets off at once. The program has the time of the way for its answer, which is asked for at the place, see Mark.
                if (step.What == "move") marked = false;
                else Answered();
            }
            if (Changes(step)) Mark();
            switch (step.What)
            {
                case "wait": Wait(step); break;
                case "move": Move(step); return;
                case "push": Push(step); break;
                case "down": Down(step); break;
                case "up": Up(step); break;
                case "wheel": Wheel(step); break;
                case "press": Press(step); break;
                case "release": Release(step.Name); break;
                case "text": Type(step.Text); break;
            }
            glided = false;
        }

        /// Whether this event may meet what the one before it makes of the screen: a menu that opens, a field that gets the keyboard. Keys after keys
        /// do not, because a program takes them in their order, and while something is held its times belong to whoever wrote them.
        bool Needs(Step step)
        {
            if (open == "" || buttons.Count > 0 || keys.Count > 0) return false;
            return step.What == "move" || open == "mouse" && (step.What == "press" || step.What == "text");
        }

        void Open(string what) { open = what; opened = Now; }

        /// Goes on as soon as the last event shows on the screen.
        void Answered()
        {
            open = "";
            while (Now - opened < Answers && !See.Answered(Now - opened, Pointer())) Pause(5);
            marked = false;
            due = Math.Max(due, Now);
        }

        bool Changes(Step step)
        {
            return step.What == "down" || step.What == "wheel" || step.What == "text" || step.What == "press"
                && !(Letters.Names.ContainsKey(step.Name) && Letters.IsModifier(Letters.Names[step.Name]));
        }

        /// Right before the event the screen is known. What an earlier one of this list has set off is over by then, or `Settles` is.
        /// Before the first one the toolbox has waited for that already.
        void Mark()
        {
            if (marked) return;
            if (open != "" && buttons.Count == 0 && keys.Count == 0) Answered();
            marked = true;
            double began = Now;
            Step next = steps.Skip(at).First(Changes);
            Point? place = next.What == "down" || next.What == "wheel" ? told ?? Pointer() : (Point?)null;
            bool rests = See.Mark(place, false);
            copied = Now - began;
            while (!rests && Now - opened < Settles) { Pause(10); rests = See.Mark(place, true); }
            due = Math.Max(due, Now);
        }

        /// The pointer rests at its place before a press, and what lights up under it does so now. The screen is copied within the same time. With
        /// a button down a program that is behind gets a little longer, because it sees only the last of all the places it has missed.
        void Wait(Step step)
        {
            if (!marked && at + 1 < steps.Count && Changes(steps[at + 1]))
            {
                // The end of a glide has shown the pointer already.
                double time = glided ? step.Time / 2 : step.Time, early = glided ? time : Math.Min(time / 2, copied);
                Go(time - early);
                Mark();
                Go(Math.Max(0, early - copied));
                return;
            }
            Asker its = start != null && moved ? new Asker() : null;
            using (its)
            {
                if (its != null) its.Ask(grabbed, Win.WindowFromPoint(start.Value), 1);
                Go(step.Time);
                if (its == null) return;
                for (double until = Now + Behind; its.Done < 1 && Now < until; ) Pause(5, its.News);
                due = Math.Max(due, Now);
            }
        }

        static Point Pointer() { Point at; Win.GetCursorPos(out at); return at; }

        void Move(Step step)
        {
            Point from = told ?? Pointer();
            // Without a button down a way that has no time of its own is a short glide, as of a hand. The programs use this time as well.
            double time = step.Time, glide = start == null && time == 0 ? Glide(from, step.At) : 0, gone = 0;
            bool glides = glide > 0;
            if (glides)
            {
                // The companion may be on its way already, see Aim. Then the pointer joins it there.
                time = glide;
                gone = Math.Min(time, Play.Ahead(step.At));
            }
            if (start == null && (gone == 0 || gone == time)) Peak.Goes(from, step.At, (time - gone) / 1000);
            glided = time - gone >= Quick;
            int count = Math.Max(1, (int)Math.Round(time / Tick));
            for (int i = Math.Min(count, 1 + (int)(gone / Tick)); i <= count; i++)
            {
                double share = glides ? Peak.Eased((double)i / count) : (double)i / count;
                var to = new Point((int)Math.Round(from.X + (step.At.X - from.X) * share), (int)Math.Round(from.Y + (step.At.Y - from.Y) * share));
                if (i == count) { to = step.At; Call.Follow(to); }
                moved |= start != null;
                Act(() => Hand.Lead(to, start));
                told = to;
                Go(gone == time ? 0 : time / count);
            }
        }

        /// How long the pointer takes for this way when nobody says how long, in milliseconds. 0: it is there at once.
        public static double Glide(Point from, Point to)
        {
            double far = Math.Sqrt(Math.Pow(to.X - from.X, 2) + Math.Pow(to.Y - from.Y, 2));
            return far >= Near ? Math.Min(Slow, Quick + Way * far) : 0;
        }

        /// The mouse itself, for programs that hide the pointer. Where the pointer is after that, nobody knows.
        void Push(Step step)
        {
            told = null;
            int count = Math.Max(1, (int)Math.Round(step.Time / Tick)), across = 0, down = 0;
            for (int i = 1; i <= count; i++)
            {
                int x = (int)Math.Round(step.Across * i / count) - across, y = (int)Math.Round(step.Down * i / count) - down;
                across += x;
                down += y;
                if (x != 0 || y != 0) Act(() => Hand.Send(Hand.Mice(1, x, y)));
                Go(step.Time / count);
            }
        }

        /// How far the pointer is from where it was sent.
        int Away()
        {
            if (told == null) return 0;
            Point there = Pointer();
            return Math.Max(Math.Abs(there.X - told.Value.X), Math.Abs(there.Y - told.Value.Y));
        }

        /// The pointer is where it was sent, and the right window lies under it.
        Point Under(IntPtr window, IntPtr other)
        {
            for (int i = 0; Away() > 2; i++)
            {
                if (i == 8 && Away() <= Near) break;        // a tremor of the mouse is no reason to stop: the press itself goes to the right place
                if (i == 8) throw No("The pointer does not go there: a program holds it, or hides it to turn a view. "
                    + "Such a program is steered with relative movements.");
                if (i == 4) Act(() => Hand.Lead(told.Value, start));
                Pause(5);
            }
            Point at = told ?? Pointer();
            Call.Follow(at);
            if (Desk.IsOurs(Desk.Root(Win.WindowFromPoint(at)))) throw No("A window of LAL Air covers this place.");
            IntPtr found = Desk.At(at.X, at.Y);
            if (found != Root(window) && (other == IntPtr.Zero || found != other))
                throw new Ended("moved", found == IntPtr.Zero ? "Nothing lies at this place any more."
                    : Desk.IsPrivate(found) || Desk.Called(found) == "" ? "Another window lies at this place now."
                    : "“" + Words.Short(Desk.Called(found), 60) + "” lies at this place now.");
            Allowed(found);
            return at;
        }

        static IntPtr Root(IntPtr window) { IntPtr root = Desk.Root(window); return root == IntPtr.Zero ? window : root; }

        void Down(Step step)
        {
            Point place = Under(step.Over, IntPtr.Zero);
            bool again = clicked != null && clicked.Name == step.Name && clicked.Over == step.Over && clicked.Called == step.Called
                && Math.Abs(place.X - clicked.At.X) + Math.Abs(place.Y - clicked.At.Y) < 5 && Now - pointed < Win.GetDoubleClickTime();
            if (step.Called != "") Called(step.Over, place, step.Called, again);
            MouseButton button = MouseButton.Of(step.Name);
            if (Hand.Show && Now - pointed > 500) Board.Mark(place);
            Act(() => Hand.Press(button.Down, button.Up, Away() > 0 ? told : null));
            Peak.Clicked(place);
            if (buttons.Count == 0) { start = place; grabbed = Root(step.Over); moved = false; }
            step.At = place;
            clicked = step;
            buttons[step.Name] = button;
            pointed = Now;
            Unsure();
        }

        /// The owner said yes to this control, or it is pressed more than once, so it is asked for its name once more. `again`: this is the second
        /// press of a double click. A program that needs longer for its answer than between two of these gets it without: it knew the first one.
        void Called(IntPtr window, Point place, string name, bool again)
        {
            Caret.Question question;
            bool known;
            for (double until = Now + (again ? 120 : 1500); ; Pause(20))
            {
                question = Caret.Named(Root(window), place);
                known = Await(question.Done, until - Now) && !question.Late;
                if (known || Now >= until) break;
            }
            if (!known && !again) throw No("The program has not said in time whether “" + Words.Short(name, 60) + "” is still there, so it was not "
                + "pressed. Try again in a moment.");
            if (known && Caret.Plain((string)question.Answer) != Caret.Plain(name))
                throw new Ended("moved", "“" + Words.Short(name, 60) + "” is not at this place any more.");
            due = Math.Max(due, Now);
        }

        bool Await(WaitHandle what, double most)
        {
            for (double until = Now + most; Now < until && !what.WaitOne(0); ) Pause(Math.Min(20, until - Now), what);
            return what.WaitOne(0);
        }

        void Up(Step step)
        {
            if (moved) Under(step.Over == IntPtr.Zero ? grabbed : step.Over, grabbed);
            Act(() => Hand.Lift(buttons[step.Name].Up, Away() > 0 ? told : null));
            buttons.Remove(step.Name);
            if (buttons.Count == 0) { start = null; moved = false; }
            pointed = Now;
            Open("mouse");
        }

        void Wheel(Step step)
        {
            foreach (bool across in new[] { false, true })
            {
                int left = (int)Math.Round((across ? step.Across : -step.Down) * 120);     // up is positive for Windows
                while (left != 0)
                {
                    Under(step.Over, IntPtr.Zero);
                    // An old setting sends the wheel to the window with the keyboard, wherever the pointer is.
                    if (Win.Setting(0x201C, 2) == 0 && Desk.Root(Win.GetForegroundWindow()) != Root(step.Over))
                        throw No("On this computer the wheel turns what has the keyboard, and that is another window. "
                            + "Bring this one to the front first.");
                    int turn = Math.Max(-120, Math.Min(120, left));
                    left -= turn;
                    Act(() => Hand.Send(Hand.Mice(across ? 0x1000u : 0x800u, 0, 0, turn)));
                    Go(20);
                }
            }
            Open("mouse");
        }

        // Keys --------------------------------------------------------------------------------------------------------------------------

        /// The control that has the keyboard, or the window when it does not say.
        static IntPtr Control()
        {
            IntPtr front = Win.GetForegroundWindow(), control = Win.Keyboard(front);
            return control == IntPtr.Zero ? front : control;
        }

        /// Whether what has the keyboard is what the keys are for. A menu or a list belongs to its window. A window with a title is one of its own,
        /// also a question that has just come up: nobody has seen it yet.
        bool IsRight(IntPtr front)
        {
            return front != IntPtr.Zero && (front == window || IsPopup(front, window) || Win.IsWindowVisible(window) && IsPopup(window, front));
        }

        static bool IsPopup(IntPtr one, IntPtr of) { return Desk.Called(one) == "" && Win.Class(one) != "#32770" && Desk.Belongs(one, of); }

        static Ended Elsewhere(IntPtr now)
        {
            return new Ended("moved", now == IntPtr.Zero ? "No window has the keyboard." : Hand.Moved(now).Message);
        }

        /// The right window has the keyboard. After a press of the mouse it may need a moment to get it.
        IntPtr Front()
        {
            double until = Now + (Now - pointed < 1000 ? 800 : 0), none = Now + 500;
            while (true)
            {
                IntPtr front = Desk.Root(Win.GetForegroundWindow());
                if (IsRight(front))
                {
                    if (Desk.IsPrivate(front)) throw Desk.LeftAlone();      // a page may have become private since the list began
                    return front;
                }
                if (Now >= (front == IntPtr.Zero ? Math.Max(until, none) : until)) throw Elsewhere(front);
                Pause(10);
            }
        }

        static readonly string[] leading = { "tab", "enter", "numpadenter", "escape" };         // keys that can bring the keyboard into another field
        void Unsure() { printing = hasty = false; secret = null; }

        void Press(Step step)
        {
            Letters letters = Letters.Of(Control());
            if (letters.Layout == IntPtr.Zero) letters = new Letters(Win.GetKeyboardLayout(0), false);
            bool media = IsMedia(step.Name), led = keys.Keys.Any(name => name != "shift" && name != "rightshift" && Letters.Names.ContainsKey(name)
                && Letters.IsModifier(Letters.Names[name]));
            if (!step.Free && !media) Front();
            if (step.Name.Length == 1 && !led && !printing)
            {
                // A series for a game must not wait for this. A text can.
                if (secret == null || secret.Late && !secret.Open) secret = Caret.Read(1);
                printing = NotSecret(hasty ? 0 : 100);
                hasty = true;
            }
            List<int> codes = letters.Keys(step.Name, led);
            if (codes == null) throw No("There is no key “" + step.Name + "” on this keyboard.");
            var ups = keys[step.Name] = new List<Win.Input>();
            foreach (int code in codes)
            {
                Win.Input down = Letters.Stroke(code, letters.Layout, false), up = Letters.Stroke(code, letters.Layout, true);
                bool isDown = keys.Values.Any(all => all.Any(u => u.Data.Key.Code == up.Data.Key.Code && u.Data.Key.Flags == up.Data.Key.Flags));
                if (isDown) continue;
                Act(() => Hand.Press(down, up));
                ups.Add(up);
                if (Letters.IsModifier(code) || media) continue;
                // Windows makes the repeats of a held key from what the keyboard sends, and from here it gets none.
                again = down;
                next = Now + Delay();
            }
            looked = Now;
            if (!step.Free) Open("keys");
            if (led || leading.Contains(step.Name)) Unsure();
        }

        void Release(string name)
        {
            foreach (Win.Input up in Enumerable.Reverse(keys[name]))
            {
                if (again != null && again.Value.Data.Key.Code == up.Data.Key.Code) again = null;
                Win.Input its = up;
                Act(() => Hand.Lift(its));
            }
            keys.Remove(name);
        }

        /// Only the hands can notice that the keyboard has moved into a field for a password meanwhile. False when nobody knows, because the program
        /// has not answered in time. One that says nothing about its fields at all has answered.
        bool NotSecret(double most)
        {
            IntPtr control = Control();
            bool box = Win.Class(control).ToUpperInvariant().Contains("EDIT"), hidden = box && (Win.GetWindowLong(control, -16) & 0x20) != 0;
            bool told = !hidden && secret != null && Await(secret.Told, box ? Math.Min(most, 400) : most);
            if (hidden || told && secret.Secret) throw No("This is a field for a password. Only the owner types there.");
            return box || told && (secret.Open || !secret.Late);        // the boxes of Windows say it themselves, also when their program is busy
        }

        // Texts -------------------------------------------------------------------------------------------------------------------------

        Asker asker;
        IntPtr front, control;                  // the window and the control that get the letters
        int sent, free, all;                    // letters since the text began; as many of them count as taken; and those of the whole text
        double waited, spent;                   // for answers, and on reading what the program shows, in all
        IntPtr mute = new IntPtr(-1), last;     // a control that tells nothing about its text, or too slowly; the one that got the last text
        double beat;                            // how long a key is down, and up: a long text goes faster, for the program is asked how far it is

        void Type(string text)
        {
            if (text == "") return;
            sent = free = 0;
            all = text.Count(c => !char.IsLowSurrogate(c));
            using (asker = new Asker())
            {
                Letters letters;
                Written before = Ready(1000, text.Length, out letters);
                Win.Input? shift = null;
                int begun = 0, count = 0;       // where the piece begins that is compared next; letters that are done
                for (int i = 0; i < text.Length; i++, part = ++count)
                {
                    char c = text[i] == '\r' ? '\n' : text[i];
                    if (text[i] == '\r' && i + 1 < text.Length && text[i + 1] == '\n') continue;
                    bool ends = c == '\n' || c == '\t';
                    Same();
                    int key = c == '\n' ? 0x0D : c == '\t' ? 0x09 : letters.Of(c);
                    bool shifted = key >= 0 && (key & Letters.Shift) != 0;
                    if (key < 0 || ends) CaughtUp(true); else if (shifted != (shift != null)) CaughtUp(false);
                    if (shift != null && !shifted)
                    {
                        Win.Input up = shift.Value;
                        Act(() => Hand.Lift(up));
                        shift = null;
                    }
                    if (ends) before = Compare(before, text.Substring(begun, i - begun), letters);      // before it is sent off
                    if (key < 0)
                    {
                        Act(() => Hand.Send(Letters.Sign(c, false), Letters.Sign(c, true)));
                        if (char.IsHighSurrogate(c)) Second(text[++i]);
                        part = count + 1;
                        Out();
                        Still(SignRest);
                        continue;
                    }
                    if (shifted && shift == null)
                    {
                        Win.Input down = Letters.Stroke(Letters.LeftShift, letters.Layout, false);
                        Win.Input up = Letters.Stroke(Letters.LeftShift, letters.Layout, true);
                        Act(() => Hand.Press(down, up));
                        shift = up;
                    }
                    Win.Input press = Letters.Stroke(key & 0xFF, letters.Layout, false), lift = Letters.Stroke(key & 0xFF, letters.Layout, true);
                    Act(() => Hand.Press(press, lift));
                    part = count + 1;
                    Still(beat);
                    Act(() => Hand.Lift(lift));
                    Out();
                    Still(beat);
                    if (!ends) continue;
                    // What a line break sets off has to be over before the next letter, and the keyboard may be in another field now.
                    CaughtUp(true);
                    Still(BreakRest);
                    begun = i + 1;
                    if (begun < text.Length) before = c == '\t' ? Ready(400, text.Length - begun, out letters) : Field(text.Length - begun);
                }
                CaughtUp(true);
                if (shift != null) { Win.Input up = shift.Value; Act(() => Hand.Lift(up)); }
                at++;                           // all of it is out, whatever the program shows
                part = 0;
                if (begun < text.Length) Compare(before, text.Substring(begun), letters);
                at--;
                last = control;
            }
            Open("keys");
            due = Now;
        }

        /// The other half of an emoji. Nothing ends a list between the two, because half of one is no letter.
        void Second(char half)
        {
            asker.Ask(front, control, ++sent);
            alarm.Wait(SignRest);
            for (double until = Now + 200; asker.Done < sent && Now < until; ) alarm.Wait(10, asker.News);
            Hand.Send(Letters.Sign(half, false), Letters.Sign(half, true));
        }

        /// A time between two letters. It is not made up for: a program needs the pause, not the pace.
        void Still(double milliseconds) { due = Now; Go(milliseconds); }

        /// A letter went out. The program is asked for it, and gets only so many more before it answers.
        void Out()
        {
            sent++;
            asker.Ask(front, control, sent);
            if (sent - Math.Max(free, asker.Done) < Ahead) return;
            // One that is busy answers late, and then nobody knows how far it is. It gets the rest slowly.
            double began = Now;
            for (int answers = asker.Answers; sent - asker.Done >= Ahead; Pause(20, asker.News))
            {
                if (asker.Answers > answers + 2 || Now - began > 1000 && asker.Answers > answers) break;
                if (Now - began > Silent) throw No("The program does not answer. " + part + " of " + all + " letters were sent.");
            }
            free = sent;
        }

        /// Waits until the program has got as far as the last letter, but not for long: one that never answers in time gets its text all the same.
        /// `strict`: a letter without a key comes, or came, and one that is late would find the next one in its place. Shift is not lost like this,
        /// because Windows tells of it in the order of the keys. But some programs ask for it at their own time, so a sign of life is waited for.
        void CaughtUp(bool strict)
        {
            double began = Now, until = began + (waited < (strict ? Budget : Budget / 3) ? Patience : strict ? 20 : 2);
            for (int answers = asker.Answers; asker.Done < sent && Now < until && (strict || asker.Answers < answers + 2); )
                Pause(Math.Min(20, until - Now), asker.News);
            waited += Now - began;
        }

        /// The keyboard is still where the letters are meant to go.
        void Same()
        {
            Check();
            IntPtr there = Win.GetForegroundWindow();
            if (there == front) return;
            Front();
            front = there;
            control = Win.Keyboard(there);
        }

        /// The first letters of a text get lost where the keyboard is still on its way to a field. So the window and its control have to be the same
        /// for a moment, no menu may be open, and the program must have answered. Returns what stands before the caret.
        Written Ready(double most, int length, out Letters letters)
        {
            double until = Now + most, since = Now;
            bool taken;
            Front();
            front = Win.GetForegroundWindow();
            control = Win.Keyboard(front, out taken);
            // The next line of a long text goes where the one before it went.
            double calm = control == last && control != IntPtr.Zero ? 10 : 50;
            while (taken || Now - since < calm)
            {
                if (Now > until && taken) throw No("A menu is open, and letters would choose from it.");
                if (Now > until) break;
                Pause(10);
                Front();
                IntPtr then = front, was = control;
                front = Win.GetForegroundWindow();
                control = Win.Keyboard(front, out taken);
                if (front != then || control != was || taken) since = Now;
            }
            sent++;
            asker.Ask(front, control, sent);
            for (until = Now + most; asker.Done < sent && Now < until; ) Pause(20, asker.News);
            if (asker.Done < sent && Win.IsHungAppWindow(front)) throw No("The program does not answer.");
            letters = Letters.Of(control == IntPtr.Zero ? front : control);
            return Field(length);
        }

        /// What stands before the caret of the field that has the keyboard now, which must be none for a password. While nobody knows that, nothing
        /// is typed: a program that is late is asked again for a while.
        Written Field(int length)
        {
            for (double until = Now + Secrecy; ; Pause(50))
            {
                control = Win.Keyboard(front);
                secret = Caret.Read(Math.Min(length, Most) + 400);
                if (NotSecret(Math.Max(0, until - Now))) break;
                if (Now >= until) throw No("The program has not said yet whether this is a field for a password, so "
                    + (part > 0 ? "the rest" : "this") + " was not typed. Try again in a moment.");
            }
            if (secret == null || !Await(secret.Done, 400) || secret.Late) { mute = control; return null; }
            NotSecret(0);                   // the keyboard may have moved while the rest was asked for
            return secret.Answer as Written;
        }

        /// Compares a piece of the text with what the program shows. Another text ends the list: nothing is typed twice, and no Enter sends it off.
        /// Returns what stands before the caret now, for the next piece.
        Written Compare(Written before, string typed, Letters letters)
        {
            if (typed.Trim() == "") return before;
            if (typed.Length > Most) typed = typed.Substring(typed.Length - Most);
            string shown = "", seen = null;
            double began = Now, first = 0;
            var verdict = Verdict.Unknown;
            bool sure = false;                  // it was another text twice, with some time between
            Written after = null;
            while (mute != control && spent + Now - began < 3000)
            {
                Caret.Question question = Caret.Read(typed.Length + 400);
                if (question == null || !Await(question.Done, 400)) { mute = control; break; }
                after = question.Answer as Written;
                if (after == null || after.Text == null) { mute = control; break; }
                verdict = Echo.Compare(before, after, typed, letters, out shown);
                if (verdict == Verdict.Same) break;
                bool differs = verdict == Verdict.Other;
                sure = differs && seen == shown && Now - first >= 250;          // a page that tells of its text late is not taken for a wrong one
                if (sure) break;
                if (!differs) seen = null;
                else if (seen != shown) { seen = shown; first = Now; }
                if (Now - began > (verdict == Verdict.Unknown ? 200 : 800)) { verdict = Verdict.Unknown; break; }
                Pause(40);
            }
            if (verdict == Verdict.Other && !sure) verdict = Verdict.Unknown;
            if (mute == control) { verdict = Verdict.Unknown; after = null; }
            spent += Now - began;
            string what = verdict == Verdict.Same ? "same" : verdict == Verdict.Other ? "other" : "unknown";
            if (heard == "" || what == "other" || heard == "same") heard = what;
            if (what != "other") return after;
            Echo.Part(ref shown, ref typed);
            throw new Ended("text", "The program shows “" + shown + "” where “" + typed + "” was typed.");
        }
    }
}
