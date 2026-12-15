# Changelog

All notable changes to this package are written here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html); see "Versions" in the
[README](README.md) for what that covers.

## 1.1.0 - 2026-12-15

Follows the current NewsMAN API description (218 operations).

### Added

- `list.getSubscriberTags`: the names of the tags saved for the subscribers of a list. The API
  did not answer it yet when this version came out (see its note in the reference).
- `whatsapp.sendAudio`, `whatsapp.sendDocument`, `whatsapp.sendImage`, `whatsapp.sendSticker`
  and `whatsapp.sendVideo`.
- `webhook.setListWebhook` takes the optional `webhook_whatsapp_url`,
  `webhook_whatsapp_secret` and `webhook_secret` (deprecated by NewsMAN);
  `webhook.getListWebhook` returns them.

### Changed

- `remarketing.saveOrders` and `remarketing.saveOrdersFromXML` now have a rate limit: 30
  calls a minute together. The client-side rate limiter follows it.
- The answers of `integration.getIntegrationMapping` and `integration.getListIntegrationSetup`
  describe the `object` setting type and `metadata`.
- The reference lists the errors NewsMAN added to several operations, such as code 124 for a
  tag name that starts with `tag_`.

## 1.0.0 - 2026-12-10

First version.

### Added

- Client for the NewsMAN API V2 with one typed method for each of the 212 operations in 17
  namespaces, generated from the API description; GET and POST as the API documents them.
  Runs on Python 3.10 to 3.15; no dependencies.
- Two clients: `Newsman` for blocking code, on Python's own HTTP client, and `AsyncNewsman`
  for async code, on httpx or httpx2 (`pip install "newsman-sdk[async]"`). Every helper has an
  `Async...` twin.
- Settings: timeout, retries that never repeat an action, waiting on the rate limit, an
  optional client-side rate limiter that threads can share, logging through Python's `logging`
  that never gets the token or the parameters, your own transport (proxy, certificates, httpx).
  `with_options()` gives a copy of a client with other settings.
- An error class for each kind of failure, with the API error code; the errors keep their
  fields when pickled.
- Protection of text values that the API would otherwise read as JSON. `datetime`, `date` and
  `Decimal` values are accepted as parameters (a date goes out as text, "2026-12-08", in GET
  and POST calls alike; the date parameters say so in their type hints).
- Paging over the paged operations, whatever their style (`newsman.paginate()`), as an
  iterator; CSV answers of the operations that offer them (`..._csv()` methods).
- Helpers: subscriber import in batches from any iterable (an import that stops part-way
  reports the imports already queued, `ImportInterruptedError`), order synchronisation, CSV
  download as rows or to a file.
- Builders: transactional email and mailer (Cc and `to_and_cc()`, reply-to with a name,
  attachments, inline images, stored templates, a message of Python's `email` package sent as
  it is), remarketing order with `Decimal` amounts
  and `datetime` dates, the remarketing tracking script for server-rendered pages. The mailer
  also tells what became of a send (`status()`: sent, viewed, bounced, rejected).
- Types for the answers used most (`Subscriber`, `SubscriberEvent`, `MailingList`,
  `Newsletter`, `ImportStatus`, `SendResult`, `TransactionalEvent`).
- OAuth client for connecting a customer's account; webhook parser for forms already read by
  a framework, request bodies, WSGI and ASGI requests.
- `newsman.testing`: `MockApi`, a stand-in for the API for the tests of an application, for
  both clients.
- Command line tool `newsman` (also `python -m newsman`) with profiles, a read-only mode, a
  dry run and confirmation before operations that send or delete; the same commands, options,
  exit codes and profile file as the tools of the PHP and Node.js SDKs.
- For AI agents: an MCP server (`newsman mcp`) with four tools (list, describe, read, write)
  and the same safety settings as the command line tool; the same four tools for an agent
  written in Python (`AgentTools`); `AGENTS.md` and `llms.txt` for agents that write code
  against the SDK.
- Documentation: a guide (`docs/guide`) and a reference page per API namespace
  (`docs/reference`).
