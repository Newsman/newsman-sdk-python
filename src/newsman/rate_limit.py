"""Pacing the API calls on the client side, so that NewsMAN's limits are not hit."""

from __future__ import annotations

import math
import threading
import time
from collections.abc import Awaitable, Callable
from typing import Protocol, runtime_checkable

from . import operations
from ._util import async_sleep
from .errors import ApiErrorCode, InvalidArgumentError, RateLimitError

__all__ = ["AsyncRateLimiter", "InMemoryRateLimiter", "RateLimiter", "SlidingWindow"]


@runtime_checkable
class RateLimiter(Protocol):
    """Paces the calls of the blocking client."""

    def acquire(self, operation: str) -> None:
        """Called before every API call, retries included.

        Returns when the call may be sent; it may wait first. Raises a
        :class:`~newsman.RateLimitError` when the call would have to wait longer than the limiter
        accepts.

        :param operation: The operation id, for example "import.jsonl"
        """
        ...


@runtime_checkable
class AsyncRateLimiter(Protocol):
    """Paces the calls of the async client."""

    async def acquire_async(self, operation: str) -> None:
        """The async twin of :meth:`RateLimiter.acquire`."""
        ...


class SlidingWindow:
    """The arithmetic of a limiter, without the waiting: who writes a limiter over a shared
    store (Redis, the cache of a framework) can reuse the messages and the limits.

    :param share: The part of every limit this limiter may use, above 0 and up to 1
    :param max_wait: The longest wait before one call, in seconds; a longer one raises
    """

    def __init__(self, share: float = 1.0, max_wait: float = 120.0) -> None:
        if not (isinstance(share, (int, float)) and 0 < share <= 1):
            raise InvalidArgumentError(
                "The share of the rate limits must be above 0 and at most 1."
            )
        if not (isinstance(max_wait, (int, float)) and max_wait >= 0):
            raise InvalidArgumentError("The longest wait cannot be negative.")
        self.share = float(share)
        self.max_wait = float(max_wait)

    def allowed(self, limit: operations.OperationRateLimit) -> int:
        """How many calls per window this limiter lets through."""
        return max(1, math.floor(limit.calls * self.share))

    def reserve(
        self, calls: list[float], limit: operations.OperationRateLimit, operation: str, now: float
    ) -> tuple[list[float], float]:
        """Books the next call.

        :param calls: The times of the calls already booked for the bucket, oldest first
        :returns: The calls to store for the bucket, and how many seconds to wait before sending
        :raises RateLimitError: When the wait would be longer than ``max_wait``
        """
        allowed = self.allowed(limit)
        window = float(limit.seconds)
        calls = [moment for moment in calls if moment > now - window]
        wait = 0.0
        if len(calls) >= allowed:
            # The oldest call that still has to leave the window before one more fits.
            wait = max(calls[len(calls) - allowed] + window - now, 0.0)
            if wait > self.max_wait:
                who = "the account" if limit.bucket == "account" else operation
                raise RateLimitError(
                    f"Client-side rate limit: {who} allows {allowed} calls per {limit.seconds} "
                    f"seconds here; the next call is possible in {math.ceil(wait)} seconds.",
                    ApiErrorCode.RATE_LIMIT,
                    operation,
                    0,
                )
        calls.append(now + wait)

        return calls, wait


class InMemoryRateLimiter:
    """A rate limiter that lives in the memory of the current process.

    It knows the account limit and the per-operation limits of the NewsMAN spec and waits before
    a call that would pass one of them. It suits a long-running job that makes all the calls of
    the account. It is safe to share between threads and works with both clients. It knows
    nothing of the calls other processes make (several web workers, queue workers): give it a
    share below 1 then, or write a limiter over a shared store.

        newsman = Newsman(token, rate_limiter=InMemoryRateLimiter(share=0.8))

    :param share: The part of every limit this process may use, above 0 and up to 1
    :param max_wait: The longest wait before one call, in seconds; a longer one raises
    """

    def __init__(
        self,
        *,
        share: float = 1.0,
        max_wait: float = 120.0,
        _now: Callable[[], float] | None = None,
        _sleep: Callable[[float], None] | None = None,
        _async_sleep: Callable[[float], Awaitable[None]] | None = None,
    ) -> None:
        self._window = SlidingWindow(share, max_wait)
        self._now = _now or time.monotonic
        self._sleep = _sleep or time.sleep
        self._async_sleep = _async_sleep or async_sleep
        self._lock = threading.Lock()
        #: Bucket => times of the calls inside the window.
        self._calls: dict[str, list[float]] = {}

    def acquire(self, operation: str) -> None:
        wait = self._reserve(operation)
        if wait > 0:
            self._sleep(wait)

    async def acquire_async(self, operation: str) -> None:
        wait = self._reserve(operation)
        if wait > 0:
            await self._async_sleep(wait)

    def _reserve(self, operation: str) -> float:
        limit = operations.rate_limit(operation)
        if limit is None:
            return 0.0
        with self._lock:
            calls, wait = self._window.reserve(
                self._calls.get(limit.bucket, []), limit, operation, self._now()
            )
            self._calls[limit.bucket] = calls

        return wait
