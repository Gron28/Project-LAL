"""What makes a call fit for its owner: how fast LAL Air speaks and how long it waits for the end of a sentence, whether it speaks at all, whether it
can be heard thinking, and whether it is there by itself after logging in. All of it can be said, typed and taken back.

Here are the wishes about the call itself that need no model, because they have to work at once and while the model is busy (wish), the words of
somebody who stutters (fluent), what is kept of it (Habits), and the quiet sounds (Tones). call.py decides when each of them counts.
"""
from __future__ import annotations

from array import array
from functools import lru_cache
import io
import json
import math
import queue
import re
import shutil
import subprocess
import sys
import threading
import wave

from .basics import plain
from .store import write_safely

STEP, LONGEST = 1.0, 5.0        # seconds that “give me more time” adds to the pause that ends a sentence, and at most
LEARNS, LEARNT, CALM = 0.5, 1.5, 15     # what it adds by itself when its owner was cut off, at most, and so many whole sentences take it back
FAST = 4                        # so many steps the voice can be made faster or slower
RATE, LOUD = 22050, 0.09        # of the sounds; they must not wake anybody, nor be taken for a voice
RINGS = 0.2                     # but a reminder is there to be heard

DEFAULTS = {"voice": "yes",     # yes or no: whether answers are read aloud in a call
            "speed": 0,         # of the voice: from -4, slow, to 4, fast
            "loud": 100,        # of the voice: from 10 to 100, which is usual
            "airy": 90,         # of the better voices: 0 as they are, or brighter and in a small room, up to 90, which is usual
            "voice en": "",     # the voice for each language, as Mouth.voices() names it; none is the usual one
            "voice es": "",
            "pause": 0.0,       # seconds that a pause in a sentence may last longer than usual, as its owner wanted it
            "learnt": 0.0,      # and those that were added because they were cut off
            "hue": 55.0, "strength": 0.88, "second": 97.0, "second strength": 0.585,       # how Air looks: its colour and the one beside it,
            "shine": 0.0, "lively": 1.0, "soft": 0.35, "size": 1.0,                         # from plain to metal, and the rest from 1, as usual
            "sound": "no",      # yes or no: a quiet sound when something was heard, while it thinks, and when it is done
            "away": "no",       # yes or no: the button of the headset opens the microphone in the headset, for another room, and not the usual one
            "opens": "no",      # yes or no: opens by itself after logging in, with an open microphone, and waits for its name
            "standard": 1}      # by which standard the voices were chosen, see Habits
MAY = {"voice": ("yes", "no"), "sound": ("yes", "no"), "opens": ("yes", "no"), "away": ("yes", "no")}
NAMES, LONG = ("voice en", "voice es"), 120             # so many letters of one are believed
LOOK = ("hue", "strength", "second", "second strength", "shine", "lively", "soft", "size")          # in the order in which the window tells them
MOST = {"speed": (-FAST, FAST), "loud": (10, 100), "airy": (0, 90), "pause": (0.0, LONGEST), "learnt": (0.0, LEARNT),
        "hue": (0.0, 360.0), "strength": (0.0, 1.0), "second": (0.0, 360.0), "second strength": (0.0, 1.0), "shine": (0.0, 1.0), "lively": (0.4, 1.6),
        "soft": (0.0, 1.0), "size": (0.8, 1.4)}


class Habits:
    """These settings, in a small file beside the others that the owner can read and change."""

    def __init__(self, folder):
        self.path, self.values, self.lock = folder / "call.json", dict(DEFAULTS), threading.Lock()
        try:
            kept = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            kept = {}
        for key, value in kept.items() if isinstance(kept, dict) else ():
            if key in MAY and value in MAY[key]:
                self.values[key] = value
            elif key in NAMES and isinstance(value, str) and len(value) <= LONG and value.isprintable():
                self.values[key] = value
            elif key in MOST and type(value) in (int, float) and math.isfinite(value):
                self.values[key] = type(DEFAULTS[key])(max(MOST[key][0], min(MOST[key][1], value)))
        if kept and isinstance(kept, dict) and kept.get("standard") != DEFAULTS["standard"]:
            # From the time before Air had voices of its own. A voice of the system gives way to them, once; whoever wants it back can choose it.
            self.set(**{key: "" for key in NAMES if self.values[key].startswith("system ")})

    def __getitem__(self, key):
        return self.values[key]

    @property
    def look(self):
        return [self[key] for key in LOOK]

    def wear(self, told):
        """The look that the owner has chosen in the window, as it tells it: eight numbers. Anything else changes nothing."""
        try:
            numbers = [float(part) for part in told.split()]
        except ValueError:
            return
        if len(numbers) == len(LOOK) and all(map(math.isfinite, numbers)):
            self.set(**{key: max(MOST[key][0], min(MOST[key][1], number)) for key, number in zip(LOOK, numbers)})

    def set(self, key="", value=None, **more):
        """Holds in this call also when the file cannot be written."""
        new = {key: value, **more} if key else more
        with self.lock:
            if any(self.values[key] != value for key, value in new.items()):
                self.values.update(new)
                try:
                    write_safely(self.path, json.dumps(self.values, indent=1))
                except OSError:
                    pass

    def add(self, key, much):
        """False when it was at its end already."""
        least, most = MOST[key]
        before, now = self[key], max(least, min(most, self[key] + much))
        self.set(key, now)
        return now != before

    @property
    def wait(self):
        """Seconds that the end of a sentence waits for what may still come."""
        return min(LONGEST, self["pause"] + self["learnt"])


# What is wished about the call itself ---------------------------------------------------------------------------------------------------------

_bit = r"(?:(?:a (?:bit|little)|much|even|un (?:poco|poquito)|mucho) )?"
_can = r"(?:(?:can|could|would|will) you |i want you to |(?:me )?(?:podes|podrias|puedes) |quiero que (?:me )?)?"
_speak = r"(?:(?:speak|talk|read|say (?:it|that))(?: to me)?|(?:habl|le)\w*)"
_when = (r"(?:when(?:ever)?|every time|as soon as|after|cuando|cada vez que|al|apenas) (?:i |the |my |se |la |mi )*"
         r"(?:log(?:ging)? ?(?:in|on)|sign(?:ing)? in|turn on|start|computer|pc|inici\w+|prend\w+|encend\w+|enciend\w+|arranc\w+|"
         r"entr\w+)(?: \w+){0,4}")
_start = r"(?:start|open|begin|launch|run|be (?:there|ready)|abrite|abrir?te|abrete|empeza|empieza|arranca|inicia(?:te)?|esta(?:te)? list[oa])"
_self = r"(?: up)?(?: (?:by yourself|automatically|on your own|sol[oa]|automaticamente|por tu cuenta))?"
_thinks = r"(?:(?:when|while) you(?:'re| are)? (?:think|work)(?:ing)?|(?:cuando|mientras) (?:pensas|piensas|trabajas))"
_tone = (rf"(?:(?:the |a |any |un |el |los |las )?(?:thinking (?:sound|tone|noise)|beep(?:ing)?|(?:sound|tone|noise|sonido|pitido|tono)(?= {_thinks}|"
         rf"s {_thinks}))s?(?: {_thinks})?)")
_headset = r"(?:the |my |los |mis )?(?:ear ?buds?|ear ?phones?|head ?phones?|headset|auriculares|audifonos)"
_computer = r"(?:the |my |your |this |la |tu |mi )?(?:laptop|computer|pc|notebook|compu(?:tadora)?)"
_listen = r"(?:use|take|switch to|listen (?:through|with|to me through)|usa|escucha(?:me)? (?:por|con)|cambia a)"
_mic = r"(?:microphone|mic)"
_letters = (r"(?:your (?:letters|text|font|words)(?: (?:in|of) (?:your|the) window)?|the (?:letters|text) (?:in|of) your window|"
            r"your window(?:'s)? (?:letters|text)|(?:tus|las) letras(?: de (?:tu|la) ventana)?)")

FORMS = [(name, re.compile(form)) for name, form in (
    ("again", r"(?:what|pardon|sorry|come again|what was that|what did you (?:just )?say|(?:say|repeat) (?:that|it|the last (?:one|thing))(?: to me)?"
              r"(?: again| once more)?|read (?:that|it)(?: to me)? (?:again|once more)|repeat|tell me (?:that )?again|i (?:didn't|did not|"
              r"couldn't) (?:hear|catch|get|understand) (?:that|you|it)|"
              r"que|como|que dijiste|repeti(?:lo|melo|me)?(?: eso| lo ultimo)?|repite(?:lo|melo|me)?(?: eso| lo ultimo)?|"
              r"deci(?:lo|melo) (?:de nuevo|otra vez)|dime(?:lo)? (?:de nuevo|otra vez)|no te (?:escuche|oi|entendi)|no (?:escuche|entendi))"),
    ("help", r"what (?:can|could|do|should|may) i (?:say|tell you|ask)(?: (?:here|now|to you|you))?|what are (?:the|my) (?:commands|options|choices)|"
             r"(?:que|cuales) (?:puedo|podria|son)(?: (?:las|mis))? (?:decir(?:te)?|pedir(?:te)?|opciones)(?: ahora)?|que te puedo (?:decir|pedir)"),
    ("speak slower", rf"{_can}{_speak} {_bit}(?:slower|more slowly|slowly|mas (?:lento|despacio)|despacio)|(?:you (?:speak|talk)|hablas) (?:too|muy|"
                     rf"demasiado) "
                     r"(?:fast|quickly|rapido)"),
    ("speak faster", rf"{_can}{_speak} {_bit}(?:faster|more quickly|quicker|mas rapido)|(?:you (?:speak|talk)|hablas) (?:too|muy|demasiado) "
                     r"(?:slow|slowly|lento|despacio)"),
    ("speak louder", rf"{_can}{_speak} (?:up|{_bit}(?:louder|more loudly|mas (?:fuerte|alto)))|i (?:can't|cannot) hear you|no te (?:oigo|escucho)"),
    ("speak softer", rf"{_can}{_speak} {_bit}(?:softer|quieter|lower|more (?:softly|quietly)|mas (?:bajo|bajito|suave))|(?:you(?:'re| are)|hablas) "
                     r"(?:too|muy|demasiado) (?:loud|fuerte|alto)"),
    # These may also be about the music or the work; call.py knows which of them goes on.
    ("slower", rf"{_bit}(?:slower|more slowly|mas (?:lento|despacio))|too fast|(?:muy|demasiado) rapido"),
    ("faster", rf"{_bit}(?:faster|quicker|mas rapido)|too slow|(?:muy|demasiado) lento"),
    ("louder", rf"{_bit}(?:louder|mas (?:fuerte|alto))"), ("softer", rf"{_bit}(?:softer|quieter|mas (?:bajo|bajito|suave))"),
    ("more time", rf"{_can}(?:(?:give|leave) me|i need|dame|dejame|me das|necesito) {_bit}(?:more|mas) (?:time|tiempo)"
                  r"(?: (?:to|for|when i(?:'m| am)?|while i(?:'m| am)?|para|cuando|mientras) (?:speak|talk|finish|think|answer|habl|termin|pens|"
                  r"respond|contest)\w*)?|"
                  r"(?:don't|do not|stop) (?:interrupt(?:ing)?|cut(?:ting)?) me(?: off)?|you (?:keep )?(?:cut|cutting|interrupt|"
                  r"interrupting) me(?: off)?|"
                  r"let me finish(?: (?:speaking|talking|my sentence))?|wait longer(?: (?:for me|until i(?:'m| am) (?:done|finished)))?|i (?:speak|"
                  r"talk) slowly|"
                  r"no me (?:interrumpas|cortes)|me (?:cortas|interrumpis|interrumpes)|dejame terminar(?: de hablar)?|espera(?:me)? mas(?: tiempo)?|"
                  r"hablo (?:lento|despacio)"),
    ("less time", r"(?:give me|wait) less(?: time)?|(?:don't|do not) wait (?:so|that|as) long|you wait too long|i need less time|"
                  r"no esperes tanto|esperas (?:demasiado|mucho)|dame menos tiempo|espera menos"),
    ("read on", r"(?:go on|keep|continue) reading|read (?:on|more|the rest|me the rest)|(?:segui|sigue) leyendo|le(?:e|eme) (?:mas|el resto)"),
    ("voice off", r"(?:(?:don't|do not|stop) (?:read|say)(?:ing)?|no (?:me )?leas) (?:your answers |the answers |anything |it |tus respuestas )?"
                  r"(?:aloud|out loud|en voz alta)(?: any ?more| mas)?|(?:turn|switch) (?:off your voice|your voice off)|(?:don't|do not) (?:speak|"
                  r"talk) "
                  r"(?:any ?more|at all|from now on)|(?:only|just) (?:write|show me text)|apaga tu voz|solo (?:escribi|escribe|texto)"),
    ("voice on", r"(?:(?:speak|talk)(?: to me)? (?:aloud|out loud|again)|you (?:can|may) (?:speak|talk)(?: again)?|read your answers (?:aloud|"
                 r"out loud)|"
                 r"(?:turn|switch) (?:on your voice|your voice (?:back )?on)|habla(?:me)? (?:de nuevo|otra vez|en voz alta)|podes hablar|"
                 r"puedes hablar|"
                 r"le(?:e|eme) tus respuestas(?: en voz alta)?|(?:prende|encende|enciende) tu voz)"),
    ("sound off", rf"(?:no (?:more )?|stop |without |(?:turn|switch) off |(?:don't|do not) (?:make|play) |sin |apaga |saca |no hagas ){_tone}|"
                  rf"stop beeping"),
    ("sound on", rf"{_can}(?:(?:turn|switch) on |(?:make|play|use|give me) |i want |quiero |hace(?:r|me)? |haz(?:me)? |pone(?:r|me)? |pon(?:me)? |"
                 rf"prende |usa ){_tone}"),
    ("opens off", rf"(?:(?:don't|do not|stop|never|no) (?:(?:te )?(?:start|open|begin|abras|inicies|arranques)(?:ing)?){_self}(?: any ?more|"
                  rf" mas)? {_when}|"
                  rf"(?:don't|do not|stop) (?:start|open)(?:ing)? (?:by yourself|automatically|on your own)|no te abras (?:mas )?sol[oa])"),
    ("opens on", rf"{_can}{_start}{_self} {_when}|{_can}{_start} (?:by yourself|automatically|on your own)|{_start} (?:together )?(?:with|con) "
                 r"(?:the |my |la |mi )?(?:computer|pc|windows|computadora|compu)|(?:abrite|abrete|empeza|arranca) sol[oa]"),
    ("headset on", rf"{_can}{_listen} (?:{_headset}(?:'?s?'? {_mic})?|el microfono de {_headset})"),
    ("headset off", rf"{_can}{_listen} (?:{_computer}(?:'?s?'? {_mic})|el microfono de {_computer})"),
    ("larger", rf"{_can}(?:make|agranda|hace|haz) {_letters} {_bit}(?:bigger|larger|mas grandes)|agranda {_letters}|{_bit}(?:bigger|"
               rf"larger) letters in your window"),
    ("smaller", rf"{_can}(?:make|achica|hace|haz) {_letters} {_bit}(?:smaller|mas (?:chicas|pequenas))|achica {_letters}"),
    ("small", r"make (?:yourself|your window) (?:small|smaller)|(?:get|move) out of the way|achicate|hacete chiquit[oa]|achica tu ventana"),
    ("large", r"make (?:yourself|your window) (?:big|bigger|large|larger)|show (?:me )?your(?:self| window)|agrandate|mostrate|muestrate|"
              r"mostra(?:me)? tu ventana"),
    ("doze", r"(?:(?:be|stay|keep) quiet|wait|sleep|(?:don't|do not) listen) until i (?:call you|say your name)|(?:only |just )?(?:listen|"
             r"wait) (?:only |just )?for your name|"
             r"(?:espera|quedate callad[oa]|dormi(?:te)?) hasta que (?:te llame|diga tu nombre)|espera (?:a que diga )?tu nombre"),
    ("log", r"(?:show|open)(?: me)? (?:your|the) log|(?:mostra|muestra|abri|abre)(?:me)? (?:tu|el) registro"),
    ("meant", r"(?:that|it) was (?:for|to) you|i (?:meant|was (?:talking|speaking) to) you|(?:era|eso era) para vos|te hablaba a vos|(?:era|"
              r"eso era) para ti"),
)]


@lru_cache(200)
def wish(said):
    """What these words, small and without signs, want of the call itself: one of the names above, or ""."""
    return next((name for name, form in FORMS if form.fullmatch(said)), "")


# The words of somebody who stutters -----------------------------------------------------------------------------------------------------------

# “s-s-stop”, “o… open”, “ab-abrí”: a beginning that the word itself repeats. “Re-read” and “co-coordinate” are whole words, unless said twice.
PIECES = re.compile(r"\b([^\W\d_]{1,3})(?:\s*(?:[-–—…]|\.{2,3})\s*\1)*\s*(?:[-–—…]|\.{2,3})\s*(?=\1[^\W_])", re.I)
WHOLE = ("re", "co", "e", "de", "pre")
OPEN = re.compile(r"\b([^\W\d_]{1,3})((?:[ ,]+\1\b)+)[ ,]+(?=\1[^\W_])", re.I)               # “st st stop”; of “to to Tom” one stays


def fluent(text):
    """The same without the pieces of words before the word itself. Whole words that are repeated are left to speech.tidied, which knows them."""
    def piece(found):
        once = len(re.findall(r"[^\W_]+", found[0])) == 1
        return found[0] if once and found[1].lower() in WHOLE else ""

    def word(found):
        return f"{found[1]} " if len(found[1]) > 1 and plain(found[1]) in SMALL else ""
    return OPEN.sub(word, PIECES.sub(piece, text))


SMALL = frozenset("to the a an i in on it is no so do we be of la el lo le de te me se un una en que con por y o a si".split())


# The sounds -----------------------------------------------------------------------------------------------------------------------------------

# For each its tones: how high, and how many seconds. Up is good, down is not, and one soft tick says that it goes on.
TONES = {"heard": ((660, 0.07), (880, 0.09)), "thinks": ((440, 0.06),), "done": ((660, 0.08), (990, 0.16)), "failed": ((440, 0.1), (330, 0.18)),
         "listens": ((880, 0.07), (1175, 0.1)), "rests": ((880, 0.07), (660, 0.1)),         # a button of the headset has opened the microphone; it is closed
         "reminder": ((880, 0.16), (1175, 0.16), (1568, 0.36), (0, 0.15), (880, 0.16), (1175, 0.16), (1568, 0.36))}


def sound(name):
    """The samples of one of them, with 16 bits. Each tone swells and fades, or it would click."""
    made, loud = array("h"), 32767 * (RINGS if name == "reminder" else LOUD)
    for high, seconds in TONES[name]:
        count = int(RATE * seconds)
        made.extend(int(loud * math.sin(math.pi * i / count) * math.sin(2 * math.pi * high * i / RATE)) for i in range(count))
    return made


def as_file(samples):
    made = io.BytesIO()
    with wave.open(made, "wb") as file:
        file.setparams((1, 2, RATE, 0, "NONE", ""))
        file.writeframes(samples.tobytes())
    return made.getvalue()


def _play(data):
    if sys.platform == "win32":
        import winsound
        return winsound.PlaySound(data, winsound.SND_MEMORY | winsound.SND_NODEFAULT)
    if player := next((path for name in ("paplay", "aplay") if (path := shutil.which(name))), None):
        subprocess.run([player] + ["/dev/stdin"] * player.endswith("paplay"), input=data, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=5)


class Tones:
    """Plays them one after the other, in a thread of its own that begins with the first."""

    def __init__(self, play=_play):
        self.play, self.box, self.thread, self.files = play, queue.Queue(2), None, {}

    def __call__(self, name):
        if not self.thread:
            self.thread = threading.Thread(target=self._run, daemon=True)
            self.thread.start()
        try:
            self.box.put_nowait(name)
        except queue.Full:
            pass                                # an old sound is worth nothing

    def _run(self):
        while True:
            name = self.box.get()
            self.files[name] = self.files.get(name) or as_file(sound(name))
            try:
                self.play(self.files[name])
            except (OSError, RuntimeError, subprocess.SubprocessError):
                pass                            # no loudspeaker; the window shows the same
