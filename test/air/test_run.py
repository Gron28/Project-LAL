"""The program that runs all tests: it must see every failure, end in time and leave nothing running."""
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

RUNNER = Path(__file__).resolve().with_name("run.py")
MAIN = '\n\nif __name__ == "__main__":\n    unittest.main()\n'
FORGOTTEN = """import subprocess, sys, time, unittest


class Forgets(unittest.TestCase):
    def test_a_program_goes_on(self):
        subprocess.Popen([sys.executable, "-c", "import time\\nwhile True:\\n    open({!r}, 'a').write('x')\\n    time.sleep(0.02)"])
        time.sleep({})
"""
FILES = {
    "good": "import unittest\n\n\nclass Good(unittest.TestCase):\n    def test_well(self):\n        pass\n" + MAIN,
    "skipped": "import unittest\n\n\ndef setUpModule():\n    raise unittest.SkipTest('not here')\n\n\n"
               "class Not(unittest.TestCase):\n    def test_not(self):\n        pass\n" + MAIN,
    "many": "import unittest\n\n\nclass Many(unittest.TestCase):\n    pass\n\n\nfor i in range(30):\n"
            "    setattr(Many, f'test_{i:02}', lambda self, i=i: self.assertEqual([i] * 60, [i + 1] * 60))\n" + MAIN,
    "ends": "import os\nos._exit(3)\n",
    "nothing": "import unittest\n\n\nclass Nothing(unittest.TestCase):\n    def test_never(self):\n        self.fail()\n",
    "quiet": "import ctypes, sys, unittest\n\n\nclass Quiet(unittest.TestCase):\n    def test_no_loudspeaker(self):\n"
             "        if sys.platform == 'win32':\n            import winsound\n            self.assertIsNone(winsound.__spec__, 'the real one')\n"
             "            self.assertEqual(ctypes.WinDLL('winmm').waveOutOpen(), 2)\n" + MAIN,
    "forgets": FORGOTTEN.format("forgets.txt", 1) + MAIN,
    "hangs": FORGOTTEN.format("hangs.txt", 60) + MAIN}


class Runner(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder, True)

    def start(self, *names, limit=3, words=()):
        for name in names:
            (self.folder / f"test_{name}.py").write_text(FILES[name], encoding="utf-8")
        text = RUNNER.read_text(encoding="utf-8")
        self.assertIn("\nLIMIT = 300 ", text)
        (self.folder / "run.py").write_text(text.replace("\nLIMIT = 300 ", f"\nLIMIT = {limit} "), encoding="utf-8")
        process = subprocess.Popen([sys.executable, "run.py", *words], cwd=self.folder, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   encoding="utf-8")
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        return process

    def assertAtRest(self, name):
        """The program that the test forgot has written, and writes no more."""
        file = self.folder / name
        size = file.stat().st_size
        time.sleep(0.3)
        self.assertEqual((size > 0, file.stat().st_size), (True, size))

    def test_every_failure_is_named(self):
        process = self.start("good", "skipped", "many", "ends", "nothing", limit=30)
        said = process.communicate(timeout=60)[0]
        self.assertEqual(process.returncode, 1)
        for line in (r"ok +test_good\.py +1 tests", r"ok +test_skipped\.py +0 tests .* OK \(skipped=1\)",
                     r"WRONG test_many\.py +30 tests .* FAILED \(failures=30\)", r"WRONG test_ends\.py .* it ended with status 3",
                     r"WRONG test_nothing\.py .* no test was run",
                     r"31 tests in 5 files, 1 skipped, 3 files with failures\n  test_\w+\.py\n  test_\w+\.py\n  test_\w+\.py\n$"):
            self.assertRegex(said, line)
        for i in range(30):
            self.assertIn(f"\nFAIL: test_{i:02} ", said)

    def test_all_well(self):
        process = self.start("good", "many", words=["good"])
        self.assertIn("1 tests in 1 files, 0 skipped, 0 files with failures", process.communicate(timeout=60)[0])
        self.assertEqual(process.returncode, 0)

    def test_no_test_reaches_the_loudspeaker(self):
        shutil.copytree(RUNNER.with_name("silent"), self.folder / "silent")
        process = self.start("quiet")
        said = process.communicate(timeout=30)[0]
        self.assertEqual((process.returncode, "1 tests in 1 files, 0 skipped, 0 files with failures" in said), (0, True), said)

    def test_a_name_that_no_file_has(self):
        process = self.start("good", words=["good", "goood"])
        self.assertIn("“goood”", process.communicate(timeout=60)[0])
        self.assertEqual(process.returncode, 1)

    def test_nothing_goes_on_after_the_end(self):
        """Neither what a finished test forgot, which nobody waits for, nor what a test left that did not finish."""
        process = self.start("forgets", "hangs", limit=5)
        said = process.communicate(timeout=60)[0]
        self.assertRegex(said, r"ok +test_forgets\.py +1 tests")
        self.assertRegex(said, r"WRONG test_hangs\.py .* not finished after 5 s")
        self.assertAtRest("forgets.txt")
        self.assertAtRest("hangs.txt")

    def test_nothing_goes_on_when_the_owner_stops_it(self):
        process, file = self.start("hangs", limit=300), self.folder / "hangs.txt"
        end = time.monotonic() + 30
        while not (file.exists() and file.stat().st_size) and time.monotonic() < end:
            time.sleep(0.05)
        process.send_signal(signal.SIGTERM if sys.platform == "win32" else signal.SIGINT)
        process.wait(10)
        self.assertAtRest("hangs.txt")


if __name__ == "__main__":
    unittest.main()
