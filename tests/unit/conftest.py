from __future__ import annotations

import pytest

from newsman.testing import MockApi

from .helpers import KINDS, Runner


@pytest.fixture(params=KINDS)
def kind(request: pytest.FixtureRequest) -> str:
    """Runs the test twice: with the blocking client and with the async one."""
    value: str = request.param

    return value


@pytest.fixture
def api() -> MockApi:
    return MockApi()


@pytest.fixture
def runner(kind: str, api: MockApi) -> Runner:
    return Runner(kind, api)
