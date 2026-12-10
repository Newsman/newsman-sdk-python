"""Connects an application to a customer's NewsMAN account without asking for an API key.

The customer approves the application at NewsMAN and the application receives a key.

    oauth = OAuthClient(
        "myapp",
        client_secret=os.environ["NEWSMAN_OAUTH_SECRET"],
        redirect_uri="https://myapp.example/newsman/callback",
    )

    # 1. Send the customer to NewsMAN.
    state = OAuthClient.generate_state()            # keep it in the session
    redirect(oauth.authorization_url(state))

    # 2. In the callback: check the answer and exchange the code for a key.
    code = oauth.code_from_callback(request.url, state_from_session)
    token = oauth.exchange_code(code)
    newsman = token.client()

    # 3. When the customer disconnects the application.
    oauth.revoke(token.access_token)

For async code use :class:`AsyncOAuthClient`: the same, with ``await`` before ``exchange_code()``
and ``revoke()``. The client id and the client secret are issued by NewsMAN, by hand, for each
application.
"""

from __future__ import annotations

import json
import math
import re
import secrets
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, Final, TypedDict
from urllib.parse import parse_qsl, quote, quote_plus, urlsplit

from . import _flow, _js
from ._core import Send
from ._util import constant_time_equal
from ._version import __version__
from .client import AsyncNewsman, Newsman
from .errors import InvalidArgumentError, OAuthError, OAuthErrorCode
from .transport import (
    AsyncHttpxTransport,
    AsyncTransport,
    HttpRequest,
    HttpResponse,
    StdlibTransport,
    Transport,
)

if TYPE_CHECKING:
    from types import TracebackType

    from ._flow import Flow

__all__ = [
    "DEFAULT_OAUTH_BASE_URL",
    "AsyncOAuthClient",
    "OAuthClient",
    "OAuthClientOptions",
    "OAuthList",
    "OAuthToken",
]

DEFAULT_OAUTH_BASE_URL: Final = "https://newsman.app/admin/oauth/"

#: Seconds one HTTP call may take.
_DEFAULT_TIMEOUT: Final = 30.0

#: The settings of a client an OAuth token decides itself.
_OWN_SETTINGS: Final = ("token", "user_id", "api_key")

#: What a callback can carry.
_CALLBACK_FIELDS: Final = ("state", "error", "error_description", "code")

_BASE_URL = re.compile(r"https://[^\s/?#]+(/[^\s?#]*)?")


class OAuthList(TypedDict):
    """One list the key may work with.

    {"list_id": "1000", "name": "Main", "type": "newsletter"}
    """

    list_id: str
    name: str
    #: "newsletter" or "sms".
    type: str


class _OAuthClientOptionsRequired(TypedDict):
    user_id: str
    #: The API key of the customer's account.
    api_key: str


class OAuthClientOptions(_OAuthClientOptionsRequired, total=False):
    """The settings of a client for a customer's account: ``Newsman(**options)``.

    {"user_id": "4711", "api_key": "...", "endpoint": "https://ssl.newsman.app/api/v2/"}
    """

    #: The API base URL of the account, when NewsMAN gave one.
    endpoint: str


class OAuthToken:
    """What NewsMAN returns when an authorization code is exchanged.

    An API key for the customer's account, the lists it may work with, and the API endpoint of
    the account.

        token = oauth.exchange_code(code)
        store(token.access_token, token.user_id, token.api_endpoint)
        newsman = token.client()

    The key does not expire; it stops working when the customer or the application revokes it.
    Store ``access_token``, ``user_id`` and ``api_endpoint``. The key is kept out of ``repr()``,
    of ``print()`` and of ``to_dict()``, and a token cannot be pickled: read ``access_token`` to
    store it. A token cannot be changed after it was made.

    :param data: The decoded token answer
    """

    __slots__ = (
        "__access_token",
        "__raw",
        "_api_endpoint",
        "_firstname",
        "_lastname",
        "_lists",
        "_lists_data",
        "_user_id",
        "_username",
    )

    _user_id: str
    _api_endpoint: str
    _lists: tuple[str, ...]
    _lists_data: dict[str, OAuthList]
    _username: str
    _firstname: str
    _lastname: str

    def __init__(self, data: Mapping[str, Any]) -> None:
        if not isinstance(data, Mapping):
            raise InvalidArgumentError("The token answer must be a dict.")
        endpoint = data.get("api_endpoint")
        lists = data.get("lists")

        set_ = object.__setattr__
        set_(self, "_OAuthToken__raw", dict(data))
        set_(self, "_OAuthToken__access_token", _text(data.get("access_token")))
        set_(self, "_user_id", _text(data.get("user_id")))
        set_(self, "_api_endpoint", endpoint if isinstance(endpoint, str) else "")
        set_(
            self,
            "_lists",
            tuple(
                id
                for id in map(_text, lists if isinstance(lists, (list, tuple)) else ())
                if id != ""
            ),
        )
        set_(self, "_lists_data", _lists_data(data.get("lists_data")))
        set_(self, "_username", _text(data.get("username")))
        set_(self, "_firstname", _text(data.get("firstname")))
        set_(self, "_lastname", _text(data.get("lastname")))

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("An OAuth token cannot be changed.")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("An OAuth token cannot be changed.")

    @property
    def access_token(self) -> str:
        """The API key of the customer's account. Store it together with the user id."""
        token: str = object.__getattribute__(self, "_OAuthToken__access_token")

        return token

    @property
    def raw(self) -> dict[str, Any]:
        """The whole answer of NewsMAN, the key included."""
        raw: dict[str, Any] = object.__getattribute__(self, "_OAuthToken__raw")

        return dict(raw)

    @property
    def user_id(self) -> str:
        """The numeric user id of the customer's account."""
        return self._user_id

    @property
    def api_endpoint(self) -> str:
        """The API base URL of the account. Store it: it may differ from the default."""
        return self._api_endpoint

    @property
    def lists(self) -> tuple[str, ...]:
        """The ids of the lists the key may work with."""
        return self._lists

    @property
    def lists_data(self) -> dict[str, OAuthList]:
        """List id => id, name and type; may be empty, rely on ``lists``."""
        return {id: entry.copy() for id, entry in self._lists_data.items()}

    @property
    def username(self) -> str:
        """The user name of the customer at NewsMAN."""
        return self._username

    @property
    def firstname(self) -> str:
        """The first name of the customer."""
        return self._firstname

    @property
    def lastname(self) -> str:
        """The last name of the customer."""
        return self._lastname

    def to_options(self) -> OAuthClientOptions:
        """The settings of a client for the customer's account, the key included.

            newsman = Newsman(**token.to_options(), timeout=10)

        :returns: ``user_id`` and ``api_key``, and ``endpoint`` when NewsMAN gave one
        """
        options: OAuthClientOptions = {"user_id": self.user_id, "api_key": self.access_token}
        if self.api_endpoint != "":
            options["endpoint"] = self.api_endpoint

        return options

    def client(self, **options: Any) -> Newsman:
        """A client for the customer's account, at the API endpoint the exchange returned.

            newsman = token.client()
            lists = newsman.list.all()

        :param options: More settings of :class:`~newsman.Newsman` (``timeout``,
            ``user_agent_suffix``, ``transport``, ...); not the token
        :raises InvalidArgumentError: When the token holds no usable key or endpoint, or the
            options name the token
        """
        return Newsman(**self._settings(options))

    def async_client(self, **options: Any) -> AsyncNewsman:
        """An async client for the customer's account. See :meth:`client`.

            async with token.async_client() as newsman:
                lists = await newsman.list.all()

        :param options: More settings of :class:`~newsman.AsyncNewsman`; not the token
        :raises InvalidArgumentError: When the token holds no usable key or endpoint, or the
            options name the token
        """
        return AsyncNewsman(**self._settings(options))

    def to_dict(self) -> dict[str, Any]:
        """What can be logged: the user id, the endpoint and the lists, with the key masked.

        print(token.to_dict())      # {"access_token": "***", "user_id": "4711", ...}
        """
        return {
            "access_token": "***",
            "user_id": self.user_id,
            "api_endpoint": self.api_endpoint,
            "lists": list(self.lists),
        }

    def _settings(self, options: dict[str, Any]) -> dict[str, Any]:
        refused = sorted(set(options) & set(_OWN_SETTINGS))
        if refused:
            raise InvalidArgumentError(
                f"The client of an OAuth token cannot be given: {', '.join(refused)}."
            )

        return {**self.to_options(), **options}

    def __repr__(self) -> str:
        return (
            f"OAuthToken(access_token='***', user_id={self.user_id!r}, "
            f"api_endpoint={self.api_endpoint!r}, lists={list(self.lists)!r})"
        )

    def __reduce__(self) -> tuple[Any, ...]:
        # Pickling would write the key to wherever the pickle goes (a cache, a session, a queue).
        raise TypeError(
            "An OAuth token holds the API key and cannot be pickled: store access_token, "
            "user_id and api_endpoint."
        )


class _OAuthBase:
    """What the two OAuth clients share: everything but who makes the HTTP calls."""

    __slots__ = (
        "__client_secret",
        "_base_url",
        "_client_id",
        "_owns_transport",
        "_redirect_uri",
        "_timeout",
        "_transport",
    )

    _client_id: str
    _redirect_uri: str
    _base_url: str
    _timeout: float
    _transport: Any
    _owns_transport: bool

    def _setup(
        self,
        client_id: str,
        client_secret: str | None,
        redirect_uri: str,
        base_url: str | None,
        timeout: float | None,
    ) -> None:
        if not isinstance(client_id, str) or client_id.strip() == "":
            raise InvalidArgumentError("The OAuth client id is empty.")
        if client_secret is not None and not isinstance(client_secret, str):
            raise InvalidArgumentError("The OAuth client secret must be text.")
        if not _is_callback_url(redirect_uri):
            raise InvalidArgumentError(
                "The OAuth callback URL must be an absolute http or https URL."
            )
        if base_url is None:
            base_url = DEFAULT_OAUTH_BASE_URL
        if not isinstance(base_url, str) or _BASE_URL.fullmatch(base_url) is None:
            raise InvalidArgumentError(
                "The OAuth base URL must be an https URL without a query string."
            )
        if timeout is None:
            timeout = _DEFAULT_TIMEOUT
        if not _js.is_number(timeout) or not math.isfinite(timeout) or timeout <= 0:
            raise InvalidArgumentError("The timeout must be greater than zero (in seconds).")

        self._client_id = client_id
        self.__client_secret = None if client_secret == "" else client_secret
        self._redirect_uri = redirect_uri
        self._base_url = base_url.rstrip("/") + "/"
        self._timeout = float(timeout)

    @property
    def client_id(self) -> str:
        """The client id NewsMAN issued for the application."""
        return self._client_id

    @property
    def redirect_uri(self) -> str:
        """The callback URL registered for the application."""
        return self._redirect_uri

    @property
    def base_url(self) -> str:
        """The base URL of NewsMAN's OAuth pages, with the last slash."""
        return self._base_url

    @staticmethod
    def generate_state() -> str:
        """A random value to send as "state" and to keep in the customer's session.

            state = OAuthClient.generate_state()
            session["newsman_oauth_state"] = state

        :returns: 32 hexadecimal characters
        """
        return secrets.token_hex(16)

    def authorization_url(self, state: str, extra_params: Mapping[str, str] | None = None) -> str:
        """The URL to send the customer's browser to.

            url = oauth.authorization_url(state)

        :param state: The value of :meth:`generate_state`, kept in the session
        :param extra_params: More query parameters, when NewsMAN asked for some
        :raises InvalidArgumentError: When the state is empty: without it the callback cannot be
            told from one an attacker made up
        """
        if not isinstance(state, str) or state == "":
            raise InvalidArgumentError(
                "The OAuth state is empty. Use OAuthClient.generate_state() and keep the value "
                "in the session."
            )
        params: dict[str, str] = {
            "response_type": "code",
            "client_id": self.client_id,
            "scope": "api",
            "redirect_uri": self.redirect_uri,
        }
        if extra_params is not None and not isinstance(extra_params, Mapping):
            raise InvalidArgumentError("The extra parameters must be a dict of name => text.")
        for name, value in (extra_params or {}).items():
            if name not in params:
                params[name] = value
        params["state"] = state

        try:
            query = "&".join(
                f"{quote(str(name), safe='')}={quote(str(value), safe='')}"
                for name, value in params.items()
            )
        except UnicodeEncodeError:
            raise InvalidArgumentError(
                "A parameter of the authorization URL is not valid Unicode text."
            ) from None

        return f"{self.base_url}authorize?{query}"

    def code_from_callback(self, callback: object, expected_state: str) -> str:
        """Reads the callback NewsMAN sent the customer's browser to.

            code = oauth.code_from_callback(request.url, session.pop("newsman_oauth_state", ""))
            code = oauth.code_from_callback(request.GET, state)          # Django
            code = oauth.code_from_callback(request.args, state)         # Flask

        :param callback: The callback request: its full URL, its query string (``str`` or
            ``bytes``), a split URL (``urllib.parse.urlsplit()``), or its query parameters as a
            mapping of name => text
        :param expected_state: The state the flow was started with. An empty one (the session
            expired, the flow was never started here) is refused like a wrong one.
        :returns: The authorization code
        :raises OAuthError: When the state is not the expected one (possible forgery), when the
            customer did not approve (see ``is_declined_by_user``), or when no code came back
        """
        query = _query_of(callback)
        state = query.get("state")
        if (
            not isinstance(expected_state, str)
            or expected_state == ""
            or not _same_text(expected_state, state if isinstance(state, str) else "")
        ):
            raise OAuthError(
                OAuthErrorCode.STATE_MISMATCH,
                "the callback does not belong to this authorization request",
            )
        error = query.get("error")
        if error is not None:
            description = query.get("error_description")

            raise OAuthError(
                error[:100] if isinstance(error, str) else OAuthErrorCode.INVALID_REQUEST,
                description[:300] if isinstance(description, str) else "",
            )
        code = query.get("code")
        if not isinstance(code, str) or code == "":
            raise OAuthError(
                OAuthErrorCode.INVALID_REQUEST, "the callback carries no authorization code"
            )

        return code

    def to_dict(self) -> dict[str, Any]:
        """The settings, with the client secret masked (None when the client has none).

        print(oauth.to_dict())      # {"client_id": "myapp", "client_secret": "***", ...}
        """
        return {
            "client_id": self.client_id,
            "client_secret": None if self.__client_secret is None else "***",
            "redirect_uri": self.redirect_uri,
            "base_url": self.base_url,
        }

    def __repr__(self) -> str:
        return (
            f"{type(self).__name__}("
            + ", ".join(f"{name}={value!r}" for name, value in self.to_dict().items())
            + ")"
        )

    def __reduce__(self) -> tuple[Any, ...]:
        raise TypeError("An OAuth client holds the client secret and cannot be pickled.")

    # -- the two HTTP calls, written once ------------------------------------------------------

    def _exchange(self, code: str) -> Flow[OAuthToken]:
        if not isinstance(code, str) or code == "":
            raise InvalidArgumentError("The authorization code is empty.")
        params = {
            "grant_type": "authorization_code",
            "code": code,
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
        }
        if self.__client_secret is not None:
            params["client_secret"] = self.__client_secret

        status, data = yield from self._post("token", params)
        if status != 200 or "access_token" not in data or "user_id" not in data:
            raise _error_from(status, data)

        return OAuthToken(data)

    def _revoke(self, access_token: str) -> Flow[bool]:
        if not isinstance(access_token, str) or access_token == "":
            raise InvalidArgumentError("The key to revoke is empty.")

        status, data = yield from self._post("revoke", {"token": access_token})
        if status == 200:
            return True
        if data.get("error") == OAuthErrorCode.INVALID_TOKEN:
            return False

        raise _error_from(status, data)

    def _post(self, path: str, params: Mapping[str, str]) -> Flow[tuple[int, dict[str, Any]]]:
        request = HttpRequest(
            "POST",
            self.base_url + path,
            {
                "Content-Type": "application/x-www-form-urlencoded",
                "Accept": "application/json",
                "User-Agent": f"newsman-sdk-python/{__version__}",
            },
            _form_body(params),
        )
        response: HttpResponse = yield Send(request, self._timeout)

        return response.status, _decoded(response.body)


class OAuthClient(_OAuthBase):
    """The OAuth flow of NewsMAN, for blocking code.

        oauth = OAuthClient(
            "myapp",
            client_secret=os.environ["NEWSMAN_OAUTH_SECRET"],
            redirect_uri="https://myapp.example/newsman/callback",
        )

    The client secret is kept out of ``repr()`` and of every error message. A redirect is never
    followed: it would carry the secret to another host.

    :param client_id: The client id NewsMAN issued for the application
    :param client_secret: The secret issued with the client id; left out for a client registered
        without one
    :param redirect_uri: The callback URL registered for the application. The same value is used
        to start the flow and to exchange the code.
    :param base_url: Default "https://newsman.app/admin/oauth/"
    :param timeout: Seconds one HTTP call may take. Default 30.
    :param transport: What makes the HTTP calls. Default:
        :class:`~newsman.transport.StdlibTransport`
    :raises InvalidArgumentError: When a setting cannot be used
    """

    __slots__ = ()

    _transport: Transport

    def __init__(
        self,
        client_id: str,
        *,
        client_secret: str | None = None,
        redirect_uri: str,
        base_url: str | None = None,
        timeout: float | None = None,
        transport: Transport | None = None,
    ) -> None:
        if transport is not None and not callable(getattr(transport, "send", None)):
            raise InvalidArgumentError("The transport must have a send(request, timeout) method.")
        self._setup(client_id, client_secret, redirect_uri, base_url, timeout)
        self._transport = transport if transport is not None else StdlibTransport()
        self._owns_transport = transport is None

    def exchange_code(self, code: str) -> OAuthToken:
        """Exchanges the authorization code for an API key.

        Do it as soon as the code arrives: a code lives five hours.

            token = oauth.exchange_code(code)

        :param code: The code :meth:`code_from_callback` returned
        :raises OAuthError: When NewsMAN refuses the exchange (see ``error``)
        :raises TransportError: When no HTTP response was received
        :raises InvalidArgumentError: When the code is empty
        """
        return _flow.run(self._exchange(code), self._handle)

    def revoke(self, access_token: str) -> bool:
        """Gives a key back, for example when the customer uninstalls the application.

            oauth.revoke(token.access_token)

        :param access_token: The key to revoke
        :returns: True when the key was revoked now, False when it was already revoked or unknown
        :raises OAuthError: When the key cannot be revoked here (see ``error``)
        :raises TransportError: When no HTTP response was received
        :raises InvalidArgumentError: When the key is empty
        """
        return _flow.run(self._revoke(access_token), self._handle)

    def close(self) -> None:
        """Closes the connections this client keeps open. The client can still be used after."""
        if self._owns_transport:
            close = getattr(self._transport, "close", None)
            if callable(close):
                close()

    def __enter__(self) -> OAuthClient:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def _handle(self, step: object) -> Any:
        if isinstance(step, Send):
            return self._transport.send(step.request, step.timeout)

        raise TypeError(f"Unknown step: {step!r}")  # pragma: no cover


class AsyncOAuthClient(_OAuthBase):
    """The OAuth flow of NewsMAN, for async code (FastAPI, Starlette, aiohttp, ...).

        oauth = AsyncOAuthClient(
            "myapp",
            client_secret=os.environ["NEWSMAN_OAUTH_SECRET"],
            redirect_uri="https://myapp.example/newsman/callback",
        )
        token = await oauth.exchange_code(code)
        newsman = token.async_client()

    The same as :class:`OAuthClient`, with ``await`` before :meth:`exchange_code` and
    :meth:`revoke`. It makes its calls with httpx: ``pip install "newsman-sdk[async]"``.

    The parameters are those of :class:`OAuthClient`; the transport needs an async ``send()``.
    Default: :class:`~newsman.transport.AsyncHttpxTransport`.
    """

    __slots__ = ()

    _transport: AsyncTransport

    def __init__(
        self,
        client_id: str,
        *,
        client_secret: str | None = None,
        redirect_uri: str,
        base_url: str | None = None,
        timeout: float | None = None,
        transport: AsyncTransport | None = None,
    ) -> None:
        if transport is not None and not callable(getattr(transport, "send", None)):
            raise InvalidArgumentError(
                "The transport must have an async send(request, timeout) method."
            )
        self._setup(client_id, client_secret, redirect_uri, base_url, timeout)
        self._transport = transport if transport is not None else AsyncHttpxTransport()
        self._owns_transport = transport is None

    async def exchange_code(self, code: str) -> OAuthToken:
        """Exchanges the authorization code for an API key. See :meth:`OAuthClient.exchange_code`.

            token = await oauth.exchange_code(code)

        :param code: The code :meth:`code_from_callback` returned
        :raises OAuthError: When NewsMAN refuses the exchange (see ``error``)
        :raises TransportError: When no HTTP response was received
        :raises InvalidArgumentError: When the code is empty
        """
        return await _flow.arun(self._exchange(code), self._handle)

    async def revoke(self, access_token: str) -> bool:
        """Gives a key back. See :meth:`OAuthClient.revoke`.

            await oauth.revoke(token.access_token)

        :param access_token: The key to revoke
        :returns: True when the key was revoked now, False when it was already revoked or unknown
        :raises OAuthError: When the key cannot be revoked here (see ``error``)
        :raises TransportError: When no HTTP response was received
        :raises InvalidArgumentError: When the key is empty
        """
        return await _flow.arun(self._revoke(access_token), self._handle)

    async def aclose(self) -> None:
        """Closes the connections this client keeps open."""
        if self._owns_transport:
            close: Any = getattr(self._transport, "aclose", None)
            if close is not None:
                await close()

    async def __aenter__(self) -> AsyncOAuthClient:
        return self

    async def __aexit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.aclose()

    async def _handle(self, step: object) -> Any:
        if isinstance(step, Send):
            return await self._transport.send(step.request, step.timeout)

        raise TypeError(f"Unknown step: {step!r}")  # pragma: no cover


def _text(value: object) -> str:
    """A text or a number as text; empty for anything else."""
    if isinstance(value, str):
        return value

    return _js.number_text(value) if _js.is_number(value) else ""


def _lists_data(given: object) -> dict[str, OAuthList]:
    entries: list[tuple[str, Any]] = []
    if isinstance(given, Mapping):
        entries = [(str(key), entry) for key, entry in given.items()]
    elif isinstance(given, (list, tuple)):
        entries = [(str(index), entry) for index, entry in enumerate(given)]

    lists: dict[str, OAuthList] = {}
    for key, entry in entries:
        if not isinstance(entry, Mapping):
            continue
        list_id = _text(entry.get("list_id")) or key
        lists[list_id] = {
            "list_id": list_id,
            "name": _text(entry.get("name")),
            "type": _text(entry.get("type")),
        }

    return lists


def _is_callback_url(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        url = urlsplit(value.strip())
        _ = url.port
    except ValueError:
        return False

    return url.scheme in ("http", "https") and bool(url.hostname)


def _same_text(expected: str, given: str) -> bool:
    return constant_time_equal(expected, given)


def _query_of(callback: object) -> dict[str, Any]:
    """The query parameters of a callback, whatever form it was given in."""
    if isinstance(callback, (bytes, bytearray)):
        callback = bytes(callback).decode("utf-8", "replace")
    if isinstance(callback, str):
        _, mark, after = callback.partition("?")
        query = after if mark else (callback if "=" in callback else "")

        return _parsed(query.partition("#")[0])
    if isinstance(callback, type):
        return {}
    if callable(getattr(callback, "get", None)):
        return _picked(callback)

    # A split URL: urllib.parse.urlsplit(), or the URL object of a framework.
    query_part = getattr(callback, "query", None)
    if isinstance(query_part, (bytes, bytearray)):
        query_part = bytes(query_part).decode("utf-8", "replace")
    if isinstance(query_part, str):
        return _parsed(query_part)
    if not isinstance(query_part, type) and callable(getattr(query_part, "get", None)):
        return _picked(query_part)

    return {}


def _parsed(query: str) -> dict[str, Any]:
    # A parameter given twice: the last one counts.
    return dict(parse_qsl(query, keep_blank_values=True))


def _picked(source: Any) -> dict[str, Any]:
    return {name: source.get(name) for name in _CALLBACK_FIELDS}


def _form_body(params: Mapping[str, str]) -> bytes:
    """A form body, written as a browser writes it."""
    try:
        return "&".join(
            f"{_form_encode(name)}={_form_encode(value)}" for name, value in params.items()
        ).encode("ascii")
    except UnicodeEncodeError:
        # Neither the message nor its cause may show the value: it may be the secret or a key.
        raise InvalidArgumentError("A value sent to NewsMAN is not valid Unicode text.") from None


def _form_encode(text: str) -> str:
    return quote_plus(text, safe="*").replace("~", "%7E")


def _refuse_constant(name: str) -> None:
    # NaN and Infinity are not JSON, though Python reads them.
    raise ValueError(name)


def _decoded(body: str) -> dict[str, Any]:
    try:
        decoded = json.loads(body, parse_constant=_refuse_constant)
    except (ValueError, RecursionError):
        # Not an OAuth answer: reported by the caller.
        return {}

    return decoded if isinstance(decoded, dict) else {}


def _error_from(status: int, data: Mapping[str, Any]) -> OAuthError:
    error = data.get("error")
    if isinstance(error, str) and error != "":
        description = data.get("error_description")

        return OAuthError(error, description if isinstance(description, str) else "")

    return OAuthError(
        OAuthErrorCode.INVALID_RESPONSE,
        f"NewsMAN answered HTTP {status} with a body that is not an OAuth answer",
    )
