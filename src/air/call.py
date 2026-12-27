"""A call: LAL Air listens without a pause, does what is said, and answers aloud until somebody hangs up.

The window belongs to the screen helper (desktop/port.py, “The call”), hearing and speaking to voice/, and the work is done by the same Agent as in
the terminal. Here they are joined: who is meant, what counts as an answer, what is said aloud, and when.

What goes on is seen in the window and not heard (Work). Aloud are only answers to questions, questions to the owner, reminders, and in one short
sentence what did not work. Finished work is silent.

Nobody waits for anybody. The thread of the recogniser (began, part, said, level) and the one of the helper (happened) only note what came, and return
at once. One thread does the requests, one after the other, one shows, one speaks, one stops things, and the main one looks at the clock (tick).
"""
from __future__ import annotations

from collections import deque
from contextlib import suppress
from difflib import SequenceMatcher
from functools import partial
import importlib
from pathlib import Path
import pkgutil
import queue
import re
import sys
import threading
import time
import traceback

from . import cli, ease, says
from .bar import SHOWN, lines_of
from .approvals import FOLDER as APPROVALS, Approvals
from .basics import Result, Stopped, Trouble, plain, quoted
from .brain import BrainError
from .core.answers import Reply
from .core.caller import Caller, Line
from .core.words import AWAY, HEARD, NEARBY, UNHEARD
from .diary import Diary, awake
from .heed import meant
from .owner import Owner
from .prose import clean
from .speech import ROLES, SENTENCES, Speech, language
from .store import held
from .term import OPTIONS, Question, earlier, keep

TICK = 0.05             # seconds between two looks at the clock
CARDS = 2.0             # and between two looks for a card that waits for a yes
OFTEN = 0.1             # and between two views of what changes all the time: how loud it is, and an answer that is being written
DONE, FAILED = 4, 20    # seconds in which the window shows that something is done, or that it did not work
REACTION = 0.6          # who answers a question has read or heard some of it; what began earlier was no answer
PATIENCE, LONG = 45, 300        # seconds that a question waits: usually, and when the owner has to do something first
BESIDE, READS = 120, 8          # one that stands right at a button waits so long, and a second more for each so many letters of it
QUIET, LEAVES = 600, 60         # seconds without a word before it asks whether somebody is there, and then hangs up
GOES_ON = 2             # seconds in which the rest of a sentence may still come that was taken for finished too early
BREATH = 0.8            # seconds between two parts of one sentence
ECHO = 60               # seconds in which the same words are not said aloud once more
TAIL = 0.4              # seconds after a sentence in which the microphone can still hear it
LONGEST_LINE = 60       # seconds that a sentence waits for the one before it
PAUSES = 2, 4, 8        # seconds between the attempts to listen again, after a recogniser or a microphone failed
PASSING = "thinking", "loading", "paused"            # what is said meanwhile, and is no step
MANY = 5                # so many answers of a long list are read aloud at a time
DOZES = 120             # seconds without a word after which it waits for its name again, for owners who have it there from the start
TICKS = 5               # seconds between two sounds while it thinks
THINKS = 2.5            # seconds that somebody who has pressed the button of a headset may stop in the middle, beside the one that ends a sentence
CLOSES, NOBODY, SLEEPY = 0.6, 8, 15      # seconds after which the microphone closes that was opened with it: after what was said, when nothing was
                        # said, and when no sound came from it at all, because a headset needs a while to change to its microphone
RECENT = 20             # seconds in which “slower” still means the voice that was just heard
SLOW, HANGS = 90, 300   # seconds without a sign of life after which work is called slow, and after which it is given up
LETS_GO = 10            # seconds that work may take to end after a stop
ASKS, GLANCE = 2.0, 0.4         # seconds that the menu waits for the voices and the models, and for news of models that were listed before
SETTLES = 0.6                   # seconds that a slider has to rest before a sample is said
LOUDER = 20             # “speak louder”: so much of a hundred
AGAIN_FILE, ANSWERS = "call.again", 15      # what a second start leaves for the call that is open, and how many seconds it waits for that one

# What is said --------------------------------------------------------------------------------------------------------------------------------
# heed.meant reads “stop”, “wait”, “no, the other one” and their like. Here is what only a call needs. The forms are compared with plain words: small
# letters, no accents and no signs.

EDGES = re.compile(r"^(?:(?:please|por favor|now|ahora|ya|ok|okay|hey|well|oh|uh|um|che|bueno|so|and|y|then|thanks|thank you|gracias)\s+)+|"
                   r"(?:\s+(?:please|por favor|now|ahora|ya|then|thanks|thank you|gracias))+$")
# Its name, as the recogniser writes it: “Lal air”, “Lawl Air”, “Hey lao air”, “Lau, go on”, and in Spanish “Laler”.
NAME = re.compile(r"^\W*(?:(?:(?:hey|hi|hello|ok|okay|hola|che|oye|ey)\W+)?l(?:\w{0,2}l|a[ouw])\W*(?:aire?|er)\b|"
                  r"(?:hey|hi|hello|ok|okay|hola|che|oye|ey)\W+air\b|(?:(?:hey|che|oye|ey)\W+)?la[lou]\s*[,.:]|air\s*[,.!:])\W*", re.I)
BYE = r"(?:good ?bye|bye(?: bye)?|chau(?: chau)?|chao|adios|hasta luego|that's all|eso es todo)"
# What somebody says to another person, not to a computer.
ASIDE = re.compile(
    r"\b(?:i'm|i am|im|we're|we are) (?:\w+ )?(?:on|in) (?:the|a|an|another|my) (?:phone|call|meeting|other line)\b|"
    r"^(?:\w+[ ,]+){0,2}on the phone\b|\b(?:he|she|they|mum|mom|dad) (?:is|are|was) on the phone\b|"
    r"\bi(?:'ll| will) (?:call|ring|text) you\b|\b(?:let me|can i) call you back\b|\bcall you (?:back|later)\b|"
    r"\b(?:wasn't|was not|not|isn't) (?:talking|speaking) to (?:you|the computer|it)\b|^(?:no )?not you\b|\bwho is it\b|"
    r"^(?:come in|coming|i'm coming)$|"
    r"\b(?:estoy|estamos|esta|estaba|hablando|hablo|ando|espera|perdon|un segundo|un momento)\W+(?:\w+\W+){0,2}(?:al|en el|por) telefono\b|"
    r"^(?:al|por) telefono\b|\bestoy en (?:una|otra) (?:llamada|reunion)\b|"
    r"\b(?:te|lo|la) llamo (?:despues|luego|mas tarde|en un|cuando|manana)\b|\b(?:ahora|despues|luego) te llamo\b|"
    r"\bno (?:te (?:hablo|hablaba) a vos|es (?:a|con|para) (?:vos|ti))\b|\bno estaba hablando con(?:tigo| vos)\b|^(?:ya voy|pase|pasa)$")
KINDS = [(kind, re.compile(form)) for kind, form in (
    ("stop", r"no no (?:no )*(?:wait|espera)(?: (?:wait|espera))*|no no(?: no)+|stop what you(?:'re| are) doing|"
             r"(?:para|basta)(?: (?:eso|esto|todo|con eso))+"),
    ("hang up", rf"(?:{BYE} )*(?:please |por favor )?(?:you can |podes |puedes )?(?:hang up|end (?:the |this )?call|cort(?:a|ar)(?: la llamada)?|"
                rf"colg(?:a|ar)(?: la llamada)?|cuelga|(?:termina|terminar|finaliza|finalizar) la llamada)(?: {BYE})*"),
    ("mute",
     r"(?:stop|don't|do not) listen(?:ing)?(?: to me)?|mute (?:yourself|me|(?:the |my )?(?:microphone|mic))|close the microphone|"
     r"(?:turn|switch) off (?:the |my )?(?:microphone|mic)|(?:turn|switch) (?:the |my )?(?:microphone|mic) off|deja de escuchar(?:me)?|"
     r"no (?:me )?escuches(?: mas)?|(?:apaga|silencia|cerra|cierra) el microfono"),
    ("quiet", r"(?:be )?(?:quiet|silent)|silence|sh+|shush|hush|shut up|stop (?:talking|speaking|reading)|(?:don't|do not) (?:talk|speak)|silencio|"
              r"callate|calla|no hables(?: mas)?|deja de hablar|no (?:lo )?leas mas"),
)]
FILLER = re.compile(r"(?:(?:ok|okay|right|good|great|nice|cool|wow|thanks|thank you|a lot|very much|mm+|mhm|hm+|ah+|oh+|i see|got it|very good|"
                    r"well done|excellent|awesome|gracias|muchas|bien|muy bien|genial|buenisimo|barbaro|joya|aja|listo|ya esta|de nada|hello|hi|"
                    r"hola|bueno|excelente)(?: |$))+")
# “could we speak Spanish”, “can we switch to Spanish”, “quiero hablar en español”: nothing but these words, the name of a language, and a verb.
# The recogniser of one language writes the name of the other as it can.
ENGLISH, SPANISH = re.compile(r"(?:en|in)gl[ei]\w*"), re.compile(r"(?:spani\w*|espan\w*|castellano)")
SPEAKS = re.compile(r"(?:speak|talk|switch|chang|listen|understand)\w*|(?:habl|cambi|escuch|entend|entiend|convers)\w*|pas(?:a|ar|ate|emos)|language|idioma|lengua")
PUTS = re.compile(r"(?:put|set|turn|make|go|use|do|pon|pone|ponete|poner|usa|usar)(?:l[oa]|me)?|pasal[oa]|cambial[oa]")
AROUND = set("""i we you me us my our your the a to in into on for of from now instead again then only just rather really always both can could may shall
    should will would want wanna like love prefer need have let's let us do does don't not i'd we'd i'm we're it this that is ok hello hi with
    voice call conversation recognition speech microphone mode start try begin continue keep please
    quiero queria quisiera preferiria prefiero podemos podes puedes podrias puedo vamos me te se le lo la el un una en a al de del que y con por favor
    mi tu su voz llamada conversacion modo ahora mejor siempre solo solamente no si hola empeza empezar segui seguir sigamos""".split())
AGREES = re.compile(r"\b(?:yes|yeah|yep|yup|sure|ok|okay|of course|go ahead|do it|please do|absolutely|definitely|si|dale|claro|adelante|hacelo|"
                    r"hazlo|por supuesto|obvio)\b|^(?:please|all right|alright|right|good|great|fine|perfect|correct|exactly|bueno|esta bien|vale|"
                    r"de acuerdo|perfecto|listo)\b")
REFUSES = re.compile(r"\b(?:no|not|don't|dont|never|nope|nah|cancel|nunca|jamas|tampoco|cancela)\b")
ASKS_ITSELF = re.compile(r"^(?:may|shall|can|could|should) i\b|^(?:puedo|lo hago)\b")       # its own question, heard back from the loudspeaker
SO_BE_IT = re.compile(r"\b(?:why not|no problem|no worries|not at all|i (?:don't|do not) mind|i (?:think|guess|suppose) so|"
                      r"(?:por que|como) no|no hay (?:problema|drama)|no me molesta|(?:creo|supongo) que si)\b")        # a yes with a “no” in it
REPEATS = re.compile(r"(?:what|pardon|sorry|what was that|what did you say|(?:say|read) (?:that|it) again|repeat(?: that)?|que|como|que dijiste|"
                     r"repeti\w*|repite\w*|otra vez|de nuevo)")
SMALL = set("""it that this them these those all one ones the a an to in of for my your our now please then just and i you we can may should could
    would will do does go is are be on y el la los las lo le les se me mi mis tu tus te nos un una unos unas eso esto esta este esos estas todo toda
    todos todas ya ahora por favor a al de del en con que es ahi nomas podes puedes thanks thank gracias hey oh bueno well so quiero want""".split())
ORDINALS = {word: place for place, words in enumerate((
    "first 1st one 1 primero primera primer uno", "second 2nd two 2 segundo segunda dos", "third 3rd three 3 tercero tercera tercer tres",
    "fourth 4th four 4 cuarto cuarta cuatro", "fifth 5th five 5 quinto quinta cinco", "sixth 6th six 6 sexto sexta seis",
    "seventh 7th seven 7 septimo septima siete", "eighth 8th eight 8 octavo octava ocho", "ninth 9th nine 9 noveno novena nueve",
    "tenth 10th ten 10 decimo decima diez", "eleventh 11th eleven 11 once", "twelfth 12th twelve 12 doce")) for word in words.split()}
ORDINALS.update(dict.fromkeys("last ultimo ultima".split(), -1))
# “No, leave it”: none of the answers that were offered, but one all the same.
DECLINES = re.compile(r"(?:(?:no|nah|nope|please|just|por favor)\s+)*(?:no|leave it(?: (?:alone|be|as it is))?|never ?mind|forget it|neither|"
                    r"none(?: of (?:them|these|those))?|deja(?:lo|la)?(?: asi)?|no importa|ningun[oa]?(?: de (?:ellos|ellas|esos|esas))?|olvidalo)")
# What somebody says who has seen a reminder. `card`: it can only be about that.
SEEN = re.compile(r"(?:(?:ok|okay|yes|yeah|right|all right|thanks|thank you|got it|done|i did(?: it)?|i (?:saw|see|heard|know)(?: it)?|gracias|listo|"
                  r"dale|bueno|entendido|si|ya (?:esta|lo vi|lo hice|se))(?: |$))*(?P<card>(?:(?:close|hide|dismiss|clear|remove|stop|"
                  r"turn off|take away|cerr[ae]|cierra|sac[ae]|quit[ae]|apag[ae]) (?:the |that |this |el |la |ese |esa )?(?:reminder|notification|alarm|alert|card|note|"
                  r"recordatorio|aviso|alarma|notificacion|cartel)(?: please| por favor| now| ya)?)?)")
OUT = re.compile(r"(?:cancel|none|nothing|neither|keep|leave|dejar|ningun|nada)")


def _deeds(*rows):
    return [(re.compile(rf"\b(?:{there})\b"), re.compile(rf"(?:{said})(?:me|se|nos)?(?:l[oae]s?)?")) for there, said in rows]


# For each kind of deed the words of a question about it, and the words with which the owner says it: “yes, send it”.
DEEDS = _deeds(
    (r"send\w*|submit|post|publish|share|reply|envi\w+|mand\w+|public\w+|compart\w+",
     r"send|submit|post|publish|share|reply|envi\w+?|mand\w+?|public\w+?|compart\w+?"),
    (r"pay\w*|buy|order|purchase|subscribe|donate|pag\w+|compr\w+|pedido|suscri\w+",
     r"pay|buy|order|purchase|subscribe|donate|pag\w+?|compr\w+?|suscrib\w+?"),
    (r"delete\w*|remove|erase|empty|discard|trash|recycle|uninstall|wipe|borr\w+|elimin\w+|vaci\w+|papelera|descart\w+|desinstal\w+",
     r"delete|remove|erase|empty|discard|trash|uninstall|wipe|throw|away|borr\w+?|elimin\w+?|vaci\w+?|tir\w+?|descart\w+?|desinstal\w+?"),
    (r"run|start|command\w*|install\w*|script|program|ejecut\w+|comando\w*|instal\w+|programa",
     r"run|start|execute|install|ejecut\w+?|corr\w+?|instal\w+?|inici\w+?"),
    (r"shut|restart|log out|apag\w+|reinici\w+|sesion",
     r"shut|down|off|turn|restart|reboot|log|out|apag\w+?|reinici\w+?|cerr\w+?|cierr\w+?|sesion"),
    (r"replace\w*|overwrite|reemplaz\w+|sobrescrib\w+", r"replace|overwrite|reemplaz\w+?|sobrescrib\w+?|pis\w+?"),
    (r"type|write|escrib\w+", r"type|write|escrib\w+?"),
    (r"press|presion\w+", r"press|click|push|presion\w+?|apret\w+?|toc\w+?"),
    (r"move|copy|rename|drag|draw|muevo|copio|cambio|arrastr\w+|dibuj\w+",
     r"move|copy|rename|drag|draw|mov\w+?|copi\w+?|cambi\w+?|arrastr\w+?|dibuj\w+?"),
    (r"switch|change\w*|activar|desactivar", r"switch|turn|on|off|change|activ\w+?|desactiv\w+?|cambi\w+?"),
    (r"get|download\w*|fetch|descarg\w+", r"get|download|fetch|descarg\w+?|baj\w+?|tra\w+?"),
    (r"allow|permit|accept|sign|permit\w+|acept\w+|firm\w+", r"allow|permit|accept|sign|permit\w+?|acept\w+?|firm\w+?"),
)


# Nothing can follow these words, so the end of the sentence is not waited for as long.
WHOLE = re.compile(r"(?:keep )?(?:scroll(?:ing)?|page) (?:up|down)|baja|subi|bajar|subir|(?:press |apreta )?(?:enter|escape|tab)|(?:do it |do that )?again|"
                   r"once more|one more time|repeat(?: (?:it|that))?|otra vez|de nuevo|una vez mas|(?:hacelo|repetilo) (?:otra vez|de nuevo)|repetilo")


def words_of(text):
    return " ".join(re.findall(r"[^\W_]+(?:'[^\W_]+)*", plain(text)))


def kind_of(text, lang="en"):
    """What a sentence is by its words alone: "stop", "wait", "go on", "yes", "no", "correction", "goodbye", one of KINDS, "filler",
    "aside" when somebody else is meant, or "" for everything that has to be done or understood."""
    said = words_of(text)
    if ASIDE.search(said):
        return "stop" if re.match(r"(?:stop|cancel|para|basta)\b", said) else "aside"
    bare = EDGES.sub("", said)
    kind = next((kind for kind, form in KINDS if form.fullmatch(bare)), "") or meant(text, lang) or "filler" * bool(FILLER.fullmatch(said))
    return "goodbye" if kind == "bye" else kind


def language_wished(said):
    """("en" or "es", whether that is certain) when the owner wants to speak it from now on, otherwise ("", False). “In Spanish” and “put it in
    Spanish” may also be about the last answer."""
    named, verbs, rest = [], 0, EDGES.sub("", said).split()
    for i, word in enumerate(rest):
        lang = "en" if ENGLISH.fullmatch(word) else "es" if SPANISH.fullmatch(word) else ""
        if lang:                                            # “I don't speak English”, “not English, Spanish”
            other = any(no in rest[:i] for no in ("not", "don't", "can't", "no")) and not named
            named.append({"en": "es", "es": "en"}[lang] if other else lang)
        elif SPEAKS.fullmatch(word) and not PUTS.fullmatch(word):
            verbs += 1
        elif word not in AROUND and not PUTS.fullmatch(word):
            return "", False
    if len(set(named)) != 1:
        return "", False
    return named[0], bool(verbs) and not re.match(r"(?:do|does|can|could) (?:you|it) (?:speak|understand)\b|(?:hablas|entendes|entiendes)\b", said)


class Asked(Question):
    """A question in a call. `hard`: a bare “yes” is not enough, because a microphone also hears other people and televisions."""

    def __init__(self, text, options, default, detail="", hard=False, patience=PATIENCE):
        super().__init__(text, options, default, detail)
        self.hard, self.patience = hard, patience
        self.near, self.beside = None, 0.0          # what on the screen it is about; how many seconds it waits when it stands there
        self.limit, self.again = None, 0            # seconds after which it ends in any case, and after which it is said once more
        self.number, self.since, self.read = 0, None, False         # since: when the window showed it; read: aloud
        self.told = 0                               # so many of its answers were read
        about = words_of(f"{text} {detail}")
        self.about = set(about.split()) - SMALL
        self.deeds = [said for there, said in DEEDS if there.search(about)]
        self.reply = None                           # what understands the answers instead, when a model of the core works

    def of_core(self, limit, again, deed=None, say=None, ordered=""):
        """A question while a model works that has the computer in its own hands: it stays open for long, because its owner may be at the door, and
        its answers are understood in core/answers.py."""
        self.patience, self.limit, self.again = limit, limit, again
        self.reply = Reply(self, deed, say, ordered) if "yes" in self.options else None
        return self

    @property
    def below(self):
        """What is to be seen below the question: the detail, without what the question says already. Of a message it holds the beginning, and of a
        short one everything; then the same words do not stand there twice."""
        said = f" {words_of(self.text)} "
        lines = [line for line in self.detail.splitlines() if not (line.startswith("→ ") and f" {words_of(line)} " in said)]
        return "" if all(f" {words_of(line)} " in said for line in lines) else "\n".join(lines)

    @property
    def hint(self):
        """How this question is answered by voice, where a bare yes is not enough: said at its end."""
        return self.reply.hint if self.reply and self.hard else ""

    def heard(self, said, over=False):
        """The option that these words choose, "" when a bare yes is not enough here, or None when they are no answer. `over`: they were said while
        the question was still being read aloud, so they may be a piece of it."""
        if "yes" not in self.options:
            return self._option(said)
        if self.reply:
            return self.reply.heard(said, over)
        if self.leaves(said):
            return "no"
        if ASKS_ITSELF.match(said):
            return None
        said = SO_BE_IT.sub("yes", said)
        if kind_of(said) in ("yes", "go on") or kind_of(said, "es") in ("yes", "go on"):
            return "" if self.hard else "yes"               # “all right”, “go on”, “dale”: every way to say it that route.py knows
        if REFUSES.search(said):
            return "no" if len(said.split()) <= 12 or re.match("no|never|nunca", said) else None
        agrees, others = bool(AGREES.search(said)), self.beyond(said)
        named = any(self._deed(word) or len(word) > 2 and word in self.about for word in AGREES.sub(" ", said).split())
        if others:
            return "" if agrees and named and self.hard else None
        if named and agrees or not over and any(self._deed(word) for word in said.split()):
            return "yes"                                    # “delete it”. The name of a file alone is no yes: anybody can say “the report”
        return ("" if self.hard else "yes") if agrees else None

    @property
    def out(self):
        """The answer that changes nothing, or None: the default of a list can be its first entry."""
        return next((option for option in self.options if option == "no" or OUT.match(words_of(self.names[option]))), None)

    def leaves(self, said):
        """Whether these words want none of it: “no, leave it”."""
        return bool(self.options) and "go on" not in self.options and bool(DECLINES.fullmatch(EDGES.sub("", said)))

    def chooses(self, said):
        """Whether these words, which would end the work otherwise, are an answer: “leave it”, or “cancel” where there is such a button."""
        if self.reply:
            return self.reply.chooses(said)
        return self.leaves(said) and self.out is not None or "yes" not in self.options and bool(self.options) and self._option(said) is not None

    def beyond(self, said):
        """The words that have nothing to do with the question or with an answer: “to Tom”."""
        rest = REFUSES.sub(" ", AGREES.sub(" ", said)).split()
        return [word for word in rest if word not in SMALL and word not in self.about and not self._deed(word)]

    def _deed(self, word):
        return any(form.fullmatch(word) for form in self.deeds)

    def _option(self, said):
        if "go on" in self.options:
            ready = re.fullmatch(r"(?:i'm |i am |estoy |ya )?(?:done|ready|finished|listo|lista|ya esta)", said)
            return "go on" if ready or kind_of(said) in ("go on", "yes") else None
        words = [word for word in said.split() if word not in SMALL - {"one"} | {"number", "option", "numero", "opcion", "take", "use", "usa"}]
        words = words[:-1] if len(words) > 1 and words[-1] == "one" else words
        place = ORDINALS.get(words[0]) if len(words) == 1 else None
        if place is not None and place < len(self.options):
            return self.options[place]
        names = {option: words_of(self.names[option]).split() for option in self.options}
        alike = lambda word, name: word == name or len(word) > 3 and len(name) > 3 and (name.startswith(word) or word.startswith(name))
        fits = [option for option, name in names.items() if words and all(any(alike(word, part) for part in name) for word in words)]
        if len(fits) == 1:
            return fits[0]
        # “Press don't save”: the whole name and hardly a word more. “Don't cancel” does not choose “Cancel”.
        around = lambda name: [word for word in words if word not in name]
        whole = [option for option, name in names.items() if name and set(name) <= set(said.split()) and len(around(name)) < 2
                 and not re.search(r"\b(?:not|don't|dont|never|nunca)\b", " ".join(around(name)))]
        longest = max((len(names[option]) for option in whole), default=0)
        if whole := [option for option in whole if len(names[option]) == longest]:
            return whole[0] if len(whole) == 1 else None
        near = [option for option, name in names.items() if SequenceMatcher(None, EDGES.sub("", said), " ".join(name)).ratio() >= 0.8]
        if len(near) == 1:
            return near[0]                                  # “don't say”, as it was heard
        return self.out if self.leaves(said) else None

    def aloud(self, say, begin=0):
        """The answers as they are read aloud, a few at a time: who cannot see the buttons has to know them. Yes and no are never said, because the
        microphone hears it."""
        if not self.options or {"yes", "go on"} & set(self.options):
            return []                                       # “always” is understood, but nobody is told to say it
        names = [says.aloud(UNSAID.sub("", self.names[option]).strip(" .") or option, say.lang) for option in self.options]
        if len(names) <= 3:
            return [] if begin else [say("call or", first=", ".join(names[:-1]), last=names[-1])] if len(names) > 1 else [f"{names[0]}."]
        told = [say("call choice", number=number, what=name) for number, name in enumerate(names, 1)][begin:begin + MANY]
        left = len(names) - begin - len(told)
        return told + [say("call more choices", count=left)] * bool(told and left > 0)


# What is said aloud -------------------------------------------------------------------------------------------------------------------------

# What only an eye can use: the folders before a name, the address of a server, the name of a model, the inside of a flaw, a sum before its result,
# and which controls came or went.
LISTED = r"(?:new|gone|apareció|ya no está): (?=(?:\w+ ){1,3}“)(?:“[^”\n]*”|[^“.;\n])+"
UNSAID = re.compile(rf"; {LISTED}|(?<=[.!?] ){LISTED}[.;]?|(?:,? )?\b[\w.-]+:(?:e?\d+(?:\.\d+)?b|latest)\b[\w.-]*|"
                    r"\b[a-z]:\\(?:[^\\/:*?\"<>|“”\n]+\\)*|(?<![\w/.:~])~?/(?:[^\s/:“”]+/)+|"
                    r"\s+(?:at |en |in )?(?:https?://)?(?:localhost|\d{1,3}(?:\.\d{1,3}){3})(?::\d+)?\b(?:/[^\s)]*)?|"
                    r"\s*\(\w*(?:error|exception)\b.*?\)(?=[.\s]|$)|^[\d\s.,()+\-−×÷*/^%]+= ?(?=\S)", re.I | re.M)
# “Display is 0” is “Display is 7” now: the second one says it all.
BECAME = re.compile(r"“(\w+)\b[^”]*” (?:is|ahora es) “(\1\b[^”]*)”(?: now)?")
# A sentence that ends in a command to be typed.
TYPED = re.compile(r"[^\s.!?][^.!?\n]*: (?:air|ollama|winget|sudo|pip|/)\s?\w[^\n]*")


def for_ear(text, say, over=True, most=5, letters=420):
    """The sentences of an answer that are read aloud: its beginning, and three entries of a list. As long as it is being written (`over` is false)
    they only become more; at the end one sentence tells where the rest is."""
    from .voice.mouth import ENTRY, FENCE, finished, sentences
    text = text if over else text[:finished(text)]
    text, typed = TYPED.subn("", BECAME.sub(r"\2", UNSAID.sub("", text)))
    kept, left, entries, code = [], [], 0, False
    for line in text.splitlines():
        code ^= bool(FENCE.match(line))
        entries = entries + 1 if not code and ENTRY.match(line) else entries if not line.strip() or line[0].isspace() else 0
        (left if entries > 3 and line.strip() else kept).append(line)
    found, spoken, used = sentences("\n".join(kept)), [], 0
    if len(left) == 1 and over:
        found += sentences(left.pop())
    for sentence in found:
        if spoken and (len(spoken) == most or used + len(sentence) > letters):
            break
        spoken.append(says.aloud(sentence, say.lang))
        used += len(sentence)
    if over and (text.strip() or typed):
        while spoken and spoken[-1].endswith(":"):          # what it leads to can only be read
            spoken.pop()
        if len(spoken) < len(found) or not spoken or typed:
            spoken.append(say("call rest"))
        elif left:
            spoken.append(say("call others", count=len(left)))
    return spoken


# The whole name, or a greeting with a half of it. Less is enough while it listens, but not to wake it.
CALLED = re.compile(r"\W*(?:(?:hey|hi|hello|ok|okay|hola|che|oye|ey)\W+)?l(?:\w{0,2}l|a[ouw])\W*(?:aire?|er)\W*|"
                    r"\W*(?:hey|hi|hello|ok|okay|hola|che|oye|ey)\W+(?:air|la[lou])\W*", re.I)
NAMELESS = {plain(name) for pair in ROLES.items() for name in pair}


def filled(text, say, request=""):
    """A text of the program without empty quotation marks, which tell nobody anything: “Still to do: “”.” names the request instead, and a button
    without a name is called so."""
    text = re.sub(r":\s*(?=[.?!](?:\s|$))", lambda _: f": {quoted(request, 80)}", text) if request else text

    def named(found):
        before = plain(text[:found.start()])
        if request and (before.endswith(":") or not before):
            return quoted(request, 80)
        return say("call nameless" if any(before.endswith(role) for role in NAMELESS) else "call something")
    return re.sub(r"“\s*”|«\s*»", named, text)


def briefly(text, say, proof=()):
    """What did not work, in one short sentence. What was reached before that, and the rest, stands in the window."""
    for line in filter(None, map(str.strip, proof)):
        text = text.replace(line, " ")
    found = [sentence for sentence in for_ear(text, say, most=1) if sentence != say("call rest")]
    return found[0] if found and len(found[0]) <= 140 else say("call failed")


class Work:
    """What the window shows of one request: which steps are over, and which one runs. It never guesses how much is left."""

    def __init__(self, text, now):
        self.request, self.began, self.text, self.over = text, now, "", ""     # text: how it goes, in words; over: "done" or "failed"
        self.steps = []                                     # [words, mark]
        self.until, self.lasted = 0.0, 0.0

    def step(self, words):
        self._end()
        self.steps.append([words, "now"])
        self.text = ""

    def says(self, text, steps):
        """How it goes, from an ability that has no steps. With `steps` each of these sentences is one."""
        text = text.strip(" .…")
        if steps and text and re.sub(r"\d+", "", text) != re.sub(r"\d+", "", self.text):
            self._end()
            self.steps.append([text, "now"])
        elif steps and text and self.steps:
            self.steps[-1][0] = text                        # “Part 3 of 8” after “Part 2 of 8”
        self.text = text

    def _end(self, mark="done"):
        if self.steps and self.steps[-1][1] == "now":
            self.steps[-1][1] = mark

    def ends(self, how, text, now):
        self._end(how)
        self.over, self.text, self.lasted = how, text, now - self.began
        self.until = now + (DONE if how == "done" else FAILED)

    def phase(self, waits):
        if self.over or waits:
            return self.over or "paused"
        return "working" if self.steps or self.text else "thinking"

    def shown(self, waits, now, then=""):
        return {"request": self.request, "phase": self.phase(waits), "steps": [words for words, _ in self.steps],
                "marks": [mark for _, mark in self.steps], "at": 0, "of": 0, "text": self.text, "then": then,
                "seconds": round(self.lasted if self.over else now - self.began, 1)}


class Aloud:
    """The voice in the call. It is silent as soon as somebody speaks, and goes on when that was nothing. A thread of its own talks to the voice of
    the computer, which can take seconds to start."""

    def __init__(self, voice, silence, changed, flaw, clock=time.monotonic):
        self.clock, self.ended, self.again = clock, deque(maxlen=12), ""        # what was said to its end, and when; what was begun once more
        self.voice, self.silence, self.changed, self.flaw = voice, silence, changed, flaw       # voice() gives the Mouth for now, or None
        self.lock, self.box = threading.Lock(), queue.Queue()
        self.now, self.waiting = "", deque()        # what is being said, and what comes after it
        self.kept, self.paused, self.turn = [], False, 0
        self.cut = "", -1e9                         # the sentence that was broken off last, and when
        self.handed = False                         # whether the voice got anything since it was silenced last
        self.last, self.at = [], -1e9               # what was said last, for “say that again”, and when the voice was heard

    @property
    def busy(self):
        return bool(self.now or self.waiting)

    def say(self, *texts, now=False, soon=False):
        """`now`: also while the voice rests, because this has its hour. `soon`: right after the sentence that is being said, before the rest of a
        long story. What was said last is not said a second time."""
        from .voice.mouth import sentences
        given = [Line(sentence, text.lang, text.block) if isinstance(text, Line) else sentence
                 for text in texts for sentence in sentences(text)]                 # as the voice tells them back
        with self.lock:
            recent = [sentence for sentence, at in self.ended if self.clock() - at < ECHO]
            before = [*recent, *filter(None, (self.now, *self.waiting, *self.kept))]
            if given and not now and not isinstance(given[0], Line) and before[-len(given):] == given:
                return
            self.last = ([*self.last, *given] if self.busy or self.kept else given)[-12:] if given != self.last else given
            if self.paused and not now:
                self.kept = [*given, *self.kept] if soon else [*self.kept, *given]
                return
            if soon and self.waiting and all(isinstance(one, Line) for one in self.waiting):
                # What the voice has already got stays in front. The rest is lined up anew, behind this.
                later, self.turn = [one for one in self.waiting if not one.given], self.turn + 1
                self.waiting, given = deque(one for one in self.waiting if one.given), given + later
            self.waiting += given
            for sentence in given:
                self.box.put((self.turn, sentence))

    def pause(self):
        """Somebody seems to speak. A sentence that was cut off is begun once more, and not after every noise."""
        with self.lock:
            if not self.paused:
                cut, self.again = self.now if self.now != self.again else "", self.now or self.again
                self.kept, self.paused = [sentence for sentence in (cut, *self.waiting) if sentence], True
                for one in filter(lambda one: isinstance(one, Line), self.kept):
                    one.given = False
                self._cut()

    def go_on(self):
        with self.lock:
            kept, self.kept, self.paused = self.kept, [], False
        self.say(*kept)

    def hush(self):
        with self.lock:
            self.kept, self.paused = [], False
            self._cut()

    def echoes(self, said, since):
        """Whether these words are a piece of what the voice was saying when they began: its own sentence, back from the loudspeaker."""
        with self.lock:
            return any(at > since - TAIL and f" {said} " in f" {words_of(sentence)} " for sentence, at in (*self.ended, self.cut))

    def repeat(self):
        """The owner wants to hear it again."""
        with self.lock:
            self.ended.clear()

    def unsaid(self):
        """What was not heard to its end."""
        with self.lock:
            return list(self.kept) if self.paused else [*filter(None, (self.now,)), *self.waiting]

    def drop(self, blocks):
        """Leaves out the sentences of all other blocks, as far as the voice has not got them yet."""
        def stays(one):
            return not isinstance(one, Line) or one.given or one.block in (0, *blocks)
        with self.lock:
            self.waiting, self.kept = deque(filter(stays, self.waiting)), list(filter(stays, self.kept))

    def _is_next(self, turn, line):
        """Waits for the turn of this sentence. The voice gets one at a time beside the one that it says, so that the others can still be dropped, and
        another language waits until this one is silent. False when nobody wants to hear it any more."""
        end = self.clock() + LONGEST_LINE
        while True:
            with self.lock:
                if turn != self.turn or not any(one is line for one in self.waiting):
                    return False
                if self.waiting[0] is line and (not self.now or getattr(self.now, "lang", line.lang) == line.lang) or self.clock() > end:
                    line.given = self.handed = True
                    return True
            time.sleep(0.01)

    def _cut(self):
        self.cut = (self.now, self.clock()) if self.now else self.cut
        self.turn, self.now, self.handed = self.turn + 1, "", False
        self.waiting.clear()
        self.box.put((self.turn, ""))

    def told(self, sentence):
        """The voice begins with this sentence, or is silent. This comes from its own thread, so it can be about a sentence that was cut off
        meanwhile. That one must not be taken for the same words that wait to be said now, or nobody would ever hear them."""
        with self.lock:
            if sentence and not self.handed:
                self.cut = sentence, self.clock()
                return
            if self.now and self.now != sentence:
                self.ended.append((self.now, self.clock()))
                self.again = ""
            if begun := next((one for one in self.waiting if one == sentence and getattr(one, "given", True)), ""):
                while self.waiting.popleft() is not begun:
                    pass
                sentence = begun
            elif not sentence and self.box.empty():
                self.waiting = deque(one for one in self.waiting if isinstance(one, Line) and not one.given)    # these come one after the other
            self.now, self.at = sentence, self.clock()
        self.changed()

    def _spoken(self, line):
        """Gives the line to the voice of its language. Without one here that of the conversation says it: the language of a short sentence is only
        guessed. False when there is none at all."""
        for lang in (line.lang, ""):
            with suppress(Trouble):
                if voice := self.voice(lang):
                    voice.say(line)
                    return True
        return False

    def run(self):
        while (given := self.box.get()) is not None:
            turn, sentence = given
            try:
                if not sentence:
                    self.silence()
                elif isinstance(sentence, Line):
                    if self._is_next(turn, sentence) and not self._spoken(sentence):
                        with self.lock:                 # nobody can say this one here; the others have their own language
                            self.waiting = deque(one for one in self.waiting if one is not sentence)
                elif turn == self.turn:                 # or somebody spoke in the meantime
                    if not (voice := self.voice()):
                        raise Trouble("There is no voice.")
                    with self.lock:
                        self.handed = self.handed or turn == self.turn
                    voice.say(sentence)
            except Exception as problem:                # everything stands in the window all the same
                with self.lock:
                    self.waiting.clear()
                    self.now = ""
                if not isinstance(problem, Trouble):
                    self.flaw()


class Job:
    """One request, from the moment in which it was said. What is said while it runs goes to Claude at once (core/caller.py)."""

    def __init__(self, text, heard=False, at=0.0):
        self.text, self.cancelled = text, False
        self.heard, self.at = heard, at         # whether it came through the microphone, and when
        self.began = 0.0
        self.stirred, self.slow, self.ended = 0.0, False, 0.0       # its last sign of life, whether it was called slow, and when it had to end


class Beside(Owner):
    """The owner as a download sees them that was begun in the menu: asked and told beside whatever else is said and done in the call."""

    def __init__(self, call):
        self.call = call

    def tell(self, kind, text="", **data):
        if kind == "status":
            self.call._comes(clean(text))

    def ask(self, question, options=("yes", "no"), default="no", detail="", near=None):
        return self.call._own(question, options, default, PATIENCE, detail=detail)


class Fetching(Owner):
    """The owner as a recogniser that is being fetched sees them. The question ends when they stop it."""

    def __init__(self, call, stop):
        self.call, self.over = call, stop

    def tell(self, kind, text="", **data):
        self.call.tell(kind, text, **data)

    def allows(self, question, detail=""):
        return self.call._own(question, patience=PATIENCE, until=self.over.is_set, detail=detail) == "yes"


# The call -----------------------------------------------------------------------------------------------------------------------------------


class Halt(threading.Event):
    """The “stop” of a session. A worker that was `left` behind sees it for ever, so that it does nothing any more when it wakes up at last."""

    def __init__(self):
        super().__init__()
        self.behind = set()

    def leave(self, thread):
        self.behind.add(thread)

    def left(self):
        """Whether this is asked by a worker that was left behind."""
        return threading.current_thread() in self.behind

    def is_set(self):
        return super().is_set() or self.left()

    def wait(self, timeout=None):
        return self.left() or super().wait(timeout)


def loaded():
    """Loads every part of LAL Air before the first thread starts. Two threads that load parts which need each other can wait for each other."""
    import air
    other = "linux" if sys.platform == "win32" else "windows"
    for part in pkgutil.walk_packages(air.__path__, "air."):
        # The files in desktop/linux belong to the helper, a program of its own that finds them by their bare names.
        if other not in part.name and not part.name.startswith("air.desktop.linux.") and not part.name.endswith(("__main__", ".zim", ".build")):
            importlib.import_module(part.name)


class Call(Caller, Owner):
    """The owner, heard through the microphone and seen through the window of the call."""

    def __init__(self, store, stop, desk, make_ears=None, clock=time.monotonic):
        self.file = store.data() / "history.jsonl"
        self.store, self.stop, self.desk, self.clock = store, stop, desk, clock
        self.left = getattr(stop, "left", bool)     # whether this thread was left behind, because it hung
        self.log = store.diary = Diary(store.data("logs"))
        self.measured = 0.0                         # when it last looked how busy the computer is
        self.make_ears = make_ears or self._real_ears
        self.say = cli.usual(earlier(self.file), store["language"])
        self.tongue = self.say.lang                 # the language of the present answer
        self.agent, self.leaving, self.problem = None, threading.Event(), None
        self.again, self.away = store.data() / AGAIN_FILE, False        # LAL Air was started once more; its window is closed, but not all is over
        self.lock, self.asking, self.getting = threading.RLock(), threading.Lock(), threading.Lock()
        self.changing, self.wished = threading.Lock(), self.say.lang        # the language is being changed; the last one that was wished
        self.settled = False                        # they said which language they want, so it does not follow what they speak any more
        self.telling, self.jobs, self.hurry = queue.Queue(), queue.Queue(), queue.Queue()
        self.aloud = Aloud(self._voice, self._silence, self._changed, self._flaw, clock)
        self.habits, self.tones, self.ticked = ease.Habits(store.home), lambda name: None, 0.0      # only run() gives it the loudspeaker
        self.lacking = ""                           # why the model cannot be used, as long as only the window said so
        self.dumb, self.offered = set(), set()      # languages without a voice; files that may be opened
        # The call
        self.ears, self.listener, self.fetching = None, None, False
        self.live, self.muted, self.since, self.until = False, False, 0.0, 0.0
        self.coming, self.coming_at, self.giving_up = "", 0, threading.Event()      # how far something is that is being fetched, its line, and its end
        self.rest, self.trouble = ("loading", ""), ""               # what the window shows without a call, and what is wrong during one
        self.closing, self.why, self.last, self.warned = False, "", 0.0, False
        # What is being heard
        self.begins, self.words, self.held, self.alone = deque(), "", 0.0, 0.0
        self.half = None                            # (the beginning of a sentence; when it was heard; whether LAL Air was named)
        self.room = None                            # (what others say, as it seems; when the last of it was heard; when the first)
        self.passed, self.hinted = 0, False         # how often in a row the model had nothing to say or to do; whether the owner knows why it waits
        self.waits = False                          # the owner said “wait”, and nothing since: hands and voice rest
        self.parting = False                        # a goodbye is asked about
        self.unused = -1                            # the line that shows what was heard last and not used
        self.dozing = False                         # it hears, and does nothing until it is called by its name
        # The button of a headset, see headset.py
        self.headset, self.handy = None, False      # what listens for it; whether the microphone is open only from a press to the end of a sentence
        self.through, self.private = "", False      # the microphone in it, when that is used; whether only the owner hears what is played
        self.opening, self.introduced = False, None         # it was asked to open, and no sound has come yet; what the model knows of all this
        self.spoke, self.closes, self.still = False, False, 0.0     # something was said since the press; it was pressed again; since when it is still
        self.pressed_at = 0.0
        # What is being done
        self.threads = {}                           # job -> the thread that does it now
        self.due, self.job, self.stops = [], None, 0    # the requests that are not finished yet, the one that runs, and how often all was stopped
        self.asked, self.asks, self.replied = None, 0, 0.0      # the open question, how many there were, and when the last one was answered
        self.numbers, self.fresh = 0, None          # lines of the window; what is being written in one of them
        self.status, self.doing = "", ""
        self.task = None                            # the Work that the window shows: what runs, and for a moment how it ended
        # What the window shows already
        self.shown, self.loud, self.level_shown, self.muted_shown, self.losses, self.looked = None, 0.0, 0.0, False, [], 0.0
        self.touched = 0.0                          # when the owner was heard speaking or writing
        self.silent = False                         # whether the window knows that nobody reads the answers aloud
        # Of a model that hears for itself (core/caller.py): what it is writing now, by line; the numbers of its last two blocks; the language of its
        # last sentence; whether its owner wanted silence until they speak again
        self.blocks, self.recent, self.voiced, self.hushed = {}, [], self.tongue, False
        self.stopped = 0.0                          # when everything was stopped last, which can be before the “stop” itself was heard to its end
        self.opening, self.searching, self.listed = threading.Lock(), None, {}      # the menu: held until it opens, who looks for models, and those
        self.samples, self.voicing = 0, threading.Lock()        # how often the voice was changed in the menu; held while more voices are fetched
        self.approvals = Approvals(store.outbox(make=False) / APPROVALS, self._card, self._card_says, self._card_known, self._card_page, clock)
        self.carded, self.hears = 0, False          # the last card that was shown as a line; whether an answer to one can be spoken

    @property
    def pending(self):
        """How many requests are not finished yet."""
        return len(self.due)

    def _real_ears(self, lang, stop):
        from .voice import Ears
        ears = Ears(self.store.data("voice"), lang, stop)
        ears.log, ears.opened = self._noted, self._opened
        ears.through(self.through, self.private)
        ears.complete = lambda text: bool(WHOLE.fullmatch(EDGES.sub("", words_of(text))))
        return ears

    def _noted(self, what, text=""):
        """What is said in the room before somebody calls it by its name is nobody's business, and stands nowhere."""
        if not self.dozing or what not in ("heard", "thrown away"):
            self.log(what, text)

    def open(self):
        """The window alone. Everything else is made ready behind it. A window that is open already comes to the front."""
        self.desk.start(self.owner_did)
        self.desk.call_dress(self.habits.look)
        self.desk.call(partial(self._safely, self.happened), self.say.lang)
        self.away, self.shown = False, None
        self._safely(self.approvals.show)

    def run(self, agent, waits=False):
        """Until the window is closed. Returns the exit code. `waits`: it was opened after logging in, as its owner wanted it, and hears its name."""
        self.agent = agent
        self._safely(loaded)
        boxes = {self.show: self.telling, self.work: self.jobs, self.aloud.run: self.aloud.box, self.hasten: self.hurry}
        try:
            for job in boxes:
                self._thread(job)
            self._apart(self._from_the_start if waits else self.prepare)
            self._apart(self._cards)
            if self.store["headset"]:
                from .headset import Headset
                self.headset = Headset(self.store, self.store["headset"], partial(self._safely, self.pressed), self._note)
            while not self.leaving.wait(TICK):
                self._safely(self.tick)
        except KeyboardInterrupt:
            pass
        finally:
            self.live = False
            self.leaving.set()
            self.giving_up.set()
            self._safely(self.approvals.tick, True)
            if self.ears:
                self.ears.stop.set()
            self._halt()
            if self.headset:
                self.headset.close()
            for job, thread in self.threads.items():
                boxes[job].put(None)
                thread.join(3)
            agent.close()
            if self.ears:
                self.ears.close()
            self.desk.close()
        if self.problem:
            raise self.problem
        return 0

    def _thread(self, job):
        self.threads[job] = thread = threading.Thread(target=job, daemon=True)
        thread.start()

    def _watch(self, now):
        """Nobody has to close the window because something hangs. A thread that is gone begins again. Work that shows no sign of life is told, then
        given up, and when it does not even end after a stop, it is left behind and a fresh worker goes on."""
        for job, thread in list(self.threads.items()):
            if not thread.is_alive():
                self.log("thread", f"{job.__name__} was gone, and begins again")
                if job == self.work:
                    self._tell(self.say("call broke"))
                self._thread(job)
        with self.lock:
            job, agent = self.job, self.agent
            if not job:
                return
            if job.cancelled:
                job.ended = job.ended or now
                if now - job.ended > LETS_GO and isinstance(self.stop, Halt):
                    self.log("left behind", f"“{job.text}”")
                    self.stop.leave(self.threads[self.work])
                    self.hurry.put(self.agent.conversation.abandon)
                    self._done(job)
                    self._thread(self.work)
                return
            if self.asked or self.waits or self.held or self.fetching or agent.running:
                job.stirred = now                           # the owner takes their time, or a step does, and each step has a limit of its own
            still = now - job.stirred
            if still > HANGS:
                self.log("dropped", f"it hangs: “{job.text}”")
                self.aloud.hush()
                job.cancelled = True
                self._stop_work()
            elif still <= SLOW or job.slow:
                return
            job.slow = True
        self._tell(self.say("call hung", what=quoted(job.text, 80)[1:-1]) if job.cancelled else self.say("call slow"))

    def _flaw(self):
        self.store.write_down("flaw", trace=traceback.format_exc())

    def _safely(self, job, *given):
        """A flaw of ours is written down. It ends neither the call nor the thread that everything else waits for."""
        try:
            job(*given)
        except (Trouble, Stopped, BrainError):
            pass
        except Exception:
            self._flaw()

    def _history(self):
        """What was said and done, for the owner to read. The file with everything technical in it is opened when there is no other."""
        record = getattr(getattr(self.agent, "conversation", None), "record", None)
        path = record.readable(*(("Vos", "sí") if self.say.lang == "es" else ("You", "yes"))) if hasattr(record, "readable") else None
        if path or self.log.path:
            self.desk.open_place(str(path or self.log.path))

    def _apart(self, job, *given):
        """In a thread of its own, because it may take a while."""
        def run():
            try:
                job(*given)
            except Stopped:
                pass
            except (Trouble, BrainError) as problem:
                self._note(cli.told(problem))
            except Exception as error:
                self._note(cli.flaw(self.store, self.say, error))
        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        return thread

    # Getting ready -----------------------------------------------------------------------------------------------------

    def _from_the_start(self):
        """After logging in: the call begins by itself, as a small bar that shows an open microphone, and nothing is said."""
        if self._hearing():
            self._listen_now(dozes=True)
            self.telling.put(())                            # the call first, and then its form
            self._window("small")
        self.prepare()

    def prepare(self):
        """Once more after a flaw of ours, and then the window says it: nobody waits for something that has ended."""
        for last in (False, True):
            try:
                return self._prepare()
            except (Trouble, Stopped, BrainError):
                raise
            except Exception as error:
                self._flaw()
                if last:
                    self.rest = ("trouble", cli.flaw(self.store, self.say, error))
                    self._changed()

    def _prepare(self):
        """Hearing, voice, screen and model, while the owner still looks at the window. A call can begin as soon as it can hear."""
        self.jobs.put("screen")
        self.agent.brain.say = self.say                     # what it tells before the first request
        if not self.agent.brain.online:
            self._apart(self._load)                         # it takes longest, and the first question here can stay open for long
        if self._hearing() and not self.live:
            self.rest = ("ready", "")
        self._changed()
        self._speaking()
        self.agent.conversation.warm()

    def _load(self):
        """A model of the owner's own comes into the memory. When that does not work the talk says why, once."""
        with suppress(BrainError, Stopped):
            self.agent.brain.warm()

    def _hearing(self):
        """Whether the recogniser is there. What is missing is fetched, after asking with its size."""
        with self.getting:
            if self.ears and self.ears.stop.is_set():       # they were used before
                if self.listener:
                    self.listener.join(5)
                if self.ears.lang == self.say.lang and not (self.listener and self.listener.is_alive()):
                    self.ears.stop = threading.Event()      # the recogniser is still in the memory
                else:
                    before, self.ears = self.ears, self.make_ears(self.say.lang, threading.Event())
                    before.close()
            self.ears = self.ears or self.make_ears(self.say.lang, threading.Event())
            state = "trouble"
            try:
                self.fetching = bool(self.ears.missing())
                if not self.fetching or self.ears.fetch(Fetching(self, self.ears.stop)):
                    return True
                state, problem = "ready", self.say("call deaf")     # the owner did not want it now, and nothing is wrong
            except Stopped:
                state, problem = "ready", self.say("call deaf")
            except Trouble as trouble:
                problem = cli.told(trouble)
            except Exception as error:                      # a disk that is full, a file that another program holds
                problem = cli.flaw(self.store, self.say, error)
            finally:
                self.fetching = False
            self.rest = (state, problem)
            self._changed()
            return False

    def _speaking(self):
        """Whether it can speak in this language. Without a voice the call goes on, and the answers stand in the window."""
        lang = self.say.lang
        try:
            mouth = self.agent.mouth(lang)
            self._as_wished(mouth, lang)
            problem = mouth.ready()
        except Trouble as trouble:
            problem = cli.told(trouble)
        if problem:
            self.dumb.add(lang)
            self._note(problem)
        else:
            self._look_for_voices(lang, [])                 # it takes a second or two, and the menu is opened later

    def _comes(self, text):
        """How far something is that is fetched or changed: before a call beside the button, and in one in a line of the conversation that changes."""
        with self.lock:
            if text == self.coming:
                return
            self.coming, self.coming_at = text, self.coming_at or self._number()
        self.telling.put(("call_line", self.coming_at, "air", text, "note"))
        self._changed()

    # The call ----------------------------------------------------------------------------------------------------------

    def _begin(self, writes=False):
        """The button was pressed. The microphone opens now, and not earlier. `writes`: the owner writes instead, for which neither a microphone nor a
        recogniser is needed."""
        try:
            if writes:
                self._listen_now(writes=True)
            elif not self.live and self._hearing():
                self._listen_now()
        finally:
            self.telling.put(("again",))                    # the button waits for a state, also when it is the same as before

    def _listen_now(self, writes=False, dozes=False):
        ears = self.ears
        if not writes and (problem := ears.ready()):
            self.rest = ("trouble", problem)
            return
        with self.lock:
            if self.live or self.leaving.is_set():
                return
            now = self.clock()
            self.live, self.muted, self.closing, self.trouble, self.why, self.warned = True, writes, False, "", "", False
            self.since, self.last, self.dozing, self.silent, self.half, self.room = now, now, dozes, False, None, None
            self.begins.clear()
            self.words, self.passed, self.hinted = "", 0, False
            self.numbers, self.unused = self.numbers if self.job else 0, -1     # the window begins with an empty conversation
            coming, self.coming, self.coming_at = self.coming, "", 0
            self.task = self.task if self.job else None
        if not writes:
            ears.mute(False)
            self.listener = self._apart(self.listen, ears, ears.stop)
        self._able()
        if coming:
            self._comes(coming)

    def listen(self, ears, stop):
        """Hears until the call ends. A recogniser that crashed or a microphone that was pulled out gets some more chances. The ears get another
        `stop` for the next call."""
        tries = 0
        while not stop.is_set():
            began, heard = self.clock(), [0]

            def level(loud):
                heard[0] += 1
                self.loud = loud
                if heard[0] == 5 and self.trouble:          # it works again
                    self.trouble = ""
                    self._changed()

            def said(text):
                try:
                    self.said(text)
                except Exception as error:                  # a flaw of ours is no reason to close the microphone
                    self._note(cli.flaw(self.store, self.say, error))
            try:
                ears.follow(said, self.part, self.began, level, trouble=self._deaf)
                continue
            except Trouble as problem:
                why = cli.told(problem)
            except Exception as error:
                why = cli.flaw(self.store, self.say, error)
            if stop.is_set():
                return
            tries = 0 if self.clock() - began > 30 else tries
            if tries == len(PAUSES):
                return self.hang_up(why, "trouble")
            self.trouble, self.words = why, ""
            self.begins.clear()
            self._talk_on()
            self._changed()
            stop.wait(PAUSES[tries])
            tries += 1

    def _deaf(self, why):
        """Nothing comes from the microphone, so the window must not say that it listens. "" when it hears again. The call goes on meanwhile."""
        self.trouble = why
        self._changed()
        if why:
            self._say(briefly(why, self.say))               # the owner may look at another program

    def hang_up(self, why="", state="ended"):
        """The microphone and the voice end at once. Work that runs may be finished; the owner decides."""
        with self.lock:
            if not self.live:
                return
            waits = self.waits
            self.live, self.closing, self.why, self.words, self.until = False, state, why, "", self.clock()
            self.half, self.room, self.dozing, self.handy, self.introduced = None, None, False, False, None
            if self.ears:
                self.ears.stop.set()
            self.aloud.hush()
            if self.asked:
                self._reply(self.asked, self.asked.default)         # the microphone is closed, and nobody listens to the question any more
        self._goes_on()
        self._changed()
        if conversation := getattr(self.agent, "conversation", None):
            conversation.tidy()                             # what it drew over the screen belonged to the talk
        if waits:
            self._halt()                                    # the owner said “wait”, so it is not finished behind their back
        elif self.pending:
            self._apart(self._finish)

    def _finish(self):
        finish, drop = self.say("call finish it"), self.say("call drop it")
        if self._own(self.say("call finish"), (finish, drop), finish, until=lambda: not self.pending or self.live) == drop:
            self._halt()

    def _ended(self):
        with self.lock:
            state, self.closing = self.closing, False
            self.rest = (state, self.why, max(1, int(self.until - self.since)))
        self.store.write_down("call", seconds=self.rest[2])
        self._changed()

    def _mute(self, on):
        self.muted, self.dozing = on, False
        self.last = self.clock()
        if on or self.listener and self.listener.is_alive():
            if self.ears:
                self.ears.mute(on)
        else:
            self._apart(self._hear_after_all)
        if on:
            self.words = ""
            self.begins.clear()
            self._talk_on()
        self._changed()

    def _hear_after_all(self):
        """Opens the microphone in a call that began without it."""
        rest = self.rest
        problem = "" if self._hearing() else self.rest[1]
        problem = problem or self.ears.ready()
        self.rest = rest
        with self.lock:
            if not self.live or self.muted or self.listener and self.listener.is_alive():
                return
            if not problem:
                self.ears.mute(False)
                self.listener = self._apart(self.listen, self.ears, self.ears.stop)
                return
            self.muted = True
        self._note(problem)
        self._say(briefly(problem, self.say))
        self.telling.put(("again",))

    # The button of a headset -------------------------------------------------------------------------------------------

    def pressed(self, microphone=""):
        """It opens the microphone for what the owner wants to say now, and begins a call when there is none. It closes by itself when they are still,
        because nobody else in the room is meant, and at once when the button is pressed again. `microphone`: the one in the headset. It is used only
        when they have asked for it (Habits, “away”), because everything in a headset sounds like a telephone as long as its microphone is open."""
        now, open_now = self.clock(), self.live and not self.muted and not self.dozing
        self.log("headset", "pressed again" if open_now else "pressed")
        self.last, self.warned = now, False
        if open_now:
            self.handy = self.closes = True
            self.still = now
            return self.ears.finish()
        self.aloud.hush()
        if self.live and not self.muted:                    # it waits for its name, perhaps with another microphone
            self._mute(True)
            self.leaving.wait(4 * TICK)
        self.handy, self.opening, self.spoke, self.closes, self.still, self.passed = True, True, False, False, now, 0
        self.through, self.private, self.pressed_at = microphone if self.habits["away"] == "yes" else "", bool(microphone), now
        if self.ears:
            self.ears.through(self.through, self.private)
        if self.through and self.headset:
            self.headset.rest(True)
        if self.introduced != (told := AWAY if self.through else NEARBY):
            self.introduced = told
            self.agent.conversation.know(told)
        if self.live:
            self._mute(False)
        else:
            self._apart(self._begin)

    def _pressed_for(self, asked):
        """Whether the button was pressed for this question."""
        return self.handy and asked.since is not None and self.pressed_at > asked.since

    def _answers(self, asked):
        """Whether the next words can only be the owner's answer: no microphone hears a voice in headphones."""
        return self.private and self._pressed_for(asked)

    def _opened(self):
        """The first sound came from the microphone. Who has pressed the button hears that they can speak now."""
        if self.handy and self.opening:
            self.opening, self.still = False, self.clock()
            self.log("headset", f"hears, {self.still - self.pressed_at:.1f} s after the press")
            self.tones("listens")

    def _by_button(self, now):
        """Closes the microphone that a button has opened."""
        if not self.handy or not self.live or self.muted or self.dozing:
            return
        with self.lock:
            if (self.begins or self.words or self.half or self.held) and now - self.last < 25:
                self.still = now
                return
            patience = CLOSES if self.spoke or self.closes else SLEEPY if self.opening else NOBODY
        if now - self.still > patience:
            self.opening = self.closes = False
            self._mute(True)
            self._goes_on()
            self.tones("rests" if self.spoke else "failed")

    def _goes_on(self):
        """What played before the owner talked through the headset."""
        if self.through and self.headset:
            self.headset.rest(False)

    def _by_hand(self):
        """The microphone is opened in the window: the usual one, and it stays open."""
        self._goes_on()
        self.handy, self.through, self.private = False, "", False
        if self.ears:
            self.ears.through("")

    # Waiting for its name ----------------------------------------------------------------------------------------------

    def _doze(self, told=True):
        """From now on it hears its name and nothing else. The window goes on showing an open microphone, and says how to call it."""
        self.aloud.hush()
        with self.lock:
            self.dozing, self.half, self.room, self.words = True, None, None, ""
            self.begins.clear()
        if told:
            self._tell(self.say("call dozing"))
        self._changed()

    def _wake(self, text, name):
        """What is left of a sentence that began with its name."""
        self.dozing = False
        self.log("called", f"“{text}”")
        if words_of(text[name.end():]):
            return text[name.end():]
        self._tell(self.say("call awake"))
        self._changed()
        return ""

    def _leave(self):
        """The owner has said that the call is over. Who has it there from the start can only call it back when it goes on hearing its name."""
        self._doze() if self.habits["opens"] == "yes" else self.hang_up()

    def _by_itself(self, on):
        """Whether it opens after logging in. It never listens before the owner has agreed to that here."""
        from . import shortcut
        if on and self._own(self.say("call opens ask"), patience=LONG) != "yes":
            return self._tell(self.say("call opens not"))
        folder = None if self.store.own else self.store.data("login")       # that of a test is none of the system
        shortcut.at_login(on, folder, self.say.lang)
        self.habits.set("opens", "yes" if on else "no")
        self._tell(self.say("call opens" if on else "call opens no more"))

    def _shut(self):
        """The microphone. Nobody can open it with their voice, so who has only that is asked first."""
        if self.habits["opens"] == "yes" and self._own(self.say("call shut ask")) != "yes":
            return self._doze()
        self.aloud.hush()
        self._mute(True)
        self._tell(self.say("call muted"))

    def _speak(self, lang):
        """The owner wants to speak this language, now and in the next calls. Returns at once."""
        self.wished, self.settled = lang, True
        self._apart(self._change_language, lang)

    def _follow(self, text):
        """The window speaks the language that its owner speaks, until they say which one they want. A few words may be a name or misheard."""
        lang = language(text, "hello")
        if self.settled or self._calm():                    # what others say is no reason to change it
            return
        if lang not in (self.say.lang, self.wished) and lang == language(text, "hola") and len(words_of(text).split()) > 2:
            self.wished = lang
            self._apart(self._change_language, lang, False)

    def _change_language(self, lang, wanted=True):
        """The language of its answers and of the window. It hears every language all the time, so the listening goes on as it was."""
        with self.changing:
            if self.wished != lang or self.leaving.is_set():
                return                                      # they have chosen again since
            if lang == self.say.lang:
                self.telling.put(("call_language", lang))
            else:
                if wanted:
                    self.aloud.hush()
                    self.tongue = lang
                self.say = Speech(lang=lang)
                if self.ears:
                    self.ears.speak(lang)
                if wanted or self.store["language"]:        # who never chose one is asked in the language they wrote in last
                    with suppress(Trouble, OSError):
                        self.store.set("language", lang)
                self.telling.put(("call_language", lang))
                self._changed()
                self._speaking()
            if self.live and wanted:
                self._note(self.say("call language"))

    def _models(self):
        """Shows what the owner can choose from: the voice, and the model. Nobody waits for another computer that is off: its models stand there the next
        time."""
        from .models import spoken, waiting
        if not self.opening.acquire(blocking=False):
            return                                          # the button was pressed twice
        try:
            lang, voices, known, models = self.say.lang, [], self.listed, []
            other, others = "en" if lang == "es" else "es", []
            if self.agent:
                looking, asking = self._look_for_voices(lang, voices), self._look_for_models(lang, known)
                abroad = self._look_for_voices(other, others)
                began = time.monotonic()
                asking.join(GLANCE if lang in known else ASKS)
                for one in (looking, abroad):
                    one.join(max(0.0, began + ASKS - time.monotonic()))         # nor for a voice that hangs
                models = known.get(lang) or waiting(self.agent.brain, self.say)
            coming = self.coming if self.voicing.locked() else ""
            self.desk.call_voices(other, spoken(self.habits, other, list(others), 0, Speech(lang=other)))
            self.telling.put(("call_models", [*spoken(self.habits, lang, list(voices), self._more_voices(), self.say, coming), *models]))
        finally:
            self.opening.release()

    def _look_for_models(self, lang, known):
        """Puts the entries for this language into `known`, in a thread of its own. One that still waits for a computer is not joined by a second."""
        from .models import offered
        if self.searching and self.searching[0].is_alive() and self.searching[1] == lang and self.searching[2] is known:
            return self.searching[0]

        def look():
            known[lang] = offered(self.store, self.agent.brain, self.say)
        thread = threading.Thread(target=self._safely, args=(look,), daemon=True)
        self.searching = thread, lang, known
        thread.start()
        return thread

    def _look_for_voices(self, lang, found):
        """Adds those that can be chosen to `found`, in a thread of its own. The voice knows them after the first time."""
        def look():
            if callable(known := getattr(self.agent.mouth(lang), "voices", None)):
                found.extend(known())
        thread = threading.Thread(target=self._safely, args=(look,), daemon=True)
        thread.start()
        return thread

    def _more_voices(self):
        """Megabytes of the better voices, 0 when there is nothing to fetch: they are here, on their way, or not for this computer."""
        from .voice.better import Voices
        better = Voices(self.store.data("voice"))
        if self.voicing.locked() or not better.fits or better.there:
            return 0
        return round(sum(piece.size for piece in better.missing()) / 1e6)

    def _choose_model(self, wanted):
        """Another model from now on, also in the next calls. The one before stays when the new one does not start. The other entries of the menu come
        here, too."""
        from .claude import NAMES, Claude
        from .models import AIRY, AUTO, FAR, LOUD, NEAR, ONLINE, PACE, QUICK, SPEAKS, VOICE, VOICES
        if wanted.partition(" ")[0] in (SPEAKS, LOUD, PACE, AIRY, VOICE, VOICES):
            return self._choose_voice(*wanted.partition(" ")[::2])
        self.listed = {}                                    # another one gets the mark
        if wanted in (AUTO, QUICK):
            self.store.set(wanted, "no" if self.store[wanted] == "yes" else "yes")
            told = self.say(f"{wanted} {self.store[wanted]}")
            if self.rest[0] == "ready":
                self.rest = ("ready", told)
            self._note(told)
            self._changed()
            return
        brain, name = self.agent.brain, wanted.removeprefix(FAR).removeprefix(NEAR).removeprefix(ONLINE)
        away, before = wanted.startswith(FAR), brain.online
        online = Claude(name) if wanted.startswith(ONLINE) and name in NAMES else None
        if not name or away and not getattr(brain, "tunnel", None) or wanted.startswith(ONLINE) and not online:
            return
        called, old, was = online.called if online else name, before.called if before else brain.settings.mind, brain.chosen()
        self._comes(self.say("models wait", name=called))
        try:
            if online:
                if problem := online.problem():
                    raise BrainError(self.say(problem))
                if not before:
                    brain.rest()                            # the memory of the local model is free for the owner's programs then
            brain.take(name if away else "", "" if away or online else name)
            brain.online = online
            brain.warm()
            if away and not brain.away:
                raise OSError("It was started there, and does not answer.")
            if problem := self.agent.conversation.prepare():
                raise BrainError(problem)
            if not online:
                self.store.set("far_mind" if away else "mind", name)
            if self.store["far_port"]:
                self.store.set("far_on", "yes" if away else "no")
            self.store.set("online_mind", online.name if online else "")
            told = self.say("models ready online" if online else "models ready", name=called)
        except (OSError, BrainError, Stopped) as problem:
            self.log("model", f"{name}: {problem or 'stopped'}")
            brain.online = before
            brain.back(was)
            told = self.say("models failed why", why=problem, old=old) if isinstance(problem, BrainError) else \
                self.say("models failed", name=called, old=old)
        self.listed = {}
        self._comes(told)
        self.coming, self.coming_at = "", 0
        if self.rest[0] == "ready":
            self.rest = ("ready", told)
        self._changed()

    # The voice, as its owner sets it -----------------------------------------------------------------------------------

    def _wears(self, told):
        self.habits.wear(told)
        self.desk.call_dress(self.habits.look)              # or a window that has to be opened anew would come in the old look

    def _choose_voice(self, what, value, lang=""):
        """An entry of the menu about the voice. It counts at once and in the next calls, and is heard."""
        from .models import AIRY, LOUD, PACE, SPEAKS, VOICES
        if what == SPEAKS:
            return self._reads_aloud(self.habits["voice"] != "yes")
        if what == VOICES:
            return self._fetch_voices() if value != "stop" else self.giving_up.set() if self.voicing.locked() else None
        lang = lang if f"voice {lang}" in ease.NAMES else self.say.lang
        if key := {LOUD: "loud", PACE: "speed", AIRY: "airy"}.get(what):
            if not re.fullmatch(r"-?\d{1,3}", value):
                return
            self.habits.set(key, max(ease.MOST[key][0], min(ease.MOST[key][1], int(value))))
        else:
            self.habits.set(f"voice {lang}", value)
        if self.agent:                                      # what is being read changes with its next sentence
            for one in dict.fromkeys((lang, self.say.lang, self.tongue)):
                self._as_wished(self.agent.mouth(one), one)
        self._sample(lang=lang)

    def _reads_aloud(self, on):
        """Whether it speaks at all. Without a voice everything stands in the window, and a screen reader is told to read it."""
        told = self.say("call voice on" if on else "call voice off")
        self.habits.set("voice", "yes" if on else "no")     # first, or a sentence that comes just now would still be read
        if not on:
            self.aloud.hush()
        self._note(told)
        if self.rest[0] == "ready":
            self.rest = ("ready", told)
        if on and self.live:
            self._say(told)
        elif on:
            self._sample(told)
        self._tone("heard")
        self._changed()

    def _sample(self, text="", lang=""):
        """One sentence that shows how the voice sounds now, also without a call. After quick changes there is one at the end, and none while its
        owner speaks or something else is being said."""
        lang = lang or self.say.lang
        text = Line(text or Speech(lang=lang)("call voice sample"), lang)
        with self.lock:
            self.samples += 1
            number = self.samples
        if self.aloud.unsaid() in ([Speech(lang=one)("call voice sample")] for one in ("en", "es")):
            self.aloud.hush()                               # the one before is old already
        if not self.leaving.wait(SETTLES) and number == self.samples and self.agent and self.habits["voice"] == "yes" and self._still():
            last = self.aloud.last
            self.aloud.say(text)
            self.aloud.last = last                          # “say that again” is about an answer

    def _still(self):
        """Whether nobody says anything now, neither its owner nor the voice."""
        return not (self.words or self.half or self.aloud.busy or self.aloud.paused)

    def _fetch_voices(self):
        """The better voices, after asking with their size. They count at once. A no and a failure leave everything as it was."""
        from .voice import better
        if not self.voicing.acquire(blocking=False):
            return                                          # they are asked for already
        try:
            if self.rest[0] == "ready":
                self.rest = ("ready", "")                   # how far it is stands there
            self.giving_up.clear()
            here = False
            try:
                here = better.fetch(Beside(self), self.store.data("voice"), self.say.lang, self.giving_up)
                told = self.say("call voices here" if here else "call voices stay")
            except Stopped:
                told = self.say("call voices stay")
            except (Trouble, OSError) as problem:
                self.log("voice", f"{problem}")
                told = self.say("call voices failed", why=problem)
            if here:                                        # who fetched them wants to hear them, whatever was chosen before
                for lang in ("en", "es"):
                    self.habits.set(f"voice {lang}", "")
            if here and self.agent and not self.leaving.is_set():
                self._new_voices()
        finally:
            self.voicing.release()
        self._comes(told)
        self.coming, self.coming_at = "", 0
        if self.rest[0] == "ready":
            self.rest = ("ready", told)
        self._changed()
        if here:
            self._sample()

    def _new_voices(self):
        """What is being said is said to its end by the voice before."""
        end = self.clock() + LONGEST_LINE
        while not self._still() and self.clock() < end and not self.leaving.wait(TICK):
            pass
        self.agent.new_voices()
        self.dumb.clear()
        self._speaking()

    def _as_wished(self, mouth, lang):
        """How fast and how loud it speaks, and with which voice. What a voice cannot change stays as it is."""
        for name, value in (("pace", self.habits["speed"]), ("loud", self.habits["loud"]), ("airy", self.habits["airy"]),
                            ("choose", self.habits[f"voice {lang}"])):
            if callable(change := getattr(mouth, name, None)):
                change(value)

    # What the owner does in the window ---------------------------------------------------------------------------------

    def happened(self, what, text="", number=0):
        """From a thread of the helper. Nothing may wait in here."""
        self.last, self.warned = self.clock(), False
        if what == "typing":                                # nobody is hurried while they write
            self.touched = self.last
            return
        self.log("button", f"{what} {text}")
        if what == "log":
            self._apart(self._history)
        elif what == "card":
            self.approvals.did(text, number)
        elif what == "models":
            self._apart(self._models)
        elif what == "taste":                               # another look, which the window has put on already
            self._apart(self._wears, text)
        elif what == "voice":                               # one for the language that is not spoken now
            lang, _, voice = text.partition(" ")
            self._apart(self._choose_voice, "voice", voice, lang)
        elif what == "model":
            self._apart(self._choose_model, text)
        elif what == "begin":
            self._by_hand()
            self._apart(self._begin)
        elif what == "write":
            self._apart(self._begin, True)
        elif what == "end":
            self.hang_up()
        elif what in ("mute", "unmute") and self.live:
            if what == "unmute":
                self._by_hand()
            self._mute(what == "mute")
        elif what == "stop":
            self._halt()
            if self.ears and not self.live:
                self.ears.stop.set()                        # what is being fetched
        elif what == "written":
            self.written(text)
        elif what == "meant":                               # it was heard and not used, and the owner says that it was a request
            self.unused = -1
            self.written(text)
        elif what == "answered":
            asked = self.asked
            if asked and asked.number == number:
                self._reply(asked, text or asked.default)
        elif what == "elsewhere":                           # the button is not in sight any more, and the question stands in the window
            asked = self.asked
            if asked and asked.number == number:
                asked.beside = 0.0
        elif what == "open":
            self._apart(self._open, text)
        elif what == "closed":
            quick = self.agent and self.agent.parts.get("quick")
            if not quick or not quick.timers:
                self.leaving.set()
            else:                                           # it said that it would remind the owner, so it stays, without a window and without ears
                self.away = True
                self._safely(self.approvals.show)
                self._halt()
                self.hang_up()

    # The cards that wait for a yes, see approvals.py -------------------------------------------------------------------

    def _cards(self):
        """Looks for them as long as LAL Air is open. What has come is said when somebody listens and nobody speaks."""
        while not self.leaving.is_set():
            if not self.away:
                self._safely(self.approvals.look)
            hears = self.live and not self.muted and not self.dozing
            if hears != self.hears:
                self.hears = hears
                self._safely(self.approvals.show)           # the window says whether one can answer aloud
            if self.live and not self.dozing and not self.asked and self._still():
                self._safely(self.approvals.tell)
            self.leaving.wait(CARDS)

    def _card(self, state):
        """In a window of its own, or where there is none as a line of the conversation that opens it."""
        state = None if self.away else state
        number, before = state["number"] if state else 0, self.carded
        self.carded = number
        if self.desk.cards:
            if state or before:
                self.telling.put(("call_cards", state and {**state, "hears": self.hears}))
        elif number not in (0, before):
            if path := state["page"] or state["after"] or state["before"]:
                self.offered.add(path)
                self._apart(self._line, "air", path, "file")

    def _card_says(self, sentence, **parts):
        self._tell(self.say(sentence, **parts))

    def _card_known(self, fact):
        if conversation := getattr(self.agent, "conversation", None):
            conversation.know(fact)

    def _card_page(self, path):
        self.offered.add(path)
        self._apart(self._open, path)

    def owner_did(self, what):
        """As Agent.owner_did. Nothing may wait in here."""
        if what == "escape twice":
            self._halt()
        elif self.agent:
            if what == "escape":
                self._apart(self.agent.owner_did, what)     # it waits a second for another Esc, and the buttons of the window must not
            else:
                self.agent.owner_did(what)

    def written(self, text):
        """A request that was typed, or an answer. Nobody else types in this window, so every word counts."""
        if text := text.strip():
            self._written(text)

    def _open(self, path):
        """A file that an answer named. A program or a script is not run; its folder is opened."""
        if path not in self.offered:
            return
        file = Path(path)
        if not self.pending:
            self.stop.clear()
            self.desk.go()
        self.desk.open_place(path if file.is_dir() or file.suffix.lower() in SHOWN else str(file.parent))

    # What is heard -----------------------------------------------------------------------------------------------------

    def began(self):
        """Somebody begins to speak."""
        now = self.clock()
        if not self.dozing:
            self.last, self.warned = now, False
        while self.begins and now - self.begins[0][0] > 200:        # one that never ended; no utterance is so long
            self.begins.popleft()
        self.begins.append((now, self.aloud.busy))
        self.aloud.pause()

    def part(self, text):
        """The words so far. A “stop” does not wait for the end of the sentence."""
        if self.dozing and text:
            return                                          # what is said in the room is not shown, and no voice stops for it
        text = self.words = ease.fluent(text)
        self.last = self.clock()
        self.touched = self.last if text else self.touched
        if not text:                                        # it was nothing
            if self.begins:
                self.begins.popleft()
            self._let_go()
            self._talk_on()
        elif self.pending:
            kind, asked = kind_of(text, self.say.lang), self.asked
            if kind == "stop" and asked and asked.since is not None and asked.chooses(words_of(text)):
                kind = "no"                                 # “leave it” is about the question, and not about the work
            if words_of(text) in ("para", "alto") and "á" not in text or kind in ("wait", "no"):
                self._hold()                                # “para mañana”, “no, the other one”: the rest decides, and the hands rest meanwhile
                self.alone = self.clock() if kind == "stop" else 0.0
            else:
                self.alone = 0.0
                if kind == "stop":
                    self._halt()
        self._changed()

    def said(self, text):
        """A finished sentence."""
        raw = getattr(text, "raw", text)                    # without anybody's guesses
        text, now = ease.fluent(text), self.clock()
        with self.lock:                                     # or the clock takes the first half for the whole
            since, over = self.begins.popleft() if self.begins else (now, False)
            half, self.half = self.half, None
            self.spoke = True
        self.words, self.alone = "", 0.0
        name = NAME.match(text)
        if self.dozing and self.live:
            if not (name and CALLED.fullmatch(name[0])):
                return self.aloud.go_on()                   # said in the room; nothing of it is kept
            text, name = self._wake(text, name), None
            if not text:
                return
        self.last = now
        self._changed()
        if self.live and not self.muted:
            self._heard(raw, text, half, since, over)

    def _seen_it(self, said):
        """Takes a reminder off the screen when its owner says so, or “thanks”. True when these words were for nothing else."""
        guide = getattr(self.agent, "guide", None)
        found = guide and "reminder" in guide.shown and (SEEN.fullmatch(said) or SEEN.fullmatch(EDGES.sub("", said)))
        if not found:
            return False
        self.log("reminder", f"taken away: “{said}”")
        self.agent.wipe("reminder")
        return bool(found["card"])

    def _own_wish(self, said, text=""):
        """True when it was a wish about the call itself that needs no model: how it speaks, how long it waits, what can be said. These count at once,
        also while it speaks or works. `text`: it was heard, and is not in the window yet."""
        wish, asked, now = ease.wish(EDGES.sub("", said) or said), self.asked, self.clock()
        if asked and asked.options and asked.heard(said):
            return False
        voice = self.aloud.busy or self.aloud.paused or now - self.aloud.at < RECENT
        steered = self.agent and self.agent.running and not self.aloud.busy and not self.aloud.kept
        if wish.startswith("headset") and not self.headset:
            return False
        if not wish or wish in ("slower", "faster") and (not voice or steered) or wish == "softer" and not voice:
            return False                                    # “slower” is about the drawing, “quieter” about the music
        if wish == "again":
            asked.read, asked.told = False, 0
            self.aloud.hush()
            self.aloud.repeat()
            return True
        if text:
            self._line("you", text)
        if wish in ("help", "doze"):
            self.aloud.hush()
        if wish in ("speak slower", "slower", "speak faster", "faster"):
            self._faster(-1 if wish.endswith("slower") else 1)
        elif wish in ("speak louder", "speak softer") and self._louder(LOUDER if wish == "speak louder" else -LOUDER):
            pass
        elif wish in ("speak louder", "louder", "speak softer", "softer"):
            much = f"+{LOUDER // 2}" if wish.endswith("louder") else f"-{LOUDER // 2}"
            told = self.agent.part("quick").wished("volume", much, self.say) if self.agent else None
            self._tell(flat(told.text) if told else self.say("call failed"))
        elif wish in ("more time", "less time"):
            self.habits.add("pause", ease.STEP if wish == "more time" else -ease.STEP)
            if wish == "less time":
                self.habits.set("learnt", 0.0)
            self._tell(self.say("call waits", seconds=round(self.habits.wait)) if self.habits.wait >= 0.5 else self.say("call waits not"))
        elif wish in ("voice on", "voice off"):
            self._reads_aloud(wish == "voice on")
        elif wish in ("sound on", "sound off"):
            self.habits.set("sound", "yes" if wish == "sound on" else "no")
            self._tell(self.say(f"call {wish}"))
            self._tone("heard")
        elif wish in ("headset on", "headset off"):
            self.habits.set("away", "yes" if wish == "headset on" else "no")
            self._tell(self.say(f"call {wish}"))
        elif wish in ("opens on", "opens off"):
            self._apart(self._by_itself, wish == "opens on")
        elif wish in ("larger", "smaller", "small", "large"):
            self._window(wish)
        elif wish == "help":
            self._helps(asked)
        elif wish == "log":
            self.happened("log")
        elif wish == "doze":
            self._doze() if self.habits["opens"] == "yes" else self._tell(self.say("call opens first"))
        self._talk_on()
        self._changed()
        return True

    def _faster(self, step):
        """The sentence that was cut off by this wish is begun once more, and shows the difference."""
        moved = self.habits.add("speed", step)
        fits = self.agent and callable(getattr(self.agent.mouth(self.tongue), "pace", None))
        which = "call voice stays" if not fits else "call voice end" if not moved else "call slower" if step < 0 else "call faster"
        (self._note if moved and fits and self.aloud.kept else self._tell)(self.say(which))

    def _louder(self, much):
        """Its own voice alone. False when it cannot be made louder: then the computer is turned up."""
        fits = self.agent and callable(getattr(self.agent.mouth(self.tongue), "loud", None))
        moved = fits and self.habits.add("loud", much)
        if not fits or not moved and much > 0:
            return False
        which = "call voice end" if not moved else "call voice louder" if much > 0 else "call voice softer"
        (self._note if moved and self.aloud.kept else self._tell)(self.say(which))
        return True

    def _helps(self, asked):
        """“What can I say?”, while a question is open. It is short aloud, and never has the words themselves that would end something, because the
        microphone hears it."""
        asked.read, asked.told = False, 0
        told = self.say("call answer" if "yes" in asked.options else "call pick" if asked.options else "call any words")
        self._line("air", told)
        self.aloud.repeat()
        self._say(told)

    def _choices(self, asked):
        """Reads the next answers of a long list."""
        told = asked.aloud(self.say, asked.told)
        asked.told += MANY
        self._say(*told)

    def _about_the_call(self, kind):
        """"goodbye", or "mute"."""
        if kind == "goodbye" and self.habits["opens"] == "yes":
            self._doze()
        elif kind == "goodbye":
            self.aloud.hush()
            if self.parting:                                # said once more, to the question whether it shall hang up
                self.hang_up()
            else:
                self._apart(self._goodbye)
        else:
            self.aloud.hush()
            self._apart(self._shut) if self.habits["opens"] == "yes" else self._shut()

    def _goodbye(self):
        self.parting = True
        try:
            while not self.leaving.wait(BREATH) and self.aloud.paused:
                pass                                        # “goodbye …, hang up”: the rest is still being said
            if self.live and self._own(self.say("call hang up")) == "yes":
                self.hang_up()
        finally:
            self.parting = False

    def _unused(self, text):
        """What was heard and not taken for a request stands in the window all the same: in one line, until the next one takes its place."""
        if not self.live:
            return
        with self.lock:
            if self.unused != self.numbers:
                self.numbers += 1
                self.unused = self.numbers
        self.log("not used", f"“{text}”")
        self.telling.put(("call_line", self.unused, "air", text, "unused"))

    def _talk_on(self):
        """It was nothing, so the voice goes on, unless the owner said “wait” before."""
        if not self.waits:
            self.aloud.go_on()

    def _hold(self, for_good=False):
        """The hands rest: until something is clear, or `for_good` until the owner says something."""
        with self.lock:
            self.waits |= for_good
            self.held = 0.0 if self.waits else self.held or self.clock()
            self._rest_hands(True)

    def _let_go(self):
        """They go on, unless the owner said “wait” before."""
        if self.held:
            self._free()

    def _free(self):
        with self.lock:
            self.held, self.waits = 0.0, False
            self._rest_hands(False)

    def _rest_hands(self, on):
        if conversation := getattr(self.agent, "conversation", None):
            conversation.hold(on)

    # What is to be done ------------------------------------------------------------------------------------------------

    def request(self, text, heard=False):
        """What runs already is finished first. `heard`: it came through the microphone, and may be something else than what was said."""
        keep(self.file, text)
        with self.lock:
            job = Job(text, heard, self.clock())
            self.agent.conversation.coming()                # from now on it takes words for this request
            self.due.append(job)
            self.jobs.put(job)
        self._tone("heard")
        self._free()                                        # who wants something new does not wait any more
        self._changed()

    def _halt(self):
        """Everything ends now: the work, what waits for it, and the voice. Returns at once."""
        self._safely(self.approvals.cancel)
        with self.lock:
            if not self.due and not self.asked and not self.aloud.busy:
                self.giving_up.set()                        # nothing else could be meant than the model that is being fetched
            self.stops, self.stopped = self.stops + 1, self.clock()
            self.half = self.room = None
            for job in self.due:
                job.cancelled = True
            self.due = [job for job in self.due if job is self.job]
            self._stop_work()
        self._free()
        self.aloud.hush()
        self._window("stopped")                             # it is seen at once, also when the work needs a moment to end

    def _stop_work(self):
        """The helper may need a moment to stop, and nobody who says “stop” waits for that."""
        self.stop.set()
        if conversation := getattr(self.agent, "conversation", None):
            conversation.halt()
        if self.agent and self.agent.desk:
            self.hurry.put(self.agent.desk.stop)

    def hasten(self):
        while (job := self.hurry.get()) is not None:
            self._safely(job)
            self.hurry.task_done()
        self.hurry.task_done()

    def work(self):
        while (job := self.jobs.get()) is not None:
            if job == "screen":
                self._safely(self._watch_owner)
            else:
                self._safely(self._do, job)
            if self.left():
                return

    def _do(self, job):
        if not job.cancelled:
            with self.hurry.all_tasks_done:                 # a “stop” that is still on its way was not meant for this one
                self.hurry.all_tasks_done.wait_for(lambda: not self.hurry.unfinished_tasks, LETS_GO)
        with self.lock:
            if job.cancelled:
                return
            self.job, job.began = job, self.clock()
            self.agent.conversation.taken()
            job.stirred = job.began
            self.fresh, self.status, self.doing = None, "", ""
            self.task = Work(job.text, job.began)
            self.blocks.clear()
        self._changed()
        try:
            if len(plain(job.text)) > 3:
                self.tongue = self.voiced = Speech(job.text, before="hola" if self.say.lang == "es" else "").lang
            self._follow(job.text)
            self.agent.handle(job.text)
        except Stopped:
            self._result(Result("stopped", self.say("stopped")))
        except (Trouble, BrainError) as problem:            # the helper can end in the middle of a request
            self._result(Result("failed", cli.told(problem)))
        except Exception as error:
            self._result(Result("failed", cli.flaw(self.store, self.say, error)))
        finally:
            self._done(job)

    def _done(self, job):
        """What was said while the work ended is not lost."""
        with self.lock:
            if self.left():
                return
            self.job = None
            self.due.remove(job)
            self.status = self.doing = ""
            self.task = self.task if self.task and self.task.over else None
            self.last = self.clock()
            unheard = self.agent.conversation.unheard()
        for text in unheard:                                # it was said for a request that broke down before anybody could hear it
            self.request(text, job.heard)
        self._changed()
        if not self.pending:
            self.jobs.put("screen")

    def _watch_owner(self):
        """What the owner does at the screen comes to the call first. The agent may have started the helper anew, and listens itself then."""
        if not self.leaving.is_set() and self.agent.desk:
            if not self.pending:
                self.stop.clear()
            self.agent.desk.start(self.owner_did)

    # What is told ------------------------------------------------------------------------------------------------------

    def tell(self, kind, text="", **data):
        if self.left():
            raise Stopped()
        if job := self.job:
            job.stirred = self.clock()
        if self._told_by_model(kind, text, data):
            pass
        elif kind == "result":
            self._result(data["result"])
        elif kind == "note":
            if data.get("bell"):                            # a reminder
                self.telling.put(("open",))
                if "yes" in (self.habits["sound"], self.habits["voice"]):       # also without the other sounds: they were asked to do this
                    self.tones("reminder")
                self.aloud.say(*self._own_words([clean(text)]), now=self.waits and not self.words, soon=True)
                self._rang(clean(text))
            if self.live or self.pending or data.get("bell"):
                self._note(clean(text))
        elif self.fetching and kind == "status":
            self.rest = ("loading", clean(text))
        elif kind == "status":
            self.status = filled(clean(text), Speech(lang=self.tongue))
            if self.task:
                self.task.says(self.status, self._in_steps(self.status))
        self._changed()

    def _in_steps(self, status):
        """Whether what an ability says about its work is one step after the other: “Reading three pages”, and not “Thinking”."""
        passing = {plain(text) for name in PASSING for text in SENTENCES[name]}
        return bool(self.agent.running) and plain(status) not in passing

    def _result(self, result):
        if not self.left():
            self._over(result)

    def _say(self, *sentences):
        if self.live and sentences and self.habits["voice"] == "yes":
            self.aloud.say(*self._own_words(sentences))

    def _tell(self, text):
        """A sentence of the call itself: said, and in the window for whoever does not hear it."""
        self._note(text)
        self._say(text)

    def _window(self, what):
        """The form of the window. This line is shown nowhere, and is taken back at once, so that a fresh helper does not do it once more."""
        self.telling.put(("call_line", -1, "window", what))
        self.telling.put(("call_line", -1, "window", ""))

    def _tone(self, name):
        if self.live and self.habits["sound"] == "yes" and not self.dozing:
            self.ticked = self.clock()
            self.tones(name)

    def _note(self, text):
        self._line("air", filled(text, self.say), "note")

    def _line(self, who, text, kind=""):
        self.telling.put(("call_line", self._number(), who, text, kind))

    def _number(self):
        with self.lock:
            self.numbers += 1
            return self.numbers

    # Questions ---------------------------------------------------------------------------------------------------------

    def ask(self, question, options=("yes", "no"), default="no", detail="", near=None):
        asking = self.agent.conversation.asking
        asked = Asked(question, options, default, detail, bool(asking and not asking.spoken_yes))
        asked.near = near
        return self._put(self._patient(asked, asking))

    def allows(self, question, detail=""):
        """Everything that is asked in this way is hard to undo, but for a few that only change places or names, or that are asked again."""
        light = question in SENTENCES["really act"] or HARMLESS.match(plain(question)) and not HARMFUL.search(plain(question))
        asked = Asked(question, ("yes", "no"), "no", detail, not light)
        return self._put(self._patient(asked)) == "yes"

    def _own(self, text, options=("yes", "no"), default="no", patience=30, until=lambda: False, detail=""):
        """A question of the call itself. It is answered or not, and the work goes on meanwhile."""
        return self._put(Asked(text, options, default, detail, patience=patience), until)

    def _put(self, asked, until=None):
        if self.left():
            raise Stopped()
        stops = self.stops

        asked.text = filled(asked.text, Speech(asked.text, before="hola" if self.tongue == "es" else "hello"), self.job.text if self.job else "")
        if not words_of(asked.text):                        # nobody can answer that
            self.log("empty question", repr(asked.options))
            return asked.default

        def over():
            """Whether nobody has to answer any more."""
            if self.stops != stops or self.job and self.job.cancelled:
                if until is None:
                    raise Stopped()
                return True
            return self.leaving.is_set() or bool(until and until())
        over()
        with self.asking:                                   # one after the other
            with self.lock:
                over()
                self.dozing = False                         # it needs its owner now
                self.asks = asked.number = self.asks + 1
                self.asked = asked
            self.telling.put(("ask", asked))
            ring = None                                     # when the ring at the button is empty, as the window knows it; 0: never
            try:
                while not asked.given.wait(TICK) and not over():
                    here = self.live or self.pending        # before a call nobody may be sitting there, and nothing waits for the answer
                    patience = asked.beside or asked.patience * (2 if self.habits["pause"] else 1)  # who needs more time to speak needs it here, too
                    # Who is speaking or writing just now is not cut off.
                    now, since = self.clock(), asked.since or 0.0
                    if asked.beside and since:
                        ends = 0.0 if self.waits else max(since, self.touched) + patience
                        if abs(ends - (since + patience if ring is None else ring)) > 1:
                            self.telling.put(("call_left", max(0.0, ends - now), patience))
                            ring = ends
                    still = now - max(since, self.touched) > patience and not self.aloud.busy
                    if here and since and not self.waits and (still or now - since > (asked.limit or 4 * patience)):
                        break
            finally:
                with self.lock:
                    self.asked = None
                self.telling.put(("call_unask", asked.answer in ("yes", "always") and self.stops == stops))
            over()                                          # a yes that comes together with a stop counts for nothing
        self.last = self.clock()
        return asked.default if asked.answer is None else asked.answer

    def _reply(self, asked, answer):
        asked.answer = answer
        self._free()
        self.aloud.hush()                                   # nobody needs the rest of the question any more
        self.replied = self.clock()
        asked.given.set()

    # What the window shows ---------------------------------------------------------------------------------------------

    def _changed(self):
        self.telling.put(())

    def _task(self):
        """What the window shows of the work, or None."""
        with self.lock:
            then = next((job for job in self.due if job is not self.job and not job.cancelled), None)
            if then and not self.job and self.live:         # it was heard this moment, and is shown before anybody has begun with it
                return Work(then.text, then.at).shown(self.waits, self.clock())
            then = then.text if then else ""
            return self.task.shown(self.waits, self.clock(), then) if self.task and self.live else None

    def _state(self):
        """(state, caption, what is being done in the owner's programs, seconds)"""
        seconds = int(self.clock() - self.since)
        doing = self.doing if self.job and self.agent.running else ""
        if not self.live and not self.closing:
            state, caption = self.rest[:2]
            return state, caption or self.coming * (state == "ready"), "", self.rest[2] if len(self.rest) > 2 else 0
        if self.trouble and self.live:
            return "trouble", self.trouble, "", seconds
        if self.dozing and not self.pending and not self.aloud.now:
            return "listening", self.say("call dozes"), "", seconds
        if self.words or (heard := self.half or self.room):
            return "hearing", self.words or (heard[0] if self.half else heard[0].split("\n")[-1]), doing, seconds
        if self.aloud.now:
            return "speaking", self.aloud.now, doing, seconds
        if self.asked and self.live:
            return "muted" if self.muted else "listening", "", "", seconds
        if self.waits and self.pending:
            return "working", self.say("paused"), "", seconds   # or nobody sees that “wait” was understood
        if self.pending:
            return "working" if doing or self.status else "thinking", "" if doing else self.status, doing, seconds
        return "muted" if self.muted else "listening", "", "", seconds

    def show(self):
        """The only thread that talks to the window."""
        while True:
            try:
                told = self.telling.get(timeout=OFTEN)
            except queue.Empty:
                told = ()
            if told is None:
                return
            try:
                self._show(told)
            except Stopped:
                pass
            except Trouble as problem:
                self._safely(self._lost, problem)
            except Exception:                               # it must not leave the owner without a window
                self._flaw()

    def _show(self, told):
        desk = self.desk
        if told and told[0] == "open":
            self.open()
        if self.away:
            if told == ("call_cards", None):
                desk.call_cards(None)
            return
        if self.fresh and not told:
            (number, text), self.fresh = self.fresh, None
            desk.call_line(number, "air", flat(text))
        if told and told[0] == "ask":
            asked = told[1]
            if asked is self.asked:
                labels = [asked.names[option].capitalize() if option in OPTIONS else option for option in asked.options]
                if len(labels) > 3:                         # who cannot press one can say its number
                    labels = [f"{number}  {label}" for number, label in enumerate(labels, 1)]
                there = {}
                if asked.near and not self.handy:           # who is in another room does not see it beside the button
                    reads = (BESIDE + len(f"{asked.text}{asked.detail}") / READS) * (2 if self.habits["pause"] else 1)
                    there = {"near": asked.near, "seconds": reads}
                stands = desk.call_ask(asked.number, asked.text, asked.options, labels, asked.default, asked.below, **there)
                asked.beside = there["seconds"] if there and stands else 0.0
                asked.since = self.clock()
        elif told and told[0] == "alive":
            desk.start()
        elif told and told[0] == "again":
            self.shown = None
        elif told and told[0] != "open":
            getattr(desk, told[0])(*told[1:])
        if self.live and self.muted != self.muted_shown:    # the button in the window shows it, whatever else is going on
            self.muted_shown = self.muted
            desk.call_state("muted" if self.muted else "listening", "", "", int(self.clock() - self.since), self._task())
            self.shown = None
        state, task = self._state(), self._task()
        shown = *state[:3], {**task, "seconds": 0} if task else None        # the window counts by itself
        if shown != self.shown:
            desk.call_state(*state, task)
            self.shown = shown
        silent = self.live and (self.habits["voice"] == "no" or self.say.lang in self.dumb)
        if self.live and silent != self.silent:             # then a screen reader reads the answers, and otherwise it keeps quiet
            self.silent = silent
            desk.call_line(0, "window", "voice off" if silent else "voice on")
            self.agent.conversation.know(UNHEARD if silent else HEARD)
        loud = self.loud if self.live and not self.muted and state[0] != "speaking" else 0.0
        if loud != self.level_shown and not told and state[0] != "speaking":
            self.level_shown = loud
            desk.call_level(loud)

    def _lost(self, problem):
        """The helper has gone, and the window with it. Nobody is listened to without a window that says so. A new helper opens it again as it was."""
        if self.leaving.is_set():
            return
        if self.live and self.ears:
            self.ears.mute(True)
        now = self.clock()
        self.losses = [then for then in self.losses if now - then < 60] + [now]
        try:
            if len(self.losses) > 3:
                raise problem
            self.desk.start(self.owner_did)
        except Trouble as again:
            self.problem = again
            self.leaving.set()
            return
        self.shown, self.muted_shown = None, False
        if self.asked:
            self.telling.put(("ask", self.asked))
        if self.live and not self.muted and self.ears:
            self.ears.mute(False)

    # The clock ---------------------------------------------------------------------------------------------------------

    def tick(self):
        now, asked = self.clock(), self.asked
        self._watch(now)
        self._safely(self.approvals.tick)
        with self.lock:
            if self.job and self.job.cancelled and not self.stop.is_set():
                self._stop_work()                                 # the agent took it for an old stop when it began
            if self.due and (self.waits or self.held):
                self._rest_hands(True)                      # a request that begins lets the hands go
        with self.lock:
            def rests(heard, waits):
                """Whether nobody goes on with it. Somebody who began to speak in time is heard to the end, unless that end never comes."""
                speaks = any(began <= heard[1] + waits for began, _ in self.begins) and now - self.last < 25
                return not speaks and now - heard[1] > waits
            half = self.half
            if half and rests(half, 0.0 if self.closes else max(self.habits["pause"], THINKS if self.handy else GOES_ON)):
                self.half = None
            else:
                half = None
            others = not half and self.room and not self.pending and rests(self.room, max(GOES_ON, self._calm()))
        if half:
            self._rested(half[0])
            self.still = self.still if self.begins else 0.0         # a microphone that a button has opened can close now
        elif others:
            self._overheard()
        if self.alone and now - self.alone > 0.3:
            self.alone = 0.0
            self._halt()
        if self.held and now - self.held > 4 and not self.words:
            self._let_go()
        self._by_button(now)
        self._asks_again(now)
        if self.aloud.paused and now - self.last > 25:
            self._talk_on()                                 # the end of that sentence never came
        if asked and asked.since is not None and not asked.read and self.live and not self.aloud.paused:
            asked.read = True
            said = set(words_of(asked.text).split())
            more = "\n".join(line for line in asked.detail.splitlines() if not said.issuperset(words_of(line).split()))     # nothing is read twice
            self._say(*for_ear(asked.text, self.say), *(for_ear(more, self.say, most=2, letters=160) if asked.hard else ()),
                      *filter(None, (asked.hint,)))
            self._choices(asked)
        if self.task and self.task.over and now > self.task.until:
            self.task = None
            self._changed()
        thinks = self.live and self.pending and not asked and not self.waits and not self.words and not self.aloud.busy
        if thinks and self.habits["sound"] == "yes" and now - self.ticked > TICKS:
            self._tone("thinks")
        idle = self.live and (self.waits or not asked and not self.pending)
        if idle and self.habits["opens"] == "yes" and not self.muted:
            if not self.dozing and now - self.last > DOZES and not self.aloud.busy:
                self._doze(told=False)
        elif idle and not (self.handy and self.muted):      # the microphone is off, and the next press may come at any time
            if now - self.last > QUIET + LEAVES:
                self.hang_up(self.say("call was quiet"))
            elif now - self.last > QUIET and not self.warned:
                self.warned = True
                self._note(self.say("call still there"))
                self._say(self.say("call still there"))
        if self.closing and not self.pending:
            self._ended()
        if self.live and now - self.measured > 10:
            self.measured = now
            self.log.computer()
        if now - self.looked > 1:
            self.looked = now
            self.telling.put(("alive",))
            if self.again.exists():
                self.again.unlink()
                self.telling.put(("open",))

    def _voice(self, lang=""):
        """The voice for this language, or that of the answer. None when this computer has none."""
        lang = lang or self.tongue
        if lang in self.dumb:
            return None
        mouth = self.agent.mouth(lang)
        mouth.told = self._told
        if callable(shows := getattr(mouth, "shows", None)):
            shows(self.desk.call_sound)
        self._as_wished(mouth, lang)
        return mouth

    def _silence(self):
        self.agent.hush()

    def _told(self, sentence):
        if self.ears:
            self.ears.hears(sentence)                       # so that its own voice is not taken for the owner's
        if sentence and self.log:
            # When it began: how long the owner waited for the first word. Not the words: they can come out of a paper, of which nothing is kept.
            self.log("speaks", f"{len(sentence)} letters")
        if not self.warned:
            self.last = self.clock()
        self.aloud.told(sentence)

# “Move 12 files to …?” can be taken back with “undo”.
HARMLESS = re.compile(r"\W*(?:move|copy|rename|pack|unpack|muevo|copio|cambio el nombre|comprimo|descomprimo)\b")
HARMFUL = re.compile(r"\b(?:replace|overwrite|delete|recycle|reemplaz\w+|sobrescrib\w+|borr\w+|papelera)\b")


def flat(text):
    """Without the signs of Markdown, for a window that shows plain words."""
    return "\n".join("".join(words for words, _ in line).replace("\t", " ") for line in lines_of(text))


def alone(store):
    """The file that this program holds as long as it runs, so that no second call listens and works beside the first one. None when there is a first
    one: it shows its window again. The system lets go of the file however the program ends."""
    lock, again, end = open(store.data() / "call.lock", "ab"), store.data() / AGAIN_FILE, time.monotonic() + ANSWERS
    while not held(lock):
        again.touch()
        time.sleep(0.5)
        if not again.exists():
            return lock.close()
        if time.monotonic() > end:                          # it hangs, and must not keep the owner from ever calling again
            break
    again.unlink(missing_ok=True)
    return lock


def run(store):
    """“air call”. Returns the exit code."""
    from . import desktop
    from .shortcut import LOGIN
    lock = alone(store)
    if not lock:
        return 0
    awake()
    stop = Halt()
    call = Call(store, stop, desktop.choose(store, stop))
    call.tones = ease.Tones()
    # The window comes from another program, which needs a moment to begin. All parts of this one are loaded meanwhile. The thread that waits for it
    # loads none, see loaded().
    problem = []

    def opened():
        try:
            call.open()
        except Exception as error:
            problem.append(error)
    window = threading.Thread(target=opened, daemon=True)
    window.start()
    call._safely(loaded)
    window.join()
    if problem:
        raise problem[0]
    from .agent import Agent
    from .switches import Switches
    agent = Agent(call, store, stop, desktop=None if store["screen"] == "no" else call.desk, switches=Switches(None))
    agent.at_terminal = False               # the program in front is the one to work in, whichever it is
    agent.brain.starts = True
    agent.part("quick").remind.begin()      # what was missed is told now, and what is due later in time
    return call.run(agent, waits=LOGIN in sys._xoptions and call.habits["opens"] == "yes")
