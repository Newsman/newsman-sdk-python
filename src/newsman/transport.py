"""How the HTTP calls are made.

A transport takes one prepared request and returns the answer, or raises
:class:`~newsman.TransportError` when no answer came. The SDK has three:

- :class:`StdlibTransport` - the default of :class:`~newsman.Newsman`. It uses only what Python
  itself has (``http.client``), so nothing else has to be installed.
- :class:`AsyncHttpxTransport` - the default of :class:`~newsman.AsyncNewsman`. It needs the
  ``httpx`` package: ``pip install "newsman-sdk[async]"``.
- :class:`HttpxTransport` - httpx for the blocking client, for who wants its features (HTTP/2,
  SOCKS proxies, its own connection settings).

Write another one by giving an object with the same ``send()`` method.
"""

from __future__ import annotations

import base64
import http.client
import importlib
import os
import select
import socket
import ssl
import sys
import threading
import time
import zlib
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable
from urllib.parse import unquote, urlsplit
from urllib.request import getproxies, proxy_bypass

from .errors import InvalidArgumentError, TransportError

if TYPE_CHECKING:
    import httpx

__all__ = [
    "AsyncHttpxTransport",
    "AsyncTransport",
    "HttpRequest",
    "HttpResponse",
    "HttpxTransport",
    "StdlibTransport",
    "Transport",
]


@dataclass(frozen=True)
class HttpRequest:
    """One HTTP request, ready to be sent."""

    method: str
    url: str
    headers: Mapping[str, str] = field(default_factory=dict)
    body: bytes | None = None

    def __repr__(self) -> str:
        # The Authorization header holds the API key.
        return f"HttpRequest(method={self.method!r}, url={self.url.partition('?')[0]!r})"


@dataclass(frozen=True)
class HttpResponse:
    """One HTTP answer."""

    status: int
    #: Header name in lower case => value.
    headers: Mapping[str, str] = field(default_factory=dict)
    body: str = ""

    @property
    def content_type(self) -> str:
        return self.headers.get("content-type", "")


@runtime_checkable
class Transport(Protocol):
    """Makes the HTTP calls of the blocking client."""

    def send(self, request: HttpRequest, timeout: float) -> HttpResponse:
        """Sends the request and returns the answer, whatever its status.

        A redirect must NOT be followed: it would carry the API key to another host.

        :param timeout: Seconds the whole call may take
        :raises TransportError: When no answer was received
        """
        ...


@runtime_checkable
class AsyncTransport(Protocol):
    """Makes the HTTP calls of the async client."""

    async def send(self, request: HttpRequest, timeout: float) -> HttpResponse:
        """The async twin of :meth:`Transport.send`."""
        ...


def _host_of(url: str) -> str:
    try:
        return urlsplit(url).netloc.rpartition("@")[2] or "the API"
    except ValueError:
        return "the API"


def _decode(body: bytes, encoding: str) -> str:
    if "gzip" in encoding.lower() and body != b"":
        try:
            body = zlib.decompress(body, 16 + zlib.MAX_WBITS)
        except zlib.error as error:
            raise TransportError(
                f"The answer could not be read: bad gzip data ({error}).", code="zlib.error"
            ) from error

    return body.decode("utf-8", errors="replace")


#: Failures of a connection attempt: nothing was sent.
_NOT_CONNECTED = (socket.gaierror, ConnectionRefusedError, ssl.SSLError, OSError)


class _Kept:
    """An open connection, when it was last used, and the process that opened it."""

    __slots__ = ("connection", "pid", "used_at")

    def __init__(self, connection: http.client.HTTPConnection) -> None:
        self.connection = connection
        self.used_at = time.monotonic()
        self.pid = os.getpid()


class StdlibTransport:
    """The transport that needs nothing but Python: ``http.client`` with keep-alive.

    - A redirect is never followed.
    - The certificate of the server is always checked, against the certificate store of the
      system (and against the ``certifi`` package too, when it is installed).
    - A proxy is taken from the environment (``HTTPS_PROXY``, ``NO_PROXY``) unless one is given.
    - A connection is kept open and used again by the next call of the same thread, in the same
      process: a process made by copying this one ("fork") opens a connection of its own.

    :param ssl_context: The TLS settings, in place of Python's defaults
    :param proxy: ``"http://host:port"`` (credentials allowed), ``False`` for no proxy at all,
        ``None`` (the default) to read the environment
    :param keep_alive: Seconds an idle connection is kept for the next call; 0 opens a new
        connection for every call
    """

    def __init__(
        self,
        *,
        ssl_context: ssl.SSLContext | None = None,
        proxy: str | bool | None = None,
        keep_alive: float = 10.0,
    ) -> None:
        if proxy is True:
            proxy = None
        if isinstance(proxy, str):
            _split_proxy(proxy)
        self._ssl_context = ssl_context
        self._proxy = proxy
        self._keep_alive = max(0.0, float(keep_alive))
        self._local = threading.local()

    def send(self, request: HttpRequest, timeout: float) -> HttpResponse:
        deadline = time.monotonic() + timeout
        url = urlsplit(request.url)
        host = url.hostname or ""
        secure = url.scheme == "https"
        port = url.port or (443 if secure else 80)
        target = (url.path or "/") + (f"?{url.query}" if url.query else "")
        key = (url.scheme, host, port)
        where = _host_of(request.url)

        connection = self._reuse(key)
        if connection is None:
            connection = self._open(secure, host, port, deadline, timeout, where)

        try:
            self._arm(connection, deadline)
            headers = {"Accept-Encoding": "gzip", **request.headers}
            connection.request(request.method, target, body=request.body, headers=headers)
            self._arm(connection, deadline)
            response = connection.getresponse()
            chunks: list[bytes] = []
            while True:
                self._arm(connection, deadline)
                # One receive at a time, so that the time left is checked between two: a
                # server that sends a few bytes now and then cannot hold the call past it.
                chunk = response.read1(65536)
                if not chunk:
                    break
                chunks.append(chunk)
            # Python 3.10 does not mark the answer as read after the last read1(); without this
            # the kept connection refuses the next request. The connection itself stays open.
            response.close()
            names = {name.lower(): value for name, value in response.getheaders()}
            status = response.status
            closing = response.will_close
        except TimeoutError as error:
            self._discard(key, connection)
            raise TransportError(
                f"The request to {where} failed: no answer within {timeout:g} seconds.",
                code="TIMEOUT",
                timed_out=True,
            ) from error
        except (OSError, http.client.HTTPException) as error:
            self._discard(key, connection)
            raise TransportError(
                f"The request to {where} failed: {_reason(error)}.", code=type(error).__name__
            ) from error
        except BaseException:
            self._discard(key, connection)
            raise

        if closing or self._keep_alive == 0:
            self._discard(key, connection)
        else:
            self._keep(key, connection)

        return HttpResponse(
            status, names, _decode(b"".join(chunks), names.get("content-encoding", ""))
        )

    def close(self) -> None:
        """Closes the connections kept by the calling thread."""
        kept: dict[Any, _Kept] = getattr(self._local, "kept", {})
        for entry in kept.values():
            entry.connection.close()
        kept.clear()

    # -- connections ---------------------------------------------------------------------------

    def _reuse(self, key: tuple[str, str, int]) -> http.client.HTTPConnection | None:
        kept: dict[Any, _Kept] = getattr(self._local, "kept", {})
        entry = kept.pop(key, None)
        if entry is None:
            return None
        sock = entry.connection.sock
        idle = time.monotonic() - entry.used_at
        if sock is None or entry.pid != os.getpid() or idle > self._keep_alive or _is_dropped(sock):
            # In a copy of the process the parent still uses the connection: closing the copy
            # of its socket here sends nothing on it.
            entry.connection.close()

            return None

        return entry.connection

    def _keep(self, key: tuple[str, str, int], connection: http.client.HTTPConnection) -> None:
        kept: dict[Any, _Kept] | None = getattr(self._local, "kept", None)
        if kept is None:
            kept = {}
            self._local.kept = kept
        kept[key] = _Kept(connection)

    def _discard(self, key: tuple[str, str, int], connection: http.client.HTTPConnection) -> None:
        kept: dict[Any, _Kept] = getattr(self._local, "kept", {})
        kept.pop(key, None)
        connection.close()

    def _open(
        self, secure: bool, host: str, port: int, deadline: float, timeout: float, where: str
    ) -> http.client.HTTPConnection:
        proxy = self._proxy_for(secure, host)
        remaining = max(deadline - time.monotonic(), 0.001)
        connection: http.client.HTTPConnection
        if secure:
            context = self._ssl_context or _default_context()
            if proxy is None:
                connection = http.client.HTTPSConnection(
                    host, port, timeout=remaining, context=context
                )
            else:
                proxy_host, proxy_port, proxy_headers = proxy
                connection = http.client.HTTPSConnection(
                    proxy_host, proxy_port, timeout=remaining, context=context
                )
                connection.set_tunnel(host, port, headers=proxy_headers)
        else:
            connection = http.client.HTTPConnection(host, port, timeout=remaining)

        try:
            connection.connect()
        except TimeoutError as error:
            connection.close()
            raise TransportError(
                f"The request to {where} failed: no connection within {timeout:g} seconds.",
                code="TIMEOUT",
                connection_failed=True,
                timed_out=True,
            ) from error
        except _NOT_CONNECTED as error:
            connection.close()
            raise TransportError(
                f"The request to {where} failed: {_reason(error)}.",
                code=type(error).__name__,
                connection_failed=True,
            ) from error

        return connection

    def _proxy_for(self, secure: bool, host: str) -> tuple[str, int, dict[str, str]] | None:
        # Plain http is accepted for a loopback address only: never through a proxy.
        if not secure or self._proxy is False:
            return None
        if isinstance(self._proxy, str):
            return _split_proxy(self._proxy)
        try:
            if proxy_bypass(host):
                return None
            found = getproxies().get("https")
        except (OSError, ValueError):
            return None

        return _split_proxy(found) if found else None

    @staticmethod
    def _arm(connection: http.client.HTTPConnection, deadline: float) -> None:
        """Gives the next network step the time that is left."""
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError
        if connection.sock is not None:
            connection.sock.settimeout(remaining)


def _reason(error: BaseException) -> str:
    text = str(error).strip()
    name = type(error).__name__

    return f"{text} ({name})" if text else name


def _is_dropped(sock: socket.socket) -> bool:
    """True when an idle connection was closed by the other side (or has stray data on it)."""
    try:
        readable, _, _ = select.select([sock], [], [], 0)
    except (OSError, ValueError):
        return True

    return bool(readable)


_context_lock = threading.Lock()
_context: ssl.SSLContext | None = None


def _default_context() -> ssl.SSLContext:
    global _context
    with _context_lock:
        if _context is None:
            context = ssl.create_default_context()
            try:
                import certifi  # type: ignore[import-not-found,unused-ignore]

                context.load_verify_locations(certifi.where())
            except (ImportError, OSError, ssl.SSLError):
                pass
            _context = context

        return _context


def _split_proxy(proxy: str) -> tuple[str, int, dict[str, str]]:
    try:
        url = urlsplit(proxy if "://" in proxy else f"http://{proxy}")
        host = url.hostname or ""
        port = url.port or 8080
    except ValueError:
        raise InvalidArgumentError("The proxy must be a URL: http://host:port.") from None
    if url.scheme != "http" or host == "":
        raise InvalidArgumentError(
            "The built-in transport takes an http:// proxy only (http://host:port). For another "
            "kind of proxy use the httpx transport."
        )

    headers: dict[str, str] = {}
    if url.username is not None:
        pair = f"{unquote(url.username)}:{unquote(url.password or '')}"
        headers["Proxy-Authorization"] = "Basic " + base64.b64encode(pair.encode()).decode("ascii")

    return host, port, headers


# -- httpx ---------------------------------------------------------------------------------------


def _import_httpx(client: object = None, what: str = "The async client makes its calls") -> Any:
    """The httpx module to work with.

    ``httpx2`` is the continuation of ``httpx`` (same classes, another package name). A client
    object decides: the module it comes from. Without one: httpx2 when it is installed, else
    httpx.
    """
    if client is not None:
        module = sys.modules.get(type(client).__module__.partition(".")[0])
        if module is not None and hasattr(module, "TimeoutException"):
            return module
    for name in ("httpx2", "httpx"):
        try:
            return importlib.import_module(name)
        except ImportError:
            continue
    raise InvalidArgumentError(
        f"{what} with the httpx package (or httpx2), which is not installed. "
        'Install it with: pip install "newsman-sdk[async]"'
    )


def _from_httpx(httpx: Any, error: Exception, where: str, timeout: float) -> TransportError:
    name = type(error).__name__
    if isinstance(error, (httpx.ConnectTimeout, httpx.PoolTimeout)):
        return TransportError(
            f"The request to {where} failed: no connection within {timeout:g} seconds.",
            code="TIMEOUT",
            connection_failed=True,
            timed_out=True,
        )
    if isinstance(error, (httpx.TimeoutException, TimeoutError)):
        return TransportError(
            f"The request to {where} failed: no answer within {timeout:g} seconds.",
            code="TIMEOUT",
            timed_out=True,
        )

    return TransportError(
        f"The request to {where} failed: {_reason(error)}.",
        code=name,
        connection_failed=isinstance(error, (httpx.ConnectError, httpx.UnsupportedProtocol)),
    )


def _to_response(response: httpx.Response) -> HttpResponse:
    names = {name.lower(): value for name, value in response.headers.items()}

    return HttpResponse(response.status_code, names, response.content.decode("utf-8", "replace"))


class HttpxTransport:
    """httpx for the blocking client.

        import httpx
        from newsman import Newsman
        from newsman.transport import HttpxTransport

        newsman = Newsman(token, transport=HttpxTransport(httpx.Client(http2=True)))

    :param client: Your own ``httpx.Client``; without one the transport makes its own. A client
        you pass is not closed by the SDK.
    """

    def __init__(self, client: httpx.Client | None = None) -> None:
        self._httpx = _import_httpx(client)
        self._client: httpx.Client | None = client
        self._owned = client is None
        self._lock = threading.Lock()

    def send(self, request: HttpRequest, timeout: float) -> HttpResponse:
        httpx = self._httpx
        with self._lock:
            client = self._client
            if client is None:
                client = self._client = httpx.Client(follow_redirects=False)
        try:
            response = client.request(
                request.method,
                request.url,
                headers=dict(request.headers),
                content=request.body,
                timeout=timeout,
                follow_redirects=False,
            )
        except (httpx.HTTPError, httpx.InvalidURL) as error:
            raise _from_httpx(httpx, error, _host_of(request.url), timeout) from error

        return _to_response(response)

    def close(self) -> None:
        with self._lock:
            if self._owned and self._client is not None:
                self._client.close()
                self._client = None


class AsyncHttpxTransport:
    """The transport of the async client: httpx.

    :param client: Your own ``httpx.AsyncClient``; without one the transport makes its own. A
        client you pass is not closed by the SDK.
    """

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._httpx = _import_httpx(client)
        self._client: httpx.AsyncClient | None = client
        self._owned = client is None

    async def send(self, request: HttpRequest, timeout: float) -> HttpResponse:
        httpx = self._httpx
        import anyio  # httpx itself needs it

        client = self._client
        if client is None:
            client = self._client = httpx.AsyncClient(follow_redirects=False)
        try:
            # httpx counts its timeout per step (connect, write, read); this one is for the
            # whole call.
            with anyio.fail_after(timeout):
                response = await client.request(
                    request.method,
                    request.url,
                    headers=dict(request.headers),
                    content=request.body,
                    timeout=timeout,
                    follow_redirects=False,
                )
        except (httpx.HTTPError, httpx.InvalidURL, TimeoutError) as error:
            raise _from_httpx(httpx, error, _host_of(request.url), timeout) from error

        return _to_response(response)

    async def aclose(self) -> None:
        if self._owned and self._client is not None:
            client, self._client = self._client, None
            await client.aclose()
