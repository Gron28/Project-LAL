"""Choosing a model in the window of the call: what is offered, the switch between the two computers, and what is kept for the next call. Claude is in
test_claude.py."""
import pathlib
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air import claude, far, models                                 # noqa: E402
from air.brain import Brain, NotReady                               # noqa: E402
from air.call import Call                                           # noqa: E402
from air.ease import Habits                                         # noqa: E402
from air.far import Both, Tunnel, brain_for                         # noqa: E402
from air.localmodel import Settings                                 # noqa: E402
from air.speech import Speech                                       # noqa: E402
from air.store import Store                                         # noqa: E402
from air.voice.better import BREEZE, TEN_VOICES, natural             # noqa: E402
from air.voice.says import Say                                      # noqa: E402


LISTED = "big\tNorthCUA-Mini 35B\nfable\tFable 9B\nnot a line of the list\n"


def tunnel(**more):
    return Tunnel("me@big-pc", "", 11436, 11500, program="~/models.sh", **more)


class There(unittest.TestCase):
    def ran(self, text="", code=0):
        done = types.SimpleNamespace(returncode=code, stdout=text)
        return mock.patch.object(far.subprocess, "run", return_value=done)

    def test_the_list_and_the_start_are_words_for_the_program_of_the_owner(self):
        with self.ran(LISTED) as run, mock.patch.object(far.shutil, "which", return_value="ssh"):
            self.assertEqual(tunnel().models(), [("big", "NorthCUA-Mini 35B"), ("fable", "Fable 9B")])
            self.assertEqual(run.call_args[0][0][-4:], ["--", "me@big-pc", "~/models.sh", "list"])
            tunnel().begin("big")
            self.assertEqual(run.call_args[0][0][-3:], ["start", "big", str(far.MINUTES)])

    def test_nothing_else_reaches_the_shell_there(self):
        with self.ran() as run, mock.patch.object(far.shutil, "which", return_value="ssh"):
            for name in ("big; rm x", "$(x)", "-x", "", "a b"):
                with self.assertRaises(OSError):
                    tunnel().begin(name)
            line = tunnel()
            line.program = "x; y"
            with self.assertRaises(OSError):
                line.models()
            run.assert_not_called()

    def test_a_program_that_fails_is_an_error_with_its_words(self):
        with self.ran("the card is in use", 1), mock.patch.object(far.shutil, "which", return_value="ssh"):
            with self.assertRaisesRegex(OSError, "the card is in use"):
                tunnel().begin("big")


class Switch(unittest.TestCase):
    def setUp(self):
        self.both = Both(Settings("http://127.0.0.1:1", "small"), Settings("http://127.0.0.1:2", ""), tunnel=mock.Mock(program="x", here=2))

    def test_the_other_computer_is_used_only_when_it_is_wanted(self):
        self.both.wanted = False
        with mock.patch.object(self.both, "_there", return_value=True):
            self.both._look()
            self.assertFalse(self.both.away)
            self.both.take("big")
            with mock.patch.object(far, "_answers", return_value=True):
                self.both._look()
        self.assertTrue(self.both.away)
        self.assertEqual(self.both.settings.mind, "big")
        self.both.take("", "other")
        self.assertFalse(self.both.away or self.both.wanted)
        self.assertEqual((self.both.settings.mind, self.both.port), ("other", 1))

    def test_a_model_that_does_not_start_changes_nothing(self):
        self.both.wanted = False
        self.both.tunnel.begin.side_effect = OSError("no")
        with self.assertRaises(OSError):
            self.both.take("big")
        self.assertFalse(self.both.wanted)
        self.assertEqual(self.both.settings.mind, "small")

    def test_one_that_ended_there_is_started_again_once(self):
        self.both.far.mind, begun = "big", threading.Event()
        self.both.tunnel.begin.side_effect = lambda name: begun.set()
        with mock.patch.object(self.both, "_there", return_value=False), mock.patch.object(far, "_answers", return_value=True):
            self.both._look()
            self.assertTrue(begun.wait(2))
            time.sleep(0.05)
            self.both._look()
        self.assertEqual(self.both.tunnel.begin.call_count, 1)


class Offered(unittest.TestCase):
    def offered(self, brain, able, names=("blind", "small", "seer"), problem=None, url="http://127.0.0.1:1", ollama="ollama", claudes=""):
        store = {"url": url, "auto": "no", "quick": "no"}
        with mock.patch.object(Brain, "installed", return_value=list(names), side_effect=problem), \
                mock.patch.object(Brain, "about", lambda _, name: able[name]), mock.patch.object(models, "ollama", return_value=ollama), \
                mock.patch.object(claude, "program", return_value=claudes):
            first, *rest = models.offered(store, brain, Speech(lang="en"))
        self.assertEqual((first["id"], first["on"]), ("auto", False))
        return rest

    def test_both_computers_with_the_one_in_use(self):
        both = Both(Settings("http://127.0.0.1:1", "small"), Settings("http://127.0.0.1:2", "fable"), tunnel=tunnel())
        able = {"blind": {"completion"}, "small": {"completion", "vision"}, "seer": {"completion", "vision"}}
        with mock.patch.object(Tunnel, "models", return_value=[("big", "Big 35B"), ("fable", "Fable 9B")]):
            _, *found = self.offered(both, able)
            self.assertEqual([one["id"] for one in found], ["near seer", "near small", "near blind", "far big", "far fable"])
            self.assertEqual([one["id"] for one in found if one["on"]], ["far fable"])
            self.assertIn("cannot see", found[2]["name"])
            both.wanted = False
            self.assertEqual([one["id"] for one in self.offered(both, able) if one["on"]], ["near small"])
            both.online = claude.Claude("opus")
            self.assertEqual([one["id"] for one in self.offered(both, able, claudes="claude") if one["on"]], ["claude opus"])

    def test_how_much_of_the_memory_each_takes(self):
        """For the ring of the settings. Nothing is told when the server or the computer does not tell it."""
        brain, able = Brain(Settings("http://127.0.0.1:1", "small")), dict.fromkeys(("blind", "small", "seer"), {"vision"})
        brain.sizes = {"seer": int(3.2 * 2**30), "small": 0}
        for whole, told in ((int(15.5 * 2**30), {"near seer": [3.2, 16]}), (0, {})):
            with mock.patch.object(models, "room", return_value=whole), mock.patch.object(models, "near", return_value=brain):
                self.assertEqual({one["id"]: one["memory"] for one in self.offered(brain, able) if "memory" in one}, told)

    def test_the_other_computer_is_off(self):
        both = Both(Settings("http://127.0.0.1:1", "small"), Settings("http://127.0.0.1:2"), tunnel=tunnel())
        with mock.patch.object(Tunnel, "models", side_effect=OSError):
            last = self.offered(both, dict.fromkeys(("blind", "small", "seer"), {"vision"}))[-1]
        self.assertEqual((last["id"], last["group"]), ("", "On big-pc"))

    def test_what_is_missing_stands_there_as_a_sentence(self):
        brain, usual = Brain(Settings("http://127.0.0.1:1", "small")), models.USUAL
        for how, words in (({"problem": NotReady("It does not answer.\nDo this."), "url": usual, "ollama": ""}, "They need Ollama: ollama.com/download"),
                           ({"problem": NotReady("It does not answer.\nDo this.")}, "It does not answer."), ({"names": ()}, "ollama pull")):
            no_claude, last = self.offered(brain, {}, **how)
            self.assertEqual((no_claude["id"], last["id"], last["group"]), ("", "", "On this computer"))
            self.assertIn("claude.com/claude-code", no_claude["name"])
            self.assertIn(words, last["name"])
            self.assertNotIn("Do this", last["name"])


class Voice(unittest.TestCase):
    KNOWN = [{"id": "system Microsoft Zira Desktop", "name": "Zira"}, {"id": "better 0", "name": "Ana"}]

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.habits = Habits(pathlib.Path(folder.name))

    def spoken(self, voices=(), size=0, lang="en"):
        return models.spoken(self.habits, lang, list(voices), size, Speech(lang=lang))

    def test_whether_how_loud_and_how_fast(self):
        self.habits.set("loud", 60)
        self.habits.set("speed", -2)
        speaks, loud, pace = self.spoken()
        self.assertEqual({one["group"] for one in (speaks, loud, pace)}, {"Voice"})
        self.assertEqual((speaks["id"], speaks["on"], speaks.get("kind")), ("speaks", True, None))
        self.assertEqual([loud[key] for key in ("id", "kind", "value", "least", "most", "step", "unit")], ["loud", "range", 60, 10, 100, 10, "%"])
        self.assertEqual([pace[key] for key in ("id", "kind", "value", "least", "most", "step", "unit")], ["pace", "range", -2, -4, 4, 1, ""])
        self.habits.set("voice", "no")
        self.assertFalse(self.spoken()[0]["on"])

    def test_the_voices_of_the_language_with_the_usual_one_first(self):
        found = self.spoken(self.KNOWN)[3:]
        self.assertEqual([(one["id"], one["name"], one["on"]) for one in found], [
            ("voice ", "Usual", True), ("voice system Microsoft Zira Desktop", "Zira", False), ("voice better 0", "Ana", False)])
        self.assertEqual({one["under"] for one in found}, {"Voice"})
        self.habits.set("voice en", "better 0")
        self.assertEqual([one["id"] for one in self.spoken(self.KNOWN)[3:] if one["on"]], ["voice better 0"])
        self.assertEqual([one["id"] for one in self.spoken(self.KNOWN, lang="es")[3:] if one["on"]], ["voice "], "each language has its own")
        self.habits.set("voice en", "system Gone")
        self.assertEqual([one["id"] for one in self.spoken(self.KNOWN)[3:] if one["on"]], ["voice "])

    def test_with_the_better_voices_the_usual_one_is_still_that_of_the_system(self):
        known = [*self.KNOWN[:1], *natural("en", Say("en"))]
        on = lambda: [one["id"] for one in self.spoken(known)[3:] if one["on"]]
        self.assertEqual(on(), ["voice better breeze"], "it speaks when nothing was chosen")
        for chosen, marked in (("system ", "voice system "), ("system Gone", "voice system "), ("better 2", "voice better 2"),
                               ("system Microsoft Zira Desktop", "voice system Microsoft Zira Desktop")):
            self.habits.set("voice en", chosen)
            self.assertEqual(on(), [marked])
        self.assertEqual([one["name"] for one in self.spoken(known)[4:8]], ["Usual", "Zira", "Breeze", "Natural, woman 1"])
        for lang, here, first in (("es", (TEN_VOICES, BREEZE), "voice better 4"), ("en", (TEN_VOICES,), "voice better 4"),
                                  ("en", (BREEZE,), "voice better breeze")):
            self.habits.set(f"voice {lang}", "")
            found = self.spoken(natural(lang, Say(lang), here), lang=lang)
            self.assertEqual([one["id"] for one in found[3:] if one["on"]], [first])
            self.assertEqual("voice better breeze" in [one["id"] for one in found], lang == "en" and BREEZE in here)

    def test_how_airy_only_with_the_better_voices(self):
        self.assertEqual([one["id"] for one in self.spoken(self.KNOWN)[:4]], ["speaks", "loud", "pace", "voice "])
        airy = self.spoken(natural("es", Say("es")), lang="es")[3]
        self.assertEqual([airy[key] for key in ("id", "name", "kind", "value", "least", "most", "step", "unit")],
                         ["airy", "Más aire", "range", 90, 0, 90, 30, "%"])
        self.habits.set("airy", 30)
        self.assertEqual(self.spoken(natural("en", Say("en")))[3]["value"], 30)

    def test_while_they_are_fetched_the_entry_stops_it(self):
        last = models.spoken(self.habits, "es", self.KNOWN, 0, Speech(lang="es"), "Descargando la voz: 50 de 129 MB")[-1]
        self.assertEqual((last["id"], last["name"]), ("voices stop", "Descargando la voz: 50 de 129 MB – detener"))

    def test_more_voices_with_their_size(self):
        last = self.spoken(self.KNOWN, size=129, lang="es")[-1]
        self.assertEqual((last["id"], last["under"], last["name"]), ("voices", "Voz", "Descargar voces mejores (129 MB)…"))
        self.assertEqual([one["id"] for one in self.spoken(size=129)][3:], ["voices"], "nobody could tell the others")


class InTheCall(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.store = Store(pathlib.Path(self.folder.name))
        self.call = Call(self.store, threading.Event(), mock.Mock())
        self.addCleanup(lambda: self.call.log.close() if hasattr(self.call.log, "close") else None)
        self.call.rest = ("ready", "")

    def agent(self, brain, reason=""):
        """`reason`: why the talk cannot use the model."""
        self.call.agent = types.SimpleNamespace(brain=brain, conversation=types.SimpleNamespace(prepare=lambda: reason))
        return brain

    def test_a_model_on_this_computer_is_kept_for_the_next_call(self):
        brain = self.agent(Brain(Settings("http://127.0.0.1:1", "small")))
        brain.online = claude.Claude("sonnet")
        with mock.patch.object(Brain, "warm") as warm:
            self.call._choose_model("near seer")
        warm.assert_called_once_with()
        self.assertEqual((brain.online, brain.settings.mind, self.store["mind"], self.store["online_mind"]), (None, "seer", "seer", ""))
        self.assertEqual(self.call.rest, ("ready", "Now I think with seer."))
        again = brain_for(Store(self.store.home), threading.Event())
        self.assertEqual((again.online, again.settings.mind), (None, "seer"))

    def test_the_other_computer_and_back(self):
        self.store.set("far_port", "2")
        self.store.set("far_ssh", "me@big-pc")
        self.agent(brain_for(self.store, threading.Event()))
        with mock.patch.object(Tunnel, "begin") as begin, mock.patch.object(Brain, "warm", lambda one: setattr(one, "away", one.wanted)):
            self.call._choose_model("far big")
            begin.assert_called_once_with("big")
            self.assertEqual((self.store["far_mind"], self.store["far_on"], self.store["online_mind"]), ("big", "yes", ""))
            self.assertTrue(brain_for(self.store, threading.Event()).wanted)
            self.call._choose_model("near seer")
        self.assertEqual((self.store["mind"], self.store["far_on"]), ("seer", "no"))
        self.assertFalse(brain_for(self.store, threading.Event()).wanted)

    def test_one_that_does_not_start_is_told_and_not_kept(self):
        self.store.set("far_port", "2")
        self.store.set("far_ssh", "me@big-pc")
        self.store.set("far_on", "no")
        brain = self.agent(brain_for(self.store, threading.Event()))
        for how in (OSError("no room"), None):          # it does not start at all, or starts and does not answer
            with mock.patch.object(Tunnel, "begin", side_effect=how), mock.patch.object(Brain, "warm"):
                self.call._choose_model("far big")
            self.assertEqual(self.call.rest[1], "big did not start, so I stay with Claude Sonnet.")
            self.assertEqual((self.store["far_on"], brain.wanted, brain.online.name), ("no", False, "sonnet"))

    def test_one_that_is_missing_or_sees_nothing_is_told_and_the_one_before_stays(self):
        brain = self.agent(Brain(Settings("http://127.0.0.1:1", "small")))
        self.store.set("mind", "small")
        self.store.set("online_mind", "")
        with mock.patch.object(Brain, "warm", side_effect=NotReady(Speech(lang="en")("model missing", name="seer", others="small"))):
            self.call._choose_model("near seer")
        self.assertRegex(self.call.rest[1], "seer is not installed. Get it with: ollama pull seer\nInstalled now: small. I stay with small.")
        self.agent(brain, "It cannot see pictures.")
        with mock.patch.object(Brain, "warm"):
            self.call._choose_model("near blind")
        self.assertEqual(self.call.rest[1], "It cannot see pictures. I stay with small.")
        self.assertEqual((brain.settings.mind, self.store["mind"]), ("small", "small"))

    def test_what_the_settings_tell_is_kept(self):
        mouths, seen = {}, []
        self.call.agent = types.SimpleNamespace(brain=None, mouth=lambda lang: mouths.setdefault(lang, mock.Mock()))
        self.call._apart = lambda what, *more: what(*more)
        with mock.patch.object(self.call, "_sample") as sample:
            self.call.happened("voice", "es better 1")
            self.call.happened("voice", "xx better 2")                  # no such language: then it is the one that is spoken
        self.assertEqual((self.call.habits["voice es"], self.call.habits["voice en"]), ("better 1", "better 2"))
        self.assertEqual([one.kwargs for one in sample.call_args_list], [{"lang": "es"}, {"lang": "en"}])
        mouths["es"].choose.assert_called_with("better 1")
        self.call.happened("taste", "212 0.1 220 0.3 0 1 0.35 1")
        self.assertEqual(Habits(self.store.home).look, [212, .1, 220, .3, 0, 1, .35, 1])
        self.call.desk.call_dress.side_effect = lambda look: seen.append(("dress", look[0]))
        self.call.desk.call.side_effect = lambda *_: seen.append("call")
        self.call.open()
        self.assertEqual(seen, [("dress", 212), "call"])

    def test_the_button_asks_for_the_list(self):
        mouth = types.SimpleNamespace(voices=lambda: [{"id": "better 0", "name": "Ana"}])
        self.call.agent = types.SimpleNamespace(brain=None, mouth=lambda lang: mouth)
        self.assertEqual(self.menu(), ["speaks", "loud", "pace", "voice ", "voice better 0", "voices", "near x"])

    def menu(self):
        with mock.patch("air.models.offered", return_value=[{"id": "near x"}]), mock.patch.object(self.call, "_more_voices", return_value=129):
            self.call._models()
        what, found = self.call.telling.get_nowait()
        self.assertEqual(what, "call_models")
        return [one["id"] for one in found]

    def test_a_computer_that_is_off_does_not_keep_the_menu_shut(self):
        self.call.agent = types.SimpleNamespace(brain=types.SimpleNamespace(online=None), mouth=lambda lang: types.SimpleNamespace(voices=lambda: []))
        on, looks = threading.Event(), []

        def offered(*_):
            looks.append(1)
            on.wait(10)
            return [{"id": "near x"}]
        with mock.patch("air.models.offered", offered), mock.patch("air.call.ASKS", 0.1), mock.patch("air.call.GLANCE", 0.1), \
                mock.patch.object(self.call, "_more_voices", return_value=0):
            for _ in range(2):
                self.call._models()
                names = [one["name"] for one in self.call.telling.get_nowait()[1]]
                self.assertIn("I am still looking. Open this again in a moment.", names)
            self.assertEqual(len(looks), 1)                 # and nobody asks a second time meanwhile
            on.set()
            self.call.searching[0].join(5)
            self.call._models()
            self.assertEqual(self.call.telling.get_nowait()[1][-1], {"id": "near x"})

    def test_a_voice_that_hangs_or_fails_does_not_keep_the_menu_shut(self):
        over = threading.Event()
        self.addCleanup(over.set)
        for voices in (lambda: over.wait(5) and [], mock.Mock(side_effect=OSError), None):
            mouth = types.SimpleNamespace(voices=voices)
            self.call.agent = types.SimpleNamespace(brain=None, mouth=lambda lang, mouth=mouth: mouth)
            began = time.monotonic()
            with mock.patch("air.call.ASKS", 0.1):
                self.assertEqual(self.menu(), ["speaks", "loud", "pace", "voices", "near x"])
            self.assertLess(time.monotonic() - began, 2)

    def test_the_menu_opens_before_everything_else_is_loaded(self):
        self.call.agent = None
        self.assertEqual(self.menu(), ["speaks", "loud", "pace", "voices"])

    def test_the_size_is_told_only_when_there_is_something_to_fetch(self):
        with mock.patch("air.voice.better.Voices") as voices:
            better = voices.return_value
            better.fits, better.there, better.missing.return_value = True, False, [mock.Mock(size=128774318)]
            self.assertEqual(self.call._more_voices(), 129)
            with self.call.voicing:
                self.assertEqual(self.call._more_voices(), 0, "they are on their way")
            better.there = True
            self.assertEqual(self.call._more_voices(), 0)
            better.there = better.fits = False
            self.assertEqual(self.call._more_voices(), 0)


if __name__ == "__main__":
    unittest.main()
