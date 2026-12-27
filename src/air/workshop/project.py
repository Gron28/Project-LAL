"""A text file as it is on the disk, with its encoding and its line ends, and which files hold secrets by their name."""
from __future__ import annotations

from dataclasses import dataclass
import difflib
import os
import re

# What only the owner may see: keys, passwords and tokens. Program files about such things, like token.py, are ordinary code.
KEYS = re.compile(r".*\.env|\.env(?:rc|\..+)?|.*\.(?:pem|key|p12|pfx|jks|keystore|kdbx|ppk|gpg)|id_(?:rsa|dsa|ecdsa|ed25519).*"
                  r"|[._](?:netrc|npmrc|pypirc|pgpass|git-credentials|htpasswd)", re.I)
HOLDS = re.compile(r"secret|credential|passw(?:or)?d|service[-_]?account|(?:^|[-_. ])(?:tokens?|api[-_]?keys?)(?:$|[-_. ])", re.I)
SAMPLE = re.compile(r"\.(?:example|sample|template|dist)(?:\.\w+)?$", re.I)
DATA = {"", ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".txt", ".properties", ".xml", ".csv"}
SECRET_FOLDERS = {"secrets", ".ssh", ".aws", ".gnupg", ".azure", ".kube"}


def differences(before, now):
    """Where the lines of a file are different: [(first, last, first, last)], before and now. Looking for the longest common runs in all of a long file
    takes minutes when a name has got another one in a thousand places, so what is the same at the same place is left out first."""
    count = min(len(before), len(now))
    if len(before) == len(now) and 2 * sum(a == b for a, b in zip(before, now)) > count:
        return [(n, n + 1, n, n + 1) for n in range(count) if before[n] != now[n]]
    top = next((n for n in range(count) if before[n] != now[n]), count)
    end = next((n for n in range(count - top) if before[-1 - n] != now[-1 - n]), count - top)
    codes = difflib.SequenceMatcher(None, before[top:len(before) - end], now[top:len(now) - end], autojunk=False).get_opcodes()
    return [(a + top, b + top, c + top, d + top) for how, a, b, c, d in codes if how != "equal"]


@dataclass(frozen=True)
class Text:
    """A text file as it is on the disk, and the same with plain line ends for everybody who works on it."""
    raw: bytes
    text: str
    encoding: str = "utf-8"
    mark: bytes = b""       # a byte order mark at the beginning
    ends: str = "\n"

    @classmethod
    def of(cls, raw):
        for mark, encoding in ((b"\xef\xbb\xbf", "utf-8"), (b"\xff\xfe", "utf-16-le"), (b"\xfe\xff", "utf-16-be")):
            if raw.startswith(mark):
                break
        else:
            mark, encoding = b"", "utf-8"
        for encoding in (encoding, "cp1252", "latin-1"):
            try:
                text = raw[len(mark):].decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        double = text.count("\r\n")
        return cls(raw, text.replace("\r\n", "\n"), encoding, mark, "\r\n" if double * 2 > text.count("\n") else "\n")

    def encode(self, text):
        """New content in the form of the old: the same encoding, line ends, and end of the file. Raises ValueError for a character it cannot hold."""
        if self.text and not self.text.endswith("\n"):
            text = text.rstrip("\n")
        before = self.raw[len(self.mark):].decode(self.encoding)
        if before.count("\r\n") in (0, before.count("\n")):
            text = text.replace("\n", self.ends)
        else:       # a file with both kinds keeps them line by line
            old, new = before.split("\n"), text.split("\n")
            plain = [line.removesuffix("\r") for line in old]
            fresh, at = [], 0
            for a, b, c, d in [*differences(plain, new), (len(old), 0, len(new), 0)]:
                # A line that only changed keeps its own end.
                ends = [self.ends[:-1] if i < len(new) - 1 else "" for i in range(c, d)]
                ends = [line[len(line.rstrip("\r")):] for line in old[a:b]] if b - a == d - c else ends
                fresh += old[at:a] + [line + end for line, end in zip(new[c:d], ends)]
                at = b
            text = "\n".join(fresh)
        try:
            return self.mark + text.encode(self.encoding)
        except UnicodeEncodeError as error:
            raise ValueError(f"the file is written in {self.encoding}, which has no character “{text[error.start]}”") from None


@dataclass(frozen=True)
class Check:
    """What is tried, and with what."""
    name: str               # page, program, window
    command: tuple


def secret(path):
    """Whether a file is of the kind that holds keys or passwords."""
    *folders, name = path.split("/")
    if SECRET_FOLDERS & {folder.lower() for folder in folders}:
        return True
    stem, suffix = os.path.splitext(name)
    return not SAMPLE.search(name) and bool(KEYS.fullmatch(name) or suffix.lower() in DATA and HOLDS.search(stem))
