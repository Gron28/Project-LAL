"""All tests of LAL Air, several files at a time: python test/air/run.py [WORD ...]

With words, only the files with one of them in the name. They need no network, no model and no visible window. What needs more is named live_*.py.
"""
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
LIMIT = 300         # seconds for one file


def leash(process):
    """A way to end a program together with all that it started. On Windows this happens also when this program itself is ended."""
    if sys.platform != "win32":
        def end():
            try:
                os.killpg(process.pid, 9)
            except ProcessLookupError:
                pass                    # it left nothing behind
        return end
    import ctypes
    kernel, limits = ctypes.WinDLL("kernel32"), (ctypes.c_uint32 * 36)()
    kernel.CreateJobObjectW.restype = ctypes.c_void_p
    job = ctypes.c_void_p(kernel.CreateJobObjectW(None, None))
    limits[4] = 0x2000                  # all in it end when it is closed
    kernel.SetInformationJobObject(job, 9, limits, ctypes.sizeof(limits))
    kernel.AssignProcessToJobObject(job, ctypes.c_void_p(int(process._handle)))
    return lambda: kernel.CloseHandle(job)


def without_claude(folder):
    """The search path with something in front that is called claude and does nothing. No test may ever reach the real one: it would answer, and that
    counts for the plan of the owner of this computer."""
    windows = sys.platform == "win32"
    file = pathlib.Path(folder) / ("claude.cmd" if windows else "claude")
    file.write_text("@exit /b 1\n" if windows else "#!/bin/sh\nexit 1\n", encoding="ascii")
    file.chmod(0o755)
    return os.pathsep.join((str(folder), os.environ.get("PATH", "")))


class Run:
    """The tests of one file."""

    def __init__(self, path):
        # Not a pipe: a program that a test forgot would keep it open, and nobody would see the end.
        self.name, self.began, self.written = path.name, time.monotonic(), tempfile.TemporaryFile()
        # What a test keeps goes into a folder that ends with it, and never into the one of the LAL Air that the owner of this computer uses.
        self.home = tempfile.TemporaryDirectory(prefix="lal-air-test-", ignore_cleanup_errors=True)
        self.shield = tempfile.TemporaryDirectory(prefix="lal-air-test-", ignore_cleanup_errors=True)
        self.process = subprocess.Popen([sys.executable, path], stdin=subprocess.DEVNULL, stdout=self.written, stderr=subprocess.STDOUT,
                                        env={"LAL_AIR_HOME": self.home.name, **os.environ, "PYTHONIOENCODING": "utf-8",
                                             "PATH": without_claude(self.shield.name),
                                             "PYTHONPATH": os.pathsep.join(filter(None, (str(HERE / "silent"), os.environ.get("PYTHONPATH"))))},
                                        start_new_session=True)
        self.end = leash(self.process)

    def over(self):
        return self.process.poll() is not None or time.monotonic() - self.began > LIMIT

    def result(self):
        """(how many tests ran, how many were skipped, whether all is well, how it ended, what it wrote)"""
        status = self.process.poll()
        self.end()
        self.process.wait()
        self.home.cleanup()
        self.shield.cleanup()
        with self.written:
            self.written.seek(0)
            output = self.written.read().decode("utf-8", "replace").replace("\r\n", "\n").strip()
        ran = re.findall(r"^Ran (\d+) tests? in .*\n+(.+)", output, re.M)
        count, ending = (int(ran[-1][0]), ran[-1][1]) if ran else (0, f"it ended with status {status}")
        skipped = sum(map(int, re.findall(r"skipped=(\d+)", ending)))
        if status is None:
            ending = f"not finished after {LIMIT} s"
        elif status == count == skipped == 0:
            status, ending = 1, "no test was run"
        return count, skipped, status == 0, ending, output


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    files, words = sorted(HERE.glob("test_*.py")), sys.argv[1:] or ["test_"]
    for word in words:
        if not any(word in path.name for path in files):
            print(f"No test file has “{word}” in its name.")
            return True
    files = [path for path in files if any(word in path.name for word in words)]
    waiting, running, wrong, total, left_out = files[:], [], [], 0, 0
    try:
        while waiting or running:
            while waiting and len(running) < max(2, (os.cpu_count() or 4) // 2):        # half of the processor stays free for the owner
                running.append(Run(waiting.pop(0)))
            time.sleep(0.05)
            for each in [each for each in running if each.over()]:
                running.remove(each)
                count, skipped, good, ending, output = each.result()
                total, left_out = total + count, left_out + skipped
                print(f"{'ok   ' if good else 'WRONG'} {each.name:32} {count:4} tests {time.monotonic() - each.began:6.1f} s  {ending}", flush=True)
                if not good:
                    wrong.append((each.name, output))
    finally:
        for each in running:
            each.end()
    if wrong and len(files) > len(wrong):           # beside others a slow computer can be too late for a test; alone it counts
        print("Once more, one at a time:")
        again, wrong = [name for name, _ in wrong], []
        for name in again:
            each = Run(HERE / name)
            try:
                while not each.over():
                    time.sleep(0.05)
            except BaseException:
                each.end()
                raise
            _, _, good, ending, output = each.result()
            print(f"{'ok   ' if good else 'WRONG'} {name:32} {time.monotonic() - each.began:17.1f} s  {ending}", flush=True)
            if not good:
                wrong.append((name, output))
    for name, output in wrong:
        print(f"\n===== {name}", *re.findall(r"^(?:FAIL|ERROR): .+", output, re.M), "", output[-4000:], sep="\n")
    print(f"\n{total} tests in {len(files)} files, {left_out} skipped, {len(wrong)} files with failures", *(name for name, _ in wrong), sep="\n  ")
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main())
