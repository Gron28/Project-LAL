"""Public web pages, read safely: one GET at a time, and nothing is sent but the address.

A name is looked up once, every address behind it is checked, and the connection goes to exactly the checked one, again after each redirect. So no
page can lead into the owner's own network. Whatever goes wrong has a status: a page that could not be read must never pass for one without an answer.
"""
from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass, replace
from email.utils import parsedate_to_datetime
import errno
import http.client
import importlib
import ipaddress
import queue
import select
import socket
import sqlite3
import ssl
import threading
import time
from urllib.parse import quote, urljoin, urlsplit
import zlib

from ..brain import Stopped

# A neutral name. It says honestly that a program is asking, and nothing about the owner.
NAME = "local-research-assistant"
AGENT = f"{NAME}/0.1"
PAGE, DATA, PDF = 3_000_000, 10_000_000, 20_000_000     # the most bytes of a page, of the answer of an interface, of a PDF
DAY = 86400

# What can become of a look at a page or a source. Only the first two say something about the world, the others only about the way to it.
#   ok                    it was read
#   empty                 it works, and has nothing about this
#   not_found             there is no such page
#   needs_javascript      its text appears only when a browser runs the page
#   scanned_pdf           pictures of text
#   unsupported           no text at all, or an address that is not read here
#   too_large_truncated   too long, and useless in part
#   parse_failed          the answer does not have the form it should have
#   blocked               the site refuses programs, or its certificate is not valid
#   rate_limited          it was asked too often; `wait` says for how long to stay away
#   server_error          the site has a fault of its own
#   network_down          there is no connection
#   timeout               there was no answer in time
#   refused_private       the address leads into a private network


class Failed(Exception):
    """Why something could not be read: one of the statuses above, and a sentence for the owner."""

    def __init__(self, status, text, wait=0.0):
        super().__init__(text)
        self.status, self.wait = status, wait


@dataclass
class Fetched:
    url: str
    status: str = "ok"
    detail: str = ""        # what happened, in one sentence
    final: str = ""         # the address after redirects
    http: int = 0
    kind: str = ""          # the content type
    body: bytes = b""       # with an error, the beginning of what the site said about it
    modified: str = ""      # as the server wrote it
    etag: str = ""
    wait: float = 0.0       # seconds the site wants to be left alone
    cut: bool = False       # there was more than the limit
    at: float = 0.0         # when it was read, as time.time()

    @property
    def host(self):
        return urlsplit(self.final or self.url).hostname or self.url


# Addresses ------------------------------------------------------------------------------------------------------------------------

UNICAST, NAT64 = ipaddress.ip_network("2000::/3"), ipaddress.ip_network("64:ff9b::/96")


def public(address):
    """Whether an address lies on the open internet. An IPv4 address inside an IPv6 one counts as itself. Python alone calls 64:ff9b::10.0.0.1,
    ::10.0.0.1 and fec0::1 global."""
    ip = ipaddress.ip_address(address.partition("%")[0])
    if ip.version == 6:
        if ip.ipv4_mapped or ip in NAT64:
            return public(str(ip.ipv4_mapped or ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)))
        if ip not in UNICAST or ip.sixtofour or ip.teredo:
            return False
    return ip.is_global and not ip.is_multicast


def look_up(host, port):
    return [item[4][0] for item in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)]


def dial(addresses, port, seconds, stop, every=0.3, most=6):
    """A connection to the first of these addresses that answers. On a poor network the first packet is often lost, and the system repeats it only
    after 1, 3 and 7 seconds. So another attempt begins every 0.3 seconds, as in browsers, and the one that succeeds first counts."""
    began, waiting, made, problem = time.monotonic(), [], 0, TimeoutError("timed out")
    try:
        while time.monotonic() - began < seconds and (waiting or made < most) and not stop.is_set():
            if made < most and (not waiting or time.monotonic() - began >= every * made):
                address = addresses[made % len(addresses)]
                attempt, made = socket.socket(socket.AF_INET6 if ":" in address else socket.AF_INET), made + 1
                waiting.append(attempt)
                attempt.setblocking(False)
                fault = attempt.connect_ex((address, port))
                if fault not in (0, errno.EINPROGRESS, errno.EWOULDBLOCK, getattr(errno, "WSAEWOULDBLOCK", 0)):
                    problem = OSError(fault, "it cannot be reached")
                    waiting.remove(attempt)
                    attempt.close()
                    continue
            _, ready, failed = select.select([], waiting, waiting, 0.03) if waiting else ((), (), ())
            for attempt in {*ready, *failed}:
                waiting.remove(attempt)
                fault = attempt.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
                if attempt in ready and not fault:
                    attempt.setblocking(True)
                    return attempt
                attempt.close()
                problem = OSError(fault, "it refuses the connection")
        raise problem
    finally:
        for attempt in waiting:
            attempt.close()


# robots.txt -----------------------------------------------------------------------------------------------------------------------

def welcome(rules, path, name=NAME):
    """What a robots.txt says about one path. The longest rule decides, from the group for us or else from the one for everybody (RFC 9309)."""
    groups, names, listing = {}, [], False
    for line in rules.splitlines():
        key, _, value = line.partition("#")[0].partition(":")
        key, value = key.strip().lower(), value.strip()
        if key == "user-agent":
            names = [*names, value.lower()] if listing else [value.lower()]
            groups.setdefault(value.lower(), [])
            listing = True
        elif key in ("allow", "disallow"):
            listing = False
            for each in names if value else ():
                groups[each].append((len(value), key == "allow", value))
    mine = groups.get(name.lower(), groups.get("*", []))
    return max((rule for rule in mine if _fits(rule[2], path)), default=(0, True))[1]


def _fits(pattern, path):
    # Searched piece by piece: as a regular expression, a row of stars from a hostile site could take for ever.
    pattern, ends = (pattern[:-1], True) if pattern.endswith("$") else (pattern, False)
    first, *rest = pattern.split("*")
    if not path.startswith(first):
        return False
    at = len(first)
    for piece in rest:
        at = path.find(piece, at)
        if at < 0:
            return False
        at += len(piece)
    return not ends or at == len(path) or bool(rest) and path.endswith(rest[-1])


# Reading --------------------------------------------------------------------------------------------------------------------------

class Fetcher:
    """Reads one address at a time; several threads may use it at once."""
    pause = 1.0         # before the second try

    def __init__(self, stop=None, folder=None, agent=AGENT, resolve=look_up, local=0):
        """`folder` keeps what was read for a day. `resolve` and `local` are for the tests: a look-up of names that asks nobody, and the port of a
        server on this computer that answers in place of the whole internet."""
        self.stop, self.agent, self.resolve, self.local = stop or threading.Event(), agent, resolve, local
        self.store = folder / "pages.db" if folder else None
        self.rules, self.trust, self.more, self.lock = {}, ssl.create_default_context(), False, threading.Lock()
        self._tidy()

    def get(self, url, *, robots=True, own=False, seconds=15, age=DAY):
        """Never raises for what a network does; the status says it. `robots`: whether the site is asked first if programs may read this page, which
        is not needed for one that the owner named or for an interface made for programs. `own`: a service of the owner on this computer.
        `age`: how many seconds old a kept copy may be."""
        url, started = url.strip().partition("#")[0], time.monotonic()
        kept = self._kept(url)
        if kept and time.time() - kept.at < age:
            return kept
        for last in (False, True):
            result = self._bounded(url, robots, own, seconds - (time.monotonic() - started), kept)
            # Names that cannot be found and connections that fail are often fine a moment later.
            faulty = result.status in ("network_down", "timeout", "server_error")
            pause = result.wait if result.status == "rate_limited" else self.pause if faulty else 0
            if last or not 0 < pause <= 5 or time.monotonic() - started + pause > seconds * 0.6:
                break
            if self.stop.wait(pause):
                raise Stopped()
        if result.status == "ok":
            self._keep(url, result)
        return result

    def fresh(self, url, age=DAY):
        """A copy that is young enough, or None. It costs nobody a request."""
        kept = self._kept(url)
        return kept if kept and time.time() - kept.at < age else None

    def _bounded(self, url, robots, own, seconds, kept):
        """The whole of it within a time. A thread does the work, because looking up a name cannot be interrupted, only left behind."""
        box, held, end = queue.Queue(), [], time.monotonic() + seconds
        threading.Thread(target=lambda: box.put(self._follow(url, robots, own, end, kept, held)), daemon=True).start()
        while True:
            try:
                return box.get(timeout=0.05)
            except queue.Empty:
                if self.stop.is_set() or time.monotonic() > end:
                    for sock in held:
                        try:
                            sock.shutdown(socket.SHUT_RDWR)     # unlike close(), it wakes up a thread that is waiting for more
                        except OSError:
                            pass
                    if self.stop.is_set():
                        raise Stopped() from None
                    return Fetched(url, "timeout", f"{urlsplit(url).hostname} did not answer in time.")

    def _follow(self, url, robots, own, end, kept, held):
        asked, host = url, "This address"
        try:
            for _ in range(6):
                secure, host, port, target = self._split(url, own)
                if robots and not welcome(self._rules(url, end, held), target):
                    raise Failed("blocked", f"{host} asks programs not to read this page.")
                with closing(self._connect(secure, host, port, own, end, held)) as connection:
                    connection.request("GET", target, headers=self._headers(secure, host, port, kept))
                    with connection.getresponse() as response:
                        place = response.getheader("Location")
                        if response.status not in (301, 302, 303, 307, 308) or not place:
                            return self._answer(asked, url, host, response, kept, end)
                        url = urljoin(url, place.encode("latin-1", "replace").decode("utf-8", "replace")).partition("#")[0]
            raise Failed("unsupported", f"{host} leads from one address to the next without an end.")
        except Failed as error:
            return Fetched(asked, error.status, str(error), url, wait=error.wait)
        except ssl.SSLCertVerificationError as error:
            return Fetched(asked, "blocked", f"The certificate of {host} is not valid: {error.verify_message}.", url)
        except TimeoutError:
            return Fetched(asked, "timeout", f"{host} did not answer in time.", url)
        except OSError as error:
            return Fetched(asked, "network_down", f"There is no connection to {host}: {error.strerror or error}.", url)
        except Exception as error:      # whatever else a broken or hostile server can provoke, above all in http.client and zlib
            return Fetched(asked, "parse_failed", f"The answer of {host} cannot be read: {error or type(error).__name__}.", url)

    @staticmethod
    def _split(url, own):
        try:
            parts = urlsplit(url)
            host, port = (parts.hostname or "").rstrip("."), parts.port
            host = host if host.isascii() else host.encode("idna").decode()
        except ValueError as error:
            raise Failed("unsupported", f"This is not a web address: {error}.") from error
        secure = parts.scheme == "https"
        if parts.scheme not in ("http", "https") or not host:
            raise Failed("unsupported", "Only web addresses that begin with http or https are read.")
        if "@" in parts.netloc:
            raise Failed("unsupported", "An address with a user name in it is not read.")
        port = port or (443 if secure else 80)
        if port not in (80, 443) and not own:
            raise Failed("unsupported", f"Port {port} of {host} is not read, only the usual ones of the web.")
        query = "?" + quote(parts.query, safe="/?%:@!$&'()*+,;=~-._[]") if parts.query else ""
        return secure, host, port, quote(parts.path or "/", safe="/%:@!$&'()*+,;=~-._") + query

    def _headers(self, secure, host, port, kept):
        name = f"[{host}]" if ":" in host else host
        headers = {"Host": name if port == (443 if secure else 80) else f"{name}:{port}", "User-Agent": self.agent, "Accept-Encoding": "gzip",
                   "Accept": "text/html,application/xhtml+xml,application/json,text/plain,application/pdf;q=0.9,*/*;q=0.5",
                   "Accept-Language": "en,es;q=0.8,*;q=0.5", "Connection": "close"}
        if kept and (kept.etag or kept.modified):
            headers.update({"If-None-Match": kept.etag} if kept.etag else {"If-Modified-Since": kept.modified})
        return headers

    def _connect(self, secure, host, port, own, end, held, again=False):
        found = self._addresses(host, port, secure, end)
        if own and not all(ipaddress.ip_address(each).is_loopback for each in found):
            raise Failed("refused_private", f"{host} is not this computer.")
        if not own and not (found and all(public(each) for each in found)):
            raise Failed("refused_private", f"{host} leads into a private network, which is never read.")
        # The address of the older kind first: many home networks announce IPv6 and do not carry it.
        found = ["127.0.0.1"] if self.local else sorted(found, key=lambda each: ":" in each)[:3]
        raw = dial(found, self.local or port, min(8, max(0.1, end - time.monotonic())), self.stop)
        held.append(raw)
        raw.settimeout(max(0.1, end - time.monotonic()))
        connection = http.client.HTTPConnection(host, port)
        connection.sock = raw
        if secure and not self.local:
            try:
                connection.sock = self.trust.wrap_socket(raw, server_hostname=host)
            except OSError as error:
                raw.close()
                # Windows fetches a missing root certificate only for its own programs. Python's installer brings a full list.
                if again or getattr(error, "verify_code", 0) not in (19, 20, 21) or not self._trust_more():
                    raise
                return self._connect(secure, host, port, own, end, held, again=True)
            held.append(connection.sock)
        return connection

    def _addresses(self, host, port, secure, end):
        """Where a name leads. A system repeats a lost question to its name server only after many seconds. Until then, where the name led the last
        time is as good for https, because there the certificate shows whether the right site answers."""
        box, before = queue.Queue(), self._led(host) if secure else []

        def ask():
            try:
                found = list(dict.fromkeys(self.resolve(host, port)))
            except (OSError, UnicodeError):
                found = []
            if found and found != before:
                self._write("INSERT OR REPLACE INTO names VALUES (?, ?)", (host, " ".join(found)))
            box.put(found)

        threading.Thread(target=ask, daemon=True).start()
        try:
            found = box.get(timeout=1 if before else max(0.1, end - time.monotonic())) or before
        except queue.Empty:
            found = before
        if not found:
            raise Failed("network_down", f"The name {host} cannot be found. It is misspelt, or there is no connection.")
        return found

    def _trust_more(self):
        with self.lock:
            for name in () if self.more else ("certifi", "pip._vendor.certifi"):
                try:
                    self.trust.load_verify_locations(importlib.import_module(name).where())
                    self.more = True
                    break
                except (ImportError, OSError):
                    continue
            return self.more

    def _answer(self, asked, url, host, response, kept, end):
        status, kind = response.status, (response.getheader("Content-Type") or "").lower()
        if status == 304 and kept:
            return replace(kept, at=time.time())
        result = Fetched(asked, "ok", "", url, status, kind, b"", response.getheader("Last-Modified") or "", response.getheader("ETag") or "",
                         _seconds(response.getheader("Retry-After")), at=time.time())
        left = response.getheader("X-RateLimit-Remaining")
        if status in (403, 429) and left == "0" and not result.wait:
            result.wait = max(1.0, _number(response.getheader("X-RateLimit-Reset")) - time.time())
        if status == 429 or status == 403 and left == "0" or status == 503 and result.wait:
            result.status, result.detail = "rate_limited", f"{host} was asked too often."
        elif status in (404, 410):
            result.status, result.detail = "not_found", f"{host} has no such page."
        elif status in (408, 504):
            result.status, result.detail = "timeout", f"{host} did not answer in time."
        elif status >= 500:
            result.status, result.detail = "server_error", f"{host} has a fault of its own (status {status})."
        elif status in (204, 205):
            result.status, result.detail = "empty", f"{host} sent an empty page."
        elif not 200 <= status < 300:
            result.status, result.detail = "blocked", f"{host} refuses to answer (status {status})."
        try:
            self._body(result, response, end)
        except Exception:
            if result.status == "ok":
                raise
        return result

    def _body(self, result, response, end):
        limit = 20_000 if result.status != "ok" else PDF if "pdf" in result.kind else DATA if "json" in result.kind else PAGE
        packing = (response.getheader("Content-Encoding") or "identity").strip().lower()
        if packing not in ("identity", "gzip", "x-gzip"):
            raise Failed("unsupported", f"{result.host} sends its pages packed as {packing}.")
        unpack = zlib.decompressobj(zlib.MAX_WBITS | 16) if "gzip" in packing else None
        pieces, size, came = [], 0, 0
        while size <= limit:
            if time.monotonic() > end:
                raise TimeoutError
            piece = response.read1(65536)
            if not piece:
                break
            came += len(piece)
            # A small packed page can unfold to gigabytes, so no more is unpacked than is wanted.
            piece = unpack.decompress(piece, limit + 1 - size) if unpack else piece
            pieces.append(piece)
            size += len(piece)
        result.body, result.cut = b"".join(pieces)[:limit], size > limit
        if not result.cut and came < _number(response.getheader("Content-Length")):
            raise Failed("network_down", f"The connection to {result.host} broke off in the middle.")
        if result.cut and result.status == "ok" and limit != PAGE:
            raise Failed("too_large_truncated", f"What {result.host} sends is larger than {limit // 1_000_000} MB.")

    def _rules(self, url, end, held):
        """The robots.txt of a site. When there is none, everything may be read; when it cannot be fetched, the page cannot be read either."""
        parts = urlsplit(url)
        place = f"{parts.scheme}://{parts.netloc}/robots.txt"
        if place not in self.rules:
            found = self._kept(place)
            if not found or time.time() - found.at > DAY:
                found = self._follow(place, False, False, end, None, held)
                if found.status in ("network_down", "timeout", "server_error", "rate_limited", "refused_private"):
                    raise Failed(found.status, found.detail, found.wait)
                if found.status == "ok":
                    self._keep(place, found)
            self.rules[place] = found.body.decode("utf-8", "replace") if found.status == "ok" else ""
        return self.rules[place]

    # What was read is kept for a day: it answers the next question at once, and it is the evidence for the quotations. Without a disk
    # everything still works, only more slowly.

    def _database(self):
        database = sqlite3.connect(self.store, timeout=5)
        database.execute("CREATE TABLE IF NOT EXISTS pages (url TEXT PRIMARY KEY, final TEXT, kind TEXT, etag TEXT, modified TEXT, cut INTEGER, "
                         "at REAL, body BLOB)")
        database.execute("CREATE TABLE IF NOT EXISTS names (name TEXT PRIMARY KEY, addresses TEXT)")
        return closing(database)

    def _write(self, change, values):
        if not self.store:
            return
        try:
            with self._database() as database, database:
                database.execute(change, values)
        except sqlite3.Error:
            return

    def _led(self, host):
        """The addresses of a name when it was found the last time."""
        if not self.store:
            return []
        try:
            with self._database() as database:
                row = database.execute("SELECT addresses FROM names WHERE name = ?", (host,)).fetchone()
            return row[0].split() if row else []
        except sqlite3.Error:
            return []

    def _kept(self, url):
        if not self.store:
            return None
        try:
            with self._database() as database:
                row = database.execute("SELECT final, kind, etag, modified, cut, at, body FROM pages WHERE url = ?", (url,)).fetchone()
            return row and Fetched(url, "ok", "", row[0], 200, row[1], zlib.decompress(row[6]), row[3], row[2], cut=bool(row[4]), at=row[5])
        except (sqlite3.Error, zlib.error):
            return None

    def _keep(self, url, page):
        self._write("INSERT OR REPLACE INTO pages VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (
            url, page.final, page.kind, page.etag, page.modified, page.cut, page.at, zlib.compress(page.body, 6)))

    def _tidy(self):
        self._write("DELETE FROM pages WHERE at < ? OR url NOT IN (SELECT url FROM pages ORDER BY at DESC LIMIT 2000)", (time.time() - 14 * DAY,))


def _number(text):
    try:
        return float(text or 0)
    except ValueError:
        return 0.0


def _seconds(text):
    """Retry-After is a number of seconds or a date."""
    try:
        return _number(text) or max(0.0, parsedate_to_datetime(text).timestamp() - time.time()) if text else 0.0
    except (TypeError, ValueError):
        return 0.0


def together(jobs, stop, seconds, patience=None):
    """Runs functions side by side and gives their results in order, None for those that did not end in time. They end by themselves later.
    `patience`: how many seconds the others still get when one has found something."""
    results, box, end = [None] * len(jobs), queue.Queue(), time.monotonic() + seconds

    def work(place, job):
        try:
            box.put((place, job(), None))
        except Exception as error:
            box.put((place, None, error))

    for place, job in enumerate(jobs):
        threading.Thread(target=work, args=(place, job), daemon=True).start()
    missing = len(jobs)
    while missing and time.monotonic() < end and not stop.is_set():
        try:
            place, results[place], error = box.get(timeout=0.05)
        except queue.Empty:
            continue
        if error:
            raise error
        missing -= 1
        if results[place] and patience is not None:
            end = min(end, time.monotonic() + patience)
    if stop.is_set():
        raise Stopped()
    return results
