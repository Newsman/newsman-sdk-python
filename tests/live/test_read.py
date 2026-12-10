"""The real API, reads."""

from __future__ import annotations

import pytest

from newsman import AuthenticationError, MissingParameterError, UnknownOperationError

from .conftest import TEST_LIST_ID, TOKEN, Live, needs_account

pytestmark = needs_account


def test_lists_the_lists_of_the_account(live: Live) -> None:
    lists = live.run(lambda newsman: newsman.list.all())

    assert len(lists) > 0
    assert sorted(lists[0]) == ["list_id", "list_name", "list_type"]
    assert TEST_LIST_ID in [str(item["list_id"]) for item in lists]


def test_answers_the_same_to_a_get_operation_sent_as_post(live: Live) -> None:
    via_get = live.run(lambda newsman: newsman.call("list.count", list_id=TEST_LIST_ID))
    # A query string over 4096 characters makes the SDK send POST with a JSON body.
    via_post = live.run(
        lambda newsman: newsman.call("list.count", list_id=TEST_LIST_ID, padding="x" * 5000)
    )

    assert isinstance(via_get, int)
    assert via_post == via_get


def test_refuses_a_wrong_key_as_an_authentication_error_with_code_403(live: Live) -> None:
    wrong = f"{TOKEN.partition('-')[0]}-00000000000000000000000000000000"

    error = live.raises(lambda newsman: newsman.list.all(), token=wrong)

    assert isinstance(error, AuthenticationError)
    assert (error.code, error.status) == (403, 400)
    assert "00000000" not in str(error)


def test_names_a_missing_parameter(live: Live) -> None:
    error = live.raises(lambda newsman: newsman.call("list.count"))

    assert isinstance(error, MissingParameterError)
    assert error.parameter == "list_id"


def test_reports_an_unknown_namespace(live: Live) -> None:
    assert isinstance(live.raises(lambda newsman: newsman.call("nope.nope")), UnknownOperationError)


def test_reads_a_csv_answer(live: Live) -> None:
    text = live.run(lambda newsman: newsman.newsletter.all_csv(list_id=TEST_LIST_ID, limit=2))

    assert isinstance(text, str)
    assert "," in text.splitlines()[0]


def test_walks_the_subscribers_page_by_page(live: Live) -> None:
    rows = live.collect(
        lambda newsman: newsman.paginate(
            "subscriber.search",
            list_id=TEST_LIST_ID,
            keywords="",
            status="subscribed",
            page_size=3,
        ),
        limit=8,
    )

    assert len(rows) == 8
    assert len({row["abonat_id"] for row in rows}) == 8


@pytest.mark.parametrize("page_size", [4, 7, 50])
def test_walks_the_history_of_the_test_list_to_the_same_entries_as_one_call(
    live: Live, page_size: int
) -> None:
    # The list needs its history switched on by NewsMAN; with fewer than a few entries there is
    # nothing to page.
    whole = live.run(
        lambda newsman: newsman.call(
            "list.subscribersHistory", list_id=TEST_LIST_ID, count=5000, before_timestamp=0
        )
    )
    if len(whole) < 8:
        pytest.skip("the history of the test list is too short to page")
    # The newest entries only: a list in use can get a new entry between two calls.
    wanted = whole[:60]

    walked = live.collect(
        lambda newsman: newsman.paginate(
            "list.subscribersHistory", list_id=TEST_LIST_ID, page_size=page_size
        ),
        limit=len(wanted),
    )

    assert walked == wanted
