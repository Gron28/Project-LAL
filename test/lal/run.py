"""Runs LAL's tests, each file by itself: python test/lal/run.py. Air's are in test/air/run.py."""
from pathlib import Path
import subprocess
import sys

files = sorted(Path(__file__).parent.glob("test_*.py"))
failed = [file.name for file in files if subprocess.run([sys.executable, str(file)]).returncode]
print(f"{len(files) - len(failed)} of {len(files)} files passed" + "".join(f"\n  failed: {name}" for name in failed))
sys.exit(bool(failed))
