"""What the API answers, where the answer is known from the real API, and NewsMAN's fixed words.

The API description gives only "array" or "object" for most answers. The types here are for the
editor and the type checker: at run time an answer is a plain ``dict`` or ``list``, exactly as
NewsMAN sent it. An answer can carry more fields than a type lists: NewsMAN adds fields over time.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from typing import Any, Final, TypedDict

__all__ = [
    "ImportState",
    "ImportStatus",
    "ListType",
    "MailingList",
    "Newsletter",
    "NewsletterSegment",
    "NewsletterStatus",
    "NormalizedSubscriber",
    "Segment",
    "SendResult",
    "Subscriber",
    "SubscriberEvent",
    "SubscriberSearchResult",
    "SubscriberStatus",
    "TransactionalAction",
    "TransactionalEvent",
    "TransactionalEventData",
    "normalize_subscriber",
]


class SubscriberStatus:
    """The status of a subscriber."""

    SUBSCRIBED: Final = "subscribed"
    UNSUBSCRIBED: Final = "unsubscribed"
    BOUNCED: Final = "bounced"
    SPAM: Final = "spam"
    INACTIVATED: Final = "inactivated"


class ListType:
    """The type of a list: "newsletter" for an email list, "sms" for an SMS list."""

    NEWSLETTER: Final = "newsletter"
    SMS: Final = "sms"


class ImportState:
    """The state of a background import."""

    NEW: Final = "new"
    RUNNING: Final = "running"
    FINISHED: Final = "finished"
    ERROR: Final = "error"


class NewsletterStatus:
    """The status of a newsletter. The API gives it as a number in a text: "5"."""

    CANCELLED: Final = -1
    NEW: Final = 0
    CONFIRMED: Final = 1
    SENDING: Final = 2
    PAUSED: Final = 3
    RESUMED: Final = 4
    SENT: Final = 5


class TransactionalAction:
    """What a transactional history entry records."""

    #: NewsMAN handed the message to the recipient's mail server.
    SEND: Final = "send"
    #: The recipient opened the message.
    VIEW: Final = "view"
    #: The recipient clicked a link. The name follows the other actions.
    CLICK: Final = "click"
    #: The recipient's mail server gave the message back.
    BOUNCE: Final = "bounce"
    #: NewsMAN did not send the message, for example a sender on a domain the SMTP account may
    #: not use.
    REJECT: Final = "reject"


class MailingList(TypedDict):
    """One list of the account, as list.all returns it."""

    list_id: int | str
    list_name: str
    #: "newsletter" or "sms".
    list_type: str


class _SubscriberRequired(TypedDict):
    list_id: int | str
    subscriber_id: int | str
    email: str
    #: "subscribed", "unsubscribed", ...
    status: str
    firstname: str
    lastname: str
    tags: list[Any]
    #: The custom properties. Every value comes back as text.
    props: dict[str, Any]


class Subscriber(_SubscriberRequired, total=False):
    """One subscriber, as subscriber.get, getByEmail and getSubscribersBatch return it."""

    #: How the subscription was made, for example "api_saved".
    subscription_type: str
    #: "YYYY-MM-DD HH:MM:SS", in the time zone of the NewsMAN account.
    subscribe_date: str
    ip: str


class _SubscriberSearchResultRequired(TypedDict):
    abonat_id: int | str
    email: str
    #: "subscribed", "unsubscribed", ...
    subscription_status: str
    firstname: str
    lastname: str


class SubscriberSearchResult(_SubscriberSearchResultRequired, total=False):
    """One subscriber as subscriber.search returns it.

    The same things under other names; :func:`normalize_subscriber` reads both.
    """

    #: "YYYY-MM-DD"
    subscription_date: str


class _SubscriberEventRequired(TypedDict):
    #: "send", "subscribe", or another action NewsMAN records.
    action: str
    #: Seconds since 1970. NewsMAN rounds it to the minute.
    timestamp: float
    #: The same moment as text ("2026-12-05 22:01"), in the time zone of the NewsMAN account.
    date: str


class SubscriberEvent(_SubscriberEventRequired, total=False):
    """One entry of the history of a subscriber, as subscriber.history returns it."""

    #: The details NewsMAN keeps with the entry; they differ by action.
    meta: dict[str, Any]


class _SegmentRequired(TypedDict):
    segment_id: int | str
    segment_name: str


class Segment(_SegmentRequired, total=False):
    """One segment of a list, as segment.all returns it."""

    #: How many subscribers it holds.
    count: int
    list_id: int | str


class NewsletterSegment(TypedDict):
    segment_id: int | str
    segment_name: str


class _NewsletterRequired(TypedDict):
    newsletter_id: int | str
    subject: str
    #: One of NewsletterStatus, as a number in a text: "5".
    status: int | str


class Newsletter(_NewsletterRequired, total=False):
    """One newsletter of a list, as newsletter.all returns it, with its figures."""

    #: "YYYY-MM-DD HH:MM:SS", in the time zone of the NewsMAN account.
    create_date: str
    #: When the sending started; empty while it has not.
    send_date: str
    #: The segments it is sent to. Empty when it goes to the whole list.
    segments: list[NewsletterSegment]
    #: The segments left out.
    skip_segments: list[NewsletterSegment]
    #: The figures (total_sent, unique_views, unique_view_rate, bounces, ...). Many come as
    #: numbers in a text.
    stats: dict[str, Any]
    #: The public page that shows the newsletter in a browser.
    view_online_link: str
    #: The public page of the click report.
    visual_report_link: str


class ImportStatus(TypedDict, total=False):
    """The state of a background import, as import.status returns it."""

    #: One of ImportState: "new", "running", "finished" or "error".
    status: str
    total_rows: int | str
    #: The counters: new, updated, duplicate, invalid, optout, progress, error_b2b,
    #: error_hardbounce, error_bad.
    data: Any


class _SendResultRequired(TypedDict):
    email: str
    #: "queued" when NewsMAN accepted the message for this recipient.
    status: str


class SendResult(_SendResultRequired, total=False):
    """What NewsMAN answers for one recipient of a transactional send."""

    #: Why the message was not accepted; absent or empty when it was.
    reason: str
    #: The id of the send, the one the history and the webhook events carry.
    send_id: str


class TransactionalEventData(TypedDict, total=False):
    email: str
    #: The id the send answered with. Absent for a "reject": NewsMAN records those without it.
    send_id: str
    #: The details; they differ by action: "subject" on all; "reason" on a reject; "ip" and
    #: "useragent" on a view; "bounce_error_message", "bounce_smtp_status", "is_no_user_found"
    #: on a bounce.
    meta: dict[str, Any]


class _TransactionalEventRequired(TypedDict):
    #: One of TransactionalAction, or another action NewsMAN records.
    action: str
    #: Seconds since 1970.
    timestamp: float


class TransactionalEvent(_TransactionalEventRequired, total=False):
    """One entry of the transactional history (emailHistory, accountHistory)."""

    data: TransactionalEventData


class NormalizedSubscriber(TypedDict):
    """A subscriber with one name per thing, whatever operation it came from."""

    #: "" when the answer does not carry it.
    subscriber_id: str
    list_id: str
    email: str
    firstname: str
    lastname: str
    #: "subscribed", "unsubscribed", ...; "" when the answer does not carry it as text.
    status: str
    subscribe_date: str
    ip: str
    props: dict[str, Any]
    tags: list[str]


def _as_text(value: object) -> str:
    """A number the way the API writes it: 5.0 is "5"."""
    if isinstance(value, float) and math.isfinite(value) and value == int(value):
        return str(int(value))

    return str(value)


#: A number written in digits: "1", "-2.5", "1e3". Not "nan", "inf" or "1_000", which Python's
#: float() takes too.
_NUMBER_TEXT: Final = re.compile(r"\s*[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?\s*")


def _is_number_text(value: str) -> bool:
    return value.strip() == "" or _NUMBER_TEXT.fullmatch(value) is not None


def normalize_subscriber(answer: object) -> NormalizedSubscriber:
    """Reads a subscriber into one shape, whatever operation it came from.

    The API names the same fields differently from one method to the next (subscriber_id /
    abonat_id, status / subscription_status, subscribe_date / subscription_date).

        subscriber = normalize_subscriber(newsman.subscriber.get_by_email(list_id=1, email=email))
        if subscriber["status"] == SubscriberStatus.SUBSCRIBED:
            ...
    """
    data: Mapping[str, Any] = answer if isinstance(answer, Mapping) else {}

    def text(*fields: str) -> str:
        for name in fields:
            value = data.get(name)
            if isinstance(value, bool):
                continue
            if (isinstance(value, str) and value != "") or isinstance(value, (int, float)):
                return _as_text(value)

        return ""

    # "subscription_status" is a word in one answer and a number in another.
    status = ""
    for name in ("status", "subscription_status"):
        value = data.get(name)
        if isinstance(value, str) and value != "" and not _is_number_text(value):
            status = value
            break

    props = data.get("props")
    tags = data.get("tags")

    return {
        "subscriber_id": text("subscriber_id", "abonat_id", "ID"),
        "list_id": text("list_id"),
        "email": text("email"),
        "firstname": text("firstname"),
        "lastname": text("lastname"),
        "status": status,
        "subscribe_date": text("subscribe_date", "subscription_date"),
        "ip": text("ip"),
        "props": dict(props) if isinstance(props, Mapping) else {},
        "tags": [
            ("true" if tag is True else "false" if tag is False else _as_text(tag))
            for tag in (tags if isinstance(tags, list) else [])
            if isinstance(tag, (str, int, float, bool))
        ],
    }
