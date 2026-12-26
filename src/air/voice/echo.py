"""Sound from the microphone without what the loudspeaker plays, made by the system itself.

Telephone programs use the same part of Windows (“voice capture DSP”, in every Windows since Vista). It opens the default microphone, listens along
on the default loudspeaker, and takes out of the one what came from the other. It works only while something plays, so silence is played all the time.
On Linux, PulseAudio and PipeWire do it; see Room. Everything that goes wrong here is an OSError; the plain microphone does without.
"""
from __future__ import annotations

from contextlib import suppress
import ctypes
from ctypes import POINTER, byref, c_int, c_int64, c_long, c_ubyte, c_uint32, c_ulong, c_ushort, c_void_p, cast
import subprocess
import time

from .turns import RATE

SPEAKER = 0xFFFFFFFF            # whichever loudspeaker is the usual one
SYSTEM_MODE, SOURCE_MODE = 2, 3         # two of its settings: what it does (0: one microphone, without echo), and whether it opens the devices itself
OTHERWISE, GAIN = 5, 21         # and two more: whether anything may differ from the usual, and whether it changes how loud the microphone is set
MORE = 0x01000000               # there is more sound than fitted
EARS, VOICE = "lal_air_ears", "lal_air_voice"           # what the microphone and the loudspeaker of a Room are called


class Format(ctypes.Structure):
    _fields_ = [("tag", c_ushort), ("channels", c_ushort), ("rate", c_uint32), ("bytes", c_uint32), ("block", c_ushort), ("bits", c_ushort),
                ("extra", c_ushort)]


class Header(ctypes.Structure):
    _fields_ = [("data", c_void_p), ("length", c_uint32), ("recorded", c_uint32), ("user", c_void_p), ("flags", c_uint32), ("loops", c_uint32),
                ("next", c_void_p), ("reserved", c_void_p)]


def sixteen(rate=RATE):
    """One channel with 16 bits."""
    return Format(1, 1, rate, rate * 2, 2, 16, 0)


class Guid(ctypes.Structure):
    _fields_ = [("bytes", c_ubyte * 16)]

    @classmethod
    def of(cls, text):
        head, tail = text.split("-", 3)[:3], text.split("-", 3)[3].replace("-", "")
        return cls((c_ubyte * 16)(*b"".join(bytes.fromhex(part)[::-1] for part in head), *bytes.fromhex(tail)))


CANCELLER, MEDIA_OBJECT = Guid.of("745057c7-f353-4f2d-a7ee-58434477730e"), Guid.of("d8ad0f58-5494-4102-97c5-ec798e59bcf4")
STORE, SETTINGS = Guid.of("886d8eeb-8cf2-4446-8d02-cdba1dbdcf99"), Guid.of("6f52c567-0360-4bd2-9617-ccbf1421c939")
AUDIO, PCM = Guid.of("73647561-0000-0010-8000-00aa00389b71"), Guid.of("00000001-0000-0010-8000-00aa00389b71")
WAVE = Guid.of("05589f81-c356-11ce-bf01-00aa0055595a")
DEVICES, DEVICE_LIST = Guid.of("bcde0395-e52f-467c-8e3d-c4579291692e"), Guid.of("a95664d2-9614-4f35-a746-de8db63617e6")
METER = Guid.of("c02216f6-8c67-4b5b-9d00-d008e73e0064")


class Key(ctypes.Structure):
    _fields_ = [("set", Guid), ("number", c_uint32)]


class Value(ctypes.Structure):
    _fields_ = [("kind", c_ushort), ("reserved", c_ushort * 3), ("value", c_int64), ("more", c_void_p)]


class Media(ctypes.Structure):
    _fields_ = [("major", Guid), ("sub", Guid), ("fixed", c_int), ("compressed", c_int), ("size", c_ulong), ("form", Guid), ("unknown", c_void_p),
                ("length", c_ulong), ("format", c_void_p)]


class Output(ctypes.Structure):
    _fields_ = [("buffer", c_void_p), ("status", c_ulong), ("time", c_int64), ("duration", c_int64)]


def method(thing, place, *kinds):
    """A function of a COM object, by its place in the list of its functions."""
    function = ctypes.WINFUNCTYPE(c_long, c_void_p, *kinds)(cast(cast(thing, POINTER(c_void_p))[0], POINTER(c_void_p))[place])

    def call(*given):
        if (answer := function(thing, *given)) < 0:
            raise OSError(f"voice capture {place}: {answer & 0xFFFFFFFF:#x}")
        return answer
    return call


def media(form):
    return Media(AUDIO, PCM, 1, 0, 2, WAVE, None, ctypes.sizeof(form), ctypes.addressof(form))


class Buffer:
    """Memory in the form in which Windows wants to have it: an object with six functions (IMediaBuffer)."""

    def __init__(self, size):
        self.memory, self.length = ctypes.create_string_buffer(size), 0
        number, place, answer = ctypes.WINFUNCTYPE, POINTER(c_void_p), POINTER(c_ulong)

        def itself(this, _, out):
            out[0] = this
            return 0

        def set_length(_, length):
            self.length = length
            return 0

        def most(_, out):
            out[0] = size
            return 0

        def where(_, memory, length):
            if memory:
                memory[0] = ctypes.addressof(self.memory)
            if length:
                length[0] = self.length
            return 0

        users = number(c_ulong, c_void_p)(lambda _: 1)          # nobody counts them, because Python keeps the object
        self.functions = (number(c_long, c_void_p, c_void_p, place)(itself), users, users, number(c_long, c_void_p, c_ulong)(set_length),
                          number(c_long, c_void_p, answer)(most), number(c_long, c_void_p, place, answer)(where))
        self.table = (c_void_p * 6)(*(cast(function, c_void_p) for function in self.functions))
        self.object = c_void_p(ctypes.addressof(self.table))
        self.pointer = ctypes.addressof(self.object)


class Canceller:
    """Belongs to the thread that made it. read() gives what has arrived since the last time."""

    def __init__(self, source=True):
        self.ole, self.thing, self.store = ctypes.WinDLL("ole32"), c_void_p(), c_void_p()
        self.ole.CoCreateInstance.argtypes = [POINTER(Guid), c_void_p, c_ulong, POINTER(Guid), POINTER(c_void_p)]
        self.begun = self.ole.CoInitializeEx(None, 0) >= 0
        try:
            if self.ole.CoCreateInstance(byref(CANCELLER), None, 1, byref(MEDIA_OBJECT), byref(self.thing)) < 0:
                raise OSError("voice capture is not there")
            method(self.thing, 0, POINTER(Guid), POINTER(c_void_p))(byref(STORE), byref(self.store))
            self._set(SOURCE_MODE, 11, 0xFFFF if source else 0)         # 11: yes or no
            self._set(SYSTEM_MODE, 3, 0)                                # 3: a number
            self._set(OTHERWISE, 11, 0xFFFF)
            self._set(GAIN, 11, 0)                                      # that is the owner's setting, and other programs use it too
            self.format = sixteen()
            method(self.thing, 9, c_ulong, POINTER(Media), c_ulong)(0, byref(media(self.format)), 0)
            self.buffer = Buffer(RATE)
            self.output = method(self.thing, 22, c_ulong, c_ulong, POINTER(Output), POINTER(c_ulong))
        except OSError:
            self.close()
            raise

    def _set(self, number, kind, value):
        method(self.store, 6, POINTER(Key), POINTER(Value))(byref(Key(SETTINGS, number)), byref(Value(kind, (0, 0, 0), value)))

    def read(self):
        sound = b""
        while True:
            self.buffer.length = 0
            one = Output(self.buffer.pointer)
            self.output(0, 1, byref(one), byref(c_ulong()))
            sound += self.buffer.memory.raw[:self.buffer.length]
            if not one.status & MORE:
                return sound

    def close(self):
        for thing in (self.store, self.thing):
            if thing:
                method(thing, 2)()
                thing.value = None
        if self.begun:
            self.begun = False
            self.ole.CoUninitialize()


class Meter:
    """Whether the usual loudspeaker plays something, whichever program it comes from. Belongs to the thread that made it, where a Canceller is."""

    HEARD = 0.001               # of 1; the silence that is played all the time is 0
    AGAIN = 5                   # seconds after which it is asked anew which loudspeaker is the usual one

    def __init__(self):
        self.ole, self.meter, self.since = ctypes.WinDLL("ole32"), c_void_p(), 0.0
        self.ole.CoCreateInstance.argtypes = [POINTER(Guid), c_void_p, c_ulong, POINTER(Guid), POINTER(c_void_p)]

    def plays(self):
        try:
            if not self.meter or time.monotonic() - self.since > self.AGAIN:
                self._find()
            peak = ctypes.c_float()
            method(self.meter, 3, POINTER(ctypes.c_float))(byref(peak))
            return peak.value > self.HEARD
        except OSError:
            self.close()
            return True         # nobody knows, and an echo is worse than words that are a little harder to understand

    def _find(self):
        self.close()
        every, speaker = c_void_p(), c_void_p()
        try:
            if self.ole.CoCreateInstance(byref(DEVICES), None, 1, byref(DEVICE_LIST), byref(every)) < 0:
                raise OSError("no list of loudspeakers")
            method(every, 4, c_int, c_int, POINTER(c_void_p))(0, 0, byref(speaker))
            method(speaker, 3, POINTER(Guid), c_ulong, c_void_p, POINTER(c_void_p))(byref(METER), 1, None, byref(self.meter))
            self.since = time.monotonic()
        finally:
            for thing in (speaker, every):
                if thing:
                    method(thing, 2)()

    def close(self):
        if self.meter:
            method(self.meter, 2)()
            self.meter.value = None


class Room:
    """For Linux: a microphone and a loudspeaker that belong together. What is played into this loudspeaker is heard as always, but it is not in the
    sound of this microphone. They exist only during a call; what a program that crashed has left behind is used and then removed."""

    def __init__(self, pactl):
        self.pactl = pactl
        if not self.numbers():
            # How loud the microphone is set is the owner's business, and the recogniser copes better with noise than with what is left without it.
            self._ask("load-module", "module-echo-cancel", f"source_name={EARS}", f"sink_name={VOICE}", "aec_method=webrtc",
                      'aec_args="analog_gain_control=0 digital_gain_control=0 noise_suppression=0"')
            if not self.numbers():
                raise OSError("no echo cancellation")

    def numbers(self):
        """Of what was loaded for it."""
        return [line.split()[0] for line in self._ask("list", "short", "modules").splitlines() if EARS in line]

    def _ask(self, *words):
        try:
            return subprocess.run([self.pactl, *words], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  timeout=3).stdout.decode()
        except subprocess.TimeoutExpired as error:
            raise OSError("the sound server does not answer") from error

    def close(self):
        with suppress(OSError):
            for number in self.numbers():
                self._ask("unload-module", number)


class Silence:
    """Plays nothing, again and again."""

    def __init__(self, winmm):
        self.winmm, self.wave, self.sound = winmm, c_void_p(), ctypes.create_string_buffer(RATE)
        self.header = Header(ctypes.addressof(self.sound), RATE)
        winmm.waveOutOpen.argtypes = [POINTER(c_void_p), ctypes.c_uint, POINTER(Format), c_void_p, c_void_p, ctypes.c_uint]
        for name in ("PrepareHeader", "Write", "UnprepareHeader"):
            getattr(winmm, "waveOut" + name).argtypes = [c_void_p, POINTER(Header), ctypes.c_uint]
        for name in ("Reset", "Close"):
            getattr(winmm, "waveOut" + name).argtypes = [c_void_p]
        if winmm.waveOutOpen(byref(self.wave), SPEAKER, byref(sixteen()), None, None, 0):
            raise OSError("no loudspeaker")
        size = ctypes.sizeof(Header)
        failed = winmm.waveOutPrepareHeader(self.wave, byref(self.header), size)
        self.header.flags |= 4 | 8              # the first and the last one of a loop
        self.header.loops = 0xFFFFFFFF
        if failed or winmm.waveOutWrite(self.wave, byref(self.header), size):
            self.close()
            raise OSError("the loudspeaker does not play")

    def close(self):
        self.winmm.waveOutReset(self.wave)
        self.winmm.waveOutUnprepareHeader(self.wave, byref(self.header), ctypes.sizeof(Header))
        self.winmm.waveOutClose(self.wave)
