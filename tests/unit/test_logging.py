"""What the client writes to its logger: ``logging.getLogger("newsman")`` unless one is given."""

from __future__ import annotations

import logging
from types import SimpleNamespace
from typing import Any

import pytest

from newsman import ApiError, TransportError, _core
from newsman.testing import MockApi

from .helpers import TOKEN, Runner, sleeper


def _context(record: logging.LogRecord) -> dict[str, Any]:
    """What the client attached to a log line: ``record.newsman``."""
    context: dict[str, Any] = record.__dict__["newsman"]

    return context


@pytest.fixture
def logged(caplog: pytest.LogCaptureFixture) -> pytest.LogCaptureFixture:
    caplog.set_level(logging.DEBUG, logger="newsman")

    return caplog


def test_writes_a_debug_entry_for_a_call_that_succeeds(
    runner: Runner, logged: pytest.LogCaptureFixture
) -> None:
    runner.api.reply([])
    runner.run(lambda newsman: newsman.call("list.all"))

    assert len(logged.records) == 1
    record = logged.records[0]
    assert record.name == "newsman"
    assert record.levelno == logging.DEBUG
    assert record.getMessage() == "NewsMAN API call list.all succeeded"
    context = _context(record)
    assert {name: context[name] for name in ("operation", "http_method", "http_status")} == {
        "operation": "list.all",
        "http_method": "GET",
        "http_status": 200,
    }
    assert type(context["duration_ms"]) is int
    assert context["duration_ms"] >= 0


def test_measures_the_duration_in_whole_milliseconds_on_a_clock_that_only_goes_forward(
    runner: Runner, logged: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Not the time of day: that one jumps when the clock of the machine is set.
    moments = iter([100.0, 100.2504])
    monkeypatch.setattr(_core, "time", SimpleNamespace(monotonic=lambda: next(moments)))
    runner.api.reply([])

    runner.run(lambda newsman: newsman.call("list.all"))

    assert _context(logged.records[0])["duration_ms"] == 250


def test_writes_a_warning_for_an_api_error_an_error_for_no_answer_an_info_for_a_retry(
    runner: Runner, logged: pytest.LogCaptureFixture
) -> None:
    runner.api.reply_error(122, "Invalid IP received").fail().reply([])

    runner.raises(lambda newsman: newsman.call("subscriber.saveSubscribe", list_id=1))
    runner.run(lambda newsman: newsman.call("list.all"))

    assert [record.levelno for record in logged.records] == [
        logging.WARNING,
        logging.ERROR,
        logging.INFO,
        logging.DEBUG,
    ]
    refused, no_answer, retry, _ = logged.records
    assert refused.getMessage() == (
        "NewsMAN API call subscriber.saveSubscribe failed with code 122: Invalid IP received"
    )
    assert _context(refused)["error_code"] == 122
    assert _context(refused)["error"] == "Invalid IP received"
    assert _context(refused)["http_method"] == "POST"
    assert _context(refused)["http_status"] == 400
    assert no_answer.getMessage() == (
        "NewsMAN API call list.all got no response: "
        "The request to api.newsman.app failed: connection reset."
    )
    assert "http_status" not in _context(no_answer)
    assert _context(retry)["operation"] == "list.all"
    assert _context(retry)["retry"] == 1
    assert 500 <= _context(retry)["delay_ms"] <= 625
    assert retry.getMessage() == (
        f"NewsMAN API call list.all is tried again in {_context(retry)['delay_ms']} ms"
    )


def test_writes_an_error_for_an_answer_that_is_not_one_of_the_api(
    kind: str, api: MockApi, logged: pytest.LogCaptureFixture
) -> None:
    api.reply_raw(502, "<html>Bad Gateway</html>", {"content-type": "text/html"})

    Runner(kind, api, max_retries=0).raises(lambda newsman: newsman.call("list.all"))

    (record,) = logged.records
    assert record.levelno == logging.ERROR
    assert record.getMessage() == (
        "NewsMAN API call list.all returned an unexpected response: "
        "NewsMAN answered list.all with HTTP 502 and a body that is not JSON."
    )
    assert _context(record)["http_status"] == 502


def test_counts_the_retries_and_says_the_wait_for_a_rate_limit(
    kind: str, api: MockApi, logged: pytest.LogCaptureFixture
) -> None:
    _, sleep = sleeper(kind)
    api.fail().fail().reply_error(15, "Api usage limit exceeded. Max 1000 calls").reply([])

    Runner(kind, api, wait_on_rate_limit=True, _sleep=sleep).run(
        lambda newsman: newsman.call("list.all")
    )

    retries = [record for record in logged.records if record.levelno == logging.INFO]
    assert [_context(record)["retry"] for record in retries] == [1, 2, 2]
    assert _context(retries[2])["delay_ms"] == 61000
    assert retries[2].getMessage() == "NewsMAN API call list.all is tried again in 61000 ms"


def test_never_writes_the_token_the_parameters_or_the_answer(
    runner: Runner, logged: pytest.LogCaptureFixture
) -> None:
    runner.api.reply({"secret_answer": "zzz"}).reply_error(403, "Invalid API Key")

    runner.run(
        lambda newsman: newsman.call(
            "subscriber.getByEmail", list_id=1, email="private@newsman.dev"
        )
    )
    runner.raises(lambda newsman: newsman.call("list.all"))

    assert len(logged.records) == 2
    text = logged.text + "".join(
        record.getMessage() + repr(record.__dict__) for record in logged.records
    )
    assert TOKEN.split("-")[1] not in text
    assert "private@newsman.dev" not in text
    assert "zzz" not in text


def test_writes_to_the_logger_it_was_given(
    kind: str, api: MockApi, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="newsman")
    caplog.set_level(logging.DEBUG, logger="myshop.newsman")
    api.reply([])

    Runner(kind, api, logger=logging.getLogger("myshop.newsman")).run(
        lambda newsman: newsman.call("list.all")
    )

    assert [record.name for record in caplog.records] == ["myshop.newsman"]


def test_a_copy_made_by_with_options_writes_to_the_same_logger(
    kind: str, api: MockApi, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="newsman")
    caplog.set_level(logging.DEBUG, logger="myshop.newsman")
    api.reply([])

    Runner(kind, api, logger=logging.getLogger("myshop.newsman")).run(
        lambda newsman: newsman.with_options(timeout=5).call("list.all")
    )

    assert [record.name for record in caplog.records] == ["myshop.newsman"]


def test_builds_no_line_the_level_of_the_logger_leaves_out(
    runner: Runner, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.WARNING, logger="newsman")
    runner.api.reply([]).reply_error(403, "Invalid API Key")

    runner.run(lambda newsman: newsman.call("list.all"))
    runner.raises(lambda newsman: newsman.call("list.all"))

    assert [record.levelno for record in caplog.records] == [logging.WARNING]


class _Failing(logging.Handler):
    """A handler that cannot write, the way a full disk or a lost connection makes one."""

    def __init__(self) -> None:
        super().__init__()
        self.asked = 0

    def emit(self, record: logging.LogRecord) -> None:
        self.asked += 1

        raise OSError("disk full")


@pytest.fixture
def failing() -> tuple[logging.Logger, _Failing]:
    logger = logging.Logger("newsman.test.failing", logging.DEBUG)
    handler = _Failing()
    logger.addHandler(handler)

    return logger, handler


def test_is_not_broken_by_a_logger_that_raises(
    kind: str, api: MockApi, failing: tuple[logging.Logger, _Failing]
) -> None:
    logger, handler = failing
    api.reply([1])

    assert Runner(kind, api, logger=logger).run(lambda newsman: newsman.call("list.all")) == [1]
    assert handler.asked == 1


def test_raises_the_error_of_the_call_not_the_one_of_a_logger_that_raises(
    kind: str, api: MockApi, failing: tuple[logging.Logger, _Failing]
) -> None:
    logger, handler = failing
    runner = Runner(kind, api, logger=logger)
    api.reply_error(403, "Invalid API Key").fail().fail().fail()

    refused = runner.raises(lambda newsman: newsman.call("list.all"))
    no_answer = runner.raises(lambda newsman: newsman.call("list.all"))

    assert isinstance(refused, ApiError)
    assert isinstance(no_answer, TransportError)
    # One line for the API error; three failures and two retries for the other call.
    assert handler.asked == 6
    assert api.queued == 0


def test_prints_nothing_when_the_application_has_not_set_up_logging() -> None:
    # Without a handler on the way, Python's handler of last resort prints warnings on stderr.
    handlers = logging.getLogger("newsman").handlers

    assert any(isinstance(handler, logging.NullHandler) for handler in handlers)
