"""A Model Context Protocol server over a pair of text streams (the "stdio" transport).

One JSON-RPC message per line in, one per line out. It lets an AI agent explore the NewsMAN API
and call it, with the four tools of :mod:`newsman.agent`:

    newsman_list_operations      find operations
    newsman_describe_operation   parameters, answer and errors of one operation
    newsman_read                 call an operation that only reads
    newsman_write                call an operation that changes something (only with writes allowed)

Safety: without ``allow_writes`` there is no write tool at all. With it, an operation that sends
messages or deletes runs only when the agent passes "confirm": true, and "dry_run": true shows
the request without sending it. ``allow`` narrows the operations the agent can see and call.

It is what the command ``newsman mcp [--allow-writes] [--allow=PATTERN ...]`` runs. In a program
of your own:

    import sys
    from newsman import Newsman
    from newsman.mcp import McpServer

    server = McpServer(Newsman("<user_id>-<api_key>"), allow=["list.all", "subscriber.*"])
    server.run(sys.stdin, sys.stdout)     # serves until the input ends

The answers hold every character as itself, so the two streams must read and write UTF-8
(``sys.stdin.reconfigure(encoding="utf-8")`` and the same for ``sys.stdout``, where the system
uses another encoding).
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from typing import Any, Final, Protocol

from ._js import trim
from ._version import __version__
from .agent import AgentTools, _failure, _json_text, pattern_matches
from .client import Newsman
from .errors import InvalidArgumentError, NewsmanError

__all__ = ["MCP_PROTOCOL_VERSIONS", "McpServer", "pattern_matches"]

#: The versions of the protocol the server speaks, newest first.
MCP_PROTOCOL_VERSIONS: Final[tuple[str, ...]] = ("2025-06-18", "2025-03-26", "2024-11-05")


class _Output(Protocol):
    """Where the answers are written: ``sys.stdout``, an open text file, ``io.StringIO``."""

    def write(self, text: str, /) -> object: ...


class _RpcError(Exception):
    """A JSON-RPC error: the request itself is wrong."""

    def __init__(self, message: str, code: int) -> None:
        super().__init__(message)
        self.message = message
        self.code = code


class McpServer:
    """The NewsMAN tools for an AI agent, served over the Model Context Protocol.

        server = McpServer(newsman, allow_writes=True, allow=["subscriber.*"])
        server.run(sys.stdin, sys.stdout)

    :param newsman: The blocking client; the server calls the API with its account
    :param allow_writes: Offer the write tool. Off by default: the server only reads.
    :param allow: Patterns of the operations offered: an operation id, or a namespace with a
        star ("subscriber.*"). Empty for all.
    :raises InvalidArgumentError: When the client is not a :class:`~newsman.Newsman`, or a
        setting is not what it must be
    """

    def __init__(
        self, newsman: Newsman, *, allow_writes: bool = False, allow: Iterable[str] = ()
    ) -> None:
        if not isinstance(newsman, Newsman):
            raise InvalidArgumentError(
                "McpServer takes a Newsman client (the blocking one, not AsyncNewsman)."
            )
        self._tools = AgentTools(newsman, allow_writes=allow_writes, allow=allow)

    def run(self, input: Iterable[str], output: _Output) -> None:
        """Serves until the input ends.

            server.run(sys.stdin, sys.stdout)

        :param input: Gives the messages, one per line: ``sys.stdin``, an open text file, a list
            of texts. Blank lines are skipped.
        :param output: Takes the answers, one per line, through its ``write(text)``. Its
            ``flush()``, when it has one, is called after each answer, so the agent is not kept
            waiting.
        """
        flush = getattr(output, "flush", None)
        for line in input:
            if trim(line) == "":
                continue
            response = self.handle(line)
            if response is not None:
                output.write(response + "\n")
                if callable(flush):
                    flush()

    def handle(self, message: str) -> str | None:
        """Answers one JSON-RPC message.

            server.handle('{"jsonrpc":"2.0","id":7,"method":"ping"}')
            # '{"jsonrpc":"2.0","id":7,"result":{}}'

        It raises nothing for a bad message or a failed call: those are answers too.

        :param message: The JSON text of one request or notification
        :returns: The response as JSON on one line; None when the message needs none
        """
        try:
            request = json.loads(message, parse_constant=_no_constant)
        except (ValueError, TypeError, RecursionError):
            return _error(None, -32700, "Parse error")
        if not isinstance(request, dict):
            return _error(None, -32600, "Invalid request")

        id = request.get("id")
        method = request.get("method")
        if isinstance(id, float) and id.is_integer():
            id = int(id)
        if not isinstance(method, str) or not (
            id is None or isinstance(id, str) or (isinstance(id, int) and not isinstance(id, bool))
        ):
            return _error(None, -32600, "Invalid request")
        is_notification = "id" not in request
        params = request.get("params")

        try:
            result = self._dispatch(method, params if isinstance(params, dict) else {})
        except _RpcError as error:
            return None if is_notification else _error(id, error.code, error.message)
        except Exception as error:  # noqa: BLE001 - whatever went wrong, the agent gets an answer
            if is_notification:
                return None

            return _error(id, -32603, f"Internal error: {type(error).__name__}")

        return (
            None if is_notification else _json_text({"jsonrpc": "2.0", "id": id, "result": result})
        )

    def _dispatch(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        if method == "initialize":
            asked = params.get("protocolVersion")

            return {
                "protocolVersion": (
                    asked
                    if isinstance(asked, str) and asked in MCP_PROTOCOL_VERSIONS
                    else MCP_PROTOCOL_VERSIONS[0]
                ),
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "newsman", "title": "NewsMAN", "version": __version__},
                "instructions": self._tools.instructions(),
            }
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": self._tools._tool_list()}
        if method == "tools/call":
            name = params.get("name")
            if not isinstance(name, str):
                raise _RpcError("Invalid params: the tool name is missing", -32602)

            return self._call_tool(name, params.get("arguments"))
        if method.startswith("notifications/"):
            return {}

        raise _RpcError(f"Method not found: {method}", -32601)

    def _call_tool(self, name: str, arguments: object) -> dict[str, Any]:
        if not self._tools._has_tool(name):
            raise _RpcError(f"Unknown tool: {name}", -32602)
        try:
            value = self._tools._run(name, arguments if isinstance(arguments, dict) else {})
        except NewsmanError as error:
            # A call that cannot be run, an error of NewsMAN, a failure to reach it: reported to
            # the agent as the result of the tool.
            return _result(_failure(error), is_error=True)

        return _result(value)


def _no_constant(name: str) -> Any:
    """Refuses NaN and Infinity, which Python reads but JSON does not have."""
    raise ValueError(f"{name} is not JSON.")


def _error(id: object, code: int, reason: str) -> str:
    return _json_text({"jsonrpc": "2.0", "id": id, "error": {"code": code, "message": reason}})


def _result(value: object, *, is_error: bool = False) -> dict[str, Any]:
    content = [{"type": "text", "text": _json_text(value)}]

    return {"content": content, "isError": True} if is_error else {"content": content}
