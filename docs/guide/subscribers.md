# Subscribers

The examples on this page use `newsman`, a client, and `list_id`, the id of an email list:

```python
import os

from newsman import Newsman

newsman = Newsman(os.environ["NEWSMAN_API_TOKEN"])

lists = newsman.list.all()
list_id = lists[0]["list_id"]
```

`os.environ["NEWSMAN_API_TOKEN"]` reads an environment variable: a named value that the system
hands to a program when it starts it. This way the token is not written in the code.

Every call waits for its answer. In code written with `async` and `await`, use `AsyncNewsman`
and put `await` in front of each call; see [Sync and async](sync-and-async.md).

## Subscribe

```python
subscriber_id = newsman.subscriber.save_subscribe(
    list_id=list_id,
    email="john@example.org",
    firstname="John",
    lastname="Doe",
    ip="203.0.113.7",  # the address the person subscribed from
    props={"city": "Cluj", "tag_vip": "1"},
)
```

- The call subscribes the person directly. For a subscription that waits for a click in a
  confirmation email, see the next section.
- An address that is already on the list is updated: the names and props given replace the
  stored ones, and an address that had unsubscribed is subscribed again. So call it only when
  the person asked for it.
- `firstname`, `lastname` and `props` may be left out. NewsMAN wants them present, so the SDK
  sends null for the ones you leave out.
- `props` are the custom properties of the subscriber; a key that starts with `tag_` sets a tag.
- `ip` is the address the person subscribed from. On a server it is the address the request of
  the visitor came from. NewsMAN refuses an empty value, `127.0.0.1` and text that is not an IP
  address (error code 122). When the address is not known, send `0.0.0.0`.
- Addresses at `example.com` are refused (error code 123). For your own tests use a domain you
  own.
- The answer is the id of the subscriber.

### With a confirmation email (double opt-in)

```python
newsman.subscriber.init_subscribe(
    list_id=list_id,
    email="john@example.org",
    firstname="John",
    lastname="Doe",
    ip="203.0.113.7",
    options={"segments": [segment_id]},  # may be left out
)
```

NewsMAN sends the confirmation email; the person is subscribed only after the click. `options`
may hold `form_id` (the NewsMAN form whose confirmation email and settings are used),
`template_id`, `segments` and `check_already_subscribed`. Leave `form_id` out when you have
none: an unknown form id makes the call fail. At most 100 calls an hour.

## Unsubscribe

```python
newsman.subscriber.save_unsubscribe(
    list_id=list_id,
    email="john@example.org",
    ip="203.0.113.7",  # "0.0.0.0" when the address of the person is not known
)
```

An address that is not on the list is an error (code 121). `subscriber.saveUnsubscribeById`
does the same from a subscriber id, and `subscriber.initUnsubscribe` sends the person an email
with a link that confirms the unsubscribe.

## Look up

```python
from newsman import ApiError

try:
    subscriber = newsman.subscriber.get_by_email(list_id=list_id, email="john@example.org")

    print(subscriber["subscriber_id"])
    print(subscriber["status"])  # "subscribed", "unsubscribed"...
    print(subscriber["props"]["city"])
except ApiError as error:
    if error.code != 121:
        raise
    # there is no such subscriber on the list
```

The answer is a plain dict, as NewsMAN returns it: `subscriber_id`, `list_id`, `email`,
`status`, `subscribe_date`, `firstname`, `lastname`, `ip`, `tags` and `props`. Every value in
`props` comes back as text. `newsman.subscriber.get(subscriber_id=...)` gives the same from an
id.

### One shape for every answer: `normalize_subscriber`

The API names the same fields differently from one operation to the next: `subscriber_id` or
`abonat_id`, `status` or `subscription_status`, `subscribe_date` or `subscription_date`.
`normalize_subscriber()` reads all of them into one shape:

```python
from newsman import SubscriberStatus, normalize_subscriber

subscriber = normalize_subscriber(
    newsman.subscriber.get_by_email(list_id=list_id, email="john@example.org")
)

if subscriber["status"] == SubscriberStatus.SUBSCRIBED:
    print(subscriber["subscriber_id"], subscriber["email"], subscriber["props"]["city"])
```

The result always has `subscriber_id`, `list_id`, `email`, `firstname`, `lastname`, `status`,
`subscribe_date` and `ip` as text (an empty text when the answer does not carry the field),
`props` as a dict and `tags` as a list of texts. It makes no API call: it only renames.

## Properties, tags, segments

```python
subscriber = newsman.subscriber.get_by_email(list_id=list_id, email="john@example.org")
subscriber_id = subscriber["subscriber_id"]

newsman.subscriber.update_prop(subscriber_id=subscriber_id, prop_name="city", prop_value="Iasi")
newsman.subscriber.add_tag(subscriber_id=subscriber_id, tag="vip")
newsman.subscriber.add_to_segment(subscriber_id=subscriber_id, segment_id=segment_id)

segments = newsman.segment.all(list_id=list_id)  # at most 20 calls a minute
```

A segment has `segment_id` and `segment_name`.

## Many subscribers: import

Never loop over `save_subscribe()` for more than a handful of people: use an import. NewsMAN
does the work in the background, and the SDK cuts the data into calls that stay under the limits
of the API (100000 lines and 20 MB per call; 30 import calls an hour).

```python
from newsman import SubscriberImporter

rows = [
    {"email": "john@example.org", "firstname": "John", "city": "Cluj"},
    {"email": "ana@example.org", "firstname": "Ana", "city": "Iasi"},
]

importer = SubscriberImporter(newsman)
import_ids = importer.import_(list_id, rows, segments=[segment_id])

statuses = importer.wait_until_done(import_ids)  # optional: wait for NewsMAN

if not SubscriberImporter.all_finished(statuses):
    print(statuses)  # an import failed, or the time ran out
```

The method is `import_()`, with an underscore at the end, because `import` is a word of the
Python language.

`email` is required in every row; `firstname`, `lastname` and `ip` are the usual others; any
other key is saved as a property.

`import_()` takes two more settings, by name:

- `segments`: the ids of the segments the subscribers are added to. A tag is set with the `tag_`
  prefix, for example `"tag_vip"`.
- `delay_seconds`: NewsMAN starts the imports after this many seconds.

By default one call carries at most 50000 rows and 15 MB.
`SubscriberImporter(newsman, lines_per_call=..., bytes_per_call=...)` changes that, up to the
limits of NewsMAN. For another timeout on the calls of the import, give the importer a copy of
the client: `SubscriberImporter(newsman.with_options(timeout=120))`.

### Rows that do not fit in memory

The rows can be a list, or anything a `for` loop can read: a generator, the cursor of a
database, the rows of `csv.DictReader`. A generator is a function written with `yield`: it hands
over one value at each `yield` and is asked for the next one only when it is needed. With it the
rows of a large table are never all in memory at once.

```python
from collections.abc import Iterator

from newsman import SubscriberImporter


def customers() -> Iterator[dict[str, str]]:
    # Read your database here, a page at a time, and hand over one row at a time.
    yield {"email": "john@example.org", "firstname": "John", "city": "Cluj"}
    yield {"email": "ana@example.org", "firstname": "Ana", "city": "Iasi"}


importer = SubscriberImporter(newsman)
import_ids = importer.import_(list_id, customers())
```

More ways to feed an import (a CSV file, a pandas table, a nightly job):
[Data work](data-work.md).

### Following the imports

`import_()` answers with the ids of the imports NewsMAN queued. `wait_until_done()` asks NewsMAN
for their status every few seconds, until all of them are finished or failed, or until the time
is up. It does not raise when the time is up: it returns the last status of each import.

```python
from newsman import ImportState, SubscriberImporter

importer = SubscriberImporter(newsman)
import_ids = importer.import_(list_id, [{"email": "john@example.org"}])

statuses = importer.wait_until_done(
    import_ids,
    timeout=120,  # seconds to wait at most (default 600, ten minutes)
    interval=10,  # seconds between two rounds of status calls (default 5)
)

for import_id, status in statuses.items():
    if status.get("status") != ImportState.FINISHED:
        print(import_id, status.get("status"))  # "new", "running" or "error"
```

A status has `status` (`new`, `running`, `finished` or `error`), `total_rows` and `data`, the
counters of NewsMAN. To ask once, without waiting: `newsman.import_.status(import_id=...)`.

### When an import stops part-way

A large import goes out in several calls. When something fails after the first ones went
through (a row without an email, a rate limit, the source of the rows), `import_()` raises an
`ImportInterruptedError`:

```python
from newsman import ImportInterruptedError, SubscriberImporter

importer = SubscriberImporter(newsman)
rows = [{"email": "john@example.org"}, {"email": "ana@example.org"}]

try:
    importer.import_(list_id, rows)
except ImportInterruptedError as error:
    print(error.import_ids)  # the imports NewsMAN already runs
    print(error.subscribers_sent)  # how many rows, from the start, they cover
    print(error.__cause__)  # what went wrong
```

Send again only the rows after `subscribers_sent`. A failure before anything was sent comes as
the plain error: an `InvalidArgumentError` for a row that has no email, or the error of the
call.

From the command line: `newsman import 1000 subscribers.csv --wait`.

## Reading many subscribers

Paged operations differ in how they page. `paginate()` hides that and gives one item at a time,
to a plain `for` loop; the pages are fetched as the loop needs them.

```python
for subscriber in newsman.paginate(
    "subscriber.search", list_id=list_id, keywords="example.org", status="subscribed"
):
    print(subscriber["abonat_id"], subscriber["email"])
```

`keywords` may be an empty text (every address). `since` may be left out. The SDK sets the
paging parameters itself; the number of items fetched per call is `page_size`:
`newsman.paginate("subscriber.search", ..., page_size=500)`. A row has `abonat_id` (the
subscriber id), `email`, `firstname`, `lastname`, `subscription_status` and `subscription_date`;
`normalize_subscriber(row)` gives it the names of the other answers.

The API has no "every status" value: `status` is required and takes one of `subscribed`,
`unsubscribed`, `bounced`, `inactivated`. To read a whole list, ask once per status:

```python
by_email = {}

for status in ("subscribed", "unsubscribed", "bounced", "inactivated"):
    for row in newsman.paginate("subscriber.search", list_id=list_id, keywords="", status=status):
        email = row["email"][0] if isinstance(row["email"], list) else row["email"]
        by_email[email] = row
```

How the API behaves here:

- A status it does not know is read as `subscribed`, without an error. Check the spelling.
- `spam` returned the same rows as `unsubscribed`.
- A subscriber that has two records on the list comes back as one row whose values are lists
  (`"email": ["a@b.c", "a@b.c"]`). The `isinstance()` above is for it. `normalize_subscriber()`
  reads single values only: for such a row its fields are empty texts.
- With `list.getSubscribers`, the status `inactivated` returned nothing, while
  `subscriber.search` returned the inactive addresses.
- `list.count` is a little behind the number of rows with the status `subscribed`.

For a full copy of a large list an export is the better tool: see below.

## Exports

The `download.*` operations return a link to a CSV file that NewsMAN builds when the link is
opened. The link works only from the IP address that called the API, for one hour and at most
100 downloads; after that it answers 404.

`read_csv_rows()` reads the file behind the link row by row. The first row of the file names
the columns, and every row comes back as a dict keyed by those names:

```python
from newsman import read_csv_rows

url = newsman.download.unsubscribed(list_id=list_id)

for row in read_csv_rows(url):
    print(row["email"])
```

The file is read as a stream: in pieces, as they arrive from the network, never whole in
memory. So the rows come while the file is still downloading, and a failure on the network shows
up in the middle of the loop, after some rows were handed over. Leaving the loop early (`break`)
stops the download.

To keep the file, use `save_csv_file()`:

```python
from newsman import save_csv_file

url = newsman.download.subscribed(list_id=list_id)
size = save_csv_file(url, "subscribed.csv")  # the size of the saved file, in bytes
```

A file already at that path is replaced only when the download succeeded.

- Both functions take `timeout` by name: the longest silence accepted, in seconds; default 600,
  ten minutes, because NewsMAN builds the file first.
- Both refuse a link that is not an `https` URL (`InvalidArgumentError`). A download that fails
  on the network is a `TransportError`. A link that answers anything but the file is an
  `InvalidResponseError`: it answers 404 once it expired, or when it is opened from another IP
  address.
- Each call opens the link again, and counts as one of its 100 downloads.
- The token is not sent with the download: the link is all it needs.
- For async code there are `async_read_csv_rows()` (read with `async for`) and
  `async_save_csv_file()`.

The operations, all on `newsman.download`:

| File                                   | Method                                 |
| -------------------------------------- | -------------------------------------- |
| Subscribed (active and not bounced)    | `subscribed(list_id=...)`              |
| Subscribed, of one segment             | `segment(segment_id=...)`              |
| Unsubscribed through a newsletter link | `unsubscribed(list_id=...)`            |
| Unsubscribed, by any method            | `unsubscribed_all(list_id=...)`        |
| Bounced                                | `bounced(list_id=...)`                 |
| Reported a newsletter as spam          | `reported_spam(list_id=...)`           |
| By your own criteria                   | `search(list_id=..., criteria=..., options=...)` |

There is also one per newsletter: `newsletter_sent`, `newsletter_viewed`, `newsletter_clicked`,
`newsletter_bounced`, `newsletter_unsubscribes` and `newsletter_reported_spam`. The
[reference](../reference/download.md) has the parameters of each. With `download.search` the
link can also work from other IP addresses and for a longer time.

Next: [Messages](messages.md)
