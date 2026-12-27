"""The C half of tkinter, played for the box, where no window can open. Python's own half runs on top of it as always, so every name and every
argument is checked. When the program waits for its user, this one presses all buttons and keys, and the hours pass in a moment.
"""
import os
import re
import zlib

TK_VERSION = TCL_VERSION = "8.6"
READABLE, WRITABLE, EXCEPTION = 2, 4, 8
stage, clock = {"errors": [], "looped": False, "world": "all"}, None        # set by stage.py

# Options that the documentation in tkinter leaves out.
CLASSIC = """bd bg fg compound disabledforeground disabledbackground readonlybackground padx pady overrelief offrelief tristateimage tristatevalue state justify
activestyle invcmd vcmd proxybackground proxyborderwidth proxyrelief blockcursor endline startline inactiveselectbackground insertunfocussed tabstyle"""
THEMED = "padding borderwidth state relief"
ENTRIES = "background font foreground show exportselection justify textvariable width from invalidcommand validate validatecommand xscrollcommand"
BUTTONS = ("button", "checkbutton", "radiobutton", "ttk::button", "ttk::checkbutton", "ttk::radiobutton")
FIELDS = ("entry", "spinbox", "ttk::entry", "ttk::spinbox", "ttk::combobox")
KEYS = (("7", "7"), ("+", "plus"), ("\r", "Return"), ("\b", "BackSpace"), ("", "Left"), ("", "Right"), ("", "Up"), ("", "Down"), (" ", "space"), ("a", "a"), ("\x1b", "Escape"))

ARROWS = (("", "Up"), ("", "Left"), ("", "Down"), ("", "Right"))
OVER = re.compile(r"game over|you (?:lose|lost|win|won)|perdiste|has perdido|ganaste|has ganado|fin del juego|(?:juego|partida) terminad[oa]", re.I)
BEGIN = re.compile(r"start|begin|play|\bgo\b|new|again|inici|empe|comen|comien|jug|nuev|otra vez|arranc|▶", re.I)


class TclError(Exception):
    pass


def create(*_):
    return App()


def wrong(text):
    if text not in stage["errors"] and len(stage["errors"]) < 5:
        stage["errors"].append(text)


class Thing:
    """A widget, a window or a picture."""

    def __init__(self, path, kind):
        self.path, self.kind, self.options, self.managed, self.holder = path, kind, {}, "", path.rpartition(".")[0] or "."
        self.text, self.items, self.chosen = "", {} if kind in ("canvas", "ttk::treeview") else [], ()

    def get(self, name, default=""):
        return self.options.get(name, default)


def pairs(words):
    """-text OK -width 5 as a dictionary."""
    return {str(name).lstrip("-"): value for name, value in zip(words[::2], words[1::2])}


def flat(words):
    for word in words:
        if isinstance(word, (tuple, list)):
            yield from flat(word)
        else:
            yield word


class App:
    def __init__(self):
        self.commands, self.traces, self.binds, self.timers = {}, {}, {}, {}
        self.values = {"tk_version": TK_VERSION, "tcl_version": TCL_VERSION, "tk_library": "", "tcl_library": ""}
        self.things, self.names, self.count, self.time = {".": Thing(".", "toplevel")}, {}, 0, 0
        self.used, self.ended, self.told, self.changed, self.said = False, False, False, False, []

    # What tkinter asks for ------------------------------------------------------------------------------------------------

    def createcommand(self, name, call):
        self.commands[name] = call

    def deletecommand(self, name):
        self.commands.pop(name, None)

    def globalsetvar(self, name, value):
        self.values[str(name)] = value
        for call in list(self.traces.get(str(name), ())):
            if call in self.commands:
                self.commands[call](str(name), "", "write")

    def globalgetvar(self, name):
        if str(name) not in self.values:
            raise TclError(f'can\'t read "{name}": no such variable')
        return self.values[str(name)]

    def globalunsetvar(self, name):
        self.values.pop(str(name), None)

    setvar, getvar, unsetvar = globalsetvar, globalgetvar, globalunsetvar

    def getint(self, value):
        try:
            return int(value)
        except (TypeError, ValueError):
            raise TclError(f'expected integer but got "{value}"') from None

    def getdouble(self, value):
        try:
            return float(value)
        except (TypeError, ValueError):
            raise TclError(f'expected floating-point number but got "{value}"') from None

    def getboolean(self, value):
        word = str(value).lower()
        if word not in ("1", "0", "true", "false", "yes", "no", "on", "off"):
            raise TclError(f'expected boolean value but got "{value}"')
        return word in ("1", "true", "yes", "on")

    def splitlist(self, value):
        if isinstance(value, (tuple, list)):
            return tuple(value)
        return tuple(a or b for a, b in re.findall(r"\{([^}]*)\}|(\S+)", str(value)))

    def wantobjects(self, *_):
        return 1

    def loadtk(self):
        pass

    settrace = eval = record = wantobjects

    def mainloop(self, *_):
        stage["looped"] = True
        if not self.used:
            self.use()

    def quit(self):
        self.ended = True

    def dooneevent(self, *_):
        self.wait(10)
        return 1

    def call(self, *words):
        words = words[0] if len(words) == 1 and isinstance(words[0], tuple) else words
        words = words[:next((i for i, word in enumerate(words) if word is None), len(words))]        # as the real one: nothing counts behind a None
        first, rest = str(words[0]), words[1:]
        if first in self.things:
            return self.ask(self.things[first], *rest)
        method = getattr(self, "do_" + re.sub(r"\W+", "_", first), None)
        if method:
            return method(*rest)
        if rest and str(rest[0]).startswith("."):
            return self.make(first, str(rest[0]), pairs(rest[1:]))
        return ""

    # Widgets ----------------------------------------------------------------------------------------------------------------

    def make(self, kind, path, options):
        if (path.rpartition(".")[0] or ".") not in self.things:
            raise TclError(f'bad window path name "{path}"')
        self.things[path] = thing = Thing(path, kind)
        self.set(thing, options)
        thing.text = str(thing.get("from")) if kind.endswith("spinbox") else ""
        return path

    def known(self, kind):
        """The options of a widget, from the documentation in tkinter; None when it lists none."""
        if kind not in self.names:
            import tkinter
            from tkinter import ttk
            word = kind.removeprefix("ttk::")
            holder = next((c for name, c in vars(ttk if word != kind else tkinter).items() if name.lower() == word and isinstance(c, type)), None)
            said = re.split(r"OPTIONS|names:|options:", (holder and holder.__init__.__doc__) or "", maxsplit=1)
            more = CLASSIC if word == kind else THEMED + (" " + ENTRIES if kind in FIELDS else "")
            self.names[kind] = {*re.findall(r"[a-z]\w+", said[1].lower()), *more.split()} if len(said) > 1 else None
        return self.names[kind]

    def set(self, thing, options):
        known = self.known(thing.kind)
        for name, value in options.items():
            if known and name not in known and name != "from":
                raise TclError(f'unknown option "-{name}"')
            thing.options[name] = value

    def content(self, thing):
        """What stands in a field."""
        name = str(thing.get("textvariable"))
        return str(self.values.get(name, "")) if name else thing.text

    def write(self, thing, text):
        name = str(thing.get("textvariable"))
        thing.text = text
        if name:
            self.globalsetvar(name, text)

    def ask(self, thing, name="", *given):
        name = str(name)
        if name in ("configure", "config"):
            return self.set(thing, pairs(given)) or ""
        if name == "cget":
            return thing.get(str(given[0]).lstrip("-"), "0" if str(given[0]) in ("-width", "-height") else "")
        if name == "invoke":
            return self.press(thing)
        kind = thing.kind
        part = "field" if kind in FIELDS else {"text": "text", "listbox": "list", "canvas": "canvas", "ttk::treeview": "tree", "menu": "menu"}.get(kind, "other")
        return getattr(self, f"ask_{part}")(thing, name, *given)

    def ask_field(self, thing, name, *given):
        text = self.content(thing)
        place = lambda index: len(text) if str(index) in ("end", "insert") else max(0, min(len(text), self.getint(index)))
        locked = str(thing.get("state")) in ("readonly", "disabled")
        if name == "get":
            return text
        if name == "insert" and not locked:
            at = place(given[0])
            self.write(thing, text[:at] + str(given[1]) + text[at:])
        elif name == "delete" and not locked:
            first = place(given[0])
            self.write(thing, text[:first] + text[place(given[1]) if len(given) > 1 else first + 1:])
        elif name == "set":
            self.write(thing, str(given[0]) if given else text)
        elif name == "index":
            return place(given[0])
        elif name == "current":
            values = [str(value) for value in self.splitlist(thing.get("values", ()))]
            if not given:
                return values.index(text) if text in values else -1
            self.write(thing, values[self.getint(given[0])])
        return ""

    def ask_text(self, thing, name, *given):
        def place(index):
            """The position for “2.5”, “end”, “end-1c” or “insert linestart”."""
            index = str(index)
            at = len(thing.text) + 1 if index.startswith("end") else len(thing.text)
            if exact := re.match(r"(\d+)\.(\d+|end)", index):
                lines = thing.text.split("\n")[:int(exact[1])]
                at = sum(len(line) + 1 for line in lines[:-1]) + (len(lines[-1]) if exact[2] == "end" else min(len(lines[-1]), int(exact[2])))
            for sign, count in re.findall(r"([+-])\s*(\d+)\s*(?:c|i)", index):
                at += int(count) * (1 if sign == "+" else -1)
            return max(0, at)
        if name == "get":
            return (thing.text + "\n")[place(given[0]):place(given[1]) if len(given) > 1 else place(given[0]) + 1]
        if name == "insert" and str(thing.get("state")) != "disabled":
            at = min(place(given[0]), len(thing.text))
            thing.text = thing.text[:at] + str(given[1]) + thing.text[at:]
        elif name == "delete" and str(thing.get("state")) != "disabled":
            first = place(given[0])
            thing.text = thing.text[:first] + thing.text[place(given[1]) if len(given) > 1 else first + 1:]
        elif name == "index":
            before = thing.text[:min(place(given[0]), len(thing.text))]
            return f"{before.count(chr(10)) + 1}.{len(before) - before.rfind(chr(10)) - 1}"
        return ""

    def ask_list(self, thing, name, *given):
        place = lambda index: len(thing.items) if str(index) in ("end", "active") else self.getint(index)
        if name == "insert":
            at = place(given[0])
            thing.items[at:at] = given[1:]
        elif name == "delete":
            first = place(given[0])
            del thing.items[first:(place(given[1]) if len(given) > 1 else first) + 1]
        elif name == "get":
            return tuple(thing.items[place(given[0]):place(given[1]) + 1]) if len(given) > 1 else (thing.items[place(given[0]):] or [""])[0]
        elif name == "size":
            return len(thing.items)
        elif name == "curselection":
            return tuple(index for index in thing.chosen if index < len(thing.items))
        elif name == "selection" and given[0] in ("set", "clear"):
            thing.chosen = (place(given[1]),) if given[0] == "set" else ()
        return ""

    def ask_canvas(self, thing, name, *given):
        items = thing.items
        chosen = lambda which: [number for number, item in items.items() if str(which) in ("all", str(number)) or str(which) in item["tags"]]
        if name == "create":
            words = [word for word in given[1:]]
            cut = next((i for i, word in enumerate(words) if re.match(r"-[a-z]", str(word))), len(words))
            self.count += 1
            options = pairs(words[cut:])
            items[self.count] = {"kind": str(given[0]), "at": [float(str(x).rstrip("cimp")) for x in flat(words[:cut])], "options": options,
                                 "tags": {str(tag) for tag in self.splitlist(options.get("tags", ()))}}
            if str(options.get("window", "")) in self.things:
                self.things[str(options["window"])].managed = "canvas"
            return self.count
        if name in ("canvasx", "canvasy"):
            return float(given[0])
        if name == "find":
            if given[0] in ("withtag", "all"):
                return tuple(chosen(given[1] if len(given) > 1 else "all"))
            if given[0] in ("overlapping", "enclosed"):
                left, top, right, bottom = (float(x) for x in given[1:5])
                inside = lambda at: min(at[::2]) <= right and max(at[::2]) >= left and min(at[1::2]) <= bottom and max(at[1::2]) >= top
                return tuple(number for number, item in items.items() if item["at"] and inside(item["at"]))
            return tuple(items)[-1:]
        some = chosen(given[0]) if given else []
        if name == "delete":
            for number in [number for which in given for number in chosen(which)]:
                items.pop(number, None)
        elif name == "coords" and len(given) > 1:
            for number in some:
                items[number]["at"] = [float(x) for x in flat(given[1:])]
        elif name == "coords":
            return list(items[some[0]]["at"]) if some else []
        elif name == "move":
            for number in some:
                items[number]["at"] = [x + float(given[1 + i % 2]) for i, x in enumerate(items[number]["at"])]
        elif name == "itemconfigure":
            for number in some:
                items[number]["options"].update(pairs(given[1:]))
        elif name == "itemcget":
            return items[some[0]]["options"].get(str(given[1]).lstrip("-"), "") if some else ""
        elif name == "bbox":
            at = [x for number in some for x in items[number]["at"]]
            return (int(min(at[::2])), int(min(at[1::2])), int(max(at[::2])), int(max(at[1::2]))) if at else ""
        elif name == "gettags":
            return tuple(items[some[0]]["tags"]) if some else ()
        elif name == "type":
            return items[some[0]]["kind"] if some else ""
        elif name == "bind" and len(given) > 2:
            self.do_bind(thing.path, given[1], given[2])
        return ""

    def ask_tree(self, thing, name, *given):
        items = thing.items
        if name == "insert":
            options = pairs(given[2:])
            self.count += 1
            number = str(options.pop("id", f"I{self.count:03}"))
            items[number] = {"parent": str(given[0]), **options}
            return number
        if name == "delete":
            for number in flat(given):
                items.pop(str(number), None)
        elif name == "children":
            return tuple(number for number, item in items.items() if item["parent"] == str(given[0]))
        elif name == "exists":
            return int(str(given[0]) in items)
        elif name == "selection":
            if len(given) > 1:
                thing.chosen = tuple(str(number) for number in flat(given[1:]))
            return thing.chosen
        elif name == "item" and str(given[0]) in items:
            item = items[str(given[0])]
            told = {key: self.splitlist(value) if key == "values" else value for key, value in item.items() if key != "parent"}
            if len(given) == 2:
                return told.get(str(given[1]).lstrip("-"), "")
            item.update(pairs(given[1:]))
            return tuple(word for key, value in told.items() for word in (f"-{key}", value))
        return ""

    def ask_menu(self, thing, name, *given):
        if name == "add":
            thing.items.append(pairs(given[1:]))
        elif name in ("entryconfigure", "entrycget", "index", "delete"):
            return 0 if name == "index" else ""
        return ""

    def ask_other(self, thing, name, *given):
        if name == "get":
            return thing.text or thing.get("from", 0) or 0
        if name == "set":
            thing.text = given[0] if given else thing.text
            if str(thing.get("variable")):
                self.globalsetvar(str(thing.get("variable")), given[0])
        elif name == "add" and str(given[0]) in self.things:            # a page of a notebook
            self.things[str(given[0])].managed = "notebook"
            thing.items.append(str(given[0]))
        elif name == "tabs":
            return tuple(thing.items)
        elif name == "select":
            thing.text = str(given[0]) if given else thing.text or (thing.items or [""])[0]
            return "" if given else thing.text
        elif name == "index":
            return thing.items.index(str(given[0])) if str(given[0]) in thing.items else len(thing.items)
        return ""

    # The other commands -----------------------------------------------------------------------------------------------------------

    def place(self, manager, name, *given):
        name = str(name)
        if name in ("configure", "config"):
            thing, options = self.things[str(given[0])], pairs(given[1:])
            holder = str(options.get("in", thing.path.rpartition(".")[0] or "."))
            other = next((one.managed for one in self.things.values() if one is not thing and one.managed in ("pack", "grid") and one.holder == holder), "")
            if manager != "place" and other and other != manager:
                raise TclError(f"cannot use geometry manager {manager} inside {holder} which already has slaves managed by {other}")
            thing.managed, thing.holder = manager, holder
        elif name in ("forget", "remove"):
            for path in given:
                self.things[str(path)].managed = ""
        elif name == "slaves":
            return tuple(path for path, thing in self.things.items() if thing.managed == manager and thing.holder == str(given[0]))
        elif name == "size":
            return (1, 1)
        return ""

    def do_pack(self, *words):
        return self.place("pack", *words)

    def do_grid(self, *words):
        return self.place("grid", *words)

    def do_place(self, *words):
        return self.place("place", *words)

    def do_destroy(self, path):
        path = str(path)
        for name in [name for name in self.things if name == path or name.startswith(path.rstrip(".") + ".")]:
            del self.things[name]
        self.ended = self.ended or path == "."

    def do_bind(self, path, sequence="", script=None):
        path, sequence = str(path), str(sequence)
        if script is None:
            return "".join(self.binds.get((path, sequence), ())) if sequence else tuple(name for where, name in self.binds if where == path)
        script = str(script)
        if script.startswith("+"):
            self.binds.setdefault((path, sequence), []).append(script[1:])
        else:
            self.binds[path, sequence] = [script] if script else []
        return ""

    def do_info(self, _, name):
        return int(str(name) in self.values)

    def do_trace(self, action, *given):
        if action == "info":
            return ()
        if action == "add":
            self.traces.setdefault(str(given[1]), []).append(str(next(flat(given[3:]))))
        elif action == "variable":
            self.traces.setdefault(str(given[0]), []).append(str(next(flat(given[2:]))))
        return ""

    def do_after(self, when, *given):
        if when == "cancel":
            self.timers.pop(str(given[0]), None)
        elif when == "info":
            if str(given[0]) not in self.timers:
                raise TclError(f'event "{given[0]}" doesn\'t exist')
            return self.timers[str(given[0])][1], "timer"
        elif not given:
            self.wait(self.getint(when))
        else:
            self.count += 1
            self.timers[f"after#{self.count}"] = self.time + (0 if when == "idle" else max(1, self.getint(when))), str(given[0])
            return f"after#{self.count}"
        return ""

    def do_update(self, *_):
        self.wait(10)
        self.updates = getattr(self, "updates", 0) + 1
        if self.updates == 300 and not self.used:          # it has a loop of its own in place of mainloop()
            stage["looped"] = True
            self.use()
        if self.updates > 600:
            raise KeyboardInterrupt
        return ""

    def do_winfo(self, name, *given):
        thing = self.things.get(str(given[-1])) if given else None
        if name == "exists":
            return int(thing is not None)
        if name == "children":
            base = str(given[0]).rstrip(".") + "."
            return tuple(path for path in self.things if path != "." and path.startswith(base) and "." not in path[len(base):])
        if name in ("ismapped", "viewable"):
            return int(bool(thing and self.shown(thing)))
        if name in ("toplevel", "parent"):
            return "." if thing is None else thing.path.rpartition(".")[0] or "."
        if name in ("class", "name", "manager"):
            return {"class": thing.kind.capitalize(), "name": thing.path.rpartition(".")[2], "manager": thing.managed}[name] if thing else ""
        if name == "rgb":
            return (0, 0, 0)
        if name in ("width", "height", "reqwidth", "reqheight"):
            asked = str(thing.get("width" if "width" in name else "height")) if thing else ""
            size = re.match(r"(\d+)x(\d+)", str(thing.get("geometry"))) if thing else None
            return int(size["height" in name + "" and 2 or 1]) if size else int(asked) if asked.isdigit() and thing.kind == "canvas" else 400
        return {"screenwidth": 1920, "screenheight": 1080}.get(name, 100)

    def do_wm(self, name, path, *given):
        thing = self.things.get(str(path)) or self.things["."] if self.things else Thing(".", "toplevel")
        if name == "protocol" and len(given) > 1:
            thing.options["close"] = given[1]
        elif name in ("title", "geometry"):
            if not given:
                return thing.get(name, "400x400+100+100" if name == "geometry" else "tk")
            thing.options[name] = given[0]
        return "normal" if name == "state" else ""

    def do_event(self, action, path="", sequence="", *_):
        if action == "generate":
            self.fire(str(path), str(sequence))
        return ""

    def do_image(self, action, *given):
        if action in ("width", "height"):
            return 32
        if action != "create":
            return ()
        name, options = str(given[1]), pairs(given[2:])
        if options.get("file") and not os.path.exists(str(options["file"])):
            raise TclError(f"couldn't open \"{options['file']}\": no such file or directory")
        self.things[name] = Thing(name, "picture")
        return name

    def do_font(self, action, *given):
        return {"create": given[0] if given else "font1", "measure": 8 * len(str(given[-1])) if given else 0, "metrics": 16, "families": ("Arial", "Courier", "Segoe UI"),
                "names": (), "actual": "10"}.get(action, "")

    def do_ttk_style(self, action, *given):
        return ("clam", "default") if given[:1] == ("names",) else "default" if action == "theme" else ""

    def do_tkwait(self, kind, name, *_):
        """A dialog: its field is filled in and its first button pressed."""
        inside = [thing for path, thing in self.things.items() if path.startswith(str(name) + ".")]
        for thing in inside:
            if thing.kind in FIELDS:
                self.write(thing, "3")
        for thing in inside:
            if thing.path in self.things and thing.kind in BUTTONS:
                self.press(thing)
        if str(name) in self.things:
            self.do_destroy(name)
        return ""

    def do_tk_messageBox(self, *words):
        options = pairs(words)
        self.said.append(f"{options.get('title', '')} {options.get('message', '')}")
        return {"yesno": "yes", "yesnocancel": "yes", "abortretryignore": "ignore", "retrycancel": "cancel"}.get(str(options.get("type", "")), "ok")

    # Somebody uses it --------------------------------------------------------------------------------------------------------------

    def shown(self, thing):
        """Whether a widget and everything around it was put into the window."""
        while thing and thing.path != ".":
            if not thing.managed and thing.kind != "toplevel":
                return False
            thing = self.things.get(thing.holder)
        return thing is not None

    def label(self, thing):
        name = str(thing.get("textvariable"))
        return str(self.values.get(name, "") if name else thing.get("text"))

    def words(self):
        """What can be read in the window, without the names of its buttons."""
        some = []
        for thing in self.things.values():
            if thing.kind in BUTTONS or not self.shown(thing):
                continue
            some.append(self.content(thing) if thing.kind in FIELDS else thing.text if thing.kind == "text" else self.label(thing))
            items = thing.items.values() if isinstance(thing.items, dict) else () if thing.kind == "menu" else thing.items
            some += [str(item.get("options", item).get("text", "")) if isinstance(item, dict) else str(item) for item in items]
        return " ".join(" ".join(some).split())

    def look(self):
        """Everything that can be seen. The names of functions hold their place in the memory, which is another one every time, and a game that draws
        the same picture again gives its parts new numbers."""
        parts = lambda thing: [*thing.items.values()] if isinstance(thing.items, dict) else thing.items
        things = repr([(thing.path, thing.options, thing.text, parts(thing)) for thing in self.things.values()])
        return re.sub(r"0x[0-9a-fA-F]+|\d{9,}\w*", "", things) + repr(self.said) + self.words()

    def run(self, script, about=None):
        """Calls the function in a command or in the script of an event."""
        name, _, rest = (re.search(r"\[([^\]]+)\]", str(script)) or [0, str(script)])[1].partition(" ")
        if name in self.commands:
            self.commands[name](*[(about or {}).get(word, "0") for word in rest.split()])

    def press(self, thing):
        if str(thing.get("state")) == "disabled":
            return ""
        name = str(thing.get("variable"))
        if "checkbutton" in thing.kind and name:
            on = str(self.values.get(name, "0")) == str(thing.get("onvalue", 1))
            self.globalsetvar(name, thing.get("offvalue", 0) if on else thing.get("onvalue", 1))
        elif "radiobutton" in thing.kind and name:
            self.globalsetvar(name, thing.get("value"))
        before = self.look()
        self.run(thing.get("command"))
        self.changed = self.changed or self.look() != before
        return ""

    def fire(self, path, sequence, char="", key=""):
        """An event for everybody who asked for it."""
        if not key:
            word = sequence.strip("<>").split("-")[-1]
            key = "" if re.match(r"\d$|Button|Motion|Configure|Enter$|Leave$|Focus|<", word) and "Key" not in sequence and "-" in sequence or sequence.startswith("<<") else word
            char = {"Return": "\r", "space": " ", "BackSpace": "\b", "Escape": "\x1b", "plus": "+", "minus": "-"}.get(key, key if len(key) == 1 else "")
        kind = "4" if "Button" in sequence or re.search(r"<(?:Double-)?\d", sequence) else "6" if "Motion" in sequence else "2"
        about = {"%b": "1", "%x": "50", "%y": "50", "%X": "150", "%Y": "150", "%w": "400", "%h": "400", "%A": char, "%K": key, "%k": "0", "%T": kind,
                 "%W": path if path in self.things else ".", "%D": "120", "%t": str(self.time)}
        for script in list(self.binds.get((path, sequence), ())):
            before = self.look()
            self.run(script, about)
            self.changed = self.changed or self.look() != before

    def wait(self, span):
        """Moves the clock on and does what became due, for a second at most."""
        end, steps = self.time + span, 0
        while self.timers and steps < 6000 and not self.ended:
            name = min(self.timers, key=lambda each: self.timers[each][0])
            at, script = self.timers[name]
            if at > end:
                break
            if at > self.time and clock:
                clock.ahead += (at - self.time) / 1000
            self.time, steps = max(self.time, at), steps + 1
            del self.timers[name]
            self.run(script)
        if clock:
            clock.ahead += max(0, end - self.time) / 1000
        self.time = max(self.time, end)

    def strange(self):
        odd = re.search(r"\bNone\b|\bnan\b|-\d+:-?\d|\d:-\d", self.words())
        if odd and not self.told:
            self.told = True
            wrong(f"The window shows “{self.words()[max(0, odd.start() - 20):odd.end() + 20]}” to the user." + (" What counts down must stop at zero." if "-" in odd[0] else ""))

    def named(self, form):
        """The first button that can be pressed and has such a label."""
        return next((thing for thing in self.things.values() if thing.kind in BUTTONS and self.shown(thing) and str(thing.get("state")) != "disabled"
                     and re.search(form, self.label(thing))), None)

    def calculate(self):
        """The buttons of a calculator have to calculate."""
        signs, before, sums = {"*": "[×*xX·]", "/": "[÷/∕:]", "-": "[−–-]", ".": "[.,]", "C": "C|AC|CE|Clear|Borrar|Limpiar"}, "", 0
        for keys, result in (("7+5=", "12"), ("8*9=", "72"), ("C", ""), ("12-30=", "-18"), ("C", ""), ("84/4=", "21"), ("C", ""),
                             ("1.5+2=", "3.5"), ("C", ""), ("6*7=", "42")):
            some = [self.named(rf"^\s*(?:{signs.get(key, re.escape(key))})\s*$") for key in keys]
            if None in some:
                if result and not sums:
                    return
                continue
            labels, empty = " ".join(self.label(thing).strip() for thing in some), self.words()
            for thing in some:
                self.press(thing)
            shows = re.sub(r"(\d),(\d)", r"\1.\2", self.words().replace("−", "-"))
            if result and not re.search(rf"(?<![\d.-]){re.escape(result)}0*(?!\d|\.0*[1-9])", shows):
                wrong(f"After the buttons {before}{labels} the window shows “{self.words()[-60:]}”, but the result is {result}.")
                return
            if not result and self.words() == empty:
                wrong(f"The button {labels} changes nothing: after {before.removesuffix(' and then ')} the window still shows “{self.words()[-60:]}”.")
                return
            sums += bool(result)
            before = f"{labels} and then "
        stage["sums"] = sums

    def times(self):
        """Every time in the window, in seconds: 25:00, 1:02:03, 25 : 00."""
        found = re.findall(r"(?<![\d:.])(\d{1,2}) ?: ?(\d\d)(?: ?: ?(\d\d))?(?![\d:])", self.words())
        return [int(a) * 3600 + int(b) * 60 + int(c) if c else int(a) * 60 + int(b) for a, b, c in found]

    def over(self):
        return OVER.search(" ".join([self.words(), *self.said[-1:]]))

    def tap(self, char, key):
        """A key that is held for a moment, as fingers do, for everybody who asked for it."""
        for release, wait in ((False, 100), (True, 200)):
            for path, sequence in list(self.binds):
                last = sequence.strip("<>").split("-")[-1]
                if ("KeyRelease" in sequence) == release and last in (key, "Key", "KeyPress", "KeyRelease") and not self.ended:
                    self.fire(path, sequence, char, key)
            self.wait(wait)

    def begin(self):
        """Starts what the window is about: with its button, or else as people try it."""
        self.said.clear()
        if start := self.named(BEGIN):
            self.press(start)
            return
        for char, key in (("\r", "Return"), (" ", "space")):
            before = self.look()
            self.tap(char, key)
            if self.look() != before:
                return

    def watch(self, keys):
        """The same moments in the worlds “still” and “keys”. trial.py compares them: what a key does shows itself only in the difference."""
        first, moment = self.times(), lambda: zlib.crc32(self.look().encode("utf-8", "replace"))
        if not self.over():
            self.begin()
        start, stage["looks"], stage["seen"] = self.time, [moment()], []
        for char, key in (*ARROWS * 3, ("a", "a"), ("d", "d"), ("w", "w"), ("s", "s"), (" ", "space"), ("\r", "Return"), ("7", "7"), ("e", "e")):
            if keys:
                self.tap(char, key)
            else:
                self.wait(300)
            stage["looks"].append(moment())
            if self.over():
                stage.setdefault("over", self.time - start)
        if not keys and not stage["errors"] and not self.ended:
            self.tick(first)
            self.finish()

    def tick(self, first):
        """Whether the times in the window run like those of a clock, and whether its buttons stop them and set them back."""
        one = self.times()
        self.wait(10_000)
        two = self.times()
        run = [i for i in range(len(one)) if one[i] != two[i] and two[i] and (one[i] > 14 or two[i] - one[i] < 60)] if len(one) == len(two) else []
        off = next((i for i in run if abs(abs(two[i] - one[i]) - 10) > 1.5), None)
        if off is not None:
            told = [f"{seconds // 60}:{seconds % 60:02}" for seconds in (one[off], two[off])]
            wrong(f"The time does not run like that of a clock: within 10 seconds it goes from {told[0]} to {told[1]}.")
        if not run or off is not None:
            return
        stage["seen"].append("clock")
        if stop := self.named(r"(?i)pause|stop|pausa|deten|parar|⏸"):
            name = self.label(stop)
            self.press(stop)
            held = self.times()
            self.wait(5000)
            if len(held) == len(self.times()) and all(held[i] != self.times()[i] for i in run):
                wrong(f"“{name}” does not stop the time.")
                return
        if back := self.named(r"(?i)reset|restablec|reinici|restart"):
            name = self.label(back)
            self.press(back)
            self.wait(3000)
            last = self.times()
            if len(first) == len(last) and all(abs(last[i] - first[i]) > 5 for i in run):
                wrong(f"“{name}” does not bring the time back to the beginning.")

    def finish(self):
        """A game that has come to its end can be started again."""
        if not self.over():
            self.wait(90 * 60_000)
        if self.over() and not self.ended and stage.get("over", 9999) > 600:         # trial.py says it when a game is over at once
            shown = self.over()[0]
            self.begin()
            self.wait(300)
            if self.over():
                wrong(f"The game cannot be started again: “{shown}” stays, whatever is pressed. The start has to set everything back.")
            else:
                stage["seen"].append("over")

    def use(self):
        self.used, naps = True, clock.naps if clock else 0
        self.wait(300)
        if stage["world"] != "all":
            self.watch(stage["world"] == "keys")
            return
        before = self.look()
        self.calculate()
        for turn in range(2):
            for thing in list(self.things.values()):
                if thing.kind in FIELDS and not self.content(thing):
                    self.write(thing, "3")
            for thing in list(self.things.values()):
                if self.ended:
                    return
                if thing.path in self.things and thing.kind in BUTTONS and not re.fullmatch(r"(?i)\W*(quit|exit|close|salir|cerrar)\W*", self.label(thing)):
                    self.press(thing)
                    self.wait(100 if turn or thing.path not in self.things else 5000)
                elif thing.path in self.things and thing.kind == "menu":
                    for entry in list(thing.items):
                        if not re.search(r"(?i)quit|exit|salir|cerrar", str(entry.get("label", ""))):
                            self.run(entry.get("command", ""))
                elif thing.path in self.things and thing.kind == "listbox" and thing.items:
                    thing.chosen = (0,)
                elif thing.path in self.things and thing.kind.endswith("scale"):
                    self.ask_other(thing, "set", thing.get("to", 100))
                    if str(thing.get("command")) in self.commands:
                        self.commands[str(thing.get("command"))](str(thing.text))
            for path, sequence in list(self.binds):
                if re.search(r"Destroy|Unmap|WM_DELETE", sequence):
                    continue
                for char, key in KEYS if re.fullmatch(r"<Key(?:Press|Release)?>", sequence) else (("", ""),):
                    if not self.ended:
                        self.fire(path, sequence, char, key)
                        self.wait(50)
            self.strange()
            self.wait(90 * 60_000 if not turn else 1000)
            self.strange()
        usable = any(thing.kind in BUTTONS for thing in self.things.values()) or any(re.search(r"Key|Return|space|Left|^<?\w>?$", name) for _, name in self.binds)
        if clock and clock.naps > naps:
            wrong("time.sleep() stops the whole window while it waits. Use after() of the window instead.")
        if not stage["errors"] and usable and not self.changed and self.look() == before:
            wrong("Nothing in the window changes, whatever is pressed or typed.")
