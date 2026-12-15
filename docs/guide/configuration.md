# Configuration

The settings of a client are given by name when it is made, after the token. Only the token is
needed; every setting has a default.

```python
import os

from newsman import Newsman

newsman = Newsman(
    os.environ["NEWSMAN_API_TOKEN"],
    timeout=15,
    max_retries=3,
    user_agent_suffix="my-app/2.1",
)

print(newsman.config.timeout)  # 15.0
```

`os.environ["NEWSMAN_API_TOKEN"]` reads the token from an environment variable: a named value
the operating system hands to the program when it starts.

The token can also be given in two parts, as `user_id` and `api_key`:

```python
import os

from newsman import Newsman

newsman = Newsman(
    user_id=os.environ["NEWSMAN_USER_ID"],
    api_key=os.environ["NEWSMAN_API_KEY"],
    timeout=15,
)
```

| Setting              | Default                       | What it does                                            |
| -------------------- | ----------------------------- | ------------------------------------------------------- |
| `endpoint`           | `https://api.newsman.app/v2/` | The API base URL (below).                               |
| `timeout`            | 30                            | The longest one HTTP call may take.                     |
| `max_retries`        | 2                             | How many times a failed call is tried again. 0: never.  |
| `retry_delay`        | 0.5                           | The wait before the first retry; it doubles after each. |
| `wait_on_rate_limit` | False                         | On the account-wide rate limit, wait and try once more. |
| `rate_limiter`       | none                          | Stay under the rate limits on your side (below).        |
| `text_protection`    | True                          | Keep text values that look like JSON as text (below).   |
| `user_agent_suffix`  | none                          | Adds the name of your application to the User-Agent.    |
| `transport`          | Python's own HTTP client      | The object that makes the HTTP calls (below).           |
| `logger`             | `logging.getLogger("newsman")` | Receives a line about every call, retry and failure.   |

All times are in seconds, as everywhere in Python: 30 is 30 seconds, 0.5 is half a second.

The client checks the settings when it is made and raises an `InvalidArgumentError` for a value
it cannot use (a timeout of zero, a negative number of retries, an endpoint that is not https).

`newsman.config` holds the checked settings. It is read-only: to change a setting, make a new
client, or a copy with `with_options()`. The token is not shown when it is printed.

`AsyncNewsman` takes the same settings; see [Sync and async](sync-and-async.md).

## Settings for some calls

`with_options()` gives a copy of the client with other settings. The copy is cheap: it uses the
same connection and the same rate limiter as the client it was made from.

```python
count = newsman.with_options(timeout=5).list.count(list_id=1000)

# Or keep the copy, for a part of the program that must not wait long:
quick = newsman.with_options(timeout=5, max_retries=0)
lists = quick.list.all()
```

It takes `timeout`, `max_retries`, `retry_delay`, `wait_on_rate_limit` and `text_protection`.
The account, the endpoint and the transport belong to the client and cannot be changed this
way.

The methods themselves take the parameters of the API only. There is no extra argument for
settings.

## Timeout

The time covers one HTTP call, from sending the request to reading the whole answer: 30 seconds
unless you say otherwise. A call that is tried again gets the full time again.

A call that runs out of time fails with a `TransportError` whose `timed_out` is true.

## Retries

A call is tried again only when doing so cannot repeat an action:

- an operation that **reads** (one NewsMAN documents as GET) is retried after a network failure,
  a timeout, the internal error of NewsMAN (code 500) or an HTTP answer of 500 and above that is
  not a NewsMAN error;
- an operation that **writes** is retried only when the connection could not be made at all (the
  host was not found or refused the connection), so NewsMAN cannot have received it.

Any other error NewsMAN answers with (a wrong parameter, a missing subscriber) is never retried.

The wait before the first retry is `retry_delay`; it doubles with each retry, and up to a
quarter is added by chance, so that many clients do not all come back in the same instant.

## Rate limits

NewsMAN allows 1000 calls a minute per account, and less for a few operations (`import.*`: 30
an hour together; `segment.all`: 20 a minute; `subscriber.initSubscribe`: 100 an hour;
`remarketing.saveOrders` and `remarketing.saveOrdersFromXML`: 30 a minute together). Past a
limit the call fails with a `RateLimitError`. Such a call is not retried.

With `wait_on_rate_limit=True` the client waits about a minute when the account-wide limit is
hit, then tries once more. It is meant for scripts and background jobs, not for code that
answers a web request. The limit of one operation is never waited for.

For a long-running job, let the SDK pace the calls so the limit is never reached:

```python
import os

from newsman import InMemoryRateLimiter, Newsman

newsman = Newsman(os.environ["NEWSMAN_API_TOKEN"], rate_limiter=InMemoryRateLimiter())
```

The limiter knows the limits above and waits before a call that would pass one of them. It can
be shared by several clients and by all the threads of a program. Its settings:

- `share` (default 1): the part of every limit this process may use. The limiter counts the
  calls of the current process only. A process is one running copy of your program; a web
  server often runs several (the "workers" of gunicorn or uWSGI), and so does a task queue. When
  several share the account, give each a share: `InMemoryRateLimiter(share=0.25)` uses a quarter
  of every limit.
- `max_wait` (default 120, two minutes): the longest it waits before one call. When the wait
  would be longer, the call fails with a `RateLimitError` whose `is_client_side` is true, and
  nothing is sent. The hourly limit of `import.*` can ask for such a wait.

For a limit shared through Redis or a database, write a limiter of your own. It is an object
with one method, `acquire(operation)`, called before every HTTP call, retries included. It
returns when the call may go, and may wait first.

```python
import os

from newsman import Newsman, operations


class SharedLimiter:
    def acquire(self, operation: str) -> None:
        limit = operations.rate_limit(operation)  # bucket, calls, seconds; or None
        if limit is None:
            return
        # Ask the shared store here, and wait until the call fits the limit.


newsman = Newsman(os.environ["NEWSMAN_API_TOKEN"], rate_limiter=SharedLimiter())
```

`operations.rate_limit(operation)` gives the limit a call counts against. Operations that share
a limit have the same `bucket`. It gives `None` for the few operations that count against none.
The async client calls `await limiter.acquire_async(operation)` in place of `acquire()`. The
arithmetic of the built-in limiter is available as `SlidingWindow`, for a limiter that keeps
its counts somewhere else.

## Logging

The SDK writes to Python's own `logging`, under the name `newsman`. Nothing is shown until your
program sets logging up, as it does for any other library:

```python
import logging

logging.basicConfig(level=logging.INFO)  # your program's own set-up
logging.getLogger("newsman").setLevel(logging.DEBUG)  # every call of the SDK, too
```

To send the lines somewhere else, give the client a logger of yours:

```python
import logging
import os

from newsman import Newsman

newsman = Newsman(os.environ["NEWSMAN_API_TOKEN"], logger=logging.getLogger("shop.newsman"))
```

| Level     | When                                                           |
| --------- | -------------------------------------------------------------- |
| `DEBUG`   | A call succeeded.                                              |
| `INFO`    | A call is about to be tried again.                             |
| `WARNING` | NewsMAN answered with an error.                                |
| `ERROR`   | No answer arrived, or the answer is not one the API documents. |

Each line carries a dict, as the attribute `newsman` of the log record, for handlers that write
structured logs. It holds the operation, and where known the HTTP method (`http_method`), the
HTTP status (`http_status`), the duration in milliseconds (`duration_ms`), the error code of
NewsMAN (`error_code`) and the error message (`error`). The line about a retry has the wait
(`delay_ms`) and the number of the retry (`retry`).

```python
import logging


class Slow(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        details = getattr(record, "newsman", {})

        return details.get("duration_ms", 0) > 2000


handler = logging.StreamHandler()
handler.addFilter(Slow())  # only the calls that took more than two seconds
logging.getLogger("newsman").addHandler(handler)
```

The token, the parameters and the answers are never logged. One thing to know: the error
message of NewsMAN is logged, and NewsMAN may quote in it a value you sent (an email address it
refused).

A logger that fails does not break the call.

## Your own transport

The client makes its HTTP calls through a transport: an object with one method,
`send(request, timeout)`. The default one, `StdlibTransport`, uses the HTTP client that comes
with Python. Make it yourself to give it a proxy or your own certificates:

```python
import os

from newsman import Newsman
from newsman.transport import StdlibTransport

newsman = Newsman(
    os.environ["NEWSMAN_API_TOKEN"],
    transport=StdlibTransport(proxy="http://proxy.example.com:3128"),
)
```

To send the calls another way (with your own measuring, through another HTTP library) write a
transport of your own:

```python
import os
import time

from newsman import Newsman
from newsman.transport import HttpRequest, HttpResponse, StdlibTransport


class Measured:
    def __init__(self) -> None:
        self.inner = StdlibTransport()

    def send(self, request: HttpRequest, timeout: float) -> HttpResponse:
        started_at = time.perf_counter()
        response = self.inner.send(request, timeout)
        took = round((time.perf_counter() - started_at) * 1000)
        print(request.method, request.url.split("?")[0], response.status, f"{took} ms")

        return response


newsman = Newsman(os.environ["NEWSMAN_API_TOKEN"], transport=Measured())
```

- `request` has `method`, `url`, `headers` (a dict) and `body` (bytes, or `None` for a GET).
  `timeout` is in seconds, for the whole call.
- Return an `HttpResponse(status, headers, body)`: the header names in lower case, the body as
  text. Return the answer whatever its status; the SDK reads the errors of NewsMAN from it.
- Do not follow redirects. NewsMAN never redirects, and a followed redirect could hand the
  token to another host.
- The token is in the `Authorization` header. Do not log `request.headers`.
- When the call cannot be made, raise a `TransportError`. Say `connection_failed=True` only when
  nothing was sent, and `timed_out=True` when the time ran out: the retries depend on them.

More about the transports, proxies and where the SDK runs: [Where it runs](python.md). For
tests there is a ready-made one: [Testing your code](testing.md).

## Endpoint

`endpoint` is the base URL of the API. Leave it alone unless NewsMAN gave you another one, for
example the `api_endpoint` value an OAuth exchange returns; see [OAuth](oauth.md).

It must be an https URL without a user name, a password, a query string or a fragment. Plain
http is accepted only for the computer itself (`localhost`, `127.0.0.1`, `[::1]`), because the
token would travel unencrypted.

## Several accounts

A client is made for one account and cannot change it. For several NewsMAN accounts (a shop
platform that runs several stores, each with its own account) make one client per account and
keep them, for example in a dict keyed by the store.

## Text protection

NewsMAN reads a text parameter as JSON when it can: the text `1e3` would be saved as `1000`, and
the text `null` as nothing. So that what you send is what is saved, the SDK sends such values in
a form that survives that step, for the parameters the API types as text only. You do not need
to do anything, and you must not add your own escaping. Switch it off with
`text_protection=False` only if you rely on the API's own behaviour.

## Dates and amounts

Where the API wants a date and a time as text, you may pass a `datetime`: it is written as
`YYYY-MM-DD HH:MM:SS`, from its own fields, with no change of time zone. A `date` is written as
`YYYY-MM-DD`, and a `Decimal` as a number.

```python
from datetime import datetime

sent = newsman.call("newsletter.all", list_id=1000, start_date=datetime(2026, 12, 1, 0, 0, 0))
```

The type hints of the methods ask for text where the API does, so a type checker accepts a
`datetime` only in `call()`. When it runs, `newsman.newsletter.all(start_date=...)` takes one
just the same.

Next: [Errors](errors.md)
