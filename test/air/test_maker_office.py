"""The files themselves: Word, Excel and PowerPoint open them without a word only when every part is named, linked and in the order of the standard.

python test/air/test_maker_office.py – without a model, a window or a network, in a few seconds.
"""
from html.parser import HTMLParser
import io
import math
import pathlib
import posixpath
import re
import sys
import tempfile
import threading
import unittest
from unittest import mock
from xml.etree import ElementTree
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air.basics import Trouble
from air.canvas import svg
from air.canvas.blocks import Table, Text
from air.canvas.paper import Ruler
from air.maker import docx, export, page, parts, pptx, region, tables, xlsx
from air.maker.pack import Pack
from air.study.page import open_file

RULER = Ruler(svg.measure)
WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
# The standard gives the parts of an element a fixed order, and Word refuses a file that breaks it. This is the order of those that we write.
SPACES = {"wordprocessingml/2006/main": "w", "spreadsheetml/2006/main": "x", "presentationml/2006/main": "p", "drawingml/2006/chart": "c",
          "drawingml/2006/main": "a"}
ORDER = {name: words.split() for name, words in {
    "w:pPr": "pStyle keepNext keepLines pageBreakBefore framePr widowControl numPr suppressLineNumbers pBdr shd tabs spacing ind contextualSpacing "
           "mirrorIndents jc textDirection textAlignment outlineLvl divId cnfStyle rPr sectPr",
    "w:rPr": "rStyle rFonts b bCs i iCs caps smallCaps strike noProof color spacing w kern position sz szCs highlight u effect bdr shd "
             "vertAlign lang",
    "w:tblPr": "tblStyle tblpPr tblOverlap tblStyleRowBandSize tblStyleColBandSize tblW jc tblCellSpacing tblInd tblBorders shd tblLayout "
               "tblCellMar tblLook",
    "w:trPr": "cantSplit trHeight tblHeader",
    "w:tcPr": "cnfStyle tcW gridSpan hMerge vMerge tcBorders shd noWrap tcMar textDirection tcFitText vAlign",
    "w:sectPr": "headerReference footerReference footnotePr endnotePr type pgSz pgMar paperSrc pgBorders lnNumType pgNumType cols vAlign titlePg",
    "x:worksheet": "sheetPr dimension sheetViews sheetFormatPr cols sheetData autoFilter mergeCells conditionalFormatting dataValidations hyperlinks "
                 "printOptions pageMargins pageSetup headerFooter drawing tableParts",
    "x:styleSheet": "numFmts fonts fills borders cellStyleXfs cellXfs cellStyles dxfs tableStyles",
    "p:presentation": "sldMasterIdLst notesMasterIdLst sldIdLst sldSz notesSz", "p:sldMaster": "cSld clrMap sldLayoutIdLst txStyles",
    "p:sp": "nvSpPr spPr style txBody", "p:graphicFrame": "nvGraphicFramePr xfrm graphic", "p:grpSp": "nvGrpSpPr grpSpPr sp",
    "a:pPr": "lnSpc spcBef spcAft buClr buSzPct buFont buNone buAutoNum buChar tabLst defRPr",
    "a:rPr": "ln noFill solidFill effectLst highlight latin ea cs sym hlinkClick", "a:tcPr": "lnL lnR lnT lnB noFill solidFill",
    "c:chart": "title autoTitleDeleted plotArea legend plotVisOnly dispBlanksAs",
    "c:ser": "idx order tx spPr invertIfNegative marker dPt dLbls trendline cat xVal val yVal smooth"}.items()}


def short(tag):
    """w:pPr for {http://schemas…/wordprocessingml/2006/main}pPr"""
    space, _, name = tag[1:].partition("}")
    return f"{next((sign for end, sign in SPACES.items() if space.endswith(end)), '')}:{name}"

REPORT = """# Report on bees & <honey>

Dear readers, this is **important**, see [the page](https://example.org/a?b=1&c=2) and `x < y`.

## What we did

1. Opened the hive
2. Took the frames
   - carefully

- [ ] buy a suit
- [x] read a book

| Place | Honey (kg) |
|---|---:|
| Park | 340.5 |
| Roof | 41 |
| Total | 381.5 |

```chart
chart: bar
title: Honey by place
unit: kg
Place | Honey
Park | 340.5
Roof | 41
```

```diagram
Open -> Full?
Full? -> Take | yes
Full? -> Close | no
```

> Bees know best.

Signed in [Place] by [Name].
"""
SLIDES = """# Bees in the city
For the garden club

# Slide 2: Why bees matter
- They pollinate a third of what we eat
- See https://example.org
Notes: Say hello first.

# Honey by place
The park gives most.
```chart
chart: line
Year | Park | Roof
2023 | 300 | 30
2024 | 340 | 41
```

# What we need
| Thing | Price (€) |
|---|---|
| Hive | 120 |
| Total | 120 |
"""


class Packed(unittest.TestCase):
    def check(self, data):
        """What every office program demands of a file. Returns {name: XML}."""
        with zipfile.ZipFile(io.BytesIO(data)) as file:
            self.assertIsNone(file.testzip())
            names = file.namelist()
            texts = {name: file.read(name) for name in names}
        self.assertEqual(names[0], "[Content_Types].xml")
        self.assertEqual(len(names), len(set(names)))
        types = ElementTree.fromstring(texts["[Content_Types].xml"])
        named = {each.get("PartName", "")[1:] for each in types} | {f".{each.get('Extension')}" for each in types if each.get("Extension")}
        for name in names[1:]:
            self.assertTrue(name in named or f".{name.rpartition('.')[2]}" in named, f"{name} has no type")
        trees = {name: ElementTree.fromstring(text) for name, text in texts.items() if name.endswith((".xml", ".rels"))}
        for name, tree in trees.items():
            if name.endswith(".rels"):
                folder = posixpath.dirname(posixpath.dirname(name))
                owner = posixpath.join(folder, posixpath.basename(name)[:-5])
                ids = [link.get("Id") for link in tree]
                self.assertEqual(len(ids), len(set(ids)))
                for link in tree:
                    if link.get("TargetMode") != "External":
                        target = link.get("Target")
                        self.assertIn(target[1:] if target.startswith("/") else posixpath.normpath(posixpath.join(folder, target)), names)
                used = set(re.findall(r'r:(?:id|embed|link)="(\w+)"', texts.get(owner, b"").decode("utf-8")))
                self.assertLessEqual(used, set(ids), name)
            for element in tree.iter():
                order, inside = ORDER.get(short(element.tag)), [child.tag.rpartition("}")[2] for child in element]
                if order:
                    self.assertLessEqual(set(inside), set(order), f"{element.tag} in {name}")
                    places = [order.index(child) for child in inside]
                    self.assertEqual(places, sorted(places), f"{element.tag} in {name}: {inside}")
        return texts, trees


class Word(Packed):
    def build(self, text=REPORT, look="paper", letter=False):
        made = parts.paper(text)
        self.assertEqual(made.broken, [])
        return docx.build(made.parts, made.title, "en", letter, look)

    def test_all_looks_are_whole(self):
        for look in ("paper", "letter"):
            with self.subTest(look=look):
                self.check(self.build(look=look))

    def test_what_stands_in_it_can_be_read_again(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder, "a.docx")
            path.write_bytes(self.build())
            text = open_file(path, threading.Event()).text
        for words in ("Report on bees & <honey>", "Opened the hive", "x < y", "Bees know best.", "340.5"):
            self.assertIn(words, text)

    def test_real_styles_lists_and_a_chart_that_can_be_changed(self):
        texts, trees = self.check(self.build())
        body = trees["word/document.xml"]
        styles = [style.get(WORD + "val") for style in body.iter(WORD + "pStyle")]
        self.assertTrue({"Title", "Heading1"} <= set(styles), styles)
        self.assertTrue(list(body.iter(WORD + "numPr")))
        self.assertTrue(list(body.iter(WORD + "tblHeader")))                    # the head of a table stands on every page
        self.assertIn("word/charts/chart1.xml", texts)
        with zipfile.ZipFile(io.BytesIO(next(data for name, data in texts.items() if name.startswith("word/embeddings/")))) as inside:
            self.assertIn(b"340.5", inside.read("xl/worksheets/sheet1.xml"))
        marked = [run for run in body.iter(WORD + "r") if run.find(f"{WORD}rPr/{WORD}highlight") is not None]
        self.assertEqual(["".join(t.text or "" for t in run.iter(WORD + "t")) for run in marked], ["[Place]", "[Name]"])

    def test_paper_of_the_country(self):
        size = lambda data: next(self.check(data)[1]["word/document.xml"].iter(WORD + "pgSz")).get(WORD + "w")
        self.assertEqual((size(self.build(letter=True)), size(self.build())), ("12240", "11906"))

    def test_signs_that_xml_forbids(self):
        data = docx.build([Text("A\x00B \x0b C \ud800 D & <E>")], "T\x01itle", "en")
        self.check(data)


class Excel(Packed):
    TEXT = """sheet: Order
Day | Article | Price (€) | Amount | Total (€) = Price * Amount
2026-03-01 | Chair & <co> | 49.90 | 4
2026-03-02 | Lamp | 25 | 2
total: Total
VAT = total Total * 21%
chart: bar of Total by Article
sheet: Sum
What | Amount
Orders | = total Order.Total"""

    def build(self, text=TEXT, **more):
        made, title = tables.sheets(text)
        return xlsx.build(made, title or "Order", **more), made

    def test_it_is_whole_and_holds_formulas_with_their_values(self):
        data, _ = self.build()
        texts, trees = self.check(data)
        main = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
        cells = {cell.get("r"): (cell.findtext(main + "f"), cell.findtext(main + "v")) for cell in trees["xl/worksheets/sheet1.xml"].iter(main + "c")}
        self.assertEqual(cells["E2"], ("C2*D2", "199.6"))
        self.assertIn(("SUM(E$2:E$3)", "249.6"), cells.values())
        self.assertRegex(texts["xl/worksheets/sheet1.xml"], rb'<pane [^>]*ySplit="1"[^>]*state="frozen"')      # the head stays in sight
        self.assertIn("xl/charts/chart1.xml", texts)

    def test_long_names_of_sheets(self):
        name = "Everything that we spent in the house"
        data, _ = self.build(f"sheet: {name}: 2026 [draft]\nA | B\n1 | 2\nsheet: {name}: 2027\nA | B\n1 | 2")
        trees = self.check(data)[1]
        names = [sheet.get("name") for sheet in trees["xl/workbook.xml"].iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}sheet")]
        self.assertEqual(len({name.lower() for name in names}), 2)
        self.assertTrue(all(len(name) <= 31 and not re.search(r"[:\\/?*\[\]]", name) for name in names), names)

    def test_a_text_that_looks_like_a_formula_stays_a_text(self):
        # A name that begins with “=” or “+” in a file of the owner must not become a program.
        sheet = tables.Sheet("x", [tables.Column("Name"), tables.Column("Amount", "number")], [['=HYPERLINK("http://x")', 1.0], ["+49 30 1234", 2.0]])
        data = xlsx.build([sheet], "x")
        self.assertNotIn(b"<f>", self.check(data)[0]["xl/worksheets/sheet1.xml"])
        sheet.raw = []              # as if it came from a workbook
        self.assertIn("\"'=HYPERLINK(", xlsx.to_csv(sheet, tables.Book([sheet])))


class PowerPoint(Packed):
    def deck(self, text=SLIDES):
        made = parts.paper(text)
        return made.title, pptx.deck(made.title, made.parts)

    def test_it_is_whole(self):
        texts, _ = self.check(pptx.build(*self.deck()))
        self.assertEqual(sum(name.startswith("ppt/slides/slide") for name in texts), 4)
        self.assertIn("ppt/charts/chart1.xml", texts)
        self.assertIn(b"Say hello first.", texts["ppt/notesSlides/notesSlide2.xml"])

    def test_what_stands_on_the_slides(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder, "a.pptx")
            path.write_bytes(pptx.build(*self.deck()))
            slides = pptx.read(path)
        self.assertEqual(slides[0].split("\n")[:2], ["Bees in the city", "For the garden club"])
        self.assertTrue(slides[1].startswith("Why bees matter\n"))              # without “Slide 2:”
        self.assertNotIn("Say hello", slides[1])

    def test_long_texts_get_more_slides_and_never_leave_them(self):
        long = "a sentence that is long enough to need a second line on every slide, whatever its letters look like"
        points = "\n".join(f"- Point {i}: {long}" for i in range(18))
        rows = "\n".join(f"| Thing {i} | {i} |" for i in range(40))
        _, slides = self.deck(f"# All\n\n# Points\n{points}\n\n# Prices\n| Name | Price |\n|---|---|\n{rows}\n")
        self.assertGreater(len(slides), 5)
        for slide in slides:
            text, beside = pptx.places(slide)
            if slide.lines and not slide.first:
                tall = sum(math.ceil(RULER.width(line.words, slide.size * 4 / 3) / (text[2] - 40)) for line in slide.lines) * slide.size * 4 / 3 * 1.2
                self.assertLessEqual(tall, text[3])
            if isinstance(slide.block, Table):
                self.assertLessEqual(sum(pptx.table_sizes(slide.block, beside)[2]), beside[3])
        said = [line.words for slide in slides for line in slide.lines]
        self.assertEqual(sum(words.startswith("Point") for words in said), 18)
        self.assertEqual(sum(len(slide.block.rows) for slide in slides if slide.block), 40)


class Strangers(unittest.TestCase):
    """Workbooks that would take the whole memory are refused."""

    def workbook(self, cells):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        data = io.BytesIO(xlsx.build([tables.Sheet("A", [tables.Column("Name")], [["x"]])], "x"))
        path = pathlib.Path(folder.name, "strange.xlsx")
        with zipfile.ZipFile(data) as old, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as new:
            for name in old.namelist():
                part = old.read(name)
                new.writestr(name, re.sub(rb"<sheetData>.*</sheetData>", cells, part, flags=re.S) if name.endswith("sheet1.xml") else part)
        return path

    def test_a_cell_far_away(self):
        far = self.workbook(b'<sheetData><row r="1048576"><c r="XFD1048576"><v>1</v></c></row></sheetData>')
        with self.assertRaisesRegex(Trouble, "too far apart"):
            xlsx.read(far)

    def test_a_part_that_is_too_large(self):
        path = self.workbook(b"<sheetData>" + b" " * 100_000 + b"</sheetData>")
        self.assertEqual(xlsx.read(path)[0][1], [])
        with mock.patch.object(xlsx, "UNPACKED", 50_000), self.assertRaisesRegex(Trouble, "sheet1.xml is too large"):
            xlsx.read(path)


class Reading(unittest.TestCase):
    """Markdown as small models write it."""

    def test_what_stands_around_a_document_is_left_out(self):
        made = parts.paper("Here is your letter:\n\n```markdown\n# Hello\n\nText\n```\nI hope this helps!")
        self.assertEqual((made.title, [part.text for part in made.parts]), ("Hello", ["Text"]))

    def test_what_stands_between_backticks_stays(self):
        self.assertEqual(parts.pieces("`<b>` makes <b>words</b> bold, `a_b_c` is a_name_"),
                         [("<b>", False, False, True, ""), (" makes words bold, ", False, False, False, ""), ("a_b_c", False, False, True, ""),
                          (" is a_name_", False, False, False, "")])

    def test_a_broken_drawing_does_not_take_the_text_with_it(self):
        made = parts.paper("# A\n\nText\n\n```chart\nchart: bar\nx | many\n```\n\nMore")
        self.assertEqual([each.kind for each in made.broken], ["chart"])
        self.assertEqual([part.text for part in made.parts if isinstance(part, Text)], ["Text", "More"])


class Pages(unittest.TestCase):
    def test_a_page_fetches_and_runs_nothing(self):
        # Whatever a model or a document of a stranger wrote into it.
        evil = '<script>alert(1)</script><img src=x onerror=alert(1)> [x](javascript:alert(1))'
        found = []
        reader = HTMLParser()
        reader.handle_starttag = lambda tag, marks: found.append((tag, dict(marks)))
        html = page.document(parts.paper(f"# T\n\n{evil}\n\n- {evil}\n\n| a | b |\n|---|---|\n| {evil} | 3 |").parts, evil, "en")
        reader.feed(html)
        self.assertIn("default-src 'none'", html)
        self.assertGreater(len(found), 20)
        self.assertFalse({"script", "img", "iframe", "object", "link"} & {tag for tag, _ in found})
        for _, marks in found:
            self.assertFalse([name for name in marks if name.startswith("on")])
            self.assertNotRegex(marks.get("href") or "", r"^\W*(?:javascript|data)")

    def test_without_a_browser_there_is_a_plain_sentence(self):
        with mock.patch.object(export, "browser", return_value=""), self.assertRaisesRegex(Trouble, "no browser on this computer"):
            export.pdf("<p>x", threading.Event())

    def test_a_browser_that_makes_nothing_is_trouble(self):
        with mock.patch.object(export, "browser", return_value="chrome"), mock.patch.object(export, "run", return_value=(1, "", "boom")) as ran:
            with self.assertRaisesRegex(Trouble, "made no file: boom"):
                export.pdf("<p>x", threading.Event())
        command = ran.call_args[0][0]
        self.assertIn("--proxy-server=http://127.0.0.1:9", command)             # nothing reaches the web
        self.assertTrue(any(word.startswith("--user-data-dir=") for word in command))       # nor the profile of the owner


class Where(unittest.TestCase):
    def test_the_region_of_linux(self):
        for settings, wanted in {"es_AR.UTF-8": (False, True, True, "$"), "en_US.UTF-8": (True, False, False, "$"),
                                 "de_DE.UTF-8": (False, True, True, "€"),
                                 "es_MX.UTF-8": (True, False, True, "$")}.items():
            with mock.patch.object(region.sys, "platform", "linux"), mock.patch.dict(region.os.environ, {"LANG": settings}, clear=True):
                made = region.region()
            self.assertEqual((made.letter, made.comma, made.day_first, made.money), wanted, settings)

    def test_this_computer(self):
        self.assertIsInstance(region.region().letter, bool)


class Containers(Packed):
    def test_names_and_properties_are_escaped(self):
        pack = Pack("word/document.xml", "wordprocessingml.document.main+xml", 'A & "B" <C>', "en-US")
        pack.put("word/document.xml", "<a/>")
        texts, trees = self.check(pack.data())
        self.assertIn('A & "B" <C>', [each.text for each in trees["docProps/core.xml"].iter()])


if __name__ == "__main__":
    unittest.main()
