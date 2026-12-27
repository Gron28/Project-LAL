"""The check for the owner before the first call: do the eyes, the hands and the connection to Claude work on this computer? Windows only.

    python test/air/live_core.py

It uses the real screen for about a minute, with small windows of its own. Then it starts Claude Code, waits until that has asked for our tools, and
ends it. No question goes to a model, so nothing of a plan is used. The parts can also be started alone: live_see.py --real, live_hands.py, and
python -m air.core.claude in the folder src.
"""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
SRC = HERE.parents[1] / "src"
PARTS = (
    ("The eyes", [HERE / "live_see.py", "--real"], HERE, 150, "opens a few small windows of its own and looks at them"),
    ("The hands", [HERE / "live_hands.py"], HERE, 150, "clicks, draws and types in a practice window of its own"),
    ("The connection to Claude", ["-m", "air.core.claude"], SRC, 180, "starts Claude Code and ends it again, without a question to it"),
)
HELLO = """LAL Air checks itself. It takes about two minutes and has three parts:
{parts}

Nothing of yours is opened, changed or sent, and no tokens are used.
Please leave the mouse and the keyboard alone until the end. If you need the computer, move the mouse: that stops the hands at once.

Press Enter to begin, or Ctrl+C to leave: """


def main():
    if sys.platform != "win32":
        sys.exit("This check needs Windows.")
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    input(HELLO.format(parts="\n".join(f"  {number}. {name}: it {what}." for number, (name, *_, what) in enumerate(PARTS, 1))))
    results = []
    for name, command, folder, limit, _ in PARTS:
        print(f"\n===== {name}", flush=True)
        try:
            # Each part asks for an Enter of its own when it is started alone.
            done = subprocess.run([sys.executable, *map(str, command)], cwd=folder, input="\n", text=True, encoding="utf-8", errors="replace",
                                  timeout=limit, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
            results.append((name, done.returncode == 0, ""))
        except subprocess.TimeoutExpired:
            results.append((name, False, f" It did not end within {limit} seconds."))
        except KeyboardInterrupt:
            print("\nStopped.")
            return 1
    print("\n===== Result")
    for name, good, why in results:
        print(f"{'OK      ' if good else 'NOT OK  '} {name}.{why}")
    if all(good for _, good, _ in results):
        print("\nEverything answers. You can start the call.")
        return 0
    print("\nPlease copy everything in this window and give it to Claude. The lines with FAIL, WRONG or NOT say what is wrong.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
