"""What the unit tests share."""

from __future__ import annotations

import asyncio
import inspect
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from newsman import AsyncNewsman, Newsman
from newsman.testing import MockApi, RecordedRequest

TOKEN = "1-testkey"
ROOT = Path(__file__).resolve().parent.parent.parent

#: The two clients every behaviour is tested with.
KINDS = ("sync", "async")


def contract() -> dict[str, Any]:
    """The cases shared with the PHP and Node.js SDKs: these parameters produce this request."""
    data: dict[str, Any] = json.loads((ROOT / "tests/contract/php-sdk.json").read_text("utf-8"))

    return data


class Runner:
    """Runs the same test body against the blocking client or the async one.

    runner.run(lambda newsman: newsman.list.all())
    runner.collect(lambda newsman: newsman.paginate("subscriber.search", list_id=1))
    """

    def __init__(self, kind: str, api: MockApi | None = None, **options: Any) -> None:
        self.kind = kind
        self.api = api or MockApi()
        self.newsman: Newsman | AsyncNewsman = (
            self.api.async_client(**options) if kind == "async" else self.api.client(**options)
        )

    def client(self, **options: Any) -> Runner:
        """A runner of the same kind on the same mock, with other client settings."""
        return Runner(self.kind, self.api, **options)

    def run(self, body: Callable[[Any], Any]) -> Any:
        result = body(self.newsman)
        if inspect.isawaitable(result):
            return asyncio.run(_wait(result))

        return result

    def collect(self, body: Callable[[Any], Any], limit: int | None = None) -> list[Any]:
        """Every item of an iterator (blocking or async), or the first ``limit`` of them."""
        pages = body(self.newsman)
        if hasattr(pages, "__aiter__"):
            return asyncio.run(_collect(pages, limit))

        items: list[Any] = []
        for item in pages:
            items.append(item)
            if limit is not None and len(items) >= limit:
                break

        return items

    def raises(self, body: Callable[[Any], Any]) -> BaseException:
        """The error the body raises; fails when it raises none."""
        try:
            self.run(body)
        except Exception as error:
            return error

        raise AssertionError("Nothing was raised.")


async def _wait(awaitable: Any) -> Any:
    return await awaitable


async def _collect(pages: Any, limit: int | None) -> list[Any]:
    items: list[Any] = []
    async for item in pages:
        items.append(item)
        if limit is not None and len(items) >= limit:
            break

    return items


def method_of(newsman: Any, python_name: str) -> Callable[..., Any]:
    """The bound method of a client for "namespace.method" as Python names it."""
    namespace, _, method = python_name.partition(".")
    found: Callable[..., Any] = getattr(getattr(newsman, namespace), method)

    return found


def last(api: MockApi) -> RecordedRequest:
    """The last request the mock received; fails when nothing was sent."""
    request = api.last_request
    assert request is not None, "No request was sent."

    return request


def sleeper(kind: str) -> tuple[list[float], Callable[[float], Any]]:
    """A stand-in for the wait of a client: it records the seconds instead of waiting.

    slept, sleep = sleeper(kind)
    runner = Runner(kind, api, _sleep=sleep)
    """
    slept: list[float] = []

    def wait(seconds: float) -> None:
        slept.append(seconds)

    async def wait_async(seconds: float) -> None:
        slept.append(seconds)

    return slept, (wait_async if kind == "async" else wait)
