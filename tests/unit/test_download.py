"""Reading and saving the CSV file behind a download link."""

from __future__ import annotations

import asyncio
import email.message
import http.server
import io
import os
import socket
import ssl
import sys
import threading
import urllib.request
import urllib.response
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest

from newsman import InvalidArgumentError, InvalidResponseError, NewsmanError, TransportError
from newsman.download import (
    AsyncHttpxDownloadTransport,
    StdlibDownloadTransport,
    _CsvParser,
    async_read_csv_rows,
    async_save_csv_file,
    read_csv_rows,
    save_csv_file,
)

LINK = "https://newsman.app/download/abc.csv"

CSV = (
    '﻿"email","firstname","note"\r\n'
    '"ana@newsman.dev","Ana","says ""hi"", twice"\r\n'
    "\r\n"
    'ion@newsman.dev,Ion,"two\nlines"\r\n'
    '"șt@newsman.dev","Ștefan"\r\n'
    "last@newsman.dev,,"
)

RECORDS = [
    {"email": "ana@newsman.dev", "firstname": "Ana", "note": 'says "hi", twice'},
    {"email": "ion@newsman.dev", "firstname": "Ion", "note": "two\nlines"},
    {"email": "șt@newsman.dev", "firstname": "Ștefan", "note": ""},
    {"email": "last@newsman.dev", "firstname": "", "note": ""},
]


# -- a transport that answers from memory ----------------------------------------------------------


class Stream:
    """One answer of :class:`Serving`."""

    def __init__(self, serving: Serving) -> None:
        self._serving = serving
        self._offset = 0
        self.status = serving.status
        self.reads = 0
        self.closed = False

    def read(self) -> bytes:
        self.reads += 1
        serving = self._serving
        if serving.fail_at_read is not None and self.reads >= serving.fail_at_read:
            assert serving.error is not None
            raise serving.error
        size = serving.piece_size or len(serving.body)
        piece = serving.body[self._offset : self._offset + size]
        self._offset += size

        return piece

    def close(self) -> None:
        self.closed = True


class AsyncStream:
    def __init__(self, stream: Stream) -> None:
        self._stream = stream
        self.status = stream.status

    async def read(self) -> bytes:
        return self._stream.read()

    async def aclose(self) -> None:
        self._stream.close()


class AsyncSide:
    def __init__(self, serving: Serving) -> None:
        self._serving = serving

    async def open(self, url: str, timeout: float) -> AsyncStream:
        return AsyncStream(self._serving.open(url, timeout))


class Serving:
    """A transport that answers with the bytes in pieces of the given size.

    :param error: What the call raises, or the read number ``fail_at_read`` when that is given
    """

    def __init__(
        self,
        body: str | bytes = "",
        status: int = 200,
        piece_size: int = 0,
        *,
        error: Exception | None = None,
        fail_at_read: int | None = None,
    ) -> None:
        self.body = body.encode("utf-8") if isinstance(body, str) else body
        self.status = status
        self.piece_size = piece_size
        self.error = error
        self.fail_at_read = fail_at_read
        self.calls: list[tuple[str, float]] = []
        self.streams: list[Stream] = []

    def open(self, url: str, timeout: float) -> Stream:
        self.calls.append((url, timeout))
        if self.error is not None and self.fail_at_read is None:
            raise self.error
        stream = Stream(self)
        self.streams.append(stream)

        return stream

    def transport(self, kind: str) -> Any:
        return AsyncSide(self) if kind == "async" else self


class Download:
    """Runs a test body with the blocking functions or with their async twins."""

    def __init__(self, kind: str) -> None:
        self.kind = kind

    def _options(self, served: Serving | None, options: dict[str, Any]) -> dict[str, Any]:
        return options if served is None else {"transport": served.transport(self.kind), **options}

    def start(self, url: Any, served: Serving | None = None, **options: Any) -> Any:
        """Asks for the rows without reading any."""
        options = self._options(served, options)

        return (
            async_read_csv_rows(url, **options)
            if self.kind == "async"
            else read_csv_rows(url, **options)
        )

    def rows(
        self, url: str, served: Serving | None = None, limit: int | None = None, **options: Any
    ) -> list[dict[str, str]]:
        """The rows of the file; with a limit, the first ones, then the loop is left."""
        if self.kind == "async":
            return asyncio.run(self._rows_async(url, limit, self._options(served, options)))

        rows = self.start(url, served, **options)
        found: list[dict[str, str]] = []
        try:
            for row in rows:
                found.append(row)
                if limit is not None and len(found) >= limit:
                    break
        finally:
            rows.close()

        return found

    async def _rows_async(
        self, url: str, limit: int | None, options: dict[str, Any]
    ) -> list[dict[str, str]]:
        rows = async_read_csv_rows(url, **options)
        found: list[dict[str, str]] = []
        try:
            async for row in rows:
                found.append(row)
                if limit is not None and len(found) >= limit:
                    break
        finally:
            await rows.aclose()

        return found

    def save(self, url: Any, path: Any, served: Serving | None = None, **options: Any) -> int:
        options = self._options(served, options)
        if self.kind == "async":
            return asyncio.run(async_save_csv_file(url, path, **options))

        return save_csv_file(url, path, **options)

    def raises(self, body: Any) -> Any:
        """The error the body raises; fails when it raises none."""
        try:
            body()
        except Exception as error:
            return error

        raise AssertionError("Nothing was raised.")


@pytest.fixture
def download(kind: str) -> Download:
    return Download(kind)


# -- reading the rows of a download ----------------------------------------------------------------


def test_reads_the_rows_as_records_keyed_by_the_header(download: Download) -> None:
    served = Serving(CSV)

    assert download.rows(LINK, served) == RECORDS
    assert served.calls == [(LINK, 600.0)]
    assert [stream.closed for stream in served.streams] == [True]


@pytest.mark.parametrize("piece_size", [1, 2, 3, 7])
def test_reads_the_same_when_the_file_arrives_a_few_bytes_at_a_time(
    download: Download, piece_size: int
) -> None:
    assert download.rows(LINK, Serving(CSV, 200, piece_size)) == RECORDS


def test_makes_the_call_only_when_the_first_row_is_asked_for(download: Download) -> None:
    served = Serving(CSV)

    rows = download.start(LINK, served)

    assert served.calls == []
    assert hasattr(rows, "__aiter__" if download.kind == "async" else "__iter__")


def test_gives_nothing_for_an_empty_file_or_a_file_with_only_a_header(download: Download) -> None:
    assert download.rows(LINK, Serving("")) == []
    assert download.rows(LINK, Serving("email,firstname\n")) == []


def test_gives_a_row_shorter_than_the_header_empty_values_and_drops_what_is_beyond_it(
    download: Download,
) -> None:
    assert download.rows(LINK, Serving("a,b\n1\n1,2,3\n")) == [
        {"a": "1", "b": ""},
        {"a": "1", "b": "2"},
    ]


def test_reads_bytes_that_are_not_utf8_without_failing(download: Download) -> None:
    assert download.rows(LINK, Serving(b"name\nJos\xe9\n")) == [{"name": "Jos�"}]


@pytest.mark.parametrize(
    "url",
    [
        "http://newsman.app/x.csv",
        "file:///etc/passwd",
        "ftp://newsman.app/x",
        "not a url",
        "",
        "https://",
        "https://newsman.app/a b.csv",
        " https://newsman.app/x.csv",
        "https://newsman.app:port/x.csv",
        None,
        b"https://newsman.app/x.csv",
    ],
)
def test_refuses_an_address_that_is_not_a_download_link_at_once(
    download: Download, url: Any
) -> None:
    served = Serving(CSV)

    with pytest.raises(InvalidArgumentError) as raised:
        download.start(url, served)

    assert raised.value.message == "The download link must be an https URL."
    assert served.calls == []


@pytest.mark.parametrize(
    "url", ["http://127.0.0.1:8080/x.csv", "http://localhost/x.csv", "http://[::1]:8080/x.csv"]
)
def test_accepts_plain_http_for_this_machine_only(download: Download, url: str) -> None:
    assert download.rows(url, Serving("a\n1\n")) == [{"a": "1"}]


def test_reports_a_link_that_expired(download: Download) -> None:
    served = Serving("Not found", 404)

    error = download.raises(lambda: download.rows(LINK, served))

    assert isinstance(error, InvalidResponseError)
    assert error.status == 404
    assert error.operation == "download"
    assert error.message == (
        "The download link answered HTTP 404 (it expired, or is used from another IP address)."
    )
    assert error.body_excerpt == "Not found"
    assert [stream.closed for stream in served.streams] == [True]


def test_reports_another_answer_with_its_status_even_when_its_body_cannot_be_read(
    download: Download,
) -> None:
    served = Serving("", 500, error=ConnectionResetError("gone"), fail_at_read=1)

    error = download.raises(lambda: download.rows(LINK, served))

    assert isinstance(error, InvalidResponseError)
    assert error.message == "The download link answered HTTP 500."
    assert error.body_excerpt == ""


def test_keeps_only_the_start_of_a_long_answer_that_is_not_the_file(download: Download) -> None:
    served = Serving("x" * 100_000, 503, 1000)

    error = download.raises(lambda: download.rows(LINK, served))

    assert isinstance(error, InvalidResponseError)
    assert error.body_excerpt == "x" * 500
    assert served.streams[0].reads == 2


def test_does_not_take_a_redirect_for_the_file(download: Download) -> None:
    error = download.raises(lambda: download.rows(LINK, Serving("", 302)))

    assert isinstance(error, InvalidResponseError)
    assert error.status == 302


def test_reports_a_network_failure_as_a_transport_error(download: Download) -> None:
    served = Serving(error=ConnectionResetError("socket hang up"))

    error = download.raises(lambda: download.rows(LINK, served))

    assert isinstance(error, TransportError)
    assert error.code == "ConnectionResetError"
    assert error.message == "The download failed: socket hang up (ConnectionResetError)."
    assert isinstance(error.__cause__, ConnectionResetError)
    assert error.timed_out is False


def test_reports_a_failure_that_says_nothing_about_itself(download: Download) -> None:
    error = download.raises(lambda: download.rows(LINK, Serving(error=OSError())))

    assert isinstance(error, TransportError)
    assert error.message == "The download failed: no response (OSError)."


def test_reports_a_failure_in_the_middle_of_the_file_after_the_rows_before_it(
    download: Download,
) -> None:
    served = Serving("a\n1\n2\n3\n", 200, 4, error=ConnectionResetError("cut"), fail_at_read=2)
    seen: list[dict[str, str]] = []
    keep = seen.append  # Row by row: the rows before the failure must have been handed over.

    def read() -> None:
        if download.kind == "async":

            async def loop() -> None:
                async for row in download.start(LINK, served):
                    keep(row)

            asyncio.run(loop())
        else:
            for row in download.start(LINK, served):
                keep(row)

    error = download.raises(read)

    assert isinstance(error, TransportError)
    assert error.message == "The download failed: cut (ConnectionResetError)."
    assert seen == [{"a": "1"}]
    assert [stream.closed for stream in served.streams] == [True]


def test_passes_on_an_error_of_the_sdk_a_transport_raises(download: Download) -> None:
    given = TransportError("The proxy refused the call.", code="PROXY")

    error = download.raises(lambda: download.rows(LINK, Serving(error=given)))

    assert error is given


def test_gives_up_when_nothing_arrives_for_longer_than_the_timeout(download: Download) -> None:
    served = Serving(error=TimeoutError("timed out"))

    error = download.raises(lambda: download.rows(LINK, served, timeout=0.02))

    assert isinstance(error, TransportError)
    assert error.timed_out is True
    assert error.code == "TIMEOUT"
    assert error.message == "The download failed: nothing received for 0.02 seconds."
    assert served.calls == [(LINK, 0.02)]


def test_gives_up_when_the_file_stops_arriving_for_longer_than_the_timeout(
    download: Download,
) -> None:
    served = Serving("a\n1\n2\n", 200, 4, error=TimeoutError(), fail_at_read=2)

    error = download.raises(lambda: download.rows(LINK, served, timeout=90))

    assert isinstance(error, TransportError)
    assert error.timed_out is True
    assert error.message == "The download failed: nothing received for 90 seconds."


def test_stops_the_download_when_the_caller_leaves_the_loop(download: Download) -> None:
    served = Serving(CSV, 200, 1)

    rows = download.rows(LINK, served, limit=1)

    assert rows == RECORDS[:1]
    assert [stream.closed for stream in served.streams] == [True]
    assert served.streams[0].reads < len(served.body)


@pytest.mark.parametrize("timeout", [0, -5, float("inf"), float("nan"), "30", None, True])
def test_refuses_a_timeout_that_is_not_a_positive_number(download: Download, timeout: Any) -> None:
    served = Serving(CSV)

    with pytest.raises(InvalidArgumentError) as raised:
        download.start(LINK, served, timeout=timeout)

    assert isinstance(raised.value, NewsmanError)
    assert raised.value.message == "The timeout must be greater than zero (in seconds)."
    assert served.calls == []


def test_refuses_a_transport_that_cannot_open_a_link(download: Download) -> None:
    with pytest.raises(InvalidArgumentError) as raised:
        download.start(LINK, transport=object())

    assert raised.value.message == "The transport must have an open(url, timeout) method."


def test_says_so_when_httpx_is_not_installed_and_no_transport_is_given(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sys.modules, "httpx", None)
    monkeypatch.setitem(sys.modules, "httpx2", None)

    with pytest.raises(InvalidArgumentError) as raised:
        async_read_csv_rows(LINK)

    assert raised.value.message == (
        "The async download is made with the httpx package (or httpx2), which is not installed. "
        'Install it with: pip install "newsman-sdk[async]"'
    )


# -- the CSV reader --------------------------------------------------------------------------------


def parse(text: str, piece_size: int = 0) -> list[list[str]]:
    parser = _CsvParser()
    size = piece_size or len(text) or 1
    rows: list[list[str]] = []
    for offset in range(0, len(text), size):
        rows += parser.push(text[offset : offset + size])

    return [*rows, *parser.end()]


@pytest.mark.parametrize(
    ("text", "rows"),
    [
        ("a,b\n1,2\n", [["a", "b"], ["1", "2"]]),
        ("a,b\r\n1,2", [["a", "b"], ["1", "2"]]),
        ("a,b\r1,2\r", [["a", "b"], ["1", "2"]]),
        ('"a,1","b""c"\n', [["a,1", 'b"c']]),
        ('"",x\n', [["", "x"]]),
        ('""\n', [[""]]),
        ("a,\n", [["a", ""]]),
        (",\n", [["", ""]]),
        ("\n\n a \n\n", [[" a "]]),
        ('"multi\r\nline",z', [["multi\r\nline", "z"]]),
        ('a"b,c\n', [['a"b', "c"]]),
        ('"a"b"c",d\n', [['ab"c"', "d"]]),
        ('"never closed, 1\n2', [["never closed, 1\n2"]]),
        ("", []),
    ],
)
def test_the_csv_reader_reads(text: str, rows: list[list[str]]) -> None:
    assert parse(text) == rows
    for piece_size in (1, 2, 3):
        assert parse(text, piece_size) == rows


def test_the_csv_reader_takes_another_separator() -> None:
    parser = _CsvParser(";")

    assert [*parser.push('a;"b;1";c,d\n1;2;3'), *parser.end()] == [
        ["a", "b;1", "c,d"],
        ["1", "2", "3"],
    ]


# -- saving a download to a file -------------------------------------------------------------------


def test_writes_the_file_and_gives_back_its_size(download: Download, tmp_path: Path) -> None:
    path = tmp_path / "subscribed.csv"
    served = Serving(CSV, 200, 5)

    size = download.save(LINK, path, served)

    assert path.read_bytes() == CSV.encode("utf-8")
    assert size == len(CSV.encode("utf-8"))
    assert os.listdir(tmp_path) == ["subscribed.csv"]
    assert served.calls == [(LINK, 600.0)]
    assert [stream.closed for stream in served.streams] == [True]


def test_takes_the_path_as_a_text_too(download: Download, tmp_path: Path) -> None:
    path = str(tmp_path / "subscribed.csv")

    assert download.save(LINK, path, Serving("a\n1\n"), timeout=5) == 4
    assert Path(path).read_bytes() == b"a\n1\n"


def test_replaces_the_file_that_was_already_there(download: Download, tmp_path: Path) -> None:
    path = tmp_path / "subscribed.csv"
    path.write_text("old")

    download.save(LINK, path, Serving("new\n"))

    assert path.read_text("utf-8") == "new\n"


def test_leaves_no_file_after_a_404_and_keeps_the_file_that_was_already_there(
    download: Download, tmp_path: Path
) -> None:
    fresh = tmp_path / "fresh.csv"
    kept = tmp_path / "kept.csv"
    kept.write_text("old")

    for path in (fresh, kept):
        error = download.raises(lambda path=path: download.save(LINK, path, Serving("gone", 404)))
        assert isinstance(error, InvalidResponseError)

    assert os.listdir(tmp_path) == ["kept.csv"]
    assert kept.read_text("utf-8") == "old"


def test_leaves_no_file_after_a_download_that_broke_half_way(
    download: Download, tmp_path: Path
) -> None:
    kept = tmp_path / "kept.csv"
    kept.write_text("old")
    served = Serving("a\n1\n2\n", 200, 2, error=ConnectionResetError("cut"), fail_at_read=3)

    error = download.raises(lambda: download.save(LINK, kept, served))

    assert isinstance(error, TransportError)
    assert os.listdir(tmp_path) == ["kept.csv"]
    assert kept.read_text("utf-8") == "old"
    assert [stream.closed for stream in served.streams] == [True]


def test_refuses_a_file_address_and_a_path_that_cannot_be_written_without_using_the_link(
    download: Download, tmp_path: Path
) -> None:
    served = Serving(CSV)

    first = download.raises(lambda: download.save("file:///etc/passwd", tmp_path / "x.csv", served))
    second = download.raises(lambda: download.save(LINK, tmp_path / "missing" / "x.csv", served))
    third = download.raises(lambda: download.save(LINK, 12, served))

    assert isinstance(first, InvalidArgumentError)
    assert isinstance(second, InvalidArgumentError)
    assert "cannot be written" in second.message
    assert isinstance(second.__cause__, OSError)
    assert isinstance(third, InvalidArgumentError)
    assert third.message == "The path of the file must be a text or a pathlib.Path."
    assert served.calls == []
    assert os.listdir(tmp_path) == []


def test_leaves_no_partial_file_behind_when_the_finished_download_cannot_be_moved_in_place(
    download: Download, tmp_path: Path
) -> None:
    # The target is a folder that is not empty: the download works, the move cannot.
    target = tmp_path / "export.csv"
    (target / "inside").mkdir(parents=True)

    error = download.raises(lambda: download.save(LINK, target, Serving("a,b\n1,2\n")))

    assert isinstance(error, InvalidArgumentError)
    assert error.message == f"The file {target} cannot be written."
    assert isinstance(error.__cause__, OSError)
    assert os.listdir(tmp_path) == ["export.csv"]
    assert (target / "inside").exists()


# -- the transports of the SDK, against a server on this machine ----------------------------------


class Site(http.server.ThreadingHTTPServer):
    """A web server on 127.0.0.1 that plays the download host."""

    daemon_threads = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), Page)
        #: The headers of every request, by path.
        self.seen: dict[str, dict[str, str]] = {}
        #: Lets go of the requests that are kept waiting.
        self.release = threading.Event()

    @property
    def base(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}"

    def handle_error(self, request: Any, client_address: Any) -> None:
        # A client that gave up closes the connection under the page: that is the test.
        return


class Page(http.server.BaseHTTPRequestHandler):
    server: Site

    def log_message(self, format: str, *args: Any) -> None:
        return

    def do_GET(self) -> None:
        self.server.seen[self.path] = {name.lower(): value for name, value in self.headers.items()}
        body = CSV.encode("utf-8")
        if self.path == "/subscribed.csv":
            self._answer(200, body)
        elif self.path == "/gone.csv":
            self._answer(404, b"Not found")
        elif self.path == "/moved.csv":
            self._answer(302, b"", {"Location": "/subscribed.csv"})
        elif self.path == "/stalls.csv":
            # The start of the file, then silence.
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body[:40])
            self.wfile.flush()
            self.server.release.wait(10)
        else:
            # Silence from the start.
            self.server.release.wait(10)

    def _answer(self, status: int, body: bytes, headers: dict[str, str] | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "text/csv")
        self.send_header("Content-Length", str(len(body)))
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture
def site(monkeypatch: pytest.MonkeyPatch) -> Iterator[Site]:
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY"):
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(name.lower(), raising=False)
    server = Site()
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
    thread.start()
    try:
        yield server
    finally:
        server.release.set()
        server.shutdown()
        server.server_close()
        thread.join()


def test_the_transport_of_the_sdk_downloads_a_file(
    download: Download, site: Site, tmp_path: Path
) -> None:
    link = f"{site.base}/subscribed.csv"

    assert download.rows(link) == RECORDS
    assert download.save(link, tmp_path / "subscribed.csv") == len(CSV.encode("utf-8"))
    assert (tmp_path / "subscribed.csv").read_bytes() == CSV.encode("utf-8")


def test_the_transport_of_the_sdk_sends_the_link_and_nothing_of_the_account(
    download: Download, site: Site
) -> None:
    download.rows(f"{site.base}/subscribed.csv")

    sent = site.seen["/subscribed.csv"]
    assert sent["user-agent"] == "newsman-sdk-python"
    assert "authorization" not in sent
    assert "cookie" not in sent


def test_the_transport_of_the_sdk_reports_a_link_that_expired(
    download: Download, site: Site
) -> None:
    error = download.raises(lambda: download.rows(f"{site.base}/gone.csv"))

    assert isinstance(error, InvalidResponseError)
    assert error.status == 404
    assert error.body_excerpt == "Not found"


def test_the_transport_of_the_sdk_does_not_follow_a_redirect(
    download: Download, site: Site
) -> None:
    error = download.raises(lambda: download.rows(f"{site.base}/moved.csv"))

    assert isinstance(error, InvalidResponseError)
    assert error.status == 302
    assert "/subscribed.csv" not in site.seen


@pytest.mark.parametrize("path", ["/silent.csv", "/stalls.csv"])
def test_the_transport_of_the_sdk_gives_up_on_silence(
    download: Download, site: Site, path: str
) -> None:
    error = download.raises(lambda: download.rows(f"{site.base}{path}", timeout=0.05))

    assert isinstance(error, TransportError)
    assert error.timed_out is True
    assert error.message == "The download failed: nothing received for 0.05 seconds."


def test_the_transport_of_the_sdk_reports_a_host_that_does_not_answer(download: Download) -> None:
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        port = taken.getsockname()[1]
    # Nothing listens on the port any more.

    error = download.raises(lambda: download.rows(f"http://127.0.0.1:{port}/x.csv", timeout=5))

    assert isinstance(error, TransportError)
    assert error.timed_out is False
    assert error.message.startswith("The download failed: ")


def test_the_async_transport_uses_a_client_of_your_own_and_leaves_it_open(site: Site) -> None:
    import httpx

    async def body() -> tuple[list[dict[str, str]], bool]:
        async with httpx.AsyncClient(headers={"X-Shop": "mine"}, trust_env=False) as client:
            transport = AsyncHttpxDownloadTransport(client)
            rows = [
                row
                async for row in async_read_csv_rows(
                    f"{site.base}/subscribed.csv", transport=transport
                )
            ]

            return rows, client.is_closed

    rows, closed = asyncio.run(body())

    assert rows == RECORDS
    assert closed is False
    assert site.seen["/subscribed.csv"]["x-shop"] == "mine"


def test_the_blocking_transport_goes_through_the_proxy_it_is_given(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A link works only from the address that asked for it: the proxy must not be skipped."""
    for name in ("NO_PROXY", "no_proxy"):
        monkeypatch.delenv(name, raising=False)
    asked: list[bytes] = []

    def refuse(listener: socket.socket) -> None:
        connection, _ = listener.accept()
        with connection:
            asked.append(connection.recv(4096))
            # The tunnel is "made" and then cut: no host is called, the download fails.
            connection.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        proxy = threading.Thread(target=refuse, args=(listener,))
        proxy.start()
        transport = StdlibDownloadTransport(proxy=f"http://127.0.0.1:{listener.getsockname()[1]}")
        try:
            with pytest.raises(TransportError) as raised:
                list(read_csv_rows(LINK, timeout=5, transport=transport))
        finally:
            proxy.join()

    assert asked[0].startswith(b"CONNECT newsman.app:443 ")
    assert raised.value.message.startswith("The download failed: ")
    assert raised.value.timed_out is False


def test_the_blocking_transport_refuses_a_proxy_that_is_not_an_address() -> None:
    with pytest.raises(InvalidArgumentError):
        StdlibDownloadTransport(proxy=3128)  # type: ignore[arg-type]


def test_the_blocking_transport_checks_the_certificate_with_the_context_it_is_given(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in ("HTTPS_PROXY", "ALL_PROXY"):
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(name.lower(), raising=False)
    contexts: list[Any] = []

    class Answers(urllib.request.HTTPSHandler):
        """Keeps the context it is made with and answers from memory, with no connection."""

        def __init__(self, context: Any = None) -> None:
            super().__init__(context=context)
            contexts.append(context)

        def https_open(self, req: Any) -> Any:
            return urllib.response.addinfourl(
                io.BytesIO(b"email\na@newsman.dev\n"), email.message.Message(), req.full_url, 200
            )

    monkeypatch.setattr(urllib.request, "HTTPSHandler", Answers)
    own = ssl.create_default_context()

    assert list(read_csv_rows(LINK, transport=StdlibDownloadTransport(ssl_context=own))) == [
        {"email": "a@newsman.dev"}
    ]
    list(read_csv_rows(LINK, transport=StdlibDownloadTransport()))

    assert contexts[0] is own
    assert isinstance(contexts[1], ssl.SSLContext)
    assert contexts[1] is not own


class _Pieces(httpx.AsyncByteStream):
    """A file that arrives in pieces, counting the pieces taken."""

    def __init__(self, pieces: list[bytes]) -> None:
        self.pieces = pieces
        self.taken = 0

    async def __aiter__(self) -> AsyncIterator[bytes]:
        for piece in self.pieces:
            self.taken += 1
            yield piece


def test_the_async_transport_gives_the_first_row_before_the_whole_file_has_arrived() -> None:
    pieces = _Pieces([b"email\na@newsman.dev\n", b"b@newsman.dev\n", b"c@newsman.dev\n"])

    async def body() -> tuple[dict[str, str], int]:
        mock = httpx.MockTransport(lambda request: httpx.Response(200, stream=pieces))
        async with httpx.AsyncClient(transport=mock) as client:
            rows = async_read_csv_rows(LINK, transport=AsyncHttpxDownloadTransport(client))
            first = await rows.__anext__()
            taken = pieces.taken
            await rows.aclose()

            return first, taken

    first, taken = asyncio.run(body())

    assert first == {"email": "a@newsman.dev"}
    assert taken == 1


def test_the_async_transport_passes_on_a_failure_to_connect_and_leaves_your_client_open() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    async def body() -> tuple[TransportError, bool]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(refuse)) as client:
            transport = AsyncHttpxDownloadTransport(client)
            with pytest.raises(TransportError) as raised:
                [row async for row in async_read_csv_rows(LINK, transport=transport)]

            return raised.value, client.is_closed

    error, closed = asyncio.run(body())

    assert isinstance(error, TransportError)
    assert error.message == "The download failed: refused (ConnectError)."
    assert closed is False
