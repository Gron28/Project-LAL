"""The owner's own Claude Code: where its program is, in which surroundings it is started, and whether they are signed in.

No sign-in, key or token is read here, and a key in the environment is taken away, so every question counts for the plan of the owner and never for a
bill of its own. The talk itself is in core/ (core/claude.py starts the program, core/talk.py speaks with it).
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

# The short names that Claude Code knows, always the newest of each kind. Sonnet is the one that thinks when nothing else was chosen.
NAMES = {"haiku": "Claude Haiku", "sonnet": "Claude Sonnet", "opus": "Claude Opus"}


def program():
    """The program of Claude Code itself, or "". What npm puts into the search path of Windows is a script around it, which cannot be stopped.
    Its own installer puts it into a folder that Windows does not search, and says so only in the terminal: it is looked for there as well."""
    own = Path.home() / ".local/bin" / ("claude.exe" if sys.platform == "win32" else "claude")
    found = shutil.which("claude") or (str(own) if own.is_file() else "")
    if found.lower().endswith((".cmd", ".bat", ".ps1")):
        found = Path(found).parent / "node_modules/@anthropic-ai/claude-code/bin/claude.exe"
        return str(found) if found.is_file() else ""
    return found


def surroundings():
    """The environment for it, without what would send the question to another account than the one the owner is signed in with."""
    return {name: value for name, value in os.environ.items()
            if name == "CLAUDE_CONFIG_DIR" or not name.upper().startswith(("ANTHROPIC_", "CLAUDE"))}


class Claude:
    """The one that was chosen, by its short name."""

    def __init__(self, name, run=subprocess.run):
        self.name, self.run = name if name in NAMES else "sonnet", run
        self.called = NAMES[self.name]
        self.signed = False
        self.used = {}                              # how much of the plan is used, from 0 to 1: {"five_hour", "seven_day"}; known after a question

    def problem(self):
        """Why it cannot be used, as the name of a sentence in speech.py, or ""."""
        if self.signed:
            return ""
        if not program():
            return "claude missing"
        try:
            done = self.run([program(), "auth", "status"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30,
                            env=surroundings(), encoding="utf-8", errors="replace", **self._hidden())
            told = json.loads(done.stdout)
        except (OSError, ValueError, subprocess.SubprocessError):
            return "claude silent"
        self.signed = told.get("loggedIn") is True and told.get("authMethod") == "claude.ai"
        return "" if self.signed else "claude signed out"

    @staticmethod
    def _hidden():
        return {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
