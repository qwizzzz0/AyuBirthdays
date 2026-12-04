"""Единая воспроизводимая проверка AyuBirthdays для локального запуска и CI."""

import subprocess
import sys
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def run(*args):
    print("\n> " + " ".join(str(part) for part in args), flush=True)
    environment = os.environ.copy()
    environment["PYTHONUTF8"] = "1"
    subprocess.run(args, cwd=ROOT, check=True, env=environment)


def main():
    run(sys.executable, "build_plugin.py")
    run(sys.executable, "-m", "py_compile", "build_plugin.py", "build_index.py",
        "verify_project.py", "src/ayubirthdays.py", "src/ayubirthdays_core.py",
        "dist/ayubirthdays.py")
    run(sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v")
    run(sys.executable, "build_index.py")
    run(sys.executable, "build_index.py", "--check")


if __name__ == "__main__":
    main()
