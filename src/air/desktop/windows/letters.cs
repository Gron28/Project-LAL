// What typing needs to know: which key makes which letter, whether a program has taken the last ones, and what it shows of them afterwards.
using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using Microsoft.Win32.SafeHandles;

namespace Air
{
    /// The keys of one keyboard layout. A key is its number for Windows, with Wide for the second one of its kind (right Ctrl, the arrows) and with
    /// Shift when Shift is held with it.
    class Letters
    {
        public const int Wide = 0x100, Shift = 0x200, Third = 0x400, LeftShift = 0xA0, LeftCtrl = 0xA2, LeftAlt = 0xA4, AltGr = 0x1A5, Super = 0x15B;

        public static readonly Dictionary<string, int> Names = new Dictionary<string, int>
        {
            { "ctrl", LeftCtrl }, { "alt", LeftAlt }, { "altgr", AltGr }, { "shift", LeftShift }, { "super", Super }, { "rightctrl", 0x1A3 },
            { "rightshift", 0xA1 }, { "enter", 0x0D }, { "escape", 0x1B }, { "tab", 0x09 }, { "space", 0x20 }, { "backspace", 0x08 },
            { "delete", 0x12E }, { "insert", 0x12D }, { "home", 0x124 }, { "end", 0x123 }, { "pageup", 0x121 }, { "pagedown", 0x122 },
            { "up", 0x126 }, { "down", 0x128 }, { "left", 0x125 }, { "right", 0x127 }, { "print", 0x12C }, { "menu", 0x15D }, { "pause", 0x13 },
            { "capslock", 0x14 }, { "numlock", 0x190 }, { "scrolllock", 0x91 }, { "browserback", 0x1A6 }, { "browserforward", 0x1A7 },
            { "mute", 0x1AD }, { "volumedown", 0x1AE }, { "volumeup", 0x1AF }, { "nexttrack", 0x1B0 },
            { "previoustrack", 0x1B1 }, { "stoptrack", 0x1B2 }, { "playpause", 0x1B3 },
            { "numpadenter", 0x10D }, { "numpadplus", 0x6B }, { "numpadminus", 0x6D }, { "numpadtimes", 0x6A },
            { "numpaddivide", 0x16F }, { "numpaddot", 0x6E },
        };
        static readonly int[] modifiers = { LeftShift, 0xA1, LeftCtrl, 0x1A3, LeftAlt, AltGr, Super };
        // Languages that are written with an input method, or can be: it would keep the keys for itself and make other letters of them.
        static readonly HashSet<int> composed = new HashSet<int> { 0x04, 0x11, 0x12, 0x2A, 0x39, 0x45, 0x46, 0x47, 0x48, 0x49, 0x4A, 0x4B, 0x4C,
            0x4D, 0x4E, 0x4F, 0x57, 0x5B, 0x5E, 0x61, 0x78 };
        static readonly ConcurrentDictionary<Tuple<IntPtr, bool>, Letters> known = new ConcurrentDictionary<Tuple<IntPtr, bool>, Letters>();

        static Letters()
        {
            for (int i = 1; i <= 24; i++) Names["f" + i] = 0x6F + i;
            for (int i = 0; i < 10; i++) Names["numpad" + i] = 0x60 + i;
        }

        public readonly IntPtr Layout;
        readonly Dictionary<char, int> text = new Dictionary<char, int>(),     // letters that one key makes, alone or with Shift, as Caps Lock is now
            strokes = new Dictionary<char, int>();                              // all that a finger can press, as if Caps Lock was off
        readonly Dictionary<char, char> bare = new Dictionary<char, char>();    // what the same key makes without Shift

        public Letters(IntPtr layout, bool caps)
        {
            Layout = layout;
            if (layout == IntPtr.Zero) return;
            if (!composed.Contains(layout.ToInt32() & 0x3FF)) Read(text, caps, false);
            Read(strokes, false, true);
            foreach (KeyValuePair<char, int> one in strokes.Where(s => (s.Value & Shift) != 0 && (s.Value & Third) == 0))
            {
                char other = strokes.FirstOrDefault(s => s.Value == (one.Value & 0xFF)).Key;
                if (other != 0) bare[one.Key] = other;
            }
        }

        /// The layout that the keys of this window have now, which is not always ours. Consoles do not say.
        public static Letters Of(IntPtr window)
        {
            IntPtr layout = Win.GetKeyboardLayout(Win.GetWindowThreadProcessId(window, IntPtr.Zero));
            // A thread learns the state of the keys when it is new. One that never reads input would not hear of a change.
            bool caps = false;
            Program.Start("caps", () => caps = (Win.GetKeyState(0x14) & 1) != 0).Join(200);
            return known.GetOrAdd(Tuple.Create(layout, caps), key => new Letters(key.Item1, key.Item2));
        }

        void Read(Dictionary<char, int> found, bool caps, bool all)
        {
            int[] codes = new[] { 0x20 }.Concat(Enumerable.Range(0x30, 10)).Concat(Enumerable.Range(0x41, 26)).Concat(Enumerable.Range(0xBA, 0x29))
                .ToArray();
            foreach (int with in all ? new[] { 0, Shift, Third, Third | Shift } : new[] { 0, Shift })
                foreach (int code in codes)
                {
                    uint scan = Win.MapVirtualKeyExW((uint)code, 4, Layout);
                    if (scan == 0) continue;
                    var state = new byte[256];
                    if ((with & Shift) != 0) state[0x10] = 0x80;
                    if ((with & Third) != 0) state[0x11] = state[0x12] = 0x80;
                    if (caps) state[0x14] = 1;
                    var made = new char[8];
                    // 4: without a trace in the state of the keyboard. Below 0 it is an accent that waits for the next letter.
                    int count = Win.ToUnicodeEx((uint)code, scan, state, made, 8, 4, Layout);
                    if (count != 1 && !(all && count < 0) || made[0] < ' ' || made[0] == 127 || found.ContainsKey(made[0])) continue;
                    found[made[0]] = code | with;
                }
        }

        /// The key that makes this letter in a text, or -1 when it has to be sent without a key.
        public int Of(char letter) { int key; return text.TryGetValue(letter, out key) ? key : -1; }

        public char Bare(char letter) { char other; return bare.TryGetValue(letter, out other) ? other : '\0'; }

        /// The keys for one name of a key, those to hold first, or null. Letters and digits are the same keys on every layout. `led`: ctrl, alt or
        /// super is down, so that a capital only says which key is meant.
        public List<int> Keys(string name, bool led)
        {
            int key;
            if (Names.TryGetValue(name, out key)) return new List<int> { key };
            if (name.Length != 1) return null;
            char c = name[0];
            if (c >= 'a' && c <= 'z' || c >= '0' && c <= '9') return new List<int> { char.ToUpperInvariant(c) };
            if (c >= 'A' && c <= 'Z') return led ? new List<int> { c } : new List<int> { LeftShift, c };
            if (!strokes.TryGetValue(c, out key)) return null;
            var keys = new List<int>();
            if ((key & Third) != 0) keys.Add(AltGr);
            if ((key & Shift) != 0) keys.Add(LeftShift);
            keys.Add(key & 0xFF);
            return keys;
        }

        public static bool IsModifier(int key) { return modifiers.Contains(key); }
        public static bool IsMedia(int key) { return key >= 0x1AD && key <= 0x1B3; }

        /// A key as a finger presses it: with its number for the programs that read messages, and its place for the games that read the keyboard.
        public static Win.Input Stroke(int key, IntPtr layout, bool up)
        {
            uint scan = (key & 0xFF) == 0x2C ? 0x37 : Win.MapVirtualKeyExW((uint)(key & 0xFF), 0, layout);
            return Of(new Win.KeyInput { Code = (ushort)(key & 0xFF), Scan = (ushort)(scan & 0xFF),
                Flags = (up ? 2u : 0) | ((key & Wide) != 0 ? 1u : 0), Mark = Hand.Mark });
        }

        /// A letter without a key. Windows keeps it in a single place, where the next one overwrites it.
        public static Win.Input Sign(char letter, bool up)
        {
            return Of(new Win.KeyInput { Scan = letter, Flags = 4u | (up ? 2u : 0), Mark = Hand.Mark });
        }

        static Win.Input Of(Win.KeyInput key) { return new Win.Input { Kind = 1, Data = new Win.Either { Key = key } }; }
    }

    /// Waits to a millisecond. Windows by itself wakes a program 64 times a second.
    sealed class Alarm : IDisposable
    {
        readonly ManualResetEvent timer = new ManualResetEvent(false);

        public Alarm()
        {
            IntPtr made = Win.CreateWaitableTimerExW(IntPtr.Zero, IntPtr.Zero, 2, 0x1F0003);
            if (made == IntPtr.Zero) made = Win.CreateWaitableTimerExW(IntPtr.Zero, IntPtr.Zero, 0, 0x1F0003);       // an older Windows
            if (made == IntPtr.Zero) throw new System.ComponentModel.Win32Exception();
            timer.SafeWaitHandle = new SafeWaitHandle(made, true);
        }

        /// False when one of the others came first.
        public bool Wait(double milliseconds, params WaitHandle[] others)
        {
            long due = -Math.Max(1, (long)(milliseconds * 10000));
            Win.SetWaitableTimer(timer.SafeWaitHandle.DangerousGetHandle(), ref due, 0, IntPtr.Zero, IntPtr.Zero, false);
            return WaitHandle.WaitAny(others.Concat(new[] { timer }).ToArray(), (int)milliseconds + 1000) >= others.Length;
        }

        public void Dispose() { timer.Dispose(); }
    }

    /// Asks a program all the time how far it has got, without anybody waiting for the answer.
    ///
    /// Windows hands a question over before the keys that wait in line, so an answer alone does not mean that they are done. But a program with keys
    /// in line is at work, and one at work answers late. Only when it has answered at once, and again, and again, there is nothing left in its line.
    sealed class Asker : IDisposable
    {
        const double AtOnce = 1;        // milliseconds
        public readonly AutoResetEvent News = new AutoResetEvent(false);
        readonly AutoResetEvent wake = new AutoResetEvent(false);
        volatile Tuple<IntPtr, IntPtr, int> wanted;     // the window in front, the control with the keyboard, and the number of the letter
        volatile int done, answers;
        volatile bool ended;

        public Asker() { Program.Start("ask", Work); }
        /// The number of the last letter that it has certainly taken.
        public int Done { get { return done; } }
        /// How often it has answered at all.
        public int Answers { get { return answers; } }
        public void Ask(IntPtr window, IntPtr control, int number) { wanted = Tuple.Create(window, control, number); wake.Set(); }

        void Work()
        {
            var clock = new Stopwatch();
            using (var alarm = new Alarm())
                while (!ended)
                {
                    wake.WaitOne();
                    int quick = 0, number = 0;
                    for (Tuple<IntPtr, IntPtr, int> it = wanted; !ended && it != null && done < it.Item3; it = wanted)
                    {
                        if (quick == 0) number = it.Item3;
                        clock.Restart();
                        bool answered = Answered(it);
                        quick = answered && clock.Elapsed.TotalMilliseconds < AtOnce ? quick + 1 : 0;
                        if (answered) answers++;
                        if (quick == 3) { done = number; quick = 0; }
                        if (answered) News.Set();
                        alarm.Wait(answered ? 1 : 30);
                    }
                }
        }

        static bool Answered(Tuple<IntPtr, IntPtr, int> it)
        {
            IntPtr answer;
            if (it.Item2 == IntPtr.Zero || !Win.IsWindow(it.Item2)) return !Win.IsWindow(it.Item1) || Desk.Answers(it.Item1, 2000);
            return Win.SendMessageTimeoutW(it.Item2, 0, IntPtr.Zero, IntPtr.Zero, 2, 2000, out answer) != IntPtr.Zero;
        }

        public void Dispose() { ended = true; wake.Set(); }
    }

    /// What a program says stands before its caret.
    class Written
    {
        public string Key = "", Text;   // which control; the text, or null when it tells none
        public bool Whole;              // the text begins where that of the control begins
    }

    /// Questions to the control with the keyboard. They run on a thread of their own, because some programs hold up a question for ever.
    static class Caret
    {
        [ComImport, Guid("34723aff-0c9d-49d0-9896-7ab52df8cd8a"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface IAsk
        {
            void _VtblGap1_3();
            IElement ElementFromHandle(IntPtr window);      // what the unseen desktop of the tests asks: it has no focus
            void _VtblGap2_1();
            IElement GetFocusedElement();
        }

        [ComImport, Guid("a543cc6a-f4ae-494b-8239-c814481187a8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface ISpan
        {
            ISpan Clone();
            void _VtblGap1_8();
            [return: MarshalAs(UnmanagedType.BStr)] string GetText(int most);
            void _VtblGap2_1();
            int MoveEndpointByUnit(int end, int unit, int count);
            void MoveEndpointByRange(int end, ISpan other, int its);
        }

        public class Question
        {
            // Whether the field is for a password is told first, because a program that is always busy takes long for each part of the answer.
            public readonly ManualResetEvent Told = new ManualResetEvent(false), Done = new ManualResetEvent(false);
            public volatile object Answer;
            public volatile bool Secret, Open;  // it is for a password; it is not
            public volatile bool Late;          // it did not answer in time: nobody knows the rest, and that is not “nothing”
        }

        static readonly BlockingCollection<Action> waiting = new BlockingCollection<Action>();
        static IAsk ui;
        static int open, begun;         // questions without an answer, and since when it has been working at one, in milliseconds since the start
        static readonly object starting = new object(), held = new object();
        static Thread worker;

        /// Whether a program was only too busy for an answer. Windows has several numbers for that.
        public static bool IsLate(Exception problem)
        {
            return new[] { 0x80131505, 0x800705B4, 0x8001011F, 0x80010001, 0x8001010A }.Contains(unchecked((uint)Marshal.GetHRForException(problem)));
        }

        /// Null while an earlier question is held up.
        static Question Ask(Func<Question, object> what)
        {
            lock (starting)
                if (worker == null) worker = Program.Start("caret", () => { foreach (Action job in waiting.GetConsumingEnumerable()) job(); });
            if (Interlocked.Increment(ref open) == 1) begun = Environment.TickCount;
            else if (unchecked(Environment.TickCount - begun) > 700) { Interlocked.Decrement(ref open); return null; }
            var question = new Question();
            waiting.Add(() =>
            {
                begun = Environment.TickCount;
                try
                {
                    if (ui == null)
                    {
                        var made = new CUIAutomation8();
                        ((IAutomation)made).SetAutoSetFocus(0);
                        ((IAutomation)made).SetConnectionTimeout(2000);
                        ((IAutomation)made).SetTransactionTimeout(2000);
                        ui = (IAsk)made;
                    }
                    question.Answer = what(question);
                    question.Late = question.Answer == held;
                }
                catch (Exception e)         // it says nothing, or has just gone. An error that took a while comes from a program that is too busy
                {
                    question.Late = IsLate(e) || unchecked(Environment.TickCount - begun) > 40;
                }
                Interlocked.Decrement(ref open);
                question.Told.Set();
                question.Done.Set();
            });
            return question;
        }

        /// The first question of all takes a tenth of a second. Nobody should wait for it in the middle of a word.
        public static void Warm() { Ask(q => ui); }

        static IElement Focused() { return ui.GetFocusedElement(); }

        public static Question Read(int most)
        {
            return Ask(question =>
            {
                // For a window that hangs Windows answers itself, and says of no field that it is for a password.
                IntPtr front = Win.GetForegroundWindow();
                if (front != IntPtr.Zero && !Desk.Answers(front, 500)) return held;
                try { return Read(question, Focused(), most); }
                catch (COMException e)
                {
                    if (IsLate(e)) throw;
                    return Read(question, Focused(), most);     // the field has just gone, and another one has come
                }
            });
        }

        static Written Read(Question question, IElement element, int most)
        {
            if (element == null) return null;
            var id = element.GetCurrentPropertyValue(Uia.RuntimeId) as int[];
            question.Secret = true.Equals(element.GetCurrentPropertyValue(Uia.Password)) || id != null && Veil.Knows(string.Join(".", id));
            question.Open = !question.Secret;
            question.Told.Set();
            if (question.Secret) return null;
            var said = new Written { Key = id == null ? "" : string.Join(".", id) };
            object pattern = null;
            try { pattern = element.GetCurrentPattern(Uia.TextPattern); } catch (COMException) { }
            if (pattern != null)
            {
                ITextRanges chosen = ((IText)pattern).GetSelection();
                if (chosen != null && chosen.Length() > 0)
                {
                    var span = (ISpan)chosen.GetElement(0);
                    ISpan start = span.Clone();
                    span.MoveEndpointByRange(1, start, 0);              // what is selected is replaced, or offered by the program itself
                    said.Whole = span.MoveEndpointByUnit(0, 0, -most) > -most;
                    said.Text = span.GetText(2 * most);
                    return said;
                }
            }
            if (!true.Equals(element.GetCurrentPropertyValue(Uia.HasValue))) return said;
            said.Text = element.GetCurrentPropertyValue(Uia.Value) as string;
            said.Whole = said.Text != null && said.Text.Length <= most;
            if (said.Text != null && !said.Whole) said.Text = said.Text.Substring(said.Text.Length - most);
            return said;
        }

        /// The name of the control at a place, "" when it has none. The eyes are asked, because they have told the name that this is compared with:
        /// they take it from a label, a hint or a description when a control has none itself. On a thread of its own, or a program that is late
        /// here would keep everybody waiting who wants to type.
        public static Question Named(IntPtr window, Point at)
        {
            var question = new Question();
            Program.Start("named", () =>
            {
                try
                {
                    Thing found = Eyes.Named(window, at);
                    question.Answer = found == null ? "" : found.Name;
                }
                catch (Exception) { question.Late = true; }         // the window has just changed, or is too busy: whoever asks again will hear it
                question.Done.Set();
            });
            return question;
        }

        public static string Plain(string name)
        {
            string text = Words.Caption(name ?? "", "").ToLowerInvariant();
            return text.TrimEnd('…', '.', ' ');
        }
    }

    enum Verdict { Same, Other, Late, Unknown }

    /// Compares what was typed with what the program shows. Programs change what is typed for good reasons: they number lists, group digits, correct
    /// words, turn signs into pictures. So it is only called another text when it is sure to be one: when it differs in one of the ways in which
    /// typing goes wrong and no program writes. Whatever else is there is not known.
    static class Echo
    {
        class Flat
        {
            public string Raw, Full, Loose;     // as it is; without spaces, with one kind of quotes and dashes; and only its letters and digits
            public List<int> At = new List<int>();

            public Flat(string text)
            {
                Raw = text ?? "";
                var full = new StringBuilder();
                for (int i = 0; i < Raw.Length; i++)
                {
                    char c = Raw[i];
                    UnicodeCategory kind = char.GetUnicodeCategory(c);
                    if (char.IsWhiteSpace(c) || char.IsControl(c) || kind == UnicodeCategory.Format) continue;
                    if (c == '\uFFFC' || c >= '\uFE00' && c <= '\uFE0F') continue;       // a picture; the look of the sign before it
                    string same = c.ToString();
                    if ("“”„‟«»″".IndexOf(c) >= 0) same = "\"";
                    else if ("‘’‚‛′´`".IndexOf(c) >= 0) same = "'";
                    else if ("‐‑‒–—―−".IndexOf(c) >= 0) same = "-";
                    else if (c == '…') same = "...";
                    foreach (char one in same) { full.Append(one); At.Add(i); }
                }
                Full = full.ToString();
                Loose = new string(Full.Where(IsLetter).ToArray());
            }
        }

        static bool IsLetter(char c)
        {
            return char.IsLetterOrDigit(c) || char.IsSurrogate(c) || char.GetUnicodeCategory(c) == UnicodeCategory.NonSpacingMark;
        }

        /// `before` and `after` are what stood before the caret then and stands there now. `shown` is what has come, as the program shows it.
        public static Verdict Compare(Written before, Written after, string typed, Letters letters, out string shown)
        {
            shown = "";
            var wanted = new Flat(typed);
            if (after == null || after.Text == null || wanted.Full == "") return Verdict.Unknown;
            var now = new Flat(after.Text);
            var then = before == null || before.Text == null || before.Key != after.Key ? null : new Flat(before.Text);
            if (then != null && now.Full == then.Full) return Verdict.Late;
            if (now.Full.EndsWith(wanted.Full, StringComparison.Ordinal)) return Verdict.Same;
            int start = then == null ? (after.Whole ? 0 : -1) : Begin(then, before.Whole && after.Whole, now, wanted.Full.Length);
            if (start < 0) return Verdict.Unknown;
            string come = now.Full.Substring(start), want = wanted.Full;
            if (come == "") return Verdict.Late;
            shown = now.Raw.Substring(now.At[start]).Trim();
            if (come.Contains(want)) return Verdict.Same;
            if (want.StartsWith(come, StringComparison.Ordinal)) return Verdict.Late;
            if (come.Length == want.Length && letters != null)
            {
                List<int> bare = Enumerable.Range(0, want.Length).Where(i => IsBare(come[i], want[i], letters)).ToList();
                bool more = Enumerable.Range(0, want.Length).Except(bare).Any(i => char.ToLowerInvariant(come[i]) != char.ToLowerInvariant(want[i]));
                if (bare.Count > 0 && !more) return Verdict.Other;     // “1” for “!”: Shift came too late
            }
            // A sign that nobody typed is the program's own: it makes something of what is typed.
            string little = want.ToLowerInvariant();
            if (come.ToLowerInvariant().Any(c => little.IndexOf(c) < 0) || come.Contains("...") && !want.Contains("...")) return Verdict.Unknown;
            string few = new Flat(come).Loose.ToLowerInvariant(), many = wanted.Loose.ToLowerInvariant();
            if (few == "" || few != many && many.StartsWith(few, StringComparison.Ordinal)) return Verdict.Late;
            if (few.Length == many.Length) return few != many && IsOverwritten(few, many) ? Verdict.Other : Verdict.Unknown;
            return few.Length < many.Length && IsEaten(few, many, typed, shown) ? Verdict.Other : Verdict.Unknown;
        }

        static bool IsBare(char shown, char typed, Letters letters) { return !char.IsLetter(typed) && letters.Bare(typed) == shown; }

        /// Where in the text of now what has come begins, or -1.
        static int Begin(Flat then, bool whole, Flat now, int length)
        {
            if (whole) return now.Full.StartsWith(then.Full, StringComparison.Ordinal) ? then.Full.Length : -1;
            if (then.Full.Length < 12) return -1;
            string end = then.Full.Substring(Math.Max(0, then.Full.Length - 40));
            int best = -1;
            // The same words may stand there more than once. The right place leaves about as much behind it as was typed.
            for (int at = now.Full.IndexOf(end, StringComparison.Ordinal); at >= 0; at = now.Full.IndexOf(end, at + 1, StringComparison.Ordinal))
            {
                int here = at + end.Length;
                if (best < 0 || Math.Abs(now.Full.Length - here - length) < Math.Abs(now.Full.Length - best - length)) best = here;
            }
            return best;
        }

        /// “LAL dddddd”: a program that was late found a later letter in the place of the one that it came for. A corrected word (“teh”) keeps its
        /// letters.
        static bool IsOverwritten(string shown, string typed)
        {
            int at = 0;
            if (Enumerable.Range(0, shown.Length).Count(i => shown[i] != typed[i]) < 2) return false;
            if (shown.OrderBy(c => c).SequenceEqual(typed.OrderBy(c => c))) return false;
            for (int i = 0; i < shown.Length; i++)
            {
                at = typed.IndexOf(shown[i], Math.Max(i, at));
                if (at < 0) return false;
            }
            return true;
        }

        /// Links and tags that a program shows without their signs and their address.
        static readonly Regex markup = new Regex(@"\]\([^()\s]*\)|</?\w[^<>]*>");

        static List<string> Split(string text)
        {
            var found = new List<string>();
            var word = new StringBuilder();
            foreach (char c in text + " ")
                if (IsLetter(c)) word.Append(char.ToLowerInvariant(c));
                else if (word.Length > 0) { found.Add(word.ToString()); word.Clear(); }
            return found;
        }

        /// How many words are not quite as they were typed, when these are words of the text in their order; or -1. A program hides whole words, such
        /// as the address behind a link, and corrects some; typing that goes wrong cuts them.
        static int Changed(List<string> shown, List<string> typed)
        {
            const int never = 1 << 20;
            var fewest = new int[typed.Count + 1];      // when the words so far lie among so many of the first ones
            foreach (string word in shown)
            {
                var next = new int[typed.Count + 1];
                next[0] = never;
                for (int i = 1; i <= typed.Count; i++)
                {
                    int so = fewest[i - 1];
                    if (so < never) so = word == typed[i - 1] ? so : so + 1 < next[i - 1] && IsNear(word, typed[i - 1]) ? so + 1 : never;
                    next[i] = Math.Min(next[i - 1], so);
                }
                fewest = next;
            }
            return fewest[typed.Count] >= never ? -1 : fewest[typed.Count];
        }

        /// A letter or two are missing, or were put in, or two have changed places.
        static bool IsNear(string a, string b)
        {
            if (a.Length > b.Length) return IsNear(b, a);
            if (b.Length - a.Length > 2) return false;
            if (a.Length == b.Length) return a.OrderBy(c => c).SequenceEqual(b.OrderBy(c => c));
            int at = 0;
            foreach (char c in b) if (at < a.Length && a[at] == c) at++;
            return at == a.Length;
        }

        /// Letters are missing in the middle. A program corrects a word by a letter or two (“colour”), and makes something else of whole words. It
        /// never takes three in a row out of the middle of a word, and not one from every fourth word.
        static bool IsEaten(string shown, string typed, string text, string seen)
        {
            if (shown[shown.Length - 1] != typed[typed.Length - 1] || 2 * shown.Length < typed.Length || !typed.Any(char.IsLetter)) return false;
            if (!markup.IsMatch(seen) && new Flat(markup.Replace(text, "")).Loose.ToLowerInvariant() == shown) return false;
            List<string> whole = Split(text);
            int changed = Changed(Split(seen), whole);
            if (changed >= 0) return changed >= 3 && 4 * changed >= whole.Count;
            // Which word each letter belongs to.
            var word = new List<int>();
            int words = 0;
            bool within = false;
            foreach (char c in new Flat(text).Raw)
            {
                bool letter = IsLetter(c);
                if (letter && !within) words++;
                if (letter) word.Add(words);
                within = letter;
            }
            if (word.Count != typed.Length) return false;
            var missing = new bool[typed.Length];
            int at = typed.Length - 1;
            for (int i = shown.Length - 1; i >= 0; i--, at--)
            {
                while (at >= 0 && typed[at] != shown[i]) missing[at--] = true;
                if (at < 0) return false;
            }
            for (; at >= 0; at--) missing[at] = true;
            var size = word.GroupBy(w => w).ToDictionary(g => g.Key, g => g.Count());
            var lost = Enumerable.Range(0, typed.Length).Where(i => missing[i]).GroupBy(i => word[i]).ToDictionary(g => g.Key, g => g.Count());
            int partly = lost.Count(l => l.Value < size[l.Key]);
            if (partly >= 3 && 4 * partly >= words) return true;
            for (int i = 0; i < typed.Length; i++)
            {
                int start = i;
                while (i < typed.Length && missing[i]) i++;
                bool cuts = start > 0 && start < i && word[start - 1] == word[start] || i > start && i < typed.Length && word[i - 1] == word[i];
                if (i - start >= 3 && start > 0 && cuts) return true;
            }
            return false;
        }

        /// Around the first place where two texts differ.
        public static void Part(ref string shown, ref string typed)
        {
            int same = 0;
            while (same < shown.Length && same < typed.Length && shown[same] == typed[same]) same++;
            shown = Around(shown, same);
            typed = Around(typed, same);
        }

        static string Around(string text, int at)
        {
            int start = Math.Max(0, Math.Min(at, text.Length) - 20), end = Math.Min(text.Length, start + 60);
            if (start > 0 && char.IsLowSurrogate(text[start])) start--;
            if (end < text.Length && char.IsLowSurrogate(text[end])) end++;
            return Words.Flat((start > 0 ? "…" : "") + text.Substring(start, end - start) + (end < text.Length ? "…" : ""));
        }
    }
}
