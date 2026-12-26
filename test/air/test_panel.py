"""The pages of the settings panel, made of what models.py offers."""
import pathlib
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air import claude, models, panel                               # noqa: E402
from air.ease import DEFAULTS                                       # noqa: E402
from air.speech import Speech                                       # noqa: E402
from air.voice.better import natural                                # noqa: E402
from air.voice.says import Say                                      # noqa: E402


def offered(lang, **more):
    """The entries of the menu as call.py puts them together, with Claude and a model on each computer."""
    say, brain = Speech(lang=lang), types.SimpleNamespace(online=types.SimpleNamespace(name="sonnet", used={}))
    with mock.patch.object(claude, "program", lambda: "claude"):
        found = models.online(brain, say)
    found = [{**entry, **more} for entry in found]
    here, there = say("models here"), say("models there", computer="study-pc")
    return [*spoken(lang), {"group": say("auto group"), "name": say("auto"), "id": "auto", "on": True}, *found,
            {"group": here, "name": "qwen3.5:4b", "id": "near qwen3.5:4b", "on": False, "memory": [3.4, 16]},
            {"group": here, "name": say("models blind", name="gemma:2b"), "id": "near gemma:2b", "on": False},
            {"group": there, "name": say("models away"), "id": "", "on": False},
            {"group": say("quick group"), "name": say("quick"), "id": "quick", "on": False}]


def spoken(lang, more=0):
    return models.spoken(dict(DEFAULTS), lang, natural(lang, Say(lang)), more, Speech(lang=lang))


class Pages(unittest.TestCase):
    def test_everything_that_can_be_chosen_is_somewhere_and_nothing_twice(self):
        for lang in ("en", "es"):
            entries = offered(lang)
            pages = panel.pages(entries, lang)
            voice, mind = pages["voice"], pages["mind"]
            ids = [one["id"] for one in voice["languages"][0]["voices"] + voice["sliders"] + voice["flips"] + mind["flips"]]
            ids += [one["id"] for place in mind["places"] for one in place["models"] + place["flips"]]
            self.assertEqual(sorted(ids), sorted(entry["id"] for entry in entries if entry["id"]))

    def test_the_voices_of_both_languages(self):
        voice = panel.pages(offered("en"), "en", ("es", spoken("es")))["voice"]
        english, spanish = voice["languages"]
        self.assertEqual((english["name"], english["on"], spanish["name"], spanish["on"]), ("English", True, "Español", False))
        self.assertEqual([one["name"] for one in english["voices"]][:3], ["Usual", "Breeze", "Woman 1"])
        self.assertEqual({(one["what"], one["id"].partition(" ")[0]) for one in english["voices"]}, {("model", "voice")})
        self.assertEqual({(one["what"], one["id"].partition(" ")[0]) for one in spanish["voices"]}, {("voice", "es")})
        for one in (english, spanish):
            signs = [voice["sign"] for voice in one["voices"]]
            self.assertEqual(len(signs), len(set(signs)))
            self.assertEqual(sum(voice["on"] for voice in one["voices"]), 1)

    def test_better_voices_are_offered_only_when_there_are_some(self):
        self.assertIsNone(panel.pages(spoken("en"), "en")["voice"]["more"])
        self.assertEqual(panel.pages(spoken("en", 479), "en")["voice"]["more"]["id"], models.VOICES)

    def test_claude_and_the_two_computers(self):
        places = panel.pages(offered("en"), "en")["mind"]["places"]
        self.assertEqual([(place["name"], place["on"]) for place in places], [("Claude", True), ("Here", False), ("Other computer", False)])
        claude_, here, there = places
        self.assertEqual([one["name"] for one in claude_["models"] if one["on"]], ["Sonnet"])
        self.assertEqual([one["ring"] for one in claude_["models"]], [[]] * len(claude_["models"]))     # nobody knows how much of the plan is used
        self.assertTrue(all("your screen" in one["text"] for one in claude_["models"]))
        self.assertEqual([one["id"] for one in claude_["flips"]], ["quick"])
        self.assertEqual([(one["name"], one["ring"]) for one in here["models"]], [("qwen3.5:4b", [21, 0]), ("gemma:2b", [])])
        self.assertIn("cannot see", here["models"][1]["text"])
        self.assertEqual((there["models"], there["text"], there["title"]), ([], "It does not answer. Is it on?", "On study-pc"))

    def test_how_much_of_the_plan_is_used(self):
        one = panel.pages(offered("es", used=[12, 131]), "es")["mind"]["places"][0]["models"][0]
        self.assertEqual(one["ring"], [12, 100])
        self.assertIn("12 % de 5 horas", one["text"])

    def test_every_word_is_there_in_both_languages(self):
        for pair in (*panel.WORDS.values(), *panel.PLACES.values(), *panel.ABOUT.values(), *panel.SAYS.values()):
            self.assertTrue(len(pair) == 2 and all(pair), pair)
        self.assertEqual(panel.words("es")["title"], "Ajustes")


if __name__ == "__main__":
    unittest.main()
