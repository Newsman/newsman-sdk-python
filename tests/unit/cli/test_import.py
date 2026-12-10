"""newsman import: subscribers from a CSV, JSON Lines or JSON file."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from newsman.testing import MockApi

from .helpers import cli, decoded, last


def write(path: Path, text: str) -> str:
    """Writes a file as it is given, line ends included."""
    path.write_bytes(text.encode("utf-8"))

    return str(path)


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    write(
        tmp_path / "people.csv",
        '﻿Email;FirstName;City;\r\n a@x.ro ;Ana;Cluj\r\n;Nobody;Arad\r\n\r\nb@x.ro;;"Ia;și"\r\n',
    )
    write(
        tmp_path / "people.jsonl",
        '{"email":"a@x.ro","firstname":"Ana"}\n\n{"firstname":"No address"}\n',
    )
    write(
        tmp_path / "people.json",
        '[{"email":"a@x.ro"},{"email":"b@x.ro","city":"Arad"},{"email":" "},7]',
    )

    return tmp_path


def lines_of(api: MockApi) -> list[Any]:
    lines = str(last(api).params["json_lines"]).strip().split("\n")

    return [json.loads(line) for line in lines]


def test_imports_a_csv_file_and_prints_the_import_id(folder: Path) -> None:
    api = MockApi().reply(["imp1"])
    run = cli(["import", "5", str(folder / "people.csv")], api=api)

    assert run.code == 0
    assert run.out == "imp1\n"
    assert "2 subscribers sent in 1 call(s), 1 line(s) without an email skipped." in run.err
    assert "newsman api import.status --import_id=ID" in run.err


def test_sends_a_csv_file_as_json_lines_with_the_list_and_the_segment(folder: Path) -> None:
    api = MockApi().reply(["imp1"])
    cli(["import", "5", str(folder / "people.csv"), "--segment=12", "--segment", "13"], api=api)

    assert last(api).operation == "import.jsonl"
    assert last(api).params["list_id"] == 5
    assert last(api).params["segments"] == [12, 13]


def test_sends_the_csv_rows_without_the_byte_order_mark_split_at_semicolons_and_trimmed(
    folder: Path,
) -> None:
    api = MockApi().reply(["imp1"])
    cli(["import", "5", str(folder / "people.csv")], api=api)

    assert lines_of(api) == [
        {"email": "a@x.ro", "firstname": "Ana", "City": "Cluj"},
        {"email": "b@x.ro", "City": "Ia;și"},
    ]


def test_reads_a_quoted_first_column_after_the_byte_order_mark(folder: Path) -> None:
    file = write(folder / "quoted.csv", '\ufeff"email";"city"\n"a@x.ro";"Cluj"\n"b@x.ro";"Arad"\n')
    api = MockApi().reply(["imp1"])
    run = cli(["import", "5", file], api=api)

    assert run.code == 0
    assert lines_of(api) == [
        {"email": "a@x.ro", "city": "Cluj"},
        {"email": "b@x.ro", "city": "Arad"},
    ]


def test_reads_a_csv_file_with_commas_and_one_with_tabs(folder: Path) -> None:
    comma = write(folder / "comma.csv", 'email,lastname\na@x.ro,"Pop, Ana"\nb@x.ro,Rus')
    tab = write(folder / "tab.csv", "email\tlastname\na@x.ro\tPop\nb@x.ro\tRus\n")
    api = MockApi().reply(["imp1"]).reply(["imp2"])

    cli(["import", "5", comma], api=api)
    assert lines_of(api) == [
        {"email": "a@x.ro", "lastname": "Pop, Ana"},
        {"email": "b@x.ro", "lastname": "Rus"},
    ]
    cli(["import", "5", tab], api=api)
    assert lines_of(api) == [
        {"email": "a@x.ro", "lastname": "Pop"},
        {"email": "b@x.ro", "lastname": "Rus"},
    ]


def test_reads_a_csv_file_with_one_line_and_no_line_end(folder: Path) -> None:
    only_header = cli(["import", "5", write(folder / "header.csv", "email;city")])
    assert only_header.code == 0
    assert "0 subscribers sent in 0 call(s)." in only_header.err
    assert len(only_header.api.requests) == 0


def test_imports_a_json_file(folder: Path) -> None:
    api = MockApi().reply(["imp1"])
    run = cli(["import", "5", str(folder / "people.json"), "--json"], api=api)

    assert decoded(run.out) == {"import_ids": ["imp1"], "subscribers": 2, "skipped": 2}
    assert lines_of(api) == [{"email": "a@x.ro"}, {"email": "b@x.ro", "city": "Arad"}]


def test_starts_the_import_later_with_delay(folder: Path) -> None:
    api = MockApi().reply(["imp1"])
    cli(["import", "5", str(folder / "people.json"), "--delay=120"], api=api)

    assert last(api).operation == "import.schedulejsonl"
    assert last(api).params["delay"] == 120


def test_imports_a_json_lines_file_and_waits_for_the_result(folder: Path) -> None:
    api = (
        MockApi()
        .reply(["imp2"])
        .reply(
            {"status": "finished", "total_rows": 1, "data": {"new": 1, "updated": 0, "invalid": 0}}
        )
    )
    run = cli(["import", "5", str(folder / "people.jsonl"), "--wait", "--json"], api=api)
    result = decoded(run.out)

    assert run.code == 0
    assert result["import_ids"] == ["imp2"]
    assert result["subscribers"] == 1
    assert result["skipped"] == 1
    assert result["statuses"]["imp2"]["status"] == "finished"
    assert api.requests[1].operation == "import.status"


def test_prints_the_result_of_a_waited_import_as_a_table(folder: Path) -> None:
    api = (
        MockApi()
        .reply(["imp2"])
        .reply({"status": "finished", "data": {"new": 1, "updated": 2, "invalid": 3}})
    )
    run = cli(["import", "5", str(folder / "people.jsonl"), "--wait"], api=api)

    assert run.out == (
        "IMPORT  STATUS    NEW  UPDATED  INVALID\nimp2    finished  1    2        3\n"
    )


def test_gives_the_api_exit_code_for_an_import_that_ends_in_an_error(folder: Path) -> None:
    api = MockApi().reply(["imp2"]).reply({"status": "error", "data": {}})
    run = cli(["import", "5", str(folder / "people.jsonl"), "--wait"], api=api)

    assert run.code == 4
    assert "Not every import finished: see the status above." in run.err


def test_waits_no_longer_than_the_wait_timeout_without_sleeping_for_real(folder: Path) -> None:
    now = [0.0]

    def clock() -> float:
        # Every look at the clock is four seconds after the one before.
        now[0] += 4.0

        return now[0]

    api = MockApi().reply(["imp2"]).always(lambda request: {"status": "processing", "data": {}})
    run = cli(
        ["import", "5", str(folder / "people.jsonl"), "--wait", "--wait-timeout=20"],
        api=api,
        clock=clock,
    )

    assert run.code == 4
    assert "imp2    processing  0    0        0\n" in run.out
    # The import call, then the status asked a few times until the time is up.
    assert 2 <= len(api.requests) <= 6


@pytest.mark.parametrize(
    ("file", "message"),
    [
        pytest.param("nope.csv", "cannot be read", id="a missing file"),
        pytest.param(".", "cannot be read", id="a directory"),
    ],
)
def test_a_file_that_cannot_be_read_is_a_usage_error(folder: Path, file: str, message: str) -> None:
    run = cli(["import", "5", str(folder / file)])

    assert run.code == 2
    assert message in run.err
    assert len(run.api.requests) == 0


def test_without_a_file_shows_how_the_command_is_used() -> None:
    run = cli(["import", "5"])

    assert run.code == 2
    assert "Usage: newsman import <list_id> <file>." in run.err


def test_a_json_file_that_holds_no_list_is_a_usage_error(folder: Path) -> None:
    for content in ("5", '"a@x.ro"', "null", "{"):
        run = cli(["import", "5", write(folder / "odd.json", content)])

        assert run.code == 2
        assert "is not a JSON list of subscribers." in run.err
        assert len(run.api.requests) == 0


def test_a_csv_file_without_an_email_column_is_a_usage_error_and_nothing_is_sent(
    folder: Path,
) -> None:
    run = cli(["import", "5", write(folder / "bad.csv", "name,city\nAna,Cluj\n")])

    assert run.code == 2
    assert 'must name the columns, and one of them must be "email"' in run.err
    assert len(run.api.requests) == 0


def test_an_empty_file_and_a_json_lines_file_with_a_broken_line_are_usage_errors(
    folder: Path,
) -> None:
    empty = cli(["import", "5", write(folder / "empty.csv", "")])
    assert empty.code == 2
    assert "is empty" in empty.err

    broken = cli(["import", "5", write(folder / "broken.jsonl", '{"email":"a@x.ro"}\nnot json\n')])
    assert broken.code == 2
    assert "Line 2 of" in broken.err
    assert len(broken.api.requests) == 0


def test_is_refused_in_read_only_mode(folder: Path) -> None:
    run = cli(["import", "5", str(folder / "people.csv"), "--read-only"])

    assert run.code == 7
    assert len(run.api.requests) == 0


def test_names_the_imports_already_queued_when_it_stops_part_way_and_fails_as_its_cause(
    folder: Path,
) -> None:
    # More rows than one call takes (50000), so there is a second call to fail.
    rows = "email\n" + "".join(f"u{n}@x.ro\n" for n in range(50001))
    api = MockApi().reply(["imp1"]).reply_error(15, "Too many requests")
    run = cli(["import", "5", write(folder / "many.csv", rows)], api=api)

    assert run.code == 5
    assert run.out == ""
    assert "The first 50000 subscribers were sent; NewsMAN is importing them as: imp1." in run.err
    assert "Too many requests" in run.err
    assert len(api.requests) == 2
