# Getting started

## Requirements

Python 3.10 or newer.

The SDK has no dependencies: installing it brings in no other package. Only the async client
needs one more package (httpx); see [Sync and async](sync-and-async.md).

## Install

```sh
pip install newsman-sdk
```

pip is the installer that comes with Python. It downloads the package from PyPI, the public
package index of Python. Install it inside a virtual environment: a folder with a private copy
of Python's packages for one project, so that two projects do not share versions. This makes
one in the folder `.venv` and switches it on (Linux and macOS):

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install newsman-sdk
```

With [uv](https://docs.astral.sh/uv/), a newer tool that does what pip does: `uv add newsman-sdk`.

The package is named `newsman-sdk`; in code it is imported as `newsman`:

```python
from newsman import Newsman
```

## Credentials

Every call is made for one NewsMAN account. You need its **user id** and an **API key**; both
are in the NewsMAN account under Account > API. Together they form the token the API expects:
the user id, a dash, the API key.

```python
import os

from newsman import Newsman

# The token:
newsman = Newsman(os.environ["NEWSMAN_API_TOKEN"])

# Or the two parts:
same_account = Newsman(
    user_id=os.environ["NEWSMAN_USER_ID"],
    api_key=os.environ["NEWSMAN_API_KEY"],
)
```

Keep the key out of the code. The examples read it from an environment variable: a named value
the operating system hands to a program when it starts. Python gives them in `os.environ`. On
Linux and macOS you can set one for a single run, in the terminal:

```sh
NEWSMAN_API_TOKEN="<user id>-<api key>" python first.py
```

When the token is missing, or is not the numeric user id, a dash and the key, `Newsman()`
raises an `InvalidArgumentError` at once, before any call.

The SDK does not print the key: `print(newsman)` shows the user id and the endpoint only,
`newsman.config` shows `<user id>-***` in place of the token, and the log lines of the SDK
never hold it. A client cannot be pickled either (pickle is Python's way of writing an object
to a file or a queue), so the key does not end up in a cache by accident.

## The first call

```python
import os

from newsman import Newsman

newsman = Newsman(os.environ["NEWSMAN_API_TOKEN"])

lists = newsman.list.all()

for mailing_list in lists:
    print(mailing_list["list_id"], mailing_list["list_name"], mailing_list["list_type"])
```

Save it as `first.py` and run it with the command above.

Most operations work on a list, so the list id from this answer is what you pass next. For
example this gives the number of subscribers on one:

```python
count = newsman.list.count(list_id=1000)
```

The client keeps its connection open for the next call. A script that ends needs to do nothing
about it. In a long-running program, close the client when you are done with it, or let a
`with` block do it (a context manager: Python runs the clean-up when the block ends, also after
an error):

```python
import os

from newsman import Newsman

with Newsman(os.environ["NEWSMAN_API_TOKEN"]) as newsman:
    lists = newsman.list.all()
```

One client can be shared by all the threads of a program.

## How calls look

The API has 212 operations in 17 namespaces; an operation is named `namespace.method`, for
example `subscriber.saveSubscribe`. Each one is a method of the client:
`newsman.<namespace>.<method>(parameters by name)`.

```python
subscriber_id = newsman.subscriber.save_subscribe(
    list_id=1000,
    email="john@example.org",
    firstname="John",  # may be left out
    lastname="Doe",  # may be left out
    ip="203.0.113.10",  # the IP address the person subscribed from
    props={"city": "Cluj"},  # properties, may be left out
)
```

- **Method names are in Python's spelling**, words joined by `_` (snake_case):
  `subscriber.saveSubscribe` is `newsman.subscriber.save_subscribe()`. The namespace `import` is
  `newsman.import_`, because `import` is a word of the Python language.
- **Parameters are passed by name** (keyword arguments), under the names of the NewsMAN
  documentation, which already are in Python's spelling (`list_id`). A parameter passed by
  position is refused with a `TypeError`. Required and optional parameters sit side by side:

  ```python
  sent = newsman.newsletter.all(list_id=1000, status=5, limit=5)  # 5: sent
  ```

- **A parameter with the value `None` is sent, as null. One that is left out is not sent.**
  NewsMAN requires a few parameters even when they are empty (`firstname`, `lastname` and
  `props` of `subscriber.saveSubscribe`): when you leave such a parameter out, the SDK sends it
  as null. To say "not sent" with a value (handy when the arguments are built in code), pass
  `NOT_GIVEN`, which the SDK exports.
- **A call waits for its answer** and returns it. For code written with `async` and `await`
  there is a second client, `AsyncNewsman`; see [Sync and async](sync-and-async.md).
- **Settings for some calls only** (a longer timeout, no retries) are made with
  `with_options()`. See [Configuration](configuration.md).

  ```python
  lists = newsman.with_options(timeout=5).list.all()  # 5 seconds for this call
  ```

- **GET or POST** is chosen by the SDK, as NewsMAN documents the operation. Do not build URLs
  by hand.
- **Answers** are plain dicts, lists, numbers and texts, as NewsMAN returns them.

### Answers with types

Python has type hints: optional declarations of what a value is. Python ignores them when it
runs; an editor (VS Code, PyCharm) and a type checker (mypy, pyright) read them. The SDK has
them everywhere, so the editor completes the method names, shows the parameters of each method
and knows the keys of the answers below.

| Type                     | The answer of                                                         |
| ------------------------ | --------------------------------------------------------------------- |
| `MailingList`            | an item of `list.all`                                                 |
| `Subscriber`             | `subscriber.get`, `subscriber.getByEmail`, an item of `subscriber.getSubscribersBatch` |
| `SubscriberSearchResult` | an item of `subscriber.search`                                        |
| `SubscriberEvent`        | an entry of `subscriber.history`                                      |
| `Segment`                | an item of `segment.all`                                              |
| `Newsletter`             | an item of `newsletter.all`, with its figures                         |
| `ImportStatus`           | `import.status`                                                       |
| `SendResult`             | an item of the answer to a transactional send                         |
| `TransactionalEvent`     | an entry of `transactional.emailHistory` / `transactional.accountHistory` |

These are descriptions of plain dicts (`TypedDict`), not classes: there is nothing to build and
an answer is read with `answer["key"]`. An answer can carry more keys than its type lists,
because NewsMAN adds fields over time. The other operations answer with what the API
description says (a list, a dict, a number). All these types are in `newsman.types`; the ones
used most are also exported from `newsman`.

The fixed words of the API are constants, so they need not be typed by hand:
`SubscriberStatus`, `ListType`, `ImportState`, `NewsletterStatus`, `TransactionalAction`.

```python
from newsman import NewsletterStatus

sent = newsman.newsletter.all(list_id=1000, status=NewsletterStatus.SENT, limit=5)

for newsletter in sent:
    stats = newsletter.get("stats", {})
    print(newsletter["subject"], stats.get("unique_views"), stats.get("total_sent"))
```

NewsMAN names the fields of a subscriber differently from one operation to the next
(`subscriber_id` or `abonat_id`, `status` or `subscription_status`).
`normalize_subscriber(answer)` reads all of them into one shape.

### A call by name

The same call can be made by the name of the API, which is handy when the operation comes from
configuration:

```python
subscriber = newsman.call("subscriber.getByEmail", list_id=1000, email="john@example.org")

# The parameters can also be one dict:
subscriber = newsman.call("subscriber.getByEmail", {"list_id": 1000, "email": "john@example.org"})
```

`call()` also sends an operation this version of the SDK does not know yet; it goes as POST.

### Answers as CSV

Three operations can answer with a CSV text in place of JSON. Each has a second method whose
name ends in `_csv`: `newsman.automation.stats_csv()`, `newsman.list.subscribers_evolution_csv()`
and `newsman.newsletter.all_csv()`. By name it is `newsman.call_csv(operation, ...)`.

```python
csv_text = newsman.newsletter.all_csv(list_id=1000)
```

## Reading every page

Thirteen operations answer one page at a time, and they do not page the same way. `paginate()`
hides the difference: it asks for the pages as they are needed and hands the items over one by
one, to a plain `for` loop.

```python
for subscriber in newsman.paginate(
    "subscriber.search", list_id=1000, keywords="", status="subscribed", page_size=500
):
    print(subscriber["email"])
```

- The operation is named as the API names it (`"subscriber.search"`).
- Pass the parameters of the operation without the paging ones (`limit`, `count` and the
  like): the SDK sets them. The position parameter (`start`, `before_timestamp`) may be given
  to begin further on.
- `page_size` is the number of items asked per call. Each operation has its own default and
  its own largest size; a size outside the range raises an `InvalidArgumentError`.
- Nothing is sent until the loop starts. The loop ends at the first page that comes back
  shorter than the page size. Leaving the loop early (`break`) asks for no more pages.
- `paging.operations()` lists the paged operations, and `paging.describe(operation)` says how
  one of them pages (`paging` is exported by the SDK). `paginate()` with any other operation
  raises an `InvalidArgumentError`.

More about reading large amounts of data: [Data work](data-work.md).

## Finding an operation

- Your editor completes `newsman.` with the namespaces and their methods; each method shows the
  description of the API, its parameters, its answer and its error codes. In a Python prompt,
  `help(newsman.subscriber.save_subscribe)` prints the same.
- On the command line (the package installs a `newsman` command):

  ```sh
  newsman list-methods subscriber
  newsman describe subscriber.saveSubscribe
  ```

- In code:

  ```python
  from newsman import operations
  from newsman.reference import describe_operation

  print(operations.ids())  # every operation id
  print(operations.required_params("subscriber.saveSubscribe"))
  print(operations.python_name("subscriber.saveSubscribe"))  # subscriber.save_subscribe

  info = describe_operation("subscriber.saveSubscribe")
  print(info["summary"])
  ```

- [The reference](../reference/README.md) has a page per namespace: every operation with its
  call, its parameters, its answer, its error codes and how the API behaves in practice.
- [The NewsMAN API documentation](https://api.newsman.app/docs/en) has every operation, by
  namespace.

## When a call fails

Every failure is an exception that is raised; see [Errors](errors.md).

```python
from newsman import ApiError, NewsmanError

try:
    subscriber = newsman.subscriber.get_by_email(list_id=1000, email="john@example.org")
    print(subscriber["status"])
except ApiError as error:
    print(error.code, error.message)  # NewsMAN answered with an error
except NewsmanError as error:
    print(error.message)  # NewsMAN could not be reached, or its answer could not be read
```

Next: [Configuration](configuration.md)
