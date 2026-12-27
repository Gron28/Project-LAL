"""Tries hearing, speaking and the entry on the desktop on Linux for real, in the container of live_linux.py. Nobody hears or sees anything of it:
what is played goes through PulseAudio into the recogniser, and espeak-ng answers into the same room, which exists only in the memory.

    docker run --rm --init --memory 2500m --network none -v "$PWD:/air:ro" -v KIT:/kit:ro -v CLIPS:/clips:ro -v OUT:/out \\
        lal-air-linux sh /air/test/air/linux/start.sh python3 /air/test/air/linux/live_talk.py

KIT is the recogniser for Linux, as `air voice` leaves it in <data folder>/voice. CLIPS holds the sentences that are said here, each as a sound file
with the name that play() looks for; any voice will do. OUT gets a picture of the screen after each step. Names of parts after it try only these:
hearing speaking entry.
"""
from contextlib import suppress
from difflib import SequenceMatcher
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import threading
import time
import wave

from live_linux import FOLDER, HERE, Hand, Phone, expect, results, until
from gi.repository import Gdk
from air.basics import plain
from air.voice import Ears
from air.voice.mouth import Mouth

START = [sys.executable, str(HERE.parents[2] / "src" / "start.py")]
KIT, CLIPS, OUT = Path(os.environ.get("KIT", "/kit")), Path(os.environ.get("CLIPS", "/clips")), Path("/out/talk")
SAID = {"en": ("Draw a circle.", "Make it bigger.", "Undo that.", "What time is it?", "Open the calculator and press seven.", "Yes.", "Stop!",
               "Goodbye, hang up."),
        "es": ("Dibujá un círculo.", "Hacelo más grande.", "Deshacé eso.", "¿Qué hora es?", "Abrí la calculadora y presioná siete.", "¡Pará!",
               "Chau, cortá.")}
ALOUD = {"en": ("It is a quarter past four. The circle is on the sheet, and the file is in your folder.", "Stop!"),
         "es": ("Son las cuatro y cuarto. El círculo está en la hoja, y el archivo está en tu carpeta.", "¡Pará!")}


class Room:
    """A loudspeaker, a microphone that hears it more quietly than somebody who speaks beside it, and the faint noise that every room has."""

    def __init__(self):
        def run(*command):
            return subprocess.run(command, check=True, timeout=15, stdin=subprocess.DEVNULL, capture_output=True, text=True).stdout
        run("pulseaudio", "-n", "--daemonize=yes", "--exit-idle-time=-1", f"--log-target=file:{FOLDER / 'pulse.log'}",
            "-L", "module-native-protocol-unix", "-L", "module-null-sink sink_name=loudspeaker", "-L", "module-null-sink sink_name=air",
            "-L", "module-loopback source=loudspeaker.monitor sink=air latency_msec=30")
        run("pactl", "set-default-sink", "loudspeaker")
        run("pactl", "set-default-source", "air.monitor")
        run("pactl", "set-sink-input-volume", run("pactl", "list", "short", "sink-inputs").split()[0], "-12dB")
        self.noise = subprocess.Popen(["pacat", "--playback", "--device=air", "--raw", "--format=s16le", "--rate=16000", "--channels=1",
                                       "--latency-msec=100"], stdin=subprocess.PIPE)
        threading.Thread(target=self.hiss, daemon=True).start()
        self.spoke, self.wire = 0.0, subprocess.Popen(["parec", "--device=loudspeaker.monitor", "--raw", "--format=s16le", "--rate=8000",
                                                       "--channels=1", "--latency-msec=50"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
        threading.Thread(target=self.listen, daemon=True).start()

    def listen(self):
        """When something came out of the loudspeaker last."""
        while part := self.wire.stdout.read(800):
            if max(abs(int.from_bytes(part[at:at + 2], "little", signed=True)) for at in range(0, len(part) - 1, 8)) > 1000:
                self.spoke = time.monotonic()

    def hiss(self):
        chance = random.Random(1)
        parts = [b"".join(int(chance.gauss(0, 12)).to_bytes(2, "little", signed=True) for _ in range(1600)) for _ in range(30)]
        with suppress(OSError):
            while True:
                self.noise.stdin.write(chance.choice(parts))

    def play(self, text, lang="en"):
        """Somebody says this. Returns the moment in which the last word was over."""
        file = CLIPS / f"{lang}-{hashlib.md5(text.encode()).hexdigest()[:10]}.wav"
        with wave.open(str(file)) as sound:
            rate, frames = sound.getframerate(), sound.readframes(sound.getnframes())
        loud = max(at for at in range(0, len(frames), 2) if abs(int.from_bytes(frames[at:at + 2], "little", signed=True)) > 600) // 2
        subprocess.run(["paplay", "--device=air", "--latency-msec=50", str(file)], check=True, timeout=20, stdin=subprocess.DEVNULL)
        return time.monotonic() - (len(frames) // 2 - loud) / rate

    def close(self):
        self.noise.kill()
        self.wire.kill()
        subprocess.run(["pulseaudio", "--kill"], timeout=10, check=False)


class Listening:
    """The ears of a call, as call.py uses them."""

    def __init__(self, lang):
        self.heard, self.troubles, self.loud, self.stop = [], [], 0.0, threading.Event()
        self.ears, began = Ears(KIT, lang, self.stop), time.monotonic()
        expect(f"it can hear ({lang})", self.ears.ready(), "")
        self.thread = threading.Thread(target=self.ears.follow, daemon=True, kwargs={
            "said": lambda text: self.heard.append((time.monotonic(), text)), "level": self.level, "trouble": self.troubles.append})
        self.thread.start()
        until(lambda: self.ears.loaded, True, 30)
        print(f"         the recogniser is there after {time.monotonic() - began:.1f} s")

    def level(self, loud):
        self.loud = max(self.loud, loud)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.stop.set()
        self.thread.join(5)
        self.ears.close()
        expect("the microphone had no trouble", self.troubles, [])

    def next(self, before, seconds=6):
        """(when, what) is heard after so many others."""
        return (until(lambda: self.heard[before:], bool, seconds) or [(time.monotonic(), "")])[0]


def bare(text):
    return plain(text).strip(" .!?¿¡")


def hearing():
    for lang, texts in SAID.items():
        with Listening(lang) as l:
            for text in texts:
                before = len(l.heard)
                end = room.play(text, lang)
                when, got = l.next(before)
                expect(f"“{text}” is heard as “{got}”, {when - end:.2f} s after its last word",
                       SequenceMatcher(None, bare(text), bare(got)).ratio(), lambda alike: alike > 0.85)
                time.sleep(0.5)


def speaking():
    for lang, (text, stop) in ALOUD.items():
        with Listening(lang) as l:
            mouth = Mouth(lang)
            mouth.told = l.ears.hears
            expect(f"it can speak ({lang})", mouth.ready(), "")
            time.sleep(1)
            l.loud, began = 0, time.monotonic()
            mouth.say(text)
            expect("its voice can be heard", until(lambda: l.loud > 0.2, True, 3), True)
            first = time.monotonic() - began
            until(lambda: mouth.busy, False, 30)
            print(f"         the first sound after {first:.2f} s, all of it after {time.monotonic() - began:.1f} s")
            time.sleep(2.5)
            expect("its own voice is not taken for the owner's", [text for _, text in l.heard], [])
            before = len(l.heard)
            mouth.say(" ".join([text] * 3))
            time.sleep(2)
            end = room.play(stop, lang)
            when, got = l.next(before, 4)
            expect(f"“{stop}” over its voice is heard as “{got}”, {when - end:.2f} s after the word", bare(got), bare(stop))
            began = time.monotonic()
            mouth.hush()
            until(lambda: mouth.busy, False, 2)
            print(f"         silent {time.monotonic() - began:.2f} s after it was told so")
            time.sleep(0.4)
            l.loud = 0
            time.sleep(0.6)
            expect("nothing more of it is heard", l.loud, lambda loud: loud < 0.1)
            mouth.close()


class Caller(Phone):
    """The window of a call that the program itself has opened, and somebody's hand."""

    def __init__(self):
        self.hand, self.scale = Hand(), 1

    def names(self):
        with suppress(LookupError, RuntimeError, ValueError):
            return [name for _, name in self.told_aloud()]
        return []


def home(name):
    """A data folder for the program, in which the recogniser lies already."""
    folder = Path(tempfile.mkdtemp(prefix=f"{name}-", dir=FOLDER))
    (folder / "voice").symlink_to(KIT)
    (folder / "settings.json").write_text(json.dumps({"map": "no", "online": "no", "folder": str(folder / "files")}))
    os.environ["LAL_AIR_HOME"] = str(folder)
    return folder


def picture(name, box=None):
    """Of the whole screen. Returns the pixels in this part of it."""
    screen = Gdk.get_default_root_window()
    if name:
        OUT.mkdir(parents=True, exist_ok=True)
        Gdk.pixbuf_get_from_window(screen, 0, 0, screen.get_width(), screen.get_height()).savev(str(OUT / f"{name}.png"), "png", [], [])
    if box:
        part = Gdk.pixbuf_get_from_window(screen, *box)
        pixels, across, row = part.get_pixels(), part.get_n_channels(), part.get_rowstride()
        return [pixels[y * row + x * across:y * row + x * across + 3] for y in range(box[3]) for x in range(box[2])]


def entry():
    """“air shortcut”: the entry on the desktop and in the menu, started as a desktop does it."""
    home("entry")
    (Path.home() / "Desktop").mkdir(exist_ok=True)
    air = lambda *words: subprocess.run([*START, *words], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)
    entries = [Path.home() / "Desktop" / "lal-air.desktop", Path.home() / ".local/share/applications/lal-air.desktop"]
    said = air("shortcut")
    expect("the entry is made", (said.stdout.strip(), [file.exists() for file in entries]),
           ("“LAL Air” is on the desktop. A double click opens the call.", [True, True])) or print(said.stderr)
    for file in entries:
        checked = subprocess.run(["desktop-file-validate", str(file)], capture_output=True, text=True, timeout=10)
        expect(f"{file.parent.name}/{file.name} follows the rules", (checked.returncode, checked.stdout.strip()), (0, ""))
    print(entries[0].read_text())
    caller = Caller()
    running = lambda: subprocess.run(["pgrep", "-f", f"{START[1]} call"], capture_output=True, text=True).stdout.split()
    windows = lambda: subprocess.run(["xdotool", "search", "--onlyvisible", "--name", "."], capture_output=True, text=True).stdout.split()
    for command in (["gtk-launch", "lal-air"], ["gio", "launch", str(entries[0])]):
        before, began = len(windows()), time.monotonic()
        launch = lambda: subprocess.run(command, stdin=subprocess.DEVNULL, stdout=open(FOLDER / "entry.txt", "ab"), stderr=subprocess.STDOUT,
                                        timeout=10, cwd="/")         # not a pipe: the program that is started would hold it open
        launch()
        if not expect(f"{command[0]} opens the window", bool(until(caller.place, bool, 15)), True):
            print((FOLDER / "entry.txt").read_text(errors="replace")[-1500:])
            continue
        print(f"         after {time.monotonic() - began:.2f} s")
        until(lambda: "Talk to LAL Air" in caller.names(), True, 25)
        picture(f"entry {command[0]}")
        process = running()
        terminal = subprocess.run(["ps", "-o", "tty=", "-p", ",".join(process) or "1"], capture_output=True, text=True).stdout.split()
        expect("one program, one window and no terminal", (len(process), len(windows()) - before, terminal), (1, 1, ["?"]))
        launch()
        time.sleep(3)
        expect("a second start shows the same window", (running(), len(windows()) - before), (process, 1))
        caller.press("close")
        expect("it ends with its window", until(lambda: (running(), caller.place()), ([], None), 12), ([], None))
    air("shortcut", "remove")
    expect("the entry is taken away", [file.exists() for file in entries], [False, False])


if __name__ == "__main__":
    os.environ["AIR_LIVE"] = str(FOLDER)
    room, began = Room(), time.monotonic()
    try:
        for part in [part for part in (hearing, speaking, entry) if part.__name__ in sys.argv[1:]] or (hearing, speaking, entry):
            print(part.__name__, flush=True)
            try:
                part()
            except (LookupError, RuntimeError, StopIteration, AttributeError, IndexError, TypeError, OSError, subprocess.SubprocessError) as error:
                expect(f"{part.__name__} went through", f"{type(error).__name__}: {error}", "")
    finally:
        room.close()
    wrong = [what for what, good in results if not good]
    print(f"{len(results) - len(wrong)} of {len(results)} right in {time.monotonic() - began:.0f} s"
          + (": wrong are " + "; ".join(wrong) if wrong else ""))
    sys.exit(bool(wrong))
