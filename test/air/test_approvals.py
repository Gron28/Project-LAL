"""Cards that wait for the owner's yes: found, shown, answered once, and written down."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parents[2] / "src"), str(Path(__file__).resolve().parent)]
from air import approvals
from air.approvals import Approvals, read, reason, wish, write
from air.call import EDGES, words_of
from air.speech import CALL, SENTENCES

CARD = """waiting
project: Garden shop
question: Shall the new front page be built?
title: New front page
session: 1234
stage: mockup
changes: The offers stand first
- The long text is **gone**
checked:
- Opens on a phone
- All links
not checked: How it reads aloud
colour: nobody knows this one
- and this belongs to it
recommendation: Approve
"""


def bare(text):
    """The plain words as call.py has them."""
    return EDGES.sub("", words_of(text)) or words_of(text)


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.now = Path(folder.name) / "approvals", 100.0
        self.states, self.said, self.known, self.opened = [], [], [], []
        self.all = Approvals(self.folder, self.states.append, lambda name, **parts: self.said.append((name, parts)), self.known.append, self.opened.append,
                             lambda: self.now)

    def leave(self, name, text=CARD, **files):
        card = self.folder / name
        card.mkdir(parents=True, exist_ok=True)
        for file, data in files.items():
            (card / file.replace("_", ".")).write_bytes(data)
        (card / "status.md").write_bytes(text.encode("utf-8"))
        return card

    def status(self, name):
        return (self.folder / name / "status.md").read_bytes().decode("utf-8")

    def press(self, *words):
        for word in words:
            self.all.did(word, self.all.card.number)

    def says(self, text):
        return self.all.heard(text, bare(text))

    @property
    def state(self):
        return self.states[-1]


class Reading(Base):
    def test_a_card(self):
        card = read(self.leave("2026-12-26-front-page", before_png=b"1", after_jpg=b"2", card_html=b"3"))
        self.assertEqual((card.title, card.project, card.stage, card.session), ("New front page", "Garden shop", "mockup", "1234"))
        self.assertEqual((card.changes, card.checked), (["The offers stand first", "The long text is gone"], ["Opens on a phone", "All links"]))
        self.assertEqual((card.unchecked, card.advice), (["How it reads aloud"], ["Approve"]))
        self.assertEqual([Path(path).name for path in (card.before, card.after, card.page)], ["before.png", "after.jpg", "card.html"])

    def test_the_least_that_is_a_card(self):
        for text, title in (("waiting", "Front page"), ("**Waiting**\n", "Front page"), ("\ufeffwaiting\r\nquestion: May I?\r\n", "May I?"),
                            ("waiting\nQuestion: “May I?”", "“May I?”"), ("waiting\n- **question:** May I?", "May I?")):
            with self.subTest(text):
                self.assertEqual(read(self.leave("2026-12-26-front-page", text)).title, title)

    def test_what_is_none(self):
        for text in ("approved\n", "sent back\nToo small\n", "", "not waiting", "waiting for the paint to dry", "\n\nquestion: May I?"):
            with self.subTest(text):
                self.assertIsNone(read(self.leave("one", text)))
        self.assertIsNone(read(self.folder / "nowhere"))

    def test_a_card_cannot_steer_what_shows_it(self):
        card = read(self.leave("one", "waiting\ntitle: \x1b]52;c;AAAA\x07 One\u202etwo\nchanges: " + "long " * 500 + "\n" + "checked: a\n" * 50))
        self.assertNotRegex(card.title, "[\x00-\x1f\u202e]")
        self.assertEqual((len(card.changes[0]), card.changes[0][-1], len(card.checked)), (approvals.LONG, "…", approvals.ROWS))

    def test_every_name_in_the_window_has_words(self):
        for name in ("mockup", "result", "approved", "sent back", "one", "more", "hint", "write", "type"):
            self.assertIn(f"card {name}", CALL)


class Answering(Base):
    def test_the_rest_of_the_file_stays_as_it_was(self):
        for ends in ("\n", "\r\n"):
            text = CARD.replace("\n", ends)
            self.assertTrue(write(read(self.leave("one", text)), "sent back", "Too small,\n and too red"))
            self.assertEqual(self.status("one"), f"sent back{ends}Too small, and too red{ends}" + text.split(ends, 1)[1])
            self.assertEqual(os.listdir(self.folder / "one"), ["status.md"])

    def test_an_answer_that_is_there_already_is_left(self):
        card = read(self.leave("one"))
        self.leave("one", "sent back\nby somebody else\n")
        self.assertFalse(write(card, "approved"))
        self.assertEqual(self.status("one"), "sent back\nby somebody else\n")

    def test_who_may_write_there(self):
        self.leave("one")
        self.leave("done", "approved\n")
        for path, text, kept in (("one/status.md", "approved", True), ("one/status.md", "waiting", True), ("one/status.md", None, True), ("one", None, True),
                                 ("", None, True), ("new/status.md", "waiting\n", False), ("new/status.md", "approved", True), ("new/status.md", None, True),
                                 ("one/card.html", "x", False), ("done", None, False), ("../status.md", "approved", False), ("done/status.md", "waiting", True)):
            with self.subTest(path, text=text):
                self.assertEqual(approvals.protected(self.folder / path, self.folder, text), kept)


class Understanding(unittest.TestCase):
    MEANS = {"approve": ["Approve.", "Yes, approve it", "Okay, approved", "I approve this change", "Aprobado", "Dale, aprobalo", "Lo apruebo", "Sí, apruebo esto"],
             "back": ["Send it back", "Send it back, because the text is too small", "No, send it back. The numbers are missing", "Devolvelo porque es chico",
                      "Reject it", "Mandalo de vuelta, falta el logo"],
             "undo": ["Undo", "Take that back", "Deshacer"], "next": ["Next card", "Show me the next one", "La siguiente"], "previous": ["Previous card", "La anterior"],
             "after": ["Show it bigger", "Show me the after", "Mostrame el después"], "before": ["Show the before", "Mostrame el antes"],
             "both": ["Show both", "Mostrame las dos"], "page": ["Open the card", "Abrí la página completa"],
             "": ["Approve the budget in the mail", "Do not approve it", "Don't approve that", "Did they approve it?", "Send it back to the shop", "Yes", "OK", "No",
                  "Send it to Ana", "Make the circle bigger", "No lo apruebes", "Undo the last step in Paint", "Open the page of the bank", "Should I approve it"]}

    def test_whole_sentences_only(self):
        for name, sentences in self.MEANS.items():
            for sentence in sentences:
                with self.subTest(sentence):
                    self.assertEqual(wish(bare(sentence)), name)

    def test_the_reason_keeps_its_words(self):
        for said, why in (("Send it back, because Ana's name is wrong.", "Ana's name is wrong"), ("No, send it back. The numbers are missing!", "The numbers are missing!"),
                          ("Devolvelo porque la letra es muy chica", "la letra es muy chica"), ("Send it back", ""), ("Send it back.", ""),
                          ("send that back and say that the Büro is missing", "the Büro is missing")):
            with self.subTest(said):
                self.assertEqual(reason(said), why)


class Showing(Base):
    def test_nothing_waits(self):
        self.all.look()
        self.folder.mkdir()
        self.leave("done", "approved\n")
        self.all.look()
        self.all.tell()
        self.all.tick()
        self.assertEqual(([state for state in self.states if state], self.said, self.says("approve")), ([], [], False))

    def test_a_card_comes_and_is_approved(self):
        self.leave("one")
        self.all.look()
        self.assertEqual((self.state["title"], self.state["foot"], self.state["at"], self.state["of"]), ("New front page", "ask", 1, 1))
        self.all.tell()
        self.all.tell()
        self.assertEqual(self.said, [("card one", {"title": "New front page"})])
        self.assertIn("Only they can answer it", self.known[0])
        self.press("approve")
        self.assertEqual((self.state["foot"], self.state["seconds"], self.status("one")), ("done", approvals.UNDO, CARD))
        self.now += approvals.UNDO - 0.1
        self.all.tick()
        self.assertEqual(self.status("one"), CARD)
        self.now += 0.2
        self.all.tick()
        self.assertEqual(self.status("one"), CARD.replace("waiting", "approved", 1))
        self.assertIsNone(self.state)
        self.all.look()
        self.assertEqual((self.all.cards, len(self.said)), ([], 2))
        self.assertIn("has approved the card “New front page”", self.known[-1])

    def test_sent_back_with_a_reason(self):
        self.leave("one")
        self.all.look()
        self.press("back")
        self.assertEqual((self.state["foot"], self.said[-1][0]), ("why", "card why"))
        self.press("send  ")
        self.assertEqual((self.state["foot"], self.said[-1][0]), ("why", "card needs why"))
        self.press("cancel")
        self.assertEqual(self.state["foot"], "ask")
        self.press("back", "send Too  small")
        self.assertEqual((self.state["foot"], self.state["answer"], self.state["why"]), ("done", "sent back", "Too small"))
        self.press("undo")
        self.assertEqual((self.state["foot"], self.state["why"]), ("why", "Too small"))
        self.press("send Too red")
        self.now += 10
        self.all.tick()
        self.assertEqual(self.status("one").splitlines()[:3], ["sent back", "Too red", "project: Garden shop"])
        self.assertIn("“Too red”", self.known[-1])

    def test_an_answer_with_the_voice(self):
        self.leave("one", after_png=b"1")
        self.all.look()
        self.assertFalse(self.says("What is on my screen?"))
        self.assertFalse(self.says("undo"))
        self.assertFalse(self.says("next card"))
        self.assertFalse(self.says("show the before"))
        self.assertTrue(self.says("show it bigger"))
        self.assertEqual(self.state["big"], "after")
        self.assertTrue(self.says("Send it back"))
        self.assertTrue(self.all.asks)
        self.assertTrue(self.says("The offers are the ones of last year"))
        self.assertEqual((self.state["why"], self.all.asks), ("The offers are the ones of last year", False))
        self.assertTrue(self.says("undo"))
        self.assertFalse(self.says("What time is it?"))                     # after Undo no sentence is a reason by itself
        self.assertTrue(self.says("approve it"))
        self.assertEqual((self.state["foot"], self.state["answer"]), ("done", "approved"))

    def test_a_question_for_a_reason_does_not_wait_for_ever(self):
        self.leave("one")
        self.all.look()
        self.says("send it back")
        self.now += approvals.REASON + 1
        self.assertFalse(self.says("Open the calculator"))
        self.assertEqual(self.state["foot"], "why")                         # with the mouse it still can be written

    def test_several(self):
        for name in "abc":
            self.leave(name, f"waiting\ntitle: {name.upper()}\n")
        self.all.look()
        self.all.tell()
        self.assertEqual(self.said, [("card many", {"count": 3, "title": "A"})])
        self.press("previous", "next", "next", "next")
        self.assertEqual((self.state["title"], self.state["at"]), ("C", 3))
        self.leave("0", "waiting\ntitle: New\n")
        self.all.look()
        self.assertEqual((self.state["title"], self.state["at"], self.state["of"]), ("C", 3, 4))        # what somebody looks at stays there
        self.all.tell()
        self.assertEqual(self.said[-1], ("card another", {"title": "New"}))
        self.press("previous", "approve")
        self.now += 10
        self.all.tick()
        self.assertEqual((self.state["title"], self.state["foot"], self.said[-1]), ("C", "ask", ("card next", {"title": "C"})))

    def test_a_press_that_was_meant_for_the_card_before(self):
        for name in "ab":
            self.leave(name)
        self.all.look()
        old = self.all.card.number
        self.press("approve")
        self.now += 10
        self.all.tick()
        self.all.did("approve", old)
        self.assertEqual((self.state["foot"], self.status("b")), ("ask", CARD))

    def test_somebody_else_answers_changes_or_takes_it_away(self):
        for name in "ab":
            self.leave(name)
        self.all.look()
        self.press("next")
        self.leave("a", "approved\n")
        self.all.look()
        self.assertEqual((self.state["at"], self.state["of"], self.all.card.folder.name), (1, 1, "b"))
        self.leave("b", "waiting\ntitle: Another title\n")
        self.all.look()
        self.assertEqual((self.state["title"], self.said), ("Another title", []))
        self.all.tell()
        self.press("approve")
        self.leave("b", "sent back\nby another program\n")
        self.all.look()
        self.assertEqual(self.state["foot"], "done")
        self.now += 10
        self.all.tick()
        self.assertEqual((self.state, self.said[-1][0], self.status("b")), (None, "card gone", "sent back\nby another program\n"))

    def test_pictures_that_come_after_the_card(self):
        self.leave("one")
        self.all.look()
        self.assertEqual(self.state["after"], "")
        (self.folder / "one" / "after.png").write_bytes(b"1")
        self.all.look()
        self.all.look()
        self.assertEqual(Path(self.state["after"]).name, "after.png")

    def test_a_card_that_waits_again(self):
        self.leave("one")
        self.all.look()
        self.press("send Too small")
        self.now += 10
        self.all.tick()
        self.all.look()
        self.leave("one", CARD.replace("New front page", "Second try, larger"))
        self.all.look()
        self.all.tell()
        self.assertEqual((self.state["title"], self.said[-1][0]), ("Second try, larger", "card one"))

    def test_an_answer_that_cannot_be_written_is_not_lost_in_silence(self):
        self.leave("one")
        self.all.look()
        self.press("approve")
        self.now += 10
        with mock.patch.object(approvals.os, "replace", side_effect=PermissionError):
            self.all.tick()
        self.assertEqual((self.state["foot"], self.said[-1][0], os.listdir(self.folder / "one")), ("ask", "card failed", ["status.md"]))

    def test_an_answer_when_everything_ends(self):
        self.leave("one")
        self.all.look()
        self.press("approve")
        self.all.tick(now=True)
        self.assertTrue(self.status("one").startswith("approved\n"))

    def test_nothing_is_read_while_nothing_changes(self):
        self.leave("one")
        self.all.look()
        self.all.look()
        with mock.patch.object(approvals, "read", side_effect=AssertionError("it was read once more")):
            for _ in range(3):
                self.all.look()
        self.assertEqual(len([state for state in self.states if state]), 2)

    def test_the_page(self):
        self.leave("one", card_html=b"1")
        self.all.look()
        self.press("page")
        self.assertEqual(self.opened, [str(self.folder / "one" / "card.html")])

    def test_every_sentence_is_there_in_both_languages(self):
        for name in ("one", "another", "many", "next", "approved", "sent back", "why", "needs why", "undone", "gone", "failed"):
            self.assertEqual(len(SENTENCES[f"card {name}"]), 2)


if __name__ == "__main__":
    unittest.main()
