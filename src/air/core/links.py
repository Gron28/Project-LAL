"""The addresses that the model was given word for word, by a search or by a page.

An address can carry anything to anybody: a page only has to bring the model to ask for “https://some.where/?told=” and what stands in the owner's papers.
One that it was given tells nobody anything new, and neither does the beginning of one. Every other address goes through the brake first, as if it were
opened in the browser. What our own tools repeat counts for nothing, nor does a file: the model could have put the address there itself.
"""
import html
import re
from urllib.parse import urljoin

from ..places import web_address

WRITTEN = re.compile(r"https?://[^\s<>\"'“”`|\\]+", re.I)
LEADS = re.compile(rb"""\bhref\s*=\s*["']?([^"'\s>]{1,2000})""", re.I)
MOST = 50000            # of a long call


def _bare(address):
    """The same for two ways of writing the same address. What stands behind # never leaves the computer."""
    address = re.sub(r"^https?://(?:www\.)?|#.*", "", web_address(address), flags=re.I | re.S).removesuffix("/")
    host, mark, more = re.fullmatch(r"([^/?]*)([/?]?)(.*)", address, re.S).groups()
    return host.lower() + mark + more


class Links:
    def __init__(self):
        self.known = set()

    def __contains__(self, address):
        return _bare(address) in self.known

    def add(self, text):
        """All that stand in this text."""
        for address in WRITTEN.findall(text):
            self._keep(address)
            self._keep(address.rstrip("/.,;:!?)]}*_"))          # the sentence around it

    def page(self, body, address):
        """Those that a page leads to, without the ones that its text shows."""
        for link in LEADS.findall(body):
            try:
                link = urljoin(address, html.unescape(link.decode("utf-8", "ignore")))
            except ValueError:
                continue
            if link.lower().startswith("http"):
                self._keep(link)

    def _keep(self, address):
        address = _bare(address)
        if len(self.known) > MOST:
            self.known.clear()
        self.known.add(address)
        for end in re.finditer(r"[/?]", address):           # its beginnings
            self.known.add(address[:end.start()])
