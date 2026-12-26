"""Starts LAL from this folder, without an installation. The launchers `lal` and `lal.cmd` use it instead of `python -m lal`, which would
also import whatever happens to lie in the folder it is called in."""
import signal

signal.signal(signal.SIGINT, signal.SIG_DFL)        # Ctrl+C ends it at once, without a page about the inside of Python
import os  # noqa: E402
import pathlib  # noqa: E402
import sys  # noqa: E402

if sys.platform == "win32":
    os.environ["NoDefaultCurrentDirectoryInExePath"] = "1"      # or Windows would take programs from there, too, before those in the search path
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

if __name__ == "__main__":
    if sys.argv[1:2] == ["install"]:
        from lal.install import main
        sys.exit(main(sys.argv[2:]))
    from lal.words import main
    sys.exit(main())
