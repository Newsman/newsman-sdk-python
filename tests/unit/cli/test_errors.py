"""The exit codes, the errors of a command, and where the settings come from."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import newsman.cli
from newsman.cli import ExitCode, main
from newsman.testing import MockApi, RecordedRequest

from .helpers import TOKEN, cli, decoded, last

# -- exit codes ------------------------------------------------------------------------------------


def test_exit_codes_keep_their_documented_values() -> None:
    codes = {name: value for name, value in vars(ExitCode).items() if name.isupper()}

    assert codes == {
        "OK": 0,
        "FAILURE": 1,
        "USAGE": 2,
        "AUTH": 3,
        "API": 4,
        "RATE_LIMIT": 5,
        "NETWORK": 6,
        "REFUSED": 7,
    }


# -- errors of a command ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("code", "message", "status", "exit_code", "kind"),
    [
        (15, "Too many requests", 400, 5, "rate_limit"),
        (403, "Invalid API Key", 400, 3, "auth"),
        (21, "Invalid Authorization header", 400, 3, "auth"),
        (403, "API method list.all not allowed for this key", 400, 3, "auth"),
        (404, "List not found", 400, 4, "api"),
        (500, "Internal error", 400, 4, "api"),
        (500, "Internal error", 503, 6, "server"),
    ],
)
def test_an_api_error_gives_its_exit_code_and_a_json_error_of_its_type(
    code: int, message: str, status: int, exit_code: int, kind: str
) -> None:
    api = MockApi().reply_error(code, message, status)
    run = cli(["api", "list.all", "--json", "--no-retry"], api=api)

    assert run.code == exit_code
    assert run.out == ""
    assert decoded(run.err) == {
        "error": {
            "type": kind,
            "message": message,
            "exit_code": exit_code,
            "code": code,
            "operation": "list.all",
        }
    }


def test_prints_an_api_error_for_people_with_the_operation_and_the_code() -> None:
    api = MockApi().reply_error(404, "List not found")
    run = cli(["api", "list.all"], api=api)

    assert run.err == "Error: List not found (list.all, code 404)\n"


def test_gives_the_network_exit_code_for_a_failure_to_reach_newsman() -> None:
    api = MockApi().fail("connect ECONNREFUSED", connection_failed=True)
    run = cli(["api", "list.all", "--no-retry", "--json"], api=api)

    assert run.code == 6
    assert decoded(run.err)["error"]["type"] == "network"


def test_gives_the_network_exit_code_for_an_answer_that_is_not_from_the_api() -> None:
    api = MockApi().reply_raw(502, "<html>Bad gateway</html>", {"content-type": "text/html"})
    run = cli(["api", "list.all", "--no-retry"], api=api)

    assert run.code == 6
    assert run.err.startswith("Error: ")


def test_fails_without_a_token_names_the_variable_and_sends_nothing() -> None:
    run = cli(["api", "list.all"], env={})

    assert run.code == 3
    assert "No NewsMAN token is configured. Set NEWSMAN_API_TOKEN" in run.err
    assert len(run.api.requests) == 0


def test_builds_no_token_from_half_of_the_pair_a_user_id_without_a_key_or_the_key_alone() -> None:
    halves = [{"NEWSMAN_USER_ID": "77"}, {"NEWSMAN_API_KEY": "abc123"}]
    for env in halves:
        run = cli(["api", "list.all"], env=env)

        assert run.code == 3
        assert "No NewsMAN token is configured." in run.err
        assert "None" not in run.err
        assert len(run.api.requests) == 0


def test_prints_an_error_as_one_line_of_json_with_json() -> None:
    run = cli(["api", "list.all", "--json"], env={})

    assert run.code == 3
    assert len(run.err.rstrip().split("\n")) == 1
    assert json.loads(run.err)["error"]["exit_code"] == 3


def test_fails_the_same_way_with_a_place_for_profiles_where_none_is_saved_yet(
    tmp_path: Path,
) -> None:
    run = cli(["api", "list.all"], env={"NEWSMAN_CONFIG": str(tmp_path / "home" / "config.json")})

    assert run.code == 3
    assert "No NewsMAN token is configured." in run.err
    assert len(run.api.requests) == 0


def test_fails_on_a_malformed_token_without_sending_and_without_showing_it() -> None:
    run = cli(["api", "list.all", "--json"], env={"NEWSMAN_API_TOKEN": "not a token!"})

    assert run.code == 3
    assert decoded(run.err)["error"]["type"] == "configuration"
    assert "The settings from the environment (NEWSMAN_API_TOKEN) cannot be used" in run.err
    assert "not a token!" not in run.err
    assert len(run.api.requests) == 0


def test_fails_on_an_endpoint_that_is_not_https_naming_where_it_comes_from() -> None:
    run = cli(["api", "list.all", f"--token={TOKEN}", "--endpoint=http://api.example.org/"])

    assert run.code == 3
    assert "The settings from --token cannot be used" in run.err


def test_reports_an_error_nobody_expected_as_a_failure() -> None:
    def boom(request: RecordedRequest) -> Any:
        raise ValueError("boom")

    api = MockApi().reply_with(boom)
    run = cli(["api", "list.all", "--no-retry"], api=api)

    assert run.code in (1, 6)
    assert "boom" in run.err


def test_names_the_kind_of_an_error_nobody_expected_also_as_json() -> None:
    def boom(request: RecordedRequest) -> Any:
        raise ZeroDivisionError("boom")

    run = cli(["api", "list.all", "--no-retry", "--json"], api=MockApi().reply_with(boom))

    assert run.code == 1
    assert decoded(run.err) == {
        "error": {"type": "failure", "message": "ZeroDivisionError: boom", "exit_code": 1}
    }


# -- where the settings come from ------------------------------------------------------------------


def test_an_option_beats_the_environment() -> None:
    api = MockApi().reply([])
    cli(
        ["api", "list.all", "--token=7-fromoption", "--endpoint=https://eu.example.org/v2"],
        api=api,
        env={"NEWSMAN_API_TOKEN": TOKEN, "NEWSMAN_API_ENDPOINT": "https://env.example.org/v2/"},
    )

    assert last(api).headers["authorization"] == "Bearer 7-fromoption"
    assert last(api).url == "https://eu.example.org/v2/list/all"


def test_the_token_can_be_built_from_a_user_id_and_an_api_key_in_the_environment() -> None:
    api = MockApi().reply([])
    cli(
        ["api", "list.all"],
        api=api,
        env={
            "NEWSMAN_USER_ID": "77",
            "NEWSMAN_API_KEY": "abc123",
            "NEWSMAN_API_ENDPOINT": "https://env.example.org/v2/",
        },
    )

    assert last(api).headers["authorization"] == "Bearer 77-abc123"
    assert last(api).url == "https://env.example.org/v2/list/all"


def test_a_timeout_that_is_not_a_whole_number_above_zero_is_a_usage_error() -> None:
    run = cli(["api", "list.all", "--timeout=0"])

    assert run.code == 2
    assert "--timeout takes a whole number above 0." in run.err


def test_the_timeout_is_given_to_the_client_in_seconds_and_no_retry_stops_the_retries() -> None:
    api = MockApi().reply([])
    cli(["api", "list.all", "--timeout=7"], api=api)
    assert last(api).timeout == 7.0

    failing = MockApi().fail("down", connection_failed=True).reply([])
    assert cli(["api", "list.all"], api=failing).code == 0
    assert len(failing.requests) == 2

    once = MockApi().fail("down", connection_failed=True).reply([])
    assert cli(["api", "list.all", "--no-retry"], api=once).code == 6
    assert len(once.requests) == 1


# -- the program people run ------------------------------------------------------------------------


class _Stopped:
    """Stands in for the tool: its run ends the way the test says."""

    error: BaseException = KeyboardInterrupt()

    def run(self, argv: list[str]) -> int:
        raise self.error


def test_ctrl_c_ends_the_program_with_130_and_no_traceback(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(newsman.cli, "Application", _Stopped)
    monkeypatch.setattr(_Stopped, "error", KeyboardInterrupt())

    assert main(["lists"]) == 130
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""


def test_a_reader_that_left_ends_the_program_quietly_with_0(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    discarded: list[bool] = []
    monkeypatch.setattr(newsman.cli, "Application", _Stopped)
    monkeypatch.setattr(_Stopped, "error", BrokenPipeError(32, "Broken pipe"))
    # The real one points the output of this process at nothing.
    monkeypatch.setattr(newsman.cli, "_discard_output", lambda: discarded.append(True))

    assert main(["list-methods"]) == 0
    assert discarded == [True]
    assert capsys.readouterr().err == ""


def test_the_program_runs_the_tool_on_the_real_streams_and_returns_its_exit_code(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["help", "nope"]) == 2
    assert capsys.readouterr().err == 'Error: There is no command "nope". Run "newsman help".\n'

    assert main(["help", "lists"]) == 0
    assert "Usage: newsman lists [--json]" in capsys.readouterr().out
