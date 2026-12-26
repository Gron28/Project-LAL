"""The server for tools, asked over a real socket as the protocol says it."""
import base64
import http.client
import json
import pathlib
import sys
import threading
import time
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air.core.kinds import Answer                                   # noqa: E402
from air.core.server import LARGEST, Server                         # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 4


class Served(unittest.TestCase):
    def setUp(self):
        self.lines, self.calls, self.cancelled, self.gate = [], [], [], threading.Event()
        self.server = Server(lambda: [{"name": "computer", "description": "x", "inputSchema": {"type": "object"}}], self.call, "Be careful.",
                             on_cancel=lambda: self.cancelled.append(1), log=self.lines.append, beat=0.1).start()
        self.addCleanup(self.server.close)
        self.addCleanup(self.gate.set)

    def call(self, name, arguments):
        self.calls.append((name, arguments))
        if arguments.get("wait"):
            self.gate.wait(10)
        if arguments.get("wrong"):
            return Answer(["This went wrong."], ok=False)
        if arguments.get("wrong picture"):
            return Answer(["This went wrong.", PNG], ok=False)
        return Answer([f"Emoji 🌳 and {arguments.get('text', 'שלום')}", PNG, b"\xff\xd8 a jpeg"])

    def post(self, body, *, token=None, path=None, headers=None, stream=True, raw=None, close=False):
        line = http.client.HTTPConnection("127.0.0.1", self.server.port, timeout=20)
        self.addCleanup(line.close)
        given = {"Authorization": f"Bearer {self.server.token if token is None else token}", "Content-Type": "application/json",
                 "Accept": "application/json, text/event-stream" if stream else "application/json", **(headers or {})}
        line.request("POST", path or self.server.path, raw if raw is not None else json.dumps(body), given)
        if close:
            time.sleep(0.2)
            line.close()
            return None
        return line.getresponse()

    def ask(self, method, given=None, number=1, **how):
        response = self.post({"jsonrpc": "2.0", "id": number, "method": method, **({} if given is None else {"params": given})}, **how)
        self.assertEqual(response.status, 200)
        text = response.read().decode()
        if response.getheader("Content-Type") == "application/json":
            return json.loads(text)
        self.stream = text
        return [json.loads(part[6:]) for part in text.split("\n") if part.startswith("data: ")][-1]


class Handshake(Served):
    def test_each_revision_is_answered_with_itself(self):
        for revision in ("2025-03-26", "2025-06-18", "2025-11-25"):
            told = self.ask("initialize", {"protocolVersion": revision, "capabilities": {}, "clientInfo": {"name": "a", "version": "1"}})["result"]
            self.assertEqual(told["protocolVersion"], revision)
        self.assertEqual(told["capabilities"], {"tools": {}})
        self.assertEqual(told["instructions"], "Be careful.")

    def test_a_revision_that_nobody_knows_gets_the_newest_of_ours(self):
        self.assertEqual(self.ask("initialize", {"protocolVersion": "2031-01-01"})["result"]["protocolVersion"], "2025-11-25")

    def test_the_question_of_a_later_revision_is_refused_so_that_the_old_way_is_taken(self):
        response = self.post({"jsonrpc": "2.0", "id": 1, "method": "server/discover"}, headers={"MCP-Protocol-Version": "2026-07-28"})
        self.assertEqual(response.status, 400)

    def test_a_notice_is_taken_without_an_answer(self):
        response = self.post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.assertEqual((response.status, response.read()), (202, b""))

    def test_ping_and_what_does_not_exist(self):
        self.assertEqual(self.ask("ping")["result"], {})
        self.assertEqual(self.ask("resources/list")["error"]["code"], -32601)

    def test_the_tools_are_listed_and_that_is_noticed(self):
        self.assertFalse(self.server.listed.is_set())
        self.assertEqual([tool["name"] for tool in self.ask("tools/list")["result"]["tools"]], ["computer"])
        self.assertTrue(self.server.listed.wait(2))

    def test_an_address_is_never_used_twice(self):
        other = Server(list, self.call).start()
        self.addCleanup(other.close)
        self.assertNotEqual((other.path, other.token), (self.server.path, self.server.token))


class Guarded(Served):
    BODY = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}

    def refused(self, status, **how):
        response = self.post(self.BODY, **how)
        self.assertEqual(response.status, status)
        self.assertFalse(self.server.listed.is_set())

    def test_without_the_word(self):
        self.refused(401, token="")
        self.refused(401, token=self.server.token[:-1])
        self.refused(401, token="ä")
        self.assertEqual(self.server.refused, 3)

    def test_from_a_page_in_a_browser(self):
        self.refused(403, headers={"Origin": "http://127.0.0.1"})
        self.refused(403, headers={"Host": "evil.example"})

    def test_another_path(self):
        self.refused(404, path="/mcp")

    def test_only_post(self):
        for method in ("GET", "DELETE", "PUT"):
            line = http.client.HTTPConnection("127.0.0.1", self.server.port, timeout=5)
            line.request(method, self.server.path, headers={"Authorization": f"Bearer {self.server.token}"})
            self.assertEqual(line.getresponse().status, 405)
            line.close()

    def test_nonsense(self):
        for raw in (b"", b"no json", b"[1]", b"\xff\xfe", b'{"id": 1, "method": "tools/call", "params": [1]}'):
            self.assertEqual(self.post(None, raw=raw).status, 400, raw)
        response = self.ask("tools/call", {"arguments": {}})
        self.assertEqual(response["error"]["code"], -32602)
        self.assertEqual(self.calls, [])

    def test_too_large(self):
        line = http.client.HTTPConnection("127.0.0.1", self.server.port, timeout=5)
        line.putrequest("POST", self.server.path)
        line.putheader("Content-Length", str(LARGEST + 1))
        line.endheaders()
        self.assertEqual(line.getresponse().status, 413)
        line.close()

    def test_the_log_has_neither_the_word_nor_what_is_written(self):
        self.ask("tools/call", {"name": "computer", "arguments": {"text": "my secret letter"}})
        self.post(self.BODY, token="guessed")
        written = "\n".join(self.lines)
        for hidden in (self.server.token, "my secret letter", "guessed"):
            self.assertNotIn(hidden, written)
        self.assertIn("computer", written)


class Calls(Served):
    def test_texts_and_pictures_arrive_as_they_were(self):
        for stream in (True, False):
            content = self.ask("tools/call", {"name": "computer", "arguments": {"text": "“ä”\u2028"}}, number=stream,
                stream=stream)["result"]["content"]
            self.assertEqual(content[0], {"type": "text", "text": "Emoji 🌳 and “ä”\u2028"})
            self.assertEqual((base64.b64decode(content[1]["data"]), content[1]["mimeType"]), (PNG, "image/png"))
            self.assertEqual(content[2]["mimeType"], "image/jpeg")

    def test_a_picture_is_worth_more_than_the_mark_of_an_error(self):
        self.assertTrue(self.ask("tools/call", {"name": "computer", "arguments": {"wrong": 1}})["result"]["isError"])
        self.assertNotIn("isError", self.ask("tools/call", {"name": "computer", "arguments": {"wrong picture": 1}}, number=2)["result"])

    def test_there_are_signs_of_life_before_the_answer(self):
        threading.Timer(0.6, self.gate.set).start()
        answer = self.ask("tools/call", {"name": "computer", "arguments": {"wait": 1}, "_meta": {"progressToken": "p"}})
        self.assertIn("result", answer)
        before = self.stream[:self.stream.index('"result"')]
        self.assertGreaterEqual(before.count(": still at it"), 3)
        self.assertIn("notifications/progress", before)
        self.assertIn('"progressToken": "p"', before)

    def test_the_answer_begins_at_once(self):
        began = time.monotonic()
        response = self.post({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "computer", "arguments": {"wait": 1}}})
        self.assertEqual((response.status, response.getheader("Content-Type")), (200, "text/event-stream"))
        self.assertLess(time.monotonic() - began, 1)
        self.gate.set()
        self.assertIn(b'"result"', response.read())

    def test_what_comes_twice_is_done_once(self):
        """A connection breaks in the middle and the same request comes again."""
        body = {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "computer", "arguments": {"wait": 1}}}
        self.post(body, close=True)
        threading.Timer(0.2, self.gate.set).start()
        response = self.post(body)
        self.assertIn(b'"result"', response.read())
        self.assertIn(b'"result"', self.post(body).read())
        self.assertEqual(len(self.calls), 1)
        self.ask("initialize", {})                      # the numbers of the requests begin again after this
        self.assertIn(b'"result"', self.post(body).read())
        self.assertEqual(len(self.calls), 2)

    def test_the_same_number_with_something_else_is_something_else(self):
        for text in ("a", "b"):
            self.ask("tools/call", {"name": "computer", "arguments": {"text": text}}, number=1)
        self.assertEqual(len(self.calls), 2)

    def test_cancelling_is_told_and_nobody_answers(self):
        body = {"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "computer", "arguments": {"wait": 1}}}
        response = self.post(body)
        self.assertEqual(self.post({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 8}}).status, 202)
        self.assertEqual(self.cancelled, [])
        self.assertEqual(self.post({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 9}}).status, 202)
        self.assertEqual(self.cancelled, [1])
        self.gate.set()
        self.assertNotIn(b'"result"', response.read())

    def test_twenty_at_once(self):
        found, threads = [], []
        for number in range(20):
            threads.append(threading.Thread(target=lambda n=number: found.append(
                self.ask("tools/call", {"name": "computer", "arguments": {"text": str(n)}}, number=n)["result"]["content"][0]["text"])))
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)
        self.assertEqual(sorted(found), sorted(f"Emoji 🌳 and {n}" for n in range(20)))

    def test_a_tool_that_breaks_the_rules_ends_in_an_answer(self):
        self.server.call = lambda name, arguments: 1 / 0
        hook, threading.excepthook = threading.excepthook, lambda args: None
        self.addCleanup(setattr, threading, "excepthook", hook)
        self.assertEqual(self.ask("tools/call", {"name": "computer", "arguments": {}})["error"]["code"], -32603)

    def test_nobody_answers_after_the_end(self):
        port = self.server.port
        self.server.close()
        self.server.close()
        with self.assertRaises(OSError):
            line = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
            line.request("GET", "/")
            line.getresponse()


if __name__ == "__main__":
    unittest.main()
