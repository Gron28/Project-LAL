"""The microphone. It is open only while blocks() is being read, and nothing that it hears is written anywhere.

blocks() gives 16 kHz mono sound with 16 bits as it arrives, and b"" when nothing new is there, so that whoever listens can stop at any moment.
"""
from __future__ import annotations

from contextlib import closing, suppress
import ctypes
import math
import queue
import shutil
import subprocess
import sys
import threading
import time

from ..basics import Trouble
from .echo import EARS, Canceller, Format, Header, Meter, Room, Silence, sixteen
from .turns import RATE

BLOCK = RATE // 20 * 2          # bytes in 50 ms of sound
PATIENCE = 3                    # seconds without any sound, after which an open microphone counts as mute
LINGER = 1                      # seconds after the last sound of the loudspeaker in which its echo is still taken out
TRIAL = 4                       # seconds of sound from the plain microphone, which is heard until that without echo arrives; after them it never will


def microphone(say):
    return Windows(say) if sys.platform == "win32" else Linux(say)


class Windows:
    """waveIn of Windows, asked again and again whether a block is full; a callback would run on a thread that Python does not know."""

    wanted = ""                 # the microphone to use, as Windows names it; empty, or when it is not there: the usual one
    alone = False               # the sound goes into headphones, so there is nothing to take out
    busy = False                # a sentence is being said, so this is no moment to change from one sound to the other
    WAITING = 120               # blocks that Windows fills one after the other: 6 s may pass between two looks, on a busy computer or at the start

    def __init__(self, say, winmm=None, denied=None, canceller=Canceller, silence=Silence, meter=Meter):
        self.say, self.denied, self.canceller, self.silence = say, denied or denied_by_windows, canceller, silence
        self.meter, self.cleaned = meter, False         # and whether the last block was without it
        self.clean = False          # whether to try for sound without what the loudspeaker plays
        self.lost = 0               # how often all blocks were full, so that sound was lost
        self.winmm = winmm or ctypes.WinDLL("winmm")
        for name in ("PrepareHeader", "UnprepareHeader", "AddBuffer"):
            getattr(self.winmm, "waveIn" + name).argtypes = [ctypes.c_void_p, ctypes.POINTER(Header), ctypes.c_uint]
        for name in ("Start", "Reset", "Close"):
            getattr(self.winmm, "waveIn" + name).argtypes = [ctypes.c_void_p]
        self.winmm.waveInOpen.argtypes = [ctypes.POINTER(ctypes.c_void_p), ctypes.c_uint, ctypes.POINTER(Format), ctypes.c_void_p, ctypes.c_void_p,
                                          ctypes.c_uint]

    def problem(self):
        """Why it cannot be used, or "". Nothing is opened to find out."""
        return self.say("not allowed") if self.denied() else "" if self.winmm.waveInGetNumDevs() else self.say("no microphone")

    def blocks(self):
        """Taking out the echo also damages the words, so it is done only while the loudspeaker plays something."""
        self.cleaned = False
        with closing(self._plain()) as plain:
            if not self.clean or self.wanted or self.alone:
                yield from plain
            with closing(self._clean()) as clean:
                waited = arrived = 0
                for sound in plain:
                    yield sound
                    try:
                        cleaned = next(clean)
                    except Trouble:
                        break
                    waited += len(sound) * any(sound)               # one that is still muted says nothing about the other
                    arrived += len(cleaned) * any(cleaned)
                    if arrived > RATE:              # half a second of it: it works
                        yield from self._better(plain, clean)
                        break
                    if waited > TRIAL * RATE * 2:
                        break
            self.clean = False                      # this computer cannot do it
            yield from plain

    def _better(self, plain, clean):
        """Both microphones stay open, and the one that suits the moment is heard."""
        with closing(self.meter()) as meter:
            played, began, came = -math.inf, math.inf, time.monotonic()
            while True:
                sound = next(plain)
                try:
                    sounds = sound, next(clean)
                except Trouble:             # another loudspeaker, for example; the microphone itself is fine
                    self.cleaned = False
                    yield sound
                    return
                now = time.monotonic()
                if meter.plays():
                    played, began = now, min(began, now)
                elif now - played >= LINGER:
                    began = math.inf
                came = now if sounds[1] else came
                if now - came > 0.5:
                    self.cleaned = False
                elif not self.busy or now - began > 1:          # its echo would never let a sentence end
                    self.cleaned = now - played < LINGER
                yield sounds[self.cleaned]

    def _clean(self):
        """Sound without what the loudspeaker plays."""
        silence = canceller = None
        try:
            silence = self.silence(self.winmm)
            canceller, last = self.canceller(), time.monotonic()
            while True:
                if sound := canceller.read():
                    last = time.monotonic()
                elif time.monotonic() - last > PATIENCE:
                    raise Trouble(self.say("mute"))
                else:
                    time.sleep(0.01)
                yield sound
        except OSError:
            raise Trouble(self.say("gone")) from None
        finally:
            for one in (canceller, silence):
                if one:
                    one.close()

    def _plain(self):
        wave, size = ctypes.c_void_p(), ctypes.sizeof(Header)
        error = self.winmm.waveInOpen(ctypes.byref(wave), self._number(), ctypes.byref(sixteen()), None, None, 0)
        if error:
            # 1 is an “undefined error”, which is all that Windows says about a microphone that its settings forbid.
            raise Trouble(self.say({1: "not allowed", 2: "no microphone", 4: "in use", 6: "no microphone"}.get(error, "mute")))
        sounds = [ctypes.create_string_buffer(BLOCK) for _ in range(self.WAITING)]
        headers = [Header(ctypes.addressof(sound), BLOCK) for sound in sounds]
        try:
            for header in headers:
                self._good(self.winmm.waveInPrepareHeader(wave, header, size) or self.winmm.waveInAddBuffer(wave, header, size))
            self._good(self.winmm.waveInStart(wave))
            place, last = 0, time.monotonic()
            while True:
                header, sound = headers[place], b""
                if header.flags & 1:                        # Windows gives it back: full, or empty when the device is gone
                    sound = sounds[place].raw[:header.recorded]
                    self.lost += all(one.flags & 1 for one in headers)
                    self._good(self.winmm.waveInAddBuffer(wave, header, size))
                    place = (place + 1) % self.WAITING
                if sound:
                    last = time.monotonic()
                elif time.monotonic() - last > PATIENCE:
                    raise Trouble(self.say("mute"))
                else:
                    time.sleep(0.01)
                yield sound
        finally:
            self.winmm.waveInReset(wave)
            for header in headers:
                self.winmm.waveInUnprepareHeader(wave, header, size)
            self.winmm.waveInClose(wave)

    def _number(self):
        """The number of the wanted microphone, which changes when something is plugged in."""
        ask = self.winmm.waveInMessage if self.wanted else None
        for number in range(self.winmm.waveInGetNumDevs()) if ask else ():
            size = ctypes.c_ulong()
            if ask(ctypes.c_void_p(number), 0x812, ctypes.byref(size), None) or not size.value:
                continue
            name = ctypes.create_unicode_buffer(size.value // 2 + 1)
            if not ask(ctypes.c_void_p(number), 0x811, name, ctypes.c_void_p(size.value)) and name.value == self.wanted:
                return number
        return 0xFFFFFFFF

    def _good(self, error):
        if error:
            raise Trouble(self.say("gone"))


def denied_by_windows():
    """Whether the privacy settings of Windows keep desktop programs from the microphone."""
    import winreg
    place = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone"
    for root, key in ((winreg.HKEY_LOCAL_MACHINE, place), (winreg.HKEY_CURRENT_USER, place), (winreg.HKEY_CURRENT_USER, place + r"\NonPackaged")):
        try:
            with winreg.OpenKey(root, key) as opened:
                if winreg.QueryValueEx(opened, "Value")[0] == "Deny":
                    return True
        except OSError:
            continue            # not set: allowed
    return False


class Linux:
    """Whichever program for recording is there, writing to its standard output."""

    wanted, alone = "", False   # as above; here it is always the usual one

    PROGRAMS = (("parec", "--raw", "--format=s16le", "--rate=16000", "--channels=1", "--latency-msec=50"),
                ("pw-record", "--format", "s16", "--rate", "16000", "--channels", "1", "-"),
                ("arecord", "-q", "-t", "raw", "-f", "S16_LE", "-r", "16000", "-c", "1"))

    def __init__(self, say, programs=PROGRAMS, find=shutil.which, room=Room):
        self.say, self.clean, self.command = say, False, next(([place, *program[1:]] for program in programs if (place := find(program[0]))), None)
        self.room, self.pactl = room, self.command and "parec" in self.command[0] and find("pactl")

    def problem(self):
        return "" if self.command else self.say("no recorder")

    def blocks(self):
        if not self.command:
            raise Trouble(self.say("no recorder"))
        if self.clean and self.pactl:
            with suppress(OSError):
                heard = False
                with closing(self.room(self.pactl)), closing(self._recorded(f"--device={EARS}")) as blocks:
                    try:
                        for sound in blocks:
                            heard = heard or bool(sound)
                            yield sound
                    except Trouble:
                        if heard:           # it worked until now, so the microphone is gone
                            raise
        self.clean = False                  # this computer cannot do it
        yield from self._recorded()

    def _recorded(self, *more):
        process = subprocess.Popen([*self.command, *more], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        sounds = queue.Queue()

        def read():
            while sound := process.stdout.read1(BLOCK):
                sounds.put(sound)
            sounds.put(None)

        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        try:
            rest, last, begun = b"", time.monotonic(), False
            while True:
                try:
                    sound = sounds.get(timeout=0.05)
                except queue.Empty:
                    if time.monotonic() - last > PATIENCE:
                        raise Trouble(self.say("mute")) from None
                    yield b""
                    continue
                if sound is None:
                    raise Trouble(self.say("gone" if begun else "mute"))
                sound, last = rest + (sound if begun else bare(sound)), time.monotonic()
                begun, whole = True, len(sound) // 2 * 2
                rest = sound[whole:]
                yield sound[:whole]
        finally:
            process.kill()
            process.wait()
            reader.join(1)
            process.stdout.close()


def bare(sound):
    """pw-record may put the header of a sound file before the samples."""
    if sound[:4] == b".snd":
        return sound[int.from_bytes(sound[4:8], "big"):]
    place = sound.find(b"data") if sound[:4] in (b"RIFF", b"RF64") else -1
    return sound[place + 8:] if place >= 0 else sound
