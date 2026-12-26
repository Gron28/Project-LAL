// What the sign of LAL Air has to know of its voice to move with it. Its own voices tell their sound before it is heard. For a voice of the system the
// loudness of the loudspeaker has to do, a number that Windows has anyway. Nothing is recorded.
using System;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Threading;

namespace Air
{
    /// The piece of a sentence that is being heard.
    static class Spoken
    {
        static volatile Tuple<VoiceRows, long> last;

        /// It begins now. Called on the thread that reads the requests, which must not wait for the few milliseconds that this takes.
        public static void Is(Map q)
        {
            long began = Stopwatch.GetTimestamp();
            ThreadPool.QueueUserWorkItem(delegate
            {
                try
                {
                    byte[] sound = Convert.FromBase64String(q.Text("sound"));
                    var samples = new short[sound.Length / 2];
                    Buffer.BlockCopy(sound, 0, samples, 0, 2 * samples.Length);
                    last = Tuple.Create(VoiceRows.Of(samples, samples.Length, q.Int("rate")), began);
                }
                catch (Exception e) { Program.Log(e); }
            });
        }

        public static void Over() { last = null; }

        /// Its rows, and for how long it has been heard. Null when nothing is known of what is heard now.
        public static VoiceRows Now(out double seconds)
        {
            Tuple<VoiceRows, long> its = last;
            seconds = its == null ? 0 : (Stopwatch.GetTimestamp() - its.Item2) / (double)Stopwatch.Frequency;
            return its != null && seconds < its.Item1.Seconds ? its.Item1 : null;
        }
    }

    static class Meter
    {
        static IMeter meter;
        static double most;                     // the loudest of late: a quiet voice moves the wave as much as a loud one

        /// From 0 to 1, on the thread that also calls End.
        public static double Loud()
        {
            float peak;
            try
            {
                if (meter == null)
                {
                    IDevice speaker;
                    object found;
                    Guid what = typeof(IMeter).GUID;
                    var all = (IDevices)new Devices();
                    if (all.Usual(0, 0, out speaker) != 0 || speaker.Activate(ref what, 23, IntPtr.Zero, out found) != 0) return Unknown;
                    meter = (IMeter)found;
                    most = 0.05;
                }
                if (meter.Peak(out peak) != 0) { meter = null; return Unknown; }                // another loudspeaker is the usual one now
            }
            catch (COMException) { return Unknown; }
            most = Math.Max(peak, Math.Max(0.02, most * 0.995));
            return Math.Min(1, peak / most);
        }

        const double Unknown = 0.4;             // there is no such number: a wave that stays as high as this still says that it speaks

        /// The next time it asks anew which loudspeaker is the usual one.
        public static void End() { meter = null; }

        [ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")] class Devices { }

        [ComImport, Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface IDevices
        {
            [PreserveSig] int All(int way, int states, out IntPtr found);
            [PreserveSig] int Usual(int way, int role, out IDevice found);
        }

        [ComImport, Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface IDevice
        {
            [PreserveSig] int Activate(ref Guid what, int where, IntPtr more, [MarshalAs(UnmanagedType.IUnknown)] out object found);
        }

        [ComImport, Guid("C02216F6-8C67-4B5B-9D00-D008E73E0064"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface IMeter
        {
            [PreserveSig] int Peak(out float peak);
        }
    }
}
