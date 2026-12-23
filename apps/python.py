"""Building blocks for generated scripts, using only the standard library and LibreOffice."""
import base64
import csv
import html
import io
import json
import math
import mimetypes
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
from urllib.parse import unquote


def _value(text):
    try:
        return int(text)
    except (TypeError, ValueError):
        try:
            return float(text)
        except (TypeError, ValueError):
            return text


def _convert(source, target):
    kind = Path(target).suffix.lstrip(".").lower()
    with tempfile.TemporaryDirectory() as folder:
        done = subprocess.run(["soffice", "--headless", "--norestore", f"-env:UserInstallation=file://{folder}/profile",
                               "--convert-to", kind, "--outdir", folder, str(source)], capture_output=True, text=True, timeout=120)
        made = Path(folder) / (Path(source).stem + "." + kind)
        if not made.exists():
            raise RuntimeError(f"LibreOffice could not create {target}: {done.stderr.strip()[-300:] or done.stdout.strip()[-300:]}")
        shutil.move(str(made), target)


class Row(dict):
    def __missing__(self, name):
        raise KeyError(f"{name}. The columns are: {', '.join(map(str, self))}")


def read_table(path):
    """Rows of a CSV, TSV or spreadsheet file as dictionaries; numbers are already numbers."""
    path = Path(path)
    if path.suffix.lower() not in (".csv", ".tsv", ".txt"):
        with tempfile.TemporaryDirectory() as folder:
            _convert(path.resolve(), Path(folder) / "table.csv")
            return read_table(Path(folder) / "table.csv")
    text = path.read_text(encoding="utf-8-sig")
    first = text.split("\n", 1)[0]
    mark = max(",;\t|", key=first.count)
    return [Row({key.strip(): _value(value.strip() if isinstance(value, str) else value) for key, value in row.items() if key})
            for row in csv.DictReader(io.StringIO(text, newline=""), delimiter=mark)]


def _grid(path):
    with tempfile.TemporaryDirectory() as folder:
        _convert(Path(path).resolve(), Path(folder) / "table.csv")
        with open(Path(folder) / "table.csv", encoding="utf-8-sig", newline="") as file:
            return list(csv.reader(file))


def _change_cells(path, cells):
    """Sets single cells of a spreadsheet through LibreOffice, so formulas, formatting and other sheets stay."""
    import uno
    from com.sun.star.beans import PropertyValue
    from com.sun.star.connection import NoConnectException
    with tempfile.TemporaryDirectory() as folder:
        pipe = "sky" + Path(folder).name.replace("_", "")
        office = subprocess.Popen(["soffice", "--headless", "--norestore", f"-env:UserInstallation=file://{folder}/profile",
                                   f"--accept=pipe,name={pipe};urp;"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            local = uno.getComponentContext()
            resolver = local.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", local)
            for attempt in range(300):
                try:
                    context = resolver.resolve(f"uno:pipe,name={pipe};urp;StarOffice.ComponentContext")
                    break
                except NoConnectException:
                    if office.poll() is not None or attempt == 299:
                        raise RuntimeError("LibreOffice did not start")
                    time.sleep(0.1)
            desktop = context.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", context)
            hidden = PropertyValue()
            hidden.Name, hidden.Value = "Hidden", True
            book = desktop.loadComponentFromURL(Path(path).resolve().as_uri(), "_blank", 0, (hidden,))
            sheet = book.Sheets.getByIndex(0)
            for (row, column), value in cells.items():
                cell = sheet.getCellByPosition(column, row)
                if value is None or value == "":
                    cell.setString("")
                elif isinstance(value, (int, float)):
                    cell.setValue(value)
                elif str(value).startswith("="):
                    cell.setFormula(value)
                    if cell.getError() and "," in value:
                        cell.setFormula(value.replace(",", ";"))
                else:
                    cell.setString(str(value))
            book.calculateAll()
            book.store()
            book.close(True)
            try:
                desktop.terminate()
            except Exception:
                pass  # it may close the connection before it answers
            office.wait(20)
        finally:
            if office.poll() is None:
                office.kill()
                office.wait()


def write_table(path, rows):
    """Save dictionaries as .csv, or as a spreadsheet (.xlsx, .ods). In an existing spreadsheet only the cells that differ change."""
    rows = list(rows)
    names = list(dict.fromkeys(name for row in rows for name in row))
    spread = Path(path).suffix.lower() != ".csv"
    old = _grid(path) if spread and Path(path).exists() else []
    head = [name.strip() for name in old[0]] if old else []
    if any(head):
        places = {name: head.index(name) if name in head else None for name in names}
        width = len(head)
        for name in names:
            if places[name] is None:
                places[name], width = width, width + 1
        wanted = {(0, column): name for name, column in places.items()}
        for number in range(1, max(len(rows), len(old) - 1) + 1):
            row = rows[number - 1] if number <= len(rows) else {}
            # A column that no row mentions was left out on purpose only if the script removed it, so it is emptied too.
            wanted.update({(number, column): row.get(name, "") for name, column in places.items()})
            wanted.update({(number, column): "" for column, name in enumerate(head) if name and name not in places})
        wanted.update({(0, column): "" for column, name in enumerate(head) if name and name not in places})
        shown = lambda row, column: _value(old[row][column].strip()) if row < len(old) and column < len(old[row]) else ""
        changed = {place: value for place, value in wanted.items() if ("" if value is None else value) != shown(*place)}
        if changed:
            _change_cells(path, changed)
        return
    target = Path(tempfile.mkdtemp()) / (Path(path).stem + ".csv") if spread else Path(path)
    with open(target, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, names)
        writer.writeheader()
        writer.writerows(rows)
    if spread:
        _convert(target, path)


def chart(path, labels, values, title="", kind="bar", unit=""):
    """Save a labelled bar or line chart as .svg, .png or .pdf."""
    labels, values = [str(label) for label in labels], [float(value) for value in values]
    if not values or len(labels) != len(values):
        raise ValueError("chart needs the same number of labels and values, at least one")
    width, height, left, base, top = 860, 480, 90, 400, 70
    high, low = max(max(values), 0), min(min(values), 0)
    raw = (high - low or 1) / 5
    step = next(m * 10 ** math.floor(math.log10(raw)) for m in (1, 2, 2.5, 5, 10) if m * 10 ** math.floor(math.log10(raw)) >= raw)
    high, low = math.ceil(high / step - 1e-9) * step or step, math.floor(low / step + 1e-9) * step
    y = lambda value: base - (value - low) / (high - low) * (base - top)
    slot = (width - left - 30) / len(values)
    say = lambda number: f"{number:,.2f}".rstrip("0").rstrip(".") + unit
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
             'font-family="sans-serif" font-size="14" fill="#333"><rect width="100%" height="100%" fill="#fff"/>',
             f'<text x="{left}" y="36" font-size="20" font-weight="bold">{html.escape(title)}</text>']
    tick = low
    while tick <= high + step / 2:
        parts.append(f'<line x1="{left}" x2="{width - 30}" y1="{y(tick):.1f}" y2="{y(tick):.1f}" stroke="#ddd"/>'
                     f'<text x="{left - 8}" y="{y(tick) + 5:.1f}" text-anchor="end">{say(tick)}</text>')
        tick += step
    places = [left + slot * (i + 0.5) for i in range(len(values))]
    if kind == "line":
        points = " ".join(f"{x:.1f},{y(value):.1f}" for x, value in zip(places, values))
        parts.append(f'<polyline points="{points}" fill="none" stroke="#2a6fbb" stroke-width="3"/>')
    skip = math.ceil(len(values) / 14)
    for i, (x, label, value) in enumerate(zip(places, labels, values)):
        if kind != "line":
            w = min(slot * 0.65, 90)
            parts.append(f'<rect x="{x - w / 2:.1f}" y="{min(y(value), y(0)):.1f}" width="{w:.1f}" '
                         f'height="{abs(y(value) - y(0)):.1f}" fill="#2a6fbb"/>')
        if i % skip == 0:
            parts.append(f'<text x="{x:.1f}" y="{base + 22}" text-anchor="middle">{html.escape(label[:16])}</text>'
                         f'<text x="{x:.1f}" y="{y(max(value, 0)) - 7:.1f}" text-anchor="middle">{say(value)}</text>')
    text = "\n".join(parts) + "</svg>\n"
    if Path(path).suffix.lower() == ".svg":
        Path(path).write_text(text, encoding="utf-8")
    else:
        source = Path(tempfile.mkdtemp()) / (Path(path).stem + ".svg")
        source.write_text(text, encoding="utf-8")
        _convert(source, path)


def _size(file):
    """Pixel size of a PNG or SVG picture, or None."""
    data = file.read_bytes()
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    found = [re.search(rf'<svg\b[^>]*?\s{name}="([\d.]+)(?:px)?"', data[:5000].decode("utf-8", "replace")) for name in ("width", "height")]
    return tuple(float(item.group(1)) for item in found) if all(found) else None


def _embed(match, widest=620):
    """Put the picture itself in the page, no wider than the text; a link would be lost when the document is moved."""
    tag = match.group(0)
    source = re.search(r"""\bsrc\s*=\s*(["'])(.*?)\1""", tag, re.I | re.S)
    if not source or re.match(r"(?:https?|data):", source.group(2), re.I):
        return tag
    address = html.unescape(source.group(2))
    file = Path(unquote(address.removeprefix("file://")))
    if not file.is_file():
        raise FileNotFoundError(f"The picture {address} does not exist; create it before calling document")
    kind = mimetypes.guess_type(file.name)[0] or "image/png"
    tag = tag.replace(source.group(0), f'src="data:{kind};base64,{base64.b64encode(file.read_bytes()).decode()}"')
    size = _size(file)
    if size and min(size) > 0:
        asked = re.search(r"""\swidth\s*=\s*["']?(\d+)(?:px)?["'\s/>]""", match.group(0), re.I)
        width = min(int(asked.group(1)) if asked else size[0], widest)
        tag = re.sub(r"""\s(?:width|height|style)\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)""", "", tag, flags=re.I)
        tag = re.sub(r"^<img", f'<img width="{width:.0f}" height="{width * size[1] / size[0]:.0f}"', tag, flags=re.I)
    return tag


def document(path, body):
    """Save HTML content (h1, h2, p, ul, table, img) as .odt, .docx, .pdf or .html."""
    page = body if "<html" in body.lower() else f'<!DOCTYPE html><html><head><meta charset="utf-8"></head><body>{body}</body></html>'
    page = re.sub(r"<img\b[^>]*>", _embed, page, flags=re.I)
    if Path(path).suffix.lower() in (".html", ".htm"):
        Path(path).write_text(page, encoding="utf-8")
        return
    source = Path(path).resolve().with_name("." + Path(path).stem + "-source.html")
    source.write_text(page, encoding="utf-8")
    try:
        middle = source
        if Path(path).suffix.lower() != ".odt":
            middle = source.with_suffix(".odt")
            _writer(source, middle)
            _convert(middle, path)
            middle.unlink()
        else:
            _writer(source, path)
    finally:
        source.unlink(missing_ok=True)


def _writer(source, target):
    with tempfile.TemporaryDirectory() as folder:
        done = subprocess.run(["soffice", "--headless", "--norestore", f"-env:UserInstallation=file://{folder}/profile",
                               "--infilter=HTML (StarWriter)", "--convert-to", "odt:writer8", "--outdir", folder, str(source)],
                              capture_output=True, text=True, timeout=120)
        made = Path(folder) / (Path(source).stem + ".odt")
        if not made.exists():
            raise RuntimeError(f"LibreOffice could not create {target}: {(done.stderr or done.stdout).strip()[-300:]}")
        shutil.move(str(made), target)


with open(os.environ["LAL_CODE"], encoding="utf-8") as _file:
    exec(compile(_file.read(), os.environ["LAL_CODE"], "exec"), globals())
