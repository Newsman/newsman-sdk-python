"""The three transports, through real clients, against an HTTP server on this machine.

Nothing leaves 127.0.0.1. The server answers by the first part of the path, so the endpoint of a
client picks the behaviour: ``http://127.0.0.1:<port>/gzip`` answers every call gzip-encoded.
"""

from __future__ import annotations

import asyncio
import base64
import gzip
import http.client
import json
import re
import socket
import ssl
import sys
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from typing import Any, NamedTuple

import httpx
import pytest

from newsman import (
    AsyncNewsman,
    AuthenticationError,
    InvalidArgumentError,
    InvalidResponseError,
    Newsman,
    TransportError,
)
from newsman import transport as transport_module
from newsman.transport import (
    AsyncHttpxTransport,
    AsyncTransport,
    HttpRequest,
    HttpResponse,
    HttpxTransport,
    StdlibTransport,
    Transport,
)

TOKEN = "12345-abcdef0123456789abcdef0123456789"
KEY = TOKEN.partition("-")[2]
LISTS = [{"list_id": "1", "list_name": "Clienți „fideli” €"}]
ENVELOPE = {"err": True, "message": "Invalid API Key", "code": 403}

#: StdlibTransport, HttpxTransport and AsyncHttpxTransport.
TRANSPORTS = ("stdlib", "httpx", "async-httpx")


class Seen(NamedTuple):
    """One request the server received."""

    method: str
    path: str
    #: Header name in lower case => value.
    headers: dict[str, str]
    body: bytes


class _Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), _Handler)
        self.lock = threading.Lock()
        #: How many TCP connections were accepted.
        self.connections = 0
        self.seen: list[Seen] = []
        #: Lets the slow answers go: set when the tests are over.
        self.release = threading.Event()
        #: Set once the server has closed the connection of a "drop" answer.
        self.dropped = threading.Event()
        self.to_drop: set[Any] = set()
        #: How many "flaky" requests were hung up on.
        self.hung_up = 0

    @property
    def port(self) -> int:
        return int(self.server_address[1])

    def url(self, behaviour: str) -> str:
        return f"http://127.0.0.1:{self.port}/{behaviour}"

    def paths(self) -> list[str]:
        return [seen.path for seen in self.seen]

    def handle_error(self, request: Any, client_address: Any) -> None:
        """Says nothing about a client that went away (the tests of the timeout)."""

    def shutdown_request(self, request: Any) -> None:
        super().shutdown_request(request)
        if request in self.to_drop:
            self.to_drop.discard(request)
            self.dropped.set()


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: _Server

    def setup(self) -> None:
        super().setup()
        with self.server.lock:
            self.server.connections += 1

    def log_message(self, format: str, *args: Any) -> None:
        """Keeps the output of the tests clean."""

    def do_GET(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        headers = {name.lower(): value for name, value in self.headers.items()}
        self.server.seen.append(Seen(self.command, self.path, headers, body))
        getattr(self, "_" + self.path.split("/")[1])()

    def do_POST(self) -> None:
        self.do_GET()

    def do_CONNECT(self) -> None:
        """The server asked to be a proxy: it records the request and refuses."""
        headers = {name.lower(): value for name, value in self.headers.items()}
        self.server.seen.append(Seen(self.command, self.path, headers, b""))
        self.send_error(403)

    def _send(self, status: int, body: bytes, headers: dict[str, str] | None = None) -> None:
        self.send_response(status)
        for name, value in {"Content-Type": "application/json", **(headers or {})}.items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self) -> None:
        self._send(200, json.dumps(LISTS).encode("utf-8"))

    def _error(self) -> None:
        self._send(400, json.dumps(ENVELOPE).encode("utf-8"))

    def _redirect(self) -> None:
        self._send(302, b"", {"Location": self.server.url("target") + "/list/all"})

    def _target(self) -> None:
        self._json()

    def _gzip(self) -> None:
        self._send(200, gzip.compress(json.dumps(LISTS).encode("utf-8")), _GZIP)

    def _badgzip(self) -> None:
        self._send(200, b"this is not gzip data", _GZIP)

    def _slow(self) -> None:
        self.server.release.wait(2.0)
        self._json()

    def _close(self) -> None:
        # The server says it closes the connection.
        self._send(200, json.dumps(LISTS).encode("utf-8"), {"Connection": "close"})

    def _drop(self) -> None:
        # The server closes the connection without saying so.
        self.server.to_drop.add(self.connection)
        self._json()
        self.close_connection = True

    def _hangup(self) -> None:
        self.close_connection = True

    def _flaky(self) -> None:
        # Hangs up on every other request, the first included.
        with self.server.lock:
            self.server.hung_up += 1
            hang_up = self.server.hung_up % 2 == 1
        if hang_up:
            self.close_connection = True
        else:
            self._json()

    def _chunked(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        body = json.dumps(LISTS).encode("utf-8")
        for start in range(0, len(body), 7):
            piece = body[start : start + 7]
            self.wfile.write(f"{len(piece):x}\r\n".encode("ascii") + piece + b"\r\n")
            self.wfile.flush()
        self.wfile.write(b"0\r\n\r\n")

    def _drip(self) -> None:
        # Sends the body one byte at a time, a byte every 0.05 seconds (2.5 seconds in all).
        body = b"[" + b" " * 48 + b"]"
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.flush()
        for byte in body:
            if self.server.release.wait(0.05):
                return
            self.wfile.write(bytes([byte]))
            self.wfile.flush()

    def _large(self) -> None:
        self._send(200, json.dumps(["x" * 1000] * 300).encode("utf-8"))

    def _csv(self) -> None:
        self._send(200, "id,subject\n1,Salut „lume”\n".encode(), _CSV)


_GZIP = {"Content-Encoding": "gzip"}
_CSV = {"Content-Type": "text/csv;charset=UTF-8"}


@pytest.fixture(scope="module")
def server() -> Iterator[_Server]:
    instance = _Server()
    thread = threading.Thread(
        target=instance.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
    )
    thread.start()
    yield instance
    instance.release.set()
    instance.shutdown()
    instance.server_close()
    thread.join(1.0)


@pytest.fixture(autouse=True)
def _no_proxy_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY"):
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(name.lower(), raising=False)


@pytest.fixture(params=TRANSPORTS)
def transport(request: pytest.FixtureRequest) -> str:
    """Runs the test with each of the three transports."""
    value: str = request.param

    return value


def _closed_port() -> int:
    """A port of this machine nothing listens on."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))

        return int(probe.getsockname()[1])


def _calls(
    transport: str,
    endpoint: str,
    operations: list[tuple[str, dict[str, Any]]],
    **options: Any,
) -> list[Any]:
    """Makes the calls one after another with one client of the given transport, then closes it."""
    settings: dict[str, Any] = {"max_retries": 0, "endpoint": endpoint, **options}

    if transport == "async-httpx":

        async def run() -> list[Any]:
            async with AsyncNewsman(TOKEN, **settings) as newsman:
                assert isinstance(newsman._transport, AsyncHttpxTransport)

                return [await newsman.call(operation, params) for operation, params in operations]

        return asyncio.run(run())

    sender = HttpxTransport() if transport == "httpx" else StdlibTransport()
    try:
        newsman = Newsman(TOKEN, transport=sender, **settings)

        return [newsman.call(operation, params) for operation, params in operations]
    finally:
        sender.close()


def _call(transport: str, endpoint: str, operation: str = "list.all", **options: Any) -> Any:
    return _calls(transport, endpoint, [(operation, {})], **options)[0]


# -- every transport -----------------------------------------------------------------------------


def test_returns_a_json_answer(transport: str, server: _Server) -> None:
    assert _call(transport, server.url("json")) == LISTS
    assert (server.seen[-1].method, server.seen[-1].path) == ("GET", "/json/list/all")
    assert server.seen[-1].body == b""


def test_raises_the_error_envelope_that_comes_with_http_400(
    transport: str, server: _Server
) -> None:
    with pytest.raises(AuthenticationError) as raised:
        _call(transport, server.url("error"))

    assert (raised.value.code, raised.value.status) == (403, 400)
    assert str(raised.value) == "Invalid API Key"


def test_does_not_follow_a_redirect(transport: str, server: _Server) -> None:
    with pytest.raises(InvalidResponseError) as raised:
        _call(transport, server.url("redirect"))

    assert raised.value.status == 302
    assert "/redirect/list/all" in server.paths()
    # The API key did not travel to where the redirect points.
    assert not [path for path in server.paths() if path.startswith("/target")]


def test_the_authorization_and_user_agent_headers_arrive(transport: str, server: _Server) -> None:
    _call(transport, server.url("json"), user_agent_suffix="MyShop/2.1")

    headers = server.seen[-1].headers
    assert headers["authorization"] == f"Bearer {TOKEN}"
    assert re.fullmatch(r"newsman-sdk-python/\S+ python/3\.\d+ MyShop/2\.1", headers["user-agent"])
    assert headers["accept"] == "application/json"
    assert headers["host"] == f"127.0.0.1:{server.port}"
    assert "content-type" not in headers


def test_decodes_a_gzip_encoded_answer(transport: str, server: _Server) -> None:
    assert _call(transport, server.url("gzip")) == LISTS
    # The transport asked for it.
    assert "gzip" in server.seen[-1].headers["accept-encoding"]


def test_reads_an_answer_sent_in_pieces_and_a_large_one(transport: str, server: _Server) -> None:
    assert _call(transport, server.url("chunked")) == LISTS
    assert _call(transport, server.url("large")) == ["x" * 1000] * 300


def test_returns_csv_text(transport: str, server: _Server) -> None:
    endpoint = server.url("csv")

    if transport == "async-httpx":

        async def run() -> str:
            async with AsyncNewsman(TOKEN, endpoint=endpoint) as newsman:
                return await newsman.newsletter.all_csv(list_id=1)

        text = asyncio.run(run())
    else:
        sender = HttpxTransport() if transport == "httpx" else StdlibTransport()
        try:
            text = Newsman(TOKEN, endpoint=endpoint, transport=sender).newsletter.all_csv(list_id=1)
        finally:
            sender.close()

    assert text == "id,subject\n1,Salut „lume”\n"
    assert server.seen[-1].path == "/csv/newsletter/all.csv?list_id=1"
    assert server.seen[-1].headers["accept"] == "text/csv, application/json"


def test_send_gives_the_status_the_headers_in_lower_case_and_the_body_as_text(
    transport: str, server: _Server
) -> None:
    request = HttpRequest("GET", server.url("error") + "/list/all", {"Accept": "application/json"})

    if transport == "async-httpx":

        async def run() -> HttpResponse:
            sender = AsyncHttpxTransport()
            try:
                return await sender.send(request, 5.0)
            finally:
                await sender.aclose()

        response = asyncio.run(run())
    else:
        sender = HttpxTransport() if transport == "httpx" else StdlibTransport()
        try:
            response = sender.send(request, 5.0)
        finally:
            sender.close()

    # Whatever the status: telling an error from an answer is the work of the client.
    assert response.status == 400
    assert response.headers["content-type"] == "application/json"
    assert response.content_type == "application/json"
    assert all(name == name.lower() for name in response.headers)
    assert json.loads(response.body) == ENVELOPE


def test_a_slow_answer_raises_a_transport_error_within_about_the_timeout(
    transport: str, server: _Server
) -> None:
    started = time.monotonic()

    with pytest.raises(TransportError) as raised:
        _call(transport, server.url("slow"), timeout=0.25)

    elapsed = time.monotonic() - started
    error = raised.value
    assert error.timed_out is True
    assert error.connection_failed is False
    assert error.code == "TIMEOUT"
    assert str(error) == (
        f"The request to 127.0.0.1:{server.port} failed: no answer within 0.25 seconds."
    )
    assert 0.2 <= elapsed < 1.5


def test_a_closed_port_raises_a_transport_error_that_says_nothing_was_sent(transport: str) -> None:
    port = _closed_port()

    with pytest.raises(TransportError) as raised:
        _call(transport, f"http://127.0.0.1:{port}/v2", "subscriber.saveSubscribe")

    error = raised.value
    assert error.connection_failed is True
    assert error.timed_out is False
    assert error.code == ("ConnectionRefusedError" if transport == "stdlib" else "ConnectError")
    assert str(error).startswith(f"The request to 127.0.0.1:{port} failed: ")
    assert error.__cause__ is not None
    assert KEY not in str(error) + repr(error) + repr(error.__cause__)


def test_a_connection_the_server_hangs_up_on_is_not_a_connection_that_failed(
    transport: str, server: _Server
) -> None:
    with pytest.raises(TransportError) as raised:
        _call(transport, server.url("hangup"))

    # The request left: only a call that reads is tried again after this.
    assert raised.value.connection_failed is False
    assert raised.value.timed_out is False
    assert raised.value.code != ""


def test_a_read_is_tried_again_on_a_new_connection_after_the_server_hung_up(
    transport: str, server: _Server
) -> None:
    before = server.connections

    assert _call(transport, server.url("flaky"), max_retries=1, retry_delay=0) == LISTS
    assert server.connections - before == 2


def test_a_post_body_arrives_intact_with_text_that_is_not_ascii(
    transport: str, server: _Server
) -> None:
    params = {
        "list_id": 1234,
        "email": "ștefan@newsman.dev",
        "firstname": "Ștefan „Țăran” 🚀",
        "props": {"oraș": "Iași", "notă": "100 €"},
        "lastname": None,
        "ip": "203.0.113.10",
    }

    _calls(transport, server.url("json"), [("subscriber.saveSubscribe", params)])

    seen = server.seen[-1]
    assert (seen.method, seen.path) == ("POST", "/json/subscriber/saveSubscribe")
    assert seen.headers["content-type"] == "application/json"
    assert int(seen.headers["content-length"]) == len(seen.body)
    assert json.loads(seen.body.decode("utf-8")) == params
    # Sent as UTF-8, not as \\u escapes.
    assert "Ștefan „Țăran” 🚀".encode() in seen.body


def test_two_calls_of_one_client_use_one_connection(transport: str, server: _Server) -> None:
    before = server.connections

    answers = _calls(transport, server.url("json"), [("list.all", {}), ("list.all", {})])

    assert answers == [LISTS, LISTS]
    assert server.connections - before == 1


# -- StdlibTransport -----------------------------------------------------------------------------


@pytest.fixture
def stdlib() -> Iterator[StdlibTransport]:
    sender = StdlibTransport()
    yield sender
    sender.close()


def test_a_copy_of_the_process_opens_a_connection_of_its_own(
    server: _Server, stdlib: StdlibTransport, monkeypatch: pytest.MonkeyPatch
) -> None:
    newsman = Newsman(TOKEN, transport=stdlib, max_retries=0, endpoint=server.url("json"))
    before = server.connections
    assert newsman.list.all() == LISTS
    # What a copy made by "fork" sees: the same kept connection, another process number.
    monkeypatch.setattr("newsman.transport.os.getpid", lambda: -1)

    assert newsman.list.all() == LISTS
    assert server.connections - before == 2


def test_an_answer_that_drips_in_stops_at_the_timeout(
    stdlib: StdlibTransport, server: _Server
) -> None:
    newsman = Newsman(TOKEN, transport=stdlib, max_retries=0, endpoint=server.url("drip"))
    started = time.monotonic()

    with pytest.raises(TransportError) as raised:
        newsman.with_options(timeout=0.3).list.all()

    assert raised.value.timed_out is True
    assert time.monotonic() - started < 1.0


def test_the_blocking_client_makes_its_own_transport_and_closes_it(server: _Server) -> None:
    before = server.connections

    with Newsman(TOKEN, endpoint=server.url("json")) as newsman:
        own: Any = newsman._transport
        assert isinstance(own, StdlibTransport)
        assert newsman.list.all() == LISTS
        assert newsman.list.all() == LISTS
        kept = dict(own._local.kept)

    assert server.connections - before == 1
    # The connection it kept open is closed with the client.
    assert len(kept) == 1
    assert next(iter(kept.values())).connection.sock is None
    assert own._local.kept == {}


def test_a_closed_client_can_still_be_used_on_a_new_connection(server: _Server) -> None:
    before = server.connections
    newsman = Newsman(TOKEN, endpoint=server.url("json"))

    assert newsman.list.all() == LISTS
    newsman.close()
    assert newsman.list.all() == LISTS
    newsman.close()

    assert server.connections - before == 2


def test_does_not_use_again_a_connection_the_server_said_it_closes(
    stdlib: StdlibTransport, server: _Server
) -> None:
    before = server.connections
    newsman = Newsman(TOKEN, endpoint=server.url("close"), transport=stdlib, max_retries=0)

    assert newsman.list.all() == LISTS
    assert newsman.list.all() == LISTS
    assert server.connections - before == 2


def test_does_not_use_again_a_connection_the_server_closed_without_saying(
    stdlib: StdlibTransport, server: _Server
) -> None:
    before = server.connections
    server.dropped.clear()
    newsman = Newsman(TOKEN, endpoint=server.url("drop"), transport=stdlib, max_retries=0)

    assert newsman.list.all() == LISTS
    assert server.dropped.wait(2.0)
    # No error, though the connection it kept is gone: it notices and opens another.
    assert newsman.list.all() == LISTS
    assert server.connections - before == 2


def test_opens_a_connection_per_call_when_keep_alive_is_zero(server: _Server) -> None:
    before = server.connections
    sender = StdlibTransport(keep_alive=0)
    newsman = Newsman(TOKEN, endpoint=server.url("json"), transport=sender)

    assert newsman.list.all() == LISTS
    assert newsman.list.all() == LISTS
    assert newsman.list.all() == LISTS
    assert server.connections - before == 3
    assert getattr(sender._local, "kept", {}) == {}


def test_does_not_use_again_a_connection_idle_for_longer_than_keep_alive(
    server: _Server, monkeypatch: pytest.MonkeyPatch
) -> None:
    ahead = 0.0
    clock = SimpleNamespace(monotonic=lambda: time.monotonic() + ahead)
    monkeypatch.setattr(transport_module, "time", clock)
    before = server.connections
    sender = StdlibTransport(keep_alive=10)
    newsman = Newsman(TOKEN, endpoint=server.url("json"), transport=sender)
    try:
        newsman.list.all()
        ahead = 9.0
        newsman.list.all()
        assert server.connections - before == 1
        # The idle time counts from the last use.
        ahead = 19.5
        newsman.list.all()
        assert server.connections - before == 2
    finally:
        sender.close()


def test_keeps_a_connection_per_address(stdlib: StdlibTransport, server: _Server) -> None:
    before = server.connections
    by_ip = Newsman(TOKEN, endpoint=server.url("json"), transport=stdlib)
    by_name = Newsman(TOKEN, endpoint=f"http://localhost:{server.port}/json", transport=stdlib)

    try:
        answers = [by_ip.list.all(), by_name.list.all(), by_ip.list.all(), by_name.list.all()]
    except TransportError:
        pytest.skip("localhost does not lead to 127.0.0.1 on this machine.")

    assert answers == [LISTS] * 4
    assert server.connections - before == 2


def test_keeps_the_connections_of_each_thread_apart(
    stdlib: StdlibTransport, server: _Server
) -> None:
    before = server.connections
    newsman = Newsman(TOKEN, endpoint=server.url("json"), transport=stdlib)
    answers: list[Any] = []

    def in_a_thread() -> None:
        answers.append(newsman.list.all())
        answers.append(newsman.list.all())
        # close() is about the connections of the thread that calls it.
        stdlib.close()

    answers.append(newsman.list.all())
    thread = threading.Thread(target=in_a_thread)
    thread.start()
    thread.join(5.0)
    answers.append(newsman.list.all())

    assert answers == [LISTS] * 4
    assert server.connections - before == 2


def test_raises_a_transport_error_for_gzip_data_that_cannot_be_read(
    stdlib: StdlibTransport, server: _Server
) -> None:
    newsman = Newsman(TOKEN, endpoint=server.url("badgzip"), transport=stdlib, max_retries=0)

    with pytest.raises(
        TransportError, match="The answer could not be read: bad gzip data"
    ) as raised:
        newsman.list.all()

    assert raised.value.code == "zlib.error"


def test_talking_tls_to_a_server_that_does_not_is_a_connection_that_was_not_made(
    stdlib: StdlibTransport, server: _Server
) -> None:
    newsman = Newsman(
        TOKEN, endpoint=f"https://127.0.0.1:{server.port}/json", transport=stdlib, max_retries=0
    )
    before = len(server.seen)

    with pytest.raises(TransportError) as raised:
        newsman.call("subscriber.saveSubscribe", list_id=1)

    # No request left, so nothing can have been done: a write may be tried again.
    assert raised.value.connection_failed is True
    assert raised.value.timed_out is False
    assert len(server.seen) == before


def test_a_timeout_too_short_to_send_anything_is_a_timeout(
    stdlib: StdlibTransport, server: _Server
) -> None:
    newsman = Newsman(
        TOKEN, endpoint=server.url("json"), transport=stdlib, max_retries=0, timeout=1e-9
    )

    with pytest.raises(TransportError, match="no answer within 1e-09 seconds") as raised:
        newsman.list.all()

    assert (raised.value.timed_out, raised.value.code) == (True, "TIMEOUT")


def test_a_connection_that_is_not_made_in_time_says_nothing_was_sent(
    stdlib: StdlibTransport, server: _Server, monkeypatch: pytest.MonkeyPatch
) -> None:
    def never_connects(self: Any) -> None:
        raise TimeoutError("timed out")

    monkeypatch.setattr(http.client.HTTPConnection, "connect", never_connects)
    newsman = Newsman(
        TOKEN, endpoint=server.url("json"), transport=stdlib, max_retries=0, timeout=3
    )

    with pytest.raises(TransportError) as raised:
        newsman.call("subscriber.saveSubscribe", list_id=1)

    error = raised.value
    assert (error.connection_failed, error.timed_out, error.code) == (True, True, "TIMEOUT")
    assert str(error) == (
        f"The request to 127.0.0.1:{server.port} failed: no connection within 3 seconds."
    )


def test_the_blocking_client_works_without_httpx(
    server: _Server, monkeypatch: pytest.MonkeyPatch
) -> None:
    # None in sys.modules makes "import httpx" fail, as on a machine without it.
    monkeypatch.setitem(sys.modules, "httpx", None)
    monkeypatch.setitem(sys.modules, "httpx2", None)

    with Newsman(TOKEN, endpoint=server.url("json")) as newsman:
        assert newsman.list.all() == LISTS


def test_the_httpx_transports_say_how_to_install_httpx_when_it_is_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sys.modules, "httpx", None)
    monkeypatch.setitem(sys.modules, "httpx2", None)

    for make in (lambda: AsyncNewsman(TOKEN), AsyncHttpxTransport, HttpxTransport):
        with pytest.raises(InvalidArgumentError) as refused:
            make()

        assert 'pip install "newsman-sdk[async]"' in str(refused.value)


def test_names_the_host_in_its_errors_without_the_credentials_of_the_address() -> None:
    host_of = transport_module._host_of

    assert host_of("https://api.newsman.app/v2/list/all?x=1") == "api.newsman.app"
    assert host_of("http://user:secret@localhost:8377/v2/") == "localhost:8377"
    assert host_of("http://[::1") == "the API"
    assert host_of("") == "the API"


@pytest.mark.parametrize(
    "proxy",
    [
        "socks5://127.0.0.1:1080",
        "socks5h://user:secret@proxy.example.test:1080",
        "https://proxy.example.test:8443",
        "http://",
        "http://:3128",
    ],
)
def test_the_proxy_option_refuses_a_proxy_that_is_not_http(proxy: str) -> None:
    with pytest.raises(InvalidArgumentError, match="takes an http:// proxy only") as refused:
        StdlibTransport(proxy=proxy)

    assert "For another kind of proxy use the httpx transport." in str(refused.value)
    assert "secret" not in str(refused.value)


def test_the_proxy_option_refuses_what_is_not_an_address() -> None:
    with pytest.raises(InvalidArgumentError, match=r"The proxy must be a URL: http://host:port\."):
        StdlibTransport(proxy="http://proxy.example.test:port")
    with pytest.raises(InvalidArgumentError):
        StdlibTransport(proxy="http://[not-an-address")


def test_the_proxy_option_takes_an_http_proxy_with_or_without_credentials() -> None:
    split = transport_module._split_proxy
    credentials = "Basic " + base64.b64encode(b"user:p@ss word").decode("ascii")

    assert split("http://proxy.example.test:3128") == ("proxy.example.test", 3128, {})
    assert split("proxy.example.test:3128") == ("proxy.example.test", 3128, {})
    assert split("http://proxy.example.test") == ("proxy.example.test", 8080, {})
    assert split("http://user:p%40ss%20word@proxy.example.test:3128") == (
        "proxy.example.test",
        3128,
        {"Proxy-Authorization": credentials},
    )
    for proxy in ("http://user:secret@proxy.example.test:3128", False, True, None):
        assert isinstance(StdlibTransport(proxy=proxy), StdlibTransport)


def _refused_through_a_proxy(newsman: Newsman) -> tuple[bool, str]:
    """Whether the call failed before anything was sent, and the text of its error.

    The error itself is not handed back: it keeps the frames of the failed call alive, and with
    them, on Python 3.10 and 3.11, the socket ``http.client`` leaves open after a refused tunnel.
    """
    try:
        newsman.list.all()
    except TransportError as error:
        return error.connection_failed, str(error)

    raise AssertionError("Nothing was raised.")


def test_an_https_call_asks_the_proxy_for_a_tunnel_and_shows_it_no_api_key(
    server: _Server,
) -> None:
    sender = StdlibTransport(proxy=f"http://user:secret@127.0.0.1:{server.port}")
    newsman = Newsman(
        TOKEN, endpoint="https://api.example.test/v2", transport=sender, max_retries=0
    )

    # The server of the tests is no proxy: it refuses the tunnel.
    connection_failed, said = _refused_through_a_proxy(newsman)

    asked = server.seen[-1]
    assert connection_failed is True
    assert (asked.method, asked.path) == ("CONNECT", "api.example.test:443")
    assert asked.headers["proxy-authorization"] == "Basic " + base64.b64encode(
        b"user:secret"
    ).decode("ascii")
    assert "authorization" not in asked.headers
    assert KEY not in repr(asked)
    assert said.startswith("The request to api.example.test failed: Tunnel connection failed")
    assert "secret" not in said


def test_takes_the_proxy_from_the_environment_unless_told_not_to(
    server: _Server, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HTTPS_PROXY", f"http://127.0.0.1:{server.port}")
    monkeypatch.setenv("https_proxy", f"http://127.0.0.1:{server.port}")
    endpoint = f"https://127.0.0.1:{_closed_port()}/v2"

    def tunnels_asked(sender: StdlibTransport) -> int:
        before = len(server.seen)
        newsman = Newsman(TOKEN, endpoint=endpoint, transport=sender, max_retries=0)
        assert _refused_through_a_proxy(newsman)[0] is True

        return len([seen for seen in server.seen[before:] if seen.method == "CONNECT"])

    assert tunnels_asked(StdlibTransport()) == 1
    assert tunnels_asked(StdlibTransport(proxy=False)) == 0
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    assert tunnels_asked(StdlibTransport()) == 0


def test_a_plain_http_call_to_this_machine_never_goes_through_the_proxy(server: _Server) -> None:
    sender = StdlibTransport(proxy=f"http://127.0.0.1:{_closed_port()}")
    try:
        assert Newsman(TOKEN, endpoint=server.url("json"), transport=sender).list.all() == LISTS
    finally:
        sender.close()


# -- the httpx transports ------------------------------------------------------------------------


def test_httpx_does_not_follow_a_redirect_even_with_a_client_told_to(server: _Server) -> None:
    with httpx.Client(follow_redirects=True) as client:
        newsman = Newsman(
            TOKEN, endpoint=server.url("redirect"), transport=HttpxTransport(client), max_retries=0
        )
        before = len(server.seen)

        with pytest.raises(InvalidResponseError) as raised:
            newsman.list.all()

    assert raised.value.status == 302
    assert server.paths()[before:] == ["/redirect/list/all"]


def test_async_httpx_does_not_follow_a_redirect_even_with_a_client_told_to(
    server: _Server,
) -> None:
    before = len(server.seen)

    async def run() -> None:
        async with httpx.AsyncClient(follow_redirects=True) as client:
            newsman = AsyncNewsman(
                TOKEN,
                endpoint=server.url("redirect"),
                transport=AsyncHttpxTransport(client),
                max_retries=0,
            )
            with pytest.raises(InvalidResponseError):
                await newsman.list.all()

    asyncio.run(run())

    assert server.paths()[before:] == ["/redirect/list/all"]


def _raising(error: Any) -> Any:
    def handler(request: httpx.Request) -> httpx.Response:
        raise error("the reason", request=request)

    return httpx.MockTransport(handler)


#: What httpx raises => connection_failed, timed_out, code.
HTTPX_FAILURES = [
    (httpx.ConnectTimeout, True, True, "TIMEOUT"),
    (httpx.PoolTimeout, True, True, "TIMEOUT"),
    (httpx.ReadTimeout, False, True, "TIMEOUT"),
    (httpx.WriteTimeout, False, True, "TIMEOUT"),
    (httpx.ConnectError, True, False, "ConnectError"),
    (httpx.UnsupportedProtocol, True, False, "UnsupportedProtocol"),
    (httpx.ReadError, False, False, "ReadError"),
    (httpx.WriteError, False, False, "WriteError"),
    (httpx.RemoteProtocolError, False, False, "RemoteProtocolError"),
    (httpx.ProxyError, False, False, "ProxyError"),
]


@pytest.mark.parametrize(("raised", "connection_failed", "timed_out", "code"), HTTPX_FAILURES)
def test_turns_what_httpx_raises_into_a_transport_error(
    raised: type[Exception], connection_failed: bool, timed_out: bool, code: str
) -> None:
    async def run() -> BaseException:
        async with httpx.AsyncClient(transport=_raising(raised)) as client:
            newsman = AsyncNewsman(
                TOKEN, transport=AsyncHttpxTransport(client), max_retries=0, timeout=7
            )
            with pytest.raises(TransportError) as caught:
                await newsman.call("list.all")

            return caught.value

    with httpx.Client(transport=_raising(raised)) as client:
        newsman = Newsman(TOKEN, transport=HttpxTransport(client), max_retries=0, timeout=7)
        with pytest.raises(TransportError) as caught:
            newsman.call("list.all")

    for error in (caught.value, asyncio.run(run())):
        assert isinstance(error, TransportError)
        assert (error.connection_failed, error.timed_out, error.code) == (
            connection_failed,
            timed_out,
            code,
        )
        assert isinstance(error.__cause__, raised)
        if not timed_out:
            assert str(error) == (
                f"The request to api.newsman.app failed: the reason ({raised.__name__})."
            )
        elif connection_failed:
            assert str(error) == (
                "The request to api.newsman.app failed: no connection within 7 seconds."
            )
        else:
            assert str(error) == (
                "The request to api.newsman.app failed: no answer within 7 seconds."
            )


def test_httpx_leaves_a_client_you_gave_open_and_closes_its_own(server: _Server) -> None:
    with httpx.Client() as client:
        given = HttpxTransport(client)
        assert Newsman(TOKEN, endpoint=server.url("json"), transport=given).list.all() == LISTS
        given.close()
        assert client.is_closed is False

    own = HttpxTransport()
    assert Newsman(TOKEN, endpoint=server.url("json"), transport=own).list.all() == LISTS
    made = own._client
    assert made is not None
    own.close()
    assert made.is_closed is True
    # It makes another when it is used again.
    assert Newsman(TOKEN, endpoint=server.url("json"), transport=own).list.all() == LISTS
    own.close()


def test_async_httpx_leaves_a_client_you_gave_open_and_closes_its_own(server: _Server) -> None:
    async def run() -> None:
        async with httpx.AsyncClient() as client:
            given = AsyncHttpxTransport(client)
            newsman = AsyncNewsman(TOKEN, endpoint=server.url("json"), transport=given)
            assert await newsman.list.all() == LISTS
            await given.aclose()
            assert client.is_closed is False

        async with AsyncNewsman(TOKEN, endpoint=server.url("json")) as newsman:
            assert await newsman.list.all() == LISTS
            own: Any = newsman._transport
            made = own._client
        assert made.is_closed is True
        assert own._client is None

    asyncio.run(run())


def test_a_cancelled_task_gives_up_its_call_at_once(server: _Server) -> None:
    async def run() -> float:
        async with AsyncNewsman(TOKEN, endpoint=server.url("slow"), timeout=30) as newsman:
            task = asyncio.ensure_future(newsman.list.all())
            before = len(server.seen)
            while len(server.seen) == before:
                await asyncio.sleep(0.005)
            started = time.monotonic()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

            return time.monotonic() - started

    assert asyncio.run(run()) < 0.5


# -- the request and the answer ------------------------------------------------------------------


def test_the_blocking_transport_checks_the_certificate_with_the_context_it_is_given(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    contexts: list[Any] = []

    class Connection:
        """Keeps the context it is made with and connects to nothing."""

        def __init__(self, host: str, port: int, *, timeout: float, context: Any) -> None:
            contexts.append(context)

        def connect(self) -> None:
            pass

        def close(self) -> None:
            pass

    monkeypatch.setattr(http.client, "HTTPSConnection", Connection)
    own = ssl.create_default_context()
    deadline = time.monotonic() + 5
    for transport in (StdlibTransport(ssl_context=own, proxy=False), StdlibTransport(proxy=False)):
        transport._open(True, "api.newsman.app", 443, deadline, 5, "api.newsman.app").close()

    assert contexts[0] is own
    assert isinstance(contexts[1], ssl.SSLContext)
    assert contexts[1] is not own


def test_a_kept_connection_that_cannot_be_checked_counts_as_closed() -> None:
    class Unusable:
        """A connection whose file number the system no longer knows."""

        def fileno(self) -> int:
            return -1

    assert transport_module._is_dropped(Unusable()) is True  # type: ignore[arg-type]


def test_a_printed_request_shows_no_query_string_and_no_header() -> None:
    request = HttpRequest(
        "GET",
        "https://api.newsman.app/v2/subscriber/getByEmail?list_id=1&email=ana%40newsman.dev",
        {"Authorization": f"Bearer {TOKEN}"},
    )

    assert repr(request) == (
        "HttpRequest(method='GET', url='https://api.newsman.app/v2/subscriber/getByEmail')"
    )
    assert str(request) == repr(request)
    assert f"{request}" == repr(request)


def test_a_request_has_no_body_and_no_header_unless_given_and_cannot_be_changed() -> None:
    request: Any = HttpRequest("GET", "https://api.newsman.app/v2/list/all")

    assert (request.headers, request.body) == ({}, None)
    with pytest.raises(AttributeError):
        request.url = "https://example.test/"


def test_an_answer_gives_its_content_type() -> None:
    assert HttpResponse(200, {"content-type": "text/csv"}, "a\n").content_type == "text/csv"
    assert HttpResponse(204).content_type == ""
    assert (HttpResponse(204).headers, HttpResponse(204).body) == ({}, "")


def test_the_transports_are_what_the_clients_ask_for() -> None:
    stdlib = StdlibTransport()
    blocking = HttpxTransport()
    not_blocking = AsyncHttpxTransport()

    assert isinstance(stdlib, Transport)
    assert isinstance(blocking, Transport)
    assert isinstance(not_blocking, AsyncTransport)
    assert not isinstance(object(), Transport)
    # Nothing was opened: there is nothing to close.
    stdlib.close()
    blocking.close()
    asyncio.run(not_blocking.aclose())
