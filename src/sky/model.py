"""Local model access. Only a loopback server is accepted, so nothing leaves this machine."""
import base64
import http.client
import json
import os
import re
from pathlib import Path
import socket
import threading
import time
from urllib.parse import urlsplit

CONFIG = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "lal2/sky.json"
# Measured on this computer: the first model presses the right place, the second writes better scripts.
DEFAULTS = {"url": "http://127.0.0.1:11434", "model": "qwen3-vl:4b-instruct", "writer": "gemma4:e4b", "num_ctx": 16384}


class ModelError(RuntimeError):
    pass


class Stopped(Exception):
    pass


def settings():
    values = dict(DEFAULTS)
    if CONFIG.exists():
        try:
            values.update(json.loads(CONFIG.read_text()))
        except ValueError as error:
            raise ModelError(f"{CONFIG} is not valid JSON: {error}") from error
    if os.environ.get("LAL2_SKY_MODEL"):
        values["model"] = os.environ["LAL2_SKY_MODEL"]
    if os.environ.get("LAL2_SKY_WRITER"):
        values["writer"] = os.environ["LAL2_SKY_WRITER"]
    return values


class Model:
    def __init__(self, stop=None):
        config = self.settings = settings()
        url = urlsplit(config["url"])
        if url.scheme != "http" or url.hostname not in ("127.0.0.1", "localhost", "::1"):
            raise ModelError("The model server must be on this machine (http://127.0.0.1:PORT)")
        self.host, self.port = url.hostname, url.port or 80
        self.name, self.context = config["model"], int(config["num_ctx"])
        self.stop = stop or threading.Event()
        self.calls, self.seconds, self._thinkers, self.contexts = 0, 0.0, {}, {}
        self.identity = self._identify()

    def _json(self, method, path, body=None):
        connection = http.client.HTTPConnection(self.host, self.port, timeout=15)
        try:
            connection.request(method, path, json.dumps(body) if body else None)
            response = connection.getresponse()
            data = json.loads(response.read())
            if response.status != 200:
                raise ModelError(data.get("error", f"Model server status {response.status}"))
            return data
        except (OSError, ValueError, http.client.HTTPException) as error:
            raise ModelError(f"No local model server at {self.host}:{self.port} ({error}). "
                             "Start it with: systemctl start ollama") from error
        finally:
            connection.close()

    def _identify(self):
        installed = {item["name"]: item["digest"] for item in self._json("GET", "/api/tags")["models"]}
        if self.name not in installed:
            raise ModelError(f"Model {self.name} is not installed. Installed: {', '.join(installed) or 'none'}. "
                             f"Set another vision model in {CONFIG} as {{\"model\": \"NAME\"}}")
        shown = self._json("POST", "/api/show", {"model": self.name})
        self.vision = "vision" in shown.get("capabilities", [])
        if not self.vision:
            raise ModelError(f"Model {self.name} cannot see images; Sky needs a vision model.")
        identity = {"model": self.name, "digest": installed[self.name]}
        writer = self.settings.get("writer")
        if writer == DEFAULTS["writer"] and writer not in installed:
            writer = self.settings["writer"] = None
        if writer and writer != self.name:
            if writer not in installed:
                raise ModelError(f"The script writer model {writer} in {CONFIG} is not installed")
            identity.update(writer=writer, writer_digest=installed[writer])
        return identity

    def _can_think(self, model):
        if model not in self._thinkers:
            self._thinkers[model] = "thinking" in self._json("POST", "/api/show", {"model": model}).get("capabilities", [])
        return self._thinkers[model]

    def ask(self, system, prompt, schema, images=(), max_tokens=1200, timeout=240, temperature=0.1):
        """One schema-constrained reply, parsed. Truncated or invalid output gets one retry."""
        problem = ""
        for attempt in range(2):
            text, reason = self._chat(system, prompt + problem, schema, images, max_tokens, timeout,
                                      temperature + 0.3 * attempt)
            if reason == "length":
                problem = "\n\nYour previous reply was cut off. Reply again, much shorter."
                continue
            try:
                return json.loads(text)
            except ValueError:
                problem = "\n\nReply with one valid JSON object only."
        raise ModelError("The model did not produce a usable reply")

    def write(self, system, prompt, strong=False, think=False, max_tokens=3000, timeout=240, temperature=0.1):
        """Plain source code; any design written before the code block is returned with it."""
        # Exchanging the models in graphics memory takes about 15 seconds, so the writer is called only when it matters.
        writer = strong and self.settings.get("writer") or self.name
        think = think and self._can_think(writer)
        for attempt in range(2):
            # Reasoning costs time; if it runs out of room, the second attempt goes straight to the code.
            text, reason = self._chat(system, prompt, None, (), 3600 if think and not attempt else max_tokens, timeout,
                                      temperature + 0.3 * attempt, model=writer, think=think and not attempt)
            block = re.search(r"```[ \t]*\w*[ \t]*\n(.*?)(?:\n```|\Z)", text, re.S)
            code = block.group(1) if block else text if attempt else ""
            if code.strip() and (reason != "length" or "\n```" in text[block.end(1):] if block else True):
                return (text[:block.start()].strip() if block else ""), code.strip("\n") + "\n"
        raise ModelError("The model could not finish the script; ask for a smaller piece of work")

    def _make_room(self, name):
        """Unload Sky's other model first: loading into occupied graphics memory leaves the new one several times slower."""
        others = {self.name, self.settings.get("writer")} - {name, None}
        loaded = lambda: {item["name"] for item in self._json("GET", "/api/ps").get("models") or []}
        leaving = others & loaded()
        for other in leaving:
            self._json("POST", "/api/generate", {"model": other, "keep_alive": 0})
        end = time.monotonic() + 10
        while leaving and leaving & loaded() and time.monotonic() < end and not self.stop.wait(0.1):
            pass

    def _chat(self, system, prompt, schema, images, max_tokens, timeout, temperature, model=None, think=False):
        # A changed context size reloads the model, so each model keeps one size and grows only when it must.
        # Three characters per token is a cautious estimate for mixed text and code; a picture takes about 1300.
        name = model or self.name
        needed = (len(system) + len(prompt)) // 3 + 1300 * len(images) + max_tokens + 200
        context = self.contexts.get(name) or (self.context if name == self.name else min(self.context, 8192))
        context = self.contexts[name] = self.context if needed > context else context
        self._make_room(name)
        user = {"role": "user", "content": prompt}
        if images:
            user["images"] = [base64.b64encode(image).decode() for image in images]
        body = {"model": model or self.name, "stream": True, "keep_alive": "10m",
                "messages": [{"role": "system", "content": system}, user],
                "options": {"num_ctx": context, "num_predict": max_tokens, "temperature": temperature}}
        if schema:
            body["format"] = schema
        if self._can_think(model or self.name):
            body["think"] = think
        if self.stop.is_set():
            raise Stopped()
        connection = http.client.HTTPConnection(self.host, self.port, timeout=timeout)
        finished = threading.Event()
        started = time.monotonic()
        state = {"late": False}

        def watch():
            # Closing the socket cancels generation on the server, even before the first token.
            while not finished.wait(0.05):
                state["late"] = time.monotonic() - started > timeout
                if self.stop.is_set() or state["late"]:
                    try:
                        connection.sock.shutdown(socket.SHUT_RDWR)
                    except (OSError, AttributeError):
                        pass
                    return

        text, reason = [], None
        try:
            connection.connect()
            threading.Thread(target=watch, daemon=True).start()
            connection.request("POST", "/api/chat", json.dumps(body))
            response = connection.getresponse()
            for line in response:
                part = json.loads(line)
                if part.get("error"):
                    raise ModelError(part["error"])
                text.append(part.get("message", {}).get("content", ""))
                if part.get("done"):
                    reason = part.get("done_reason", "stop")
        except (OSError, ValueError, http.client.HTTPException) as error:
            if self.stop.is_set():
                raise Stopped() from error
            raise ModelError("The model took too long" if state["late"] else f"Model call failed: {error}") from error
        finally:
            finished.set()
            connection.close()
            self.calls += 1
            self.seconds += time.monotonic() - started
        if self.stop.is_set():
            raise Stopped()
        if reason is None and state["late"]:
            raise ModelError("The model took too long")
        # Ollama ends a reply without a last message when the model only repeats itself; asking again helps.
        reason = reason or "length"
        return "".join(text), reason
