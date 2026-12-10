"""The catalogue of API operations, read from the registry generated from the NewsMAN spec.

An operation id is "namespace.method", for example "subscriber.saveSubscribe".

    from newsman import operations

    operations.risk("subscriber.saveUnsubscribe")   # "delete"
"""

from __future__ import annotations

import re
from typing import Literal, NamedTuple

from ._generated.registry import (
    ACCOUNT_RATE_LIMIT,
    CSV_OPERATIONS,
    METHOD_NAMES,
    METHOD_RATE_LIMITS,
    OPERATIONS,
    RATE_LIMIT_EXEMPT,
)

__all__ = [
    "OperationRateLimit",
    "OperationRisk",
    "has",
    "http_method",
    "ids",
    "is_read",
    "namespaces",
    "param_types",
    "python_name",
    "rate_limit",
    "required_params",
    "risk",
    "supports_csv",
]

#: What kind of effect an operation has.
OperationRisk = Literal["read", "write", "send", "delete", "unknown"]


class OperationRateLimit(NamedTuple):
    """The rate limit a call counts against. Operations that share a limit have the same bucket."""

    bucket: str
    calls: int
    seconds: int


#: Operations whose name does not tell what they do.
_RISK_BY_HAND: dict[str, OperationRisk] = {
    # Picking the winner sends it to the rest of the audience.
    "abtest.setWinner": "send",
    # Switching a workflow on makes it send.
    "automation.setWorkflowStatus": "send",
    # Replaces the webhook the list has.
    "webhook.setListWebhook": "delete",
}

_DELETE_START = re.compile(r"(delete|remove|clear|cancel|replace|mass|anonymi[sz]e)")
_DELETE_INSIDE = re.compile(r"(Delete|Remove|Unsubscribe|Anonymi[sz]e)")
_SEND_START = re.compile(r"(send|messageSend|confirm|schedule|resume|restart|initSubscribe)")


def has(operation: str) -> bool:
    return operation in OPERATIONS


def ids() -> list[str]:
    """Every operation id, sorted."""
    return list(OPERATIONS)


def namespaces() -> list[str]:
    """Every API namespace, sorted."""
    return list(dict.fromkeys(op.partition(".")[0] for op in OPERATIONS))


def http_method(operation: str) -> str | None:
    """The HTTP verb the operation is documented with, or None for an unknown operation."""
    entry = OPERATIONS.get(operation)

    return None if entry is None else entry[0]


def is_read(operation: str) -> bool:
    """True when the operation only reads data (it is documented as GET)."""
    return http_method(operation) == "GET"


def risk(operation: str) -> OperationRisk:
    """What kind of effect the operation has.

    - "read": it only reads data;
    - "write": it creates or changes data;
    - "send": it makes NewsMAN send messages to people (email, SMS, WhatsApp);
    - "delete": it removes data, unsubscribes or anonymises people, or cancels a send;
    - "unknown": it is not in the registry.

    The command line tool and the MCP server use it to refuse writes in read-only mode and to
    ask before an operation that sends or deletes. It is worked out from the documented HTTP
    verb and from the name of the method, so treat it as a guide, not as a guarantee.
    """
    verb = http_method(operation)
    if verb is None:
        return "unknown"
    by_hand = _RISK_BY_HAND.get(operation)
    if by_hand is not None:
        return by_hand

    namespace, _, method = operation.partition(".")
    if verb == "GET" or method.startswith("get"):
        return "read"
    if _DELETE_START.match(method) or _DELETE_INSIDE.search(method):
        return "delete"
    if namespace != "import" and _SEND_START.match(method):
        return "send"

    return "write"


def param_types(operation: str) -> dict[str, str]:
    """Parameter name => JSON types joined by "|", required parameters first."""
    entry = OPERATIONS.get(operation)

    return {} if entry is None else dict(entry[1])


def required_params(operation: str) -> list[str]:
    """The names of the required parameters, in the order of the API."""
    entry = OPERATIONS.get(operation)

    return [] if entry is None else list(entry[1])[: entry[2]]


def supports_csv(operation: str) -> bool:
    """True when the operation can answer with CSV text (``call_csv``)."""
    return operation in CSV_OPERATIONS


def python_name(operation: str) -> str | None:
    """How the operation is called on a client: "subscriber.save_subscribe", "import_.csv"."""
    return METHOD_NAMES.get(operation)


def rate_limit(operation: str) -> OperationRateLimit | None:
    """The rate limit a call to the operation counts against, or None when it counts against none.

    An operation without its own limit, known or not, counts against the account limit (bucket
    "account").
    """
    if operation in RATE_LIMIT_EXEMPT:
        return None
    own = METHOD_RATE_LIMITS.get(operation)
    if own is not None:
        return OperationRateLimit(*own)

    return OperationRateLimit("account", *ACCOUNT_RATE_LIMIT)
