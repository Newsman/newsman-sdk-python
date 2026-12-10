"""Importing subscribers in chunks, and waiting for the imports."""

from __future__ import annotations

import asyncio
import datetime
import json
from collections.abc import AsyncIterator, Iterator
from decimal import Decimal
from typing import Any

import pytest

from newsman import NOT_GIVEN, ApiError, ImportInterruptedError, InvalidArgumentError, NewsmanError
from newsman.importer import AsyncSubscriberImporter, SubscriberImporter
from newsman.testing import MockApi

from .helpers import Runner, last


def rows(count: int, start: int = 0) -> list[dict[str, Any]]:
    return [{"email": f"s{start + n}@newsman.dev"} for n in range(count)]


def importer(runner: Runner, **options: Any) -> Any:
    """The importer of the kind of client the runner has."""
    kind: Any = AsyncSubscriberImporter if runner.kind == "async" else SubscriberImporter

    return kind(runner.newsman, **options)


def source(kind: str, items: list[Any], error: Exception | None = None) -> Any:
    """The items as a generator; as an async generator for the async client."""

    def plain() -> Iterator[Any]:
        yield from items
        if error is not None:
            raise error

    async def asynchronous() -> AsyncIterator[Any]:
        for item in items:
            yield item
        if error is not None:
            raise error

    return asynchronous() if kind == "async" else plain()


def lines_of(api: MockApi) -> list[list[str]]:
    return [str(request.params["json_lines"]).split("\n") for request in api.requests]


class Clock:
    """A clock that moves only when the client waits."""

    def __init__(self) -> None:
        self.now = 0.0
        self.slept: list[float] = []

    def read(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds

    async def sleep_async(self, seconds: float) -> None:
        self.sleep(seconds)

    def runner(self, kind: str, api: MockApi) -> Runner:
        return Runner(kind, api, _sleep=self.sleep_async if kind == "async" else self.sleep)


# -- importing subscribers -------------------------------------------------------------------------


def test_sends_the_rows_in_chunks_and_collects_the_import_ids(runner: Runner) -> None:
    runner.api.reply(["i1"]).reply(["i2", "i3"]).reply("i4")

    ids = runner.run(lambda _: importer(runner, lines_per_call=2).import_(1000, rows(5)))

    assert ids == ["i1", "i2", "i3", "i4"]
    assert [request.operation for request in runner.api.requests] == ["import.jsonl"] * 3
    assert [len(lines) for lines in lines_of(runner.api)] == [2, 2, 1]


def test_sends_a_chunk_as_json_lines_with_the_segments(runner: Runner) -> None:
    runner.api.reply(["i1"])

    runner.run(
        lambda _: importer(runner).import_(
            1000,
            [
                {"email": "a@newsman.dev", "firstname": "Ana", "city": 'Cluj "Napoca"'},
                {"email": "b@newsman.dev", "lastname": "Șerban/Țiriac"},
            ],
            segments=[7, "tag_vip"],
        )
    )

    assert last(runner.api).params == {
        "list_id": 1000,
        "segments": [7, "tag_vip"],
        "json_lines": (
            '{"email":"a@newsman.dev","firstname":"Ana","city":"Cluj \\"Napoca\\""}\n'
            '{"email":"b@newsman.dev","lastname":"Șerban/Țiriac"}'
        ),
    }


def test_sends_null_segments_when_there_are_none_and_no_line_break_after_a_single_row(
    runner: Runner,
) -> None:
    runner.api.reply(["i1"])

    runner.run(lambda _: importer(runner).import_(1000, rows(1)))

    sent = last(runner.api).params
    assert sent["segments"] is None
    # One line alone is a JSON text: NewsMAN would decode it into an object. Text protection
    # sends it encoded once more, so it arrives as the line it is.
    assert sent["json_lines"] == '"{\\"email\\":\\"s0@newsman.dev\\"}"'
    assert json.loads(sent["json_lines"]) == '{"email":"s0@newsman.dev"}'


def test_sends_null_segments_for_an_empty_list_of_segments(runner: Runner) -> None:
    runner.api.reply(["i1"])

    runner.run(lambda _: importer(runner).import_(1000, rows(2), segments=[]))

    assert last(runner.api).params["segments"] is None


def test_schedules_the_import_when_a_delay_is_given(runner: Runner) -> None:
    runner.api.reply(["i1"])

    runner.run(lambda _: importer(runner).import_(1000, rows(1), delay_seconds=3600))

    sent = last(runner.api)
    assert sent.operation == "import.schedulejsonl"
    assert sent.params["delay"] == 3600
    assert sent.params["segments"] is None


def test_reads_rows_from_a_generator_and_from_an_async_source(runner: Runner) -> None:
    runner.api.reply(["i1"]).reply(["i2"])

    ids = runner.run(
        lambda _: importer(runner, lines_per_call=2).import_(1000, source(runner.kind, rows(3)))
    )

    assert ids == ["i1", "i2"]
    assert [len(lines) for lines in lines_of(runner.api)] == [2, 1]


def test_the_async_importer_reads_a_plain_list_and_a_plain_generator(api: MockApi) -> None:
    runner = Runner("async", api)
    api.reply(["i1"]).reply(["i2"])

    assert runner.run(lambda _: importer(runner).import_(1000, rows(2))) == ["i1"]
    assert runner.run(lambda _: importer(runner).import_(1000, source("sync", rows(2)))) == ["i2"]


def test_the_blocking_importer_refuses_an_async_source(api: MockApi) -> None:
    runner = Runner("sync", api)
    rows_from_async = source("async", rows(2))

    with pytest.raises(InvalidArgumentError, match="async source"):
        importer(runner).import_(1000, rows_from_async)
    assert api.requests == []


@pytest.mark.parametrize(
    ("bad", "message"),
    [
        pytest.param({"firstname": "Ana"}, "Subscriber 2 has no email.", id="no email"),
        pytest.param({"email": "  "}, "Subscriber 2 has no email.", id="an empty email"),
        pytest.param({"email": 7}, "Subscriber 2 has no email.", id="an email that is not text"),
        pytest.param(
            ["a@newsman.dev"], "Subscriber 2 must be a dict.", id="a row that is not a dict"
        ),
        pytest.param(
            {"email": "a@newsman.dev", "n": object()},
            "Subscriber 2 cannot be encoded as JSON: ",
            id="a value JSON cannot hold",
        ),
        pytest.param(
            {"email": "a@newsman.dev", "n": float("nan")},
            "Subscriber 2 cannot be encoded as JSON: ",
            id="a number that is not one",
        ),
        pytest.param(
            {"email": "a@newsman.dev", "n": "\ud800"},
            "Subscriber 2 cannot be encoded as JSON: ",
            id="text that is not valid Unicode",
        ),
    ],
)
def test_refuses_a_bad_row_and_sends_nothing(runner: Runner, bad: Any, message: str) -> None:
    error = runner.raises(
        lambda _: importer(runner).import_(1000, [{"email": "ok@newsman.dev"}, bad])
    )

    assert isinstance(error, InvalidArgumentError)
    assert error.message.startswith(message)
    assert runner.api.requests == []


def test_writes_a_row_the_way_the_client_writes_parameters(runner: Runner) -> None:
    runner.api.reply(["i1"])

    runner.run(
        lambda _: importer(runner).import_(
            1000,
            [
                {
                    "email": "a@newsman.dev",
                    "firstname": NOT_GIVEN,
                    "lastname": None,
                    "born": datetime.date(1990, 5, 17),
                    "spent": Decimal("12.5"),
                },
                {"email": "b@newsman.dev"},
            ],
        )
    )

    assert lines_of(runner.api)[0] == [
        '{"email":"a@newsman.dev","lastname":null,"born":"1990-05-17","spent":12.5}',
        '{"email":"b@newsman.dev"}',
    ]


def test_keeps_the_imports_already_queued_when_a_later_row_is_bad(runner: Runner) -> None:
    runner.api.reply(["i1"])

    error = runner.raises(
        lambda _: importer(runner, lines_per_call=2).import_(1000, [*rows(3), {"email": ""}])
    )

    assert isinstance(error, ImportInterruptedError)
    assert isinstance(error, NewsmanError)
    assert error.import_ids == ("i1",)
    assert error.subscribers_sent == 2
    assert isinstance(error.__cause__, InvalidArgumentError)
    assert error.message == (
        "The import stopped after 2 subscriber(s) were sent in 1 import(s): "
        "Subscriber 4 has no email."
    )


def test_keeps_the_imports_already_queued_when_a_later_call_fails(runner: Runner) -> None:
    runner.api.reply(["i1"]).reply_error(
        15, "Api usage limit exceeded. For method import.jsonl max 30 calls / hour are allowed."
    )

    error = runner.raises(lambda _: importer(runner, lines_per_call=2).import_(1000, rows(4)))

    assert isinstance(error, ImportInterruptedError)
    assert error.import_ids == ("i1",)
    assert error.subscribers_sent == 2
    assert isinstance(error.__cause__, ApiError)


def test_keeps_the_imports_already_queued_when_the_source_of_the_rows_fails(
    runner: Runner,
) -> None:
    runner.api.reply(["i1"])
    failing = source(runner.kind, rows(3), RuntimeError("the database went away"))

    error = runner.raises(lambda _: importer(runner, lines_per_call=2).import_(1000, failing))

    assert isinstance(error, ImportInterruptedError)
    assert error.import_ids == ("i1",)
    assert str(error.__cause__) == "the database went away"


def test_reports_a_source_that_fails_before_anything_was_sent_as_it_is(runner: Runner) -> None:
    failing = source(runner.kind, rows(1), RuntimeError("the database went away"))

    error = runner.raises(lambda _: importer(runner).import_(1000, failing))

    assert type(error) is RuntimeError
    assert runner.api.requests == []


def test_reports_the_first_call_that_fails_as_it_is(runner: Runner) -> None:
    runner.api.reply_error(403, "No headers provided")

    error = runner.raises(lambda _: importer(runner).import_(1000, rows(2)))

    assert isinstance(error, ApiError)
    assert not isinstance(error, ImportInterruptedError)


def test_counts_the_bytes_of_the_request_body_not_of_the_raw_lines(runner: Runner) -> None:
    runner.api.always(lambda _request: ["i"])
    # Each line is about 230 bytes raw and about 330 in the body, where its quotes are escaped.
    quotes = '"' * 100
    many = [{"email": f"s{n}@newsman.dev", "note": quotes} for n in range(30)]

    ids = runner.run(lambda _: importer(runner, bytes_per_call=4096).import_(1000, many))

    assert ids == ["i"]
    assert len(runner.api.requests) > 1
    for request in runner.api.requests:
        assert len((request.body or "").encode("utf-8")) <= 4096
    assert sum(len(lines) for lines in lines_of(runner.api)) == 30


def test_counts_the_bytes_of_text_outside_ascii(runner: Runner) -> None:
    runner.api.always(lambda _request: ["i"])
    # 200 characters, 400 bytes.
    many = [{"email": f"s{n}@newsman.dev", "note": "ș" * 200} for n in range(30)]

    runner.run(lambda _: importer(runner, bytes_per_call=4096).import_(1000, many))

    assert len(runner.api.requests) > 4
    for request in runner.api.requests:
        assert len((request.body or "").encode("utf-8")) <= 4096


def test_sends_nothing_for_an_import_of_nothing(runner: Runner) -> None:
    assert runner.run(lambda _: importer(runner).import_(1000, [])) == []
    assert runner.api.requests == []


@pytest.mark.parametrize(
    "options",
    [
        {"lines_per_call": 0},
        {"lines_per_call": 100_001},
        {"lines_per_call": 2.0},
        {"lines_per_call": True},
        {"bytes_per_call": 100},
        {"bytes_per_call": 20_000_001},
        {"bytes_per_call": "4096"},
    ],
)
def test_refuses_settings_outside_what_newsman_accepts(
    runner: Runner, options: dict[str, Any]
) -> None:
    with pytest.raises(InvalidArgumentError, match="per call must be between"):
        importer(runner, **options)


def test_accepts_the_largest_settings_newsman_accepts(runner: Runner) -> None:
    assert SubscriberImporter.MAX_LINES_PER_CALL == 100_000
    assert SubscriberImporter.MAX_BYTES_PER_CALL == 20_000_000

    importer(runner, lines_per_call=100_000, bytes_per_call=20_000_000)
    importer(runner, lines_per_call=1, bytes_per_call=1024)


@pytest.mark.parametrize("delay", [-1, 1.5, "60", True, None])
def test_refuses_a_delay_that_is_not_a_whole_number_of_seconds(runner: Runner, delay: Any) -> None:
    error = runner.raises(lambda _: importer(runner).import_(1, rows(1), delay_seconds=delay))

    assert isinstance(error, InvalidArgumentError)
    assert error.message == "The delay must be a whole number of seconds, zero or more."
    assert runner.api.requests == []


@pytest.mark.parametrize("segments", ["tag_vip", {"tag_vip": 1}, 7])
def test_refuses_segments_that_are_not_a_list(runner: Runner, segments: Any) -> None:
    error = runner.raises(lambda _: importer(runner).import_(1, rows(1), segments=segments))

    assert isinstance(error, InvalidArgumentError)
    assert "must be a list of segment ids" in error.message
    assert runner.api.requests == []


def test_refuses_subscribers_that_cannot_be_read_one_by_one(runner: Runner) -> None:
    error = runner.raises(lambda _: importer(runner).import_(1, 5))

    assert isinstance(error, InvalidArgumentError)
    assert error.message.startswith("The subscribers must be a list")


def test_refuses_the_client_of_the_other_kind(api: MockApi) -> None:
    with pytest.raises(InvalidArgumentError, match="use AsyncSubscriberImporter"):
        SubscriberImporter(api.async_client())  # type: ignore[arg-type]
    with pytest.raises(InvalidArgumentError, match="use SubscriberImporter"):
        AsyncSubscriberImporter(api.client())  # type: ignore[arg-type]


# -- waiting for imports ---------------------------------------------------------------------------


def test_reports_the_status_of_every_import(kind: str, api: MockApi) -> None:
    clock = Clock()
    runner = clock.runner(kind, api)
    api.reply({"status": "finished", "data": {"added": 2}}).reply({"status": "error", "data": {}})

    statuses = runner.run(
        lambda _: importer(runner, _now=clock.read).wait_until_done(["i1", "i2", "i1"])
    )

    assert statuses == {
        "i1": {"status": "finished", "data": {"added": 2}},
        "i2": {"status": "error", "data": {}},
    }
    assert SubscriberImporter.all_finished(statuses) is False
    assert AsyncSubscriberImporter.all_finished({"i1": {"status": "finished"}}) is True
    assert [request.params["import_id"] for request in api.requests] == ["i1", "i2"]
    assert [request.operation for request in api.requests] == ["import.status"] * 2
    assert clock.slept == []


def test_waits_between_rounds_and_asks_again_only_for_the_imports_not_done(
    kind: str, api: MockApi
) -> None:
    clock = Clock()
    runner = clock.runner(kind, api)
    api.reply({"status": "running"}).reply({"status": "finished"})
    api.reply({"status": "new"}).reply({"status": "finished"})

    statuses = runner.run(
        lambda _: importer(runner, _now=clock.read).wait_until_done(["i1", "i2"], interval=2)
    )

    assert SubscriberImporter.all_finished(statuses) is True
    assert clock.slept == [2, 2]
    assert [request.params["import_id"] for request in api.requests] == ["i1", "i2", "i1", "i1"]


def test_gives_up_at_the_timeout_and_reports_the_last_status(kind: str, api: MockApi) -> None:
    clock = Clock()
    runner = clock.runner(kind, api)
    api.always(lambda _request: {"status": "running"})

    statuses = runner.run(
        lambda _: importer(runner, _now=clock.read).wait_until_done(["i1"], timeout=10, interval=4)
    )

    assert statuses == {"i1": {"status": "running"}}
    assert clock.slept == [4, 4]
    assert SubscriberImporter.all_finished(statuses) is False


def test_waits_ten_minutes_at_most_five_seconds_apart_when_nothing_is_said(
    kind: str, api: MockApi
) -> None:
    clock = Clock()
    runner = clock.runner(kind, api)
    api.always(lambda _request: {"status": "running"})

    runner.run(lambda _: importer(runner, _now=clock.read).wait_until_done(["i1"]))

    assert clock.slept == [5.0] * 120
    assert len(api.requests) == 121


def test_takes_the_status_from_an_answer_that_is_only_a_word(runner: Runner) -> None:
    runner.api.reply("finished")

    assert runner.run(lambda _: importer(runner).wait_until_done(["i1"])) == {
        "i1": {"status": "finished"}
    }


def test_reports_an_answer_that_says_nothing_as_an_import_not_done(kind: str, api: MockApi) -> None:
    clock = Clock()
    runner = clock.runner(kind, api)
    api.reply(None).reply(12)

    statuses = runner.run(
        lambda _: importer(runner, _now=clock.read).wait_until_done(["i1"], timeout=3, interval=2)
    )

    assert statuses == {"i1": {}}
    assert SubscriberImporter.all_finished(statuses) is False
    assert clock.slept == [2]


def test_waits_between_two_looks_at_an_import_with_the_clock_of_the_machine(
    kind: str, api: MockApi
) -> None:
    clock = Clock()
    runner = clock.runner(kind, api)
    api.reply({"status": "pending"}).reply({"status": "finished"})

    statuses = runner.run(lambda _: importer(runner).wait_until_done(["i1"], interval=2))

    assert statuses == {"i1": {"status": "finished"}}
    assert clock.slept == [2]
    assert len(api.requests) == 2


def test_stops_waiting_when_a_status_call_fails(runner: Runner) -> None:
    runner.api.reply({"status": "finished"}).reply_error(404, "Import not found")

    error = runner.raises(lambda _: importer(runner).wait_until_done(["i1", "i2"]))

    assert isinstance(error, ApiError)
    assert error.operation == "import.status"


def test_a_wait_that_is_cancelled_stops_asking(api: MockApi) -> None:
    """Async code stops a wait by cancelling its task; the SDK does not swallow that."""

    async def cancelled(seconds: float) -> None:
        raise asyncio.CancelledError

    runner = Runner("async", api, _sleep=cancelled)
    api.always(lambda _request: {"status": "running"})

    with pytest.raises(asyncio.CancelledError):
        runner.run(lambda _: importer(runner).wait_until_done(["i1", "i2"]))

    assert len(api.requests) == 2


def test_asks_nothing_for_no_imports(runner: Runner) -> None:
    assert runner.run(lambda _: importer(runner).wait_until_done([])) == {}
    assert runner.api.requests == []


def test_refuses_import_ids_given_as_one_text(runner: Runner) -> None:
    error = runner.raises(lambda _: importer(runner).wait_until_done("i1"))

    assert isinstance(error, InvalidArgumentError)
    assert error.message == "The import ids must be a list of import ids."
    assert runner.api.requests == []
