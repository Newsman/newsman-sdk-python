"""Keeps the documentation honest: README.md, AGENTS.md, llms.txt and the pages under docs/.

What is checked, and on which pages:

- Every ``python`` code block of README.md, AGENTS.md and docs/guide is type-checked with mypy
  against the source of the SDK. An example that calls a method that is not there, passes a wrong
  parameter, uses a wrong key in an email dict or imports a name that is not exported fails here.
- Every such block is also RUN, against a stand-in for the network: a client the block makes
  itself, a download and an OAuth exchange are all answered here, and a real connection is
  refused. A block runs on its own, in an empty folder that holds a few sample files. It may use
  ``newsman`` (a client), ``list_id``, ``segment_id`` and ``token`` without defining them.
  What it keeps under ``if __name__ == "__main__":`` is not run, and one that ends with
  ``sys.exit()`` must end with 0.
- Every ``newsman.<name>``, every operation id, every method and every class the text mentions
  must exist.
- Every ``newsman ...`` command line of a ``sh`` block is run by the command line tool on the
  same stand-in, and must end with exit code 0. A block marked ``output`` is what the command of
  the ``sh`` block before it prints, to the letter.
- Every ``json`` block is valid JSON, and every link to a file of the repository leads somewhere.
- The calls of the generated reference (docs/reference) are type-checked too.

How a block says that it must not be run or checked (the words go after the language, where a
reader of the rendered page does not see them):

- "```python no-run": type-checked, but not run. For an example that needs what the tests do not
  have: a web framework, pandas, a real file path, a server that never ends.
- "```python no-check", "```sh no-check", "```json no-check": left alone. For a fragment that is
  not a whole piece of code, or a command line that is meant to fail.
"""

from __future__ import annotations

import ast
import builtins
import contextlib
import importlib
import inspect
import io
import json
import pkgutil
import re
import shlex
import socket
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from mypy import api as mypy_api

import newsman
from newsman import AsyncNewsman, Newsman, operations
from newsman.cli import Application, text_source
from newsman.download import AsyncHttpxDownloadTransport, StdlibDownloadTransport
from newsman.testing import MockApi, RecordedRequest
from newsman.transport import (
    AsyncHttpxTransport,
    HttpRequest,
    HttpResponse,
    HttpxTransport,
    StdlibTransport,
)

from .helpers import ROOT

TOKEN = "1-testkey"

#: The pages whose examples are checked and run.
GUIDE = sorted(path.relative_to(ROOT).as_posix() for path in (ROOT / "docs/guide").glob("*.md"))
PAGES = ["README.md", "AGENTS.md", *GUIDE]
#: The pages whose words and links are checked.
TEXTS = [*PAGES, "docs/README.md", "llms.txt", "CHANGELOG.md"]
REFERENCE = sorted(
    path.relative_to(ROOT).as_posix() for path in (ROOT / "docs/reference").glob("*.md")
)

#: Names a Python example may use without defining them, and what they are for the type checker.
GIVEN = {
    "newsman": "from newsman import Newsman as _Newsman\nnewsman: _Newsman",
    "list_id": "list_id: int",
    "segment_id": "segment_id: int",
    "token": "token: str",
}

#: The files an example or a command line may read, in the folder it runs in.
FILES = {
    "subscribers.csv": (
        "email,firstname,city\njohn@example.org,John,Cluj\nana@example.org,Ana,Iasi\n"
    ),
    "export.csv": "email\njohn@example.org\n",
    "newsletter.json": (
        '{"list_id": 1000, "html": "<p>Hello</p>", "text": "Hello", '
        '"newsletter_props": {"subject": "Hello"}}'
    ),
    "newsletter.html": "<p>Hello</p>",
    "invoice-1042.pdf": "%PDF-1.4 not a real invoice",
    "logo.png": "not a real image",
    "message.eml": "From: shop@example.org\r\nSubject: Hello\r\n\r\nThank you",
}

SEND_ID = "d28a6e4a-f0e7-11f1-b74a-f779be742060"
SUBSCRIBER = {
    "subscriber_id": "98765",
    "list_id": "1000",
    "email": "john@example.org",
    "status": "subscribed",
    "subscribe_date": "2026-12-01 10:00:00",
    "firstname": "John",
    "lastname": "Doe",
    "ip": "203.0.113.7",
    "tags": [],
    "props": {"city": "Cluj"},
}
HISTORY = [
    {
        "action": "view",
        "timestamp": 1796501400,
        "data": {"email": "john@example.org", "send_id": SEND_ID, "meta": {"subject": "Hi"}},
    },
    {
        "action": "send",
        "timestamp": 1796501389,
        "data": {"email": "john@example.org", "send_id": SEND_ID, "meta": {"subject": "Hi"}},
    },
]
CSV = "email,firstname\njohn@example.org,John\nana@example.org,Ana\n"
LINK = "https://ssl.newsman.app/download/0123456789abcdef"


def _sends(request: RecordedRequest) -> list[dict[str, str]]:
    recipients = request.params.get("recipients") or []

    return [
        {
            "email": entry["email"] if isinstance(entry, dict) else entry,
            "send_id": SEND_ID,
            "status": "queued",
        }
        for entry in recipients
    ]


def _orders(request: RecordedRequest) -> dict[str, dict[str, Any]]:
    return {
        str(order["order_no"]): {"saved": True, "errors": []} for order in request.params["orders"]
    }


#: What the stand-in answers, by operation: a value, or a function of the request. An operation
#: that is not here fails the example that calls it, so every documented call has an answer whose
#: shape was looked up.
ANSWERS: dict[str, Any] = {
    "list.all": [
        {"list_id": "1000", "list_name": "Main", "list_type": "newsletter"},
        {"list_id": "1001", "list_name": "Phones", "list_type": "sms"},
    ],
    "list.count": 2,
    "list.subscribersHistory": [
        {
            "subscriber_id": "98765",
            "email": "john@example.org",
            "date": "2026-12-01 10:00:00",
            "action": "subscribe",
            "timestamp": 1796119200.1234,
        }
    ],
    "subscriber.saveSubscribe": 98765,
    "subscriber.initSubscribe": True,
    "subscriber.saveUnsubscribe": True,
    "subscriber.getByEmail": SUBSCRIBER,
    "subscriber.get": SUBSCRIBER,
    "subscriber.updateProp": True,
    "subscriber.addTag": True,
    "subscriber.addToSegment": True,
    "subscriber.search": [
        {
            "abonat_id": "98765",
            "email": "john@example.org",
            "firstname": "John",
            "lastname": "Doe",
            "subscription_status": "subscribed",
            "subscription_date": "2026-12-01",
        }
    ],
    "segment.all": [{"segment_id": "7", "segment_name": "Customers"}],
    "newsletter.all": [
        {
            "newsletter_id": "512345",
            "subject": "Winter sale",
            "status": "5",
            "stats": {"total_sent": "1200", "unique_views": "480"},
        }
    ],
    "newsletter.create": 512346,
    "import.jsonl": ["6915c3a2e4b0d1a2b3c4d5e6"],
    "import.schedulejsonl": ["6915c3a2e4b0d1a2b3c4d5e7"],
    "import.status": {"status": "finished", "total_rows": 2, "data": {"new": 2, "updated": 0}},
    "download.subscribed": LINK,
    "download.unsubscribed": LINK,
    "download.unsubscribed_all": LINK,
    "transactional.messageSend": _sends,
    "transactional.messageSendTemplate": _sends,
    "transactional.messageSendRaw": _sends,
    "transactional.emailHistory": HISTORY,
    "transactional.accountHistory": HISTORY,
    "transactional.templateSave": True,
    "transactional.templateRender": {
        "content": "<p>Hello Ana, order 1042</p>",
        "engine": "handlebars",
        "type": "html",
        "props": [],
    },
    "transactional.templateAll": {"order_html": {"content": "", "type": "html", "props": []}},
    "transactional.templateDelete": True,
    "sms.sendone": {"send_id": SEND_ID, "status": "queued"},
    "sms.getCurrentCreditsNumber": 120,
    "sms.saveSubscribe": 98766,
    "sms.saveUnsubscribe": True,
    "whatsapp.sendTemplate": {"message_id": "wamid.1"},
    "whatsapp.sendMessage": {"message_id": "wamid.2"},
    "remarketing.saveOrder": "5f1e0c3a",
    "remarketing.saveOrders": _orders,
    "remarketing.setPurchaseStatus": True,
    "remarketing.getSettings": {
        "site_id": "12345",
        "list_id": "1000",
        "form_id": "000000000000000000000000",
        "control_list_hash": "abcdef",
    },
    "webhook.setListWebhook": True,
}


class World:
    """Stands in for everything an example could reach over the network."""

    def __init__(self) -> None:
        self.api = MockApi().always(self._answer)

    @staticmethod
    def _answer(request: RecordedRequest) -> Any:
        if request.operation not in ANSWERS:
            raise AssertionError(
                f"The documentation calls {request.operation}: give it an answer in ANSWERS of "
                "tests/unit/test_docs.py."
            )
        answer = ANSWERS[request.operation]

        return answer(request) if callable(answer) else answer

    def send(self, request: HttpRequest, timeout: float) -> HttpResponse:
        if "/oauth/" in request.url:
            body = (
                {
                    "access_token": "0123456789abcdef",
                    "user_id": "4711",
                    "api_endpoint": "https://api.newsman.app/v2/",
                    "lists": ["1000"],
                }
                if request.url.endswith("token")
                else {}
            )

            return HttpResponse(200, {"content-type": "application/json"}, json.dumps(body))
        if request.url.split("?")[0].endswith(".csv"):
            return HttpResponse(200, {"content-type": "text/csv;charset=UTF-8"}, CSV)

        return self.api.send(request, timeout)

    def client(self, **settings: Any) -> Newsman:
        return Newsman(**{"token": TOKEN, **settings}, transport=self)


class _Download:
    """The answer to the GET of a download link."""

    status = 200

    def __init__(self) -> None:
        self._pieces = [CSV.encode()]

    def read(self) -> bytes:
        return self._pieces.pop() if self._pieces else b""

    def close(self) -> None:
        return None


class _AsyncDownload:
    status = 200

    def __init__(self) -> None:
        self._pieces = [CSV.encode()]

    async def read(self) -> bytes:
        return self._pieces.pop() if self._pieces else b""

    async def aclose(self) -> None:
        return None


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> World:
    """The stand-in, put where the SDK would use the network; the folder the examples run in."""
    world = World()

    def refuse(*args: object, **more: object) -> None:
        raise AssertionError("An example of the documentation tried to use the network.")

    async def send_async(self: object, request: HttpRequest, timeout: float) -> HttpResponse:
        return world.send(request, timeout)

    async def open_async(self: object, url: str, timeout: float) -> _AsyncDownload:
        return _AsyncDownload()

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(time, "sleep", lambda seconds: None)
    monkeypatch.setattr(
        StdlibTransport, "send", lambda self, request, timeout: world.send(request, timeout)
    )
    monkeypatch.setattr(
        HttpxTransport, "send", lambda self, request, timeout: world.send(request, timeout)
    )
    monkeypatch.setattr(AsyncHttpxTransport, "send", send_async)
    monkeypatch.setattr(StdlibDownloadTransport, "open", lambda self, url, timeout: _Download())
    monkeypatch.setattr(AsyncHttpxDownloadTransport, "open", open_async)

    # Nothing of the person who runs the tests: not their profile file, not their settings.
    monkeypatch.setenv("HOME", str(tmp_path))
    for name in ("XDG_CONFIG_HOME", "APPDATA", "NEWSMAN_CONFIG", "NEWSMAN_PROFILE"):
        monkeypatch.delenv(name, raising=False)
    for name in ("NEWSMAN_READ_ONLY", "NEWSMAN_API_ENDPOINT", "HTTPS_PROXY", "https_proxy"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("NEWSMAN_API_TOKEN", TOKEN)
    monkeypatch.setenv("NEWSMAN_USER_ID", "1")
    monkeypatch.setenv("NEWSMAN_API_KEY", "testkey")
    monkeypatch.setenv("NEWSMAN_WEBHOOK_SECRET", "0123456789abcdef0123456789abcdef")
    monkeypatch.setenv("NEWSMAN_OAUTH_SECRET", "oauth-secret")
    for name, content in FILES.items():
        (tmp_path / name).write_text(content, "utf-8", newline="")
    monkeypatch.chdir(tmp_path)

    return world


# -- reading the pages -----------------------------------------------------------------------------


@dataclass(frozen=True)
class Block:
    page: str
    #: The line of the page the code starts on.
    line: int
    language: str
    #: The words after the language: "no-run", "no-check", "output".
    flags: frozenset[str]
    code: str


_FENCE = re.compile(r"^\s*```\s*(\S*)\s*(.*)$")


def text_of(page: str) -> str:
    return (ROOT / page).read_text("utf-8")


def blocks_of(page: str) -> list[Block]:
    """The fenced code blocks of a page, in order."""
    blocks: list[Block] = []
    start = 0
    language = ""
    flags: frozenset[str] = frozenset()
    code: list[str] | None = None
    for number, text in enumerate(text_of(page).split("\n"), 1):
        fence = _FENCE.match(text)
        if fence is None:
            if code is not None:
                code.append(text)
        elif code is None:
            start, language = number + 1, fence.group(1).lower()
            flags = frozenset(fence.group(2).split())
            code = []
        else:
            indent = min((len(row) - len(row.lstrip()) for row in code if row.strip()), default=0)
            blocks.append(
                Block(page, start, language, flags, "\n".join(row[indent:] for row in code))
            )
            code = None

    return blocks


def python_blocks(page: str) -> list[Block]:
    return [
        block
        for block in blocks_of(page)
        if block.language in ("python", "py") and "no-check" not in block.flags
    ]


def prose_of(page: str) -> str:
    """The page without its code blocks."""
    kept: list[str] = []
    inside = False
    for text in text_of(page).split("\n"):
        if _FENCE.match(text):
            inside = not inside
        elif not inside:
            kept.append(text)

    return "\n".join(kept)


def inline_code(page: str) -> list[str]:
    """What the prose of a page writes between backticks."""
    return re.findall(r"`([^`\n]+)`", prose_of(page))


# -- the examples are type-checked -----------------------------------------------------------------


def _defined(tree: ast.AST) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            names.add(node.id)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
            if not isinstance(node, ast.ClassDef):
                names.update(arg.arg for arg in ast.walk(node.args) if isinstance(arg, ast.arg))
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names.update((alias.asname or alias.name).partition(".")[0] for alias in node.names)

    return names


def _used(tree: ast.AST) -> set[str]:
    return {
        node.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)
    }


def given_lines(code: str, *, any_name: bool = False) -> list[str]:
    """Declarations of the names a block uses without defining them: those of GIVEN, and for a
    call of the reference (any_name) every one of them, with no type."""
    tree = ast.parse(code)
    missing = _used(tree) - _defined(tree)
    lines = [line for name in GIVEN if name in missing for line in GIVEN[name].split("\n")]
    if any_name:
        lines += ["from typing import Any as _Any"]
        lines += [f"{name}: _Any" for name in sorted(missing - set(GIVEN))]

    return lines


@pytest.fixture(scope="session")
def type_problems(tmp_path_factory: pytest.TempPathFactory) -> dict[str, list[str]]:
    """Page => what mypy says about its examples, as "page:line message". One mypy run for all."""
    folder = tmp_path_factory.mktemp("doc_examples")
    problems: dict[str, list[str]] = {page: [] for page in [*PAGES, *REFERENCE]}
    sources: dict[str, tuple[Block, int]] = {}
    for page in problems:
        for index, block in enumerate(python_blocks(page)):
            try:
                prelude = given_lines(block.code, any_name=page in REFERENCE)
            except SyntaxError as error:
                problems[page].append(f"{page}:{block.line + (error.lineno or 1) - 1} {error.msg}")
                continue
            name = f"example_{len(sources)}_{index}.py"
            (folder / name).write_text("\n".join([*prelude, block.code, ""]), "utf-8")
            sources[name] = (block, len(prelude))

    config = folder / "mypy.ini"
    config.write_text("[mypy]\n", "utf-8")
    output, errors, _ = mypy_api.run(
        [
            f"--config-file={config}",
            "--cache-dir=/dev/null",
            # The lowest Python the SDK runs on: an example must not need a newer one.
            "--python-version=3.10",
            "--ignore-missing-imports",
            "--check-untyped-defs",
            # Examples are written without type hints: a value that may be None (an environment
            # variable, the last request of a mock) is used as it is.
            "--no-strict-optional",
            "--allow-redefinition",
            "--disable-error-code=var-annotated",
            "--no-error-summary",
            "--hide-error-context",
            "--no-color-output",
            *(str(folder / name) for name in sources),
        ]
    )
    assert errors == "", errors
    for line in output.splitlines():
        found = re.match(r"(.*?)(example_\d+_\d+\.py):(\d+): (error|note): (.*)$", line)
        if found is None or found.group(4) == "note":
            continue
        block, added = sources[found.group(2)]
        problems[block.page].append(
            f"{block.page}:{block.line + int(found.group(3)) - added - 1} {found.group(5)}"
        )

    return problems


@pytest.mark.parametrize("page", [*PAGES, *REFERENCE])
def test_the_examples_of_a_page_pass_the_type_checker(
    page: str, type_problems: dict[str, list[str]]
) -> None:
    assert type_problems[page] == [], "\n".join(type_problems[page])


# -- the examples are run --------------------------------------------------------------------------


@pytest.mark.parametrize("page", PAGES)
def test_the_examples_of_a_page_run(page: str, world: World) -> None:
    for block in python_blocks(page):
        if "no-run" in block.flags:
            continue
        # The lines before the code are left empty, so an error names the line of the page.
        code = compile("\n" * (block.line - 1) + block.code, str(ROOT / page), "exec")
        names: dict[str, Any] = {
            # Not "__main__": what an example keeps under that test (a server that never ends)
            # is not run.
            "__name__": "docs_example",
            "newsman": world.client(),
            "list_id": 1000,
            "segment_id": 7,
            "token": TOKEN,
        }
        exit_code: object = 0
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                exec(code, names)
        except SystemExit as stop:
            # A script that ends with sys.exit(main()).
            exit_code = stop.code
        except BaseException as error:
            raise AssertionError(
                f"{page}:{block.line} the example fails: {type(error).__name__}: {error}"
            ) from error
        assert exit_code in (0, None), f"{page}:{block.line} the example ends with {exit_code}"
        leftover = [task for task in names.values() if inspect.iscoroutine(task)]
        assert leftover == [], f"{page}:{block.line} a coroutine was never awaited"


def test_finds_the_examples_it_is_meant_to_check() -> None:
    assert len(python_blocks("README.md")) > 5
    assert len(python_blocks("AGENTS.md")) > 2
    assert len(GUIDE) >= 13
    assert sum(len(python_blocks(page)) for page in GUIDE) > 100
    assert len(REFERENCE) == len(operations.namespaces()) + 1


# -- the names the text mentions exist -------------------------------------------------------------


#: The modules of the SDK that are not internal.
_MODULES = [
    newsman,
    *(
        importlib.import_module(found.name)
        for found in pkgutil.walk_packages(newsman.__path__, "newsman.")
        if "._" not in found.name
    ),
]


def _sdk_names() -> set[str]:
    """Every public name of the SDK: of its modules, and of the classes they define."""
    names: set[str] = set()
    for module in _MODULES:
        names.add(module.__name__.rpartition(".")[2])
        for name, value in vars(module).items():
            if name.startswith("_"):
                continue
            names.add(name)
            if not inspect.isclass(value) or not value.__module__.startswith("newsman"):
                continue
            for kind in value.__mro__:
                names.update(vars(kind))
                names.update(getattr(kind, "__annotations__", {}))
                slots = vars(kind).get("__slots__", ())
                names.update([slots] if isinstance(slots, str) else slots)
                with contextlib.suppress(OSError, TypeError):
                    # What a class sets on itself when it is made.
                    names.update(re.findall(r"\bself\.([a-z_]+)\b", inspect.getsource(kind)))

    # The methods of the API: newsman.subscriber.save_subscribe().
    client = Newsman(TOKEN)
    for attribute in dir(client):
        if not attribute.startswith("_"):
            names.update(dir(getattr(client, attribute)))

    return {name for name in names if not name.startswith("_")}


SDK_NAMES = _sdk_names()

#: Names the text mentions that are not the SDK's: Python's own, and those of other packages.
NOT_OURS = frozenset(
    {
        "DataFrame",  # pandas
        "EmailMessage",  # email.message
        "dumps",  # json
        "fillna",  # pandas
        "form",  # request.form() of Starlette
        "gather",  # asyncio
        "getLogger",  # logging
        "islice",  # itertools
        "iterator",  # a Django query set
        "raises",  # pytest
    }
)

_CLIENTS = (Newsman(TOKEN), AsyncNewsman(TOKEN))
_NAMESPACES = frozenset(operations.namespaces())
_PYTHON_METHODS = frozenset(
    name for name in map(operations.python_name, operations.ids()) if name is not None
)


def _resolves(path: list[str]) -> bool:
    """Whether newsman.<path> is something: of a client first, of the package after."""
    for root in (*_CLIENTS, newsman):
        value: Any = root
        try:
            for position, name in enumerate(path):
                if inspect.ismodule(value) and not hasattr(value, name):
                    importlib.import_module(f"newsman.{'.'.join(path[: position + 1])}")
                value = getattr(value, name)
        except (AttributeError, ImportError):
            continue

        return True

    return False


def name_problems(page: str) -> list[str]:
    problems: list[str] = []
    spans = inline_code(page)
    blocks = [block.code for block in blocks_of(page) if "no-check" not in block.flags]

    # newsman.<name>, in the text and in the code; not a host name (api.newsman.app).
    for text in [*spans, *blocks]:
        for found in re.finditer(r"(?<![\w./@-])newsman((?:\.[A-Za-z_][A-Za-z0-9_]*)+)", text):
            path = found.group(1)[1:].split(".")
            if path[0] in ("app", "dev", "com", "ro") or _resolves(path):
                continue
            problems.append(f"newsman.{'.'.join(path)} does not exist")

    # Operation ids: between backticks in the text, between quotes in the code.
    candidates = list(spans)
    for code in blocks:
        candidates += re.findall(r"""["']([a-z]+\.[A-Za-z_]+)["']""", code)
    for text in candidates:
        named = re.fullmatch(r"([a-z]+)\.([A-Za-z][A-Za-z0-9_]*)(\(.*\))?", text.strip())
        if named is None or named.group(1).rstrip("_") not in _NAMESPACES:
            continue
        id = f"{named.group(1)}.{named.group(2)}"
        if not operations.has(id) and id not in _PYTHON_METHODS:
            problems.append(f"{id} is not an operation")

    # Methods ("wait_until_done()") and classes ("SubscriberImporter") named in the text.
    for text in spans:
        mentioned = re.findall(r"\b([A-Za-z][A-Za-z0-9_]*)\(", text)
        if re.fullmatch(r"[A-Z][a-z0-9]+(?:[A-Z][a-z0-9]*)+", text):
            mentioned.append(text)
        dotted = re.fullmatch(r"([A-Z][A-Za-z]+)\.([A-Za-z_]+)(\(.*\))?", text)
        if dotted is not None:
            owners = [
                vars(module)[dotted.group(1)]
                for module in _MODULES
                if dotted.group(1) in vars(module)
            ]
            if owners and not hasattr(owners[0], dotted.group(2)):
                problems.append(f"{text} does not exist")
        problems += [
            f"{name}() or {name} is named, and the SDK has no such thing"
            for name in mentioned
            if name not in SDK_NAMES and name not in NOT_OURS and not hasattr(builtins, name)
        ]

    return sorted(set(problems))


@pytest.mark.parametrize("page", TEXTS)
def test_what_a_page_names_exists(page: str) -> None:
    problems = name_problems(page)

    assert problems == [], "\n".join(problems)


# -- the command lines are run ---------------------------------------------------------------------


class _Collected:
    def __init__(self) -> None:
        self.text = ""

    def write(self, text: str) -> None:
        self.text += text


def command_lines(block: Block) -> Iterator[tuple[int, list[str]]]:
    """The "newsman ..." commands of a shell block: the line each starts on, and its arguments."""
    rows = block.code.split("\n")
    position = 0
    while position < len(rows):
        start = position
        text = rows[position]
        while text.endswith("\\") and position + 1 < len(rows):
            position += 1
            text = text[:-1] + " " + rows[position]
        position += 1
        lexer = shlex.shlex(text, posix=True, punctuation_chars="|;&")
        lexer.whitespace_split = True
        lexer.commenters = "#"
        command: list[str] = []
        commands = [command]
        for word in lexer:
            if word in ("|", "||", "&&", ";"):
                command = []
                commands.append(command)
            else:
                command.append(word)
        for words in commands:
            # "python -m newsman", "uvx --from newsman-sdk newsman": the tool by another way in.
            if words[:3] == ["python", "-m", "newsman"]:
                words = words[2:]
            elif words[:3] == ["uvx", "--from", "newsman-sdk"]:
                words = words[3:]
            if words[:1] == ["newsman"]:
                yield block.line + start, words[1:]


def run_tool(arguments: list[str], world: World, home: Path) -> tuple[int, str, str]:
    """Runs one command of the tool on the stand-in: its exit code and what it printed."""
    out, err = _Collected(), _Collected()
    command = next((word for word in arguments if not word.startswith("-")), "")
    if command == "login":
        stdin = text_source(f"{TOKEN}\n")  # the token, piped
    elif command == "mcp":
        stdin = text_source("")  # no message: the server ends at once
    else:
        stdin = text_source("yes\n" * 3, True)  # a person who confirms
    code = Application(
        env={"NEWSMAN_API_TOKEN": TOKEN},
        stdout=out,
        stderr=err,
        stdin=stdin,
        create_client=lambda **settings: world.client(**settings, _sleep=lambda seconds: None),
        home=home,
    ).run(arguments)

    return code, out.text, err.text


@pytest.mark.parametrize("page", PAGES)
def test_the_command_lines_of_a_page_are_accepted_by_the_tool(
    page: str, world: World, tmp_path: Path
) -> None:
    last_output: str | None = None
    for block in blocks_of(page):
        if "output" in block.flags:
            assert last_output is not None, f"{page}:{block.line} no command before this output"
            assert last_output.strip() == block.code.strip(), f"{page}:{block.line}"
            continue
        last_output = None
        if block.language not in ("sh", "bash", "shell") or "no-check" in block.flags:
            continue
        for line, arguments in command_lines(block):
            code, out, err = run_tool(arguments, world, tmp_path)
            assert code == 0, f"{page}:{line} newsman {' '.join(arguments)}: exit {code}: {err}"
            last_output = out


def test_finds_the_command_lines_it_is_meant_to_run() -> None:
    found = [
        arguments
        for block in blocks_of("docs/guide/cli.md")
        if block.language == "sh"
        for _, arguments in command_lines(block)
    ]

    assert len(found) > 25
    assert ["api", "list.all"] in found


# -- the rest --------------------------------------------------------------------------------------


@pytest.mark.parametrize("page", PAGES)
def test_the_json_of_a_page_is_valid(page: str) -> None:
    for block in blocks_of(page):
        if block.language == "json" and "no-check" not in block.flags:
            try:
                json.loads(block.code)
            except ValueError as error:
                raise AssertionError(f"{page}:{block.line} {error}") from error


@pytest.mark.parametrize("page", [*TEXTS, *REFERENCE])
def test_the_links_of_a_page_lead_somewhere(page: str) -> None:
    missing: list[str] = []
    for target in re.findall(r"\]\(([^)\s]+)\)", prose_of(page)):
        path = target.partition("#")[0]
        if "://" in target or path == "" or target.startswith("mailto:"):
            continue
        if not (ROOT / page).parent.joinpath(path).exists():
            missing.append(target)

    assert missing == [], "\n".join(missing)


def test_the_documentation_names_no_private_file() -> None:
    for page in [*TEXTS, *REFERENCE]:
        assert "ROADMAP" not in text_of(page), page
