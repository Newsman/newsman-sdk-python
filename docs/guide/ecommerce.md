# Ecommerce: orders and the tracking script

NewsMAN Remarketing needs two things from a shop: the orders, and what visitors do on the
site. The orders are sent from the server; the visits are reported by a script in the page.

The examples use `newsman`, a client, and `list_id`: see [Getting started](getting-started.md).
Here `list_id` is the list linked to the website in NewsMAN.

## Orders

```python
from datetime import datetime
from decimal import Decimal

from newsman import OrderSync, create_order

order = create_order(
    order_no=1042,
    email="john@example.org",
    firstname="John",
    lastname="Doe",
    phone="40700000000",
    products=[
        {"id": 23, "quantity": 3, "price": Decimal("24.99"), "variation_code": "ZX-90"},
        {"id": "sku-2", "quantity": 1, "price": 10},
    ],
    shipping=15,
    discount=5,
    discount_code="SAVE5",
    status="processing",
    created_at=datetime.now(),
    total=Decimal("94.97"),
    currency="EUR",
)

sync = OrderSync(newsman)
purchase_id = sync.save_order(list_id, order)  # one order, when it is placed
```

`create_order()` checks the order and fills in what NewsMAN expects to be there. It makes no
API call; the result is a plain dict. The fields are given by name, or all in one dict:
`create_order({"order_no": 1042, ...})`.

- Required: `order_no` (a text, or a whole number above 0), `email`, `total` with `currency`,
  and at least one product. Without them it raises an `InvalidArgumentError`.
- A product has `id`, `quantity`, `price` (the sale price of one unit) and, when it has one,
  `variation_code`.
- `total` is what the buyer pays in the end: after discounts and with shipping.
- An amount (`price`, `total`, `shipping`, `discount`, `fees`) takes a `Decimal`, a whole
  number, a float or a text. `Decimal` is the type Python has for money, the one a database
  hands over for a price column: it is sent with its own digits, never through a float, so
  `Decimal("94.97")` arrives as 94.97 and not as 94.96999.
- `created_at` takes a `datetime`, a `date` or a text. A text ("YYYY-MM-DD HH:MM:SS") is sent as
  it is. A `datetime` is sent in that form too, from its own fields: a value that carries a
  time zone is not converted to another one, and the offset is not sent. A `date` is sent as
  midnight of that day.
- `shipping` and `fees` are 0 when left out. The optional ones are `firstname`, `lastname`,
  `phone`, `status`, `created_at`, `discount`, `discount_code` and `rebates`.

`save_order()` answers with the NewsMAN id of the saved purchase, with `"already_saved"` when
the same order was received in the last hour, or with `False` when it could not be queued.

### Many orders

For the order history of a shop, send any number of orders. The SDK groups them into calls and
NewsMAN saves them in the background:

```python
from collections.abc import Iterator

from newsman import Order, OrderSync, create_order


def shop_orders() -> Iterator[Order]:
    # Read the orders of your shop here, a page at a time, and hand over one at a time.
    yield create_order(
        order_no=1042,
        email="john@example.org",
        products=[{"id": 23, "quantity": 3, "price": "24.99"}],
        total="74.97",
        currency="EUR",
    )


sync = OrderSync(newsman)
results = sync.save_orders(list_id, shop_orders())

for order_no, result in results.items():
    if not result["saved"]:
        print(order_no, result["errors"])
```

- The orders can be a list, or anything a `for` loop can read. Above it is a generator: a
  function written with `yield` that hands over one value at each `yield`, and is asked for the
  next one only when it is needed. This way a long history is never all in memory.
- An order is the result of `create_order()`, a plain dict in the same shape, or an object of
  yours with a `to_dict()` method that gives one.
- The answer has one entry per order, keyed by the order number: a dict with `saved` and
  `errors`. NewsMAN leaves out an order whose order number it does not accept.
- One call carries 1000 orders. `OrderSync(newsman, orders_per_call=5000)` changes that; 5000
  is the most NewsMAN accepts.
- NewsMAN takes 30 of these calls a minute (together with `remarketing.saveOrdersFromXML`). For
  a very long history, give the client a rate limiter (see
  [Rate limits](configuration.md#rate-limits)) so the calls are paced instead of refused.
- When a call fails, the error is raised, and the orders of the earlier calls are already
  queued.
- A list that has no remarketing is refused (error 1508).
- For another timeout, give it a copy of the client: `OrderSync(newsman.with_options(timeout=120))`.
- In async code, `AsyncOrderSync` does the same with an `AsyncNewsman`, and also reads the
  orders from an async generator.

A first load of several years of orders is in [Data work](data-work.md).

For Saleor, Odoo and other platforms there are packages of their own: see "Framework packages"
in the [documentation index](../README.md).

## Order status

When the status of an order changes in the shop:

```python
newsman.remarketing.set_purchase_status(list_id=list_id, order_id="1042", status="completed")
```

The status is the shop platform's own word for it (pending, processing, on-hold, completed,
canceled...). `order_id` is a text. With `email`, the cart of that customer is cleared as well.
When NewsMAN does not have the order yet, it tries again in the background.

## The tracking script

`TrackingScript` writes the script element that reports what a visitor does, for pages whose
HTML is made on the server (Django, Flask, FastAPI with templates).

It needs the remarketing id of the list: four parts joined by dashes, "site-list-form-hash",
from the NewsMAN account (Settings > Remarketing). It is not a secret: it is printed in the
page.

```python
from newsman import TrackingScript

csp_nonce = "bm9uY2U"  # the value your server made for this page

settings = newsman.remarketing.get_settings(list_id=list_id)
script = TrackingScript.from_settings(settings).currency("EUR")

# When the site has a Content Security Policy:
script.nonce(csp_nonce)

# On a product page:
script.view_product({"id": "S-003", "name": "Elkton Jacket", "category": "Jackets", "price": "249"})

# Once the visitor is known (logged in, or gave an email):
script.identify("john@example.org", "John", "Doe")

html = script.render()  # a <script> element, to print before </body>
```

`remarketing.getSettings` is an API call: read the remarketing id once
(`script.remarketing_id`), keep it in your configuration, and build the script from it on
every page:

```python
from newsman import TrackingScript

remarketing_id = "12345-1000-000000000000000000000000-abcdef"  # from your configuration

script = TrackingScript(remarketing_id).currency("EUR")
page = f"<!doctype html><html><body><h1>Welcome</h1>{script.render()}</body></html>"
```

`render()` gives HTML as text. A template engine that escapes what it prints (Django, Jinja2)
would show it as text in the page: mark it as safe there (`mark_safe` in Django, the `safe`
filter in Jinja2). The values you gave the script are already encoded.

| Page or action           | Method                                   |
| ------------------------ | ---------------------------------------- |
| Any page                 | nothing more: a page view is always sent |
| Category, search results | `view_list(products)`                    |
| Product page             | `view_product(product)`                  |
| Add to cart              | `add_to_cart(product)`                   |
| Remove from cart         | `remove_from_cart(product)`              |
| Order placed             | `purchase(order, products)`, once        |
| Anything else            | `track(event, properties)`, `run(...)`   |

- Every method returns the script, so the calls can be chained. The events are printed in the
  order of the calls.
- A product is a dict with an `id` and what the event needs: `name`, `category`, `price`,
  `quantity`, and optionally `brand`, `variant`, `list`, `position`. A product without an id
  raises an `InvalidArgumentError`.
- `purchase()` takes the order (`id` and `revenue`, and optionally `affiliation`, `tax`,
  `shipping`) and its products. Print it once, on the page shown right after the purchase.
- A price may be a `Decimal`, and a value may be a `date` or a `datetime`.
- Names, search terms and product titles can be passed as they are: every value is encoded so
  it cannot close the script element or break out of a string.
- `render_js()` gives the JavaScript without the `<script>` element, for a page that prints
  scripts through its own mechanism. `str(script)` is the same as `render()`.
- `without_pageview()` leaves out the page view, for a script that only reports an action made
  on a page already tracked.
- `script_host(url)` loads NewsMAN's script from another host (your own proxy of
  `t.newsmanapp.com`), and `config(name, value)` sets one option of the tracker.

```python
from decimal import Decimal

from newsman import TrackingScript

script = (
    TrackingScript("12345-1000-000000000000000000000000-abcdef")
    .currency("EUR")
    .purchase(
        {"id": "1042", "revenue": Decimal("94.97"), "shipping": "15"},
        [
            {
                "id": "23",
                "name": "Elkton Jacket",
                "category": "Jackets",
                "price": "24.99",
                "quantity": 3,
            },
            {
                "id": "sku-2",
                "name": "Wool Socks",
                "category": "Socks",
                "price": "10",
                "quantity": 1,
            },
        ],
    )
)
```

How NewsMAN's script behaves in a browser:

- It reports nothing from an address whose host name has no dot, such as
  `http://localhost:8000`. To see the tracking work on your own computer, open the site as
  `http://shop.localhost:8000`: Chrome and Firefox send any name ending in `.localhost` to your
  own computer. Elsewhere the site needs HTTPS, which the cookie of the script asks for.
- It drops a purchase from a visitor it does not know yet. So call `identify()` before
  `purchase()` whenever the page knows the buyer.

The SDK has no helper for pages that change in the browser without a reload (React, Vue): that
code is JavaScript, and the NewsMAN SDK for Node.js has it.

### Send the order from the server too

`purchase()` reports the order from the browser of the visitor, where a blocked script or a
failed request can lose it. `save_order()` from the server does not depend on the browser, so
send the order that way too.

Next: [Webhooks](webhooks.md)
