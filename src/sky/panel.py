"""The Sky window: give a task, watch the work, answer questions, stop it, open the results."""
from pathlib import Path
import shutil
import signal
import subprocess
import threading

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk

from . import reflex, voice
from .session import Session

WORDS = {"completed": "Done and checked", "unconfirmed": "Finished, but the check was not satisfied",
         "partial": "Not finished", "stopped": "Stopped", "failed": "Failed"}


class Panel(Gtk.Window):
    def __init__(self, options):
        super().__init__(title="LAL Sky")
        self.set_default_size(1060, 720)
        self.set_border_width(12)
        self.options, self.session, self.working, self.pending = options, None, False, None
        self.settings_used, self.picture, self.marker = None, None, None
        self.starting, self.fresh, self.halted, self.serial = None, None, False, 0

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.add(root)
        entry = Gtk.Box(spacing=6)
        root.pack_start(entry, False, False, 0)
        self.task = Gtk.Entry(placeholder_text="What should Sky do? For example: research a topic, or make something in Blender")
        self.task.connect("activate", self.start)
        entry.pack_start(self.task, True, True, 0)
        self.go = self._button(entry, "Start", self.start)
        self.halt = self._button(entry, "Stop", self.stop)

        choices = Gtk.Box(spacing=14)
        root.pack_start(choices, False, False, 0)
        self.place = Gtk.ComboBoxText()
        self.place.append("private", "Work on a separate desktop")
        self.place.append("here", "Work on my desktop")
        self.place.set_active_id("here" if options.here else "private")
        choices.pack_start(self.place, False, False, 0)
        self.online = Gtk.CheckButton(label="Allow internet", active=options.online)
        choices.pack_start(self.online, False, False, 0)
        self._button(choices, "Add file…", self.add_file)
        self._button(choices, "Open workspace", lambda *_: self.open(self.workspace))
        self.voice, self.speech = None, None
        if voice.available():
            self.talk = Gtk.ToggleButton(label="Hold to talk (F9)")
            self.talk.connect("button-press-event", lambda *_: self.listen(True) or True)
            self.talk.connect("button-release-event", lambda *_: self.listen(False) or True)
            choices.pack_start(self.talk, False, False, 0)
            self.speech = Gtk.ComboBoxText()
            for code, name in voice.LANGUAGES.items():
                self.speech.append(code, name)
            self.speech.set_active_id(voice.usual_language())
            choices.pack_start(self.speech, False, False, 0)
            self.voice = voice.Voice(lambda text, problem: GLib.idle_add(self.heard, text, problem),
                                     terms=["Blender", "LibreOffice", "Writer", "Calc", "Firefox", "gedit"])
        self.workspace = Path(options.workspace).expanduser()
        self.status = Gtk.Label(xalign=0, wrap=True, label="Ready.")
        root.pack_start(self.status, False, False, 0)

        self.prompt = Gtk.Box(spacing=8)
        self.prompt.set_no_show_all(True)
        self.prompt_text = Gtk.Label(xalign=0, wrap=True, selectable=True)
        self.prompt.pack_start(self.prompt_text, True, True, 0)
        self.prompt_reply = Gtk.Entry()
        self.prompt_reply.connect("activate", lambda *_: self.reply(True))
        self.prompt.pack_start(self.prompt_reply, True, True, 0)
        self.prompt_yes = self._button(self.prompt, "Allow once", lambda *_: self.reply(True))
        self.prompt_no = self._button(self.prompt, "Don't allow", lambda *_: self.reply(False))
        root.pack_start(self.prompt, False, False, 0)

        panes = Gtk.Paned()
        root.pack_start(panes, True, True, 0)
        self.view = Gtk.DrawingArea()
        self.view.set_size_request(480, 320)
        self.view.connect("draw", self._draw)
        panes.pack1(self.view, True, False)
        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        panes.pack2(right, True, False)
        self.log = Gtk.TextView(editable=False, cursor_visible=False, wrap_mode=Gtk.WrapMode.WORD_CHAR,
                                left_margin=8, right_margin=8, top_margin=8)
        self.log.get_buffer().create_tag("strong", weight=700)
        self.log.get_buffer().create_tag("quiet", foreground="#777777")
        scroll = Gtk.ScrolledWindow()
        scroll.set_size_request(400, -1)
        scroll.add(self.log)
        right.pack_start(scroll, True, True, 0)
        self.results = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=3)
        right.pack_start(self.results, False, False, 0)
        self.connect("destroy", self.shutdown)
        self.connect("key-press-event", self._key)
        self.connect("key-release-event", self._key_up)
        self.connect("focus-out-event", lambda *_: self.listen(False) or False)
        self.show_all()
        self._update()

    @staticmethod
    def _button(box, title, action):
        button = Gtk.Button(label=title)
        button.connect("clicked", action)
        box.pack_start(button, False, False, 0)
        return button

    def _update(self):
        self.go.set_sensitive(not self.working)
        self.halt.set_sensitive(self.working)
        self.place.set_sensitive(not self.working)
        self.online.set_sensitive(not self.working)

    def write(self, text, tag=None):
        buffer = self.log.get_buffer()
        end = buffer.get_end_iter()
        buffer.insert_with_tags_by_name(end, text + "\n", *([tag] if tag else []))
        self.log.scroll_to_mark(buffer.create_mark(None, buffer.get_end_iter(), False), 0, False, 0, 0)

    # Task control ------------------------------------------------------------

    def start(self, *_):
        text = self.task.get_text().strip()
        if not text or self.working:
            return
        self.working, self.halted = True, False
        self._update()
        for child in self.results.get_children():
            child.destroy()
        self.write("\n" + text, "strong")
        wanted = (self.place.get_active_id(), self.online.get_active())
        if self.session and self.settings_used == wanted:
            self.session.send("task", text=text)
            return
        self.status.set_text("Starting…")
        old, self.session, self.settings_used = self.session, None, wanted
        self.serial += 1
        serial = self.serial
        # The last words of a replaced session must not end the task of the new one.
        arrive = lambda event: serial == self.serial and self.event(event)

        def begin():
            # Starting a desktop takes a moment, so the window stays responsive.
            try:
                if old:
                    old.close()
                self.fresh = Session(lambda event: GLib.idle_add(arrive, event), workspace=self.workspace,
                                  private=wanted[0] == "private", online=wanted[1], watch=self.options.watch,
                                  steps=self.options.steps, minutes=self.options.minutes)
                GLib.idle_add(self._attach, text)
            except (RuntimeError, OSError, subprocess.SubprocessError) as error:
                GLib.idle_add(arrive, {"type": "fatal", "text": str(error)})

        self.starting = threading.Thread(target=begin, daemon=True)
        self.starting.start()

    def _attach(self, text):
        self.session, self.fresh = self.fresh, None
        if self.halted:
            # Stop was pressed while the desktop was starting, so the task was never handed over.
            self.working = False
            self.status.set_text("Stopped before starting.")
            self.write("Stopped before starting.", "strong")
            self._update()
        else:
            self.session.send("task", text=text)

    # Voice -------------------------------------------------------------------

    def listen(self, on):
        """The microphone is open only between press and release."""
        if self.voice is None or on == bool(self.voice.recording):
            return
        if on:
            try:
                self.voice.start()
                self.voice.warm(self.speech.get_active_id())
            except OSError as error:
                self.status.set_text(f"The microphone could not be opened: {error}")
                return
            self.status.set_text("Listening… let go when you have finished.")
        else:
            self.voice.stop(self.speech.get_active_id())
            self.status.set_text("Understanding…")
        self.talk.set_active(on)

    def heard(self, text, problem):
        """Speech can stop Sky at once. Everything else is only written down, for the owner to read and confirm."""
        if not text:
            self.status.set_text({"quiet": "I heard nothing. Is the microphone on?", "short": "Hold the button while you speak."}.get(
                problem, f"Voice did not work: {problem}" if problem else "I did not understand any words."))
        elif (reflex.match(text) or {}).get("do") == "stop":
            self.status.set_text("Heard: stop.")
            self.stop()
        elif self.pending == "question":
            self.prompt_reply.set_text(text)
            self.status.set_text("Check the answer, then press Answer.")
        elif self.pending:
            # A misheard word must never grant anything.
            self.status.set_text("Permission is given with the buttons only, never by voice.")
        else:
            self.task.set_text(text)
            self.task.grab_focus()
            self.task.set_position(-1)
            self.status.set_text("Heard this. Correct it if needed, then press Enter." if not self.working
                                 else "Heard this. Sky is still working; press Enter when it has finished.")
        return False

    def stop(self, *_):
        if not self.working:
            return
        self.halted = True
        self.status.set_text("Stopping…")
        if self.session:
            self.session.send("stop")

    def reply(self, accepted):
        if self.pending == "question":
            self.session.send("reply", value=self.prompt_reply.get_text() if accepted else "No answer.")
        elif self.pending:
            self.session.send("reply", value=accepted)
        self.pending = None
        self.prompt.hide()

    def _ask(self, kind, text):
        self.pending = kind
        question = kind == "question"
        self.prompt_text.set_text(text)
        self.prompt_reply.set_text("")
        self.prompt_reply.set_visible(question)
        self.prompt_yes.set_label("Answer" if question else "Allow once")
        self.prompt_no.set_label("Skip" if question else "Don't allow")
        for item in (self.prompt_text, self.prompt_yes, self.prompt_no, self.prompt):
            item.show()
        self.status.set_text("Sky needs an answer." if question else "Sky needs your permission.")
        self.set_urgency_hint(True)

    # Events --------------------------------------------------------------------

    def event(self, event):
        kind = event["type"]
        if kind == "ready":
            self.write(f"{event['model']['model']} · {'online' if event['online'] else 'offline'}", "quiet")
        elif kind == "started":
            self.status.set_text("Planning…")
        elif kind == "plan":
            self.write("\n".join(f"{i}. {step}" for i, step in enumerate(event["steps"], 1)), "quiet")
        elif kind == "action":
            self.status.set_text(f"Step {event['step']}: {event['action'].replace('_', ' ')}")
            self.write(event["thought"])
        elif kind == "result":
            self.write(event["text"][:500], "quiet")
        elif kind == "status":
            self.status.set_text(event["text"])
        elif kind == "screen":
            self._show(event["path"])
        elif kind == "pointer":
            self.marker = (event["x"], event["y"])
            self.view.queue_draw()
        elif kind in ("approval", "question"):
            self._ask(kind, event["text"])
        elif kind == "review":
            self.write("Check: not complete yet. " + event["text"], "quiet")
        elif kind == "finished":
            self.working = False
            self.pending = None
            self.prompt.hide()
            self.status.set_text(f"{WORDS[event['outcome']]} · {event['seconds']:.0f} s · {event['steps']} step{'' if event['steps'] == 1 else 's'}")
            self.write(event["answer"], "strong")
            for name in event["files"][:12]:
                button = Gtk.Button(label=name)
                button.connect("clicked", lambda _b, path=Path(event["workspace"]) / name: self.open(path))
                self.results.add(button)
            self.results.show_all()
            pictures = [n for n in event["files"] if n.lower().endswith((".png", ".jpg", ".jpeg"))]
            if pictures:
                self._show(str(Path(event["workspace"]) / pictures[0]))
            self.task.set_text("")
        elif kind in ("fatal", "closed"):
            self.working, self.settings_used = False, None
            if event["text"]:
                self.status.set_text(event["text"].strip().splitlines()[-1][:300])
                self.write(event["text"])
        self._update()
        return False

    def _show(self, path):
        try:
            self.picture, self.marker = GdkPixbuf.Pixbuf.new_from_file(path), None
            self.view.queue_draw()
        except GLib.Error:
            pass

    def _draw(self, widget, cr):
        width, height = widget.get_allocated_width(), widget.get_allocated_height()
        cr.set_source_rgb(0.11, 0.12, 0.14)
        cr.paint()
        if self.picture is None:
            return False
        scale = min(width / self.picture.get_width(), height / self.picture.get_height())
        cr.translate((width - self.picture.get_width() * scale) / 2, (height - self.picture.get_height() * scale) / 2)
        cr.scale(scale, scale)
        Gdk.cairo_set_source_pixbuf(cr, self.picture, 0, 0)
        cr.paint()
        if self.marker:
            cr.arc(*self.marker, 14, 0, 6.2832)
            cr.set_source_rgb(0.95, 0.35, 0.2)
            cr.set_line_width(4)
            cr.stroke()
        return False

    # Files -----------------------------------------------------------------------

    def open(self, path):
        self.workspace.mkdir(parents=True, exist_ok=True)
        subprocess.Popen(["xdg-open", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)

    def add_file(self, *_):
        dialog = Gtk.FileChooserNative(title="Copy a file into the workspace", transient_for=self,
                                       action=Gtk.FileChooserAction.OPEN)
        if dialog.run() == Gtk.ResponseType.ACCEPT:
            source = Path(dialog.get_filename())
            target = self.workspace / source.name
            self.workspace.mkdir(parents=True, exist_ok=True)
            if target.exists():
                self.status.set_text(f"{source.name} is already in the workspace; it was not replaced.")
            else:
                shutil.copy2(source, target)
                self.status.set_text(f"Added {source.name}.")
        dialog.destroy()

    def _key_up(self, _widget, event):
        if event.keyval == Gdk.KEY_F9:
            self.listen(False)
            return True
        return False

    def _key(self, _widget, event):
        if event.keyval == Gdk.KEY_F9:
            self.listen(True)
            return True
        if event.keyval == Gdk.KEY_Escape and self.working:
            self.stop()
            return True
        return False

    def shutdown(self, *_):
        self.serial += 1
        if self.voice:
            self.voice.close()
        if self.starting:
            self.starting.join(20)
        for session in (self.session, self.fresh):
            if session:
                session.close()
        Gtk.main_quit()


def main(options):
    ok, _ = Gtk.init_check()
    if not ok:
        raise RuntimeError("The Sky window needs a desktop. In a terminal, give the task directly: ./lal2 sky \"TASK\"")
    panel = Panel(options)
    # Ctrl+C and a closed terminal end the window in order, so no hidden desktop stays behind.
    for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        GLib.unix_signal_add(GLib.PRIORITY_HIGH, number, lambda: panel.destroy() or False)
    Gtk.main()
    return 0
