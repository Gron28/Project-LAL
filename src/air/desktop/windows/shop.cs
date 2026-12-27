// The programs on this computer, as the Start menu lists them; starting them; opening files and addresses.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Web.Script.Serialization;
using Microsoft.Win32;

namespace Air
{
    static class Shop
    {
        public static string Folder = "";       // where the list is kept, because making it takes seconds
        static readonly object making = new object();
        static List<object> all;
        static string made = "";                // what the list was made from

        // What people call a program besides its name. The first word is a part of its file name or its number in the Start menu.
        static readonly string[] means =
        {
            "calculator|calculator, calculadora", "notepad|text editor, notepad, bloc de notas, editor de texto", "mspaint|paint, drawing, dibujo",
            "paint_|paint, drawing, dibujo", "explorer|files, file manager, folders, explorador de archivos, archivos, carpetas",
            "winword|word processor, procesador de textos", "excel|spreadsheet, hoja de calculo, planilla",
            "powerpnt|presentation, slides, presentacion, diapositivas", "windowsterminal|terminal, console, command line, consola",
            "taskmgr|task manager, administrador de tareas", "immersivecontrolpanel|settings, configuracion, ajustes",
            "controlpanel|control panel, panel de control", "windowscamera|camera, camara", "windows.photos|photos, pictures, fotos, imagenes",
            "windowsalarms|clock, alarm, timer, reloj, alarma, temporizador", "windowsstore|store, app store, tienda",
            "snippingtool|screenshot, captura de pantalla, recortes", "screensketch|screenshot, captura de pantalla, recortes",
            "stickynotes|sticky notes, notas", "zunemusic|media player, music player, reproductor", "vlc|video player, reproductor de video",
            "soundrecorder|sound recorder, voice recorder, grabadora", "windowscalendar|calendar, calendario", "code|code editor, vs code",
            "spotify|music, musica", "whatsapp|messages, chat, mensajes",
        };

        static readonly Regex unwanted = new Regex(@"^(?:uninstall|desinstalar|deinstall|remove)\b"
            + @"|\b(?:readme|manual|documentation|release notes|license|licence|website|web site|help file|faqs?)\b", RegexOptions.IgnoreCase);

        [DllImport("shlwapi.dll", CharSet = CharSet.Unicode)]
        static extern int AssocQueryStringW(uint how, uint what, string kind, string verb, StringBuilder found, ref uint size);
        [DllImport("user32.dll")] static extern bool AllowSetForegroundWindow(int process);

        // The list ---------------------------------------------------------------------------------------------------------------

        public static Answer List()
        {
            lock (making)
            {
                string now = State(), file = Path.Combine(Folder, "programs.json");
                var json = new JavaScriptSerializer { MaxJsonLength = int.MaxValue };
                if (made != now)
                    try
                    {
                        var kept = new Map(json.DeserializeObject(File.ReadAllText(file)));
                        if (kept.Text("from") == now) { all = kept.List("apps").ToList(); made = now; }
                    }
                    catch (Exception) { }       // it is made anew
                if (made != now)
                {
                    Exception problem = null;
                    Program.Start("programs", () => { try { Make(); } catch (Exception e) { problem = e; } }, ApartmentState.STA).Join();
                    if (problem != null) throw problem;
                    made = now;
                    if (Folder != "") File.WriteAllText(file, json.Serialize(new Answer { { "from", now }, { "apps", all } }));
                }
                return new Answer { { "apps", all } };
            }
        }

        /// What the list depends on: the shortcuts in the Start menu, the installed packages, the usual browser and mail program, the language, and
        /// this helper itself. It is seen in some milliseconds.
        static string State()
        {
            var parts = new List<string> { CultureInfo.CurrentUICulture.Name, Default("https"), Default("mailto") };
            parts.Add(typeof(Shop).Module.ModuleVersionId.ToString());
            try
            {
                foreach (var place in new[] { Environment.SpecialFolder.CommonPrograms, Environment.SpecialFolder.Programs })
                    foreach (FileInfo one in new DirectoryInfo(Environment.GetFolderPath(place)).GetFiles("*", SearchOption.AllDirectories))
                        parts.Add(one.FullName + one.LastWriteTimeUtc.Ticks);
                const string packages = @"Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\Repository\Packages";
                using (RegistryKey key = Registry.CurrentUser.OpenSubKey(packages)) parts.AddRange(key.GetSubKeyNames());
            }
            catch (Exception) { parts.Add(DateTime.Today.ToString("d")); }      // where not all of it can be seen, the list is made once a day
            return parts.Count + " " + string.Join("\n", parts).GetHashCode();
        }

        static void Make()
        {
            var found = new Dictionary<string, object>();
            string browser = Named(Default("https")), mail = Named(Default("mailto"));
            dynamic shell = Activator.CreateInstance(System.Type.GetTypeFromProgID("Shell.Application"));
            foreach (dynamic item in shell.NameSpace("shell:AppsFolder").Items())
            {
                string name = Desk.Clean(item.Name), key = (item.Path as string) ?? "",
                    target = (item.ExtendedProperty("System.Link.TargetParsingPath") as string) ?? "";
                bool page = Regex.IsMatch(key + "\n" + target, @"^https?:|\.(?:url|html?|txt|pdf|chm|rtf)$",
                    RegexOptions.Multiline | RegexOptions.IgnoreCase);
                if (name == "" || key == "" || found.ContainsKey(key) || unwanted.IsMatch(name) || page) continue;
                string file = Named(target != "" ? target : key.EndsWith(".exe", StringComparison.OrdinalIgnoreCase) ? key : ""),
                    about = (key + " " + file).ToLowerInvariant();
                var hints = new List<string> { file,
                    Regex.Replace(Regex.Match(key, @"^[^\\]*?([A-Za-z]+)_\w+!").Groups[1].Value, "(?<=[a-z])(?=[A-Z])", " ").ToLowerInvariant() };
                foreach (string line in means)
                    if (Regex.IsMatch(about, @"(?:^|[\\. _]|windows)" + Regex.Escape(line.Split('|')[0]))) hints.Add(line.Split('|')[1]);
                if (file != "" && file == browser) hints.Add("browser, web browser, internet, navegador");
                if (file != "" && file == mail && mail != browser) hints.Add("mail, e-mail, email, correo");
                found[key] = new Answer { { "name", name }, { "key", key }, { "hint", string.Join(", ", hints.Where(h => h != "").Distinct()) } };
            }
            all = found.Values.ToList();
        }

        static string Named(string path) { return Path.GetFileNameWithoutExtension(path).ToLowerInvariant(); }

        /// The program the owner uses for a kind of address.
        static string Default(string kind)
        {
            var path = new StringBuilder(1024);
            uint size = 1024;
            return AssocQueryStringW(0, 2, kind, "open", path, ref size) == 0 ? path.ToString() : "";
        }

        // Starting ---------------------------------------------------------------------------------------------------------------

        public static Answer Open(Map q)
        {
            Start("shell:AppsFolder\\" + q.Text("key"), q.Text("name"), "");
            return null;
        }

        public static Answer OpenFile(Map q)
        {
            string path = q.Text("path");
            bool web = Regex.IsMatch(path, "^(https?://|mailto:)", RegexOptions.IgnoreCase), folder = !web && Directory.Exists(path);
            if (!web && !folder && !File.Exists(path)) throw new Refused("gone", "There is no file or folder “" + path + "”.");
            Start(path, web ? path : Path.GetFileName(path.TrimEnd('\\', '/')), web || folder ? "" : Path.GetDirectoryName(path));
            return null;
        }

        static void Start(string what, string name, string folder)
        {
            Hand.TakeTurn();
            AllowSetForegroundWindow(-1);       // the window that opens may come to the front
            Exception problem = Hand.Wait(() => Process.Start(new ProcessStartInfo(what) { UseShellExecute = true, WorkingDirectory = folder }),
                15000, null, ApartmentState.STA);
            if (problem != null) throw new Refused("failed", "“" + name + "” could not be started: " + problem.Message);
        }
    }
}
