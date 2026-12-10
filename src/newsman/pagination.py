"""How each paged operation of the API pages, and the loop that walks its pages.

NewsMAN pages in four ways: by page number (starting at 0 or at 1), by offset, and by a "before
this time" cursor. The table below is kept by hand from the parameter descriptions of the spec
and from how the real API behaves.

    from newsman import paging

    paging.operations()                    # the paged operations
    paging.describe("subscriber.search")   # how one of them pages
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, Literal, NamedTuple

from . import operations as catalogue
from ._flow import Call, Emit
from .errors import InvalidArgumentError

if TYPE_CHECKING:
    from ._flow import Flow

__all__ = ["PagingDescription", "PagingStyle", "describe", "operations", "supports"]

#: - "page": the position parameter is a page number;
#: - "offset": it is the number of items to skip;
#: - "before": it is the time of the oldest item already seen.
PagingStyle = Literal["page", "offset", "before"]


class PagingDescription(NamedTuple):
    """How one operation pages."""

    style: PagingStyle
    position_param: str
    size_param: str
    #: The first position.
    first: int
    default_size: int
    min_size: int
    max_size: int
    #: The key of the items in the answer, or None when the answer is the list itself.
    items_key: str | None


# operation => (style, position parameter, size parameter, first, default size, max size, items key)
_PAGED: dict[str, tuple[PagingStyle, str, str, int, int, int, str | None]] = {
    "coupons.getCouponCodes": ("page", "start", "limit", 1, 1000, 20000, None),
    "feeds.getFeedProducts": ("offset", "start", "limit", 0, 1000, 5000, None),
    "list.getSubscribers": ("page", "start_page", "limit", 0, 1000, 1000, None),
    "list.subscribersHistory": ("before", "before_timestamp", "count", 0, 1000, 5000, None),
    "newsletter.all": ("page", "start", "limit", 0, 100, 1000, None),
    "newsletter.subscribersHistory": ("before", "before_timestamp", "count", 0, 1000, 5000, None),
    "segment.getSubscribers": ("page", "start", "limit", 0, 1000, 1000, None),
    "sms.allCampaigns": ("page", "start", "limit", 0, 100, 1000, None),
    "sms.campaignSubscribersHistory": ("before", "before_timestamp", "count", 0, 1000, 5000, None),
    "subscriber.search": ("page", "start", "limit", 0, 1000, 1000, None),
    "transactional.accountHistory": ("before", "before_timestamp", "count", 0, 1000, 10000, None),
    "transactional.emailHistory": ("before", "before_timestamp", "count", 0, 1000, 10000, None),
    "whatsapp.listCatalogProducts": ("offset", "offset", "limit", 0, 50, 1000, "records"),
}

#: The smallest page size an operation takes, where it is not 1 (seen on the real API: "count
#: must be between 50 and 10000").
_MIN_SIZES = {
    "transactional.accountHistory": 50,
    "transactional.emailHistory": 50,
}


def operations() -> list[str]:
    """The ids of the paged operations."""
    return list(_PAGED)


def supports(operation: str) -> bool:
    return operation in _PAGED


def describe(operation: str) -> PagingDescription | None:
    """How one operation pages, or None when it does not."""
    entry = _PAGED.get(operation)
    if entry is None:
        return None

    return PagingDescription(
        style=entry[0],
        position_param=entry[1],
        size_param=entry[2],
        first=entry[3],
        default_size=entry[4],
        min_size=_MIN_SIZES.get(operation, 1),
        max_size=entry[5],
        items_key=entry[6],
    )


def paginate(operation: str, given: Mapping[str, Any], page_size: int | None) -> Flow[None]:
    """The flow behind ``newsman.paginate()``: it asks for pages and hands the items over."""
    description = describe(operation)
    if description is None:
        raise InvalidArgumentError(
            f"{operation} is not a paged operation. The paged operations are: {', '.join(_PAGED)}."
        )

    size = description.default_size if page_size is None else page_size
    if (
        not isinstance(size, int)
        or isinstance(size, bool)
        or size < description.min_size
        or size > description.max_size
    ):
        raise InvalidArgumentError(
            f"The page size of {operation} must be between {description.min_size} and "
            f"{description.max_size}."
        )

    params = dict(given)
    if description.style == "before":
        return _walk_before(operation, params, size, description)

    return _walk(operation, params, size, description)


_NUMERIC = re.compile(r"\s*[+-]?([0-9]+\.?[0-9]*|\.[0-9]+)(e[+-]?[0-9]+)?\s*", re.IGNORECASE)


def _is_numeric(value: object) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return math.isfinite(value)

    return (
        isinstance(value, str)
        and _NUMERIC.fullmatch(value) is not None
        and math.isfinite(float(value))
    )


def _number(value: Any) -> int | float:
    """The number of a numeric value; a whole one stays an int, so it is sent as "5", not "5.0"."""
    if isinstance(value, int):
        return value
    number = float(value)

    return int(number) if number == int(number) else number


def _has_fraction(value: object) -> bool:
    """True for a timestamp written with decimals (a microtime)."""
    if isinstance(value, float):
        return value != int(value)

    return isinstance(value, str) and "." in value


def _walk(
    operation: str, params: dict[str, Any], page_size: int, description: PagingDescription
) -> Flow[None]:
    # A caller may start further on by passing the position parameter.
    start = params.get(description.position_param)
    position: int | float = _number(start) if _is_numeric(start) else description.first
    params[description.size_param] = page_size

    while True:
        params[description.position_param] = position
        page = yield Call(operation, dict(params))
        if description.items_key is not None:
            page = page.get(description.items_key) or [] if isinstance(page, dict) else []

        items = _to_list(page)
        if not items:
            return
        for item in items:
            yield Emit(item)
        if len(items) < page_size:
            return

        position = math.trunc(position) + (1 if description.style == "page" else len(items))


def _walk_before(
    operation: str, params: dict[str, Any], page_size: int, description: PagingDescription
) -> Flow[None]:
    """Pages newest first with "give me what is before this timestamp".

    Several entries can carry the timestamp a page ends on (a campaign writes many in the same
    instant, and NewsMAN may compare with more digits than it returns). Asking for "before the
    last timestamp" would then skip the ones that did not fit the page. So the next page is asked
    from just after the last timestamp, and the entries already handed over are left out. Should
    NewsMAN include the timestamp itself in "before", the same page comes back; the walk notices
    and asks from the last timestamp from then on.

    More entries with one timestamp than a page holds cannot be told apart by any cursor: the
    walk moves on past them. Use a larger page size where that can happen. (With a microtime the
    walk does that itself: it asks for twice as many, up to the largest page, before it moves on.)

    The histories of a list, a newsletter and an SMS campaign carry a microtime (four decimals).
    Such a cursor behaves in its own way on the API, and the walk follows it:

    - a page holds one entry less than the count asked for, so only a page two short ends the
      walk;
    - a whole number other than 0 is answered with nothing;
    - the decimals are read as a number of 1/10000 s, so "5.777" is taken as 5.0777: a cursor
      whose fourth decimal is 0 cannot be said, and the walk never sends one;
    - the cut is about 1/10000 s earlier than the cursor: "before T + 0.0001" gives the entry at
      T only some of the time, "before T + 0.0002" always. So the walk asks from 0.0002 after the
      last entry.
    """
    position_param = description.position_param
    params[description.size_param] = page_size

    start = params.get(position_param)
    if _is_numeric(start):
        params[position_param] = _number(start)
    elif position_param in catalogue.required_params(operation):
        params[position_param] = description.first
    else:
        # Optional: left out, NewsMAN starts from now. A zero might be read as a real moment.
        params.pop(position_param, None)

    #: Timestamp and fingerprint of the entries handed over around the cursor.
    window: list[tuple[float, str]] = []
    inclusive = False
    stepped_past = False
    index = 0
    #: True once an entry carried a microtime: the cursor is then a microtime too.
    fractional = False
    #: In microtime mode: the timestamp the last page ended on.
    anchor: float | None = None
    #: In microtime mode: how many of _MICRO_STEPS were tried while the pages ended on one
    #: timestamp.
    rung = 0
    #: The count asked for: larger than the page size while the pages end on one timestamp.
    count = page_size

    while True:
        page = _to_list((yield Call(operation, dict(params))))
        if not page:
            return

        # An entry newer than the cursor means the cursor was not honoured: going on would hand
        # the same entries over again, without end.
        cursor = params.get(position_param, 0)
        newest = _timestamp_of(page[0])
        if (
            index > 0
            and _is_numeric(cursor)
            and float(cursor) > 0
            and _is_numeric(newest)
            and float(newest) > float(cursor) + 0.00001
        ):
            return

        seen = Counter(fingerprint for _, fingerprint in window)
        fresh = 0
        last: Any = None
        for item in page:
            last = item
            fingerprint = _fingerprint(item)
            if seen[fingerprint] > 0:
                seen[fingerprint] -= 1
                continue
            timestamp = _timestamp_of(item)
            if _is_numeric(timestamp):
                window.append((float(timestamp), fingerprint))
                fractional = fractional or _has_fraction(timestamp)
            fresh += 1
            index += 1
            yield Emit(item)

        # A full page can come one entry short (see above), so only a page two short is the end.
        if len(page) < count - 1:
            return
        last_timestamp = _timestamp_of(last)
        if not _is_numeric(last_timestamp):
            return
        value = _number(last_timestamp)

        if fractional or _has_fraction(last_timestamp):
            fractional = True
            if anchor is None or float(value) != anchor:
                # The walk moved on.
                anchor = float(value)
                rung = 0
                count = page_size
            elif count < description.max_size:
                # The entries around one moment fill the page: ask for more of them at once.
                count = min(description.max_size, count * 2)
            else:
                # More of them than the largest page holds: go past, a step at a time.
                rung += 1
            micro = _micro_cursor(float(value), rung)
            if micro is None:
                return
            params[position_param] = micro
            params[description.size_param] = count
            window = [entry for entry in window if value - 0.00025 <= entry[0] <= value + 0.00045]
            continue

        # Whole seconds: "before" leaves out the entries of the second itself.
        if fresh > 0:
            stepped_past = False
            params[position_param] = value if inclusive else value + 1
        elif not inclusive:
            # The page came back as it was: "before" includes the moment itself.
            inclusive = True
            params[position_param] = value
        elif not stepped_past:
            # A page full of entries with one timestamp, all handed over: go past that moment.
            stepped_past = True
            params[position_param] = value - 1
        else:
            return

        window = [entry for entry in window if value - 0.00001 <= entry[0] <= value + 1.00001]


#: How far from the last entry a microtime cursor is put, tried in this order: the first is the
#: normal one, each next one is used when a page brought nothing new.
_MICRO_STEPS = (2, 1, 0, -1)


def _micro_cursor(last: float, rung: int) -> float | None:
    """The cursor for the entries around and before a microtime, or None when every step was tried.

    A cursor whose fourth decimal is 0 is never given (NewsMAN would read "5.777" as 5.0777).
    """
    units = math.floor(last * 1e4 + 0.5)
    used = -1
    for offset in _MICRO_STEPS:
        # The normal step moves one further when it would end in a zero; the others are left out.
        candidates = (units + 2, units + 3) if offset == 2 else (units + offset,)
        cursor = next((candidate for candidate in candidates if candidate % 10 != 0), None)
        if cursor is None:
            continue
        used += 1
        if used == rung:
            return cursor / 1e4

    return None


def _timestamp_of(item: object) -> Any:
    return item.get("timestamp") if isinstance(item, dict) else None


def _fingerprint(item: object) -> str:
    return json.dumps(item, ensure_ascii=False, separators=(",", ":"), default=str)


def _to_list(value: object) -> list[Any]:
    """A list as it is; a dict keyed by anything, as the list of its values; the rest, empty."""
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        return list(value.values())

    return []
