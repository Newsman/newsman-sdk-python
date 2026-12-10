"""The order builder: one checked item of remarketing.saveOrders."""

from __future__ import annotations

import datetime
import json
from decimal import Decimal
from typing import Any

import pytest

from newsman import NOT_GIVEN, InvalidArgumentError
from newsman._encoding import to_json
from newsman.orders import AsyncOrderSync, OrderSync, create_order

from .helpers import Runner, last

DATA: dict[str, Any] = {
    "order_no": 1042,
    "email": " john@example.org ",
    "firstname": "John",
    "lastname": "Doe",
    "phone": "0723123456",
    "products": [
        {"id": 23, "quantity": 3, "price": 24.99, "variation_code": "ZX-90"},
        {"id": "sku-7", "quantity": 1, "price": "5.00"},
    ],
    "shipping": 15,
    "total": 89.97,
    "currency": "EUR",
}


def sync_of(runner: Runner, **options: Any) -> Any:
    """The order sync of the kind of client the runner has."""
    kind: Any = AsyncOrderSync if runner.kind == "async" else OrderSync

    return kind(runner.newsman, **options)


def test_becomes_one_item_of_remarketing_save_orders() -> None:
    order = create_order(DATA)

    assert order == {
        "order_no": 1042,
        "email": "john@example.org",
        "firstname": "John",
        "lastname": "Doe",
        "phone": "0723123456",
        "shipping": 15,
        "fees": 0,
        "total": 89.97,
        "currency": "EUR",
        "products": [
            {"id": 23, "quantity": 3, "price": 24.99, "variation_code": "ZX-90"},
            {"id": "sku-7", "quantity": 1, "price": "5.00", "variation_code": ""},
        ],
    }
    assert type(order) is dict
    # The same text, key for key, as the other NewsMAN SDKs send.
    assert to_json(order) == (
        '{"order_no":1042,"email":"john@example.org","firstname":"John","lastname":"Doe",'
        '"phone":"0723123456","shipping":15,"fees":0,"total":89.97,"currency":"EUR",'
        '"products":[{"id":23,"quantity":3,"price":24.99,"variation_code":"ZX-90"},'
        '{"id":"sku-7","quantity":1,"price":"5.00","variation_code":""}]}'
    )


def test_takes_the_fields_by_name_as_a_dict_or_both() -> None:
    by_name = create_order(**DATA)
    both = create_order({**DATA, "order_no": 1}, order_no=1042)

    assert by_name == create_order(DATA)
    assert both == create_order(DATA)
    assert DATA["email"] == " john@example.org "  # What was given is not changed.


def test_carries_the_optional_fields_only_when_they_are_given() -> None:
    order = create_order(
        {
            **DATA,
            "order_no": "A-1",
            "firstname": None,
            "phone": NOT_GIVEN,
            "status": "processing",
            "created_at": datetime.datetime(2026, 12, 5, 9, 7, 3),
            "discount": 10,
            "discount_code": "WELCOME",
            "rebates": 2,
            "fees": 1.5,
        }
    )

    assert order["order_no"] == "A-1"
    assert order["firstname"] == ""
    assert order["phone"] == ""
    assert order["status"] == "processing"
    assert order["created_at"] == "2026-12-05 09:07:03"
    assert order["discount"] == 10
    assert order["discount_code"] == "WELCOME"
    assert order["rebates"] == 2
    assert order["fees"] == 1.5
    assert list(order) == [
        "order_no",
        "email",
        "firstname",
        "lastname",
        "phone",
        "status",
        "created_at",
        "discount",
        "discount_code",
        "rebates",
        "shipping",
        "fees",
        "total",
        "currency",
        "products",
    ]
    assert create_order(DATA, created_at="2026-12-05 21:59:45")["created_at"] == (
        "2026-12-05 21:59:45"
    )
    assert "status" not in create_order(DATA)
    assert "status" not in create_order(DATA, status=NOT_GIVEN)


def test_sends_an_optional_field_given_as_none_as_null() -> None:
    order = create_order(
        DATA, status=None, created_at=None, discount=None, discount_code=None, rebates=None
    )

    assert json.loads(to_json(order)) == {
        **json.loads(to_json(create_order(DATA))),
        "status": None,
        "created_at": None,
        "discount": None,
        "discount_code": None,
        "rebates": None,
    }
    # The shipping fee and the fees are always there.
    assert create_order(DATA, shipping=None, fees=None)["shipping"] == 0
    assert create_order(DATA, shipping=None, fees=None)["fees"] == 0


@pytest.mark.parametrize(
    ("created_at", "written"),
    [
        pytest.param(
            datetime.datetime(2026, 1, 2, 3, 4, 5, 999_999),
            "2026-01-02 03:04:05",
            id="a datetime without a zone, the parts of a second dropped",
        ),
        pytest.param(
            datetime.datetime(2026, 12, 5, 23, 30, 0, tzinfo=datetime.timezone.utc),
            "2026-12-05 23:30:00",
            id="a datetime in UTC, written as its own clock shows",
        ),
        pytest.param(
            datetime.datetime(
                2026, 12, 5, 23, 30, 0, tzinfo=datetime.timezone(datetime.timedelta(hours=-8))
            ),
            "2026-12-05 23:30:00",
            id="a datetime in another zone, not converted",
        ),
        pytest.param(datetime.date(2026, 12, 5), "2026-12-05 00:00:00", id="a date, at midnight"),
        pytest.param(
            datetime.datetime(987, 6, 5, 4, 3, 2), "0987-06-05 04:03:02", id="a year of 3 digits"
        ),
        pytest.param("yesterday", "yesterday", id="a text, as it is"),
    ],
)
def test_writes_the_date_of_the_order_from_its_own_fields(created_at: Any, written: str) -> None:
    assert create_order(DATA, created_at=created_at)["created_at"] == written


def test_writes_money_given_as_a_decimal_with_its_own_digits() -> None:
    order = create_order(
        DATA,
        total=Decimal("89.97"),
        shipping=Decimal("15.00"),
        fees=Decimal("0"),
        discount=Decimal("10.5"),
        rebates=Decimal("1E+2"),
        products=[
            {"id": 23, "quantity": 3, "price": Decimal("24.990")},
            {"id": 24, "quantity": Decimal("2"), "price": Decimal("0.1") + Decimal("0.2")},
        ],
    )

    assert order["total"] == "89.97"
    assert order["shipping"] == "15.00"
    assert order["fees"] == "0"
    assert order["discount"] == "10.5"
    assert order["rebates"] == "100"
    assert [product["price"] for product in order["products"]] == ["24.990", "0.3"]
    # Only money is written as text: a quantity stays the number it is.
    assert order["products"][1]["quantity"] == Decimal("2")
    assert '"quantity":2,' in to_json(order)


def test_leaves_money_given_as_a_number_or_a_text_as_it_is() -> None:
    order = create_order(
        DATA,
        total="89.97",
        shipping=15.5,
        fees=2,
        discount="10,50",
        products=[{"id": 1, "quantity": 1, "price": 0.1}],
    )

    assert (order["total"], order["shipping"], order["fees"], order["discount"]) == (
        "89.97",
        15.5,
        2,
        "10,50",
    )
    assert order["products"][0]["price"] == 0.1
    assert create_order(DATA, total=0)["total"] == 0


@pytest.mark.parametrize(
    ("change", "message"),
    [
        pytest.param({"total": Decimal("NaN")}, "The total of order 1042 is not", id="total"),
        pytest.param(
            {"shipping": Decimal("Infinity")},
            "The shipping of order 1042 is not",
            id="shipping",
        ),
        pytest.param({"fees": float("inf")}, "The fees of order 1042 is not", id="fees"),
        pytest.param(
            {"discount": float("nan")}, "The discount of order 1042 is not", id="discount"
        ),
        pytest.param(
            {"products": [{"id": 1, "quantity": 1, "price": Decimal("-Infinity")}]},
            "The product price of order 1042 is not",
            id="price",
        ),
    ],
)
def test_refuses_money_that_is_not_a_finite_number(change: dict[str, Any], message: str) -> None:
    with pytest.raises(InvalidArgumentError) as raised:
        create_order(DATA, **change)

    assert raised.value.message.startswith(message)
    assert raised.value.message.endswith("a finite number.")


@pytest.mark.parametrize(
    ("change", "message"),
    [
        pytest.param({"order_no": " "}, "order number must be", id="an empty order number"),
        pytest.param({"order_no": 0}, "order number must be", id="the order number 0"),
        pytest.param({"order_no": "0"}, "order number must be", id='the order number "0"'),
        pytest.param({"order_no": 1.5}, "order number must be", id="a fractional order number"),
        pytest.param({"order_no": 7.0}, "order number must be", id="an order number as a float"),
        pytest.param({"order_no": True}, "order number must be", id="an order number that is yes"),
        pytest.param({"order_no": None}, "order number must be", id="no order number"),
        pytest.param({"order_no": -3}, "order number must be", id="a negative order number"),
        pytest.param(
            {"email": ""},
            "Order 1042 is missing the email of the customer (email).",
            id="no customer",
        ),
        pytest.param({"email": 5}, "missing the email of the customer", id="an email not text"),
        pytest.param({"total": None}, "missing the total and the currency", id="no total"),
        pytest.param({"total": NOT_GIVEN}, "missing the total and the currency", id="total left"),
        pytest.param({"currency": ""}, "missing the total and the currency", id="no currency"),
        pytest.param({"currency": 978}, "missing the total and the currency", id="currency code"),
        pytest.param({"products": []}, "missing at least one product", id="no products"),
        pytest.param({"products": None}, "missing at least one product", id="products left out"),
        pytest.param({"products": "sku-7"}, "missing at least one product", id="products a text"),
        pytest.param(
            {"products": {"id": 1, "quantity": 1, "price": 2}},
            "missing at least one product",
            id="one product instead of a list",
        ),
        pytest.param({"created_at": 1_796_500_000}, "not a valid date", id="a date as a number"),
        pytest.param({"created_at": object()}, "not a valid date", id="a date that is not one"),
        pytest.param(
            {"products": [{"id": 1, "quantity": 1, "price": 2}, "sku-7"]},
            "Product 2 of order 1042 must be a dict.",
            id="a product that is not a dict",
        ),
    ],
)
def test_is_refused(change: dict[str, Any], message: str) -> None:
    with pytest.raises(InvalidArgumentError) as raised:
        create_order({**DATA, **change})

    assert message in raised.value.message


def test_accepts_any_order_number_that_is_a_text_or_a_whole_number_above_zero() -> None:
    assert create_order(DATA, order_no=1)["order_no"] == 1
    assert create_order(DATA, order_no=" A-1 ")["order_no"] == " A-1 "
    assert create_order(DATA, order_no="00")["order_no"] == "00"


def test_names_everything_that_is_missing_at_once() -> None:
    with pytest.raises(InvalidArgumentError) as raised:
        create_order(order_no=7)

    assert raised.value.message == (
        "Order 7 is missing the email of the customer (email), the total and the currency "
        "(total, currency), at least one product (products)."
    )


@pytest.mark.parametrize("data", ["12", [], 12, ("order_no", 7)])
def test_refuses_an_order_that_is_not_a_dict(data: Any) -> None:
    with pytest.raises(InvalidArgumentError) as raised:
        create_order(data)

    assert raised.value.message == "The order must be a dict."


def test_reads_the_products_from_anything_a_loop_reads() -> None:
    lines = ({"id": n, "quantity": 1, "price": n * 10} for n in (1, 2))

    order = create_order(DATA, products=lines)

    assert order["products"] == [
        {"id": 1, "quantity": 1, "price": 10, "variation_code": ""},
        {"id": 2, "quantity": 1, "price": 20, "variation_code": ""},
    ]
    assert (
        create_order(DATA, products=tuple(DATA["products"]))["products"]
        == (create_order(DATA)["products"])
    )


def test_keeps_of_a_product_only_what_newsman_reads() -> None:
    order = create_order(
        DATA,
        products=[
            {"id": 1, "quantity": 2, "price": 3, "variation_code": None, "name": "Shoes"},
            {"id": 2, "price": NOT_GIVEN},
        ],
    )

    assert order["products"] == [
        {"id": 1, "quantity": 2, "price": 3, "variation_code": ""},
        {"id": 2, "variation_code": ""},
    ]


def test_is_sent_by_the_order_sync_with_the_details_split_from_the_products(
    runner: Runner,
) -> None:
    runner.api.reply("65f0c0ffee")

    saved = runner.run(
        lambda _: sync_of(runner).save_order(
            1000, create_order(DATA, total=Decimal("89.97"), created_at=datetime.date(2026, 12, 5))
        )
    )

    sent = last(runner.api).params
    assert saved == "65f0c0ffee"
    assert sent["order_details"]["order_no"] == 1042
    assert sent["order_details"]["total"] == "89.97"
    assert sent["order_details"]["currency"] == "EUR"
    assert sent["order_details"]["created_at"] == "2026-12-05 00:00:00"
    assert "products" not in sent["order_details"]
    assert len(sent["order_products"]) == 2
