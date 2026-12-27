"""Everything that LAL asks of Ollama, the program that runs the models: what is here, fetch one, take one away, talk to one.

Ollama listens on this computer only. LAL never loads a model by itself: one runs when its owner writes to it or tests it."""
from __future__ import annotations

import contextlib
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import socket
import sys
import time
import urllib.parse

from . import here
from .here import Trouble

OLLAMA = "http://127.0.0.1:11434"
CAN = {"vision": "Vision", "tools": "Tools", "thinking": "Thinking"}
WORK = .6               # GB for the engine itself
TALK = 130              # KB for each token of conversation, when a model does not say how it is built
STAYS = {"5 minutes": "5m", "1 hour": "1h", "Always": -1}
SILENT = "Ollama does not answer. It runs the models for LAL."
ENDED = "Ollama ended in the middle. Try again."
FACTS, LAST = {}, []    # what is known about each model, by its digest and its date; and the models as they were listed the last time
# Where Ollama's own installer puts it on Linux, as a service that the system starts. Its models belong to the service.
SERVICES = [Path(root, "systemd/system/ollama.service") for root in ("/etc", "/usr/lib", "/lib")]


def _link(wait, patience=.3):
    """A connection to Ollama. On this computer that works at once or not at all, but Windows alone would try for two seconds. So the window does not
    wait for an Ollama that does not run; only a question tries longer, because it matters more."""
    where = urllib.parse.urlsplit(OLLAMA)
    link = http.client.HTTPConnection(where.hostname, where.port, timeout=patience)
    try:
        link.connect()
    except OSError as error:
        raise Trouble(SILENT) from error
    link.sock.settimeout(wait)
    return link


def _ask(path, body=None, wait=4, method="GET"):
    """One question and its answer: (the code, what was said). Whatever is no proper answer counts as none."""
    link = _link(wait)
    try:
        link.request(method, path, None if body is None else json.dumps(body), {"Content-Type": "application/json"})
        got = link.getresponse()
        text = got.read()
        said = json.loads(text) if text.strip() else {}
    except (OSError, ValueError, http.client.HTTPException) as error:
        raise Trouble(SILENT) from error
    finally:
        link.close()
    if not isinstance(said, dict):
        raise Trouble(SILENT)
    return got.status, said


def version():
    try:
        return str(_ask("/api/version", wait=2)[1].get("version", ""))
    except Trouble:
        return ""


def program():
    """Where Ollama is installed, or None."""
    if sys.platform == "win32":
        for root in (os.environ.get("LOCALAPPDATA"), os.environ.get("ProgramFiles")):
            for name in ("Programs/Ollama/ollama app.exe", "Ollama/ollama app.exe"):
                if root and (Path(root) / name).is_file():
                    return [str(Path(root) / name)]
    found = shutil.which("ollama")
    return [found, "serve"] if found else None


def begin(patience=20):
    """Starts Ollama when it is installed and does not run."""
    if version():
        return "Ollama is running."
    start = program()
    if not start:
        raise Trouble("Ollama is not installed. It is free: ollama.com")
    if sys.platform != "win32" and any(file.is_file() for file in SERVICES):       # started by hand, it would not see the models that are here
        raise Trouble("Ollama is a service of this system, and only its administrator can start it: sudo systemctl start ollama")
    here.launch(start)
    end = time.monotonic() + patience
    while time.monotonic() < end:
        if version():
            return "Ollama is running."
        time.sleep(.3)
    raise Trouble("Ollama is starting, but does not answer yet. Try again in a moment.")


def models():
    """The models that are here, the smallest first. Only asks for the list: nothing is loaded and nothing runs."""
    from concurrent.futures import ThreadPoolExecutor       # here, because it takes longer to load than the rest of LAL and is needed later
    code, said = _ask("/api/tags")
    if code != 200 or not isinstance(said.get("models"), list):
        raise Trouble(SILENT)
    # One with a remote_host runs on Ollama's computers. What is said to LAL stays here, so it is none of LAL's models.
    found = [one for one in said["models"] if isinstance(one, dict) and isinstance(one.get("name"), str) and isinstance(one.get("size"), int)
             and not one.get("remote_host")]
    with ThreadPoolExecutor(6) as many:
        LAST[:] = sorted((m for m in many.map(_model, found) if m.pop("talks")), key=lambda m: m["size"])
    return list(LAST)


def _model(one):
    name = one["name"].removesuffix(":latest")
    return {"id": name, "name": name.rpartition("/")[2].replace("-GGUF", ""), "size": round(one["size"] / 1e9, 1), "have": True, **_facts(one)}


def _facts(one):
    """What Ollama knows about a model. It stays true until the model is fetched anew, so it is asked for once."""
    key = one.get("digest"), one.get("modified_at")
    if key in FACTS:
        return FACTS[key]
    try:
        code, more = _ask("/api/show", {"model": one["name"]}, method="POST")
    except Trouble:
        code, more = 0, {}
    facts = {"broken": code == 404,             # it stands in the list, but its files are gone or damaged
             "talks": "completion" in (more.get("capabilities") or ["completion"]),         # others only turn a text into numbers, for searching
             "can": [word for can, word in CAN.items() if can in (more.get("capabilities") or [])], **_built(more)}
    if code in (200, 404) and all(key):
        FACTS[key] = facts
    return facts


def _built(more):
    """How a model is built, as far as Ollama says it: only what is known, so that the window can leave out the rest."""
    info, details = more.get("model_info") or {}, more.get("details") or {}

    def number(name, usual=0, kind=None):
        found = info.get(f"{kind or info.get('general.architecture', '')}.{name}")
        return found if isinstance(found, int) and found > 0 else usual
    out = {"params": round(number("parameter_count", kind="general") / 1e9, 1), "bits": details.get("quantization_level", ""),
           "longest": number("context_length") // 1000, "licence": str(info.get("general.license", ""))[:40]}
    # Each layer that looks at the whole conversation keeps two numbers of two bytes for every token, head and key.
    layers = number("block_count") // number("full_attention_interval", 1)
    key = number("attention.key_length") or number("embedding_length") // number("attention.head_count", 1)
    heads = number("attention.head_count_kv", 4 if number("full_attention_interval") else 0)
    out["talk"] = round(2 * 2 * layers * key * heads / 1024)
    return {name: value for name, value in out.items() if value}


def file(name):
    """The file with the weights of a model, as Ollama tells it."""
    code, more = _ask("/api/show", {"model": name}, method="POST")
    found = re.search(r"^FROM (.+)$", str(more.get("modelfile", "")), re.M)
    if code != 200 or not found or not os.path.isabs(path := found[1].strip().strip('"')):
        raise Trouble("The inside of this model cannot be read.")
    return Path(path)


# What fits ---------------------------------------------------------------------------------------------------------------

def needs(model, length=None):
    """GB of memory: the file, the conversation of `length` thousand tokens, and the engine. The same sum stands in web/door.js."""
    length = length or here.settings()["length"]
    return model["size"] + model.get("talk", TALK) * min(length, model.get("longest") or length) * 1024 * 1024 / 1e9 + WORK


def fits(model, room):
    if model.get("broken"):
        return "damaged"
    kept = here.settings()
    need, spare = needs(model, kept["length"]), room * kept["share"] / 100
    return "fits" if need < spare * .75 else "tight" if need < spare else "too big"


def using(models):
    """The model that answers: the chosen one, or of those that fit the one with the most parameters. `models` come sorted by size."""
    chosen, able = here.settings()["using"], [m for m in models if not m["broken"]]
    if chosen in [m["id"] for m in able]:
        return chosen
    well = [m for m in able if fits(m, here.room()) == "fits"] or able[:1]
    return max(well, key=lambda m: (m.get("params", 0), m["size"]))["id"] if well else ""


def answering():
    """The model that answers now, or None. Ollama is asked only when its last list is not enough, so that a question gets to it at once."""
    chosen, last = here.settings()["using"], list(LAST)
    found = last if last and chosen in ("", *(m["id"] for m in last if not m["broken"])) else models()
    chosen = using(found)
    return next((m for m in found if m["id"] == chosen), None)


def length(model):
    """The longest conversation in tokens: what its owner chose, or what the model can."""
    most = here.settings()["length"]
    return min(most, model.get("longest") or most) * 1024


# Fetch and take away -----------------------------------------------------------------------------------------------------

def pull(name, turn=None):
    """Fetches a model. Yields (bytes that are here, bytes in all, what happens). Interrupted, it goes on where it was the next time."""
    parts, wholes, status, turn = {}, {}, "", turn or Turn()
    for news in _stream("/api/pull", {"model": name}, turn):
        if news.get("error"):
            said = str(news["error"])
            raise Trouble(f"No model is called “{name}”." if "not exist" in said or "not found" in said else f"Ollama says: {said}")
        if news.get("digest") and news.get("total"):
            parts[news["digest"]], wholes[news["digest"]] = news.get("completed", 0), news["total"]
        status = str(news.get("status", ""))
        yield sum(parts.values()), sum(wholes.values()), status
    if status != "success" and not turn.stopped:            # it only stopped talking, so the model is not here
        raise Trouble(ENDED)


def remove(name):
    if _ask("/api/delete", {"model": name}, wait=30, method="DELETE")[0] != 200:
        raise Trouble(f"“{name}” is not on this computer.")
    LAST.clear()


# Talk --------------------------------------------------------------------------------------------------------------------

class Turn:
    """What Ollama is working on for LAL: an answer, or a model that it fetches. stop() may come from another thread and at any moment, also while the
    model is still being loaded."""

    def __init__(self):
        self.sock, self.stopped = None, False

    def stop(self):
        self.stopped = True
        if self.sock:
            try:
                self.sock.shutdown(socket.SHUT_RDWR)        # wakes up the thread that waits for the next word
            except OSError:
                pass


def _stream(path, body, turn, wait=3600):
    """The lines of an answer, one after the other. Leaving it closes the connection, and Ollama stops. It may take long until the first one: a large
    model has to be loaded, and to read a long conversation."""
    with contextlib.closing(_link(wait, patience=3)) as link:
        turn.sock = link.sock
        try:
            if turn.stopped:                    # it came before there was a connection that could be cut
                return
            link.request("POST", path, json.dumps(body), {"Content-Type": "application/json"})
            with link.getresponse() as got:
                while not turn.stopped and (line := got.readline()):
                    if line.strip():
                        news = json.loads(line)
                        if not isinstance(news, dict):
                            raise ValueError(line)
                        yield news
        except (OSError, ValueError, http.client.HTTPException) as error:
            if not turn.stopped:                # a stop closes the line in the middle, that is no trouble
                raise Trouble(ENDED) from error


def talk(model, said, turn=None, think=False, options=None):
    """Lets a model answer. `said`: the messages so far. Yields ("think", text) and ("say", text), and at the end ("end", numbers)."""
    turn, tokens = turn or Turn(), length(model)
    body = {"model": model["id"], "messages": said, "keep_alive": STAYS.get(here.settings()["rest"], "5m"),
            "options": {"num_ctx": tokens, **(options or {})}}
    if "Thinking" in model.get("can", []):
        body["think"] = bool(think)
    began, first, again, done = time.monotonic(), 0, True, False
    while again:
        again = False
        for news in _stream("/api/chat", body, turn):
            if news.get("error"):
                if "think" in str(news["error"]).lower() and body.pop("think", None) is not None:
                    again = True                # some models always think, or only in steps of their own
                    break
                LAST.clear()                    # perhaps the model is gone; the next question asks for the list again
                raise Trouble(_reason(str(news["error"]), model))
            piece = news.get("message") or {}
            for kind, name in (("think", "thinking"), ("say", "content")):
                if piece.get(name):
                    first = first or time.monotonic() - began
                    yield kind, piece[name]
            if news.get("done"):
                read, count, spent = (news.get(name) or 0 for name in ("prompt_eval_count", "eval_count", "eval_duration"))
                yield "end", {"tokens": count, "speed": round(count / spent * 1e9, 1) if spent else 0, "first": round(first, 2), "used": read + count,
                              "length": tokens, "cut": news.get("done_reason") == "length", "seconds": round(time.monotonic() - began, 2)}
                done = True
        if not (again or done or turn.stopped):         # it only stopped talking, for example because it was ended
            raise Trouble(ENDED)


def _reason(said, model):
    if "memory" in said.lower():
        return f"There is not enough free memory for {model['name']}. Close something, choose a shorter context, or use a smaller model."
    return f"Ollama says: {said}"
