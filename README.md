# NewsMAN SDK for Python

A Python library for the [NewsMAN API V2](https://api.newsman.app/docs/en): email, SMS and
WhatsApp marketing - lists, subscribers, segments, newsletters, transactional messages,
imports, ecommerce remarketing and webhooks.

- One method per API operation (212 of them), with type hints: the editor completes the names
  and shows the parameters, the answer and the error codes of each.
- Two clients: `Newsman` for ordinary (blocking) code and `AsyncNewsman` for `async` code.
- No dependencies. The blocking client uses only what comes with Python; the async client
  needs httpx2 or httpx.
- Helpers for the larger jobs: bulk imports, exports, order history, transactional email,
  webhooks, OAuth.
- A command line tool (`newsman`) and an MCP server for AI agents.
- Python 3.10 to 3.15.

## Install

```sh
pip install newsman-sdk
```

With the async client:

```sh
pip install "newsman-sdk[async]"
```

Install it inside a virtual environment (a folder with the packages of one project, made with
`python3 -m venv .venv`). The package is named `newsman-sdk`; in code it is imported as
`newsman`.

## First call

The token is on the NewsMAN account page, under API: the user id and the API key joined by a
dash.

```python
import os

from newsman import Newsman

newsman = Newsman(os.environ["NEWSMAN_API_TOKEN"])

lists = newsman.list.all()

newsman.subscriber.save_subscribe(
    list_id=lists[0]["list_id"],
    email="ana@example.org",
    firstname="Ana",
    ip="0.0.0.0",
)
```

Every call is `newsman.<namespace>.<method>(parameters by name)`. The method names are in
Python's spelling (`subscriber.saveSubscribe` is `save_subscribe()`), and the parameters have
the names of the NewsMAN documentation. An operation can also be called by its id:

```python
count = newsman.call("list.count", list_id=1000)
```

## What is in it

### Paged operations

```python
for subscriber in newsman.paginate(
    "subscriber.search", list_id=1000, keywords="", status="subscribed"
):
    print(subscriber["email"])
```

### Errors

Every failure is an exception, and each kind has a class.

```python
from newsman import ApiError, RateLimitError, TransportError

try:
    newsman.subscriber.get_by_email(list_id=1000, email="nobody@example.org")
except RateLimitError:
    pass  # too many calls: try again in a minute
except ApiError as error:
    print(error.code, error.message, error.operation)
except TransportError:
    pass  # no answer: network, DNS, timeout
```

### Settings

```python
import logging

from newsman import Newsman

newsman = Newsman(
    token,
    timeout=10,  # seconds for one HTTP call (default 30)
    max_retries=2,  # safe calls are tried again (default 2)
    user_agent_suffix="MyShop/2.1",
    logger=logging.getLogger("myshop.newsman"),
)
```

### Async

The same calls with `await`, for FastAPI, Starlette and other async code.

```python
import asyncio

from newsman import AsyncNewsman


async def main() -> None:
    async with AsyncNewsman(token) as newsman:
        lists = await newsman.list.all()
        print(len(lists))


asyncio.run(main())
```

Every helper below has an `Async...` twin.

### Transactional email

```python
from newsman import TransactionalMailer

mailer = TransactionalMailer(newsman, list_id=1000)

results = mailer.send(
    {
        "from": {"email": "shop@example.org", "name": "My Shop"},
        "to": "john@example.org",
        "subject": "Your order",
        "html": "<p>Thank you for your order.</p>",
    }
)

status = mailer.status_of(results[0])  # later: sent, viewed, bounced, rejected...
```

A message built with Python's own `email.message.EmailMessage` is sent as it is with
`mailer.send_message(message)`.

### Many subscribers at once

```python
from newsman import SubscriberImporter

rows = [
    {"email": "john@example.org", "firstname": "John", "city": "Cluj"},
    {"email": "ana@example.org", "firstname": "Ana", "city": "Iasi"},
]

importer = SubscriberImporter(newsman)
import_ids = importer.import_(1000, rows)  # a list, a generator, a database cursor
statuses = importer.wait_until_done(import_ids)
```

### Exports

```python
from newsman import read_csv_rows

url = newsman.download.subscribed(list_id=1000)

for row in read_csv_rows(url):  # row by row, never the whole file in memory
    print(row["email"])
```

### Orders

```python
from decimal import Decimal

from newsman import OrderSync, create_order

order = create_order(
    order_no=1042,
    email="john@example.org",
    products=[{"id": "S-003", "quantity": 3, "price": Decimal("24.99")}],
    total=Decimal("74.97"),
    currency="EUR",
)

OrderSync(newsman).save_order(1000, order)
```

### Webhooks

```python
from newsman import webhook_events_from_form

form = {"newsman_events": '[{"type": "unsub", "data": {"email": "mary@example.org"}}]'}

for event in webhook_events_from_form(form):  # request.POST in Django, request.form in Flask
    if event.should_stop_sending:
        print("stop writing to", event.email)
```

### Tests of your own code

```python
from newsman.testing import MockApi

api = MockApi()
api.reply([{"list_id": "1", "list_name": "Main", "list_type": "newsletter"}])

lists = api.client().list.all()

assert api.last_request.operation == "list.all"
```

## Command line tool

The package installs a `newsman` command (the same commands, options and exit codes as the
tools of the NewsMAN SDKs for PHP and Node.js, and the same profile file, so a login made with
one works in the others):

```sh
newsman help
newsman login                      # checks a token and saves it as a profile on this computer
newsman lists
newsman list-methods subscriber    # the operations of a namespace
newsman describe subscriber.saveSubscribe
newsman api subscriber.getByEmail --list_id=1000 --email=john@example.org
newsman api subscriber.search --list_id=1000 --keywords= --status=subscribed --all --jsonl
newsman import 1000 subscribers.csv --wait
```

It reads the token from `NEWSMAN_API_TOKEN` or from a saved profile. `--read-only` refuses
every change, `--dry-run` shows the request and sends nothing, and an operation that sends
messages or deletes asks first (or needs `--yes`). The exit code says how a command ended:
0 done, 1 unexpected failure, 2 wrong command line, 3 token missing or refused, 4 NewsMAN
answered with an error, 5 rate limit, 6 NewsMAN not reachable, 7 refused.

## AI agents

`newsman mcp` is an MCP server: an AI application starts it and gets four tools (list the
operations, describe one, read, write), read-only unless you allow more. To start it without
installing anything first:

```sh
uvx --from newsman-sdk newsman mcp
```

`AgentTools` gives the same four tools to an agent written in Python, and
[AGENTS.md](https://github.com/Newsman/newsman-sdk-python/blob/main/AGENTS.md) has the notes for agents that write code against the SDK.

## Documentation

- [The guide](https://github.com/Newsman/newsman-sdk-python/blob/main/docs/README.md): subscribers, messages, ecommerce, webhooks, OAuth, sync and
  async, data work, the command line tool, AI agents, testing.
- [The reference](https://github.com/Newsman/newsman-sdk-python/blob/main/docs/reference/README.md): one page per API namespace, every operation with
  its call, parameters, answer and errors.
- [Notes for AI agents](https://github.com/Newsman/newsman-sdk-python/blob/main/AGENTS.md) that write code against the SDK.

## Framework packages

These have packages of their own, in
[newsman-bridges-python](https://github.com/Newsman/newsman-bridges-python):

- Django: `newsman-bridge-django`
- Flask: `newsman-bridge-flask`
- FastAPI: `newsman-bridge-fastapi`
- Celery: `newsman-bridge-celery`
- Litestar: `newsman-bridge-litestar`
- Airflow: `newsman-bridge-airflow`
- Saleor: `newsman-bridge-saleor`
- Odoo: [newsman-bridge-odoo](https://github.com/Newsman/newsman-bridge-odoo)
- Frappe / ERPNext: [newsman-bridge-frappe](https://github.com/Newsman/newsman-bridge-frappe)

## Python versions

Python 3.10, 3.11, 3.12, 3.13, 3.14 and 3.15. The tests of the SDK run on every one of them.

## Versions

The package follows [Semantic Versioning](https://semver.org). What counts as its public
interface: everything exported from `newsman` and from its modules whose name does not start
with an underscore; the commands, options and exit codes of the `newsman` tool; the names and
inputs of the MCP tools. The first release is 1.0.0; the [changelog](https://github.com/Newsman/newsman-sdk-python/blob/main/CHANGELOG.md) says what
each version changes.

The methods under `newsman.<namespace>` are generated from NewsMAN's API description. When
NewsMAN adds an optional parameter, a method gets a new keyword argument; when it adds an
operation, a method appears.

Security: see [SECURITY.md](https://github.com/Newsman/newsman-sdk-python/blob/main/SECURITY.md).

## License

MIT
