"""What there is to choose in the settings of a call, which panel.py shows: how the answers are read aloud, and which model thinks: Claude, one of
those on this computer, or one on the other computer that the settings name.

The other computer has a small program of the owner (setting `far_run`) that knows three words: `list` writes a line for each model, its name, a tab and
what it is called; `start NAME MINUTES` makes it ready and returns; `stop` ends it. It is reached only with the owner's own key for ssh (far.py).
"""
from __future__ import annotations

import math

from . import claude
from .brain import Brain, BrainError
from .ease import MOST
from .localmodel import USUAL, Settings, ollama, room

NEAR, FAR, ONLINE = "near ", "far ", "claude "       # how the window tells which one was chosen
AUTO, QUICK = "auto", "quick"           # none of the models: whether LAL Air works without asking; whether Claude thinks less before each step
# The voice: whether it speaks, how loud and how fast (the number follows), which one (its id follows, none for the usual one), and more of them.
SPEAKS, LOUD, PACE, AIRY, VOICE, VOICES = "speaks", "loud", "pace", "airy", "voice", "voices"


def spoken(habits, lang, voices, size, say, coming=""):
    """The entries for the voice. `voices`: what can be chosen for this language, [] when nobody could tell. `size`: megabytes of the better ones,
    0 when they are there or cannot be had. `coming`: how far they are while they are fetched."""
    from .voice.better import usual as first
    def slider(name, id, value, step, unit=""):
        least, most = MOST[value]
        return {"group": group, "name": say(name), "id": id, "on": False, "kind": "range", "value": round(habits[value]), "least": least,
                "most": most, "step": step, "unit": unit}
    group, chosen = say("voice group"), habits[f"voice {lang}"]
    found = [{"group": group, "name": say("voice speaks"), "id": SPEAKS, "on": habits["voice"] == "yes"},
             slider("voice loud", LOUD, "loud", 10, "%"), slider("voice pace", PACE, "speed", 1)]
    under = {"group": group, "under": say("voice which")}
    if voices:                                          # otherwise it would look as if the one that was chosen had gone
        ids = [one["id"] for one in voices]
        better = first(lang, ids)
        usual = "system " if better else ""             # with the better ones here they speak when nothing was chosen, and the usual one on demand
        if better:
            found.append(slider("voice airy", AIRY, "airy", 30, "%"))
        if chosen not in ids:
            chosen = usual if chosen.startswith("system ") or not usual else better
        found += [{**under, "name": say("voice usual"), "id": f"{VOICE} {usual}", "on": chosen == usual},
                  *({**under, "name": one["name"], "id": f"{VOICE} {one['id']}", "on": one["id"] == chosen} for one in voices)]
    if coming:
        found.append({**under, "name": say("voice stop", coming=coming), "id": f"{VOICES} stop", "on": False})
    elif size:
        found.append({**under, "name": say("voice more", size=size), "id": VOICES, "on": False})
    return found


def called(store):
    """The name of the model that thinks, as the settings say."""
    if store["online_mind"]:
        return claude.NAMES[store["online_mind"]]
    return store["far_mind"] if store["far_port"] and store["far_on"] == "yes" else store["mind"]


def near(store, brain, say):
    """The server for models on this computer, also while `brain` asks another one. It says what is wrong as `say` does."""
    server = Brain(Settings(store["url"]))
    server.say, server.starts = say, brain.starts
    return server


def offered(store, brain, say):
    """The entries of the menu: [{"group", "name", "id", "on"}]. One without an id can only be read."""
    alone = {"group": say("auto group"), "name": say("auto"), "id": AUTO, "on": store["auto"] == "yes"}
    found = online(brain, say)
    if claude.program():
        found.append({"group": say("quick group"), "name": say("quick"), "id": QUICK, "on": store["quick"] == "yes"})
    return [alone, *found, *here(store, brain, say), *there(brain, say)]


def waiting(brain, say):
    """What stands in the menu while the computers have not told their models yet. Claude needs no asking."""
    return [*online(brain, say), {"group": say("models here"), "name": say("models asked"), "id": "", "on": False}]


def here(store, brain, say):
    """Every model on this computer, whatever thinks now. What is missing for them stands there as a sentence."""
    group, away = say("models here"), getattr(brain, "wanted", False) or bool(brain.online)
    try:
        server = near(store, brain, say)
        names = server.installed()
        able = {name: server.about(name) for name in names}
    except BrainError as problem:
        why = say("models no ollama") if store["url"] == USUAL and not ollama() else str(problem).splitlines()[0]
        return [{"group": group, "name": why, "id": "", "on": False}]
    used = getattr(brain, "near", brain.settings).mind
    names = [name for name in names if "completion" in able[name] or not able[name] or "vision" in able[name]]
    names.sort(key=lambda name: ("vision" not in able[name], name))
    return [{"group": group, "name": name if "vision" in able[name] else say("models blind", name=name), "id": NEAR + name,
             "on": not away and name in (used, used + ":latest"), **_memory(server, name)} for name in names if "elsewhere" not in able[name]] or [
        {"group": group, "name": say("no model at all"), "id": "", "on": False}]


def _memory(server, name):
    """How many gigabytes the model takes, and how many this computer has, for the ring of the settings (panel.py)."""
    takes, whole = getattr(server, "sizes", {}).get(name, 0), room()
    return {"memory": [round(takes / 2**30, 1), math.ceil(whole / 2**30)]} if takes and whole else {}


def there(brain, say):
    line = getattr(brain, "tunnel", None)
    if not line or not line.program:
        return []
    group = say("models there", computer=line.who.split("@")[-1])
    try:
        found = line.models()
    except OSError:
        return [{"group": group, "name": say("models away"), "id": "", "on": False}]
    return [{"group": group, "name": called, "id": FAR + name, "on": not brain.online and brain.wanted and brain.far.mind == name}
            for name, called in found]


def online(brain, say):
    """What Claude there is. The name of the group says what that means: pictures of the screen go there."""
    if not claude.program():
        return [{"group": say("models online"), "name": say("models no claude"), "id": "", "on": False}]
    used = brain.online.used if brain.online else {}
    gone = [round(100 * used[part]) for part in ("five_hour", "seven_day") if part in used]
    more = {"used": gone} if len(gone) == 2 else {}             # the rings of the settings, see panel.py
    group = say("models online used", hours=gone[0], week=gone[1]) if more else say("models online")
    return [{"group": group, "name": called, "id": ONLINE + name, "on": bool(brain.online) and brain.online.name == name, **more}
            for name, called in claude.NAMES.items()]
