"""The program `air` with pretend_claude.py in place of Claude Code, for tests: python pretend_air.py WORDS. What the pretend one does stands in the
file that PRETEND_CLAUDE names (see there). Without that variable there is no Claude on this computer."""
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[0] = str(HERE.parents[1] / "src")              # and never the folder of the tests
from air import claude, cli                                         # noqa: E402
from air.core.claude import Claude                                  # noqa: E402

there = os.environ.get("PRETEND_CLAUDE") and str(HERE / "pretend_claude.py")
claude.program = lambda: there or ""
Claude.path = lambda self: [sys.executable, there] if there else [""]
sys.exit(cli.main())
