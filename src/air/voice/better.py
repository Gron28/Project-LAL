"""Better voices than those of the system, for whoever wants them: Supertonic 3 for Spanish, and Kokoro with the voice Breeze for English. This
pair was picked by ear. Both run on the processor.

They are never fetched by themselves: “air voice better” asks first, and “air voice usual” takes them away again. The library that recognises speech
also speaks, so only the models are new.
Supertonic 3: its licence, OpenRAIL-M, allows use and passing on, and forbids certain uses, such as imitating a person without consent. The package
holds only the licence of the code around the model (MIT), which is kept beside it; that of the model stands at
huggingface.co/supertone-oss-archive/supertonic-3. Its makers ended their work on it in July 2026; what is fetched is a copy that others keep.
Kokoro 82M, version 1.0: Apache-2.0, with its list of English words.
"""
from __future__ import annotations

from pathlib import Path
import shutil
import sys
import tarfile

from ..basics import Trouble
from .echo import VOICE
from .kit import Kit, Piece, digest, whole
from .says import Say
from .speaker import TEN
from .speaker import VOICE as FIRST

FROM = "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/"
PACKAGE = "voice.tar.bz2"           # what a package is called until it is unpacked
TEN_VOICES, BREEZE = "supertonic-3", "kokoro-1.0"       # the folders of the two models
# The package with its size and SHA-256, and the files of it that are needed with theirs. Or a folder on the internet that ends with “/”, out of which
# the files are fetched one by one: one state of a repository, which never changes, while a package can be replaced by another one of the same name.
MODELS = {
    TEN_VOICES: ("sherpa-onnx-supertonic-3-tts-int8-2026-05-11.tar.bz2", 128774318,
                 "82fa96f91c4ef8abaae3a14a3f4153facf88bed821d1f7331cec2700f432c427", {
        "duration_predictor.int8.onnx": (3700147, "c3eb91414d5ff8a7a239b7fe9e34e7e2bf8a8140d8375ffb14718b1c639325db"),
        "text_encoder.int8.onnx": (36416150, "c7befd5ea8c3119769e8a6c1486c4edc6a3bc8365c67621c881bbb774b9902ff"),
        "vector_estimator.int8.onnx": (78400833, "20cd86fa5c6effedfda0e7cffe5b0569ca401c440a0c3a1d72bf39286c0db3fd"),
        "vocoder.int8.onnx": (25991073, "e923d60f53f95eb1ce235f1dc33ec56d9c057823c96fa6f8acf98f32b0da6152"),
        "tts.json": (8253, "42078d3aef1cd43ab43021f3c54f47d2d75ceb4e75f627f118890128b06a0d09"),
        "unicode_indexer.bin": (262144, "8402ca48e5189a8950138580b0fff64db6f072f24ac07cd54ba8b2fbb9883b30"),
        "voice.bin": (517168, "67d5209b0ee8ce6c74105ffbe12fe6a7628aea3b4ba2fcb308a4a67938a93ce8"),
        "LICENSE": (1070, "0dfe0d0ba84416fe3879d9a34f4909d8d0137c78d1e95834177b0414ac096fa2")}),
    BREEZE: ("https://huggingface.co/csukuangfj/kokoro-multi-lang-v1_0/resolve/8da34122463e59320677a45b8b86ff182ba07c82/", 0, "", {
        "model.onnx": (325560556, "b40f62b166ac8164b0627ef48a0b358eda0985e272fb03ef5252e7206305da11"),
        "voices.bin": (28200960, "1c5a5b983d3d50d8586d437a51f3faa2da7919ce76a013c081e65671a3447c29"),
        "tokens.txt": (687, "6ebb6bb288f20f3ae8d004d3c2ca27697da27c037d75e81a60e2a6a663f95425"),
        "lexicon-us-en.txt": (5956885, "7daaab53a181be9885b853a8582bf1838186317e5dadacbcef9c426d6fa0da14"),
        "LICENSE": (11358, "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30")})}
SPEAKER = Path(__file__).with_name("speaker.py")
# Who speaks until the owner chooses another one, by language; the second when the first is not there.
USUAL = {"en": ("better breeze", f"better {FIRST}"), "es": (f"better {FIRST}",)}


class Voices(Kit):
    def __init__(self, folder, system=None):
        super().__init__(folder, TEN_VOICES, system)
        self.unpacks = lambda: None             # hears when a package is unpacked, which takes up to half a minute

    def pieces(self):
        """The library, and for each model one package or its files."""
        return [self.shared(), *(piece for model in MODELS for piece in self._of(model))]

    def _of(self, model):
        address, size, sha256, files = MODELS[model]
        if address.endswith("/"):
            return [Piece(address + name, self.folder / model / name, *facts) for name, facts in files.items()]
        return [Piece(FROM + address, self.folder / model / PACKAGE, size, sha256)]

    def files(self, model=""):
        """(path, size, sha256) of what stays: of one model, or of all of it."""
        return [(self.folder / one / name, *facts) for one in ([model] if model else MODELS) for name, facts in MODELS[one][3].items()] \
            + ([] if model else self.shared().kept)

    def has(self, model, thorough=False):
        """Whether its files are there. Each counts when it has its whole size; it gets its name when it is whole."""
        return whole(self.files(model), thorough)

    def missing(self, thorough=False):
        """What has to be fetched: a package when one of its files is missing, or just the missing files."""
        lacks = lambda piece, model: not (self.has(model, thorough) if piece.path.name == PACKAGE else self.good(piece, thorough))
        library = self.shared()
        return [library] * (not self.good(library, thorough)) + [piece for model in MODELS for piece in self._of(model) if lacks(piece, model)]

    @property
    def there(self):
        return self.fits and not self.missing()

    @property
    def some(self):
        """The models that can speak now."""
        return [model for model in MODELS if self.has(model)] if self.fits and self.good(self.shared()) else []

    def fetch(self, stop, progress):
        """What is missing. A package that is there already, whole, is not fetched again."""
        self._unpack()
        if self.missing(thorough=True):
            super().fetch(stop, progress)
            self._unpack()

    def _unpack(self):
        for piece, model in ((piece, model) for model in MODELS for piece in self._of(model)):
            if piece.path.name == PACKAGE and piece.path.is_file() and digest(piece.path) == piece.sha256:
                self.unpacks()
                unpack(piece.path, self.folder / model, MODELS[model][3])

    def remove(self):
        """Only the models; hearing needs the library."""
        for model in MODELS:
            shutil.rmtree(self.folder / model, ignore_errors=True)

    def command(self, lang, model=TEN_VOICES):
        return [sys.executable, "-I", str(SPEAKER), str(self.library), str(self.folder / model), lang, VOICE]


def natural(lang, say, models=tuple(MODELS)):
    """The voices of these models for a language, as the menu shows them. Of the ten their makers only tell that the first half are women and the
    others men."""
    ten = [{"id": f"better {number}", "name": say("natural woman" if number < TEN // 2 else "natural man", number=number % (TEN // 2) + 1)}
           for number in range(TEN)]
    return [{"id": "better breeze", "name": "Breeze"}] * (lang == "en" and BREEZE in models) + ten * (TEN_VOICES in models)


def usual(lang, ids):
    """The one among these that speaks until its owner chooses another, or ""."""
    return next((one for one in USUAL[lang] if one in ids), "")


def unpack(archive, place, files):
    """Takes out the files that are needed. The names in the package decide nothing about where they go."""
    with tarfile.open(archive, "r:bz2") as package:
        for member in package:
            name = member.name.rpartition("/")[2]
            if member.isfile() and name in files:
                with open(place / f"{name}.new", "wb") as file:
                    shutil.copyfileobj(package.extractfile(member), file)
                (place / f"{name}.new").replace(place / name)
    if lacks := [name for name in files if not (place / name).is_file()]:
        raise OSError(f"{lacks[0]} is not in the package")
    archive.unlink()


def fetch(owner, folder, lang, stop):
    """After asking. False when the owner does not want it."""
    voices, say = Voices(folder), Say(lang)
    if not voices.fits:
        raise Trouble(say("other computer"))
    if missing := voices.missing(thorough=True):
        size = max(1, round(sum(piece.size for piece in missing) / 1e6))
        if not owner.allows(say("ask voice", size=size)):
            return False
        try:
            voices.fetch(stop, lambda have: owner.tell("status", say("getting voice", done=round(have / 1e6), size=size)))
        except (OSError, tarfile.TarError) as error:
            reason = say(str(error)) if str(error) in ("damaged", "unreachable", "full") else error
            raise Trouble(say("not got voice", reason=reason), say("go on").replace("air voice", "air voice better")) from error
    owner.tell("note", say("got voice"))
    return True
