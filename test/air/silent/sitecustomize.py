"""Python loads this first in every test that run.py starts, and in the programs that those start. Nothing in them reaches the loudspeaker: somebody
may sleep next to this computer. Whatever would open it hears that there is none."""
import ctypes
import sys
import types

NONE = 2            # MMSYSERR_BADDEVICEID, there is no such device
CLOSED = "waveOutOpen", "PlaySoundW", "MessageBeep", "MessageBoxW", "Beep"

if sys.platform == "win32":
    quiet = types.ModuleType("winsound", "Without a sound.")
    quiet.SND_MEMORY, quiet.SND_NODEFAULT = 4, 2
    quiet.PlaySound = quiet.Beep = quiet.MessageBeep = lambda *_: None
    sys.modules["winsound"] = quiet

    class Library(ctypes.WinDLL):
        def __getattr__(self, name):
            if name not in CLOSED:
                return super().__getattr__(name)

            def closed(*_):
                return NONE
            setattr(self, name, closed)
            return closed
    ctypes.WinDLL, ctypes.windll = Library, ctypes.LibraryLoader(Library)
