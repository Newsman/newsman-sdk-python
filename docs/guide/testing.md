# Testing your code

Code that calls NewsMAN should be tested without the network. The package ships a stand-in for
the API: `MockApi` answers from a queue and records what was sent. Nothing leaves the computer.

```python
from newsman import Newsman
from newsman.testing import MockApi


# Your code. It receives the client, so a test can hand it another one.
def sign_up(newsman: Newsman, email: str):
    return newsman.subscriber.save_subscribe(list_id=1000, email=email, ip="0.0.0.0")


api = MockApi()
newsman = api.client()  # a Newsman that talks to the mock, never to the network

api.reply(98765)  # what the next call returns

assert sign_up(newsman, "john@example.org") == 98765

request = api.last_request
assert request.method == "POST"
assert request.operation == "subscriber.saveSubscribe"
assert request.params["email"] == "john@example.org"
assert api.queued == 0  # every prepared answer was used
```

`assert` is Python's own check: it raises an `AssertionError` when what follows is not true.
The example runs as it is (`python test_signup.py`); the same lines fit inside the tests of any
test runner (pytest, or the `unittest` that comes with Python).

`api.client()` gives a real `Newsman` client with a test token. Only its transport is replaced,
so everything else of the SDK runs as in production: the parameters are checked and encoded,
the answers decoded, the errors built, the calls retried. It takes the same settings as
`Newsman()`: `api.client(max_retries=0)`.

With pytest, a fixture (a function whose result pytest hands to the tests that name it) keeps
the two lines in one place:

```python
import pytest

from newsman.testing import MockApi


@pytest.fixture
def api() -> MockApi:
    return MockApi()


def test_counts_the_subscribers(api: MockApi) -> None:
    api.reply(3)

    assert api.client().list.count(list_id=1000) == 3
```

## Preparing answers

| Method                             | The next call...                                                |
| ---------------------------------- | --------------------------------------------------------------- |
| `reply(result)`                    | returns `result`                                                |
| `reply_error(code, message)`       | raises the error NewsMAN's error code maps to                   |
| `fail()`                           | raises a `TransportError` (no answer arrived)                   |
| `reply_csv(text)`                  | returns this CSV text (for the `..._csv` methods and `call_csv`) |
| `reply_raw(status, body, headers)` | gets this exact HTTP response                                   |
| `reply_with(function)`             | returns what the function works out from the request            |

`always(function)` is not queued: its function answers every call that finds the queue empty.

Each method returns the mock itself, so they can be chained: `api.reply([]).reply(3)`.

- Answers are handed out in the order they were queued, one per HTTP call. A paged read takes
  one per page, and a call that is retried takes one per try.
- An answer nobody asked for stays in the queue and goes to the NEXT call. `api.queued` says how
  many are left: check it is 0 when a step is done.
- A call that finds the queue empty, with no `always()` function set, raises an
  `AssertionError` whose message says "MockApi has no queued response left". It is the error a
  failed `assert` raises, so the test fails and names the request. A test cannot reach the
  network by accident.

`always()` suits code that makes many calls in an order the test does not care about:

```python
from newsman.testing import MockApi

api = MockApi()
api.always(lambda request: 42 if request.operation == "list.count" else [])

newsman = api.client()

assert newsman.list.count(list_id=1000) == 42
assert newsman.list.all() == []
```

## What was sent

`api.requests` holds every request, oldest first; `api.last_request` is the last one (`None`
when nothing was sent). A request has:

| Field       | What it holds                                                      |
| ----------- | ------------------------------------------------------------------ |
| `method`    | `"GET"` or `"POST"`                                                |
| `url`       | the whole URL, with the query string of a GET                      |
| `operation` | the operation id worked out from the URL, for example `"list.all"` |
| `headers`   | header name in lower case => value                                 |
| `body`      | the JSON text of a POST; `None` for a GET                          |
| `params`    | the parameters as the server would read them                       |
| `timeout`   | the seconds the call was given                                     |

Three things to know about `params`:

- For a POST it is the decoded JSON body, so a number is a number. For a GET it is the query
  string, where every value is text: `"1000"`, not `1000`, and `"null"` for a `None`.
- Parameters NewsMAN requires but accepts empty are there as `None` even when your code left
  them out (`firstname`, `lastname` and `props` of `subscriber.saveSubscribe`).
- A text that looks like a number, `true`, `false` or `null` shows inside double quotes: the
  first name `1e3` is recorded as `"1e3"` with the quotes in the text. That is the text
  protection of the SDK at work; see [Configuration](configuration.md).

```python
from newsman.testing import MockApi

api = MockApi()
newsman = api.client()

api.reply(3)
newsman.list.count(list_id=1000)

assert api.last_request.method == "GET"
assert api.last_request.url == "https://api.newsman.app/v2/list/count?list_id=1000"
assert api.last_request.params == {"list_id": "1000"}
assert api.last_request.headers["authorization"] == "Bearer 1-testkey"  # the test token
```

## Failures

```python
import pytest

from newsman import RateLimitError, TransportError
from newsman.testing import MockApi

api = MockApi()
newsman = api.client(max_retries=0)

api.reply_error(15, "Too many requests")
with pytest.raises(RateLimitError):
    newsman.list.all()

api.fail()
with pytest.raises(TransportError):
    newsman.list.all()
```

`pytest.raises()` passes when the lines inside raise that error, and fails when they do not.

`reply_error()` answers the way NewsMAN does: HTTP 400 with the code and the message. The SDK
then raises the same error class as in production (see [Errors](errors.md)).

`fail()` says what kind of failure it was, which decides whether a write is tried again:

- `fail()`: the connection broke after the request left. A read is retried, a write is not.
- `fail(connection_failed=True)`: the connection was never made, nothing was sent. Reads and
  writes are both retried.
- `fail(timed_out=True)`: the call ran out of time. A read is retried, a write is not.

By default a read that got no answer or the internal error of NewsMAN (code 500) is retried
twice, and each retry takes one more queued answer. An error NewsMAN answers with - a rate limit
included - is not retried. In tests either queue the answers of the retries too, or switch
retries off with `api.client(max_retries=0)`.

```python
from newsman.testing import MockApi

api = MockApi()
newsman = api.client()

api.fail().fail().reply([{"list_id": "1", "list_name": "Main", "list_type": "newsletter"}])

lists = newsman.list.all()  # two failures, then the answer

assert len(lists) == 1
assert len(api.requests) == 3
```

The client of `api.client()` does not wait between retries, so such a test is fast.

## Paged reads

`paginate()` makes one call per page: queue one answer per page. The loop ends at the first page
shorter than the page size.

```python
from newsman.testing import MockApi

api = MockApi()
newsman = api.client()

api.reply([{"email": "a@example.org"}, {"email": "b@example.org"}])  # a full page
api.reply([{"email": "c@example.org"}])  # a shorter one: the last

emails = [
    subscriber["email"]
    for subscriber in newsman.paginate(
        "subscriber.search", list_id=1000, keywords="", status="subscribed", page_size=2
    )
]

assert emails == ["a@example.org", "b@example.org", "c@example.org"]
assert len(api.requests) == 2
```

## Async code

`api.async_client()` gives an `AsyncNewsman` on the same mock: the same queue, the same record
of requests.

```python
import asyncio

from newsman.testing import MockApi


async def main() -> None:
    api = MockApi()
    api.reply(3)

    async with api.async_client() as newsman:
        assert await newsman.list.count(list_id=1000) == 3

    assert api.last_request.operation == "list.count"


asyncio.run(main())
```

## A client you build yourself

When your code makes its own client, give it the mock as its transport:

```python
from newsman import Newsman
from newsman.testing import MockApi

api = MockApi()
newsman = Newsman("1-testkey", transport=api, max_retries=0)
```

Such a client waits between retries as in production (half a second, then a second). Switch the
retries off as above, or set `retry_delay=0`. For an `AsyncNewsman`, pass
`transport=api.async_transport`.

A client takes its transport when it is made, so pass the mock in, as above. Code that makes
its client deep inside, where a test cannot reach, is easier to test once it takes the client
as an argument.

## A dry run on the command line

The command line tool can show a request without sending it:

```sh
newsman api subscriber.getByEmail --list_id=1000 --email=john@example.org --dry-run
```

It prints the request the SDK would send (HTTP method, URL, body) and sends nothing. It is a
quick way to see what a call looks like. See [The command line tool](cli.md).

Next: [Sync and async](sync-and-async.md)
