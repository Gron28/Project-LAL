"""The conversations. Each one is a file of its own in LAL's folder, so its owner can read, copy and delete them without LAL."""
from __future__ import annotations

import json
import os
import re
import secrets
import string
import time

from . import here
from .here import Trouble

NAME = re.compile(r"[0-9]{8}-[0-9]{6}-[0-9a-f]{6}")
HEAD = re.compile(r'\{\s*"id": "[^"]*",\s*"name": ("(?:[^"\\]|\\.)*")')         # how each file begins, see save()
LONGEST = 60            # letters of a name
NAMES = {}              # id: (when it was written and how long it is, its name), so that no file is read twice
PLAIN, ASCII = (string.ascii_letters + string.whitespace).encode(), bytes(range(128))
PICTURE = 1500          # tokens, about as many as a model sees in the largest picture that the window sends


def folder():
    return here.home() / "chats"


def _file(id_):
    if not isinstance(id_, str) or not NAME.fullmatch(id_):         # it becomes the name of a file
        raise Trouble("There is no such conversation.")
    return folder() / f"{id_}.json"


def new(text):
    first = " ".join(text.split()) or "A picture"
    name = first if len(first) <= LONGEST else first[:LONGEST].rsplit(" ", 1)[0] + "…"
    return {"id": f"{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(3)}", "name": name, "said": []}


def load(id_):
    talk = here.read(_file(id_), {})
    if "name" not in talk or not isinstance(talk.get("said"), list):
        raise Trouble("This conversation cannot be opened.")
    said = [one for one in talk["said"] if isinstance(one, dict) and isinstance(one.get("me", one.get("text")), str)]
    return {"id": id_, "name": str(talk["name"]), "said": said}


def save(talk):
    here.write(_file(talk["id"]), {"id": talk["id"], "name": talk["name"], "said": talk["said"]})


def go_on(id_, said):
    """Writes what was said by now. Meanwhile the name may have changed, and a conversation that was deleted stays deleted."""
    with here.LOCK:
        if _file(id_).exists():
            save({**load(id_), "said": said})


def _name(id_):
    """The name stands at the beginning, so a long conversation does not have to be read for it."""
    with here.LOCK, _file(id_).open("rb") as file:
        found = HEAD.match(file.read(2000).decode("utf-8", "ignore"))
    try:
        return json.loads(found[1])
    except (TypeError, ValueError):             # its owner has written into it
        return load(id_)["name"]


def names():
    """All of them, the one that changed last first."""
    found, known = [], {}
    try:
        files = list(os.scandir(folder()))
    except OSError:
        return []
    for file in files:
        id_ = file.name.removesuffix(".json")
        try:
            now, before = (file.stat().st_mtime_ns, file.stat().st_size), NAMES.get(id_)
            known[id_] = before if before and before[0] == now else (now, _name(id_))
            found.append((now[0], id_, known[id_][1]))
        except (OSError, Trouble):              # no conversation, or one that was deleted at this moment
            pass
    NAMES.clear()
    NAMES.update(known)
    return [[id_, name] for _, id_, name in sorted(found, reverse=True)]


def rename(id_, name):
    if name := " ".join(str(name).split())[:LONGEST]:
        with here.LOCK:
            talk, file = load(id_), _file(id_)
            when = file.stat().st_mtime_ns
            save({**talk, "name": name})
            os.utime(file, ns=(when, when))     # a new name does not make it newer


def remove(id_):
    here.delete(_file(id_))


def clear():
    """Deletes all of them, also those that cannot be opened. Says how many."""
    count = 0
    for file in folder().glob("*"):
        if NAME.match(file.name):
            here.delete(file)
            count += file.suffix == ".json"
    return count


# What a model gets to read -------------------------------------------------------------------------------------------------

def _tokens(message):
    """About how many tokens a message has, without asking a model: four plain letters make one, a digit or a sign is nearly one by itself,
    and of other writing a letter is about one half to one."""
    text = message["content"].encode("utf-8", "replace")
    signs = text.translate(None, PLAIN)
    foreign = len(signs.translate(None, ASCII))
    return (len(text) - len(signs)) / 4 + (len(signs) - foreign) * .8 + foreign * .35 + PICTURE * len(message.get("images", ())) + 5


def messages(said, rules="", length=1 << 20):
    """(a conversation as a model reads it, how many of the oldest questions were left out). What a model only thought is left out as well.

    A model remembers `length` tokens. Three quarters of them are for the conversation and the rest for the answer. When it gets longer, its oldest
    questions go with their answers, and at once so many that only half remains: Ollama reads anew everything after the first change, so a beginning
    that moved with each question would make every answer slow."""
    today = f"You are the assistant inside LAL, a program that runs on its owner's own computer. Today is {time.strftime('%A, %d %B %Y')}. " \
            "Answer plainly and to the point, in the language in which you are asked."
    system, turns = {"role": "system", "content": f"{today}\n\n{rules}".strip()}, []
    for one in said:
        if "me" in one:
            turns.append([{"role": "user", "content": one["me"], **({"images": one["pictures"]} if one.get("pictures") else {})}])
        elif one["text"]:
            turns = turns or [[]]
            turns[-1].append({"role": "assistant", "content": one["text"]})
    first, whole, most, sizes = 0, 0, length * .75 - _tokens(system), [sum(map(_tokens, turn)) for turn in turns]
    for at, size in enumerate(sizes):
        whole += size
        if whole > most:
            while first < at and whole > most * 2 / 3:
                whole -= sizes[first]
                first += 1
    return [system, *(message for turn in turns[first:] for message in turn)], first
