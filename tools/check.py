"""Runs every check of the project, the same ones CI runs.

uv run tools/check.py            everything, tests on the Python of the project
uv run tools/check.py --all      the tests also on every supported Python (3.10 to 3.15)
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PYTHONS = ("3.10", "3.11", "3.12", "3.13", "3.14", "3.15")

STEPS: list[tuple[str, list[str]]] = [
    ("Generated code is up to date", ["uv", "run", "tools/generate.py", "--check"]),
    (
        "Reference pages are up to date",
        ["uv", "run", "tools/generate_reference.py", "--check"],
    ),
    ("Coding standard: format", ["uv", "run", "ruff", "format", "--check", "."]),
    ("Coding standard: rules", ["uv", "run", "ruff", "check", "."]),
    ("Types: mypy", ["uv", "run", "mypy"]),
    ("Types: pyright", ["uv", "run", "pyright"]),
    ("Tests", ["uv", "run", "pytest"]),
]


def main() -> int:
    steps = list(STEPS)
    if "--all" in sys.argv:
        steps.pop()
        steps += [
            (
                f"Tests on Python {python}",
                ["uv", "run", "--isolated", "--python", python, "pytest"],
            )
            for python in PYTHONS
        ]

    failed: list[str] = []
    for title, command in steps:
        print(f"\n== {title}: {' '.join(command)}", flush=True)
        if subprocess.run(command, cwd=ROOT, check=False).returncode != 0:
            failed.append(title)

    print()
    if failed:
        print("FAILED: " + "; ".join(failed))

        return 1
    print("All checks passed.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
