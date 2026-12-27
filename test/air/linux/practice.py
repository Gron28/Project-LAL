"""A window to practise on, with every kind of control of GTK 3 and a record of what really happened to it.

    /usr/bin/python3 practice.py state.json

The file holds {"log": ["ready", "pressed Save", ...], "values": {"Name": "Ana", ...}}. Nothing in the window does anything to the computer.
"""
import json
import os
import sys
import time

import gi
gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_foreign("cairo")
from gi.repository import Gdk, GLib, Gtk        # noqa: E402

log, values = [], {}


def write():
    with open(sys.argv[1] + ".new", "w", encoding="utf-8") as file:
        json.dump({"log": log, "values": values}, file, ensure_ascii=False)
    os.replace(sys.argv[1] + ".new", sys.argv[1])


def did(what):
    log.append(what)
    write()


def now(name, value):
    if values.get(name) != value:
        values[name] = value
        write()


# Pieces ------------------------------------------------------------------------------------------------------------------------

def entry(name, *below, keys=None):
    """An entry of a menu. With entries below it, it opens them."""
    plain = name.replace("_", "")
    item = Gtk.MenuItem.new_with_mnemonic(name)
    if below:
        item.set_submenu(menu(*below))
    else:
        item.connect("activate", lambda _: did(f"menu {plain}"))
    if keys:
        item.add_accelerator("activate", keys, *Gtk.accelerator_parse("<Control>s"), Gtk.AccelFlags.VISIBLE)
    return item


def menu(*entries):
    made = Gtk.Menu()
    for item in entries:
        made.append(item)
    made.show_all()
    return made


def button(name, where="", action=None):
    made = Gtk.Button.new_with_mnemonic(name)
    made.connect("clicked", lambda _: (did(f"pressed {name}" + (f" in {where}" if where else "")), action and action()))
    return made


def framed(name, *inside):
    frame, box = Gtk.Frame(label=name), Gtk.Box(spacing=8, margin=8)
    for widget in inside:
        box.pack_start(widget, False, False, 0)
    frame.add(box)
    return frame


def scrolled(widget, width, height):
    made = Gtk.ScrolledWindow(min_content_width=width, min_content_height=height)
    made.add(widget)
    return made


def listing(name, model, *columns, headings=False):
    """A list, a table or a tree. A column is (heading, renderer, which part of the renderer shows which column of the model)."""
    view = Gtk.TreeView(model=model, headers_visible=headings)
    view.get_accessible().set_name(name)
    for heading, renderer, shown in columns:
        view.append_column(Gtk.TreeViewColumn(heading, renderer, **shown))
    return view


def chosen(view, name, column=0):
    def changed(selection):
        model, at = selection.get_selected()
        now(name, model[at][column] if at else "")
    view.get_selection().connect("changed", changed)


# Pages -------------------------------------------------------------------------------------------------------------------------

def general():
    page = Gtk.Grid(row_spacing=6, column_spacing=12, margin=10)
    name, city, secret, number = Gtk.Entry(), Gtk.Entry(), Gtk.Entry(visibility=False), Gtk.Entry(text="A-1042", editable=False)
    notes, size, country = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD), Gtk.ComboBoxText(), Gtk.ComboBoxText.new_with_entry()
    amount, volume = Gtk.SpinButton.new_with_range(0, 100, 1), Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
    for word in ("Small", "Medium", "Large", "Extra large"):
        size.append_text(word)
    for word in ("Argentina", "Chile", "Uruguay"):
        country.append_text(word)
    size.set_active(1)
    amount.set_value(3)
    volume.set_value(40)
    rows = (("_Name:", name), ("City", city), ("Password", secret), ("Order number", number), ("Notes", scrolled(notes, 260, 60)), ("Size", size),
            ("Country", country), ("Amount", amount), ("Volume", volume))
    for i, (label, widget) in enumerate(rows):
        told = Gtk.Label.new_with_mnemonic(label)
        told.set_xalign(0)
        if label == "_Name:":           # only this one is tied to its box; the others just stand beside theirs
            told.set_mnemonic_widget(widget)
        page.attach(told, 0, i, 1, 1)
        page.attach(widget, 1, i, 1, 1)
    for word, box in (("Name", name), ("City", city), ("Password", secret), ("Country", country.get_child())):
        now(word, "")
        box.connect("changed", lambda box, word: now(word, box.get_text()), word)
    text = notes.get_buffer()
    text.connect("changed", lambda text: now("Notes", text.get_text(*text.get_bounds(), True)))
    size.connect("changed", lambda size: now("Size", size.get_active_text()))
    amount.connect("value-changed", lambda amount: now("Amount", amount.get_value_as_int()))
    volume.connect("value-changed", lambda volume: now("Volume", int(volume.get_value())))

    side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    news, dark, bold = Gtk.CheckButton(label="Newsletter"), Gtk.Switch(), Gtk.ToggleButton(label="Bold")
    for word, widget, sign in (("Newsletter", news, "toggled"), ("Dark mode", dark, "notify::active"), ("Bold", bold, "toggled")):
        now(word, False)
        widget.connect(sign, lambda widget, *_, word=word: now(word, widget.get_active()))
    red = Gtk.RadioButton(label="Red")
    colours = [red] + [Gtk.RadioButton(label=word, group=red) for word in ("Green", "Blue")]
    for one in colours:
        one.connect("toggled", lambda one: one.get_active() and now("Colour", one.get_label()))
    link = Gtk.LinkButton(uri="https://example.invalid/", label="Help page")
    link.connect("activate-link", lambda _: did("pressed Help page") or True)
    terms = Gtk.Label(label='Please read <a href="terms">the terms</a> first.', use_markup=True)
    terms.connect("activate-link", lambda _, address: did(f"link {address}") or True)
    address = Gtk.Entry()
    address.get_accessible().set_name("Address")
    prefer = Gtk.Button.new_from_icon_name("preferences-system", Gtk.IconSize.BUTTON)
    prefer.set_tooltip_text("Preferences")
    prefer.connect("clicked", lambda _: did("pressed Preferences"))
    more = Gtk.MenuButton(label="More", popup=menu(entry("Duplicate"), entry("Move away")))
    for widget in (framed("Colour", *colours), framed("Settings", news, Gtk.Label(label="Dark mode"), dark, bold),
                   framed("Delivery", address, button("Save", "Delivery")), framed("Payment", button("Save", "Payment")), link, terms):
        side.pack_start(widget, False, False, 0)
    page.attach(side, 2, 0, 1, 8)
    row = Gtk.Box(spacing=8)
    delete = button("Delete")
    delete.set_sensitive(False)
    for widget in (button("Send"), button("Cancel"), delete, prefer, more):
        row.pack_start(widget, False, False, 0)
    page.attach(row, 0, 9, 3, 1)
    return page


def lists():
    page, text = Gtk.Grid(row_spacing=10, column_spacing=12, margin=10), Gtk.CellRendererText
    cities = Gtk.ListStore(str)
    for i in range(3000):
        cities.append([f"City {i + 1}"])
    view = listing("Cities", cities, ("City", text(), {"text": 0}))
    chosen(view, "Cities")
    page.attach(scrolled(view, 200, 200), 0, 0, 1, 1)

    songs = Gtk.ListBox()
    songs.get_accessible().set_name("Songs")
    for i in range(30):
        row, box = Gtk.ListBoxRow(), Gtk.Box(spacing=10)
        box.add(Gtk.Label(label=f"Song {i + 1}"))
        box.add(Gtk.Label(label=f"{i % 5 + 2} minutes"))
        row.add(box)
        songs.add(row)
    songs.connect("row-selected", lambda _, row: now("Songs", f"Song {row.get_index() + 1}" if row else ""))
    page.attach(scrolled(songs, 200, 200), 1, 0, 1, 1)

    folders = Gtk.TreeStore(str)
    for word in ("Home", "Work", "Travel"):
        folders.append(folders.append(None, [word]), [f"{word} letters"])
    tree = listing("Folders", folders, ("Folder", text(), {"text": 0}))
    chosen(tree, "Folders")
    for sign, is_open in (("row-expanded", True), ("row-collapsed", False)):
        tree.connect(sign, lambda _, at, __, is_open=is_open: now(f"{folders[at][0]} open", is_open))
    page.attach(scrolled(tree, 200, 200), 2, 0, 1, 1)

    options, tick = Gtk.ListStore(bool, str), Gtk.CellRendererToggle()
    for word in ("Pictures", "Music", "Videos"):
        options.append([False, word])

    def toggled(_, row):
        options[row][0] = not options[row][0]
        now("Options", [word for on, word in options if on])
    tick.connect("toggled", toggled)
    page.attach(scrolled(listing("Options", options, ("On", tick, {"active": 0}), ("Kind", text(), {"text": 1})), 200, 110), 0, 1, 1, 1)

    files = Gtk.ListStore(str, str)
    icons = Gtk.IconView(model=files, text_column=0, columns=3, item_width=80, activate_on_single_click=False)
    icons.get_accessible().set_name("Files")
    for word in ("report.txt", "budget.xlsx", "photo.jpg"):
        files.append([word, ""])
    icons.connect("item-activated", lambda _, at: did(f"opened {files[at][0]}"))
    page.attach(scrolled(icons, 280, 110), 1, 1, 2, 1)

    copying = Gtk.ProgressBar(fraction=0.45)
    copying.get_accessible().set_name("Copying")
    page.attach(copying, 0, 2, 3, 1)
    return page


def table():
    model = Gtk.ListStore(str, str, str)
    for row in (("Apple", "1.20", "10"), ("Pear", "2.40", "3"), ("Plum", "0.90", "55")):
        model.append(row)
    price = Gtk.CellRendererText(editable=True)

    def edited(_, row, words):
        model[row][1] = words
        now("Prices", ["|".join(row) for row in model])
    price.connect("edited", edited)
    view = listing("Fruit", model, ("Fruit", Gtk.CellRendererText(), {"text": 0}), ("Price", price, {"text": 1}),
                   ("Stock", Gtk.CellRendererText(), {"text": 2}), headings=True)
    view.connect("row-activated", lambda view, row, _: did(f"opened {model[row][0]}"))
    return scrolled(view, 400, 300)


def drawing():
    """A sheet on which the left button draws."""
    area, at, lines = Gtk.DrawingArea(), {"start": None, "double": False}, []
    area.get_accessible().set_name("Paper")
    area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.BUTTON_MOTION_MASK)
    context = menu(entry("Clear drawing"), entry("Copy drawing"))
    context.attach_to_widget(area)

    def shown(_, pen):
        pen.set_source_rgb(1, 1, 1)
        pen.paint()
        pen.set_source_rgb(0.1, 0.1, 0.5)
        pen.set_line_width(3)
        for line in lines:
            for point in line:
                pen.line_to(*point)
            pen.stroke()

    def moved(_, event):
        if at["start"] and lines:
            lines[-1].append((event.x, event.y))
            area.queue_draw()

    def pressed(_, event):
        if event.type == Gdk.EventType.DOUBLE_BUTTON_PRESS:
            at["double"] = True
            did(f"double {event.x:.0f} {event.y:.0f}")
        elif event.type == Gdk.EventType.BUTTON_PRESS and event.button == 3:
            context.popup_at_pointer(event)
        elif event.type == Gdk.EventType.BUTTON_PRESS:
            at.update(start=(event.x, event.y), double=False)
            lines.append([(event.x, event.y)])

    def released(_, event):
        if event.button == 1 and at["start"] and not at["double"]:
            x, y = at["start"]
            far = abs(event.x - x) + abs(event.y - y) > 3
            shift = " with Shift" if event.state & Gdk.ModifierType.SHIFT_MASK else ""
            did(f"drawn {x:.0f} {y:.0f} {event.x:.0f} {event.y:.0f}{shift}" if far else f"left {x:.0f} {y:.0f}")
        if event.button == 1:
            at["start"] = None
    area.connect("draw", shown)
    area.connect("button-press-event", pressed)
    area.connect("motion-notify-event", moved)
    area.connect("button-release-event", released)
    return area


def dialogs(window):
    def message(blocking=False):
        box = Gtk.MessageDialog(transient_for=window, modal=True, buttons=Gtk.ButtonsType.OK, text="The parcel is on its way.")
        if not blocking:        # most have no title
            box.set_title("Delivery news")
        if blocking:            # the press is only answered when the dialog has been closed
            box.run()
            box.destroy()
            did("message closed")
        else:
            box.connect("response", lambda box, _: box.destroy() or did("message closed"))
            box.show()

    def rename():
        box = Gtk.Dialog(transient_for=window, modal=True, title="Rename")
        box.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Rename", Gtk.ResponseType.OK)
        box.set_default_response(Gtk.ResponseType.OK)
        field = Gtk.Entry(text="old.txt", activates_default=True)
        row = Gtk.Box(spacing=8, margin=12)
        row.add(Gtk.Label(label="New name"))
        row.add(field)
        box.get_content_area().add(row)
        box.connect("response", lambda box, what: (did(f"renamed to {field.get_text()}") if what == Gtk.ResponseType.OK else None, box.destroy()))
        box.show_all()

    def busy():
        time.sleep(6)
        did("awake again")

    def slow():
        time.sleep(1.5)
        did("slow work done")
    page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin=16)
    for name, action in (("Show message", message), ("Ask and wait", lambda: message(True)), ("Rename…", rename),
                         ("Hang for 6 seconds", lambda: GLib.timeout_add(150, busy)), ("Work slowly", lambda: GLib.timeout_add(50, slow))):
        page.pack_start(button(name, action=action), False, False, 0)
    return page


def main():
    window, keys, bar = Gtk.Window(title="Practice"), Gtk.AccelGroup(), Gtk.MenuBar()
    window.add_accel_group(keys)
    window.set_default_size(860, 640)
    window.move(60, 40)
    window.connect("destroy", Gtk.main_quit)
    leave = entry("E_xit")
    leave.connect("activate", lambda _: window.destroy())
    for item in (entry("_File", entry("_New"), entry("_Open…"), entry("_Save", keys=keys), entry("Save _as…"), Gtk.SeparatorMenuItem(), leave),
                 entry("_View", entry("_Zoom", entry("Small"), entry("Large")), entry("Whole screen"))):
        bar.append(item)
    tools, save = Gtk.Toolbar(), Gtk.ToolButton(label="Save", icon_name="document-save")
    tools.get_accessible().set_name("Tools")
    save.connect("clicked", lambda _: did("pressed Save in Tools"))
    tools.insert(save, 0)
    book = Gtk.Notebook()
    for name, page in (("General", general()), ("Lists", lists()), ("Table", table()), ("Drawing", drawing()), ("Dialogs", dialogs(window))):
        book.append_page(page, Gtk.Label(label=name))
    book.connect("switch-page", lambda book, page, _: now("Tab", book.get_tab_label_text(page)))
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    for widget, large in ((bar, False), (tools, False), (book, True)):
        box.pack_start(widget, large, large, 0)
    window.add(box)
    window.show_all()
    GLib.idle_add(did, "ready")
    Gtk.main()


if __name__ == "__main__":
    main()
