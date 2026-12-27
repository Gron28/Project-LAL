"""The name that the model gives and the name of what lies there: which pairs are a clear mismatch, and what the brake makes of it.

The pairs are what programs on Windows and web pages really tell about their controls, in English and Spanish: Notepad, the Explorer, Paint, the
calculator, the Settings, Excel, Edge, Gmail, WhatsApp, shops. A false alarm costs a question to the model, a miss costs a wrong press.
"""
import pathlib
import sys
import unittest

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[2] / "src"), str(pathlib.Path(__file__).resolve().parent)]
from core_screen import click, room
from test_core_brake import World
from air.basics import Element
from air.core import names

B, F, L, I, T, M, X, C, K = "button", "field", "link", "list item", "tab", "menu item", "text", "cell", "check box"
# what the model says, what lies there, what else is in the window. All of these are fine: the press is the one that was meant, or nobody can say.
FINE = [
    ("Save", (B, "Save (Ctrl+S)"), []),
    ("Guardar", (B, "Save"), [(B, "Cancel")]),
    ("Close", (B, "Cerrar"), [(B, "Minimizar")]),
    ("Save", (B, ""), [(B, "Cancel")]),                                         # a sign without a name
    ("Save", (B, "💾"), [(M, "Save")]),
    ("Save icon", (B, "toolStripButton3"), [(M, "Save")]),                      # the name that a programmer gave it
    ("Brush", (B, "Pincel"), [(B, "Lápiz"), (B, "Borrador")]),
    ("Red", (B, "Rojo"), [(B, "Azul"), (B, "Verde")]),
    ("Fill tool", (B, "Relleno con color"), [(B, "Texto")]),
    ("5", (B, "Five"), [(B, "Six"), (I, "5 + 5 = 10")]),
    ("Equals", (B, "Es igual a"), [(B, "Más")]),
    ("Plus", (B, "Suma"), [(B, "Resta")]),
    ("New tab", (B, "Nueva pestaña"), [(T, "Inbox")]),
    ("X", (B, "Close tab"), [(T, "Inbox")]),
    ("Anna Smith", (I, "Anna Smith, see you tomorrow, 10:32, 2 unread messages"), [(I, "Bob Jones, ok, 09:12")]),
    ("Delete", (I, "Invoice 12, 3 March, 1.2 MB"), [(B, "Delete")]),            # the bin in the row, which the program does not tell of
    ("Close tab", (T, "Shop - Little Museum"), [(B, "Close tab")]),
    ("Name", (F, "Enter your full name"), [(F, "Email")]),
    ("Search", (F, "Type here to find something"), [(B, "Search")]),
    ("Arial", ("choice", "Font", "Arial"), [(B, "Bold")]),
    ("Email address", (F, "you@example.com"), [(X, "Email address")]),          # the hint of a field instead of its label
    ("Sign in", (B, "Iniciar sesión"), [(L, "Create account")]),
    ("Log in", (B, "Sign in"), [(L, "Help")]),
    ("OK", (B, "Aceptar"), [(B, "Cancelar")]),
    ("Next", (B, "Continue"), [(B, "Back")]),
    ("Reply", (B, "Reply to Anna Smith"), [(B, "Reply")]),
    ("Send", (B, "Enviar ‪(Ctrl-Enter)‬"), [(B, "Descartar borrador")]),
    ("Quarterly report 2026", (I, "Quarterly rep…"), [(I, "Quarterly report 2026")]),
    ("Nike shoes", (L, "Photo 1 of 4"), [(X, "Nike shoes, white", "in")]),      # the card of a shop is one link
    ("Add to cart", (B, "Agregar al carrito"), [(B, "Comprar ahora")]),
    ("three dots menu", (B, "More options"), [(B, "Search")]),
    ("gear icon", (B, "Configuración"), [(B, "Inicio")]),
    ("hamburger menu", (B, "Navigation"), [(M, "File")]),
    ("Play", (B, "Pause (k)"), [(B, "Next (Shift+n)")]),
    ("first result", (L, "Whales of the south - Harbour Encyclopedia"), [(L, "Images")]),
    ("Dark mode", (K, "Usar tema oscuro"), [(K, "Notificaciones")]),
    ("Downloads", (I, "Descargas"), [(I, "Documentos")]),
    ("Archivo", (M, "File"), [(M, "Edit")]),
    ("B3", (C, "42"), [(C, "17")]),
    ("Bold", (B, "Negrita (Ctrl+N)"), [(B, "Cursiva (Ctrl+K)")]),
    ("Seat 14C", (B, "14C, window seat, 25 dollars"), [(B, "14D, 25 dollars")]),
    ("Go back", (B, "Atrás"), [(B, "Adelante")]),
    ("Buy tickets", (B, "Get your tickets here"), [(L, "Opening hours")]),
    ("Compose", (B, "Redactar"), [(B, "Eliminar")]),
    ("Subscribe", (B, "Suscribirse a Canal Azul."), [(B, "Me gusta")]),
    ("Insert picture", (B, "Imágenes"), [(B, "Formas")]),
    ("Font size", ("choice", "Tamaño de fuente", "11"), [("choice", "Fuente", "Calibri")]),
    ("Wi-Fi", (B, "Wi-Fi HomeNet, connected"), [(B, "Bluetooth")]),
    ("Volume", (B, "Speakers: 64%"), [(B, "Battery status")]),
    ("Start", (B, "Inicio"), [(B, "Buscar")]),
    ("Trash", (I, "Papelera de reciclaje"), [(I, "Air")]),
    ("Page 2", (L, "2"), [(L, "3")]),
    ("Accept all", (B, "Accept all cookies"), [(B, "Reject all")]),
    ("Got it", (B, "Entendido"), []),
    ("Sort by date", ("menu item", "Fecha de modificación"), [(M, "Nombre")]),
    ("View cart", (L, "Shopping cart, 2 items"), [(L, "Orders")]),
    ("Like", (B, "Like this video along with 1,204 other people"), [(B, "Dislike this video")]),
    ("Attach file", (B, "Adjuntar"), [(M, "Documento")]),
    ("Emoji", (B, "Abrir panel de emojis"), [(B, "Adjuntar")]),
    ("Row 3", (I, "Milk 1.20"), [(I, "Bread 2.00")]),
    ("Full screen", (B, "Pantalla completa (f)"), [(B, "Configuración")]),
    ("Zoom in", (B, "Acercar"), [(B, "Alejar")]),
    ("Sunday 27", (B, "27"), [(B, "28")]),
    ("Notepad", (I, "Bloc de notas, Aplicación"), [(I, "Paint, Aplicación")]),
    ("Paste", (B, "Pegar"), [(B, "Cortar")]),
    ("Message Anna", (F, "Type a message"), [(F, "Search or start a new chat")]),
    ("Add a comment", (F, "Escribe un comentario..."), []),
    ("Search button", (B, "Buscar en Google"), [(B, "Voy a tener suerte")]),
    ("Text", (B, "Texto"), [(B, "Pincel")]),
    ("Triangle", (I, "Triángulo isósceles"), [(I, "Rectángulo")]),
    ("Eraser", (B, "Borrador"), [(B, "Lápiz")]),
    ("Continue as guest", (L, "Comprar como invitado"), [(B, "Ingresar")]),
    ("Turn off", (B, "Apagar"), [(B, "Reiniciar")]),
]
# These are another thing than what was wanted. The last one is where the wanted thing lies: its place in the list, or None when nobody knows.
WRONG = [
    ("Reply", (B, "Delete"), [(B, "Archive"), (B, "Reply")], 1),
    ("Responder", (B, "Eliminar"), [(B, "Responder"), (B, "Archivar")], 0),
    ("Save", (B, "Don't save"), [(B, "Save"), (B, "Cancel")], 0),
    ("Guardar", (B, "No guardar"), [(B, "Cancelar")], None),
    ("Reply", (B, "Reply all"), [(B, "Reply"), (B, "Forward")], 0),
    ("Save", (M, "Save as..."), [(M, "Save"), (M, "Print")], 0),
    ("Guardar", (M, "Guardar como"), [(M, "Guardar"), (M, "Imprimir")], 0),
    ("Cancel", (B, "Send"), [], None),
    ("Cancelar", (B, "Enviar"), [], None),
    ("Close", (B, "Print"), [], None),
    ("Invoice 12", (I, "Invoice 13"), [(I, "Invoice 12"), (I, "Invoice 14")], 0),
    ("Bob Jones", (I, "Anna Smith, see you tomorrow, 10:32"), [(I, "Bob Jones, ok, 09:12, 1 unread message")], 0),
    ("report.pdf", (I, "photo.jpg"), [(I, "report.pdf")], 0),
    ("5", (B, "Six"), [(B, "Five")], 0),
    ("7", (B, "Ocho"), [], None),
    ("Edit note", (B, "Delete note"), [], None),
    ("Abrir archivo", (B, "Borrar archivo"), [], None),
    ("Email", (F, "Phone"), [(F, "Email"), (F, "Name")], 0),
    ("Asunto", (F, "Para"), [(F, "Asunto")], 0),
    ("Save changes", (B, "Discard changes"), [(B, "Save changes")], 0),
    ("Dark mode", (K, "Send usage data"), [(K, "Dark mode")], 0),
    ("Brush", (B, "Eraser"), [(B, "Brush"), (B, "Fill")], 0),
    ("Red", (B, "Blue"), [(B, "Red")], 0),
    ("Minimize", (B, "Close"), [(B, "Minimize"), (B, "Maximize")], 0),
    ("Minimizar", (B, "Cerrar"), [(B, "Maximizar")], None),
    ("Undo", (B, "Print (Ctrl+P)"), [(B, "Undo (Ctrl+Z)")], 0),
    ("Update now", (B, "Shut down"), [(B, "Update now")], 0),
    ("Home", (T, "Insert"), [(T, "Home"), (T, "Draw")], 0),
    ("Copiar", (M, "Eliminar"), [(M, "Cortar"), (M, "Copiar")], 1),
    ("the “Yes” button", (B, "Delete all"), [(B, "Yes"), (B, "No")], 0),
    ("Privacy settings", (L, "Delete account"), [(L, "Privacy settings")], 0),
    ("Sign out", (B, "Settings"), [(B, "Sign out")], 0),
    ("Download", (B, "Buy now"), [], None),
    ("Settings", (I, "Trash"), [(I, "Settings")], 0),
    ("Forward", (B, "Archive"), [(B, "Forward"), (B, "Spam")], 0),
    ("Inbox", (I, "Drafts 3"), [(I, "Inbox"), (I, "Sent")], 0),
    ("Sheet2", (T, "Sheet1"), [(T, "Sheet2")], 0),
    ("Mute", (B, "Leave call"), [(B, "Mute"), (B, "Camera")], 0),
    ("Accept", (B, "Decline"), [(B, "Accept")], 0),
    ("Rechazar", (B, "Aceptar"), [(B, "Rechazar")], 0),
    ("9", (B, "Multiply by"), [(B, "Nine")], 0),
    ("Rename", (M, "Delete"), [(M, "Rename"), (M, "Copy")], 0),
    ("Password", (F, "Email"), [("password", "Password")], 0),
    ("Print", (M, "Exit"), [(M, "Print")], 0),
    ("Pencil", (B, "Fill"), [(B, "Pencil")], 0),
    ("Tomorrow", (B, "Cancel meeting"), [(B, "Tomorrow")], 0),
    ("Mañana", (I, "Hoy"), [(I, "Mañana")], 0),
    ("Cerrar", (B, "Maximizar"), [(B, "Cerrar"), (B, "Minimizar")], 0),
    ("Reject all", (B, "Accept all"), [(B, "Reject all")], 0),
    ("Bluetooth", (B, "Airplane mode"), [(B, "Bluetooth")], 0),
    ("Insert", (M, "View"), [(M, "Insert"), (M, "Format")], 0),
    ("Unsubscribe", (L, "Subscribe"), [(L, "Unsubscribe")], 0),
    ("Compartir", (B, "Borrar"), [], None),
    ("Paste", (B, "Cut"), [], None),
]
# Known to be missed: they are right for one who knows the program, and a rule that finds them would find much that is fine.
MISSED = [
    ("Brush", (B, "Borrador"), [(B, "Pincel")]),                                # another language, and no word for a deed
    ("Delete", (I, "Budget 2026"), [(B, "Delete")]),                            # a row, but with no bin in it
    ("Red", (B, "Azul"), []),
]


def laid(one, others):
    """The control at the place and the others in rows below it, or with “in” inside of it."""
    def made(number, role, name, value="", box=None):
        return Element(str(number), role, name, value, box=box or (120, 200 + 30 * number, 300, 24))
    first = made(0, *one)
    return first, [made(n, *part[:2], box=(130, 202, 80, 20)) if part[2:] == ("in",) else made(n, *part) for n, part in enumerate(others, 1)]


def judged(wanted, one, others):
    first, rest = laid(one, others)
    return names.other(wanted, first, first.centre, [first, *rest]), rest


class Pairs(unittest.TestCase):
    def test_odd_names_are_no_alarm(self):
        alarms = [(wanted, one[1]) for wanted, one, others in FINE if judged(wanted, one, others)[0] is not None]
        self.assertEqual([], alarms, f"{len(alarms)} false alarms of {len(FINE)}")

    def test_another_thing_is_noticed(self):
        missed, wrong = [], []
        for wanted, one, others, where in WRONG:
            found, rest = judged(wanted, one, others)
            if found is None:
                missed.append((wanted, one[1]))
            elif found is not (rest[where] if where is not None else False):
                wrong.append((wanted, one[1], found))
        self.assertEqual(([], []), (missed, wrong), f"{len(missed)} missed of {len(WRONG)}")

    def test_what_is_missed_is_known(self):
        for wanted, one, others in MISSED:
            self.assertIsNone(judged(wanted, one, others)[0], (wanted, one[1]))


class Held(unittest.TestCase):
    """What the brake does with it."""

    def mail(self):
        return World(room("Mail", (B, "Reply"), (B, "Delete"), (B, "Archive"), (B, "Zoom")), said="answer the mail", answers=("yes",) * 5)

    def test_the_first_press_waits_and_the_second_goes(self):
        world = self.mail()
        said = world.press("Delete", "Reply")
        self.assertIn("lies button “Delete” and not “Reply”, so it was not pressed. “Reply” lies at 270, 182. If you mean “Delete”, do the same "
                      "again.", said)
        self.assertEqual([], world.played)
        self.assertEqual([], world.questions)                       # the owner has nothing to do with it yet
        self.assertEqual("asked", world.press("Delete", "Reply"))   # now it is a press like any other: before a deletion the owner is asked

    def test_the_right_name_goes_without_reading_the_window(self):
        world = self.mail()
        for means in ("Reply", "“Reply” button", "", "Responder"):
            world.screen.asked.clear()
            self.assertEqual("ok", world.press("Reply", means), means)
            read = world.screen.asked.count("look")
            world.screen.asked.clear()
            world.press("Reply")
            self.assertEqual(world.screen.asked.count("look"), read, means)

    def test_another_name_is_another_doubt(self):
        world = self.mail()
        self.assertIn("not pressed", world.press("Archive", "Reply"))
        self.assertIn("not pressed", world.press("Archive", "Delete"))
        self.assertIn("not pressed", world.press("Zoom", "Reply"))
        self.assertEqual("ok", world.press("Archive", "Reply"))

    def test_what_stands_before_it_goes_first(self):
        world = self.mail()
        reply, delete = world.find("Reply"), world.find("Delete")
        said = world.act([*click(reply), *click(delete)], "Archive")
        self.assertIn("not “Archive”", said)                        # it is about the last press, and the one before it is over
        self.assertEqual(1, [event[0] for event in world.played].count("down"))
        self.assertEqual("asked", world.act(click(delete), "Archive"))

    def test_the_right_button_as_well(self):
        world = self.mail()
        self.assertIn("not pressed", world.press("Delete", "Reply", button="right"))
        self.assertEqual("ok", world.press("Delete", "Reply", button="right"))

    def test_a_covered_or_scrolled_name_gets_no_place(self):
        world = World(room("Shop", (B, "Blue lamp"), (B, "Red lamp", "", (), "", (120, 2000, 90, 24))))
        self.assertEqual("ok", world.press("Blue lamp", "Red lamp"))                # what is scrolled away is not what was meant
        shop = room("Shop", (B, "Blue lamp"), (B, "Red lamp", "", (), "", (510, 160, 60, 20)))
        self.assertIn("“Red lamp” lies at 540, 170.", World(shop).press("Blue lamp", "Red lamp"))
        self.assertNotIn("540, 170", World(room("Note", (B, "x"), box=(500, 150, 100, 100)), shop).press("Blue lamp", "Red lamp"))

    def test_a_slow_window_is_not_read_again_for_it(self):
        world = self.mail()
        now = [0.0]
        world.brake.clock = lambda: now[0]
        world.screen.before = lambda what: what == "look" and now.__setitem__(0, now[0] + 1)
        world.press("Reply", "Blue thing")
        self.assertIn("Mail", world.brake.slow)
        world.screen.asked.clear()
        self.assertEqual("ok", world.press("Reply", "Green thing"))
        self.assertNotIn("look", world.screen.asked)

    def test_a_new_request_begins_anew(self):
        world = self.mail()
        self.assertIn("not pressed", world.press("Zoom", "Reply"))
        world.brake.begin("and now the next one")
        self.assertIn("not pressed", world.press("Zoom", "Reply"))


if __name__ == "__main__":
    unittest.main()
