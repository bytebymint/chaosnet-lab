"""Launch ChaosNet directly from a source checkout.

This keeps the repository usable without requiring an editable install first.
The installer creates a virtual environment; this runner prefers that
environment when it exists and otherwise uses the current Python interpreter.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def main() -> int:
    root = Path(__file__).resolve().parent
    os.chdir(root)
    if os.name == "nt":
        candidate = root / ".venv" / "Scripts" / "python.exe"
    else:
        candidate = root / ".venv" / "bin" / "python"
    interpreter = str(candidate) if candidate.exists() else sys.executable
    return subprocess.call([interpreter, "-m", "chaosnet", *sys.argv[1:]], cwd=root)


if __name__ == "__main__":
    raise SystemExit(main())
