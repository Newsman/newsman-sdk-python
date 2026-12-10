"""What a call sends, what it gives back, and how a client is made, copied and closed."""

from __future__ import annotations

import asyncio
import datetime
import re
from decimal import Decimal
from types import MappingProxyType
from typing import Any

import pytest

from newsman import NOT_GIVEN, AsyncNewsman, InvalidArgumentError, Newsman
from newsman.testing import MockApi
from newsman.transport import AsyncHttpxTransport, HttpRequest, HttpResponse, StdlibTransport

from .helpers import TOKEN, Runner, last

# -- what a call sends ---------------------------------------------------------------------------


def test_returns_the_decoded_result(runner: Runner) -> None:
    runner.api.reply([{"list_id": "1"}])

    assert runner.run(lambda newsman: newsman.call("list.all")) == [{"list_id": "1"}]


def test_sends_a_get_operation_with_get_without_body_or_content_type(runner: Runner) -> None:
    runner.api.reply([])
    runner.run(lambda newsman: newsman.call("list.all"))

    request = last(runner.api)
    assert request.method == "GET"
    assert request.url == "https://api.newsman.app/v2/list/all"
    assert request.body is None
    assert "content-type" not in request.headers
    assert request.headers["accept"] == "application/json"


def test_sends_an_unknown_operation_with_post_and_an_empty_json_object(runner: Runner) -> None:
    runner.api.reply(True)
    runner.run(lambda newsman: newsman.call("future.newThing"))

    request = last(runner.api)
    assert request.method == "POST"
    assert request.url == "https://api.newsman.app/v2/future/newThing"
    assert request.body == "{}"
    assert request.headers["content-type"] == "application/json"


def test_puts_the_parameters_of_a_get_operation_in_the_query_string(runner: Runner) -> None:
    runner.api.reply(5)
    runner.run(lambda newsman: newsman.call("list.count", list_id=1000))

    assert last(runner.api).url == "https://api.newsman.app/v2/list/count?list_id=1000"


def test_takes_the_parameters_as_one_dict(runner: Runner) -> None:
    runner.api.reply(5)
    runner.run(lambda newsman: newsman.call("list.count", {"list_id": 1000}))

    assert last(runner.api).url == "https://api.newsman.app/v2/list/count?list_id=1000"


def test_takes_a_dict_and_names_together_and_the_name_wins(runner: Runner) -> None:
    runner.api.reply(5)
    given = {"list_id": 1000, "a": 1}
    runner.run(lambda newsman: newsman.call("list.count", given, a=2, b=3))

    assert last(runner.api).url == "https://api.newsman.app/v2/list/count?list_id=1000&a=2&b=3"
    # The dict of the caller is left as it was.
    assert given == {"list_id": 1000, "a": 1}


def test_takes_any_mapping_as_the_parameters(runner: Runner) -> None:
    runner.api.reply(5)
    runner.run(lambda newsman: newsman.call("list.count", MappingProxyType({"list_id": 7})))

    assert last(runner.api).params == {"list_id": "7"}


def test_encodes_a_structured_value_in_a_get_query_as_json(runner: Runner) -> None:
    runner.api.reply([])
    runner.run(
        lambda newsman: newsman.call("subscriber.getByEmail", list_id=1, email=["a@b.ro", "c@d.ro"])
    )

    assert "email=%5B%22a%40b.ro%22%2C%22c%40d.ro%22%5D" in last(runner.api).url
    assert last(runner.api).params["email"] == '["a@b.ro","c@d.ro"]'


def test_encodes_scalars_in_a_get_query_as_text(runner: Runner) -> None:
    runner.api.reply([])
    scalars = {"list_id": 12, "a": None, "b": True, "c": False, "d": 1.5}
    runner.run(lambda newsman: newsman.call("list.count", scalars, e="it's (a) *!"))

    assert last(runner.api).url == (
        "https://api.newsman.app/v2/list/count"
        "?list_id=12&a=null&b=true&c=false&d=1.5&e=it%27s%20%28a%29%20%2A%21"
    )


def test_sends_text_that_is_not_ascii_as_utf8(runner: Runner) -> None:
    runner.api.reply([]).reply(1)
    runner.run(lambda newsman: newsman.call("list.count", list_id=1, name="Ștefan ăîâț €"))
    query = last(runner.api)
    runner.run(
        lambda newsman: newsman.call("subscriber.saveSubscribe", list_id=1, firstname="Ștefan €")
    )

    assert "name=%C8%98tefan%20%C4%83%C3%AE%C3%A2%C8%9B%20%E2%82%AC" in query.url
    assert query.params["name"] == "Ștefan ăîâț €"
    # Not escaped as \u....: the same bytes the other NewsMAN SDKs send.
    assert '"firstname":"Ștefan €"' in (last(runner.api).body or "")


def test_falls_back_to_post_for_a_get_that_would_be_too_long(runner: Runner) -> None:
    runner.api.reply([])
    keywords = "k" * 5000
    runner.run(
        lambda newsman: newsman.call(
            "subscriber.search", list_id=1, keywords=keywords, status="subscribed"
        )
    )

    request = last(runner.api)
    assert request.method == "POST"
    assert request.url == "https://api.newsman.app/v2/subscriber/search"
    assert request.params == {
        "list_id": 1,
        "keywords": keywords,
        "status": "subscribed",
        "since": None,
        "start": None,
        "limit": None,
    }


def test_keeps_get_for_a_query_string_of_exactly_the_longest_length(runner: Runner) -> None:
    runner.api.reply(1).reply(1)
    # "list_id=" is 8 characters: 4088 more make 4096.
    runner.run(lambda newsman: newsman.call("list.count", list_id="9" * 4088))
    fits = last(runner.api)
    runner.run(lambda newsman: newsman.call("list.count", list_id="9" * 4089))

    assert fits.method == "GET"
    assert len(fits.url.partition("?")[2]) == 4096
    assert last(runner.api).method == "POST"


def test_carries_the_token_in_the_authorization_header(runner: Runner) -> None:
    runner.api.reply([])
    runner.run(lambda newsman: newsman.call("list.all"))

    assert last(runner.api).headers["authorization"] == f"Bearer {TOKEN}"


def test_sends_the_user_agent_with_the_suffix(kind: str, api: MockApi) -> None:
    runner = Runner(kind, api, user_agent_suffix="MyShop/2.1")
    api.reply([])
    runner.run(lambda newsman: newsman.call("list.all"))

    assert re.fullmatch(
        r"newsman-sdk-python/\S+ python/\d+\.\d+ MyShop/2\.1", last(api).headers["user-agent"]
    )


def test_returns_a_number_a_text_and_a_json_null_as_they_are(runner: Runner) -> None:
    runner.api.reply(42).reply("abc").reply(None)

    assert runner.run(lambda newsman: newsman.call("list.count", list_id=1)) == 42
    assert runner.run(lambda newsman: newsman.call("list.count", list_id=1)) == "abc"
    assert runner.run(lambda newsman: newsman.call("list.count", list_id=1)) is None


def test_sends_none_as_null_in_a_post_body_and_leaves_not_given_out(runner: Runner) -> None:
    runner.api.reply(1)
    runner.run(
        lambda newsman: newsman.call(
            "subscriber.saveSubscribe",
            list_id=1,
            email="a@newsman.dev",
            firstname=None,
            lastname=NOT_GIVEN,
            ip="0.0.0.0",
            extra=NOT_GIVEN,
        )
    )

    assert last(runner.api).body == (
        '{"list_id":1,"email":"a@newsman.dev","firstname":null,"ip":"0.0.0.0",'
        '"lastname":null,"props":null}'
    )


def test_sends_none_as_null_in_a_query_string_and_leaves_not_given_out(runner: Runner) -> None:
    runner.api.reply(1)
    runner.run(lambda newsman: newsman.call("list.count", list_id=1, a=None, b=NOT_GIVEN))

    assert last(runner.api).url == "https://api.newsman.app/v2/list/count?list_id=1&a=null"


def test_writes_dates_decimals_tuples_and_mappings_the_way_json_has_them(runner: Runner) -> None:
    runner.api.reply(1)
    runner.run(
        lambda newsman: newsman.call(
            "future.newThing",
            at=datetime.datetime(2026, 12, 8, 9, 5, 7),
            day=datetime.date(2026, 12, 8),
            whole=Decimal("12"),
            price=Decimal("12.50"),
            pair=("a", 1),
            props=MappingProxyType({"k": "v"}),
        )
    )

    assert last(runner.api).body == (
        '{"at":"2026-12-08 09:05:07","day":"2026-12-08","whole":12,"price":12.5,'
        '"pair":["a",1],"props":{"k":"v"}}'
    )


def test_a_date_parameter_of_a_method_takes_a_date_and_sends_it_as_text(runner: Runner) -> None:
    runner.api.reply([])
    runner.run(
        lambda newsman: newsman.subscriber.search(
            list_id=1, keywords="", status="subscribed", since=datetime.date(2026, 12, 8)
        )
    )

    assert "&since=2026-12-08&" in last(runner.api).url


def test_a_date_and_time_in_the_query_string_is_text_without_quotes(runner: Runner) -> None:
    runner.api.reply([])
    runner.run(
        lambda newsman: newsman.subscriber.search(
            list_id=1,
            keywords="",
            status="subscribed",
            since=datetime.datetime(2026, 12, 8, 9, 5, 7),
        )
    )

    assert "&since=2026-12-08%2009%3A05%3A07&" in last(runner.api).url


def test_uses_the_endpoint_of_the_configuration(kind: str, api: MockApi) -> None:
    runner = Runner(kind, api, endpoint="http://localhost:8377/v2")
    api.reply([])
    runner.run(lambda newsman: newsman.call("list.all"))

    assert last(api).url == "http://localhost:8377/v2/list/all"


def test_hands_the_timeout_of_the_configuration_to_the_transport(kind: str, api: MockApi) -> None:
    api.reply([]).reply([])
    Runner(kind, api).run(lambda newsman: newsman.call("list.all"))
    default = last(api).timeout
    Runner(kind, api, timeout=2.5).run(lambda newsman: newsman.call("list.all"))

    assert default == 30.0
    assert last(api).timeout == 2.5


# -- the generated namespaces --------------------------------------------------------------------


def test_calls_list_all(runner: Runner) -> None:
    runner.api.reply([{"list_id": "1"}])

    assert runner.run(lambda newsman: newsman.list.all()) == [{"list_id": "1"}]
    assert last(runner.api).url == "https://api.newsman.app/v2/list/all"


def test_gives_the_same_namespace_object_every_time(runner: Runner) -> None:
    newsman = runner.newsman

    assert newsman.subscriber is newsman.subscriber
    # "import" is a word of Python: the namespace is import_.
    assert callable(newsman.import_.jsonl)


def test_sends_the_nulls_newsman_requires_when_save_subscribe_leaves_them_out(
    runner: Runner,
) -> None:
    runner.api.reply(65002)

    saved = runner.run(
        lambda newsman: newsman.subscriber.save_subscribe(
            list_id=1, email="a@newsman.dev", ip="0.0.0.0"
        )
    )

    assert saved == 65002
    assert last(runner.api).params == {
        "list_id": 1,
        "email": "a@newsman.dev",
        "ip": "0.0.0.0",
        "firstname": None,
        "lastname": None,
        "props": None,
    }


def test_sends_optional_parameters_in_the_query_string(runner: Runner) -> None:
    runner.api.reply([])
    runner.run(lambda newsman: newsman.newsletter.all(list_id=1, status=5))

    assert last(runner.api).url == "https://api.newsman.app/v2/newsletter/all?list_id=1&status=5"


def test_keeps_an_underscore_of_the_method_name_in_the_url(runner: Runner) -> None:
    runner.api.reply({})
    runner.run(lambda newsman: newsman.download.reported_spam(list_id=1))

    assert last(runner.api).url.split("?")[0] == "https://api.newsman.app/v2/download/reported_spam"


# -- a client with other settings for some calls -------------------------------------------------


def test_with_options_gives_a_client_of_the_same_kind_with_the_settings_changed(
    runner: Runner,
) -> None:
    newsman = runner.newsman
    twin: Any = newsman.with_options(
        timeout=120, max_retries=0, retry_delay=3, wait_on_rate_limit=True, text_protection=False
    )

    assert type(twin) is type(newsman)
    assert twin is not newsman
    assert (twin.config.timeout, twin.config.max_retries, twin.config.retry_delay) == (120.0, 0, 3)
    assert (twin.config.wait_on_rate_limit, twin.config.text_protection) == (True, False)
    assert twin.config.token == newsman.config.token
    assert twin.config.endpoint == newsman.config.endpoint
    # The client it was made from keeps its settings.
    assert (newsman.config.timeout, newsman.config.max_retries) == (30.0, 2)
    assert (newsman.config.wait_on_rate_limit, newsman.config.text_protection) == (False, True)


def test_with_options_applies_to_the_calls_made_through_the_copy_only(runner: Runner) -> None:
    runner.api.reply({"status": "running"}).reply(5).reply([])

    runner.run(lambda newsman: newsman.with_options(timeout=120).import_.status(import_id="i1"))
    through_namespace = last(runner.api).timeout
    runner.run(lambda newsman: newsman.with_options(timeout=60).call("list.count", list_id=1))
    through_call = last(runner.api).timeout
    runner.run(lambda newsman: newsman.list.all())

    assert (through_namespace, through_call) == (120.0, 60.0)
    assert last(runner.api).timeout == 30.0
    assert len(runner.api.requests) == 3


def test_with_options_can_switch_the_retries_off_for_one_call(runner: Runner) -> None:
    runner.api.fail().reply(["second"])

    error = runner.raises(lambda newsman: newsman.with_options(max_retries=0).list.all())

    assert type(error).__name__ == "TransportError"
    assert len(runner.api.requests) == 1


def test_with_options_checks_the_values_like_the_constructor(runner: Runner) -> None:
    with pytest.raises(InvalidArgumentError, match="greater than zero"):
        runner.newsman.with_options(timeout=0)
    with pytest.raises(InvalidArgumentError, match="whole number"):
        runner.newsman.with_options(max_retries=-1)


def test_with_options_refuses_a_setting_that_belongs_to_the_client(runner: Runner) -> None:
    for name in ("endpoint", "token", "rate_limiter", "transport", "logger", "user_agent_suffix"):
        with pytest.raises(InvalidArgumentError, match=f"cannot change: {name}") as refused:
            runner.newsman.with_options(**{name: "x"})
        assert "It takes: timeout, max_retries, retry_delay" in str(refused.value)


# -- making a client -----------------------------------------------------------------------------


class _SyncTransport:
    def __init__(self) -> None:
        self.closed = 0

    def send(self, request: HttpRequest, timeout: float) -> HttpResponse:
        return HttpResponse(200, {"content-type": "application/json"}, '["sync"]')

    def close(self) -> None:
        self.closed += 1


class _AsyncTransport:
    def __init__(self) -> None:
        self.closed = 0

    async def send(self, request: HttpRequest, timeout: float) -> HttpResponse:
        return HttpResponse(200, {"content-type": "application/json"}, '["async"]')

    async def aclose(self) -> None:
        self.closed += 1


def test_the_blocking_client_uses_the_transport_of_the_standard_library_by_default() -> None:
    newsman = Newsman(TOKEN)

    assert isinstance(newsman._transport, StdlibTransport)


def test_the_async_client_uses_httpx_by_default() -> None:
    newsman = AsyncNewsman(TOKEN)

    assert isinstance(newsman._transport, AsyncHttpxTransport)


def test_calls_through_any_object_with_a_send_method() -> None:
    assert Newsman(TOKEN, transport=_SyncTransport()).call("list.all") == ["sync"]


def test_refuses_a_transport_without_a_send_method() -> None:
    odd: Any = object()

    with pytest.raises(InvalidArgumentError, match=r"must have a send\(request, timeout\) method"):
        Newsman(TOKEN, transport=odd)
    with pytest.raises(InvalidArgumentError, match="must have an async send"):
        AsyncNewsman(TOKEN, transport=odd)


def test_refuses_a_rate_limiter_without_the_method_the_client_calls() -> None:
    class OnlyBlocking:
        def acquire(self, operation: str) -> None:
            return None

    odd: Any = object()
    only_blocking: Any = OnlyBlocking()

    with pytest.raises(InvalidArgumentError, match=r"must have an acquire\(operation\) method"):
        Newsman(TOKEN, rate_limiter=odd)
    with pytest.raises(InvalidArgumentError, match="acquire_async"):
        AsyncNewsman(TOKEN, rate_limiter=only_blocking)
    assert Newsman(TOKEN, rate_limiter=only_blocking).config.rate_limiter is only_blocking


def test_shows_the_user_id_and_the_endpoint_when_printed_never_the_key() -> None:
    for client in (Newsman, AsyncNewsman):
        newsman = client("12345-secretkey")

        assert repr(newsman) == (
            f"{client.__name__}(user_id='12345', endpoint='https://api.newsman.app/v2/')"
        )
        assert "secretkey" not in str(newsman)
        assert "secretkey" not in repr(vars(newsman))


# -- closing a client ----------------------------------------------------------------------------


def test_close_closes_the_transport_the_client_made_itself() -> None:
    newsman = Newsman(TOKEN)
    own = _SyncTransport()
    newsman._transport = own

    newsman.close()

    assert own.closed == 1
    # It can still be used after.
    assert newsman.call("list.all") == ["sync"]


def test_close_leaves_a_transport_it_was_given_open() -> None:
    given = _SyncTransport()
    newsman = Newsman(TOKEN, transport=given)

    newsman.close()

    assert given.closed == 0


def test_the_blocking_client_closes_at_the_end_of_a_with_block() -> None:
    own = _SyncTransport()
    with Newsman(TOKEN) as newsman:
        newsman._transport = own
        assert newsman.call("list.all") == ["sync"]
        assert own.closed == 0

    assert own.closed == 1


def test_close_does_nothing_for_a_transport_that_has_no_close() -> None:
    newsman = Newsman(TOKEN)
    without: Any = object()
    newsman._transport = without

    newsman.close()


def test_closing_the_async_client_does_nothing_for_a_transport_that_has_no_aclose() -> None:
    async def body() -> None:
        newsman = AsyncNewsman(TOKEN)
        unused: Any = newsman._transport
        without: Any = object()
        newsman._transport = without
        await newsman.aclose()
        await unused.aclose()

    asyncio.run(body())


def test_a_copy_made_by_with_options_does_not_close_the_shared_transport() -> None:
    newsman = Newsman(TOKEN)
    own = _SyncTransport()
    newsman._transport = own

    with newsman.with_options(timeout=5) as twin:
        assert twin._transport is own
        assert twin.call("list.all") == ["sync"]

    assert own.closed == 0
    newsman.close()
    assert own.closed == 1


def test_the_async_client_closes_at_the_end_of_an_async_with_block() -> None:
    own = _AsyncTransport()
    given = _AsyncTransport()

    async def body() -> list[Any]:
        async with AsyncNewsman(TOKEN, transport=given) as other:
            answers = [await other.call("list.all")]
        async with AsyncNewsman(TOKEN) as newsman:
            unused: Any = newsman._transport
            newsman._transport = own
            answers.append(await newsman.with_options(timeout=5).call("list.all"))
            await newsman.with_options(timeout=5).aclose()
            assert own.closed == 0
        await unused.aclose()

        return answers

    assert asyncio.run(body()) == [["async"], ["async"]]
    assert (own.closed, given.closed) == (1, 0)


def test_the_blocking_client_refuses_an_async_transport_with_a_clear_message() -> None:
    api = MockApi()

    with pytest.raises(InvalidArgumentError, match="use it with AsyncNewsman"):
        Newsman("1-testkey", transport=api.async_transport)  # type: ignore[arg-type]
