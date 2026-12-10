# NewsMAN SDK for Python - documentation

## Guide

1. [Getting started](guide/getting-started.md): install, credentials, the first call
2. [Configuration](guide/configuration.md): timeouts, retries, rate limits, logging, your own transport
3. [Errors](guide/errors.md): the errors and what to do with each
4. [Subscribers](guide/subscribers.md): subscribe, confirm, unsubscribe, look up, import, export
5. [Messages](guide/messages.md): transactional email, SMS, WhatsApp
6. [Ecommerce](guide/ecommerce.md): orders, order status, the tracking script
7. [Webhooks](guide/webhooks.md): receive what NewsMAN reports
8. [OAuth](guide/oauth.md): connect a customer's account without asking for a key
9. [Command line](guide/cli.md): the `newsman` tool
10. [AI agents](guide/ai-agents.md): the MCP server, the agent tools and the notes for agents
11. [Testing your code](guide/testing.md): without the network
12. [Sync and async](guide/sync-and-async.md): the two clients, the `Async...` twin of every helper, httpx
13. [Data work](guide/data-work.md): large imports, exports and CSV downloads, paging, order history, scheduled jobs
14. [Where it runs](guide/python.md): Python versions, the built-in transport, proxies, threads and processes

There is no page about moving from an older NewsMAN client for Python: no such package was
published before this one.

## Reference

[One page per API namespace](reference/README.md), generated from the API description: every
operation with its call, its parameters, its answer and its errors.

The full API documentation is at <https://api.newsman.app/docs/en>.

## Framework packages

Django, Flask, FastAPI, Celery, Litestar, Airflow and Saleor have packages of their own
(`newsman-bridge-<name>`, in [newsman-bridges-python](https://github.com/Newsman/newsman-bridges-python)),
and Odoo and Frappe / ERPNext an app each, in a repository of their own
([newsman-bridge-odoo](https://github.com/Newsman/newsman-bridge-odoo),
[newsman-bridge-frappe](https://github.com/Newsman/newsman-bridge-frappe)).
