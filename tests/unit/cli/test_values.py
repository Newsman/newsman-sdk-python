"""How the tool reads the values typed on the command line."""

from __future__ import annotations

from pathlib import Path

import pytest

from newsman.cli.exit_code import UsageError
from newsman.cli.params import _convert
from newsman.testing import MockApi

from .helpers import cli, last


def test_refuses_text_where_only_a_number_fits() -> None:
    run = cli(["api", "list.getSubscribers", "--list_id=5", "--start_page=abc", "--dry-run"])

    assert run.code == 2
    assert '--start_page takes integer or null; "abc" is not one' in run.err
    assert run.api.requests == []


def test_reads_a_number_for_a_parameter_typed_number_and_refuses_text_there() -> None:
    # No operation has such a parameter today; the reading is ready for one that comes.
    assert _convert("1.5", "number", "price") == 1.5
    assert _convert(" 7 ", "number", "price") == 7
    with pytest.raises(UsageError, match='--price takes number; "abc" is not one'):
        _convert("abc", "number", "price")


def test_sends_a_list_id_that_is_not_a_number_as_the_text_it_is() -> None:
    api = MockApi().reply({"email": "ana@example.com"})

    run = cli(["subscriber", "mylist", "ana@example.com"], api=api)

    assert run.code == 0
    assert last(api).params == {"list_id": "mylist", "email": "ana@example.com"}


def test_an_import_is_refused_in_read_only_mode(tmp_path: Path) -> None:
    file = tmp_path / "people.csv"
    file.write_text("email\nana@example.com\n", encoding="utf-8")

    run = cli(["import", "5", str(file), "--read-only"])

    assert run.code == 7
    assert "Read-only mode: import.jsonl changes data, so it was not run." in run.err
    assert run.api.requests == []
