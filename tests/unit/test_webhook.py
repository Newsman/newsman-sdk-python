"""The events NewsMAN posts to a webhook."""

from __future__ import annotations

import asyncio
import datetime
import io
import json
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import parse_qs, quote

import pytest

from newsman import InvalidArgumentError
from newsman.webhook import (
    LIST_WEBHOOK_EVENTS,
    WEBHOOK_FIELD,
    WebhookEvent,
    WebhookEventType,
    is_webhook_secret_valid,
    parse_webhook_events,
    webhook_events_from_asgi,
    webhook_events_from_body,
    webhook_events_from_form,
    webhook_events_from_wsgi,
)

EVENTS: list[Any] = [
    {"type": "unsub", "data": {"email": " ana@example.org ", "list_id": 1000}},
    {"type": "bounce", "data": {"email": "ion@example.org", "hard_bounce": "1"}},
    {
        "type": "bounce",
        "data": {"email": "soft@example.org", "meta": {"reason": "Soft bounce: mailbox full"}},
    },
    {"type": "bounce", "data": {"email": "hard@example.org", "meta": {"reason": "no such user"}}},
    {"type": "subscribe_confirm", "data": {"email": "new@example.org"}},
    {
        "type": "view",
        "data": {
            "email": "v@example.org",
            "send_id": "d28a6e4a",
            "meta": {"subject": "Hello", "ip": "1.2.3.4"},
        },
    },
    {"no_type": True},
    "junk",
]
BODY = "newsman_events=" + quote(json.dumps(EVENTS), safe="")
FORM = "application/x-www-form-urlencoded"
TOO_LARGE = "The webhook request is larger than the accepted size."

# Payloads as NewsMAN sends them.
LIST_EVENTS: list[Any] = [
    {
        "type": "view",
        "timestamp": 1765195320,
        "data": {
            "newsletter_id": 512345,
            "subject": "Reduceri de iarnă -30%",
            "view_online_url": "https://short.example/aB3xY",
            "subscriber_id": 98765432,
            "email": "ana.popescu@example.com",
            "firstname": "Ana",
            "lastname": "Popescu",
        },
    },
    {
        "type": "click",
        "timestamp": 1765195377,
        "data": {
            "newsletter_id": 512345,
            "subject": "Reduceri de iarnă -30%",
            "view_online_url": "https://short.example/aB3xY",
            "subscriber_id": 98765432,
            "email": "ana.popescu@example.com",
            "firstname": "Ana",
            "lastname": "Popescu",
            "link": "https://shop.example.com/promo?utm_source=newsman",
        },
    },
    {
        "type": "newsletter_status",
        "timestamp": 1765190400,
        "data": {"newsletter_id": 512345, "status": 5},
    },
]


class FormLike:
    """The form of a framework: it has get(), and is not a dict."""

    def __init__(self, fields: dict[str, str]) -> None:
        self._fields = fields

    def get(self, name: str, default: str | None = None) -> str | None:
        return self._fields.get(name, default)


class Input:
    """The ``wsgi.input`` of a request; it notes every read, and gives at most ``step`` bytes."""

    def __init__(self, body: bytes, step: int = 65536) -> None:
        self._stream = io.BytesIO(body)
        self._step = step
        self.reads: list[int] = []

    def read(self, size: int = -1) -> bytes:
        self.reads.append(size)

        return self._stream.read(self._step if size < 0 else min(size, self._step))


def wsgi(body: bytes | str, **more: Any) -> dict[str, Any]:
    """The WSGI environment of a POST with this body."""
    data = body.encode("utf-8") if isinstance(body, str) else body

    return {
        "REQUEST_METHOD": "POST",
        "CONTENT_TYPE": FORM,
        "CONTENT_LENGTH": str(len(data)),
        "wsgi.input": Input(data),
        **more,
    }


class Asgi:
    """An ASGI request: the scope, and a receive() that hands the body over in pieces."""

    def __init__(
        self, chunks: list[bytes], headers: list[tuple[str, str]] | None = None, **scope: Any
    ) -> None:
        given = [("content-type", FORM)] if headers is None else headers
        self.scope: dict[str, Any] = {
            "type": "http",
            "method": "POST",
            "headers": [(name.encode("latin-1"), value.encode("latin-1")) for name, value in given],
            **scope,
        }
        self._messages: list[dict[str, Any]] = [
            {"type": "http.request", "body": chunk, "more_body": index < len(chunks) - 1}
            for index, chunk in enumerate(chunks)
        ]
        #: How many times receive() was called.
        self.received = 0

    async def receive(self) -> dict[str, Any]:
        self.received += 1

        return self._messages.pop(0) if self._messages else {"type": "http.disconnect"}

    def events(self, **options: Any) -> list[WebhookEvent]:
        receive: Callable[[], Awaitable[dict[str, Any]]] = self.receive

        return asyncio.run(webhook_events_from_asgi(self.scope, receive, **options))


def test_events_are_read_from_the_json_text_of_the_field() -> None:
    events = parse_webhook_events(json.dumps(EVENTS))

    assert [event.type for event in events] == [
        "unsub",
        "bounce",
        "bounce",
        "bounce",
        "subscribe_confirm",
        "view",
    ]
    assert events[0].email == "ana@example.org"
    assert events[0].is_unsubscribe is True
    assert events[0].get("list_id") == 1000
    assert events[0].get("nope") is None
    assert [event.should_stop_sending for event in events] == [
        True,
        True,
        False,
        True,
        False,
        False,
    ]
    assert [event.is_hard_bounce for event in events] == [False, True, False, True, False, False]
    assert events[4].is_subscribe is True
    assert events[5].send_id == "d28a6e4a"
    assert events[5].meta("subject") == "Hello"
    assert events[5].meta("nope") is None
    assert events[5].to_dict() == EVENTS[5]
    assert json.loads(json.dumps(events[5].to_dict())) == EVENTS[5]


def test_events_are_read_from_a_decoded_list_and_from_one_event_on_its_own() -> None:
    assert len(parse_webhook_events(EVENTS)) == 6
    assert len(parse_webhook_events(tuple(EVENTS))) == 6
    assert (
        parse_webhook_events({"type": "spam", "data": {"email": "a@example.org"}})[
            0
        ].should_stop_sending
        is True
    )
    assert parse_webhook_events("[]") == []


def test_events_are_read_from_json_text_given_as_bytes() -> None:
    assert len(parse_webhook_events(json.dumps(EVENTS).encode("utf-8"))) == 6


def test_events_keyed_by_something_are_read_as_a_list() -> None:
    events = parse_webhook_events({"0": EVENTS[0], "1": EVENTS[4], "2": "junk"})

    assert [event.type for event in events] == ["unsub", "subscribe_confirm"]


@pytest.mark.parametrize(
    "value",
    ["not json", '"text"', "12", "null", 5, None, 1.5, True, "NaN", "[NaN]", "[Infinity]", b"\xff"],
)
def test_events_refuse_what_is_not_a_list_of_events(value: object) -> None:
    with pytest.raises(InvalidArgumentError) as raised:
        parse_webhook_events(value)

    assert raised.value.message == "The NewsMAN webhook events are not a JSON list."


def test_events_treat_a_hard_bounce_flag_that_says_no_as_a_soft_bounce() -> None:
    assert (
        WebhookEvent(
            "bounce", {"hard_bounce": 0, "meta": {"reason": "no such user"}}
        ).is_hard_bounce
        is False
    )
    assert WebhookEvent("bounce", {"hard_bounce": True}).is_hard_bounce is True
    assert WebhookEvent("bounce", {}).is_hard_bounce is False
    assert WebhookEvent("view", {"hard_bounce": True}).is_hard_bounce is False
    assert WebhookEvent("view").to_dict() == {"type": "view", "data": {}}


@pytest.mark.parametrize(
    ("flag", "hard"),
    [
        (True, True),
        (1, True),
        (1.0, True),
        ("1", True),
        ("true", True),
        (False, False),
        (0, False),
        (2, False),
        ("0", False),
        ("yes", False),
        ("", False),
        (None, False),
        ([1], False),
    ],
)
def test_a_hard_bounce_flag_says_yes_only_as_true_or_one(flag: object, hard: bool) -> None:
    event = WebhookEvent("bounce", {"hard_bounce": flag, "meta": {"reason": "no such user"}})

    assert event.is_hard_bounce is hard


@pytest.mark.parametrize(
    "form",
    [
        pytest.param({"newsman_events": json.dumps(EVENTS)}, id="a dict of form fields"),
        pytest.param({"newsman_events": EVENTS}, id="a dict with the list already decoded"),
        pytest.param(parse_qs(BODY), id="a dict of field => list of texts"),
        pytest.param(FormLike(dict.fromkeys([WEBHOOK_FIELD], json.dumps(EVENTS))), id="a form"),
        pytest.param(BODY, id="the raw body"),
        pytest.param(BODY.encode("utf-8"), id="the raw body as bytes"),
        pytest.param("?" + BODY, id="a query string"),
    ],
)
def test_events_are_read_from(form: object) -> None:
    assert len(webhook_events_from_form(form)) == 6


def test_events_are_none_when_the_request_is_not_a_newsman_call() -> None:
    assert webhook_events_from_form({}) == []
    assert webhook_events_from_form({"newsman_events": ""}) == []
    assert webhook_events_from_form({"newsman_events": []}) == []
    assert webhook_events_from_form({"newsman_events": None}) == []
    assert webhook_events_from_form(FormLike({})) == []
    assert webhook_events_from_form("a=1") == []
    assert webhook_events_from_form("") == []
    assert webhook_events_from_form(None) == []
    assert webhook_events_from_form(42) == []
    with pytest.raises(InvalidArgumentError):
        webhook_events_from_form({"newsman_events": "x"})
    with pytest.raises(InvalidArgumentError):
        webhook_events_from_form({"newsman_events": ["x"]})
    with pytest.raises(InvalidArgumentError):
        webhook_events_from_form("newsman_events=x")


def test_the_first_value_counts_when_the_field_comes_twice() -> None:
    one = quote(json.dumps([EVENTS[0]]), safe="")
    two = quote(json.dumps([EVENTS[1], EVENTS[4]]), safe="")
    body = f"newsman_events={one}&newsman_events={two}"

    assert [event.type for event in webhook_events_from_form(body)] == ["unsub"]
    assert [event.type for event in webhook_events_from_form(parse_qs(body))] == ["unsub"]


def test_the_first_value_counts_even_when_it_is_empty() -> None:
    events = quote(json.dumps([EVENTS[0]]), safe="")

    assert webhook_events_from_form(f"newsman_events=&newsman_events={events}") == []
    assert webhook_events_from_body(f"newsman_events=&newsman_events={events}", FORM) == []


@pytest.mark.parametrize("body", [BODY, BODY.encode("utf-8")], ids=["text", "bytes"])
def test_events_are_read_from_the_body_of_a_form_request(body: bytes | str) -> None:
    assert len(webhook_events_from_body(body, FORM)) == 6
    assert len(webhook_events_from_body(body, "application/x-www-form-urlencoded; x=1")) == 6
    assert len(webhook_events_from_body(body)) == 6
    assert len(webhook_events_from_body(body, None)) == 6


def test_events_are_read_from_a_json_body_too_and_a_body_that_is_too_large_is_refused() -> None:
    assert len(webhook_events_from_body(json.dumps(EVENTS), "application/json")) == 6
    assert (
        len(webhook_events_from_body(json.dumps({"newsman_events": EVENTS}), "Application/JSON"))
        == 6
    )
    assert (
        len(
            webhook_events_from_body(
                json.dumps({"newsman_events": json.dumps(EVENTS)}).encode("utf-8"),
                "application/json; charset=utf-8",
            )
        )
        == 6
    )
    assert webhook_events_from_body("{broken", "application/json") == []
    assert webhook_events_from_body("[NaN]", "application/json") == []
    assert webhook_events_from_body("null", "application/json") == []
    assert webhook_events_from_body('{"newsman_events": null}', "application/json") == []
    assert webhook_events_from_body('{"newsman_events": ""}', "application/json") == []
    assert webhook_events_from_body('{"newsman_events": ["junk"]}', "application/json") == []
    with pytest.raises(InvalidArgumentError):
        webhook_events_from_body("12", "application/json")
    with pytest.raises(InvalidArgumentError) as raised:
        webhook_events_from_body(json.dumps(EVENTS), "application/json", max_bytes=10)
    assert raised.value.message == TOO_LARGE


def test_the_size_of_a_body_is_counted_in_bytes() -> None:
    body = "newsman_events=" + quote("[]", safe="") + "&x=" + "ă" * 10

    assert webhook_events_from_body(body, FORM, max_bytes=len(body.encode("utf-8"))) == []
    assert webhook_events_from_body(body.encode("utf-8"), max_bytes=len(body) + 10) == []
    for given in (body, body.encode("utf-8")):
        with pytest.raises(InvalidArgumentError) as raised:
            webhook_events_from_body(given, FORM, max_bytes=len(body) + 9)
        assert raised.value.message == TOO_LARGE


def test_a_body_that_is_neither_bytes_nor_text_is_refused() -> None:
    with pytest.raises(InvalidArgumentError) as raised:
        webhook_events_from_body({"newsman_events": "[]"}, FORM)  # type: ignore[arg-type]

    assert raised.value.message == "The body of the webhook request must be bytes or text."


def test_events_are_read_from_a_wsgi_request() -> None:
    whole = wsgi(BODY)
    pieces = wsgi(BODY, **{"wsgi.input": Input(BODY.encode("utf-8"), step=40)})
    as_json = wsgi(json.dumps(EVENTS), CONTENT_TYPE="application/json")

    assert len(webhook_events_from_wsgi(whole)) == 6
    assert len(webhook_events_from_wsgi(pieces)) == 6
    assert len(pieces["wsgi.input"].reads) > 2
    assert len(webhook_events_from_wsgi(as_json)) == 6


def test_a_wsgi_request_is_read_up_to_its_declared_size_and_no_further() -> None:
    body = BODY.encode("utf-8")
    stream = Input(body + b"&the=next+request")

    events = webhook_events_from_wsgi(wsgi(BODY, **{"wsgi.input": stream}))

    assert len(events) == 6
    assert sum(stream.reads) == len(body)


def test_a_wsgi_request_that_declares_no_size_is_read_only_when_its_input_has_an_end() -> None:
    body = BODY.encode("utf-8")
    for declared in (None, "", "abc", "-5"):
        stream = Input(body)
        environ = wsgi(BODY, **{"wsgi.input": stream, "CONTENT_LENGTH": declared})
        if declared is None:
            del environ["CONTENT_LENGTH"]

        assert webhook_events_from_wsgi(environ) == []
        assert stream.reads == []

    chunked = wsgi(BODY, **{"wsgi.input": Input(body, step=50), "wsgi.input_terminated": True})
    del chunked["CONTENT_LENGTH"]

    assert len(webhook_events_from_wsgi(chunked)) == 6


def test_a_wsgi_request_without_a_body_or_without_an_input_is_no_newsman_call() -> None:
    assert webhook_events_from_wsgi(wsgi("")) == []
    assert webhook_events_from_wsgi({"REQUEST_METHOD": "GET"}) == []
    assert webhook_events_from_wsgi({"CONTENT_LENGTH": "10", "wsgi.input": None}) == []


def test_a_wsgi_request_shorter_than_it_declares_is_read_as_far_as_it_goes() -> None:
    body = BODY.encode("utf-8")
    environ = wsgi(BODY, CONTENT_LENGTH=len(body) + 500)
    cut = wsgi(BODY[:60], CONTENT_LENGTH=str(len(body)))

    assert len(webhook_events_from_wsgi(environ)) == 6
    with pytest.raises(InvalidArgumentError) as raised:
        webhook_events_from_wsgi(cut)
    assert raised.value.message == "The NewsMAN webhook events are not a JSON list."


def test_a_wsgi_request_that_is_too_large_is_refused() -> None:
    declared = wsgi(b"x" * 2000)
    endless = wsgi(b"x" * 2000, **{"wsgi.input_terminated": True})
    del endless["CONTENT_LENGTH"]

    for environ in (declared, endless):
        with pytest.raises(InvalidArgumentError) as raised:
            webhook_events_from_wsgi(environ, max_bytes=1000)
        assert raised.value.message == TOO_LARGE


def test_a_wsgi_request_that_declares_more_than_the_accepted_size_is_refused_unread() -> None:
    stream = Input(b"newsman_events=%5B%5D")
    environ = wsgi("", **{"wsgi.input": stream, "CONTENT_LENGTH": "6000000"})

    with pytest.raises(InvalidArgumentError) as raised:
        webhook_events_from_wsgi(environ)

    assert raised.value.message == TOO_LARGE
    assert stream.reads == []


def test_a_wsgi_request_that_declares_a_size_within_the_limit_is_read() -> None:
    environ = wsgi("newsman_events=%5B%5D")

    assert environ["CONTENT_LENGTH"] == "21"
    assert webhook_events_from_wsgi(environ) == []


def test_events_are_read_from_an_asgi_request() -> None:
    body = BODY.encode("utf-8")

    assert len(Asgi([body[:40], body[40:]]).events()) == 6
    assert len(Asgi([body]).events()) == 6
    assert len(Asgi([body, b""]).events()) == 6
    assert (
        len(
            Asgi(
                [json.dumps(EVENTS).encode("utf-8")], [("Content-Type", "application/json")]
            ).events()
        )
        == 6
    )


def test_an_asgi_request_that_is_too_large_is_refused() -> None:
    request = Asgi([b"x" * 600, b"x" * 600, b"x" * 800], [])

    with pytest.raises(InvalidArgumentError) as raised:
        request.events(max_bytes=1000)

    assert raised.value.message == TOO_LARGE
    # It stopped at the piece that went over the limit.
    assert request.received == 2


@pytest.mark.parametrize(
    "headers",
    [
        [("content-length", "6000000")],
        [("content-length", "6000000"), ("content-length", "10")],
        [("Content-Length", " 6000000 ")],
    ],
    ids=["once", "the header came twice", "another spelling"],
)
def test_an_asgi_request_that_declares_more_than_the_accepted_size_is_refused_unread(
    headers: list[tuple[str, str]],
) -> None:
    request = Asgi([b"newsman_events=%5B%5D"], headers)

    with pytest.raises(InvalidArgumentError) as raised:
        request.events()

    assert raised.value.message == TOO_LARGE
    assert request.received == 0


def test_an_asgi_request_that_declares_a_size_within_the_limit_is_read() -> None:
    request = Asgi([b"newsman_events=%5B%5D"], [("content-length", "21")])

    assert request.events() == []
    assert request.received == 1


def test_an_asgi_request_that_is_not_a_whole_http_request_is_no_newsman_call() -> None:
    body = BODY.encode("utf-8")
    websocket = Asgi([body], type="websocket")
    gone = Asgi([])
    cut = Asgi([body[:40]])
    cut._messages[0]["more_body"] = True

    assert websocket.events() == []
    assert websocket.received == 0
    assert gone.events() == []
    assert cut.events() == []
    assert Asgi([body], headers=[]).scope["headers"] == []
    assert len(Asgi([body], headers=[]).events()) == 6
    for headers in (None, [(b"x-odd",), "junk", (b"content-length", b"6000000", b"x")]):
        odd = Asgi([body])
        odd.scope["headers"] = headers
        assert len(odd.events()) == 6


def test_the_secret_of_the_url_is_checked() -> None:
    assert is_webhook_secret_valid("s3cret-long", "s3cret-long") is True
    assert is_webhook_secret_valid("s3cret-long", "s3cret-lonG") is False
    assert is_webhook_secret_valid("s3cret-long", "s3cret-long-and-more") is False
    assert is_webhook_secret_valid("s3cret-long", "s3") is False
    assert is_webhook_secret_valid("s3cret-long", None) is False
    assert is_webhook_secret_valid("s3cret-long", ["s3cret-long"]) is False
    assert is_webhook_secret_valid("s3cret-long", b"s3cret-long") is False
    assert is_webhook_secret_valid("", "") is False
    assert is_webhook_secret_valid(None, None) is False  # type: ignore[arg-type]
    assert is_webhook_secret_valid("secret-ă", "secret-ă") is True
    assert is_webhook_secret_valid("secret-ă", "secret-a") is False


def test_a_secret_that_is_not_valid_unicode_is_compared_not_an_error() -> None:
    half = json.loads('"s3cret-\\ud83d"')

    assert is_webhook_secret_valid("s3cret-long", half) is False
    assert is_webhook_secret_valid(half, half) is True


def test_the_event_names_webhook_set_list_webhook_accepts_are_listed() -> None:
    assert list(LIST_WEBHOOK_EVENTS) == [
        "import",
        "subscribe",
        "newsletter_status",
        "unsub",
        "spam",
        "bounce",
        "view",
        "click",
        "whatsapp",
    ]
    assert WebhookEventType.REJECT == "reject"
    assert WebhookEventType.SUBSCRIBE_CONFIRM == "subscribe_confirm"
    assert WEBHOOK_FIELD == "newsman_events"


def test_the_fields_of_a_view_and_of_a_click_are_given_by_name() -> None:
    view, click, _status = parse_webhook_events(json.dumps(LIST_EVENTS))

    assert view.type == "view"
    assert view.timestamp == 1765195320
    assert view.date == datetime.datetime(2025, 12, 8, 12, 2, tzinfo=datetime.timezone.utc)
    assert view.date is not None
    assert view.date.isoformat() == "2025-12-08T12:02:00+00:00"
    assert view.newsletter_id == "512345"
    assert view.subscriber_id == "98765432"
    assert view.subject == "Reduceri de iarnă -30%"
    assert view.view_online_url == "https://short.example/aB3xY"
    assert view.email == "ana.popescu@example.com"
    assert view.firstname == "Ana"
    assert view.lastname == "Popescu"
    assert view.link == ""
    assert view.newsletter_status is None
    assert view.should_stop_sending is False

    assert click.timestamp == 1765195377
    assert click.link == "https://shop.example.com/promo?utm_source=newsman"
    assert click.newsletter_id == "512345"


def test_the_status_of_a_newsletter_status_event_is_given_as_a_number() -> None:
    status = parse_webhook_events(LIST_EVENTS)[2]

    assert status.newsletter_id == "512345"
    assert status.newsletter_status == 5
    assert status.email == ""
    assert status.subscriber_id == ""
    assert WebhookEvent("newsletter_status", {"status": "2"}).newsletter_status == 2
    assert WebhookEvent("newsletter_status", {"status": " 2 "}).newsletter_status == 2
    assert WebhookEvent("newsletter_status", {"status": ""}).newsletter_status is None
    assert WebhookEvent("newsletter_status", {"status": "sent"}).newsletter_status is None
    assert WebhookEvent("newsletter_status", {"status": True}).newsletter_status is None
    assert WebhookEvent("newsletter_status", {"status": None}).newsletter_status is None
    assert WebhookEvent("newsletter_status", {}).newsletter_status is None
    assert WebhookEvent("view", {"status": 5}).newsletter_status is None


def test_an_event_that_carries_none_gives_no_time_and_empty_fields() -> None:
    event = WebhookEvent("subscribe", {"email": "a@example.org"})

    assert event.timestamp is None
    assert event.date is None
    assert event.newsletter_id == ""
    assert event.subject == ""
    assert event.view_online_url == ""
    assert event.firstname == ""
    assert event.lastname == ""
    # A time sent as text is read; one that is not a number is not.
    assert WebhookEvent("view", {}, {"type": "view", "timestamp": "1765195320"}).timestamp == (
        1765195320
    )
    assert WebhookEvent("view", {}, {"type": "view", "timestamp": "soon"}).timestamp is None
    assert WebhookEvent("view", {}, {"type": "view", "timestamp": ""}).timestamp is None
    assert WebhookEvent("view", {}, {"type": "view", "timestamp": "   "}).timestamp is None
    assert WebhookEvent("view", {}, {"type": "view", "timestamp": True}).timestamp is None
    assert WebhookEvent("view", {}, {"type": "view", "timestamp": float("inf")}).timestamp is None
    assert WebhookEvent("view", {}, {"type": "view", "timestamp": "1_000"}).timestamp is None
    assert WebhookEvent("view", {}, {"type": "view", "timestamp": "nan"}).timestamp is None


def test_a_time_with_a_fraction_or_out_of_the_calendar_is_handled() -> None:
    half = WebhookEvent("view", {}, {"type": "view", "timestamp": "1765195320.5"})
    far = WebhookEvent("view", {}, {"type": "view", "timestamp": 10**20})

    assert half.timestamp == 1765195320.5
    assert half.date == datetime.datetime(
        2025, 12, 8, 12, 2, 0, 500000, tzinfo=datetime.timezone.utc
    )
    assert far.timestamp == 10**20
    assert far.date is None


def test_the_subject_of_a_transactional_event_is_taken_from_its_meta_part() -> None:
    events = parse_webhook_events(json.dumps(EVENTS))

    assert events[5].subject == "Hello"
    assert WebhookEvent("view", {"subject": " Own ", "meta": {"subject": "Meta"}}).subject == "Own"
    assert WebhookEvent("view", {"meta": {"subject": 7}}).subject == ""
    assert WebhookEvent("view", {"meta": "subject"}).meta("subject") is None


def test_what_is_not_an_event_is_skipped_and_the_others_are_kept() -> None:
    events = webhook_events_from_form(
        {
            "newsman_events": json.dumps(
                [
                    None,
                    "open",
                    ["open"],
                    {"type": ""},
                    {"type": 5},
                    {"type": "open", "data": ["not", "an", "object"]},
                    {"type": "click", "data": {"send_id": 77, "url": "https://example.org"}},
                    {"type": "bounce", "data": {"send_id": {"nested": True}}},
                ]
            )
        }
    )

    assert [event.type for event in events] == ["open", "click", "bounce"]
    assert events[0].data == {}
    assert events[1].send_id == "77"
    assert events[2].send_id == ""


def test_a_subscribe_event_is_a_subscription_and_an_unsubscribe_is_not() -> None:
    events = webhook_events_from_form(
        {
            "newsman_events": json.dumps(
                [
                    {"type": "subscribe", "data": {"email": "a@example.org"}},
                    {"type": "subscribe_confirm", "data": {"email": "b@example.org"}},
                    {"type": "unsub", "data": {"email": "c@example.org"}},
                ]
            )
        }
    )

    assert [event.is_subscribe for event in events] == [True, True, False]
    assert [event.is_unsubscribe for event in events] == [False, False, True]


def test_a_number_is_given_as_the_text_the_other_sdks_give() -> None:
    event = WebhookEvent(
        "view",
        {
            "send_id": 77.0,
            "newsletter_id": 512345.0,
            "subscriber_id": 1.5,
            "firstname": True,
            "lastname": float("nan"),
            "link": None,
        },
    )

    assert event.send_id == "77"
    assert event.newsletter_id == "512345"
    assert event.subscriber_id == "1.5"
    assert event.firstname == ""
    assert event.lastname == ""
    assert event.link == ""
    assert WebhookEvent("view", {"send_id": True}).send_id == ""
    assert WebhookEvent("view", {"send_id": 1e21}).send_id == "1e+21"
    assert WebhookEvent("view", {"send_id": float("nan")}).send_id == "NaN"
    assert WebhookEvent("view", {"send_id": float("inf")}).send_id == "Infinity"
    assert WebhookEvent("view", {"send_id": float("-inf")}).send_id == "-Infinity"
    assert WebhookEvent("view", {"newsletter_id": float("inf")}).newsletter_id == ""
    assert WebhookEvent("view", {"email": 5}).email == ""


@pytest.mark.parametrize(
    ("text", "number"),
    [
        ("1765195320", 1765195320),
        (" 1765195320\n", 1765195320),
        ("+7", 7),
        ("-7", -7),
        ("007", 7),
        ("1.5", 1.5),
        (".5", 0.5),
        ("5.", 5),
        ("1e3", 1000),
        ("0x10", 16),
        ("0b101", 5),
        ("0o17", 15),
        ("-0x10", None),
        ("1,5", None),
        ("1 5", None),
        ("12px", None),
        ("Infinity", None),
        ("1e999", None),
        ("9" * 5000, None),
        ("٣", None),
    ],
)
def test_a_time_sent_as_text_is_read_as_the_other_sdks_read_it(
    text: str, number: float | None
) -> None:
    assert WebhookEvent("view", {}, {"type": "view", "timestamp": text}).timestamp == number


def test_an_event_cannot_be_changed_and_does_not_follow_what_it_was_made_from() -> None:
    data = {"email": "a@example.org"}
    event = WebhookEvent("unsub", data)
    data["email"] = "b@example.org"

    assert event.email == "a@example.org"
    with pytest.raises(AttributeError):
        event.type = "subscribe"  # type: ignore[misc]
    with pytest.raises(AttributeError):
        del event.data
    with pytest.raises(AttributeError):
        event.more = 1
    assert event.raw == {"type": "unsub", "data": {"email": "a@example.org"}}
    assert event.to_dict() is not event.raw


def test_two_events_with_the_same_content_are_equal_and_an_event_prints_itself() -> None:
    one, other = parse_webhook_events([EVENTS[0]]), parse_webhook_events(json.dumps([EVENTS[0]]))

    assert one == other
    assert one[0] != parse_webhook_events([EVENTS[1]])[0]
    assert one[0] != EVENTS[0]
    assert repr(WebhookEvent("unsub", {"email": "a@example.org"})) == (
        "WebhookEvent(type='unsub', data={'email': 'a@example.org'})"
    )


def test_two_events_of_the_same_type_about_different_people_are_not_equal() -> None:
    first, second = parse_webhook_events(
        [
            {"type": "unsub", "data": {"email": "ana@example.org"}},
            {"type": "unsub", "data": {"email": "ion@example.org"}},
        ]
    )
    same = parse_webhook_events([{"type": "unsub", "data": {"email": "ana@example.org"}}])[0]

    assert first != second
    assert first == same


def test_two_events_made_with_the_same_whole_event_but_other_data_are_not_equal() -> None:
    raw = {"type": "unsub", "data": {"email": "ana@example.org"}}

    assert WebhookEvent("unsub", {"email": "ana@example.org"}, raw) != WebhookEvent(
        "unsub", {"email": "ion@example.org"}, raw
    )
    assert WebhookEvent("unsub", {}, raw) != WebhookEvent("spam", {}, raw)
