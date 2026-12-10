"""The status of a send: what the history of the recipient says became of a message."""

from __future__ import annotations

import json
from typing import Any

import pytest

from newsman import ApiError, InvalidArgumentError
from newsman.email import (
    AsyncTransactionalMailer,
    SendState,
    SendStatus,
    TransactionalMailer,
    time_of_send_id,
)
from newsman.testing import MockApi

from .helpers import Runner, last

SEND_ID = "d28a6e4a-f0e7-11f1-b74a-f779be742060"
OTHER_ID = "ffffffff-f0e7-11f1-b74a-f779be742060"
SENT_AT = 1796501388
EMAIL = "john@x.ro"


def entry(
    action: str, timestamp: Any, send_id: str | None, meta: dict[str, Any] | None = None
) -> dict[str, Any]:
    """One entry of the history, the way NewsMAN gives it."""
    data: dict[str, Any] = {"meta": {**(meta or {}), "subject": "Your order"}, "email": EMAIL}
    if send_id is not None:
        data["send_id"] = send_id

    return {"action": action, "timestamp": timestamp, "data": data}


def mailer_for(runner: Runner, **options: Any) -> Any:
    """The mailer of the runner's kind, on the runner's client."""
    kind: Any = AsyncTransactionalMailer if runner.kind == "async" else TransactionalMailer

    return kind(runner.newsman, **options)


def status_and_api(runner: Runner, send_id: str, *pages: list[Any]) -> tuple[SendStatus, MockApi]:
    for page in pages:
        runner.api.reply(page)
    mailer = mailer_for(runner, list_id=9, account_id="acc1")
    status: SendStatus = runner.run(lambda _: mailer.status(send_id, EMAIL))

    return status, runner.api


def status_from(runner: Runner, *pages: list[Any]) -> SendStatus:
    return status_and_api(runner, SEND_ID, *pages)[0]


def test_reads_the_time_a_send_id_carries() -> None:
    assert time_of_send_id(SEND_ID) == SENT_AT
    assert time_of_send_id(SEND_ID.upper()) == SENT_AT
    assert time_of_send_id("d28a6e4a-f0e7-41f1-b74a-f779be742060") is None
    assert time_of_send_id("abc") is None


def test_reads_no_time_from_a_send_id_with_something_after_it() -> None:
    """In Python "$" also matches before a line break at the end; the id is matched whole."""
    assert time_of_send_id(SEND_ID + "\n") is None
    assert time_of_send_id(" " + SEND_ID) is None
    assert time_of_send_id("") is None


def test_reads_a_time_before_1970_as_the_other_sdks_do() -> None:
    # A tenth of a microsecond, then a second and a half, before 1970: cut towards zero, the
    # way the Node.js SDK divides, not rounded down.
    assert time_of_send_id("13813fff-1dd2-11b2-8000-000000000000") == 0
    assert time_of_send_id("129c5e40-1dd2-11b2-8000-000000000000") == -1
    assert time_of_send_id("00000000-0000-1000-8000-000000000000") == -12219292800


def test_is_viewed_for_a_message_that_was_sent_and_opened(runner: Runner) -> None:
    status = status_from(
        runner,
        [
            entry("view", SENT_AT + 23, SEND_ID, {"ip": "1.2.3.4", "useragent": "Mozilla/5.0"}),
            entry("send", SENT_AT + 1, SEND_ID),
        ],
    )

    assert status.state == SendState.VIEWED
    assert status.is_sent is True
    assert status.is_viewed is True
    assert status.is_failed is False
    assert status.is_pending is False
    assert status.reason == ""
    assert [event["action"] for event in status.events] == ["view", "send"]
    assert status.send_id == SEND_ID
    assert status.email == EMAIL
    written = json.loads(json.dumps(status.to_dict()))
    assert written["send_id"] == SEND_ID
    assert written["email"] == EMAIL
    assert written["state"] == "viewed"
    assert written["reason"] == ""
    assert [event["action"] for event in written["events"]] == ["view", "send"]
    assert repr(status) == (
        f"SendStatus(send_id='{SEND_ID}', email='john@x.ro', state='viewed', events=2)"
    )


def test_is_sent_for_a_message_that_was_only_sent_and_clicked_is_further_than_viewed(
    runner: Runner,
) -> None:
    sent = status_from(runner, [entry("send", SENT_AT + 1, SEND_ID)])
    clicked = status_from(
        runner,
        [
            entry("click", SENT_AT + 40, SEND_ID),
            entry("view", SENT_AT + 23, SEND_ID),
            entry("send", SENT_AT + 1, SEND_ID),
        ],
    )

    assert sent.state == "sent"
    assert sent.is_viewed is False
    assert clicked.state == "clicked"


def test_asks_the_history_of_the_recipient_from_the_smtp_account_of_the_mailer(
    runner: Runner,
) -> None:
    _, api = status_and_api(runner, SEND_ID, [])
    request = last(api)

    assert len(api.requests) == 1
    assert request.method == "GET"
    assert "/transactional/emailHistory?" in request.url
    assert "list_id=9" in request.url
    assert "email=john%40x.ro" in request.url
    assert "account_id=acc1" in request.url
    assert "count=100" in request.url
    # The same address as the Node.js SDK asks, parameter for parameter.
    assert request.url == (
        "https://api.newsman.app/v2/transactional/emailHistory"
        "?list_id=9&email=john%40x.ro&account_id=acc1&count=100"
    )


def test_counts_only_the_entries_of_this_send(runner: Runner) -> None:
    status = status_from(
        runner,
        [
            entry("bounce", SENT_AT + 9, OTHER_ID, {"bounce_error_message": "smtp; 550 no user"}),
            entry("send", SENT_AT + 1, SEND_ID),
            entry("send", SENT_AT, OTHER_ID),
        ],
    )

    assert status.state == "sent"
    assert len(status.events) == 1


def test_is_pending_when_the_history_has_nothing(runner: Runner) -> None:
    status = status_from(runner, [])

    assert status.state == "pending"
    assert status.is_pending is True
    assert status.is_sent is False
    assert status.events == ()


def test_is_bounced_with_the_answer_of_the_mail_server_for_a_message_given_back(
    runner: Runner,
) -> None:
    status = status_from(
        runner,
        [
            entry(
                "bounce",
                SENT_AT + 6,
                SEND_ID,
                {
                    "is_no_user_found": True,
                    "bounce_error_message": "smtp; 550 5.1.1 Recipient address rejected",
                    "bounce_smtp_status": "5.1.1",
                },
            ),
            entry("send", SENT_AT + 1, SEND_ID),
        ],
    )

    assert status.state == "bounced"
    assert status.is_bounced is True
    assert status.is_failed is True
    assert status.is_sent is True
    assert status.reason == "smtp; 550 5.1.1 Recipient address rejected"


@pytest.mark.parametrize("seconds", [-2, 1, 30])
def test_takes_a_reject_close_to_the_send_as_this_sends_although_it_carries_no_send_id(
    runner: Runner, seconds: int
) -> None:
    status = status_from(
        runner,
        [
            entry(
                "reject", SENT_AT + seconds, None, {"reason": "notallowed_from_domain example.org"}
            )
        ],
    )

    assert status.state == "rejected"
    assert status.is_rejected is True
    assert status.is_failed is True
    assert status.is_sent is False
    assert status.reason == "notallowed_from_domain example.org"


@pytest.mark.parametrize("seconds", [-3, 31, 3600])
def test_does_not_take_a_reject_far_from_the_send_as_this_sends(
    runner: Runner, seconds: int
) -> None:
    status = status_from(
        runner,
        [
            entry(
                "reject", SENT_AT + seconds, None, {"reason": "notallowed_from_domain example.org"}
            )
        ],
    )

    assert status.state == "pending"


def test_does_not_count_a_reject_of_the_same_moment_when_the_message_has_its_own_entries(
    runner: Runner,
) -> None:
    status = status_from(
        runner,
        [
            entry("reject", SENT_AT + 2, None, {"reason": "notallowed_from_domain example.org"}),
            entry("send", SENT_AT + 1, SEND_ID),
        ],
    )

    assert status.state == "sent"
    assert len(status.events) == 1


def test_stops_reading_at_the_entries_older_than_the_send(runner: Runner) -> None:
    page = [entry("send", SENT_AT - 100 - n, OTHER_ID) for n in range(100)]
    page[0] = entry("send", SENT_AT + 1, SEND_ID)

    status, api = status_and_api(runner, SEND_ID, page)

    assert status.state == "sent"
    assert len(api.requests) == 1


def test_matches_a_send_id_without_a_time_by_its_id_only_and_stops_after_a_thousand_entries(
    runner: Runner,
) -> None:
    """Never to a reject: without the time of the send, none can be said to be this send's."""
    pages = [
        [entry("reject", SENT_AT - page * 100 - n, None) for n in range(100)] for page in range(12)
    ]

    status, api = status_and_api(runner, "not-a-time-based-id", *pages)

    assert status.state == "pending"
    assert len(api.requests) == 10


def test_takes_the_id_and_the_address_of_a_send_result(runner: Runner) -> None:
    runner.api.reply([entry("send", SENT_AT + 1, SEND_ID)])
    mailer = mailer_for(runner, list_id=9)

    status = runner.run(
        lambda _: mailer.status_of({"email": EMAIL, "status": "queued", "send_id": SEND_ID})
    )

    assert status.state == "sent"
    assert "account_id" not in last(runner.api).url


def test_has_no_status_to_ask_for_when_the_recipient_was_refused(runner: Runner) -> None:
    mailer = mailer_for(runner, list_id=9)

    refused = runner.raises(
        lambda _: mailer.status_of({"email": EMAIL, "status": "rejected", "reason": "x"})
    )
    blank = runner.raises(lambda _: mailer.status(SEND_ID, " "))

    assert isinstance(refused, InvalidArgumentError)
    assert refused.message == "The status needs the send id NewsMAN answered the send with."
    assert isinstance(blank, InvalidArgumentError)
    assert blank.message == "The status needs the email address of the recipient."
    assert runner.api.requests == []


def test_the_reason_is_the_one_of_the_bounce_not_of_an_earlier_event_of_the_same_message(
    runner: Runner,
) -> None:
    runner.api.reply(
        [
            {
                "action": "bounce",
                "timestamp": SENT_AT + 5,
                "data": {"send_id": SEND_ID, "meta": {"bounce_error_message": "mailbox full"}},
            },
            {
                "action": "send",
                "timestamp": SENT_AT + 1,
                "data": {"send_id": SEND_ID, "meta": {"reason": "not a failure"}},
            },
        ]
    )
    mailer = mailer_for(runner, list_id=9, account_id="acc1")

    status = runner.run(lambda _: mailer.status(SEND_ID, "john@example.org"))

    assert status.is_bounced is True
    assert status.reason == "mailbox full"


# -- what Python adds ----------------------------------------------------------------------------


@pytest.mark.parametrize("result", [None, "queued", 5, [], {}, {"send_id": None, "email": EMAIL}])
def test_has_no_status_to_ask_for_when_the_result_is_not_a_result(
    runner: Runner, result: object
) -> None:
    mailer = mailer_for(runner, list_id=9)

    error = runner.raises(lambda _: mailer.status_of(result))

    assert isinstance(error, InvalidArgumentError)
    assert runner.api.requests == []


def test_refuses_a_send_id_or_an_address_that_is_not_text(runner: Runner) -> None:
    mailer = mailer_for(runner, list_id=9)

    assert isinstance(runner.raises(lambda _: mailer.status(5, EMAIL)), InvalidArgumentError)
    assert isinstance(runner.raises(lambda _: mailer.status("", EMAIL)), InvalidArgumentError)
    assert isinstance(runner.raises(lambda _: mailer.status(SEND_ID, None)), InvalidArgumentError)
    assert runner.api.requests == []


def test_trims_the_send_id_and_the_address_and_matches_the_id_in_any_case(runner: Runner) -> None:
    runner.api.reply([entry("send", SENT_AT + 1, SEND_ID)])
    mailer = mailer_for(runner, list_id=9)

    status = runner.run(lambda _: mailer.status(f" {SEND_ID.upper()}\n", f"\t{EMAIL} "))

    assert status.send_id == SEND_ID.upper()
    assert status.email == EMAIL
    assert status.state == "sent"
    assert "email=john%40x.ro&" in last(runner.api).url


def test_reads_on_through_the_pages_while_the_entries_are_not_older_than_the_send(
    runner: Runner,
) -> None:
    newer = [entry("send", SENT_AT + 500 - n, OTHER_ID) for n in range(100)]
    older = [entry("view", SENT_AT + 20, SEND_ID), entry("send", SENT_AT + 1, SEND_ID)]

    status, api = status_and_api(runner, SEND_ID, newer, older)

    assert status.state == "viewed"
    assert len(api.requests) == 2
    assert "before_timestamp=" in last(api).url


def test_reads_a_timestamp_given_as_text(runner: Runner) -> None:
    status = status_from(
        runner,
        [
            # A time that is no number is neither old nor close to the send.
            entry("reject", "soon", None, {"reason": "not this one"}),
            entry("view", str(SENT_AT + 23), SEND_ID),
            entry("send", f" {SENT_AT + 1}.0 ", SEND_ID),
            entry("click", str(SENT_AT - 50), SEND_ID),
        ],
    )

    assert status.state == "viewed"
    assert [event["action"] for event in status.events] == ["view", "send"]


@pytest.mark.parametrize(
    "noise", ["noise", None, 5, {"action": "view"}, {"timestamp": None}, {"timestamp": " "}]
)
def test_stops_reading_at_what_carries_no_time_as_at_an_old_entry(
    runner: Runner, noise: object
) -> None:
    status = status_from(
        runner,
        [
            entry("send", SENT_AT + 1, SEND_ID),
            noise,
            entry("view", SENT_AT + 23, SEND_ID),
        ],
    )

    assert status.state == "sent"


def test_reads_past_what_carries_no_time_for_a_send_id_without_a_time(runner: Runner) -> None:
    send_id = "not-a-time-based-id"
    status, _ = status_and_api(
        runner,
        send_id,
        [
            "noise",
            {"action": "view", "data": "noise"},
            {"action": "view", "data": {"send_id": 5}},
            {"action": "send", "timestamp": SENT_AT, "data": {"send_id": send_id.upper()}},
        ],
    )

    assert status.state == "sent"
    assert len(status.events) == 1


def test_hands_over_the_error_of_the_api_while_the_history_is_read(runner: Runner) -> None:
    runner.api.reply([entry("send", SENT_AT + 500 - n, OTHER_ID) for n in range(100)])
    runner.api.reply_error(17003, "Could not find the SMTP account")
    mailer = mailer_for(runner, list_id=9)

    error = runner.raises(lambda _: mailer.status(SEND_ID, EMAIL))

    assert isinstance(error, ApiError)
    assert (error.code, error.operation) == (17003, "transactional.emailHistory")
    assert len(runner.api.requests) == 2


def test_a_status_made_by_hand_reads_its_events() -> None:
    status = SendStatus(
        SEND_ID,
        EMAIL,
        [
            {"action": "reject", "timestamp": SENT_AT, "data": {"meta": {"reason": 550}}},
            {"action": "bounce", "timestamp": SENT_AT, "data": {"meta": {"reason": "later"}}},
        ],
    )
    odd: Any = ["noise", {"action": "bounce"}, {"action": "bounce", "data": {"meta": None}}]

    assert status.state == SendState.REJECTED
    assert status.reason == "550"
    assert status.has("reject") is True
    assert status.has("view") is False
    assert isinstance(status.events, tuple)
    assert SendStatus(SEND_ID, EMAIL, odd).state == "bounced"
    assert SendStatus(SEND_ID, EMAIL, odd).reason == ""
    assert SendStatus(SEND_ID, EMAIL, []).to_dict() == {
        "send_id": SEND_ID,
        "email": EMAIL,
        "state": "pending",
        "reason": "",
        "events": [],
    }


def test_the_states_are_the_words_the_other_sdks_use() -> None:
    assert (
        SendState.PENDING,
        SendState.SENT,
        SendState.VIEWED,
        SendState.CLICKED,
        SendState.BOUNCED,
        SendState.REJECTED,
    ) == ("pending", "sent", "viewed", "clicked", "bounced", "rejected")
