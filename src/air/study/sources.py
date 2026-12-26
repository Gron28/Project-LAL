"""Where answers are looked for on the web: open services that need no key, each asked in its own way and within its own limits.

Code decides which of them fit a question. Every look is written down with what became of it, so that a service that failed is never taken for one
that knows nothing.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import asdict, dataclass
from functools import partial
import json
import re
import threading
import time
from urllib.parse import quote, unquote, urlencode, urlsplit
from xml.etree import ElementTree

from ..basics import plain
from ..brain import Stopped
from ..store import write_safely
from . import official
from .document import Document
from .fetch import DAY, Failed, together
from .page import day, fragment, read
from .question import stem, stems


@dataclass
class Look:
    """What became of one question to one source, or of one page."""
    source: str
    query: str = ""             # empty for a page that was opened
    status: str = "ok"          # see fetch.py
    detail: str = ""
    url: str = ""
    http: int = 0
    retry_after: float = 0.0
    hits: int = 0
    complete: bool = True
    elapsed: float = 0.0
    checked_at: str = ""

    def data(self):
        return asdict(self)


# Limits ---------------------------------------------------------------------------------------------------------------------------


class Limits:
    """How often each service may be asked. Kept on disk, because the services count all sessions together."""
    SPACING = {"Wikipedia": 0.25, "Wikidata": 0.25, "Mwmbl": 1.1, "Stack Exchange": 0.2, "GitHub": 1.0, "arXiv": 3.1, "Open Library": 1.1,
               "MedlinePlus": 0.7, "RxNorm": 0.1, "GOV.UK": 0.2}
    MONTHLY = {"Mwmbl": 950}
    # Wikipedia lets a program that does not say whose it is ask about ten times a minute, and then sends it away for a while.
    MINUTE = {"Wikipedia": 9, "Wikidata": 9}
    PATIENT = 6             # seconds that a question waits for its turn before it goes on without this service

    def __init__(self, path, stop):
        self.path, self.stop, self.lock, self.turns, self.last, self.recent = path, stop, threading.Lock(), {}, {}, {}
        try:
            self.kept = json.loads(path.read_text(encoding="utf-8"))
            self.kept = {name: value for name, value in self.kept.items() if isinstance(value, dict)}
        except (OSError, ValueError, AttributeError):
            self.kept = {}

    @contextmanager
    def turn(self, name):
        """One request at a time to each service, not too soon after the last one. Raises Failed while it wants to be left alone."""
        with self.lock:
            turn = self.turns.setdefault(name, threading.Lock())
        while not turn.acquire(timeout=0.05):
            if self.stop.is_set():
                raise Stopped()
        try:
            kept, month = self.kept.setdefault(name, {}), time.strftime("%Y-%m")
            left = kept.get("until", 0) - time.time()
            if left > 5:
                raise Failed("rate_limited", f"{name} is left alone until {time.strftime('%H:%M', time.localtime(kept['until']))}: "
                                             f"{kept.get('why') or 'it was asked too often'}", left)
            if name in self.MONTHLY:
                kept.update({} if kept.get("month") == month else {"month": month, "count": 0})
                if kept["count"] >= self.MONTHLY[name]:
                    raise Failed("rate_limited", f"The free questions to {name} are used up for this month.", 5 * DAY)
                kept["count"] += 1
                self._save()
            pause = max(left, self.last.get(name, 0) + self.SPACING.get(name, 0) - time.monotonic(), self._full(name))
            if pause > 0 and self.stop.wait(pause):
                raise Stopped()
            yield
            self.last[name] = time.monotonic()
        finally:
            turn.release()

    def _full(self, name):
        """The seconds until a service that counts by the minute may be asked again."""
        if name not in self.MINUTE:
            return 0
        now, made = time.monotonic(), self.recent.setdefault(name, [])
        made[:] = [each for each in made if now - each < 60]
        wait = 60 - (now - made[0]) if len(made) >= self.MINUTE[name] else 0
        if wait > self.PATIENT:
            raise Failed("rate_limited", f"{name} may be asked again in {round(wait)} seconds.", wait)
        made.append(now + wait)
        return wait

    def rest(self, name, seconds, why=""):
        """Leave a service alone for a while, also after a restart."""
        self.kept.setdefault(name, {}).update(until=time.time() + min(seconds, 7 * DAY), why=why)
        self._save()

    def _save(self):
        with self.lock:
            try:
                write_safely(self.path, json.dumps(self.kept, indent=1))
            except OSError:
                pass            # without a disk the limits hold for this session only


# Which services fit a question ----------------------------------------------------------------------------------------------------

CODE = re.compile(r"\b(?:python|javascript|typescript|java|kotlin|golang|php|ruby|sql|sqlite|postgres\w*|mysql|html|css|react|node\.?js|npm|pip|git|"
                  r"github|docker|kubernetes|regex|json|yaml|api|django|flask|numpy|pandas|traceback|exception|compiler?|segfault|programming|"
                  r"(?:rust|swift) (?:language|code|program|compiler|error|crate)|\w+error|c\+\+|c#|programar|programacion|codigo)(?!\w)")
# Communities of Stack Exchange, by the words of their subject. The first that fits is asked.
SITES = [(site, name, re.compile(rf"\b(?:{form})\b")) for site, name, form in (
    ("askubuntu", "Ask Ubuntu", r"ubuntu"),
    ("unix", "Unix & Linux", r"linux|bash|shell script|systemd|chmod|cron|debian|fedora"),
    ("stackoverflow", "Stack Overflow", CODE.pattern.removeprefix(r"\b(?:").removesuffix(r")(?!\w)")),
    ("superuser", "Super User", r"windows|excel|outlook|powershell|firefox|chrome|laptop|usb|wi-?fi|router|printer|monitor|ssd|keyboard|vlc|pdf"),
    ("bicycles", "Bicycles", r"bicycles?|bikes?|derailleur|inner tube"),
    ("cooking", "Seasoned Advice", r"cook(?:ing|ed)?|bak(?:e|ing)|recipe|boil(?:ed|ing)?|fr(?:y|ied)|roast|oven|dough|sauce|eggs?|rice|bread|cheese"),
    ("diy", "Home Improvement", r"drywall|plumbing|faucet|toilet|sink|drill|socket|circuit breaker|tiles?|paint a|(?:a|my) wall|leaks?|boiler"),
    ("gardening", "Gardening", r"garden(?:ing)?|plants?|lawn|prune|pruning|soil|compost|tomato(?:es)?"),
    ("pets", "Pets", r"dogs?|cats?|puppy|kitten|hamster|aquarium"),
    ("photo", "Photography", r"camera|lens|aperture|shutter|photograph(?:y|s)?"),
    ("music", "Music", r"guitar|piano|chords?|violin|tuning"),
    ("lifehacks", "Lifehacks", r"stains?|laundry|clean|smells?|odou?rs?|rust|sticky|unclog|squeaky|wrinkles?|iron(?:ing)?|shoes?|clothes|shirt"),
    ("math", "Mathematics", r"integral|derivative|theorem|equation|matrix|polynomial|prove that"),
    ("physics", "Physics", r"physics|quantum|relativity|friction|momentum"))]
HEALTH = re.compile(r"\b(?:health|disease|symptoms?|medicine|medication|drug|dose|dosage|vaccines?|cancer|diabetes|ibuprofen|paracetamol|"
                    r"acetaminophen|antibiotics?|vitamins?|pregnan\w+|blood pressure|side effects?|clinical|salud|enfermedad|sintomas?|"
                    r"medicamento|dosis|vacunas?|embaraz\w+|safe to (?:take|eat|drink))\b")
# Words of a question about health that name no medicine, so that nobody is asked about them.
NO_DRUG = re.compile(r"^(?:dos[ie]\w*|maxim\w+|adult\w*|child\w*|nin[oa]s?|together|juntos?|daily|diari\w+|dias?|effects?|efectos?|secundarios?|"
                     r"symptoms?|sintomas?|take|tomar|puedo|"
                     r"medicin\w*|medicament\w+|remedios?|blood|pressure|presion|headache|dolor|cabeza|fever|fiebre|safe|segur\w+|disease|enfermedad|"
                     r"embaraz\w+|"
                     r"pregnan\w+|alcohol|water|horas?|hours?|treat\w*|tratamiento|cause\w*|causas?|recommend\w*|recomendad\w+|garganta|throat|"
                     r"stomach|estomago)$")
PAPERS = re.compile(r"\b(?:papers?|study|studies|research|preprint|arxiv|evidence for|meta-?analysis|peer.reviewed|estudios?|"
                    r"investigacion(?:es)?)\b")
VISITS = re.compile(r"\b(?:visit\w*|see in|do in|things to do|travel\w*|trip|tourist\w*|turis\w+|viaj\w+|conocer en|hacer en|ver en|lugares|places|"
                    r"que (?:se puede )?(?:ver|hacer))\b")
BOOK = re.compile(r"\b(?:book|novel|author|wrote|written by|isbn|libro|novela|autora?|escribi\w*)\b")
# What Wikidata keeps with dates: the words that ask for it, its number there, and its name in English and Spanish.
FACTS = [(re.compile(rf"\b(?:{form})\b"), number, {"en": english, "es": spanish}) for form, number, english, spanish in (
    (r"president|head of state|monarch|king|queen|presidente|presidenta|rey|reina", "P35", "head of state", "jefe de Estado"),
    (r"prime minister|chancellor|mayor|governor|head of government|primer ministr[oa]|canciller|alcalde|intendente|gobernador",
     "P6", "head of government", "jefe de gobierno"),
    (r"ceo|chief executive|director ejecutivo", "P169", "chief executive officer", "director ejecutivo"),
    (r"population|people live|inhabitants|poblacion|habitantes|personas viven", "P1082", "population", "población"),
    (r"version|release", "P348", "software version", "versión"))]
UNITS = {"Q11573": "m", "Q828224": "km", "Q3710": "ft", "Q712226": "km²", "Q11570": "kg"}
# A page that sells has many prices and carts, and little to say.
SELLS = re.compile(r"\b(?:add to (?:cart|basket|bag)|in stock|sold out|free shipping|retail price|buy now|gift card|agregar al carrito|envio gratis|"
                   r"comprar ahora)\b|[$€£] ?\d+[.,]\d\d\b", re.I)
TAIL = re.compile(r"(?ms)^(#+) (?:See also|References|External links|Further reading|Notes|Citations|Bibliograf[ií]a|Bibliography|Galer[ií]a(?: de "
                  r"im[aá]genes)?|Gallery|Obras citadas|Works cited|Véase también|Referencias|Enlaces externos|"
                  r"Notas) *$.*?(?=^\1 |\Z)")


def article(text):
    """The plain text of a Wikipedia article: with # headings, and without the lists of links at its end."""
    text = re.sub(r"(?m) ?\[(?:editar|edit)(?:ar datos en Wikidata)?\]|^\[?editar datos en Wikidata\]?$", "", text)
    return TAIL.sub("", re.sub(r"(?m)^(=+) *(.+?) *=+ *$", lambda found: "#" * max(1, len(found[1]) - 1) + " " + found[2], text)).strip()


NOTICE = re.compile(r"(?m)^(?:Este artículo o sección|Este aviso fue puesto|Busca fuentes:|This article (?:needs|has|may|is about)|Please help "
                    r"improve|"
                    r"This article has multiple|You can help expand|\([A-Z][a-z]+ \d{4}\) Click|- (?:Machine translation, like|Do not translate text|"
                    r"You must provide copyright|"
                    r"You may also add the template|For more guidance, see Wikipedia)|Unsourced material may|\(Learn how and when|\(?(?:January|"
                    r"February|March|April|May|June|July|"
                    r"August|September|October|November|December) \d{4}\)?$|"
                    r"Except where otherwise noted|Infobox references|verify \(what is|"
                    r"Find sources:|For other uses|Para otros usos|Not to be confused|Artículos? principal(?:es)?:|Main articles?:|See also:).*\n?")


def told_first(text, language):
    """A page of Wikipedia begins with a box of facts and with pictures. What the thing is comes first here, and the box behind it."""
    head, mark, rest = NOTICE.sub("", text).partition("\n#")
    lines = head.split("\n")
    begins = next((i for i, line in enumerate(lines) if len(line) > 70 and " | " not in line and not line.startswith(("- ", "#")) and re.search(
        r"\b(?:is|are|was|were|refers|es|son|era|fue|eran|fueron|consiste)\b", line)), 0)
    box, i = [], 0
    while i < begins:
        name, value = lines[i], lines[i + 1] if i + 1 < begins else ""
        if " | " in name or re.match(r"[^.:]{2,40}: \S", name):
            box.append(name)
        elif 2 < len(name) <= 40 and name[0].isupper() and not re.search(r"\d", name) and re.match(r"[^A-Za-z]{0,4}\d", value):
            box.append(f"{name}: {value}")          # some boxes have the name and the value one below the other
            i += 1
        i += 1
    facts = ["", f"## {'Datos' if language == 'es' else 'Facts'}", *box] if box else []
    return "\n".join([*lines[begins:], *facts]) + mark + rest


def site_for(question):
    text = plain(question.text)
    if question.language == "es":
        return ("es.stackoverflow", "Stack Overflow en español") if CODE.search(text) else None
    return next(((site, name) for site, name, form in SITES if form.search(text)), None) if question.language == "en" else None


def fitting(question):
    """The services for a question: those that are asked first, and those for a second round."""
    text, tool = plain(question.text), question.package[0] if question.package else None
    if tool:
        return [tool], []
    if tool == "":
        return ["wikidata", "github"], ["wikipedia", "web"]
    first, later, code = ["wikipedia"], ["web"], bool(CODE.search(text))
    if question.care in ("law", "money") or question.kind == "how" and question.country:
        # The authority itself comes first.
        own = [name for name, country in (("official", question.country), ("govuk", "gb" if question.country == "gb" else "")) if country]
        return ([*own, "wikipedia"], ["web"]) if own else (["wikipedia", "official"] if question.options else ["wikipedia"], ["web"])
    if question.changes and question.names and any(form.search(text) for form, _, _ in FACTS):
        first.append("wikidata")
    if site_for(question) and (code or question.kind in ("how", "what")):
        # A community answers “how do I…” better than an encyclopedia does.
        first, later = (["exchange"], ["web", "wikipedia"]) if question.kind == "how" else (
            ["wikipedia", "exchange"], ["web"]) if code else (first, ["exchange", "web"])
    elif question.kind == "how":
        first, later = ["web"], ["wikipedia"]
    if BOOK.search(text):
        first.append("books")
    if question.care == "health" or HEALTH.search(text):
        first = ["medicine", "topics", *(["health"] if PAPERS.search(text) else []), "wikipedia"]
        later = ["web", "health"] if question.language == "en" else ["web"]
    elif PAPERS.search(text) and question.task != "learn":
        first.append("arxiv")
    if question.options:
        first.append("official")
    if question.task == "about" and question.kind == "what" and VISITS.search(text):
        first.append("travel")
    return first, later


# The services ---------------------------------------------------------------------------------------------------------------------


class Sources:
    def __init__(self, fetcher, stop, folder, searxng=""):
        """`searxng` is the address of a SearXNG that the owner runs on this computer; it then takes the place of the general web search."""
        self.fetcher, self.stop, self.searxng = fetcher, stop, searxng.rstrip("/")
        self.limits, self.alive = Limits(folder / "limits.json", stop), set()
        self.services = {"wikipedia": ("Wikipedia", self._wikipedia), "wikidata": ("Wikidata", self._wikidata),
                         "web": (("SearXNG", self._searxng) if self.searxng else ("Mwmbl", self._mwmbl)),
                         "exchange": ("Stack Exchange", self._exchange), "github": ("GitHub", self._github), "python": ("PyPI", self._pypi),
                         "npm": ("npm", self._npm), "arxiv": ("arXiv", self._arxiv), "health": ("Europe PMC", self._health),
                         "books": ("Open Library", self._books), "medicine": ("MedlinePlus", self._medicine), "topics": ("MedlinePlus", self._topics),
                         "official": ("official pages", self._official), "govuk": ("GOV.UK", self._govuk), "travel": ("Wikivoyage", self._travel)}

    def called(self, names):
        return [self.services[name][0] for name in names]

    def search(self, wanted, question, seconds=14):
        """Asks some services side by side; `wanted` is [(service, words)]. Returns the documents and the looks. A document that is not whole has
        only been found, or its beginning been read."""
        looks = [[] for _ in wanted]
        jobs = [partial(self.services[name][1], partial(self._ask, looks[i]), question, words) for i, (name, words) in enumerate(wanted)]
        documents = []
        for i, found in enumerate(together(jobs, self.stop, seconds, patience=4)):
            documents += found or []
            if found is None:
                name = self.services[wanted[i][0]][0]
                looks[i] = [Look(name, wanted[i][1], "timeout", f"{name} did not answer in time.")]
        return documents, [look for each in looks for look in each]

    def _ask(self, looks, name, url, words, make, *, age=DAY, own=False, register=False):
        """One request to one service. `make` turns its answer into documents, or raises Failed when the answer itself reports a failure. In a
        `register` each thing has its own address, so there a 404 means that the thing does not exist. Anywhere else it means that the service
        moved."""
        look, found, started = Look(name, words, url=url, checked_at=time.strftime("%Y-%m-%dT%H:%M:%S")), [], time.monotonic()
        looks.append(look)
        try:
            page = self.fetcher.fresh(url, age)
            if not page:
                with self.limits.turn(name):
                    page = self.fetcher.get(url, robots=False, own=own, seconds=10, age=age)
            look.http, look.complete = page.http, not page.cut
            if page.status == "not_found" and not register:
                raise Failed("parse_failed", f"{name} is no longer at its old address.")
            if page.status != "ok":
                raise Failed(page.status, page.detail, page.wait)
            found = make(page.body)
            look.hits, look.status = len(found), "ok" if found else "empty"
        except Failed as error:
            look.status, look.detail, look.retry_after = error.status, str(error), round(error.wait, 1)
            if error.status == "rate_limited" and look.http or error.status == "blocked":
                self.limits.rest(name, max(error.wait, 60 if error.status == "rate_limited" else 1800), look.detail)
        except (ValueError, KeyError, TypeError, AttributeError, IndexError, ElementTree.ParseError):
            look.status, look.detail = "parse_failed", f"{name} sent an answer of an unknown form."
        look.elapsed = round(time.monotonic() - started, 2)
        return found

    def _alive(self, name, looks, again):
        """A search that suddenly finds nothing at all is broken, and must not pass for one that knows nothing. Tried once in a session."""
        if looks[-1].status == "ok":
            self.alive.add(name)
        elif looks[-1].status == "empty" and name not in self.alive:
            look = looks[-1]
            again("Wikipedia")
            probe = looks.pop()
            if probe.status == "ok":
                self.alive.add(name)
            elif probe.status == "empty":
                look.status, look.detail = "parse_failed", f"{name} finds nothing at all today, so its answer means nothing."
            else:
                look.status, look.detail, look.http = probe.status, probe.detail, probe.http

    # Wikipedia and Wikidata

    def _wikipedia(self, ask, question, words, language=""):
        language, looks = language or question.language, ask.args[0]
        search = lambda text: ask("Wikipedia", self._wiki(language, generator="search", gsrsearch=text, gsrlimit=6), text,
                                  partial(self._articles, language=language))
        found = search(words)
        self._alive("Wikipedia", looks, search)
        known = any(plain(document.title) == plain(words) for document in found)
        if "Wikipedia" in self.alive and plain(words) in map(plain, question.names) and not known:
            # The search does not follow “EU AI Act” to the article “Artificial Intelligence Act”, but the address of the name does.
            named = ask("Wikipedia", self._wiki(language, titles=words), words, partial(self._articles, language=language))
            found = [*named, *(document for document in found if document.url not in {each.url for each in named})]
        return found

    @staticmethod
    def _wiki(language, **more):
        """The beginnings of up to six articles in one request, with their dates and their English titles."""
        return f"https://{language}.wikipedia.org/w/api.php?" + urlencode({
            "action": "query", "format": "json", "formatversion": 2, "redirects": 1, "prop": "extracts|revisions|pageprops|langlinks",
            "exintro": 1, "explaintext": 1, "exlimit": "max", "rvprop": "timestamp", "ppprop": "disambiguation", "lllang": "en", "lllimit": "max",
            **more})

    @staticmethod
    def _articles(body, language, whole=False):
        data = json.loads(body)
        if "error" in data:
            slow = data["error"].get("code") in ("ratelimited", "maxlag")
            raise Failed("rate_limited" if slow else "parse_failed", f"Wikipedia reports: {data['error'].get('info', 'an error')}", 60 if slow else 0)
        if "batchcomplete" not in data and "query" not in data:
            raise ValueError("neither a result nor an empty one")
        pages = sorted(data.get("query", {}).get("pages", []), key=lambda page: page.get("index", 0))
        address = lambda title: f"https://{language}.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}"
        return [Document("Wikipedia", page["title"], address(page["title"]), article(page["extract"]), language=language, whole=whole,
                         date=page.get("revisions", [{}])[0].get("timestamp", "")[:10], twin=(page.get("langlinks") or [{}])[0].get("title", ""))
                for page in pages if page.get("extract") and "disambiguation" not in page.get("pageprops", {})]

    def _wikidata(self, ask, question, words):
        """One fact with its date, such as who holds an office since when."""
        text, language = plain(question.text), question.language if question.language in ("en", "es") else "en"
        number, called = next(((number, called) for form, number, called in FACTS if form.search(text)), ("", {}))
        if not number or not question.names:
            return []
        entity = lambda **more: "https://www.wikidata.org/w/api.php?" + urlencode({"format": "json", **more})
        age = 600 if question.changes else DAY
        name = question.names[-1]
        things = ask("Wikidata", entity(action="wbsearchentities", search=name, language=language, uselang=language, type="item", limit=3), name,
                     lambda body: [(each["id"], each.get("label", name), each.get("description", "")) for each in json.loads(body)["search"]])
        for thing, label, about in things[:2]:
            facts = ask("Wikidata", entity(action="wbgetclaims", entity=thing, property=number), f"{label}: {called[language]}",
                        lambda body: _facts(json.loads(body)["claims"].get(number, [])), age=age)
            wanted, names = [value for value, *_ in facts if re.fullmatch(r"Q\d+", value)], {}
            if wanted:
                names = ask("Wikidata", entity(action="wbgetentities", ids="|".join(wanted), props="labels", languages=f"{language}|en"), label,
                            lambda body: {key: (each["labels"].get(language) or each["labels"]["en"])["value"]
                                          for key, each in json.loads(body)["entities"].items() if each.get("labels")}) or {}
            facts = [(names.get(value, value), start, when) for value, start, when in facts if value not in wanted or value in names]
            if facts:
                since, at = ("desde", "en") if language == "es" else ("since", "in")
                period = lambda start, when: f", {since} {start}" if start else f", {at} {when}" if when else ""
                lines = [f"{label} ({about}): {called[language]}: {value}{period(start, when)}." for value, start, when in facts]
                return [Document("Wikidata", label, f"https://www.wikidata.org/wiki/{thing}", "\n".join(lines), language=language, date=facts[0][2],
                                 facts={"version": facts[0][0], "date": facts[0][2], "name": label} if number == "P348" else {})]
        return []

    # The web at large

    def _mwmbl(self, ask, question, words):
        looks = ask.args[0]

        def make(body):
            return [Document(host := urlsplit(each["url"]).hostname or "", each["title"], each["url"], snippet=each.get("content") or "", whole=False,
                             trust=official.trust(host)) for each in json.loads(body)["results"]]
        search = lambda text: ask("Mwmbl", "https://api.mwmbl.org/api/v2/search/?" + urlencode({"q": text}), text, make)
        found = search(words)
        self._alive("Mwmbl", looks, search)
        return found

    def _searxng(self, ask, question, words):
        def make(body):
            data = json.loads(body)
            if not data["results"] and data.get("unresponsive_engines"):
                silent = ", ".join(str(each[0]) for each in data["unresponsive_engines"][:4])
                raise Failed("blocked", f"The search engines behind your SearXNG do not answer it: {silent}.")
            return [Document(host := urlsplit(each["url"]).hostname or "", each.get("title") or each["url"], each["url"], snippet=each.get("content")
                             or "",
                             date=day(each.get("publishedDate") or ""), whole=False, trust=official.trust(host)) for each in data["results"][:20]]
        return ask("SearXNG", f"{self.searxng}/search?" + urlencode({"q": words, "format": "json", "language": question.language}), words, make,
                   age=600, own=True)

    # Programs and code

    def _exchange(self, ask, question, words):
        site, name = site_for(question) or ("stackoverflow", "Stack Overflow")
        address = lambda path, **more: f"https://api.stackexchange.com/2.3/{path}?" + urlencode({"site": site, **more})

        def items(body):
            data = json.loads(body)
            if "error_id" in data:
                raise Failed("rate_limited" if data["error_id"] == 502 else "parse_failed", f"Stack Exchange: {data.get('error_message', '')}", 600)
            if data.get("backoff") or not data.get("quota_remaining", 1):
                self.limits.rest("Stack Exchange", data.get("backoff") or DAY / 4, "it asked for a pause")
            return data["items"]
        questions = ask("Stack Exchange", address("search/advanced", q=words, answers=1, order="desc", sort="relevance", pagesize=4), words, items)
        titles = {each["question_id"]: fragment(each["title"]) for each in questions}
        return self._answers(ask, site, name, titles, words) if titles else []

    def _answers(self, ask, site, name, titles, words):
        """The two best answers to each question: the accepted one, and those with the most votes."""
        def make(body):
            found = json.loads(body)["items"]
            best = lambda each: (-each.get("is_accepted", False), -each["score"])
            return [Document(name, title, f"https://{_host(site)}/a/{each['answer_id']}", fragment(each["body"]),
                             date=time.strftime("%Y-%m-%d", time.gmtime(each["last_activity_date"])), language="es" if site[:3] == "es." else "en")
                    for number, title in titles.items() for each in sorted((each for each in found if each["question_id"] == number), key=best)[:2]]
        return ask("Stack Exchange", f"https://api.stackexchange.com/2.3/questions/{';'.join(map(str, titles))}/answers?" + urlencode({
            "site": site, "filter": "withbody", "order": "desc", "sort": "votes", "pagesize": 12}), words, make)

    def _github(self, ask, question, words):
        api = "https://api.github.com/"
        name = question.package[1] if question.package else " ".join(question.names) or words
        plainly = lambda text: re.sub(r"\.?js$|[^a-z0-9+#]", "", plain(text))
        search = api + "search/repositories?" + urlencode({"q": f"{name} in:name", "sort": "stars", "order": "desc", "per_page": 6})
        found = ask("GitHub", search, name, lambda body: json.loads(body)["items"])
        exact = next((each for each in found if plainly(name) in (plainly(each["name"]), plainly(each["full_name"]))), None)
        if not question.package:
            return [Document("GitHub", each["full_name"], each["html_url"], f"{each['full_name']}: {each.get('description') or ''}", whole=False)
                    for each in found]
        if not exact or exact.get("stargazers_count", 0) < 100:
            return []

        def release(body):
            data = json.loads(body)
            when, text = data["published_at"][:10], f"The latest release of {exact['full_name']} on GitHub is {data['tag_name']}"
            return [Document("GitHub", f"{exact['full_name']} releases", data["html_url"], f"{text}, published on {when}.", date=when, language="en",
                             facts={"version": data["tag_name"], "date": when, "name": name})]
        return ask("GitHub", api + f"repos/{exact['full_name']}/releases/latest", exact["full_name"], release, age=600, register=True)

    def _pypi(self, ask, question, words):
        name = re.sub(r"[-_. ]+", "-", question.package[1]).lower()

        def make(body):
            data = json.loads(body)
            info, when = data["info"], (data.get("urls") or [{}])[0].get("upload_time_iso_8601", "")[:10]
            text = f"The latest version of {info['name']} on PyPI is {info['version']}" + (f", released on {when}." if when else ".")
            text += f"\nIt needs Python {info['requires_python']}." if info.get("requires_python") else ""
            return [Document("PyPI", info["name"], f"https://pypi.org/project/{name}/", f"{text}\n{info.get('summary') or ''}", date=when,
                             language="en", facts={"version": info["version"], "date": when, "name": info["name"]})]
        return ask("PyPI", f"https://pypi.org/pypi/{quote(name, safe='')}/json", name, make, age=600, register=True)

    def _npm(self, ask, question, words):
        name, registry = question.package[1].lower(), "https://registry.npmjs.org/"
        address = lambda each: f"https://www.npmjs.com/package/{each['name']}"

        def make(body):
            data = json.loads(body)
            # The search knows the day of the last version, the record of the package itself is up to a hundred times larger.
            each = next((each["package"] for each in data["objects"] if each["package"]["name"] == name), None) if "objects" in data else data
            if not each:
                return []
            when = each.get("date", "")[:10]
            text = f"The latest version of {name} on npm is {each['version']}" + (f", published on {when}." if when else ".")
            return [Document("npm", name, address(each), f"{text}\n{each.get('description') or ''}", date=when, language="en",
                             facts={"version": each["version"], "date": when, "name": name})]
        found = ask("npm", registry + "-/v1/search?" + urlencode({"text": name, "size": 8}), name, make, age=600)
        return found or ask("npm", f"{registry}{quote(name, safe='@')}/latest", name, make, age=600, register=True)

    # Papers and books

    def _arxiv(self, ask, question, words):
        atom = "{http://www.w3.org/2005/Atom}"
        said = lambda entry, name: " ".join((entry.findtext(atom + name) or "").split())

        def make(body):
            return [Document("arXiv", said(entry, "title"), said(entry, "id").replace("http://", "https://"), said(entry, "summary"),
                             date=said(entry, "updated")[:10], language="en") for entry in ElementTree.fromstring(body).iter(atom + "entry")]
        query = {"search_query": " AND ".join(f"all:{word}" for word in words.split()[:6]), "max_results": 5, "sortBy": "relevance"}
        return ask("arXiv", "https://export.arxiv.org/api/query?" + urlencode(query), words, make)

    def _health(self, ask, question, words):
        def make(body):
            return [Document(each.get("journalInfo", {}).get("journal", {}).get("title") or "Europe PMC", fragment(each["title"]),
                             f"https://doi.org/{each['doi']}" if each.get("doi") else f"https://europepmc.org/article/{each['source']}/{each['id']}",
                             fragment(each["abstractText"]), date=each.get("firstPublicationDate") or each.get("pubYear", ""), language="en")
                    for each in json.loads(body)["resultList"]["result"] if each.get("abstractText")]
        return ask("Europe PMC", "https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + urlencode({
            "query": words, "format": "json", "resultType": "core", "pageSize": 6}), words, make)

    def _books(self, ask, question, words):
        def make(body):
            return [Document("Open Library", each["title"], "https://openlibrary.org" + each["key"],
                             f"“{each['title']}” was written by {', '.join(each['author_name'][:3])}"
                             + (f" and first published in {each['first_publish_year']}." if each.get("first_publish_year") else "."), language="en")
                    for each in json.loads(body)["docs"] if each.get("author_name")]
        return ask("Open Library", "https://openlibrary.org/search.json?" + urlencode({
            "q": words, "fields": "title,author_name,first_publish_year,key", "limit": 4}), words, make)

    # Where the authority itself speaks

    def _official(self, ask, question, words):
        """Pages of the state and the laws, from a list that is kept here, so nobody is asked."""
        found = official.primary(question)
        if question.country == "ar":
            found += official.argentine(question, 3 - min(2, len(found)))
        ask.args[0].append(Look("official pages", words, "ok" if found else "empty", hits=len(found), checked_at=time.strftime("%Y-%m-%dT%H:%M:%S")))
        return found

    def _govuk(self, ask, question, words):
        def make(body):
            return [Document("GOV.UK", each["title"], "https://www.gov.uk" + each["link"], snippet=each.get("description")
                             or "", language="en", whole=False, trust=2.0)
                    for each in json.loads(body)["results"] if each["link"].startswith("/")]
        words = " ".join(word for word in words.split() if plain(word) not in ("uk", "kingdom", "united", "britain"))
        return ask("GOV.UK", "https://www.gov.uk/api/search.json?" + urlencode({"q": words, "count": 5, "fields": "title,link,description"}), words,
                   make)

    def _travel(self, ask, question, words):
        language, name = question.language if question.language in ("en", "es") else "en", question.names[-1] if question.names else words
        url = f"https://{language}.wikivoyage.org/w/api.php?" + urlencode({
            "action": "query", "format": "json", "formatversion": 2, "generator": "search", "gsrsearch": name, "gsrlimit": 3, "prop": "extracts",
            "exintro": 1,
            "explaintext": 1, "exlimit": "max"})

        def make(body):
            pages = sorted(json.loads(body).get("query", {}).get("pages", []), key=lambda page: page.get("index", 0))
            return [Document("Wikivoyage", page["title"], f"https://{language}.wikivoyage.org/wiki/{quote(page['title'].replace(' ', '_'))}",
                             page.get("extract") or "",
                             language=language, whole=False) for page in pages if plain(name) in plain(page["title"])]
        return ask("Wikivoyage", url, name, make)

    # Health: what the National Library of Medicine of the United States writes for patients, in English and Spanish

    def _medicine(self, ask, question, words):
        """The page for patients about each medicine that is named, under any of its names: paracetamol is acetaminophen there."""
        found, spanish = [], question.language == "es"
        names = [word for word in question.words if len(word) > 4 and not NO_DRUG.search(word)] + [
            plain(name) for name in question.names if " " not in name]
        for name in names[:4]:
            url = "https://rxnav.nlm.nih.gov/REST/approximateTerm.json?" + urlencode({"term": name, "maxEntries": 4})
            same = lambda body: [each["rxcui"] for each in json.loads(body)["approximateGroup"].get("candidate") or []
                                 if plain(each.get("name", "")) == name][:1]
            for number in ask("RxNorm", url, name, same, age=30 * DAY):
                url = "https://connect.medlineplus.gov/service?" + urlencode({
                    "mainSearchCriteria.v.cs": "2.16.840.1.113883.6.88", "mainSearchCriteria.v.c": number,
                    "knowledgeResponseType": "application/json",
                    "informationRecipient.languageCode.c": "es" if spanish else "en"})
                make = lambda body: [
                    Document("MedlinePlus", each["title"]["_value"], each["link"][0]["href"].partition("?")[0],
                             fragment(each.get("summary", {}).get("_value", "")), language="es" if spanish else "en", whole=False, trust=2.0)
                    for each in json.loads(body)["feed"].get("entry", [])[:1]]
                found += ask("MedlinePlus", url, name, make, age=7 * DAY)
        return found

    def _topics(self, ask, question, words):
        spanish = question.language == "es"
        wanted = {stem(word) for word in question.words} | set(stems(" ".join(question.names)))

        def make(body):
            found = []
            for entry in ElementTree.fromstring(body).iter("document"):
                parts = {each.get("name"): "".join(each.itertext()) for each in entry.iter("content")}
                text = fragment(re.sub(r"(?<=\?)(?=<)", "<br>", parts.get("FullSummary", "")))
                if not wanted & set(stems(parts.get("title", "") + " " + parts.get("altTitle", ""))):
                    continue        # it only mentions the thing somewhere
                found.append(Document("MedlinePlus", fragment(parts.get("title", "")), entry.get("url", ""), text, language="es" if spanish
                                      else "en", trust=1.6))
            return found
        for said in dict.fromkeys((words, " ".join(sorted(words.split(), key=len)[-1:]))):
            found = ask("MedlinePlus", "https://wsearch.nlm.nih.gov/ws/query?" + urlencode({
                "db": "healthTopicsSpanish" if spanish else "healthTopics", "term": said, "retmax": 3}), said, make, age=7 * DAY)
            if found:
                return found
        return []

    # Reading what was found

    def open(self, documents, seconds=20, named=False):
        """Reads pages side by side and fills in their text. `named`: the owner gave the address, so the site is not asked whether programs may."""
        looks = together([partial(self._open, document, named) for document in documents], self.stop, seconds,
                         patience=None if named else 12 if any(document.trust >= 2.5 for document in documents) else 5)
        return [look or Look(document.source, "", "timeout", f"{document.source} did not answer in time.", document.url)
                for look, document in zip(looks, documents)]

    def _open(self, document, named):
        looks, wiki = [], re.fullmatch(r"https://([a-z-]+)\.wikipedia\.org/wiki/([^?#]+)", document.url)
        if wiki and not named:
            # The page itself holds the tables and the box with the facts, which the interface leaves out.
            started, fetched = time.monotonic(), self.fetcher.get(document.url, robots=True)
            page = read(fetched, self.stop)
            if page.status == "ok" and len(page.text) > 200:
                document.text, document.date, document.whole = told_first(article(page.text), wiki[1]), page.date or document.date, True
                document.title = re.sub(r" [-–] Wikipedia.*$", "", page.title) or document.title
                document.source, document.language = "Wikipedia", wiki[1]
                return Look("Wikipedia", "", "ok", "", document.url, fetched.http, elapsed=round(time.monotonic() - started, 2),
                            checked_at=time.strftime("%Y-%m-%dT%H:%M:%S"))
            url = f"https://{wiki[1]}.wikipedia.org/w/api.php?" + urlencode({
                "action": "query", "format": "json", "formatversion": 2, "redirects": 1, "prop": "extracts|revisions", "explaintext": 1,
                "rvprop": "timestamp", "titles": unquote(wiki[2]).replace("_", " ")})
            found = self._ask(looks, "Wikipedia", url, "", partial(self._articles, language=wiki[1], whole=True))
            if found:
                document.text, document.date, document.title, document.whole = found[0].text, found[0].date, found[0].title, True
                document.source, document.language = "Wikipedia", wiki[1]
            return looks[0]
        forum = re.match(r"https?://(?:www\.)?(?:(stackoverflow|superuser|askubuntu|serverfault)\.com|(\w+)\.stackexchange\.com)/questions/(\d+)",
                         document.url)
        if forum:
            # The site refuses programs and points them to its interface.
            found = self._answers(partial(self._ask, looks), forum[1] or forum[2], document.source, {int(forum[3]): document.title}, "")
            document.text, document.whole = "\n".join(each.text for each in found), True
            document.date = found[0].date if found else ""
            return looks[0]
        started = time.monotonic()
        fetched = self.fetcher.get(document.url, robots=not named, age=300 if named else DAY)
        page = read(fetched, self.stop)
        look = Look(document.source, "", page.status, page.detail, fetched.final or document.url, fetched.http, fetched.wait, 0, not fetched.cut,
                    round(time.monotonic() - started, 2), time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(fetched.at or time.time())))
        if page.status == "ok":
            document.text = article(page.text) if ".wikivoyage.org/" in document.url else page.text
            document.whole, document.date = True, page.date or document.date
            if document.trust <= 1 and len(SELLS.findall(page.text[:8000])) > 5:
                document.trust = 0.3
            # The name of a law that is known here says more than “INFOLEG”.
            document.title, document.url = document.title if document.trust >= 2.5 else page.title or document.title, fetched.final or document.url
        return look


def _host(site):
    return f"{site}.com" if site in ("stackoverflow", "es.stackoverflow", "superuser", "askubuntu") else f"{site}.stackexchange.com"


def _facts(claims):
    """The values of a Wikidata property that hold now, as (value, since, as of), the newest first."""
    best = [claim for claim in claims if claim.get("rank") == "preferred"] or [claim for claim in claims if claim.get("rank") != "deprecated"]
    found = []
    for claim in best:
        value, more = claim["mainsnak"].get("datavalue", {}).get("value"), claim.get("qualifiers", {})
        dates = {key: _date(more[key][0].get("datavalue", {}).get("value", {})) for key in ("P580", "P585", "P577") if key in more}
        if value is None or "P582" in more:
            continue            # unknown, or ended
        if isinstance(value, dict):
            unit = UNITS.get(value.get("unit", "").rpartition("/")[2], "")
            value = value.get("id") or (f"{float(value['amount']):,.10g} {unit}".strip() if "amount" in value else _date(value))
        found.append((value, dates.get("P580", ""), dates.get("P585") or dates.get("P577") or ""))
    return sorted(found, key=lambda each: max(each[1:]), reverse=True)[:3]


def _date(value):
    """+2023-12-10T00:00:00Z, as exactly as Wikidata knows it."""
    text, exact = value.get("time", "").lstrip("+"), value.get("precision", 11)
    return text[:10] if exact >= 11 else text[:7] if exact == 10 else text[:4]
