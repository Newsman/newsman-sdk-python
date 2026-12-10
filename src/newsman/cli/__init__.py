"""The "newsman" command line tool.

People run the ``newsman`` command the package installs (or ``python -m newsman``). A program
that wants to run the tool itself (a framework console, a test) uses the class:

    import sys
    from newsman.cli import Application

    sys.exit(Application().run(sys.argv[1:]))
"""

from __future__ import annotations

import contextlib
import os
import sys

from .app import TOKEN_SOURCE, Application
from .exit_code import ConfigurationError, ExitCode, RefusedError, UsageError
from .output import TextSink
from .profiles import Profile, ProfileStore
from .stdin import StreamSource, TextSource, text_source

__all__ = [
    "TOKEN_SOURCE",
    "Application",
    "ConfigurationError",
    "ExitCode",
    "Profile",
    "ProfileStore",
    "RefusedError",
    "StreamSource",
    "TextSink",
    "TextSource",
    "UsageError",
    "main",
    "text_source",
]

#: The exit code of a program stopped with Ctrl+C: 128 and the number of the signal.
_INTERRUPTED = 130


def main(argv: list[str] | None = None) -> int:
    """Runs the tool on the real standard streams and environment.

        sys.exit(main())

    :param argv: The command line without the program name; default: the one of this process
    :returns: The exit code (see :class:`ExitCode`); 130 when the person pressed Ctrl+C
    """
    _use_utf8()
    try:
        code = Application().run(sys.argv[1:] if argv is None else argv)
        # What is still on its way to a pipe: a reader that left is found out here, not when
        # Python ends.
        sys.stdout.flush()

        return code
    except BrokenPipeError:
        # "newsman list-methods | head": the reader left, which is not an error.
        _discard_output()

        return ExitCode.OK
    except KeyboardInterrupt:
        return _INTERRUPTED


def _use_utf8() -> None:
    """Reads and writes UTF-8 where the tool is piped, whatever the settings of the computer.

    JSON is UTF-8. A terminal keeps its own encoding.
    """
    for stream, errors in (
        (sys.stdin, "replace"),
        (sys.stdout, "backslashreplace"),
        (sys.stderr, "backslashreplace"),
    ):
        reconfigure = getattr(stream, "reconfigure", None)
        with contextlib.suppress(OSError, ValueError):
            if callable(reconfigure) and not stream.isatty():
                reconfigure(encoding="utf-8", errors=errors)


def _discard_output() -> None:
    """Points the output at nothing, so Python does not fail again on the pipe when it ends."""
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(OSError, ValueError, AttributeError):
            null = os.open(os.devnull, os.O_WRONLY)
            try:
                os.dup2(null, stream.fileno())
            finally:
                os.close(null)
