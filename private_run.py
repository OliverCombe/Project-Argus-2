"""Start a project maintenance script with private file creation defaults."""
import os
import sys
from pathlib import Path

from security.storage import private_creation


def main():
    root = Path(__file__).resolve().parent
    if len(sys.argv) < 2:
        raise SystemExit("Usage: python private_run.py SCRIPT.py [arguments...]")
    script = (root / sys.argv[1]).resolve()
    if (
        script.parent != root
        or script.suffix != ".py"
        or not script.is_file()
        or script == Path(__file__).resolve()
    ):
        raise SystemExit("Expected a Python script in the project root.")
    private_creation()
    os.execv(sys.executable, [sys.executable, str(script), *sys.argv[2:]])


if __name__ == "__main__":
    main()
