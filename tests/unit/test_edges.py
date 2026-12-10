"""Behaviours at the edges that the other files do not reach.

The first part follows the cases of the Node.js SDK's ``edges.test.ts`` and ``held.test.ts`` that
are about the core (the client, the settings, paging, the rate limiter). The second part holds
what only the Python SDK has: the loops that run a flow for the two clients, ``NOT_GIVEN`` and the
small helpers.
"""

from __future__ import annotations

import asyncio
import copy
import pickle
import sys
from collections.abc import Generator
from types import MappingProxyType
from typing import Any

import pytest

from newsman import (
    NOT_GIVEN,
    AsyncNewsman,
    InMemoryRateLimiter,
    InvalidArgumentError,
    InvalidResponseError,
    Newsman,
    NotGiven,
    TransportError,
    _flow,
)
from newsman._flow import Call, Emit, Sleep
from newsman._util import (
    async_sleep,
    constant_time_equal,
    is_plain_mapping,
    levenshtein,
    merge_params,
)
from newsman.testing import MockApi

from .helpers import TOKEN, Runner, last

GATEWAY_PAGE = "<html><body>502 Bad Gateway</body></html>"


class _Waits:
    """Stands in for the real waiting functions: records the seconds, waits for nothing."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.blocking: list[float] = []
        self.awaited: list[float] = []
        monkeypatch.setattr("time.sleep", self.blocking.append)
        monkeypatch.setattr("anyio.sleep", self._sleep)

    async def _sleep(self, seconds: float) -> None:
        self.awaited.append(seconds)

    def of(self, kind: str) -> list[float]:
        return self.awaited if kind == "async" else self.blocking


@pytest.fixture
def waits(monkeypatch: pytest.MonkeyPatch) -> _Waits:
    return _Waits(monkeypatch)


# -- sleep ---------------------------------------------------------------------------------------


def test_the_async_sleep_waits_the_given_time(waits: _Waits) -> None:
    asyncio.run(async_sleep(0.5))

    assert waits.awaited == [0.5]
    assert waits.blocking == []


def test_the_async_sleep_works_without_anyio(monkeypatch: pytest.MonkeyPatch) -> None:
    slept: list[float] = []

    async def record(seconds: float) -> None:
        slept.append(seconds)

    # None in sys.modules makes "import anyio" fail, as on a machine without it.
    monkeypatch.setitem(sys.modules, "anyio", None)
    monkeypatch.setattr("asyncio.sleep", record)

    asyncio.run(async_sleep(0.25))

    assert slept == [0.25]


def test_the_async_sleep_ends_when_its_task_is_cancelled() -> None:
    async def body() -> None:
        task = asyncio.ensure_future(async_sleep(3600))
        await asyncio.sleep(0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(body())


# -- the runtime named in the User-Agent ---------------------------------------------------------


def test_the_user_agent_names_the_python_that_runs() -> None:
    python = f"python/{sys.version_info.major}.{sys.version_info.minor}"

    assert Newsman(TOKEN).config.user_agent.endswith(f" {python}")
    assert AsyncNewsman(TOKEN).config.user_agent.endswith(f" {python}")


# -- InMemoryRateLimiter -------------------------------------------------------------------------


def test_the_rate_limiter_refuses_a_negative_longest_wait() -> None:
    with pytest.raises(InvalidArgumentError, match=r"The longest wait cannot be negative\."):
        InMemoryRateLimiter(max_wait=-1)
    with pytest.raises(InvalidArgumentError):
        InMemoryRateLimiter(max_wait=float("nan"))
    wrong: Any = "120"
    with pytest.raises(InvalidArgumentError):
        InMemoryRateLimiter(max_wait=wrong)
    assert isinstance(InMemoryRateLimiter(max_wait=0), InMemoryRateLimiter)


def test_the_rate_limiter_really_waits_when_no_sleep_function_is_given(
    kind: str, waits: _Waits
) -> None:
    now = 0.0
    # segment.all: 20 calls a minute; with the whole limit, the 21st waits for the first to
    # leave.
    limiter = InMemoryRateLimiter(share=1, _now=lambda: now)

    async def twenty_one_async() -> None:
        for _ in range(21):
            await limiter.acquire_async("segment.all")

    if kind == "async":
        asyncio.run(twenty_one_async())
    else:
        for _ in range(21):
            limiter.acquire("segment.all")

    assert waits.of(kind) == [60.0]
    assert waits.of("sync" if kind == "async" else "async") == []


def test_the_rate_limiter_still_counts_after_a_wait_the_calls_that_stay_inside_the_window(
    kind: str,
) -> None:
    now = 0.0
    slept: list[float] = []

    def sleep(seconds: float) -> None:
        nonlocal now
        slept.append(seconds)
        now += seconds

    async def sleep_async(seconds: float) -> None:
        sleep(seconds)

    # segment.all: 20 calls a minute; a tenth of it is 2.
    limiter = InMemoryRateLimiter(
        share=0.1, _now=lambda: now, _sleep=sleep, _async_sleep=sleep_async
    )

    def acquire() -> None:
        if kind == "async":
            asyncio.run(limiter.acquire_async("segment.all"))
        else:
            limiter.acquire("segment.all")

    acquire()  # at 0
    now = 30.0
    acquire()  # at 30 s
    now = 31.0
    acquire()  # waits for the first to leave: 29 s
    acquire()  # waits for the second to leave: 30 s

    assert slept == [29.0, 30.0]


# -- the waits of the client itself (no sleep function given) ------------------------------------


def test_waits_half_a_second_then_a_second_between_the_tries_of_a_read(
    kind: str, waits: _Waits, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The wait gets up to a quarter more, by chance; none here.
    monkeypatch.setattr("random.random", lambda: 0.0)
    api = MockApi().fail().fail().reply(["ok"])
    runner = Runner(kind, api, _sleep=None)

    assert runner.run(lambda newsman: newsman.call("list.all")) == ["ok"]
    assert waits.of(kind) == [0.5, 1.0]
    assert len(api.requests) == 3


def test_waits_up_to_a_quarter_more_by_chance(
    kind: str, waits: _Waits, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("random.random", lambda: 1.0)
    api = MockApi().fail().fail().reply(["ok"])

    Runner(kind, api, _sleep=None).run(lambda newsman: newsman.call("list.all"))

    assert waits.of(kind) == [0.625, 1.25]


def test_a_client_of_your_own_waits_for_real_too(kind: str, waits: _Waits) -> None:
    api = MockApi().fail().reply(["ok"])
    newsman: Any = (
        AsyncNewsman(TOKEN, transport=api.async_transport, retry_delay=4)
        if kind == "async"
        else Newsman(TOKEN, transport=api, retry_delay=4)
    )
    runner = Runner(kind, api)
    runner.newsman = newsman

    assert runner.run(lambda newsman: newsman.call("list.all")) == ["ok"]
    assert len(waits.of(kind)) == 1
    assert 4.0 <= waits.of(kind)[0] <= 5.0


def test_stops_waiting_when_the_task_is_cancelled(monkeypatch: pytest.MonkeyPatch) -> None:
    api = MockApi().fail().reply(["never asked"])
    asked: list[float] = []

    async def body() -> None:
        waiting = asyncio.Event()

        async def sleep(seconds: float) -> None:
            asked.append(seconds)
            waiting.set()
            await asyncio.Event().wait()

        monkeypatch.setattr("anyio.sleep", sleep)
        task = asyncio.ensure_future(api.async_client(_sleep=None).call("list.all"))
        await waiting.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(body())

    assert len(api.requests) == 1
    assert len(asked) == 1


# -- what is refused before anything is sent -----------------------------------------------------


def test_refuses_parameters_that_have_no_json_form(runner: Runner) -> None:
    circular: dict[str, Any] = {}
    circular["self"] = circular

    error = runner.raises(
        lambda newsman: newsman.call(
            "subscriber.saveSubscribe", list_id=1, email="a@example.org", props=circular
        )
    )

    assert isinstance(error, InvalidArgumentError)
    assert "The parameters cannot be encoded as JSON" in str(error)
    assert runner.api.requests == []


def test_refuses_settings_given_as_the_wrong_kind_of_value_and_does_not_convert_them() -> None:
    wrong: Any = "5000"
    for client in (Newsman, AsyncNewsman):
        with pytest.raises(InvalidArgumentError):
            client(TOKEN, timeout=wrong)
        with pytest.raises(InvalidArgumentError):
            client(TOKEN, retry_delay=wrong)
        with pytest.raises(InvalidArgumentError):
            client(TOKEN, max_retries=wrong)


def test_refuses_a_timeout_or_a_retry_delay_that_is_not_a_real_number() -> None:
    for client in (Newsman, AsyncNewsman):
        for value in (float("nan"), float("inf")):
            with pytest.raises(InvalidArgumentError, match="must be greater than zero"):
                client(TOKEN, timeout=value)
            with pytest.raises(InvalidArgumentError, match="The retry delay cannot be negative"):
                client(TOKEN, retry_delay=value)


# -- an answer is an error only when it is the error envelope ------------------------------------


def test_hands_over_an_object_that_merely_has_a_code_and_a_message(runner: Runner) -> None:
    coupon = {"code": "SUMMER", "message": "Ten percent off"}
    runner.api.reply(coupon).reply({"err": False, "code": 5, "message": "fine"})

    assert runner.run(lambda newsman: newsman.call("coupons.all")) == coupon
    assert runner.run(lambda newsman: newsman.call("coupons.all")) == {
        "err": False,
        "code": 5,
        "message": "fine",
    }


@pytest.mark.parametrize(
    "answer",
    [
        {"err": True, "note": "a field that happens to be called err"},
        {"err": True, "code": {"nested": 1}, "message": "not a code"},
        {"err": True, "code": 12, "message": ["not", "a", "text"]},
        {"err": True, "code": None, "message": "no code"},
        {"err": True, "code": 12, "message": None},
        {"err": 1, "code": 12, "message": "err is not true"},
        {"err": "true", "code": 12, "message": "err is not true"},
        [{"err": True, "code": 12, "message": "inside a list"}],
    ],
)
def test_does_not_take_err_true_alone_for_the_envelope(answer: Any, runner: Runner) -> None:
    runner.api.reply(answer)

    assert runner.run(lambda newsman: newsman.call("coupons.all")) == answer


# -- an answer that is not from NewsMAN (a gateway page) -----------------------------------------


def test_a_gateway_page_is_asked_for_again_when_the_call_only_reads(runner: Runner) -> None:
    runner.api.reply_raw(502, GATEWAY_PAGE, {"content-type": "text/html"}).reply(["ok"])

    assert runner.run(lambda newsman: newsman.call("list.all")) == ["ok"]
    assert len(runner.api.requests) == 2


def test_a_gateway_page_is_never_asked_for_again_when_the_call_changes_something(
    runner: Runner,
) -> None:
    # It may have been done.
    runner.api.reply_raw(502, GATEWAY_PAGE, {"content-type": "text/html"}).reply("never asked")

    error = runner.raises(
        lambda newsman: newsman.call(
            "subscriber.saveSubscribe", list_id=1000, email="a@example.org"
        )
    )

    assert isinstance(error, InvalidResponseError)
    assert error.status == 502
    assert len(runner.api.requests) == 1


def test_a_page_of_a_client_mistake_is_not_asked_for_again_even_for_a_read(runner: Runner) -> None:
    runner.api.reply_raw(404, GATEWAY_PAGE, {"content-type": "text/html"}).reply(["never asked"])

    error = runner.raises(lambda newsman: newsman.call("list.all"))

    assert isinstance(error, InvalidResponseError)
    assert len(runner.api.requests) == 1


def test_a_json_answer_of_a_gateway_is_asked_for_again_when_the_call_only_reads(
    runner: Runner,
) -> None:
    runner.api.reply_raw(503, '{"error":"upstream is down"}').reply(["ok"])

    assert runner.run(lambda newsman: newsman.call("list.all")) == ["ok"]


def test_a_transport_error_says_nothing_was_sent_only_when_it_is_told_so() -> None:
    error = TransportError("The connection broke.")

    assert error.connection_failed is False
    assert error.timed_out is False
    assert error.code == ""
    assert TransportError("x", connection_failed=True).connection_failed is True


# -- paging --------------------------------------------------------------------------------------


def test_paging_reads_the_items_of_an_answer_keyed_by_id_and_of_nothing_else(
    runner: Runner,
) -> None:
    runner.api.reply({"11": {"id": 11}, "12": {"id": 12}}).reply("not a list")

    items = runner.collect(
        lambda newsman: newsman.paginate(
            "subscriber.search",
            {"list_id": 1000, "keywords": "", "status": "subscribed"},
            page_size=2,
        )
    )

    assert items == [{"id": 11}, {"id": 12}]
    assert len(runner.api.requests) == 2


@pytest.mark.parametrize(
    "start", [True, False, {}, "abc", "", None, [3], "1e400", float("nan"), float("inf")]
)
def test_paging_starts_from_the_first_page_when_the_given_start_is_not_a_number(
    start: Any, runner: Runner
) -> None:
    runner.api.reply([])

    items = runner.collect(
        lambda newsman: newsman.paginate(
            "subscriber.search",
            {"list_id": 1000, "keywords": "", "status": "subscribed", "start": start},
        )
    )

    assert items == []
    assert last(runner.api).params["start"] == "0"


@pytest.mark.parametrize(
    ("start", "sent"), [("40", "40"), (" 40 ", "40"), ("4e1", "40"), (40.0, "40"), ("+7", "7")]
)
def test_paging_starts_where_a_start_given_as_a_text_of_digits_says(
    start: Any, sent: str, runner: Runner
) -> None:
    runner.api.reply([])

    runner.collect(
        lambda newsman: newsman.paginate(
            "subscriber.search",
            {"list_id": 1000, "keywords": "", "status": "subscribed", "start": start},
        )
    )

    assert last(runner.api).params["start"] == sent


def test_paging_goes_on_in_whole_pages_from_a_start_that_is_not_whole(runner: Runner) -> None:
    runner.api.reply([{"r": 1}, {"r": 2}]).reply([])

    runner.collect(
        lambda newsman: newsman.paginate("subscriber.search", list_id=1, start=2.5, page_size=2)
    )

    assert [request.params["start"] for request in runner.api.requests] == ["2.5", "3"]


# -- small things that must stay as they are -----------------------------------------------------


def test_is_plain_mapping_is_true_for_a_dict_or_another_mapping_only() -> None:
    assert is_plain_mapping(None) is False
    assert is_plain_mapping("text") is False
    assert is_plain_mapping([]) is False
    assert is_plain_mapping([("a", 1)]) is False
    assert is_plain_mapping(object()) is False
    assert is_plain_mapping({"a": 1}) is True
    assert is_plain_mapping(MappingProxyType({"a": 1})) is True


def test_merge_params_gives_a_new_dict_of_the_dict_and_the_names() -> None:
    given = {"a": 1, "b": 2}

    assert merge_params(None, {}) == {}
    assert merge_params(None, {"a": 1}) == {"a": 1}
    assert merge_params(given, {"b": 3, "c": 4}) == {"a": 1, "b": 3, "c": 4}
    assert merge_params(given, {}) is not given
    assert given == {"a": 1, "b": 2}
    wrong: Any = [("a", 1)]
    with pytest.raises(InvalidArgumentError, match="must be a dict of parameter name => value"):
        merge_params(wrong, {})


def test_two_texts_are_compared_whole() -> None:
    assert constant_time_equal("s3cret", "s3cret") is True
    assert constant_time_equal("s3cret", "s3creT") is False
    assert constant_time_equal("s3cret", "s3cret ") is False
    assert constant_time_equal("s3cret", "") is False
    assert constant_time_equal("", "") is True
    assert constant_time_equal("parolă", "parolă") is True
    assert constant_time_equal("parolă", "parola") is False


def test_two_texts_with_half_a_surrogate_pair_are_compared_not_refused() -> None:
    # Text that is not valid Unicode, as a web framework can hand over from a request.
    assert constant_time_equal("s3cret", "s3cret\ud800") is False
    assert constant_time_equal("s3cret\ud800", "s3cret") is False
    assert constant_time_equal("\ud800", "\udc00") is False
    assert constant_time_equal("s3cret\ud800", "s3cret\ud800") is True
    # The half pair is not taken for the character Python would write in its place.
    assert constant_time_equal("?", "\ud800") is False
    assert constant_time_equal("\ufffd", "\ud800") is False


def test_counts_the_changes_that_turn_one_text_into_another() -> None:
    assert levenshtein("kitten", "sitting") == 3
    assert levenshtein("subscriber.search", "subscriber.serach") == 2
    assert levenshtein("", "abc") == 3
    assert levenshtein("abc", "") == 3
    assert levenshtein("abc", "abc") == 0


# -- NOT_GIVEN -----------------------------------------------------------------------------------


def test_not_given_is_one_value_that_is_not_none() -> None:
    assert NotGiven() is NOT_GIVEN
    assert NOT_GIVEN is not None
    assert NOT_GIVEN != None  # noqa: E711 - the point: it does not compare equal to None
    assert bool(NOT_GIVEN) is False
    assert repr(NOT_GIVEN) == "NOT_GIVEN"


def test_not_given_stays_the_same_value_through_a_copy_or_a_pickle() -> None:
    assert copy.copy(NOT_GIVEN) is NOT_GIVEN
    assert copy.deepcopy({"a": NOT_GIVEN})["a"] is NOT_GIVEN
    assert pickle.loads(pickle.dumps(NOT_GIVEN)) is NOT_GIVEN


def test_not_given_inside_a_value_is_not_left_out_it_has_no_json_form(runner: Runner) -> None:
    error = runner.raises(
        lambda newsman: newsman.call("subscriber.saveSubscribe", props={"a": NOT_GIVEN})
    )

    assert isinstance(error, InvalidArgumentError)
    assert runner.api.requests == []


# -- the loops that run a flow -------------------------------------------------------------------


class _Trace:
    """A flow that asks for two calls and a wait, and what was done for it."""

    def __init__(self) -> None:
        self.steps: list[Any] = []
        self.closed = False

    def flow(self) -> Generator[Any, Any, str]:
        try:
            first = yield Call("list.all", {})
            yield Sleep(2.0)
            try:
                second = yield Call("list.count", {"list_id": 1})
            except LookupError as error:
                second = f"caught {error.args[0]}"

            return f"{first}, {second}"
        finally:
            self.closed = True

    def items(self) -> Generator[Any, Any, None]:
        try:
            page = yield Call("subscriber.search", {"start": 0})
            for item in page:
                yield Emit(item)
            yield Sleep(1.0)
            yield Emit("last")
        finally:
            self.closed = True

    def handle(self, step: Any) -> Any:
        self.steps.append(step)
        if isinstance(step, Call) and step.operation == "list.count":
            raise LookupError("no such list")
        if isinstance(step, Call) and step.operation == "subscriber.search":
            return ["a", "b"]
        if isinstance(step, Call):
            return "lists"

        return None

    async def handle_async(self, step: Any) -> Any:
        return self.handle(step)

    def run(self, kind: str) -> Any:
        if kind == "async":
            return asyncio.run(_flow.arun(self.flow(), self.handle_async))

        return _flow.run(self.flow(), self.handle)

    def collect(self, kind: str, limit: int | None = None) -> list[Any]:
        async def read() -> list[Any]:
            pages = _flow.aiterate(self.items(), self.handle_async)
            got: list[Any] = []
            async for item in pages:
                got.append(item)
                if limit is not None and len(got) >= limit:
                    break
            await pages.aclose()  # type: ignore[attr-defined]

            return got

        if kind == "async":
            return asyncio.run(read())

        got: list[Any] = []
        pages = _flow.iterate(self.items(), self.handle)
        for item in pages:
            got.append(item)
            if limit is not None and len(got) >= limit:
                break
        pages.close()  # type: ignore[attr-defined]

        return got


def test_a_flow_gets_the_result_of_each_step_and_its_own_result_is_returned(kind: str) -> None:
    trace = _Trace()

    # The error of a step is raised inside the flow, where the step was asked for.
    assert trace.run(kind) == "lists, caught no such list"
    assert trace.steps == [Call("list.all", {}), Sleep(2.0), Call("list.count", {"list_id": 1})]
    assert trace.closed is True


def test_an_error_a_flow_does_not_catch_comes_out_and_the_flow_is_closed(kind: str) -> None:
    trace = _Trace()

    def refuse(step: Any) -> Any:
        trace.steps.append(step)

        raise PermissionError("refused")

    async def refuse_async(step: Any) -> Any:
        return refuse(step)

    def run() -> Any:
        if kind == "async":
            return asyncio.run(_flow.arun(trace.flow(), refuse_async))

        return _flow.run(trace.flow(), refuse)

    with pytest.raises(PermissionError, match="refused"):
        run()

    assert trace.steps == [Call("list.all", {})]
    assert trace.closed is True


def test_a_flow_that_hands_items_over_is_an_iterator(kind: str) -> None:
    trace = _Trace()

    assert trace.collect(kind) == ["a", "b", "last"]
    # The items are not steps: only the call and the wait were handled.
    assert trace.steps == [Call("subscriber.search", {"start": 0}), Sleep(1.0)]
    assert trace.closed is True


def test_a_flow_is_closed_when_the_caller_stops_iterating(kind: str) -> None:
    trace = _Trace()

    assert trace.collect(kind, limit=1) == ["a"]
    assert trace.steps == [Call("subscriber.search", {"start": 0})]
    assert trace.closed is True


def test_a_flow_does_nothing_until_its_iterator_is_read(kind: str) -> None:
    trace = _Trace()

    pages: Any = (
        _flow.aiterate(trace.items(), trace.handle_async)
        if kind == "async"
        else _flow.iterate(trace.items(), trace.handle)
    )

    assert trace.steps == []
    if kind == "async":
        asyncio.run(pages.aclose())
    else:
        pages.close()


def test_the_steps_of_a_flow_are_values_that_cannot_be_changed() -> None:
    call: Any = Call("list.all", {"a": 1})

    assert call == Call("list.all", {"a": 1}, csv=False)
    assert call != Call("list.all", {"a": 1}, csv=True)
    assert Sleep(1.5).seconds == 1.5
    assert Emit({"r": 1}).item == {"r": 1}
    with pytest.raises(AttributeError):
        call.operation = "list.count"
