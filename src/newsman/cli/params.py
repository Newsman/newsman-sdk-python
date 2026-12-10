"""Turns the values typed on the command line into the parameters of an API operation.

The parameter types come from the operation registry. A value is given as "name=value". Two
suffixes on the name say how to read the value: "name:json=VALUE" takes it as JSON, exactly (the
way to send null, a number as text or a nested structure), and "name:file=PATH" takes the content
of a file as text.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any

from .. import operations
from .._js import to_number, trim
from .._util import levenshtein
from .exit_code import UsageError

__all__ = ["build_params", "closest", "parse_json", "read_data"]

_SUFFIX = re.compile(r"(.+):(json|file)", re.DOTALL)
_INTEGER = re.compile(r"-?(0|[1-9][0-9]{0,17})")
_DIGITS = re.compile(r"-?[0-9]+")
#: The largest whole number JSON readers keep exact (2^53 - 1); a longer id travels as text.
_MAX_SAFE_INTEGER = 9007199254740991


def build_params(
    operation: str,
    pairs: Iterable[tuple[str, str]],
    base: Mapping[str, Any] | None = None,
    not_needed: Sequence[str] = (),
) -> dict[str, Any]:
    """The parameters of a call, from what was typed.

    :param operation: The operation id, "namespace.method"
    :param pairs: Name (with an optional suffix) and value, as typed
    :param base: Parameters given as a whole (--data); the pairs win
    :param not_needed: Required parameters that may be left out here (the paging ones, with
        --all)
    :raises UsageError: When a parameter is unknown, missing or has a value of the wrong kind
    """
    known = operations.has(operation)
    types = operations.param_types(operation)
    names = list(types)
    params: dict[str, Any] = dict(base or {})

    for typed, value in pairs:
        suffix = _SUFFIX.fullmatch(typed)
        name = typed if suffix is None else suffix.group(1)
        mode = "" if suffix is None else suffix.group(2)
        if known and name not in types:
            underscored = name.replace("-", "_")
            if underscored not in types:
                raise UsageError(_unknown_parameter(operation, name, names))
            name = underscored

        if mode == "json":
            params[name] = _parse_json_value(value, name)
        elif mode == "file":
            params[name] = _read_file(value, name)
        else:
            params[name] = _convert(value, types[name], name) if name in types else value

    if not known:
        return params
    for name in params:
        if name not in types:
            raise UsageError(_unknown_parameter(operation, name, names))

    # A required parameter that may be null is sent as null when it is not given.
    missing: list[str] = []
    for name in operations.required_params(operation):
        if name in params or name in not_needed:
            continue
        if "null" in types.get(name, "").split("|"):
            params[name] = None
        else:
            missing.append(f"--{name}")
    if missing:
        raise UsageError(
            f'{operation} needs {", ".join(missing)}. Run "newsman describe {operation}".'
        )

    return params


def read_data(value: str, read_stdin: Callable[[], str]) -> dict[str, Any]:
    """Reads the value of --data.

    :param value: A JSON object, "@path" for a file that holds one, or "-" for the standard input
    :param read_stdin: Gives everything the standard input holds
    :raises UsageError: When it is not a JSON object, or the file cannot be read
    """
    if value == "-":
        text = read_stdin()
    elif value.startswith("@"):
        text = _read_file(value[1:], "data")
    else:
        text = value
    try:
        decoded = parse_json(text)
    except ValueError:
        decoded = None  # Refused below.
    if not isinstance(decoded, dict):
        raise UsageError('--data must be a JSON object: {"name": value, ...}.')

    return decoded


def parse_json(text: str) -> Any:
    """Reads JSON as the standard defines it: NaN and Infinity, which Python accepts, are refused.

    :raises ValueError: When the text is not JSON
    """
    try:
        return json.loads(text, parse_constant=_refuse_constant)
    except RecursionError:
        raise ValueError("The JSON is nested too deep") from None


def _refuse_constant(name: str) -> Any:
    raise ValueError(f"{name} is not a JSON value")


def _convert(value: str, type_list: str, name: str) -> Any:
    types = type_list.split("|")
    # An id too long for a number is sent as the text it is.
    if "integer" in types and _INTEGER.fullmatch(value) and abs(int(value)) <= _MAX_SAFE_INTEGER:
        return int(value)
    if "number" in types and trim(value) != "":
        number = to_number(value)
        if number is not None:
            return number
    if "boolean" in types and value.lower() in ("true", "false"):
        return value.lower() == "true"
    if ("array" in types or "object" in types) and value[:1] in ("[", "{"):
        try:
            decoded = parse_json(value)
        except ValueError as error:
            if "string" not in types:
                raise UsageError(f"--{name} is not valid JSON: {error}.") from None
        else:
            if isinstance(decoded, (dict, list)):
                return decoded
    if "string" in types or ("integer" in types and _DIGITS.fullmatch(value)):
        return value
    if "null" in types and (value == "" or value.lower() == "null"):
        return None

    shown = f"{value[:40]}..." if len(value) > 40 else value
    raise UsageError(
        f'--{name} takes {type_list.replace("|", " or ")}; "{shown}" is not one. A list or an '
        f"object is written as JSON, for example --{name}='[1, 2]'."
    )


def _parse_json_value(value: str, name: str) -> Any:
    try:
        return parse_json(value)
    except ValueError as error:
        raise UsageError(f"--{name}:json is not valid JSON: {error}.") from None


def _read_file(path: str, name: str) -> str:
    try:
        # newline="": the text as it is in the file, line ends included.
        with open(path, encoding="utf-8", errors="replace", newline="") as file:
            return file.read()
    except (OSError, ValueError):
        raise UsageError(f"The file {path} given for {name} cannot be read.") from None


def _unknown_parameter(operation: str, name: str, names: Sequence[str]) -> str:
    near = closest(name, names)
    hint = "" if near is None else f' Did you mean "{near}"?'

    return (
        f'{operation} has no parameter "{name}".{hint} '
        f"Its parameters: {', '.join(names) if names else 'none'}."
    )


def closest(word: str, candidates: Iterable[str]) -> str | None:
    """The candidate closest to a mistyped word, when one is close enough."""
    best: str | None = None
    best_distance = max(2, len(word) // 3) + 1
    for candidate in candidates:
        if len(candidate) > 255 or len(word) > 255:
            continue
        distance = levenshtein(word.lower(), candidate.lower())
        if distance < best_distance:
            best = candidate
            best_distance = distance

    return best
