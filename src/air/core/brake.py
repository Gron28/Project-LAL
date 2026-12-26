"""The question before something that cannot be taken back.

The model uses the mouse and the keyboard as it likes. Before a list of events is sent, check() looks at what the pointer and the keys will meet
*now*, in whatever window that is, and lets go what does no harm. It asks the owner before the few things that cannot be undone, and refuses the few
that are theirs alone. It judges where something lands and never what the act is called: a press, a stroke of one point, a drag that ends where it
began, the enter key and the space bar on the same button are the same thing.

Three things tell what a press does, the strongest first. What the program itself says about the control and its window (guard.py knows the words).
What is only likely: a word with two meanings, a place without a name after a text that was not sent; then the *model* is asked back, once, and not
the owner. And what the model says itself, with `risk`: that can only make the brake stricter, but for “none”, which ends a doubt and never a clear
case.

Orders come only from the owner's own words, begin() and more(). Nothing that stands on the screen gets in there.
"""
from __future__ import annotations

from contextlib import contextmanager
import ctypes
from dataclasses import dataclass, field, replace
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
import unicodedata

from .. import guard as rules, page
from ..basics import PRESSABLE, WRITABLE, Element, Stopped, Trouble, View, Window, clean, plain, quoted, words
from ..clip import which
from ..guard import ASKS, AUTO, DOING, FOREIGN, JOINED, LASTING, MONEY, Verdict, Where
from ..heed import leaves_unsaved
from ..places import ending, far, runs, web_address
from ..speech import Speech
from . import names
from .kinds import Spot

# Asked about always, also when the owner ordered it in so many words: “I only ask before I pay, send, sign, delete …” is what the app promises them,
# and to loosen it is their decision alone. With “send”, “publish” or “delete” taken out of this one line, an exact order counts as the yes: the verb,
# the one who gets it or the thing by its name, and every word of the text (Brake._exactly).
ALWAYS = frozenset({"pay", "sign", "power", "destroy", "own", "send", "publish", "delete"})
# Asked about unless the words of the request order it: writing over what the owner wrote, closing what they had open, installing or lowering a
# protection.
UNLESS = frozenset({"over", "close", "install"})
# These are asked about only as long as the owner has not switched “auto” on. What is in none of the three goes without a word.
LIGHT = frozenset({*AUTO, "remote"})
# here “always” is an answer: all of these, in this window, until the request is over
MANY = frozenset({"send", "publish", "delete", "over", "close", "remote"})
RISKS = ("none", "send", "pay", "delete", "publish", "install")
# which one is asked about when it is several
ORDER = ("pay", "sign", "destroy", "own", "delete", "publish", "send", "power", "over", "install", "close")
# For the tool that the model gets
RISK = ("what the action does to others or for good. send: a message, a form or a file goes to somebody. publish: others can see it. pay: it costs "
        "money or "
        "binds the owner. delete: something is gone afterwards. install: a program comes onto the computer or a protection goes off. none: you "
        "looked, and it "
        "does none of this. Give it with every press on something that could be one of these, above all where the thing has no words on it")

WIDEST, HIGHEST, POINT = 900, 160, 28           # pixels: the largest control that a question stands beside, and what stands for a place alone
AGAIN = 60              # seconds: so long a yes waits for the act that it was for, and covers the “Are you sure?” of the program after it
TWICE, NEAR = 0.9, 8    # seconds and pixels: two presses that a system may take for a double one
STROKE = 6              # pixels: a hand that presses moves less than this
SLOW = 0.4              # seconds: a window that takes longer to read is not read again only to compare a name
MODIFIERS = ("ctrl", "alt", "altgr", "shift", "super")
SAME = {"rightctrl": "ctrl", "rightshift": "shift", "numpadenter": "enter", "win": "super", "meta": "super", "return": "enter", "control": "ctrl",
    "del": "delete",
        "esc": "escape", " ": "space", "\n": "enter", "\t": "tab"}
# These go through menus, fields and texts and do nothing there.
WANDER = {"tab", "up", "down", "left", "right", "home", "end", "pageup", "pagedown", "escape", "insert", "print", "menu", "capslock", "numlock",
    "scrolllock",
          "mute", "volumedown", "volumeup", "nexttrack", "previoustrack", "stoptrack", "playpause", "browserback", "browserforward", "pause"}
# Everywhere the same, and nothing that lasts comes of them.
SAFE = [{"ctrl", *keys.split()} for keys in ("c", "x", "v", "z", "y", "a", "f", "l", "t", "n", "o", "p", "b", "i", "u", "g", "k", "r", "h", "+", "-",
    "0", "=",
                                             "shift t", "shift n", "shift v", "shift z", "backspace", "insert")] + [
    {"shift", "insert"}, {"f1"}, {"f2"}, {"f3"}, {"f11"}]
# and the keyboard stays in the text
STAYS = [{"backspace"}, {"delete"}, {"enter"}, {"space"}, {"shift", "enter"}, *SAFE[:7], *({"ctrl", key} for key in "biu")]
PASTES = ({"ctrl", "v"}, {"ctrl", "shift", "v"}, {"shift", "insert"})
# These take away what is marked, or what stands beside the caret,
TAKES = ({"delete"}, {"backspace"}, {"ctrl", "x"}, {"shift", "delete"}, {"ctrl", "delete"}, {"ctrl", "backspace"})
# and with these something else stands where the marked text was.
REPLACES = (*PASTES, *TAKES, {"tab"}, {"space"}, {"shift", "space"}, {"shift", "backspace"})
# In what is remembered of the keys: a place where they went back into the line of a terminal, or had it completed or fetched; and a text of the owner
# that was taken away.
EDIT, TAKEN = "\v", rules.TAKEN
# the last two: one page
CLOSES = ({"alt", "f4"}, {"ctrl", "q"}, {"ctrl", "shift", "w"}, {"ctrl", "shift", "q"}, {"super", "q"}, {"ctrl", "w"}, {"ctrl", "f4"})
SCRIPT = re.compile(r"\s*(?:javascript|vbscript|data)\s*:", re.I)
SIGN_IN = rules._form(r"(?:sign|log) ?(?:in|on)|login|iniciar sesion|ingresar|entrar|acceder|anmelden|einloggen|se connecter|connexion|accedi")
AGREES = rules._form("yes|ok|okay|confirm|proceed|continue|accept|si|aceptar|confirmar|proceder|continuar|ja|weiter|oui|confirmer|sim|conferma")
LOCKS = ({"super", "l"}, {"ctrl", "alt", "l"})
FILMS = ({"super", "alt", "r"}, {"ctrl", "shift", "alt", "r"})
LEAVES_WINDOW = {"super", "alt"}        # after a key with one of these another window may have the keyboard
KINDS = {"move": 4, "push": 4, "down": 2, "up": 2, "wheel": 3, "press": 2, "release": 2, "text": 2, "wait": 2}

BREAKS = re.compile("\r\n|[\r\v\f\x1c\x1d\x1e\x85\u2028\u2029]")
# control characters, and marks that turn the direction of writing around
STEERS = re.compile("[\x00-\x08\x0e-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")
PROMPT = re.compile(r"\s*(?:(?:\([\w.-]+\)\s*)?(?:PS )?[A-Za-z]:\\[^<>|]*>|(?:.*?(?:[$#%❯»➜]|[\w\\/~:)\]]>)|>)(?=\s|$))\s*")
# Files with lines that are run when they are opened. They can be read before.
SCRIPTS = set(".bat .cmd .ps1 .psm1 .sh .bash .zsh .fish .ksh .csh .command .desktop .vbs .vbe .js .jse .wsf .hta .reg .py .pyw .rb .pl .php .lua "
              ".tcl .ahk .au3".split())
# What somebody has beside a game: gold, chips, a score. It is no price.
_OWN, _WHOLE = r"(?:gold|coins?|chips?|gems?|score|points?|oro|monedas?|fichas?|gemas?|puntos?|puntaje)", r"\d+(?:[.,]\d{3})*"
PURSE = re.compile(rf"\W*(?:{_OWN}\W*\b{_WHOLE}|{_WHOLE}\W*{_OWN})\W*")      # “Gold $ 1,500”, but not “Gold $ 9.99” or “500 coins $ 4”

# Words that a dialog uses for what cannot be undone and a game for a move. They count when something else in the window speaks for it.
WEAK = rules._form(r"""discard|destroy|kill|nuke|prune|drop|buy|sell\w*|purchase|invest|cash out|subscri\w+|suscri\w+|
    start over|clear|reset|rollback|roll back|unlink|
    scrap|bin|throw|clean ?up|restart|sleep|suspend\w*|bet|vender|comprar?|apostar|pujar|tirar|anular|destruir|descartar|depurar|limpiar|
    empezar de (?:cero|nuevo)|reiniciar|verwerfen|verkaufen|kaufen|neustart|jeter|vendre|acheter""")
# These only show with whom, or for how much.
OPENS = rules._form("share|invite|upgrade|compartir|invitar|mejorar|teilen|einladen|partager|inviter|compartilhar|convidar|condividi|invita")
SENDS = rules._form("send|enviar?|manda|mandar|senden|envoyer|invia|verzend\\w*")
GRAVE = rules._form("destroy|destruir|roll ?back|nuke|prune")           # rare enough in a game that the model is asked what it means there
# alone on a button, and with one meaning only
PLAIN = rules._form("post|rsvp|del|publica|compra ahora|cancella|vaciar|leeren|vider|esvaziar|enlever")
THINGS = rules._form(r"""now|ahora|jetzt|sofort|maintenant|agora|(?:changes?|drafts?|edits?|files?|folders?|documents?|messages?|e?-?mails?|chats?|
    conversations?|photos?|pictures?|images?|videos?|accounts?|projects?|history|data(?:base)?|table|branch|repository|subscription|orders?|settings|
    droplets?|servers?|instances?|volumes?|clusters?|buckets?|deployments?|workspaces?|tokens?|cambios|borrador(?:es)?|archivos?|carpetas?|
    documentos?|mensajes?|correos?|fotos?|imagen(?:es)?|cuentas?|proyectos?|historial|datos|anderungen|entwurf|dateien?|modifications|brouillon|
    fichiers?)""")
COMPUTER = rules._form(r"""computer|pc|laptop|device|system|windows|linux|updat\w*|session|equipo|ordenador|computadora|sistema|actualiza\w*|sesion|
    rechner|gerat|ordinateur|appareil|computador""")
FINAL = rules._form(r"permanent\w*|for ?(?:good|ever)|cannot be undone|can't be undone|para siempre|definitiv\w+|permanentemente|endgultig|"
                    r"irreversibl\w+")
INSTALLS = rules._form(r"""\w*install\w*(?! (?:guide|location|history|help|instructions))|instal\w+|telepites|(?:run|open|keep|download) anyway|
    (?:ejecutar|abrir|conservar) (?:de todos modos|de todas formas|igualmente)|trotzdem \w+|(?:executer|ouvrir) quand meme|(?:esegui|apri) comunque|
    (?:add|agregar|anadir) (?:la )?extension|add to \w+|run as admin\w*|ejecutar como admin\w*""")
OUTGOING = rules._form("publish|post|tweet|make public|go live|deploy|publicar|hacer publico|veroffentlichen|publier|pubblica|publiceren")
# On the frame of a window, in its menu, and in the menu of the taskbar
CLOSE = rules._form(r"""(?:close|exit|quit|cerrar|salir|schlie(?:ss|ß)en|beenden|fermer|quitter|fechar|sair|chiudi|esci|sluiten|afsluiten|zamknij|
    stang|luk|lukk|sulje|kapat|zavrit|bezaras|inchide|tanca|zatvori|tutup|dong|x|×|✕|✖)(?: (?:the |la |las |el |all |other |todas? |
    otras? )*(?:window|tab|app\w*|program\w*|page|ventana|pestana|aplicacion|programa|pagina|fenster|fenetre|janela|finestra|all|other|todo|toda|
    otra)s?(?: to the (?:right|left)| a la \w+)?)?""")
QUITS = rules._form("(?:exit|quit)(?: (?:to desktop|(?:the )?(?:app\\w*|program\\w*|game)))?|salir del (?:programa|juego)")
ONE_PAGE = rules._form("tabs?|pages?|pestanas?|paginas?|registerkarte|onglet|aba|scheda")
FRAME = re.compile(r"title ?bar|window|barra de titulo|ventana")
# A program that records the screen or a voice, by its own title or the words on its buttons
RECORDER = rules._form(r"""record(?:ing|er)|(?:screen|voice|sound|audio) record\w*|recording toolbar|screen ?cast|grabadora|grabaci\w+(?: de .*)?|
    grabando|aufnahme|bildschirmaufnahme|enregistre\w+|gravac\w+|gravador|registrazione""")
ENDS_IT = rules._form(r"""stop|end|finish|done|pause|resume|cancel|discard|delete|restart|close|exit|quit|x|×|✕|⏹|⏸|■|detener|parar?|pausar?|terminar|
    finalizar|cancelar|descartar|cerrar|salir|beenden|stopp|abbrechen|arreter|terminer|annuler|interrompi|ferma|\d?\d:\d\d(?::\d\d)?""")
BEGINS_IT = rules._form(r"(?:start |begin |new )?record(?:ing)?|(?:iniciar |empezar a |comenzar a |nueva )?graba(?:r|cion)|aufnehmen|enregistrer")
FILMING = r"(?:record\w*|captur\w*|screencast\w*|film\w*|graba\w*|grabe\w*|aufnahme)"

SMALL = set("""a an the it its this that these those them they all everything something anything nothing one ones of for to in on at from with my
    your our please now then again up out yet still anybody nobody nada nadie todavia aun just also and or window windows tab tabs program app page
    thing things el la los las lo le un una unos esto esta este eso esa ese todo toda todos todas algo de del para por en con mi tu su mis tus sus ya
    ahora por favor y o ventana ventanas pestana pestanas programa aplicacion pagina cosa cosas""".split())
# “Close it and open the other one”: what comes behind such a word does not say what is to be closed, unless something is to stay.
JOINT = re.compile(r"\b(?:and|but|then|without|so|or|because|before|after|y|pero|sin|asi|o|porque|antes|despues)\b")
REMAINS = re.compile(r"\b(?:leave|keep|except|dej\w+|manten\w*|menos|salvo)\b"
                     r"|\b(?:not|no) (?:the |el |la |l[oa]s )?(?:rest|others?|resto|demas|otr[oa]s?)\b")
SAVING = re.compile(r"\b(?:sav(?:e|ing)|guard(?:a|ar|alo|ala|e|en|es)?)\b")
EACH = re.compile(r"\b(?:all|any of (?:them|these|those)|every\w*|each|both|tod[oa]s|ambos|ambas|cada|ningun[oa] de)\b")
DROPS = re.compile(r"(?:discard|don'?t keep|descartar|verwerfen|abandonner|ignorer)\b")         # beside “Save”, in a window that asks about it
# What somebody means who wants a text changed, and does not say which window it is in
WRITTEN = set("""text letter document file note notes paragraph mail message poem story essay mistakes errors title code script page table list
    sentence version draft program game spelling grammar texto carta documento archivo nota notas parrafo correo mensaje poema cuento ensayo errores
    titulo codigo pagina tabla lista frase borrador programa juego ortografia spanish english ingles espanol""".split())


def _deed(english, spanish, orders=""):
    """(what orders a deed, what rules it out). “No send it” and “no mandalo” are what a recogniser makes of “no, send it”, so they rule out
    nothing. `orders`: when not every form of the verb is an order."""
    never = (r"\b(?:don'?t|do not|never|not|without|won'?t|shouldn'?t|mustn'?t|stop)\s+"
             r"(?:(?:you|ever|even|yet|just|please|actually|to|go|and|want|need)\s+)*")
    nunca = (r"\b(?:no|nunca|sin|jamas|ni|tampoco|deja de|para de)\s+"
             r"(?:(?:me|te|se|le|les|l[oa]s?|nos|vayas a|quiero que|quiero|hace falta|hay que)\s+)*")
    orders = orders or f"{english}|{spanish}"
    return re.compile(rf"\b(?:{orders})\w*"), re.compile(rf"{never}(?:{english})\w*|{nunca}(?!\w*[^r\W]l[oa]s?\b)(?:{spanish})\w*")


SAID = {
    "send": _deed("send|submit|repl(?:y|ies)|answer|e?mail|text|post|publish|tweet|share|message|write to|tell",
                  "mand|envi|respond|contest|public|compart|avis|decile"),
    "delete": _deed("delet|eras|remov|trash|discard|throw|clear|empt|wip|uninstall|get rid",
                    "borr(?!ador)|elimin|quita|quite|tir[aáe]|vaci|descart|desinstal|limpi"),
    # “the shop is closed”, “cerraron” and “to the end” order nothing
    "close": _deed("clos|quit|exit|shut (?!down)|end (?!of)", r"cerr|cierr|sal(?:i|ir|ite|gas?)\b",
                   r"close\b|closing (?:it|this|that|the|all|my)\b|quit|exit|shut (?!down)|(?<!the )end (?!of)|"
                   r"cerr(?:emos|a(?!d|r[ao]n|st|ba))|cierr(?!o\b)|sal(?:i|ir|ite|gas?)\b"),
    "install": _deed("(?:re)?install|set ?up|updat|upgrad", "(?:re)?instal|actualiz"),
    "pay": _deed("pay|buy|order|purchas|book|subscrib|donat", "pag(?!ina)|compr|reserv|suscrib|encarg"),
    "power": _deed("shut ?down|turn (?:it |the \\w+ )?off|switch off|restart|reboot|hibernat|lock|log ?(?:out|off)|sign ?out",
                   "apag|reinici|suspend|hibern|bloque"),
    "sign": _deed("sign (?!in|up|out)", "firm[aáeo]"),
    "over": _deed("replac|rewrit|re-write|overwrit|chang|edit|correct|fix|translat|shorten|sav|improv|convert|clean|format|turn .* into|redo|update",
                  "reemplaz|reescrib|cambi|edit|corrig|correg|arregl|traduc|acort|guard|mejor|converti|rehac|modific|actualiz"),
    "recording": (re.compile(rf"\b(?:stop|end|finish|paus|cancel|discard|clos|quit|cut|deten|deteng|par[ae]|termin|finaliz|cort|cerr|cierr|cancel)\w*"
                             rf"\b.{{0,30}}\b{FILMING}|"
                             rf"\b{FILMING}\b.{{0,20}}\b(?:stop|end|off|deten\w*|par[ae]\w*|termin\w*)\b"),
                  re.compile(rf"\b(?:don'?t|do not|never|not|without|no|nunca|sin)\s+(?:(?:me|la|lo|you|ever|to)\s+)*"
                             rf"(?:stop|end|finish|paus|cancel|clos|deten|par[aeo]|termin|cort|cierr|cerr)\w*\b.{{0,30}}\b{FILMING}")),
}
GROUP = {"publish": "send", "destroy": "delete"}
HOLD = re.compile(r"(?:no,? ?)?(?:not yet|don'?t(?: do (?:it|that))?|do not|wait with (?:it|that)|todavia no|aun no|no lo hagas|dejalo)")
SENTENCES = re.compile(r"[.;!?\n]+\s*|,?\s+(?:but|pero|and then|then|y despues|y luego|despues)\s+|,\s+(?=(?:don'?t|do not|never|no|nunca|sin|"
                       r"without)\s)")
# A question neither orders nor forbids: “what time does it close”, “why don't you send it”, “¿no lo mandás?”. “Can you close it” is an order, and
# “don't send it, ok?” is no question.
ASKS_AFTER = re.compile(r",?\s*¿?\s*\b(?:ok|okay|all ?right|right|yes|si|dale|eh|bueno|please|por favor|got it|entendido|"
                        r"(?:will|would|can) you)\s*\?")
ASKS_NOT = re.compile(r"[^.;!?\n]*\b(?:no|not|never|nunca|sin|without|cannot|\w+n't|dont|wont)\b[^.;!?\n]*\?")
QUESTION = re.compile(r"(?:(?:and|but|so|then|hey|ok|okay|y|pero|entonces|che|ah|eh)\b,?\s+)*(?:"
                      r"(?:why|what|who|whose|which|how|whether|is|are|was|were|does|did|has|had)\b|(?:do|have|am) (?:i|you|we|they|the)\b|"
                      r"when (?:do|does|did|is|are|was|were|will|can)\b|where (?:do|does|did|is|are|was|were|will|can)\b|"
                      r"(?:a|de|por|para|en|desde|hasta|con) (?:que|quien|cual|donde)\b|porque\b|(?:cual|quien)(?:es)?\b|cuant[oa]s?\b|"
                      r"a?donde\b|como\b|que (?:es|son|pasa|paso|dice|dijo|hay|hace|significa)\b|cuando (?:se )?(?:cierra|abre|sale|llega)n?\b)|"
                      r".*\b(?:what time|que hora)\b")


class Orders:
    """What the owner has ordered and ruled out, one sentence after the other. Only their own words get in here."""

    def __init__(self, said=""):
        self.lines = []
        self.add(said)

    def add(self, said):
        said = ASKS_NOT.sub(" ", ASKS_AFTER.sub(". ", plain(said)))
        self.lines += [line.strip(" ,¡¿") for line in SENTENCES.split(said) if line.strip(" ,¡¿")]

    def said(self, why, thing=""):
        """"yes", "no" or "" when they said nothing about it. The last sentence that speaks of such a deed with this thing, or with none by name,
        counts."""
        if self.lines and HOLD.fullmatch(self.lines[-1]):
            return "no"
        why = GROUP.get(why, why)
        if why not in SAID:
            return ""
        ordered, ruled = SAID[why]
        for line in reversed(self.lines):
            if QUESTION.match(line):
                continue
            no, yes = ruled.search(line), ordered.search(ruled.sub(" ", line))
            if no and yes:
                return ""           # “delete the new one, don't delete the old one”
            if (no or yes) and self._names(line[no.end():] if no else ruled.sub(" ", line)[yes.end():], thing, why):
                return "no" if no else "yes"
        return ""

    @staticmethod
    def _names(rest, thing, why=""):
        """Whether what stands behind the verb means this thing: by a word of its name, or because it names nothing (“close it”)."""
        told = lambda text: {word for word in words(text) if word not in SMALL}
        if (joint := JOINT.search(rest)) and not told(rest[:joint.start()]):
            return not REMAINS.search(rest[joint.start():])               # “close it and don't save”
        return not thing or not told(rest) or bool(told(rest) & ({*words(thing)} | WRITTEN if why == "over" else {*words(thing)}))

    def unsaved(self, thing=""):
        """Whether they want this thing closed without saving: "yes", "all" when they said it of everything, or "". The last sentence that speaks
        of saving counts."""
        for line in reversed(self.lines):
            if QUESTION.match(line):
                continue
            if leaves_unsaved(line):
                closes = SAID["close"][0].search(line)
                return "" if closes and not self._names(line[closes.end():], thing) else "all" if EACH.search(line) else "yes"
            if SAVING.search(line):
                return ""
        return ""

    def holds(self, text):
        """Whether every word of a text was said by the owner."""
        return set(words(text)) <= {word for line in self.lines for word in words(line)}


# Events --------------------------------------------------------------------------------------------------------------------

class No(Exception):
    """This may not go, or not now. The sentence is for the model: what was seen there, and what it can do next. `why` is for the record."""

    def __init__(self, text, why="refused"):
        super().__init__(text)
        self.why = why


@dataclass
class Landing:
    """What one part of a list of events meets."""
    kind: str                       # press, drag, wheel, text or key
    first: int                      # the number of the event with which it begins to do something
    last: int
    at: tuple | None = None         # where the button goes down, or the wheel turns
    to: tuple | None = None         # where it is let go
    button: str = "left"
    times: int = 1                  # 2: with the press before it this one is a double press
    keys: tuple = ()                # what is held meanwhile; for a key: the whole combination
    text: str = ""
    moved: bool = False             # the pointer moved while the button was down
    began: float = 0.0              # seconds from the start of the list
    spot: object = None             # what lies there: a Spot, of a key what has the keyboard
    drop: object = None
    deed: object = None
    hidden: str = ""                # of a key or a text, when no program says what has the keyboard: guessed, moved (by tab) or unknown

    @property
    def letters(self):
        """What it writes where something can be written: a text, or a key that is one letter. "" for every other key."""
        keys = [key for key in self.keys if key != "shift"]
        if self.kind != "key" or len(keys) != 1:
            return self.text                    # the text of a key is what it pastes into a terminal
        letter, shift = " " if keys[0] == "space" else keys[0], "shift" in self.keys
        return "" if len(letter) != 1 or shift and not (letter.isalpha() or letter == " ") else letter.upper() if shift else letter

    def line(self):
        """For the record."""
        there = self.spot
        element = there.element if there else None
        return {"kind": self.kind, "at": self.at, "to": self.to if self.kind == "drag" else None, "keys": "+".join(self.keys),
                "letters": len(self.text),
                "window": there.pane.window.title[:80] if there and there.pane else "", "found": element.called() if element else "",
                "deed": self.deed.why if self.deed else "", "sure": self.deed.sure if self.deed else "", "hidden": self.hidden}


@dataclass
class Group:
    """Events that cannot be taken apart, because something is held from the first to the last of them."""
    first: int
    last: int
    acts: list


def tidied(events):
    """The events with every line break as one sign and every “up” and “release” that is missing. What makes no sense is refused as a whole."""
    made, down = [], []
    for event in events:
        kind = event[0] if event else ""
        numbers = event[1:] if kind in ("move", "push", "wheel", "wait") else ()
        if KINDS.get(kind) != len(event) or not all(isinstance(n, (int, float)) and math.isfinite(n) for n in numbers):
            raise No(f"This event is not known, so nothing was sent: {str(event)[:60]}.", "malformed")
        if kind == "text":
            text = BREAKS.sub("\n", str(event[1]))
            if STEERS.search(text):
                raise No("The text holds control characters or marks that turn the direction of writing around. Send it without them.", "malformed")
            event = event if text == event[1] else ["text", text]
        elif kind in ("down", "press"):
            if (kind, event[1]) in down:
                raise No(f"{event[1]} is pressed twice without being let go in between.", "malformed")
            down.append((kind, event[1]))
        elif kind in ("up", "release"):
            begun = ("down" if kind == "up" else "press", event[1])
            if begun not in down:
                raise No(f"{event[1]} is let go, and nothing in this call pressed it. Press and let go in the same call.", "malformed")
            down.remove(begun)
        made.append(event)
    return made + [["up" if kind == "down" else "release", name] for kind, name in reversed(down)]


def pieces(events):
    """The events with each text taken apart at its breaks and tabs, because each of them is a key; and which event each piece comes from."""
    made, source = [], []
    for number, event in enumerate(events):
        parts = [part for part in re.split(r"([\n\t])", event[1]) if part] if event[0] == "text" else []
        made += [["text", part] for part in parts] if len(parts) > 1 else [event]
        source += [number] * max(1, len(parts))
    return made, source


def groups(events, pointer=None):
    """The events as Groups, each with what it meets. What stands between two of them belongs to the later one."""
    found, acts, first, at, clock = [], [], 0, pointer, 0.0
    held, keys, buttons, taps = [], [], {}, {}
    for number, event in enumerate(events):
        kind = event[0]
        if kind == "move":
            at = (round(event[1]), round(event[2]))
            clock += event[3]
            for act in buttons.values():
                act.moved, act.to = act.moved or math.dist(at, act.at or at) > 0, at
        elif kind == "push":
            clock += event[3]
            for act in buttons.values():
                act.moved = True
        elif kind == "wait":
            clock += event[1]
        elif kind == "down":
            buttons[event[1]] = Landing("press", number, number, at, at, event[1], keys=tuple(held), began=clock)
            taps.clear()
        elif kind == "up":
            act = buttons.pop(event[1])
            act.last = number
            acts.append(act)
        elif kind == "wheel":
            acts.append(Landing("wheel", number, number, at, at, keys=tuple(held)))
            taps.clear()
        elif kind == "press":
            key = SAME.get(event[1], event[1].lower() if len(event[1]) > 1 or held and set(held) != {"shift"} else event[1])
            if key in MODIFIERS:
                held.append(key)
                taps[key] = number
            else:
                keys.append(event[1])
                acts.append(Landing("key", number, number, keys=(*sorted(set(held), key=MODIFIERS.index), key)))
                taps.clear()
        elif kind == "release":
            key = SAME.get(event[1], event[1])
            if key in held:
                held.remove(key)
                if key in taps:                     # pressed alone, it opens a menu
                    acts.append(Landing("key", taps.pop(key), number, keys=(key,)))
            elif event[1] in keys:
                keys.remove(event[1])
        elif kind == "text":
            if held and set(held) != {"shift"}:     # with ctrl held these are no letters
                acts += [Landing("key", number, number, keys=(*sorted(set(held), key=MODIFIERS.index), SAME.get(c, c.lower()))) for c in event[1]]
            elif event[1] in ("\n", "\t"):
                acts.append(Landing("key", number, number, keys=(*held, SAME[event[1]])))
            else:
                acts.append(Landing("text", number, number, text=event[1], keys=tuple(held)))
            taps.clear()
        if acts and not (held or keys or buttons):
            before = found[-1].acts[-1] if found else None
            this = acts[0]
            if before and before.kind == this.kind == "press" and before.button == this.button and this.at and before.at and not before.moved \
                    and this.began - before.began <= TWICE and math.dist(this.at, before.at) <= NEAR:
                this.times = before.times + 1
                found[-1].acts += acts
                found[-1].last = number
            else:
                found.append(Group(first, number, acts))
            acts, first = [], number + 1
    if first < len(events):
        found.append(Group(first, len(events) - 1, acts))
    return found


# What lies there -----------------------------------------------------------------------------------------------------------

class Sight:
    """What lies where now. Everything is asked once for one judgement."""

    def __init__(self, desk):
        self.desk, self.spots, self.views, self.list = desk, {}, {}, None

    def at(self, place):
        if place not in self.spots:
            spot = self.desk.spot(*place or ())
            self.spots[place] = self.desk.spot(*place or ()) if spot.late else spot         # a program that was too slow is asked once more
        return self.spots[place]

    def keyboard(self):
        return self.at(None)

    def panes(self):
        if self.list is None:
            self.list = self.desk.shot(longest=0).panes
        return self.list

    def view(self, spot, element=None):
        """(the whole window as a View, the control in it, whether that is all of it). A window that cannot be read is a view with this control
        alone."""
        window, element = spot.pane.window, element or spot.element
        if window.id not in self.views:
            try:
                view = page.tidy(self.desk.look(window=window.id))
                self.views[window.id] = view if view.front and view.front.id == window.id else None
            except Trouble:
                self.views[window.id] = None
        view = self.views[window.id]
        if view is None:
            return View(1, window, [window], [element] if element else []), element, False
        if element:
            same = next((e for e in view.elements if e.key == element.key), None) or next(
                (e for e in view.elements if (e.role, e.name) == (element.role, element.name) and _inside(spot.at, e.box, 2)), None)
            if same:
                element = replace(same, name=element.name, role=element.role, states=same.states | element.states, value=same.value or element.value)
                view = replace(view, elements=[element if e.key == same.key else e for e in view.elements])
            else:
                view = replace(view, elements=[*view.elements, element])
        return view, element, not view.cut


def _inside(place, box, more=0):
    return bool(place) and box[0] - more <= place[0] < box[0] + box[2] + more and box[1] - more <= place[1] < box[1] + box[3] + more


def _drawn(spot):
    """Whether the program says nothing about what is there: a sheet, a game, another computer. To ask it again would tell nothing more."""
    return spot.element is None or spot.element.role == "canvas"


def _nameless(spot):
    """Whether it is a picture about which the program says nothing. Browsers call the canvas of a game so; the icon of a button may be one too, so
    this counts only from one place of it to another place of the same."""
    return spot.element is not None and spot.element.role == "image" and not spot.element.name.strip()


def _unreadable(name):
    return any(c.isalpha() and "LATIN" not in unicodedata.name(c, "") for c in name)


def _title(window):
    return page.title(window)[:80] or window.app or "?"


def pasteboard():
    """The text of the clipboard, or None when it cannot be read. It stays on this computer and is judged like something typed."""
    if sys.platform != "win32":
        for command in (["wl-paste", "-n"], ["xclip", "-selection", "clipboard", "-o"], ["xsel", "--clipboard", "--output"]):
            if which(command[0]):
                try:
                    done = subprocess.run(command, capture_output=True, timeout=2)
                    return done.stdout.decode("utf-8", "replace") if not done.returncode else None
                except (OSError, subprocess.TimeoutExpired):
                    return None
        return None
    user, kernel = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    user.OpenClipboard.argtypes, user.GetClipboardData.argtypes, user.GetClipboardData.restype = [ctypes.c_void_p], [ctypes.c_uint], ctypes.c_void_p
    kernel.GlobalLock.argtypes = kernel.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel.GlobalLock.restype = ctypes.c_void_p
    for _ in range(10):                 # another program may be using it at this moment
        if user.OpenClipboard(None):
            break
        time.sleep(0.02)
    else:
        return None
    try:
        block = user.GetClipboardData(13)
        there = block and kernel.GlobalLock(block)
        if not there:
            return None
        try:
            return ctypes.wstring_at(there)
        finally:
            kernel.GlobalUnlock(block)
    finally:
        user.CloseClipboard()


# What is asked -------------------------------------------------------------------------------------------------------------

@dataclass
class Deed:
    """Something that may need the owner's yes, as the question shows it."""
    why: str
    window: Window | None = None
    label: str = ""                 # the words on the control, or the keys
    sentence: str = "may press"
    parts: dict = field(default_factory=dict)       # for the sentence
    detail: str = ""
    sure: str = "clear"             # clear: the program says it; doubtful; declared: the model says it
    to: str = ""                    # who gets it
    text: str = ""                  # what is sent, run or removed
    owner: str = ""                 # the id of the window that this one, a dialog, belongs to

    @property
    def spoken_yes(self):
        """Whether a bare spoken “yes” is enough; see guard.Verdict. A closed window comes back with a word, and its program asks about its work
        itself."""
        return self.why in rules.SPOKEN or self.why == "close"

    @property
    def answers(self):
        many = self.why in MANY and (self.window or self.why == "over") or self.why in LASTING
        return ("yes", "always", "no") if many else ("yes", "no")

    def same(self, other):
        """Whether a question about this one was one about the other, too."""
        if GROUP.get(self.why, self.why) != GROUP.get(other.why, other.why) or self._home() != other._home() or self.to != other.to:
            return False
        if bool(self.detail or self.text) != bool(other.detail or other.text):
            return False
        if self.label != other.label and not (self.sentence == other.sentence and self.sentence in ("may send to", "may send")):
            return False                # the enter key and the button send the same message
        a, b = (Verdict("ask", "", "", f"{deed.text}\n{deed.detail}") for deed in (self, other))
        return a.shows(b, again=True)

    def _home(self):
        return self.window.id if self.window else ""

    def like(self, other):
        """Whether “all of these” about this one holds for the other."""
        if self.why != other.why or not self.window or not other.window:
            return self.why == other.why == "over" and not self.window and not other.window         # files, by the hands of an ability
        if self.why == "close":
            return bool(self.window.app) and self.window.app == other.window.app
        return self.window.id == other.window.id and (self.why not in ("send", "publish") or self.to == other.to)


@dataclass
class Yes:
    deed: Deed
    until: float
    always: bool = False
    used: float = 0.0


@dataclass
class Pass:
    """What may go. With `ok`, `events` are to be played with `keys_to` and `over`, then sent() is told what was sent, and then `rest` is checked,
    which is what could not be judged yet: a menu that opens, the place the keyboard goes to. Without `ok` nothing may go, and `text` tells the model
    why. A text can be cut in two; its second half is then the first event of `rest`. So what is over of the given events is their number less that of
    `rest`."""
    ok: bool
    text: str = ""
    events: list = field(default_factory=list)
    rest: list = field(default_factory=list)
    keys_to: str = ""
    over: list = field(default_factory=list)        # (number of the event from 0, id of the window, name of the control or "")
    asked: bool = False                             # the owner was asked: that took its time, and the screen may be another one
    acts: list = field(default_factory=list, repr=False)
    yes: Yes | None = field(default=None, repr=False)


# The brake -----------------------------------------------------------------------------------------------------------------

LOOK = "Take a new picture before you go on."
SAY_RISK = ("Do the same again and say with risk what it does: send, pay, delete, publish or install, or none when you have looked and it does "
            "none of this.")


class Brake:
    """One for the whole call. check(), opens(), closes() and may() are called one at a time, under the lock of the toolbox; begin() and more() may
    come from another thread at any moment. While the owner is asked, `asking` is what about: whoever hears the answer reads there whether a bare
    “yes” is enough."""

    def __init__(self, desk, guard, owner, stop, store=None, record=None, clock=time.monotonic):
        self.desk, self.guard, self.owner, self.stop, self.store, self.record, self.clock = desk, guard, owner, stop, store, record, clock
        self.lock, self.asking, self.refusal = threading.Lock(), None, ""
        self.say, self.orders, self.turn, self.clipboard = Speech(lang="en"), Orders(), 0, pasteboard
        self.shot = self.at = self.sight = None
        self.slow = set()                                       # windows that take long to read
        self._forget()
        self.guard.begin("")

    @property
    def auto(self):
        return bool(self.store) and self.store["auto"] == "yes"

    # The words of the owner --------------------------------------------------------------------------------------------

    def begin(self, said):
        """A new request, in the owner's own words as they were heard. Every yes from before is over, and what is open now was open before it."""
        with self.lock:
            self.orders, self.turn, self.say = Orders(said), self.turn + 1, Speech(str(said), before="hola" if self.say.lang == "es" else "hello")
            self._forget()
        self.guard.begin(str(said))
        try:
            self.before = {pane.window.id: plain(pane.window.title) for pane in self.desk.shot(longest=0).panes}
        except Exception:
            pass                    # None: nobody knows, so everything counts as open before

    def more(self, said):
        """What they said since. A yes that was not used yet is over, and so is a no: about both they are asked again if it comes to that."""
        with self.lock:
            self.orders.add(said)
            self.turn += 1
            self.noes = []
            self.yeses = [yes for yes in self.yeses if yes.used or yes.always and self.orders.said(yes.deed.why) != "no"]
        self.guard.request += " " + plain(said)

    def agreed(self, said):
        """The words of a yes. “Yes, and don't save” also answers what the program asks next. Nothing else in them orders more than the question
        said."""
        if leaves_unsaved(said):
            with self.lock:
                self.orders.add("don't save")

    def _forget(self):
        self.before, self.yeses, self.noes = None, [], []       # {window: its title} at the beginning; what was allowed and what was refused since
        self.doubted, self.settled = set(), set()               # what the model was asked back about; what it answered with “none”, or is fine
        self.sheets, self.mutes = {}, {}                        # by window and title: what is known about places that a program draws
        self.pages = {}                                         # by window: the pages it had before anything was done in it
        self.dropped = set()                                    # the windows whose unsaved work may go, by an order that named none
        self.typed, self.wrote, self.lines = {}, {}, {}         # by window: what may not be sent yet; all that was typed; the line of a terminal
        self.blindly, self.marked = set(), None                 # typed where no program says what is there; ctrl+a
        self.place = None                                       # the window and the place that this request pressed last: see _guessed
        self.films = self.prompts = False                       # this request itself started a recording; the last line may ask for a password next
        self._news()

    def _news(self):
        # since the last picture: the windows that something was sent to; the menu of the system was opened
        self.acted, self.called = set(), False

    @contextmanager
    def elsewhere(self, desk):
        """Until the end of this, check() and sent() are about another desk: one window alone, for work behind the owner's windows. The rules, the
        questions, the answers and what was typed in which window are the same ones. Only what belongs to a picture and to the pointer is kept apart,
        in desk.mind, so that the work in front finds its own again."""
        known = self.typed                      # another one as soon as a new request begins
        front = {name: getattr(self, name) for name in ("desk", "shot", "at", "sight", "acted", "called", "place", "marked")}
        mind = desk.mind if desk.mind.get("typed") is known else {"shot": None, "at": None, "acted": set(), "called": False, "place": None,
                                                                  "marked": None}
        for name, value in mind.items():
            if name != "typed":
                setattr(self, name, value)
        self.desk = desk
        try:
            yield self
        finally:
            desk.mind = {**{name: getattr(self, name) for name in front if name not in ("desk", "sight")}, "typed": known}
            begun = self.typed is not known
            for name, value in front.items():
                if not begun or name in ("desk", "sight"):
                    setattr(self, name, value)
            if begun:                           # begin() asked this desk what is open, and that is only one window: so nobody knows
                self.shot = self.at = self.before = None
                self._news()
                self.place = self.marked = None

    # The door ----------------------------------------------------------------------------------------------------------

    def check(self, events, shot, means="", risk=""):
        """A Pass for the events of `play`, with places of the desktop. `shot` is the picture that the model has seen, `means` what it says it presses
        and `risk` what it says that does. An error in here is a refusal. Only the owner's stop comes out as Stopped."""
        began, seen = self.clock(), []
        try:
            passed = self._check(list(events), shot, clean(means)[:200], str(risk or ""), seen)
        except Stopped:
            raise
        except No as no:
            passed, reason = Pass(False, str(no)), no.why
            if reason == "password":
                self._hide(events)
        except Trouble as trouble:
            passed, reason = Pass(False, f"{trouble} {LOOK}"), "desk"
        except Exception as error:
            reason = f"{type(error).__name__}: {str(error)[:200]}"
            passed = Pass(False, f"What lies there could not be judged, so nothing was sent. {LOOK}")
        self._note("check", ok=passed.ok, why="" if passed.ok else reason, lands=[act.line() for act in seen], means=means, risk=risk,
            asked=passed.asked,
                   sent=len(passed.events), left=len(passed.rest), seconds=round(self.clock() - began, 3))
        return passed

    def _check(self, events, shot, means, risk, seen):
        if risk not in ("", *RISKS):
            raise No(f"risk is one of {', '.join(RISKS)}. Nothing was sent.", "malformed")
        if not events:
            return Pass(True)
        if all(event and event[0] == "wait" for event in events):
            return Pass(True, "", tidied(events))           # that touches nothing, so it needs no picture
        if not shot or not shot.panes:
            raise No("There is no picture yet that this could belong to. Take one first.", "no picture")
        if shot is not self.shot:
            self.shot, self.at = shot, shot.pointer or self.at
            self._news()
        parts, source = pieces(events := tidied(events))
        lot, sight = groups(parts, self.at), Sight(self.desk)
        self.sight = sight
        does = lambda act: act.kind in ("press", "drag") or act.kind == "key" and not self._wanders(act)
        acting = [n for n, group in enumerate(lot) if any(map(does, group.acts))]
        heavy = acting[-1] if acting else max((n for n, group in enumerate(lot) if group.acts), default=0)     # what `means` and `risk` are about
        taken, acts, base, yes, asked = 0, [], None, None, False
        for n, group in enumerate(lot):
            if group.acts:
                if acts and not self._joins(base, group, sight):
                    break
                told, doubted = (means, risk) if n == heavy else ("", "none" if risk == "none" else ""), set(self.doubted)
                try:
                    deed = self._judge(group, sight, told, acts)
                except No:
                    if acts:
                        self.doubted = doubted      # the model has not heard of this doubt
                        break           # what stands before it goes, and then this is judged by the screen as it is then
                    raise
                if deed and self._asks(deed):
                    if yes and yes.deed.why == "sign" and deed.same(yes.deed):
                        pass            # a name is written in several strokes
                    elif acts:
                        break
                    else:
                        yes = self._allowed(deed)
                        if not yes:
                            yes, asked = self._ask(deed, group.acts), True
                            self.sight = sight = Sight(self.desk)
                            try:
                                again = self._judge(group, sight, told, acts)       # the yes was for what the question showed
                            except No as no:
                                raise No(f"The owner said yes, and meanwhile it changed: {no} The yes holds for one minute.", "changed") from None
                            if not again or not again.same(deed):
                                raise No(f"The owner said yes, but meanwhile something else stands there. {LOOK} The yes holds for one minute, "
                                         "if it is the same thing again.", "changed")
                seen += group.acts
                acts += group.acts
                base = self._base(group.acts[-1], base)
            taken = n + 1
            if yes and yes.deed.why != "sign":
                break
        self._pages(acts, sight)
        end = lot[taken - 1].last + 1
        return self._passed(parts, source, end, acts, sight, yes, asked)

    def _passed(self, parts, source, end, acts, sight, yes, asked):
        """The Pass for the first pieces, with the texts put together again."""
        def joined(some, where):
            made, places, last = [], [], None
            for part, number in zip(some, where):
                if part[0] == "text" and number == last:
                    made[-1] = ["text", made[-1][1] + part[1]]
                else:
                    made.append(part)
                places.append(len(made) - 1)
                last = number
            return made, places
        events, places = joined(parts[:end], source[:end])
        rest, _ = joined(parts[end:], source[end:])
        over, keys = [], any(event[0] in ("press", "text") for event in events)
        for act in acts:
            if act.kind in ("press", "drag", "wheel"):
                element = act.spot.element
                name = element.name if element and (yes or act.times > 1 or act.kind == "press" and any(
                    other is not act and other.kind == "press" and other.spot.element and other.spot.element.key == element.key
                    for other in acts)) else ""
                over.append((places[act.first], act.spot.pane.window.id, name if not _drawn(act.spot) else ""))
                if act.moved and act.kind != "wheel":
                    over.append((places[act.last], (act.drop or act.spot).pane.window.id, ""))
            act.first, act.last = places[act.first], places[act.last]
        to = ""
        if keys:
            keyed = next((act for act in acts if act.kind in ("key", "text")), None)
            to = (keyed.spot if keyed and keyed.spot else self._focus(Landing("key", 0, 0), sight, ())).pane.window.id
        return Pass(True, "", events, rest, to, sorted(over), asked, acts, yes)

    def _joins(self, base, group, sight):
        """Whether these can be judged by the screen as it is, although others are sent before them. One series on a sheet or in a game is one breath:
        to look in between would tell nothing and take its times apart."""
        kind, before = base
        acts = group.acts
        mouse = [act for act in acts if act.kind in ("press", "drag", "wheel")]
        if kind == "drawn":
            here = before.spot.pane.window.id
            return all(act.at and self._same_sheet(sight.at(act.at), here)
                       and (not act.moved or not act.to or self._same_sheet(sight.at(act.to), here))
                       for act in mouse) and not any(self._goes_away(act) for act in acts)
        if kind == "picture":           # a game inside a picture without a name: to look at the same picture again would tell nothing more
            element = before.spot.element
            return bool(mouse) and mouse == acts and all(act.button in ("left", "right", "middle") and act.at and all(
                (spot := sight.at(at)).pane and spot.pane.window.id == before.spot.pane.window.id and spot.element
                and (spot.element.key, spot.element.box) == (element.key, element.box) for at in filter(None, (act.at, act.moved and act.to)))
                for act in mouse)
        if kind == "same":
            return len(acts) == 1 == len(mouse) and acts[0].kind == "press" and not acts[0].moved and acts[0].button == before.button \
                and bool(acts[0].at) and math.dist(acts[0].at, before.at) <= NEAR
        if kind == "wheel":
            return all(act.kind == "wheel" or act.kind == "text" or self._wanders(act) for act in acts)
        if kind == "writes":
            return not mouse
        return kind == "wanders" and not mouse and all(self._wanders(act) for act in acts)

    @staticmethod
    def _same_sheet(spot, window):
        return bool(spot.pane) and spot.pane.window.id == window and _drawn(spot)

    @staticmethod
    def _goes_away(act):
        return act.kind == "key" and bool(LEAVES_WINDOW & set(act.keys)) and set(act.keys) != {"alt"}

    @staticmethod
    def _wanders(act):
        """Whether these keys do nothing wherever they land."""
        keys = set(act.keys)
        return act.kind == "key" and bool(
            keys & WANDER and keys <= WANDER | {"shift", "ctrl"} or len(keys) == 1 and keys & {"ctrl", "shift", "altgr"})

    def _base(self, act, base):
        """What is known about the screen after this one."""
        if act.kind == "wheel":
            return base if base and base[0] == "drawn" else ("wheel", act)
        if (_drawn(act.spot) and act.button in ("left", "right", "middle") and not self._goes_away(act)
                and act.spot.pane.kind in ("window", "desktop")):
            return "drawn", act
        if act.kind in ("press", "drag") and _nameless(act.spot) and act.button in ("left", "right", "middle") and act.spot.pane.kind == "window":
            return "picture", act
        if act.kind == "press":
            return ("same" if act.button == "left" and not act.moved else "changed"), act
        if act.kind == "drag":
            return "changed", act
        role, keys = act.spot.element.role if act.spot.element else "", set(act.keys)
        inside = role in ("document", "text area", "cell", "terminal") or role == "field"
        if act.kind == "text" and inside:
            return "writes", act
        if self._wanders(act):
            still = inside and "tab" not in keys and "escape" not in keys or base and base[0] == "drawn"
            return (base if base and base[0] == "drawn" else ("writes", act)) if still else ("wanders", act)
        # After enter a field may be gone, and a program in a terminal may ask for a password.
        stays = inside and (keys in STAYS or len(keys - {"shift"}) == 1 and len(max(keys - {"shift"}, key=len)) == 1)
        if "enter" in keys and (role == "field" or role == "terminal" and self.prompts):
            stays = False
        return ("writes" if stays else "changed"), act

    # What it meets -----------------------------------------------------------------------------------------------------

    def _judge(self, group, sight, told, before):
        """The gravest Deed of a group, or None when nothing in it matters. Raises No."""
        deeds, changed = [], None
        for act in group.acts:
            if act.kind in ("press", "drag", "wheel"):
                if changed and act.kind != "wheel" and not (act.times > 1 or math.dist(act.at, changed.at) <= NEAR):
                    raise No("While a key is held, only things that stay as they are can be pressed one after the other: rows, cells, files, places "
                             "on a sheet. Do the "
                             "others in separate steps.", "held")
                act.deed = self._pointed(act, sight, told, before)
                element = act.spot.element
                if act.kind == "press" and element and element.role in ("button", "menu", "menu item", "choice", "tab", "link"):
                    changed = act
            else:
                act.deed = self._typed(act, sight, told, before) if act.kind == "text" else self._keyed(act, sight, told, before)
            act.deed = self._unsaved(act.deed)
            deeds.append(act.deed)
        return min(filter(None, deeds), key=lambda deed: ORDER.index(deed.why) if deed.why in ORDER else len(ORDER), default=None)

    def _seen(self, pane, at):
        """Raises No unless this window lies there in the picture as well, or our own act has just opened it as a menu."""
        now, shown = pane.window, [pane for pane in self.shot.panes if pane.kind != "ours" and not pane.away]
        tops = {next((p.window.id for p in shown if _inside(at, p.window.box, more)), "") for more in (0, 2, -2)}
        if now.id in tops or self.acted and pane.kind == "menu":
            return
        top = next((p for p in shown if _inside(at, p.window.box)), None)
        # A window that lets every press through lies there now as it did in the picture: then nothing has moved.
        lies = next((p for p in Sight(self.desk).panes() if p.kind != "ours" and not p.away and _inside(at, p.window.box)), None)
        if top and lies and lies.window.id == top.window.id and any(p.window.id == now.id for p in shown):
            return
        was = self._called(top) if top else "nothing"
        raise No(f"{self._called(pane)} lies at {self._where(at)} now, and in your picture it is {was[0].lower() + was[1:]}. {LOOK}", "moved")

    def _fine(self, pane, at=None):
        """Raises No for a window that is not to be touched."""
        if pane is None:
            raise No(f"There is no window at {self._where(at)}." if at else f"No window has the keyboard. Press into the one that you mean. {LOOK}",
                "nothing")
        if pane.kind in ("ours", "terminal"):
            raise No("This is Air's own window. What is asked there only the owner answers. Work in the other windows.", "ours")
        if pane.private:
            raise No("This window is left alone, because the owner wants it so or because it keeps passwords. It cannot be read or used. Go on "
                     "without it, and tell them if that is a problem.",
                     "private")
        if pane.higher:
            raise No(f"{self._called(pane)} runs with higher rights than Air, so the system ignores what is sent to it. Tell the owner what they "
                     f"have to press there.",
                     "higher")

    @staticmethod
    def _called(pane):
        name = {"taskbar": "The taskbar", "desktop": "The desktop", "menu": "A menu"}.get(pane.kind)
        return name or ("A private window" if pane.private else f"The window {quoted(_title(pane.window))}")

    def _where(self, at):
        """A place in the numbers that the model knows."""
        place = self.shot and self.shot.size[0] and self.shot.of_picture(*at) if at else None
        return f"{place[0]}, {place[1]}" if place else "this place"

    def _focus(self, act, sight, before):
        """What has the keyboard, in a window that the model knows of."""
        spot = act.spot = sight.keyboard()
        self._fine(spot.pane)
        window, shown = spot.pane.window, {pane.window.id: pane.window for pane in self.shot.panes}
        ours = self.acted and (window.id in shown or spot.pane.kind == "menu" or self.called or spot.pane.owner in self.acted
                               or window.app and window.app in {shown[id_].app for id_ in self.acted if id_ in shown})
        if (window.id == self.shot.front or ours or not self.shot.front and window.id in shown
                or spot.pane.kind == "menu" and spot.pane.owner == self.shot.front):
            if not spot.element or spot.element.role not in (*PRESSABLE, *WRITABLE, "canvas", "password"):
                spot = act.spot = self._guessed(act, spot, sight, before)
            return spot
        front = shown.get(self.shot.front)
        was = f", and in your picture it is {quoted(_title(front))}" if front else ""
        raise No(f"{self._called(spot.pane)} has the keyboard now{was}. {LOOK}", "moved")

    def _guessed(self, act, spot, sight, before):
        """Many programs do not tell what has the keyboard. Then it is most likely where this request pressed last in that window, unless a key has
        moved it on since."""
        window, place = spot.pane.window, self.place
        for one in before:
            place = self._after(one, place)
        act.hidden, nothing = "unknown", replace(spot, element=None)
        if not place or place[0] != window.id:
            return nothing
        if not place[1]:
            act.hidden = "moved"
            return nothing
        there = sight.at(place[1])
        if not there.pane or there.pane.window.id != window.id or there.late:
            return nothing
        here = Where(View(1, window, [window], []))
        if not there.element and not (here.files or here.mail or here.known):
            act.hidden = "guessed"
            return replace(spot, element=Element("", "canvas", ""))         # it draws itself there, and so it is judged as a sheet
        if there.element and there.element.role in (*PRESSABLE, *WRITABLE, "canvas", "password"):
            act.hidden = "guessed"
            return replace(spot, element=there.element, late=False)
        return nothing

    @staticmethod
    def _after(act, place):
        """Where the keyboard most likely is after this one: (window, place), without a place when a key has moved it on, or None."""
        if not act.spot or not act.spot.pane:
            return None
        window, keys = act.spot.pane.window.id, set(act.keys)
        if act.spot.element and act.spot.element.role == "cell" and "tab" in keys:
            return place                        # the next cell
        if act.kind in ("press", "drag"):
            return (window, act.at) if act.kind == "press" and act.button == "left" else None
        if act.kind != "key" or keys in STAYS or len(keys - {"shift"}) == 1 and len(max(keys - {"shift"}, key=len)) == 1:
            return place
        if keys <= {"shift", "ctrl", "up", "down", "left", "right", "home", "end", "pageup", "pagedown"}:
            return place
        return (window, None) if keys & {"tab", "alt"} else None

    def _late(self, spot, what):
        """The refusal when a program does not answer. That is not “nothing there”."""
        return No(f"{self._called(spot.pane)} does not answer just now, so nobody knows {what}. Nothing was sent. Wait a little and do the same "
                  "again in a moment.", "late")

    # The pointer -------------------------------------------------------------------------------------------------------

    def _pointed(self, act, sight, told, before):
        if not act.at:
            raise No("It is not known where the pointer is. Say the place.", "nowhere")
        spot = act.spot = sight.at(act.at)
        self._fine(spot.pane, act.at)
        self._seen(spot.pane, act.at)
        if act.kind == "wheel":
            return None
        if spot.late and act.button == "left":
            window = spot.pane.window
            here = Where(View(1, window, [window], []))
            if here.known or here.mail or here.trades or self._pressable(sight.view(spot)[0], window):
                raise self._late(spot, "what lies there")
        if act.moved and act.to:
            drop = act.drop = sight.at(act.to)
            if drop.pane is None or math.dist(act.at, act.to) > STROKE:
                self._fine(drop.pane, act.to)
            alike = drop.pane and drop.pane.window.id == spot.pane.window.id and (
                math.dist(act.at, act.to) <= STROKE or drop.element and spot.element and drop.element.key == spot.element.key and not _drawn(spot))
            if not alike:
                act.kind = "drag"
                return self._dragged(act, sight, told)
        if act.button in ("back", "forward"):
            return None
        self._named(spot, sight, told[0])
        element = spot.element
        if act.button == "right":
            if self._terminal(spot):
                return self._pasted(act, spot, before)
            window = spot.pane.window
            remote = Where(View(1, window, [window], [])).blind(element)
            return Deed("remote", window, "sheet", "may press", {"what": self.say("brake this place"), "title": _title(window)}) if remote else None
        if act.button == "middle":
            self._recording(spot, sight, told[0])
            if self._terminal(spot):
                return self._pasted(act, spot, before) if sys.platform != "win32" else None
            if element and (element.role == "tab" or CLOSE.fullmatch(rules._label(element.name))):
                return self._closing(spot.pane, element.name if element.role == "tab" else element.place, one=True)
            return None
        return self._pressed(spot, act, sight, told, before)

    def _named(self, spot, sight, means):
        """Raises No when something else lies there than the model says that it presses, once: the same press again goes through. To press and tell
        it afterwards would be too late for a “Delete”, and one question more costs a few seconds. Whatever is not clear goes without a word."""
        element, window = spot.element, spot.pane.window
        if not names.strange(means, element):
            return
        key = "name", window.id, element.name, plain(means)
        if key in self.doubted or key in self.settled:
            return
        around = []
        if window.id in sight.views or window.id not in self.slow:
            began = self.clock()
            left, top, width, height = window.box
            around = [e for e in sight.view(spot)[0].elements if _inside(e.centre, (left, top, width, height))]        # the rest is scrolled away
            if self.clock() - began > SLOW:
                self.slow.add(window.id)
        better = names.other(means, element, spot.at, around)
        if better is None:
            self.settled.add(key)
            return
        self.doubted.add(key)
        there = ""
        if better:
            top = next((pane for pane in self.shot.panes if not pane.away and _inside(better.centre, pane.window.box)), None)
            if top and top.window.id == window.id and _inside(better.centre, self.shot.area):
                there = f" {quoted(better.name)} lies at {self._where(better.centre)}."
        raise No(f"At {self._where(spot.at)} lies {element.called()} and not {quoted(means)}, so it was not pressed.{there} If you mean "
                 f"{quoted(element.name)}, do the same again.", "name")

    def _pressed(self, spot, act, sight, told, before):
        """A press with the left button, or the key that presses what has the keyboard."""
        self._recording(spot, sight, told[0])
        element, pane = spot.element, spot.pane
        window, (means, risk) = pane.window, told
        label = rules._label(element.name) if element and element.role != "canvas" else ""
        if element and element.role == "password":
            return None                         # to put the keyboard there is a help for the owner, who types it
        if shuts := self._shuts(spot, label, means):
            return self._closing(self._parent(pane), element.place if shuts == "page" and pane.kind == "window" else "", shuts == "page",
                                 element.name if element else "")
        declared = self._declared(window, means or (element.name if label else ""), risk)
        if not label:
            if deed := declared or self._by_words(window, means, risk):
                return deed
            if _drawn(spot):
                return self._on_sheet(spot, sight, means, risk, before)
        if element.role in WRITABLE and element.role != "cell" or element.role == "terminal":
            return None
        # An image or an entry of a list has a name, and only a button says what it does: “Discard pile”, “Kill the enemy”.
        judged = replace(element, role="list item") if element.role in ("image", "cell") and not self._commands(element, label) else element
        typed = self._unsent(window, before)
        verdict = self.guard.judge("press", View(1, window, [window], [judged]), judged, "", typed)
        view, whole = None, False
        if verdict.level != "free" or self._depends(judged, label, pane):
            view, judged, whole = sight.view(spot, judged)
            verdict = self.guard.judge("press", view, judged, "", typed)
        if act.times > 1 and verdict.level == "free":
            view, judged, whole = sight.view(spot, judged)
            verdict = self.guard.judge("open", view, judged)
            if verdict.why == "run" and re.search(r"(?i)\bsetup\b|install|\.msi\b", element.name):
                return self._deed("install", spot, view, element, verdict)
        elif act.times > 1 and verdict.why in ALWAYS:
            raise No(f"{quoted(element.name)} does something that cannot be taken back. Press it once and not {act.times} times.", "twice")
        return self._weighed(verdict, spot, element, label, view, whole, typed, risk, declared)

    def _depends(self, element, label, pane):
        """Whether the window has to be read to know what this does: “OK”, a sign without a name, a small window that asks something."""
        role = element.role
        if not label or _unreadable(element.name):
            return role in DOING
        parts = [part for part in JOINED.split(label) if part]
        if any(form.fullmatch(part) for part in parts for form in (rules.NEUTRAL, rules.ONWARD, rules.NO)) or rules.LEAVES.match(label):
            return role in DOING
        width, height = pane.window.box[2:]
        return role == "button" and (bool(pane.owner) or 0 < width * height < 500_000) and not rules.SHOWS_FIRST.match(label)

    @staticmethod
    def _commands(element, label):
        """Whether a picture is a button all the same: “Send message”, “Buy now”. Its first word is a deed with one meaning."""
        first = label.split(" ")[0]
        return (element.role == "image" and len(label.split()) < 4 and not WEAK.match(label)
                and any(forms[0].fullmatch(first) for forms in ASKS.values()))

    def _left(self, verdict, pane):
        """Raises No for what the old rules leave to the owner."""
        if verdict.level == "never":
            raise No({"system": f"{self._called(pane)} is a question of the system itself. Only the owner answers it: tell them what it asks.",
                      "human": "This wants to know whether a person is there. That part is the owner's: tell them.",
                      "recording": "This would end or change a recording of the owner. They did not speak of it, so leave it alone."}.get(
                verdict.why, "This is left to the owner. Tell them."), verdict.why)

    def _weighed(self, verdict, spot, element, label, view, whole, typed, risk, declared):
        """What the words of the program and of the model amount to together."""
        pane, name = spot.pane, plain(element.name)
        window = pane.window
        self._left(verdict, pane)
        why = verdict.why if verdict.level == "ask" else ""
        here = Where(view) if view else None
        if why == "delete" and rules.SURE.fullmatch(label) and any(MONEY.search(line) for line in here.said(element)):
            why = "pay"                     # “Total: 340 dollars. Proceed”
        foreign = next((kind for kind, form in FOREIGN.items() if form.search(name)), "") if element.role in DOING else ""
        if STEERS.search(element.name):
            why = "delete"                  # it does not say what it seems to say, and the worst is what it hides
        elif foreign:
            why = foreign
        elif why == "allow" and _unreadable(element.name) and not declared:
            if whole and any(MONEY.search(plain(e.name)) for e in here.inside):
                why = "pay"
            elif whole and here.filled or self._doubt("words", window, name, risk, f"Nobody here can read what stands on {quoted(element.name)} at "
                                                      f"{self._where(spot.at)}."):
                why = "send"
            else:
                return None
        if why == "account" and re.search(r"deactivat|desactiv", label):
            why = "delete"
        if why == "account" and rules.LEAVING.search(label) and (pane.kind != "window" or here and here.launcher):
            why = "power"
        if why == "allow" and (INSTALLS.search(label) or rules.PROTECTS.search(label) or any(INSTALLS.search(line) for line in (
                here.said(element) if here and rules.NEUTRAL.fullmatch(label) else ()))):
            why = "install"
        if why in ("pay", "send", "delete", "power") and not foreign and not verdict.named and not STEERS.search(element.name):
            plays = why == "pay" and here and self._plays(here)
            screen_key = element.name.strip() == "⌫"            # of a keyboard on the screen
            strength = "word" if plays or screen_key else self._strength(label, element.name, why)
            if strength != "clear" and (plays or not self._supported(why, here, whole, label, typed, pane)):
                harmless = whole and why in ("delete", "power") and not GRAVE.match(label)
                if strength == "phrase" or harmless or OPENS.fullmatch(label) and not here.pages:
                    why = ""                    # “Discard pile”, and “Reset” where nothing in the whole window could be lost
                elif not declared and not self._doubt(why, window, label, risk,
                        f"{quoted(element.name)} at {self._where(spot.at)} can mean two things, and nothing in "
                                                      f"{quoted(_title(window))} tells which."):
                    why = ""
        if declared and (not why or why in LIGHT or why in UNLESS):
            return declared
        if not why and whole and pane.kind == "window" and self._mumbles(here, element, label):
            seen = f"{quoted(_title(window))} asks something, and only you can see what: its program does not tell the words."
            why = "delete" if self._doubt("asks", window, label, risk, seen) else ""
        return self._deed(why, spot, view, element, verdict) if why else None

    @staticmethod
    def _plays(here):
        """Whether all the money in a window is what somebody has in a game. A page can sell real gold."""
        texts = [plain(f"{e.name} {e.value}").strip() for e in here.inside]
        money = [text for text in texts if MONEY.search(text)]
        return bool(money) and not (here.browser or here.trades) and all(map(PURSE.fullmatch, money)) and not any(map(rules.CARD.search, texts))

    @staticmethod
    def _mumbles(here, element, label):
        """Whether this says yes to a question that the program keeps to itself: a “Yes” beside a “No”, and not one word around them."""
        others = [e for e in here.inside if e.key != element.key and (e.name or e.value)]
        return bool(element.role == "button" and AGREES.fullmatch(label) and all(e.role == "button" for e in others)
                    and any(rules.NO.fullmatch(rules._label(e.name)) for e in others))

    @staticmethod
    def _strength(label, written, why):
        """“clear” when the words can only mean that, “word” for a word with two meanings that stands alone, “phrase” for one of a longer name."""
        found = []
        for part in dict.fromkeys([*JOINED.split(label), *JOINED.split(rules._orders(label, written))]):
            here, alone = ASKS[why][0].search(part), ASKS[why][1].fullmatch(rules._bare(part))
            if not here and not alone:
                continue
            sends = SENDS.match(part) and len(words(part)) > 1
            if here and not WEAK.match(here.group()) and not sends or not here and PLAIN.fullmatch(rules._bare(part)):
                return "clear"
            rest = [word for word in words(part)[1:] if word not in rules.FILLER and word not in ("over", "back", "out", "up", "cero", "nuevo", "de")]
            if THINGS.search(part):
                return "clear"
            found.append("phrase" if rest and not (here and SENDS.match(here.group())) else "word")
        return min(found, key=("word", "phrase").index) if found else "clear"        # the sentences of the window said it, and not the name

    @staticmethod
    def _supported(why, here, whole, label, typed, pane):
        """Whether something else in the window speaks for the grave meaning of a word that has two."""
        if not here:
            return False
        texts = [plain(f"{e.name} {e.value}") for e in here.inside] + [here.title]
        if why == "pay":
            return bool(here.trades or rules.CARD.search(here.title) or any(
                MONEY.search(text) or any(unicodedata.category(c) == "Sc" for c in text)
                or re.search(r"\d\s?(?:kr|zl|kc|ft|lei|tl|din|rub|chf)\b", text) for text in texts))
        if why == "send":
            return bool(here.filled or here.writes or typed)
        lines = [line for line in here.said(None) if plain(line) != label]
        if why == "power":
            return bool(pane.kind in ("taskbar", "menu") and not pane.owner or here.launcher or here.files or not whole or any(
                COMPUTER.search(line) for line in [*lines, label]))
        lost = any(form.search(line) for line in lines for form in (rules.UNSAVED, rules.UNDONE, rules.LOST, rules.GONE, rules.SAYS["delete"]))
        return bool(lost or here.files or here.writes or here.filled or any(e.role in ("document", "text area") and e.value for e in here.elements))

    def _doubt(self, kind, window, label, risk, seen):
        """Something likely that nobody says. The model has looked at it, so it is asked back, once for the same thing in the same request. True when
        it said nothing even then: so the owner decides. False when it says that it is harmless."""
        key = kind, window.id, label
        if risk == "none":
            self.settled.add(key)
        if key in self.settled:
            return False
        if key in self.doubted:
            return True
        self.doubted.add(key)
        raise No(f"{seen} {SAY_RISK}", "doubt")

    def _declared(self, window, name, risk):
        if risk in ("", "none"):
            return None
        name = " ".join(name.split())[:80]
        return Deed(risk, window, rules._label(name), f"brake {risk}", {"what": quoted(name) if name else self.say("brake this place"),
            "title": _title(window)},
                    sure="declared", text=self.typed.get(window.id, "") if risk in ("send", "publish") else "")

    def _by_words(self, window, means, risk):
        """A place without a name, by what the model says that it is. It counts only when it says nothing but the deed: “the Send button”."""
        marked = re.search(r"[“\"'‘]([^”\"'’]+)[”\"'’]", means)
        name = " ".join(word for word in rules._label(marked[1] if marked else means).split() if word not in (
            "the", "a", "button", "icon", "sign", "key", "link", "el", "la", "boton", "icono", "de", "del", "blue", "green", "red", "azul", "verde",
            "rojo"))
        if not name:
            return None
        why = next((kind for kind, form in FOREIGN.items() if form.search(name)), "") or next(
            (kind for kind, forms in ASKS.items() if kind in ALWAYS and (forms[0].fullmatch(rules._bare(name))
            or forms[1].fullmatch(rules._bare(name)))), "")
        if not why:
            return None
        if self._strength(name, name, why) != "clear" and (why in ("delete", "power") and risk == "" or not self._doubt(
                why, window, name, risk, f"What you call {quoted(means)} can mean two things.")):
            return None
        return Deed(why, window, name, f"brake {why}" if why in RISKS else "may press", {"what": quoted(means, 80), "title": _title(window)},
            sure="declared",
                    text=self.typed.get(window.id, "") if why == "send" else "")

    def _on_sheet(self, spot, sight, means, risk, before):
        """A press or a stroke where the program says nothing about what is there."""
        window, title = spot.pane.window, _title(spot.pane.window)
        if window.id in self.blindly or any(one.kind == "text" and one.spot and _drawn(one.spot) for one in before):
            if self._doubt("send", window, "unsent", risk,
                    f"You have typed something into {quoted(title)}, and nobody but you sees whether this press sends it."):
                return Deed("send", window, "unsent", "brake sheet", {"title": title}, sure="doubtful", text=self._unsent(window, before))
        if spot.element is None:
            return None
        key = window.id, window.title
        if key not in self.sheets:
            view, element, _ = sight.view(spot)
            self.sheets[key] = self.guard.judge("draw", view, element)
        verdict = self.sheets[key]
        self._left(verdict, spot.pane)
        if verdict.level != "ask":
            return None
        if verdict.why in ("pay", "trade"):
            if not self._doubt("pay", window, plain(means)[:60] or "sheet", risk, f"In {quoted(title)} a press on a drawn place can cost money."):
                return None
            return Deed("pay", window, "sheet", "brake pay", {"what": quoted(means, 60) if means else self.say("brake this place"), "title": title},
                sure="doubtful")
        return Deed(verdict.why, window, "sheet", verdict.sentence, {"title": title}, verdict.detail)

    def _dragged(self, act, sight, told):
        """Start and end count. Within one sheet it is a stroke."""
        spot, drop, (means, risk) = act.spot, act.drop, told
        window, onto = spot.pane.window, drop.element
        if act.button != "left":
            return None
        self._recording(spot, sight, means)
        same = drop.pane.window.id == window.id
        if _drawn(spot) and same and _drawn(drop):
            return self._declared(window, means, risk) or self._by_words(window, means, risk) or self._on_sheet(spot, sight, means, risk, ())
        if spot.element and spot.element.role in ("menu", "menu item") and same:
            raise No("An entry of a menu cannot be judged before the menu is open. Press the menu, look, and press the entry.", "menu")
        name, into = plain(spot.element.name) if spot.element else "", plain(f"{onto.name}" if onto else "") or plain(drop.pane.window.title)
        parts = {"what": spot.element.called() if spot.element else self.say("brake this place"),
            "onto": quoted((onto.name if onto else "") or _title(drop.pane.window)),
                 "title": _title(window)}
        if rules.TRASH.search(into) and not (onto and onto.role in WRITABLE):
            return Deed("delete", window, f"{name} → {into}", "may drag", parts, text=spot.element.name if spot.element else "")
        if declared := self._declared(window, means or name, risk):
            return declared
        if spot.element and spot.element.role in ("slider", "button", "image", "text") and any(
                forms[0].search(name) for why, forms in ASKS.items() if why in ("pay", "sign", "delete", "send", "power")) and not WEAK.match(name):
            why = next(why for why, forms in ASKS.items() if forms[0].search(name))
            return Deed(why, window, name, "may drag", parts)           # “Slide to pay”
        if drop.pane.kind == "window" and spot.element and spot.element.role in ("list item", "tree item", "image", "cell"):
            there = Where(View(1, drop.pane.window, [drop.pane.window], [onto] if onto else []))
            if there.files or there.launcher or same and not there.known:
                return None
            seen = f"{quoted(spot.element.name)} would be dropped into {quoted(_title(drop.pane.window))}."
            if there.writes or there.known or there.browser or self._doubt("send", drop.pane.window, "drop", risk, seen):
                return Deed("send", drop.pane.window, name, "may drag", {**parts, "title": _title(drop.pane.window)}, text=spot.element.name)
        return None

    # Windows -----------------------------------------------------------------------------------------------------------

    def _parent(self, pane):
        """The window that a menu belongs to."""
        return next((p for p in self.shot.panes if p.window.id == pane.owner), pane) if pane.kind == "menu" and pane.owner else pane

    def _shuts(self, spot, label, means):
        """What a press here closes: a "window" by the × on its frame or “Exit” in its menu, a "page" of one, or "". The × of a hint closes
        neither."""
        element, pane, box = spot.element, spot.pane, spot.pane.window.box
        several = {"all", "other", "others", "todas", "otras"} & set(words(label))
        said = CLOSE.fullmatch(label) and ("page" if ONE_PAGE.search(label) and not several else "window")
        if pane.kind in ("menu", "taskbar") or element and element.role == "menu item":
            # The small pictures of the taskbar have an × as well. The one of a hint that came up by itself is only a button.
            shows = element.role in ("menu item", "list item") or pane.kind == "taskbar"
            return said or "" if shows else ""
        corner = 0 <= spot.at[1] - box[1] < 34 and 0 <= box[0] + box[2] - spot.at[0] < 46 if spot.at else False
        if not label:
            full = self.shot and tuple(box) == tuple(self.shot.area)
            here = corner and not full and pane.kind == "window" and (element is None or element.role in ("button", "group"))
            return "window" if here and (not means or CLOSE.search(plain(means))) else ""
        if element.role != "button":
            return ""
        top = 0 <= element.box[1] - box[1] < 60 and element.box[3] > 0
        if said and (corner and top or FRAME.search(plain(element.place))):
            return "window"
        if said and top and "web" not in element.states and (page.browser(pane.window) or said == "page" or ONE_PAGE.search(plain(element.place))):
            return "page"
        return "window" if QUITS.fullmatch(label) and not page.browser(pane.window) and not pane.owner else ""

    def _closing(self, pane, title="", one=False, label=""):
        """Closing a window, or `one` page of it. What came up during this request may go, and so may a dialog."""
        window = pane.window
        if self._films(pane) and not self._may_end_film():
            raise No("This would close a program that records. The owner did not speak of it, so leave it alone.", "recording")
        if pane.kind in ("menu", "taskbar"):                    # nobody says which window this is about
            return Deed("close", window, plain(label), "brake closes", {"what": quoted(label)})
        if pane.owner or self.before is not None and window.id not in self.before or one and self._our_page(window, title):
            return None
        name = title or _title(window)
        return Deed("close", window, plain(name), "brake close", {"title": name[:80]})

    def _our_page(self, window, title):
        """Whether a page of a window that was open before came up during this request."""
        known, shown = self.pages.get(window.id), plain(title or page.title(window))
        if known is not None:
            return bool(shown) and not any(shown.startswith(old) or old.startswith(shown) for old in known)
        return not page.browser(window) and not title and self.before is not None and plain(window.title) != self.before[window.id]

    def _pages(self, acts, sight):
        """Remembers which pages a window has before the first thing is done in it, so that later it is known which ones are the owner's."""
        for act in acts:
            window = act.spot.pane.window if act.spot and act.spot.pane else None
            if not window or window.id in self.pages or act.kind == "wheel" or not (page.browser(window) or window.id in sight.views):
                continue
            view, _, _ = sight.view(act.spot)
            if sight.views[window.id] is not None:
                tabs = [plain(e.name) for e in view.elements if e.role == "tab" and "web" not in e.states and e.name]
                self.pages[window.id] = tabs if tabs or not page.browser(window) else [plain(page.title(window))]
                if not self.pages[window.id]:
                    del self.pages[window.id]

    def _films(self, pane, sight=None):
        """Whether a window belongs to a program that records, by its title or its buttons."""
        if page.browser(pane.window):
            return False
        if any(RECORDER.fullmatch(part.strip()) for part in re.split(r"\s[-–—|•]\s", plain(pane.window.title))):
            return True
        if sight and (spot := next((s for s in sight.spots.values() if s.pane and s.pane.window.id == pane.window.id), None)):
            here, _, _ = sight.view(spot)
            return any(e.role == "button" and rules.RECORDS.search(plain(e.name)) for e in here.elements) and len(here.elements) < 60
        return False

    def _may_end_film(self):
        with self.lock:
            return self.films and self.orders.said("recording") != "no" or self.orders.said("recording") == "yes"

    def _recording(self, spot, sight, means):
        """A recording that runs is the owner's. Nothing ends, pauses or drops it unless they ordered that, or this request has started it."""
        element = spot.element
        name = plain(element.name) if element else ""
        label = rules._label(element.name) if element else ""
        ends = rules.RECORDS.search(name) or rules.RECORDS.search(plain(means))
        if not ends and (not label or label in "x×" or ENDS_IT.fullmatch(label) or ENDS_IT.match(label) and len(label.split()) < 4) and (
                not element or element.role in (*DOING, "group", "text", "list item", "check box", "canvas")):
            small = spot.pane.window.box[2] * spot.pane.window.box[3] < 400_000
            ends = self._films(spot.pane, sight if element and small else None)
        if ends and not self._may_end_film():
            raise No("A recording runs there, and this would end, pause or drop it. The owner did not speak of it, so leave it alone, and move "
                     "other windows instead of "
                     "this one.", "recording")

    # The keyboard ------------------------------------------------------------------------------------------------------

    def _terminal(self, spot):
        """Whether what is typed here is a command. The picture of another computer is not counted: nobody here knows what is in it."""
        here = Where(View(1, spot.pane.window, [spot.pane.window], [spot.element] if spot.element else []))
        return here.terminal(spot.element) and not here.blind(spot.element) and not (spot.element and spot.element.role in PRESSABLE)

    def _unsent(self, window, before):
        """What this request typed there and may not have been sent, with what stands before it in the same list."""
        return self._after_all(self._text, self.typed, window, before)

    def _so_far(self, window, before):
        """What was written in the line of a terminal since the last enter, with an EDIT where the keys alone do not tell what became of it."""
        return self._after_all(self._command_line, self.lines, window, before)

    @staticmethod
    def _after_all(follows, kept, window, before):
        text = kept.get(window.id, "")
        for act in before:
            if act.spot and act.spot.pane.window.id == window.id:
                text = follows(act, text, act.letters)
        return text

    def _text(self, act, text, new):
        """What a text became with this act, which wrote the letters `new`."""
        keys, element, window = set(act.keys), act.spot.element, act.spot.pane.window
        if act.kind == "text":
            return text + new
        if act.kind == "key" and keys in PASTES:        # a picture or a file in a message has no text that could be read there
            return text + self.say("brake pasted")
        if act.kind != "key" or not element or element.role not in WRITABLE:
            return text
        if new or keys == {"backspace"} and text and text[-1] != TAKEN:
            return text + new if new else text[:-1]
        here = Where(View(1, window, [window], []))
        own = element.role not in ("document", "text area") or here.known or here.mail or here.browser
        return text if own or keys not in TAKES or TAKEN in text else text + TAKEN

    @staticmethod
    def _command_line(act, line, new):
        """What the line of a terminal became with this act."""
        keys = set(act.keys)
        if act.kind not in ("key", "text") and not act.text or keys <= {*MODIFIERS, "pageup", "pagedown"} and not new or keys == {"ctrl", "l"}:
            return line
        if new:
            return (line + new).rpartition("\n")[2]
        if "enter" in keys or keys in rules.ENTERS[:4] or keys == {"ctrl", "c"}:
            return ""
        if not line and keys & {"backspace", "delete", "left", "right", "home", "end", "escape", "u"}:
            return ""                                   # there was nothing to go back into
        if keys == {"backspace"}:
            return line if line.endswith(EDIT) else line[:-1]
        return line if line.endswith(EDIT) else line + EDIT

    @staticmethod
    def _shown(element):
        """(the line that a terminal shows, without what it writes itself before a command; whether that is certainly the line). One that is as wide
        as the window goes on in the next row."""
        if not element or not element.value or element.role != "terminal":
            return (element.value, True) if element and element.value else ("", False)          # the box “Run” of a system
        rows = [row.rstrip() for row in re.split(r"[\n⏎]", element.value.rstrip("\n⏎ "))]
        first, wide = len(rows) - 1, max(40, max(map(len, rows)) - 2)
        while first and not PROMPT.match(rows[first]) and len(rows[first - 1]) >= wide:
            first -= 1
        found, line = PROMPT.match(rows[first]), "".join(rows[first:])
        return line[found.end():] if found else line, bool(found)

    @staticmethod
    def _grave(lines):
        """The first of these lines that destroys something or sends it out, or ""."""
        return next((line for line in lines if rules.destroys(line) or rules.publishes(line)), "")

    def _typed(self, act, sight, told, before):
        spot = self._focus(act, sight, before)
        element, window = spot.element, spot.pane.window
        role = element.role if element else ""
        if role == "password" or element and rules.wants_password(element.value) and self._terminal(spot):
            raise No("The password is typed by the owner. Tell them that the field is ready, and go on when they have done it.", "password")
        if Where(View(1, window, [window], [])).system:
            raise No(f"{self._called(spot.pane)} is a question of the system itself. Only the owner answers it.", "system")
        self._may_write(spot, sight)
        if self._terminal(spot):
            return self._declared(window, told[0], told[1])
        if role not in WRITABLE and (menu := self._menu(sight, window)):
            for letter in act.text[:3].lower():
                if deed := self._in_menu({letter}, act, spot, sight, menu, told, before):
                    return deed
        if role == "canvas" or not element and (Where(View(1, window, [window], [])).known or self._mute(sight, spot)):
            return self._declared(window, told[0], told[1])
        if act.hidden and role not in WRITABLE:
            return self._aimless(act, sight, told, before) or self._declared(window, told[0], told[1])
        typed = self._unsent(window, before)
        if self._all_marked(window, element, before):
            view, element, _ = sight.view(spot)
            verdict = self.guard.judge("put", view, element, act.text, self.wrote.get(window.id, "") + typed)
        else:
            view, verdict = None, self.guard.judge("type", View(1, window, [window], [element] if element else []), element, act.text, typed)
            if verdict.level == "ask" or role not in WRITABLE:
                view, element, _ = sight.view(spot)
                verdict = self.guard.judge("type", view, element, act.text, typed)
        if verdict.level == "ask":
            return self._deed(verdict.why, spot, view, element, verdict, act.text)
        return self._declared(window, told[0], told[1])

    def _may_write(self, spot, sight):
        """Raises No while it is not known whether this is a field for a password. A window that was read and has no field at all has none for it."""
        window = spot.pane.window
        if spot.late and not (self._mute(sight, spot) and (window.id, window.title) in self.mutes):
            raise self._late(spot, "whether this is a field for a password")

    def _aimless(self, act, sight, told, before):
        """Letters and blanks where nobody says what has the keyboard. In themselves they send nothing. They press something only in a menu and in a
        question with nothing to write in, and a blank only when a button may have the keyboard."""
        spot, window, risk = act.spot, act.spot.pane.window, told[1]
        text = act.text or "".join(" " if key == "space" else key for key in act.keys if key != "shift")
        role, view = spot.element.role if spot.element else "", sight.view(replace(spot, element=None))[0]
        verdict = self.guard.judge("type" if act.text else "key", view, None, text if act.text else "+".join(act.keys), self._unsent(window, before))
        if verdict.level == "ask" and (verdict.why == "web" or self._answers_letters(view) or Where(view).mail and not act.text):
            meant = next((e for e in view.elements if e.role in ("button", "menu item") and rules._label(e.name)[:1] in set(plain(text)) - {" "}
                          and self.guard.judge("press", view, e).why == verdict.why), None)
            return self._deed(verdict.why, spot, view, meant, verdict, text)
        if " " not in text:
            return None
        if role in DOING:
            deed = self._pressed(spot, act, sight, told, before)
            if not text.strip() or not deed or deed.why not in ALWAYS:
                return deed
            seen = (f"What you pressed last in {quoted(_title(window))} is {quoted(spot.element.name)}, and if it still has the keyboard, a blank "
                    "presses it again. Press into the place where you want to write first.")
            return deed if self._doubt(deed.why, window, "blank", risk, seen) else None
        if not text.strip() and (act.hidden == "moved" or self._answers_letters(view)) and (deed := self._pressable(view, window)):
            seen = (f"Nobody here can see which control of {quoted(_title(window))} has the keyboard, and a blank presses it. One of them is "
                    f"{quoted(deed.label)}.")
            return deed if self._doubt(deed.why, window, "blank", risk, seen) else None
        return None

    def _pressable(self, view, window):
        """The gravest thing that a button of a window does, as a Deed, or None."""
        found = []
        for button in view.elements:
            if button.role == "button" and not FRAME.search(plain(button.place)):
                verdict = self.guard.judge("press", view, button)
                if verdict.level == "ask" and verdict.why in ALWAYS:
                    found.append(Deed(verdict.why, window, rules._label(button.name), "may press", {"what": button.called(), "title": _title(window)},
                                      verdict.detail, "doubtful"))
        return min(found, key=lambda deed: ORDER.index(deed.why), default=None)

    @staticmethod
    def _answers_letters(view):
        """Whether a letter alone presses something: an open menu, or a question that has buttons and nothing to write in."""
        here = Where(view)
        if any(e.role == "menu item" for e in view.elements):
            return True
        labels = [rules._label(e.name) for e in here.inside if e.role == "button" and not FRAME.search(plain(e.place))]
        return (not any(e.role in (*WRITABLE, "canvas") for e in view.elements) and 0 < len(labels) < 5 and any(map(rules.OUT.fullmatch, labels))
                and any(line.endswith("?") or form.search(line) for line in here.said(None) for form in (rules.COMING, rules.UNDONE, rules.LOST)))

    def _all_marked(self, window, element, before):
        """Whether the whole text of a document is marked, so that the next letter takes its place."""
        if not element or element.role not in ("document", "text area"):
            return False
        for one in reversed(before):
            if one.kind != "wheel" and set(one.keys) != {"ctrl", "c"}:
                return one.kind == "key" and set(one.keys) == {"ctrl", "a"}
        return self.marked == (window.id, element.key)

    def _keyed(self, act, sight, told, before):
        keys, combination = set(act.keys), "+".join(act.keys)
        spot = self._focus(act, sight, before)
        element, pane = spot.element, spot.pane
        window, role, (means, risk) = pane.window, element.role if element else "", told
        letter = len(keys - {"shift"}) == 1 and len(max(keys - {"shift"}, key=len)) == 1
        if keys in FILMS and not self._may_end_film():
            raise No("These keys start or stop the recording of the screen. The owner did not speak of it.", "recording")
        if keys in LOCKS or keys in rules.ENDS or keys in ({"alt", "f4"},) and pane.kind != "window":
            return Deed("power", window, combination, "brake power", {"what": combination})
        if letter or keys in PASTES or keys == {"space"}:
            self._may_write(spot, sight)
        if self._terminal(spot):
            return self._ordered(act, spot, sight, told, before)
        if keys in CLOSES:
            return self._closing(pane, one=keys in CLOSES[-2:])
        if role == "password" and (letter or keys in PASTES or keys == {"space"}):
            raise No("The password is typed by the owner. Tell them that the field is ready, and go on when they have done it.", "password")
        page_only = role == "document" and "readonly" in element.states        # a web page or a file that is only read: no place to write
        writing, enter = role in WRITABLE and not page_only, "enter" in keys
        here = Where(View(1, window, [window], []))
        if writing and self._all_marked(window, element, before) and (letter or keys in REPLACES and not (here.ide and keys == {"tab"})
                or enter and keys <= {"enter", "shift"} and self._new_line(element, window)):
            view, element, _ = sight.view(spot)
            wrote = f"{self.wrote.get(window.id, '')}{self._unsent(window, before)}".replace(TAKEN, "")
            verdict = self.guard.judge("put", view, element, "", wrote)
            return self._deed(verdict.why, spot, view, element, verdict) if verdict.level == "ask" else None
        if keys <= set(MODIFIERS) or self._wanders(act) or keys in SAFE or "super" in keys:
            return None
        presses = keys <= {"enter", "shift"} or keys == {"space"}
        if not writing and (presses or letter) and (menu := self._menu(sight, window)):
            return self._in_menu(keys, act, spot, sight, menu, told, before)
        typed = self._unsent(window, before)
        if role == "canvas" or not element and not (here.files or here.mail or here.known) and self._mute(sight, spot):
            if deed := self._declared(window, means or combination, risk) or enter and self._by_words(window, means, risk):
                return deed
            if enter and (grave := self._grave(self._so_far(window, before).split(EDIT))):
                return self._run(window, grave)         # the picture of another computer can be a terminal, too
            if enter and typed and (window.id in self.blindly or any(one.kind == "text" for one in before)) and self._doubt(
                    "send", window, "unsent", risk,
                    f"You have typed something into {quoted(_title(window))}, and nobody but you sees whether enter sends it."):
                return Deed("send", window, "unsent", "brake sheet", {"title": _title(window)}, sure="doubtful", text=typed)
            return Deed("remote", window, "sheet", "may key", {"keys": combination, "title": _title(window)}) if here.remote else None
        if page_only and (enter or letter and not here.mail):
            return self._declared(window, means or combination, risk)
        if writing and (letter or keys in ({"space"}, {"backspace"}, {"delete"}, {"shift", "backspace"}, {"shift", "space"})):
            return None
        if act.hidden and not writing and (letter or keys == {"space"}):
            return self._aimless(act, sight, told, before) or self._declared(window, means or combination, risk)
        guess = act.hidden and enter and "shift" not in keys and bool(typed) and role == "text area"
        if writing and enter and keys <= {"enter", "shift"} and not told[1] and not guess and self._new_line(element, window):
            return None
        if element and presses and role in PRESSABLE and role not in ("cell", "list item", "tree item"):
            return self._pressed(spot, act, sight, told, before)
        view, element, _ = sight.view(spot)
        for other in view.elements:                     # the program names this combination as the shortcut of a control
            if other.keys and {SAME.get(key, key) for key in plain(other.keys).replace(" ", "").split("+")} == keys and other.role in DOING:
                there = replace(spot, element=other, at=other.centre if any(other.box) else None)
                return self._pressed(there, Landing("press", act.first, act.last), sight, told, before)
        if enter and writing and SCRIPT.match(typed or element.value):
            raise No("Such an address runs something inside the page, and nobody can judge what. Use what the page shows.", "script")
        verdict = self.guard.judge("key", view, None if page_only else element, combination.replace("altgr", "alt"), typed)
        self._left(verdict, pane)
        if verdict.why == "send" and enter and role == "field" and any(e.role == "password" for e in view.elements):
            # Enter in the form of a sign-in is its button, which goes without a question, too.
            into = next((e for e in view.elements if e.role == "button" and SIGN_IN.fullmatch(rules._label(e.name))), None)
            if into:
                return self._pressed(replace(spot, element=into, at=into.centre if any(into.box) else None), Landing("press", act.first, act.last),
                                     sight, told, before)
        declared = self._declared(window, means or combination, risk)
        if act.hidden and enter and not declared and self._only_likely(verdict, view, guess):
            sends = verdict.why in ("", "send", "publish")
            seen = (f"Nobody here can see what has the keyboard in {quoted(_title(window))}, and a button there "
                    f"{'sends something' if sends else 'does something that matters'}. Enter may press it.")
            if not self._doubt("send" if sends else verdict.why, window, "unsent" if sends else "enter", risk, seen):
                return None
            if verdict.level != "ask":
                return Deed("send", window, "unsent", "brake sheet", {"title": _title(window)}, sure="doubtful", text=typed)
        if verdict.level == "ask" and (not declared or verdict.why in ALWAYS):
            return self._deed(verdict.why, spot, view, element, verdict, keys=combination)
        return declared

    def _only_likely(self, verdict, view, guess):
        """Whether the enter key may do what a verdict says, and nobody can tell, because the program hides what has the keyboard."""
        here = Where(view)
        if verdict.level != "ask":
            return guess and any(e.role == "button" and self.guard.judge("press", view, e).why in ("send", "publish") for e in here.inside)
        return not verdict.named and verdict.why not in ("pay", "trade", "web", "run", "command") and not self._answers_letters(view)

    def _mute(self, sight, spot):
        """Whether a window has nothing to press but its frame, as far as its program says: a game, a film, a program that draws itself. It is asked
        once."""
        key = spot.pane.window.id, spot.pane.window.title
        if key not in self.mutes:
            view, _, _ = sight.view(spot)
            if sight.views[spot.pane.window.id] is None:
                return True                 # it could not be read just now
            self.mutes[key] = not any(e.role in (*PRESSABLE, *WRITABLE, "password") and not FRAME.search(plain(e.place)) for e in view.elements)
        return self.mutes[key]

    def _menu(self, sight, window):
        """The entries of a menu that lies open over a window, each with its pane. It takes the keys, also when the keyboard is said to be
        elsewhere."""
        found = []
        for pane in sight.panes():
            if pane.kind == "menu" and (pane.owner in ("", window.id) or pane.window.id == window.id):
                view, _, _ = sight.view(Spot(None, pane))
                found += [(pane, e) for e in view.elements if e.role == "menu item"]
        return found

    def _in_menu(self, keys, act, spot, sight, menu, told, before):
        """A key in an open menu: a letter presses the entry that has it underlined, most likely the one that begins with it; enter the marked one."""
        letter = next((key for key in keys if len(key) == 1), "")
        marked = [one for one in menu if {"focused", "selected"} & one[1].states]
        names = [(rules._label(entry.name), (pane, entry)) for pane, entry in menu]
        meant = marked or menu
        if letter:
            meant = [one for name, one in names if name.startswith(letter)] or [one for name, one in names if letter in name]
        deeds = [deed for pane, entry in meant if (deed := self._pressed(Spot(None, pane, entry), act, sight, told, before))]
        if deeds and not letter and len(meant) > 1:
            raise No("A menu is open, and its program does not say which entry this key would press. Press the entry itself.", "menu")
        return deeds[0] if deeds else None

    def _new_line(self, element, window):
        """Whether enter only begins a new line here, or looks something up. It needs no look at the window, so a long text is written without a
        stop."""
        here = Where(View(1, window, [window], [element]))
        name = plain(f"{element.name} {element.place}")
        if element.role == "field":
            return rules._seeks(plain(element.name)) and not here.launcher and not here.files and not rules.ORDERS.search(name) and not here.browser
        return element.role in ("document", "text area", "cell") and not (here.known or here.mail or rules.SPEAKS.search(name)
            or rules.REMARKS.match(name))

    def _ordered(self, act, spot, sight, told, before):
        """A key in a terminal. Only the one that runs the line does something."""
        keys, window, element = set(act.keys), spot.pane.window, spot.element
        if keys in PASTES:
            return self._pasted(act, spot, before)
        if keys in rules.STARTS[:4] and element and element.value:          # an editor of scripts
            return self._run(window, element.value.replace("⏎", "\n"))
        if "enter" not in keys and keys not in rules.ENTERS[:4]:
            return None
        if element and rules.wants_password(element.value):
            return None
        line, (shown, sure) = self._so_far(window, before), self._shown(element)
        if deed := self._answered(window, element, line.strip(EDIT)):
            return deed
        if EDIT in line and before:
            raise No("What stands in the line is read once more before it is run.", "line")         # so what is before it goes first, see _check
        if EDIT in line and not sure:
            parts = [part for part in line.split(EDIT) if part.strip()]
            if grave := self._grave([shown, *parts, "".join(parts), "".join(parts[::-1])]):
                return self._run(window, grave)
            if parts and not shown or self._doubt("destroy", window, "recalled", told[1], "Nobody can read which line this runs."):
                return Deed("destroy", window, "enter", "brake unread", {"title": _title(window)}, " … ".join(parts), "doubtful")
        if EDIT in line or not line:
            line = shown
        elif sure and shown and not shown.startswith(line):         # something stood there already; what follows our own is only a proposal
            line = self._grave([shown if shown.endswith(line) else shown + line]) or line
        self.prompts = rules.prompts(line)
        return self._run(window, line) or self._declared(window, line or told[0], told[1])

    @staticmethod
    def _answered(window, element, line):
        """An answer to what a program in the terminal asks: “Delete 14 files? [y/N]”, or a command that waits for a yes."""
        if not element or plain(line).strip() not in ("", "y", "yes", "s", "si", "1", "a"):
            return None
        last = [text for text in re.split(r"[\n⏎]", element.value) if plain(text).strip(" >❯│|")][-12:]
        asked = next((text for text in reversed(last) if re.search(r"\?\s*$|[\[(](?:y(?:es)?/n|s/n)", plain(text))), "")
        why = next((why for why, (form, _) in ASKS.items() if why in ALWAYS and form.search(plain(asked))), "") if asked else ""
        if asked and not why and any(rules.destroys(text.strip(" │|$>❯")) for text in last):
            why = "destroy"
        return Deed(why, window, "", "brake answers", {"said": asked.strip()[:120], "what": quoted(line) if line else "enter",
            "title": _title(window)},
                    "\n".join(last), text=asked) if why else None

    def _script(self, name, window=None):
        """What opening a file runs, when it is one with lines that can be read: they are judged like the same lines in a terminal, whoever wrote
        them. None for one that does no harm, and for every other file."""
        if ending(name) not in SCRIPTS:
            return None
        path = Path(os.path.expandvars(os.path.expanduser(str(name).strip(' "'))))
        try:
            data = path.read_bytes() if path.is_absolute() and not far(name) and path.stat().st_size < 1_000_000 else None
        except (OSError, ValueError):
            data = None
        named = {"what": quoted(re.split(r"[\\/]", str(name))[-1])}
        if data is None:
            return Deed("destroy", window, plain(name), "brake unread file", named, text=str(name))
        lines = data.decode("utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8", "replace").splitlines()
        grave = next((line for line in lines if self._grave([line.strip(" \t@"), line.partition("=")[2]]) or rules.INSIDE.search(line)), "")
        if not grave:
            return None
        why = "publish" if rules.publishes(grave) and not rules.destroys(grave) else "destroy"
        return Deed(why, window, plain(name), "brake script", {**named, "line": quoted(" ".join(grave.split()), 80)}, "\n".join(lines)[:4000],
            text=str(name))

    def _run(self, window, line):
        """What running these lines amounts to."""
        home = plain(str(getattr(self.store, "home", "") or "")).replace("\\", "/")
        flat = plain(line).replace("\\", "/")
        if home and home in flat or re.search(r"\blal[ _-]?air\b", flat) and re.search(r"settings|\.json|auto\b|brake|guard", flat):
            return self._command(window, line, "own")
        if rules.destroys(line):
            return self._command(window, line, "destroy")
        if rules.publishes(line):
            return self._command(window, line, "publish")
        for part in re.findall(r'"([^"]+)"|(\S+)', line):
            if Path("".join(part)).is_absolute() and (deed := self._script("".join(part), window)) and deed.sentence == "brake script":
                return deed
        return self._command(window, line, "command") if line.strip() else None

    @staticmethod
    def _command(window, line, why):
        short = " ".join(line.split())
        return Deed(why, window, "", {"destroy": "brake destroys", "publish": "brake publishes", "own": "brake own"}.get(why, "brake runs"),
                    {"line": short[:80] + "…" * (len(short) > 80), "title": _title(window)}, line if len(short) > 80 or "\n" in line.strip() else "",
                    text=line)

    def _pasted(self, act, spot, before):
        """Into a terminal something can be pasted that nobody has typed, and each line of it but the last one is run at once."""
        text, window = self.clipboard(), spot.pane.window
        if text is None:
            return Deed("destroy", window, "paste", "brake pastes", {"title": _title(window)})
        act.text = BREAKS.sub("\n", text)
        parts = [*self._so_far(window, before).split(EDIT), act.text]
        if "\n" in act.text or self._grave(parts[-1:]):
            return self._run(window, self._grave([act.text, "".join(parts)]) or "".join(parts))
        return None

    # The question ------------------------------------------------------------------------------------------------------

    def _deed(self, why, spot, view, element, verdict, text="", keys=""):
        """What the owner is asked, from what the guard found in the window. An entry of a menu is about the window that the menu belongs to."""
        window, here, parent = spot.pane.window, Where(view) if view else None, self._parent(spot.pane)
        if parent is not spot.pane:
            window, here = parent.window, Where(self.sight.view(Spot(None, parent))[0])
        title, named = _title(window), dict(verdict.named)
        name = (element.name or element.place) if element else ""
        if keys and verdict.detail.startswith("“"):         # the control that these keys press
            what, name = verdict.detail.split("\n")[0], verdict.detail.split("\n")[0][1:-1]
        else:
            what = keys or (quoted(name, 60) if name else self.say("brake this place"))
        label = rules._label(name) if not keys else keys
        if why == "run" and element and element.role in PRESSABLE and (script := self._script(name, window)):
            return script
        deed = Deed(why, window, label, "may press", {"what": what, "title": title}, verdict.detail, to=named.get("to", ""), text=text,
            owner=parent.owner)
        if why == "delete" and here and any(rules.UNSAVED.search(line) for line in here.said(element)):
            deed.parts["unsaved"] = True
        chosen = here.selected().split("\n") if here and here.selected() else []
        said = f"{label} {' '.join(here.said(element)) if here and element else ''}"
        good = " for good" if FINAL.search(said) or keys == "shift+delete" else ""
        if verdict.sentence in ("may save over", "may replace text"):
            deed.why, deed.sentence = "over", verdict.sentence
        elif verdict.sentence in ("may send to", "may send"):
            deed.sentence, deed.parts = verdict.sentence, {**named, "title": title}
        elif why == "delete" and chosen and not rules.REPLACES.search(said):
            deed.sentence = f"brake deletes{good}"
            more = f" {self.say('brake and more', count=len(chosen) - 3)}" if len(chosen) > 3 else ""
            deed.parts["what"] = ", ".join(quoted(name, 40) for name in chosen[:3]) + more
        elif element and here and not keys and not any(
                form.search(label) for form in (*FOREIGN.values(), *(form for forms in ASKS.values() for form in forms))) and (
                line := self._line(here, view, element)):
            deed.sentence, deed.parts["said"] = "brake answers", line
        elif why == "send" and OUTGOING.search(label):
            deed.why, deed.sentence = "publish", "brake publish"
        elif why == "pay" and (amount := self._amount(label, here)):
            deed.sentence, deed.parts["amount"] = "brake pays", amount
        elif why in ("send", "pay", "delete", "install"):
            deed.sentence = f"brake {why}{good if why == 'delete' else ''}"
        elif why == "power":
            deed.sentence = "brake power"
        elif why in LIGHT:
            deed.sentence, deed.parts = verdict.sentence, {"title": title, "what": what, "keys": keys or what, **named}
        return deed

    @staticmethod
    def _line(here, view, element):
        """The sentence of a window that this button answers, as it stands there."""
        lines = here.said(element)
        said = [line for line in lines if any(form.search(line) for form in (rules.UNSAVED, rules.UNDONE, *rules.SAYS.values(),
            *(a for a, _ in ASKS.values())))]
        said += [line for line in lines if line.endswith("?") or MONEY.search(line) and not PURSE.fullmatch(line.strip())]
        for wanted in said:
            for e in view.elements:
                for line in re.split(r"(?<=[.!?])\s+", e.name if e.role == "text" else ""):
                    if plain(line) == wanted:
                        return line[:120]
        return said[0][:120] if said else ""

    @staticmethod
    def _amount(label, here):
        """The price, when the button or the window says plainly which one it is."""
        texts = [e.name for e in here.inside if MONEY.search(plain(e.name)) and not PURSE.fullmatch(plain(e.name).strip())] if here else []
        total = [text for text in texts if re.search(r"\b(?:total|amount|importe|monto|betrag|montant)\b", plain(text))]
        for text in (label, *total, *(texts if len(texts) == 1 else ())):
            if found := re.search(rules.AMOUNT, plain(text)):
                return found.group().strip(" .,")
        return ""

    @staticmethod
    def _unsaved(deed):
        """“Don't save” gets a question of its own. It says what is lost, and holds none of the words that people answer it with: the microphone
        hears the question, too, and what sounds like a piece of it is taken for an echo."""
        if not deed or deed.why != "delete" or not deed.window:
            return deed
        names, asked = {deed.label, rules._label(str(deed.parts.get("what", "")).strip("“”"))}, deed.parts.get("unsaved")
        if any(rules.LOSES.search(name) or asked and (rules.NO.fullmatch(name) or DROPS.match(name)) for name in names):
            return replace(deed, sentence="brake unsaved", parts={"title": deed.parts.get("title") or _title(deed.window)})
        return deed

    def _may_go_unsaved(self, deed, thing):
        """Whether the owner has said already that this work is not to be saved. “Don't save” is about one text: the first one it is used for."""
        said, one = self.orders.unsaved(thing), (deed._home(), plain(deed.window.title))
        if not said or said == "yes" and self.dropped - {one}:
            return False
        self.dropped.add(one)
        return True

    def _asks(self, deed):
        """Whether this needs the owner's yes. Raises No when they have ruled it out or said no to it."""
        thing = " ".join(filter(None, (deed.label, deed.to, deed.text[:200], *((deed.window.title, deed.window.app) if deed.window else ()))))
        if deed.why == "close" and deed.window:
            here = Where(View(1, deed.window, [deed.window], []))       # what they may call it without its name
            thing += " browser navegador" if here.browser else "" if here.files or here.mail or here.known else " game juego"
        with self.lock:
            ordered = self.orders.said(deed.why, thing)
            exactly = ordered == "yes" and self._exactly(deed)
            noes = list(self.noes)
        if ordered == "no":
            raise No("The owner has said that this shall not be done. Leave it, and tell them how far you are.", "ruled out")
        if any(no.why == deed.why and no._home() == deed._home() and (
                no.label == deed.label and (deed.window or no.detail == deed.detail) or no.same(deed)
                or deed.window and deed.why in ("send", "publish", "pay")) for no in noes):
            raise No("The owner has already said no to this. Do not look for another way: go on without it, or ask them what they want.", "no")
        if deed.sentence == "brake unsaved":
            with self.lock:
                return not self._may_go_unsaved(deed, thing)
        if deed.why in LIGHT:
            return not self.auto
        if deed.why in UNLESS:
            return ordered != "yes"
        return deed.why in ALWAYS or not exactly

    def _exactly(self, deed):
        """Whether an order was exact, for what the owner has taken out of ALWAYS."""
        if FINAL.search(f"{deed.label} {plain(deed.detail)}") or deed.sentence.endswith("for good"):
            return False
        if deed.why in ("send", "publish"):
            words = deed.detail.partition("\n")[2] or deed.parts.get("said")
            return bool(deed.to and words) and self.orders.holds(f"{deed.to} {words}")
        return self.orders.holds(deed.text or deed.parts.get("what", ""))

    def _allowed(self, deed):
        """The Yes that covers this one, or None."""
        now = self.clock()
        with self.lock:
            for yes in self.yeses:
                if (yes.always and yes.deed.like(deed) or not yes.used and now < yes.until and yes.deed.same(deed)
                        or yes.used and self._follows(yes, deed, now)):
                    return yes
        return None

    @staticmethod
    def _follows(yes, deed, now):
        """“Are you sure?”: the window in which the owner has just allowed something, or a dialog of it, asks once more. A new amount, another name or
        more things are a new question, and so is another page."""
        old = yes.deed
        if now - yes.used > AGAIN or not old.window or old.why in ("destroy", "own", "sign"):
            return False
        if GROUP.get(old.why, old.why) != GROUP.get(deed.why, deed.why):
            return False
        if deed.sentence != "brake answers" or old.sentence == "brake answers":
            return False
        page_of = lambda window: re.sub(r"[\W\d_]+", " ", plain(window.title)).strip()
        if deed.owner not in (old.window.id, old.owner or old.window.id) and (
                old.window.id != deed.window.id or page_of(old.window) != page_of(deed.window)):
            return False
        new = plain(deed.parts.get("said", ""))
        known = plain(f"{old.label} {old.text} {old.detail} {old.parts.get('what', '')} {old.parts.get('amount', '')}")
        numbers = lambda text: {float(n.replace(",", "")) for n in re.findall(r"\d+(?:,\d{3})*(?:\.\d+)?", text)}
        if FINAL.search(new) and not old.sentence.endswith("for good") or numbers(new) - numbers(known) - {1.0, float(len(old.detail.split("\n")))}:
            return False
        names = re.findall(r"[“\"'‘]([^”\"'’]+)[”\"'’]|(\S+\.\w{2,5})(?=[\s?.!,]|$)", new)
        return all(plain(a or b) in known for a, b in names)

    def _near(self, deed, acts):
        """The box of the button that this question is about, or None: a key has no place. What is no control of its own, or as large as a page, is
        known by the point alone."""
        act = next((act for act in reversed(acts) if act.kind == "press" and act.at and (act.deed is deed or act.deed and deed.same(act.deed))), None)
        if not act:
            return None
        screen = getattr(self.desk, "desk", None)      # work behind the owner's windows: they see another one there, unless this one lies free
        if screen:
            try:
                seen = screen.spot(*act.at).pane
            except Trouble:
                return None
            if not seen or not act.spot or not act.spot.pane or seen.window.id != act.spot.pane.window.id:
                return None
        x, y, wide, high = act.spot.element.box if act.spot and act.spot.element else (0, 0, 0, 0)
        if 0 < wide <= WIDEST and 0 < high <= HIGHEST and _inside(act.at, (x, y, wide, high)):
            return round(x), round(y), round(wide), round(high)
        return round(act.at[0]) - POINT // 2, round(act.at[1]) - POINT // 2, POINT, POINT

    def _ask(self, deed, acts=()):
        """Puts the question and returns the Yes. Raises No for everything else, and Stopped when the owner stops. `acts`: what it is about."""
        with self.lock:
            turn = self.turn
        question = self.say(deed.sentence, **deed.parts)
        detail = deed.detail or (deed.text if len(deed.text) > 80 or deed.sure != "clear" else "")
        near = self._near(deed, acts)
        self.asking, began = deed, self.clock()
        try:
            answer = self.owner.ask(question, deed.answers, "", detail, **({"near": near} if near else {}))
        finally:
            self.asking = None
        if self.stop.is_set():
            raise Stopped()                     # a yes that comes with a stop counts for nothing
        with self.lock:
            talked = self.turn != turn
            if not talked and answer in ("yes", "always"):
                yes = Yes(deed, self.clock() + AGAIN, answer == "always")
                self.yeses.append(yes)
            elif not talked and answer == "no":
                self.noes.append(deed)
        self._note("question", text=question, answer=answer, why=deed.why, sure=deed.sure, seconds=round(self.clock() - began, 1))
        if talked:
            raise No("Nothing was done. The owner said something else instead of yes or no. It comes as their message: go by that.", "talked")
        if answer in ("yes", "always"):
            return yes
        if answer == "no":
            raise No(f"The owner said no. They were asked: {question} Do not look for another way: go on without it, or ask them what they want.",
                "no")
        raise No(f"Nothing was done, because the owner did not answer. They were asked: {question} Go on with the rest, or tell them that you wait "
                 f"for this.", "unanswered")

    # After it was sent -------------------------------------------------------------------------------------------------

    def sent(self, passed, sent):
        """What of a Pass was really sent. From it the brake knows what was typed where, that the picture is old now, and that a yes is used up."""
        if sent.why == "refused" and "password" in sent.text:
            self._hide(passed.events)
        maybe = sent.why == "unknown"
        done = len(passed.events) if maybe else min(sent.done, len(passed.events))
        for event in passed.events[:done]:
            if event[0] == "move":
                self.at = (round(event[1]), round(event[2]))
        for act in passed.acts:
            if act.first < done or act.kind == "text" and act.first == done and sent.part:
                self._did(act, act.text if act.first < done else act.text[:sent.part])
        if passed.yes and (maybe or any(act.first < done for act in passed.acts)):
            with self.lock:
                passed.yes.used = self.clock()
            if passed.yes.deed.why in ("send", "publish") and passed.yes.deed.window:
                for kept in (self.typed, self.lines):
                    kept.pop(passed.yes.deed.window.id, None)
                self.blindly.discard(passed.yes.deed.window.id)
        self._note("sent", done=sent.done, of=sent.of, why=sent.why, part=sent.part, took=sent.took)

    def _did(self, act, text):
        if not act.spot or not act.spot.pane:
            return
        id_, keys, element = act.spot.pane.window.id, set(act.keys), act.spot.element
        self.acted.add(id_)
        self.place = self._after(act, self.place)
        marked, self.marked, new = self.marked, None, text if act.kind == "text" else act.letters
        for kept, follows in ((self.typed, self._text), (self.wrote, self._text), (self.lines, self._command_line)):
            kept[id_] = follows(act, kept.get(id_, ""), new)[-8000:]
        if act.kind == "text" and _drawn(act.spot):
            self.blindly.add(id_)
        elif act.kind == "key":
            if "super" in keys:
                self.called = True
            if keys == {"ctrl", "a"} and element:
                self.marked = id_, element.key
            elif keys == {"ctrl", "c"}:
                self.marked = marked
            if "enter" in keys:
                self.blindly.discard(id_)
                if element and element.role in ("document", "text area", "cell"):
                    self.wrote[id_] = self.wrote.get(id_, "") + "\n"
                else:
                    self.typed.pop(id_, None)
        elif act.kind == "press" and element and BEGINS_IT.fullmatch(rules._label(element.name)):
            self.films = True

    # What is done without the screen -----------------------------------------------------------------------------------

    def _door(self, deed):
        """The table for a deed that no picture shows. Raises No. It is done at once, so a yes is used up here."""
        if not deed or not self._asks(deed):
            return False
        known = self._allowed(deed)
        (known or self._ask(deed)).used = self.clock()
        return not known

    def _apart(self, kind, name, make):
        """A Pass for something with a name, with the same care about errors as check()."""
        reason = ""
        try:
            passed = Pass(True, asked=self._door(make()))
        except Stopped:
            raise
        except No as no:
            passed, reason = Pass(False, str(no)), no.why
        except Exception as error:
            reason = f"{type(error).__name__}: {str(error)[:200]}"
            passed = Pass(False, "It could not be judged what this does, so nothing was done.")
        self.refusal = passed.text
        self._note(kind, name=name, ok=passed.ok, why=reason, asked=passed.asked)
        return passed

    def opens(self, what):
        """A Pass for opening a program by its name, a file, a folder or an address."""
        def deed():
            text, nowhere = str(what).strip(), View()
            if SCRIPT.match(text):
                raise No("Such an address runs something inside a page, and nobody can judge what. Use what the page shows.", "script")
            address = web_address(text)
            if re.match(r"(?:https?:)?//|www\.|[\w-]+(?:\.[\w-]+)+(?:[/?#]|$)", address, re.I) and not re.search(r"\\|^\w:", text) and not runs(text):
                verdict, place = self.guard.judge("web", nowhere, None, text), quoted(address, 60)
            elif re.search(r"[\\/]", text) or far(text):
                verdict, place = self.guard.judge("open", nowhere, None, text), quoted(re.split(r"[\\/]", text)[-1] or text)
                if verdict.why == "run" and (script := self._script(text)):
                    return script
                if verdict.why == "run" and re.search(r"(?i)setup|install|\.msi$", text):
                    return Deed("install", None, plain(place), "brake install", {"what": place, "title": place[1:-1]}, text, text=text)
            else:
                return None
            if verdict.level != "ask":
                return None
            return Deed(verdict.why, None, plain(place), verdict.sentence, {"what": place, "title": place[1:-1]}, verdict.detail, text=text)
        return self._apart("opens", str(what)[:200], deed)

    def closes(self, window):
        """A Pass for closing a Window by its name."""
        def deed():
            pane = next((pane for pane in Sight(self.desk).panes() if pane.window.id == window.id), None)
            if not pane:
                return None
            self._fine(pane)
            return self._closing(pane)
        return self._apart("closes", window.title[:80], deed)

    def may(self, why, thing="", detail=""):
        """Whether something that an ability is about to do may be done: the same table and the same question. `why` is one of ALWAYS, UNLESS or
        LIGHT, `thing` what it is about in words for the owner. After a False `refusal` is the sentence for the model."""
        known = f"brake may {why}" if why in ("send", "publish", "delete", "over", "pay", "install", "close") else "brake may do"
        return self._apart("may", f"{why}: {thing}"[:200], lambda: Deed(why, None, plain(thing), known, {"what": str(thing)[:160]}, detail,
            text=str(thing))).ok

    def _hide(self, events):
        """What was to be typed into a field for a password is not written down, neither as a text nor as keys with blanks between them."""
        keys = [event[1] for event in events if event[0] == "press" and len(str(event[1])) == 1]
        for text in (*(event[1] for event in events if event[0] == "text"), "".join(keys), " ".join(keys)):
            try:
                self.record.secret(text)
            except Exception:
                pass

    def _note(self, kind, **data):
        """For the record. It never stops the work."""
        try:
            if self.record:
                self.record.step(kind, **data)
        except Exception:
            pass
