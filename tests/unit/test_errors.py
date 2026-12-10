"""The errors a call raises: which class for which answer, and what is refused before sending."""

from __future__ import annotations

import pickle
from decimal import Decimal
from typing import Any

import pytest

import newsman
from newsman import (
    AccessDeniedError,
    ApiError,
    ApiErrorCode,
    AuthenticationError,
    Config,
    ImportInterruptedError,
    InvalidArgumentError,
    InvalidResponseError,
    MissingParameterError,
    NewsmanError,
    OAuthError,
    OAuthErrorCode,
    RateLimitError,
    ServerError,
    TransportError,
    UnknownOperationError,
)
from newsman._core import build_request
from newsman.errors import api_error_from_envelope
from newsman.testing import MockApi

from .helpers import Runner

ENVELOPES = [
    (15, "Api usage limit exceeded. Max 1000 calls / 60 seconds allowed.", "RateLimitError"),
    (21, "Invalid Authorization header", "AuthenticationError"),
    (403, "Invalid API Key", "AuthenticationError"),
    (403, "API method list.all not allowed for this key", "AccessDeniedError"),
    (403, "No headers provided in csv data", "ApiError"),
    (404, "Unknown namespace", "UnknownOperationError"),
    (404, "Unknown method", "UnknownOperationError"),
    (404, "No email header provided in csv data", "ApiError"),
    (407, "Missing required param list_id", "MissingParameterError"),
    (500, "Internal ERROR", "ServerError"),
    (501, "No such user found", "AuthenticationError"),
    (501, "Subject key present in props but value is empty", "ApiError"),
    (122, "Invalid IP received acme", "ApiError"),
]


@pytest.mark.parametrize(("code", "message", "name"), ENVELOPES)
def test_turns_the_envelope_into_the_error_class(
    code: int, message: str, name: str, kind: str, api: MockApi
) -> None:
    runner = Runner(kind, api, max_retries=0)
    api.reply_error(code, message)

    error = runner.raises(lambda newsman: newsman.call("list.count", list_id=1))

    assert type(error).__name__ == name
    assert type(error) is getattr(newsman, name)
    assert isinstance(error, ApiError)
    assert isinstance(error, NewsmanError)
    assert isinstance(error, Exception)
    assert error.code == code
    assert error.message == message
    assert str(error) == message
    assert error.operation == "list.count"
    assert error.status == 400


def test_names_the_missing_parameter(runner: Runner) -> None:
    runner.api.reply_error(407, "Missing required param list_id")

    error = runner.raises(lambda newsman: newsman.call("list.count"))

    assert isinstance(error, MissingParameterError)
    assert error.parameter == "list_id"


def test_names_no_parameter_when_the_message_does_not() -> None:
    assert MissingParameterError("Something is missing", 407, "list.count").parameter is None
    assert MissingParameterError("missing required param  email ", 407, "a.b").parameter == "email"


def test_reads_a_code_that_comes_as_text(runner: Runner) -> None:
    runner.api.reply_raw(400, '{"err":true,"message":"Invalid API Key","code":"403"}')

    error = runner.raises(lambda newsman: newsman.call("list.all"))

    assert isinstance(error, AuthenticationError)
    assert error.code == 403


@pytest.mark.parametrize(
    ("code", "read"),
    [
        ('" 407"', 407),
        ('"15 calls"', 15),
        ("15.7", 15),
        ("15.0", 15),
        ('"-3"', -3),
        ('"abc"', 0),
        ('""', 0),
        ("true", 0),
        # A number too large for Python to hold as anything but infinity.
        ("1e400", 0),
    ],
)
def test_reads_the_whole_number_a_code_starts_with_or_zero(
    code: str, read: int, kind: str, api: MockApi
) -> None:
    api.reply_raw(400, f'{{"err":true,"message":"Refused","code":{code}}}')

    error = Runner(kind, api, max_retries=0).raises(lambda newsman: newsman.call("list.all"))

    assert isinstance(error, ApiError)
    assert error.code == read
    assert error.message == "Refused"


@pytest.mark.parametrize(
    ("message", "read"),
    [("12", "12"), ("1.0", "1"), ("2.5", "2.5"), ("true", "true"), ("false", "false")],
)
def test_reads_a_message_that_is_not_text_as_text(message: str, read: str, runner: Runner) -> None:
    runner.api.reply_raw(400, f'{{"err":true,"message":{message},"code":9}}')

    error = runner.raises(lambda newsman: newsman.call("subscriber.saveSubscribe"))

    assert isinstance(error, ApiError)
    assert error.message == read


def test_keeps_the_http_status_of_an_envelope_that_did_not_come_with_400(runner: Runner) -> None:
    runner.api.reply_error(403, "Invalid API Key", status=200)

    error = runner.raises(lambda newsman: newsman.call("list.all"))

    assert isinstance(error, AuthenticationError)
    assert error.status == 200


def test_treats_a_plain_not_found_page_as_an_invalid_response(kind: str, api: MockApi) -> None:
    api.reply_raw(404, "<html>Not Found</html>", {"content-type": "text/html"})

    error = Runner(kind, api, max_retries=0).raises(lambda newsman: newsman.call("list.all"))

    assert isinstance(error, InvalidResponseError)
    assert error.status == 404
    assert error.operation == "list.all"
    assert error.body_excerpt == "<html>Not Found</html>"
    assert str(error) == "NewsMAN answered list.all with HTTP 404 and a body that is not JSON."


def test_treats_a_json_answer_with_a_status_other_than_200_as_an_invalid_response(
    kind: str, api: MockApi
) -> None:
    api.reply_raw(502, '{"ok":true}')

    error = Runner(kind, api, max_retries=0).raises(lambda newsman: newsman.call("list.all"))

    assert isinstance(error, InvalidResponseError)
    assert "HTTP 502 and no error envelope" in str(error)
    assert error.body_excerpt == '{"ok":true}'


def test_keeps_only_the_first_500_characters_of_an_unexpected_body(kind: str, api: MockApi) -> None:
    api.reply_raw(200, "x" * 2000)

    error = Runner(kind, api, max_retries=0).raises(lambda newsman: newsman.call("list.all"))

    assert isinstance(error, InvalidResponseError)
    assert len(error.body_excerpt) == 500


@pytest.mark.parametrize(
    "body",
    [
        "",
        "NaN",
        "Infinity",
        "[1, -Infinity]",
        '{"err":true,"message":"Refused","code":NaN}',
        "{'list_id': 1}",
        "[" * 100_000,
    ],
)
def test_treats_a_body_that_is_not_json_as_an_invalid_response(
    body: str, kind: str, api: MockApi
) -> None:
    # Python's own JSON reader takes NaN and Infinity, which are not JSON.
    api.reply_raw(200, body)

    error = Runner(kind, api, max_retries=0).raises(lambda newsman: newsman.call("list.all"))

    assert isinstance(error, InvalidResponseError)
    assert str(error) == "NewsMAN answered list.all with HTTP 200 and a body that is not JSON."


def test_turns_a_network_failure_into_a_transport_error(kind: str, api: MockApi) -> None:
    api.fail(
        "The request to api.newsman.app failed: Connection reset by peer (ConnectionResetError)."
    )

    error = Runner(kind, api, max_retries=0).raises(lambda newsman: newsman.call("list.all"))

    assert isinstance(error, TransportError)
    assert isinstance(error, NewsmanError)
    assert error.code == "ConnectionResetError"
    assert error.connection_failed is False
    assert error.timed_out is False
    assert str(error) == (
        "The request to api.newsman.app failed: Connection reset by peer (ConnectionResetError)."
    )


def test_knows_when_the_connection_could_not_be_made(kind: str, api: MockApi) -> None:
    api.fail(connection_failed=True, code="ConnectionRefusedError")

    error = Runner(kind, api, max_retries=0).raises(lambda newsman: newsman.call("list.all"))

    assert isinstance(error, TransportError)
    assert error.connection_failed is True
    assert error.code == "ConnectionRefusedError"


@pytest.mark.parametrize(
    "operation",
    [
        "list",
        "list.",
        ".all",
        "List.all",
        "list.all.more",
        "list/all",
        "list.al l",
        "",
        "list.all\n",
        " list.all",
        "list.all?x=1",
        "../list.all",
        "liste.touté",
        None,
        5,
        b"list.all",
    ],
)
def test_refuses_the_operation_name_and_sends_nothing(operation: Any, runner: Runner) -> None:
    error = runner.raises(lambda newsman: newsman.call(operation))

    assert isinstance(error, InvalidArgumentError)
    assert str(error) == (
        'The operation must be "namespace.method", for example "subscriber.saveSubscribe".'
    )
    assert runner.api.requests == []


@pytest.mark.parametrize("params", [[1000], [("list_id", 1000)], "list_id=1000", 1000, {1000}])
def test_refuses_parameters_that_are_not_a_dict_and_sends_nothing(
    params: Any, runner: Runner
) -> None:
    for call in (
        lambda newsman: newsman.call("list.count", params),
        lambda newsman: newsman.call_csv("newsletter.all", params),
    ):
        error = runner.raises(call)

        assert isinstance(error, InvalidArgumentError)
        assert "must be a dict of parameter name => value" in str(error)
    with pytest.raises(InvalidArgumentError, match="must be a dict of parameter name => value"):
        runner.newsman.paginate("subscriber.search", params)
    assert runner.api.requests == []


def test_names_the_operation_when_a_request_is_built_from_what_is_not_a_dict() -> None:
    params: Any = [1000]

    with pytest.raises(InvalidArgumentError) as refused:
        build_request(Config("1-testkey"), "list.count", params)

    assert str(refused.value) == (
        "The parameters of list.count must be a dict of parameter name => value."
    )


def test_takes_none_in_place_of_the_parameters_as_no_parameters(runner: Runner) -> None:
    runner.api.reply([])

    assert runner.run(lambda newsman: newsman.call("list.all", None)) == []
    assert runner.api.requests[0].url == "https://api.newsman.app/v2/list/all"


@pytest.mark.parametrize("params", [{1: "a"}, {"": 1}, {None: 1}, {("list_id",): 1}])
def test_refuses_a_parameter_name_that_is_not_text_and_sends_nothing(
    params: Any, runner: Runner
) -> None:
    error = runner.raises(lambda newsman: newsman.call("list.count", params))

    assert isinstance(error, InvalidArgumentError)
    assert str(error) == ("The parameters of list.count must be a dict of parameter name => value.")
    assert runner.api.requests == []


def test_refuses_text_that_is_not_valid_unicode_and_sends_nothing(runner: Runner) -> None:
    in_a_query = runner.raises(lambda newsman: newsman.call("list.count", list_id="\ud800"))
    in_a_name = runner.raises(lambda newsman: newsman.call("list.count", {"\ud800": 1}))
    in_a_body = runner.raises(
        lambda newsman: newsman.call("subscriber.saveSubscribe", firstname="\ud800")
    )

    assert isinstance(in_a_query, InvalidArgumentError)
    assert str(in_a_query) == (
        "The parameter list_id cannot be sent: it is not valid Unicode text."
    )
    assert isinstance(in_a_query.__cause__, UnicodeEncodeError)
    assert isinstance(in_a_name, InvalidArgumentError)
    assert isinstance(in_a_body, InvalidArgumentError)
    assert str(in_a_body) == "The parameters cannot be sent: a value is not valid Unicode text."
    assert runner.api.requests == []


def _refused(runner: Runner, operation: str, params: dict[str, Any]) -> BaseException:
    return runner.raises(lambda newsman: newsman.call(operation, params))


def test_refuses_a_value_that_has_no_json_form(runner: Runner) -> None:
    loop: dict[str, Any] = {}
    loop["self"] = loop

    for value in (
        loop,
        object(),
        {1, 2},
        frozenset({1}),
        float("nan"),
        float("inf"),
        Decimal("NaN"),
        b"bytes",
        {"deep": [{"inside": 1j}]},
    ):
        in_a_body = _refused(runner, "subscriber.saveSubscribe", {"props": value})
        in_a_query = _refused(runner, "list.count", {"list_id": value})

        assert isinstance(in_a_body, InvalidArgumentError)
        assert "The parameters cannot be encoded as JSON" in str(in_a_body)
        assert isinstance(in_a_query, InvalidArgumentError)
    assert runner.api.requests == []


def test_says_what_to_pass_in_place_of_a_set(runner: Runner) -> None:
    error = runner.raises(lambda newsman: newsman.call("subscriber.addTag", tags={"vip"}))

    assert str(error) == (
        "The parameters cannot be encoded as JSON: a set has no JSON form; pass a list."
    )


def test_every_error_is_a_newsman_error_caught_with_one_except() -> None:
    cause = ValueError("a bad row")
    errors: list[NewsmanError] = [
        ApiError("m", 1, "a.b"),
        RateLimitError("m", 15, "a.b"),
        AuthenticationError("m", 21, "a.b"),
        AccessDeniedError("m", 403, "a.b"),
        MissingParameterError("m", 407, "a.b"),
        UnknownOperationError("m", 404, "a.b"),
        ServerError("m", 500, "a.b"),
        TransportError("m"),
        InvalidResponseError("m", "a.b", 502, "body"),
        InvalidArgumentError("m"),
        ImportInterruptedError(["i1"], 3, cause),
        OAuthError("access_denied"),
    ]

    for error in errors:
        assert isinstance(error, NewsmanError)
        assert isinstance(error, Exception)
        assert str(error) == error.message
    # Told apart with isinstance: an API error is not one of the others.
    assert [type(error).__name__ for error in errors if isinstance(error, ApiError)] == [
        "ApiError",
        "RateLimitError",
        "AuthenticationError",
        "AccessDeniedError",
        "MissingParameterError",
        "UnknownOperationError",
        "ServerError",
    ]


def test_bad_input_is_also_a_value_error_and_the_other_errors_are_not() -> None:
    assert isinstance(InvalidArgumentError("m"), ValueError)
    assert not isinstance(ApiError("m", 1, "a.b"), ValueError)
    assert not isinstance(TransportError("m"), (ValueError, OSError))
    assert not isinstance(InvalidResponseError("m", "a.b", 502, ""), ValueError)


def test_tells_the_kinds_of_rate_limit_apart() -> None:
    account = RateLimitError("Api usage limit exceeded. Max 1000 calls", 15, "list.all")
    method = RateLimitError("For method segment.all max 20 calls", 15, "segment.all")
    local = RateLimitError("Client-side rate limit", 15, "list.all", 0)

    assert (account.is_method_limit, account.is_client_side) == (False, False)
    assert method.is_method_limit is True
    assert local.is_client_side is True


def test_exports_every_error_class() -> None:
    for error_class in (
        AccessDeniedError,
        AuthenticationError,
        MissingParameterError,
        RateLimitError,
        ServerError,
        UnknownOperationError,
    ):
        error = error_class("m", 1, "a.b")

        assert isinstance(error, ApiError)
        assert (error.message, error.code, error.operation, error.status) == ("m", 1, "a.b", 400)
        assert getattr(newsman, error_class.__name__) is error_class
    for name in (
        "ApiError",
        "ApiErrorCode",
        "ImportInterruptedError",
        "InvalidArgumentError",
        "InvalidResponseError",
        "NewsmanError",
        "OAuthError",
        "OAuthErrorCode",
        "TransportError",
    ):
        assert name in newsman.__all__


def test_the_codes_that_mean_the_same_on_every_operation() -> None:
    assert (
        ApiErrorCode.RATE_LIMIT,
        ApiErrorCode.INVALID_AUTHORIZATION_HEADER,
        ApiErrorCode.FORBIDDEN,
        ApiErrorCode.NOT_FOUND,
        ApiErrorCode.MISSING_PARAM,
        ApiErrorCode.INTERNAL_ERROR,
        ApiErrorCode.NO_SUCH_USER,
    ) == (15, 21, 403, 404, 407, 500, 501)


def test_builds_the_error_of_an_envelope_by_code_and_message() -> None:
    error = api_error_from_envelope("invalid api key", 403, "list.all", 401)

    # The messages are matched whatever their case, from their start.
    assert type(error) is AuthenticationError
    assert (error.code, error.operation, error.status) == (403, "list.all", 401)
    assert type(api_error_from_envelope("The API Key: Invalid API Key", 403, "a.b")) is ApiError
    assert type(api_error_from_envelope("Unknown methodology", 404, "a.b")) is ApiError
    assert type(api_error_from_envelope("Internal ERROR", 0, "a.b")) is ApiError


def test_shows_the_code_and_the_operation_when_an_api_error_is_printed() -> None:
    error = RateLimitError("Too many", 15, "list.all")

    assert repr(error) == "RateLimitError('Too many', code=15, operation='list.all', status=400)"
    assert str(error) == "Too many"


def test_a_transport_error_says_nothing_was_sent_only_when_it_is_told_so() -> None:
    error = TransportError("The connection broke.")

    assert (error.code, error.connection_failed, error.timed_out) == ("", False, False)
    assert TransportError("x", connection_failed=True).connection_failed is True
    assert TransportError("x", timed_out=True, code="TIMEOUT").timed_out is True
    with pytest.raises(TypeError):
        TransportError("x", "ECONNRESET")  # type: ignore[call-arg]


def test_an_interrupted_import_says_what_went_through_and_why_it_stopped() -> None:
    cause = InvalidArgumentError("Row 7 has no email.")
    error = ImportInterruptedError(["i1", "i2"], 2000, cause)

    assert error.import_ids == ("i1", "i2")
    assert error.subscribers_sent == 2000
    assert error.__cause__ is cause
    assert str(error) == (
        "The import stopped after 2000 subscriber(s) were sent in 2 import(s): Row 7 has no email."
    )


def test_an_oauth_error_knows_when_the_customer_declined() -> None:
    declined = OAuthError(OAuthErrorCode.ACCESS_DENIED, "end-user denied authorization")
    other = OAuthError(OAuthErrorCode.ACCESS_DENIED, "not approved yet")
    bare = OAuthError(OAuthErrorCode.INVALID_GRANT)

    assert declined.is_declined_by_user is True
    assert str(declined) == "access_denied: end-user denied authorization"
    assert other.is_declined_by_user is False
    assert (bare.error, bare.error_description, str(bare)) == ("invalid_grant", "", "invalid_grant")


def test_a_transport_error_survives_pickling() -> None:
    error = TransportError("x", code="TIMEOUT", connection_failed=True, timed_out=True)

    copy: TransportError = pickle.loads(pickle.dumps(error))

    assert (copy.message, copy.code, copy.connection_failed, copy.timed_out) == (
        "x",
        "TIMEOUT",
        True,
        True,
    )


def test_an_api_error_survives_pickling() -> None:
    error = api_error_from_envelope("Invalid API Key", 403, "list.all")

    copy: ApiError = pickle.loads(pickle.dumps(error))

    assert type(copy) is AuthenticationError
    assert (copy.message, copy.code, copy.operation, copy.status) == (
        "Invalid API Key",
        403,
        "list.all",
        400,
    )


def test_the_other_errors_survive_pickling_too() -> None:
    unreadable = InvalidResponseError("Not JSON", "list.all", 502, "<html>")
    cut = ImportInterruptedError(["imp-1"], 50, ValueError("row 51"))

    unreadable_copy: InvalidResponseError = pickle.loads(pickle.dumps(unreadable))
    cut_copy: ImportInterruptedError = pickle.loads(pickle.dumps(cut))

    assert (unreadable_copy.operation, unreadable_copy.status, unreadable_copy.body_excerpt) == (
        "list.all",
        502,
        "<html>",
    )
    assert (cut_copy.import_ids, cut_copy.subscribers_sent) == (("imp-1",), 50)
    assert isinstance(cut_copy.__cause__, ValueError)
    assert str(cut_copy) == str(cut)
