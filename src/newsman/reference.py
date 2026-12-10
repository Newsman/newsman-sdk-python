"""Everything known about an operation, as data.

It is what ``newsman describe`` prints and what the AI tools read. The texts of the whole API
(about half a megabyte) are read from a file of the package the first time they are asked for.

    from newsman.reference import describe_operation

    describe_operation("subscriber.saveSubscribe")["params"]["ip"]["description"]
"""

from __future__ import annotations

import json
from functools import lru_cache
from importlib import resources
from typing import Any, TypedDict

from . import operations
from . import pagination as paging
from ._operation_notes import OPERATION_NOTES

__all__ = [
    "OPERATION_NOTES",
    "OperationDescription",
    "OperationParamDescription",
    "describe_operation",
    "operation_docs",
]


class _OperationParamRequired(TypedDict):
    #: The types the API accepts, joined by "|": "integer|string", "null|string".
    types: str
    required: bool
    description: str


class OperationParamDescription(_OperationParamRequired, total=False):
    example: Any


class OperationDescription(TypedDict):
    id: str
    #: "GET" or "POST"
    http: str
    #: How the operation is called on a client: "subscriber.save_subscribe".
    python: str
    #: What the operation does: read, write, send (makes NewsMAN send messages) or delete.
    effect: str
    summary: str
    description: str
    #: How the API behaves, where NewsMAN's reference does not say.
    notes: list[str]
    params: dict[str, OperationParamDescription]
    #: {"types": ..., "description": ..., "example": ...} (the example only where there is one)
    returns: dict[str, Any]
    #: [{"code": ..., "message": ..., "description": ...}]
    errors: list[dict[str, Any]]
    #: {"bucket", "calls", "seconds"}; None for an operation that has no limit.
    rate_limit: dict[str, Any] | None
    #: How the operation pages (see ``paging.describe``), or None.
    paging: dict[str, Any] | None
    csv: bool
    deprecated: bool


@lru_cache(maxsize=1)
def operation_docs() -> dict[str, Any]:
    """The texts, examples, errors and limits of every operation, as the API describes them."""
    text = resources.files("newsman").joinpath("_generated/docs.json").read_text("utf-8")
    docs: dict[str, Any] = json.loads(text)

    return docs


def describe_operation(operation: str) -> OperationDescription | None:
    """Everything known about one operation; None for an operation this version does not know."""
    http = operations.http_method(operation)
    if http is None:
        return None
    doc: dict[str, Any] = operation_docs().get(operation, {})
    required = operations.required_params(operation)
    param_docs: dict[str, Any] = doc.get("params", {})

    params: dict[str, OperationParamDescription] = {}
    for name, types in operations.param_types(operation).items():
        param_doc: dict[str, Any] = param_docs.get(name, {})
        param: OperationParamDescription = {
            "types": types,
            "required": name in required,
            "description": param_doc.get("description", ""),
        }
        if "example" in param_doc:
            param["example"] = param_doc["example"]
        params[name] = param

    limit = operations.rate_limit(operation)
    pages = paging.describe(operation)

    return {
        "id": operation,
        "http": http,
        "python": operations.python_name(operation) or "",
        "effect": operations.risk(operation),
        "summary": doc.get("summary", ""),
        "description": doc.get("description", ""),
        "notes": list(OPERATION_NOTES.get(operation, ())),
        "params": params,
        "returns": doc.get("returns", {"types": "unknown", "description": ""}),
        "errors": doc.get("errors", []),
        "rate_limit": None if limit is None else limit._asdict(),
        "paging": None if pages is None else pages._asdict(),
        "csv": doc.get("csv") is True,
        "deprecated": doc.get("deprecated") is True,
    }
