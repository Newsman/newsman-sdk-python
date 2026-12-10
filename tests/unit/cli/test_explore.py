"""Help, version, list-methods and describe: exploring the API without a token."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from newsman import __version__, operations, reference

from .helpers import cli, decoded

COMMANDS = (
    "api",
    "describe",
    "list-methods",
    "lists",
    "subscriber",
    "subscribe",
    "unsubscribe",
    "import",
    "send-status",
    "login",
    "logout",
    "profiles",
    "doctor",
    "mcp",
)

# -- help and version ------------------------------------------------------------------------------


def test_shows_the_help_without_arguments_and_needs_no_token_for_it() -> None:
    run = cli([], env={})

    assert run.code == 0
    assert f"NewsMAN command line tool (newsman-sdk-python {__version__})" in run.out
    assert f"List the {len(operations.ids())} operations of the API" in run.out
    assert "7 refused: read-only, or not confirmed" in run.out


@pytest.mark.parametrize("argv", [["help", "import"], ["import", "--help"], ["import", "-h"]])
def test_shows_the_help_of_a_command(argv: list[str]) -> None:
    run = cli(argv, env={})

    assert run.code == 0
    assert "Usage: newsman import <list_id> <file> [options]" in run.out
    assert "--wait-timeout=SEC" in run.out
    assert 'Run "newsman help" for the options every command takes.' in run.out


def test_has_a_help_text_for_every_command_the_main_help_lists() -> None:
    main = cli(["help"]).out
    for command in COMMANDS:
        assert f"  {command}" in main
        run = cli(["help", command])
        assert run.code == 0
        assert f"Usage: newsman {command}" in run.out


def test_the_help_names_python_where_the_other_tools_name_their_language() -> None:
    every = cli(["help"]).out + "".join(cli(["help", command]).out for command in COMMANDS)

    assert "Checks the Python setup" in cli(["help", "doctor"]).out
    assert "Node" not in every
    assert "PHP" not in every


def test_the_help_of_an_unknown_command_is_a_usage_error() -> None:
    run = cli(["help", "nope"])

    assert run.code == 2
    assert run.err == 'Error: There is no command "nope". Run "newsman help".\n'


@pytest.mark.parametrize("argv", [["version"], ["--version"], ["-V"]])
def test_prints_the_version(argv: list[str]) -> None:
    run = cli(argv, env={})

    assert run.code == 0
    assert run.out == f"newsman-sdk-python {__version__}\n"


def test_suggests_the_command_for_a_mistyped_one() -> None:
    run = cli(["subscribr"])

    assert run.code == 2
    assert 'Unknown command "subscribr". Did you mean "subscriber"?' in run.err


def test_points_an_operation_name_given_as_a_command_to_newsman_api() -> None:
    run = cli(["list.all"])

    assert run.code == 2
    assert '"list.all" is an API operation: run "newsman api list.all".' in run.err


@pytest.mark.parametrize("module", ["newsman", "newsman.cli"])
def test_runs_as_a_module_of_python(module: str, tmp_path: Path) -> None:
    # Its own small environment: no token, and no profile file of the person running the tests.
    env = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": os.pathsep.join(sys.path),
        "NEWSMAN_CONFIG": str(tmp_path / "config.json"),
    }
    if "SYSTEMROOT" in os.environ:
        env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]

    version = subprocess.run(
        [sys.executable, "-m", module, "version"], capture_output=True, text=True, env=env
    )
    assert version.returncode == 0
    assert version.stdout == f"newsman-sdk-python {__version__}\n"
    assert version.stderr == ""

    wrong = subprocess.run(
        [sys.executable, "-m", module, "nope"], capture_output=True, text=True, env=env
    )
    assert wrong.returncode == 2
    assert wrong.stderr.startswith('Error: Unknown command "nope".')


def test_ends_quietly_when_the_reader_of_its_output_leaves(tmp_path: Path) -> None:
    # "newsman list-methods | head": the pipe is closed before everything is written.
    env = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": os.pathsep.join(sys.path),
        "NEWSMAN_CONFIG": str(tmp_path / "config.json"),
    }
    if "SYSTEMROOT" in os.environ:
        env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
    process = subprocess.Popen(
        [sys.executable, "-m", "newsman", "list-methods", "--json"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
    )
    assert process.stdout is not None
    assert process.stderr is not None
    process.stdout.close()
    errors = process.stderr.read().decode("utf-8")
    process.stderr.close()

    assert process.wait() == 0
    assert errors == ""


# -- newsman list-methods --------------------------------------------------------------------------


def test_lists_every_operation_as_a_table_with_a_note_on_the_error_stream() -> None:
    run = cli(["list-methods"], env={})
    lines = run.out.rstrip().split("\n")

    assert run.code == 0
    assert re.fullmatch(r"OPERATION +HTTP +EFFECT +SUMMARY", lines[0])
    assert len(lines) == len(operations.ids()) + 1
    assert f"{len(operations.ids())} operations." in run.err


def test_lists_only_the_read_operations() -> None:
    run = cli(["list-methods", "--read", "--json"])
    rows = decoded(run.out)

    assert len(rows) > 50
    assert all(row["effect"] == "read" for row in rows)


def test_lists_only_the_operations_that_change_something() -> None:
    rows = decoded(cli(["list-methods", "--write", "--json"]).out)

    assert len(rows) > 50
    assert not any(row["effect"] == "read" for row in rows)
    assert {row["effect"] for row in rows} == {"write", "send", "delete"}


def test_lists_a_namespace_as_json() -> None:
    rows = decoded(cli(["list-methods", "segment", "--json"]).out)

    assert all(row["operation"].startswith("segment.") for row in rows)
    assert {
        "operation": "segment.delete",
        "http_method": "POST",
        "effect": "delete",
        "summary": "Removes a segment from the database",
    } in rows


def test_filters_by_search_text_and_prints_only_the_names() -> None:
    run = cli(["methods", "subscriber", "--search=UNSUBSCRIBE", "--names"])

    assert "subscriber.saveUnsubscribe" in run.out.strip().split("\n")
    assert "subscriber.getByEmail" not in run.out
    assert " " not in run.out


def test_cuts_a_summary_longer_than_90_characters_and_leaves_a_shorter_one_whole() -> None:
    lines = cli(["list-methods", "automation"]).out.split("\n")
    long = next(line for line in lines if line.startswith("automation.all "))
    short = next(line for line in lines if line.startswith("automation.getWorkflow "))

    # The summary of automation.all has 123 characters: 87 are kept, then "...".
    assert long.endswith(
        " Returns a list of workflows with name $name, type $type, status $status"
        " updated between..."
    )
    assert short.endswith(" Returns data for the specified workflow")


def test_an_unknown_namespace_is_a_usage_error() -> None:
    run = cli(["list-methods", "nope"])

    assert run.code == 2
    assert 'Unknown namespace "nope". The namespaces: ' in run.err


def test_an_unknown_option_is_a_usage_error() -> None:
    run = cli(["list-methods", "--nope=1"])

    assert run.code == 2
    assert run.err == 'Error: Unknown option --nope. Run "newsman help list-methods".\n'


# -- newsman describe ------------------------------------------------------------------------------


def test_shows_the_parameters_and_an_example() -> None:
    run = cli(["describe", "subscriber.getByEmail"], env={})

    assert run.code == 0
    assert re.match(r"subscriber\.getByEmail {3}GET {3}read\n", run.out)
    assert "Parameters\n  --list_id   integer | string   required" in run.out
    assert "\nAnswer\n" in run.out
    assert "\nErrors\n" in run.out
    assert re.search(
        r"\nExample\n {2}newsman api subscriber\.getByEmail --list_id=\S+ --email=\S+\n\Z", run.out
    )


def test_prints_the_descriptions_the_reference_has_operation_parameter_and_answer() -> None:
    def squeezed(text: str) -> str:
        return re.sub(r"\s+", " ", text)

    checked = 0
    for operation in ("subscriber.saveSubscribe", "import.jsonl", "newsletter.all"):
        info = decoded(cli(["describe", operation, "--json"], env={}).out)
        out = squeezed(cli(["describe", operation], env={}).out)
        texts = [
            info["summary"],
            "" if info["description"] == info["summary"] else info["description"],
            *(param["description"] for param in info["params"].values()),
            info["returns"]["description"],
        ]
        for text in texts:
            if text == "":
                continue
            # The end too: a description often begins with the words of the summary.
            assert squeezed(text)[:60] in out
            assert squeezed(text)[-60:] in out
            checked += 1

    assert checked > 5


def test_prints_no_empty_description_after_the_summary() -> None:
    run = cli(["describe", "abtest.getVariant"])

    assert run.out.startswith(
        "abtest.getVariant   GET   read\nReturns specific variant of this test\n\nParameters\n"
    )


def test_puts_a_structured_value_on_one_line_in_the_example_command() -> None:
    run = cli(["describe", "abtest.createVariant"])

    assert run.out.endswith(
        "\nExample\n  newsman api abtest.createVariant --newsletter_id=100010 --html=false"
        ' --text=false --props=\'{"subject":"The second variant subject"}\'\n'
    )


def test_puts_a_structured_example_answer_on_one_line() -> None:
    run = cli(["describe", "list.getIps"])

    assert '\nAnswer\n  array\n  array List of ips\n  Example: ["188.40.14.238"]\n' in run.out


def test_marks_an_operation_the_reference_calls_deprecated_and_no_other(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    docs = reference.operation_docs()
    changed = {**docs, "list.all": {**docs["list.all"], "deprecated": True}}
    monkeypatch.setattr(reference, "operation_docs", lambda: changed)

    assert cli(["describe", "list.all"]).out.startswith("list.all   GET   read   DEPRECATED\n")
    assert cli(["describe", "list.getIps"]).out.startswith("list.getIps   GET   read\n")


def test_builds_the_example_from_the_required_parameters_only() -> None:
    run = cli(["describe", "automation.stats"], env={})
    example = run.out[run.out.rindex("\nExample\n") :]

    assert "newsman api automation.stats --list_id=" in example
    assert "--days" not in example


def test_shows_the_effect_the_paging_and_the_parameters_as_json() -> None:
    info = decoded(cli(["describe", "subscriber.search", "--json"]).out)

    assert info["id"] == "subscriber.search"
    assert info["http"] == "GET"
    assert info["effect"] == "read"
    assert info["paging"]["style"] == "page"
    assert info["paging"]["position_param"] == "start"
    assert info["paging"]["size_param"] == "limit"
    assert info["params"]["list_id"]["types"] == "integer|string"
    assert info["params"]["list_id"]["required"] is True
    assert isinstance(info["rate_limit"]["calls"], int)
    assert isinstance(info["rate_limit"]["seconds"], int)


def test_says_how_to_get_every_item_of_a_paged_operation_and_that_csv_is_offered() -> None:
    run = cli(["describe", "newsletter.all"])

    assert "Paged: add --all to get every item (up to 1000 per call)." in run.out
    assert "Also answers as CSV: add --csv." in run.out
    assert "(50 to 10000 per call)" in cli(["describe", "transactional.emailHistory"]).out


def test_shows_the_own_rate_limit_of_an_operation_and_not_the_limit_of_the_whole_account() -> None:
    assert (
        "Rate limit: 20 calls per 60 seconds (segment.all)" in cli(["describe", "segment.all"]).out
    )
    assert "Rate limit" not in cli(["describe", "list.all"]).out


def test_shows_the_notes_from_practice() -> None:
    run = cli(["describe", "subscriber.saveSubscribe"])

    assert "Notes (seen in practice, not in NewsMAN's reference)" in run.out
    assert "Addresses at example.com are refused (code 123)." in run.out


def test_wraps_long_texts_at_about_100_characters() -> None:
    run = cli(["describe", "transactional.messageSend"])

    assert (
        max(
            len(line)
            for line in run.out.split("\n")
            if "Example" not in line and "newsman api" not in line
        )
        <= 100
    )


def test_suggests_the_operation_for_a_mistyped_one() -> None:
    run = cli(["describe", "subscriber.getByEmial"])

    assert run.code == 2
    assert (
        'Unknown operation "subscriber.getByEmial". Did you mean "subscriber.getByEmail"?'
        in run.err
    )


def test_needs_an_operation() -> None:
    run = cli(["describe"])

    assert run.code == 2
