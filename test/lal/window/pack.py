"""Puts LAL's window (src/lal/web) and the pretend LAL beside this file into one page to click through: python test/lal/window/pack.py WHERE.html"""
from base64 import b64encode
from pathlib import Path
import re
import sys

HERE = Path(__file__).parent
WEB = HERE.parents[2] / "src/lal/web"


def page():
    """The scripts in the order of the real window, with pretend.js in the place of link.js."""
    names = re.findall(r'script src="([\w-]+\.js)"', (WEB / "index.html").read_text("utf-8"))
    code = "\n".join((HERE / "pretend.js" if name == "link.js" else WEB / name).read_text("utf-8") for name in names)
    whole = (HERE / "page.html").read_text("utf-8").replace("/*LOOK*/", (WEB / "look.css").read_text("utf-8")).replace("/*CODE*/", code)
    return re.sub(r"url\(([\w-]+\.woff2)\)", lambda m: f"url(data:font/woff2;base64,{b64encode((WEB / m[1]).read_bytes()).decode()})", whole)


if __name__ == "__main__":
    Path(sys.argv[1]).write_text(page(), "utf-8", newline="\n")
