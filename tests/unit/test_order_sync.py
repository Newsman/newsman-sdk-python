"""Sending orders to NewsMAN remarketing: one now, or any number in chunks."""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator, Mapping
from typing import Any

import pytest

from newsman import ApiError, InvalidArgumentError, NewsmanError
from newsman.orders import AsyncOrderSync, OrderSync, create_order
from newsman.testing import MockApi

from .helpers import Runner, last


def order(number: int) -> dict[str, Any]:
    return {
        "order_no": str(number),
        "email": f"buyer{number}@newsman.dev",
        "products": [{"id": "p1", "quantity": 1, "price": 10}],
    }


def sync_of(runner: Runner, **options: Any) -> Any:
    """The order sync of the kind of client the runner has."""
    kind: Any = AsyncOrderSync if runner.kind == "async" else OrderSync

    return kind(runner.newsman, **options)


def source(kind: str, items: list[Any]) -> Any:
    """The items as a generator; as an async generator for the async client."""

    def plain() -> Iterator[Any]:
        yield from items

    async def asynchronous() -> AsyncIterator[Any]:
        for item in items:
            yield item

    return asynchronous() if kind == "async" else plain()


class ShopOrder:
    """An order of a shop that gives itself as a dict."""

    def __init__(self, number: int) -> None:
        self.number = number

    def to_dict(self) -> Mapping[str, Any]:
        return order(self.number)


def test_saves_orders_in_chunks_and_merges_the_results(runner: Runner) -> None:
    runner.api.reply(
        {"1": {"saved": True, "errors": []}, "2": {"saved": False, "errors": ["Invalid email"]}}
    ).reply({"3": True})

    results = runner.run(
        lambda _: sync_of(runner, orders_per_call=2).save_orders(
            1000, [order(1), order(2), order(3)]
        )
    )

    assert results == {
        "1": {"saved": True, "errors": []},
        "2": {"saved": False, "errors": ["Invalid email"]},
        "3": {"saved": True, "errors": []},
    }
    assert [request.operation for request in runner.api.requests] == ["remarketing.saveOrders"] * 2
    assert [len(request.params["orders"]) for request in runner.api.requests] == [2, 1]
    assert runner.api.requests[0].params["list_id"] == 1000


def test_accepts_objects_that_turn_themselves_into_an_order_and_async_sources(
    runner: Runner,
) -> None:
    runner.api.reply({"1": True, "2": True})

    runner.run(
        lambda _: sync_of(runner).save_orders(1000, source(runner.kind, [ShopOrder(1), order(2)]))
    )

    assert last(runner.api).params["orders"] == [order(1), order(2)]


def test_the_async_sync_reads_a_plain_list_and_a_plain_generator(api: MockApi) -> None:
    runner = Runner("async", api)
    api.reply({"1": True}).reply({"2": True})

    assert runner.run(lambda _: sync_of(runner).save_orders(1000, [order(1)])) == {
        "1": {"saved": True, "errors": []}
    }
    assert runner.run(lambda _: sync_of(runner).save_orders(1000, source("sync", [order(2)]))) == {
        "2": {"saved": True, "errors": []}
    }


def test_the_blocking_sync_refuses_an_async_source(api: MockApi) -> None:
    runner = Runner("sync", api)
    orders = source("async", [order(1)])

    with pytest.raises(InvalidArgumentError, match="async source"):
        sync_of(runner).save_orders(1000, orders)
    assert api.requests == []


def test_sends_nothing_for_no_orders(runner: Runner) -> None:
    assert runner.run(lambda _: sync_of(runner).save_orders(1000, [])) == {}
    assert runner.api.requests == []


def test_saves_one_order_splitting_the_details_from_the_products(runner: Runner) -> None:
    runner.api.reply("65f0c0ffee").reply("already_saved").reply(False)
    given = order(7)

    assert runner.run(lambda _: sync_of(runner).save_order(1000, given)) == "65f0c0ffee"
    sent = last(runner.api)
    assert sent.operation == "remarketing.saveOrder"
    assert sent.params == {
        "list_id": 1000,
        "order_details": {"order_no": "7", "email": "buyer7@newsman.dev"},
        "order_products": [{"id": "p1", "quantity": 1, "price": 10}],
    }
    assert given == order(7)  # The order that was given still has its products.
    assert runner.run(lambda _: sync_of(runner).save_order(1000, order(7))) == "already_saved"
    assert runner.run(lambda _: sync_of(runner).save_order(1000, {"order_no": "8"})) is False
    assert last(runner.api).params["order_products"] == []


@pytest.mark.parametrize("answer", [True, 1, {"id": "x"}])
def test_reports_an_answer_that_is_not_an_id_as_saved_or_not(runner: Runner, answer: Any) -> None:
    runner.api.reply(answer)

    assert runner.run(lambda _: sync_of(runner).save_order(1000, order(7))) is True


@pytest.mark.parametrize("orders_per_call", [0, 5001, 1.5, 2.0, True, "100", None])
def test_refuses_a_number_of_orders_per_call_newsman_does_not_accept(
    runner: Runner, orders_per_call: Any
) -> None:
    with pytest.raises(InvalidArgumentError) as raised:
        sync_of(runner, orders_per_call=orders_per_call)

    assert raised.value.message == "Orders per call must be between 1 and 5000."


def test_accepts_the_largest_number_of_orders_per_call(runner: Runner) -> None:
    assert OrderSync.MAX_ORDERS_PER_CALL == 5000
    assert AsyncOrderSync.MAX_ORDERS_PER_CALL == 5000

    sync_of(runner, orders_per_call=5000)
    sync_of(runner, orders_per_call=1)


def test_sends_a_thousand_orders_per_call_when_nothing_is_said(runner: Runner) -> None:
    runner.api.always(lambda _request: {})

    runner.run(lambda _: sync_of(runner).save_orders(1000, source(runner.kind, [order(1)] * 2001)))

    assert [len(request.params["orders"]) for request in runner.api.requests] == [1000, 1000, 1]


@pytest.mark.parametrize("bad", [None, "A1", 12, [1], ShopOrder])
def test_refuses_what_is_not_an_order_with_its_own_message(runner: Runner, bad: Any) -> None:
    error = runner.raises(lambda _: sync_of(runner).save_order(1000, bad))

    assert isinstance(error, InvalidArgumentError)
    assert isinstance(error, NewsmanError)
    assert error.message == "The order must be an Order or a dict."
    assert runner.api.requests == []


def test_refuses_an_object_whose_to_dict_gives_something_else(runner: Runner) -> None:
    class Odd:
        def to_dict(self) -> Any:
            return ["A1"]

    error = runner.raises(lambda _: sync_of(runner).save_orders(1000, [Odd()]))

    assert isinstance(error, InvalidArgumentError)
    assert error.message == "The order must be an Order or a dict."
    assert runner.api.requests == []


def test_stops_at_what_is_not_an_order_after_the_calls_already_made(runner: Runner) -> None:
    runner.api.reply({"1": True, "2": True})

    error = runner.raises(
        lambda _: sync_of(runner, orders_per_call=2).save_orders(
            1000, [order(1), order(2), order(3), "A4"]
        )
    )

    assert isinstance(error, InvalidArgumentError)
    assert len(runner.api.requests) == 1


def test_reports_a_call_that_fails_as_it_is(runner: Runner) -> None:
    runner.api.reply({"1": True}).reply_error(403, "No headers provided")

    error = runner.raises(
        lambda _: sync_of(runner, orders_per_call=1).save_orders(1000, [order(1), order(2)])
    )

    assert isinstance(error, ApiError)
    assert error.operation == "remarketing.saveOrders"
    assert len(runner.api.requests) == 2


def test_refuses_orders_that_cannot_be_read_one_by_one(runner: Runner) -> None:
    error = runner.raises(lambda _: sync_of(runner).save_orders(1000, 5))

    assert isinstance(error, InvalidArgumentError)
    assert error.message.startswith("The orders must be a list")


@pytest.mark.parametrize("answer", [None, "queued", True, 12])
def test_reports_nothing_for_an_answer_that_is_not_a_list_of_results_and_goes_on(
    runner: Runner, answer: Any
) -> None:
    checked = create_order(
        order_no="A1",
        email="a@example.org",
        total=10,
        currency="EUR",
        products=[{"id": 1, "quantity": 1, "price": 10}],
    )
    runner.api.reply(answer).reply({"A1": {"saved": True, "errors": []}})

    results = runner.run(
        lambda _: sync_of(runner, orders_per_call=1).save_orders(1000, [checked, checked])
    )

    assert results == {"A1": {"saved": True, "errors": []}}
    assert len(runner.api.requests) == 2


def test_reads_an_answer_that_came_as_a_list_by_position(runner: Runner) -> None:
    # Orders numbered 0, 1, 2 come back from NewsMAN as a list, not keyed by number.
    runner.api.reply([True, {"saved": False, "errors": ["Invalid email"], "note": "x"}, 0])

    results = runner.run(lambda _: sync_of(runner).save_orders(1000, [order(0), order(1)]))

    assert results == {
        "0": {"saved": True, "errors": []},
        "1": {"saved": False, "errors": ["Invalid email"], "note": "x"},
        "2": {"saved": False, "errors": []},
    }


def test_an_order_of_a_class_of_your_own_is_read_through_its_to_dict(runner: Runner) -> None:
    class Checkout:
        def to_dict(self) -> dict[str, Any]:
            return {
                "order_no": "A-7",
                "email": "john@example.org",
                "products": [{"id": 23, "quantity": 1, "price": 10}],
                "total": 10,
                "currency": "EUR",
            }

    runner.api.reply("purchase-1")

    assert runner.run(lambda _: sync_of(runner).save_order(1000, Checkout())) == "purchase-1"

    sent = last(runner.api).params
    assert sent["order_details"] == {
        "order_no": "A-7",
        "email": "john@example.org",
        "total": 10,
        "currency": "EUR",
    }
    assert sent["order_products"] == [{"id": 23, "quantity": 1, "price": 10}]


def test_refuses_the_client_of_the_other_kind(api: MockApi) -> None:
    with pytest.raises(InvalidArgumentError, match="use AsyncOrderSync"):
        OrderSync(api.async_client())  # type: ignore[arg-type]
    with pytest.raises(InvalidArgumentError, match="use OrderSync"):
        AsyncOrderSync(api.client())  # type: ignore[arg-type]
