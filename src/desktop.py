"""X11 desktop guidance and offline evidence lookup."""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import threading
import time

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkX11", "3.0")
from gi.repository import Gdk, GdkX11, GLib, Gtk

ROOT = Path(__file__).resolve().parent.parent


def fitted_area(width, height, image_width, image_height):
    scale = min(width / image_width, height / image_height)
    return ((width - image_width * scale) / 2, (height - image_height * scale) / 2,
            image_width * scale, image_height * scale)


def normalized_point(x, y, area):
    left, top, width, height = area
    return (min(1, max(0, (x - left) / width)), min(1, max(0, (y - top) / height)))


def rectangle(start, end):
    x, y = min(start[0], end[0]), min(start[1], end[1])
    return x, y, abs(start[0] - end[0]), abs(start[1] - end[1])


def window_geometry(window):
    if window is None or window.is_destroyed():
        return None
    _, x, y = window.get_origin()
    _, _, width, height = window.get_geometry()
    return (x, y, width, height) if width > 0 and height > 0 else None


def paint_mark(cr, selection, width, height, label="", shape="outline"):
    x, y, w, h = (selection[0] * width, selection[1] * height,
                  selection[2] * width, selection[3] * height)
    cr.set_source_rgba(0.12, 0.75, 0.91, 0.16)
    if shape == "circle":
        cr.save()
        cr.translate(x + w / 2, y + h / 2)
        cr.scale(w / 2, h / 2)
        cr.arc(0, 0, 1, 0, 6.283185307)
        cr.restore()
        cr.fill_preserve()
    elif shape == "arrow":
        cr.move_to(x, y)
        cr.line_to(x + w, y + h)
        cr.move_to(x + w, y + h)
        cr.line_to(x + w - min(w, 20), y + h)
        cr.move_to(x + w, y + h)
        cr.line_to(x + w, y + h - min(h, 20))
    else:
        cr.rectangle(x, y, w, h)
        cr.fill_preserve()
    cr.set_source_rgb(0.18, 0.83, 0.94)
    cr.set_line_width(3)
    cr.stroke()
    if label:
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(13)
        # Wrap and clip to the observed window, even with a long user label.
        limit = max(1, int((width - 20) / 8))
        label = label[:100]
        lines = [label[i:i + limit] for i in range(0, len(label), limit)]
        max_width = max(cr.text_extents(line).width for line in lines) + 18
        box_width = min(width, max_width)
        box_height = 12 + 18 * len(lines)
        left = max(0, min(x, width - box_width))
        top = max(0, min(y - box_height - 4, height - box_height))
        cr.set_source_rgba(0.04, 0.10, 0.15, 0.96)
        cr.rectangle(left, top, box_width, box_height)
        cr.fill()
        cr.set_source_rgb(0.86, 0.98, 1)
        for index, line in enumerate(lines):
            cr.move_to(left + 9, top + 17 + 18 * index)
            cr.show_text(line)


class Overlay(Gtk.Window):
    def __init__(self):
        super().__init__(type=Gtk.WindowType.POPUP)
        visual = self.get_screen().get_rgba_visual()
        if visual is None or not self.get_screen().is_composited():
            raise RuntimeError("A composited X11 desktop with an RGBA visual is required for transparent guidance.")
        self.set_visual(visual)
        self.set_app_paintable(True)
        self.set_accept_focus(False)
        self.set_focus_on_map(False)
        self.set_keep_above(True)
        self.set_decorated(False)
        self.selection = None
        self.label = ""
        self.shape = "outline"
        self.last_geometry = None
        self.connect("realize", self._passthrough)
        self.connect("map-event", self._passthrough)
        self.connect("draw", self._draw)

    def _passthrough(self, *_):
        self.get_window().set_pass_through(True)
        self.get_window().input_shape_combine_region(cairo.Region(), 0, 0)

    def _draw(self, widget, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        if self.selection:
            paint_mark(cr, self.selection, self.get_allocated_width(),
                       self.get_allocated_height(), self.label, self.shape)
        return True

    def show_mark(self, geometry, selection, label, shape="outline"):
        self.selection, self.label, self.shape = selection, label, shape
        if self.last_geometry != geometry:
            x, y, width, height = geometry
            self.move(x, y)
            self.resize(width, height)
            self.last_geometry = geometry
        if not self.get_visible():
            self.show_all()
        self.queue_draw()

    def clear(self):
        self.selection = None
        self.hide()


class Preview(Gtk.DrawingArea):
    def __init__(self, changed):
        super().__init__()
        self.set_size_request(360, 260)
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.image = None
        self.start = None
        self.selection = None
        self.changed = changed
        self.shape = "outline"
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK |
                        Gdk.EventMask.POINTER_MOTION_MASK)
        self.connect("draw", self._draw)
        self.connect("button-press-event", self._press)
        self.connect("motion-notify-event", self._motion)
        self.connect("button-release-event", self._release)

    def area(self):
        if self.image is None:
            return None
        return fitted_area(self.get_allocated_width(), self.get_allocated_height(),
                           self.image.get_width(), self.image.get_height())

    def set_image(self, image):
        self.image = image
        self.selection = None
        self.start = None
        self.queue_draw()

    def _draw(self, widget, cr):
        cr.set_source_rgb(0.09, 0.12, 0.16)
        cr.paint()
        area = self.area()
        if area is None:
            cr.set_source_rgb(0.7, 0.76, 0.83)
            cr.set_font_size(14)
            cr.move_to(20, 32)
            cr.show_text("Choose a window to observe.")
            return False
        x, y, width, height = area
        cr.save()
        cr.translate(x, y)
        cr.scale(width / self.image.get_width(), height / self.image.get_height())
        Gdk.cairo_set_source_pixbuf(cr, self.image, 0, 0)
        cr.paint()
        cr.restore()
        if self.selection:
            cr.save()
            cr.translate(x, y)
            paint_mark(cr, self.selection, width, height, shape=self.shape)
            cr.restore()
        return False

    def _press(self, widget, event):
        area = self.area()
        if event.button != 1 or area is None:
            return False
        x, y, width, height = area
        if not (x <= event.x <= x + width and y <= event.y <= y + height):
            return False
        self.start = normalized_point(event.x, event.y, area)
        self.selection = None
        self.changed(None)
        self.queue_draw()
        return True

    def _motion(self, widget, event):
        if self.start is None:
            return False
        self.selection = rectangle(self.start, normalized_point(event.x, event.y, self.area()))
        self.queue_draw()
        return True

    def _release(self, widget, event):
        if event.button != 1 or self.start is None:
            return False
        self._motion(widget, event)
        self.start = None
        if self.selection[2] < 0.005 or self.selection[3] < 0.005:
            self.selection = None
        self.changed(self.selection)
        self.queue_draw()
        return True


class Desktop(Gtk.Window):
    def __init__(self):
        super().__init__(title="LAL — Desktop research")
        self.set_default_size(1080, 700)
        self.set_border_width(14)
        self.overlay = Overlay()
        self.target = None
        self.target_id = None
        self.snapshot_geometry = None
        self.selection = None
        self.marked_at = None
        self.process = None
        self.capture_timer = None
        self.last_capture = 0.0
        self.job_revision = 0
        self.closed = False

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.add(root)
        header = Gtk.Label(label="Desktop research")
        header.set_xalign(0)
        header.set_name("title")
        root.pack_start(header, False, False, 0)
        self.status = Gtk.Label(label="Choose a window and search the offline library.")
        self.status.set_line_wrap(True)
        self.status.set_xalign(0)
        root.pack_start(self.status, False, False, 0)

        panes = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        root.pack_start(panes, True, True, 0)
        observation = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        research = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        observation.set_size_request(380, -1)
        research.set_size_request(390, -1)
        panes.pack1(observation, True, False)
        panes.pack2(research, True, False)

        buttons = Gtk.Box(spacing=6)
        observation.pack_start(buttons, False, False, 0)
        self.button(buttons, "Choose window (3s)", self.choose_window)
        self.button(buttons, "Refresh", self.refresh)
        self.button(buttons, "Stop observing", self.stop_observing)
        self.live = Gtk.CheckButton(label="Live preview")
        self.live.set_tooltip_text("Refresh the chosen window while it is active and no annotation is visible.")
        observation.pack_start(self.live, False, False, 0)
        self.target_label = Gtk.Label(label="No window selected")
        self.target_label.set_xalign(0)
        self.target_label.set_line_wrap(True)
        observation.pack_start(self.target_label, False, False, 0)
        self.preview = Preview(self.set_selection)
        observation.pack_start(self.preview, True, True, 0)
        hint = Gtk.Label(label="Drag a rectangle on the preview to mark the corresponding screen region.")
        hint.set_line_wrap(True)
        hint.set_xalign(0)
        observation.pack_start(hint, False, False, 0)
        marks = Gtk.Box(spacing=6)
        observation.pack_start(marks, False, False, 0)
        self.shape = Gtk.ComboBoxText()
        for value, title in (("outline", "Rectangle"), ("circle", "Circle"), ("arrow", "Arrow ↘")):
            self.shape.append(value, title)
        self.shape.set_active_id("outline")
        self.shape.connect("changed", self.change_shape)
        marks.pack_start(self.shape, False, False, 0)
        self.annotation = Gtk.Entry()
        self.annotation.set_placeholder_text("Optional annotation")
        self.annotation.connect("changed", lambda *_: self.update_overlay())
        marks.pack_start(self.annotation, True, True, 0)
        self.button(observation, "Clear highlight", self.clear_highlight)

        self.query = Gtk.Entry()
        self.query.set_placeholder_text("Search local documents or Wikipedia")
        self.query.connect("activate", self.search)
        research.pack_start(self.query, False, False, 0)
        options = Gtk.Box(spacing=6)
        research.pack_start(options, False, False, 0)
        self.button(options, "Use selected text", self.selected_text)
        self.manuals = Gtk.CheckButton(label="Essentials only")
        self.manuals.set_active(True)
        options.pack_start(self.manuals, False, False, 0)
        self.button(options, "Search", self.search)
        self.button(options, "Cancel", self.cancel)
        self.results = Gtk.ListBox()
        self.results.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.results.connect("row-selected", self.select_result)
        self.results.connect("row-activated", lambda *_: self.open_result())
        self.results.set_activate_on_single_click(False)
        scroll = Gtk.ScrolledWindow()
        scroll.add(self.results)
        research.pack_start(scroll, True, True, 0)
        row = Gtk.Box(spacing=6)
        research.pack_start(row, False, False, 0)
        self.button(row, "Open source passage", self.open_result)
        self.button(row, "Label highlight with source", self.label_source)
        self.details = Gtk.TextView()
        self.details.set_editable(False)
        self.details.set_cursor_visible(False)
        self.details.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        detail_scroll = Gtk.ScrolledWindow()
        detail_scroll.set_min_content_height(180)
        detail_scroll.add(self.details)
        research.pack_start(detail_scroll, True, True, 0)

        self.connect("key-press-event", self.keypress)
        self.connect("destroy", self.shutdown)
        self.observation_timer = GLib.timeout_add(200, self.poll_observation)
        self.show_all()

    @staticmethod
    def button(box, title, callback):
        button = Gtk.Button(label=title)
        button.connect("clicked", callback)
        box.pack_start(button, False, False, 0)

    def set_status(self, text):
        self.status.set_text(text)

    def active_window(self):
        window = self.get_screen().get_active_window()
        if window is None:
            return None
        return window

    def own_window(self, window):
        return window is not None and window.get_xid() == self.get_window().get_xid()

    def choose_window(self, *_):
        self.stop_observing()
        self.set_status("Switch to the window to observe. Capture in three seconds.")
        self.capture_timer = GLib.timeout_add(3000, self.capture_active)

    def capture_active(self):
        self.capture_timer = None
        window = self.active_window()
        if window is None or self.own_window(window):
            self.set_status("No other active window. Choose a window and switch to it.")
            return False
        self.target = window
        self.target_id = window.get_xid()
        self.capture()
        return False

    def capture(self, quiet=False):
        try:
            geometry = window_geometry(self.target)
            if geometry is None:
                raise RuntimeError("The chosen window is unavailable")
            _, _, width, height = geometry
            if width * height > 24_000_000:
                raise RuntimeError("The chosen window is too large to capture")
            image = Gdk.pixbuf_get_from_window(self.target, 0, 0, width, height)
            if image is None:
                raise RuntimeError("Could not capture the chosen window")
            self.snapshot_geometry = geometry
            self.last_capture = time.monotonic()
            self.preview.set_image(image)
            self.target_label.set_text(f"Observed window {self.target_id:#x} · {width} × {height}")
            if not quiet:
                self.set_status("Snapshot captured. Drag on the preview to highlight a region.")
        except (RuntimeError, GLib.Error) as error:
            self.stop_observing()
            self.set_status(str(error))

    def refresh(self, *_):
        if self.target is None:
            self.set_status("Choose a window first.")
            return
        self.clear_highlight()
        if self.capture_timer is not None:
            GLib.source_remove(self.capture_timer)
        self.set_status("Switch back to the observed window. Refresh in three seconds.")
        self.capture_timer = GLib.timeout_add(3000, self.refresh_active)

    def refresh_active(self):
        self.capture_timer = None
        active = self.active_window()
        if active is not None and active.get_xid() == self.target_id:
            self.capture()
        else:
            self.set_status("Refresh skipped because the observed window was not active.")
        return False

    def change_shape(self, *_):
        self.preview.shape = self.shape.get_active_id()
        self.preview.queue_draw()
        self.update_overlay()

    def set_selection(self, selection):
        self.selection = selection
        self.marked_at = time.monotonic() if selection else None
        self.update_overlay()

    def clear_highlight(self, *_):
        self.selection = None
        self.marked_at = None
        self.preview.selection = None
        self.preview.start = None
        self.preview.queue_draw()
        self.overlay.clear()

    def update_overlay(self):
        if not self.selection or not self.target or not self.snapshot_geometry:
            self.overlay.clear()
            return
        if time.monotonic() - self.marked_at > 15:
            self.clear_highlight()
            self.set_status("Highlight expired. Mark the preview again to display it.")
            return
        geometry = window_geometry(self.target)
        if geometry != self.snapshot_geometry:
            self.clear_highlight()
            self.set_status("Window geometry changed. Refresh the preview before marking again.")
            return
        active = self.active_window()
        if active is None or (active.get_xid() != self.target_id and not self.own_window(active)):
            self.clear_highlight()
            return
        self.overlay.show_mark(geometry, self.selection, self.annotation.get_text().strip(),
                               self.shape.get_active_id())

    def poll_observation(self):
        if self.closed:
            return False
        if self.target:
            try:
                geometry = window_geometry(self.target)
                if geometry is None:
                    self.stop_observing()
                    self.set_status("Observed window closed.")
                else:
                    self.update_overlay()
                    active = self.active_window()
                    if (self.live.get_active() and not self.selection
                            and self.preview.start is None
                            and time.monotonic() - self.last_capture >= 1
                            and active is not None and active.get_xid() == self.target_id):
                        self.capture(quiet=True)
            except GLib.Error:
                self.stop_observing()
                self.set_status("Observed window unavailable.")
        return True

    def stop_observing(self, *_):
        if self.capture_timer is not None:
            GLib.source_remove(self.capture_timer)
            self.capture_timer = None
        self.clear_highlight()
        self.target = self.target_id = self.snapshot_geometry = None
        self.preview.set_image(None)
        self.target_label.set_text("No window selected")

    def selected_text(self, *_):
        def received(_clipboard, text):
            if text and not self.closed:
                self.query.set_text(" ".join(text.split())[:500])
            elif not self.closed:
                self.set_status("No selected text available.")
        Gtk.Clipboard.get(Gdk.SELECTION_PRIMARY).request_text(received)

    def search(self, *_):
        query = self.query.get_text().strip()
        if not query:
            self.set_status("Enter a research query.")
            return
        if query.startswith("--"):
            self.set_status("Enter search words without command options.")
            return
        self.cancel()
        for row in self.results.get_children():
            row.destroy()
        self.details.get_buffer().set_text("")
        args = ["research", "--sources"]
        if self.manuals.get_active():
            args.append("--manuals")
        self.run_job(args + [query], self.display_hits, "Searching local sources…")

    def run_job(self, args, finished, status):
        self.cancel()
        try:
            process = subprocess.Popen([str(ROOT / "lal2"), *args], stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE, text=True, start_new_session=True)
        except OSError as error:
            self.set_status(str(error))
            return
        self.process = process
        revision = self.job_revision
        self.set_status(status)

        def work():
            try:
                output, error = process.communicate(timeout=180)
            except subprocess.TimeoutExpired:
                self.stop_process(process)
                output, error = process.communicate()
                error = "Local lookup timed out"
            GLib.idle_add(self.finish_job, revision, process.returncode, output, error, finished)

        threading.Thread(target=work, daemon=True).start()

    @staticmethod
    def stop_process(process):
        if process.poll() is not None:
            return
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

    def cancel(self, *_):
        self.job_revision += 1
        if self.process is not None:
            self.stop_process(self.process)
            self.process = None
            self.set_status("Lookup canceled.")

    def finish_job(self, revision, code, output, error, finished):
        if not self.closed and revision == self.job_revision:
            self.process = None
            if code == 0:
                try:
                    finished(output)
                except (ValueError, KeyError) as exc:
                    self.set_status(f"Invalid local result: {exc}")
            else:
                self.set_status(error.strip() or f"Lookup exited with status {code}")
        return False

    def display_hits(self, output):
        result = json.loads(output)
        hits = result["manuals"] + result["wikipedia"]
        for hit in hits:
            row = Gtk.ListBoxRow()
            row.hit = hit
            label = Gtk.Label(label=f"{hit['title']}\n{hit['edition']}"
                              + (f" · page {hit['page']}" if hit.get("page") else ""))
            label.set_xalign(0)
            label.set_line_wrap(True)
            label.set_margin_top(6)
            label.set_margin_bottom(6)
            row.add(label)
            self.results.add(row)
        self.results.show_all()
        warnings = result.get("warnings", [])
        self.set_status(f"{len(hits)} local source(s) in {result['elapsedMs'] / 1000:.1f}s."
                        + (" " + " · ".join(warnings) if warnings else ""))

    def select_result(self, _list, row):
        if row is None:
            return
        hit = row.hit
        self.details.get_buffer().set_text(f"{hit['title']}\n{hit['edition']}\n\n"
                                           f"{hit['passage']}\n\n{hit['locator']}")

    def open_result(self, *_):
        row = self.results.get_selected_row()
        if row is None:
            self.set_status("Select a source first.")
            return
        def display(output):
            self.details.get_buffer().set_text(output)
            self.set_status("Verified original source opened offline.")
        self.run_job(["open", row.hit["locator"]], display, "Opening original source…")

    def label_source(self, *_):
        row = self.results.get_selected_row()
        if row is None or self.selection is None:
            self.set_status("Select a source and mark a screen region first.")
            return
        self.annotation.set_text(row.hit["title"])

    def keypress(self, _widget, event):
        if event.keyval == Gdk.KEY_Escape:
            self.cancel()
            self.stop_observing()
            self.set_status("Observation and guidance stopped.")
            return True
        return False

    def shutdown(self, *_):
        self.closed = True
        self.cancel()
        self.stop_observing()
        GLib.source_remove(self.observation_timer)
        self.overlay.destroy()
        Gtk.main_quit()


def main():
    argparse.ArgumentParser(description="LAL offline desktop research and screen guidance").parse_args()
    ok, _ = Gtk.init_check()
    if not ok or not isinstance(Gdk.Display.get_default(), GdkX11.X11Display):
        raise RuntimeError("Desktop guidance requires an available X11 display.")
    Desktop()
    Gtk.main()


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as error:
        raise SystemExit(str(error))
