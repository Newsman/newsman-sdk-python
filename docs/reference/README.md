# API reference

Generated from the NewsMAN API description by `tools/generate_reference.py`; do not
edit by hand. 212 operations in 17 namespaces.

Each operation shows its call, its parameters, its answer and the error codes NewsMAN
documents for it.

- The heading is the name of the API (`subscriber.saveSubscribe`); the call under it
  is the Python method (`newsman.subscriber.save_subscribe()`).
- The call shows the required parameters only. Every parameter is passed by name,
  under the name of the API.
- A parameter the API wants sent even when it is empty (null) is shown as not
  required: the SDK sends the null itself.
- "Effect" is how the SDK classifies the operation: `read` changes nothing, `write`
  changes data, `send` makes NewsMAN deliver messages to people, `delete` removes
  something. The command line tool and the MCP server ask for confirmation before
  `send` and `delete`.
- "Seen in practice" is how the API behaves where NewsMAN's own reference does
  not say.
- With the async client the call is the same, with `await` in front of it.

The same text is available in a program (`describe_operation()` from
`newsman.reference`), in the documentation text of every method (`help()` in Python,
or the editor) and in the terminal (`newsman describe <operation>`).

| Namespace | In Python | Operations |
|---|---|---|
| [abtest](abtest.md) | `newsman.abtest` | 7 |
| [automation](automation.md) | `newsman.automation` | 4 |
| [coupons](coupons.md) | `newsman.coupons` | 10 |
| [download](download.md) | `newsman.download` | 13 |
| [draft](draft.md) | `newsman.draft` | 2 |
| [feeds](feeds.md) | `newsman.feeds` | 19 |
| [import](import.md) | `newsman.import_` | 5 |
| [integration](integration.md) | `newsman.integration` | 3 |
| [list](list.md) | `newsman.list` | 17 |
| [newsletter](newsletter.md) | `newsman.newsletter` | 23 |
| [remarketing](remarketing.md) | `newsman.remarketing` | 6 |
| [segment](segment.md) | `newsman.segment` | 14 |
| [sms](sms.md) | `newsman.sms` | 27 |
| [subscriber](subscriber.md) | `newsman.subscriber` | 24 |
| [transactional](transactional.md) | `newsman.transactional` | 18 |
| [webhook](webhook.md) | `newsman.webhook` | 3 |
| [whatsapp](whatsapp.md) | `newsman.whatsapp` | 17 |

The full API documentation is at <https://api.newsman.app/docs/en>.
