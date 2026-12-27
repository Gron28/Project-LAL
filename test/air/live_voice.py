"""Hearing and speaking with the real recogniser and the real voices of Windows, but without a microphone and without a sound.

    python test/air/live_voice.py get MODELS en|es       fetches the recogniser into the folder MODELS, as the program does
    python test/air/live_voice.py clips CLIPS                            voices of Windows say the commands below into sound files
    python test/air/live_voice.py hear MODELS CLIPS en|es   how many words are wrong, and the time
    python test/air/live_voice.py call MODELS CLIPS en|es DECIBELS [plain]    a call of half a minute, put together from sound files: sentences,
        somebody who talks in the background, and its own voice, louder than the owner by so many decibels. The echo goes through the
        cancellation of Windows, or not (plain).
    python test/air/live_voice.py speak                                  the helper that reads aloud, with its sound going nowhere

The voices of a computer speak more clearly than people do, so expect more mistakes in real life.
"""
from array import array
import ctypes
import math
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import time
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from air.basics import plain
from air.owner import Silent
from air.voice import Ears, Mouth, mouth
from air.voice.turns import RATE
from test_voice import Filter

# What is said, and what somebody would type for it when that is not the same.
COMMANDS = {"en": """open the calculator and press seven | open the calculator and press 7
where is the export button | where is the export button?
open notepad
close the window
scroll down
press the save button | press the Save button
turn on dark mode
turn off the wifi
open the browser and search for the weather in Bristol
take a screenshot
switch to Firefox
type good morning into the search field and press enter
open settings and turn on bluetooth
set the volume to forty | set the volume to 40
maximize the window
search youtube for jazz music
remind me in ten minutes to call Anna | remind me in 10 minutes to call Anna
select all the text and copy it
open the file menu | open the File menu
save it as shopping list
double click the report
stop
what time is it | what time is it?
press control s | press ctrl+s""", "es": """abrí la calculadora y presioná siete | abrí la calculadora y presioná 7
dónde está el botón de exportar | ¿dónde está el botón de exportar?
abrí el bloc de notas
cerrá la ventana
abrí el navegador y buscá el clima
presioná el botón guardar | presioná el botón Guardar
activa el modo oscuro
apaga el wifi
abre la configuración y activa el bluetooth
sacá una captura de pantalla
cambia a Firefox
buscá receta de pan en YouTube
abre el menú archivo | abre el menú Archivo
pon el volumen en cuarenta | pon el volumen en 40
maximiza la ventana
qué hora es | ¿qué hora es?
recordame en diez minutos llamar a Ana | recordame en 10 minutos llamar a Ana
selecciona todo el texto
guardalo como lista de compras
baja un poco
espera tres segundos | espera 3 segundos
haz clic en siguiente | haz clic en Siguiente
presioná enter
para"""}
COMMANDS = {lang: [(line.split(" | ")[0], line.split(" | ")[-1]) for line in lines.splitlines()] for lang, lines in COMMANDS.items()}
VOICES = {"en": (("david", "Microsoft David Desktop", 0), ("zira", "Microsoft Zira Desktop", 1)),
          "es": (("helena", "Microsoft Helena Desktop", 0), ("helena2", "Microsoft Helena Desktop", 2))}
SCREEN = {"en": ["Firefox", "Notepad", "Calculator", "Export", "Save", "Bluetooth", "File", "Report"],
          "es": ["Firefox", "Bloc de notas", "Calculadora", "Exportar", "Guardar", "Bluetooth", "Archivo", "Siguiente"]}
SAME = {"seven": "7", "ten": "10", "forty": "40", "siete": "7", "diez": "10", "cuarenta": "40", "tres": "3", "wi": "wifi", "fi": "",
        "control": "ctrl", "note": "notepad", "pad": "", "you": "youtube", "tube": ""}
# A call: what the owner says, what LAL Air says, and somebody else in the background. The second and the third answer are interrupted.
CALL = {"en": (("Could you start Paint and make a circle?", "What is the weather like in Bristol tomorrow?", "Stop.",
                "No, open the browser instead.", "Thank you, that is all."),
               ("I opened paint and I am drawing the circle now.", "It will be cloudy in Bristol tomorrow, with some rain in the afternoon and "
                "about 12 degrees.", "The letter is ready. It says that the heating has been broken since Monday."),
               ("And then we went to the market and bought some apples and pears for the cake.",)),
        "es": (("Abrí el Paint y dibujá un círculo.", "¿Qué tiempo va a hacer mañana en Rosario?", "Pará.", "No, mejor abrí el navegador.",
                "Gracias, eso es todo."),
               ("Abrí el Paint y estoy dibujando el círculo.", "Mañana va a estar nublado en Rosario, con algo de lluvia por la tarde y unos 12 "
                "grados.", "La carta está lista. Dice que la calefacción está rota desde el lunes."),
               ("Y después fuimos al mercado y compramos manzanas y peras para la torta.",))}

WRITE = """
Add-Type -AssemblyName System.Speech
$form = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, 'Sixteen', 'Mono')
$voice = New-Object System.Speech.Synthesis.SpeechSynthesizer
foreach ($line in [System.IO.File]::ReadAllLines($env:LIST)) {
    $file, $name, $rate, $text = $line.Split([char]9)
    $voice.SelectVoice($name); $voice.Rate = [int]$rate
    $voice.SetOutputToWaveFile($file, $form); $voice.Speak($text); $voice.SetOutputToNull()
}
"""


def clips(folder):
    rows = []
    for lang, voices in VOICES.items():
        for name, voice, rate in voices:
            (folder / name).mkdir(parents=True, exist_ok=True)
            rows += [f"{folder.resolve() / name / f'{i:02}.wav'}\t{voice}\t{rate}\t{said}" for i, (said, _) in enumerate(COMMANDS[lang])]
        for who, said in enumerate(CALL[lang]):
            _, voice, rate = voices[who % 2]
            (folder / "call").mkdir(exist_ok=True)
            rows += [f"{folder.resolve() / 'call' / f'{lang}-{who}-{i}.wav'}\t{voice}\t{rate}\t{one}" for i, one in enumerate(said)]
    with tempfile.TemporaryDirectory() as room:
        note = Path(room, "list.tsv")
        note.write_text("\n".join(rows), encoding="utf-8")
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", WRITE], env={**os.environ, "LIST": str(note)}, check=True)
    print(len(rows), "clips")


def words(text):
    """What counts as the same: signs and capitals do not matter, and “forty” is 40."""
    return [word for word in (SAME.get(word, word) for word in "".join(c if c.isalnum() else " " for c in plain(text)).split()) if word]


def wrong(right, heard):
    """How many words are wrong, missing or too many."""
    row = list(range(len(heard) + 1))
    for i, x in enumerate(right, 1):
        before, row = row, [i]
        for j, y in enumerate(heard, 1):
            row.append(min(before[j - 1] + (x != y), before[j] + 1, row[-1] + 1))
    return row[-1]


def sound(path):
    with wave.open(str(path)) as file:
        return file.readframes(file.getnframes())


class Replay:
    """A clip at the pace of a microphone, and then the quiet of a room."""

    def __init__(self, pcm):
        self.pcm = pcm

    def problem(self):
        return ""

    def blocks(self):
        started, chance = time.perf_counter(), random.Random(1)
        for n in range(10 ** 6):
            time.sleep(max(0.0, started + (n + 1) * 0.05 - time.perf_counter()))
            yield self.pcm[n * 1600:(n + 1) * 1600] or b"".join(int(chance.gauss(0, 12)).to_bytes(2, "little", signed=True) for _ in range(800))


def last_loud(pcm):
    """The second in which a clip ends to speak."""
    return max(i for i in range(0, len(pcm), 2) if abs(int.from_bytes(pcm[i:i + 2], "little", signed=True)) > 600) / 2 / RATE


def noises():
    chance = random.Random(2)
    sample = lambda value: int(max(-32000, min(32000, 32000 * value))).to_bytes(2, "little", signed=True)
    made = lambda seconds, wave: b"".join(sample(wave(i / RATE)) for i in range(int(RATE * seconds)))
    quiet = made(0.5, lambda t: chance.gauss(0, 0.0005))
    return {"silence": quiet * 6, "fan": made(3, lambda t: chance.gauss(0, 0.03)), "hum": made(3, lambda t: 0.2 * math.sin(314 * t)),
            "clicks": (quiet + made(0.01, lambda t: chance.gauss(0, 0.5))) * 5,
            "knocking": (made(0.15, lambda t: 0.6 * math.exp(-30 * t) * math.sin(1200 * t)) + made(0.15, lambda t: 0)) * 8,
            "breath": made(3, lambda t: chance.gauss(0, 0.05) * max(0, math.sin(2.5 * t)) ** 2),
            "melody": made(4, lambda t: 0.2 * abs(math.sin(6 * t)) * math.sin(2 * math.pi * (262, 330, 392, 523)[int(t * 2) % 4] * t))}


def memory(process):
    """The most memory that a program had so far, in MB. Only on Windows."""
    if sys.platform != "win32":
        return 0
    counters = (ctypes.c_size_t * 9)(72)
    ctypes.WinDLL("psapi").GetProcessMemoryInfo(ctypes.c_void_p(int(process._handle)), counters, 72)
    return counters[1] >> 20


def processor():
    """How long the processor had nothing to do so far, and how long it has existed. Only on Windows."""
    if sys.platform != "win32":
        return 0, 0
    idle, system, user = (ctypes.c_uint64() for _ in range(3))
    ctypes.WinDLL("kernel32").GetSystemTimes(ctypes.byref(idle), ctypes.byref(system), ctypes.byref(user))
    return idle.value, system.value + user.value


def hear(models, folder, lang):
    ears = Ears(models, lang)
    if problem := ears.missing():
        sys.exit(problem)
    started, before = time.perf_counter(), processor()
    ears.hear([sound(folder / VOICES[lang][0][0] / "02.wav")])
    print(f"{lang}: the first words after {time.perf_counter() - started:.1f} s, with loading")
    for title, names in (("without names", ()), ("with names of the screen", SCREEN[lang])):
        errors = total = 0
        work = length = 0.0
        for name, _, _ in VOICES[lang]:
            for i, (said, _) in enumerate(COMMANDS[lang]):
                pcm = sound(folder / name / f"{i:02}.wav")
                started = time.perf_counter()
                text = ears.hear([pcm], hints=names)
                work, length = work + time.perf_counter() - started, length + len(pcm) / 2 / RATE
                missed = wrong(words(said), words(text))
                errors, total = errors + missed, total + len(words(said))
                if missed:
                    print(f"  {name:8} {said} -> {text or '(nothing)'}")
        print(f"{title}: {errors} of {total} words wrong ({100 * errors / total:.1f} %), {work / length:.2f} s of work for a second of sound")
    for name, pcm in noises().items():
        print(f"  {name}: {ears.hear([pcm]) or '(nothing)'}")
    for i in (0, 8, 16):
        pcm = sound(folder / VOICES[lang][0][0] / f"{i:02}.wav")
        ears.microphone, started = Replay(pcm), time.perf_counter()
        text = ears.listen()
        late = time.perf_counter() - started - last_loud(pcm)
        print(f"  at the pace of a person: {late:.2f} s from the end of speech to “{text}” ({last_loud(pcm):.1f} s long)")
    idle, whole = (now - then for now, then in zip(processor(), before))
    print(f"the recogniser needed {memory(ears.process)} MB of memory at most; the processor was {100 - 100 * idle / (whole or 1):.0f} % busy in all")
    ears.close()


def through_a_room(samples, gain):
    """As a voice comes back from a small loudspeaker and from the walls, 60 ms later."""
    out, high, low, last = [0.0] * (len(samples) + 3400), 0.0, 0.0, 0.0
    for i, now in enumerate(samples):
        high, last = 0.9 * (high + now - last), now
        low += 0.75 * (high - low)
        for late, part in ((960, 1.0), (1073, 0.5), (1201, -0.4), (1357, 0.3), (1643, 0.2), (2161, -0.12), (2963, 0.07)):
            out[i + late] += gain * part * low
    return out


class Scene:
    """The microphone in a call, at the pace of life. Its own voice falls silent soon after hush()."""

    def __init__(self, folder, lang, louder, clean):
        said = lambda who, i: list(array("h", sound(folder / "call" / f"{lang}-{who}-{i}.wav")))
        self.filter, self.clean, self.silent, self.ears = Filter() if clean else None, clean, 0.0, None
        self.others, self.own, self.owner, at = [], [], [], 1.0
        for i in range(5):
            samples = said(0, i)
            while abs(samples[-1]) < 500:
                samples.pop()
            if i:                               # an answer first; the owner waits for the first one and speaks over the next two
                played = said(1, min(i - 1, 2))
                self.own.append((at + 0.8, played, through_a_room(played, 10 ** (louder / 20)), CALL[lang][1][min(i - 1, 2)]))
                at += 0.8 + (2.7 if 1 < i < 4 else len(played) / RATE + 0.6)
            self.owner.append((at, at + len(samples) / RATE, CALL[lang][0][i]))
            self.others.append((at, samples))
            at += len(samples) / RATE
        self.others += [(second, [sample * 0.12 for sample in said(2, 0)]) for second in range(4, int(at), 9)]
        self.length = at + 2

    def problem(self):
        return ""

    def now(self):
        return time.perf_counter() - self.started

    def hush(self):
        self.silent = self.now() + 0.05

    def blocks(self):
        chance, told, self.started = random.Random(1), None, time.perf_counter()
        for begin in range(0, int(self.length * RATE), 800):
            while self.now() < (begin + 800) / RATE:
                time.sleep(0.004)
                yield b""
            heard, played, saying = [chance.gauss(0, 12) for _ in range(800)], [0.0] * 800, ""
            for at, samples in self.others:
                add(heard, samples, begin - int(at * RATE))
            for at, bare, echo, text in self.own:
                if not at < self.silent < begin / RATE:
                    add(heard, echo, begin - int(at * RATE))
                    add(played, bare, begin - int(at * RATE))
                    saying = text if at - 0.1 <= begin / RATE < at + len(bare) / RATE else saying
            if saying != told:
                told = saying
                self.ears.hears(saying)
            heard, played = (array("h", (int(max(-32767, min(32767, x))) for x in samples)).tobytes() for samples in (heard, played))
            yield self.filter.take(heard, played) if self.filter else heard
        self.ears.stop.set()
        yield b""


def add(mixed, samples, first):
    """Lays the samples from number `first` on over what is there."""
    for i in range(max(0, -first), min(len(mixed), len(samples) - first)):
        mixed[i] += samples[first + i]


def call(models, folder, lang, louder, plain):
    ears = Ears(models, lang)
    if problem := ears.missing():
        sys.exit(problem)
    scene, log = Scene(folder, lang, louder, not plain), []
    ears.clean, ears.microphone, scene.ears = not plain, scene, ears
    ears._start()
    time.sleep(2)               # loading is no part of the call
    before = processor()

    def part(text):
        log.append((scene.now(), "part", text))
        if text:
            scene.hush()

    ears.follow(lambda text: log.append((scene.now(), "said", text)), part, scene.hush)
    idle, whole = (now - then for now, then in zip(processor(), before))
    print(f"{lang}, its own voice {louder:+.0f} dB, {'plain' if plain else 'without echo'};",
          f"the processor was {100 - 100 * idle / (whole or 1):.0f} % busy in all")
    said = [(at, text) for at, what, text in log if what == "said"]
    for begins, ends, text in scene.owner:
        found = next((one for one in said if begins < one[0] < ends + 3), None)
        if found:
            said.remove(found)
        first = next((at for at, what, heard in log if what == "part" and begins < at and plain_word(heard) in ("stop", "para")), None)
        print(f"  {text} -> {found[1] if found else '(nothing)'}", f"{found[0] - ends:.2f} s after its end" if found else "",
              f"(noticed {first - ends:+.2f} s)" if first and text in ("Stop.", "Pará.") else "")
    print("  taken for a request, but not said by the owner:", ", ".join(text for _, text in said) or "nothing")
    ears.close()


def plain_word(text):
    return "".join(filter(str.isalpha, plain(text)))


def speak():
    """The real helper. Its script is changed in one place, so that no sound can come out."""
    aloud = "$voice.SetOutputToDefaultAudioDevice()"
    if mouth.SCRIPT.count(aloud) != 1:
        sys.exit("the script has changed: nothing was started, because it could make a sound")
    mouth.SCRIPT = mouth.SCRIPT.replace(aloud, "$voice.SetOutputToNull()")
    for lang, text in (("en", "The answer is 42. This is a “second” sentence, with an apostrophe: it's here. Done."),
                       ("es", "¿Qué hora es? Son las tres. Mañana llueve.")):
        made, started = Mouth(lang), time.perf_counter()
        print(lang, "ready:", made.ready() or "yes", f"after {time.perf_counter() - started:.2f} s")
        started = time.perf_counter()
        made.say(text)
        while made.busy:
            time.sleep(0.01)
        print(f"  {made.speaker.spoken} of {made.speaker.number} sentences in {time.perf_counter() - started:.2f} s, without a sound")
        made.say("A very long story follows. " * 200)
        time.sleep(0.3)
        started = time.perf_counter()
        made.hush()
        print(f"  silent after {(time.perf_counter() - started) * 1000:.0f} ms; still running: {made.speaker.process is not None}")
        made.close()


def main(what="", *given):
    if what == "speak":
        return speak()
    if what == "clips" and given:
        return clips(Path(given[0]))
    if what == "get" and len(given) > 1:
        owner = Silent(["yes"])
        print(Ears(given[0], given[1]).fetch(owner), owner.asked[:1], *owner.texts()[-2:], sep="\n")
    elif what == "hear" and len(given) > 2:
        hear(given[0], Path(given[1]), given[2])
    elif what == "call" and len(given) > 3:
        call(given[0], Path(given[1]), given[2], float(given[3]), "plain" in given)
    else:
        print(__doc__)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(*sys.argv[1:])
