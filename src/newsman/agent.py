"""The NewsMAN API as four tools for an AI agent, for any LLM API that has tool calling.

The agent gets a few tools, not one per operation: it lists the operations, reads the
description of the one it needs, then calls it.

    newsman_list_operations      find operations
    newsman_describe_operation   parameters, answer and errors of one operation
    newsman_read                 call an operation that only reads
    newsman_write                call an operation that changes something (only with writes allowed)

How it is used:

    import json
    from newsman import Newsman
    from newsman.agent import AgentTools, ToolError

    tools = AgentTools(Newsman("<user_id>-<api_key>"), allow=["list.all", "subscriber.*"])

    tools.instructions()    # how to work with the tools: put it in the system prompt
    tools.definitions()     # [{"name", "description", "input_schema"}, ...]: give them to the model

    # For every tool call the model asks for:
    try:
        answer = json.dumps(tools.call(name, arguments))
    except ToolError as error:
        answer = json.dumps({"error": str(error)})

For async code: :class:`AsyncAgentTools` with an :class:`~newsman.AsyncNewsman`, and ``await``
before ``call()``, ``read()`` and ``write()``.

Safety: without ``allow_writes`` there is no write tool at all. With it, an operation that sends
messages or deletes runs only when the agent passes "confirm": true, and "dry_run": true shows
the request without sending it. ``allow`` narrows the operations the agent can see and call.

The same tools are served over the Model Context Protocol by :class:`newsman.mcp.McpServer`.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Iterable, Mapping
from typing import TYPE_CHECKING, Any, Final, TypedDict

from . import _flow, operations, reference
from . import pagination as paging
from ._flow import Call, Emit
from ._js import is_number, to_number, trim
from ._util import levenshtein
from .client import AsyncNewsman, Newsman
from .errors import ApiError, InvalidArgumentError, NewsmanError

if TYPE_CHECKING:
    from ._flow import Flow

__all__ = ["AgentTools", "AsyncAgentTools", "ToolDefinition", "ToolError", "pattern_matches"]

_LIST: Final = "newsman_list_operations"
_DESCRIBE: Final = "newsman_describe_operation"
_READ: Final = "newsman_read"
_WRITE: Final = "newsman_write"

_DEFAULT_MAX_ITEMS: Final = 100
_MAX_MAX_ITEMS: Final = 1000
#: A list longer than this as JSON is cut: an agent's client refuses or truncates huge results.
_MAX_RESULT_BYTES: Final = 60_000

_SIZE_NOTE: Final = (
    f"The list was cut to fit about {_MAX_RESULT_BYTES // 1000},000 characters in one result."
    " Narrow the call (a filter, a date, a smaller page) or read the rest page by page with the"
    " paging parameters of the operation."
)


class ToolError(NewsmanError):
    """A tool call that cannot be run. Its message is written for the agent: give it back to it.

    The tool or the operation is unknown or not offered, a parameter is wrong or missing, a
    confirmation is missing. Nothing was sent to NewsMAN.
    """


class ToolDefinition(TypedDict):
    """One tool, as it is described to a model."""

    name: str
    description: str
    #: The JSON Schema of the arguments.
    input_schema: dict[str, Any]


def pattern_matches(pattern: str, operation: str) -> bool:
    """Whether an "allow" pattern (an operation id, "namespace.*" or "*") covers an operation.

    pattern_matches("subscriber.*", "subscriber.getByEmail")   # True
    """
    if pattern in (operation, "*"):
        return True

    return pattern.endswith(".*") and operation.startswith(pattern[:-1])


class _Tools:
    """What the tools of the two clients share: everything but the calls to the API."""

    _allow_writes: bool
    _allow: tuple[str, ...]

    def _setup(self, allow_writes: bool, allow: Iterable[str]) -> None:
        # A flag that is not a real boolean ("false", 1) is refused: read loosely, it would
        # offer the write tool where it was not meant to be.
        if not isinstance(allow_writes, bool):
            raise InvalidArgumentError("allow_writes must be True or False.")
        patterns = None if isinstance(allow, (str, bytes, Mapping)) else _as_list(allow)
        if patterns is None or not all(isinstance(pattern, str) for pattern in patterns):
            raise InvalidArgumentError(
                'allow must be a list of patterns, for example ["list.all", "subscriber.*"].'
            )
        self._allow_writes = allow_writes
        self._allow = tuple(pattern for pattern in map(trim, patterns) if pattern != "")

    def definitions(self) -> list[ToolDefinition]:
        """The tools to give to the model: name, description and the JSON Schema of the arguments.

            tools.definitions()
            # [{"name": "newsman_list_operations", "description": ..., "input_schema": {...}}, ...]

        The write tool is among them only with ``allow_writes``. The key names are the ones the
        Anthropic API takes; for an API that names them differently (OpenAI: "parameters"), build
        its entries from these.
        """
        return [
            {
                "name": tool["name"],
                "description": tool["description"],
                "input_schema": tool["inputSchema"],
            }
            for tool in self._tool_list()
        ]

    def instructions(self) -> str:
        """How an agent works with the tools, in words for the agent: for the system prompt."""
        instructions = (
            "NewsMAN is an email, SMS and WhatsApp marketing service. This server calls the"
            " NewsMAN API with the account configured on the server; you never need a key."
            ' Operations are named "namespace.method", for example "list.all". Work in three'
            " steps: newsman_list_operations to find an operation, newsman_describe_operation to"
            ' read its parameters (its "notes" are how the API behaves; read them), then'
            " newsman_read to call it. Most operations need a list_id: "
            + (
                'get the lists with newsman_read {"operation": "list.all"}.'
                if self._is_offered("list.all")
                else "ask the user for it."
            )
            + " Every required parameter must be given, with null where a value may be null."
        )
        if self._allow:
            instructions += (
                " This server offers only a part of the API: newsman_list_operations shows which"
                " operations."
            )
        if self._allow_writes:
            return (
                instructions + " Operations that change something go through newsman_write. They"
                ' act on real people: an "effect" of "send" delivers email, SMS or WhatsApp'
                ' messages, and "delete" removes data or unsubscribes people. Run those only when'
                ' the user asked for exactly that; they need "confirm": true. Use "dry_run": true'
                " to see a request without sending it."
            )

        return (
            instructions
            + " This server is read-only: operations that change something are not available."
        )

    def list_operations(
        self, *, namespace: str = "", search: str = "", effect: str = ""
    ) -> dict[str, Any]:
        """The tool newsman_list_operations: the operations, with a one-line summary and effect.

            tools.list_operations(namespace="subscriber", effect="read")
            # {"count": 9, "operations": [{"operation": ..., "effect": "read", "summary": ...}]}

        Only the operations ``allow`` offers are listed. It makes no call to NewsMAN.

        :param namespace: Only the operations of this namespace, for example "subscriber"
        :param search: Only the operations whose name or summary has this text
        :param effect: Only the operations with this effect: "read", "write", "send" or "delete"
        :raises ToolError: When the namespace is not one of the API
        """
        return self._list_operations({"namespace": namespace, "search": search, "effect": effect})

    def describe_operation(self, operation: str) -> dict[str, Any]:
        """The tool newsman_describe_operation: one operation in full.

            info = tools.describe_operation("segment.delete")
            info["call_with"]       # "newsman_write"
            info["needs_confirm"]   # True

        What it does, each parameter with its type and whether it is required, the answer, the
        error codes, the rate limit, whether it is paged, and the tool to call it with. It makes
        no call to NewsMAN.

        :param operation: The operation, as "namespace.method"
        :raises ToolError: When the operation is unknown or not among the ones offered
        """
        return self._describe_operation({"operation": operation})

    # -- what the shells of the two clients run ----------------------------------------------------

    def _has_tool(self, name: object) -> bool:
        return name in (_LIST, _DESCRIBE, _READ) or (name == _WRITE and self._allow_writes)

    def _steps(self, name: object, arguments: object) -> Flow[Any]:
        """The flow of one tool call. It raises what went wrong: :func:`_failure` reports it."""
        args: Mapping[str, Any] = arguments if isinstance(arguments, Mapping) else {}
        if not self._has_tool(name):
            raise ToolError(f"Unknown tool: {name}")
        if name == _LIST:
            return self._list_operations(args)
        if name == _DESCRIBE:
            return self._describe_operation(args)
        if name == _READ:
            return (yield from self._read(args))

        return (yield from self._write(args))

    def _tool_list(self) -> list[dict[str, Any]]:
        """The tools as the Model Context Protocol lists them."""
        operation = {
            "type": "string",
            "description": (
                'The operation, as "namespace.method", for example "subscriber.getByEmail".'
            ),
        }
        params = {
            "type": "object",
            "description": (
                "The parameters of the operation, by their API names"
                " (see newsman_describe_operation)."
            ),
            "additionalProperties": True,
        }

        tools: list[dict[str, Any]] = [
            {
                "name": _LIST,
                "title": "List NewsMAN API operations",
                "description": (
                    "Lists the operations of the NewsMAN API with a one-line summary and their"
                    " effect (read, write, send, delete). Narrow the list with a namespace or"
                    f" with a search text. Namespaces: {', '.join(operations.namespaces())}."
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "namespace": {
                            "type": "string",
                            "description": (
                                'Only the operations of this namespace, for example "subscriber".'
                            ),
                        },
                        "search": {
                            "type": "string",
                            "description": (
                                "Only the operations whose name or summary has this text."
                            ),
                        },
                        "effect": {
                            "type": "string",
                            "enum": ["read", "write", "send", "delete"],
                            "description": "Only the operations with this effect.",
                        },
                    },
                    "additionalProperties": False,
                },
                "annotations": {"readOnlyHint": True, "openWorldHint": False},
            },
            {
                "name": _DESCRIBE,
                "title": "Describe a NewsMAN API operation",
                "description": (
                    "Shows one operation in full: what it does, each parameter with its type and"
                    " whether it is required, the answer, the error codes, the rate limit and"
                    " whether it is paged. Read it before calling an operation."
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {"operation": dict(operation)},
                    "required": ["operation"],
                    "additionalProperties": False,
                },
                "annotations": {"readOnlyHint": True, "openWorldHint": False},
            },
            {
                "name": _READ,
                "title": "Read from NewsMAN",
                "description": (
                    'Calls a NewsMAN API operation that only reads data (effect "read") and'
                    " returns its answer as JSON. A long list is cut to max_items and to about"
                    f" {_MAX_RESULT_BYTES // 1000},000 characters; a cut list comes as"
                    ' {"items", "returned", "in_answer" or "more_available", "note"}, where'
                    " in_answer is how many items NewsMAN returned in all (to count, ask with"
                    ' "max_items": 1). For a paged operation, "all": true follows the pages.'
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "operation": dict(operation),
                        "params": dict(params),
                        "all": {
                            "type": "boolean",
                            "description": (
                                "For a paged operation: follow the pages until max_items items"
                                " are read."
                            ),
                        },
                        "max_items": {
                            "type": "integer",
                            "minimum": 1,
                            "maximum": _MAX_MAX_ITEMS,
                            "description": (
                                f"The most items of a list to return. Default {_DEFAULT_MAX_ITEMS}."
                            ),
                        },
                    },
                    "required": ["operation"],
                    "additionalProperties": False,
                },
                "annotations": {"readOnlyHint": True, "openWorldHint": True},
            },
        ]

        if self._allow_writes:
            tools.append(
                {
                    "name": _WRITE,
                    "title": "Change data in NewsMAN",
                    "description": (
                        "Calls a NewsMAN API operation that changes something. It acts on a real"
                        ' account and real people. An operation with effect "send" (delivers'
                        ' messages) or "delete" (removes, unsubscribes, cancels) runs only with'
                        ' "confirm": true: set it only when the user asked for exactly this'
                        ' action. "dry_run": true returns the request that would be sent and'
                        " sends nothing."
                    ),
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "operation": dict(operation),
                            "params": dict(params),
                            "confirm": {
                                "type": "boolean",
                                "description": (
                                    'Required as true for an operation with effect "send" or'
                                    ' "delete".'
                                ),
                            },
                            "dry_run": {
                                "type": "boolean",
                                "description": "Check the call and show the request; send nothing.",
                            },
                        },
                        "required": ["operation"],
                        "additionalProperties": False,
                    },
                    "annotations": {
                        "readOnlyHint": False,
                        "destructiveHint": True,
                        "idempotentHint": False,
                        "openWorldHint": True,
                    },
                }
            )

        return tools

    def _list_operations(self, args: Mapping[str, Any]) -> dict[str, Any]:
        namespace = _text(args.get("namespace"))
        search = _text(args.get("search")).lower()
        effect = _text(args.get("effect"))
        if namespace != "" and namespace not in operations.namespaces():
            raise ToolError(
                f'Unknown namespace "{namespace}". The namespaces: '
                f"{', '.join(operations.namespaces())}."
            )

        docs = reference.operation_docs()
        found: list[dict[str, Any]] = []
        for id in operations.ids():
            if not self._is_offered(id) or (namespace != "" and not id.startswith(f"{namespace}.")):
                continue
            risk = operations.risk(id)
            if effect not in ("", risk):
                continue
            summary = _text(docs.get(id, {}).get("summary"))
            if search != "" and search not in f"{id} {summary}".lower():
                continue
            found.append({"operation": id, "effect": risk, "summary": summary})

        return {"count": len(found), "operations": found}

    def _describe_operation(self, args: Mapping[str, Any]) -> dict[str, Any]:
        operation = self._operation(args)
        info = reference.describe_operation(operation)
        if info is None:  # pragma: no cover - _operation() refused it already
            raise ToolError(f'Unknown operation "{operation}".')

        if info["effect"] == "read":
            call_with = _READ
        elif self._allow_writes:
            call_with = _WRITE
        else:
            call_with = "not available: this server is read-only"

        return {
            "operation": operation,
            "effect": info["effect"],
            "call_with": call_with,
            "needs_confirm": info["effect"] in ("send", "delete"),
            "summary": info["summary"],
            "description": info["description"],
            "notes": info["notes"],
            "params": info["params"],
            "returns": info["returns"],
            "errors": info["errors"],
            "rate_limit": info["rate_limit"],
            "paged": info["paging"] is not None,
            "deprecated": info["deprecated"],
        }

    def _read(self, args: Mapping[str, Any]) -> Flow[Any]:
        operation = self._operation(args)
        risk = operations.risk(operation)
        if risk != "read":
            raise ToolError(
                f'{operation} changes data (effect "{risk}"), so newsman_read does not run it.'
                + (" Use newsman_write." if self._allow_writes else " This server is read-only.")
            )
        params = self._params(operation, args)
        max_items = _max_items(args.get("max_items"))

        if args.get("all") is True:
            pages = paging.describe(operation)
            if pages is None:
                raise ToolError(f'{operation} is not a paged operation: call it without "all".')
            # One item more than asked is requested per page, so a single call can tell whether
            # there is more.
            page_size = max(pages.min_size, min(pages.max_size, max_items + 1))
            items, more = yield from _take(paging.paginate(operation, params, page_size), max_items)
            fit = _fitting(items)
            if len(fit) < len(items):
                return {
                    "items": fit,
                    "returned": len(fit),
                    "more_available": True,
                    "note": _SIZE_NOTE,
                }

            return {"items": items, "returned": len(items), "more_available": more}

        answer = yield Call(operation, params)
        if not isinstance(answer, list) or not answer:
            return answer
        items = answer[:max_items] if len(answer) > max_items else answer
        fit = _fitting(items)
        if len(fit) < len(items):
            return {
                "items": fit,
                "returned": len(fit),
                "in_answer": len(answer),
                "note": _SIZE_NOTE,
            }
        if len(items) < len(answer):
            return {
                "items": items,
                "returned": max_items,
                "in_answer": len(answer),
                "note": (
                    f"The list was cut to max_items. Raise max_items (up to {_MAX_MAX_ITEMS})"
                    " or narrow the call."
                ),
            }

        return answer

    def _write(self, args: Mapping[str, Any]) -> Flow[dict[str, Any]]:
        operation = self._operation(args)
        risk = operations.risk(operation)
        if risk == "read":
            raise ToolError(f"{operation} only reads: use newsman_read.")
        # A flag that is not a real boolean ("true", 1) is refused: read loosely, a dry run would
        # be sent for real or a confirmation would be assumed.
        for flag in ("dry_run", "confirm"):
            if flag in args and not isinstance(args[flag], bool):
                raise ToolError(
                    f'"{flag}" must be the JSON value true or false, not '
                    f"{_json_type(args[flag])}. Nothing was sent."
                )

        params = self._params(operation, args)
        needs_confirm = risk in ("send", "delete")
        if args.get("dry_run") is True:
            return {
                "dry_run": True,
                "sent": False,
                "operation": operation,
                "effect": risk,
                "needs_confirm": needs_confirm,
                "params": params,
            }
        if needs_confirm and args.get("confirm") is not True:
            why = (
                "it makes NewsMAN send messages to people"
                if risk == "send"
                else "it removes data, unsubscribes or cancels"
            )
            raise ToolError(
                f'Not run: {operation} has the effect "{risk}" ({why}). Call again with'
                ' "confirm": true only if the user asked for exactly this.'
            )

        return {"operation": operation, "result": (yield Call(operation, params))}

    def _operation(self, args: Mapping[str, Any]) -> str:
        operation = args.get("operation")
        if not isinstance(operation, str) or operation == "":
            raise ToolError('Give the operation, as "namespace.method".')
        if not operations.has(operation):
            near = _closest_operation(operation)
            raise ToolError(
                f'Unknown operation "{operation}".'
                + ("" if near is None else f' Did you mean "{near}"?')
                + " Find operations with newsman_list_operations."
            )
        if not self._is_offered(operation):
            raise ToolError(f"{operation} is not among the operations this server offers.")

        return operation

    def _params(self, operation: str, args: Mapping[str, Any]) -> dict[str, Any]:
        """Checks the parameters of a call and fills the required ones that may be null."""
        given = args.get("params")
        if given is None:
            given = {}
        if not isinstance(given, Mapping):
            raise ToolError('"params" must be an object: {"name": value, ...}.')
        types = operations.param_types(operation)

        params: dict[str, Any] = {}
        for name, value in given.items():
            if name not in types:
                raise ToolError(
                    f'{operation} has no parameter "{name}". Its parameters: '
                    f"{', '.join(types) if types else 'none'}."
                )
            params[name] = value

        missing: list[str] = []
        for name in operations.required_params(operation):
            if name in params:
                continue
            if "null" in types.get(name, "").split("|"):
                params[name] = None
            else:
                missing.append(name)
        if missing:
            raise ToolError(
                f"{operation} needs: {', '.join(missing)}. See newsman_describe_operation."
            )

        return params

    def _is_offered(self, operation: str) -> bool:
        return not self._allow or any(
            pattern_matches(pattern, operation) for pattern in self._allow
        )


class AgentTools(_Tools):
    """The four tools over a blocking :class:`~newsman.Newsman` client.

        tools = AgentTools(newsman, allow_writes=True, allow=["subscriber.*"])
        tools.definitions()                             # for the model
        tools.call("newsman_read", {"operation": "list.all"})

    Each tool is also a method: :meth:`list_operations`, :meth:`describe_operation`,
    :meth:`read` and :meth:`write`.

    :param newsman: The blocking client; the tools act on its account
    :param allow_writes: Offer the write tool. Off by default: the tools only read.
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
                "AgentTools takes a Newsman client. For an AsyncNewsman client use AsyncAgentTools."
            )
        self._setup(allow_writes, allow)
        self._newsman = newsman

    def call(self, name: str, arguments: Mapping[str, Any] | None = None) -> Any:
        """Runs the tool call a model asked for.

            tools.call("newsman_read", {"operation": "subscriber.getByEmail",
                                        "params": {"list_id": 1000, "email": "john@example.org"}})

        :param name: The name of the tool, one of :meth:`definitions`
        :param arguments: The arguments the model gave, as decoded JSON
        :returns: The answer of the tool, ready for ``json.dumps``. When NewsMAN refuses the call
            the answer is {"error": message, "code": API code, "operation": operation}, and when
            NewsMAN cannot be reached or the call cannot be sent, {"error": message}: the model
            reads it and goes on.
        :raises ToolError: When the call cannot be run: an unknown tool, operation or parameter,
            a missing parameter or confirmation, an operation that is not offered. Nothing was
            sent. Give its message to the model.
        """
        try:
            return self._run(name, arguments)
        except ToolError:
            raise
        except NewsmanError as error:
            return _failure(error)

    def read(
        self,
        operation: str,
        params: Mapping[str, Any] | None = None,
        *,
        all: bool = False,
        max_items: int | None = None,
    ) -> Any:
        """The tool newsman_read: calls an operation that only reads and returns its answer.

            tools.read("subscriber.getByEmail", {"list_id": 1000, "email": "john@example.org"})
            tools.read("newsletter.all", {"list_id": 1000}, all=True, max_items=300)

        A long list is cut to ``max_items`` and to about 60,000 characters; a cut list comes as
        {"items", "returned", "in_answer" or "more_available", "note"}.

        :param operation: The operation, as "namespace.method"
        :param params: The parameters of the operation, by their API names. A required one that
            may be null is sent as null when it is left out.
        :param all: For a paged operation: follow the pages until ``max_items`` items are read
        :param max_items: The most items of a list to return. Default 100, at most 1000.
        :returns: See :meth:`call`
        :raises ToolError: See :meth:`call`
        """
        return self.call(
            _READ, {"operation": operation, "params": params, "all": all, "max_items": max_items}
        )

    def write(
        self,
        operation: str,
        params: Mapping[str, Any] | None = None,
        *,
        confirm: bool = False,
        dry_run: bool = False,
    ) -> Any:
        """The tool newsman_write: calls an operation that changes something.

            tools.write("segment.delete", {"segment_id": 9}, dry_run=True)   # sends nothing
            tools.write("segment.delete", {"segment_id": 9}, confirm=True)

        :param operation: The operation, as "namespace.method"
        :param params: The parameters of the operation, by their API names
        :param confirm: Must be True for an operation with the effect "send" or "delete"
        :param dry_run: Check the call and return the request that would be sent; send nothing
        :returns: {"operation": ..., "result": the answer of NewsMAN}; for a dry run {"dry_run":
            True, "sent": False, "operation", "effect", "needs_confirm", "params"}; for a
            failed call see :meth:`call`
        :raises ToolError: See :meth:`call`; also when the tools were made without
            ``allow_writes``
        """
        return self.call(
            _WRITE,
            {"operation": operation, "params": params, "confirm": confirm, "dry_run": dry_run},
        )

    def _run(self, name: object, arguments: object) -> Any:
        return _flow.run(self._steps(name, arguments), self._newsman._handle)


class AsyncAgentTools(_Tools):
    """The async twin of :class:`AgentTools`, for an :class:`~newsman.AsyncNewsman`.

        tools = AsyncAgentTools(newsman)
        tools.definitions()
        await tools.call("newsman_read", {"operation": "list.all"})

    ``call()``, ``read()`` and ``write()`` are awaited; ``definitions()``, ``instructions()``,
    ``list_operations()`` and ``describe_operation()`` make no call to NewsMAN and are plain
    methods.

    :param newsman: The async client; the tools act on its account
    :param allow_writes: Offer the write tool. Off by default: the tools only read.
    :param allow: Patterns of the operations offered: an operation id, or a namespace with a
        star ("subscriber.*"). Empty for all.
    :raises InvalidArgumentError: When the client is not an :class:`~newsman.AsyncNewsman`, or
        a setting is not what it must be
    """

    def __init__(
        self, newsman: AsyncNewsman, *, allow_writes: bool = False, allow: Iterable[str] = ()
    ) -> None:
        if not isinstance(newsman, AsyncNewsman):
            raise InvalidArgumentError(
                "AsyncAgentTools takes an AsyncNewsman client. For a Newsman client use AgentTools."
            )
        self._setup(allow_writes, allow)
        self._newsman = newsman

    async def call(self, name: str, arguments: Mapping[str, Any] | None = None) -> Any:
        """Runs the tool call a model asked for. See :meth:`AgentTools.call`.

        answer = await tools.call(name, arguments)
        """
        try:
            return await self._run(name, arguments)
        except ToolError:
            raise
        except NewsmanError as error:
            return _failure(error)

    async def read(
        self,
        operation: str,
        params: Mapping[str, Any] | None = None,
        *,
        all: bool = False,
        max_items: int | None = None,
    ) -> Any:
        """The tool newsman_read. See :meth:`AgentTools.read`."""
        return await self.call(
            _READ, {"operation": operation, "params": params, "all": all, "max_items": max_items}
        )

    async def write(
        self,
        operation: str,
        params: Mapping[str, Any] | None = None,
        *,
        confirm: bool = False,
        dry_run: bool = False,
    ) -> Any:
        """The tool newsman_write. See :meth:`AgentTools.write`."""
        return await self.call(
            _WRITE,
            {"operation": operation, "params": params, "confirm": confirm, "dry_run": dry_run},
        )

    async def _run(self, name: object, arguments: object) -> Any:
        return await _flow.arun(self._steps(name, arguments), self._newsman._handle)


# -- helpers ---------------------------------------------------------------------------------------


def _failure(error: NewsmanError) -> dict[str, Any]:
    """A call that failed, as the answer of the tool: the agent reads it and goes on."""
    if isinstance(error, ApiError):
        return {"error": error.message, "code": error.code, "operation": error.operation}

    return {"error": error.message}


def _as_list(values: Any) -> list[Any] | None:
    try:
        return list(values)
    except TypeError:
        return None


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def _json_type(value: object) -> str:
    """What JSON calls the kind of a value that is not a boolean."""
    if value is None:
        return "null"
    if isinstance(value, str):
        return "string"

    return "number" if is_number(value) else "object"


def _max_items(asked: object) -> int:
    """The item limit an agent asked for, within what is allowed. Some clients send it as text."""
    number: int | float | None = None
    if is_number(asked):
        number = asked
    elif isinstance(asked, str):
        number = to_number(asked)
    if number is None or (isinstance(number, float) and not math.isfinite(number)):
        return _DEFAULT_MAX_ITEMS

    return max(1, min(_MAX_MAX_ITEMS, math.trunc(number)))


def _take(pages: Flow[None], limit: int) -> Flow[tuple[list[Any], bool]]:
    """Runs a paging flow until it handed over ``limit`` items; the calls it asks for are passed on.

    :returns: The items, and whether the flow had one more to give
    """
    items: list[Any] = []
    try:
        step = next(pages)
        while True:
            if isinstance(step, Emit):
                if len(items) >= limit:
                    return items, True
                items.append(step.item)
                step = next(pages)
                continue
            try:
                result = yield step
            except Exception as error:  # noqa: BLE001 - the paging flow decides what to do
                step = pages.throw(error)
            else:
                step = pages.send(result)
    except StopIteration:
        return items, False
    finally:
        pages.close()


def _fitting(items: list[Any]) -> list[Any]:
    """The first items of a list that fit the size an agent's client takes in one result.

    At least one item is given, whatever its size.
    """
    size = 0
    for index, item in enumerate(items):
        size += len(_json_text(item).encode("utf-8")) + 1
        if size > _MAX_RESULT_BYTES and index > 0:
            return items[:index]

    return items


def _closest_operation(operation: str) -> str | None:
    if len(operation) > 255:
        return None
    best: str | None = None
    best_distance = 4
    for id in operations.ids():
        distance = levenshtein(operation.lower(), id.lower())
        if distance < best_distance:
            best = id
            best_distance = distance

    return best


#: Half of a character outside the basic plane, on its own: it cannot be written as UTF-8.
_LONE_SURROGATE = re.compile("[\ud800-\udfff]")


def _json_text(value: object) -> str:
    """A value as JSON on one line, without spaces, with every character as itself.

    A number that is not finite is written as null, and half a surrogate pair as its escape:
    the text is always valid JSON that can be written as UTF-8.
    """
    try:
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    except ValueError:
        text = json.dumps(
            _finite(value), ensure_ascii=False, separators=(",", ":"), allow_nan=False
        )

    return _LONE_SURROGATE.sub(lambda match: f"\\u{ord(match.group()):04x}", text)


def _finite(value: object) -> object:
    """The value with null in place of every number that is not finite."""
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {key: _finite(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_finite(item) for item in value]

    return value
