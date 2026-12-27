"""What a reply means to a yes-or-no question that is put while a model works with the computer in its own hands.

A microphone also hears other people and televisions. So what cannot be taken back needs a yes that names the deed (“yes, send it”), and the question
says so at its end. There are three ends. The reply is an answer. Or it means yes and does not name the deed, or it contradicts itself: then the
question stays open and says once more how it is answered. Or it changes something (“yes, but first …”, another name): then it is no answer, and the
model gets the words. In doubt nothing is done, and nobody has to answer the same question twice because of a word more.
"""
from __future__ import annotations

import re

from .. import call as calls
from ..basics import plain
from ..heed import NOT_SAVED, leaves_unsaved
from ..speech import Speech


def _words(*rows):
    """One of these words or phrases. An apostrophe belongs to its word: “can” is not in “can't”."""
    return re.compile(rf"(?<![\w'])(?:{'|'.join(rows)})(?![\w'])")


YES = _words(
    r"yes|yeah|yep|yup|yea|sure(?: thing)?|ok|okay|of course|go (?:right )?ahead|go for it|go on|keep going|do (?:it|that|so)|please do",
    r"absolutely|definitely|certainly|indeed|affirmative|by all means|be my guest|you (?:may|can)|proceed|continue|all right|alright|very well",
    r"fair enough|i (?:agree|confirm|approve|do)|confirm(?:ed|o|a|ado)?|approved|aprobado|so be it",
    r"(?:that's|that is|it's|it is|sounds|looks|all|i'm|i am|quite|esta|es|me parece|todo) (?:all )?(?:right|fine|ok|okay|good|great|perfect|correct",
    r"sure|bien|perfecto|correcto|genial|segur[oa])",
    r"si+|sip|dale|claro|obvio|obviamente|por supuesto|desde luego|adelante|(?:hace|haz|haga)lo|(?:hace|haz) eso|segui|continua|procede|de una",
    r"asi es|de acuerdo|estoy segur[oa]|metele")
# These are a yes only as the first words: “the right file” is none.
FIRST = re.compile(r"((?:yes |, )*)(?:please|por favor|right|good|great|fine|perfect|correct|exactly|great|excellent|go|vale|bueno|bien|"
                   r"perfecto|listo|genial|barbaro|exacto|correcto|joya|segur[oa])(?![\w'])")
NOT = r"don't|dont|do not|not|no|never|nunca|jamas"
NO = _words(NOT, r"nope|nah|tampoco|ni|neither|none|nothing|nada|ningun[oa]?|can't|cannot|won't|mustn't|shouldn't|wouldn't|isn't|aren't|doesn't",
            r"didn't|haven't|hasn't|refuse|stop|cancel\w*")
REFUSES = _words(r"no way|(?:better|rather|mejor) not?|not a chance|para nada|ni (?:loc[oa]|ahi|en pedo)|de ninguna manera|don't you dare",
                 r"ni se te ocurra|(?:don't|do not) even think (?:about|of) it")
# A yes behind a no. “No, that's fine” is none.
AFTER_ALL = _words(r"yes|yeah|yep|si")
# “If it is ready, send it”: a “si” without its accent, where a yes would make no sense.
CONDITION = re.compile(r"(?:^|[^\w\s]\s*)si (?:est[aá]|es|no|quer[eé]s|quieres|pod[eé]s|puedes|hay|tiene|te|llega|sale|son|est[aá]n|ya|todo)\b|"
                       r"(?<!que)(?<!\w[^\w\s]) si \w")
# “Don't do it” answers the question. Without one it ends the work, as “stop” does.
UNDONE = re.compile(r"(?:(?:no|please|por favor) )*(?:(?:don't|dont|do not) (?:do|press|click) (?:it|that|this|there)|"
                    r"no (?:lo|la) (?:hagas|presiones|toques|aprietes)|no hagas (?:eso|nada))")
UNSURE = _words(r"i (?:don't|dont|do not) know|not (?:so |quite |really )?sure|no (?:lo )?se(?! \w)|no estoy segur[oa]|maybe|perhaps|tal ?vez",
                r"quizas?|puede ser|depende|it depends|let me think|dejame pensar")
# With one of these it is another deed than the one in question, also when the word stands in the question.
CHANGE = _words(r"but|however|except|unless|until|till|if|when|while|before|after|first|later|tomorrow|tonight|instead|rather|other|another",
                r"different|change|add|also|only|without|pero|excepto|salvo|menos|hasta|cuando|mientras|antes|despues|primer[oa]?|luego|manana",
                r"otr[oa]s?|cambi(?:a|ar|es?)(?:l[oae]s?)?|agreg\w+|tambien|solo|solamente|en (?:vez|lugar)|mejor|distint[oa]s?|sin")
# “All of these, and do not ask about each”. “Delete them all” is none: that is the yes to a question about several things. “Send it to all” names
# who gets it.
ALL = re.compile(r"\b(?:(?:yes|yeah|yep|ok|okay|sure) (?:to|for) (?:all|every ?one|everything|each one)(?: of (?:them|these|those))?|always|"
                 r"every ?time|si (?:a|para) tod[oa]s?(?: (?:ell|est|es)[oa]s)?|(?<!de )(?<!para )siempre|cada vez|todas las veces)\b")
NO_MORE = re.compile(r"\b(?:(?:you |there's )?(?:don't|dont|do not|no) (?:have to |need to )?(?:keep )?ask(?:ing)?(?: me)?|without asking(?: me)?|"
                     r"stop asking(?: me)?|sin preguntar(?:me)?|"
                     r"no (?:hace falta que |es necesario que )?(?:me )?(?:lo )?(?:vuelvas a )?(?:preguntes|preguntar(?:me)?|consultes))"
                     r"(?: (?:again|any ?more|every ?time|each time|for (?:each|every) one|about (?:it|that|this|these|them|each one)|"
                     r"mas|de nuevo|otra vez|cada vez|por cada un[oa]))*\b")
HABIT = _words(r"(?:i|you|we|they|he|she|yo|vos|tu|as|like|como) (?:always|siempre)")
ASKS = re.compile(r"(?:what|who|whom|which|where|why|how|que(?! (?:si|no)\b)|quien|cual|donde|por que|como|cuanto|a quien|did|is|are|does|was)"
                  r"(?![\w'])")
# Why they say yes: “I don't need it” holds a “don't” and is no refusal.
REASON = _words(r"i (?:don't|dont|do not) (?:need|use) (?:it|that|them|this)(?: any ?more| now)?",
                r"i'm (?:done|finished|ready)(?: with (?:it|that|them))?|i (?:already )?told you|(?:ya )?no l[oa]s? (?:necesito|uso)",
                r"i (?:did )?(?:ask|asked|told|tell) (?:you )?(?:for|to do)? ?(?:it|that|this|so)|i (?:want|need|asked|told) you to",
                r"(?:just )?as (?:it )?is|like (?:that|this)|tal cual|asi como esta|(?:thanks|thank you) (?:a lot|very much|so much)",
                r"(?:ya )?no me sirven?|ya (?:termine|esta|lo use)|(?:te )?lo pedi(?: yo)?|(?:i'm|i am|estoy|ando) (?:in a hurry|apurad[oa])",
                r"(?:she|he|they|ella|el|ellos)(?:'s| is|'re| are)? (?:waiting|esperando|(?:me )?esperan?)")
# What changes nothing, beside the small words of the call.
PLAIN = set(""", that's it's i'm i'll i've i'd you're let's said say told already right fine sure correct good great perfect much very really know
    think mean go going quickly quick fast immediately away
    here there yourself him her them his us man dude mate buddy sir madam boss friend air such thing
    things want would like alright ahead course absolutely definitely glad happy because cause since at once hell anyway finally
    nomas rapido mismo vez asi esta bien estoy decir deci dije digo te seguro segura correcto exacto tranquilo tranqui amigo querido muchas mil hace
    fucking fuckin freaking damn goddamn bloody shit crap puto puta carajo maldito maldita
    hacer que ese esa aca aqui alli quiero queres puedes ah eh um uh apurate porque les mas""".split())
OBJECTS = {verb: set(names.split()) for verb, names in {
    "send": "email emails mail mails message messages text reply answer comment letter note form draft photo picture image file document attachment "
            "request correo correos mensaje mensajes texto respuesta comentario carta nota formulario borrador foto imagen archivo documento "
            "solicitud",
    "publish": "message text reply answer comment post note photo picture image video mensaje texto respuesta comentario publicacion nota foto "
               "imagen",
    "delete": "file files document documents message messages email emails mail mails photo photos picture pictures image images item items trash "
              "forever permanently para siempre basura bin recycle "
              "archivo archivos documento documentos mensaje mensajes correo correos foto fotos imagen imagenes cosa cosas elemento elementos "
              "papelera",
    "over": "file document archivo documento",
    "pay": "order payment purchase ticket tickets cart bill amount money price pedido pago compra entrada entradas carrito cuenta monto plata dinero",
    "run": "command script line program comando script linea programa",
    "install": "program app application update programa aplicacion actualizacion",
    "close": "window program app application page tab document file ventana programa aplicacion pagina pestana documento archivo",
    "drop": "change changes edit edits work text file document cambio cambios texto trabajo archivo documento",
    "paste": "text clipboard texto portapapeles", "press": "button key enter link boton tecla enlace", "allow": ""}.items()}
# What only the brake of the core asks about, beside call.DEEDS
DEEDS = ((re.compile(r"\b(?:paste\w*|peg\w+)\b"), re.compile(r"paste|peg\w+")),
         (re.compile(r"\b(?:close\w*|cerrar|cierr\w+)\b"), re.compile(r"close|shut|cerr\w+|cierr\w+")),
         (re.compile(r"\b(?:delete\w*|borr\w+)\b"), re.compile(r"\x02|sac(?:a|ar|al[oae]s?|arl[oa]s?)")),
         (re.compile(r"\bdrop\b"), re.compile(r"throw|away|discard|drop|lose|forget|toss|dump|ditch|descart\w+|tir\w+|perd\w+|olvid\w+")))
# How a deed is named that has no words of its own in its question, or that is known by its reason only
BY_SENTENCE = {"brake unsaved": "drop", "brake answers": "press", "brake sheet": "press", "brake power": "press", "brake pastes": "paste",
               "brake runs": "run", "brake unread": "run", "brake unread file": "run", "brake script": "run",
               "brake destroys": "run", "brake publishes": "run", "brake own": "run", "may key": "press", "brake may do": "allow"}
ALLOWS = re.compile(r"allow|permit|approve|authori[sz]e|permit\w*|autoriz\w*|dejo|hit|tap|clic\w*|puls\w+|\x01")        # for every question
MARK = "\x01"                       # stands for the name of a button
CLOSES = re.compile(r"close|exit|quit|cerr\w+|cierr\w+|sal[ií]\w*")        # “close without saving”
QUOTED = re.compile(r"“([^”]*)”")
# “Close it and don't …”: the order comes first, and what is not to happen is something else
ORDERS_FIRST = re.compile(r"(?:(?:yes|just|please|,|solo|por favor) )*([\w']+)(?: (?:it|that|this|them|the (?:window|tab|page|program)|eso|esto|la "
                          r"(?:ventana|pestana)))? (?:, )?(?:,|and|but|y|pero) (?:don't|dont|do not|no) (?!(?:do|it|that|this|no|not)\b)\w")
TOLD = re.compile(r"\b(?:told|said|already|dije|pedi|ya)\b")
# What else stands in “press the option that says don't save”
AT_IT = set("click press hit tap push button option says say saying the that one "
            "clic clickea hace apreta presiona toca boton opcion dice que diga".split())
CLAUSES = re.compile(r"[,.;:!?¡¿…]+")
GETS = re.compile(r"(?<![\w'])(?=(?:(?<!go )(?<!back )(?<!over )(?<!switch )to|(?<!anda )(?<!ve )(?<!entra )(?<!volve )(?<!cambia )a|al|"
                  r"para|for|tell|message|text|email|mail|write|ask|send|with|con) (?:(?:my|the|mi|la|el) )?([\w']+))")


class Reply:
    """Understands the replies to one question. `deed`: the brake's Deed, or None. `say`: the sentences in the language of the question. `ordered`:
    what the owner has said about this work, in small letters."""

    def __init__(self, asked, deed=None, say=None, ordered=""):
        self.asked, self.hard, self.many = asked, asked.hard, "always" in asked.options
        parts, bare = getattr(deed, "parts", None) or {}, QUOTED.sub(" ", asked.text)
        named = [str(parts[key]) for key in ("what", "line") if parts.get(key)] or QUOTED.findall(asked.text)[:1 if deed else None]
        self.thing = set(calls.words_of(" ".join(named)).split()) - calls.SMALL
        text = calls.words_of(f"{bare} {' '.join(named)}")
        self.verb = self._verb(deed, " ".join(named).lower() if deed else text)
        why = getattr(deed, "why", "")
        there = f"{text} press allow {self.verb} {why}".replace(" over", " replace")
        self.deeds = [said for known, said in (*calls.DEEDS, *DEEDS) if known.search(there)]
        self.objects = OBJECTS["press"].union(*(OBJECTS.get(verb, ()) for verb in (self.verb, why)))
        self.about = asked.about
        self.leaves = "close" if why == "close" else "drop" if self.verb == "drop" else ""      # whether “don't save” goes with a yes to it
        self.no, self.only_no = self._refusing(named)
        # Who gets it, when the question cannot tell it: a name that the owner has said with the request is no other name than the right one.
        gets = {word for word in GETS.findall(plain(ordered)) if word not in calls.SMALL}
        told = getattr(deed, "to", "") or gets & self.about
        self.known = set() if told or self.verb not in ("send", "publish") and why not in ("send", "publish") else gets
        self.hint = (say or Speech(asked.text))(f"say yes {self.verb}")

    @staticmethod
    def _verb(deed, text):
        """The word that the owner is told to say. An installing button without such a word on it may as well lower a protection."""
        if deed:
            verb = BY_SENTENCE.get(deed.sentence, deed.why if deed.why in OBJECTS else "press")
            return "press" if verb == "install" and not re.search(r"instal|updat|actualiz|upgrad|setup|get|descarg", text) else verb
        for verb, there in (("run", r"run|ejecut\w+"), ("paste", r"paste|pegar"), ("close", r"close|cerrar"), ("send", r"send\w*|envi\w+"),
                            ("publish", r"publi\w+"), ("pay", r"pay\w*|pag\w+"), ("delete", r"delete\w*|borr\w+"),
                            ("over", r"replace\w*|reemplaz\w+"), ("install", r"install\w*|instal\w+"), ("press", r"press|presion\w+")):
            if re.search(rf"\b(?:{there})\b", text):
                return verb
        return "allow"

    @staticmethod
    def _refusing(names):
        """The buttons whose own name holds a “no”: a form for “don't save” in all its shapes, and whether there is one that says nothing but no."""
        forms, only = [], False
        for name in map(calls.words_of, names):
            if not (found := re.search(rf"(?<![\w'])(?:{NOT})(?![\w'])", name)):
                continue
            rest = [word for word in name[found.end():].split() if word not in calls.SMALL and word not in PLAIN]
            if not rest:
                only = True
                continue
            stem = re.escape(re.sub(r"(?:ar|er|ir|e|es)$", "", rest[0]) if len(rest[0]) > 3 else rest[0])
            # “No guardes” is what it does; “no guardalo” is a no, and then the contrary.
            forms.append((re.compile(rf"(?<![\w'])(?:(?:{NOT.replace('|no|', '|')}|without|sin) (?:it )?{stem}\w*|"
                                     rf"(?:no need to|(?:don't|do not) (?:(?:need|want|have) to|bother)|"
                                     rf"no (?:quiero|necesito|hace falta)) {stem}\w*|"
                                     rf"no (?:l[oa]s? |me )?{stem}(?:[aei]r|es?|as)?)(?![\w'])"), re.compile(rf"\b{stem}\w*")))
        return forms, only

    def heard(self, raw, over=False):
        """"yes", "always" or "no"; "" when the question stays open and says how it is answered; None when these words are for the model."""
        found = self.meant(raw, over)
        return "" if found in ("bare", "unclear") else found

    def meant(self, raw, over=False):
        """The same with a reason: "bare" is a yes that does not name what it allows, "unclear" contradicts itself or says nothing. `over`: it was
        said while the question was still being read aloud, so it may be a piece of it."""
        said = calls.words_of(raw)
        if self.refuses(said):
            return "no"
        if without := self._without_saving(raw):
            return without
        if self.leaves == "close":          # these words are not in the question, so the microphone has not heard the question
            over = over and f" {said} " in f" {calls.words_of(self.asked.text)} "
        if not said or calls.ASKS_ITSELF.match(said) or UNSURE.search(said) or HABIT.search(said) or CONDITION.search(raw.lower()):
            return None
        rest = " , ".join(filter(None, map(calls.words_of, CLAUSES.split(raw))))        # “no, save it” is not “no save it”
        rest = REFUSES.sub("no", calls.SO_BE_IT.sub("yes", rest)).replace("get rid of", "\x02")
        if ASKS.match(rest):
            return None                                     # “are you sure?”
        for form, _ in self.no:
            rest = form.sub(MARK, rest)
        silent, every = bool(NO_MORE.search(rest)), bool(ALL.search(rest))
        rest = NO_MORE.sub(" ", ALL.sub(" ", rest))
        rest = " ".join(self._agreed(rest).split())
        if self.only_no:                                    # “press no”, “yes, no”
            rest = re.sub(rf"\b(yes|press|click|push|presion\w+|apret\w+|toc\w+) (?:{NOT})(?![\w'])", rf"\1 {MARK}", rest)
        words = rest.split()
        if "yes" not in words and calls.kind_of(said) == "filler":
            return "unclear"                                # “hello?”, “thanks”
        agrees = every or "yes" in words or calls.kind_of(said) in ("yes", "go on")
        if any(form.search(rest) for _, form in self.no):
            return None                                     # “yes, save it” is no yes to “Don't save”
        if REASON.search(rest):
            rest = REASON.sub(" ", rest).replace(" mas", " ")
            words = rest.split()
            if not agrees and not any(self._deed(word) for word in words):
                return None
        others = [word for word in words if not self._idle(word) and not (MARK in words and CLOSES.fullmatch(word))]
        if NO.search(self._own(rest)):
            if others or CHANGE.search(rest):
                return None                                 # “no, send it to Tom”: more than a no
            if (first := ORDERS_FIRST.match(rest)) and self._deed(first[1]):
                return "unclear" if self.hard else "yes"
            return "unclear" if MARK in rest or self.no and agrees or self._after_all(raw) else "no"
        if not rest.strip(" ,") and not every:
            return "no" if silent else "unclear"            # an angry “don't ask me again” is no yes
        if others or CHANGE.search(self._own(rest)):
            return None
        deed = any(self._deed(word) for word in words)
        named = deed or agrees and any(len(word) > 2 and word in self.thing for word in words)
        if not agrees and raw.rstrip().endswith("?"):
            return "unclear" if deed else None
        if named and (agrees or not over):
            return "always" if self.many and (every or silent) else "yes"
        if agrees:
            return "bare" if self.hard else "always" if self.many and every else "yes"
        return "unclear" if deed or not any(word in self.about for word in words) else None         # “the report” may begin another wish

    def _without_saving(self, raw):
        """“Don't save”, where a window is to be closed or its changes are to go, is a yes although it holds a “no”. None when more is in it."""
        said = calls.words_of(raw)
        if self.leaves == "drop" and re.search(rf"\b(?:{CLOSES.pattern})\b", said) and not NO.search(said) and all(
                self._idle(word) or CLOSES.fullmatch(word) or word in OBJECTS["close"] for word in REASON.sub(" ", said).split()):
            return "unclear"                                # “close it”, and what about the changes?
        if not self.leaves or not leaves_unsaved(raw):
            return None
        rest = calls.words_of(NOT_SAVED.sub(" , ", plain(raw)))
        if re.search(rf"\b(?:{NOT}) (?:\w+ )?{CLOSES.pattern.join(('(?:', ')'))}|\b(?:open|abiert[oa]|wait|esper\w+)\b", rest):
            return None                                     # “don't close it”, “leave it open”
        closes = any(self._deed(word) or CLOSES.fullmatch(word) for word in rest.split())
        others = [word for word in REASON.sub(" ", rest).split()
                  if not self._idle(word) and word not in AT_IT and not CLOSES.fullmatch(word)
                  and word not in ("but", "only", "pero", "solo", "and", "y")]
        if others:
            return None
        # “No, don't save” may mean that all of it is to stay as it is, when nobody has spoken of closing.
        return "unclear" if self.leaves == "close" and NO.search(rest) and not closes and not TOLD.search(rest) else "yes"

    def refuses(self, said):
        """Whether these words are nothing but a no, also where they would end the work without a question."""
        return bool(calls.DECLINES.fullmatch(calls.EDGES.sub("", said)) or UNDONE.fullmatch(said))

    def chooses(self, said):
        """Whether these words, which would end the work otherwise, answer the question: “yes, cancel it” where that stands on the button."""
        return self.refuses(said) or bool(YES.search(said)) and self.heard(said) in ("yes", "always")

    def _agreed(self, said):
        """Every way to say yes becomes “yes”."""
        said = " ".join(YES.sub(" yes ", said).split())
        while (found := FIRST.match(said)):
            said = f"{found[1]}yes{said[found.end():]}"
        return said

    def _after_all(self, raw):
        """“No, send it”, “no, I mean yes”, “no yes”: the contrary behind the no."""
        clauses = [calls.words_of(clause) for clause in CLAUSES.split(raw)]
        at, no = next(((at, found) for at, clause in enumerate(clauses) if (found := NO.search(clause))), (len(clauses), None))
        return bool(no and AFTER_ALL.search(clauses[at][no.end():])) or any(
            AFTER_ALL.search(clause) or any(self._deed(word) for word in clause.split()) for clause in clauses[at + 1:] if not NO.search(clause))

    def _own(self, rest):
        """The words without those that stand on the button itself: “cancel” is no refusal where the button is called so."""
        return " ".join(word for word in rest.split()
                        if (word not in self.thing or NO.fullmatch(word)) and not (word.startswith("cancel") and self._cancels))

    @property
    def _cancels(self):
        return any(word.startswith("cancel") for word in self.thing)

    def _deed(self, word):
        return any(form.fullmatch(word) for form in self.deeds) or bool(ALLOWS.fullmatch(word)) or word.startswith("cancel") and self._cancels

    def _idle(self, word):
        """Whether this word changes nothing."""
        return word == "yes" or word in calls.SMALL or word in PLAIN or word in self.objects or word in self.about or word in self.known \
            or bool(NO.fullmatch(word)) or self._deed(word)


__all__ = ["Reply"]
