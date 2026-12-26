"""Tables: what a model writes, what the owner's files hold, formulas, questions about them and changes of them. No number comes from a model.

python test/air/test_maker_tables.py – without a model, a window or a network, in a few seconds.
"""
from datetime import date
import pathlib
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air.basics import Trouble
from air.maker import formula, page, tables, xlsx

NAMES = ["Item", "Price (€)", "Amount", "Total (€)", "Paid", "Categoría"]


def book(text, **more):
    made, _ = tables.sheets(text, **more)
    return made, tables.Book(made)


class Formulas(unittest.TestCase):
    def form(self, text, others=None):
        place = lambda column, sheet: (f"'{sheet}'!" if sheet else "", 2, 9)
        return formula.written(formula.read(text, NAMES, others), 3, place)

    def test_words_of_columns_become_cells(self):
        for text, form in {
                "Price * Amount": "B3*C3", "= Price (€) × Amount": "B3*C3", "previous Total + Price - Paid": "N(D2)+B3-E3",
                "Amount / total Amount": "C3/SUM(C$2:C$9)", "Total * 21%": "D3*21%", "Total * 0,21": "D3*0.21", "categoria & \" x\"": 'F3&" x"',
                'IF(Paid >= Total, "ok", "open")': 'IF(E3>=D3,"ok","open")', "ROUND(Price, 2)": "ROUND(B3,2)", "MAX(10,5)": "MAX(10,5)",
                "Price - (Amount - Paid)": "B3-(C3-E3)", "Price / (Amount * Paid)": "B3/(C3*E3)", "Total - 1,000": "D3-1000",
                "-Price": "-B3"}.items():
            self.assertEqual(self.form(text), form, text)

    def test_other_sheets(self):
        others = {"Income": ["Source", "Amount"]}
        for text in ("total Income.Amount", "SUM(Income!Amount)", "total Amount in Income"):
            self.assertEqual(self.form(text, others), "SUM('Income'!B$2:B$9)", text)

    def test_an_unknown_column_is_named_with_the_real_ones(self):
        with self.assertRaisesRegex(ValueError, "no column “Quantity”.*Price"):
            formula.read("Price * Quantity", NAMES)
        with self.assertRaisesRegex(ValueError, "cannot be read"):
            formula.read("Price *", NAMES)

    def test_half_is_rounded_away_from_zero(self):
        self.assertEqual([formula.rounded(2.5, 0), formula.rounded(-2.5, 0), formula.rounded(1.005, 2)], [3.0, -3.0, 1.01])


class Written(unittest.TestCase):
    """What a model writes."""

    def test_a_budget_with_a_total_and_a_result(self):
        made, values = book("sheet: Budget\nItem | Planned ($) | Actual ($) | Left ($) = Planned - Actual\nRent | 800 | 800\nFood | 350 | 380.25\n"
                            "total: Planned, Actual\nOver = total Actual - total Planned")
        sheet = made[0]
        self.assertEqual(values.rows(sheet)[1], ["Food", 350.0, 380.25, -30.25])
        self.assertEqual([sheet.names[i] for i in sheet.totals], ["Planned ($)", "Actual ($)"])
        self.assertEqual([(name, value) for name, value, _ in values.results(sheet)], [("Over", 30.25)])

    def test_money_has_two_decimals_or_none(self):
        form = lambda text: tables.sheets(text)[0][0].columns[1].form
        self.assertEqual(form("Item | Expense\nRent | 1200.5\nFood | 300"), "#,##0.00")
        self.assertEqual(form("Item | Expense\nRent | 1200\nFood | 300"), "#,##0")
        self.assertEqual(form("Person | Hours\nAna | 7.5\nLuis | 8"), "#,##0.0")

    def test_cents_below_whole_amounts_are_shown(self):
        """The tax of 19.32 stood below 75 and 17 in a column without decimals, so a spreadsheet program showed 19."""
        text = ("Item | Price (€) | Hours | Sum (€) = Price * Hours\nWork | 25 | 3\nWay | 17 | 1\ntotal: Sum (€)\n"
                "VAT = total Sum * 21%\nShare = VAT / total Sum")
        made = tables.sheets(text)[0]
        self.assertEqual([column.form for column in made[0].columns], ["General", "#,##0.00", "#,##0", "#,##0.00"])
        table = tables.as_table(made[0], tables.Book(made))
        self.assertEqual([row[3] for row in table.rows], ["75.00", "17.00", "92.00", "19.32", "21.0%"])
        # Nothing is missing beside a total, and the numbers above it still stand on the right.
        self.assertIn('<tr><td>Total</td><td class="n"></td><td class="n"></td><td class="n">92.00</td></tr>', page.document([table]))
        whole = tables.sheets(text.replace("21%", "50%"))[0][0]
        self.assertEqual(whole.columns[3].form, "#,##0")

    def test_a_line_of_totals_by_the_model_is_worked_out_anew(self):
        made, values = book("sheet: A\nItem | Price\nx | 10\ny | 20\nTotal | 99")
        self.assertEqual(len(made[0].rows), 2)
        self.assertEqual(values.whole("SUM", made[0].totals[0], made[0]), 30)

    def test_a_running_balance_and_shares(self):
        made, values = book("sheet: A\nWhat | In | Out | Balance = previous Balance + In - Out | Share = In / total In\n"
                            "a | 100 | 30\nb | 50 | 20\nc | 50 | 0")
        self.assertEqual([row[3] for row in values.rows(made[0])], [70, 100, 150])
        self.assertEqual([row[4] for row in values.rows(made[0])], [0.5, 0.25, 0.25])
        self.assertEqual(made[0].columns[4].kind, "percent")

    def test_other_sheets_and_a_division_by_nothing(self):
        made, values = book("sheet: Income\nSource | Amount ($)\nWork | 2500\nsheet: Summary\nWhat | Amount ($)\nIncome | = total Income.Amount\n"
                            "sheet: Odd\nA | B | C = A / B\n4 | 0")
        self.assertEqual(values.rows(made[1]), [["Income", 2500.0]])
        self.assertEqual(values.rows(made[2])[0][2], "")

    def test_a_wrong_name_is_the_column_that_it_can_only_mean(self):
        """One wrong word in the line of totals or in a formula is no reason to lose all rows, nor to ask the model again."""
        for lines, total in (("Plant | Paid ($)\nFern | 12\nMoss | 3\ntotal: Total ($)", ("Paid ($)", 15)),
                             ("Plant | Paid ($)\nFern | 12\nMoss | 3\ntotal: 15.00", ("Paid ($)", 15)),
                             ("Plant | Year | Paid ($)\nFern | 2024 | 12\nMoss | 2025 | 3\ntotal: Plant", ("Paid ($)", 15)),
                             ("Plant | Pots | Price | Cost = Pots * Prize\nFern | 2 | 5\nMoss | 1 | 3\ntotal: Sum", ("Cost", 13)),
                             ("Plant | Unit price | Pots | Cost = Price * Pots\nFern | 5 | 2\nMoss | 3 | 1\ntotal: Cost", ("Cost", 13))):
            with self.subTest(lines):
                (sheet,), values = book("sheet: Garden\n" + lines)
                self.assertEqual([(sheet.names[i], values.whole("SUM", i, sheet)) for i in sheet.totals], [total])
                self.assertEqual((len(sheet.rows), sheet.notes), (2, []))
        (sheet,), values = book("Plant | Cost ($)\nFern | 12\nMoss | 3\nLeft = 100 - total Costs")
        self.assertEqual([value for _, value, _ in values.results(sheet)], [85])

    def test_what_means_something_else_is_no_slip(self):
        """A formula with another column than the one that was meant gives a wrong number, and nobody would see it: rather none."""
        for lines in ("What | Kind | Sum ($)\nPay | in | 900\nRent | out | 800\nLeft = total Earned - total Spent",
                      "Month | Earned\nMay | 900\nJune | 800\nLeft = total Earned - total Spent", "Who | Paid\nAna | 9\nBen | 8\nLeft = total Unpaid",
                      "What | Cost | Left = Planned cost - Cost\nDoor | 9\nLamp | 8", "Town | Male | All | Left = Female / All\nA | 4 | 9\nB | 3 | 7",
                      "What | Price | Left = Price - Prize\nDoor | 9\nLamp | 8"):
            with self.subTest(lines):
                with self.assertRaisesRegex(ValueError, "no column"):
                    book(lines)
                (sheet,), values = book(lines, loose=True)
                self.assertEqual((sheet.results, sheet.notes), ([], [("not worked out", {"names": "“Left”"})]))

    def test_a_sheet_without_rows_does_not_cost_the_others(self):
        text = "sheet: Garden\nPlant | Pots\nFern | 2\nMoss | 3\nsheet: Tools\nTool | Price"
        with self.assertRaisesRegex(ValueError, "no rows"):
            book(text)
        (sheet,), _ = book(text, loose=True)
        self.assertEqual((sheet.name, sheet.notes), ("Garden", [("sheet left out", {"name": "“Tools”"})]))
        with self.assertRaisesRegex(ValueError, "no rows"):
            book("sheet: Tools\nTool | Price", loose=True)

    def test_a_number_without_end_gives_nothing(self):
        """A small model sometimes repeats one digit until it is stopped."""
        long = "9" * 400
        (sheet,), values = book(f"Plant | Pots | Many = Pots * {long} | Day | Later = Day + {long[:30]}\nFern | 2 | 2024-03-01\n"
                                f"Moss | 3 | 2024-03-02\nLeft = total Pots * {long}")
        self.assertEqual([[row[2], row[4]] for row in values.rows(sheet)], [["", ""], ["", ""]])
        self.assertEqual([value for _, value, _ in values.results(sheet)], [""])

    def test_another_number_is_another_column(self):
        for lines in ("Plant | Week 2 | Left = Week 1 * 2\nFern | 12\nMoss | 3", "Plant | Pots | Left = Pots 2 * 2\nFern | 12\nMoss | 3"):
            with self.subTest(lines), self.assertRaisesRegex(ValueError, "no column"):
                book(lines)

    def test_what_cannot_be_repaired_is_left_out_and_told(self):
        """Only when the model was asked again already: `loose`."""
        text = ("sheet: Garden\nPlant | Pots | Price ($) | Cost ($) = Pots * Price * Weight | Half = Cost / 2\nFern | 2 | 5\nMoss | 1 | 3\n"
                "total: Height, Price ($)\nTax = total Cost * 21%\nAll = total Pots")
        with self.assertRaisesRegex(ValueError, "Weight"):
            book(text)
        (sheet,), values = book(text, loose=True)
        self.assertEqual(values.rows(sheet), [["Fern", 2, 5, "", ""], ["Moss", 1, 3, "", ""]])
        self.assertEqual([sheet.names[i] for i in sheet.totals], ["Price ($)"])
        self.assertEqual([(words, value) for words, value, _ in values.results(sheet)], [("All", 3)])
        self.assertEqual(sheet.notes, [("not worked out", {"names": "“Cost ($)”, “Half”, “Tax”, “Height”"})])
        (sheet,), values = book("A | B = C + 1 | C = B + 1\n5\n6", loose=True)
        self.assertEqual(values.rows(sheet), [[5, "", ""], [6, "", ""]])
        (sheet,), values = book("A | B\n1 | 2 | 3\n4 | 5", loose=True)
        self.assertEqual((sheet.names, values.rows(sheet)), (["A", "B", "Column 3"], [[1, 2, 3], [4, 5, None]]))
        for cells in ("Plant | Pots | Cost = Pots * Height\nFern | 2\nMoss | = C2 + 1", "Plant | Pots\nFern | 2\nMoss | = B3 + 1"):
            (sheet,), values = book(cells, loose=True)              # one cell from what is not there, and one from itself
            self.assertEqual([row[:2] for row in values.rows(sheet)], [["Fern", 2], ["Moss", None]])
            self.assertIn("Pots", sheet.notes[0][1]["names"])
        (sheet,), values = book("Plant | Pots\nFern | 2\nPlant | Pots\nMoss | = B99 + Q1", loose=True)
        self.assertEqual(values.rows(sheet), [["Fern", 2], ["Moss", None]])

    def test_a_column_without_a_name_is_no_part_of_a_chart(self):
        """It “stood” in every line, and each one more made the line twice as long: a row of bars and Air hung."""
        (sheet,), _ = book("Plant | | Pots\nFern | | 3\nMoss | | 4\nchart: bar Pots")
        self.assertEqual(sheet.chart, ("bar", 0, [2]))
        (sheet,), values = book("Plant | | | Pots\nFern | | | 3\nMoss | | | 4", loose=True)
        self.assertEqual(len(values.rows(sheet)), 2)

    def test_mistakes_are_told_to_the_model(self):
        for text, said in {"sheet: X\nA | B = A * C\n1 | 2": "no column “C”", "sheet: X\nA | B = B + 1\n1 | 2": "worked out from itself",
                           "Sorry, I cannot do that.": "no spreadsheet", "sheet: X\nA | B\n1 | 2 | 3": "has 3 cells",
                           "sheet: X\nA | B\n1 | 2\ntotal: C": "no column “C”",
                           "sheet: X\nA | B": "no rows"}.items():
            with self.assertRaisesRegex(ValueError, said):
                made, _ = tables.sheets(text)
                tables.Book(made).rows(made[0])


class Files(unittest.TestCase):
    """What stands in the owner's files."""

    def kinds(self, sheet):
        return [column.kind for column in sheet.columns]

    def test_a_workbook_comes_back_as_it_was_written(self):
        made, values = book("sheet: Order\nDay | Item | Price ($) | Amount | Total ($) = Price * Amount | VAT (%)\n"
                            "2026-03-01 | A & <B> | 49.90 | 4 | | 21\n2026-03-02 | Ñandú “x” | 0.10 | 3 | | 10.5\ntotal: Total")
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder, "a.xlsx")
            path.write_bytes(xlsx.build(made, "Order"))
            (name, rows, forms), = xlsx.read(path)
        self.assertEqual(rows[1][:5], [date(2026, 3, 1), "A & <B>", 49.9, 4.0, 199.6])
        self.assertAlmostEqual(rows[2][4], 0.3)

    def test_a_broken_workbook_is_trouble_and_not_a_crash(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder, "a.xlsx")
            path.write_bytes(b"PK\x03\x04 this is no zip")
            with self.assertRaisesRegex(Trouble, "cannot be read as a workbook"):
                xlsx.read(path)
            with zipfile.ZipFile(path, "w") as file:
                file.writestr("xl/workbook.xml", "<not closed")
            with self.assertRaises(Trouble):
                xlsx.read(path)

    def test_the_same_as_text(self):
        made, values = book("sheet: Gastos\nComercio | Importe (€) | Pagado\nBar Pepe | 7 | sí\nSúper Sol | 1204.50 | no")
        self.assertEqual(xlsx.to_csv(made[0], values, True), "Comercio;Importe (€);Pagado\nBar Pepe;7,00;sí\nSúper Sol;1204,50;no\n")


if __name__ == "__main__":
    unittest.main()
