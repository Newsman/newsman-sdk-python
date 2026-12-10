"""The exit codes of the command line tool, and the errors that end a command."""

from __future__ import annotations

from typing import Final

__all__ = ["ConfigurationError", "ExitCode", "RefusedError", "UsageError"]


class ExitCode:
    """The exit codes of the command line tool.

    They are part of its contract: scripts and agents may rely on them. The same as the codes of
    the PHP and Node.js tools.
    """

    OK: Final = 0
    #: An error the tool did not expect.
    FAILURE: Final = 1
    #: The command line is wrong: unknown command, operation or option, a missing or malformed
    #: value.
    USAGE: Final = 2
    #: No token is configured, NewsMAN refused the token, or the key may not call the method.
    AUTH: Final = 3
    #: NewsMAN answered with an error (see the code and the message).
    API: Final = 4
    #: A rate limit was reached.
    RATE_LIMIT: Final = 5
    #: NewsMAN could not be reached, or its answer could not be read.
    NETWORK: Final = 6
    #: The tool refused to run the operation: read-only mode, or a confirmation that was not
    #: given.
    REFUSED: Final = 7


class UsageError(Exception):
    """The command line is wrong."""


class RefusedError(Exception):
    """The tool refused to run the operation."""


class ConfigurationError(Exception):
    """No token, or settings that cannot be used."""
