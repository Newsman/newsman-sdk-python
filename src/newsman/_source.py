"""Hands the items of an input to a flow, one at a time.

A flow (see ``_flow``) cannot read its input by itself: the input of the async helpers may be an
async source (an async generator, an async database cursor), and a flow is plain code. So a flow
asks for the next item with the :class:`Next` step, and the helper that runs it answers from the
input it was given: :func:`reader` for the blocking helpers, :func:`async_reader` for the async
ones. Every other step goes to the client.
"""

from __future__ import annotations

from collections.abc import AsyncIterable, Awaitable, Callable, Iterable, Iterator
from dataclasses import dataclass
from typing import Any, Final

from .errors import InvalidArgumentError


@dataclass(frozen=True)
class Next:
    """Step: ask for the next item of the input. The answer is the item, or :data:`END`."""


class _End:
    __slots__ = ()

    def __repr__(self) -> str:
        return "END"


#: What a flow receives for :class:`Next` when the input has no more items.
END: Final = _End()


def reader(items: Iterable[Any], handle: Callable[[Any], Any], what: str) -> Callable[[Any], Any]:
    """The step handler of a blocking helper: reads ``items``, passes the rest to ``handle``.

    :param items: Anything a ``for`` loop reads
    :param handle: The ``_handle`` of the client
    :param what: The name of the input in the error message, for example "subscribers"
    :raises InvalidArgumentError: When ``items`` is not something a ``for`` loop reads
    """
    iterator = _iterator(items, what)

    def step(asked: object) -> Any:
        if isinstance(asked, Next):
            return next(iterator, END)

        return handle(asked)

    return step


def async_reader(
    items: Iterable[Any] | AsyncIterable[Any],
    handle: Callable[[Any], Awaitable[Any]],
    what: str,
) -> Callable[[Any], Awaitable[Any]]:
    """The step handler of an async helper: reads ``items``, passes the rest to ``handle``.

    :param items: Anything a ``for`` loop or an ``async for`` loop reads
    :param handle: The ``_handle`` of the async client
    :param what: The name of the input in the error message, for example "subscribers"
    :raises InvalidArgumentError: When ``items`` is neither
    """
    pull: Callable[[], Awaitable[Any]]
    if isinstance(items, AsyncIterable):
        async_iterator = items.__aiter__()

        async def pull_async() -> Any:
            try:
                return await async_iterator.__anext__()
            except StopAsyncIteration:
                return END

        pull = pull_async
    else:
        iterator = _iterator(items, what)

        async def pull_plain() -> Any:
            return next(iterator, END)

        pull = pull_plain

    async def step(asked: object) -> Any:
        if isinstance(asked, Next):
            return await pull()

        return await handle(asked)

    return step


def _iterator(items: object, what: str) -> Iterator[Any]:
    if isinstance(items, AsyncIterable):
        raise InvalidArgumentError(
            f"The {what} come from an async source: use the async client and the Async... "
            "helper for it."
        )
    try:
        return iter(items)  # type: ignore[call-overload,no-any-return]
    except TypeError:
        raise InvalidArgumentError(
            f"The {what} must be a list, a generator or anything else a for loop reads."
        ) from None
