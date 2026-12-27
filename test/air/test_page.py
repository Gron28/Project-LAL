"""The page and the browser around it: whose control is whose, and what a page is called."""
from dataclasses import replace
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air import page                                                # noqa: E402
from air.basics import Element, View, Window                        # noqa: E402


class Windows(unittest.TestCase):
    def test_titles_without_what_the_browser_adds(self):
        for app, whole, own in (
                ("msedge", "Contact – Little Museum - Personal - Microsoft\u200b Edge", "Contact – Little Museum"),
                ("msedge", "whale – Search and 1 more page - Profile 1 - Microsoft\u200b Edge", "whale – Search"),
                ("msedge", "Precios y 3 páginas más - Personal - Microsoft\u200b Edge", "Precios"),
                ("chrome", "Prices - Little Museum - Google Chrome", "Prices - Little Museum"), ("firefox", "Prices — Mozilla Firefox", "Prices"),
                ("google-chrome", "Prices - Google Chrome", "Prices"), ("brave", "Prices - Brave", "Prices"),
                ("notes", "Prices - Microsoft Edge", "Prices - Microsoft Edge"), ("msedge", "Microsoft\u200b Edge", "Microsoft\u200b Edge")):
            self.assertEqual(page.title(Window("1", whole, app)), own)

    def test_the_page_and_the_browser_around_it(self):
        there = [Element("1", "tab", "Prices", box=(10, 5, 200, 30)), Element("2", "field", "Search or enter address", box=(100, 40, 500, 30)),
                 Element("3", "button", "Back", box=(10, 40, 30, 30)), Element("4", "button", "Close", place="title bar", box=(900, 5, 30, 30)),
                 Element("5", "link", "Contact", box=(10, 100, 60, 20)), Element("6", "field", "Search", box=(10, 140, 60, 20))]
        window = Window("1", "Prices — Mozilla Firefox", "firefox", front=True)
        self.assertEqual([e.name for e in page.on(View(front=window, elements=there))], ["Contact", "Search"])      # where nothing says “web”
        self.assertEqual(len(page.on(View(front=Window("1", "Prices", "notes"), elements=there))), 6)

    def test_each_of_ten_equal_buttons_stands_in_its_thing(self):
        window = Window("1", "Shop – Little Museum - Personal - Microsoft\u200b Edge", "msedge", front=True)
        for before in (True, False):                # the name of the thing stands above its button, or below it
            there = []
            for n, thing in enumerate(("Blue lamp", "Green lamp", "Red lamp")):
                parts = [Element(f"{n}t", "text", thing, box=(10, 100 * n, 80, 20), states={"web"}),
                         Element(f"{n}b", "button", "Add to basket", place="Shop – Little Museum - Microsoft Edge", box=(10, 100 * n + 25, 80, 20),
                                 states={"web"})]
                there += parts if before else [replace(parts[1], box=(10, 100 * n, 80, 20)), replace(parts[0], box=(10, 100 * n + 25, 80, 20))]
            seen = page.tidy(View(front=window, elements=there)).elements
            self.assertEqual([e.place for e in seen if e.role == "button"], ["Blue lamp", "Green lamp", "Red lamp"], before)


if __name__ == "__main__":
    unittest.main()
