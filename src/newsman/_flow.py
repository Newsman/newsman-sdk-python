"""Runs the same logic with a blocking client and with an async one.

Everything the SDK decides (when to retry, how a paged operation is walked, how an import is cut
in pieces) is written once, as a generator that asks for work with ``yield`` and gets the result
back: "make this HTTP call", "wait this long", "hand this item over". Such a generator is called
a flow here. It never touches the network or the clock itself, so one of the two small loops below
can run it: :func:`run` for the blocking client, :func:`arun` for the async one.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable, Generator, Iterator
from dataclasses import dataclass
from typing import Any, TypeVar

T = TypeVar("T")

#: A flow: yields steps, receives their results, returns T.
Flow = Generator[Any, Any, T]


@dataclass(frozen=True)
class Emit:
    """Hands one item over to whoever iterates the flow."""

    item: Any


@dataclass(frozen=True)
class Sleep:
    """Waits."""

    seconds: float


@dataclass(frozen=True)
class Call:
    """Calls one API operation through the client (retries and rate limits included)."""

    operation: str
    params: dict[str, Any]
    csv: bool = False


def run(flow: Flow[T], handle: Callable[[Any], Any]) -> T:
    """Runs a flow to its end. ``handle(step)`` does one step and returns its result."""
    try:
        step = next(flow)
        while True:
            try:
                result = handle(step)
            except Exception as error:  # noqa: BLE001 - the flow decides what to do with it
                step = flow.throw(error)
            else:
                step = flow.send(result)
    except StopIteration as stop:
        value: T = stop.value

        return value
    finally:
        flow.close()


async def arun(flow: Flow[T], handle: Callable[[Any], Awaitable[Any]]) -> T:
    """The async twin of :func:`run`."""
    try:
        step = next(flow)
        while True:
            try:
                result = await handle(step)
            except Exception as error:  # noqa: BLE001 - the flow decides what to do with it
                step = flow.throw(error)
            else:
                step = flow.send(result)
    except StopIteration as stop:
        value: T = stop.value

        return value
    finally:
        flow.close()


def iterate(flow: Flow[Any], handle: Callable[[Any], Any]) -> Iterator[Any]:
    """Runs a flow that hands items over (:class:`Emit`), as an iterator."""
    try:
        step = next(flow)
        while True:
            if isinstance(step, Emit):
                yield step.item
                step = next(flow)
                continue
            try:
                result = handle(step)
            except Exception as error:  # noqa: BLE001 - the flow decides what to do with it
                step = flow.throw(error)
            else:
                step = flow.send(result)
    except StopIteration:
        return
    finally:
        flow.close()


async def aiterate(flow: Flow[Any], handle: Callable[[Any], Awaitable[Any]]) -> AsyncIterator[Any]:
    """The async twin of :func:`iterate`."""
    try:
        step = next(flow)
        while True:
            if isinstance(step, Emit):
                yield step.item
                step = next(flow)
                continue
            try:
                result = await handle(step)
            except Exception as error:  # noqa: BLE001 - the flow decides what to do with it
                step = flow.throw(error)
            else:
                step = flow.send(result)
    except StopIteration:
        return
    finally:
        flow.close()
