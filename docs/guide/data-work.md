# Data work

Moving a lot of data between your systems and NewsMAN: a whole customer table in, a whole list
out, years of orders, the history of a list. This page is for the scripts, the scheduled jobs
and the notebooks that do it.

The rule behind all of it: **never hold everything in memory, and never make one API call per
row.** The SDK reads your rows one at a time, sends them in large calls, and hands the answers
back one row at a time.

The examples use `newsman`, a client, and `list_id`: see [Getting started](getting-started.md).

## Large imports

`SubscriberImporter` takes any number of rows and cuts them into calls that fit the limits of
NewsMAN. [Subscribers](subscribers.md) has the basics; here are the usual sources.

### From a CSV file

`csv.DictReader`, from Python's standard library, reads a CSV file as one dict per row, keyed
by the header line. That is the shape the importer wants, and it reads the file as the importer
asks for rows:

```python
import csv

from newsman import SubscriberImporter

importer = SubscriberImporter(newsman)

with open("subscribers.csv", newline="", encoding="utf-8") as file:
    import_ids = importer.import_(list_id, csv.DictReader(file))

print(import_ids)
```

The column `email` is required. `firstname`, `lastname` and `ip` are the standard ones, and any
other column is saved as a property of the subscriber.

### From a database

The cursor of a database driver hands over one row at a time. Turn each row into a dict in a
generator (a function with `yield`), and the table is never whole in memory:

```python
import sqlite3
from collections.abc import Iterator

from newsman import SubscriberImporter

database = sqlite3.connect(":memory:")  # your own database here
database.execute("CREATE TABLE customers (email TEXT, first_name TEXT, city TEXT, newsletter INT)")
database.execute("INSERT INTO customers VALUES ('john@example.org', 'John', 'Cluj', 1)")


def customers() -> Iterator[dict[str, str]]:
    query = "SELECT email, first_name, city FROM customers WHERE newsletter = 1"
    for email, first_name, city in database.execute(query):
        yield {"email": email, "firstname": first_name, "city": city}


importer = SubscriberImporter(newsman)
import_ids = importer.import_(list_id, customers(), segments=[segment_id])

database.close()
```

`sqlite3` comes with Python; the cursor of any other driver (psycopg, mysqlclient) and the
query sets of Django (`Customer.objects.iterator()`) are read the same way.

### From pandas

pandas is the usual Python library for tables of data; a table is a `DataFrame`.
`to_dict("records")` gives it as one dict per row:

```python no-run
import pandas as pd

from newsman import SubscriberImporter

table = pd.read_excel("customers.xlsx")
table = table[table["email"].notna()].rename(columns={"First name": "firstname"})

importer = SubscriberImporter(newsman)
import_ids = importer.import_(list_id, table.to_dict("records"))
```

An empty cell of pandas is the float `nan`, which is not a value NewsMAN can save: fill the
empty cells first (`table.fillna("")`).

### How much fits, and how fast

- One call carries at most 50000 rows and 15 MB by default; NewsMAN accepts up to 100000 rows
  and 20 MB (`SubscriberImporter(newsman, lines_per_call=100_000)`).
- NewsMAN accepts 30 import calls an hour for an account. So an hour moves 1.5 million rows at
  the default size, 3 million at the largest.
- Past the limit, the call fails with a `RateLimitError`, and the import stops with an
  `ImportInterruptedError` that says how far it got. To make the SDK wait instead, give the
  client a rate limiter that is allowed to wait that long:

  ```python
  import os

  from newsman import InMemoryRateLimiter, Newsman, SubscriberImporter

  patient = Newsman(
      os.environ["NEWSMAN_API_TOKEN"],
      rate_limiter=InMemoryRateLimiter(max_wait=3600),  # may wait up to an hour before a call
  )
  importer = SubscriberImporter(patient)
  ```

- NewsMAN imports in the background: `import_()` returns when the data is handed over, not
  when it is imported. `wait_until_done()` waits for the result.

### Picking up after a failure

When an import stops part-way, the error says how many rows, counted from the start, NewsMAN
already has. `itertools.islice()` skips that many, so only the rest is sent again:

```python
from itertools import islice

from newsman import ImportInterruptedError, SubscriberImporter

rows = [{"email": "john@example.org"}, {"email": "ana@example.org"}]
importer = SubscriberImporter(newsman)

try:
    import_ids = importer.import_(list_id, rows)
except ImportInterruptedError as error:
    import_ids = list(error.import_ids)
    # Later, once the cause is gone:
    import_ids += importer.import_(list_id, islice(rows, error.subscribers_sent, None))
```

The rows must come in the same order both times. With a database, sort the query.

### An import that starts later

`delay_seconds` hands the data over now and lets NewsMAN start the work later, for example at
night:

```python
from newsman import SubscriberImporter

importer = SubscriberImporter(newsman)
import_ids = importer.import_(list_id, [{"email": "john@example.org"}], delay_seconds=6 * 3600)
```

## Exports and CSV downloads

For a full copy of a list, an export is faster and lighter than paging through it. A
`download.*` operation gives a link, and NewsMAN builds the CSV file when the link is opened.
The link works from the IP address that asked for it, for one hour.

Row by row, with nothing kept:

```python
from newsman import read_csv_rows

url = newsman.download.subscribed(list_id=list_id)

domains: dict[str, int] = {}
for row in read_csv_rows(url):
    domain = row["email"].rpartition("@")[2]
    domains[domain] = domains.get(domain, 0) + 1

print(domains)
```

Into a file, for another program:

```python
from newsman import save_csv_file

url = newsman.download.unsubscribed_all(list_id=list_id)
size = save_csv_file(url, "unsubscribed.csv")
```

Into pandas, from the file or straight from the rows:

```python no-run
import pandas as pd

from newsman import read_csv_rows, save_csv_file

save_csv_file(newsman.download.subscribed(list_id=list_id), "subscribed.csv")
table = pd.read_csv("subscribed.csv")

# Or without a file; the whole list is in memory then, as with any DataFrame:
table = pd.DataFrame(read_csv_rows(newsman.download.subscribed(list_id=list_id)))
```

- Every value of a row is text, as it is in the file.
- NewsMAN needs time to build a large file. Both functions accept ten minutes of silence
  from it; `timeout` changes that: `save_csv_file(url, path, timeout=1800)`.
- A download that breaks raises an error in the middle of the loop. `save_csv_file()` leaves a
  file that was already at that path as it was.
- Open the link from the machine that made the API call. From another IP address it answers
  404, which comes as an `InvalidResponseError`.

The download operations are listed in [Subscribers](subscribers.md).

### Reports as CSV

Three operations can answer with CSV text directly, with no link: the statistics of automations,
the evolution of a list, and the newsletters of a list. The text is small enough to read at
once:

```python
import csv
import io

csv_text = newsman.newsletter.all_csv(list_id=list_id)

for row in csv.DictReader(io.StringIO(csv_text)):
    print(row)
```

The other two are `newsman.automation.stats_csv()` and
`newsman.list.subscribers_evolution_csv()`.

## Paging iterators

Thirteen operations return one page at a time. `paginate()` reads them all the same way: it is
an iterator, an object a `for` loop asks for one item after another. It fetches a page only
when the loop reaches it.

```python
from itertools import islice

rows = newsman.paginate("subscriber.search", list_id=list_id, keywords="", status="subscribed")

first_ten = list(islice(rows, 10))  # reads one page, and stops there
```

- Give `page_size` the largest value the operation takes when you read everything: fewer
  calls. `paging.describe(operation)` says what it is.

  ```python
  from newsman import paging

  how = paging.describe("subscriber.search")
  print(how.default_size, how.max_size)  # 1000 1000

  print(paging.operations())  # the thirteen paged operations
  ```

- A page that fails after earlier ones were read raises its error at that point of the loop;
  the items before it were already handed over. A read is retried like any other read first.
- `list(newsman.paginate(...))` gives everything as a list, when it fits in memory.
- pandas takes the iterator as it is: `pd.DataFrame(newsman.paginate(...))`.

### Histories

Four operations return a history, newest entry first, and page by time: what happened on a
list (`list.subscribersHistory`), to the recipients of a newsletter
(`newsletter.subscribersHistory`), and to transactional emails (`transactional.emailHistory`,
`transactional.accountHistory`). Their paging has corners (timestamps with decimals, entries
that share a moment), and `paginate()` knows them: use it, and do not page by hand.

```python
actions: dict[str, int] = {}

for entry in newsman.paginate("list.subscribersHistory", list_id=list_id, page_size=5000):
    actions[entry["action"]] = actions.get(entry["action"], 0) + 1

print(actions)  # {"subscribe": 1840, "unsubscribe": 95, "view": 22010, ...}
```

- To read only what is new since the last run, stop the loop at the first entry you already
  have: the entries come newest first.
- NewsMAN keeps the history of a list only for a list that has it switched on, a setting
  NewsMAN sets on request. Without it the answer is empty: do not read an empty history as
  "nothing happened".

## Order history

When a shop is first connected, NewsMAN needs its past orders. `OrderSync.save_orders()` takes
any number of them, from a generator, and sends 1000 in a call:

```python
import sqlite3
from collections.abc import Iterator
from decimal import Decimal

from newsman import Order, OrderSync, create_order

database = sqlite3.connect(":memory:")  # your own database here
database.execute("CREATE TABLE orders (id INT, email TEXT, total TEXT, created TEXT)")
database.execute("CREATE TABLE lines (order_id INT, sku TEXT, quantity INT, price TEXT)")
database.execute(
    "INSERT INTO orders VALUES (1042, 'john@example.org', '74.97', '2026-11-30 09:15:00')"
)
database.execute("INSERT INTO lines VALUES (1042, 'S-003', 3, '24.99')")


def past_orders() -> Iterator[Order]:
    for order_id, email, total, created in database.execute("SELECT * FROM orders ORDER BY id"):
        lines = database.execute(
            "SELECT sku, quantity, price FROM lines WHERE order_id = ?", (order_id,)
        )
        yield create_order(
            order_no=order_id,
            email=email,
            total=Decimal(total),
            currency="EUR",
            created_at=created,
            products=[
                {"id": sku, "quantity": quantity, "price": Decimal(price)}
                for sku, quantity, price in lines
            ],
        )


sync = OrderSync(newsman, orders_per_call=5000)  # 5000 is the most NewsMAN takes in a call
results = sync.save_orders(list_id, past_orders())

refused = {
    order_no: result["errors"] for order_no, result in results.items() if not result["saved"]
}
print(len(results), "orders sent,", len(refused), "refused")

database.close()
```

- A price column of a database comes as a `Decimal` with most drivers, and a date column as a
  `datetime`: `create_order()` takes both as they are. See [Ecommerce](ecommerce.md).
- `create_order()` raises an `InvalidArgumentError` for an order it cannot send (no email, no
  products). In a long load, catch it inside the generator, write the order number down and go
  on to the next order.
- The calls that save orders do not count against the rate limit of the account.
- NewsMAN saves the orders in the background, and knows an order by its order number.
- When a call fails, its error is raised and the orders of the earlier calls are already with
  NewsMAN.

## A scheduled job

A job that runs every night from cron or a scheduler, complete: it reads the token from the
environment, logs what it does, and ends with an exit code the scheduler can read (0 when it
worked).

```python
import logging
import os
import sys

from newsman import InMemoryRateLimiter, Newsman, NewsmanError, SubscriberImporter

log = logging.getLogger("nightly_sync")


def new_customers():
    # Read the customers who signed up since the last run, from your own database.
    yield {"email": "john@example.org", "firstname": "John", "city": "Cluj"}


def main() -> int:
    logging.basicConfig(level=logging.INFO)

    with Newsman(
        os.environ["NEWSMAN_API_TOKEN"],
        timeout=120,
        rate_limiter=InMemoryRateLimiter(),
        user_agent_suffix="nightly-sync/1.0",
    ) as newsman:
        importer = SubscriberImporter(newsman)
        try:
            import_ids = importer.import_(1000, new_customers())
            statuses = importer.wait_until_done(import_ids, timeout=1800)
        except NewsmanError as error:
            log.error("The import failed: %s: %s", type(error).__name__, error.message)

            return 1

    if not SubscriberImporter.all_finished(statuses):
        log.error("Not every import finished: %s", statuses)

        return 1
    log.info("Imported: %s", statuses)

    return 0


sys.exit(main())
```

- Give a job a longer `timeout` than a web page would get: nobody is waiting, and a large call
  takes time.
- `user_agent_suffix` names the job in the calls NewsMAN receives, which helps when you ask
  NewsMAN's support about one.
- The same import from the command line, with nothing to write:
  `newsman import 1000 subscribers.csv --wait`. See [The command line tool](cli.md).
- For Celery and Airflow there are packages of their own: see "Framework packages" in the
  [documentation index](../README.md).

Next: [Where it runs](python.md)
