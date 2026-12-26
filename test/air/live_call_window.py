"""The window of a call with the real screen helper of Windows. Its buttons get messages: no key, no click and no sound.

    python test/air/live_call_window.py [FOLDER] [looks] [presses] [letters] [calm] [ends] [back] [again] [names] [models]
        on a desktop of its own that nobody sees; without a word all parts. The pictures of every state go to FOLDER.
    python test/air/live_call_window.py keyboard
        over the real screen, for about five seconds: does the window get the keyboard once, and does the small window leave it alone?
"""
from array import array
import base64
import ctypes
from ctypes import wintypes
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from unittest import mock
import zlib

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "src"), str(HERE / "linux")]
from air.desktop import windows  # noqa: E402
from air.desktop.link import Link  # noqa: E402
from air.speech import CALL, SENTENCES
from calls import work  # noqa: E402
from practice import unseen  # noqa: E402

HWND, UINT, ANY = wintypes.HWND, wintypes.UINT, ctypes.c_void_p
user, gdi = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
EACH = ctypes.WINFUNCTYPE(ctypes.c_bool, HWND, wintypes.LPARAM)
for name, back, takes in (("SendMessageW", ctypes.c_ssize_t, [HWND, UINT, ANY, ANY]), ("PostMessageW", wintypes.BOOL, [HWND, UINT, ANY, ANY]),
                          ("GetWindowDC", wintypes.HDC, [HWND]), ("PrintWindow", wintypes.BOOL, [HWND, wintypes.HDC, UINT]),
                          ("GetWindowThreadProcessId", wintypes.DWORD, [HWND, ANY]), ("GetParent", HWND, [HWND]), ("GetForegroundWindow", HWND, []),
                          ("GetWindowLongW", ctypes.c_long, [HWND, ctypes.c_int]), ("GetWindowRect", wintypes.BOOL, [HWND, ANY])):
    getattr(user, name).restype, getattr(user, name).argtypes = back, takes
gdi.CreateCompatibleDC.restype, gdi.CreateCompatibleDC.argtypes = wintypes.HDC, [wintypes.HDC]
gdi.CreateCompatibleBitmap.restype, gdi.CreateCompatibleBitmap.argtypes = wintypes.HBITMAP, [wintypes.HDC, ctypes.c_int, ctypes.c_int]
gdi.SelectObject.argtypes = [wintypes.HDC, ANY]
gdi.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, UINT, UINT, ANY, ANY, UINT]

# What a test needs to see: this computer has one scaling and one set of colours. With AIR_SEEN the window does not stay out of every picture.
STRONG = [("SystemInformation.HighContrast; }", "true; }"), ("SystemColors.WindowText", "Color.White"), ("SystemColors.Window ", "Color.Black "),
          ("SystemColors.HotTrack", "Color.FromArgb(0x75, 0xe9, 0xfc)"), ("SystemColors.HighlightText", "Color.FromArgb(0x26, 0x3b, 0x50)"),
          ("SystemColors.Highlight ", "Color.FromArgb(0x8e, 0xe3, 0xf0) "), ("SystemColors.GrayText", "Color.FromArgb(0xa6, 0xa6, 0xa6)")]
STILL = [("return !SystemParametersInfoW(0x1042, 0, out on, 0) || on;", "return false;")]
results = []


def scaled(factor):
    return [("return wanted * (float)larger", f"return {factor}f * (float)larger")]


def expect(what, true, detail=""):
    results.append(bool(true))
    print(f"{'ok  ' if true else 'FAIL'} {what}" + (f"\n     {detail}" if detail != "" and not true else ""), flush=True)


def until(true, seconds=5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if value := true():
            return value
        time.sleep(0.01)
    return None


def build(folder, changes):
    """The helper of the repository with these changes in call.cs."""
    source = Path(folder) / "source"
    shutil.rmtree(source, ignore_errors=True)
    shutil.copytree(windows.HERE, source, ignore=shutil.ignore_patterns("__pycache__"))
    code = (source / "call.cs").read_text(encoding="utf-8")
    for old, new in changes:
        if old not in code:
            raise SystemExit(f"call.cs has changed: {old}")
        code = code.replace(old, new)
    (source / "call.cs").write_text(code, encoding="utf-8")
    if any(old == "MousePosition" for old, _ in changes):
        cards = (source / "cards.cs").read_text(encoding="utf-8")
        (source / "cards.cs").write_text(cards.replace("MousePosition", "Fingers.Mouse"), encoding="utf-8")
    with mock.patch.object(windows, "HERE", source):
        return windows.build(Path(folder) / "made")


def fingers(folder):
    """Changes with which the helper believes that the mouse is where Hand has put it. The real one belongs to the owner."""
    return [("MousePosition", "Fingers.Mouse"), ("namespace Air\n{\n", '''namespace Air
{
    static class Fingers
    {
        static Point last;
        public static Point Mouse
        {
            get
            {
                try { int[] at = File.ReadAllText(@"%s").Split(' ').Select(int.Parse).ToArray(); last = new Point(at[0], at[1]); }
                catch (IOException) { }                 // it is being written
                return last;
            }
        }
    }

''' % (Path(folder) / "mouse.txt"))]


class Hand:
    """A mouse that nobody sees: what lies below it is asked of Windows, so a press only counts where a real one would."""

    def __init__(self, w, folder):
        self.w, self.file, self.held = w, Path(folder) / "mouse.txt", None
        self.goes(5, 900)

    def below(self):
        """(the window at this place, where that is in it)"""
        place = wintypes.POINT(*self.at)
        window = self.held or user.WindowFromPoint(place)       # a button that is held down keeps the mouse, wherever that goes
        user.ScreenToClient(HWND(window), ctypes.byref(place))
        return window, (place.y & 0xffff) << 16 | place.x & 0xffff

    def goes(self, x, y):
        self.at = int(x), int(y)
        until(self.writes, 1)
        window, place = self.below()
        owner = wintypes.DWORD()
        user.GetWindowThreadProcessId(HWND(window), ctypes.byref(owner))
        if owner.value == self.w.link.process.pid:
            user.PostMessageW(HWND(window), 0x200, 0, place)
        time.sleep(0.03)

    def writes(self):
        try:
            return self.file.write_text("%d %d" % self.at)
        except PermissionError:                             # the helper is reading it at this moment
            return 0

    def holds(self):
        self.held, place = self.below()
        user.PostMessageW(HWND(self.held), 0x201, 1, place)
        time.sleep(0.05)

    def lets_go(self):
        window, place = self.below()
        self.held = None
        user.PostMessageW(HWND(window), 0x202, 0, place)
        time.sleep(0.4)

    def to(self, part, across=0.5, down=0.5):
        a, b, c, d = box_of(part)
        self.goes(a + (c - a) * across, b + (d - b) * down)

    def presses(self):
        """What it has pressed."""
        window, place = self.below()
        user.PostMessageW(HWND(window), 0x201, 1, place)
        user.PostMessageW(HWND(window), 0x202, 0, place)
        time.sleep(0.12)
        return window


class Window:
    """The window of the call as somebody else sees it, and messages to its parts."""

    def __init__(self, folder, changes=(), lang="en", keys=""):
        self.home, self.told, self.last, self.es = Path(folder) / "home", [], None, lang == "es"
        self.home.mkdir(exist_ok=True)
        self.link = Link([build(folder, changes), self.home], show=False, log=Path(folder) / "helper.log")
        self.link.start()
        self.works = self.link.call(lambda *what: self.told.append(what), lang, keys)

    def windows(self, process=None):
        found, wanted = [], (process or self.link.process).pid

        def look(window, _):
            owner = wintypes.DWORD()
            user.GetWindowThreadProcessId(window, ctypes.byref(owner))
            if owner.value == wanted and user.IsWindowVisible(window) and text_of(window) == "LAL Air":
                found.append(window)
            return True
        user.EnumWindows(EACH(look), 0)
        return found

    def parts(self):
        """[(window, text, class, box)] of everything that can be seen in it, boxes in pixels from its corner."""
        found, top = [], self.windows()
        if not top:
            return []
        left, up, _, _ = box_of(top[0])

        def look(part, _):
            if user.IsWindowVisible(part):
                a, b, c, d = box_of(part)
                found.append((part, text_of(part), class_of(part), (a - left, b - up, c - left, d - up)))
            return True
        user.EnumChildWindows(top[0], EACH(look), 0)
        return found

    def shows(self, text):
        return next((part for part in self.parts() if part[1] == text), None)

    def click(self, text):
        user.PostMessageW(until(lambda: self.shows(text))[0], 0xF5, None, None)

    def event(self, what):
        """The next thing the owner did, if it is this."""
        until(lambda: any(one[0] != "typing" for one in self.told), 2)
        self.told[:] = [one for one in self.told if one[0] != "typing"]             # told beside the rest, while something is written
        self.last = self.told.pop(0) if self.told else None
        return self.last == what

    def quiet(self):
        time.sleep(0.15)
        return not self.told

    def words(self):
        """[(text, class, box)] of its parts, without what counts on by itself."""
        return sorted((re.sub(r"\b\d+:\d\d\b", "", text), sort, box) for _, text, sort, box in self.parts())

    def close(self):
        self.link.called = {}
        self.link.close()
        said = Path(self.link.log).read_text(encoding="utf-8", errors="replace").strip()
        expect("the helper reports no error", not said, said)


def text_of(window):
    text = ctypes.create_unicode_buffer(user.SendMessageW(window, 0x0E, None, None) + 1)
    user.SendMessageW(window, 0x0D, len(text), text)
    return text.value.replace("\r\n", "\n").replace("\r", "\n")


def class_of(window):
    """“BUTTON” of WindowsForms10.BUTTON.app.0.141b42a_r6_ad1; the end is another one in each process."""
    name = ctypes.create_unicode_buffer(200)
    user.GetClassNameW(window, name, 200)
    return name.value.upper().partition(".")[2].partition(".")[0]


def box_of(window):
    box = wintypes.RECT()
    user.GetWindowRect(window, ctypes.byref(box))
    return box.left, box.top, box.right, box.bottom


def picture(window, path):
    left, top, right, bottom = box_of(window)
    wide, tall = right - left, bottom - top
    screen = user.GetWindowDC(window)
    memory, paper = gdi.CreateCompatibleDC(screen), gdi.CreateCompatibleBitmap(screen, wide, tall)
    gdi.SelectObject(memory, paper)
    user.PrintWindow(window, memory, 2)
    head = (ctypes.c_uint32 * 10)(40, wide, 2 ** 32 - tall, 1 | 32 << 16, 0, 0, 0, 0, 0, 0)
    data = ctypes.create_string_buffer(wide * tall * 4)
    gdi.GetDIBits(memory, paper, 0, tall, data, head, 0)
    for thing in (paper, memory):
        (gdi.DeleteObject if thing is paper else gdi.DeleteDC)(ANY(thing))
    raw = bytearray(wide * tall * 3)
    raw[0::3], raw[1::3], raw[2::3] = data.raw[2::4], data.raw[1::4], data.raw[0::4]
    rows = b"".join(b"\0" + raw[y * wide * 3:(y + 1) * wide * 3] for y in range(tall))

    def part(name, content):
        return len(content).to_bytes(4) + name + content + zlib.crc32(name + content).to_bytes(4)
    Path(path).write_bytes(b"\x89PNG\r\n\x1a\n" + part(b"IHDR", wide.to_bytes(4) + tall.to_bytes(4) + bytes((8, 2, 0, 0, 0)))
                           + part(b"IDAT", zlib.compress(rows, 1)) + part(b"IEND", b""))
    step = 3 * max(1, min(97, wide * tall // 5000))         # of a small one every point, or its sign is missed
    return len({raw[i:i + 3].hex() for i in range(0, len(raw), step)})


# Every state ----------------------------------------------------------------------------------------------------------------------------------

LONG = ("Now make it blue and write under it in large letters that this is where the new bus stop will be from the first of March, and then save it "
        "in the folder with the plans for the neighbours and tell them",
        "Ahora pintalo de azul y escribí debajo en letras grandes que aquí va a estar la parada nueva del colectivo desde el primero de marzo, y "
        "después guardalo en la carpeta de los planos para los vecinos")
MAIL = ("Dear Ana,\n\nI will be ten minutes late today because the bus did not come. Please begin without me and keep a chair free.\n\n" * 5,
        "Querida Ana:\n\nHoy llego diez minutos tarde porque el colectivo no vino. Empiecen sin mí y guardenme una silla.\n\n" * 5)


def states(w):
    """Shows one state after the other and gives its name each time."""
    link, say = w.link, lambda *both: both[w.es]
    nothing = say("There is no sheet to draw on.", "No hay una hoja para dibujar.")
    drawing = say("Draw a red circle in the middle of the sheet", "Dibujar un círculo rojo en el medio de la hoja")
    yield "01 opened"
    link.call_state("loading", say("Waking the model", "Despertando el modelo"))
    yield "02 getting ready"
    link.call_ask(1, say("Shall I get the speech recogniser? It understands English and Spanish, also mixed, and is 692 MB from pypi.org and huggingface.co. After that it works "
                         "without the internet.",
                         "¿Descargo el reconocedor de voz? Entiende español e inglés, también mezclados, y son 692 MB de pypi.org y huggingface.co. Después funciona sin internet."),
                  ["no", "yes"], [say("Not now", "Ahora no"), say("Get it", "Descargar")], "no")
    yield "03 something is missing"
    link.call_unask()
    link.call_state("loading", say("Getting the speech recogniser: 58 of 692 MB", "Descargando el reconocedor de voz: 58 de 692 MB"))
    yield "04 getting it"
    link.call_state("ready")
    yield "05 ready"
    link.call_state("trouble", say("There is no microphone. Connect one and try again.", "No hay ningún micrófono. Conectá uno y probá de nuevo."))
    yield "06 trouble before"
    link.call_state("listening", seconds=1)
    yield "07 listening"
    w.click("A+")
    yield "07b larger letters"
    w.click("A−")
    link.call_line(1, "you", say("Open Paint and draw a circle", "Abrí Paint y dibujá un círculo"))
    link.call_line(2, "air", say("Opened Paint", "Abrí Paint"), "done")
    link.call_line(3, "air", say("Drew a circle", "Dibujé un círculo"), "done")
    link.call_state("hearing", say("Now make it blue", "Ahora pintalo de azul"))
    loud(link, 0.7)
    yield "08 hearing"
    link.call_state("hearing", LONG[w.es])
    loud(link, 1)
    yield "09 hearing much"
    loud(link, 0, 14)
    link.call_line(4, "you", say("What is the weather like in Lima", "Cómo está el tiempo en Lima"))
    asked = {"request": say("What is the weather like in Lima", "Cómo está el tiempo en Lima"), "phase": "thinking", "seconds": 4}
    link.call_state("thinking", work=asked)
    yield "10 thinking"
    link.call_state("thinking", work={**asked, "phase": "working", "text": say("Thinking", "Pensando"), "seconds": 12,
                                     "then": say("open Spotify", "abrí Spotify")})
    yield "10a thinking for long"
    link.call_line(4, "air", say("the news at eight", "las noticias de las ocho"), "unused")
    yield "10aa heard and not used"
    link.call_line(4, "you", say("What is the weather like in Lima", "Cómo está el tiempo en Lima"))
    reading = [say("Looking for the weather in Lima", "Buscando el tiempo en Lima"), say("Reading page 2 of 3", "Leyendo la página 2 de 3")]
    link.call_state("thinking", work={**asked, "phase": "working", "steps": reading, "marks": ["done", "now"]})
    yield "10b working without a known end"
    link.call_state("speaking", say("Cloudy, 19 degrees. It stays dry today.", "Nublado, 19 grados. Hoy no llueve."))
    loud(link, 0.8)
    yield "11 speaking"
    link.call_sound(16000, hum(2))
    yield "11a speaking with a sound that is known"
    link.call_ask(2, say("Send this message to Ana?", "¿Le mando este mensaje a Ana?"), ["no", "yes"],
                  [say("Do not send", "No mandar"), say("Send", "Mandar")], "no",
                  say("Hi Ana, I will be ten minutes late.", "Hola Ana, llego tarde."))
    link.call_state("listening")
    yield "12 a question"
    link.call_ask(3, say("Send this message to Ana?", "¿Le mando este mensaje a Ana?"), ["no", "yes"],
                  [say("Do not send", "No mandar"), say("Send", "Mandar")], "no", MAIL[w.es])
    yield "13 a question about much"
    link.call_ask(4, say("Which one do you mean?", "¿Cuál es?"), [f"C:/Users/somebody/Documents/Plans/The report of year {i}.docx" for i in range(9)])
    yield "14 many answers"
    link.call_ask(5, say("What name shall the file get?", "¿Qué nombre le pongo al archivo?"))
    yield "15 a question in free words"
    link.call_unask()
    link.call_state("muted")
    yield "16 muted"
    link.call_state("listening")
    w.click(CALL["write"][w.es])
    until(lambda: any(part[2] == "EDIT" for part in w.parts()))
    yield "17 writing"
    w.click(CALL["write"][w.es])
    link.call_state("trouble", say("The model does not answer. Ollama may have been closed; start it, and the call goes on by itself.",
                                   "El modelo no responde. Puede que Ollama esté cerrado; al abrirlo, la llamada sigue sola."))
    yield "18 trouble"
    for i in range(5, 17):
        link.call_line(i, "you" if i % 2 else "air", say("A line of the conversation that needs more than one row in this window",
                                                         "Una línea de la conversación que necesita más de una fila en esta ventana"))
    link.call_state("listening")
    yield "19 a long conversation"
    link.call_state("working", doing=say("Open “Paint”", "Abrir “Paint”"), work=work(say, "working"))
    yield "20 small, working"
    link.call_state("working", doing=drawing, work=work(say, "working", 1))
    yield "20b small, working, one step is done"
    link.call_line(17, "air", LONG[w.es], "unused")
    yield "20bb small, heard and not used"
    link.call_line(17, "you", say("open Spotify", "abrí Spotify"))
    link.call_state("working", doing=drawing, work={**work(say, "working", 1), "then": say("open Spotify", "abrí Spotify")})
    yield "20bc small, something waits"
    link.call_state("working", work={"request": say("Look for the cheapest train to Rosario on Friday", "Buscá el tren más barato a Rosario el viernes"),
                                     "phase": "working", "text": say("Thinking", "Pensando"), "seconds": 3})
    yield "20bd small, thinking"
    link.call_state("working", doing=drawing, work=work(say, "working", 1, known=False))
    yield "20c small, working, nobody knows how long"
    link.call_state("working", doing=say("Save as “house”", "Guardar como “casa”"), work=work(say, "nearly", 2))
    yield "20d small, nearly done"
    link.call_state("listening", work=work(say, "done", 3, text=say("Saved it as “house”.", "Lo guardé como “casa”.")))
    yield "20e small, done"
    link.call_state("listening")
    link.call_line(40, "air", say("The library is open until eight today. On Saturdays it closes at one, and on Sundays it stays closed.",
                                  "La biblioteca abre hoy hasta las ocho. Los sábados cierra a la una, y los domingos no abre."))
    link.call_line(-1, "window", "small")
    link.call_line(-1, "window", "")
    yield "20ea small, an answer to read"
    link.call_line(41, "you", say("thank you", "gracias"))
    link.call_state("listening", SENTENCES["call dozes"][w.es])
    yield "20eb small, it waits for its name"
    link.call_line(-1, "window", "large")
    link.call_line(-1, "window", "")
    yield "20ec it waits for its name"
    link.call_ask(8, say("Which one do you mean?", "¿Cuál es?"), ["a", "b"], ["Plan", "Letter"], "a")
    w.click(CALL["write"][w.es])
    yield "20ed the answer is written"
    link.call_unask()
    link.call_line(-1, "window", "small")
    link.call_line(-1, "window", "")
    link.call_state("listening", work=work(say, "failed", 2, failed=(1,), known=False, text=nothing))
    yield "20f small, failed"
    link.call_state("working", say("Paused. Say “go on” to continue.", "En pausa. Para continuar: “sigue”."), work=work(say, "paused", 1))
    yield "20g small, paused"
    link.call_state("hearing", say("and make it blue", "y hacelo azul"), drawing, work=work(say, "working", 1))
    loud(link, 0.7)
    yield "20h small, hearing while it works"
    link.call_state("hearing", LONG[w.es])
    loud(link, 0.8)
    yield "21 small, hearing"
    loud(link, 0, 14)
    link.call_state("listening")
    yield "22 small, listening"
    link.call_ask(6, say("Close Paint without saving?", "¿Cierro Paint sin guardar?"), ["no", "yes"], [say("Keep it open", "Dejarlo abierto"),
                  say("Close without saving", "Cerrar sin guardar")], "no")
    yield "23 small, a question"
    link.call_ask(7, say("Send this message to Ana?", "¿Le mando este mensaje a Ana?"), ["no", "yes"], [say("No", "No"), say("Send", "Mandar")], "no",
                  MAIL[w.es])
    yield "24 small, a question about much"
    link.call_unask()
    link.call_state("muted")
    link.call_state("working", doing=drawing, work=work(say, "working", 1))
    yield "25 small, working while muted"
    unfold(w)
    yield "30 working while muted"
    link.call_state("muted")
    link.call_state("listening")
    link.call_state("working", doing=drawing, work=work(say, "working", 1, then=say("open the calculator", "abrí la calculadora")))
    yield "31 working"
    link.call_state("working", doing=drawing, work=work(say, "working", 1, known=False))
    yield "31b working, nobody knows how long"
    link.call_state("working", doing=say("Save as “house”", "Guardar como “casa”"), work=work(say, "nearly", 2))
    yield "32 nearly done"
    link.call_state("listening", work=work(say, "done", 3, text=say("Saved it as “house”.", "Lo guardé como “casa”.")))
    time.sleep(0.5)
    yield "33 done"
    link.call_state("listening", work=work(say, "failed", 2, failed=(1,), known=False, text=nothing))
    time.sleep(0.8)
    yield "34 failed"
    link.call_state("hearing", LONG[w.es], drawing, work=work(say, "working", 1))
    loud(link, 0.7)
    yield "35 hearing while it works"
    link.call_state("listening", work=work(say, "working", 1))
    link.call_ask(8, say("Still to do: “save as house”. Shall I do it for you?", "Todavía falta: “guardar como casa”. ¿Lo hago yo?"), ["no", "yes"],
                  [say("No", "No"), say("Yes", "Sí")], "no")
    yield "36 a question at work"
    link.call_unask()
    many = {"steps": [f"{i}. {drawing}" for i in range(1, 15)], "marks": ["done"] * 7 + ["now"] + ["next"] * 6, "at": 8, "of": 14, "then": LONG[w.es]}
    link.call_state("working", doing=drawing, work={**work(say, "working"), **many, "request": " ".join(LONG[w.es].split() * 2)})
    yield "37 many steps"
    link.call_line(20, "air", say("Found no colour called “sky”", "No encontré el color “cielo”"), "failed")
    link.call_line(21, "air", "C:/Users/somebody/Documents/" + say("Letter to the landlord.docx", "Carta al dueño.docx"), "file")
    link.call_state("ended", seconds=252)
    yield "26 ended"


def unfold(w):
    """A press on the small window, where there is no button."""
    window = w.windows()[0]
    for message, held in ((0x201, 1), (0x202, 0)):
        user.PostMessageW(window, message, held, 3 << 16 | 200)
    until(lambda: box_of(window)[3] - box_of(window)[1] > 300)


def hum(seconds, rate=16000):
    """Syllables, four a second, as the voice of Air tells them to its window."""
    wave = (math.sin(2 * math.pi * at * (180 + 40 * math.sin(at / rate * 5)) / rate) * abs(math.sin(math.pi * 4 * at / rate))
            for at in range(int(seconds * rate)))
    return base64.b64encode(array("h", (int(9000 * one) for one in wave)).tobytes()).decode()


def loud(link, how, times=8):
    for _ in range(times):
        link.call_level(how)
        time.sleep(0.04)


def looks(folder, pictures):
    kinds = {"100 en": (scaled(1), "en"), "150 es": (scaled(1.5), "es"), "200 en": (scaled(2), "en"),
             "strong still es": (STRONG + STILL + scaled(1.25), "es")}
    only = os.environ.get("AIR_LOOKS", "")        # a part of a name, so that several of these can run side by side
    for kind, (changes, lang) in kinds.items():
        if only not in kind:
            continue
        own, wrong = Path(folder) / kind.replace(" ", "-"), []
        own.mkdir()
        w = Window(own, changes, lang, "ctrl+alt+shift+f20")
        for state in states(w):
            time.sleep(0.6)                 # the glass has sprung to its size
            window = w.windows()[0]
            left, top, right, bottom = box_of(window)
            wide, tall = right - left, bottom - top
            if picture(window, pictures / f"{kind} {state}.png") < 4:
                wrong.append(f"{state}: nothing is drawn")
            shown = [part for part in w.parts() if user.GetParent(part[0]) == window and part[3][2] - part[3][0] > 1]    # one is only for screen readers
            for i, (_, text, sort, (a, b, c, d)) in enumerate(shown):
                if a < 0 or b < 0 or c > wide or d > tall:
                    wrong.append(f"{state}: “{text or sort}” leaves the window")
                for _, other, kindred, (e, f, g, h) in shown[i + 1:]:
                    if a < g and e < c and b < h and f < d:
                        wrong.append(f"{state}: “{(text or sort)[:40]}” and “{(other or kindred)[:40]}” overlap "
                                     f"by {min(c, g) - max(a, e)} x {min(d, h) - max(b, f)}")
        expect(f"{kind}: every state is drawn, and nothing overlaps or is cut off", not wrong, "\n     ".join(wrong))
        w.close()


# What the owner does --------------------------------------------------------------------------------------------------------------------------

def presses(folder, _):
    w = Window(folder)
    link = w.link
    link.call_state("ready")
    w.click("Start call")
    expect("a press in the first moment does not count", w.quiet(), (w.last, w.told))
    time.sleep(0.4)
    w.click("Start call")
    w.click("Start call")
    expect("the large button begins a call, once", w.event(("begin", "", 0)) and w.quiet(), (w.last, w.told))
    link.call_state("listening", seconds=0)
    time.sleep(0.45)
    w.click("Mute")
    expect("mute", w.event(("mute", "", 0)) and until(lambda: w.shows("Unmute")) and w.shows("Muted"), (w.last, w.told))
    link.call_state("muted")
    w.click("Unmute")
    expect("unmute", w.event(("unmute", "", 0)) and until(lambda: w.shows("Listening")), (w.last, w.told))
    link.call_state("listening")
    w.click("Write")
    field = until(lambda: next((p for p in w.parts() if p[2] == "EDIT"), None))
    user.SendMessageW(field[0], 0xC2, 1, ctypes.create_unicode_buffer("open m"))
    user.PostMessageW(field[0], 0x100, 0x0D, None)
    expect("a request that is written", w.event(("written", "open m", 0)) and until(lambda: not any(p[2] == "EDIT" for p in w.parts())),
           (w.last, w.told))
    user.PostMessageW(w.windows()[0], 0x100, 0x4D, None)
    expect("M mutes, too", w.event(("mute", "", 0)), (w.last, w.told))
    link.call_state("listening")
    link.call_line(1, "you", "open m")
    user.PostMessageW(w.windows()[0], 0x100, 0x0D, None)
    field = until(lambda: next((p for p in w.parts() if p[2] == "EDIT"), None))
    expect("Enter opens the field to write in", field)
    user.PostMessageW(field[0], 0x100, 0x26, None)
    expect("and the arrow brings back what was asked for", until(lambda: any(p[1] == "open m" for p in w.parts() if p[2] == "EDIT")), w.parts())
    user.PostMessageW(field[0], 0x100, 0x1B, None)
    until(lambda: not any(p[2] == "EDIT" for p in w.parts()))
    link.call_line(90, "air", "open the calculator", "unused")
    w.click("It was for you")
    expect("what was heard and not used is taken with one press", w.event(("meant", "open the calculator", 0)) and not w.shows("It was for you"),
           (w.last, w.told))
    link.call_state("thinking", work={"request": "open the calculator", "phase": "thinking", "seconds": 1})
    user.PostMessageW(w.windows()[0], 0x100, 0x1B, None)
    expect("Esc stops", w.event(("stop", "", 0)), (w.last, w.told))
    link.call_state("listening")
    size = box_of(w.windows()[0])
    w.click("A+")
    larger = box_of(w.windows()[0])
    expect("larger letters", larger[2] - larger[0] > 1.1 * (size[2] - size[0]) and abs(larger[2] - size[2]) < 10, (size, larger))
    w.click("A−")
    expect("and smaller ones", until(lambda: box_of(w.windows()[0]) == size), (size, box_of(w.windows()[0])))

    before = box_of(w.windows()[0])
    link.call_state("working", doing="Drawing a circle in Paint")
    time.sleep(0.6)                                         # the glass has sprung to its size
    small, wide = box_of(w.windows()[0]), user.GetSystemMetrics(0)
    scale = (before[2] - before[0]) / 400
    expect("while it works elsewhere it is a small bar in the middle at the top", small[1] < 12 * scale and small[3] - small[1] < 45 * scale
           and small[2] - small[0] < 400 * scale and abs(small[0] + small[2] - wide) < 4 and w.shows("Drawing a circle in Paint"), (before, small))
    expect("with one button", w.shows("Stop") and not w.shows("Hang up"), w.parts())
    user.PostMessageW(w.windows()[0], 0x200, 0, 15 << 16 | 60)
    alike = lambda: [p for p in w.parts() if p[2] == w.shows("Stop")[2] and p[3][2] - p[3][0] == p[3][3] - p[3][1]
                     and p[1] in ("Stop", "Mute", "Hang up", "")]
    expect("the mouse brings the microphone, hanging up and the settings",
           until(lambda: w.shows("Mute") and w.shows("Hang up") and len(alike()) == 4), w.parts())
    near = box_of(w.windows()[0])
    expect("to the right of what is there, which stays where it is", near[0] == small[0] and near[2] > small[2], (small, near))
    expect("which go with it", until(lambda: not w.shows("Mute"), 2), w.parts())
    w.click("Stop")
    expect("stop", w.event(("stop", "", 0)), (w.last, w.told))
    link.call_state("hearing", "the news at eight", "Drawing a circle in Paint")
    w.click("Stop")
    expect("and also while a television talks", w.event(("stop", "", 0)), (w.last, w.told))
    link.call_state("working", doing="Drawing a circle in Paint")
    link.call_ask(7, "Send it?", ["no", "yes"], ["Do not send", "Send"], "no", "Hi Ana!")
    w.click("Send")
    expect("an answer in the first moment does not count", w.quiet(), (w.last, w.told))
    time.sleep(0.7)
    w.click("Send")
    expect("an answer", w.event(("answered", "yes", 7)) and until(lambda: not w.shows("Send")), (w.last, w.told))
    link.call_line(1, "air", "C:/Plans/House.docx", "file")
    link.call_state("listening")
    caption = until(lambda: w.shows("Listening"))
    for message, held in ((0x201, 1), (0x202, 0)):
        user.PostMessageW(caption[0], message, held, 30 << 16 | 90)
    expect("a press on its text opens the whole window", until(lambda: box_of(w.windows()[0]) == before), box_of(w.windows()[0]))
    link.call_state("working", doing="Drawing a circle in Paint")
    expect("which stays open, because its owner opened it", box_of(w.windows()[0]) == before)
    link.call_state("hearing", "make it bigger", "Drawing a circle in Paint")
    link.call_state("working", doing="Drawing a circle in Paint")
    expect("also when they say something meanwhile", box_of(w.windows()[0]) == before)
    talk, cut = until(lambda: next((p for p in w.parts() if p[2].startswith("RICHEDIT")), None)), []
    for letters in range(45, 65):                       # somewhere in there a sentence begins to need a second row
        link.call_line(1, "air", ("one word after " * 9)[:letters], "note")
        if user.SendMessageW(talk[0], 0xCE, None, None) or user.GetWindowLongW(talk[0], -16) & 0x200000:
            cut.append(letters)
    expect("a short conversation is seen from its first row on", not cut, cut)
    link.call_line(1, "air", "C:/Plans/House.docx", "file")
    talk = next(p for p in w.parts() if p[2].startswith("RICHEDIT"))
    expect("a file is shown with its name", talk[1].endswith("\tHouse.docx"), talk[1])
    for message, held in ((0x201, 1), (0x202, 0)):
        user.PostMessageW(talk[0], message, held, 12 << 16 | 60)
    expect("and opens with a press", w.event(("open", "C:/Plans/House.docx", 0)), (w.last, w.told))
    user.PostMessageW(w.windows()[0], 0x312, 2, None)
    expect("the shortcut ends the call", w.event(("end", "", 0)), (w.last, w.told))
    for i in range(2, 30):
        link.call_line(i, "air", f"Drew circle number {i} in “Practice paint”, a little to the right of the one before.", "done")
    link.call_state("ended", seconds=65)
    expect("how long it lasted", w.shows("It lasted 1 min 5 s."), [p[1] for p in w.parts()])
    talk = next(p for p in w.parts() if p[2].startswith("RICHEDIT"))
    sheet = next(p for p in w.parts() if p[0] == user.GetParent(talk[0]))
    thumb = next(p for p in w.parts() if p[3][0] >= sheet[3][2] and p[3][1] == sheet[3][1])
    expect("the scroll bar of Windows is out of sight", talk[3][2] - sheet[3][2] >= user.GetSystemMetrics(2), (talk[3], sheet[3]))
    first = user.SendMessageW(talk[0], 0xCE, None, None)
    for message, held, y in ((0x201, 1, 5), (0x200, 1, 65), (0x202, 0, 65)):
        user.PostMessageW(thumb[0], message, held, y << 16 | 5)
    expect("the thumb beside it moves the list", first == 0 and until(lambda: user.SendMessageW(talk[0], 0xCE, None, None) > 5), first)
    time.sleep(0.45)
    user.PostMessageW(w.windows()[0], 0x312, 2, None)
    expect("and begins the next one", w.event(("begin", "", 0)), (w.last, w.told))
    link.call_state("listening", seconds=0)
    expect("which begins with an empty conversation", not any(p[2].startswith("RICHEDIT") for p in w.parts()))
    link.call_line(-1, "window", "small")
    calm = lambda: (lambda box: box[2] - box[0] < 100 * scale)(box_of(w.windows()[0]))
    link.call_line(1, "air", "It is ten past four.")
    expect("the small window is as wide as its words", until(lambda: not calm()), box_of(w.windows()[0]))
    expect("and tiny when they were read", until(calm, 9), box_of(w.windows()[0]))
    unfold(w)
    time.sleep(0.45)
    w.click("Hang up")
    expect("hang up", w.event(("end", "", 0)), (w.last, w.told))
    user.PostMessageW(w.windows()[0], 0x10, None, None)
    expect("closed", w.event(("closed", "", 0)) and not w.windows(), (w.last, w.told))
    link.call_state("listening")
    expect("and it stays closed", not w.windows())
    link.call(lambda *what: w.told.append(what))
    expect("until it is opened again", w.windows() and w.shows("Getting ready"), [p[1] for p in w.parts()])
    w.close()


def letters(folder, pictures):
    """A− and A+, pressed as with a mouse that does not move between the presses."""
    for lang, factor in (("en", 1), ("es", 1.5), ("en", 2)):
        own = Path(folder) / f"{lang} {factor}"
        own.mkdir()
        w = Window(own, scaled(factor) + fingers(own), lang)
        hand, link, kind = Hand(w, own), w.link, f"{lang}, {factor * 100:.0f} %"
        box = lambda: box_of(w.windows()[0])
        works = lambda sign: bool(user.IsWindowEnabled(w.shows(sign)[0]))
        for state in ("ready", "listening", "asked"):
            link.call_state("ready" if state == "ready" else "listening", seconds=3725)
            if state == "asked":
                link.call_ask(5, "Send it?", ["no", "yes"], ["Do not send", "Send"], "no", MAIL[0])
            time.sleep(0.2)
            first, sizes, fled = box(), [], []
            expect(f"{kind}, {state}: at first only larger is possible", works("A+") and not works("A−"))
            for sign, other in (("A+", "A−"), ("A−", "A+")):
                hand.to(w.shows(sign)[0], 0.7, 0.4)
                sizes.append([box()[2] - box()[0]])
                while works(sign) and len(sizes[-1]) < 9:
                    if hand.presses() != w.shows(sign)[0]:
                        fled.append((sign, sizes[-1], hand.at, box()))
                        break
                    sizes[-1].append(box()[2] - box()[0])
                    if sign == "A+" and state != "ready":
                        picture(w.windows()[0], pictures / f"letters {kind} {state} {len(sizes[-1])}.png")
                header = [p for p in w.parts() if p[3][3] <= 45 * sizes[-1][-1] / 400 and p[1] != "" or p[2] == "BUTTON" and p[3][1] < 20]
                spots = sorted(p[3][::2] for p in header if p[3][2] > 1)
                expect(f"{kind}, {state}: nothing in the header lies on something else", all(a[1] <= b[0] for a, b in zip(spots, spots[1:])), header)
                expect(f"{kind}, {state}: at the end only the other one works", not works(sign) and works(other))
            expect(f"{kind}, {state}: the button stays under the mouse", not fled, fled)
            expect(f"{kind}, {state}: {len(sizes[0]) - 1} steps, each seen, and the same ones back",
                   len(sizes[0]) > 1 and all(a * 1.05 < b for a, b in zip(sizes[0], sizes[0][1:])) and sizes[1] == sizes[0][::-1], sizes)
            hand.goes(5, 900)
            expect(f"{kind}, {state}: and then it stands where it was", until(lambda: box() == first, 2), (first, box()))
        link.call_unask()
        hand.to(w.shows("A+")[0])
        while works("A+"):
            hand.presses()
        hand.to(w.shows("Hang up" if lang == "en" else "Colgar")[0]) if box()[3] <= user.GetSystemMetrics(1) else hand.goes(box()[0] + 50, box()[1] + 200)
        whole = lambda: 0 <= box()[0] and 0 <= box()[1] and box()[2] <= user.GetSystemMetrics(0) and box()[3] <= user.GetSystemMetrics(1)
        expect(f"{kind}: away from the button all of it is on the screen", until(whole, 2), box())
        stays, _ = box(), time.sleep(0.8)
        expect(f"{kind}: and it does not run away from the mouse again", box() == stays, (stays, box()))
        large = stays[2] - stays[0]
        w.close()
        w = Window(own, scaled(factor) + fingers(own), lang)
        w.link.call_state("ready")
        expect(f"{kind}: the size is remembered", until(lambda: box()[2] - box()[0] == large, 2), (large, box()))
        w.link.call_state("listening")
        uneven = []
        for _ in range(9):
            w.link.call_line(-1, "window", "small")
            for doing in ("", "Drawing a circle"):
                w.link.call_state("working", doing=doing)
                time.sleep(0.45)
                (left, top, right, bottom), mark = box(), next(p[3] for p in w.parts() if p[3][:2] == (0, 0) and p[3][2] > 1)
                if bottom - top != mark[3]:
                    uneven.append((doing, box(), mark))
            w.link.call_line(-1, "window", "large")
            w.link.call_state("listening")
            if not works("A−"):
                break
            w.link.call_line(-1, "window", "smaller")
        expect(f"{kind}: the bar is as high as its mark at every size, with words and without", not uneven, uneven)
        expect(f"{kind}: and it goes back when somebody says so", until(lambda: box()[2] - box()[0] == sizes[0][0], 2), (sizes, box()))
        w.close()


# A minute of work as the core tells it, invented: (seconds until then, what). A request is heard word by word, short steps follow each other, an
# answer is written while the work goes on, a sentence is read aloud, and in the end it is quiet.
MINUTE = [(0.3, "heard", "put the photos"), (0.3, "heard", "put the photos of the garden"), (0.3, "heard", "put the photos of the garden into one folder"),
          (0.4, "request", ""), (0.5, "step", "Looking for files"), (0.1, "step", "Reading “list.txt”"), (0.6, "step", "Click “New folder”"),
          (0.2, "step", "Type “Garden”, press Return"), (0.9, "step", "Looking for files"), (0.1, "say", "There are"),
          (0.15, "say", "There are eleven photos"), (0.15, "say", "There are eleven photos of the garden, and two that may be of the park."),
          (0.5, "read", "There are eleven photos of the garden, and two that may be of the park."), (0.7, "step", "Open Pictures"),
          (0.3, "step", "Drag"), (0.2, "step", "Click"), (1.5, "step", "Looking for files"), (0.6, "say", "Done."), (0.2, "read", "Done."),
          (0.4, "quiet", "")]


def calm(folder, _):
    """The small window during a request: it opens once, only the words in it change, and it closes once. What the mouse is on stays under it."""
    w = Window(folder, scaled(1) + fingers(folder))
    hand, link = Hand(w, folder), w.link
    seen, over = [], threading.Event()                      # (when, box, words) each time that one of them is another one

    def watch():
        while not over.wait(0.01):
            found = w.windows()
            words = " ".join(p[1] for p in w.parts() if p[2] != "BUTTON" and p[3][0] > 10) if found else ""
            now = box_of(found[0]) if found else None
            if now and (not seen or seen[-1][1:] != (now, words)):
                seen.append((time.monotonic(), now, words))

    def minute():
        steps, said = [], 0
        task = lambda phase: {"request": "Put the photos of the garden into one folder", "phase": phase, "steps": steps[-6:], "at": 0, "of": 0,
                              "marks": ["done"] * (len(steps[-6:]) - 1) + ["now"] * bool(steps), "text": "", "then": "", "seconds": 1}
        for wait, what, text in MINUTE:
            time.sleep(wait)
            if what == "heard":
                link.call_state("hearing", text)
            elif what == "request":
                link.call_state("thinking", work=task("thinking"))
            elif what == "step":
                steps.append(text)
                link.call_state("working", doing=text, work=task("working"))
            elif what == "say":
                said += text == "Done."
                link.call_line(10 + said, "air", text)
            elif what == "read":
                link.call_state("speaking", text, steps[-1], work=task("working"))
            else:
                link.call_state("listening")

    link.call_state("listening", seconds=1)
    link.call_line(-1, "window", "small")
    time.sleep(1)
    threading.Thread(target=watch, daemon=True).start()
    time.sleep(0.1)
    minute()
    until(lambda: seen[-1][1] == seen[0][1], 9)
    over.set()
    wide = [seen[0][1]] + [b[1] for a, b in zip(seen, seen[1:]) if (a[1][0], a[1][2]) != (b[1][0], b[1][2])]
    expect("it opens once, and closes once", len(wide) == 3 and wide[0] == wide[2], wide)
    short = [(round(b[0] - a[0], 2), a[2], b[2]) for a, b in zip(seen, seen[1:]) if a[2] and b[2] and "photos" not in b[2] and b[0] - a[0] < 0.5
             and a[2] != b[2]]
    expect("short news stay long enough to be read", not short, short)
    expect("and the last one that came is seen", any("Done." in one[2] for one in seen), seen)

    for button in ("Stop", "Mute", "Hang up"):
        link.call_state("listening")                        # the round before has left it muted
        link.call_state("working", doing="Drawing a circle")
        time.sleep(0.5)
        left, top, right, _ = box_of(w.windows()[0])
        hand.goes((left + right) / 2, top + 15)
        until(lambda: w.shows("Mute"), 2)
        hand.to(w.shows(button)[0])
        time.sleep(0.3)
        fled = []
        for change in (lambda: link.call_state("working", doing="Saving"), lambda: link.call_state("speaking", "It is on the desktop now.", "Saving"),
                       lambda: link.call_state("hearing", "and make it blue", "Saving"), lambda: link.call_line(20, "air", "One more thing " * 9),
                       lambda: link.call_state("listening"), lambda: link.call_state("muted"),
                       lambda: link.call_state("working", doing="Closing it")):
            change()
            time.sleep(1.1)
            if (there := w.shows("Unmute" if button == "Mute" and not w.shows("Mute") else button)) and hand.below()[0] != there[0]:
                fled.append((hand.at, there, box_of(w.windows()[0])))
            elif not there and hand.below()[0] in [p[0] for p in w.parts() if p[2] == "BUTTON"]:
                fled.append(("another button lies there", w.parts()))
        expect(f"“{button}” stays under the mouse, whatever it tells meanwhile", not fled, fled)
        hand.goes(5, 900)
        time.sleep(0.8)
    w.close()


def back(folder, _):
    """Whatever the owner changes with the mouse or the keyboard can be put back in the same way."""
    w = Window(folder, scaled(1) + fingers(folder))
    hand, link, panel = Hand(w, folder), w.link, Settings(w)
    box = lambda: box_of(w.windows()[0])
    middle = lambda: ((box()[0] + box()[2]) / 2, box()[1])

    def pulls(across, down, meanwhile=lambda: None):
        """The bar by its sign."""
        x, y = box()[0] + 20, box()[1] + 20
        hand.goes(x, y)
        time.sleep(0.4)
        hand.holds()
        for i in range(1, 6):
            hand.goes(x + across * i / 5, y + down * i / 5)
        meanwhile()
        at = box()[:2]
        hand.lets_go()
        hand.goes(5, 900)
        time.sleep(0.9)
        return at

    link.call_state("listening", seconds=5)
    link.call_line(1, "you", "open the calendar")
    link.call_line(-1, "window", "small")
    time.sleep(0.9)
    usual = middle()
    held = []

    def words():
        held.append(box()[:2])
        link.call_state("working", doing="Opening the calendar")
        time.sleep(0.4)
        held.append(box()[:2])
        link.call_state("listening")
        time.sleep(0.3)
    pulls(-300, 200, words)
    expect("other words do not take the bar out of the hand that drags it", held[0] == held[1], held)
    time.sleep(3.5)
    put = middle()
    expect("it stays where it was put", abs(put[0] - usual[0] + 300) < 12 and abs(put[1] - usual[1] - 200) < 12, (usual, put))
    pulls(300 + 9, -200 + 7)
    expect("near its usual place it takes that again", middle() == usual, (usual, middle()))
    kept = next(w.home.rglob("call-place.txt")).read_text()
    expect("and nothing is remembered but the usual", "\n4 " not in kept, kept)

    hand.goes(box()[0] + 20, box()[1] + 20)
    time.sleep(0.5)
    link.call_models(entries())
    expect("the settings are open", panel.there())
    hand.presses()
    expect("the large window opens, and the settings do not stay behind", panel.there(False) and box()[3] - box()[1] > 200, box())

    user.PostMessageW(w.shows("Write")[0], 0xF5, None, None)
    field = until(lambda: next((p for p in w.parts() if p[2] == "EDIT" and p[3][3] - p[3][1] > 8), None))
    for letter in "tomorr":
        user.PostMessageW(field[0], 0x102, ord(letter), 1)
    for key, text in ((UP, "open the calendar"), (DOWN, "tomorr")):
        until(lambda: text_of(field[0]) == "tomorr", 1) if key == UP else None
        press(field[0], key)
        expect(f"what was being written is not lost: “{text}”", until(lambda: text_of(field[0]) == text, 1), text_of(field[0]))

    press(field[0], ESCAPE)
    time.sleep(0.6)
    link.call_models(entries())
    expect("the settings open once more", panel.there())
    time.sleep(0.5)
    found = lambda: dict((name, value) for kind, name, value in panel.finds() if kind == "slider")
    first = found()
    for name, y in (("Plain to Metal", 357), ("Calm to Lively", 391), ("Crisp to Soft", 425), ("Small to Large", 459)):
        panel.press(300, y)
        there = found()[name]
        panel.keys(HOME)
        for _ in range(40):
            if found_at(first[name], value := found()[name]):
                break
            panel.keys(RIGHT)
        expect(f"“{name}” goes back to its first value", there != first[name] and value == first[name], (first[name], there, value))
    panel.keys(ESCAPE)
    w.click("A+")
    time.sleep(0.3)
    large = box()
    link.call_line(-1, "window", "small")
    time.sleep(0.9)
    pulls(200, 150)
    put = middle()
    w.close()
    w = Window(folder, scaled(1) + fingers(folder))             # the next day
    hand, link = Hand(w, folder), w.link
    link.call_state("listening", seconds=1)
    time.sleep(0.6)
    expect("the size of the letters is remembered", box()[2] - box()[0] == large[2] - large[0], (large, box()))
    link.call_line(-1, "window", "small")
    time.sleep(0.9)
    expect("and so is the place of the bar", abs(middle()[0] - put[0]) < 2 and middle()[1] == put[1], (put, middle()))
    w.close()


def found_at(wanted, value):
    """A slider that goes up in steps has come to this value, or gone past it."""
    return int(value.split()[0]) >= int(wanted.split()[0])


def ends(folder, _):
    """The small window ends a call by itself, whatever goes on, and begins the next one. The large one opens only for whoever wants it."""
    w = Window(folder, scaled(1.5) + fingers(folder))
    hand, link = Hand(w, folder), w.link
    box = lambda: box_of(w.windows()[0])
    small = lambda: box()[3] - box()[1] < 200

    def over():
        """The mouse on the sign."""
        left, top, _, _ = box()
        hand.goes(left + 30, top + 30)
        time.sleep(0.5)

    states = {"rest": lambda: None, "working": lambda: link.call_state("working", doing="Drawing a circle"),
              "speaking": lambda: link.call_state("speaking", "It is on the desktop."), "hearing": lambda: link.call_state("hearing", "and then"),
              "a question": lambda: link.call_ask(4, "Send it?", ["no", "yes"], ["Do not send", "Send"], "no"),
              "muted": lambda: link.call_state("muted"), "trouble": lambda: link.call_state("trouble", "There is no microphone.")}
    for name, begins in states.items():
        link.call_state("listening", seconds=3)
        link.call_line(-1, "window", "small")
        time.sleep(0.6)
        begins()
        time.sleep(0.6)
        over()
        button = until(lambda: w.shows("Hang up"), 1)
        expect(f"{name}: with the mouse on the sign there is the button that ends the call", button and small(), [p[1] for p in w.parts()])
        if button:
            hand.to(button[0])
            expect(f"{name}: one press ends it", hand.presses() == button[0] and w.event(("end", "", 0)), (w.last, w.told))
        link.call_unask()
        link.call_state("ended", seconds=65)
        hand.presses()                                      # some press everything twice
        time.sleep(0.5)
        expect(f"{name}: it stays small, and says so", small() and w.shows("Call ended. It lasted 1 min 5 s."), [p[1] for p in w.parts()])
        expect(f"{name}: and the second press of two does nothing", w.quiet(), w.told)
        over()
        hand.to(until(lambda: w.shows("Call again"), 1)[0])
        hand.presses()
        expect(f"{name}: the next call begins there", w.event(("begin", "", 0)), (w.last, w.told))
        link.call_state("listening", seconds=0)
        time.sleep(0.5)
        expect(f"{name}: and stays there", small(), box())
        hand.goes(5, 900)
        time.sleep(0.7)
    link.call_state("ended", seconds=65)
    time.sleep(0.6)
    over()
    hand.presses()
    expect("a press on the sign opens the large one", until(lambda: not small() and w.shows("Call again")), box())
    w.close()


def again(folder, _):
    """The helper ends, or another one takes over. The window shows the same as before."""
    w = Window(folder, keys=f"ctrl+alt+shift+f{13 + unseen.os.getpid() % 8}")
    link = w.link
    expect("the shortcut works", w.works)
    link.call_state("listening", seconds=70)
    link.call_line(1, "you", "Open Paint")
    link.call_line(2, "air", "Opened Paint", "done")
    link.call_state("working", doing="Drawing a circle in Paint")
    link.call_ask(3, "Send it?", ["no", "yes"], ["Do not send", "Send"], "no", "Hi Ana!")
    time.sleep(0.4)             # until it has its new size
    place, shown = box_of(w.windows()[0]), w.words()
    time.sleep(5)               # a helper that ends sooner is not started again

    first, seen, over = link.process, [], threading.Event()

    def watch():
        while not over.is_set():
            seen.append(len(w.windows(first)) + (len(w.windows()) if link.process not in (None, first) else 0))
            time.sleep(0.002)
    ask, answers = link._ask, iter([{"deaf": True}, {}])
    thread = threading.Thread(target=watch, daemon=True)
    thread.start()
    with mock.patch.object(link, "_ask", lambda what, **data: next(answers) if what == "look" else ask(what, **data)):
        link.look()
    over.set()
    thread.join()
    expect("another helper takes over, and the window is there at every moment", link.process is not first and seen and min(seen) > 0,
           min(seen or [0]))
    expect("at the same place, with the same words", box_of(w.windows()[0]) == place and w.words() == shown,
           (place, box_of(w.windows()[0]), set(shown) ^ set(w.words())))
    time.sleep(5)
    second = link.process
    second.kill()                   # our own helper, as if it had crashed; nothing is asked of it at this moment
    began = time.monotonic()
    expect("after a crash it comes back by itself", until(lambda: link.process is not second and link.process and w.shows("Send it?"), 10))
    print(f"     {time.monotonic() - began:.1f} s later")
    expect("and shows the same", until(lambda: w.words() == shown, 2), set(shown) ^ set(w.words()))
    time.sleep(0.8)
    w.click("Send")
    expect("its buttons work", w.event(("answered", "yes", 3)), (w.last, w.told))
    w.close()


def asker(folder):
    """The path of a program that prints what a screen reader finds in a window: kind | live | name | value."""
    source, program = Path(folder) / "source", Path(folder) / "asker.exe"
    (source / "asker.cs").write_text(READER, encoding="utf-8")
    compiler = next(path for path in windows.compilers() if path.exists())
    options = [option.replace("winexe", "exe") for option in windows.OPTIONS]
    subprocess.run([str(part) for part in (compiler, *options, "-main:Air.NameReader", f"-out:{program}", *source.glob("*.cs"))], check=True)
    return program


def names(folder, _):
    """What a screen reader finds: UI Automation, asked through the interfaces that the helper declares."""
    w = Window(folder)
    w.link.call_state("listening", seconds=70)
    w.link.call_line(1, "you", "Open Paint")
    w.link.call_state("muted")
    done = subprocess.run([asker(folder), str(w.windows()[0])], capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
    found = done.stdout.decode("utf-8", "replace").splitlines()
    kinds = {50000: "button", 50004: "field", 50006: "picture", 50020: "text", 50030: "document", 50032: "window", 50033: "pane"}
    found = [(kinds.get(int(kind), kind), name, live) for kind, live, name, _ in (line.split("|", 3) for line in found)]
    print("     " + "\n     ".join(map(str, found)))
    for wanted in (("window", "LAL Air"), ("button", "Unmute"), ("button", "Write"), ("button", "Stop"), ("button", "Hang up"),
                   ("button", "Make small"), ("button", "Close"), ("picture", "The microphone is closed"), ("document", "Conversation"),
                   ("text", "Muted")):
        expect(" ".join(wanted), any(line[:2] == wanted for line in found))
    expect("a new state is told aloud", ("text", "Muted", "1") in found)
    w.close()
    os.environ.pop("AIR_SEEN")
    w, kept = Window(folder), wintypes.DWORD()
    user.GetWindowDisplayAffinity(HWND(w.windows()[0]), ctypes.byref(kept))
    expect("without the switch for tests no picture of the screen shows it", kept.value == 0x11)
    os.environ["AIR_SEEN"] = "1"
    w.close()


READER = """
using System;
using System.Linq;
namespace Air { static class NameReader { static void Main(string[] args) {
    Console.OutputEncoding = new System.Text.UTF8Encoding(false);
    var uia = (IAutomation)new CUIAutomation8();
    ICacheRequest wanted = uia.CreateCacheRequest();
    foreach (int property in new[] { 30003, 30005, 30045, 30135 }) wanted.AddProperty(property);
    wanted.SetTreeScope(1);
    IElement window = uia.ElementFromHandleBuildCache(new IntPtr(long.Parse(args[0])), wanted);
    IElements all = window.FindAllBuildCache(7, uia.ControlViewCondition(), wanted);
    for (int i = 0; i < all.Length(); i++)
        Console.WriteLine(string.Join("|", new[] { 30003, 30135, 30005, 30045 }.Select(p =>
            Convert.ToString(all.GetElement(i).GetCachedPropertyValue(p)))).Replace('\\r', ' ').Replace('\\n', ' '));
} } }
"""


def keyboard():
    with tempfile.TemporaryDirectory(prefix="lal-air-", ignore_cleanup_errors=True) as folder:
        before = user.GetForegroundWindow()
        w = Window(folder)
        window = w.windows()[0]
        expect("the window gets the keyboard when its owner opens it", until(lambda: user.GetForegroundWindow() == window, 2))
        w.link.call_state("listening")
        user.SetForegroundWindow(before)
        until(lambda: user.GetForegroundWindow() == before, 2)
        w.link.call_state("working", doing="Drawing a circle in Paint")
        w.click("Stop")
        w.event(("stop", "", 0))
        expect("the small one does not", user.GetForegroundWindow() == before)
        user.PostMessageW(window, 0x10, None, None)
        until(lambda: w.told, 2)
        w.close()


TAB, SEA = 0x09, "176 0.72 214 0.68 0 1 0.35 1"


class Settings:
    """The panel that the gear opens. Places are in pixels of a panel that is 336 wide; the keyboard goes to it as it does for its owner."""

    def __init__(self, w):
        self.w, self.name = w, CALL["models"][w.es]

    @property
    def window(self):
        return next((one for one in shown(self.w.link) if text_of(one) == self.name), None)

    def there(self, wanted=True):
        return until(lambda: bool(self.window) == wanted, 2)

    def at(self, message, keys, x, y):
        left, _, right, _ = box_of(self.window)
        scale = (right - left) / 336
        user.PostMessageW(self.window, message, keys, int(y * scale) << 16 | int(x * scale))

    def press(self, x, y):
        self.at(0x201, 1, x, y)
        self.at(0x202, 0, x, y)
        time.sleep(0.05)

    def keys(self, *keys):
        for key in keys:
            press(self.window, key)

    def finds(self):
        """[(kind, name, value)] as a screen reader finds them."""
        done = subprocess.run([asker(self.w.home.parent), str(self.window)], capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
        kinds = {50013: "choice", 50002: "switch", 50015: "slider", 50019: "tab", 50020: "text", 50032: "window", 50033: "pane"}
        found = [line.split("|", 3) for line in done.stdout.decode("utf-8", "replace").splitlines()]
        return [(kinds.get(int(kind), kind), name, value) for kind, _, name, value in found]


def models(folder, _):
    """The button for the settings: a panel with three pages, that asks what there is to choose from and tells what was chosen."""
    w = Window(folder, scaled(1))
    link, panel = w.link, Settings(w)
    link.call_voices("es", [{"group": "Voz", "under": "Voz", "name": "Natural, mujer 1", "id": "voice better 0", "on": True},
                            {"group": "Voz", "under": "Voz", "name": "Natural, mujer 2", "id": "voice better 1", "on": False}])
    for calling in (False, True):
        link.call_state("listening" if calling else "ready", seconds=0)
        time.sleep(0.45)
        gear = min((p for p in w.parts() if p[2] == "BUTTON" and p[1] == "" and p[3][1] < 40), key=lambda p: p[3][0])
        user.PostMessageW(gear[0], 0xF5, None, None)
        expect("the button asks for the models", w.event(("models", "", 0)), (w.last, w.told))
        expect("and the panel does not wait for them", panel.there())
        link.call_models(entries())
        left, top, right, bottom = box_of(panel.window)
        expect("it lies on the window, and not below it", until(lambda: higher(panel.window, w.windows()[0])))
        expect("it stands on the screen", left >= 0 and top >= 0 and right <= user.GetSystemMetrics(0) and bottom <= user.GetSystemMetrics(1))
        user.PostMessageW(gear[0], 0xF5, None, None)
        expect("the button closes it, too", panel.there(False) and w.quiet(), w.told)
    under(w)
    looks_like(w, panel)
    speaks_like(w, panel)
    thinks_with(w, panel)
    w.close()
    for name, lang, changes in (("large letters", "es", [("return wanted * (float)larger", "return 2 * (float)larger")]),
                                ("high contrast", "en", scaled(1) + STRONG), ("no movement", "en", STILL)):
        (folder / name).mkdir()
        w = Window(folder / name, changes, lang)
        panel = Settings(w)
        w.link.call_state("ready")
        w.link.call_models(entries(lang == "es"))
        expect(f"{name}: it opens when nobody has pressed the button", panel.there())
        for _ in range(2):
            panel.keys(RIGHT)
            time.sleep(0.2)
            expect(f"{name}: a page fits on the screen", box_of(panel.window)[1] >= 0 and box_of(panel.window)[3] <= user.GetSystemMetrics(1))
        panel.keys(ESCAPE)
        expect(f"{name}: and it closes", panel.there(False))
        w.close()


def looks_like(w, panel):
    link = w.link
    link.call_models(entries())
    expect("it also opens when its owner has asked for it aloud", panel.there())
    time.sleep(0.5)
    panel.press(149, 311)
    expect("a pair of colours is told", w.event(("taste", SEA, 0)) and w.quiet(), (w.last, w.told))
    panel.at(0x201, 1, 92, 357)
    for x in (120, 150, 250):
        panel.at(0x200, 1, x, 357)
    time.sleep(0.5)
    expect("nothing is told while the knob is held", not w.told, w.told)
    panel.at(0x202, 0, 250, 357)
    expect("a slider tells where it was let go", w.event(("taste", SEA.replace(" 0 1 ", " 1 1 "), 0)) and w.quiet(), (w.last, w.told))
    panel.keys(HOME, RIGHT, RIGHT)
    expect("some keys are told once", w.event(("taste", SEA.replace(" 0 1 ", " 0.05 1 "), 0)) and w.quiet(), (w.last, w.told))
    panel.keys(HOME)
    panel.press(66, 311)
    expect("the usual colours come back", w.event(("taste", "55 0.88 97 0.585 0 1 0.35 1", 0)) and w.quiet(), (w.last, w.told))
    panel.at(0x201, 1, 168, 75)
    panel.keys(ESCAPE)
    expect("a change is told also when the panel is closed at once", panel.there(False) and until(lambda: w.told, 1) and w.told[0][0] == "taste")
    expect("the red at the top is a red", w.told and (float(w.told[0][1].split()[0]) + 5) % 360 < 10, w.told)
    w.told.clear()


def speaks_like(w, panel):
    link = w.link
    link.call_models(entries())
    panel.there()
    panel.keys(HOME, RIGHT)
    time.sleep(0.6)
    found = panel.finds()
    print("     " + "\n     ".join(map(str, found)))
    for wanted in (("tab", "Voice", ""), ("choice", "Zira", ""), ("choice", "Español", ""), ("slider", "Volume", "60 %"), ("slider", "Speed", "+1"),
                   ("text", "Zira. Press a voice to hear it.", "")):
        expect(f"a screen reader finds {wanted[1]}", wanted in found)
    expect("and the switch", any(one[:2] == ("switch", "Read answers aloud") for one in found))
    panel.keys(TAB, RIGHT)
    expect("the arrows only look at a voice", w.quiet(), w.told)
    panel.keys(ENTER)
    expect("and Enter chooses it", w.event(("model", "voice system Microsoft Mark", 0)), (w.last, w.told))
    panel.keys(TAB, RIGHT)
    expect("the other language is only looked at", w.quiet(), w.told)
    panel.keys(TAB, TAB)                                    # past the first slider, or it would be told by the next key
    panel.keys(DOWN)
    expect("a slider goes down", w.event(("model", "pace 0", 0)), (w.last, w.told))
    panel.keys(TAB, TAB)
    expect("Tab goes round", w.quiet(), w.told)
    panel.keys(TAB, TAB, RIGHT, ENTER)
    expect("a voice of the other language is told with it", w.event(("voice", "es better 1", 0)), (w.last, w.told))
    panel.keys(TAB, TAB, END)
    expect("End is the most", w.event(("model", "loud 100", 0)), (w.last, w.told))
    panel.keys(*[LEFT] * 3)
    expect("three keys are told once", w.event(("model", "loud 85", 0)) and w.quiet(), (w.last, w.told))
    panel.keys(TAB, TAB, 0x20)
    expect("a switch is told, and the panel stays", w.event(("model", "speaks", 0)) and panel.window, (w.last, w.told))
    panel.keys(TAB, ENTER)
    expect("better voices are only fetched when that is pressed", w.event(("model", "voices", 0)) and panel.there(False), (w.last, w.told))


def thinks_with(w, panel):
    link = w.link
    link.call_models(entries())
    panel.there()
    panel.keys(END, TAB, END)
    expect("where it thinks is only looked at", w.quiet(), w.told)
    panel.keys(LEFT, TAB, RIGHT, ENTER)
    expect("a model is told", w.event(("model", "near qwen3:4b", 0)), (w.last, w.told))
    link.call_state("changing", "Getting it ready")
    time.sleep(1)
    expect("nobody asks while it is being changed", w.quiet(), w.told)
    link.call_state("listening")
    expect("and then once which one is on now", w.event(("models", "", 0)) and w.quiet(), (w.last, w.told))
    link.call_models(entries() + [{"group": "On this computer", "name": f"Model {i}", "id": f"near {i}", "on": False} for i in range(40)])
    time.sleep(0.3)
    panel.keys(*[DOWN] * 39)
    top, bottom = box_of(panel.window)[1::2]
    expect("many models stay on the screen", top >= 0 and bottom <= user.GetSystemMetrics(1), box_of(panel.window))
    panel.keys(DOWN, ENTER)
    expect("and all of them can be reached", w.event(("model", "near 39", 0)), (w.last, w.told))
    panel.keys(TAB, ENTER)
    expect("it works without asking", w.event(("model", "auto", 0)), (w.last, w.told))
    link.call_ask(1, "Shall I send it?", ["yes", "no"], ["Yes", "No"], "no")
    expect("a question makes room for itself", panel.there(False))
    link.call_unask()
    link.call_models(entries())
    panel.there()
    time.sleep(0.4)
    user.PostMessageW(panel.window, 0x06, 0, None)
    expect("whoever goes on somewhere else has closed it", panel.there(False) and w.quiet(), w.told)
    for _ in range(2):
        link.call_models(entries())
        expect("it opens again", panel.there())
        time.sleep(0.4)
        user.PostMessageW(panel.window, 0x10, None, None)
        expect("also after another program has closed it", panel.there(False))
        time.sleep(0.3)


def under(w):
    """A drawing as large as the screen: “Stop” and a question stay above it."""
    link, sheet = w.link, [{"kind": "box", "x": 0, "y": 0, "w": 4000, "h": 3000, "fill": "#ffffff"}]
    before = set(shown(link))
    link.draw("board", sheet)

    def above():
        order, wanted = [], shown(link)
        user.EnumWindows(EACH(lambda window, _: order.append(window) or True), 0)           # the highest first, as Windows tells them
        order = [one for one in order if one in wanted]
        drawn = [i for i, one in enumerate(order) if one not in before]
        return drawn and order.index(w.windows()[0]) < min(drawn)
    expect("the window stays above a drawing", until(above, 2))
    link.draw("board 2", sheet, seconds=30, grow=1)
    time.sleep(0.5)
    expect("and above one that grows", until(above, 2))
    link.call_ask(1, "Shall I send it?", ["yes", "no"], ["Yes", "No"], "no")
    time.sleep(0.4)
    expect("and a question, too", until(above, 2))
    link.call_unask()
    link.wipe()
    time.sleep(0.3)


LEFT, UP, RIGHT, DOWN, END, HOME, ENTER, ESCAPE = 0x25, 0x26, 0x27, 0x28, 0x23, 0x24, 0x0D, 0x1B


def entries(es=False):
    """Everything that the settings can offer, as models.py names it."""
    def say(sentence, **parts):
        return SENTENCES[sentence][es].format(**parts)
    voice, near = say("voice group"), say("models here")
    return [{"group": voice, "name": say("voice speaks"), "id": "speaks", "on": True},
            {"group": voice, "name": say("voice loud"), "id": "loud", "on": False,
             "kind": "range", "value": 60, "least": 10, "most": 100, "step": 5, "unit": "%"},
            {"group": voice, "name": say("voice pace"), "id": "pace", "on": False,
             "kind": "range", "value": 1, "least": -4, "most": 4, "step": 1, "unit": ""},
            {"group": voice, "under": voice, "name": say("voice usual"), "id": "voice ", "on": False},
            {"group": voice, "under": voice, "name": "Zira", "id": "voice system Microsoft Zira", "on": True},
            {"group": voice, "under": voice, "name": "Mark & David", "id": "voice system Microsoft Mark", "on": False},
            {"group": voice, "under": voice, "id": "voices", "on": False, "name": say("voice more", size=479)},
            {"group": say("auto group"), "name": say("auto"), "id": "auto", "on": False},
            {"group": say("models online"), "name": "Claude Haiku", "id": "claude haiku", "on": False},
            {"group": say("models online"), "name": "Claude Sonnet", "id": "claude sonnet", "on": False},
            {"group": near, "name": "qwen3.5:4b", "id": "near qwen3.5:4b", "on": True},
            {"group": near, "name": say("models blind", name="qwen3:4b"), "id": "near qwen3:4b", "on": False},
            {"group": say("models there", computer="big-pc"), "name": say("models away"), "id": "", "on": False},
            {"group": say("quick group"), "name": say("quick"), "id": "quick", "on": False}]


def press(window, key):
    for message, data in ((0x100, 1), (0x101, 0xC0000001)):
        user.PostMessageW(window, message, key, data)
    time.sleep(0.05)


def higher(one, other):
    """Whether the first of two windows lies above the second one."""
    user.GetWindow.restype = wintypes.HWND
    while one and one != other:
        one = user.GetWindow(ANY(one), 2)
    return bool(one)


def shown(link):
    """The windows of the helper that can be seen."""
    found = set()

    def look(window, _):
        owner = wintypes.DWORD()
        user.GetWindowThreadProcessId(window, ctypes.byref(owner))
        if owner.value == link.process.pid and user.IsWindowVisible(window):
            found.add(window)
        return True
    user.EnumWindows(EACH(look), 0)
    return found


def there(folder, wanted):
    os.environ["AIR_SEEN"] = "1"
    with tempfile.TemporaryDirectory(prefix="lal-air-", ignore_cleanup_errors=True) as work:
        for part in (looks, presses, letters, calm, ends, back, again, names, models):
            if not wanted or part.__name__ in wanted:
                (Path(work) / part.__name__).mkdir()
                part(Path(work) / part.__name__, folder)
    raise SystemExit(0 if results and all(results) else 1)


if __name__ == "__main__":
    user.SetProcessDpiAwarenessContext(ANY(-4))
    parts = [word for word in sys.argv[1:] if word in ("looks", "presses", "letters", "calm", "ends", "back", "again", "names", "models")]
    if sys.argv[1:] == ["keyboard"]:
        keyboard()
        raise SystemExit(0 if all(results) else 1)
    folder = Path(next((word for word in sys.argv[1:] if word not in parts), Path(tempfile.gettempdir()) / "lal-air-call"))
    folder.mkdir(parents=True, exist_ok=True)
    if unseen.here():
        there(folder, parts)
    text, status = unseen.run([Path(__file__).resolve(), folder, *parts], 150, folder)
    print(text, end="")
    print(f"The pictures are in {folder}.")
    raise SystemExit(status)
