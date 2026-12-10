"""The checked settings of a client."""

from __future__ import annotations

import math
import re
import sys
from typing import TYPE_CHECKING, Any, Final
from urllib.parse import urlsplit

from ._version import __version__
from .errors import InvalidArgumentError

if TYPE_CHECKING:
    from .rate_limit import AsyncRateLimiter, RateLimiter

DEFAULT_ENDPOINT: Final = "https://api.newsman.app/v2/"
#: Seconds one HTTP call may take.
DEFAULT_TIMEOUT: Final = 30.0
DEFAULT_MAX_RETRIES: Final = 2
#: Seconds before the first retry.
DEFAULT_RETRY_DELAY: Final = 0.5

_TOKEN = re.compile(r"[0-9]+-[A-Za-z0-9]+")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


class Config:
    """The checked, read-only settings of a client.

    The token is kept out of ``repr()``, of ``print()`` and of debugging tools that print the
    attributes of an object.
    """

    __slots__ = (
        "__token",
        "endpoint",
        "max_retries",
        "rate_limiter",
        "retry_delay",
        "text_protection",
        "timeout",
        "user_agent_suffix",
        "wait_on_rate_limit",
    )

    endpoint: str
    timeout: float
    user_agent_suffix: str
    text_protection: bool
    max_retries: int
    retry_delay: float
    wait_on_rate_limit: bool
    rate_limiter: RateLimiter | AsyncRateLimiter | None

    def __init__(
        self,
        token: str | None = None,
        *,
        user_id: str | int | None = None,
        api_key: str | None = None,
        endpoint: str | None = None,
        timeout: float | None = None,
        user_agent_suffix: str | None = None,
        text_protection: bool = True,
        max_retries: int | None = None,
        retry_delay: float | None = None,
        wait_on_rate_limit: bool = False,
        rate_limiter: RateLimiter | AsyncRateLimiter | None = None,
    ) -> None:
        set_ = object.__setattr__
        set_(self, "_Config__token", _read_token(token, user_id, api_key))
        set_(self, "endpoint", _read_endpoint(endpoint))
        set_(self, "timeout", _read_positive(timeout, DEFAULT_TIMEOUT, "The timeout"))
        set_(self, "user_agent_suffix", _read_user_agent_suffix(user_agent_suffix))
        set_(self, "text_protection", bool(text_protection))
        set_(self, "max_retries", _read_max_retries(max_retries))
        set_(self, "retry_delay", _read_retry_delay(retry_delay))
        set_(self, "wait_on_rate_limit", bool(wait_on_rate_limit))
        set_(self, "rate_limiter", rate_limiter)

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("The settings of a client cannot be changed; make a new client.")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("The settings of a client cannot be changed; make a new client.")

    @property
    def token(self) -> str:
        """The authorization token: "<user_id>-<api_key>"."""
        token: str = object.__getattribute__(self, "_Config__token")

        return token

    @property
    def user_id(self) -> str:
        """The numeric user id, the part of the token before the dash."""
        return self.token.partition("-")[0]

    @property
    def user_agent(self) -> str:
        """The User-Agent header the client sends."""
        python = f"python/{sys.version_info.major}.{sys.version_info.minor}"
        user_agent = f"newsman-sdk-python/{__version__} {python}"

        return (
            user_agent if self.user_agent_suffix == "" else f"{user_agent} {self.user_agent_suffix}"
        )

    def replace(self, **changes: Any) -> Config:
        """A copy of the settings with some of them changed."""
        values = self._values()
        unknown = sorted(set(changes) - set(values))
        if unknown:
            raise InvalidArgumentError(f"Unknown client setting: {', '.join(unknown)}.")
        values.update(changes)

        return Config(self.token, **values)

    def _values(self) -> dict[str, Any]:
        return {
            "endpoint": self.endpoint,
            "timeout": self.timeout,
            "user_agent_suffix": self.user_agent_suffix,
            "text_protection": self.text_protection,
            "max_retries": self.max_retries,
            "retry_delay": self.retry_delay,
            "wait_on_rate_limit": self.wait_on_rate_limit,
            "rate_limiter": self.rate_limiter,
        }

    def to_dict(self) -> dict[str, Any]:
        """The settings as a dict, with the API key masked."""
        values = self._values()
        limiter = values["rate_limiter"]
        values["rate_limiter"] = None if limiter is None else type(limiter).__name__

        return {"token": f"{self.user_id}-***", **values}

    def __repr__(self) -> str:
        return "Config(" + ", ".join(f"{k}={v!r}" for k, v in self.to_dict().items()) + ")"

    def __reduce__(self) -> tuple[Any, ...]:
        # Pickling would write the token to wherever the pickle goes (a cache, a queue).
        raise TypeError("The settings of a NewsMAN client hold the API key and cannot be pickled.")


def _read_token(token: str | None, user_id: str | int | None, api_key: str | None) -> str:
    if isinstance(token, str):
        value = token.strip()
    elif user_id is not None and isinstance(api_key, str):
        value = f"{str(user_id).strip()}-{api_key.strip()}"
    else:
        raise InvalidArgumentError(
            'Give the NewsMAN authorization token ("<user_id>-<api_key>"), or the user id and '
            "the API key."
        )

    if _TOKEN.fullmatch(value) is None:
        raise InvalidArgumentError(
            "The NewsMAN authorization token must be the numeric user id and the API key joined "
            'by a dash: "<user_id>-<api_key>".'
        )

    return value


def _read_endpoint(value: str | None) -> str:
    if value is None:
        return DEFAULT_ENDPOINT
    if not isinstance(value, str):
        raise InvalidArgumentError("The NewsMAN API endpoint must be an absolute https URL.")

    endpoint = value.strip()
    try:
        url = urlsplit(endpoint)
        hostname = url.hostname or ""
        _ = url.port
    except ValueError:
        raise InvalidArgumentError(
            "The NewsMAN API endpoint must be an absolute https URL."
        ) from None

    if hostname == "" or url.scheme not in ("https", "http"):
        raise InvalidArgumentError("The NewsMAN API endpoint must be an absolute https URL.")
    if url.scheme == "http" and hostname not in ("localhost", "127.0.0.1", "::1"):
        raise InvalidArgumentError(
            "The NewsMAN API endpoint must use https: the authorization token would travel "
            "unencrypted over http."
        )
    if url.username is not None or url.password is not None or "?" in endpoint or "#" in endpoint:
        raise InvalidArgumentError(
            "The NewsMAN API endpoint must not carry credentials, a query string or a fragment."
        )
    if _CONTROL.search(endpoint) or " " in endpoint:
        raise InvalidArgumentError("The NewsMAN API endpoint must be an absolute https URL.")

    return endpoint.rstrip("/") + "/"


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _read_positive(value: float | None, fallback: float, what: str) -> float:
    if value is None:
        return fallback
    if not _is_number(value) or value <= 0:
        raise InvalidArgumentError(f"{what} must be greater than zero (in seconds).")

    return float(value)


def _read_user_agent_suffix(value: str | None) -> str:
    if value is not None and not isinstance(value, str):
        raise InvalidArgumentError("The User-Agent suffix must be text.")
    suffix = (value or "").strip()
    if _CONTROL.search(suffix):
        raise InvalidArgumentError("The User-Agent suffix must not contain control characters.")
    if not suffix.isascii():
        raise InvalidArgumentError("The User-Agent suffix must be plain ASCII text.")

    return suffix


def _read_max_retries(value: int | None) -> int:
    if value is None:
        return DEFAULT_MAX_RETRIES
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise InvalidArgumentError("The number of retries must be a whole number, zero or more.")

    return value


def _read_retry_delay(value: float | None) -> float:
    if value is None:
        return DEFAULT_RETRY_DELAY
    if not _is_number(value) or value < 0:
        raise InvalidArgumentError("The retry delay cannot be negative (it is in seconds).")

    return float(value)
