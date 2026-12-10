"""Read-only mode, confirmation, unknown operations and options without their value."""

from __future__ import annotations

import pytest

from newsman.testing import MockApi

from .helpers import ENV, cli, decoded, last

SAVE = ["api", "subscriber.saveSubscribe", "--list_id=5", "--email=a@newsman.dev", "--ip=0.0.0.0"]
DELETE = ["api", "segment.delete", "--segment_id=9"]
SEND = ["api", "newsletter.confirm", "--newsletter_id=9"]

# -- read-only mode --------------------------------------------------------------------------------


def test_read_only_mode_refuses_a_write_operation_without_sending_it() -> None:
    run = cli([*SAVE, "--read-only"])

    assert run.code == 7
    assert run.err == (
        "Error: Read-only mode: subscriber.saveSubscribe changes data, so it was not run.\n"
    )
    assert len(run.api.requests) == 0


@pytest.mark.parametrize("value", ["1", "true", "YES", "on"])
def test_read_only_mode_refuses_a_write_operation_with_the_environment_variable(
    value: str,
) -> None:
    run = cli(SAVE, env={**ENV, "NEWSMAN_READ_ONLY": value})

    assert run.code == 7
    assert len(run.api.requests) == 0


def test_read_only_mode_still_allows_read_operations() -> None:
    api = MockApi().reply([])
    run = cli(["api", "list.all", "--read-only"], api=api)

    assert run.code == 0
    assert len(api.requests) == 1


def test_read_only_mode_refuses_a_confirmed_delete_too() -> None:
    run = cli([*DELETE, "--read-only", "--yes"])

    assert run.code == 7
    assert len(run.api.requests) == 0


def test_read_only_mode_lets_a_dry_run_through_and_it_sends_nothing() -> None:
    run = cli([*DELETE, "--read-only", "--dry-run"])

    assert run.code == 0
    assert decoded(run.out)["dry_run"] is True
    assert decoded(run.out)["effect"] == "delete"
    assert len(run.api.requests) == 0


# -- confirmation ----------------------------------------------------------------------------------


def test_refuses_a_delete_without_yes_when_nobody_is_at_the_keyboard() -> None:
    run = cli(DELETE)

    assert run.code == 7
    assert (
        "segment.delete removes data, unsubscribes or cancels, and may not be undoable. "
        "Nothing was done. Add --yes to run it, or --dry-run to see the request."
    ) in run.err
    assert len(run.api.requests) == 0


def test_refuses_a_send_without_yes_and_the_refusal_can_be_json() -> None:
    run = cli([*SEND, "--json"])

    assert run.code == 7
    error = decoded(run.err)["error"]
    assert error["type"] == "refused"
    assert error["exit_code"] == 7
    assert "makes NewsMAN send messages to people" in error["message"]
    assert len(run.api.requests) == 0


@pytest.mark.parametrize("flag", ["--yes", "-y"])
def test_the_flag_confirms_a_delete(flag: str) -> None:
    api = MockApi().reply(True)
    run = cli([*DELETE, flag], api=api)

    assert run.code == 0
    assert len(api.requests) == 1


@pytest.mark.parametrize("typed", ["yes\n", "Y\n", " Yes \r\n"])
def test_a_person_at_the_keyboard_confirms_by_typing(typed: str) -> None:
    api = MockApi().reply(True)
    run = cli(DELETE, api=api, interactive=True, stdin=typed)

    assert run.code == 0
    assert "segment.delete removes data" in run.err
    assert 'Run it? Type "yes" to go on:' in run.err
    assert len(api.requests) == 1


@pytest.mark.parametrize("typed", ["no\n", "\n", ""])
def test_a_person_answering_otherwise_refuses_the_operation(typed: str) -> None:
    run = cli(DELETE, interactive=True, stdin=typed)

    assert run.code == 7
    assert "Not confirmed. Nothing was done." in run.err
    assert len(run.api.requests) == 0


def test_a_plain_write_needs_no_confirmation() -> None:
    api = MockApi().reply(77)
    run = cli(SAVE, api=api)

    assert run.code == 0


# -- an operation this version does not know -------------------------------------------------------


def test_an_unknown_operation_is_a_usage_error_without_force() -> None:
    run = cli(["api", "future.thing"])

    assert run.code == 2
    assert 'Unknown operation "future.thing".' in run.err
    assert "add --force to call it anyway" in run.err


def test_an_unknown_operation_is_refused_with_force_but_without_yes() -> None:
    run = cli(["api", "future.thing", "--force"])

    assert run.code == 7
    assert "is not an operation this version knows, so what it does is not known" in run.err
    assert len(run.api.requests) == 0


def test_an_unknown_operation_is_sent_as_a_post_with_force_and_yes_the_values_as_typed() -> None:
    api = MockApi().reply({"ok": True})
    run = cli(["api", "future.thing", "--force", "--yes", "--size=3", '--tags:json=["a"]'], api=api)

    assert run.code == 0
    assert last(api).method == "POST"
    assert last(api).url == "https://api.newsman.app/v2/future/thing"
    assert last(api).params == {"size": "3", "tags": ["a"]}


# -- an option without its value -------------------------------------------------------------------


@pytest.mark.parametrize("following", ["--dry-run", "--read-only", "-y", "--yes"])
def test_an_option_without_its_value_does_not_swallow_the_option_that_follows(
    following: str,
) -> None:
    run = cli(
        [
            "api",
            "subscriber.saveSubscribe",
            "--list_id=5",
            "--email=a@newsman.dev",
            "--ip=0.0.0.0",
            "--firstname",
            following,
        ]
    )

    assert run.code == 2
    assert f'The option --firstname needs a value, and "{following}" follows it.' in run.err
    assert len(run.api.requests) == 0


def test_takes_a_value_that_starts_with_a_dash_in_both_forms() -> None:
    api = MockApi().reply(1).reply(1)
    cli([*SAVE, "--firstname=-Ana"], api=api)
    cli([*SAVE, "--firstname", "-Ana"], api=api)

    assert api.requests[0].params["firstname"] == "-Ana"
    assert api.requests[1].params["firstname"] == "-Ana"


def test_a_flag_takes_no_value_but_may_be_switched_off() -> None:
    refused = cli([*SAVE, "--dry-run=maybe"])
    assert refused.code == 2
    assert "The option --dry-run takes no value." in refused.err

    api = MockApi().reply(1)
    run = cli([*SAVE, "--dry-run=false"], api=api)
    assert run.code == 0
    assert len(api.requests) == 1
