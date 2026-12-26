"""Reading web pages safely, against a server on this computer that plays the whole internet. Nothing here leaves the computer."""
import errno
import gzip
import http.server
import pathlib
import re
import select
import socket
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
import zipfile
import zlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air.brain import Stopped
from air.scans import Scan
from air.study import fetch, page
from air.study.fetch import Failed, Fetcher, dial, public, together, welcome


class Internet:
    """Pages by their address, and names by a table. What is not there is a 404, as everywhere."""

    def __init__(self):
        self.pages, self.names, self.asked = {}, {}, []
        world = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(self):
                address = self.headers["Host"] + self.path
                world.asked.append((address, dict(self.headers)))
                reply = next((value for key, value in world.pages.items() if key == address or isinstance(key, re.Pattern) and key.search(address)), None)
                if isinstance(reply, list):
                    reply = reply.pop(0) if len(reply) > 1 else reply[0]
                if callable(reply):
                    return reply(self)
                self.reply(*(reply or (404, "text/html", b"no such page", {})))

            def reply(self, status, kind, body, more):
                self.send_response(status)
                for name, value in {"Content-Type": kind, "Content-Length": len(body), "Connection": "close", **more}.items():
                    self.send_header(name, str(value))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.server.handle_error = lambda *_: None      # a reader that hangs up is part of the tests
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()

    def put(self, address, body="", status=200, kind="text/html; charset=utf-8", **more):
        """`address` without http://, or a pattern. Returns what was put, so that several can follow each other in a list."""
        reply = (status, kind, body.encode() if isinstance(body, str) else body, {name.replace("_", "-"): value for name, value in more.items()})
        if address:
            self.pages[address] = reply
        return reply

    def resolve(self, host, port):
        found = self.names.get(host, ["93.184.216.34"])
        if not found:
            raise OSError("no such name")
        return found

    def fetcher(self, stop=None, folder=None):
        return Fetcher(stop, folder, resolve=self.resolve, local=self.server.server_port)

    def seen(self):
        """The addresses that were asked for, without the questions for robots.txt."""
        return [address for address, _ in self.asked if not address.endswith("/robots.txt")]

    def close(self):
        self.server.shutdown()
        self.server.server_close()


TEXT = "The old bridge was built by the town in 1932 and carries two lanes of traffic over the river, which floods the lower road every spring. "


class Addresses(unittest.TestCase):
    def test_only_the_open_internet(self):
        for address, wanted in (
                ("93.184.216.34", True), ("2606:4700::6810:84e5", True), ("::ffff:93.184.216.34", True), ("64:ff9b::5db8:d822", True),
                ("127.0.0.1", False), ("10.0.0.1", False), ("192.168.1.1", False), ("172.16.3.4", False), ("169.254.169.254", False),
                ("100.64.0.1", False), ("0.0.0.0", False), ("224.0.0.1", False), ("::1", False), ("fe80::1%3", False), ("fc00::1", False),
                ("fec0::1", False), ("::ffff:10.0.0.1", False), ("::10.0.0.1", False), ("64:ff9b::7f00:1", False), ("64:ff9b::a00:1", False),
                ("2002:7f00:1::", False), ("2001:0:4136:e378:8000:63bf:3fff:fdd2", False), ("ff02::1", False)):
            with self.subTest(address):
                self.assertEqual(public(address), wanted)

    def test_robots(self):
        rules = ("User-agent: other\nUser-agent: another # both\nDisallow: /\n\nUser-agent: *\nDisallow: /private/\nAllow: /private/open\n"
                 "Disallow: /*.zip$\nDisallow: /a*b*c\nDisallow:\n")
        for path, wanted in (("/", True), ("/private/x", False), ("/private/open.html", True), ("/x.zip", False), ("/x.zip?y", True), ("/a1b2c3", False),
                             ("/a1c", True)):
            with self.subTest(path):
                self.assertEqual(welcome(rules, path), wanted)
        self.assertFalse(welcome("User-agent: local-research-assistant\nDisallow: /\nUser-agent: *\nAllow: /", "/"))
        self.assertTrue(welcome("", "/"))
        begun = time.monotonic()
        welcome("User-agent: *\nDisallow: /" + "a*" * 2000 + "b", "/" + "a" * 5000)
        self.assertLess(time.monotonic() - begun, 1)


class PoorNetwork(unittest.TestCase):
    """The first packet of a connection is often lost in a home network, and the system repeats it only after a second and more."""

    def lose(self, count):
        """Connections of which the first `count` never hear anything."""
        lost, real = [], select.select

        class Lossy(socket.socket):
            def connect_ex(self, place):
                if len(lost) < count:
                    lost.append(self)
                    return errno.EWOULDBLOCK
                return super().connect_ex(place)

        def ready(read, write, failed, wait):
            rest = [each for each in write if each not in lost]
            if rest:
                return real(read, rest, rest, wait)
            time.sleep(wait)
            return [], [], []
        self.enterContext(mock.patch.object(socket, "socket", Lossy))
        self.enterContext(mock.patch.object(select, "select", ready))
        return lost

    def test_a_lost_packet_costs_little(self):
        with socket.create_server(("127.0.0.1", 0)) as server:
            lost, begun = self.lose(2), time.monotonic()
            with dial(["127.0.0.1"], server.getsockname()[1], 5, threading.Event(), every=0.05) as connection:
                self.assertEqual(connection.getpeername(), server.getsockname())
            self.assertLess(time.monotonic() - begun, 1)
            self.assertTrue(len(lost) == 2 and all(each.fileno() == -1 for each in lost))

    def test_silence_has_an_end(self):
        self.lose(100)
        begun = time.monotonic()
        with self.assertRaises(TimeoutError):
            dial(["127.0.0.1"], 9, 0.4, threading.Event(), every=0.05)
        self.assertLess(time.monotonic() - begun, 1)

    def test_a_name_that_is_not_found_in_time(self):
        """Where it led the last time is good enough for https, where the certificate shows who answers, and for nothing else."""
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        web, stop = Internet(), threading.Event()
        self.addCleanup(web.close)
        for name in ("x", "y", "z", "w"):
            web.put(f"a.example/{name}", TEXT)
        fetcher = web.fetcher(stop, pathlib.Path(folder.name))
        self.assertEqual(fetcher.get("https://a.example/x").status, "ok")
        fetcher.resolve = lambda *_: time.sleep(3) or ["93.184.216.34"]
        self.assertEqual(fetcher.get("https://a.example/y", seconds=2.5).status, "ok")
        self.assertIn(fetcher.get("http://a.example/z", seconds=1).status, ("timeout", "network_down"))
        fetcher.resolve = lambda *_: ["10.0.0.1"]
        self.assertEqual(fetcher.get("https://a.example/w").status, "refused_private")

    def test_others_get_little_time_once_something_was_found(self):
        slow = lambda: time.sleep(0.6) or ["late"]
        begun = time.monotonic()
        self.assertEqual(together([lambda: ["found"], slow], threading.Event(), 5, patience=0.1), [["found"], None])
        self.assertLess(time.monotonic() - begun, 0.5)
        self.assertEqual(together([lambda: [], slow], threading.Event(), 5, patience=0.1), [[], ["late"]])


class Reading(unittest.TestCase):
    def setUp(self):
        self.web, self.stop = Internet(), threading.Event()
        self.addCleanup(self.web.close)
        self.folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.folder.cleanup)
        self.fetcher = self.web.fetcher(self.stop)
        self.fetcher.pause = 0.05

    def test_a_page(self):
        self.web.put("a.example/x?q=1%202", TEXT, Set_Cookie="id=7", Last_Modified="Thu, 10 Dec 2026 18:31:34 GMT")
        got = self.fetcher.get("https://a.example/x?q=1%202#part")
        self.assertEqual((got.status, got.http, got.body.decode(), got.host), ("ok", 200, TEXT, "a.example"))
        self.fetcher.get("https://a.example/x?q=1%202")
        sent = self.web.asked[-1][1]
        self.assertTrue(sent["User-Agent"].startswith("local-research-assistant/"))
        self.assertNotIn("Cookie", sent)

    def test_private_networks_are_never_reached(self):
        for i, addresses in enumerate((["10.0.0.5"], ["93.184.216.34", "127.0.0.1"], ["64:ff9b::7f00:1"], ["::ffff:192.168.1.1"], ["fe80::1"])):
            self.web.names[f"inside{i}.example"] = addresses
            with self.subTest(addresses):
                self.assertEqual(self.fetcher.get(f"http://inside{i}.example/").status, "refused_private")
        self.assertEqual(self.web.asked, [])

    def test_a_redirect_is_checked_like_the_first_address(self):
        self.web.names["router.example"] = ["192.168.1.1"]
        self.web.names["127.0.0.1"] = ["127.0.0.1"]
        for place, wanted in (("http://127.0.0.1/admin", "refused_private"), ("http://router.example/", "refused_private"),
                              ("file:///C:/secret.txt", "unsupported"), ("http://a.example:8080/", "unsupported"), ("/next", "ok"),
                              ("https://b.example/new", "ok"), ("/around", "unsupported")):
            self.web.put("a.example/old", status=302, Location=place)
            self.web.put("a.example/next", TEXT)
            self.web.put("b.example/new", TEXT)
            self.web.put("a.example/around", status=301, Location="/around")
            self.web.asked.clear()
            with self.subTest(place):
                self.assertEqual(self.fetcher.get("http://a.example/old").status, wanted)
                if wanted == "refused_private":
                    self.assertEqual(self.web.seen(), ["a.example/old"])

    def test_addresses_that_are_not_read(self):
        for url in ("file:///etc/passwd", "ftp://a.example/", "http://me:secret@a.example/", "https://a.example:9200/", "http://", "javascript:alert(1)",
                    "http://[broken/"):
            with self.subTest(url):
                self.assertEqual(self.fetcher.get(url).status, "unsupported")
        self.assertEqual(self.web.asked, [])

    def test_packed_pages(self):
        self.web.put("a.example/small", gzip.compress(TEXT.encode()), Content_Encoding="gzip")
        self.assertEqual(self.fetcher.get("http://a.example/small").body.decode(), TEXT)
        self.web.put("a.example/br", b"\x0b", Content_Encoding="br")
        self.assertEqual(self.fetcher.get("http://a.example/br").status, "unsupported")
        self.web.put("a.example/broken", gzip.compress(TEXT.encode())[:-20][10:], Content_Encoding="gzip")
        self.assertEqual(self.fetcher.get("http://a.example/broken").status, "parse_failed")

    def test_a_packed_bomb_is_not_unfolded(self):
        pack = zlib.compressobj(9, zlib.DEFLATED, 31)
        bomb = b"".join(pack.compress(b" " * 1_000_000) for _ in range(300)) + pack.flush()
        self.web.put("a.example/bomb", bomb, Content_Encoding="gzip")
        begun = time.monotonic()
        got = self.fetcher.get("http://a.example/bomb")
        self.assertEqual((got.cut, len(got.body)), (True, fetch.PAGE))
        self.assertLess(time.monotonic() - begun, 3)
        self.web.put("a.example/bomb.json", bomb, kind="application/json", Content_Encoding="gzip")
        self.assertEqual(self.fetcher.get("http://a.example/bomb.json").status, "too_large_truncated")

    def drip(self, handler):
        """One letter now and then, so that no single wait is ever long."""
        handler.send_response(200)
        handler.send_header("Content-Length", "100000")
        handler.end_headers()
        for _ in range(200):
            handler.wfile.write(b"x")
            handler.wfile.flush()
            time.sleep(0.05)

    def test_a_slow_page_has_a_total_time(self):
        self.web.pages["a.example/slow"] = self.drip
        begun = time.monotonic()
        self.assertEqual(self.fetcher.get("http://a.example/slow", seconds=0.8).status, "timeout")
        self.assertLess(time.monotonic() - begun, 1.6)

    def test_the_owner_stops_a_slow_page(self):
        self.web.pages["a.example/slow"] = self.drip
        threading.Timer(0.3, self.stop.set).start()
        begun = time.monotonic()
        with self.assertRaises(Stopped):
            self.fetcher.get("http://a.example/slow")
        self.assertLess(time.monotonic() - begun, 0.8)

    def test_asked_too_often(self):
        put = self.web.put
        self.web.pages["a.example/soon"] = [put("", status=429, Retry_After="1"), put("", TEXT)]
        self.assertEqual(self.fetcher.get("http://a.example/soon").status, "ok")
        put("a.example/later", "Daily Limit Exceeded", status=429, Retry_After="3600")
        self.web.asked.clear()
        got = self.fetcher.get("http://a.example/later")
        self.assertEqual((got.status, got.wait, self.web.seen()), ("rate_limited", 3600, ["a.example/later"]))
        put("a.example/quota", status=403, X_RateLimit_Remaining="0", X_RateLimit_Reset=str(int(time.time()) + 500))
        self.assertEqual(self.fetcher.get("http://a.example/quota").status, "rate_limited")
        put("a.example/no", status=403)
        self.assertEqual(self.fetcher.get("http://a.example/no").status, "blocked")

    def test_faults_are_tried_once_more(self):
        put = self.web.put
        self.web.pages["a.example/moody"] = [put("", status=502), put("", TEXT)]
        self.assertEqual(self.fetcher.get("http://a.example/moody").status, "ok")
        put("a.example/down", status=500)
        self.web.asked.clear()
        self.assertEqual(self.fetcher.get("http://a.example/down").status, "server_error")
        self.assertEqual(len(self.web.seen()), 2)
        self.web.names["gone.example"] = []
        self.assertEqual(self.fetcher.get("http://gone.example/").status, "network_down")

    def test_a_transfer_that_breaks_off(self):
        def cut(handler):
            handler.send_response(200)
            handler.send_header("Content-Length", "5000")
            handler.end_headers()
            handler.wfile.write(b"only this")
            handler.close_connection = True
        self.web.pages["a.example/cut"] = cut
        self.assertEqual(self.fetcher.get("http://a.example/cut").status, "network_down")

    def test_sites_that_do_not_want_programs(self):
        self.web.put("a.example/robots.txt", "User-agent: *\nDisallow: /search", kind="text/plain")
        self.web.put("a.example/search?q=x", TEXT)
        self.assertEqual(self.fetcher.get("http://a.example/search?q=x").status, "blocked")
        self.assertEqual(self.web.seen(), [])
        self.assertEqual(self.fetcher.get("http://a.example/search?q=x", robots=False).status, "ok")
        # Without rules everything may be read. With rules that cannot be fetched, nothing may.
        self.web.put("b.example/", TEXT)
        self.assertEqual(self.fetcher.get("http://b.example/").status, "ok")
        self.web.put("c.example/", TEXT)
        self.web.put("c.example/robots.txt", status=503)
        self.assertEqual(self.fetcher.get("http://c.example/").status, "server_error")

    def test_kept_pages(self):
        fetcher = self.web.fetcher(self.stop, pathlib.Path(self.folder.name))
        self.web.put("a.example/x", TEXT, ETag='"7"')
        fetcher.get("http://a.example/x")
        self.web.asked.clear()
        self.assertEqual(fetcher.get("http://a.example/x").body.decode(), TEXT)
        self.assertEqual(self.web.seen(), [])
        self.web.put("a.example/x", status=304)
        again = fetcher.get("http://a.example/x", age=0)
        self.assertEqual((again.status, again.body.decode()), ("ok", TEXT))
        self.assertEqual(self.web.asked[-1][1].get("If-None-Match"), '"7"')

    def test_only_this_computer_counts_as_the_owners(self):
        self.web.names.update({"localhost": ["127.0.0.1"], "far.example": ["93.184.216.34"]})
        self.web.put("localhost:8888/search", "{}", kind="application/json")
        self.assertEqual(self.fetcher.get("http://localhost:8888/search", own=True, robots=False).status, "ok")
        self.assertEqual(self.fetcher.get("http://far.example/", own=True).status, "refused_private")
        self.assertEqual(self.fetcher.get("http://localhost/").status, "refused_private")


def said(text):
    return page.html(text).text


class Pages(unittest.TestCase):
    LONG = f"<p>{TEXT * 3}</p>"

    def test_nothing_is_swallowed(self):
        """Each of these came out empty or without its headline in the old reader."""
        for name, text in (("everything in a form", f"<body><form action=/><input>{self.LONG}</form>"),
                           ("a menu that never ends", f"<body><nav><a href=/a>Home</a><a href=/b>News</a>{self.LONG}"),
                           ("no end tags", f"<title>x</title><ul><li>One<li>Two</ul><p>First<p>{TEXT * 3}"),
                           ("a table for the layout", f"<table><tr><td><a href=/>Home</a></td><td>{self.LONG}</td></tr></table>")):
            with self.subTest(name):
                self.assertIn("built by the town in 1932", said(text))
        text = said(f"<article><header><h1>Bridge opens</h1><time datetime=2026-12-01>1 Dec</time></header>{self.LONG}</article>")
        self.assertIn("# Bridge opens", text)

    def test_menus_and_scripts_are_left_out(self):
        text = said(f"<head><title>Bridge</title></head><header><a href=/>Shop</a></header><nav><a href=/a>Contact us</a></nav><main>{self.LONG}</main>"
                    "<script>var x = 'hidden words'</script><div style='display:none'>secret line</div><footer><a href=/i>Imprint</a></footer>")
        for word in ("Shop", "Contact", "hidden words", "secret line", "Imprint"):
            self.assertNotIn(word, text)

    def test_structure_is_kept(self):
        text = said(f"<main>{self.LONG}<h2>Steps</h2><ol><li>Open it<li>Close it</ol><pre>if x:\n    y = 1</pre><p>10<sup>6</sup> cars"
                    "<sup><a href=#n1>[1]</a></sup></p><table><tr><th>City</th><th>People</th></tr><tr><td>Lima</td><td>10</td></tr></table>"
                    "<dl><dt>Height<dd>330 m</dl></main>")
        for line in ("## Steps", "- Open it", "```\nif x:\n    y = 1\n```", "10^6 cars\n", "City: Lima | People: 10", "Height: 330 m"):
            self.assertIn(line, text + "\n")

    def test_title_and_dates(self):
        got = page.html("<head><title>The bridge</title><meta property=article:modified_time content=2026-12-03T10:00:00Z>"
                        '<script type=application/ld+json>{"@graph":[{"datePublished":"2024-05-06"}]}</script></head>'
                        "<svg><title>icon</title></svg>" + self.LONG)
        self.assertEqual((got.title, got.published, got.modified), ("The bridge", "2024-05-06", "2026-12-03"))
        self.assertEqual(page.html(self.LONG, "Thu, 10 Dec 2020 18:31:34 GMT").date, "2020-12-10")
        self.assertEqual(page.html(self.LONG, time.strftime("%a, %d %b %Y %H:%M:%S GMT", time.gmtime())).date, "")
        self.assertEqual(page.day("2199-01-01"), "")

    def test_pages_without_their_text(self):
        for name, text, wanted in (
                ("made by a script", "<body><div id=root></div><script src=app.js></script>", "needs_javascript"),
                ("a check for robots", "<title>Just a moment...</title><p>Verify you are human</p>", "blocked"),
                ("a bot page with status 200", "<p>The search engine is currently barraged by queries from bots.</p>", "blocked"),
                ("not found with status 200", "<title>404 Not Found</title><h1>Not Found</h1>", "not_found"), ("nothing", "<body></body>", "empty")):
            with self.subTest(name):
                self.assertEqual(page.html(text).status, wanted)

    def test_letters(self):
        text = "El niño comió piñas – “ricas” – en la montaña. "
        old = text.encode("cp1252")
        for name, body, kind in (("utf-8 against its header", text.encode(), "text/html; charset=iso-8859-1"),
                                 ("header", old, "text/html; charset=windows-1252"), ("latin1 means cp1252 on the web", old, "text/html; charset=ISO-8859-1"),
                                 ("no word about it", old, "text/html"), ("a made-up name", old, "text/html; charset=nonsense"),
                                 ("meta", b"<meta charset=windows-1252>" + old, "text/html"), ("utf-16", text.encode("utf-16"), "text/html")):
            with self.subTest(name):
                self.assertTrue(page.decode(body, kind)[0].endswith(text))
        self.assertEqual(page.decode("ñ".encode()[:1], "", cut=True), ("", 0.0))
        broken = page.read(fetch.Fetched("http://a.example/", kind="text/plain; charset=utf-8", body=b"\x81\x8d\x8f\x90\x9d" * 50), threading.Event())
        self.assertEqual(broken.status, "parse_failed")

    def test_other_kinds(self):
        got = lambda body, kind: page.read(fetch.Fetched("http://a.example/x", body=body, kind=kind), threading.Event())
        self.assertEqual(got(b"\x89PNG\r\n\x1a\n\0\0\0", "image/png").status, "unsupported")
        self.assertEqual(got(b"{broken", "application/json").status, "parse_failed")
        self.assertIn("built by the town", got(TEXT.encode(), "text/plain").text)

    def test_plain_text_is_put_together_again(self):
        text = page.flow("Title of it\n===========\n\nThis line was only broken because the screen of those days was not any\nwider than eighty "
                         "letters, and so everybody pressed the return key at\nthe end.\n\n- one\n- two\n\nCONTENTS\nOne . . . . . . . . . . 4\n")
        self.assertIn("# Title of it", text)
        self.assertIn("was not any wider than eighty letters, and so everybody pressed the return key at the end.", text)
        self.assertIn("- one\n- two", text)
        self.assertNotIn(". . .", text)


def make_pdf(content):
    """The smallest PDF with one page; `content` is what is drawn on it."""
    objects = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
               b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
               b"<</Length %d>>stream\n%s\nendstream" % (len(content), content), b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    out, places = b"%PDF-1.4\n", []
    for number, each in enumerate(objects, 1):
        places.append(len(out))
        out += b"%d 0 obj%s endobj\n" % (number, each)
    table = b"".join(b"%010d 00000 n \n" % place for place in places)
    return out + b"xref\n0 6\n0000000000 65535 f \n" + table + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % len(out)


class Documents(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.stop = pathlib.Path(folder.name), threading.Event()

    def open(self, name, body):
        (self.folder / name).write_bytes(body)
        return page.open_file(self.folder / name, self.stop)

    def test_a_very_long_text(self):
        """One paragraph of many thousand lines."""
        started = time.monotonic()
        got = self.open("chat.txt", b"\n".join([b"this is a line of a chat that was exported, and so there is no blank line in it"] * 25_000))
        self.assertEqual((got.cut, got.text.count("exported"), got.text.count("\n")), (False, 25_000, 0))
        self.assertLess(time.monotonic() - started, 4)

    def test_of_a_text_without_end_the_beginning_is_read(self):
        path = self.folder / "log.txt"
        path.write_text("año nuevo\n" * 100, encoding="utf-8", newline="\n")
        got = page.open_file(path, self.stop, 13)       # in the middle of the second “ñ”
        self.assertEqual((got.cut, got.text.split()), (True, ["año", "nuevo", "a"]))
        self.assertFalse(page.open_file(path, self.stop).cut)

    def test_pdf(self):
        try:
            got = self.open("contract.pdf", make_pdf(b"BT /F1 12 Tf 72 700 Td (The notice period of this contract is 60 days.) Tj ET"))
        except Failed as error:
            self.skipTest(str(error))
        self.assertIn("The notice period of this contract is 60 days.", got.text)
        with self.assertRaises(Failed) as failure:
            with mock.patch("air.scans.read", lambda *_, **__: Scan()):         # the reader of pictures finds no word, either
                self.open("scan.pdf", make_pdf(b"0 0 100 100 re f"))
        self.assertEqual(failure.exception.status, "scanned_pdf")

    def test_the_other_reader_of_pdf(self):
        if not page.importlib.util.find_spec("pypdf"):
            self.skipTest("pypdf is not installed")
        known, page.pdftotext = page.pdftotext, lambda: ""
        self.addCleanup(setattr, page, "pdftotext", known)
        contract = make_pdf(b"BT /F1 12 Tf 72 700 Td (The notice period of this contract is 60 days.) Tj ET")
        self.assertIn("60 days", self.open("contract.pdf", contract).text)
        with self.assertRaises(Failed):
            self.open("broken.pdf", b"%PDF-1.4 nothing")

    def test_word(self):
        space = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        row = "".join(f"<w:tc><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:tc>" for text in ("Deposit", "900 euros"))
        with zipfile.ZipFile(self.folder / "letter.docx", "w") as archive:
            archive.writestr("word/document.xml", (
                f'<w:document xmlns:w="{space}"><w:body><w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Rent</w:t></w:r></w:p>'
                f"<w:p><w:r><w:t>Paid on </w:t></w:r><w:r><w:t>the first.</w:t></w:r></w:p><w:tbl><w:tr>{row}</w:tr></w:tbl></w:body></w:document>"))
        self.assertEqual(page.open_file(self.folder / "letter.docx", self.stop).text, "# Rent\nPaid on the first.\nDeposit | 900 euros")
        with self.assertRaises(Failed):
            self.open("broken.docx", b"PK nothing")


if __name__ == "__main__":
    unittest.main()
