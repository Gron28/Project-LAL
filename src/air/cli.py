"""The command `air`: a conversation, one request, or a step in a pipe.

Only what the greeting needs is loaded at once. The agent and all its parts follow while the owner reads it.
"""
from __future__ import annotations

import argparse
import locale
import os
from pathlib import Path
import sys
import threading
import time

from . import console
from .basics import VERSION, Stopped, Trouble, plain, which
from .brain import BrainError
from .claude import NAMES, Claude
from .models import called, near
from .prose import Style, clean
from .speech import Speech
from .store import Store
from .term import Lines, Plain, Simple, Terminal, earlier, finish

ENDS = {"done": 0, "answered": 0, "partial": 1, "failed": 1, "declined": 1, "stopped": 130}
STAYS = 20              # seconds that a drawing stays when nobody can press Enter
EXAMPLES = """\
examples:
  air                                     a conversation
  air "open the calculator and press 7"   one request
  air "research which e-bikes last longest"
  type notes.txt | air "summarize this"   (on Linux and macOS: cat notes.txt | air ...)
  air call                                a window to talk with it: it listens, answers aloud and works meanwhile
  air shortcut                            puts “LAL Air” on the desktop, which opens the call ("air shortcut remove" takes it away)
  air help                                what you can say, with examples
  air bar                                 a request line over any program, opened with a shortcut
  air setup                               look whether the model can be used
  air doctor                              check everything

ends with 0 when it was done or answered, 1 when not, 2 for wrong use, 3 when something has to be set up, 130 when it was stopped"""


class Options(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(2, f"air: {message}. A request with such signs in it goes into quotes: air \"what does ls -l do?\"\n")


def parser():
    about = "LAL Air, an assistant for the whole computer. Claude thinks for it, through your own Claude Code, or a model on your computer."
    made = Options(prog="air", description=about, epilog=EXAMPLES,
                   formatter_class=argparse.RawDescriptionHelpFormatter)
    made.add_argument("request", nargs="*", help="what to do, in your own words; without it a conversation begins")
    made.add_argument("-f", "--folder", help="the folder to work in, for code and files (otherwise the current one)")
    made.add_argument("-m", "--model", help=f"which model thinks this time: {', '.join(NAMES)}, or the name of one on this computer")
    web = made.add_mutually_exclusive_group()
    web.add_argument("--online", action="store_true", help="may read public web pages without asking, this time")
    web.add_argument("--offline", action="store_true", help="may not read web pages, this time")
    made.add_argument("--no-screen", action="store_true", help="neither reads nor uses the programs on the screen, this time")
    made.add_argument("--plain", action=argparse.BooleanOptionalAction,
                      help="line by line, without a part that changes: for screen readers and simple terminals")
    made.add_argument("--json", action="store_true", help="every event as one line of JSON, for other programs")
    made.add_argument("-q", "--quiet", action="store_true", help="only the answer")
    made.add_argument("--version", action="version", version=f"LAL Air {VERSION}")
    return made


def main(argv=None):
    """Returns the exit code. Whatever goes wrong is told in one sentence."""
    try:
        code = start(parser().parse_intermixed_args(argv))
    except KeyboardInterrupt:
        code = 130
    except (Trouble, BrainError) as problem:
        complain(told(problem))
        code = 3
    except Exception as error:
        store = Store()
        complain(flaw(store, Speech(""), error) + (f" {store.journal}" if store.journal else ""))
        code = 1
    try:
        sys.stdout.flush()
    except (OSError, ValueError, AttributeError):
        # Whoever read the answer has gone. Python would complain about it once more at its very end.
        os.dup2(os.open(os.devnull, os.O_WRONLY), 1)
    return code


def told(problem):
    """What is wrong, and how to repair it."""
    return " ".join(part for part in (str(problem), getattr(problem, "fix", "")) if part)


def flaw(store, say, error):
    """A mistake of LAL Air itself: the details for whoever repairs it go into the journal, and the owner gets one sentence."""
    import traceback
    store.write_down("flaw", trace="".join(traceback.format_exception(error)))
    return say("flaw", error=f"{type(error).__name__}: {error}")


def complain(text):
    """One sentence about what is wrong, in a window when it was opened from the desktop, where no terminal could show it."""
    text = clean(text)
    if sys.stderr is None and sys.platform == "win32":
        import ctypes
        ctypes.WinDLL("user32").MessageBoxW(None, text, "LAL Air", 0x10010)      # the sign of an error, and in front
        return
    try:
        print(text, file=sys.stderr, flush=True)
    except (OSError, ValueError, AttributeError):
        pass
    if sys.platform == "linux" and sys.argv[1:2] in (["call"], ["bar"]) and not any(stream and stream.isatty() for stream in (sys.stdin, sys.stderr)):
        import subprocess
        for box in (["zenity", "--error", "--no-markup", "--title=LAL Air", f"--text={text}"], ["kdialog", "--title", "LAL Air", "--error", text],
                    ["notify-send", "--urgency=critical", "LAL Air", text], ["xmessage", "-center", text]):
            if which(box[0]):
                subprocess.Popen(box, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                break


def start(options):
    for stream in (sys.stdout, sys.stderr):
        if stream and stream.isatty():
            stream.reconfigure(errors="replace")
        elif stream:
            stream.reconfigure(encoding="utf-8", errors="replace")      # Windows would use an old code page, which has no emoji and few accents
    store = Store()
    threading.excepthook = lambda failed: flaw(store, Speech(""), failed.exc_value)     # it would be printed into the middle of the conversation
    if store.problem:
        complain(store.problem)
    if options.request in (["doctor"], ["setup"]):
        from . import doctor
        return (doctor.report if options.request == ["doctor"] else doctor.setup)(store, Style(*console.looks()))
    if options.request in (["help"], ["ayuda"]):
        print(HELPS[options.request == ["ayuda"]])
        return 0
    try:
        store.data()
    except OSError as error:
        raise Trouble(f"LAL Air cannot use its folder {store.home} ({error.strerror or error}).",
                      "Give yourself the right to write there, or name another folder in the variable LAL_AIR_HOME.") from error
    if options.folder and not Path(options.folder).expanduser().is_dir():
        complain(f"There is no folder {options.folder}")
        return 2
    for key, value in (("online", "yes" if options.online else "no" if options.offline else ""), ("screen", "no" if options.no_screen else "")):
        if value:
            store.for_now(key, value)
    if options.model:
        own_one = options.model not in NAMES
        for key, value in (("mind", options.model), ("far_on", "no"), ("online_mind", "")) if own_one else (("online_mind", options.model),):
            store.for_now(key, value)
    if own := {("bar",): bar, ("call",): call, ("voice",): voice, ("voice", "better"): better, ("voice", "usual"): usual_voice,
               ("shortcut",): shortcut,
               ("shortcut", "remove"): lambda store: shortcut(store, away=True)}.get(tuple(options.request)):
        return own(store)
    request, material = " ".join(options.request).strip(), piped(bool(options.request))
    if material is None:
        complain("What came through the pipe is no text. Name the file in the request instead: air \"summarize report.pdf\"")
        return 2
    if not request:
        request, material = material.strip(), ""
    folder = Path(options.folder).expanduser() if options.folder else None
    if console.a_person_is_there() and not options.json and not (options.quiet and request):
        return converse(store, options.plain, folder, request)
    if not request:
        parser().print_usage(sys.stderr)
        return 2
    return once(store, Lines() if options.json else Plain(Style(*console.looks(sys.stderr)), options.quiet), folder, request, material)


def bar(store):
    """The request line over any program."""
    try:
        from .bar import run
    except ImportError:
        raise Trouble("The request bar is not part of this installation.", "Type requests here instead: air") from None
    return run(store) or 0


def call(store):
    """The window in which the owner talks with LAL Air."""
    from .call import run
    return run(store) or 0


def shortcut(store, away=False):
    """“LAL Air” on the desktop, which opens the call."""
    from . import shortcut as entry
    print((entry.remove if away else entry.put)(lang=usual(earlier(store.data() / "history.jsonl"), store["language"]).lang))
    return 0


def voice(store):
    """Gets what hearing needs, after asking, and says whether everything is there. The microphone stays closed."""
    from .voice import Ears
    person, lang = Plain(Style(*console.looks(sys.stderr))), usual(earlier(store.data() / "history.jsonl"), store["language"]).lang
    ears = Ears(store.data("voice"), lang)
    if not ears.fetch(person):
        return 1
    if problem := ears.ready():
        complain(problem)
    return 3 if problem else 0


def better(store):
    """Gets the better voice, after asking."""
    from .voice.better import fetch
    person, lang = Plain(Style(*console.looks(sys.stderr))), usual(earlier(store.data() / "history.jsonl"), store["language"]).lang
    return 0 if fetch(person, store.data("voice"), lang, threading.Event()) else 1


def usual_voice(store):
    """Takes the better voice away again."""
    from .voice.better import Voices
    from .voice.says import Say
    Voices(store.data("voice")).remove()
    complain(Say(usual(earlier(store.data() / "history.jsonl"), store["language"]).lang)("usual voice"))
    return 0


def session(owner, store, stop, folder=None):
    from .agent import Agent
    agent = Agent(owner, store, stop, folder=folder)
    agent.brain.starts = True
    return agent


def converse(store, plainly, folder, request):
    """In a terminal. With a request only until that is over."""
    if sys.platform == "win32":
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")       # Git Bash sends this through its pipe
    style, stop, file = Style(*console.looks()), threading.Event(), store.data() / "history.jsonl"
    say, aloud = usual(earlier(file), store["language"]), plainly is None and console.read_aloud()
    screen = None if plainly or aloud else console.find()
    keep = lambda: keeps(terminal.agent)
    if screen:
        terminal = Terminal(screen, style, stop, history=file, say=say, keeps=keep)
    else:
        terminal = Simple(style, stop, say=say, keeps=keep)
    terminal.commands = commands(store, terminal)

    def load():
        agent = session(terminal, store, stop, folder)
        agent.lasts = not request
        if not request:
            if left := agent.greeting():
                terminal.tell("note", left)
            if agent.is_project():
                terminal.tell("note", say("hello, project", name=agent.folder.name))
            threading.Thread(target=agent.prepare, daemon=True).start()
            agent.part("quick").remind.begin()          # what was missed is told now, and what is due later in time
        return agent
    hello = "" if request else "\n".join([f"**LAL Air** · {called(store)}".rstrip(" ·"), say("hello"), *([say("hello, plain")] if aloud else [])])
    try:
        last = terminal.run(load, request, hello, once=bool(request))
    except OSError as problem:
        raise Trouble(str(problem)) from problem
    finally:
        if terminal.agent:
            terminal.agent.close()
    return end_of(last) if request else 0


def once(store, owner, folder, request, material):
    """One request without a terminal."""
    agent, owner.say = session(owner, store, threading.Event(), folder), Speech(request)
    agent.at_terminal = any(console.somebody_at(stream) for stream in (sys.stdin, sys.stdout, sys.stderr))
    try:
        last = finish(lambda: agent.handle(request, material), agent.halt)
        if last and last.outcome != "stopped":
            stay(agent, owner, console.somebody_at(sys.stdin))
    finally:
        agent.close()
    return end_of(last)


def stay(agent, owner, person):
    """A drawing or a reminder goes with the program, so it ends after them."""
    before = ""
    while kept := keeps(agent):
        if kept[0] != before:
            before, end = kept[0], time.monotonic() + STAYS
            words = owner.say(before) if person or not kept[1] else owner.say("drawing stays, seconds", seconds=STAYS)
            if person:
                complain(words)         # also when only the answer was wanted: somebody waits here
                if kept[1]:
                    threading.Thread(target=lambda: (sys.stdin.readline(), agent.guide.wipe()), daemon=True).start()
            else:
                owner.tell("note", words)
        if kept[1] and not person and time.monotonic() > end:
            return
        time.sleep(0.2)


def keeps(agent):
    """What would be lost when the program ended now: (the sentence about it, whether Enter lets it go), or ()."""
    if not agent:
        return ()
    quick, guide = agent.parts.get("quick"), agent.guide
    if quick and quick.timers:
        return "timer stays", False
    return ("drawing stays", True) if guide and guide.shown else ()


def end_of(result):
    if not result:
        return 130
    return 3 if result.data.get("setup") else ENDS[result.outcome]


def usual(said, chosen=""):
    """The language the owner has chosen for calls, or wrote in last, or the one of this computer."""
    if chosen:
        return Speech(lang=chosen)
    said = [line for line in said if not line.startswith("/")][-5:]
    if said:
        return Speech(" ".join(said))
    if sys.platform == "win32":
        import ctypes
        spanish = ctypes.WinDLL("kernel32").GetUserDefaultUILanguage() & 0x3FF == 10
    else:
        spanish = (os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or "").startswith("es")
    return Speech(lang="es" if spanish else "en")


def piped(asked):
    """What comes in through a pipe, or None when it is no text. Some programs leave an empty pipe open for ever, so with a request it is not
    waited for."""
    if not sys.stdin or console.somebody_at(sys.stdin):
        return ""
    data = []
    reader = threading.Thread(target=lambda: data.append(sys.stdin.buffer.read()), daemon=True)
    reader.start()
    reader.join(3 if asked else None)
    if not data:
        complain("Nothing came through the pipe within 3 seconds; going on without it.")
        return ""
    raw = data[0]
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace")
    if b"\0" in raw[:8000]:
        return None
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode(locale.getencoding(), "replace")


# Commands of the conversation ---------------------------------------------------------------------------------------------------------

HELPS = ("""\
Say it in your own words, in English or Spanish. For example:

- **Talk to me:** a double click on “LAL Air” on the desktop starts a call, or `air call` in a terminal
- **Use the computer:** open the calculator and press 7 · open Paint and draw a red circle · turn on dark mode · write a note that says buy milk
- **Show me:** where is the export button? · teach me how to make a table here · summarize this page
- **Research:** research which e-bikes last longest · what is the latest Python version?
- **Draw:** draw a bar chart of 3, 5 and 9 · draw how a bill becomes law
- **Make:** write a letter to my landlord as a Word file · make a spreadsheet for my budget
- **Code:** explain this project · fix the failing test (start me in the project's folder)
- **Files:** sort my downloads by type · find the biggest files on my desktop
- **Remind me:** remind me tomorrow at nine to take the pills · every Monday at eight · what do I have today? · tell me when the download is finished
- **Calendar and mail:** put the dentist in my calendar on Friday at 5 · draft an email to ana@example.com saying I am late
- **Small things:** 15% of 80 · volume to 40 · remind me in 10 minutes to call Ana · take a screenshot · why is my computer so slow?

Esc twice stops everything, from any program. Before something is sent, bought, deleted or installed, I ask.""", """\
Decilo con tus palabras, en español o en inglés. Por ejemplo:

- **Hablarme:** un doble clic en “LAL Air” en el escritorio empieza una llamada, o `air call` en una terminal
- **Usar la computadora:** abrí la calculadora y presioná 7 · abrí Paint y dibujá un círculo rojo · activá el modo oscuro · anotá comprar leche
- **Mostrarte:** ¿dónde está el botón de exportar? · enseñame a hacer una tabla acá · resumime esta página
- **Investigar:** investigá qué bicicletas eléctricas duran más · ¿cuál es la última versión de Python?
- **Dibujar:** dibujá un gráfico de barras de 3, 5 y 9 · dibujá cómo se aprueba una ley
- **Crear:** escribí una carta a mi casero en Word · haceme una planilla para mi presupuesto
- **Código:** explicame este proyecto · arreglá la prueba que falla (abrime en la carpeta del proyecto)
- **Archivos:** ordená mis descargas por tipo · encontrá los archivos más grandes del escritorio
- **Recordarte:** recordame mañana a las nueve tomar la pastilla · todos los lunes a las ocho · ¿qué tengo hoy? · avisame cuando termine la descarga
- **Calendario y correo:** poné el dentista en mi calendario el viernes a las 5 · redactá un mail para ana@example.com que diga que llego tarde
- **Cosas chicas:** 15% de 80 · volumen al 40 · recordame en 10 minutos llamar a Ana · sacá una captura · ¿por qué anda lenta la compu?

Esc dos veces detiene todo, desde cualquier programa. Antes de enviar, comprar, borrar o instalar algo, te pregunto.""")
SPANISH = {"yes": "sí", "ask": "preguntar"}             # the values of settings
MEANT = {**{plain(there): value for value, there in SPANISH.items()}, "on": "yes", "off": "no", "always": "yes", "siempre": "yes",
         "never": "no", "nunca": "no", "pregunta": "ask"}                                           # what else is understood for them
HOLDERS = ("ctrl", "alt", "shift", "win")
OTHER_NAMES = {"control": "ctrl", "strg": "ctrl", "windows": "win", "super": "win", "cmd": "win", "meta": "win", "mayus": "shift",
               "espacio": "space", "return": "enter"}
LAST = ("space", "enter", "tab", "home", "end", "insert", *(f"f{i}" for i in range(1, 13)))


def shortcut_from(text):
    """“Control + Shift + Space” as ctrl+shift+space, or "" when it is no combination that could be a shortcut."""
    keys = [OTHER_NAMES.get(key, key) for key in plain(text).replace("+", " ").replace("-", " ").split()]
    held, last = [key for key in HOLDERS if key in keys[:-1]], keys[-1] if keys else ""
    good = len(held) == len(keys) - 1 and set(held) - {"shift"} and (len(last) == 1 and last.isalnum() or last in LAST)
    return "+".join([*held, last]) if good else ""


def commands(store, terminal):
    """{name: ((what it does, the same in Spanish), function(argument) -> text)}. Settings that are changed here are kept."""

    def here(english, spanish):
        return spanish if terminal.say.column else english

    def agents(name):
        return lambda text: terminal.agent.command(name, text, terminal.say) or ""

    def pick(key, allowed, english, spanish, after=lambda: None):
        def run(text):
            wanted, name = MEANT.get(plain(text), plain(text)), lambda value: here(value, SPANISH.get(value, value))
            names = ", ".join(map(name, allowed))
            if wanted and wanted not in allowed:
                return here("One of these: ", "Una de estas: ") + names
            if wanted:
                store.set(key, wanted)
                after()
            return f"{here(english, spanish)}: **{name(store[key])}**" + ("" if wanted else f" ({here('of', 'de')}: {names})")
        return run

    def start_map():
        from . import filemap
        filemap.start(store)                    # makes the map, or deletes it

    def help_(_):
        column = terminal.say.column
        if isinstance(terminal, Terminal):
            rows = here("**Commands:** ", "**Comandos:** ") + " ".join(f"/{name}" for name in [*made, "quit"]) + ". "
            return "\n\n".join([HELPS[column], terminal.say("keys"),
                                rows + here("Type / to see what each one does.", "Escribí / para ver qué hace cada uno.")])
        rows = [f"- /{name}: {about[column]}" for name, (about, _) in made.items()]
        return "\n".join([HELPS[column], "", *rows, f"- /quit: {terminal.say('/quit')}"])

    def model(text):
        brain, wanted = terminal.agent.brain, text.strip()          # the talk goes on with another one from the next request
        if name := next((name for name in NAMES if plain(wanted) in (name, f"claude {name}")), ""):
            store.set("online_mind", name)
            brain.online = Claude(name)
            return f"**{brain.online.called}**"
        try:
            names, wrong = near(store, brain, terminal.say).installed(), ""
        except BrainError as problem:
            names, wrong = [], f"\n{problem}"
        fitting = [name for name in names if wanted == name] or [name for name in names if wanted and name.startswith(wanted)]
        if len(fitting) == 1:
            for key, value in (("mind", fitting[0]), ("far_on", "no"), ("online_mind", "")):
                store.set(key, value)
            brain.online = None
            brain.take("", fitting[0])
            return f"**{fitting[0]}**"
        those = f"{', '.join(NAMES)}. {here('On this computer', 'En esta computadora')}: {', '.join(names) or '–'}"
        if wanted:
            return here("One of these: ", "Uno de estos: ") + those + wrong
        return f"**{called(store)}** ({here('of', 'de')}: {those})"

    def setup(_):
        from . import doctor
        found = doctor.thinks(store, threading.Event(), doctor.Say(store, terminal.say.lang))
        return f"{found.what}: {found.detail} {found.fix}".strip()

    def files(_):
        folder = store.outbox()
        latest = sorted((path for path in folder.iterdir() if path.is_file()), key=lambda path: path.stat().st_mtime, reverse=True)[:8]
        return here("Finished files go to", "Los archivos terminados van a") + f" {folder}" + "".join(f"\n- {path.name}" for path in latest)

    def avoid(text):
        text, names = text.strip(), store["avoid"]
        if text:
            rest = [name for name in names if name.lower() != text.lower()]
            store.set("avoid", rest if len(rest) < len(names) else [*names, text])
            if terminal.agent.desk:
                terminal.agent.desk.leave_alone(store["avoid"])
        left = here("I leave alone, and never read: ", "Dejo en paz, y nunca leo: ") + ", ".join(store["avoid"])
        return "\n".join([left if store["avoid"] else here("Nothing is left alone.", "No hay nada que evite."),
                          here("Add or remove a program or a window title: /avoid NAME",
                               "Agregar o quitar un programa o un título de ventana: /avoid NOMBRE")])

    def shortcut(text):
        text = text.strip()
        wanted = shortcut_from(text)
        if text and not wanted and plain(text) not in ("none", "no", "off", "ninguno", "nada"):
            return here("That is no shortcut. Example: /shortcut ctrl+alt+a, or /shortcut none",
                        "Eso no es un atajo. Ejemplo: /shortcut ctrl+alt+a, o /shortcut ninguno")
        if text:
            store.set("shortcut", wanted)
        if not store["shortcut"]:
            return here("No keys open the request bar. Choose some with /shortcut KEYS",
                        "Ninguna tecla abre la barra de pedidos. Se eligen con /shortcut TECLAS")
        return here(f"**{store['shortcut']}** opens the request bar while “air bar” runs. A change counts from its next start.",
                    f"**{store['shortcut']}** abre la barra de pedidos mientras “air bar” está en marcha. Un cambio vale desde su próximo inicio.")

    def headset(text):
        wanted = {"none": "", "no": "", "off": "", "ninguno": "", "nada": "", "anterior": "previous", "siguiente": "next", "pausa": "pause",
                  "play": "pause"}.get(plain(text), plain(text))
        if text.strip() and wanted not in ("", "previous", "next", "pause"):
            return here("One of these: /headset previous, next, pause, or none", "Uno de estos: /headset anterior, siguiente, pausa, o ninguno")
        if text.strip():
            store.set("headset", wanted)
        if not store["headset"]:
            return here("No button of a headset belongs to me. Choose one with /headset previous",
                        "Ningún botón de los auriculares es mío. Se elige con /headset anterior")
        return here(f"**{store['headset']}** on your headset opens the microphone of a call. A change counts when the call window opens the next time.",
                    f"**{store['headset']}** en tus auriculares abre el micrófono de una llamada. Un cambio vale cuando la ventana se abra de nuevo.")

    heard = {}                      # the ears for each language, so that the second time is quick

    def voice(_):
        """Listens once, and then does what was said."""
        from .voice import Ears
        agent, lang = terminal.agent, terminal.say.lang
        terminal.stop.clear()
        ears = heard.get(lang) or heard.setdefault(lang, Ears(store.data("voice"), lang, terminal.stop))
        if ears.missing() and not ears.fetch(terminal):
            return here("All right, I got nothing.", "Está bien, no descargué nada.")
        agent.hush()                # or it would hear itself
        terminal.tell("status", here("I am listening. I notice when you have finished.", "Te escucho. Me doy cuenta cuando terminaste."))
        partly = None if isinstance(terminal, Simple) else lambda text: terminal.tell("status", text)
        said = ears.listen(on_part=partly)
        if not said:
            return here("I heard nothing.", "No escuché nada.")
        terminal.tell("note", f"“{said}”")
        terminal.told = ""
        agent.handle(said)
        return ""

    def aloud(text):
        told = pick("aloud", ("yes", "no"), "Reading my answers aloud", "Leer mis respuestas en voz alta")(text)
        problem = terminal.agent.mouth(terminal.say.lang).ready() if text and store["aloud"] == "yes" else ""
        return f"{told}\n{problem}".strip()

    def doctor(_):
        from . import doctor
        for finding in doctor.check(store, terminal.agent.stop, terminal.agent.screen):
            terminal.tell("act", f"**{finding.what}:** {finding.detail}" + (f" {finding.fix}" if finding.fix else ""), ok=finding.good is not False)
        return ""

    def safe(run):
        """A command that fails must not take the conversation with it."""
        def run_(text):
            try:
                return run(text)
            except Stopped:
                raise
            except (Trouble, BrainError) as problem:
                return told(problem)
            except Exception as error:
                return flaw(store, terminal.say, error)
        return run_

    made = {
        "help": (("what I can do, with examples", "lo que puedo hacer, con ejemplos"), help_),
        "voice": (("speak instead of typing", "hablar en vez de escribir"), voice),
        "aloud": (("whether I read my answers aloud: yes or no", "si leo mis respuestas en voz alta: sí o no"), aloud),
        "undo": (("take back the last change to code, files or documents", "deshacer el último cambio en código, archivos o documentos"),
                 agents("undo")),
        "copy": (("put my last answer into the clipboard", "copiar mi última respuesta al portapapeles"), agents("copy")),
        "clear": (("remove my drawings from the screen", "borrar mis dibujos de la pantalla"), agents("clear")),
        "new": (("begin a new conversation", "empezar una conversación nueva"), agents("new")),
        "folder": (("the folder I work in; /folder PATH changes it", "la carpeta en la que trabajo; /folder RUTA la cambia"), agents("folder")),
        "files": (("where finished files go", "dónde quedan los archivos terminados"), files),
        "remember": (("what you always want; /remember TEXT adds to it", "lo que siempre querés; /remember TEXTO agrega algo"), agents("remember")),
        "forget": (("/forget WORDS drops what contains them; /forget history deletes what I wrote down about you",
                    "/forget PALABRAS borra lo que las contiene; /forget historial borra lo que anoté sobre vos"), agents("forget")),
        "map": (("whether I keep a list of the names of your files, to find them at once: yes or no",
                 "si guardo una lista de los nombres de tus archivos, para encontrarlos enseguida: sí o no"),
                pick("map", ("yes", "no"), "A map of the names of your files", "Un mapa de los nombres de tus archivos", start_map)),
        "online": (("may I read public web pages: yes, no or ask", "si puedo leer páginas web públicas: sí, no o preguntar"),
                   pick("online", ("ask", "yes", "no"), "Reading public web pages", "Leer páginas web públicas")),
        "screen": (("may I read and use the programs on the screen: yes or no", "si puedo leer y usar los programas de la pantalla: sí o no"),
                   pick("screen", ("yes", "no"), "Reading and using the programs on the screen", "Leer y usar los programas de la pantalla",
                        lambda: terminal.agent.forget_screen())),
        "avoid": (("programs and windows that I must leave alone", "programas y ventanas que no debo tocar"), avoid),
        "shortcut": (("the keys that open the request bar; /shortcut KEYS changes them",
                      "las teclas que abren la barra de pedidos; /shortcut TECLAS las cambia"), shortcut),
        "headset": (("the button of your headset that opens the microphone of a call; /headset previous chooses it",
                     "el botón de tus auriculares que abre el micrófono de una llamada; /headset anterior lo elige"), headset),
        "model": (("which model thinks; /model NAME changes it, such as /model opus", "qué modelo piensa; /model NOMBRE lo cambia, como /model opus"),
                  model),
        "setup": (("look whether the model can be used", "revisar si el modelo se puede usar"), setup),
        "doctor": (("check that everything works", "revisar que todo funcione"), doctor),
    }
    return {name: (about, safe(run)) for name, (about, run) in made.items()}
