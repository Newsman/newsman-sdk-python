"""The kit for the tests of an application that uses the SDK: ``newsman.testing.MockApi``."""

from __future__ import annotations

import asyncio
import dataclasses
from typing import Any

import pytest

from newsman import ApiError, AsyncNewsman, InvalidResponseError, Newsman, TransportError
from newsman.testing import MockApi, RecordedRequest
from newsman.transport import AsyncTransport, HttpRequest, HttpResponse, Transport

from .helpers import Runner, last

# -- the answers ---------------------------------------------------------------------------------


def test_answers_with_the_queued_results_in_order(runner: Runner) -> None:
    runner.api.reply([{"list_id": "1"}]).reply(5).reply(None).reply("text").reply({"a": [True]})

    answers = [runner.run(lambda newsman: newsman.call("list.all")) for _ in range(5)]

    assert answers == [[{"list_id": "1"}], 5, None, "text", {"a": [True]}]
    assert runner.api.queued == 0


def test_every_method_that_queues_gives_the_mock_back() -> None:
    api = MockApi()

    assert api.reply(1) is api
    assert api.reply_error(403, "Invalid API Key") is api
    assert api.reply_csv("a\n") is api
    assert api.reply_raw(200, "[]") is api
    assert api.fail() is api
    assert api.reply_with(lambda request: 1) is api
    assert api.always(lambda request: 1) is api
    assert api.queued == 6


def test_reply_error_answers_the_way_newsman_refuses_a_call(runner: Runner) -> None:
    runner.api.reply_error(403, "Invalid API Key").reply_error(15, "Too many", 429)

    first = runner.raises(lambda newsman: newsman.call("list.all"))
    second = runner.raises(lambda newsman: newsman.call("list.all"))

    assert isinstance(first, ApiError)
    assert (first.code, first.message, first.status) == (403, "Invalid API Key", 400)
    assert isinstance(second, ApiError)
    assert (second.code, second.status) == (15, 429)


def test_reply_csv_answers_a_csv_call(runner: Runner) -> None:
    runner.api.reply_csv("id,subject\n1,Hello\n")

    text = runner.run(lambda newsman: newsman.call_csv("newsletter.all", list_id=1))

    assert text == "id,subject\n1,Hello\n"


def test_reply_raw_answers_with_any_status_body_and_headers(kind: str, api: MockApi) -> None:
    api.reply_raw(503, "<html>Down</html>", {"Content-Type": "text/html", "Retry-After": "5"})
    api.reply_raw(200, "[1]")

    error = Runner(kind, api, max_retries=0).raises(lambda newsman: newsman.call("list.all"))

    assert isinstance(error, InvalidResponseError)
    assert (error.status, error.body_excerpt) == (503, "<html>Down</html>")
    # The headers are kept under lower-case names; JSON is the content type when none is given.
    direct = MockApi().reply_raw(204, "", {"X-Trace": "abc"}).reply_raw(200, "[]")
    request = HttpRequest("GET", "https://api.newsman.app/v2/list/all")
    assert direct.send(request, 1.0) == HttpResponse(204, {"x-trace": "abc"}, "")
    assert direct.send(request, 1.0).content_type == "application/json"


def test_fail_makes_the_call_raise_a_transport_error(kind: str, api: MockApi) -> None:
    runner = Runner(kind, api, max_retries=0)
    api.fail().fail("No route.", connection_failed=True, code="OSError").fail(timed_out=True)

    broken = runner.raises(lambda newsman: newsman.call("list.all"))
    unreachable = runner.raises(lambda newsman: newsman.call("list.all"))
    slow = runner.raises(lambda newsman: newsman.call("list.all"))

    assert isinstance(broken, TransportError)
    assert str(broken) == "The request to api.newsman.app failed: connection reset."
    assert (broken.code, broken.connection_failed, broken.timed_out) == (
        "ConnectionResetError",
        False,
        False,
    )
    assert isinstance(unreachable, TransportError)
    assert (str(unreachable), unreachable.code, unreachable.connection_failed) == (
        "No route.",
        "OSError",
        True,
    )
    assert isinstance(slow, TransportError)
    assert (slow.code, slow.connection_failed, slow.timed_out) == ("TIMEOUT", False, True)
    assert len(api.requests) == 3


def test_reply_with_works_the_answer_out_from_the_request(runner: Runner) -> None:
    seen: list[RecordedRequest] = []

    def count(request: RecordedRequest) -> int:
        seen.append(request)

        return int(request.params["list_id"]) * 2

    runner.api.reply_with(count).reply("next in the queue")

    assert runner.run(lambda newsman: newsman.call("list.count", list_id=21)) == 42
    assert runner.run(lambda newsman: newsman.call("list.count", list_id=21)) == "next in the queue"
    assert seen == [runner.api.requests[0]]


def test_a_handler_may_answer_with_a_whole_http_response(runner: Runner) -> None:
    envelope = '{"err":true,"code":9,"message":"No"}'
    refused = HttpResponse(400, {"content-type": "application/json"}, envelope)
    runner.api.reply_with(lambda request: refused)
    runner.api.always(lambda request: HttpResponse(200, {"content-type": "text/csv"}, "a\n"))

    error = runner.raises(lambda newsman: newsman.call("list.all"))

    assert isinstance(error, ApiError)
    assert error.code == 9
    assert runner.run(lambda newsman: newsman.call_csv("newsletter.all", list_id=1)) == "a\n"


def test_fails_a_request_nobody_prepared_an_answer_for_naming_the_address(
    kind: str, api: MockApi
) -> None:
    error = Runner(kind, api, max_retries=0).raises(
        lambda newsman: newsman.call("list.count", list_id=1)
    )

    # Not an error of the SDK: the test itself is wrong, and no "except NewsmanError" hides it.
    assert type(error) is AssertionError
    assert str(error) == (
        "MockApi has no queued response left for the request to "
        "https://api.newsman.app/v2/list/count?list_id=1."
    )
    assert len(api.requests) == 1


def test_answers_with_the_standing_handler_once_the_queue_is_used_up(runner: Runner) -> None:
    runner.api.reply(["first"]).always(lambda request: [request.operation])

    assert runner.run(lambda newsman: newsman.call("list.all")) == ["first"]
    assert runner.run(lambda newsman: newsman.call("list.all")) == ["list.all"]
    assert runner.run(lambda newsman: newsman.call("segment.all", list_id=1)) == ["segment.all"]
    assert runner.api.queued == 0


def test_the_last_standing_handler_given_is_the_one_that_answers(runner: Runner) -> None:
    runner.api.always(lambda request: "old").always(lambda request: "new")

    assert runner.run(lambda newsman: newsman.call("list.all")) == "new"


def test_counts_the_answers_still_queued(runner: Runner) -> None:
    runner.api.reply(1).reply(2).fail()
    assert runner.api.queued == 3

    runner.run(lambda newsman: newsman.call("list.all"))

    assert runner.api.queued == 2


# -- what it records -----------------------------------------------------------------------------


def test_has_no_last_request_before_anything_was_sent() -> None:
    api = MockApi()

    assert api.last_request is None
    assert api.requests == []
    assert api.queued == 0


def test_records_a_get_with_its_query_string_as_text(runner: Runner) -> None:
    runner.api.reply([])
    runner.run(
        lambda newsman: newsman.call(
            "subscriber.getByEmail", list_id=1000, email="ana+x@newsman.dev", empty="", flag=True
        )
    )

    request = last(runner.api)
    assert request.method == "GET"
    assert request.operation == "subscriber.getByEmail"
    assert request.url == (
        "https://api.newsman.app/v2/subscriber/getByEmail"
        "?list_id=1000&email=ana%2Bx%40newsman.dev&empty=&flag=true"
    )
    assert request.body is None
    # As the server would read them: every value still text, an empty one kept.
    assert request.params == {
        "list_id": "1000",
        "email": "ana+x@newsman.dev",
        "empty": "",
        "flag": "true",
    }
    assert request.timeout == 30.0


def test_records_a_post_with_its_json_body_decoded(runner: Runner) -> None:
    runner.api.reply(1)
    runner.run(
        lambda newsman: newsman.call(
            "subscriber.saveSubscribe", list_id=1, email="a@newsman.dev", props={"city": "Iași"}
        )
    )

    request = last(runner.api)
    assert request.method == "POST"
    assert request.operation == "subscriber.saveSubscribe"
    assert request.url == "https://api.newsman.app/v2/subscriber/saveSubscribe"
    assert request.body == (
        '{"list_id":1,"email":"a@newsman.dev","props":{"city":"Iași"},'
        '"firstname":null,"lastname":null}'
    )
    assert request.params == {
        "list_id": 1,
        "email": "a@newsman.dev",
        "props": {"city": "Iași"},
        "firstname": None,
        "lastname": None,
    }


def test_records_the_headers_under_lower_case_names(runner: Runner) -> None:
    runner.api.reply(1)
    runner.run(lambda newsman: newsman.call("future.newThing"))

    assert sorted(last(runner.api).headers) == [
        "accept",
        "authorization",
        "content-type",
        "user-agent",
    ]
    assert last(runner.api).headers["authorization"] == "Bearer 1-testkey"


def test_works_the_operation_out_from_the_address(kind: str, api: MockApi) -> None:
    runner = Runner(kind, api, endpoint="http://localhost:8377/base/v2")
    api.always(lambda request: HttpResponse(200, {"content-type": "text/csv"}, "a\n"))

    runner.run(lambda newsman: newsman.call_csv("newsletter.all", list_id=1))
    runner.run(lambda newsman: newsman.call_csv("download.reported_spam", list_id=1))

    assert [request.operation for request in api.requests] == [
        "newsletter.all",
        "download.reported_spam",
    ]
    assert api.requests[0].url == "http://localhost:8377/base/v2/newsletter/all.csv?list_id=1"


def test_records_every_attempt_of_a_call_that_is_tried_again(runner: Runner) -> None:
    runner.api.fail().reply([])

    runner.run(lambda newsman: newsman.call("list.all"))

    assert [request.operation for request in runner.api.requests] == ["list.all", "list.all"]
    assert runner.api.last_request is runner.api.requests[-1]


def test_a_recorded_request_cannot_be_changed(runner: Runner) -> None:
    runner.api.reply([])
    runner.run(lambda newsman: newsman.call("list.all"))
    request: Any = last(runner.api)

    with pytest.raises(dataclasses.FrozenInstanceError):
        request.url = "https://example.test/"


def test_records_what_is_sent_straight_to_the_transport() -> None:
    api = MockApi().always(lambda request: None)

    api.send(HttpRequest("post", "https://api.newsman.app/", {"X-Odd": "1"}, b"not json"), 2.5)
    api.send(HttpRequest("POST", "https://api.newsman.app/v2/a/b", {}, b"[1, 2]"), 2.5)

    odd, a_list = api.requests
    assert (odd.method, odd.operation, odd.body, odd.params) == ("POST", ".", "not json", {})
    assert (odd.headers, odd.timeout) == ({"x-odd": "1"}, 2.5)
    # A JSON body that is not an object carries no parameters.
    assert (a_list.operation, a_list.body, a_list.params) == ("a.b", "[1, 2]", {})


# -- the clients ---------------------------------------------------------------------------------


def test_gives_a_blocking_client_and_an_async_one_that_talk_to_it() -> None:
    api = MockApi().reply(["blocking"]).reply(["async"])
    newsman = api.client()
    async_newsman = api.async_client()

    assert type(newsman) is Newsman
    assert type(async_newsman) is AsyncNewsman
    assert newsman.config.token == "1-testkey"
    assert async_newsman.config.token == "1-testkey"
    assert newsman.call("list.all") == ["blocking"]
    assert asyncio.run(async_newsman.call("list.all")) == ["async"]
    # One queue and one record for both.
    assert [request.operation for request in api.requests] == ["list.all", "list.all"]
    assert api.queued == 0


def test_the_clients_do_not_wait_between_two_tries(runner: Runner, monkeypatch: Any) -> None:
    def no_real_wait(seconds: float) -> None:
        raise AssertionError(f"waited {seconds} s for real")

    monkeypatch.setattr("time.sleep", no_real_wait)
    monkeypatch.setattr("anyio.sleep", no_real_wait)
    runner.api.fail().fail().reply(["third"])

    assert runner.run(lambda newsman: newsman.call("list.all")) == ["third"]


def test_the_clients_take_the_settings_of_a_client(kind: str, api: MockApi) -> None:
    runner = Runner(
        kind,
        api,
        token="12345-abc",
        endpoint="http://localhost:8377/v2",
        timeout=5,
        max_retries=0,
        user_agent_suffix="MyShop/2.1",
    )
    api.fail()

    runner.raises(lambda newsman: newsman.call("list.all"))

    assert runner.newsman.config.to_dict()["token"] == "12345-***"
    assert last(api).url == "http://localhost:8377/v2/list/all"
    assert last(api).headers["authorization"] == "Bearer 12345-abc"
    assert last(api).headers["user-agent"].endswith(" MyShop/2.1")
    assert last(api).timeout == 5.0
    assert len(api.requests) == 1


def test_is_a_transport_to_give_to_a_client_of_your_own() -> None:
    api = MockApi().reply(["blocking"]).reply(["async"])

    assert isinstance(api, Transport)
    assert isinstance(api.async_transport, AsyncTransport)
    assert Newsman("12345-abc", transport=api).call("list.all") == ["blocking"]
    async_newsman = AsyncNewsman("12345-abc", transport=api.async_transport)
    assert asyncio.run(async_newsman.call("list.all")) == ["async"]
    assert [request.headers["authorization"] for request in api.requests] == [
        "Bearer 12345-abc",
        "Bearer 12345-abc",
    ]


def test_closing_a_client_leaves_the_mock_usable() -> None:
    api = MockApi().reply(1).reply(2)

    with api.client() as newsman:
        assert newsman.call("list.count", list_id=1) == 1

    assert api.client().call("list.count", list_id=1) == 2
