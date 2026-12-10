"""Small helpers shared by the parts of the SDK."""

from __future__ import annotations

import hmac
from collections.abc import Mapping
from typing import Any

from .errors import InvalidArgumentError


async def async_sleep(seconds: float) -> None:
    """Waits without blocking, under asyncio and under trio."""
    try:
        import anyio
    except ImportError:
        import asyncio

        await asyncio.sleep(seconds)
    else:
        await anyio.sleep(seconds)


def constant_time_equal(expected: str, given: str) -> bool:
    """Compares two texts in a time that does not depend on where they differ."""
    # "surrogatepass": half a surrogate pair, which is not valid Unicode, must compare as
    # different, not raise.
    return hmac.compare_digest(
        expected.encode("utf-8", "surrogatepass"), given.encode("utf-8", "surrogatepass")
    )


def is_plain_mapping(value: object) -> bool:
    return isinstance(value, Mapping)


def levenshtein(a: str, b: str) -> int:
    """How many single-character changes turn one text into the other."""
    previous = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        current = [i]
        for j in range(1, len(b) + 1):
            current.append(
                min(
                    previous[j] + 1,
                    current[j - 1] + 1,
                    previous[j - 1] + (0 if a[i - 1] == b[j - 1] else 1),
                )
            )
        previous = current

    return previous[len(b)]


def merge_params(params: Mapping[str, Any] | None, named: Mapping[str, Any]) -> dict[str, Any]:
    """The parameters of a call, given as a dict, by name, or both."""
    if params is None:
        return dict(named)
    if not isinstance(params, Mapping):
        raise InvalidArgumentError("The parameters must be a dict of parameter name => value.")
    merged = dict(params)
    merged.update(named)

    return merged
