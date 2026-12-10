"""The OAuth flow: the URL the customer is sent to, the callback, the exchange, the revoke."""

from __future__ import annotations

import asyncio
import inspect
import json
import pickle
import re
from typing import Any
from urllib.parse import parse_qsl, urlsplit

import pytest

from newsman import (
    AsyncNewsman,
    InvalidArgumentError,
    Newsman,
    NewsmanError,
    OAuthError,
    OAuthErrorCode,
    TransportError,
)
from newsman._version import __version__
from newsman.oauth import (
    DEFAULT_OAUTH_BASE_URL,
    AsyncOAuthClient,
    OAuthClient,
    OAuthClientOptions,
    OAuthToken,
)
from newsman.testing import MockApi
from newsman.transport import AsyncHttpxTransport, HttpRequest, HttpResponse, StdlibTransport

REDIRECT_URI = "https://myapp.example/newsman/callback?shop=1"

TOKEN_ANSWER: dict[str, Any] = {
    "access_token": "abc123def456",
    "user_id": 4711,
    "api_endpoint": "https://ssl.newsman.app/api/v2/",
    "lists": [1000, "1001"],
    "lists_data": {
        "1000": {"list_id": 1000, "name": "Main", "type": "newsletter"},
        "1001": {"name": "SMS", "type": "sms"},
    },
    "username": "ana",
    "firstname": "Ana",
    "lastname": "Pop",
}


class Calls:
    """Stands in for NewsMAN's OAuth server: answers from a queue and notes what was sent."""

    def __init__(self, answers: list[Any]) -> None:
        self.answers = list(answers)
        self.requests: list[HttpRequest] = []
        self.timeouts: list[float] = []

    def send(self, request: HttpRequest, timeout: float) -> HttpResponse:
        self.requests.append(request)
        self.timeouts.append(timeout)
        answer = self.answers.pop(0) if self.answers else (500, "nothing queued")
        if isinstance(answer, Exception):
            raise answer
        status, body = answer

        return HttpResponse(
            status,
            {"content-type": "application/json"},
            body if isinstance(body, str) else json.dumps(body),
        )

    def form(self, index: int = 0) -> dict[str, str]:
        """The form fields of a request, decoded."""
        body = self.requests[index].body
        assert body is not None

        return dict(parse_qsl(body.decode("ascii"), keep_blank_values=True, strict_parsing=True))


class AsyncCalls:
    """The async face of :class:`Calls`."""

    def __init__(self, calls: Calls) -> None:
        self._calls = calls

    async def send(self, request: HttpRequest, timeout: float) -> HttpResponse:
        return self._calls.send(request, timeout)


def oauth(
    kind: str, answers: list[Any] | None = None, **options: Any
) -> tuple[OAuthClient | AsyncOAuthClient, Calls]:
    """An OAuth client of the given kind ("sync" or "async") on a fake server."""
    calls = Calls(answers or [])
    settings: dict[str, Any] = {
        "client_id": "myapp",
        "client_secret": "s3cret",
        "redirect_uri": REDIRECT_URI,
        **options,
    }
    if kind == "async":
        return AsyncOAuthClient(**{"transport": AsyncCalls(calls), **settings}), calls

    return OAuthClient(**{"transport": calls, **settings}), calls


def wait(result: Any) -> Any:
    """The result of a call of either client."""
    if inspect.isawaitable(result):

        async def waited() -> Any:
            return await result

        return asyncio.run(waited())

    return result


def thrown_by(call: Any) -> Any:
    """The error a call raises; fails when it raises none."""
    try:
        wait(call())
    except Exception as error:
        return error

    raise AssertionError("Nothing was raised.")


def test_the_url_the_customer_is_sent_to_is_built(kind: str) -> None:
    client, _ = oauth(kind)

    url = urlsplit(client.authorization_url("st4te", {"hint": "a b'c", "client_id": "evil"}))

    assert f"{url.scheme}://{url.netloc}{url.path}" == "https://newsman.app/admin/oauth/authorize"
    assert dict(parse_qsl(url.query)) == {
        "response_type": "code",
        "client_id": "myapp",
        "scope": "api",
        "redirect_uri": "https://myapp.example/newsman/callback?shop=1",
        "hint": "a b'c",
        "state": "st4te",
    }
    assert [name for name, _ in parse_qsl(url.query)] == [
        "response_type",
        "client_id",
        "scope",
        "redirect_uri",
        "hint",
        "state",
    ]
    assert "redirect_uri=https%3A%2F%2Fmyapp.example%2Fnewsman%2Fcallback%3Fshop%3D1" in url.query
    assert "hint=a%20b%27c" in url.query


def test_the_authorization_url_encodes_everything_but_plain_letters_and_digits(kind: str) -> None:
    client, _ = oauth(kind, redirect_uri="https://myapp.example/cb")

    url = client.authorization_url("a!b*c(d)e~f_g-h.i ă", {"state": "evil", "x y": "1+1"})

    assert url == (
        "https://newsman.app/admin/oauth/authorize?response_type=code&client_id=myapp&scope=api"
        "&redirect_uri=https%3A%2F%2Fmyapp.example%2Fcb"
        "&state=a%21b%2Ac%28d%29e~f_g-h.i%20%C4%83&x%20y=1%2B1"
    )


def test_an_empty_state_is_refused(kind: str) -> None:
    client, _ = oauth(kind)

    for state in ("", None, 5):
        with pytest.raises(InvalidArgumentError) as raised:
            client.authorization_url(state)  # type: ignore[arg-type]
        assert raised.value.message == (
            "The OAuth state is empty. Use OAuthClient.generate_state() and keep the value in "
            "the session."
        )
    with pytest.raises(InvalidArgumentError, match="extra parameters must be a dict"):
        client.authorization_url("st4te", [("a", "b")])  # type: ignore[arg-type]
    with pytest.raises(InvalidArgumentError, match="not valid Unicode text"):
        client.authorization_url("st4te" + chr(0xD800))


def test_a_random_state_of_32_hex_characters_is_made(kind: str) -> None:
    client, _ = oauth(kind)
    a = OAuthClient.generate_state()

    assert re.fullmatch(r"[0-9a-f]{32}", a)
    assert OAuthClient.generate_state() != a
    assert re.fullmatch(r"[0-9a-f]{32}", AsyncOAuthClient.generate_state())
    assert re.fullmatch(r"[0-9a-f]{32}", client.generate_state())
    assert len({OAuthClient.generate_state() for _ in range(50)}) == 50


class QueryLike:
    """The query parameters of a framework: it has get(), and is not a dict."""

    def __init__(self, values: dict[str, Any]) -> None:
        self._values = values

    def get(self, name: str, default: Any = None) -> Any:
        return self._values.get(name, default)


class UrlLike:
    """The URL object of a framework: its query is an attribute."""

    def __init__(self, query: Any) -> None:
        self.query = query


@pytest.mark.parametrize(
    "callback",
    [
        pytest.param(
            "https://myapp.example/newsman/callback?shop=1&code=c0de&state=st4te", id="a full URL"
        ),
        pytest.param(
            urlsplit("https://myapp.example/cb?code=c0de&state=st4te#x"), id="a split URL"
        ),
        pytest.param("code=c0de&state=st4te", id="a query string"),
        pytest.param(b"code=c0de&state=st4te", id="a query string as bytes"),
        pytest.param("code=other&code=c0de&state=no&state=st4te", id="the last of two values"),
        pytest.param(dict(parse_qsl("code=c0de&state=st4te")), id="decoded query parameters"),
        pytest.param({"code": "c0de", "state": "st4te"}, id="a dict"),
        pytest.param(QueryLike({"code": "c0de", "state": "st4te"}), id="an object with get()"),
        pytest.param(UrlLike("code=c0de&state=st4te"), id="a URL object with a query"),
        pytest.param(UrlLike(b"code=c0de&state=st4te"), id="a URL object with a query in bytes"),
        pytest.param(
            UrlLike(QueryLike({"code": "c0de", "state": "st4te"})),
            id="a URL object with decoded query parameters",
        ),
    ],
)
def test_the_code_is_read_from_the_callback_given_as(kind: str, callback: object) -> None:
    client, _ = oauth(kind)

    assert client.code_from_callback(callback, "st4te") == "c0de"


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        pytest.param({"code": "c", "state": "other"}, "st4te", id="a wrong state"),
        pytest.param({"code": "c", "state": "st4te-and-more"}, "st4te", id="a longer state"),
        pytest.param({"code": "c", "state": "st4"}, "st4te", id="a shorter state"),
        pytest.param({"code": "c"}, "st4te", id="no state"),
        pytest.param({"code": "c", "state": ""}, "", id="an empty expected state"),
        pytest.param({"code": "c", "state": "st4te"}, None, id="no expected state"),
        pytest.param({"code": "c", "state": ["st4te"]}, "st4te", id="a state that is not text"),
        pytest.param({"code": "c", "state": chr(0xD800)}, "st4te", id="a state that is no text"),
        pytest.param(
            "code=c&state=st4te&state=", "st4te", id="an empty last state in a query string"
        ),
    ],
)
def test_a_callback_is_refused_with(kind: str, query: Any, expected: Any) -> None:
    client, _ = oauth(kind)

    with pytest.raises(OAuthError) as raised:
        client.code_from_callback(query, expected)

    assert raised.value.error == "state_mismatch"
    assert raised.value.error == OAuthErrorCode.STATE_MISMATCH
    assert raised.value.message == (
        "state_mismatch: the callback does not belong to this authorization request"
    )
    assert isinstance(raised.value, NewsmanError)


def test_a_customer_who_declined_and_a_callback_without_a_code_are_reported(kind: str) -> None:
    client, _ = oauth(kind)

    with pytest.raises(OAuthError) as declined:
        client.code_from_callback(
            {
                "state": "s",
                "error": "access_denied",
                "error_description": "end-user denied authorization",
            },
            "s",
        )
    assert declined.value.is_declined_by_user is True
    assert declined.value.message == "access_denied: end-user denied authorization"

    for query in ({"state": "s"}, {"state": "s", "code": ""}, {"state": "s", "code": ["c0de"]}):
        with pytest.raises(OAuthError) as no_code:
            client.code_from_callback(query, "s")
        assert no_code.value.message == (
            "invalid_request: the callback carries no authorization code"
        )

    with pytest.raises(OAuthError) as long:
        client.code_from_callback(
            {"state": "s", "error": "x" * 500, "error_description": "y" * 500}, "s"
        )
    assert long.value.error == "x" * 100
    assert long.value.error_description == "y" * 300

    with pytest.raises(OAuthError) as short:
        client.code_from_callback({"state": "s", "error": "x" * 500}, "s")
    assert short.value.message == "x" * 100

    with pytest.raises(OAuthError) as odd:
        client.code_from_callback({"state": "s", "error": ["a"], "error_description": 5}, "s")
    assert odd.value.message == "invalid_request"

    # The state is checked first: an error nobody can vouch for is not reported.
    with pytest.raises(OAuthError) as forged:
        client.code_from_callback("error=access_denied&state=evil", "s")
    assert forged.value.error == "state_mismatch"


def test_the_code_is_exchanged_for_a_key(kind: str) -> None:
    client, calls = oauth(kind, [(200, TOKEN_ANSWER)])

    token = wait(client.exchange_code("c0de"))

    request = calls.requests[0]
    assert request.url == "https://newsman.app/admin/oauth/token"
    assert request.method == "POST"
    assert dict(request.headers) == {
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "application/json",
        "User-Agent": f"newsman-sdk-python/{__version__}",
    }
    assert calls.timeouts == [30.0]
    assert calls.form() == {
        "grant_type": "authorization_code",
        "code": "c0de",
        "client_id": "myapp",
        "redirect_uri": "https://myapp.example/newsman/callback?shop=1",
        "client_secret": "s3cret",
    }
    assert isinstance(token, OAuthToken)
    assert token.access_token == "abc123def456"
    assert token.user_id == "4711"
    assert token.api_endpoint == "https://ssl.newsman.app/api/v2/"
    assert token.lists == ("1000", "1001")
    assert token.lists_data == {
        "1000": {"list_id": "1000", "name": "Main", "type": "newsletter"},
        "1001": {"list_id": "1001", "name": "SMS", "type": "sms"},
    }
    assert [token.username, token.firstname, token.lastname] == ["ana", "Ana", "Pop"]
    assert token.raw["access_token"] == "abc123def456"
    assert token.raw == TOKEN_ANSWER


def test_the_form_is_written_as_a_browser_writes_it(kind: str) -> None:
    client, calls = oauth(kind, [(200, TOKEN_ANSWER)], client_secret="a b~*&=ă+/")

    wait(client.exchange_code("c d"))

    assert calls.requests[0].body == (
        b"grant_type=authorization_code&code=c+d&client_id=myapp"
        b"&redirect_uri=https%3A%2F%2Fmyapp.example%2Fnewsman%2Fcallback%3Fshop%3D1"
        b"&client_secret=a+b%7E*%26%3D%C4%83%2B%2F"
    )
    assert calls.form()["client_secret"] == "a b~*&=ă+/"


def test_a_token_gives_the_settings_of_a_client_for_the_customer_account() -> None:
    token = OAuthToken(TOKEN_ANSWER)
    newsman = Newsman(**token.to_options())

    assert newsman.config.token == "4711-abc123def456"
    assert newsman.config.endpoint == "https://ssl.newsman.app/api/v2/"
    assert token.to_options() == {
        "user_id": "4711",
        "api_key": "abc123def456",
        "endpoint": "https://ssl.newsman.app/api/v2/",
    }
    assert OAuthToken({"access_token": "k", "user_id": 1}).to_options() == {
        "user_id": "1",
        "api_key": "k",
    }
    # The settings are typed, so that Newsman(**options) passes a type checker.
    options: OAuthClientOptions = token.to_options()
    assert AsyncNewsman(**options, timeout=10).config.token == "4711-abc123def456"


def test_a_token_gives_a_ready_client(kind: str) -> None:
    token = OAuthToken(TOKEN_ANSWER)
    plain = OAuthToken({"access_token": "k", "user_id": 1})

    newsman = token.async_client() if kind == "async" else token.client()
    default = plain.async_client() if kind == "async" else plain.client()

    assert type(newsman) is (AsyncNewsman if kind == "async" else Newsman)
    assert newsman.config.token == "4711-abc123def456"
    assert newsman.config.endpoint == "https://ssl.newsman.app/api/v2/"
    assert default.config.token == "1-k"
    assert default.config.endpoint == "https://api.newsman.app/v2/"


def test_the_client_of_a_token_takes_more_settings_but_not_another_key(kind: str) -> None:
    token = OAuthToken(TOKEN_ANSWER)
    api = MockApi().reply([{"list_id": "1000"}])
    make = token.async_client if kind == "async" else token.client

    newsman = make(
        timeout=5,
        user_agent_suffix="MyShop/2.1",
        transport=api.async_transport if kind == "async" else api,
    )

    assert newsman.config.timeout == 5
    assert wait(newsman.list.all()) == [{"list_id": "1000"}]
    sent = api.last_request
    assert sent is not None
    assert sent.url == "https://ssl.newsman.app/api/v2/list/all"
    assert sent.headers["authorization"] == "Bearer 4711-abc123def456"
    assert sent.headers["user-agent"].endswith(" MyShop/2.1")
    assert make(endpoint="https://api.newsman.app/v2/").config.endpoint == (
        "https://api.newsman.app/v2/"
    )
    for name in ("token", "user_id", "api_key"):
        with pytest.raises(InvalidArgumentError) as raised:
            make(**{name: "1-other"})
        assert raised.value.message == f"The client of an OAuth token cannot be given: {name}."
    with pytest.raises(InvalidArgumentError):
        (OAuthToken({}).async_client if kind == "async" else OAuthToken({}).client)()


def test_the_key_and_the_secret_are_kept_out_of_logs(kind: str) -> None:
    token = OAuthToken(TOKEN_ANSWER)
    client, _ = oauth(kind)

    printed = repr(token) + str(token) + json.dumps(token.to_dict()) + f"{token}" + f"{token!r}"
    assert "abc123def456" not in printed
    assert "s3cret" not in repr(client) + str(client) + json.dumps(client.to_dict())
    assert token.to_dict() == {
        "access_token": "***",
        "user_id": "4711",
        "api_endpoint": "https://ssl.newsman.app/api/v2/",
        "lists": ["1000", "1001"],
    }
    assert repr(token) == (
        "OAuthToken(access_token='***', user_id='4711', "
        "api_endpoint='https://ssl.newsman.app/api/v2/', lists=['1000', '1001'])"
    )
    assert not hasattr(token, "__dict__")
    assert not hasattr(client, "__dict__")
    for holder in (token, client):
        with pytest.raises(TypeError, match="cannot be pickled"):
            pickle.dumps(holder)


def test_an_oauth_client_that_is_printed_never_shows_the_client_secret(kind: str) -> None:
    client, _ = oauth(kind, client_secret="s3cret-value", redirect_uri="https://myapp.example/cb")
    name = "AsyncOAuthClient" if kind == "async" else "OAuthClient"

    assert "s3cret-value" not in repr(client)
    assert client.to_dict() == {
        "client_id": "myapp",
        "client_secret": "***",
        "redirect_uri": "https://myapp.example/cb",
        "base_url": "https://newsman.app/admin/oauth/",
    }
    assert repr(client) == (
        f"{name}(client_id='myapp', client_secret='***', "
        "redirect_uri='https://myapp.example/cb', base_url='https://newsman.app/admin/oauth/')"
    )


def test_an_oauth_client_that_is_printed_shows_that_a_public_client_has_no_secret(
    kind: str,
) -> None:
    for secret in (None, ""):
        client, _ = oauth(kind, client_secret=secret)

        assert client.to_dict()["client_secret"] is None
        assert "client_secret=None" in repr(client)


def test_no_secret_is_sent_for_a_client_registered_without_one(kind: str) -> None:
    for secret in (None, ""):
        client, calls = oauth(kind, [(200, TOKEN_ANSWER)], client_secret=secret)

        wait(client.exchange_code("c0de"))

        assert "client_secret" not in calls.form()
        assert b"client_secret" not in (calls.requests[0].body or b"")


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        pytest.param(
            (400, {"error": "invalid_grant", "error_description": "code expired"}),
            "invalid_grant: code expired",
            id="a refused code",
        ),
        pytest.param(
            (400, {"error": "invalid_client", "error_description": 5}),
            "invalid_client",
            id="a refusal without a reason",
        ),
        pytest.param(
            (200, {"error": "server_error", "access_token": "k"}),
            "server_error",
            id="an error with HTTP 200",
        ),
        pytest.param(
            (200, {"user_id": 1}),
            "invalid_response: NewsMAN answered HTTP 200 with a body that is not an OAuth answer",
            id="an answer without a key",
        ),
        pytest.param(
            (200, {"access_token": "k"}),
            "invalid_response: NewsMAN answered HTTP 200 with a body that is not an OAuth answer",
            id="an answer without a user id",
        ),
        pytest.param(
            (201, TOKEN_ANSWER),
            "invalid_response: NewsMAN answered HTTP 201 with a body that is not an OAuth answer",
            id="a key with another status than 200",
        ),
        pytest.param(
            (502, "<html>Bad gateway</html>"),
            "invalid_response: NewsMAN answered HTTP 502 with a body that is not an OAuth answer",
            id="an answer that is not JSON",
        ),
        pytest.param(
            (200, '["access_token", "user_id"]'),
            "invalid_response: NewsMAN answered HTTP 200 with a body that is not an OAuth answer",
            id="an answer that is a list",
        ),
        pytest.param(
            (200, '{"access_token": NaN, "user_id": 1}'),
            "invalid_response: NewsMAN answered HTTP 200 with a body that is not an OAuth answer",
            id="an answer that is almost JSON",
        ),
        pytest.param(
            (400, {"error": ""}),
            "invalid_response: NewsMAN answered HTTP 400 with a body that is not an OAuth answer",
            id="an empty error",
        ),
    ],
)
def test_the_exchange_reports(kind: str, answer: tuple[int, Any], message: str) -> None:
    client, calls = oauth(kind, [answer])

    error = thrown_by(lambda: client.exchange_code("c0de"))

    assert isinstance(error, OAuthError)
    assert error.message == message
    assert "s3cret" not in f"{error!r}{error}{error.error_description}"
    assert len(calls.requests) == 1


def test_a_redirect_is_reported_and_never_followed(kind: str) -> None:
    client, calls = oauth(kind, [(302, ""), (200, TOKEN_ANSWER)])

    error = thrown_by(lambda: client.exchange_code("c0de"))

    assert isinstance(error, OAuthError)
    assert error.error == OAuthErrorCode.INVALID_RESPONSE
    assert error.message == (
        "invalid_response: NewsMAN answered HTTP 302 with a body that is not an OAuth answer"
    )
    assert len(calls.requests) == 1


def test_a_key_is_revoked(kind: str) -> None:
    client, calls = oauth(
        kind,
        [
            (200, {}),
            (400, {"error": "invalid_token"}),
            (400, {"error": "unsupported_token_type", "error_description": "mobile key"}),
            (200, "not json"),
            (500, "<html>"),
        ],
    )

    assert wait(client.revoke("abc")) is True
    assert calls.requests[0].url == "https://newsman.app/admin/oauth/revoke"
    assert calls.requests[0].method == "POST"
    assert calls.requests[0].body == b"token=abc"
    assert wait(client.revoke("abc")) is False
    refused = thrown_by(lambda: client.revoke("abc"))
    assert isinstance(refused, OAuthError)
    assert refused.error == "unsupported_token_type"
    assert refused.message == "unsupported_token_type: mobile key"
    assert wait(client.revoke("abc")) is True
    broken = thrown_by(lambda: client.revoke("abc-key"))
    assert broken.message == (
        "invalid_response: NewsMAN answered HTTP 500 with a body that is not an OAuth answer"
    )
    assert "abc-key" not in f"{broken!r}"
    assert len(calls.requests) == 5


def test_a_network_failure_is_reported_as_a_transport_error(kind: str) -> None:
    failure = TransportError(
        "The request to newsman.app failed: connection reset.", code="ConnectionResetError"
    )
    client, calls = oauth(kind, [failure, failure])

    for call in (lambda: client.exchange_code("c0de"), lambda: client.revoke("abc")):
        error = thrown_by(call)

        assert isinstance(error, TransportError)
        assert error is failure
        assert error.message == "The request to newsman.app failed: connection reset."
    # Neither call is tried again: the code may have been used.
    assert len(calls.requests) == 2


def test_the_client_gives_up_after_its_timeout_and_says_how_long_it_waited(kind: str) -> None:
    timeout = TransportError(
        "The request to newsman.app failed: no answer within 3 seconds.",
        code="TIMEOUT",
        timed_out=True,
    )
    client, calls = oauth(kind, [timeout], timeout=3)

    error = thrown_by(lambda: client.exchange_code("abc"))

    assert calls.timeouts == [3.0]
    assert isinstance(error, TransportError)
    assert error.timed_out is True
    assert error.message.endswith("no answer within 3 seconds.")


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"client_id": " "}, "client id is empty"),
        ({"client_id": ""}, "client id is empty"),
        ({"client_id": None}, "client id is empty"),
        ({"client_secret": 5}, "client secret must be text"),
        ({"redirect_uri": "/callback"}, "callback URL must be"),
        ({"redirect_uri": "ftp://x.example/cb"}, "callback URL must be"),
        ({"redirect_uri": "https://"}, "callback URL must be"),
        ({"redirect_uri": "https://x.example:port/cb"}, "callback URL must be"),
        ({"redirect_uri": None}, "callback URL must be"),
        ({"base_url": "http://newsman.app/admin/oauth/"}, "base URL must be"),
        ({"base_url": "https://newsman.app/oauth?x=1"}, "base URL must be"),
        ({"base_url": "https://newsman.app/oauth#x"}, "base URL must be"),
        ({"base_url": "https://newsman.app/oauth/\n"}, "base URL must be"),
        ({"base_url": "https://new sman.app/oauth/"}, "base URL must be"),
        ({"base_url": "https://"}, "base URL must be"),
        ({"base_url": 5}, "base URL must be"),
        ({"timeout": 0}, "timeout"),
        ({"timeout": -1}, "timeout must be greater than zero"),
        ({"timeout": float("nan")}, "timeout must be greater than zero"),
        ({"timeout": float("inf")}, "timeout must be greater than zero"),
        ({"timeout": "30"}, "timeout must be greater than zero"),
        ({"timeout": True}, "timeout must be greater than zero"),
        ({"transport": object()}, "transport must have"),
    ],
)
def test_the_settings_are_refused(kind: str, change: dict[str, Any], message: str) -> None:
    with pytest.raises(InvalidArgumentError, match=message):
        oauth(kind, **change)


def test_the_settings_can_be_read_and_not_changed(kind: str) -> None:
    client, _ = oauth(kind, redirect_uri="http://localhost:8000/cb")

    assert client.client_id == "myapp"
    assert client.redirect_uri == "http://localhost:8000/cb"
    assert client.base_url == DEFAULT_OAUTH_BASE_URL == "https://newsman.app/admin/oauth/"
    for name in ("client_id", "redirect_uri", "base_url", "client_secret"):
        with pytest.raises(AttributeError):
            setattr(client, name, "other")
    assert not hasattr(client, "client_secret")


def test_another_base_url_is_used_with_or_without_the_last_slash(kind: str) -> None:
    for base_url in (
        "https://staging.newsman.app/admin/oauth",
        "https://staging.newsman.app/admin/oauth/",
        "https://staging.newsman.app/admin/oauth//",
    ):
        client, calls = oauth(kind, [(200, TOKEN_ANSWER)], base_url=base_url)
        wait(client.exchange_code("c"))

        assert client.base_url == "https://staging.newsman.app/admin/oauth/"
        assert calls.requests[0].url == "https://staging.newsman.app/admin/oauth/token"
        assert client.authorization_url("s").startswith(
            "https://staging.newsman.app/admin/oauth/authorize?"
        )


def test_the_callback_is_read_from_a_full_address_a_bare_query_string_or_a_dict(kind: str) -> None:
    client, _ = oauth(kind, redirect_uri="https://myapp.example/newsman/callback")

    assert (
        client.code_from_callback(
            "https://myapp.example/newsman/callback?code=abc&state=xyz#top", "xyz"
        )
        == "abc"
    )
    assert client.code_from_callback("/newsman/callback?code=abc&state=xyz", "xyz") == "abc"
    assert client.code_from_callback("code=abc&state=xyz", "xyz") == "abc"
    assert client.code_from_callback("code=a%20b%2Bc+d&state=x%26y", "x&y") == "a b+c d"
    assert client.code_from_callback({"code": "abc", "state": "xyz"}, "xyz") == "abc"


@pytest.mark.parametrize(
    "callback", ["/newsman/callback", "", None, 42, dict, UrlLike(None), UrlLike(5), b"\xff"]
)
def test_what_is_no_callback_at_all_is_refused_as_a_callback_without_state(
    kind: str, callback: object
) -> None:
    client, _ = oauth(kind)

    with pytest.raises(OAuthError) as raised:
        client.code_from_callback(callback, "xyz")

    assert raised.value.error == "state_mismatch"


def test_an_empty_code_or_key_is_refused_before_anything_is_sent(kind: str) -> None:
    client, calls = oauth(kind, [(200, TOKEN_ANSWER)])

    for code in ("", None, 5):
        error = thrown_by(lambda code=code: client.exchange_code(code))
        assert isinstance(error, InvalidArgumentError)
        assert error.message == "The authorization code is empty."
    for key in ("", None, b"abc"):
        error = thrown_by(lambda key=key: client.revoke(key))
        assert isinstance(error, InvalidArgumentError)
        assert error.message == "The key to revoke is empty."
    broken = thrown_by(lambda: client.revoke("key-" + chr(0xD800)))
    assert isinstance(broken, InvalidArgumentError)
    assert broken.message == "A value sent to NewsMAN is not valid Unicode text."
    assert broken.__cause__ is None
    assert broken.__suppress_context__ is True
    assert calls.requests == []


def test_the_clients_make_their_calls_with_the_transports_of_the_sdk() -> None:
    blocking = OAuthClient("myapp", redirect_uri=REDIRECT_URI)
    awaiting = AsyncOAuthClient("myapp", redirect_uri=REDIRECT_URI)

    assert isinstance(blocking._transport, StdlibTransport)
    assert isinstance(awaiting._transport, AsyncHttpxTransport)
    with blocking as entered:
        assert entered is blocking

    async def use() -> None:
        async with awaiting as entered:
            assert entered is awaiting

    asyncio.run(use())


def test_a_transport_that_was_given_is_not_closed_by_the_client() -> None:
    class Closable(Calls):
        closed = 0

        def close(self) -> None:
            self.closed += 1

        async def aclose(self) -> None:
            self.closed += 1

    class AsyncClosable(Closable):
        async def send(self, request: HttpRequest, timeout: float) -> HttpResponse:  # type: ignore[override]
            return Closable.send(self, request, timeout)

    given, given_async = Closable([]), AsyncClosable([])
    with OAuthClient("myapp", redirect_uri=REDIRECT_URI, transport=given):
        pass

    async def use() -> None:
        async with AsyncOAuthClient("myapp", redirect_uri=REDIRECT_URI, transport=given_async):
            pass

    asyncio.run(use())

    assert (given.closed, given_async.closed) == (0, 0)

    own = OAuthClient("myapp", redirect_uri=REDIRECT_URI)
    closed: list[bool] = []
    own._transport.close = lambda: closed.append(True)  # type: ignore[attr-defined]
    own.close()

    assert closed == [True]


def test_the_async_client_closes_the_transport_it_made_itself() -> None:
    class Recorder:
        closed = 0

        async def aclose(self) -> None:
            self.closed += 1

    own = AsyncOAuthClient("myapp", redirect_uri=REDIRECT_URI)
    recorder = Recorder()
    own._transport = recorder  # type: ignore[assignment]
    asyncio.run(own.aclose())

    assert recorder.closed == 1


def test_a_token_reads_what_newsman_sent_whatever_its_shape() -> None:
    token = OAuthToken(
        {
            "access_token": 12345,
            "user_id": 4711.0,
            "api_endpoint": 5,
            "lists": [1000, "1001", None, "", True, 1002.0, {"a": 1}],
            "lists_data": [
                {"list_id": 1000, "name": "Main", "type": "newsletter"},
                {"name": 7},
                "junk",
            ],
            "username": None,
            "firstname": ["Ana"],
            "lastname": True,
        }
    )
    empty = OAuthToken({"access_token": None, "user_id": None, "lists": "1000", "lists_data": 5})

    assert token.access_token == "12345"
    assert token.user_id == "4711"
    assert token.api_endpoint == ""
    assert token.lists == ("1000", "1001", "1002")
    assert token.lists_data == {
        "1000": {"list_id": "1000", "name": "Main", "type": "newsletter"},
        "1": {"list_id": "1", "name": "7", "type": ""},
    }
    assert [token.username, token.firstname, token.lastname] == ["", "", ""]
    assert (empty.access_token, empty.user_id, empty.lists, empty.lists_data) == ("", "", (), {})
    with pytest.raises(InvalidArgumentError, match="token answer must be a dict"):
        OAuthToken(None)  # type: ignore[arg-type]


def test_a_token_cannot_be_changed_and_does_not_follow_what_it_was_made_from() -> None:
    answer = json.loads(json.dumps(TOKEN_ANSWER))
    token = OAuthToken(answer)
    answer["access_token"] = "other"
    token.raw["access_token"] = "other"
    token.lists_data["1000"]["name"] = "Other"

    assert token.access_token == "abc123def456"
    assert token.raw["access_token"] == "abc123def456"
    assert token.lists_data["1000"]["name"] == "Main"
    for name in ("access_token", "user_id", "api_endpoint", "lists", "_user_id", "more"):
        with pytest.raises(AttributeError):
            setattr(token, name, "other")
    with pytest.raises(AttributeError):
        del token._user_id
