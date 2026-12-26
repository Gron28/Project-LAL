"""The bare hands: what the names of keys and the movements become, and how a typed text is compared with the one that a program shows. Nothing is
pressed here. live_play.py tries the hands of Windows on a desktop that nobody sees."""
import json
import math
import pathlib
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air.core import gestures
from air.desktop import windows

# Asks the parts of the helper that press nothing: each line is a question, and the answer is one line.
PROBE = """
using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using System.Web.Script.Serialization;

namespace Air
{
    static class Probe
    {
        static Written Of(object one)
        {
            var it = one as Dictionary<string, object>;
            return it == null ? null : new Written { Text = (string)it["text"], Key = (string)it["key"], Whole = (bool)it["whole"] };
        }

        static object Answer(Dictionary<string, object> q)
        {
            var layout = q.ContainsKey("layout") ? new Letters(new IntPtr(Convert.ToInt64(q["layout"])), q.ContainsKey("caps")) : null;
            switch ((string)q["do"])
            {
                case "compare":
                    string shown;
                    return Echo.Compare(Of(q["before"]), Of(q["after"]), (string)q["typed"], layout, out shown).ToString();
                case "names": return Letters.Names.Keys.ToArray();
                case "keys": return layout.Keys((string)q["name"], q.ContainsKey("led"));
                case "letters": return ((string)q["text"]).Select(c => layout.Of(c)).ToArray();
                case "part":
                    string a = (string)q["shown"], b = (string)q["typed"];
                    Echo.Part(ref a, ref b);
                    return new[] { a, b };
            }
            return null;
        }

        static void Main()
        {
            Console.InputEncoding = Console.OutputEncoding = new UTF8Encoding(false);
            var json = new JavaScriptSerializer();
            for (string line; (line = Console.ReadLine()) != null; )
                Console.WriteLine(json.Serialize(Answer(json.Deserialize<Dictionary<string, object>>(line))));
        }
    }
}
"""
SHIFT, US, LATIN = 0x200, 0x04090409, 0x080A080A


@unittest.skipUnless(sys.platform == "win32", "only for Windows")
class Asked(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory(prefix="lal-air-", ignore_cleanup_errors=True)
        cls.addClassCleanup(temporary.cleanup)
        folder = pathlib.Path(temporary.name)
        (folder / "probe.cs").write_text(PROBE, encoding="utf-8")
        compiler = next(path for path in windows.compilers() if path.exists())
        made = subprocess.run([str(compiler), *windows.OPTIONS, "-target:exe", "-main:Air.Probe", f"-out:{folder / 'probe.exe'}",
                               *map(str, windows.HERE.glob("*.cs")), str(folder / "probe.cs")], capture_output=True)
        if made.returncode:
            raise RuntimeError(made.stdout.decode(errors="replace"))
        cls.probe = subprocess.Popen([str(folder / "probe.exe")], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     creationflags=subprocess.CREATE_NO_WINDOW)
        cls.addClassCleanup(cls.probe.stdout.close)
        cls.addClassCleanup(cls.probe.wait, 10)
        cls.addClassCleanup(cls.probe.stdin.close)

    def ask(self, do, **more):
        self.probe.stdin.write(json.dumps({"do": do, **more}).encode() + b"\n")
        self.probe.stdin.flush()
        return json.loads(self.probe.stdout.readline())


def shows(text, key="1", whole=True):
    return {"text": text, "key": key, "whole": whole}


class Comparing(Asked):
    LINKS = (("please look at [the report](https://example.com/q3) today", "please look at the report today"),
             ("see [docs](http://x.io/a) and [api](http://x.io/b) here", "see docs and api here"),
             ("please read teh [report](https://example.com/a/b) and answer", "please read the report and answer"),
             ("both [report](https://example.com/start)s are ready", "both reports are ready"),
             ("a <strong class='x'>bold</strong> word for us", "a bold word for us"),
             ("a link <https://example.com/some/way> in between", "a link example.com in between"),
             ("ask [[Quarterly figures|the report]] about it", "ask the report about it"))

    def compare(self, typed, after, before=shows(""), **more):
        return self.ask("compare", typed=typed, before=before, after=shows(after) if isinstance(after, str) else after, **more)

    def test_the_same_text(self):
        long = "x" * 500
        for typed, before, after in (("Hello there", "", "Hello there"), ("it's “so”", "", "it’s \"so\""), ("a b", "", "a\u00a0b"),
                                     ("wait...", "", "wait…"), ("end", "The ", "The end"), ("the end", "the end ", "the end the end"),
                                     ("one\ntwo", "", "one\r\ntwo")):
            self.assertEqual(self.compare(typed, after, shows(before)), "Same", (typed, after))
        self.assertEqual(self.compare("the end", shows(long + " the end", whole=False), shows(long + " ", whole=False)), "Same")

    def test_what_programs_do_with_a_text_is_never_called_another_one(self):
        """Lists that number themselves, fields with separators, corrected words, pictures for signs, tags, short links, boxes with a letter each."""
        for typed, after in (
                ("first", "1. first"), ("1. first", "first"), ("- milk", "• milk"), ("1234567", "1,234,567"), ("5491122334455", "+54 9 11 2233-4455"),
                ("25122026", "25/12/2026"), ("the colour of it", "the color of it"), ("occassionally so", "occasionally so"), ("teh end", "the end"),
                ("adress of ana", "address of Ana"), ("hello there", "Hello there"), ("Hello There", "HELLO THERE"),
                ("Hello There", "hello there"), ("fine :) then", "fine 🙂 then"),
                ("ok 👍", "ok "), ("to Ana Lopez, hi", "hi"), ("to ana lopez, hi", "to hi"), ("(see) [this]", "see this"),
                ("a\tb", "a    b"), ("12 kg", "12"), ("a1b2c3", "123"), ("https://example.com/a/very/long/way ok", "example.com/a/ve… ok"),
                ("==bold==", "bold"), ("x^2 + 1", "x² + 1"),
                ("honour and colour of the favourite neighbour are what people here talk about on every single day of the week",
                 "honor and color of the favorite neighbor are what people here talk about on every single day of the week"),
                ("some text", "something else entirely"), ("ABCDEF", "F"), ("dd2w", "x = 1"), ("foo(bar", "foo(bar)"), ("a" * 30, "a" * 12)):
            self.assertIn(self.compare(typed, after), ("Unknown", "Late", "Same"), (typed, after))
            behind = self.compare(typed, "Something was here. " + after, shows("Something was here. "))
            self.assertIn(behind, ("Unknown", "Late", "Same"), (typed, after))

    def test_a_link_that_a_program_makes_is_no_lost_text(self):
        for typed, after in self.LINKS:
            self.assertEqual(self.compare(typed, after), "Unknown", (typed, after))
            self.assertEqual(self.compare(typed, "Before. " + after, shows("Before. ")), "Unknown", (typed, after))
        typed, after = "please look at [the report](https://example.com/q3) today", "please lk at [the reort](https://exampom/q3) tday"
        self.assertEqual(self.compare(typed, after), "Other", "letters that are lost are still noticed")

    def test_what_has_not_come_yet_is_waited_for(self):
        for after in ("", "the quick", "the"):
            self.assertEqual(self.compare("the quick brown fox", after), "Late", after)
        self.assertEqual(self.compare("x", None), "Unknown")
        self.assertEqual(self.compare("text", shows("other text of another box", key="2"), shows("before")), "Same", "the end is what counts")

    def test_the_ways_in_which_typing_goes_wrong(self):
        for typed, after in (("LAL Air", "LAL rrr"), ("the quick brown fox", "the quiown fox"),
                             ("Dear Ana, how are you today?", "Dar An, ho are yu tday?"),
                             ("ñandúes", "ñssssss")):
            self.assertEqual(self.compare(typed, after), "Other", (typed, after))
            self.assertEqual(self.compare(typed, "Before. " + after, shows("Before. ")), "Other", (typed, after))
        self.assertEqual(self.compare("Is it so? Yes! (really)", "is it so/ yes1 9really0", layout=US), "Other" if US in installed() else "Unknown")

    def test_the_sentence_shows_the_place(self):
        shown, typed = self.ask("part", shown="a" * 50 + "bcd", typed="a" * 50 + "xbcd" + "e" * 100)
        self.assertIn("bcd", shown)
        self.assertTrue(typed.startswith("…") and "xbcd" in typed and typed.endswith("…") and len(typed) < 70, typed)


def installed():
    """The layouts that the owner has. They are only read: the test must not add one."""
    import ctypes
    user, found = ctypes.WinDLL("user32"), (ctypes.c_void_p * 20)()
    return [(found[i] or 0) & 0xFFFFFFFF for i in range(user.GetKeyboardLayoutList(20, found))]


class Keyboards(Asked):
    def test_every_key_that_the_model_may_name(self):
        self.assertLessEqual(set(gestures.KEYS), set(self.ask("names")))

    def test_letters_have_their_keys_on_every_layout(self):
        for layout in installed():
            keys = self.ask("letters", layout=layout, text="aA5 ")
            if -1 in keys:
                continue                    # a language with an input method, or another alphabet
            self.assertEqual((keys[1], keys[3]), (keys[0] | SHIFT, 0x20))
            self.assertEqual(self.ask("letters", layout=layout, text="漢👍"), [-1] * 3)
            self.assertEqual(self.ask("letters", layout=layout, caps=True, text="aA5")[:2], [keys[1], keys[0]], "Caps Lock turns Shift around")

    def test_combinations(self):
        for layout in installed():
            self.assertEqual(self.ask("keys", layout=layout, name="s"), [ord("S")])
            self.assertEqual(self.ask("keys", layout=layout, name="S"), [0xA0, ord("S")])
            self.assertEqual(self.ask("keys", layout=layout, name="S", led=True), [ord("S")])
            self.assertIsNone(self.ask("keys", layout=layout, name="漢"))
        if US in installed():
            self.assertEqual(self.ask("keys", layout=US, name="?"), [0xA0, 0xBF])

    def test_without_a_layout_every_letter_goes_as_a_sign(self):
        self.assertEqual(self.ask("letters", layout=0, text="aB"), [-1, -1])


class Gestures(unittest.TestCase):
    def test_the_spellings_of_models(self):
        for text, keys in (("ctrl+s", ["ctrl", "s"]), ("Ctrl+Shift+T", ["ctrl", "shift", "t"]), ("Return", ["enter"]), ("KP_Enter", ["numpadenter"]),
                           ("Page_Down", ["pagedown"]), ("super", ["super"]), ("cmd+c", ["super", "c"]), ("ctrl++", ["ctrl", "+"]), ("+", ["+"]),
                           ("ArrowLeft", ["left"]), ("s+ctrl", ["ctrl", "s"]), ("F5", ["f5"]), ("A", ["A"])):
            self.assertEqual(gestures.keys(text), keys, text)
        for text in ("", "ctrl+", "nokey", "ctrl+nokey"):
            with self.assertRaises(ValueError, msg=text):
                gestures.keys(text)

    def test_every_key_comes_up_again(self):
        for events in (gestures.press("ctrl+shift+s", 3), gestures.hold("shift+w", 2), gestures.click((5, 5), "left", 3, "ctrl+shift"),
                       gestures.drag([(0, 0), (50, 50), (90, 0)], held="alt"), gestures.wheel((5, 5), 0, 3, "ctrl")):
            down = []
            for what, *more in events:
                if what in ("press", "down"):
                    self.assertNotIn(more[0], down)
                    down.append(more[0])
                elif what in ("release", "up"):
                    down.remove(more[0])
            self.assertEqual(down, [])

    def test_a_drag_leaves_slowly_and_rests_before_it_lets_go(self):
        events = gestures.drag([(100, 100), (500, 100), (500, 400)])
        names = [event[0] for event in events]
        first, last = names.index("down"), names.index("up")
        self.assertEqual(events[0][:3], ["move", 100, 100])
        self.assertEqual(events[first + 1], ["wait", gestures.GRIP])
        self.assertEqual(events[last - 1], ["wait", gestures.DROP])
        ways = [event for event in events[first:last] if event[0] == "move"]
        self.assertEqual(math.dist(ways[0][1:3], (100, 100)), gestures.FIRST)
        self.assertIn([500, 100], [way[1:3] for way in ways])
        self.assertEqual(ways[-1][1:3], [500, 400])

    def test_no_press_is_too_short_for_a_program_that_looks_30_times_a_second(self):
        """Such a program must meet every button and key down once and up once, however its looks lie. Only modifiers have shorter times."""
        for events in (gestures.click((5, 5), times=3), gestures.press("a", 4), gestures.press("ctrl+k ctrl+s"),
                       gestures.drag([(0, 0), (9, 9), (0, 9)])):
            clock, last = 0.0, None
            for what, *more in events:
                if what in ("down", "up", "press", "release") and more[0] != "ctrl":
                    self.assertTrue(last is None or clock - last > 1 / 30, events)
                    last = clock
                elif what in ("wait", "move"):
                    clock += more[-1]


if __name__ == "__main__":
    unittest.main()
