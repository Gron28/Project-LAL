"""The stronger model on the owner's other computer, and the way back to the one on this computer."""
import http.server
import json
import pathlib
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air import far                                                 # noqa: E402
from air.brain import BrainError                                    # noqa: E402
from air.far import Both, Tunnel, brain_for                         # noqa: E402
from air.localmodel import Settings                                 # noqa: E402


class Lists(http.server.BaseHTTPRequestHandler):
    """The server of one computer: it only says which model it has."""

    def log_message(self, *_):
        pass

    def do_GET(self):
        self.server.asked += 1
        raw = json.dumps({"data": [{"id": self.server.model}]} if self.path == "/v1/models" else {}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


class TwoComputers(unittest.TestCase):
    """What becomes of a talk when one of them goes away in the middle is in test_core_local.py."""

    def server(self, model):
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Lists)
        server.daemon_threads, server.model, server.asked = True, model, 0
        threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server

    def both(self, near, port):
        return Both(Settings(f"http://127.0.0.1:{near.server_port}", "small"), Settings(f"http://127.0.0.1:{port}", ""), threading.Event())

    def free(self):
        server = http.server.HTTPServer(("127.0.0.1", 0), Lists)
        server.server_close()
        return server.server_port

    def test_the_other_computer_is_asked_when_it_is_there(self):
        near, other = self.server("small"), self.server("large")
        brain = self.both(near, other.server_port).ready()
        self.assertEqual((brain.settings.mind, brain.away, brain.port, near.asked), ("large", True, other.server_port, 0))

    def test_without_it_everything_runs_here_and_nobody_waits_long(self):
        begun = time.monotonic()
        brain = self.both(self.server("small"), self.free()).ready()
        self.assertEqual(("small", True), (brain.settings.mind, brain.known()))
        self.assertLess(time.monotonic() - begun, 5)

    def test_it_comes_back(self):
        near, other = self.server("small"), self.server("large")
        brain = self.both(near, other.server_port).ready()
        brain._home()                                       # it did not answer in the middle of the work
        brain.ready()
        self.assertEqual(("small", True), (brain.settings.mind, brain.known()), "it is left alone for a while")
        brain.asked -= far.AGAIN
        self.assertFalse(brain.known())
        self.assertEqual("large", brain.ready().settings.mind)

    def test_what_was_chosen_before_is_used_again(self):
        near, other = self.server("small"), self.server("large")
        brain = self.both(near, other.server_port).ready()
        was = brain.chosen()
        brain.take("", "nonsense")
        self.assertEqual((brain.settings.mind, brain.away), ("nonsense", False))
        brain.back(was)
        self.assertEqual("large", brain.ready().settings.mind)

    def test_only_an_end_of_a_tunnel_is_taken(self):
        with self.assertRaises(BrainError):
            Both(Settings(), Settings("http://192.168.0.9:11500"))


class Lines(unittest.TestCase):
    def test_what_ssh_is_told(self):
        with mock.patch("shutil.which", return_value="ssh"):
            command = Tunnel("me@big-pc", "~/.ssh/key", 11436, 11500).command()
            self.assertEqual("me@big-pc", command[-1])
            self.assertIn("127.0.0.1:11436:127.0.0.1:11500", command)
            self.assertIn("BatchMode=yes", command)
            for bad in ("-oProxyCommand=calc", "me@big pc", "", "me@-x", "a;b"):
                self.assertIsNone(Tunnel(bad).command(), bad)

    def test_it_is_opened_once_and_closed(self):
        process = mock.Mock(**{"poll.return_value": None})
        run = mock.Mock(return_value=process)
        tunnel = Tunnel("me@big-pc", run=run, here=1)
        with mock.patch("shutil.which", return_value="ssh"):
            tunnel.open()
            tunnel.open()
        tunnel.close()
        self.assertEqual((1, 1), (run.call_count, process.terminate.call_count))


class Chosen(unittest.TestCase):
    def test_the_settings_decide(self):
        store = {"url": "http://127.0.0.1:11434", "mind": "m", "context": 16384, "far_port": "", "far_mind": "", "far_context": 6144,
                 "far_ssh": "", "far_key": "", "far_there": 11500, "far_run": "", "far_on": "yes", "online_mind": ""}
        self.assertNotIsInstance(brain_for(store, None), Both)
        self.assertNotIsInstance(brain_for({**store, "far_port": "nonsense"}, None), Both)
        there = brain_for({**store, "far_port": "11436", "far_ssh": "me@big-pc"}, None)
        self.assertEqual((Both, "http://127.0.0.1:11436", 11500), (type(there), there.far.url, there.tunnel.there))
        self.assertEqual([None, "opus"], [brain.online and brain.online.name for brain in (there, brain_for({**store, "online_mind": "opus"}, None))])


if __name__ == "__main__":
    unittest.main()
