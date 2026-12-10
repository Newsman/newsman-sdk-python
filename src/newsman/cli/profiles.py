"""The accounts the command line tool keeps on this computer."""

from __future__ import annotations

import contextlib
import json
import os
import re
import secrets
from collections.abc import Mapping
from typing import Any, Final, TypedDict

from .exit_code import ConfigurationError

__all__ = ["DEFAULT_PROFILE", "Profile", "ProfileStore"]

DEFAULT_PROFILE: Final = "default"

_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")


class Profile(TypedDict):
    """One saved account."""

    #: The authorization token: "<user_id>-<api_key>".
    token: str
    #: The API base URL; empty for the usual one.
    endpoint: str
    #: Commands that use the profile never change anything.
    read_only: bool


class _Stored(TypedDict):
    default_profile: str
    profiles: dict[str, Profile]


class ProfileStore:
    """The named accounts ("profiles") the command line tool keeps on this computer.

    They are in one JSON file only its owner can read. The PHP and the Node.js tools read and
    write the same file, in the same format.

    :param path: The path of the file
    """

    def __init__(self, path: str) -> None:
        self.path: str = path

    @staticmethod
    def default_path(env: Mapping[str, str]) -> str | None:
        """Where the file is for this user.

        $NEWSMAN_CONFIG, or newsman/config.json under the configuration directory of the user.

        :param env: The environment
        :returns: The path, or None when no home directory is known
        """
        if env.get("NEWSMAN_CONFIG"):
            return env["NEWSMAN_CONFIG"]
        for variable, folder in (
            ("XDG_CONFIG_HOME", "newsman"),
            ("HOME", ".config/newsman"),
            ("APPDATA", "newsman"),
        ):
            if env.get(variable):
                return f"{env[variable].rstrip('/' + chr(92))}/{folder}/config.json"

        return None

    @staticmethod
    def is_valid_name(name: str) -> bool:
        return _NAME.fullmatch(name) is not None

    def all(self) -> dict[str, Profile]:
        """Every saved profile, by name.

        :raises ConfigurationError: When the file cannot be read as JSON
        """
        return self._read()["profiles"]

    def get(self, name: str) -> Profile | None:
        return self.all().get(name)

    @property
    def default_name(self) -> str:
        """The profile used when none is named."""
        return self._read()["default_profile"]

    def set(
        self,
        name: str,
        token: str,
        endpoint: str = "",
        read_only: bool = False,
        make_default: bool = False,
    ) -> None:
        """Saves a profile, in place of the one with the same name.

        The first profile saved becomes the default one.

        :raises ConfigurationError: When the file cannot be read or written
        """
        data = self._read()
        data["profiles"][name] = {"token": token, "endpoint": endpoint, "read_only": read_only}
        if make_default or len(data["profiles"]) == 1:
            data["default_profile"] = name
        self._write(data)

    def remove(self, name: str) -> bool:
        """Removes a profile.

        :returns: False when there was no such profile
        :raises ConfigurationError: When the file cannot be read or written
        """
        data = self._read()
        if name not in data["profiles"]:
            return False
        del data["profiles"][name]
        if data["default_profile"] == name:
            data["default_profile"] = next(iter(data["profiles"]), DEFAULT_PROFILE)
        self._write(data)

        return True

    def _read(self) -> _Stored:
        data: _Stored = {"default_profile": DEFAULT_PROFILE, "profiles": {}}
        if not os.path.exists(self.path):
            return data
        decoded: Any = None
        try:
            with open(self.path, encoding="utf-8") as file:
                decoded = json.load(file)
        except (OSError, ValueError, RecursionError):
            pass  # Reported below.
        if not isinstance(decoded, (dict, list)):
            raise ConfigurationError(f"The configuration file {self.path} cannot be read as JSON.")

        stored: dict[str, Any] = decoded if isinstance(decoded, dict) else {}
        profiles = stored.get("profiles")
        # PHP writes a list for what it holds under whole-number names.
        entries = (
            profiles.items()
            if isinstance(profiles, dict)
            else ((str(index), value) for index, value in enumerate(profiles))
            if isinstance(profiles, list)
            else ()
        )
        for name, profile in entries:
            token = profile.get("token") if isinstance(profile, dict) else None
            if not isinstance(token, str) or token == "":
                continue
            endpoint = profile.get("endpoint")
            data["profiles"][name] = {
                "token": token,
                "endpoint": endpoint if isinstance(endpoint, str) else "",
                "read_only": profile.get("read_only") is True,
            }
        default = stored.get("default_profile")
        if isinstance(default, str) and default != "":
            data["default_profile"] = default

        return data

    def _write(self, data: _Stored) -> None:
        directory = os.path.dirname(self.path) or "."
        try:
            _make_private_directories(directory)
        except OSError:
            raise ConfigurationError(f"The directory {directory} cannot be created.") from None

        # Written under another name with the final permissions, then moved: the keys are never
        # in a file other users can read, and a failed write leaves the old file whole.
        temporary = f"{self.path}.{secrets.token_hex(6)}.tmp"
        try:
            descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as file:
                file.write(json.dumps(data, ensure_ascii=False, indent=4) + "\n")
            os.chmod(temporary, 0o600)
            os.replace(temporary, self.path)
        except (OSError, ValueError):
            # When there is nothing to remove, nothing was left behind.
            with contextlib.suppress(OSError):
                os.unlink(temporary)
            raise ConfigurationError(
                f"The configuration file {self.path} cannot be written."
            ) from None


def _make_private_directories(directory: str) -> None:
    """Creates a directory and the missing ones above it, each open to its owner only."""
    missing: list[str] = []
    current = directory
    while not os.path.isdir(current):
        missing.append(current)
        parent = os.path.dirname(current)
        if parent in ("", current):
            break
        current = parent
    for path in reversed(missing):
        try:
            os.mkdir(path, 0o700)
        except FileExistsError:
            # Made by another run of the tool in the meantime.
            if not os.path.isdir(path):
                raise
