"""Turns the parameters of a call into what goes on the wire.

NewsMAN passes every top-level scalar parameter through a JSON decode step, whatever the channel:
the text "1e3" arrives as the number 1000 and the text "null" as null. For a parameter the API
types as text only, a value that would be changed that way is sent JSON-encoded once more, so
that the decode step gives back the original text.
"""

from __future__ import annotations

import datetime
import json
from collections.abc import Mapping
from decimal import Decimal
from typing import Any
from urllib.parse import quote

from .errors import InvalidArgumentError

#: Parameters NewsMAN does not pass through the JSON decode step.
_EXEMPT = ("ip", "telephone", "phone")


def protect_text(params: Mapping[str, Any], types: Mapping[str, str]) -> dict[str, Any]:
    """Protects the text values the server would change.

    :param params: The parameters of the call
    :param types: Parameter name => JSON types joined by "|", from the registry
    """
    out = dict(params)
    for name, value in params.items():
        if not isinstance(value, str) or value == "":
            continue
        if types.get(name, "") not in ("string", "null|string"):
            continue
        if name in _EXEMPT:
            continue
        if name == "prop_value" and params.get("prop_name") in _EXEMPT:
            continue
        if _is_json_text(value):
            out[name] = to_json(value)

    return out


def to_query_string(params: Mapping[str, Any]) -> str:
    pairs: list[str] = []
    for name, value in params.items():
        if value is None:
            text = "null"
        elif value is True:
            text = "true"
        elif value is False:
            text = "false"
        elif isinstance(value, str):
            text = value
        elif isinstance(value, datetime.date):
            # A date is text for NewsMAN: "2026-12-08", "2026-12-08 09:05:07", with no quotes.
            text = str(_plain(value))
        else:
            # Numbers, and the structured values NewsMAN wants JSON-encoded in the query string.
            text = to_json(value)

        try:
            pairs.append(f"{_encode(name)}={_encode(text)}")
        except UnicodeEncodeError as error:
            raise InvalidArgumentError(
                f"The parameter {name} cannot be sent: it is not valid Unicode text."
            ) from error

    return "&".join(pairs)


def to_json(value: Any) -> str:
    """Compact JSON, the same bytes the other NewsMAN SDKs send."""
    try:
        return json.dumps(
            value,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
            default=_plain,
        )
    except (TypeError, ValueError, RecursionError) as error:
        raise InvalidArgumentError(f"The parameters cannot be encoded as JSON: {error}.") from error


def to_json_bytes(value: Any) -> bytes:
    text = to_json(value)
    try:
        return text.encode("utf-8")
    except UnicodeEncodeError as error:
        raise InvalidArgumentError(
            "The parameters cannot be sent: a value is not valid Unicode text."
        ) from error


def _plain(value: object) -> object:
    """The JSON form of the Python values the json module does not know."""
    if isinstance(value, datetime.datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, datetime.date):
        return value.isoformat()
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("a Decimal that is not a finite number has no JSON form")
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, Mapping):
        return dict(value)
    if isinstance(value, (set, frozenset)):
        raise TypeError("a set has no JSON form; pass a list")

    raise TypeError(f"a value of type {type(value).__name__} has no JSON form")


def _encode(text: str) -> str:
    """Percent-encodes like RFC 3986: everything except letters, digits and "-", "_", ".", "~"."""
    return quote(text, safe="", encoding="utf-8", errors="strict")


def _refuse_constant(name: str) -> None:
    raise ValueError(name)


def _is_json_text(value: str) -> bool:
    """True when the text is valid JSON (so the server would decode it into something else)."""
    try:
        # NaN and Infinity are not JSON, though Python reads them.
        json.loads(value, parse_constant=_refuse_constant)
    except (ValueError, RecursionError):
        return False

    return True
