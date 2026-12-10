"""The real API, writes to the test list only (NEWSMAN_TEST_LIST_ID), with test addresses only.

Nothing is sent to anyone: no newsletter, no transactional message, no SMS.
"""

from __future__ import annotations

import time
from typing import Any

import pytest

from .conftest import SMTP_ACCOUNT_ID, TEST_ADDRESS, TEST_LIST_ID, Live, needs_test_list

pytestmark = needs_test_list


def _save(newsman: Any) -> Any:
    return newsman.subscriber.save_subscribe(
        list_id=TEST_LIST_ID,
        email=TEST_ADDRESS,
        firstname="12.50",
        lastname="1e3",
        ip="203.0.113.10",
        props={"sdk_check": "yes"},
    )


def test_keeps_values_that_look_like_numbers_through_a_save_and_a_read_back(live: Live) -> None:
    subscriber_id = live.run(_save)
    subscriber = live.run(
        lambda newsman: newsman.subscriber.get_by_email(list_id=TEST_LIST_ID, email=TEST_ADDRESS)
    )

    assert subscriber["firstname"] == "12.50"
    assert subscriber["lastname"] == "1e3"
    assert str(subscriber["subscriber_id"]) == str(subscriber_id)
    assert subscriber["props"]["sdk_check"] == "yes"


def test_keeps_values_that_look_like_other_types_through_an_update(live: Live) -> None:
    subscriber_id = live.run(_save)
    updated = live.run(
        lambda newsman: newsman.subscriber.update(
            subscriber_id=subscriber_id, email=TEST_ADDRESS, firstname="true", lastname='"quoted"'
        )
    )
    subscriber = live.run(lambda newsman: newsman.subscriber.get(subscriber_id=subscriber_id))

    assert updated is True
    assert subscriber["firstname"] == "true"
    assert subscriber["lastname"] == '"quoted"'


def test_stores_the_same_text_without_the_protection_as_a_number(live: Live) -> None:
    """The reason the protection exists."""
    subscriber_id = live.run(_save)
    live.run(
        lambda newsman: newsman.subscriber.update(
            subscriber_id=subscriber_id, email=TEST_ADDRESS, firstname="Sdk", lastname="1e3"
        ),
        text_protection=False,
    )
    # A read right after an update can give the value from before the update: read again
    # before judging.
    lastname = "1e3"
    for _ in range(4):
        subscriber = live.run(lambda newsman: newsman.subscriber.get(subscriber_id=subscriber_id))
        lastname = subscriber["lastname"]
        if lastname != "1e3":
            break
        time.sleep(1.5)

    assert lastname != "1e3"


def test_carries_a_json_array_in_a_get_request(live: Live) -> None:
    live.run(_save)
    batch = live.run(
        lambda newsman: newsman.subscriber.get_subscribers_batch(
            list_id=TEST_LIST_ID, subscribers=[TEST_ADDRESS]
        )
    )

    assert len(batch) == 1
    assert batch[0]["email"] == TEST_ADDRESS


@pytest.mark.skipif(SMTP_ACCOUNT_ID == "", reason="no SMTP account in .env.local")
def test_saves_reads_renders_and_deletes_a_stored_template(live: Live) -> None:
    """Writes to the SMTP account, not to the list: one test template, removed again.

    No message is sent.
    """
    where = {"list_id": TEST_LIST_ID, "account_id": SMTP_ACCOUNT_ID}
    template_id = f"sdk_python_live_test_html_{live.kind}"
    try:
        saved = live.run(
            lambda newsman: newsman.transactional.template_save(
                **where, template_id=template_id, type="html", content="<p>Hello {{name}}</p>"
            )
        )
        assert saved is True

        every = live.run(lambda newsman: newsman.transactional.template_all(**where))
        assert every[template_id]["content"] == "<p>Hello {{name}}</p>"
        assert every[template_id]["type"] == "html"

        one = live.run(
            lambda newsman: newsman.transactional.template_get(**where, template_id=template_id)
        )
        assert one["content"] == "<p>Hello {{name}}</p>"

        rendered = live.run(
            lambda newsman: newsman.transactional.template_render(
                **where,
                template_id=template_id,
                template_engine="handlebars",
                params={"name": "Ana & <b>"},
            )
        )
        assert rendered["content"] == "<p>Hello Ana &amp; &lt;b&gt;</p>"
    finally:
        deleted = live.run(
            lambda newsman: newsman.transactional.template_delete(**where, template_id=template_id)
        )
        assert deleted is True

    after = live.run(lambda newsman: newsman.transactional.template_all(**where))
    assert template_id not in after
