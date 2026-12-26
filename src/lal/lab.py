"""The lab: its owner's own tests, and how the models here do on them. Every test runs three times, because a model does not always answer the same.

A test is a question and what a good answer must have, one condition on each line:
    36                          this number or these words are in the answer
    siete y media | 7:30        one of these
    without: as an AI           these are not
    at most 40 words            it is short enough
So no model judges another one, and the same answer always gets the same result."""
from __future__ import annotations

import hashlib
import re
import statistics
import unicodedata

from . import engine, here
from .here import Trouble

GOES, LONGEST = 3, 2048         # goes for each test; tokens after which an answer is cut off
SHOWN = 12                      # finished answers that can be watched beside the one that is being written
STARTER = [
    ("Writing",
     "Sum this up in one sentence: The library is closed from 3 to 14 August because the roof is being repaired. Borrowed "
     "books can be returned at the town hall.",
     "August\nroof | roofing\nwithout: repaired. Borrowed\nat most 40 words"),
    ("Writing",
     "Decline this invitation politely, in at most 50 words: Dinner at Ana’s on Friday at eight.",
     "Ana\nFriday | dinner\nsorry | apologies | afraid | unfortunately | sadly | regret | regrettably | can't | cannot | "
     "can not | won't | unable | not able | not available | unavailable | decline | miss | pass | plans | commitment | "
     "engagement\nwithout: can't wait | won't miss\nat most 50 words"),
    ("Writing",
     "Turn this into a list of three points, each beginning with a dash: buy bread, call the bank, water the plants",
     "- buy bread\n- call the bank\n- water the plants"),
    ("Reading",
     "Invoice 114: paid on 3 May. Invoice 115: sent, no payment yet. Invoice 116: paid on 9 May. Which one is unpaid? "
     "Answer with its number only.",
     "115\nwithout: 114 | 116\nat most 5 words"),
    ("Reading",
     "The shop opens at nine and closes at six. What does parking cost there? If the text does not say it, answer only: "
     "not in the text",
     "not in the text\nat most 12 words"),
    ("Reading",
     "First mail, from Luis: Can we meet on Monday? Second mail, from Carla: Tuesday suits me better. Third mail, from "
     "Luis: Fine. Who wrote the second mail? Answer with the name only.",
     "Carla\nwithout: Luis"),
    ("Numbers", "What is 15 % of 240?", "36"),
    ("Numbers", "A dinner costs 186 and five people share it equally. How much does each one pay?", "37.2"),
    ("Numbers", "What is the average of 4, 8, 15, 16, 23 and 42?", "18"),
    ("Code", "What does this Python line print? print(sum(n for n in range(10) if n % 3 == 0))", "18"),
    ("Code",
     "This Python loop should print 1 to 5 but stops at 4:\nfor i in range(1, 5):\n    print(i)\nWrite only the corrected "
     "first line.",
     "range(1, 6) | range(1,6) | range(1, 5 + 1) | range(1, 5+1)\nwithout: print | range(1, 5)"),
    ("Code", "What is the value of 'abcdef'[1:4] in Python? Answer with the text only.", "bcd\nwithout: abcd | bcde"),
    ("Spanish",
     "Translate into Spanish: The train leaves at half past seven.",
     "tren\nsiete y media | siete y treinta | 7:30 | 7.30\nwithout: llega"),
    ("Spanish", "¿Cuál es el plural de «lápiz»? Respondé solo con la palabra.", "lápices\nat most 5 words"),
    ("Spanish", "Corregí los acentos y no cambies nada más: «El cafe esta mas frio que ayer»", "El café está más frío que ayer"),
]


def _key(ask, must):
    """A test that was changed is another test: old results do not count for it."""
    return hashlib.sha256(f"{ask}\0{must}".encode()).hexdigest()[:12]


def _proper(kept):
    """The tests in a list that are complete. Its owner may have written into the file."""
    return [{**one, "id": _key(one["ask"], one["must"])} for one in kept
            if isinstance(one, dict) and all(isinstance(one.get(name), str) for name in ("kind", "ask", "must"))]


def _starter():
    return [{"kind": kind, "ask": ask, "must": must} for kind, ask, must in STARTER]


def tests():
    """Its owner's tests. As long as there are none, the ones to begin with."""
    return _proper(here.read(here.home() / "tests.json", _starter()))


def _change(how):
    here.change("tests.json", _starter(), lambda kept: [{name: one[name] for name in ("kind", "ask", "must")} for one in how(_proper(kept))])


def add(kind, ask, must, instead=""):
    """A new test, or a changed one `instead` of an old one."""
    kind, ask = " ".join(str(kind).split())[:24] or "Own", str(ask).strip()
    must = "\n".join(line.strip() for line in str(must).splitlines() if _parts(line))
    if not ask or not must:
        raise Trouble("A test needs a question, and at least one thing that a good answer must have.")
    new = {"kind": kind, "ask": ask, "must": must, "id": _key(ask, must)}

    def how(old):
        if new["id"] in [t["id"] for t in old if t["id"] != instead]:
            raise Trouble("This test already exists.")
        return [new if t["id"] == instead else t for t in old] if instead in [t["id"] for t in old] else [new, *old]
    _change(how)
    return new


def remove(id_):
    _change(lambda old: [t for t in old if t["id"] != id_])


# Judging -----------------------------------------------------------------------------------------------------------------

SAME = str.maketrans({**dict.fromkeys("’‘", "'"), **dict.fromkeys("“”„«»", '"'), **dict.fromkeys("‐‑–—−", "-"), **dict.fromkeys("*`")})
SHORT = re.compile(r"at most ([0-9]{1,6}) words?", re.I)


def _plain(text):
    """Without what makes no difference: capitals, bold, the kind of quotation marks and dashes, and in which of two ways an accent is written."""
    return " ".join(unicodedata.normalize("NFC", text).lower().translate(SAME).split())


def _numbers(text):
    """Every number, read both ways: 1,234.5 and 1.234,5. A point or comma is only left out between thousands, so 3.6 is never 36."""
    out = set()
    for found in re.findall(r"[0-9](?:[0-9.,]*[0-9])?", re.sub(r"(?<=[0-9])[\u00a0\u202f\u2009](?=[0-9]{3}(?![0-9]))", "", text)):
        ways = {found.replace(thousand, "").replace(point, ".") for thousand, point in ((",", "."), (".", ","))
                if re.fullmatch(rf"[0-9]{{1,3}}(?:[{thousand}][0-9]{{3}})+(?:[{point}][0-9]+)?|[0-9]+(?:[{point}][0-9]+)?", found)}
        out |= {float(way) for way in ways or re.split("[.,]+", found)}         # neither: 3,6,9 without spaces, or a date
    return out


def _has(part, answer):
    if re.fullmatch(r"[0-9](?:[0-9.,]*[0-9])?", part):
        return not _numbers(part).isdisjoint(_numbers(answer))
    part = _plain(part) or part
    edge = (r"(?<!\w)" if part[0].isalnum() else "", r"(?!\w)" if part[-1].isalnum() else "")
    return re.search(f"{edge[0]}{re.escape(part)}{edge[1]}", _plain(answer)) is not None


def _parts(line):
    """What stands in one condition, with | between: one of these must be there, or after `without:` none of them."""
    return [part.strip() for part in re.sub(r"^\s*without:", "", line, flags=re.I).split("|") if part.strip()]


def passes(must, answer):
    for line in must.splitlines():
        if short := SHORT.fullmatch(line.strip()):
            if len(re.findall(r"[^\W_]+(?:['’.,]\w+)*", answer)) > int(short[1]):
                return False
        elif (parts := _parts(line)) and any(_has(part, answer) for part in parts) == line.strip().lower().startswith("without:"):
            return False
    return bool(answer.strip())


# Running -----------------------------------------------------------------------------------------------------------------

def _results(kept=None):
    """What each model answered: {model: {test: goes}}. Whatever is not in this form is left out, so that a damaged file spoils only itself."""
    def good(go):
        return isinstance(go, list) and len(go) == 7 and all(isinstance(n, (int, float)) for n in go[:6]) and isinstance(go[6], str)
    kept = here.read(here.home() / "results.json", {}) if kept is None else kept
    return {name: {id_: goes for id_, goes in mine.items() if isinstance(goes, list) and goes and all(map(good, goes))}
            for name, mine in kept.items() if isinstance(mine, dict)}


def _keep(model, test, goes):
    def how(kept):
        kept = _results(kept)
        return {**kept, model["id"]: {**kept.get(model["id"], {}), test["id"]: goes}}
    here.change("results.json", {}, how)


def run(job, names):
    """Lets each model answer what it has not answered yet, or everything once more when nothing is missing. A model that cannot run does not keep
    the others from it."""
    here_ = {m["id"]: m for m in engine.models() if not m["broken"]}
    models, all_tests, results = [here_[n] for n in dict.fromkeys(names) if n in here_], tests(), _results()
    if not models or not all_tests:
        raise Trouble("Choose at least one model." if all_tests else "There are no tests yet.")
    every = [(m, t) for m in models for t in all_tests]
    todo = [(m, t) for m, t in every if len(results.get(m["id"], {}).get(t["id"], [])) < GOES] or every
    turn, failed, whole = engine.Turn(), {}, len(todo) * GOES
    job.at_stop(turn.stop)
    over = []                               # the last answers, the newest first
    for at, (model, test) in enumerate(todo):
        if model["id"] in failed:
            continue
        goes = []
        try:
            for go in range(GOES):
                yield at * GOES + go, whole, f"{model['name']}: {' '.join(test['ask'].split())[:70]}"
                live = job.live = {"n": at * GOES + go, "model": model["name"], "kind": test["kind"], "ask": test["ask"], "go": go + 1, "goes": GOES,
                                   "thought": "", "text": "", "over": list(over)}
                goes.append(_go(model, test, turn, live))
                if turn.stopped:
                    return
                over[:] = [{**{name: live[name] for name in ("n", "model", "ask", "text")}, "good": goes[-1][0], "seconds": goes[-1][1]}, *over[:SHOWN - 1]]
                live["over"] = list(over)
        except Trouble as error:
            failed[model["id"]] = f"{model['name']}: {error}"
        else:
            _keep(model, test, goes)
    if failed:
        raise Trouble(" ".join(failed.values()))
    yield whole, whole, "Done"


def _go(model, test, turn, live):
    """One answer to one test: whether it is good, its times, and how it begins. The model gets the question alone and never hears the conditions.
    What it writes stands in `live` at once, for whoever watches."""
    text, end = "", {}
    for kind, piece in engine.talk(model, [{"role": "user", "content": test["ask"]}], turn, here.settings()["think"], {"num_predict": LONGEST}):
        if kind == "say":
            text += piece
            live["text"] = text[-4000:]
        elif kind == "think":
            live["thought"] = (live["thought"] + piece)[-400:]
        else:
            end = piece
    return [passes(test["must"], text), *(end.get(name, 0) for name in ("seconds", "first", "speed", "tokens")), bool(end.get("cut")), text[:600]]


def scores():
    """What the window draws: for every model that ran, how often each test passed, and its times."""
    ids, out = [t["id"] for t in tests()], []
    for name, all_goes in _results().items():
        mine = [all_goes.get(id_) for id_ in ids]
        goes = [go for test in mine if test for go in test]
        if not goes:
            continue
        seconds, talked = sorted(go[1] for go in goes), [go for go in goes if go[4] > 1]
        at = lambda part: round(seconds[min(len(seconds) - 1, int(part * len(seconds)))], 1)  # noqa: E731, B023
        out.append({"id": name, "cells": [sum(go[0] for go in test) if test else None for test in mine],
                    "speed": round(statistics.median(go[3] for go in talked)) if talked else 0,
                    "first": round(statistics.median(go[2] for go in goes), 1), "tokens": round(statistics.mean(go[4] for go in goes)),
                    "seconds": [at(p) for p in (.1, .25, .5, .75, .9)], "cut": sum(go[5] for go in goes)})
    return out


def answers(id_):
    """What each model said to one test, to look at."""
    return [{"model": name, "goes": [[go[0], go[6]] for go in goes[id_]]} for name, goes in _results().items() if id_ in goes]


def forget(name=""):
    """Throws away the results of one model, or all."""
    here.change("results.json", {}, lambda kept: {model: mine for model, mine in kept.items() if name and model != name})
