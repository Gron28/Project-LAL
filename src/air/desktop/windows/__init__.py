"""The screen helper for Windows: a small C# program. Nobody has to download it, because every Windows brings a compiler along."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import subprocess

from ...basics import Trouble
from ..link import Link

HERE = Path(__file__).resolve().parent
OPTIONS = ["-nologo", "-codepage:65001", "-optimize+", "-target:winexe", "-platform:anycpu", "-r:System.Drawing.dll", "-r:System.Windows.Forms.dll",
           "-r:System.Web.Extensions.dll", "-r:Microsoft.CSharp.dll"]
# What Windows says when it does not let a program start, in words that help.
BLOCKED = {1260: "A rule of the administrator of this computer", 4551: "Smart App Control, a protection of Windows,",
           225: "The virus scanner", 5: "Windows"}
TRUST = "Windows Security shows it in its protection history. If you trust LAL Air, allow it there."


def compilers():
    frames = Path(os.environ.get("SystemRoot", "C:/Windows")) / "Microsoft.NET"
    return [frames / name / "v4.0.30319" / "csc.exe" for name in ("Framework64", "FrameworkArm64", "Framework")]


def reader(folder):
    """The path of the program that reads the letters in pictures. It is a program of its own, so that a computer without this part of Windows, or a
    broken picture, takes nothing else down."""
    compiler, parts = next((path for path in compilers() if path.exists()), None), Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32/WinMetadata"
    if not compiler or not (parts / "Windows.Media.winmd").exists():
        raise Trouble("This Windows brings no reader for pictures along.")
    needed = [compiler.parent / f"System.Runtime{name}.dll" for name in ("", ".InteropServices.WindowsRuntime", ".WindowsRuntime")]
    needed += [parts / f"Windows.{name}.winmd" for name in ("Foundation", "Media", "Graphics", "Storage", "Globalization", "Data")]
    return build(folder, "reader", HERE / "reader", ["-nologo", "-codepage:65001", "-optimize+", "-target:exe", "-platform:anycpu",
                                                     "-r:System.Web.Extensions.dll", *(f"-r:{path}" for path in needed)])


def headset(folder):
    """The path of the program that gets the buttons of a headset."""
    compiler = next((path for path in compilers() if path.exists()), None)
    parts = Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32/WinMetadata"
    if not compiler or not (parts / "Windows.Media.winmd").exists():
        raise Trouble("This Windows does not tell programs about the buttons of a headset.")
    needed = [compiler.parent / f"System.{name}.dll" for name in ("Runtime", "Runtime.InteropServices.WindowsRuntime", "Threading.Tasks")]
    needed += [parts / f"Windows.{name}.winmd" for name in ("Foundation", "Media", "Storage")]
    return build(folder, "headset", HERE / "headset", ["-nologo", "-codepage:65001", "-optimize+", "-target:exe", "-platform:anycpu",
                                                       "-r:System.Web.Extensions.dll", *(f"-r:{path}" for path in needed)])


def name_of(name="desk", home=None, options=OPTIONS):
    """The file name of a helper: it changes with its sources."""
    sources = [HERE / "desk.manifest", *sorted((home or HERE).glob("*.cs"))]
    return f"{name}-{hashlib.sha256(chr(0).join([*options, *(path.read_text(encoding='utf-8') for path in sources)]).encode()).hexdigest()[:12]}.exe"


def build(folder, name="desk", home=None, options=OPTIONS):
    """The path of the helper program. It is compiled once and used until its sources change."""
    folder, manifest, sources = Path(folder), HERE / "desk.manifest", sorted((home or HERE).glob("*.cs"))
    program = folder / name_of(name, home, options)
    if program.exists():
        return program
    compiler = next((path for path in compilers() if path.exists()), None)
    if not compiler:
        raise Trouble("The screen cannot be read here, because the .NET Framework 4 is missing. It is a part of Windows.",
                      "Turn on “.NET Framework 4.8 Advanced Services” under “Turn Windows features on or off”.")
    folder.mkdir(parents=True, exist_ok=True)
    fresh = folder / f"new-{name}-{os.getpid()}.exe"
    done = _run([compiler, *options, f"-win32manifest:{manifest}", f"-out:{fresh}", *sources])
    if done.returncode:
        raise Trouble("The screen helper could not be compiled: " + " ".join(done.stdout.decode(errors="replace").split())[:300], "air doctor")
    try:
        _run([fresh])       # nobody talks to it, so it only says hello and ends
        os.replace(fresh, program)      # another session may be doing the same right now
    except FileNotFoundError as error:
        raise Trouble("The screen helper disappeared right after it was made. A virus scanner does that.", TRUST) from error
    except OSError as error:
        fresh.unlink(missing_ok=True)
        raise Trouble(f"{BLOCKED.get(error.winerror, 'Windows')} does not let the screen helper start: {error.strerror}", TRUST) from error
    for old in folder.glob(f"{name}-*.exe"):
        if old != program:
            try:
                old.unlink()
            except OSError:
                pass        # another session still uses it
    return program


def _run(command):
    return subprocess.run([str(part) for part in command], stdin=subprocess.DEVNULL, capture_output=True, timeout=60,
                          creationflags=subprocess.CREATE_NO_WINDOW)


def connect(store, stop):
    """A link to the helper, not started yet."""
    folder, log = store.data("desk"), store.data("logs") / "desk.log"
    if log.exists() and log.stat().st_size > 1_000_000:
        log.unlink()
    # The programs that it starts are the owner's. They get the environment as it was, without what air/__init__.py adds.
    usual = {name: value for name, value in os.environ.items() if name != "NODEFAULTCURRENTDIRECTORYINEXEPATH"}
    return Link([build(folder), folder], stop, avoid=store["avoid"], log=log, env=usual)
