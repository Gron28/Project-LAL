"""What hearing needs beside LAL Air itself: the library that recognises speech, and a model of speech. Both run on this computer.

Every file is known by its size and SHA-256, so only exactly the tried ones are used. A file gets its name when it is whole; what an interruption left
is continued the next time.
"""
from __future__ import annotations

from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
import hashlib
import http.client
import os
from pathlib import Path
import platform
import queue
import sys
import threading
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import zipfile

from ..basics import Stopped

# sherpa-onnx 2.0.4, Apache-2.0 licence. Only its two libraries are used, so neither pip nor any other package is needed.
WHEELS = "https://files.pythonhosted.org/packages/"
LIBRARIES = {               # address, size and SHA-256 of the package, and the same for what is taken out of it; the library itself comes first
    ("win32", "amd64"): (
        "17/1c/c257f40d17c228c627961f7d65fbb2aa4397c7393cb6779b99eeb32f9947/sherpa_onnx_core-2.0.4-py3-none-win_amd64.whl",
        18346926, "c4ae7a06bedc35b52f1278c2dbddd5d33758ae0573a11357bcf87577c8502574", {
            "sherpa_onnx/lib/sherpa-onnx-c-api.dll": (5864960, "ed3560d8abd22766f97c873c00e51701fa92be2a2b9a20646e21a8cde681fb6a"),
            "sherpa_onnx/lib/onnxruntime.dll": (17799168, "7f66f939a881baf4f46a2216496798edf4a1429878b646d12674aa62f27d8a25")}),
    ("linux", "x86_64"): (
        "eb/49/72fc824414b42d3f0729f9b6ed7f43c1c506b085b0f927f6217ebcbe6c02/sherpa_onnx_core-2.0.4-py3-none-manylinux2014_x86_64.whl",
        11797675, "085a997fd0d12f1b0dcc98c72dfeed8127be31d88399fb28122c524cb4585698", {
            "sherpa_onnx/lib/libsherpa-onnx-c-api.so": (8144512, "b39629eda4ebcac8d952a928a2ef36d0b23d519a1b31cbdba1f87776602bfba7"),
            "sherpa_onnx/lib/libonnxruntime.so": (27026609, "4b3607aebd1784b26b6f9b20e4bd974c7ab8287043e4d095cb7d2cb40b5e566e")}),
}
VERSION = "sherpa-onnx-2.0.4"

# Parakeet TDT 0.6b v3 by NVIDIA, CC-BY-4.0 licence: English, Spanish and 23 other languages of Europe, also mixed in one sentence. Beside it a
# small model that only finds voices: Silero VAD, MIT licence.
MODELS = "https://huggingface.co/csukuangfj/"
MODEL = "parakeet-v3"
PARAKEET = "sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8/resolve/47ae16ffe8296c615b38407145d645adf5f9e8c0/"
FILES = {
    MODEL: {
        PARAKEET + "encoder.int8.onnx": (653312901, "269c3819b33395c9a85b68afa6378d76cb52ccb2f38cb9e657285c23e0a1ebe8"),
        PARAKEET + "decoder.int8.onnx": (11845274, "0222a86147299d4dee90edf95b6d13827edb42ad8b7c9cf0b2582f030937c0b5"),
        PARAKEET + "joiner.int8.onnx": (6355277, "cbd02f3696e9944970111fb439d9c3fd365a80374565f13f2b9c7007d253fc98"),
        PARAKEET + "tokens.txt": (93939, "d58544679ea4bc6ac563d1f545eb7d474bd6cfa467f0a6e2c1dc1c7d37e3c35d"),
        "vad/resolve/fba88cd2e921609e7675c3aaf51e0b9b295da4bc/silero_vad.onnx":
            (1807522, "a35ebf52fd3ce5f1469b2a36158dba761bc47b973ea3382b3186ca15b1f5af28")},
}

TRIES = 5                       # for each file; a short break of the connection is no reason to give up
FULL = 28                       # the number of the error “no space left on the disk”
ONE = threading.Lock()          # held while files are fetched: after a stop the old connection may still hang for a while

AGENT = "Mozilla/5.0 (compatible; model download)"      # says nothing about the owner


@dataclass(frozen=True)
class Piece:
    """One file to fetch. A package `holds` files, {name in it: (size, sha256)}, and only these stay."""
    url: str
    path: Path
    size: int
    sha256: str
    holds: dict = field(default_factory=dict)

    @property
    def kept(self):
        """(path, size, sha256) of every file that stays."""
        return [(self.path.parent / name.rpartition("/")[2], *facts) for name, facts in self.holds.items()] or [(self.path, self.size, self.sha256)]

    @property
    def part(self):
        return self.path.with_name(self.path.name + ".part")


class Kit:
    def __init__(self, folder, model=MODEL, system=None):
        self.folder, self.model = Path(folder), model
        self.package = LIBRARIES.get(system or (sys.platform, platform.machine().lower()))

    @property
    def fits(self):
        """Whether there is a library for this kind of computer."""
        return self.package is not None

    @property
    def library(self):
        return self.folder / VERSION / next(iter(self.package[3])).rpartition("/")[2]

    @property
    def place(self):
        """The folder of the model."""
        return self.folder / self.model

    def pieces(self):
        return [self.shared(), *(Piece(MODELS + name, self.place / name.rpartition("/")[2], *facts) for name, facts in FILES[self.model].items())]

    def shared(self):
        """The library, which hears and speaks."""
        address, *facts = self.package
        return Piece(WHEELS + address, self.folder / VERSION / "package.whl", *facts)

    def files(self):
        """(path, size, sha256) of everything that stays."""
        return [file for piece in self.pieces() for file in piece.kept]

    @staticmethod
    def good(piece, thorough=False):
        return whole(piece.kept, thorough)

    def missing(self, thorough=False):
        """What has to be fetched. A file was whole when it got its name, so normally only the size is looked at, which takes no time."""
        return [piece for piece in self.pieces() if not self.good(piece, thorough)]

    def fetch(self, stop, progress):
        """Gets everything that is missing or damaged. progress(bytes) hears how much is there. Raises OSError when it cannot be completed, with the
        reason as its text, or “damaged”, “unreachable” or “full”."""
        news, ended, before = queue.Queue(), threading.Event(), [0]

        def work():
            try:
                with ONE, alone(self.folder, ended):
                    for piece in self.missing(thorough=True):
                        if not ended.is_set():
                            get(piece, ended, lambda have: news.put(before[0] + have))
                            before[0] += piece.size
                news.put(None)
            except Exception as error:              # whatever it is: nobody is to wait for this thread for ever
                news.put(error)

        # On a thread of its own, because a connection can hang for longer than the owner wants to wait after Esc.
        threading.Thread(target=work, daemon=True).start()
        try:
            while True:
                try:
                    one = news.get(timeout=0.1)
                except queue.Empty:
                    one = 0
                if stop.is_set():
                    raise Stopped()
                if one is None:
                    return
                if isinstance(one, (URLError, TimeoutError, ConnectionError)) and not isinstance(one, HTTPError):
                    raise OSError("unreachable")
                if isinstance(one, Exception):
                    raise OSError("full" if getattr(one, "errno", 0) == FULL else str(one) or type(one).__name__)
                if one:
                    progress(one)
        finally:
            ended.set()


@contextmanager
def alone(folder, ended):
    """Two programs would write into the same files, so the second one waits, and then finds them there. The system frees the lock when a program
    ends."""
    if sys.platform == "win32":
        from msvcrt import LK_NBLCK, locking
        hold = lambda file: locking(file.fileno(), LK_NBLCK, 1)
    else:
        from fcntl import LOCK_EX, LOCK_NB, flock
        hold = lambda file: flock(file, LOCK_EX | LOCK_NB)
    folder.mkdir(parents=True, exist_ok=True)
    note = folder / "fetching"
    with open(note, "ab") as file:
        while not ended.is_set():
            try:
                hold(file)
                break
            except OSError:
                ended.wait(0.2)
        yield
    with suppress(OSError):         # the other one has it open now
        note.unlink()


def get(piece, ended, progress):
    """One file, whole and checked. Goes on where an earlier try ended."""
    piece.path.parent.mkdir(parents=True, exist_ok=True)
    for tries in range(TRIES):
        have = piece.part.stat().st_size if piece.part.exists() else 0
        if have < piece.size:
            try:
                have = load(piece, have, ended, progress)
            except (OSError, http.client.HTTPException) as error:
                # A refused connection is tried again; a full disk is not going to get better.
                if tries == TRIES - 1 or isinstance(error, PermissionError) or getattr(error, "errno", 0) == FULL:
                    raise
                ended.wait(tries)
                continue
        if ended.is_set():
            return
        if have == piece.size and digest(piece.part) == piece.sha256:
            break
        if have >= piece.size:
            piece.part.unlink()
    else:
        raise OSError("damaged")
    if piece.holds:
        with zipfile.ZipFile(piece.part) as package:
            for name, (path, _, _) in zip(piece.holds, piece.kept):
                new = path.with_name(path.name + ".new")
                new.write_bytes(package.read(name))
                os.replace(new, path)
        piece.part.unlink()
    else:
        os.replace(piece.part, piece.path)


def load(piece, have, ended, progress):
    """Adds to the part that is there. Returns how much there is then."""
    headers = {"User-Agent": AGENT, "Accept-Encoding": "identity"}
    with urlopen(Request(piece.url, headers={**headers, "Range": f"bytes={have}-"} if have else headers), timeout=20) as answer:
        have = have if answer.status == 206 else 0          # a server that knows no parts sends everything again
        with open(piece.part, "ab" if have else "wb") as file:
            while (data := answer.read1(1 << 16)) and not ended.is_set():
                file.write(data)
                have += len(data)
                if have > piece.size:
                    break
                progress(have)
    return have


def whole(files, thorough=False):
    """Whether all of these are there, (path, size, sha256). Only when it has to be `thorough` they are read."""
    return all(path.is_file() and path.stat().st_size == size and (not thorough or digest(path) == sha256) for path, size, sha256 in files)


def digest(path):
    with open(path, "rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()
