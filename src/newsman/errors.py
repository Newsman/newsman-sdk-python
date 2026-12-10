"""The errors the SDK raises. Every one inherits :class:`NewsmanError`.

try:
    newsman.subscriber.get_by_email(list_id=list_id, email=email)
except ApiError as error:
    if error.code == 404:
        ...
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any, Final

if TYPE_CHECKING:
    from collections.abc import Sequence


class NewsmanError(Exception):
    """Base class of every error raised by the SDK."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message: str = message

    def __str__(self) -> str:
        return self.message


class ApiErrorCode:
    """API error codes that mean the same on every operation."""

    RATE_LIMIT: Final = 15
    INVALID_AUTHORIZATION_HEADER: Final = 21
    FORBIDDEN: Final = 403
    NOT_FOUND: Final = 404
    MISSING_PARAM: Final = 407
    INTERNAL_ERROR: Final = 500
    NO_SUCH_USER: Final = 501


class ApiError(NewsmanError):
    """NewsMAN refused the call and returned its error envelope.

    The envelope is ``{"err": true, "message": ..., "code": ...}``. The code is an API code, not
    an HTTP status: NewsMAN answers HTTP 400 for every error. The same number can mean different
    things on different operations, so read the code together with the operation.
    """

    def __init__(self, message: str, code: int, operation: str, status: int = 400) -> None:
        super().__init__(message)
        #: The API error code of the envelope.
        self.code: int = code
        #: The operation that failed, for example "subscriber.saveSubscribe".
        self.operation: str = operation
        #: The HTTP status of the answer (400 for almost every error).
        self.status: int = status

    def __reduce__(self) -> tuple[Any, ...]:
        # So the error reaches another process as itself (multiprocessing, a task queue).
        return (type(self), (self.message, self.code, self.operation, self.status))

    def __repr__(self) -> str:
        return (
            f"{type(self).__name__}({self.message!r}, code={self.code}, "
            f"operation={self.operation!r}, status={self.status})"
        )


class RateLimitError(ApiError):
    """Code 15: the account-wide limit or the limit of the called operation was exceeded.

    After the account-wide limit is hit, NewsMAN refuses the account for the next 60 seconds.
    """

    @property
    def is_method_limit(self) -> bool:
        """True when the limit of the called operation was hit, False for the account limit."""
        return "for method" in self.message.lower()

    @property
    def is_client_side(self) -> bool:
        """True when the SDK's own rate limiter refused the call before it was sent."""
        return self.status == 0


class AuthenticationError(ApiError):
    """The token is wrong, unknown, or not in the form "<user_id>-<api_key>"."""


class AccessDeniedError(ApiError):
    """The API key is a limited one and may not call this operation."""


class MissingParameterError(ApiError):
    """Code 407: a required parameter was not sent.

    NewsMAN requires some parameters even when their value is null.
    """

    @property
    def parameter(self) -> str | None:
        """The name of the missing parameter, or None when the message does not name it."""
        match = re.match(r"Missing required param\s+(\S+)", self.message, re.IGNORECASE)

        return match.group(1) if match else None


class UnknownOperationError(ApiError):
    """NewsMAN does not know the namespace or the method."""


class ServerError(ApiError):
    """Code 500: NewsMAN reported an internal error."""


def api_error_from_envelope(message: str, code: int, operation: str, status: int = 400) -> ApiError:
    """Builds the most specific error for an error envelope.

    The account-level errors are told apart by code and message, because operations reuse some
    of their codes (403, 404, 501) with other meanings.
    """
    kind: type[ApiError] = ApiError
    if code == ApiErrorCode.RATE_LIMIT:
        kind = RateLimitError
    elif code == ApiErrorCode.INVALID_AUTHORIZATION_HEADER:
        kind = AuthenticationError
    elif code == ApiErrorCode.FORBIDDEN:
        if re.match(r"Invalid API Key", message, re.IGNORECASE):
            kind = AuthenticationError
        elif re.match(r"API method .+ not allowed for this key", message, re.IGNORECASE):
            kind = AccessDeniedError
    elif code == ApiErrorCode.NOT_FOUND:
        if re.match(r"Unknown (namespace|method)\b", message, re.IGNORECASE):
            kind = UnknownOperationError
    elif code == ApiErrorCode.MISSING_PARAM:
        if re.match(r"Missing required param", message, re.IGNORECASE):
            kind = MissingParameterError
    elif code == ApiErrorCode.INTERNAL_ERROR:
        kind = ServerError
    elif code == ApiErrorCode.NO_SUCH_USER and re.match(
        r"No such user found", message, re.IGNORECASE
    ):
        kind = AuthenticationError

    return kind(message, code, operation, status)


class TransportError(NewsmanError):
    """No HTTP answer was received.

    The host was not found, the connection failed, the call took longer than the timeout, or the
    connection broke while the answer was read.
    """

    def __init__(
        self,
        message: str,
        *,
        code: str = "",
        connection_failed: bool = False,
        timed_out: bool = False,
    ) -> None:
        super().__init__(message)
        #: A short name of the reason: the name of the error Python or httpx raised
        #: ("ConnectionRefusedError", "gaierror", "ConnectError", ...), "TIMEOUT" for the timeout
        #: of the SDK, or "" when there is none.
        self.code: str = code
        #: True when the connection could not be made at all, so nothing was sent.
        self.connection_failed: bool = connection_failed
        #: True when the call was stopped by the timeout of the SDK.
        self.timed_out: bool = timed_out


class InvalidResponseError(NewsmanError):
    """NewsMAN (or something between it and us) answered with a response the API does not document.

    A body that is not JSON, or a status other than 200 without the error envelope.
    """

    def __init__(self, message: str, operation: str, status: int, body: str) -> None:
        super().__init__(message)
        self.operation: str = operation
        self.status: int = status
        #: The first 500 characters of the response body.
        self.body_excerpt: str = body[:500]

    def __reduce__(self) -> tuple[Any, ...]:
        return (type(self), (self.message, self.operation, self.status, self.body_excerpt))


class InvalidArgumentError(NewsmanError, ValueError):
    """The SDK was given something it cannot use.

    A bad token, a bad operation id, bad parameters.
    """


class ImportInterruptedError(NewsmanError):
    """An import in several calls stopped part-way.

    The first calls went through and NewsMAN is importing their subscribers, then a row could not
    be sent or a call failed. ``__cause__`` is what stopped it (an InvalidArgumentError for a bad
    row, or the error of the failed call). ``import_ids`` are the imports already queued: follow
    them as usual, and send again only the subscribers after ``subscribers_sent``.
    """

    def __init__(
        self, import_ids: Sequence[str], subscribers_sent: int, cause: BaseException
    ) -> None:
        super().__init__(
            f"The import stopped after {subscribers_sent} subscriber(s) were sent in "
            f"{len(import_ids)} import(s): {cause}"
        )
        #: The ids of the imports NewsMAN already queued.
        self.import_ids: tuple[str, ...] = tuple(import_ids)
        #: How many subscribers, from the start of the input, were sent.
        self.subscribers_sent: int = subscribers_sent
        self.__cause__ = cause

    def __reduce__(self) -> tuple[Any, ...]:
        return (type(self), (self.import_ids, self.subscribers_sent, self.__cause__))


class OAuthErrorCode:
    """The values of ``OAuthError.error``."""

    #: The customer did not approve, or cannot approve yet.
    ACCESS_DENIED: Final = "access_denied"
    #: There is no list the customer can grant access to.
    MISSING_LISTS: Final = "missing_lists"
    #: NewsMAN could not complete the step; nothing was stored and the step can be tried again.
    SERVER_ERROR: Final = "server_error"
    #: The code is unknown, older than five hours, or its grant is gone: run the flow again.
    INVALID_GRANT: Final = "invalid_grant"
    #: The client secret is missing or wrong, or the code belongs to another client.
    INVALID_CLIENT: Final = "invalid_client"
    INVALID_REQUEST: Final = "invalid_request"
    UNSUPPORTED_GRANT_TYPE: Final = "unsupported_grant_type"
    REDIRECT_URI_MISMATCH: Final = "redirect_uri_mismatch"
    #: The key is already revoked or unknown.
    INVALID_TOKEN: Final = "invalid_token"  # noqa: S105
    #: The key belongs to the NewsMAN mobile app and cannot be revoked through OAuth.
    UNSUPPORTED_TOKEN_TYPE: Final = "unsupported_token_type"  # noqa: S105
    #: Set by the SDK: the "state" of the callback is not the one the flow started with.
    STATE_MISMATCH: Final = "state_mismatch"
    #: Set by the SDK: the answer of NewsMAN could not be read.
    INVALID_RESPONSE: Final = "invalid_response"


class OAuthError(NewsmanError):
    """The OAuth flow failed.

    The customer did not approve, the callback does not belong to the request, or NewsMAN refused
    the code or the token.
    """

    def __init__(self, error: str, error_description: str = "") -> None:
        super().__init__(error if error_description == "" else f"{error}: {error_description}")
        #: The OAuth error value, for example "access_denied". See :class:`OAuthErrorCode`.
        self.error: str = error
        self.error_description: str = error_description

    @property
    def is_declined_by_user(self) -> bool:
        """True when the customer pressed the decline button: a normal outcome, not a failure."""
        return (
            self.error == OAuthErrorCode.ACCESS_DENIED
            and self.error_description == "end-user denied authorization"
        )
