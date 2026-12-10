"""Fetches the CSV files behind the links the "download" operations return.

    from newsman import Newsman, read_csv_rows, save_csv_file

    link = newsman.download.subscribed(list_id=1000)
    for row in read_csv_rows(link):              # {"email": ..., "firstname": ...}
        ...
    size = save_csv_file(link, "/path/subscribed.csv")

For async code: :func:`async_read_csv_rows` (``async for``) and :func:`async_save_csv_file`
(``await``); they make the call with httpx.

A link works only from the IP address that asked for it (or the addresses given to
download.search), for a limited time and at most 100 times. So the file must be fetched from the
machine, and through the proxy, the API call was made from. NewsMAN builds the file when the link
is opened, so a large list takes a while. The file is read as it arrives, never held in memory.

The download is a plain GET of the link: the API token is not sent with it, and a redirect is
never followed.
"""

from __future__ import annotations

import codecs
import contextlib
import math
import os
import re
import secrets
import urllib.request
from collections.abc import AsyncGenerator, Callable, Generator
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol
from urllib.error import URLError
from urllib.parse import urlsplit

from . import _flow
from ._flow import Emit
from .errors import InvalidArgumentError, InvalidResponseError, NewsmanError, TransportError
from .transport import _default_context, _import_httpx

if TYPE_CHECKING:
    import ssl

    import httpx

    from ._flow import Flow

__all__ = [
    "AsyncDownloadStream",
    "AsyncDownloadTransport",
    "AsyncHttpxDownloadTransport",
    "DownloadStream",
    "DownloadTransport",
    "StdlibDownloadTransport",
    "async_read_csv_rows",
    "async_save_csv_file",
    "read_csv_rows",
    "save_csv_file",
]

#: Seconds of silence accepted: NewsMAN builds the file before it answers.
_DEFAULT_TIMEOUT = 600.0
_USER_AGENT = "newsman-sdk-python"
#: The most bytes asked for in one read.
_PIECE = 65536
#: Bytes of the body kept in the error for an answer that is not the file.
_EXCERPT = 2000
#: What a link never holds: a space, a line break or another control character.
_BLANK = re.compile(r"[\x00-\x20\x7f]")


# -- what makes the HTTP call --------------------------------------------------------------------


class DownloadStream(Protocol):
    """An open download: the answer to the GET of a link, read piece by piece."""

    @property
    def status(self) -> int:
        """The HTTP status of the answer."""
        ...

    def read(self) -> bytes:
        """The next piece of the body, as soon as some of it arrived; ``b""`` at the end."""
        ...

    def close(self) -> None:
        """Closes the connection, wherever the reading got to."""
        ...


class DownloadTransport(Protocol):
    """Makes the HTTP call of a blocking download. Give your own to route it your way.

        class MyTransport:
            def open(self, url, timeout):
                ...  # return an object with status, read() and close()

        read_csv_rows(link, transport=MyTransport())

    Any object with this ``open()`` method is one; nothing has to be inherited.
    """

    def open(self, url: str, timeout: float) -> DownloadStream:
        """Sends ``GET url`` and returns the answer once its headers arrived, whatever its status.

        A redirect must NOT be followed.

        :param timeout: The longest silence accepted, in seconds: until the answer starts, and
            then in every ``read()``. Raise ``TimeoutError`` when it is exceeded.
        """
        ...


class AsyncDownloadStream(Protocol):
    """The async twin of :class:`DownloadStream`."""

    @property
    def status(self) -> int:
        """The HTTP status of the answer."""
        ...

    async def read(self) -> bytes:
        """The next piece of the body; ``b""`` at the end."""
        ...

    async def aclose(self) -> None:
        """Closes the connection, wherever the reading got to."""
        ...


class AsyncDownloadTransport(Protocol):
    """The async twin of :class:`DownloadTransport`."""

    async def open(self, url: str, timeout: float) -> AsyncDownloadStream:
        """Sends ``GET url`` and returns the answer once its headers arrived. No redirects."""
        ...


class _StdlibStream:
    def __init__(self, response: Any) -> None:
        self._response = response
        self.status = int(response.status)

    def read(self) -> bytes:
        piece: bytes = self._response.read1(_PIECE)

        return piece

    def close(self) -> None:
        self._response.close()


class StdlibDownloadTransport:
    """The download with nothing but Python (``urllib``). The default of the blocking functions.

        read_csv_rows(link, transport=StdlibDownloadTransport(proxy="http://proxy.example:3128"))

    - A redirect is never followed, and nothing but the link is sent (no API token).
    - The certificate of the server is always checked, like the client does.
    - A proxy is taken from the environment (``HTTPS_PROXY``, ``NO_PROXY``) unless one is given.
      Use the proxy the API client uses: a link works only from the IP address that asked for it.

    :param ssl_context: The TLS settings, in place of Python's defaults
    :param proxy: ``"http://host:port"`` (credentials allowed), ``False`` for no proxy at all,
        ``None`` (the default) to read the environment
    """

    def __init__(
        self, *, ssl_context: ssl.SSLContext | None = None, proxy: str | bool | None = None
    ) -> None:
        if proxy is not None and not isinstance(proxy, (str, bool)):
            raise InvalidArgumentError("The proxy must be a URL: http://host:port.")
        self._ssl_context = ssl_context
        self._proxy = None if proxy is True else proxy

    def open(self, url: str, timeout: float) -> DownloadStream:
        # An opener with only what the download needs: nothing in it follows a redirect, reads a
        # file:// address or raises for a 4xx answer.
        opener = urllib.request.OpenerDirector()
        if urlsplit(url).scheme == "https":
            if self._proxy is None:
                opener.add_handler(urllib.request.ProxyHandler())
            elif isinstance(self._proxy, str):
                opener.add_handler(urllib.request.ProxyHandler({"https": self._proxy}))
            opener.add_handler(
                urllib.request.HTTPSHandler(context=self._ssl_context or _default_context())
            )
        else:
            # Plain http is accepted for this machine only: never through a proxy.
            opener.add_handler(urllib.request.HTTPHandler())

        # The address was checked by _check_url(): https, or http to this machine.
        request = urllib.request.Request(  # noqa: S310
            url, headers={"User-Agent": _USER_AGENT, "Accept": "text/csv, */*"}, method="GET"
        )
        try:
            response = opener.open(request, timeout=timeout)
        except URLError as error:
            reason = error.reason
            raise _failure(reason if isinstance(reason, Exception) else error, timeout) from error
        if response is None:  # pragma: no cover - the two handlers above answer http and https
            raise TransportError("The download failed: no response.")

        return _StdlibStream(response)


class _HttpxStream:
    def __init__(
        self,
        timeouts: type[Exception],
        response: httpx.Response,
        owned: httpx.AsyncClient | None,
        timeout: float,
    ) -> None:
        self._timeouts = timeouts
        self._response = response
        self._owned = owned
        self._timeout = timeout
        self._pieces = response.aiter_bytes()
        self.status = int(response.status_code)

    async def read(self) -> bytes:
        try:
            async for piece in self._pieces:
                if piece:
                    return piece
        except self._timeouts as error:
            raise _timed_out(self._timeout) from error

        return b""

    async def aclose(self) -> None:
        try:
            await self._response.aclose()
        finally:
            if self._owned is not None:
                await self._owned.aclose()


class AsyncHttpxDownloadTransport:
    """The download with httpx. The default of the async functions.

        async with httpx.AsyncClient(proxy="http://proxy.example:3128") as client:
            transport = AsyncHttpxDownloadTransport(client)
            async for row in async_read_csv_rows(link, transport=transport):
                ...

    A redirect is never followed. Without a client of your own nothing but the link is sent, and
    the proxy is taken from the environment, as the async API client does.

    :param client: Your own ``httpx.AsyncClient``; without one every download makes its own and
        closes it. A client you pass is not closed by the SDK; what it adds to every request
        (headers, authentication) is sent to the download host too.
    :raises InvalidArgumentError: When httpx is not installed
    """

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._httpx: Any = _import_httpx(client, "The async download is made")
        self._client = client

    async def open(self, url: str, timeout: float) -> AsyncDownloadStream:
        client = self._client
        owned: httpx.AsyncClient | None = None
        if client is None:
            # Plain http is accepted for this machine only: never through a proxy.
            owned = client = self._httpx.AsyncClient(
                follow_redirects=False, trust_env=urlsplit(url).scheme == "https"
            )
        try:
            request = client.build_request(
                "GET", url, headers={"User-Agent": _USER_AGENT}, timeout=timeout
            )
            response = await client.send(request, stream=True, follow_redirects=False)
        except BaseException as error:
            if owned is not None:
                await owned.aclose()
            if isinstance(error, self._httpx.TimeoutException):
                raise _timed_out(timeout) from error
            raise

        return _HttpxStream(self._httpx.TimeoutException, response, owned, timeout)


# -- the functions -------------------------------------------------------------------------------


def read_csv_rows(
    url: str,
    *,
    timeout: float = _DEFAULT_TIMEOUT,
    transport: DownloadTransport | None = None,
) -> Generator[dict[str, str], None, None]:
    """Reads the file behind a download link row by row.

    The first row of the file names the columns; every row comes back as column name => value.

        link = newsman.download.subscribed(list_id=1000)
        for row in read_csv_rows(link):
            print(row["email"], row["firstname"])

    The call is made when the first row is asked for. The rows arrive while the file is still
    downloading: a failure on the network shows up in the middle of the loop, after some rows
    were handed over. Leaving the loop early (``break``) stops the download.

    :param url: The link a ``newsman.download.*`` call returned
    :param timeout: The longest silence accepted, in seconds: until the answer starts, and then
        between two pieces of the file. Default 600 (ten minutes: NewsMAN builds the file
        first).
    :param transport: What makes the HTTP call. Default: :class:`StdlibDownloadTransport`.
    :raises InvalidArgumentError: When the link is not an https URL or the timeout is not above
        zero (at once, before the loop)
    :raises TransportError: When the download fails on the network, while iterating
    :raises InvalidResponseError: When the link answers anything but the file (404 once it
        expired), while iterating
    """
    _check(url, timeout, transport)

    return _iterate(_rows(url, timeout), transport or StdlibDownloadTransport())


def async_read_csv_rows(
    url: str,
    *,
    timeout: float = _DEFAULT_TIMEOUT,
    transport: AsyncDownloadTransport | None = None,
) -> AsyncGenerator[dict[str, str], None]:
    """The async twin of :func:`read_csv_rows`.

        link = await newsman.download.subscribed(list_id=1000)
        async for row in async_read_csv_rows(link):
            print(row["email"], row["firstname"])

    When the loop is left early, the download is stopped when Python clears the loop away; to
    stop it at once, keep the rows in a variable and ``await rows.aclose()``.

    :param transport: What makes the HTTP call. Default: :class:`AsyncHttpxDownloadTransport`.
    :raises InvalidArgumentError: Also when httpx is not installed and no transport is given
    """
    _check(url, timeout, transport)

    return _aiterate(_rows(url, timeout), transport or AsyncHttpxDownloadTransport())


def save_csv_file(
    url: str,
    path: str | os.PathLike[str],
    *,
    timeout: float = _DEFAULT_TIMEOUT,
    transport: DownloadTransport | None = None,
) -> int:
    """Saves the file behind a download link, streamed to disk.

    A file already at the path is replaced only when the download succeeded.

        link = newsman.download.subscribed(list_id=1000)
        size = save_csv_file(link, "/path/subscribed.csv")

    :param url: The link a ``newsman.download.*`` call returned
    :param path: Where to write the file: a text or a ``pathlib.Path``
    :param timeout: The longest silence accepted, in seconds. Default 600.
    :param transport: What makes the HTTP call. Default: :class:`StdlibDownloadTransport`.
    :returns: The size of the saved file, in bytes
    :raises InvalidArgumentError: When the link is not an https URL or the path cannot be written
    :raises TransportError: When the download fails on the network
    :raises InvalidResponseError: When the link answers anything but the file (404 once it
        expired)
    """
    _check(url, timeout, transport)
    session = _Session(transport or StdlibDownloadTransport())
    try:
        return _flow.run(_save(url, _path(path), timeout), session.handle)
    finally:
        session.close()


async def async_save_csv_file(
    url: str,
    path: str | os.PathLike[str],
    *,
    timeout: float = _DEFAULT_TIMEOUT,
    transport: AsyncDownloadTransport | None = None,
) -> int:
    """The async twin of :func:`save_csv_file`.

        link = await newsman.download.subscribed(list_id=1000)
        size = await async_save_csv_file(link, "/path/subscribed.csv")

    The download does not block; each piece is written to the disk with a plain, short write.

    :param transport: What makes the HTTP call. Default: :class:`AsyncHttpxDownloadTransport`.
    """
    _check(url, timeout, transport)
    session = _AsyncSession(transport or AsyncHttpxDownloadTransport())
    try:
        return await _flow.arun(_save(url, _path(path), timeout), session.handle)
    finally:
        await session.aclose()


# -- the two thin shells ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Open:
    """Step: make the call. The answer is the HTTP status."""

    url: str
    timeout: float


@dataclass(frozen=True)
class _Read:
    """Step: read the next piece of the body. The answer is its bytes, empty at the end."""


class _Session:
    """Does the steps of a download flow with a blocking transport."""

    def __init__(self, transport: DownloadTransport) -> None:
        self._transport = transport
        self._stream: DownloadStream | None = None

    def handle(self, step: object) -> Any:
        if isinstance(step, _Open):
            self._stream = self._transport.open(step.url, step.timeout)

            return self._stream.status
        if isinstance(step, _Read) and self._stream is not None:
            return self._stream.read()

        raise TypeError(f"Unknown step: {step!r}")  # pragma: no cover

    def close(self) -> None:
        stream, self._stream = self._stream, None
        if stream is not None:
            stream.close()


class _AsyncSession:
    """Does the steps of a download flow with an async transport."""

    def __init__(self, transport: AsyncDownloadTransport) -> None:
        self._transport = transport
        self._stream: AsyncDownloadStream | None = None

    async def handle(self, step: object) -> Any:
        if isinstance(step, _Open):
            self._stream = await self._transport.open(step.url, step.timeout)

            return self._stream.status
        if isinstance(step, _Read) and self._stream is not None:
            return await self._stream.read()

        raise TypeError(f"Unknown step: {step!r}")  # pragma: no cover

    async def aclose(self) -> None:
        stream, self._stream = self._stream, None
        if stream is not None:
            await stream.aclose()


def _iterate(flow: Flow[None], transport: DownloadTransport) -> Generator[Any, None, None]:
    session = _Session(transport)
    try:
        yield from _flow.iterate(flow, session.handle)
    finally:
        # Also when the loop was left early (a break, an error): the rest is not wanted.
        session.close()


async def _aiterate(
    flow: Flow[None], transport: AsyncDownloadTransport
) -> AsyncGenerator[Any, None]:
    session = _AsyncSession(transport)
    try:
        async for item in _flow.aiterate(flow, session.handle):
            yield item
    finally:
        # Also when the loop was left early: the flow ends here, not when Python clears it away.
        flow.close()
        await session.aclose()


# -- the flows: what both sides do -----------------------------------------------------------------


def _step(step: object, timeout: float) -> Flow[Any]:
    """One step on the network; whatever fails there is reported as a TransportError."""
    try:
        return (yield step)
    except NewsmanError:
        raise
    except Exception as error:
        raise _failure(error, timeout) from error


def _open(url: str, timeout: float) -> Flow[None]:
    status = yield from _step(_Open(url, timeout), timeout)
    if status == 200:
        return

    pieces: list[bytes] = []
    with contextlib.suppress(Exception):  # The status is the news; the body only illustrates it.
        while sum(map(len, pieces)) < _EXCERPT:
            piece = yield _Read()
            if not piece:
                break
            pieces.append(piece)

    raise InvalidResponseError(
        f"The download link answered HTTP {status}"
        f"{' (it expired, or is used from another IP address)' if status == 404 else ''}.",
        "download",
        status,
        b"".join(pieces).decode("utf-8", "replace"),
    )


def _rows(url: str, timeout: float) -> Flow[None]:
    yield from _open(url, timeout)
    # "utf-8-sig" steps over the UTF-8 byte order mark, when the file starts with one.
    decoder = codecs.getincrementaldecoder("utf-8-sig")("replace")
    parser = _CsvParser()
    header: list[str] | None = None

    while True:
        piece = yield from _step(_Read(), timeout)
        rows = parser.push(decoder.decode(piece, final=not piece))
        if not piece:
            rows += parser.end()
        for fields in rows:
            if header is None:
                header = fields
                continue
            count = len(fields)
            yield Emit(
                {name: fields[index] if index < count else "" for index, name in enumerate(header)}
            )
        if not piece:
            return


def _save(url: str, path: str, timeout: float) -> Flow[int]:
    # Downloaded next to the target and moved over it only when complete: a link that expired
    # or a network failure must not cost the file that was already there.
    partial = f"{path}.{secrets.token_hex(4)}.part"
    try:
        file = open(partial, "xb")  # noqa: SIM115 - closed below, around the steps of the flow
    except OSError as error:
        raise InvalidArgumentError(f"The file {path} cannot be written.") from error

    size = 0
    try:
        with file:
            yield from _open(url, timeout)
            while True:
                piece = yield from _step(_Read(), timeout)
                if not piece:
                    break
                file.write(piece)
                size += len(piece)
    except BaseException:
        _remove(partial)
        raise

    try:
        os.replace(partial, path)
    except OSError as error:
        _remove(partial)
        raise InvalidArgumentError(f"The file {path} cannot be written.") from error

    return size


def _remove(path: str) -> None:
    with contextlib.suppress(OSError):
        os.unlink(path)


# -- checks and failures ---------------------------------------------------------------------------


def _check(url: object, timeout: object, transport: object) -> None:
    _check_url(url)
    if (
        not isinstance(timeout, (int, float))
        or isinstance(timeout, bool)
        or not math.isfinite(timeout)
        or timeout <= 0
    ):
        raise InvalidArgumentError("The timeout must be greater than zero (in seconds).")
    if transport is not None and not callable(getattr(transport, "open", None)):
        raise InvalidArgumentError("The transport must have an open(url, timeout) method.")


def _check_url(url: object) -> None:
    """Refuses what is not a download link: anything but https, or http to this machine."""
    scheme = hostname = ""
    if isinstance(url, str) and _BLANK.search(url) is None:
        try:
            parsed = urlsplit(url)
            scheme, hostname = parsed.scheme, parsed.hostname or ""
            _ = parsed.port
        except ValueError:
            scheme = ""
    loopback = hostname in ("localhost", "127.0.0.1", "::1")
    if hostname == "" or not (scheme == "https" or (scheme == "http" and loopback)):
        raise InvalidArgumentError("The download link must be an https URL.")


def _path(path: object) -> str:
    if not isinstance(path, (str, os.PathLike)):
        raise InvalidArgumentError("The path of the file must be a text or a pathlib.Path.")
    target = os.fspath(path)
    if not isinstance(target, str) or target == "":
        raise InvalidArgumentError("The path of the file must be a text or a pathlib.Path.")

    return target


def _timed_out(timeout: float) -> TransportError:
    return TransportError(
        f"The download failed: nothing received for {timeout:g} seconds.",
        code="TIMEOUT",
        timed_out=True,
    )


def _failure(error: Exception, timeout: float) -> NewsmanError:
    if isinstance(error, NewsmanError):
        return error
    if isinstance(error, TimeoutError):
        return _timed_out(timeout)
    text = str(error).strip()
    name = type(error).__name__

    return TransportError(f"The download failed: {text or 'no response'} ({name}).", code=name)


# -- the CSV reader --------------------------------------------------------------------------------


class _CsvParser:
    """Reads CSV text given in pieces.

    Fields in double quotes may hold separators, line breaks and doubled quotes; empty lines are
    skipped. ``push()`` gives the rows a piece of text completed, ``end()`` the last row when the
    text does not end with a line break.

    :param separator: The character between two fields
    """

    def __init__(self, separator: str = ",") -> None:
        self._separator = separator
        #: The next character that means something outside quotes.
        self._special: Callable[[str, int], re.Match[str] | None] = re.compile(
            f'["\r\n{re.escape(separator)}]'
        ).search
        self._row: list[str] = []
        self._field = ""
        #: Inside a quoted field.
        self._quoted = False
        #: A quote was seen inside a quoted field: the next character says whether it closes
        #: the field.
        self._quote_pending = False
        #: The field under way was opened with a quote (so an empty one still counts).
        self._was_quoted = False
        self._after_carriage_return = False
        #: A separator was seen in the row (so a row that ends on one has its last, empty field).
        self._row_open = False

    def push(self, text: str) -> list[list[str]]:
        rows: list[list[str]] = []
        position = 0
        length = len(text)
        separator = self._separator

        while position < length:
            if self._quoted:
                if not self._quote_pending:
                    # Everything up to the next quote belongs to the field.
                    quote = text.find('"', position)
                    if quote == -1:
                        self._field += text[position:]
                        break
                    self._field += text[position:quote]
                    self._quote_pending = True
                    position = quote + 1
                    continue
                self._quote_pending = False
                if text[position] == '"':
                    self._field += '"'
                    position += 1
                    continue
                self._quoted = False
                # The quote closed the field: the character is read as any other, below.

            found = self._special(text, position)
            end = length if found is None else found.start()
            if end > position:
                # Plain characters, up to the next one that means something.
                self._field += text[position:end]
                self._after_carriage_return = False
                position = end
                if found is None:
                    break

            char = text[position]
            position += 1
            after_carriage_return = self._after_carriage_return
            self._after_carriage_return = False
            if char == '"':
                if self._field == "" and not self._was_quoted:
                    self._quoted = True
                    self._was_quoted = True
                else:
                    self._field += char
            elif char == separator:
                self._row.append(self._field)
                self._field = ""
                self._was_quoted = False
                self._row_open = True
            elif char == "\n":
                if not after_carriage_return:
                    self._end_row(rows)
            elif char == "\r":
                self._end_row(rows)
                self._after_carriage_return = True
            else:
                self._field += char

        return rows

    def end(self) -> list[list[str]]:
        """The last row, when the text does not end with a line break."""
        rows: list[list[str]] = []
        self._quoted = False
        self._quote_pending = False
        self._end_row(rows)

        return rows

    def _end_row(self, rows: list[list[str]]) -> None:
        if self._row_open or self._field != "" or self._was_quoted:
            self._row.append(self._field)
            rows.append(self._row)
        self._row = []
        self._field = ""
        self._was_quoted = False
        self._row_open = False
