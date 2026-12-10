"""Walking the pages of a paged operation: by page number, by offset and by "before this time"."""

from __future__ import annotations

import math
import re
from typing import Any

import pytest

from newsman import ApiError, InvalidArgumentError, paging
from newsman.testing import MockApi, RecordedRequest

from .helpers import Runner


def _as_javascript_writes(number: str) -> str:
    """The text of a number without what a float adds to a whole one: "5.0" is "5"."""
    value = float(number)

    return str(int(value)) if value == int(value) else repr(value)


def _round_half_up(value: float) -> int:
    return math.floor(value + 0.5)


class HistoryServer:
    """Stands in for a NewsMAN history operation that pages with "before_timestamp".

    It holds entries, newest first, and answers a request with the first "count" entries before
    the cursor. Give it to ``MockApi.always()``.

    :param inclusive: "before" also returns the entries at the cursor itself
    :param ignores_the_cursor: A broken server: always the newest entries
    """

    def __init__(self, inclusive: bool = False, ignores_the_cursor: bool = False) -> None:
        self.queries: list[dict[str, Any]] = []
        self._entries: list[tuple[float, dict[str, Any]]] = []
        self._inclusive = inclusive
        self._ignores_the_cursor = ignores_the_cursor

    def add(self, name: str, shown: float, stored: float | None = None) -> None:
        """Adds an entry.

        :param shown: The timestamp the entry carries in the answer
        :param stored: The moment the server compares with, when it has more digits
        """
        self._entries.append(
            (float(shown) if stored is None else stored, {"email": name, "timestamp": shown})
        )
        self._entries.sort(key=lambda row: -row[0])

    def __call__(self, request: RecordedRequest) -> list[dict[str, Any]]:
        query = request.params
        self.queries.append(query)
        count = int(query.get("count", 100))
        before = float(query.get("before_timestamp", 0))

        page: list[dict[str, Any]] = []
        for stored, entry in self._entries:
            newer = stored > before if self._inclusive else stored >= before
            if newer and before > 0 and not self._ignores_the_cursor:
                continue
            page.append(entry)
            if len(page) >= count:
                break

        return page


class ListHistoryServer:
    """Stands in for list.subscribersHistory as the API answers.

    - a page holds one entry less than the count asked for;
    - a whole number other than 0 as cursor is answered with nothing;
    - the decimals of the cursor are read as a number of 1/10000 s ("5.777" is taken as 5.0777);
    - the cut is 1/10000 s earlier than the cursor, on a time with more digits than the entry
      shows.
    """

    def __init__(self) -> None:
        self.queries: list[dict[str, Any]] = []
        self._entries: list[tuple[float, dict[str, Any]]] = []

    def add(self, name: str, stored: float) -> None:
        """Adds an entry.

        :param stored: The moment the server keeps, in microseconds; the entry shows four decimals
        """
        shown = _round_half_up(stored * 1e4) / 1e4
        self._entries.append((stored, {"email": name, "timestamp": shown}))
        self._entries.sort(key=lambda row: -row[0])

    @property
    def emails(self) -> list[str]:
        return [entry["email"] for _, entry in self._entries]

    def __call__(self, request: RecordedRequest) -> list[dict[str, Any]]:
        query = request.params
        self.queries.append(query)
        count = int(query["count"])
        text = _as_javascript_writes(query.get("before_timestamp", "0"))
        seconds, _, decimals = text.partition(".")
        rows = self._entries
        if text != "0":
            cut = -math.inf if decimals == "" else float(seconds) + float(decimals) / 1e4 - 0.0001
            rows = [row for row in rows if row[0] < cut]

        return [entry for _, entry in rows[: count - 1]]


def _emails(items: list[Any]) -> list[str]:
    return [item["email"] for item in items]


def _sent(api: MockApi, *names: str) -> list[tuple[Any, ...]]:
    """The given parameters of every request, as the server would read them."""
    return [tuple(request.params.get(name) for name in names) for request in api.requests]


SERVER_KINDS = pytest.mark.parametrize(
    "inclusive",
    [
        pytest.param(False, id="before means older than"),
        pytest.param(True, id="before includes the moment itself"),
    ],
)

# -- paging by page number and by offset ---------------------------------------------------------


def test_reads_every_page_and_sends_the_start_and_the_size(runner: Runner) -> None:
    runner.api.reply([{"r": 1}, {"r": 2}]).reply([{"r": 3}, {"r": 4}]).reply([{"r": 5}])

    got = runner.collect(
        lambda newsman: newsman.paginate(
            "subscriber.search",
            {"list_id": 1, "keywords": "", "status": "subscribed"},
            page_size=2,
        )
    )

    assert got == [{"r": 1}, {"r": 2}, {"r": 3}, {"r": 4}, {"r": 5}]
    assert _sent(runner.api, "start", "limit") == [("0", "2"), ("1", "2"), ("2", "2")]
    assert _sent(runner.api, "list_id", "keywords", "status") == [("1", "", "subscribed")] * 3


def test_takes_the_parameters_by_name(runner: Runner) -> None:
    runner.api.reply([{"r": 1}])

    got = runner.collect(
        lambda newsman: newsman.paginate(
            "subscriber.search", list_id=1, keywords="", status="subscribed", page_size=2
        )
    )

    assert got == [{"r": 1}]
    assert runner.api.requests[0].url == (
        "https://api.newsman.app/v2/subscriber/search"
        "?list_id=1&keywords=&status=subscribed&limit=2&start=0&since=null"
    )


def test_leaves_the_dict_of_the_caller_as_it_was(runner: Runner) -> None:
    runner.api.reply([{"r": 1}, {"r": 2}]).reply([])
    given = {"list_id": 1}

    runner.collect(lambda newsman: newsman.paginate("subscriber.search", given, page_size=2))

    assert given == {"list_id": 1}


def test_asks_for_the_default_size_of_the_operation(runner: Runner) -> None:
    runner.api.reply([]).reply([]).reply({})

    runner.collect(lambda newsman: newsman.paginate("subscriber.search", list_id=1))
    runner.collect(lambda newsman: newsman.paginate("newsletter.all", list_id=1))
    runner.collect(lambda newsman: newsman.paginate("whatsapp.listCatalogProducts", list_id=1))

    assert [request.params["limit"] for request in runner.api.requests] == ["1000", "100", "50"]


def test_stops_on_an_empty_page(runner: Runner) -> None:
    runner.api.reply([{"r": 1}, {"r": 2}]).reply([])

    got = runner.collect(
        lambda newsman: newsman.paginate("subscriber.search", {"list_id": 1}, page_size=2)
    )

    assert len(got) == 2
    assert len(runner.api.requests) == 2


def test_stops_on_a_page_that_is_not_full(runner: Runner) -> None:
    runner.api.reply([{"r": 1}, {"r": 2}]).reply([{"r": 3}]).reply([{"r": "never asked"}])

    got = runner.collect(
        lambda newsman: newsman.paginate("subscriber.search", {"list_id": 1}, page_size=2)
    )

    assert got == [{"r": 1}, {"r": 2}, {"r": 3}]
    assert len(runner.api.requests) == 2


def test_starts_at_page_1_where_the_api_counts_from_1_and_where_the_caller_says(
    runner: Runner,
) -> None:
    runner.api.reply([]).reply([])
    runner.collect(
        lambda newsman: newsman.paginate("coupons.getCouponCodes", list_id=1, coupon_id="c")
    )
    first = runner.api.requests[-1].params["start"]
    runner.collect(lambda newsman: newsman.paginate("subscriber.search", list_id=1, start=7))

    assert first == "1"
    assert runner.api.requests[-1].params["start"] == "7"


def test_goes_on_from_the_page_the_caller_started_at(runner: Runner) -> None:
    runner.api.reply([{"r": 1}, {"r": 2}]).reply([{"r": 3}])

    runner.collect(
        lambda newsman: newsman.paginate("subscriber.search", list_id=1, start=7, page_size=2)
    )

    assert _sent(runner.api, "start") == [("7",), ("8",)]


def test_advances_an_offset_by_the_page_size(runner: Runner) -> None:
    runner.api.reply([{"r": 1}, {"r": 2}]).reply([{"r": 3}])

    runner.collect(
        lambda newsman: newsman.paginate(
            "feeds.getFeedProducts", {"list_id": 1, "feed_id": 2}, page_size=2
        )
    )

    assert _sent(runner.api, "start") == [("0",), ("2",)]


def test_reads_the_items_from_a_key_of_the_answer(runner: Runner) -> None:
    runner.api.reply({"records": [{"r": 1}, {"r": 2}], "total": 3}).reply({"records": [{"r": 3}]})

    got = runner.collect(
        lambda newsman: newsman.paginate("whatsapp.listCatalogProducts", list_id=1, page_size=2)
    )

    assert got == [{"r": 1}, {"r": 2}, {"r": 3}]
    assert runner.api.requests[1].params["offset"] == "2"


@pytest.mark.parametrize("answer", [{"total": 0}, {"records": None}, {"records": "x"}, [], None])
def test_reads_nothing_from_an_answer_without_the_key_of_the_items(
    answer: Any, runner: Runner
) -> None:
    runner.api.reply(answer)

    got = runner.collect(
        lambda newsman: newsman.paginate("whatsapp.listCatalogProducts", list_id=1)
    )

    assert got == []
    assert len(runner.api.requests) == 1


def test_refuses_an_operation_that_is_not_paged_and_a_page_size_out_of_range_before_any_call(
    runner: Runner,
) -> None:
    newsman = runner.newsman

    with pytest.raises(InvalidArgumentError, match=r"list\.all is not a paged operation\. The"):
        newsman.paginate("list.all")
    with pytest.raises(InvalidArgumentError, match="must be between 1 and 1000"):
        newsman.paginate("subscriber.search", {}, page_size=5000)
    with pytest.raises(InvalidArgumentError, match="between 50 and 10000"):
        newsman.paginate("transactional.accountHistory", {"list_id": 1}, page_size=49)
    assert runner.api.requests == []
    described = paging.describe("transactional.emailHistory")
    assert described is not None
    assert described.min_size == 50
    described = paging.describe("subscriber.search")
    assert described is not None
    assert described.min_size == 1


@pytest.mark.parametrize("page_size", [0, -1, 1001, 2.0, "10", True])
def test_refuses_the_page_size(page_size: Any, runner: Runner) -> None:
    with pytest.raises(InvalidArgumentError, match=r"The page size of subscriber\.search must be"):
        runner.newsman.paginate("subscriber.search", list_id=1, page_size=page_size)

    assert runner.api.requests == []


def test_takes_the_smallest_and_the_largest_page_size(runner: Runner) -> None:
    runner.api.reply([]).reply([])

    runner.collect(lambda newsman: newsman.paginate("subscriber.search", list_id=1, page_size=1))
    runner.collect(lambda newsman: newsman.paginate("subscriber.search", list_id=1, page_size=1000))

    assert _sent(runner.api, "limit") == [("1",), ("1000",)]


def test_names_the_paged_operations_in_the_refusal() -> None:
    api = MockApi()

    with pytest.raises(InvalidArgumentError) as refused:
        api.client().paginate("nope.nope")

    assert str(refused.value) == (
        "nope.nope is not a paged operation. The paged operations are: "
        + ", ".join(paging.operations())
        + "."
    )


def test_sends_nothing_until_it_is_iterated(runner: Runner) -> None:
    runner.newsman.paginate("subscriber.search", {"list_id": 1})

    assert runner.api.requests == []


def test_fetches_a_page_only_when_its_items_are_needed(runner: Runner) -> None:
    runner.api.reply([{"r": 1}, {"r": 2}]).reply([{"r": 3}, {"r": 4}])

    got = runner.collect(
        lambda newsman: newsman.paginate("subscriber.search", {"list_id": 1}, page_size=2),
        limit=2,
    )

    # The caller stopped after the first page: the second was never asked for.
    assert got == [{"r": 1}, {"r": 2}]
    assert len(runner.api.requests) == 1
    assert runner.api.queued == 1


def test_raises_the_failure_of_a_page_after_handing_over_the_pages_before_it(
    runner: Runner,
) -> None:
    runner.api.reply([{"r": 1}, {"r": 2}]).reply_error(403, "Invalid API Key")
    got: list[Any] = []

    def walk(newsman: Any) -> Any:
        pages = newsman.paginate("subscriber.search", {"list_id": 1}, page_size=2)
        if runner.kind == "async":

            async def read() -> None:
                async for item in pages:
                    got.append(item)  # noqa: PERF401 - one at a time: the walk fails part-way

            return read()
        for item in pages:
            got.append(item)  # noqa: PERF402 - one at a time: the walk fails part-way

        return None

    error = runner.raises(walk)

    assert isinstance(error, ApiError)
    assert error.operation == "subscriber.search"
    assert got == [{"r": 1}, {"r": 2}]


def test_tries_a_page_that_failed_again_like_any_read(runner: Runner) -> None:
    runner.api.reply([{"r": 1}, {"r": 2}]).fail().reply([{"r": 3}])

    got = runner.collect(
        lambda newsman: newsman.paginate("subscriber.search", {"list_id": 1}, page_size=2)
    )

    assert got == [{"r": 1}, {"r": 2}, {"r": 3}]
    assert _sent(runner.api, "start") == [("0",), ("1",), ("1",)]


def test_walks_with_the_settings_of_a_copy_made_by_with_options(runner: Runner) -> None:
    runner.api.reply([{"r": 1}])

    runner.collect(
        lambda newsman: newsman.with_options(timeout=120).paginate("subscriber.search", list_id=1)
    )

    assert runner.api.requests[0].timeout == 120.0


def test_knows_the_paged_operations() -> None:
    assert paging.supports("subscriber.search") is True
    assert paging.supports("list.all") is False
    assert paging.describe("list.all") is None
    assert "transactional.emailHistory" in paging.operations()
    assert all(paging.supports(operation) for operation in paging.operations())
    assert len(paging.operations()) == 13


# -- paging by "before this time" ----------------------------------------------------------------


def test_reads_every_page_asking_from_a_little_after_the_last_timestamp(runner: Runner) -> None:
    runner.api.reply([{"timestamp": 30.5}, {"timestamp": 20.25}])
    runner.api.reply([{"timestamp": 10.0}]).reply([])

    got = runner.collect(
        lambda newsman: newsman.paginate("list.subscribersHistory", {"list_id": 1}, page_size=2)
    )

    assert len(got) == 3
    assert runner.api.requests[0].params["before_timestamp"] == "0"
    # Two steps of 1/10000 s after the last entry: one step gives that entry only some of the
    # time on the real API.
    assert runner.api.requests[1].params["before_timestamp"] == "20.2502"
    # A page one short of the size is a full page on the real API: the walk asks once more.
    assert len(runner.api.requests) == 3


def test_asks_for_the_page_size_each_time_while_the_walk_moves_on(runner: Runner) -> None:
    runner.api.reply([{"timestamp": 30.5}, {"timestamp": 20.25}])
    runner.api.reply([{"timestamp": 15.5}, {"timestamp": 10.75}]).reply([])

    runner.collect(
        lambda newsman: newsman.paginate("list.subscribersHistory", {"list_id": 1}, page_size=2)
    )

    assert _sent(runner.api, "before_timestamp", "count") == [
        ("0", "2"),
        ("20.2502", "2"),
        ("10.7502", "2"),
    ]


def test_keeps_a_microtime_cursor_after_pages_that_end_on_a_whole_second(runner: Runner) -> None:
    # Once an entry had decimals the history is in microtime, where a whole-number cursor is
    # answered with nothing.
    runner.api.reply([{"timestamp": 30.5}, {"timestamp": 20}])
    runner.api.reply([{"timestamp": 15}, {"timestamp": 10}]).reply([])

    runner.collect(
        lambda newsman: newsman.paginate("list.subscribersHistory", {"list_id": 1}, page_size=2)
    )

    assert _sent(runner.api, "before_timestamp") == [("0",), ("20.0002",), ("10.0002",)]


@pytest.mark.parametrize("page_size", [4, 7, 10, 50])
def test_reads_the_history_of_a_list_whole_as_the_real_api_answers_it(
    page_size: int, runner: Runner
) -> None:
    server = ListHistoryServer()
    # A steady run of moments, the same every time: some a few microseconds apart, some a
    # second apart, many whose fourth decimal is 0.
    seed = 7.0

    def following() -> float:
        nonlocal seed
        seed = math.fmod(seed * 1103515245.0 + 12345.0, 2147483648.0)

        return seed / 2147483648.0

    moment = 1796734200.0
    for n in range(160):
        chance = following()
        if chance < 0.3:
            moment -= 0.00003
        elif chance < 0.6:
            moment -= 0.0001
        elif chance < 0.8:
            moment -= 0.001
        else:
            moment -= following() * 2
        server.add(f"e{n}", _round_half_up(moment * 1e3) / 1e3 if n % 9 == 0 else moment)
    runner.api.always(server)

    emails = _emails(
        runner.collect(
            lambda newsman: newsman.paginate(
                "list.subscribersHistory", {"list_id": 1}, page_size=page_size
            )
        )
    )

    assert emails == server.emails
    assert len(emails) == 160
    for query in server.queries[1:]:
        # Never a whole number, never a fourth decimal of 0.
        assert re.fullmatch(r"\d+\.\d{3}[1-9]", query["before_timestamp"])


def test_stops_when_a_history_of_a_list_is_answered_with_the_same_page_again_and_again(
    runner: Runner,
) -> None:
    page = [{"timestamp": 30.5001}, {"timestamp": 30.5001}, {"timestamp": 30.5001}]
    for _ in range(8):
        runner.api.reply(page)

    got = runner.collect(
        lambda newsman: newsman.paginate("list.subscribersHistory", {"list_id": 1}, page_size=4)
    )

    assert len(got) == 3
    # Nothing new in the second page: the third asks for twice as many, and comes short.
    assert _sent(runner.api, "before_timestamp", "count") == [
        ("0", "4"),
        ("30.5003", "4"),
        ("30.5003", "8"),
    ]


def test_leaves_the_cursor_out_of_the_first_call_where_it_is_optional(runner: Runner) -> None:
    runner.api.reply([])

    runner.collect(
        lambda newsman: newsman.paginate(
            "transactional.emailHistory", {"list_id": 1, "email": "a@x.ro"}, page_size=50
        )
    )

    assert "before_timestamp" not in runner.api.requests[0].params
    assert runner.api.requests[0].params["count"] == "50"


@pytest.mark.parametrize("start", [1700000000, "1700000000", 1700000000.0])
def test_starts_where_the_caller_says(start: Any, runner: Runner) -> None:
    runner.api.reply([])

    runner.collect(
        lambda newsman: newsman.paginate(
            "transactional.emailHistory",
            {"list_id": 1, "email": "a@x.ro", "before_timestamp": start},
            page_size=50,
        )
    )

    assert runner.api.requests[0].params["before_timestamp"] == "1700000000"


@pytest.mark.parametrize("start", [None, "", "soon", True, [1700000000]])
def test_starts_from_now_when_the_given_cursor_is_not_a_number(start: Any, runner: Runner) -> None:
    runner.api.reply([]).reply([])

    runner.collect(
        lambda newsman: newsman.paginate(
            "transactional.emailHistory", list_id=1, email="a@x.ro", before_timestamp=start
        )
    )
    runner.collect(
        lambda newsman: newsman.paginate(
            "list.subscribersHistory", list_id=1, before_timestamp=start
        )
    )

    # Optional for one operation, required for the other.
    assert "before_timestamp" not in runner.api.requests[0].params
    assert runner.api.requests[1].params["before_timestamp"] == "0"


@SERVER_KINDS
def test_neither_loses_nor_repeats_entries_that_share_a_timestamp(
    inclusive: bool, runner: Runner
) -> None:
    # 120 entries, 40 in each of three seconds, read 50 at a time: every page ends inside a
    # second.
    server = HistoryServer(inclusive)
    for second in (1700000003, 1700000002, 1700000001):
        for n in range(40):
            server.add(f"{second}-{n}", second)
    runner.api.always(server)

    emails = _emails(
        runner.collect(
            lambda newsman: newsman.paginate(
                "list.subscribersHistory", {"list_id": 1}, page_size=50
            )
        )
    )

    assert len(emails) == 120
    assert len(set(emails)) == 120
    assert len(server.queries) <= 6


@SERVER_KINDS
def test_reads_all_microtime_entries(inclusive: bool, runner: Runner) -> None:
    server = HistoryServer(inclusive)
    for n in range(95):
        # Two entries share every other timestamp.
        server.add(f"e{n}", _round_half_up((1563894796.9118 - (n // 2) * 0.0003) * 1e4) / 1e4)
    runner.api.always(server)

    emails = _emails(
        runner.collect(
            lambda newsman: newsman.paginate(
                "list.subscribersHistory", {"list_id": 1}, page_size=10
            )
        )
    )

    assert len(emails) == 95
    assert len(set(emails)) == 95


def test_loses_nothing_when_the_server_compares_with_more_digits_than_it_shows(
    runner: Runner,
) -> None:
    server = HistoryServer()
    server.add("newest", 1563894797.5, 1563894797.5)
    server.add("a", 1563894796.9118, 1563894796.911849)
    server.add("b", 1563894796.9118, 1563894796.911841)
    server.add("oldest", 1563894790.25, 1563894790.25)
    runner.api.always(server)

    emails = _emails(
        runner.collect(
            lambda newsman: newsman.paginate("list.subscribersHistory", {"list_id": 1}, page_size=2)
        )
    )

    assert emails == ["newest", "a", "b", "oldest"]


@SERVER_KINDS
def test_hands_over_both_of_two_entries_alike_in_every_field(
    inclusive: bool, runner: Runner
) -> None:
    server = HistoryServer(inclusive)
    server.add("newest", 1700000003)
    server.add("twin", 1700000002)
    server.add("twin", 1700000002)
    server.add("oldest", 1700000001)
    runner.api.always(server)

    emails = _emails(
        runner.collect(
            lambda newsman: newsman.paginate("list.subscribersHistory", {"list_id": 1}, page_size=2)
        )
    )

    assert emails == ["newest", "twin", "twin", "oldest"]


def test_cannot_loop_for_ever_on_a_server_that_ignores_the_cursor(runner: Runner) -> None:
    server = HistoryServer(False, True)
    for second in (30, 20, 10):
        server.add(f"e{second}", second)
    runner.api.always(server)

    got = runner.collect(
        lambda newsman: newsman.paginate("list.subscribersHistory", {"list_id": 1}, page_size=2)
    )

    assert len(got) == 2
    assert len(server.queries) <= 3


@SERVER_KINDS
def test_goes_on_to_older_entries_past_more_entries_with_one_timestamp_than_a_page_holds(
    inclusive: bool, runner: Runner
) -> None:
    server = HistoryServer(inclusive)
    for n in range(5):
        server.add(f"same{n}", 1700000002)
    server.add("older", 1700000001)
    runner.api.always(server)

    emails = _emails(
        runner.collect(
            lambda newsman: newsman.paginate("list.subscribersHistory", {"list_id": 1}, page_size=2)
        )
    )

    assert "older" in emails
    assert len(set(emails)) == len(emails)
    assert len(server.queries) <= 6


def test_steps_past_a_moment_that_holds_more_entries_than_the_largest_page_and_then_stops(
    runner: Runner,
) -> None:
    # 5000 is the largest page of this operation; the real API then answers 4999 entries.
    page = [{"timestamp": 30.5002}] * 4999
    for _ in range(8):
        runner.api.reply(page)

    got = runner.collect(
        lambda newsman: newsman.paginate("list.subscribersHistory", {"list_id": 1}, page_size=5000)
    )

    assert len(got) == 4999
    # The same page every time: two steps after the moment, one step, the moment, one before.
    assert _sent(runner.api, "before_timestamp") == [
        ("0",),
        ("30.5004",),
        ("30.5003",),
        ("30.5002",),
        ("30.5001",),
    ]


def test_never_steps_to_a_cursor_whose_fourth_decimal_is_0(runner: Runner) -> None:
    page = [{"timestamp": 30.5009}] * 4999
    for _ in range(8):
        runner.api.reply(page)

    got = runner.collect(
        lambda newsman: newsman.paginate("list.subscribersHistory", {"list_id": 1}, page_size=5000)
    )

    assert len(got) == 4999
    # One step after the moment would be 30.5010, which NewsMAN reads as 30.0501: left out.
    assert _sent(runner.api, "before_timestamp") == [
        ("0",),
        ("30.5011",),
        ("30.5009",),
        ("30.5008",),
    ]


def test_stops_when_every_step_around_a_moment_brought_nothing_new(runner: Runner) -> None:
    # A server that answers every cursor with the same page, an older entry first.
    page = [{"timestamp": 30.5001}] + [{"timestamp": 30.5002}] * 4998
    for _ in range(8):
        runner.api.reply(page)

    got = runner.collect(
        lambda newsman: newsman.paginate("list.subscribersHistory", {"list_id": 1}, page_size=5000)
    )

    assert len(got) == 4999
    assert len(runner.api.requests) == 5
    assert runner.api.queued == 3


@pytest.mark.parametrize(
    ("second", "cursors"), [(30, ["0", "31", "30", "29"]), (1, ["0", "2", "1", "0"])]
)
def test_stops_when_a_history_in_whole_seconds_is_answered_with_the_same_page_again_and_again(
    second: int, cursors: list[str], runner: Runner
) -> None:
    for _ in range(8):
        runner.api.reply([{"timestamp": second}, {"timestamp": second}])

    got = runner.collect(
        lambda newsman: newsman.paginate("list.subscribersHistory", {"list_id": 1}, page_size=2)
    )

    assert len(got) == 2
    # After the second, the second itself, then the one before: nothing new, so it ends.
    assert [request.params["before_timestamp"] for request in runner.api.requests] == cursors


def test_asks_with_a_cursor_of_four_decimals_whatever_the_arithmetic_leaves_behind(
    kind: str,
) -> None:
    # 1563894796.9118 + 0.0001 is 1563894796.9118998 in floating point. Two steps after it is
    # ...9120, whose last decimal is 0 and would be read as ...0912: one more step.
    runner = Runner(kind, MockApi())
    runner.api.reply([{"timestamp": 1563894797.5}, {"timestamp": 1563894796.9118}]).reply([])
    runner.collect(
        lambda newsman: newsman.paginate("list.subscribersHistory", {"list_id": 1}, page_size=2)
    )

    assert runner.api.requests[1].params["before_timestamp"] == "1563894796.9121"

    # A moment that fills pages: five entries of one timestamp, by pages of two.
    server = HistoryServer(True)
    for n in range(5):
        server.add(f"same{n}", 5.3333)
    server.add("older", 5.1)
    runner = Runner(kind, MockApi().always(server))
    emails = _emails(
        runner.collect(
            lambda newsman: newsman.paginate("list.subscribersHistory", {"list_id": 1}, page_size=2)
        )
    )

    assert "older" in emails
    # The five entries of one moment do not fit a page of two: the walk asks for four, then for
    # eight, from the same cursor.
    assert [(query["before_timestamp"], query["count"]) for query in server.queries] == [
        ("0", "2"),
        ("5.3335", "2"),
        ("5.3335", "4"),
        ("5.3335", "8"),
    ]


def test_reads_the_transactional_history_whole_when_a_page_ends_between_two_entries_of_a_second(
    runner: Runner,
) -> None:
    # As the API answers: whole seconds, "before" leaves out
    # the second itself, no cursor in the first call.
    server = HistoryServer()
    for n in range(130):
        # Entries 49 and 50, the last of the first page and the first of the second, share a
        # second.
        server.add(f"e{n}", 1787000000 - (49 if n == 50 else n))
    runner.api.always(server)

    emails = _emails(
        runner.collect(
            lambda newsman: newsman.paginate(
                "transactional.accountHistory", {"list_id": 1}, page_size=50
            )
        )
    )

    assert len(emails) == 130
    assert len(set(emails)) == 130
    assert "before_timestamp" not in server.queries[0]
    assert server.queries[1]["before_timestamp"] == "1786999952"


def test_reads_a_history_whose_timestamps_come_as_text(runner: Runner) -> None:
    runner.api.reply([{"timestamp": "1700000003"}, {"timestamp": "1700000002"}])
    runner.api.reply([{"timestamp": "1700000001.5000"}]).reply([])

    got = runner.collect(
        lambda newsman: newsman.paginate("list.subscribersHistory", {"list_id": 1}, page_size=2)
    )

    assert len(got) == 3
    assert _sent(runner.api, "before_timestamp") == [("0",), ("1700000003",), ("1700000001.5002",)]


@pytest.mark.parametrize("timestamp", [None, "soon", True, [1], "1e400"])
def test_stops_after_a_full_page_whose_last_entry_has_no_usable_timestamp(
    timestamp: Any, runner: Runner
) -> None:
    runner.api.reply([{"email": "a", "timestamp": 30}, {"email": "b", "timestamp": timestamp}])
    runner.api.reply([{"email": "never asked"}])

    got = runner.collect(
        lambda newsman: newsman.paginate("list.subscribersHistory", {"list_id": 1}, page_size=2)
    )

    assert _emails(got) == ["a", "b"]
    assert len(runner.api.requests) == 1


def test_hands_over_entries_that_are_not_objects_and_stops(runner: Runner) -> None:
    runner.api.reply(["a", 5])

    got = runner.collect(
        lambda newsman: newsman.paginate("list.subscribersHistory", {"list_id": 1}, page_size=2)
    )

    assert got == ["a", 5]
    assert len(runner.api.requests) == 1
