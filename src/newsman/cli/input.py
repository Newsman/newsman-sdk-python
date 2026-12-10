"""The parsed command line."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Final

from .exit_code import UsageError

__all__ = ["FLAGS", "Input"]

#: Options that never take a value.
FLAGS: Final[tuple[str, ...]] = (
    "help",
    "version",
    "json",
    "compact",
    "jsonl",
    "csv",
    "all",
    "yes",
    "read-only",
    "dry-run",
    "quiet",
    "force",
    "no-retry",
    "wait",
    "double-opt-in",
    "names",
    "read",
    "write",
    "allow-writes",
    "make-default",
)

_SHORT: Final = {"h": "help", "V": "version", "y": "yes", "q": "quiet", "p": "param"}
_SHORT_OPTION = re.compile(r"-([A-Za-z])(=(.*))?", re.DOTALL)

_ON = ("1", "true", "yes", "on")
_OFF = ("0", "false", "no", "off", "")


def _is_short(text: str) -> bool:
    match = _SHORT_OPTION.fullmatch(text)

    return match is not None and match.group(1) in _SHORT


class Input:
    """The parsed command line: the command, its arguments and its options.

    An option is "--name=value" or "--name value". The options listed in ``FLAGS`` take no value.
    In option names "-" and "_" are the same, so "--list-id" and "--list_id" both work.

    :param argv: The command line without the program name
    :raises UsageError: When an option has no value, or a flag was given one
    """

    def __init__(self, argv: Sequence[str]) -> None:
        self._arguments: list[str] = []
        #: key (dashes), value (None for a flag), name as typed
        self._options: list[tuple[str, str | None, str]] = []
        self._used: set[int] = set()

        position = 0
        while position < len(argv):
            arg = argv[position]
            position += 1
            if arg == "--":
                self._arguments.extend(argv[position:])
                break

            value: str | None = None
            short = _SHORT_OPTION.fullmatch(arg)
            if arg.startswith("--") and len(arg) > 2:
                name, equals, rest = arg[2:].partition("=")
                if equals:
                    value = rest
            elif short is not None and short.group(1) in _SHORT:
                name = _SHORT[short.group(1)]
                value = None if short.group(2) is None else short.group(3) or ""
            else:
                self._arguments.append(arg)
                continue

            key = name.replace("_", "-")
            if key in FLAGS:
                if value is not None and value.lower() not in _ON:
                    if value.lower() in _OFF:
                        continue
                    raise UsageError(f"The option --{name} takes no value.")
                self._options.append((key, None, name))
                continue

            if value is None:
                if position >= len(argv):
                    raise UsageError(f"The option --{name} needs a value: --{name}=VALUE.")
                following = argv[position]
                # "--firstname --dry-run": the value was forgotten. Taking the next option as the
                # value would drop a safety flag (--dry-run, --read-only) without a word.
                if following.startswith("--") or _is_short(following):
                    raise UsageError(
                        f'The option --{name} needs a value, and "{following}" follows it. '
                        f"Write --{name}=VALUE (this form also takes a value that starts with a "
                        "dash)."
                    )
                value = following
                position += 1
            self._options.append((key, value, name))

    @property
    def command(self) -> str | None:
        return self._arguments[0] if self._arguments else None

    def argument(self, position: int) -> str | None:
        """The argument at a position after the command: 0 is the first one."""
        return self._arguments[position + 1] if position + 1 < len(self._arguments) else None

    @property
    def argument_count(self) -> int:
        return max(0, len(self._arguments) - 1)

    def flag(self, name: str) -> bool:
        found = False
        for index, (key, value, _) in enumerate(self._options):
            if key == name and value is None:
                self._used.add(index)
                found = True

        return found

    def value(self, name: str) -> str | None:
        """The value of an option; the last one when it was given several times."""
        values = self.values(name)

        return values[-1] if values else None

    def values(self, name: str) -> list[str]:
        """Every value of an option that may be repeated."""
        values: list[str] = []
        for index, (key, value, _) in enumerate(self._options):
            if key == name and value is not None:
                self._used.add(index)
                values.append(value)

        return values

    def remaining(self) -> list[tuple[str, str]]:
        """The options no command asked about so far: name as typed, value."""
        return [
            (name, "true" if value is None else value)
            for index, (_, value, name) in enumerate(self._options)
            if index not in self._used
        ]

    def reject_remaining(self) -> None:
        """Refuses the options the command does not know.

        :raises UsageError: When an option was given that the command did not ask about
        """
        rest = self.remaining()
        if rest:
            raise UsageError(
                f'Unknown option --{rest[0][0]}. Run "newsman help {self.command or ""}".'
            )
