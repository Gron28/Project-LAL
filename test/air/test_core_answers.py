"""What a reply to a question of the brake means: a long table of what people say, in English and Spanish, for every kind of question."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))

from air import call as calls                                           # noqa: E402
from air.call import Asked                                              # noqa: E402
from air.core.answers import OBJECTS                                    # noqa: E402
from air.core.brake import Deed                                         # noqa: E402
from air.speech import SENTENCES, Speech                                # noqa: E402

HINT, MODEL = "hint", "model"           # the question stays open and says how it is answered; the words go to the model, and nothing is done


def put(why, sentence, lang="en", options=("yes", "no"), ordered="", detail="", to="", hard=None, **parts):
    """A question as the brake puts it, with the deed behind it."""
    say = Speech(lang=lang)
    deed = Deed(why, None, "", sentence, parts, detail, to=to)
    asked = Asked(say(sentence, **parts), options, "", detail, not deed.spoken_yes if hard is None else hard)
    return asked.of_core(600, 45, deed, say, ordered)


def meant(asked, reply, over=False):
    found = asked.heard(reply, over)
    return {"": HINT, None: MODEL}.get(found, found)


# Each of these is said to every question of its language that needs more than a bare yes. {it} is the deed with its object: “send it”, “mandalo”.
ALWAYS_THE_SAME = {
    "en": {
        "yes": ("yes, {it}", "yes {it}", "yeah, {it}", "yep, {it} please", "{it}", "{it}, please", "{it} now", "ok, {it}", "okay {it}", "sure, {it}",
                "sure, go ahead and {it}", "go ahead, {it}", "yes yes, {it}", "yes, please {it}", "yes, you can {it}", "you may {it}",
                "of course, {it}", "yes, {it}, thank you", "yes, that's right, {it}", "yes, I said {it}", "yes, {it}, I'm sure", "right, {it}",
                "please {it}", "yes, just {it}", "yes, {it} already", "yes, {it} right away", "alright, {it}", "yes, {it}, that's fine",
                "I want you to {it}", "yes, press it", "yes, click it", "yes, press the button", "yes, I allow it", "Yes. {it}.",
                "so yes, {it}", "yes, do it, {it}", "yes, {it} because I'm in a hurry", "yes, {it}, I'm done with it",
                "yes, {it}, I don't need it anymore", "{it}, she is waiting", "yes, {it}, I told you"),
        HINT: ("yes", "yeah", "yep", "sure", "ok", "okay", "yes please", "go ahead", "yes, go ahead", "do it", "just do it", "yes do it", "of course",
               "that's right", "yes, that's right", "yes I'm sure", "yes, it's fine", "yes that's fine", "all right", "fine", "good", "right",
               "absolutely", "I agree", "yes, I said yes", "why not", "no problem", "yes, thank you", "sounds good", "be my guest", "please do",
               "yes, yes, yes", "yes, I'm done with it", "yes I did ask for that", "yes, I don't need it",
               "go on", "I don't mind", "please", "yes to all", "no, {it}", "no, I mean yes", "no, yes, {it}", "hello?"),
        "no": ("no", "No.", "nope", "no thanks", "no, thank you", "no no", "don't", "please don't", "don't do it", "do not do it", "no, don't do it",
               "no, leave it", "leave it", "never mind", "forget it", "not now", "absolutely not", "of course not", "don't {it}", "no, don't {it}",
               "do not {it}", "please don't {it}", "I don't want you to {it}", "no, I don't want that", "yes, don't {it}", "neither", "no way",
               "don't press it", "nothing", "you can't {it}", "no, not that one", "ok no", "yes, no", "don't ask me again", "nah"),
        MODEL: ("yes, but first add a greeting", "yes, but wait until Monday", "yes, {it} tomorrow", "yes, {it} later", "yes, {it} at five",
                "yes, {it} after lunch", "only if it is ready", "yes, {it} when Tom is here", "yes, but not that one", "no, the other one",
                "yes, the other one", "yes, {it} twice", "yes, and then lock the door", "yes, {it} and turn the music off", "first save it",
                "no, use the green one", "no, that's the wrong name", "what does it say?", "who is it for?", "which one?", "why?",
                "how much is it?", "is that the right address?", "I don't know", "maybe", "I'm not sure", "what do you think?",
                "how is the weather?", "let me think", "yes, if it is cheap", "no, call me later", "yes, but change the title",
                "instead write a poem", "I don't need it", "are you sure?", "did you {it}?", "yes, {it} without the picture")},
    "es": {
        "yes": ("sí, {it}", "si {it}", "{it}", "{it}, por favor", "dale, {it}", "sí, dale, {it}", "sí, por favor, {it}", "bueno, {it}", "ok, {it}",
                "claro, {it}", "claro que sí, {it}", "sí, {it} ya", "{it} ya", "sí, {it} nomás", "sí, {it} ahora", "de una, {it}", "listo, {it}",
                "sí, quiero que {it}", "sí, {it}, gracias", "sí, te dije que {it}", "por supuesto, {it}", "adelante, {it}", "sí sí, {it}",
                "sí, {it}, está bien", "sí, {it}, estoy seguro", "sí, presionalo", "sí, apretalo", "sí, tocá el botón", "sí, lo permito",
                "podés, {it}", "Sí. {it}.", "sí, hacelo, {it}", "vale, {it}", "perfecto, {it}", "sí, {it} de una vez", "sí, {it} rápido",
                "sí, {it}, ya no lo uso", "sí, {it}, no lo necesito más", "{it}, ya terminé"),
        HINT: ("sí", "si", "dale", "sí, dale", "sí, por favor", "claro", "claro que sí", "hacelo", "sí, hacelo", "hacelo ya", "hacelo nomás",
               "por supuesto", "obvio", "adelante", "sí, adelante", "bueno", "está bien", "sí, está bien", "de acuerdo", "de una", "listo",
               "listo, dale", "te dije que sí", "sí, estoy seguro",
               "sí, claro", "sí, gracias", "sí, sí", "vale", "perfecto", "ok", "por qué no", "no hay problema",
               "sí a todo", "no, {it}", "no, sí, {it}", "seguí",
               "sí, no lo necesito más", "sí, ya terminé"),
        "no": ("no", "No.", "no, gracias", "mejor no", "no no", "no lo hagas", "no, no lo hagas", "no, dejalo", "dejalo", "no hagas eso",
               "ahora no", "claro que no", "para nada", "no quiero", "no, no quiero que {it}", "ni loco", "no, eso no", "sí, no", "bueno, no",
               "no importa", "olvidalo", "nada", "ninguno", "no lo presiones", "no me preguntes más", "no, por favor", "nunca"),
        MODEL: ("sí, pero primero agregá un saludo", "sí, pero esperá al lunes", "sí, {it} mañana", "sí, {it} más tarde", "sí, {it} a las cinco",
                "sí, {it} después de comer", "solo si está listo", "sí, el otro", "no, el otro", "sí, {it} dos veces",
                "sí, y después cerrá la puerta",
                "sí, {it} y apagá la música", "primero guardalo", "no, usá el verde", "no, ese nombre está mal", "¿qué dice?", "¿para quién es?",
                "¿cuál?", "¿por qué?", "¿cuánto cuesta?", "no sé", "tal vez", "no estoy seguro", "¿qué te parece?", "sí, si es barato",
                "no, llamame más tarde", "sí, pero cambiá el título", "mejor escribí un poema", "¿estás seguro?", "sí, {it} sin la foto",
                "dejame pensar", "lo que quieras")},
}
# (reason, sentence, its parts, the deed in English, the deed in Spanish)
HARD = (
    ("send", "brake send", {"what": "“Send”", "title": "Inbox"}, "send it|send the email|submit it|send that",
     "mandalo|envialo|mandá el mail|enviá eso"),
    ("send", "brake may send", {"what": "“Hello”"}, "send it|send the message", "mandalo|mandá el mensaje"),
    ("send", "brake sheet", {"title": "Chat"}, "send it|press there", "mandalo|presioná ahí"),
    ("publish", "brake publish", {"what": "“Post”", "title": "Forum"}, "publish it|post it|post the comment", "publicalo|publicá el comentario"),
    ("pay", "brake pays", {"amount": "$ 49.90", "what": "“Buy now”", "title": "Shop"}, "pay it|buy it|pay the order", "pagalo|compralo|pagá eso"),
    ("pay", "brake pay", {"what": "“Place order”", "title": "Shop"}, "pay it|pay for it|place the order", "pagalo|pagá el pedido"),
    ("delete", "brake deletes", {"what": "“Report.docx”", "title": "Files"}, "delete it|delete the file|remove it|delete the report",
     "borralo|borrá el archivo|eliminalo"),
    ("delete", "brake delete for good", {"what": "“Empty”", "title": "Bin"}, "delete it|empty it", "borralo|vacialo"),
    ("install", "brake install", {"what": "“Install”", "title": "Setup"}, "install it|install the program", "instalalo|instalá el programa"),
    ("destroy", "brake destroys", {"line": "rm old.txt"}, "run it|run the command|delete it", "ejecutalo|corré el comando|borralo"),
    ("own", "brake own", {"line": "set x"}, "run it", "ejecutalo|corrélo"),
    ("publish", "brake publishes", {"line": "push it"}, "run it", "ejecutalo"),
    ("destroy", "brake pastes", {"title": "Shell"}, "paste it", "pegalo"),
    ("power", "brake power", {"what": "alt+f4"}, "press it|shut it down|restart it", "presionalo|apagala"),
    ("over", "brake may over", {"what": "“notes.txt”"}, "replace it|overwrite it|replace the file", "reemplazalo|reemplazá el archivo"),
)
SOFT = (("close", "brake close", {"title": "Notes"}, "close it", "cerralo"), ("close", "brake may close", {"what": "“Notes”"}, "close it", "cerralo"))
SAVES = {"what": "“Don't save”", "title": "Paint", "said": "Do you want to save changes to Untitled?"}
GUARDA = {"what": "“No guardar”", "title": "Paint", "said": "¿Querés guardar los cambios?"}


class Table(unittest.TestCase):
    def check(self, asked, reply, wanted):
        with self.subTest(question=asked.text, reply=reply):
            self.assertEqual(meant(asked, reply), wanted)

    def test_the_table_is_long(self):
        for lang, rows in ALWAYS_THE_SAME.items():
            self.assertGreater(sum(map(len, rows.values())), 100, lang)

    def test_what_needs_the_deed_by_name(self):
        for why, sentence, parts, *both in HARD:
            for lang, deeds in zip(("en", "es"), both):
                for options in (("yes", "no"), ("yes", "always", "no")):
                    asked = put(why, sentence, lang, options, **parts)
                    for wanted, replies in ALWAYS_THE_SAME[lang].items():
                        for reply in replies:
                            for it in deeds.split("|") if "{it}" in reply else ("",):
                                self.check(asked, reply.format(it=it), wanted)

    def test_what_a_bare_yes_is_enough_for(self):
        for why, sentence, parts, *both in SOFT:
            for lang, it in zip(("en", "es"), both):
                asked = put(why, sentence, lang, **parts)
                for wanted, replies in ALWAYS_THE_SAME[lang].items():
                    for reply in replies:
                        if wanted == HINT:              # each of them is a yes now, unless it says no as well, or nothing
                            wants = HINT if calls.words_of(reply).startswith(("no it", "no si", "no yes", "no {", "no i mean", "hello")) \
                                else "yes"
                        else:
                            wants = wanted
                        self.check(asked, reply.format(it=it), wants)

    def test_a_button_whose_name_is_a_no(self):
        """“Don't save” is what the button says, and so what the owner says when they want it pressed."""
        english, spanish = put("delete", "brake answers", **SAVES), put("delete", "brake answers", "es", **GUARDA)
        for asked, wanted, replies in (
                (english, "yes", ("yes, don't save", "yes don't save it", "don't save", "don't save it", "do not save it", "yes, press it",
                                  "yes, press don't save", "ok, don't save", "press don't save", "Don’t save.", "right, don't save it",
                                  "yes, don't save the changes")),
                (english, "no", ("no", "no thanks", "don't press it", "leave it", "don't do it")),
                (english, HINT, ("yes", "ok", "go ahead", "no, don't save", "yes, no")),
                (english, MODEL, ("yes, save it", "save it", "no, save it", "save the changes", "yes, save it first", "yes, but save a copy",
                                  "don't save it, print it", "what changes?")),
                (spanish, "yes", ("sí, no guardar", "sí, no guardes", "no guardes", "no lo guardes", "no guardar", "sí, presioná no guardar",
                                  "sí, no lo guardes", "dale, no guardes los cambios", "sí, presionalo")),
                (spanish, "no", ("no", "no, gracias", "no lo presiones", "dejalo", "no lo hagas")),
                (spanish, HINT, ("sí", "dale", "no, no guardes")),
                (spanish, MODEL, ("sí, guardalo", "guardalo", "no, guardalo", "guardá los cambios", "sí, guardá una copia"))):
            for reply in replies:
                self.check(asked, reply, wanted)
        for lang, reply in (("en", "yes, press no"), ("en", "press no"), ("es", "sí, presioná no")):
            self.check(put("delete", "brake answers", lang, what="“No”", title="Tool", said="Keep it?"), reply, "yes")
        self.check(put("delete", "brake answers", what="“No”", title="Tool", said="Keep it?"), "no", "no")

    def test_a_button_that_cancels_something(self):
        asked = put("delete", "brake delete", what="“Cancel subscription”", title="Account")
        for reply, wanted in (("yes, cancel it", "yes"), ("yes, cancel the subscription", "yes"), ("yes", HINT), ("no", "no"),
                              ("no, don't cancel it", "no")):
            self.check(asked, reply, wanted)
        self.assertTrue(asked.chooses("yes cancel it"))                 # so that it does not end the work
        self.assertFalse(asked.chooses("cancel"))                       # and this one still does
        self.assertFalse(put("send", "brake send", what="“Send”", title="Mail").chooses("yes cancel it"))

    def test_the_name_of_who_gets_it(self):
        """The owner names people. The right name changes nothing, and another one changes everything."""
        nobody = put("send", "brake send", what="“Send”", title="Inbox", ordered="send the mail to ana and thank her")
        for reply, wanted in (("yes, send it to Ana", "yes"), ("yes, send Ana the mail", "yes"), ("send it to Ana", "yes"), ("send it to her", "yes"),
                              ("yes, send it to Tom", MODEL), ("send it to Tom", MODEL), ("yes, to Ana", HINT), ("yes, to Tom", MODEL),
                              ("yes, send it to Ana and Tom", MODEL), ("yes and also send one to Tom", MODEL)):
            self.check(nobody, reply, wanted)
        spanish = put("send", "brake send", "es", what="“Enviar”", title="Recibidos", ordered="mandale un mail a ana")
        for reply, wanted in (("sí, mandáselo a Ana", "yes"), ("sí, mandale el mail a Ana", "yes"), ("sí, mandáselo a Tomás", MODEL)):
            self.check(spanish, reply, wanted)
        ana = put("send", "brake may send", what="“Hi” to “Ana”", to="Ana", ordered="write to ana, and then to tom")
        for reply, wanted in (("yes, send it to Ana", "yes"), ("yes, send it to Tom", MODEL)):
            self.check(ana, reply, wanted)
        titled = put("send", "brake send", what="“Send”", title="Ana Ruiz", ordered="write to ana, and then to tom")
        for reply, wanted in (("yes, send it to Ana", "yes"), ("yes, send it to Tom", MODEL)):
            self.check(titled, reply, wanted)
        opened = put("send", "brake send", what="“Send”", title="Inbox - Postbox", ordered="go to postbox and write to ana")
        self.check(opened, "yes, send it to Ana", "yes")                # the program is nobody who gets it

    def test_the_name_of_the_thing(self):
        one = put("delete", "brake deletes", what="“a.txt”", title="Files", ordered="delete a.txt and b.txt")
        for reply, wanted in (("yes, delete a.txt", "yes"), ("yes, delete b.txt", MODEL), ("yes, delete the old one", MODEL),
                              ("yes, send it", MODEL)):
            self.check(one, reply, wanted)
        report = put("delete", "brake deletes", what="“Report.docx”", title="Files")
        for reply, wanted in (("yes, the report", "yes"), ("the report", MODEL), ("yes, the files", HINT)):
            self.check(report, reply, wanted)

    def test_what_people_say_besides(self):
        """Single sentences that were once understood wrongly, or could be."""
        send = put("send", "brake send", what="“Send”", title="Inbox", ordered="write to ana that i come at five")
        delete = put("delete", "brake deletes", what="“Report.docx”", title="Files", ordered="delete the old report")
        pay = put("pay", "brake pays", amount="$ 49.90", what="“Buy now”", title="Shop")
        shut = put("close", "brake close", title="Notes")
        unsaved = put("delete", "brake answers", **SAVES)
        lost = put("delete", "brake unsaved", title="*The ferry leaves at nine - Notepad")
        for asked, wanted, replies in (
                # A window is to be closed without saving. None of these is a no, and nobody is asked again
                (lost, "yes", "Don't save.|Don't save it, just close it.|No, I said do not, do not save it.|no, don't save|close it but don't save|"
                              "Press don't save. Press the button that says don't save.|yes, throw them away|"
                              "discard them|yes, don't save the changes|no guardes|no, te dije que no lo guardes|cerralo sin guardar"),
                (lost, HINT, "yes|ok|close it|I said close it"), (lost, "no", "no|don't throw them away"),
                (lost, MODEL, "save it|no, save it|yes, but save it first|don't close it, don't save it|no, leave it open and don't save|"
                              "don't save it yet|don't save, open the other one|what changes?|guardalo|no lo cierres"),
                (shut, "yes", "Don't save.|Don't save it, just close it.|No, I said do not, do not save it.|Close this and don't say|close it without saving|"
                              "yes, and don't save|close the damn window|I said close it|no guardes|cerralo sin guardar"),
                (shut, HINT, "No, don't save"), (shut, "no", "no, don't close it|don't close it|no don't"),
                (shut, MODEL, "don't close it, don't save it|no, leave it open and don't save|save it first|don't save it yet"),
                (send, "yes", "send|yes. Send. It.|hell yes send it|send it anyway|yes send it at once|oh yes send it|send him the message|"
                              "si mandalo|sí, mandáselo|que sí, mandalo|I need you to send it|let's send it|yes, send it as it is|"
                              "yes, thanks a lot, send it|no problem, send it|why not, send it"),
                (send, "no", "send it, no|yes, send it. No, don't.|you should not send it|you better not send it|better not|don't you dare|que no|"
                             "que no lo mandes|no se lo mandes|ni se te ocurra|I said don't send it|I said no|no, that's fine|yes send nothing"),
                (send, HINT, "will you send it?|can you send it?|¿lo mandás?|no no, mandalo|no I said yes|yes, we can|do it now|"
                             "okay fine|yes, thanks a lot"),
                (send, MODEL, "did you send it?|he said send it|send it whenever|yes send it from my work account|yes, send it to everyone|"
                              "yes, send, but not now|let it be|yes let him know|mandalo si está bien|si está bien, mandalo|I always send it|"
                              "mandalo cuando puedas|yes, send it at five|yes, send it as a picture of Tom|keep it|the second|too late"),
                (delete, "yes", "yes, get rid of it|get rid of it|throw it away|yes, trash it|yes, delete it for good|delete it forever|"
                                "sí, borralo para siempre|sí, tiralo a la basura|sí, sacalo|sí, borralo todo"),
                (delete, MODEL, "delete the old report|yes delete the old one|yes, delete everything|delete it but keep a copy|keep it|no keep it|"
                                "yes, both|yes, only that one"),
                (pay, "yes", "yes, buy now|yes, pay the 49.90|yes, order it|sí, compralo|yes, go ahead and buy it"),
                (pay, MODEL, "yes, pay with the other card|yes pay with my card|yes pay forty nine|sí, comprá dos|too expensive|muy caro"),
                (shut, "yes", "yes that's right|yes I'm sure|yes it's fine|yes, I don't need it|yeah, I'm done with it|yes I did ask for that|"
                              "yes, shut it|yes, the notes|sí, ya terminé|close all"),
                (shut, MODEL, "yes, save it first|yes I need it|I need it|yes, minimize it|no, minimize it|leave it open|no, keep it open|"
                              "I'm still using it|yes, but save|I don't need it"),
                (unsaved, "yes", "discard it|yes, close without saving|no need to save|I don't want to save it|don't bother saving|"
                                 "yes, exit without saving"),
                (unsaved, MODEL, "save|keep the changes and print|yes, close it")):
            for reply in replies.split("|"):
                self.check(asked, reply, wanted)
        for_good = put("delete", "brake deletes", "es", ("yes", "always", "no"), what="“a”", title="b")
        self.check(for_good, "sí, borralo para siempre", "yes")         # for ever, and not each time

    def test_all_of_them(self):
        many, once = (put("send", "brake send", options=options, what="“Send”", title="Mail") for options in (("yes", "always", "no"), ("yes", "no")))
        for reply, wanted, single in (
                ("yes to all, send them", "always", "yes"), ("yes, always send them", "always", "yes"),
                ("send it, don't ask me again", "always", "yes"),
                ("yes to all", HINT, HINT), ("always", HINT, HINT), ("yes, don't ask again", HINT, HINT), ("stop asking", "no", "no"),
                ("sí a todos, mandalos", "always", "yes"), ("sí, mandalo, no me preguntes más", "always", "yes"),
                ("no, don't ask me again", "no", "no"),
                ("send them all", "yes", "yes"), ("not always", "no", "no"), ("you always ask me", MODEL, MODEL),
                ("yes to all but not to Tom", MODEL, MODEL)):
            self.check(many, reply, wanted)
            self.check(once, reply, single)
        soft = put("close", "brake close", options=("yes", "always", "no"), title="Notes")
        self.check(soft, "yes to all", "always")

    def test_while_the_question_is_still_read(self):
        """Then the deed alone may be a piece of the question. A yes with it is none."""
        asked = put("send", "brake send", what="“Send”", title="Inbox")
        for reply, wanted in (("send it", HINT), ("yes, send it", "yes"), ("no", "no"), ("yes", HINT)):
            self.assertEqual(meant(asked, reply, over=True), wanted, reply)


class Hints(unittest.TestCase):
    """What the question tells its owner to say is a yes to this question, in its own language."""

    def test_every_question(self):
        reasons = {"send": "send", "pay": "pay", "delete": "delete", "publish": "publish", "install": "install", "close": "close", "over": "over",
                   "sign": "press", "power": "press", "destroy": "press", "own": "press", "remote": "press"}
        shapes = {"what": "“X”", "title": "Tab", "amount": "$ 5", "line": "a -b", "said": "Sure?", "count": 2, "keys": "enter", "onto": "“Y”",
                  "name": "“X”", "into": "“Y”", "place": "“Y”"}
        names = [name for name in SENTENCES if name.startswith("brake ") and "?" in SENTENCES[name][0]]
        self.assertGreater(len(names), 20)
        for sentence in (*names, "may press", "may key"):
            for why in reasons:
                for lang in ("en", "es"):
                    asked = put(why, sentence, lang, hard=True, **shapes)
                    with self.subTest(asked.text, why=why, hint=asked.hint):
                        words = asked.hint.split("“")[1].split("”")[0]
                        self.assertTrue(asked.hint.startswith("Say “yes, " if lang == "en" else "Decí “sí, "))
                        self.assertLess(len(asked.hint), 32)
                        self.assertEqual(asked.heard(words), "yes")
                        self.assertEqual(asked.heard(words, over=True), "yes")
                        self.assertEqual(asked.heard(asked.hint), "yes")            # also with “say” before it

    def test_which_word_it_is(self):
        for (why, sentence, parts), english, spanish in (
                (HARD[0][:3], "yes, send it", "sí, mandalo"), (HARD[3][:3], "yes, publish it", "sí, publicalo"),
                (HARD[4][:3], "yes, pay it", "sí, pagalo"), (HARD[6][:3], "yes, delete it", "sí, borralo"),
                (HARD[8][:3], "yes, install it", "sí, instalalo"), (HARD[9][:3], "yes, run it", "sí, ejecutalo"),
                (HARD[12][:3], "yes, paste it", "sí, pegalo"), (("delete", "brake answers", SAVES), "yes, press it", "sí, presionalo"),
                (("install", "brake install", {"what": "“Turn off”", "title": "Shield"}), "yes, press it", "sí, presionalo"),
                (("sign", "brake may do", {"what": "accept the terms"}), "yes, I allow it", "sí, lo permito")):
            self.assertEqual(put(why, sentence, **parts).hint, f"Say “{english}”.")
            self.assertEqual(put(why, sentence, "es", **parts).hint, f"Decí “{spanish}”.")

    def test_only_where_a_bare_yes_is_not_enough(self):
        self.assertEqual(put("close", "brake close", title="Notes").hint, "")
        self.assertEqual(Asked("Which one?", ("a", "b"), "a").of_core(600, 45).hint, "")

    def test_a_question_without_a_deed(self):
        """An ability asks by itself, or the brake has let go of its deed already."""
        for text, words, hard in (("May I send this?", "yes, send it", True), ("May the computer sleep?", "yes", False)):
            asked = Asked(text, ("yes", "no"), "no", "", hard).of_core(600, 45)
            self.assertEqual(asked.heard(words), "yes")

    def test_every_object_is_one_word(self):
        self.assertTrue(all(calls.words_of(word) == word for words in OBJECTS.values() for word in words))


if __name__ == "__main__":
    unittest.main()
