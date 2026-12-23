// Hands-free listening: finds where each sentence begins and ends, so that nobody has to press anything while speaking.
using System;
using System.Collections.Generic;
using System.IO;

namespace LalSky
{
    /// Takes 16 kHz mono 16-bit sound as it arrives. Only what is said leaves this class; silence is dropped at once.
    public class Ear
    {
        const int Frame = 640;   // bytes: 20 ms
        const int Before = 20, Partly = 50, LongestPart = 600, Longest = 1500, Memory = 150;  // frames

        public Action<byte[], bool> Said = delegate { };  // the sound so far, and whether the sentence has ended
        public bool Speaking, Quick;                      // Quick: a short pause ends it, for "stop" and "pause"
        public double Level;                              // 0 to 1, for the picture
        public int Frames, Nothing;                       // frames heard, and how many of them held no sound at all

        readonly List<byte> rest = new List<byte>(); readonly List<byte[]> sound = new List<byte[]>();
        readonly Queue<double> recent = new Queue<double>(); double a, b; int loud, voiced, quiet;

        public void Feed(byte[] chunk)
        {
            rest.AddRange(chunk); int at = 0;
            for (; rest.Count - at >= Frame; at += Frame) Step(rest.GetRange(at, Frame).ToArray());
            rest.RemoveRange(0, at);
        }

        void Step(byte[] frame)
        {
            double sum = 0;
            for (int i = 0; i < Frame; i += 2) { double v = BitConverter.ToInt16(frame, i) / 32768.0; sum += v * v; }
            double now = Math.Sqrt(sum / (Frame / 2)), smooth = (now + a + b) / 3; b = a; a = now;
            Frames++; if (now == 0) Nothing++;
            Level = Math.Min(1, Math.Sqrt(smooth) * 2.2);
            // Speech has gaps and a fan has none, so the quietest moment of the last three seconds is the noise of the room.
            recent.Enqueue(smooth); if (recent.Count > Memory) recent.Dequeue();
            double floor = 0; if (recent.Count >= 50) { floor = 1; foreach (double v in recent) floor = Math.Min(floor, v); }
            floor = Math.Min(floor, 0.06);
            double begin = Math.Max(0.005, floor * 2.2 + 0.002), silent = Math.Max(0.003, floor * 1.5 + 0.001);

            sound.Add(frame);
            if (!Speaking)
            {
                if (sound.Count > Before) sound.RemoveAt(0);
                loud = smooth > begin ? loud + 1 : 0;
                if (loud >= 5) { Speaking = true; voiced = loud; quiet = 0; }
                return;
            }
            if (smooth > silent) { voiced++; quiet = 0; } else quiet++;
            if (quiet >= (Quick ? 28 : 45) || sound.Count >= Longest) End();
            else if (sound.Count % Partly == 0 && sound.Count <= LongestPart && voiced >= 10) Said(Joined(), false);
        }

        byte[] Joined() { var all = new MemoryStream(); foreach (byte[] f in sound) all.Write(f, 0, f.Length); return all.ToArray(); }

        /// Ends the sentence now; also when listening is switched off in the middle of one.
        public void End()
        {
            bool real = Speaking && voiced >= 8; byte[] all = real ? Joined() : null;
            Speaking = false; loud = voiced = quiet = 0; sound.Clear();
            if (real) Said(all, true);
        }
    }
}
