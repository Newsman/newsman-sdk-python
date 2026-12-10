"""Where the tool reads what is typed or piped to it."""

from __future__ import annotations

import io

import pytest

from newsman.cli import StreamSource, text_source


class FakeTerminal(io.StringIO):
    """Stands in for the standard input of a terminal."""

    def isatty(self) -> bool:
        return True


class Echo:
    """Stands in for the terminal settings: records the echo being switched off and on."""

    def __init__(self) -> None:
        self.switched: list[bool] = []

    def __call__(self, on: bool) -> None:
        self.switched.append(on)


class Failing:
    """A stream whose read fails."""

    def __init__(self, error: BaseException, is_terminal: bool = False) -> None:
        self._error = error
        self._is_terminal = is_terminal

    def isatty(self) -> bool:
        return self._is_terminal

    def readline(self) -> str:
        raise self._error


# -- StreamSource ----------------------------------------------------------------------------------


def test_reads_lines_whatever_their_line_ends_and_none_at_the_end() -> None:
    source = StreamSource(io.StringIO("first\nsecond\r\nlast", newline=""))

    assert source.read_line() == "first"
    assert source.read_line() == "second"
    assert source.read_line() == "last"
    assert source.read_line() is None
    assert source.read_line() is None


def test_reads_an_empty_line_as_an_empty_text_not_as_the_end() -> None:
    source = StreamSource(io.StringIO("\nnext\n"))

    assert source.read_line() == ""
    assert source.read_line() == "next"
    assert source.read_line() is None


def test_takes_no_more_from_the_stream_than_the_line_asked_for() -> None:
    stream = io.StringIO("a\nb\n")
    source = StreamSource(stream)
    source.read_line()

    assert stream.read() == "b\n"


def test_reads_everything_that_is_left() -> None:
    source = StreamSource(io.StringIO("one\ntwo\nthree"))
    source.read_line()

    assert source.read_all() == "two\nthree"


def test_says_whether_a_person_is_at_the_keyboard() -> None:
    assert StreamSource(FakeTerminal()).is_terminal is True
    assert StreamSource(io.StringIO()).is_terminal is False

    closed = io.StringIO()
    closed.close()
    assert StreamSource(closed).is_terminal is False
    assert StreamSource(object()).is_terminal is False


def test_reads_a_secret_with_the_echo_off_and_puts_the_terminal_back_as_it_was() -> None:
    echo = Echo()
    source = StreamSource(FakeTerminal("123-abc\nnext\n"), echo=echo)

    assert source.read_secret() == "123-abc"
    assert echo.switched == [False, True]
    assert source.read_line() == "next"


def test_gives_nothing_for_a_secret_that_was_given_up_and_still_puts_the_terminal_back() -> None:
    # Ctrl+D: the input ends.
    echo = Echo()
    assert StreamSource(FakeTerminal(""), echo=echo).read_secret() is None
    assert echo.switched == [False, True]

    # Ctrl+C: Python stops the read.
    echo = Echo()
    with pytest.raises(KeyboardInterrupt):
        StreamSource(Failing(KeyboardInterrupt(), is_terminal=True), echo=echo).read_secret()
    assert echo.switched == [False, True]


def test_reads_a_piped_secret_as_a_plain_line() -> None:
    echo = Echo()

    assert StreamSource(io.StringIO("123-abc\n"), echo=echo).read_secret() == "123-abc"
    assert echo.switched == []


def test_reads_a_secret_as_it_is_typed_where_the_terminal_settings_cannot_be_changed() -> None:
    # A terminal without a file behind it: there is no echo to switch off.
    pytest.importorskip("termios")
    source = StreamSource(FakeTerminal("123-abc\n"))

    assert source.read_secret() == "123-abc"


def test_passes_on_a_failure_of_the_stream() -> None:
    with pytest.raises(OSError, match="broken pipe"):
        StreamSource(Failing(OSError("broken pipe"))).read_line()


# -- text_source -----------------------------------------------------------------------------------


def test_text_source_hands_out_a_fixed_text_line_by_line() -> None:
    source = text_source("a\r\nb\nc")

    assert source.is_terminal is False
    assert source.read_line() == "a"
    assert source.read_all() == "b\nc"
    assert source.read_line() is None
