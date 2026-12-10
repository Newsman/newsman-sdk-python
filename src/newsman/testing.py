"""Helpers for the tests of an application that uses the SDK. Nothing leaves the machine.

    from newsman.testing import MockApi

    api = MockApi()
    api.reply([{"list_id": "1", "list_name": "Main", "list_type": "newsletter"}])
    newsman = api.client()

    newsman.list.all()
    assert api.last_request.operation == "list.all"

For async code use ``api.async_client()``; the queue and the recorded requests are the same.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qsl, urlsplit

from .client import AsyncNewsman, Newsman
from .errors import TransportError
from .transport import HttpRequest, HttpResponse

__all__ = ["MockApi", "RecordedRequest"]


@dataclass(frozen=True)
class RecordedRequest:
    """One request the client made."""

    method: str
    url: str
    #: The operation id worked out from the URL, for example "list.all".
    operation: str
    #: Header name (lower case) => value.
    headers: dict[str, str]
    #: The JSON body of a POST; None for a GET.
    body: str | None
    #: The parameters as the server would read them: the decoded JSON body of a POST, or the
    #: query string of a GET with every value still text.
    params: dict[str, Any] = field(default_factory=dict)
    #: Seconds the call was allowed to take.
    timeout: float = 0.0


Handler = Callable[[RecordedRequest], Any]


class _AsyncSide:
    """The async face of a MockApi: the transport of ``api.async_client()``."""

    def __init__(self, api: MockApi) -> None:
        self._api = api

    async def send(self, request: HttpRequest, timeout: float) -> HttpResponse:
        return self._api.send(request, timeout)


class MockApi:
    """Stands in for the NewsMAN API: answers with queued responses and records what was sent."""

    def __init__(self) -> None:
        #: Every request sent, oldest first.
        self.requests: list[RecordedRequest] = []
        self._queue: list[HttpResponse | TransportError | Handler] = []
        self._fallback: Handler | None = None
        #: The transport to pass to ``AsyncNewsman(transport=...)``.
        self.async_transport = _AsyncSide(self)

    def reply(self, result: Any) -> MockApi:
        """Queues a successful answer: HTTP 200 with the JSON-encoded result."""
        return self.reply_raw(200, json.dumps(result))

    def reply_error(self, code: int, message: str, status: int = 400) -> MockApi:
        """Queues an API error, the way NewsMAN returns it: HTTP 400 with the error envelope."""
        return self.reply_raw(status, json.dumps({"err": True, "message": message, "code": code}))

    def reply_csv(self, text: str) -> MockApi:
        """Queues a CSV answer."""
        return self.reply_raw(200, text, {"content-type": "text/csv;charset=UTF-8"})

    def reply_raw(self, status: int, body: str, headers: dict[str, str] | None = None) -> MockApi:
        """Queues a raw HTTP response."""
        names = {"content-type": "application/json"} if headers is None else headers
        self._queue.append(
            HttpResponse(status, {name.lower(): value for name, value in names.items()}, body)
        )

        return self

    def fail(
        self,
        message: str = "The request to api.newsman.app failed: connection reset.",
        *,
        connection_failed: bool = False,
        timed_out: bool = False,
        code: str = "ConnectionResetError",
    ) -> MockApi:
        """Queues a network failure: the call raises a TransportError.

        :param connection_failed: True for a failure to connect, when nothing was sent (the only
            failure after which the SDK tries a write again)
        :param timed_out: True for a call stopped by the timeout
        """
        self._queue.append(
            TransportError(
                message,
                code="TIMEOUT" if timed_out else code,
                connection_failed=connection_failed,
                timed_out=timed_out,
            )
        )

        return self

    def reply_with(self, handler: Handler) -> MockApi:
        """Queues a function that works out the result of the next request."""
        self._queue.append(handler)

        return self

    def always(self, handler: Handler) -> MockApi:
        """Answers every request for which nothing is queued. Without it such a request raises."""
        self._fallback = handler

        return self

    @property
    def last_request(self) -> RecordedRequest | None:
        """The last request sent, or None when nothing was sent."""
        return self.requests[-1] if self.requests else None

    @property
    def queued(self) -> int:
        """How many queued responses were not used yet."""
        return len(self._queue)

    def send(self, request: HttpRequest, timeout: float) -> HttpResponse:
        """The transport: pass the MockApi itself as ``Newsman(transport=...)``."""
        recorded = _record(request, timeout)
        self.requests.append(recorded)

        if not self._queue:
            if self._fallback is not None:
                return _json(self._fallback(recorded))

            raise AssertionError(
                f"MockApi has no queued response left for the request to {request.url}."
            )
        queued = self._queue.pop(0)
        if isinstance(queued, TransportError):
            raise queued
        if isinstance(queued, HttpResponse):
            return queued

        return _json(queued(recorded))

    def client(self, **options: Any) -> Newsman:
        """A blocking client that talks to this mock, with no wait between retries."""
        settings: dict[str, Any] = {"token": "1-testkey", "_sleep": _no_sleep, **options}

        return Newsman(**settings, transport=self)

    def async_client(self, **options: Any) -> AsyncNewsman:
        """An async client that talks to this mock, with no wait between retries."""
        settings: dict[str, Any] = {"token": "1-testkey", "_sleep": _no_async_sleep, **options}

        return AsyncNewsman(**settings, transport=self.async_transport)


def _no_sleep(seconds: float) -> None:
    return None


async def _no_async_sleep(seconds: float) -> None:
    return None


def _json(result: Any) -> HttpResponse:
    if isinstance(result, HttpResponse):
        return result

    return HttpResponse(200, {"content-type": "application/json"}, json.dumps(result))


def _record(request: HttpRequest, timeout: float) -> RecordedRequest:
    url = urlsplit(request.url)
    body = None if request.body is None else request.body.decode("utf-8")
    params: dict[str, Any] = {}
    if body is not None:
        try:
            decoded = json.loads(body)
        except ValueError:
            decoded = None  # Not JSON: no parameters.
        if isinstance(decoded, dict):
            params = decoded
    else:
        params = dict(parse_qsl(url.query, keep_blank_values=True))

    segments = [segment for segment in url.path.split("/") if segment != ""]
    method = segments.pop().removesuffix(".csv") if segments else ""
    namespace = segments.pop() if segments else ""

    return RecordedRequest(
        method=request.method.upper(),
        url=request.url,
        operation=f"{namespace}.{method}",
        headers={name.lower(): value for name, value in request.headers.items()},
        body=body,
        params=params,
        timeout=timeout,
    )
