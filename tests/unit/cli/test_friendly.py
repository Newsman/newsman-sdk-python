"""The commands for common jobs: lists, subscriber, subscribe, unsubscribe, send-status, mcp."""

from __future__ import annotations

import json
from typing import Any

import pytest

from newsman.testing import MockApi

from .helpers import cli, decoded, last

SEND_ID = "0f2c6a4e-d2b1-11f0-8f3a-5b7d6c9e1a2b"

# -- newsman lists ---------------------------------------------------------------------------------


def test_lists_prints_a_table_and_makes_control_characters_harmless() -> None:
    api = MockApi().reply(
        [
            {"list_id": 5, "list_name": "Main", "list_type": "newsletter"},
            {"list_id": 16, "list_name": "Evil\u001b[31m\nname", "list_type": "sms"},
        ]
    )
    run = cli(["lists"], api=api)

    assert run.code == 0
    assert run.out == (
        "ID  TYPE        NAME\n5   newsletter  Main\n16  sms         Evil [31m name\n"
    )


def test_lists_prints_the_answer_as_it_is_with_json() -> None:
    api = MockApi().reply([{"list_id": 5}])
    run = cli(["lists", "--json", "--compact"], api=api)

    assert run.out == '[{"list_id":5}]\n'


# -- newsman subscriber ----------------------------------------------------------------------------


def test_subscriber_prints_the_fields_of_the_subscriber() -> None:
    api = MockApi().reply(
        {"subscriber_id": 9, "email": "a@x.ro", "props": {"city": "Cluj"}, "active": True}
    )
    run = cli(["subscriber", "5", "a@x.ro"], api=api)

    assert run.code == 0
    assert run.out == (
        "FIELD          VALUE\n"
        "subscriber_id  9\n"
        "email          a@x.ro\n"
        'props          {"city":"Cluj"}\n'
        "active         true\n"
    )
    assert last(api).operation == "subscriber.getByEmail"
    assert last(api).params == {"list_id": "5", "email": "a@x.ro"}


def test_subscriber_leaves_the_cell_of_a_field_without_a_value_empty() -> None:
    api = MockApi().reply({"email": "a@x.ro", "phone": None, "city": "Cluj"})
    run = cli(["subscriber", "5", "a@x.ro"], api=api)

    assert run.out == "FIELD  VALUE\nemail  a@x.ro\nphone\ncity   Cluj\n"


def test_subscriber_prints_a_number_as_the_other_tools_do() -> None:
    api = MockApi().reply({"score": 4.0, "rate": 0.25, "id": 12345678901234567890})
    run = cli(["subscriber", "5", "a@x.ro"], api=api)

    assert run.out == "FIELD  VALUE\nscore  4\nrate   0.25\nid     12345678901234567890\n"


def test_subscriber_prints_the_subscriber_as_it_is_with_json() -> None:
    api = MockApi().reply({"subscriber_id": 9, "email": "a@x.ro"})
    run = cli(["subscriber", "5", "a@x.ro", "--json", "--compact"], api=api)

    assert run.out == '{"subscriber_id":9,"email":"a@x.ro"}\n'


# -- newsman subscribe -----------------------------------------------------------------------------


def test_subscribe_saves_the_subscriber_and_prints_its_id() -> None:
    api = MockApi().reply(4455)
    run = cli(["subscribe", "5", "a@newsman.dev"], api=api)

    assert run.code == 0
    assert run.out == "a@newsman.dev is subscribed to list 5 (subscriber id 4455).\n"


def test_subscribe_calls_save_subscribe_with_the_given_values() -> None:
    api = MockApi().reply(4455)
    cli(
        [
            "subscribe",
            "5",
            "a@newsman.dev",
            "--firstname=Ana",
            "--lastname",
            "Pop",
            "--ip=10.1.2.3",
            "--prop",
            "city=Cluj",
            "--prop=note=a=b",
        ],
        api=api,
    )

    assert last(api).operation == "subscriber.saveSubscribe"
    assert last(api).params == {
        "list_id": 5,
        "email": "a@newsman.dev",
        "firstname": "Ana",
        "lastname": "Pop",
        "ip": "10.1.2.3",
        "props": {"city": "Cluj", "note": "a=b"},
    }


def test_subscribe_sends_0_0_0_0_when_the_ip_address_is_not_known() -> None:
    api = MockApi().reply(1)
    cli(["subscribe", "5", "a@newsman.dev"], api=api)

    params = last(api).params
    assert params["ip"] == "0.0.0.0"
    assert params["firstname"] is None
    assert params["props"] is None


def test_subscribe_with_a_confirmation_email_is_refused_without_yes() -> None:
    run = cli(["subscribe", "5", "a@newsman.dev", "--double-opt-in"])

    assert run.code == 7
    assert "subscriber.initSubscribe makes NewsMAN send messages to people." in run.err
    assert len(run.api.requests) == 0


def test_subscribe_with_a_confirmation_email_calls_init_subscribe() -> None:
    api = MockApi().reply(True)
    run = cli(
        ["subscribe", "5", "a@newsman.dev", "--double-opt-in", "--form-id=f1", "--yes"], api=api
    )

    assert run.code == 0
    assert "A confirmation email is on its way to a@newsman.dev." in run.out
    assert last(api).operation == "subscriber.initSubscribe"
    assert last(api).params["list_id"] == 5
    assert last(api).params["options"] == {"form_id": "f1"}


def test_subscribe_with_a_confirmation_email_and_no_form_sends_no_form_never_an_empty_one() -> None:
    forms: list[list[str]] = [[], ["--form-id="]]
    for form in forms:
        api = MockApi().reply(True)
        run = cli(["subscribe", "5", "a@newsman.dev", "--double-opt-in", *form, "--yes"], api=api)

        assert run.code == 0
        assert last(api).operation == "subscriber.initSubscribe"
        assert last(api).params["options"] is None


def test_subscribe_says_which_operation_ran_with_json() -> None:
    api = MockApi().reply(4455)
    run = cli(["subscribe", "5", "a@newsman.dev", "--json"], api=api)

    assert decoded(run.out) == {"operation": "subscriber.saveSubscribe", "result": 4455}


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        pytest.param(
            ["subscribe", "a@newsman.dev", "5"],
            "is not an email address. The list id comes first",
            id="the arguments in the wrong order",
        ),
        pytest.param(
            ["subscribe", "5", "a@newsman.dev", "--form-id=f1"],
            "--form-id is used with --double-opt-in.",
            id="a form id without a confirmation email",
        ),
        pytest.param(
            ["subscribe", "5", "a@newsman.dev", "--nope=1"],
            'Unknown option --nope. Run "newsman help subscribe".',
            id="an unknown option",
        ),
        pytest.param(
            ["subscribe", "5", "a@newsman.dev", "--prop", "=x"],
            "--prop takes name=value",
            id="a property without a name",
        ),
        pytest.param(
            ["subscribe", "5"], "Usage: newsman subscribe <list_id> <email>.", id="a missing email"
        ),
    ],
)
def test_subscribe_usage_errors(argv: list[str], message: str) -> None:
    run = cli(argv)

    assert run.code == 2
    assert message in run.err
    assert len(run.api.requests) == 0


# -- newsman unsubscribe ---------------------------------------------------------------------------


def test_unsubscribe_is_refused_without_yes() -> None:
    run = cli(["unsubscribe", "5", "a@newsman.dev"])

    assert run.code == 7
    assert len(run.api.requests) == 0


def test_unsubscribe_asks_a_person_naming_the_address_and_the_list() -> None:
    api = MockApi().reply(True)
    run = cli(["unsubscribe", "5", "a@newsman.dev"], api=api, interactive=True, stdin="yes\n")

    assert run.code == 0
    assert 'Unsubscribe a@newsman.dev from list 5? Type "yes" to go on:' in run.err


def test_unsubscribe_unsubscribes_the_address_with_yes() -> None:
    api = MockApi().reply(True)
    run = cli(["unsubscribe", "5", "a@newsman.dev", "--yes"], api=api)

    assert run.code == 0
    assert run.out == "a@newsman.dev is unsubscribed from list 5.\n"
    assert last(api).operation == "subscriber.saveUnsubscribe"
    assert last(api).params == {"list_id": 5, "email": "a@newsman.dev", "ip": "0.0.0.0"}


# -- newsman send-status ---------------------------------------------------------------------------

HISTORY = [
    {
        "action": "view",
        "timestamp": 1765100100,
        "data": {"email": "a@x.ro", "send_id": SEND_ID, "meta": {"subject": "Hi"}},
    },
    {
        "action": "send",
        "timestamp": 1765100000,
        "data": {"email": "a@x.ro", "send_id": SEND_ID, "meta": {"subject": "Hi"}},
    },
]


def history(request: Any) -> Any:
    return HISTORY


def test_send_status_says_what_became_of_an_email() -> None:
    api = MockApi().always(history)
    run = cli(["send-status", "5", SEND_ID, "a@x.ro"], api=api)

    assert run.code == 0
    assert f"{SEND_ID} to a@x.ro: viewed\n" in run.out
    assert (
        "TIME                     EVENT  REASON\n"
        "2025-12-07 09:35:00 UTC  view\n"
        "2025-12-07 09:33:20 UTC  send\n"
    ) in run.out
    assert api.requests[0].operation == "transactional.emailHistory"
    assert api.requests[0].params["list_id"] == "5"
    assert api.requests[0].params["email"] == "a@x.ro"


def test_send_status_prints_json_for_scripts_and_passes_the_account_id() -> None:
    api = MockApi().always(history)
    run = cli(["send-status", "5", SEND_ID, "a@x.ro", "--account-id=acc1", "--json"], api=api)
    status = decoded(run.out)

    assert status["send_id"] == SEND_ID
    assert status["email"] == "a@x.ro"
    assert status["state"] == "viewed"
    assert status["reason"] == ""
    assert status["events"][1] == {
        "action": "send",
        "timestamp": 1765100000,
        "time": "2025-12-07 09:33:20 UTC",
        "reason": "",
        "subject": "Hi",
    }
    assert api.requests[0].params["account_id"] == "acc1"


def test_send_status_gives_the_reason_of_a_bounce_and_asks_for_no_account_unless_named() -> None:
    api = MockApi().always(
        lambda request: [
            {
                "action": "bounce",
                "timestamp": 1765100100,
                "data": {
                    "email": "a@x.ro",
                    "send_id": SEND_ID,
                    "meta": {"bounce_error_message": "550 No such user"},
                },
            }
        ]
    )
    run = cli(["send-status", "5", SEND_ID, "a@x.ro", "--json"], api=api)

    event = decoded(run.out)["events"][0]
    assert event["action"] == "bounce"
    assert event["reason"] == "550 No such user"
    assert "account_id" not in api.requests[0].params

    empty = cli(["send-status", "5", SEND_ID, "a@x.ro", "--account-id="], api=api)
    assert empty.code == 0
    assert "account_id" not in last(api).params


def test_send_status_prints_the_reason_of_a_rejected_message_and_no_reason_line_without_one() -> (
    None
):
    rejected = cli(
        ["send-status", "5", SEND_ID, "a@x.ro"],
        api=MockApi().always(
            lambda request: [
                {
                    "action": "reject",
                    "timestamp": 1765100000,
                    "data": {
                        "email": "a@x.ro",
                        "send_id": SEND_ID,
                        "meta": {"reason": "notallowed_from_domain example.org"},
                    },
                }
            ]
        ),
    )
    assert (
        f"{SEND_ID} to a@x.ro: rejected\nReason: notallowed_from_domain example.org\n"
        in rejected.out
    )

    viewed = cli(["send-status", "5", SEND_ID, "a@x.ro"], api=MockApi().always(history))
    assert "Reason:" not in viewed.out


def test_send_status_says_so_when_the_history_has_nothing_yet_with_exit_code_0() -> None:
    api = MockApi().always(lambda request: [])
    run = cli(["send-status", "5", SEND_ID, "a@x.ro"], api=api)

    assert run.code == 0
    assert ": pending\n" in run.out
    assert "The history has nothing about this message yet." in run.out


def test_send_status_leaves_the_time_empty_for_an_entry_without_a_moment() -> None:
    api = MockApi().always(
        lambda request: [
            {"action": "send", "timestamp": "soon", "data": {"email": "a@x.ro", "send_id": SEND_ID}}
        ]
    )
    run = cli(["send-status", "5", SEND_ID, "a@x.ro", "--json"], api=api)

    assert run.code == 0
    assert decoded(run.out)["events"][0]["time"] == ""


def test_send_status_the_arguments_in_the_wrong_order_are_a_usage_error() -> None:
    run = cli(["send-status", "5", "a@x.ro", SEND_ID])

    assert run.code == 2
    assert "The order is: newsman send-status <list_id> <send_id> <email>." in run.err


@pytest.mark.parametrize(
    "arguments",
    [
        pytest.param([], id="none"),
        pytest.param(["5"], id="only the list"),
        pytest.param(["5", SEND_ID], id="no email"),
        pytest.param(["5", SEND_ID, "a@x.ro", "more"], id="one too many"),
    ],
)
def test_send_status_needs_exactly_three_arguments(arguments: list[str]) -> None:
    api = MockApi()
    run = cli(["send-status", *arguments], api=api)

    assert run.code == 2
    assert "Usage: newsman send-status <list_id> <send_id> <email>." in run.err
    assert api.requests == []


# -- newsman mcp -----------------------------------------------------------------------------------

INIT = '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}\n'
LIST = '{"jsonrpc":"2.0","id":2,"method":"tools/list"}\n'


def names(out: str) -> list[str]:
    tools = json.loads(out.strip().split("\n")[1])["result"]["tools"]

    return [tool["name"] for tool in tools]


def test_mcp_serves_the_standard_input_and_output_read_only_unless_writes_are_allowed() -> None:
    run = cli(["mcp"], stdin=INIT + LIST)

    assert run.code == 0
    assert run.err == ""
    assert json.loads(run.out.split("\n")[0])["result"]["serverInfo"]["name"] == "newsman"
    assert names(run.out) == [
        "newsman_list_operations",
        "newsman_describe_operation",
        "newsman_read",
    ]


def test_mcp_offers_the_write_tool_with_allow_writes_but_not_in_read_only_mode() -> None:
    assert "newsman_write" in names(cli(["mcp", "--allow-writes"], stdin=INIT + LIST).out)
    assert "newsman_write" not in names(
        cli(["mcp", "--allow-writes", "--read-only"], stdin=INIT + LIST).out
    )


def test_mcp_calls_the_api_with_the_account_of_the_command_line() -> None:
    api = MockApi().reply([{"list_id": 5}])
    run = cli(
        ["mcp", "--allow=list.*"],
        api=api,
        stdin=(
            '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":'
            '{"name":"newsman_read","arguments":{"operation":"list.all"}}}\n'
        ),
    )

    assert json.loads(json.loads(run.out)["result"]["content"][0]["text"]) == [{"list_id": 5}]
    assert last(api).headers["authorization"].startswith("Bearer 12345-")


def test_mcp_does_not_start_with_an_allow_pattern_that_matches_nothing() -> None:
    run = cli(["mcp", "--allow=subscriber.*", "--allow=lists.*"], stdin=INIT)

    assert run.code == 2
    assert run.out == ""
    assert "--allow=lists.* matches no operation." in run.err
    assert (
        "A pattern is an operation (list.all) or a namespace with a star (subscriber.*)." in run.err
    )


def test_mcp_suggests_the_operation_an_allow_pattern_that_matches_nothing_was_meant_to_be() -> None:
    near = cli(["mcp", "--allow=subscriber.saveSubscrib"], stdin=INIT)
    far = cli(["mcp", "--allow=zzzz"], stdin=INIT)

    assert near.code == 2
    assert "matches no operation. Did you mean subscriber.saveSubscribe? A pattern" in near.err
    assert far.code == 2
    assert "--allow=zzzz matches no operation. A pattern is" in far.err


def test_mcp_does_not_start_without_a_token() -> None:
    run = cli(["mcp"], env={}, stdin=INIT)

    assert run.code == 3
    assert run.out == ""
