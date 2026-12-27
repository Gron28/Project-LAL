"""From the text that Claude writes to the finished file: what the file holds, what is told about it, and what comes when this computer cannot make it.

python test/air/test_maker.py – without a window or a network, in a few seconds.
"""
import pathlib
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air.basics import Trouble
from air.canvas import shapes, svg
from air.maker import docx, export, parts, pptx, tables, xlsx
from air.maker.maker import Made, Maker, tidy
from air.maker.region import Region
from air.maker.say import Say
from air.study.page import open_file

BUDGET = """sheet: Monthly budget
Item | Amount ($)
Rent | 800
Food | 300
total: Amount ($)
Left over = 2000 - total Amount ($)"""
STEPS = "# Change a tyre\n\nYou need a jack.\n\n" + "\n".join(f"{i}. Turn screw {i + 20} a little" for i in range(1, 9))
CHART = "```chart\nchart: line\ntitle: Money\nMonth | Rent\nMay | 800\nJune | 300\n```"


class Making(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.stop = pathlib.Path(folder.name), threading.Event()
        self.maker = Maker(self.stop, self.folder)
        self.maker.region = Region(True, False, False, "$")

    def make(self, form, text, lang="en"):
        """(the file, what it is told with), as core/abilities.py makes it."""
        say, kind = Say(lang), "sheet" if form in ("xlsx", "csv") else "slides" if form == "pptx" else "document"
        made = Made(kind, text, lang)
        if kind == "sheet":
            made.content, own = tables.sheets(text, self.maker.region.comma_in(lang), False)
            made.title = own or made.content[0].name
        else:
            paper = parts.paper(text, False)
            made.title, made.content = paper.title, paper.parts
        data, real, note = self.maker.built(made, form, say)
        path = self.folder / f"{tidy(made.title)}.{real}"
        path.write_bytes(data)
        made.files = {real: (path, data)}
        self.maker.opens(made)
        return path, self.maker.summary(made, path, say) if kind == "sheet" else note

    def text(self, path):
        return open_file(path, self.stop).text

    def test_a_document(self):
        path, note = self.make("docx", STEPS)
        self.assertEqual((path.name, note), ("Change a tyre.docx", ""))
        self.assertIn("Turn screw 28 a little", self.text(path))

    def test_plain_forms(self):
        for form in ("md", "txt", "html"):
            with self.subTest(form):
                path, _ = self.make(form, STEPS)
                self.assertEqual(path.suffix, f".{form}")
                self.assertIn("Turn screw 28 a little", path.read_text(encoding="utf-8"))

    def test_a_spreadsheet_works_out_its_sums(self):
        path, told = self.make("xlsx", BUDGET)
        self.assertEqual(path.name, "Monthly budget.xlsx")
        for words in ("2 rows", "1,100", "900"):
            self.assertIn(words, told)
        self.assertEqual(xlsx.read(path)[0][1][:3], [["Item", "Amount ($)"], ["Rent", 800.0], ["Food", 300.0]])
        self.assertIn("Rent", self.make("csv", BUDGET)[0].read_text(encoding="utf-8-sig"))

    def test_only_the_names_of_columns(self):
        with self.assertRaisesRegex(ValueError, "no rows. Write one line for each row"):
            self.make("xlsx", "sheet: Book club\nTitle | Author")

    def test_slides(self):
        path, _ = self.make("pptx", "# Compost\nFor the neighbours\n# Why\n- Less rubbish\n- Good soil\n# How\n- A box\n- Some worms")
        self.assertEqual([slide.split("\n")[0] for slide in pptx.read(path)], ["Compost", "Why", "How"])

    def test_a_file_is_ready_only_when_its_text_is_in_it(self):
        """Word counts the steps of a list by itself, so their numbers are in no text. Everything else has to be there."""
        half = lambda parts, *more, whole=docx.build: whole(parts[:1], *more)
        with mock.patch.object(docx, "build", half), self.assertRaisesRegex(Trouble, "lacks a part of its text"):
            self.make("docx", STEPS + "\n\n## Afterwards\nDrive slowly.\n\n| Screw | Force |\n|---|---|\n| Large | 110 |\n\n## At last\nCheck every "
                                      "single one again tomorrow morning.")

    def test_a_browser_prints_the_pdf(self):
        with mock.patch.object(export, "browse", return_value=b"%PDF-1.7") as browse:
            self.assertEqual(self.make("pdf", STEPS)[0].name, "Change a tyre.pdf")
        self.assertIn("Turn screw 28 a little", browse.call_args[0][0])
        with mock.patch.object(export, "browser", return_value=""):
            path, note = self.make("pdf", STEPS)
        self.assertEqual(path.suffix, ".docx")
        self.assertIn("could not make a PDF file", note)

    def test_a_picture(self):
        with mock.patch.object(export, "browser", return_value=""):
            path, note = self.make("png", CHART)
        self.assertEqual(path.suffix, ".svg")
        self.assertIn("It is an SVG picture", note)
        seen = []
        self.maker.paint = lambda *all: seen.append(all) or b"\x89PNG painted"           # the helper of the screen, when it is there
        self.assertEqual(self.make("png", CHART)[0].read_bytes(), b"\x89PNG painted")
        drawn, size, _ = seen[0]
        x, y, w, h = shapes.bounds(drawn, svg.measure)
        self.assertTrue(x >= 24 and y >= 24 and x + w <= size[0] - 24 and y + h <= size[1] - 24, f"{(x, y, w, h)} in {size}")

    def test_names_that_every_system_accepts(self):
        for name, wanted in {"A/B: “what?”*": "A B “what ”", "con": "con file", "": "File", "..": "File"}.items():
            self.assertEqual(tidy(name), wanted)
        self.assertLessEqual(len(tidy("x" * 80)), 61)


if __name__ == "__main__":
    unittest.main()
