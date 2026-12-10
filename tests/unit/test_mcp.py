"""The MCP server: the protocol, the four tools and what an agent may do with them."""

from __future__ import annotations

import io
import json
from typing import Any, NamedTuple

import pytest

from newsman import AsyncNewsman, InvalidArgumentError, __version__
from newsman.mcp import MCP_PROTOCOL_VERSIONS, McpServer, pattern_matches
from newsman.testing import MockApi

from .helpers import last


def server(api: MockApi | None = None, **options: Any) -> tuple[MockApi, McpServer]:
    mock = api or MockApi()

    return mock, McpServer(mock.client(), **options)


def mcp_of(api: MockApi | None = None, **options: Any) -> McpServer:
    return server(api, **options)[1]


def rpc(mcp: McpServer, method: str, params: Any = None, id: Any = 1) -> Any:
    """Sends one JSON-RPC request and gives the decoded response."""
    message: dict[str, Any] = {"jsonrpc": "2.0", "id": id, "method": method}
    if params is not None:
        message["params"] = params

    return json.loads(mcp.handle(json.dumps(message)) or "null")


class Answer(NamedTuple):
    """The decoded content of a tool call, with whether it is an error."""

    value: Any
    is_error: bool
    response: Any


def tool(mcp: McpServer, name: str, arguments: dict[str, Any] | None = None) -> Answer:
    response = rpc(mcp, "tools/call", {"name": name, "arguments": arguments or {}})
    result = response["result"]

    return Answer(json.loads(result["content"][0]["text"]), result.get("isError") is True, response)


# -- the protocol ----------------------------------------------------------------------------------


def test_answers_initialize_with_the_requested_protocol_version_and_the_server_info() -> None:
    response = rpc(mcp_of(), "initialize", {"protocolVersion": "2025-03-26"}, "a1")

    assert response["jsonrpc"] == "2.0"
    assert response["id"] == "a1"
    assert response["result"]["protocolVersion"] == "2025-03-26"
    assert response["result"]["capabilities"] == {"tools": {"listChanged": False}}
    assert response["result"]["serverInfo"] == {
        "name": "newsman",
        "title": "NewsMAN",
        "version": __version__,
    }


def test_says_so_when_it_is_read_only() -> None:
    instructions = rpc(mcp_of(), "initialize", {})["result"]["instructions"]

    assert "This server is read-only" in instructions
    assert "newsman_write" not in instructions


def test_asks_for_confirmation_when_it_may_write_and_falls_back_to_a_version_it_knows() -> None:
    result = rpc(mcp_of(allow_writes=True), "initialize", {"protocolVersion": "1999-01-01"})[
        "result"
    ]

    assert result["protocolVersion"] == "2025-06-18"
    assert result["protocolVersion"] == MCP_PROTOCOL_VERSIONS[0]
    assert 'they need "confirm": true' in result["instructions"]
    assert '"dry_run": true' in result["instructions"]


def test_points_at_list_all_only_when_it_is_offered() -> None:
    assert (
        'get the lists with newsman_read {"operation": "list.all"}'
        in rpc(mcp_of(), "initialize", {})["result"]["instructions"]
    )
    narrowed = rpc(mcp_of(allow=["subscriber.*"]), "initialize", {})["result"]["instructions"]
    assert "ask the user for it." in narrowed
    assert "offers only a part of the API" in narrowed


def test_gives_no_answer_to_a_notification_known_or_not() -> None:
    mcp = mcp_of()

    assert mcp.handle('{"jsonrpc":"2.0","method":"notifications/initialized"}') is None
    assert mcp.handle('{"jsonrpc":"2.0","method":"notifications/whatever"}') is None
    assert mcp.handle('{"jsonrpc":"2.0","method":"nope/nope"}') is None


def test_answers_a_ping_with_an_empty_result_and_the_same_id() -> None:
    assert (
        mcp_of().handle('{"jsonrpc":"2.0","id":7,"method":"ping"}')
        == '{"jsonrpc":"2.0","id":7,"result":{}}'
    )


@pytest.mark.parametrize(
    ("message", "code"),
    [
        pytest.param("{not json", -32700, id="invalid JSON"),
        pytest.param("[1,2]", -32600, id="a message that is not an object"),
        pytest.param('{"jsonrpc":"2.0","id":1}', -32600, id="a request without a method"),
        pytest.param(
            '{"jsonrpc":"2.0","id":{},"method":"ping"}', -32600, id="an id that is an object"
        ),
        pytest.param(
            '{"jsonrpc":"2.0","id":1,"method":"nope/nope"}', -32601, id="an unknown method"
        ),
        pytest.param(
            '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}',
            -32602,
            id="a tool call without a name",
        ),
        pytest.param(
            '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"nope"}}',
            -32602,
            id="an unknown tool",
        ),
    ],
)
def test_is_a_json_rpc_error(message: str, code: int) -> None:
    response = json.loads(mcp_of().handle(message) or "null")

    assert response["error"]["code"] == code
    assert "result" not in response


def test_serves_a_stream_of_messages_line_by_line_on_one_line_each() -> None:
    mcp = mcp_of(MockApi().reply([{"list_id": 5, "list_name": "Line\nbreak"}]))
    source = io.StringIO(
        "\n".join(
            [
                '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}',
                '{"jsonrpc":"2.0","method":"notifications/initialized"}',
                "",
                '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"newsman_read",'
                '"arguments":{"operation":"list.all"}}}',
                '{"jsonrpc":"2.0","id":3,"method":"ping"}',
            ]
        )
    )
    out = io.StringIO()

    mcp.run(source, out)
    lines = out.getvalue().rstrip("\n").split("\n")

    assert len(lines) == 3
    assert [json.loads(line)["id"] for line in lines] == [1, 2, 3]
    assert json.loads(json.loads(lines[1])["result"]["content"][0]["text"]) == [
        {"list_id": 5, "list_name": "Line\nbreak"}
    ]


# -- the protocol: what Python adds ----------------------------------------------------------------


def test_the_same_answers_byte_for_byte_as_the_other_sdks() -> None:
    mcp = mcp_of()

    assert mcp.handle("{not json") == (
        '{"jsonrpc":"2.0","id":null,"error":{"code":-32700,"message":"Parse error"}}'
    )
    assert mcp.handle('{"jsonrpc":"2.0","id":"a","method":"nope/nope"}') == (
        '{"jsonrpc":"2.0","id":"a","error":{"code":-32601,"message":"Method not found: nope/nope"}}'
    )
    assert mcp.handle('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}') == (
        '{"jsonrpc":"2.0","id":1,"error":{"code":-32602,'
        '"message":"Invalid params: the tool name is missing"}}'
    )
    assert mcp.handle(
        '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"nope"}}'
    ) == ('{"jsonrpc":"2.0","id":1,"error":{"code":-32602,"message":"Unknown tool: nope"}}')
    assert mcp.handle(
        '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":'
        '{"name":"newsman_read","arguments":{"operation":"list.al"}}}'
    ) == (
        '{"jsonrpc":"2.0","id":2,"result":{"content":[{"type":"text","text":'
        '"{\\"error\\":\\"Unknown operation \\\\\\"list.al\\\\\\".'
        ' Did you mean \\\\\\"list.all\\\\\\"?'
        ' Find operations with newsman_list_operations.\\"}"}],"isError":true}}'
    )


def test_writes_text_as_it_is_not_as_escapes() -> None:
    mcp = mcp_of(MockApi().reply({"name": "Ștefan Țăran"}))

    line = mcp.handle(
        '{"jsonrpc":"2.0","id":"é","method":"tools/call","params":'
        '{"name":"newsman_read","arguments":{"operation":"list.all"}}}'
    )

    assert line is not None
    assert '"id":"é"' in line
    assert "Ștefan Țăran" in line


@pytest.mark.parametrize(
    ("id", "echoed"),
    [("null", "null"), ("7.0", "7"), ("1e2", "100"), ('"7"', '"7"'), ("-3", "-3")],
)
def test_takes_an_id_that_is_null_a_text_or_a_whole_number(id: str, echoed: str) -> None:
    assert mcp_of().handle(f'{{"jsonrpc":"2.0","id":{id},"method":"ping"}}') == (
        f'{{"jsonrpc":"2.0","id":{echoed},"result":{{}}}}'
    )


@pytest.mark.parametrize("id", ["7.5", "true", "false", "[1]", "{}"])
def test_refuses_an_id_of_another_kind(id: str) -> None:
    response = json.loads(
        mcp_of().handle(f'{{"jsonrpc":"2.0","id":{id},"method":"ping"}}') or "null"
    )

    assert response == {
        "jsonrpc": "2.0",
        "id": None,
        "error": {"code": -32600, "message": "Invalid request"},
    }


@pytest.mark.parametrize(
    "message",
    ["NaN", '{"jsonrpc":"2.0","id":1,"method":"ping","params":{"x":Infinity}}', "", "[" * 100000],
)
def test_text_that_is_not_json_is_a_parse_error(message: str) -> None:
    response = json.loads(mcp_of().handle(message) or "null")

    assert response["error"] == {"code": -32700, "message": "Parse error"}
    assert response["id"] is None


def test_a_message_whose_method_is_not_a_text_is_refused() -> None:
    response = json.loads(mcp_of().handle('{"jsonrpc":"2.0","id":1,"method":5}') or "null")

    assert response["error"]["code"] == -32600


def test_parameters_that_are_not_an_object_are_read_as_none() -> None:
    mcp = mcp_of()

    assert rpc(mcp, "initialize", [1])["result"]["protocolVersion"] == MCP_PROTOCOL_VERSIONS[0]
    assert rpc(mcp, "tools/call", [1])["error"]["code"] == -32602
    listed = rpc(mcp, "tools/call", {"name": "newsman_list_operations", "arguments": [1]})
    assert json.loads(listed["result"]["content"][0]["text"])["count"] > 100


def test_answers_a_request_under_notifications_with_an_empty_result() -> None:
    assert rpc(mcp_of(), "notifications/whatever") == {"jsonrpc": "2.0", "id": 1, "result": {}}


def test_a_failure_that_is_not_of_newsman_is_an_internal_error_that_names_only_its_kind() -> None:
    def broken(request: object) -> Any:
        raise RuntimeError("secret detail")

    api, mcp = server(MockApi().reply_with(broken).reply_with(broken))
    message = (
        '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":'
        '{"name":"newsman_read","arguments":{"operation":"list.all"}}}'
    )

    assert mcp.handle(message) == (
        '{"jsonrpc":"2.0","id":4,"error":{"code":-32603,"message":"Internal error: RuntimeError"}}'
    )
    # The same as a notification: nothing is answered.
    assert mcp.handle(message.replace('"id":4,', "")) is None
    assert len(api.requests) == 2


def test_a_number_that_is_not_finite_is_written_as_null() -> None:
    mcp = mcp_of(MockApi().reply_raw(200, '{"rate": 1e999, "rates": [-1e999, 0.5]}'))

    value = tool(mcp, "newsman_read", {"operation": "list.all"}).value

    assert value == {"rate": None, "rates": [None, 0.5]}


def test_writes_text_as_it_is_also_in_an_answer_with_a_number_that_is_not_finite() -> None:
    mcp = mcp_of(MockApi().reply_raw(200, '{"name": "Ștefan Țăran", "rate": 1e999}'))

    line = mcp.handle(
        '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":'
        '{"name":"newsman_read","arguments":{"operation":"list.all"}}}'
    )

    assert line is not None
    assert "Ștefan Țăran" in line
    assert '\\"rate\\":null' in line


def test_half_a_surrogate_pair_is_written_as_its_escape_so_the_line_is_valid_utf_8() -> None:
    line = mcp_of().handle(
        '{"jsonrpc":"2.0","id":"\\ud83d","method":"tools/call","params":'
        '{"name":"newsman_describe_operation","arguments":{"operation":"x\\udc00"}}}'
    )

    assert line is not None
    line.encode("utf-8")
    assert '"id":"\\ud83d"' in line
    assert json.loads(line)["id"] == "\ud83d"
    assert "x\\\\udc00" in line


def test_run_skips_blank_lines_takes_any_lines_and_flushes_after_each_answer() -> None:
    class Output:
        def __init__(self) -> None:
            self.events: list[str] = []

        def write(self, text: str) -> None:
            self.events.append(text)

        def flush(self) -> None:
            self.events.append("<flush>")

    out = Output()
    lines = [
        '{"jsonrpc":"2.0","id":1,"method":"ping"}\r\n',
        "   \n",
        "\ufeff\n",
        '{"jsonrpc":"2.0","method":"notifications/initialized"}\n',
        '{"jsonrpc":"2.0","id":2,"method":"ping"}',
    ]

    mcp_of().run(iter(lines), out)

    assert out.events == [
        '{"jsonrpc":"2.0","id":1,"result":{}}\n',
        "<flush>",
        '{"jsonrpc":"2.0","id":2,"result":{}}\n',
        "<flush>",
    ]


def test_run_writes_to_an_output_that_has_no_flush() -> None:
    class Output:
        def __init__(self) -> None:
            self.text = ""

        def write(self, text: str) -> None:
            self.text += text

    out = Output()
    mcp_of().run(['{"jsonrpc":"2.0","id":1,"method":"ping"}'], out)

    assert out.text == '{"jsonrpc":"2.0","id":1,"result":{}}\n'


def test_takes_only_the_blocking_client_and_checked_settings() -> None:
    api = MockApi()

    with pytest.raises(InvalidArgumentError, match="McpServer takes a Newsman client"):
        McpServer(api.async_client())  # type: ignore[arg-type]
    with pytest.raises(InvalidArgumentError, match="allow_writes must be True or False"):
        McpServer(api.client(), allow_writes="false")  # type: ignore[arg-type]
    with pytest.raises(InvalidArgumentError, match="allow must be a list of patterns"):
        McpServer(api.client(), allow="subscriber.*")
    assert isinstance(api.async_client(), AsyncNewsman)


# -- the tools -------------------------------------------------------------------------------------


def test_the_tools_are_three_on_a_read_only_server() -> None:
    tools = rpc(mcp_of(), "tools/list")["result"]["tools"]

    assert [entry["name"] for entry in tools] == [
        "newsman_list_operations",
        "newsman_describe_operation",
        "newsman_read",
    ]


def test_the_tools_include_the_write_tool_on_a_server_that_may_write() -> None:
    tools = rpc(mcp_of(allow_writes=True), "tools/list")["result"]["tools"]

    assert "newsman_write" in [entry["name"] for entry in tools]
    assert tools[3]["annotations"] == {
        "readOnlyHint": False,
        "destructiveHint": True,
        "idempotentHint": False,
        "openWorldHint": True,
    }


def test_the_tools_are_annotated_and_have_input_schemas() -> None:
    tools = rpc(mcp_of(allow_writes=True), "tools/list")["result"]["tools"]

    for entry in tools:
        assert list(entry) == ["name", "title", "description", "inputSchema", "annotations"]
        assert entry["title"] != ""
        assert len(entry["description"]) > 40
        assert entry["inputSchema"]["type"] == "object"
        assert isinstance(entry["inputSchema"]["properties"], dict)
        assert entry["inputSchema"]["additionalProperties"] is False
    assert tools[0]["annotations"]["readOnlyHint"] is True
    assert tools[2]["inputSchema"]["required"] == ["operation"]


def test_the_tools_say_what_they_do_to_an_agent() -> None:
    """The three read tools change nothing, and only "read" calls NewsMAN."""
    tools = rpc(mcp_of(), "tools/list")["result"]["tools"]

    assert tools[0]["annotations"] == {"readOnlyHint": True, "openWorldHint": False}
    assert tools[1]["annotations"] == {"readOnlyHint": True, "openWorldHint": False}
    assert tools[2]["annotations"] == {"readOnlyHint": True, "openWorldHint": True}
    # The parameters of an operation are its own: any name must pass the schema.
    assert tools[2]["inputSchema"]["properties"]["params"]["additionalProperties"] is True


def test_the_write_tool_does_not_exist_on_a_read_only_server() -> None:
    api, mcp = server()
    response = rpc(
        mcp,
        "tools/call",
        {
            "name": "newsman_write",
            "arguments": {
                "operation": "segment.delete",
                "params": {"segment_id": 1},
                "confirm": True,
            },
        },
    )

    assert response["error"]["code"] == -32602
    assert len(api.requests) == 0


# -- newsman_list_operations -----------------------------------------------------------------------


def test_list_operations_lists_a_namespace() -> None:
    value = tool(mcp_of(), "newsman_list_operations", {"namespace": "segment"}).value

    assert value["count"] == len(value["operations"])
    assert all(entry["operation"].startswith("segment.") for entry in value["operations"])
    assert {
        "operation": "segment.delete",
        "effect": "delete",
        "summary": "Removes a segment from the database",
    } in value["operations"]


def test_list_operations_filters_by_effect_and_by_search_text() -> None:
    value = tool(mcp_of(), "newsman_list_operations", {"effect": "send", "search": "SMS"}).value

    assert value["count"] > 0
    assert all(entry["effect"] == "send" for entry in value["operations"])


def test_list_operations_keeps_only_the_operations_whose_name_or_summary_has_the_search_text() -> (
    None
):
    everything = tool(mcp_of(), "newsman_list_operations", {}).value
    value = tool(mcp_of(), "newsman_list_operations", {"search": "SMS"}).value

    assert value["count"] > 0
    assert value["count"] < everything["count"]
    for entry in value["operations"]:
        assert "sms" in f"{entry['operation']} {entry['summary']}".lower()


def test_list_operations_an_unknown_namespace_is_a_tool_error() -> None:
    answer = tool(mcp_of(), "newsman_list_operations", {"namespace": "nope"})

    assert answer.is_error is True
    assert 'Unknown namespace "nope".' in answer.value["error"]


def test_list_operations_shows_only_the_operations_an_allow_list_offers() -> None:
    value = tool(mcp_of(allow=["list.all", " subscriber.* ", ""]), "newsman_list_operations").value
    names = [entry["operation"] for entry in value["operations"]]

    assert "list.all" in names
    assert "subscriber.getByEmail" in names
    assert all(name == "list.all" or name.startswith("subscriber.") for name in names)


# -- newsman_describe_operation --------------------------------------------------------------------


def test_describe_operation_says_a_delete_operation_needs_confirmation() -> None:
    value = tool(
        mcp_of(allow_writes=True), "newsman_describe_operation", {"operation": "segment.delete"}
    ).value

    assert value["operation"] == "segment.delete"
    assert value["effect"] == "delete"
    assert value["call_with"] == "newsman_write"
    assert value["needs_confirm"] is True
    assert value["params"]["segment_id"]["required"] is True
    assert list(value) == [
        "operation",
        "effect",
        "call_with",
        "needs_confirm",
        "summary",
        "description",
        "notes",
        "params",
        "returns",
        "errors",
        "rate_limit",
        "paged",
        "deprecated",
    ]


def test_describe_operation_says_a_write_is_not_available_on_a_read_only_server() -> None:
    value = tool(mcp_of(), "newsman_describe_operation", {"operation": "segment.delete"}).value

    assert value["call_with"] == "not available: this server is read-only"


def test_describe_operation_points_a_paged_read_operation_to_the_read_tool() -> None:
    value = tool(mcp_of(), "newsman_describe_operation", {"operation": "subscriber.search"}).value

    assert value["effect"] == "read"
    assert value["call_with"] == "newsman_read"
    assert value["needs_confirm"] is False
    assert value["paged"] is True


def test_describe_operation_gives_the_notes_from_practice() -> None:
    value = tool(
        mcp_of(), "newsman_describe_operation", {"operation": "subscriber.saveSubscribe"}
    ).value

    assert "127.0.0.1" in " ".join(value["notes"])


def test_describe_operation_suggests_the_operation_for_a_mistyped_one() -> None:
    answer = tool(mcp_of(), "newsman_describe_operation", {"operation": "list.al"})

    assert answer.is_error is True
    assert answer.value["error"] == (
        'Unknown operation "list.al". Did you mean "list.all"?'
        " Find operations with newsman_list_operations."
    )


# -- newsman_read ----------------------------------------------------------------------------------


def test_read_calls_a_read_operation_and_returns_the_result() -> None:
    api, mcp = server(MockApi().reply({"email": "a@x.ro", "status": "subscribed"}))
    answer = tool(
        mcp,
        "newsman_read",
        {"operation": "subscriber.getByEmail", "params": {"list_id": 5, "email": "a@x.ro"}},
    )

    assert answer.is_error is False
    assert "isError" not in answer.response["result"]
    assert answer.value == {"email": "a@x.ro", "status": "subscribed"}
    assert last(api).operation == "subscriber.getByEmail"
    assert last(api).params == {"list_id": "5", "email": "a@x.ro"}


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        pytest.param(
            {"operation": "subscriber.saveSubscribe", "params": {}},
            'changes data (effect "write"), so newsman_read does not run it.'
            " This server is read-only.",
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
            {"operation": "list.all", "all": True},
            'list.all is not a paged operation: call it without "all".',
            id='"all" on an operation that is not paged',
        ),
        pytest.param(
            {"operation": "list.all", "params": [1]},
            '"params" must be an object',
            id="parameters that are not an object",
        ),
        pytest.param({}, 'Give the operation, as "namespace.method".', id="no operation"),
        pytest.param(
            {"operation": "future.thing"},
            'Unknown operation "future.thing".',
            id="an operation this version does not know",
        ),
    ],
)
def test_read_refuses_without_calling_the_api(arguments: dict[str, Any], message: str) -> None:
    api, mcp = server()
    answer = tool(mcp, "newsman_read", arguments)

    assert answer.is_error is True
    assert message in answer.value["error"]
    assert len(api.requests) == 0


def test_read_points_to_the_write_tool_on_a_server_that_may_write() -> None:
    value = tool(mcp_of(allow_writes=True), "newsman_read", {"operation": "segment.delete"}).value

    assert "Use newsman_write." in value["error"]


def test_read_cuts_a_long_list_and_says_how_many_items_it_had() -> None:
    mcp = mcp_of(MockApi().reply([{"n": n} for n in range(250)]))
    value = tool(mcp, "newsman_read", {"operation": "list.all"}).value

    assert len(value["items"]) == 100
    assert value["returned"] == 100
    assert value["in_answer"] == 250
    assert "Raise max_items (up to 1000)" in value["note"]


def test_read_takes_max_items_within_its_limits() -> None:
    numbers = list(range(1500))
    three = tool(
        mcp_of(MockApi().reply(numbers)), "newsman_read", {"operation": "list.all", "max_items": 3}
    )
    most = tool(
        mcp_of(MockApi().reply(numbers)),
        "newsman_read",
        {"operation": "list.all", "max_items": 99999},
    )

    assert three.value["items"] == [0, 1, 2]
    assert len(most.value["items"]) == 1000


def test_read_takes_max_items_written_as_a_text_too() -> None:
    """Some clients send every argument as text."""
    three = tool(
        mcp_of(MockApi().reply(list(range(1500)))),
        "newsman_read",
        {"operation": "list.all", "max_items": "3"},
    )

    assert three.value["items"] == [0, 1, 2]


def test_read_cuts_a_list_too_large_for_one_result_by_size_and_still_says_how_many_it_had() -> None:
    mcp = mcp_of(MockApi().reply([{"n": n, "text": "x" * 5000} for n in range(50)]))
    value = tool(mcp, "newsman_read", {"operation": "list.all"}).value

    assert len(value["items"]) > 5
    assert len(value["items"]) < 15
    assert value["returned"] == len(value["items"])
    assert value["in_answer"] == 50
    assert "cut to fit about 60,000 characters" in value["note"]


def test_read_still_returns_one_huge_item() -> None:
    mcp = mcp_of(MockApi().reply([{"text": "x" * 200_000}, {"text": "y"}]))
    value = tool(mcp, "newsman_read", {"operation": "list.all"}).value

    assert len(value["items"]) == 1
    assert value["in_answer"] == 2


def test_read_returns_a_short_list_an_empty_list_and_an_object_as_they_are() -> None:
    mcp = mcp_of(MockApi().reply([{"n": 1}]).reply([]).reply({"items": 3}))

    assert tool(mcp, "newsman_read", {"operation": "list.all"}).value == [{"n": 1}]
    assert tool(mcp, "newsman_read", {"operation": "list.all"}).value == []
    assert tool(mcp, "newsman_read", {"operation": "list.all"}).value == {"items": 3}


def test_a_paged_read_stops_at_the_item_limit_and_says_more_is_available() -> None:
    """It asks for one item more than the limit, so one call tells whether there is more."""
    api = MockApi().always(lambda request: [{"n": n} for n in range(int(request.params["limit"]))])
    value = tool(
        mcp_of(api),
        "newsman_read",
        {"operation": "newsletter.all", "params": {"list_id": 5}, "all": True, "max_items": 4},
    ).value

    assert value["returned"] == 4
    assert value["more_available"] is True
    assert len(value["items"]) == 4
    assert len(api.requests) == 1
    assert api.requests[0].params["limit"] == "5"


def test_a_paged_read_says_when_there_is_no_more() -> None:
    api = MockApi().reply([{"n": 1}, {"n": 2}])
    value = tool(
        mcp_of(api),
        "newsman_read",
        {"operation": "newsletter.all", "params": {"list_id": 5}, "all": True},
    ).value

    assert value == {"items": [{"n": 1}, {"n": 2}], "returned": 2, "more_available": False}


def test_a_paged_read_too_large_for_one_result_is_cut_by_size_and_says_more_is_available() -> None:
    api = MockApi().reply([{"n": n, "text": "x" * 5000} for n in range(50)])
    value = tool(
        mcp_of(api),
        "newsman_read",
        {"operation": "newsletter.all", "params": {"list_id": 5}, "all": True},
    ).value

    assert len(value["items"]) < 15
    assert value["more_available"] is True
    assert "cut to fit" in value["note"]


def test_a_paged_read_never_asks_for_less_than_the_smallest_page_the_operation_takes() -> None:
    api = MockApi().reply([])
    tool(
        mcp_of(api),
        "newsman_read",
        {
            "operation": "transactional.emailHistory",
            "params": {"list_id": 5, "email": "a@x.ro"},
            "all": True,
            "max_items": 3,
        },
    )

    assert last(api).params["count"] == "50"


def test_read_reports_an_api_error_as_a_tool_error_with_the_code() -> None:
    api = MockApi().reply_error(121, "Could not load subscriber")
    answer = tool(
        mcp_of(api),
        "newsman_read",
        {"operation": "subscriber.getByEmail", "params": {"list_id": 5, "email": "a@x.ro"}},
    )

    assert answer.is_error is True
    assert answer.value == {
        "error": "Could not load subscriber",
        "code": 121,
        "operation": "subscriber.getByEmail",
    }


def test_read_reports_a_failure_to_reach_newsman_as_a_tool_error() -> None:
    api = MockApi().fail(
        "connect ECONNREFUSED", connection_failed=True, code="ConnectionRefusedError"
    )
    answer = tool(McpServer(api.client(max_retries=0)), "newsman_read", {"operation": "list.all"})

    assert answer.is_error is True
    assert answer.value == {"error": "connect ECONNREFUSED"}


def test_read_refuses_an_operation_outside_the_allow_list() -> None:
    api, mcp = server(allow=["subscriber.*"])
    answer = tool(mcp, "newsman_read", {"operation": "list.all"})

    assert answer.is_error is True
    assert answer.value["error"] == "list.all is not among the operations this server offers."
    assert len(api.requests) == 0


# -- newsman_write ---------------------------------------------------------------------------------

DELETE: dict[str, Any] = {"operation": "segment.delete", "params": {"segment_id": 9}}


def test_write_refuses_a_delete_without_confirm_and_explains_how_to_confirm() -> None:
    api, mcp = server(allow_writes=True)
    answer = tool(mcp, "newsman_write", DELETE)

    assert answer.is_error is True
    assert answer.value["error"] == (
        'Not run: segment.delete has the effect "delete" (it removes data, unsubscribes or'
        ' cancels). Call again with "confirm": true only if the user asked for exactly this.'
    )
    assert len(api.requests) == 0


def test_a_dry_run_sends_nothing_and_shows_what_would_be_sent() -> None:
    api, mcp = server(allow_writes=True)
    answer = tool(
        mcp,
        "newsman_write",
        {
            "operation": "subscriber.saveSubscribe",
            "params": {"list_id": 5, "email": "a@newsman.dev", "ip": "0.0.0.0"},
            "dry_run": True,
        },
    )

    assert answer.is_error is False
    assert answer.value == {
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
    assert len(api.requests) == 0


def test_write_refuses_a_read_operation() -> None:
    answer = tool(mcp_of(allow_writes=True), "newsman_write", {"operation": "list.all"})

    assert answer.is_error is True
    assert answer.value["error"] == "list.all only reads: use newsman_read."


@pytest.mark.parametrize(
    ("flag", "value", "kind"),
    [
        ("confirm", "true", "string"),
        ("confirm", 1, "number"),
        ("confirm", None, "null"),
        ("dry_run", "true", "string"),
        ("dry_run", 1, "number"),
        ("dry_run", "false", "string"),
        ("dry_run", [True], "object"),
    ],
)
def test_write_with_a_flag_that_is_not_a_boolean_sends_nothing(
    flag: str, value: object, kind: str
) -> None:
    api, mcp = server(allow_writes=True)
    answer = tool(mcp, "newsman_write", {**DELETE, flag: value})

    assert answer.is_error is True
    assert answer.value["error"] == (
        f'"{flag}" must be the JSON value true or false, not {kind}. Nothing was sent.'
    )
    assert len(api.requests) == 0


def test_write_sends_a_confirmed_delete() -> None:
    api, mcp = server(MockApi().reply(True), allow_writes=True)
    answer = tool(mcp, "newsman_write", {**DELETE, "confirm": True})

    assert answer.is_error is False
    assert answer.value == {"operation": "segment.delete", "result": True}
    assert last(api).params == {"segment_id": 9}


def test_a_plain_write_needs_no_confirmation_and_fills_the_parameters_that_may_be_null() -> None:
    api, mcp = server(MockApi().reply(77), allow_writes=True)
    value = tool(
        mcp,
        "newsman_write",
        {
            "operation": "subscriber.saveSubscribe",
            "params": {"list_id": 5, "email": "a@newsman.dev", "ip": "0.0.0.0"},
        },
    ).value

    assert value == {"operation": "subscriber.saveSubscribe", "result": 77}
    assert last(api).params == {
        "list_id": 5,
        "email": "a@newsman.dev",
        "ip": "0.0.0.0",
        "firstname": None,
        "lastname": None,
        "props": None,
    }


def test_write_refuses_a_write_outside_the_allow_list() -> None:
    api, mcp = server(allow_writes=True, allow=["subscriber.*"])
    answer = tool(mcp, "newsman_write", {**DELETE, "confirm": True})

    assert answer.is_error is True
    assert "is not among the operations this server offers" in answer.value["error"]
    assert len(api.requests) == 0


# -- pattern_matches -------------------------------------------------------------------------------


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
    ],
)
def test_pattern_matches(pattern: str, operation: str, expected: bool) -> None:
    assert pattern_matches(pattern, operation) is expected
