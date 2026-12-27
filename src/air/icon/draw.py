"""Draws the icons of LAL Air and of LAL. Both stand on nothing, without a tile. Air has the smooth logo that lives in its window, drawn by the same
code, with a fine darker rim. LAL has its logo exactly as it is in lal.svg, which holds both forms: with a white line for a dark ground on the left,
with a black one for a light ground on the right.

    python src/air/icon/draw.py [folder] [--browser PATH]

writes lal-air.ico, lal.ico and lal-dark.ico, with a picture of its own for every size that Windows shows, and the largest one as .png: into that
folder, or where they belong. It needs Edge, Chrome or Chromium, which it starts unseen and with an empty folder of its own.
"""
import argparse
import base64
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import zlib

SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)
HERE = Path(__file__).resolve().parent
WEB = HERE.parents[1] / "lal" / "web"
PAINT = """
const FINE = 4, out = {}, tiny = size => cl((64 - size) / 48), blank = wide => { const c = document.createElement("canvas"); c.width = c.height = wide; return c };
/** Puts a rim of this colour around what is drawn. */
function rimmed(c, colour) {
  const width = Math.max(.55 * FINE, c.width * .008), g = blank(c.width).getContext("2d");
  for (let i = 0; i < 24; i++) g.drawImage(c, Math.cos(i / 24 * TAU) * width, Math.sin(i / 24 * TAU) * width);
  for (let i = 0; i < 3; i++) g.drawImage(g.canvas, 0, 0);
  g.globalCompositeOperation = "source-in"; g.fillStyle = colour; g.fillRect(0, 0, c.width, c.width);
  g.globalCompositeOperation = "source-over"; g.drawImage(c, 0, 0);
  return g.canvas;
}
/** Makes it as small as it will be, and gives its pixels. */
function done(now, size) {
  while (now.width > size) { const half = blank(now.width / 2); half.getContext("2d").drawImage(now, 0, 0, half.width, half.width); now = half }
  let text = "";
  for (const v of now.getContext("2d").getImageData(0, 0, size, size).data) text += String.fromCharCode(v);
  return btoa(text);
}
function air(size) {
  const c = blank(size * FINE), g = c.getContext("2d"), sign = new Sign(), still = { mode: "still", since: 0, calm: 1, steps: 0, missed: 0, pitch: .5, hear: () => 0, live: 1, soft: .35, shine: 0, out: false, less: true };
  sign.step(still);
  sign.p[32] *= 1.25 + .3 * tiny(size);               // how thick the line is, and how large the drop
  sign.p[24] *= 1.25 + .15 * tiny(size);
  const u = c.width * .97 / (2 + 2 * sign.p[32]);
  sign.draw(g, c.width / 2, c.width / 2 - .02 * u, u, still, true);
  const all = g.getImageData(0, 0, c.width, c.width);           // without the soft shadow, which belongs to a ground
  for (let i = 3; i < all.data.length; i += 4) all.data[i] = cl((all.data[i] - 150) * 2.43, 0, 255);
  g.putImageData(all, 0, 0);
  return done(rimmed(c, "#7d8410"), size);
}
/** `picture`: one form of the logo in lal.svg. The browser draws it at the size that is asked for, so no line gets soft on the way. */
const logo = picture => size => {
  const c = blank(size * FINE);
  c.getContext("2d").drawImage(picture, 0, 0, c.width, c.width);
  return done(c, size);
};
dye({ h: 54, s: 1, h2: 92, s2: .8 });                           // yellow, and the touch of green
onload = () => {
  for (const [name, draw] of [["lal-air", air], ...["lal", "lal-dark"].map(id => [id, logo(document.getElementById(id))])]) out[name] = SIZES.map(draw);
  document.querySelector("pre").textContent = JSON.stringify(out);
};
"""


def pictures(browser):
    """{name: its pictures from small to large}, each one as rows of (red, green, blue, how much of the pixel is covered)."""
    logo = re.sub(r'<rect [^>]*/>', "", (HERE / "lal.svg").read_text("utf-8"))              # without the two grounds
    forms = {"lal-dark": 324, "lal": 1020}                                                    # where the middle of each one is
    code = [(WEB / name).read_text("utf-8") for name in ("base.js", "drop.js", "sign.js")]
    code.append("{" + f"const SIZES = {json.dumps(SIZES)};{PAINT}" + "}")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        page = Path(folder, "page.html")
        shown = ""
        for name, middle in forms.items():
            one = re.sub(r'^<svg [^>]*>', f'<svg width="512" height="512" viewBox="{middle - 270} 12 540 540" xmlns="http://www.w3.org/2000/svg">', logo)
            shown += f'<img id="{name}" src="data:image/svg+xml;base64,{base64.b64encode(one.encode()).decode()}">'
        page.write_text('<!doctype html><meta charset="utf-8"><pre></pre>' + shown + "".join(f"<script>{one}</script>" for one in code), "utf-8")
        said = subprocess.run([browser, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={folder}/profile", "--dump-dom",
                               page.as_uri()], capture_output=True, encoding="utf-8", timeout=60).stdout
    found = json.loads(re.search(r"<pre>(\{.*?\})</pre>", said, re.S)[1])
    return {name: [rows(base64.b64decode(one), size) for one, size in zip(all_, SIZES)] for name, all_ in found.items()}


def rows(data, size):
    each = list(zip(*[iter(data)] * 4))
    return [each[at:at + size] for at in range(0, size * size, size)]


def png(rows):
    def part(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
    size = len(rows)
    raw = b"".join(b"\0" + b"".join(bytes(p) for p in row) for row in rows)
    head = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", head) + part(b"IDAT", zlib.compress(raw, 9)) + part(b"IEND", b"")


def bitmap(rows):
    """The older form, which every program can read in an icon: blue, green, red, cover, from the lowest row up, and then an empty mask."""
    size = len(rows)
    colours = b"".join(bytes((b, g, r, a)) for row in rows[::-1] for r, g, b, a in row)
    mask = bytes((size + 31) // 32 * 4 * size)
    return struct.pack("<IiiHHIIiiII", 40, size, 2 * size, 1, 32, 0, len(colours) + len(mask), 0, 0, 0, 0) + colours + mask


def icon(pictures):
    head, body, at = struct.pack("<HHH", 0, 1, len(pictures)), b"", 6 + 16 * len(pictures)
    for rows in pictures:
        size, data = len(rows), png(rows) if len(rows) > 64 else bitmap(rows)
        head += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), at + len(body))
        body += data
    return head + body


def main():
    words = argparse.ArgumentParser(description="Draws the icons of LAL Air and of LAL.")
    words.add_argument("folder", nargs="?", type=Path)
    words.add_argument("--browser")
    asked = words.parse_args()
    if not (browser := asked.browser):
        sys.path.insert(0, str(HERE.parents[1]))
        from lal import server
        browser = server.browser()
    for name, drawn in pictures(browser).items():
        folder = asked.folder or (HERE if name == "lal-air" else WEB)
        (folder / f"{name}.ico").write_bytes(icon(drawn))
        (folder / f"{name}.png").write_bytes(png(drawn[-1]))


if __name__ == "__main__":
    main()
