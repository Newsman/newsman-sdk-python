"""The same requests as the PHP and the Node.js SDK, for the same input.

``tests/contract/php-sdk.json`` is written by ``tools/export-contract.php`` of the PHP SDK: what
it knows of every operation, the exact request it builds for a set of inputs, and which error
class it gives to which error envelope.
"""

from __future__ import annotations

from typing import Any

import pytest

import newsman
from newsman import Config, operations, paging
from newsman._core import MAX_QUERY_STRING_LENGTH, build_request
from newsman.errors import api_error_from_envelope

from .helpers import TOKEN, Runner, contract, method_of

CONTRACT = contract()
OPERATIONS: dict[str, dict[str, Any]] = CONTRACT["operations"]


def _built(case: dict[str, Any]) -> dict[str, Any]:
    config = Config(TOKEN, text_protection=case["text_protection"])
    request = build_request(
        config, case["operation"], case["params"], "csv" if case["csv"] else "json"
    )

    return {
        "method": request.method,
        "url": request.url,
        "body": None if request.body is None else request.body.decode("utf-8"),
        "accept": request.headers["Accept"],
        "content_type": request.headers.get("Content-Type"),
    }


def _expected(case: dict[str, Any]) -> dict[str, Any]:
    return {key: case[key] for key in ("method", "url", "body", "accept", "content_type")}


def test_the_contract_is_about_the_operations_this_sdk_knows() -> None:
    assert sorted(OPERATIONS) == sorted(operations.ids())
    assert len(OPERATIONS) == 212
    assert CONTRACT["max_query_string_length"] == MAX_QUERY_STRING_LENGTH


@pytest.mark.parametrize("operation", sorted(OPERATIONS))
def test_what_is_known_of_an_operation(operation: str) -> None:
    known = OPERATIONS[operation]
    limit = operations.rate_limit(operation)
    description = paging.describe(operation)

    assert operations.http_method(operation) == known["http"]
    assert operations.risk(operation) == known["risk"]
    assert operations.required_params(operation) == known["required"]
    assert operations.param_types(operation) == known["types"]
    assert list(operations.param_types(operation)) == list(known["types"])
    assert (None if limit is None else limit._asdict()) == known["rate_limit"]
    assert (None if description is None else description._asdict()) == known["paging"]
    assert operations.supports_csv(operation) == known["csv"]


@pytest.mark.parametrize("operation", sorted(OPERATIONS))
def test_the_request_of_the_documented_example(operation: str) -> None:
    case = OPERATIONS[operation]["request"]

    assert _built(case) == _expected(case)


@pytest.mark.parametrize("index", range(len(CONTRACT["requests"])))
def test_a_request_built_from_chosen_input(index: int) -> None:
    case = CONTRACT["requests"][index]

    assert _built(case) == _expected(case)


@pytest.mark.parametrize("index", range(len(CONTRACT["errors"])))
def test_the_error_class_of_an_error_envelope(index: int) -> None:
    case = CONTRACT["errors"][index]
    error = api_error_from_envelope(case["message"], case["code"], "list.all")

    # The PHP classes are named ...Exception, the Python ones ...Error.
    assert type(error).__name__ == case["class"].replace("Exception", "Error")
    assert isinstance(error, newsman.ApiError)
    assert (error.code, error.message, error.operation, error.status) == (
        case["code"],
        case["message"],
        "list.all",
        400,
    )


@pytest.mark.parametrize("operation", sorted(OPERATIONS))
def test_the_generated_method_sends_the_same_request(operation: str, runner: Runner) -> None:
    """Every generated method, of both clients, called by name with the documented example."""
    case = OPERATIONS[operation]["request"]
    name = operations.python_name(operation)
    assert name is not None
    runner.api.reply(None)

    runner.run(lambda newsman: method_of(newsman, name)(**case["params"]))

    sent = runner.api.last_request
    assert sent is not None
    assert (sent.method, sent.url, sent.body) == (case["method"], case["url"], case["body"])
    assert sent.operation == operation


@pytest.mark.parametrize("operation", sorted(op for op in OPERATIONS if OPERATIONS[op]["csv"]))
def test_the_generated_csv_method(operation: str, runner: Runner) -> None:
    case = OPERATIONS[operation]["request"]
    name = operations.python_name(operation)
    assert name is not None
    runner.api.reply_csv("a,b\n1,2\n")

    text = runner.run(lambda newsman: method_of(newsman, f"{name}_csv")(**case["params"]))

    sent = runner.api.last_request
    assert sent is not None
    assert text == "a,b\n1,2\n"
    assert sent.url.split("?")[0].endswith(".csv")
    assert sent.headers["accept"] == "text/csv, application/json"
