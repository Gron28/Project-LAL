"""Starts LAL Air from this folder, without an installation. The launchers `air` and `air.cmd` use it instead of `python -m air`, which would
also import whatever happens to lie in the folder it is called in."""
import signal

signal.signal(signal.SIGINT, signal.SIG_DFL)        # Ctrl+C while it loads ends it, without a page about the inside of Python; main() listens again
import os  # noqa: E402
import pathlib  # noqa: E402
import sys  # noqa: E402

if sys.platform == "win32":
    os.environ["NoDefaultCurrentDirectoryInExePath"] = "1"      # or Windows would take programs from there, too, before those in the search path
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))


def renew():
    """A version that was installed while LAL Air was open takes its place now, before anything of the one here is loaded: see finish() in install.py.
    When that does not work, the one here starts, and the next start tries again."""
    here = pathlib.Path(__file__).resolve().parents[1]
    fresh = here.with_name(f"{here.name} (new)")
    if not (fresh / "ready").is_file():
        return
    import importlib
    import subprocess
    command = [sys.executable, str(fresh / "src" / "start.py"), "install", "--finish", f"{os.getpid()},{os.getppid()}"]
    try:
        subprocess.run(command, cwd=pathlib.Path.home(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        pass
    importlib.invalidate_caches()


if __name__ == "__main__":
    renew()

from air.__main__ import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
