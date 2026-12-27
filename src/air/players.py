"""What plays on this computer, whichever program plays it.

Windows and the desktops of Linux keep a list of everything with music or a video: music programs, players, and the pages of a browser. It says what
is playing, and it takes “pause” and “next” for it. Asking costs some milliseconds, and nothing runs while nobody asks.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import re
import sys
import time

from .basics import Trouble, clean, which
from .switches import run

PATIENCE = 3.0          # seconds; a player that hangs must not hold up anybody


@dataclass(frozen=True)
class Playing:
    key: str                    # of the player, in the words of the system: “Spotify.exe”, “org.mpris.MediaPlayer2.vlc”
    title: str
    artist: str = ""
    state: str = "playing"      # playing, paused or stopped

    def called(self):
        return self.key, self.title, self.artist

    @property
    def player(self):
        """“Spotify”, “vlc”: its name, as far as the key tells it."""
        return re.sub(r"\.exe$", "", self.key.removeprefix(MPRIS).split("!")[-1], flags=re.I).split(".")[0]


def one_line(text):
    return " ".join(clean(text).split())


# Windows ------------------------------------------------------------------------------------------------------------------------------

STATES = {4: "playing", 5: "paused"}
DEEDS = {"play": 10, "pause": 11, "next": 16, "previous": 17}


class Windows:
    """Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, in Windows 10 from 1809 on. Its functions are called by their place in
    its interfaces, so that nothing has to be compiled or installed for it."""

    def __init__(self):
        import ctypes
        import uuid
        self.c, self.held = ctypes, []
        self.system = ctypes.WinDLL("combase")
        self.id = lambda text: (ctypes.c_ubyte * 16)(*uuid.UUID(text).bytes_le)
        self.system.WindowsGetStringRawBuffer.restype = ctypes.c_wchar_p
        self.system.WindowsGetStringRawBuffer.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self.system.WindowsDeleteString.argtypes = [ctypes.c_void_p]
        self.ours = self.system.CoInitializeEx(None, 0) >= 0
        try:
            self._open()
        except OSError:
            self.close()
            raise

    def _open(self):
        ctypes = self.c
        name, factory = ctypes.c_void_p(), ctypes.c_void_p()
        text = "Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager"
        self._good(self.system.WindowsCreateString(ctypes.c_wchar_p(text), len(text), ctypes.byref(name)))
        try:
            self._good(self.system.RoGetActivationFactory(name, self.id("2050c4ee-11a0-57de-aed7-c97c70338245"), ctypes.byref(factory)))
        finally:
            self.system.WindowsDeleteString(name)
        self.held.append(factory)
        self.manager = self.later(factory, 6)

    @staticmethod
    def _good(answer):
        if answer < 0:
            raise OSError(f"Windows did not answer about what is playing ({answer & 0xffffffff:#x})")

    def ask(self, thing, place, kind=None, *given):
        """What a function of an object answers: a number of this `kind`, or another object."""
        c, out = self.c, (kind or self.c.c_void_p)()
        table = c.cast(thing, c.POINTER(c.POINTER(c.c_void_p)))[0]
        self._good(c.WINFUNCTYPE(c.c_long, c.c_void_p, *(type(value) for value in given), c.c_void_p)(table[place])(thing, *given, c.addressof(out)))
        if kind:
            return out.value
        self.held.append(out)
        return out

    def text(self, thing, place):
        held = self.c.c_void_p(self.ask(thing, place, self.c.c_void_p))
        text = self.system.WindowsGetStringRawBuffer(held, None) or ""
        self.system.WindowsDeleteString(held)
        return one_line(text)

    def later(self, thing, place, *given, kind=None):
        """The same for what takes a moment."""
        end, doing = time.monotonic() + PATIENCE, self.ask(thing, place, None, *given)
        state = self.ask(doing, 0, None, self.id("00000036-0000-0000-c000-000000000046"))
        while not (now := self.ask(state, 7, self.c.c_int)):
            if time.monotonic() > end:
                raise OSError("the player does not answer")
            time.sleep(0.005)
        if now != 1:
            raise OSError("the player refused")
        return self.ask(doing, 8, kind)

    def sessions(self):
        """[(session, Playing)], the one that Windows itself would control first."""
        first, many = self.ask(self.manager, 6), self.ask(self.manager, 7)
        found = [first] if first else []
        found += [self.ask(many, 6, None, self.c.c_uint(place)) for place in range(self.ask(many, 7, self.c.c_uint))]
        result = []
        for one in found:
            try:
                about, state = self.later(one, 7), self.ask(self.ask(one, 9), 7, self.c.c_int)
                playing = Playing(self.text(one, 6), self.text(about, 6), self.text(about, 9) or self.text(about, 8), STATES.get(state, "stopped"))
            except OSError:
                continue                # it has just ended
            if playing not in [other for _, other in result]:
                result.append((one, playing))
        return result

    def do(self, session, what):
        """Whether the player took it."""
        if what == "again":
            return bool(self.later(session, 24, self.c.c_longlong(0), kind=self.c.c_ubyte))
        return bool(self.later(session, DEEDS[what], kind=self.c.c_ubyte))

    def close(self):
        c = self.c
        for thing in reversed(self.held):
            if thing:
                c.WINFUNCTYPE(c.c_ulong, c.c_void_p)(c.cast(thing, c.POINTER(c.POINTER(c.c_void_p)))[0][2])(thing)
        if self.ours:
            self.system.CoUninitialize()


# Linux --------------------------------------------------------------------------------------------------------------------------------

MPRIS = "org.mpris.MediaPlayer2."


class Linux:
    """The players that speak MPRIS on the bus of the session: music programs, VLC, and the pages of a browser. busctl comes with systemd."""

    def __init__(self):
        if not which("busctl"):
            raise OSError("there is no busctl here to ask what is playing")

    def _ask(self, *words):
        """The answers, one for each thing that was asked for."""
        return [json.loads(line)["data"] for line in run("busctl", "--user", "--json=short", *words, seconds=PATIENCE).splitlines() if line.strip()]

    def _call(self, name, does, *given):
        run("busctl", "--user", "call", name, "/org/mpris/MediaPlayer2", MPRIS + "Player", does, *given, seconds=PATIENCE)
        return True

    def sessions(self):
        names = self._ask("call", "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "ListNames")[0][0]
        result = []
        for name in sorted(name for name in names if name.startswith(MPRIS)):
            try:
                state, about = self._ask("get-property", name, "/org/mpris/MediaPlayer2", MPRIS + "Player", "PlaybackStatus", "Metadata")
            except (Trouble, ValueError, KeyError):
                continue                # it has just ended
            about = {key.rpartition(":")[2]: value["data"] for key, value in about.items()}
            title, artist = about.get("title") or "", about.get("artist") or ""
            who = ", ".join(artist) if isinstance(artist, list) else artist
            result.append(((name, about.get("trackid", "")), Playing(name, one_line(title), one_line(who), state.lower())))
        return result

    def do(self, session, what):
        name, track = session
        if what == "again":
            return bool(track) and self._call(name, "SetPosition", "ox", track, "0")
        can = lambda: self._ask("get-property", name, "/org/mpris/MediaPlayer2", MPRIS + "Player", f"CanGo{what.title()}")[0]
        if what in ("next", "previous") and not can():
            return False
        return self._call(name, what.title())

    def close(self):
        pass


def here():
    """The players of this computer, to be asked and then closed again. OSError or Trouble when it keeps no such list."""
    return Windows() if sys.platform == "win32" else Linux()


__all__ = ["Playing", "here"]
