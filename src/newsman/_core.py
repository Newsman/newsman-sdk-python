"""What a call does, without the network: the request, the answer, the retries.

Both clients run :func:`execute` (see ``_flow``), so they cannot behave differently.
"""

from __future__ import annotations

import contextlib
import json
import math
import random
import re
import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

from . import operations
from ._encoding import _refuse_constant, protect_text, to_json_bytes, to_query_string
from ._flow import Sleep
from ._not_given import NotGiven
from .errors import (
    ApiError,
    InvalidArgumentError,
    InvalidResponseError,
    NewsmanError,
    RateLimitError,
    ServerError,
    TransportError,
    api_error_from_envelope,
)
from .transport import HttpRequest, HttpResponse

if TYPE_CHECKING:
    import logging

    from ._flow import Flow
    from .config import Config

#: A GET operation whose query string would be longer than this many characters is sent as POST
#: with a JSON body, which NewsMAN accepts for every GET operation.
MAX_QUERY_STRING_LENGTH = 4096

#: Seconds NewsMAN refuses an account after its rate limit was hit, plus a margin.
RATE_LIMIT_WAIT = 61.0

Format = Literal["json", "csv"]

_OPERATION = re.compile(r"([a-z][a-z0-9]*)\.([A-Za-z][A-Za-z0-9_]*)")


@dataclass(frozen=True)
class Acquire:
    """Step: ask the rate limiter for a turn."""

    operation: str


@dataclass(frozen=True)
class Send:
    """Step: make the HTTP call."""

    request: HttpRequest
    timeout: float


def build_request(
    config: Config, operation: str, given: Mapping[str, Any], format: Format = "json"
) -> HttpRequest:
    match = _OPERATION.fullmatch(operation) if isinstance(operation, str) else None
    if match is None:
        raise InvalidArgumentError(
            'The operation must be "namespace.method", for example "subscriber.saveSubscribe".'
        )
    if not isinstance(given, Mapping):
        raise InvalidArgumentError(
            f"The parameters of {operation} must be a dict of parameter name => value."
        )

    params: dict[str, Any] = {}
    for name, value in given.items():
        if not isinstance(name, str) or name == "":
            raise InvalidArgumentError(
                f"The parameters of {operation} must be a dict of parameter name => value."
            )
        if not isinstance(value, NotGiven):
            params[name] = value

    # NewsMAN requires some parameters even when they are null.
    types = operations.param_types(operation)
    for name in operations.required_params(operation):
        if name not in params and "null" in types.get(name, "").split("|"):
            params[name] = None

    if config.text_protection:
        params = protect_text(params, types)

    url = f"{config.endpoint}{match.group(1)}/{match.group(2)}{'.csv' if format == 'csv' else ''}"
    headers = {
        "Authorization": f"Bearer {config.token}",
        "Accept": "text/csv, application/json" if format == "csv" else "application/json",
        "User-Agent": config.user_agent,
    }

    if operations.http_method(operation) == "GET":
        query = to_query_string(params)
        if len(query) <= MAX_QUERY_STRING_LENGTH:
            return HttpRequest("GET", url if query == "" else f"{url}?{query}", headers)

    return HttpRequest(
        "POST", url, {**headers, "Content-Type": "application/json"}, to_json_bytes(params)
    )


def decode_response(operation: str, response: HttpResponse) -> Any:
    try:
        data = json.loads(response.body, parse_constant=_refuse_constant)
    except (ValueError, RecursionError):
        raise InvalidResponseError(
            f"NewsMAN answered {operation} with HTTP {response.status} and a body that is not "
            "JSON.",
            operation,
            response.status,
            response.body,
        ) from None

    _raise_if_error_envelope(operation, response.status, data)

    if response.status != 200:
        raise InvalidResponseError(
            f"NewsMAN answered {operation} with HTTP {response.status} and no error envelope.",
            operation,
            response.status,
            response.body,
        )

    return data


def read_csv_response(operation: str, response: HttpResponse) -> str:
    """A CSV call answers HTTP 200 with the file; errors still come as the JSON envelope."""
    if response.status == 200 and "json" not in response.content_type.lower():
        return response.body

    try:
        data = json.loads(response.body, parse_constant=_refuse_constant)
    except (ValueError, RecursionError):
        data = None  # Not JSON either: reported below.
    _raise_if_error_envelope(operation, response.status, data)

    raise InvalidResponseError(
        f"NewsMAN answered {operation} with HTTP {response.status} and no CSV.",
        operation,
        response.status,
        response.body,
    )


def _raise_if_error_envelope(operation: str, status: int, data: object) -> None:
    if not isinstance(data, dict):
        return
    code, message = data.get("code"), data.get("message")
    scalar = (str, int, float, bool)
    if data.get("err") is True and isinstance(code, scalar) and isinstance(message, scalar):
        found = re.match(r"\s*([+-]?[0-9]+)", _scalar_text(code))

        raise api_error_from_envelope(
            _scalar_text(message), int(found.group(1)) if found else 0, operation, status
        )


def _scalar_text(value: str | float | bool) -> str:
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, float) and math.isfinite(value) and value == int(value):
        return str(int(value))

    return str(value)


def is_retryable(operation: str, error: NewsmanError) -> bool:
    """A failure is tried again only when repeating the call cannot do a thing twice."""
    is_read = operations.is_read(operation)

    if isinstance(error, TransportError):
        return is_read or error.connection_failed
    if isinstance(error, ServerError):
        return is_read
    if isinstance(error, InvalidResponseError):
        return is_read and error.status >= 500

    return False


def execute(
    config: Config,
    logger: logging.Logger,
    operation: str,
    params: Mapping[str, Any],
    format: Format,
) -> Flow[Any]:
    """One API call, with the rate limiter and the retries around it."""
    request = build_request(config, operation, params, format)
    retries = 0
    waited_on_rate_limit = False

    while True:
        if config.rate_limiter is not None:
            yield Acquire(operation)

        try:
            return (yield from _attempt(config, logger, operation, request, format))
        except NewsmanError as error:
            delay: float | None = None
            if isinstance(error, RateLimitError):
                if (
                    not waited_on_rate_limit
                    and config.wait_on_rate_limit
                    and not error.is_method_limit
                    and not error.is_client_side
                ):
                    waited_on_rate_limit = True
                    delay = RATE_LIMIT_WAIT
            elif retries < config.max_retries and is_retryable(operation, error):
                base = config.retry_delay * 2**retries
                # Spreads the retries of many clients apart; not a secret.
                delay = base + base * random.random() * 0.25  # noqa: S311
                retries += 1

            if delay is None:
                raise

            _log(
                logger,
                20,
                "NewsMAN API call %s is tried again in %d ms",
                (operation, round(delay * 1000)),
                {"operation": operation, "delay_ms": round(delay * 1000), "retry": retries},
            )
            yield Sleep(delay)


def _log(
    logger: logging.Logger,
    level: int,
    message: str,
    args: tuple[object, ...],
    context: dict[str, Any],
) -> None:
    # A failing logger must never break an API call.
    with contextlib.suppress(Exception):
        logger.log(level, message, *args, extra={"newsman": context})


def _attempt(
    config: Config, logger: logging.Logger, operation: str, request: HttpRequest, format: Format
) -> Flow[Any]:
    """One try. The log context never holds the token, the parameters or the response body."""
    started_at = time.monotonic()
    context: dict[str, Any] = {"operation": operation, "http_method": request.method}

    def log(level: int, message: str, *args: object, **more: object) -> None:
        context.update(more)
        context["duration_ms"] = round((time.monotonic() - started_at) * 1000)
        _log(logger, level, message, args, dict(context))

    try:
        response: HttpResponse = yield Send(request, config.timeout)
    except TransportError as error:
        log(40, "NewsMAN API call %s got no response: %s", operation, error.message,
            error=error.message)  # fmt: skip
        raise

    context["http_status"] = response.status
    try:
        result = (
            read_csv_response(operation, response)
            if format == "csv"
            else decode_response(operation, response)
        )
    except ApiError as error:
        log(30, "NewsMAN API call %s failed with code %d: %s", operation, error.code,
            error.message, error_code=error.code, error=error.message)  # fmt: skip
        raise
    except NewsmanError as error:
        log(40, "NewsMAN API call %s returned an unexpected response: %s", operation,
            error.message, error=error.message)  # fmt: skip
        raise

    log(10, "NewsMAN API call %s succeeded", operation)

    return result
