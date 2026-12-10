"""Reads the subscribers of a file given to "newsman import"."""

from __future__ import annotations

import contextlib
import os
import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, TypeGuard

from .._js import trim
from ..download import _CsvParser
from .exit_code import UsageError
from .params import parse_json

__all__ = ["FileCounters", "subscribers_from_file"]

#: Characters read from a CSV file at a time.
_PIECE = 65536
_LINE_END = re.compile(r"[\r\n]")
_STANDARD_COLUMNS = ("email", "firstname", "lastname", "ip")


@dataclass
class FileCounters:
    """Counted while a file is read."""

    #: The rows handed over.
    read: int = 0
    #: The rows left out for having no email.
    skipped: int = 0


def subscribers_from_file(path: str, counters: FileCounters) -> Iterator[dict[str, Any]]:
    """Reads the subscribers of a CSV, JSON Lines or JSON file, one at a time.

    :param path: The file; its extension says what it holds (.json, .jsonl, .ndjson, anything
        else is CSV)
    :param counters: Counts the rows read and the rows skipped, as the file is read
    :raises UsageError: While iterating, when the file does not hold subscribers
    """
    extension = os.path.splitext(path)[1][1:].lower()
    if extension == "json":
        return _from_json(path, counters)
    if extension in ("jsonl", "ndjson"):
        return _from_json_lines(path, counters)

    return _from_csv(path, counters)


def _has_email(row: object) -> TypeGuard[dict[str, Any]]:
    if not isinstance(row, dict):
        return False
    email = row.get("email")

    return isinstance(email, str) and trim(email) != ""


def _from_json(path: str, counters: FileCounters) -> Iterator[dict[str, Any]]:
    decoded: Any = None
    # What cannot be read as JSON is refused below.
    with (
        contextlib.suppress(OSError, ValueError),
        open(path, encoding="utf-8", errors="replace") as file,
    ):
        decoded = parse_json(file.read())
    if not isinstance(decoded, (dict, list)):
        raise UsageError(f"The file {path} is not a JSON list of subscribers.")

    for row in decoded.values() if isinstance(decoded, dict) else decoded:
        if _has_email(row):
            counters.read += 1
            yield row
        else:
            counters.skipped += 1


def _from_json_lines(path: str, counters: FileCounters) -> Iterator[dict[str, Any]]:
    with open(path, encoding="utf-8", errors="replace") as file:
        for line_number, line in enumerate(file, 1):
            if trim(line) == "":
                continue
            row: Any = None
            # What is not JSON is refused below.
            with contextlib.suppress(ValueError):
                row = parse_json(line)
            if not isinstance(row, (dict, list)):
                raise UsageError(f"Line {line_number} of {path} is not a JSON object.")
            if _has_email(row):
                counters.read += 1
                yield row
            else:
                counters.skipped += 1


def _from_csv(path: str, counters: FileCounters) -> Iterator[dict[str, Any]]:
    """A byte order mark is skipped; the separator is the one the header line uses most."""
    parser: _CsvParser | None = None
    columns: list[str] | None = None

    def rows_of(rows: list[list[str]]) -> Iterator[dict[str, Any]]:
        nonlocal columns
        for cells in rows:
            if columns is None:
                columns = [_column(cell) for cell in cells]
                if "email" not in columns:
                    raise UsageError(
                        f"The first line of {path} must name the columns, and one of them must "
                        'be "email".'
                    )
                continue
            row = {
                column: value
                for column, value in zip(columns, cells, strict=False)
                if column != "" and value != ""
            }
            email = trim(row.get("email", ""))
            if email == "":
                counters.skipped += 1
                continue
            row["email"] = email
            counters.read += 1
            yield row

    pending = ""
    first = True
    # newline="": the line ends as they are in the file; the parser reads them itself.
    with open(path, encoding="utf-8", errors="replace", newline="") as file:
        while True:
            text = file.read(_PIECE)
            if text == "":
                break
            if first:
                first = False
                text = text.removeprefix("﻿")
            if parser is None:
                # The separator is chosen from the whole first line.
                pending += text
                end = _LINE_END.search(pending)
                if end is None:
                    continue
                parser = _CsvParser(_separator_of(pending[: end.start()]))
                text = pending
                pending = ""
            yield from rows_of(parser.push(text))

    if parser is None:
        if pending == "":
            raise UsageError(f"The file {path} is empty.")
        parser = _CsvParser(_separator_of(pending))
        yield from rows_of(parser.push(pending))
    yield from rows_of(parser.end())
    if columns is None:
        raise UsageError(f"The file {path} is empty.")


def _column(cell: str) -> str:
    name = trim(cell)
    lower = name.lower()

    return lower if lower in _STANDARD_COLUMNS else name


def _separator_of(header_line: str) -> str:
    separator = ","
    for candidate in (";", "\t"):
        if header_line.count(candidate) > header_line.count(separator):
            separator = candidate

    return separator
