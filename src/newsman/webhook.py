"""Reads the events NewsMAN posts to a webhook.

NewsMAN sends a form POST with one field, "newsman_events", holding a JSON array of events.

    # Django (request.POST), Flask (request.form), Starlette (await request.form()):
    for event in webhook_events_from_form(request.POST):
        if event.should_stop_sending:
            ...  # mark event.email as unsubscribed in the shop

    # A plain WSGI application:
    events = webhook_events_from_wsgi(environ)

    # A plain ASGI application:
    events = await webhook_events_from_asgi(scope, receive)

    # The body and its Content-Type, wherever they come from:
    events = webhook_events_from_body(body, content_type)

NewsMAN does not sign these calls. Give the webhook a URL that carries a long random secret and
check it with :func:`is_webhook_secret_valid` before trusting the events.
"""

from __future__ import annotations

import datetime
import json
import math
from collections.abc import Awaitable, Callable, Mapping
from typing import Any, Final
from urllib.parse import parse_qsl

from . import _js
from ._util import constant_time_equal
from .errors import InvalidArgumentError

__all__ = [
    "LIST_WEBHOOK_EVENTS",
    "WEBHOOK_FIELD",
    "WebhookEvent",
    "WebhookEventType",
    "is_webhook_secret_valid",
    "parse_webhook_events",
    "webhook_events_from_asgi",
    "webhook_events_from_body",
    "webhook_events_from_form",
    "webhook_events_from_wsgi",
]

#: The name of the form field that holds the events.
WEBHOOK_FIELD: Final = "newsman_events"

#: The largest request body the helpers read, in bytes, unless another limit is given: 5 MB.
DEFAULT_MAX_BYTES: Final = 5_000_000

_TOO_LARGE: Final = "The webhook request is larger than the accepted size."
_NOT_A_LIST: Final = "The NewsMAN webhook events are not a JSON list."
_READ_SIZE: Final = 65536


class WebhookEventType:
    """The types of the events.

    if event.type == WebhookEventType.CLICK:
        ...  # event.link was clicked
    """

    SUBSCRIBE: Final = "subscribe"
    SUBSCRIBE_CONFIRM: Final = "subscribe_confirm"
    UNSUBSCRIBE: Final = "unsub"
    IMPORT: Final = "import"
    BOUNCE: Final = "bounce"
    SPAM: Final = "spam"
    VIEW: Final = "view"
    CLICK: Final = "click"
    NEWSLETTER_STATUS: Final = "newsletter_status"
    WHATSAPP: Final = "whatsapp"
    #: Seen on transactional mail: the message was refused before it was sent.
    REJECT: Final = "reject"


#: The event names webhook.setListWebhook accepts.
LIST_WEBHOOK_EVENTS: Final[tuple[str, ...]] = (
    WebhookEventType.IMPORT,
    WebhookEventType.SUBSCRIBE,
    WebhookEventType.NEWSLETTER_STATUS,
    WebhookEventType.UNSUBSCRIBE,
    WebhookEventType.SPAM,
    WebhookEventType.BOUNCE,
    WebhookEventType.VIEW,
    WebhookEventType.CLICK,
    WebhookEventType.WHATSAPP,
)


class WebhookEvent:
    """One event NewsMAN sent to a webhook: its type, the time it happened and its data.

        event = WebhookEvent("unsub", {"email": "ana@example.org"})
        event.is_unsubscribe        # True
        event.email                 # "ana@example.org"

    The payloads are not part of the published API reference. The fields with a property here
    are the ones NewsMAN's own plugins and other integrations read, and the ones of the view,
    click and newsletter_status events as NewsMAN describes them; ``data``
    and ``get()`` reach the rest. An event cannot be changed after it was made.

    :param type: The type of the event, for example "unsub" (see :class:`WebhookEventType`)
    :param data: The "data" part of the event. Default: empty.
    :param raw: The whole event as it was received. Default: the type and the data.
    """

    __slots__ = ("_data", "_raw", "_type")

    _type: str
    _data: dict[str, Any]
    _raw: dict[str, Any]

    def __init__(
        self,
        type: str,
        data: Mapping[str, Any] | None = None,
        raw: Mapping[str, Any] | None = None,
    ) -> None:
        set_ = object.__setattr__
        set_(self, "_type", type)
        set_(self, "_data", {} if data is None else dict(data))
        set_(self, "_raw", {"type": type, "data": self._data} if raw is None else dict(raw))

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("A webhook event cannot be changed.")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("A webhook event cannot be changed.")

    @property
    def type(self) -> str:
        """The type of the event, for example "unsub"."""
        return self._type

    @property
    def data(self) -> dict[str, Any]:
        """The "data" part of the event."""
        return self._data

    @property
    def raw(self) -> dict[str, Any]:
        """The whole event as it was received."""
        return self._raw

    @property
    def is_subscribe(self) -> bool:
        """True for both kinds of subscription event: a direct subscribe and a confirmed opt-in."""
        return self._type in (WebhookEventType.SUBSCRIBE, WebhookEventType.SUBSCRIBE_CONFIRM)

    @property
    def is_unsubscribe(self) -> bool:
        """True for an unsubscribe."""
        return self._type == WebhookEventType.UNSUBSCRIBE

    @property
    def should_stop_sending(self) -> bool:
        """True when the address should not be written to again.

        That is an unsubscribe, a spam complaint or a hard bounce.
        """
        return (
            self._type in (WebhookEventType.UNSUBSCRIBE, WebhookEventType.SPAM)
            or self.is_hard_bounce
        )

    @property
    def email(self) -> str:
        """The email address the event is about; empty when the event carries none."""
        email = self._data.get("email")

        return _js.trim(email) if isinstance(email, str) else ""

    @property
    def is_hard_bounce(self) -> bool:
        """For a bounce: True when it is a hard one.

        NewsMAN marks it as a hard bounce, or gives a reason that is not "soft".
        """
        if self._type != WebhookEventType.BOUNCE:
            return False
        if "hard_bounce" in self._data:
            flag = self._data["hard_bounce"]

            return (
                flag is True or (_js.is_number(flag) and flag == 1) or flag == "1" or flag == "true"
            )
        reason = self.meta("reason")

        return isinstance(reason, str) and reason != "" and "soft" not in reason.lower()

    @property
    def send_id(self) -> str:
        """On transactional mail: the id of the send, the ``send_id`` the send answered with."""
        send_id = self._data.get("send_id")
        if isinstance(send_id, str):
            return send_id

        return _js.number_text(send_id) if _js.is_number(send_id) else ""

    @property
    def timestamp(self) -> int | float | None:
        """When it happened, in seconds since 1970 (the "timestamp" beside "type").

        None when the event carries none.
        """
        return _number(self._raw.get("timestamp"))

    @property
    def date(self) -> datetime.datetime | None:
        """When it happened, as a ``datetime`` in UTC.

        None when the event carries no timestamp, or one that is not a date.
        """
        seconds = self.timestamp
        if seconds is None:
            return None
        try:
            return datetime.datetime.fromtimestamp(seconds, tz=datetime.timezone.utc)
        except (OverflowError, ValueError, OSError):
            return None

    @property
    def newsletter_id(self) -> str:
        """On view, click and newsletter_status: the id of the newsletter.

        Empty when the event carries none.
        """
        return self._text("newsletter_id")

    @property
    def subscriber_id(self) -> str:
        """On view and click: the id of the subscriber; empty when the event carries none."""
        return self._text("subscriber_id")

    @property
    def subject(self) -> str:
        """The subject of the newsletter (view, click) or of the transactional message.

        Empty when the event carries none.
        """
        subject = self._text("subject")
        if subject != "":
            return subject
        from_meta = self.meta("subject")

        return from_meta if isinstance(from_meta, str) else ""

    @property
    def link(self) -> str:
        """On click: the link that was clicked; empty on the other events."""
        return self._text("link")

    @property
    def view_online_url(self) -> str:
        """On view and click: the address of the newsletter's "view online" page.

        Empty when the event carries none.
        """
        return self._text("view_online_url")

    @property
    def firstname(self) -> str:
        """The first name of the subscriber, where the event carries it (view, click)."""
        return self._text("firstname")

    @property
    def lastname(self) -> str:
        """The last name of the subscriber, where the event carries it (view, click)."""
        return self._text("lastname")

    @property
    def newsletter_status(self) -> int | float | None:
        """On newsletter_status: the new status of the newsletter.

        A number as newsletter.all gives it (5 is sent); None on the other events.
        """
        if self._type != WebhookEventType.NEWSLETTER_STATUS:
            return None

        return _number(self._data.get("status"))

    def meta(self, name: str) -> Any:
        """One value of the "meta" part of the data (for example "subject", "reason", "ip").

            event.meta("reason")        # "no such user"

        :param name: The name of the value
        :returns: The value, or None when it is not there
        """
        meta = self._data.get("meta")

        return meta.get(name) if isinstance(meta, Mapping) else None

    def get(self, name: str) -> Any:
        """One value of the data.

            event.get("list_id")        # 1000

        :param name: The name of the value
        :returns: The value, or None when it is not there
        """
        return self._data.get(name)

    def to_dict(self) -> dict[str, Any]:
        """The whole event as it was received, as a new dict (to store it, or to print it)."""
        return dict(self._raw)

    def _text(self, name: str) -> str:
        """A text or number of the data, as text; empty when it is not there."""
        value = self._data.get(name)
        if isinstance(value, str):
            return _js.trim(value)
        if _js.is_number(value) and math.isfinite(value):
            return _js.number_text(value)

        return ""

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, WebhookEvent):
            return NotImplemented

        return self._type == other._type and self._data == other._data and self._raw == other._raw

    __hash__ = None  # type: ignore[assignment]

    def __repr__(self) -> str:
        return f"WebhookEvent(type={self._type!r}, data={self._data!r})"


def parse_webhook_events(events: object) -> list[WebhookEvent]:
    """Reads the value of the "newsman_events" field.

        events = parse_webhook_events('[{"type": "unsub", "data": {"email": "ana@example.org"}}]')

    :param events: The value of the field: JSON text (``str`` or ``bytes``), or the decoded list
    :returns: The events; the items that are not events (no type) are left out
    :raises InvalidArgumentError: When the value does not hold a list of events
    """
    found: object = events
    if isinstance(found, (bytes, bytearray)):
        found = bytes(found).decode("utf-8", "replace")
    if isinstance(found, str):
        found = _decode_json(found)

    items: list[Any]
    if isinstance(found, (list, tuple)):
        items = list(found)
    elif isinstance(found, Mapping):
        # One event sent on its own, not wrapped in a list.
        items = [found] if "type" in found else list(found.values())
    else:
        raise InvalidArgumentError(_NOT_A_LIST)

    parsed: list[WebhookEvent] = []
    for item in items:
        if not isinstance(item, Mapping):
            continue
        kind = item.get("type")
        if not isinstance(kind, str) or kind == "":
            continue
        data = item.get("data")
        parsed.append(WebhookEvent(kind, data if isinstance(data, Mapping) else {}, item))

    return parsed


def webhook_events_from_form(form: object) -> list[WebhookEvent]:
    """Reads the events from the form fields of the request.

        events = webhook_events_from_form(request.POST)                 # Django
        events = webhook_events_from_form(request.form)                 # Flask
        events = webhook_events_from_form(await request.form())         # Starlette, FastAPI

    :param form: The form fields: any mapping of field name => text, or => list of texts (what
        ``urllib.parse.parse_qs`` gives). The raw body text ("newsman_events=...") is read too.
    :returns: Empty when the request is not a NewsMAN webhook call
    :raises InvalidArgumentError: When the field is there but does not hold a list of events
    """
    value: object = None
    if isinstance(form, (bytes, bytearray)):
        form = bytes(form).decode("utf-8", "replace")
    if isinstance(form, str):
        value = _field_of_body(form)
    elif isinstance(form, Mapping):
        value = form.get(WEBHOOK_FIELD)
    else:
        getter = getattr(form, "get", None)
        if callable(getter):
            value = getter(WEBHOOK_FIELD)

    # The values of one field as a list of texts: the first one, as a form reader gives it.
    if isinstance(value, (list, tuple)) and all(isinstance(item, str) for item in value):
        value = value[0] if value else None

    return _events_of_field(value)


def webhook_events_from_body(
    body: bytes | str, content_type: str | None = "", *, max_bytes: int = DEFAULT_MAX_BYTES
) -> list[WebhookEvent]:
    """Reads the events from the body of the request.

        events = webhook_events_from_body(request.body, request.headers.get("Content-Type"))

    NewsMAN sends a form ("application/x-www-form-urlencoded"). A JSON body is read too, for
    who forwards the events that way: the list itself, or ``{"newsman_events": [...]}``.

    :param body: The body of the request, as bytes or as text
    :param content_type: The Content-Type header of the request. Anything but
        "application/json" is read as a form.
    :param max_bytes: The largest body read, in bytes. Default 5 MB.
    :returns: Empty when the request is not a NewsMAN webhook call
    :raises InvalidArgumentError: When the body is larger than ``max_bytes``, or the field does
        not hold a list of events
    """
    if isinstance(body, (bytes, bytearray)):
        if len(body) > max_bytes:
            raise InvalidArgumentError(_TOO_LARGE)
        text = bytes(body).decode("utf-8", "replace")
    elif isinstance(body, str):
        if len(body) > max_bytes or len(body.encode("utf-8", "replace")) > max_bytes:
            raise InvalidArgumentError(_TOO_LARGE)
        text = body
    else:
        raise InvalidArgumentError("The body of the webhook request must be bytes or text.")

    if isinstance(content_type, str) and "application/json" in content_type.lower():
        # Not what NewsMAN sends, but harmless to accept: the list itself, or {newsman_events}.
        try:
            decoded = json.loads(text, parse_constant=_refuse_constant)
        except (ValueError, RecursionError):
            return []
        if isinstance(decoded, dict) and WEBHOOK_FIELD in decoded:
            return _events_of_field(decoded[WEBHOOK_FIELD])

        return [] if decoded is None else parse_webhook_events(decoded)

    return webhook_events_from_form(text)


def webhook_events_from_wsgi(
    environ: Mapping[str, Any], *, max_bytes: int = DEFAULT_MAX_BYTES
) -> list[WebhookEvent]:
    """Reads the events of a NewsMAN webhook call from a WSGI request. The body is consumed.

        def application(environ, start_response):
            query = urllib.parse.parse_qs(environ.get("QUERY_STRING", ""))
            if not is_webhook_secret_valid(SECRET, (query.get("secret") or [""])[0]):
                start_response("403 Forbidden", [])
                return [b""]
            for event in webhook_events_from_wsgi(environ):
                ...
            start_response("200 OK", [])
            return [b""]

    The body is read up to its declared size (``CONTENT_LENGTH``). A request that declares no
    size is read only when the server says the input has an end (``wsgi.input_terminated``):
    on other servers such a read never returns.

    :param environ: The WSGI environment of the request
    :param max_bytes: The largest body read, in bytes. Default 5 MB.
    :returns: Empty when the request is not a NewsMAN webhook call
    :raises InvalidArgumentError: When the body is larger than ``max_bytes``, or does not hold a
        list of events
    """
    declared = _declared_size(environ.get("CONTENT_LENGTH"))
    if declared is not None and declared > max_bytes:
        raise InvalidArgumentError(_TOO_LARGE)

    chunks: list[bytes] = []
    size = 0
    stream: Any = environ.get("wsgi.input")
    if callable(getattr(stream, "read", None)):
        read: Callable[[int], bytes] = stream.read
        if declared is not None:
            while size < declared:
                chunk = read(min(declared - size, _READ_SIZE))
                if not chunk:
                    break
                chunks.append(chunk)
                size += len(chunk)
        elif environ.get("wsgi.input_terminated"):
            while True:
                chunk = read(_READ_SIZE)
                if not chunk:
                    break
                size += len(chunk)
                if size > max_bytes:
                    raise InvalidArgumentError(_TOO_LARGE)
                chunks.append(chunk)

    content_type = environ.get("CONTENT_TYPE")

    return webhook_events_from_body(
        b"".join(chunks), content_type if isinstance(content_type, str) else "", max_bytes=max_bytes
    )


async def webhook_events_from_asgi(
    scope: Mapping[str, Any],
    receive: Callable[[], Awaitable[Mapping[str, Any]]],
    *,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> list[WebhookEvent]:
    """Reads the events of a NewsMAN webhook call from an ASGI request. The body is consumed.

        async def application(scope, receive, send):
            query = urllib.parse.parse_qs(scope["query_string"].decode("latin-1"))
            if not is_webhook_secret_valid(SECRET, (query.get("secret") or [""])[0]):
                ...  # answer 403
            for event in await webhook_events_from_asgi(scope, receive):
                ...

    :param scope: The ASGI scope of the request (its headers are read)
    :param receive: The ASGI ``receive`` function of the request
    :param max_bytes: The largest body read, in bytes. Default 5 MB.
    :returns: Empty when the request is not a NewsMAN webhook call, or the caller went away
        before the whole body came
    :raises InvalidArgumentError: When the body is larger than ``max_bytes``, or does not hold a
        list of events
    """
    if scope.get("type") != "http":
        return []
    declared = _declared_size(_asgi_header(scope, b"content-length"))
    if declared is not None and declared > max_bytes:
        raise InvalidArgumentError(_TOO_LARGE)

    chunks: list[bytes] = []
    size = 0
    while True:
        message = await receive()
        if message.get("type") != "http.request":
            # "http.disconnect": the body will never be whole.
            return []
        chunk = message.get("body") or b""
        size += len(chunk)
        if size > max_bytes:
            raise InvalidArgumentError(_TOO_LARGE)
        chunks.append(bytes(chunk))
        if not message.get("more_body"):
            break

    return webhook_events_from_body(
        b"".join(chunks), _asgi_header(scope, b"content-type") or "", max_bytes=max_bytes
    )


def is_webhook_secret_valid(expected: str, given: object) -> bool:
    """Compares the secret the webhook URL carries with the expected one, in constant time.

        if not is_webhook_secret_valid(settings.NEWSMAN_WEBHOOK_SECRET, request.GET.get("secret")):
            return HttpResponseForbidden()

    :param expected: The secret the webhook URL was registered with
    :param given: What the request carries (for example the "secret" query parameter)
    :returns: True when the two are the same text; False for an empty expected secret
    """
    if not isinstance(expected, str) or expected == "" or not isinstance(given, str):
        return False

    return constant_time_equal(expected, given)


def _refuse_constant(name: str) -> None:
    # NaN and Infinity are not JSON, though Python reads them.
    raise ValueError(name)


def _decode_json(text: str) -> object:
    try:
        return json.loads(text, parse_constant=_refuse_constant)
    except (ValueError, RecursionError):
        return None


def _events_of_field(value: object) -> list[WebhookEvent]:
    if value is None or (isinstance(value, (str, bytes, bytearray)) and len(value) == 0):
        return []

    return parse_webhook_events(value)


def _field_of_body(body: str) -> str | None:
    """The first "newsman_events" value of a form body, or None."""
    for name, value in parse_qsl(body.removeprefix("?"), keep_blank_values=True):
        if name == WEBHOOK_FIELD:
            return value

    return None


def _number(value: object) -> int | float | None:
    """A number, or a text that holds one; None for anything else."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, str):
        return _js.to_number(value)

    return None


def _declared_size(value: object) -> int | None:
    """The size a request declares, or None when it declares none it can be held to."""
    if isinstance(value, int) and not isinstance(value, bool):
        return value if value >= 0 else None
    if isinstance(value, str) and value.strip().isascii() and value.strip().isdigit():
        return int(value.strip())

    return None


def _asgi_header(scope: Mapping[str, Any], name: bytes) -> str | None:
    """The first value of a header of an ASGI scope, or None."""
    headers = scope.get("headers")
    if not isinstance(headers, (list, tuple)):
        return None
    for pair in headers:
        if (
            isinstance(pair, (list, tuple))
            and len(pair) == 2
            and isinstance(pair[0], bytes)
            and isinstance(pair[1], bytes)
            and pair[0].lower() == name
        ):
            return pair[1].decode("latin-1")

    return None
