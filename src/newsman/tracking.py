"""The NewsMAN Remarketing JavaScript for a page made on the server.

    script = (
        TrackingScript.from_settings(newsman.remarketing.get_settings(list_id=1000))
        .currency("RON")
        .identify("john@example.org", "John", "Doe")
        .view_product({"id": "S-003", "name": "Elkton Jacket", "price": "249"})
    )
    html += script.render()         # a <script> element, to print before </body>

Every value is encoded in a way that cannot close the script element or break out of a string,
so data coming from customers (names, search terms, product titles) is safe to pass.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Iterable, Mapping
from typing import Any, Final

from . import _js
from ._encoding import _plain
from ._not_given import NotGiven
from .errors import InvalidArgumentError

__all__ = ["DEFAULT_SCRIPT_HOST", "TrackingScript"]

#: Where the tracking script is loaded from.
DEFAULT_SCRIPT_HOST: Final = "https://t.newsmanapp.com"

_REMARKETING_ID = re.compile(r"[A-Za-z0-9]+(-[A-Za-z0-9]+){3}")
_SCRIPT_HOST = re.compile(r"https://[A-Za-z0-9.-]+(:[0-9]+)?(/[A-Za-z0-9._~/-]*)?")
_OPTION_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

_LOADER: Final = (
    '(function(w, d, e, f, c, l, n) { ["identify", "track", "run"].map(function(m) '
    "{ w[f][m] = function() { w[f].push([m].concat([].slice.call(arguments))); }; });"
    ' l = d.createElement(e); l.async = 1; l.src = (w[c].js_prefix || %s) + "/jt/t.js";'
    ' l.setAttribute("data-site-id", %s);'
    " n = d.getElementsByTagName(e)[0]; n.parentNode.insertBefore(l, n); })"
    '(window, document, "script", "_nzm", "_nzm_config");'
)

_HTML: Final = {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;"}
_IN_SCRIPT: Final = {"<": "\\u003C", ">": "\\u003E", "&": "\\u0026", "'": "\\u0027"}


class TrackingScript:
    """Renders the NewsMAN Remarketing JavaScript: the loader and the events of the page.

        script = TrackingScript("12345-1234-000000000000000000000000-0123456789abcdef")
        script.currency("RON").view_product({"id": "S-003", "name": "Elkton Jacket"})
        print(script.render())

    Every method that adds something returns the script itself, so the calls can be chained.
    ``str(script)`` is the same as ``script.render()``.

    A value can be text, a number, True, False, None, a list or a dict of them, a ``Decimal``
    (written as a number), a ``date`` or a ``datetime``.

    :param remarketing_id: The remarketing id of the list, "site-list-form-hash", from the
        NewsMAN account (Settings > Remarketing)
    :raises InvalidArgumentError: When the id does not have four parts joined by dashes
    """

    __slots__ = (
        "_config",
        "_currency",
        "_ecommerce",
        "_nonce",
        "_remarketing_id",
        "_script_host",
        "_send_pageview",
        "_statements",
    )

    def __init__(self, remarketing_id: str) -> None:
        id = remarketing_id.strip() if isinstance(remarketing_id, str) else ""
        if _REMARKETING_ID.fullmatch(id) is None:
            raise InvalidArgumentError(
                "The remarketing id must have four parts joined by dashes: site-list-form-hash."
            )
        self._remarketing_id: str = id
        self._script_host: str = DEFAULT_SCRIPT_HOST
        self._nonce: str | None = None
        #: The currency code, already encoded.
        self._currency: str | None = None
        self._send_pageview: bool = True
        self._ecommerce: bool = False
        #: Option name => its value, already encoded.
        self._config: dict[str, str] = {}
        #: JavaScript statements, in order.
        self._statements: list[str] = []

    @classmethod
    def from_settings(cls, settings: object) -> TrackingScript:
        """A script for the list whose remarketing settings are given.

            script = TrackingScript.from_settings(newsman.remarketing.get_settings(list_id=1000))

        :param settings: The answer of remarketing.getSettings
        :raises InvalidArgumentError: When the settings lack one of the four parts of the id
        """
        parts: list[str] = []
        for key in ("site_id", "list_id", "form_id", "control_list_hash"):
            value = settings.get(key) if isinstance(settings, Mapping) else None
            text = value if isinstance(value, str) else ""
            if _js.is_number(value):
                text = _js.number_text(value)
            if text == "":
                raise InvalidArgumentError(f"The remarketing settings have no {key}.")
            parts.append(text)

        return cls("-".join(parts))

    @property
    def remarketing_id(self) -> str:
        """The remarketing id the script reports to."""
        return self._remarketing_id

    def nonce(self, nonce: str | None) -> TrackingScript:
        """Sets the nonce of the page's Content Security Policy on the script element.

            script.nonce(request.csp_nonce)

        :param nonce: The nonce of this page view; None or empty for no nonce
        :raises InvalidArgumentError: When the nonce is not text
        """
        if nonce is not None and not isinstance(nonce, str):
            raise InvalidArgumentError("The nonce must be text.")
        self._nonce = nonce

        return self

    def script_host(self, url: str) -> TrackingScript:
        """Loads the tracking script from another host (a first-party proxy of t.newsmanapp.com).

            script.script_host("https://t.shop.example")

        :param url: The https address the script is loaded from, without a query string
        :raises InvalidArgumentError: When the address is not such a URL
        """
        if not isinstance(url, str) or _SCRIPT_HOST.fullmatch(url) is None:
            raise InvalidArgumentError(
                "The script host must be an https URL without a query string."
            )
        self._script_host = url.rstrip("/")

        return self

    def currency(self, code: str | None) -> TrackingScript:
        """Sets the currency of the prices on the page.

            script.currency("EUR")

        :param code: The currency code, for example "EUR"; None for no currency
        """
        self._currency = None if code is None else _json(code)

        return self

    def config(self, name: str, value: Any) -> TrackingScript:
        """Sets one option of the tracker (``_nzm_config``).

            script.config("no_tracking", 1)

        :param name: The name of the option: letters, digits and "_"
        :param value: Its value
        :raises InvalidArgumentError: When the name is not a name, or the value cannot be encoded
        """
        if not isinstance(name, str) or _OPTION_NAME.fullmatch(name) is None:
            raise InvalidArgumentError("The option name is not valid.")
        self._config[name] = _json(value)

        return self

    def without_pageview(self) -> TrackingScript:
        """Leaves out the page view the script sends at its end.

        For a script that only reports an action made on a page already tracked.

            script.without_pageview().add_to_cart({"id": "S-003", "quantity": 1})
        """
        self._send_pageview = False

        return self

    def identify(self, email: str, firstname: str = "", lastname: str = "") -> TrackingScript:
        """Tells the tracker who the visitor is, after a login or once the email is known.

            script.identify("john@example.org", "John", "Doe")

        :param email: The email address of the visitor
        :param firstname: The first name; left out when empty
        :param lastname: The last name; left out when empty
        """
        person: dict[str, Any] = {"email": email}
        if firstname is not None and firstname != "":
            person["first_name"] = firstname
        if lastname is not None and lastname != "":
            person["last_name"] = lastname
        self._statements.append(f"_nzm.identify({_json(person)});")

        return self

    def view_product(self, product: Mapping[str, Any]) -> TrackingScript:
        """A product page was viewed.

            script.view_product(
                {"id": "S-003", "name": "Elkton Jacket", "category": "Jackets", "price": "249"}
            )

        :param product: id, name, category, price, and optionally brand, variant
        :raises InvalidArgumentError: When the product has no id
        """
        statements = [
            _command("ec:addProduct", _checked(product)),
            _command("ec:setAction", "detail"),
        ]

        return self._ecommerce_event(statements)

    def view_list(self, products: Iterable[Mapping[str, Any]]) -> TrackingScript:
        """Products were shown in a list (category page, search results).

            script.view_list([
                {"id": "S-003", "name": "Elkton Jacket", "category": "Jackets", "position": 1},
                {"id": "S-004", "name": "Elkton Vest", "category": "Jackets", "position": 2},
            ])

        :param products: Each with id, name, category, and optionally list, position
        :raises InvalidArgumentError: When this is not a list of products, or one has no id
        """
        items = _list_of(products)
        if items is None:
            raise InvalidArgumentError("The products must be a list of products.")

        return self._ecommerce_event(
            [_command("ec:addImpression", _checked(product)) for product in items]
        )

    def add_to_cart(self, product: Mapping[str, Any]) -> TrackingScript:
        """A product was added to the cart.

            script.add_to_cart({"id": "S-003", "name": "Jacket", "price": "249", "quantity": 1})

        :param product: id, name, price, quantity, and optionally brand, category
        :raises InvalidArgumentError: When the product has no id
        """
        return self._ecommerce_event(
            [
                _command("ec:addProduct", _checked(product)),
                _command("ec:setAction", "add"),
                _command("send", "event", "UX", "click", "add to cart"),
            ]
        )

    def remove_from_cart(self, product: Mapping[str, Any]) -> TrackingScript:
        """A product was removed from the cart.

            script.remove_from_cart({"id": "S-003", "quantity": 1})

        :param product: id and quantity
        :raises InvalidArgumentError: When the product has no id
        """
        return self._ecommerce_event(
            [
                _command("ec:addProduct", _checked(product)),
                _command("ec:setAction", "remove"),
                _command("send", "event", "UX", "click", "remove from cart"),
            ]
        )

    def purchase(
        self, order: Mapping[str, Any], products: Iterable[Mapping[str, Any]]
    ) -> TrackingScript:
        """An order was placed. Print it once, on the page shown right after the purchase.

            script.purchase(
                {"id": "1042", "revenue": "89.97", "shipping": "15"},
                [{"id": 23, "name": "Shirt", "category": "Men", "price": "24.99", "quantity": 3}],
            )

        :param order: id and revenue, and optionally affiliation, tax, shipping
        :param products: Each with id, name, category, price, quantity
        :raises InvalidArgumentError: When the order has no id, there is no product, or a product
            has no id
        """
        id = order.get("id") if isinstance(order, Mapping) else None
        if not _is_id(id):
            raise InvalidArgumentError("The purchase needs the order id.")
        items = _list_of(products)
        if not items:
            raise InvalidArgumentError("The purchase needs at least one product.")
        statements = [_command("ec:addProduct", _checked(product)) for product in items]
        statements.append(_command("ec:setAction", "purchase", order))

        return self._ecommerce_event(statements)

    def track(self, event: str, properties: Mapping[str, Any] | None = None) -> TrackingScript:
        """Reports a custom event with its properties.

            script.track("wishlist_add", {"product": "S-003"})

        :param event: The name of the event
        :param properties: Its properties. Default: none.
        :raises InvalidArgumentError: When a value cannot be encoded
        """
        given = {} if properties is None else properties
        self._statements.append(f"_nzm.track({_json(event)}, {_json(given)});")

        return self

    def run(self, *command_arguments: Any) -> TrackingScript:
        """Adds any other tracker command: ``_nzm.run(...arguments)``.

            script.run("set", "page", "/search?q=jacket")

        :param command_arguments: The name of the command, then its arguments
        :raises InvalidArgumentError: When no name is given, or a value cannot be encoded
        """
        self._statements.append(_command(*command_arguments))

        return self

    def render_js(self) -> str:
        """The JavaScript alone, without the script element.

        For a page that prints scripts through its own mechanism.

            js = script.render_js()
        """
        lines = ["var _nzm = _nzm || []; var _nzm_config = _nzm_config || [];"]
        lines.extend(
            f"_nzm_config[{_json(name)}] = {value};" for name, value in self._config.items()
        )
        lines.append(_LOADER % (_json(self._script_host), _json(self._remarketing_id)))
        if self._ecommerce:
            lines.append('_nzm.run("require", "ec");')
        if self._currency is not None:
            lines.append(f'_nzm.run("set", "currencyCode", {self._currency});')
        lines.extend(self._statements)
        if self._send_pageview:
            lines.append('_nzm.run("send", "pageview");')

        return "\n".join(lines)

    def render(self) -> str:
        """The script element, ready to print before the closing body tag.

        html += script.render()
        """
        nonce = ""
        if self._nonce is not None and self._nonce != "":
            escaped = re.sub(r"""[&<>"']""", lambda found: _HTML[found.group()], self._nonce)
            nonce = f' nonce="{escaped}"'

        return f"<script{nonce}>\n{self.render_js()}\n</script>"

    def __str__(self) -> str:
        return self.render()

    def __repr__(self) -> str:
        return f"TrackingScript({self._remarketing_id!r})"

    def _ecommerce_event(self, statements: list[str]) -> TrackingScript:
        self._ecommerce = True
        self._statements.extend(statements)

        return self


def _command(*arguments: Any) -> str:
    if len(arguments) == 0:
        raise InvalidArgumentError("A tracker command needs at least its name.")

    return f"_nzm.run({', '.join(_json(argument) for argument in arguments)});"


def _is_id(value: object) -> bool:
    return (isinstance(value, str) and value != "") or _js.is_number(value)


def _checked(product: Any) -> Mapping[str, Any]:
    if not isinstance(product, Mapping) or not _is_id(product.get("id")):
        raise InvalidArgumentError("A product needs an id.")

    return product


def _list_of(products: object) -> list[Any] | None:
    """The products as a list; None when they are not a list of things."""
    if isinstance(products, (str, bytes, bytearray, Mapping)):
        return None
    if not isinstance(products, Iterable):
        return None

    return list(products)


def _json(value: Any) -> str:
    """JSON that is safe inside a script element and plain ASCII.

    The characters that could close the element or a string (< > & ' "), the line separators
    JavaScript treats as line breaks and everything outside ASCII are written as \\uXXXX. The
    result is, byte for byte, what the PHP and the Node.js SDK print.
    """
    if isinstance(value, NotGiven):
        raise InvalidArgumentError(
            "A value of the tracking script cannot be encoded: it is not data."
        )
    try:
        text = _encode(value, [])
    except (TypeError, ValueError, RecursionError) as error:
        raise InvalidArgumentError(
            f"A value of the tracking script cannot be encoded: {error}."
        ) from error

    return re.sub(r"[<>&']", lambda found: _IN_SCRIPT[found.group()], text)


def _encode(value: Any, parents: list[int]) -> str:
    """Compact JSON as JavaScript's JSON.stringify writes it."""
    if value is None or isinstance(value, NotGiven):
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, str):
        return _encode_text(value)
    if isinstance(value, int):
        return _js.number_text(value)
    if isinstance(value, float):
        return _js.number_text(value) if math.isfinite(value) else "null"

    if isinstance(value, Mapping):
        _enter(value, parents)
        pairs = [
            f"{_encode_text(_key(name))}:{_encode(item, parents)}"
            for name, item in value.items()
            if not isinstance(item, NotGiven)
        ]
        parents.pop()

        return "{" + ",".join(pairs) + "}"
    if isinstance(value, (list, tuple)):
        _enter(value, parents)
        items = [_encode(item, parents) for item in value]
        parents.pop()

        return "[" + ",".join(items) + "]"

    return _encode(_plain(value), parents)


def _enter(value: object, parents: list[int]) -> None:
    if id(value) in parents:
        raise ValueError("it contains itself")
    parents.append(id(value))


def _key(name: object) -> str:
    if isinstance(name, str):
        return name
    if name is None:
        return "null"
    if isinstance(name, bool):
        return "true" if name else "false"
    if isinstance(name, (int, float)):
        return _js.number_text(name)

    raise TypeError(f"a key of type {type(name).__name__} has no JSON form")


def _encode_text(text: str) -> str:
    # json.dumps writes everything outside ASCII as \uXXXX, as wanted. Escape pairs are read
    # left to right, so the quote that ends a string is never taken for an escaped one.
    return re.sub(r"\\(u007f|.)", _escape_pair, json.dumps(text), flags=re.DOTALL)


def _escape_pair(found: re.Match[str]) -> str:
    char = found.group(1)
    if char == '"':
        return "\\u0022"
    if char == "u007f":
        return "\x7f"  # JavaScript leaves this one as it is.

    return found.group()
