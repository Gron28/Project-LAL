"""Integration smoke test, run only on a disposable composited X11 display.

Requires Xvfb, xcompmgr, xdotool, GTK 3 and Cairo. The caller starts
the X server and compositor; this test creates and interacts with its own fixture.
"""
import os
from pathlib import Path
import subprocess
import sys
import time

if not os.environ.get("LAL2_TEST_DISPLAY") or os.environ["LAL2_TEST_DISPLAY"] != os.environ.get("DISPLAY"):
    raise SystemExit("Set LAL2_TEST_DISPLAY to the disposable X11 test display.")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from desktop import Desktop, Gdk, Gtk, window_geometry


def pump(seconds=0.25):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        time.sleep(0.01)


def wait_for_lookup(app):
    deadline = time.monotonic() + 15
    while app.process and time.monotonic() < deadline:
        pump(0.1)
    assert app.process is None, app.status.get_text()


assert Gdk.Screen.get_default().is_composited()
fixture = Gtk.Window(title="LAL test fixture")
fixture.set_default_size(360, 220)
fixture.move(30, 50)
clicked = []
button = Gtk.Button(label="Fixture control")
button.connect("clicked", lambda *_: clicked.append(True))
fixture.add(button)
fixture.show_all()
app = Desktop()
app.move(440, 20)
app.resize(800, 650)
pump()
try:
    window = fixture.get_window()
    # Xvfb has no window manager; supply the active fixture explicitly.
    app.active_window = lambda: window
    app.capture_active()
    assert app.preview.image is not None
    assert app.snapshot_geometry == window_geometry(window)
    subprocess.run(["xdotool", "windowfocus", str(window.get_xid())], check=True)

    for shape in ("outline", "circle", "arrow"):
        app.shape.set_active_id(shape)
        app.set_selection((0.2, 0.2, 0.6, 0.6))
        pump()
        assert app.overlay.get_visible()
        assert app.overlay.get_position() == app.snapshot_geometry[:2]
        x, y, width, height = app.snapshot_geometry
        subprocess.run(["xdotool", "mousemove", str(x + width // 2), str(y + height // 2),
                        "click", "1"], check=True)
        pump()
        assert clicked, "Overlay intercepted a user click"
        clicked.clear()

    app.query.set_text("recover damaged files")
    app.search()
    wait_for_lookup(app)
    row = next(row for row in app.results.get_children()
               if row.hit["title"] == "bzip2 and libbzip2")
    app.results.select_row(row)
    app.label_source()
    assert app.annotation.get_text() == row.hit["title"]
    app.open_result()
    wait_for_lookup(app)
    buffer = app.details.get_buffer()
    assert "bzip2recover" in buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), False)

    fixture.move(40, 60)
    pump(0.4)
    assert not app.overlay.get_visible()
    app.live.set_active(True)
    previous = app.last_capture
    pump(1.3)
    assert app.last_capture > previous
    app.stop_observing()
    assert app.preview.image is None
    assert app.target is None
    print("Desktop smoke passed: capture, three annotation shapes, click-through, original source, stale highlight, live refresh.")
finally:
    app.disconnect_by_func(app.shutdown)
    app.cancel()
    app.overlay.destroy()
    app.destroy()
    fixture.destroy()
