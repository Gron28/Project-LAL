// The part of Sky that runs on a Windows computer: it shows the screen, presses and types what Sky asks for, and shares one folder.
// Thinking happens on the Linux computer at the other end of an SSH connection. Written for C# 5, which every Windows has.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Text;
using System.Threading;

namespace LalSky
{
    public class Map : Dictionary<string, object>
    {
        public Map With(string key, object value) { this[key] = value; return this; }
        public string Text(string key) { object v; return TryGetValue(key, out v) && v != null ? Convert.ToString(v, CultureInfo.InvariantCulture) : ""; }
        public int Int(string key) { return (int)Math.Round(Number(key)); }
        public double Number(string key) { object v; return TryGetValue(key, out v) && v != null ? Convert.ToDouble(v, CultureInfo.InvariantCulture) : 0; }
    }

    public static class Json
    {
        public static string Write(object value) { var s = new StringBuilder(); Write(value, s); return s.ToString(); }

        static void Write(object value, StringBuilder s)
        {
            if (value == null) s.Append("null");
            else if (value is bool) s.Append((bool)value ? "true" : "false");
            else if (value is string) Quote((string)value, s);
            else if (value is IDictionary)
            {
                s.Append('{'); bool first = true;
                foreach (DictionaryEntry e in (IDictionary)value)
                {
                    if (!first) s.Append(','); first = false;
                    Quote((string)e.Key, s); s.Append(':'); Write(e.Value, s);
                }
                s.Append('}');
            }
            else if (value is IEnumerable)
            {
                s.Append('['); bool first = true;
                foreach (object item in (IEnumerable)value) { if (!first) s.Append(','); first = false; Write(item, s); }
                s.Append(']');
            }
            else s.Append(Convert.ToString(value, CultureInfo.InvariantCulture));
        }

        static void Quote(string text, StringBuilder s)
        {
            s.Append('"');
            foreach (char c in text)
            {
                if (c == '"' || c == '\\') s.Append('\\').Append(c);
                else if (c < ' ' || c > '~') s.Append("\\u").Append(((int)c).ToString("x4"));
                else s.Append(c);
            }
            s.Append('"');
        }

        public static object Read(string text) { int at = 0; return Value(text, ref at); }

        static void Blank(string t, ref int at) { while (at < t.Length && char.IsWhiteSpace(t[at])) at++; }

        static object Value(string t, ref int at)
        {
            Blank(t, ref at);
            char c = t[at];
            if (c == '{')
            {
                var map = new Map(); at++; Blank(t, ref at);
                if (t[at] == '}') { at++; return map; }
                while (true)
                {
                    Blank(t, ref at); string key = Str(t, ref at); Blank(t, ref at); at++;
                    map[key] = Value(t, ref at); Blank(t, ref at);
                    if (t[at++] == '}') return map;
                }
            }
            if (c == '[')
            {
                var list = new List<object>(); at++; Blank(t, ref at);
                if (t[at] == ']') { at++; return list; }
                while (true) { list.Add(Value(t, ref at)); Blank(t, ref at); if (t[at++] == ']') return list; }
            }
            if (c == '"') return Str(t, ref at);
            if (string.CompareOrdinal(t, at, "true", 0, 4) == 0) { at += 4; return true; }
            if (string.CompareOrdinal(t, at, "false", 0, 5) == 0) { at += 5; return false; }
            if (string.CompareOrdinal(t, at, "null", 0, 4) == 0) { at += 4; return null; }
            int start = at;
            while (at < t.Length && "+-0123456789.eE".IndexOf(t[at]) >= 0) at++;
            return double.Parse(t.Substring(start, at - start), CultureInfo.InvariantCulture);
        }

        static string Str(string t, ref int at)
        {
            var s = new StringBuilder(); at++;
            while (t[at] != '"')
            {
                char c = t[at++];
                if (c != '\\') { s.Append(c); continue; }
                c = t[at++];
                if (c == 'u') { s.Append((char)Convert.ToInt32(t.Substring(at, 4), 16)); at += 4; }
                else s.Append(c == 'n' ? '\n' : c == 't' ? '\t' : c == 'r' ? '\r' : c == 'b' ? '\b' : c == 'f' ? '\f' : c);
            }
            at++;
            return s.ToString();
        }
    }

    /// What the connection needs from a computer; the real one is in desk.cs, tests supply their own.
    public interface IDesk
    {
        Map Do(string op, Map request);
        void ShowOwnWindow(bool front);
        void Mood(string mood);        // "working", "paused" or "rest", shown by Sky's pointer
        Action Hold { set; }           // waits while paused and throws when cancelled
    }

    /// The one shared folder. Nothing outside it can be named.
    public class Shared
    {
        public readonly string Root;
        const long Largest = 40000000;

        public Shared(string root) { Root = Path.GetFullPath(root).TrimEnd('\\', '/'); Directory.CreateDirectory(Root); }

        public string Inside(string name)
        {
            if (name.Length == 0 || name.IndexOf(':') >= 0 || Path.IsPathRooted(name)) throw new ArgumentException("Not a name in the shared folder");
            string full = Path.GetFullPath(Path.Combine(Root, name.Replace('/', Path.DirectorySeparatorChar)));
            if (!full.StartsWith(Root + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase)) throw new ArgumentException("Outside the shared folder");
            // A link inside the folder could lead anywhere.
            for (string part = full; part.Length > Root.Length; part = Path.GetDirectoryName(part))
                if ((File.Exists(part) || Directory.Exists(part)) && (File.GetAttributes(part) & FileAttributes.ReparsePoint) != 0)
                    throw new ArgumentException("Links are not followed");
            return full;
        }

        static object State(string path)
        {
            var info = new FileInfo(path);
            return new List<object> { info.Length, info.LastWriteTimeUtc.Ticks.ToString() };
        }

        void Walk(string folder, Map found)
        {
            foreach (string path in Directory.GetFiles(folder))
            {
                string name = Path.GetFileName(path);
                if (found.Count >= 500 || name.StartsWith(".") || name.StartsWith("~$")) continue;
                if ((File.GetAttributes(path) & (FileAttributes.ReparsePoint | FileAttributes.Hidden)) != 0) continue;
                found[path.Substring(Root.Length + 1).Replace('\\', '/')] = State(path);
            }
            foreach (string path in Directory.GetDirectories(folder))
                if (!Path.GetFileName(path).StartsWith(".") && (File.GetAttributes(path) & FileAttributes.ReparsePoint) == 0) Walk(path, found);
        }

        public Map Do(string op, Map request)
        {
            if (op == "list") { var found = new Map(); Walk(Root, found); return new Map().With("files", found); }
            string path = Inside(request.Text("path"));
            if (op == "get")
            {
                // Office keeps its files open, so reading must allow that.
                using (var file = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
                {
                    if (file.Length > Largest) throw new ArgumentException("The file is too large to share");
                    var data = new byte[file.Length]; int have = 0, got;
                    while (have < data.Length && (got = file.Read(data, have, data.Length - have)) > 0) have += got;
                    return new Map().With("data", Convert.ToBase64String(data, 0, have));
                }
            }
            Directory.CreateDirectory(Path.GetDirectoryName(path));
            File.WriteAllBytes(path, Convert.FromBase64String(request.Text("data")));
            return new Map().With("state", State(path));
        }
    }

    public class Client
    {
        readonly IDesk desk; readonly Shared shared; readonly Stream to; readonly TextReader from;
        readonly object gate = new object(); readonly Queue<Map> todo = new Queue<Map>();
        volatile bool cancelled;
        static readonly string[] Acts = { "click", "drag", "scroll", "type", "keys", "open", "focus", "put" };
        public readonly AutoResetEvent Finished = new AutoResetEvent(false), Heard = new AutoResetEvent(false);
        public readonly ManualResetEvent Ready = new ManualResetEvent(false);
        public volatile bool Closed, Working, Paused;
        public string Outcome = "", Words = "", Problem = "";
        public Action<Map> Seen;  // the panel; it then also asks the questions
        // Replaced by tests.
        public Func<string, string> Ask = delegate(string question) { Console.Write(question); return Console.ReadLine() ?? ""; };

        public Client(IDesk desk, Shared shared, Stream to, Stream from)
        {
            this.desk = desk; this.shared = shared; this.to = to; desk.Hold = Hold;
            this.from = new StreamReader(from, new UTF8Encoding(false), false, 1 << 16);
        }

        public void Send(Map message)
        {
            byte[] line = Encoding.ASCII.GetBytes(Json.Write(message) + "\n");
            lock (gate) { try { to.Write(line, 0, line.Length); to.Flush(); } catch (IOException) { Closed = true; } }
        }

        public void Task(string text) { cancelled = Paused = false; Working = true; Outcome = ""; Finished.Reset(); Send(new Map().With("cmd", "task").With("text", text)); }
        public void Reply(object value) { Send(new Map().With("cmd", "reply").With("value", value)); }

        /// Both take effect here at once, even between two letters; the other side is told so that it waits or ends too.
        public void Stop()
        {
            if (!Working) return;
            cancelled = true; Paused = false; Console.WriteLine("Stopping."); Send(new Map().With("cmd", "stop"));
        }

        public void Pause(bool on)
        {
            if (!Working || cancelled) return;
            Paused = on; Send(new Map().With("cmd", "pause").With("value", on)); desk.Mood(on ? "paused" : "working");
        }

        void Hold()
        {
            while (Paused && !cancelled && !Closed) Thread.Sleep(30);
            if (cancelled || Closed) throw new OperationCanceledException("cancelled by its owner");
        }

        /// Reads until the other side closes. Questions are asked on their own thread, so Stop always gets through.
        public void Listen()
        {
            // Work waits while paused, so it has its own thread; messages keep arriving.
            var worker = new Thread(Work); worker.IsBackground = true; worker.Start();
            string line;
            while ((line = from.ReadLine()) != null)
            {
                if (!line.StartsWith("{")) { if (line.Trim().Length > 0) Console.WriteLine(line); continue; }
                Map message;
                try { message = (Map)Json.Read(line); } catch (Exception) { continue; }
                if (message.Text("type") != "do") Show(message);
                else lock (todo) { todo.Enqueue(message); Monitor.Pulse(todo); }
            }
            Closed = true; Working = false; Ready.Set(); Finished.Set(); Heard.Set(); desk.Mood("rest");
            lock (todo) Monitor.Pulse(todo);
            if (Seen != null) Seen(new Map().With("type", "closed"));
        }

        void Work()
        {
            while (true)
            {
                Map request;
                lock (todo) { while (todo.Count == 0 && !Closed) Monitor.Wait(todo); if (Closed) return; request = todo.Dequeue(); }
                Answer(request);
            }
        }

        void Answer(Map request)
        {
            Map reply; string op = request.Text("op");
            try
            {
                if (Array.IndexOf(Acts, op) >= 0) Hold();
                reply = op == "list" || op == "get" || op == "put" ? shared.Do(op, request) : desk.Do(op, request); reply["ok"] = true;
            }
            catch (Exception error) { reply = new Map().With("ok", false).With("error", error.GetType().Name + ": " + error.Message); }
            Send(reply.With("cmd", "did").With("n", request.Int("n")));
        }

        static string Cut(string text, int most) { return text.Length > most ? text.Substring(0, most) + "..." : text; }

        void Show(Map e)
        {
            string kind = e.Text("type");
            if (kind == "finished") { Working = Paused = false; desk.Mood("rest"); }
            if (Seen != null) Seen(e);
            if (kind == "ready") Ready.Set();
            else if (kind == "action") Console.WriteLine("[" + e.Text("step") + "] " + e.Text("action").Replace('_', ' ') + "\n    " + Cut(e.Text("thought"), 200));
            else if (kind == "result" || kind == "status") Console.WriteLine("    " + Cut(e.Text("text"), 300).Replace("\n", "\n    "));
            else if (kind == "review") Console.WriteLine("    Check: not complete yet. " + Cut(e.Text("text"), 300));
            else if ((kind == "approval" || kind == "question") && Seen == null)
            {
                bool allow = kind == "approval";
                var asking = new Thread(delegate()
                {
                    desk.ShowOwnWindow(true);
                    string answer = Ask(allow ? "\nAllow this once? " + e.Text("text") + " [y/N] " : "\n" + e.Text("text") + "\n> ").Trim();
                    desk.ShowOwnWindow(false);
                    object value = answer;
                    if (allow) value = Array.IndexOf(new[] { "y", "yes", "s", "si", "s\u00ed" }, answer.ToLowerInvariant()) >= 0;
                    Reply(value);
                });
                asking.IsBackground = true; asking.Start();
            }
            else if (kind == "heard") { Words = e.Text("text"); Problem = e.Text("problem"); Heard.Set(); }
            else if (kind == "finished")
            {
                Outcome = e.Text("outcome");
                Console.WriteLine("\n" + Outcome.ToUpperInvariant() + " in " + e.Text("seconds") + " s, " + e.Text("steps") + " steps\n" + e.Text("answer"));
                Finished.Set();
            }
            else if (kind == "fatal") Console.WriteLine(e.Text("text"));
        }
    }
}
