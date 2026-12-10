"""Text values NewsMAN would turn into a number, a boolean or null are sent so they survive."""

from __future__ import annotations

from typing import Any

import pytest

from newsman._encoding import protect_text
from newsman.testing import MockApi

from .helpers import Runner, last


def _sent_body(kind: str, params: dict[str, Any], **options: Any) -> dict[str, Any]:
    """What subscriber.saveSubscribe carries for the given parameters."""
    runner = Runner(kind, MockApi(), **options)
    runner.api.reply(1)
    given = {"list_id": 1, "email": "a@newsman.dev", "ip": "0.0.0.0", **params}
    runner.run(lambda newsman: newsman.call("subscriber.saveSubscribe", given))

    return last(runner.api).params


@pytest.mark.parametrize(
    ("value", "sent"),
    [
        ("1e3", '"1e3"'),
        ("123", '"123"'),
        ("null", '"null"'),
        ("true", '"true"'),
        ("false", '"false"'),
        ('"quoted"', '"\\"quoted\\""'),
        (" 12 ", '" 12 "'),
        ("[1]", '"[1]"'),
        ("-0.5", '"-0.5"'),
        ("{}", '"{}"'),
        ('{"a":"é"}', '"{\\"a\\":\\"é\\"}"'),
    ],
)
def test_sends_the_last_name_so_it_survives_the_json_decode_step(
    value: str, sent: str, kind: str
) -> None:
    assert _sent_body(kind, {"lastname": value})["lastname"] == sent


@pytest.mark.parametrize(
    "value",
    [
        "Popescu",
        "O'Neil",
        "1e",
        "nul",
        "12 13",
        'a"b',
        "{a}",
        # Python reads these as numbers; JSON, and so NewsMAN, does not.
        "NaN",
        "Infinity",
        "-Infinity",
        "1_000",
        "0x1F",
        "01",
        "+1",
        ".5",
        "True",
        "None",
    ],
)
def test_leaves_the_plain_text_untouched(value: str, kind: str) -> None:
    assert _sent_body(kind, {"lastname": value})["lastname"] == value


def test_does_not_quote_an_email_an_id_given_as_a_number_or_an_empty_text(kind: str) -> None:
    body = _sent_body(kind, {"firstname": ""})

    assert body["email"] == "a@newsman.dev"
    assert body["list_id"] == 1
    assert body["firstname"] == ""


def test_does_not_quote_an_id_given_as_text_its_type_is_not_text_only(runner: Runner) -> None:
    runner.api.reply(1)
    runner.run(
        lambda newsman: newsman.call(
            "subscriber.saveSubscribe", list_id="1234", email="a@newsman.dev", ip="0.0.0.0"
        )
    )

    assert last(runner.api).params["list_id"] == "1234"


def test_still_sends_a_null_name_as_null(kind: str) -> None:
    assert _sent_body(kind, {"firstname": None})["firstname"] is None


def test_leaves_a_value_that_is_not_text_as_it_is(kind: str) -> None:
    body = _sent_body(kind, {"firstname": 123, "lastname": True})

    assert body["firstname"] == 123
    assert body["lastname"] is True


def test_leaves_the_ip_parameter_alone(kind: str) -> None:
    assert _sent_body(kind, {"ip": "10"})["ip"] == "10"


def test_leaves_the_values_inside_props_alone(kind: str) -> None:
    props = {"code": "1e3", "n": "null"}

    assert _sent_body(kind, {"props": props})["props"] == {"code": "1e3", "n": "null"}


def test_leaves_a_parameter_the_registry_does_not_know_alone(kind: str) -> None:
    assert _sent_body(kind, {"extra_id": "123"})["extra_id"] == "123"


def test_leaves_the_parameters_of_an_operation_it_does_not_know_alone(runner: Runner) -> None:
    runner.api.reply(1)
    runner.run(lambda newsman: newsman.call("future.newThing", lastname="123"))

    assert last(runner.api).params == {"lastname": "123"}


def _sent_prop_value(runner: Runner, name: str, value: str) -> Any:
    """What subscriber.updateProp carries as the value of the given property."""
    runner.api.reply(True)
    runner.run(
        lambda newsman: newsman.call(
            "subscriber.updateProp", subscriber_id=1, prop_name=name, prop_value=value
        )
    )

    return last(runner.api).params["prop_value"]


def test_protects_prop_value_unless_prop_name_names_a_phone_or_an_ip(runner: Runner) -> None:
    assert _sent_prop_value(runner, "phone", "712345678") == "712345678"
    assert _sent_prop_value(runner, "telephone", "712345678") == "712345678"
    assert _sent_prop_value(runner, "ip", "10") == "10"
    assert _sent_prop_value(runner, "code", "712345678") == '"712345678"'
    assert _sent_prop_value(runner, "Phone", "712345678") == '"712345678"'
    # "0712345678" is not JSON (a number does not start with 0): there is nothing to protect.
    assert _sent_prop_value(runner, "phone", "0712345678") == "0712345678"
    assert _sent_prop_value(runner, "code", "0712345678") == "0712345678"


def test_protects_text_in_the_query_string_of_a_get(runner: Runner) -> None:
    runner.api.reply([])
    runner.run(
        lambda newsman: newsman.call(
            "subscriber.search", list_id=1, keywords="123", status="subscribed"
        )
    )

    assert "keywords=%22123%22" in last(runner.api).url
    assert "status=subscribed" in last(runner.api).url


def test_protects_the_same_way_through_a_generated_method(runner: Runner) -> None:
    runner.api.reply(1)
    runner.run(
        lambda newsman: newsman.subscriber.save_subscribe(
            list_id=1, email="a@newsman.dev", firstname="true", lastname="Pop", ip="0.0.0.0"
        )
    )

    assert last(runner.api).params["firstname"] == '"true"'
    assert last(runner.api).params["lastname"] == "Pop"


def test_can_be_switched_off(kind: str) -> None:
    assert _sent_body(kind, {"lastname": "1e3"}, text_protection=False)["lastname"] == "1e3"


def test_can_be_switched_off_for_one_call(runner: Runner) -> None:
    runner.api.reply(1).reply(1)
    runner.run(
        lambda newsman: newsman.with_options(text_protection=False).call(
            "subscriber.saveSubscribe", lastname="1e3"
        )
    )
    off = last(runner.api).params["lastname"]
    runner.run(lambda newsman: newsman.call("subscriber.saveSubscribe", lastname="1e3"))

    assert off == "1e3"
    assert last(runner.api).params["lastname"] == '"1e3"'


# -- the function itself -------------------------------------------------------------------------

TYPES = {"prop_name": "string", "prop_value": "string", "note": "string", "maybe": "null|string"}


def test_leaves_the_value_of_a_phone_property_alone_and_only_that() -> None:
    assert protect_text({"prop_name": "phone", "prop_value": "0712", "note": "123"}, TYPES) == {
        "prop_name": "phone",
        "prop_value": "0712",
        "note": '"123"',
    }
    assert protect_text({"prop_name": "phone", "prop_value": "712"}, TYPES)["prop_value"] == "712"


def test_protects_the_value_of_any_other_property() -> None:
    assert protect_text({"prop_name": "age", "prop_value": "18"}, TYPES) == {
        "prop_name": "age",
        "prop_value": '"18"',
    }


def test_protects_a_parameter_typed_as_text_or_null_and_no_other_type() -> None:
    types = {**TYPES, "id": "integer|string", "flag": "boolean|string", "any": ""}
    params = {"maybe": "null", "id": "12", "flag": "true", "any": "1", "unknown": "2"}

    assert protect_text(params, types) == {**params, "maybe": '"null"'}


def test_gives_a_new_dict_and_leaves_the_one_it_was_given() -> None:
    params = {"note": "123"}

    protected = protect_text(params, TYPES)

    assert protected == {"note": '"123"'}
    assert params == {"note": "123"}
    assert list(protect_text({"b": "x", "note": "1", "a": 2}, TYPES)) == ["b", "note", "a"]
