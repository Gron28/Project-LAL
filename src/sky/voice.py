"""Hold to talk: records only while asked to, and turns the recording into text on this computer. No sound is saved."""
import base64
from concurrent.futures import ThreadPoolExecutor
import json
import locale
from pathlib import Path
import signal
import subprocess
import threading

ROOT = Path(__file__).resolve().parents[2]
HOME = ROOT / "runtime/voice"
LANGUAGES = {"en": "English", "es": "Español"}
LONGEST = 60  # seconds


def available():
    return (HOME / "bin/python").exists() and (HOME / "models").exists()


def usual_language():
    return "es" if (locale.getlocale()[0] or "").startswith("es") else "en"


class Voice:
    """start() opens the microphone, stop() closes it and gives the words to on_text(text, problem) on another thread."""

    def __init__(self, on_text, terms=(), recorder=None):
        self.on_text, self.terms = on_text, list(terms)
        self.recorder = recorder or ["pw-record", "--rate", "16000", "--channels", "1", "--format", "s16", "--media-role",
                                     "Communication", "-"]
        self.recording, self.sound, self.listener = None, b"", None
        # bwrap ends its program when the thread that started it ends, so one lasting thread owns the listener.
        self.worker = ThreadPoolExecutor(1)

    def warm(self, lang):
        """Loads the model early, so the first command is not slower than the others."""
        self.worker.submit(self._words, b"", lang)

    def start(self):
        if self.recording:
            return
        self.sound = b""
        self.recording = subprocess.Popen(self.recorder, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
        self.reader = threading.Thread(target=self._collect, args=(self.recording,), daemon=True)
        self.reader.start()

    def _collect(self, recording):
        while chunk := recording.stdout.read1(8192):
            self.sound += chunk
            if len(self.sound) > LONGEST * 32000:
                recording.send_signal(signal.SIGINT)
                break

    def stop(self, lang, use=True):
        recording, self.recording = self.recording, None
        if not recording:
            return
        recording.send_signal(signal.SIGINT)

        def finish():
            try:
                recording.wait(2)
            except subprocess.TimeoutExpired:
                recording.kill()
                recording.wait()
            self.reader.join(2)
            sound, self.sound = self._plain(self.sound), b""
            if use:
                reply = self.words(sound, lang) if len(sound) > 6400 else {"text": "", "problem": "short"}
                self.on_text(reply["text"], reply.get("problem", ""))

        threading.Thread(target=finish, daemon=True).start()

    @staticmethod
    def _plain(sound):
        """pw-record can put a file header before the samples."""
        place = sound[:4096].find(b"data") if sound[:4] in (b"RIFF", b"RF64") else -1
        if sound[:4] == b".snd":
            return sound[int.from_bytes(sound[4:8], "big"):]
        sound = sound[place + 8:] if place >= 0 else sound
        return sound[:len(sound) // 2 * 2]

    def words(self, sound, lang):
        return self.worker.submit(self._words, sound, lang).result()

    def _words(self, sound, lang):
        try:
            if self.listener is None or self.listener.poll() is not None:
                # No network, no view of personal files, and nothing it could write to.
                self.listener = subprocess.Popen(
                    ["bwrap", "--ro-bind", "/usr", "/usr", "--ro-bind", "/etc/ld.so.cache", "/etc/ld.so.cache",
                     "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64", "--symlink", "usr/bin", "/bin",
                     "--ro-bind", str(HOME), str(HOME), "--ro-bind", str(ROOT / "src/sky/ears.py"), "/ears.py",
                     "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--unshare-all", "--die-with-parent", "--clearenv",
                     "--setenv", "HOME", "/tmp", str(HOME / "bin/python"), "-I", "/ears.py", str(HOME / "models")],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            self.listener.stdin.write(json.dumps({"lang": lang, "pcm": base64.b64encode(sound).decode(), "terms": self.terms}) + "\n")
            self.listener.stdin.flush()
            return json.loads(self.listener.stdout.readline() or '{"text": "", "problem": "the listener stopped"}')
        except (OSError, ValueError) as error:
            return {"text": "", "problem": str(error)}

    def close(self):
        if self.recording:
            self.recording.kill()
            self.recording.wait()
            self.recording = None
        if self.listener and self.listener.poll() is None:
            self.listener.kill()
            self.listener.wait()
        self.worker.shutdown(wait=False, cancel_futures=True)
