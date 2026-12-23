"""Optional public web access. Used only after the owner asks for online research."""
import html
from html.parser import HTMLParser
import http.client
import ipaddress
import json
import re
import socket
import ssl
from urllib.parse import quote, quote_plus, urljoin, urlsplit

AGENT = "Mozilla/5.0 (X11; Linux x86_64) local-research-reader/1.0"
LIMIT = 3_000_000


class WebError(RuntimeError):
    pass


def public_address(host, port):
    """Resolve once and connect to that exact address, so a name cannot switch to a private one."""
    try:
        found = {item[4][0] for item in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)}
    except (OSError, UnicodeError) as error:
        raise WebError(f"Could not resolve {host}: {error}") from error
    addresses = [ipaddress.ip_address(item.split("%")[0]) for item in found]
    if not addresses or any(not item.is_global or item.is_multicast for item in addresses):
        raise WebError(f"{host} is not a public address")
    return str(sorted(addresses, key=lambda item: item.version)[0])


def fetch(url, timeout=12):
    """Return (final URL, content type, body) with validated redirects and a size limit."""
    for _ in range(5):
        try:
            parts = urlsplit(url)
            port = parts.port or (443 if parts.scheme == "https" else 80)
        except ValueError as error:
            raise WebError(f"Not a usable web address: {error}") from error
        if parts.scheme not in ("http", "https") or not parts.hostname or parts.username:
            raise WebError("Only plain public web addresses are allowed")
        if port not in (80, 443):
            raise WebError("Unusual port refused")
        try:
            raw = socket.create_connection((public_address(parts.hostname, port), port), timeout)
            connection = http.client.HTTPConnection(parts.hostname, port, timeout=timeout)
            connection.sock = (ssl.create_default_context().wrap_socket(raw, server_hostname=parts.hostname)
                               if parts.scheme == "https" else raw)
            target = quote(parts.path or "/", safe="/%:@!$&'()*+,;=~-._") + (
                "?" + quote(parts.query, safe="/?%:@!$&'()*+,;=~-._[]") if parts.query else "")
            connection.request("GET", target, headers={"User-Agent": AGENT, "Accept-Encoding": "identity",
                                                       "Accept": "text/html,application/json,text/plain",
                                                       "Accept-Language": "en,es;q=0.8"})
            response = connection.getresponse()
            if response.status in (301, 302, 303, 307, 308) and response.getheader("Location"):
                url = urljoin(url, response.getheader("Location"))
                connection.close()
                continue
            body = response.read(LIMIT + 1)
            connection.close()
        except (OSError, ValueError, http.client.HTTPException) as error:
            raise WebError(f"{parts.hostname}: {error}") from error
        if response.status != 200:
            raise WebError(f"{parts.hostname}: status {response.status}")
        return url, (response.getheader("Content-Type") or "").lower(), body[:LIMIT]
    raise WebError("Too many redirects")


class _Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "header", "aside", "form", "template"}
    BLOCK = {"p", "div", "li", "h1", "h2", "h3", "h4", "h5", "tr", "br", "section", "article", "pre", "blockquote"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.skip, self.title, self.in_title = [], [], "", False

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip.append(tag)
        elif tag in self.BLOCK:
            self.parts.append("\n")
        elif tag in ("td", "th"):
            self.parts.append(" | ")
        self.in_title = tag == "title"

    def handle_endtag(self, tag):
        if tag in self.skip:
            while self.skip.pop() != tag:
                pass
        elif tag in self.BLOCK:
            self.parts.append("\n")
        if tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        elif not self.skip:
            self.parts.append(data)


def page(url):
    final, kind, body = fetch(url)
    if "html" not in kind and "text/plain" not in kind:
        raise WebError(f"{urlsplit(final).hostname}: unsupported content {kind or 'unknown'}")
    charset = re.search(r"charset=([\w-]+)", kind)
    try:
        text = body.decode(charset.group(1) if charset else "utf-8", "replace")
    except LookupError:
        text = body.decode("utf-8", "replace")
    if "html" not in kind:
        return final, final, text
    parser = _Text()
    parser.feed(text)
    lines = (" ".join(line.split()) for line in "".join(parser.parts).split("\n"))
    return final, " ".join(parser.title.split()) or final, "\n".join(line for line in lines if line)


def _own_engine(query, base):
    """A SearXNG instance the owner runs on this machine, if configured."""
    parts = urlsplit(base)
    if parts.scheme != "http" or parts.hostname not in ("127.0.0.1", "localhost", "::1"):
        raise WebError("The searxng setting must be a local address such as http://127.0.0.1:8888")
    connection = http.client.HTTPConnection(parts.hostname, parts.port or 80, timeout=15)
    try:
        connection.request("GET", f"/search?format=json&q={quote_plus(query)}")
        response = connection.getresponse()
        if response.status != 200:
            raise WebError(f"SearXNG: status {response.status}")
        return [{"title": hit.get("title", ""), "url": hit["url"]} for hit in json.loads(response.read())["results"][:8]]
    except (OSError, http.client.HTTPException, ValueError, KeyError) as error:
        raise WebError(f"SearXNG: {error}") from error
    finally:
        connection.close()


def _marginalia(query):
    _, _, body = fetch("https://old-search.marginalia.nu/search?query=" + quote_plus(query))
    found = {}
    for link, title in re.findall(r'<a[^>]+href="(https?://[^"]+)"[^>]*>(.*?)</a>', body.decode("utf-8", "replace"), re.S):
        link, name = html.unescape(link), " ".join(html.unescape(re.sub("<.*?>", " ", title)).split())
        # Each result links twice, first with its address and then with its title.
        if not re.search(r"marginalia|creativecommons|ip2location|\.onion", link, re.I):
            found[link] = name or link
    return [{"title": name, "url": link} for link, name in found.items()][:6]


def _wikipedia(query, language):
    _, _, body = fetch(f"https://{language}.wikipedia.org/w/api.php?action=query&list=search&format=json"
                       f"&srlimit=4&srsearch={quote_plus(query)}")
    return [{"title": hit["title"] + " (Wikipedia, live)",
             "url": f"https://{language}.wikipedia.org/wiki/{quote(hit['title'].replace(' ', '_'))}"}
            for hit in json.loads(body)["query"]["search"]]


def search(query, language="en", engine=None):
    """Search free public sources. Returns (results, problems); an empty list is not proof of absence."""
    results, problems = [], []
    sources = ([("SearXNG", lambda: _own_engine(query, engine))] if engine
               else [("Marginalia", lambda: _marginalia(query))])
    sources.append(("Wikipedia", lambda: _wikipedia(query, language)))
    for name, look in sources:
        try:
            hits = look()
            results += hits
            if not hits:
                problems.append(f"{name}: no results for “{query}”")
        except (WebError, ValueError, KeyError) as error:
            problems.append(f"{name}: {error}")
    return results, problems
