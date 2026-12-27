"""LAL Air: a call with a model that uses the computer of its owner."""
import os
import sys

if sys.platform == "win32":
    # Windows looks for a program in the current folder first, and in a downloaded project “node” or “git” can be anything.
    os.environ["NoDefaultCurrentDirectoryInExePath"] = "1"
if sys.argv[:1] == ["-m"] and sys.path[:1] in ([""], [os.getcwd()]):
    # “python -m air”: the folder it was started in comes first, and a json.py lying there would run in place of the real one.
    del sys.path[0]

from .basics import VERSION as __version__  # noqa: E402
