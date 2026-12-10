"""The four tools for an AI agent as plain Python, with the blocking client and the async one."""

from __future__ import annotations

import json
from typing import Any

import pytest

from newsman import InvalidArgumentError, NewsmanError
from newsman.agent import AgentTools, AsyncAgentTools, ToolError, pattern_matches
from newsman.mcp import McpServer
from newsman.testing import MockApi

from .helpers import Runner, last

READ_TOOLS = ["newsman_list_operations", "newsman_describe_operation", "newsman_read"]
DELETE: dict[str, Any] = {"operation": "segment.delete", "params": {"segment_id": 9}}


def tools_of(runner: Runner, **options: Any) -> Any:
    """The tools of the kind of client the runner has."""
    kind: Any = AsyncAgentTools if runner.kind == "async" else AgentTools

    return kind(runner.newsman, **options)


def call(runner: Runner, name: str, arguments: Any = None, **options: Any) -> Any:
    """The answer of one tool call."""
    tools = tools_of(runner, **options)

    return runner.run(lambda _: tools.call(name, arguments))


def refused(runner: Runner, name: str, arguments: Any = None, **options: Any) -> str:
    """The message of the ToolError one tool call raises."""
    tools = tools_of(runner, **options)
    error = runner.raises(lambda _: tools.call(name, arguments))
    assert isinstance(error, ToolError), repr(error)

    return str(error)


# -- what the model is given -----------------------------------------------------------------------


def test_defines_three_tools_when_read_only_and_four_when_it_may_write(runner: Runner) -> None:
    read_only = tools_of(runner).definitions()
    writing = tools_of(runner, allow_writes=True).definitions()

    assert [tool["name"] for tool in read_only] == READ_TOOLS
    assert [tool["name"] for tool in writing] == [*READ_TOOLS, "newsman_write"]
    for tool in writing:
        assert list(tool) == ["name", "description", "input_schema"]
        assert len(tool["description"]) > 40
        assert tool["input_schema"]["type"] == "object"
        assert tool["input_schema"]["additionalProperties"] is False
    json.dumps(writing)


def test_defines_the_tools_of_the_mcp_server_word_for_word() -> None:
    api = MockApi()
    listed = json.loads(
        McpServer(api.client(), allow_writes=True).handle(
            '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
        )
        or "null"
    )["result"]["tools"]

    assert AgentTools(api.client(), allow_writes=True).definitions() == [
        {
            "name": tool["name"],
            "description": tool["description"],
            "input_schema": tool["inputSchema"],
        }
        for tool in listed
    ]


def test_the_definitions_say_what_each_tool_takes(runner: Runner) -> None:
    listing, describing, reading, writing = tools_of(runner, allow_writes=True).definitions()

    assert "Namespaces: " in listing["description"]
    assert ", subscriber, " in listing["description"]
    assert list(listing["input_schema"]["properties"]) == ["namespace", "search", "effect"]
    assert listing["input_schema"]["properties"]["effect"]["enum"] == [
        "read",
        "write",
        "send",
        "delete",
    ]
    assert "required" not in listing["input_schema"]
    assert list(describing["input_schema"]["properties"]) == ["operation"]
    assert describing["input_schema"]["required"] == ["operation"]
    assert list(reading["input_schema"]["properties"]) == [
        "operation",
        "params",
        "all",
        "max_items",
    ]
    assert reading["input_schema"]["properties"]["max_items"] == {
        "type": "integer",
        "minimum": 1,
        "maximum": 1000,
        "description": "The most items of a list to return. Default 100.",
    }
    assert reading["input_schema"]["properties"]["params"]["additionalProperties"] is True
    assert "about 60,000 characters" in reading["description"]
    assert list(writing["input_schema"]["properties"]) == [
        "operation",
        "params",
        "confirm",
        "dry_run",
    ]
    assert writing["input_schema"]["required"] == ["operation"]


def test_a_change_to_a_definition_does_not_reach_the_next_ones(runner: Runner) -> None:
    tools = tools_of(runner, allow_writes=True)
    first = tools.definitions()
    first[2]["input_schema"]["properties"]["operation"]["description"] = "changed"
    first[2]["input_schema"]["properties"]["params"]["additionalProperties"] = False

    again = tools.definitions()

    assert first[3]["input_schema"]["properties"]["operation"]["description"] != "changed"
    assert again[2]["input_schema"]["properties"]["operation"]["description"] != "changed"
    assert again[2]["input_schema"]["properties"]["params"]["additionalProperties"] is True


def test_the_instructions_say_how_to_work_and_what_is_allowed(runner: Runner) -> None:
    read_only = tools_of(runner).instructions()
    writing = tools_of(runner, allow_writes=True).instructions()
    narrowed = tools_of(runner, allow=["subscriber.*"]).instructions()

    assert read_only.startswith("NewsMAN is an email, SMS and WhatsApp marketing service.")
    assert 'get the lists with newsman_read {"operation": "list.all"}.' in read_only
    assert read_only.endswith(
        " This server is read-only: operations that change something are not available."
    )
    assert "newsman_write" not in read_only
    assert "offers only a part of the API" not in read_only
    assert 'they need "confirm": true' in writing
    assert writing.endswith(' Use "dry_run": true to see a request without sending it.')
    assert "ask the user for it." in narrowed
    assert (
        " This server offers only a part of the API: newsman_list_operations shows which"
        " operations." in narrowed
    )


# -- the two tools that make no call ---------------------------------------------------------------


def test_lists_the_operations_by_namespace_effect_and_search_text(runner: Runner) -> None:
    tools = tools_of(runner)

    everything = tools.list_operations()
    segments = tools.list_operations(namespace="segment")
    sms_sends = tools.list_operations(effect="send", search="SMS")

    assert everything["count"] == len(everything["operations"]) > 200
    assert {
        "operation": "segment.delete",
        "effect": "delete",
        "summary": "Removes a segment from the database",
    } in segments["operations"]
    assert all(entry["operation"].startswith("segment.") for entry in segments["operations"])
    assert 0 < sms_sends["count"] < everything["count"]
    for entry in sms_sends["operations"]:
        assert entry["effect"] == "send"
        assert "sms" in f"{entry['operation']} {entry['summary']}".lower()
    assert call(runner, "newsman_list_operations", {"namespace": "segment"}) == segments
    assert len(runner.api.requests) == 0


def test_lists_only_the_operations_the_allow_patterns_offer(runner: Runner) -> None:
    listed = tools_of(runner, allow=["list.all", " subscriber.* ", ""]).list_operations()
    names = [entry["operation"] for entry in listed["operations"]]

    assert "list.all" in names
    assert "subscriber.getByEmail" in names
    assert all(name == "list.all" or name.startswith("subscriber.") for name in names)


def test_an_unknown_namespace_raises_a_tool_error_that_names_the_namespaces(
    runner: Runner,
) -> None:
    with pytest.raises(ToolError) as raised:
        tools_of(runner).list_operations(namespace="nope")

    assert str(raised.value).startswith('Unknown namespace "nope". The namespaces: ')
    assert ", subscriber, " in str(raised.value)
    assert refused(runner, "newsman_list_operations", {"namespace": "nope"}) == str(raised.value)


def test_a_filter_that_is_not_a_text_is_left_out(runner: Runner) -> None:
    everything = tools_of(runner).list_operations()

    assert (
        call(runner, "newsman_list_operations", {"namespace": 5, "search": None, "effect": []})
        == everything
    )


def test_describes_an_operation_and_names_the_tool_to_call_it_with(runner: Runner) -> None:
    writing = tools_of(runner, allow_writes=True).describe_operation("segment.delete")
    read_only = tools_of(runner).describe_operation("segment.delete")
    paged = tools_of(runner).describe_operation("subscriber.search")
    noted = tools_of(runner).describe_operation("subscriber.saveSubscribe")

    assert writing["operation"] == "segment.delete"
    assert writing["effect"] == "delete"
    assert writing["call_with"] == "newsman_write"
    assert writing["needs_confirm"] is True
    assert writing["params"]["segment_id"]["required"] is True
    assert writing["paged"] is False
    assert read_only["call_with"] == "not available: this server is read-only"
    assert (paged["effect"], paged["call_with"], paged["needs_confirm"], paged["paged"]) == (
        "read",
        "newsman_read",
        False,
        True,
    )
    assert "127.0.0.1" in " ".join(noted["notes"])
    assert call(runner, "newsman_describe_operation", {"operation": "segment.delete"}) == read_only
    json.dumps(writing)
    assert len(runner.api.requests) == 0


def test_describing_an_operation_that_is_unknown_or_not_offered_raises(runner: Runner) -> None:
    tools = tools_of(runner, allow=["subscriber.*"])

    with pytest.raises(ToolError) as mistyped:
        tools.describe_operation("list.al")
    with pytest.raises(ToolError) as hidden:
        tools.describe_operation("list.all")
    with pytest.raises(ToolError) as far:
        tools.describe_operation("x" * 300)

    assert str(mistyped.value) == (
        'Unknown operation "list.al". Did you mean "list.all"?'
        " Find operations with newsman_list_operations."
    )
    assert str(hidden.value) == "list.all is not among the operations this server offers."
    assert "Did you mean" not in str(far.value)
    assert refused(runner, "newsman_describe_operation") == (
        'Give the operation, as "namespace.method".'
    )


# -- call() ----------------------------------------------------------------------------------------


def test_a_tool_error_is_an_error_of_the_sdk(runner: Runner) -> None:
    error = runner.raises(lambda _: tools_of(runner).call("newsman_read", {}))

    assert isinstance(error, ToolError)
    assert isinstance(error, NewsmanError)
    assert error.message == 'Give the operation, as "namespace.method".'


@pytest.mark.parametrize("name", ["nope", "", "newsman_write", None, 5])
def test_an_unknown_tool_and_the_write_tool_when_read_only_raise(runner: Runner, name: Any) -> None:
    assert refused(runner, name, {**DELETE, "confirm": True}) == f"Unknown tool: {name}"
    assert len(runner.api.requests) == 0


@pytest.mark.parametrize("arguments", [None, [1], "text", 5])
def test_arguments_that_are_not_a_dict_are_read_as_none(runner: Runner, arguments: Any) -> None:
    assert call(runner, "newsman_list_operations", arguments)["count"] > 200
    assert refused(runner, "newsman_read", arguments) == (
        'Give the operation, as "namespace.method".'
    )


# -- newsman_read ----------------------------------------------------------------------------------


def test_reads_an_operation_and_returns_its_answer(runner: Runner) -> None:
    runner.api.reply({"email": "a@x.ro", "status": "subscribed"})

    answer = call(
        runner,
        "newsman_read",
        {"operation": "subscriber.getByEmail", "params": {"list_id": 5, "email": "a@x.ro"}},
    )

    assert answer == {"email": "a@x.ro", "status": "subscribed"}
    assert last(runner.api).operation == "subscriber.getByEmail"
    assert last(runner.api).params == {"list_id": "5", "email": "a@x.ro"}


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        pytest.param(
            {"operation": "subscriber.saveSubscribe", "params": {}},
            'subscriber.saveSubscribe changes data (effect "write"), so newsman_read does not run'
            " it. This server is read-only.",
            id="a write operation",
        ),
        pytest.param(
            {"operation": "subscriber.getByEmail", "params": {"list_id": 5}},
            "subscriber.getByEmail needs: email. See newsman_describe_operation.",
            id="missing required parameters",
        ),
        pytest.param(
            {"operation": "subscriber.getByEmail", "params": {"list_id": 5, "emial": "a@x.ro"}},
            'subscriber.getByEmail has no parameter "emial". Its parameters: list_id, email.',
            id="an unknown parameter",
        ),
        pytest.param(
            {"operation": "list.all", "params": {"x": 1}},
            'list.all has no parameter "x". Its parameters: none.',
            id="a parameter of an operation that has none",
        ),
        pytest.param(
            {"operation": "list.all", "all": True},
            'list.all is not a paged operation: call it without "all".',
            id='"all" on an operation that is not paged',
        ),
        pytest.param(
            {"operation": "list.all", "params": [1]},
            '"params" must be an object: {"name": value, ...}.',
            id="parameters that are not an object",
        ),
        pytest.param({}, 'Give the operation, as "namespace.method".', id="no operation"),
        pytest.param(
            {"operation": "future.thing"},
            'Unknown operation "future.thing". Find operations with newsman_list_operations.',
            id="an operation this version does not know",
        ),
    ],
)
def test_a_read_that_cannot_be_run_raises_without_calling_the_api(
    runner: Runner, arguments: dict[str, Any], message: str
) -> None:
    assert refused(runner, "newsman_read", arguments) == message
    assert len(runner.api.requests) == 0


def test_a_read_of_an_operation_that_changes_data_points_to_the_write_tool(
    runner: Runner,
) -> None:
    assert refused(runner, "newsman_read", {"operation": "segment.delete"}, allow_writes=True) == (
        'segment.delete changes data (effect "delete"), so newsman_read does not run it.'
        " Use newsman_write."
    )


def test_cuts_a_long_list_to_the_item_limit_and_says_how_many_items_it_had(
    runner: Runner,
) -> None:
    runner.api.always(lambda _: [{"n": n} for n in range(250)])

    cut = call(runner, "newsman_read", {"operation": "list.all"})
    three = call(runner, "newsman_read", {"operation": "list.all", "max_items": 3})
    whole = call(runner, "newsman_read", {"operation": "list.all", "max_items": 250})

    assert cut == {
        "items": [{"n": n} for n in range(100)],
        "returned": 100,
        "in_answer": 250,
        "note": "The list was cut to max_items. Raise max_items (up to 1000) or narrow the call.",
    }
    assert three["items"] == [{"n": 0}, {"n": 1}, {"n": 2}]
    assert three["returned"] == 3
    assert whole == [{"n": n} for n in range(250)]


@pytest.mark.parametrize(
    ("asked", "returned"),
    [
        (3, 3),
        ("3", 3),
        (" 0x10 ", 16),
        (2.9, 2),
        ("2.9", 2),
        (0, 1),
        (-4, 1),
        (99999, 1000),
        (1e300, 1000),
        (10**400, 1000),
        # Not a number: the default.
        (None, 100),
        (True, 100),
        ("abc", 100),
        ("", 100),
        (float("nan"), 100),
        (float("inf"), 100),
        ([3], 100),
    ],
)
def test_takes_the_item_limit_as_a_number_or_a_text_within_its_limits(
    runner: Runner, asked: Any, returned: int
) -> None:
    runner.api.reply(list(range(1500)))

    answer = call(runner, "newsman_read", {"operation": "list.all", "max_items": asked})

    assert answer["items"] == list(range(returned))
    assert answer["returned"] == returned
    assert answer["in_answer"] == 1500


def test_cuts_a_list_too_large_for_one_result_by_size(runner: Runner) -> None:
    runner.api.reply([{"n": n, "text": "x" * 5000} for n in range(50)])
    runner.api.reply([{"text": "x" * 200_000}, {"text": "y"}])
    # The size is counted in bytes: "ț" takes two, so three of these five items fit.
    runner.api.reply(["ț" * 9996] * 5)

    cut = call(runner, "newsman_read", {"operation": "list.all"})
    huge = call(runner, "newsman_read", {"operation": "list.all"})
    wide = call(runner, "newsman_read", {"operation": "list.all"})

    assert len(cut["items"]) == 11
    assert cut["returned"] == 11
    assert cut["in_answer"] == 50
    assert cut["note"] == (
        "The list was cut to fit about 60,000 characters in one result. Narrow the call (a"
        " filter, a date, a smaller page) or read the rest page by page with the paging"
        " parameters of the operation."
    )
    assert len(huge["items"]) == 1
    assert huge["in_answer"] == 2
    assert wide["returned"] == 3
    assert wide["in_answer"] == 5


def test_counts_each_item_with_the_comma_after_it_against_the_size_of_one_result(
    runner: Runner,
) -> None:
    # An item of n characters is n + 2 bytes of JSON (its quotes), and one more for the comma:
    # 30,003 + 29,997 is exactly the 60,000 bytes one result takes, one byte more is too many.
    runner.api.reply(["x" * 30_000, "y" * 29_994]).reply(["x" * 30_000, "y" * 29_995])

    fits = call(runner, "newsman_read", {"operation": "list.all"})
    over = call(runner, "newsman_read", {"operation": "list.all"})

    assert fits == ["x" * 30_000, "y" * 29_994]
    assert over["items"] == ["x" * 30_000]
    assert over["in_answer"] == 2


def test_returns_a_text_or_an_object_longer_than_the_item_limit_as_it_is(runner: Runner) -> None:
    text = "x" * 150
    keys = {f"k{n}": n for n in range(150)}
    runner.api.reply(text).reply(keys)

    assert call(runner, "newsman_read", {"operation": "list.all"}) == text
    assert call(runner, "newsman_read", {"operation": "list.all"}) == keys


def test_returns_a_short_list_an_empty_list_and_what_is_not_a_list_as_they_are(
    runner: Runner,
) -> None:
    runner.api.reply([{"n": 1}]).reply([]).reply({"items": 3}).reply("text").reply(None)

    answers = [call(runner, "newsman_read", {"operation": "list.all"}) for _ in range(5)]

    assert answers == [[{"n": 1}], [], {"items": 3}, "text", None]


def test_a_paged_read_follows_the_pages_up_to_the_item_limit(runner: Runner) -> None:
    def page(request: Any) -> list[dict[str, int]]:
        start, limit = int(request.params["start"]), int(request.params["limit"])

        return [{"n": n} for n in range(start * limit, min(12, (start + 1) * limit))]

    runner.api.always(page)

    some = call(
        runner,
        "newsman_read",
        {"operation": "newsletter.all", "params": {"list_id": 5}, "all": True, "max_items": 4},
    )
    sent = len(runner.api.requests)
    everything = call(
        runner,
        "newsman_read",
        {"operation": "newsletter.all", "params": {"list_id": 5}, "all": True, "max_items": 12},
    )
    one_less = call(
        runner,
        "newsman_read",
        {"operation": "newsletter.all", "params": {"list_id": 5}, "all": True, "max_items": 11},
    )

    # One item more than the limit is asked for, so one call tells whether there is more.
    assert some == {"items": [{"n": n} for n in range(4)], "returned": 4, "more_available": True}
    assert sent == 1
    assert runner.api.requests[0].params == {"list_id": "5", "limit": "5", "start": "0"}
    assert everything == {
        "items": [{"n": n} for n in range(12)],
        "returned": 12,
        "more_available": False,
    }
    assert one_less["returned"] == 11
    assert one_less["more_available"] is True


def test_a_paged_read_walks_several_pages_when_the_largest_page_is_smaller_than_the_limit(
    runner: Runner,
) -> None:
    def page(request: Any) -> list[int]:
        start, limit = int(request.params["start"]), int(request.params["limit"])

        return list(range(start * limit, min(1500, (start + 1) * limit)))

    runner.api.always(page)

    answer = call(
        runner,
        "newsman_read",
        {
            "operation": "subscriber.search",
            "params": {"list_id": 5, "keywords": "", "status": "subscribed"},
            "all": True,
            "max_items": 1000,
        },
    )

    assert answer["items"] == list(range(1000))
    assert answer["more_available"] is True
    assert [request.params["start"] for request in runner.api.requests] == ["0", "1"]
    assert {request.params["limit"] for request in runner.api.requests} == {"1000"}


def test_a_paged_read_is_cut_by_size_and_keeps_to_the_smallest_page_of_the_operation(
    runner: Runner,
) -> None:
    runner.api.reply([{"n": n, "text": "x" * 5000} for n in range(50)])
    runner.api.reply([])

    large = call(
        runner,
        "newsman_read",
        {"operation": "newsletter.all", "params": {"list_id": 5}, "all": True},
    )
    call(
        runner,
        "newsman_read",
        {
            "operation": "transactional.emailHistory",
            "params": {"list_id": 5, "email": "a@x.ro"},
            "all": True,
            "max_items": 3,
        },
    )

    assert len(large["items"]) == 11
    assert large["returned"] == 11
    assert large["more_available"] is True
    assert "cut to fit" in large["note"]
    assert last(runner.api).params["count"] == "50"


def test_an_error_of_newsman_is_the_answer_of_the_tool_not_a_raise(runner: Runner) -> None:
    runner.api.reply_error(121, "Could not load subscriber")
    runner.api.reply_error(403, "Invalid API Key")

    plain = call(
        runner,
        "newsman_read",
        {"operation": "subscriber.getByEmail", "params": {"list_id": 5, "email": "a@x.ro"}},
    )
    paged = call(
        runner,
        "newsman_read",
        {"operation": "newsletter.all", "params": {"list_id": 5}, "all": True},
    )

    assert plain == {
        "error": "Could not load subscriber",
        "code": 121,
        "operation": "subscriber.getByEmail",
    }
    assert paged == {"error": "Invalid API Key", "code": 403, "operation": "newsletter.all"}


def test_a_failure_to_reach_newsman_is_the_answer_of_the_tool_too(runner: Runner) -> None:
    quick = runner.client(max_retries=0)
    quick.api.fail("connect ECONNREFUSED", connection_failed=True, code="ConnectionRefusedError")
    quick.api.reply_raw(200, "<html>not JSON</html>")

    unreachable = call(quick, "newsman_read", {"operation": "list.all"})
    unreadable = call(quick, "newsman_read", {"operation": "list.all"})

    assert unreachable == {"error": "connect ECONNREFUSED"}
    assert list(unreadable) == ["error"]
    assert unreadable["error"] != ""


def test_a_failure_that_is_not_of_the_sdk_is_raised_as_it_is(runner: Runner) -> None:
    def broken(request: object) -> Any:
        raise RuntimeError("not ours")

    runner.api.reply_with(broken)

    error = runner.raises(
        lambda _: tools_of(runner).call("newsman_read", {"operation": "list.all"})
    )

    assert isinstance(error, RuntimeError)


def test_refuses_an_operation_outside_the_allow_patterns(runner: Runner) -> None:
    assert refused(runner, "newsman_read", {"operation": "list.all"}, allow=["subscriber.*"]) == (
        "list.all is not among the operations this server offers."
    )
    assert len(runner.api.requests) == 0


# -- newsman_write ---------------------------------------------------------------------------------


def test_a_delete_without_confirm_raises_and_explains_how_to_confirm(runner: Runner) -> None:
    assert refused(runner, "newsman_write", DELETE, allow_writes=True) == (
        'Not run: segment.delete has the effect "delete" (it removes data, unsubscribes or'
        ' cancels). Call again with "confirm": true only if the user asked for exactly this.'
    )
    assert refused(runner, "newsman_write", {**DELETE, "confirm": False}, allow_writes=True) != ""
    assert len(runner.api.requests) == 0


def test_a_send_without_confirm_raises_and_says_it_sends_messages(runner: Runner) -> None:
    arguments = {"operation": "newsletter.confirm", "params": {"newsletter_id": 7}}

    assert refused(runner, "newsman_write", arguments, allow_writes=True) == (
        'Not run: newsletter.confirm has the effect "send" (it makes NewsMAN send messages to'
        ' people). Call again with "confirm": true only if the user asked for exactly this.'
    )
    assert len(runner.api.requests) == 0


def test_a_dry_run_sends_nothing_and_shows_what_would_be_sent(runner: Runner) -> None:
    plain = call(
        runner,
        "newsman_write",
        {
            "operation": "subscriber.saveSubscribe",
            "params": {"list_id": 5, "email": "a@newsman.dev", "ip": "0.0.0.0"},
            "dry_run": True,
        },
        allow_writes=True,
    )
    delete = call(
        runner, "newsman_write", {**DELETE, "dry_run": True, "confirm": True}, allow_writes=True
    )

    assert plain == {
        "dry_run": True,
        "sent": False,
        "operation": "subscriber.saveSubscribe",
        "effect": "write",
        "needs_confirm": False,
        "params": {
            "list_id": 5,
            "email": "a@newsman.dev",
            "ip": "0.0.0.0",
            "firstname": None,
            "lastname": None,
            "props": None,
        },
    }
    assert delete == {
        "dry_run": True,
        "sent": False,
        "operation": "segment.delete",
        "effect": "delete",
        "needs_confirm": True,
        "params": {"segment_id": 9},
    }
    assert len(runner.api.requests) == 0


def test_a_write_of_an_operation_that_only_reads_raises(runner: Runner) -> None:
    assert refused(runner, "newsman_write", {"operation": "list.all"}, allow_writes=True) == (
        "list.all only reads: use newsman_read."
    )


@pytest.mark.parametrize(
    ("flag", "value", "kind"),
    [
        ("confirm", "true", "string"),
        ("confirm", 1, "number"),
        ("confirm", None, "null"),
        ("dry_run", "true", "string"),
        ("dry_run", 1, "number"),
        ("dry_run", 1.0, "number"),
        ("dry_run", "false", "string"),
        ("dry_run", None, "null"),
        ("dry_run", [True], "object"),
        ("dry_run", {"a": 1}, "object"),
    ],
)
def test_a_flag_that_is_not_a_boolean_raises_and_nothing_is_sent(
    runner: Runner, flag: str, value: object, kind: str
) -> None:
    assert refused(
        runner, "newsman_write", {**DELETE, "confirm": True, flag: value}, allow_writes=True
    ) == (f'"{flag}" must be the JSON value true or false, not {kind}. Nothing was sent.')
    assert len(runner.api.requests) == 0


def test_sends_a_confirmed_delete(runner: Runner) -> None:
    runner.api.reply(True)

    answer = call(runner, "newsman_write", {**DELETE, "confirm": True}, allow_writes=True)

    assert answer == {"operation": "segment.delete", "result": True}
    assert last(runner.api).operation == "segment.delete"
    assert last(runner.api).params == {"segment_id": 9}


def test_a_plain_write_needs_no_confirmation_and_fills_the_parameters_that_may_be_null(
    runner: Runner,
) -> None:
    runner.api.reply(77)

    answer = call(
        runner,
        "newsman_write",
        {
            "operation": "subscriber.saveSubscribe",
            "params": {"list_id": 5, "email": "a@newsman.dev", "ip": "0.0.0.0"},
        },
        allow_writes=True,
    )

    assert answer == {"operation": "subscriber.saveSubscribe", "result": 77}
    assert last(runner.api).params == {
        "list_id": 5,
        "email": "a@newsman.dev",
        "ip": "0.0.0.0",
        "firstname": None,
        "lastname": None,
        "props": None,
    }


def test_an_error_of_newsman_on_a_write_is_the_answer_of_the_tool(runner: Runner) -> None:
    runner.api.reply_error(404, "Segment not found")

    answer = call(runner, "newsman_write", {**DELETE, "confirm": True}, allow_writes=True)

    assert answer == {"error": "Segment not found", "code": 404, "operation": "segment.delete"}
    assert len(runner.api.requests) == 1


def test_refuses_a_write_outside_the_allow_patterns(runner: Runner) -> None:
    message = refused(
        runner,
        "newsman_write",
        {**DELETE, "confirm": True},
        allow_writes=True,
        allow=["subscriber.*"],
    )

    assert message == "segment.delete is not among the operations this server offers."
    assert len(runner.api.requests) == 0


# -- the tools as methods --------------------------------------------------------------------------


def test_read_as_a_method_takes_the_arguments_by_name(runner: Runner) -> None:
    runner.api.reply({"email": "a@x.ro"})
    runner.api.reply(list(range(250)))
    runner.api.reply([{"n": 1}, {"n": 2}, {"n": 3}])
    tools = tools_of(runner)

    one = runner.run(
        lambda _: tools.read("subscriber.getByEmail", {"list_id": 5, "email": "a@x.ro"})
    )
    cut = runner.run(lambda _: tools.read(operation="list.all", max_items=2))
    paged = runner.run(
        lambda _: tools.read("newsletter.all", {"list_id": 5}, all=True, max_items=2)
    )

    assert one == {"email": "a@x.ro"}
    assert cut["items"] == [0, 1]
    assert cut["in_answer"] == 250
    assert paged == {"items": [{"n": 1}, {"n": 2}], "returned": 2, "more_available": True}
    assert last(runner.api).params["limit"] == "3"


def test_write_as_a_method_asks_for_the_confirmation_by_name(runner: Runner) -> None:
    runner.api.reply(True)
    tools = tools_of(runner, allow_writes=True)

    unconfirmed = runner.raises(lambda _: tools.write("segment.delete", {"segment_id": 9}))
    loose = runner.raises(lambda _: tools.write("segment.delete", {"segment_id": 9}, confirm="yes"))
    dry = runner.run(lambda _: tools.write("segment.delete", {"segment_id": 9}, dry_run=True))
    sent_before = len(runner.api.requests)
    done = runner.run(lambda _: tools.write("segment.delete", {"segment_id": 9}, confirm=True))

    assert isinstance(unconfirmed, ToolError)
    assert str(unconfirmed).startswith('Not run: segment.delete has the effect "delete"')
    assert isinstance(loose, ToolError)
    assert str(loose) == (
        '"confirm" must be the JSON value true or false, not string. Nothing was sent.'
    )
    assert dry["dry_run"] is True
    assert dry["params"] == {"segment_id": 9}
    assert sent_before == 0
    assert done == {"operation": "segment.delete", "result": True}


def test_the_methods_refuse_what_call_refuses(runner: Runner) -> None:
    read_only = tools_of(runner)
    narrowed = tools_of(runner, allow_writes=True, allow=["subscriber.*"])

    no_write_tool = runner.raises(
        lambda _: read_only.write("segment.delete", {"segment_id": 9}, confirm=True)
    )
    hidden = runner.raises(lambda _: narrowed.read("list.all"))
    wrong_tool = runner.raises(lambda _: narrowed.read("subscriber.saveSubscribe"))

    assert isinstance(no_write_tool, ToolError)
    assert str(no_write_tool) == "Unknown tool: newsman_write"
    assert isinstance(hidden, ToolError)
    assert str(hidden) == "list.all is not among the operations this server offers."
    assert isinstance(wrong_tool, ToolError)
    assert str(wrong_tool).endswith(" Use newsman_write.")
    assert len(runner.api.requests) == 0


# -- the settings ----------------------------------------------------------------------------------


def test_each_kind_of_tools_takes_only_its_own_client(runner: Runner) -> None:
    other: Any = AgentTools if runner.kind == "async" else AsyncAgentTools

    with pytest.raises(InvalidArgumentError) as raised:
        other(runner.newsman)

    assert str(raised.value) == (
        "AgentTools takes a Newsman client. For an AsyncNewsman client use AsyncAgentTools."
        if runner.kind == "async"
        else "AsyncAgentTools takes an AsyncNewsman client. For a Newsman client use AgentTools."
    )


@pytest.mark.parametrize("allow_writes", ["true", "false", 1, 0, None])
def test_allow_writes_must_be_a_real_boolean(runner: Runner, allow_writes: Any) -> None:
    with pytest.raises(InvalidArgumentError, match="allow_writes must be True or False"):
        tools_of(runner, allow_writes=allow_writes)


@pytest.mark.parametrize("allow", ["subscriber.*", b"list.all", ["list.all", 5], {"a": 1}, 5, None])
def test_allow_must_be_a_list_of_texts(runner: Runner, allow: Any) -> None:
    with pytest.raises(InvalidArgumentError, match="allow must be a list of patterns"):
        tools_of(runner, allow=allow)


def test_allow_takes_any_iterable_and_leaves_out_blank_patterns(runner: Runner) -> None:
    from_generator = tools_of(runner, allow=(pattern for pattern in [" list.all ", "", "  "]))
    from_tuple = tools_of(runner, allow=("*",))
    blank = tools_of(runner, allow=["", " "])

    assert [entry["operation"] for entry in from_generator.list_operations()["operations"]] == [
        "list.all"
    ]
    assert from_tuple.list_operations()["count"] == blank.list_operations()["count"] > 200
    # Only blank patterns: nothing was narrowed.
    assert "offers only a part of the API" not in blank.instructions()


@pytest.mark.parametrize(
    ("pattern", "operation", "expected"),
    [
        ("list.all", "list.all", True),
        ("list.*", "list.all", True),
        ("*", "list.all", True),
        ("list.*", "newsletter.all", False),
        ("list", "list.all", False),
        ("lis.*", "list.all", False),
        ("list.a*", "list.all", False),
        (".*", "list.all", False),
        ("", "list.all", False),
    ],
)
def test_pattern_matches(pattern: str, operation: str, expected: bool) -> None:
    assert pattern_matches(pattern, operation) is expected
