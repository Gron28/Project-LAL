"""What the model writes and draws over the screen: its items become shapes that can be read on every ground, at the places it meant, and they go away
with their time, with a stop and at the end of a call. How it looks is seen with live_board.py."""
import json
import math
import pathlib
import random
import re
import sys
import threading
import time
import unittest
from unittest import mock

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[2] / "src"), str(pathlib.Path(__file__).resolve().parent)]
from air.canvas.shapes import bounds               # noqa: E402
from air.core import board                                          # noqa: E402
from air.core.board import Board, apart, readable                   # noqa: E402
from air.core.device import Device                                  # noqa: E402
from air.core.profiles import Profile                               # noqa: E402
from air.core.tools import Toolbox                                  # noqa: E402
from air.desktop.port import Refused                                 # noqa: E402
from air.owner import Silent                                        # noqa: E402
from pretend import Notes, Pretend                                  # noqa: E402
import test_core_conversation as talks                              # noqa: E402
import test_core_tools as tools                                     # noqa: E402

WORDS = "This is where you share it, and everybody with the link can read it."


class Wall(Pretend):
    """The pretend desk with what the helper is told about drawings."""

    def __init__(self, *programs):
        super().__init__(*programs)
        self.calls, self.wiped, self.during = [], [], None

    def draw(self, layer, shapes, seconds=0, grow=0, stay=False):
        self.drawn[layer] = shapes
        self.calls.append((layer, seconds, grow))
        self.stays = stay
        if self.during:
            self.during()

    def wipe(self, layer=""):
        super().wipe(layer)
        self.wiped.append(layer)


class Drawing(unittest.TestCase):
    def setUp(self):
        self.desk, self.stop, self.lines = Wall(Notes), threading.Event(), []
        self.device = Device(self.desk, self.stop)
        self.box = Toolbox(self.device, tools.Free(self.desk), Silent(), self.stop, log=self.lines.append)
        self.board = Board(self.box)
        self.box.add(self.board.tool())
        self.device.look()
        self.wide, self.tall = self.device.shot.size
        self.addCleanup(self.stop.set)

    def test_what_is_added_leaves_the_first_drawing_growing(self):
        self.draw({"kind": "note", "at": [100, 100], "text": "First of all, this one."})
        self.assertFalse(self.desk.stays)
        self.draw({"kind": "note", "at": [100, 300], "text": "And this one stays much longer."}, seconds=200)
        old = [call for call in self.desk.calls if call[0] == "board"][-1]
        self.assertGreater(old[1], 199)
        self.assertEqual(old[2], 0)

    def test_the_ground_of_another_monitor_does_not_count(self):
        self.draw({"kind": "box", "region": [0, 0, self.wide - 1, self.tall - 1], "fill": "white"})
        self.board.sheets[0].area = (-1920, 0, 1920, 1080)
        self.draw({"kind": "text", "at": [200, 200], "text": "Read me"})
        self.assertIn("box", [shape["kind"] for shape in self.desk.drawn["board 2"]])       # it brings its own light ground

    def test_one_wipe_that_is_late_does_not_keep_the_others(self):
        for y in (100, 300, 500):
            self.draw({"kind": "note", "at": [100, y], "text": "Here."})
        before, wipe = len(self.board.sheets), self.desk.wipe

        def late(layer=""):
            wipe(layer)
            if layer == "board":
                raise Refused("It did not answer in time.", "timeout")
        self.desk.wipe = late
        self.board.wipe()
        self.assertEqual((before, len(self.desk.wiped), self.board.sheets), (3, 3, []))

    def test_what_does_not_fit_stays_inside_of_its_shape(self):
        answer = self.draw({"kind": "box", "region": [200, 200, 400, 260], "text": "many words " * 40, "fill": "white"})
        self.assertIn("Not all of the text fits", answer.text)
        words = [shape for shape in self.desk.drawn["board"] if shape["kind"] == "text"]
        area, (_, tall) = self.device.shot.area, self.device.shot.size
        top, bottom = area[1] + 200 * area[3] / tall, area[1] + 260 * area[3] / tall
        self.assertTrue(words)
        self.assertTrue(all(top - 2 <= shape["y"] and shape["y"] + shape["size"] <= bottom + 4 for shape in words), words)

    def draw(self, *items, **more):
        return self.box.call("draw_on_screen", {"items": list(items), **more})

    def shapes(self, layer="board"):
        return self.desk.drawn[layer]

    def words(self, layer="board"):
        return " ".join(shape["text"] for shape in self.shapes(layer) if shape["kind"] == "text")

    def on_desk(self, x, y):
        return self.device.shot.desktop(x, y)


class Offered(Drawing):
    def test_the_description_costs_little_and_names_no_program(self):
        tool = next(one for one in self.box.list() if one["name"] == "draw_on_screen")
        self.assertLess(len(tool["description"]) + len(json.dumps(tool["inputSchema"])), 2600)
        for kind in board.KINDS:
            self.assertIn(kind, tool["description"])
        self.assertIn("no screenshot is needed", tool["description"])
        self.assertNotRegex(json.dumps(tool), r"(?i)paint|chrome|excel|chess|—")

    def test_without_a_picture_the_places_belong_to_nothing(self):
        self.device.shot = None
        answer = self.draw({"kind": "note", "at": [10, 10], "text": "Here"})
        self.assertIn("Nothing was drawn", answer.text)
        self.assertEqual(sum(isinstance(part, bytes) for part in answer.parts), 1)
        self.assertEqual(self.desk.calls, [])
        self.assertTrue(self.draw({"kind": "note", "at": [10, 10], "text": "Here"}).ok)
        self.assertEqual(self.words(), "Here")

    def test_where_nothing_can_be_drawn_it_says_so(self):
        self.desk.able = frozenset({"look", "act"})
        answer = self.draw({"kind": "note", "at": [10, 10], "text": "Here"})
        self.assertFalse(answer.ok)
        self.assertIn("nothing can be drawn", answer.text)
        self.desk.able = Wall.able
        with mock.patch.object(self.desk, "draw", side_effect=Refused("The helper has ended.")):
            self.assertIn("The helper has ended", self.draw({"kind": "note", "at": [10, 10], "text": "Here"}).text)
        self.assertEqual(self.board.sheets, [], "what was refused does not come back with the next one")

    def test_what_is_missing_is_named_and_nothing_is_drawn(self):
        good = {"kind": "note", "at": [10, 10], "text": "Here"}
        for wrong, reason in (({"kind": "note", "at": [1, 1]}, "item 2 (note) has no text"),
                              ({"kind": "note", "text": "x"}, "item 2 (note) needs at"),
                              ({"kind": "text", "text": "x"}, "needs at or region"), ({"kind": "box"}, "item 2 (box) needs region"),
                              ({"kind": "arrow"}, "needs points"), ({"kind": "arrow", "points": [[1, 1]]}, "too few"),
                              ({"kind": "star"}, "must be one of"), ({"kind": "box", "region": [1, 2, 3]}, "too few"),
                              ({"kind": "line", "points": [[1, 1], [9000, 1]]}, "outside of the picture")):
            with self.subTest(wrong):
                answer = self.draw(good, wrong)
                self.assertFalse(answer.ok)
                self.assertIn(reason, answer.text)
        self.assertIn("no items", self.draw().text)
        self.assertEqual(self.desk.calls, [])


SHAPES = {                                      # what the helper knows, and what each of them may have
    "box": {"x", "y", "w", "h", "r", "fill", "line", "width", "dash", "close"},
    "oval": {"x", "y", "w", "h", "fill", "line", "width", "dash", "close"},
    "path": {"points", "closed", "smooth", "fill", "line", "width", "dash"},
    "text": {"x", "y", "text", "size", "bold", "mono", "color", "align"},
}


class Looks(Drawing):
    def test_a_note(self):
        began = time.monotonic()
        answer = self.draw({"kind": "note", "at": [300, 200], "text": WORDS})
        self.assertLess(time.monotonic() - began, 1, "nobody waits for the hand")
        (layer, seconds, grow), = self.desk.calls
        self.assertEqual((layer, self.words()), ("board", WORDS))
        self.assertTrue(0.8 < grow < 2.5, grow)
        self.assertTrue(12 <= seconds <= 30, seconds)
        self.assertEqual([part for part in answer.parts if isinstance(part, bytes)], [])
        self.assertRegex(answer.text, r"^Drawn: note \[\d+, \d+, \d+, \d+\]\. It stays for \d+ seconds\.$")
        x0, y0, x1, y1 = json.loads(re.search(r"\[.*?\]", answer.text)[0])
        self.assertTrue(abs(x0 - 300) <= 1 and abs(y0 - 200) <= 1, answer.text)
        left, top, wide, tall = bounds([one for one in self.shapes() if one["kind"] == "text"], self.desk.measure)
        inner, outer = self.on_desk(x0, y0), self.on_desk(x1, y1)
        self.assertTrue(inner[0] < left and inner[1] < top and left + wide < outer[0] and top + tall <= outer[1] + 1)

    def test_a_note_stays_on_the_monitor_and_off_the_others(self):
        self.draw(*({"kind": "note", "at": [self.wide - 3, self.tall - 3], "text": f"{n} {WORDS}"} for n in range(3)))
        left, top, wide, tall = self.device.shot.area
        x, y, w, h = bounds(self.shapes(), self.desk.measure)
        self.assertTrue(left - 9 <= x and top - 9 <= y and x + w <= left + wide + 9 and y + h <= top + tall + 9, (x, y, w, h))
        places = self.board.sheets[0].notes
        self.assertEqual(len(places), 3)
        self.assertFalse(any(board.touch(a, b, 0) for n, a in enumerate(places) for b in places[:n]), places)

    def test_every_line_can_be_seen_on_white_and_on_black(self):
        for colour in (None, "yellow", "black", "white", "blue", "#102030", "light red", "dark green"):
            for kind, where in (("line", {"points": [[100, 100], [400, 180]]}), ("box", {"region": [100, 100, 300, 200]}),
                                ("circle", {"region": [100, 100, 300, 200]}), ("arrow", {"points": [[100, 100], [400, 180]]})):
                with self.subTest(colour=colour, kind=kind):
                    self.draw({"kind": kind, **where, **({"color": colour} if colour else {})}, clear=True)
                    used = {shape[key][:7] for shape in self.shapes() for key in ("line", "fill") if key in shape}
                    self.assertEqual(len(used), 2, "a colour and its edge")
                    for ground in ("#FFFFFF", "#000000"):
                        self.assertGreater(max(apart(one, ground) for one in used), 3, (used, ground))

    def test_words_can_be_read_on_what_they_stand_on(self):
        for fill in ("white", "black", "yellow", "light blue", "dark red", "#707070"):
            for colour in (None, "yellow", "white", "black", "green"):
                with self.subTest(fill=fill, colour=colour):
                    self.draw({"kind": "box", "region": [50, 50, 700, 500], "fill": fill},
                              {"kind": "text", "at": [80, 80], "text": "Hello", **({"color": colour} if colour else {})}, clear=True)
                    ground = next(one["fill"] for one in self.shapes() if one["kind"] == "box" and len(one["fill"]) == 7)
                    text = next(one for one in self.shapes() if one["kind"] == "text")
                    self.assertGreaterEqual(apart(text["color"], ground), 4.5)
        self.draw({"kind": "text", "at": [80, 80], "text": "Hello", "color": "yellow"}, clear=True)         # over a program: on a little glass
        back, text = self.shapes()
        self.assertTrue(back["fill"].startswith(board.GLASS) and back["x"] < text["x"] and back["x"] + back["w"] > text["x"] + 40)
        self.assertGreaterEqual(apart(text["color"], board.GLASS), 4.5)
        self.assertEqual(readable("#1B1E1C", "#FFFFFF"), "#1B1E1C", "what can be read is left as it is")

    def test_the_text_of_a_shape_fits_into_it(self):
        for text, region in ((WORDS, [100, 100, 260, 170]), ("Short", [100, 100, 400, 200]), ("Incomprehensibilities", [100, 100, 290, 150])):
            for kind in ("box", "circle"):
                with self.subTest(text=text, kind=kind):
                    self.draw({"kind": kind, "region": region, "text": text}, clear=True)
                    self.assertEqual(self.words(), text)
                    x, y, w, h = bounds([one for one in self.shapes() if one["kind"] == "text"], self.desk.measure)
                    (a, b), (c, d) = self.on_desk(*region[:2]), self.on_desk(*region[2:])
                    self.assertTrue(a <= x and b <= y and x + w <= c and y + h <= d, (x, y, w, h))
                    self.assertLess(abs(x + w / 2 - (a + c) / 2), 3)
        answer = self.draw({"kind": "box", "region": [100, 100, 130, 120], "text": WORDS}, clear=True)
        self.assertIn("Not all of the text fits", answer.text)

    def test_an_arrow_between_two_shapes_stops_at_their_edges(self):
        boxes = [{"kind": "box", "region": [100, 100, 200, 160], "text": "One"}, {"kind": "circle", "region": [400, 100, 520, 160], "text": "Two"}]
        self.draw(*boxes, clear=True)
        before = len(self.shapes())
        self.draw(*boxes, {"kind": "arrow", "points": [[150, 130], [460, 130]]}, clear=True)
        x, _, w, _ = bounds(self.shapes()[before:])
        (first, _), (last, _) = self.on_desk(200, 130), self.on_desk(400, 130)
        self.assertTrue(first < x < first + 14 and last - 14 < x + w < last, (first, last, x, w))

    def test_a_line_into_a_frame_goes_on_to_what_is_meant(self):
        self.draw({"kind": "box", "region": [300, 100, 700, 500]}, {"kind": "arrow", "points": [[100, 300], [500, 300]]})
        x, _, w, _ = bounds([one for one in self.shapes() if one.get("line")][-3:])
        self.assertLess(abs(x + w - self.on_desk(500, 300)[0]), 3)

    def test_a_sheet_with_an_explanation_is_quick(self):
        names = "Rain falls", "It runs into rivers", "The sea takes it", "The sun warms the sea", "Clouds come up"
        boxes = [{"kind": "box", "region": [120 + 200 * n, 250, 280 + 200 * n, 330], "text": name} for n, name in enumerate(names)]
        lines = [{"kind": "arrow", "points": [[200 + 200 * n, 290], [400 + 200 * n, 290]]} for n in range(4)]
        answer = self.draw({"kind": "box", "region": [60, 60, 1180, 600], "fill": "white"},
                           {"kind": "text", "region": [60, 80, 1180, 140], "text": "The way of the water", "size": "title"}, *boxes, *lines)
        self.assertRegex(answer.text, r"^Drawn: text \[[\d, ]+\], 6 boxes, 4 arrows\. It stays for \d+ seconds\.$")
        (_, seconds, grow), = self.desk.calls
        self.assertLessEqual(grow, 5)
        self.assertGreater(seconds, 25)
        self.assertLess(len(json.dumps(self.shapes())), 150_000)

    def test_marks_around_something_do_not_cover_it(self):
        region = [300, 300, 400, 330]
        (a, b), (c, d) = self.on_desk(300, 300), self.on_desk(400, 330)
        for kind in ("box", "circle"):
            self.draw({"kind": kind, "region": region}, clear=True)
            for shape in self.shapes():
                self.assertNotIn("fill", shape)
                self.assertFalse(any(a < x < c and b < y < d for x, y in shape["points"]), kind)
        self.draw({"kind": "highlight", "region": region}, clear=True)
        self.assertEqual(len(self.shapes()[0].get("line", self.shapes()[0].get("fill"))), 9, "one can see through it")

    def test_a_colour_that_nobody_knows(self):
        answer = self.draw({"kind": "line", "points": [[10, 10], [200, 10]], "color": "mauve"})
        self.assertTrue(answer.ok)
        self.assertIn("no colour “mauve”", answer.text)
        self.assertIn(board.YELLOW, [one["line"] for one in self.shapes()])

    def test_what_is_written_by_a_model_is_written_as_words(self):
        self.draw({"kind": "note", "at": [100, 100], "text": "**Not yet**:\nthe `file` is\u202e missing"})
        self.assertEqual(self.words(), "Not yet : the file is missing")
        self.assertTrue(next(one for one in self.shapes() if one["kind"] == "text")["bold"])
        self.assertEqual(len({one["y"] for one in self.shapes() if one["kind"] == "text"}), 2, "a line break stays one")

    def test_any_items_become_shapes_that_the_helper_knows(self):
        dice = random.Random(7)
        spot = lambda: [dice.randint(0, self.wide), dice.randint(0, self.tall)]
        for _ in range(150):
            items = []
            for _ in range(dice.randint(1, 8)):
                one = {"kind": dice.choice(list(board.KINDS)), "at": spot(), "region": spot() + spot(),
                       "points": [spot() for _ in range(dice.randint(2, 6))]}
                one["points"] += [one["points"][-1]] * dice.randint(0, 1)
                items.append({**one, "text": dice.choice(["", "Hi", WORDS, WORDS * 9]) or "x", "smooth": dice.random() < 0.5,
                              "closed": dice.random() < 0.5, "size": dice.choice(list(board.SIZES)),
                              **({"fill": dice.choice(list(board.NAMES))} if dice.random() < 0.3 else {})})
            answer = self.draw(*items, clear=True)
            self.assertTrue(answer.ok, answer.text)
            for shape in self.shapes():
                self.assertLessEqual(set(shape) - {"kind"}, SHAPES[shape["kind"]])
                numbers = [v for v in shape.values() if isinstance(v, (int, float))] + [v for pair in shape.get("points", ()) for v in pair]
                self.assertTrue(all(map(math.isfinite, numbers)))
                self.assertTrue(all(re.fullmatch(r"#[0-9A-F]{6}([0-9A-F]{2})?", shape[key]) for key in ("fill", "line", "color") if key in shape))
            self.assertLessEqual(self.desk.calls[-1][2], 5)


class Places(Drawing):
    def test_models_that_count_in_another_way_mean_the_same_places(self):
        def drawn(profile):
            self.box.suit(profile)
            write = lambda x, y: list(profile.written(x, y, (self.wide, self.tall)))
            answer = self.draw({"kind": "box", "region": [*write(100, 100), *write(400, 300)]},
                               {"kind": "note", "at": write(500, 400), "text": "Here"},
                               {"kind": "arrow", "points": [write(500, 400), write(420, 200)]}, clear=True)
            return self.shapes(), json.loads(re.search(r"\[.*?\]", answer.text)[0])
        usual, place = drawn(Profile())
        for profile in (Profile("thousand"), Profile("thousand", y_first=True)):
            other, theirs = drawn(profile)
            self.assertEqual(len(other), len(usual))
            for a, b in zip(usual, other):
                (x, y, _, _), (left, top, _, _) = bounds([a], self.desk.measure), bounds([b], self.desk.measure)
                self.assertLess(math.dist((x, y), (left, top)), 4)
            back = profile.place(theirs[:2], (self.wide, self.tall))
            self.assertLess(math.dist(back, place[:2]), 3)

    def test_a_place_a_little_beyond_the_edge_is_the_edge(self):
        self.assertTrue(self.draw({"kind": "box", "region": [-4, 300, self.wide + 5, self.tall + 2]}).ok)
        self.assertFalse(self.draw({"kind": "box", "region": [-400, 300, 500, 500]}).ok)

    def test_letters_grow_with_the_scaling_of_the_monitor(self):
        self.draw({"kind": "note", "at": [100, 100], "text": "Here"})
        small = next(one for one in self.shapes() if one["kind"] == "text")["size"]
        self.desk.monitors = [{**one, "scale": 1.5 * (one.get("scale") or 1)} for one in self.desk.monitors]
        self.device.look()
        self.draw({"kind": "note", "at": [100, 100], "text": "Here"}, clear=True)
        self.assertAlmostEqual(next(one for one in self.shapes() if one["kind"] == "text")["size"], 1.5 * small, 1)


class Ending(Drawing):
    HERE = {"kind": "note", "at": [100, 100], "text": "Here"}

    def test_what_is_added_comes_on_top_and_nothing_goes_before_it(self):
        self.draw(self.HERE, seconds=20)
        first = self.shapes()
        self.draw({**self.HERE, "at": [600, 100]}, seconds=60)
        self.assertEqual([call[0] for call in self.desk.calls], ["board", "board", "board 2"])
        again, new = self.desk.calls[1:]
        self.assertEqual((again[2], new[1]), (0, 60), "what stands there already is not written once more")
        self.assertGreater(again[1], 59)
        self.assertEqual(self.shapes(), first)
        self.draw({**self.HERE, "at": [600, 400]}, seconds=5)
        self.assertEqual([call[0] for call in self.desk.calls[3:]], ["board 3"], "the others stay longer anyway")

    def test_clear_takes_away_what_was_there(self):
        self.draw(self.HERE)
        self.draw({**self.HERE, "at": [600, 100]})
        self.draw({**self.HERE, "text": "New"}, clear=True)
        self.assertEqual((list(self.desk.drawn), self.words()), (["board"], "New"))
        answer = self.draw(clear=True)
        self.assertEqual((answer.text, self.desk.drawn), ("What was drawn is gone.", {}))
        self.assertTrue(self.draw(clear=True).ok, "also when nothing is there")

    def test_what_is_over_is_forgotten(self):
        self.draw(self.HERE, seconds=1)
        self.board.sheets[0].until = time.monotonic()
        self.draw({**self.HERE, "at": [600, 100]}, seconds=30)
        self.assertEqual([call[0] for call in self.desk.calls], ["board", "board"])

    def test_a_stop_takes_it_away_and_leaves_what_comes_after_it(self):
        self.draw(self.HERE)
        self.stop.set()
        self.box.halt()
        with self.board.turn:                   # the thread of the stop comes late
            self.board.leave()
            self.stop.clear()
            self.box.begin()
            self.assertEqual(self.board.box.era, 1)
            self.board.sheets.append(board.Sheet("board 2", [], [], [], time.monotonic() + 9, 1))
        end = time.monotonic() + 2
        while "board" in self.desk.drawn and time.monotonic() < end:
            time.sleep(0.01)
        self.assertEqual((self.desk.wiped, [sheet.name for sheet in self.board.sheets]), (["board"], ["board 2"]))

    def test_a_stop_in_the_moment_of_drawing(self):
        self.desk.during = lambda: (self.stop.set(), self.box.halt())
        self.assertIn("The owner stopped this", self.draw(self.HERE).text)
        self.assertEqual((self.desk.drawn, self.board.sheets), ({}, []))
        self.desk.during = None
        self.assertIn("The owner stopped this", self.draw(self.HERE).text)
        self.assertEqual(self.desk.drawn, {})

    def test_while_the_owner_holds_everything_it_waits(self):
        self.device.held.set()
        threading.Timer(0.3, self.device.held.clear).start()
        began = time.monotonic()
        self.assertTrue(self.draw(self.HERE).ok)
        self.assertGreater(time.monotonic() - began, 0.25)
        self.device.held.set()
        threading.Timer(0.2, self.box.cut).start()
        self.assertIn("the owner is speaking", self.draw({**self.HERE, "text": "Late"}).text)
        self.assertEqual(self.words(), "Here")


class Calling(talks.Air):
    """In a conversation, as the call has it."""

    def setUp(self):
        with mock.patch.object(talks, "Pretend", Wall):
            super().setUp()

    def drawn(self):
        self.agent.handle("where is it?")
        self.talk.toolbox.begin()
        self.talk.device.look()
        answer = self.talk.toolbox.call("draw_on_screen", {"items": [{"kind": "note", "at": [100, 100], "text": "Here"}]})
        self.assertIn("board", self.desk.drawn, answer.text)
        return answer

    def test_a_stop_and_the_end_of_the_call_take_it_away(self):
        for end in (self.agent.halt, self.talk.halt, self.talk.tidy, self.talk.renew, self.talk.abandon, self.agent.close):
            with self.subTest(end.__name__):
                self.drawn()
                end()
                self.wait(lambda: not self.desk.drawn)

    def test_it_is_offered_only_where_it_can_be_done(self):
        self.agent.handle("hello")
        self.assertIn("draw_on_screen", self.talk.toolbox.tools)
        self.talk.renew()
        self.desk.able = frozenset({"look", "act", "watch"})
        self.agent.handle("hello")
        self.assertNotIn("draw_on_screen", self.talk.toolbox.tools)


if __name__ == "__main__":
    unittest.main()
