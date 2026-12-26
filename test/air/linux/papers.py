"""A sheet to draw on with the left button, made with GTK 4 or Qt:  /usr/bin/python3 papers.py gtk4|qt"""
import sys


def gtk4():
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_foreign("cairo")
    from gi.repository import Gtk
    lines = []

    def shown(_, pen, *size):
        pen.set_source_rgb(1, 1, 1)
        pen.paint()
        pen.set_source_rgb(0.1, 0.1, 0.5)
        pen.set_line_width(3)
        for line in lines:
            for point in line:
                pen.line_to(*point)
            pen.stroke()

    def start(app):
        window = Gtk.ApplicationWindow(application=app, title="Paper in GTK 4", default_width=700, default_height=500)
        page, area, drag = Gtk.Box(orientation=Gtk.Orientation.VERTICAL), Gtk.DrawingArea(vexpand=True), Gtk.GestureDrag()

        def moved(_, across, down):
            left, top = lines[-1][0]
            lines[-1].append((left + across, top + down))
            area.queue_draw()
        drag.connect("drag-begin", lambda _, left, top: lines.append([(left, top)]))
        drag.connect("drag-update", moved)
        area.add_controller(drag)
        area.set_draw_func(shown)
        page.append(Gtk.Button(label="Brush"))
        page.append(area)
        window.set_child(page)
        window.present()
    app = Gtk.Application(application_id="air.lal.Paper")
    app.connect("activate", start)
    app.run()


def qt():
    from PyQt5.QtGui import QColor, QPainter, QPen, QPolygon
    from PyQt5.QtWidgets import QApplication, QMainWindow, QWidget
    lines = []

    class Paper(QWidget):
        def paintEvent(self, _):
            pen = QPainter(self)
            pen.fillRect(self.rect(), QColor("white"))
            pen.setPen(QPen(QColor("navy"), 3))
            for line in lines:
                pen.drawPolyline(QPolygon(line))

        def mousePressEvent(self, event):
            lines.append([event.pos()])

        def mouseMoveEvent(self, event):
            lines[-1].append(event.pos())
            self.update()
    app, window = QApplication(sys.argv), QMainWindow()
    window.setWindowTitle("Paper in Qt")
    window.resize(700, 500)
    window.addToolBar("Tools").addAction("Brush")
    window.setCentralWidget(Paper())
    window.show()
    app.exec_()


if __name__ == "__main__":
    {"gtk4": gtk4, "qt": qt}[sys.argv[1]]()
