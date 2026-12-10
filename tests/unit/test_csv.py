"""The CSV output format: ``call_csv()`` and the generated ``..._csv()`` methods."""

from __future__ import annotations

import pytest

from newsman import (
    ApiError,
    InvalidArgumentError,
    InvalidResponseError,
    RateLimitError,
    operations,
)
from newsman.testing import MockApi

from .helpers import Runner, last


def test_returns_the_csv_text_from_the_csv_url_asking_for_csv_or_json(runner: Runner) -> None:
    runner.api.reply_csv("id,subject\n1,Hello\n")

    text = runner.run(lambda newsman: newsman.newsletter.all_csv(list_id=1))

    assert text == "id,subject\n1,Hello\n"
    assert last(runner.api).url.split("?")[0] == "https://api.newsman.app/v2/newsletter/all.csv"
    assert last(runner.api).url == "https://api.newsman.app/v2/newsletter/all.csv?list_id=1"
    assert last(runner.api).headers["accept"] == "text/csv, application/json"
    assert last(runner.api).method == "GET"
    assert last(runner.api).operation == "newsletter.all"


def test_call_csv_takes_the_parameters_by_name_or_as_a_dict(runner: Runner) -> None:
    runner.api.reply_csv("a\n1\n").reply_csv("a\n2\n")

    by_name = runner.run(lambda newsman: newsman.call_csv("newsletter.all", list_id=1, status=5))
    first = last(runner.api).url
    as_dict = runner.run(
        lambda newsman: newsman.call_csv("newsletter.all", {"list_id": 1, "status": 5})
    )

    assert (by_name, as_dict) == ("a\n1\n", "a\n2\n")
    assert first == "https://api.newsman.app/v2/newsletter/all.csv?list_id=1&status=5"
    assert last(runner.api).url == first


def test_returns_the_text_as_it_came_whatever_it_looks_like(runner: Runner) -> None:
    runner.api.reply_csv("").reply_csv("[1,2]").reply_csv("name\n„Ștefan”;€\r\n")

    assert runner.run(lambda newsman: newsman.call_csv("newsletter.all", list_id=1)) == ""
    # CSV that happens to be JSON is still the file: the content type says so.
    assert runner.run(lambda newsman: newsman.call_csv("newsletter.all", list_id=1)) == "[1,2]"
    assert runner.run(lambda newsman: newsman.call_csv("newsletter.all", list_id=1)) == (
        "name\n„Ștefan”;€\r\n"
    )


def test_takes_any_content_type_that_is_not_json_for_the_file(runner: Runner) -> None:
    runner.api.reply_raw(200, "a,b\n", {"Content-Type": "application/octet-stream"})
    runner.api.reply_raw(200, "a,b\n", {})

    assert runner.run(lambda newsman: newsman.call_csv("newsletter.all", list_id=1)) == "a,b\n"
    assert runner.run(lambda newsman: newsman.call_csv("newsletter.all", list_id=1)) == "a,b\n"


def test_sends_a_csv_call_of_a_write_operation_as_post_to_the_csv_url(runner: Runner) -> None:
    runner.api.reply_csv("a\n")

    runner.run(lambda newsman: newsman.call_csv("future.newThing", list_id=1))

    assert last(runner.api).method == "POST"
    assert last(runner.api).url == "https://api.newsman.app/v2/future/newThing.csv"
    assert last(runner.api).body == '{"list_id":1}'
    assert last(runner.api).headers["accept"] == "text/csv, application/json"


def test_raises_an_error_envelope_as_an_api_error(runner: Runner) -> None:
    runner.api.reply_error(405, "Output format not allowed")

    error = runner.raises(lambda newsman: newsman.call_csv("list.count", list_id=1))

    assert isinstance(error, ApiError)
    assert error.code == 405
    assert error.operation == "list.count"
    assert error.status == 400


def test_raises_an_error_envelope_that_came_with_200_too(runner: Runner) -> None:
    runner.api.reply_error(15, "Api usage limit exceeded. Max 1000 calls", status=200)

    error = runner.raises(lambda newsman: newsman.call_csv("newsletter.all", list_id=1))

    assert isinstance(error, RateLimitError)


def test_treats_a_json_answer_to_a_csv_call_as_an_invalid_response(kind: str, api: MockApi) -> None:
    api.reply([1, 2])

    error = Runner(kind, api, max_retries=0).raises(
        lambda newsman: newsman.call_csv("newsletter.all", list_id=1)
    )

    assert isinstance(error, InvalidResponseError)
    assert str(error) == "NewsMAN answered newsletter.all with HTTP 200 and no CSV."
    assert error.body_excerpt == "[1, 2]"


def test_treats_an_answer_that_is_not_200_as_an_invalid_response(kind: str, api: MockApi) -> None:
    api.reply_raw(502, "<html>Bad Gateway</html>", {"content-type": "text/html"})
    api.reply_raw(204, "", {"content-type": "text/csv"})
    runner = Runner(kind, api, max_retries=0)

    gateway = runner.raises(lambda newsman: newsman.call_csv("newsletter.all", list_id=1))
    empty = runner.raises(lambda newsman: newsman.call_csv("newsletter.all", list_id=1))

    assert isinstance(gateway, InvalidResponseError)
    assert (gateway.status, gateway.operation) == (502, "newsletter.all")
    assert str(gateway) == "NewsMAN answered newsletter.all with HTTP 502 and no CSV."
    assert isinstance(empty, InvalidResponseError)
    assert empty.status == 204


def test_refuses_a_bad_operation_name_before_anything_is_sent(runner: Runner) -> None:
    error = runner.raises(lambda newsman: newsman.call_csv("newsletter/all"))

    assert isinstance(error, InvalidArgumentError)
    assert runner.api.requests == []


def test_knows_which_operations_can_answer_with_csv() -> None:
    assert operations.supports_csv("newsletter.all") is True
    assert operations.supports_csv("automation.stats") is True
    assert operations.supports_csv("list.subscribersEvolution") is True
    assert operations.supports_csv("list.count") is False
    assert operations.supports_csv("nope.nope") is False


@pytest.mark.parametrize("operation", ["automation.stats", "list.subscribersEvolution"])
def test_the_other_csv_operations_have_a_csv_method_too(operation: str, runner: Runner) -> None:
    name = operations.python_name(operation)
    assert name is not None
    namespace, _, method = name.partition(".")

    assert callable(getattr(getattr(runner.newsman, namespace), f"{method}_csv"))
    assert not hasattr(runner.newsman.list, "count_csv")
