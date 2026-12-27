"""The device of the core: sizes that no model makes smaller, places that come back to the same pixel, and input that waits, stops and is cut.

Arithmetic, and the pretend desktop with real threads. test_core_see.py and live_see.py try the eyes themselves.
"""
import math
import pathlib
import random
import sys
import threading
import time
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[2] / "src"), str(pathlib.Path(__file__).resolve().parent)]
from air.basics import Trouble
from air.brain import Stopped
from air.core.device import EDGE, PATCHES, Device, fit, fits, patches
from air.core.kinds import Shot, Stir
from air.desktop.port import Refused
from pretend import Notes, Paint, Pretend, Settings

MONITORS = [(1366, 768), (1920, 1080), (1920, 1200), (2560, 1440), (2880, 1800), (3840, 2160), (3440, 1440), (5120, 1440), (1080, 1920), (1200, 1920),
            (1600, 1200), (1280, 1024), (1280, 720), (1024, 768), (800, 600), (2160, 3840), (2256, 1504)]


def published(width, height, max_edge, max_tokens):
    """What a model makes of a picture, as its documentation gives it, written down here once more and on its own."""
    def small_enough(w, h):
        return math.ceil(w / 28) * 28 <= max_edge and math.ceil(h / 28) * 28 <= max_edge and math.ceil(w / 28) * math.ceil(h / 28) <= max_tokens
    if small_enough(width, height):
        return width, height
    ratio, long = width / height, max(width, height)
    for side in range(long, 0, -1):
        w, h = (side, max(1, round(side / ratio))) if width >= height else (max(1, round(side * ratio)), side)
        if small_enough(w, h):
            return w, h


class Sizes(unittest.TestCase):
    def test_no_model_makes_our_pictures_smaller(self):
        """Then its places would belong to another picture, and nobody would say so."""
        for size in MONITORS:
            made = fit(*size)
            with self.subTest(size, made=made):
                self.assertEqual(published(*made, 1568, 1568), made)
                self.assertEqual(published(*made, 2576, 4784), made)

    def test_the_old_width_would_have_been_made_smaller(self):
        """1280 on the longest side is no safe size: this is what the rule is for."""
        self.assertNotEqual(published(1280, 960, 1568, 1568), (1280, 960))
        self.assertNotEqual(published(1280, 1024, 1568, 1568), (1280, 1024))

    def test_many_sizes(self):
        dice = random.Random(5)
        for _ in range(2000):
            wide, high, most = dice.randint(1, 8000), dice.randint(1, 8000), dice.choice((300, 1000, PATCHES, 4784))
            made = fit(wide, high, EDGE, most)
            with self.subTest(f"{wide}x{high}, {most}", made=made):
                self.assertTrue(fits(*made, EDGE, most))
                self.assertTrue(made == (wide, high) or made[0] < wide or made[1] < high)
                self.assertLess(abs(made[0] * high - made[1] * wide), max(wide, high) * 1.01, "the proportions are those of the screen")

    def test_nothing_is_given_away(self):
        for size in MONITORS:
            made = fit(*size)
            if made != size:
                long = max(made) + 1
                larger = (long, round(long * min(size) / max(size)))
                self.assertFalse(fits(*larger), f"{size}: {larger} would fit, too")
        self.assertEqual(fit(1366, 768), (1366, 768), "a small screen is shown as it is")
        self.assertGreater(patches(*fit(1920, 1080)), 1300)


class Places(unittest.TestCase):
    def test_every_pixel_comes_back(self):
        """One wrong pixel here makes every press wrong. Monitors lie left of the main one, above it, are turned, and have any size."""
        for (wide, high), (left, top) in zip(MONITORS, [(0, 0), (-1920, 0), (0, -1200), (1920, 40), (-2880, -900), (7, -3)] * 3):
            size = fit(wide, high)
            shot = Shot(size=size, area=(left, top, wide, high))
            for x in range(size[0]):
                across, _ = shot.desktop(x, 0)
                self.assertTrue(left <= across < left + wide)
                self.assertEqual(shot.of_picture(across, top)[0], x)
            for y in range(size[1]):
                _, down = shot.desktop(0, y)
                self.assertTrue(top <= down < top + high)
                self.assertEqual(shot.of_picture(left, down)[1], y)

    def test_the_place_is_the_middle_of_the_pixel(self):
        shot = Shot(size=(100, 50), area=(1000, 0, 400, 200))
        self.assertEqual(shot.desktop(0, 0), (1002, 2))         # the pixel covers 1000 to 1003
        self.assertEqual(shot.desktop(99, 49), (1398, 198))
        self.assertEqual(shot.desktop(500, -7), (1399, 0), "never outside of the monitor")

    def test_the_way_to_the_middle_of_something(self):
        """A button of 12 × 12 pixels is hit from every size of picture and every monitor: what the model names is
        half a pixel of its own off at most."""
        dice = random.Random(3)
        for _ in range(3000):
            (wide, high), left, top = dice.choice(MONITORS), dice.randint(-6000, 6000), dice.randint(-3000, 3000)
            shot = Shot(size=fit(wide, high), area=(left, top, wide, high))
            x, y = left + dice.randint(0, wide - 13), top + dice.randint(0, high - 13)
            seen = shot.of_picture(x + 6, y + 6)
            at = shot.desktop(*seen)
            self.assertTrue(x <= at[0] < x + 12 and y <= at[1] < y + 12, f"{wide}x{high}: {at} is not in the button at {x, y}")


class Base(unittest.TestCase):
    def device(self, *programs, **more):
        desk, stop = Pretend(*programs), threading.Event()
        desk.speed = 5.0
        device = Device(desk, stop, **more)
        device.quiet = 0.2
        return desk, device

    def press(self, desk, device, name, button="left", times=1):
        """A click as a model does it: it looks, finds the thing in the picture and names the pixel."""
        shot = device.look()
        element = next(e for _, e in desk.described(desk.running[0]) if e.name == name)
        at = device.place(*shot.of_picture(*element.centre))
        window = device.spot(*at).pane.window.id
        events, over = [["move", *at, 0]], []
        for _ in range(times):
            over += [(len(events), window, "")]
            events += [["down", button], ["up", button]]
        return device.play(events, over=over)


class Looking(Base):
    def test_a_picture_is_remembered_and_a_closer_look_is_not(self):
        desk, device = self.device(Notes)
        shot = device.look()
        self.assertIs(device.shot, shot)
        self.assertEqual(shot.size, (1280, 800))
        self.assertTrue(shot.picture.startswith(b"\x89PNG"))
        closer = device.look(box=(100, 60, 300, 100))
        self.assertEqual((closer.area, closer.size), ((100, 60, 300, 100), (800, 267)))
        self.assertIs(device.shot, shot, "the places still belong to the whole picture")
        self.assertEqual(device.place(10, 10), (10, 10))

    def test_a_screen_whose_size_the_helper_rounds_in_another_way(self):
        """2240x1400 is an ordinary one: its picture was one line too high for the model each time, and none was ever delivered."""
        dice = random.Random(3)
        for wide, high in [(2240, 1400), *((dice.randint(640, 5200), dice.randint(480, 3000)) for _ in range(6000))]:
            def shot(screen=None, longest=0, wide=wide, high=high, **_):
                by = min(longest / max(wide, high), 1)
                return Shot(b"a picture", (max(1, round(wide * by)), max(1, round(high * by))), (0, 0, wide, high), 0)
            desk = SimpleNamespace(screens=lambda wide=wide, high=high: [{"box": [0, 0, wide, high], "main": True}], shot=shot)
            made = Device(desk, threading.Event())._whole(None, None)
            self.assertTrue(made.picture and fits(*made.size), f"{wide}x{high}: {made.size}, {made.why}")

    def test_a_closer_look_on_a_large_screen(self):
        """What is cut out is as sharp as the screen, and lies where the model saw it."""
        desk, device = self.device(Notes)
        desk.monitors = [{"box": (-3840, 0, 3840, 2160), "scale": 2.0, "main": True}]
        shot = device.look()
        self.assertEqual(shot.size, fit(3840, 2160))
        x, y = shot.of_picture(-3000, 500)
        closer = device.look(box=(x, y, 100, 50))
        left, top, wide, high = closer.area
        self.assertTrue(-3003 <= left <= -3000 and 497 <= top <= 500, closer.area)
        self.assertTrue(275 <= wide <= 278 and 137 <= high <= 141, closer.area)
        self.assertGreaterEqual(closer.size[0], wide)

    def test_a_part_outside_of_the_picture(self):
        _, device = self.device(Notes)
        self.assertIn("no picture yet", device.look(box=(0, 0, 10, 10)).why)
        device.look()
        for box in ((1300, 10, 50, 50), (10, 10, 0, 50), (10, 10, 50, -5), (-50, 0, 50, 50)):
            shot = device.look(box=box)
            self.assertEqual(shot.picture, b"", box)
            self.assertIn("1280x800", shot.why)
        self.assertEqual(device.look(box=(1270, 790, 100, 100)).area, (1270, 790, 10, 10), "what hangs over the edge is left out")

    def test_only_the_list(self):
        desk, device = self.device(Notes, Settings)
        shot = device.look()
        listed = device.look(longest=0)
        self.assertEqual((listed.picture, len(listed.panes) > 3, listed.front), (b"", True, "w2"))
        self.assertIs(device.shot, shot)

    def test_a_smaller_picture_when_a_model_wants_one(self):
        _, device = self.device(Notes)
        self.assertEqual(device.look(longest=640).size, (616, 385))
        _, device = self.device(Notes, most=300)
        self.assertTrue(fits(*device.look().size, EDGE, 300))

    def test_two_monitors(self):
        desk, device = self.device(Notes, Settings)
        desk.monitors = [{"box": (0, 0, 1280, 800), "scale": 1.0, "main": True}, {"box": (-1920, -200, 1920, 1080), "scale": 1.5, "main": False}]
        self.assertEqual(device.look().screen, 0)
        other = device.look(screen=1)
        self.assertEqual((other.screen, other.area, other.size), (1, (-1920, -200, 1920, 1080), fit(1920, 1080)))
        self.assertEqual(device.look().screen, 1, "the one that was asked for stays")
        desk.running[0].box = (-1800, -100, 900, 680)
        desk.running.reverse()
        self.assertEqual(device.look().screen, 0, "another window came to the front, and it is on the first one")
        desk.running.reverse()
        self.assertEqual(device.look().screen, 1)
        self.assertIn("2", device.look(screen=2).why)
        self.assertEqual(device.shot.screen, 1)

    def test_a_locked_screen_is_an_answer(self):
        desk, device = self.device(Notes)
        shot = device.look()
        desk.locked = True
        locked = device.look()
        self.assertEqual(locked.picture, b"")
        self.assertIn("locked", locked.why)
        self.assertIs(device.shot, shot)

    def test_a_helper_that_ends(self):
        desk, device = self.device(Notes)
        real, calls = desk.shot, []

        def dies(**more):
            calls.append(more)
            if len(calls) < 2:
                raise Trouble("The screen helper ended unexpectedly.")
            return real(**more)
        desk.shot = dies
        self.assertTrue(device.look().picture, "the next question starts another one")
        desk.shot = lambda **more: (_ for _ in ()).throw(Trouble("The screen helper ended unexpectedly."))
        self.assertIn("ended", device.look().why)
        desk.shot = lambda **more: (_ for _ in ()).throw(Refused("The computer did not answer in time.", "timeout"))
        self.assertIn("in time", device.look().why)

    def test_a_monitor_that_changes_between_the_question_and_the_picture(self):
        desk, device = self.device(Notes)
        real = desk.screens
        desk.screens = lambda: [{"box": (0, 0, 640, 480), "scale": 1.0, "main": True}]
        desk.monitors = [{"box": (0, 0, 1600, 1200), "scale": 1.0, "main": True}]
        shot = device.look()
        self.assertTrue(fits(*shot.size), shot.size)
        desk.screens = real

    def test_the_private_window_is_no_part_of_the_picture(self):
        desk, device = self.device(Notes)
        desk.leave_alone(["notes"])
        first = device.look()
        desk.running[0].text = "something secret"
        self.assertEqual(device.look().picture, first.picture)
        pane = next(p for p in first.panes if p.private)
        self.assertEqual((pane.window.title, pane.window.app), ("private", ""))
        self.assertIsNone(device.spot(300, 300).element)


class News(Base):
    """Only what the model has not seen yet. Whatever is left out must be told, and whatever is in doubt is shown whole."""

    def changed(self, device, desk, *boxes):
        """Something becomes different at these places, and the screen is watched as after an act."""
        real, area = desk._paint, desk._area()

        def painted(asked, real=real, colour=30 + len(self.painted)):
            rows, (left, top, wide, high) = real(asked), asked
            for x, y, across, down in boxes:
                for row in rows[max(0, y - top):max(0, min(high, y + down - top))]:
                    a, b = max(0, x - left), min(wide, x + across - left)
                    row[a:b] = bytes([colour]) * max(0, b - a)
            return rows
        self.painted.append(boxes)
        desk._paint = painted
        self.assertIsNotNone(area)
        device.rest()

    def setUp(self):
        self.painted = []

    def test_nothing_little_and_much(self):
        desk, device = self.device(Notes)
        self.assertIsNone(device.news()[1], "the first picture is a whole one")
        whole = device.shot
        device.rest()
        shot, place = device.news()
        self.assertEqual((shot.picture, place, shot.front), (b"", (), "w1"))
        self.changed(device, desk, (300, 300, 120, 30))
        shot, (x, y, wide, high) = device.news()
        self.assertTrue(x <= 300 - 50 and y <= 300 - 50 and x + wide >= 470 and y + high >= 380, "with some room around it")
        self.assertLess(patches(*shot.size), 0.1 * patches(*whole.size))
        self.assertIs(device.shot, whole, "all places go on belonging to the whole picture")
        self.assertEqual(device.news()[1], (), "and now it has been seen")
        self.changed(device, desk, (100, 60, 900, 600))
        self.assertIsNone(device.news()[1])
        self.assertIsNot(device.shot, whole)

    def test_the_companion_sets_off_before_the_pointer(self):
        """Only for a way that begins the list, and never while nothing may be sent."""
        desk, device = self.device(Notes)
        with mock.patch.object(desk, "aim") as aim:
            for events in ([], [["down", "left"], ["move", 1, 2, 0]], [["move", 5, 6, 0.4]], [["move", 7, 8, 0.0], ["down", "left"]]):
                device.aim(events)
            device.held.set()
            device.aim([["move", 9, 9, 0]])
            device.held.clear()
            device.stop.set()
            device.aim([["move", 9, 9, 0]])
        aim.assert_called_once_with(7, 8)

    def test_a_place_in_the_part_is_a_place_in_the_whole(self):
        """The model adds the corner to it, on every monitor and in every size, and what it costs is known before it is made."""
        dice = random.Random(9)
        for number in range(4000):
            (wide, high), left, top = dice.choice(MONITORS), dice.randint(-4000, 4000), dice.randint(-2000, 2000)
            device = Device(SimpleNamespace(shot=lambda box, longest: Shot(b"x", tuple(max(1, round(side * min(longest / max(box[2:]), 4)))
                                                                                       for side in box[2:]), box)), None)
            device.shot, device.unseen = Shot(b"x", fit(wide, high), (left, top, wide, high)), ()
            across, down = dice.randint(1, wide // 3), dice.randint(1, high // 3)
            device.unseen = left + dice.randint(0, wide - across), top + dice.randint(0, high - down), across, down
            place = device._place()
            if place is None:
                continue
            x, y, *size = place
            shot = device._part(place)
            self.assertTrue(x >= 0 and y >= 0 and x + size[0] <= device.shot.size[0] and y + size[1] <= device.shot.size[1])
            self.assertLessEqual(patches(*shot.size), patches(*size), f"{wide}x{high} {place} {shot.size}")
            self.assertGreaterEqual(min(shot.size), 200)
            self.assertTrue(shot.of_picture(*device.unseen[:2]) and shot.of_picture(device.unseen[0] + across - 1, device.unseen[1] + down - 1))
            for a, b in ((0, 0), (shot.size[0] - 1, shot.size[1] - 1), (shot.size[0] // 2, shot.size[1] // 3)):
                one, other = shot.desktop(a, b), device.shot.desktop(x + a, y + b)
                self.assertLessEqual(max(abs(one[0] - other[0]), abs(one[1] - other[1])), 2 * wide / device.shot.size[0] + 1, place)

    def test_changes_do_not_pile_up_unseen(self):
        """What was never shown comes with the next picture, and what lies far apart is shown whole."""
        desk, device = self.device(Notes)
        device.look()
        self.changed(device, desk, (300, 300, 60, 30))
        self.changed(device, desk, (420, 320, 60, 30))
        _, (x, y, wide, high) = device.news()
        self.assertTrue(x < 300 and y < 300 and x + wide > 480 and y + high > 350)
        self.changed(device, desk, (110, 70, 60, 30), (900, 700, 60, 30))
        self.assertIsNone(device.news()[1])

    def test_parts_together_never_cost_more_than_a_whole_picture(self):
        desk, device = self.device(Notes)
        whole, cost, count = patches(*device.look().size), 0, 0
        for _ in range(30):
            self.changed(device, desk, (300, 300, 200, 60))
            shot, place = device.news()
            if place is None:
                break
            cost, count = cost + patches(*shot.size), count + 1
        self.assertTrue(5 < count < 30, count)
        self.assertLessEqual(cost, whole)

    def test_another_window_and_a_menu(self):
        desk, device = self.device(Notes)
        device.look()
        desk.running[0].opened = "File"
        device.rest()
        shot, place = device.news()
        self.assertTrue(place, "a menu is seen in the part that changed")
        self.assertIn("menu", [pane.kind for pane in shot.panes])
        desk.running[0].opened = ""
        device.rest()
        self.assertTrue(device.news()[1])
        desk.launch(Settings(desk))
        desk.running.reverse()
        self.assertIsNone(device.news()[1], "a new window, also behind the one in front")
        desk.running.reverse()
        self.assertIsNone(device.news()[1], "another one is in front")
        self.assertEqual(device.news()[1], ())

    def test_another_monitor(self):
        desk, device = self.device(Notes, Settings)
        desk.monitors = [{"box": (0, 0, 1280, 800), "scale": 1.0, "main": True}, {"box": (1280, 0, 1280, 800), "scale": 1.0, "main": False}]
        device.look()
        self.changed(device, desk, (1400, 300, 60, 30))
        self.assertIsNone(device.news()[1], "something changed where the picture does not reach")
        desk.running[0].box = (1300, 60, 900, 680)
        self.assertEqual((device.news()[1], device.shot.screen), (None, 1))

    def test_whatever_is_in_doubt_is_shown_whole(self):
        desk, device = self.device(Notes)
        stir = desk.stir
        for said in (Stir(True, True), Stir(True, False, box=(300, 300, 10, 10)), Trouble("The screen helper ended unexpectedly.")):
            device.look()
            desk.stir = mock.Mock(side_effect=[said])
            device.rest()
            self.assertIsNone(device.news()[1], said)
        desk.stir = stir
        desk.locked = True
        shot, place = device.news()
        self.assertEqual((shot.picture, place), (b"", None))
        self.assertIn("locked", shot.why)

    def test_a_clock_is_no_reason_for_a_picture(self):
        """Once it is known. Its place is told each time that it is left out."""
        desk, device = self.device(Settings)
        desk.clock = (1200, 20, 60, 14), 0.5
        device.look()
        places = []
        for _ in range(8):
            device.play([["wait", 0]])
            device.rest()
            places.append(device.news()[1])
            minor, device.minor = device.minor, []
            time.sleep(0.5)
        self.assertEqual(places[-3:], [()] * 3)
        self.assertEqual([tuple(box) for box in minor], [(1200, 20, 60, 14)])
        self.changed(device, desk, (300, 300, 60, 30))
        _, (x, y, wide, high) = device.news()
        self.assertTrue(x + wide < 1200, "what else has changed is shown without it")

    def test_the_taskbar(self):
        """The clock there changes once a minute. What we have pressed there is seen."""
        desk, device = self.device(Settings)
        device.look()
        self.changed(device, desk, (1200, 770, 60, 14))
        self.assertEqual((device.news()[1], device.minor), ((), [(1200, 770, 60, 14)]))
        device.play([["move", 1210, 775, 0], ["down", "left"], ["up", "left"]], over=[(1, "bar", "")])
        self.changed(device, desk, (1200, 770, 60, 14))
        self.assertTrue(device.news()[1])

    def test_what_the_owner_did_is_never_left_out(self):
        desk, device = self.device(Settings)
        device.look()
        time.sleep(0.02)
        desk.used = time.monotonic()
        self.changed(device, desk, (1200, 770, 60, 14))
        self.assertTrue(device.news()[1])
        self.assertEqual(device.minor, [])

    def test_the_hand_of_the_owner_is_seen_as_strictly_without_a_new_picture(self):
        """What they change after the last watching stops us, also when that led to a part of a picture or to none."""
        for first in ((), ((300, 300, 60, 30),)):
            desk, device = self.device(Settings)
            device.look()
            self.changed(device, desk, *first)
            self.assertEqual(bool(device.news()[1]), bool(first))
            time.sleep(0.05)
            desk.used = time.monotonic()
            desk.idle = desk.acted
            desk.running[0].page = "Sound"
            for _ in range(2):
                self.assertEqual(device.play([["wait", 0]]).why, "owner")
            self.assertIsNone(device.news()[1], "and then the whole screen is shown")
            self.assertEqual(device.play([["wait", 0]]).why, "")

    def test_a_film_in_a_window_is_shown_and_a_turning_wheel_is_not(self):
        desk, device = self.device(Notes)
        for film, seen in (((200, 200, 300, 200), True), ((200, 200, 30, 30), False)):
            device.look()
            desk.film = film
            device.rest()
            self.assertEqual(bool(device.news()[1]), seen)


class Sending(Base):
    def test_a_press_by_pixel(self):
        desk, device = self.device(Settings)
        sent = self.press(desk, device, "Sound")
        self.assertEqual((sent.why, sent.done, sent.of), ("", 3, 3))
        self.assertEqual(desk.running[0].page, "Sound")
        self.assertEqual(desk.down, [])

    def test_a_menu_is_a_window_of_its_own(self):
        desk, device = self.device(Notes)
        self.press(desk, device, "File")
        shot = device.look()
        menu = next(p for p in shot.panes if p.kind == "menu")
        self.assertEqual((menu.owner, shot.front), ("w1", "w1"))
        self.press(desk, device, "Save as…")
        self.assertEqual(desk.running[0].dialog, "save as")
        self.assertEqual(device.look().front, "w1 save as")

    def test_a_sheet_takes_a_stroke(self):
        desk, device = self.device(Paint)
        device.look()
        way = [["move", 300, 300, 0], ["down", "left"], ["move", 500, 400, 0.05], ["move", 400, 500, 0.05], ["up", "left"]]
        self.assertEqual(device.play(way, over=[(1, "w1"), (4, "w1")]).why, "")
        self.assertGreater(desk.running[0].picture.ink(), 500)

    def test_the_wrong_window(self):
        desk, device = self.device(Notes, Settings)
        device.look()
        sent = device.play([["move", 300, 300, 0], ["down", "left"], ["up", "left"]], over=[(1, "w1", "")])
        self.assertEqual((sent.why, sent.done), ("moved", 1))
        sent = device.play([["text", "abc"]], keys_to="w1")
        self.assertEqual((sent.why, sent.done), ("moved", 0))

    def test_a_list_that_lacks_something_is_refused_as_a_whole(self):
        desk, device = self.device(Notes)
        device.look()
        for events, more in (([["wait", 0], ["down", "left"]], {}), ([["text", "a"]], {}), ([["press", "banana"]], {"keys_to": "w1"}),
                             ([["move", 5000, 10, 0]], {}), ([["jump", 1]], {}),
                                                           ([["down", "left"], ["move", 1, 1, 0], ["up", "left"]], {"over": [(0, "w1")]})):
            sent = device.play(events, **more)
            self.assertEqual((sent.why, sent.done), ("refused", 0), events)
            self.assertTrue(sent.text)

    def test_what_changed_since_the_picture_is_told(self):
        desk, device = self.device(Settings)
        device.look()
        self.assertIsNone(device.play([["wait", 0]]).before)
        desk.running[0].page = "Sound"
        sent = device.play([["wait", 0]])
        self.assertEqual(sent.why, "", "a screen that changes by itself is no reason to do nothing")
        x, y, wide, high = sent.before
        self.assertTrue(100 <= x and 60 <= y and x + wide <= 1000 and y + high <= 740 and wide > 100, sent.before)

    def test_a_film_does_not_hold_anything_up(self):
        desk, device = self.device(Notes)
        desk.film = (200, 200, 300, 200)
        device.look()
        stir = device.rest()
        self.assertTrue(stir.still)
        self.assertEqual(stir.restless, desk.film)

    def test_the_wait_fits_what_was_sent(self):
        desk, device = self.device(Notes)
        asked = []
        desk.stir = lambda change=0.0, still=0.25, most=3.0, box=None: asked.append((change, most)) or Stir(False, True)
        device.look()
        for events, change in (([["wait", 0]], 0), ([["text", "a"], ["wait", 0]], 0.5), ([["press", "a"], ["release", "a"]], 0.5),
                               ([["move", 200, 200, 0], ["down", "left"], ["up", "left"], ["wait", 0]], 0.7), ([["move", 1, 1, 0]], 0.3)):
            device.play(events, "w1", [(1, "w1", "")])
            asked.clear()
            device.rest()
            self.assertEqual(asked, [(change, 3.0)], events)
        device.rest(0.1, 0.6)
        self.assertEqual(asked[-1], (0.1, 0.6))


class Waiting(Base):
    def later(self, seconds, action, *arguments):
        timer = threading.Timer(seconds, action, arguments)
        timer.daemon = True
        timer.start()
        self.addCleanup(timer.cancel)

    def test_the_hand_of_the_owner(self):
        """It is waited for. When they have changed the screen meanwhile, the picture of the model is no longer true and nothing is sent."""
        desk, device = self.device(Settings)
        device.look()
        time.sleep(0.05)
        touched = time.monotonic()
        desk.idle = lambda: time.monotonic() - touched
        sent = device.play([["wait", 0]])
        self.assertEqual(sent.why, "", "nothing has changed")
        self.assertGreaterEqual(time.monotonic() - touched, 0.2)
        device.look()
        touched = desk.used = time.monotonic()
        desk.running[0].page = "Sound"
        for _ in range(2):
            sent = device.play([["wait", 0]])
            self.assertEqual((sent.why, sent.done), ("owner", 0), "also when it is tried again without a new picture")
        device.look()
        self.assertEqual(device.play([["wait", 0]]).why, "")

    def test_an_owner_who_goes_on_working(self):
        desk, device = self.device(Settings)
        device.look()
        device.patience, desk.idle, desk.acted = 0.3, lambda: 0.0, lambda: 0.0
        began = time.monotonic()
        self.assertEqual(device.play([["wait", 0]]).why, "owner")
        self.assertLess(time.monotonic() - began, 1)
        desk.acted = lambda: 9.0
        began = time.monotonic()
        self.assertEqual(device.play([["wait", 0]]).why, "", "only the mouse moves all the time: that is waited for, and then no reason")
        self.assertGreater(time.monotonic() - began, 0.28)

    # What changes by itself is not the owner's doing. (`owner`: a click of theirs beside our windows, just now.)

    def owner(self, desk):
        desk.used = time.monotonic()
        desk.idle = desk.acted

    def test_a_mouse_that_was_only_moved(self):
        """Whatever has changed meanwhile, also the button under it that lights up."""
        desk, device = self.device(Settings)
        device.look()
        moved = time.monotonic()
        desk.idle = lambda: time.monotonic() - moved
        desk.running[0].page = "Sound"
        sent = device.play([["wait", 0]])
        self.assertEqual((sent.why, sent.done), ("", 1))
        self.assertIsNotNone(sent.before, "but it is told what has changed")

    def test_a_clock_and_a_click(self):
        desk, device = self.device(Settings)
        desk.clock = (1200, 770, 60, 14), 0.5
        for number in range(4):
            device.look()
            time.sleep(0.5)
            self.owner(desk)
            began = time.monotonic()
            self.assertEqual(device.play([["wait", 0]]).why, "")
            took = time.monotonic() - began
            self.assertTrue(1.2 < took < 2 if number == 0 else took < 0.6, f"{took:.2f} s: it is found out once, and then known")
        device.look()
        time.sleep(0.5)
        self.owner(desk)
        desk.running[0].page = "Sound"
        for _ in range(2):
            self.assertEqual(device.play([["wait", 0]]).why, "owner", "something else has changed as well")
        device.look()
        self.assertEqual(device.play([["wait", 0]]).why, "")

    def test_a_film_and_a_click(self):
        desk, device = self.device(Settings)
        desk.clock = (300, 300, 500, 300), 0.03
        device.look()
        self.owner(desk)
        self.assertEqual(device.play([["wait", 0]]).why, "")
        device.look()
        self.owner(desk)
        desk.running[0].box = (100, 60, 1100, 700)
        self.assertEqual(device.play([["wait", 0]]).why, "owner", "the window around the film has another size")

    def test_something_small_does_not_hide_something_large(self):
        """A page that the owner has opened has a turning wheel in it."""
        desk, device = self.device(Settings)
        device.look()
        self.owner(desk)
        desk.running[0].page = "Sound"
        desk.clock = (500, 400, 30, 30), 0.1
        self.assertEqual(device.play([["wait", 0]]).why, "owner")

    def test_the_owner_goes_on_while_we_watch(self):
        """What they change then does not change by itself either."""
        desk, device = self.device(Settings)
        desk.clock = (1200, 770, 60, 14), 0.5
        device.look()
        time.sleep(0.5)
        self.owner(desk)

        def more():
            self.owner(desk)
            desk.running[0].page = "Sound"
        self.later(0.8, more)
        self.assertEqual(device.play([["wait", 0]]).why, "owner")

    def test_a_page_that_comes_late(self):
        """The link lights up at once, and the page only comes while we look for what moves by itself. With a clock on the screen, too."""
        for clock in (None, ((1200, 770, 60, 14), 0.3)):
            desk, device = self.device(Settings)
            desk.clock = clock
            device.look()
            time.sleep(0.3)
            self.owner(desk)
            if not clock:
                desk.clock = (140, 100, 40, 14), 1000       # the link
            self.later(0.8, setattr, desk.running[0], "page", "Sound")
            self.assertEqual(device.play([["wait", 0]]).why, "owner")
            self.assertLess(len(device.alive), 4)

    def test_a_click_that_changes_nothing(self):
        desk, device = self.device(Settings)
        device.look()
        self.owner(desk)
        self.assertEqual(device.play([["wait", 0]]).why, "")

    def test_the_way_is_open_again(self):
        """After a click of the owner the helper does nothing until it hears "go"; after a stop it hears none."""
        desk, device = self.device(Notes)
        desk.stop()
        device.go()
        self.assertFalse(desk.halted)
        device.stop.set()
        desk.stop()
        self.assertRaises(Stopped, device.go)
        self.assertTrue(desk.halted)

    @unittest.skipIf(time.get_clock_info("monotonic").resolution > 0.001, "before Python 3.13 the clock of Windows goes in steps of 16 ms")
    def test_right_after_a_rest_the_screen_is_not_looked_at_twice(self):
        """Between two parts of a series. A touch of the owner, or half a second, makes the last look old."""
        desk, device = self.device(Settings)
        device.look()
        looks, stir = [], desk.stir
        desk.stir = lambda *given, **more: looks.append(1) or stir(*given, **more)
        for meanwhile, many in ((lambda: None, 0), (lambda: setattr(desk, "used", time.monotonic()), 1), (lambda: time.sleep(0.6), 1)):
            device.rest()
            desk.used = None
            meanwhile()
            time.sleep(0.25)
            looks.clear()
            self.assertEqual(device.play([["wait", 0]]).why, "")
            self.assertEqual(len(looks), many)

    def test_the_hand_of_the_owner_in_the_middle(self):
        desk, device = self.device(Notes)
        device.look()
        self.later(0.15, desk.owner_moves)
        sent = device.play([["press", "a"], ["wait", 5], ["release", "a"]], "w1")
        self.assertEqual((sent.why, sent.done, desk.down), ("owner", 1, []))

    def test_the_monitor_is_another_one(self):
        desk, device = self.device(Notes)
        device.look()
        desk.monitors = [{"box": (0, 0, 1920, 1080), "scale": 1.0, "main": True}]
        sent = device.play([["move", 10, 10, 0]])
        self.assertEqual((sent.why, sent.done), ("screen", 0))
        device.look()
        self.assertEqual(device.play([["move", 10, 10, 0]]).why, "")

    def test_held(self):
        desk, device = self.device(Notes)
        device.look()
        device.held.set()
        began = time.monotonic()
        self.later(0.4, device.held.clear)
        self.assertEqual(device.play([["wait", 0]]).why, "")
        self.assertGreater(time.monotonic() - began, 0.35)
        device.held.set()
        self.later(0.1, device.cut)
        began = time.monotonic()
        self.assertEqual(device.play([["wait", 0]]).why, "cut")
        self.assertLess(time.monotonic() - began, 0.4)
        self.later(0.1, device.stop.set)
        self.assertRaises(Stopped, device.play, [["wait", 0]])
        self.assertEqual(len(desk.sent), 1)

    def test_a_cut_ends_only_what_runs(self):
        desk, device = self.device(Notes)
        device.look()
        device.cut()
        self.assertEqual(device.play([["wait", 0]]).why, "")
        self.later(0.1, device.cut)
        began = time.monotonic()
        sent = device.play([["press", "left"], ["wait", 20], ["release", "left"]], "w1")
        self.assertEqual((sent.why, sent.done, desk.down), ("cut", 1, []))
        self.assertLess(time.monotonic() - began, 0.4)
        self.assertEqual(device.play([["wait", 0]]).why, "", "the next one works at once")
        self.later(0.1, device.cut)
        began = time.monotonic()
        device.rest(change=5, most=8)
        self.assertLess(time.monotonic() - began, 0.5)

    def test_cuts_at_any_moment(self):
        """200 cuts at random moments: the running one ends soon, nothing stays down, and the next one is never touched."""
        desk, device = self.device(Notes)
        desk.speed = 1.0
        device.look()
        dice = random.Random(11)
        for _ in range(200):
            thread = threading.Timer(dice.random() * 0.02, device.cut)
            thread.start()
            began = time.monotonic()
            sent = device.play([["press", "shift"], ["wait", 0.01 if dice.random() < 0.5 else 3], ["release", "shift"]], "w1")
            self.assertLess(time.monotonic() - began, 0.5)
            thread.join()
            self.assertIn((sent.why, sent.done), {("", 3), ("cut", 0), ("cut", 1), ("cut", 2)})
            self.assertEqual(desk.down, [])
            self.assertEqual(device.play([["wait", 0.002]]).why, "")

    def test_stops_at_any_moment(self):
        """200 stops at random moments, as the call does them: the event first, the message to the helper a little later. Never is anything sent after
        the message, and after the next request the hand is never deaf."""
        desk, device = self.device(Notes)
        desk.speed = 1.0
        device.look()
        dice, late = random.Random(7), []
        real = desk._send

        def watched(what, more, *rest):
            if desk.closed and not desk.halted:
                late.append(what)
            return real(what, more, *rest)
        desk._send, desk.closed = watched, False

        def stop():
            device.stop.set()
            time.sleep(dice.random() * 0.003)
            desk.stop()
            desk.closed = True
        for _ in range(200):
            thread = threading.Timer(dice.random() * 0.012, stop)
            thread.start()
            try:
                sent = device.play([["wait", 0.001], ["wait", 0.001], ["wait", 0.001]])
                self.assertEqual(sent.why, "")
            except Stopped:
                pass
            thread.join()
            self.assertTrue(desk.halted, "the way must be closed after a stop, whatever came before")
            self.assertRaises(Stopped, device.play, [["wait", 0]])
            self.assertTrue(desk.halted)
            self.assertEqual(late, [], "something was sent after the message")
            desk.closed = False
            device.stop.clear()
            self.assertEqual(device.play([["wait", 0]]).why, "")

    def test_a_stop_that_is_overtaken_by_our_go(self):
        """The stop comes when we have just looked for one: our "go" reaches the helper after it and would open the way again."""
        desk, device = self.device(Notes)
        device.look()
        go = desk.go

        def overtaken():
            device.stop.set()
            desk.stop()
            go()
        desk.go = overtaken
        self.assertRaises(Stopped, device.play, [["press", "a"]])
        self.assertTrue(desk.halted)

    def test_a_helper_that_ends_while_it_sends(self):
        desk, device = self.device(Notes)
        device.look()
        desk.play = lambda *_: (_ for _ in ()).throw(Trouble("The screen helper cannot be started."))
        self.assertEqual(device.play([["wait", 0]]).why, "unknown")
        desk.idle = lambda: (_ for _ in ()).throw(Trouble("The screen helper ended unexpectedly."))
        sent = device.play([["wait", 0]])
        self.assertEqual((sent.why, sent.text), ("refused", "The screen helper ended unexpectedly."))


if __name__ == "__main__":
    unittest.main()
