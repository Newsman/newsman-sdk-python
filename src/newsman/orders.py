"""Sends the orders of a shop to NewsMAN remarketing.

    from decimal import Decimal
    from newsman import Newsman, OrderSync, create_order

    order = create_order(
        order_no=1042,
        email="john@example.org", firstname="John", lastname="Doe",
        products=[{"id": 23, "quantity": 3, "price": Decimal("24.99"), "variation_code": "ZX-90"}],
        shipping=15,
        total=Decimal("89.97"), currency="EUR",
    )
    sync = OrderSync(Newsman("<user_id>-<api_key>"))
    sync.save_order(1000, order)                  # one order, now
    results = sync.save_orders(1000, orders)      # a list, a generator, a cursor

For async code: :class:`AsyncOrderSync` with an :class:`~newsman.AsyncNewsman`, and ``await``
before the two calls.
"""

from __future__ import annotations

import datetime
import math
from collections.abc import AsyncIterable, Iterable, Mapping
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Final, Protocol, TypeAlias, TypedDict, cast

from . import _flow, _source
from ._flow import Call
from ._js import trim
from ._not_given import NotGiven
from .client import AsyncNewsman, Newsman
from .errors import InvalidArgumentError

if TYPE_CHECKING:
    from ._flow import Flow

__all__ = [
    "Amount",
    "AsyncOrderSync",
    "Order",
    "OrderData",
    "OrderInput",
    "OrderLine",
    "OrderProduct",
    "OrderSaveResult",
    "OrderSync",
    "SupportsToDict",
    "create_order",
]

#: An amount of money: a ``Decimal`` (exact, what Django and Odoo use for prices), a whole
#: number, a float, or a number in a text ("24.99").
Amount: TypeAlias = Decimal | int | float | str


class _OrderProductRequired(TypedDict):
    #: The product id of the shop.
    id: int | str
    #: The quantity ordered.
    quantity: int | float
    #: The sale price of one unit.
    price: Amount


class OrderProduct(_OrderProductRequired, total=False):
    """One product of an order, as :func:`create_order` takes it."""

    #: The variation ordered; left out when the product has none.
    variation_code: str


class _OrderDataRequired(TypedDict):
    #: The order id of the shop: a text, or a whole number above 0.
    order_no: int | str
    email: str
    #: What the buyer pays in the end, after discounts and with shipping.
    total: Amount
    #: The currency of the prices, for example "EUR".
    currency: str
    products: Iterable[OrderProduct]


class OrderData(_OrderDataRequired, total=False):
    """What :func:`create_order` takes: the fields of remarketing.saveOrders."""

    firstname: str
    lastname: str
    phone: str
    #: The status of the order, in the words of the shop platform (for example "processing").
    status: str
    #: When the order was placed: a text "YYYY-MM-DD HH:MM:SS", sent as it is, or a
    #: ``datetime`` / ``date``, written in that format from its own fields.
    created_at: str | datetime.datetime | datetime.date
    #: The amount the total was reduced by.
    discount: Amount
    #: The discount code used, when there was one.
    discount_code: str
    rebates: Amount
    #: The shipping fee; 0 when left out.
    shipping: Amount
    #: The fees; 0 when left out.
    fees: Amount


class OrderLine(TypedDict):
    """One product of a checked order: the variation code is always there ("" for none)."""

    id: int | str
    quantity: int | float
    #: A ``Decimal`` price is written as a text with its own decimals: "24.99".
    price: int | float | str
    variation_code: str


class _OrderRequired(TypedDict):
    order_no: int | str
    email: str
    firstname: str
    lastname: str
    phone: str
    shipping: int | float | str
    fees: int | float | str
    total: int | float | str
    currency: str
    products: list[OrderLine]


class Order(_OrderRequired, total=False):
    """A checked order, in the shape of one item of remarketing.saveOrders.

    What :func:`create_order` returns. It is a plain ``dict``.
    """

    status: str | None
    #: "YYYY-MM-DD HH:MM:SS"
    created_at: str | None
    discount: int | float | str | None
    discount_code: str | None
    rebates: int | float | str | None


class OrderSaveResult(TypedDict):
    """What NewsMAN answered for one order of remarketing.saveOrders.

    NewsMAN may add other keys.
    """

    saved: bool
    #: Why the order was not saved; empty when it was.
    errors: list[str]


class SupportsToDict(Protocol):
    """An object of your own that gives its order as a dict, in the shape of :class:`Order`.

        class ShopOrder:
            def to_dict(self):
                return {"order_no": self.number, "email": self.email, "products": [...]}

    Any object with a ``to_dict()`` method is one; nothing has to be inherited.
    """

    def to_dict(self) -> Mapping[str, Any]: ...


#: An order in the shape of one item of remarketing.saveOrders (order_no, email, firstname,
#: lastname, products, ...): what :func:`create_order` returns, any dict of that shape, or an
#: object that turns into that shape with ``to_dict()``.
OrderInput: TypeAlias = Order | Mapping[str, Any] | SupportsToDict


class _Sync:
    """What the two order syncs share: the limit."""

    #: The most orders NewsMAN accepts in one call.
    MAX_ORDERS_PER_CALL: Final = 5000

    _orders_per_call: int

    def _setup(self, orders_per_call: int) -> None:
        if (
            not isinstance(orders_per_call, int)
            or isinstance(orders_per_call, bool)
            or not 1 <= orders_per_call <= self.MAX_ORDERS_PER_CALL
        ):
            raise InvalidArgumentError(
                f"Orders per call must be between 1 and {self.MAX_ORDERS_PER_CALL}."
            )
        self._orders_per_call = orders_per_call


class OrderSync(_Sync):
    """Sends any number of orders to NewsMAN remarketing, in calls of a bounded size.

        sync = OrderSync(newsman)
        sync.save_order(1000, order)                  # one order, now
        results = sync.save_orders(1000, orders)      # a list, a generator, a cursor

    NewsMAN accepts up to 5000 orders per call and saves them in the background.

    :param newsman: The blocking client
    :param orders_per_call: The most orders sent in one API call. Default 1000; NewsMAN accepts
        5000.
    :raises InvalidArgumentError: When the limit is outside what NewsMAN accepts, or the client
        is not a :class:`~newsman.Newsman`
    """

    def __init__(self, newsman: Newsman, *, orders_per_call: int = 1000) -> None:
        if not isinstance(newsman, Newsman):
            raise InvalidArgumentError(
                "OrderSync takes a Newsman client. For an AsyncNewsman client use AsyncOrderSync."
            )
        self._setup(orders_per_call)
        self._newsman = newsman

    def save_order(self, list_id: int | str, order: OrderInput) -> str | bool:
        """Saves one order right away.

            purchase_id = sync.save_order(1000, create_order(order_no=1042, ...))

        :param list_id: The list linked to the website
        :param order: The order: what :func:`create_order` returns, a dict of that shape, or an
            object with a ``to_dict()`` method that gives one
        :returns: The NewsMAN id of the saved purchase; "already_saved" when the same order was
            received in the last hour; False when it could not be queued
        :raises InvalidArgumentError: When the order is not one, before anything is sent
        :raises NewsmanError: When the call fails
        """
        return _flow.run(_save_order(list_id, order), self._newsman._handle)

    def save_orders(
        self, list_id: int | str, orders: Iterable[OrderInput]
    ) -> dict[str, OrderSaveResult]:
        """Saves any number of orders, in the background on NewsMAN's side.

            results = sync.save_orders(1000, (create_order(**row) for row in rows))
            failed = {number: result for number, result in results.items() if not result["saved"]}

        The orders are read one at a time and sent in several calls when they are more than
        fit in one, so a generator or a database cursor of any length can be given.

        :param list_id: The list linked to the website
        :param orders: The orders (see :meth:`save_order`): a list, a generator, a database
            cursor, anything a ``for`` loop reads
        :returns: order_no => {"saved": ..., "errors": [...]}. NewsMAN leaves out an order whose
            order_no it does not accept.
        :raises InvalidArgumentError: When an order is not one. The orders of earlier calls are
            already queued.
        :raises NewsmanError: When a call fails. The orders of earlier calls are already queued.
        """
        flow = _save_orders(list_id, self._orders_per_call)

        return _flow.run(flow, _source.reader(orders, self._newsman._handle, "orders"))


class AsyncOrderSync(_Sync):
    """The async twin of :class:`OrderSync`, for an :class:`~newsman.AsyncNewsman`.

        sync = AsyncOrderSync(newsman)
        await sync.save_order(1000, order)
        results = await sync.save_orders(1000, orders)    # orders may be an async source too

    :param newsman: The async client
    :param orders_per_call: The most orders sent in one API call. Default 1000; NewsMAN accepts
        5000.
    :raises InvalidArgumentError: When the limit is outside what NewsMAN accepts, or the client
        is not an :class:`~newsman.AsyncNewsman`
    """

    def __init__(self, newsman: AsyncNewsman, *, orders_per_call: int = 1000) -> None:
        if not isinstance(newsman, AsyncNewsman):
            raise InvalidArgumentError(
                "AsyncOrderSync takes an AsyncNewsman client. For a Newsman client use OrderSync."
            )
        self._setup(orders_per_call)
        self._newsman = newsman

    async def save_order(self, list_id: int | str, order: OrderInput) -> str | bool:
        """Saves one order right away. See :meth:`OrderSync.save_order`.

            purchase_id = await sync.save_order(1000, order)

        :returns: The NewsMAN id of the saved purchase; "already_saved" when the same order was
            received in the last hour; False when it could not be queued
        """
        return await _flow.arun(_save_order(list_id, order), self._newsman._handle)

    async def save_orders(
        self, list_id: int | str, orders: Iterable[OrderInput] | AsyncIterable[OrderInput]
    ) -> dict[str, OrderSaveResult]:
        """Saves any number of orders. See :meth:`OrderSync.save_orders`.

            async def orders():
                async for row in cursor:              # an async database cursor
                    yield create_order(**row)

            results = await sync.save_orders(1000, orders())

        :param orders: The orders: anything a ``for`` loop or an ``async for`` loop reads
        """
        flow = _save_orders(list_id, self._orders_per_call)

        return await _flow.arun(flow, _source.async_reader(orders, self._newsman._handle, "orders"))


# -- the flows: what both order syncs do -----------------------------------------------------------


def _save_order(list_id: int | str, order: object) -> Flow[str | bool]:
    details = _plain(order)
    products = details.pop("products", [])
    result = yield Call(
        "remarketing.saveOrder",
        {"list_id": list_id, "order_details": details, "order_products": products},
    )

    return result if isinstance(result, str) else bool(result)


def _save_orders(list_id: int | str, orders_per_call: int) -> Flow[dict[str, OrderSaveResult]]:
    results: dict[str, OrderSaveResult] = {}
    batch: list[dict[str, Any]] = []

    while True:
        order = yield _source.Next()
        if order is _source.END:
            break
        batch.append(_plain(order))
        if len(batch) >= orders_per_call:
            yield from _send(list_id, batch, results)
            batch = []
    if batch:
        yield from _send(list_id, batch, results)

    return results


def _send(
    list_id: int | str, batch: list[dict[str, Any]], results: dict[str, OrderSaveResult]
) -> Flow[None]:
    """One call; what NewsMAN answers for each order is added to ``results``."""
    answer = yield Call("remarketing.saveOrders", {"list_id": list_id, "orders": batch})

    entries: Iterable[tuple[object, Any]]
    if isinstance(answer, Mapping):
        entries = answer.items()
    elif isinstance(answer, list):
        # Orders numbered 0, 1, 2, ... come back as a list: the position is the order number.
        entries = enumerate(answer)
    else:
        return
    for order_no, result in entries:
        results[str(order_no)] = (
            cast("OrderSaveResult", dict(result))
            if isinstance(result, Mapping)
            else {"saved": bool(result), "errors": []}
        )


def _plain(order: object) -> dict[str, Any]:
    """The order as a dict of its own (the caller's is never changed)."""
    data: object = order
    if not isinstance(order, Mapping):
        to_dict = getattr(order, "to_dict", None)
        if callable(to_dict) and not isinstance(order, type):
            data = to_dict()
    if not isinstance(data, Mapping):
        raise InvalidArgumentError("The order must be an Order or a dict.")

    return dict(data)


# -- the order builder -----------------------------------------------------------------------------


def create_order(data: OrderData | Mapping[str, Any] | None = None, /, **fields: Any) -> Order:
    """Checks an order before it is sent and fills in what NewsMAN expects to be there.

    What is filled in: the phone, the shipping fee, the fees, the variation code of every
    product.

        order = create_order(
            order_no=1042,
            email="john@example.org", firstname="John", lastname="Doe",
            products=[
                {"id": 23, "quantity": 3, "price": Decimal("24.99"), "variation_code": "ZX-90"},
            ],
            shipping=15,
            total=Decimal("89.97"), currency="EUR",
        )
        OrderSync(newsman).save_order(1000, order)

    The fields can be given by name, as one dict (``create_order(row)``), or both.

    Money (``total``, ``shipping``, ``fees``, ``discount``, ``rebates``, the ``price`` of a
    product) is sent as it is given: a whole number or a float as a number, a text as that text.
    A ``Decimal`` is written as a text with exactly its own digits (``Decimal("5.00")`` is
    "5.00"): nothing is rounded and no float arithmetic is done.

    ``created_at`` as a text is sent as it is. A ``datetime`` is written "YYYY-MM-DD HH:MM:SS"
    from its own fields: a value with a time zone is NOT converted to another zone, its own
    wall-clock time is written and the zone is dropped. A ``date`` is written with the time
    00:00:00. NewsMAN reads the text without a zone, so give the time the shop shows.

    :param data: The fields of the order as a dict (see :class:`OrderData`)
    :param fields: The same fields by name: ``order_no``, ``email``, ``total``, ``currency``
        and ``products`` are required; ``firstname``, ``lastname``, ``phone``, ``status``,
        ``created_at``, ``discount``, ``discount_code``, ``rebates``, ``shipping`` and ``fees``
        are optional. A field left out (or ``NOT_GIVEN``) is not sent; ``status``,
        ``created_at``, ``discount``, ``discount_code`` and ``rebates`` given as None are sent
        as null.
    :returns: The order as a plain dict, in the shape of one item of remarketing.saveOrders
    :raises InvalidArgumentError: When the order number, the customer, the total or the products
        are missing, or an amount or the date cannot be written
    """
    if data is not None and not isinstance(data, Mapping):
        raise InvalidArgumentError("The order must be a dict.")
    given: dict[str, Any] = {
        name: value
        for name, value in {**(data or {}), **fields}.items()
        if not isinstance(value, NotGiven)
    }

    order_no = given.get("order_no")
    if isinstance(order_no, str):
        valid = trim(order_no) not in ("", "0")
    else:
        valid = isinstance(order_no, int) and not isinstance(order_no, bool) and order_no >= 1
    if not valid:
        raise InvalidArgumentError("The order number must be a text, or a whole number above 0.")

    email = given.get("email")
    email = trim(email) if isinstance(email, str) else ""
    currency = given.get("currency")
    products = _read_products(given.get("products"))
    missing: list[str] = []
    if email == "":
        missing.append("the email of the customer (email)")
    if given.get("total") is None or not isinstance(currency, str) or currency == "":
        missing.append("the total and the currency (total, currency)")
    if not products:
        missing.append("at least one product (products)")
    if missing:
        raise InvalidArgumentError(f"Order {order_no} is missing {', '.join(missing)}.")

    def amount(name: str, value: object) -> object:
        return _amount(value, name, order_no)

    order: dict[str, Any] = {
        "order_no": order_no,
        "email": email,
        "firstname": _or(given.get("firstname"), ""),
        "lastname": _or(given.get("lastname"), ""),
        "phone": _or(given.get("phone"), ""),
    }
    if "status" in given:
        order["status"] = given["status"]
    if "created_at" in given:
        order["created_at"] = _date_text(given["created_at"])
    if "discount" in given:
        order["discount"] = amount("discount", given["discount"])
    if "discount_code" in given:
        order["discount_code"] = given["discount_code"]
    if "rebates" in given:
        order["rebates"] = amount("rebates", given["rebates"])
    order["shipping"] = amount("shipping", _or(given.get("shipping"), 0))
    order["fees"] = amount("fees", _or(given.get("fees"), 0))
    order["total"] = amount("total", given["total"])
    order["currency"] = currency

    lines: list[dict[str, Any]] = []
    for position, product in enumerate(products or [], 1):
        if not isinstance(product, Mapping):
            raise InvalidArgumentError(f"Product {position} of order {order_no} must be a dict.")
        line: dict[str, Any] = {}
        for name in ("id", "quantity", "price"):
            if name in product and not isinstance(product[name], NotGiven):
                line[name] = (
                    amount("product price", product[name]) if name == "price" else product[name]
                )
        line["variation_code"] = _or(product.get("variation_code"), "")
        lines.append(line)
    order["products"] = lines

    return cast("Order", order)


def _or(value: object, fallback: object) -> object:
    """The value, or the fallback when there is none (None or NOT_GIVEN)."""
    return fallback if value is None or isinstance(value, NotGiven) else value


def _read_products(value: object) -> list[Any] | None:
    """The products as a list; None when they are not a list of things."""
    if value is None or isinstance(value, (str, bytes, Mapping)):
        return None
    try:
        return list(value)  # type: ignore[call-overload,no-any-return]
    except TypeError:
        return None


def _amount(value: object, name: str, order_no: object) -> object:
    """Money as it is sent: a Decimal becomes a text with its own digits, the rest stays."""
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise InvalidArgumentError(f"The {name} of order {order_no} is not a finite number.")

        # "f": never the exponent form (1E+2), always the digits the Decimal holds.
        return format(value, "f")
    if isinstance(value, float) and not math.isfinite(value):
        raise InvalidArgumentError(f"The {name} of order {order_no} is not a finite number.")

    return value


def _date_text(value: object) -> str | None:
    """ "YYYY-MM-DD HH:MM:SS" from the fields of the value itself; a text stays as it is."""
    if value is None or isinstance(value, str):
        return value
    if isinstance(value, datetime.datetime):
        clock = f"{value.hour:02d}:{value.minute:02d}:{value.second:02d}"
    elif isinstance(value, datetime.date):
        clock = "00:00:00"
    else:
        raise InvalidArgumentError("The date of the order is not a valid date.")

    return f"{value.year:04d}-{value.month:02d}-{value.day:02d} {clock}"
