"""A transactional email: what is built from it, how it is sent, and a file as an attachment."""

from __future__ import annotations

import copy
import email as python_email
import email.message
import email.policy
from base64 import b64decode, b64encode
from email.header import Header
from email.headerregistry import Address
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Any

import pytest

import newsman.email as newsman_email
from newsman import NOT_GIVEN, ApiError, InvalidArgumentError
from newsman.email import (
    MAX_CC,
    AsyncTransactionalMailer,
    EmailAddress,
    EmailData,
    TransactionalMailer,
    attachment_from_file,
    build_email,
    to_and_cc,
)
from newsman.testing import MockApi

from .helpers import Runner, last

BASE: dict[str, Any] = {
    "from": {"email": "shop@example.org", "name": "My Shop"},
    "to": {"email": "john@example.org", "name": "John", "params": {"order": "1042"}},
    "subject": "Your order {{order}}",
    "html": "<p>Thank you for order {{order}}.</p>",
}

NO_ADDRESS = "The email address is not valid."


def email_with(change: dict[str, Any] | None = None, without: tuple[str, ...] = ()) -> Any:
    """The base email with some keys changed and some left out."""
    changed = {**BASE, **(change or {})}

    return {key: value for key, value in changed.items() if key not in without}


def mailer_for(runner: Runner, **options: Any) -> Any:
    """The mailer of the runner's kind, on the runner's client."""
    kind: Any = AsyncTransactionalMailer if runner.kind == "async" else TransactionalMailer

    return kind(runner.newsman, **options)


def refusal(email: Any) -> str:
    """The message of the error build_email() raises for an email."""
    with pytest.raises(InvalidArgumentError) as caught:
        build_email(email)

    return caught.value.message


# -- building an email ---------------------------------------------------------------------------


def test_carries_none_of_the_extras_when_there_are_none() -> None:
    assert build_email(email_with()) == {
        "operation": "transactional.messageSend",
        "message": {
            "from_name": "My Shop",
            "from_email": "shop@example.org",
            "subject": "Your order {{order}}",
            "html": "<p>Thank you for order {{order}}.</p>",
        },
        "recipients": [{"email": "john@example.org", "name": "John", "params": {"order": "1042"}}],
        "params": None,
    }


def test_takes_addresses_as_plain_text_and_several_recipients() -> None:
    built = build_email(
        email_with(
            {
                "from": " shop@example.org ",
                "to": ["a@example.org", {"email": "b@example.org", "params": {}}],
                "text": "Thank you",
                "params": {"shop": "My Shop"},
            }
        )
    )

    assert built["message"]["from_name"] == ""
    assert built["message"]["from_email"] == "shop@example.org"
    assert built["message"]["text"] == "Thank you"
    assert built["recipients"] == [
        {"email": "a@example.org", "name": ""},
        {"email": "b@example.org", "name": ""},
    ]
    assert built["params"] == {"shop": "My Shop"}


def test_takes_the_recipients_as_a_tuple_too() -> None:
    built = build_email(email_with({"to": ("a@example.org", "b@example.org")}))

    assert [recipient["email"] for recipient in built["recipients"]] == [
        "a@example.org",
        "b@example.org",
    ]


def test_gives_attachments_images_headers_and_hidden_copies_the_shape_the_api_accepts() -> None:
    built = build_email(
        email_with(
            {
                "template_engine": "handlebars",
                "headers": {"X-Order": "1042"},
                "reply_to": {"email": "help@example.org", "name": "Help desk"},
                "cc": ["boss@example.org", {"email": "team@example.org", "name": "Team"}],
                "bcc": ["audit@example.org", "audit@example.org", "boss@example.org"],
                "attachments": [
                    {"name": "a.txt", "content": "héllo"},
                    {
                        "name": "b.bin",
                        "content": bytes([0, 255, 16]),
                        "content_type": "application/x-thing",
                    },
                    {"name": "c.bin", "content": bytearray([1, 2])},
                    {
                        "name": "d.pdf",
                        "base64": "JVBERi0x\nLjQ=",
                        "content_type": "application/pdf",
                    },
                ],
                "images": [
                    {
                        "cid": "logo",
                        "content": memoryview(bytes([137, 80, 78, 71])),
                        "content_type": "image/png",
                    }
                ],
            }
        )
    )

    assert built["message"] == {
        "from_name": "My Shop",
        "from_email": "shop@example.org",
        "subject": "Your order {{order}}",
        "html": "<p>Thank you for order {{order}}.</p>",
        "template_engine": "handlebars",
        "cc": [
            {"email": "boss@example.org", "name": ""},
            {"email": "team@example.org", "name": "Team"},
        ],
        "bcc": ["audit@example.org", "boss@example.org"],
        "replyto_email": "help@example.org",
        "replyto_name": "Help desk",
        "headers": [{"name": "X-Order", "value": "1042"}],
        "images": [
            {"name": "logo", "cid": "logo", "content_type": "image/png", "content": "iVBORw=="}
        ],
        "attachments": [
            {"name": "a.txt", "content_type": "application/octet-stream", "content": "aMOpbGxv"},
            {"name": "b.bin", "content_type": "application/x-thing", "content": "AP8Q"},
            {"name": "c.bin", "content_type": "application/octet-stream", "content": "AQI="},
            {"name": "d.pdf", "content_type": "application/pdf", "content": "JVBERi0xLjQ="},
        ],
    }
    # The order of the keys is the order they are sent in, the same as the other NewsMAN SDKs.
    assert list(built["message"]) == [
        "from_name",
        "from_email",
        "subject",
        "html",
        "template_engine",
        "cc",
        "bcc",
        "replyto_email",
        "replyto_name",
        "headers",
        "images",
        "attachments",
    ]
    assert list(built["message"]["images"][0]) == ["name", "cid", "content_type", "content"]
    assert list(built["message"]["attachments"][0]) == ["name", "content_type", "content"]


def test_encodes_a_large_attachment_whole() -> None:
    data = bytes(index % 251 for index in range(200_000))
    built = build_email(email_with({"attachments": [{"name": "big.bin", "content": data}]}))

    assert b64decode(built["message"]["attachments"][0]["content"]) == data


def test_uses_the_template_operation_for_a_stored_template() -> None:
    built = build_email(
        {
            "from": "shop@example.org",
            "to": "john@example.org",
            "subject": "Hello",
            "template": "welcome",
            "html_template": "welcome_html",
            "text_template": "welcome_text",
        }
    )

    assert built["operation"] == "transactional.messageSendTemplate"
    assert built["message"] == {
        "from_name": "",
        "from_email": "shop@example.org",
        "subject": "Hello",
        "template_id": "welcome",
        "html_template_id": "welcome_html",
        "text_template_id": "welcome_text",
    }


@pytest.mark.parametrize(
    ("change", "message"),
    [
        pytest.param({"from": None}, 'The email has no sender: set "from".', id="no sender"),
        pytest.param({"subject": ""}, 'The email has no subject: set "subject".', id="no subject"),
        pytest.param({"to": []}, 'The email has no recipient: set "to".', id="no recipient"),
        pytest.param(
            {"html": None},
            'The email has no body: set "html", "text" or "template".',
            id="no body",
        ),
        pytest.param(
            {"template": "welcome"},
            "The email has both a stored template and a body: keep one.",
            id="a stored template and a body",
        ),
        pytest.param({"from": "shop"}, NO_ADDRESS, id="a sender that is not an address"),
        pytest.param({"to": "john@example"}, NO_ADDRESS, id="a recipient that is not an address"),
        pytest.param({"to": "a@example.org, b@example.org"}, NO_ADDRESS, id="two addresses in one"),
        pytest.param({"bcc": ["nobody"]}, NO_ADDRESS, id="a hidden copy that is not an address"),
        pytest.param({"reply_to": "x"}, NO_ADDRESS, id="a reply address that is not an address"),
        pytest.param(
            {"cc": "a@example.org, b@example.org"}, NO_ADDRESS, id="a Cc that is not an address"
        ),
        pytest.param(
            {"cc": [{"email": "a@example.org", "name": "A\nBcc: x@y.ro"}]},
            "The Cc name must be a single line.",
            id="a line break in a Cc name",
        ),
        pytest.param(
            {"reply_to": {"email": "a@example.org", "name": "A\nB"}},
            "The reply-to name must be a single line.",
            id="a line break in the reply-to name",
        ),
        pytest.param(
            {"subject": "Hi\r\nBcc: evil@example.org"},
            "The subject must be a single line.",
            id="a subject with a line break",
        ),
        pytest.param(
            {"from": {"email": "a@example.org", "name": "A\nB"}},
            "The sender name must be a single line.",
            id="a sender name with a line break",
        ),
        pytest.param(
            {"to": {"email": "a@example.org", "name": "A\rB"}},
            "The recipient name must be a single line.",
            id="a recipient name with a line break",
        ),
        pytest.param(
            {"headers": {"X-A": "a\nb"}},
            "The header value must be a single line.",
            id="a header value with a line break",
        ),
        pytest.param(
            {"headers": {"X-A: b": "a"}},
            "The header name is not valid.",
            id="a header name with a colon",
        ),
        pytest.param(
            {"attachments": [{"name": " ", "content": "x"}]},
            "The file needs a name.",
            id="a file without a name",
        ),
        pytest.param(
            {"attachments": [{"name": "a\nb", "content": "x"}]},
            "The file name must be a single line.",
            id="a file name with a line break",
        ),
        pytest.param(
            {"attachments": [{"name": "a.txt"}]},
            "The file a.txt has no content.",
            id="a file without content",
        ),
        pytest.param(
            {"attachments": [{"name": "a.txt", "base64": "a b*c"}]},
            "The file a.txt is not valid base64.",
            id="a file with broken base64",
        ),
        pytest.param(
            {"images": [{"cid": "my logo", "content": "x", "content_type": "image/png"}]},
            "The content id of an image may hold letters, digits, dots, dashes and underscores "
            "only.",
            id="an image id that could not be referred to",
        ),
    ],
)
def test_refuses(change: dict[str, Any], message: str) -> None:
    assert refusal(email_with(change)) == message


def test_refuses_an_email_that_is_not_a_dict() -> None:
    assert refusal(None) == "The email must be a dict."
    assert refusal("hello") == "The email must be a dict."
    assert refusal([]) == "The email must be a dict."
    assert refusal(email.message.EmailMessage()) == (
        "The email must be a dict. For an email.message.EmailMessage of Python use send_message()."
    )


# -- building an email: what Python adds ---------------------------------------------------------


@pytest.mark.parametrize(
    ("key", "message"),
    [
        ("from", 'The email has no sender: set "from".'),
        ("subject", 'The email has no subject: set "subject".'),
        ("to", 'The email has no recipient: set "to".'),
        ("html", 'The email has no body: set "html", "text" or "template".'),
    ],
)
def test_refuses_an_email_with_a_needed_key_left_out(key: str, message: str) -> None:
    assert refusal(email_with(without=(key,))) == message
    assert refusal(email_with({key: NOT_GIVEN})) == message


def test_takes_a_key_that_is_none_or_not_given_as_left_out() -> None:
    nothing = {
        "text": None,
        "template": None,
        "html_template": NOT_GIVEN,
        "text_template": None,
        "template_engine": None,
        "params": None,
        "headers": None,
        "reply_to": NOT_GIVEN,
        "bcc": None,
        "attachments": None,
        "images": NOT_GIVEN,
        "from": {"email": "shop@example.org", "name": None},
        "to": {"email": "john@example.org", "name": None, "params": None},
    }

    built = build_email(email_with(nothing))

    assert built == {
        "operation": "transactional.messageSend",
        "message": {
            "from_name": "",
            "from_email": "shop@example.org",
            "subject": "Your order {{order}}",
            "html": "<p>Thank you for order {{order}}.</p>",
        },
        "recipients": [{"email": "john@example.org", "name": ""}],
        "params": None,
    }


def test_takes_the_address_objects_of_python() -> None:
    built = build_email(
        email_with(
            {
                "from": Address("My Shop", "shop", "example.org"),
                "to": [Address("John", "john", "example.org"), Address("", "ana", "example.org")],
                "reply_to": Address("Help", "help", "example.org"),
                "bcc": Address("Audit", "audit", "example.org"),
            }
        )
    )

    assert built["message"]["from_name"] == "My Shop"
    assert built["message"]["from_email"] == "shop@example.org"
    assert built["message"]["bcc"] == ["audit@example.org"]
    assert built["message"]["replyto_email"] == "help@example.org"
    assert built["message"]["replyto_name"] == "Help"
    assert "headers" not in built["message"]
    assert built["recipients"] == [
        {"email": "john@example.org", "name": "John"},
        {"email": "ana@example.org", "name": ""},
    ]


def test_takes_one_hidden_copy_as_plain_text() -> None:
    assert build_email(email_with({"bcc": " audit@example.org "}))["message"]["bcc"] == [
        "audit@example.org"
    ]
    assert "bcc" not in build_email(email_with({"bcc": []}))["message"]


def test_takes_base64_as_the_bytes_python_makes() -> None:
    built = build_email(
        email_with({"attachments": [{"name": "a.pdf", "base64": b64encode(b"%PDF-1.4")}]})
    )

    assert built["message"]["attachments"][0]["content"] == "JVBERi0xLjQ="
    assert (
        refusal(email_with({"attachments": [{"name": "a.pdf", "base64": b"\xff\xfe"}]}))
        == "The file a.pdf is not valid base64."
    )


def test_takes_an_empty_file() -> None:
    built = build_email(
        email_with(
            {"attachments": [{"name": "a.txt", "content": b""}, {"name": "b.txt", "base64": ""}]}
        )
    )

    assert [file["content"] for file in built["message"]["attachments"]] == ["", ""]


def test_names_an_image_after_its_id_unless_it_has_a_name() -> None:
    image = {"cid": "logo", "base64": "iVBORw==", "content_type": "image/png"}
    built = build_email(email_with({"images": [image, {**image, "name": "logo.png"}]}))

    assert [entry["name"] for entry in built["message"]["images"]] == ["logo", "logo.png"]
    assert build_email(email_with({"images": [{"cid": "l", "content": b"x"}]}))["message"][
        "images"
    ] == [{"name": "l", "cid": "l", "content_type": "application/octet-stream", "content": "eA=="}]


def test_writes_a_header_value_that_is_a_number_as_the_other_sdks_do() -> None:
    built = build_email(
        email_with({"headers": {"X-Order": 1042, "X-Rate": 1.0, "X-Half": 0.5, "X-Gift": True}})
    )

    assert built["message"]["headers"] == [
        {"name": "X-Order", "value": "1042"},
        {"name": "X-Rate", "value": "1"},
        {"name": "X-Half", "value": "0.5"},
        {"name": "X-Gift", "value": "true"},
    ]


def test_the_reply_address_replaces_a_reply_to_header_given_by_hand() -> None:
    built = build_email(
        email_with(
            {"headers": {"Reply-To": "old@example.org", "X-A": "1"}, "reply_to": "new@example.org"}
        )
    )

    assert built["message"]["headers"] == [{"name": "X-A", "value": "1"}]
    assert built["message"]["replyto_email"] == "new@example.org"


def test_sends_one_cc_entry_per_address_with_the_last_name() -> None:
    built = build_email(
        email_with(
            {
                "cc": [
                    {"email": "boss@example.org", "name": "The Boss"},
                    "team@example.org",
                    {"email": "BOSS@example.org", "name": "Boss again"},
                ],
                "reply_to": "help@example.org",
            }
        )
    )

    assert built["message"]["cc"] == [
        {"email": "BOSS@example.org", "name": "Boss again"},
        {"email": "team@example.org", "name": ""},
    ]
    assert built["message"]["replyto_email"] == "help@example.org"
    assert "replyto_name" not in built["message"]


def test_takes_at_most_fifty_people_in_cc() -> None:
    cc = [f"cc{i}@example.org" for i in range(MAX_CC)]

    build_email(email_with({"cc": [*cc, "cc0@example.org"]}))
    assert refusal(email_with({"cc": [*cc, "one-more@example.org"]})) == (
        "An email may have at most 50 people in Cc."
    )


def test_to_and_cc_makes_a_real_cc_with_one_recipient_only() -> None:
    boss: EmailAddress = {"email": "boss@example.org", "name": "Boss"}

    assert to_and_cc(["ana@example.org"], [boss]) == {"to": ["ana@example.org"], "cc": [boss]}
    assert to_and_cc(["ana@example.org", "dan@example.org"], ["boss@example.org"]) == {
        "to": ["ana@example.org", "dan@example.org", "boss@example.org"]
    }
    assert to_and_cc([], ["boss@example.org"]) == {"to": ["boss@example.org"]}
    assert to_and_cc(["ana@example.org"]) == {"to": ["ana@example.org"]}


def test_trims_an_address_as_the_other_sdks_do() -> None:
    # A file exported from a spreadsheet often starts with the byte order mark.
    built = build_email(email_with({"to": "\ufeff john@example.org\u00a0\r\n"}))

    assert built["recipients"][0]["email"] == "john@example.org"


@pytest.mark.parametrize(
    "address",
    [
        "john@exam ple.org",
        "john@example.org\nBcc: evil@example.org",
        "jo\rhn@example.org",
        "john\t@example.org",
        "john@example.org\x00",
        "jo\x07hn@example.org",
        "john@example.org\x1f",
        "john@example\x7f.org",
        "john@example.org\x85",
        "jo\u2028hn@example.org",
        "John <john@example.org>",
        '"john"@example.org',
        "john@@example.org",
        "john@example.org;ana@example.org",
        "",
        "   ",
        "@example.org",
        "john@.org",
        "john@example.",
    ],
)
def test_refuses_an_address_with_white_space_a_control_character_or_a_second_address(
    address: str,
) -> None:
    for change in (
        {"from": address},
        {"from": {"email": address}},
        {"to": address},
        {"to": [{"email": address}]},
        {"bcc": address},
        {"reply_to": address},
    ):
        assert refusal(email_with(change)) in (NO_ADDRESS, 'The email has no sender: set "from".')


@pytest.mark.parametrize("address", [None, 5, 5.5, True, b"john@example.org", ["a@example.org"]])
def test_refuses_an_address_that_is_not_text(address: object) -> None:
    assert refusal(email_with({"to": [{"email": address}]})) == NO_ADDRESS
    assert refusal(email_with({"reply_to": address or 5})) == NO_ADDRESS
    assert refusal(email_with({"to": [address]})) == NO_ADDRESS


def test_does_not_let_a_line_break_at_the_end_through() -> None:
    """In Python "$" also matches before a line break at the end; nothing here relies on it."""
    assert refusal(email_with({"headers": {"X-A\n": "a"}})) == "The header name is not valid."
    assert refusal(email_with({"headers": {"X-A": "a\n"}})) == (
        "The header value must be a single line."
    )
    assert refusal(email_with({"subject": "Hello\n"})) == "The subject must be a single line."
    assert refusal(email_with({"from": {"email": "a@example.org", "name": "A\n"}})) == (
        "The sender name must be a single line."
    )
    assert refusal(email_with({"to": {"email": "a@example.org", "name": "A\n"}})) == (
        "The recipient name must be a single line."
    )
    assert refusal(email_with({"images": [{"cid": "logo\n", "content": b"x"}]})).startswith(
        "The content id of an image"
    )
    assert refusal(email_with({"attachments": [{"name": "a.txt\n", "content": b"x"}]})) == (
        "The file name must be a single line."
    )
    assert refusal(
        email_with({"attachments": [{"name": "a", "content": b"x", "content_type": "text/x\n"}]})
    ) == ("The content type must be a single line.")
    assert refusal(email_with({"attachments": [{"name": "a", "base64": "AAAA=\n=\n="}]})) == (
        "The file a is not valid base64."
    )


@pytest.mark.parametrize("character", ["\r", "\n", "\0"])
def test_refuses_a_line_break_or_a_null_character_anywhere_in_a_line(character: str) -> None:
    value = f"a{character}b"

    assert refusal(email_with({"subject": value})) == "The subject must be a single line."
    assert refusal(email_with({"headers": {"X-A": value}})) == (
        "The header value must be a single line."
    )
    assert refusal(email_with({"headers": {f"X{character}A": "a"}})) == (
        "The header name is not valid."
    )


@pytest.mark.parametrize("name", ["", "X A", "X-Ä", "X\tA", "X:A", "(X)", 5])
def test_refuses_a_header_name_that_is_not_a_token(name: object) -> None:
    assert refusal(email_with({"headers": {name: "a"}})) == "The header name is not valid."


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"headers": [("X-A", "1")]}, "The headers must be a dict of header name => value."),
        ({"headers": {"X-A": None}}, "The header value must be a single line."),
        ({"headers": {"X-A": ["a"]}}, "The header value must be a single line."),
        ({"params": ["a"]}, "The params of the email must be a dict of name => value."),
        (
            {"to": {"email": "a@example.org", "params": "a"}},
            "The params of a recipient must be a dict of name => value.",
        ),
        ({"attachments": {"name": "a.txt", "content": "x"}}, '"attachments" must be a list.'),
        ({"attachments": ["a.txt"]}, "An attachment must be a dict."),
        ({"images": "logo.png"}, '"images" must be a list.'),
        ({"images": [b"x"]}, "An image must be a dict."),
        ({"images": [{"cid": 5, "content": b"x"}]}, "The content id of an image may hold"),
        ({"attachments": [{"name": 5, "content": "x"}]}, "The file needs a name."),
        (
            {"attachments": [{"name": "a.txt", "content": 5}]},
            "The content of the file a.txt must be bytes or a text.",
        ),
        (
            {"attachments": [{"name": "a.txt", "content": "\ud800"}]},
            "The content of the file a.txt is not valid Unicode text.",
        ),
        (
            {"attachments": [{"name": "a.txt", "content": "x", "content_type": 5}]},
            "The content type must be a single line.",
        ),
        ({"from": {"email": "a@example.org", "name": 5}}, "The sender name must be a single line."),
        ({"subject": 5}, "The subject must be a single line."),
        ({"from": 5}, 'The email has no sender: set "from".'),
        ({"from": {"name": "Shop"}}, 'The email has no sender: set "from".'),
        ({"from": {"email": ""}}, 'The email has no sender: set "from".'),
    ],
)
def test_refuses_a_value_of_the_wrong_kind(change: dict[str, Any], message: str) -> None:
    assert refusal(email_with(change)).startswith(message)


def test_does_not_change_the_email_given() -> None:
    given = email_with(
        {
            "headers": {"X-Order": "1042"},
            "reply_to": "help@example.org",
            "bcc": ["audit@example.org"],
            "attachments": [{"name": "a.txt", "content": b"x"}],
            "images": [{"cid": "logo", "content": b"x", "content_type": "image/png"}],
        }
    )
    before = copy.deepcopy(given)

    build_email(given)

    assert given == before


def test_an_email_written_with_its_type_is_accepted() -> None:
    typed: EmailData = {
        "from": {"email": "shop@example.org", "name": "My Shop"},
        "to": ["john@example.org", {"email": "ana@example.org", "params": {"order": "7"}}],
        "subject": "Hello",
        "text": "Thank you",
        "reply_to": "help@example.org",
        "attachments": [{"name": "a.txt", "content": b"x"}],
    }

    assert build_email(typed)["operation"] == "transactional.messageSend"


def test_the_module_does_not_hide_the_email_package_of_python() -> None:
    assert python_email.__name__ == "email"
    assert python_email is not newsman_email
    assert Path(python_email.__file__ or "").parent != Path(newsman_email.__file__ or "").parent
    # What the module itself took from Python's package.
    taken = vars(newsman_email)
    assert taken["_MimeMessage"] is python_email.message.Message
    assert taken["Address"] is Address
    assert "email" not in taken


# -- sending a transactional email ---------------------------------------------------------------


def test_posts_the_message_with_the_list_id_and_gives_one_result_per_recipient(
    runner: Runner,
) -> None:
    answer = [
        {
            "email": "john@example.org",
            "status": "queued",
            "send_id": "d28a6e4a-f0e7-11f1-b74a-f779be742060",
        },
        {"email": "bad@example.org", "status": "rejected", "reason": "blacklisted"},
    ]
    runner.api.reply(answer)
    mailer = mailer_for(runner, list_id=1000)

    results = runner.run(lambda _: mailer.send(email_with({"to": [BASE["to"], "bad@example.org"]})))

    request = last(runner.api)
    assert request.operation == "transactional.messageSend"
    assert request.method == "POST"
    assert request.params == {
        "list_id": 1000,
        "message": build_email(email_with())["message"],
        "recipients": [
            {"email": "john@example.org", "name": "John", "params": {"order": "1042"}},
            {"email": "bad@example.org", "name": ""},
        ],
        "params": None,
    }
    assert list(request.params) == ["list_id", "message", "recipients", "params"]
    assert results == answer


def test_sends_the_account_id_when_the_mailer_has_one_and_uses_the_template_operation(
    runner: Runner,
) -> None:
    runner.api.reply([])
    mailer = mailer_for(runner, list_id="1000", account_id="acc1")

    runner.run(
        lambda _: mailer.send(
            {
                "from": "shop@example.org",
                "to": "john@example.org",
                "subject": "Hello",
                "template": "welcome",
            }
        )
    )

    request = last(runner.api)
    assert request.operation == "transactional.messageSendTemplate"
    assert request.params["list_id"] == "1000"
    assert request.params["account_id"] == "acc1"
    assert request.params["params"] is None
    assert list(request.params) == ["list_id", "message", "recipients", "params", "account_id"]


def test_sends_the_same_body_as_the_other_sdks_for_the_same_email(runner: Runner) -> None:
    """The body below is what the Node.js SDK sends for this email, byte for byte."""
    runner.api.reply([])
    mailer = mailer_for(runner, list_id="1000", account_id="acc1")

    runner.run(
        lambda _: mailer.send(
            {
                "from": " shop@example.org ",
                "to": [
                    "a@example.org",
                    {"email": "  c@example.org\n", "name": "Țărână 日本", "params": {"n": 1}},
                ],
                "subject": 'Șubiect cu "ghilimele" / tab\taici <b>',
                "html": "<p>é</p>",
                "text": "Thank you\r\nline two",
                "template_engine": "handlebars",
                "params": {"shop": "My Shop"},
                "headers": {"X-Order": "1042", "X-Num": 7},
                "reply_to": {"email": " help@example.org ", "name": "Help"},
                "cc": ["boss@example.org"],
                "bcc": ["audit@example.org", "audit@example.org"],
                "attachments": [{"name": "a.txt", "content": "héllo"}],
                "images": [{"cid": "logo", "content": b"\x89PNG", "content_type": "image/png"}],
            }
        )
    )

    assert last(runner.api).body == (
        '{"list_id":"1000","message":{"from_name":"","from_email":"shop@example.org",'
        '"subject":"Șubiect cu \\"ghilimele\\" / tab\\taici <b>","html":"<p>é</p>",'
        '"text":"Thank you\\r\\nline two","template_engine":"handlebars",'
        '"cc":[{"email":"boss@example.org","name":""}],"bcc":["audit@example.org"],'
        '"replyto_email":"help@example.org","replyto_name":"Help",'
        '"headers":[{"name":"X-Order","value":"1042"},{"name":"X-Num","value":"7"}],'
        '"images":[{"name":"logo","cid":"logo","content_type":"image/png","content":"iVBORw=="}],'
        '"attachments":[{"name":"a.txt","content_type":"application/octet-stream",'
        '"content":"aMOpbGxv"}]},"recipients":[{"email":"a@example.org","name":""},'
        '{"email":"c@example.org","name":"Țărână 日本","params":{"n":1}}],'
        '"params":{"shop":"My Shop"},"account_id":"acc1"}'
    )


def test_refuses_an_incomplete_email_and_sends_nothing(runner: Runner) -> None:
    mailer = mailer_for(runner, list_id=1000)

    error = runner.raises(lambda _: mailer.send(email_with({"subject": ""})))

    assert isinstance(error, InvalidArgumentError)
    assert runner.api.requests == []


def test_needs_a_list(runner: Runner) -> None:
    for missing in ("", None, NOT_GIVEN, True, 1.5):
        with pytest.raises(InvalidArgumentError) as caught:
            mailer_for(runner, list_id=missing)
        assert caught.value.message == (
            "The mailer needs the list that owns the SMTP account: list_id."
        )

    assert mailer_for(runner, list_id=0).list_id == 0


def test_needs_the_client_of_its_kind() -> None:
    api = MockApi()

    with pytest.raises(InvalidArgumentError, match="use AsyncTransactionalMailer"):
        TransactionalMailer(api.async_client(), list_id=1)  # type: ignore[arg-type]
    with pytest.raises(InvalidArgumentError, match="use TransactionalMailer"):
        AsyncTransactionalMailer(api.client(), list_id=1)  # type: ignore[arg-type]
    with pytest.raises(InvalidArgumentError):
        TransactionalMailer("1-testkey", list_id=1)  # type: ignore[arg-type]


def test_says_what_it_sends_through_and_never_shows_the_key(runner: Runner) -> None:
    mailer = mailer_for(runner, list_id=1000, account_id="acc1")
    plain = mailer_for(runner, list_id="7", account_id=NOT_GIVEN)

    assert (mailer.list_id, mailer.account_id) == (1000, "acc1")
    assert (plain.list_id, plain.account_id) == ("7", None)
    assert repr(mailer) == f"{type(mailer).__name__}(list_id=1000, account_id='acc1')"
    assert "testkey" not in repr(mailer)


def test_gives_no_result_for_an_answer_that_is_not_a_list_of_results(runner: Runner) -> None:
    mailer = mailer_for(runner, list_id=1000)
    runner.api.reply({"status": "queued"})
    runner.api.reply([{"email": "a@example.org", "status": "queued"}, "queued", None, 5])

    assert runner.run(lambda _: mailer.send(email_with())) == []
    assert runner.run(lambda _: mailer.send(email_with())) == [
        {"email": "a@example.org", "status": "queued"}
    ]


def test_hands_over_the_error_of_the_api_and_does_not_send_again(runner: Runner) -> None:
    runner.api.reply_error(17003, "Could not find the SMTP account")
    mailer = mailer_for(runner, list_id=1000)

    error = runner.raises(lambda _: mailer.send(email_with()))

    assert isinstance(error, ApiError)
    assert (error.code, error.operation) == (17003, "transactional.messageSend")
    assert len(runner.api.requests) == 1


def test_sends_a_mime_message_to_plain_addresses(runner: Runner) -> None:
    runner.api.reply([{"email": "john@example.org", "status": "queued", "send_id": "x"}])
    mailer = mailer_for(runner, list_id=1000, account_id="acc1")

    results = runner.run(
        lambda _: mailer.send_raw(
            "From: a@example.org\r\n\r\nHello",
            [
                " john@example.org ",
                {"email": "ana@example.org"},
                Address("Bob", "bob", "example.org"),
            ],
        )
    )

    request = last(runner.api)
    assert request.operation == "transactional.messageSendRaw"
    assert request.params == {
        "list_id": 1000,
        "mime_message": "From: a@example.org\r\n\r\nHello",
        "recipients": ["john@example.org", "ana@example.org", "bob@example.org"],
        "account_id": "acc1",
    }
    assert list(request.params) == ["list_id", "mime_message", "recipients", "account_id"]
    assert len(results) == 1


def test_sends_a_mime_message_to_one_address_given_alone(runner: Runner) -> None:
    runner.api.reply([])
    mailer = mailer_for(runner, list_id=1000)

    runner.run(lambda _: mailer.send_raw("From: a@example.org\r\n\r\nHello", "john@example.org"))

    assert last(runner.api).params["recipients"] == ["john@example.org"]


def test_refuses_a_mime_message_without_a_usable_recipient_before_any_call(
    runner: Runner,
) -> None:
    mailer = mailer_for(runner, list_id=1000)

    none = runner.raises(lambda _: mailer.send_raw("x", []))
    blank = runner.raises(lambda _: mailer.send_raw("x", ["a@example.org", {"email": " "}]))
    other = runner.raises(lambda _: mailer.send_raw("x", ["a@example.org", 5]))
    nothing = runner.raises(lambda _: mailer.send_raw("x", None))

    assert isinstance(none, InvalidArgumentError)
    assert none.message == "The message has no recipient."
    assert isinstance(blank, InvalidArgumentError)
    assert blank.message == "A recipient of the message has no email address."
    assert isinstance(other, InvalidArgumentError)
    assert isinstance(nothing, InvalidArgumentError)
    assert runner.api.requests == []


def test_refuses_a_mime_message_that_is_not_text(runner: Runner) -> None:
    mailer = mailer_for(runner, list_id=1000)

    error = runner.raises(lambda _: mailer.send_raw(b"From: a@example.org", ["a@example.org"]))

    assert isinstance(error, InvalidArgumentError)
    assert "send_message()" in error.message
    assert runner.api.requests == []


# -- sending a message made with Python's own mail classes ---------------------------------------


def python_message() -> email.message.EmailMessage:
    """A message in several parts, with an attachment and names that are not ASCII."""
    message = email.message.EmailMessage()
    message["From"] = Address("Mărioara Shop", "shop", "example.org")
    message["To"] = [
        Address("Ștefan Țăran", "john", "example.org"),
        Address("", "ana", "example.org"),
    ]
    message["Cc"] = "Bob <bob@example.org>"
    message["Bcc"] = "Hidden Ünï <audit@example.org>, boss@example.org"
    message["Subject"] = "Comanda ta \u2013 é ș ț 日本"
    message.set_content("Mulțumim.\nA doua linie.")
    message.add_alternative("<p>Mulțumim.</p>", subtype="html")
    message.add_attachment(
        bytes(range(256)), maintype="application", subtype="octet-stream", filename="fișier.bin"
    )

    return message


def read_back(mime_message: str) -> email.message.EmailMessage:
    """The MIME text read the way a mail program reads it."""
    return python_email.message_from_string(mime_message, policy=email.policy.default)


def test_sends_a_python_message_as_mime_text_to_the_addresses_in_its_headers(
    runner: Runner,
) -> None:
    runner.api.reply([{"email": "john@example.org", "status": "queued", "send_id": "x"}])
    mailer = mailer_for(runner, list_id=1000, account_id="acc1")

    results = runner.run(lambda _: mailer.send_message(python_message()))

    request = last(runner.api)
    assert request.operation == "transactional.messageSendRaw"
    assert request.method == "POST"
    assert list(request.params) == ["list_id", "mime_message", "recipients", "account_id"]
    assert request.params["list_id"] == 1000
    assert request.params["account_id"] == "acc1"
    # Plain addresses: with the {"email", "name"} form NewsMAN delivers nothing.
    assert request.params["recipients"] == [
        "john@example.org",
        "ana@example.org",
        "bob@example.org",
        "audit@example.org",
        "boss@example.org",
    ]
    assert results == [{"email": "john@example.org", "status": "queued", "send_id": "x"}]

    mime_message = request.params["mime_message"]
    assert isinstance(mime_message, str)
    assert mime_message.isascii()
    assert mime_message.count("\n") == mime_message.count("\r\n") > 10
    assert "\r\n\r\n" in mime_message

    received = read_back(mime_message)
    assert received["Subject"] == "Comanda ta \u2013 é ș ț 日本"
    assert str(received["From"]) == "Mărioara Shop <shop@example.org>"
    assert str(received["To"]) == "Ștefan Țăran <john@example.org>, ana@example.org"
    assert str(received["Cc"]) == "Bob <bob@example.org>"
    assert received.get_content_type() == "multipart/mixed"
    body = received.get_body(("plain",))
    assert body is not None
    assert body.get_content() == "Mulțumim.\nA doua linie.\n"
    html = received.get_body(("html",))
    assert html is not None
    assert html.get_content() == "<p>Mulțumim.</p>\n"
    attachments = list(received.iter_attachments())
    assert len(attachments) == 1
    assert attachments[0].get_filename() == "fișier.bin"
    assert attachments[0].get_content() == bytes(range(256))


def test_leaves_the_hidden_recipients_out_of_the_text_and_still_sends_to_them(
    runner: Runner,
) -> None:
    runner.api.reply([])
    mailer = mailer_for(runner, list_id=1000)
    message = email.message.EmailMessage()
    message["From"] = "shop@example.org"
    message["To"] = "john@example.org"
    message["Bcc"] = "Audit <audit@example.org>"
    message["Resent-Bcc"] = "old@example.org"
    message["Subject"] = "Hello"
    message.set_content("Thank you.")

    runner.run(lambda _: mailer.send_message(message))

    params = last(runner.api).params
    assert params["recipients"] == ["john@example.org", "audit@example.org"]
    assert "audit@example.org" not in params["mime_message"]
    assert "old@example.org" not in params["mime_message"]
    assert "bcc" not in params["mime_message"].lower()
    received = read_back(params["mime_message"])
    assert received["Bcc"] is None
    assert received["Resent-Bcc"] is None
    assert received["To"] == "john@example.org"
    assert params["mime_message"] == (
        "From: shop@example.org\r\n"
        "To: john@example.org\r\n"
        "Subject: Hello\r\n"
        'Content-Type: text/plain; charset="utf-8"\r\n'
        "Content-Transfer-Encoding: 7bit\r\n"
        "MIME-Version: 1.0\r\n"
        "\r\n"
        "Thank you.\r\n"
    )


def test_sends_to_the_recipients_given_in_place_of_those_of_the_message(runner: Runner) -> None:
    runner.api.reply([])
    mailer = mailer_for(runner, list_id=1000)

    runner.run(
        lambda _: mailer.send_message(
            python_message(), recipients=[" only@example.org ", {"email": "other@example.org"}]
        )
    )

    params = last(runner.api).params
    assert params["recipients"] == ["only@example.org", "other@example.org"]
    # The headers of the message stay as they were written, except the hidden recipients.
    received = read_back(params["mime_message"])
    assert str(received["Cc"]) == "Bob <bob@example.org>"
    assert received["Bcc"] is None
    assert "audit@example.org" not in params["mime_message"]


def test_names_each_recipient_of_a_python_message_once(runner: Runner) -> None:
    runner.api.reply([])
    mailer = mailer_for(runner, list_id=1000)
    message = email.message.EmailMessage()
    message["From"] = "shop@example.org"
    message["To"] = "John <john@example.org>, ana@example.org"
    message["Cc"] = "john@example.org"
    message["Bcc"] = "ana@example.org, audit@example.org"
    message.set_content("Thank you.")

    runner.run(lambda _: mailer.send_message(message))

    assert last(runner.api).params["recipients"] == [
        "john@example.org",
        "ana@example.org",
        "audit@example.org",
    ]


def test_refuses_a_python_message_without_any_recipient(runner: Runner) -> None:
    mailer = mailer_for(runner, list_id=1000)
    message = email.message.EmailMessage()
    message["From"] = "shop@example.org"
    message["Subject"] = "Hello"
    message.set_content("Thank you.")
    group = email.message.EmailMessage()
    group["To"] = "undisclosed-recipients:;"
    group.set_content("Thank you.")

    error = runner.raises(lambda _: mailer.send_message(message))
    empty = runner.raises(lambda _: mailer.send_message(message, recipients=[]))
    nobody = runner.raises(lambda _: mailer.send_message(group))

    assert isinstance(error, InvalidArgumentError)
    assert error.message == (
        "The message has no recipient: set its To, Cc or Bcc header, or pass recipients."
    )
    assert isinstance(empty, InvalidArgumentError)
    assert empty.message == "The message has no recipient."
    assert isinstance(nobody, InvalidArgumentError)
    assert runner.api.requests == []


def test_does_not_change_the_python_message_given(runner: Runner) -> None:
    runner.api.reply([])
    mailer = mailer_for(runner, list_id=1000)
    message = python_message()
    headers = message.items()
    parts = [(part.items(), part.get_payload()) for part in message.walk()]

    runner.run(lambda _: mailer.send_message(message))

    assert str(message["Bcc"]) == "Hidden Ünï <audit@example.org>, boss@example.org"
    assert message.items() == headers
    assert [(part.items(), part.get_payload()) for part in message.walk()] == parts
    # Writing a message in several parts chooses the line that separates them: not on this one.
    assert message.get_boundary() is None
    assert message.policy is email.policy.default
    assert "audit@example.org" not in last(runner.api).params["mime_message"]


def test_sends_a_message_of_the_older_python_classes(runner: Runner) -> None:
    runner.api.reply([])
    mailer = mailer_for(runner, list_id=1000)
    message: Any = MIMEMultipart()
    message["From"] = "shop@example.org"
    message["To"] = "John <john@example.org>"
    message["Bcc"] = "a@example.org, b@example.org"
    message["Subject"] = Header("Salut, Ștefan", "utf-8")
    message.attach(MIMEText("Mulțumim.", "plain", "utf-8"))

    runner.run(lambda _: mailer.send_message(message))

    params = last(runner.api).params
    assert params["recipients"] == ["john@example.org", "a@example.org", "b@example.org"]
    assert params["mime_message"].isascii()
    assert params["mime_message"].count("\n") == params["mime_message"].count("\r\n")
    received = read_back(params["mime_message"])
    assert received["Subject"] == "Salut, Ștefan"
    assert received["Bcc"] is None
    body = received.get_body(("plain",))
    assert body is not None
    assert body.get_content() == "Mulțumim."
    assert message["Bcc"] == "a@example.org, b@example.org"


def test_sends_text_that_is_not_ascii_encoded_whatever_the_message_asks_for(
    runner: Runner,
) -> None:
    runner.api.reply([])
    mailer = mailer_for(runner, list_id=1000)
    message = email.message.EmailMessage(policy=email.policy.SMTPUTF8)
    message["From"] = "shop@example.org"
    message["To"] = "john@example.org"
    message["Subject"] = "Mulțumim"
    message.set_content("Mulțumim.", cte="8bit")

    runner.run(lambda _: mailer.send_message(message))

    mime_message = last(runner.api).params["mime_message"]
    assert mime_message.isascii()
    received = read_back(mime_message)
    assert received["Subject"] == "Mulțumim"
    assert received.get_content() == "Mulțumim.\n"


def test_refuses_a_python_message_that_cannot_be_written_as_text(runner: Runner) -> None:
    mailer = mailer_for(runner, list_id=1000)
    raw = email.message.Message()
    raw["To"] = "john@example.org"
    raw.set_payload("héllo")
    injected = email.message.Message()
    injected["To"] = "john@example.org"
    injected["Subject"] = "Hello\nBcc: evil@example.org"
    injected.set_payload("Hello")

    error = runner.raises(lambda _: mailer.send_message(raw))
    refused = runner.raises(lambda _: mailer.send_message(injected))

    assert isinstance(error, InvalidArgumentError)
    assert error.message.startswith("The message cannot be written as MIME text: ")
    assert isinstance(error.__cause__, UnicodeError)
    assert isinstance(refused, InvalidArgumentError)
    assert refused.message.startswith("The message cannot be written as MIME text: ")
    assert runner.api.requests == []


def test_refuses_what_is_not_a_python_message(runner: Runner) -> None:
    mailer = mailer_for(runner, list_id=1000)

    error = runner.raises(lambda _: mailer.send_message(email_with()))
    text = runner.raises(lambda _: mailer.send_message("From: a@example.org\r\n\r\nHello"))

    assert isinstance(error, InvalidArgumentError)
    assert "use send()" in error.message
    assert isinstance(text, InvalidArgumentError)
    assert runner.api.requests == []


# -- an attachment from a file -------------------------------------------------------------------


def test_reads_the_file_and_names_it_after_the_file(tmp_path: Path) -> None:
    path = tmp_path / "invoice.pdf"
    path.write_bytes(b"%PDF-1.4")

    attachment = attachment_from_file(str(path), content_type="application/pdf")
    built = build_email(email_with({"attachments": [attachment]}))

    assert built["message"]["attachments"] == [
        {"name": "invoice.pdf", "content_type": "application/pdf", "content": "JVBERi0xLjQ="}
    ]
    assert attachment_from_file(path, name="Factura.pdf")["name"] == "Factura.pdf"
    assert attachment_from_file(path) == {
        "name": "invoice.pdf",
        "content": b"%PDF-1.4",
        "content_type": "application/octet-stream",
    }


def test_refuses_a_file_that_cannot_be_read(tmp_path: Path) -> None:
    with pytest.raises(InvalidArgumentError) as caught:
        attachment_from_file("/nonexistent/x.pdf")

    assert caught.value.message == "The file /nonexistent/x.pdf cannot be read."
    assert isinstance(caught.value.__cause__, OSError)
    with pytest.raises(InvalidArgumentError):
        attachment_from_file(tmp_path)
    with pytest.raises(InvalidArgumentError):
        attachment_from_file("a\0b")
    for no_path in (None, 0, b"/etc/hostname"):
        with pytest.raises(InvalidArgumentError, match="must be a text or a pathlib"):
            attachment_from_file(no_path)  # type: ignore[arg-type]
