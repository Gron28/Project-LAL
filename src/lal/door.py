"""The one list of things that LAL can do. The window asks for them by name and the command by its words, so both can do the same.

DOES: one question, one answer. FLOWS: an answer that comes in pieces."""
from __future__ import annotations

import contextlib
import statistics
import webbrowser

from . import VERSION, air as airs, engine, here, lab, shop, talks, weights
from .here import Trouble
from .jobs import JOBS

GET = "https://ollama.com/download"
PICTURES, FILMED = 4, 12 << 20          # pictures in one message, and letters of each
TURNS = {}                              # the answers that are being written, by conversation


# How fast the models are here ----------------------------------------------------------------------------------------------

def _speeds(kept):
    """What is in speeds.json and makes sense: the last speeds of each model."""
    return {name: all_of_them for name, all_of_them in kept.items() if isinstance(all_of_them, list) and all_of_them
            and all(isinstance(speed, (int, float)) and 0 < speed < 1e6 for speed in all_of_them)}


def measured(id_, end):
    """Keeps the last five speeds of a model. A very short answer says nothing about it."""
    if end.get("tokens", 0) >= 20 and end.get("speed"):
        with contextlib.suppress(Trouble):      # a full disk is told where something is lost that its owner would miss
            here.change("speeds.json", {}, lambda kept: {**_speeds(kept), id_: [*_speeds(kept).get(id_, []), end["speed"]][-5:]})


# What the window shows -----------------------------------------------------------------------------------------------------

def models():
    """(those that are here and the known ones that are not, what is wrong)."""
    speeds = {name: round(statistics.median(all_of_them)) for name, all_of_them in _speeds(here.read(here.home() / "speeds.json", {})).items()}
    try:
        found, trouble = engine.models(), ""
    except Trouble as error:
        found, trouble = [], str(error)
    return [{**m, **({"speed": speeds[m["id"]]} if m["id"] in speeds else {})} for m in shop.with_names(found)], trouble


def start(_=""):
    all_of_them, trouble = models()
    kept = here.settings()
    return {"version": VERSION, "trouble": trouble, "models": all_of_them, "settings": kept,
            "using": engine.using([m for m in all_of_them if m["have"]]), "talks": talks.names(), "tests": lab.tests(), "scores": lab.scores(),
            "jobs": JOBS.told(), "engine": "" if trouble else engine.version(), "ollama": bool(engine.program()),
            "home": str(here.home()), "link": here.shortcut("LAL").exists(),
            "air": {"here": airs.version(), "new": airs.version(airs.OURS), "link": here.shortcut("LAL Air").exists()},
            "computers": {"here": {"name": "This computer", "room": here.room(), "share": kept["share"] / 100, "chip": here.chip(),
                                   "free": here.free()}}}


def set_(what):
    here.keep(str(what.get("name")), what.get("value"))
    return ""


# Models --------------------------------------------------------------------------------------------------------------------

def use(name):
    names = [m["id"] for m in engine.models() if not m["broken"]]
    if name not in names:
        raise Trouble(f"“{name}” is not on this computer, or cannot be opened. Here are: {', '.join(names) or 'none'}.")
    here.keep("using", name)
    return f"{name} answers from now on."


def get(name):
    name = str(name).strip()
    if not name or len(name) > 200 or any(c.isspace() for c in name):
        raise Trouble("Say which one, for example: lal get qwen3.5:4b")
    if name.endswith((":cloud", "-cloud")):
        raise Trouble("This model runs on Ollama's servers, not on this computer.")
    if not engine.version():
        raise Trouble(engine.SILENT)
    JOBS.start(name, "model", lambda job: _fetch(name, job))
    return ""


def _fetch(name, job):
    turn = engine.Turn()
    job.at_stop(turn.stop)
    return engine.pull(name, turn)


def remove(name):
    engine.remove(name)
    if here.settings()["using"] == name:
        here.keep("using", "")
    return f"{name} was removed."


def engine_(_=""):
    if not engine.program() and not engine.version():
        webbrowser.open(GET)
        return "Ollama's page is open in your browser. Install it, then come back here."
    return engine.begin()


# Air -----------------------------------------------------------------------------------------------------------------------

def air(_=""):
    airs.open_()
    return "Air opens at the top of your screen."


def install_air(_=""):
    JOBS.start("air", "air", airs.install)
    return ""


def link(which="air"):
    if which == "lal":
        return here.make_shortcut("LAL", [here.python(), str(airs.OURS / "start_lal.py")], here.icon())
    return airs.link()


# The lab -------------------------------------------------------------------------------------------------------------------

def test(what):
    lab.add(what.get("kind", ""), what.get("ask", ""), what.get("must", ""), what.get("instead", ""))
    return f"Saved. {len(lab.tests())} tests."


def bench(names):
    names = [str(name) for name in names] if isinstance(names, list) else []
    JOBS.start("bench", "bench", lambda job: lab.run(job, names))
    return ""


# Talk ----------------------------------------------------------------------------------------------------------------------

@contextlib.contextmanager
def _turn(id_):
    """Only one answer at a time is written in a conversation, whichever window asks."""
    turn = engine.Turn()
    if TURNS.setdefault(id_, turn) is not turn:
        raise Trouble("This conversation already has an answer in progress.")
    try:
        yield turn
    finally:                                    # also when the window was closed in the middle
        turn.stop()
        del TURNS[id_]


def chat(what):
    """Yields {"talk", "name", "model", "left"}, then {"think"} and {"say"} pieces, then {"end"}. What was written is kept, also after a stop.
    `left`: how many of the oldest questions the model does not get to read any more, because the conversation became too long for it."""
    text, pictures = str(what.get("text", "")).strip(), [p for p in what.get("pictures") or [] if isinstance(p, str) and len(p) <= FILMED][:PICTURES]
    model = engine.answering()
    if not model:
        raise Trouble("Download a model first.")
    if pictures and "Vision" not in model["can"]:
        raise Trouble(f"{model['name']} cannot see pictures. Choose one that can.")
    fresh = None if what.get("talk") else talks.new(text)
    with _turn(fresh["id"] if fresh else what["talk"]) as turn:
        talk = fresh or talks.load(what["talk"])
        said = talk["said"]
        if what.get("again"):                   # the old answer stays in the file until there is a new one
            while said and "me" not in said[-1]:
                said.pop()
        elif text or pictures:
            said.append({"me": text, **({"pictures": pictures} if pictures else {})})
            talks.save(talk) if fresh else talks.go_on(talk["id"], said)
        if not said or not (text or pictures or what.get("again")):
            raise Trouble("There is nothing to answer.")
        kept, one = here.settings(), {"text": "", "thought": "", "model": model["id"]}
        messages, left = talks.messages(said, kept["rules"], engine.length(model))
        try:
            yield {"talk": talk["id"], "name": talk["name"], "model": model["id"], "left": left}
            for kind, piece in engine.talk(model, messages, turn, kept["think"]):
                if kind == "end":
                    one.update(piece)
                else:
                    one["text" if kind == "say" else "thought"] += piece
                    yield {kind: piece}
        finally:
            if "tokens" not in one:
                one["stopped"] = True
            if one["text"]:
                talks.go_on(talk["id"], [*said, {name: value for name, value in one.items() if value}])
    measured(model["id"], one)
    yield {"end": {name: one[name] for name in one if name not in ("text", "thought")}}


def stop(id_):
    if turn := TURNS.get(id_):
        turn.stop()
    return ""


def rename(what):
    talks.rename(what.get("id"), what.get("name", ""))
    return ""


def drop(id_):
    stop(id_)
    talks.remove(id_)
    return ""


def clear(_=""):
    for turn in list(TURNS.values()):
        turn.stop()
    return f"{talks.clear()} conversations deleted."


# The list ------------------------------------------------------------------------------------------------------------------

def words(line):
    from .words import answer
    return answer(str(line).split()[1:] if str(line).split()[:1] == ["lal"] else ["help"], window=True)


def _quietly(does):
    """For what has nothing to say afterwards."""
    def done(what):
        does(what)
        return ""
    return done


DOES = {"start": start, "set": set_, "engine": engine_, "words": words, "link": link,
        "use": use, "search": shop.search, "get": get, "remove": remove, "jobs": lambda _: JOBS.told(), "cancel": _quietly(JOBS.stop),
        "talk": talks.load, "stop": stop, "rename": rename, "drop": drop, "clear": clear,
        "test": test, "untest": _quietly(lab.remove), "bench": bench, "answers": lab.answers, "forget": _quietly(lab.forget),
        "weights": lambda id_: weights.of(engine.file(id_)), "air": air, "air-plan": lambda _: airs.plan(), "air-install": install_air}
FLOWS = {"chat": chat}


def ask(name, what=""):
    """Does one thing by its name. Raises Trouble with a sentence for the owner."""
    if name not in DOES:
        raise Trouble(f"LAL does not know “{name}”.")
    try:
        return DOES[name](what)
    except (AttributeError, KeyError, TypeError) as error:      # asked in a way that nobody asks who knows LAL
        raise Trouble(f"“{name}” was asked in a way that LAL does not understand ({type(error).__name__}).") from error


def flow(name, what):
    if name not in FLOWS or not isinstance(what, dict):
        raise Trouble(f"LAL does not know “{name}”.")
    yield from FLOWS[name](what)
