"""The window's server, and the pages: that they are complete, count like the engine, and never let a model write a tag."""
import contextlib
import http.client
import http.server
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import time
import unittest
from unittest import mock

from pretend import Case, Ollama
from lal import door, engine, here, jobs, server, talks

WEB = server.WEB
HERE = Path(__file__).parent


class Server(Case):
    def setUp(self):
        super().setUp()
        self.server = server.Server()
        threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def ask(self, method, path, what=None, **headers):
        link = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        self.addCleanup(link.close)
        link.request(method, path, None if what is None else json.dumps({"what": what}), headers)
        got = link.getresponse()
        return got.status, got.read(), got.headers

    def key(self):
        return {"X-LAL": self.server.key}

    def test_the_page_and_all_its_parts_are_there(self):
        code, page, headers = self.ask("GET", "/")
        self.assertEqual(code, 200)
        self.assertIn("default-src 'self'", headers["Content-Security-Policy"])
        for name in re.findall(r'(?:src|href)="([^"]+)"', page.decode()) + re.findall(r"url\(([\w-]+\.woff2)\)", (WEB / "look.css").read_text("utf-8")):
            self.assertEqual(self.ask("GET", "/" + name)[0], 200, name)

    def test_nothing_else_on_the_disk_is_served(self):
        for path in ("/../door.py", "/..%2fdoor.py", "/server.py", "//etc/passwd", "/C:/Windows/win.ini"):
            self.assertEqual(self.ask("GET", path)[0], 404, path)

    def test_other_pages_in_the_browser_get_nothing(self):
        self.assertEqual(self.ask("POST", "/door/start", "")[0], 403)
        self.assertEqual(self.ask("POST", "/door/start", "", **{"X-LAL": "wrong"})[0], 403)
        self.assertEqual(self.ask("POST", "/flow/chat", {"text": "hi"}, **{"X-LAL": "wrong"})[0], 403)
        self.assertEqual(self.ask("POST", "/door/start", "", Host="evil.example", **self.key())[0], 403)
        self.assertEqual(self.ask("GET", "/", Host="evil.example")[0], 404)
        self.assertEqual(json.loads(self.ask("POST", "/door/start", "", **self.key())[1])["answer"]["using"], "small")

    def test_an_answer_comes_in_lines(self):
        lines = [json.loads(line) for line in self.ask("POST", "/flow/chat", {"text": "one two"}, **self.key())[1].splitlines()]
        self.assertEqual("".join(one.get("say", "") for one in lines), "one two ")
        self.assertIn("end", lines[-1])
        self.assertIn("nothing to answer", json.loads(self.ask("POST", "/flow/chat", {"text": ""}, **self.key())[1])["trouble"])

    def test_a_window_that_goes_away_stops_the_model(self):
        link = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        link.request("POST", "/flow/chat", json.dumps({"what": {"text": "forever"}}), self.key())
        got = link.getresponse()
        id_ = json.loads(got.readline())["talk"]
        got.close()
        link.close()
        self.assertTrue(Ollama.cut.wait(8), "the model went on writing")
        self.until(lambda: talks.load(id_)["said"][-1].get("stopped"))

    def test_a_window_that_goes_away_while_the_model_is_loaded(self):
        link = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        link.request("POST", "/flow/chat", json.dumps({"what": {"text": "loading"}}), self.key())
        with link.getresponse() as got:
            got.readline()
        link.close()
        self.assertTrue(Ollama.cut.wait(4), "the model is loaded for nobody")
        self.until(lambda: not door.TURNS)

    def test_two_answers_at_the_same_time(self):
        texts = [f"{n} " + "word " * 100 for n in range(6)]
        got = {}

        def one(text):
            lines = [json.loads(line) for line in self.ask("POST", "/flow/chat", {"text": text}, **self.key())[1].splitlines()]
            got[text] = "".join(line.get("say", "") for line in lines).strip() or lines
        all_of_them = [threading.Thread(target=one, args=(text,)) for text in texts]
        for thread in all_of_them:
            thread.start()
        for thread in all_of_them:
            thread.join(20)
        for text in texts:
            self.assertEqual(got[text], text.strip())

    def test_a_flaw_of_ours_is_an_answer_and_not_the_end(self):
        with mock.patch.dict(door.DOES, {"start": mock.Mock(side_effect=RuntimeError("secret"))}), mock.patch.dict(door.FLOWS, {"chat": mock.Mock(side_effect=OSError("secret"))}):
            for path, what in (("/door/start", ""), ("/flow/chat", {})):
                code, said, _ = self.ask("POST", path, what, **self.key())
                self.assertEqual((code, json.loads(said)), (200, {"trouble": f"Something went wrong inside LAL ({'RuntimeError' if 'door' in path else 'OSError'})."}))

    def test_half_a_letter(self):
        link = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        self.addCleanup(link.close)
        link.request("POST", "/door/use", '{"what": "\\ud83d"}', self.key())
        self.assertIn("is not on this computer", json.loads(link.getresponse().read())["trouble"])

    def test_too_much_at_once(self):
        """The answer has to arrive although nobody wants the rest of the question; and a stranger cannot make LAL keep anything."""
        with mock.patch.object(server, "MOST", 1 << 20):
            code, said, _ = self.ask("POST", "/door/start", "x" * (3 << 20), **self.key())
            self.assertEqual(code, 400)
            self.assertIn("too much", json.loads(said)["trouble"])
        read = []
        handler = mock.Mock(headers={"Content-Length": str(1 << 40)}, rfile=mock.Mock(read=lambda size: read.append(size) or b"x" * size))
        self.assertIsNone(server.Handler._body(handler, False))
        self.assertEqual((sum(read), max(read)), (1 << 20, 1 << 16))

    def test_errors_reveal_nothing(self):
        for method, path in (("PUT", "/"), ("OPTIONS", "/door/start"), ("GET", "/none")):
            code, said, headers = self.ask(method, path)
            self.assertGreaterEqual(code, 400)
            self.assertNotRegex(f"{said} {headers}", r"(?i)python|traceback|[A-Z]:\\\\")
        self.assertEqual(self.ask("GET", "/")[2]["Cross-Origin-Resource-Policy"], "same-origin")
        self.assertEqual(self.ask("POST", "/other/start", "", **self.key())[0], 404)

    def test_a_connection_that_is_cut_is_no_news_for_the_terminal(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), mock.patch.object(server.Handler, "do_GET", side_effect=ConnectionResetError):
            with contextlib.suppress(http.client.HTTPException, OSError):
                self.ask("GET", "/")
        self.assertEqual(err.getvalue(), "")

    def test_the_dark_look_is_in_the_page_itself(self):
        self.assertNotIn(b"data-dark", self.ask("GET", "/")[1])
        self.ask("POST", "/door/set", {"name": "dark", "value": True}, **self.key())
        self.assertIn(b"<html data-dark", self.ask("GET", "/")[1])

    def test_broken_questions(self):
        for body in ("{", "[]", "5"):
            link = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
            link.request("POST", "/door/start", body, self.key())
            self.assertEqual(link.getresponse().status, 400, body)
            link.close()


class Life(Case):
    def test_it_ends_after_the_window_and_a_second_start_uses_the_first(self):
        shown = []
        run = threading.Thread(target=server.run, args=(shown.append, 1.2))
        with mock.patch("builtins.print"):
            run.start()
            self.until(lambda: (self.home / "open.json").exists() and shown)
            server.run(shown.append, 1.2)
            self.assertEqual(len(shown), 2)
            self.assertEqual(shown[0], shown[1])
            run.join(8)
        self.assertFalse(run.is_alive(), "it stays although no window speaks up")
        self.assertFalse((self.home / "open.json").exists())

    def stand_in(self, said):
        """Another program that got the port of a LAL that ended, and answers everything with `said`. Returns its port."""
        class Other(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_POST(self):  # noqa: N802
                self.rfile.read(int(self.headers["Content-Length"]))
                self.wfile.write(said)
        other = http.server.HTTPServer(("127.0.0.1", 0), Other)
        threading.Thread(target=other.serve_forever, args=(.02,), daemon=True).start()
        self.addCleanup(other.server_close)
        self.addCleanup(other.shutdown)
        return other.server_port

    def test_an_old_address_is_not_taken_for_a_lal_that_runs(self):
        ports = [self.stand_in(b"HTTP/1.0 200 OK\r\n\r\n" + said) for said in (b"{}", b"<html>", b"[]")] + [self.stand_in(b"\0\0\0"), 9, 99999]
        for text in [json.dumps({"address": f"http://127.0.0.1:{port}/#key"}) for port in ports] + ["", "[]", "5", '{"address": 5}', '{"address": "http://evil.example/#k"}']:
            (self.home / "open.json").write_text(text)
            self.assertEqual(server._open_already(), "", text)

    def test_a_second_start_while_the_first_one_ends(self):
        with server.Server() as first:
            threading.Thread(target=first.serve_forever, args=(.02,), daemon=True).start()
            here.write(self.home / "open.json", {"address": first.address})
            self.assertTrue(first.wanted(5))
            self.assertEqual(server._open_already(), first.address)
            self.assertFalse(first.wanted(0))
            self.assertEqual(server._open_already(), "", "a window would open on a LAL that is gone a moment later")
            self.assertFalse(first.wanted(5), "it has ended and cannot come back")
            first.shutdown()

    def test_a_lal_that_ends_leaves_the_address_of_a_newer_one(self):
        with mock.patch("builtins.print"):
            server.run(lambda _: here.write(self.home / "open.json", {"address": "a newer one"}), .1)
        self.assertEqual(json.loads((self.home / "open.json").read_text())["address"], "a newer one")

    def test_two_quick_clicks_make_one_lal(self):
        shown = []
        with mock.patch("builtins.print"):
            both = [threading.Thread(target=server.run, args=(shown.append, .8)) for _ in range(2)]
            for run in both:
                run.start()
            for run in both:
                run.join(8)
        self.assertEqual((len(shown), len(set(shown))), (2, 1), shown)

    def test_a_full_disk_is_no_reason_not_to_open(self):
        shown, said = [], io.StringIO()
        with mock.patch.object(os, "fsync", side_effect=OSError(28, "No space left on device")), contextlib.redirect_stdout(said):
            self.assertEqual(server.run(shown.append, .1), 0)
        self.assertEqual(len(shown), 1)
        self.assertIn("No space left", said.getvalue())

    def test_a_sleep_of_the_computer_is_not_the_end(self):
        clock, real = [0.0], time.monotonic

        def sleep(_):
            clock[0] += 1 if naps else 8 * 3600
            naps.append(clock[0])
        naps = []
        with server.Server() as server_, mock.patch.object(server.time, "monotonic", lambda: real() + clock[0]), mock.patch.object(server.time, "sleep", sleep), \
                mock.patch.object(server, "Server", lambda: server_), mock.patch("builtins.print"), mock.patch.object(server, "_get_ready"):
            server.run(lambda _: None)
        self.assertGreater(len(naps), 170, "it ended right after the computer woke up")

    def test_the_browser_of_linux_and_none_at_all(self):
        with mock.patch.object(sys, "platform", "linux"), mock.patch.object(server.shutil, "which", lambda name: f"/usr/bin/{name}" if name == "google-chrome-stable" else None), \
                mock.patch.object(here, "launch") as launch:
            server.show("http://127.0.0.1:1/#k")
        self.assertEqual(launch.call_args[0][0][:2], ["/usr/bin/google-chrome-stable", "--app=http://127.0.0.1:1/#k"])
        said = io.StringIO()
        with mock.patch.object(server, "browser", lambda: "gone.exe"), mock.patch.object(here, "launch", side_effect=here.Trouble("gone")), \
                mock.patch.object(server.webbrowser, "open", lambda _: False), contextlib.redirect_stdout(said):
            server.show("http://127.0.0.1:1/#k")
        self.assertIn("http://127.0.0.1:1/#k", said.getvalue())

    def test_it_stays_while_a_window_holds_the_line(self):
        shown = []
        with mock.patch("builtins.print"), mock.patch.object(server, "LINE", .1):
            run = threading.Thread(target=server.run, args=(shown.append, .5))
            run.start()
            self.until(lambda: shown)
            port, key = re.search(r":(\d+)/#(.+)", shown[0]).groups()
            line = http.client.HTTPConnection("127.0.0.1", int(port), timeout=5)
            line.request("POST", "/flow/line", "{}", {"X-LAL": key})
            time.sleep(1.5)                         # a window that sleeps says nothing, but its line is open
            self.assertTrue(run.is_alive())
            line.close()
            run.join(8)
        self.assertFalse(run.is_alive(), "it stays although the window was closed")

    def test_it_stays_while_something_is_fetched(self):
        with mock.patch("builtins.print"):
            run = threading.Thread(target=server.run, args=(lambda _: door.ask("get", "slow"), .3))
            run.start()
            time.sleep(1)
            self.assertTrue(run.is_alive())
            jobs.JOBS.stop("slow")
            run.join(8)
        self.assertFalse(run.is_alive())


class Pages(unittest.TestCase):
    def text(self, name):
        return (WEB / name).read_text("utf-8")

    @unittest.skipUnless(shutil.which("node"), "needs Node")
    def test_window_and_engine_count_the_same(self):
        some = [{"id": f"{size}", "size": size, "broken": broken, "have": True, **more} for size in (.5, 2.5, 5.9, 6.4, 8.3, 12)
                for more in ({}, {"talk": 32, "longest": 262}, {"talk": 160, "longest": 40}) for broken in (False, True)]
        code = self.text("door.js").split("// ---- the owner's tests")[0] + f"""
            Door.settings.length = 64; Door.computers.here = {{ room: 16, share: .6 }};
            console.log(JSON.stringify({json.dumps(some)}.map(m => [needs(m).toFixed(6), fits(m)[0].toLowerCase()])))"""
        said = subprocess.run(["node", "-"], input=code, capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(said.returncode, 0, said.stderr)
        with mock.patch.object(here, "settings", lambda: {"length": 64, "share": 60, "using": ""}):
            self.assertEqual(json.loads(said.stdout), [[f"{engine.needs(m):.6f}", engine.fits(m, 16)] for m in some])
        self.assertEqual({word for _, word in json.loads(said.stdout)}, {"fits", "tight", "too big", "damaged"}, "the examples do not reach every answer")

    def test_the_window_asks_only_for_what_lal_can_do(self):
        code = "\n".join(p.read_text("utf-8") for p in WEB.glob("*.js"))
        asked = set(re.findall(r'\bask\("([\w-]+)"', code)) | set(re.findall(r'Jobs\.start\("([\w-]+)"', code))
        self.assertEqual(asked - set(door.DOES) - {"alive"}, set())
        self.assertEqual(set(re.findall(r'\bflow\("([\w-]+)"', code)) - set(door.FLOWS), {"line"})
        pretend = (HERE / "window/pretend.js").read_text("utf-8")
        self.assertEqual({name for name in asked if not re.search(rf'(?<![\w-])"?{name}"?(?:\(|:)', pretend)} - {"alive"}, set(), "the drawing does not know")

    def test_every_press_does_something(self):
        code = "\n".join(p.read_text("utf-8") for p in WEB.glob("*.js"))
        known = set(re.findall(r'^  (?:async )?"?([\w-]+)"?(?:\(|: )', code, re.M))
        self.assertEqual(set(re.findall(r'data-do="([\w-]+)"', code)) - known, set())

    def test_settings_offer_what_is_allowed(self):
        code = self.text("settings.js") + self.text("models.js") + self.text("parts.js")
        for name in here.ALLOWED["letters"]:
            self.assertIn(f'"{name}"', code)
            self.assertIn(f"[data-letters={name}]", self.text("look.css"))

    @unittest.skipUnless(shutil.which("node"), "needs Node")
    def test_other_work_does_not_draw_the_page_of_air_again(self):
        code = '''const DO = {}, App = { place: "air", draw() { drawn++ } }, Jobs = { show: {}, of: id => job && job.id === id ? job : undefined }, tell = f => f, bar = { style: {} };
            let drawn = 0, job = null, now = null; const $ = name => name === "#now" ? now : bar, said = [];''' + self.text("air.js") + '''
            job = { id: "bench" }; for (let i = 0; i < 9; i++) Jobs.show.air(i === 8); said.push(drawn);         // a test runs and ends
            job = { id: "air", all: 4, done: 1, say: "Downloading" }; Jobs.show.air(false); said.push(drawn);      // Air begins to be installed
            now = {}; for (let i = 0; i < 9; i++) Jobs.show.air(false); said.push(drawn, bar.style.width, now.textContent);
            job = null; Jobs.show.air(true); said.push(drawn); console.log(JSON.stringify(said))'''
        said = subprocess.run(["node", "-"], input=code, capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(said.returncode, 0, said.stderr)
        self.assertEqual(json.loads(said.stdout), [0, 1, 1, "25%", "Downloading", 2])

    @unittest.skipUnless(shutil.which("node"), "needs Node")
    def test_answers_of_a_model_become_pages_without_its_tags(self):
        cases = {"<img src=x onerror=alert(1)>": "&lt;img", "[x](javascript:alert(1))": "[x](javascript", "[a](https://b.c/\"onmouseover=\"alert)": "&quot;", "```\"><script>\n</code><b>\n```": "&lt;/code&gt;&lt;b&gt;",
                 "**bold** and `a*b*c`": "<b>bold</b> and <code>a*b*c</code>", "1. one\n2. two\n   - deep": "<li>two<ul><li>deep</li></ul></li>", "| a | b |\n|---|---|\n| 1 | <i> |": "<td>&lt;i&gt;</td>",
                 "snake_case_name": "<p>snake_case_name</p>", "2 * 3 * 4": "<p>2 * 3 * 4</p>", "see https://a.b/c.": 'href="https://a.b/c"', "```python\nprint(1)": "print(1)",
                 "http://a.b/[x](http://c.d/data-do='forget'/style='position:fixed')": 'http://a.b/</a>', "http://a.b/`c`": "<code>c</code>",
                 "https://a.b/[docs](https://a.b/manual)": '<a href="https://a.b/manual"', "[x](http://a.b/`c`)": "<code>c</code>"}
        code = self.text("parts.js").split("const wait")[0] + self.text("mark.js") + f"\nconst cases = {json.dumps(list(cases))}; console.log(JSON.stringify(cases.map(c => Mark.blocks(c).join(''))))"
        said = subprocess.run(["node", "-"], input="const document = {};\n" + code, capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(said.returncode, 0, said.stderr)
        for (text, part), html in zip(cases.items(), json.loads(said.stdout)):
            self.assertIn(part, html, text)
            self.assertNotRegex(html, r"<(?:script|img)", text)
            # every tag has exactly the attributes that LAL gives it
            for tag in re.findall(r"<(\w[^<>]*)>", html):
                self.assertRegex(tag, r'^(?:a href="[^"\s]+" target="_blank" rel="noreferrer noopener"|div class="(?:code|scroll)"|button class="quiet" data-do="copy-code"|td class="long"|\w+)$', text)
            self.assertNotIn("\0", html, text)


if __name__ == "__main__":
    unittest.main()
