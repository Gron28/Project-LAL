"""A desktop behind a helper process.

Reading controls, pressing them and drawing over the screen need another language or another Python on each system. That part is a small
program of its own. It gets one JSON object per line and answers with one per line, so a program that hangs or a crash there can never
take the conversation with it. The format is described in docs/air/design.md.
"""
from __future__ import annotations

import base64
import json
import math
import os
import queue
import re
import subprocess
import sys
import threading
import time
from contextlib import suppress

from ..basics import App, Change, Element, Snap, Trouble, View, Window, clean
from ..core.kinds import Pane, Sent, Shot, Spot, Stir
from ..brain import Stopped
from ..places import whole_names
from ..panel import pages, words
from ..speech import CALL
from .port import Desktop, Refused

ICON = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "icon", "lal-air.ico")
IN_CALL = ("listening", "hearing", "thinking", "working", "speaking", "muted", "changing")
KEPT = ("call", "call state", "call cards")     # what the window shows also in the next conversation
LASTS = 5       # seconds; a helper that ends sooner during a call would end again

# How long each request may take before the helper counts as stuck.
PATIENCE = {"look": 12, "apps": 30, "type": 120, "settle": 20, "open": 20, "openfile": 20, "paint": 20, "wipe": 1}

# What the helpers say when they refuse, for whoever writes in Spanish. {} is a name, a number or a reason. Requests that the program itself
# got wrong are not here.
SPANISH = {
    "The work was stopped.": "El trabajo se detuvo.",
    "No window is open.": "No hay ninguna ventana abierta.",
    "This window is closed.": "Esa ventana está cerrada.",
    "The window did not come to the front.": "La ventana no pasó al frente.",
    "Another window came to the front.": "Otra ventana pasó al frente.",
    "The window is at another place now.": "La ventana está en otro lugar ahora.",
    "This picture is not kept any more.": "Esa imagen ya no está guardada.",
    "“{}” came to the front.": "“{}” pasó al frente.",
    "The computer did not say how much of this was sent. Look at the screen.":
        "La computadora no dijo cuánto de esto se envió. Mirá la pantalla.",
    "A question of this program is open in front of it.": "Ese programa tiene abierta una pregunta por delante.",
    "A question of the program is open in front of it.": "El programa tiene abierta una pregunta por delante.",
    "Answer it first.": "Contestala primero.",
    "This control is not there any more.": "Ese control ya no está.",
    "This control does not exist any more.": "Ese control ya no existe.",
    "This control is switched off at the moment.": "Ese control está desactivado en este momento.",
    "“{}” is switched off at the moment.": "“{}” está desactivado en este momento.",
    "“{}” can only be read.": "“{}” solo se puede leer.",
    "“{}” is not a number.": "“{}” no es un número.",
    "“{}” goes from {} to {}.": "“{}” va de {} a {}.",
    "This control does not take this value.": "Ese control no acepta ese valor.",
    "This control did not take the text.": "Ese control no aceptó el texto.",
    "This control cannot be filled directly.": "Ese control no se puede llenar directamente.",
    "This control cannot do that.": "Ese control no puede hacer eso.",
    "This place is not on the screen.": "Ese lugar no está en la pantalla.",
    "This window is not open any more.": "Esa ventana ya no está abierta.",
    "This computer has no screen.": "Esta computadora no tiene pantalla.",
    "There is no such screen any more.": "Esa pantalla ya no está.",
    "There is not enough memory for a picture of the screen.": "No alcanza la memoria para una imagen de la pantalla.",
    "A drawing of LAL Air covers this place.": "Un dibujo de LAL Air tapa ese lugar.",
    "A mouse button is being held down.": "Hay un botón del mouse apretado.",
    "A key such as Ctrl or Shift is being held down.": "Hay una tecla apretada, como Ctrl o Shift.",
    "There is no key “{}” on this keyboard.": "Este teclado no tiene la tecla “{}”.",
    "There is no key called “{}”.": "No hay ninguna tecla que se llame “{}”.",
    "Only you can press Ctrl+Alt+Delete.": "Ctrl+Alt+Supr solo lo podés apretar vos.",
    "Windows does not let LAL Air use the mouse and the keyboard right now.": "Windows no deja que LAL Air use ahora el mouse y el teclado.",
    "The screen is locked, or Windows is asking something that only you can answer.":
        "La pantalla está bloqueada, o Windows pregunta algo que solo vos podés contestar.",
    "This window is on your list of things to leave alone.": "Esa ventana está en tu lista de cosas que no se tocan.",
    "Take it off the list “avoid” in the settings.": "Sacala de la lista “avoid” en la configuración.",
    "This window is left alone: it is on your list, or it keeps passwords.": "Esa ventana no se toca: está en tu lista, o guarda contraseñas.",
    "If it is on the list “avoid” in the settings, take it off there.": "Si está en la lista “avoid” de la configuración, sacala de ahí.",
    "This program runs with higher rights, so Windows lets only you operate it.":
        "Ese programa tiene permisos de administrador, y Windows solo te deja manejarlo a vos.",
    "Start the program without administrator rights.": "Abrí el programa sin permisos de administrador.",
    "Nothing can be drawn over this screen.": "Sobre esta pantalla no se puede dibujar.",
    "Windows cannot be used from behind here.": "Acá no se pueden usar ventanas desde atrás.",
    "This window is in front, so it belongs to the owner now.": "Esa ventana está adelante, así que ahora la usa el dueño.",
    "The owner has used this window in the last seconds.": "El dueño usó esa ventana hace unos segundos.",
    "This window is minimised, and then it shows nothing and takes nothing from behind.":
        "Esa ventana está minimizada, y así no muestra ni recibe nada desde atrás.",
    "Only the window of a program can be used from behind.": "Desde atrás solo se puede usar la ventana de un programa.",
    "Something else lies there now.": "Ahora hay otra cosa en ese lugar.",
    "This control takes a {} only from the real mouse.": "Ese control solo acepta un clic del mouse real.",
    "This program takes keys only from the real keyboard.": "Ese programa solo acepta teclas del teclado real.",
    "The frame of a window takes a click only from the real mouse.": "El marco de una ventana solo acepta un clic del mouse real.",
    "This needs a place.": "Eso necesita un lugar.",
    "This control takes a text only from the real keyboard.": "Ese control solo acepta texto del teclado real.",
    "Only single keys reach a window from behind.": "Desde atrás solo llegan teclas sueltas.",
    "The password is typed by the owner.": "La contraseña la escribe el dueño.",
    "The program does not answer.": "El programa no responde.",
    "The window of the call is not open.": "La ventana de la llamada no está abierta.",
    "The computer did not answer in time. A program may be hanging.": "La computadora no respondió a tiempo. Puede que un programa esté colgado.",
    "There is no file or folder “{}”.": "No hay ningún archivo ni carpeta “{}”.",
    "There is no program “{}” on this computer.": "En esta computadora no hay ningún programa “{}”.",
    "There is no web browser on this computer.": "En esta computadora no hay ningún navegador.",
    "This computer has no program that opens “{}”.": "Esta computadora no tiene ningún programa que abra “{}”.",
    "“{}” could not be started: {}": "“{}” no se pudo abrir: {}",
    "The screen helper could not do it: {}": "El ayudante de pantalla no pudo hacerlo: {}",
    "This desktop runs under Wayland, which lets no program read, operate or draw over the windows of others. So LAL Air cannot use the "
    "screen here; everything else works. If you can choose a session “on Xorg” or “X11” when you log in, the screen works in that one.":
        "Este escritorio usa Wayland, que no deja que un programa lea, maneje ni dibuje sobre las ventanas de otros. Por eso LAL Air no puede "
        "usar la pantalla acá; todo lo demás funciona. Si al iniciar sesión se puede elegir “Xorg” o “X11”, en esa sesión la pantalla sí funciona.",
    "The screen cannot be used, because a part of the system is missing. This installs it: {}":
        "No se puede usar la pantalla, porque falta una parte del sistema. Esto la instala: {}",
}


def in_words(lang):
    """The words of the window of a call in this language."""
    return {name: pair[lang == "es"] for name, pair in CALL.items()}


def in_spanish(text):
    """What a helper said, or the same text when there is no Spanish for it."""
    for english, spanish in SPANISH.items():
        found = re.fullmatch(re.escape(english).replace(r"\{\}", "(.+)"), text, re.S)
        if found:
            return spanish.format(*found.groups())
    return text


def window_from(data):
    return Window(str(data["id"]), data.get("title", ""), data.get("app", ""), tuple(data.get("box") or (0, 0, 0, 0)), bool(data.get("front")))


def pane_from(data):
    """A window as “shot” and “spot” tell it: what window_from() takes, with what a Pane says beside it."""
    return Pane(window_from(data), data.get("kind") or "window", *(bool(data.get(name)) for name in ("private", "higher", "away")),
                str(data.get("owner") or ""), bool(data.get("unseen")))


def box_from(data):
    return tuple(data) if data else None


def lasting(events):
    """How many seconds a list of events for `play` takes at most. A letter and a notch of the wheel have their own pace, which the helper keeps, and
    it may glide to a place and wait until a press shows."""
    seconds = 0.0
    for what, *more in events:
        if what in ("move", "push", "wait"):
            seconds += float(more[-1])
            if what == "move" and not more[-1]:
                seconds += 0.2
        elif what == "up":
            seconds += 0.25
        elif what == "text":
            seconds += 0.04 * len(more[0])
        elif what == "wheel":
            seconds += 0.03 * (abs(more[0]) + abs(more[1]))
    return seconds


def pressed(events):
    """The keys and buttons that a list of events may have down at some moment. A capital letter holds Shift."""
    keys = [event[1] for event in events if event[0] == "press"]
    return {"keys": list(dict.fromkeys([*keys, "shift"] if keys or any(event[0] == "text" for event in events) else [])),
            "buttons": list(dict.fromkeys(event[1] for event in events if event[0] == "down"))}


def element_from(data):
    return Element(str(data["key"]), data.get("role", "text"), data.get("name") or "", data.get("value") or "", frozenset(data.get("states") or ()),
                   tuple(data.get("box") or (0, 0, 0, 0)), data.get("place") or "", data.get("keys") or "")


class Link(Desktop):
    def __init__(self, command, stop=None, avoid=(), show=True, env=None, folder=None, log=None):
        """`command` starts the helper. `avoid` names programs that must stay unread and untouched. `show` lets the helper mark the place
        it presses. `log` is a file for what the helper writes besides its answers."""
        self.command, self.stopped = [str(part) for part in command], stop or threading.Event()
        self.avoid, self.show, self.env, self.folder, self.log = list(avoid), show, env, folder, log
        self.process, self.hello, self.target, self.terminal = None, {}, "", ""
        self.waiting, self.number, self.looks = {}, 0, 0
        self.lock, self.writing = threading.Lock(), threading.Lock()
        self.on_owner, self.hurry = None, False
        self.on_bar, self.bar, self.starting = None, {}, threading.RLock()
        self.on_call, self.called, self.since = None, {}, 0.0       # `called`: the requests that make the window of the call look as it does now
        self.dress, self.others = [], ()                            # how the window of the call looks, and the voices of the other language
        self.held = None            # what a `play` may have down that nobody has told the end of

    # The process -------------------------------------------------------------------------------------------------------

    def start(self, on_owner=None):
        with self.starting:         # two threads may find out at the same moment that the helper has gone
            self._start(on_owner)

    def _start(self, on_owner):
        self.on_owner = on_owner or self.on_owner
        if self.process and self.process.poll() is None:
            return
        greeting, events = queue.Queue(), queue.Queue()
        errors = open(self.log, "ab") if self.log else subprocess.DEVNULL
        try:
            self.process = subprocess.Popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors, env=self.env, cwd=self.folder,
                                            creationflags=0x08000000 if sys.platform == "win32" else 0)
        except OSError as error:
            raise Trouble(f"The screen helper cannot be started: {error}", "air doctor") from error
        finally:
            if self.log:
                errors.close()
        threading.Thread(target=self._listen, args=(self.process, greeting, events), daemon=True).start()
        threading.Thread(target=self._pass_on, args=(self.process, events), daemon=True).start()
        try:
            self.hello = greeting.get(timeout=25)
        except queue.Empty:
            self.hello = None
        if not self.hello:
            self.close()
            raise Trouble("The screen helper did not start." + (f" Its messages are in {self.log}" if self.log else ""), "air doctor")
        self.system, self.able = self.hello.get("system", ""), frozenset(self.hello.get("able") or ())
        self.notes = tuple(self.hello.get("notes") or ())
        self.leave_alone(self.avoid)
        if self.held:               # The helper before this one ended while it pressed something. A Ctrl that stays down would lock out the owner.
            held, self.held = self.held, None
            self._ask("release", needs_go=False, **held)
        if self.bar:
            self._ask("listen", needs_go=False, **self.bar)     # the helper before this one had the shortcut
        for what, data in list(self.called.values()):
            if data.get("state") in IN_CALL:
                data = {**data, "seconds": time.monotonic() - self.since}
                if work := data.get("work"):
                    data["work"] = {**work, "seconds": work.get("seconds", 0) + time.monotonic() - self.worked}
            self._ask(what, needs_go=False, **data)

    def leave_alone(self, words):
        self.avoid = list(words)
        self._ask("begin", needs_go=False, pid=os.getpid(), avoid=self.avoid, show=self.show, terminal=self.terminal, hurry=self.hurry)

    def close(self):
        process, self.process = self.process, None
        if process:
            self._end(process)

    @staticmethod
    def _end(process):
        try:
            process.stdin.close()       # the helper ends by itself when nobody talks to it any more
            process.wait(3)
        except (OSError, subprocess.TimeoutExpired):
            process.kill()
            process.wait()

    def _listen(self, process, greeting, events):
        for line in process.stdout:
            try:
                data = json.loads(line)
                if not isinstance(data, dict):
                    continue
            except ValueError:
                continue
            if data.get("event") == "hello":
                greeting.put(data)
            elif data.get("event") in ("owner", "closed"):
                what = data.get("what") or f"closed {data.get('layer', '')}"
                if what == "escape twice" and self.on_owner:
                    self.on_owner(what)             # must never wait behind anything else, and only sends
                else:
                    events.put(what)
            elif data.get("event") in ("bar", "call"):
                events.put((data["event"], data.get("what") or "", data.get("text") or "", data.get("number") or 0))
            elif "n" in data:
                with self.lock:
                    _, box = self.waiting.pop(data["n"], (None, None))
                if box:
                    box.put(data)
        process.stdout.close()
        try:
            process.wait(3)             # whoever still waits for an answer may ask again at once, and only then a new helper is started
        except subprocess.TimeoutExpired:
            process.kill()
        greeting.put(None)
        events.put(None)
        with self.lock:                 # only what was asked of this one: another helper may be at work already
            waiting = [self.waiting.pop(number)[1] for number, (asked, _) in list(self.waiting.items()) if asked is process]
        for box in waiting:
            box.put(None)

    def _pass_on(self, process, events):
        """What the owner did, told from a thread of its own: whoever hears it may ask the helper something, and the answer comes through _listen."""
        began = time.monotonic()
        while (what := events.get()) is not None:
            if self.process is not process:
                continue
            if what[:2] == ("call", "closed"):
                self.called = {}
            if isinstance(what, tuple):
                (self.on_call if what[0] == "call" else self.on_bar)(*what[1:])
            elif self.on_owner:
                self.on_owner(what)
        if self.called and self.process is process:         # It ended by itself. Nobody is listened to without a window that shows it.
            try:
                if time.monotonic() - began < LASTS:
                    raise Trouble("The window of the call does not stay open.")
                self.start()
            except Trouble:
                self.called = {}
                self.on_call("closed", "", 0)

    def _send(self, data):
        process = self.process
        if not process or process.poll() is not None:
            raise Trouble("The screen helper is not running.", "air doctor")
        try:
            with self.writing:
                process.stdin.write(json.dumps(data).encode() + b"\n")
                process.stdin.flush()
        except (OSError, ValueError) as error:
            raise Trouble(f"The screen helper ended unexpectedly: {error}", "air doctor") from error

    def _ask(self, what, *, needs_go=True, patience=0, **data):
        """One request and its answer. The owner's stop ends the waiting at once. `patience`: seconds that this one may take beyond the usual."""
        if needs_go and self.stopped.is_set():
            raise Stopped()
        self.start()                # again, when it has ended
        box = queue.Queue()
        with self.lock:
            self.number += 1
            number = self.number
            self.waiting[number] = self.process, box
        end = time.monotonic() + PATIENCE.get(what, 10) + patience
        self._send({"n": number, "do": what, **data})
        while True:
            try:
                answer = box.get(timeout=0.05)
                break
            except queue.Empty:
                if needs_go and self.stopped.is_set():
                    self.stop()
                    raise Stopped() from None
                if time.monotonic() > end:
                    with self.lock:
                        self.waiting.pop(number, None)
                    raise self._refused("The computer did not answer in time. A program may be hanging.", "timeout") from None
        if answer is None:
            raise Trouble("The screen helper ended unexpectedly." + (f" Its messages are in {self.log}" if self.log else ""), "air doctor")
        if not answer.get("ok"):
            kind = answer.get("kind", "failed")
            if kind == "stopped" and self.stopped.is_set():
                raise Stopped()
            raise self._refused(answer.get("error") or "The computer refused.", kind, answer.get("fix") or "")
        return answer

    def _refused(self, text, kind, fix=""):
        return Refused(in_spanish(text), kind, in_spanish(fix)) if self.lang == "es" else Refused(text, kind, fix)

    # The owner ---------------------------------------------------------------------------------------------------------

    def mine(self):
        self.terminal = str(self._ask("mine", needs_go=False).get("window") or "")

    def stop(self):
        try:
            self._send({"do": "stop"})
        except Trouble:
            pass

    def go(self):
        try:
            self._send({"do": "go"})
        except Trouble:
            pass

    def cut(self):
        try:
            self._send({"do": "cut"})
        except Trouble:
            pass

    def idle(self):
        return float(self._ask("idle").get("seconds", 1000.0))

    def acted(self):
        data = self._ask("idle")
        return float(data["acted"] if "acted" in data else (data.get("clicked") or (0, 0, 1000.0))[2])

    def clicked(self):
        click = self._ask("idle").get("clicked")
        return (int(click[0]), int(click[1]), float(click[2])) if click else None

    def pointer(self):
        place = self._ask("idle").get("pointer")
        return (int(place[0]), int(place[1])) if place else None

    # Seeing ------------------------------------------------------------------------------------------------------------

    def screens(self):
        return self._ask("screens", needs_go=False)["screens"]          # a reminder comes on the screen after the call was ended, too

    def apps(self):
        return [App(item["name"], item["key"], item.get("hint", "")) for item in self._ask("apps")["apps"]]

    def look(self, picture=0, whole=False, limit=300, part=None, window=""):
        wanted = {"picture": picture, "whole": whole, "limit": limit, **({"part": [round(n) for n in part]} if part else {}),
                  **({"window": str(window)} if window else {})}
        data = self._ask("look", **wanted)
        if data.get("deaf"):
            # Our last press opened a dialog, and until that is closed the process that pressed can read nothing of its program. Another one can.
            with self.starting:
                before = None
                if self.called and not self.bar:        # the window of a call must not blink: the next one is there before this one goes
                    before, self.process = self.process, None
                self.close()
                self.hurry = True
                self.start()
                self.hurry = False
            if before:
                self._end(before)
            data = self._ask("look", **wanted)
        windows = [window_from(item) for item in data.get("windows") or () if not item.get("own")]
        front = next((w for w in windows if (w.id == str(window) if window else w.front)), None)
        if not window:              # an act is meant for the window in front, whatever else was read
            self.target = front.id if front else ""
        self.looks, self.listed = self.looks + 1, front.title if front and front.app == "explorer" else ""
        return View(self.looks, front, windows, self._elements(data.get("elements") or ()), tuple(data.get("area") or (0, 0, 0, 0)),
                    base64.b64decode(data.get("picture") or ""), tuple(data.get("size") or (0, 0)), base64.b64decode(data.get("looks") or ""),
                    bool(data.get("cut")), data.get("stuck") or "")

    def _elements(self, items):
        elements = [element_from(item) for item in items if item]
        return whole_names(self.listed, elements) if self.listed else elements

    def settle(self, least=0.1, most=2.0):
        return bool(self._ask("settle", least=least, most=most).get("still"))

    def reread(self, element):
        return next(iter(self._elements([self._ask("reread", key=element.key).get("element")])), None)

    def under(self, x, y):
        return next(iter(self._elements([self._ask("under", x=int(x), y=int(y)).get("element")])), None)

    def snap(self, box, grid=(48, 32)):
        data = self._ask("snap", box=[round(v) for v in box], grid=list(grid))
        return Snap(data["snap"], tuple(data.get("box") or box), tuple(data.get("grid") or grid), base64.b64decode(data.get("busy") or ""),
                    base64.b64decode(data.get("mean") or ""))

    def differ(self, snap, points=(), near=4):
        data = self._ask("differ", snap=snap.number, points=[[round(x), round(y)] for x, y in points], near=near)
        return Change(tuple(data["box"]) if data.get("box") else None, float(data.get("share") or 0),
                      tuple(c == "1" for c in data.get("points") or ""), base64.b64decode(data.get("cells") or ""))

    def text(self, element=None, limit=40000):
        try:
            return self._ask("text", key=element.key if element else "", limit=limit).get("text") or ""
        except Refused:
            return super().text(element, limit)

    def read(self, element=None, limit=400_000):
        data = self._ask("text", key=element.key if element else "", limit=limit, patience=10)
        return data.get("text") or "", data.get("missing") or ""

    # Acting ------------------------------------------------------------------------------------------------------------

    def press(self, element, button="left", times=1, way=""):
        return self._ask("press", key=element.key, button=button, times=times, way=way, window=self.target).get("how", "control")

    def press_at(self, x, y, button="left", times=1):
        return self._ask("press", x=int(x), y=int(y), button=button, times=times, way="pointer", window=self.target).get("how", "pointer")

    def put(self, element, text):
        return self._ask("put", key=element.key, text=text, window=self.target).get("how", "control")

    def type(self, text):
        self._ask("type", text=text, window=self.target)

    def keys(self, combination, times=1):
        self._ask("keys", keys=combination, times=times, window=self.target)

    def scroll(self, way, amount=3, element=None):
        return self._ask("scroll", way=way, amount=amount, window=self.target, **({"key": element.key} if element else {})).get("moved")

    def drag(self, start, end):
        self._ask("drag", start=[int(v) for v in start], end=[int(v) for v in end], window=self.target)

    def stroke(self, lines, hold=""):
        lines = [[[round(x), round(y)] for x, y in line] for line in lines]
        pixels = sum(math.dist(a, b) for line in lines for a, b in zip(line, line[1:]))
        return int(self._ask("stroke", lines=lines, hold=hold, window=self.target, patience=len(lines) + pixels / 300).get("done", 0))

    def rest(self, *at):
        self._ask("hover", **({"x": round(at[0]), "y": round(at[1])} if at else {}), window=self.target)

    # The bare device ---------------------------------------------------------------------------------------------------

    def shot(self, screen=None, box=None, longest=1280, pointer=True):
        data = self._ask("shot", longest=int(longest), pointer=bool(pointer), **({} if screen is None else {"screen": int(screen)}),
                         **({"box": [round(v) for v in box]} if box else {}))
        return Shot(base64.b64decode(data.get("picture") or ""), tuple(data.get("size") or (0, 0)), tuple(data.get("area") or (0, 0, 0, 0)),
                    int(data.get("screen") or 0), [pane_from(item) for item in data.get("panes") or ()], str(data.get("front") or ""),
                    box_from(data.get("pointer")), data.get("cursor") or "", data.get("why") or "")

    def spot(self, x=None, y=None):
        at = None if x is None or y is None else (round(x), round(y))
        data = self._ask("spot", **({"x": at[0], "y": at[1]} if at else {}))
        return Spot(at, pane_from(data["pane"]) if data.get("pane") else None, element_from(data["element"]) if data.get("element") else None,
                    bool(data.get("late")))

    def stir(self, change=0.0, still=0.25, most=3.0, box=None):
        data = self._ask("stir", change=change, still=still, most=most, patience=most, **({"box": [round(v) for v in box]} if box else {}))
        return Stir(bool(data.get("changed")), bool(data.get("still")), float(data.get("took") or 0), box_from(data.get("box")),
                    tuple(map(tuple, data.get("parts") or ())), box_from(data.get("restless")),
                    None if data.get("effect") is None else tuple(map(tuple, data["effect"])))

    def aim(self, x, y):
        if "answers" in self.able and not self.stopped.is_set():        # the helper of Linux shows no companion
            with suppress(Trouble):
                self._send({"do": "aim", "x": round(x), "y": round(y)})

    def play(self, events, keys_to="", over=()):
        events = [list(event) for event in events]
        self.held = pressed(events)
        try:
            # The helper ends by itself ten seconds after the list should be over. Whoever gives up before it does leaves it typing alone.
            data = self._ask("play", events=events, keys_to=str(keys_to or ""), patience=lasting(events) + 5,
                             over=[[int(at), str(window), str(name[0]) if name else ""] for at, window, *name in over])
        except Refused as refused:
            if refused.kind != "timeout":
                self.held = None
                raise
            self.cut()              # it is alive and may still type: this ends it, and lets go of everything
            self.held = None
        except Stopped:
            self.held = None        # the helper has the stop, and lets go of everything before it does anything else
            raise
        except Trouble:
            self.start()            # it is not running any more; the next one lets go of what this one may have left down
        else:
            self.held = None
            return Sent(int(data.get("done") or 0), len(events), data.get("why") or "", data.get("text") or "", float(data.get("took") or 0),
                        int(data.get("part") or 0), data.get("heard") or "")
        unknown = "The computer did not say how much of this was sent. Look at the screen."
        return Sent(0, len(events), "unknown", in_spanish(unknown) if self.lang == "es" else unknown)

    def behind(self, window, longest=0, since=0, change=0.0, most=2.0):
        data = self._ask("behind look", window=str(window), longest=int(longest), since=int(since), change=change, most=most, patience=most)
        shot = Shot(base64.b64decode(data.get("picture") or ""), tuple(data.get("size") or (0, 0)), tuple(data.get("area") or (0, 0, 0, 0)), 0,
                    [pane_from(item) for item in data.get("panes") or ()], str(window), why=data.get("why") or "")
        return shot, {"number": 0, "changed": False, "blank": False, "theirs": "", "taken": False, "above": False,
                      **{name: data[name] for name in ("number", "changed", "blank", "theirs", "taken", "above") if name in data}}

    def behind_spot(self, window, x=None, y=None):
        at = None if x is None or y is None else (round(x), round(y))
        data = self._ask("behind spot", window=str(window), **({"x": at[0], "y": at[1]} if at else {}))
        return Spot(at, pane_from(data["pane"]) if data.get("pane") else None, element_from(data["element"]) if data.get("element") else None,
                    bool(data.get("late")))

    def behind_act(self, window, pane, what, element=None, at=None, **how):
        data = self._ask("behind act", window=str(window), pane=str(pane), act=what, key=element.key if element else "",
                         **({"name": element.name} if element and element.key else {}), **({"x": round(at[0]), "y": round(at[1])} if at else {}), **how)
        return data.get("how") or "", bool(data.get("raised"))

    def open(self, app):
        self._ask("open", key=app.key, name=app.name)

    def open_place(self, address):
        self._ask("openfile", path=str(address))

    def bring(self, window):
        done = bool(self._ask("bring", window=window.id).get("front"))
        if done:
            self.target = window.id
        return done

    def bring_terminal(self):
        return bool(self.terminal and self._ask("bring", window=self.terminal, needs_go=False).get("front"))

    def shut(self, window):
        self._ask("shut", window=window.id)

    def arrange(self, window, how):
        self._ask("arrange", window=window.id, how=how)

    # Drawing -----------------------------------------------------------------------------------------------------------

    def draw(self, layer, shapes, seconds=0, grow=0, stay=False):
        more = {**({"grow": grow} if grow else {}), **({"stay": True} if stay else {})}
        self._ask("draw", layer=layer, shapes=shapes, seconds=seconds, **more, needs_go=False)

    def wipe(self, layer=""):
        self._ask("wipe", layer=layer, needs_go=False)

    def measure(self, texts):
        wanted = [{"text": t["text"], "size": t.get("size", 14), "bold": bool(t.get("bold")), "mono": bool(t.get("mono"))} for t in texts]
        return [tuple(size) for size in self._ask("measure", texts=wanted, needs_go=False)["sizes"]] if wanted else []

    def paint(self, shapes, size, back="#ffffff"):
        return base64.b64decode(self._ask("paint", shapes=shapes, size=[int(v) for v in size], back=back, needs_go=False)["picture"])

    # The request bar ---------------------------------------------------------------------------------------------------

    def listen(self, keys, on_bar=None, hint="", earlier=()):
        self.on_bar = on_bar or self.on_bar
        wanted = {"keys": keys, "hint": hint, "earlier": list(earlier)}
        self._ask("listen", **wanted, needs_go=False)
        self.bar = wanted

    def question(self, number, text, options=(), labels=(), default="", detail=""):
        # What turns the direction of writing around would show “001” for 100 in the question.
        self._ask("question", number=number, text=clean(text), options=list(options), labels=list(labels), default=default, detail=clean(detail),
                  needs_go=False)

    def unask(self):
        self._ask("unask", needs_go=False)

    def answer(self, number=0, title="", lines=(), more=False, files=(), labels=("Copy", "Copied", "Close")):
        self._ask("answer", number=number, title=title, lines=list(lines), more=more, files=list(files), labels=list(labels), needs_go=False)

    # The call ----------------------------------------------------------------------------------------------------------

    def call(self, on_call, lang="en", keys=""):
        """Tells whether the shortcut works. Another program may have it, and the window is there all the same."""
        self.on_call = on_call
        wanted = {"lang": lang, "keys": keys, "words": in_words(lang), "panel": words(lang), "taste": self.dress, "icon": ICON}
        works = bool(self._ask("call", **wanted, needs_go=False).get("keys"))
        self.called = {**self.called, "call": ("call", {**wanted, "again": True})}      # a window that is open already keeps what it shows
        return works

    def call_language(self, lang):
        _, before = self.called.get("call", ("", {"keys": "", "icon": ICON}))
        self._show("call", "call", **{**before, "lang": lang, "words": in_words(lang), "panel": words(lang), "again": True})

    def call_dress(self, look):
        self.dress = list(look)
        if "call" in self.called:
            self.called["call"][1]["taste"] = self.dress

    def call_voices(self, lang, entries):
        self.others = lang, list(entries)

    def call_state(self, state, caption="", doing="", seconds=0, work=None):
        before = self.called.get("call state", ("", {}))[1].get("state")
        if state in IN_CALL and before not in IN_CALL:
            self.called = {name: kept for name, kept in self.called.items() if name in KEPT}      # a new conversation
        if seconds or before not in IN_CALL:
            self.since = time.monotonic() - seconds
        self.worked = time.monotonic()
        self._show("call state", "trouble" if state == "trouble" else "call state", state=state, caption=caption, doing=doing, seconds=seconds,
                   work=work)
        if state != "trouble":
            self.called.pop("trouble", None)

    def call_level(self, loud):
        try:
            self._send({"do": "call level", "loud": round(float(loud), 3)})
        except Trouble:
            pass

    def call_sound(self, rate, samples):
        if self.system == "windows":
            with suppress(Trouble):
                self._send({"do": "call sound", "rate": rate, "sound": samples})

    def call_line(self, number, who, text, kind=""):
        self._show("call line", number, number=number, who=who, text=text, kind=kind)

    def call_models(self, models):
        lang = self.called["call"][1]["lang"] if "call" in self.called else "en"
        models, others = list(models), self.others if self.others and self.others[0] != lang else ()
        # The window of Windows has pages for them, see panel.py, and the one of Linux is a menu.
        self._ask("call models", models=models, pages=pages(models, lang, others), needs_go=False)

    @property
    def cards(self):
        return self.system == "windows"

    def call_cards(self, card):
        if card:
            self._show("call cards", "call cards", card=card)
        else:
            self.called.pop("call cards", None)
            self._ask("call cards", needs_go=False)

    def call_ask(self, number, text, options=(), labels=(), default="", detail="", near=None, seconds=0):
        there = {"near": [round(v) for v in near], "seconds": round(seconds, 1)} if near else {}
        return bool(self._show("call ask", "call ask", number=number, text=text, options=list(options), labels=list(labels), default=default,
                               detail=detail, **there).get("near"))

    def call_left(self, seconds, whole):
        self._ask("call left", seconds=round(seconds, 1), whole=round(whole, 1), needs_go=False)

    def call_unask(self, yes=False):
        self.called.pop("call ask", None)
        self._ask("call unask", needs_go=False, **({"yes": True} if yes else {}))

    def _show(self, what, name, **data):
        answer = self._ask(what, needs_go=False, **data)
        if self.called:
            self.called[name] = what, data
        return answer
