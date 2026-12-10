# Sync and async

Python has two ways to write code that waits for the network, and the SDK has a client for
each.

- **Blocking** code (also called sync): a call waits for its answer, and the thread does nothing
  else meanwhile. This is plain Python, and what `Newsman` does.
- **Async** code: functions written with `async def`, where `await` in front of a call lets the
  program do other work while the answer is on its way. `AsyncNewsman` is for such code.

Everything else is the same: the same operations, the same parameters, the same answers, the
same errors, the same settings.

```python
import os

from newsman import Newsman

with Newsman(os.environ["NEWSMAN_API_TOKEN"]) as newsman:
    lists = newsman.list.all()
```

```python
import asyncio
import os

from newsman import AsyncNewsman


async def main() -> None:
    async with AsyncNewsman(os.environ["NEWSMAN_API_TOKEN"]) as newsman:
        lists = await newsman.list.all()
        print(len(lists))


asyncio.run(main())
```

## Which one

Use the client that matches the code around it.

| Your code                                                       | Client         |
| --------------------------------------------------------------- | -------------- |
| A script, a scheduled job, a notebook                           | `Newsman`      |
| Django and Flask views written with `def`                       | `Newsman`      |
| Tasks of Celery, RQ or Airflow                                  | `Newsman`      |
| FastAPI, Starlette, Litestar, aiohttp: functions with `async def` | `AsyncNewsman` |
| Async views of Django                                           | `AsyncNewsman` |

When in doubt, use `Newsman`: it needs nothing installed and works everywhere. The async
client pays off in a program that is async already, or one that makes many calls at the same
time.

## Installing the async client

`Newsman` makes its HTTP calls with what comes with Python. `AsyncNewsman` needs an HTTP
library that can work async, which Python does not have built in: httpx. Install the SDK with
its "async" extra (an extra is a named set of optional dependencies of a package):

```sh
pip install "newsman-sdk[async]"
```

There are two packages with this library: `httpx`, and `httpx2`, which continues it under a new
name, with the same classes. The extra installs `httpx2` on Python 3.11 and newer, and `httpx`
on Python 3.10. The SDK works with either: when both are installed it uses `httpx2`. A project
that already has one of them needs nothing more.

Without the library, making an `AsyncNewsman` raises an `InvalidArgumentError` that says which
command to run.

## Working with the async client

```python
import asyncio
import os

from newsman import AsyncNewsman, ApiError


async def main() -> None:
    async with AsyncNewsman(os.environ["NEWSMAN_API_TOKEN"], timeout=15) as newsman:
        # A call: the same method, with await.
        count = await newsman.list.count(list_id=1000)

        # A call by name.
        subscriber = await newsman.call(
            "subscriber.getByEmail", list_id=1000, email="john@example.org"
        )

        # Paged reads: "async for", and no await in front of paginate().
        async for row in newsman.paginate(
            "subscriber.search", list_id=1000, keywords="", status="subscribed"
        ):
            print(row["email"])

        # Errors are the same classes.
        try:
            await newsman.subscriber.get_by_email(list_id=1000, email="nobody@example.org")
        except ApiError as error:
            print(error.code)

        print(count, subscriber["status"])


asyncio.run(main())
```

- Every method of the API is a coroutine: it must be awaited. A call without `await` does
  nothing, and Python warns that a coroutine "was never awaited".
- `paginate()` is read with `async for`.
- `with_options()` is not awaited: it makes a copy of the client and sends nothing.
  `await newsman.with_options(timeout=5).list.all()`.
- `async with` closes the connections at the end. Without it, call `await newsman.aclose()`
  when the program is done with the client.

### Several calls at the same time

This is what async is for. `asyncio.gather()` starts the calls together and waits for all of
them:

```python
import asyncio
import os

from newsman import AsyncNewsman


async def main() -> None:
    async with AsyncNewsman(os.environ["NEWSMAN_API_TOKEN"]) as newsman:
        lists = await newsman.list.all()
        counts = await asyncio.gather(
            *(newsman.list.count(list_id=item["list_id"]) for item in lists)
        )

        for item, count in zip(lists, counts):
            print(item["list_name"], count)


asyncio.run(main())
```

One client serves all of them, over a pool of connections. Mind the rate limits when you start
many calls at once: an `InMemoryRateLimiter` given to the client paces them; see
[Configuration](configuration.md).

### One client for the whole application

Make the client once, when the application starts, and close it when it stops. In FastAPI:

```python no-run
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request

from newsman import AsyncNewsman


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with AsyncNewsman(os.environ["NEWSMAN_API_TOKEN"]) as newsman:
        app.state.newsman = newsman
        yield


app = FastAPI(lifespan=lifespan)


@app.get("/lists")
async def lists(request: Request):
    return await request.app.state.newsman.list.all()
```

## The helpers come in pairs

Every helper that calls NewsMAN has a twin for async code. The twin has the same name with
`Async` in front, takes an `AsyncNewsman`, and its methods are awaited.

| Blocking                            | Async                                           |
| ----------------------------------- | ----------------------------------------------- |
| `Newsman`                           | `AsyncNewsman`                                  |
| `TransactionalMailer`               | `AsyncTransactionalMailer`                      |
| `SubscriberImporter`                | `AsyncSubscriberImporter`                       |
| `OrderSync`                         | `AsyncOrderSync`                                |
| `OAuthClient`                       | `AsyncOAuthClient`                              |
| `AgentTools`                        | `AsyncAgentTools`                               |
| `read_csv_rows()`, `save_csv_file()` | `async_read_csv_rows()`, `async_save_csv_file()` |
| `MockApi().client()`                | `MockApi().async_client()`                      |

```python
import asyncio
import os

from newsman import AsyncNewsman, AsyncSubscriberImporter, AsyncTransactionalMailer


async def main() -> None:
    async with AsyncNewsman(os.environ["NEWSMAN_API_TOKEN"]) as newsman:
        mailer = AsyncTransactionalMailer(newsman, list_id=1000)
        results = await mailer.send(
            {
                "from": "shop@example.org",
                "to": "john@example.org",
                "subject": "Your order",
                "text": "Thank you for your order.",
            }
        )
        status = await mailer.status_of(results[0])

        importer = AsyncSubscriberImporter(newsman)
        import_ids = await importer.import_(1000, [{"email": "ana@example.org"}])
        statuses = await importer.wait_until_done(import_ids)

        print(status.state, statuses)


asyncio.run(main())
```

- A helper given the wrong kind of client raises an `InvalidArgumentError` that names the
  right helper.
- The async importer and the async order sync also read their rows from an async source (an
  async generator, the cursor of an async database driver).
- What makes no call is the same for both: `create_order()`, `build_email()`,
  `TrackingScript`, `normalize_subscriber()`, the webhook functions (only
  `webhook_events_from_asgi()` is awaited, because it reads the request), `operations`,
  `paging`.
- `InMemoryRateLimiter` serves both clients, and one limiter can be shared by a blocking client
  and an async one.
- `McpServer` and the command line tool work with the blocking client.

## Mixing the two

**Do not call the blocking client inside async code.** While it waits for NewsMAN, the whole
program waits with it: no other request is served. In an async program use `AsyncNewsman`. For
a blocking helper you cannot avoid, send it to a thread:

```python
import asyncio
import os

from newsman import Newsman


async def main() -> None:
    newsman = Newsman(os.environ["NEWSMAN_API_TOKEN"])

    lists = await asyncio.to_thread(newsman.list.all)  # runs in a thread; the program goes on
    print(len(lists))


asyncio.run(main())
```

**From blocking code, an async function is started with `asyncio.run()`**, as in the examples
above. It runs the function to its end and returns. Inside a program that is async already
(a FastAPI handler, a notebook), use `await` instead: `asyncio.run()` refuses to start there.

## Your own httpx client

`AsyncNewsman` makes an httpx client of its own. To set that client up yourself (a proxy,
HTTP/2, limits on the number of connections), make it and hand it over:

```python
import asyncio
import os

import httpx

from newsman import AsyncNewsman
from newsman.transport import AsyncHttpxTransport


async def main() -> None:
    async with httpx.AsyncClient(limits=httpx.Limits(max_connections=10)) as http:
        newsman = AsyncNewsman(os.environ["NEWSMAN_API_TOKEN"], transport=AsyncHttpxTransport(http))
        lists = await newsman.list.all()
        print(len(lists))


asyncio.run(main())
```

- With `httpx2` installed in place of `httpx`, write `import httpx2 as httpx`. The SDK works
  with the package your client comes from.
- A client you pass is yours: the SDK does not close it.
- The timeout of the SDK still applies to every call, and redirects are still not followed.
- The blocking client can use httpx too: `Newsman(token, transport=HttpxTransport())`, from
  `newsman.transport`. There is rarely a reason to; see [Where it runs](python.md).

Next: [Data work](data-work.md)
