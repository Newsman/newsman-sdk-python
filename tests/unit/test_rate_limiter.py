"""The rate limiter that paces the calls on the client side, and the limits it knows."""

from __future__ import annotations

import asyncio
import threading
from typing import Any

import pytest

from newsman import (
    AsyncRateLimiter,
    InMemoryRateLimiter,
    InvalidArgumentError,
    RateLimiter,
    RateLimitError,
    operations,
)
from newsman.operations import OperationRateLimit
from newsman.rate_limit import SlidingWindow
from newsman.testing import MockApi

from .helpers import Runner


class Paced:
    """A limiter on a clock of its own: a wait is recorded and moves the clock, nothing sleeps.

    ``kind`` says which side is used: ``acquire()`` or ``acquire_async()``.
    """

    def __init__(self, kind: str, *, advance: bool = True, **options: Any) -> None:
        self.kind = kind
        self.now = 1000.0
        self.slept: list[float] = []
        self._advance = advance
        self.instance = InMemoryRateLimiter(
            **options, _now=lambda: self.now, _sleep=self._sleep, _async_sleep=self._async_sleep
        )

    def _sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        if self._advance:
            self.now += seconds

    async def _async_sleep(self, seconds: float) -> None:
        self._sleep(seconds)

    def acquire(self, operation: str, times: int = 1, step: float = 0.0) -> None:
        """Asks for a turn ``times`` times, ``step`` seconds apart."""
        if self.kind == "async":
            asyncio.run(self._acquire_async(operation, times, step))

            return
        for _ in range(times):
            self.instance.acquire(operation)
            self.now += step

    async def _acquire_async(self, operation: str, times: int, step: float) -> None:
        for _ in range(times):
            await self.instance.acquire_async(operation)
            self.now += step


# -- the in-memory rate limiter ------------------------------------------------------------------


def test_lets_twenty_calls_of_a_limited_method_through_then_waits_for_the_window(
    kind: str,
) -> None:
    paced = Paced(kind)
    paced.acquire("segment.all", times=20, step=0.1)
    assert paced.slept == []

    paced.acquire("segment.all")

    # The first call was 2 seconds ago: it leaves the window of a minute in 58.
    assert paced.slept == [pytest.approx(58.0)]


def test_does_not_wait_for_exempt_operations_or_for_other_buckets(kind: str) -> None:
    paced = Paced(kind)
    paced.acquire("segment.all", times=20)
    for _ in range(50):
        paced.acquire("remarketing.saveOrder")
        paced.acquire("list.all")

    assert paced.slept == []


def test_does_not_count_an_exempt_operation_against_the_account(kind: str) -> None:
    paced = Paced(kind)
    paced.acquire("remarketing.saveOrder", times=1500)
    paced.acquire("list.all", times=1000)

    assert paced.slept == []


def test_refuses_a_wait_longer_than_the_longest_it_accepts(kind: str) -> None:
    paced = Paced(kind, max_wait=120)
    paced.acquire("import.jsonl", times=30)

    with pytest.raises(RateLimitError) as refused:
        paced.acquire("import.csvfile")

    error = refused.value
    assert error.is_client_side is True
    assert error.is_method_limit is False
    assert error.code == 15
    assert error.status == 0
    assert error.operation == "import.csvfile"
    assert str(error) == (
        "Client-side rate limit: import.csvfile allows 30 calls per 3600 seconds here; "
        "the next call is possible in 3600 seconds."
    )
    assert paced.slept == []


def test_does_not_count_a_call_it_refused(kind: str) -> None:
    paced = Paced(kind, max_wait=10)
    paced.acquire("segment.all", times=20)
    for _ in range(3):
        with pytest.raises(RateLimitError, match="possible in 60 seconds"):
            paced.acquire("segment.all")

    paced.now += 52.5
    paced.acquire("segment.all")

    assert paced.slept == [7.5]


def test_names_the_account_when_the_account_limit_is_the_one_in_the_way(kind: str) -> None:
    paced = Paced(kind, share=0.5, max_wait=0)
    paced.acquire("list.all", times=500)
    paced.now += 0.5

    with pytest.raises(RateLimitError) as refused:
        paced.acquire("subscriber.getByEmail")

    assert str(refused.value) == (
        "Client-side rate limit: the account allows 500 calls per 60 seconds here; "
        "the next call is possible in 60 seconds."
    )


def test_uses_the_share_it_is_given(kind: str) -> None:
    paced = Paced(kind, share=0.5)
    paced.acquire("list.all", times=500)
    assert paced.slept == []

    paced.acquire("list.all")

    assert paced.slept == [60.0]


def test_lets_at_least_one_call_through_however_small_the_share(kind: str) -> None:
    paced = Paced(kind, share=0.001)
    paced.acquire("segment.all", times=2)

    assert paced.slept == [60.0]


def test_keeps_calls_made_together_in_line(kind: str) -> None:
    paced = Paced(kind)

    if kind == "async":

        async def together() -> None:
            await asyncio.gather(*(paced.instance.acquire_async("segment.all") for _ in range(22)))

        asyncio.run(together())
    else:
        paced.acquire("segment.all", times=22)

    # The 21st waits a minute; by then the window is empty again for the 22nd.
    assert paced.slept == [60.0]


def test_books_a_later_turn_for_each_call_that_comes_while_others_still_wait(kind: str) -> None:
    # The clock stands still: every call arrives before any wait is over.
    paced = Paced(kind, advance=False)

    paced.acquire("segment.all", times=60)

    assert paced.slept == [60.0] * 20 + [120.0] * 20
    with pytest.raises(RateLimitError, match="possible in 180 seconds"):
        paced.acquire("segment.all")


def test_is_safe_to_share_between_threads() -> None:
    paced = Paced("sync", advance=False)
    threads = [
        threading.Thread(target=paced.instance.acquire, args=("segment.all",)) for _ in range(40)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(paced.slept) == [60.0] * 20


def test_counts_the_calls_of_both_clients_together() -> None:
    paced = Paced("sync")
    paced.acquire("segment.all", times=10)

    asyncio.run(paced._acquire_async("segment.all", 11, 0.0))

    assert paced.slept == [60.0]


@pytest.mark.parametrize("share", [0, -1, 1.5, float("nan"), "0.5", None])
def test_refuses_the_share(share: Any) -> None:
    with pytest.raises(InvalidArgumentError, match="must be above 0 and at most 1"):
        InMemoryRateLimiter(share=share)


def test_takes_its_settings_by_name_only() -> None:
    limiter: Any = InMemoryRateLimiter

    with pytest.raises(TypeError):
        limiter(0.5)
    assert isinstance(limiter(share=1, max_wait=0), InMemoryRateLimiter)


def test_is_a_rate_limiter_for_both_clients() -> None:
    limiter = InMemoryRateLimiter()

    assert isinstance(limiter, RateLimiter)
    assert isinstance(limiter, AsyncRateLimiter)
    assert not isinstance(object(), RateLimiter)


def test_is_asked_before_every_attempt(kind: str, api: MockApi) -> None:
    asked: list[str] = []

    class Asked:
        def acquire(self, operation: str) -> None:
            assert kind == "sync"
            asked.append(operation)

        async def acquire_async(self, operation: str) -> None:
            assert kind == "async"
            asked.append(operation)

    runner = Runner(kind, api, rate_limiter=Asked())
    api.fail().fail().reply([])
    runner.run(lambda newsman: newsman.call("list.all"))

    assert asked == ["list.all", "list.all", "list.all"]


def test_is_asked_before_the_request_leaves(kind: str, api: MockApi) -> None:
    order: list[str] = []

    class Asked:
        def acquire(self, operation: str) -> None:
            order.append(f"asked {operation}")

        async def acquire_async(self, operation: str) -> None:
            order.append(f"asked {operation}")

    def answer(request: Any) -> list[Any]:
        order.append(f"sent {request.operation}")

        return []

    api.reply_with(answer)
    Runner(kind, api, rate_limiter=Asked()).run(lambda newsman: newsman.segment.all(list_id=1))

    assert order == ["asked segment.all", "sent segment.all"]


def test_paces_the_calls_of_a_client(kind: str, api: MockApi) -> None:
    paced = Paced(kind, share=0.1)
    runner = Runner(kind, api, rate_limiter=paced.instance)
    api.always(lambda request: [])

    for _ in range(3):
        runner.run(lambda newsman: newsman.segment.all(list_id=1))

    # A tenth of twenty calls a minute: the third waits for the first to leave the window.
    assert paced.slept == [60.0]
    assert len(api.requests) == 3


def test_a_client_sends_nothing_when_its_limiter_refuses_the_call(kind: str, api: MockApi) -> None:
    paced = Paced(kind, share=0.05, max_wait=0)
    runner = Runner(kind, api, rate_limiter=paced.instance, wait_on_rate_limit=True)
    api.reply([])

    runner.run(lambda newsman: newsman.segment.all(list_id=1))
    error = runner.raises(lambda newsman: newsman.segment.all(list_id=1))

    assert isinstance(error, RateLimitError)
    assert error.is_client_side is True
    assert len(api.requests) == 1


# -- the arithmetic, for a limiter over a shared store -------------------------------------------

SEGMENTS = OperationRateLimit("segment.all", 20, 60)


def test_the_window_books_a_call_and_says_how_long_to_wait() -> None:
    window = SlidingWindow(share=0.1)

    assert window.allowed(SEGMENTS) == 2
    assert window.reserve([], SEGMENTS, "segment.all", 100.0) == ([100.0], 0.0)
    assert window.reserve([100.0], SEGMENTS, "segment.all", 101.0) == ([100.0, 101.0], 0.0)
    # Two calls in the window: the next goes when the first leaves it.
    assert window.reserve([100.0, 101.0], SEGMENTS, "segment.all", 130.0) == (
        [100.0, 101.0, 160.0],
        30.0,
    )


def test_the_window_forgets_the_calls_older_than_the_window() -> None:
    window = SlidingWindow(share=0.1)

    # A call exactly a window ago has left it.
    assert window.reserve([40.0, 100.0], SEGMENTS, "segment.all", 100.0) == ([100.0, 100.0], 0.0)
    assert window.reserve([1.0, 2.0, 3.0], SEGMENTS, "segment.all", 500.0) == ([500.0], 0.0)


def test_the_window_does_not_change_the_list_it_is_given() -> None:
    calls = [100.0, 101.0]

    SlidingWindow(share=0.1).reserve(calls, SEGMENTS, "segment.all", 130.0)

    assert calls == [100.0, 101.0]


def test_the_window_refuses_a_wait_longer_than_the_longest() -> None:
    window = SlidingWindow(share=0.1, max_wait=29.5)

    with pytest.raises(RateLimitError, match="allows 2 calls per 60 seconds here") as refused:
        window.reserve([100.0, 101.0], SEGMENTS, "segment.all", 130.0)

    # Rounded up to whole seconds.
    assert "the next call is possible in 30 seconds." in str(refused.value)
    assert SlidingWindow(share=0.1, max_wait=30).reserve(
        [100.0, 101.0], SEGMENTS, "segment.all", 130.0
    ) == ([100.0, 101.0, 160.0], 30.0)


def test_the_window_has_the_defaults_of_the_limiter() -> None:
    window = SlidingWindow()

    assert (window.share, window.max_wait) == (1.0, 120.0)
    assert window.allowed(SEGMENTS) == 20
    assert window.allowed(OperationRateLimit("account", 1000, 60)) == 1000
    assert SlidingWindow(share=0.999).allowed(SEGMENTS) == 19


# -- the rate limit of an operation --------------------------------------------------------------


def test_the_rate_limit_is_none_for_an_exempt_operation() -> None:
    assert operations.rate_limit("remarketing.saveOrder") is None
    assert operations.rate_limit("sms.sendone") is None


def test_the_order_batches_share_a_rate_limit_of_30_calls_a_minute() -> None:
    orders = OperationRateLimit(
        bucket="remarketing.saveOrders,remarketing.saveOrdersFromXML", calls=30, seconds=60
    )

    assert operations.rate_limit("remarketing.saveOrders") == orders
    assert operations.rate_limit("remarketing.saveOrdersFromXML") == orders


def test_the_rate_limit_is_the_account_limit_for_the_others_known_or_not() -> None:
    account = OperationRateLimit(bucket="account", calls=1000, seconds=60)

    assert operations.rate_limit("list.all") == account
    assert operations.rate_limit("nope.nope") == account
    assert operations.rate_limit("list.all") == ("account", 1000, 60)


def test_the_rate_limit_is_thirty_an_hour_for_the_imports_which_share_a_bucket() -> None:
    jsonl = operations.rate_limit("import.jsonl")
    csvfile = operations.rate_limit("import.csvfile")
    init_subscribe = operations.rate_limit("subscriber.initSubscribe")

    assert jsonl is not None
    assert csvfile is not None
    assert init_subscribe is not None
    assert (jsonl.calls, jsonl.seconds) == (30, 3600)
    assert csvfile.bucket == jsonl.bucket
    assert operations.rate_limit("segment.all") == OperationRateLimit("segment.all", 20, 60)
    assert (init_subscribe.calls, init_subscribe.seconds) == (100, 3600)
