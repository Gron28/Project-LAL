"""The better voices, in a process of their own: sentences come in, sound goes to the loudspeaker. It answers like the script in mouth.py.

mouth.py starts it with the library, the folder of the model, the language and the name of the loudspeaker that the microphone of a call does not hear
(Linux). One process has one model: Supertonic 3 with ten voices for English and Spanish, or Kokoro with the one that is called Breeze, for English.
One line each way:
  7 TEXT      speak this; it answers “7” when that was spoken
  + TEXT      this comes next: it is made while the sentence before is spoken, so that there is no hole between them
  -           silence at once; it answers with the number of what it was given last
  ~ 2         two steps faster than usual from the next sentence on
  % 60        how loud, of 100
  * 90        how airy, of 100: brighter, and in a small room
  @ 3         which of its ten voices; without a number, or with another one, the usual
  # es        in which language, from the next sentence on
  & 1         somebody shows how it speaks: “sound 22050 …” comes with each piece that begins, its rate and its samples in base64
Before that comes “ready”, and “problem …” when it cannot speak. With “--to FILE” as the last two words nothing is played: the sound goes to that WAV
file, and the answer is “7 1.52 0.31”, how many seconds it lasts and how many it took to make.
Written for sherpa-onnx 2.0.4; the C interface is described in c-api.h of that version.
"""
from array import array
from base64 import b64encode
import ctypes
import decimal
from itertools import repeat
import json
import math
from operator import add, mul
import os
from random import Random
import re
import shutil
import subprocess
import sys
import threading
import time
import wave

TEN = 10                                # so many voices Supertonic has: five women, F1 to F5 of its makers, then five men, M1 to M5
VOICE = 4                               # the usual one, F5
STEPS, FEW = 8, 5                       # how often it goes over the sound: as its makers do it, and on a computer that is too slow for that
SLOW = 0.6                              # that is when making the sound takes more than this part of the time that it lasts
# How much faster than each model speaks when nobody hurries it. Supertonic repeats and swallows syllables then (3 of 5 takes at 1.26, none of 61 at
# 1.0 and 1.05), so its sound is made faster afterwards. Kokoro may hurry this much itself.
HURRY = {"supertonic": 1.26, "kokoro": 1.30}
SILENCE = 0.01                          # of the loudest that is possible: what lies below at both ends of a sentence is left out
BEFORE = 0.04                           # seconds of it that stay before the first word; the model makes up to 0.6 s
REST, BREATH = 0.25, 0.1                # seconds of it between two sentences, and between two pieces of one
FADE = 0.01                             # seconds in which a sound ends that was broken off, or it would click
FIRST, PIECE, LEAST = 36, 70, 25        # letters: a longer sentence is made in pieces, the very first one shorter, so that the first word comes soon
AIRY = 90
KINDS = {"p": ctypes.c_char_p, "i": ctypes.c_int32, "f": ctypes.c_float, "v": ctypes.c_void_p}
FILES = {"duration_predictor": "duration_predictor.int8.onnx", "text_encoder": "text_encoder.int8.onnx",
         "vector_estimator": "vector_estimator.int8.onnx", "vocoder": "vocoder.int8.onnx", "tts_json": "tts.json",
         "unicode_indexer": "unicode_indexer.bin", "voice_style": "voice.bin"}
KOKORO = {"model": "model.onnx", "voices": "voices.bin", "tokens": "tokens.txt", "words": "lexicon-us-en.txt"}
# Breeze is a blend of two voices of Kokoro: so much of the one with this number, and so much of the other. It is kept in the place of a third one.
BREEZE, MIX, PLACE, STYLE = "breeze.bin", {6: 0.45, 3: 0.55}, 45, 510 * 256


def shape(**fields):
    """A structure of C. A field is one letter of KINDS, several of them for a structure in it, or a structure that was made here."""
    several = lambda form: shape(**{f"a{i}": kind for i, kind in enumerate(form)})
    inside = lambda form: form if not isinstance(form, str) else KINDS[form] if len(form) == 1 else several(form)
    return type("Shape", (ctypes.Structure,), {"_fields_": [(name, inside(form)) for name, form in fields.items()]})


# As in c-api.h of the library. Everything that is not used here stays zero, but its place has to be right.
Model = shape(vits="ppppfffp", num_threads="i", debug="i", provider="p", matcha="pppppffp",
              kokoro=shape(model="p", voices="p", tokens="p", data_dir="p", length_scale="f", dict_dir="p", lexicon="p", lang="p"), kitten="ppppfp",
              zipvoice="ppppppffff", pocket="pppppppi", supertonic=shape(**dict.fromkeys(FILES, "p")))
Speaking = shape(model=Model, rule_fsts="p", max_num_sentences="i", rule_fars="p", silence_scale="f")
Wish = shape(silence_scale="f", speed="f", sid="i", reference_audio="v", reference_audio_len="i", reference_sample_rate="i", reference_text="p",
             num_steps="i", extra="p", codepoints="v", codepoints_lens="v", codepoints_sentences="i", tokens="v", tokens_lens="v",
             tokens_sentences="i")


class Sound(ctypes.Structure):
    _fields_ = [("samples", ctypes.POINTER(ctypes.c_float)), ("n", ctypes.c_int32), ("rate", ctypes.c_int32)]


GOES_ON = ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.POINTER(ctypes.c_float), ctypes.c_int32, ctypes.c_float, ctypes.c_void_p)


class Voice:
    """What both models have in common."""
    threads = 2                             # more of them wait for each other: Supertonic took longer with 4, and twice as long with 6

    def __init__(self, library, folder):
        self.library, self.folder = ctypes.CDLL(library), folder
        thing = ctypes.c_void_p
        for name, gives, *takes in (("CreateOfflineTts", thing, ctypes.POINTER(Speaking)),
                                    ("OfflineTtsGenerateWithConfig", ctypes.POINTER(Sound), thing, ctypes.c_char_p, ctypes.POINTER(Wish), GOES_ON,
                                     thing),
                                    ("DestroyOfflineTtsGeneratedAudio", None, ctypes.POINTER(Sound))):
            function = getattr(self.library, "SherpaOnnx" + name)
            function.argtypes, function.restype = takes, gives
            setattr(self, name, function)
        wish = Speaking(max_num_sentences=1, silence_scale=0.2)
        self.wants(wish.model)
        wish.model.provider, wish.model.num_threads = b"cpu", max(1, min(self.threads, (os.cpu_count() or 2) // 2))
        self.model = self.CreateOfflineTts(ctypes.byref(wish))
        if not self.model:
            raise RuntimeError("the voice cannot be loaded")

    def path(self, name):
        return os.path.join(self.folder, name).encode()

    def sound(self, text, wish):
        """(16-bit samples, how many a second). What was begun is made to its end: the library asks only after each piece whether to go on."""
        found = self.OfflineTtsGenerateWithConfig(self.model, text.encode(), ctypes.byref(wish), GOES_ON(), None)
        if not found:
            raise RuntimeError("the voice makes no sound")
        try:
            sound = found.contents
            if sound.n < 1 or sound.rate < 1:
                raise RuntimeError("the voice makes no sound")
            samples = sound.samples[:sound.n]
            if max(max(samples), -min(samples)) >= 1:
                samples = [max(-1.0, min(1.0, one)) for one in samples]
            return array("h", map(int, map(mul, samples, repeat(32767.0)))), sound.rate
        finally:
            self.DestroyOfflineTtsGeneratedAudio(found)


def nothing(rate, rest):
    """For a sentence without a letter, like “👍”: the models would make a noise of it."""
    return array("h", bytes(2 * round(rest * rate))), rate


class Supertonic(Voice):
    def __init__(self, library, folder, lang="en"):
        super().__init__(library, folder)
        self.steps = STEPS
        self.make("Hello." if lang == "en" else "Hola.", lang)          # the first time takes longest, and now nobody waits for a word yet

    def wants(self, model):
        for part, name in FILES.items():
            setattr(model.supertonic, part, self.path(name))

    def make(self, text, lang, voice=VOICE, speed=1.0, rest=REST):
        """`speed`: 1 is usual. Every take is another one. Now and then one breaks off in the last word; then there is a second one, once."""
        if not re.search(r"[^\W_]", text):
            return nothing(44100, rest)
        wish = Wish(silence_scale=0.2, speed=1.0, sid=voice, num_steps=self.steps, extra=json.dumps({"lang": lang}).encode())
        for last in (False, True):
            began = time.monotonic()
            samples, rate = self.sound(text, wish)
            if time.monotonic() - began > SLOW * len(samples) / rate / HURRY["supertonic"] and len(text) > PIECE // 2:
                self.steps = FEW
            if last or self.steps == FEW or not broken_off(samples, rate) or re.search(r"[bcdgkpqt]\W*$", text):
                return hurried(trimmed(samples, rate, rest), rate, HURRY["supertonic"] * speed), rate


class Kokoro(Voice):
    threads = 4

    def __init__(self, library, folder, lang="en"):
        sys.path.append(os.path.dirname(os.path.abspath(__file__)))     # “python -I” leaves it out
        from english import Sounds
        blend(folder)
        super().__init__(library, folder)
        self.words = Sounds(os.path.join(folder, KOKORO["words"]))
        self.make("Hello.", "en")

    def wants(self, model):
        model.kokoro.model, model.kokoro.voices, model.kokoro.tokens = self.path(KOKORO["model"]), self.path(BREEZE), self.path(KOKORO["tokens"])
        model.kokoro.length_scale = 1.0

    def make(self, text, lang, voice=VOICE, speed=1.0, rest=REST):
        """`speed`: 1 is usual. What goes beyond that is not left to the model."""
        said = array("i", map(ord, self.words.said(text)))
        if not any(chr(one).isalpha() for one in said):
            return nothing(24000, rest)
        length, own = array("i", [len(said)]), min(1.0, speed)
        wish = Wish(silence_scale=0.2, speed=HURRY["kokoro"] * own, sid=PLACE, codepoints=said.buffer_info()[0],
                    codepoints_lens=length.buffer_info()[0], codepoints_sentences=1)
        samples, rate = self.sound(text, wish)
        return hurried(trimmed(samples, rate, rest), rate, speed / own), rate


def blend(folder):
    """The file with the voices, where Breeze stands in the place of one that is not used."""
    new, there = os.path.join(folder, BREEZE), os.path.join(folder, KOKORO["voices"])
    if os.path.isfile(new) and os.path.getsize(new) == os.path.getsize(there):
        return
    with open(there, "rb") as file:
        voices = array("f", file.read())
    parts = [map(mul, voices[number * STYLE:(number + 1) * STYLE], repeat(part)) for number, part in MIX.items()]
    voices[PLACE * STYLE:(PLACE + 1) * STYLE] = array("f", map(add, *parts))
    with open(new + ".new", "wb") as file:
        file.write(voices.tobytes())
    os.replace(new + ".new", new)


def broken_off(samples, rate):
    """Whether the last sound ends as if it was cut: from loud to nothing in less than 25 ms. The end of a word that was said takes 30 ms and more."""
    step = max(1, rate // 200)
    loud = [math.sqrt(sum(map(mul, part, part)) / step) for at in range(0, len(samples) - step + 1, step) for part in (samples[at:at + step],)]
    top = sorted(loud)[int(len(loud) * 0.98)] if loud else 0
    last = max((at for at, one in enumerate(loud) if one > top / 10), default=0)
    return top > 0 and any(one < top / 178 for one in loud[last + 1:last + 5])      # 20 and 45 decibels below the loudest


def hurried(samples, rate, by):
    """As long as before divided by `by`, at the same pitch: short parts are left out, or come twice, where the sound goes on nearly alike (WSOLA)."""
    if abs(by - 1) < 0.01 or len(samples) < rate // 10:
        return samples
    part, over, seek, step = (round(rate * one) for one in (0.030, 0.008, 0.012, 1 / 8000))
    up = [at / over for at in range(over)]
    down = [1 - one for one in up]
    found, at, count = array("h", samples[:part]), 0, 0
    while True:
        count += 1
        goes_on = at + part - over                          # what would follow without a cut
        wanted = round(count * (part - over) * by)
        if goes_on + over > len(samples) or wanted + seek + part > len(samples):
            break
        follows = samples[goes_on:goes_on + over]
        at = max(0, wanted - seek // 2) + _alike(follows, samples[max(0, wanted - seek // 2):wanted + seek // 2 + over], step)
        found[-over:] = array("h", map(int, map(add, map(mul, follows, down), map(mul, samples[at:at + over], up))))
        found += samples[at + over:at + part]
    return found + samples[at + part:]


def _alike(sample, where, step):
    """At which place of `where` the sound is most like `sample`: first roughly, then exactly."""
    def like(at, thin):
        there = where[at:at + len(sample)][::thin]
        return sum(map(mul, sample[::thin], there)) / math.sqrt(sum(map(mul, there, there)) + 1)
    rough = max(range(0, len(where) - len(sample) + 1, step), key=lambda at: like(at, step))
    return max(range(max(0, rough - step), min(len(where) - len(sample), rough + step) + 1), key=lambda at: like(at, 2))


class Air:
    """Makes a voice airy: brighter above 4200 Hz, and in a small room whose lowest sounds are left out. Bright and room are one row of numbers with
    which the sound is multiplied, each sample with each of them (a convolution). In Python that is slow, but one multiplication of two very long
    numbers does the same, if every sample has its own digits in them; and `decimal` is quick with long numbers."""

    FINE = 100_000                          # steps for the numbers of the row

    def __init__(self, rate, percent):
        """The same as in the page where the owner chose it: a room of 0.7 s of noise, of which the first part is enough."""
        self.block, long, random = rate // 2, round(rate * REST), Random(3)
        row = [(2 * random.random() - 1) * (1 - at / (0.7 * rate)) ** 3.2 for at in range(long)]
        loud = math.sqrt(0.0426 / sum(map(mul, row, row))) * 0.0035 * percent
        fades = rate // 20
        row = _filtered([one * loud * min(1, (long - at) / fades) for at, one in enumerate(row)], *_high_pass(700, rate))
        row[0] += 1
        row = [round(one * self.FINE) for one in _filtered(row, *_shelf(4200, 0.09 * percent, rate))]
        self.digits = len(str(2 * 32768 * sum(map(abs, row))))
        self.form, self.half = f"%0{self.digits}d", 10 ** self.digits // 2
        self.exact = decimal.Context(prec=self.digits * (self.block + long + 2), Emax=decimal.MAX_EMAX, Emin=decimal.MIN_EMIN)
        self.long, self.row, self.left = long, self._number(row, self.half), []

    def _number(self, row, more):
        """The row as one number. `more` makes its members positive for a moment, because a digit has no sign."""
        whole = decimal.Decimal("".join([self.form % (one + more) for one in reversed(row)]))
        return self.exact.subtract(whole, decimal.Decimal(self.form % more * len(row)))

    def blocks(self, samples):
        """The sound in parts: the first can be heard while the others are made. What still sounds after the last goes into what comes next."""
        at, digits = 0, self.digits
        while at < len(samples):
            part = samples[at:at + (self.block if at else self.block // 2)]
            many = len(part) + self.long
            both = self.exact.multiply(self._number(part, 32768), self.row)
            text = str(self.exact.add(both, decimal.Decimal(str(self.half) * many))).zfill(digits * many)
            whole = [int(text[end - digits:end]) - self.half for end in range(len(text), 0, -digits)]
            if self.left:
                whole[:self.long] = map(add, whole, self.left)
            self.left = whole[len(part):]
            made = [(one + self.FINE // 2) // self.FINE for one in whole[:len(part)]]
            if max(max(made), -min(made)) > 32767:
                made = [max(-32767, min(32767, one)) for one in made]
            yield array("h", made)
            at += len(part)


def _filtered(row, over, under):
    """A filter of the second order."""
    found, x1, x2, y1, y2 = [], 0.0, 0.0, 0.0, 0.0
    for x in row:
        y = over[0] * x + over[1] * x1 + over[2] * x2 - under[0] * y1 - under[1] * y2
        x2, x1, y2, y1 = x1, x, y1, y
        found.append(y)
    return found


def _shelf(corner, gain, rate):
    """`gain` decibels more above `corner`, as the Web Audio specification has it."""
    a, w = 10 ** (gain / 40), 2 * math.pi * corner / rate
    c, r = math.cos(w), math.sin(w) * math.sqrt(2 * a)
    whole = a + 1 - (a - 1) * c + r
    return ([a * (a + 1 + (a - 1) * c + r) / whole, -2 * a * (a - 1 + (a + 1) * c) / whole, a * (a + 1 + (a - 1) * c - r) / whole],
            [2 * (a - 1 - (a + 1) * c) / whole, (a + 1 - (a - 1) * c - r) / whole])


def _high_pass(corner, rate):
    w = 2 * math.pi * corner / rate
    c, r = math.cos(w), math.sin(w) / 2 / 10 ** 0.05
    return [(1 + c) / 2 / (1 + r), -(1 + c) / (1 + r), (1 + c) / 2 / (1 + r)], [-2 * c / (1 + r), (1 - r) / (1 + r)]


def trimmed(samples, rate, rest=REST):
    """The first word comes at once, and after the last one is a silence of `rest`: whoever answers in a longer one would seem to interrupt, and
    without one the words of the next sentence would follow at once."""
    start, end = 0, len(samples)
    while end and abs(samples[end - 1]) < SILENCE * 32767:
        end -= 1
    while start < end and abs(samples[start]) < SILENCE * 32767:
        start += 1
    start = max(0, start - round(BEFORE * rate))
    after = samples[end:end + round(rest * rate)]
    if len(after) < (fades := min(end, round(FADE * rate))):            # it was broken off
        for at in range(fades):
            samples[end - 1 - at] = samples[end - 1 - at] * at // fades
    return samples[start:end] + after + array("h", bytes(2 * (round(rest * rate) - len(after))))


CLAUSE = re.compile(r"[,;:)]\s+|\s(?=[–—(]\s?)")
JOINT = re.compile(r"\s(?=(?:and|but|or|because|which|so that|y|e|pero|o|porque|para que|así que)\s)")


def pieces(text, first=PIECE):
    """A long sentence in parts, cut where somebody who reads it takes a breath. `first`: from how many letters on its beginning is a part of its
    own."""
    found, rest, most = [], text, first
    while len(rest) > most:
        fits = lambda cut: (LEAST if found or first == PIECE else LEAST // 2) <= cut <= len(rest) - LEAST // 2
        cuts = [cut.end() for cut in CLAUSE.finditer(rest) if fits(cut.end())]
        if len(rest) > PIECE and not any(cut <= most + LEAST // 2 for cut in cuts):
            cuts += [cut.end() for cut in JOINT.finditer(rest) if fits(cut.end())]
        if not cuts:
            break
        cut = max((cut for cut in cuts if cut <= PIECE), default=min(cuts)) if most == PIECE else min(cuts)
        part, rest, most = rest[:cut].strip(), rest[cut:], PIECE
        found.append(part if re.search(r"\W$", part) else part + ",")
    return [*found, rest.strip()]


def softer(samples, percent):
    """As loud as the voices of Windows are at this percentage: a quarter of a decibel less for each. 0 is silence."""
    if percent >= 100:
        return samples
    part = 10 ** ((percent - 100) / 80) if percent > 0 else 0
    return array("h", (int(one * part) for one in samples))


class Winmm:
    """The loudspeaker of Windows."""

    class Form(ctypes.Structure):
        _pack_, _layout_ = 1, "ms"
        _fields_ = [("tag", ctypes.c_uint16), ("channels", ctypes.c_uint16), ("rate", ctypes.c_uint32), ("bytes", ctypes.c_uint32),
                    ("block", ctypes.c_uint16), ("bits", ctypes.c_uint16), ("more", ctypes.c_uint16)]

    class Head(ctypes.Structure):
        _fields_ = [("data", ctypes.c_char_p), ("size", ctypes.c_uint32), ("recorded", ctypes.c_uint32), ("user", ctypes.c_size_t),
                    ("flags", ctypes.c_uint32), ("loops", ctypes.c_uint32), ("next", ctypes.c_void_p), ("reserved", ctypes.c_size_t)]

    def play(self, blocks, rate, wanted):
        """The parts of a sound, one after the other without a hole. The next are made while the first is heard."""
        winmm, line = ctypes.WinDLL("winmm"), ctypes.c_void_p()
        winmm.waveOutOpen.argtypes = ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_uint32
        for name in ("Prepare", "Unprepare"):
            getattr(winmm, f"waveOut{name}Header").argtypes = ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint
        winmm.waveOutWrite.argtypes = ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint
        winmm.waveOutReset.argtypes = winmm.waveOutClose.argtypes = [ctypes.c_void_p]
        form, heads = self.Form(1, 1, rate, 2 * rate, 2, 16, 0), []
        if failed := winmm.waveOutOpen(ctypes.byref(line), 0xFFFFFFFF, ctypes.byref(form), 0, 0, 0):
            raise RuntimeError(f"the loudspeaker does not open ({failed})")
        try:
            for samples in blocks:
                if not wanted():
                    break
                data = samples.tobytes()
                heads.append(self.Head(data=data, size=len(data)))
                for step in (winmm.waveOutPrepareHeader, winmm.waveOutWrite):
                    if failed := step(line, ctypes.byref(heads[-1]), ctypes.sizeof(self.Head)):
                        raise RuntimeError(f"the loudspeaker does not play ({failed})")
            while heads and not heads[-1].flags & 1 and wanted():
                time.sleep(0.005)
        finally:
            winmm.waveOutReset(line)
            for head in heads:
                winmm.waveOutUnprepareHeader(line, ctypes.byref(head), ctypes.sizeof(head))
            winmm.waveOutClose(line)


class Pulse:
    """A program that plays what comes through its standard input."""

    def __init__(self, sink, find=shutil.which):
        self.sink, self.find = sink, find

    def play(self, blocks, rate, wanted):
        if self.find("paplay"):
            command = ["paplay", "--raw", "--format=s16le", "--channels=1", f"--rate={rate}"]
        elif self.find("aplay"):
            command = ["aplay", "-q", "-t", "raw", "-f", "S16_LE", "-c", "1", "-r", str(rate), "-"]
        else:
            raise RuntimeError("there is no program that can play sound (paplay or aplay)")
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=self.where())
        threading.Thread(target=self.pour, args=(process, blocks, wanted), daemon=True).start()
        while process.poll() is None:
            if not wanted():
                process.kill()
            time.sleep(0.005)

    def where(self):
        """In a call it speaks through the loudspeaker that its microphone does not hear; see echo.Room."""
        try:
            sinks = subprocess.run(["pactl", "list", "short", "sinks"], stdin=subprocess.DEVNULL, capture_output=True, timeout=1).stdout.decode()
        except (OSError, subprocess.TimeoutExpired):
            return None
        return {**os.environ, "PULSE_SINK": self.sink} if self.sink and self.sink in sinks else None

    @staticmethod
    def pour(process, blocks, wanted):
        try:
            for samples in blocks:
                if not wanted():
                    break
                process.stdin.write(samples.tobytes())
                process.stdin.flush()
            process.stdin.close()
        except OSError:                         # it was ended
            pass


class Job:
    """A sentence on its way, in pieces: `made` holds the sound of those that are done. `how`: its language, the voice and its speed. `soon`: somebody
    waits for it already."""

    def __init__(self, text, how, soon=False):
        self.text, self.how, self.pieces, self.made = text, how, pieces(text, FIRST if soon else PIECE), []
        self.number, self.loud, self.airy, self.took = "", 100, AIRY, 0.0


def serve(voice, speaker, lines, tell, to="", lang="en"):
    """Speaks what comes, one after the other, until there is no more. One thread listens, one makes the sound, and this one plays it."""
    news, last, over, broken = threading.Condition(), [0], [], []
    valid, ahead = [], []                       # the sentences that are still wanted, and the one that is said to come after them
    how, loud, airy, shown, rooms = {"lang": lang, "voice": VOICE, "speed": 1.0}, [100], [AIRY], [False], {}

    def hear():
        for line in lines:
            number, _, text = line.strip().partition(" ")
            with news:
                if number == "-":
                    valid.clear()
                    ahead.clear()
                    tell(str(last[0]))
                elif number == "~":              # so many steps faster than usual, from the next sentence on
                    how["speed"] = 1.12 ** int(text)
                elif number == "%":
                    loud[0] = int(text)
                elif number == "*":
                    airy[0] = max(0, min(100, int(text)))
                elif number == "@":
                    how["voice"] = int(text) if text.isdecimal() and int(text) < TEN else VOICE
                elif number == "#":
                    how["lang"] = text
                elif number == "&":
                    shown[0] = text == "1"
                elif number == "+" or number.isdigit():
                    known = ahead and (ahead[0].text, ahead[0].how) == (text, how)
                    one = ahead[0] if known else Job(text, dict(how), number != "+" and not valid)
                    ahead[:] = [one] * (number == "+")
                    if number != "+":
                        last[0], one.number, one.loud, one.airy = int(number), number, loud[0], airy[0]
                        valid.append(one)
                news.notify_all()
        with news:
            over.append(True)
            news.notify_all()

    def next_one():
        return next((one for one in (*valid, *ahead) if len(one.made) < len(one.pieces)), None)

    def make():
        try:
            while True:
                with news:
                    news.wait_for(next_one)
                    one = next_one()
                at, began = len(one.made), time.monotonic()
                sound = voice.make(one.pieces[at], **one.how, rest=REST if at == len(one.pieces) - 1 else BREATH)
                with news:
                    one.took += time.monotonic() - began
                    one.made.append(sound)
                    news.notify_all()
        except Exception as error:              # whatever it is, the voice of the system goes on
            with news:
                broken.append(error)
                news.notify_all()

    def sounds(one, samples, rate, begins):
        """The sound of a piece as it is heard, in blocks."""
        samples = softer(samples, one.loud)
        if not one.airy:
            return [samples]
        room = rooms.get((rate, one.airy)) or rooms.setdefault((rate, one.airy), Air(rate, one.airy))
        if begins:
            room.left = []
        return room.blocks(samples)

    for work in (hear, make):
        threading.Thread(target=work, daemon=True).start()
    while True:
        with news:
            news.wait_for(lambda: valid or over or broken)
            if not valid and not broken:
                return
            one = valid[0] if valid else None
        wanted, played = lambda: bool(valid) and valid[0] is one, array("h")
        for at in range(len(one.pieces) if one else 0):
            with news:
                news.wait_for(lambda: len(one.made) > at or broken or not wanted())
                if not wanted() or len(one.made) <= at:
                    break
                samples, rate = one.made[at]
            blocks = sounds(one, samples, rate, not at)
            if to:
                for samples in blocks:
                    played += samples
            else:
                if shown[0]:                    # less than 20,000 samples a second tell nothing about the high sounds
                    step = max(1, rate // 20_000)
                    tell(f"sound {rate // step} {b64encode(samples[::step].tobytes()).decode()}")
                speaker.play(blocks, rate, wanted)
        more = ""
        with news:
            if broken and (not one or wanted() and len(one.made) < len(one.pieces)):
                raise RuntimeError(str(broken[0]) or type(broken[0]).__name__)
            if one and wanted():
                if to:
                    with wave.open(to, "wb") as file:
                        file.setparams((1, 2, rate, 0, "NONE", ""))
                        file.writeframes(played.tobytes())
                    more = f" {len(played) / rate:.2f} {one.took:.2f}"
                valid.pop(0)
                tell(one.number + more)


def first():
    """Somebody waits for the voice: Windows is not to save power with it, which took twice as long when the computer had other work, too."""
    class How(ctypes.Structure):
        _fields_ = [("version", ctypes.c_uint32), ("control", ctypes.c_uint32), ("state", ctypes.c_uint32)]
    if sys.platform == "win32":
        windows = ctypes.WinDLL("kernel32")
        windows.GetCurrentProcess.restype, how = ctypes.c_void_p, How(1, 1, 0)
        this = ctypes.c_void_p(windows.GetCurrentProcess())
        windows.SetProcessInformation(this, 4, ctypes.byref(how), ctypes.sizeof(how))       # ProcessPowerThrottling
        windows.SetPriorityClass(this, 0x8000)                                              # a little above the usual one


def main(library, folder, lang, sink="", *to):
    sys.stdin.reconfigure(encoding="utf-8", errors="replace")

    def tell(text):
        sys.stdout.write(text + "\n")           # in one piece, because two threads tell something
        sys.stdout.flush()
    try:
        first()
        voice = (Supertonic if os.path.isfile(os.path.join(folder, FILES["tts_json"])) else Kokoro)(library, folder, lang)
        tell("ready")
        serve(voice, Winmm() if sys.platform == "win32" else Pulse(sink), sys.stdin, tell, to[1] if len(to) == 2 and to[0] == "--to" else "",
              lang)
    except (OSError, RuntimeError, AttributeError, ImportError) as error:
        tell("problem " + " ".join(str(error).split()))


if __name__ == "__main__":
    main(*sys.argv[1:])
