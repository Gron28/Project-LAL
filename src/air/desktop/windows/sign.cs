// What LAL Air looks like: its sign, the logo of LAL without the horizontal line as five points on springs, and the drop below it; the glass of the
// bar with a light in its edge; Drip, the drop when it is out as the pointer; and VoiceRows, what the drop has to know of a sound before it is heard.
// Only forms, colours and plain pixels: no window, no timer, no graphics card. When a picture is due is the business of whoever shows it:
//
//   if (sign.Step(pose, seconds since the last picture)) draw it again; timer.Interval = sign.Fast ? 15 : 30;
//
// False: nothing moves. The timer may stop then, unless Pose.Hear can still change: as soon as its owner is heard it has to run again.
using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;

namespace Air
{
    /// Everything that can be tuned, with the values of the page; what the owner chooses is in Taste. 1 unit is half the width of the logo; a spring
    /// has beats a second and damping (Z).
    static class Tuned
    {
        public const double
            // the logo
            // half the line, more of it when soft, more as a tick or "!"; metal that gathers in the valleys
            Half = .125, HalfSoft = .035, HalfStrong = .02, Pool = .16, Bevel = 2.1,
            // how far the main colour runs into the touch while it is with its owner, and while it is on it
            LeafYou = .4, LeafOn = .75,
            Hz = 2.9, Z = .52, StopHz = 5.5, ThinkHz = 3.4, SpeakHz = 3.2, SpeakZ = .72, StepHz = 2.4, DropSlower = .85,
            NodHz = 2.6, NodZ = .34, NodAsk = 22, NodDone = -20, ShakeHz = 5, ShakeZ = .2, Shakes = 48,
            Fade = .17, FadeStop = .28,                                                    // colour, in a sixtieth of a second
            // thinking: seconds for a turn, how far the peak goes, its width, the line, its height; quieter after so long
            Turn = 2.4, Wander = .62, Hill = .34, Flat = .26, Peak = .7, Calms = 5, Calm = .6,
            DoneTime = 1.25, DoneLight = 1.5,                                              // seconds of the tick, and until its light is gone
            // hearing: one breath as the call begins, how slowly a level falls, how much larger
            Breath = .3, BreathTime = 1.9, Falls = .93, Swell = .17, SwellLine = .3, SwellDrop = .4,

            // the drop that speaks. Seconds ahead at which it asks for the voice; how fast it follows a word and a sentence, up and down
            Early = .05, EarlyHigh = .03, Gathers = .17, WordUp = 5, WordDown = 1.6, SentenceUp = .9, SentenceDown = .35,
            SizeWord = .16, SizeNow = .06, SizeGather = .07, SizeSit = .04,                // its size
            FlatLow = .17, FlatWord = .07, TallGather = .36, TallSit = .09, Leans = .9,    // two bulges: how it stretches, and leans with the pitch
            Sways = .12, UpSentence = .2, UpPitch = .7, DownSit = .13, DownGather = .2,    // where it is
            // what a syllable does to it
            KickTwo = 4, KickThree = 2.6, KickThreeMiddle = 4.6, KickFour = .5, KickFourHigh = 3, KickAside = .8, KickUp = .9,
            SyllableRise = .1, SyllableFrom = .22, SyllableRest = 6,                       // what a syllable is; sixtieths until the next one
            // the stressed ones that throw a droplet
            BitFrom = .6, BitOver = .12, BitSpeed = 5.6, BitSpeedLoud = 2.6, BitR = .1, BitMoreR = .05, BitTwo = .62, BitRest = 16, BitMoreRest = 18,
            BitPull = 44, BitSlows = 1.2, BitWeight = 2.5, BitHome = .58, BitSoon = .2, BitLast = 1.4, BitKick = 7, // and how it comes back
            // two slow lobes that wander inside
            Lobe = .2, LobeWord = .42, LobeR = .74, Lobe2 = .18, Lobe2Word = .5, Lobe2R = .66, Melts = .5, BitMelts = .34,
            Band = .62, LightWide = .3, LightHigh = .2, LightX = -.27, LightY = .36, Lit = .75, Under = .26, UnderHalf = .1, // its light and shade

            // the glass
            // half its edge, more in the light, the part that is still open, the glass
            Edge = .6, EdgeMore = .9, EdgeOut = 1.1, EdgeOpen = .22, Clear = .95, Shadow = .11,
            // the same for the bar, which is small and lies over anything: a firmer edge, more light in it, and how much of the olive it has
            BarEdge = .85, BarMore = 1, BarOpen = .42, BarLight = .95, BarOlive = .06, BarShadow = .2,

            // the pointer
            HangX = .38, HangY = 1, HangHz = 3.5, HangZ = .3, HangYHz = 4, HangYZ = .34, SagHz = 4.2, SagZ = .3, DipHz = 3.6, DipZ = .26, Dips = 5,
            Belly = .46, Neck = .035, NeckLong = 1.55, Longest = 1.75, DripRim = 1.1, DripShade = .26, DripFlow = .05;

        public static readonly double[]
            Logo = { -1, .48, -.56, -.04, 0, 1.12, .56, -.04, 1, .48 },
            Tick = { -.76, .42, -.32, -.04, .02, .32, .38, .71, .76, 1.08 },
            // the drop: x, y, radius, and from there the end of its tail: x, y, radius
            Hangs = { .02, -.07, .145, -.05, -.37, .012 },
            Talks = { 0, .37, .66, 0, 0, 0 }, Asks = { 0, -.25, .16, 0, .36, .02 }, Dot = { 0, -.16, .175, 0, 0, 0 },
            // springs of the drop: size; two, three, four bulges, each also turned; aside; up
            Swings = { 3.4, .6, 3.1, .24, 3.1, .3, 5.7, .15, 5.7, .15, 8.8, .13, 8.8, .13, 2, .4, 2.3, .42 },
            Most = { .34, .34, .13, .13, .03, .03 },                                       // no bulge is ever larger
            // metal: at this brightness it is deep, olive, gold, pale, white
            Bright = { .06, .3, .56, .86, 1.16 };

        public static readonly string[]
            Modes = { "still", "listening", "thinking", "working", "speaking", "ask", "done", "stopped", "failed" },
            Tones = { "you", "on", "ask", "done", "rest", "fail" };
        public static readonly int[] ToneOf = { 0, 0, 1, 1, 1, 2, 3, 4, 5 };               // for each mode
        // for each tone that is a signal: white, pale, gold, olive, deep, back, and the deep one of metal. The first two are made from the colours of
        // the owner
        static readonly int[][] signals =
        {
            null, null, new[] { 0xffffff, 0xffe0b4, 0xf4a748, 0xe07d1c, 0xa14e0c, 0xffd9a6, 0x8f420a },
                new[] { 0xffffff, 0xe2f3c8, 0xa4d572, 0x58a54c, 0x277434, 0xc9e9ad, 0x1c6129 },
            new[] { 0xfcfcf9, 0xe9e9df, 0xcfd0c1, 0xafb2a1, 0x8b907d, 0xe6e6da, 0x7d8172 },
                new[] { 0xffffff, 0xffdcd5, 0xee8577, 0xcc4a3d, 0x8c271f, 0xffc9bf, 0x7a1f18 }
        };
        static readonly int[] blue = { 0xffffff, 0xd8e7ff, 0x6ea8f7, 0x3f80e2, 0x1f4fa2, 0xcfe2ff, 0x173c7d };

        /// The seven colours of a tone, from the two of the owner: a their main one, b the touch.
        /// `rich`: for the bar, where the sign is small. There they are stronger, and the shade of the main colour goes to the touch.
        public static int[] Colours(int tone, Color a, Color b, bool rich = false)
        {
            if (tone > 1) return tone == 2 && Taste.Blue ? blue : signals[tone];
            if (rich)
            {
                a = Taste.Strong(a);
                b = Taste.Strong(b);
                Color shade = Tone.Mix(Taste.Times(a, .87), b, tone == 0 ? .28 : .75);
                return new[] { 0xffffff, Whole(a, 1, 255, .4), Whole(a), Whole(shade), Whole(tone == 0 ? Taste.Times(shade, .74) : b, .8),
                    Whole(tone == 0 ? a : b, 1, 255, .5), Whole(tone == 0 ? shade : b, .52) };
            }
            return tone == 0 ? new[] { 0xffffff, Whole(a, 1, 255, .62), Whole(a), Whole(a, .86), Whole(a, .63), Whole(a, 1, 255, .58), Whole(a, .5) }
                : new[] { 0xffffff, Whole(a, 1, 255, .6), Whole(a, .97), Whole(Part(a, b, 0), Part(a, b, 1), Part(a, b, 2)), Whole(b, .84),
                    Whole(b, 1, 255, .55), Whole(b, .68) };
        }

        static double Part(Color a, Color b, int which) { return Sign.Mix(which == 0 ? a.R : which == 1 ? a.G : a.B,
            Math.Min(255, 1.12 * (which == 0 ? b.R : which == 1 ? b.G : b.B)), .52); }
        static int Whole(Color c, double times = 1, double to = 0, double k = 0) {
            return Whole(Sign.Mix(c.R * times, to, k), Sign.Mix(c.G * times, to, k), Sign.Mix(c.B * times, to, k)); }
        static int Whole(double r, double g, double b) { return (int)Sign.Cl(r + .5, 0, 255) << 16 | (int)Sign.Cl(g + .5, 0,
            255) << 8 | (int)Sign.Cl(b + .5, 0, 255); }
    }

    /// What has to be known for one picture.
    class Pose
    {
        public string Mode = "still";                                                      // or another one of Tuned.Modes
        // seconds since this began; how much of the work is done, 0 to 1
        public double Since, Steps;
        public int Missed;                                                                 // so many times it has not understood
        public bool Out, Less;                                                             // the drop is out at work; the owner wants nothing to move
        // the sound that is playing while it speaks, and how many seconds of it have been heard
        public VoiceRows Voice = null;
        public double Heard = 0;
        // how loud it is so many seconds from now, 0 to 1: the voice of the owner while it listens; its own where there is no Voice
        public Func<double, double> Hear = ahead => 0;
        public double Pitch = .5;
    }

    /// What the drop has to know of a sound that is about to play: sixty times a second how loud it is, how low, middle and high, and its pitch. Made
    /// with filters of one pole in a few milliseconds for each sentence; nothing listens while it plays.
    sealed class VoiceRows
    {
        public const int Loud = 0, Low = 1, Middle = 2, High = 3, Pitch = 4;
        const double Rate = 60;
        readonly float[][] rows = new float[5][];

        /// The row so many seconds after the sound began, 0 to 1; outside of it nothing.
        public double At(int row, double seconds)
        {
            float[] r = rows[row];
            double at = seconds * Rate;
            int i = (int)at;
            return at < 0 || i >= r.Length ? 0 : r[i] + (r[Math.Min(r.Length - 1, i + 1)] - r[i]) * (at - i);
        }

        public double Seconds { get { return rows[Loud].Length / Rate; } }

        /// Rows that were made before.
        public static VoiceRows Made(params float[][] rows) { var made = new VoiceRows(); rows.CopyTo(made.rows, 0); return made; }

        /// One channel. fast: it is played so many times faster than it was recorded.
        public static VoiceRows Of(short[] sound, int samples, int rate, double fast = 1)
        {
            var made = new VoiceRows();
            double hop = rate * fast / Rate, low = Pole(420, rate), high = Pole(1900, rate), slow = Pole(22, rate), hum = Pole(160, rate),
                rumble = Pole(50, rate),
                a = 0, b = 0, h1 = 0, h2 = 0, h3 = 0, floor = 0, before = 0, last = 0, period = 0, heard = 0;
            int n = (int)(samples / hop), next = 0;
            var e = new double[4];
            var tones = new double[n];                                                     // in octaves; 0: no tone
            for (int k = 0; k < 5; k++) made.rows[k] = new float[n];
            for (int i = 0; i < samples && next < n; i++)
            {
                double x = sound[i] / 32768.0;
                a += low * (x - a);
                b += high * (x - b);
                e[0] += slow * (x * x - e[0]); e[1] += slow * (a * a - e[1]); e[2] += slow * ((b - a) * (b - a) - e[2]);
                e[3] += slow * ((x - b) * (x - b) - e[3]);
                // almost only the tone of the voice is left: its period is from one way up through zero to the next
                h1 += hum * (x - h1); h2 += hum * (h1 - h2); h3 += hum * (h2 - h3);
                floor += rumble * (h3 - floor);
                double now = h3 - floor;
                if (before < 0 && now >= 0)
                {
                    double at = i - now / (now - before), length = at - last;
                    heard = length > rate / 420.0 && length < rate / 75.0 && Math.Abs(length - period) < .12 * length ? Math.Log(rate / length, 2)
                        : 0;
                    period = length;
                    last = at;
                }
                before = now;
                if (i != (int)(next * hop)) continue;
                for (int k = 0; k < 4; k++) made.rows[k][next] = (float)(20 * Math.Log10(Math.Sqrt(e[k]) + 1e-7));
                tones[next++] = i - last < rate / 70.0 ? heard : 0;
            }
            for (int k = 0; k < 4; k++)                                                    // each against its own loudest moments
            {
                float[] row = made.rows[k], sorted = (float[])row.Clone();
                Array.Sort(sorted);
                double top = Between(sorted, .97);
                for (int i = 0; i < n; i++) row[i] = (float)Math.Pow(Sign.Cl((row[i] - top + 26) / 26), 1.5);
            }
            double[] all = Array.FindAll(tones, t => t > 0);
            Array.Sort(all);
            double middle = all.Length > 0 ? all[all.Length / 2] : 0;
            float[] pitch = made.rows[Pitch];
            // half an octave up and down; between two tones it goes from one to the other
            for (int i = 0, from = -1; i <= n; i++)
            {
                if (i < n && (tones[i] <= 0 || made.rows[0][i] < .05)) continue;
                double to = i < n ? Sign.Cl(tones[i] - middle + .5) : from < 0 ? .5 : pitch[from], begin = from < 0 ? to : pitch[from];
                for (int k = from + 1; k <= Math.Min(i, n - 1); k++) pitch[k] = (float)Sign.Mix(begin, to, (k - from) / (double)(i - from));
                from = i;
            }
            for (int round = 0; round < 3; round++) for (int i = 1; i < n - 1; i++) pitch[i] = (pitch[i - 1] + 2 * pitch[i] + pitch[i + 1]) / 4;
            return made;
        }

        static double Pole(double hz, double rate) { return 1 - Math.Exp(-2 * Math.PI * hz / rate); }
        static double Between(float[] sorted, double part)
        {
            if (sorted.Length == 0) return 0;
            double at = (sorted.Length - 1) * part;
            return Sign.Mix(sorted[(int)at], sorted[Math.Min(sorted.Length - 1, (int)at + 1)], at - (int)at);
        }
    }

    class Sign : IDisposable
    {
        enum Mode { Still, Listening, Thinking, Working, Speaking, Ask, Done, Stopped, Failed }

        // 0-9 the line; 10, 11 the drop, 12 its radius, 13-15 the end of its tail; 16 half the line; 17 the light that runs in the edge; 18 how far
        // the edge is closed; 19 how strong it is; 20 whether it is there; 21 how much it speaks
        const int Parts = 22, Bits = 4;
        const double Tact = 1 / 60.0, Around = Math.PI * 2;
        readonly double[] p = new double[Parts * 2], t = new double[Parts], nod = new double[2], shake = new double[2], lifted = new double[2],
            swing = new double[18], wishes = new double[9], env = { 0, 0, .5, .5 }, bits = new double[Bits * 8], q = new double[10];
        readonly Wire wire = new Wire();
        readonly Drop drop = new Drop();
        readonly Hue hue;
        readonly Pixels pixels = new Pixels(), glass = new Pixels();
        string name;
        Mode mode;
        int syllables, rest, missed;
        double held, since, calm = 1, flow, was, dry, due;
        bool less, moving;

        /// How much of the touch it carries while it is with its owner, and while it is on it: 0 none, 1 as much as there is, more: from further up.
        /// LAL has 1.25 for both.
        public Sign(double you = Tuned.LeafYou, double on = Tuned.LeafOn) { hue = new Hue(0, you, on); }

        public void Dispose() { pixels.Dispose(); glass.Dispose(); }

        /// The stronger colours of the bar.
        public bool Rich { set { hue.Rich = value; } }

        /// The next picture of the glass will be another one, too.
        public bool Edges { get; private set; }
        /// Sixty pictures a second are worth it now; otherwise thirty are enough.
        public bool Fast { get { return !less && (mode == Mode.Speaking || p[42] > .02); } }

        internal static double Cl(double x, double a = 0, double b = 1) { return x < a ? a : x > b ? b : x; }
        internal static double Mix(double a, double b, double k) { return a + (b - a) * k; }
        internal static double Ease(double k) { k = Cl(k); return k * k * (3 - 2 * k); }

        /// One number on a spring: where it is, and how fast. Says how much it still moves.
        internal static double Pull(double[] s, int i, double to, double hz, double z, double time)
        {
            double w = hz * Around, y = s[i], v = s[i + 1], dt = time / 4;
            for (int k = 0; k < 4; k++) { v += (w * w * (to - y) - 2 * z * w * v) * dt; y += v * dt; }
            s[i] = y;
            s[i + 1] = v;
            return Math.Abs(v) * .05 + Math.Abs(to - y);
        }

        // ---- where every part wants to be

        void Ball(double x, double y, double r) { t[10] = x; t[11] = y; t[12] = r; t[13] = t[14] = t[15] = 0; }

        void Wish(Pose s)
        {
            Array.Copy(Tuned.Logo, t, 10);
            Array.Copy(Tuned.Hangs, 0, t, 10, 6);
            t[16] = Tuned.Half + Tuned.HalfSoft * Taste.Soft; t[17] = 0; t[18] = 1; t[19] = 0; t[20] = 1; t[21] = 0;
            switch (mode)
            {
                // the peak wanders along the line and back, and the light in the edge runs with it
                case Mode.Thinking:
                    double c = less ? 0 : Tuned.Wander * Math.Sin(Around * since / Tuned.Turn);
                    t[2] = c - Tuned.Hill; t[4] = c; t[6] = c + Tuned.Hill;
                    t[1] = t[3] = t[7] = t[9] = Tuned.Flat;
                    t[5] = Tuned.Flat + Tuned.Peak * calm;
                    Ball(c, .3, 0);
                    t[17] = less ? 0 : 1;
                    break;
                // the line flows into the drop, and the colour goes out of the edge
                case Mode.Speaking:
                    for (int i = 0; i < 10; i++) t[i] = i % 2 == 1 ? .37 + (t[i] - .37) * .12 : t[i] * .2;
                    Array.Copy(Tuned.Talks, 0, t, 10, 6);
                    t[16] = t[20] = 0;
                    t[21] = 1;
                    break;
                case Mode.Working: t[18] = s.Steps; break;
                case Mode.Ask: Array.Copy(Tuned.Asks, 0, t, 10, 6); t[19] = 1; break;
                case Mode.Done: if (since < Tuned.DoneTime) { Array.Copy(Tuned.Tick, t, 10); Ball(-.32, 0, 0); t[16] += Tuned.HalfStrong; t[19] = 1;
                    } break;
                case Mode.Stopped: for (int i = 0; i < 5; i++) { t[i * 2] *= .55; t[i * 2 + 1] = .36; } Ball(0, .36, 0); t[19] = -.4; break;
                case Mode.Failed: for (int i = 0; i < 5; i++) { t[i * 2] = 0; t[i * 2 + 1] = 1.1 - .17 * i; } Array.Copy(Tuned.Dot, 0, t, 10, 6);
                t[16] += Tuned.HalfStrong; t[19] = 1; break;
            }
            if (s.Out) t[12] = 0;
        }

        // ---- time

        /// Once for each picture; dt: seconds since the last one. It moves in sixtieths, however exact the timer is. True: the next picture will be
        /// another one.
        public bool Step(Pose s, double dt)
        {
            due = Math.Min(4, due + Math.Max(0, dt) * 60);
            int n = Math.Max(name == null ? 1 : 0, (int)(due + .3));
            due -= n;
            if (n == 0) return moving;                                                     // too early: what is there is still right
            moving = Edges = false;
            for (int i = n - 1; i >= 0; i--) moving |= Tick(s, i * Tact);
            return moving;
        }

        /// One sixtieth, that was so many seconds ago.
        bool Tick(Pose s, double ago)
        {
            bool first = name == null;
            double moves = 0, shut = p[36], strong = p[38], there = p[40];
            less = s.Less;
            since = Math.Max(0, s.Since - ago);
            calm = Tuned.Calm + (1 - Tuned.Calm) * Math.Exp(-Math.Max(0, since - Tuned.Calms) / 5);
            if (first || s.Mode != name)
            {
                mode = (Mode)Math.Max(0, Array.IndexOf(Tuned.Modes, name = s.Mode));
                if (!less && !first) nod[1] = mode == Mode.Ask ? Tuned.NodAsk : mode == Mode.Done ? Tuned.NodDone : mode == Mode.Stopped
                    || mode == Mode.Failed ? 0 : nod[1];
            }
            if (s.Missed != missed) { missed = s.Missed; if (!first && !less) shake[1] = Tuned.Shakes; }
            bool thinks = mode == Mode.Thinking, stops = mode == Mode.Stopped, speaks = mode == Mode.Speaking;
            double hz = stops ? Tuned.StopHz : thinks ? Tuned.ThinkHz : speaks ? Tuned.SpeakHz : Tuned.Hz,
                z = stops || thinks ? 1 : speaks ? Tuned.SpeakZ : Tuned.Z, a = 0;
            Wish(s);
            for (int i = 0; i < Parts; i++)
                if (first || less) { if (Math.Abs(p[i * 2] - t[i]) > .004) moves = 1; p[i * 2] = t[i]; p[i * 2 + 1] = 0; }
                else moves = Math.Max(moves, Pull(p, i * 2, t[i], i == 18 ? Tuned.StepHz : i > 9 && i < 16 ? hz * Tuned.DropSlower : hz,
                    i > 15 ? 1 : z, Tact));
            if (mode == Mode.Listening)
            {
                a = less ? .4 : s.Hear(Tuned.Early - ago);
                if (!less && since < Tuned.BreathTime) a = Math.Max(a, Tuned.Breath * Math.Pow(Math.Sin(Math.PI * since / Tuned.BreathTime), 2));
                a = held = Math.Max(a, held * Tuned.Falls);
                if (a < .012) a = held = 0;
            }
            moves = Math.Max(moves, Math.Max(Pull(lifted, 0, a, 4, 1, Tact), Speak(s, speaks, ago)));
            moves = Math.Max(moves, Math.Max(Pull(nod, 0, 0, Tuned.NodHz, Tuned.NodZ, Tact), Pull(shake, 0, 0, Tuned.ShakeHz, Tuned.ShakeZ, Tact)));
            hue.Set(mode == Mode.Done && since > Tuned.DoneTime ? 0 : Tuned.ToneOf[(int)mode]);
            bool colour = hue.Step(less ? 1 : stops ? Tuned.FadeStop : Tuned.Fade);
            Edges |= first || colour || p[34] > .01 || Math.Abs(p[36] - shut) > .0003 || Math.Abs(p[38] - strong) > .001
                || Math.Abs(p[40] - there) > .001;
            return colour || thinks && !less || mode == Mode.Done && since < Tuned.DoneLight || moves > .004;
        }

        static readonly double[] guess = { 1, .8, .6, .35 };                               // for the rows, where only the loudness is known
        double Hear(Pose s, int row, double ahead) { return s.Voice != null ? s.Voice.At(row, s.Heard + ahead) : s.Hear(ahead) * guess[row]; }
        double Near(int i, double to, double up, double down) { return env[i] += (to - env[i])
            * (1 - Math.Exp(-Around * (to > env[i] ? up : down) * Tact)); }

        /// The voice moves the drop in three times at once. A syllable knocks a bulge into it, each in another direction. A word stretches it and
        /// lets it lean the way the pitch goes. A sentence lifts it, and a pause lets it sit down. The sound is known a moment ahead, so it gathers
        /// itself before a loud syllable, as a body does before it jumps.
        double Speak(Pose s, bool speaks, double ago)
        {
            bool live = speaks && !less;
            double loud = 0, soon = 0, low = 0, middle = 0, high = 0, tone = .5;
            if (live)
            {
                loud = Hear(s, VoiceRows.Loud, Tuned.Early - ago); soon = Hear(s, VoiceRows.Loud, Tuned.Gathers - ago);
                low = Hear(s, VoiceRows.Low, Tuned.Early - ago); middle = Hear(s, VoiceRows.Middle, Tuned.Early - ago);
                high = Hear(s, VoiceRows.High, Tuned.EarlyHigh - ago);
                tone = s.Voice != null ? s.Voice.At(VoiceRows.Pitch, s.Heard - ago) : s.Pitch;
                if (tone <= 0) tone = .5;
            }
            double rise = Math.Max(0, loud - was);
            was += (loud - was) * .2;
            double word = Near(0, loud, Tuned.WordUp, Tuned.WordDown), sentence = Near(1, loud, Tuned.SentenceUp, Tuned.SentenceDown),
                glide = (Near(2, tone, 3, 3) - Near(3, tone, .7, .7)) * word, sit = live ? Ease((.16 - word) / .16) : 0,
                    gather = Math.Max(0, soon - loud - .12);
            if (!less) flow += Tact * (.35 + 3.4 * word + 2 * middle);
            if (live && rise > Tuned.SyllableRise && loud > Tuned.SyllableFrom && rest <= 0) Syllable(loud, sentence, middle, high);
            rest--;
            dry--;

            double[] w = swing, to = wishes;
            to[0] = Tuned.SizeWord * word + Tuned.SizeNow * loud - Tuned.SizeGather * gather - Tuned.SizeSit * sit;
            to[1] = Tuned.TallGather * gather + Tuned.TallSit * sit - Tuned.FlatLow * low - Tuned.FlatWord * word;
            to[2] = Tuned.Leans * glide;
            to[7] = Tuned.Sways * Math.Sin(flow * .43) * word;
            to[8] = Tuned.UpSentence * sentence + Tuned.UpPitch * glide - Tuned.DownSit * sit - Tuned.DownGather * gather;
            double moves = live ? .01 : 0;                                                 // while it speaks it never quite stands still
            for (int i = 0; i < 9; i++) moves = Math.Max(moves, Pull(w, i * 2, to[i], Tuned.Swings[i * 2], Tuned.Swings[i * 2 + 1], Tact));

            double[] b = bits;
            for (int k = 0; k < b.Length; k += 8)
            {
                if (b[k + 6] <= 0) continue;
                moves = 1;
                b[k + 7] += Tact;
                double far = Math.Sqrt(b[k] * b[k] + b[k + 1] * b[k + 1] + b[k + 2] * b[k + 2]);
                for (int c = k; c < k + 3; c++) { b[c + 3] += (-Tuned.BitPull * b[c] - Tuned.BitSlows * b[c + 3]
                    - (c == k + 1 ? Tuned.BitWeight : 0)) * Tact; b[c] += b[c + 3] * Tact; }
                if (!(b[k + 7] > Tuned.BitSoon && far < Tuned.BitHome) && b[k + 7] <= Tuned.BitLast) continue;
                double f = b[k + 6] * Tuned.BitKick, a = Math.Atan2(b[k + 1], b[k]);       // it melts in, and that is a knock, too
                w[3] += f * Math.Cos(2 * a); w[5] += f * Math.Sin(2 * a); w[7] += f * Math.Cos(3 * a); w[9] += f * Math.Sin(3 * a);
                b[k + 6] = 0;
            }
            return moves;
        }

        /// A syllable begins. Only a stressed one throws a droplet, and out of the bulge that it has made.
        void Syllable(double loud, double sentence, double middle, double high)
        {
            int n = syllables++;
            double[] w = swing;
            double much = loud * (.55 + .45 * Cl((loud - sentence) * 1.6)), a = n * 2.39996 + .6 * Math.Sin(n * 1.3),
                b = Math.PI / 2 + (n * .618 % 1 - .5) * 1.5, c = n * 1.73,
                three = much * (Tuned.KickThree + Tuned.KickThreeMiddle * middle), four = Tuned.KickFour + Tuned.KickFourHigh * high;
            w[3] += much * Tuned.KickTwo * Math.Cos(2 * b); w[5] += much * Tuned.KickTwo * Math.Sin(2 * b);
            w[7] += three * Math.Cos(3 * a); w[9] += three * Math.Sin(3 * a);
            w[11] += four * Math.Cos(4 * c); w[13] += four * Math.Sin(4 * c);
            w[15] += Tuned.KickAside * much * Math.Cos(a); w[17] += Tuned.KickUp * much * (.35 + Math.Abs(Math.Sin(a)));
            rest = (int)Tuned.SyllableRest;
            if (loud <= Tuned.BitFrom || loud <= sentence + Tuned.BitOver || dry > 0) return;
            for (int k = 0; k < bits.Length; k += 8)
            {
                if (bits[k + 6] > 0) continue;
                double f = Tuned.BitSpeed + Tuned.BitSpeedLoud * loud, x = Math.Cos(a), y = Math.Sin(a) * .8, z = .6 * Math.Sin(n * 2.4),
                    r = Tuned.BitR + Tuned.BitMoreR * (n * .71 % 1);
                Throw(k, x * .5, y * .5, z * .4, x * f, y * f, z * f * .5, r);
                dry = Tuned.BitRest + Tuned.BitMoreRest * (n * .37 % 1);
                if (much > Tuned.BitTwo && k + 8 < bits.Length && bits[k + 14] <= 0) Throw(k + 8, x * .5, y * .5, z * .3, x * f * .72 - y * 1.5,
                    y * f * .72 + x * 1.5, -z * f * .4, r * .62);
                return;
            }
        }

        void Throw(int k, double x, double y, double z, double vx, double vy, double vz, double r)
        {
            bits[k] = x; bits[k + 1] = y; bits[k + 2] = z; bits[k + 3] = vx; bits[k + 4] = vy; bits[k + 5] = vz; bits[k + 6] = r; bits[k + 7] = 0;
        }

        // ---- pixels

        /// The sign around this place, u pixels a unit: 13.5 in the bar, times what the desktop is enlarged. While it speaks it may reach 1.7 units
        /// from there. big: it is the large picture.
        public void Draw(Graphics g, double cx, double cy, double u, Pose s, bool big)
        {
            hue.Fresh();
            double L = Taste.Lively, lift = lifted[0] * L, talk = Cl(p[42]);
            // room for the largest it gets, so that no memory is taken while it swells
            int w = (int)Math.Ceiling(2.05 * u);
            bool strong = Tone.Strong;
            u *= 1 + Tuned.Swell * lift;
            cx += shake[0] * u * .24;
            cy += nod[0] * u * .22;
            double zero = cy + .37 * u, half = Math.Max(0, p[32]) * (1 + Tuned.SwellLine * lift),
                r = Math.Max(0, p[24]) * (1 + Tuned.SwellDrop * lift);
            int left = (int)Math.Floor(cx) - w, top = (int)Math.Floor(cy) - w;
            pixels.Size(w * 2, w * 2);
            if (half > .008)
            {
                for (int i = 0; i < 10; i++) q[i] = p[i * 2];
                wire.Curve(q, Taste.Soft, big ? 3 : 2, half, mode == Mode.Stopped || mode == Mode.Failed || mode == Mode.Done
                    || mode == Mode.Speaking ? 0 : Tuned.Pool * Taste.Soft);
                wire.Draw(pixels, cx - left, zero - top, u, hue, Taste.Soft, strong ? 0 : .13, Math.Max(1, .085 * u), 0, 0,
                    strong ? 0 : Cl(Taste.Shine));
            }
            if (r >= .03)
            {
                double size = r * (1 + swing[0] * L * talk), word = env[0];
                drop.R = size; drop.X = p[26]; drop.Y = p[28]; drop.Tail = Math.Min(r, Math.Max(0, p[30]));
                for (int i = 0; i < 6; i++) drop.M[i] = Tuned.Most[i] * Math.Tanh(swing[2 + i * 2] * L * talk / Tuned.Most[i]);
                drop.Count = 0;
                // two slow lobes wander inside, faster the more it says: they keep the outline from ever coming back the same
                if (talk > .05)
                {
                    double one = (Tuned.Lobe + Tuned.LobeWord * word) * size * talk, two = (Tuned.Lobe2 + Tuned.Lobe2Word * word) * size * talk;
                    drop.Add(one * Math.Cos(flow * .71), one * Math.Sin(flow * .53 + 1), 0, size * Tuned.LobeR, size * Tuned.Melts);
                    drop.Add(two * Math.Cos(2 - flow * .9), two * Math.Sin(flow * .67 + 2.6), 0, size * Tuned.Lobe2R, size * Tuned.Melts);
                    for (int k = 0; k < bits.Length; k += 8)
                        if (bits[k + 6] > 0) drop.Add(bits[k] * size / .7, bits[k + 1] * size / .7, bits[k + 2],
                            Math.Max(bits[k + 6] * talk, .9 / u), size * Tuned.BitMelts);
                }
                int reach = (int)Math.Ceiling((r > .4 ? 1.62 : Math.Sqrt(drop.X * drop.X + drop.Y * drop.Y) + r * 1.7 + .1) * u) + 1;
                drop.Draw(pixels, cx + (p[20] + swing[14] * talk * L) * u - left, zero - (p[22] + swing[16] * talk * L) * u - top, u, reach, hue,
                    strong ? 0 : Cl(Taste.Shine), strong);
            }
            pixels.Put(g, left, top);
            if (mode == Mode.Done && !less && !strong) Glint(g, cx - .3 * u, zero + .02 * u, u * 1.3);
        }

        /// Light that catches it, once, and only when something is done.
        void Glint(Graphics g, double x, double y, double u)
        {
            double k = (since - .3) / .7;
            if (!(k > 0 && k < 1)) return;
            double i = k < .14 ? k / .14 : Math.Pow(1 - (k - .14) / .86, 2.2), R = u * .5 * (.6 + .4 * i);
            Color none = Color.FromArgb(0, 255, 255, 255), white = Color.FromArgb((int)(255 * i), 255, 255, 255);
            SmoothingMode before = g.SmoothingMode;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            for (int ray = 0; ray < 2; ray++)
            {
                double a = ray * Math.PI / 2 + .2;
                PointF from = new PointF((float)(x - Math.Cos(a) * R), (float)(y - Math.Sin(a) * R)),
                    to = new PointF((float)(x + Math.Cos(a) * R), (float)(y + Math.Sin(a) * R));
                using (var f = new LinearGradientBrush(from, to, none, none) { InterpolationColors = new ColorBlend {
                    Positions = new[] { 0, .5f, 1 }, Colors = new[] { none, white, none } } })
                using (var pen = new Pen(f, (float)Math.Max(1, u * .045))) g.DrawLine(pen, from, to);
            }
            g.SmoothingMode = before;
        }

        // ---- the bar: pale glass with one soft shadow, and the light in its edge. The way round begins in the middle of the top

        // what never changes for a size: the picture without any light, and of the pixels near the edge where they are, how far from it, how far
        // round, and their shadow
        int[] ground = new int[0], places, rows = new int[0];
        float[] fars, shades;
        ushort[] arounds;
        // for each pixel of the way round: how far the edge bulges, how much light, how thick the line is, how much of it is seen, its colour
        float[] bulge = new float[0], light, thick, seen, red, green, blue;
        static readonly float[] fall = Falling();                                          // light falls off like this
        readonly double[] made = { -1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0 }, wants = new double[14];

        static float[] Falling() { var fall = new float[1024]; for (int i = 0; i < fall.Length; i++) fall[i] = (float)Math.Exp(-i / 64.0);
            return fall; }

        /// The glass around this place, w by h pixels with corners of the radius r; k: pixels for each of the desktop. over: it lies above a window
        /// with words, so its inside stays clear, and a white line below the coloured one hides the hard steps with which that window is cut. It is
        /// reckoned again only when its size, its light or its colour is another one.
        public void Glass(Graphics g, double cx, double cy, double w, double h, double r, double k, Pose s, bool over)
        {
            int pad = (int)Math.Ceiling(9 * k), W = (int)Math.Ceiling(w + pad * 2), H = (int)Math.Ceiling(h + pad * 2);
            hue.Fresh();
            bool strong = Tone.Strong, runs = p[34] > .01 && !strong, same = true, size = false;
            r = Math.Min(r, Math.Min(w, h) / 2);
            wants[0] = w; wants[1] = h; wants[2] = r; wants[3] = k; wants[4] = over ? 1 : 0;
            wants[5] = strong ? 1 + (Tone.Back.ToArgb() & 0xffffff) : 0;
            wants[6] = Math.Round(p[36], 4); wants[7] = Math.Round(p[38], 3); wants[8] = Math.Round(p[40], 3); wants[9] = hue.Sum;
            wants[10] = hue.Two; wants[11] = runs ? since : -1; wants[12] = mode == Mode.Working ? 1 : 0;
            for (int i = 0; i < wants.Length; i++) { if (wants[i] != made[i]) { same = false; if (i < 6) size = true; } made[i] = wants[i]; }
            double round = 2 * (w + h - 4 * r) + Around * r;
            if (size) Ground(w, h, r, k, W, H, pad, round, over, strong);
            if (!same) Edge(round, h, k, over, strong, runs);
            glass.Put(g, (int)Math.Round(cx - W / 2.0), (int)Math.Round(cy - H / 2.0));
        }

        static double Away(double x, double y, double r) { return (x > 0 && y > 0 ? Math.Sqrt(x * x + y * y) : Math.Max(x, y)) - r; }

        void Ground(double w, double h, double r, double K, int W, int H, int pad, double round, bool over, bool strong)
        {
            double a = w / 2 - r, b = h / 2 - r, clear = over ? 0 : strong ? 1 : Tuned.Clear;
            int near = 0, n = (int)Math.Ceiling(round);
            glass.Size(W, H);
            if (ground.Length < W * H)
            {
                int room = W * H + W * H / 2;                                              // more than it needs, because it mostly grows on
                ground = new int[room]; places = new int[room]; fars = new float[room]; shades = new float[room]; arounds = new ushort[room];
            }
            if (rows.Length < H + 1) rows = new int[H * 2];
            if (bulge.Length < n)
            {
                int room = n + n / 2;
                bulge = new float[room]; light = new float[room]; thick = new float[room]; seen = new float[room]; red = new float[room];
                green = new float[room]; blue = new float[room];
            }
            for (int j = 0, k = 0; j < H; j++)
            {
                double y = j + .5 - H / 2.0, qy = Math.Abs(y) - b, sy = Math.Abs(y - 2.2 * K) - b, white, middle, cream;
                Paper(y / h, strong, out white, out middle, out cream);
                int inside = (int)(255 * clear) << 24 | (int)(white * clear) << 16 | (int)(middle * clear) << 8 | (int)(cream * clear);
                rows[j] = near;
                for (int i = 0; i < W; i++, k++)
                {
                    double x = i + .5 - W / 2.0, qx = Math.Abs(x) - a, D = Away(qx, qy, r);
                    if (D > pad) { ground[k] = 0; continue; }
                    if (D < -10 * K) { ground[k] = inside; continue; }
                    double part = qx > 0 && qy > 0 ? (y < 0 ? a + r * Math.Atan2(qx, qy) : a + 2 * b + r * (Math.PI - Math.Atan2(qx, qy)))
                        : qx > qy ? a + Math.PI / 2 * r + b + y : y < 0 ? Math.Abs(x) : 2 * a + 2 * b + Math.PI * r - Math.Abs(x),
                        cover = Cl(.5 - D), own = cover * clear, shade = strong ? 0 : (over ? Tuned.BarShadow : Tuned.Shadow)
                            * Math.Exp(-Math.Max(0, Away(qx, sy, r) + 2 * K) / (3.2 * K)), dark = shade * (1 - cover) * (1 - own);
                    places[near] = k;
                    fars[near] = (float)D;
                    shades[near] = (float)shade;
                    arounds[near++] = (ushort)Math.Min(n - 1, (int)(((x >= 0 ? part : round - part) % round + round) % round));
                    ground[k] = (int)(255 * (own + dark)) << 24 | (int)(white * own + 60 * dark) << 16 | (int)(middle * own + 56
                        * dark) << 8 | (int)(cream * own + 24 * dark);
                }
            }
            rows[H] = near;
        }

        static void Paper(double down, bool strong, out double red, out double green, out double blue)
        {
            double up = Cl(.5 - down);
            Color back = Tone.Back;
            red = strong ? back.R : Mix(248, 255, up); green = strong ? back.G : red; blue = strong ? back.B : Mix(234, 251, up);
        }

        void Edge(double round, double h, double K, bool over, bool strong, bool runs)
        {
            int[] d = glass.All;
            double[] c = hue.Now;
            int W = glass.W, H = glass.H, n = (int)Math.Ceiling(round);
            double firm = over ? Tuned.BarEdge : Tuned.Edge, more = over ? Tuned.BarMore : Tuned.EdgeMore,
                open = over ? Tuned.BarOpen : Tuned.EdgeOpen, bright = over ? Tuned.BarLight : .5, olive = over ? Tuned.BarOlive : 0;
            double run = runs ? Cl(p[34]) * calm : 0, shut = p[36] + .004, plain = .4 * p[38], there = strong ? 1 : Cl(p[40]),
                head = since / Tuned.Turn % 1;
            Color line = Tone.Edge, back = Tone.Back;
            for (int i = 0; i < n; i++)                                                    // all that only depends on how far round it is
            {
                double part = (i + .5) / round, behind = ((head - part) % 1 + 1) % 1, lit = runs
                    ? (behind < .92 ? Math.Exp(-behind * 6.5) : Ease((behind - .92) / .08)) * run : 0, l = Cl(plain + lit * 1.1),
                    m = olive + (1 - olive) * hue.Two * Ease(1.1 * (mode == Mode.Working ? part : Math.Min(part, 1 - part) * 2));
                bulge[i] = (float)(lit * Tuned.EdgeOut * K);
                light[i] = (float)(strong ? 0 : bright * l);
                thick[i] = (float)((firm + l * more) * K + .5);
                seen[i] = (float)(there * (open + (1 - open) * Cl((shut - part) * round + .5)));
                red[i] = (float)(strong ? line.R : Mix(c[6], c[12], m)); green[i] = (float)(strong ? line.G : Mix(c[7], c[13], m));
                blue[i] = (float)(strong ? line.B : Mix(c[8], c[14], m));
            }
            Array.Copy(ground, d, W * H);
            float clear = over ? 0 : strong ? 1 : (float)Tuned.Clear, outer = (float)(64 / (2.6 * K)), inner = (float)(64 / (3.2 * K)),
                c0 = (float)c[6], c1 = (float)c[7], c2 = (float)c[8];
            for (int j = 0; j < H; j++)
            {
                double w0, w1, w2;
                Paper((j + .5 - H / 2.0) / h, strong, out w0, out w1, out w2);
                float white = (float)w0, middle = (float)w1, cream = (float)w2;
                if (over) { white = back.R; middle = back.G; cream = back.B; }             // the colour of the window below
                for (int i = rows[j], end = rows[j + 1]; i < end; i++)
                {
                    int q = arounds[i];
                    float e = fars[i] - bulge[q], far = e < 0 ? -e : e, edge = thick[q] - far;
                    int at = (int)(far * (e > 0 ? outer : inner));
                    float glow = at < 1024 ? light[q] * fall[at] : 0;
                    if (edge <= (over ? -1 : 0) && glow < .004f && bulge[q] < .01f) continue;       // as in the picture without light
                    edge = edge <= 0 ? 0 : edge < 1 ? edge : 1;
                    float cover = e >= .5f ? 0 : e <= -.5f ? 1 : .5f - e, inside = over ? e > 0 ? edge : Math.Min(1, Math.Max(0, thick[q] + 1 - far))
                        : cover * clear, coloured = edge * seen[q],
                        dark = shades[i] * (1 - cover) * (1 - inside), rest = 1 - glow, last = 1 - coloured,
                        A = ((inside + dark) * rest + glow) * last + coloured, R = ((white * inside + 60 * dark) * rest + c0 * glow) * last + red[q]
                            * coloured,
                        G = ((middle * inside + 56 * dark) * rest + c1 * glow) * last + green[q] * coloured,
                            B = ((cream * inside + 24 * dark) * rest + c2 * glow) * last + blue[q] * coloured;
                    d[places[i]] = (int)(A * 255) << 24 | (int)R << 16 | (int)G << 8 | (int)B;
                }
            }
        }
    }

    /// The pointer: the drop of the logo, hanging by its tip. The tip is the place that it shows and is there first; the neck bends, and the heavy
    /// belly swings after it and sags.
    class Drip : IDisposable
    {
        readonly double[] v = new double[4], dip = new double[2], sag = new double[2];
        readonly Hue hue = new Hue(1);
        readonly Wire wire = new Wire();
        readonly Pixels pixels = new Pixels();

        public void Dispose() { pixels.Dispose(); }

        /// One of Tuned.Tones; now: at once, as when it comes out of the sign.
        public void Tint(string tone, bool now) { hue.Set(Math.Max(0, Array.IndexOf(Tuned.Tones, tone))); if (now) hue.Step(1); }
        /// It rests with its tip here, `size` pixels long: 13 at work, times what the desktop is enlarged.
        public void At(double x, double y, double size) { v[0] = x + Tuned.HangX * size; v[2] = y + Tuned.HangY * size; v[1] = v[3] = 0; }
        public void Press() { dip[1] = Tuned.Dips; }

        /// The tip is at x, y now. True while something of it still moves. Sixty pictures a second.
        public bool Step(double x, double y, double size, double dt, bool less)
        {
            dt = Sign.Cl(dt, .001, 1 / 30.0);
            bool colour = hue.Step(less ? 1 : dt * 60 * Tuned.Fade);
            if (less) { At(x, y, size); dip[0] = dip[1] = 0; return colour; }
            double moves = Sign.Pull(dip, 0, 0, Tuned.DipHz, Tuned.DipZ, dt) * 3, k = size * (1 - dip[0]);
            moves = Math.Max(moves, Sign.Pull(v, 0, x + Tuned.HangX * k, Tuned.HangHz, Tuned.HangZ, dt) * .1);
            moves = Math.Max(moves, Sign.Pull(v, 2, y + Tuned.HangY * k, Tuned.HangYHz, Tuned.HangYZ, dt) * .1);
            moves = Math.Max(moves, Sign.Pull(sag, 0, Sign.Cl(v[3] / (60 * size), -.25, .3), Tuned.SagHz, Tuned.SagZ, dt));
            double X = v[0] - x, Y = v[2] - y, far = Math.Sqrt(X * X + Y * Y), most = Tuned.Longest * size;
            if (far > most) { v[0] = x + X / far * most; v[2] = y + Y / far * most; }
            return colour || moves > .01;
        }

        /// It never reaches further than 3 times its size from its tip.
        public void Draw(Graphics g, double x, double y, double size, double scale)
        {
            double X = (v[0] - x) / size, Y = (y - v[2]) / size;
            int w = (int)Math.Ceiling(3 * size);
            hue.Fresh();
            pixels.Size(w * 2, w * 2);
            wire.Hang(X, Y, Tuned.Belly / Math.Pow(Math.Max(.5, Math.Sqrt(X * X + Y * Y)), .42) * (1 + .5 * dip[0]));
            wire.Draw(pixels, w, w, size, hue, 1, Tone.Strong ? 0 : Tuned.DripShade, Math.Max(1, size * .1), Tuned.DripRim * scale, 1.2,
                Tone.Strong ? 0 : Sign.Cl(Taste.Shine), Tuned.DripFlow);
            pixels.Put(g, (int)Math.Round(x) - w, (int)Math.Round(y) - w);
        }
    }

    /// The body of the drop: a ball with a tail, or a ball with bulges into which smaller balls melt. Either in one colour that goes a little into
    /// the olive below, with a soft edge and one light on it, or as metal in which a studio is mirrored, or something between the two.
    sealed class Drop
    {
        public double R, X, Y, Tail;                                                       // the ball; where its tail ends, and how thick it is there
        // two, three and four bulges, each also turned a quarter, so that they can point anywhere
        public readonly double[] M = new double[6];
        public int Count;
        readonly double[] balls = new double[40];                                          // x, y, z, radius, how softly it melts in
        float[] field = new float[0];

        public void Add(double x, double y, double z, double r, double soft) { int o = Count++ * 5; balls[o] = x; balls[o + 1] = y; balls[o + 2] = z;
            balls[o + 3] = r; balls[o + 4] = soft; }

        /// How far this place in the plane of the picture is from the outline; less than 0 inside.
        double Far(double x, double y)
        {
            double ll = x * x + y * y, l = Math.Sqrt(ll) + 1e-9, d = l - R;
            if (tailed)
            {
                double t = (x * X + y * Y) / tall, slope;
                if (t > 0) d = Math.Min(d, Taper(t, Math.Sqrt(Math.Max(0, ll - t * t)), out slope));
            }
            else
            {
                double c = x / l, s = y / l, c2 = c * c - s * s, s2 = 2 * c * s;
                d -= R * Math.Min(1, l / (.5 * R + 1e-6)) * (M[0] * c2 + M[1] * s2 + M[2] * (c2 * c - s2 * s) + M[3] * (s2 * c + c2 * s) + M[4]
                    * (c2 * c2 - s2 * s2) + M[5] * 2 * c2 * s2);
            }
            for (int o = 0; o < Count * 5; o += 5)
            {
                double u = x - balls[o], v = y - balls[o + 1], soft = balls[o + 4], e = Math.Sqrt(u * u + v * v) - balls[o + 3],
                    g = soft - Math.Abs(d - e);
                if (e < d) d = e;
                if (g > 0) d -= g * g / (4 * soft);
            }
            return d;
        }
        bool tailed;
        double tall;

        /// The tail, t along it and q beside it: it leaves the ball in the direction of the ball and gets thinner in a curve, so nowhere is a corner
        /// in which the light would break. slope: how much its side leans there.
        double Taper(double t, double q, out double slope)
        {
            slope = 0;
            if (t > tall) return Math.Sqrt(q * q + (t - tall) * (t - tall)) - Tail;
            double s = t / tall, fall = R - Tail, e = Math.Sqrt(1 - s);
            slope = 3.75 * fall * s * e / tall;
            return (q - Tail - fall * (1 - s) * e * (1 + 1.5 * s)) / Math.Sqrt(1 + slope * slope);
        }

        /// The same in space, and in nx, ny, nz the way out from there.
        double Far(double x, double y, double z)
        {
            double ll = x * x + y * y + z * z, l = Math.Sqrt(ll) + 1e-9, a = x / l, b = y / l, d = l - R;
            nx = a; ny = b; nz = z / l;
            if (tailed)
            {
                double ux = X / tall, uy = Y / tall, t = x * ux + y * uy, q = Math.Sqrt(Math.Max(0, ll - t * t)) + 1e-9, slope = 0,
                    tail = t > 0 ? Taper(t, q, out slope) : 9;
                if (tail < d)
                {
                    d = tail;
                    if (t > tall) { q = d + Tail + 1e-9; nx = (x - X) / q; ny = (y - Y) / q; nz = z / q; }
                    else
                    {
                        double k = 1 / Math.Sqrt(1 + slope * slope);
                        nx = k * ((x - t * ux) / q + slope * ux); ny = k * ((y - t * uy) / q + slope * uy); nz = k * z / q;
                    }
                }
            }
            else
            {
                double c2 = a * a - b * b, s2 = 2 * a * b, c3 = c2 * a - s2 * b, s3 = s2 * a + c2 * b, much = Math.Min(1, l / (.5 * R + 1e-6)),
                    f = R * much,
                    pa = 2 * (M[0] * a + M[1] * b) + 3 * (M[2] * c2 + M[3] * s2) + 4 * (M[4] * c3 + M[5] * s3),
                        pb = 2 * (M[1] * a - M[0] * b) + 3 * (M[3] * c2 - M[2] * s2) + 4 * (M[5] * c3 - M[4] * s3),
                    p = M[0] * c2 + M[1] * s2 + M[2] * c3 + M[3] * s3 + M[4] * (c2 * c2 - s2 * s2) + M[5] * 2 * c2 * s2,
                        along = (pa * a + pb * b) / l;
                d -= f * p;
                double grow = much < 1 ? 2 * p : 0;                                        // well inside the bulges fade
                nx -= f * (pa / l - a * along) + grow * a; ny -= f * (pb / l - b * along) + grow * b; nz += f * z / l * along - grow * z / l;
            }
            for (int o = 0; o < Count * 5; o += 5)
            {
                double u = x - balls[o], v = y - balls[o + 1], w = z - balls[o + 2], soft = balls[o + 4],
                    m = Math.Sqrt(u * u + v * v + w * w) + 1e-9, e = m - balls[o + 3], g = soft - Math.Abs(d - e),
                    part = g > 0 ? g / (2 * soft) : 0;
                if (e < d) { part = 1 - part; d = e; }
                if (g > 0) d -= g * g / (4 * soft);
                nx += (u / m - nx) * part; ny += (v / m - ny) * part; nz += (w / m - nz) * part;
            }
            return d;
        }
        double nx, ny, nz;

        /// ox, oy: its middle in the pixels; u: pixels a unit; reach: so many pixels from there it may go; shine: 0 one colour, 1 metal.
        public void Draw(Pixels to, double ox, double oy, double u, int reach, Hue hue, double shine, bool strong)
        {
            int[] d = to.All;
            int w = to.W, I0 = Math.Max(1, (int)ox - reach), I1 = Math.Min(w - 1, (int)ox + reach), J0 = Math.Max(1, (int)oy - reach),
                J1 = Math.Min(to.H - 1, (int)oy + reach);
            if (field.Length < w * to.H) field = new float[w * to.H];
            float[] F = field;
            tall = Math.Sqrt(X * X + Y * Y);
            tailed = tall > R - Tail && tall > 1e-4;
            double px = 1 / u, most = Math.Max(R * 1.6 + .06, tall + Tail + .08);
            for (int o = 0; o < Count * 5; o += 5) most = Math.Max(most, Math.Sqrt(balls[o] * balls[o] + balls[o + 1] * balls[o + 1]) + balls[o + 3]
                + .2);
            most = (most + 2 * px) * (most + 2 * px);
            for (int j = J0 - 1; j <= J1; j++)
            {
                double y = (oy - j - .5) * px;
                for (int i = I0 - 1, skip = 0; i <= I1; i++)
                {
                    double x = (i + .5 - ox) * px;
                    if (skip > 0 || x * x + y * y > most) { F[j * w + i] = 9; skip--; continue; }
                    double far = Far(x, y);
                    F[j * w + i] = (float)far;
                    skip = (int)((far * u - 3.5) / 2.5);                                   // so far from the outline the next pixels are empty, too
                }
            }

            double[] c = hue.Now;
            double leaf = .3 + .45 * hue.Leaf, band = 1 / (Tuned.Band * R), wide = 1 / (Tuned.LightWide * R), high = 1 / (Tuned.LightHigh * R),
                hx = R * (Tuned.LightX + .6 * M[1]), hy = R * (Tuned.LightY - .9 * M[0]),
                down = .2 * R, near = .55 * R, all = strong ? 0 : 1.45 * R;                // the shadow below it, from there to there
            for (int j = J0; j < J1; j++) for (int i = I0; i < I1; i++)
            {
                int k = j * w + i;
                double x = (i + .5 - ox) * px, y = (oy - j - .5) * px, D = F[k] * u, cover = D < -.5 ? 1 : D > .5 ? 0 : .5 - D, r = 0, g = 0, b = 0,
                    shade = 0;
                if (cover < 1)
                {
                    double s = x * x + (y + down) * (y + down);
                    if (s < all * all)
                    {
                        s = (Math.Sqrt(s) - near) / (all - near);
                        shade = (s <= 0 ? Tuned.Under : s < .5 ? Sign.Mix(Tuned.Under, Tuned.UnderHalf, s * 2) : Tuned.UnderHalf * (2 - s * 2))
                            * (1 - cover);
                    }
                    if (shade + cover < .004) continue;
                }
                if (cover > 0 && shine < 1)
                {
                    double low = leaf * Sign.Ease(.42 - y / (2 * R)), t = 1 + F[k] * band;
                    r = Sign.Mix(c[6], c[9], low); g = Sign.Mix(c[7], c[10], low); b = Sign.Mix(c[8], c[11], low);
                    if (t > 0)
                    {
                        double gx = F[k + 1] - F[k - 1], gy = F[k - w] - F[k + w], s = (gy * .86 - gx * .5) / (Math.Sqrt(gx * gx + gy * gy) + 1e-7)
                            * t * t, m = s > 0 ? .6 * s : -.5 * s;
                        int o = s > 0 ? 3 : 12;                                            // pale above, deep below
                        r = Sign.Mix(r, c[o], m); g = Sign.Mix(g, c[o + 1], m); b = Sign.Mix(b, c[o + 2], m);
                    }
                    double lx = (x - hx + (y - hy) * .35) * wide, ly = (y - hy) * high, q = lx * lx + ly * ly;
                    if (q < 1 && !strong) { double m = Tuned.Lit * (1 - q) * (1 - q); r = Sign.Mix(r, 255, m); g = Sign.Mix(g, 255, m);
                        b = Sign.Mix(b, 248, m); }
                }
                if (cover > 0 && shine > 0)
                {
                    double shut, edge;
                    int at = Mirror(x, y, out shut, out edge) * 3;
                    float[] metal = hue.Metal;
                    r = Sign.Mix(r, Sign.Mix(metal[at] * shut, 250, edge), shine); g = Sign.Mix(g, Sign.Mix(metal[at + 1] * shut, 250, edge), shine);
                    b = Sign.Mix(b, Sign.Mix(metal[at + 2] * shut, 250, edge), shine);
                }
                double sum = cover + shade, rest = 1 - sum;
                int under = d[k];
                d[k] = (int)(sum * 255 + (under >> 24 & 255) * rest) << 24 | (int)(70 * shade + r * cover + (under >> 16 & 255) * rest) << 16
                    | (int)(64 * shade + g * cover + (under >> 8 & 255) * rest) << 8 | (int)(20 * shade + b * cover + (under & 255) * rest);
            }
        }

        /// How bright what this place mirrors is, 0 to Hue.Steps - 1. shut: less light comes to it because a droplet is near; edge: how much it
        /// mirrors at a flat angle.
        int Mirror(double x, double y, out double shut, out double edge)
        {
            // how high the surface is here: from the highest of its balls down or up to it, with steps that become exact quickly
            double z = Math.Sqrt(Math.Max(0, R * R - x * x - y * y));
            if (tailed) z = Math.Max(z, Math.Sqrt(Math.Max(0, Tail * Tail - (x - X) * (x - X) - (y - Y) * (y - Y))));
            for (int o = 0; o < Count * 5; o += 5)
            {
                double a = x - balls[o], b = y - balls[o + 1], q = balls[o + 3] * balls[o + 3] - a * a - b * b;
                if (q > 0) z = Math.Max(z, balls[o + 2] + Math.Sqrt(q));
            }
            for (int step = 0; step < 6; step++)
            {
                double far = Far(x, y, z);
                if (Math.Abs(far) < .006 * R) break;
                z = Math.Max(0, z - Sign.Cl(far / Math.Max(.3, nz), -.25 * R, .25 * R));
            }
            double l = 1 / Math.Sqrt(nx * nx + ny * ny + nz * nz + 1e-12), a1 = nx * l, b1 = ny * l, c1 = Math.Max(0, nz * l), flat = 1 - c1;
            edge = .42 * flat * flat * flat * flat;
            shut = Count > 2 ? .55 + .45 * Sign.Cl(Far(x + a1 * .16, y + b1 * .16, z + c1 * .16) / .13) : 1;
            // the mirrored direction, a little different at each place, as in a room that is not endless
            double mx = 2 * c1 * a1 + x * .3, my = 2 * c1 * b1 + y * .3, mz = 2 * c1 * c1 - 1 + z * .3;
            l = 1 / Math.Sqrt(mx * mx + my * my + mz * mz);
            mx *= l; my *= l; mz = mz * l + 1;
            l = 1 / Math.Sqrt(mx * mx + my * my + mz * mz + 1e-6);
            return Hue.Studio(mx * l, my * l);
        }
    }

    /// A line with a thickness of its own at every point, lit like metal.
    sealed class Wire
    {
        const int Most = 32;
        double[] x = new double[Most], y = new double[Most], s = new double[Most], x2 = new double[Most], y2 = new double[Most],
            s2 = new double[Most];
        readonly double[] r = new double[Most], lx = new double[Most], ly = new double[Most], one = new double[Most], tilt = new double[Most];
        double[] best = new double[0], bold;                                               // of one row: how far the line is, and how thick there
        int count;
        float[] field = new float[0], thick, spare;
        float[] row = new float[0], next, sums;
        const double Flow = .42;                                                           // how far a fold flows, as a part of the line's thickness

        /// The five points with their corners cut a little: `soft` from 0 to 1. `pool`: how much more metal lies in the valleys than at the ends.
        public void Curve(double[] v, double soft, int rounds, double half, double pool)
        {
            count = 5;
            for (int i = 0; i < 5; i++) { x[i] = v[i * 2]; y[i] = v[i * 2 + 1]; s[i] = i / 4.0; }
            for (int n = 0; n < rounds; n++)
            {
                double cut = n > 0 ? .25 : .03 + .16 * soft;
                int m = 0;
                Set(m++, 0, 0, 0);
                for (int i = 0; i < count - 1; i++) { if (i > 0) Set(m++, i, i + 1, cut); if (i < count - 2) Set(m++, i, i + 1, 1 - cut); }
                Set(m++, count - 1, count - 1, 0);
                double[] a = x, b = y, c = s;
                x = x2; y = y2; s = s2; x2 = a; y2 = b; s2 = c;
                count = m;
            }
            for (int i = 0; i < count; i++)
            {
                double far = Math.Abs(s[i] - .5), valley = (far - .25) / .09;
                r[i] = half * (1 + pool * Math.Exp(-valley * valley) - pool * Sign.Ease((far - .38) * 8));
            }
        }

        void Set(int to, int a, int b, double k) { x2[to] = Sign.Mix(x[a], x[b], k); y2[to] = Sign.Mix(y[a], y[b], k);
            s2[to] = Sign.Mix(s[a], s[b], k); }

        /// A drop that hangs from its tip at 0, 0: the neck bends towards the belly at X, Y.
        public void Hang(double X, double Y, double belly)
        {
            count = 13;
            for (int i = 0; i < count; i++)
            {
                double t = i / 12.0, b = 2 * t * (1 - t), c = t * t;
                x[i] = b * (X * .66 + .03) + c * X; y[i] = b * Y * .4 + c * Y;
                r[i] = Tuned.Neck + (belly - Tuned.Neck) * Math.Pow(t, Tuned.NeckLong);
            }
        }

        /// ox, oy: its zero in the pixels; u: pixels a unit; low: how far its shadow falls; halo: a pale edge in pixels; from: where it begins to
        /// turn green; shine: how much of it is metal; flow: how round its folds become. All of it is one surface: only that is lit, not the pieces
        /// that it is made from.
        public void Draw(Pixels to, double ox, double oy, double u, Hue hue, double soft, double shade, double low, double halo, double from,
            double shine,
            double flow = Flow)
        {
            const int M = Hue.M;
            int w = to.W, h = to.H, n = count - 1, fall = (int)Math.Round(low);
            int[] d = to.All;
            byte[] look = hue.Look;
            if (best.Length < w) { best = new double[w]; bold = new double[w]; }
            if (field.Length < w * h) { field = new float[w * h]; thick = new float[w * h]; spare = new float[w * h]; }
            double bevel = Tuned.Bevel - soft, far = (halo + 3 * low + 1.5) / u, leaf = hue.Leaf, most = 0, least = 9;
            double[] touch = hue.Touch;
            float[] metal = hue.Metal;
            Color rim = Tone.Strong ? Tone.Back : Color.FromArgb(255, 255, 252);
            for (int a = 0; a <= n; a++) { most = Math.Max(most, r[a]); least = Math.Min(least, r[a]); }
            // what is further away than this no pixel that is drawn asks for
            double sigma = flow * most * u, room = far + (fall + 2 + 1.5 * Wide(sigma)) / u;
            float[] F = field, T = thick;
            int top = h, bottom = -1, first = w, last = -1;                                // the part of the pixels where something is
            for (int a = 0; a < n; a++)
            {
                lx[a] = x[a + 1] - x[a]; ly[a] = y[a + 1] - y[a]; one[a] = 1 / (lx[a] * lx[a] + ly[a] * ly[a] + 1e-9);
                double grows = Sign.Cl((r[a + 1] - r[a]) * Math.Sqrt(one[a]), -.98, .98);
                // where it gets thicker its sides lean, so the nearest ball is a little further along
                tilt[a] = grows / Math.Sqrt(1 - grows * grows) * one[a];
            }
            for (int j = 0, k = 0; j < h; j++)
            {
                double Y = (oy - j - .5) / u;
                int any = 0;
                for (int i = 0; i < w; i++) { best[i] = room; bold[i] = .1; }
                for (int a = 0; a < n; a++)                                                // each piece only where it can reach in this row
                {
                    double span = Math.Max(r[a], r[a + 1]) + room,
                        off = Math.Max(0, Math.Max(Math.Min(y[a], y[a + 1]) - Y, Y - Math.Max(y[a], y[a + 1])));
                    if (off >= span) continue;
                    span = Math.Sqrt(span * span - off * off);
                    int begins = Math.Max(0, (int)((Math.Min(x[a], x[a + 1]) - span) * u + ox) - 1),
                        ends = Math.Min(w - 1, (int)((Math.Max(x[a], x[a + 1]) + span) * u + ox) + 1);
                    double xa = x[a], ya = Y - y[a], la = lx[a], lb = ly[a], unit = one[a], leans = tilt[a], thin = r[a], grows = r[a + 1] - r[a];
                    for (int i = begins; i <= ends; i++)
                    {
                        double ax = (i + .5 - ox) / u - xa, ay = ya, t = (ax * la + ay * lb) * unit + Math.Abs(ax * lb - ay * la) * leans;
                        t = t < 0 ? 0 : t > 1 ? 1 : t;
                        ax -= la * t; ay -= lb * t;
                        double half = thin + grows * t, reach = best[i] + half, q = ax * ax + ay * ay;
                        if (reach > 0 && q < reach * reach) { best[i] = Math.Sqrt(q) - half; bold[i] = half; }
                    }
                }
                for (int i = 0; i < w; i++, k++)
                {
                    F[k] = (float)best[i];
                    T[k] = (float)bold[i];
                    if (best[i] < room) { if (any++ == 0) first = Math.Min(first, i); last = Math.Max(last, i); }
                }
                if (any > 0) { top = Math.Min(top, j); bottom = j; }
            }
            if (bottom < 0) return;
            Smooth(ref field, w, first, top, last, bottom, sigma);
            if (least < .5 * most) Smooth(ref thick, w, first, top, last, bottom, .4 * most * u);
            F = field; T = thick;
            // the slope in real units: 1 on a side, less where a fold became round
            double half2 = u / 2;
            for (int j = Math.Max(1, top); j <= Math.Min(h - 2, bottom); j++) for (int i = Math.Max(1, first); i <= Math.Min(w - 2, last); i++)
            {
                int k = j * w + i;
                double D = F[k];
                if (D > far) continue;
                double cover = Sign.Cl(.5 - D * u), ring = halo > 0 ? Sign.Cl(.5 - (D * u - halo)) * .95 : 0,
                    dark = shade * (1 - Sign.Ease(F[Math.Max(0, j - fall) * w + i] * u / (2.6 * low))) * (1 - ring),
                    A = ring + dark, R = rim.R * ring + 60 * dark, G = rim.G * ring + 58 * dark, B = rim.B * ring + 26 * dark;
                if (cover > 0)
                {
                    double gx = (F[k + 1] - F[k - 1]) * half2, gy = (F[k + w] - F[k - w]) * half2, rest = 1 - cover,
                        lean = Math.Pow(Sign.Cl(1 + D / T[k]), bevel) / Math.Max(1, Math.Sqrt(gx * gx + gy * gy)) * (M / 2 - 1);
                    int q = ((int)(M / 2 + gy * lean) * M + (int)(M / 2 + gx * lean)) * 3;
                    double o = leaf * Sign.Ease((.7 - (oy - j) / u - from) * 1.1), b = .55 + .45 * look[q + 1] / 220,
                        r1 = Sign.Mix(look[q], touch[0] * b, o), g1 = Sign.Mix(look[q + 1], touch[1] * b, o),
                            b1 = Sign.Mix(look[q + 2], touch[2] * b, o);
                    if (o > 1) { r1 = Sign.Cl(r1, 0, 255); g1 = Sign.Cl(g1, 0, 255); b1 = Sign.Cl(b1, 0, 255); }
                    if (shine > 0)
                    {
                        q = Hue.Haze(gx * lean / (M / 2 - 1) * .985, gy * lean / (M / 2 - 1) * .985) * 3;
                        r1 = Sign.Mix(r1, metal[q], shine); g1 = Sign.Mix(g1, metal[q + 1], shine); b1 = Sign.Mix(b1, metal[q + 2], shine);
                    }
                    R = R * rest + r1 * cover; G = G * rest + g1 * cover; B = B * rest + b1 * cover;
                    A = A * rest + cover;
                }
                if (A >= .004) d[k] = (int)(A * 255) << 24 | (int)R << 16 | (int)G << 8 | (int)B;
            }
        }

        /// How wide each of the three means below is, so that together they are as wide as a bell curve of this sigma.
        static double Wide(double sigma) { return Math.Sqrt(4 * sigma * sigma + 1); }

        /// Smooths this part of a field: three running means in each direction, as good as a bell curve; sigma in pixels, any fraction. A straight
        /// slope stays as it is, a fold becomes round. Beyond the part it goes on as at its border.
        void Smooth(ref float[] from, int w, int left, int top, int right, int bottom, double sigma)
        {
            double wide = Wide(sigma);
            // so many whole pixels on each side, and of one more a part
            int n = right - left + 1, full = (int)((wide - 1) / 2), pad = full + 1;
            float part = (float)((wide - 1) / 2 - full), by = (float)(1 / wide);
            if (row.Length < w + 2 * pad) { row = new float[w + 2 * pad]; next = new float[w + 2 * pad]; sums = new float[w]; }
            float[] F = from, G = spare, S = sums;
            for (int j = top; j <= bottom; j++)
            {
                Array.Copy(F, j * w + left, row, pad, n);
                for (int round = 0; round < 3; round++)
                {
                    float[] a = row, b = next;
                    float low = a[pad], high = a[pad + n - 1], sum = 0;
                    for (int i = 0; i < pad; i++) { a[i] = low; a[pad + n + i] = high; }
                    for (int i = 1; i <= 2 * full + 1; i++) sum += a[i];
                    for (int i = 0, more = 2 * pad; more < n + 2 * pad; i++, more++)
                    {
                        float far = a[more];
                        b[i + pad] = (sum + part * (a[i] + far)) * by;
                        sum += far - a[i + 1];
                    }
                    row = b; next = a;
                }
                Array.Copy(row, pad, F, j * w + left, n);
            }
            for (int round = 0; round < 3; round++)
            {
                Array.Clear(S, 0, n);
                for (int v = -full; v <= full; v++) for (int i = 0, k = Math.Max(top, Math.Min(bottom, top + v)) * w + left; i < n;
                    i++) S[i] += F[k + i];
                for (int j = top; j <= bottom; j++)
                {
                    int here = j * w + left, up = Math.Max(top, j - pad) * w + left, down = Math.Min(bottom, j + pad) * w + left,
                        old = Math.Max(top, j - full) * w + left;
                    for (int i = 0; i < n; i++)
                    {
                        float sum = S[i], more = F[down + i];
                        G[here + i] = (sum + part * (F[up + i] + more)) * by;
                        S[i] = sum + more - F[old + i];
                    }
                }
                float[] t = F; F = G; G = t;
            }
            from = F;
            spare = G;
        }
    }

    /// Colour that goes from one tone to the next. With "high contrast" a tone is one colour of Windows, without light and shadow.
    sealed class Hue
    {
        // a look is so many pixels wide; so many kinds of bright has metal
        public const int M = 64, Steps = 256;
        // the studio is so many pixels wide; and how far it is blurred for a thin line
        const int N = 160, Blur = 9;
        const double Brightest = 1.3;

        public readonly byte[] Look = new byte[M * M * 3];                                 // what the surface of a line shows that leans this way
        public readonly float[] Metal = new float[Steps * 3];                              // the colour of metal for each brightness
        public readonly double[] Now = new double[18];                                     // white, pale, gold, olive, deep, back
        public readonly double[] Touch = new double[3];                                    // into this one the main colour runs,
        public double Leaf, Two;                                                           // so far on the line, and in the edge of the bar
        // another number for other colours
        public double Sum { get { double sum = 0; for (int i = 0; i < 18; i++) sum = sum * 1.37 + Now[i]; return sum; } }
        readonly byte[] look = new byte[M * M * 3], goal = new byte[M * M * 3];
        readonly float[] metal = new float[Steps * 3], shone = new float[Steps * 3];
        readonly double[] was = new double[18];
        int[] seven;
        readonly double[] leafy;
        double leaf, two, t;
        int tone, one, other;                                                              // the colours that all this is made from
        bool blue, rich, richer;
        public bool Rich { set { richer = value; } }

        public Hue(int tone, double you = Tuned.LeafYou, double on = Tuned.LeafOn) { this.tone = tone; leafy = new[] { you, on, 0, 0, 0, 0 };
            Goal(Seven()); Step(1); }

        /// Whether the colours are other ones than those that all this is made from. It asks for each picture, so it makes nothing.
        bool Other()
        {
            bool strong = Tone.Strong, was = blue, plain = rich;
            int a = one, b = other;
            one = (strong ? tone > 3 ? Tone.Ink : Tone.Fill : Taste.Main).ToArgb();
            other = strong ? 0 : Taste.Touch.ToArgb();
            blue = Taste.Blue;
            rich = richer;
            return a != one || b != other || was != blue || plain != rich;
        }

        int[] Seven()
        {
            Other();
            Color main = Color.FromArgb(one), touch = Color.FromArgb(other);
            if (rich && other != 0) touch = Taste.Strong(touch);
            Touch[0] = touch.R; Touch[1] = touch.G; Touch[2] = touch.B;
            int all = one & 0xffffff;
            return other == 0 ? new[] { all, all, all, all, all, all, all } : Tuned.Colours(tone, main, Color.FromArgb(other), rich);
        }

        /// It has another tone from now on, and goes there with each Step.
        public void Set(int to) { if (tone == to) return; tone = to; Goal(Seven()); }

        /// Its owner may have chosen other colours since the last picture: those are there at once, so that they can follow a hand.
        public void Fresh() { if (Other()) { Goal(Seven()); Step(1); } }

        void Goal(int[] to)
        {
            seven = to;
            t = 0;
            Array.Copy(Look, look, look.Length); Array.Copy(Metal, metal, metal.Length); Array.Copy(Now, was, 18);
            leaf = Leaf;
            two = Two;
            Shine(to, goal);
            int[] stops = { to[6], to[3], to[2], to[1], to[0] };
            double[] at = Tuned.Bright;
            for (int i = 0; i < Steps; i++)
            {
                double v = i * Brightest / (Steps - 1);
                int s = 0;
                while (s < 3 && v > at[s + 1]) s++;
                double k = Sign.Cl((v - at[s]) / (at[s + 1] - at[s]));
                k = Sign.Ease(k) * .6 + .4 * k;
                for (int c = 0; c < 3; c++) shone[i * 3 + c] = (float)Sign.Mix(Part(stops[s], c), Part(stops[s + 1], c), k);
            }
        }

        /// by: how much of the way.
        public bool Step(double by)
        {
            if (t >= 1) return false;
            t = Math.Min(1, t + by);
            double k = Sign.Ease(t);
            int part = (int)(k * 256);
            for (int i = 0; i < goal.Length; i++) Look[i] = (byte)(look[i] + ((goal[i] - look[i]) * part >> 8));
            for (int i = 0; i < shone.Length; i++) Metal[i] = metal[i] + (shone[i] - metal[i]) * (float)k;
            for (int i = 0; i < 18; i++) Now[i] = Sign.Mix(was[i], Part(seven[i / 3], i % 3), k);
            Leaf = Sign.Mix(leaf, Tone.Strong ? 0 : leafy[tone], k);
            Two = Sign.Mix(two, tone == 1 ? 1 : 0, k);
            return true;
        }

        static double Part(int colour, int which) { return colour >> 16 - 8 * which & 255; }

        // what of the look is the same for every colour: how much of each of the six there is at each place
        static float[] shares;

        static void Shine(int[] six, byte[] to)
        {
            if (shares == null) shares = Shares();
            for (int k = 0; k < 3; k++)
            {
                float a = (float)Part(six[0], k), b = (float)Part(six[1], k), c = (float)Part(six[2], k), d = (float)Part(six[3], k),
                    e = (float)Part(six[4], k), f = (float)Part(six[5], k);
                for (int i = 0, o = 0; i < M * M; i++, o += 6) to[i * 3 + k] = (byte)(shares[o] * a + shares[o + 1] * b + shares[o + 2] * c
                    + shares[o + 3] * d + shares[o + 4] * e + shares[o + 5] * f + .01f);
            }
        }

        static float[] Shares()
        {
            var made = new float[M * M * 6];
            var c = new double[6];
            double half = M / 2 - 1;
            for (int j = 0; j < M; j++) for (int i = 0; i < M; i++)
            {
                double x = (i - half) / half, y = (half - j) / half, d = Math.Sqrt(x * x + y * y);
                if (d > 1) { x /= d; y /= d; d = 1; }
                double z = Math.Sqrt(Math.Max(0, 1 - d * d)), ax = 2 * z * x, ay = 2 * z * y, ry = ay * .42 - ax * .91,
                    side = Sign.Ease((ry + .75) / 1.6);
                Array.Clear(c, 0, 6);
                if (side < .5) { c[3] = 1 - side * 2; c[2] = side * 2; } else { c[2] = 2 - side * 2; c[1] = side * 2 - 1; }
                To(c, 4, .55 * Sign.Ease((-ry - .35) * 1.6));
                To(c, 0, Sign.Ease((.55 - Math.Sqrt((ax + .45) * (ax + .45) + (ay - .5) * (ay - .5))) * 3));
                To(c, y > 0 ? 0 : 5, .5 * Math.Pow(1 - z, 3.2));
                To(c, 3, .55 * Math.Pow(d, 14));
                for (int k = 0; k < 6; k++) made[(j * M + i) * 6 + k] = (float)c[k];
            }
            return made;
        }

        static void To(double[] c, int which, double much) { for (int k = 0; k < 6; k++) c[k] *= 1 - much; c[which] += much; }

        // ---- what metal mirrors: a photo studio, once, as brightness only

        static float[] studio, haze;

        /// The same for a thin line: there a pixel sees a large part of the studio, and a sharp picture of it would break into dots.
        public static int Haze(double a, double b)
        {
            if (haze == null) Lamps();
            return (int)haze[(int)(N / 2 + b * (N / 2 - 2)) * N + (int)(N / 2 + a * (N / 2 - 2))];
        }

        /// a, b: the mirrored direction, folded flat, from -1 to 1. Which kind of bright is there.
        public static int Studio(double a, double b)
        {
            if (studio == null) Lamps();
            double x = Sign.Cl(N / 2 - .5 + a * (N / 2 - 2), 0, N - 2), y = Sign.Cl(N / 2 - .5 - b * (N / 2 - 2), 0, N - 2);
            int i = (int)x, j = (int)y, k = j * N + i;
            double f = x - i, v = y - j;
            return (int)((studio[k] * (1 - f) + studio[k + 1] * f) * (1 - v) + (studio[k + N] * (1 - f) + studio[k + N + 1] * f) * v);
        }

        /// A large lamp up on the left, a narrow one on the right, a dark horizon, a floor that throws some light back.
        static void Lamps()
        {
            float[] made = new float[N * N], soft = new float[N * N];
            for (int j = 0; j < N; j++) for (int i = 0; i < N; i++)
            {
                double a = (i - N / 2 + .5) / (N / 2 - 2), b = (N / 2 - j - .5) / (N / 2 - 2), d = Math.Sqrt(a * a + b * b);
                if (d > .999) { a *= .999 / d; b *= .999 / d; }
                double c = Math.Sqrt(1 - a * a - b * b), x = 2 * c * a, y = 2 * c * b, z = 2 * c * c - 1, dark = (y + .1 - .12 * x) / .13,
                    v = y > 0 ? .5 + .3 * Sign.Ease(y * 1.1) : .4 - .2 * Sign.Ease(-y * 2.2) + .3 * Sign.Ease((-y - .55) * 2.2);
                v -= .27 * Math.Exp(-dark * dark) * (.45 + .55 * Sign.Ease(z + .7));
                v += .95 * Lamp(x, y, z, -.62, .8, .75, .42, .3, .16, .14) + .5 * Lamp(x, y, z, 1.05, .12, .42, .13, .75, .18, .1) + .32
                    * Lamp(x, y, z, -.55, -.95, .5, .5, .1, .3, .08) + .22 * Sign.Ease((-z - .35) * 1.4);
                made[j * N + i] = (float)v;
            }
            for (int j = 0; j < N; j++) for (int i = 0; i < N; i++)
            {
                double a = 0;
                int n = 0;
                for (int v = Math.Max(j % 3, j - Blur); v <= Math.Min(N - 1, j + Blur); v += 3) for (int u = Math.Max(i % 3, i - Blur);
                    u <= Math.Min(N - 1, i + Blur); u += 3) { a += made[v * N + u]; n++; }
                soft[j * N + i] = (float)(Sign.Cl(a / n / Brightest) * (Steps - 1));
            }
            for (int i = 0; i < made.Length; i++) made[i] = (float)(Sign.Cl(made[i] / Brightest) * (Steps - 1));
            studio = made;
            haze = soft;
        }

        static double Lamp(double x, double y, double z, double X, double Y, double Z, double wide, double high, double soft, double r)
        {
            double l = Math.Sqrt(X * X + Y * Y + Z * Z);
            X /= l; Y /= l; Z /= l;
            double along = x * X + y * Y + z * Z;
            if (along <= .05) return 0;
            double s = Math.Sqrt(X * X + Z * Z), a = Math.Abs((x * Z - z * X) / s / along) - wide + r,
                b = Math.Abs((-x * Y * X / s + y * s - z * Y * Z / s) / along) - high + r, p = Math.Max(a, 0), q = Math.Max(b, 0);
            return Sign.Ease(.5 - (Math.Sqrt(p * p + q * q) + Math.Min(Math.Max(a, b), 0) - r) / soft);
        }
    }

    /// Pixels that GDI+ can draw: colour times cover in each.
    sealed class Pixels : IDisposable
    {
        public int[] All = new int[0];
        public int W, H;
        GCHandle held;
        Bitmap picture;

        /// As large as this, and empty. The memory is kept when it is large enough.
        public void Size(int w, int h)
        {
            if (w != W || h != H)
            {
                if (picture != null) picture.Dispose();
                if (All.Length < w * h)
                {
                    if (held.IsAllocated) held.Free();
                    held = GCHandle.Alloc(All = new int[W == 0 ? w * h : w * h * 3 / 2], GCHandleType.Pinned);
                }
                picture = new Bitmap(W = w, H = h, w * 4, PixelFormat.Format32bppPArgb, held.AddrOfPinnedObject());
            }
            Array.Clear(All, 0, w * h);
        }

        public void Put(Graphics g, int x, int y)
        {
            InterpolationMode how = g.InterpolationMode;
            PixelOffsetMode where = g.PixelOffsetMode;
            g.InterpolationMode = InterpolationMode.NearestNeighbor;
            g.PixelOffsetMode = PixelOffsetMode.Half;
            g.DrawImage(picture, new Rectangle(x, y, W, H), 0, 0, W, H, GraphicsUnit.Pixel);
            g.InterpolationMode = how;
            g.PixelOffsetMode = where;
        }

        public void Dispose()
        {
            if (picture != null) picture.Dispose();
            if (held.IsAllocated) held.Free();
            picture = null;
            All = new int[0];
            W = H = 0;
        }
    }
}
