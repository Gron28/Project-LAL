"""Hearing and speaking, without a microphone, a loudspeaker, a model or the network: all of them are pretend ones here."""
from __future__ import annotations

from array import array
import base64
from contextlib import closing
import ctypes
import functools
import hashlib
import io
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
from pathlib import Path
import queue
import random
import string
import sys
import tarfile
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock
import zipfile

SOURCE = Path(__file__).resolve().parents[2] / "src"
sys.path.insert(0, str(SOURCE))

from air.basics import Stopped, Trouble                         # noqa: E402
from air.owner import Silent                                    # noqa: E402
from air.voice import better, ears, echo, english, follow, kit, listener, microphone, mouth, own, says, speaker, words     # noqa: E402
from air.voice.near import nearer                               # noqa: E402
from air.voice.turns import RATE, Turn                          # noqa: E402

SAY = says.Say("en")


# Sounds ------------------------------------------------------------------------------------------------------------------------------------

def sound(seconds, wave):
    """wave(second) from -1 to 1, as 16-bit samples."""
    return array("h", (int(32000 * max(-1.0, min(1.0, wave(i / RATE)))) for i in range(int(RATE * seconds)))).tobytes()


@functools.cache
def talk(seconds, loud=0.3):
    """Somebody who speaks: four syllables a second. One second fits seamlessly to the next."""
    return (sound(1, voice(loud)) * math.ceil(seconds))[:int(RATE * seconds) * 2]


def silence(seconds):
    return bytes(int(RATE * seconds) * 2)


def noise(loud, seed=1):
    chance = random.Random(seed)
    return lambda _: chance.gauss(0, loud)


def voice(loud=0.3):
    """Four syllables a second with the overtones of a voice."""
    syllable = lambda t: min(1.0, max(0.0, 2 * math.sin(2 * math.pi * 4 * t)))
    return lambda t: loud * syllable(t) * sum(math.sin(2 * math.pi * 140 * n * t) / n for n in (1, 2, 3, 5)) / 2


def together(*recordings):
    """Several sounds at the same time, as long as the shortest of them."""
    return array("h", (max(-32768, min(32767, sum(samples))) for samples in zip(*(array("h", one) for one in recordings)))).tobytes()


def hum(t):
    return 0.3 * math.sin(2 * math.pi * 50 * t) + 0.05 * math.sin(2 * math.pi * 100 * t)


def heard(pcm, block=1600):
    turn, given = Turn(), b""
    for at in range(0, len(pcm), block):
        given += turn.take(pcm[at:at + block])
    return turn, given


class Speech(unittest.TestCase):
    def test_what_is_no_speech(self):
        click = silence(1) + sound(0.004, lambda t: 0.9) + silence(1)
        typing = b"".join(sound(0.012, noise(0.3, seed)) + silence(0.14) for seed in range(14))
        room = noise(0.001)
        for name, pcm in {"silence": silence(3), "noise": sound(3, noise(0.02)), "hum": sound(3, hum), "click": click, "typing": typing,
                          "a fan that begins": sound(1.5, room) + sound(3, noise(0.02)), "a hum that begins": silence(1) + sound(3, hum),
                          "a knock": silence(1) + sound(0.1, lambda t: 0.6 * math.exp(-40 * t) * math.sin(2 * math.pi * 300 * t)) + silence(1),
                          "a beep": silence(1) + sound(1, lambda t: 0.3 * math.sin(2 * math.pi * 1000 * t)) + silence(1)}.items():
            with self.subTest(name):
                self.assertFalse(heard(pcm)[0].spoke)

    def test_speech_is_found_loud_and_quiet_and_beside_a_fan(self):
        for loud in (0.5, 0.05, 0.01):
            with self.subTest(loud=loud):
                self.assertTrue(heard(sound(1, noise(0.0005)) + sound(1, voice(loud)))[0].spoke)
        fan = noise(0.01)
        self.assertTrue(heard(sound(1.5, fan) + sound(1, lambda t: voice(0.3)(t) + fan(t)))[0].spoke)

    def test_a_little_is_kept_from_before_the_start_and_after_the_end(self):
        turn, given = heard(silence(2) + talk(1) + silence(3))
        begins = next(i for i, sample in enumerate(array("h", given)) if abs(sample) > 100) / RATE
        self.assertTrue(0.2 <= begins <= 0.32, begins)
        self.assertTrue(1.6 <= len(given) / 2 / RATE <= 2.0, len(given) / 2 / RATE)
        self.assertFalse(turn.speaking)
        self.assertGreater(turn.pause, 2.8)

    def test_speech_from_the_first_moment_is_kept_whole(self):
        pcm = talk(1)
        self.assertTrue(heard(pcm)[1].startswith(pcm[:RATE]))

    def test_blocks_of_any_size_give_the_same(self):
        pcm = sound(0.5, noise(0.001)) + talk(1) + silence(1)
        self.assertEqual(heard(pcm, 1600)[1], heard(pcm, 777)[1])

    def test_a_first_word_with_a_gap_in_it_does_not_end_the_listening(self):
        steady = lambda loud: lambda t: loud * math.sin(2 * math.pi * 400 * t)
        turn = heard(silence(3) + sound(0.1, steady(0.1)) + silence(0.3) + sound(0.05, steady(0.4)))[0]
        self.assertTrue(turn.spoke)
        self.assertLess(turn.pause, 0.1)

    def test_the_meter(self):
        self.assertEqual(heard(silence(1))[0].level, 0)
        self.assertGreater(heard(sound(0.55, voice(0.9)))[0].level, 0.5)

    def test_the_noise_of_a_room_is_no_level(self):
        """Or the window would be drawn again ten times a second for as long as a fan runs."""
        turn, pcm, seen = Turn(), sound(4, noise(0.003)), []
        for at in range(0, len(pcm), RATE // 10):
            turn.take(pcm[at:at + RATE // 10])
            seen.append(turn.level)
        self.assertLess(sum(map(bool, seen[20:])), 3)
        self.assertGreater(heard(sound(1, noise(0.003)) + sound(0.55, voice(0.1)))[0].level, 0.2)      # and somebody who speaks softly is one


# Getting the recogniser --------------------------------------------------------------------------------------------------------------------

def package():
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w") as whole:
        whole.writestr("voice/library.bin", b"library" * 1000)
        whole.writestr("voice/other.bin", b"other" * 1000)
        whole.writestr("voice/setup.py", "raise SystemExit('never run this')")
    return file.getvalue()


CONTENT = {"/package.whl": package(), "/small/v1/words.bin": bytes(range(256)) * 2000, "/small/v1/plan.json": b"{}"}


class Shop(BaseHTTPRequestHandler):
    """Serves CONTENT. `faults` holds what goes wrong with the next answers: cut, whole (knows no parts), wrong, slow."""
    asked, faults, go_on = [], [], threading.Event()

    def do_GET(self):
        data, at = CONTENT[self.path], int((self.headers["Range"] or "bytes=0-")[6:-1])
        Shop.asked.append((self.path, at))
        fault = Shop.faults.pop(0) if Shop.faults else ""
        if fault == "whole":
            at = 0
        if fault == "wrong":
            data = bytes(len(data))
        self.send_response(206 if at else 200)
        self.send_header("Content-Length", str(len(data) - at))
        self.end_headers()
        if fault == "slow":
            self.wfile.write(data[at:at + 10])
            self.wfile.flush()
            Shop.go_on.wait(10)
            at += 10
        self.wfile.write(data[at:len(data) // 2] if fault == "cut" else data[at:])

    def log_message(self, *_):
        pass


class Getting(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Shop)
        cls.server.daemon_threads = True
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        Shop.asked, Shop.faults = [], []
        Shop.go_on.clear()
        room = tempfile.TemporaryDirectory()
        self.addCleanup(room.cleanup)
        self.folder = Path(room.name) / "voice"
        facts = lambda path: (len(CONTENT[path]), hashlib.sha256(CONTENT[path]).hexdigest())
        here = f"http://127.0.0.1:{self.server.server_port}/"
        inside = {f"voice/{name}.bin": (len(name) * 1000, hashlib.sha256(name.encode() * 1000).hexdigest()) for name in ("library", "other")}
        library = ("package.whl", *facts("/package.whl"), inside)
        files = {"small/v1/" + name: facts("/small/v1/" + name) for name in ("words.bin", "plan.json")}
        for name, value in {"WHEELS": here, "MODELS": here, "FILES": {kit.MODEL: files}}.items():
            patch = mock.patch.object(kit, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.stop = threading.Event()
        self.ears = ears.Ears(self.folder, stop=self.stop)
        self.ears.kit.package = library
        self.owner = Silent(["yes"] * 3)

    def assertWhole(self):
        self.assertEqual(self.ears.kit.missing(), [])
        self.assertEqual((self.ears.kit.place / "words.bin").read_bytes(), CONTENT["/small/v1/words.bin"])
        self.assertEqual(self.ears.kit.library.read_bytes(), b"library" * 1000)
        there = sorted(path.name for path in self.folder.rglob("*") if path.is_file())
        self.assertEqual(there, ["library.bin", "other.bin", "plan.json", "words.bin"])

    def test_nothing_is_fetched_without_a_yes(self):
        self.assertIn("air voice", self.ears.ready())
        self.assertFalse(self.ears.fetch(Silent()))
        self.assertEqual((Shop.asked, self.folder.exists()), ([], False))

    def test_everything_arrives_and_a_second_time_asks_nothing(self):
        self.assertTrue(self.ears.fetch(self.owner))
        self.assertWhole()
        Shop.asked = []
        self.assertTrue(self.ears.fetch(Silent()))
        self.assertEqual(Shop.asked, [])

    def test_goes_on_where_it_was_cut(self):
        Shop.faults = ["", "cut"]
        self.assertTrue(self.ears.fetch(self.owner))
        self.assertWhole()
        self.assertIn(("/small/v1/words.bin", 256000), Shop.asked)

    def test_begins_again_when_the_server_knows_no_parts(self):
        Shop.faults = ["", "cut", "whole"]
        self.assertTrue(self.ears.fetch(self.owner))
        self.assertWhole()
        self.assertEqual([at for path, at in Shop.asked if path.endswith("words.bin")], [0, 256000])

    def test_a_damaged_file_is_fetched_again(self):
        Shop.faults = ["wrong", "", "wrong"]
        self.assertTrue(self.ears.fetch(self.owner))
        self.assertWhole()

    def test_a_file_that_stays_wrong_is_never_used(self):
        Shop.faults = ["", *["wrong"] * 9]
        with self.assertRaises(Trouble) as caught:
            self.ears.fetch(self.owner)
        self.assertIn("damaged", str(caught.exception))
        self.assertFalse((self.ears.kit.place / "words.bin").exists())
        self.assertTrue(self.ears.kit.library.exists(), "what is right stays")

    def test_without_a_connection_it_says_so_and_how_to_go_on(self):
        with mock.patch.object(kit, "TRIES", 1), mock.patch.object(kit, "urlopen", side_effect=kit.URLError("getaddrinfo failed")):
            with self.assertRaises(Trouble) as caught:
                self.ears.fetch(self.owner)
        self.assertIn("is there a connection to the internet?", str(caught.exception))
        self.assertIn("air voice", caught.exception.fix)

    def test_a_file_that_was_changed_later_is_fetched_again(self):
        self.ears.fetch(self.owner)
        (self.ears.kit.place / "words.bin").write_bytes(b"short")
        self.assertIn("missing", self.ears.missing())
        self.ears.fetch(self.owner)
        self.assertWhole()

    def test_asked_again_it_finds_and_replaces_what_was_damaged(self):
        self.ears.fetch(self.owner)
        for path in (self.ears.kit.place / "words.bin", self.ears.kit.library):
            path.write_bytes(bytes(path.stat().st_size))
            self.assertTrue(self.ears.fetch(self.owner))
            self.assertWhole()

    def test_two_programs_at_the_same_time(self):
        """The second one waits, and then finds everything there."""
        other = ears.Ears(self.folder, stop=self.stop)
        other.kit.package, Shop.faults, done = self.ears.kit.package, ["slow"], []
        first = threading.Thread(target=lambda: done.append(self.ears.fetch(self.owner)))
        first.start()
        while not Shop.asked:
            time.sleep(0.01)
        with mock.patch.object(kit, "ONE", threading.Lock()):           # each program has its own
            second = threading.Thread(target=lambda: done.append(other.fetch(self.owner)))
            second.start()
            time.sleep(0.3)
            asked = len(Shop.asked)
            Shop.go_on.set()
            first.join(5)
            second.join(5)
        self.assertEqual(asked, 1, "the second one waits")
        self.assertEqual((done, sorted(Shop.asked)), ([True, True], sorted(set(Shop.asked))), "each file once")
        self.assertWhole()

    def test_a_full_disk_and_an_antivirus_are_said(self):
        full = OSError(28, "No space left on device")
        with mock.patch.object(kit, "load", side_effect=full), self.assertRaisesRegex(Trouble, "the disk is full"):
            self.ears.fetch(self.owner)
        with mock.patch.object(self.ears.kit, "fetch"), self.assertRaisesRegex(Trouble, "Probably an antivirus") as caught:
            self.ears.fetch(self.owner)
        self.assertIn("Protection history", caught.exception.fix)

    def test_stop_ends_it_also_while_the_server_is_silent(self):
        Shop.faults = ["slow"]
        threading.Timer(0.3, self.stop.set).start()
        started = time.monotonic()
        with self.assertRaises(Stopped):
            self.ears.fetch(self.owner)
        self.assertLess(time.monotonic() - started, 1)
        self.stop.clear()
        threading.Timer(0.2, Shop.go_on.set).start()
        self.assertTrue(self.ears.fetch(self.owner), "and it can be fetched again at once")
        self.assertWhole()

    def test_a_missing_part_of_windows_is_said(self):
        self.ears.fetch(self.owner)
        with mock.patch.object(sys, "platform", "win32"), mock.patch.dict("os.environ", SystemRoot=str(self.folder)):
            self.assertIn("winget install Microsoft.VCRedist", self.ears.missing())

    def test_another_kind_of_computer(self):
        self.ears.kit.package = kit.LIBRARIES.get(("darwin", "arm64"))
        self.assertIn("another kind", self.ears.ready())
        with self.assertRaises(Trouble):
            self.ears.fetch(self.owner)


class Pieces(unittest.TestCase):
    def test_a_small_file_is_not_called_nothing(self):
        self.assertEqual([ears.size_of([SimpleNamespace(size=size)] * 2) for size in (100, 40_000_000)], [1, 80])

    def test_the_real_list_is_complete(self):
        for system in kit.LIBRARIES:
            for model in kit.FILES:
                pieces = kit.Kit("x", model, system).pieces()
                self.assertEqual(len(pieces), 6)
                self.assertTrue(all(len(piece.sha256) == 64 and piece.size > 0 and piece.url.startswith("https://") for piece in pieces))


# Listening ---------------------------------------------------------------------------------------------------------------------------------

class Recogniser:
    """In the place of the process that runs listener.py: a thread that answers as it was planned."""

    def __init__(self, command, **_):
        self.plan, self.code, self.did = json.loads(command[-1]), None, []
        self.inbox, self.outbox = queue.Queue(), queue.Queue()
        self.stdin, self.stdout = SimpleNamespace(write=self.write, flush=lambda: None, close=lambda: None), self
        threading.Thread(target=self.work, daemon=True).start()

    def write(self, line):
        if self.code is not None:
            raise BrokenPipeError()
        self.inbox.put(json.loads(line))

    def __iter__(self):
        return iter(self.outbox.get, None)

    def close(self):
        """Of its standard output."""

    def poll(self):
        return self.code

    def wait(self, _=None):
        return self.code

    def kill(self, code=1):
        if self.code is None:
            self.code = code
            self.inbox.put({"do": "end"})
            self.outbox.put(None)

    def tell(self, **event):
        self.outbox.put(json.dumps(event).encode())

    def work(self):
        plan, line = self.plan, 1
        self.outbox.put(b"a message of the library itself")
        while (wish := self.inbox.get())["do"] != "end":
            self.did.append(wish["do"])
            if wish["do"] == "sound" and plan.get("part"):
                self.tell(event="part", line=line, text=plan["part"], voice=plan.get("voice", 1.0))
            if wish["do"] == "line":
                if plan.get("crash"):
                    return self.kill(3)
                if plan.get("problem"):
                    self.tell(event="problem", text=plan["problem"])
                    return self.kill(0)
                time.sleep(plan.get("wait", 0))
                texts = plan["texts"]
                self.tell(event="line", line=line, text=texts[min(line, len(texts)) - 1], voice=plan.get("voice", 1.0), seconds=0.1)
            line += wish["do"] in ("line", "drop")


class Pretend:
    """A microphone that has these sounds, and then silence."""

    def __init__(self, pcm, trouble=""):
        self.pcm, self.trouble, self.read, self.open = pcm, trouble, 0, False

    def problem(self):
        return self.trouble

    def blocks(self):
        self.open = True
        try:
            while True:
                block = self.pcm[self.read * 1600:(self.read + 1) * 1600]
                self.read += 1
                yield block or bytes(1600)
                yield b""
        finally:
            self.open = False

    @property
    def seconds(self):
        return self.read * 0.05


class Listening(unittest.TestCase):
    def setUp(self):
        self.patch = mock.patch.object(ears.subprocess, "Popen", Recogniser)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.stop = threading.Event()

    def ears(self, *texts, lang="en", **plan):
        made = ears.Ears(".", lang, self.stop)
        made.kit = SimpleNamespace(fits=True, missing=lambda: [], library="library", place=json.dumps({"texts": texts, **plan}))
        made.missing = lambda: ""
        self.addCleanup(made.close)
        return made

    def test_words(self):
        self.assertEqual(self.ears("Open the calculator.").hear([silence(1), talk(1), silence(1)]), "Open the calculator")

    def test_several_sentences_keep_their_marks(self):
        self.assertEqual(self.ears("Open it. Then stop.").hear([talk(1)]), "Open it. Then stop.")

    def test_the_recogniser_is_not_even_asked_about_silence_hum_and_clicks(self):
        made = self.ears("Thank you for watching.")
        for pcm in (silence(3), sound(3, hum), sound(3, noise(0.02)), silence(1) + sound(0.004, lambda t: 0.9) + silence(1), b""):
            self.assertEqual(made.hear([pcm]), "")
        self.assertEqual(made.hear([]), "")

    def test_what_was_guessed_during_a_noise_is_forgotten(self):
        parts = []
        made = self.ears("Hello.", part="Thank you")
        self.assertEqual(made.hear([sound(2, noise(0.02)), silence(1), talk(1)], parts.append), "Hello")
        self.assertEqual(made.hear([sound(2, noise(0.02))], parts.append), "")

    def test_words_without_a_voice_are_not_believed(self):
        parts = []
        self.assertEqual(self.ears("Thank you.", part="Thank you", voice=0.02).hear([talk(1)], parts.append), "")
        self.assertEqual(parts, [])

    def test_more_words_than_anybody_can_say_are_not_believed(self):
        self.assertEqual(self.ears("word " * 100).hear([talk(1)]), "")

    def test_the_text_so_far(self):
        parts = []
        self.ears("Open the window.", part="Open the").hear([talk(1), silence(1)], parts.append)
        self.assertEqual(parts, ["Open the", "Open the window."])

    def test_a_long_story_is_cut_at_a_pause(self):
        story = (talk(4) + silence(0.4)) * 6
        self.assertEqual(self.ears("One.", "Two.", "Three.").hear([story]), "One. Two.")

    def test_names_on_the_screen_help(self):
        self.assertEqual(self.ears("Open fire fox.").hear([talk(1)], hints=["Firefox", "Files"]), "Open Firefox")

    def test_a_crash_is_reported_and_the_next_time_works(self):
        made = self.ears("Hello.", crash=True)
        with self.assertRaises(Trouble) as caught:
            made.hear([talk(1)])
        self.assertIn("ended unexpectedly", str(caught.exception))
        made.kit.place = json.dumps({"texts": ["Hello."]})
        self.assertEqual(made.hear([talk(1)]), "Hello")

    def test_what_the_recogniser_complains_about_is_said(self):
        with self.assertRaises(Trouble) as caught:
            self.ears("", problem="no memory").hear([talk(1)])
        self.assertIn("no memory", str(caught.exception))

    def test_a_recogniser_that_windows_blocks(self):
        for why in ("OSError: [WinError 4551] An Application Control policy has blocked this file", "OSError: [WinError 225] a virus"):
            with self.subTest(why), self.assertRaisesRegex(Trouble, "Windows blocks the speech recogniser") as caught:
                self.ears("", problem=why).hear([talk(1)])
            self.assertIn("Protection history", caught.exception.fix)

    def test_the_real_program_says_why_it_cannot_begin(self):
        self.patch.stop()
        made = self.ears()
        made.kit.library, made.kit.place = "no library", "no model"
        with self.assertRaises(Trouble) as caught:
            made.hear([talk(1)])
        self.patch.start()
        self.assertRegex(str(caught.exception), r"ended unexpectedly \(\w+Error: .*no library")

    def test_stop_ends_it_and_a_late_answer_is_forgotten(self):
        made, moments = self.ears("Late.", "Right.", wait=0.5), []

        def story():
            yield talk(1)
            threading.Timer(0.2, lambda: (moments.append(time.monotonic()), self.stop.set())).start()

        with self.assertRaises(Stopped):
            made.hear(story())
        self.assertLess(time.monotonic() - moments[0], 0.2)
        made.microphone = Pretend(talk(1))
        with self.assertRaises(Stopped):
            made.listen()
        self.assertEqual(made.microphone.read, 0, "after a stop the microphone is not even opened")
        self.stop.clear()
        self.assertEqual(made.hear([talk(1)]), "Right")

    def listen(self, pcm, *texts, **how):
        made = self.ears(*texts)
        made.microphone = Pretend(pcm)
        text = made.listen(**how)
        self.assertFalse(made.microphone.open, "the microphone is closed at the end")
        self.assertEqual(made.levels, 0)
        return text, made.microphone.seconds

    def test_listening_ends_when_it_is_quiet_after_speech(self):
        text, seconds = self.listen(silence(1) + talk(2), "Open the window.")
        self.assertEqual(text, "Open the window")
        self.assertAlmostEqual(seconds, 4.2, delta=0.3)
        self.assertAlmostEqual(self.listen(silence(1) + talk(2), "Yes.", quiet=0.5)[1], 3.5, delta=0.3)

    def test_the_last_words_are_worked_out_during_the_pause(self):
        made = self.ears("Open the window.")
        made.microphone = Pretend(silence(1) + talk(2))
        self.assertEqual(made.listen(), "Open the window")
        self.assertEqual([one for one in made.process.did if one != "sound"][:3], ["wake", "look", "line"])

    def test_somebody_who_types_after_speaking_does_not_keep_it_listening(self):
        typing = (sound(0.03, noise(0.3)) + silence(0.17)) * 40
        text, seconds = self.listen(silence(1) + talk(2) + typing, "Open the window.")
        self.assertEqual(text, "Open the window")
        self.assertAlmostEqual(seconds, 4.2, delta=0.4)

    def test_listening_ends_when_told_or_after_the_most(self):
        turns = iter([False] * 60 + [True] * 9)
        text, seconds = self.listen(sound(0.5, noise(0.001)) + talk(9), "Yes.", done=lambda: next(turns))
        self.assertEqual((text, round(seconds, 1)), ("Yes", 1.6))
        self.assertAlmostEqual(self.listen(talk(9), "Yes.", most=3)[1], 3, delta=0.1)

    def test_nobody_speaks(self):
        text, seconds = self.listen(sound(4, noise(0.001)) * 3, "Thank you for watching.")
        self.assertEqual(text, "")
        self.assertAlmostEqual(seconds, ears.NOBODY, delta=0.2)

    def test_a_switched_off_microphone_is_said(self):
        with self.assertRaises(Trouble) as caught:
            self.listen(b"", "Yes.")
        self.assertIn("No sound comes from the microphone", str(caught.exception))

    def test_a_missing_microphone_is_said_before_anything_starts(self):
        made = self.ears("Yes.", lang="es")
        made.microphone = Pretend(b"", says.Say("es")("no microphone"))
        with self.assertRaises(Trouble) as caught:
            made.listen()
        self.assertIn("No hay ningún micrófono", str(caught.exception))
        self.assertIsNone(made.process)

    def test_the_level_follows_the_sound(self):
        made, seen = self.ears("Yes."), []
        made.microphone = Pretend(silence(1) + sound(1, voice(0.9)))
        made.listen(done=lambda: seen.append(made.levels) or len(seen) > 70)
        self.assertEqual(seen[0], 0)
        self.assertGreater(max(seen), 0.5)


class Clock:
    """The time in a call: it goes on with the sound of the pretend microphone."""

    def __init__(self):
        self.now = 100.0

    def monotonic(self):
        return self.now


class Known(ears.Ears):
    """Ears whose recogniser knows what is said: the words of each line, one after the other. A line can
    also be several texts, one for each look, or a function of the seconds that were heard."""

    def __init__(self, *lines, lang="en"):
        super().__init__(".", lang, threading.Event())
        self.lines, self.sent, self.deadly, self.starts, self.process = list(lines), [], 0, 0, None

    def ready(self):
        return ""

    def _start(self):
        self.events, self.line, self.at, self.text, self.heard = queue.Queue(), 1, 1, None, 0
        self.process, self.starts = SimpleNamespace(kill=lambda: None), self.starts + 1

    def _send(self, **wish):
        self.sent.append(wish["do"])
        if wish["do"] == "sound":
            self.heard += len(base64.b64decode(wish["pcm"])) // 2
        if wish["do"] in ("look", "line"):
            if self.deadly:
                self.deadly -= 1
                raise ears.Ended("The recogniser is gone.")
            if self.text is None:
                self.text = self.lines.pop(0) if self.lines else ""
            text = self.text(self.heard / RATE) if callable(self.text) else self.text
            if isinstance(text, tuple):
                text, self.text = text[0], text[1:] or text
            self.events.put({"event": "part" if wish["do"] == "look" else "line", "line": self.at, "text": text, "voice": 9.0, "heard": self.heard})
        if wish["do"] in ("line", "drop"):
            self.at, self.heard, self.text = self.at + 1, 0, None

    def _event(self, _):
        return self.events.get_nowait()


class Calling(unittest.TestCase):
    """follow(): a call. The pretend microphone gives a whole recording, and the clock goes with it."""

    def setUp(self):
        self.clock, self.log = Clock(), []
        for module in (follow, own):
            patch = mock.patch.object(module, "time", self.clock)
            patch.start()
            self.addCleanup(patch.stop)

    def call(self, made, *recording, events=()):
        """Everything that is told about a recording: (what, text, second). `events` are (second, function)."""
        test, events = self, sorted(events, key=lambda event: event[0])

        class Recording:
            opened, clean = 0, False

            def problem(self):
                return ""

            def blocks(self):
                self.opened += 1
                while test.clock.now - 100 < len(pcm) / 2 / RATE:
                    at = round((test.clock.now - 100) * RATE) * 2
                    test.clock.now += 0.05
                    while events and test.clock.now - 100 >= events[0][0]:
                        events.pop(0)[1]()
                    yield pcm[at:at + 1600]
                made.stop.set()
                yield b""

        pcm, self.log, self.levels = b"".join(recording), [], []
        made.microphone = Recording()

        def tell(what):
            return lambda text="": self.log.append((what, text, round(self.clock.now - 100, 2)))

        made.follow(tell("said"), tell("part"), tell("began"), self.levels.append, lambda: self.log.append(("hints", "", 0)) or ["Firefox"])
        return self.log

    def told(self, *what):
        return [text for one, text, _ in self.log if one in what]

    def when(self, what, text=""):
        return next(at for one, said, at in self.log if one == what and said == text)

    def test_one_sentence_after_the_other(self):
        made = Known("Open the calculator.", "Press seven.", "Stop.")
        self.call(made, silence(1), talk(2), silence(1.5), talk(1), silence(1), talk(1), silence(2))
        self.assertEqual(self.told("said"), ["Open the calculator", "Press seven", "Stop"])
        self.assertEqual([one for one, *_ in self.log if one != "part"], ["hints", "began", "said"] * 3)
        self.assertLess(self.when("began"), 1.4)
        self.assertLess(self.when("part", "Open the calculator"), 3.2, "in the first moment of the silence")
        self.assertTrue(8 <= len(self.levels) / 9.5 <= 11, "ten times a second")
        self.assertEqual((max(self.levels) > 0.5, self.levels[-1]), (True, 0.0))

    def test_a_sentence_comes_as_it_was_written_down_too(self):
        """A name is put right for the older way. A model that hears its owner itself gets what was written."""
        self.call(Known("Um, open the the fire fox."), silence(1), talk(2), silence(2))
        heard = self.told("said")[0]
        self.assertEqual((str(heard), heard.raw), ("Um, open the the Firefox", "Um, open the the fire fox."))

    def test_a_short_sentence_is_over_sooner_and_an_open_one_later(self):
        ends = {}
        for text, seconds in (("Stop.", 1), ("Write a letter and tell him about it.", 6), ("Open the", 1), ("Para", 1), ("No,", 1)):
            self.clock.now = 100.0
            self.call(Known(text), silence(1), talk(seconds), silence(3))
            ends[text] = self.when("said", ears.tidy(text)) - 1 - seconds
        self.assertTrue(0.3 < ends["Stop."] < 0.7, ends)
        self.assertTrue(ends["Stop."] + 0.3 < ends["Write a letter and tell him about it."] < 1.6, ends)
        self.assertTrue(ends["Stop."] + 0.7 < ends["Open the"] < 2.1, ends)
        self.assertTrue(ends["Stop."] + 0.3 < ends["Para"] < 1.2, "a sentence can begin with it")
        self.assertTrue(ends["Stop."] + 0.6 < ends["No,"] < ends["Stop."] + 0.9, "often more follows")

    def test_a_button_ends_a_sentence_that_a_noise_would_not_let_end(self):
        """Water that runs is as loud as somebody who speaks. What was said until the press counts."""
        made, opened = Known("Open the calculator."), []
        made.opened = lambda: opened.append(1)
        self.call(made, silence(1), talk(6), silence(3), events=[(3, made.finish)])
        self.assertEqual(self.told("said")[0], "Open the calculator")
        self.assertLess(self.when("said", "Open the calculator"), 3.5)
        self.assertEqual(len(opened), 1)

    def test_a_button_without_a_sentence_ends_nothing_later(self):
        made = Known("Open the calculator.")
        self.call(made, silence(2), talk(2), silence(3), events=[(1, made.finish)])
        self.assertEqual(self.told("said"), ["Open the calculator"])
        self.assertGreater(self.when("said", "Open the calculator"), 4)

    def test_a_slow_recogniser_holds_up_nothing(self):
        made = Known("One thing.", "Another thing.")
        late, put = [], made._send

        def send(**wish):
            put(**wish)
            while not made.events.empty():
                late.append((self.clock.now + 1.5, made.events.get()))

        def deliver():
            while late and late[0][0] <= self.clock.now:
                made.events.put(late.pop(0)[1])

        made._send = send
        self.call(made, silence(1), talk(1), silence(1.2), talk(1), silence(4), events=[(second / 20, deliver) for second in range(160)])
        self.assertEqual(self.told("said"), ["One thing", "Another thing"])

    def test_the_next_call_does_not_keep_the_last_one_alive(self):
        made = Known("Open the calculator.", "Press seven.")
        first = made.stop
        self.call(made, silence(1), talk(1), silence(2), talk(1), silence(2), events=[
            (3, lambda: (first.set(), setattr(made, "stop", threading.Event())))])
        self.assertEqual((self.told("said"), self.levels[-1]), (["Open the calculator"], 0.0))
        self.assertLess(self.clock.now, 103.2)

    def test_muted_it_hears_nothing(self):
        made = Known("Open the calculator.", "Press seven.")
        made_microphone = lambda: made.microphone.opened
        with mock.patch.object(made.stop, "wait", lambda _: setattr(self.clock, "now", self.clock.now + 0.05) or (
                made.mute(False) if self.clock.now > 104 else None)):
            self.call(made, silence(1), talk(1), silence(2), talk(1), silence(2), events=[(1.8, lambda: made.mute(True))])
        self.assertEqual((self.told("said"), self.told("part")[-1:], made_microphone()), (["Press seven"], ["Press seven"], 2))
        self.assertEqual([text for text in self.told("part")][:2], ["Open the calculator", ""], "what was being said is taken back")
        self.assertIn(0.0, self.levels)

    def test_what_was_said_before_the_mute_does_not_wait_for_its_end(self):
        """The recogniser was slow. A request must not come true minutes later, when the microphone is opened again."""
        made = Known("Open the calculator.")
        late, put = [], made._send

        def send(**wish):
            put(**wish)
            while not made.events.empty():
                late.append(made.events.get())

        def wait(_):
            self.clock.now += 0.05
            while late and self.clock.now > 103.5:
                made.events.put(late.pop(0))
            made.mute(self.clock.now < 130)

        made._send = send
        with mock.patch.object(made.stop, "wait", wait):
            self.call(made, silence(1), talk(1), silence(31), events=[(3.3, lambda: made.mute(True))])
        self.assertEqual(self.told("said"), ["Open the calculator"])
        self.assertLess(self.when("said", "Open the calculator"), 3.8)

    def test_its_own_voice_is_no_request(self):
        made = Known("It will be cloudy in crystal tomorrow", "Done")
        self.call(made, silence(1), talk(3), silence(1.5), talk(1), silence(2), events=[
            (0.9, lambda: made.hears("It will be cloudy in Bristol tomorrow.")), (4.1, lambda: made.hears("")),
            (5.4, lambda: made.hears("Done.")), (6.5, lambda: made.hears(""))])
        self.assertEqual(self.told("said", "part", "began"), [])

    def test_somebody_who_speaks_over_its_voice(self):
        made = Known("It will be cloudy", "Stop.")
        quiet = lambda seconds: talk(seconds, 0.05)
        self.call(made, silence(1), quiet(2), silence(0.4), quiet(1), talk(1, 0.5), silence(2), events=[
            (1, lambda: made.hears("It will be cloudy in Bristol tomorrow.")), (4.8, lambda: made.hears(""))])
        self.assertEqual(self.told("said"), ["Stop"])
        self.assertTrue(4.4 < self.when("began") < 4.8, self.log)

    def test_the_echo_of_each_new_answer_is_no_request(self):
        """The echo cancellation leaves a little of the first words of each answer, and the recogniser hears anything in it."""
        made = Known("I opened paint", "Thank you.", "On foot", "Stop.")
        rest, owner = talk(0.5, 0.1), talk(1, 0.3)
        self.call(made, silence(1), rest, silence(4.5), owner, silence(3), rest, silence(1.5), owner, silence(2), events=[
            (0.9, lambda: made.hears("I opened paint and I am drawing the circle now.")), (5, lambda: made.hears("")),
            (9.9, lambda: made.hears("The letter is ready. It says that the heating is broken.")), (13, lambda: made.hears(""))])
        self.assertEqual(self.told("said"), ["Thank you", "Stop"])
        first, second = (at for what, _, at in self.log if what == "began")
        self.assertTrue(6 < first < 6.5 and 12 < second < 12.8, "each once, and only for the owner")
        self.assertGreater(self.when("said", "Stop"), 13, "not before the end, because of the silence before it")

    def over_it(self, made, says, *recording, ends=0):
        """The call while LAL Air says this from second 1 on, until it is silenced or for as long as the recording lasts."""
        ends = ends or 1 + sum(len(pcm) for pcm in recording) / 2 / RATE
        self.clock.now = 100.0
        self.call(made, silence(1), *recording, silence(2), events=[(0.95, lambda: made.hears(says)), (ends, lambda: made.hears(""))])
        return self.told("said")

    def test_a_word_that_was_not_noticed_does_not_make_it_deaf(self):
        """A short word of the owner is taken for its own voice. That voice does not come back so loud, and the owner is heard the next time."""
        says, echo = "I opened paint and I am drawing the circle now.", lambda seconds: talk(seconds, 0.05)
        said = self.over_it(Known(says, "Make it bigger."), says, echo(3), talk(0.06, 0.25), echo(3), talk(1, 0.25), ends=7.4)
        self.assertEqual(said, ["Make it bigger"])
        self.assertTrue(7.1 < self.when("began") < 7.4, self.log)

    def test_its_own_loudest_moments_are_nobody_else(self):
        says = "I opened paint and I am drawing the circle now."
        self.assertEqual(self.over_it(Known(*[says] * 5), says, talk(3, 0.05), talk(0.3, 0.09), talk(4, 0.05), talk(0.3, 0.09), talk(2, 0.05)), [])
        self.assertEqual(self.told("began"), [])

    def test_without_echo_cancellation_other_words_are_somebody_else(self):
        """Its own words are heard well then. What sounds like none of them counts, as loud as its voice and also when it ends together with it."""
        says = "Drew a house and a tree. That was photosynthesis."
        for lang, says, text, clean, right in (
                ("en", says, "What time is it?", False, ["What time is it?"]), ("en", says, "For the synthesis.", False, []),
                ("en", says, "What time is it?", True, []), ("es", "Moví 27 archivos a 4 carpetas.", "no vive en sí", False, []),
                ("es", "Dibujé una casa y un árbol.", "¿Qué hora es?", False, ["¿Qué hora es?"])):
            with self.subTest(text, clean=clean):
                made = Known(says, text, lang=lang)
                made.clean = clean
                self.assertEqual(self.over_it(made, says, talk(1.5, 0.1), silence(1.4), talk(0.8, 0.1)), right)

    def test_one_word_that_is_louder_than_its_voice(self):
        says = "Shall I open the calculator now?"
        made = Known(says, "Red.")
        made.clean = False
        self.assertEqual(self.over_it(made, says, talk(2, 0.05), talk(0.5, 0.25)), ["Red"])

    def test_the_owner_learns_that_nothing_comes_from_the_microphone(self):
        made, told = Known("Open the calculator."), []
        muted, noise_ = silence, lambda seconds: sound(seconds, noise(0.0005))
        follows = made.follow
        made.follow = lambda *given: follows(*given, lambda why: told.append((why, round(self.clock.now - 100, 1))))
        self.call(made, noise_(1), muted(6), noise_(1), talk(1), noise_(1))
        self.assertEqual([why for why, _ in told], [SAY("mute"), ""])
        self.assertTrue(4.9 < told[0][1] < 5.3 and 6.9 < told[1][1] < 7.2, told)
        self.assertEqual(self.told("said"), ["Open the calculator"])

    def test_a_microphone_that_is_silent_between_the_words_is_not_muted(self):
        made, told = Known("Open the calculator.", "Press seven."), []
        follows = made.follow
        made.follow = lambda *given: follows(*given, told.append)
        self.call(made, talk(1), silence(1.5), talk(1), silence(20))
        self.assertEqual((self.told("said"), told), (["Open the calculator", "Press seven"], []))

    def test_the_recogniser_gets_time_to_load_but_not_for_ever(self):
        for loaded, least, most in ((False, 60, 62), (True, 15, 17)):
            with self.subTest(loaded=loaded):
                made, killed = Known(), []
                made._send, start = lambda **wish: None, made._start

                def begin():
                    start()
                    made.loaded, made.process.kill = loaded, lambda: killed.append(self.clock.now - 100)

                self.clock.now, made._start = 100.0, begin
                self.call(made, silence(1), talk(1), silence(70))
                self.assertTrue(least < killed[0] - 1 < most, killed[:1])

    def test_what_the_cancellation_leaves_after_a_silence_is_not_the_owner(self):
        """Its voice was taken out completely for seconds, as if the owner had headphones on, and then a little of it comes through."""
        says = "Son las cuatro y cuarto. El círculo está en la hoja, y el archivo está en tu carpeta."
        self.assertEqual(self.over_it(Known("el cid", lang="es"), says, silence(2.5), talk(0.6, 0.03), silence(1.5)), [])
        made = Known("Gracias.", "me gusta", "Otro más.", lang="es")
        self.clock.now = 100.0
        self.call(made, silence(1), talk(1, 0.3), silence(4), talk(0.6, 0.06), silence(2), talk(0.8, 0.3), silence(2), events=[
            (2.5, lambda: made.hears(says)), (9.1, lambda: made.hears(""))])
        self.assertEqual(self.told("said"), ["Gracias", "Otro más"])

    def test_a_long_story_is_one_request(self):
        """The recogniser gets a new line at a short pause, but the owner has not finished yet."""
        parts = ["I want a letter to my landlord.", "It says that the heating is broken.", "And that I pay less until it works."]
        self.call(Known(*parts), silence(1), talk(12.5), silence(0.3), talk(12.5), silence(0.3), talk(5), silence(3))
        self.assertEqual(self.told("said"), [" ".join(parts)])

    def test_somebody_who_speaks_right_after_it(self):
        made = Known("Done", "Thank you.")
        self.call(made, silence(1), talk(1), silence(0.3), talk(1), silence(2), events=[
            (0.9, lambda: made.hears("Done.")), (2.05, lambda: made.hears(""))])
        self.assertEqual(self.told("said"), ["Thank you"])

    def test_a_very_short_stop(self):
        """Too short for a word by its loudness alone, but the recogniser understands it before it is over."""
        made = Known("Stop.")
        self.call(made, silence(1), talk(0.1), silence(2), events=[
            (1.3, lambda: made.events.put({"event": "part", "line": made.line, "text": "Stop.", "voice": 9.0, "heard": made.heard}))])
        self.assertEqual(self.told("began", "part", "said"), ["", "Stop", "Stop"])

    def test_a_stop_that_the_last_look_does_not_find_any_more(self):
        self.call(Known(("Stop.", "")), silence(1), talk(0.5), silence(2))
        self.assertEqual(self.told("said"), ["Stop"])
        self.clock.now = 100.0
        self.call(Known(("Thank you.", "")), silence(1), talk(0.5), silence(2))
        self.assertEqual((self.told("said"), self.told("part")), ([], ["Thank you", ""]), "of anything else the last look decides")

    def test_with_headphones_it_can_be_interrupted_at_once(self):
        made = Known("No, open the browser.")
        self.call(made, silence(4), talk(1), silence(2), events=[
            (1, lambda: made.hears("It will be cloudy in Bristol tomorrow.")), (4.5, lambda: made.hears(""))])
        self.assertLess(self.when("began"), 4.4)
        self.assertEqual(self.told("said"), ["No, open the browser."[:-1]])

    def test_somebody_far_away_is_not_meant(self):
        made = Known("And then we went", "Open the calculator.", "Press seven.", "Stop.")
        owner = silence(1) + talk(1, 0.5) + silence(1.5) + talk(1, 0.4) + silence(3) + talk(1, 0.5) + silence(2)
        self.call(made, together(talk(12, 0.03), owner))
        self.assertEqual(self.told("said"), ["Open the calculator", "Press seven", "Stop"])
        self.assertEqual(self.told("part")[:3], ["And then we went", "", "Open the calculator"], "who spoke before the owner is taken back")
        self.assertLess(self.when("said", "Press seven"), 5.7, "somebody who talks on in the background does not fill the pause")

    def test_a_soft_beginning_belongs_to_the_sentence(self):
        for pause in (0, 0.7):
            with self.subTest(pause=pause):
                self.clock.now, made = 100.0, Known(lambda seconds: "Draw a red circle." if seconds > 2.3 else "Red circle.")
                self.call(made, silence(1), talk(1.4, 0.1), silence(pause), talk(1.2, 0.48), silence(3))
                self.assertEqual(self.told("said")[-1:], ["Draw a red circle"])
                self.assertGreater(len(made.before), RATE * 2, "the next sentence is heard after this one")

    def test_what_others_say_in_the_pause_is_no_part_of_the_sentence(self):
        made = Known(lambda seconds: "Stop." if seconds < 1.8 else "Stop the market.")
        look = lambda: made._send(do="look")
        self.call(made, silence(1), talk(1, 0.4), talk(3, 0.07), events=[(2.5, look), (2.6, look)])
        self.assertEqual(self.told("said"), ["Stop"])
        self.assertLess(self.when("said", "Stop"), 2.8)

    def test_who_moves_away_is_heard_again(self):
        made = Known("Open the calculator.", "Press seven.")
        self.call(made, silence(1), talk(1, 0.5), silence(2), talk(1, 0.06), silence(130), talk(1, 0.06), silence(2))
        self.assertEqual(self.told("said"), ["Open the calculator", "Press seven"])
        self.assertGreater(self.when("said", "Press seven"), 130)

    def test_a_recogniser_that_dies_is_replaced_and_nothing_is_lost(self):
        made = Known("Open the calculator.")
        made.deadly = 1
        self.call(made, silence(1), talk(1), silence(2))
        self.assertEqual((self.told("said"), made.starts), (["Open the calculator"], 2))
        self.clock.now, made = 100.0, Known("Open the calculator.", "Press seven.")
        die = lambda: setattr(made, "deadly", 1)
        self.call(made, silence(1), talk(1), silence(2), talk(1), silence(2), events=[(1.1, die), (4.1, die)])
        self.assertEqual((self.told("said"), made.starts), (["Open the calculator", "Press seven"], 3), "each sound may be tried once more")

    def test_a_sound_that_kills_the_recogniser_is_given_up(self):
        made = Known("Press seven.")
        made.deadly = 2
        self.call(made, silence(1), talk(1), silence(2), talk(1), silence(2))
        self.assertEqual((self.told("said"), made.starts), (["Press seven"], 3))

    def test_a_recogniser_that_always_dies(self):
        made = Known("Open the calculator.")
        made.deadly = 9
        with self.assertRaisesRegex(Trouble, "The recogniser is gone"):
            self.call(made, silence(1), talk(1), silence(2), talk(1), silence(2), talk(1), silence(2), talk(1), silence(2))

    def test_a_microphone_that_is_pulled_out(self):
        for back in (True, False):
            with self.subTest(back=back):
                self.clock.now, self.log, opened = 100.0, [], []
                made = Known("Open the", "Open the calculator.")

                def blocks():
                    opened.append(self.clock.now)
                    if len(opened) > 1 and not back:
                        raise Trouble("There is no microphone.")
                    pcm = silence(1) + talk(1) + (silence(2) if len(opened) > 1 else b"")
                    for at in range(0, len(pcm), 1600):
                        self.clock.now += 0.05
                        yield pcm[at:at + 1600]
                    if len(opened) > 1:
                        made.stop.set()
                        yield b""
                    raise Trouble("The microphone stopped.")

                made.microphone = SimpleNamespace(blocks=blocks, clean=False)
                with mock.patch.object(made.stop, "wait", lambda seconds: setattr(self.clock, "now", self.clock.now + seconds)):
                    if back:
                        made.follow(lambda text: self.log.append(text))
                        self.assertEqual(self.log, ["Open the calculator"])
                    else:
                        with self.assertRaisesRegex(Trouble, "There is no microphone"):
                            made.follow(lambda text: self.log.append(text))
                        self.assertGreater(len(opened), 5)


class Filter(echo.Canceller):
    """The echo cancellation of Windows without any device: both sounds are given to it."""

    def __init__(self):
        super().__init__(source=False)
        for stream in (0, 1):
            echo.method(self.thing, 8, echo.c_ulong, echo.POINTER(echo.Media), echo.c_ulong)(stream, echo.byref(echo.media(self.format)), 0)
        self.give = echo.method(self.thing, 21, echo.c_ulong, echo.c_void_p, echo.c_ulong, echo.c_int64, echo.c_int64)
        self.given = [echo.Buffer(320), echo.Buffer(320)]

    def take(self, heard, played):
        out = b""
        for at in range(0, len(heard), 320):
            for stream, sound in enumerate((heard, played)):
                buffer, piece = self.given[stream], sound[at:at + 320]
                ctypes.memmove(buffer.memory, piece, len(piece))
                buffer.length = len(piece)
                self.give(stream, buffer.pointer, 7, at // 320 * 100_000, 100_000)
            out += self.read()
        return out


@unittest.skipUnless(sys.platform == "win32", "the voice capture of Windows")
class Echo(unittest.TestCase):
    def test_windows_takes_out_what_the_loudspeaker_plays(self):
        made = Filter()
        self.addCleanup(made.close)
        played = b"".join(sound(1, lambda t, n=n: voice(0.2)(t) * (1 + math.sin(2 * math.pi * (300 + 170 * n) * t))) for n in range(5))
        late = array("h", bytes(1600) + played[:-1600])         # it comes back 50 ms later, and softer
        heard = array("h", (sample // 2 for sample in late)).tobytes()
        cleaned = made.take(heard, played)
        power = lambda pcm: sum(sample * sample for sample in array("h", pcm)) / len(pcm)
        self.assertGreater(len(cleaned), len(heard) * 0.95)
        self.assertLess(power(cleaned[-RATE * 2:]), power(heard[-RATE * 2:]) / 100, "20 decibels less in the last second")

    def microphone(self, pieces, plays=lambda: True):
        """A Windows microphone with a pretend waveIn, and an echo cancellation that gives these pieces."""
        log = []

        class Pretend:
            def __init__(self):
                log.append("open")
                if pieces is None:
                    raise OSError("voice capture is not there")
                self.pieces = list(pieces)

            def read(self):
                if not self.pieces:
                    raise OSError("the device is gone")
                return self.pieces.pop(0)

            def close(self):
                log.append("close")

        made = microphone.Windows(says.Say("en"), mock.Mock(), denied=lambda: False, canceller=Pretend,
                                  silence=lambda _: SimpleNamespace(close=lambda: log.append("quiet")),
                                  meter=lambda: SimpleNamespace(plays=plays, close=lambda: None))
        made.clean, made._plain = True, lambda: iter_plain(log)
        return made, log

    def test_it_changes_over_when_the_sound_without_echo_is_there(self):
        made, log = self.microphone([b"", b"\1" * RATE, b"\1" * 640, b"cleaned"])
        blocks = made.blocks()
        self.addCleanup(blocks.close)
        got = [next(blocks) for _ in range(4)]
        self.assertEqual(got, [b"plain"] * 3 + [b"cleaned"])
        self.assertEqual((log, made.cleaned), (["open"], True))
        self.assertEqual([next(blocks) for _ in range(3)], [b"plain"] * 3, "when it breaks, the microphone itself goes on")
        self.assertEqual((log[1:], made.clean, made.cleaned), (["close", "quiet"], False, False))

    def test_with_headphones_on_there_is_no_echo_to_take_out(self):
        made, log = self.microphone([b"\1" * RATE] + [b"cleaned"] * 9)
        made.alone = True
        with closing(made.blocks()) as blocks:
            self.assertEqual([next(blocks) for _ in range(5)], [b"plain"] * 5)
        self.assertEqual((log, made.cleaned), (["plain closed"], False), "the other one is not even opened")

    def test_the_echo_is_taken_out_only_while_something_plays(self):
        playing = [False]
        made, _ = self.microphone([b"\1" * RATE, b"\1" * 640] + [b"cleaned"] * 50, lambda: playing[0])
        with mock.patch.object(microphone, "LINGER", 0.05), closing(made.blocks()) as blocks:
            def later():
                time.sleep(0.06)
                next(blocks)
                return next(blocks)
            next(blocks), next(blocks), next(blocks)
            self.assertEqual(later(), b"plain")
            playing[0] = True
            self.assertEqual(next(blocks), b"cleaned")
            playing[0] = False
            self.assertEqual((next(blocks), later()), (b"cleaned", b"plain"))
            self.assertFalse(made.cleaned)
            made.busy = playing[0] = True
            self.assertEqual(next(blocks), b"plain", "not in the middle of a sentence")
            made.busy = False
            self.assertEqual(next(blocks), b"cleaned")

    def test_without_it_the_plain_microphone_goes_on(self):
        for pieces in (None, [b"\1" * 640]):
            with self.subTest(pieces=pieces):
                made, log = self.microphone(pieces)
                with closing(made.blocks()) as blocks:
                    self.assertEqual([next(blocks) for _ in range(5)], [b"plain"] * 5)
                    self.assertEqual((made.clean, "quiet" in log), (False, True))
                self.assertEqual(log[-1], "plain closed")

    def test_only_zeros_are_no_sound(self):
        made, log = self.microphone([bytes(RATE)] * 20)
        with mock.patch.object(microphone, "TRIAL", 0.001), closing(made.blocks()) as blocks:
            self.assertEqual({next(blocks) for _ in range(30)}, {b"plain"})
        self.assertFalse(made.clean)

    def test_a_call_that_begins_with_a_muted_microphone(self):
        """Nothing comes from either until the owner switches it on, and then it is heard without echo."""
        made, log = self.microphone([bytes(640)] * 20 + [b"\1" * RATE, b"\1" * 640, b"cleaned"])

        def plain():
            for sound in [bytes(640)] * 20 + [b"plain"] * 9:
                time.sleep(0.005)
                yield sound

        made._plain = plain
        with mock.patch.object(microphone, "TRIAL", 0.05), closing(made.blocks()) as blocks:
            self.assertIn(b"cleaned", [next(blocks) for _ in range(23)])
        self.assertTrue(made.clean)


def iter_plain(log):
    try:
        while True:
            time.sleep(0.005)
            yield b"plain"
    finally:
        log.append("plain closed")


class OwnVoice(unittest.TestCase):
    SAID = {"en": "It will be cloudy in Bristol tomorrow, with some rain in the afternoon and about 12 degrees.",
            "es": "Mañana va a estar nublado en Rosario, con algo de lluvia por la tarde y unos 12 grados."}

    def others(self, lang, heard, **sure):
        voice = own.Own(lang)
        voice.hears(self.SAID[lang])
        later = time.monotonic() + 1
        return voice.others(heard, later, later, **sure)

    def test_what_it_says_itself(self):
        for lang, heard in (("en", "It will be cloudy in Bristol tomorrow"), ("en", "will be cloudy and brisk all tomorrow with sum rain"),
                            ("en", "with some rain in the afternoon and about twelve degrees."), ("en", "Tomorrow."), ("en", ""),
                            ("es", "mañana va a estar nublado en rosario con algo"), ("es", "y unos doce grados")):
            with self.subTest(heard):
                self.assertEqual(self.others(lang, heard), "")

    def test_an_answer_may_repeat_the_question(self):
        voice = own.Own("es")
        voice.hears("¿Querés un círculo o un cuadrado?")
        voice.hears("")
        begun = time.monotonic() + 0.1
        self.assertEqual(voice.others("un círculo rojo grande por favor", begun, begun + 2), "un círculo rojo grande por favor")

    def test_what_somebody_else_says(self):
        for lang, heard, right in (
                ("en", "Stop.", "Stop."), ("en", "It will be cloudy stop", "stop"), ("en", "It will be cloudy stop rain in the afternoon", "stop"),
                ("en", "It will be cloudy in Bristol. No, open the browser instead.", "No, open the browser instead."),
                ("en", "Open the browser and search for the weather in Bristol.", "Open the browser and search for the weather in Bristol."),
                ("es", "mañana va a estar nublado para", "para"), ("es", "¿Qué hora es?", "¿Qué hora es?"),
                ("es", "Mañana va a estar no mejor abrí el navegador", "no mejor abrí el navegador")):
            with self.subTest(heard):
                self.assertEqual(self.others(lang, heard), right)
        self.assertEqual(self.others("en", "It will be cloudy open Firefox", louder=True), "open Firefox")
        self.assertEqual(self.others("en", "It will be cloudy open Firefox"), "", "two words may be some that were heard badly")
        self.assertEqual(self.others("es", "Para."), "Para.", "it says “por”, but not “para”")
        self.assertEqual(self.others("en", "Tomorrow.", louder=True), "Tomorrow.")
        self.assertEqual(self.others("en", "With some. Stop.", louder=True), "Stop.")

    def test_what_its_first_words_leave_in_the_echo_is_no_request(self):
        self.assertEqual(self.others("en", "My open thinking of", doubt=True), "", "it began together with its voice")
        self.assertEqual(self.others("en", "If only", doubt=True), "")
        self.assertEqual(self.others("en", "Stop.", doubt=True), "Stop.")
        self.assertEqual(self.others("en", "Open the browser", doubt=True, louder=True), "Open the browser")
        self.assertEqual(self.others("en", "Open the browser"), "Open the browser", "without echo cancellation its own words are heard well")

    def test_only_while_it_can_be_heard(self):
        voice, now = own.Own("en"), time.monotonic()
        voice.hears("Shall I open the calculator?")
        voice.hears("")
        self.assertTrue(voice.speaking)
        self.assertEqual(voice.others("Open the calculator", now + 5, now + 6), "Open the calculator")
        self.assertEqual(voice.others("Open the calculator", now - 3, now - 2), "Open the calculator")


class Answers(unittest.TestCase):
    """The other end of the line: listener.py with a pretend library."""

    class Library:
        def __init__(self, slow=0.0):
            self.did, self.sound, self.slow = [], 0, slow

        def start(self):
            self.sound = 0

        def add(self, samples):
            self.sound += len(samples)

        def look(self, thorough=True):
            self.did.append("look")
            time.sleep(self.slow)
            return f"{self.sound} samples", 0.5

    def serve(self, *wishes, slow=0.0, waiting=True):
        """What it tells about these wishes. They wait all at once, or each comes when the one before is done."""
        inbox, told, library = queue.Queue(), [], self.Library(slow)
        for wish in wishes:
            inbox.put(wish)
        if not waiting:
            inbox.empty = lambda: True
        with mock.patch.object(listener, "IDLE", 0.05):
            try:
                listener.serve(library, inbox, lambda **event: told.append(event))
                rested = False
            except queue.Empty:
                rested = True
        return told, library.did, rested

    def test_lines_are_counted_and_begin_anew(self):
        some = {"do": "sound", "pcm": base64.b64encode(bytes(8000)).decode()}
        wake, line, drop = {"do": "wake"}, {"do": "line"}, {"do": "drop"}
        told, did, rested = self.serve(wake, some, some, line, some, drop, some, line, None)
        self.assertEqual([(event["event"], event["line"], event["text"], event["voice"]) for event in told],
                         [("line", 1, "8000 samples", 0.5), ("line", 3, "4000 samples", 0.5)])
        self.assertEqual(did, ["look", "look"])
        self.assertFalse(rested)

    def test_in_a_pause_it_looks_at_once_and_the_end_costs_nothing_more(self):
        sound, look = {"do": "sound", "pcm": base64.b64encode(bytes(400)).decode()}, {"do": "look"}
        told, did, _ = self.serve(sound, look, sound, {"do": "line", "loud": 200}, sound, look, sound, {"do": "line", "loud": 300}, waiting=False)
        self.assertEqual([(event["event"], event["text"], event["heard"]) for event in told],
                         [("part", "200 samples", 200), ("line", "200 samples", 400), ("part", "200 samples", 200), ("line", "400 samples", 400)])
        self.assertEqual(did, ["look"] * 3, "after 200 samples only silence came in the first line, but not in the second")

    def test_a_wish_to_look_is_not_lost_while_sound_waits(self):
        sound = {"do": "sound", "pcm": base64.b64encode(bytes(400)).decode()}
        self.assertEqual([event["text"] for event in self.serve(sound, {"do": "look"}, sound, sound)[0]], ["600 samples"])

    def test_it_looks_only_when_nothing_waits(self):
        some = {"do": "sound", "pcm": base64.b64encode(bytes(16000)).decode()}
        told, did, rested = self.serve(some, some, some)
        self.assertEqual((did, told[0]["text"]), (["look"], "24000 samples"))
        self.assertTrue(rested, "after some rest the memory is given back")

    def test_a_slow_computer_guesses_less_often(self):
        half_a_second = {"do": "sound", "pcm": base64.b64encode(bytes(16000)).decode()}
        self.assertEqual(self.serve(*[half_a_second] * 5, waiting=False)[1], ["look"] * 5)
        self.assertEqual(self.serve(*[half_a_second] * 5, waiting=False, slow=0.2)[1], ["look"] * 3)

    def library(self, voiced=True, text=" Open Paint y dibujá ", **more):
        """The functions of the real one, as far as they are used. What they are given is noted."""
        self.did, answer = [], ctypes.create_string_buffer(json.dumps({"text": text, **more}).encode())
        gives = {"CreateOfflineRecognizer": 5, "CreateVoiceActivityDetector": 6, "CreateOfflineStream": 7, "VoiceActivityDetectorDetected": int(voiced),
                 "GetOfflineStreamResultAsJson": ctypes.addressof(answer)}
        names = [*gives, "AcceptWaveformOffline", "DecodeOfflineStream", "DestroyOfflineStreamResultJson", "DestroyOfflineStream",
                 "VoiceActivityDetectorAcceptWaveform", "VoiceActivityDetectorClear", "VoiceActivityDetectorReset"]
        self.kept = answer
        return SimpleNamespace(**{name: lambda *given, name=name: self.did.append((name, given)) or gives.get(name) for name in names})

    def test_the_words_of_a_line(self):
        recogniser = listener.Recogniser(self.library(), "model")
        for _ in range(2):
            recogniser.start()
            recogniser.add(array("h", bytes(16000)))
            self.assertEqual(recogniser.look(), ("Open Paint y dibujá", 0.48))
        names = [name for name, _ in self.did]
        self.assertEqual((names.count("CreateOfflineStream"), names.count("DestroyOfflineStream"), names.count("DestroyOfflineStreamResultJson")), (2, 2, 2))
        self.assertEqual(next(given[3] for name, given in self.did if name == "AcceptWaveformOffline"), 8000 + len(listener.SETTLE))

    def test_the_last_sentence_is_heard_before_it_and_not_written_down_again(self):
        """Half a second of it, then the pause: what comes 1 second after the start belongs to the present sentence."""
        said = {"tokens": [" Ho", "la", ".", " Pa", "int"], "timestamps": [0.1, 0.3, 0.85, 1.1, 1.3]}
        for sure, text in (([-0.1] * 5, "Paint"), ([-0.1, -0.1, -0.1, -2.0, -2.0], "Hola. Paint")):
            with self.subTest(text):
                recogniser = listener.Recogniser(self.library(text=" Hola. Paint", ys_log_probs=sure, **said), "model")
                recogniser.remember(array("h", bytes(16000)))
                recogniser.start()
                recogniser.add(array("h", bytes(16000)))
                if text == "Paint":
                    sure[:3] = [-3.0] * 3       # alone it is less sure
                    recogniser = self.again(recogniser, " Hola. Paint", sure, said)
                self.assertEqual(recogniser.look()[0], text, "the one counts of which the model is surer")
                self.assertEqual(recogniser.look(thorough=False)[0], "Hola. Paint", "while somebody speaks it is quick")

    def again(self, before, text, sure, said):
        recogniser = listener.Recogniser(self.library(text=text, ys_log_probs=sure, **said), "model")
        recogniser.remember(before.before)
        recogniser.start()
        recogniser.add(before.sound)
        return recogniser

    def test_without_a_voice_no_words_are_looked_for(self):
        recogniser = listener.Recogniser(self.library(voiced=False), "model")
        recogniser.start()
        recogniser.add(array("h", bytes(16000)))
        self.assertEqual(recogniser.look(), ("", 0.0))
        self.assertNotIn("CreateOfflineStream", [name for name, _ in self.did])

    def test_a_model_that_cannot_be_loaded(self):
        library = self.library()
        library.CreateOfflineRecognizer = lambda _: None
        with self.assertRaisesRegex(RuntimeError, "cannot be loaded"):
            listener.Recogniser(library, "model")

    def test_the_shape_of_what_the_library_takes(self):
        """The numbers come from a C compiler and c-api.h."""
        self.assertEqual((ctypes.sizeof(listener.Model), ctypes.sizeof(listener.Hearing), listener.Hearing.decoding_method.offset,
                          ctypes.sizeof(listener.Voice)), (520, 640, 544, 88))


# The microphone ----------------------------------------------------------------------------------------------------------------------------

class Winmm:
    """waveIn of Windows, as far as microphone.py uses it. Fills a block each time somebody waits."""

    def __init__(self, sounds=(), error=0, devices=1, pulled=False):
        self.sounds, self.did, self.queue = list(sounds), [], []

        def add(wave, header, size):
            if pulled and not self.sounds:
                return 6
            header.flags = 0
            self.queue.append(header)
            return 0

        def did(name, answer=0):
            def function(*_):
                self.did.append(name)
                return answer
            return function

        self.waveInOpen, self.waveInGetNumDevs = did("open", error), did("count", devices)
        self.waveInAddBuffer = add
        for name in ("PrepareHeader", "UnprepareHeader", "Start", "Reset", "Close"):
            setattr(self, "waveIn" + name, did(name))

    def fill(self, _):
        if self.sounds and "Start" in self.did:
            header, pcm = self.queue.pop(0), self.sounds.pop(0)
            ctypes.memmove(header.data, pcm, len(pcm))
            header.recorded, header.flags = len(pcm), 1


class Microphones(unittest.TestCase):
    def windows(self, denied=False, **how):
        winmm = Winmm(**how)
        patch = mock.patch.object(microphone.time, "sleep", winmm.fill)
        patch.start()
        self.addCleanup(patch.stop)
        return microphone.Windows(SAY, winmm, lambda: denied), winmm

    def take(self, device, most=200):
        found, blocks = [], device.blocks()
        for _, block in zip(range(most), blocks):
            found.append(block)
        blocks.close()
        return b"".join(found)

    def test_the_microphone_of_a_headset(self):
        device, winmm = self.windows(devices=3)
        names = ["{one}", "{headset}", "{three}"]

        def message(number, what, first, second):
            name = names[number.value or 0]
            if what == 0x812:
                first._obj.value = 2 * len(name) + 2
            else:
                first.value = name
            return 0
        winmm.waveInMessage = message
        self.assertEqual(device._number(), 0xFFFFFFFF, "the usual one")
        device.wanted = "{headset}"
        self.assertEqual(device._number(), 1)
        device.wanted = "{gone}"
        self.assertEqual(device._number(), 0xFFFFFFFF)

    def test_windows_gives_the_sound_in_order_and_closes(self):
        sounds = [bytes([n]) * 1600 for n in range(1, 41)]
        device, winmm = self.windows(sounds=sounds)
        self.assertEqual(self.take(device), b"".join(sounds))
        many = microphone.Windows.WAITING
        self.assertEqual(winmm.did[-many - 2:], ["Reset", *["UnprepareHeader"] * many, "Close"])

    def test_windows_says_what_is_wrong(self):
        for error, words in ((1, "Allow it in Settings"), (2, "no microphone"), (4, "Another program")):
            with self.subTest(error), self.assertRaises(Trouble) as caught:
                self.take(self.windows(error=error)[0])
            self.assertIn(words, str(caught.exception))
        self.assertIn("Allow it in Settings", self.windows(denied=True)[0].problem())
        self.assertIn("no microphone", self.windows(devices=0)[0].problem())
        device, winmm = self.windows()
        self.assertEqual((device.problem(), winmm.did), ("", ["count"]), "nothing is opened to find out")

    def test_windows_notices_that_it_was_pulled_out(self):
        device, winmm = self.windows(sounds=[bytes(1600)] * 3, pulled=True)
        with self.assertRaises(Trouble) as caught:
            self.take(device)
        self.assertIn("stopped while I was listening", str(caught.exception))
        self.assertEqual(winmm.did[-1], "Close")

    def test_windows_gives_up_when_no_sound_comes(self):
        with mock.patch.object(microphone, "PATIENCE", 0.05), self.assertRaises(Trouble) as caught:
            self.take(self.windows()[0], 10 ** 7)
        self.assertIn("No sound comes", str(caught.exception))

    def test_empty_blocks_of_a_device_that_is_gone_are_no_sound(self):
        with mock.patch.object(microphone, "PATIENCE", 0.05), self.assertRaisesRegex(Trouble, "No sound comes"):
            self.take(self.windows(sounds=[b""] * 10 ** 6)[0], 10 ** 7)

    def test_the_privacy_setting_of_windows(self):
        def registry(**values):
            opened = lambda root, key: mock.MagicMock(__enter__=lambda _: key.rpartition("\\")[2])
            asked = lambda key, _: (values[key], 1) if key in values else (_ for _ in ()).throw(FileNotFoundError())
            return SimpleNamespace(OpenKey=opened, QueryValueEx=asked, HKEY_LOCAL_MACHINE=1, HKEY_CURRENT_USER=2)

        for values, denied in (({}, False), ({"microphone": "Allow", "NonPackaged": "Allow"}, False), ({"microphone": "Deny"}, True),
                               ({"microphone": "Allow", "NonPackaged": "Deny"}, True)):
            with self.subTest(values), mock.patch.dict(sys.modules, winreg=registry(**values)):
                self.assertEqual(microphone.denied_by_windows(), denied)

    def linux(self, program):
        return microphone.Linux(SAY, [(sys.executable, "-c", "import sys, time; out = sys.stdout.buffer\n" + program)], lambda name: name)

    def test_linux_programs_with_and_without_a_header(self):
        pcm = bytes(range(1, 251)) * 20
        wav = b"RIFF\xff\xff\xff\xffWAVEfmt " + bytes(20) + b"data\xff\xff\xff\xff"
        for name, header in {"raw": b"", "au": b".snd" + (28).to_bytes(4, "big") + bytes(20), "wav": wav}.items():
            with self.subTest(name):
                blocks = self.linux(f"out.write({header!r} + bytes(range(1, 251)) * 20); out.flush(); time.sleep(60)").blocks()
                found, end = b"", time.monotonic() + 5
                while len(found) < len(pcm) and time.monotonic() < end:
                    found += next(blocks)
                started = time.monotonic()
                blocks.close()
                self.assertEqual(found, pcm)
                self.assertLess(time.monotonic() - started, 1, "the program is ended")

    def test_linux_without_the_echo(self):
        """In a call it hears through the microphone of a Room, and where there is none, or nothing comes from it, through the usual one."""
        code = "import sys, time; ours = len(sys.argv) > 1; {}; print('oo' if ours else 'uu', end='', flush=True); time.sleep(60)"
        works, silent, rooms = code.format("0"), code.format("ours and sys.exit()"), []

        class Room:
            def __init__(self, pactl):
                if pactl == "broken":
                    raise OSError("no echo cancellation")
                rooms.append("made")

            def close(self):
                rooms.append("gone")

        for code, pactl, clean, sound, made in ((works, "pactl", True, b"oo", ["made", "gone"]), (silent, "pactl", True, b"uu", ["made", "gone"]),
                                                (works, "pactl", False, b"uu", []), (works, "broken", True, b"uu", []), (works, "", True, b"uu", [])):
            with self.subTest(code=code, pactl=pactl, clean=clean):
                rooms.clear()
                device = microphone.Linux(SAY, [(sys.executable, "-c", code)], lambda name: name, Room)
                device.pactl, device.clean = pactl, clean
                blocks = device.blocks()
                self.assertEqual(next(filter(None, blocks)), sound)
                blocks.close()
                self.assertEqual((rooms, device.clean), (made, sound == b"oo"))

    def test_a_room_in_the_sound_server_is_made_once_and_removed(self):
        with tempfile.TemporaryDirectory() as home:
            note = Path(home, "modules.txt")
            note.write_text("1\tmodule-native\t\n", encoding="utf-8")
            pretend = Path(home, "pactl.py")
            pretend.write_text("""import sys
note, words = sys.argv[1], sys.argv[2:]
lines = open(note, encoding="utf-8").read().splitlines(True)
if words[0] == "list": print("".join(lines), end="")
elif words[0] == "load-module": open(note, "a", encoding="utf-8").write("7\\t" + "\\t".join(words[1:]) + "\\n")
elif words[0] == "unload-module": open(note, "w", encoding="utf-8").writelines(line for line in lines if not line.startswith(words[1]))
""", encoding="utf-8")
            run = echo.subprocess.run
            asked = lambda command, **more: run([sys.executable, str(pretend), str(note), *command[1:]], **more)
            with mock.patch.object(echo.subprocess, "run", asked):
                made, second = echo.Room("pactl"), echo.Room("pactl")
                there = note.read_text(encoding="utf-8")
                self.assertEqual((there.count("module-echo-cancel"), "lal_air_voice" in there), (1, True))
                made.close()
                second.close()
            self.assertEqual(note.read_text(encoding="utf-8"), "1\tmodule-native\t\n", "what belongs to others stays")
            with mock.patch.object(echo.subprocess, "run", side_effect=echo.subprocess.TimeoutExpired("pactl", 3)), self.assertRaises(OSError):
                echo.Room("pactl")

    def test_linux_says_what_is_wrong(self):
        self.assertIn("alsa-utils", microphone.Linux(SAY, find=lambda _: None).problem())
        for program, words in (("out.write(bytes(4000))", "stopped while I was listening"), ("pass", "No sound comes"),
                               ("time.sleep(60)", "No sound comes")):
            with self.subTest(program), mock.patch.object(microphone, "PATIENCE", 0.5), self.assertRaises(Trouble) as caught:
                self.take(self.linux(program), 10 ** 6)
            self.assertIn(words, str(caught.exception))


# Names -------------------------------------------------------------------------------------------------------------------------------------

class Names(unittest.TestCase):
    ON_SCREEN = ["Firefox", "Thunderbird", "LibreOffice Writer", "Export", "Save", "Notepad++", "Phil", "Sent", "Replay", "Audacity", "Slack",
                 "Kaldera", "Bluetooth", "OneNote", "Invoice 2024", "Spotify", "Clothes", "Photoshop"]

    def assertRight(self, lang, pairs):
        for said, right in pairs:
            with self.subTest(said):
                self.assertEqual(nearer(said, self.ON_SCREEN), right or said)

    def test_near_misses_are_put_right(self):
        self.assertRight("en", [("Open fire fox", "Open Firefox"), ("open thunder bird and press expert", "open Thunderbird and press Export"),
                                ("Open libra office writer", "Open LibreOffice Writer"), ("press the safe button", "press the Save button"),
                                ("open note pad plus plus", "open Notepad++"),
                                ("type hello into the caldera field", "type hello into the Kaldera field"),
                                ("open one note", "open OneNote"), ("open in voice 2024", "open Invoice 2024")])
        self.assertRight("es", [("abrí fair fox", "abrí Firefox"), ("abre espotifai", "abre Spotify"), ("activa el blutú", "activa el Bluetooth"),
                                ("abre foto shop", "abre Photoshop")])

    def test_an_r_that_is_hardly_heard(self):
        self.assertEqual(nearer("abre el menú achivo", ["Archivo", "Editar"]), "abre el menú Archivo")
        self.assertEqual(nearer("open the maketing folder", ["Marketing", "Making of"]), "open the Marketing folder")

    def test_names_that_the_recogniser_does_not_know(self):
        for said, meant in (("Go to chat cpd in the browser", "Go to ChatGPT in the browser"), ("chat GPT, please", "ChatGPT, please"), ("open chat gbt", "open ChatGPT"),
                            ("Start cloud code", "Start Claude Code"), ("Cloud Code", "Claude Code"), ("right cloud in the console", "Write cloud in the console")):
            self.assertEqual(nearer(said, ()), meant)
        for said in ("save it in the cloud", "chat with Tom", "the cloud is white", "chat about jeeps"):
            self.assertEqual(nearer(said, ()), said)

    def test_another_form_of_a_word_is_no_mistake(self):
        for said, name in (("open the report", "Reporter"), ("open the settings", "Setting"), ("open the photo", "Photos")):
            with self.subTest(said):
                self.assertEqual(nearer(said, [name]), said)
        self.assertEqual(nearer("abrí foto", ["Fotos"]), "abrí Fotos", "an s at the end is often hardly heard")

    def test_what_joins_two_orders_is_no_part_of_a_name(self):
        self.assertEqual(nearer("Abrí Google Chrome y busca vuelos", ["Google Chrome"]), "Abrí Google Chrome y busca vuelos")
        self.assertEqual(nearer("abrí gugle chrome y open peint", ["Google Chrome", "Paint"]), "abrí Google Chrome y open Paint")

    def test_everything_else_stays(self):
        self.assertRight("en", [(said, None) for said in (
            "open the file", "send the mail", "press reply", "close the window", "open black", "open the calculator and press seven",
            "ask an expert about safe cars", "type I am an expert in fire", "what is a fire fox", "search for a fire fox",
            "write that the expert is safe", "open the browser and search for a fire fox", "Open Firefox")])
        self.assertRight("es", [(said, None) for said in (
            "abre el archivo", "cerrá la ventana", "escribe que soy experto", "abrí la calculadora y presioná siete", "buscá una foto",
            "¿qué es un experto?", "abre el navegador y busca fair fox")])
        self.assertEqual(nearer("open fire fox", []), "open fire fox")

    def test_write_sounds_like_right(self):
        self.assertEqual(nearer("Right dear Anna, I will be 10 minutes late", []), "Write dear Anna, I will be 10 minutes late")
        self.assertEqual(nearer("Right to Anna that I am late", ["Notepad"]), "Write to Anna that I am late")
        for said in ("Right, open the calculator", "Right open the calculator", "Right click on the folder", "Right now", "Right", "Turn right here",
                     "Right in the middle", "Right-click it"):
            self.assertEqual(nearer(said, ["Notepad"]), said)


# Speaking ----------------------------------------------------------------------------------------------------------------------------------

class Text(unittest.TestCase):
    def test_what_is_read_aloud(self):
        self.assertEqual(mouth.sentences("""# The **answer** 🎉

It costs *about* 3.5 euros, see [the page](https://example.org/a_b) [1]. Dr. Smith wrote `print` in 2 * 3 ways!
And a second line
of the same paragraph.

- first entry
2. second entry
- [x] third_name entry

```python
secret = 1
```
| a | b |
|---|---|
| 1 | 2 |
***
> Is this quoted? See https://example.org/x, or not."""), [
            "The answer", "It costs about 3.5 euros, see the page.", "Dr. Smith wrote print in 2 * 3 ways!",
            "And a second line of the same paragraph.",
            "first entry", "second entry", "third_name entry", "Is this quoted?", "See, or not."])

    def test_spanish_and_nothing(self):
        self.assertEqual(mouth.sentences("¿Qué hora es? Son las 3. La Sra. Paz dijo: «ya»."),
                         ["¿Qué hora es?", "Son las 3.", "La Sra. Paz dijo:", "«ya»."])
        self.assertEqual(mouth.sentences("```\ncode\n```\n---\n\n🎉"), [])

    def test_a_sentence_does_not_end_at_every_full_stop(self):
        for text in ("Nos vemos a las 10 a. m. en casa.", "Ver págs. 3 y 4, núm. 5.", "It is 10 a.m. now.", "EE. UU. es grande."):
            self.assertEqual(mouth.sentences(text), [text])
        self.assertEqual(mouth.sentences("A las 3 p. m. Después sigo."), ["A las 3 p. m.", "Después sigo."])
        self.assertEqual(mouth.sentences("Abrí Archivo → Guardar como. Hace 24 °C."), ["Abrí Archivo, Guardar como.", "Hace 24 °C."])

    def test_the_language_is_that_of_the_sentence_and_not_of_a_name_in_it(self):
        for lang, texts in {
                "es": ("Abrí el archivo Quarterly Report.", "La canción se llama Let It Be.", "Google Chrome ya está abierto.",
                       "El correo de John Smith dice “see you tomorrow at the office”.", "Te lo dejé en final_report.docx."),
                "en": ("I opened La Nación.", "Your mail to María José was sent.", "Buenos Aires has 24 degrees.", "Paint is open.",
                       "The file is called “Informe de ventas de la semana”.")}.items():
            for text in texts:
                self.assertEqual([words.tongue(text, before) for before in ("en", "es")], [lang, lang], text)
        self.assertEqual([words.tongue("Spotify.", before) for before in ("en", "es")], ["en", "es"], "it shows none")

    def test_figures_and_signs_as_they_are_said(self):
        for text, said in {
                "Son las 15:30.": "Son las quince treinta.",
                "El mp3 y la 2da foto de 5x3, en el 1er piso.": "El mp tres y la segunda foto de cinco por tres, en el primer piso.",
                "A la 1:05 p. m. y a las 9:00.": "A la una cero cinco pe eme y a las nueve en punto.",
                "Cuesta $ 1.250,50 o US$ 5 millones.": "Cuesta mil doscientos cincuenta pesos con cincuenta o cinco millones de dólares.",
                "Hay 21 archivos, 21 ventanas, 200 páginas y 1 programa.":
                    "Hay veintiún archivos, veintiuna ventanas, doscientas páginas y un programa.",
                "Llegó el 25/12/2026.": "Llegó el veinticinco de diciembre de dos mil veintiséis.",
                "Subió 2,5 % y hace 24 °C.": "Subió dos coma cinco por ciento y hace veinticuatro grados.",
                "Está en notas_final-2.docx y en C:\\Users\\ana\\foto.jpg.": "Está en notas final dos punto doc equis y en foto punto jota pe ge.",
                "Escribile a ana@example.com.": "Escribile a ana arroba example punto com.",
                "La versión 2.0.4 tiene 1.500.000 archivos.": "La versión dos punto cero punto cuatro tiene un millón quinientos mil archivos.",
                "Son 1.000.000 de personas, 10-12 por mesa.": "Son un millón de personas, diez a doce por mesa."}.items():
            self.assertEqual(words.worded(text, "es"), said)
        for text, said in {
                "It costs $5.2M at 4:45 PM.": "It costs five point two million dollars at four forty-five PM.",
                "It is 10:00, and it ends at 3 p.m.": "It is ten o'clock, and it ends at three PM.",
                "You owe $1,250.50, €1 and £0.99.":
                    "You owe one thousand two hundred fifty dollars and fifty cents, one euro and ninety-nine pence.",
                "I moved 21 files and 1500 photos in 2026.": "I moved twenty-one files and one thousand five hundred photos in twenty twenty-six.",
                "December 25, 2026, or 2026-12-05.": "December twenty-fifth, twenty twenty-six, or December fifth, twenty twenty-six.",
                "Version 2.0.4 has 128.7 MB.": "Version two point zero point four has one hundred twenty-eight point seven megabytes.",
                "The 1st and the 22nd at 80%.": "The first and the twenty-second at eighty percent.",
                "Call 0800-222-3344, pages 10-12.": "Call zero eight zero zero, two two two, three three four four, pages ten to twelve.",
                "Open final_report.pdf in C:\\Users\\ana.": "Open final report dot P D F in ana.",
                "It is 24 °C & 5×3, or -5.": "It is twenty-four degrees and five by three, or minus five.",
                "The mp3 of room #3, and/or C++.": "The mp three of room number three, and or C plus plus.",
                "I use e.g. this.": "I use e.g. this."}.items():
            self.assertEqual(words.worded(text, "en"), said)

    def test_a_very_long_sentence_is_said_in_parts(self):
        parts = mouth.sentences("word " * 200)
        self.assertTrue(all(len(part) <= 300 for part in parts))
        self.assertEqual(" ".join(parts), ("word " * 200).strip())


class Voice:
    """A pretend loudspeaker: every sentence takes a moment."""
    only = ""

    def speaks(self, _):
        return True

    def soon(self, _):
        pass

    def __init__(self, takes=0.05):
        self.takes, self.said, self.end, self.cuts = takes, [], 0, 0

    def problem(self):
        return ""

    def begin(self, sentence):
        self.said.append(sentence)
        self.end = time.monotonic() + self.takes

    def over(self):
        return time.monotonic() >= self.end

    def cut(self):
        self.end, self.cuts = 0, self.cuts + 1

    close = cut


POWERSHELL = r"""
import sys, threading, time
how, now, until = sys.argv[1], "", 0
def tell(text):
    print(text, flush=True)
if how in ("no voice", "problem no device"):
    tell(how); sys.exit()
if how.startswith("many"):
    print("voice Microsoft Zira Desktop\t\nvoice Microsoft Hazel\tUnited Kingdom", flush=True)
tell("ready")
def work():
    global now
    while True:
        time.sleep(0.005)
        if now and time.monotonic() > until:
            done, now = now, ""
            tell(done)
threading.Thread(target=work, daemon=True).start()
for line in sys.stdin:
    line = line.strip()
    if how.startswith("many "):
        open(how[5:], "a", encoding="utf-8").write(line + "\n")
    if line[0] in "~%@#+":
        continue
    if line == "-":
        until = 0 if how != "deaf" else until
    else:
        if how == "dies":
            sys.exit(1)
        now, until = line.split(" ", 1)[0], time.monotonic() + (30 if "long" in line else 0.05)
"""


class Speaking(unittest.TestCase):
    def wait(self, made, most=5.0):
        end = time.monotonic() + most
        while made.busy and time.monotonic() < end:
            time.sleep(0.005)
        self.assertFalse(made.busy)

    def test_sentences_one_after_the_other(self):
        made = mouth.Mouth(speaker=Voice())
        made.say("One. Two.")
        made.say("Three.")
        self.assertTrue(made.busy)
        self.wait(made)
        self.assertEqual(made.speaker.said, ["One.", "Two.", "Three."])

    def test_a_mouth_that_was_closed_never_speaks_again(self):
        made = mouth.Mouth(speaker=Voice())
        made.close()
        with self.assertRaises(Trouble):
            made.say("Nobody could silence this.")
        self.assertEqual(made.speaker.said, [])

    def test_hush_and_stop_leave_out_the_rest(self):
        for how in ("hush", "stop"):
            with self.subTest(how):
                stop = threading.Event()
                made = mouth.Mouth(stop=stop, speaker=Voice(takes=30))
                made.say("One. Two.")
                while not made.speaker.said:
                    time.sleep(0.005)
                started = time.monotonic()
                made.hush() if how == "hush" else stop.set()
                self.wait(made, 0.2)
                self.assertLess(time.monotonic() - started, 0.2)
                self.assertEqual(made.speaker.said, ["One."])

    def windows(self, how, lang="en"):
        speaker = mouth.Windows(lang, says.Say(lang), [sys.executable, "-c", POWERSHELL, how])
        self.addCleanup(speaker.close)
        return mouth.Mouth(lang, speaker=speaker)

    def test_windows_speaks_through_standard_input(self):
        made = self.windows("good")
        self.assertEqual(made.ready(), "")
        made.say("A private word. Another one.")
        self.wait(made)
        self.assertEqual((made.speaker.number, made.speaker.spoken), (2, 2))
        self.assertNotIn("private", " ".join(made.speaker.process.args))

    def test_it_tells_what_it_says(self):
        made, told = mouth.Mouth(speaker=Voice()), queue.Queue()
        made.told = told.put
        made.say("One. Two.")
        self.assertEqual([told.get(timeout=5) for _ in range(3)], ["One.", "Two.", ""])
        made.speaker.takes = 1000
        made.say("Three. Four.")
        self.assertEqual(told.get(timeout=5), "Three.")
        made.hush()
        self.assertEqual(told.get(timeout=1), "")

    def test_a_voice_that_hangs_is_ended(self):
        """The loudspeaker is gone, and the end of the sentence never comes."""
        made = mouth.Mouth(speaker=Voice(takes=1000))
        with mock.patch.object(mouth, "STUCK", -3.9):
            made.say("One. Two.")
            self.wait(made)
        self.assertEqual((made.speaker.said, made.speaker.cuts), (["One.", "Two."], 2))

    def test_linux_speaks_where_its_microphone_does_not_hear(self):
        speaker = mouth.Linux("en", SAY, lambda name: name)
        sinks = SimpleNamespace(stdout=b"0\tspeaker\t\n5\tlal_air_voice\tmodule-echo-cancel.c\n")
        with mock.patch.object(mouth.subprocess, "run", return_value=sinks):
            self.assertEqual(speaker._where()["PULSE_SINK"], "lal_air_voice")
        for answer in ({"return_value": SimpleNamespace(stdout=b"0\tspeaker\t\n")}, {"side_effect": OSError()}):
            with mock.patch.object(mouth.subprocess, "run", **answer):
                self.assertIsNone(speaker._where(), "as always")

    def test_a_hush_just_before_a_sentence_begins(self):
        made = mouth.Mouth(speaker=Voice())
        made.told = lambda sentence: sentence and made.hush()
        made.say("One. Two.")
        self.wait(made)
        self.assertEqual(made.speaker.said, [])

    def test_an_answer_that_is_still_being_written(self):
        made = mouth.Mouth(speaker=Voice())
        for piece in ("The letter is re", "ady. It costs 3", ".5 euros. And", " so on:\n\n```\nx = 1", ". Not this.\n```\n- one", "\n- two\n"):
            made.say(piece, more=True)
        self.wait(made)
        self.assertEqual(made.speaker.said, ["The letter is ready.", "It costs 3.5 euros.", "And so on:", "one"])
        made.say("")
        self.wait(made)
        self.assertEqual(made.speaker.said[-1], "two")
        made.say("Half a sen", more=True)
        made.hush()
        made.say("New.")
        self.wait(made)
        self.assertEqual(made.speaker.said[-1], "New.")

    def test_windows_is_silent_within_200_ms_even_when_its_helper_does_not_listen(self):
        for how in ("good", "deaf"):
            with self.subTest(how):
                made = self.windows(how)
                made.say("A long story.")
                while not made.speaker.number:
                    time.sleep(0.005)
                time.sleep(0.05)
                started = time.monotonic()
                made.hush()
                self.assertLess(time.monotonic() - started, 0.2)
                self.assertEqual(made.speaker.process is None, how == "deaf")
                self.wait(made, 0.2)
                self.assertEqual(made.ready(), "", "and it can speak again")

    def test_windows_says_what_is_missing(self):
        self.assertIn("no voice for English", self.windows("no voice").ready())
        self.assertIn("español", self.windows("no voice", "es").ready())
        self.assertIn("no device", self.windows("problem no device").ready())
        with self.assertRaises(Trouble):
            self.windows("no voice").say("Hello.")

    def noted(self, lang="en"):
        """A voice of Windows whose helper writes down each line that it gets, and those lines."""
        room = tempfile.TemporaryDirectory()
        self.addCleanup(room.cleanup)
        note = Path(room.name, "note.txt")
        return self.windows(f"many {note}", lang), lambda: note.read_text(encoding="utf-8").splitlines() if note.exists() else [""]

    def test_loudness_pace_and_voice_are_told_once_and_again_after_a_restart(self):
        made, lines = self.noted()
        made.loud(100)
        made.choose("")
        made.say("One.")
        self.wait(made)
        self.assertEqual(lines(), ["1 One."], "nothing is told that is as always")
        for _ in range(2):
            made.loud(60)
            made.pace(-1)
            made.choose("system Microsoft Hazel")
            made.say("Two.")
            self.wait(made)
        told = ["~ -1", "% 60", "@ Microsoft Hazel"]
        self.assertEqual(lines(), ["1 One.", *told, "2 Two.", "3 Two."])
        made.speaker.close()
        made.say("Three.")
        self.wait(made)
        self.assertEqual(lines()[-4:], [*told, "4 Three."])
        for choice in ("better 3", "", "system A\n7 B", "Hazel"):
            made.choose("system Microsoft Hazel")
            made.say("Four.")
            self.wait(made)
            before = made.speaker.process
            made.choose(choice)
            made.say("Five.")
            self.wait(made)
            self.assertEqual([line[0] for line in lines()[-3:-1]], ["~", "%"], f"the usual one for {choice!r}")
            self.assertIsNot(made.speaker.process, before, "Windows may crash when one process speaks with two voices")

    def test_the_better_voice_changes_without_a_new_start(self):
        made, lines = self.natural()
        for choice in ("better 3", "better 9", "system Microsoft Hazel"):
            made.choose(choice)
            made.say("One.")
            self.wait(made)
            process = made.speaker.process
        self.assertEqual([line.strip() for line in lines()], ["@ 3", "# en", "1 One.", "@ 9", "2 One.", "@", "3 One."])
        self.assertIsNone(process.poll())

    def natural(self, lang="en", how="many"):
        """The better voice with a pretend process, which writes down what it gets."""
        made, lines = self.noted()
        natural = mouth.Natural(lang, SAY, [*made.speaker.command[:-1], made.speaker.command[-1].replace("many", how, 1)])
        self.addCleanup(natural.close)
        return mouth.Mouth(lang, speaker=natural), lines

    def test_the_next_sentence_is_told_early_and_each_in_its_own_language(self):
        made, lines = self.natural()
        made.say("Abrí el archivo Quarterly Report a las 15:30. Your mail to María José was sent. Paint. Son 21 ventanas.")
        self.wait(made)
        spanish, both, english, third = "Abrí el archivo Quarterly Report a las quince treinta.", "Your mail to María José was sent.", "Paint.", \
            "Son veintiuna ventanas."
        self.assertEqual(lines(), ["# es", f"1 {spanish}", "# en", f"+ {both}", f"2 {both}", f"+ {english}", f"3 {english}", "# es", f"+ {third}",
                                   f"4 {third}"])

    def test_a_sentence_that_comes_later_is_told_early_too(self):
        made, lines = self.natural()
        end = time.monotonic() + 5
        for text, last in (("One long story.", "1 One long story."), ("Two.", "+ Two.")):
            made.say(text)
            while lines()[-1] != last and time.monotonic() < end:
                time.sleep(0.005)
        self.assertEqual(lines(), ["# en", "1 One long story.", "+ Two."])
        made.hush()
        self.assertEqual(lines()[-1], "-")

    def test_the_loudness_stays_between_silence_and_the_usual(self):
        made = self.windows("good")
        for given, holds in ((-5, 0), (0, 0), (33.4, 33), (100, 100), (300, 100)):
            made.loud(given)
            self.assertEqual(made.speaker.loud, holds)

    def test_the_voices_of_windows_have_names_for_people(self):
        made, _ = self.noted()
        found = made.voices()
        self.assertEqual(found, [{"id": "system Microsoft Zira Desktop", "name": "Zira"},
                                 {"id": "system Microsoft Hazel", "name": "Hazel, United Kingdom"}])
        self.assertIsNone(made.speaker.process, "another process told it, and is gone")
        found.clear()
        with mock.patch.object(mouth.subprocess, "Popen", side_effect=AssertionError("asked again")):
            self.assertEqual(len(made.voices()), 2)
        speaking, _ = self.noted()
        self.assertEqual(speaking.ready(), "")
        with mock.patch.object(mouth.subprocess, "Popen", side_effect=AssertionError("it was told already")):
            self.assertEqual(len(speaking.voices()), 2)

    def test_nobody_can_tell_the_voices(self):
        for how in ("no voice", "problem no device", "good"):
            self.assertEqual(self.windows(how).voices(), [], how)
        self.assertEqual(mouth.Mouth(speaker=Voice()).voices(), [])

    def test_a_helper_that_dies_does_not_hang(self):
        made = self.windows("dies")
        made.say("One. Two.")
        self.wait(made)

    def test_the_script_for_powershell(self):
        self.assertNotIn('"', mouth.SCRIPT, "a double quote would end the command line")
        self.assertEqual((mouth.SCRIPT.count("LANGUAGE"), mouth.SCRIPT.count("REGIONS")), (1, 1))
        self.assertNotIn("$ruler.Volume", mouth.SCRIPT, "its loudness decides where a sentence ends")

    def test_linux_programs(self):
        found = lambda *names: mouth.Linux("es", says.Say("es"), lambda name: name if name in names else None)
        self.assertEqual(found("espeak-ng", "spd-say").command, ["espeak-ng", "-v", "es-419", "--stdin"])
        self.assertEqual(found("spd-say").silence, ["spd-say", "--cancel"])
        self.assertIn("espeak-ng", found().problem())
        self.assertEqual([one["name"] for one in found("espeak-ng").voices()], ["Mujer 1", "Mujer 2", "Hombre 1", "Hombre 2"])
        self.assertEqual((found("spd-say").voices(), found().voices()), ([], []))

    def test_linux_loudness_and_voice(self):
        for program, choice, more in (("espeak-ng", "system f2", ["-a", "40", "-v", "es-419+f2"]), ("espeak-ng", "system gone", ["-a", "40"]),
                                      ("spd-say", "system f2", ["--volume", "-60"])):
            made = mouth.Mouth("es", speaker=mouth.Linux("es", says.Say("es"), lambda name: name if name == program else None))
            with mock.patch.object(mouth.subprocess, "Popen") as run:
                made.speaker.begin("Uno.")
                self.assertEqual(run.call_args.args[0], made.speaker.command, "as always")
                made.loud(40)
                made.choose(choice)
                made.speaker.begin("Dos.")
                self.assertEqual(run.call_args.args[0], made.speaker.command + more)

    def test_linux_speaks_and_is_silent(self):
        speaker = mouth.Linux("en", SAY, lambda name: name)
        with tempfile.TemporaryDirectory() as room:
            note = Path(room, "note.txt")
            speaker.command = [sys.executable, "-c", f"import sys, time; open({str(note)!r}, 'ab').write(sys.stdin.buffer.read())"]
            made = mouth.Mouth(speaker=speaker)
            made.say("Sí. No.")
            self.wait(made)
            self.assertEqual(note.read_text(encoding="utf-8").split(), ["Sí.", "No."])
        speaker.command = [sys.executable, "-c", "import time; time.sleep(30)"]
        made.say("Hello.")
        while speaker.over():
            time.sleep(0.005)
        started = time.monotonic()
        made.hush()
        self.assertLess(time.monotonic() - started, 0.2)
        self.assertTrue(speaker.over())


class Better(unittest.TestCase):
    """The voices that their owner can fetch. The models are too large for a test, so everything here is a stand-in."""

    def setUp(self):
        room = tempfile.TemporaryDirectory()
        self.addCleanup(room.cleanup)
        self.folder = Path(room.name) / "voice"
        self.voices = better.Voices(self.folder, ("win32", "amd64"))
        *address, holds = self.voices.package
        self.voices.package = (*address, {name: (8, hashlib.sha256(bytes(8)).hexdigest()) for name in holds})
        self.packages, small = {}, {}
        for model, (name, _, _, files) in better.MODELS.items():
            made = Path(room.name, "made.tar.bz2")
            with tarfile.open(made, "w:bz2") as package:
                for one in (*files, "README.md", "../../evil.txt"):
                    entry = tarfile.TarInfo("some-folder/" + one)
                    entry.size = len(one)
                    package.addfile(entry, io.BytesIO(one.encode()))
            self.packages[model] = data = made.read_bytes()
            address = (name, 0, "") if name.endswith("/") else (name, len(data), hashlib.sha256(data).hexdigest())
            small[model] = *address, {one: (len(one), hashlib.sha256(one.encode()).hexdigest()) for one in files}
        patch = mock.patch.dict(better.MODELS, small)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(mouth.RUNNING.clear)

    def got(self, piece, ended, progress):
        piece.path.parent.mkdir(parents=True, exist_ok=True)
        if piece.holds:
            for path, size, _ in piece.kept:
                path.write_bytes(bytes(size))
        else:
            piece.path.write_bytes(self.packages[piece.path.parent.name] if piece.path.name == better.PACKAGE else piece.path.name.encode())
        progress(piece.size)

    def test_it_is_fetched_only_after_a_yes_and_only_what_is_needed_stays(self):
        with mock.patch.object(better, "Voices", return_value=self.voices), mock.patch.object(kit, "get", self.got):
            self.assertFalse(better.fetch(Silent(), self.folder, "en", threading.Event()))
            self.assertFalse(self.folder.exists() or self.voices.there)
            self.assertTrue(better.fetch(Silent(["yes"]), self.folder, "es", threading.Event()))
        self.assertTrue(self.voices.there)
        for model, (*_, files) in better.MODELS.items():
            self.assertEqual(sorted(path.name for path in (self.folder / model).iterdir()), sorted(files))
            self.assertIn("LICENSE", files)
        self.assertFalse(list(Path(self.folder).parent.rglob("evil.txt")))
        self.voices.remove()
        self.assertEqual((self.voices.there, self.voices.library.is_file()), (False, True), "hearing still has its library")

    def test_a_package_that_was_not_unpacked_yet_is_not_fetched_again(self):
        self.got(self.voices.shared(), None, lambda _: None)
        for piece in self.voices.pieces()[1:]:
            self.got(piece, None, lambda _: None)
        with mock.patch.object(kit, "get", side_effect=AssertionError("fetched")):
            self.voices.fetch(threading.Event(), None)
        self.assertTrue(self.voices.there)

    def test_nobody_waits_for_ever_for_a_download_that_went_wrong(self):
        with mock.patch.object(kit, "get", side_effect=RuntimeError("something new")):
            self.assertRaisesRegex(OSError, "something new", self.voices.fetch, threading.Event(), None)

    def test_the_real_address(self):
        for piece in better.Voices(self.folder, ("linux", "x86_64")).pieces()[1:]:
            self.assertRegex(piece.url, r"^https://(github\.com/k2-fsa/sherpa-onnx/releases/download/tts-models/[\w.-]+\.tar\.bz2"
                                        r"|huggingface\.co/csukuangfj/[\w.-]+/resolve/[0-9a-f]{40}/[\w.-]+)$", "never the newest state, which can change")
            self.assertEqual(len(piece.sha256), 64)

    def test_files_that_somebody_put_there_are_found_and_a_half_one_does_not_count(self):
        self.got(self.voices.shared(), None, lambda _: None)
        self.assertEqual(self.voices.some, [])
        for model, (*_, files) in better.MODELS.items():
            (self.folder / model).mkdir(parents=True)
            for name in files:
                (self.folder / model / name).write_bytes(name.encode())
        self.assertEqual((self.voices.some, self.voices.there), (["supertonic-3", "kokoro-1.0"], True))
        (self.folder / "kokoro-1.0" / "model.onnx").write_bytes(b"half")
        self.assertEqual((self.voices.some, [piece.path.parent.name for piece in self.voices.missing()]), (["supertonic-3"], ["kokoro-1.0"]))
        (self.folder / "kokoro-1.0" / "model.onnx").write_bytes(b"MODEL.onnx")
        self.assertEqual([len(self.voices.missing(thorough)) for thorough in (False, True)], [0, 1], "the size is right, and what is in it is not")
        (self.folder / "kokoro-1.0" / "model.onnx").unlink()
        with mock.patch.object(mouth, "Voices", return_value=self.voices):
            made = mouth.Mouth("en", folder=self.folder, speaker=Voice())
        self.assertEqual([one.only for one in made.speaker.better], [""], "then the ten speak English, too")

    def test_when_it_fails_the_voice_of_the_system_goes_on(self):
        usual, broken = Voice(), Voice()
        broken.problem = lambda: "it does not start"
        made = mouth.Mouth(speaker=mouth.Better(usual, [broken]))
        made.say("One. Two.")
        end = time.monotonic() + 5
        while made.busy and time.monotonic() < end:
            time.sleep(0.005)
        self.assertEqual((usual.said, broken.said), (["One.", "Two."], []))

    def both(self, usual=None, better=None):
        made = mouth.Mouth(speaker=mouth.Better(usual or Voice(), [better or Voice()]))
        made.speaker.usual.voices = lambda: [{"id": "system Zira", "name": "Zira"}]

        def said(choice):
            made.choose(choice)
            made.say(f"With {choice}.")
            end = time.monotonic() + 5
            while made.busy and time.monotonic() < end:
                time.sleep(0.005)
            return "usual" if made.speaker.now is made.speaker.usual else "better"
        return made, said

    def test_when_it_breaks_in_a_sentence_the_usual_voice_says_this_sentence(self):
        def dies():
            one = mouth.Natural("en", SAY, [sys.executable, "-c", POWERSHELL, "dies"])
            self.addCleanup(one.close)
            return one

        def waits(made):
            end = time.monotonic() + 10
            while made.busy and time.monotonic() < end:
                time.sleep(0.005)
            self.assertFalse(made.busy)
        usual = Voice()
        made, told = mouth.Mouth(speaker=mouth.Better(usual, [dies()])), []
        made.told = told.append
        made.say("One. Two. Three.")
        waits(made)
        self.assertEqual((usual.said, told), (["One.", "Two.", "Three."], ["One.", "Two.", "Three.", ""]))
        self.assertEqual(made.speaker.better, [], "it was tried twice")
        # It hangs: nothing comes any more, although the process is there.
        usual, stuck = Voice(), mouth.Natural("en", SAY, [sys.executable, "-c", POWERSHELL, "good"])
        self.addCleanup(stuck.close)
        made = mouth.Mouth(speaker=mouth.Better(usual, [stuck]))
        with mock.patch.object(mouth, "STUCK", -14.8):
            made.say("A long story.")
            time.sleep(0.05)
            mouth.STUCK = 5
            waits(made)
        self.assertEqual(usual.said, ["A long story."])

    def test_after_a_silence_nobody_says_the_sentence_again(self):
        for how in ("good", "deaf"):
            usual, natural = Voice(), mouth.Natural("en", SAY, [sys.executable, "-c", POWERSHELL, how])
            self.addCleanup(natural.close)
            made = mouth.Mouth(speaker=mouth.Better(usual, [natural]))
            made.say("A long story.")
            while not natural.number:
                time.sleep(0.005)
            time.sleep(0.05)
            started = time.monotonic()
            made.hush()
            self.assertLess(time.monotonic() - started, 0.2)
            time.sleep(0.1)
            self.assertEqual((usual.said, made.busy, made.speaker.failures), ([], False, 0), how)

    def test_the_sign_hears_what_a_better_voice_is_about_to_say(self):
        script = ("import sys\nprint('ready', flush=True)\nfor line in sys.stdin:\n    if line[0] == '&': shown = line.split()[1] == '1'\n"
                  "    if line[0].isdigit():\n        if shown: print('sound 22050 AAEC', flush=True)\n        print(line.split()[0], flush=True)")
        heard, natural = [], mouth.Natural("en", SAY, [sys.executable, "-c", script.replace("for line", "shown = 0\nfor line")])
        self.addCleanup(natural.close)
        made = mouth.Mouth(speaker=mouth.Better(Voice(), [natural]))
        for wanted in (None, lambda *sound: heard.append(sound), None):
            made.shows(wanted)
            made.say("One.")
            while made.busy:
                time.sleep(0.005)
        self.assertEqual((heard, natural.failed), ([(22050, "AAEC")], False))

    def test_both_languages_speak_with_one_process(self):
        with mock.patch.object(mouth, "Voices", return_value=self.voices), mock.patch.object(kit, "get", self.got):
            self.voices.fetch(threading.Event(), lambda _: None)
            english, spanish = (mouth.Mouth(lang, folder=self.folder, speaker=Voice()) for lang in ("en", "es"))
        natural = english.speaker.better[1]
        self.assertEqual((spanish.speaker.better, english.speaker.better[0].only), ([natural], "en"))
        self.addCleanup(natural.close)
        natural.command = [sys.executable, "-c", POWERSHELL, "good"]
        english.choose("better 2")
        spanish.choose("better 7")
        for made, choice, lang in ((english, "better 2", "en"), (spanish, "better 7", "es"), (english, "better 2", "en")):
            made.say("Paint.")
            while made.busy:
                time.sleep(0.005)
            self.assertEqual((natural.choice, natural.told["@"], natural.told["#"]), (choice, choice[-1], lang), "each has its own")
        process = natural.process
        spanish.close()
        self.assertIsNone(process.poll(), "the other one still speaks with it")
        english.close()
        self.assertIsNotNone(process.poll())

    def test_each_language_has_its_own_voice_and_only_the_one_that_is_needed_is_loaded(self):
        with mock.patch.object(mouth, "Voices", return_value=self.voices), mock.patch.object(kit, "get", self.got):
            self.voices.fetch(threading.Event(), lambda _: None)
            english, spanish = (mouth.Mouth(lang, folder=self.folder, speaker=Voice()) for lang in ("en", "es"))
        breeze, ten = english.speaker.better
        english.speaker.usual.voices = spanish.speaker.usual.voices = list
        for one in (breeze, ten):
            self.addCleanup(one.close)
            one.command = [sys.executable, "-c", POWERSHELL, "good"]

        def says(made, text):
            made.say(text)
            while made.busy:
                time.sleep(0.005)
            return made.speaker.now
        self.assertIs(says(english, "I closed the window."), breeze)
        self.assertIsNone(ten.process, "nobody needs it yet")
        self.assertIs(says(english, "Cerré la ventana de la cocina."), ten, "Breeze speaks no Spanish")
        self.assertEqual((ten.told["#"], ten.told["@"]), ("es", ""))
        self.assertIs(says(spanish, "Cerré la ventana."), ten)
        self.assertIsNone(breeze.process.poll(), "the next sentence may be English again")
        with mock.patch.object(mouth.Better, "IDLE", 0):
            says(spanish, "Listo, ya está.")
        self.assertIsNone(breeze.process, "nobody needed it for a long time")
        english.choose("better 3")
        self.assertIs(says(english, "I closed the window."), ten)
        self.assertEqual([one["id"] for made in (english, spanish) for one in made.voices()],
                         ["better breeze", *(f"better {number}" for number in range(10)) , *(f"better {number}" for number in range(10))])
        self.assertEqual([better.usual(lang, [one["id"] for one in made.voices()]) for lang, made in (("en", english), ("es", spanish))],
                         ["better breeze", "better 4"])

    def test_a_voice_of_the_system_can_be_chosen_although_the_better_ones_are_there(self):
        made, said = self.both()
        usual, [natural] = made.speaker.usual, made.speaker.better
        made.loud(30)
        self.assertEqual([said(choice) for choice in ("", "better 3", "system Zira", "system gone", "system Zira", "")],
                         ["better", "better", "usual", "better", "usual", "better"])
        self.assertEqual((usual.said, len(natural.said)), (["With system Zira."] * 2, 4))
        self.assertEqual([(one.loud, one.choice) for one in (usual, natural)], [(30, "")] * 2, "both know it, whoever speaks next")

    def test_a_voice_of_the_system_that_is_gone_starts_its_program_only_once(self):
        usual = mouth.Windows("en", SAY, [sys.executable, "-c", POWERSHELL, "many"])
        natural = Voice(takes=0)
        made = mouth.Mouth(speaker=mouth.Better(usual, [natural]))
        self.addCleanup(made.close)
        made.choose("system Microsoft Gone")
        with mock.patch.object(mouth.subprocess, "Popen", wraps=mouth.subprocess.Popen) as run:
            for _ in range(3):
                made.say("One. Two.")
                end = time.monotonic() + 5
                while made.busy and time.monotonic() < end:
                    time.sleep(0.005)
        self.assertEqual((run.call_count, usual.process, len(natural.said)), (1, None, 6))
        made.choose("system Microsoft Hazel")
        self.assertEqual((made.ready(), made.speaker.now), ("", usual))

    def test_a_sentence_ends_with_the_voice_it_began_with(self):
        made, _ = self.both(better=Voice(takes=30))
        [natural] = made.speaker.better
        made.say("One. Two.")
        while not natural.said:
            time.sleep(0.005)
        made.choose("system Zira")
        made.say("Three.")
        self.assertEqual((made.speaker.now, natural.cuts), (natural, 0))
        started = time.monotonic()
        made.hush()
        self.assertEqual((natural.cuts > 0, made.speaker.over()), (True, True))
        self.assertLess(time.monotonic() - started, 0.2)

    def test_its_voices_come_after_those_of_the_system_and_only_when_they_can_speak(self):
        made, said = self.both()
        found = made.voices()
        self.assertEqual([one["id"] for one in found], ["system Zira", *(f"better {number}" for number in range(10))])
        self.assertEqual((found[1]["name"], found[5]["name"], found[-1]["name"]), ("Natural, woman 1", "Natural, woman 5", "Natural, man 5"))
        made.speaker.better[0].problem = lambda: "it does not start"
        self.assertEqual(said("better 3"), "usual")
        self.assertEqual(len(made.voices()), 1)

    def test_the_next_mouth_finds_what_was_fetched_during_a_call(self):
        with mock.patch.object(mouth, "Voices", return_value=self.voices), mock.patch.object(kit, "get", self.got):
            before = mouth.Mouth(folder=self.folder, speaker=Voice())
            self.voices.fetch(threading.Event(), lambda _: None)
            before.close()
            made = mouth.Mouth(folder=self.folder, speaker=Voice())
        self.assertEqual((before.voices(), type(made.speaker), made.speaker.better[0].kind), ([], mouth.Better, "better "))

    def serve(self, *lines, plays=0.03, makes=0.0, to="", asked=None, breaks="", airy="* 0"):
        """What it answers. A number among the lines is a pause. `asked` gets of each piece its text, voice, speed and language when it is made, and
        the loudest sample when it is played. `breaks`: the text at which it breaks."""
        told, played, asked = [], [], [] if asked is None else asked
        self.gaps, before = [], [time.monotonic()]          # how long it was silent before each piece

        class Pretended:
            def make(self, text, lang, voice, speed, rest):
                asked.append((text, voice, round(speed, 2), lang))
                time.sleep(makes)
                if text == breaks:
                    raise OSError("out of memory")
                return array("h", [9000] * 800), 8000

            def play(pretended, blocks, rate, wanted):
                samples = array("h", b"".join(block.tobytes() for block in blocks))
                self.gaps.append(time.monotonic() - before[0])
                asked.append(max(samples))
                end = time.monotonic() + plays
                while time.monotonic() < end and wanted():
                    time.sleep(0.002)
                before[0] = time.monotonic()
                played.append(wanted())

        def come():
            for line in (airy, *lines):
                if isinstance(line, float):
                    time.sleep(line)
                else:
                    yield line + "\n"
        speaker.serve(Pretended(), Pretended(), come(), told.append, to)
        return told, played

    def test_it_answers_as_the_script_for_windows_does(self):
        self.assertEqual(self.serve("1 One.", "2 Two."), (["1", "2"], [True, True]))
        for how in ({"plays": 30.0}, {"makes": 1.0}):
            told, _ = self.serve("1 One.", 0.05, "-", "2 Two.", 0.05, "-", **how)
            self.assertEqual(told, ["1", "2"], how)

    def test_its_voice_its_loudness_its_speed_and_its_language(self):
        asked = []
        self.serve("1 One.", 0.1, "% 50", "@ 3", "# es", "2 Dos.", 0.1, "@ 10", "% 0", "~ 1", "3 Tres.", 0.1, "@ 9", "% 100", "~ 0", "# en",
                   "4 Four.", 0.1, "@ ", "5 Five.", asked=asked)
        self.assertEqual(asked, [("One.", 4, 1, "en"), 9000, ("Dos.", 3, 1, "es"), 2134, ("Tres.", 4, 1.12, "es"), 0,
                                 ("Four.", 9, 1, "en"), 9000, ("Five.", 4, 1, "en"), 9000])

    def test_the_sound_is_told_before_it_is_heard_to_whoever_asks_for_it(self):
        told, _ = self.serve("1 One.", 0.1, "& 1", "2 Two.", 0.1, "& 0", "3 Three.")
        self.assertEqual([line.split()[:2] for line in told], [["1"], ["sound", "8000"], ["2"], ["3"]])
        self.assertEqual(array("h", base64.b64decode(told[1].split()[2])).tolist(), [9000] * 800)

    def test_the_next_sentence_is_made_while_the_one_before_is_spoken(self):
        asked = []
        told, _ = self.serve("1 One.", "+ Two.", "+ Two.", 0.5, "2 Two.", makes=0.2, plays=0.28, asked=asked)
        self.assertEqual((told, [one[0] for one in asked if type(one) is tuple]), (["1", "2"], ["One.", "Two."]), "and only once")
        self.assertLess(self.gaps[1], 0.1)
        asked.clear()
        self.serve("1 One.", "+ Two.", "@ 3", 0.3, "2 Two.", makes=0.01, asked=asked)
        self.assertEqual([one for one in asked if type(one) is tuple][-1], ("Two.", 3, 1, "en"), "the owner has chosen another voice since")

    def test_nothing_that_was_made_early_is_spoken_after_a_silence(self):
        asked = []
        told, played = self.serve("1 One.", "+ Two.", 0.1, "-", "2 New.", makes=0.02, plays=0.5, asked=asked)
        self.assertEqual((told, played), (["1", "2"], [False, True]))
        self.assertEqual([one[0] for one in asked if type(one) is tuple], ["One.", "Two.", "New."])

    def test_the_first_word_of_a_long_sentence_does_not_wait_for_the_last(self):
        text = ("I opened the settings of the sound and looked at the microphone, which was muted, so I switched it on, and now the level moves "
                "when you speak (as it should).")
        parts = speaker.pieces(text)
        self.assertEqual((" ".join(parts), len(parts)), (text, 3))
        self.assertTrue(all(speaker.LEAST <= len(part) <= speaker.PIECE for part in parts), parts)
        self.assertEqual(speaker.pieces(text, speaker.FIRST)[0], "I opened the settings of the sound,", "somebody waits for the first one")
        self.assertEqual(speaker.pieces("Okay, I found three invoices from Marta, and the last one is hers.", speaker.FIRST),
                         ["Okay, I found three invoices from Marta,", "and the last one is hers."])
        for whole in ("One, two, three.", "A sentence without a place where anybody would breathe goes on until it has said all that there is.",
                      "It is 3,5 and not 4."):
            self.assertEqual(speaker.pieces(whole), [whole])
        told, played = self.serve("1 " + text, makes=0.2, plays=0.3)
        self.assertEqual((told, played), (["1"], [True] * 3))
        self.assertLess(self.gaps[0], 0.35)
        self.assertLess(self.gaps[1], 0.1, "no hole between the pieces")
        _, played = self.serve("1 " + text, 0.35, "-", makes=0.1, plays=0.2)
        self.assertEqual(played, [True, False])

    def test_a_voice_that_breaks_says_so_and_ends(self):
        for lines in (("1 One.", "+ Two.", 0.3, "2 Two."), ("1 Two.",)):
            with self.assertRaisesRegex(RuntimeError, "out of memory"):
                self.serve(*lines, breaks="Two.")

    def test_softer_is_as_with_windows(self):
        """Measured with its own voices: at 75, 50, 25 and 10 of 100 the loudest sample of 31000 was one of these."""
        for percent, loudest in ((75, 15095), (50, 7351), (25, 3579), (10, 2324)):
            self.assertAlmostEqual(speaker.softer(array("h", [31000]), percent)[0] / loudest, 1, delta=0.01)

    def test_into_a_file_nothing_is_played(self):
        path = str(self.folder.parent / "said.wav")
        told, played = self.serve("1 One.", to=path)
        self.assertEqual((told[0].split()[:2], played, Path(path).stat().st_size), (["1", "0.10"], [], 44 + 1600))

    def test_the_end_of_a_sentence_is_not_long(self):
        samples = speaker.trimmed(array("h", [9000] * 100 + [3] * 8000), 8000)
        self.assertEqual(len(samples), 100 + round(speaker.REST * 8000))
        late = speaker.trimmed(array("h", [3] * 4000 + [9000] * 100 + [3] * 8000), 8000)
        self.assertEqual(len(late), round((speaker.BEFORE + speaker.REST) * 8000) + 100, "the first word does not wait either")
        broken = speaker.trimmed(array("h", [9000] * 8000), 8000)
        self.assertEqual((len(broken), broken[7999], max(broken[8000:])), (8000 + round(speaker.REST * 8000), 0, 0), "it neither clicks nor hurries")
        self.assertEqual((broken[7900], len(speaker.trimmed(array("h", [0] * 50), 8000))), (9000, round(speaker.REST * 8000)))

    def test_a_take_that_breaks_off_is_made_once_more(self):
        wave = [round(9000 * math.sin(at / 20)) for at in range(22050)]
        fades = array("h", [round(one * math.exp(-at / 400)) for at, one in enumerate(wave)])
        ends = array("h", [0] * 2000 + wave[:8000]) + fades + array("h", [0] * 4000)
        cut = array("h", [0] * 2000 + wave[:15000] + [0] * 6000)
        self.assertEqual([speaker.broken_off(one, 22050) for one in (ends, cut, array("h", [0] * 5000), array("h"))], [False, True, False, False])
        for takes, text, calls in (([cut, ends], "Es de Marta.", 2), ([cut, cut, ends], "Es de Marta.", 2), ([ends], "Es de Marta.", 1),
                                   ([cut, ends], "Stop it, not that.", 1)):
            takes, made = iter(takes), []
            voice = speaker.Supertonic.__new__(speaker.Supertonic)
            voice.steps, voice.sound = speaker.STEPS, lambda text, wish: (made.append(wish.speed), (next(takes), 22050))[1]
            self.assertEqual((max(voice.make("👍 …", "es")[0]), made), (0, []), "the model would make a noise of it")
            samples, rate = voice.make(text, "es")
            self.assertEqual((made, rate), ([1.0] * calls, 22050))
        self.assertAlmostEqual(len(samples) / (15000 + 22050 * (speaker.BEFORE + speaker.REST)), 1 / 1.26, delta=0.03)

    def test_faster_keeps_the_pitch_and_everything_in_its_place(self):
        rate, tones = 22050, (220, 330, 440, 550)
        sound = array("h", [round(9000 * math.sin(2 * math.pi * tone * at / rate)) for tone in tones for at in range(rate // 2)])
        for by in (0.8, 1.26, 1.9):
            made = speaker.hurried(sound, rate, by)
            self.assertAlmostEqual(len(sound) / len(made), by, delta=0.04 * by)
            for number, tone in enumerate(tones):
                middle = round((number + 0.5) * rate / 2 / by)
                part = made[middle - 1500:middle + 1500]
                crossings = sum(a < 0 <= b for a, b in zip(part, part[1:]))
                self.assertAlmostEqual(crossings / (3000 / rate), tone, delta=12)
        self.assertIs(speaker.hurried(sound, rate, 1.0), sound)

    def test_airy_is_brighter_with_a_small_room(self):
        for rate in (24000, 44100):
            loud = {}
            for tone in (300, 9000):
                sound = array("h", [round(6000 * math.sin(2 * math.pi * tone * at / rate)) for at in range(rate)])
                air = speaker.Air(rate, 90)
                blocks = list(air.blocks(sound))
                self.assertEqual((sum(map(len, blocks)), len(blocks[0])), (rate, rate // 4), "it is as long as before, and the first part is short")
                part = blocks[1]
                loud[tone] = 20 * math.log10(math.sqrt(sum(one * one for one in part) / len(part)) / (6000 / math.sqrt(2)))
            self.assertAlmostEqual(loud[300], 0, delta=0.3)
            self.assertAlmostEqual(loud[9000], 7.9, delta=0.8)
        first = list(speaker.Air(8000, 90).blocks(array("h", [10000] + [0] * 3999)))
        self.assertGreater(max(map(abs, first[0][100:1500])), 5, "it still sounds in the room")
        self.assertEqual(max(map(abs, first[-1][-1900:])), 0, "but not for long")
        both, loudest = speaker.Air(8000, 90), array("h", [32767, -32767] * 2000)
        self.assertEqual(max(max(block) for block in both.blocks(loudest)), 32767, "too loud is cut, and does not turn around")

    def test_breeze_is_a_blend_of_two_voices(self):
        self.folder.mkdir()
        voices = array("f", bytes(4 * 54 * speaker.STYLE))
        for number, value in ((3, 1.0), (6, 2.0), (45, 9.0), (46, 5.0)):
            voices[number * speaker.STYLE:(number + 1) * speaker.STYLE] = array("f", [value]) * speaker.STYLE
        (self.folder / "voices.bin").write_bytes(voices.tobytes())
        for _ in range(2):
            speaker.blend(str(self.folder))
        made = array("f", (self.folder / speaker.BREEZE).read_bytes())
        self.assertEqual(len(made), len(voices))
        self.assertEqual([round(made[number * speaker.STYLE + 7], 4) for number in (3, 6, 45, 46)], [1.0, 2.0, 1.45, 5.0])

    def test_the_structures_are_as_large_as_in_c(self):
        """Counted by hand from c-api.h of version 2.0.4, for 64 bits."""
        self.assertEqual([ctypes.sizeof(one) for one in (speaker.Model, speaker.Speaking, speaker.Wish)],
                         [56 + 16 + 56 + 64 + 48 + 64 + 64 + 56, 456, 104])


class English(unittest.TestCase):
    """Sounds for words that the list of the English voice does not have. The list here is a small one, written like the real one."""

    LIST = {"kokoro": "kˈOkəɹO", "a": "A", "invoice": "ˈɪnvˌYs", "email": "ˈimˌAl", "rename": "ɹinˈAm", "download": "dˈWnlˌOd", "git": "ɡˈɪt",
            "hub": "hˈʌb", "box": "bˈɑks", "drop": "dɹˈɑp", "mail": "mˈAl", "wi-fi": "wˈIfˌI", "tag": "tˈæɡ", "reply": "ɹəplˈI", "visit": "vˈɪzɪt",
            "the": "ði", "to": "tu", "it": "ɪt", "end": "ˈɛnd", "i": "ˈI", "read": "ɹˈid", "close": "klˈOs", "this": "ðɪs", "us": "ˌʌs",
            "window": "wˈɪndO", "too": "tˈu", "page": "pˈAʤ", "shall": "ʃˌæl", "and": "ænd", "file": "fˈIl", "is": "ɪz", "that": "ðæt",
            "nasa": "nˈæsə", "open": "ˈOpᵊn", "phone": "fˈOn", "an": "æn", "stop": "stˈɑp"}

    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as room:
            path = Path(room, "list.txt")
            path.write_text("".join(f"{word} {' '.join(sounds)}\n" for word, sounds in cls.LIST.items()), encoding="utf-8", newline="\n")
            cls.sounds = english.Sounds(path)

    def test_no_word_is_left_out(self):
        for word, sounds in {
                "invoices": "ˈɪnvˌYsᵻz", "emails": "ˈimˌAlz", "renamed": "ɹinˈAmd", "downloads": "dˈWnlˌOdz", "tagged": "tˈæɡd", "replies": "ɹəplˈIz",
                "visited": "vˈɪzɪɾᵻd", "that's": "ðæts", "stops": "stˈɑps",                                         # with an ending
                "github": "ɡˈɪthˌʌb", "GitHub": "ɡˈɪthˌʌb", "Dropbox": "dɹˈɑpbˌɑks", "gmail": "ʤˈimˌAl", "iPhone": "ˈIfˌOn", "wifi": "wˈIfˌI",
                "OpenAI": "ˈOpᵊnˌAˌI",                                                                              # two words
                "pdf": "pˌidˌiˈɛf", "PDFs": "pˌidˌiˈɛfs", "URL": "jˌuˌɑɹˈɛl", "url": "jˌuˌɑɹˈɛl", "US": "jˌuˈɛs", "NASA": "nˈæsə",      # letters
                "Spotify": "spˈɑɾəfˌI", "Figma": "fˈiɡmə", "Zorbing": "zˈɔɹbɪŋ",                                    # rules
                "Marta": "mˈɑɹtə", "Marta's": "mˈɑɹtəz", "Facturas": "fɑktˈuɹɑs", "Muñoz": "munjˈOs", "Lucía": "lusˈiə"}.items():        # Spanish
            self.assertEqual(self.sounds.word(word), sounds, word)

    def test_words_that_are_said_in_two_ways(self):
        for text, sounds in {
                "I read the end.": "ˌI ɹˈɛd ði ˈɛnd.", "Shall I read this page?": "ʃˌæl ˌI ɹˈid ðɪs pˈAʤ?", "Close the window.": "klˈOz ðə wˈɪndO.",
                "This is too close.": "ðɪs ɪz tˈu klˈOs.", "Stop it, too – a file": "stˈɑp ɪt, tˈu — ɐ fˈIl"}.items():
            self.assertEqual(self.sounds.said(text), sounds)

    def test_whatever_comes_it_says_something_that_the_voice_knows(self):
        known = set("ˈˌ" + english.VOWELS + "bdfhjklmnpstvwzðŋɡɹɾʃʒʤʧθ")
        chance = random.Random(7)
        for _ in range(1500):
            word = "".join(chance.choice("aaeeiioouybcdfghjklmnpqrstvwxyzáéñ") for _ in range(chance.randrange(1, 12)))
            word = chance.choice((str, str.title, str.upper))(word)
            sounds = self.sounds.word(word)
            self.assertTrue(sounds and set(sounds) <= known, (word, sounds))


class Sentences(unittest.TestCase):
    def test_both_languages_say_the_same_things(self):
        fields = lambda text: sorted(name for _, name, _, _ in string.Formatter().parse(text) if name)
        for name, (english, spanish) in says.SENTENCES.items():
            with self.subTest(name):
                self.assertEqual(fields(english), fields(spanish))
                self.assertNotEqual(english, spanish)


if __name__ == "__main__":
    unittest.main()
