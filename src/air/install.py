"""Installs the LAL Air that this file belongs to, for its owner alone and without a question. Another program shows it, such as LAL.

    python src/start.py install --what     one line of JSON: what would be done. It changes nothing.
        {"version", "to", "open": whether Air is open now, "waits": whether a new version waits for its next start, "here": the version that is
         installed, or "", "parts": [{"name", "mb": how much still has to come, or its size when it is here, "here", "why"}]}
    python src/start.py install            does it, with one line for each step, {"say", "done", "all"} in MB or files, and at the end
        {"ok": true, "version", "waits"} and exit code 0, or {"trouble": one sentence for the owner} and exit code 1
    --parts FOLDER     looks there first for what would otherwise be downloaded: the packages, or the files out of them, under any name
    --lang es          the sentences in Spanish

In a terminal it writes the same for people. Whatever goes wrong, the Air that was there before goes on working: the new one is built and tried beside
it, and takes its place in the last step. While Air is open that step waits: then “waits” is true, and the next start of Air does it. The one before
stays there as “LAL Air (before 1.0)”. Parts that are here, whole, are not fetched again, and what an interruption left is continued.
"""
from __future__ import annotations

import argparse
from contextlib import suppress
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import threading

from .basics import VERSION, Stopped, Trouble
from .store import held, home, patiently
from .voice.better import Voices
from .voice.kit import Kit, digest

HERE = Path(__file__).resolve().parent
WINDOWS = sys.platform == "win32"
MB = 1_000_000
ROOM = 300 * MB                 # that stays free on the disk
SWAPS = 10                      # seconds for the last step: a virus scanner looks at new files and holds them for a moment
READY = "ready"                 # this file in the folder of a new version says that it is whole and was tried; start.py looks for it, too
LAUNCHER = "air.cmd" if WINDOWS else "air"
OURS = "LAL Air"                # stands in the command that was written by LAL Air

SAYS = {
    "program": ("The program, the air command, and a start menu entry.", "El programa, el comando air y una entrada en el menú de programas."),
    "screen helper": ("Lets Air see and use the screen. It is built on this computer.",
                      "Ve y usa la pantalla. Se crea en esta computadora a partir de su código."),
    "speech library": ("Runs the speech recognition and the voices.", "Hace funcionar el reconocimiento y las voces."),
    "speech recognition": ("Understands English and Spanish. Your voice stays on this computer.",
                           "Te escucha, en inglés y en español. Lo que decís no sale de esta computadora."),
    "voices": ("One for English and one for Spanish. They run on this computer.", "Una para inglés y una para español. Hablan en esta computadora."),
    "Claude Code here": ("The AI behind Air. It uses your own Claude plan.", "Piensa por Air, con tu propio plan."),
    "Claude Code": ("The AI behind Air. It uses your own Claude plan. Get it from claude.com/claude-code, open a terminal, type claude, and sign in.",
                    "Piensa por Air, con tu propio plan. Bajalo de claude.com/claude-code, abrí una terminal, escribí claude e iniciá sesión."),
    "copy": ("Copying files", "Copiando archivos"),
    "helper": ("Preparing screen access", "Preparando el acceso a la pantalla"),
    "try": ("Testing the new version", "Probando la versión nueva"),
    "hear": ("Downloading speech recognition", "Descargando el reconocimiento de voz"),
    "speak": ("Downloading voices", "Descargando las voces"),
    "unpack": ("Unpacking voices", "Descomprimiendo las voces"),
    "swap": ("Finishing", "Terminando"),
    "ready": ("Air {version} is installed.", "Air {version} está instalado."),
    "waits": ("Air {version} is ready. Close Air and open it again to use it.", "Air {version} está listo. Cerrá Air y abrilo de nuevo para usarlo."),
    "itself": ("This is the installed Air itself. A new version is installed from its own folder.",
               "Este es el propio Air instalado. Una versión nueva se instala desde su carpeta."),
    "room": ("There is not enough room on the disk: {size} GB have to be free.", "No hay lugar en el disco: tiene que haber {size} GB libres."),
    "unreachable": ("The download did not work, because the internet could not be reached. Try again: it goes on where it stopped.",
                    "La descarga no funcionó, porque no hay conexión a internet. Probá de nuevo: sigue donde quedó."),
    "damaged": ("A download arrived damaged several times. Try again later.", "Una descarga llegó dañada varias veces. Probá más tarde."),
    "full": ("The disk is full. Make room and try again.", "El disco está lleno. Hacé lugar y probá de nuevo."),
    "computer": ("There is no speech recognition for this kind of computer.", "No hay reconocimiento de voz para este tipo de computadora."),
    "starts": ("The new version did not start here, so nothing was changed: {why}", "La versión nueva no arrancó acá, así que no se cambió nada: {why}"),
    "busy": ("Something still uses the folder {folder}. Close it, or restart the computer, and try again.",
             "Algo todavía usa la carpeta {folder}. Cerralo o reiniciá la computadora, y probá de nuevo."),
    "wrong": ("The installation did not work: {why}", "La instalación no funcionó: {why}"),
    "stopped": ("The installation was stopped. Nothing was changed.", "La instalación se detuvo. No se cambió nada."),
    "Air is here": ("Air {here} is installed now.", "Ahora está instalado Air {here}."),
    "makes": ("Air {version} goes to {to}", "Air {version} va a {to}"),
    "is here": ("ready", "ya está"),
    "missing": ("missing", "falta"),
}


class Say:
    def __init__(self, lang):
        self.lang = lang

    def __call__(self, key, **parts):
        return SAYS[key][self.lang == "es"].format(**parts)


def where():
    """The folder of the installed program."""
    if WINDOWS:
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Programs" / "LAL Air"
    return Path.home() / ".local" / "lib" / "lal-air"


def version_in(program):
    """The version of the Air in this folder, or ""."""
    try:
        found = re.search(r'^VERSION = "([^"]+)"', (program / "src" / "air" / "basics.py").read_text(encoding="utf-8"), re.M)
    except (OSError, UnicodeDecodeError):
        return ""
    return found[1] if found else ""


# Whether it is open -----------------------------------------------------------------------------------------------------------------------------

def is_open(program, but=()):
    """The call holds a file as long as it runs. A terminal and the request bar do not, so the running programs are looked at as well, except those
    with the numbers `but`."""
    lock = home() / "call.lock"
    if lock.exists():
        with open(lock, "ab") as file:
            if not held(file):
                return True
    start = os.path.normcase(program / "src" / "start.py")
    return any(start in os.path.normcase(line) for number, line in commands() if number not in but)


def commands():
    """The number of each program of this owner, and with what it was started."""
    if WINDOWS:
        yield from _windows_commands()
        return
    for path in Path("/proc").glob("[0-9]*/cmdline"):
        with suppress(OSError):
            yield int(path.parent.name), path.read_bytes().replace(b"\0", b" ").decode("utf-8", "replace")


def _windows_commands():
    import ctypes
    from ctypes import wintypes
    kernel, system = ctypes.WinDLL("kernel32"), ctypes.WinDLL("ntdll")
    kernel.OpenProcess.restype, kernel.OpenProcess.argtypes = wintypes.HANDLE, [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    system.NtQueryInformationProcess.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.ULONG, ctypes.POINTER(wintypes.ULONG)]
    numbers, used = (wintypes.DWORD * 8192)(), wintypes.DWORD()
    if not kernel.K32EnumProcesses(numbers, ctypes.sizeof(numbers), ctypes.byref(used)):
        return
    for number in numbers[:used.value // 4]:
        handle = kernel.OpenProcess(0x1000, False, number)          # it may be asked what it is, and nothing more
        if not handle:
            continue
        try:
            text, length = ctypes.create_string_buffer(70_000), wintypes.ULONG()
            if system.NtQueryInformationProcess(handle, 60, text, len(text), ctypes.byref(length)) == 0:        # its command line
                # The answer begins with its length in bytes and a pointer to the letters, which follow in the same place.
                begins = ctypes.cast(ctypes.addressof(text) + ctypes.sizeof(ctypes.c_void_p), ctypes.POINTER(ctypes.c_void_p))[0]
                if begins:
                    yield number, ctypes.wstring_at(begins, int.from_bytes(text.raw[:2], "little") // 2)
        finally:
            kernel.CloseHandle(handle)


# What there is to do ----------------------------------------------------------------------------------------------------------------------------

def files():
    """What belongs to the program: (where it lies here, its path in the folder of the program)."""
    root = HERE.parent.parent
    yield root / LAUNCHER, Path(LAUNCHER)
    yield HERE.parent / "start.py", Path("src", "start.py")
    for path in sorted(HERE.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            yield path, Path("src", "air") / path.relative_to(HERE)


def kits():
    folder = home() / "voice"
    return Kit(folder), Voices(folder)


def plan(say):
    from .claude import program as claude
    program, (hearing, speaking) = where(), kits()
    here = version_in(program)
    parts = [("program", sum(path.stat().st_size for path, _ in files()), here == VERSION)]
    if WINDOWS:
        parts.append(("screen helper", 0, _helper_is_there()))
    if hearing.fits:
        library, *model = hearing.pieces()
        parts.append(("speech library", library.size, hearing.good(library)))
        lacks = [piece for piece in model if not hearing.good(piece)]
        parts.append(("speech recognition", sum(piece.size for piece in lacks or model), not lacks))
        voices = speaking.pieces()[1:]
        lacks = [piece for piece in speaking.missing() if piece in voices]
        parts.append(("voices", sum(piece.size for piece in lacks or voices), not lacks))
    parts.append(("Claude Code", 0, bool(claude())))
    return {"version": VERSION, "to": str(program), "open": is_open(program), "waits": (beside(program)[0] / READY).is_file(), "here": here,
            "parts": [{"name": name, "mb": round(size / MB), "here": there, "why": say(f"{name} here" if there and f"{name} here" in SAYS else name)}
                      for name, size, there in parts]}


def _helper_is_there():
    from .desktop.windows import name_of
    return (home() / "desk" / name_of()).exists()


# Doing it ---------------------------------------------------------------------------------------------------------------------------------------

def beside(program):
    """The folders of the new one, until it takes its place, and of the old one, while it is taken away."""
    return [program.with_name(f"{program.name} ({word})") for word in ("new", "old")]


def install(say, tell, stop, shelf=None):
    """tell(sentence, done, all) hears every step. Whether the new one is in its place; False: it waits for the next start, because Air is open.
    Raises Trouble with one sentence."""
    program = where()
    fresh, aside = beside(program)
    if HERE.is_relative_to(program):
        raise Trouble(say("itself"))
    if aside.exists() and not program.exists():             # the computer went off between the two halves of the last step
        os.rename(aside, program)
    hearing, speaking = kits()
    if not hearing.fits:
        raise Trouble(say("computer"))
    _room(say, program, [hearing, speaking])
    try:
        _copy(fresh, lambda done, whole: tell(say("copy"), done, whole))
        if WINDOWS:
            tell(say("helper"), 0, 1)
            from .desktop.windows import build
            build(home() / "desk")
        tell(say("try"), 0, 1)
        _try(say, fresh)
        speaking.unpacks = lambda: tell(say("unpack"), 0, 1)
        for kit, what in ((hearing, "hear"), (speaking, "speak")):
            _get(say, kit, lambda done, whole, what=what: tell(say(what), done, whole), stop, shelf)
        if stop.is_set():
            raise Stopped()
        tell(say("swap"), 0, 1)
        if waits := is_open(program):
            (fresh / READY).touch()
        else:
            _swap(say, program, fresh, aside)
    except BaseException:
        shutil.rmtree(fresh, ignore_errors=True)
        raise
    if not waits:
        _entries(program)
    tell(say("swap"), 1, 1)
    return not waits


def finish(say, but):
    """The last step for a version that has waited. It runs out of the folder of that version, called by the start.py of the one before, which has
    loaded nothing yet and waits. `but`: the numbers of that program and of the one that started it."""
    program = where()
    fresh, aside = beside(program)
    if (fresh / READY).is_file() and not is_open(program, but):
        _swap(say, program, fresh, aside, 2)
        (program / READY).unlink(missing_ok=True)
        _entries(program)


def _room(say, program, wanted):
    """Whether everything fits. A package needs its place twice, until it is unpacked."""
    folder = program
    while not folder.exists():
        folder = folder.parent
    needs = ROOM + sum(2 * piece.size for piece in {piece.path: piece for kit in wanted for piece in kit.missing()}.values())
    if shutil.disk_usage(folder).free < needs:
        raise Trouble(say("room", size=round(needs / 1e9 + 0.05, 1)))


def _copy(to, progress):
    (to / READY).unlink(missing_ok=True)            # first of all, so that nobody takes half of it for a whole one
    shutil.rmtree(to, ignore_errors=True)
    every = list(files())
    for number, (path, name) in enumerate(every, 1):
        place, data = to / name, path.read_bytes()      # only what is in it: Windows would ask at every start whether something from the internet may run
        place.parent.mkdir(parents=True, exist_ok=True)
        place.write_bytes(data)
        if place.read_bytes() != data:
            raise OSError(f"{name} was not written whole")
        if number % 25 == 0 or number == len(every):
            progress(number, len(every))
    if not WINDOWS:
        (to / LAUNCHER).chmod(0o755)


def _try(say, program):
    """Everything that a call needs is loaded once out of the new folder. Nothing of it runs."""
    code = "import sys; sys.path.insert(0, sys.argv[1]); from air import basics, call; call.loaded(); print(basics.VERSION)"
    hidden = {"creationflags": subprocess.CREATE_NO_WINDOW} if WINDOWS else {}
    done = subprocess.run([sys.executable, "-I", "-c", code, str(program / "src")], stdin=subprocess.DEVNULL, capture_output=True, timeout=120, **hidden)
    if done.returncode or done.stdout.decode().strip() != VERSION:
        last = done.stderr.decode("utf-8", "replace").strip().splitlines()[-1:] or ["no answer"]
        raise Trouble(say("starts", why=last[0][:200]))


def _get(say, kit, progress, stop, shelf):
    """Gets what is missing or damaged of one kit, from the folder `shelf` when it is there."""
    if shelf:
        _from_shelf(kit, shelf)
    lacks = kit.missing(thorough=True)
    whole, shown = max(1, round(sum(piece.size for piece in lacks) / MB)), [-1]

    def heard(have):
        if (now := min(whole, round(have / MB))) != shown[0]:
            shown[0] = now
            progress(now, whole)
    if not lacks:
        progress(1, 1)
        return
    heard(0)
    try:
        kit.fetch(stop, heard)
    except OSError as problem:
        reason = str(problem)
        raise Trouble(say(reason) if reason in ("unreachable", "damaged", "full") else say("wrong", why=reason)) from problem
    heard(whole * MB)


def _from_shelf(kit, shelf):
    """What lies in that folder is known by its size and its SHA-256, whatever it is called. A package gets the place of a finished download."""
    sizes = {}
    for path in Path(shelf).rglob("*"):
        if path.is_file():
            sizes.setdefault(path.stat().st_size, []).append(path)

    def take(place, size, sha256):
        found = next((path for path in sizes.get(size, ()) if digest(path) == sha256), None)
        if found:
            place.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(found, place.with_name(place.name + ".new"))
            os.replace(place.with_name(place.name + ".new"), place)
    for path, size, sha256 in kit.files():
        if not (path.is_file() and path.stat().st_size == size):
            take(path, size, sha256)
    for piece in kit.missing():
        take(piece.part, piece.size, piece.sha256)


def _swap(say, program, fresh, aside, seconds=None):
    """The new one takes the place of the old one. When the second half does not work, the first one is taken back."""
    old, seconds = version_in(program), seconds or SWAPS
    try:
        shutil.rmtree(aside, ignore_errors=True)
        if program.exists():
            patiently(lambda: os.rename(program, aside), seconds)
        try:
            patiently(lambda: os.rename(fresh, program), seconds)
        except OSError:
            if aside.exists():
                patiently(lambda: os.rename(aside, program), seconds)
            raise
    except OSError as problem:
        raise Trouble(say("busy", folder=program)) from problem
    if not aside.exists():
        return
    with suppress(OSError):                                 # the new one works already, whatever becomes of the old one
        if old == VERSION:
            shutil.rmtree(aside)                            # the same once more
            return
        name, number = f"{program.name} (before {VERSION})", 1
        while (kept := program.with_name(name if number == 1 else f"{name} {number}")).exists():
            number += 1
        patiently(lambda: os.rename(aside, kept), seconds)


def _entries(program):
    """The command `air` and the entry in the menu. One of another program is left as it is, and Air works without them."""
    from . import shortcut
    if WINDOWS:
        command = program.parents[1] / "Microsoft" / "WindowsApps" / "air.cmd"          # in the search path of every Windows
        text = f'@"%LOCALAPPDATA%\\Programs\\{program.name}\\{LAUNCHER}" %*\r\n'
        with suppress(OSError):
            if not command.exists() or OURS in command.read_text(encoding="utf-8", errors="replace"):
                command.parent.mkdir(parents=True, exist_ok=True)
                command.write_bytes(text.encode("ascii"))
    else:
        command = Path.home() / ".local" / "bin" / "air"
        with suppress(OSError):
            if not os.path.lexists(command) or command.is_symlink() and os.readlink(command) == str(program / LAUNCHER):
                command.parent.mkdir(parents=True, exist_ok=True)
                command.unlink(missing_ok=True)
                command.symlink_to(program / LAUNCHER)
    with suppress(OSError, Trouble):
        shortcut.menu(program / "src" / "air")


# From outside -----------------------------------------------------------------------------------------------------------------------------------

def main(arguments):
    made = argparse.ArgumentParser(prog="start.py install", description="Installs LAL Air for you alone.")
    made.add_argument("--what", action="store_true", help="only tells what would be done")
    made.add_argument("--parts", metavar="FOLDER", help="where parts are looked for before they are downloaded")
    made.add_argument("--lang", choices=("en", "es"), default="en")
    made.add_argument("--finish", metavar="NUMBERS", help=argparse.SUPPRESS)
    options = made.parse_args(arguments)
    say, person, before = Say(options.lang), sys.stdout.isatty(), [""]
    if not person:
        sys.stdout.reconfigure(encoding="utf-8")

    def tell(sentence, done, whole):
        if not person:
            write({"say": sentence, "done": done, "all": whole})
        else:
            print("\r" * (sentence == before[0]) + "\n" * (sentence != before[0] != "") + f"  {sentence} … {done} / {whole}", end="", flush=True)
            before[0] = sentence

    try:
        if options.what:
            found = plan(say)
            print(_for_people(say, found)) if person else write(found)
            return 0
        if options.finish:
            finish(say, {int(number) for number in options.finish.split(",")})
            return 0
        waits = not install(say, tell, threading.Event(), options.parts)
    except Stopped:
        trouble = say("stopped")
    except KeyboardInterrupt:
        trouble = say("stopped")
    except Trouble as problem:
        trouble = " ".join(filter(None, (str(problem), problem.fix)))
    except (OSError, tarfile.TarError, subprocess.SubprocessError) as problem:
        trouble = say("wrong", why=getattr(problem, "strerror", "") or problem)
    else:
        print("\n" + say("waits" if waits else "ready", version=VERSION)) if person else write({"ok": True, "version": VERSION, "waits": waits})
        return 0
    print("\n" * bool(before[0]) + trouble, file=sys.stderr) if person else write({"trouble": trouble})
    return 1


def write(what):
    print(json.dumps(what, ensure_ascii=False), flush=True)


def _for_people(say, found):
    lines = [say("makes", version=found["version"], to=found["to"])]
    if found["here"]:
        lines.append(say("Air is here", here=found["here"]))
    lines += [f"  {part['name']}: {say('is here' if part['here'] else 'missing')}{', %d MB' % part['mb'] if part['mb'] else ''}. {part['why']}"
              for part in found["parts"]]
    return "\n".join(lines + [say("open")] * found["open"])
