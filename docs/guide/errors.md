# Errors

When a call fails, it raises an exception at that line, and a `try` / `except` around it
receives it. A call never returns an error value.

Every error of the SDK is a `NewsmanError` (or a class that extends it), so one `except` can
cover them all.

| Error                    | When                                                           | What to do                                   |
| ------------------------ | -------------------------------------------------------------- | -------------------------------------------- |
| `ApiError`               | NewsMAN answered with an error. Base class of the six below.   | Read `code` and `message`.                   |
| `AuthenticationError`    | The token is malformed, the key is wrong, or no such user.     | Check the credentials. Do not retry.         |
| `AccessDeniedError`      | The key is valid but may not call this operation.              | Use a key with the right permissions.        |
| `RateLimitError`         | A rate limit was reached.                                      | Wait and retry; see below.                   |
| `MissingParameterError`  | A required parameter was not sent (`parameter` names it).      | Fix the call.                                |
| `UnknownOperationError`  | NewsMAN does not know the operation.                           | Check the name; update the SDK.              |
| `ServerError`            | NewsMAN failed (an internal error, code 500).                  | Retry later.                                 |
| `TransportError`         | No answer arrived: DNS, connection or timeout.                 | Retry later. The call may have gone through. |
| `InvalidResponseError`   | The answer is not one the API documents.                       | Retry later; report it if it persists.       |
| `InvalidArgumentError`   | The SDK refused a value before sending anything.               | Fix the call.                                |
| `OAuthError`             | The OAuth flow failed; see [OAuth](oauth.md).                  | Read `error`.                                |
| `ImportInterruptedError` | An import stopped part-way; see [Subscribers](subscribers.md). | Keep `import_ids`; resend the rest only.     |

```python
import logging

from newsman import ApiError, NewsmanError, RateLimitError

log = logging.getLogger("shop")

try:
    newsman.subscriber.save_subscribe(list_id=1000, email="john@example.org", ip="203.0.113.10")
except RateLimitError:
    pass  # try again in a minute
except ApiError as error:
    log.warning(
        "NewsMAN refused the subscription: %s (code %s, %s)",
        error.message,
        error.code,  # NewsMAN's error code
        error.operation,  # "subscriber.saveSubscribe"
    )
except NewsmanError:
    pass  # no usable answer: queue the subscription and try later
```

Put the specific classes first: a `RateLimitError` is also an `ApiError`, and both are a
`NewsmanError`. Python takes the first `except` that matches. An exception that is not from the
SDK (a bug somewhere else) passes through untouched.

## What an error carries

Every error has `message`; `str(error)` gives the same text.

| Error                    | Fields                                                                          |
| ------------------------ | ------------------------------------------------------------------------------- |
| `ApiError` and the six   | `code` (NewsMAN's code), `operation`, `status` (the HTTP status)                |
| `RateLimitError`         | also `is_method_limit`, `is_client_side`                                        |
| `MissingParameterError`  | also `parameter`: the missing name, or `None` when the message does not say     |
| `TransportError`         | `code`, `timed_out`, `connection_failed`                                        |
| `InvalidResponseError`   | `operation`, `status`, `body_excerpt` (the first 500 characters of the answer)  |
| `OAuthError`             | `error`, `error_description`, `is_declined_by_user`                             |
| `ImportInterruptedError` | `import_ids`, `subscribers_sent`                                                |

A `TransportError` says what it knows about the failure:

- `timed_out` is true when the SDK stopped the call because it took longer than the timeout.
- `connection_failed` is true when the connection could not be made at all, so nothing was
  sent. When it is false the request may have reached NewsMAN: a write may have been done.
- `code` is the name of the error Python raised underneath (`"ConnectionRefusedError"`,
  `"gaierror"` for a host that was not found), `"TIMEOUT"` for the timeout of the SDK, or an
  empty text when there is none.

The error Python raised underneath is kept as the cause (`error.__cause__`), and Python prints
it in the traceback, under the error of the SDK. An `ImportInterruptedError` keeps the failure
that stopped the import the same way.

```python
from newsman import TransportError

try:
    newsman.list.all()
except TransportError as error:
    print(error.message, error.code, error.timed_out, error.connection_failed)
```

An `InvalidArgumentError` is also a `ValueError`, the error Python itself uses for a value that
cannot be used: code that already catches `ValueError` around its input checks catches it too.

The errors can be pickled with their fields, so they travel between processes: a task queue
that sends the failure of a job back to the program that started it keeps the code and the
operation.

## Error codes

NewsMAN answers every error with HTTP status 400 and a code of its own, so branch on the error
class or on `error.code`, not on the HTTP status. The codes of an operation are listed in the
description your editor shows for its method, in [the reference](../reference/README.md), by
`newsman describe <operation>`, and in code by `describe_operation(operation)["errors"]` from
`newsman.reference`.

```python
from newsman import ApiError

try:
    newsman.subscriber.save_subscribe(list_id=1000, email="john@example.org", ip="203.0.113.10")
except ApiError as error:
    if error.code != 123:
        raise
    # 123 on this operation: an email address NewsMAN does not accept
```

A bare `raise` inside `except` raises the same error again, for the code further up.

The same number can mean different things in different operations (403, 404 and 501 are used
both for general errors and for errors of one operation). Read the code together with the
operation. The SDK tells the general ones apart for you: a general error becomes one of the
specific classes above, anything else stays an `ApiError`.

The codes that mean the same on every operation are in `ApiErrorCode`: `RATE_LIMIT` (15),
`INVALID_AUTHORIZATION_HEADER` (21), `FORBIDDEN` (403), `NOT_FOUND` (404), `MISSING_PARAM` (407),
`INTERNAL_ERROR` (500), `NO_SUCH_USER` (501).

## Rate limits

NewsMAN answers a call past a limit with error code 15. After the account-wide limit is hit,
NewsMAN refuses the account for the next 60 seconds.

The SDK does not repeat such a call by itself. Either catch the `RateLimitError` and try later,
or let the SDK wait for the account limit to clear with the `wait_on_rate_limit` setting (it
waits about a minute, once), or stay under the limits with a rate limiter. Both are in
[Configuration](configuration.md).

`is_method_limit` is true when NewsMAN says the limit of one operation was reached (for example
`import.*`), false for the limit of the whole account. `is_client_side` is true when the SDK's
own rate limiter refused the call because the wait would have been too long; nothing was sent
in that case.

## A call you stopped yourself

A call of the blocking client cannot be stopped from outside; give it a shorter timeout instead
(`newsman.with_options(timeout=5)`). Ctrl+C in a terminal raises Python's own
`KeyboardInterrupt` at the call, which is not an error of the SDK.

A call of the async client is stopped the way any `asyncio` work is: by cancelling its task, or
by a time limit around it. The call then ends with the error of `asyncio`, not with one of the
SDK:

```python
import asyncio
import os

from newsman import AsyncNewsman


async def main() -> None:
    async with AsyncNewsman(os.environ["NEWSMAN_API_TOKEN"]) as newsman:
        try:
            lists = await asyncio.wait_for(newsman.list.all(), timeout=2)
        except asyncio.TimeoutError:
            lists = []  # stopped by you after two seconds: nothing to report

        print(len(lists))


asyncio.run(main())
```

The timeout of the SDK is different: it gives a `TransportError` with `timed_out`.

## Never break the page

A subscription form, a checkout or an account page must keep working when NewsMAN does not
answer. Catch `NewsmanError` around calls made while a page is built, log, and carry on. For
anything that can wait, call NewsMAN from a task queue or a scheduled job.

```python
import logging

from newsman import NewsmanError

log = logging.getLogger("shop")


def subscribe_quietly(email: str, ip: str) -> None:
    try:
        newsman.subscriber.save_subscribe(list_id=1000, email=email, ip=ip)
    except NewsmanError as error:
        log.error("NewsMAN subscription failed: %s: %s", type(error).__name__, error.message)


subscribe_quietly("john@example.org", "203.0.113.10")
```

Catch `NewsmanError`, not `Exception`: a bare `except Exception` also hides the bugs of your
own code.

Next: [Subscribers](subscribers.md)
