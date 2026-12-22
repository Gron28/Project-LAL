"""Read a ZIM article without executing its HTML or fetching resources."""
from html.parser import HTMLParser
import re
import sys


class Article(HTMLParser):
    blocks = {"p", "li", "h1", "h2", "h3", "h4", "h5", "td", "th", "tr", "div", "br"}
    ignored = {"head", "script", "style", "noscript", "svg"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in self.ignored:
            self.skip += 1
        if not self.skip and tag in self.blocks:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.ignored:
            self.skip = max(0, self.skip - 1)
        if not self.skip and tag in self.blocks:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)

parser = Article()
parser.feed(sys.stdin.read())
for line in "".join(parser.parts).splitlines():
    line = re.sub(r"\s+", " ", line).strip()
    if line:
        print(line)
