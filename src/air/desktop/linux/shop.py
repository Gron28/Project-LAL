"""The programs on this computer, as its menu lists them; starting them; opening files and addresses."""
import itertools
import os
from pathlib import Path
import re

from gi.repository import Gio, GLib

from base import Refused, clean
from x11 import here

# What people call a program besides its name: a category of the menu, or names of program files; the words; and a kind of file or address,
# whose usual program is meant when there are several.
MEANS = (
    ("Calculator", "calculator, calculadora", ""),
    ("TextEditor", "text editor, notepad, bloc de notas, editor de texto", "text/plain"),
    ("FileManager", "files, file manager, file explorer, folders, archivos, explorador de archivos, gestor de archivos, carpetas", "inode/directory"),
    ("WebBrowser", "browser, web browser, internet, navegador", "x-scheme-handler/https"),
    ("Email", "mail, e-mail, email, correo", "x-scheme-handler/mailto"),
    ("WordProcessor", "word processor, word, procesador de textos", "application/vnd.oasis.opendocument.text"),
    ("Spreadsheet", "spreadsheet, excel, hoja de calculo, planilla", "application/vnd.oasis.opendocument.spreadsheet"),
    ("Presentation", "presentation, powerpoint, slides, presentacion, diapositivas", "application/vnd.oasis.opendocument.presentation"),
    ("TerminalEmulator", "terminal, console, command line, consola", ""),
    ("Calendar", "calendar, calendario", "text/calendar"),
    ("gnome-control-center cosmic-settings xfce4-settings-manager systemsettings systemsettings5 cinnamon-settings mate-control-center lxqt-config",
     "settings, configuracion, ajustes", ""),
    ("gnome-system-monitor xfce4-taskmanager plasma-systemmonitor ksysguard mate-system-monitor lxqt-task-manager",
     "task manager, system monitor, administrador de tareas, monitor del sistema", ""),
    ("cheese snapshot guvcview kamoso", "camera, camara", ""),
    ("eog loupe gwenview ristretto xviewer eom cosmic-image-viewer", "photos, pictures, image viewer, fotos, imagenes, visor de imagenes",
     "image/jpeg"),
    ("evince okular atril xreader papers", "pdf viewer, document viewer, visor de documentos, visor de pdf", "application/pdf"),
    ("gnome-clocks kclock", "clock, alarm, timer, reloj, alarma, temporizador", ""),
    ("gnome-software io.elementary.appcenter cosmic-store plasma-discover snap-store mintinstall", "store, app store, tienda", ""),
    ("gnome-screenshot flameshot spectacle ksnip xfce4-screenshooter cosmic-screenshot mate-screenshot",
     "screenshot, captura de pantalla, recortes", ""),
    ("rhythmbox amberol gnome-music elisa clementine lollypop audacious", "music player, music, reproductor de musica, musica", "audio/mpeg"),
    ("totem vlc celluloid mpv showtime dragon parole haruna cosmic-player", "video player, media player, reproductor de video, reproductor",
     "video/mp4"),
    ("code codium", "code editor, vs code, vscode", ""),
)
UNWANTED = re.compile(r"^(?:uninstall|desinstalar|remove)\b|"
                      r"\b(?:readme|manual|documentation|release notes|licen[sc]e|website|web site|help file|faqs?)\b", re.I)
# Programs that only start others. Their name says nothing about what was started.
STARTERS = re.compile(r"^(?:env|sh|bash|flatpak|snap|bwrap|gjs(?:-console)?|python[\d.]*|perl|ruby|node|java|mono|electron\d*|systemd-run|pkexec|"
                      r"sudo|exec)$")
# These show the text of web pages to others only when they are told so from the start.
CHROMIUM = re.compile(r"\b(?:google-chrome|chrome|chromium|brave|microsoft-edge|vivaldi|opera)\b", re.I)
count, names, found = itertools.count(1), {}, {}


class Asked(Gio.AppLaunchContext):
    """Tells a new program that the owner has just asked for it. Otherwise the window manager may open its window behind the others."""

    def do_get_startup_notify_id(self, info, files):
        return f"lal-air-{os.getpid()}-{next(count)}_TIME{here().now()}"


# The list ----------------------------------------------------------------------------------------------------------------------

def program(info):
    """The name of its file, or "" when it is started by another program."""
    file = Path(info.get_executable() or "").name
    return "" if STARTERS.match(file) else file


def kinds(info):
    return [part for part in (info.get_categories() or "").split(";") if part]


def usual(kind):
    """The program that the owner uses for a kind of file or address."""
    info = Gio.AppInfo.get_default_for_type(kind, False) if kind else None
    return info.get_id() if info else None


def other_names(info):
    """What it is called in English and in Spanish, and what kind of program it says it is."""
    entry, told = GLib.KeyFile(), []
    try:
        entry.load_from_file(info.get_filename(), GLib.KeyFileFlags.KEEP_TRANSLATIONS)
        there = set(entry.get_keys("Desktop Entry")[0])
        told = [entry.get_string("Desktop Entry", key) for key in ("Name", "Name[es]", "GenericName", "GenericName[es]") if key in there]
    except (GLib.Error, TypeError):
        pass        # it disappeared, or it is no file
    return told


def meant(infos):
    """{id: the words for it}. The words of one kind go to the usual program for it, or to all when none of them is the usual one."""
    words = {}
    for sort, said, kind in MEANS:
        same = [info for info in infos if sort in kinds(info) or program(info) in sort.split()]
        first = [info for info in same if len(same) > 1 and info.get_id() == usual(kind)]
        for info in first or same:
            words.setdefault(info.get_id(), []).append(said)
    return words


def apps(_=None):
    infos = [info for info in Gio.AppInfo.get_all() if info.get_id()]
    shown = [info for info in infos if info.should_show() and not UNWANTED.search(info.get_display_name() or "")]
    words = meant(shown)
    found.update({info.get_id(): info for info in shown})
    remember(sorted(infos, key=lambda info: not info.should_show()))
    listed = []
    for info in shown:
        name = clean(info.get_display_name())
        hints = [clean(text).replace(",", " ") for text in (program(info), *other_names(info))] + words.get(info.get_id(), [])
        listed.append({"name": name, "key": info.get_id(), "hint": ", ".join(dict.fromkeys(h for h in hints if h and h != name))})
    return {"apps": listed}


# Whose window is it ----------------------------------------------------------------------------------------------------------

def remember(infos):
    """How the windows of each program name themselves. What a program says itself about that counts before what its files are called."""
    ways = (lambda info: info.get_startup_wm_class(), lambda info: info.get_id().removesuffix(".desktop"),
            lambda info: info.get_id().removesuffix(".desktop").rpartition(".")[2], program)
    fresh = {}
    for way in ways:
        for info in infos:
            # Terminals go by the name of their file, because it is unmistakable. Many are just called “Terminal” or “Console”.
            name = program(info) if "TerminalEmulator" in kinds(info) and program(info) else clean(info.get_display_name())
            word = (way(info) or "").lower()
            if word and name:
                fresh.setdefault(word, name)
    names.update(fresh)


def file_of(pid):
    """The name of the program file that a process runs."""
    try:
        return Path(os.readlink(f"/proc/{int(pid)}/exe").removesuffix(" (deleted)")).name if pid else ""
    except OSError:
        return ""


def called(name, pid):
    """The name of the program that a window belongs to. `name` is what the window says about itself, in two parts."""
    if not names:
        remember([info for info in Gio.AppInfo.get_all() if info.get_id()])
    parts, file = [part for part in name.split("\0") if part][::-1], file_of(pid)
    known = next((names[part.lower()] for part in (*parts, file) if part.lower() in names), "")
    return known or (file if file and not STARTERS.match(file) else next(iter(parts), ""))


# Starting ----------------------------------------------------------------------------------------------------------------------

def open_program(q):
    key = str(q.get("key") or "")
    if key not in found:
        apps()
    if key not in found:
        raise Refused("gone", f"There is no program “{q.get('name') or key}” on this computer.")
    start(found[key], [], q.get("name") or found[key].get_display_name())


def open_file(q):
    path = str(q.get("path") or "")
    web, mail = re.match(r"(?i)https?://|mailto:", path), path[:7].lower() == "mailto:"
    if web:
        address, name, info = path, path, Gio.AppInfo.get_default_for_uri_scheme("mailto" if mail else "https")
        info = info or None if mail else info or next((info for info in Gio.AppInfo.get_all() if "WebBrowser" in kinds(info) and info.should_show()), None)
    else:
        if not os.path.exists(path):
            raise Refused("gone", f"There is no file or folder “{path}”.")
        file, name = Gio.File.new_for_path(path), os.path.basename(path.rstrip("/")) or path
        address = file.get_uri()
        try:
            info = file.query_default_handler(None)
        except GLib.Error:
            info = None
    if not info:
        raise Refused("failed", f"There is no {'mail program' if mail else 'web browser'} on this computer." if web else f"This computer has no program that opens “{name}”.")
    start(info, [address], name)


def start(info, addresses, name):
    command, way = info.get_commandline() or "", GLib.SpawnFlags
    way = way.SEARCH_PATH | way.STDOUT_TO_DEV_NULL | way.STDERR_TO_DEV_NULL     # what it writes belongs neither to our answers nor to our log
    try:
        if CHROMIUM.search(command) and "--force-renderer-accessibility" not in command:
            info = Gio.AppInfo.create_from_commandline(f"{command} --force-renderer-accessibility", name, Gio.AppInfoCreateFlags.SUPPORTS_URIS)
        info.launch_uris_as_manager(addresses, Asked() if os.environ.get("DISPLAY") else None, way, None, None, None, None)
    except GLib.Error as error:
        raise Refused("failed", f"“{name}” could not be started: {error.message}") from error
