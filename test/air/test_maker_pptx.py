"""Presentations: every slide holds what it should, nothing leaves its place, and the file is one that PowerPoint and LibreOffice accept.

python test/air/test_maker_pptx.py – without a model, a window or a network, in a few seconds. What overflows is measured in the finished file.
"""
import io
import pathlib
import posixpath
import re
import sys
import tempfile
import unittest
from xml.etree import ElementTree
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air.basics import words
from air.canvas import svg
from air.canvas.paper import Ruler
from air.maker import parts, pptx

A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
RULER, PIXEL = Ruler(svg.measure), 9525
DECK = """# Bees in the city
A talk for the garden club

# Slide 2: They feed us
- They **pollinate** a third of what we eat
- A hive holds up to [Number] bees
  - most of them are workers
Notes: Say hello first.

# What we need
- **A roof**: flat, quiet and with sun in the morning.
- **Two hives**: one alone is too great a risk.
- **Time**: half an hour each week, from April to September.

# The park gives most
The roof is small but steady.
```chart
chart: bar
unit: kg
Place | Honey
Park | 340.5
Roof | 41
```

# The first year costs 355.50 €
| Thing | Price (€) |
|---|---|
| Hive | 120 |
| Total | 355.50 |

# How a harvest works
```diagram
Open the hive -> Is it full?
Is it full? -> Take the frames | yes
Is it full? -> Close it | no
```

# Come on Saturday
"""


def deck(text):
    paper = parts.paper(text)
    return paper.title, pptx.deck(paper.title, paper.parts)


class File:
    """A presentation, read as another program reads it."""

    def __init__(self, data):
        with zipfile.ZipFile(io.BytesIO(data)) as file:
            self.names = file.namelist()
            self.trees = {name: ElementTree.fromstring(file.read(name)) for name in self.names if name.endswith((".xml", ".rels"))}
        self.slides = [f"ppt/slides/slide{i}.xml" for i in range(1, sum("slides/slide" in name for name in self.names) + 1) if
                       f"ppt/slides/slide{i}.xml" in self.names]

    def links(self, part):
        """{id: (kind, the part or address it leads to)}"""
        folder, name = posixpath.split(part)
        tree = self.trees.get(posixpath.join(folder, "_rels", name + ".rels"), ())
        return {each.get("Id"): (each.get("Type").rpartition("/")[2], each.get("Target") if each.get("TargetMode") == "External"
                                 else posixpath.normpath(posixpath.join(folder, each.get("Target")))) for each in tree}

    def layout(self, slide):
        return next(target for kind, target in self.links(slide).values() if kind == "slideLayout")

    def places(self, part):
        """{(kind, index): shape} of the places for text."""
        return {(each.get("type", ""),
                 each.get("idx", "")): shape for shape in self.trees[part].iter(f"{P}sp") if (each := shape.find(f".//{P}ph")) is not None}

    def words(self, i):
        return "\n".join("".join(t.text or "" for t in p.iter(f"{A}t")) for p in self.trees[self.slides[i - 1]].iter(f"{A}p"))


def box(shape):
    """(x, y, width, height) in pixels, or nothing when the shape leaves this to its pattern."""
    place = shape.find(f"{P}spPr/{A}xfrm")
    return None if place is None else tuple(int(value) / PIXEL for value in (*place[0].attrib.values(), *place[1].attrib.values()))


class Whole(unittest.TestCase):
    def test_all_parts_are_named_linked_and_there(self):
        file = File(pptx.build(*deck(DECK)))
        self.assertEqual(file.names[0], "[Content_Types].xml")
        self.assertEqual(len(file.names), len(set(file.names)))
        kinds = {each.get("PartName", "")[1:] for each in file.trees["[Content_Types].xml"]}
        for name in file.names:
            if name.startswith("ppt/") and name.endswith(".xml"):
                self.assertIn(name, kinds)
            for kind, target in file.links(name).values():
                self.assertTrue(target in file.names or "://" in target, f"{name} leads to {target}")
        for name, tree in file.trees.items():
            known = file.links(name)
            for each in tree.iter():
                for key, value in each.attrib.items():
                    if key.startswith(R):
                        self.assertIn(value, known, name)

    def test_every_place_for_text_belongs_to_the_pattern_of_its_slide(self):
        """Only then the owner can change the layout or the design and everything follows."""
        file = File(pptx.build(*deck(DECK)))
        self.assertEqual(len(file.slides), 7)
        for slide in file.slides:
            own, pattern = file.places(slide), file.places(file.layout(slide))
            index = {number for _, number in pattern}
            for kind, number in own:
                self.assertTrue((kind, number) in pattern or kind == "" and number in index,
                                f"{slide}: {kind} {number} is not in {file.layout(slide)}")
            ids = [each.get("id") for each in file.trees[slide].iter(f"{P}cNvPr")]
            self.assertEqual(len(ids), len(set(ids)), slide)

    def test_every_layout_can_be_used_by_the_owner(self):
        file = File(pptx.build(*deck(DECK)))
        master = "ppt/slideMasters/slideMaster1.xml"
        layouts = [target for kind, target in file.links(master).values() if kind == "slideLayout"]
        self.assertEqual(len(layouts), len(file.trees[master].find(f"{P}sldLayoutIdLst")))
        names = [file.trees[each].find(f"{P}cSld").get("name") for each in layouts]
        self.assertEqual(len(names), len(set(names)))
        for each in layouts:
            self.assertTrue(any(kind in ("title", "ctrTitle") for kind, _ in file.places(each)), f"{each} has no title")
        for i, (_, form) in enumerate(zip(file.slides, [slide.form for slide in deck(DECK)[1]])):
            self.assertEqual(file.trees[file.layout(file.slides[i])].find(f"{P}cSld").get("name"), form)


class Content(unittest.TestCase):
    def test_each_slide_gets_the_form_that_suits_it(self):
        forms = [slide.form for slide in deck(DECK)[1]]
        self.assertEqual(forms, ["Title", "Text", "3 columns", "Text and picture", "Title only", "Title only", "Statement"])

    def test_the_words_stand_on_their_slides(self):
        file = File(pptx.build(*deck(DECK)))
        self.assertEqual(file.words(1).split("\n"), ["Bees in the city", "A talk for the garden club"])
        self.assertIn("They feed us\nThey pollinate a third of what we eat\nA hive holds up to [Number] bees\nmost of them are workers",
                      file.words(2))
        self.assertIn("A roof\nFlat, quiet and with sun in the morning.", file.words(3))
        self.assertIn("355.50", file.words(5))
        self.assertIn("Take the frames", file.words(6))
        self.assertTrue(file.words(7).startswith("Come on Saturday"))
        self.assertTrue(all(file.words(i).endswith(f"\nBees in the city\n{i}") for i in range(2, 8)), "the name and the number stand on every slide")

    def test_notes_are_for_the_speaker_only(self):
        file = File(pptx.build(*deck(DECK)))
        self.assertNotIn("hello", " ".join(file.words(i) for i in range(1, 8)))
        (notes,) = [name for name in file.names if re.fullmatch(r"ppt/notesSlides/\w+\.xml", name)]
        self.assertIn("Say hello first.", "".join(t.text for t in file.trees[notes].iter(f"{A}t")))
        self.assertEqual([target for kind, target in file.links(notes).values() if kind == "slide"], ["ppt/slides/slide2.xml"])

    def test_no_word_is_lost(self):
        """The builder of the files compares them with the text, and refuses a file that lacks a part of it."""
        sentence = "Every garden needs somebody who carries pollen between the blossoms. "
        for text in (DECK, f"# Bees\n{sentence * 12}\n\n# Why\n- one\n- two", "# Bees\n## For the club\n\n# Why\n- one\n- two",
                     "# Bees\n- They pollinate\n- They make honey\n- They need flowers\n- They sleep in winter\n- They dance\n\n# Why\n- one\n- two",
                     f"# {sentence * 3}\n```\nls -la folder\n```\n\n# {sentence * 4}\n1. one\n2. two\n\n> {sentence}",
                     f"# Bees\n\n# Why\n### Small title\n{sentence}\n### Another\n{sentence}\n- [ ] open\n- [x] closed\nNotes: {sentence}"):
            paper = parts.paper(text)
            with tempfile.TemporaryDirectory() as folder:
                path = pathlib.Path(folder, "a.pptx")
                path.write_bytes(pptx.build(paper.title, pptx.deck(paper.title, paper.parts)))
                known = " ".join(pptx.read(path))
            texts = "\n".join([paper.title, *(part.text for part in paper.parts if isinstance(part, parts.Text))])
            asked = [word for line in texts.split("\n") for word in words(parts.bare(line))]
            self.assertEqual(set(asked) - set(words(known)) - {"slide", "notes", "x"}, set(), text[:60])

    def test_a_small_file_that_would_fill_the_memory_is_not_unpacked(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder, "a.pptx")
            with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as file:
                file.writestr("ppt/slides/slide1.xml", b" " * 50_000_001)
            self.assertLess(path.stat().st_size, 100_000)
            with self.assertRaisesRegex(ValueError, "slide1.xml is too large"):
                pptx.read(path)

    def test_what_is_missing_is_marked(self):
        file = File(pptx.build(*deck(DECK)))
        marked = [run for run in file.trees["ppt/slides/slide2.xml"].iter(f"{A}r") if run.find(f"{A}rPr/{A}highlight") is not None]
        self.assertEqual([run.find(f"{A}t").text for run in marked], ["[Number]"])

    def test_signs_that_mean_something_in_a_file(self):
        title, slides = deck('# A & B <c> "d"\n\n# x < y & z\n- a <b>bold</b> & "quoted" \x07 end\n- https://example.org/?a=1&b=2\n- `if a < b:`\n')
        file = File(pptx.build(title, slides))
        self.assertIn('A & B <c> "d"', file.words(1))
        self.assertIn('x < y & z\na bold & "quoted"  end', file.words(2))
        self.assertIn(("hyperlink", "https://example.org/?a=1&b=2"), file.links("ppt/slides/slide2.xml").values())

    def test_what_small_models_get_wrong(self):
        for text, titles in (
                ("Here is your presentation:\n\n# Tea\n\n## Slide 1: Green\n- mild\n- fresh\n\n## Slide 2: Black\n- strong\n- dark",
                 ["Tea", "Green", "Black"]),
                ("# Té\n\n**Diapositiva 1: Verde**\n- suave\n- fresco\n\n**Diapositiva 2: Negro**\n- fuerte\n- oscuro", ["Té", "Verde", "Negro"]),
                ("# Tea\n\n# Tea\n\n# Green\n- mild\n- fresh\n---\n# Black\n- strong\n- dark\n", ["Tea", "Green", "Black"]),
                ("```markdown\n# Tea\n\n# Green\n- mild\n- fresh\n```", ["Tea", "Green"])):
            self.assertEqual([slide.title for slide in deck(text)[1]], titles)
        _, slides = deck("# Té\n\n# Verde\n- suave\n**Notas del orador:** Saludar primero.\n")
        self.assertEqual((slides[1].notes, len(slides[1].lines)), ("Saludar primero.", 1))

    def test_a_paragraph_that_was_made_a_title(self):
        long = "This is a paragraph that a model wrote behind the sign for a title, and nobody in the last row could ever read it like that, " * 2
        slide = deck(f"# T\n\n# {long}\n- a\n- b\n- c")[1][1]
        self.assertLess(len(slide.title), 80)
        self.assertEqual(slide.lines[0].words, long.strip())

    def test_little_or_nothing(self):
        for title, blocks in (("", []), ("Only a name", []), ("", [parts.Text("One sentence without a title.")]),
                              ("T", [parts.Text("# Heading alone")])):
            slides = pptx.deck(title, blocks)
            self.assertTrue(slides)
            self.assertEqual(len(File(pptx.build(title, slides)).slides), len(slides))

    def test_spanish(self):
        title, slides = deck("# Compostar en el edificio\n\n# La mitad de la basura es comida\n- Cáscaras, yerba y ñoquis\n- Qué más\n")
        file = File(pptx.build(title, slides, "es"))
        self.assertIn("Cáscaras, yerba y ñoquis", file.words(2))
        self.assertEqual({run.get("lang") for run in file.trees["ppt/slides/slide2.xml"].iter(f"{A}rPr")} - {"en-US"}, {"es-ES"})


class Room(unittest.TestCase):
    """The finished file is measured: each text in the box that it really gets."""
    WORDS = "Bees have lived in cities for as long as there have been gardens and roofs with flowers on them "

    def left(self, shape, room):
        """How much of the height of its box the text of a shape leaves free."""
        body = shape.find(f"{P}txBody")
        inset = lambda side: int(body[0].get(f"{side}Ins", 91440 if side in "lr" else 45720)) / PIXEL
        style, tall = self.style, 0.0
        for paragraph in body.findall(f"{A}p"):
            look = paragraph.find(f"{A}pPr")
            sizes = [int(each.get("sz")) / 100 for each in paragraph.iter(f"{A}rPr") if each.get("sz")] or [style]
            letter = max(sizes) * 4 / 3
            wide = room[2] - inset("l") - inset("r") - (int(look.get("marL", 0)) / PIXEL if look is not None else 0)
            after = paragraph.find(f"{A}pPr/{A}spcAft/{A}spcPts")
            for row in "".join("\n" if each.tag == f"{A}br" else each.text or "" for each in paragraph.iter() if each.tag in (f"{A}t",
                                                                                                                              f"{A}br")).split("\n"):
                tall += len(RULER.wrap(row, wide, letter) or [1]) * letter * 1.22
            tall += int(after.get("val")) / 100 * 4 / 3 if after is not None else 0
        return room[3] - inset("t") - inset("b") - tall

    def check(self, text):
        title, slides = deck(text)
        file = File(pptx.build(title, slides))
        for i, name in enumerate(file.slides, 1):
            pattern = file.places(file.layout(name)) | {(kind, number): shape for (kind, number),
                                                        shape in file.places("ppt/slideMasters/slideMaster1.xml").items()
                                                        if (kind, number) == ("title", "")}
            for shape in file.trees[name].iter(f"{P}sp"):
                place = shape.find(f".//{P}ph")
                key = (place.get("type", ""), place.get("idx", "")) if place is not None else None
                like = pattern.get(key)
                room = box(shape) or (box(like) if like is not None else None)
                if room is None and key == ("title", ""):
                    room = box(file.places("ppt/slideMasters/slideMaster1.xml")["title", ""])
                if room is None or key and key[0] in ("ftr", "sldNum"):
                    continue
                x, y, wide, tall = room
                self.assertTrue(-1 <= x and -1 <= y and x + wide <= pptx.WIDE + 1 and y + tall <= pptx.TALL + 1, f"slide {i}: {room} lies outside")
                said = "".join(t.text or "" for t in shape.iter(f"{A}t"))
                if said and shape.find(f"{P}txBody") is not None and (key or shape.find(f"{P}nvSpPr/{P}cNvPr").get("name") == "Text"):
                    usual = like.find(f".//{A}defRPr") if like is not None else None
                    self.style = int(usual.get("sz")) / 100 if usual is not None else 34 if key == ("title", "") else 28
                    if like is not None and shape.find(f"{P}txBody")[0].attrib == {} and like.find(f"{P}txBody") is not None:
                        shape.find(f"{P}txBody")[0].attrib.update(like.find(f"{P}txBody")[0].attrib)
                    self.assertGreaterEqual(self.left(shape, room), -2, f"slide {i} ({slides[i - 1].form}): “{said[:60]}” is too long")
            for each in file.trees[name].iter(f"{P}graphicFrame"):
                place, table = each.find(f"{P}xfrm"), each.find(f".//{A}tbl")
                x, y, wide, tall = (int(value) / PIXEL for value in (*place[0].attrib.values(), *place[1].attrib.values()))
                self.assertLessEqual(y + tall, 664, f"slide {i}: a table or a chart reaches the foot")
                self.assertLessEqual(x + wide, pptx.WIDE - 60)
                if table is not None:
                    self.assertAlmostEqual(sum(int(row.get("h")) for row in table.findall(f"{A}tr")) / PIXEL, tall, delta=3)
                    self.assertAlmostEqual(sum(int(column.get("w")) for column in table.iter(f"{A}gridCol")) / PIXEL, wide, delta=3)
        return slides

    def test_usual_slides(self):
        self.check(DECK)

    def test_many_and_long_points(self):
        slides = self.check("# T\n\n# Points\n" + "\n".join(f"- {i} {self.WORDS}" for i in range(40)))
        self.assertGreater(len(slides), 4)
        self.assertTrue(all(slide.size >= 18 for slide in slides), "letters stay readable")
        self.assertEqual(sum(len(slide.lines) for slide in slides), 40)
        self.check("# T\n\n# Points\n" + "\n".join(f"{'  ' * (i % 3)}- {self.WORDS[:20 + i * 7]}" for i in range(12)))

    def test_long_paragraphs_and_words(self):
        self.check("# T\n\n# One paragraph\n" + self.WORDS * 25)
        self.check("# T\n\n# " + "Donaudampfschifffahrtsgesellschaft" * 3 + "\n- " + "x" * 300 + "\n- b\n- c")
        self.check("# " + self.WORDS * 3 + "\n" + self.WORDS + "\n\n# " + self.WORDS[:110] + "\n- a\n- b\n- c")

    def test_columns_only_when_their_texts_fit(self):
        point = lambda count: f"- **A name of three words**: {(self.WORDS * 9)[:count]}"
        for count in (2, 3, 4):
            self.assertEqual(self.check("# T\n\n# C\n" + "\n".join([point(70)] * count))[1].form, f"{count} columns")
        self.assertEqual(self.check("# T\n\n# C\n" + "\n".join([point(700)] * 3))[1].form, "Text")
        self.assertEqual(self.check("# T\n\n# C\n" + "\n".join([point(70)] * 5))[1].form, "Text")
        numbered = self.check("# T\n\n# Steps\n1. **Learn**: from others.\n2. **Begin**: in May.\n3. **Rest**: in winter.")[1]
        self.assertEqual([number for number, *_ in pptx.columns(numbered)], ["1.", "2.", "3."])

    def test_a_statement(self):
        for words in (self.WORDS[:40], self.WORDS):
            self.assertEqual(self.check(f"# T\n\n# {self.WORDS[:60]}\n{words}")[1].form, "Statement")

    def test_tables_of_every_size(self):
        rows = lambda count, wide: "\n".join("| " + " | ".join([self.WORDS[:30 + i % 50]] + [f"{i}.5"] * (wide - 1)) + " |" for i in range(count))
        for count, wide in ((2, 2), (9, 3), (40, 2), (12, 8)):
            head = "| " + " | ".join(f"Column {i}" for i in range(wide)) + " |\n|" + "---|" * wide + "\n"
            slides = self.check(f"# T\n\n# Prices\n{head}{rows(count, wide)}")
            self.assertEqual(sum(len(slide.block.rows) for slide in slides[1:]), count)
        self.check(f"# T\n\n# Prices\n{self.WORDS * 2}\n\n| A | B |\n|---|---|\n{rows(5, 2)}")

    def test_a_text_beside_a_chart(self):
        chart = "```chart\nchart: bar\nA | 1\nB | 2\n```"
        self.assertEqual(self.check(f"# T\n\n# C\n- {self.WORDS}\n- {self.WORDS}\n\n{chart}")[1].form, "Text and picture")
        slides = self.check("# T\n\n# C\n" + f"- {self.WORDS}\n" * 12 + "\n" + chart)
        self.assertGreater(len(slides), 2, "a text that is too long for its half gets slides of its own")
        self.assertEqual(sum(slide.block is not None for slide in slides), 1)

    def test_the_words_of_a_drawing_can_be_read_from_afar(self):
        for lines in ("A -> B", "Open the hive -> Is it full?\nIs it full? -> Close it",
                      "\n".join(f"Step {i} of the work -> Step {i + 1} of the work" for i in range(9))):
            block = parts.paper(f"# T\n\n```diagram\n{lines}\n```").parts[0]
            shapes, size, scale = pptx.drawn(block, (pptx.LEFT, pptx.TOP, pptx.ROOM, pptx.DEEP))
            self.assertGreater(scale * min(shape["size"] for shape in shapes if shape["kind"] == "text") * 0.75, 13)        # points
            self.assertLessEqual(size[0] * scale, pptx.ROOM + 1)
            self.assertLessEqual(size[1] * scale, pptx.DEEP + 1)


if __name__ == "__main__":
    unittest.main()
