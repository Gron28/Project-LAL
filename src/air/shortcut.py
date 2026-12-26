"""The entry “LAL Air” on the desktop: a double click opens the window of the call, without a console window.

put() writes it and remove() takes it away again. Both return one sentence. Another file of that name is never replaced and never removed.

at_login() writes the same entry where the system looks for what it starts after its owner has logged in: in the folder “Startup” of Windows, where
the Task Manager shows it and can switch it off, or in “autostart” on Linux. Only call.py does that, after its owner has agreed.
"""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys

from .basics import Trouble
from .places import known_folder

HERE = Path(__file__).resolve().parent
LOGIN = "lal-air-login"                     # Python keeps this word for call.run, which knows by it that nobody has clicked
MARK = "Opens a call with LAL Air."         # stands in our own entries, so that they are known again
TEXTS = {
    "put": ("“LAL Air” is on the desktop. A double click opens the call.",
            "“LAL Air” está en el escritorio. Con doble clic se abre la llamada."),
    "gone": ("“LAL Air” is no longer on the desktop.", "“LAL Air” ya no está en el escritorio."),
    "none": ("There is no entry of LAL Air on the desktop.", "En el escritorio no hay ninguna entrada de LAL Air."),
    "other": ("Another file there is called “{}”, so nothing was changed.",
              "Ahí hay otro archivo que se llama “{}”, así que no se cambió nada."),
    "other fix": ("Rename that file and try again.", "Cambiale el nombre a ese archivo y probá de nuevo."),
    "folder": ("There is no desktop folder at {}.", "No hay ninguna carpeta de escritorio en {}."),
    "failed": ("The entry could not be written: {}", "La entrada no se pudo escribir: {}"),
}


def put(what="call", folder=None, lang="en"):
    """`what` is the word that `air` is started with. `folder` is another place than the desktop, for tests."""
    path = _place(folder, lang)
    if path.exists() and not _ours(path):
        raise _trouble("other", lang, path.name)
    program, arguments = _start(what)
    try:
        if sys.platform == "win32":
            _link(path, program, arguments)
        else:
            text = _entry([program, *arguments])
            menu = _menu()
            menu.parent.mkdir(parents=True, exist_ok=True)
            for place in (menu, path):
                place.write_text(text, encoding="utf-8", newline="\n")
                place.chmod(0o755)
            _trust(path)
    except OSError as error:
        raise _trouble("failed", lang, error.strerror or error) from error
    return TEXTS["put"][lang == "es"]


def menu(home=None):
    """The entry in the menu of programs, for the LAL Air whose package lies in the folder `home`. Another one of that name stays as it is."""
    path = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/LAL Air.lnk" if sys.platform == "win32" else _menu()
    if path.exists() and not _ours(path):
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    program, arguments = _start("call", home)
    if sys.platform == "win32":
        _link(path, program, arguments, home)
    else:
        path.write_text(_entry([program, *arguments], home), encoding="utf-8", newline="\n")
        path.chmod(0o755)


def there(folder=None):
    """Whether something stands in its place already, ours or not."""
    return _place(folder, "en").exists()


def remove(folder=None, lang="en"):
    path = _place(folder, lang)
    entries = [path] if sys.platform == "win32" else [path, _menu()]
    ours = [entry for entry in entries if entry.exists() and _ours(entry)]
    try:
        for entry in ours:
            entry.unlink()
    except OSError as error:
        raise _trouble("failed", lang, error.strerror or error) from error
    return TEXTS["gone" if ours else "none"][lang == "es"]


def at_login(on, folder=None, lang="en"):
    """Whether the system opens the call after its owner has logged in. `folder` is another place than that of the system, for tests."""
    path = _login() if folder is None else Path(folder)
    path = path / ("LAL Air.lnk" if sys.platform == "win32" else "lal-air.desktop")
    if path.exists() and not _ours(path):
        if not on:
            return
        raise _trouble("other", lang, path.name)
    program, arguments = _start("call")
    arguments = ["-X", LOGIN, *arguments]
    try:
        if not on:
            path.unlink(missing_ok=True)
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            _link(path, program, arguments)
        else:
            path.write_text(_entry([program, *arguments]), encoding="utf-8", newline="\n")
    except OSError as error:
        raise _trouble("failed", lang, error.strerror or error) from error


def _login():
    if sys.platform != "win32":
        return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart"
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
        return Path(os.path.expandvars(winreg.QueryValueEx(key, "Startup")[0]))


def _trouble(which, lang, *parts):
    return Trouble(TEXTS[which][lang == "es"].format(*parts), TEXTS.get(which + " fix", ("", ""))[lang == "es"])


def _place(folder, lang):
    folder = Path(folder or known_folder("desktop"))
    if not folder.is_dir():
        raise _trouble("folder", lang, folder)
    return folder / ("LAL Air.lnk" if sys.platform == "win32" else "lal-air.desktop")


def _start(what, home=None):
    """The program and what it is started with. src/start.py when LAL Air runs from its folder, else the module that was installed."""
    program = Path(sys.executable)
    quiet = program.with_name("pythonw.exe")            # the Python for programs with windows of their own opens no console
    if sys.platform == "win32" and quiet.exists():
        program = quiet
    start = (home or HERE).parent / "start.py"
    # Beside an installed package lies whatever else was installed, so the file is looked at.
    try:
        ours = start.read_text(encoding="utf-8").startswith('"""Starts LAL Air')
    except (OSError, UnicodeDecodeError):
        ours = False
    return str(program), [str(start), what] if ours else ["-m", "air", what]


def _ours(path):
    try:
        return _read(path)["description"] == MARK if sys.platform == "win32" else f"\nX-LAL-Air={MARK}\n" in path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False


# Windows: a .lnk file is written by the shell itself, through its interfaces ShellLink and PersistFile -----------------------------------------

def _shell(job):
    """Calls job(call), where call(number, *arguments) asks the shell link, and call(number, *arguments, file=True) its file."""
    import ctypes
    from ctypes import wintypes
    ole = ctypes.WinDLL("ole32")
    pointer, short = ctypes.c_void_p, ctypes.HRESULT

    def name(text):
        found = (ctypes.c_byte * 16)()
        ole.CLSIDFromString(ctypes.c_wchar_p(text), found)
        return found

    def ask(thing, number, *arguments):
        """The function of this number in an interface."""
        table = ctypes.cast(ctypes.cast(thing, ctypes.POINTER(pointer))[0], ctypes.POINTER(pointer))
        kinds = [ctypes.c_wchar_p if isinstance(a, str) else ctypes.c_int if isinstance(a, int) else pointer for a in arguments]
        return ctypes.WINFUNCTYPE(short, pointer, *kinds)(table[number])(thing, *arguments)
    ole.CoInitializeEx.argtypes = [pointer, wintypes.DWORD]
    began = ole.CoInitializeEx(None, 2) >= 0            # it may be running already, in the other way, which is as good
    link, file = pointer(), pointer()
    create = ole.CoCreateInstance
    create.restype, create.argtypes = short, [pointer, pointer, wintypes.DWORD, pointer, pointer]
    try:
        create(name("{00021401-0000-0000-C000-000000000046}"), None, 1, name("{000214F9-0000-0000-C000-000000000046}"), ctypes.byref(link))
        ask(link, 0, name("{0000010b-0000-0000-C000-000000000046}"), ctypes.byref(file))
        return job(lambda number, *arguments, of_file=False: ask(file if of_file else link, number, *arguments))
    finally:
        for thing in (file, link):
            if thing:
                release = ctypes.cast(ctypes.cast(thing, ctypes.POINTER(pointer))[0], ctypes.POINTER(pointer))[2]
                ctypes.WINFUNCTYPE(wintypes.ULONG, pointer)(release)(thing)
        if began:
            ole.CoUninitialize()


def _link(path, program, arguments, home=None):
    def write(call):
        call(20, program)                                       # SetPath
        call(11, subprocess.list2cmdline(arguments))            # SetArguments
        call(9, str(Path.home()))                               # SetWorkingDirectory
        call(7, MARK)                                           # SetDescription: Windows shows it when the mouse rests on the entry
        call(17, str((home or HERE) / "icon" / "lal-air.ico"), 0)         # SetIconLocation
        call(15, 1 if program.lower().endswith("pythonw.exe") else 7)       # SetShowCmd: a console that has to be there begins minimised
        call(6, str(path), 1, of_file=True)                     # Save
    _shell(write)
    _fresh(path, (home or HERE) / "icon" / "lal-air.ico")


def _fresh(link, icon):
    """Windows keeps the pictures that it has seen. This tells it that this one has changed, and only this one: told that all may have changed
    (SHCNE_ASSOCCHANGED), it takes every icon off the desktop for a moment."""
    import ctypes

    class Seen(ctypes.Structure):
        _fields_ = [("icon", ctypes.c_void_p), ("number", ctypes.c_int), ("kind", ctypes.c_uint), ("name", ctypes.c_wchar * 260),
                    ("type", ctypes.c_wchar * 80)]
    shell, ole, seen = ctypes.windll.shell32, ctypes.windll.ole32, Seen()
    began = ole.CoInitialize(None) >= 0
    try:
        if shell.SHGetFileInfoW(ctypes.c_wchar_p(str(link)), 0, ctypes.byref(seen), ctypes.sizeof(seen), 0x4000):
            shell.SHUpdateImageW(ctypes.c_wchar_p(str(icon)), 0, 0, seen.number)
        shell.SHChangeNotify(0x2000, 0x5, ctypes.c_wchar_p(str(link)), None)            # this item, given by its path
    finally:
        if began:
            ole.CoUninitialize()


def _read(path):
    """What an entry of Windows says: its program, its arguments, its description, its icon and its folder."""
    import ctypes

    def read(call):
        call(5, str(path), 0, of_file=True)                     # Load
        found, text, number = {}, ctypes.create_unicode_buffer(2048), ctypes.c_int()
        for key, which, more in (("program", 3, (None, 4)), ("arguments", 10, ()), ("description", 6, ()), ("folder", 8, ())):
            call(which, ctypes.cast(text, ctypes.c_void_p), 2048, *more)
            found[key] = text.value
        call(16, ctypes.cast(text, ctypes.c_void_p), 2048, ctypes.byref(number))
        return {**found, "icon": text.value}
    return _shell(read)


# Linux: a .desktop file on the desktop and one for the menu ------------------------------------------------------------------------------------

def _menu():
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "applications" / "lal-air.desktop"


def _entry(command, home=None):
    def quoted(word):
        """As the rules for desktop entries want it: once for the command line, once for the file, and % stands for itself only when doubled."""
        for sign in '\\"`$':
            word = word.replace(sign, "\\" + sign)
        return '"' + word.replace("\\", "\\\\").replace("%", "%%") + '"'
    return (f"[Desktop Entry]\nType=Application\nName=LAL Air\nComment=Talk to LAL Air\nComment[es]=Hablar con LAL Air\n"
            f"Exec={' '.join(map(quoted, command))}\nPath={Path.home()}\nIcon={(home or HERE) / 'icon' / 'lal-air.png'}\nTerminal=false\n"
            f"Categories=Utility;\nX-LAL-Air={MARK}\n")


def _trust(path):
    """GNOME and Xfce ask before they start an entry from the desktop unless it is marked. Without gio, or on another desktop, nothing is needed."""
    gio = shutil.which("gio")
    if not gio:
        return
    import hashlib
    for key, value in (("trusted", "true"), ("xfce-exe-checksum", hashlib.sha256(path.read_bytes()).hexdigest())):
        subprocess.run([gio, "set", "-t", "string", str(path), f"metadata::{key}", value], capture_output=True, stdin=subprocess.DEVNULL, timeout=10)
