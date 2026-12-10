"""When a failed call is tried again, how long the client waits, and how a call is stopped."""

from __future__ import annotations

import asyncio

import pytest

from newsman import (
    ApiErrorCode,
    AsyncNewsman,
    InvalidResponseError,
    MissingParameterError,
    RateLimitError,
    ServerError,
    TransportError,
)
from newsman.testing import MockApi
from newsman.transport import HttpRequest, HttpResponse

from .helpers import TOKEN, Runner, last, sleeper

ACCOUNT_LIMIT = "Api usage limit exceeded. Max 1000 calls / 60 seconds allowed."
METHOD_LIMIT = "Api usage limit exceeded. For method segment.all max 20 calls / minute are allowed."

# -- retries -------------------------------------------------------------------------------------


def test_tries_a_read_again_twice_then_succeeds_waiting_longer_each_time(
    kind: str, api: MockApi
) -> None:
    slept, sleep = sleeper(kind)
    runner = Runner(kind, api, _sleep=sleep)
    api.fail().reply_error(500, "Internal ERROR").reply([1])

    assert runner.run(lambda newsman: newsman.call("list.all")) == [1]
    assert len(api.requests) == 3
    assert len(slept) == 2
    # Half a second, then a second, each with up to a quarter more.
    assert 0.5 <= slept[0] <= 0.625
    assert 1.0 <= slept[1] <= 1.25


def test_starts_from_the_retry_delay_of_the_configuration(kind: str, api: MockApi) -> None:
    slept, sleep = sleeper(kind)
    runner = Runner(kind, api, retry_delay=2, max_retries=3, _sleep=sleep)
    api.fail().fail().fail().reply([1])

    assert runner.run(lambda newsman: newsman.call("list.all")) == [1]
    assert 2.0 <= slept[0] <= 2.5
    assert 4.0 <= slept[1] <= 5.0
    assert 8.0 <= slept[2] <= 10.0


def test_gives_up_a_read_after_the_maximum_of_retries(runner: Runner) -> None:
    runner.api.fail().fail().fail()

    assert isinstance(runner.raises(lambda newsman: newsman.call("list.all")), TransportError)
    assert len(runner.api.requests) == 3
    assert runner.api.queued == 0


def test_raises_the_last_failure_when_it_gives_up(runner: Runner) -> None:
    runner.api.fail("first").fail("second").reply_error(500, "Internal ERROR")

    error = runner.raises(lambda newsman: newsman.call("list.all"))

    assert isinstance(error, ServerError)
    assert len(runner.api.requests) == 3


def test_tries_as_many_times_as_the_configuration_says(kind: str, api: MockApi) -> None:
    runner = Runner(kind, api, max_retries=5)
    for _ in range(5):
        api.fail()
    api.reply(["sixth"])

    assert runner.run(lambda newsman: newsman.call("list.all")) == ["sixth"]
    assert len(api.requests) == 6


def test_tries_a_read_again_after_a_5xx_answer_that_is_not_json(runner: Runner) -> None:
    runner.api.reply_raw(503, "Service Unavailable").reply([2])

    assert runner.run(lambda newsman: newsman.call("list.all")) == [2]


def test_tries_a_read_again_after_a_timeout(runner: Runner) -> None:
    runner.api.fail(timed_out=True).reply([3])

    assert runner.run(lambda newsman: newsman.call("list.all")) == [3]
    assert len(runner.api.requests) == 2


def test_sends_the_same_request_again(runner: Runner) -> None:
    runner.api.fail().reply(7)

    runner.run(lambda newsman: newsman.call("list.count", list_id=1000))

    first, second = runner.api.requests
    assert (first.method, first.url, first.headers) == (second.method, second.url, second.headers)


def test_does_not_try_a_write_again_after_the_connection_broke(kind: str, api: MockApi) -> None:
    slept, sleep = sleeper(kind)
    runner = Runner(kind, api, _sleep=sleep)
    api.fail()

    error = runner.raises(lambda newsman: newsman.call("subscriber.saveSubscribe", list_id=1))

    assert isinstance(error, TransportError)
    assert len(api.requests) == 1
    assert slept == []


def test_does_not_try_a_write_again_after_a_timeout(runner: Runner) -> None:
    # The request left: NewsMAN may have done it.
    runner.api.fail(timed_out=True)

    error = runner.raises(lambda newsman: newsman.call("subscriber.saveSubscribe", list_id=1))

    assert isinstance(error, TransportError)
    assert error.timed_out is True
    assert len(runner.api.requests) == 1


def test_does_not_try_a_write_again_after_a_server_error(runner: Runner) -> None:
    runner.api.reply_error(500, "Internal ERROR")

    error = runner.raises(lambda newsman: newsman.call("subscriber.saveSubscribe", list_id=1))

    assert isinstance(error, ServerError)
    assert len(runner.api.requests) == 1


def test_tries_a_write_again_when_nothing_was_sent(runner: Runner) -> None:
    runner.api.fail(connection_failed=True, code="ConnectionRefusedError").reply(5)

    assert runner.run(lambda newsman: newsman.call("subscriber.saveSubscribe", list_id=1)) == 5
    assert len(runner.api.requests) == 2


def test_tries_a_write_again_when_the_connection_was_not_made_in_time(runner: Runner) -> None:
    runner.api.fail(connection_failed=True, timed_out=True).reply(5)

    assert runner.run(lambda newsman: newsman.call("subscriber.saveSubscribe", list_id=1)) == 5
    assert len(runner.api.requests) == 2


def test_does_not_try_an_operation_it_does_not_know_again(runner: Runner) -> None:
    # Not known to read only: it is treated as a write.
    runner.api.fail()

    error = runner.raises(lambda newsman: newsman.call("future.newThing"))

    assert isinstance(error, TransportError)
    assert len(runner.api.requests) == 1


def test_can_have_the_retries_switched_off(kind: str, api: MockApi) -> None:
    runner = Runner(kind, api, max_retries=0)
    api.fail()

    assert isinstance(runner.raises(lambda newsman: newsman.call("list.all")), TransportError)
    assert len(api.requests) == 1


def test_does_not_wait_for_a_rate_limit_unless_asked(kind: str, api: MockApi) -> None:
    slept, sleep = sleeper(kind)
    runner = Runner(kind, api, _sleep=sleep)
    api.reply_error(15, ACCOUNT_LIMIT)

    error = runner.raises(lambda newsman: newsman.call("list.all"))

    assert isinstance(error, RateLimitError)
    assert error.is_method_limit is False
    assert error.is_client_side is False
    assert slept == []
    assert len(api.requests) == 1


def test_waits_61_seconds_for_the_account_rate_limit_when_asked_once(
    kind: str, api: MockApi
) -> None:
    slept, sleep = sleeper(kind)
    runner = Runner(kind, api, wait_on_rate_limit=True, _sleep=sleep)
    api.reply_error(15, ACCOUNT_LIMIT).reply(True)
    api.reply_error(15, ACCOUNT_LIMIT).reply_error(15, ACCOUNT_LIMIT)

    # Also for a write: NewsMAN refused the call, so nothing was done.
    saved = runner.run(lambda newsman: newsman.call("subscriber.saveSubscribe", list_id=1))
    assert saved is True
    assert slept == [61.0]

    assert isinstance(runner.raises(lambda newsman: newsman.call("list.all")), RateLimitError)
    assert slept == [61.0, 61.0]
    assert api.queued == 0


def test_the_wait_for_the_rate_limit_does_not_use_up_the_retries(kind: str, api: MockApi) -> None:
    slept, sleep = sleeper(kind)
    runner = Runner(kind, api, wait_on_rate_limit=True, _sleep=sleep)
    api.reply_error(15, ACCOUNT_LIMIT).fail().fail().reply(["ok"])

    assert runner.run(lambda newsman: newsman.call("list.all")) == ["ok"]
    assert len(api.requests) == 4
    assert slept[0] == 61.0
    assert len(slept) == 3


def test_never_waits_for_the_limit_of_one_method(kind: str, api: MockApi) -> None:
    slept, sleep = sleeper(kind)
    runner = Runner(kind, api, wait_on_rate_limit=True, _sleep=sleep)
    api.reply_error(15, METHOD_LIMIT)

    error = runner.raises(lambda newsman: newsman.call("segment.all", list_id=1))

    assert isinstance(error, RateLimitError)
    assert error.is_method_limit is True
    assert slept == []


def test_never_waits_for_a_call_its_own_rate_limiter_refused(kind: str, api: MockApi) -> None:
    class Full:
        def acquire(self, operation: str) -> None:
            raise RateLimitError("Client-side rate limit", ApiErrorCode.RATE_LIMIT, operation, 0)

        async def acquire_async(self, operation: str) -> None:
            self.acquire(operation)

    slept, sleep = sleeper(kind)
    runner = Runner(kind, api, wait_on_rate_limit=True, rate_limiter=Full(), _sleep=sleep)

    error = runner.raises(lambda newsman: newsman.call("list.all"))

    assert isinstance(error, RateLimitError)
    assert error.is_client_side is True
    assert slept == []
    assert api.requests == []


def test_does_not_try_again_after_an_error_of_the_caller(runner: Runner) -> None:
    runner.api.reply_error(407, "Missing required param list_id")

    error = runner.raises(lambda newsman: newsman.call("list.count"))

    assert isinstance(error, MissingParameterError)
    assert len(runner.api.requests) == 1


def test_does_not_try_a_read_again_after_a_4xx_answer_that_is_not_json(runner: Runner) -> None:
    runner.api.reply_raw(404, "<html>Not Found</html>", {"content-type": "text/html"})

    error = runner.raises(lambda newsman: newsman.call("list.all"))

    assert isinstance(error, InvalidResponseError)
    assert len(runner.api.requests) == 1


def test_does_not_catch_an_error_that_is_not_its_own(kind: str, api: MockApi) -> None:
    slept, sleep = sleeper(kind)
    runner = Runner(kind, api, _sleep=sleep)

    def broken(request: object) -> object:
        raise RuntimeError("a bug in the transport")

    api.reply_with(broken).reply(["never asked"])

    error = runner.raises(lambda newsman: newsman.call("list.all"))

    assert type(error) is RuntimeError
    assert str(error) == "a bug in the transport"
    assert len(api.requests) == 1
    assert slept == []


def test_tries_a_csv_read_again(runner: Runner) -> None:
    runner.api.fail().reply_csv("a,b\n")

    assert runner.run(lambda newsman: newsman.call_csv("newsletter.all", list_id=1)) == "a,b\n"
    assert len(runner.api.requests) == 2


# -- stopping a call -----------------------------------------------------------------------------


def test_fails_with_a_transport_error_when_the_answer_takes_longer_than_the_timeout(
    kind: str, api: MockApi
) -> None:
    # What the transports raise for a slow answer; test_transport.py has them do it for real.
    runner = Runner(kind, api, max_retries=0, timeout=0.02)
    api.fail(
        "The request to api.newsman.app failed: no answer within 0.02 seconds.", timed_out=True
    )

    error = runner.raises(lambda newsman: newsman.call("list.all"))

    assert isinstance(error, TransportError)
    assert error.timed_out is True
    assert error.connection_failed is False
    assert error.code == "TIMEOUT"
    assert str(error) == "The request to api.newsman.app failed: no answer within 0.02 seconds."
    assert last(api).timeout == 0.02


def test_takes_a_timeout_for_one_call(runner: Runner) -> None:
    runner.api.reply([]).reply([])

    runner.run(lambda newsman: newsman.with_options(timeout=0.01).list.all())
    one_call = last(runner.api).timeout
    runner.run(lambda newsman: newsman.list.all())

    assert one_call == 0.01
    assert last(runner.api).timeout == 30.0


def test_a_cancelled_task_is_not_sent_again() -> None:
    """The async client: a call that is cancelled ends with the cancellation and is not retried."""
    calls = 0

    async def main() -> None:
        sent = asyncio.Event()

        class Hanging:
            async def send(self, request: HttpRequest, timeout: float) -> HttpResponse:
                nonlocal calls
                calls += 1
                sent.set()
                await asyncio.Event().wait()

                raise AssertionError("never reached")

        newsman = AsyncNewsman(TOKEN, transport=Hanging())
        task = asyncio.ensure_future(newsman.call("list.all"))
        await sent.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(main())

    assert calls == 1


def test_a_cancelled_task_stops_waiting_for_a_retry() -> None:
    api = MockApi().fail().reply([1])
    waits: list[float] = []

    async def main() -> None:
        waiting = asyncio.Event()

        async def wait(seconds: float) -> None:
            waits.append(seconds)
            waiting.set()
            await asyncio.Event().wait()

        newsman = api.async_client(retry_delay=60, _sleep=wait)
        task = asyncio.ensure_future(newsman.call("list.all"))
        await waiting.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(main())

    assert len(api.requests) == 1
    assert api.queued == 1
    assert 60.0 <= waits[0] <= 75.0
