"""What is drawn in documents: reading its lines, the layout (nothing overlaps, nothing is cut off), and the pictures that come out of it.

python test/air/test_canvas.py – without a model, a screen or a network, in a few seconds.
"""
import math
import pathlib
import random
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air.canvas import diagrams, read, scene, shapes, sketches, svg
from air.canvas.blocks import CHARTS, Chart, Diagram, Steps, Table, Text, Timeline

LONG = "Donaudampfschifffahrtsgesellschaftskapitänswitwenrentenauszahlungsstelle"
EDGE = 12               # so far a thin line may stand out of a picture: at an axis, and an arrow that leads back


def number_line(kind, names, *rows, **more):
    return Chart(kind, tuple(names), tuple((f"Series {i}" if len(rows) > 1 else "", tuple(row)) for i, row in enumerate(rows, 1)), **more)


class Laid(unittest.TestCase):
    """Checks that hold for every drawing."""

    def box_of(self, shape):
        return shapes.bounds([shape], svg.measure)

    def shares(self, a, b):
        """How far two boxes lie on each other."""
        return min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]), min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])

    def tidy(self, drawn, size, words=()):
        """Everything is inside, no text lies on another, and these words can be read."""
        for shape in drawn:
            x, y, w, h = self.box_of(shape)
            self.assertTrue(x >= -EDGE and y >= -EDGE and x + w <= size[0] + EDGE and y + h <= size[1] + EDGE, f"{shape} leaves a picture of {size}")
        texts = [(shape["text"], self.box_of(shape)) for shape in drawn if shape["kind"] == "text" and shape["text"].strip()]
        for i, (one, a) in enumerate(texts):
            for other, b in texts[i + 1:]:
                across, down = self.shares(a, b)
                self.assertFalse(across > 1.5 and down > 5, f"“{one}” and “{other}” lie on each other")
        said = " ".join(text for text, _ in texts).replace("\u00a0", " ")
        for word in words:
            self.assertIn(word, said)

    def picture(self, *blocks, words=(), width=640):
        drawn, size = scene.picture(list(blocks), svg.measure, width)
        self.tidy(drawn, size, words)
        return drawn, size


class Tables(Laid):
    def test_a_plain_table(self):
        made = read.table("title: Rivers\nRiver | Length\nVolga | 3530\nRhine | 1230")
        self.assertEqual((made.title, made.head, made.rows), ("Rivers", ("River", "Length"), (("Volga", "3530"), ("Rhine", "1230"))))

    def test_what_stands_around_a_table_is_left_out(self):
        made = read.table("Here is the table:\n```\n| **A** | B |\n|:---|---:|\n| 1 | 2 |\n```\nI hope this helps!")
        self.assertEqual((made.head, made.rows), (("A", "B"), (("1", "2"),)))

    def test_other_marks_between_the_cells(self):
        self.assertEqual(read.table('Name,Price\n"Tea, green",3\nMilk,2').rows, (("Tea, green", "3"), ("Milk", "2")))
        self.assertEqual(read.table("Name\tPrice\nTea\t3").rows, (("Tea", "3"),))

    def test_an_empty_cell_at_the_end_of_a_line(self):
        made = read.table("Pros | Cons\nQuiet | Expensive\nCheap to drive |\n | Few stations")
        self.assertEqual(made.rows, (("Quiet", "Expensive"), ("Cheap to drive", ""), ("", "Few stations")))
        self.assertEqual(read.table("| | Cats |\n|---|---|\n| Care | |\n| Noise | little |").rows, (("Care", ""), ("Noise", "little")))

    def test_a_table_without_rows_is_refused_with_a_hint(self):
        with self.assertRaisesRegex(ValueError, "one line for each row"):
            read.table("I cannot make a table of this.")

    def test_long_words_and_many_columns_stay_inside(self):
        self.picture(Table(("What", "How much"), ((LONG, "1"), ("short", LONG))))
        rows = tuple(tuple(f"value {i * k}" for i in range(9)) for k in range(12))
        self.picture(Table(tuple(f"Column {i}" for i in range(9)), rows, "Wide"))


class Charts(Laid):
    def test_what_small_models_write(self):
        for text, names, rows in (
                ("chart: bar\ntitle: Sales\nunit: euros\nMonth | Sales\nJanuary | 120\nFebruary | 95", ("January", "February"), [(120, 95)]),
                ("```\nBar chart\nTokyo: 37.4 million\nDelhi: 31 million\n```", ("Tokyo", "Delhi"), [(37400000, 31000000)]),
                ("chart: bar\nunit: million people\nTokyo | 37.4 million\nDelhi | 31 million", ("Tokyo", "Delhi"), [(37.4, 31)]),
                ("chart: line\nYear | Tea | Coffee\n2021 | 1 | 4\n2022 | - | 5", ("2021", "2022"), [(1, None), (4, 5)]),
                ("chart: pie\nRent | $1,250.50\nFood | $400", ("Rent", "Food"), [(1250.5, 400)]),
                ("tipo: barras\nenero | 1,5\nfebrero | 2,25", ("enero", "febrero"), [(1.5, 2.25)]),
                ("chart: bar\nunit: millions\nCountry | China (millions) | India (millions) | Peru (millions)\n"
                 "China | 1425 | 1425 | 34\nIndia | 1428 | 1428 | 34\nPeru | 34 | 34 | 34",
                 ("China", "India", "Peru"), [(1425, 1428, 34)]),
                ("chart: bar\nCountry | India | China | Peru\nIndia | 1428 | - | -\nChina | - | 1425 | -\nPeru | - | - | 34",
                 ("India", "China", "Peru"), [(1428, 1425, 34)]),
                ("chart: line\nunit: °C\nMes | Enero | Febrero | Marzo\nEnero | 22.5\nFebrero | 23\nMarzo | 21",
                 ("Enero", "Febrero", "Marzo"), [(22.5, 23, 21)])):
            with self.subTest(text):
                made = read.chart(text)
                self.assertEqual((made.names, [row for _, row in made.series]), (names, rows))

    def test_the_kind_is_kept_in_both_languages(self):
        for said, kind in (("pie", "pie"), ("gráfico de torta", "pie"), ("barras horizontales", "horizontal bar"), ("línea", "line"),
                           ("scatter plot", "dots")):
            body = "1 | 2\n2 | 3" if kind == "dots" else "a | 1\nb | 2"
            self.assertEqual(read.chart(f"chart: {said}\n{body}").kind, kind)

    def test_no_number_is_guessed(self):
        for text, hint in (("chart: bar\nTokyo | many", "not one number"), ("chart: bar\nMonth | a | b\nMay | 1", "2 columns|columns are"),
                           ("chart: bar\nA | 1.234\nB | 2.345", "not clear whether"), ("chart: bar\nTokyo | 5 to 7", "not one number"),
                           ("chart: bar\nA | 5 kg\nB | 300 g", "different units"), ("chart: radar\nA | 5", "no chart")):
            with self.subTest(text), self.assertRaisesRegex(ValueError, hint):
                read.chart(text)

    def test_every_kind_with_one_and_with_many_points(self):
        for kind in CHARTS:
            for count in (1, 2, 5, 12, 40, 200):
                names = list(range(count)) if kind == "dots" else [f"Name {i}" for i in range(count)]
                with self.subTest(kind=kind, count=count):
                    self.picture(number_line(kind, names, [math.sin(i) * 50 + 60 for i in range(count)], title="Many", unit="km"))

    def test_negative_missing_equal_and_huge_values(self):
        names = ["North", "South", "East", "West"]
        for kind in CHARTS:
            for row in ([-5, 3, -1, 2], [-5, -3, -1, -2], [4, None, 6, None], [0, 0, 0, 0], [7, 7, 7, 7], [1, 1e9, 3e9, 5e12],
                        [0.00012, 0.0003, 0.0001, 0.0002]):
                with self.subTest(kind=kind, row=row):
                    self.picture(number_line(kind, [1, 2, 3, 4] if kind == "dots" else names, row, title="T"))

    def test_several_series_and_very_long_names(self):
        rows = [[(i * k) % 17 + 1 for i in range(6)] for k in (3, 5, 7)]
        for kind in CHARTS:
            for name in ("Item {}", LONG + " {}", "The {}. very long name of a thing that nobody can remember"):
                names = [name.format(i) for i in range(6)]
                with self.subTest(kind=kind, names=names[0]):
                    self.picture(number_line(kind, range(6) if kind == "dots" else names, *rows, title="Three of them", unit="points"))

    def test_the_length_of_a_bar_is_its_value(self):
        drawn, _ = self.picture(number_line("bar", ["a", "b"], [10, 40]), words=("10", "40"))
        tall = sorted(self.box_of(shape)[3] for shape in drawn if shape["kind"] == "path" and shape.get("fill"))
        self.assertAlmostEqual(tall[-1] / tall[-2], 4, delta=0.2)

    def test_a_list_in_the_request_itself(self):
        for text, names, numbers, unit in (
                ("rent 950, food 420 and other 180", ("rent", "food", "other"), (950, 420, 180), ""), ("3, 5 and 9", ("1", "2", "3"), (3, 5, 9), ""),
                ("rent $950, food $420", ("rent", "food"), (950, 420), "$"),
                ("40% rent, 30% food, 30% other", ("rent", "food", "other"), (40, 30, 30), "%"),
                ("12 apples; 5 pears", ("apples", "pears"), (12, 5), ""),
                ("Q1 100, Q2 150, Q3 90 euros", ("Q1", "Q2", "Q3"), (100, 150, 90), "euros"),
                ("2021: 12.5, 2022: 1,500, 2023: 9", ("2021", "2022", "2023"), (12.5, 1500, 9), ""),
                ("May 12k, June 1.5k", ("May", "June"), (12000, 1500), ""),
                ("North -3 °C, South 5 °C", ("North", "South"), (-3, 5), "°C"),
                ("rent 1 200, food 420", None, None, None), ("3,5,9 and 12", None, None, None),
                ("sales in 2022 and 2023", None, None, None), ("2022 and 2023", None, None, None), ("5 and 12 million", None, None, None),
                ("the five largest countries", None, None, None), ("Ana 3, Ana 5", None, None, None), ("rent 950", None, None, None)):
            with self.subTest(text):
                self.assertEqual(read.pairs(text), names and (names, numbers, unit))
        self.assertEqual(read.pairs("enero 3,5, febrero 1.200 y marzo 4 mm", comma=True), (("enero", "febrero", "marzo"), (3.5, 1200, 4), "mm"))

    def test_large_numbers_are_short_where_they_do_not_fit(self):
        people = [1439323700, 1428627663, 339992507, 277534122, 216416983]
        self.picture(number_line("bar", ["China", "India", "United States", "Indonesia", "Brazil"], people), words=("1 439M", "340M"), width=380)
        self.picture(number_line("horizontal bar", ["China", "India", "United States", "Indonesia", "Brazil"], people), words=("1 439 323 700",))

    def test_the_slices_of_a_pie_are_named_with_their_shares(self):
        self.picture(number_line("pie", ["Rent", "Food"], [750, 250], unit="€"), words=("Rent", "Food", "75%", "25%", "€750"))

    def test_the_total_is_no_slice(self):
        self.assertEqual(read.chart("chart: pie\nRent | 50%\nFood | 30%\nOther | 20%\nTotal | 100%").names, ("Rent", "Food", "Other"))
        self.assertEqual(read.chart("chart: bar\nRent | 50\nFood | 30\nTotal | 80").names, ("Rent", "Food", "Total"))

    def test_a_pie_that_cannot_be_read_becomes_bars(self):
        drawn, _ = self.picture(number_line("pie", "abcdefgh", [5, 4, 3, 2, 2, 1, 1, 1]))
        self.assertEqual(len({shape["fill"] for shape in drawn if shape["kind"] == "path" and shape.get("fill")}), 1)


class Diagrams(Laid):
    def test_what_small_models_write(self):
        for text, links in (
                ("Boil water -> Add tea\nAdd tea -> Wait", [("Boil water", "Add tea", ""), ("Add tea", "Wait", "")]),
                ("A --> B --> C", [("A", "B", ""), ("B", "C", "")]),
                ("1. Start → Work\n2. Work → End", [("Start", "Work", ""), ("Work", "End", "")]),
                ("graph TD\nA[Ready?] -->|yes| B(Go on)\nB --> A\nA -- not yet --> C",
                 [("Ready?", "Go on", "yes"), ("Go on", "Ready?", ""), ("Ready?", "C", "not yet")]),
                ("The sea warms -> Vapour rises\nThe vapour rises -> Clouds form",
                 [("The sea warms", "Vapour rises", ""), ("Vapour rises", "Clouds form", "")]),
                ("Is it cold? -> Yes | Stay in\nIs it cold? -> No | Go out", [("Is it cold?", "Stay in", "Yes"), ("Is it cold?", "Go out", "No")]),
                ("¿Llueve? -> Sí | Me quedo\n¿Llueve? -> No | Salgo", [("¿Llueve?", "Me quedo", "Sí"), ("¿Llueve?", "Salgo", "No")]),
                ("Mix -> Bake | yes\nBake -> Eat | yes", [("Mix", "Bake", ""), ("Bake", "Eat", "")])):
            with self.subTest(text):
                self.assertEqual(list(read.diagram(text).links), links)

    def test_what_is_no_diagram_is_refused_with_a_hint(self):
        for text in ("", "Water rises, clouds form and it rains.", "Boil water\nAdd tea\nWait", "Boil water ->"):
            with self.subTest(text), self.assertRaises(ValueError):
                read.diagram(text)

    def boxes(self, drawn):
        return [self.box_of(shape) for shape in drawn if shape["kind"] == "box" and shape.get("fill") in (diagrams.TINT, diagrams.ASK)]

    def check(self, links):
        made = Diagram(tuple((a, b, "") if len(link) == 2 else link for link in links for a, b in [link[:2]]), "Title")
        drawn, _ = self.picture(made)
        boxes = self.boxes(drawn)
        self.assertEqual(len(boxes), len(made.boxes))
        for i, a in enumerate(boxes):
            for b in boxes[i + 1:]:
                across, down = self.shares(a, b)
                self.assertFalse(across > 0.5 and down > 0.5, "two boxes overlap")
        # A line may only touch the two boxes it joins, never run through another one.
        for shape in drawn:
            if shape["kind"] == "path" and not shape.get("fill") and shape.get("line") == diagrams.ARROW:
                inside = [box for box in boxes
                          if any(box[0] + 3 < x < box[0] + box[2] - 3 and box[1] + 3 < y < box[1] + box[3] - 3 for x, y in shape["points"])]
                self.assertEqual(inside, [], "an arrow runs through a box")

    def test_chains_trees_cycles_and_knots(self):
        chain = [(f"Step {i}", f"Step {i + 1}") for i in range(24)]
        self.check(chain)
        self.check([(f"b{i // 3}", f"b{i}") for i in range(1, 25)])
        for count in (2, 3, 5, 8, 12):
            self.check([(f"Stage {i}", f"Stage {(i + 1) % count}") for i in range(count)])
        self.check([("a", "a", "again"), ("a", "b", "on"), ("b", "a", "back"), ("b", "c", "a longer note on this arrow")])
        self.check([("Hub", f"Part {i}") for i in range(12)] + [(f"Part {i}", "Hub") for i in range(0, 12, 3)])

    def test_any_net_of_up_to_twenty_five_boxes(self):
        dice = random.Random(7)
        for turn in range(25):
            count = dice.randint(2, 25)
            words = "water", "sun", "a", "production", "to", "Verwaltungsgebäude"
            names = [" ".join([*dice.choices(words, k=dice.randint(1, 5)), str(i)]) for i in range(count)]
            links = {(names[i], names[dice.randrange(i)]) if dice.random() < 0.3 and i else (names[i], names[(i + 1) % count]) for i in range(count)}
            links |= {(dice.choice(names), dice.choice(names), dice.choice(("", "yes", "a few words"))) for _ in range(dice.randint(0, 6))}
            with self.subTest(turn=turn):
                self.check(sorted({link[:2]: link for link in sorted(links)}.values()))

    def test_very_long_words_are_broken(self):
        self.check([(LONG, "b"), ("b", LONG + " " + LONG)])

    def test_who_stands_above_whom(self):
        drawn, _ = scene.picture([Diagram((("Ana", "Luis", ""), ("Ana", "Marta", "")), "", "down")], svg.measure)
        top = {shape["text"]: shape["y"] for shape in drawn if shape["kind"] == "text"}
        self.assertLess(top["Ana"], min(top["Luis"], top["Marta"]))
        self.assertEqual(top["Luis"], top["Marta"])


class Others(Laid):
    def test_timelines(self):
        made = read.timeline("title: Space\n1957 | Sputnik 1\n12 April 1961: A human in space\n- 1969 - Apollo 11 | lands on the Moon")
        self.assertEqual(made.items, (("1957", "Sputnik 1"), ("12 April 1961", "A human in space"), ("1969", "Apollo 11. lands on the Moon")))
        self.picture(made, words=("Space", "1957", "A human in space"))
        made = read.timeline("Year | Event\n---|---\n1810 | The revolution\nToday | We remember it")
        self.assertEqual(made.items, (("1810", "The revolution"), ("Today", "We remember it")))
        self.assertEqual(read.timeline("Morning | I wake up\nNoon | Lunch").items, (("Morning", "I wake up"), ("Noon", "Lunch")))
        self.picture(Timeline(tuple((f"{1900 + i}", f"{LONG} " * (i % 3 + 1)) for i in range(20))))
        with self.assertRaises(ValueError):
            read.timeline("The space race was long.")

    def test_steps(self):
        made = read.steps("title: Tea\nStep 1: Boil water\nStep 2: Add the tea\n3. Wait")
        self.assertEqual((made.title, made.items), ("Tea", ("Boil water", "Add the tea", "Wait")))
        self.picture(Steps(tuple(f"{LONG} number {i}" for i in range(9)), 3))
        with self.assertRaisesRegex(ValueError, "not 20"):
            read.steps("\n".join(f"Do thing {i}" for i in range(20)))

    def test_text_in_every_form(self):
        text = "# Heading\nA line with **bold** and `code`.\n\n- one\n  - two\n1. three\n> said\n```\ncode   here\n```\n"
        self.picture(Text(text + LONG * 3), words=("Heading", "bold", "three"))
        self.picture(Text("日本語のテキストは空白がなくても折り返されます。" * 6))
        self.picture(Text("call Marta at 5"), words=("call Marta at 5",))


class Sketches(Laid):
    def kinds(self, text):
        return [part.kind for part in read.sketch(text).parts if part.kind != "text" and not (part.kind == "box" and part.at[2] == 100)]

    def test_places_and_things_in_both_languages(self):
        self.assertEqual(sorted(self.kinds("sky: sun\nground: tree, house")), ["house", "sun", "tree"])
        self.assertEqual(sorted(self.kinds("cielo: sol\nsuelo: dos árboles, casa roja, gato pequeño")), ["cat", "house", "sun", "tree", "tree"])
        self.assertEqual(sorted(self.kinds("agua: peces\ntree and dog")), ["dog", "fish", "fish", "fish", "tree"])
        self.assertEqual(self.kinds("ground: christmas tree, ice cream"), ["christmas", "icecream"])

    def test_the_sun_does_not_stand_on_the_ground(self):
        parts = {part.kind: part for part in read.sketch("ground: sun, house").parts}
        self.assertLess(parts["sun"].at[1], parts["house"].at[1])

    def test_colours_sizes_and_names(self):
        parts = {part.kind: part for part in read.sketch('ground: large dog #336699, small cat black "Tom"').parts}
        self.assertEqual((parts["dog"].color, parts["cat"].color, parts["text"].words), ("#336699", sketches.COLORS["black"], "Tom"))
        self.assertGreater(parts["dog"].at[3], 2 * parts["cat"].at[3])

    def test_colours_go_with_their_things_in_spanish(self):
        made = read.sketch("suelo: flor roja, 2 globos azules, casas blancas, vaca negra, auto verde oscuro, perro marrón, mesa")
        colors = {part.kind: part.color for part in made.parts if part.kind != "box"}
        dark = colors.pop("car")
        self.assertEqual(colors, {**{thing: sketches.COLORS[color] for thing, color in (("flower", "red"), ("balloon", "blue"), ("house", "white"),
                                                                                       ("cow", "black"), ("dog", "brown"))}, "table": ""})
        self.assertNotIn(dark, ("", sketches.COLORS["green"]))

    def test_a_background_is_a_colour_or_what_stands_there(self):
        self.assertEqual(read.sketch("background: light blue\nground: tree").back, read.color_in("light blue"))
        for back in ("red balloon, blue balloon", "blue sky, yellow house", "white mountains"):
            made = read.sketch(f"background: {back}\nground: tree")
            self.assertEqual(made.back, "", back)
            self.assertGreater(len([part for part in made.parts if part.kind != "box"]), 1, back)

    def test_what_is_near_stands_in_front_of_what_is_far(self):
        for near in ("road: car red, bus yellow", "ground: cat, 3 chickens", "beach: crab", "ground: tree, house"):
            made = read.sketch(f"back: building tall, building, 3 trees, 3 houses\n{near}").parts
            feet = [part.at[1] + part.at[3] / 2 for part in made if part.kind != "box"]
            self.assertGreater(min(feet[8:]), max(feet[:8]), near)

    def test_a_name_stands_below_its_thing(self):
        for text in ('sky: sun "Sol"\nground: house', 'sky: sun\nground: tree, dog "Rex", house', 'middle: robot "R2"'):
            parts = read.sketch(text).parts
            (name,), things = [part for part in parts if part.kind == "text"], {part.kind: part for part in parts}
            thing = things[{"Sol": "sun", "Rex": "dog", "R2": "robot"}[name.words]]
            self.assertAlmostEqual(name.at[0], thing.at[0], delta=0.1)
            self.assertGreater(name.at[1], thing.at[1] + thing.at[3] / 2)

    def test_every_planet_has_its_name(self):
        for text, names in (("night:\nmiddle: sun, earth, mars, saturn", {"Earth", "Mars", "Saturn"}),
                            ("noche: sol, Tierra, Júpiter", {"Tierra", "Júpiter"})):
            self.assertEqual({part.words for part in read.sketch(text).parts if part.words}, names)

    def test_moon_and_stars_make_a_night_and_snow_is_the_ground(self):
        made = read.sketch("sky: moon, star\nground: snow, snowman")
        self.assertLess(sketches.light(made.back), 60)
        grounds = [part for part in made.parts if part.kind == "box"]
        self.assertEqual(len(grounds), 1)
        self.assertNotEqual(read.sketch("sky: sun\nground: snow, snowman").back, made.back)

    def test_what_nobody_can_draw_is_told(self):
        self.assertEqual(read.sketch("ground: tree, zeppelin").missing, ("zeppelin",))
        with self.assertRaises(read.Unknown) as caught:
            read.sketch("title: A platypus\nmiddle: platypus")
        self.assertEqual(caught.exception.names, ("platypus",))
        with self.assertRaises(ValueError):
            read.sketch("I would love to draw something for you today, but I am not sure what.")

    def test_every_ready_thing_is_whole_and_in_its_place(self):
        for name, (_, shape, _) in sketches.PARTS.items():
            with self.subTest(name):
                wide, tall = (50, 50 / shape) if shape > 1 else (50 * shape, 50)
                drawn = sketches.thing(sketches.Part(name, (50, 36, wide, tall)), 1, ["#ffffff"])
                x, y, w, h = shapes.bounds(drawn)
                self.assertTrue(w > wide * 0.6 and h > tall * 0.7, f"{name} does not fill its place")
                self.assertTrue(x > 50 - wide * 0.58 and x + w < 50 + wide * 0.58, f"{name} is too wide for its place")
                self.assertTrue(y > 36 - tall * 0.6 and y + h < 36 + tall * 0.6, f"{name} is too tall for its place")

    def test_scenes_of_all_kinds(self):
        dice, names = random.Random(3), [name for name, (*_, pieces) in sketches.PARTS.items() if pieces]
        for turn in range(60):
            thing = lambda: dice.choice(("", "small ", "large ")) + dice.choice(names) + dice.choice(("", "", ' "Some name"'))
            places = dice.sample(("sky", "night", "back", "middle", "ground", "road", "beach", "snow", "water", "floor"), dice.randint(1, 4))
            lines = [f"{place}: " + ", ".join(thing() for _ in range(dice.randint(1, 7))) for place in places]
            made = read.sketch("\n".join(lines))
            with self.subTest("\n".join(lines)):
                things = [part for part in made.parts if part.kind not in ("text", "box", "star") and part.at[2] < 100]
                for part in things:
                    x, y, w, h = part.at
                    self.assertTrue(x - w / 2 >= -0.1 and x + w / 2 <= 100.1 and y - h / 2 >= -0.1 and y + h / 2 <= sketches.SCENE + 0.1, part)
                rows = {}
                for part in things:
                    rows.setdefault(round(part.at[1] + part.at[3] / 2, 1), []).append(part)
                for row in rows.values():
                    row.sort(key=lambda part: part.at[0])
                    for a, b in zip(row, row[1:]):
                        self.assertGreater(b.at[0] - b.at[2] / 2, a.at[0] + a.at[2] / 2 - 0.1, f"{a} covers {b}")
                self.picture(made)


class Files(Laid):
    BLOCKS = [read.chart("chart: line\ntitle: A & B <c>\nMonth | x\nMay | 1\nJune | 3"),
              Table(("a", "b"), (("1 < 2", "\x07 \U0001f600 &"),), "Signs"), read.diagram("title: Way\na -> b | yes & no"),
              read.sketch("ground: tree"), read.timeline("1957 | Sputnik\n1969 | Apollo"), Steps(("One", "Two")),
              Text("Read [this](https://example.org/?a=1&b=2) and `a < b`.")]

    def test_a_picture_is_a_whole_svg_file(self):
        for block in self.BLOCKS:
            with self.subTest(type(block).__name__):
                drawn, size = scene.picture([block], svg.measure)
                tree = ET.fromstring(svg.svg(drawn, size, title="A <title> & more"))
                self.assertEqual(tree.get("viewBox"), f"0 0 {size[0]} {size[1]}")
                words = [shape["text"] for shape in drawn if shape["kind"] == "text"]
                self.assertEqual(len([one for one in tree.iter() if one.tag.endswith("}text")]), len(words))

    def test_measuring_follows_the_letters(self):
        texts = [{"text": text, "size": 20, "bold": heavy} for text, heavy in (("iiii", False), ("WWWW", False), ("iiii", True))]
        thin, wide, bold = (width for width, _ in svg.measure(texts))
        self.assertLess(thin, wide / 2)
        self.assertGreaterEqual(bold, thin)


if __name__ == "__main__":
    unittest.main()
