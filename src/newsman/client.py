"""The two clients: :class:`Newsman` (blocking) and :class:`AsyncNewsman` (async)."""

from __future__ import annotations

import inspect
import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator, Mapping
from typing import TYPE_CHECKING, Any, TypeVar

from . import _core, _flow
from . import pagination as _pagination
from ._generated.api import Apis
from ._generated.async_api import AsyncApis
from ._util import async_sleep, merge_params
from .config import Config
from .errors import InvalidArgumentError
from .transport import AsyncHttpxTransport, AsyncTransport, StdlibTransport, Transport

if TYPE_CHECKING:
    from types import TracebackType

    from .rate_limit import AsyncRateLimiter, RateLimiter

__all__ = ["AsyncNewsman", "Newsman"]

_Client = TypeVar("_Client", bound="_Base")

_LOGGER = logging.getLogger("newsman")

#: The settings ``with_options()`` can change for some calls.
_PER_CALL = ("timeout", "max_retries", "retry_delay", "wait_on_rate_limit", "text_protection")


class _Base:
    """What the two clients share: the settings and how a copy with other settings is made."""

    #: The checked settings of this client.
    config: Config
    _logger: logging.Logger
    _transport: Any
    _owns_transport: bool
    _sleep: Any

    def _setup(self, config: Config, logger: logging.Logger | None) -> None:
        if logger is not None and not isinstance(logger, logging.Logger):
            raise InvalidArgumentError(
                "The logger must be a logging.Logger, for example logging.getLogger('myapp')."
            )
        self.config = config
        self._logger = logger or _LOGGER

    def with_options(self: _Client, **changes: Any) -> _Client:
        """A client with other settings for some calls; it shares the connections of this one.

            newsman.with_options(timeout=120).import_.status(import_id=import_id)

        :param timeout: Seconds one HTTP call may take
        :param max_retries: How many times a failed call is tried again
        :param retry_delay: Seconds before the first retry
        :param wait_on_rate_limit: Wait when the account rate limit is hit
        :param text_protection: Protect text values NewsMAN would change
        """
        unknown = sorted(set(changes) - set(_PER_CALL))
        if unknown:
            raise InvalidArgumentError(
                f"with_options() cannot change: {', '.join(unknown)}. "
                f"It takes: {', '.join(_PER_CALL)}."
            )
        twin = object.__new__(type(self))
        twin.__dict__.update(self.__dict__)
        twin.config = self.config.replace(**changes)
        twin._owns_transport = False
        twin._init_namespaces()

        return twin

    def _init_namespaces(self) -> None:
        raise NotImplementedError

    def __repr__(self) -> str:
        return (
            f"{type(self).__name__}(user_id={self.config.user_id!r}, "
            f"endpoint={self.config.endpoint!r})"
        )

    def __reduce__(self) -> tuple[Any, ...]:
        raise TypeError("A NewsMAN client holds the API key and cannot be pickled.")


class Newsman(_Base, Apis):
    """The NewsMAN API V2 client.

        newsman = Newsman("<user_id>-<api_key>")
        lists = newsman.list.all()
        count = newsman.call("list.count", list_id=1000)

    Every namespace of the API is an attribute (``newsman.subscriber``, ``newsman.list``,
    ``newsman.import_``) with one method per operation. A client can be shared between threads.

    :param token: The authorization token from Account > API: "<user_id>-<api_key>"
    :param user_id: The numeric user id of the account; used with ``api_key`` in place of ``token``
    :param api_key: The API key of the account; used with ``user_id`` in place of ``token``
    :param endpoint: The API base URL, for example the "api_endpoint" value an OAuth exchange
        returned. It must use https; plain http is accepted for a loopback host only.
    :param timeout: Seconds one HTTP call may take. Default 30.
    :param user_agent_suffix: Name and version of the calling application, added to the
        User-Agent: "MyShop/2.1"
    :param text_protection: Protects text values NewsMAN would turn into a number, a boolean or
        null. On by default. NewsMAN passes every scalar parameter through a JSON decode step:
        sent as they are, the last name "1e3" is stored as 1000 and the name "null" as nothing.
        With the protection on, such a value is sent in a form that survives the step, for the
        parameters the API types as text only.
    :param max_retries: How many times a failed call is tried again. Default 2; 0 switches
        retries off. Only failures that are safe to repeat are retried: for an operation that
        reads, a network failure, NewsMAN's internal error (code 500) or a 5xx answer; for an
        operation that writes, only a failure to connect, when nothing was sent.
    :param retry_delay: Seconds before the first retry. It doubles with each retry. Default 0.5.
    :param wait_on_rate_limit: When the account-wide rate limit is hit (code 15), wait until
        NewsMAN accepts calls again (about a minute) and try once more, instead of failing. Off
        by default: meant for scripts and jobs, not for web requests. A limit of one operation
        is never waited for.
    :param rate_limiter: A client-side rate limiter that paces the calls so NewsMAN's limits are
        not hit, for example :class:`~newsman.InMemoryRateLimiter`
    :param transport: What makes the HTTP calls. Default:
        :class:`~newsman.transport.StdlibTransport`
    :param logger: Where the client writes a line about every call, retry and failure. Default:
        ``logging.getLogger("newsman")``. The lines never hold the token, the parameters or the
        answer.
    """

    _transport: Transport
    _sleep: Callable[[float], None]

    def __init__(
        self,
        token: str | None = None,
        *,
        user_id: str | int | None = None,
        api_key: str | None = None,
        endpoint: str | None = None,
        timeout: float | None = None,
        user_agent_suffix: str | None = None,
        text_protection: bool = True,
        max_retries: int | None = None,
        retry_delay: float | None = None,
        wait_on_rate_limit: bool = False,
        rate_limiter: RateLimiter | None = None,
        transport: Transport | None = None,
        logger: logging.Logger | None = None,
        _sleep: Callable[[float], None] | None = None,
    ) -> None:
        if rate_limiter is not None and not callable(getattr(rate_limiter, "acquire", None)):
            raise InvalidArgumentError("The rate limiter must have an acquire(operation) method.")
        if transport is not None and not callable(getattr(transport, "send", None)):
            raise InvalidArgumentError("The transport must have a send(request, timeout) method.")
        if transport is not None and inspect.iscoroutinefunction(transport.send):
            raise InvalidArgumentError(
                "This transport is an async one: use it with AsyncNewsman, or give Newsman a "
                "blocking transport."
            )
        self._setup(
            Config(
                token,
                user_id=user_id,
                api_key=api_key,
                endpoint=endpoint,
                timeout=timeout,
                user_agent_suffix=user_agent_suffix,
                text_protection=text_protection,
                max_retries=max_retries,
                retry_delay=retry_delay,
                wait_on_rate_limit=wait_on_rate_limit,
                rate_limiter=rate_limiter,
            ),
            logger,
        )
        self._transport = transport if transport is not None else StdlibTransport()
        self._owns_transport = transport is None
        self._sleep = _sleep or time.sleep
        self._init_namespaces()

    def _init_namespaces(self) -> None:
        self._init_apis(self)

    def call(self, operation: str, params: Mapping[str, Any] | None = None, /, **named: Any) -> Any:
        """Calls one API operation and returns its decoded result.

            newsman.call("list.count", list_id=1000)
            newsman.call("list.count", {"list_id": 1000})

        The HTTP verb is the one NewsMAN documents for the operation: GET with the parameters in
        the query string, or POST with a JSON body. An operation the SDK does not know yet is
        sent as POST. A parameter whose value is None is sent as null; one whose value is
        ``NOT_GIVEN`` is not sent. A parameter NewsMAN requires but accepts as null is sent as
        null when it is left out.

        :param operation: The operation id, "namespace.method", for example "list.all", with the
            names of the API
        :param params: Parameter name => value, with the names of the API; the parameters can
            also be passed by name, or both
        :raises ApiError: When NewsMAN refuses the call (see its subclasses)
        :raises TransportError: When no HTTP response was received
        :raises InvalidResponseError: When the response is not one the API documents
        :raises InvalidArgumentError: When the operation id or the parameters cannot be sent
        """
        return self._execute(operation, merge_params(params, named), "json")

    def call_csv(
        self, operation: str, params: Mapping[str, Any] | None = None, /, **named: Any
    ) -> str:
        """Calls one API operation with the CSV output format and returns the CSV text.

        Only a few operations support it (automation.stats, list.subscribersEvolution,
        newsletter.all); the others answer with error code 405.
        """
        result = self._execute(operation, merge_params(params, named), "csv")

        return result if isinstance(result, str) else ""

    def paginate(
        self,
        operation: str,
        params: Mapping[str, Any] | None = None,
        /,
        *,
        page_size: int | None = None,
        **named: Any,
    ) -> Iterator[Any]:
        """Walks through all the results of a paged operation, one item at a time.

        The pages are fetched as they are needed.

            for subscriber in newsman.paginate(
                "subscriber.search", list_id=1000, keywords="", status="subscribed"
            ):
                ...

        The paging parameters (start, limit, count, before_timestamp and the like) are set by
        the SDK; pass the other parameters of the operation.

        :param operation: One of the paged operations (see ``newsman.paging.operations()``)
        :param params: The parameters of the operation, without the paging ones; they can also
            be passed by name
        :param page_size: Items fetched per call. Default: the SDK's choice for the operation.
        :raises InvalidArgumentError: When the operation is not a paged one
        :raises NewsmanError: When a call fails, while iterating
        """
        flow = _pagination.paginate(operation, merge_params(params, named), page_size)

        return _flow.iterate(flow, self._handle)

    def close(self) -> None:
        """Closes the connections this client keeps open. The client can still be used after."""
        if self._owns_transport:
            close = getattr(self._transport, "close", None)
            if callable(close):
                close()

    def __enter__(self) -> Newsman:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def _execute(self, operation: str, params: Mapping[str, Any], format: _core.Format) -> Any:
        flow = _core.execute(self.config, self._logger, operation, params, format)

        return _flow.run(flow, self._handle)

    def _handle(self, step: object) -> Any:
        """Does one step a flow asked for."""
        if isinstance(step, _core.Send):
            return self._transport.send(step.request, step.timeout)
        if isinstance(step, _flow.Call):
            return self._execute(step.operation, step.params, "csv" if step.csv else "json")
        if isinstance(step, _flow.Sleep):
            return self._sleep(step.seconds)
        if isinstance(step, _core.Acquire):
            limiter: Any = self.config.rate_limiter

            return limiter.acquire(step.operation)

        raise TypeError(f"Unknown step: {step!r}")  # pragma: no cover


class AsyncNewsman(_Base, AsyncApis):
    """The NewsMAN API V2 client for async code (FastAPI, Starlette, aiohttp, ...).

        async with AsyncNewsman("<user_id>-<api_key>") as newsman:
            lists = await newsman.list.all()
            count = await newsman.call("list.count", list_id=1000)

    The same as :class:`Newsman`, with ``await`` before every call and ``async for`` over
    :meth:`paginate`. It makes its calls with httpx: ``pip install "newsman-sdk[async]"``.

    The parameters are those of :class:`Newsman`. The rate limiter needs an
    ``acquire_async(operation)`` method (:class:`~newsman.InMemoryRateLimiter` has both), and the
    transport an async ``send()``.
    """

    _transport: AsyncTransport
    _sleep: Callable[[float], Awaitable[None]]

    def __init__(
        self,
        token: str | None = None,
        *,
        user_id: str | int | None = None,
        api_key: str | None = None,
        endpoint: str | None = None,
        timeout: float | None = None,
        user_agent_suffix: str | None = None,
        text_protection: bool = True,
        max_retries: int | None = None,
        retry_delay: float | None = None,
        wait_on_rate_limit: bool = False,
        rate_limiter: AsyncRateLimiter | None = None,
        transport: AsyncTransport | None = None,
        logger: logging.Logger | None = None,
        _sleep: Callable[[float], Awaitable[None]] | None = None,
    ) -> None:
        if rate_limiter is not None and not callable(getattr(rate_limiter, "acquire_async", None)):
            raise InvalidArgumentError(
                "The rate limiter of the async client must have an async acquire_async(operation) "
                "method. InMemoryRateLimiter has one."
            )
        if transport is not None and not callable(getattr(transport, "send", None)):
            raise InvalidArgumentError(
                "The transport must have an async send(request, timeout) method."
            )
        self._setup(
            Config(
                token,
                user_id=user_id,
                api_key=api_key,
                endpoint=endpoint,
                timeout=timeout,
                user_agent_suffix=user_agent_suffix,
                text_protection=text_protection,
                max_retries=max_retries,
                retry_delay=retry_delay,
                wait_on_rate_limit=wait_on_rate_limit,
                rate_limiter=rate_limiter,
            ),
            logger,
        )
        self._transport = transport if transport is not None else AsyncHttpxTransport()
        self._owns_transport = transport is None
        self._sleep = _sleep or async_sleep
        self._init_namespaces()

    def _init_namespaces(self) -> None:
        self._init_apis(self)

    async def call(
        self, operation: str, params: Mapping[str, Any] | None = None, /, **named: Any
    ) -> Any:
        """Calls one API operation and returns its decoded result. See :meth:`Newsman.call`."""
        return await self._execute(operation, merge_params(params, named), "json")

    async def call_csv(
        self, operation: str, params: Mapping[str, Any] | None = None, /, **named: Any
    ) -> str:
        """Calls one API operation with the CSV output format. See :meth:`Newsman.call_csv`."""
        result = await self._execute(operation, merge_params(params, named), "csv")

        return result if isinstance(result, str) else ""

    def paginate(
        self,
        operation: str,
        params: Mapping[str, Any] | None = None,
        /,
        *,
        page_size: int | None = None,
        **named: Any,
    ) -> AsyncIterator[Any]:
        """Walks through all the results of a paged operation. See :meth:`Newsman.paginate`.

        async for subscriber in newsman.paginate(
            "subscriber.search", list_id=1000, keywords="", status="subscribed"
        ):
            ...
        """
        flow = _pagination.paginate(operation, merge_params(params, named), page_size)

        return _flow.aiterate(flow, self._handle)

    async def aclose(self) -> None:
        """Closes the connections this client keeps open."""
        if self._owns_transport:
            close: Any = getattr(self._transport, "aclose", None)
            if close is not None:
                await close()

    async def __aenter__(self) -> AsyncNewsman:
        return self

    async def __aexit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.aclose()

    async def _execute(
        self, operation: str, params: Mapping[str, Any], format: _core.Format
    ) -> Any:
        flow = _core.execute(self.config, self._logger, operation, params, format)

        return await _flow.arun(flow, self._handle)

    async def _handle(self, step: object) -> Any:
        """Does one step a flow asked for."""
        if isinstance(step, _core.Send):
            return await self._transport.send(step.request, step.timeout)
        if isinstance(step, _flow.Call):
            return await self._execute(step.operation, step.params, "csv" if step.csv else "json")
        if isinstance(step, _flow.Sleep):
            return await self._sleep(step.seconds)
        if isinstance(step, _core.Acquire):
            limiter: Any = self.config.rate_limiter

            return await limiter.acquire_async(step.operation)

        raise TypeError(f"Unknown step: {step!r}")  # pragma: no cover
