// How the owner wants LAL Air to look: two colours, how shiny, lively and soft its sign is, and how large the bar is. Every yellow and every green
// in the window of a call is made here from the two colours. What needs the owner, is done, was stopped or has failed keeps its own colour.
using System;
using System.Drawing;

namespace Air
{
    static class Taste
    {
        // Yellow with a touch of green, until the owner picks something else. A hue is 0 to 360, a strength 0 to 1.
        static double hue = 55, strength = 0.88, second = 97, secondStrength = 0.585;

        /// 0 is a plain colour and 1 metal; how much it moves, 0.4 to 1.6; how round its corners are, 0 to 1. They are for sign.cs.
        public static double Shine { get; private set; }
        public static double Lively { get; private set; }
        public static double Soft { get; private set; }
        /// How large the bar is, 0.8 to 1.4. With 1 it is 40 pixels high on a screen without scaling.
        public static double Size { get; private set; }

        public static Color Main { get; private set; }
        public static Color Touch { get; private set; }
        /// The main colour is so close to orange that a question would not stand out in it. Then questions are blue. The yellow of LAL Air
        /// is 25 degrees away, which is far enough.
        public static bool Blue { get; private set; }

        static Taste() { Is(hue, strength, second, secondStrength, 0, 1, 0.35, 1); }

        /// Another taste. Call.Dress shows it at once.
        public static void Is(double hue, double strength, double second, double secondStrength,
                              double shine, double lively, double soft, double size)
        {
            Taste.hue = (hue % 360 + 360) % 360;
            Taste.second = (second % 360 + 360) % 360;
            Taste.strength = Within(strength, 0, 1);
            Taste.secondStrength = Within(secondStrength, 0, 1);
            Shine = Within(shine, 0, 1);
            Lively = Within(lively, 0.4, 1.6);
            Soft = Within(soft, 0, 1);
            Size = Within(size, 0.8, 1.4);
            Main = Of(Taste.hue, Taste.strength, 0.82 + 0.135 * Taste.strength);
            Touch = Of(Taste.second, Taste.secondStrength, 0.545 + 0.075 * Taste.secondStrength);
            Blue = Taste.strength > 0.4 && Math.Abs((Taste.hue - 30 + 540) % 360 - 180) < 20;
        }

        /// The numbers of the taste that is worn now, in the order in which Is takes them.
        public static double[] Now { get { return new[] { hue, strength, second, secondStrength, Shine, Lively, Soft, Size }; } }

        public static void Is(double[] all) { if (all.Length == 8) Is(all[0], all[1], all[2], all[3], all[4], all[5], all[6], all[7]); }

        /// The main colour runs into the second one: that is the light in the edge of the bar, and what is switched on.
        public static Color On() { return Color.FromArgb(255, Color.FromArgb(Tuned.Colours(1, Main, Touch)[3])); }

        static double Within(double value, double least, double most) { return Math.Max(least, Math.Min(most, value)); }

        /// A colour with this hue and strength, as bright as `value`, 0 to 1.
        public static Color Of(double hue, double strength, double value)
        {
            Func<double, int> part = n =>
            {
                double k = (n + hue / 60) % 6;
                return (int)Math.Round(255 * value * (1 - strength * Math.Max(0, Math.Min(1, Math.Min(k, 4 - k)))));
            };
            return Color.FromArgb(part(5), part(3), part(1));
        }

        /// Darker below 1, and lighter above.
        public static Color Times(Color c, double much)
        {
            Func<int, int> part = x => (int)Math.Min(255, Math.Round(x * much));
            return Color.FromArgb(part(c.R), part(c.G), part(c.B));
        }

        /// The same colour with less grey in it. A grey stays grey.
        public static Color Strong(Color c)
        {
            int most = Math.Max(c.R, Math.Max(c.G, c.B));
            Func<int, int> part = x => (int)Math.Max(0, Math.Round(most - (most - x) * 1.2));
            return Color.FromArgb(part(c.R), part(c.G), part(c.B));
        }

        /// So much of the way to white.
        public static Color Pale(Color c, double part) { return Tone.Mix(c, Color.White, part); }

        /// Black or white letters, whichever can be read better on this colour.
        public static Color On(Color ground, Color dark)
        {
            Func<Color, double> light = c => Linear(c.R) * 0.2126 + Linear(c.G) * 0.7152 + Linear(c.B) * 0.0722;
            double here = light(ground) + 0.05;
            return here / (light(dark) + 0.05) >= 1.05 / here ? dark : Color.White;
        }

        static double Linear(int part) { return part <= 10 ? part / 3294.6 : Math.Pow((part / 255.0 + 0.055) / 1.055, 2.4); }
    }
}
