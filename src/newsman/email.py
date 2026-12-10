"""Transactional email: the message as a plain dict, sent with :class:`TransactionalMailer`.

    from newsman import Newsman, TransactionalMailer

    mailer = TransactionalMailer(Newsman("<user_id>-<api_key>"), list_id=1000)
    results = mailer.send(
        {
            "from": {"email": "shop@example.org", "name": "My Shop"},
            "to": {"email": "john@example.org", "name": "John", "params": {"order": "1042"}},
            "subject": "Your order {{order}}",
            "html": "<p>Thank you for order {{order}}.</p>",
            "template_engine": "handlebars",
        }
    )

In async code the same with :class:`AsyncTransactionalMailer` and ``await``.

A message made with Python's own mail classes (``email.message.EmailMessage``) is sent with
``mailer.send_message(message)``.

This module is ``newsman.email``. It has nothing to do with Python's ``email`` package, which it
uses itself: ``import email`` gives Python's package everywhere, also inside this file.
"""

from __future__ import annotations

import copy
import os
import re
from base64 import b64encode
from collections.abc import Iterable, Mapping, Sequence
from email.errors import MessageError
from email.headerregistry import Address
from email.message import Message as _MimeMessage
from email.policy import EmailPolicy
from email.utils import getaddresses
from typing import TYPE_CHECKING, Any, Final, Literal, TypedDict

from . import _flow
from . import pagination as _pagination
from ._flow import Call, Emit
from ._js import number_text, to_number, trim
from ._not_given import NotGiven
from .client import AsyncNewsman, Newsman
from .errors import InvalidArgumentError
from .types import SendResult, TransactionalAction, TransactionalEvent

if TYPE_CHECKING:
    from ._flow import Flow

__all__ = [
    "MAX_CC",
    "AsyncTransactionalMailer",
    "BuiltEmail",
    "EmailAddress",
    "EmailAttachment",
    "EmailData",
    "EmailImage",
    "EmailRecipient",
    "SendState",
    "SendStateName",
    "SendStatus",
    "TransactionalMailer",
    "attachment_from_file",
    "build_email",
    "to_and_cc",
]


class _EmailAddressRequired(TypedDict):
    #: The address: "shop@example.org".
    email: str


class EmailAddress(_EmailAddressRequired, total=False):
    """An address, with the name shown next to it.

    {"email": "shop@example.org", "name": "My Shop"}
    """

    #: The name shown with the address. One line.
    name: str


class EmailRecipient(EmailAddress, total=False):
    """One recipient of a message.

    {"email": "john@example.org", "name": "John", "params": {"order": "1042"}}
    """

    #: Values for this recipient only, for the placeholders of the message.
    params: Mapping[str, Any]


class _EmailAttachmentRequired(TypedDict):
    #: The file name the recipient sees.
    name: str


class EmailAttachment(_EmailAttachmentRequired, total=False):
    """A file, by its content: ``content`` (bytes, or a text) or ``base64`` (already encoded).

    {"name": "invoice.pdf", "content": pdf_bytes, "content_type": "application/pdf"}
    """

    #: The bytes of the file (bytes, bytearray or memoryview), or a text, sent as UTF-8.
    content: bytes | bytearray | memoryview | str
    #: The file already encoded in base64, in place of ``content``.
    base64: str | bytes
    #: Default "application/octet-stream".
    content_type: str


class _EmailImageRequired(TypedDict):
    #: The id the HTML refers to: letters, digits, dot, dash, underscore.
    cid: str
    #: For example "image/png".
    content_type: str


class EmailImage(_EmailImageRequired, total=False):
    """An image shown inside the HTML body.

    The HTML refers to it as "cid:" and the id: ``<img src="cid:logo">``.

        {"cid": "logo", "content": png_bytes, "content_type": "image/png", "name": "logo.png"}
    """

    #: The bytes of the image (bytes, bytearray or memoryview).
    content: bytes | bytearray | memoryview | str
    #: The image already encoded in base64, in place of ``content``.
    base64: str | bytes
    #: The file name of the image; the id when not given. Give one with an extension.
    name: str


# "from" is a word of the Python language, so this part cannot be written as a class.
_EmailDataRequired = TypedDict(
    "_EmailDataRequired",
    {
        # The sender: an address, or an address with a name.
        "from": str | EmailAddress | Address,
        # One recipient or several. Each recipient gets their own copy of the message.
        "to": str | EmailRecipient | Address | Sequence[str | EmailRecipient | Address],
        "subject": str,
    },
)


class EmailData(_EmailDataRequired, total=False):
    """A transactional email, as a plain dict.

    The body is either given here (``html``, ``text``) or taken from a template stored in NewsMAN
    (``template``, ``html_template``, ``text_template``).

        {
            "from": {"email": "shop@example.org", "name": "My Shop"},
            "to": ["john@example.org", {"email": "ana@example.org", "name": "Ana"}],
            "subject": "Your order",
            "html": "<p>Thank you.</p>",
            "reply_to": "help@example.org",
            "attachments": [{"name": "invoice.pdf", "content": pdf_bytes}],
        }

    The keys that are always needed: ``from`` (the sender: an address, or a dict with "email" and
    "name"), ``to`` (one recipient or a list of them; each gets their own copy) and ``subject``.
    A key that is left out, None or ``NOT_GIVEN`` is not set. An address can also be an
    ``email.headerregistry.Address`` of Python.

    This is not ``email.message.EmailMessage`` of Python: for one of those use
    :meth:`TransactionalMailer.send_message`.
    """

    #: The body as HTML.
    html: str
    #: The body as plain text. Given with ``html``, a mail program shows the one it prefers.
    text: str
    #: The id of a template stored in the NewsMAN account, used for the body.
    template: str
    #: The id of a stored template used for the HTML body only.
    html_template: str
    #: The id of a stored template used for the text body only.
    text_template: str
    #: The engine that fills the placeholders of the message, for example "handlebars".
    template_engine: str
    #: The values shared by all recipients, for the placeholders of the message.
    params: Mapping[str, Any]
    #: Extra headers, name => value.
    headers: Mapping[str, str]
    #: The address the answers go to (the Reply-To header): an address, or a dict with "email"
    #: and "name".
    reply_to: str | EmailAddress | Address
    #: People in Cc, at most 50. Every copy of the message shows them in its Cc header, and
    #: they get a copy of their own with the copy of each recipient: with two recipients, two
    #: copies. See :func:`to_and_cc`.
    cc: str | EmailAddress | Address | Sequence[str | EmailAddress | Address]
    #: Addresses that get a hidden copy of every message.
    bcc: str | Address | Sequence[str | Address]
    #: The files sent with the message, see :func:`attachment_from_file` for one on disk.
    attachments: Sequence[EmailAttachment]
    #: The images the HTML body shows with ``<img src="cid:...">``.
    images: Sequence[EmailImage]


class BuiltEmail(TypedDict):
    """An email message turned into the parameters of the API."""

    #: "transactional.messageSend", or "transactional.messageSendTemplate" for a stored template.
    operation: Literal["transactional.messageSend", "transactional.messageSendTemplate"]
    #: The "message" parameter.
    message: dict[str, Any]
    #: The "recipients" parameter: one {"email", "name"} per recipient, with "params" when the
    #: recipient has values of their own.
    recipients: list[dict[str, Any]]
    #: The "params" parameter: the values shared by all recipients, or None when there are none.
    params: Mapping[str, Any] | None


#: The most people in Cc that NewsMAN takes.
MAX_CC = 50

#: The characters a header name may hold (RFC 9110 "token").
_HEADER_NAME = re.compile(r"[A-Za-z0-9!#$%&'*+.^_`|~-]+")
_CONTENT_ID = re.compile(r"[A-Za-z0-9._-]+")
_BASE64 = re.compile(r"[A-Za-z0-9+/]*={0,2}")
#: The white space JavaScript knows, so the same base64 text is read the same in every SDK.
_SPACES = re.compile(
    "[\\t\\n\\v\\f\\r \\xa0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000\\ufeff]+"
)
#: What no part of an address may hold: white space, control characters, and the characters
#: that would start a second address or a display name.
_NOT_IN_ADDRESS = '\\s\\ufeff\\x00-\\x1f\\x7f-\\x9f@<>,;"'
_ADDRESS = re.compile(f"[^{_NOT_IN_ADDRESS}]+@[^{_NOT_IN_ADDRESS}]+\\.[^{_NOT_IN_ADDRESS}]+")
#: What ends a line in a mail header, and the character that ends a text for many programs.
_LINE_ENDS = ("\r", "\n", "\0")


def build_email(email: EmailData) -> BuiltEmail:
    """Checks an email message and turns it into the parameters of the API.

    The parameters are those of transactional.messageSend, or of messageSendTemplate when the
    email names a stored template. :meth:`TransactionalMailer.send` calls it; use it directly to
    see what would be sent.

        built = build_email(
            {
                "from": "shop@example.org",
                "to": "john@example.org",
                "subject": "Hello",
                "text": "Thank you",
            }
        )
        built["operation"]   # "transactional.messageSend"
        built["message"]     # {"from_name": "", "from_email": "shop@example.org", ...}
        built["recipients"]  # [{"email": "john@example.org", "name": ""}]

    :param email: The message, see :class:`EmailData`
    :returns: The operation to call and its "message", "recipients" and "params" parameters
    :raises InvalidArgumentError: When the sender, a recipient, the subject or the body is
        missing or not valid
    """
    if isinstance(email, _MimeMessage):
        raise InvalidArgumentError(
            "The email must be a dict. For an email.message.EmailMessage of Python use "
            "send_message()."
        )
    if not isinstance(email, Mapping):
        raise InvalidArgumentError("The email must be a dict.")
    given: Mapping[str, Any] = email

    sender = _person(_value(given, "from"))
    if sender is None or _value(sender, "email") in (None, ""):
        raise InvalidArgumentError('The email has no sender: set "from".')
    subject = _value(given, "subject")
    if subject is None or subject == "":
        raise InvalidArgumentError('The email has no subject: set "subject".')

    message: dict[str, Any] = {
        "from_name": _line(_value(sender, "name", ""), "The sender name"),
        "from_email": _address(_value(sender, "email")),
        "subject": _line(subject, "The subject"),
    }

    html, text = _value(given, "html"), _value(given, "text")
    templates = {
        "template_id": _value(given, "template"),
        "html_template_id": _value(given, "html_template"),
        "text_template_id": _value(given, "text_template"),
    }
    stored = any(template is not None for template in templates.values())
    if stored:
        if html is not None or text is not None:
            raise InvalidArgumentError("The email has both a stored template and a body: keep one.")
        message.update({key: value for key, value in templates.items() if value is not None})
    else:
        if html is None and text is None:
            raise InvalidArgumentError('The email has no body: set "html", "text" or "template".')
        if html is not None:
            message["html"] = html
        if text is not None:
            message["text"] = text

    template_engine = _value(given, "template_engine")
    if template_engine is not None:
        message["template_engine"] = template_engine

    cc: dict[str, dict[str, str]] = {}
    for entry in _one_or_several(_value(given, "cc")):
        person = _person(entry)
        if person is None:
            raise InvalidArgumentError("The email address is not valid.")
        built = {
            "email": _address(_value(person, "email")),
            "name": _line(_value(person, "name", ""), "The Cc name"),
        }
        cc[built["email"].lower()] = built
    if len(cc) > MAX_CC:
        raise InvalidArgumentError(f"An email may have at most {MAX_CC} people in Cc.")
    if cc:
        message["cc"] = list(cc.values())

    bcc = _one_or_several(_value(given, "bcc"))
    if bcc:
        message["bcc"] = list(dict.fromkeys(_address(entry) for entry in bcc))

    reply_to = _value(given, "reply_to")
    if reply_to is not None:
        person = _person(reply_to)
        if person is None:
            raise InvalidArgumentError("The email address is not valid.")
        message["replyto_email"] = _address(_value(person, "email"))
        reply_name = _line(_value(person, "name", ""), "The reply-to name")
        if reply_name != "":
            message["replyto_name"] = reply_name

    headers: dict[str, str] = {}
    extra = _value(given, "headers", {})
    if not isinstance(extra, Mapping):
        raise InvalidArgumentError("The headers must be a dict of header name => value.")
    for name, value in extra.items():
        if not isinstance(name, str) or _HEADER_NAME.fullmatch(name) is None:
            raise InvalidArgumentError("The header name is not valid.")
        if reply_to is not None and name.lower() == "reply-to":
            # The reply_to of the email replaces a Reply-To header given by hand.
            continue
        headers[name] = _line(_text_of(value), "The header value")
    if headers:
        # NewsMAN takes the headers as a list of name and value, not as a map.
        message["headers"] = [{"name": name, "value": value} for name, value in headers.items()]

    images = _files(given, "images", "image")
    if images:
        message["images"] = [_image(image) for image in images]
    attachments = _files(given, "attachments", "attachment")
    if attachments:
        message["attachments"] = [_file(attachment) for attachment in attachments]

    to = _one_or_several(_value(given, "to"))
    if not to:
        raise InvalidArgumentError('The email has no recipient: set "to".')
    recipients = [_recipient(entry) for entry in to]

    return {
        "operation": (
            "transactional.messageSendTemplate" if stored else "transactional.messageSend"
        ),
        "message": message,
        "recipients": recipients,
        "params": _params(_value(given, "params"), "The params of the email"),
    }


def to_and_cc(
    to: Sequence[str | EmailAddress | Address],
    cc: Sequence[str | EmailAddress | Address] = (),
) -> dict[str, list[str | EmailAddress | Address]]:
    """The recipients and the people in Cc of a message written for an ordinary mail server.

    It gives them the way NewsMAN can deliver them: with one recipient the people in Cc are a
    real Cc; with several recipients (or none) they are recipients too, each with a copy of
    their own, so that nobody gets the message twice.

        mailer.send({"from": sender, "subject": "Hi", "text": "Hi", **to_and_cc(to, cc)})

    :param to: The recipients
    :param cc: The people in Cc
    :returns: The "to" of an email, and its "cc" when there is one
    """
    if len(to) == 1 and len(cc) > 0:
        return {"to": list(to), "cc": list(cc)}

    return {"to": [*to, *cc]}


def attachment_from_file(
    path: str | os.PathLike[str], *, name: str | None = None, content_type: str | None = None
) -> EmailAttachment:
    """An attachment of a transactional email, read from a file on disk.

        mailer.send(
            {
                ...,
                "attachments": [
                    attachment_from_file("/path/invoice.pdf", content_type="application/pdf")
                ],
            }
        )

    The file is read at once, in the calling thread. In async code, for a large file, call it
    through ``asyncio.to_thread``.

    :param path: Where the file is
    :param name: The file name the recipient sees. Default: the name of the file on disk.
    :param content_type: What the file is, for example "application/pdf". Default
        "application/octet-stream".
    :returns: The attachment, to put in the "attachments" of an email
    :raises InvalidArgumentError: When the file cannot be read
    """
    if not isinstance(path, (str, os.PathLike)):
        raise InvalidArgumentError("The path of the file must be a text or a pathlib.Path.")
    location = os.fsdecode(path)
    try:
        with open(location, "rb") as file:
            content = file.read()
    except (OSError, ValueError) as error:
        raise InvalidArgumentError(f"The file {location} cannot be read.") from error

    return {
        "name": os.path.basename(location) if name is None else name,
        "content": content,
        "content_type": "application/octet-stream" if content_type is None else content_type,
    }


def _value(source: Mapping[str, Any], key: str, default: Any = None) -> Any:
    """What a key holds; the default when it is left out, None or NOT_GIVEN."""
    value = source.get(key)

    return default if value is None or isinstance(value, NotGiven) else value


def _person(value: object) -> Mapping[str, Any] | None:
    """An address given as text, as a dict or as Python's Address, as a dict."""
    if isinstance(value, str):
        return {"email": value}
    if isinstance(value, Address):
        return {"email": value.addr_spec, "name": value.display_name}
    if isinstance(value, Mapping):
        return value

    return None


def _one_or_several(value: object) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return list(value)

    return [value]


def _address(value: object) -> str:
    if isinstance(value, Address):
        value = value.addr_spec
    trimmed = trim(value) if isinstance(value, str) else ""
    if _ADDRESS.fullmatch(trimmed) is None:
        raise InvalidArgumentError("The email address is not valid.")

    return trimmed


def _line(value: object, what: str) -> str:
    if not isinstance(value, str) or any(end in value for end in _LINE_ENDS):
        raise InvalidArgumentError(f"{what} must be a single line.")

    return value


def _text_of(value: object) -> object:
    """A number or a boolean as the text the other NewsMAN SDKs send for it."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return number_text(value)

    return value


def _recipient(entry: object) -> dict[str, Any]:
    recipient = _person(entry) or {}
    built: dict[str, Any] = {
        "email": _address(_value(recipient, "email")),
        "name": _line(_value(recipient, "name", ""), "The recipient name"),
    }
    params = _params(_value(recipient, "params"), "The params of a recipient")
    if params is not None:
        built["params"] = params

    return built


def _params(value: object, what: str) -> Mapping[str, Any] | None:
    """The values for the placeholders, or None when there are none."""
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise InvalidArgumentError(f"{what} must be a dict of name => value.")

    return value if len(value) > 0 else None


def _files(given: Mapping[str, Any], key: str, what: str) -> list[Mapping[str, Any]]:
    files = _value(given, key, [])
    if not isinstance(files, (list, tuple)):
        raise InvalidArgumentError(f'"{key}" must be a list.')
    for file in files:
        if not isinstance(file, Mapping):
            raise InvalidArgumentError(f"An {what} must be a dict.")

    return list(files)


def _image(image: Mapping[str, Any]) -> dict[str, str]:
    cid = _value(image, "cid")
    if not isinstance(cid, str) or _CONTENT_ID.fullmatch(cid) is None:
        raise InvalidArgumentError(
            "The content id of an image may hold letters, digits, dots, dashes and underscores "
            "only."
        )
    encoded = _file({**image, "name": _value(image, "name", cid)})

    return {
        "name": encoded["name"],
        "cid": cid,
        "content_type": encoded["content_type"],
        "content": encoded["content"],
    }


def _file(source: Mapping[str, Any]) -> dict[str, str]:
    name = _value(source, "name")
    if not isinstance(name, str) or trim(name) == "":
        raise InvalidArgumentError("The file needs a name.")

    encoded, content = _value(source, "base64"), _value(source, "content")
    if isinstance(encoded, (bytes, bytearray, memoryview)):
        # What base64.b64encode() gives.
        encoded = bytes(encoded).decode("ascii", "replace")
    if isinstance(encoded, str):
        text = _SPACES.sub("", encoded)
        if _BASE64.fullmatch(text) is None:
            raise InvalidArgumentError(f"The file {name} is not valid base64.")
    elif content is not None:
        text = _to_base64(content, name)
    else:
        raise InvalidArgumentError(f"The file {name} has no content.")

    return {
        "name": _line(name, "The file name"),
        "content_type": _line(
            _value(source, "content_type", "application/octet-stream"), "The content type"
        ),
        "content": text,
    }


def _to_base64(content: object, name: str) -> str:
    if isinstance(content, str):
        try:
            data = content.encode("utf-8")
        except UnicodeEncodeError as error:
            raise InvalidArgumentError(
                f"The content of the file {name} is not valid Unicode text."
            ) from error
    elif isinstance(content, (bytes, bytearray, memoryview)):
        data = bytes(content)
    else:
        raise InvalidArgumentError(f"The content of the file {name} must be bytes or a text.")

    return b64encode(data).decode("ascii")


class SendState:
    """How far a transactional message got."""

    #: The history has nothing about the message (yet): ask again a little later.
    PENDING: Final = "pending"
    #: NewsMAN handed the message to the recipient's mail server.
    SENT: Final = "sent"
    #: The recipient opened the message.
    VIEWED: Final = "viewed"
    #: The recipient clicked a link in the message.
    CLICKED: Final = "clicked"
    #: The recipient's mail server gave the message back.
    BOUNCED: Final = "bounced"
    #: NewsMAN did not send the message.
    REJECTED: Final = "rejected"


#: One of the values of :class:`SendState`.
SendStateName = Literal["pending", "sent", "viewed", "clicked", "bounced", "rejected"]

#: The furthest point first: the state of a message is the first of these its history has.
_STATES: Final[tuple[tuple[str, SendStateName], ...]] = (
    (TransactionalAction.REJECT, SendState.REJECTED),
    (TransactionalAction.BOUNCE, SendState.BOUNCED),
    (TransactionalAction.CLICK, SendState.CLICKED),
    (TransactionalAction.VIEW, SendState.VIEWED),
    (TransactionalAction.SEND, SendState.SENT),
)


class SendStatus:
    """What became of a transactional message for one recipient.

    The answer to a send says only "queued"; this says what happened after:

        status = mailer.status_of(result)  # result is one item of what send() returned
        if status.is_failed:
            ...  # status.state is "rejected" or "bounced", status.reason says why

    The state is the furthest point the message reached: a message that was sent and then opened
    is "viewed".

    :param send_id: The id NewsMAN answered the send with
    :param email: The address of the recipient
    :param events: The history entries of the message, newest first
    """

    __slots__ = ("email", "events", "send_id")

    def __init__(self, send_id: str, email: str, events: Iterable[TransactionalEvent]) -> None:
        #: The id NewsMAN answered the send with.
        self.send_id: str = send_id
        #: The address of the recipient.
        self.email: str = email
        #: The history entries of the message, newest first.
        self.events: tuple[TransactionalEvent, ...] = tuple(events)

    @property
    def state(self) -> SendStateName:
        """One of :class:`SendState`."""
        for action, state in _STATES:
            if self.has(action):
                return state

        return SendState.PENDING

    @property
    def is_pending(self) -> bool:
        """True when the history has nothing about the message (yet)."""
        return self.state == SendState.PENDING

    @property
    def is_sent(self) -> bool:
        """True when NewsMAN handed the message to the recipient's mail server.

        Whatever came after: it stays True for a message that was opened, or given back.
        """
        return self.has(TransactionalAction.SEND)

    @property
    def is_viewed(self) -> bool:
        """True when the recipient opened the message."""
        return self.has(TransactionalAction.VIEW)

    @property
    def is_bounced(self) -> bool:
        """True when the recipient's mail server gave the message back."""
        return self.has(TransactionalAction.BOUNCE)

    @property
    def is_rejected(self) -> bool:
        """True when NewsMAN did not send the message."""
        return self.has(TransactionalAction.REJECT)

    @property
    def is_failed(self) -> bool:
        """True when the message did not reach the recipient: rejected by NewsMAN or given back."""
        return self.is_rejected or self.is_bounced

    @property
    def reason(self) -> str:
        """Why the message was rejected or given back; empty when it was not."""
        for action in (TransactionalAction.REJECT, TransactionalAction.BOUNCE):
            for event in self.events:
                if _action_of(event) == action:
                    return _meta_text(event, "reason") or _meta_text(event, "bounce_error_message")

        return ""

    def has(self, action: str) -> bool:
        """True when the history has an entry with this action ("send", "view", "bounce", ...).

            status.has(TransactionalAction.VIEW)

        :param action: One of :class:`~newsman.TransactionalAction`, or another action NewsMAN
            records
        """
        return any(_action_of(event) == action for event in self.events)

    def to_dict(self) -> dict[str, Any]:
        """The status as a plain dict, for a log or a JSON answer.

        json.dumps(status.to_dict())

        :returns: The keys "send_id", "email", "state", "reason" and "events"
        """
        return {
            "send_id": self.send_id,
            "email": self.email,
            "state": self.state,
            "reason": self.reason,
            "events": list(self.events),
        }

    def __repr__(self) -> str:
        return (
            f"SendStatus(send_id={self.send_id!r}, email={self.email!r}, state={self.state!r}, "
            f"events={len(self.events)})"
        )


def _action_of(event: object) -> object:
    return event.get("action") if isinstance(event, Mapping) else None


def _meta_text(event: object, key: str) -> str:
    data = event.get("data") if isinstance(event, Mapping) else None
    meta = data.get("meta") if isinstance(data, Mapping) else None
    value = meta.get(key) if isinstance(meta, Mapping) else None
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return number_text(value)

    return ""


#: How many history entries of a recipient status() reads at most.
_STATUS_HISTORY_LIMIT = 1000
_STATUS_PAGE_SIZE = 100
#: A reject is recorded without the send id, about a second after the send. It is taken as this
#: send's when it falls between these seconds before and after the time of the send.
_REJECT_BEFORE = 2
_REJECT_AFTER = 30

_TIME_BASED_ID = re.compile(
    r"([0-9a-f]{8})-([0-9a-f]{4})-1([0-9a-f]{3})-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE
)
#: 100-nanosecond steps from 1582-10-15, where a time-based id starts counting, to 1970.
_STEPS_TO_1970 = 122192928000000000


def time_of_send_id(send_id: str) -> int | None:
    """The moment a send id was made, in seconds since 1970, or None when it carries none.

    NewsMAN's send ids are time-based UUIDs (version 1). Internal: :meth:`status` uses it.

        time_of_send_id("d28a6e4a-f0e7-11f1-b74a-f779be742060")  # 1796501388
    """
    part = _TIME_BASED_ID.fullmatch(send_id)
    if part is None:
        return None
    steps = int(part.group(3) + part.group(2) + part.group(1), 16) - _STEPS_TO_1970
    seconds = abs(steps) // 10000000

    return seconds if steps >= 0 else -seconds


class _Account:
    """The list and the SMTP account a mailer sends through."""

    __slots__ = ("account_id", "list_id")

    def __init__(self, list_id: object, account_id: Any) -> None:
        if isinstance(list_id, bool) or not isinstance(list_id, (int, str)) or list_id == "":
            raise InvalidArgumentError(
                "The mailer needs the list that owns the SMTP account: list_id."
            )
        self.list_id: int | str = list_id
        self.account_id: str | None = None if isinstance(account_id, NotGiven) else account_id

    def params(self, **more: Any) -> dict[str, Any]:
        """The parameters of a call: the list first, the SMTP account last, when there is one."""
        params: dict[str, Any] = {"list_id": self.list_id, **more}
        if self.account_id is not None:
            params["account_id"] = self.account_id

        return params


def _send(account: _Account, email: EmailData) -> Flow[list[SendResult]]:
    built = build_email(email)
    answer = yield Call(
        built["operation"],
        account.params(
            message=built["message"], recipients=built["recipients"], params=built["params"]
        ),
    )

    return _results(answer)


def _send_raw(
    account: _Account, mime_message: object, recipients: object
) -> Flow[list[SendResult]]:
    if not isinstance(mime_message, str):
        raise InvalidArgumentError(
            "The MIME message must be a text. For an email.message.EmailMessage of Python use "
            "send_message()."
        )
    addresses = _plain_addresses(recipients)
    if not addresses:
        raise InvalidArgumentError("The message has no recipient.")
    answer = yield Call(
        "transactional.messageSendRaw",
        account.params(mime_message=mime_message, recipients=addresses),
    )

    return _results(answer)


def _send_message(account: _Account, message: object, recipients: object) -> Flow[list[SendResult]]:
    if not isinstance(message, _MimeMessage):
        raise InvalidArgumentError(
            "The message must be an email.message.EmailMessage of Python. For a message as a "
            "dict use send()."
        )
    if recipients is None:
        recipients = _recipients_of(message)
        if not recipients:
            raise InvalidArgumentError(
                "The message has no recipient: set its To, Cc or Bcc header, or pass recipients."
            )

    return (yield from _send_raw(account, _mime_text(message), recipients))


def _plain_addresses(recipients: object) -> list[str]:
    """The recipients of a MIME message as NewsMAN takes them: plain addresses."""
    if isinstance(recipients, (str, Address, Mapping)):
        recipients = [recipients]
    if not isinstance(recipients, Iterable):
        raise InvalidArgumentError("The message has no recipient.")

    addresses: list[str] = []
    for recipient in recipients:
        person = _person(recipient) or {}
        value = person.get("email")
        if not isinstance(value, str) or trim(value) == "":
            raise InvalidArgumentError("A recipient of the message has no email address.")
        addresses.append(trim(value))

    return addresses


def _recipients_of(message: _MimeMessage[Any, Any]) -> list[str]:
    """The addresses in the To, Cc and Bcc headers of a message, each once."""
    headers = [str(value) for name in ("To", "Cc", "Bcc") for value in message.get_all(name) or []]

    return list(dict.fromkeys(address for _name, address in getaddresses(headers) if address))


def _mime_text(message: _MimeMessage[Any, Any]) -> str:
    """The message as MIME text, in ASCII with CRLF line ends, without the hidden recipients."""
    # Writing a message can change it (a boundary is chosen for its parts), and the hidden
    # recipients must be taken out: both are done on a copy, never on the caller's message.
    try:
        outgoing = copy.deepcopy(message)
        del outgoing["Bcc"]
        del outgoing["Resent-Bcc"]

        # The form every mail server takes: text that is not ASCII encoded, lines ended the way
        # mail ends them.
        policy = outgoing.policy.clone(linesep="\r\n", cte_type="7bit")
        if isinstance(policy, EmailPolicy):
            policy = policy.clone(utf8=False)

        return outgoing.as_bytes(policy=policy).decode("ascii")
    except (MessageError, UnicodeError, LookupError, TypeError, ValueError, copy.Error) as error:
        raise InvalidArgumentError(
            f"The message cannot be written as MIME text: {error}."
        ) from error


def _status(account: _Account, send_id: object, email: object) -> Flow[SendStatus]:
    id = trim(send_id) if isinstance(send_id, str) else ""
    recipient = trim(email) if isinstance(email, str) else ""
    if id == "":
        raise InvalidArgumentError("The status needs the send id NewsMAN answered the send with.")
    if recipient == "":
        raise InvalidArgumentError("The status needs the email address of the recipient.")

    sent_at = time_of_send_id(id)
    own: list[TransactionalEvent] = []
    rejects: list[TransactionalEvent] = []
    read = 0
    history = _pagination.paginate(
        "transactional.emailHistory", account.params(email=recipient), _STATUS_PAGE_SIZE
    )
    try:
        while True:
            entry = yield from _next_item(history)
            if entry is _END:
                break
            event: Any = entry if isinstance(entry, dict) else {}
            timestamp = _seconds(event.get("timestamp"))
            if sent_at is not None and timestamp < sent_at - _REJECT_BEFORE:
                break
            data = event.get("data")
            event_send_id = data.get("send_id") if isinstance(data, dict) else None
            if not isinstance(event_send_id, str):
                event_send_id = ""
            if event_send_id.lower() == id.lower():
                own.append(event)
            elif (
                sent_at is not None
                and event_send_id == ""
                and event.get("action") == TransactionalAction.REJECT
                and timestamp <= sent_at + _REJECT_AFTER
            ):
                rejects.append(event)
            read += 1
            if read >= _STATUS_HISTORY_LIMIT:
                break
    finally:
        history.close()

    # An entry that carries the send id is certain; a reject matched by time is not, so it
    # counts only when the message left no entry of its own.
    return SendStatus(id, recipient, own or rejects)


def _status_of(account: _Account, result: object) -> Flow[SendStatus]:
    given: Mapping[str, Any] = result if isinstance(result, Mapping) else {}

    return _status(account, _value(given, "send_id", ""), _value(given, "email", ""))


#: What _next_item() gives when the paging flow has no item left.
_END: Final = object()


def _next_item(pages: Flow[None]) -> Flow[Any]:
    """Runs a paging flow up to its next item. The calls it asks for are passed on."""
    try:
        step = next(pages)
        while not isinstance(step, Emit):
            try:
                result = yield step
            except Exception as error:  # noqa: BLE001 - the paging flow decides what to do
                step = pages.throw(error)
            else:
                step = pages.send(result)
    except StopIteration:
        return _END

    return step.item


def _seconds(value: object) -> float:
    """A timestamp of the history as a number; not-a-number when it is not one."""
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        if trim(value) == "":
            return 0.0
        number = to_number(value)

        return float("nan") if number is None else float(number)

    return 0.0 if value is None else float("nan")


def _results(answer: object) -> list[SendResult]:
    """The answer of a send as a list of results; what is not a result is left out."""
    items: list[Any] = answer if isinstance(answer, list) else []
    results: list[Any] = [item for item in items if isinstance(item, dict)]

    return results


class _Mailer:
    """What the two mailers share."""

    _account: _Account

    @property
    def list_id(self) -> int | str:
        """The list from which NewsMAN identifies the SMTP account."""
        return self._account.list_id

    @property
    def account_id(self) -> str | None:
        """The SMTP account the mailer sends through, or None for the one of the list."""
        return self._account.account_id

    def __repr__(self) -> str:
        return f"{type(self).__name__}(list_id={self.list_id!r}, account_id={self.account_id!r})"


class TransactionalMailer(_Mailer):
    """Sends transactional emails through the NewsMAN HTTP API.

        mailer = TransactionalMailer(newsman, list_id=1000)
        results = mailer.send(
            {
                "from": "shop@example.org",
                "to": "john@example.org",
                "subject": "Your order",
                "html": "<p>Thank you.</p>",
            }
        )

    The timeout and the retries are those of the client. For other ones give the mailer a copy
    of the client: ``TransactionalMailer(newsman.with_options(timeout=120), list_id=1000)``.

    :param newsman: The client the calls are made with
    :param list_id: The list from which NewsMAN identifies the SMTP account
    :param account_id: A specific SMTP account to send through, when the list has several (the
        ID shown with the SMTP settings in NewsMAN)
    :raises InvalidArgumentError: When the list is missing, or the client is not a
        :class:`~newsman.Newsman`
    """

    def __init__(
        self, newsman: Newsman, *, list_id: int | str, account_id: str | None = None
    ) -> None:
        if not isinstance(newsman, Newsman):
            raise InvalidArgumentError(
                "TransactionalMailer needs a Newsman client. For an AsyncNewsman client use "
                "AsyncTransactionalMailer."
            )
        self._newsman = newsman
        self._account = _Account(list_id, account_id)

    def send(self, email: EmailData) -> list[SendResult]:
        """Sends an email given as a dict.

            results = mailer.send(
                {
                    "from": {"email": "shop@example.org", "name": "My Shop"},
                    "to": ["john@example.org", {"email": "ana@example.org", "name": "Ana"}],
                    "subject": "Your order",
                    "html": "<p>Thank you.</p>",
                }
            )
            for result in results:
                result["email"], result["status"], result.get("send_id")

        An email that names a stored template ("template", "html_template", "text_template")
        goes through transactional.messageSendTemplate, any other through messageSend.

        :param email: The message, see :class:`EmailData`
        :returns: One result per recipient. "queued" means NewsMAN took the message, not that
            it was delivered: see :meth:`status_of`.
        :raises InvalidArgumentError: When the email is incomplete; nothing is sent
        :raises NewsmanError: When the call fails
        """
        return _flow.run(_send(self._account, email), self._newsman._handle)

    def send_raw(
        self, mime_message: str, recipients: Iterable[str | Address | Mapping[str, Any]]
    ) -> list[SendResult]:
        """Sends a message that is already MIME encoded (headers and body).

            mailer.send_raw(
                "From: shop@example.org\\r\\nSubject: Hello\\r\\n\\r\\nThank you",
                ["john@example.org"],
            )

        NewsMAN takes the recipients of a MIME message as plain addresses. With the
        {"email", "name"} form of the other send operations it answers "queued" and delivers
        nothing (seen on the real API), so dicts given here are reduced to their address.

        :param mime_message: The whole message as text: its headers, an empty line, its body
        :param recipients: Who gets it: addresses, or dicts with "email"
        :returns: One result per recipient
        :raises InvalidArgumentError: When there is no recipient, or one has no address; nothing
            is sent
        :raises NewsmanError: When the call fails
        """
        return _flow.run(_send_raw(self._account, mime_message, recipients), self._newsman._handle)

    def send_message(
        self,
        message: _MimeMessage[Any, Any],
        *,
        recipients: Iterable[str | Address | Mapping[str, Any]] | None = None,
    ) -> list[SendResult]:
        """Sends a message made with Python's own mail classes.

            from email.message import EmailMessage

            message = EmailMessage()
            message["From"] = "My Shop <shop@example.org>"
            message["To"] = "John <john@example.org>"
            message["Subject"] = "Your order"
            message.set_content("Thank you.")
            message.add_attachment(pdf_bytes, maintype="application", subtype="pdf",
                                   filename="invoice.pdf")

            mailer.send_message(message)

        The message goes to NewsMAN as MIME text, through transactional.messageSendRaw, as
        :meth:`send_raw` sends it. It is sent to the addresses in its To, Cc and Bcc headers.
        The Bcc header itself is left out of what is sent, so the other recipients do not see
        the hidden ones. The message given is not changed.

        :param message: An ``email.message.EmailMessage``, or a ``Message`` of the older classes
            (``email.mime``)
        :param recipients: Who gets it, in place of the addresses in the headers of the message
        :returns: One result per recipient
        :raises InvalidArgumentError: When the message has no recipient or cannot be written as
            MIME text; nothing is sent
        :raises NewsmanError: When the call fails
        """
        return _flow.run(_send_message(self._account, message, recipients), self._newsman._handle)

    def status_of(self, result: SendResult) -> SendStatus:
        """What became of a message for one recipient.

        Sent, viewed, bounced, rejected, or nothing known yet. The answer to a send says only
        "queued"; this reads the history.

            for result in mailer.send(email):
                status = mailer.status_of(result)

        NewsMAN writes the history a moment after the send (usually about a second),
        so a status asked at once is usually "pending".

        :param result: One item of what a send returned
        :raises InvalidArgumentError: When the result has no send id (the recipient was refused)
            or no address
        :raises NewsmanError: When a call fails
        """
        return _flow.run(_status_of(self._account, result), self._newsman._handle)

    def status(self, send_id: str, email: str) -> SendStatus:
        """The same as :meth:`status_of`, from a send id and the recipient's address.

        For a send made earlier:

            status = mailer.status("d28a6e4a-f0e7-11f1-b74a-f779be742060", "john@example.org")
            status.state  # "viewed"

        A message NewsMAN rejected is recorded without its send id. Such an entry is taken as
        this send's when it is for the same recipient and from the moment of the send, which is
        read from the send id (NewsMAN's ids carry their time). Two messages to one recipient
        within half a minute, both rejected, cannot be told apart.

        :param send_id: The id NewsMAN answered the send with
        :param email: The address of the recipient
        :raises InvalidArgumentError: When the send id or the address is empty
        :raises NewsmanError: When a call fails
        """
        return _flow.run(_status(self._account, send_id, email), self._newsman._handle)


class AsyncTransactionalMailer(_Mailer):
    """Sends transactional emails through the NewsMAN HTTP API, in async code.

        mailer = AsyncTransactionalMailer(newsman, list_id=1000)
        results = await mailer.send(
            {
                "from": "shop@example.org",
                "to": "john@example.org",
                "subject": "Your order",
                "html": "<p>Thank you.</p>",
            }
        )

    The same as :class:`TransactionalMailer`, with ``await`` before every call.

    :param newsman: The async client the calls are made with
    :param list_id: The list from which NewsMAN identifies the SMTP account
    :param account_id: A specific SMTP account to send through, when the list has several
    :raises InvalidArgumentError: When the list is missing, or the client is not an
        :class:`~newsman.AsyncNewsman`
    """

    def __init__(
        self, newsman: AsyncNewsman, *, list_id: int | str, account_id: str | None = None
    ) -> None:
        if not isinstance(newsman, AsyncNewsman):
            raise InvalidArgumentError(
                "AsyncTransactionalMailer needs an AsyncNewsman client. For a Newsman client use "
                "TransactionalMailer."
            )
        self._newsman = newsman
        self._account = _Account(list_id, account_id)

    async def send(self, email: EmailData) -> list[SendResult]:
        """Sends an email given as a dict. See :meth:`TransactionalMailer.send`.

        results = await mailer.send({"from": ..., "to": ..., "subject": ..., "html": ...})
        """
        return await _flow.arun(_send(self._account, email), self._newsman._handle)

    async def send_raw(
        self, mime_message: str, recipients: Iterable[str | Address | Mapping[str, Any]]
    ) -> list[SendResult]:
        """Sends a message that is already MIME encoded. See :meth:`TransactionalMailer.send_raw`.

        await mailer.send_raw("From: shop@example.org\\r\\n\\r\\nHello", ["john@example.org"])
        """
        return await _flow.arun(
            _send_raw(self._account, mime_message, recipients), self._newsman._handle
        )

    async def send_message(
        self,
        message: _MimeMessage[Any, Any],
        *,
        recipients: Iterable[str | Address | Mapping[str, Any]] | None = None,
    ) -> list[SendResult]:
        """Sends a message made with Python's own mail classes.

        See :meth:`TransactionalMailer.send_message`.

            await mailer.send_message(message)
        """
        return await _flow.arun(
            _send_message(self._account, message, recipients), self._newsman._handle
        )

    async def status_of(self, result: SendResult) -> SendStatus:
        """What became of a message for one recipient. See :meth:`TransactionalMailer.status_of`.

        status = await mailer.status_of(result)
        """
        return await _flow.arun(_status_of(self._account, result), self._newsman._handle)

    async def status(self, send_id: str, email: str) -> SendStatus:
        """The same from a send id and an address. See :meth:`TransactionalMailer.status`.

        status = await mailer.status(send_id, "john@example.org")
        """
        return await _flow.arun(_status(self._account, send_id, email), self._newsman._handle)
