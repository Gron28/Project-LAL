"""Looks at everything LAL Air needs, says in plain words what is wrong and how to repair it, and leads through the first set-up."""
from __future__ import annotations

from contextlib import suppress
from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import sys
import threading
import webbrowser

from .basics import Trouble, which
from .brain import BrainError
from .claude import program
from .owner import Owner
from .prose import inline, width, wrap
from .speech import Speech

PAGE = "https://claude.com/claude-code"

SENTENCES = {
    "Settings": ("Settings", "Ajustes"),
    "Model": ("Model", "Modelo"),
    "Screen": ("Screen", "Pantalla"),
    "Sandbox": ("Sandbox", "Caja segura"),
    "PDF files": ("PDF files", "Archivos PDF"),
    "Talking": ("Talking", "Hablar"),
    "correct settings": ("Correct or delete {path}", "Corregí o borrá {path}"),
    "not written": ("{path} cannot be written: {error}", "No se puede escribir en {path}: {error}"),
    "give the right": ("Give yourself the right to write there, or name another folder in the variable LAL_AIR_HOME.",
                       "Date permiso para escribir ahí, o poné otra carpeta en la variable LAL_AIR_HOME."),
    "pdf office": ("made with LibreOffice", "se hacen con LibreOffice"),
    "pdf browser": ("made with the web browser", "se hacen con el navegador"),
    "no pdf": ("need LibreOffice, Edge or Chrome; everything else works without them",
               "necesitan LibreOffice, Edge o Chrome; todo lo demás funciona sin ellos"),
    "then setup": ("Then run: air setup", "Después ejecutá: air setup"),
    "left alone": ("left alone, as the settings say", "no la toco, como dicen los ajustes"),
    "screen setting": ("To let LAL Air use programs, set “screen” to “yes” in {path}",
                       "Para que LAL Air use programas, poné “screen” en “yes” en {path}"),
    "no screen": ("no program can be used here", "acá no se puede usar ningún programa"),
    "doctor alone": ("In a new window, “air doctor” says why.", "En una ventana nueva, “air doctor” dice por qué."),
    "look": ("read the screen", "leer la pantalla"),
    "act": ("use programs", "usar programas"),
    "draw": ("draw over the screen", "dibujar sobre la pantalla"),
    "watch": ("notice your own hand", "notar tu propia mano"),
    "can": ("LAL Air can {parts}", "LAL Air puede {parts}"),
    "cannot": ("; it cannot {parts}", "; no puede {parts}"),
    "talks": ("it can hear you and answer aloud. The microphone is open only during a call.",
              "te puede escuchar y contestar en voz alta. El micrófono se abre solo durante una llamada."),
    "boxed": ("programs that the model writes cannot reach your files or the network",
              "los programas que escribe el modelo no llegan a tus archivos ni a la red"),
    "all well": ("LAL Air is ready.", "LAL Air está listo."),
    "not well": ("**Something is missing.** The lines with a cross say how to repair it.",
                 "**Falta algo.** Las líneas con una cruz dicen cómo arreglarlo."),
    "yes": ("Enter: yes", "Enter: sí"),
    "stopped": ("Stopped. Go on at any time with: air setup", "Detenido. Seguí cuando quieras con: air setup"),
    "entry?": ("Put “LAL Air” on the desktop? A double click opens a call: you talk, it answers aloud and works meanwhile.",
               "¿Pongo “LAL Air” en el escritorio? Con doble clic se abre una llamada: hablás, te contesta en voz alta y trabaja mientras tanto."),
    "begin": ("Begin with: **air**", "Empezá con: **air**"),
    "trying": ("Looking whether Claude Code can use this computer. No question goes to Claude for that …",
               "Reviso si Claude Code puede usar esta computadora. Para eso no se le pregunta nada a Claude …"),
    "page?": ("Shall I open its page, so that you can install it?", "¿Abro su página, para que lo instales?")}


@dataclass
class Finding:
    what: str
    good: bool | None                           # None: it works without this
    detail: str
    fix: str = ""                               # what to do; one step on each line

    def __str__(self):
        return f"{'✓' if self.good else '·' if self.good is None else '✗'} {self.what}: {self.detail}" + (f" **{self.fix}**" if self.fix else "")


class Say:
    """The sentences of this file in the language of the owner: the one they wrote in last, or the one of their computer."""

    def __init__(self, store, lang=""):
        from .cli import usual
        from .term import earlier
        self.lang = lang or usual(earlier(store.home / "history.jsonl")).lang
        self.column = int(self.lang == "es")

    def __call__(self, sentence, /, **parts):
        return SENTENCES[sentence][self.column].format(**parts)


def check(store, stop, screen=None):
    """One Finding after the other, as soon as it is known. `screen()` starts the desktop when a session has it already."""
    say = Say(store)
    yield Finding("Python", True, ".".join(map(str, sys.version_info[:3])))
    try:
        (store.data() / ".try").write_text("x", encoding="utf-8")
        (store.data() / ".try").unlink()
        repair = say("correct settings", path=store.path) if store.problem else ""
        yield Finding(say("Settings"), not store.problem, store.problem or str(store.home), repair)
    except OSError as error:
        yield Finding(say("Settings"), False, say("not written", path=store.home, error=error.strerror or error), say("give the right"))
    yield thinks(store, stop, say)
    yield desk(store, stop, screen, say)
    yield talking(store, say)
    yield box(store, stop, say)
    office = which("soffice") or which("libreoffice") or programs("LibreOffice/program/soffice.exe")
    yield Finding(say("PDF files"), True if office or browser() else None, say("pdf office" if office else "pdf browser" if browser() else "no pdf"))


def thinks(store, stop, say):
    """Whether the model that the owner has chosen can be used."""
    if store["online_mind"]:
        return connection(store["online_mind"], say)
    from .far import brain_for
    brain = brain_for(store, stop)
    brain.say, brain.starts = Speech(lang=say.lang), True
    try:
        sees = brain.can_see()
        name = brain.settings.mind
        return Finding(say("Model"), sees, name if sees else brain.say("model blind", name=name))
    except BrainError as problem:
        what, _, how = str(problem).partition("\n")
        return Finding(say("Model"), False, what, how)
    finally:
        brain.close()


def connection(model, say, **how):
    """Whether Claude can work with this computer. Claude Code is started as for a call and ended when it has asked for our tools. No question goes to
    a model, so it takes nothing from their plan."""
    from .core.claude import check as looks
    speech = Speech(lang=say.lang)
    found = looks(speech, model=model, **how)
    good, last = found[-1]
    slower = last == speech("check second")                 # it works all the same
    before = [sentence for fine, sentence in found[:-1] if not fine]
    return Finding("Claude", None if slower else good, " ".join([*before, last]))


def desk(store, stop, screen, say):
    """Whether the screen can be read, used and drawn on."""
    what = say("Screen")
    if store["screen"] == "no":
        return Finding(what, None, say("left alone"), say("screen setting", path=store.path))
    ours = None
    try:
        if screen:
            found = screen()
            if not found:
                return Finding(what, False, say("no screen"), say("doctor alone"))
        else:
            from . import desktop
            found = ours = desktop.choose(store, stop)
            found.start()
        able, missing = ([say(part) for part in ("look", "act", "draw", "watch") if (part in found.able) == there] for there in (True, False))
        detail = say("can", parts=", ".join(able)) if able else say("no screen")
        if able and missing:
            detail += say("cannot", parts=", ".join(missing))
        return Finding(what, not missing or None, detail, " ".join(found.notes))
    except Trouble as problem:
        return Finding(what, False, str(problem), problem.fix if "air doctor" not in problem.fix else "")      # which is what runs here
    finally:
        if ours:
            ours.close()


def talking(store, say):
    """Whether a call can hear the owner and answer aloud. It is an extra, so nothing here is a fault. The microphone stays closed."""
    from .voice import Ears, Mouth
    mouth = Mouth(say.lang)
    try:
        problem = Ears(store.data("voice"), say.lang).ready() or mouth.ready()
    except Trouble as trouble:
        problem = str(trouble)
    finally:
        mouth.close()
    return Finding(say("Talking"), None if problem else True, problem or say("talks"))


def box(store, stop, say):
    from .box import Box
    try:
        one = Box(stop=stop, home=store.home)
        try:
            problem = one.ready()
        finally:
            one.clean()
    except Trouble as problem:
        return Finding(say("Sandbox"), None, str(problem), problem.fix)
    return Finding(say("Sandbox"), None if problem else True, problem or say("boxed"))


def programs(tail):
    """Where Windows keeps programs."""
    tops = [os.environ.get(name) for name in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
    return [path for top in tops if top and (path := Path(top) / tail).exists()]


def browser():
    """A browser that can print a page into a PDF file, or ""."""
    for name in ("msedge", "google-chrome", "chromium", "chromium-browser", "microsoft-edge"):
        if found := which(name):
            return found
    tails = ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe")
    return next((str(path) for tail in tails for path in programs(tail)), "")


# In the terminal ----------------------------------------------------------------------------------------------------------------------

def report(store, style):
    """air doctor. Returns 0 when nothing necessary is missing."""
    good = True
    for finding in check(store, threading.Event()):
        good = good and finding.good is not False
        show(finding, style)
    say = Say(store)
    print()
    put(f"**{say('all well')}**" if good else say("not well"), style)
    return 0 if good else 3


def broad():
    """The columns for a text. A row that is too long for the window would be broken in the middle of a word."""
    return min(100, shutil.get_terminal_size((101, 24)).columns - 1)


def put(text, style, end="\n"):
    print("\n".join(wrap(inline(text), broad(), style, "  ", "  ")), end=end, flush=True)


def show(finding, style):
    sign, colour = ("done", "good") if finding.good else ("note", "warn") if finding.good is None else ("failed", "bad")
    first = f"  {style.sign(sign)} "
    rows = wrap(inline(f"**{finding.what}:** {finding.detail}"), broad(), style, first, " " * width(first))
    print("\n".join([rows[0].replace(first, f"  {style(style.sign(sign), colour)} ", 1), *rows[1:]]), flush=True)
    for step in finding.fix.splitlines():
        print("\n".join(wrap([(step, ())], broad(), style, f"    {style.sign('file')} ", "      ")), flush=True)


class Printed(Owner):
    """The owner in front of a terminal, for the set-up. Enter is the answer that is recommended."""

    def __init__(self, style, read, say):
        self.style, self.read, self.say = style, read, say

    def tell(self, kind, text="", **data):
        if "finding" in data:
            show(data["finding"], self.style)
        else:
            put(text, self.style)

    def allows(self, question, detail=""):
        if detail:
            put(detail, self.style)
        put(f"{question} ({self.say('yes')})", self.style, end=" ")
        return self.read("").strip().lower() in ("", "y", "yes", "s", "si", "sí")


def setup(store, style, read=input):
    """air setup: whether Claude Code is here, signed in, and can use this computer, or the model of the owner's own that they chose. Returns 0 when
    it can, 3 when the owner has to do something first, 130 when they left."""
    say = Say(store)
    owner = Printed(style, read, say)
    try:
        if store["online_mind"]:
            owner.tell("status", say("trying"))
        found = thinks(store, threading.Event(), say)
        if found.good is False:
            found.fix = f"{found.fix}\n{say('then setup')}".strip()
            owner.tell("note", finding=found)
            screen = sys.platform == "win32" or os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
            if screen and store["online_mind"] and not program() and owner.allows(say("page?")):
                webbrowser.open(PAGE)
            return 3
        owner.tell("act", finding=found)
        entry(store, owner, say)
        put(f"**{say('all well')}** {say('begin')}", style)
        return 0
    except (EOFError, KeyboardInterrupt):
        print()
    owner.tell("note", say("stopped"))
    return 130


def entry(store, owner, say):
    """Whether the screen can be used, and “LAL Air” on the desktop for those who would rather talk than type. LAL Air is ready without both."""
    if not store.own:
        return
    from . import shortcut
    found = desk(store, threading.Event(), None, say)
    if not found.good and store["screen"] != "no":
        owner.tell("note", finding=found)
    screen = sys.platform == "win32" or sys.platform == "linux" and os.environ.get("DISPLAY")       # which is there under Wayland as well
    with suppress(EOFError):
        try:
            if screen and found.good is not False and not shortcut.there() and owner.allows(say("entry?")):
                owner.tell("note", shortcut.put(lang=say.lang))
        except Trouble as problem:
            owner.tell("note", finding=Finding("LAL Air", None, str(problem), problem.fix))


__all__ = ["Finding", "check", "report", "setup"]
