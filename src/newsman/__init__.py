"""Python SDK for the NewsMAN API V2.

    from newsman import Newsman

    newsman = Newsman("<user_id>-<api_key>")
    lists = newsman.list.all()

For async code: ``from newsman import AsyncNewsman`` (needs ``pip install "newsman-sdk[async]"``).

The helpers live in modules of their own and are also importable from here: transactional
email (``newsman.email``), subscriber imports (``newsman.importer``), orders
(``newsman.orders``), CSV downloads (``newsman.download``), webhooks (``newsman.webhook``),
OAuth (``newsman.oauth``), the tracking script (``newsman.tracking``), tools for AI agents
(``newsman.agent``) and the MCP server (``newsman.mcp``).
"""

from __future__ import annotations

import logging as _logging

from . import operations
from . import pagination as paging
from ._not_given import NOT_GIVEN, NotGiven
from ._version import __version__
from .agent import AgentTools, AsyncAgentTools, ToolError
from .client import AsyncNewsman, Newsman
from .config import Config
from .download import async_read_csv_rows, async_save_csv_file, read_csv_rows, save_csv_file
from .email import (
    MAX_CC,
    AsyncTransactionalMailer,
    EmailAddress,
    EmailAttachment,
    EmailData,
    EmailImage,
    EmailRecipient,
    SendState,
    SendStatus,
    TransactionalMailer,
    attachment_from_file,
    build_email,
    to_and_cc,
)
from .errors import (
    AccessDeniedError,
    ApiError,
    ApiErrorCode,
    AuthenticationError,
    ImportInterruptedError,
    InvalidArgumentError,
    InvalidResponseError,
    MissingParameterError,
    NewsmanError,
    OAuthError,
    OAuthErrorCode,
    RateLimitError,
    ServerError,
    TransportError,
    UnknownOperationError,
)
from .importer import AsyncSubscriberImporter, ImportSubscriber, SubscriberImporter
from .mcp import McpServer
from .oauth import AsyncOAuthClient, OAuthClient, OAuthToken
from .orders import (
    AsyncOrderSync,
    Order,
    OrderData,
    OrderProduct,
    OrderSaveResult,
    OrderSync,
    create_order,
)
from .rate_limit import AsyncRateLimiter, InMemoryRateLimiter, RateLimiter, SlidingWindow
from .tracking import TrackingScript
from .types import (
    ImportState,
    ImportStatus,
    ListType,
    MailingList,
    Newsletter,
    NewsletterStatus,
    Segment,
    SendResult,
    Subscriber,
    SubscriberEvent,
    SubscriberSearchResult,
    SubscriberStatus,
    TransactionalAction,
    TransactionalEvent,
    normalize_subscriber,
)
from .webhook import (
    LIST_WEBHOOK_EVENTS,
    WebhookEvent,
    WebhookEventType,
    is_webhook_secret_valid,
    parse_webhook_events,
    webhook_events_from_asgi,
    webhook_events_from_body,
    webhook_events_from_form,
    webhook_events_from_wsgi,
)

__all__ = [
    "LIST_WEBHOOK_EVENTS",
    "MAX_CC",
    "NOT_GIVEN",
    "AccessDeniedError",
    "AgentTools",
    "ApiError",
    "ApiErrorCode",
    "AsyncAgentTools",
    "AsyncNewsman",
    "AsyncOAuthClient",
    "AsyncOrderSync",
    "AsyncRateLimiter",
    "AsyncSubscriberImporter",
    "AsyncTransactionalMailer",
    "AuthenticationError",
    "Config",
    "EmailAddress",
    "EmailAttachment",
    "EmailData",
    "EmailImage",
    "EmailRecipient",
    "ImportInterruptedError",
    "ImportState",
    "ImportStatus",
    "ImportSubscriber",
    "InMemoryRateLimiter",
    "InvalidArgumentError",
    "InvalidResponseError",
    "ListType",
    "MailingList",
    "McpServer",
    "MissingParameterError",
    "Newsletter",
    "NewsletterStatus",
    "Newsman",
    "NewsmanError",
    "NotGiven",
    "OAuthClient",
    "OAuthError",
    "OAuthErrorCode",
    "OAuthToken",
    "Order",
    "OrderData",
    "OrderProduct",
    "OrderSaveResult",
    "OrderSync",
    "RateLimitError",
    "RateLimiter",
    "Segment",
    "SendResult",
    "SendState",
    "SendStatus",
    "ServerError",
    "SlidingWindow",
    "Subscriber",
    "SubscriberEvent",
    "SubscriberImporter",
    "SubscriberSearchResult",
    "SubscriberStatus",
    "ToolError",
    "TrackingScript",
    "TransactionalAction",
    "TransactionalEvent",
    "TransactionalMailer",
    "TransportError",
    "UnknownOperationError",
    "WebhookEvent",
    "WebhookEventType",
    "__version__",
    "async_read_csv_rows",
    "async_save_csv_file",
    "attachment_from_file",
    "build_email",
    "create_order",
    "is_webhook_secret_valid",
    "normalize_subscriber",
    "operations",
    "paging",
    "parse_webhook_events",
    "read_csv_rows",
    "save_csv_file",
    "to_and_cc",
    "webhook_events_from_asgi",
    "webhook_events_from_body",
    "webhook_events_from_form",
    "webhook_events_from_wsgi",
]

# The way of a Python library: without this, an application that has not set up logging gets
# every warning of the client printed on stderr by Python's handler of last resort.
_logging.getLogger("newsman").addHandler(_logging.NullHandler())
