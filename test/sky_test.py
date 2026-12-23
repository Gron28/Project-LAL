"""Deterministic Sky checks: no model, no network, and never the owner's display.

Run: python3 test/sky_test.py
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import base64
import json
import os
from pathlib import Path
import queue
import socket
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

SOURCE = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SOURCE))
from sky import sandbox, web
from sky.display import Display, free_number
from sky.research import passages, rank, supported
from sky import session as sessions


ROOT = Path(__file__).resolve().parents[1]

class Folders(unittest.TestCase):
    def setUp(self):
        self.base = tempfile.TemporaryDirectory()
        self.work, self.home = Path(self.base.name, "work"), Path(self.base.name, "home")
        self.work.mkdir()
        self.home.mkdir()

    def tearDown(self):
        self.base.cleanup()


class Sandbox(Folders):
    def run_python(self, code, **options):
        (self.work / "t.py").write_text(code)
        return sandbox.run(["python3", "t.py"], self.work, self.home, **options)

    def test_personal_files_sockets_and_network_are_out_of_reach(self):
        code = f"""
import os, socket
print("home", os.path.exists({str(Path.home() / '.bashrc')!r}), "volumes", os.listdir("/mnt") if os.path.isdir("/mnt") else [])
print("session", os.path.exists("/run/user") and os.listdir("/run/user"), "x11", os.path.exists("/tmp/.X11-unix"))
for target in (("127.0.0.1", 11434), ("1.1.1.1", 443)):
    try:
        socket.create_connection(target, 2); print("CONNECTED", target)
    except OSError: print("no network")
try:
    open("/etc/lal-test", "w"); print("WROTE")
except OSError: print("read-only")
open("result.txt", "w").write("ok")
"""
        status, output = self.run_python(code)
        self.assertEqual(status, 0, output)
        self.assertIn("home False volumes []", output)
        self.assertIn("session False x11 False", output)
        self.assertNotIn("CONNECTED", output)
        self.assertNotIn("WROTE", output)
        self.assertEqual((self.work / "result.txt").read_text(), "ok")

    def test_other_processes_are_invisible(self):
        status, output = self.run_python("import os\nprint(sum(n.isdigit() for n in os.listdir('/proc')))")
        self.assertEqual(status, 0)
        self.assertLess(int(output), 6)

    def test_stop_and_time_limit_end_the_script(self):
        stop = threading.Event()
        threading.Timer(0.3, stop.set).start()
        started = time.monotonic()
        status, output = self.run_python("import time\nwhile True: time.sleep(1)", stop=stop)
        self.assertIsNone(status)
        self.assertLess(time.monotonic() - started, 1.5)
        status, output = self.run_python("while True: pass", timeout=1)
        self.assertIsNone(status)
        self.assertIn("stopped after 1 s", output)

    def test_the_host_never_follows_links_left_by_programs(self):
        secret = Path(self.base.name, "owner.txt")
        secret.write_text("owner")
        for name in ("out.txt", ".lal", "plain"):
            (self.work / name).symlink_to(secret if name == "out.txt" else secret.parent)
        sandbox.put(self.work, "out.txt", "new")
        sandbox.put(self.work, ".lal/your_code.py", "new")
        self.assertEqual((secret.read_text(), (self.work / "out.txt").read_text()), ("owner", "new"))
        self.assertFalse((secret.parent / "your_code.py").exists())
        with self.assertRaises(OSError):
            sandbox.put(self.work, "plain/owner.txt", "new")
        (self.work / "read.txt").symlink_to(secret)
        for name in ("read.txt", "../owner.txt", str(secret)):
            with self.assertRaises(OSError):
                sandbox.take(self.work, name)

    def test_even_online_programs_cannot_reach_local_services(self):
        with socket.socket(socket.AF_UNIX) as screen, socket.socket() as service:
            name = f"sky-test-{os.getpid()}"
            screen.bind("\0" + name)
            screen.listen()
            service.bind(("127.0.0.1", 0))
            service.listen()
            code = (f"import socket\nfor kind, place in ((socket.AF_UNIX, '\\0{name}'), "
                    f"(socket.AF_INET, ('127.0.0.1', {service.getsockname()[1]}))):\n"
                    "    try: socket.socket(kind).connect(place); print('REACHED')\n"
                    "    except PermissionError: print('refused')")
            for network in (True, False):
                status, output = sandbox.run(["python3", "-c", code], self.work, self.home, network=network, timeout=20)
                self.assertNotIn("REACHED", output)
                self.assertTrue(not network or output.split() == ["refused", "refused"], output)


class Research(unittest.TestCase):
    chosen = [{"text": "The bucket tips after 0.25 mm of rain [3] and sends one pulse."}]

    def check(self, text, quote, passage=1):
        return supported({"text": text, "quote": quote, "passage": passage}, self.chosen)

    def test_quotation_must_exist_and_numbers_must_match(self):
        self.assertTrue(self.check("It tips after 0.25 mm.", "tips after 0.25 mm of rain and sends"))
        self.assertFalse(self.check("It tips after 0.25 mm.", "tips after 0.25 mm of snow"))
        self.assertFalse(self.check("It tips after 0.52 mm.", "The bucket tips after 0.25 mm"))
        self.assertFalse(self.check("It tips.", "The bucket tips after", passage=2))
        self.assertFalse(self.check("It tips.", "bucket"))

    def test_late_facts_and_table_rows_survive_splitting(self):
        text = "\n".join(["Filler sentence about nothing. " * 30] * 20 + ["| Model B | 42 V |"])
        parts = passages(text)
        self.assertTrue(all(len(part) <= 1000 for part in parts))
        best = rank([{"title": "t", "text": part} for part in parts], "voltage of Model B")[0]
        self.assertIn("42 V", best["text"])

    def test_web_refuses_private_addresses(self):
        for address in ("http://127.0.0.1/", "http://localhost:11434/", "http://192.168.1.1/", "http://169.254.169.254/",
                        "http://[::1]/", "file:///etc/passwd", "http://user@example.com/", "http://0.0.0.0/"):
            with self.assertRaises(web.WebError, msg=address):
                web.fetch(address)


PROBE = """
import json, sys
sys.path.insert(0, {source!r})
from sky.screen import Screen, pump
screen = Screen(private=True)
def wait(title):
    for _ in range(60):
        if screen.focus(title): return True
        pump(0.1)
result = {{}}
if wait("Fixture"):
    pump(0.3)
    seen = screen.observe()
    named = {{e.name: e for e in seen.elements}}
    result["found"] = sorted(n for n in named if n)
    screen.click(*named["Press me"].centre); screen.settle()
    after = {{e.name: e for e in screen.observe().elements}}
    result["pressed"] = "Pressed" in after
    result["stale"] = screen.current(named["Press me"]) is None
    field = next(e for e in screen.observe().elements if e.role == "text")
    screen.click(*field.centre)
    for _ in screen.type("niño ¿ÁÑ€? 12*7"): pass
    screen.settle()
    result["typed"] = next(e for e in screen.observe().elements if e.role == "text").value
    result["windows"] = [w.get_name() for w in screen.windows()]
print(json.dumps(result))
"""
FIXTURE = """
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
window = Gtk.Window(title="Fixture"); box = Gtk.Box(orientation=1); window.add(box)
button = Gtk.Button(label="Press me"); button.connect("clicked", lambda b: b.set_label("Pressed"))
box.add(button); box.add(Gtk.Entry()); window.set_default_size(300, 200); window.show_all(); Gtk.main()
"""


class Spreadsheets(Folders):
    def test_changing_a_spreadsheet_keeps_formulas_and_other_cells(self):
        sandbox.put(self.work, "wrapper.py", (Path(__file__).resolve().parents[1] / "apps/python.py").read_bytes())
        for kind in ("ods", "xlsx"):
            with self.subTest(kind):
                sandbox.put(self.work, "code.py", f"""
name = 'b.{kind}'
write_table(name, [{{'Item': 'Seeds', 'Cost': 120, 'Tax': 0}}, {{'Item': 'Diesel', 'Cost': 275, 'Tax': 0}}])
rows = read_table(name)
rows[0]['Tax'], rows[1]['Tax'] = '=B2*0.1', '=B3*0.1'
write_table(name, rows)
rows = read_table(name)
rows[0]['Cost'] = 200
rows.append({{'Item': 'Total', 'Cost': '=SUM(B2,B3)', 'Note': 'ñ'}})
write_table(name, rows)
for row in read_table(name):
    print(list(row.values()))
""")
                status, output = sandbox.run(["python3", "wrapper.py"], self.work, self.home, timeout=90,
                                             env={"LAL_CODE": "code.py", "LAL_DOCUMENT": "", "LAL_PREVIEW": ""})
                self.assertEqual(status, 0, output)
                self.assertIn("['Seeds', 200, 20, '']", output, "the tax formula must survive and follow the new cost")
                self.assertIn("['Total', 475, '', 'ñ']", output)


class PrivateDesktop(Folders):
    def test_free_number_avoids_every_kind_of_used_display(self):
        for _ in range(20):
            number = free_number()
            self.assertGreaterEqual(number, 200)
            self.assertFalse(os.path.exists(f"/tmp/.X11-unix/X{number}"))

    def test_controls_input_and_isolation(self):
        owner = os.environ.get("DISPLAY", "")
        socket_path = "/tmp/.X11-unix/X" + owner.lstrip(":").split(".")[0]
        before = os.stat(socket_path).st_ino if owner and os.path.exists(socket_path) else None
        (self.work / "fixture.py").write_text(FIXTURE)
        display = Display(self.work, self.home)
        try:
            self.assertNotEqual(display.env["DISPLAY"], owner)
            display.launch(["python3", "fixture.py"])
            done = subprocess.run([sys.executable, "-c", PROBE.format(source=str(SOURCE))], capture_output=True, text=True,
                                  env={**os.environ, **display.env}, timeout=40)
            self.assertEqual(done.returncode, 0, done.stderr[-800:])
            result = json.loads(done.stdout.splitlines()[-1])
            self.assertIn("Press me", result["found"])
            self.assertTrue(result["pressed"])
            self.assertTrue(result["stale"], "a changed control must not be pressed")
            self.assertEqual(result["typed"], "niño ¿ÁÑ€? 12*7")
            self.assertEqual(result["windows"], ["Fixture"])
            number = display.number
        finally:
            display.close()
        self.assertFalse(os.path.exists(f"/tmp/.X11-unix/X{number}"))
        self.assertFalse(display.runtime.exists())
        if before is not None:
            self.assertEqual(os.stat(socket_path).st_ino, before, "the owner's X socket must stay untouched")

    def test_private_mode_refuses_the_owner_display(self):
        code = f"import sys; sys.path.insert(0, {str(SOURCE)!r})\nfrom sky.screen import Screen\nScreen(private=True)"
        for extra in ({}, {"LAL2_OWNER_DISPLAY": ":0", "DISPLAY": ":0"}):
            environment = {k: v for k, v in os.environ.items() if k != "LAL2_OWNER_DISPLAY"}
            done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env={**environment, **extra})
            self.assertIn("Refusing", done.stderr)


@unittest.skipUnless((ROOT / "runtime/voice/models").exists(), "voice is not installed")
class OwnersMouse(unittest.TestCase):
    def test_the_windows_client_cannot_move_or_press_the_owners_mouse(self):
        code = "".join(path.read_text(encoding="utf-8") for path in (ROOT / "clients/windows").iterdir())
        for call in ("SetCursorPos", "mouse_event", "Cursor.Position =", "Data.Mouse", "Type = 0", "InjectTouchInput"):
            self.assertNotIn(call, code)


class Google(unittest.TestCase):
    def sky(self, task, private=False, titles=("Discord", "the colour green - Google Search - Firefox")):
        from sky import agent as module
        sky, shown = module.Agent.__new__(module.Agent), iter([titles[0]])
        sky.task, sky.stop, sky.options, sky.link = task, threading.Event(), mock.Mock(private=private), mock.Mock()
        sky.screen = mock.Mock(windows=lambda: [mock.Mock(get_xid=lambda: 1, get_name=lambda name=next(shown, titles[1]): name)])
        return sky

    def test_requests_are_understood_without_a_model(self):
        from sky import reflex
        for text, query in {"google the color green": "the color green", "search for cheap flights on Google": "cheap flights",
                            "Sky, search the web for python tutorials": "python tutorials", "busca gatos en google": "gatos"}.items():
            self.assertEqual(reflex.match(text), {"do": "google", "query": query})
        for text in ("google chrome", "google cats and tell me what they eat", "search the file for errors", "research the color green"):
            self.assertIsNone(reflex.match(text), text)

    def test_the_results_open_in_the_owners_browser(self):
        sky = self.sky("google the colour green")
        self.assertIn("Opened Google", sky._do_google({"query": "the colour green"}))
        sky.link.call.assert_called_once_with("google", text="the colour green")

    def test_nothing_is_sent_to_google_unless_the_owner_asked_for_the_web(self):
        for sky in (self.sky("read my notes"), self.sky("google the colour green", private=True)):
            self.assertIn("did not ask", sky._do_google({"query": "secret"}))
            sky.link.call.assert_not_called()
            self.assertEqual(sky._google_help(), "")

    def test_an_empty_chrome_window_is_not_the_results(self):
        sky = self.sky("google cats", titles=("Discord", "New Tab - Google Chrome"))
        clock = iter(range(0, 1000, 2))
        with mock.patch("sky.agent.time.monotonic", lambda: next(clock)), mock.patch.object(sky.stop, "wait", return_value=False):
            self.assertIn("no such page", sky._do_google({"query": "cats"}))

    def test_the_same_search_twice_is_found_again(self):
        title = "cats - Google Search - Google Chrome"
        sky, clock = self.sky("google cats", titles=(title, title)), iter(range(0, 1000, 2))
        with mock.patch("sky.agent.time.monotonic", lambda: next(clock)), mock.patch.object(sky.stop, "wait", return_value=False):
            self.assertIn("Opened Google", sky._do_google({"query": "cats"}))

    def test_an_older_laptop_program_is_named_as_the_reason(self):
        sky = self.sky("google cats")
        sky.link.call.side_effect = RuntimeError("Unknown request google")
        self.assertIn("older", sky._do_google({"query": "cats"}))


class ManyPrograms(unittest.TestCase):
    def test_scripts_run_however_many_programs_the_owner_has_open(self):
        with mock.patch.object(sandbox, "running", wraps=sandbox.running) as counted, tempfile.TemporaryDirectory() as folder:
            work, home = Path(folder, "w"), Path(folder, "h")
            work.mkdir(), home.mkdir()
            status, output = sandbox.run(["python3", "-c", "import resource; print(resource.getrlimit(resource.RLIMIT_NPROC)[0])"], work, home)
        self.assertEqual((status, counted.called), (0, True), output)
        self.assertGreater(int(output), sandbox.running() - 500)


class Seeing(unittest.TestCase):
    def test_a_program_is_opened_once_however_often_the_model_asks(self):
        from sky import agent as module
        opened, front = [], []
        window = lambda number, name: mock.Mock(get_xid=lambda: number, get_name=lambda: name)
        there = [window(1, "Discord")]
        sky = module.Agent.__new__(module.Agent)
        sky.stop, sky.task, sky.advised, sky.launched, sky.opened = threading.Event(), "open paint, draw a circle", set(), {}, False
        sky.workspace, sky.options, sky._settings = Path(tempfile.mkdtemp()), mock.Mock(private=False), dict
        info = mock.Mock(get_display_name=lambda: "Paint")
        sky.apps = mock.Mock(find=lambda name, elsewhere=False: None if elsewhere else info, command=lambda *_: ["paint"], channels={})
        sky.link = mock.Mock(call=lambda op, **_: (opened.append(op), there.append(window(10 + len(opened), "Untitled - Paint"))))
        sky.screen = mock.Mock(windows=lambda: list(there), active=lambda: there[-1], focus=lambda title, number=0: front.append(number) or "Untitled - Paint")
        first = sky._do_open_app({"app": "Paint"})
        self.assertIn("Untitled - Paint", first)
        for _ in range(4):
            self.assertIn("already open", sky._do_open_app({"app": "Paint"}))
        self.assertEqual((len(opened), front), (1, [11] * 4))

    def test_an_unnamed_menu_is_found_beside_its_button_and_its_icons_are_counted(self):
        import cairo
        from gi.repository import Gdk
        from sky import marks

        def screen(menu):
            surface = cairo.ImageSurface(cairo.FORMAT_RGB24, 1280, 800)
            draw = cairo.Context(surface)
            draw.set_source_rgb(1, 1, 1)
            draw.paint()
            if menu:
                draw.set_source_rgb(0.15, 0.15, 0.15)
                draw.rectangle(400, 160, 240, 90)
                draw.rectangle(700, 600, 400, 180)  # something larger that opened elsewhere at the same moment
                draw.fill()
                draw.set_source_rgb(0.9, 0.9, 0.9)
                for i in range(8):
                    draw.rectangle(415 + 28 * (i % 4), 175 + 30 * (i // 4), 14, 14)
                    draw.stroke()
            return Gdk.pixbuf_get_from_surface(surface, 0, 0, 1280, 800)

        area = marks.appeared(screen(False), screen(True), (500, 120, 40, 40))
        self.assertTrue(area and area[0] <= 400 and area[0] + area[2] >= 640 and area[1] + area[3] <= 264, area)
        self.assertEqual(len(marks.items(screen(True), area)), 8)

    def test_the_windows_client_never_reports_its_own_panel_as_a_program(self):
        code = (ROOT / "clients/windows/desk.cs").read_text(encoding="utf-8")
        self.assertIn("w == panel", code[code.index("bool Counts(IntPtr w)"):][:500])


class Talking(Folders):
    def test_hold_to_talk_writes_down_stops_and_never_grants(self):
        clip = ROOT / "test/data/open-the-calculator.wav"
        (self.work / "talk.py").write_text(f"""
import json, sys, time
from types import SimpleNamespace
sys.path.insert(0, {str(ROOT / 'src')!r})
from sky.panel import Panel, Gdk, Gtk
from sky.screen import pump
panel = Panel(SimpleNamespace(here=False, online=False, workspace={str(self.work)!r}, watch=False, steps=3, minutes=1))
panel.voice.recorder = [sys.executable, "-c", "import sys,time;sys.stdout.buffer.write(open({str(clip)!r},'rb').read());sys.stdout.flush();time.sleep(30)"]
panel.speech.set_active_id("en")
sent, started = [], []
panel.session = SimpleNamespace(send=lambda cmd, **data: sent.append([cmd, data]), close=lambda: None)
seen = {{}}
press = Gdk.Event.new(Gdk.EventType.KEY_PRESS); press.keyval = Gdk.KEY_F9
panel._key(panel, press); pump(1); seen["open"] = bool(panel.voice.recording)
panel._key_up(panel, press); seen["closed"] = panel.voice.recording is None
for _ in range(150):
    pump(0.1)
    if panel.task.get_text(): break
seen["heard"], seen["working"] = panel.task.get_text(), panel.working
panel.working = True
panel._ask("approval", "Delete everything?")
for words in ("yes", "allow once", "sí"):
    panel.heard(words, "")
seen["granted"], seen["waiting"] = list(sent), panel.pending
panel.heard("Stop.", ""); seen["after stop"] = list(sent)
panel._ask("question", "Which file?"); panel.heard("the second one", "")
seen["answer"], seen["sent"] = panel.prompt_reply.get_text(), len(sent)
panel.voice.close()
print(json.dumps(seen))
""")
        display = Display(self.work, self.home)
        try:
            done = subprocess.run([sys.executable, "talk.py"], cwd=self.work, env={**os.environ, **display.env}, capture_output=True,
                                  text=True, timeout=50)
        finally:
            display.close()
        self.assertEqual(done.returncode, 0, done.stderr[-1500:])
        seen = json.loads(done.stdout.splitlines()[-1])
        self.assertTrue(seen["open"] and seen["closed"], seen)
        self.assertEqual((seen["heard"], seen["working"]), ("Open the calculator.", False), "words are shown, not carried out")
        self.assertEqual((seen["granted"], seen["waiting"]), ([], "approval"), "speech must never grant permission")
        self.assertEqual(seen["after stop"], [["stop", {}]])
        self.assertEqual((seen["answer"], seen["sent"]), ("the second one", 1))


class StandIn(BaseHTTPRequestHandler):
    """Speaks the model server's protocol; each test supplies the replies."""
    reply = None

    def log_message(self, *_):
        pass

    def _send(self, data):
        body = json.dumps(data).encode() + b"\n"
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._send({"models": [{"name": "qwen3-vl:4b-instruct", "digest": "test"}]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api/show":
            return self._send({"capabilities": ["vision"]})
        prompt = body["messages"][-1]["content"]
        kind = ("plan" if "Write a short plan" in prompt else "verify" if "PROPOSED ANSWER" in prompt else
                "action" if "Choose the next action" in prompt else "look" if "List the visible parts" in prompt else
                "match" if "DESCRIPTION: parts" in prompt else "script")
        answer = type(self).reply(kind, prompt)
        try:
            self._send({"message": {"content": answer if isinstance(answer, str) else json.dumps(answer)},
                        "done": True, "done_reason": "stop"})
        except OSError:
            pass


class Loop(Folders):
    """The complete session with a scripted model, on a private display."""

    def setUp(self):
        super().setUp()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), StandIn)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        config = Path(self.base.name, "config/lal2")
        config.mkdir(parents=True)
        (config / "sky.json").write_text(json.dumps({"url": f"http://127.0.0.1:{self.server.server_port}"}))
        self.patches = [mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(config.parent)}),
                        mock.patch.object(sessions, "STATE", Path(self.base.name, "state"))]
        for patch in self.patches:
            patch.start()
        self.events, self.replied = [], queue.Queue()

    def tearDown(self):
        for patch in reversed(self.patches):
            patch.stop()
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def run_task(self, reply, on_event=None, before=None, text="test task", **options):
        StandIn.reply = staticmethod(reply)
        arrived = queue.Queue()
        session = sessions.Session(arrived.put, workspace=self.work, **options)
        try:
            session.send("task", text=text)
            while True:
                event = arrived.get(timeout=40)
                self.events.append(event)
                if on_event:
                    on_event(session, event)
                if event["type"] in ("finished", "fatal", "closed"):
                    return event
        finally:
            session.close()

    @staticmethod
    def plan():
        return {"facts": [], "only_answer": False, "program": "", "continues": False, "steps": [{"action": "run_script", "purpose": "do it"}], "success": ["it is done"]}

    @staticmethod
    def verdict(met):
        return {"picture": "none", "checks": [{"criterion": "it is done", "evidence": "seen", "met": met}],
                "complete": met, "missing": "" if met else "the file is missing"}

    def test_script_error_is_repaired_and_result_is_checked(self):
        scripts = iter(["```python\nraise SystemExit(4)\n```", "```python\nopen('out.txt','w').write('42')\n```"])

        def reply(kind, prompt):
            if kind == "script":
                return next(scripts)
            if kind == "action":
                return ({"thought": "t", "action": "done", "answer": "42"} if "Succeeded" in prompt else
                        {"thought": "t", "action": "run_script", "channel": "python", "instructions": "write 42"})
            return self.plan() if kind == "plan" else self.verdict("Contents of out.txt:\n42" in prompt)

        result = self.run_task(reply)
        self.assertEqual((result["outcome"], result["files"]), ("completed", ["out.txt"]), self.events)
        self.assertTrue(Path(result["run"], "result.json").exists())

    def test_false_claim_of_success_is_not_reported_as_completed(self):
        result = self.run_task(lambda kind, _: {"plan": self.plan(), "verify": self.verdict(False)}.get(
            kind, {"thought": "t", "action": "done", "answer": "All done!"}))
        self.assertEqual(result["outcome"], "unconfirmed")

    def test_a_failed_attempt_is_undone_before_the_next(self):
        (self.work / "price.txt").write_text("10")
        double = "p='price.txt'; v=int(open(p).read())*2; open(p,'w').write(str(v)); open('extra.txt','w').write('x')\n"
        scripts = iter([f"```python\n{double}raise SystemExit(1)\n```", f"```python\n{double}```"])

        def reply(kind, prompt):
            if kind == "script":
                return next(scripts)
            if kind == "action":
                return ({"thought": "t", "action": "done", "answer": "doubled"} if "Succeeded" in prompt else
                        {"thought": "t", "action": "run_script", "channel": "python", "instructions": "double it"})
            return self.plan() if kind == "plan" else self.verdict(True)

        result = self.run_task(reply)
        self.assertEqual((self.work / "price.txt").read_text(), "20")
        self.assertEqual(Path(result["run"], "before/price.txt").read_text(), "10")

    def test_a_verdict_without_checks_is_not_evidence(self):
        result = self.run_task(lambda kind, _: {
            "plan": self.plan(), "verify": {"picture": "none", "checks": [], "complete": True, "missing": ""}}.get(
                kind, {"thought": "t", "action": "done", "answer": "All done!"}))
        self.assertEqual(result["outcome"], "unconfirmed")

    def test_stop_interrupts_the_model_quickly(self):
        asked = []

        def reply(kind, _):
            if kind == "plan":
                return self.plan()
            time.sleep(6)
            return {"thought": "t", "action": "done", "answer": "late"}

        def stop(session, event):
            if event["type"] == "plan":
                time.sleep(0.5)
                asked.append(time.monotonic())
                session.send("stop")

        result = self.run_task(reply, stop)
        self.assertEqual(result["outcome"], "stopped")
        self.assertLess(time.monotonic() - asked[0], 1.0)

    def test_a_second_task_waits_and_can_be_cancelled(self):
        import fcntl
        folder = Path(self.base.name, "state")
        folder.mkdir()
        with open(folder / "busy", "w") as other:
            fcntl.flock(other, fcntl.LOCK_EX)
            result = self.run_task(lambda *_: self.plan(), lambda session, event: event["type"] == "status" and
                                   session.send("stop"))
        self.assertEqual((result["outcome"], result["steps"]), ("stopped", 0))
        self.assertFalse(any(event["type"] == "started" for event in self.events))

    def test_direct_requests_use_no_model_and_others_are_left_alone(self):
        from sky import reflex
        for text, wanted in {"Para!": "stop", "abre la calculadora": "open", "press ctrl+s": "keys", "click “Save”": "click",
                             "baja": "scroll"}.items():
            self.assertEqual(reflex.match(text)["do"], wanted, text)
        for text in ("stop the music in VLC", "press the red button", "write a list", "scroll down and click Save"):
            self.assertIsNone(reflex.match(text), text)

        (self.work / "fixture.py").write_text(FIXTURE)
        display = Display(self.work, self.home)

        def never(kind, prompt):
            raise AssertionError("the model was asked")

        try:
            display.launch(["python3", "fixture.py"])
            time.sleep(1.5)
            with mock.patch.dict(os.environ, display.env):
                result = self.run_task(never, private=False, text='click "Press me"')
            self.assertEqual(result["outcome"], "completed", self.events)
            self.assertIn("Pressed", result["answer"])
        finally:
            display.close()

    def test_stop_sent_before_a_task_begins_is_not_lost(self):
        def reply(kind, prompt):
            if kind == "plan":
                self.assertIn("TASK: third", prompt)
                return self.plan()
            return self.verdict(True) if kind == "verify" else {"thought": "t", "action": "done", "answer": "third done"}

        arrived, StandIn.reply = queue.Queue(), staticmethod(reply)
        session = sessions.Session(arrived.put, workspace=self.work)
        try:
            for text in ("first", "second"):
                session.send("task", text=text)
            session.send("stop")
            session.send("task", text="third")
            results = []
            while len(results) < 3:
                event = arrived.get(timeout=40)
                if event["type"] == "finished":
                    results.append((event["task"], event["outcome"]))
            self.assertEqual([outcome for _, outcome in results], ["stopped", "stopped", "completed"])
        finally:
            session.close()

    def test_a_picture_that_does_not_show_the_request_is_never_completed(self):
        scripts, looks = [], []

        def reply(kind, prompt):
            if kind == "plan":
                return self.plan()
            if kind == "script":
                scripts.append(prompt)
                return f"```python\nbox('Part {len(scripts)}', 0, 0, 0, 1, 1, {len(scripts)}, 'red')\n```"
            if kind == "look":
                looks.append(prompt)
                return {"parts": "a red block", "looks_like": "a red block", "odd": ""}
            if kind == "match":
                return {"reason": "a block is not a boat", "matches": "no"}
            return self.verdict(True) if kind == "verify" else {
                "thought": "t", "action": "run_script", "channel": "blender", "instructions": "a boat"}

        result = self.run_task(reply, text="make a sailing boat")
        self.assertEqual(result["outcome"], "unconfirmed", self.events[-3:])
        self.assertEqual(len(scripts), 3, "one attempt and two redesigns")
        self.assertIn("a red block", scripts[1])
        self.assertNotIn("boat", looks[0], "the look must not reveal the request")

    def test_forms_with_tabs_number_boxes_and_single_lines(self):
        (self.work / "fixture.py").write_text("""
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
window = Gtk.Window(title="Settings fixture"); book = Gtk.Notebook(); window.add(book)
style = Gtk.CheckButton(label="Dark style"); book.append_page(style, Gtk.Label(label="Look"))
page = Gtk.Box(orientation=1); spin = Gtk.SpinButton.new_with_range(0, 5000, 1); spin.set_value(1000)
entry = Gtk.Entry(); page.add(spin); page.add(entry); book.append_page(page, Gtk.Label(label="Time"))
crop = Gtk.ComboBoxText(); [crop.append_text(name) for name in ("Wheat", "Maize", "Rye")]; crop.set_active(0); page.add(crop)
fast = Gtk.CheckButton(label="Fast"); page.add(fast); store = Gtk.Button(label="Store"); page.add(store)
store.connect("clicked", lambda b: open("stored", "w").write(
    f"{spin.get_value_as_int()} {entry.get_text()} {crop.get_active_text()} {fast.get_active()}"))
spin.connect("value-changed", lambda s: open("value", "w").write(str(s.get_value_as_int())))
entry.connect("changed", lambda e: open("entry", "w").write(e.get_text()))
window.show_all(); Gtk.main()
""")
        prompts = []

        def number(prompt, pattern):
            return int(re.search(r"\[(\d+)\] " + pattern, prompt).group(1))

        def reply(kind, prompt):
            if kind == "plan":
                return self.plan()
            if kind == "verify":
                return self.verdict(True)
            prompts.append(prompt)
            act = lambda **fields: {"thought": "t", **fields}
            return [lambda: act(action="click", id=number(prompt, 'page tab "Time"')),
                    lambda: act(action="click", id=number(prompt, "spin button")),
                    lambda: act(action="type", text="900", clear_first=False, press_enter=True),
                    lambda: act(action="click", id=number(prompt, "(?:text|entry) ")),
                    lambda: act(action="type", text="Ana\n\nMaize", clear_first=False, press_enter=False),
                    lambda: act(action="fill", fields=[
                        {"id": number(prompt, "spin button"), "value": "750"}, {"id": number(prompt, "(?:text|entry) "), "value": "Eva"},
                        {"id": number(prompt, "combo box"), "value": "Maize"}, {"id": number(prompt, "check box"), "value": "yes"},
                        {"id": number(prompt, '(?:push )?button "Store"'), "value": "press"}]),
                    lambda: act(action="done", answer="finished")][min(len(prompts), 7) - 1]()

        display = Display(self.work, self.home)
        try:
            display.launch(["python3", "fixture.py"])
            time.sleep(1.5)
            with mock.patch.dict(os.environ, display.env):
                self.run_task(reply, lambda session, event: event["type"] == "approval" and session.send(
                    "reply", value=True), private=False)
        finally:
            display.close()
        self.assertIn("Dark style", prompts[1].split("ON THE OTHER TABS")[-1])
        self.assertIn("ON THE OTHER TABS", prompts[1])
        self.assertIn("'900'", prompts[3], "typing in a number box replaces the number")
        self.assertIn("entered only 'Ana'", prompts[5], "a whole form must not land in one line")
        self.assertEqual((self.work / "stored").read_text(), "750 Eva Maize True", self.events[-4:])

    def test_a_laptop_at_the_other_end_of_the_connection(self):
        """The Windows client's side of the conversation, played by the test. No display is available to the agent."""
        there = {"note.txt": "hola ñ".encode()}
        state = {"text": "", "focus": False, "sent": False}
        prompts = []

        def reply(kind, prompt):
            if kind == "plan":
                return self.plan()
            if kind == "verify":
                return self.verdict(True)
            if kind == "script":
                return "```python\nopen('made.txt', 'w').write(open('note.txt').read() + '!')\n```"
            if "Choose the next action" not in prompt:
                return {"requirements": [{"requirement": "r", "step": 1, "name_in_step": "n", "value_in_step": "v", "verdict": "proved"}]}
            prompts.append(prompt)
            number = lambda what: int(re.search(r"\[(\d+)\] " + what, prompt).group(1))
            act = lambda **fields: {"thought": "t", **fields}
            return [lambda: act(action="run_script", channel="python", instructions="x"),
                    lambda: act(action="fill", fields=[{"id": number("entry"), "value": "año"}]),
                    lambda: act(action="click", id=number('button "Send"')),
                    lambda: act(action="done", answer="ok")][min(len(prompts), 4) - 1]()

        pause = {"until": 0, "acts": 0}

        def do(request):
            op, windows = request["op"], {"windows": [{"id": 7, "title": "Notes", "class": "Notepad", "program": "notepad"}], "active": 7}
            if op == "list":
                return {"files": {name: [len(data), str(hash(data))] for name, data in there.items()}}
            if op == "get":
                return {"data": base64.b64encode(there[request["path"]]).decode()}
            if op == "put":
                there[request["path"]] = data = base64.b64decode(request["data"])
                return {"state": [len(data), str(hash(data))]}
            if op == "apps":
                return {"apps": [{"name": "Notepad", "key": "np"}]}
            if op == "idle":
                return {"seconds": 99}
            if op == "current":
                return {"place": [100, 25 if request["key"] == "1" else 75]}
            if op == "click":
                state["focus" if request["y"] == 25 else "sent"] = True
            if op == "type":
                state["text"] += request["text"]
            if op == "observe":
                return {**windows, "image": picture, "elements": [
                    {"key": "1", "role": "entry", "name": "Note", "value": state["text"], "box": [10, 10, 200, 30], "single": True,
                     "states": ["focused"] if state["focus"] else []},
                    {"key": "2", "role": "button", "name": "Send", "value": "", "box": [10, 60, 80, 30], "states": []}]}
            return windows if op == "windows" else {}

        from gi.repository import GdkPixbuf
        image = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 320, 200)
        image.fill(0x88AACCFF)
        picture = base64.b64encode(image.save_to_bufferv("png", [], [])[1]).decode()
        StandIn.reply = staticmethod(reply)
        runs = Path(self.base.name, "runs")
        runs.mkdir(exist_ok=True)
        clean = {key: value for key, value in os.environ.items() if key not in ("DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY")}
        agent = subprocess.Popen([sys.executable, str(ROOT / "src/sky/agent.py"), "--laptop", "TEST", "--workspace", str(self.work), "--home",
                                  str(self.home), "--runs", str(runs), "--steps", "8", "--minutes", "1"], env=clean, text=True,
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        send = lambda **data: (agent.stdin.write(json.dumps(data) + "\n"), agent.stdin.flush())
        asked, heard, finished = [], [], None
        guard = threading.Timer(45, agent.kill)
        guard.start()
        try:
            for line in agent.stdout:
                event = json.loads(line)
                if event["type"] == "do":
                    if event["op"] == "click" and not pause["until"]:
                        # Its owner presses Pause; nothing may be asked for until Continue, then the task goes on.
                        pause["until"] = time.monotonic() + 1.5
                        send(cmd="pause", value=True)
                        threading.Timer(1.5, lambda: send(cmd="pause", value=False)).start()
                    elif event["op"] in ("click", "type", "keys", "scroll") and time.monotonic() < pause["until"] - 0.1:
                        pause["acts"] += 1
                    if event["op"] == "click":
                        self.assertIn(event["key"], ("1", "2"), "the control is named, so that the owner's mouse is not needed")
                    send(cmd="did", n=event["n"], ok=True, **do(event))
                elif event["type"] == "ready":
                    send(cmd="hear", lang="en", part=True, id=0, pcm="")
                    send(cmd="hear", lang="en", part=False, id=4, pcm=base64.b64encode((ROOT / "test/data/open-the-calculator.wav").read_bytes()).decode())
                elif event["type"] == "heard":
                    heard.append(event)
                    if not event["part"]:
                        send(cmd="task", text="test task")
                elif event["type"] == "approval":
                    asked.append(event["text"])
                    send(cmd="reply", value=False)
                elif event["type"] == "finished":
                    finished = event
                    break
            agent.stdin.close()
            self.assertIsNotNone(agent.wait(8), "closing the connection must end the agent")
        finally:
            guard.cancel()
            agent.kill()
            agent.wait()
            agent.stdout.close()
        self.assertEqual(finished and finished["outcome"], "completed", finished)
        self.assertEqual([(e["part"], e["id"]) for e in heard], [(True, 0), (False, 4)], "each sentence is answered in its turn")
        self.assertIn("calculator", heard[1]["text"].lower())
        self.assertNotIn('"heard"', "".join(p.read_text() for p in runs.rglob("events.jsonl")), "what is said in the room is not kept")
        self.assertEqual(there.get("made.txt"), "hola ñ!".encode(), "files travel both ways")
        self.assertEqual((pause["until"] > 0, pause["acts"]), (True, 0), "pause must hold every action")
        self.assertEqual(state["text"], "año")
        self.assertEqual((len(asked), state["sent"]), (1, False), "a sensitive press on the laptop needs its owner's permission")

    def test_the_script_writer_sees_what_a_spreadsheet_holds(self):
        (self.work / "costs.csv").write_text("Item,Cost\nSeeds,120\n")
        subprocess.run(["soffice", "--headless", f"-env:UserInstallation=file://{self.base.name}/office", "--convert-to", "ods",
                        "costs.csv"], cwd=self.work, capture_output=True, timeout=60)
        (self.work / "costs.csv").unlink()
        scripts = []

        def reply(kind, prompt):
            if kind == "plan":
                return self.plan()
            if kind == "script":
                scripts.append(prompt)
                return "```python\nprint(1)\n```"
            if kind == "verify":
                return self.verdict(True)
            return {"thought": "t", "action": "done", "answer": "ok"} if scripts else {
                "thought": "t", "action": "run_script", "channel": "python", "instructions": "add a total"}

        self.run_task(reply)
        self.assertIn("B1=Cost", scripts[0])

    def test_keyboard_confirmation_and_terminals_need_permission_too(self):
        window = """
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
window = Gtk.Window(title={title!r}); box = Gtk.Box(orientation=1); window.add(box)
button = Gtk.Button(label={label!r}); button.connect("clicked", lambda b: open("pressed", "w").close())
entry = Gtk.Entry(); entry.connect("activate", lambda e: open("pressed", "w").close())
box.add(button); box.add(entry); window.show_all(); {focus}.grab_focus(); Gtk.main()
"""
        press = {"thought": "t", "action": "keys", "keys": "space"}
        write = {"thought": "t", "action": "type", "text": "rm -rf Documents", "clear_first": False, "press_enter": True}
        for title, label, focus, action in (("Files", "Delete all", "button", press),
                                            ("Delete 200 files permanently?", "Yes", "button", None),
                                            ("owner@computer: ~", "Other", "entry", write)):
            with self.subTest(title):
                self.events = []
                (self.work / "fixture.py").write_text(window.format(title=title, label=label, focus=focus))
                display = Display(self.work, self.home)

                def reply(kind, prompt):
                    if kind == "plan":
                        return self.plan()
                    if kind == "verify":
                        return self.verdict(True)
                    if "WHAT YOU DID" in prompt:
                        return {"thought": "t", "action": "done", "answer": "finished"}
                    return action or {"thought": "t", "action": "click", "id": int(
                        re.search(r'\[(\d+)\] (?:push )?button "Yes"', prompt).group(1))}

                try:
                    display.launch(["python3", "fixture.py"])
                    time.sleep(1.5)
                    with mock.patch.dict(os.environ, display.env):
                        self.run_task(reply, lambda session, event: event["type"] == "approval" and session.send(
                            "reply", value=False), private=False)
                finally:
                    display.close()
                self.assertTrue(any(event["type"] == "approval" for event in self.events), self.events)
                self.assertFalse((self.work / "pressed").exists())

    def test_ask_takes_turns_with_sky_tasks(self):
        import fcntl
        folder = Path(self.base.name, "state")
        folder.mkdir()
        environment = {**os.environ, "XDG_STATE_HOME": str(folder)}
        (folder / "lal2/sky").mkdir(parents=True)
        with open(folder / "lal2/sky/busy", "w") as other:
            fcntl.flock(other, fcntl.LOCK_EX)
            waiting = subprocess.Popen([sys.executable, str(SOURCE / "sky/cli.py"), "ask", "anything"], env=environment,
                                       stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True)
            self.assertIn("Waiting for another Sky task", waiting.stderr.readline())
            waiting.send_signal(2)
            self.assertEqual(waiting.wait(timeout=5), 130)
            waiting.stderr.close()

    def test_several_presses_in_one_action_end_at_the_first_surprise(self):
        (self.work / "fixture.py").write_text("""
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
window = Gtk.Window(title="Pad"); box = Gtk.Box(orientation=1); window.add(box)
shown = Gtk.Entry(); box.add(shown)
def press(button):
    shown.set_text(shown.get_text() + button.get_label())
    if button.get_label() == "C": last.set_sensitive(False)
for text in "ABCD":
    last = Gtk.Button(label=text); last.connect("clicked", press); box.add(last)
window.show_all(); Gtk.main()
""")
        display = Display(self.work, self.home)
        try:
            display.launch(["python3", "fixture.py"])
            time.sleep(1.5)

            def reply(kind, prompt):
                if kind == "plan":
                    return self.plan()
                if kind == "verify":
                    return self.verdict("ABC" in prompt)
                if "WHAT YOU DID" in prompt:
                    return {"thought": "t", "action": "done", "answer": "finished"}
                ids = [int(re.search(rf'\[(\d+)\] (?:push )?button "{name}"', prompt).group(1)) for name in "ABCDA"]
                return {"thought": "t", "action": "press_several", "ids": ids}

            with mock.patch.dict(os.environ, display.env):
                self.run_task(reply, private=False)
            text = next(e["text"] for e in self.events if e["type"] == "result")
            self.assertIn("Stopped after 4 of 5", text)
            self.assertIn("'ABC'", text)
            self.assertNotIn("ABCD", text)
        finally:
            display.close()

    def test_sensitive_action_on_a_shared_desktop_needs_permission(self):
        (self.work / "fixture.py").write_text(FIXTURE.replace("Press me", "Delete all"))
        display = Display(self.work, self.home)
        try:
            display.launch(["python3", "fixture.py"])
            time.sleep(1.5)

            def reply(kind, prompt):
                if kind == "plan":
                    return self.plan()
                if kind == "verify":
                    return self.verdict('button "Pressed"' in prompt)
                if "WHAT YOU DID" in prompt:
                    return {"thought": "t", "action": "done", "answer": "finished"}
                number = re.search(r'\[(\d+)\] (?:push )?button "Delete all"', prompt).group(1)
                return {"thought": "t", "action": "click", "id": int(number)}

            for allowed, outcome in ((False, "unconfirmed"), (True, "completed")):
                self.events = []
                with mock.patch.dict(os.environ, display.env):
                    result = self.run_task(reply, lambda session, event: event["type"] == "approval" and session.send(
                        "reply", value=allowed), private=False)
                self.assertTrue(any(e["type"] == "approval" and "Delete all" in e["text"] for e in self.events), self.events)
                self.assertEqual(result["outcome"], outcome)
        finally:
            display.close()


if __name__ == "__main__":
    unittest.main()
