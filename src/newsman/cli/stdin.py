"""Where the tool reads what is typed or piped to it."""

from __future__ import annotations

import getpass
from collections.abc import Callable
from typing import Any, Protocol

__all__ = ["StreamSource", "TextSource", "text_source"]


class TextSource(Protocol):
    """Where the tool reads what is typed or piped to it.

    A source may also have ``read_secret()``: a line that is not shown while it is typed (None
    when the input has ended). Without it a secret is read as any other line.
    """

    @property
    def is_terminal(self) -> bool:
        """True when a person is at the keyboard (the input is a terminal)."""
        ...

    def read_line(self) -> str | None:
        """The next line, without its line end; None when the input has ended."""
        ...

    def read_all(self) -> str:
        """Everything that is left."""
        ...


class StreamSource:
    """Reads lines from a text stream, such as ``sys.stdin``.

    A line is read only when it is asked for: nothing is taken from the stream ahead of time, so
    what follows is still there for the next read.

    :param stream: A text stream: anything with ``readline()``, ``read()`` and ``isatty()``
    :param echo: Switches the echo of the terminal on (True) and off (False), for
        ``read_secret()``. Default: the terminal behind the stream.
    """

    def __init__(self, stream: Any, *, echo: Callable[[bool], None] | None = None) -> None:
        self._stream = stream
        self._echo = echo

    @property
    def is_terminal(self) -> bool:
        isatty = getattr(self._stream, "isatty", None)
        try:
            return callable(isatty) and isatty() is True
        except ValueError:
            # The stream is closed.
            return False

    def read_line(self) -> str | None:
        line: str = self._stream.readline()
        if line == "":
            return None
        if line.endswith("\n"):
            line = line[:-1]

        return line[:-1] if line.endswith("\r") else line

    def read_all(self) -> str:
        text: str = self._stream.read()

        return text

    def read_secret(self) -> str | None:
        """A line that is not shown while it is typed.

        On a terminal the echo is switched off while the line is typed, and back on after it,
        whatever happens; anywhere else this is ``read_line()``.

        :returns: The line, or None when the input has ended (Ctrl+D)
        """
        if not self.is_terminal:
            return self.read_line()

        echo = self._echo or _terminal_echo(self._stream)
        if echo is None:
            # No terminal settings to change (Windows): Python's own way of reading a password.
            try:
                return getpass.getpass("")
            except EOFError:
                return None

        echo(False)
        try:
            return self.read_line()
        finally:
            echo(True)


def _terminal_echo(stream: Any) -> Callable[[bool], None] | None:
    """What switches the echo of the terminal behind a stream; None where there is no such thing."""
    try:
        import termios
    except ImportError:
        return None

    saved: list[Any] = []

    def echo(on: bool) -> None:
        try:
            descriptor = stream.fileno()
            if on:
                if saved:
                    termios.tcsetattr(descriptor, termios.TCSADRAIN, saved.pop())
                return
            settings = termios.tcgetattr(descriptor)
            hidden = list(settings)
            hidden[3] &= ~termios.ECHO
            termios.tcsetattr(descriptor, termios.TCSAFLUSH, hidden)
            saved.append(settings)
        except (termios.error, OSError, ValueError, AttributeError):
            # Not a terminal whose settings can be changed: the line is read as it is.
            return

    return echo


class _FixedText:
    """An input with a fixed text."""

    def __init__(self, text: str, is_terminal: bool) -> None:
        self._rest = text
        self._is_terminal = is_terminal

    @property
    def is_terminal(self) -> bool:
        return self._is_terminal

    def read_line(self) -> str | None:
        if self._rest == "":
            return None
        line, _, self._rest = self._rest.partition("\n")

        return line[:-1] if line.endswith("\r") else line

    def read_all(self) -> str:
        rest, self._rest = self._rest, ""

        return rest


def text_source(text: str = "", is_terminal: bool = False) -> TextSource:
    """An input with a fixed text: for tests, and for a program that runs the tool itself.

    :param text: What the tool reads
    :param is_terminal: Whether the tool takes it as typed by a person
    """
    return _FixedText(text, is_terminal)
