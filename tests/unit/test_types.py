"""A subscriber read from any answer, NewsMAN's fixed words, and the types of the answers."""

from __future__ import annotations

import typing
from types import MappingProxyType
from typing import Any

import pytest

from newsman import (
    AsyncNewsman,
    ImportState,
    ListType,
    NewsletterStatus,
    Newsman,
    SubscriberStatus,
    TransactionalAction,
    normalize_subscriber,
    types,
)
from newsman.types import (
    ImportStatus,
    MailingList,
    Newsletter,
    NormalizedSubscriber,
    Segment,
    SendResult,
    Subscriber,
    SubscriberEvent,
    SubscriberSearchResult,
    TransactionalEvent,
)

from .helpers import TOKEN, Runner, method_of

EMPTY: NormalizedSubscriber = {
    "subscriber_id": "",
    "list_id": "",
    "email": "",
    "firstname": "",
    "lastname": "",
    "status": "",
    "subscribe_date": "",
    "ip": "",
    "props": {},
    "tags": [],
}

# -- a subscriber from any operation -------------------------------------------------------------


def test_is_read_from_the_answer_of_subscriber_get_by_email() -> None:
    # As the API answers.
    subscriber = normalize_subscriber(
        {
            "list_id": 1234,
            "subscriber_id": 98765432,
            "email": "ana@newsman.dev",
            "status": "subscribed",
            "subscription_type": "api_saved",
            "subscribe_date": "2026-12-05 17:54:02",
            "firstname": "12.50",
            "lastname": "1e3",
            "ip": "203.0.113.10",
            "tags": ["vip", 7, {"odd": True}],
            "props": {"sdk_check": "yes"},
        }
    )

    assert subscriber == {
        "subscriber_id": "98765432",
        "list_id": "1234",
        "email": "ana@newsman.dev",
        "firstname": "12.50",
        "lastname": "1e3",
        "status": "subscribed",
        "subscribe_date": "2026-12-05 17:54:02",
        "ip": "203.0.113.10",
        "props": {"sdk_check": "yes"},
        "tags": ["vip", "7"],
    }
    assert subscriber["status"] == SubscriberStatus.SUBSCRIBED


def test_is_read_from_the_answer_of_subscriber_search_which_names_the_fields_differently() -> None:
    subscriber = normalize_subscriber(
        {
            "abonat_id": 656990632,
            "email": "ion@newsman.dev",
            "subscription_status": "unsubscribed",
            "subscription_date": "2026-12-05",
            "firstname": "Ion",
            "lastname": "Pop",
        }
    )

    assert subscriber == {
        **EMPTY,
        "subscriber_id": "656990632",
        "email": "ion@newsman.dev",
        "firstname": "Ion",
        "lastname": "Pop",
        "status": "unsubscribed",
        "subscribe_date": "2026-12-05",
    }


def test_takes_the_status_in_words_where_an_answer_has_it_also_as_a_number() -> None:
    assert (
        normalize_subscriber({"status": "subscribed", "subscription_status": 1})["status"]
        == "subscribed"
    )
    assert normalize_subscriber({"subscription_status": "1"})["status"] == ""
    assert normalize_subscriber({"status": "1", "subscription_status": "bounced"})["status"] == (
        "bounced"
    )
    assert normalize_subscriber({"status": " 2.5 "})["status"] == ""
    assert normalize_subscriber({"status": ""})["status"] == ""
    assert normalize_subscriber({"status": True})["status"] == ""


@pytest.mark.parametrize("word", ["nan", "inf", "Infinity", "1_000"])
def test_takes_a_word_python_could_read_as_a_number_as_a_status(word: str) -> None:
    assert normalize_subscriber({"status": word})["status"] == word


@pytest.mark.parametrize("answer", [None, "x", 12, [], ["a"], True, object()])
def test_gives_empty_values_for_anything_that_is_not_a_subscriber(answer: Any) -> None:
    assert normalize_subscriber(answer) == EMPTY


def test_takes_the_first_name_of_a_field_that_has_a_value() -> None:
    subscriber = normalize_subscriber(
        {
            "subscriber_id": "",
            "abonat_id": None,
            "ID": 77,
            "subscribe_date": "",
            "subscription_date": "2026-12-05",
        }
    )

    assert subscriber["subscriber_id"] == "77"
    assert subscriber["subscribe_date"] == "2026-12-05"


def test_writes_a_number_the_way_the_api_writes_it() -> None:
    subscriber = normalize_subscriber(
        {"subscriber_id": 5.0, "list_id": 1234.0, "firstname": 2.5, "lastname": 0, "email": True}
    )

    assert subscriber["subscriber_id"] == "5"
    assert subscriber["list_id"] == "1234"
    assert subscriber["firstname"] == "2.5"
    assert subscriber["lastname"] == "0"
    # True and False are not numbers here.
    assert subscriber["email"] == ""


def test_keeps_the_tags_that_are_words_or_numbers_as_text() -> None:
    tags = ["vip", 7, 2.0, 1.5, True, False, None, ["nested"], {"odd": 1}, ""]

    assert normalize_subscriber({"tags": tags})["tags"] == [
        "vip",
        "7",
        "2",
        "1.5",
        "true",
        "false",
        "",
    ]
    assert normalize_subscriber({"tags": "vip"})["tags"] == []
    assert normalize_subscriber({"tags": {"0": "vip"}})["tags"] == []


def test_gives_a_copy_of_the_props_and_none_for_props_that_are_not_a_dict() -> None:
    props = {"city": "Cluj"}

    subscriber = normalize_subscriber({"props": props})

    assert subscriber["props"] == {"city": "Cluj"}
    assert subscriber["props"] is not props
    assert normalize_subscriber({"props": ["city"]})["props"] == {}
    assert normalize_subscriber({"props": "city"})["props"] == {}
    assert normalize_subscriber({"props": None})["props"] == {}


def test_reads_any_mapping() -> None:
    answer = MappingProxyType({"subscriber_id": 9, "props": MappingProxyType({"a": "b"})})

    subscriber = normalize_subscriber(answer)

    assert subscriber["subscriber_id"] == "9"
    assert subscriber["props"] == {"a": "b"}
    assert type(subscriber["props"]) is dict


def test_reads_the_answer_a_client_returns(runner: Runner) -> None:
    runner.api.reply({"subscriber_id": 98765432, "list_id": 1234, "status": "subscribed"})

    answer = runner.run(
        lambda newsman: newsman.subscriber.get_by_email(list_id=1234, email="ana@newsman.dev")
    )

    assert normalize_subscriber(answer)["subscriber_id"] == "98765432"


# -- the fixed words -----------------------------------------------------------------------------


def _words(group: type) -> dict[str, Any]:
    return {name: value for name, value in vars(group).items() if not name.startswith("_")}


def test_the_fixed_words_are_the_ones_newsman_uses() -> None:
    assert _words(SubscriberStatus) == {
        "SUBSCRIBED": "subscribed",
        "UNSUBSCRIBED": "unsubscribed",
        "BOUNCED": "bounced",
        "SPAM": "spam",
        "INACTIVATED": "inactivated",
    }
    assert _words(ListType) == {"NEWSLETTER": "newsletter", "SMS": "sms"}
    assert _words(ImportState) == {
        "NEW": "new",
        "RUNNING": "running",
        "FINISHED": "finished",
        "ERROR": "error",
    }
    assert _words(NewsletterStatus) == {
        "CANCELLED": -1,
        "NEW": 0,
        "CONFIRMED": 1,
        "SENDING": 2,
        "PAUSED": 3,
        "RESUMED": 4,
        "SENT": 5,
    }
    assert _words(TransactionalAction) == {
        "SEND": "send",
        "VIEW": "view",
        "CLICK": "click",
        "BOUNCE": "bounce",
        "REJECT": "reject",
    }


def test_a_fixed_word_is_a_plain_value_that_compares_with_an_answer() -> None:
    assert type(SubscriberStatus.SUBSCRIBED) is str
    assert type(NewsletterStatus.SENT) is int
    # The API gives the status of a newsletter as a number in a text.
    assert int("5") == NewsletterStatus.SENT


# -- the types of the answers --------------------------------------------------------------------

RETURNS = [
    ("list.all", list[MailingList]),
    ("subscriber.get_by_email", Subscriber),
    ("subscriber.search", list[SubscriberSearchResult]),
    ("subscriber.history", list[SubscriberEvent]),
    ("segment.all", list[Segment]),
    ("newsletter.all", list[Newsletter]),
    ("import_.status", ImportStatus),
    ("transactional.message_send", list[SendResult]),
    ("transactional.email_history", list[TransactionalEvent]),
    ("transactional.account_history", list[TransactionalEvent]),
]


@pytest.mark.parametrize(("name", "answer"), RETURNS)
def test_the_types_of_the_answers_are_what_the_methods_return(name: str, answer: Any) -> None:
    for client in (Newsman(TOKEN), AsyncNewsman(TOKEN)):
        hints = typing.get_type_hints(method_of(client, name), localns=vars(types))

        assert hints["return"] == answer


def test_an_answer_type_says_which_fields_are_always_there() -> None:
    assert Subscriber.__required_keys__ == {
        "list_id",
        "subscriber_id",
        "email",
        "status",
        "firstname",
        "lastname",
        "tags",
        "props",
    }
    assert Subscriber.__optional_keys__ == {"subscription_type", "subscribe_date", "ip"}
    assert SendResult.__required_keys__ == {"email", "status"}
    assert SendResult.__optional_keys__ == {"reason", "send_id"}
    assert ImportStatus.__required_keys__ == frozenset()
    assert MailingList.__required_keys__ == {"list_id", "list_name", "list_type"}
    assert NormalizedSubscriber.__required_keys__ == set(EMPTY)


def test_an_answer_is_a_plain_dict_at_run_time() -> None:
    answer: MailingList = {"list_id": "1", "list_name": "Main", "list_type": ListType.NEWSLETTER}
    typed = MailingList(list_id="1", list_name="Main", list_type="newsletter")

    assert type(typed) is dict
    assert typed == answer


def test_every_name_the_module_offers_exists() -> None:
    for name in types.__all__:
        assert hasattr(types, name), name


def test_an_operation_description_names_the_python_method() -> None:
    from newsman import operations
    from newsman.reference import describe_operation

    described = describe_operation("subscriber.saveSubscribe")

    assert described is not None
    assert described["python"] == operations.python_name("subscriber.saveSubscribe")
    assert described["python"] != ""


def test_an_operation_that_is_not_deprecated_is_not_described_as_deprecated() -> None:
    from newsman.reference import describe_operation

    described = describe_operation("list.all")

    assert described is not None
    assert described["deprecated"] is False
