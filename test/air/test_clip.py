"""Copying a text. On Windows in a window station of its own, whose clipboard is not the owner's."""
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SOURCE = pathlib.Path(__file__).resolve().parents[2] / "src"
sys.path.insert(0, str(SOURCE))
from air import clip

APART = """
import ctypes, sys
sys.path.insert(0, sys.argv[1])
user, kernel = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
user.CreateWindowStationW.restype = user.GetClipboardData.restype = kernel.GlobalLock.restype = ctypes.c_void_p
user.SetProcessWindowStation.argtypes = kernel.GlobalLock.argtypes = [ctypes.c_void_p]
station = user.CreateWindowStationW(None, 0, 0x37F, None)
if not station or not user.SetProcessWindowStation(station):
    sys.exit("no station of its own")
# Windows gives the same station to every program that asks for one, so another one may be at its clipboard right now.
if not user.OpenClipboard(None):
    sys.exit("no station of its own")
user.CloseClipboard()
from air import clip
text = "one\\ntwo ¿sí? 🙂"
print(clip.copy("before"), clip.copy(text))
user.OpenClipboard(None)
print(ctypes.wstring_at(kernel.GlobalLock(user.GetClipboardData(13))) == text.replace("\\n", "\\r\\n"))
"""


class Copy(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "win32", "for Windows")
    def test_windows(self):
        done = subprocess.run([sys.executable, "-c", APART, str(SOURCE)], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20)
        if "no station" in done.stderr:
            self.skipTest("Windows gave no window station")
        self.assertEqual((done.stdout.split(), done.stderr), (["True", "True", "True"], ""))

    def test_other_systems(self):
        with tempfile.TemporaryDirectory() as folder:
            kept = pathlib.Path(folder) / "kept"
            keeper = [sys.executable, "-c", f"import sys; open({str(kept)!r}, 'wb').write(sys.stdin.buffer.read())"]
            with patch.object(sys, "platform", "linux"), patch.object(clip, "PROGRAMS", (["not-installed-77"], keeper)), \
                    patch.object(clip, "which", lambda name: name if name == sys.executable else None):
                self.assertTrue(clip.copy("ñandú\n"))
                self.assertEqual(kept.read_bytes().decode(), "ñandú\n")
            with patch.object(sys, "platform", "linux"), patch.object(clip, "PROGRAMS", (["not-installed-77"],)):
                self.assertFalse(clip.copy("lost"))


if __name__ == "__main__":
    unittest.main()
