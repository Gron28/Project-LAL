"""Which Claude decides, and what is told when it cannot: nothing here goes to the internet."""
import os
import pathlib
import sys
import tempfile
import threading
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air import claude, models                                      # noqa: E402
from air.brain import NotReady                                      # noqa: E402
from air.call import Call                                           # noqa: E402
from air.claude import Claude                                       # noqa: E402
from air.core.profiles import CLAUDE, profile_of                    # noqa: E402
from air.far import brain_for                                       # noqa: E402
from air.speech import Speech                                       # noqa: E402
from air.store import DEFAULTS, MAY, Store                          # noqa: E402


class Here(unittest.TestCase):
    def setUp(self):
        ways = mock.patch.object(claude, "program", return_value="claude")
        self.program = ways.start()
        self.addCleanup(ways.stop)


class Where(unittest.TestCase):
    def test_it_is_found_where_its_own_installer_puts_it(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(claude.Path, "home", return_value=pathlib.Path(folder)), \
                mock.patch.object(claude.shutil, "which", return_value=None) as which:
            self.assertEqual(claude.program(), "")
            own = pathlib.Path(folder, ".local/bin", "claude.exe" if sys.platform == "win32" else "claude")
            own.parent.mkdir(parents=True)
            own.touch()
            self.assertEqual(claude.program(), str(own))
            which.return_value = "elsewhere"
            self.assertEqual(claude.program(), "elsewhere", "what the owner has in the search path comes first")


class Program(Here):
    def test_only_a_plan_counts_as_signed_in(self):
        for told, problem in (('{"loggedIn": true, "authMethod": "claude.ai"}', ""), ('{"loggedIn": true, "authMethod": "api_key"}', "claude signed out"),
                              ('{"loggedIn": false}', "claude signed out"), ("nonsense", "claude silent")):
            self.assertEqual(Claude("haiku", run=lambda *_, **__: types.SimpleNamespace(stdout=told)).problem(), problem)

    def test_no_key_reaches_it(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "x", "CLAUDE_CODE_USE_BEDROCK": "1", "CLAUDE_CONFIG_DIR": "here"}):
            found = claude.surroundings()
        self.assertFalse({"ANTHROPIC_API_KEY", "CLAUDE_CODE_USE_BEDROCK"} & set(found))
        self.assertEqual(found["CLAUDE_CONFIG_DIR"], "here")

    def test_who_has_none_is_told_what_to_do(self):
        self.program.return_value = ""
        for lang, words in (("en", ("not installed", "claude.com/claude-code", "sign in")), ("es", ("no está instalado", "claude.com/claude-code", "sesión"))):
            brain = brain_for(DEFAULTS, threading.Event())
            brain.say = Speech(lang=lang)
            with self.assertRaises(NotReady) as told:
                brain.ready()
            for word in words:
                self.assertIn(word, str(told.exception))


class Chosen(Here):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.store = Store(pathlib.Path(folder.name) / "home")
        self.call = Call(self.store, threading.Event(), mock.Mock())
        self.addCleanup(lambda: self.call.log.close() if hasattr(self.call.log, "close") else None)
        self.store.set("url", "http://127.0.0.1:1")         # nobody is there, so the list never looks for the owner's own models
        self.call.rest, self.brain = ("ready", ""), brain_for(self.store, threading.Event())
        self.talk = types.SimpleNamespace(prepare=mock.Mock(return_value=""))
        self.call.agent = types.SimpleNamespace(brain=self.brain, conversation=self.talk)

    def test_it_is_sonnet_until_another_one_is_chosen(self):
        self.assertEqual((self.store["online_mind"], self.brain.online.name), ("sonnet", "sonnet"))
        for name in ("haiku", "opus"):
            with mock.patch.object(Claude, "problem", return_value=""):
                self.call._choose_model(f"claude {name}")
            self.assertEqual((self.store["online_mind"], self.brain.online.name), (name, name))
            self.assertIn(f"Now I think with Claude {name.title()}. Pictures of your screen go to Anthropic", self.call.rest[1])
        self.assertEqual(self.talk.prepare.call_count, 2)
        self.assertEqual({profile_of(name, claude=True) for name in claude.NAMES}, set(CLAUDE.values()))
        self.assertLessEqual({*claude.NAMES}, {*MAY["online_mind"]})

    def test_the_one_before_stays_when_the_new_one_does_not_start(self):
        with mock.patch.object(Claude, "problem", return_value="claude signed out"):
            self.call._choose_model("claude haiku")
        self.assertEqual((self.store["online_mind"], self.brain.online.name), ("sonnet", "sonnet"))
        self.assertIn("I stay with Claude Sonnet", self.call.rest[1])
        self.talk.prepare.return_value = "It does not begin."
        with mock.patch.object(Claude, "problem", return_value=""):
            self.call._choose_model("claude haiku")
        self.assertEqual((self.store["online_mind"], self.brain.online.name), ("sonnet", "sonnet"))
        self.call._choose_model("claude nonsense")
        self.assertEqual(self.brain.online.name, "sonnet")

    def test_the_settings_of_an_older_version(self):
        """There an empty name stood for a model of the owner's own, and was written down also when nobody had chosen one."""
        for saved, name in (('{"online_mind": "", "mind": "", "tools": "no"}', "sonnet"), ('{"online_mind": "", "mind": "qwen3.5:4b"}', ""),
                            ('{"online_mind": "", "far_mind": "big"}', ""), ('{"online_mind": "haiku", "mind": "qwen3.5:4b"}', "haiku"), ("{}", "sonnet")):
            (self.store.home / "settings.json").write_text(saved, encoding="utf-8")
            store = Store(self.store.home)
            self.assertEqual((store["online_mind"], store.problem), (name, ""), saved)

    def test_to_think_less_can_be_chosen_where_there_is_claude(self):
        listed = lambda: {one["id"]: one["on"] for one in models.offered(self.store, self.brain, Speech(lang="en"))}
        self.assertIs(listed()["quick"], False)
        self.call._choose_model("quick")
        self.assertIs(listed()["quick"], True)
        self.assertIn("may make more mistakes", self.call.rest[1])
        self.program.return_value = ""
        self.assertNotIn("quick", listed())

    def test_the_list_says_that_it_is_online_and_how_much_is_used(self):
        say = Speech(lang="en")
        found = models.online(self.brain, say)
        self.assertEqual([(one["id"], one["on"]) for one in found], [("claude haiku", False), ("claude sonnet", True), ("claude opus", False)])
        self.assertIn("sees pictures of your screen", found[0]["group"])
        self.brain.online.used = {"five_hour": 0.23, "seven_day": 0.4}
        self.assertIn("23 % of 5 hours, 40 % of the week", models.online(self.brain, say)[0]["group"])
        self.program.return_value = ""
        self.assertIn("claude.com/claude-code", models.offered(self.store, self.brain, say)[1]["name"])


if __name__ == "__main__":
    unittest.main()
