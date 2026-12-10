"""What the tests of the command line tool share."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from newsman import Newsman
from newsman.cli import Application, text_source
from newsman.testing import MockApi, RecordedRequest

TOKEN = "12345-abcdef0123456789abcdef0123456789"
#: The environment of most tests: a token and nothing else.
ENV = {"NEWSMAN_API_TOKEN": TOKEN}


@dataclass
class CliRun:
    code: int
    out: str
    err: str
    api: MockApi


class Collected:
    """Stands in for the standard output or the standard error: keeps what is written."""

    def __init__(self) -> None:
        self.text = ""

    def write(self, text: str) -> None:
        self.text += text


class Keyboard:
    """What a person types, with a line the terminal hides while it is typed."""

    def __init__(self, text: str, is_terminal: bool, secret: str) -> None:
        self._source = text_source(text, is_terminal)
        self._secret = secret

    @property
    def is_terminal(self) -> bool:
        return self._source.is_terminal

    def read_line(self) -> str | None:
        return self._source.read_line()

    def read_all(self) -> str:
        return self._source.read_all()

    def read_secret(self) -> str | None:
        return self._secret


def cli(
    argv: Sequence[str],
    *,
    env: Mapping[str, str] | None = None,
    api: MockApi | None = None,
    stdin: str = "",
    interactive: bool = False,
    secret: str | None = None,
    clock: Callable[[], float] | None = None,
    home: str | None = None,
) -> CliRun:
    """Runs the tool on a mock of the API, with everything it prints collected.

    :param env: The environment; default: a token and nothing else
    :param stdin: What is typed or piped to the tool
    :param interactive: A person is at the keyboard
    :param secret: What the person types where the terminal hides the typing
    """
    mock = api or MockApi()
    out = Collected()
    err = Collected()

    def create_client(**settings: Any) -> Newsman:
        return Newsman(**settings, transport=mock, _sleep=lambda seconds: None)

    app = Application(
        env=ENV if env is None else env,
        stdout=out,
        stderr=err,
        stdin=(
            text_source(stdin, interactive)
            if secret is None
            else Keyboard(stdin, interactive, secret)
        ),
        create_client=create_client,
        clock=clock,
        home=home,
    )
    code = app.run(list(argv))

    return CliRun(code, out.text, err.text, mock)


def decoded(text: str) -> Any:
    """The JSON a run printed."""
    return json.loads(text)


def last(api: MockApi) -> RecordedRequest:
    """The last request the mock received; fails when nothing was sent."""
    request = api.last_request
    assert request is not None, "No request was sent."

    return request
