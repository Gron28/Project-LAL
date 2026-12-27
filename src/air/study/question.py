"""What a question asks for, as far as code can tell: its language, its names, the words worth searching for, the kind of answer, and whether the
answer changes with time.

This decides which sources are asked and whether a passage is worth showing to the model, so a small model never has to.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re

from ..basics import plain, words

# The small words of a language tell it apart from others, and are of no use in a search.
SMALL = {language: frozenset(text.split()) for language, text in {
    "en": "a an the of and or is are am was were be been do does did has have had can could should would will may might must in on at to for from "
          "by with about into as it its this that these those there their they them he she his her you your i my me we our what which who whom "
          "whose when where why how much many if so than then not no any some also just s t",
    "es": "el la los las lo un una unos unas de del al a y e o u es son era fue fueron ser estar esta estan esto este estos estas ese esa eso en "
          "con por para sin sobre se su sus mi mis tu tus me te nos le les que quien quienes cual cuales cuando donde como cuanto cuanta cuantos "
          "cuantas porque si no hay ha han he mas muy ya pero",
    "pt": "o a os as um uma de do da dos das em no na nos nas e ou para por com que quem qual quais quando onde como quanto quantos foi sao nao "
          "mais voce isso este esta ao seu sua",
    "fr": "le la les l un une des de du d et ou est sont etait que qui quoi quel quelle quels quelles quand comment combien pourquoi dans pour "
          "avec sur ce cette il elle ne pas au aux en a son sa ses",
    "de": "der die das den dem des ein eine einen einem und oder ist sind war waren was wer wie wo wann warum welche welcher welches wieviel "
          "viele fur mit von zu im in am auf nicht es sich",
    "it": "il lo la i gli le l un una di del della dei delle e o che chi quale quali quando dove come quanto quanti perche per con in nel nella "
          "sono era non si al alla"}.items()}
# Words that say how something is asked, not what is asked about.
LIGHT = frozenset(
    "tell explain describe please know find give show want need mean means meaning called call name happen happens happened work works working "
    "use uses used using get gets got thing things term terms kind kinds actually exactly difference between compare versus vs like look dime "
    "dame decime explica explicame describe favor significa significado llamado ocurre paso funciona funcionan usa usan usar sirve "
    "diferencia differences diferencias entre saber quiero necesito puedo puede podes hacer hago hace termino terminos cosa cosas summarize "
    "summarise summary resume resumi resumen resumir page article pagina articulo say says dice dicen take takes taking now today currently "
    "nowadays ahora hoy actualmente better mejor together junto juntos juntas tomar tomo".split())
# “Look up …”, “busca en internet …”: what the owner wants done, not what is asked.
ORDER = re.compile(
    r"^\W*(?:(?:please|(?:can|could|would) you|hey|por favor|(?:me )?(?:pod[eé]s|podr[ií]as|puedes))[\s,]+)*"
    r"(?:(?:do (?:some |a )?research|research|investigate|look (?:up|into)|find out|fact-?check|verify|check|tell me|"
    r"i(?: want|'d like) to know|do you know|(?:find|give) (?:me )?(?:some )?info(?:rmation)?|"
    r"(?:search|google|look)(?= (?:for|about|the (?:web|internet)|online))(?: the (?:web|internet)| online)?|"
    r"investig(?:a|á|ar|ame|áme)|averigu(?:a|á|ar|ame|áme)|verific(?:a|á|ar)|busc(?:a|á|ar|ame|áme)(?: en (?:la web|internet|google|wikipedia))?|"
    r"(?:d[aá]me |busc[aá] )?info(?:rmaci[oó]n)?|dec[ií]me|dime|cont[aá]me|cu[eé]ntame|sab[eé]s|(?:quiero|quisiera|me gustar[ií]a) saber)"
    r"(?: (?:about|on|for|if|whether|that|sobre|acerca de|si|que))?(?:[\s:,]+|$))+", re.I)

# “¿Cómo se llama…?” is about a name, “una llama” is about an animal.
IDLE = re.compile(r"\bse llama[n]?\b|\bright now\b|\bat the moment\b|\ben este momento\b|\bahora mismo\b")

# How something is asked; the kind of answer; the word to search for in English and Spanish; other words an answer may use for it.
ASKED = [(re.compile(form), kind, {"en": english, "es": spanish}, other) for form, kind, english, spanish, other in (
    (r"how (?:tall|high)\b|\bheight of\b|cuanto mide|\baltura de\b|que altura", "number", "height", "altura",
     "tall high elevation altitude elevacion altitud alto alta metres meters metros feet pies"),
    (r"how (?:big|large)\b|\barea of\b|superficie de\b|que superficie|que tamano", "number", "area", "superficie",
     "size square extension tamano cuadrados"),
    (r"how (?:long|much time) (?:do|does|did|should|can|could|will|would|until|to)\b|cuanto (?:tiempo|dura|duran|duro|tarda|tardan|demora)\b",
     "number", "time", "tiempo", "duration last lasts minutes hours days weeks months years duracion dura minutos horas dias semanas meses anos"),
    (r"how (?:long|wide)\b|\blength of\b|longitud de\b", "number", "length", "longitud",
     "long duration last lasts minutes hours kilometres miles duracion dura largo ancho minutos horas"),
    (r"how deep\b|\bdepth of\b|profundidad de\b|que profundidad", "number", "depth", "profundidad", "deep metres feet metros profundo"),
    (r"how far\b|\bdistance (?:from|to|between)\b|a que distancia|distancia (?:de|a|entre)\b", "number", "distance", "distancia",
     "far away kilometres miles light-years lejos kilometros"),
    (r"how fast\b|\bspeed of\b|velocidad de\b|a que velocidad", "number", "speed", "velocidad", "fast velocity km rapido"),
    (r"how heavy\b|how much does .* weigh\b|\bmass of\b|\bweight of\b|cuanto pesa\b|\bpeso de\b", "number", "mass", "peso",
     "weight weighs kg kilograms tonnes masa"),
    (r"how many people live|\bpopulation of\b|cuant[ao]s? (?:gente|personas|habitantes)|\bpoblacion de\b", "number", "population", "población",
     "inhabitants people census habitantes censo personas"),
    (r"how old\b|cuantos anos tiene|que edad\b", "number", "born", "nacimiento", "age founded built birth years nacio edad fundada anos"),
    (r"how much (?:does|do|is|are)\b|\bprices? of\b|cuanto (?:cuesta|vale|sale)|\bprecio de", "number", "price", "precio",
     "cost costs dollars euros usd cuesta dolares pesos"),
    (r"^when (?:was|were) .* born|cuando nacio", "date", "born", "nacimiento", "birth nacio nacido"),
    (r"^when did .* die\b|cuando murio", "date", "died", "muerte", "death murio fallecio"),
    (r"^when\b|(?:what|which) (?:year|date|day)\b|since when|\bcuando\b|que (?:ano|fecha|dia)\b", "date", "", "", ""),
    (r"^who (?:wrote|is the (?:author|writer) of)|\bauthor of\b|quien(?:es)? escribi\w*|\bautora? de\b", "person", "author", "autor",
     "wrote written writer novel book by escribio escrito escrita escritor novela libro"),
    (r"^(?:who|(?:what|which) (?:team|country|club|party))(?: has| have)? (?:won|wins|win)\b|"
     r"\b(?:quien(?:es)?|que (?:equipo|pais|seleccion|club|partido)) (?:gano|ganaron|gana|salio campeon)\b", "what", "champion", "campeón",
     "champions championship winner winners win wins winning won title defeated beat victory gano ganador ganadora vencio titulo victoria campeona"),
    (r"^who\b|\bquien(?:es)?\b", "person", "", "", ""),
    (r"how many\b|\bnumber of\b|cuant[ao]s\b|\b(?:boiling|melting|freezing) point\b|\btemperature of\b|\bpercentage of\b|\b(?:minimum|average) \w+ "
     r"(?:in|of)\b|"
     r"\b(?:voting|retirement|drinking|driving) age\b|\blife expectancy\b|\bpunto de (?:ebullicion|fusion)\b|\btemperatura de\b|\bporcentaje de\b|"
     r"\b(?:maximum|max|daily|recommended|highest) (?:daily )?dos(?:e|age)\b|\bdosis (?:diaria |total )?(?:maxima|recomendada|diaria)\b|"
     r"\b(?:salario|sueldo) (?:minimo|promedio)\b|\bedad (?:de|para|minima)\b|\besperanza de vida\b", "number", "", "", ""),
    (r"^where\b|\bdonde\b", "place", "", "", ""),
    (r"^how (?:do|to|can|could|should|would|does one)\b|^(?:steps|instructions) (?:to|for)\b|^como (?:se|puedo|podria|hago|debo|puede|\w+[aei]r)\b",
     "how", "", "", ""))]

# “El mundial” alone is that of football.
MUNDIAL = re.compile(r"\b(?:el|del|al|este|ultimo|proximo) mundial\b(?!.*\b(?:hockey|rugby|basquet\w*|baloncesto|voley\w*|handball|balonmano|futsal|"
                     r"ajedrez|tenis|ciclismo|formula|motos?|boxeo|natacion|atletismo|padel|femenin[oa]|sub)\b)")
CHAMPIONS = re.compile(r"\bcampeon(?:a|es|as)? (?:del mundo|mundial(?:es)?) de futbol\b|\bworld champions? (?:in|of|at) (?:football|soccer)\b|"
                       r"\b(?:football|soccer) world champions?\b")
# “What is green in terms of colour theory?” is about green.
DEFINED = re.compile(r"^(?:what|que) (?:is|are|was|were|es|son|era|fue) (?:the |an? |el |la |los |las |una? )?(?P<name>\w+(?: \w+)??) "
                     r"(?:in|for|according to|en|segun|para) \w")
COMPARED = re.compile(r"\b(?:differences?|differs?|versus|vs|compared?|better|diferencias?|distinguen?|comparar?|compara|mejor)\b")
UNLIKE = "difference differ unlike whereas while than contrast larger smaller both diferencia distinguir mientras ambas ambos mayor menor".split()

CHANGING = re.compile(
    r"\b(?:latest|current|currently|newest|today|tonight|now|nowadays|this (?:year|month|week)|recent|recently|prices?|costs?|version|"
    r"released?|weather|forecast|news|exchange rate|stock|richest|population|people live|open now|"
    r"ultim[oa]s?|actual|actualmente|hoy|ahora|vigente|est[ea] (?:ano|mes|semana)|reciente|precio|precios|cuesta|vale|clima|pronostico|noticias|"
    r"cotizacion|dolar|poblacion|habitantes)\b|"
    r"\b(?:who is|who s|whos|quien es)\b.*\b(?:president|minister|chancellor|ceo|mayor|governor|king|queen|pope|champion|leader|head|director|"
    r"presidente|presidenta|ministro|ministra|gobernador|intendente|alcalde|rey|reina|papa|campeon|jefe|jefa)\b")
# What only the day itself knows. “What is weather?” and “the climate of Lima” are for an encyclopedia.
DAY = (r"\b(?:today|tonight|tomorrow|yesterday|last night|now|at the moment|this (?:morning|afternoon|evening|week|weekend)|hoy|anoche|ayer|manana|"
       r"ahora|est[ea] (?:noche|tarde|semana|finde)|en este momento)\b")
DAILY = (r"\b(?:weather|temperature|forecast|news|headlines|traffic|score|win|won|winning|clima|temperatura|pronostico|noticias|titulares|transito|"
         r"resultado|gano|ganaron)\b")
DAILY_NAME = re.compile(rf"\w {DAILY}|{DAILY} \w")
LIVE = re.compile("|".join((
    f"{DAILY}.*{DAY}", f"{DAY}.*{DAILY}",
    r"^(?:what|how)(?: ?s| is| will)? the weather(?: (?:like|be|going|in|at|for|out|here)\b|$)", r"^weather (?:in|for|at)\b",
    r"\bforecast (?:in|for)\b",
    r"\b(?:is|will) it (?:be |going to )?(?:rain|snow|sunny)", r"\bva a (?:llover|nevar)\b",
    r"\bque tiempo (?:hace|hara|va a hacer)\b(?! (?:que|de)\b)",
    r"\b(?:latest|any|ultimas) (?:news|noticias)\b", r"\b(?:stock|share) price of\b", r"\bexchange rate (?:of|between|from|for)\b",
    r"\b(?:price|value) of (?:bitcoin|ethereum|gold|oil|the dollar|the euro)\b", r"\bhow much is (?:a |one |1 )?(?:bitcoin|dollar|euro)\b",
    r"\b(?:cotizacion|precio|valor) del? (?:dolar|euro|bitcoin|oro|petroleo)\b",
    r"\bcuanto (?:esta|vale|sale|cuesta) (?:el |un )?(?:dolar|euro|bitcoin)\b", r"\bdolar (?:blue|oficial|hoy)\b",
    r"\bopen (?:now|today)\b", r"\babiert[oa]s? (?:ahora|hoy)\b")))
PAST = re.compile(r"\b(?:1\d{3}|200\d|201\d)\b|\b(?:first|original|primer|primera|primero)\b")
# The owner's own papers are looked up on this computer only. Not a word of such a question may reach a search engine.
OWN = re.compile(
    r"\b(?:my|our)\b(?: \w+){0,2} (?:notes?|documents?|files?|papers?|contracts?|letters?|manuals?|folders?|library|pdfs?|records?|invoices?)\b|"
    r"\b(?:mis?|nuestr[oa]s?)\b(?: \w+){0,2} (?:notas?|documentos?|archivos?|papeles|contratos?|cartas?|manual(?:es)?|carpetas?|biblioteca|pdfs?|"
    r"facturas?|apuntes)\b")
HOLDERS = frozenset(
    "notes note documents document files file papers folder folders library pdf pdfs records notas nota documentos documento archivos archivo "
    "papeles carpeta carpetas biblioteca apuntes".split())
LINK = re.compile(r"https?://[^\s<>\"“”]+", re.I)

PACKAGE = r"(?:python|pypi|pip|npm|node(?:\.?js)?|javascript|typescript|js)"
WARE = r"(?:package|library|module|program|app|software|paquete|libreria|biblioteca|modulo|programa|aplicacion)"
VERSION = re.compile(
    r"^(?:what|which|cual|que)?\s*(?:is|s|es)?\s*(?:the|la)?\s*(?:latest|current|newest|last|ultima|actual)?\s*(?:stable|estable)?\s*"
    r"(?:version|release)\s*(?:number|mas (?:reciente|nueva)|actual|estable)?\s*(?:of|for|del|de)\s+(?:the |la |el )?"
    rf"(?:{PACKAGE} )?(?:{WARE} )?(?:de )?(?P<name>[@\w][\w.+/ -]{{0,40}}?)(?: {PACKAGE})?(?: {WARE})?(?: (?:on|in|from|en|para|de) {PACKAGE})?"
    r"(?: (?:is|es) (?:the )?(?:latest|current|la ultima|la actual|out))?$")


@dataclass
class Question:
    text: str
    language: str = "en"
    names: list = field(default_factory=list)       # “Mount Everest”, as they are written
    words: list = field(default_factory=list)       # the other words that carry the question
    kind: str = "what"                              # number, date, person, place, how, summary, version or what
    aim: str = ""                                   # the word for what is asked: “height”
    other: frozenset = frozenset()                  # stems an answer may use instead
    changes: bool = False                           # a right answer of last year can be wrong today
    live: bool = False                              # needs the news of the day, which no open source has
    own: bool = False                               # about the owner's own documents
    compares: bool = False                          # “the difference between a llama and an alpaca”
    subject: str = ""                               # the thing itself, when the question names a field too: “green” in colour theory
    links: list = field(default_factory=list)
    package: tuple = ()                             # ("python", "requests"), or ("", "Blender") for any other program
    # What kinds.py finds out.
    task: str = ""                                  # check, compare, learn, about, or "" for a fact and an explanation
    care: str = ""                                  # health, law or money: official sources first, and a word of caution
    danger: bool = False                            # somebody may need help at once
    country: str = ""                               # “ar”, when the question is about a country whose official pages are known
    options: list = field(default_factory=list)     # the things to decide between
    claim: str = ""                                 # what is to be checked: “the Great Wall is visible from the Moon”

    def searches(self, aim=True):
        """What to type into a search engine, the best first. An encyclopedia finds a thing by its name; what is asked about it only distracts."""
        wanted = {plain(word) for word in self.words} | {word for name in self.names for word in words(name)}
        inside = [word for word in re.findall(r"[^\W_]+(?:[.'’][^\W_]+)*[+#]*", LINK.sub(" ", self.text)) if wanted & set(words(word))]
        said = plain(self.text)
        inside = [*(name for name in self.names if not set(words(name)) <= set(words(said))), *dict.fromkeys(inside)] or self.names
        full = " ".join([*inside, self.aim] if self.aim and (aim or not self.names) else inside)
        short = " ".join(self.names) or self.subject or " ".join(inside[:3])
        return list(dict.fromkeys(filter(None, (full, short)))) or [self.text]


def stem(word):
    """A word without its ending, roughly: “invented” meets “inventor”, “mixing” meets “mix”, “colores” meets “colour”."""
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        word = word[:-1]
    if len(word) > 4 and word.endswith("ie"):
        word = word[:-2] + "y"
    elif len(word) > 4 and word.endswith("tre"):
        word = word[:-2] + "er"
    elif len(word) > 5 and word.endswith("our"):
        word = word[:-2] + "r"
    for end, least in (("ation", 7), ("ion", 5), ("ing", 3), ("ed", 3), ("er", 5), ("or", 5)):
        rest = word[:-len(end)]
        if word.endswith(end) and len(rest) >= least and re.search("[aeiouy]", rest):
            word = rest[:-1] if rest[-1] == rest[-2] and rest[-1] not in "lsz" else rest
            break
    return word[:-1] if len(word) > 4 and word[-1] in "aeoy" or len(word) == 4 and word[-1] == "e" else word


def stems(text, language=""):
    """The stems of the words that carry a text."""
    small = SMALL.get(language) or SMALL["en"] | SMALL["es"]
    return [stem(word) for word in words(text) if word not in small]


def language_of(text, default="en"):
    found = words(text)
    scores = {name: sum(word in small for word in found) for name, small in SMALL.items()}
    scores["es"] += 2 * bool(re.search("[¿¡ñ]", text))
    scores["pt"] += 2 * bool(re.search("[ãõ]", text))
    scores["de"] += 2 * bool(re.search("[äöüß]", text))
    best = max(scores, key=scores.get)
    return best if scores[best] and scores[best] > scores.get(default, 0) else default


JOIN = {"of", "the", "de", "la", "del", "los", "las", "el", "von", "van", "da", "di"}
# “and in Spain?”, “¿y los gatos?”: what is asked about it stands in the question before.
FOLLOWS = re.compile(r"^\W*(?:(?:and|but|or|y|e|pero|o)\b\s*)?(?:what about|how about|qu[eé] (?:tal|hay de|pasa con)|(?:and |y )?(?:the same|lo "
                     r"mismo)|"
                     r"(?<=and)|(?<=\by)|(?<=\be))\s+", re.I)
# Words that point back to what was said before.
BACK = re.compile(r"\b(?:it|its|he|she|him|her|his|they|them|their|there|that one|this one|the same|ella?s?|ellos|eso|es[ae]s?|esos|sus?|alli|"
                  r"ahi|lo mismo)\b")
PERSON = re.compile(r"\b(?:he|she|him|her|his|ella|born|die|died|nacio|murio)\b")


def names_of(text):
    """Names, as written: what stands in quotation marks, and rows of words with a capital letter. The first word of a sentence has one anyway."""
    found = [each.strip() for each in re.findall(r"[“\"«]([^“”\"«»]{2,80})[”\"»]", text)]
    text = re.sub(r"[“\"«][^“”\"«»]{2,80}[”\"»]", " . ", text)
    if text.isupper():
        return found
    for sentence in re.split(r"(?<=[.!?:;])\s+|[¿¡()]", text):
        run, tokens = [], re.findall(r"[\w@][\w'’.+#&/-]*|,", sentence)
        for i, whole in enumerate([*tokens, ","]):
            token = re.sub(r"(?:['’]s)?[.'’-]*$", "", whole) or whole
            big = token[:1].isupper() or re.search(r"[a-z][A-Z]", token)
            empty = SMALL["en"] | SMALL["es"] | (LIGHT if i == 0 else set())
            if big and plain(token) not in empty or run and (token[:1].isdigit() or plain(token) in JOIN or big and token != "I"):
                run.append((i, token))
                if token == whole:
                    continue        # “SQLite's WAL mode” holds two names
            while run and plain(run[-1][1]) in JOIN:
                run.pop()
            # A single capital at the beginning of a sentence is only grammar.
            if run and (len(run) > 1 or run[0][0] > 0 or re.search(r"\w[A-Z]", run[0][1])):
                found.append(" ".join(each for _, each in run))
            run = []
    return list(dict.fromkeys(found))


def asks(text):
    """Whether a text is a question, as far as its form tells."""
    return "?" in text or any(form.search(plain(text).strip(" ¿")) for form, *_ in ASKED)


def understand(text, context=""):
    """Read a question. The first line of `context` is what the owner asked before; it helps when the question itself names nothing."""
    text = " ".join(text.split())
    links = [link.rstrip(".,;:!?)'") for link in LINK.findall(text)]
    whole = LINK.sub(" ", text).strip()
    bare = ORDER.sub("", whole) or whole
    # What follows “look up” does not begin a sentence, so its capital letters mean something.
    question = Question(text, language_of(whole, language_of(context) if context else "en"),
                        names_of(bare if bare == whole else f"so {bare}"), links=links)
    low = re.sub(r"^(?:and|but|y|pero) ", "", re.sub(r"[^\w\s@/+.$%-]", "", plain(bare)).strip(" ."))
    low = re.sub(r"\bsu (\w+)", r"\1 de ello", re.sub(r"\bits (\w+)", r"\1 of it", low))      # “its height” is the height of it
    small = SMALL[question.language] | SMALL["en"] | LIGHT
    said = set()
    for form, kind, aim, other in ASKED:
        found = form.search(low)
        if found:
            question.kind, question.aim = kind, aim.get(question.language, aim["en"])
            question.other = frozenset(map(stem, words(f"{aim['en']} {aim['es']} {other}"))) if other else frozenset()
            # “how many people live in”, “which year”: these words say what kind of answer is wanted.
            said = set(words(found[0])) if question.aim or kind == "date" else {"number", "numero"}
            break
    if question.kind == "what" and re.match(r"¿?c[oó]mo \w{3,}o\b", bare.lower()):
        question.kind = "how"       # “¿Cómo cambio…?”, but not “¿Cómo murió…?”
    question.changes = bool(CHANGING.search(low)) and not PAST.search(low)
    # “BBC News” is a name, and no question for the news.
    nameless = re.sub("|".join(re.escape(plain(name)) for name in question.names if DAILY_NAME.search(plain(name))) or "(?!)", "", low)
    question.live, question.own = bool(LIVE.search(nameless)), bool(OWN.search(low))
    found = VERSION.match(low)
    if found:
        tool = re.search(rf"\b{PACKAGE}\b", low.replace(found["name"], " ", 1))
        # The name as the owner wrote it: “Blender”, “@types/node”.
        place = plain(bare).find(found["name"])
        name = bare[place:place + len(found["name"])] if place >= 0 else found["name"]
        question.package = ("" if not tool else "python" if tool[0][:2] == "py" or tool[0] == "pip" else "npm", name)
        question.kind, question.changes, question.names, question.aim, question.words = "version", True, [name], "version", []
        return question
    if MUNDIAL.search(low) and not question.names:
        question.names, small = ["Copa Mundial de Fútbol"], small | {"mundial"}
        question.other |= {stem(word) for word in words("fifa world cup")}      # the article in the largest Wikipedia is about it too
    elif CHAMPIONS.search(low):
        # Who holds a title stands in the article about the title, and not in that about a team.
        question.names.append("Copa Mundial de Fútbol" if question.language == "es" else "FIFA World Cup")
        small = small | {"mundo", "world", "futbol", "football", "soccer"}
        question.aim = question.aim or ("campeón" if question.language == "es" else "champion")
        question.other = question.other or frozenset(map(stem, words(
            "fifa world cup champion winner won title defeated campeon ganador gano titulo vencio")))
    small = small | said | {word for name in question.names for word in words(name)} | (HOLDERS if question.own else set())
    question.words = [word for word in dict.fromkeys(words(IDLE.sub(" ", low))) if word not in small and (len(word) > 1 or word.isdigit())]
    if not question.other and re.search(r"\bhow (?:do|does|did) .+ (?:work|function|operate)s?\b|\bcomo funcionan?\b", low):
        # The part about how it works has its own words; costs, kinds and history are not asked for.
        question.other = frozenset(map(stem, words("operation operating principle mechanism cycle stages functioning funcionamiento principio ciclo "
                                                   "etapas fases mecanismo componentes")))
    question.compares = bool(COMPARED.search(low))
    if question.compares and not question.other:
        question.other = frozenset(map(stem, UNLIKE))
    found = DEFINED.match(low)
    if found and not question.names and set(words(found["name"])) & set(question.words):
        place = plain(bare).find(found["name"])
        question.subject = bare[place:place + len(found["name"])] if place >= 0 else found["name"]
    # Only a question that points back gets a name from before: what else was spoken of is nobody's business on the web.
    if context and not question.names and len(question.words) < 4 and not links and (BACK.search(low) or FOLLOWS.match(text) or not question.words):
        _back(question, context)
    if links and not question.words and not question.names:
        question.kind = "summary"
    return question


def _back(question, context):
    """“how tall is it?”: what the owner asked about before, or else what was named most often."""
    before, _, answer = context.partition("\n")
    names = names_of(context[-1500:])
    name = max(names, key=lambda each: (context.count(each), names.index(each)), default="")
    earlier = understand(before) if asks(before) else None
    # “When was she born?” after “Who built the tower?” is about the builder, whom only the answer names.
    fresh = [each for each in names_of(answer.partition("\n")[0]) if each not in names_of(before)]
    if earlier and earlier.kind == "person" and fresh and PERSON.search(plain(question.text)):
        name = fresh[0]
    elif earlier and not earlier.names and 0 < len(earlier.words) < 5:
        name = earlier.searches(aim=False)[0]
    elif name:
        # “la torre Eiffel” is written with one capital.
        name = next(iter(re.findall(rf"\b(?:el|la|los|las|del|al) (\w+ {re.escape(name)})\b", before)), name)
    if name:
        question.names, question.text = [name], f"{question.text} ({name})"
