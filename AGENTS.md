# NewsMAN Python SDK - notes for AI agents

This file is for an AI agent that writes code with this SDK, runs its command line tool, or
changes the SDK itself. NewsMAN is an email, SMS and WhatsApp marketing service; the SDK calls
its API V2 (212 operations in 17 namespaces).

## The four ways in

| You want to                             | Use                                             |
| --------------------------------------- | ----------------------------------------------- |
| Write Python that calls NewsMAN         | `Newsman(token)` (below)                        |
| Look something up or run one call       | the `newsman` command (`python -m newsman`)     |
| Work as an agent with tools             | the MCP server: `newsman mcp`                   |
| Give tools to an agent you write        | `AgentTools(newsman)`                           |

## Find an operation before you write a call

Do not guess operation names or parameters. Look them up:

```sh
newsman list-methods subscriber             # the operations of a namespace
newsman list-methods --search=unsubscribe
newsman describe subscriber.saveSubscribe   # parameters, answer, errors; add --json
```

`describe` also prints notes on how the API behaves where NewsMAN's reference is silent
or wrong. Read them: they are the traps others already hit.

The same data is available in code: `operations.ids()`, `operations.param_types(id)`,
`operations.required_params(id)`, `operations.risk(id)`, `operations.python_name(id)` from
`newsman`, and `describe_operation(id)` (texts, examples, errors, notes) from
`newsman.reference`. The docstring of every generated method has the description, the
parameters, the answer and the error codes: `help(newsman.subscriber.save_subscribe)`.

The same reference as pages, one per namespace: `docs/reference/<namespace>.md`. The guide, one
page per subject (subscribers, messages, ecommerce, webhooks, OAuth, sync and async, data work,
testing...), is in `docs/guide/`. Both are in the source of the package, not in the installed
one.

## Calling the API from Python

```python
import os

from newsman import Newsman

newsman = Newsman(os.environ["NEWSMAN_API_TOKEN"])  # "<user id>-<api key>"

# Generated methods: newsman.<namespace>.<method>(parameters by their API names)
lists = newsman.list.all()
subscriber_id = newsman.subscriber.save_subscribe(
    list_id=list_id,
    email="john@example.org",
    firstname="John",
    lastname="Doe",
    ip="203.0.113.7",  # the address of the visitor who subscribed
    props={"city": "Cluj"},
)
sent = newsman.newsletter.all(list_id=list_id, status=5, limit=5)  # 5: sent

# The same call by the name of the API:
same_id = newsman.call(
    "subscriber.saveSubscribe", list_id=list_id, email="john@example.org", ip="203.0.113.7"
)
```

- **Names**: the API calls an operation `subscriber.saveSubscribe`; the Python method is
  `newsman.subscriber.save_subscribe()` (snake_case). `newsman.call()`, `newsman.paginate()`,
  the command line tool and the MCP tools take the API name. The namespace `import` is
  `newsman.import_`.
- **Parameters are keyword-only**, under the names of the API (`list_id`). A positional
  argument is a `TypeError`. `call()` and `paginate()` also take them as one dict.
- **`None` is sent, as null. A parameter that is left out is not sent.** `NOT_GIVEN` (exported)
  says "not sent" with a value.
- **Python 3.10 or above. No dependencies.**
- **Two clients**: `Newsman` is blocking. `AsyncNewsman` is for `async` code (it needs
  `pip install "newsman-sdk[async]"`): the same methods, awaited; `async for` over
  `paginate()`; `async with` or `await newsman.aclose()`. Every helper has an `Async...` twin
  (`AsyncTransactionalMailer`, `AsyncSubscriberImporter`, `AsyncOrderSync`, `AsyncOAuthClient`,
  `AsyncAgentTools`, `async_read_csv_rows()`, `async_save_csv_file()`). Do not use the blocking
  client inside `async def` code.
- Answers are plain dicts, lists and scalars, as NewsMAN returns them: read them with
  `answer["key"]`. The answers that were checked against the real API have types (`TypedDict`):
  `Subscriber`, `MailingList`, `Newsletter`, `ImportStatus`, `SendResult`, `Segment` from
  `newsman`, more in `newsman.types`.
- **Times are in seconds** (`timeout=30`, `retry_delay=0.5`). There are no settings per call:
  `newsman.with_options(timeout=5).list.all()` makes a copy of the client with other settings.
- A transactional send answers "queued", which is not "delivered". Ask
  `mailer.status(send_id, email)` (or `mailer.status_of(send_result)`) a moment later: it reads
  the history and gives a `SendStatus` (`state`: pending, sent, viewed, clicked, bounced,
  rejected, with `reason`).
- Every failure is an exception, a `NewsmanError`. `ApiError` carries `code` (NewsMAN's code),
  `operation` and `message`; subclasses: `AuthenticationError`, `AccessDeniedError`,
  `RateLimitError`, `MissingParameterError`, `UnknownOperationError`, `ServerError`. No HTTP
  answer at all is a `TransportError` (`timed_out`, `connection_failed`). A value the SDK
  refuses before any call is an `InvalidArgumentError` (also a `ValueError`).
- A client is thread-safe and cannot be pickled: make it in the process that uses it.

### Helpers worth knowing

| Job                                  | Use                                                                    |
| ------------------------------------ | ---------------------------------------------------------------------- |
| Read every page of a paged operation | `for item in newsman.paginate("subscriber.search", list_id=..., ...)`  |
| Import many subscribers              | `SubscriberImporter(newsman)`: `import_()`, `wait_until_done()`        |
| Send shop orders                     | `OrderSync(newsman)` with `create_order(...)`                          |
| Read a `download.*` CSV              | `read_csv_rows(url)`; to a file: `save_csv_file(url, path)`            |
| Send a transactional email           | `TransactionalMailer(newsman, list_id=...)`, `send({...})`             |
| Send an `email.message.EmailMessage` | `mailer.send_message(message)`                                         |
| Connect a customer account (OAuth)   | `OAuthClient(client_id, client_secret=..., redirect_uri=...)`          |
| Read the events NewsMAN posts to you | `webhook_events_from_form(request.POST)`; also `_from_body`, `_from_wsgi`, `_from_asgi` |
| Print the tracking script on a page  | `TrackingScript(remarketing_id)` (server side)                         |
| Stay under the rate limits           | `Newsman(token, rate_limiter=InMemoryRateLimiter())`                   |
| Use a proxy or another HTTP library  | the `transport` setting; `StdlibTransport`, `HttpxTransport` in `newsman.transport` |
| Give API tools to a model            | `AgentTools(newsman)`: `definitions()`, `call(name, arguments)`        |
| Test code without the network        | `MockApi` from `newsman.testing`                                       |

### Sending a transactional email

```python
from newsman import TransactionalMailer

mailer = TransactionalMailer(newsman, list_id=1000)  # account_id: optional
results = mailer.send(
    {
        "from": "news@example.org",  # or {"email": ..., "name": ...}
        "to": "anna@example.org",  # one or a list; {"email", "name", "params"} for merge values
        "subject": "Hello",
        "html": "<p>Hello</p>",  # and / or "text"; "attachments": [{"name", "content"}]
    }
)
# One result per recipient: [{"email", "status": "queued", "send_id"}]
status = mailer.status_of(results[0])  # status.state, status.reason
```

The keys of the message are snake_case: `reply_to`, `html_template`, `text_template`,
`template_engine`, `content_type`. The type `EmailData` lists them.

### Orders

```python
from decimal import Decimal

from newsman import OrderSync, create_order

order = create_order(
    order_no=1042,
    email="john@example.org",
    products=[{"id": "S-003", "quantity": 3, "price": Decimal("24.99")}],
    total=Decimal("74.97"),  # Decimal, int, float or text
    currency="EUR",
)
OrderSync(newsman).save_order(list_id, order)  # many: save_orders(list_id, orders)
```

### Bulk imports

```python
from newsman import SubscriberImporter

rows = [
    {"email": "ana@example.org", "firstname": "Ana", "city": "Cluj"},  # other keys: properties
    {"email": "ion@example.org"},
]
import_ids = SubscriberImporter(newsman).import_(list_id, rows, segments=None)
```

It sends the rows in as many `import.jsonl` calls as their size needs and returns the import
ids. NewsMAN imports in the background: `wait_until_done(import_ids)` waits for the end.

### The tracking script

```python
from newsman import TrackingScript

script = TrackingScript("1234-5678-000000000000000000000000-0123456789abcdef")
html = script.purchase(
    {"id": "1042", "revenue": "74.97"},
    [{"id": "S-003", "name": "Shirt", "price": "24.99", "quantity": 3}],
).render()  # the <script> element for the page shown right after the purchase
```

The remarketing id has four parts joined by dashes. Other events: `view_product()`,
`view_list()`, `add_to_cart()`, `remove_from_cart()`, `identify()`; `nonce()` for a page with
a Content Security Policy.

### Webhooks

```python
from newsman import webhook_events_from_body

body = 'newsman_events=[{"type":"unsub","data":{"email":"john@example.org"}}]'
for event in webhook_events_from_body(body, "application/x-www-form-urlencoded"):
    if event.should_stop_sending:  # unsubscribe, spam complaint, hard bounce
        print(event.type, event.email)
```

NewsMAN posts a form with one field, `newsman_events`, holding JSON; a JSON body is read too.
There are also `webhook_events_from_form()`, `webhook_events_from_wsgi()` and
`webhook_events_from_asgi()`. NewsMAN does not sign its calls: put a long random secret in the
URL and check it with `is_webhook_secret_valid(expected, given)`.

### Testing code that uses the SDK

```python
from newsman.testing import MockApi

api = MockApi()
newsman = api.client()  # a Newsman that talks to the mock, never to the network

api.reply([{"list_id": "1", "list_name": "Main", "list_type": "newsletter"}])  # the next answer
api.reply_error(123, "Invalid email address")  # then an API error (an ApiError is raised)
api.reply_csv("email\na@example.org\n")  # a CSV answer
api.fail(connection_failed=True)  # a network failure (a TransportError is raised)
api.always(lambda request: [])  # the answer to every call that finds the queue empty
```

Answers are handed out in the order they were queued, one per HTTP call (a paged read takes
one per page), and a queued answer nobody asked for goes to the NEXT call: check `api.queued`
(how many are left) is 0 when a step is done. `api.requests` holds every request,
`api.last_request` the last one, with `method`, `url`, `operation`, `headers`, `body`, `params`
and `timeout`, where `params` is what the server would read (for a GET every value is text:
`"1000"`, `"null"`). A call that finds the queue empty raises an `AssertionError`.
`api.async_client()` gives an `AsyncNewsman` on the same mock.

What to queue for the helpers: `SubscriberImporter.import_()` takes one answer per call, the
import id as text (`api.reply("imp-1")`); `OrderSync.save_order()` takes the purchase id as
text; `save_orders()` takes a dict, order number to `{"saved": True, "errors": []}`;
`TransactionalMailer.send()` takes a list with one `{"email", "send_id", "status"}` for every
recipient. `newsman describe <operation>` shows the answer of any operation.

## Traps

- **A required parameter that may be null**: `subscriber.saveSubscribe` needs `firstname`,
  `lastname` and `props` even when they are null. The SDK sends null for the ones you leave
  out (generated methods, `call()`, the command line tool and the agent tools all do).
- **Every API error is HTTP 400** with `{"err": true, "message": ..., "code": ...}`. Branch on
  the error class or on `error.code`, never on the HTTP status.
- **Subscriber IP**: an empty value and `127.0.0.1` are refused (code 122). When the person's
  address is not known, send `0.0.0.0`.
- **Test addresses**: addresses at `example.com` are refused (code 123). Use a domain you own.
- **Text that looks like JSON**: NewsMAN decodes top-level text values once (`"1e3"` would become
  `1000`, `"null"` would become empty). The SDK protects such values by default (the
  `text_protection` setting); do not add your own escaping.
- **Rate limits**: 1000 calls a minute per account; `import.*` 30 calls an hour together;
  `segment.all` 20 a minute; `subscriber.initSubscribe` 100 an hour. For many subscribers use
  `SubscriberImporter`, never a loop of `save_subscribe()`.
- **Imports and order batches run in the background.** The call returns an id; follow it with
  `newsman.import_.status(import_id=...)` or `importer.wait_until_done()`.
- **Paging differs per operation** (page from 0, page from 1, offset, cursor). Use
  `newsman.paginate(operation, ..., page_size=N)`: it sets the size parameter itself (a `limit`
  or `count` you pass is replaced) and stops at the first page that comes back shorter than the
  page size.
- **Subscriber status when reading** (`subscriber.search`, `list.getSubscribers`): required, one
  of `subscribed`, `unsubscribed`, `bounced`, `inactivated`. There is no "all", and a misspelt
  status is silently read as `subscribed`. To read a whole list, loop over the statuses.
- **Webhook events** are `{"type": ..., "data": {"email": ...}}` inside the form field
  `newsman_events`; build test payloads in that shape.
- **To see a request without sending it**: `newsman api <operation> ... --dry-run`, or in code a
  `MockApi` and its `last_request`.
- **GET and POST are chosen for you** from the API description. Do not build URLs by hand.
- **Never log or print the token.** The client and its settings keep it out of `print()`,
  `repr()` and the log lines.

## Safety: this acts on real people

`operations.risk(id)` gives the effect of an operation: `read`, `write`, `send` (NewsMAN
delivers email, SMS or WhatsApp messages) or `delete` (removes data, unsubscribes, anonymises,
cancels a send).

- Run a `send` or `delete` operation only when the user asked for exactly that action, on
  exactly that list. Never "to test".
- Prefer a dry run first: `newsman api <operation> ... --dry-run` prints the request and sends
  nothing.
- Never change the webhook of a list (`webhook.setListWebhook`) or the settings of an
  integration without being asked: a live shop may depend on them.

## The command line tool

```sh
newsman api subscriber.getByEmail --list_id=1000 --email=john@example.org
newsman api subscriber.search --list_id=1000 --keywords=example.org --status=subscribed --all --jsonl
newsman api subscriber.saveSubscribe --list_id=1000 --email=john@example.org --ip=203.0.113.10 \
    --props='{"city":"Cluj"}'
```

- The command is `newsman` in the environment the package is installed in; `python -m newsman`
  is the same tool, and `uvx --from newsman-sdk newsman` runs it with nothing installed.
- Parameters are `--name=value` with the API names. `--name:json=VALUE` passes exact JSON
  (`--firstname:json=null`), `--name:file=PATH` passes the content of a file, `--data=JSON` (or
  `--data=@file`, `--data=-`) passes all parameters as one object.
- The answer is JSON on the standard output. Add `--json` to get errors as JSON on the standard
  error: `{"error": {"type", "message", "exit_code", "code", "operation"}}`.
- The token comes from `--token`, then `--profile`, then `NEWSMAN_API_TOKEN` (or
  `NEWSMAN_USER_ID` with `NEWSMAN_API_KEY`), then the saved default profile (`newsman login`).
- `--read-only` (or `NEWSMAN_READ_ONLY=1`) refuses every operation that is not a read.
- `--dry-run` prints what would be sent and sends nothing. It needs no token and no `--yes`.
- A `send` or `delete` operation needs `--yes` when no person is at the keyboard. Do not add
  `--yes` on your own initiative.

Exit codes: 0 done, 1 unexpected failure, 2 wrong command line, 3 token missing or refused,
4 NewsMAN answered with an error, 5 rate limit, 6 NewsMAN not reachable, 7 refused (read-only
mode, or not confirmed).

The tool, its options, its exit codes and its profile file are the same as in the NewsMAN SDKs
for PHP and Node.js: what you know of one holds for the others.

## The MCP server

`newsman mcp` speaks the Model Context Protocol on the standard input and output, one JSON-RPC
message per line. Example client configuration:

```json
{
    "mcpServers": {
        "newsman": {
            "command": "uvx",
            "args": ["--from", "newsman-sdk", "newsman", "mcp"],
            "env": { "NEWSMAN_API_TOKEN": "<user id>-<api key>" }
        }
    }
}
```

An MCP client starts the server with an almost empty environment: a token exported in your
shell is not seen. Give it in `"env"` as above, or save a profile once with `newsman login`
(then no token is needed in the configuration).

Tools: `newsman_list_operations`, `newsman_describe_operation`, `newsman_read`, and
`newsman_write` only when the server is started with `--allow-writes`. `newsman_write` runs a
`send` or `delete` operation only with `"confirm": true`, and has `"dry_run": true`.
`--allow='subscriber.*'` narrows the operations offered; it may be repeated. A program can run
the same server on its own streams: `McpServer` from `newsman`.

## The same tools in Python

For an agent written in Python, with no MCP client in between:

```python
from newsman import AgentTools, ToolError

tools = AgentTools(newsman)  # allow_writes=True adds newsman_write; allow=["subscriber.*"]

definitions = tools.definitions()  # [{"name", "description", "input_schema"}] for the model

try:
    result = tools.call("newsman_read", {"operation": "list.all"})
except ToolError as error:
    result = f"Error: {error}"  # a refusal the model can read and correct
```

## Changing the SDK itself

- Python 3.10 is the floor: no syntax or standard-library feature newer than that.
- No runtime dependencies. Do not add one. httpx2 (or httpx, its older name) is optional, and
  only the async client and the httpx transports may import it.
- The logic of a helper is written once, for both clients. A change to a blocking class goes
  with the same change to its `Async...` twin, and a test for each.
- Do not edit `src/newsman/_generated/*`: it is made from the API description by
  `uv run tools/generate.py`. `src/newsman/_operation_notes.py` is kept by hand: add a note
  there only for behaviour you checked against the real API.
- Do not edit `docs/reference/*`: it is made by `uv run tools/generate_reference.py`.
- The examples of `README.md`, of this file and of `docs/guide/` are type-checked and run by
  `tests/unit/test_docs.py`. Mark a block that cannot run as "python no-run".
- Before finishing: `uv run tools/check.py` (generated files up to date, formatting, linter,
  types, unit tests). Every change in behaviour comes with a test in `tests/unit/`.
