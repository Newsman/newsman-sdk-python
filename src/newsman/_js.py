"""How JavaScript reads and writes numbers and trims text.

The NewsMAN SDKs must give the same text for the same input, whatever the language. Python and
JavaScript write some numbers differently (``1.0`` and ``1``, ``1e-07`` and ``1e-7``): the parts
that print values for a browser, or that read what NewsMAN posts, go through these helpers.
"""

from __future__ import annotations

import math
import re
from decimal import Decimal
from typing import TypeGuard

#: What JavaScript's ``trim()`` removes: its white space and its line ends.
_SPACE = "\t\n\v\f\r \xa0" + "".join(
    map(chr, (0x1680, *range(0x2000, 0x200B), 0x2028, 0x2029, 0x202F, 0x205F, 0x3000, 0xFEFF))
)

_DECIMAL = re.compile(r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_WHOLE = re.compile(r"[+-]?[0-9]+")
_BASED = re.compile(r"0(?:[xX][0-9a-fA-F]+|[oO][0-7]+|[bB][01]+)")


def trim(text: str) -> str:
    """The text without the white space around it, as JavaScript's ``trim()`` gives it."""
    return text.strip(_SPACE)


def is_number(value: object) -> TypeGuard[int | float]:
    """True for an int or a float; False for a bool, which Python counts among the ints."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def number_text(value: float) -> str:
    """A number as JavaScript writes it: ``1.0`` is "1", ``1e-07`` is "1e-7", ``1e21`` "1e+21".

    A whole number (``int``) is written with all its digits, whatever its size.
    """
    if isinstance(value, int):
        return str(int(value))
    if math.isnan(value):
        return "NaN"
    if math.isinf(value):
        return "Infinity" if value > 0 else "-Infinity"
    if value == 0:
        return "0"

    # repr() gives the shortest digits that read back as the same number, which is what
    # JavaScript prints too; only where the decimal point goes differs.
    sign, digits, exponent = Decimal(repr(value)).as_tuple()
    assert isinstance(exponent, int)  # A finite number has one.
    text = "".join(map(str, digits))
    stripped = text.rstrip("0")
    exponent += len(text) - len(stripped)
    count = len(stripped)
    point = count + exponent  # The value is 0.<stripped> x 10^point.

    if count <= point <= 21:
        body = stripped + "0" * (point - count)
    elif 0 < point <= 21:
        body = f"{stripped[:point]}.{stripped[point:]}"
    elif -6 < point <= 0:
        body = "0." + "0" * -point + stripped
    else:
        power = point - 1
        mantissa = stripped[0] + (f".{stripped[1:]}" if count > 1 else "")
        body = f"{mantissa}e{'+' if power >= 0 else '-'}{abs(power)}"

    return f"-{body}" if sign else body


def to_number(text: str) -> int | float | None:
    """The number a text holds, as JavaScript's ``Number(text)`` reads it.

    None when the text is not a finite number. Blank text is not a number here.
    """
    value = trim(text)
    if _WHOLE.fullmatch(value):
        try:
            return int(value)
        except ValueError:
            pass  # More digits than Python turns into an int: read below, as JavaScript does.
    if _DECIMAL.fullmatch(value):
        number = float(value)

        return number if math.isfinite(number) else None
    if _BASED.fullmatch(value):
        return int(value, 0)

    return None
