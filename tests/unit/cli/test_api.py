"""newsman api: calling any operation from the command line."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

from newsman import __version__
from newsman.cli.input import Input
from newsman.testing import MockApi

from .helpers import ENV, TOKEN, cli, decoded, last


def test_prints_the_result_of_a_read_operation() -> None:
    api = MockApi().reply([{"list_id": 5, "list_name": "Main"}])
    run = cli(["api", "list.all"], api=api)

    assert run.code == 0
    assert decoded(run.out) == [{"list_id": 5, "list_name": "Main"}]
    assert "\n    " in run.out
    assert run.err == ""


def test_sends_a_read_operation_as_get_with_the_parameters_in_the_url() -> None:
    api = MockApi().reply({"email": "john@example.org"})
    cli(["api", "subscriber.getByEmail", "--list_id=1000", "--email", "john@example.org"], api=api)

    request = last(api)
    assert request.method == "GET"
    assert request.url == (
        "https://api.newsman.app/v2/subscriber/getByEmail?list_id=1000&email=john%40example.org"
    )


def test_carries_the_token_and_an_agent_that_names_the_command_line_tool() -> None:
    api = MockApi().reply([])
    cli(["api", "list.all"], api=api)

    headers = last(api).headers
    assert headers["authorization"] == f"Bearer {TOKEN}"
    assert re.fullmatch(
        rf"newsman-sdk-python/{re.escape(__version__)} python/\d+\.\d+ cli", headers["user-agent"]
    )


def test_takes_typed_values_json_values_files_and_dashes_for_underscores(tmp_path: Path) -> None:
    (tmp_path / "name.txt").write_text("From a file", encoding="utf-8")
    api = MockApi().reply(77)
    run = cli(
        [
            "api",
            "subscriber.saveSubscribe",
            "--list-id=1000",
            "--email=a@newsman.dev",
            f"--firstname:file={tmp_path / 'name.txt'}",
            "--lastname:json=null",
            "--ip=0.0.0.0",
            '--props={"city":"Cluj","age":30}',
            "--compact",
        ],
        api=api,
    )

    assert run.code == 0
    assert run.out == "77\n"
    assert last(api).method == "POST"
    assert last(api).params == {
        "list_id": 1000,
        "email": "a@newsman.dev",
        "firstname": "From a file",
        "lastname": None,
        "ip": "0.0.0.0",
        "props": {"city": "Cluj", "age": 30},
    }


def test_keeps_digits_a_text_for_a_text_parameter_and_takes_true_and_false_as_booleans() -> None:
    coupon = cli(
        [
            "api",
            "coupons.addCoupon",
            "--list-id=1000",
            "--name=2026",
            "--type=0",
            "--status=1",
            "--type-data={}",
            "--expire=False",
            "--dry-run",
        ]
    )
    # A text of digits travels in quotes, so NewsMAN keeps it a text; a number does not.
    assert decoded(coupon.out)["body"] == {
        "list_id": 1000,
        "name": '"2026"',
        "type": '"0"',
        "status": 1,
        "type_data": {},
        "expire": False,
    }

    variant = cli(
        [
            "api",
            "abtest.createVariant",
            "--newsletter-id=7",
            "--html=True",
            "--text=false",
            "--props=[]",
            "--dry-run",
        ]
    )
    assert decoded(variant.out)["body"] == {
        "newsletter_id": 7,
        "html": True,
        "text": False,
        "props": [],
    }


def test_takes_null_and_an_empty_value_where_a_parameter_may_be_null_and_a_list_as_json() -> None:
    def body(segments: str) -> Any:
        run = cli(
            [
                "api",
                "import.jsonl",
                "--list-id=5",
                f"--segments={segments}",
                "--json-lines=x",
                "--dry-run",
            ]
        )

        return decoded(run.out)["body"]["segments"]

    assert body("null") is None
    assert body("NULL") is None
    assert body("") is None
    assert body("[3, 4]") == [3, 4]

    wrong = cli(
        ["api", "import.jsonl", "--list-id=5", "--segments=abc", "--json-lines=x", "--dry-run"]
    )
    assert wrong.code == 2
    assert '--segments takes array or null; "abc" is not one.' in wrong.err


def test_keeps_a_text_that_looks_like_a_list_a_text_where_the_parameter_is_a_text() -> None:
    run = cli(
        [
            "api",
            "coupons.addCoupon",
            "--list-id=1000",
            "--name=[1]",
            "--type=x",
            "--status=1",
            "--type-data={}",
            "--expire=false",
            "--dry-run",
        ]
    )

    # In quotes: the SDK keeps it a text on its way to NewsMAN.
    assert decoded(run.out)["body"]["name"] == '"[1]"'


def test_keeps_the_word_true_a_text_where_the_parameter_is_a_text() -> None:
    run = cli(
        [
            "api",
            "coupons.addCoupon",
            "--list-id=1000",
            "--name=true",
            "--type=x",
            "--status=1",
            "--type-data={}",
            "--expire=false",
            "--dry-run",
        ]
    )

    assert decoded(run.out)["body"]["name"] == '"true"'


def test_takes_a_short_option_with_its_value_after_the_equals_sign() -> None:
    run = cli(["api", "subscriber.getByEmail", "-p=list_id=5", "-p=email=a@b.ro", "--dry-run"])

    assert run.code == 0
    assert "list_id=5&email=a%40b.ro" in decoded(run.out)["url"]


def test_takes_what_follows_two_dashes_as_arguments_never_as_options() -> None:
    input = Input(["api", "--compact", "--", "--dry-run", "list.all"])

    assert input.command == "api"
    assert input.argument_count == 2
    assert input.argument(0) == "--dry-run"
    assert input.argument(1) == "list.all"
    assert input.flag("compact") is True
    assert input.flag("dry-run") is False


def test_sends_a_required_parameter_that_may_be_null_as_null_when_it_is_left_out() -> None:
    api = MockApi().reply(77)
    cli(
        ["api", "subscriber.saveSubscribe", "--list_id=1", "--email=a@newsman.dev", "--ip=0.0.0.0"],
        api=api,
    )

    assert last(api).params == {
        "list_id": 1,
        "email": "a@newsman.dev",
        "firstname": None,
        "lastname": None,
        "ip": "0.0.0.0",
        "props": None,
    }


def test_reads_the_parameters_from_the_standard_input_and_options_override_them() -> None:
    api = MockApi().reply({})
    cli(
        ["api", "subscriber.getByEmail", "--data=-", "--email=b@newsman.dev"],
        api=api,
        stdin='{"list_id": 9, "email": "a@newsman.dev"}',
    )

    assert last(api).params == {"list_id": "9", "email": "b@newsman.dev"}


def test_reads_the_parameters_from_a_file_and_takes_p_for_a_name_that_clashes_with_an_option(
    tmp_path: Path,
) -> None:
    (tmp_path / "data.json").write_text('{"list_id": 9}', encoding="utf-8")
    api = MockApi().reply({})
    cli(
        [
            "api",
            "subscriber.getByEmail",
            f"--data=@{tmp_path / 'data.json'}",
            "-p",
            "email=a@newsman.dev",
        ],
        api=api,
    )

    assert last(api).params == {"list_id": "9", "email": "a@newsman.dev"}


@pytest.mark.parametrize(
    "argv",
    [
        pytest.param(["api"], id="no operation"),
        pytest.param(["api", "list.all", "--nope=1"], id="an unknown parameter"),
        pytest.param(["api", "subscriber.getByEmail", "--list_id=1"], id="a missing parameter"),
        pytest.param(
            ["api", "import.csvfile", "--list_id=1", "--segments=abc", "--csv_data=x"],
            id="a value of the wrong kind",
        ),
        pytest.param(
            ["api", "subscriber.getByEmail", "--list_id:json={", "--email=a@b.ro"],
            id="JSON that is not",
        ),
        pytest.param(
            ["api", "subscriber.getByEmail", "--list_id=1", "--email:file=/nonexistent/x"],
            id="a file that is not there",
        ),
        pytest.param(["api", "list.all", "--data=[1]"], id="data that is a list"),
        pytest.param(["api", "list.all", "--data=5"], id="data that is a number"),
        pytest.param(["api", "list.all", "--data=null"], id="data that is null"),
        pytest.param(["api", "list.all", "-p", "=1"], id="-p without a name"),
        pytest.param(["api", "list.all", "--all"], id="--all on an operation without pages"),
        pytest.param(
            ["api", "newsletter.all", "--list_id=1", "--all", "--page-size=x"],
            id="a page size that is not a number",
        ),
        pytest.param(
            ["api", "subscriber.getByEmail", "--list_id"], id="an option without its value"
        ),
    ],
)
def test_is_a_usage_error_and_nothing_is_sent(argv: list[str]) -> None:
    run = cli(argv)

    assert run.code == 2
    assert run.out == ""
    assert run.err.startswith("Error: ")
    assert len(run.api.requests) == 0


def test_json_with_values_that_are_not_json_is_refused() -> None:
    # Python's own reader takes NaN and Infinity, which are not JSON.
    for value in ("NaN", "Infinity", "-Infinity"):
        run = cli(["api", "list.all", f'--data={{"a": {value}}}', "--dry-run"])
        assert run.code == 2

        typed = cli(
            [
                "api",
                "subscriber.getByEmail",
                f"--list_id:json={value}",
                "--email=a@b.ro",
                "--dry-run",
            ]
        )
        assert typed.code == 2
        assert "--list_id:json is not valid JSON" in typed.err


def test_refuses_p_without_an_equals_sign_even_for_a_parameter_the_operation_has() -> None:
    run = cli(["api", "subscriber.getByEmail", "--list_id=1", "-p", "email"])

    assert run.code == 2
    assert run.err.startswith('Error: -p takes name=value; "email" is not.')
    assert len(run.api.requests) == 0


def test_names_the_closest_parameter_for_a_mistyped_one() -> None:
    run = cli(["api", "subscriber.getByEmail", "--list_id=1", "--emial=a@b.ro"])

    assert 'subscriber.getByEmail has no parameter "emial". Did you mean "email"?' in run.err
    assert "Its parameters: list_id, email." in run.err


def test_refuses_a_positional_parameter_and_names_the_parameters_of_the_operation() -> None:
    run = cli(["api", "subscriber.getByEmail", "1000", "a@b.ro"])

    assert run.code == 2
    assert 'Unexpected argument "1000". Parameters are given as --name=value.' in run.err
    assert "subscriber.getByEmail takes --list_id, --email." in run.err
    assert len(run.api.requests) == 0


def test_follows_all_the_pages_up_to_the_item_limit_and_prints_json_lines() -> None:
    api = MockApi().reply([{"n": 1}, {"n": 2}]).reply([{"n": 3}, {"n": 4}]).reply([{"n": 5}])
    run = cli(
        [
            "api",
            "newsletter.all",
            "--list_id=1",
            "--all",
            "--page-size=2",
            "--max-items=3",
            "--jsonl",
        ],
        api=api,
    )

    assert run.code == 0
    assert run.out == '{"n":1}\n{"n":2}\n{"n":3}\n'
    assert len(api.requests) == 2
    assert api.requests[1].params["start"] == "1"
    assert api.requests[1].params["limit"] == "2"


def test_prints_every_item_of_all_the_pages_as_one_list() -> None:
    api = MockApi().reply([{"n": 1}, {"n": 2}]).reply([{"n": 3}])
    run = cli(
        ["api", "newsletter.all", "--list_id=1", "--all", "--page-size=2", "--compact"], api=api
    )

    assert run.out == '[{"n":1},{"n":2},{"n":3}]\n'


def test_does_not_ask_for_the_paging_parameters_with_all_also_where_the_api_requires_them() -> None:
    api = MockApi().reply([{"code": "A"}])
    run = cli(
        [
            "api",
            "coupons.getCouponCodes",
            "--list_id=1",
            "--coupon_id=c1",
            "--filter:json=[]",
            "--all",
            "--compact",
        ],
        api=api,
    )

    assert run.code == 0
    assert run.out == '[{"code":"A"}]\n'
    assert last(api).params["start"] == "1"
    assert last(api).params["limit"] == "1000"

    without = cli(
        ["api", "coupons.getCouponCodes", "--list_id=1", "--coupon_id=c1", "--filter:json=[]"]
    )
    assert without.code == 2
    assert "coupons.getCouponCodes needs --start, --limit." in without.err


def test_prints_a_list_one_item_per_line_with_jsonl() -> None:
    api = MockApi().reply([{"a": 1}, {"a": 2}])
    run = cli(["api", "list.all", "--jsonl"], api=api)

    assert run.out == '{"a":1}\n{"a":2}\n'


def test_prints_on_one_line_with_compact_and_an_answer_that_is_not_a_list_with_jsonl() -> None:
    compact = cli(["api", "list.all", "--compact"], api=MockApi().reply([{"a": 1}]))
    assert compact.out == '[{"a":1}]\n'

    spread = cli(["api", "list.all"], api=MockApi().reply([{"a": 1}]))
    assert spread.out == '[\n    {\n        "a": 1\n    }\n]\n'

    one = cli(["api", "list.all", "--jsonl"], api=MockApi().reply({"a": {"b": 2}}))
    assert one.out == '{"a":{"b":2}}\n'


def test_prints_text_outside_ascii_as_it_is() -> None:
    run = cli(["api", "list.all", "--compact"], api=MockApi().reply([{"city": "Iași"}]))

    assert run.out == '[{"city":"Iași"}]\n'


def test_prints_the_csv_answer_as_it_is_from_the_csv_variant_of_the_operation() -> None:
    csv = "newsletter_id,subject\n7,Hello\n"
    api = MockApi().reply_csv(csv)
    run = cli(["api", "newsletter.all", "--list_id=5", "--csv"], api=api)

    assert run.code == 0
    assert run.out == csv
    assert last(api).url.split("?")[0] == "https://api.newsman.app/v2/newsletter/all.csv"


def test_shows_the_csv_request_of_a_dry_run() -> None:
    run = cli(["api", "newsletter.all", "--list_id=5", "--csv", "--dry-run"])

    assert run.code == 0
    assert "/newsletter/all.csv?" in decoded(run.out)["url"]


def test_needs_no_token_for_a_dry_run_and_shows_the_request_without_it() -> None:
    run = cli(
        [
            "api",
            "subscriber.saveSubscribe",
            "--list_id=5",
            "--email=a@newsman.dev",
            "--ip=0.0.0.0",
            "--dry-run",
        ],
        env={},
    )

    assert run.code == 0
    assert decoded(run.out) == {
        "dry_run": True,
        "operation": "subscriber.saveSubscribe",
        "effect": "write",
        "http_method": "POST",
        "url": "https://api.newsman.app/v2/subscriber/saveSubscribe",
        "body": {
            "list_id": 5,
            "email": "a@newsman.dev",
            "firstname": None,
            "lastname": None,
            "ip": "0.0.0.0",
            "props": None,
        },
    }
    assert run.err == "Dry run: nothing was sent.\n"
    assert len(run.api.requests) == 0


def test_never_shows_the_token_in_a_dry_run() -> None:
    run = cli(
        [
            "api",
            "subscriber.getByEmail",
            "--list_id=5",
            "--email=a@newsman.dev",
            "--dry-run",
            "--quiet",
        ],
        env=ENV,
    )

    assert TOKEN.split("-")[1] not in run.out + run.err
    assert run.err == ""
    assert decoded(run.out)["http_method"] == "GET"
    assert decoded(run.out)["body"] is None
