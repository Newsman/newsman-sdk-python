# Where it runs

Which versions of Python the SDK runs on, what it needs from them, how it reaches the network,
and what to know when a program has several threads or processes.

## Python versions

- **Python 3.10 or newer.** The automatic checks of the SDK run its tests on Python 3.10, 3.11,
  3.12, 3.13, 3.14 and 3.15, and install and run the built package on the oldest and the newest
  of them.
- **No dependencies.** The package is pure Python and uses only what comes with Python, so it
  installs wherever Python runs and cannot clash with the versions of other packages in your
  project. The async client is the one part that needs another package (httpx); see
  [Sync and async](sync-and-async.md).
- **Type hints everywhere.** The package says so to type checkers (it carries the `py.typed`
  marker), and it is itself checked with mypy, in strict mode, and with pyright. A project that
  uses neither loses nothing: Python ignores the hints when it runs.

The client names itself in the `User-Agent` header of its calls:
`newsman-sdk-python/<version> python/3.13`, followed by your `user_agent_suffix` when you set
one.

## The parts of the package

Everything most programs need is imported from `newsman`. The rest is in modules of its own:

| Import from         | What is there                                                        |
| ------------------- | -------------------------------------------------------------------- |
| `newsman`           | The clients, the helpers, the errors, the constants                  |
| `newsman.types`     | The types of the answers (`Subscriber`, `SubscriberSearchResult`...) |
| `newsman.testing`   | `MockApi`; see [Testing your code](testing.md)                       |
| `newsman.reference` | `describe_operation()`: the texts of the whole API                   |
| `newsman.transport` | The transports: `StdlibTransport`, `HttpxTransport`, `AsyncHttpxTransport` |
| `newsman.download`  | The transports of the CSV downloads                                  |
| `newsman.webhook`   | `LIST_WEBHOOK_EVENTS`, beside the webhook functions                  |
| `newsman.cli`       | The `newsman` command as a class; see [The command line tool](cli.md) |

A module whose name starts with an underscore (`newsman._core`) is internal: it can change in
any version.

## How the blocking client reaches the network

`Newsman` uses `StdlibTransport`, built on the HTTP client of Python's standard library. What
it does:

- **It checks the certificate of the server, always**, against the certificate store of the
  system. When the package `certifi` is installed, its certificates are accepted too.
- **It never follows a redirect.** NewsMAN does not redirect, and a followed redirect could
  carry the token to another host.
- **It keeps the connection open** for the next call of the same thread, for 10 seconds of
  idle time. So a burst of calls does not pay for a new TLS connection each time.
- **The timeout covers the whole call**: making the connection, sending, and reading the
  answer.
- **It takes a proxy from the environment** (below).

To change any of this, make the transport yourself and give it to the client:

```python no-run
import os
import ssl

from newsman import Newsman
from newsman.transport import StdlibTransport

# A company network that re-signs TLS traffic with a certificate authority of its own:
context = ssl.create_default_context(cafile="/etc/ssl/company-ca.pem")

newsman = Newsman(
    os.environ["NEWSMAN_API_TOKEN"],
    transport=StdlibTransport(ssl_context=context, keep_alive=30),
)
```

`keep_alive=0` opens a new connection for every call.

## Proxies

A proxy is a server your calls are sent through, usual on company networks.

- **From the environment.** The blocking client reads the variables `HTTPS_PROXY` and
  `NO_PROXY`, as most command line programs do. Nothing to write in code.
- **In code**, when the environment must not decide:

  ```python
  import os

  from newsman import Newsman
  from newsman.transport import StdlibTransport

  newsman = Newsman(
      os.environ["NEWSMAN_API_TOKEN"],
      transport=StdlibTransport(proxy="http://user:secret@proxy.example.com:3128"),
  )
  ```

  `proxy=False` uses no proxy at all, whatever the environment says.
- The built-in transport takes a proxy reached over `http://` (the call to NewsMAN inside it is
  still encrypted). For another kind, such as SOCKS, use httpx, which has them.
- **The async client** goes through httpx, which reads the same variables by itself. For a
  proxy in code, give it your own httpx client; see [Sync and async](sync-and-async.md).
- The CSV downloads and the OAuth client make calls of their own. Each takes a `transport`
  setting, and each reads the proxy of the environment the same way.

## httpx for the blocking client

The blocking client can make its calls with httpx too, for a program that already sets httpx up
in one place (its proxies, its certificates, HTTP/2):

```python
import os

import httpx

from newsman import Newsman
from newsman.transport import HttpxTransport

http = httpx.Client(limits=httpx.Limits(max_connections=20))
newsman = Newsman(os.environ["NEWSMAN_API_TOKEN"], transport=HttpxTransport(http))
```

- `HttpxTransport()` without a client makes its own.
- A client you pass is yours to close.
- With `httpx2` installed in place of `httpx`, write `import httpx2 as httpx`.

## Threads

A thread is one line of work inside a program; a web server often answers each request in its
own. **One client can be shared by all the threads of a program**: make it once, when the
program starts.

```python
import os
from concurrent.futures import ThreadPoolExecutor

from newsman import Newsman

newsman = Newsman(os.environ["NEWSMAN_API_TOKEN"])
list_ids = [1000, 1001]

with ThreadPoolExecutor(max_workers=4) as pool:
    counts = list(pool.map(lambda list_id: newsman.list.count(list_id=list_id), list_ids))

print(dict(zip(list_ids, counts)))
```

- Each thread gets a connection of its own, kept for its next call.
- `InMemoryRateLimiter` is safe to share between threads, and counts the calls of all of them.
- `newsman.close()` closes the connection of the thread that calls it. The connections of
  other threads are released when those threads end.

## Processes

A process is one running copy of your program, with its own memory. Web servers (gunicorn,
uWSGI) and task queues (Celery) usually run several.

- **Make the client in the process that uses it.** A client cannot be pickled (written down to
  be sent to another process), so it cannot be an argument of a task or of a
  `multiprocessing` job: pass the data, and make the client where the work runs. This also
  keeps the API key out of queues and logs.
- **Do not carry an open connection across a fork.** Some servers start their worker processes
  by copying one that is already running ("fork", for example gunicorn with `--preload`). A
  connection opened before the copy would then belong to two processes. The default transport
  notices the copy and opens a connection of its own there; the httpx transports do not. Make
  the client after the fork, or on first use, one per process, and it does not matter:

  ```python
  import os

  from newsman import Newsman

  _clients: dict[int, Newsman] = {}


  def newsman_client() -> Newsman:
      pid = os.getpid()  # the number of the running process
      if pid not in _clients:
          _clients[pid] = Newsman(os.environ["NEWSMAN_API_TOKEN"])

      return _clients[pid]


  lists = newsman_client().list.all()
  ```

- **`InMemoryRateLimiter` counts the calls of its own process only.** Give each process a share
  of the limits (`share`, below 1), or write a limiter over a shared store. See
  [Configuration](configuration.md).
- **A `download.*` link works only from the IP address that asked for it.** Open it from the
  same machine that made the API call.

## Short-lived hosts

On a host that starts your code for each event (AWS Lambda, a cloud function), make the client
outside the function that handles the event. The host keeps the process for a while, and the
next event finds the client, and often its connection, ready:

```python
import os

from newsman import Newsman

newsman = Newsman(os.environ["NEWSMAN_API_TOKEN"], timeout=10)


def handler(event, context):
    return newsman.list.count(list_id=event["list_id"])
```

Give such code a timeout shorter than the time the host allows it, so that a slow call ends as
a `TransportError` you can handle, not as a function the host stopped.

Back to the [documentation index](../README.md).
