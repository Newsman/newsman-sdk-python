"""httpx2 is the continuation of httpx, under another package name (Python 3.11 and above).

The transports take a client of either package, and use httpx2 when both are installed.
"""

from __future__ import annotations

import asyncio
import sys
from typing import Any

import httpx
import pytest

from newsman import AsyncNewsman, Newsman, TransportError
from newsman.transport import AsyncHttpxTransport, HttpxTransport, _import_httpx

httpx2 = pytest.importorskip("httpx2")

TOKEN = "1-testkey"


def answering(seen: list[Any], module: Any = httpx2) -> Any:
    def handler(request: Any) -> Any:
        seen.append(request)

        return module.Response(200, json=[{"list_id": 1000}])

    return module.MockTransport(handler)


def test_httpx2_is_used_when_both_are_installed() -> None:
    assert _import_httpx() is httpx2
    assert HttpxTransport()._httpx is httpx2
    assert AsyncHttpxTransport()._httpx is httpx2


def test_httpx_is_used_when_httpx2_is_not_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "httpx2", None)

    assert _import_httpx() is httpx
    assert AsyncHttpxTransport()._httpx is httpx


def test_a_client_decides_which_package_the_transport_works_with() -> None:
    seen: list[Any] = []
    old = httpx.Client(transport=answering(seen, httpx))
    new = httpx2.Client(transport=answering(seen))

    assert HttpxTransport(old)._httpx is httpx
    assert HttpxTransport(new)._httpx is httpx2
    old.close()
    new.close()


def test_the_blocking_client_calls_through_an_httpx2_client() -> None:
    seen: list[Any] = []
    with httpx2.Client(transport=answering(seen)) as client:
        newsman = Newsman(TOKEN, transport=HttpxTransport(client))

        lists: Any = newsman.list.all()

        assert lists == [{"list_id": 1000}]

    assert str(seen[0].url) == "https://api.newsman.app/v2/list/all"
    assert seen[0].headers["authorization"] == f"Bearer {TOKEN}"


def test_the_async_client_calls_through_an_httpx2_client() -> None:
    seen: list[Any] = []

    async def work() -> Any:
        async with httpx2.AsyncClient(transport=answering(seen)) as client:
            newsman = AsyncNewsman(TOKEN, transport=AsyncHttpxTransport(client))

            return await newsman.list.all()

    assert asyncio.run(work()) == [{"list_id": 1000}]
    assert seen[0].method == "GET"


@pytest.mark.parametrize(
    ("error", "connection_failed", "timed_out"),
    [("ConnectError", True, False), ("ConnectTimeout", True, True), ("ReadTimeout", False, True)],
)
def test_the_errors_of_httpx2_are_told_apart(
    error: str, connection_failed: bool, timed_out: bool
) -> None:
    def failing(request: Any) -> Any:
        raise getattr(httpx2, error)("no luck", request=request)

    async def work() -> None:
        async with httpx2.AsyncClient(transport=httpx2.MockTransport(failing)) as client:
            newsman = AsyncNewsman(TOKEN, transport=AsyncHttpxTransport(client), max_retries=0)
            await newsman.list.all()

    with pytest.raises(TransportError) as raised:
        asyncio.run(work())

    assert (raised.value.connection_failed, raised.value.timed_out) == (
        connection_failed,
        timed_out,
    )
