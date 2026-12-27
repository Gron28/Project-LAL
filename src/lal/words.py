"""The command `lal`: the same things as in the window, as words."""
from __future__ import annotations

import sys
import time

from . import VERSION, air, door, engine, here, lab, shop, talks
from .here import Trouble
from .jobs import JOBS

HELP = [("lal", "open the window"), ("lal ask WORDS", "ask one question, or start a chat without WORDS"),
        ("lal models", "list your models"), ("lal search WORDS", "search Hugging Face"), ("lal get NAME", "download a model"),
        ("lal use NAME", "choose the model to use"), ("lal remove NAME", "remove a model"), ("lal tests", "list your tests"),
        ("lal bench NAME …", "test models, or the one in use without NAME"), ("lal air", "open Air"),
        ("lal air install", "install or update Air"), ("lal air link", "add Air to the desktop"), ("lal link", "add LAL to the desktop"),
        ("lal doctor", "check the installation"), ("lal help", "show this list")]
WINDOW = {"ask", "bench"}               # what the window has a better place for than its small terminal


def table(rows):
    wide = [max(len(str(row[i])) for row in rows) + 3 for i in range(len(rows[0]) - 1)] if rows else []
    return "\n".join(("".join(str(cell).ljust(w) for cell, w in zip(row, wide)) + str(row[-1])).rstrip() for row in rows)


def _rows(models, using=""):
    room = here.room()
    return table([(m["id"], f"{m['size']} GB", "" if m.get("broken") else f"needs {engine.needs(m):.1f} GB", engine.fits(m, room),
                   "in use" if m["id"] == using else f"{m['speed']} tokens/s" if m.get("speed") else "") for m in models])


def models():
    found, trouble = door.models()
    if trouble:
        raise Trouble(trouble)
    mine = [m for m in found if m["have"]]
    return _rows(mine, engine.using(mine)) if mine else "No models yet. For example: lal get qwen3.5:4b"


def doctor():
    version = engine.version()
    try:
        all_of_them = engine.models() if version else []
        bad = [m["id"] for m in all_of_them if m["broken"]]
        engine_ = f"Ollama {version}, with {len(all_of_them)} models" + (f". Damaged: {', '.join(bad)}" if bad else "") if version else engine.SILENT
    except Trouble as error:
        engine_ = str(error)
    memory = f"{here.room()} GB, {here.room() * here.settings()['share'] / 100:.1f} of it for models"
    return table([("LAL", VERSION), ("Python", sys.version.split()[0]), ("Memory", memory), ("Models", engine_),
                  ("Air", air.version() or "not installed"), ("Free on disk", f"{here.free()} GB"), ("LAL’s folder", here.home())])


def tests():
    rows = [(f"{t['kind']}", " ".join(t["ask"].split())[:64], t["must"].replace("\n", " · ")[:50]) for t in lab.tests()]
    done = []
    for score in lab.scores():
        ran = [cell for cell in score["cells"] if cell is not None]
        done.append((score["id"], f"{sum(cell > 1 for cell in ran)} of {len(ran)} passed", f"{score['speed']} tokens/s"))
    return table(rows) + ("\n\n" + table(done) if done else "")


def answer(words, window=False):
    """What `lal WORDS` says. `window`: asked from the window's own terminal, which is open already."""
    verb, rest = (words[0] if words else ""), " ".join(words[1:])
    if verb == "" and window:
        return "The window is open already."
    if window and verb in WINDOW:
        return {"ask": "Write it in the chat.", "bench": "Press “Run” in the lab."}[verb]
    if verb in ("help", "-h", "--help"):
        return table(HELP)
    if verb in ("version", "--version"):
        return f"LAL {VERSION}"
    if verb in ("models", "doctor", "tests"):
        return {"models": models, "doctor": doctor, "tests": tests}[verb]()
    if verb == "search" and rest:
        return _rows([m for m in shop.search(rest)]) or "No matches."
    if verb == "link":
        return door.link("lal")
    if verb == "air" and rest in ("", "link", "install"):
        said = door.ask({"": "air", "link": "link", "install": "air-install"}[rest], "air")
        return said or "Installing Air. See the progress on the Air page."
    if verb == "get" and rest:
        return door.get(rest) or f"{rest} is downloading. See the progress on the Models page."
    if verb in ("use", "remove") and rest:
        return door.ask(verb, rest)
    raise Trouble(f"LAL does not know “{' '.join(words)}”. Try: lal help")


# In a real terminal --------------------------------------------------------------------------------------------------------

def _follow(id_):
    """Shows how far a job is, on one line, until it ends."""
    job, live = JOBS.all[id_], sys.stdout.isatty()
    while job.state == "runs":                  # Ctrl+C ends LAL and with it the job; what was fetched or tested stays
        if live and job.all:
            size = f"{job.done / 1e9:.1f} of {job.all / 1e9:.1f} GB" if job.kind == "model" else f"{job.done:.0f} of {job.all:.0f}"
            print(f"\r{job.done / job.all:4.0%}  {size}  {job.say[:60]}".ljust(100), end="", flush=True)
        time.sleep(.2)
    if live:
        print("\r" + " " * 100 + "\r", end="")
    if job.state == "failed":
        raise Trouble(job.trouble)


def _say(talk, text):
    """Writes the answer as it comes. Returns the conversation, so that the next question can follow."""
    end, thinks = {}, False
    for piece in door.chat({"talk": talk, "text": text}):
        talk = piece.get("talk", talk)
        if piece.get("think") and not thinks:
            thinks = True
            print("(thinks)", end=" ", flush=True)
        if piece.get("say"):
            print(piece["say"], end="", flush=True)
        end = piece.get("end", end)
    print(f"\n\n{end['speed']:.0f} tokens/s" if end.get("speed") and sys.stdout.isatty() else "")
    return talk


def _ask(text):
    if text:
        _say("", text)
        return
    print("Type a message and press Enter. An empty line ends the chat.")
    talk = ""
    while text := input("\n› ").strip():
        talk = _say(talk, text)
    if talk:
        print(f"Saved as “{talks.load(talk)['name']}”.")


def main(words=None):
    words = sys.argv[1:] if words is None else words
    for out in (sys.stdout, sys.stderr):
        if hasattr(out, "reconfigure"):
            out.reconfigure(errors="replace")
    verb, rest = (words[0] if words else ""), " ".join(words[1:])
    try:
        if not words:
            from .server import run
            return run()
        if verb == "ask":
            _ask(rest)
        elif verb == "get" and rest:
            door.get(rest)
            _follow(rest)
            print(f"{rest} is ready.")
        elif verb == "bench":
            names = words[1:] or [engine.using(engine.models())]
            door.bench(names)
            _follow("bench")
            print(tests())
        elif (verb, rest) == ("air", "install"):
            door.install_air()
            _follow("air")
            print(JOBS.all["air"].say)
        else:
            print(answer(words))
        return 0
    except Trouble as error:
        print(error, file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        return 130
