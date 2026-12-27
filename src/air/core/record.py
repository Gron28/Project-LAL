"""What was done, written down while it happens, so that after a bad call nobody has to guess.

One file per conversation, one line per step, on the disk before the next step begins: it is still there when the program is ended in the middle. The
first line says which code ran, because a log was once compared with a newer file than the one that had made it. All of it stays on this computer, and
none of it ever goes to a model.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import threading
import time

from ..basics import VERSION, plain

FILES, PICTURES = 20, 40            # so many conversations and pictures are kept
LONGEST = 4000                      # letters of one value; the rest of a page or a long file is of no use here
HIDDEN = "•••"
# The tools whose steps the owner wants to find again. Single clicks, pictures and searches would only hide them.
CHANGES = {"change_files", "edit_file", "write_file", "make_document", "undo", "reminders", "tell_me_when", "settings", "notes"}
# Keys and passwords by their form. secret() is for those that are known.
SHAPES = re.compile(r"""
    -----BEGIN[ ][A-Z ]*PRIVATE[ ]KEY-----.*?(?:-----END[ ][A-Z ]*-----|\Z)
    | \b(?:(?:sk|pk|rk|gh[opusr]|glpat|npm|pypi|hf|xox[abeoprs]|github_pat)[-_]|AIza)[A-Za-z0-9_-]{16,}
    | \b(?:AKIA|ASIA)[A-Z0-9]{16}\b
    | \beyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]*
    | (?<=://)[^\s/:@]+:[^\s/@]+(?=@)
    """, re.X | re.S)
CARD = re.compile(r"(?<![\d.])(?:\d{4}[ -]?){3}\d{1,7}(?![\d.])")
NAMED = re.compile(r"""(?i)\b((?:pass(?:word|wort|phrase|code)?|pwd|contrase(?:ñ|n)a|clave|api[ _-]?key|secret|token|bearer|authorization)\b
    ["']?\s*(?:[:=]|\bis\b|\bes\b)?\s*["']?)
    ([^\s"',;]{4,})""", re.X)
# “My password is gatito”, as somebody says it. What is no password then, and what is one only with a number in it.
SAID = re.compile(r"""(?i)\b((pass(?:word|phrase|code)|contrase(?:ñ|n)a|clave|pin|c(?:o|ó)digo|code)(?:\s+(?:for|to|of|de|del|para)(?:\s+\w+){1,3}?)?
    (?:'s|\s+is|\s+es)\s*:?\s+["']?)([^\s"',;]{4,})""", re.X)
STATES = set("""wrong incorrect invalid correct right good fine okay
    saved stored written typed entered hidden shown empty missing needed required asked known unknown
    changed expired spent gone lost broken there here inside under what that this your with from only still just very short long weak strong
    escrita escrito
    incorrecta incorrecto correcta correcto invalida invalido valida valido buena bien mala nueva nuevo vieja viejo corta corto larga larga debil
    fuerte secreta secreto muy esta este esto igual para como lo que mejor necesaria necesario obligatoria obligatorio""".split())


class Record:
    def __init__(self, folder):
        self.folder, self.lock, self.secrets = Path(folder), threading.Lock(), set()
        self.name, self.number, self.lost, self.start = "", 0, 0, time.monotonic()

    def began(self, **facts):
        """More for the beginning: which model, which settings. The first line of every file says by itself which code runs."""
        self.step("facts", **facts)

    def step(self, kind, **data):
        """One line. Never raises: a full disk must not stop the work. `lost` counts the lines that could not be written."""
        with self.lock:
            try:
                self.folder.mkdir(parents=True, exist_ok=True)
                if not self.name:
                    name = time.strftime("%Y%m%d-%H%M%S") + f"-{os.getpid()}"
                    while (self.folder / f"{name}.jsonl").exists():
                        name += "b"
                    self._keep("*.jsonl", FILES - 1)
                    self._line(name, "began", {"version": VERSION, "folder": str(Path(__file__).parents[1]), "code": code()})
                    self.name = name
                self._line(self.name, kind, data)
            except (OSError, ValueError, TypeError, RecursionError):
                self.lost += 1

    def _line(self, name, kind, data):
        line = json.dumps({"at": round(time.time(), 3), "kind": kind, **self.hidden(data)}, ensure_ascii=False)
        # Opened anew for every line: then nothing is lost when the process is killed, and nothing is held open when the owner deletes the past.
        with open(self.folder / f"{name}.jsonl", "ab") as file:
            file.write(line.encode("utf-8", "replace") + b"\n")

    def picture(self, shot):
        """Keeps the picture of a Shot and returns its name, or "" when there is none, when nobody knows which windows are in it, or when one that the
        owner wants to be left alone has the keyboard."""
        if not shot.picture or not shot.panes or any(pane.private and pane.window.id == shot.front for pane in shot.panes):
            return ""
        with self.lock:
            self.number += 1
            kind = "png" if shot.picture[:4] == b"\x89PNG" else "jpg"
            name = f"{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}-{self.number:04d}.{kind}"
            try:
                self.folder.mkdir(parents=True, exist_ok=True)
                self._keep("*.jpg", PICTURES - 1, "*.png")
                (self.folder / name).write_bytes(shot.picture)
                return name
            except OSError:
                self.lost += 1
                try:
                    (self.folder / name).unlink(missing_ok=True)        # half a picture
                except OSError:
                    pass
                return ""

    def _keep(self, form, most, other=None):
        """Deletes the oldest files of a form but `most`. Their names begin with the time."""
        files = sorted([*self.folder.glob(form), *(self.folder.glob(other) if other else ())], key=lambda path: path.name)
        for path in files[:max(0, len(files) - most)]:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass            # another program looks at it just now; it goes the next time

    def secret(self, text):
        """This text is in no line that is written from now on. It is kept in memory only."""
        text = str(text).strip()
        if len(text) >= 4:
            with self.lock:
                self.secrets.add(text)

    def hidden(self, value):
        """The same without what is secret in it."""
        if isinstance(value, str):
            for secret in sorted(self.secrets, key=len, reverse=True):
                value = value.replace(secret, HIDDEN)
            value = CARD.sub(lambda found: HIDDEN if _card(found[0]) else found[0], SHAPES.sub(HIDDEN, value))
            value = NAMED.sub(lambda found: found[1] + HIDDEN if _secretive(found) else found[0], value)
            value = SAID.sub(lambda found: found[1] + HIDDEN if _said(found) else found[0], value)
            return value if len(value) <= LONGEST else f"{value[:LONGEST]}… ({len(value)} letters)"
        if isinstance(value, (bytes, bytearray)):
            return f"{len(value)} bytes"
        if isinstance(value, dict):
            return {self.hidden(str(key)): self.hidden(one) for key, one in value.items()}
        if isinstance(value, (list, tuple, set, frozenset)):
            return [self.hidden(one) for one in value]
        if value is None or isinstance(value, (bool, int, float)):
            return value
        return self.hidden(str(value))

    def readable(self, you, yes, air="LAL Air"):
        """This conversation as its owner would tell it: what they said, what Air answered, asked and did, without anything technical. Returns the
        file, which lies beside the others and is forgotten with them, or None when nothing was said yet. `you`, `yes`: in their language."""
        lines = []
        with self.lock:
            try:
                steps = [json.loads(line) for line in (self.folder / f"{self.name}.jsonl").read_text("utf-8").splitlines()] if self.name else []
                for step in steps:
                    kind, who, text = step["kind"], step.get("who"), str(step.get("text", "")).strip()
                    if kind == "words" and who in ("Owner", "Air") and text:
                        lines.append((step["at"], you if who == "Owner" else air, text))
                    elif kind == "words" and who == "Done" and text.partition(":")[0] in CHANGES and ": Nothing was done" not in text:
                        told = re.sub(r"(?<=[.!?]) [^.!?]*:$", "", text.partition(": ")[2])         # without “It says now:”
                        lines.append((step["at"], "", f"– {told}"))
                    elif kind == "question":
                        lines.append((step["at"], air, f"{text} – {yes if step.get('answer') == 'yes' else step.get('answer') or '…'}"))
                if not lines:
                    return None
                path = self.folder / "conversation.txt"
                told = [f"{time.strftime('%H:%M', time.localtime(at))}  {f'{who}: ' if who else ''}{' '.join(text.split())}"
                        for at, who, text in lines]
                path.write_text("\n\n".join([time.strftime("LAL Air, %Y-%m-%d", time.localtime(lines[0][0])), *told]) + "\n", "utf-8")
                return path
            except (OSError, ValueError, KeyError, TypeError):
                return None

    def forget(self):
        """Deletes everything that was written down here. Returns the names of the files that another program holds; those are empty at least, if
        possible."""
        with self.lock:
            left, self.name = [], ""
            for path in [path for path in self.folder.glob("*") if path.is_file()] if self.folder.is_dir() else []:
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    left.append(path.name)
                    try:
                        os.truncate(path, 0)
                    except OSError:
                        pass
            return left


def _card(number):
    """Whether the last digit fits the others, as on every card. Four sizes of a screen are no card."""
    digits = [int(sign) for sign in number if sign.isdigit()][::-1]
    return len(digits) >= 13 and (sum(digits[::2]) + sum(sum(divmod(2 * digit, 10)) for digit in digits[1::2])) % 10 == 0


def _secretive(found):
    """“password: hunter2” but not “password field” or “the token is spent”: behind a sign, or with a digit or a sign in it."""
    return bool(re.search(r"[:=]", found[1])) or bool(re.search(r"[\d\W_]", plain(found[2]).strip(".!?)")))


def _said(found):
    """“The password is gatito” but not “the password is wrong”; of a code only one with a number: “the code is broken”."""
    return bool(re.search(r"\d", found[3])) or plain(found[2]) not in ("pin", "code", "codigo") and plain(found[3]).strip(".!?)") not in STATES


def code():
    """A short number for the source files that run, so that a record can be compared with the right ones."""
    sign, folder = hashlib.sha256(), Path(__file__).parents[1]
    try:
        for path in sorted(folder.rglob("*.py")):
            sign.update(path.relative_to(folder).as_posix().encode() + b"\0" + path.read_bytes().replace(b"\r\n", b"\n"))
    except OSError:
        return ""
    return sign.hexdigest()[:12]


__all__ = ["Record", "code"]
