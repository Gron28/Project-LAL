"""Starts a program where it can do no harm, uses it as a hurried person would, and writes down what goes wrong.

A page opens in a browser without a window, a sound or a network. A Python program runs in the box, with files made for it, and its window is played.
What either does with its time is seen at once, because the clock is moved on by hand.
"""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import re
import time

from ..basics import Trouble
from ..box import Box
from ..doctor import browser
from . import checks
from .checks import Ran
from .project import Check

WORK, IDLE = 5, 8          # seconds of work after which a program runs for ever, and of doing nothing after which it waits for something from outside
QUIET = ("--headless=new", "--dump-dom", "--enable-logging=stderr", "--window-size=1200,800", "--mute-audio", "--disable-gpu", "--no-first-run",
         "--no-default-browser-check", "--disable-extensions", "--disable-sync", "--disable-component-update", "--disable-background-networking",
         # Every address, also one on this computer, is asked for at a door that nobody opens.
         "--proxy-server=127.0.0.1:9", "--proxy-bypass-list=<-loopback>", "--host-resolver-rules=MAP * ~NOTFOUND", "--force-webrtc-ip-handling-policy=disable_non_proxied_udp")
GOES_ON = re.compile(r"the trial goes on (\d+)")         # what probe.js writes, with the time
NOTED = re.compile(r"the trial has found (\{.*\})")
WORLDS = ("all", "still", "keys")                        # what probe.js does with its copies of a page
ROUND = 4                                                # the four arrows are pressed three times in “keys”, before the other keys
ARROWS = re.compile(r"Arrow(?:Up|Down|Left|Right)|<(?:Key(?:Press)?-)?(?:Up|Down|Left|Right)>|[\"'](?:Up|Down|Left|Right)[\"']")
LISTENS = re.compile(r"\bkey(?:down|up|press)\b|<Key(?:Press)?>")
ENDS = re.compile(r"game over|you los[et]|perdiste|has perdido|fin del juego|(?:juego|partida) terminad[oa]", re.I)
LOGGED = re.compile(r'CONSOLE:\d+\] "((?:Uncaught|Access to|Failed to load|Not allowed to load).*)", source: (\S+) \((\d+)\)')


def page(path, text, base, home, stop, seconds=25):
    """Opens a web page and uses it: Ran. `base` is the folder that its other files are in."""
    chrome = browser()
    check = Check("page", (Path(chrome).stem or "browser", path))
    if not chrome:
        return Ran(check, trouble="there is no Chrome or Edge")
    box = Box(stop=stop, home=home)         # only for its folder, which goes away for sure; the browser shuts the page in by itself
    folder = box.work
    try:
        box.bring(Path(__file__).with_name("probe.js"))
        # Nothing is saved on the disk of the owner, whatever the page wants.
        box.put("profile/Default/Preferences", json.dumps({"download_restrictions": 3, "download": {"default_directory": str(folder)}}))
        first = f'<script charset="utf-8" src="{(folder / "probe.js").as_uri()}"></script><base href="{base.as_uri()}/">'
        # In the first line, so that all others keep their numbers.
        head = re.match(r"\s*(?:<!doctype[^>]*>)?\s*(?:<html\b[^>]*>)?\s*(?:<head\b[^>]*>)?", text, re.I)
        box.put("world.html", text[:head.end()] + first + text[head.end():])
        frames = "".join(f'<iframe src="world.html?{world}" style="width: 1200px; height: 800px"></iframe>' for world in WORLDS)
        box.put("page.html", f"<!DOCTYPE html>{frames}")
        # The browser may take long to close, and by then everything is known.
        status, output = checks.run((chrome, *QUIET, f"--user-data-dir={folder / 'profile'}", (folder / "page.html").as_uri()), folder, seconds, stop,
                                    enough=lambda data: data.count(b"the trial has found") >= len(WORLDS))
        ended = time.time()
    finally:
        box.clean()
    worlds = {found["world"]: found for found in map(json.loads, NOTED.findall(output))}
    if "all" not in worlds:
        if status is not None:
            return Ran(check, trouble="the browser gave no answer")
        if ended - int((GOES_ON.findall(output) or [ended * 1000])[-1]) / 1000 < 0.4 * seconds:
            return Ran(check, trouble="the browser was not ready in time, because the computer is busy")
        return Ran(check, 1, wrong := f"{path} does not come to rest: something in it runs for ever, and the browser stopped answering.", frozenset({wrong}))
    found = worlds["all"]
    errors = {error["text"]: error for world in worlds.values() for error in reversed(world["errors"]) if error["text"] != "Script error."}
    lines = [f"{path}:{error['line']}: {error['text']}" if error["line"] else error["text"] for error in errors.values()]
    for words, source, line in LOGGED.findall(output):
        name = path if "/world.html?" in source else source.removeprefix(base.as_uri() + "/")
        if not any(words[:80] in known for known in lines):
            lines.append(f"{name}:{line}: {words}")
    lines = [line for line in lines if "SyntaxError" in line] or lines          # the others only follow from it
    if not lines and len(worlds) == len(WORLDS):
        lines, found["seen"] = _played(text, worlds["still"], worlds["keys"])
        found["seen"] += ["no end"] if ENDS.search(text) and "over" not in found["seen"] else []
        found["advice"] = "judge" if found["fields"] and not found.get("sums") and "clock" not in found["seen"] else ""
    if found.get("stopped") and not lines:
        return Ran(check, trouble=found["stopped"].split("\n")[0])
    return Ran(check, 1 if lines else 0, "\n".join(lines), frozenset(re.sub(r"^\S+:\d+: ", "", line) for line in lines), facts=found)


def _played(text, still, keys):
    """What the same program did without and with its keys, compared: (the mistakes, what was seen to be right)."""
    without, used, seen = still["looks"], keys["looks"], [*still["seen"]]
    if still.get("over", 9999) <= 600:
        return [f"The game is over after {still['over'] / 1000:.1f} seconds when nobody presses a key, so nobody can play it. It has to begin slower, or further away from "
                "what ends it."], seen
    if keys.get("says") or ARROWS.search(text):
        last = used[ROUND * 2:ROUND * 3 + 1]            # while all four arrows were pressed for the third time
        if without[:ROUND * 3 + 1] == used[:ROUND * 3 + 1]:
            return ["The arrow keys change nothing: with them the same happens as without them."], seen
        if len(set(last)) == 1 and "over" not in keys:
            return ["After a few arrow keys everything stands still, and no arrow key changes anything any more, although nothing says that it is over."], seen
        seen.append("arrows")
    elif LISTENS.search(text) and without == used:
        return ["The program listens to the keys, but none of them changes anything."], seen
    return [], seen


# Something to work on. Two photos were taken in the same second, and the names hold spaces and accents, as in the folders of real people.
PHOTO = b"\xff\xd8\xff\xe1\x00\x40Exif\x00\x00MM\x00*2024:05:17 10:30:00\x00%d\xff\xd9"
SAMPLE = {"IMG_1.jpg": PHOTO % 1, "IMG_2.JPG": PHOTO % 2, "Año nuevo.jpg": b"\xff\xd8\xff\xd9", "notes.txt": "one two\nthree\n", "old/list.txt": "milk\nbread\n",
          "table.csv": "name,date,amount\nAna,2024-01-05,10.5\nLuis,2024-02-07,20\n", "data.json": '{"items": [{"name": "Ana", "amount": 3}]}'}
FEWER = re.compile(r"\b(?:delet|remov|merg|join|combin|compress|zip|clean|borr|elimin|un[ie]|junt|comprim|limpi)", re.I)
# What a wish does with files, and which ones it means; “files” are all of them. A condition (“older than a year”) may fit none of the samples.
MOVES = re.compile(r"\b(?:renam\w+|mov(?:e|es|ing)|delet\w+|remov\w+|cop(?:y|ies|ying)|renombr\w+|muev\w+|mover|borr\w+|elimin\w+|copi\w+)\b", re.I)
MAKES = re.compile(r"\b(?:sorts?|organi[sz]\w+|convert\w*|merg\w+|join\w*|combin\w+|compress\w*|zips?|split\w*|orden\w+|convi?ert\w+|unen?|unir\w*"
                   r"|(?<=que )una(?= (?:l[oa]s|tod|vari))|junt\w+|comprim\w+|divid\w+)\b", re.I)
MEANT = ((r"photos?|pictures?|images?|fotos?|im[aá]gen(?:es)?", "jpg jpeg png heic gif webp bmp tif tiff"), (r"pdfs?", "pdf"), (r"csvs?", "csv"),
         (r"songs?|music|mp3s?|canci[oó]n(?:es)?|m[uú]sica", "mp3 flac wav m4a ogg"), (r"v[ií]deos?", "mp4 mov avi mkv"), (r"jsons?", "json"),
         (r"txts?|text(?= files?)|de texto", "txt md"))
SOME = re.compile(r"\b(?:that|which|with\w*|if|when|larger|bigger|smaller|older|newer|than|duplicat\w+|empty|only"
                  r"|que|con|sin|si|cuando|m[aá]s|mayor\w*|menor\w*|repetid\w+|vac[ií]\w+|s[oó]lo)\b", re.I)
WINDOW = re.compile(r"^\s*(?:import|from)\s+(?:tkinter|turtle)\b", re.M)
# How Python writes a value for programmers
INNER = re.compile(r"\bb'[^'\n]*'|<[\w.]+ (?:object )?at 0x[\da-fA-F]+>|<(?:function|bound method|class) [^>\n]*>")


def program(path, files, task, home, stop, given=None, seconds=120):
    """Runs a Python program in the box: Ran. `files` are the program and what it loads: {path: content}. Without `given`, its arguments are guessed.
    A loop without an end is found much earlier; the time is for a computer that is busy with other things."""
    text = files[path].decode("utf-8", "replace")
    window, facts, guess = bool(WINDOW.search(text)), {}, given is None
    check, toolkit = Check("window" if window else "program", ("python", path)), importlib.util.find_spec("tkinter") if window else None
    if window and not toolkit:
        return Ran(check, trouble="this Python has no tkinter, which opens windows (on Linux: sudo apt install python3-tk)")
    box = Box(stop=stop, home=home)
    try:
        if problem := box.ready():
            return Ran(check, trouble=problem)
        for name, content in files.items():
            box.put(name, content)
        for name in ("stage.py", *(("stage_tk.py",) if window else ())):
            box.bring(Path(__file__).with_name(name))
        for file in Path(toolkit.origin).parent.glob("*.py") if window else ():
            box.bring(file, f"tkinter/{file.name}")
        verb, kinds = MOVES.search(task), _meant(task)
        # A program that moves PDF files has to find some.
        none = verb and kinds and not any(name.lower().endswith(kinds) for name in SAMPLE)
        more = {f"{name}.{kinds[0]}": name.encode() for name in ("First", "Second one")} if none else {}
        for name, content in {**SAMPLE, **more}.items():
            os.utime(box.put(f"sample/{name}", content), (1715941800, 1715941800))
        stage = lambda world: [box.python, "stage.py", str(WORK), str(IDLE), world, path]
        start, wrong, after = stage("all"), "", {}
        if given is None and "argparse" in text:
            ran = box.run([*start, "--help"], seconds)
            wrong, _ = checks.noted(ran.output)
            facts["usage"] = " ".join((re.search(r"^usage: (.*(?:\n +\S.*)*)", ran.output, re.M) or [0, ""])[1].split())
            given = arguments(facts["usage"], text)
        elif given is None and "sys.argv" in text:
            usage = " ".join(re.findall(r"<\w+>|\[\w+\]", (re.search(r"[Uu]s(?:age|o)\b.*", text) or [""])[0]))
            given = arguments(usage, text) if usage else _positions(text)
        # What changes files only shows at first what it would do. With --yes it does it.
        given, first = list(given or ()), _files(box.work)
        for dry in () if wrong else (True, False) if "--yes" in facts.get("usage", "") else (False,):
            before = _files(box.work)
            ran = box.run([*start, *given], seconds)
            after = _files(box.work)
            wrong, seen = checks.noted(ran.output)
            wrong = wrong or ("" if ran.status else _spoiled(before, after, dry and not seen.get("asked"), task))       # it may ask instead
            if wrong or ran.status != 0:
                break
            given += ["--yes"] if dry else []
        if guess and not window and not wrong and not ran.status:
            works = kinds != () and (verb or MAKES.search(task))
            if after == first and works and not SOME.search(task[works.end():]) and (verb or not re.sub(r"@@\{.*", "", ran.output).strip()):
                there = ", ".join(path for path in first if path.startswith("sample/") and "/" not in path[7:])
                wrong = f"It has changed nothing: after it ran, all files are as they were. In the folder it was given are {there}."
            elif verb and any(path not in after for path in first):
                again = box.run([*start, *given], seconds)
                wrong = "" if again.status else _again(after, _files(box.work))
            # What code cannot know is said, so that the owner looks there first.
            facts["advice"] = "" if after != first else "none changed" if works else "judge"
        if window and not wrong and not ran.status and "looped" in ran.output:
            still, keys = (checks.noted(box.run([*stage(world), *given], seconds).output) for world in ("still", "keys"))
            wrong = still[0] or keys[0]
            if not wrong and "looks" in still[1] and "looks" in keys[1]:
                lines, facts["seen"] = _played(text, still[1], keys[1])
                wrong = "\n".join(lines)
                facts["seen"] += ["no end"] if ENDS.search(text) and "over" not in facts["seen"] else []
    except (Trouble, OSError) as error:
        return Ran(check, trouble=str(error))
    finally:
        box.clean()
    said = re.sub(r"\n@@\{.*\s*$", "", ran.output).strip()
    facts.update(checks.noted(ran.output)[1], given=given)
    absent = re.search(r"No module named '(\w+)", wrong)
    if facts.get("closed") or absent and not any(name.split("/")[0].split(".")[0] == absent[1] for name in files):
        return Ran(check, trouble=f"it needs {facts.get('closed') or absent[1]}, which is not in the closed box", facts=facts)
    if "waits" in facts and not wrong:
        return Ran(check, trouble=f"it started, and then waited for something from outside (line {facts['waits']})", facts=facts)
    if ran.status is None and not wrong:
        return Ran(check, trouble=f"it did not come to an end in {seconds} seconds", facts=facts)
    if window and not wrong and not facts.get("looped") and not ran.status:
        wrong = "The window closes at once, because mainloop() is never called."
    elif not wrong and (inner := INNER.search("\n".join([said, *after]))):
        wrong = f"It shows “{inner[0]}”, which is how Python writes a value for programmers. Bytes become text with .decode()."
    if wrong:
        return Ran(check, 1, wrong, frozenset(re.findall(r"^(?!Traceback)\w.*$", wrong, re.M)), facts=facts)
    return Ran(check, ran.status, said, facts=facts)


def arguments(usage, text):
    """Something fitting for everything that a program needs to be told. `usage` is what argparse says: “tool.py [-h] --size N folder”."""
    # A “[folder]” that may be left out is given all the same. Without it a program would look where nothing is.
    usage = re.sub(r"\[(<?\w[\w-]*>?)(?: \.\.\.)?\]", r"\1", usage)
    given, words = [], re.sub(r"\[[^\[\]]*(?:\[[^\]]*\][^\[\]]*)*\]", " ", usage).split()
    words = [word for before, word in zip(["", *words], words) if word != before]       # “files [files ...]”
    for before, word in zip(["", *words], words):
        if word.startswith("-"):
            given.append(word)
        elif re.fullmatch(r"<?[\w-]+>?", word):
            about = f"{before if before[:1] == '-' else ''} {word}".lower()
            number = re.search(rf"[\"']{re.escape(word.strip('<>').lower())}[\"'][^)]*type=(?:int|float)", text)
            given.append(next((value for form, value in FITTING if re.search(form, about)), "Ana") if not number else "3")
    # A file of the kind that the program speaks of.
    kind = next((name for form, name in (("json", "data.json"), ("csv", "table.csv"), ("jpe?g|image|imagen|foto|photo", "IMG_1.jpg")) if re.search(form, text)), "notes.txt")
    return [value.replace("FILE", kind) for value in given]


FITTING = ((r"number|count|seconds|minutes|size|width|cantidad|numero|segundos|minutos", "3"), (r"out|dest|target|salida|destino", "sample/result.txt"),
           (r"folder|dir|path|source|src|carpeta|ruta|origen|photos|fotos", "sample"), (r"file|input|archivo|entrada|csv|json", "sample/FILE"))


def _meant(task):
    """The endings of the files that a wish speaks of: none when it means files of every kind, () when it speaks of no files at all."""
    kind = "|".join(form for form, _ in MEANT)
    task = re.sub(rf"\b({kind})\s+files?\b|\barchivos?\s+({kind})\b", r"\1\2", task, flags=re.I)
    if re.search(r"\b(?:files?|archivos?|documents?|documentos?|everything|todo)\b", task, re.I):
        return None
    return tuple(ending for form, endings in MEANT if re.search(rf"\b(?:{form})\b", task, re.I) for ending in endings.split())


def _positions(text):
    """What a program gets that reads sys.argv by itself: for each place that it looks at, something of the kind that it makes of it."""
    folder, given = re.search(r"\b(?:iterdir|r?glob|listdir|walk|scandir|is_dir|isdir)\b", text), []
    for n in range(1, max(map(int, re.findall(r"sys\.argv\[(\d+)\]", text)), default=1) + 1):
        name = (re.search(rf"(\w+)\s*=\s*(?:[\w.]+\()*sys\.argv\[{n}\]", text) or [0, "folder" if folder else "file"])[1]
        used = lambda by: re.search(rf"\b(?:{by})\(\s*(?:sys\.argv\[{n}\]|{name}\b)", text)
        opened = not folder and (used("open|Path") or name == "path")
        given += arguments("number" if used("int|float|Decimal") else "file" if opened else name.lower(), text)
    return given


def _again(before, after):
    """What a second start did to files that had their new names already, or ""."""
    old = next((path for path in before if path not in after), "")
    new = next((path for path in after if old and path not in before and after[path] == before[old]), "")
    return (f"Started a second time, it renames what it has renamed already: {old} became {new}. "
            "It has to leave out a file whose name is right already.") if new else ""


def _files(folder):
    """The files of the program in the box: {path: its size and beginning}."""
    ours, found = {"tkinter", ".temp", "stage.py", "stage_tk.py"}, {}
    for path in folder.rglob("*"):
        if path.is_file() and path.relative_to(folder).parts[0] not in ours:
            with path.open("rb") as file:
                found[path.relative_to(folder).as_posix()] = path.stat().st_size, file.read(65536)
    return found


def _spoiled(before, after, dry, task):
    """What a program did with the files that its owner would not want, or ""."""
    touched = [path for path in before if after.get(path) != before[path]]
    if dry and touched:
        return f"Without --yes it has changed {touched[0]} already. There it may only show what it would do."
    for old in touched:
        new = next((path for path in after if path not in before and after[path] == before[old] and path.split("/")[0] != old.split("/")[0]), "")
        if new and old not in after:
            return f"{old} is now {new}, so it has left its folder. The new name needs the folder of the file: path.with_name(name)."
    if kinds := _meant(task):
        other = next((path for path in touched if path.startswith("sample/") and not path.lower().endswith(tuple(f".{kind}" for kind in kinds))), "")
        if other:
            return f"It has changed {other}, too, and that was not asked for. Only files with these endings are meant: {', '.join(kinds)}."
    if len(after) < len(before) and not FEWER.search(task):
        return f"Files were lost: of {len(before)} files only {len(after)} are left. Two got the same name, and one replaced the other. When a name is taken, add a number."
    return ""
