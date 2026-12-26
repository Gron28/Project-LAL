// Reads the letters in pictures and in the pages of a PDF, with what every Windows 10 and 11 brings along: Windows.Media.Ocr and Windows.Data.Pdf.
// A program of its own, beside the screen helper: a picture from anywhere may break it, and nothing else, and its memory is free again at once.
//
//     reader FILE FIRST LAST LANGUAGE TIMES    or “-” instead of FILE for a picture or PDF on standard input
//
// It writes one JSON object per line: {"pages": 3, "languages": ["en-US", "es-MX"]}, then one for each page, or {"error": "damaged", "detail": …}.
// A page is read up to four TIMES, in other languages and sizes, because Windows does not say how sure it is. air/scans.py compares what was read.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using Windows.Data.Pdf;
using Windows.Foundation;
using Windows.Globalization;
using Windows.Graphics.Imaging;
using Windows.Media.Ocr;
using Windows.Storage.Streams;

namespace Air
{
    /// A grey picture, one byte for each pixel.
    class Sheet
    {
        public readonly int Width, Height;
        public readonly byte[] Pixels;
        public Sheet(int width, int height, byte[] pixels = null) { Width = width; Height = height; Pixels = pixels ?? new byte[width * height]; }
    }

    /// Where a picture that was turned and enlarged has its pixels from.
    class Way
    {
        public double Angle, Scale;         // degrees, clockwise
        public int FromWidth, FromHeight, Width, Height;

        public Way(Sheet from, double angle, double scale)
        {
            Angle = angle; Scale = scale; FromWidth = from.Width; FromHeight = from.Height;
            double turn = angle * Math.PI / 180, cos = Math.Abs(Math.Cos(turn)), sin = Math.Abs(Math.Sin(turn));
            Width = Math.Max(1, (int)Math.Round((from.Width * cos + from.Height * sin) * scale));
            Height = Math.Max(1, (int)Math.Round((from.Width * sin + from.Height * cos) * scale));
        }

        /// The place in the first picture.
        public void Back(double x, double y, out double u, out double v)
        {
            double turn = Angle * Math.PI / 180, cos = Math.Cos(turn), sin = Math.Sin(turn);
            x = (x - Width / 2.0) / Scale;
            y = (y - Height / 2.0) / Scale;
            u = x * cos + y * sin + FromWidth / 2.0;
            v = -x * sin + y * cos + FromHeight / 2.0;
        }
    }

    static class Reader
    {
        const double Most = 14e6;           // pixels of a picture at work: an A4 page with 300 dots per inch has 9 million
        const int Steps = 48;               // so many fields of light across a picture
        static readonly JavaScriptSerializer json = new JavaScriptSerializer { MaxJsonLength = int.MaxValue };

        [DllImport("kernel32.dll")]
        static extern bool TerminateProcess(IntPtr process, uint code);

        static void Main(string[] args)
        {
            int code = Work(args);
            // The PDF part of Windows takes up to twenty seconds to say goodbye, and nothing is left to be done.
            TerminateProcess(new IntPtr(-1), (uint)code);
        }

        static int Work(string[] args)
        {
            Console.OutputEncoding = new UTF8Encoding(false);
            try
            {
                var languages = OcrEngine.AvailableRecognizerLanguages.ToList();
                if (languages.Count == 0) return Fail("no language", "");
                if (args.Length < 5) { Say(new Dictionary<string, object> { { "languages", languages.Select(l => l.LanguageTag).ToArray() } }); return 0; }
                string wanted = args[3];
                int many = int.Parse(args[4]);
                // The wanted one first; one of each kind is enough, and more than three only cost time.
                languages = languages.GroupBy(l => l.LanguageTag.Split('-')[0]).Select(g => g.First())
                    .OrderByDescending(l => l.LanguageTag.StartsWith(wanted, StringComparison.OrdinalIgnoreCase))
                    .ThenByDescending(l => l.LanguageTag.StartsWith("en") || l.LanguageTag.StartsWith("es")).Take(3).ToList();
                byte[] body = args[0] == "-" ? All(Console.OpenStandardInput()) : File.ReadAllBytes(args[0]);
                int first = int.Parse(args[1]), last = int.Parse(args[2]);
                bool pdf = Encoding.ASCII.GetString(body, 0, Math.Min(1024, body.Length)).Contains("%PDF");
                InMemoryRandomAccessStream stream = Stream(body);
                body = null;
                PdfDocument document = pdf ? Wait(PdfDocument.LoadFromStreamAsync(stream)) : null;
                BitmapDecoder decoder = pdf ? null : Wait(BitmapDecoder.CreateAsync(stream));
                int count = pdf ? (int)document.PageCount : (int)decoder.FrameCount;
                Say(new Dictionary<string, object> { { "pages", count }, { "languages", languages.Select(l => l.LanguageTag).ToArray() } });
                List<OcrEngine> engines = languages.Select(OcrEngine.TryCreateFromLanguage).Where(e => e != null).ToList();
                for (int i = first; i <= Math.Min(last, count); i++)
                {
                    double shown;           // pixels of the sheet for one of the picture
                    Sheet sheet = pdf ? Page(document, (uint)(i - 1), out shown) : Frame(Wait(decoder.GetFrameAsync((uint)(i - 1))), out shown);
                    Say(Read(sheet, engines, i, shown, many));
                }
                return 0;
            }
            catch (Exception e)
            {
                while (e is AggregateException && e.InnerException != null) e = e.InnerException;
                uint code = unchecked((uint)Marshal.GetHRForException(e));
                return Fail(code == 0x8007052B ? "password" : e is IOException || e is UnauthorizedAccessException ? "blocked"
                    : code == 0x88982F50 || code == 0xC00D5212 ? "unknown" : "damaged", e.Message);
            }
        }

        static int Fail(string kind, string detail)
        {
            Say(new Dictionary<string, object> { { "error", kind }, { "detail", detail.Trim() } });
            return 1;
        }

        static void Say(object data) { Console.Out.WriteLine(json.Serialize(data)); Console.Out.Flush(); }

        // Windows -----------------------------------------------------------------------------------------------------------------

        static T Wait<T>(IAsyncOperation<T> job)
        {
            while (job.Status == AsyncStatus.Started) Thread.Sleep(1);
            return job.GetResults();
        }

        static byte[] All(Stream input) { using (var all = new MemoryStream()) { input.CopyTo(all); return all.ToArray(); } }

        static IBuffer Buffer(byte[] bytes) { using (var writer = new DataWriter()) { writer.WriteBytes(bytes); return writer.DetachBuffer(); } }

        static InMemoryRandomAccessStream Stream(byte[] bytes)
        {
            var stream = new InMemoryRandomAccessStream();
            IAsyncOperationWithProgress<uint, uint> job = stream.WriteAsync(Buffer(bytes));
            while (job.Status == AsyncStatus.Started) Thread.Sleep(1);
            job.GetResults();
            stream.Seek(0);
            return stream;
        }

        static Sheet Page(PdfDocument document, uint number, out double shown)
        {
            using (PdfPage page = document.GetPage(number))
            using (var stream = new InMemoryRandomAccessStream())
            {
                // 200 dots per inch; its size is told in 96ths of an inch. A page that is a photo has a strange size.
                double width = page.Size.Width, height = page.Size.Height, scale = 200 / 96.0;
                scale = Math.Min(scale * Math.Max(1, 700 / Math.Min(width, height)), Math.Sqrt(Most / 2 / (width * height)));
                shown = scale;
                IAsyncAction job = page.RenderToStreamAsync(stream, new PdfPageRenderOptions { DestinationWidth = (uint)Math.Max(1, width * scale) });
                while (job.Status == AsyncStatus.Started) Thread.Sleep(1);
                job.GetResults();
                stream.Seek(0);
                double same;
                return Frame(Wait(Wait(BitmapDecoder.CreateAsync(stream)).GetFrameAsync(0)), out same);
            }
        }

        static Sheet Frame(BitmapFrame frame, out double shown)
        {
            double width = frame.PixelWidth, height = frame.PixelHeight;
            shown = Math.Min(1, Math.Sqrt(Most / (width * height)));
            var smaller = new BitmapTransform { InterpolationMode = BitmapInterpolationMode.Fant, ScaledWidth = (uint)Math.Max(1, width * shown),
                ScaledHeight = (uint)Math.Max(1, height * shown) };
            byte[] data = Wait(frame.GetPixelDataAsync(BitmapPixelFormat.Bgra8, BitmapAlphaMode.Straight, smaller,
                ExifOrientationMode.RespectExifOrientation, ColorManagementMode.DoNotColorManage)).DetachPixelData();
            bool lies = frame.OrientedPixelWidth != frame.PixelWidth;
            var sheet = new Sheet((int)(lies ? smaller.ScaledHeight : smaller.ScaledWidth), (int)(lies ? smaller.ScaledWidth : smaller.ScaledHeight));
            Parallel.For(0, sheet.Height, y =>
            {
                for (int i = y * sheet.Width, end = i + sheet.Width; i < end; i++)
                {
                    int alpha = data[i * 4 + 3], grey = (data[i * 4] * 29 + data[i * 4 + 1] * 150 + data[i * 4 + 2] * 77) >> 8;
                    sheet.Pixels[i] = (byte)(grey + (255 - grey) * (255 - alpha) / 255);        // what can be seen through stands on white
                }
            });
            return sheet;
        }

        static OcrResult Ask(OcrEngine engine, Sheet sheet)
        {
            using (var picture = SoftwareBitmap.CreateCopyFromBuffer(Buffer(sheet.Pixels), BitmapPixelFormat.Gray8, sheet.Width, sheet.Height))
                return Wait(engine.RecognizeAsync(picture));
        }

        // Reading -----------------------------------------------------------------------------------------------------------------

        static object Read(Sheet raw, List<OcrEngine> engines, int number, double shown, int many)
        {
            bool clear, _;
            Sheet even = Even(raw, false, out clear);
            double angle = Skew(even), scale = Fit(raw, Math.Max(raw.Width, raw.Height) < 1200 ? 2 : 1);
            Way way = new Way(even, -angle, scale);
            OcrResult best = Ask(engines[0], Turned(even, way));
            double good, worth = Worth(best, out good);
            // A page that lies on its side or stands on its head says next to nothing, or nonsense. An empty one stays as it is.
            if (worth < 0.72)
                foreach (int quarter in new[] { 90, 270, 180 })
                {
                    double other = quarter == 180 ? angle : Skew(Turned(even, new Way(even, quarter, 1)));
                    var turned = new Way(even, quarter - other, scale);
                    OcrResult read = Ask(engines[0], Turned(even, turned));
                    double more, now = Worth(read, out more);
                    if (more * now <= good * worth + 8) continue;
                    worth = now; good = more; best = read; way = turned;
                }
            // Small letters are enlarged, and enormous ones made smaller.
            List<double> heights = best.Lines.SelectMany(l => l.Words).Select(w => w.BoundingRect.Height).OrderBy(h => h).ToList();
            double tall = heights.Count > 0 ? heights[heights.Count / 2] / way.Scale : 20;
            double right = Math.Max(0.4, Math.Min(4, 24 / Math.Max(4, tall)));
            var passes = new List<object>();
            if (many == 1) passes.Add(new Dictionary<string, object> { { "language", engines[0].RecognizerLanguage.LanguageTag }, { "lines", Lines(best, way, shown) } });
            // The same letters in several sizes, evened more and less, for each language: a mistake seldom comes back in all of them. A clean sheet is
            // read best as it is.
            if (clear && tall < 13) raw = Darker(raw);
            Sheet main = clear ? raw : even, second = many < 3 || clear ? even : Even(raw, true, out _);
            var ways = new[] { Tuple.Create(main, 0.95), Tuple.Create(main, 1.25), Tuple.Create(second, 0.8), Tuple.Create(main, 0.75) };
            for (int i = 0; many > 1 && i < Math.Min(ways.Length, many); i++)
            {
                var one = new Way(ways[i].Item1, way.Angle, Fit(raw, ways[i].Item2 * right));
                OcrEngine engine = engines[i % engines.Count];
                passes.Add(new Dictionary<string, object> { { "language", engine.RecognizerLanguage.LanguageTag },
                    { "lines", Lines(Ask(engine, Turned(ways[i].Item1, one)), one, shown) } });
            }
            return new Dictionary<string, object> { { "page", number }, { "size", new[] { raw.Width / shown, raw.Height / shown } },
                { "turned", Math.Round(way.Angle, 1) }, { "tall", Math.Round(tall / shown, 1) }, { "worth", Math.Round(worth, 2) }, { "passes", passes } };
        }

        /// [[x, y, width, height, word], …] for each line. The places are those on the sheet that stands upright, in pixels of the picture.
        static object Lines(OcrResult read, Way way, double shown)
        {
            double by = way.Scale * shown;
            return read.Lines.Select(line => line.Words.Select(delegate(OcrWord word)
            {
                Rect box = word.BoundingRect;
                double x = box.X / by, y = box.Y / by;
                if (Math.Abs(way.Angle) < 0.05) { way.Back(box.X, box.Y, out x, out y); x /= shown; y /= shown; }
                return new object[] { Math.Round(x, 1), Math.Round(y, 1), Math.Round(box.Width / by, 1), Math.Round(box.Height / by, 1), word.Text };
            }).ToArray()).ToArray();
        }

        /// How much of what was read looks like words, from 0 to 1, and how many letters that are: a page upside down gives short pieces, signs and letters without a vowel.
        static double Worth(OcrResult read, out double good)
        {
            double all = 0;
            good = 0;
            foreach (OcrWord word in read.Lines.SelectMany(l => l.Words))
            {
                string text = word.Text.Trim('.', ',', ':', ';', '(', ')', '-', '"', '¿', '?', '!', '¡');
                all += word.Text.Length;
                bool number = text.Any(char.IsDigit) && text.All(c => char.IsDigit(c) || ".,/-:$€£%".IndexOf(c) >= 0);
                bool letters = text.All(char.IsLetter) && text.Length > 1 && text.Skip(1).All(char.IsLower) | text.All(char.IsUpper)
                    && text.ToLowerInvariant().Normalize(NormalizationForm.FormD).IndexOfAny("aeiouy".ToCharArray()) >= 0;
                if (number || letters && text.Length > 2) good += word.Text.Length;
                else if (letters) good += word.Text.Length * 0.7;
            }
            return all < 12 ? 0 : good / all;
        }

        /// As near to a scale as the memory and Windows allow.
        static double Fit(Sheet sheet, double scale)
        {
            double longest = Math.Max(sheet.Width, sheet.Height) * 1.1;
            return Math.Min(Math.Min(scale, OcrEngine.MaxImageDimension / longest), Math.Sqrt(Most * 1.5 / ((double)sheet.Width * sheet.Height)));
        }

        // Pictures ----------------------------------------------------------------------------------------------------------------

        /// The same light everywhere: shadows, a dark room, grey paper and the grain of a bad camera go, and pale letters become dark. Light letters on
        /// dark become dark ones on light.
        static Sheet Even(Sheet from, bool hard, out bool clear, bool again = false)
        {
            int field = Math.Max(8, Math.Max(from.Width, from.Height) / Steps), columns = from.Width / field + 2, rows = from.Height / field + 2;
            var light = new double[rows, columns];
            var inks = new List<double>();
            var grains = new List<double>();
            int upside = 0, told = 0;
            for (int r = 0; r < rows; r++)
                for (int c = 0; c < columns; c++)
                {
                    // Two fields around the point, so that a thick letter does not fill them.
                    var count = new int[256];
                    int all = 0;
                    for (int y = Math.Max(0, (r - 1) * field); y < Math.Min(from.Height, (r + 1) * field); y += 2)
                        for (int x = Math.Max(0, (c - 1) * field); x < Math.Min(from.Width, (c + 1) * field); x += 2) { count[from.Pixels[y * from.Width + x]]++; all++; }
                    if (all == 0) { light[r, c] = -1; continue; }
                    int low = Share(count, all, 0.02), middle = Share(count, all, 0.5), high = Share(count, all, 0.98);
                    if (high - low > 40) { told++; if (middle - low < high - middle) upside++; }
                    light[r, c] = Math.Max(1, Share(count, all, 0.65));
                    inks.Add(low / light[r, c]);
                    grains.Add((Share(count, all, 0.84) - middle) / light[r, c]);
                }
            if (!again && told > 0 && upside > told * 0.6)
            {
                var other = new Sheet(from.Width, from.Height);
                for (int i = 0; i < other.Pixels.Length; i++) other.Pixels[i] = (byte)(255 - from.Pixels[i]);
                return Even(other, hard, out clear, true);
            }
            inks.Sort();
            grains.Sort();
            // How dark the ink is beside its paper, and how much the paper itself wavers.
            double black = inks.Count == 0 ? 0 : Math.Min(0.8, inks[inks.Count / 20]), grain = grains.Count == 0 ? 0 : grains[grains.Count / 2] / (1 - black);
            clear = !again && grain < 0.02 && black < 0.4;
            Sheet calm = grain > 0.03 ? Calm(from) : from;
            // What is a little darker than the paper is grain, or the edge of a pale letter: the more it wavers, the more of it becomes white.
            double white = black + (1 - black) * (Math.Max(0.76, Math.Min(0.92, 1 - 1.3 * grain)) - (hard ? 0.08 : 0));
            var sheet = new Sheet(from.Width, from.Height);
            Parallel.For(0, from.Height, y =>
            {
                int r = y / field;
                double down = (double)(y % field) / field;
                for (int x = 0; x < from.Width; x++)
                {
                    int c = x / field;
                    double across = (double)(x % field) / field;
                    double paper = Mix(Mix(At(light, r, c), At(light, r, c + 1), across), Mix(At(light, r + 1, c), At(light, r + 1, c + 1), across), down);
                    double share = (calm.Pixels[y * from.Width + x] / paper - black) / (white - black);
                    sheet.Pixels[y * from.Width + x] = (byte)(255 * Math.Max(0, Math.Min(1, share)));
                }
            });
            return sheet;
        }

        /// Thin strokes of small print become as black as thick ones: an 8 that is half grey looks like an S or a 5.
        static Sheet Darker(Sheet from)
        {
            var to = new Sheet(from.Width, from.Height);
            for (int i = 0; i < to.Pixels.Length; i++) to.Pixels[i] = (byte)(from.Pixels[i] * from.Pixels[i] / 255);
            return to;
        }

        /// The mean of nine pixels, the middle one counted most.
        static Sheet Calm(Sheet from)
        {
            var to = new Sheet(from.Width, from.Height, (byte[])from.Pixels.Clone());
            byte[] p = from.Pixels;
            int w = from.Width;
            Parallel.For(1, from.Height - 1, y =>
            {
                for (int i = y * w + 1, end = i + w - 2; i < end; i++)
                    to.Pixels[i] = (byte)((p[i - w - 1] + p[i - w + 1] + p[i + w - 1] + p[i + w + 1] + 2 * (p[i - w] + p[i - 1] + p[i + 1] + p[i + w]) + 4 * p[i] + 8) >> 4);
            });
            return to;
        }

        static double Mix(double a, double b, double share) { return a + (b - a) * share; }

        static double At(double[,] light, int r, int c)
        {
            while (light[r, c] < 0 && (r > 0 || c > 0)) { if (r > 0) r--; if (c > 0) c--; }
            return light[r, c];
        }

        static int Share(int[] count, int all, double part)
        {
            int sum = 0, value = 0;
            while (value < 255 && (sum += count[value]) < all * part) value++;
            return value;
        }

        /// By how many degrees the lines go down to the right: where the rows of dark and light are most unlike each other.
        static double Skew(Sheet sheet)
        {
            // The dark points of a small picture are enough.
            int step = Math.Max(1, Math.Max(sheet.Width, sheet.Height) / 1100);
            var xs = new List<float>();
            var ys = new List<float>();
            for (int y = 0; y + step <= sheet.Height; y += step)
                for (int x = 0; x + step <= sheet.Width; x += step)
                {
                    int sum = 0;
                    for (int v = y; v < y + step; v++) for (int u = x; u < x + step; u++) sum += sheet.Pixels[v * sheet.Width + u];
                    if (sum < 150 * step * step) { xs.Add((float)x / step); ys.Add((float)y / step); }
                }
            if (xs.Count < 200 || xs.Count > 400000) return 0;
            int size = (sheet.Width + sheet.Height) / step * 2 + 4;
            Func<double, double> clear = delegate(double degrees)
            {
                var rows = new int[size];
                double slope = Math.Tan(degrees * Math.PI / 180);
                for (int i = 0; i < xs.Count; i++) rows[(int)(ys[i] - xs[i] * slope + size / 2)]++;
                double sum = 0;
                for (int i = 1; i < size; i++) { double d = rows[i] - rows[i - 1]; sum += d * d; }
                return sum;
            };
            double best = 0, most = clear(0) * 1.02;        // straight, unless another angle is really better
            var tries = new double[121];
            Parallel.For(0, 121, i => tries[i] = clear((i - 60) * 0.5));
            for (int i = 0; i < 121; i++) if (tries[i] > most) { most = tries[i]; best = (i - 60) * 0.5; }
            for (double near = best - 0.4; near < best + 0.41; near += 0.1) { double now = clear(near); if (now > most) { most = now; best = near; } }
            return best;
        }

        static Sheet Turned(Sheet from, Way way)
        {
            if (way.Angle == 0 && way.Scale == 1) return from;
            var to = new Sheet(way.Width, way.Height);
            // Without a gap between the points when it becomes smaller: the mean of several of them.
            int several = way.Scale < 0.7 ? 2 : 1;
            double u0, v0, u1, v1;
            way.Back(0, 0, out u0, out v0);
            way.Back(1, 0, out u1, out v1);
            double across = u1 - u0, down = v1 - v0;        // from one point of a row to the next
            Parallel.For(0, to.Height, y =>
            {
                var sums = new float[to.Width];
                for (int part = 0; part < several * several; part++)
                {
                    double u, v;
                    way.Back((part % several + 0.5) / several, y + (part / several + 0.5) / several, out u, out v);
                    for (int x = 0; x < sums.Length; x++) sums[x] += Point(from, u - 0.5 + x * across, v - 0.5 + x * down);
                }
                for (int x = 0, at = y * to.Width; x < sums.Length; x++) to.Pixels[at + x] = (byte)Math.Max(0, Math.Min(255, sums[x] / (several * several) + 0.5f));
            });
            return to;
        }

        /// Between the pixels, with the sixteen around it: letters that are enlarged keep their edges.
        static float Point(Sheet from, double u, double v)
        {
            int x = (int)Math.Floor(u), y = (int)Math.Floor(v);
            if (x < 1 || y < 1 || x > from.Width - 3 || y > from.Height - 3) return 255;     // the very edge of a picture says nothing
            float a = (float)(u - x), b = (float)(v - y);
            float a0 = ((-0.5f * a + 1) * a - 0.5f) * a, a1 = (1.5f * a - 2.5f) * a * a + 1, a2 = ((-1.5f * a + 2) * a + 0.5f) * a, a3 = (0.5f * a - 0.5f) * a * a;
            float b0 = ((-0.5f * b + 1) * b - 0.5f) * b, b1 = (1.5f * b - 2.5f) * b * b + 1, b2 = ((-1.5f * b + 2) * b + 0.5f) * b, b3 = (0.5f * b - 0.5f) * b * b;
            byte[] p = from.Pixels;
            int w = from.Width, i = y * w + x, h = i - w, j = i + w, k = j + w;
            return b0 * (a0 * p[h - 1] + a1 * p[h] + a2 * p[h + 1] + a3 * p[h + 2]) + b1 * (a0 * p[i - 1] + a1 * p[i] + a2 * p[i + 1] + a3 * p[i + 2])
                + b2 * (a0 * p[j - 1] + a1 * p[j] + a2 * p[j + 1] + a3 * p[j + 2]) + b3 * (a0 * p[k - 1] + a1 * p[k] + a2 * p[k + 1] + a3 * p[k + 2]);
        }
    }
}
