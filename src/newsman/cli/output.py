"""Where the tool writes, and how it prints values, tables and long texts."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from typing import Any, Protocol

from .._js import is_number, number_text, trim

__all__ = ["Output", "TextSink", "cell", "encode", "shell_quote", "wrap"]

_CONTROL = re.compile(r"[\x00-\x1f\x7f]+")
_LINE_END = re.compile(r"\r\n|\r|\n")
_SHELL_SAFE = re.compile(r"[A-Za-z0-9_@%+=:,./-]+")


class TextSink(Protocol):
    """Where the tool writes: anything with a ``write()`` that takes text, as ``sys.stdout``."""

    def write(self, text: str, /) -> object: ...


class Output:
    """Writes the results to the standard output and the messages to the standard error.

    :param stdout: Where the results go
    :param stderr: Where the notes and the errors go
    """

    def __init__(self, stdout: TextSink, stderr: TextSink) -> None:
        self.stdout = stdout
        self._stderr = stderr
        #: Print no notes, only results and errors.
        self.quiet = False

    def write(self, text: str) -> None:
        """Writes a result."""
        self.stdout.write(text)

    def line(self, text: str = "") -> None:
        self.stdout.write(text + "\n")

    def note(self, text: str) -> None:
        """Writes a note for the person at the keyboard. Left out with --quiet."""
        if not self.quiet:
            self._stderr.write(text + "\n")

    def error(self, text: str) -> None:
        self._stderr.write(text + "\n")

    def json(self, value: Any, compact: bool = False) -> None:
        self.line(encode(value, compact))

    def table(self, headers: Sequence[str], rows: Sequence[Sequence[str]]) -> None:
        """Writes rows as an aligned table."""
        every = [headers, *rows]
        widths: dict[int, int] = {}
        for row in every:
            for column, value in enumerate(row):
                widths[column] = max(widths.get(column, 0), len(value))
        last = len(headers) - 1
        for row in every:
            line = "".join(
                value if column == last else value + " " * (widths[column] - len(value) + 2)
                for column, value in enumerate(row)
            )
            self.line(line.rstrip())


def encode(value: Any, compact: bool = False) -> str:
    """A value as JSON: on one line, or spread over lines with four spaces of indent."""
    if compact:
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))

    return json.dumps(value, ensure_ascii=False, indent=4)


def cell(value: object) -> str:
    """Makes a value of an API answer safe to print on a terminal, on one line."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return ""
    if isinstance(value, str):
        text = value
    elif is_number(value):
        text = number_text(value)
    else:
        text = encode(value, True)

    return _CONTROL.sub(" ", text)


def wrap(text: str, indent: str) -> str:
    """Breaks a text into lines of about 100 characters, each starting with the indent."""
    limit = max(40, 100 - len(indent))
    paragraphs: list[str] = []
    for paragraph in _LINE_END.split(trim(text)):
        lines: list[str] = []
        current = ""
        for word in cell(paragraph).split(" "):
            if current != "" and len(current) + 1 + len(word) > limit:
                lines.append(current)
                current = word
            else:
                current = word if current == "" else f"{current} {word}"
        lines.append(current)
        paragraphs.append(indent + ("\n" + indent).join(lines))

    return "\n".join(paragraphs)


def shell_quote(value: str) -> str:
    """A value as it is typed in a shell: in single quotes when it needs them."""
    if _SHELL_SAFE.fullmatch(value):
        return value

    return "'" + value.replace("'", "'\\''") + "'"
