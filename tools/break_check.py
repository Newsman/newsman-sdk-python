"""Checks the tests by breaking the code.

One small change at a time is made in a source file (a comparison turned around, an "and" made
an "or", a True made False...), the unit suite is run, and the change is undone. A change the
suite does not notice is a behaviour no test holds: it is listed at the end.

    uv run tools/break_check.py                    every change, every hand-written file (long)
    uv run tools/break_check.py --every 5          one change in five
    uv run tools/break_check.py --files client.py,email.py
    uv run tools/break_check.py --count            only count the changes
    uv run tools/break_check.py --from 120         go on after the first 120 chosen changes

It works on a COPY of the repository in a temporary folder, so the working copy is never edited
and other work can go on while it runs.
"""

from __future__ import annotations

import argparse
import io
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import tokenize
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

#: An operator or a word, and what it is turned into.
SWAPS = {
    "==": "!=",
    "!=": "==",
    "<=": ">",
    ">=": "<",
    "<": ">=",
    ">": "<=",
    "and": "or",
    "or": "and",
    "True": "False",
    "False": "True",
}


@dataclass(frozen=True)
class Change:
    path: Path
    line: int
    column: int
    length: int
    replacement: str
    before: str
    after: str


def sources(folder: Path) -> list[Path]:
    # The generated methods are held by the tests of the generator.
    return sorted(
        path
        for path in folder.rglob("*.py")
        if "_generated" not in path.parts and "__pycache__" not in path.parts
    )


def changes_of(path: Path) -> list[Change]:
    text = path.read_text("utf-8")
    lines = text.split("\n")
    tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    found: list[Change] = []

    def add(row: int, column: int, length: int, replacement: str) -> None:
        line = lines[row - 1]
        stripped = line.strip()
        # Imports and the lines that only say which names a module exports are not behaviour.
        if stripped.startswith(("import ", "from ", "__all__")):
            return
        changed = line[:column] + replacement + line[column + length :]
        found.append(Change(path, row, column, length, replacement, stripped, changed.strip()))

    for index, token in enumerate(tokens):
        row, column = token.start
        following = tokens[index + 1] if index + 1 < len(tokens) else None
        if token.type in (tokenize.OP, tokenize.NAME) and token.string in SWAPS:
            add(row, column, len(token.string), SWAPS[token.string])
        elif token.type == tokenize.NAME and token.string == "is" and following is not None:
            if following.string == "not" and following.start[0] == row:
                # "is not" -> "is"
                add(row, column, following.end[1] - column, "is")
            else:
                add(row, column, 2, "is not")
        elif (
            token.type == tokenize.OP
            and token.string in ("+", "-")
            and following is not None
            and following.type == tokenize.NUMBER
            and following.string == "1"
            and index > 0
            # A binary plus or minus: after a name, a number or a closing bracket.
            and (
                tokens[index - 1].type in (tokenize.NAME, tokenize.NUMBER)
                or tokens[index - 1].string in (")", "]")
            )
        ):
            add(row, column, 1, "-" if token.string == "+" else "+")

    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--every", type=int, default=1)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--from", dest="start", type=int, default=0)
    parser.add_argument("--files", default=None)
    parser.add_argument("--count", action="store_true")
    parser.add_argument(
        "--tests", default="tests/unit", help="what pytest runs: paths and options, in one text"
    )
    args = parser.parse_args()
    only = args.files.split(",") if args.files else None

    with tempfile.TemporaryDirectory(prefix="newsman-break-check-") as folder:
        copy = Path(folder) / "repo"
        shutil.copytree(
            ROOT,
            copy,
            ignore=shutil.ignore_patterns(
                ".git", ".venv", "__pycache__", ".*_cache", "dist", "htmlcov", ".env.local"
            ),
        )
        files = [
            path for path in sources(copy / "src" / "newsman") if only is None or path.name in only
        ]
        every = [change for path in files for change in changes_of(path)]
        chosen = [
            change
            for index, change in enumerate(every)
            if index % args.every == args.offset % args.every
        ][args.start :]
        print(f"{len(every)} possible changes in {len(files)} files; {len(chosen)} chosen.")
        if args.count:
            return 0

        # The copy's src comes before the installed (editable) package of the project.
        env = {**os.environ, "PYTHONPATH": str(copy / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
        command = [
            sys.executable, "-m", "pytest", *shlex.split(args.tests), "-x", "-q", "--no-header",
            "-p", "no:cacheprovider",
        ]  # fmt: skip

        sane = subprocess.run(command, cwd=copy, env=env, capture_output=True, check=False)
        if sane.returncode != 0:
            print("The suite does not pass on the unchanged code: nothing to check.")
            print(sane.stdout.decode()[-2000:])

            return 2

        survivors: list[Change] = []
        caught = hung = 0
        started = time.monotonic()
        for number, change in enumerate(chosen, start=1):
            original = change.path.read_text("utf-8")
            lines = original.split("\n")
            line = lines[change.line - 1]
            lines[change.line - 1] = (
                line[: change.column] + change.replacement + line[change.column + change.length :]
            )
            change.path.write_text("\n".join(lines), "utf-8")
            try:
                result = subprocess.run(
                    command, cwd=copy, env=env, capture_output=True, timeout=120, check=False
                )
                status: int | None = result.returncode
            except subprocess.TimeoutExpired:
                status = None
            finally:
                change.path.write_text(original, "utf-8")

            if status is None:
                hung += 1
            elif status == 0:
                survivors.append(change)
                where = change.path.relative_to(copy)
                print(
                    f"NOT NOTICED  {where}:{change.line}\n    - {change.before}\n"
                    f"    + {change.after}",
                    flush=True,
                )
            else:
                caught += 1
            if number % 25 == 0:
                seconds = round(time.monotonic() - started)
                print(
                    f"... {number}/{len(chosen)} done in {seconds} s, {len(survivors)} not noticed",
                    flush=True,
                )

        print(
            f"\n{len(chosen)} changes: {caught} noticed by the tests, {hung} made the suite hang "
            f"(noticed), {len(survivors)} not noticed."
        )

        return 0 if not survivors else 1


if __name__ == "__main__":
    sys.exit(main())
