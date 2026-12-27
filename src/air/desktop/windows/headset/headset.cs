// One button of a headset for LAL Air. Windows gives these buttons to a single program, the player in charge, and tells nobody else. So this one
// plays silence, is the player in charge as long as it runs, and hands every other button on to the player that it belongs to.
// A program of its own, beside the screen helper: it can end at any time, and the buttons are free again at once.
//
//     headset BUTTON FOLDER [PLAYER]    previous, next or pause; the silence is kept in FOLDER; for tests only PLAYER gets the other buttons
//
// It writes one JSON object per line: {"charge": true} when it gets the buttons or loses them, and {"press": "previous", "microphone": "…"} with the
// microphone of the headset that plays now, or "" when it has none. The line “rest” pauses the player that plays now, and “go on” lets it go on. It
// ends when its input ends. No microphone is opened in here.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using Windows.Media;
using Windows.Media.Control;
using Windows.Media.Core;
using Windows.Media.Playback;

[assembly: AssemblyTitle("LAL Air")]

namespace Air
{
    [ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")] class Devices { }

    [Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IDevices { void All(int flow, int state, out IDeviceList all); void Usual(int flow, int role, out IDevice one); }

    [Guid("0BD7A1BE-7A1A-44DB-8397-CC5392387B5E"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IDeviceList { void Count(out int many); void Item(int number, out IDevice one); }

    [Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IDevice { void Activate(); void Store(int access, out IStore store); void Name([MarshalAs(UnmanagedType.LPWStr)] out string name); }

    [Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IStore { void Count(out int many); void At(int number, out Key key); void Get(ref Key key, out Value value); }

    [StructLayout(LayoutKind.Sequential, Pack = 4)] struct Key { public Guid Kind; public int Number; }
    [StructLayout(LayoutKind.Sequential)] struct Value { public short Kind; public short A, B, C; public IntPtr At; public IntPtr More; }

    static class Headset
    {
        static readonly object writing = new object();
        static readonly string own = Path.GetFileName(Assembly.GetExecutingAssembly().Location);

        [DllImport("ole32.dll")] static extern int PropVariantClear(ref Value value);

        static void Say(object told)
        {
            lock (writing) { Console.WriteLine(new JavaScriptSerializer().Serialize(told)); Console.Out.Flush(); }
        }

        /// The device that a loudspeaker or a microphone is a part of. Those of the computer itself have none.
        static Guid Whole(IDevice part)
        {
            IStore store;
            Value value;
            var key = new Key { Kind = new Guid("8C7ED206-3F8A-4827-B3AB-AE9E1FAEFC6C"), Number = 2 };
            part.Store(0, out store);
            store.Get(ref key, out value);
            Guid whole = value.Kind == 72 ? (Guid)Marshal.PtrToStructure(value.At, typeof(Guid)) : Guid.Empty;
            PropVariantClear(ref value);
            return whole == new Guid("00000000-0000-0000-FFFF-FFFFFFFFFFFF") ? Guid.Empty : whole;
        }

        /// The microphone in the same device as the loudspeaker that is in use, as Windows names it.
        static string Microphone()
        {
            try
            {
                var devices = (IDevices)new Devices();
                IDevice plays, hears;
                IDeviceList all;
                int many;
                string name;
                devices.Usual(0, 0, out plays);
                Guid whole = Whole(plays);
                if (whole == Guid.Empty) return "";
                devices.All(1, 1, out all);
                all.Count(out many);
                for (int i = 0; i < many; i++)
                {
                    all.Item(i, out hears);
                    if (Whole(hears) != whole) continue;
                    hears.Name(out name);
                    return name;
                }
            }
            catch (COMException) { }                    // it is being unplugged at this moment
            return "";
        }

        static Uri Silence(string folder)
        {
            string path = Path.Combine(Path.GetFullPath(folder), "silence.wav");
            const int Rate = 8000, Many = Rate * 60;
            if (!File.Exists(path) || new FileInfo(path).Length != Many + 44)
                using (var to = new BinaryWriter(File.Create(path)))
                {
                    to.Write(Encoding.ASCII.GetBytes("RIFF")); to.Write(36 + Many); to.Write(Encoding.ASCII.GetBytes("WAVEfmt ")); to.Write(16);
                    to.Write((short)1); to.Write((short)1); to.Write(Rate); to.Write(Rate); to.Write((short)1); to.Write((short)8);
                    to.Write(Encoding.ASCII.GetBytes("data")); to.Write(Many); to.Write(Enumerable.Repeat((byte)128, Many).ToArray());
                }
            return new Uri(path);
        }

        static string Named(SystemMediaTransportControlsButton button)
        {
            switch (button)
            {
                case SystemMediaTransportControlsButton.Next: return "next";
                case SystemMediaTransportControlsButton.Previous: return "previous";
                case SystemMediaTransportControlsButton.Play:
                case SystemMediaTransportControlsButton.Pause: return "pause";              // it always plays, so a headset always sends “pause”
                default: return "";
            }
        }

        static bool Mine(GlobalSystemMediaTransportControlsSession one)
        {
            return one != null && string.Equals(one.SourceAppUserModelId, own, StringComparison.OrdinalIgnoreCase);
        }

        static bool Plays(GlobalSystemMediaTransportControlsSession one)
        {
            return one.GetPlaybackInfo().PlaybackStatus == GlobalSystemMediaTransportControlsSessionPlaybackStatus.Playing;
        }

        static void Main(string[] args)
        {
            if (args.Length < 2) return;                // it was only tried whether it starts
            Console.OutputEncoding = new UTF8Encoding(false);
            string button = args[0], only = args.Length > 2 ? args[2] : null, latest = null;
            var player = new MediaPlayer { IsLoopingEnabled = true, Source = MediaSource.CreateFromUri(Silence(args[1])) };
            player.CommandManager.IsEnabled = false;
            var mine = player.SystemMediaTransportControls;
            mine.IsEnabled = mine.IsPlayEnabled = mine.IsPauseEnabled = mine.IsNextEnabled = mine.IsPreviousEnabled = true;
            mine.DisplayUpdater.Type = MediaPlaybackType.Music;
            mine.DisplayUpdater.MusicProperties.Title = "LAL Air";
            mine.DisplayUpdater.Update();

            var asked = GlobalSystemMediaTransportControlsSessionManager.RequestAsync();
            while (asked.Status == Windows.Foundation.AsyncStatus.Started) Thread.Sleep(10);
            var all = asked.GetResults();
            Func<List<GlobalSystemMediaTransportControlsSession>> others =
                () => all.GetSessions().Where(one => !Mine(one) && (only == null || one.SourceAppUserModelId == only)).ToList();

            new Thread(delegate()
            {
                string wish, rests = null;
                do
                {
                    wish = Console.In.ReadLine();
                    try
                    {
                        if (wish == "rest" && rests == null)
                        {
                            var one = others().FirstOrDefault(o => o.SourceAppUserModelId == latest && Plays(o));
                            if (one == null) continue;
                            rests = one.SourceAppUserModelId;
                            one.TryPauseAsync();
                        }
                        else if (wish != "rest" && rests != null)
                        {
                            var one = others().FirstOrDefault(o => o.SourceAppUserModelId == rests);
                            rests = null;
                            if (one != null) one.TryPlayAsync();
                            if (wish == null) Thread.Sleep(300);
                        }
                    }
                    catch (Exception) { }               // that player is closing at this moment
                } while (wish != null);
                Environment.Exit(0);
            }) { IsBackground = true }.Start();

            mine.ButtonPressed += delegate(SystemMediaTransportControls _, SystemMediaTransportControlsButtonPressedEventArgs e)
            {
                string pressed = Named(e.Button);
                if (pressed == button) { Say(new { press = pressed, microphone = Microphone() }); return; }
                try
                {
                    var there = others();
                    var one = there.FirstOrDefault(o => o.SourceAppUserModelId == latest) ?? there.FirstOrDefault();
                    if (one == null || pressed == "") return;
                    if (pressed == "next") one.TrySkipNextAsync();
                    else if (pressed == "previous") one.TrySkipPreviousAsync();
                    else one.TryTogglePlayPauseAsync();
                }
                catch (Exception) { }                   // that player is closing at this moment
            };
            player.Play();
            mine.PlaybackStatus = MediaPlaybackStatus.Playing;

            bool? charge = null;
            var playing = new HashSet<string>();
            var again = DateTime.UtcNow.AddSeconds(1);
            while (true)
            {
                try
                {
                    foreach (var one in others())
                    {
                        string name = one.SourceAppUserModelId;
                        if (!Plays(one)) playing.Remove(name);
                        else if (playing.Add(name)) latest = name;      // the last one that began to play is meant
                    }
                    bool now = Mine(all.GetCurrentSession());
                    if (now != charge) { charge = now; Say(new { charge = now }); }
                    if (!now && DateTime.UtcNow > again)
                    {
                        // Whoever begins to play last is in charge, so it begins once more.
                        again = DateTime.UtcNow.AddSeconds(2);
                        player.Pause(); mine.PlaybackStatus = MediaPlaybackStatus.Paused; mine.IsEnabled = false;
                        Thread.Sleep(250);
                        mine.IsEnabled = true; mine.DisplayUpdater.Update(); player.Play(); mine.PlaybackStatus = MediaPlaybackStatus.Playing;
                    }
                }
                catch (Exception) { }                   // a player that closes at this moment
                Thread.Sleep(150);
            }
        }
    }
}
