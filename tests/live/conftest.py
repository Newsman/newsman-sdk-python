"""The live suite talks to the real NewsMAN API with the account of ``.env.local`` (untracked):

    NEWSMAN_API_TOKEN=<user_id>-<api_key>
    NEWSMAN_TEST_LIST_ID=<the list write tests may use: test addresses only>
    NEWSMAN_TEST_EMAIL=<the fixed test address of that list>
    NEWSMAN_SMTP_ACCOUNT_ID=<the SMTP account, for the template test>

It reads on the account and writes only to the test list. Nothing is sent to anyone. Without the
file every live test is skipped. Run by hand: ``uv run pytest tests/live``
"""

from __future__ import annotations

import asyncio
import inspect
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from newsman import AsyncNewsman, Newsman


def _load() -> dict[str, str]:
    file = Path(__file__).resolve().parent.parent.parent / ".env.local"
    values: dict[str, str] = {}
    if not file.exists():
        return values
    for line in file.read_text("utf-8").splitlines():
        match = re.fullmatch(r"\s*([A-Z0-9_]+)\s*=\s*(.*?)\s*", line)
        if match is not None:
            values[match.group(1)] = re.sub(r"^(['\"])(.*)\1$", r"\2", match.group(2))

    return values


ENV = _load()
TOKEN = ENV.get("NEWSMAN_API_TOKEN", "")
TEST_LIST_ID = ENV.get("NEWSMAN_TEST_LIST_ID", "")
#: The fixed test address of the list (a new one on every run would fill the list).
TEST_ADDRESS = ENV.get("NEWSMAN_TEST_EMAIL", "")
SMTP_ACCOUNT_ID = ENV.get("NEWSMAN_SMTP_ACCOUNT_ID", "")

needs_account = pytest.mark.skipif(TOKEN == "", reason="no account in .env.local")
needs_test_list = pytest.mark.skipif(
    TOKEN == "" or TEST_LIST_ID == "" or TEST_ADDRESS == "", reason="no test list in .env.local"
)


class Live:
    """Runs a test body against the real API with the blocking client or the async one."""

    def __init__(self, kind: str) -> None:
        self.kind = kind

    def run(self, body: Callable[[Any], Any], **options: Any) -> Any:
        settings: dict[str, Any] = {"token": TOKEN, "user_agent_suffix": "live-tests", **options}
        if self.kind == "sync":
            with Newsman(**settings) as newsman:
                return body(newsman)

        async def work() -> Any:
            async with AsyncNewsman(**settings) as newsman:
                result = body(newsman)

                return await result if inspect.isawaitable(result) else result

        return asyncio.run(work())

    def collect(self, body: Callable[[Any], Any], limit: int, **options: Any) -> list[Any]:
        """The first ``limit`` items of a paged operation."""
        settings: dict[str, Any] = {"token": TOKEN, "user_agent_suffix": "live-tests", **options}
        items: list[Any] = []
        if self.kind == "sync":
            with Newsman(**settings) as newsman:
                for item in body(newsman):
                    items.append(item)
                    if len(items) >= limit:
                        break

            return items

        async def work() -> None:
            async with AsyncNewsman(**settings) as newsman:
                async for item in body(newsman):
                    items.append(item)
                    if len(items) >= limit:
                        break

        asyncio.run(work())

        return items

    def raises(self, body: Callable[[Any], Any], **options: Any) -> Exception:
        try:
            self.run(body, **options)
        except Exception as error:
            return error

        raise AssertionError("Nothing was raised.")


@pytest.fixture(params=("sync", "async"))
def live(request: pytest.FixtureRequest) -> Live:
    return Live(request.param)
