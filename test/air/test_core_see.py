"""The bare eyes of the Windows helper, its real code on made-up screens (practice/panes/story.cs). No window is opened and no screen is read."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)]
from air.desktop import windows  # noqa: E402

STORY = HERE / "practice" / "panes" / "story.cs"


def built(folder, name="story", **changes):
    """The helper with the stories as its beginning. `changes`: {file without .cs: (words, other words)}, to show that a story notices them."""
    sources = [STORY]
    for path in sorted(windows.HERE.glob("*.cs")):
        if path.stem in changes:
            text, (old, new) = path.read_text(encoding="utf-8"), changes[path.stem]
            if text.count(old) != 1:
                raise RuntimeError(f"{path.name} has changed: {old}")
            path = Path(folder) / f"{name}-{path.name}"
            path.write_text(text.replace(old, new), encoding="utf-8")
        sources.append(path)
    program = Path(folder) / f"{name}.exe"
    options = [option for option in windows.OPTIONS if not option.startswith("-target")]
    done = windows._run([next(path for path in windows.compilers() if path.exists()), *options,
                            "-target:exe", "-main:Air.Story", f"-out:{program}", *sources])
    if done.returncode:
        raise RuntimeError(done.stdout.decode(errors="replace")[:3000])
    return program


def told(program, *parts):
    done = subprocess.run([program, *map(str, parts)], capture_output=True, timeout=60, creationflags=subprocess.CREATE_NO_WINDOW)
    if done.returncode:
        raise RuntimeError(done.stderr.decode(errors="replace")[-2000:])
    return [json.loads(line) for line in done.stdout.decode("utf-8", "replace").splitlines()]


@unittest.skipUnless(sys.platform == "win32" and any(path.exists() for path in windows.compilers()), "needs the compiler of Windows")
class Made(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.program = built(cls.folder.name)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    # What must not be seen ------------------------------------------------------------------------------------------------

    def test_nothing_private_is_ever_seen(self):
        """600 stories with four windows each: private ones open, close, jump, are dragged, get and lose their name, and fade as Windows lets them."""
        [result] = told(self.program, "secrets", 600)
        self.assertEqual(result["leaks"], 0, result["examples"])
        self.assertGreater(result["pictures"], 1400)        # and it is no solution to take none
        self.assertGreater(result["showing"], 1000)
        self.assertLess(result["longest"], 2300)            # milliseconds until it gives up

    def test_the_stories_would_find_a_leak(self):
        """Each protection is needed: without it, the same stories see something."""
        for name, change in {
            "no second list": {"see": ("bool same = Sight.Moved == stirred && Hides(panes, area).SequenceEqual(Hides(after, area));",
                                       "bool same = true;")},
            "no waiting": {"see": ("if (calm >= Calm || calm < 0)", "if (true)")},
            "no doubt about what opens": {"see": (" && Sight.Settled(above.Handle))", ")")},
            "nothing painted": {"see": ("return !one.Away && (one.Private ||", "return !one.Away && (")},
        }.items():
            with self.subTest(name):
                [result] = told(built(self.folder.name, name.replace(" ", "-"), **change), "secrets", 150)
                self.assertGreater(result["leaks"], 0)

    # Whether something stirs ------------------------------------------------------------------------------------------------

    def test_what_a_screen_does_after_a_press(self):
        all_ = {}
        for line in told(self.program, "stirs"):
            all_.setdefault(line["name"], []).append(line)

        def last(name):
            return all_[name][-1]
        for name, changed, still, least, most in (
            ("nothing", False, True, 0.7, 0.8), ("caret", False, True, 0.7, 0.8), ("letter l", True, True, 0.5, 1.2),
            ("light", True, True, 0.6, 0.85),
            ("slow program", True, True, 0.7, 0.9), ("scrolling for 0.9 s", True, True, 1.1, 1.3), ("busy for 1.2 s", True, True, 1.4, 1.6),
            ("block", True, True, 0.4, 1.4), ("a window on the other monitor", True, True, 0.5, 0.7), ("our own window moves", False, True, 0.7, 0.8),
            ("stopped after 0.4 s", False, False, 0.35, 0.55)):
            with self.subTest(name):
                line = last(name)
                self.assertEqual((line["changed"], line["still"]), (changed, still), line)
                self.assertTrue(least <= line["took"] <= most, line)
        self.assertEqual(last("light")["box"], [100, 100, 90, 30])
        self.assertEqual(last("a window on the other monitor")["box"], [1400, 100, 300, 200])
        left, top, width, height = last("slow program")["box"]
        self.assertEqual((left, top, left + width, top + height), (100, 100, 1000, 700))

    def test_what_never_rests_is_told_and_not_waited_for(self):
        lines = told(self.program, "stirs")
        films = [line for line in lines if line["name"] == "film beside a page"]
        self.assertLess(films[0]["took"], 2.6)
        for line in films[1:]:
            self.assertTrue(line["still"] and not line["changed"] and line["restless"], line)
            self.assertLess(line["took"], 0.6)
        whole = [line for line in lines if line["name"] == "film"]
        for line in whole[1:]:
            self.assertTrue(line["changed"] and not line["still"] and line["restless"], line)
            self.assertLess(line["took"], 0.4)
        wheel = [line for line in lines if line["name"] == "wheel, then the page"]
        self.assertTrue(any(line["restless"] for line in wheel[:-1]), wheel)
        page = next(line for line in wheel if line["box"] and line["box"][2] > 700)     # the page came, and that was a change
        self.assertTrue(page["changed"] and page["still"], page)
        # A film that has stopped is an ordinary part of the page again.
        after = [line for line in lines if line["name"] == "film that has stopped"]
        self.assertIsNone(after[-1]["restless"], after)
        self.assertFalse(after[-1]["changed"], after)

    def test_the_answer_to_a_press_is_told_from_what_the_way_there_has_done(self):
        """The button has lit up under the pointer and looks pressed for a moment. Neither ends the waiting, nor does a line that blinks elsewhere."""
        lines = {(line["name"], line["asks"]): line for line in told(self.program, "presses")}
        page, box, line = [200, 200, 800, 500], [106, 108, 12, 12], [420, 106, 1, 18]
        for name, effect, least, most in (("a page comes", [page], 0.16, 0.25), ("a box is ticked", [box], 0.045, 0.15), ("nothing", [], 0.28, 0.36),
                                          ("a field gets the line for text", [line], 0.045, 0.15), ("a line blinks somewhere else", [], 0.28, 0.36),
                                          ("late", [], 0.28, 0.36)):
            for asks in (False, True):
                with self.subTest(name, asks=asks):
                    it = lines[name, asks]
                    self.assertTrue(least <= it["took"] <= most, it)
                    if not asks:
                        self.assertTrue(it["still"] and bool(it["effect"]) == bool(effect) and all(one in it["effect"] for one in effect), it)
                        self.assertTrue(it["parts"], "for the picture the light counts all the same")
                    self.assertLess(it["rests"], it["took"] + 0.2, "the line that blinks and the button that lights up are no reason to wait")
        whole, inside = (lines["a page that scrolls", asks] for asks in (False, True))
        self.assertTrue(0.3 <= whole["took"] <= 0.4, ("it rests before anybody looks what lies at the next place", whole))
        self.assertTrue(inside["took"] < 0.12 and 0.3 <= inside["rests"] <= 0.4, ("in one list the pointer is on its way meanwhile", inside))

    def test_a_window_of_ours_is_not_in_the_picture(self):
        [line] = [line for line in told(self.program, "stirs") if line["name"] == "our own window in a picture"]
        self.assertGreater(line["colour"], 0xF8F8F8)          # the white window behind it

    # Sizes ------------------------------------------------------------------------------------------------------------------

    def test_sizes_are_those_that_python_expects(self):
        for line in told(self.program, "sizes"):
            (x, y, wide, high), longest = line["monitor"], line["longest"]
            scale = min(1, longest / max(wide, high))
            size = [max(1, round(wide * scale)), max(1, round(high * scale))]
            self.assertEqual((line["whole"], line["told"], line["area"], line["screen"]), (size, size, line["monitor"], 1), line)
            left, top, across, down = line["box"]
            a, b, c, d = max(x, left), max(y, top), min(x + wide, left + across), min(y + high, top + down)
            self.assertEqual((line["part"], line["within"]), ([a, b, c - a, d - b], 1), line)
            scale = min(4, longest / max(c - a, d - b))
            self.assertEqual(line["near"], [max(1, round((c - a) * scale)), max(1, round((d - b) * scale))], line)


if __name__ == "__main__":
    unittest.main()
