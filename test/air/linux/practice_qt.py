"""The most usual controls of Qt in a window to practise on. It keeps the same kind of record as practice.py: python3 practice_qt.py state.json"""
import json
import os
import sys

from PyQt5 import QtWidgets as Q

log, values = [], {}


def write():
    with open(sys.argv[1] + ".new", "w", encoding="utf-8") as file:
        json.dump({"log": log, "values": values}, file, ensure_ascii=False)
    os.replace(sys.argv[1] + ".new", sys.argv[1])


def did(what):
    log.append(what)
    write()


def now(name, value):
    values[name] = value
    write()


app = Q.QApplication(sys.argv)
window, middle = Q.QMainWindow(), Q.QWidget()
form = Q.QFormLayout(middle)
name, notes, size, amount, volume, news = Q.QLineEdit(), Q.QPlainTextEdit(), Q.QComboBox(), Q.QSpinBox(), Q.QSlider(1), Q.QCheckBox("Newsletter")
size.addItems(["Small", "Medium", "Large"])
name.textChanged.connect(lambda text: now("Name", text))
notes.textChanged.connect(lambda: now("Notes", notes.toPlainText()))
size.currentTextChanged.connect(lambda text: now("Size", text))
amount.valueChanged.connect(lambda number: now("Amount", number))
volume.valueChanged.connect(lambda number: now("Volume", number))
news.toggled.connect(lambda on: now("Newsletter", on))
for label, widget in (("Name", name), ("Notes", notes), ("Size", size), ("Amount", amount), ("Volume", volume), ("", news)):
    form.addRow(label, widget)

cities = Q.QListWidget()
cities.addItems([f"City {i + 1}" for i in range(200)])
cities.currentTextChanged.connect(lambda text: now("Cities", text))
table = Q.QTableWidget(3, 2)
table.setHorizontalHeaderLabels(["Fruit", "Price"])
for row, words in enumerate((("Apple", "1.20"), ("Pear", "2.40"), ("Plum", "0.90"))):
    for column, word in enumerate(words):
        table.setItem(row, column, Q.QTableWidgetItem(word))
table.cellChanged.connect(lambda row, column: did(f"cell {row} {column} {table.item(row, column).text()}"))
tree = Q.QTreeWidget()
tree.setHeaderLabels(["Folder"])
for word in ("Home", "Work"):
    Q.QTreeWidgetItem(Q.QTreeWidgetItem(tree, [word]), [f"{word} letters"])
tree.currentItemChanged.connect(lambda item, _: now("Folders", item.text(0)))
row = Q.QHBoxLayout()
for widget in (cities, table, tree):
    row.addWidget(widget)
form.addRow(row)
send, delete = Q.QPushButton("Send"), Q.QPushButton("Delete")
send.clicked.connect(lambda: did("pressed Send"))
delete.setEnabled(False)
form.addRow(send, delete)

menu = window.menuBar().addMenu("&File")
for word in ("&New", "&Save"):
    menu.addAction(word).triggered.connect(lambda _, word=word: did("menu " + word.replace("&", "")))
window.setCentralWidget(middle)
window.setWindowTitle("Practice Qt")
window.setGeometry(80, 60, 760, 620)
window.show()
did("ready")
app.exec()
